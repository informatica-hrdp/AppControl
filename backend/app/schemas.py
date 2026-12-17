from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

RoleType = Literal["admin", "operator", "viewer"]
HostType = Literal["windows", "linux", "docker_local", "network", "web"]
AuthType = Literal["password", "ssh_key", "none"]
CheckType = Literal[
    "http",
    "tcp",
    "ping",
    "dns",
    "docker_container",
    "linux_service",
    "linux_system",
    "windows_service",
    "windows_system",
]


# --- Auth & Users ---
class LoginRequest(BaseModel):
    username: str
    password: str


class ChangePasswordRequest(BaseModel):
    current_password: str
    new_password: str = Field(min_length=6, max_length=128)


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: "UserOut"


class UserCreate(BaseModel):
    username: str = Field(min_length=3, max_length=64)
    email: str = Field(min_length=3, max_length=255, pattern=r"^[^@\s]+@[^@\s]+$")
    password: str = Field(min_length=6, max_length=128)
    role: RoleType = "viewer"


class UserUpdate(BaseModel):
    email: str | None = Field(default=None, min_length=3, max_length=255, pattern=r"^[^@\s]+@[^@\s]+$")
    password: str | None = Field(default=None, min_length=6, max_length=128)
    role: RoleType | None = None
    is_active: bool | None = None


class UserOut(BaseModel):
    id: int
    username: str
    email: str
    role: RoleType
    is_active: bool
    created_at: datetime

    model_config = {"from_attributes": True}


# --- Hosts ---
class HostCreate(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    host_type: HostType
    address: str = Field(min_length=1, max_length=255)
    port: int | None = Field(default=None, ge=1, le=65535)
    username: str | None = None
    auth_type: AuthType = "password"
    secret: str | None = None
    winrm_use_ssl: bool = False
    winrm_transport: str = "ntlm"
    verify_ssl: bool = False
    description: str | None = None


class HostUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=120)
    host_type: HostType | None = None
    address: str | None = None
    port: int | None = Field(default=None, ge=1, le=65535)
    username: str | None = None
    auth_type: AuthType | None = None
    secret: str | None = None  # Only updated when non-empty
    winrm_use_ssl: bool | None = None
    winrm_transport: str | None = None
    verify_ssl: bool | None = None
    description: str | None = None


class HostOut(BaseModel):
    id: int
    name: str
    host_type: str
    address: str
    port: int | None
    username: str | None
    auth_type: str
    has_secret: bool
    winrm_use_ssl: bool
    winrm_transport: str
    verify_ssl: bool
    description: str | None
    status: str
    created_at: datetime


class DiscoveredItem(BaseModel):
    name: str
    display_name: str
    state: str
    suggested_check_type: CheckType


# --- Service Checks ---
class ServiceCheckCreate(BaseModel):
    name: str = Field(min_length=2, max_length=140)
    check_type: CheckType
    host_id: int | None = None
    parent_check_id: int | None = None
    is_host_primary: bool = False
    config: dict = Field(default_factory=dict)
    interval_seconds: int = Field(default=60, ge=10, le=86400)
    timeout_seconds: int = Field(default=10, ge=1, le=120)
    failure_threshold: int = Field(default=2, ge=1, le=10)
    cooldown_minutes: int = Field(default=15, ge=1, le=1440)
    enabled: bool = True


class ServiceCheckUpdate(BaseModel):
    name: str | None = None
    host_id: int | None = None
    parent_check_id: int | None = None
    is_host_primary: bool | None = None
    config: dict | None = None
    interval_seconds: int | None = Field(default=None, ge=10, le=86400)
    timeout_seconds: int | None = Field(default=None, ge=1, le=120)
    failure_threshold: int | None = Field(default=None, ge=1, le=10)
    cooldown_minutes: int | None = Field(default=None, ge=1, le=1440)
    enabled: bool | None = None


class ServiceCheckOut(BaseModel):
    id: int
    name: str
    check_type: str
    host_id: int | None
    host_name: str | None = None
    parent_check_id: int | None
    is_host_primary: bool
    config: dict
    interval_seconds: int
    timeout_seconds: int
    failure_threshold: int
    cooldown_minutes: int
    enabled: bool
    status: str
    consecutive_failures: int
    last_latency_ms: float | None
    last_message: str | None
    last_metrics: dict | None
    last_checked_at: datetime | None
    next_check_at: datetime | None
    created_at: datetime


class CheckResultOut(BaseModel):
    id: int
    check_id: int
    status: str
    latency_ms: float | None
    message: str | None
    metrics: dict | None
    checked_at: datetime

    model_config = {"from_attributes": True}


# --- Incidents & Notifications ---
class IncidentOut(BaseModel):
    id: int
    check_id: int
    check_name: str | None = None
    host_name: str | None = None
    status: str
    severity: str
    started_at: datetime
    resolved_at: datetime | None
    summary: str
    suppressed_by_parent: bool
    acknowledged: bool
    acknowledged_by: str | None
    acknowledged_at: datetime | None


class NotificationSettingsUpdate(BaseModel):
    telegram_enabled: bool
    telegram_bot_token: str | None = None  # keep existing if omitted/None
    telegram_chat_id: str | None = None
    email_enabled: bool
    gmail_user: str | None = None
    gmail_app_password: str | None = None  # keep existing if omitted/None
    email_to: str | None = None


class NotificationSettingsOut(BaseModel):
    telegram_enabled: bool
    has_telegram_token: bool
    telegram_chat_id: str | None
    email_enabled: bool
    gmail_user: str | None
    has_gmail_app_password: bool
    email_to: str | None
    updated_at: datetime


class AlertLogOut(BaseModel):
    id: int
    incident_id: int | None
    channel: str
    event_type: str
    recipient: str
    success: bool
    detail: str | None
    sent_at: datetime

    model_config = {"from_attributes": True}


class DashboardSummary(BaseModel):
    total_hosts: int
    hosts_up: int
    hosts_down: int
    total_checks: int
    checks_up: int
    checks_degraded: int
    checks_down: int
    checks_paused: int
    open_incidents: int
    avg_latency_ms: float | None
