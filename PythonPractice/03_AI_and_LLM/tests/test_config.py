"""配置加载与校验测试。"""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from buckshot.config import config_from_dict, load_config


def valid_dict() -> dict:
    return {
        "base_url": "http://localhost:11434/v1",
        "api_key": "ollama",
        "timeout_s": 30,
        "max_rounds": 10,
        "starting_hp": 3,
        "games": 2,
        "seed_base": 1000,
        "max_attempts": 3,
        "results_dir": "results",
        "variants": [
            {"label": "a", "model": "qwen3:8b", "temperature": 0.2, "prompt": "baseline"}
        ],
    }


class ConfigTests(unittest.TestCase):
    def test_valid_config(self) -> None:
        data = valid_dict()
        data["variants"].append(
            {
                "label": "b",
                "model": "qwen3.5:4b",
                "prompt": "cautious",
                # temperature 省略时使用默认值 0.2
            }
        )
        config = config_from_dict(data)
        self.assertEqual(config.base_url, "http://localhost:11434/v1")
        self.assertEqual(config.games, 2)
        self.assertEqual(config.seed_base, 1000)
        self.assertEqual(len(config.variants), 2)
        self.assertEqual(config.variants[1].temperature, 0.2)
        self.assertEqual(config.variants[1].prompt, "cautious")

    def test_defaults_when_optional_fields_missing(self) -> None:
        config = config_from_dict(
            {"variants": [{"label": "a", "model": "m"}]}
        )
        self.assertEqual(config.max_rounds, 40)
        self.assertEqual(config.games, 3)
        self.assertEqual(config.seed_base, 1000)
        self.assertEqual(config.max_attempts, 3)
        self.assertEqual(config.results_dir, "results")
        self.assertIsNone(config.reasoning_effort)
        self.assertEqual(config.variants[0].prompt, "baseline")
        self.assertEqual(config.variants[0].temperature, 0.2)

    def test_reasoning_effort_is_validated(self) -> None:
        enabled = valid_dict()
        enabled["reasoning_effort"] = "none"
        self.assertEqual(config_from_dict(enabled).reasoning_effort, "none")
        for bad in ("", "   ", 123):
            data = valid_dict()
            data["reasoning_effort"] = bad
            with self.assertRaises(ValueError):
                config_from_dict(data)

    def test_rejects_unknown_top_level_field(self) -> None:
        data = valid_dict()
        data["game"] = 5  # 拼写错误
        with self.assertRaises(ValueError):
            config_from_dict(data)

    def test_rejects_bad_values(self) -> None:
        for mutate in (
            lambda d: d.update(games=0),
            lambda d: d.update(max_rounds=0),
            lambda d: d.update(max_attempts=0),
            lambda d: d.update(timeout_s=0),
            lambda d: d.update(variants=[]),
            lambda d: d.update(seed_base="1000"),
            lambda d: d["variants"][0].update(temperature=-0.1),
            lambda d: d["variants"][0].update(prompt="unknown_prompt"),
            lambda d: d["variants"][0].update(model=""),
            lambda d: d["variants"][0].pop("label"),
            lambda d: d["variants"][0].update(extra=1),
        ):
            data = valid_dict()
            mutate(data)
            with self.assertRaises(ValueError):
                config_from_dict(data)

    def test_duplicate_labels_rejected(self) -> None:
        data = valid_dict()
        data["variants"].append(dict(data["variants"][0]))
        with self.assertRaises(ValueError):
            config_from_dict(data)

    def test_hash_changes_with_experiment_but_not_api_key(self) -> None:
        base = config_from_dict(valid_dict())
        same_but_key = config_from_dict({**valid_dict(), "api_key": "another-key"})
        self.assertEqual(base.config_hash(), same_but_key.config_hash())

        other_games = config_from_dict({**valid_dict(), "games": 3})
        self.assertNotEqual(base.config_hash(), other_games.config_hash())

        other_prompt = valid_dict()
        other_prompt["variants"][0]["prompt"] = "cautious"
        self.assertNotEqual(
            base.config_hash(), config_from_dict(other_prompt).config_hash()
        )

    def test_snapshot_has_no_api_key(self) -> None:
        config = config_from_dict(valid_dict())
        self.assertNotIn("api_key", config.snapshot())

    def test_load_config_roundtrip(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "exp.json"
            path.write_text(json.dumps(valid_dict()), encoding="utf-8")
            config = load_config(path)
            self.assertEqual(config.games, 2)
            self.assertEqual(config.variants[0].model, "qwen3:8b")

    def test_load_config_missing_file(self) -> None:
        with self.assertRaises(FileNotFoundError):
            load_config("definitely-not-exists.json")


if __name__ == "__main__":
    unittest.main()
