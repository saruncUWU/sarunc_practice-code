"""庄家策略：确定性规则，无随机、无网络，只选合法动作。

主要逻辑沿用旧版 dealer_policy：
1. 自己不满血且有香烟 → 抽烟；
2. 有锯子且膛内实弹占比 >= 60% → 锯枪；
3. 实弹概率 >= 50% → 开枪打对手；否则打自己（空包可继续行动）。
旧版“打对手”返回 shoot_dealer，但引擎把庄家的 shoot_dealer 解析成了打自己（已修）。
现在射击动作按目标命名，庄家打对手是 shoot_player。
"""

from __future__ import annotations

from .engine import LIVE, BuckshotGame


def dealer_policy(game: BuckshotGame) -> str:
    """返回庄家的下一个动作。调用时应当轮到庄家行动。"""
    dealer = game.dealer
    legal = game.legal_actions(dealer)

    if dealer.hp < dealer.max_hp and "use:cigarettes" in legal:
        return "use:cigarettes"

    # 旧版在空弹夹时会先重装；这里保留同样的防御，正常流程下不会走到。
    if not game.shells:
        game.reload_shells()
        legal = game.legal_actions(dealer)

    total = len(game.shells)
    live = game.shells.count(LIVE)

    if "use:handsaw" in legal and live >= total * 0.6:
        return "use:handsaw"
    if live / total >= 0.5:
        return "shoot_player"
    if "shoot_self" in legal:
        return "shoot_self"
    return "shoot_player"
