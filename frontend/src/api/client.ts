/**
 * Secure API client using HttpOnly cookies (credentials: 'include')
 * and automatic CSRF token header attachment. Never stores tokens in localStorage.
 */

function getCookie(name: string): string {
  const match = document.cookie.match(new RegExp('(^|;\\s*)(' + name + ')=([^;]*)'));
  return match ? decodeURIComponent(match[3]) : '';
}

export async function ensureCsrfCookie(): Promise<void> {
  if (!getCookie('csrftoken')) {
    await fetch('/api/auth/csrf/', { credentials: 'include' });
  }
}

export class ApiError extends Error {
  status: number;
  data: Record<string, unknown>;

  constructor(message: string, status: number, data: Record<string, unknown> = {}) {
    super(message);
    this.status = status;
    this.data = data;
  }
}

async function rawFetch(url: string, options: RequestInit = {}): Promise<Response> {
  const method = (options.method || 'GET').toUpperCase();
  const headers = new Headers(options.headers || {});

  if (!(options.body instanceof FormData) && !headers.has('Content-Type')) {
    headers.set('Content-Type', 'application/json');
  }

  if (!['GET', 'HEAD', 'OPTIONS', 'TRACE'].includes(method)) {
    await ensureCsrfCookie();
    const csrf = getCookie('csrftoken');
    if (csrf) {
      headers.set('X-CSRFToken', csrf);
    }
  }

  return fetch(url, {
    ...options,
    headers,
    credentials: 'include',
  });
}

export async function apiRequest<T = unknown>(
  url: string,
  options: RequestInit = {},
  retryOn401 = true
): Promise<T> {
  let res = await rawFetch(url, options);

  if (res.status === 401 && retryOn401 && !url.includes('/api/auth/login') && !url.includes('/api/auth/refresh')) {
    const refreshRes = await rawFetch('/api/auth/refresh/', { method: 'POST' });
    if (refreshRes.ok) {
      res = await rawFetch(url, options);
    }
  }

  const text = await res.text();
  let data: Record<string, unknown> = {};
  if (text) {
    try {
      data = JSON.parse(text);
    } catch {
      data = { error: text };
    }
  }

  if (!res.ok) {
    const msg =
      (typeof data.error === 'string' && data.error) ||
      (typeof data.detail === 'string' && data.detail) ||
      Object.values(data).flat().join(' ') ||
      `Request failed (${res.status})`;
    throw new ApiError(msg, res.status, data);
  }

  return data as T;
}

export function unwrapList<T>(data: T[] | { results: T[] }): T[] {
  if (Array.isArray(data)) return data;
  if (data && Array.isArray((data as { results: T[] }).results)) {
    return (data as { results: T[] }).results;
  }
  return [];
}
