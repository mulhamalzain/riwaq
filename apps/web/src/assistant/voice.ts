/* M8.10 (PRD 10.5): Arabic voice input only where the browser can really do it. The browser
 * API may exist yet refuse Arabic (or the microphone); then the button is hidden for the
 * rest of the session and the owner is told to type. */

export type Recognition = {
  lang: string;
  interimResults: boolean;
  onresult: ((e: { results: ArrayLike<ArrayLike<{ transcript: string }>> }) => void) | null;
  onerror: ((e: { error: string }) => void) | null;
  onend: (() => void) | null;
  start: () => void;
  stop: () => void;
};

/** Errors meaning Arabic recognition cannot work here; others (silence, network blip) pass. */
const FATAL = new Set(['language-not-supported', 'service-not-allowed', 'not-allowed', 'audio-capture']);

let unavailable = false;

export function speechRecognition(): (new () => Recognition) | null {
  if (unavailable) return null;
  const w = window as unknown as Record<string, unknown>;
  const ctor = (w.SpeechRecognition ?? w.webkitSpeechRecognition) as (new () => Recognition) | undefined;
  return ctor ?? null;
}

/** Returns true when the error disables voice input for the session. */
export function markVoiceError(error: string): boolean {
  if (!FATAL.has(error)) return false;
  unavailable = true;
  return true;
}

export function resetVoiceForTests(): void {
  unavailable = false;
}
