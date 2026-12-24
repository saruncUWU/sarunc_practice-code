"""实验配置：一份 JSON 描述“这次要跑哪些模型 × 提示词组合”。

配置里没有任何本机绝对路径：
- base_url 默认 Ollama 的 OpenAI 兼容地址，也可以换任何兼容服务；
- results_dir 可以是相对路径（相对运行命令时的当前目录）或绝对路径；
- 模型、温度、提示词策略、局数、种子基数、重试次数都在这里，不在代码里写死。

配置 hash 的计算不包含 api_key（不把密钥写进 meta/结果），
也不包含 timeout_s 之外的运行期对象；hash 会写进 meta.json 和每局记录，
用来判断“同一个 run_id 续跑时配置是否一致”。
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .prompts import PROMPTS

_TOP_KEYS = {
    "base_url",
    "api_key",
    "timeout_s",
    "max_rounds",
    "starting_hp",
    "games",
    "seed_base",
    "max_attempts",
    "reasoning_effort",
    "results_dir",
    "variants",
}
_VARIANT_KEYS = {"label", "model", "temperature", "prompt"}


@dataclass(frozen=True)
class Variant:
    """一个实验组：模型 + 温度 + 提示词策略，label 是结果表里的一行。"""

    label: str
    model: str
    temperature: float = 0.2
    prompt: str = "baseline"

    def snapshot(self) -> dict[str, Any]:
        return {
            "label": self.label,
            "model": self.model,
            "temperature": self.temperature,
            "prompt": self.prompt,
        }


@dataclass(frozen=True)
class ExperimentConfig:
    base_url: str = "http://localhost:11434/v1"
    api_key: str = "ollama"
    timeout_s: float = 60.0
    max_rounds: int = 40
    starting_hp: int = 3
    games: int = 3
    seed_base: int = 1000
    max_attempts: int = 3
    reasoning_effort: str | None = None  # 例如 "none" 可关闭 qwen3 思考；None 表示不传该参数
    results_dir: str = "results"
    variants: tuple[Variant, ...] = ()

    def snapshot(self) -> dict[str, Any]:
        """可写入磁盘/计算 hash 的配置快照（不含 api_key）。"""
        return {
            "base_url": self.base_url,
            "timeout_s": self.timeout_s,
            "max_rounds": self.max_rounds,
            "starting_hp": self.starting_hp,
            "games": self.games,
            "seed_base": self.seed_base,
            "max_attempts": self.max_attempts,
            "reasoning_effort": self.reasoning_effort,
            "results_dir": self.results_dir,
            "variants": [v.snapshot() for v in self.variants],
        }

    def config_hash(self) -> str:
        canonical = json.dumps(
            self.snapshot(), sort_keys=True, ensure_ascii=False, separators=(",", ":")
        )
        return hashlib.sha256(canonical.encode("utf-8")).hexdigest()

    def variant_by_label(self, label: str) -> Variant:
        for variant in self.variants:
            if variant.label == label:
                return variant
        raise KeyError(f"配置中没有名为 {label!r} 的 variant")


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def _as_int(data: dict[str, Any], key: str, *, minimum: int | None = None) -> int:
    value = data[key]
    _require(
        isinstance(value, int) and not isinstance(value, bool),
        f"配置项 {key} 必须是整数，当前为 {value!r}",
    )
    if minimum is not None:
        _require(value >= minimum, f"配置项 {key} 必须 >= {minimum}，当前为 {value}")
    return value


def _as_float(data: dict[str, Any], key: str, *, minimum: float | None = None) -> float:
    value = data[key]
    _require(
        isinstance(value, (int, float)) and not isinstance(value, bool),
        f"配置项 {key} 必须是数字，当前为 {value!r}",
    )
    if minimum is not None:
        _require(value >= minimum, f"配置项 {key} 必须 >= {minimum}，当前为 {value}")
    return float(value)


def _as_str(data: dict[str, Any], key: str) -> str:
    value = data[key]
    _require(isinstance(value, str) and bool(value.strip()), f"配置项 {key} 必须是非空字符串")
    return value.strip()


def config_from_dict(data: dict[str, Any]) -> ExperimentConfig:
    """从 dict 构造并严格校验配置；拼错字段会立刻报错，避免配置静默失效。"""
    _require(isinstance(data, dict), "配置文件的顶层必须是 JSON 对象")
    unknown = sorted(set(data) - _TOP_KEYS)
    _require(not unknown, f"配置文件包含未知字段：{unknown}；可用字段：{sorted(_TOP_KEYS)}")

    variants_raw = data.get("variants")
    _require(
        isinstance(variants_raw, list) and len(variants_raw) > 0,
        "variants 必须是非空列表（至少一个实验组）",
    )

    variants: list[Variant] = []
    labels: set[str] = set()
    for index, raw in enumerate(variants_raw):
        where = f"variants[{index}]"
        _require(isinstance(raw, dict), f"{where} 必须是 JSON 对象")
        unknown_variant = sorted(set(raw) - _VARIANT_KEYS)
        _require(not unknown_variant, f"{where} 包含未知字段：{unknown_variant}")
        for required in ("label", "model"):
            _require(required in raw, f"{where} 缺少必需字段 {required}")
        label = _as_str(raw, "label")
        _require(label not in labels, f"variant label 不能重复：{label!r}")
        labels.add(label)

        prompt = raw.get("prompt", "baseline")
        _require(isinstance(prompt, str) and prompt in PROMPTS,
                 f"{where}.prompt 必须是已注册的提示词之一：{sorted(PROMPTS)}")
        temperature = raw.get("temperature", 0.2)
        _require(
            isinstance(temperature, (int, float)) and not isinstance(temperature, bool)
            and temperature >= 0,
            f"{where}.temperature 必须是 >= 0 的数字",
        )
        variants.append(
            Variant(
                label=label,
                model=_as_str(raw, "model"),
                temperature=float(temperature),
                prompt=prompt,
            )
        )

    reasoning_effort = data.get("reasoning_effort")
    _require(
        reasoning_effort is None
        or (isinstance(reasoning_effort, str) and bool(reasoning_effort.strip())),
        "reasoning_effort 必须是字符串（如 'none'/'low'/'medium'/'high'）或 null",
    )

    config = ExperimentConfig(
        base_url=_as_str(data, "base_url") if "base_url" in data else "http://localhost:11434/v1",
        api_key=_as_str(data, "api_key") if "api_key" in data else "ollama",
        timeout_s=_as_float(data, "timeout_s", minimum=0.001) if "timeout_s" in data else 60.0,
        max_rounds=_as_int(data, "max_rounds", minimum=1) if "max_rounds" in data else 40,
        starting_hp=_as_int(data, "starting_hp", minimum=1) if "starting_hp" in data else 3,
        games=_as_int(data, "games", minimum=1) if "games" in data else 3,
        seed_base=_as_int(data, "seed_base") if "seed_base" in data else 1000,
        max_attempts=_as_int(data, "max_attempts", minimum=1) if "max_attempts" in data else 3,
        reasoning_effort=reasoning_effort.strip() if reasoning_effort else None,
        results_dir=_as_str(data, "results_dir") if "results_dir" in data else "results",
        variants=tuple(variants),
    )
    return config


def load_config(path: str | Path) -> ExperimentConfig:
    path = Path(path)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise FileNotFoundError(f"找不到配置文件：{path}") from exc
    except json.JSONDecodeError as exc:
        raise ValueError(f"配置文件不是合法 JSON：{path}（{exc}）") from exc
    return config_from_dict(data)
