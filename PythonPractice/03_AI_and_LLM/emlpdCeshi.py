import json
import random
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from openai import OpenAI

# ================= 配置区 =================
BASE_URL = "http://localhost:11434/v1"  # Ollama 默认接口
API_KEY = "ollama"                      # 本地服务占位 Key
MODEL = "qwen3:8b"                      # 可改为 qwen3.5:4b、gemma4:e4b、gpt-oss:20b 等
NUM_GAMES = 20                          # 连续运行多少局
MAX_TURNS_PER_GAME = 40                 # 防死循环上限
LOG_FILE = Path("buckshot_results.jsonl")
# ==========================================

ALL_ITEMS = ["magnifying_glass", "beer", "cigarettes", "handsaw", "handcuffs"]

SYSTEM_PROMPT = """你是一个玩《恶魔轮盘》（Buckshot Roulette）的 AI 玩家。
规则要点：
1. 霰弹枪膛内有若干实弹（live）和空包弹（blank），发射顺序随机。
2. 你的回合可以选择：
   - 使用道具：use:magnifying_glass（查看当前这发）、use:beer（退掉当前这发）、use:cigarettes（回1血）、use:handsaw（本次射击伤害翻倍）、use:handcuffs（跳过庄家下回合）。
   - 开枪射击：shoot_dealer（打庄家）或 shoot_self（打自己，若为空包弹可继续行动）。
3. 必须严格输出合法 JSON，不要输出多余解释：
{"thought": "简短推理", "action": "动作名"}
/no_think"""


@dataclass
class PlayerState:
    name: str
    hp: int
    max_hp: int
    items: list[str] = field(default_factory=list)
    skipped_next_turn: bool = False


class BuckshotGame:
    def __init__(self, seed: int | None = None):
        self.rng = random.Random(seed)
        self.player = PlayerState("Player", hp=3, max_hp=3)
        self.dealer = PlayerState("Dealer", hp=3, max_hp=3)
        self.shells: list[str] = []  # "live" 或 "blank"
        self.saw_active = False
        self.known_next_shell: str | None = None
        self.turn = 0
        self.history: list[str] = []

    def reload_shells(self):
        live_cnt = self.rng.randint(1, 4)
        blank_cnt = self.rng.randint(1, 4)
        self.shells = ["live"] * live_cnt + ["blank"] * blank_cnt
        self.rng.shuffle(self.shells)
        self.known_next_shell = None
        self.saw_active = False
        for p in (self.player, self.dealer):
            new_items = [self.rng.choice(ALL_ITEMS) for _ in range(2)]
            p.items.extend(new_items)
            p.items = p.items[:6]
        self.history.append(
            f"[装弹] 共 {len(self.shells)} 发（实弹 {live_cnt}，空包弹 {blank_cnt}）"
        )

    def legal_actions(self, actor: PlayerState) -> list[str]:
        actions = ["shoot_dealer", "shoot_self"]
        for it in set(actor.items):
            if it == "magnifying_glass" and self.known_next_shell is not None:
                continue
            actions.append(f"use:{it}")
        return actions

    def observation_text(self) -> str:
        live_left = self.shells.count("live")
        blank_left = self.shells.count("blank")
        known_str = self.known_next_shell if self.known_next_shell else "未知"
        recent = " | ".join(self.history[-6:]) if self.history else "无"
        return (
            f"回合: {self.turn}\n"
            f"你的状态: HP {self.player.hp}/{self.player.max_hp}, 道具 {self.player.items}\n"
            f"庄家状态: HP {self.dealer.hp}/{self.dealer.max_hp}, 道具 {self.dealer.items}\n"
            f"膛内剩余: {len(self.shells)} 发（实弹 {live_left}，空包弹 {blank_left}）\n"
            f"当前这发已知状态: {known_str} | 锯子生效中: {self.saw_active}\n"
            f"近期事件: {recent}\n"
            f"当前合法动作: {self.legal_actions(self.player)}"
        )

    def apply_action(self, actor: PlayerState, opponent: PlayerState, action: str) -> tuple[bool, str, bool]:
        """返回: (是否合法, 描述, 本回合是否结束)"""
        if not self.shells:
            self.reload_shells()

        if action.startswith("use:"):
            item = action.split(":", 1)[1]
            if item not in actor.items:
                return False, f"你没有道具 {item}", False
            actor.items.remove(item)

            if item == "magnifying_glass":
                self.known_next_shell = self.shells[-1]
                msg = f"{actor.name} 使用放大镜，看到当前子弹是 {self.known_next_shell}"
                self.history.append(msg)
                return True, msg, False

            if item == "beer":
                popped = self.shells.pop()
                self.known_next_shell = None
                msg = f"{actor.name} 喝下啤酒，退掉了当前子弹（{popped}）"
                self.history.append(msg)
                if not self.shells:
                    self.reload_shells()
                return True, msg, False

            if item == "cigarettes":
                before = actor.hp
                actor.hp = min(actor.max_hp, actor.hp + 1)
                msg = f"{actor.name} 抽烟回血：{before} -> {actor.hp}"
                self.history.append(msg)
                return True, msg, False

            if item == "handsaw":
                self.saw_active = True
                msg = f"{actor.name} 锯短枪管，本次射击伤害翻倍"
                self.history.append(msg)
                return True, msg, False

            if item == "handcuffs":
                opponent.skipped_next_turn = True
                msg = f"{actor.name} 使用手铐，{opponent.name} 下回合将被跳过"
                self.history.append(msg)
                return True, msg, False

        if action in ("shoot_dealer", "shoot_self"):
            shell = self.shells.pop()
            self.known_next_shell = None
            dmg = 2 if self.saw_active else 1
            self.saw_active = False

            if action == "shoot_dealer":
                target = opponent if actor.name == "Player" else actor
                if shell == "live":
                    target.hp = max(0, target.hp - dmg)
                    msg = f"{actor.name} 向 {target.name} 开枪 -> 实弹！造成 {dmg} 点伤害（{target.name} 剩 {target.hp} HP）"
                else:
                    msg = f"{actor.name} 向 {target.name} 开枪 -> 空包弹"
                self.history.append(msg)
                if not self.shells and self.player.hp > 0 and self.dealer.hp > 0:
                    self.reload_shells()
                return True, msg, True

            else:  # shoot_self
                if shell == "live":
                    actor.hp = max(0, actor.hp - dmg)
                    msg = f"{actor.name} 向自己开枪 -> 实弹！受到 {dmg} 点伤害（剩 {actor.hp} HP）"
                    self.history.append(msg)
                    if not self.shells and self.player.hp > 0 and self.dealer.hp > 0:
                        self.reload_shells()
                    return True, msg, True
                else:
                    msg = f"{actor.name} 向自己开枪 -> 空包弹！获得额外行动机会"
                    self.history.append(msg)
                    if not self.shells and self.player.hp > 0 and self.dealer.hp > 0:
                        self.reload_shells()
                    return True, msg, False

        return False, f"非法动作: {action}", False


