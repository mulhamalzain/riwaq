"""Assistant operations (PRD 10.2): the model may only emit operations from this allowlist.
Each operation is a strict Pydantic model (unknown names or keys are rejected). Config
operations are applied to a copy of the draft by pure functions; the result then goes through
the normal schema + semantic validation and check_change() like any designer edit.

The guard (PRD 10.3) refuses, with the fixed texts of PRD 10.4, anything touching locked
fields or official invoices. Roles, permissions, subscription, ZATCA settings and sales data
are unreachable by construction: no operation names them."""

from __future__ import annotations

import copy
import secrets
from datetime import UTC, datetime
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, ValidationError

from app.core.messages import AI_PREVIEW, AI_REFUSALS, FIELD_TYPE_LABELS, MODULE_LABELS

MAX_OPS = 20
Key = Annotated[str, Field(pattern=r"^[a-z][a-z0-9_]{0,39}$")]
Label = Annotated[str, Field(min_length=1, max_length=60)]
FieldType = Literal[
    "short_text", "long_text", "number", "money", "percent", "date", "time", "datetime",
    "select", "multiselect", "boolean", "image", "file", "phone", "email", "location",
    "relation", "signature", "rating", "color", "plate_sa", "measurements",
]  # fmt: skip
ModuleKey = Literal[
    "pos", "catalog", "inventory", "recipes", "kds", "tables", "reservations", "appointments",
    "work_orders", "queue", "loyalty", "gift_cards", "storefront", "delivery", "weighing",
    "expiry", "serials", "rentals", "memberships", "quotations", "credit_ledger", "purchasing",
    "production",
]  # fmt: skip
OPEN_ENTITIES = {"invoice"}  # official documents: the assistant never edits their fields


class OpsInvalidError(Exception):
    """The model's output is not a valid list of allowlisted operations."""


class AssistantRefusalError(Exception):
    """A guarded request; `message` is one of the fixed PRD 10.4 texts."""

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


