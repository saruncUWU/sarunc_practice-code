"""《恶魔轮盘》规则引擎：纯 Python、无 I/O、不依赖 LLM。

给定 seed 和完整动作序列，装弹顺序、道具发放和结果完全可复现。

相对旧版 emlpdCeshi.py 的改动（规则层面的 3 个修复，其余规则尽量保持原样）：
1. 射击动作按“目标”命名：玩家射击用 shoot_dealer / shoot_self，
   庄家射击用 shoot_player / shoot_self。旧版庄家执行 shoot_dealer 时
   目标会被错设成庄家自己（实弹自伤），严重影响胜率。
2. 去掉旧 runner 里“庄家回合最多 6 步”的隐藏截断；玩家和庄家遵循同一套规则，
   回合自然结束（道具和子弹数量有限，不会死循环）。
3. apply_action 只接受 legal_actions 中的动作，因此“已知弹种后再次使用放大镜”
   会像旧版 legal_actions 那样被判为非法，不再出现“列表里没有但请求却被接受”的不一致。

保留的旧规则细节（用测试锁定，不在这里偷偷改）：
- 每次重装：实弹/空包弹各 1~4 发；双方各随机获得 2 件道具，持有上限 6 件（保留前 6 件）。
- 满血可以使用香烟（道具消耗、HP 不变）；手铐和锯子可重复使用。
- 放大镜看的是“当前这发”（栈顶）；已知弹种时 legal_actions 不再列出放大镜。
- 空包弹打自己：本回合继续；实弹打自己：受伤害并结束回合；
  向对手开枪：无论实弹/空包弹都结束回合。
- 锯子让“下一次开枪”伤害翻倍（2 点），空枪也会消耗；重装时锯子失效。
- 啤酒退掉当前这发；若退完导致弹尽，立即重装（并补道具）。
- 开枪后若弹尽且双方都活着，立即重装。
- HP 下限 0；双方都活着打到 max_rounds 回合上限时判平局。
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field
from enum import Enum

LIVE = "live"
BLANK = "blank"
ALL_ITEMS = ("magnifying_glass", "beer", "cigarettes", "handsaw", "handcuffs")
MAX_ITEMS = 6


@dataclass
class PlayerState:
    """玩家（或庄家）状态。name 用于日志和动作归属。"""

    name: str
    hp: int = 3
    max_hp: int = 3
    items: list[str] = field(default_factory=list)
    skipped_next_turn: bool = False


class Phase(str, Enum):
    """当前轮到谁行动。FINISHED 表示本局结束（分胜负或平局）。"""

    PLAYER = "player"
    DEALER = "dealer"
    FINISHED = "finished"


@dataclass(frozen=True)
class ActionResult:
    """一次 apply_action 的结构化结果。

    旧版只返回 (是否合法, 描述, 回合是否结束)，并用字符串匹配“实弹”来统计自击实弹；
    这里把 shell/target/damage 等结构化返回，指标统计不再依赖中文文案。
    """

    actor: str
    action: str
    valid: bool
    description: str
    turn_over: bool = False
    event: str = "invalid"  # item / shot_live / shot_blank / invalid
    item: str | None = None
    shell: str | None = None
    target: str | None = None
    damage: int = 0


class BuckshotGame:
    """一局游戏的全部规则与回合推进。

    典型用法（runner 里的循环）::

        game = BuckshotGame(seed=1001, max_rounds=40).start()
        while game.current_actor is not None:
            if game.current_actor is game.dealer:
                action = dealer_policy(game)
            else:
                action = ask_llm(...)            # 可能重试、兜底
            result = game.apply_action(action)
            if result.turn_over:
                game.finish_turn()
        print(game.winner)

    引擎自己负责：round（回合数）、phase、手铐跳过、轮到谁、什么时候换边/进入下一轮/结束。
    外部只需要在 turn_over 时调用 finish_turn()。
    """

    def __init__(
        self,
        seed: int | None = None,
        *,
        max_rounds: int = 40,
        starting_hp: int = 3,
    ) -> None:
        if max_rounds < 1:
            raise ValueError("max_rounds 必须 >= 1")
        if starting_hp < 1:
            raise ValueError("starting_hp 必须 >= 1")
        self.rng = random.Random(seed)
        self.max_rounds = max_rounds
        self.player = PlayerState("Player", hp=starting_hp, max_hp=starting_hp)
        self.dealer = PlayerState("Dealer", hp=starting_hp, max_hp=starting_hp)
        self.shells: list[str] = []  # 栈：列表末尾是“当前这发”，开枪/啤酒从末尾 pop
        self.known_next_shell: str | None = None
        self.saw_active = False
        self.round = 0
        self.phase: Phase | None = None
        self.started = False
        self.history: list[str] = []

    # ------------------------------------------------------------------ 生命周期
    def start(self) -> "BuckshotGame":
        """开始游戏：第 1 回合装弹并进入玩家回合（若玩家被跳过则直接进入庄家回合）。"""
        if self.started:
            raise RuntimeError("游戏已经开始过了")
        self.started = True
        self.round = 1
        self.reload_shells()
        self._enter_phase(Phase.PLAYER)
        return self

    @property
    def current_actor(self) -> PlayerState | None:
        if self.phase is Phase.PLAYER:
            return self.player
        if self.phase is Phase.DEALER:
            return self.dealer
        return None

    @property
    def winner(self) -> str | None:
        """未结束时返回 None；玩家胜 'player'，庄家胜 'dealer'，平局 'draw'。"""
        if not self.started:
            return None
        if self.player.hp <= 0 and self.dealer.hp <= 0:
            return "draw"
        if self.dealer.hp <= 0:
            return "player"
        if self.player.hp <= 0:
            return "dealer"
        if self.phase is Phase.FINISHED:
            return "draw"  # 只可能是达到 max_rounds
        return None

    @property
    def is_over(self) -> bool:
        return self.winner is not None

    def finish_turn(self) -> None:
        """当前行动者的回合已经结束时调用（开了一枪导致 turn_over，或提前结束）。"""
        if self.phase is None or self.phase is Phase.FINISHED:
            return
        # 有人 HP 归零：直接结束，不再让庄家补刀，也不进入下一回合
        if self.player.hp <= 0 or self.dealer.hp <= 0:
            self.phase = Phase.FINISHED
            return
        if self.phase is Phase.PLAYER:
            self._enter_phase(Phase.DEALER)
        else:
            self._end_round()
            # _end_round 只负责推进回合/判平局；进入下一回合时还要消耗玩家的跳过标记
            if self.phase is Phase.PLAYER:
                self._enter_phase(Phase.PLAYER)

    def _end_round(self) -> None:
        """庄家回合结束：检查回合上限，否则进入下一回合的玩家阶段。"""
        if self.player.hp <= 0 or self.dealer.hp <= 0:
            self.phase = Phase.FINISHED
            return
        if self.round >= self.max_rounds:
            self._log(f"达到最大回合数 {self.max_rounds}，判定为平局")
            self.phase = Phase.FINISHED
            return
        self.round += 1
        self.phase = Phase.PLAYER

    def _enter_phase(self, phase: Phase) -> None:
        """进入某个阶段，并自动消耗被手铐跳过的回合。"""
        self.phase = phase
        while True:
            if self.phase is Phase.FINISHED:
                return
            if self.phase is Phase.PLAYER:
                if self.player.skipped_next_turn:
                    self.player.skipped_next_turn = False
                    self._log("Player 本回合被手铐跳过")
                    self.phase = Phase.DEALER
                    continue
                return
            if self.phase is Phase.DEALER:
                if self.dealer.skipped_next_turn:
                    self.dealer.skipped_next_turn = False
                    self._log("Dealer 本回合被手铐跳过")
                    self._end_round()
                    continue
                return
            return

    # ------------------------------------------------------------------ 装弹
    def reload_shells(self) -> None:
        """重新装弹并发道具。随机数调用顺序与旧版保持一致，seed 可复现。"""
        live_cnt = self.rng.randint(1, 4)
        blank_cnt = self.rng.randint(1, 4)
        self.shells = [LIVE] * live_cnt + [BLANK] * blank_cnt
        self.rng.shuffle(self.shells)
        self.known_next_shell = None
        self.saw_active = False
        for player in (self.player, self.dealer):
            new_items = [self.rng.choice(ALL_ITEMS) for _ in range(2)]
            player.items.extend(new_items)
            if len(player.items) > MAX_ITEMS:
                del player.items[MAX_ITEMS:]  # 与原版 p.items[:6] 等价
        self._log(
            f"[装弹] 共 {len(self.shells)} 发（实弹 {live_cnt}，空包弹 {blank_cnt}）"
        )

    # ------------------------------------------------------------------ 合法动作
    def legal_actions(self, actor: PlayerState) -> list[str]:
        """返回当前行动者的合法动作列表（顺序确定，便于复现和写进提示词）。

        射击动作按目标命名：玩家能选 shoot_dealer / shoot_self，
        庄家能选 shoot_player / shoot_self。
        """
        if actor is self.player:
            actions = ["shoot_dealer", "shoot_self"]
        else:
            actions = ["shoot_player", "shoot_self"]
        # 按 ALL_ITEMS 的固定顺序遍历，而不是旧版的 set(actor.items)（跨进程顺序不稳定）
        for item in ALL_ITEMS:
            if item not in actor.items:
                continue
            if item == "magnifying_glass" and self.known_next_shell is not None:
                continue
            actions.append(f"use:{item}")
        return actions

    # ------------------------------------------------------------------ 动作
    def apply_action(self, action: str) -> ActionResult:
        """为“当前行动者”执行一个动作。

        只接受 legal_actions 中的动作；非法动作不改变任何状态。
        """
        actor = self.current_actor
        if actor is None:
            return ActionResult(
                actor="",
                action=action,
                valid=False,
                description="游戏已结束或尚未开始",
            )
        if not self.shells:
            self.reload_shells()

        legal = self.legal_actions(actor)
        if action not in legal:
            return self._invalid(actor, action)

        opponent = self.player if actor is self.dealer else self.dealer

        if action.startswith("use:"):
            item = action.split(":", 1)[1]
            actor.items.remove(item)
            if item == "magnifying_glass":
                self.known_next_shell = self.shells[-1]
                msg = (
                    f"{actor.name} 使用放大镜，看到当前子弹是 "
                    f"{self.known_next_shell}"
                )
            elif item == "beer":
                popped = self.shells.pop()
                self.known_next_shell = None
                msg = f"{actor.name} 喝下啤酒，退掉了当前子弹（{popped}）"
                if not self.shells:
                    self.reload_shells()
            elif item == "cigarettes":
                before = actor.hp
                actor.hp = min(actor.max_hp, actor.hp + 1)
                msg = f"{actor.name} 抽烟回血：{before} -> {actor.hp}"
            elif item == "handsaw":
                self.saw_active = True
                msg = f"{actor.name} 锯短枪管，本次射击伤害翻倍"
            elif item == "handcuffs":
                opponent.skipped_next_turn = True
                msg = f"{actor.name} 使用手铐，{opponent.name} 下回合将被跳过"
            else:  # ALL_ITEMS 之外的用途在 legal_actions 里就不可能通过
                actor.items.append(item)
                return self._invalid(actor, action)
            self._log(msg)
            return ActionResult(
                actor=actor.name,
                action=action,
                valid=True,
                description=msg,
                turn_over=False,
                event="item",
                item=item,
            )

        # ---- 开枪 ----
        if action == "shoot_self":
            target = actor
        elif action == "shoot_dealer":
            target = self.dealer  # 只有玩家能选；语义就是打庄家
        else:  # shoot_player：只有庄家能选；语义就是打玩家
            target = self.player

        shell = self.shells.pop()
        self.known_next_shell = None
        damage = 2 if self.saw_active else 1
        self.saw_active = False  # 无论实弹/空包弹，锯子效果都会被消耗
        shooting_self = target is actor

        if shell == LIVE:
            target.hp = max(0, target.hp - damage)
            if shooting_self:
                msg = (
                    f"{actor.name} 向自己开枪 -> 实弹！受到 {damage} 点伤害"
                    f"（剩 {target.hp} HP）"
                )
            else:
                msg = (
                    f"{actor.name} 向 {target.name} 开枪 -> 实弹！造成 {damage} 点伤害"
                    f"（{target.name} 剩 {target.hp} HP）"
                )
            turn_over = True
            event = "shot_live"
        else:
            damage = 0
            if shooting_self:
                msg = f"{actor.name} 向自己开枪 -> 空包弹！获得额外行动机会"
                turn_over = False
            else:
                msg = f"{actor.name} 向 {target.name} 开枪 -> 空包弹"
                turn_over = True
            event = "shot_blank"

        self._log(msg)
        # 弹尽且双方都活着：自动重装（会补道具）。死亡时不重装。
        if not self.shells and self.player.hp > 0 and self.dealer.hp > 0:
            self.reload_shells()
        return ActionResult(
            actor=actor.name,
            action=action,
            valid=True,
            description=msg,
            turn_over=turn_over,
            event=event,
            shell=shell,
            target=target.name,
            damage=damage,
        )

    def _invalid(self, actor: PlayerState, action: str) -> ActionResult:
        """生成非法动作的说明，不修改任何状态。"""
        description = f"非法动作: {action}"
        if action.startswith("use:"):
            item = action.split(":", 1)[1]
            if item not in actor.items:
                description = f"你没有道具 {item}"
            elif item == "magnifying_glass" and self.known_next_shell is not None:
                description = "当前子弹已经知道，无需再次使用放大镜"
        return ActionResult(
            actor=actor.name,
            action=action,
            valid=False,
            description=description,
            turn_over=False,
            event="invalid",
        )

    # ------------------------------------------------------------------ 其他
    def _log(self, message: str) -> None:
        self.history.append(message)
