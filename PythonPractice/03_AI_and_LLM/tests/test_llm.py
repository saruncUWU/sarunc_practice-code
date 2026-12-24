"""LLM 客户端封装测试：用假 client 验证成功/异常分类/畸形响应，不联网。"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from buckshot.llm import ChatClient, classify_error


class _StatusError(Exception):
    status_code = 503


class _Completions:
    def __init__(self, result=None, exc: BaseException | None = None) -> None:
        self.result = result
        self.exc = exc
        self.last_kwargs: dict | None = None

    def create(self, **kwargs):
        self.last_kwargs = kwargs
        if self.exc is not None:
            raise self.exc
        return self.result


class _FakeOpenAI:
    def __init__(self, result=None, exc: BaseException | None = None) -> None:
        self.completions = _Completions(result=result, exc=exc)
        self.chat = SimpleNamespace(completions=self.completions)


def _response(content, finish_reason="stop"):
    return SimpleNamespace(
        choices=[
            SimpleNamespace(
                message=SimpleNamespace(content=content),
                finish_reason=finish_reason,
            )
        ]
    )


class ChatClientTests(unittest.TestCase):
    def _client(self, fake: _FakeOpenAI) -> ChatClient:
        return ChatClient(
            base_url="http://localhost:11434/v1", api_key="ollama", timeout_s=1.0, client=fake
        )

    def test_success_returns_text_latency_and_finish_reason(self) -> None:
        fake = _FakeOpenAI(result=_response("  hello  ", finish_reason="stop"))
        client = self._client(fake)
        response = client.complete(
            model="qwen3:8b",
            temperature=0.2,
            messages=[{"role": "user", "content": "hi"}],
        )
        self.assertIsNone(response.error)
        self.assertEqual(response.text, "hello")
        self.assertEqual(response.finish_reason, "stop")
        self.assertGreaterEqual(response.latency_s, 0.0)
        self.assertEqual(fake.completions.last_kwargs["model"], "qwen3:8b")
        self.assertEqual(fake.completions.last_kwargs["temperature"], 0.2)
        self.assertNotIn("extra_body", fake.completions.last_kwargs)

    def test_reasoning_effort_is_passed_via_extra_body(self) -> None:
        fake = _FakeOpenAI(result=_response("ok"))
        client = self._client(fake)
        client.complete(
            model="qwen3:8b",
            temperature=0.2,
            messages=[],
            reasoning_effort="none",
        )
        self.assertEqual(
            fake.completions.last_kwargs["extra_body"],
            {"reasoning_effort": "none"},
        )

    def test_empty_content_is_not_a_transport_error(self) -> None:
        fake = _FakeOpenAI(result=_response(None))
        response = self._client(fake).complete(
            model="m", temperature=0.0, messages=[]
        )
        self.assertIsNone(response.error)
        self.assertEqual(response.text, "")

    def test_timeout_classified(self) -> None:
        fake = _FakeOpenAI(exc=TimeoutError("timed out"))
        response = self._client(fake).complete(model="m", temperature=0.0, messages=[])
        self.assertEqual(response.error, "timeout")
        self.assertEqual(response.text, "")
        self.assertIn("TimeoutError", response.error_detail)

    def test_connection_error_classified(self) -> None:
        fake = _FakeOpenAI(exc=ConnectionError("refused"))
        response = self._client(fake).complete(model="m", temperature=0.0, messages=[])
        self.assertEqual(response.error, "connection")

    def test_http_status_error_classified(self) -> None:
        fake = _FakeOpenAI(exc=_StatusError("service unavailable"))
        response = self._client(fake).complete(model="m", temperature=0.0, messages=[])
        self.assertEqual(response.error, "http")
        self.assertIn("_StatusError", response.error_detail)

    def test_unknown_error_classified(self) -> None:
        fake = _FakeOpenAI(exc=ValueError("weird"))
        response = self._client(fake).complete(model="m", temperature=0.0, messages=[])
        self.assertEqual(response.error, "unknown")

    def test_malformed_response_marked_as_error(self) -> None:
        fake = _FakeOpenAI(result=SimpleNamespace(choices=[]))
        response = self._client(fake).complete(model="m", temperature=0.0, messages=[])
        self.assertEqual(response.error, "unknown")
        self.assertIn("malformed_response", response.error_detail)

    def test_classify_error_helper(self) -> None:
        self.assertEqual(classify_error(TimeoutError()), "timeout")
        self.assertEqual(classify_error(ConnectionError()), "connection")
        self.assertEqual(classify_error(_StatusError()), "http")
        self.assertEqual(classify_error(RuntimeError("x")), "unknown")


if __name__ == "__main__":
    unittest.main()
