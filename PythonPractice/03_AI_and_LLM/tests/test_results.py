"""结果存储/续跑/指标汇总测试（使用临时目录，不写项目目录）。"""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from buckshot.config import ExperimentConfig, Variant
from buckshot.results import (
    aggregate_records,
    append_record,
    completed_keys,
    dedupe_records,
    format_full_report,
    format_reliability_table,
    format_table,
    percentile,
    prepare_run,
    read_jsonl,
)

STAT_KEYS = (
    "llm_attempts",
    "legal_outputs",
    "parse_failures",
    "illegal_actions",
    "transport_errors",
    "decisions",
    "retries",
    "fallbacks",
    "first_try_legal",
    "self_shots",
    "self_shot_live",
)


def record(
    *,
    variant="alpha",
    game_id=1,
    winner="player",
    rounds=3,
    stats=None,
    latencies=(),
    model="m",
    prompt="baseline",
    temperature=0.2,
) -> dict:
    full_stats = {key: 0 for key in STAT_KEYS}
    full_stats.update(stats or {})
    steps = [{"kind": "llm_attempt", "latency_s": value} for value in latencies]
    return {
        "variant": variant,
        "game_id": game_id,
        "winner": winner,
        "rounds": rounds,
        "stats": full_stats,
        "steps": steps,
        "model": model,
        "prompt_id": prompt,
        "temperature": temperature,
    }


def make_config(**overrides) -> ExperimentConfig:
    values = dict(
        results_dir="results",
        variants=(
            Variant(label="alpha", model="m1", temperature=0.2, prompt="baseline"),
        ),
    )
    values.update(overrides)
    return ExperimentConfig(**values)


