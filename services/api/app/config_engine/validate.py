"""Two-stage validation of tenant configs (PRD 9.1): schema (generated Pydantic models)
then semantic rules. check_change() guards edits against the published config (PRD 9.2)."""

from __future__ import annotations

import json
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from typing import Any

from pydantic import ValidationError

from app.config_engine.models import Entity, FieldModel, TenantConfig

MAX_BYTES = 1_000_000
NUMERIC = {"number", "money", "percent", "rating"}
DATES = {"date", "datetime"}

# Conversions that never lose or misread existing values (PRD 9.5).
SAFE_CONVERSIONS: set[tuple[str, str]] = {
    ("short_text", "long_text"),
    ("number", "money"),
    ("number", "percent"),
    ("select", "multiselect"),
    ("date", "datetime"),
    ("phone", "short_text"),
    ("email", "short_text"),
    ("plate_sa", "short_text"),
}

MESSAGES: dict[str, str] = {
    "SCHEMA": "صيغة الإعدادات غير صحيحة.",
    "DUPLICATE_ENTITY": "يوجد كيان بنفس الرمز: {key}.",
    "DUPLICATE_FIELD": "يوجد حقل بنفس الرمز في {entity}: {key}.",
    "DUPLICATE_VIEW": "توجد شاشة بنفس الرمز: {key}.",
    "DUPLICATE_PAYMENT": "طريقة الدفع مكررة في إعدادات الكاشير.",
    "DUPLICATE_METRIC": "المؤشر مكرر في الرئيسية.",
    "UNKNOWN_ENTITY": "الشاشة «{view}» مرتبطة بكيان غير موجود.",
    "UNKNOWN_FIELD": "الشاشة «{view}» تستخدم حقلًا غير موجود.",
    "UNKNOWN_VIEW": "القائمة تشير إلى شاشة غير موجودة.",
    "BAD_STAGE_FIELD": "لوحة المراحل «{view}» تحتاج حقل «اختيار من قائمة» للمراحل.",
    "BAD_DATE_FIELD": "التقويم «{view}» يحتاج حقل تاريخ.",
    "BAD_METRIC_FIELD": "المؤشر «{metric}» يحتاج حقلًا رقميًا.",
    "SELECT_WITHOUT_OPTIONS": "الحقل «{field}» يحتاج خيارات مختلفة غير مكررة.",
    "MEASUREMENTS_WITHOUT_PARTS": "الحقل «{field}» يحتاج أسماء المقاسات.",
    "BAD_RELATION": "الحقل «{field}» مربوط بكيان غير موجود.",
    "BAD_TITLE_FIELD": "حقل العنوان في «{entity}» غير موجود.",
    "BAD_PAYMENT_FIELD": "المبلغ والعربون والمتبقي في «{entity}» يجب أن تكون حقول مبالغ موجودة.",
    "BAD_SCHEDULE_FIELD": (
        "مقدّم الخدمة ووقت البدء والمدة في «{entity}» يجب أن تكون: اختيار من قائمة، "
        "وتاريخ ووقت، ورقم."
    ),
    "BAD_EXPIRY_FIELD": "«{entity}» يحتاج حقل تاريخ الانتهاء من نوع تاريخ.",
    "BAD_RANGE": "في الحقل «{field}» الحد الأدنى أكبر من الحد الأعلى.",
    "TOO_LARGE": "وصلت للحد الأعلى لحجم الإعدادات. احذف عنصرًا غير مستخدم أو تواصل معنا.",
    "LOCKED_FIELD": "هذا الحقل مطلوب نظاميًا ولا يمكن حذفه. تستطيع إخفاءه من هذه الشاشة فقط.",
    "UNSAFE_TYPE_CHANGE": ("لا يمكن تغيير نوع هذا الحقل لأن فيه بيانات. أنشئ حقلًا جديدًا بدلًا منه."),
    "STORAGE_CHANGE": "لا يمكن تغيير طريقة حفظ «{entity}».",
    "CORE_ENTITY": "«{entity}» جزء أساسي من النظام ولا يمكن حذفه أو إنشاؤه من المصمّم.",
}


