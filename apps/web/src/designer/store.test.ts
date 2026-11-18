import type { TenantConfig } from '@riwaq/config-schema';
import { beforeEach, describe, expect, it } from 'vitest';
import cafe from '../../../../templates/cafe.json';
import { addField } from './ops';
import { useDesigner } from './store';

const base = cafe.config as unknown as TenantConfig;

beforeEach(() => useDesigner.getState().load(base, 3));

describe('designer undo/redo', () => {
  it('undoes and redoes any number of steps', () => {
    const s = useDesigner.getState();
    const a = addField(base, 'external_order', 'short_text', 'أ').cfg;
    s.apply(a);
    const b = addField(a, 'external_order', 'short_text', 'ب').cfg;
    useDesigner.getState().apply(b);
    expect(useDesigner.getState().config).toBe(b);
    useDesigner.getState().undo();
    useDesigner.getState().undo();
    expect(useDesigner.getState().config).toBe(base);
    useDesigner.getState().undo(); // nothing left: no change
    expect(useDesigner.getState().config).toBe(base);
    useDesigner.getState().redo();
    useDesigner.getState().redo();
    expect(useDesigner.getState().config).toBe(b);
    expect(useDesigner.getState().dirty).toBe(true);
  });

  it('a new change clears the redo stack', () => {
    const a = addField(base, 'external_order', 'short_text', 'أ').cfg;
    useDesigner.getState().apply(a);
    useDesigner.getState().undo();
    const c = addField(base, 'external_order', 'number', 'ج').cfg;
    useDesigner.getState().apply(c);
    expect(useDesigner.getState().future).toEqual([]);
  });

  it('saving clears dirty and records the new draft version', () => {
    useDesigner.getState().apply(addField(base, 'external_order', 'short_text', 'أ').cfg);
    useDesigner.getState().markSaved(4);
    expect(useDesigner.getState()).toMatchObject({ dirty: false, draftVersion: 4 });
  });
});