class JsonlTests(unittest.TestCase):
    def test_read_missing_file(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(read_jsonl(Path(tmp) / "nope.jsonl"), ([], 0))

    def test_append_then_read(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "games.jsonl"
            append_record(path, {"game_id": 1})
            append_record(path, {"game_id": 2})
            records, bad = read_jsonl(path)
            self.assertEqual(bad, 0)
            self.assertEqual([r["game_id"] for r in records], [1, 2])

    def test_read_skips_bad_lines(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "games.jsonl"
            path.write_text('{"game_id": 1}\nnot json\n{"game_id": 2}\n', encoding="utf-8")
            records, bad = read_jsonl(path)
            self.assertEqual(bad, 1)
            self.assertEqual([r["game_id"] for r in records], [1, 2])

    def test_append_repairs_missing_trailing_newline(self) -> None:
        """中断时留下无换行的残行，新记录不能和它粘在一起。"""
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "games.jsonl"
            path.write_text('{"bad": ', encoding="utf-8")
            append_record(path, {"game_id": 3})
            records, bad = read_jsonl(path)
            self.assertEqual(bad, 1)
            self.assertEqual(len(records), 1)
            self.assertEqual(records[0]["game_id"], 3)

    def test_read_tolerates_torn_utf8_line(self) -> None:
        """被截断的多字节字符不应让整个报告/续跑崩溃。"""
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "games.jsonl"
            # 一个完整记录 + 在中文多字节字符中间被截断的残行
            path.write_bytes(
                '{"game_id": 1}\n'.encode("utf-8")
                + b'{"thought": "\xe4\xb8'
            )
            records, bad = read_jsonl(path)
            self.assertEqual(bad, 1)
            self.assertEqual([r["game_id"] for r in records], [1])
            append_record(path, {"game_id": 2})
            records, bad = read_jsonl(path)
            self.assertEqual(bad, 1)
            self.assertEqual([r["game_id"] for r in records], [1, 2])

    def test_dedupe_keeps_last_and_completed_keys(self) -> None:
        records = [
            record(game_id=1, winner="player"),
            record(game_id=1, winner="dealer"),
            record(game_id=2, winner="draw"),
        ]
        deduped = dedupe_records(records)
        self.assertEqual(len(deduped), 2)
        self.assertEqual(deduped[0]["winner"], "dealer")
        self.assertEqual(completed_keys(deduped), {("alpha", 1), ("alpha", 2)})


class PrepareRunTests(unittest.TestCase):
    def test_new_run_creates_meta_and_resume_reuses(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            config = make_config(results_dir=tmp)
            run_dir, run_id, created = prepare_run(tmp, config)
            self.assertTrue(created)
            self.assertEqual(run_dir.name, run_id)
            self.assertTrue((run_dir / "meta.json").exists())

            same_dir, same_id, created_again = prepare_run(tmp, config, run_id=run_id)
            self.assertFalse(created_again)
            self.assertEqual(same_dir, run_dir)
            self.assertEqual(same_id, run_id)

    def test_resume_rejects_config_mismatch(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            config = make_config(results_dir=tmp)
            _, run_id, _ = prepare_run(tmp, config)
            with self.assertRaises(ValueError):
                prepare_run(tmp, replace(config, games=99), run_id=run_id)

    def test_invalid_run_id_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            config = make_config(results_dir=tmp)
            for bad in ("../evil", "a/b", "", "-leading", "x" * 200):
                with self.assertRaises(ValueError, msg=bad):
                    prepare_run(tmp, config, run_id=bad)

    def test_existing_directory_without_meta_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "manual").mkdir()
            config = make_config(results_dir=tmp)
            with self.assertRaises(RuntimeError):
                prepare_run(tmp, config, run_id="manual")


class PercentileTests(unittest.TestCase):
    def test_percentile(self) -> None:
        self.assertEqual(percentile([], 95), 0.0)
        self.assertEqual(percentile([5], 95), 5.0)
        self.assertEqual(percentile([1, 2, 3, 4], 50), 2.5)
        self.assertAlmostEqual(percentile([1, 2, 3, 4], 95), 3.85)
        self.assertEqual(percentile([1, 2, 3, 4], 100), 4.0)
        self.assertEqual(percentile([1, 2, 3, 4], 0), 1.0)


class AggregateTests(unittest.TestCase):
    def test_aggregate_known_values(self) -> None:
        records = [
            record(
                variant="alpha",
                game_id=1,
                winner="player",
                rounds=3,
                latencies=(1.0, 2.0, 3.0, 4.0),
                stats=dict(
                    llm_attempts=4,
                    legal_outputs=3,
                    parse_failures=1,
                    decisions=2,
                    retries=2,
                    first_try_legal=2,
                    self_shots=2,
                    self_shot_live=1,
                ),
            ),
            record(
                variant="alpha",
                game_id=2,
                winner="dealer",
                rounds=5,
                latencies=(10.0, 20.0),
                stats=dict(
                    llm_attempts=2,
                    legal_outputs=2,
                    decisions=2,
                    first_try_legal=2,
                    self_shots=1,
                ),
            ),
            record(
                variant="beta",
                game_id=1,
                winner="draw",
                rounds=40,
                stats=dict(llm_attempts=1, legal_outputs=1, decisions=1, first_try_legal=1),
            ),
        ]
        metrics = aggregate_records(records)

        self.assertEqual(set(metrics), {"alpha", "beta"})
        alpha = metrics["alpha"]
        self.assertEqual(alpha["games"], 2)
        self.assertEqual((alpha["wins"], alpha["losses"], alpha["draws"]), (1, 1, 0))
        self.assertAlmostEqual(alpha["win_rate"], 0.5)
        self.assertAlmostEqual(alpha["avg_rounds"], 4.0)
        self.assertEqual(alpha["llm_attempts"], 6)
        self.assertEqual(alpha["legal_outputs"], 5)
        self.assertAlmostEqual(alpha["legal_output_rate"], 5 / 6)
        self.assertEqual(alpha["decisions"], 4)
        self.assertAlmostEqual(alpha["first_try_legal_rate"], 1.0)
        self.assertEqual(alpha["illegal_actions"], 0)
        self.assertEqual(alpha["parse_failures"], 1)
        self.assertEqual(alpha["transport_errors"], 0)
        self.assertEqual(alpha["retries"], 2)
        self.assertEqual(alpha["fallbacks"], 0)
        self.assertEqual(alpha["self_shots"], 3)
        self.assertEqual(alpha["self_shot_live"], 1)
        self.assertAlmostEqual(alpha["self_shot_live_rate"], 1 / 3)
        self.assertAlmostEqual(alpha["latency_mean_s"], 40 / 6)
        self.assertAlmostEqual(alpha["latency_median_s"], 3.5)
        self.assertAlmostEqual(alpha["latency_p95_s"], 17.5)

        beta = metrics["beta"]
        self.assertEqual(beta["games"], 1)
        self.assertEqual((beta["wins"], beta["losses"], beta["draws"]), (0, 0, 1))
        self.assertEqual(beta["win_rate"], 0.0)
        self.assertEqual(beta["avg_rounds"], 40.0)
        self.assertEqual(beta["latency_mean_s"], 0.0)

    def test_aggregate_dedupes_before_counting(self) -> None:
        records = [
            record(game_id=1, winner="player"),
            record(game_id=1, winner="dealer"),
        ]
        metrics = aggregate_records(records)["alpha"]
        self.assertEqual(metrics["games"], 1)
        self.assertEqual(metrics["wins"], 0)
        self.assertEqual(metrics["losses"], 1)

    def test_formatting_includes_core_columns(self) -> None:
        metrics = aggregate_records(
            [
                record(
                    winner="player",
                    rounds=3,
                    latencies=(1.0, 2.0, 3.0, 4.0),
                    stats=dict(
                        llm_attempts=4,
                        legal_outputs=3,
                        parse_failures=1,
                        decisions=2,
                        retries=2,
                        first_try_legal=2,
                        self_shots=2,
                        self_shot_live=1,
                    ),
                )
            ]
        )
        table = format_table(metrics)
        for header in ("Win rate", "Legal output rate", "Latency P95 (s)", "Avg rounds"):
            self.assertIn(header, table)
        self.assertIn("alpha", table)
        self.assertIn("100.0%", table)
        self.assertIn("3.85", table)

        reliability = format_reliability_table(metrics)
        for header in ("Parse failures", "Transport errors", "Retries", "Fallbacks"):
            self.assertIn(header, reliability)
        self.assertIn("| alpha | 4 | 3 | 1 | 0 | 0 | 2 | 2 | 0 |", reliability)

        full = format_full_report(metrics)
        self.assertIn("Win rate", full)
        self.assertIn("Parse failures", full)
        self.assertEqual(format_full_report({}), "没有可汇总的实验记录。")


if __name__ == "__main__":
    unittest.main()
