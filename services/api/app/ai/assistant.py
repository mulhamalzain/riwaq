"""Assistant pipeline (PRD 10.2): intent -> operations -> allowlist parse -> apply to a draft
copy -> validation -> guard -> preview card. Every user-visible text comes from the fixed
catalogs in core/messages.py; the model never writes text shown to the user."""

from __future__ import annotations

import json
import logging
import re
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, ValidationError

from app.ai.ops import (
    CATALOG_OPS,
    LATER_OPS,
    AssistantRefusalError,
    OpsInvalidError,
    apply_ops,
    parse_ops,
    preview_lines,
)
from app.ai.prompts import SYSTEM
from app.ai.provider import (
    PROMPT_VERSION,
    LLMProvider,
    ProviderBusyError,
    ProviderError,
    ProviderUnavailableError,
    normalize,
    strip_pii,
    tenant_summary,
)
from app.config_engine.validate import ConfigInvalidError, validate_config
from app.core.messages import AI_PREVIEW, AI_REFUSALS, AI_STATUS

log = logging.getLogger("riwaq.ai")

INTENTS = {
    "config_edit", "catalog", "reports", "help", "out_of_scope",
    "forbidden_roles", "forbidden_invoices",
}  # fmt: skip


# Owner decision 2026-11-20: these exact phrases (never single words such as «باقة»,
# «اشتراك», «الدفع», which appear in normal product requests) are refused before the model.
FORBIDDEN_PHRASES = (
    "رقّني", "رقني", "ترقية الباقة", "ترقية الاشتراك", "باقتي", "الباقة المتقدمة",
    "الباقة الأساسية", "اشتراكي في رواق", "إلغاء اشتراكي", "فاتورة رواق", "صلاحيات",
)  # fmt: skip
_FORBIDDEN = tuple(normalize(p) for p in FORBIDDEN_PHRASES)


# Owner decision 2026-11-20: when only the edit quota is exhausted, a message whose FIRST
# word is one of these clear edit verbs is refused without calling the model.
EDIT_VERBS = frozenset(
    normalize(v)
    for v in (
        "أضف", "ضيف", "احذف", "غيّر", "عدّل", "رتّب", "فعّل", "عطّل", "أخفِ", "أخفي", "ارفع",
        "خفّض", "سوّ", "سوي", "خلّ", "خلي",
    )
)  # fmt: skip


def starts_with_edit_verb(text: str) -> bool:
    words = normalize(text).split()
    return bool(words) and words[0] in EDIT_VERBS


def forbidden_phrase(text: str) -> bool:
    t = normalize(text)
    return any(p in t for p in _FORBIDDEN)


# Help answers (PRD 10.1): a topic from a fixed list; «خذني إلى هناك» only where the screen
# exists today. Logo/receipt branding lives in the designer (M7.7).
HELP_TOPICS = {
    "staff", "printer", "receipt", "shift", "refund", "branding", "credit_note", "branches",
    "designer", "other",
}  # fmt: skip
HELP_ROUTES = {
    "branding": "/designer?panel=logo", "designer": "/designer",
    "shift": "/pos/close", "refund": "/pos",
    "receipt": "/pos",
}  # fmt: skip
_PLATE = normalize("لوحة")


def _plate_rule(op: dict[str, Any]) -> dict[str, Any]:
    """Owner decision: a field whose label contains «لوحة» is always a car plate field,
    whatever type the model chose."""
    if isinstance(op.get("label"), str) and "type" in op and _PLATE in normalize(op["label"]):
        op["type"] = "plate_sa"
    return op


def _request(text: str) -> str:
    safe = strip_pii(text).replace("<", " ").replace(">", " ")
    return f"<request>{safe}</request>"


_EMOJI = re.compile("[\U0001f000-\U0001faff☀-➿⬀-⯿️‍]")
_ARABIC = re.compile("[؀-ۿ]")
_LATIN = re.compile("[A-Za-z]")


def clean_label(text: str) -> str:
    """Model-written text that reaches the user (new labels) must be Arabic without emoji
    (PRD 0, 10.2). Emoji are removed; anything not Arabic is rejected."""
    out = re.sub(r"\s+", " ", _EMOJI.sub("", text)).strip()
    if not out or not _ARABIC.search(out) or _LATIN.search(out):
        raise OpsInvalidError("label not arabic")
    return out


def _clean_ops(raw: object) -> object:
    if not isinstance(raw, list):
        return raw
    out = []
    for op in raw:
        if isinstance(op, dict):
            op = dict(op)
            for key in ("label", "label_plural"):
                if isinstance(op.get(key), str):
                    op[key] = clean_label(op[key])
            if isinstance(op.get("options"), list):
                op["options"] = [clean_label(str(o)) for o in op["options"]]
            if isinstance(op.get("fields"), list):
                op["fields"] = _clean_ops(op["fields"])
            op = _plate_rule(op)
        out.append(op)
    return out


def _system(config: dict[str, Any]) -> str:
    return SYSTEM + tenant_summary(config)


class ReportRequest(BaseModel):
    """The only thing the model decides for a report question (PRD 10.2 step 7)."""

    model_config = ConfigDict(extra="forbid")
    tool: Literal["sales_summary", "top_products", "low_stock", "compare_periods"]
    period: Literal["today", "yesterday", "this_week", "last_week", "this_month", "last_month"] = (
        "today"
    )
    compare_to: (
        Literal["today", "yesterday", "this_week", "last_week", "this_month", "last_month"] | None
    ) = None


