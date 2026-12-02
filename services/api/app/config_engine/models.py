# GENERATED from packages/config-schema/tenant-config.schema.json by scripts/gen_config_types.py. Do not edit.
# ruff: noqa
# mypy: ignore-errors

from __future__ import annotations

from typing import Annotated, Any, Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, StringConstraints
from typing_extensions import TypeAliasType


class Pos(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    card_size: Literal['small', 'medium', 'large'] | None = None
    category_order: Annotated[
        list[Annotated[str, StringConstraints(min_length=1, max_length=64)]] | None,
        Field(max_length=200),
    ] = None
    payment_methods: Annotated[
        list[Literal['cash', 'card', 'transfer', 'credit']] | None, Field(min_length=1)
    ] = None


class Receipt(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    show_branch: bool | None = None
    show_cr_number: bool | None = None
    show_payments: bool | None = None
    footer: Annotated[str | None, Field(max_length=120)] = None
    review_url: Annotated[
        str | None, Field(max_length=200, pattern='^https://[^ <>"]+$')
    ] = None


class Storefront(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    brand_color: Annotated[str | None, Field(pattern='^#[0-9A-Fa-f]{6}$')] = None
    section_order: Annotated[
        list[Annotated[str, StringConstraints(min_length=1, max_length=64)]] | None,
        Field(max_length=200),
    ] = None


class Home(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    metrics: Annotated[
        list[Literal['sales_today', 'compare_yesterday', 'top_products', 'low_stock']]
        | None,
        Field(max_length=4),
    ] = None


LabelsAdditionalProperty = TypeAliasType(
    "LabelsAdditionalProperty", Annotated[str, Field(max_length=60, min_length=1)]
)


class Option(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    value: Annotated[str, Field(pattern='^[a-z][a-z0-9_]{0,39}$')]
    label: Annotated[str, Field(max_length=60, min_length=1)]


class FieldModel(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    key: Annotated[str, Field(pattern='^[a-z][a-z0-9_]{0,39}$')]
    label: Annotated[str, Field(max_length=60, min_length=1)]
    type: Literal[
        'short_text',
        'long_text',
        'number',
        'money',
        'percent',
        'date',
        'time',
        'datetime',
        'select',
        'multiselect',
        'boolean',
        'image',
        'file',
        'phone',
        'email',
        'location',
        'relation',
        'signature',
        'rating',
        'color',
        'plate_sa',
        'measurements',
    ]
    help: Annotated[str | None, Field(max_length=200)] = None
    required: bool | None = False
    locked: Annotated[
        bool | None,
        Field(
            description='Regulatory/core field: may be renamed (display only) or hidden where safe, never removed (PRD 9.2).'
        ),
    ] = False
    hidden: bool | None = False
    searchable: bool | None = False
    default: Any | None = None
    min: float | None = None
    max: float | None = None
    max_length: Annotated[int | None, Field(ge=1, le=5000)] = None
    options: Annotated[list[Option] | None, Field(max_length=100)] = None
    relation_entity: Annotated[str | None, Field(pattern='^[a-z][a-z0-9_]{0,39}$')] = (
        None
    )
    measurement_parts: Annotated[
        list[Option] | None,
        Field(
            description='Named numeric parts for the measurements type (tailor: length, shoulder...).',
            max_length=30,
        ),
    ] = None
    show_in: (
        list[Literal['pos', 'list', 'detail', 'receipt', 'storefront', 'reports']]
        | None
    ) = None
    view_roles: (
        list[Annotated[str, StringConstraints(pattern=r'^[a-z][a-z0-9_]{0,39}$')]]
        | None
    ) = None
    edit_roles: (
        list[Annotated[str, StringConstraints(pattern=r'^[a-z][a-z0-9_]{0,39}$')]]
        | None
    ) = None
    deleted_at: Annotated[
        AwareDatetime | None,
        Field(description='Soft delete: kept 30 days in the recycle bin (PRD 9.4).'),
    ] = None


class Payment(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    total_field: Annotated[str, Field(pattern='^[a-z][a-z0-9_]{0,39}$')]
    deposit_field: Annotated[str, Field(pattern='^[a-z][a-z0-9_]{0,39}$')]
    remaining_field: Annotated[str, Field(pattern='^[a-z][a-z0-9_]{0,39}$')]


class Expiry(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    date_field: Annotated[str, Field(pattern='^[a-z][a-z0-9_]{0,39}$')]
    days: Annotated[int | None, Field(ge=1, le=90)] = None


class Schedule(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    provider_field: Annotated[str, Field(pattern='^[a-z][a-z0-9_]{0,39}$')]
    start_field: Annotated[str, Field(pattern='^[a-z][a-z0-9_]{0,39}$')]
    duration_field: Annotated[str, Field(pattern='^[a-z][a-z0-9_]{0,39}$')]
    gap_minutes: Annotated[int | None, Field(ge=0, le=120)] = None


class Entity(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    key: Annotated[str, Field(pattern='^[a-z][a-z0-9_]{0,39}$')]
    label: Annotated[str, Field(max_length=60, min_length=1)]
    label_plural: Annotated[str | None, Field(max_length=60, min_length=1)] = None
    storage: Annotated[
        Literal['core', 'records'],
        Field(
            description='core = built-in table with attrs JSONB for custom fields; records = fully custom entity.'
        ),
    ]
    title_field: Annotated[str | None, Field(pattern='^[a-z][a-z0-9_]{0,39}$')] = None
    payment: Annotated[
        Payment | None,
        Field(
            description='Deposit and remaining (M9.3): money fields; the server computes remaining = total - deposit and what each payment collects.'
        ),
    ] = None
    expiry: Annotated[
        Expiry | None,
        Field(
            description='Expiry alert (M9.5b): the home screen counts items whose date is past or within `days`.'
        ),
    ] = None
    schedule: Annotated[
        Schedule | None,
        Field(
            description="Appointments (M9.4, PRD 13.8): each item takes its provider's time from start for duration minutes plus the gap; the database refuses overlaps."
        ),
    ] = None
    fields: Annotated[list[FieldModel], Field(max_length=200)]
    deleted_at: AwareDatetime | None = None


class Section(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    key: Annotated[str, Field(pattern='^[a-z][a-z0-9_]{0,39}$')]
    label: Annotated[str, Field(max_length=60, min_length=1)]
    fields: Annotated[
        list[Annotated[str, StringConstraints(pattern=r'^[a-z][a-z0-9_]{0,39}$')]],
        Field(max_length=200),
    ]


class Metric(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    key: Annotated[str, Field(pattern='^[a-z][a-z0-9_]{0,39}$')]
    label: Annotated[str, Field(max_length=60, min_length=1)]
    aggregate: Literal['count', 'sum', 'avg']
    field: Annotated[str | None, Field(pattern='^[a-z][a-z0-9_]{0,39}$')] = None


class View(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    key: Annotated[str, Field(pattern='^[a-z][a-z0-9_]{0,39}$')]
    label: Annotated[str, Field(max_length=60, min_length=1)]
    type: Literal['list', 'form', 'kanban', 'calendar', 'cards', 'metrics']
    entity: Annotated[str, Field(pattern='^[a-z][a-z0-9_]{0,39}$')]
    columns: Annotated[
        list[Annotated[str, StringConstraints(pattern=r'^[a-z][a-z0-9_]{0,39}$')]]
        | None,
        Field(max_length=30),
    ] = None
    sections: Annotated[list[Section] | None, Field(max_length=20)] = None
    stage_field: Annotated[
        str | None,
        Field(
            description='kanban: a select field whose options are the stages.',
            pattern='^[a-z][a-z0-9_]{0,39}$',
        ),
    ] = None
    date_field: Annotated[
        str | None,
        Field(
            description='calendar: a date or datetime field.',
            pattern='^[a-z][a-z0-9_]{0,39}$',
        ),
    ] = None
    ready_stage: Annotated[
        str | None,
        Field(
            description='kanban: moving an item into this stage tells the customer once (ready_message).',
            pattern='^[a-z][a-z0-9_]{0,39}$',
        ),
    ] = None
    ready_message: Annotated[
        Literal['car', 'order'] | None,
        Field(
            description='kanban: which Arabic server template tells the customer the item is ready.'
        ),
    ] = None
    payable: Annotated[
        bool | None,
        Field(description='kanban: each item can be paid for at the cashier.'),
    ] = False
    call_screen: Annotated[
        bool | None,
        Field(description='kanban: a read-only screen for a TV in the waiting area.'),
    ] = False
    metrics: Annotated[list[Metric] | None, Field(max_length=12)] = None
    hidden: bool | None = False
    deleted_at: AwareDatetime | None = None


class NavItem(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    view: Annotated[str, Field(pattern='^[a-z][a-z0-9_]{0,39}$')]
    icon: Annotated[str, Field(pattern='^[a-z][a-z-]{0,39}$')]
    hidden: bool | None = False


class TenantConfig(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    schema_version: Literal[1]
    business_type: Annotated[str, Field(pattern='^[a-z][a-z0-9_]{0,59}$')]
    modules: Annotated[
        list[
            Literal[
                'pos',
                'catalog',
                'inventory',
                'recipes',
                'kds',
                'tables',
                'reservations',
                'appointments',
                'work_orders',
                'queue',
                'loyalty',
                'gift_cards',
                'storefront',
                'delivery',
                'weighing',
                'expiry',
                'serials',
                'rentals',
                'memberships',
                'quotations',
                'credit_ledger',
                'purchasing',
                'production',
            ]
        ],
        Field(max_length=40),
    ]
    entities: Annotated[list[Entity], Field(max_length=50)]
    views: Annotated[list[View], Field(max_length=40)]
    navigation: Annotated[list[NavItem], Field(max_length=40)]
    pos: Annotated[
        Pos | None,
        Field(
            description='Cashier layout chosen in the designer (PRD 9.4). Optional; missing keys use defaults.'
        ),
    ] = None
    receipt: Annotated[
        Receipt | None,
        Field(
            description='Receipt layout chosen in the designer (PRD 9.4). Legal fields (VAT number, invoice number, totals, e-invoice QR) are always printed and are not options here.'
        ),
    ] = None
    storefront: Annotated[
        Storefront | None,
        Field(
            description='Public menu look chosen in the designer (PRD 9.4); used by the public menu (M13). The brand colour is auto-corrected for contrast where it is shown.'
        ),
    ] = None
    home: Annotated[
        Home | None,
        Field(
            description='Home metrics chosen and ordered in the designer (PRD 9.4). Each metric is shown only to roles allowed to see it.'
        ),
    ] = None
    labels: Annotated[
        dict[str, LabelsAdditionalProperty] | None,
        Field(
            description='Display-only renames of built-in labels (never used on official invoices).',
            max_length=200,
        ),
    ] = None
