import asyncio
import json
import re
import time

import httpx

from app.config import settings
from app.probes.base import HostContext, ProbeResult
from app.probes.linux_probe import ssh_exec_sync

_SAFE_CONTAINER_RE = re.compile(r"^[a-zA-Z0-9_.-]+$")


def _proxy_base(host: HostContext | None) -> str:
    if host and host.address and host.address.startswith(("http://", "https://")):
        return host.address.rstrip("/")
    return settings.docker_proxy_url.rstrip("/")


async def _local_docker_inspect(container: str, timeout_sec: int, host: HostContext | None) -> ProbeResult:
    base = _proxy_base(host)
    started = time.perf_counter()
    try:
        async with httpx.AsyncClient(timeout=timeout_sec) as client:
            resp = await client.get(f"{base}/containers/{container}/json")
        latency = round((time.perf_counter() - started) * 1000, 1)
    except httpx.HTTPError as exc:
        return ProbeResult(status="down", latency_ms=None, message=f"Error conectando a Docker Proxy: {exc}")

    if resp.status_code == 404:
        return ProbeResult(status="down", latency_ms=latency, message=f"Contenedor '{container}' no encontrado")
    if resp.status_code >= 400:
        return ProbeResult(status="down", latency_ms=latency, message=f"Docker API HTTP {resp.status_code}")

    data = resp.json()
    return _evaluate_docker_inspect(container, data, latency)


def _evaluate_docker_inspect(container: str, data: dict, latency: float) -> ProbeResult:
    state = data.get("State", {})
    status = state.get("Status", "unknown")
    restarts = data.get("RestartCount", 0)
    oom = state.get("OOMKilled", False)
    health = (state.get("Health") or {}).get("Status")
    metrics = {"docker_status": status, "restarts": restarts, "oom_killed": oom, "health": health}

    if status != "running":
        return ProbeResult(
            status="down",
            latency_ms=latency,
            message=f"Contenedor '{container}' en estado '{status}' (restarts: {restarts})",
            metrics=metrics,
        )
    if health and health == "unhealthy":
        return ProbeResult(
            status="down",
            latency_ms=latency,
            message=f"Contenedor '{container}' running pero UNHEALTHY",
            metrics=metrics,
        )
    if oom:
        return ProbeResult(
            status="degraded",
            latency_ms=latency,
            message=f"Contenedor '{container}' activo, pero registró OOMKilled",
            metrics=metrics,
        )
    return ProbeResult(
        status="up",
        latency_ms=latency,
        message=f"Contenedor '{container}': running" + (f" ({health})" if health else ""),
        metrics=metrics,
    )


async def run_docker_container_probe(config: dict, timeout_sec: int, host: HostContext | None) -> ProbeResult:
    """Monitor a Docker container either locally via socket proxy or remotely over Linux SSH."""
    container = (config.get("container_name") or "").strip()
    if not container or not _SAFE_CONTAINER_RE.match(container):
        return ProbeResult(status="down", latency_ms=None, message="Nombre de contenedor Docker inválido")

    if not host or host.host_type == "docker_local":
        return await _local_docker_inspect(container, timeout_sec, host)

    # Remote Linux server running Docker: inspect over SSH
    started = time.perf_counter()
    try:
        code, out, err = await asyncio.to_thread(
            ssh_exec_sync,
            host,
            f"docker inspect {container}",
            timeout_sec,
        )
        latency = round((time.perf_counter() - started) * 1000, 1)
    except Exception as exc:
        return ProbeResult(status="down", latency_ms=None, message=f"Error SSH consultando Docker en {host.name}: {exc}")

    if code != 0 or not out:
        return ProbeResult(
            status="down",
            latency_ms=latency,
            message=f"Contenedor '{container}' no encontrado o error Docker: {err or out}",
        )

    parsed = json.loads(out)
    data = parsed[0] if isinstance(parsed, list) and parsed else parsed
    return _evaluate_docker_inspect(container, data, latency)


async def test_docker_connection(host: HostContext, timeout_sec: int = 10) -> ProbeResult:
    if host.host_type == "docker_local":
        base = _proxy_base(host)
        started = time.perf_counter()
        try:
            async with httpx.AsyncClient(timeout=timeout_sec) as client:
                resp = await client.get(f"{base}/info")
            latency = round((time.perf_counter() - started) * 1000, 1)
            if resp.status_code == 200:
                info = resp.json()
                return ProbeResult(
                    status="up",
                    latency_ms=latency,
                    message=f"Docker local OK ({info.get('Containers', '?')} contenedores)",
                )
            return ProbeResult(status="down", latency_ms=latency, message=f"Docker Proxy HTTP {resp.status_code}")
        except Exception as exc:
            return ProbeResult(status="down", latency_ms=None, message=f"Error conectando a Docker Proxy: {exc}")

    started = time.perf_counter()
    code, out, err = await asyncio.to_thread(ssh_exec_sync, host, "docker info --format '{{.ServerVersion}}'", timeout_sec)
    latency = round((time.perf_counter() - started) * 1000, 1)
    if code == 0:
        return ProbeResult(status="up", latency_ms=latency, message=f"Docker remoto OK (v{out})")
    return ProbeResult(status="down", latency_ms=latency, message=f"Error Docker remoto: {err or out}")


async def discover_docker_containers(host: HostContext, timeout_sec: int = 10) -> list[dict]:
    """List Docker containers (local proxy or remote SSH) for one-click onboarding."""
    if host.host_type == "docker_local":
        base = _proxy_base(host)
        async with httpx.AsyncClient(timeout=timeout_sec) as client:
            resp = await client.get(f"{base}/containers/json?all=1")
        resp.raise_for_status()
        items = []
        for c in resp.json():
            names = [n.lstrip("/") for n in c.get("Names", [])]
            cname = names[0] if names else c.get("Id", "")[:12]
            items.append(
                {
                    "name": cname,
                    "display_name": f"{cname} ({c.get('Image', '')})",
                    "state": c.get("State", "unknown"),
                    "suggested_check_type": "docker_container",
                }
            )
        return items

    cmd = "docker ps -a --format '{{.Names}}|{{.Image}}|{{.State}}'"
    code, out, err = await asyncio.to_thread(ssh_exec_sync, host, cmd, timeout_sec)
    if code != 0:
        raise RuntimeError(err or "No se pudieron listar contenedores Docker por SSH")
    items = []
    for line in out.splitlines():
        parts = line.split("|", 2)
        if len(parts) == 3:
            cname, image, state = parts
            items.append(
                {
                    "name": cname,
                    "display_name": f"{cname} ({image})",
                    "state": state,
                    "suggested_check_type": "docker_container",
                }
            )
    return items
