"""单局/批量实验执行器。

核心流程（一局）::

    game = BuckshotGame(seed=...).start()
    while 还有行动者:
        if 轮到玩家:
            反复问 LLM（最多 max_attempts 次）→ 解析 → 合法性校验 → 合法则执行
            全失败则执行兜底动作
        else:
            用确定性的 dealer_policy 让庄家行动
        每次开枪导致 turn_over 时调用 game.finish_turn()

记录：
- 每次 LLM 请求（包括失败的）记一条 kind="llm_attempt" 的 step，
  含 action/thought/parse_ok/legal/llm_error/parse_error/latency_s/raw 摘要；
- 庄家每步记 kind="dealer_action"；兜底记 kind="fallback"；
- 一局一条 JSONL 记录，含 stats 汇总，供 results.py 直接聚合。

LLM 通过参数注入（只要有 complete(...) 方法即可），所以测试可以用假客户端、
离线验证“重试/兜底/异常分类”，不需要真的启动 Ollama。
"""

from __future__ import annotations

import time
from pathlib import Path
from typing import Any, Callable, Protocol

from . import results as results_mod
from .config import ExperimentConfig, Variant
from .dealer import dealer_policy
from .engine import LIVE, BuckshotGame
from .llm import LLMResponse
from .parsing import ParsedOutput, parse_action
from .prompts import build_messages, get_prompt

MAX_STEPS_PER_GAME = 5000  # 纯防御：即使规则被改坏也不至于无限循环
RAW_EXCERPT_LIMIT = 1000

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


class LLMClient(Protocol):
    def complete(
        self,
        *,
        model: str,
        temperature: float,
        messages: list[dict[str, str]],
        reasoning_effort: str | None = None,
    ) -> LLMResponse:  # pragma: no cover - 仅类型标注
        ...


def _new_stats() -> dict[str, int]:
    return {key: 0 for key in _STAT_KEYS}


def _excerpt(text: str, limit: int = RAW_EXCERPT_LIMIT) -> str:
    if len(text) <= limit:
        return text
    return text[:limit] + "...[truncated]"


def _annotate_with_result(step: dict[str, Any], result: Any) -> None:
    step.update(
        {
            "description": result.description,
            "turn_over": result.turn_over,
            "shell": result.shell,
            "target": result.target,
            "damage": result.damage,
        }
    )


def _retry_hint(
    *,
    llm_error: str | None,
    parse_error: str | None,
    action: str,
    legal_actions: list[str],
) -> str:
    """生成下一次重试时附在提示词后的校验提示。"""
    if llm_error:
        return (
            f"上一次请求失败（{llm_error}）。请重新输出一个合法 JSON 对象，"
            "只包含 thought 和 action 两个字段。"
        )
    if parse_error:
        return (
            f"上一次输出无法解析（{parse_error}）。请只输出一个 JSON 对象，例如 "
            '{"thought": "简短推理", "action": "动作名"}，'
            f"并且 action 必须来自：{legal_actions}"
        )
    return f"动作 {action!r} 不在合法动作中。请从合法动作中选择：{legal_actions}"


