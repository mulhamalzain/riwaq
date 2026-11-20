import { act, fireEvent, render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import '../i18n';
import { AssistantLauncher } from './AssistantPanel';
import { useAssistant } from './store';
import { resetVoiceForTests } from './voice';

// M8.10 (PRD 10.5): Arabic voice input where available; otherwise the button is hidden.

type FakeRecognition = {
  lang: string;
  onerror: ((e: { error: string }) => void) | null;
  onend: (() => void) | null;
  start: () => void;
};

let created: FakeRecognition[] = [];

function installRecognition(name: 'SpeechRecognition' | 'webkitSpeechRecognition') {
  class Recognition {
    lang = '';
    interimResults = true;
    onresult = null;
    onerror: FakeRecognition['onerror'] = null;
    onend: FakeRecognition['onend'] = null;
    start = vi.fn();
    stop = vi.fn();
    constructor() {
      created.push(this);
    }
  }
  (window as unknown as Record<string, unknown>)[name] = Recognition;
}

function openPanel() {
  render(
    <MemoryRouter>
      <AssistantLauncher />
    </MemoryRouter>,
  );
  fireEvent.click(screen.getByRole('button', { name: 'اسأل رِواق' }));
}

describe('assistant voice input', () => {
  beforeEach(() => {
    created = [];
    resetVoiceForTests();
    useAssistant.setState({ open: false });
    vi.stubGlobal('fetch', vi.fn(() => Promise.reject(new Error('offline in unit tests'))));
  });
  afterEach(() => {
    const w = window as unknown as Record<string, unknown>;
    delete w.SpeechRecognition;
    delete w.webkitSpeechRecognition;
    vi.unstubAllGlobals();
  });

  it('hides the microphone when the browser has no speech recognition', () => {
    openPanel();
    expect(screen.queryByRole('button', { name: 'تحدث بطلبك' })).not.toBeInTheDocument();
  });

  it('listens in Saudi Arabic when recognition exists', () => {
    installRecognition('webkitSpeechRecognition');
    openPanel();
    fireEvent.click(screen.getByRole('button', { name: 'تحدث بطلبك' }));
    expect(created).toHaveLength(1);
    expect(created[0]?.lang).toBe('ar-SA');
    expect(screen.getByRole('button', { name: 'إيقاف الاستماع' })).toBeInTheDocument();
  });

  it.each(['language-not-supported', 'service-not-allowed', 'not-allowed', 'audio-capture'])(
    'hides the microphone for the session when Arabic recognition fails (%s)',
    (error) => {
      installRecognition('SpeechRecognition');
      openPanel();
      fireEvent.click(screen.getByRole('button', { name: 'تحدث بطلبك' }));
      act(() => {
        created[0]?.onerror?.({ error });
        created[0]?.onend?.();
      });
      expect(screen.queryByRole('button', { name: 'تحدث بطلبك' })).not.toBeInTheDocument();
      expect(screen.getByRole('status')).toHaveTextContent('الإدخال الصوتي غير متاح في هذا المتصفح. اكتب طلبك.');
    },
  );

  it('keeps the microphone after a passing problem such as silence', () => {
    installRecognition('SpeechRecognition');
    openPanel();
    fireEvent.click(screen.getByRole('button', { name: 'تحدث بطلبك' }));
    act(() => {
      created[0]?.onerror?.({ error: 'no-speech' });
      created[0]?.onend?.();
    });
    expect(screen.getByRole('button', { name: 'تحدث بطلبك' })).toBeInTheDocument();
  });
});
