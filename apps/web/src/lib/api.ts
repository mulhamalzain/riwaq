import i18n from '../i18n';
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

let refreshing: Promise<boolean> | null = null;

/** Exchange the HttpOnly refresh cookie for a new access token (shared by concurrent calls). */
export function refreshSession(): Promise<boolean> {
  refreshing ??= (async () => {
    try {
      const res = await fetch(`${BASE}/auth/refresh`, {
        method: 'POST',
        headers: CSRF,
        credentials: 'same-origin',
      });
      if (!res.ok) return false;
      const body = (await res.json()) as { access_token: string };
      useSession.getState().setAccessToken(body.access_token);
      return true;
    } catch {
      return false;
    } finally {
      refreshing = null;
    }
  })();
  return refreshing;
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
  if (res.status === 401 && retry && token && (await refreshSession())) {
    return api<T>(path, { ...options, retry: false });
  }
  if (!res.ok) throw await toError(res);
  if (res.status === 204) return undefined as T;
  return (await res.json()) as T;
}

/** GET a file with the session (e.g. the shop logo). null when there is none (404). */
export async function apiBlob(path: string, retry = true): Promise<Blob | null> {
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
  if (res.status === 401 && retry && token && (await refreshSession())) return apiBlob(path, false);
  if (res.status === 404) return null;
  if (!res.ok) throw await toError(res);
  return res.blob();
}