def _player_decision(
    *,
    game: BuckshotGame,
    llm: LLMClient,
    config: ExperimentConfig,
    variant: Variant,
    stats: dict[str, int],
    steps: list[dict[str, Any]],
) -> None:
    """处理玩家的一次决策：问 LLM（可重试），合法则执行，否则兜底。

    一次“决策”从第一次请求开始，到执行了一个合法动作（或兜底动作）结束；
    空包弹自击后继续行动会产生新的决策。
    """
    stats["decisions"] += 1
    hint = ""
    attempt = 0

    while True:
        attempt += 1
        stats["llm_attempts"] += 1
        legal_actions = game.legal_actions(game.player)

        messages = build_messages(variant.prompt, game, extra_hint=hint)
        response = llm.complete(
            model=variant.model,
            temperature=variant.temperature,
            messages=messages,
            reasoning_effort=config.reasoning_effort,
        )

        step: dict[str, Any] = {
            "kind": "llm_attempt",
            "round": game.round,
            "attempt": attempt,
            "action": "",
            "thought": "",
            "parse_ok": False,
            "legal": False,
            "llm_error": response.error,
            "parse_error": None,
            "error_detail": response.error_detail or "",
            "finish_reason": response.finish_reason,
            "latency_s": round(response.latency_s, 4),
            "raw": _excerpt(response.text),
        }

        if response.error:
            # 传输层失败（超时/连接/HTTP/未知）：没有可解析的文本
            stats["transport_errors"] += 1
            steps.append(step)
            hint = _retry_hint(
                llm_error=response.error,
                parse_error=None,
                action="",
                legal_actions=legal_actions,
            )
        else:
            parsed: ParsedOutput = parse_action(response.text)
            step["action"] = parsed.action
            step["thought"] = parsed.thought
            step["parse_error"] = parsed.error
            if parsed.error_detail:
                step["error_detail"] = parsed.error_detail

            if parsed.error:
                stats["parse_failures"] += 1
                steps.append(step)
                hint = _retry_hint(
                    llm_error=None,
                    parse_error=parsed.error,
                    action="",
                    legal_actions=legal_actions,
                )
            elif parsed.action not in legal_actions:
                stats["illegal_actions"] += 1
                step["parse_ok"] = True
                steps.append(step)
                hint = _retry_hint(
                    llm_error=None,
                    parse_error=None,
                    action=parsed.action,
                    legal_actions=legal_actions,
                )
            else:
                # 合法输出：执行并记录
                step["parse_ok"] = True
                step["legal"] = True
                stats["legal_outputs"] += 1
                if attempt == 1:
                    stats["first_try_legal"] += 1
                result = game.apply_action(parsed.action)
                if not result.valid:
                    # 防御性检查：刚用 legal_actions 校验过，不应发生
                    raise RuntimeError(
                        f"合法动作被引擎拒绝：{parsed.action!r} -> {result.description}"
                    )
                _annotate_with_result(step, result)
                steps.append(step)
                if parsed.action == "shoot_self":
                    stats["self_shots"] += 1
                    if result.shell == LIVE:
                        stats["self_shot_live"] += 1
                if result.turn_over:
                    game.finish_turn()
                return

        # 本次尝试失败：决定重试还是兜底
        if attempt >= config.max_attempts:
            stats["fallbacks"] += 1
            fallback_action = game.legal_actions(game.player)[0]
            result = game.apply_action(fallback_action)
            if not result.valid:
                raise RuntimeError(
                    f"兜底动作被引擎拒绝：{fallback_action!r} -> {result.description}"
                )
            fallback_step: dict[str, Any] = {
                "kind": "fallback",
                "round": game.round,
                "attempts": attempt,
                "action": fallback_action,
                "legal": True,
            }
            _annotate_with_result(fallback_step, result)
            steps.append(fallback_step)
            if fallback_action == "shoot_self":
                stats["self_shots"] += 1
                if result.shell == LIVE:
                    stats["self_shot_live"] += 1
            if result.turn_over:
                game.finish_turn()
            return
        stats["retries"] += 1


def _dealer_turn(game: BuckshotGame, steps: list[dict[str, Any]]) -> None:
    """一直让庄家行动到他的回合结束（其间可能连续使用道具/空包自击）。"""
    while game.current_actor is game.dealer:
        action = dealer_policy(game)
        result = game.apply_action(action)
        kind = "dealer_action"
        if not result.valid:
            # 策略应当只返回合法动作；真出现问题时兜底并留痕，而不是中断整轮实验
            kind = "dealer_fallback"
            action = game.legal_actions(game.dealer)[0]
            result = game.apply_action(action)
            if not result.valid:
                raise RuntimeError(
                    f"庄家兜底动作被引擎拒绝：{action!r} -> {result.description}"
                )
        step: dict[str, Any] = {
            "kind": kind,
            "round": game.round,
            "actor": "dealer",
            "action": action,
            "legal": result.valid,
        }
        _annotate_with_result(step, result)
        steps.append(step)
        if result.turn_over:
            game.finish_turn()


def run_game(
    *,
    game_id: int,
    seed: int,
    config: ExperimentConfig,
    variant: Variant,
    llm: LLMClient,
) -> dict[str, Any]:
    """跑一局并返回一局的结果记录（不含 run_id / config_hash，由批量层补充）。"""
    prompt = get_prompt(variant.prompt)
    game = BuckshotGame(
        seed=seed,
        max_rounds=config.max_rounds,
        starting_hp=config.starting_hp,
    ).start()

    stats = _new_stats()
    steps: list[dict[str, Any]] = []
    started_at = time.perf_counter()

    while game.current_actor is not None:
        if game.current_actor is game.dealer:
            _dealer_turn(game, steps)
        else:
            _player_decision(
                game=game,
                llm=llm,
                config=config,
                variant=variant,
                stats=stats,
                steps=steps,
            )
        if len(steps) > MAX_STEPS_PER_GAME:
            raise RuntimeError(
                f"单局步骤数超过安全上限 {MAX_STEPS_PER_GAME}，疑似死循环"
            )

    return {
        "variant": variant.label,
        "model": variant.model,
        "temperature": variant.temperature,
        "prompt_id": prompt.prompt_id,
        "prompt_version": prompt.version,
        "prompt_hash": prompt.content_hash,
        "game_id": game_id,
        "seed": seed,
        "winner": game.winner,
        "rounds": game.round,
        "player_hp": game.player.hp,
        "dealer_hp": game.dealer.hp,
        "stats": stats,
        "steps": steps,
        "history": list(game.history),
        "game_wall_time_s": round(time.perf_counter() - started_at, 3),
        "finished_at": results_mod.now_iso(),
    }


