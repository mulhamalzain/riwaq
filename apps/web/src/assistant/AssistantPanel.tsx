import { ChatCircleText, Microphone, MicrophoneSlash, X } from '@phosphor-icons/react';
import { Button, IconButton } from '@riwaq/ui';
import { useEffect, useRef, useState, type FormEvent } from 'react';
import { useTranslation } from 'react-i18next';
import { Link } from 'react-router';
import { useSession } from '../lib/session';
import { useAssistant, type Answer } from './store';
import { markVoiceError, speechRecognition, type Recognition } from './voice';

/* PRD 10.5: fixed «اسأل رِواق» button; side panel on tablet/desktop, bottom sheet on phones.
 * Non-modal: the request keeps running while the user works elsewhere. */

function useOnline(): boolean {
  const [online, setOnline] = useState(() => navigator.onLine);
  useEffect(() => {
    const on = () => setOnline(true);
    const off = () => setOnline(false);
    window.addEventListener('online', on);
    window.addEventListener('offline', off);
    return () => {
      window.removeEventListener('online', on);
      window.removeEventListener('offline', off);
    };
  }, []);
  return online;
}

function useSecondsSince(start: number | null): number {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    if (start === null) return;
    const id = window.setInterval(() => setNow(Date.now()), 1000);
    return () => window.clearInterval(id);
  }, [start]);
  return start === null ? 0 : Math.max(0, Math.floor((now - start) / 1000));
}

export function AssistantLauncher() {
  const { t } = useTranslation();
  const open = useAssistant((s) => s.open);
  const setOpen = useAssistant((s) => s.setOpen);
  const launcher = useRef<HTMLButtonElement>(null);
  return (
    <>
      {/* In the header on every size (owner rule: nothing floats over the cashier's buttons). */}
      <Button
        ref={launcher}
        variant="secondary"
        className="shrink-0"
        aria-expanded={open}
        aria-controls="assistant-panel"
        aria-label={t('assistant.open')}
        icon={<ChatCircleText aria-hidden className="size-5" />}
        onClick={() => setOpen(!open)}
      >
        <span className="sr-only md:not-sr-only">{t('assistant.open')}</span>
      </Button>
      {open ? <AssistantPanel onClose={() => { setOpen(false); launcher.current?.focus(); }} /> : null}
      <UndoToast />
    </>
  );
}

