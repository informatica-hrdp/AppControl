import type {
  AlertLog,
  CheckResultItem,
  DashboardSummary,
  DiscoveredItem,
  Host,
  Incident,
  NotificationSettings,
  ServiceCheck,
  User,
} from "./types";

const BASE_URL = process.env.NEXT_PUBLIC_API_URL || "/api-proxy";
const TOKEN_KEY = "appcontrol_token";

export function getToken(): string | null {
  if (typeof window === "undefined") return null;
  return localStorage.getItem(TOKEN_KEY);
}

export function setToken(token: string): void {
  if (typeof window !== "undefined") {
    localStorage.setItem(TOKEN_KEY, token);
  }
}

export function clearToken(): void {
  if (typeof window !== "undefined") {
    localStorage.removeItem(TOKEN_KEY);
  }
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const token = getToken();
  const headers = new Headers(init.headers);
  if (!headers.has("Content-Type") && init.body) {
    headers.set("Content-Type", "application/json");
  }
  if (token) {
    headers.set("Authorization", `Bearer ${token}`);
  }

  const res = await fetch(`${BASE_URL}${path}`, {
    ...init,
    headers,
    cache: "no-store",
  });

  if (res.status === 401) {
    clearToken();
    if (typeof window !== "undefined" && !window.location.pathname.startsWith("/login")) {
      window.location.href = "/login";
    }
    throw new Error("Sesión expirada o no autenticada");
  }

  if (res.status === 204) {
    return undefined as T;
  }

  const text = await res.text();
  const data = text ? JSON.parse(text) : null;
  if (!res.ok) {
    throw new Error(data?.detail || `Error HTTP ${res.status}`);
  }
  return data as T;
}

export const api = {
  login: (username: string, password: string) =>
    request<{ access_token: string; user: User }>("/api/auth/login", {
      method: "POST",
      body: JSON.stringify({ username, password }),
    }),
  me: () => request<User>("/api/auth/me"),
  changePassword: (current_password: string, new_password: string) =>
    request<{ message: string }>("/api/auth/change-password", {
      method: "POST",
      body: JSON.stringify({ current_password, new_password }),
    }),
  summary: () => request<DashboardSummary>("/api/dashboard/summary"),

  listHosts: () => request<Host[]>("/api/hosts"),
  createHost: (payload: Record<string, unknown>) =>
    request<Host>("/api/hosts", { method: "POST", body: JSON.stringify(payload) }),
  updateHost: (id: number, payload: Record<string, unknown>) =>
    request<Host>(`/api/hosts/${id}`, { method: "PATCH", body: JSON.stringify(payload) }),
  deleteHost: (id: number) => request<void>(`/api/hosts/${id}`, { method: "DELETE" }),
  testHost: (id: number) =>
    request<{ status: string; latency_ms: number | null; message: string }>(`/api/hosts/${id}/test`, {
      method: "POST",
    }),
  discoverHost: (id: number, kind?: string) =>
    request<DiscoveredItem[]>(`/api/hosts/${id}/discover${kind ? `?kind=${kind}` : ""}`),

  listChecks: () => request<ServiceCheck[]>("/api/checks"),
  createCheck: (payload: Record<string, unknown>) =>
    request<ServiceCheck>("/api/checks", { method: "POST", body: JSON.stringify(payload) }),
  updateCheck: (id: number, payload: Record<string, unknown>) =>
    request<ServiceCheck>(`/api/checks/${id}`, { method: "PATCH", body: JSON.stringify(payload) }),
  deleteCheck: (id: number) => request<void>(`/api/checks/${id}`, { method: "DELETE" }),
  toggleCheck: (id: number) => request<ServiceCheck>(`/api/checks/${id}/toggle`, { method: "POST" }),
  runCheck: (id: number) => request<ServiceCheck>(`/api/checks/${id}/run`, { method: "POST" }),
  getCheckResults: (id: number, limit = 30) =>
    request<CheckResultItem[]>(`/api/checks/${id}/results?limit=${limit}`),

  listIncidents: (status?: string) =>
    request<Incident[]>(`/api/incidents${status ? `?status=${status}` : ""}`),
  ackIncident: (id: number) => request<Incident>(`/api/incidents/${id}/ack`, { method: "POST" }),

  getNotificationConfig: () => request<NotificationSettings>("/api/notifications/config"),
  updateNotificationConfig: (payload: Record<string, unknown>) =>
    request<NotificationSettings>("/api/notifications/config", {
      method: "PUT",
      body: JSON.stringify(payload),
    }),
  testNotifications: () => request<AlertLog[]>("/api/notifications/test", { method: "POST" }),
  listAlertLogs: () => request<AlertLog[]>("/api/notifications/logs"),

  listUsers: () => request<User[]>("/api/users"),
  createUser: (payload: Record<string, unknown>) =>
    request<User>("/api/users", { method: "POST", body: JSON.stringify(payload) }),
  updateUser: (id: number, payload: Record<string, unknown>) =>
    request<User>(`/api/users/${id}`, { method: "PATCH", body: JSON.stringify(payload) }),
  deleteUser: (id: number) => request<void>(`/api/users/${id}`, { method: "DELETE" }),
};