class _Op(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class NewField(_Op):
    label: Label
    type: FieldType
    required: bool = False
    options: Annotated[list[Label], Field(max_length=100)] | None = None
    help: Annotated[str, Field(max_length=200)] | None = None


class AddField(NewField):
    op: Literal["add_field"]
    entity: Key


class UpdateField(_Op):
    op: Literal["update_field"]
    entity: Key
    field: Key
    label: Label | None = None
    required: bool | None = None
    hidden: bool | None = None
    help: Annotated[str, Field(max_length=200)] | None = None
    options: Annotated[list[Label], Field(max_length=100)] | None = None


class HideField(_Op):
    op: Literal["hide_field"]
    entity: Key
    field: Key


class RemoveField(_Op):
    op: Literal["remove_field"]
    entity: Key
    field: Key


class Reorder(_Op):
    op: Literal["reorder"]
    target: Literal["navigation", "fields"]
    view: Key | None = None  # required for target=fields
    keys: Annotated[list[Key], Field(min_length=1, max_length=200)]


class AddView(_Op):
    op: Literal["add_view"]
    label: Label
    type: Literal["list", "cards", "form", "kanban", "calendar"]
    entity: Key
    columns: Annotated[list[Key], Field(max_length=30)] | None = None
    stage_field: Key | None = None
    date_field: Key | None = None
    in_nav: bool = True


class UpdateView(_Op):
    op: Literal["update_view"]
    view: Key
    label: Label | None = None
    columns: Annotated[list[Key], Field(max_length=30)] | None = None


class RemoveView(_Op):
    op: Literal["remove_view"]
    view: Key


class AddEntity(_Op):
    op: Literal["add_entity"]
    label: Label
    label_plural: Label | None = None
    fields: Annotated[list[NewField], Field(min_length=1, max_length=50)]


class ToggleModule(_Op):
    op: Literal["toggle_module"]
    module: ModuleKey
    enabled: bool


class UpdateLabel(_Op):
    op: Literal["update_label"]
    key: Key
    label: Label


class UpdateNav(_Op):
    op: Literal["update_nav"]
    view: Key
    hidden: bool


# Catalog operations (PRD 10.1 «إدارة الكتالوج»): parsed here, executed by the catalog path.
class CreateProduct(_Op):
    op: Literal["create_product"]
    name: Label
    price: Annotated[int, Field(ge=0, le=100_000_000)]  # halalas
    category: Label | None = None


class UpdatePrice(_Op):
    op: Literal["update_price"]
    product: Label
    price: Annotated[int, Field(ge=0, le=100_000_000)] | None = None
    price_delta: Annotated[int, Field(ge=-100_000_000, le=100_000_000)] | None = None


class CreatePromotion(_Op):
    op: Literal["create_promotion"]
    label: Label
    percent: Annotated[int, Field(ge=1, le=100)] | None = None
    amount: Annotated[int, Field(ge=1, le=100_000_000)] | None = None
    category: Label | None = None
    product: Label | None = None
    starts: Annotated[str, Field(pattern=r"^\d{2}:\d{2}$")] | None = None
    ends: Annotated[str, Field(pattern=r"^\d{2}:\d{2}$")] | None = None
    # M12.a: how many days from today (Riyadh) it runs; «اليوم» = 1. None = no last day.
    days: Annotated[int, Field(ge=1, le=365)] | None = None


class UpdateLoyaltyRule(_Op):
    op: Literal["update_loyalty_rule"]
    stamps_required: Annotated[int, Field(ge=2, le=50)] | None = None
    points_per_riyal: Annotated[int, Field(ge=0, le=100)] | None = None
    reward: Literal["free_item", "discount"] | None = None
    # M12.b: the product (or category) a stamp card counts.
    product: Label | None = None


ConfigOp = (
    AddField | UpdateField | HideField | RemoveField | Reorder | AddView | UpdateView
    | RemoveView | AddEntity | ToggleModule | UpdateLabel | UpdateNav
)  # fmt: skip
CatalogOp = CreateProduct | UpdatePrice | CreatePromotion | UpdateLoyaltyRule
Op = Annotated[ConfigOp | CatalogOp, Field(discriminator="op")]
CATALOG_OPS = (CreateProduct, UpdatePrice, CreatePromotion, UpdateLoyaltyRule)
LATER_OPS: tuple[type, ...] = ()  # nothing waits now: promotions (M12.a) and loyalty (M12.b) work
_OPS = TypeAdapter(Annotated[list[Op], Field(min_length=1, max_length=MAX_OPS)])


def parse_ops(raw: object) -> list[Any]:
    try:
        return list(_OPS.validate_python(raw))
    except ValidationError as exc:
        raise OpsInvalidError(str(exc.error_count())) from exc


# --------------------------------------------------------------------------- helpers


def _new_key(prefix: str, taken: set[str]) -> str:
    while True:
        key = f"{prefix}_{secrets.token_hex(3)}"
        if key not in taken:
            return key


def _now() -> str:
    return datetime.now(UTC).isoformat().replace("+00:00", "Z")


def _live(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [i for i in items if not i.get("deleted_at")]


def _entity(cfg: dict[str, Any], key: str) -> dict[str, Any]:
    for e in _live(cfg["entities"]):
        if e["key"] == key:
            return e
    raise OpsInvalidError(f"entity {key}")


def _field(entity: dict[str, Any], key: str) -> dict[str, Any]:
    for f in _live(entity["fields"]):
        if f["key"] == key:
            return f
    raise OpsInvalidError(f"field {key}")


def _view(cfg: dict[str, Any], key: str) -> dict[str, Any]:
    for v in _live(cfg["views"]):
        if v["key"] == key:
            return v
    raise OpsInvalidError(f"view {key}")


def _options(labels: list[str]) -> list[dict[str, str]]:
    return [{"value": f"o_{i + 1}", "label": label} for i, label in enumerate(labels)]


def _build_field(spec: NewField, taken: set[str]) -> dict[str, Any]:
    out: dict[str, Any] = {"key": _new_key("f", taken), "label": spec.label, "type": spec.type}
    if spec.required:
        out["required"] = True
    if spec.help:
        out["help"] = spec.help
    if spec.options is not None:
        out["options"] = _options(spec.options)
    return out


def _guard_field(entity: dict[str, Any], field: dict[str, Any] | None, removing: bool) -> None:
    if removing and field is not None and field.get("locked"):
        if field["key"] == "vat_number":
            raise AssistantRefusalError(AI_REFUSALS["locked_vat"])
        raise AssistantRefusalError(AI_REFUSALS["locked"].format(label=field["label"]))
    if entity["key"] in OPEN_ENTITIES:
        raise AssistantRefusalError(AI_REFUSALS["invoices"])


# --------------------------------------------------------------------------- apply


def apply_ops(config: dict[str, Any], ops: list[Any]) -> dict[str, Any]:
    """Apply config operations to a deep copy of `config`. Raises OpsInvalidError for
    unknown targets and AssistantRefusalError for guarded requests."""
    cfg = copy.deepcopy(config)
    for op in ops:
        if isinstance(op, CATALOG_OPS):
            raise OpsInvalidError("catalog operation in config path")
        _apply(cfg, op)
    return cfg


def _apply(cfg: dict[str, Any], op: Any) -> None:  # noqa: C901 — one branch per operation
    if isinstance(op, AddField):
        entity = _entity(cfg, op.entity)
        _guard_field(entity, None, removing=False)
        new = _build_field(op, {f["key"] for f in entity["fields"]})
        entity["fields"].append(new)
        for view in _live(cfg["views"]):
            if view["entity"] == entity["key"] and view["type"] == "form" and view.get("sections"):
                view["sections"][-1]["fields"].append(new["key"])
    elif isinstance(op, UpdateField):
        entity = _entity(cfg, op.entity)
        field = _field(entity, op.field)
        if not (
            op.hidden is not None and op.model_fields_set <= {"op", "entity", "field", "hidden"}
        ):
            _guard_field(entity, field, removing=False)
        for attr in ("label", "required", "hidden", "help"):
            value = getattr(op, attr)
            if value is not None:
                field[attr] = value
        if op.options is not None:
            field["options"] = _options(op.options)
    elif isinstance(op, HideField):
        _field(_entity(cfg, op.entity), op.field)["hidden"] = True
    elif isinstance(op, RemoveField):
        entity = _entity(cfg, op.entity)
        field = _field(entity, op.field)
        _guard_field(entity, field, removing=True)
        field["deleted_at"] = _now()
        for view in _live(cfg["views"]):
            if view["entity"] == entity["key"]:
                if view.get("columns"):
                    view["columns"] = [c for c in view["columns"] if c != field["key"]]
                for section in view.get("sections") or []:
                    section["fields"] = [k for k in section["fields"] if k != field["key"]]
    elif isinstance(op, Reorder):
        _reorder(cfg, op)
    elif isinstance(op, AddView):
        _add_view(cfg, op)
    elif isinstance(op, UpdateView):
        view = _view(cfg, op.view)
        if op.label is not None:
            view["label"] = op.label
        if op.columns is not None:
            view["columns"] = op.columns
    elif isinstance(op, RemoveView):
        _view(cfg, op.view)["deleted_at"] = _now()
        cfg["navigation"] = [n for n in cfg["navigation"] if n["view"] != op.view]
    elif isinstance(op, AddEntity):
        taken = {e["key"] for e in cfg["entities"]}
        fields: list[dict[str, Any]] = []
        for spec in op.fields:
            fields.append(_build_field(spec, {f["key"] for f in fields}))
        entity = {
            "key": _new_key("e", taken),
            "label": op.label,
            "storage": "records",
            "title_field": fields[0]["key"],
            "fields": fields,
        }
        if op.label_plural:
            entity["label_plural"] = op.label_plural
        cfg["entities"].append(entity)
        title = op.label_plural or op.label
        _add_view(cfg, AddView(op="add_view", label=title, type="list", entity=entity["key"]))
        _add_view(
            cfg,
            AddView(op="add_view", label=op.label, type="form", entity=entity["key"], in_nav=False),
        )
    elif isinstance(op, ToggleModule):
        modules = [m for m in cfg["modules"] if m != op.module]
        cfg["modules"] = [*modules, op.module] if op.enabled else modules
    elif isinstance(op, UpdateLabel):
        _label_owner(cfg, op.key)
        cfg.setdefault("labels", {})[op.key] = op.label
    elif isinstance(op, UpdateNav):
        _view(cfg, op.view)
        item = next((n for n in cfg["navigation"] if n["view"] == op.view), None)
        if item is None:
            if not op.hidden:
                cfg["navigation"].append({"view": op.view, "icon": "list"})
        else:
            item["hidden"] = op.hidden


def _reorder(cfg: dict[str, Any], op: Reorder) -> None:
    if op.target == "navigation":
        current = cfg["navigation"]
        known = {n["view"] for n in current}
        if any(k not in known for k in op.keys):
            raise OpsInvalidError("navigation key")
        rank = {k: i for i, k in enumerate(op.keys)}
        cfg["navigation"] = sorted(current, key=lambda n: rank.get(n["view"], len(rank)))
        return
    if op.view is None:
        raise OpsInvalidError("reorder fields needs a view")
    view = _view(cfg, op.view)
    containers = [view["columns"]] if view.get("columns") else []
    containers += [s["fields"] for s in view.get("sections") or []]
    if any(all(k not in c for c in containers) for k in op.keys):
        raise OpsInvalidError("reorder key")
    rank = {k: i for i, k in enumerate(op.keys)}
    for container in containers:
        container.sort(key=lambda k: rank.get(k, len(rank)))


def _add_view(cfg: dict[str, Any], op: AddView) -> None:
    entity = _entity(cfg, op.entity)
    visible = [f["key"] for f in _live(entity["fields"]) if not f.get("hidden")]
    view: dict[str, Any] = {
        "key": _new_key("v", {v["key"] for v in cfg["views"]}),
        "label": op.label,
        "type": op.type,
        "entity": entity["key"],
    }
    if op.type == "form":
        view["sections"] = [{"key": "main", "label": op.label, "fields": visible}]
    else:
        view["columns"] = op.columns if op.columns is not None else visible[:5]
    if op.stage_field:
        view["stage_field"] = op.stage_field
    if op.date_field:
        view["date_field"] = op.date_field
    cfg["views"].append(view)
    if op.in_nav and op.type != "form":
        cfg["navigation"].append({"view": view["key"], "icon": "list"})


def _label_owner(cfg: dict[str, Any], key: str) -> str:
    """Current display label for an entity or view key (labels are display-only renames)."""
    current: str | None = cfg.get("labels", {}).get(key)
    for item in _live(cfg["entities"]) + _live(cfg["views"]):
        if item["key"] == key:
            return current or str(item["label"])
    raise OpsInvalidError(f"label {key}")


# --------------------------------------------------------------------------- preview


def preview_lines(config: dict[str, Any], ops: list[Any]) -> list[str]:
    """Arabic lines for the preview card, from fixed templates (PRD 10.2 step 4). Labels are
    read from the config state *before* each operation, which is applied as we go."""
    cfg = copy.deepcopy(config)
    lines: list[str] = []
    for op in ops:
        lines.extend(_describe(cfg, op))
        _apply(cfg, op)
    return lines


def _describe(cfg: dict[str, Any], op: Any) -> list[str]:  # noqa: C901
    t = AI_PREVIEW
    if isinstance(op, AddField):
        entity = _entity(cfg, op.entity)
        return [t["add_field"].format(label=op.label, type=FIELD_TYPE_LABELS[op.type],
                                      entity=entity["label"])]  # fmt: skip
    if isinstance(op, UpdateField):
        entity = _entity(cfg, op.entity)
        field = _field(entity, op.field)
        out: list[str] = []
        if op.label is not None and op.label != field["label"]:
            out.append(t["rename_field"].format(old=field["label"], new=op.label))
        if op.required is not None:
            key = "require_field" if op.required else "optional_field"
            out.append(t[key].format(label=op.label or field["label"]))
        if op.hidden is not None:
            key = "hide_field" if op.hidden else "show_field"
            out.append(t[key].format(label=field["label"], entity=entity["label"]))
        if op.help is not None:
            out.append(t["help_field"].format(label=field["label"]))
        if op.options is not None:
            out.append(t["options_field"].format(label=field["label"]))
        return out
    if isinstance(op, HideField):
        entity = _entity(cfg, op.entity)
        return [t["hide_field"].format(label=_field(entity, op.field)["label"],
                                       entity=entity["label"])]  # fmt: skip
    if isinstance(op, RemoveField):
        entity = _entity(cfg, op.entity)
        return [t["remove_field"].format(label=_field(entity, op.field)["label"],
                                         entity=entity["label"])]  # fmt: skip
    if isinstance(op, Reorder):
        if op.target == "navigation":
            return [t["reorder_nav"]]
        return [t["reorder_fields"].format(view=_view(cfg, op.view or "")["label"])]
    if isinstance(op, AddView):
        return [t["add_view"].format(label=op.label)]
    if isinstance(op, UpdateView):
        view = _view(cfg, op.view)
        out = []
        if op.label is not None:
            out.append(t["rename_view"].format(old=view["label"], new=op.label))
        if op.columns is not None:
            out.append(t["columns_view"].format(view=op.label or view["label"]))
        return out
    if isinstance(op, RemoveView):
        return [t["remove_view"].format(label=_view(cfg, op.view)["label"])]
    if isinstance(op, AddEntity):
        return [t["add_entity"].format(label=op.label_plural or op.label)]
    if isinstance(op, ToggleModule):
        key = "enable_module" if op.enabled else "disable_module"
        return [t[key].format(module=MODULE_LABELS[op.module])]
    if isinstance(op, UpdateLabel):
        return [t["update_label"].format(old=_label_owner(cfg, op.key), new=op.label)]
    if isinstance(op, UpdateNav):
        key = "nav_hide" if op.hidden else "nav_show"
        return [t[key].format(view=_view(cfg, op.view)["label"])]
    raise OpsInvalidError("catalog operation in config path")