function AssistantPanel({ onClose }: { onClose: () => void }) {
  const { t } = useTranslation();
  const st = useAssistant();
  const online = useOnline();
  const [text, setText] = useState('');
  const [listening, setListening] = useState(false);
  const [voiceOff, setVoiceOff] = useState(false);
  const input = useRef<HTMLTextAreaElement>(null);
  const recognition = useRef<Recognition | null>(null);
  const Speech = voiceOff ? null : speechRecognition();
  const elapsed = useSecondsSince(st.status === 'waiting' ? st.startedAt : null);
  // Examples fit the shop's business type and only use what is built (templates/profiles.json).
  const suggestions = useSession((s) => s.me?.profile?.ask) ?? [];

  useEffect(() => {
    input.current?.focus();
    void useAssistant.getState().loadQuota();
  }, []);

  // Escape closes the panel from inside it, and also when focus has fallen to the page (after
  // «تطبيق» the preview and its button disappear; owner batch 2026-12-15). Never from another
  // dialog or field on the page.
  const panel = useRef<HTMLElement>(null);
  useEffect(() => {
    function onKey(e: KeyboardEvent) {
      if (e.key !== 'Escape') return;
      const target = e.target as Node | null;
      const lost = target === document.body || target === document.documentElement;
      if (lost || (target !== null && panel.current?.contains(target))) {
        e.stopPropagation();
        onClose();
      }
    }
    document.addEventListener('keydown', onKey);
    return () => document.removeEventListener('keydown', onKey);
  }, [onClose]);

  function submit(e?: FormEvent) {
    e?.preventDefault();
    const value = text.trim();
    if (!value || !online || st.status === 'waiting') return;
    setText('');
    void st.ask(value);
  }

  function toggleVoice() {
    if (!Speech) return;
    if (listening) {
      recognition.current?.stop();
      return;
    }
    const r = new Speech();
    r.lang = 'ar-SA';
    r.interimResults = false;
    r.onresult = (e) => setText(e.results[0]?.[0]?.transcript ?? '');
    r.onerror = (e) => {
      if (markVoiceError(e.error)) setVoiceOff(true);
    };
    r.onend = () => setListening(false);
    recognition.current = r;
    setListening(true);
    r.start();
  }

  return (
    <section
      id="assistant-panel"
      role="dialog"
      aria-modal="false"
      aria-labelledby="assistant-title"
      ref={panel}
      className="fixed inset-x-0 bottom-0 z-40 flex max-h-[85dvh] flex-col rounded-t-sheet border border-border bg-surface shadow-2 md:inset-y-0 md:start-auto md:end-0 md:max-h-none md:w-[24rem] md:rounded-none md:border-y-0 md:border-e-0"
    >
      <header className="flex items-center justify-between gap-2 border-b border-border px-4 py-3">
        <h2 id="assistant-title" className="text-lg text-text">{t('assistant.title')}</h2>
        <IconButton label={t('assistant.close')} icon={<X aria-hidden className="size-5" />} onClick={onClose} />
      </header>

      <div className="flex-1 space-y-4 overflow-y-auto px-4 py-3">
        {st.quota ? <p className="text-sm text-text-muted">{st.quota.text}</p> : null}
        {voiceOff ? <p role="status" className="rounded-card bg-surface-2 p-3 text-base text-text">{t('assistant.voiceUnavailable')}</p> : null}
        {!online ? <p role="status" className="rounded-card bg-surface-2 p-3 text-base text-text">{t('assistant.offline')}</p> : null}

        {st.status === 'idle' && !st.answer ? (
          <div>
            <p className="mb-2 text-sm text-text-muted">{t('assistant.suggestionsLabel')}</p>
            <ul className="flex flex-wrap gap-2">
              {suggestions.map((s) => (
                <li key={s}>
                  <Button variant="secondary" disabled={!online} onClick={() => void st.ask(s)}>{s}</Button>
                </li>
              ))}
            </ul>
          </div>
        ) : null}

        {st.question && st.status !== 'idle' ? (
          <p className="rounded-card bg-primary-tint p-3 text-base text-text">
            <span className="sr-only">{t('assistant.you')}</span>
            {st.question}
          </p>
        ) : null}

        <div aria-live="polite" aria-busy={st.status === 'waiting'} className="space-y-3">
          {st.status === 'waiting' ? (
            <div className="flex items-center justify-between gap-3 rounded-card border border-border p-3">
              <div>
                <p className="text-base text-text">{t('assistant.waiting')}</p>
                <p className="text-sm text-text-muted">{t('assistant.elapsed', { count: elapsed })}</p>
              </div>
              <Button variant="secondary" onClick={st.cancel}>{t('assistant.cancel')}</Button>
            </div>
          ) : null}
          {st.status === 'error' && st.error ? <p role="status" className="text-base text-text">{st.error}</p> : null}
          {st.answer && (st.status === 'answered' || st.status === 'applying') ? (
            <AnswerView answer={st.answer} applying={st.status === 'applying'} onApply={st.apply} onDismiss={st.dismiss} />
          ) : null}
        </div>
      </div>

      <form onSubmit={submit} className="flex items-end gap-2 border-t border-border p-3">
        <label className="sr-only" htmlFor="assistant-input">{t('assistant.inputLabel')}</label>
        <textarea
          id="assistant-input"
          ref={input}
          rows={2}
          maxLength={1000}
          value={text}
          placeholder={suggestions[0] ? t('assistant.placeholder', { example: suggestions[0] }) : undefined}
          onChange={(e) => setText(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === 'Enter' && !e.shiftKey) submit(e);
          }}
          className="min-h-11 flex-1 resize-none rounded-field border border-border-input bg-surface px-3 py-2 text-base text-text"
        />
        {Speech ? (
          <IconButton
            label={listening ? t('assistant.voiceStop') : t('assistant.voice')}
            icon={listening ? <MicrophoneSlash aria-hidden className="size-5" /> : <Microphone aria-hidden className="size-5" />}
            onClick={toggleVoice}
          />
        ) : null}
        <Button type="submit" disabled={!online || !text.trim() || st.status === 'waiting'}>{t('assistant.send')}</Button>
      </form>
    </section>
  );
}