# --------------------------------------------------------------------- 批量
def _select_variants(
    config: ExperimentConfig, labels: list[str] | None
) -> list[Variant]:
    if not labels:
        return list(config.variants)
    wanted = list(dict.fromkeys(labels))  # 去重并保持输入顺序
    known = {variant.label for variant in config.variants}
    unknown = [label for label in wanted if label not in known]
    if unknown:
        raise ValueError(
            f"配置中没有这些 variant：{unknown}；可选：{sorted(known)}"
        )
    return [variant for variant in config.variants if variant.label in wanted]


def _game_summary(record: dict[str, Any]) -> str:
    stats = record["stats"]
    return (
        f"[{record['variant']}] 第 {record['game_id']} 局 seed={record['seed']} "
        f"胜者={record['winner']} 回合={record['rounds']} "
        f"合法输出={stats['legal_outputs']}/{stats['llm_attempts']} "
        f"重试={stats['retries']} 兜底={stats['fallbacks']} "
        f"耗时={record.get('game_wall_time_s', 0.0):.1f}s"
    )


def _print(message: str) -> None:
    print(message, flush=True)


def run_experiment(
    config: ExperimentConfig,
    llm: LLMClient,
    *,
    run_id: str | None = None,
    variant_labels: list[str] | None = None,
    dry_run: bool = False,
    progress: Callable[[str], None] | None = None,
) -> tuple[Path | None, list[dict[str, Any]]]:
    """跑配置中的全部 variant × games。

    - 非 dry_run：创建/复用 results/<run_id>/，每完成一局立即追加写入；
      显式传 run_id 且目录已存在时进入续跑模式：校验配置 hash，跳过已完成的 (variant, game_id)；
    - dry_run：不写文件，用传入的假/脚本 LLM 在内存里跑完并返回记录（用于演示/测试）。
    """
    emit = progress or _print
    selected = _select_variants(config, variant_labels)

    if dry_run:
        records: list[dict[str, Any]] = []
        for variant in selected:
            for game_id in range(1, config.games + 1):
                seed = config.seed_base + game_id
                record = run_game(
                    game_id=game_id,
                    seed=seed,
                    config=config,
                    variant=variant,
                    llm=llm,
                )
                record.update(
                    {
                        "run_id": "dry-run",
                        "config_hash": config.config_hash(),
                        "schema_version": results_mod.SCHEMA_VERSION,
                        "dry_run": True,
                    }
                )
                records.append(record)
                emit(_game_summary(record))
        return None, records

    results_dir = Path(config.results_dir)
    run_dir, actual_run_id, created = results_mod.prepare_run(
        results_dir, config, run_id=run_id
    )
    games_path = run_dir / "games.jsonl"

    existing, bad_lines = results_mod.read_jsonl(games_path)
    if bad_lines:
        emit(
            f"[警告] 结果文件中有 {bad_lines} 行无法解析（可能是上次中断时写了一半），已忽略。"
        )
    existing = results_mod.dedupe_records(existing)
    completed = results_mod.completed_keys(existing)

    emit(f"[run] run_id={actual_run_id}")
    emit(f"[run] 结果目录={run_dir.resolve()}")
    if created:
        emit("[run] 新建实验目录")
    else:
        emit(
            f"[run] 续跑模式：已有 {len(completed)} 局有效记录，"
            "已完成的局会跳过，未完成的局会补跑"
        )

    new_records: list[dict[str, Any]] = []
    for variant in selected:
        skipped = 0
        for game_id in range(1, config.games + 1):
            key = (variant.label, game_id)
            if key in completed:
                skipped += 1
                continue
            seed = config.seed_base + game_id
            record = run_game(
                game_id=game_id,
                seed=seed,
                config=config,
                variant=variant,
                llm=llm,
            )
            record.update(
                {
                    "run_id": actual_run_id,
                    "config_hash": config.config_hash(),
                    "schema_version": results_mod.SCHEMA_VERSION,
                }
            )
            results_mod.append_record(games_path, record)
            completed.add(key)
            new_records.append(record)
            emit(_game_summary(record))
        if skipped:
            emit(f"[{variant.label}] 跳过已完成 {skipped} 局")

    return run_dir, existing + new_records
