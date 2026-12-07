"""LLM access (Groq, OpenAI-compatible chat completions with tool calling).

`get_llm()` returns None when no GROQ_API_KEY is set; callers then fall back to retrieval-only
answers (Copilot) or a fixed template (reports). Tests install a fake with `set_llm`.
"""

from __future__ import annotations

from typing import Any, Protocol

from app.core.config import get_settings
from app.core.logging import get_logger

log = get_logger(__name__)


class LLMError(Exception):
    pass


class LLM(Protocol):
    model: str

    async def chat(self, messages: list[dict[str, Any]], tools: list[dict] | None = None) -> dict[str, Any]:
        """Returns the assistant message as a dict: {"content": str | None, "tool_calls": [...]}."""
        ...


class GroqLLM:
    def __init__(self, api_key: str, model: str, fallback: str | None, timeout: float) -> None:
        from groq import AsyncGroq

        self.client = AsyncGroq(api_key=api_key, timeout=timeout, max_retries=1)
        self.model = model
        self.fallback = fallback

    async def chat(self, messages: list[dict[str, Any]], tools: list[dict] | None = None) -> dict[str, Any]:
        last: Exception | None = None
        for model in [m for m in (self.model, self.fallback) if m]:
            try:
                kwargs: dict[str, Any] = {"model": model, "messages": messages, "temperature": 0.1, "max_tokens": 1200}
                if tools:
                    kwargs.update(tools=tools, tool_choice="auto")
                resp = await self.client.chat.completions.create(**kwargs)
                msg = resp.choices[0].message
                self.model_used = model
                return {
                    "content": msg.content,
                    "tool_calls": [
                        {"id": tc.id, "name": tc.function.name, "arguments": tc.function.arguments}
                        for tc in (msg.tool_calls or [])
                    ],
                }
            except Exception as exc:  # noqa: BLE001 - try the fallback model, then give up
                log.warning("llm_call_failed", model=model, error=str(exc)[:200])
                last = exc
        raise LLMError("The language model is unavailable right now. Try again in a minute.") from last


_override: LLM | None = None
_overridden = False


def set_llm(llm: LLM | None) -> None:
    """Tests: install a fake (or None to simulate a missing key)."""
    global _override, _overridden
    _override, _overridden = llm, True


def reset_llm() -> None:
    global _override, _overridden
    _override, _overridden = None, False


def get_llm() -> LLM | None:
    if _overridden:
        return _override
    s = get_settings()
    if not s.groq_api_key or not s.groq_api_key.get_secret_value():
        return None
    return GroqLLM(s.groq_api_key.get_secret_value(), s.llm_model, s.llm_fallback_model, s.llm_timeout_seconds)
