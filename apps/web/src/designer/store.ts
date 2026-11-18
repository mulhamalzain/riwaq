import type { TenantConfig } from '@riwaq/config-schema';
import { create } from 'zustand';

/** Designer session state: working draft with unlimited undo/redo (PRD 9.4). */
interface DesignerState {
  config: TenantConfig | null;
  draftVersion: number;
  past: TenantConfig[];
  future: TenantConfig[];
  dirty: boolean;
  load: (config: TenantConfig, draftVersion: number) => void;
  apply: (next: TenantConfig) => void;
  undo: () => void;
  redo: () => void;
  markSaved: (draftVersion: number) => void;
}

export const useDesigner = create<DesignerState>((set) => ({
  config: null,
  draftVersion: 0,
  past: [],
  future: [],
  dirty: false,
  load: (config, draftVersion) => set({ config, draftVersion, past: [], future: [], dirty: false }),
  apply: (next) =>
    set((s) => (s.config ? { config: next, past: [...s.past, s.config], future: [], dirty: true } : s)),
  undo: () =>
    set((s) => {
      const prev = s.past.at(-1);
      if (!prev || !s.config) return s;
      return { config: prev, past: s.past.slice(0, -1), future: [s.config, ...s.future], dirty: true };
    }),
  redo: () =>
    set((s) => {
      const [next, ...rest] = s.future;
      if (!next || !s.config) return s;
      return { config: next, past: [...s.past, s.config], future: rest, dirty: true };
    }),
  markSaved: (draftVersion) => set({ draftVersion, dirty: false }),
}));