def dealer_policy(game: BuckshotGame) -> str:
    if not game.shells:
        game.reload_shells()
    legal = game.legal_actions(game.dealer)
    if game.dealer.hp < game.dealer.max_hp and "use:cigarettes" in legal:
        return "use:cigarettes"
    if "use:handsaw" in legal and game.shells.count("live") >= len(game.shells) * 0.6:
        return "use:handsaw"
    live_prob = game.shells.count("live") / len(game.shells)
    if live_prob >= 0.5:
        return "shoot_dealer"
    return "shoot_self" if "shoot_self" in legal else "shoot_dealer"


def ask_model(client: OpenAI, game: BuckshotGame, extra_hint: str = "") -> tuple[str, str, float]:
    t0 = time.perf_counter()
    prompt = game.observation_text()
    if extra_hint:
        prompt += f"\n[系统校验提示] {extra_hint}"

    resp = client.chat.completions.create(
        model=MODEL,
        temperature=0.2,
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": prompt},
        ],
    )
    elapsed = time.perf_counter() - t0
    raw = (resp.choices[0].message.content or "").strip()

    try:
        cleaned = raw.removeprefix("```json").removeprefix("```").removesuffix("```").strip()
        # 兼容部分模型在 JSON 前后带少量文本的情况
        start = cleaned.find("{")
        end = cleaned.rfind("}")
        if start != -1 and end != -1:
            cleaned = cleaned[start : end + 1]
        data = json.loads(cleaned)
        action = str(data.get("action", "")).strip()
        thought = str(data.get("thought", "")).strip()
        return action, thought, elapsed
    except Exception:
        return "", raw[:120], elapsed


