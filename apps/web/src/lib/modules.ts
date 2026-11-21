import type { TenantConfig } from '@riwaq/config-schema';

/** Modules with real screens today (M7.7e). Each module adds itself here when it is built,
 * so the designer never shows a switch that changes nothing. */
export const BUILT_MODULES = ['pos'] as const;
export type BuiltModule = (typeof BUILT_MODULES)[number];

/** A module is on unless the published config says otherwise (no config yet: on). */
export function moduleOn(cfg: TenantConfig | undefined, key: BuiltModule): boolean {
  return cfg ? cfg.modules.includes(key) : true;
}
