"use client";

const API_BASE = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000/api/v1";
const ACCESS_KEY = "lifeos_access_token";
const REFRESH_KEY = "lifeos_refresh_token";
const OFFLINE_QUEUE_KEY = "lifeos_offline_queue";

export interface OfflineMutation {
  id: string;
  path: string;
  method: string;
  body?: unknown;
  createdAt: string;
}

export function getApiBase(): string {
  return API_BASE;
}

export function getTokens() {
  if (typeof window === "undefined") return { access: null, refresh: null };
  return {
    access: localStorage.getItem(ACCESS_KEY),
    refresh: localStorage.getItem(REFRESH_KEY),
  };
}

export function setTokens(access: string, refresh: string) {
  if (typeof window === "undefined") return;
  localStorage.setItem(ACCESS_KEY, access);
  localStorage.setItem(REFRESH_KEY, refresh);
}

export function clearTokens() {
  if (typeof window === "undefined") return;
  localStorage.removeItem(ACCESS_KEY);
  localStorage.removeItem(REFRESH_KEY);
}

export function getOfflineQueue(): OfflineMutation[] {
  if (typeof window === "undefined") return [];
  try {
    return JSON.parse(localStorage.getItem(OFFLINE_QUEUE_KEY) || "[]");
  } catch {
    return [];
  }
}

function saveOfflineQueue(items: OfflineMutation[]) {
  if (typeof window === "undefined") return;
  localStorage.setItem(OFFLINE_QUEUE_KEY, JSON.stringify(items));
}

export async function flushOfflineQueue(): Promise<number> {
  const queue = getOfflineQueue();
  if (!queue.length || (typeof navigator !== "undefined" && !navigator.onLine)) return 0;

  const remaining: OfflineMutation[] = [];
  let synced = 0;
  for (const item of queue) {
    try {
      await apiFetch(item.path, {
        method: item.method,
        body: item.body ? JSON.stringify(item.body) : undefined,
        skipOfflineQueue: true,
      });
      synced += 1;
    } catch {
      remaining.push(item);
    }
  }
  saveOfflineQueue(remaining);
  return synced;
}

async function tryRefreshToken(): Promise<boolean> {
  const { refresh } = getTokens();
  if (!refresh) return false;
  try {
    const res = await fetch(`${API_BASE}/auth/refresh`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ refresh_token: refresh }),
    });
    if (!res.ok) return false;
    const data = await res.json();
    setTokens(data.access_token, data.refresh_token);
    return true;
  } catch {
    return false;
  }
}

export async function apiFetch<T = unknown>(
  path: string,
  init: RequestInit & { skipOfflineQueue?: boolean } = {}
): Promise<T> {
  const { access } = getTokens();
  const headers = new Headers(init.headers || {});
  if (!(init.body instanceof FormData) && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }
  if (access) {
    headers.set("Authorization", `Bearer ${access}`);
  }

  const method = (init.method || "GET").toUpperCase();
  const isMutation = ["POST", "PATCH", "PUT", "DELETE"].includes(method);

  if (typeof navigator !== "undefined" && !navigator.onLine && isMutation && !init.skipOfflineQueue) {
    const q = getOfflineQueue();
    let parsedBody: unknown = undefined;
    if (typeof init.body === "string") {
      try {
        parsedBody = JSON.parse(init.body);
      } catch {
        parsedBody = init.body;
      }
    }
    q.push({
      id: `${Date.now()}-${Math.random().toString(36).slice(2)}`,
      path,
      method,
      body: parsedBody,
      createdAt: new Date().toISOString(),
    });
    saveOfflineQueue(q);
    return { offline_queued: true } as T;
  }

  const response = await fetch(`${API_BASE}${path}`, { ...init, headers });

  if (response.status === 401 && access) {
    const refreshed = await tryRefreshToken();
    if (refreshed) {
      const { access: newAccess } = getTokens();
      if (newAccess) headers.set("Authorization", `Bearer ${newAccess}`);
      const retry = await fetch(`${API_BASE}${path}`, { ...init, headers });
      if (!retry.ok) {
        const err = await retry.json().catch(() => ({ detail: retry.statusText }));
        throw new Error(err.detail || "Request failed");
      }
      return retry.json();
    }
    clearTokens();
    throw new Error("Session expired. Please sign in again.");
  }

  if (!response.ok) {
    const err = await response.json().catch(() => ({ detail: response.statusText }));
    throw new Error(err.detail || `API Error (${response.status})`);
  }

  const ct = response.headers.get("content-type") || "";
  if (ct.includes("application/json")) {
    return response.json();
  }
  return response.text() as unknown as T;
}
