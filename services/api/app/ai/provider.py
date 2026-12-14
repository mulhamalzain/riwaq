"""LLM provider layer (PRD 10.3): an abstract provider, a deterministic fake for tests and CI,
the free Gemini API (default since 2026-12-13, owner decision; it replaced the local Ollama
model) and an optional OpenAI-compatible adapter (Groq).
Keys come from the environment only; nothing here logs request or response bodies.

Two model roles: `intent` (small, cheap classifier) and `ops` (stronger, emits operations)."""

from __future__ import annotations

import asyncio
import json
import os
import re
import time
from collections import deque
from typing import Any, Literal, Protocol

import httpx
from pydantic_settings import BaseSettings, SettingsConfigDict

from app.core.messages import MODULE_LABELS

Role = Literal["intent", "ops", "summary"]  # summary: M12.6 «ملخص الصباح»
PROMPT_VERSION = "ai-2026-12-15.1"
GROQ_BASE_URL = "https://api.groq.com/openai/v1"
# Interactions API, https://aistudio.google.com/docs/text-generation (read 2026-12-13).
GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/interactions"
GEMINI_API_REVISION = "2026-05-20"


class ProviderError(Exception):
    """The provider failed or returned unusable output."""


class ProviderBusyError(ProviderError):
    """HTTP 429 or a timeout: the provider exists but cannot answer now."""


class ProviderUnavailableError(ProviderError):
    """The provider cannot be reached at all (no network, or the key is refused)."""


class ProviderSettings(BaseSettings):
    model_config = SettingsConfigDict(extra="ignore")

    ai_provider: Literal["gemini", "groq", "fake", "none"] = "gemini"
    gemini_api_key: str = ""
    # Free Flash model, https://aistudio.google.com/docs/models/gemini-3.5-flash-lite. The newer
    # gemini-3.8-flash answered «limit: 20 requests per day on Free Tier» (measured 2026-12-13).
    gemini_model: str = "gemini-3.5-flash-lite"
    # minimal | low | medium | high (docs/thinking); minimal answered in 2.6-3.3 s.
    gemini_thinking_level: str = "minimal"
    # Our own cap on calls per minute (the free tier's limits are per Google project).
    gemini_rpm: int = 10
    groq_api_key: str = ""
    groq_intent_model: str = "llama-3.1-8b-instant"
    groq_ops_model: str = "meta-llama/llama-4-scout-17b-16e-instruct"
    # AI_TIMEOUT_SECONDS: one timeout for every provider (owner: 60 s; dev Compose sets 120)
    ai_timeout_seconds: float = 60.0


class LLMProvider(Protocol):
    name: str

    def model_for(self, role: Role) -> str: ...

    async def complete_json(
        self, role: Role, system: str, user: str, context: dict[str, Any] | None = None
    ) -> dict[str, Any]: ...