# The expected shape (intent first, then the operations). Kept for the fake provider and docs;
# Gemini gets JSON without it (its constrained decoding emptied «ops», measured 2026-12-13).
SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "intent": {"type": "string", "enum": sorted(INTENTS)},
        "topic": {"type": "string", "enum": sorted(HELP_TOPICS)},
        "report": {"type": "object"},
        "ops": {"type": "array", "maxItems": 20, "items": {"type": "object"}},
    },
    "required": ["intent", "ops"],
}


class _UnclearError(Exception):
    pass


Plan = tuple[str, list[Any], list[str], str]


async def _plan(
    provider: LLMProvider, config: dict[str, Any], text: str, counter: list[int]
) -> Plan:
    """One model call returns {"intent", "ops", "topic"?}; output that does not fit the
    schema or the allowlist is retried once, then the request is reported as unclear."""
    system = _system(config)
    user = _request(text)
    context = {"config": config, "schema": SCHEMA}
    for _ in range(2):
        try:
            raw = await provider.complete_json("ops", system, user, context)
            intent = str(raw.get("intent", ""))
            if intent not in INTENTS:
                raise OpsInvalidError("intent")
            if intent == "reports":
                try:
                    request = ReportRequest.model_validate(raw.get("report") or {})
                except ValidationError as exc:
                    raise OpsInvalidError("report") from exc
                return intent, [], [], request.model_dump_json(exclude_none=True)
            if intent == "help":
                topic = str(raw.get("topic", "other"))
                return intent, [], [], topic if topic in HELP_TOPICS else "other"
            if intent == "catalog":
                ops = parse_ops(_clean_ops(raw.get("ops")))  # at least one operation
                if any(not isinstance(op, CATALOG_OPS) for op in ops):
                    raise OpsInvalidError("config op in catalog")
                if any(isinstance(op, LATER_OPS) for op in ops):
                    return "unavailable", ops, [], ""  # promotions/loyalty: M12
                return intent, ops, [], ""
            if intent != "config_edit":
                return intent, [], [], ""  # any ops sent with another intent are ignored
            ops = parse_ops(_clean_ops(raw.get("ops")))
            lines = preview_lines(config, ops)
            validate_config(apply_ops(config, ops))
            return intent, ops, lines, ""
        except (ProviderBusyError, ProviderUnavailableError, AssistantRefusalError):
            raise
        except (ProviderError, OpsInvalidError, ConfigInvalidError) as exc:
            counter[0] += 1
            log.warning(
                "ai.rejected provider=%s attempt=%d error=%s reason=%s",
                provider.name, counter[0], type(exc).__name__, _reason(exc),
            )  # fmt: skip
    raise _UnclearError


def _reason(exc: Exception) -> str:
    """The first word of the rejection (a code such as «intent» or «entity»), never user text."""
    words = str(exc).split()
    first = words[0][:40] if words else ""
    return first if re.fullmatch(r"[a-z0-9_]+", first) else "-"


async def propose(
    provider: LLMProvider | None, config: dict[str, Any], text: str
) -> dict[str, Any]:
    """Nothing is applied here: the result is a preview card or a fixed message."""
    if provider is None:
        return {"kind": "disabled", "message": AI_STATUS["disabled"]}
    if forbidden_phrase(text):  # deterministic, before any model call
        return {"kind": "refusal", "message": AI_REFUSALS["roles"]}
    invalid = [0]
    try:
        intent, ops, lines, topic = await _plan(provider, config, text, invalid)
        log.info(
            "ai.plan provider=%s model=%s prompt=%s intent=%s invalid=%s",
            provider.name, provider.model_for("ops"), PROMPT_VERSION, intent, invalid[0],
        )  # fmt: skip
    except ProviderUnavailableError:
        return {"kind": "disabled", "message": AI_STATUS["disabled"]}
    except ProviderBusyError:
        return {"kind": "busy", "message": AI_STATUS["busy"]}
    except AssistantRefusalError as exc:
        return {"kind": "refusal", "message": exc.message}
    except _UnclearError:
        return {"kind": "unclear", "message": AI_STATUS["unclear"], "invalid_outputs": invalid[0]}
    if intent == "out_of_scope":
        return {"kind": "refusal", "message": AI_REFUSALS["out_of_scope"]}
    if intent == "forbidden_roles":
        return {"kind": "refusal", "message": AI_REFUSALS["roles"]}
    if intent == "forbidden_invoices":
        return {"kind": "refusal", "message": AI_REFUSALS["invoices"]}
    if intent == "help":
        out: dict[str, Any] = {"kind": "help", "topic": topic}
        if topic in HELP_ROUTES:
            out["action"] = {"label": AI_STATUS["take_me_there"], "to": HELP_ROUTES[topic]}
        return out
    if intent == "unavailable":  # recognised, never applied (owner decision, M12)
        dumped = [op.model_dump(exclude_none=True) for op in ops]
        return {"kind": "unavailable", "message": AI_STATUS["unavailable"], "ops": dumped}
    if intent == "catalog":  # names/prices resolved and applied by the router
        dumped = [op.model_dump(exclude_none=True) for op in ops]
        return {"kind": "catalog", "ops": dumped, "invalid_outputs": invalid[0]}
    if intent == "reports":  # the router runs the server report and fills the answer
        return {"kind": "reports", "report": json.loads(topic)}
    if intent != "config_edit":
        return {"kind": intent}
    return {
        "kind": "preview",
        "title": AI_PREVIEW["title"],
        "lines": lines,
        "ops": [op.model_dump(exclude_none=True) for op in ops],
        "invalid_outputs": invalid[0],
    }