def run_single_game(client: OpenAI, game_id: int) -> dict[str, Any]:
    print(f"\n--- 开始第 {game_id:02d} 局（模型: {MODEL}）---", flush=True)
    game = BuckshotGame(seed=1000 + game_id)
    game.reload_shells()

    invalid_count = 0
    self_shot_live = 0
    latencies: list[float] = []
    step_logs: list[dict[str, Any]] = []

    while game.player.hp > 0 and game.dealer.hp > 0 and game.turn < MAX_TURNS_PER_GAME:
        game.turn += 1

        if game.player.skipped_next_turn:
            game.player.skipped_next_turn = False
            msg = "Player 本回合被手铐跳过"
            game.history.append(msg)
            print(f"  [局{game_id}-回合{game.turn}] {msg}", flush=True)
        else:
            turn_over = False
            retries = 0
            hint = ""
            while not turn_over and retries < 3:
                print(f"  [局{game_id}-回合{game.turn}] 思考中...", end="\r", flush=True)
                action, thought, dt = ask_model(client, game, extra_hint=hint)
                latencies.append(dt)
                ok, desc, end_turn = game.apply_action(game.player, game.dealer, action)
                status = "合法" if ok else f"拦截({retries + 1})"
                print(
                    f"  [局{game_id}-回合{game.turn} | {dt:.2f}s | {status}] "
                    f"想法: {thought or '无'} -> 动作: {action or '空'} | {desc}",
                    flush=True,
                )
                step_logs.append({
                    "turn": game.turn,
                    "actor": "player",
                    "action": action,
                    "thought": thought,
                    "valid": ok,
                    "desc": desc,
                    "dt": round(dt, 3),
                })
                if ok:
                    if action == "shoot_self" and "实弹" in desc:
                        self_shot_live += 1
                    turn_over = end_turn
                    hint = ""
                else:
                    invalid_count += 1
                    retries += 1
                    hint = f"{desc}。请从合法动作中选择：{game.legal_actions(game.player)}"

            if not turn_over and retries >= 3:
                fallback = game.legal_actions(game.player)[0]
                _, desc, _ = game.apply_action(game.player, game.dealer, fallback)
                print(f"  [局{game_id}-回合{game.turn} | 兜底] 动作: {fallback} | {desc}", flush=True)
                step_logs.append({
                    "turn": game.turn,
                    "actor": "fallback",
                    "action": fallback,
                    "desc": f"[兜底执行] {desc}",
                })

        if game.player.hp <= 0 or game.dealer.hp <= 0:
            break

        if game.dealer.skipped_next_turn:
            game.dealer.skipped_next_turn = False
            msg = "Dealer 本回合被手铐跳过"
            game.history.append(msg)
            print(f"  [局{game_id}-回合{game.turn}] {msg}", flush=True)
        else:
            d_end = False
            guard = 0
            while not d_end and guard < 6 and game.player.hp > 0 and game.dealer.hp > 0:
                guard += 1
                d_act = dealer_policy(game)
                _, desc, d_end = game.apply_action(game.dealer, game.player, d_act)
                print(f"  [局{game_id}-回合{game.turn} | 庄家] 动作: {d_act} | {desc}", flush=True)
                step_logs.append({
                    "turn": game.turn,
                    "actor": "dealer",
                    "action": d_act,
                    "desc": desc,
                })

    winner = "player" if game.dealer.hp <= 0 else ("dealer" if game.player.hp <= 0 else "draw")
    return {
        "game_id": game_id,
        "model": MODEL,
        "winner": winner,
        "turns": game.turn,
        "player_hp_left": game.player.hp,
        "dealer_hp_left": game.dealer.hp,
        "invalid_actions": invalid_count,
        "self_shot_live": self_shot_live,
        "avg_latency_s": round(sum(latencies) / len(latencies), 3) if latencies else 0.0,
        "steps": step_logs,
    }


def summarize_results(log_path: Path):
    if not log_path.exists():
        print("暂无结果文件。", flush=True)
        return
    records = [
        json.loads(line)
        for line in log_path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    if not records:
        print("结果文件为空。", flush=True)
        return

    total = len(records)
    wins = sum(1 for r in records if r["winner"] == "player")
    invalids = sum(r["invalid_actions"] for r in records)
    self_shots = sum(r["self_shot_live"] for r in records)
    avg_turns = sum(r["turns"] for r in records) / total
    avg_lat = sum(r["avg_latency_s"] for r in records) / total

    print("\n================ 多次对战统计 ================", flush=True)
    print(f"记录总数: {total}", flush=True)
    print(f"玩家胜率: {wins}/{total} ({wins / total * 100:.1f}%)", flush=True)
    print(f"平均回合数: {avg_turns:.1f}", flush=True)
    print(f"校验拦截总次数: {invalids}（局均 {invalids / total:.2f}）", flush=True)
    print(f"自击实弹总次数: {self_shots}（局均 {self_shots / total:.2f}）", flush=True)
    print(f"模型单步平均耗时: {avg_lat:.2f}s", flush=True)
    print("==============================================", flush=True)


if __name__ == "__main__":
    client = OpenAI(base_url=BASE_URL, api_key=API_KEY)
    for gid in range(1, NUM_GAMES + 1):
        res = run_single_game(client, gid)
        with LOG_FILE.open("a", encoding="utf-8") as f:
            f.write(json.dumps(res, ensure_ascii=False) + "\n")
        print(
            f">>> [第 {gid:02d} 局结束] 胜者={res['winner']:6s} | 回合={res['turns']:2d} | "
            f"校验拦截={res['invalid_actions']} | 自击实弹={res['self_shot_live']} | 均耗={res['avg_latency_s']:.2f}s",
            flush=True,
        )
    summarize_results(LOG_FILE)