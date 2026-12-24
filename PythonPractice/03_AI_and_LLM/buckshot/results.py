"""实验结果的存储、续跑与指标汇总。

目录约定（每次运行独立，互不混在一起）::

    results/<run_id>/
        meta.json    配置快照、配置 hash、创建时间
        games.jsonl  每局一行（追加写入；含完整 steps，便于复查）
        report.md    可选，由 `report --out` 生成

关键设计：
- run_id 默认是 `时间戳-配置hash前6位`；显式传 --run-id 且目录已存在时进入“续跑模式”，
  会校验配置 hash 一致，避免把不同配置的结果混进同一次实验；
- 读取 JSONL 时容忍无法解析的行（通常是进程被杀时写了一半的末行），
  续跑时对已完成的 (variant, game_id) 跳过；
- 追加写入前若文件末尾没有换行（上次中断留下的半行），先补一个换行，
  保证新记录单独成行、不会和残缺行粘在一起；
- 汇总前按 (variant, game_id) 去重，保留最后一条，避免手工重跑造成重复计数。
"""

from __future__ import annotations

import json
import os
import re
import statistics
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable, TYPE_CHECKING

if TYPE_CHECKING:  # 仅用于类型标注，避免运行时循环依赖
    from .config import ExperimentConfig

SCHEMA_VERSION = 1

_RUN_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,80}$")

