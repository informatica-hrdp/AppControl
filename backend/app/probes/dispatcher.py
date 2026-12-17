from collections.abc import Awaitable, Callable

from app.probes.base import HostContext, ProbeResult
from app.probes.docker_probe import run_docker_container_probe
from app.probes.http_probe import run_http_probe
from app.probes.linux_probe import run_linux_service_probe, run_linux_system_probe
from app.probes.network_probe import run_dns_probe, run_ping_probe, run_tcp_probe
from app.probes.windows_probe import run_windows_service_probe, run_windows_system_probe

ProbeHandler = Callable[[dict, int, HostContext | None], Awaitable[ProbeResult]]

PROBE_REGISTRY: dict[str, ProbeHandler] = {
    "http": run_http_probe,
    "tcp": run_tcp_probe,
    "ping": run_ping_probe,
    "dns": run_dns_probe,
    "docker_container": run_docker_container_probe,
    "linux_service": run_linux_service_probe,
    "linux_system": run_linux_system_probe,
    "windows_service": run_windows_service_probe,
    "windows_system": run_windows_system_probe,
}


async def execute_check(
    check_type: str,
    config: dict,
    timeout_seconds: int,
    host_ctx: HostContext | None,
) -> ProbeResult:
    """Dispatch a monitoring check to its corresponding probe handler."""
    handler = PROBE_REGISTRY.get(check_type)
    if not handler:
        return ProbeResult(status="down", latency_ms=None, message=f"Tipo de chequeo desconocido: {check_type}")
    try:
        return await handler(config or {}, timeout_seconds, host_ctx)
    except Exception as exc:
        return ProbeResult(status="down", latency_ms=None, message=f"Error inesperado ejecutando chequeo: {exc}")