def get_provider(settings: ProviderSettings | None = None) -> LLMProvider | None:
    """Gemini (default, needs GEMINI_API_KEY). Groq only when AI_PROVIDER=groq and its key is set.
    None means the assistant shows «المساعد غير مفعّل حاليًا.»."""
    s = settings or ProviderSettings()
    if s.ai_provider == "gemini":
        if not s.gemini_api_key:
            return None
        return GeminiProvider(
            api_key=s.gemini_api_key,
            model=s.gemini_model,
            thinking_level=s.gemini_thinking_level,
            rpm=s.gemini_rpm,
            timeout=s.ai_timeout_seconds,
        )
    if s.ai_provider == "fake":  # e2e stack only; never in production
        return None if os.environ.get("ENV") == "prod" else FakeProvider()
    if s.ai_provider == "groq" and s.groq_api_key:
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
        return self.models.get(role, self.models["ops"])

    async def complete_json(
        self, role: Role, system: str, user: str, context: dict[str, Any] | None = None
    ) -> dict[str, Any]:
        body = {
            "model": self.model_for(role),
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
            except httpx.TimeoutException as exc:
                raise ProviderBusyError("timeout") from exc
            except httpx.HTTPError as exc:
                raise ProviderUnavailableError("transport") from exc
        if resp.status_code == 429:
            raise ProviderBusyError("429")
        if resp.status_code >= 400:
            raise ProviderError(f"http {resp.status_code}")
        try:
            content = resp.json()["choices"][0]["message"]["content"] or ""
        except (KeyError, IndexError, ValueError) as exc:
            raise ProviderError("shape") from exc
        return _parse_json(content)


class GeminiProvider:
    """The free Gemini API (Interactions API). The key goes only in the `x-goog-api-key`
    header and never into an address, a log line or an error. A 429 is «busy» at once: no
    automatic retry spends more of the free quota. Calls beyond `rpm` in the last minute are
    refused here, before they reach Google (one API process, so an in-memory window)."""

    name = "gemini"

    def __init__(
        self,
        *,
        api_key: str,
        model: str,
        thinking_level: str = "minimal",
        rpm: int = 10,
        timeout: float = 60.0,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self.model = model
        self.thinking_level = thinking_level
        self.rpm = rpm
        self.timeout = timeout
        self.__key = api_key
        self._transport = transport
        self._sent: deque[float] = deque()
        self._lock = asyncio.Lock()

    def __repr__(self) -> str:
        return f"GeminiProvider(model={self.model!r}, rpm={self.rpm})"

    def model_for(self, role: Role) -> str:
        return self.model

    async def _take_slot(self) -> None:
        async with self._lock:
            now = time.monotonic()
            while self._sent and now - self._sent[0] >= 60:
                self._sent.popleft()
            if len(self._sent) >= self.rpm:
                raise ProviderBusyError("rpm")
            self._sent.append(now)

    async def complete_json(
        self, role: Role, system: str, user: str, context: dict[str, Any] | None = None
    ) -> dict[str, Any]:
        await self._take_slot()
        # JSON, but no schema: with the assistant's schema (ops items are property-less objects)
        # Gemini's constrained decoding returned «ops: []» every time; without it the same
        # request gave the right operation (measured 2026-12-13). The server validates anyway.
        response_format = {"type": "text", "mime_type": "application/json"}
        body = {
            "model": self.model,
            "system_instruction": system,
            "input": user,
            "response_format": response_format,
            "generation_config": {"thinking_level": self.thinking_level},
        }
        headers = {"x-goog-api-key": self.__key, "Api-Revision": GEMINI_API_REVISION}
        async with httpx.AsyncClient(timeout=self.timeout, transport=self._transport) as client:
            try:
                resp = await client.post(GEMINI_URL, json=body, headers=headers)
            except httpx.TimeoutException as exc:
                raise ProviderBusyError("timeout") from exc
            except httpx.HTTPError:
                raise ProviderUnavailableError("transport") from None
        if resp.status_code == 429:
            raise ProviderBusyError("429")
        if resp.status_code in (401, 403):
            raise ProviderUnavailableError(f"http {resp.status_code}")
        if resp.status_code >= 400:
            raise ProviderError(f"http {resp.status_code}")
        try:
            data = resp.json()
        except ValueError as exc:
            raise ProviderError("shape") from exc
        return _parse_json(_gemini_text(data))


def _gemini_text(data: dict[str, Any]) -> str:
    """The answer text: `output_text` when present, else the last text block of the last
    model_output step (https://aistudio.google.com/docs/text-generation)."""
    if isinstance(data.get("output_text"), str):
        return str(data["output_text"])
    for step in reversed(data.get("steps") or []):
        if step.get("type") != "model_output":
            continue
        texts = [c.get("text", "") for c in step.get("content") or [] if c.get("type") == "text"]
        if texts:
            return str(texts[-1])
    raise ProviderError("shape")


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
        if role == "summary":  # M12.6: the topics in the order given (deterministic)
            return {"order": list((context or {}).get("available", []))}
        text = user.split("<request>")[-1].split("</request>")[0]
        intent = self._intent(normalize(text))
        if intent == "help":
            return {"intent": intent, "topic": _help_topic(normalize(text)), "ops": []}
        if intent == "reports":
            return {"intent": intent, "report": _report(normalize(text)), "ops": []}
        if intent == "catalog":
            return {"intent": intent, "ops": _catalog(normalize(text), light(text))}
        if intent != "config_edit" or not context:
            return {"intent": intent, "ops": []}
        return {"intent": intent, "ops": self._ops(normalize(text), context["config"], light(text))}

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
        if re.search(r"(?:منتج|خدمه) .* ب ?\d", t) or re.search(
            r"(ارفع سعر|نزل سعر|خصم|ولاء|اشتراك .* ب|طريقه الدفع)", t
        ):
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


def _report(t: str) -> dict[str, Any]:
    period = "yesterday" if "امس" in t else "this_week" if "الاسبوع" in t else (
        "this_month" if "الشهر" in t else "today")  # fmt: skip
    if "قربت تخلص" in t or "نفاد" in t or "المخزون" in t:
        return {"tool": "low_stock"}
    if "اكثر" in t:
        return {"tool": "top_products", "period": period}
    if "مقارن" in t:
        return {"tool": "compare_periods", "period": "yesterday", "compare_to": "last_week"}
    return {"tool": "sales_summary", "period": period}


def _help_topic(t: str) -> str:
    pairs = (
        ("شعار", "branding"), ("طابع", "printer"), ("الصندوق", "shift"), ("استرجاع", "refund"),
        ("اشعار دائن", "credit_note"), ("موظف", "staff"), ("فرع", "branches"),
        ("الايصال", "receipt"),
    )  # fmt: skip
    for needle, topic in pairs:
        if needle in t:
            return topic
    return "other"


def _loyalty(t: str, raw: str = "") -> list[dict[str, Any]]:
    if "ولاء" not in t:
        return []
    points = re.search(r"(\d+) نقط\S* لكل ريال", t)
    if points:
        return [{"op": "update_loyalty_rule", "points_per_riyal": int(points.group(1))}]
    m = re.search(r"كل (\d+) (?:من )?(\S+)", t)
    if m:
        product = (raw or t)[m.start(2) : m.end(2)]
        return [{"op": "update_loyalty_rule", "stamps_required": int(m.group(1)),
                 "reward": "free_item", "product": product}]  # fmt: skip
    return []


_RIYAL_WORDS = {"ريالين": 200, "ريال": 100, "نص ريال": 50}


def _amount(t: str) -> int | None:
    """Riyal amount in a fake-understood phrase -> halalas."""
    m = re.search(r"(\d+(?:\.\d+)?) ?(?:ريال|ر س)", t)
    if m:
        return round(float(m.group(1)) * 100)
    for word, value in _RIYAL_WORDS.items():
        if re.search(rf"(^| ){word}( |$)", t):
            return value
    return None


def _promotion(t: str, raw: str) -> list[dict[str, Any]]:
    """«خصم 20% على لاتيه من 15:00 إلى 17:00», «خصم 3 ريال على الحلا», «… على كل المنتجات»."""
    if "خصم" not in t:
        return []
    m = re.search(r"(\d+) ?(?:٪|%|بالميه|بالمئه)", t)
    op: dict[str, Any] = {"op": "create_promotion"}
    if m:
        op["percent"] = int(m.group(1))
    else:
        op["amount"] = _amount(t) or 100
    name = ""
    hhmm = r"(\d{1,2})(?:[: ](\d{2}))?"  # light() turns «:» into a space
    target = re.search(
        rf" علي (.+?)( اليوم)?(?: من {hhmm} (?:الي|حتي) {hhmm}( العصر| المساء| مساء)?)?$", t
    )
    if target:
        name = (raw or t)[target.start(1) : target.end(1)]
        if not re.match(r"كل (المنتجات|شي)", target.group(1)):
            op["product"] = name
        g = target.groups()
        if g[1]:
            op["days"] = 1
        if g[2]:
            later = 12 if g[6] else 0  # «العصر» / «المساء»: afternoon and evening hours
            start, end = int(g[2]), int(g[4])
            start += later if start < 12 else 0
            end += later if end < 12 else 0
            op["starts"], op["ends"] = f"{start:02d}:{g[3] or '00'}", f"{end:02d}:{g[5] or '00'}"
    op["label"] = f"خصم {name}".strip()
    return [op]


def _catalog(t: str, raw: str) -> list[dict[str, Any]]:
    loyalty = _loyalty(t, raw)
    if loyalty:
        return loyalty
    promotion = _promotion(t, raw)
    if promotion:
        return promotion
    m = re.match(r"(?:اضف|ضيف) (?:منتج|خدمه) (.+?) ب ?(\d+(?:\.\d+)?) ?ريال(?: في قسم (.+))?$", t)
    if m:
        op = {"op": "create_product", "name": raw[m.start(1) : m.end(1)],
              "price": round(float(m.group(2)) * 100)}  # fmt: skip
        if m.group(3):
            op["category"] = raw[m.start(3) : m.end(3)]
        return [op]
    m = re.match(r"(ارفع|نزل) سعر (.+?) (الي (\d+(?:\.\d+)?) ?ريال|.+)$", t)
    if m:
        product = raw[m.start(2) : m.end(2)]
        if m.group(4):
            return [{"op": "update_price", "product": product,
                     "price": round(float(m.group(4)) * 100)}]  # fmt: skip
        delta = _amount(m.group(3)) or 0
        sign = 1 if m.group(1) == "ارفع" else -1
        return [{"op": "update_price", "product": product, "price_delta": sign * delta}]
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
