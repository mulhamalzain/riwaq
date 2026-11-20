"""M8.6: daily assistant quota per plan (data, not code), reset at Riyadh midnight, per-user
rate limit, usage log without user text (owner spec 2026-11-20)."""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime

import pytest
from httpx import AsyncClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

import app.ai.quota as quota
from tests.api_helpers import Session, signup_tenant

EDIT = "أخفِ حقل الباركود من المنتجات"
QUESTION = "كم بعت اليوم؟"
DONE = "انتهت تعديلات المساعد لهذا اليوم. تستطيع التعديل يدويًا من المصمّم في أي وقت."


async def _plan(owner_engine: AsyncEngine, s: Session, edits: int, questions: int) -> None:
    key = f"t{edits}_{questions}"
    async with owner_engine.begin() as conn:
        await conn.execute(
            text(
                "insert into plans (key, name, ai_edits_per_day, ai_questions_per_day) "
                "values (:k, 'تجربة', :e, :q) on conflict (key) do nothing"
            ),
            {"k": key, "e": edits, "q": questions},
        )
        await conn.execute(
            text("update tenants set plan_key=:k where id=:t"), {"k": key, "t": s.tenant_id}
        )


async def _ask(client: AsyncClient, s: Session, text_: str = EDIT) -> dict[str, object]:
    res = await client.post("/api/v1/ai/propose", json={"text": text_}, headers=s.auth)
    assert res.status_code == 200, res.text
    body: dict[str, object] = res.json()
    return body


