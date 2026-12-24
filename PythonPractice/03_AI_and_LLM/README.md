# 03_AI_and_LLM — AI & Local LLM Explorations

> 探索人工智能基础、大语言模型（LLM）应用、Agent 交互沙盒以及可控性验证的代码实践目录。  
> *A dedicated space for AI fundamentals, local LLM experiments, agent game sandboxes, and controllability evaluations.*

---

## 📂 目录内容 / Contents

| 文件 / 文件夹 | 说明 / Description |
| :--- | :--- |
| `emlpdCeshi.py` | **《恶魔轮盘》(Buckshot Roulette) 本地 LLM 对战测试沙盒（旧版单文件，保留作对照）**<br>基于回合制规则引擎接入本地 Ollama 模型，测试 LLM 在不确定性环境下的概率推理、道具规划、结构化 JSON 输出稳定性以及外部规则校验（Guardrail）兜底机制。 |
| `buckshot_experiment.py`、`buckshot/` | **新版《恶魔轮盘》评测实验**<br>规则引擎与 LLM 客户端、提示词、实验配置、评测脚本解耦；纯 Python 规则引擎可单测、固定 seed 可复现；支持多模型 × 提示词对比、JSONL 逐步记录、断点续跑与完整指标汇总。详见下方英文文档。 |
| `configs/` | 实验配置：`default.json`（快速单模型运行）、`compare.json`（下方实验表所用配置）。 |
| `tests/` | 标准库 `unittest` 测试：规则引擎、解析、LLM 错误分类、runner、结果汇总、配置。 |
| `gpt1_local_test.py` | **初代 GPT-1 (2018) 本地离线推理测试 (`openai-gpt`)**<br>使用 Hugging Face `transformers` 在纯离线环境下加载 OpenAI 初代 GPT-1 权重，实测早期自回归预训练模型的文本续写边界与时代局限性。 |

---

## 🎮 实验一：本地模型玩《恶魔轮盘》 (`emlpdCeshi.py` → `buckshot_experiment.py`)

### 实验动机 / Motivation
回合制 Roguelike / 博弈游戏具有离散的状态空间、明确的规则边界与可复现的随机种子，非常适合作为本地大模型的轻量级评测环境。本实验重点观察：
1. **概率与状态追踪**：模型能否根据剩余实弹/空包弹数量、放大镜与啤酒等道具状态做出合理决策。
2. **结构化输出稳定性**：本地中小参数模型在多轮交互中严格遵守 JSON 格式的能力。
3. **外部校验底线（Guardrail）**：当模型出现幻觉或选择非法动作（如使用不存在的道具）时，外部规则引擎拦截与重试兜底的实际效果。

### 运行环境与用法 / Quick Start

