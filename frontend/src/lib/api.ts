/**
 * Small fetch wrapper used by every API call.
 *
 * - Adds the in-memory access token as a Bearer header.
 * - On a 401 it tries ONE silent refresh (the refresh token is an httpOnly
 *   cookie the browser sends automatically), then retries the request.
 *   Parallel 401s share a single refresh call.
 * - Turns the backend's error format into an ApiError the UI can display.
 */
import { useAuthStore } from "@/stores/auth";

import type { TokenResponse } from "./types";

export const API_BASE = import.meta.env.VITE_API_URL ?? "/api/v1";

export class ApiError extends Error {
  status: number;
  code: string;
  details: unknown;
  requestId?: string;

  constructor(status: number, code: string, message: string, details?: unknown, requestId?: string) {
    super(message);
    this.status = status;
    this.code = code;
    this.details = details;
    this.requestId = requestId;
  }

  /** Field-level messages from a 422 response, keyed by field name. */
  get fieldErrors(): Record<string, string> {
    if (this.code !== "validation_error" || !Array.isArray(this.details)) return {};
    return Object.fromEntries(
      (this.details as { field: string; message: string }[]).map((d) => [d.field, d.message.replace(/^Value error, /, "")]),
    );
  }
}

async function toApiError(res: Response): Promise<ApiError> {
  try {
    const body = await res.json();
    const e = body?.error ?? {};
    return new ApiError(res.status, e.code ?? "error", e.message ?? res.statusText, e.details, e.request_id);
  } catch {
    return new ApiError(res.status, "error", res.statusText || "Request failed");
  }
}

let refreshing: Promise<boolean> | null = null;

/** Exchange the refresh cookie for a new access token. Returns false if signed out. */
export function refreshSession(): Promise<boolean> {
  if (!refreshing) {
    refreshing = (async () => {
      try {
        const res = await fetch(`${API_BASE}/auth/refresh`, { method: "POST", credentials: "include" });
        if (!res.ok) {
          useAuthStore.getState().clear();
          return false;
        }
        const data = (await res.json()) as TokenResponse;
        useAuthStore.getState().setSession(data.access_token, data.user);
        return true;
      } catch {
        return false;
      } finally {
        refreshing = null;
      }
    })();
  }
  return refreshing;
}

type Query = Record<string, string | number | boolean | null | undefined>;

export interface RequestOptions extends Omit<RequestInit, "body"> {
  body?: unknown;
  /** Send multipart form data instead of JSON (file uploads). */
  form?: FormData;
  query?: Query;
  /** Skip the auto-refresh retry (used by the auth endpoints themselves). */
  noRetry?: boolean;
}

function buildUrl(path: string, query?: Query): string {
  const url = `${API_BASE}${path}`;
  if (!query) return url;
  const params = new URLSearchParams();
  for (const [k, v] of Object.entries(query)) {
    if (v !== undefined && v !== null && v !== "") params.set(k, String(v));
  }
  const qs = params.toString();
  return qs ? `${url}?${qs}` : url;
}

/** Sends the request with auth and one silent refresh; throws ApiError for non-2xx. */
async function request(path: string, opts: RequestOptions = {}): Promise<Response> {
  const { body, form, query, noRetry, headers, ...rest } = opts;
  const send = () => {
    const token = useAuthStore.getState().accessToken;
    return fetch(buildUrl(path, query), {
      ...rest,
      credentials: "include",
      headers: {
        ...(body !== undefined ? { "Content-Type": "application/json" } : {}),
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
        ...headers,
      },
      body: form ?? (body !== undefined ? JSON.stringify(body) : undefined),
    });
  };

  let res: Response;
  try {
    res = await send();
  } catch {
    throw new ApiError(0, "network_error", "Can't reach the server. Check your connection and try again.");
  }

  if (res.status === 401 && !noRetry && (await refreshSession())) {
    res = await send();
  }
  if (!res.ok) throw await toApiError(res);
  return res;
}

export async function api<T>(path: string, opts: RequestOptions = {}): Promise<T> {
  const res = await request(path, opts);
  if (res.status === 204) return undefined as T;
  return (await res.json()) as T;
}

/** Downloads a file response (e.g. a CSV export) and saves it under the server's filename. */
export async function downloadFile(path: string, opts: RequestOptions = {}, fallbackName = "download"): Promise<string> {
  const res = await request(path, opts);
  const blob = await res.blob();
  const match = /filename="?([^";]+)"?/.exec(res.headers.get("Content-Disposition") ?? "");
  const name = match?.[1] ?? fallbackName;
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = name;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
  return name;
}

/** URL for an <img> that needs auth (MJPEG stream, snapshot): the token goes in the query. */
export function authedMediaUrl(path: string, extra: Record<string, string | number> = {}): string {
  const token = useAuthStore.getState().accessToken ?? "";
  return buildUrl(path, { token, ...extra });
}
