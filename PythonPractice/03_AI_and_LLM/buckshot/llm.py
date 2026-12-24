"""OpenAI 兼容接口的最小封装：发一次请求，返回结构化结果。

设计选择：
- 这里不做重试。重试、兜底、统计属于实验策略，放在 runner 里才能被记录、被单测；
  因此构造 OpenAI 客户端时显式 max_retries=0，避免 SDK 偷偷重试导致耗时/次数失真。
- 超时、连接失败、HTTP 错误、畸形响应都在这里分类成 error 字段，而不是抛异常；
  这样一轮实验不会因为某一次请求失败而整个崩掉。
- openai 在 ChatClient.__init__ 里延迟导入；单元测试可以直接注入假的 client，
  引擎/解析等模块也不依赖 openai。
"""

from __future__ import annotations

import time
from dataclasses import dataclass


@dataclass(frozen=True)
class LLMResponse:
    text: str
    latency_s: float
    error: str | None = None  # timeout / connection / http / unknown；None 表示拿到响应
    error_detail: str = ""
    finish_reason: str | None = None


def classify_error(exc: BaseException) -> str:
    """把底层异常归类成实验里关心的几类。

    openai 的 APITimeoutError 是 APIConnectionError 的子类，所以按类名先判 timeout。
    按类名判断也避免本模块在测试时强依赖 openai / httpx 的异常构造细节。
    """
    name = type(exc).__name__
    if isinstance(exc, TimeoutError) or name in {
        "APITimeoutError",
        "TimeoutException",
        "ReadTimeout",
        "ConnectTimeout",
    }:
        return "timeout"
    if isinstance(exc, ConnectionError) or name in {
        "APIConnectionError",
        "ConnectError",
        "ConnectionError",
    }:
        return "connection"
    if getattr(exc, "status_code", None) is not None:
        return "http"
    return "unknown"


class ChatClient:
    """包装 openai.OpenAI 的最小客户端；只要实现了 complete() 就能替换它（测试/干跑）。"""

    def __init__(
        self,
        *,
        base_url: str,
        api_key: str,
        timeout_s: float,
        client: object | None = None,
    ) -> None:
        self.base_url = base_url
        self.timeout_s = timeout_s
        if client is None:
            from openai import OpenAI  # 延迟导入，方便离线测试其他模块

            # max_retries=0：失败就失败，重试次数由我们的 runner 记录。
            client = OpenAI(
                base_url=base_url,
                api_key=api_key,
                timeout=timeout_s,
                max_retries=0,
            )
        self._client = client

    def complete(
        self,
        *,
        model: str,
        temperature: float,
        messages: list[dict[str, str]],
        reasoning_effort: str | None = None,
    ) -> LLMResponse:
        started = time.perf_counter()
        create_kwargs: dict[str, object] = {
            "model": model,
            "temperature": temperature,
            "messages": messages,
        }
        if reasoning_effort:
            # Ollama 的 OpenAI 兼容接口用它控制推理模型的思考程度；
            # 例如 reasoning_effort="none" 可让 qwen3:8b 不再进入长时间思考（实测约 60s -> 3s）。
            # 对不支持该字段的兼容服务，请在配置里设为 null，不传这个参数。
            create_kwargs["extra_body"] = {"reasoning_effort": reasoning_effort}
        try:
            response = self._client.chat.completions.create(  # type: ignore[attr-defined]
                **create_kwargs
            )
        except Exception as exc:  # noqa: BLE001 - 任何请求异常都记为一次失败尝试
            return LLMResponse(
                text="",
                latency_s=time.perf_counter() - started,
                error=classify_error(exc),
                error_detail=f"{type(exc).__name__}: {exc}"[:500],
            )

        latency = time.perf_counter() - started
        try:
            choice = response.choices[0]
            content = choice.message.content or ""
            finish_reason = getattr(choice, "finish_reason", None)
        except Exception as exc:  # noqa: BLE001 - 本地服务偶尔返回不完整结构
            return LLMResponse(
                text="",
                latency_s=latency,
                error="unknown",
                error_detail=f"malformed_response: {type(exc).__name__}: {exc}"[:500],
            )
        return LLMResponse(
            text=str(content).strip(),
            latency_s=latency,
            finish_reason=finish_reason,
        )