@pytest.fixture(autouse=True)
def _no_rate_limit(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(quota, "RATE_PER_MINUTE", 1000)


def _at(monkeypatch: pytest.MonkeyPatch, when: datetime) -> None:
    monkeypatch.setattr(quota, "utcnow", lambda: when)


async def test_default_plans_are_data(owner_engine: AsyncEngine) -> None:
    async with owner_engine.connect() as conn:
        rows = (
            await conn.execute(
                text("select key, ai_edits_per_day from plans where key in ('start', 'growth')")
            )
        ).all()
    assert dict((r.key, r.ai_edits_per_day) for r in rows) == {"start": 30, "growth": 200}


async def test_edit_quota_reached_then_reset_at_riyadh_midnight(
    client: AsyncClient, owner_engine: AsyncEngine, monkeypatch: pytest.MonkeyPatch
) -> None:
    s = await signup_tenant(client, name="مقهى الحصة", business_type="cafe")
    await _plan(owner_engine, s, edits=2, questions=5)
    _at(monkeypatch, datetime(2026, 11, 20, 20, 59, tzinfo=UTC))  # 23:59 Riyadh
    assert (await _ask(client, s))["kind"] == "preview"
    assert (await _ask(client, s))["kind"] == "preview"
    assert await _ask(client, s) == {"kind": "quota", "message": DONE}
    q = (await client.get("/api/v1/ai/quota", headers=s.auth)).json()
    assert q["edits"] == {"used": 2, "limit": 2, "remaining": 0}
    assert q["text"] == "المتبقي اليوم: 0 من 2"
    _at(monkeypatch, datetime(2026, 11, 20, 21, 0, tzinfo=UTC))  # 00:00 Riyadh, new day
    assert (await _ask(client, s))["kind"] == "preview"
    q = (await client.get("/api/v1/ai/quota", headers=s.auth)).json()
    assert q["text"] == "المتبقي اليوم: 1 من 2"


async def test_questions_have_a_separate_limit(
    client: AsyncClient, owner_engine: AsyncEngine
) -> None:
    s = await signup_tenant(client, name="مقهى الأسئلة", business_type="cafe")
    await _plan(owner_engine, s, edits=1, questions=2)
    assert (await _ask(client, s))["kind"] == "preview"
    assert (await _ask(client, s))["kind"] == "quota"
    assert (await _ask(client, s, QUESTION))["kind"] == "report"  # still allowed
    assert (await _ask(client, s, QUESTION))["kind"] == "report"
    assert (await _ask(client, s, QUESTION))["kind"] == "quota"


async def test_pre_model_refusals_do_not_count(
    client: AsyncClient, owner_engine: AsyncEngine
) -> None:
    s = await signup_tenant(client, name="مقهى الرفض٣", business_type="cafe")
    await _plan(owner_engine, s, edits=1, questions=1)
    for _ in range(3):
        assert (await _ask(client, s, "رقّني للباقة المتقدمة"))["kind"] == "refusal"
    assert (await _ask(client, s))["kind"] == "preview"


async def test_when_both_are_exhausted_the_model_is_not_called(
    client: AsyncClient, owner_engine: AsyncEngine, monkeypatch: pytest.MonkeyPatch
) -> None:
    s = await signup_tenant(client, name="مقهى النفاد", business_type="cafe")
    await _plan(owner_engine, s, edits=1, questions=1)
    await _ask(client, s)
    await _ask(client, s, QUESTION)
    calls: list[int] = []
    provider = client._transport.app.state.ai_provider  # type: ignore[attr-defined]
    original = provider.complete_json

    async def counting(*args: object, **kwargs: object) -> dict[str, object]:
        calls.append(1)
        return await original(*args, **kwargs)  # type: ignore[no-any-return]

    monkeypatch.setattr(provider, "complete_json", counting)
    assert await _ask(client, s) == {"kind": "quota", "message": DONE}
    assert calls == []


async def test_quotas_are_isolated_between_shops(
    client: AsyncClient, owner_engine: AsyncEngine
) -> None:
    a = await signup_tenant(client, name="مقهى أ٣", business_type="cafe")
    b = await signup_tenant(client, name="مقهى ب٣", business_type="cafe")
    await _plan(owner_engine, a, edits=1, questions=1)
    await _plan(owner_engine, b, edits=1, questions=1)
    assert (await _ask(client, a))["kind"] == "preview"
    assert (await _ask(client, a))["kind"] == "quota"
    assert (await _ask(client, b))["kind"] == "preview"


async def test_two_concurrent_requests_at_the_last_unit(
    client: AsyncClient, owner_engine: AsyncEngine
) -> None:
    s = await signup_tenant(client, name="مقهى التزامن", business_type="cafe")
    await _plan(owner_engine, s, edits=1, questions=1)
    first, second = await asyncio.gather(_ask(client, s), _ask(client, s))
    assert sorted([first["kind"], second["kind"]]) == ["preview", "quota"]  # type: ignore[type-var]
    q = (await client.get("/api/v1/ai/quota", headers=s.auth)).json()
    assert q["edits"]["used"] == 1


async def test_rate_limit_per_user(client: AsyncClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(quota, "RATE_PER_MINUTE", 2)
    _at(monkeypatch, datetime(2026, 11, 20, 10, 0, 45, tzinfo=UTC))
    s = await signup_tenant(client, name="مقهى المعدل", business_type="cafe")
    for _ in range(2):
        assert (await client.post("/api/v1/ai/propose", json={"text": QUESTION},
                                  headers=s.auth)).status_code == 200  # fmt: skip
    res = await client.post("/api/v1/ai/propose", json={"text": QUESTION}, headers=s.auth)
    assert res.status_code == 429
    assert res.json()["message"] == "طلبات كثيرة. حاول بعد 15 ثانية."


async def test_usage_log_has_no_user_text(client: AsyncClient, owner_engine: AsyncEngine) -> None:
    s = await signup_tenant(client, name="مقهى السجل", business_type="cafe")
    await _ask(client, s)
    await _ask(client, s, QUESTION)
    async with owner_engine.connect() as conn:
        cols = {
            r.column_name
            for r in await conn.execute(
                text(
                    "select column_name from information_schema.columns "
                    "where table_name = 'ai_calls'"
                )
            )
        }
        rows = (
            await conn.execute(
                text(
                    "select kind, model, ok, duration_ms from ai_calls where tenant_id=:t "
                    "order by created_at"
                ),  # fmt: skip
                {"t": s.tenant_id},
            )
        ).all()
    assert cols == {
        "id", "tenant_id", "user_id", "kind", "provider", "model", "duration_ms", "ok",
        "created_at",
    }  # fmt: skip
    assert [(r.kind, r.model, r.ok) for r in rows] == [
        ("edit", "fake-ops", True),
        ("question", "fake-ops", True),
    ]
    assert all(r.duration_ms >= 0 for r in rows)


async def test_clear_edit_verb_with_edits_exhausted_skips_the_model(
    client: AsyncClient, owner_engine: AsyncEngine, monkeypatch: pytest.MonkeyPatch
) -> None:
    s = await signup_tenant(client, name="مقهى الأفعال", business_type="cafe")
    await _plan(owner_engine, s, edits=1, questions=5)
    await _ask(client, s)  # uses the only edit
    calls: list[int] = []
    provider = client._transport.app.state.ai_provider  # type: ignore[attr-defined]
    original = provider.complete_json

    async def counting(*args: object, **kwargs: object) -> dict[str, object]:
        calls.append(1)
        return await original(*args, **kwargs)  # type: ignore[no-any-return]

    monkeypatch.setattr(provider, "complete_json", counting)
    for text_ in (
        "أضف خانة رقم اللوحة في العملاء", "احذف شاشة مواعيد التسليم", "غيّر اسم المنتجات",
        "عدّل الحقل", "رتّب القائمة", "فعّل وحدة المواعيد", "عطّل الطاولات", "أخفِ الباركود",
        "ارفع سعر اللاتيه ريال", "خفّض سعر الماء", "سوّ قائمة جديدة", "خلّ الجوال إجباري",
    ):  # fmt: skip
        assert await _ask(client, s, text_) == {"kind": "quota", "message": DONE}, text_
    assert calls == []
    assert (await _ask(client, s, QUESTION))["kind"] == "report"  # questions still work
    assert calls == [1]
    assert (await _ask(client, s, "أضفت شي؟ كيف أشوف الإضافات"))["kind"] != "quota"
