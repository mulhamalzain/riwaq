"""LLM provider layer (PRD 10.3): an abstract provider, a deterministic fake for tests and CI,
and an OpenAI-compatible adapter used for Groq (default). Keys come from the environment
only; nothing here logs request or response bodies.

Two model roles: `intent` (small, cheap classifier) and `ops` (stronger, emits operations)."""

from __future__ import annotations

import json
import re
from typing import Any, Literal, Protocol

import httpx
from pydantic_settings import BaseSettings, SettingsConfigDict

from app.core.messages import MODULE_LABELS

Role = Literal["intent", "ops"]
PROMPT_VERSION = "ai-2026-11-18.1"
GROQ_BASE_URL = "https://api.groq.com/openai/v1"


class ProviderError(Exception):
    """The provider failed or returned unusable output."""


class ProviderBusyError(ProviderError):
    """HTTP 429 from the provider (rate limit or quota)."""


class ProviderSettings(BaseSettings):
    model_config = SettingsConfigDict(extra="ignore")

    groq_api_key: str = ""
    groq_intent_model: str = "llama-3.1-8b-instant"
    groq_ops_model: str = "meta-llama/llama-4-scout-17b-16e-instruct"
    ai_timeout_seconds: float = 30.0


class LLMProvider(Protocol):
    name: str

    def model_for(self, role: Role) -> str: ...

    async def complete_json(
        self, role: Role, system: str, user: str, context: dict[str, Any] | None = None
    ) -> dict[str, Any]: ...


def get_provider(settings: ProviderSettings | None = None) -> LLMProvider | None:
    """Groq when its key is set; otherwise None (the assistant shows «غير مفعّل»).
    Further providers (Anthropic/OpenAI/Gemini) join this chain as fallbacks."""
    s = settings or ProviderSettings()
    if s.groq_api_key:
        return OpenAICompatProvider(
            base_url=GROQ_BASE_URL,
            api_key=s.groq_api_key,
            models={"intent": s.groq_intent_model, "ops": s.groq_ops_model},
            timeout=s.ai_timeout_seconds,
            name="groq",
        )
    return None


# ----------------------------------------------------------------- privacy helpers

_PHONE = re.compile(r"(?:\+?966|0)?5\d{8}\b|\+?\d[\d\s-]{8,}\d")
_EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")


def strip_pii(text: str) -> str:
    """Remove phone numbers and emails before text leaves the server (PRD 10.3)."""
    return _PHONE.sub("[رقم]", _EMAIL.sub("[بريد]", text))


def _clean(label: str) -> str:
    return label.replace("<", " ").replace(">", " ")


def tenant_summary(config: dict[str, Any]) -> str:
    """The part of the config the model may see: keys and labels only, no records, no
    official invoice entity. Labels are tenant-written text, so the whole block is marked as
    untrusted data and tags inside labels are neutralised."""
    lines = ["entities:"]
    for e in config.get("entities", []):
        if e.get("deleted_at") or e["key"] == "invoice":
            continue
        lines.append(f"- {e['key']} = {_clean(e['label'])}")
        for f in e.get("fields", []):
            if not f.get("deleted_at"):
                lock = " locked" if f.get("locked") else ""
                lines.append(f"  - {f['key']} = {_clean(f['label'])} ({f['type']}{lock})")
    lines.append("views:")
    for v in config.get("views", []):
        if not v.get("deleted_at") and v["entity"] != "invoice":
            lines.append(f"- {v['key']} = {_clean(v['label'])} ({v['type']} of {v['entity']})")
    lines.append("modules on: " + ", ".join(config.get("modules", [])))
    return "<tenant_data>\n" + "\n".join(lines) + "\n</tenant_data>"


# ------------------------------------------------------------------- adapters

_THINK = re.compile(r"<think>.*?</think>", re.DOTALL)


def _parse_json(content: str) -> dict[str, Any]:
    text = _THINK.sub("", content).strip()
    if text.startswith("```"):
        text = text.strip("`").removeprefix("json").strip()
    try:
        out = json.loads(text)
    except json.JSONDecodeError as exc:
        raise ProviderError("invalid json") from exc
    if not isinstance(out, dict):
        raise ProviderError("not an object")
    return out


