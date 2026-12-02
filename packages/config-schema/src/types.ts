/* GENERATED from packages/config-schema/tenant-config.schema.json by scripts/gen_config_types.py. Do not edit. */

export type ModuleKey =
  | 'pos'
  | 'catalog'
  | 'inventory'
  | 'recipes'
  | 'kds'
  | 'tables'
  | 'reservations'
  | 'appointments'
  | 'work_orders'
  | 'queue'
  | 'loyalty'
  | 'gift_cards'
  | 'storefront'
  | 'delivery'
  | 'weighing'
  | 'expiry'
  | 'serials'
  | 'rentals'
  | 'memberships'
  | 'quotations'
  | 'credit_ledger'
  | 'purchasing'
  | 'production';
export type Key = string;
export type Label = string;
export type FieldType =
  | 'short_text'
  | 'long_text'
  | 'number'
  | 'money'
  | 'percent'
  | 'date'
  | 'time'
  | 'datetime'
  | 'select'
  | 'multiselect'
  | 'boolean'
  | 'image'
  | 'file'
  | 'phone'
  | 'email'
  | 'location'
  | 'relation'
  | 'signature'
  | 'rating'
  | 'color'
  | 'plate_sa'
  | 'measurements';
export type Surface = 'pos' | 'list' | 'detail' | 'receipt' | 'storefront' | 'reports';

/**
 * Single source of truth for a tenant's modules, entities, fields, views and navigation (PRD 9.1). TypeScript and Pydantic types are generated from this file.
 */
