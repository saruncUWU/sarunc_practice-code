"""命令行入口：`run`（跑实验）与 `report`（重新汇总）。"""

from __future__ import annotations

import argparse
import sys
from dataclasses import replace
from pathlib import Path
from typing import Sequence

from .config import ExperimentConfig, load_config
from .llm import ChatClient, LLMResponse
from .results import (
    aggregate_records,
    format_full_report,
    read_jsonl,
)
from .runner import run_experiment


class DryRunLLM:
    """不联网的演示/冒烟客户端：固定输出 shoot_dealer（对玩家永远是合法动作）。"""

    def complete(
        self,
        *,
        model: str,
        temperature: float,
        messages: list[dict[str, str]],
        reasoning_effort: str | None = None,
    ) -> LLMResponse:  # noqa: ARG002
        return LLMResponse(
            text='{"thought": "[dry-run] 固定策略 shoot_dealer", "action": "shoot_dealer"}',
            latency_s=0.0,
        )


def _emit(message: str) -> None:
    print(message, flush=True)


def _apply_overrides(args: argparse.Namespace, config: ExperimentConfig) -> ExperimentConfig:
    if args.games is not None:
        if args.games < 1:
            raise ValueError("--games 必须 >= 1")
        config = replace(config, games=args.games)
    if args.variants:
        labels = [item.strip() for item in args.variants.split(",") if item.strip()]
        known = {variant.label for variant in config.variants}
        unknown = [label for label in labels if label not in known]
        if unknown:
            raise ValueError(f"配置中没有这些 variant：{unknown}；可选：{sorted(known)}")
        if not labels:
            raise ValueError("--variants 至少要指定一个 label")
        config = replace(
            config,
            variants=tuple(v for v in config.variants if v.label in set(labels)),
        )
    return config


def _cmd_run(args: argparse.Namespace) -> int:
    try:
        config = load_config(args.config)
        config = _apply_overrides(args, config)
    except (OSError, ValueError) as exc:
        print(f"配置错误：{exc}", file=sys.stderr)
        return 2

    if args.dry_run:
        print("=== DRY RUN：使用脚本化客户端，不调用真实 LLM、不写结果文件 ===")
        try:
            _, records = run_experiment(
                config,
                DryRunLLM(),
                dry_run=True,
                progress=_emit,
            )
        except (ValueError, RuntimeError) as exc:
            print(f"运行失败：{exc}", file=sys.stderr)
            return 1
        metrics = aggregate_records(records)
        print()
        print(format_full_report(metrics))
        return 0

    llm = ChatClient(
        base_url=config.base_url,
        api_key=config.api_key,
        timeout_s=config.timeout_s,
    )
    try:
        run_dir, records = run_experiment(
            config,
            llm,
            run_id=args.run_id,
            progress=_emit,
        )
    except KeyboardInterrupt:
        print(
            "\n已中断。已完成的对局已经写入磁盘；"
            "用同一个 --run-id 重新执行本命令即可续跑（未完成的局会补跑）。",
            file=sys.stderr,
        )
        return 130
    except (ValueError, RuntimeError, OSError) as exc:
        print(f"运行失败：{exc}", file=sys.stderr)
        return 1

    assert run_dir is not None
    metrics = aggregate_records(records)
    report = format_full_report(metrics)
    print()
    print(report)
    print()
    print(f"结果目录：{run_dir.resolve()}")
    resume_command = (
        f"python buckshot_experiment.py run --config {args.config} --run-id {run_dir.name}"
    )
    if args.games is not None:
        resume_command += f" --games {args.games}"
    if args.variants:
        resume_command += f" --variants {args.variants}"
    print(f"续跑命令：{resume_command}")
    if args.out:
        Path(args.out).write_text(report + "\n", encoding="utf-8")
        print(f"报告已写入：{args.out}")
    return 0


def _cmd_report(args: argparse.Namespace) -> int:
    source = Path(args.source)
    games_path = source / "games.jsonl" if source.is_dir() else source
    records, bad_lines = read_jsonl(games_path)
    if bad_lines:
        print(
            f"[警告] 跳过 {bad_lines} 行无法解析的记录（可能是中断写入的残行）",
            file=sys.stderr,
        )
    if not records:
        print(f"没有在 {games_path} 找到有效记录。", file=sys.stderr)
        return 1
    report = format_full_report(aggregate_records(records))
    print(report)
    if args.out:
        Path(args.out).write_text(report + "\n", encoding="utf-8")
        print(f"\n报告已写入：{args.out}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="buckshot_experiment",
        description="本地 LLM《恶魔轮盘》评测实验：可复现的规则引擎 + 模型/提示词对比。",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    run_parser = sub.add_parser("run", help="按配置跑实验（或 --dry-run 离线演示）")
    run_parser.add_argument("-c", "--config", required=True, help="实验配置 JSON 路径")
    run_parser.add_argument(
        "--run-id",
        default=None,
        help="指定运行 ID；目录已存在且配置一致时自动续跑，不指定则新建一次运行",
    )
    run_parser.add_argument(
        "--games",
        type=int,
        default=None,
        help="覆盖配置里的局数（会改变配置 hash；仅建议配合新的 run-id 使用）",
    )
    run_parser.add_argument(
        "--variants",
        default=None,
        help="只跑指定的 variant，逗号分隔的 label，例如 a,b",
    )
    run_parser.add_argument(
        "--dry-run",
        action="store_true",
        help="用脚本化客户端跑完整流程（不联网、不写文件），用于演示/冒烟",
    )
    run_parser.add_argument("--out", default=None, help="把本次 Markdown 报告另存到该路径")
    run_parser.set_defaults(func=_cmd_run)

    report_parser = sub.add_parser("report", help="重新汇总已有运行目录或 JSONL 文件")
    report_parser.add_argument(
        "source", help="运行目录（含 games.jsonl）或直接的 games.jsonl 路径"
    )
    report_parser.add_argument("--out", default=None, help="把 Markdown 报告另存到该路径")
    report_parser.set_defaults(func=_cmd_report)

    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
