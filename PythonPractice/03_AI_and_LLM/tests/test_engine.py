"""规则引擎单元测试（标准库 unittest，不依赖 pytest / 网络 / OpenAI）。"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from buckshot.dealer import dealer_policy
from buckshot.engine import ALL_ITEMS, BLANK, LIVE, MAX_ITEMS, Phase, BuckshotGame


def new_game(seed: int = 1234, **kwargs) -> BuckshotGame:
    return BuckshotGame(seed=seed, **kwargs).start()


class ReloadTests(unittest.TestCase):
    def test_seed_is_reproducible(self) -> None:
        first = new_game(seed=7)
        second = new_game(seed=7)
        self.assertEqual(first.shells, second.shells)
        self.assertEqual(first.player.items, second.player.items)
        self.assertEqual(first.dealer.items, second.dealer.items)

    def test_reload_counts_and_items(self) -> None:
        for seed in range(30):
            game = new_game(seed=seed)
            live = game.shells.count(LIVE)
            blank = game.shells.count(BLANK)
            self.assertTrue(1 <= live <= 4, f"seed={seed} live={live}")
            self.assertTrue(1 <= blank <= 4, f"seed={seed} blank={blank}")
            self.assertEqual(len(game.shells), live + blank)
            self.assertTrue(set(game.shells) <= {LIVE, BLANK})
            self.assertEqual(len(game.player.items), 2)
            self.assertEqual(len(game.dealer.items), 2)
            self.assertTrue(set(game.player.items) <= set(ALL_ITEMS))

    def test_items_are_capped_at_six_and_keep_first_six(self) -> None:
        game = new_game(seed=1)
        game.player.items = ["beer"] * 5
        game.reload_shells()
        self.assertEqual(len(game.player.items), MAX_ITEMS)
        self.assertEqual(game.player.items[:5], ["beer"] * 5)

    def test_reload_clears_known_shell_and_saw(self) -> None:
        game = new_game(seed=2)
        game.known_next_shell = LIVE
        game.saw_active = True
        game.reload_shells()
        self.assertIsNone(game.known_next_shell)
        self.assertFalse(game.saw_active)

    def test_starting_hp_is_configurable(self) -> None:
        game = new_game(seed=3, starting_hp=5)
        self.assertEqual(game.player.hp, 5)
        self.assertEqual(game.player.max_hp, 5)
        self.assertEqual(game.dealer.hp, 5)


class LegalActionTests(unittest.TestCase):
    def test_base_actions_by_actor(self) -> None:
        game = new_game(seed=3)
        game.player.items = []
        game.dealer.items = []
        self.assertEqual(
            game.legal_actions(game.player), ["shoot_dealer", "shoot_self"]
        )
        self.assertEqual(
            game.legal_actions(game.dealer), ["shoot_player", "shoot_self"]
        )

    def test_items_add_deterministic_unique_actions(self) -> None:
        game = new_game(seed=4)
        game.player.items = ["beer", "magnifying_glass", "beer", "handsaw"]
        self.assertEqual(
            game.legal_actions(game.player),
            [
                "shoot_dealer",
                "shoot_self",
                "use:magnifying_glass",
                "use:beer",
                "use:handsaw",
            ],
        )

    def test_magnifier_is_hidden_once_shell_is_known(self) -> None:
        game = new_game(seed=5)
        game.player.items = ["magnifying_glass"]
        self.assertIn("use:magnifying_glass", game.legal_actions(game.player))
        game.known_next_shell = LIVE
        self.assertNotIn("use:magnifying_glass", game.legal_actions(game.player))


class ItemEffectTests(unittest.TestCase):
    def test_magnifying_glass_reveals_current_shell(self) -> None:
        game = new_game(seed=10)
        game.player.items = ["magnifying_glass"]
        game.shells = ["blank", LIVE]  # 末尾是当前这发
        result = game.apply_action("use:magnifying_glass")
        self.assertTrue(result.valid)
        self.assertFalse(result.turn_over)
        self.assertEqual(game.known_next_shell, LIVE)
        self.assertEqual(game.player.items, [])
        self.assertIs(game.current_actor, game.player)

    def test_second_magnifier_rejected_when_shell_already_known(self) -> None:
        game = new_game(seed=10)
        game.player.items = ["magnifying_glass", "magnifying_glass"]
        game.shells = ["blank", LIVE]
        first = game.apply_action("use:magnifying_glass")
        self.assertTrue(first.valid)
        second = game.apply_action("use:magnifying_glass")
        self.assertFalse(second.valid)
        self.assertIn("无需", second.description)
        self.assertEqual(game.player.items, ["magnifying_glass"])

    def test_beer_removes_current_shell_and_clears_known(self) -> None:
        game = new_game(seed=11)
        game.player.items = ["beer"]
        game.shells = [LIVE, BLANK]
        game.known_next_shell = LIVE
        result = game.apply_action("use:beer")
        self.assertTrue(result.valid)
        self.assertFalse(result.turn_over)
        self.assertEqual(game.shells, [LIVE])
        self.assertIsNone(game.known_next_shell)
        self.assertEqual(game.player.items, [])
        self.assertIs(game.current_actor, game.player)

    def test_beer_on_last_shell_triggers_reload(self) -> None:
        game = new_game(seed=12)
        game.player.items = ["beer"]
        game.shells = [LIVE]
        calls = {"count": 0}
        original = game.reload_shells

        def counting_reload() -> None:
            calls["count"] += 1
            original()

        game.reload_shells = counting_reload  # type: ignore[method-assign]
        result = game.apply_action("use:beer")
        self.assertTrue(result.valid)
        self.assertEqual(calls["count"], 1)
        self.assertGreaterEqual(len(game.shells), 2)

    def test_cigarettes_heal_capped_at_max_hp(self) -> None:
        game = new_game(seed=13)
        game.player.hp = 2
        game.player.items = ["cigarettes"]
        healed = game.apply_action("use:cigarettes")
        self.assertTrue(healed.valid)
        self.assertEqual(game.player.hp, 3)
        self.assertEqual(game.player.items, [])

        # 边界：满血时仍允许使用（消耗道具，HP 不变），延续旧版行为
        game.player.items = ["cigarettes"]
        wasted = game.apply_action("use:cigarettes")
        self.assertTrue(wasted.valid)
        self.assertEqual(game.player.hp, 3)
        self.assertEqual(game.player.items, [])
        self.assertFalse(wasted.turn_over)

    def test_handsaw_doubles_next_shot_then_resets(self) -> None:
        game = new_game(seed=14)
        game.player.items = ["handsaw"]
        game.dealer.hp = 3
        game.player.hp = 3
        game.shells = [LIVE]
        saw = game.apply_action("use:handsaw")
        self.assertTrue(saw.valid)
        self.assertTrue(game.saw_active)
        self.assertFalse(saw.turn_over)

        shot = game.apply_action("shoot_dealer")
        self.assertTrue(shot.valid)
        self.assertEqual(shot.damage, 2)
        self.assertEqual(shot.shell, LIVE)
        self.assertEqual(game.dealer.hp, 1)
        self.assertFalse(game.saw_active)
        self.assertTrue(shot.turn_over)

    def test_handsaw_is_consumed_even_by_blank_shot(self) -> None:
        game = new_game(seed=15)
        game.player.items = ["handsaw"]
        game.dealer.hp = 3
        game.shells = [BLANK]
        game.apply_action("use:handsaw")
        shot = game.apply_action("shoot_dealer")
        self.assertEqual(shot.damage, 0)
        self.assertEqual(game.dealer.hp, 3)
        self.assertFalse(game.saw_active)

    def test_using_handsaw_twice_stays_active_and_consumes_both(self) -> None:
        game = new_game(seed=16)
        game.player.items = ["handsaw", "handsaw"]
        game.shells = [LIVE]
        self.assertTrue(game.apply_action("use:handsaw").valid)
        self.assertTrue(game.apply_action("use:handsaw").valid)
        self.assertTrue(game.saw_active)
        self.assertEqual(game.player.items, [])

    def test_handcuffs_make_dealer_skip_next_turn(self) -> None:
        game = new_game(seed=17)
        game.player.items = ["handcuffs"]
        game.dealer.hp = 3
        game.player.hp = 3
        game.shells = [LIVE]

        cuffs = game.apply_action("use:handcuffs")
        self.assertTrue(cuffs.valid)
        self.assertFalse(cuffs.turn_over)
        self.assertTrue(game.dealer.skipped_next_turn)

        shot = game.apply_action("shoot_dealer")
        self.assertTrue(shot.valid)
        self.assertTrue(shot.turn_over)
        self.assertEqual(game.dealer.hp, 2)
        game.finish_turn()

        # 庄家被跳过：直接进入下一回合的玩家，骰子/手牌不因庄家行动而变化
        self.assertFalse(game.dealer.skipped_next_turn)
        self.assertEqual(game.round, 2)
        self.assertIs(game.current_actor, game.player)
        self.assertTrue(
            any("Dealer 本回合被手铐跳过" in line for line in game.history)
        )

    def test_invalid_actions_do_not_change_state(self) -> None:
        game = new_game(seed=18)
        game.player.items = ["beer"]
        game.dealer.items = []
        game.shells = [LIVE, BLANK]
        before = (
            list(game.shells),
            list(game.player.items),
            game.player.hp,
            game.dealer.hp,
            game.round,
            game.known_next_shell,
            game.saw_active,
        )
        for action in ("use:teleport", "use:handsaw", "shoot_player", "dance", ""):
            result = game.apply_action(action)
            self.assertFalse(result.valid, action)
            self.assertFalse(result.turn_over)
            self.assertEqual(result.event, "invalid")
        after = (
            list(game.shells),
            list(game.player.items),
            game.player.hp,
            game.dealer.hp,
            game.round,
            game.known_next_shell,
            game.saw_active,
        )
        self.assertEqual(before, after)

    def test_missing_item_message(self) -> None:
        game = new_game(seed=19)
        game.player.items = []
        result = game.apply_action("use:beer")
        self.assertFalse(result.valid)
        self.assertIn("没有道具", result.description)


class ShootingAndTurnFlowTests(unittest.TestCase):
    def test_blank_self_shot_continues_turn(self) -> None:
        game = new_game(seed=20)
        game.player.items = []
        game.dealer.items = []
        game.shells = [BLANK]
        game.known_next_shell = LIVE
        result = game.apply_action("shoot_self")
        self.assertTrue(result.valid)
        self.assertEqual(result.shell, BLANK)
        self.assertEqual(result.target, "Player")
        self.assertFalse(result.turn_over)
        self.assertEqual(game.player.hp, 3)
        self.assertIs(game.current_actor, game.player)
        self.assertIs(game.phase, Phase.PLAYER)
        self.assertIsNone(game.known_next_shell)
        # 打完最后一发空包弹且双方存活 -> 立即重装
        self.assertGreaterEqual(len(game.shells), 2)
        self.assertTrue(any("[装弹]" in line for line in game.history[-2:]))

    def test_live_self_shot_ends_turn(self) -> None:
        game = new_game(seed=21)
        game.player.items = []
        game.dealer.items = []
        game.shells = [LIVE]
        result = game.apply_action("shoot_self")
        self.assertTrue(result.valid)
        self.assertEqual(result.shell, LIVE)
        self.assertTrue(result.turn_over)
        self.assertEqual(game.player.hp, 2)
        self.assertEqual(result.damage, 1)
        game.finish_turn()
        self.assertIs(game.current_actor, game.dealer)

    def test_shooting_dealer_live_damages_dealer_and_ends_turn(self) -> None:
        game = new_game(seed=22)
        game.dealer.hp = 3
        game.shells = [LIVE]
        result = game.apply_action("shoot_dealer")
        self.assertTrue(result.valid)
        self.assertEqual(result.target, "Dealer")
        self.assertEqual(result.damage, 1)
        self.assertEqual(game.dealer.hp, 2)
        self.assertEqual(game.player.hp, 3)
        self.assertTrue(result.turn_over)

    def test_shooting_dealer_blank_ends_turn_without_damage(self) -> None:
        game = new_game(seed=23)
        game.dealer.hp = 3
        game.shells = [BLANK]
        result = game.apply_action("shoot_dealer")
        self.assertTrue(result.valid)
        self.assertEqual(result.shell, BLANK)
        self.assertEqual(result.damage, 0)
        self.assertEqual(game.dealer.hp, 3)
        self.assertTrue(result.turn_over)

    def test_dealer_shoots_player_not_self(self) -> None:
        """回归测试：旧版庄家 shoot_dealer 会打自己，修复后应打玩家。"""
        game = new_game(seed=24)
        game.finish_turn()  # 进入庄家回合
        game.dealer.items = []
        game.dealer.hp = 3
        game.player.hp = 3
        game.shells = [LIVE]

        action = dealer_policy(game)
        self.assertEqual(action, "shoot_player")
        result = game.apply_action(action)
        self.assertTrue(result.valid)
        self.assertEqual(result.target, "Player")
        self.assertEqual(game.player.hp, 2)
        self.assertEqual(game.dealer.hp, 3)
        self.assertTrue(result.turn_over)

    def test_hp_floor_is_zero_and_player_loss_detected(self) -> None:
        game = new_game(seed=25)
        game.player.items = []
        game.dealer.items = []
        game.player.hp = 1
        game.shells = [LIVE]
        result = game.apply_action("shoot_self")
        self.assertTrue(result.valid)
        self.assertEqual(game.player.hp, 0)
        self.assertEqual(game.winner, "dealer")
        self.assertTrue(game.is_over)
        game.finish_turn()
        self.assertIs(game.phase, Phase.FINISHED)
        self.assertIsNone(game.current_actor)

    def test_player_win_detected_when_dealer_hp_reaches_zero(self) -> None:
        game = new_game(seed=26)
        game.dealer.hp = 1
        game.shells = [LIVE]
        result = game.apply_action("shoot_dealer")
        self.assertTrue(result.valid)
        self.assertEqual(game.dealer.hp, 0)
        self.assertEqual(game.winner, "player")
        game.finish_turn()
        self.assertIs(game.phase, Phase.FINISHED)
        self.assertIsNone(game.current_actor)

    def test_draw_when_max_rounds_reached(self) -> None:
        game = new_game(seed=27, max_rounds=1)
        game.player.items = ["handcuffs"]
        game.dealer.items = []
        game.player.hp = 3
        game.dealer.hp = 3
        game.shells = [BLANK]
        self.assertTrue(game.apply_action("use:handcuffs").valid)
        shot = game.apply_action("shoot_dealer")
        self.assertTrue(shot.turn_over)
        self.assertEqual(game.dealer.hp, 3)  # 空包弹，不扣血
        game.finish_turn()  # 庄家被跳过，回合数 1 达到上限
        self.assertEqual(game.round, 1)
        self.assertIs(game.phase, Phase.FINISHED)
        self.assertEqual(game.winner, "draw")
        self.assertIsNone(game.current_actor)

    def test_round_advances_after_dealer_turn(self) -> None:
        game = new_game(seed=28, max_rounds=5)
        game.player.items = []
        game.dealer.items = []
        game.shells = [BLANK]
        self.assertTrue(game.apply_action("shoot_dealer").valid)  # 玩家空枪结束回合
        game.finish_turn()
        self.assertIs(game.current_actor, game.dealer)

        game.shells = [LIVE]
        dealer_shot = game.apply_action("shoot_player")
        self.assertTrue(dealer_shot.valid)
        self.assertTrue(dealer_shot.turn_over)
        self.assertEqual(game.player.hp, 2)
        game.finish_turn()
        self.assertEqual(game.round, 2)
        self.assertIs(game.current_actor, game.player)

    def test_skipped_player_loses_turn(self) -> None:
        game = new_game(seed=29, max_rounds=5)
        game.finish_turn()  # 进入庄家回合
        game.dealer.items = ["handcuffs"]
        game.player.skipped_next_turn = False
        game.shells = [BLANK]

        cuffs = game.apply_action("use:handcuffs")
        self.assertTrue(cuffs.valid)
        self.assertTrue(game.player.skipped_next_turn)
        shot = game.apply_action("shoot_player")
        self.assertTrue(shot.turn_over)
        game.finish_turn()  # 第 2 回合本应轮到玩家，但被手铐跳过

        self.assertFalse(game.player.skipped_next_turn)
        self.assertEqual(game.round, 2)
        self.assertIs(game.current_actor, game.dealer)
        self.assertTrue(
            any("Player 本回合被手铐跳过" in line for line in game.history)
        )

    def test_player_skipped_at_game_start(self) -> None:
        game = BuckshotGame(seed=30, max_rounds=5)
        game.player.skipped_next_turn = True
        game.start()
        self.assertFalse(game.player.skipped_next_turn)
        self.assertEqual(game.round, 1)
        self.assertIs(game.current_actor, game.dealer)

    def test_dealer_turn_is_not_truncated_after_six_actions(self) -> None:
        """回归测试：旧版 guard<6 会在庄家连续使用道具后掐断回合。"""
        game = new_game(seed=31, max_rounds=5)
        game.finish_turn()  # 进入庄家回合
        game.player.hp = 3
        game.dealer.hp = 3
        game.dealer.items = ["handsaw"] * 6
        game.player.items = []
        game.saw_active = False
        game.known_next_shell = None
        game.shells = [LIVE] * 4 + [BLANK] * 2  # 实弹占比 4/6 >= 0.6

        actions: list[str] = []
        while game.current_actor is game.dealer:
            action = dealer_policy(game)
            result = game.apply_action(action)
            self.assertTrue(result.valid, (action, result.description))
            actions.append(action)
            if result.turn_over:
                game.finish_turn()

        self.assertEqual(actions[:6], ["use:handsaw"] * 6)
        self.assertEqual(actions[6], "shoot_player")
        self.assertEqual(len(actions), 7)
        self.assertEqual(game.round, 2)
        self.assertIs(game.current_actor, game.player)

    def test_dealer_policy_choices(self) -> None:
        game = new_game(seed=32)
        game.finish_turn()
        game.dealer.skipped_next_turn = False

        game.dealer.hp = 2
        game.dealer.items = ["cigarettes"]
        game.shells = [BLANK]
        self.assertEqual(dealer_policy(game), "use:cigarettes")

        game.dealer.hp = 3
        game.dealer.items = ["handsaw"]
        game.shells = [LIVE, LIVE, LIVE, BLANK, BLANK]
        self.assertEqual(dealer_policy(game), "use:handsaw")

        game.dealer.items = []
        game.shells = [LIVE, LIVE]
        self.assertEqual(dealer_policy(game), "shoot_player")

        game.shells = [BLANK, BLANK]
        self.assertEqual(dealer_policy(game), "shoot_self")


if __name__ == "__main__":
    unittest.main()