1. **前置依赖 / Prerequisites**
   - 本地安装并启动 [Ollama](https://ollama.com/)（默认端口 `http://localhost:11434/v1`）
   - 拉取测试模型（例如 `ollama pull qwen3:8b`）
   - 安装 Python 依赖：
     ```bash
     pip install -r requirements.txt
     ```

2. **运行新版评测 / Run the evaluation**
   ```bash
   cd PythonPractice/03_AI_and_LLM
   python buckshot_experiment.py run --config configs/default.json        # 真实调用 Ollama
   python buckshot_experiment.py run --config configs/default.json --dry-run --games 2  # 离线冒烟
   python -m unittest discover -s tests -v                                # 90 个单元测试
   ```

3. **旧版单文件（保留作对照） / Legacy script**
   ```bash
   python emlpdCeshi.py
   ```

> 新版的核心改动、指标定义、真实对比实验结果与局限见下方英文文档（数据来自 2026-12-24 的实际运行，未伪造）。

---

# Local-LLM Buckshot Roulette Evaluation

A small, reproducible benchmark in which local LLMs (served by Ollama through its OpenAI-compatible API) play a simplified *Buckshot Roulette* game. The project separates a pure-Python rules engine from the prompt/LLM layer and from the evaluation harness, so that rules can be tested offline and model/prompt comparisons are repeatable.

The original single-file script `emlpdCeshi.py` is kept untouched for reference. All new code lives beside it, and `buckshot_experiment.py` is the new entry point.

## Why this refactor matters (optimizations and real value)

| Before (`emlpdCeshi.py`) | After | Practical value |
| --- | --- | --- |
| Rules, turn loop, retries, fallback, and file I/O were all inside `run_single_game`, tightly coupled to the OpenAI call | `buckshot/engine.py` + `buckshot/dealer.py` are pure Python; the runner only asks "the current actor" for an action | Rules are unit-testable offline and deterministic under a fixed seed; swapping models or providers never touches game rules |
| Dealer `shoot_dealer` was resolved as "shoot yourself" (real bug); dealer turns were silently cut off after 6 actions; `use:magnifying_glass` was accepted even when the shell was already known | Shots are named by target (`shoot_player` for the dealer); both sides follow the same turn rules; `apply_action` accepts only actions from `legal_actions` | Win rates reflect model skill instead of engine bugs; illegal actions never mutate state |
| `MODEL`, `NUM_GAMES`, `LOG_FILE`, URL, and temperature were hard-coded at module level | A JSON config declares variants (model × temperature × prompt), games, seed base, retry budget, timeout, and result directory | One config runs a full comparison matrix; no absolute paths in code; easy for someone else to reproduce |
| Output parsing tried once; no field validation; timeout/connection errors crashed the whole run | Robust JSON extraction (`raw_decode`, fences, extra text, nested braces, multiple objects), field checks, error codes; LLM errors classified as `timeout` / `connection` / `http` / `unknown` and recorded as data | Dirty local-model output and network failures become countable metrics instead of losing hours of experiment time |
| Append-only JSONL mixed runs/models; no resume; only win rate, invalid count, average latency and counts | Per-run directory (`meta.json` + `games.jsonl`), config hash, tolerant reads, newline repair, dedupe, resume by `--run-id`; metrics include legal output rate, retries, fallbacks, latency mean/median/P95, self-shot live rate, average rounds | Interrupted experiments can continue without duplicate rows; comparisons stay separated and traceable |
| `legal_actions` iterated over a `set` (unstable prompt order); "average latency" averaged per-game means; self-shot-live detected by matching the Chinese substring "实弹" | Deterministic action order; latency measured per LLM request; `ActionResult` exposes structured `shell`/`target`/`damage` | Prompts are reproducible, and metrics are computed from the right events |

## Project layout

```
03_AI_and_LLM/
├── emlpdCeshi.py              # legacy single-file version, untouched
├── buckshot_experiment.py     # NEW entry point: `run` and `report`
├── buckshot/
│   ├── engine.py              # pure rules engine + turn progression (no LLM/network/IO)
│   ├── dealer.py              # deterministic dealer policy
│   ├── prompts.py             # system prompts (v1) + observation text builder
│   ├── parsing.py             # structured output parsing and error codes
│   ├── llm.py                 # minimal OpenAI-compatible client (timeouts, error classes)
│   ├── config.py              # JSON config → dataclasses, validation, config hash
│   ├── runner.py              # one game / batch, retries, fallback, JSONL writing, resume
│   ├── results.py             # JSONL I/O, dedupe, metrics, Markdown tables
│   └── cli.py                 # argument parsing for run/report
├── configs/
│   ├── default.json           # quick single-model run
│   └── compare.json           # model × prompt comparison (used for the results below)
├── tests/                     # unittest suite (no pytest needed)
│   ├── test_engine.py
│   ├── test_parsing.py
│   ├── test_llm.py
│   ├── test_runner.py
│   ├── test_results.py
│   └── test_config.py
├── results/                   # committed comparison run + test log; new runs are gitignored
├── requirements.txt
└── README.md
```

## Quick start

Prerequisites: Python 3.12 and a running Ollama with at least one pulled model (the examples use `qwen3:8b`).

```powershell
cd PythonPractice\03_AI_and_LLM
python -m pip install -r requirements.txt
ollama serve                       # skip if Ollama is already running as a service
ollama list                        # check model names

# one real run (configs/default.json: qwen3:8b, 3 games)
python buckshot_experiment.py run --config configs/default.json

# offline smoke test: scripted local "LLM", no network, no files written
python buckshot_experiment.py run --config configs/default.json --dry-run --games 2

# full model × prompt comparison from configs/compare.json
python buckshot_experiment.py run --config configs/compare.json --run-id compare-20261224

# re-aggregate an existing run (or any games.jsonl) without calling any model
python buckshot_experiment.py report results/compare-20261224

# tests (standard library only)
python -m unittest discover -s tests -v
```

Notes:

- The configs set `"reasoning_effort": "none"`. On the test machine, qwen3:8b spent about 60 s per request in hidden thinking without it, and about 3 s per request with it. Set the field to `null` if your OpenAI-compatible server rejects or ignores the parameter.
- The first request after a cold start may take 50–65 s while Ollama loads a model; the configs use a 180 s request timeout for that reason.
- The runner prints the `run_id` and result directory. To resume after an interruption, run the same command with the same `--run-id`; completed games are skipped, unfinished ones are rerun.
- `--variants label1,label2` runs a subset; `--games N` overrides the game count (it changes the config hash, so use a new run id).

## Configuration

Example (`configs/compare.json`):

```json
{
  "base_url": "http://localhost:11434/v1",
  "api_key": "ollama",
  "timeout_s": 180,
  "max_rounds": 40,
  "starting_hp": 3,
  "games": 10,
  "seed_base": 1000,
  "max_attempts": 3,
  "reasoning_effort": "none",
  "results_dir": "results",
  "variants": [
    {"label": "qwen3-8b-baseline", "model": "qwen3:8b", "temperature": 0.2, "prompt": "baseline"},
    {"label": "qwen3-8b-cautious", "model": "qwen3:8b", "temperature": 0.2, "prompt": "cautious"}
  ]
}
```

| Field | Meaning |
| --- | --- |
| `base_url`, `api_key` | OpenAI-compatible endpoint and placeholder key (`api_key` is never written to meta/results) |
| `timeout_s` | Per-request timeout passed to the OpenAI client |
| `max_rounds` | Round limit; if both players are alive afterwards the game is a draw |
| `starting_hp` | Starting/max HP for both players (legacy default 3) |
| `games` | Games per variant; seeds are `seed_base + 1 ... seed_base + games` |
| `seed_base` | 1000 reproduces the legacy seed scheme (`1000 + game_id`) |
| `max_attempts` | Max LLM requests per player decision (3 = up to two retries), then fallback |
| `reasoning_effort` | Optional string forwarded to Ollama via `extra_body`; `"none"` disables qwen3 thinking, `null` omits it |
| `results_dir` | Directory for run artifacts (relative to the working directory or absolute) |
| `variants[]` | Each entry: unique `label`, Ollama `model` name, `temperature`, and `prompt` id (`baseline` or `cautious`) |

Unknown fields and invalid values are rejected at load time with a clear error message. The config hash (SHA-256 of the canonical config snapshot, without `api_key`) is stored in `meta.json` and in every game record.

## How a game is run

1. `runner.run_game()` creates `BuckshotGame(seed, max_rounds, starting_hp).start()`.
2. While `game.current_actor` is not `None`:
   - **Player's turn**: build messages from the prompt registry + observation text; send them through the injected LLM client; parse the response; check the action against `game.legal_actions(game.player)`; execute a legal action (or retry with a validation hint). After `max_attempts` failures, execute the first legal action as a fallback and mark it as fallback.
   - **Dealer's turn**: repeatedly apply `dealer_policy(game)` until its turn ends (items and blank self-shots can extend the turn).
   - Whenever a shot ends the turn, call `game.finish_turn()`; the engine handles handcuff skips, switching sides, the next round, the round cap, and the final winner.
3. A game record is appended to `results/<run_id>/games.jsonl` immediately after it finishes (flush + fsync). A crash only loses the game in progress.

Failure accounting per player decision:

- Each request is a `kind="llm_attempt"` step. Failures are classified as `transport_errors` (`timeout` / `connection` / `http` / `unknown`), `parse_failures` (empty response, no JSON, missing field, wrong field type), or `illegal_actions` (valid JSON but the action is not in the legal action list).
- `retries` is incremented every time another attempt follows a failed attempt; `fallbacks` counts decisions that ended in fallback.
- A fallback executes `legal_actions[0]`, which is always `shoot_dealer`, so it never triggers an invalid action. Fallback is not counted as a legal LLM output.

Record schema (one JSON object per line; fields most useful for analysis):

```json
{
  "variant": "qwen3-8b-baseline",
  "model": "qwen3:8b",
  "temperature": 0.2,
  "prompt_id": "baseline",
  "prompt_version": "v1",
  "prompt_hash": "…",
  "game_id": 1,
  "seed": 1001,
  "winner": "player | dealer | draw",
  "rounds": 6,
  "player_hp": 2,
  "dealer_hp": 0,
  "stats": {"llm_attempts": 8, "legal_outputs": 8, "parse_failures": 0, "illegal_actions": 0, "transport_errors": 0, "decisions": 8, "retries": 0, "fallbacks": 0, "first_try_legal": 8, "self_shots": 3, "self_shot_live": 2},
  "steps": [
    {"kind": "llm_attempt", "round": 1, "attempt": 1, "action": "use:magnifying_glass", "thought": "…", "parse_ok": true, "legal": true, "llm_error": null, "parse_error": null, "latency_s": 2.63, "raw": "…", "description": "…", "turn_over": false, "shell": null, "target": null, "damage": 0},
    {"kind": "dealer_action", "round": 1, "actor": "dealer", "action": "shoot_player", "legal": true, "turn_over": true, "shell": "blank", "target": "Player", "damage": 0},
    {"kind": "fallback", "round": 2, "attempts": 3, "action": "shoot_dealer", "legal": true, "turn_over": true}
  ],
  "history": ["…"],
  "game_wall_time_s": 32.2,
  "finished_at": "…",
  "run_id": "…",
  "config_hash": "…",
  "schema_version": 1
}
```

## Rules and fixes relative to the legacy version

Unchanged rules:

- A reload puts 1–4 live and 1–4 blank shells in the chamber in random order and gives each side 2 random items (cap 6, first 6 kept). Shells are drawn from the top of the list (the end); all randomness comes from `random.Random(seed)`.
- Items: magnifying glass reveals the current shell; beer discards it (and reloads if that empties the chamber); cigarettes heal 1 HP up to max; handsaw doubles the next shot's damage; handcuffs make the opponent skip their next turn.
- Shooting: live shot at self ends the turn and deals damage; blank shot at self keeps the turn; shooting the opponent always ends the turn. Saw damage is consumed by any shot, including a blank one. Handcuffs and saw may be used more than once if you own multiple copies; smoking at full HP consumes the item.
- After a shot, if the chamber is empty and both are alive, it is reloaded immediately (which also grants items). HP has a floor of 0. Reaching `max_rounds` with both alive is a draw.

Fixed in the new engine:

1. **Dealer self-target bug** (legacy line 141): the dealer's `shoot_dealer` resolved to the dealer himself. Shots are now target-named: the player chooses `shoot_dealer` / `shoot_self`; the dealer chooses `shoot_player` / `shoot_self`. `tests/test_engine.py::test_dealer_shoots_player_not_self` is the regression test.
2. **Dealer 6-step truncation** (legacy `guard < 6`): the dealer now follows exactly the same turn rules as the player; the only safety limit is a generous per-game step counter (`MAX_STEPS_PER_GAME = 5000`) that raises instead of silently changing the turn. Regression test: `test_dealer_turn_is_not_truncated_after_six_actions`.
3. **Magnifier consistency**: with a known shell, `legal_actions` omitted the magnifier while `apply_action` still accepted it. `apply_action` now accepts only listed legal actions, so it is rejected and leaves state unchanged (`test_second_magnifier_rejected_when_shell_already_known`).

## Metrics

Definitions (all computed in `buckshot/results.py::aggregate_records`; records are deduplicated by `(variant, game_id)` keeping the last one before aggregation):

| Metric | Definition |
| --- | --- |
| `games`, W/D/L | Completed records; player wins / draws / dealer wins |
| `win_rate` | player wins / games (draws stay in the denominator and are reported separately) |
| `legal_output_rate` | legal LLM outputs / all LLM requests, including retries and failed requests |
| `first_try_legal_rate` | decisions whose first request was legal / all player decisions |
| `illegal_actions` | responses that parsed structurally but named an action outside `legal_actions` |
| `parse_failures` | responses that produced no valid `{thought, action}` (includes empty responses) |
| `transport_errors` | requests that failed at the transport/HTTP layer (timeout, connection, HTTP status, etc.) |
| `retries` | total failed attempts that were followed by another attempt (i.e. Σ(attempts per decision − 1)) |
| `fallbacks` | decisions where `max_attempts` was exhausted and a fallback action was executed |
| `latency_mean_s`, `latency_median_s`, `latency_p95_s` | over every LLM request's measured wall time, including failed requests; P95 uses linear interpolation |
| `self_shot_live_rate` | player self-shots that were live / all player self-shots (counts are also stored) |
| `avg_rounds` | mean number of rounds per game |

`report` prints two Markdown tables: the main model × metric table and a reliability breakdown (attempts, legal outputs, parse failures, illegal actions, transport errors, decisions, retries, fallbacks).

## Experiment

### Setup

- Date: 2026-12-24 (Asia/Singapore). Windows 11, Python 3.12.10, `openai` 3.58.0, local Ollama.
- Config: `configs/compare.json`. 10 games per variant; seeds 1001–1010 (same seeds for every variant); temperature 0.2; `max_rounds=40`; `starting_hp=3`; `max_attempts=3`; `reasoning_effort="none"`; timeout 180 s; dealer policy `dealer_policy` in `buckshot/dealer.py`.
- Variants: qwen3:8b with `baseline` and `cautious` prompts, qwen3.5:4b with `baseline`, gemma4:e4b with `baseline`.
- Run id: `compare-20261224`; raw data: `results/compare-20261224/games.jsonl`; report: `results/compare-20261224/report.md`; unit-test log: `results/test_output.txt`.

### Results

Generated by `python buckshot_experiment.py report results/compare-20261224` (the same report was saved to `results/compare-20261224/report.md`); the raw rows are in `results/compare-20261224/games.jsonl`.

| Variant | Model | Prompt | Games | W/D/L | Win rate | Legal output rate | First-try legal rate | Illegal actions | Retries | Fallbacks | Latency mean (s) | Latency P95 (s) | Self-shot live rate | Avg rounds |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| qwen3-8b-baseline | qwen3:8b | baseline | 10 | 5/0/5 | 50.0% | 100.0% | 100.0% | 0 | 0 | 0 | 4.01 | 5.37 | 41.2% | 3.2 |
| qwen3-8b-cautious | qwen3:8b | cautious | 10 | 5/0/5 | 50.0% | 98.3% | 98.2% | 1 | 1 | 0 | 3.80 | 4.54 | 30.8% | 3.3 |
| qwen3.5-4b-baseline | qwen3.5:4b | baseline | 10 | 3/0/7 | 30.0% | 92.1% | 92.7% | 6 | 7 | 0 | 1.88 | 4.49 | 59.1% | 3.6 |
| gemma4-e4b-baseline | gemma4:e4b | baseline | 10 | 3/0/7 | 30.0% | 96.7% | 96.6% | 2 | 2 | 0 | 1.95 | 2.81 | 100.0% | 3.5 |

Reliability breakdown:

| Variant | LLM attempts | Legal outputs | Parse failures | Illegal actions | Transport errors | Decisions | Retries | Fallbacks |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| qwen3-8b-baseline | 78 | 78 | 0 | 0 | 0 | 78 | 0 | 0 |
| qwen3-8b-cautious | 58 | 57 | 0 | 1 | 0 | 57 | 1 | 0 |
| qwen3.5-4b-baseline | 89 | 82 | 1 | 6 | 0 | 82 | 7 | 0 |
| gemma4-e4b-baseline | 61 | 59 | 0 | 2 | 0 | 59 | 2 | 0 |

Supporting counts: player self-shots / live self-shots were 17/7 (qwen3:8b baseline), 13/4 (qwen3:8b cautious), 22/13 (qwen3.5:4b), and 3/3 (gemma4:e4b). There were no draws, no transport errors, and no fallbacks in this run; every invalid output was eventually recovered by a retry (after which the model produced a legal action).

### Conclusions

1. In this 10-game sample, qwen3:8b was clearly the most reliable at following the output contract: 78/78 legal outputs with the baseline prompt and 57/58 with the cautious prompt, winning 5/10 under both. qwen3.5:4b produced the most invalid outputs (6 illegal actions plus 1 truncated/parse-failing response, 7 retries) and won 3/10.
2. The cautious prompt reduced qwen3:8b's self-shot-live rate (41.2% → 30.8%, i.e. 7/17 → 4/13) and slightly lowered mean latency (4.01 s → 3.80 s), but the win rate stayed at 5/10 and it introduced one illegal action; with N=10 there is no evidence that the extra prompt text improves outcomes.
3. gemma4:e4b rarely chose to shoot itself (3 self-shots) and all three happened to be live, which is a useful example of why the self-shot-live rate needs to be read together with the self-shot count rather than alone; its overall 3/10 win rate matched qwen3.5:4b despite better legality (96.7% vs 92.1%).
4. Latency separated the models more than legality did: qwen3:8b averaged about 4 s per request on this machine, while the two 4B-class models averaged under 2 s. All observed failures stayed within the retry loop (fallbacks = 0), so the retry/fallback design was exercised only by retries here.
5. These numbers are descriptive only: 10 seeds per variant, one machine, one temperature, and no significance testing. Rerun with more seeds before treating the ordering as a stable result.

## Tests

```powershell
python -m unittest discover -s tests -v
```

Result at the time of writing: `Ran 90 tests ... OK` (about 0.1 s of pure-Python execution). Coverage includes:

- **Engine** (32 tests): reload determinism/composition/item cap, legal action list by actor/items/known shell, all five items and boundaries, invalid actions leave state untouched, blank/live self-shots, turns, handcuff skips (both sides), reload on empty, HP floor, win/loss/draw, both bug regression tests, dealer policy choices.
- **Parsing**: clean/fenced JSON, extra text, nested braces, multiple objects, missing fields, wrong types, empty responses.
- **LLM client**: success and `timeout` / `connection` / `http` / `unknown` classification, malformed response, `reasoning_effort` forwarding (fake client, no network).
- **Runner** (fake LLM): first-try legal, illegal→retry, parse/transport failures, fallback after `max_attempts`, configurable attempts, stats/record schema.
- **Results/config**: JSONL tolerant reads (including torn UTF-8 line), newline repair after a torn write, dedupe, resume skip and config-mismatch refusal, metrics math, percentile, config validation and hashing.

## Limitations

- **Small sample.** 10 games per variant on one machine; the table shows descriptive statistics only, with no confidence intervals or significance tests. Treat differences of a few games as noise.
- **Simplified game.** This is the legacy ruleset, not the full commercial game: fixed starting HP of 3, items are granted on every reload, no item-use-per-turn cap, a hand-written deterministic dealer that never uses handcuffs or a magnifying glass. Only the player is played by an LLM.
- **Model runs are not deterministic.** Seeds and config are recorded, and the engine is deterministic given actions, but temperature 0.2 still makes the model's choices vary. Rerunning the same config produces a new run and may yield different numbers.
- **Ollama-specific option.** `reasoning_effort` is forwarded via `extra_body`; it was verified against Ollama (qwen3:8b), but other OpenAI-compatible servers may ignore or reject it. Set it to `null` for portability.
- **Latency is machine- and load-dependent** (GPU/CPU split, model cold starts, Ollama queueing). It is meaningful for relative comparison on this machine, not as an absolute benchmark.
- **No concurrent-writer lock.** Resume/dedupe assumes runs are sequential. Two processes writing the same `run_id` at the same time could race. A torn line is tolerated, but a concurrent duplicate could still confuse resume.
- **No retry on dealer or for invalid config.** The dealer is deterministic, so dealer steps are not retried; a config error stops the run before writing records.
- **Only one run is tracked.** New directories under `results/` are gitignored to keep the repository small; the committed `results/compare-20261224/` is the data behind the table above (349 KB). Regenerate the report with `report results/compare-20261224` or rerun the config to produce a fresh run.

## Next steps

1. Run 30–50 games per variant (same seeds) and add simple confidence intervals; optionally repeat at temperature 0.7 to measure sensitivity.
2. Add one or two more prompt strategies (e.g. an explicit probability/quantity-aware strategy) and compare them with the same seeds.
3. Track per-request token usage and prompt-cache hits to separate model quality from prompt-processing overhead.
4. Add a `--resume-latest` convenience (or a `report` summary over multiple runs) once there are enough runs to aggregate.
5. Try a reasoning-enabled variant of qwen3:8b (without `reasoning_effort="none"`) on a smaller sample to quantify the latency/quality trade-off.