export interface TenantConfig {
  schema_version: 1;
  business_type: string;
  /**
   * @maxItems 40
   */
  modules: ModuleKey[];
  /**
   * @maxItems 50
   */
  entities: Entity[];
  /**
   * @maxItems 40
   */
  views: View[];
  /**
   * @maxItems 40
   */
  navigation: NavItem[];
  /**
   * Cashier layout chosen in the designer (PRD 9.4). Optional; missing keys use defaults.
   */
  pos?: {
    card_size?: 'small' | 'medium' | 'large';
    /**
     * @maxItems 200
     */
    category_order?: string[];
    /**
     * @minItems 1
     */
    payment_methods?: [
      'cash' | 'card' | 'transfer' | 'credit',
      ...('cash' | 'card' | 'transfer' | 'credit')[]
    ];
  };
  /**
   * Receipt layout chosen in the designer (PRD 9.4). Legal fields (VAT number, invoice number, totals, e-invoice QR) are always printed and are not options here.
   */
  receipt?: {
    show_branch?: boolean;
    show_cr_number?: boolean;
    show_payments?: boolean;
    footer?: string;
    review_url?: string;
  };
  /**
   * Public menu look chosen in the designer (PRD 9.4); used by the public menu (M13). The brand colour is auto-corrected for contrast where it is shown.
   */
  storefront?: {
    brand_color?: string;
    /**
     * @maxItems 200
     */
    section_order?: string[];
  };
  /**
   * Home metrics chosen and ordered in the designer (PRD 9.4). Each metric is shown only to roles allowed to see it.
   */
  home?: {
    /**
     * @maxItems 4
     */
    metrics?:
      | []
      | ['sales_today' | 'compare_yesterday' | 'top_products' | 'low_stock']
      | [
          'sales_today' | 'compare_yesterday' | 'top_products' | 'low_stock',
          'sales_today' | 'compare_yesterday' | 'top_products' | 'low_stock'
        ]
      | [
          'sales_today' | 'compare_yesterday' | 'top_products' | 'low_stock',
          'sales_today' | 'compare_yesterday' | 'top_products' | 'low_stock',
          'sales_today' | 'compare_yesterday' | 'top_products' | 'low_stock'
        ]
      | [
          'sales_today' | 'compare_yesterday' | 'top_products' | 'low_stock',
          'sales_today' | 'compare_yesterday' | 'top_products' | 'low_stock',
          'sales_today' | 'compare_yesterday' | 'top_products' | 'low_stock',
          'sales_today' | 'compare_yesterday' | 'top_products' | 'low_stock'
        ];
  };
  /**
   * Display-only renames of built-in labels (never used on official invoices).
   */
  labels?: {
    [k: string]: string;
  };
}
export interface Entity {
  key: Key;
  label: Label;
  label_plural?: Label;
  /**
   * core = built-in table with attrs JSONB for custom fields; records = fully custom entity.
   */
  storage: 'core' | 'records';
  title_field?: Key;
  /**
   * Deposit and remaining (M9.3): money fields; the server computes remaining = total - deposit and what each payment collects.
   */
  payment?: {
    total_field: Key;
    deposit_field: Key;
    remaining_field: Key;
  };
  /**
   * Expiry alert (M9.5b): the home screen counts items whose date is past or within `days`.
   */
  expiry?: {
    date_field: Key;
    days?: number;
  };
  /**
   * Appointments (M9.4, PRD 13.8): each item takes its provider's time from start for duration minutes plus the gap; the database refuses overlaps.
   */
  schedule?: {
    provider_field: Key;
    start_field: Key;
    duration_field: Key;
    gap_minutes?: number;
  };
  /**
   * @maxItems 200
   */
  fields: Field[];
  deleted_at?: string;
}
export interface Field {
  key: Key;
  label: Label;
  type: FieldType;
  help?: string;
  required?: boolean;
  /**
   * Regulatory/core field: may be renamed (display only) or hidden where safe, never removed (PRD 9.2).
   */
  locked?: boolean;
  hidden?: boolean;
  searchable?: boolean;
  default?: unknown;
  min?: number;
  max?: number;
  max_length?: number;
  /**
   * @maxItems 100
   */
  options?: Option[];
  relation_entity?: Key;
  /**
   * Named numeric parts for the measurements type (tailor: length, shoulder...).
   *
   * @maxItems 30
   */
  measurement_parts?: Option[];
  show_in?: Surface[];
  view_roles?: string[];
  edit_roles?: string[];
  /**
   * Soft delete: kept 30 days in the recycle bin (PRD 9.4).
   */
  deleted_at?: string;
}
export interface Option {
  value: Key;
  label: Label;
}
export interface View {
  key: Key;
  label: Label;
  type: 'list' | 'form' | 'kanban' | 'calendar' | 'cards' | 'metrics';
  entity: Key;
  /**
   * @maxItems 30
   */
  columns?: string[];
  /**
   * @maxItems 20
   */
  sections?:
    | []
    | [Section]
    | [Section, Section]
    | [Section, Section, Section]
    | [Section, Section, Section, Section]
    | [Section, Section, Section, Section, Section]
    | [Section, Section, Section, Section, Section, Section]
    | [Section, Section, Section, Section, Section, Section, Section]
    | [Section, Section, Section, Section, Section, Section, Section, Section]
    | [Section, Section, Section, Section, Section, Section, Section, Section, Section]
    | [Section, Section, Section, Section, Section, Section, Section, Section, Section, Section]
    | [
        Section,
        Section,
        Section,
        Section,
        Section,
        Section,
        Section,
        Section,
        Section,
        Section,
        Section
      ]
    | [
        Section,
        Section,
        Section,
        Section,
        Section,
        Section,
        Section,
        Section,
        Section,
        Section,
        Section,
        Section
      ]
    | [
        Section,
        Section,
        Section,
        Section,
        Section,
        Section,
        Section,
        Section,
        Section,
        Section,
        Section,
        Section,
        Section
      ]
    | [
        Section,
        Section,
        Section,
        Section,
        Section,
        Section,
        Section,
        Section,
        Section,
        Section,
        Section,
        Section,
        Section,
        Section
      ]
    | [
        Section,
        Section,
        Section,
        Section,
        Section,
        Section,
        Section,
        Section,
        Section,
        Section,
        Section,
        Section,
        Section,
        Section,
        Section
      ]
    | [
        Section,
        Section,
        Section,
        Section,
        Section,
        Section,
        Section,
        Section,
        Section,
        Section,
        Section,
        Section,
        Section,
        Section,
        Section,
        Section
      ]
    | [
        Section,
        Section,
        Section,
        Section,
        Section,
        Section,
        Section,
        Section,
        Section,
        Section,
        Section,
        Section,
        Section,
        Section,
        Section,
        Section,
        Section
      ]
    | [
        Section,
        Section,
        Section,
        Section,
        Section,
        Section,
        Section,
        Section,
        Section,
        Section,
        Section,
        Section,
        Section,
        Section,
        Section,
        Section,
        Section,
        Section
      ]
    | [
        Section,
        Section,
        Section,
        Section,
        Section,
        Section,
        Section,
        Section,
        Section,
        Section,
        Section,
        Section,
        Section,
        Section,
        Section,
        Section,
        Section,
        Section,
        Section
      ]
    | [
        Section,
        Section,
        Section,
        Section,
        Section,
        Section,
        Section,
        Section,
        Section,
        Section,
        Section,
        Section,
        Section,
        Section,
        Section,
        Section,
        Section,
        Section,
        Section,
        Section
      ];
  /**
   * kanban: a select field whose options are the stages.
   */
  stage_field?: string;
  /**
   * calendar: a date or datetime field.
   */
  date_field?: string;
  /**
   * kanban: moving an item into this stage tells the customer once (ready_message).
   */
  ready_stage?: string;
  /**
   * kanban: which Arabic server template tells the customer the item is ready.
   */
  ready_message?: 'car' | 'order';
  /**
   * kanban: each item can be paid for at the cashier.
   */
  payable?: boolean;
  /**
   * kanban: a read-only screen for a TV in the waiting area.
   */
  call_screen?: boolean;
  /**
   * @maxItems 12
   */
  metrics?:
    | []
    | [Metric]
    | [Metric, Metric]
    | [Metric, Metric, Metric]
    | [Metric, Metric, Metric, Metric]
    | [Metric, Metric, Metric, Metric, Metric]
    | [Metric, Metric, Metric, Metric, Metric, Metric]
    | [Metric, Metric, Metric, Metric, Metric, Metric, Metric]
    | [Metric, Metric, Metric, Metric, Metric, Metric, Metric, Metric]
    | [Metric, Metric, Metric, Metric, Metric, Metric, Metric, Metric, Metric]
    | [Metric, Metric, Metric, Metric, Metric, Metric, Metric, Metric, Metric, Metric]
    | [Metric, Metric, Metric, Metric, Metric, Metric, Metric, Metric, Metric, Metric, Metric]
    | [
        Metric,
        Metric,
        Metric,
        Metric,
        Metric,
        Metric,
        Metric,
        Metric,
        Metric,
        Metric,
        Metric,
        Metric
      ];
  hidden?: boolean;
  deleted_at?: string;
}
export interface Section {
  key: Key;
  label: Label;
  /**
   * @maxItems 200
   */
  fields: string[];
}
export interface Metric {
  key: Key;
  label: Label;
  aggregate: 'count' | 'sum' | 'avg';
  field?: Key;
}
export interface NavItem {
  view: Key;
  icon: string;
  hidden?: boolean;
}
