"""提示词与观测文本。

为什么单独成模块：
- 提示词是实验变量之一。按 prompt_id 管理，并给每个版本一个内容 hash，
  这样每局结果能准确对应到“当时用的提示词”，对比实验才有意义；
- 做“提示词策略对比”时只改这里和配置，不需要动 runner。

当前有两个策略：
- baseline：尽量保留旧版的系统提示词，方便和旧结果对照；
- cautious：在同样规则下增加具体的概率/道具使用建议，用来做提示词对比实验。
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass

from .engine import BLANK, LIVE, BuckshotGame


@dataclass(frozen=True)
class PromptSpec:
    prompt_id: str
    version: str
    system_prompt: str

    @property
    def content_hash(self) -> str:
        return hashlib.sha256(self.system_prompt.encode("utf-8")).hexdigest()[:12]


SYSTEM_PROMPT_BASELINE = """你是一个玩《恶魔轮盘》（Buckshot Roulette）的 AI 玩家。
规则要点：
1. 霰弹枪膛内有若干实弹（live）和空包弹（blank），发射顺序随机。
2. 你的回合可以选择：
   - 使用道具：use:magnifying_glass（查看当前这发）、use:beer（退掉当前这发）、use:cigarettes（回1血）、use:handsaw（本次射击伤害翻倍）、use:handcuffs（跳过庄家下回合）。
   - 开枪射击：shoot_dealer（打庄家）或 shoot_self（打自己，若为空包弹可继续行动）。
3. 必须严格输出合法 JSON，不要输出多余解释：
{"thought": "简短推理", "action": "动作名"}
/no_think"""


SYSTEM_PROMPT_CAUTIOUS = """你是一个玩《恶魔轮盘》（Buckshot Roulette）的 AI 玩家，目标是尽快把庄家 HP 打到 0，同时保住自己的 HP。

规则要点：
1. 膛内只有实弹（live）和空包弹（blank），发射顺序随机；每次重装后你能看到剩余实弹/空包弹数量。
2. 你的回合可以连续行动：使用道具不会结束回合；向庄家开枪（无论实弹/空包弹）或实弹打自己会结束本回合；空包弹打自己后继续行动。
3. 可用道具（只能在“当前合法动作”里列出的才能用）：
   - use:magnifying_glass 查看当前这发子弹；
   - use:beer 退掉当前这发子弹；
   - use:cigarettes 回复 1 点 HP（不超过上限）；
   - use:handsaw 让下一次射击伤害翻倍（空枪也会消耗）；
   - use:handcuffs 让庄家跳过他的下一个回合。
4. 动作只有：shoot_dealer、shoot_self，以及 use:<道具名>。

决策建议：
- 先综合“当前这发已知状态”、剩余实弹/空包弹数量、近期事件，判断当前这发是实弹的概率。
- 已知是空包弹时，优先 shoot_self：可以继续行动，还能消耗掉这发空包弹。
- 实弹概率高时优先 shoot_dealer；手里有手铐/锯子且判断当前是实弹时，可以先用手铐、锯子再开枪。
- 有放大镜时先用再决定；HP 不满且有香烟时可以先用。
- 只从合法动作里选择，不要编造动作；已经被用掉的子弹情报不会保留，不要假设还知道。
- 不要盲目连续自击：只有空包弹概率明显更高时才 shoot_self。

输出要求：只输出一个合法 JSON 对象，不要输出 Markdown 代码块或额外文字：
{"thought": "简短推理", "action": "动作名"}
/no_think"""


PROMPTS: dict[str, PromptSpec] = {
    "baseline": PromptSpec("baseline", "v1", SYSTEM_PROMPT_BASELINE),
    "cautious": PromptSpec("cautious", "v1", SYSTEM_PROMPT_CAUTIOUS),
}


def get_prompt(prompt_id: str) -> PromptSpec:
    if prompt_id not in PROMPTS:
        available = ", ".join(sorted(PROMPTS))
        raise KeyError(f"未知的提示词 {prompt_id!r}，可选：{available}")
    return PROMPTS[prompt_id]


def render_observation(game: BuckshotGame) -> str:
    """把当前游戏状态渲染成给 LLM 的观测文本（玩家视角）。

    与旧版 observation_text 基本一致；这里的“合法动作”来自新的游戏引擎，
    玩家看到的动作语义不变：shoot_dealer = 打庄家，shoot_self = 打自己。
    """
    live_left = game.shells.count(LIVE)
    blank_left = game.shells.count(BLANK)
    known = game.known_next_shell if game.known_next_shell else "未知"
    recent = " | ".join(game.history[-6:]) if game.history else "无"
    return (
        f"回合: {game.round}\n"
        f"你的状态: HP {game.player.hp}/{game.player.max_hp}, 道具 {game.player.items}\n"
        f"庄家状态: HP {game.dealer.hp}/{game.dealer.max_hp}, 道具 {game.dealer.items}\n"
        f"膛内剩余: {len(game.shells)} 发（实弹 {live_left}，空包弹 {blank_left}）\n"
        f"当前这发已知状态: {known} | 锯子生效中: {game.saw_active}\n"
        f"近期事件: {recent}\n"
        f"当前合法动作: {game.legal_actions(game.player)}"
    )


def build_messages(prompt_id: str, game: BuckshotGame, extra_hint: str = "") -> list[dict[str, str]]:
    """构造一次 chat completions 的 messages；extra_hint 用于失败后的校验提示。"""
    prompt = get_prompt(prompt_id)
    user_prompt = render_observation(game)
    if extra_hint:
        user_prompt += f"\n[系统校验提示] {extra_hint}"
    return [
        {"role": "system", "content": prompt.system_prompt},
        {"role": "user", "content": user_prompt},
    ]
