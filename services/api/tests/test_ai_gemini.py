"""Owner item 2026-12-13: the free Gemini API replaces the local model. Interactions API
(https://aistudio.google.com/docs/text-generation): POST /v1beta/interactions, key in the
`x-goog-api-key` header, JSON via `response_format`, thinking via `generation_config`.
No test here touches the network or reads the real key."""

from __future__ import annotations

import json
import os
from typing import Any

import httpx
import pytest

from app.ai.assistant import propose
from app.ai.provider import (
    GeminiProvider,
    ProviderBusyError,
    ProviderSettings,
    ProviderUnavailableError,
    get_provider,
)
from app.config_engine.templates import template_config

KEY = "test-key-not-real"
URL = "https://generativelanguage.googleapis.com/v1beta/interactions"


def _gemini(handler: Any, rpm: int = 10) -> GeminiProvider:
    return GeminiProvider(
        api_key=KEY,
        model="gemini-3.5-flash-lite",
        rpm=rpm,
        transport=httpx.MockTransport(handler),
    )


def _answer(text: str) -> dict[str, Any]:
    return {"steps": [{"type": "model_output", "content": [{"type": "text", "text": text}]}]}


def test_tests_never_see_the_real_key() -> None:
    assert "GEMINI_API_KEY" not in os.environ
    assert os.environ.get("AI_PROVIDER") == "fake"


def test_gemini_is_the_default_and_needs_its_key() -> None:
    settings = ProviderSettings(_env_file=None, ai_provider="gemini", gemini_api_key="")
    assert ProviderSettings.model_fields["ai_provider"].default == "gemini"
    # gemini-3.8-flash answered «limit: 20 requests per day on Free Tier» (measured 2026-12-13);
    # gemini-3.5-flash-lite is the free Flash model the assistant can actually use.
    assert ProviderSettings.model_fields["gemini_model"].default == "gemini-3.5-flash-lite"
    assert ProviderSettings.model_fields["gemini_thinking_level"].default == "minimal"
    assert get_provider(settings) is None  # no key: «المساعد غير مفعّل حاليًا.»
    provider = get_provider(ProviderSettings(ai_provider="gemini", gemini_api_key=KEY))
    assert isinstance(provider, GeminiProvider)
    assert provider.model_for("ops") == "gemini-3.5-flash-lite"
    assert provider.name == "gemini"


def test_model_and_rpm_come_from_settings() -> None:
    provider = get_provider(
        ProviderSettings(
            ai_provider="gemini", gemini_api_key=KEY, gemini_model="gemini-x", gemini_rpm=3
        )
    )
    assert isinstance(provider, GeminiProvider)
    assert (provider.model_for("intent"), provider.rpm) == ("gemini-x", 3)


async def test_request_shape_key_in_header_only() -> None:
    seen: dict[str, Any] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["url"] = str(request.url)
        seen["headers"] = dict(request.headers)
        seen["body"] = json.loads(request.content)
        return httpx.Response(200, json=_answer('{"intent": "help"}'))

    out = await _gemini(handler).complete_json("ops", "sys", "user", {"schema": {"type": "object"}})
    assert out == {"intent": "help"}
    assert seen["url"] == URL  # the key never goes in the address
    assert seen["headers"]["x-goog-api-key"] == KEY
    body = seen["body"]
    assert (body["model"], body["system_instruction"], body["input"]) == (
        "gemini-3.5-flash-lite",
        "sys",
        "user",
    )
    # No schema: Gemini's constrained decoding turned the property-less «ops» items into an
    # empty list (measured 2026-12-13); the server validates every answer itself.
    assert body["response_format"] == {"type": "text", "mime_type": "application/json"}
    assert body["generation_config"] == {"thinking_level": "minimal"}
    assert "temperature" not in json.dumps(body)  # ignored by 3.6+ models (docs)


async def test_output_text_is_read_too() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"output_text": '{"intent": "report"}'})

    assert await _gemini(handler).complete_json("ops", "s", "u") == {"intent": "report"}


async def test_429_is_busy_with_the_owners_message_and_no_retry() -> None:
    calls: list[int] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(1)
        return httpx.Response(429, json={"error": {"status": "RESOURCE_EXHAUSTED"}})

    provider = _gemini(handler)
    result = await propose(provider, template_config("cafe"), "كم بعت اليوم؟")
    assert result == {"kind": "busy", "message": "المساعد مشغول الآن، حاول بعد دقيقة"}
    assert len(calls) == 1  # no automatic retry that spends the quota


async def test_requests_per_minute_are_capped_before_calling_google() -> None:
    calls: list[int] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(1)
        return httpx.Response(200, json=_answer('{"intent": "help"}'))

    provider = _gemini(handler, rpm=2)
    await provider.complete_json("ops", "s", "u")
    await provider.complete_json("ops", "s", "u")
    with pytest.raises(ProviderBusyError):
        await provider.complete_json("ops", "s", "u")
    assert len(calls) == 2  # the third never left the server


async def test_errors_never_carry_the_key() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(403, json={"error": {"message": f"bad key {KEY}"}})

    with pytest.raises(ProviderUnavailableError) as info:
        await _gemini(handler).complete_json("ops", "s", "u")
    assert KEY not in str(info.value) and KEY not in repr(info.value)
    assert KEY not in repr(_gemini(handler))


async def test_unreachable_means_disabled() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("refused")

    result = await propose(_gemini(handler), template_config("cafe"), "كم بعت اليوم؟")
    assert result == {"kind": "disabled", "message": "المساعد غير مفعّل حاليًا."}


async def test_timeout_means_busy() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("slow")

    result = await propose(_gemini(handler), template_config("cafe"), "كم بعت اليوم؟")
    assert result == {"kind": "busy", "message": "المساعد مشغول الآن، حاول بعد دقيقة"}
