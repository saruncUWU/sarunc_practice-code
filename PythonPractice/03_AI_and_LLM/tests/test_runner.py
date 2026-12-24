"""runner 测试：用脚本化的假 LLM 验证重试/兜底/异常/统计/续跑，全程离线。"""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from buckshot.config import ExperimentConfig, Variant
from buckshot.llm import LLMResponse
from buckshot.prompts import PROMPTS
from buckshot.results import read_jsonl
from buckshot.runner import run_experiment, run_game

VARIANT = Variant(label="fake-baseline", model="fake-model", temperature=0.0, prompt="baseline")


def make_config(**overrides) -> ExperimentConfig:
    values = dict(
        base_url="http://localhost:11434/v1",
        api_key="test",
        timeout_s=5.0,
        max_rounds=1,  # 测试里强制第 1 回合结束后平局，保证流程短且确定
        starting_hp=3,
        games=1,
        seed_base=1000,
        max_attempts=3,
        results_dir="results",
        variants=(VARIANT,),
    )
    values.update(overrides)
    return ExperimentConfig(**values)


def ok(action: str, thought: str = "t", latency: float = 0.5) -> LLMResponse:
    return LLMResponse(
        text=json.dumps({"thought": thought, "action": action}, ensure_ascii=False),
        latency_s=latency,
    )


class ScriptedLLM:
    def __init__(self, responses: list[LLMResponse]) -> None:
        self.responses = list(responses)
        self.calls: list[dict] = []

    def complete(self, *, model, temperature, messages, reasoning_effort=None) -> LLMResponse:
        self.calls.append(
            {
                "model": model,
                "temperature": temperature,
                "messages": messages,
                "reasoning_effort": reasoning_effort,
            }
        )
        if not self.responses:
            raise AssertionError("脚本化 LLM 的响应已用完，说明请求次数超过预期")
        return self.responses.pop(0)


class RepeatLLM:
    """永远返回合法 shoot_dealer，用于续跑测试。"""

    def __init__(self) -> None:
        self.calls = 0

    def complete(self, *, model, temperature, messages, reasoning_effort=None) -> LLMResponse:
        self.calls += 1
        return ok("shoot_dealer")


