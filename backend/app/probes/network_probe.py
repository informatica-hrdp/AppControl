import asyncio
import platform
import re
import socket
import time

import dns.asyncresolver
import dns.exception

from app.probes.base import HostContext, ProbeResult

_LATENCY_RE = re.compile(r"time[=<]\s*([\d.]+)\s*ms", re.IGNORECASE)


def _target_host(config: dict, host: HostContext | None) -> str:
    return (config.get("target") or (host.address if host else "") or "").strip()


async def run_ping_probe(config: dict, timeout_sec: int, host: HostContext | None) -> ProbeResult:
    """Run an ICMP ping check using the system ping binary."""
    target = _target_host(config, host)
    if not target:
        return ProbeResult(status="down", latency_ms=None, message="Falta IP o hostname destino")

    is_windows = platform.system().lower().startswith("win")
    if is_windows:
        cmd = ["ping", "-n", "1", "-w", str(timeout_sec * 1000), target]
    else:
        cmd = ["ping", "-c", "1", "-W", str(timeout_sec), target]

    started = time.perf_counter()
    try:
        proc = await asyncio.create_subprocess_exec(
            *cmd,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        stdout, stderr = await asyncio.wait_for(proc.communicate(), timeout=timeout_sec + 2)
        elapsed_ms = round((time.perf_counter() - started) * 1000, 1)
    except asyncio.TimeoutError:
        return ProbeResult(status="down", latency_ms=None, message=f"Ping timeout ({timeout_sec}s)")
    except FileNotFoundError:
        return ProbeResult(status="down", latency_ms=None, message="Binario ping no disponible en el contenedor")
    except OSError as exc:
        return ProbeResult(status="down", latency_ms=None, message=f"Error ejecutando ping: {exc}")

    output = stdout.decode(errors="ignore") + "\n" + stderr.decode(errors="ignore")
    if proc.returncode == 0:
        match = _LATENCY_RE.search(output)
        latency = float(match.group(1)) if match else elapsed_ms
        return ProbeResult(status="up", latency_ms=latency, message=f"Ping OK ({latency} ms)")

    detail = output.strip().splitlines()[-1] if output.strip() else f"exit code {proc.returncode}"
    return ProbeResult(status="down", latency_ms=None, message=f"Sin respuesta ICMP: {detail}")


async def run_tcp_probe(config: dict, timeout_sec: int, host: HostContext | None) -> ProbeResult:
    """Verify TCP port reachability and connection latency."""
    target = _target_host(config, host)
    port = int(config.get("port") or (host.port if host and host.port else 0))
    if not target or not port:
        return ProbeResult(status="down", latency_ms=None, message="Falta destino o puerto TCP")

    started = time.perf_counter()
    try:
        conn = asyncio.open_connection(target, port)
        _, writer = await asyncio.wait_for(conn, timeout=timeout_sec)
        latency_ms = round((time.perf_counter() - started) * 1000, 1)
        writer.close()
        await writer.wait_closed()
        return ProbeResult(
            status="up",
            latency_ms=latency_ms,
            message=f"Puerto {target}:{port} abierto ({latency_ms} ms)",
            metrics={"port": port},
        )
    except asyncio.TimeoutError:
        return ProbeResult(status="down", latency_ms=None, message=f"Timeout TCP en {target}:{port}")
    except (OSError, socket.error) as exc:
        return ProbeResult(status="down", latency_ms=None, message=f"Puerto {target}:{port} cerrado/inalcanzable: {exc}")


async def run_dns_probe(config: dict, timeout_sec: int, host: HostContext | None) -> ProbeResult:
    """Resolve a domain name optionally targeting an internal DNS server (e.g. AD DNS)."""
    domain = (config.get("domain") or "").strip()
    if not domain:
        return ProbeResult(status="down", latency_ms=None, message="Falta el dominio a resolver")

    record_type = (config.get("record_type") or "A").upper()
    nameserver = (config.get("nameserver") or (host.address if host else "") or "").strip()

    resolver = dns.asyncresolver.Resolver()
    resolver.lifetime = timeout_sec
    if nameserver:
        resolver.nameservers = [nameserver]

    started = time.perf_counter()
    try:
        answer = await resolver.resolve(domain, record_type)
        latency_ms = round((time.perf_counter() - started) * 1000, 1)
        records = [r.to_text() for r in answer]
        return ProbeResult(
            status="up",
            latency_ms=latency_ms,
            message=f"DNS {domain} ({record_type}) -> {', '.join(records[:3])}",
            metrics={"records": records},
        )
    except dns.exception.DNSException as exc:
        return ProbeResult(status="down", latency_ms=None, message=f"Falla DNS ({domain}): {exc}")