_STAT_KEYS = (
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


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


# --------------------------------------------------------------------- JSONL
def read_jsonl(path: str | Path) -> tuple[list[dict[str, Any]], int]:
    """读取 JSONL，返回 (有效记录, 被跳过的坏行数)。文件不存在时返回空列表。"""
    path = Path(path)
    if not path.exists():
        return [], 0
    records: list[dict[str, Any]] = []
    bad_lines = 0
    # 二进制读再逐行解码：进程被杀时最后一行可能连 UTF-8 字符都被截断，
    # 文本模式会直接抛 UnicodeDecodeError，这里把它也当成“坏行”跳过。
    with path.open("rb") as handle:
        for raw_line in handle:
            try:
                line = raw_line.decode("utf-8").strip()
            except UnicodeDecodeError:
                bad_lines += 1
                continue
            if not line:
                continue
            try:
                obj = json.loads(line)
            except json.JSONDecodeError:
                bad_lines += 1
                continue
            if isinstance(obj, dict):
                records.append(obj)
            else:
                bad_lines += 1
    return records, bad_lines


def append_record(path: str | Path, record: dict[str, Any]) -> None:
    """追加一条记录并 flush/fsync；若文件末尾缺换行会先补换行。

    用二进制模式处理，避免文本模式下 seek 末尾时编码/缓冲带来的歧义。
    """
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = (json.dumps(record, ensure_ascii=False) + "\n").encode("utf-8")
    with path.open("a+b") as handle:
        handle.seek(0, os.SEEK_END)
        if handle.tell() > 0:
            handle.seek(-1, os.SEEK_END)
            if handle.read(1) != b"\n":
                handle.write(b"\n")
        handle.write(payload)
        handle.flush()
        os.fsync(handle.fileno())


def dedupe_records(records: Iterable[dict[str, Any]]) -> list[dict[str, Any]]:
    """按 (variant, game_id) 去重，最后一条生效（保留首次出现的顺序位置）。"""
    latest: dict[tuple[Any, Any], dict[str, Any]] = {}
    for record in records:
        key = (record.get("variant"), record.get("game_id"))
        latest[key] = record
    return list(latest.values())


def completed_keys(records: Iterable[dict[str, Any]]) -> set[tuple[str, int]]:
    keys: set[tuple[str, int]] = set()
    for record in records:
        variant = record.get("variant")
        game_id = record.get("game_id")
        if isinstance(variant, str) and isinstance(game_id, int):
            keys.add((variant, game_id))
    return keys


# --------------------------------------------------------------------- run 目录
def prepare_run(
    results_dir: str | Path,
    config: "ExperimentConfig",
    *,
    run_id: str | None = None,
) -> tuple[Path, str, bool]:
    """准备运行目录。返回 (run_dir, run_id, 是否新建)。

    - run_id=None：生成新的 run_id；
    - run_id 指定且目录不存在：新建；
    - run_id 指定且目录已存在：只允许配置 hash 相同的情况（续跑），否则报错。
    """
    results_dir = Path(results_dir)
    results_dir.mkdir(parents=True, exist_ok=True)

    if run_id is None:
        base = (
            datetime.now().strftime("%Y%m%d-%H%M%S")
            + "-"
            + config.config_hash()[:6]
        )
        candidate = base
        suffix = 2
        while (results_dir / candidate).exists():
            candidate = f"{base}-{suffix}"
            suffix += 1
        run_id = candidate
    else:
        if not _RUN_ID_RE.match(run_id):
            raise ValueError(
                "run_id 只能包含字母、数字、'.'、'_'、'-'（且不能以符号开头），最长 81 个字符"
            )

    run_dir = results_dir / run_id
    meta_path = run_dir / "meta.json"

    if run_dir.exists():
        if not meta_path.exists():
            raise RuntimeError(
                f"目录 {run_dir} 已存在但缺少 meta.json，无法确认是不是同一个实验；请换一个 run_id"
            )
        try:
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            raise RuntimeError(f"meta.json 损坏：{meta_path}") from exc
        if meta.get("config_hash") != config.config_hash():
            raise ValueError(
                f"run_id={run_id!r} 已存在，但当前配置与当时的配置不一致（config_hash 不同）。"
                "请换用新的 run_id；若要续跑，请恢复当时的配置/使用当时的配置文件。"
            )
        return run_dir, run_id, False

    run_dir.mkdir(parents=True)
    meta = {
        "schema_version": SCHEMA_VERSION,
        "run_id": run_id,
        "config_hash": config.config_hash(),
        "created_at": now_iso(),
        "config": config.snapshot(),  # 注意：snapshot 不含 api_key
    }
    meta_path.write_text(
        json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    (run_dir / "games.jsonl").touch()
    return run_dir, run_id, True


# --------------------------------------------------------------------- 指标
def percentile(values: Iterable[float], p: float) -> float:
    """线性插值百分位数（p 取 0~100）；空序列返回 0.0。"""
    data = sorted(float(v) for v in values)
    if not data:
        return 0.0
    if len(data) == 1:
        return data[0]
    rank = (len(data) - 1) * (p / 100.0)
    lower = int(rank)
    upper = min(lower + 1, len(data) - 1)
    if lower == upper:
        return data[lower]
    fraction = rank - lower
    return data[lower] + (data[upper] - data[lower]) * fraction


def _stat_totals(records: Iterable[dict[str, Any]]) -> dict[str, int]:
    totals = {key: 0 for key in _STAT_KEYS}
    for record in records:
        stats = record.get("stats") or {}
        for key in _STAT_KEYS:
            value = stats.get(key, 0)
            if isinstance(value, (int, float)) and not isinstance(value, bool):
                totals[key] += int(value)
    return totals


def aggregate_records(records: Iterable[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """按 variant 汇总指标，返回 {variant: metrics}（保序，按记录中首次出现的顺序）。

    指标定义：
    - win_rate              玩家胜局数 / 总局数（平局计入分母，另外单独给出 draws）
    - legal_output_rate     合法输出次数 / LLM 请求次数（含重试与失败请求）
    - first_try_legal_rate  首次请求就合法的决策数 / 玩家决策数
    - retries               同一次决策中第一次之后的尝试总数
    - fallbacks             用尽 max_attempts 后执行兜底的决策数
    - self_shot_live_rate   玩家空包/实弹自击中，实弹的次数占比
    - latency_*             所有 LLM 请求（含失败）的耗时统计
    - avg_rounds            每局平均回合数（回合=玩家行动+庄家行动组成的一轮）
    """
    deduped = dedupe_records(records)
    groups: dict[str, list[dict[str, Any]]] = {}
    for record in deduped:
        label = str(record.get("variant", "?"))
        groups.setdefault(label, []).append(record)

    summary: dict[str, dict[str, Any]] = {}
    for label, group in groups.items():
        totals = _stat_totals(group)
        games = len(group)
        wins = sum(1 for r in group if r.get("winner") == "player")
        losses = sum(1 for r in group if r.get("winner") == "dealer")
        draws = sum(1 for r in group if r.get("winner") == "draw")
        rounds_total = 0
        for record in group:
            value = record.get("rounds", 0)
            if isinstance(value, (int, float)) and not isinstance(value, bool):
                rounds_total += int(value)

        latencies: list[float] = []
        for record in group:
            for step in record.get("steps") or []:
                if step.get("kind") != "llm_attempt":
                    continue
                latency = step.get("latency_s")
                if isinstance(latency, (int, float)) and not isinstance(latency, bool):
                    latencies.append(float(latency))

        attempts = totals["llm_attempts"]
        decisions = totals["decisions"]
        first_record = group[0]
        summary[label] = {
            "variant": label,
            "model": first_record.get("model", ""),
            "prompt": first_record.get("prompt_id", ""),
            "temperature": first_record.get("temperature"),
            "games": games,
            "wins": wins,
            "losses": losses,
            "draws": draws,
            "win_rate": wins / games if games else 0.0,
            "avg_rounds": rounds_total / games if games else 0.0,
            **totals,
            "legal_output_rate": totals["legal_outputs"] / attempts if attempts else 0.0,
            "first_try_legal_rate": totals["first_try_legal"] / decisions if decisions else 0.0,
            "self_shot_live_rate": (
                totals["self_shot_live"] / totals["self_shots"] if totals["self_shots"] else 0.0
            ),
            "latency_mean_s": statistics.mean(latencies) if latencies else 0.0,
            "latency_median_s": statistics.median(latencies) if latencies else 0.0,
            "latency_p95_s": percentile(latencies, 95),
        }
    return summary


def _markdown_table(headers: list[str], rows: list[list[str]]) -> str:
    lines = [
        "| " + " | ".join(headers) + " |",
        "| " + " | ".join(["---"] * len(headers)) + " |",
    ]
    for row in rows:
        lines.append("| " + " | ".join(row) + " |")
    return "\n".join(lines)


def format_table(metrics: dict[str, dict[str, Any]]) -> str:
    """主表：模型/提示词 × 核心指标（Markdown）。"""
    headers = [
        "Variant",
        "Model",
        "Prompt",
        "Games",
        "W/D/L",
        "Win rate",
        "Legal output rate",
        "First-try legal rate",
        "Illegal actions",
        "Retries",
        "Fallbacks",
        "Latency mean (s)",
        "Latency P95 (s)",
        "Self-shot live rate",
        "Avg rounds",
    ]
    rows: list[list[str]] = []
    for m in metrics.values():
        rows.append(
            [
                str(m["variant"]),
                str(m["model"]),
                str(m["prompt"]),
                str(m["games"]),
                f"{m['wins']}/{m['draws']}/{m['losses']}",
                f"{m['win_rate'] * 100:.1f}%",
                f"{m['legal_output_rate'] * 100:.1f}%",
                f"{m['first_try_legal_rate'] * 100:.1f}%",
                str(m["illegal_actions"]),
                str(m["retries"]),
                str(m["fallbacks"]),
                f"{m['latency_mean_s']:.2f}",
                f"{m['latency_p95_s']:.2f}",
                f"{m['self_shot_live_rate'] * 100:.1f}%",
                f"{m['avg_rounds']:.1f}",
            ]
        )
    return _markdown_table(headers, rows)


def format_reliability_table(metrics: dict[str, dict[str, Any]]) -> str:
    """辅助表：LLM 输出/失败分类计数（解释合法率背后的失败来源）。"""
    headers = [
        "Variant",
        "LLM attempts",
        "Legal outputs",
        "Parse failures",
        "Illegal actions",
        "Transport errors",
        "Decisions",
        "Retries",
        "Fallbacks",
    ]
    rows: list[list[str]] = []
    for m in metrics.values():
        rows.append(
            [
                str(m["variant"]),
                str(m["llm_attempts"]),
                str(m["legal_outputs"]),
                str(m["parse_failures"]),
                str(m["illegal_actions"]),
                str(m["transport_errors"]),
                str(m["decisions"]),
                str(m["retries"]),
                str(m["fallbacks"]),
            ]
        )
    return _markdown_table(headers, rows)


def format_full_report(metrics: dict[str, dict[str, Any]]) -> str:
    if not metrics:
        return "没有可汇总的实验记录。"
    return format_table(metrics) + "\n\n" + format_reliability_table(metrics)
