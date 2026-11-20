"""Assistant pipeline (PRD 10.2): intent -> operations -> allowlist parse -> apply to a draft
copy -> validation -> guard -> preview card. Every user-visible text comes from the fixed
catalogs in core/messages.py; the model never writes text shown to the user."""

from __future__ import annotations

import logging
import re
from typing import Any

from app.ai.ops import (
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
        out.append(op)
    return out


def _system(config: dict[str, Any]) -> str:
    return SYSTEM + tenant_summary(config)


# Structured output schema (Ollama `format`): intent first, then the operations.
SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "intent": {"type": "string", "enum": sorted(INTENTS)},
        "ops": {"type": "array", "maxItems": 20, "items": {"type": "object"}},
    },
    "required": ["intent", "ops"],
}


class _UnclearError(Exception):
    pass


Plan = tuple[str, list[Any], list[str]]


async def _plan(
    provider: LLMProvider, config: dict[str, Any], text: str, counter: list[int]
) -> Plan:
    """One model call returns {"intent", "ops"}; output that does not fit the schema or
    the allowlist is retried once, then the request is reported as unclear."""
    system = _system(config)
    user = _request(text)
    context = {"config": config, "schema": SCHEMA}
    for _ in range(2):
        try:
            raw = await provider.complete_json("ops", system, user, context)
            intent = str(raw.get("intent", ""))
            if intent not in INTENTS:
                raise OpsInvalidError("intent")
            if intent != "config_edit":
                return intent, [], []  # any ops sent with another intent are ignored
            ops = parse_ops(_clean_ops(raw.get("ops")))
            lines = preview_lines(config, ops)
            validate_config(apply_ops(config, ops))
            return intent, ops, lines
        except (ProviderBusyError, ProviderUnavailableError, AssistantRefusalError):
            raise
        except (ProviderError, OpsInvalidError, ConfigInvalidError):
            counter[0] += 1
    raise _UnclearError


async def propose(
    provider: LLMProvider | None, config: dict[str, Any], text: str
) -> dict[str, Any]:
    """Nothing is applied here: the result is a preview card or a fixed message."""
    if provider is None:
        return {"kind": "disabled", "message": AI_STATUS["disabled"]}
    invalid = [0]
    try:
        intent, ops, lines = await _plan(provider, config, text, invalid)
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
    if intent != "config_edit":
        return {"kind": intent}  # catalog / reports / help: handled by M8.4 / M8.5
    return {
        "kind": "preview",
        "title": AI_PREVIEW["title"],
        "lines": lines,
        "ops": [op.model_dump(exclude_none=True) for op in ops],
        "invalid_outputs": invalid[0],
    }