class RunGameTests(unittest.TestCase):
    def _run(self, responses, **config_overrides) -> tuple[dict, ScriptedLLM, ExperimentConfig]:
        config = make_config(**config_overrides)
        llm = ScriptedLLM(responses)
        record = run_game(
            game_id=1, seed=1001, config=config, variant=VARIANT, llm=llm
        )
        return record, llm, config

    def test_first_try_legal_records_everything(self) -> None:
        record, llm, _ = self._run([ok("shoot_dealer", latency=0.25)])

        self.assertEqual(record["winner"], "draw")
        self.assertEqual(record["rounds"], 1)
        self.assertEqual(record["seed"], 1001)
        self.assertEqual(record["model"], "fake-model")
        self.assertEqual(record["prompt_id"], "baseline")
        self.assertEqual(record["prompt_hash"], PROMPTS["baseline"].content_hash)

        stats = record["stats"]
        self.assertEqual(stats["decisions"], 1)
        self.assertEqual(stats["llm_attempts"], 1)
        self.assertEqual(stats["legal_outputs"], 1)
        self.assertEqual(stats["first_try_legal"], 1)
        self.assertEqual(stats["retries"], 0)
        self.assertEqual(stats["fallbacks"], 0)
        self.assertEqual(stats["parse_failures"], 0)
        self.assertEqual(stats["illegal_actions"], 0)
        self.assertEqual(stats["transport_errors"], 0)

        first_step = record["steps"][0]
        self.assertEqual(first_step["kind"], "llm_attempt")
        self.assertEqual(first_step["attempt"], 1)
        self.assertEqual(first_step["action"], "shoot_dealer")
        self.assertEqual(first_step["thought"], "t")
        self.assertTrue(first_step["parse_ok"])
        self.assertTrue(first_step["legal"])
        self.assertIsNone(first_step["llm_error"])
        self.assertIsNone(first_step["parse_error"])
        self.assertEqual(first_step["latency_s"], 0.25)
        self.assertTrue(first_step["turn_over"])

        self.assertTrue(any(step["kind"] == "dealer_action" for step in record["steps"]))
        self.assertTrue(record["history"])
        self.assertEqual(len(llm.calls), 1)
        self.assertEqual(llm.calls[0]["model"], "fake-model")
        self.assertEqual(llm.calls[0]["temperature"], 0.0)
        self.assertEqual(
            llm.calls[0]["messages"][0]["content"],
            PROMPTS["baseline"].system_prompt,
        )

    def test_illegal_action_retried_with_legal_hint(self) -> None:
        record, llm, _ = self._run([ok("use:teleport"), ok("shoot_dealer")])
        stats = record["stats"]

        self.assertEqual(stats["decisions"], 1)
        self.assertEqual(stats["llm_attempts"], 2)
        self.assertEqual(stats["legal_outputs"], 1)
        self.assertEqual(stats["illegal_actions"], 1)
        self.assertEqual(stats["parse_failures"], 0)
        self.assertEqual(stats["transport_errors"], 0)
        self.assertEqual(stats["retries"], 1)
        self.assertEqual(stats["fallbacks"], 0)
        self.assertEqual(stats["first_try_legal"], 0)

        first, second = record["steps"][0], record["steps"][1]
        self.assertTrue(first["parse_ok"])
        self.assertFalse(first["legal"])
        self.assertEqual(first["action"], "use:teleport")
        self.assertTrue(second["legal"])
        self.assertEqual(second["attempt"], 2)
        self.assertEqual(len(llm.calls), 2)
        retry_prompt = llm.calls[1]["messages"][1]["content"]
        self.assertIn("不在合法动作中", retry_prompt)
        self.assertIn("use:teleport", retry_prompt)

    def test_parse_failure_transport_failure_then_fallback(self) -> None:
        record, llm, _ = self._run(
            [
                LLMResponse(text="I will shoot", latency_s=0.1),
                LLMResponse(text='{"action": "use:teleport"}', latency_s=0.2),
                LLMResponse(text="", latency_s=0.3, error="timeout", error_detail="fake"),
            ]
        )
        stats = record["stats"]

        self.assertEqual(stats["decisions"], 1)
        self.assertEqual(stats["llm_attempts"], 3)
        self.assertEqual(stats["legal_outputs"], 0)
        self.assertEqual(stats["parse_failures"], 1)
        self.assertEqual(stats["illegal_actions"], 1)
        self.assertEqual(stats["transport_errors"], 1)
        self.assertEqual(stats["retries"], 2)
        self.assertEqual(stats["fallbacks"], 1)
        self.assertEqual(stats["first_try_legal"], 0)
        self.assertEqual(len(llm.calls), 3)

        attempt_steps = [
            s for s in record["steps"] if s["kind"] == "llm_attempt"
        ]
        self.assertEqual(len(attempt_steps), 3)
        self.assertEqual(attempt_steps[0]["parse_error"], "invalid_json")
        self.assertEqual(attempt_steps[1]["action"], "use:teleport")
        self.assertEqual(attempt_steps[2]["llm_error"], "timeout")

        fallback_steps = [s for s in record["steps"] if s["kind"] == "fallback"]
        self.assertEqual(len(fallback_steps), 1)
        self.assertTrue(fallback_steps[0]["legal"])
        self.assertEqual(fallback_steps[0]["action"], "shoot_dealer")
        self.assertTrue(fallback_steps[0]["turn_over"])
        self.assertEqual(record["winner"], "draw")

    def test_transport_failure_then_success_counts_as_retry(self) -> None:
        record, llm, _ = self._run(
            [
                LLMResponse(text="", latency_s=0.5, error="connection", error_detail="down"),
                ok("shoot_dealer"),
            ]
        )
        stats = record["stats"]
        self.assertEqual(stats["llm_attempts"], 2)
        self.assertEqual(stats["transport_errors"], 1)
        self.assertEqual(stats["legal_outputs"], 1)
        self.assertEqual(stats["retries"], 1)
        self.assertEqual(stats["fallbacks"], 0)
        self.assertEqual(stats["first_try_legal"], 0)
        self.assertEqual(record["steps"][0]["llm_error"], "connection")
        self.assertIn("请求失败", llm.calls[1]["messages"][1]["content"])

    def test_max_attempts_is_configurable(self) -> None:
        config = make_config(max_attempts=1)
        llm = ScriptedLLM([LLMResponse(text="bad", latency_s=0.1)])
        record = run_game(
            game_id=1, seed=1001, config=config, variant=VARIANT, llm=llm
        )
        self.assertEqual(len(llm.calls), 1)
        self.assertEqual(record["stats"]["fallbacks"], 1)
        self.assertEqual(record["stats"]["retries"], 0)
        self.assertEqual(record["stats"]["parse_failures"], 1)


