"""结构化输出解析测试。"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from buckshot.parsing import parse_action


class ParseSuccessTests(unittest.TestCase):
    def test_plain_json(self) -> None:
        parsed = parse_action('{"thought": "有实弹", "action": "shoot_dealer"}')
        self.assertIsNone(parsed.error)
        self.assertEqual(parsed.action, "shoot_dealer")
        self.assertEqual(parsed.thought, "有实弹")

    def test_fenced_json(self) -> None:
        raw = '```json\n{"thought": "t", "action": "shoot_self"}\n```'
        parsed = parse_action(raw)
        self.assertIsNone(parsed.error)
        self.assertEqual(parsed.action, "shoot_self")

    def test_uppercase_fence_and_extra_text(self) -> None:
        raw = '思考：\n```JSON\n{"thought": "t", "action": "use:beer"}\n```\n完毕。'
        parsed = parse_action(raw)
        self.assertIsNone(parsed.error)
        self.assertEqual(parsed.action, "use:beer")

    def test_braces_inside_thought_string(self) -> None:
        raw = '{"thought": "示例 {json} 没关好", "action": "shoot_dealer"}'
        parsed = parse_action(raw)
        self.assertIsNone(parsed.error)
        self.assertEqual(parsed.action, "shoot_dealer")
        self.assertEqual(parsed.thought, "示例 {json} 没关好")

    def test_multiple_objects_picks_one_with_action(self) -> None:
        raw = (
            '先看示例 {"note": "这不是答案"}，然后输出：\n'
            '{"thought": "打庄家", "action": "shoot_dealer"}'
        )
        parsed = parse_action(raw)
        self.assertIsNone(parsed.error)
        self.assertEqual(parsed.action, "shoot_dealer")

    def test_multiple_action_objects_picks_first(self) -> None:
        raw = '{"thought": "a", "action": "shoot_dealer"}\n{"thought": "b", "action": "shoot_self"}'
        parsed = parse_action(raw)
        self.assertIsNone(parsed.error)
        self.assertEqual(parsed.action, "shoot_dealer")

    def test_thought_is_optional_and_stripped(self) -> None:
        parsed = parse_action('{"action": "  shoot_self  "}')
        self.assertIsNone(parsed.error)
        self.assertEqual(parsed.action, "shoot_self")
        self.assertEqual(parsed.thought, "")

    def test_thought_null_is_treated_as_empty(self) -> None:
        parsed = parse_action('{"thought": null, "action": "shoot_dealer"}')
        self.assertIsNone(parsed.error)
        self.assertEqual(parsed.action, "shoot_dealer")
        self.assertEqual(parsed.thought, "")

    def test_bom_and_surrounding_whitespace(self) -> None:
        parsed = parse_action('\ufeff   {"thought": "t", "action": "shoot_dealer"}   \n')
        self.assertIsNone(parsed.error)
        self.assertEqual(parsed.action, "shoot_dealer")


class ParseFailureTests(unittest.TestCase):
    def test_none_and_empty(self) -> None:
        for raw in (None, "", "   \n\t "):
            parsed = parse_action(raw)
            self.assertEqual(parsed.error, "empty_response", repr(raw))
            self.assertEqual(parsed.action, "")

    def test_no_json_object(self) -> None:
        for raw in ("I will shoot the dealer", "绝对不是 JSON", "[1, 2, 3]"):
            parsed = parse_action(raw)
            self.assertEqual(parsed.error, "invalid_json", raw)

    def test_malformed_json(self) -> None:
        parsed = parse_action('{"thought": "t", "action": "shoot_dealer"')
        self.assertEqual(parsed.error, "invalid_json")

    def test_missing_action_field(self) -> None:
        parsed = parse_action('{"thought": "只有想法"}')
        self.assertEqual(parsed.error, "missing_field")

    def test_action_must_be_non_empty_string(self) -> None:
        for raw in (
            '{"action": 123}',
            '{"action": null}',
            '{"action": ""}',
            '{"action": "   "}',
            '{"action": ["shoot_dealer"]}',
        ):
            parsed = parse_action(raw)
            self.assertEqual(parsed.error, "invalid_action_field", raw)
            self.assertEqual(parsed.action, "")

    def test_thought_must_be_string_when_present(self) -> None:
        parsed = parse_action('{"thought": 123, "action": "shoot_dealer"}')
        self.assertEqual(parsed.error, "invalid_thought_field")
        self.assertEqual(parsed.action, "")


if __name__ == "__main__":
    unittest.main()
