import { create } from 'zustand';
import i18n from '../i18n';
import { ApiError, api } from '../lib/api';
import { queryClient } from '../queryClient';

/** Applied or undone changes must show on the real screens at once, not after the cache expires. */
function refreshScreens(): void {
  void queryClient.invalidateQueries({ queryKey: ['config'] });
  void queryClient.invalidateQueries({ queryKey: ['catalog'] });
  void queryClient.invalidateQueries({ queryKey: ['loyalty'] }); // M12.b: stamp cards and points
  void queryClient.invalidateQueries({ queryKey: ['promotions'] }); // M12.a: owner's list and the till's
}

/** Server answers (PRD 10.2). Every text shown comes from the server's fixed templates. */
export interface Compare {
  title: string;
  before: string[];
  after: string[];
}
interface Proposal {
  title: string;
  lines: string[];
  proposal_id: string;
  compare?: Compare[];
}
export type Answer =
  | ({ kind: 'preview' } & Proposal)
  | ({ kind: 'catalog' } & Proposal)
  | { kind: 'report'; lines: string[] }
  | { kind: 'help'; topic: string; action?: { label: string; to: string } }
  | { kind: 'refusal' | 'quota' | 'busy' | 'disabled' | 'unclear' | 'unavailable'; message: string };

export interface Quota {
  edits: { used: number; limit: number; remaining: number };
  questions: { used: number; limit: number; remaining: number };
  text: string;
}

export interface Applied {
  token: string;
  message: string;
  expiresAt: number;
}

type Status = 'idle' | 'waiting' | 'answered' | 'applying' | 'error';

interface AssistantState {
  open: boolean;
  status: Status;
  question: string;
  startedAt: number | null;
  answer: Answer | null;
  error: string | null;
  applied: Applied | null;
  quota: Quota | null;
  controller: AbortController | null;
  setOpen: (open: boolean) => void;
  ask: (text: string) => Promise<void>;
  cancel: () => void;
  apply: () => Promise<void>;
  undo: () => Promise<void>;
  dismiss: () => void;
  loadQuota: () => Promise<void>;
}

function message(err: unknown): string {
  return err instanceof ApiError ? err.message : '';
}

/** One request at a time. It lives outside the panel, so closing the panel or moving to
 * another screen does not stop it; «إلغاء» aborts the HTTP request (AbortController). */
export const useAssistant = create<AssistantState>((set, get) => ({
  open: false,
  status: 'idle',
  question: '',
  startedAt: null,
  answer: null,
  error: null,
  applied: null,
  quota: null,
  controller: null,
  setOpen: (open) => set({ open }),
  ask: async (text) => {
    get().controller?.abort();
    const controller = new AbortController();
    set({ status: 'waiting', question: text, startedAt: Date.now(), answer: null, error: null, controller });
    try {
      const answer = await api<Answer>('/ai/propose', { method: 'POST', body: { text }, signal: controller.signal });
      if (get().controller !== controller) return; // superseded or cancelled
      set({ status: 'answered', answer, controller: null, startedAt: null });
    } catch (err) {
      if (get().controller !== controller) return;
      set({ status: 'error', error: message(err), controller: null, startedAt: null });
    } finally {
      void get().loadQuota();
    }
  },
  cancel: () => {
    const { controller } = get();
    set({ controller: null, status: 'error', startedAt: null, error: i18n.t('assistant.cancelled') });
    controller?.abort();
  },
  apply: async () => {
    const { answer } = get();
    if (!answer || (answer.kind !== 'preview' && answer.kind !== 'catalog')) return;
    set({ status: 'applying' });
    try {
      const res = await api<{ message: string; undo_token: string; undo_seconds: number }>('/ai/apply', {
        method: 'POST',
        body: { proposal_id: answer.proposal_id },
      });
      set({
        status: 'idle',
        answer: null,
        applied: { token: res.undo_token, message: res.message, expiresAt: Date.now() + res.undo_seconds * 1000 },
      });
      refreshScreens();
    } catch (err) {
      set({ status: 'error', error: message(err) });
    }
  },
  undo: async () => {
    const { applied } = get();
    if (!applied) return;
    try {
      await api('/ai/undo', { method: 'POST', body: { token: applied.token } });
      set({ applied: null, status: 'idle', error: null });
      refreshScreens();
    } catch (err) {
      set({ applied: null, status: 'error', error: message(err) });
    }
  },
  dismiss: () => set({ status: 'idle', answer: null, error: null }),
  loadQuota: async () => {
    try {
      set({ quota: await api<Quota>('/ai/quota') });
    } catch {
      /* the quota line is informative only */
    }
  },
}));