class RunExperimentTests(unittest.TestCase):
    def test_dry_run_does_not_write_files(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            results_dir = Path(tmp) / "results"
            config = make_config(games=2, results_dir=str(results_dir))
            llm = RepeatLLM()
            run_dir, records = run_experiment(
                config, llm, dry_run=True, progress=lambda message: None
            )
            self.assertIsNone(run_dir)
            self.assertEqual(len(records), 2)
            self.assertTrue(all(r["dry_run"] for r in records))
            self.assertFalse(results_dir.exists())
            self.assertEqual(llm.calls, 2)

    def test_new_run_and_resume_skip_completed(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            config = make_config(games=2, results_dir=tmp)
            llm = RepeatLLM()
            run_dir, records = run_experiment(
                config, llm, run_id="resume-test", progress=lambda m: None
            )
            self.assertEqual(len(records), 2)
            self.assertEqual(llm.calls, 2)
            self.assertTrue((run_dir / "meta.json").exists())
            meta = json.loads((run_dir / "meta.json").read_text(encoding="utf-8"))
            self.assertEqual(meta["run_id"], "resume-test")
            self.assertEqual(meta["config_hash"], config.config_hash())
            self.assertNotIn("api_key", meta["config"])
            valid, bad = read_jsonl(run_dir / "games.jsonl")
            self.assertEqual((len(valid), bad), (2, 0))

            # 同配置同 run_id：跳过全部，不再调用 LLM
            llm2 = RepeatLLM()
            run_dir2, records2 = run_experiment(
                config, llm2, run_id="resume-test", progress=lambda m: None
            )
            self.assertEqual(run_dir2, run_dir)
            self.assertEqual(llm2.calls, 0)
            self.assertEqual(len(records2), 2)

    def test_resume_after_interrupted_write(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            config = make_config(games=2, results_dir=tmp)
            run_dir, _ = run_experiment(
                config, RepeatLLM(), run_id="crash-test", progress=lambda m: None
            )
            games_path = run_dir / "games.jsonl"
            lines = games_path.read_text(encoding="utf-8").splitlines()
            self.assertEqual(len(lines), 2)
            # 模拟第 2 局写到一半被杀：第 1 局完整行 + 无换行的残行
            games_path.write_text(lines[0] + "\n" + lines[1][:40], encoding="utf-8")

            llm = RepeatLLM()
            _, records = run_experiment(
                config, llm, run_id="crash-test", progress=lambda m: None
            )
            self.assertEqual(llm.calls, 1)  # 只补跑第 2 局
            self.assertEqual(len(records), 2)
            valid, bad = read_jsonl(games_path)
            self.assertEqual(bad, 1)
            self.assertEqual(len(valid), 2)
            self.assertEqual({r["game_id"] for r in valid}, {1, 2})

            # 之后再续跑：全部完成，不再调用
            llm2 = RepeatLLM()
            _, records2 = run_experiment(
                config, llm2, run_id="crash-test", progress=lambda m: None
            )
            self.assertEqual(llm2.calls, 0)
            self.assertEqual(len(records2), 2)

    def test_resume_refuses_mismatched_config(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            config = make_config(games=1, results_dir=tmp)
            run_experiment(
                config, RepeatLLM(), run_id="same-id", progress=lambda m: None
            )
            changed = make_config(games=2, results_dir=tmp)
            with self.assertRaises(ValueError):
                run_experiment(
                    changed, RepeatLLM(), run_id="same-id", progress=lambda m: None
                )

    def test_variant_filter(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            other = Variant(label="other", model="other-model", temperature=0.5, prompt="cautious")
            config = make_config(games=1, results_dir=tmp, variants=(VARIANT, other))
            llm = RepeatLLM()
            _, records = run_experiment(
                config,
                llm,
                run_id="filter-test",
                variant_labels=["other"],
                progress=lambda m: None,
            )
            self.assertEqual(len(records), 1)
            self.assertEqual(records[0]["variant"], "other")
            self.assertEqual(records[0]["prompt_id"], "cautious")
            with self.assertRaises(ValueError):
                run_experiment(
                    config,
                    RepeatLLM(),
                    run_id="filter-test-2",
                    variant_labels=["does-not-exist"],
                    progress=lambda m: None,
                )


if __name__ == "__main__":
    unittest.main()
