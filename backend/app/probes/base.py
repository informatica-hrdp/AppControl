from dataclasses import dataclass, field


@dataclass(slots=True)
class HostContext:
    """Decoupled host connection context with decrypted secret."""

    id: int
    name: str
    host_type: str
    address: str
    port: int | None = None
    username: str | None = None
    auth_type: str = "password"
    secret: str | None = None
    winrm_use_ssl: bool = False
    winrm_transport: str = "ntlm"
    verify_ssl: bool = False


@dataclass(slots=True)
class ProbeResult:
    """Standard result returned by every monitoring probe."""

    status: str  # "up" | "degraded" | "down"
    latency_ms: float | None
    message: str
    metrics: dict = field(default_factory=dict)
