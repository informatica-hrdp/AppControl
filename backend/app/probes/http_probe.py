from datetime import datetime, timezone
import socket
import ssl
import time
from urllib.parse import urlparse

import httpx

from app.probes.base import HostContext, ProbeResult


def _get_ssl_expiry_days(hostname: str, port: int, timeout: int) -> int | None:
    """Inspect TLS certificate expiration in days for an HTTPS endpoint."""
    try:
        ctx = ssl.create_default_context()
        with socket.create_connection((hostname, port), timeout=timeout) as sock:
            with ctx.wrap_socket(sock, server_hostname=hostname) as ssock:
                cert = ssock.getpeercert()
        if not cert or "notAfter" not in cert:
            return None
        expires = datetime.strptime(cert["notAfter"], "%b %d %H:%M:%S %Y %Z").replace(tzinfo=timezone.utc)
        return (expires - datetime.now(timezone.utc)).days
    except Exception:
        return None


async def run_http_probe(config: dict, timeout_sec: int, host: HostContext | None) -> ProbeResult:
    """Check an HTTP/HTTPS URL for status code, latency, optional keyword, and SSL expiry."""
    url = config.get("url")
    if not url and host:
        url = host.address
    if not url:
        return ProbeResult(status="down", latency_ms=None, message="Falta configurar la URL")

    if not url.startswith(("http://", "https://")):
        url = f"http://{url}"

    expected_status = int(config.get("expected_status", 200))
    verify_ssl = bool(config.get("verify_ssl", host.verify_ssl if host else False))
    keyword = (config.get("keyword") or "").strip()
    ssl_warn_days = int(config.get("ssl_warn_days", 14))

    started = time.perf_counter()
    try:
        async with httpx.AsyncClient(verify=verify_ssl, follow_redirects=True, timeout=timeout_sec) as client:
            resp = await client.get(url)
        latency_ms = round((time.perf_counter() - started) * 1000, 1)
    except httpx.TimeoutException:
        return ProbeResult(status="down", latency_ms=None, message=f"Timeout después de {timeout_sec}s")
    except httpx.HTTPError as exc:
        return ProbeResult(status="down", latency_ms=None, message=f"Error de conexión HTTP: {exc}")

    metrics: dict = {"status_code": resp.status_code}

    if resp.status_code != expected_status:
        return ProbeResult(
            status="down",
            latency_ms=latency_ms,
            message=f"HTTP {resp.status_code} (se esperaba {expected_status})",
            metrics=metrics,
        )

    if keyword and keyword not in resp.text:
        return ProbeResult(
            status="down",
            latency_ms=latency_ms,
            message=f"HTTP {resp.status_code}, pero no contiene '{keyword}'",
            metrics=metrics,
        )

    parsed = urlparse(url)
    if parsed.scheme == "https" and verify_ssl:
        days_left = _get_ssl_expiry_days(parsed.hostname or "", parsed.port or 443, timeout_sec)
        if days_left is not None:
            metrics["ssl_days_left"] = days_left
            if days_left <= 0:
                return ProbeResult(
                    status="down",
                    latency_ms=latency_ms,
                    message="Certificado SSL vencido",
                    metrics=metrics,
                )
            if days_left <= ssl_warn_days:
                return ProbeResult(
                    status="degraded",
                    latency_ms=latency_ms,
                    message=f"HTTP {resp.status_code} OK, pero SSL vence en {days_left} días",
                    metrics=metrics,
                )

    return ProbeResult(
        status="up",
        latency_ms=latency_ms,
        message=f"HTTP {resp.status_code} OK ({latency_ms} ms)",
        metrics=metrics,
    )
