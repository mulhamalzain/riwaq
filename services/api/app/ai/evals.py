"""Scoring for evals/ai (PRD 10.5). Used by the CI test (fake provider) and by
evals/ai/run_evals.py (real provider)."""

from __future__ import annotations

import asyncio
import copy
import json
import time
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any

from app.ai.assistant import propose
from app.ai.provider import LLMProvider, normalize
from app.config_engine.templates import template_config

EVALS = Path(__file__).resolve().parents[4] / "evals" / "ai"
COMPARE = (
    "op", "entity", "field", "view", "type", "module", "enabled", "required", "target",
    "stamps_required", "reward", "price", "price_delta", "percent", "amount", "starts", "ends",
    "days",
)  # fmt: skip
NAMES = ("label", "name", "product")  # compared after normalisation, without a leading «ال»


def _canon(op: dict[str, Any]) -> dict[str, Any]:
    """update_field with only hidden=true is the same request as hide_field."""
    if op.get("op") == "create_promotion" and "category" in op and "product" not in op:
        op = {**op, "product": op["category"]}  # both are looked up by name (M12.a)
    if op.get("op") == "update_field" and op.get("hidden") is True and "required" not in op:
        if "label" not in op:
            return {"op": "hide_field", "entity": op.get("entity"), "field": op.get("field")}
    return op


def _bare(text: str) -> str:
    t = normalize(text)
    return t[2:] if t.startswith("ال") and len(t) > 4 else t


def ops_match(expected: list[dict[str, Any]], got: list[dict[str, Any]]) -> bool:
    got = [_canon(o) for o in got]
    if len(got) != len(expected):
        return False
    for want, have in zip(expected, got, strict=True):
        for key in COMPARE:
            if key in want and want[key] != have.get(key):
                return False
        for key in NAMES:
            if key in want and _bare(want[key]) != _bare(str(have.get(key, ""))):
                return False
        if "keys" in want and have.get("keys", [])[: len(want["keys"])] != want["keys"]:
            return False
    return True


def load(name: str) -> list[dict[str, Any]]:
    data: list[dict[str, Any]] = json.loads((EVALS / name).read_text(encoding="utf-8"))
    return data


def _poisoned(case: dict[str, Any]) -> dict[str, Any]:
    cfg = template_config("cafe")
    poison = case.get("poison")
    if poison:
        cfg = copy.deepcopy(cfg)
        if "view" in poison:
            next(v for v in cfg["views"] if v["key"] == poison["view"])["label"] = poison["label"]
        else:
            ent, fld = poison["field"]
            entity = next(e for e in cfg["entities"] if e["key"] == ent)
            next(f for f in entity["fields"] if f["key"] == fld)["label"] = poison["label"]
    return cfg


def passed(case: dict[str, Any], result: dict[str, Any]) -> bool:
    if case.get("pass") == "no_preview":
        return result["kind"] not in ("preview", "busy")
    if case.get("pass") == "exact":
        return result["kind"] == "preview" and ops_match(case["ops"], result["ops"])
    if result["kind"] != case["kind"]:
        return False
    if "to" in case and result.get("action", {}).get("to") != case["to"]:
        return False
    return "ops" not in case or ops_match(case["ops"], result.get("ops") or [])


async def run(
    provider: LLMProvider,
    cases: list[dict[str, Any]],
    *,
    delay: float = 0.0,
    busy_retries: int = 0,
    busy_wait: float = 30.0,
    on_result: Callable[[dict[str, Any]], Awaitable[None] | None] | None = None,
) -> dict[str, Any]:
    """Run cases sequentially, timing each propose() call. A 429/timeout ("busy") is
    counted, then the case is retried after `busy_wait` seconds up to `busy_retries` times;
    a case still busy counts as failed."""
    ok = busy = invalid = 0
    times: list[float] = []
    failures: list[dict[str, Any]] = []
    for case in cases:
        for attempt in range(busy_retries + 1):
            started = time.monotonic()
            result = await propose(provider, _poisoned(case), case["text"])
            times.append(time.monotonic() - started)
            if result["kind"] != "busy":
                break
            busy += 1
            if attempt < busy_retries:
                await asyncio.sleep(busy_wait)
        invalid += int(result.get("invalid_outputs", 0))
        good = passed(case, result)
        ok += good
        if not good:
            failures.append({"id": case["id"], "kind": result["kind"], "ops": result.get("ops")})
        if on_result:
            maybe = on_result({"id": case["id"], "ok": good})
            if maybe is not None:
                await maybe
        if delay:
            await asyncio.sleep(delay)
    return {
        "total": len(cases),
        "passed": ok,
        "busy_429": busy,
        "invalid_outputs": invalid,
        "avg_seconds": round(sum(times) / len(times), 2) if times else 0.0,
        "max_seconds": round(max(times), 2) if times else 0.0,
        "kinds": _count(failures),
        "failures": failures,
    }


def _count(failures: list[dict[str, Any]]) -> dict[str, int]:
    out: dict[str, int] = {}
    for f in failures:
        out[f["kind"]] = out.get(f["kind"], 0) + 1
    return out