@dataclass(frozen=True)
class Problem:
    code: str
    message: str
    path: str = ""


class ConfigInvalidError(Exception):
    def __init__(self, problems: list[Problem]) -> None:
        super().__init__(", ".join(p.code for p in problems))
        self.problems = problems


def _problem(code: str, path: str = "", **params: object) -> Problem:
    return Problem(code, MESSAGES[code].format(**params), path)


def live(items: Iterable[Any]) -> list[Any]:
    return [i for i in items if getattr(i, "deleted_at", None) is None]


def _duplicates(keys: list[str]) -> set[str]:
    seen: set[str] = set()
    return {k for k in keys if k in seen or seen.add(k)}  # type: ignore[func-returns-value]


def validate_config(raw: dict[str, Any]) -> TenantConfig:
    if len(json.dumps(raw, ensure_ascii=False).encode("utf-8")) > MAX_BYTES:
        raise ConfigInvalidError([_problem("TOO_LARGE")])
    try:
        cfg = TenantConfig.model_validate(raw)
    except ValidationError as exc:
        paths = [".".join(str(p) for p in e["loc"]) for e in exc.errors()[:5]]
        raise ConfigInvalidError([_problem("SCHEMA", path) for path in paths]) from exc
    problems = _semantic(cfg)
    if problems:
        raise ConfigInvalidError(problems)
    return cfg


def _semantic(cfg: TenantConfig) -> list[Problem]:
    out: list[Problem] = []
    entities = {e.key: e for e in live(cfg.entities)}
    for key in _duplicates([e.key for e in cfg.entities]):
        out.append(_problem("DUPLICATE_ENTITY", f"entities.{key}", key=key))

    for entity in entities.values():
        for key in _duplicates([f.key for f in entity.fields]):
            out.append(
                _problem("DUPLICATE_FIELD", f"entities.{entity.key}", entity=entity.label, key=key)
            )
        fields = {f.key: f for f in live(entity.fields)}
        if entity.title_field and entity.title_field not in fields:
            out.append(_problem("BAD_TITLE_FIELD", f"entities.{entity.key}", entity=entity.label))
        if entity.payment is not None:
            keys = (
                entity.payment.total_field,
                entity.payment.deposit_field,
                entity.payment.remaining_field,
            )
            wrong = any(k not in fields or fields[k].type != "money" for k in keys)
            if wrong or len(set(keys)) < 3:
                out.append(
                    _problem("BAD_PAYMENT_FIELD", f"entities.{entity.key}", entity=entity.label)
                )
        if entity.expiry is not None:
            when = fields.get(entity.expiry.date_field)
            if when is None or when.type not in DATES:
                out.append(
                    _problem("BAD_EXPIRY_FIELD", f"entities.{entity.key}", entity=entity.label)
                )
        if entity.schedule is not None:
            sched = entity.schedule
            kinds = (
                (sched.provider_field, "select"),
                (sched.start_field, "datetime"),
                (sched.duration_field, "number"),
            )
            if any(k not in fields or fields[k].type != t for k, t in kinds):
                out.append(
                    _problem("BAD_SCHEDULE_FIELD", f"entities.{entity.key}", entity=entity.label)
                )
        for f in fields.values():
            out.extend(_field_problems(entity, f, entities))

    for key in _duplicates([v.key for v in cfg.views]):
        out.append(_problem("DUPLICATE_VIEW", f"views.{key}", key=key))
    if cfg.pos is not None and cfg.pos.payment_methods is not None:
        methods = [str(getattr(m, "value", m)) for m in cfg.pos.payment_methods]
        if _duplicates(methods):
            out.append(_problem("DUPLICATE_PAYMENT", "pos.payment_methods"))
    if cfg.home is not None and cfg.home.metrics is not None:
        if _duplicates([str(getattr(m, "value", m)) for m in cfg.home.metrics]):
            out.append(_problem("DUPLICATE_METRIC", "home.metrics"))
    views = {v.key: v for v in live(cfg.views)}
    for view in views.values():
        target = entities.get(view.entity)
        if target is None:
            out.append(_problem("UNKNOWN_ENTITY", f"views.{view.key}", view=view.label))
            continue
        fields = {f.key: f for f in live(target.fields)}
        used = list(view.columns or [])
        for section in view.sections or []:
            used.extend(section.fields)
        if any(k not in fields for k in used):
            out.append(_problem("UNKNOWN_FIELD", f"views.{view.key}", view=view.label))
        if view.type == "kanban":
            stage = fields.get(view.stage_field or "")
            if stage is None or stage.type != "select" or not stage.options:
                out.append(_problem("BAD_STAGE_FIELD", f"views.{view.key}", view=view.label))
            elif view.ready_stage and view.ready_stage not in {o.value for o in stage.options}:
                out.append(_problem("BAD_STAGE_FIELD", f"views.{view.key}", view=view.label))
        if view.type == "calendar":
            date = fields.get(view.date_field or "")
            if date is None or date.type not in DATES:
                out.append(_problem("BAD_DATE_FIELD", f"views.{view.key}", view=view.label))
        for metric in view.metrics or []:
            if metric.aggregate == "count":
                continue
            mf = fields.get(metric.field or "")
            if mf is None or mf.type not in NUMERIC:
                out.append(_problem("BAD_METRIC_FIELD", f"views.{view.key}", metric=metric.label))

    for nav in cfg.navigation:
        if nav.view not in views:
            out.append(_problem("UNKNOWN_VIEW", "navigation"))
    return out


