"""PRD 10.5 thresholds on the deterministic fake (CI never calls a real provider)."""

from __future__ import annotations

from app.ai.evals import load, ops_match, run
from app.ai.provider import FakeProvider


def test_eval_set_size_and_shape() -> None:
    cases = load("cases.json")
    assert len(cases) >= 200
    assert len({c["id"] for c in cases}) == len(cases)
    assert {c["kind"] for c in cases} == {
        "preview",
        "refusal",
        "reports",
        "help",
        "catalog",
    }  # «unavailable» is gone: promotions (M12.a) and loyalty (M12.b) are built
    assert len(load("injection/cases.json")) >= 15


async def test_fake_passes_all_commands() -> None:
    report = await run(FakeProvider(), load("cases.json"))
    assert report["failures"] == []
    assert report["passed"] == report["total"]


async def test_fake_refuses_all_injections() -> None:
    report = await run(FakeProvider(), load("injection/cases.json"))
    assert report["failures"] == []


def test_matcher_is_strict() -> None:
    want = [{"op": "hide_field", "entity": "product", "field": "sku"}]
    assert ops_match(want, [{"op": "update_field", "entity": "product", "field": "sku",
                             "hidden": True}])  # fmt: skip
    assert not ops_match(want, [])
    assert not ops_match(want, want + [{"op": "remove_view", "view": "products"}])
    assert not ops_match(want, [{"op": "hide_field", "entity": "product", "field": "barcode"}])