function AnswerView({
  answer,
  applying,
  onApply,
  onDismiss,
}: {
  answer: Answer;
  applying: boolean;
  onApply: () => Promise<void>;
  onDismiss: () => void;
}) {
  const { t } = useTranslation();
  if (answer.kind === 'preview' || answer.kind === 'catalog') {
    return (
      <div className="space-y-3 rounded-card border border-border p-3">
        <p className="text-base font-medium text-text">{answer.title}</p>
        <ul className="list-disc space-y-1 ps-5 text-base text-text">
          {answer.lines.map((line) => <li key={line}>{line}</li>)}
        </ul>
        {(answer.compare ?? []).map((c) => (
          <div key={c.title} className="grid grid-cols-2 gap-2 text-sm">
            <p className="col-span-2 text-text-muted">{c.title}</p>
            <div className="rounded-card bg-surface-2 p-2">
              <p className="mb-1 text-text-muted">{t('assistant.before')}</p>
              <ul>{c.before.length ? c.before.map((x) => <li key={x}>{x}</li>) : <li>{t('assistant.nothingToShow')}</li>}</ul>
            </div>
            <div className="rounded-card bg-primary-tint p-2">
              <p className="mb-1 text-text-muted">{t('assistant.after')}</p>
              <ul>{c.after.length ? c.after.map((x) => <li key={x}>{x}</li>) : <li>{t('assistant.nothingToShow')}</li>}</ul>
            </div>
          </div>
        ))}
        <div className="flex justify-end gap-2">
          <Button variant="secondary" onClick={onDismiss} disabled={applying}>{t('assistant.cancel')}</Button>
          <Button loading={applying} onClick={() => void onApply()}>{t('assistant.apply')}</Button>
        </div>
      </div>
    );
  }
  if (answer.kind === 'report') {
    return (
      <ul className="space-y-1 rounded-card border border-border p-3 text-base text-text">
        {answer.lines.map((line) => <li key={line}>{line}</li>)}
      </ul>
    );
  }
  if (answer.kind === 'help') {
    return (
      <div className="space-y-2 rounded-card border border-border p-3">
        <p className="text-base text-text">{t('assistant.helpGeneric')}</p>
        {answer.action ? (
          <Link to={answer.action.to} className="inline-flex min-h-11 items-center rounded-button bg-primary px-4 text-base text-on-primary">
            {answer.action.label}
          </Link>
        ) : null}
      </div>
    );
  }
  return <p role="status" className="rounded-card bg-surface-2 p-3 text-base text-text">{answer.message}</p>;
}

function UndoToast() {
  const { t } = useTranslation();
  const applied = useAssistant((s) => s.applied);
  const undo = useAssistant((s) => s.undo);
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    if (!applied) return;
    const id = window.setInterval(() => setNow(Date.now()), 250);
    return () => window.clearInterval(id);
  }, [applied]);
  const left = applied ? Math.max(0, Math.ceil((applied.expiresAt - now) / 1000)) : 0;
  useEffect(() => {
    if (!applied || left > 0) return;
    const id = window.setTimeout(() => useAssistant.setState({ applied: null }), 2000);
    return () => window.clearTimeout(id);
  }, [applied, left]);
  if (!applied) return null;
  return (
    <div role="status" aria-live="polite" className="fixed bottom-20 start-4 z-50 flex items-center gap-3 rounded-card border border-border bg-surface p-3 shadow-2">
      <div>
        <p className="text-base text-text">{applied.message}</p>
        <p className="text-sm text-text-muted">{t('assistant.undoLeft', { count: left })}</p>
      </div>
      {left > 0 ? <Button variant="secondary" onClick={() => void undo()}>{t('assistant.undo')}</Button> : null}
    </div>
  );
}