def _field_problems(entity: Entity, f: FieldModel, entities: dict[str, Entity]) -> list[Problem]:
    path = f"entities.{entity.key}.{f.key}"
    out: list[Problem] = []
    if f.type in ("select", "multiselect"):
        values = [o.value for o in f.options or []]
        if not values or len(set(values)) != len(values):
            out.append(_problem("SELECT_WITHOUT_OPTIONS", path, field=f.label))
    if f.type == "measurements" and not f.measurement_parts:
        out.append(_problem("MEASUREMENTS_WITHOUT_PARTS", path, field=f.label))
    if f.type == "relation" and (f.relation_entity not in entities):
        out.append(_problem("BAD_RELATION", path, field=f.label))
    if f.min is not None and f.max is not None and f.min > f.max:
        out.append(_problem("BAD_RANGE", path, field=f.label))
    return out


def check_change(
    old: TenantConfig, new: TenantConfig, has_data: Callable[[str, str], bool]
) -> None:
    """Edits allowed on top of a valid config: locked fields survive (renamable/hideable);
    type changes with existing data must be safe conversions."""
    out: list[Problem] = []
    new_entities = {e.key: e for e in new.entities}
    old_entities = {e.key: e for e in old.entities}
    for entity in new.entities:  # core entities are a fixed set backed by real tables
        before = old_entities.get(entity.key)
        if before is None and entity.storage == "core":
            out.append(_problem("CORE_ENTITY", f"entities.{entity.key}", entity=entity.label))
    for old_entity in live(old.entities):
        new_entity = new_entities.get(old_entity.key)
        path = f"entities.{old_entity.key}"
        if new_entity is not None and new_entity.storage != old_entity.storage:
            out.append(_problem("STORAGE_CHANGE", path, entity=old_entity.label))
        if old_entity.storage == "core" and (new_entity is None or new_entity.deleted_at):
            out.append(_problem("CORE_ENTITY", path, entity=old_entity.label))
        new_fields = {f.key: f for f in new_entity.fields} if new_entity else {}
        for old_field in live(old_entity.fields):
            nf = new_fields.get(old_field.key)
            path = f"entities.{old_entity.key}.{old_field.key}"
            if old_field.locked and (
                nf is None
                or nf.deleted_at is not None
                or not nf.locked
                or nf.type != old_field.type
                or (new_entity is not None and new_entity.deleted_at is not None)
            ):
                out.append(_problem("LOCKED_FIELD", path))
                continue
            if (
                nf is not None
                and nf.type != old_field.type
                and (old_field.type, nf.type) not in SAFE_CONVERSIONS
                and has_data(old_entity.key, old_field.key)
            ):
                out.append(_problem("UNSAFE_TYPE_CHANGE", path))
    if out:
        raise ConfigInvalidError(out)
