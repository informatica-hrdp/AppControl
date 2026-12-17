export type Role = "admin" | "operator" | "viewer";
export type HostType = "windows" | "linux" | "docker_local" | "network" | "web";
export type CheckType =
  | "http"
  | "tcp"
  | "ping"
  | "dns"
  | "docker_container"
  | "linux_service"
  | "linux_system"
  | "windows_service"
  | "windows_system";

export interface User {
  id: number;
  username: string;
  email: string;
  role: Role;
  is_active: boolean;
  created_at: string;
}

export interface Host {
  id: number;
  name: string;
  host_type: HostType;
  address: string;
  port: number | null;
  username: string | null;
  auth_type: "password" | "ssh_key" | "none";
  has_secret: boolean;
  winrm_use_ssl: boolean;
  winrm_transport: string;
  verify_ssl: boolean;
  description: string | null;
  status: "up" | "down" | "unknown";
  created_at: string;
}

export interface DiscoveredItem {
  name: string;
  display_name: string;
  state: string;
  suggested_check_type: CheckType;
}

export interface ServiceCheck {
  id: number;
  name: string;
  check_type: CheckType;
  host_id: number | null;
  host_name: string | null;
  parent_check_id: number | null;
  is_host_primary: boolean;
  config: Record<string, unknown>;
  interval_seconds: number;
  timeout_seconds: number;
  failure_threshold: number;
  cooldown_minutes: number;
  enabled: boolean;
  status: "up" | "degraded" | "down" | "unknown" | "paused";
  consecutive_failures: number;
  last_latency_ms: number | null;
  last_message: string | null;
  last_metrics: Record<string, unknown> | null;
  last_checked_at: string | null;
  next_check_at: string | null;
  created_at: string;
}

export interface CheckResultItem {
  id: number;
  check_id: number;
  status: string;
  latency_ms: number | null;
  message: string | null;
  metrics: Record<string, unknown> | null;
  checked_at: string;
}

export interface Incident {
  id: number;
  check_id: number;
  check_name: string | null;
  host_name: string | null;
  status: "open" | "resolved";
  severity: string;
  started_at: string;
  resolved_at: string | null;
  summary: string;
  suppressed_by_parent: boolean;
  acknowledged: boolean;
  acknowledged_by: string | null;
  acknowledged_at: string | null;
}

export interface NotificationSettings {
  telegram_enabled: boolean;
  has_telegram_token: boolean;
  telegram_chat_id: string | null;
  email_enabled: boolean;
  gmail_user: string | null;
  has_gmail_app_password: boolean;
  email_to: string | null;
  updated_at: string;
}

export interface AlertLog {
  id: number;
  incident_id: number | null;
  channel: string;
  event_type: string;
  recipient: string;
  success: boolean;
  detail: string | null;
  sent_at: string;
}

export interface DashboardSummary {
  total_hosts: number;
  hosts_up: number;
  hosts_down: number;
  total_checks: number;
  checks_up: number;
  checks_degraded: number;
  checks_down: number;
  checks_paused: number;
  open_incidents: number;
  avg_latency_ms: number | null;
}