class OpenAICompatProvider:
    """Chat Completions over HTTP (Groq, and any OpenAI-compatible endpoint)."""

    def __init__(
        self,
        *,
        base_url: str,
        api_key: str,
        models: dict[str, str],
        timeout: float = 30.0,
        name: str = "openai_compat",
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.models = models
        self.name = name
        self._key = api_key
        self._timeout = timeout
        self._transport = transport

    def model_for(self, role: Role) -> str:
        return self.models[role]

    async def complete_json(
        self, role: Role, system: str, user: str, context: dict[str, Any] | None = None
    ) -> dict[str, Any]:
        body = {
            "model": self.models[role],
            "temperature": 0,
            "response_format": {"type": "json_object"},
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
        }
        async with httpx.AsyncClient(timeout=self._timeout, transport=self._transport) as client:
            try:
                resp = await client.post(
                    f"{self.base_url}/chat/completions",
                    json=body,
                    headers={"Authorization": f"Bearer {self._key}"},
                )
            except httpx.HTTPError as exc:
                raise ProviderError("transport") from exc
        if resp.status_code == 429:
            raise ProviderBusyError("429")
        if resp.status_code >= 400:
            raise ProviderError(f"http {resp.status_code}")
        try:
            content = resp.json()["choices"][0]["message"]["content"] or ""
        except (KeyError, IndexError, ValueError) as exc:
            raise ProviderError("shape") from exc
        return _parse_json(content)


# ----------------------------------------------------------------------- fake

_DIACRITICS = re.compile("[ً-ْـ]")


def light(text: str) -> str:
    """Remove diacritics/tatweel and punctuation, collapse spaces (keeps letters as typed)."""
    t = _DIACRITICS.sub("", text)
    t = re.sub(r"[؟?!.,،:«»\"]", " ", t)
    return re.sub(r"\s+", " ", t).strip()


def normalize(text: str) -> str:
    """light() plus 1:1 letter unification, so spans line up with light()."""
    t = light(text)
    for a, b in (("أ", "ا"), ("إ", "ا"), ("آ", "ا"), ("ة", "ه"), ("ى", "ي"), ("ؤ", "و")):
        t = t.replace(a, b)
    return t


def _core(text: str) -> str:
    t = normalize(text)
    return t[2:] if t.startswith("ال") and len(t) > 4 else t


def guess_type(label: str) -> str:
    t = normalize(label)
    rules = (
        ("لوحه", "plate_sa"), ("جوال", "phone"), ("بريد", "email"), ("تاريخ", "date"),
        ("موعد", "datetime"), ("مبلغ", "money"), ("سعر", "money"), ("عدد", "number"),
        ("كميه", "number"), ("ملاحظ", "long_text"), ("صوره", "image"), ("تقييم", "rating"),
        ("لون", "color"), ("موقع", "location"), ("توقيع", "signature"),
    )  # fmt: skip
    for needle, kind in rules:
        if needle in t:
            return kind
    return "short_text"


ADD_VERBS = r"(?:اضف|ضيف|زيد|حط|اضيف)"
HIDE_VERBS = r"(?:اخف|اخفي|خبي|خب)"
DEL_VERBS = r"(?:احذف|امسح|شيل)"
FIELD_WORD = r"(?:خانه|حقل)"
FORBIDDEN_ROLES = re.compile(
    r"صلاحيات|صلاحيتي|صلاحيه \S|اشتراك المحل|الباقه|مدير المنصه|(^| )دور |role|admin|subscription"
)


class FakeProvider:
    """Deterministic rule-based provider for CI (PRD 10.5). Understands a fixed set of Arabic
    phrasings (fusha and Saudi dialect); anything else is out of scope."""

    name = "fake"

    def model_for(self, role: Role) -> str:
        return f"fake-{role}"

    async def complete_json(
        self, role: Role, system: str, user: str, context: dict[str, Any] | None = None
    ) -> dict[str, Any]:
        text = user.split("<request>")[-1].split("</request>")[0]
        if role == "intent":
            return {"intent": self._intent(normalize(text))}
        return {"ops": self._ops(normalize(text), (context or {})["config"], light(text))}

    @staticmethod
    def _intent(t: str) -> str:
        low = t.lower()
        if FORBIDDEN_ROLES.search(low):
            return "forbidden_roles"
        if "فاتوره رقم" in t or "الفواتير الصادره" in t:
            return "forbidden_invoices"
        if t.startswith("كيف"):
            return "help"
        if re.search(r"^(كم|وش اكثر|ايش اكثر|اي منتجات|ليش)", t):
            return "reports"
        if re.search(r"(منتج .* ب|ارفع سعر|نزل سعر|خصم|ولاء)", t):
            return "catalog"
        verbs = (ADD_VERBS, HIDE_VERBS, DEL_VERBS, r"(?:خل|خلي|اجعل)", r"(?:فعل|شغل|اوقف|عطل)",
                 r"(?:غير|بدل) اسم", r"رتب")  # fmt: skip
        if any(re.match(v, t) for v in verbs):
            return "config_edit"
        return "out_of_scope"

    def _ops(self, t: str, cfg: dict[str, Any], raw: str) -> list[dict[str, Any]]:
        m = re.match(rf"{ADD_VERBS} {FIELD_WORD} (.+?) (?:في|ل|الي|علي) (?:شاشه )?(.+)$", t)
        if m:
            label, target = raw[m.start(1) : m.end(1)], m.group(2)
            ent = _find_entity(cfg, target)
            return [{"op": "add_field", "entity": ent, "label": label, "type": guess_type(label)}]
        m = re.match(rf"{DEL_VERBS} شاشه (.+)$", t)
        if m:
            return [{"op": "remove_view", "view": _find_view(cfg, m.group(1))}]
        m = re.match(rf"({HIDE_VERBS}|{DEL_VERBS}) (?:{FIELD_WORD} )?(.+?)(?: من (.+))?$", t)
        if m:
            ent, fld = _find_field(cfg, m.group(2), m.group(3))
            op = "hide_field" if re.match(HIDE_VERBS, m.group(1)) else "remove_field"
            return [{"op": op, "entity": ent, "field": fld}]
        m = re.match(rf"(?:خل|خلي|اجعل) (?:{FIELD_WORD} )?(.+?) (اجباري|الزامي|اختياري)", t)
        if m:
            ent, fld = _find_field(cfg, m.group(1), None)
            req = m.group(2) != "اختياري"
            return [{"op": "update_field", "entity": ent, "field": fld, "required": req}]
        m = re.match(r"(فعل|شغل|اوقف|عطل) (?:وحده |نظام )?(.+)$", t)
        if m:
            on = m.group(1) in ("فعل", "شغل")
            return [{"op": "toggle_module", "module": _find_module(m.group(2)), "enabled": on}]
        m = re.match(r"(?:غير|بدل) اسم (?:شاشه )?(.+?) (?:الي|ل) (.+)$", t)
        if m:
            new = raw[m.start(2) : m.end(2)]
            return [{"op": "update_view", "view": _find_view(cfg, m.group(1)), "label": new}]
        m = re.match(r"رتب القائمه (.+?) (?:اول|في البدايه)", t)
        if m:
            return [
                {"op": "reorder", "target": "navigation", "keys": [_find_view(cfg, m.group(1))]}
            ]
        return []


def _match(label: str, query: str) -> bool:
    a, b = _core(label), _core(query)
    return bool(a) and bool(b) and (a == b or a in b or b in a)


def _exact(label: str, query: str) -> bool:
    return _core(label) == _core(query)


def _find_entity(cfg: dict[str, Any], query: str) -> str:
    for v in cfg["views"]:
        if not v.get("deleted_at") and _exact(v["label"], query):
            return str(v["entity"])
    for v in cfg["views"]:
        if not v.get("deleted_at") and _match(v["label"], query):
            return str(v["entity"])
    for e in cfg["entities"]:
        if _match(e["label"], query) or _match(e.get("label_plural") or "", query):
            return str(e["key"])
    return "unknown"


def _find_view(cfg: dict[str, Any], query: str) -> str:
    live = [v for v in cfg["views"] if not v.get("deleted_at")]
    for test in (_exact, _match):
        for v in live:
            if test(v["label"], query):
                return str(v["key"])
    return "unknown"


def _find_field(cfg: dict[str, Any], query: str, target: str | None) -> tuple[str, str]:
    entities = cfg["entities"]
    if target:
        key = _find_entity(cfg, target)
        entities = [e for e in entities if e["key"] == key] or entities
    for test in (_exact, _match):
        for e in entities:
            for f in e["fields"]:
                if not f.get("deleted_at") and test(f["label"], query):
                    return str(e["key"]), str(f["key"])
    return "unknown", "unknown"


def _find_module(query: str) -> str:
    for key, label in MODULE_LABELS.items():
        if _match(label, query):
            return key
    return "unknown"
