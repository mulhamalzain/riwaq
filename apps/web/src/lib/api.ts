import i18n from '../i18n';
import { forgetMe } from './savedSession';
import { useSession } from './session';

/** Error carrying the server's Arabic message (PRD 7.5): { code, message, fields? }. */
export class ApiError extends Error {
  constructor(
    public readonly status: number,
    public readonly code: string,
    message: string,
    public readonly fields: Record<string, string> = {},
    public readonly problems: { code: string; message: string }[] = [],
  ) {
    super(message);
  }
}

const BASE = '/api/v1';
const CSRF = { 'X-Riwaq-CSRF': '1' };

/** 'rejected': the server ended the session. 'offline': no usable answer, so nothing is known. */
export type RefreshResult = 'ok' | 'rejected' | 'offline';
const REFRESH_TIMEOUT_MS = 20_000;

let refreshing: Promise<RefreshResult> | null = null;

/** Runs a request that gives up after `ms`: a fetch that never answers would wait forever. */
export async function withTimeout<T>(ms: number, run: (signal: AbortSignal) => Promise<T>): Promise<T> {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), ms);
  try {
    return await run(controller.signal);
  } finally {
    clearTimeout(timer);
  }
}

const refused = (status: number) => status >= 400 && status < 500 && status !== 429;

/** Exchange the HttpOnly refresh cookie for a new access token (shared by concurrent calls). */
export function refreshSession(): Promise<RefreshResult> {
  refreshing ??= (async () => {
    try {
      return await withTimeout(REFRESH_TIMEOUT_MS, async (signal): Promise<RefreshResult> => {
        const res = await fetch(`${BASE}/auth/refresh`, {
          method: 'POST',
          headers: CSRF,
          credentials: 'same-origin',
          signal,
        });
        if (!res.ok) {
          if (!refused(res.status)) return 'offline';
          forgetMe();
          // Opened without internet from the saved profile: there is no session left to show.
          const session = useSession.getState();
          if (session.accessToken === null && session.me !== null) session.clear();
          return 'rejected';
        }
        const body = (await res.json()) as { access_token: string };
        useSession.getState().setAccessToken(body.access_token);
        return 'ok';
      });
    } catch {
      return 'offline';
    } finally {
      refreshing = null;
    }
  })();
  return refreshing;
}

/** Renew the session; with no internet that is a network problem, not a signed-out user. */
async function renewed(): Promise<boolean> {
  const result = await refreshSession();
  if (result === 'offline') throw new ApiError(0, 'NETWORK', i18n.t('errors.network'));
  return result === 'ok';
}

/** A profile without a token was opened offline (M6.7): the session is renewed before asking. */
function mustRenew(): boolean {
  const { accessToken, me } = useSession.getState();
  return accessToken === null && me !== null;
}

async function toError(res: Response): Promise<ApiError> {
  try {
    const body = (await res.json()) as {
      code?: string; message?: string; fields?: Record<string, string>; problems?: { code: string; message: string }[];
    };
    return new ApiError(res.status, body.code ?? 'UNEXPECTED', body.message ?? i18n.t('errors.unexpected'), body.fields, body.problems);
  } catch {
    return new ApiError(res.status, 'UNEXPECTED', i18n.t('errors.unexpected'));
  }
}

export async function api<T>(
  path: string,
  options: { method?: string; body?: unknown; retry?: boolean; signal?: AbortSignal } = {},
): Promise<T> {
  const { method = 'GET', body, retry = true, signal } = options;
  if (retry && mustRenew()) await renewed();
  const token = useSession.getState().accessToken;
  let res: Response;
  try {
    res = await fetch(`${BASE}${path}`, {
      method,
      credentials: 'same-origin',
      headers: {
        // FormData (file uploads): the browser sets the multipart content type and boundary.
        ...(body === undefined || body instanceof FormData ? {} : { 'content-type': 'application/json' }),
        ...(token ? { authorization: `Bearer ${token}` } : {}),
        ...CSRF,
      },
      body: body === undefined ? undefined : body instanceof FormData ? body : JSON.stringify(body),
      signal,
    });
  } catch {
    if (signal?.aborted) throw new ApiError(0, 'ABORTED', i18n.t('assistant.cancelled'));
    throw new ApiError(0, 'NETWORK', i18n.t('errors.network'));
  }
  if (res.status === 401 && retry && token && (await renewed())) {
    return api<T>(path, { ...options, retry: false });
  }
  if (!res.ok) throw await toError(res);
  if (res.status === 204) return undefined as T;
  return (await res.json()) as T;
}

/** GET a file with the session (e.g. the shop logo). null when there is none (404). */
export async function apiBlob(path: string, retry = true): Promise<Blob | null> {
  if (retry && mustRenew()) await renewed();
  const token = useSession.getState().accessToken;
  let res: Response;
  try {
    res = await fetch(`${BASE}${path}`, {
      credentials: 'same-origin',
      headers: { ...(token ? { authorization: `Bearer ${token}` } : {}), ...CSRF },
    });
  } catch {
    throw new ApiError(0, 'NETWORK', i18n.t('errors.network'));
  }
  if (res.status === 401 && retry && token && (await renewed())) return apiBlob(path, false);
  if (res.status === 204 || res.status === 404) return null;
  if (!res.ok) throw await toError(res);
  return res.blob();
}
