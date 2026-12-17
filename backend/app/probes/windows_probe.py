import asyncio
import json
import re
import time

import winrm

from app.probes.base import HostContext, ProbeResult

_SAFE_WIN_SVC_RE = re.compile(r"^[a-zA-Z0-9_.$-]+$")


def _winrm_exec_ps_sync(host: HostContext, ps_script: str, timeout_sec: int) -> tuple[int, str, str]:
    """Run a read-only PowerShell command over WinRM."""
    if not host.username or not host.secret:
        raise ValueError("El host Windows requiere usuario y contraseña")

    scheme = "https" if host.winrm_use_ssl else "http"
    port = host.port or (5986 if host.winrm_use_ssl else 5985)
    endpoint = f"{scheme}://{host.address}:{port}/wsman"
    cert_validation = "validate" if host.verify_ssl else "ignore"

    session = winrm.Session(
        endpoint,
        auth=(host.username, host.secret),
        transport=host.winrm_transport or "ntlm",
        server_cert_validation=cert_validation,
        operation_timeout_sec=timeout_sec,
        read_timeout_sec=timeout_sec + 5,
    )
    res = session.run_ps(ps_script)
    out = res.std_out.decode("utf-8", errors="ignore").strip()
    err = res.std_err.decode("utf-8", errors="ignore").strip()
    return res.status_code, out, err


async def test_windows_connection(host: HostContext, timeout_sec: int = 12) -> ProbeResult:
    started = time.perf_counter()
    try:
        code, out, err = await asyncio.to_thread(
            _winrm_exec_ps_sync,
            host,
            "$env:COMPUTERNAME + ' / ' + (Get-CimInstance Win32_OperatingSystem).Caption",
            timeout_sec,
        )
        latency = round((time.perf_counter() - started) * 1000, 1)
        if code == 0:
            return ProbeResult(status="up", latency_ms=latency, message=f"WinRM OK: {out}")
        return ProbeResult(status="down", latency_ms=latency, message=f"Error WinRM ({code}): {err or out}")
    except Exception as exc:
        return ProbeResult(status="down", latency_ms=None, message=f"No se pudo conectar por WinRM: {exc}")


async def run_windows_service_probe(config: dict, timeout_sec: int, host: HostContext | None) -> ProbeResult:
    """Verify a Windows Service status via WinRM."""
    if not host:
        return ProbeResult(status="down", latency_ms=None, message="Falta el servidor Windows asociado")

    service_name = (config.get("service_name") or "").strip()
    if not service_name or not _SAFE_WIN_SVC_RE.match(service_name):
        return ProbeResult(status="down", latency_ms=None, message="Nombre de servicio Windows inválido")

    ps = (
        f"$s = Get-Service -Name '{service_name}' -ErrorAction Stop; "
        "@{name=$s.Name; status=$s.Status.ToString(); display=$s.DisplayName} | ConvertTo-Json -Compress"
    )
    started = time.perf_counter()
    try:
        code, out, err = await asyncio.to_thread(_winrm_exec_ps_sync, host, ps, timeout_sec)
        latency = round((time.perf_counter() - started) * 1000, 1)
    except Exception as exc:
        return ProbeResult(status="down", latency_ms=None, message=f"Error WinRM en {host.name}: {exc}")

    if code != 0 or not out:
        return ProbeResult(status="down", latency_ms=latency, message=f"Servicio {service_name} error: {err or out}")

    data = json.loads(out)
    state = data.get("status", "Unknown")
    if state.lower() == "running":
        return ProbeResult(
            status="up",
            latency_ms=latency,
            message=f"Servicio {service_name}: Running",
            metrics={"state": state},
        )
    return ProbeResult(
        status="down",
        latency_ms=latency,
        message=f"Servicio {service_name} detenido ({state})",
        metrics={"state": state},
    )


async def run_windows_system_probe(config: dict, timeout_sec: int, host: HostContext | None) -> ProbeResult:
    """Collect CPU %, RAM %, and Drive usage % on a Windows Server via WinRM."""
    if not host:
        return ProbeResult(status="down", latency_ms=None, message="Falta el servidor Windows asociado")

    drive = (config.get("drive") or "C:").strip().upper()
    if not re.match(r"^[A-Z]:$", drive):
        drive = "C:"

    max_cpu = float(config.get("max_cpu_pct", 90))
    max_ram = float(config.get("max_ram_pct", 90))
    max_disk = float(config.get("max_disk_pct", 90))

    ps = (
        "$os = Get-CimInstance Win32_OperatingSystem; "
        "$perf = Get-CimInstance Win32_PerfFormattedData_PerfOS_Processor -Filter \"Name='_Total'\" -ErrorAction SilentlyContinue; "
        "$cpu = if ($perf) { $perf.PercentProcessorTime } else { (Get-CimInstance Win32_Processor | Measure-Object -Property LoadPercentage -Average).Average }; "
        "$ram = [math]::Round((($os.TotalVisibleMemorySize - $os.FreePhysicalMemory) * 100) / $os.TotalVisibleMemorySize, 1); "
        f"$d = Get-CimInstance Win32_LogicalDisk -Filter \"DeviceID='{drive}'\"; "
        "$disk = if ($d -and $d.Size -gt 0) { [math]::Round((($d.Size - $d.FreeSpace) * 100) / $d.Size, 1) } else { 0 }; "
        "@{cpu_pct=[math]::Round($cpu,1); ram_pct=$ram; disk_pct=$disk} | ConvertTo-Json -Compress"
    )
    started = time.perf_counter()
    try:
        code, out, err = await asyncio.to_thread(_winrm_exec_ps_sync, host, ps, timeout_sec)
        latency = round((time.perf_counter() - started) * 1000, 1)
    except Exception as exc:
        return ProbeResult(status="down", latency_ms=None, message=f"Error WinRM en {host.name}: {exc}")

    if code != 0 or not out:
        return ProbeResult(status="down", latency_ms=latency, message=f"Error leyendo métricas Windows: {err or out}")

    metrics = json.loads(out)
    cpu = float(metrics.get("cpu_pct", 0))
    ram = float(metrics.get("ram_pct", 0))
    disk = float(metrics.get("disk_pct", 0))

    breaches = []
    if cpu > max_cpu:
        breaches.append(f"CPU {cpu}% > {max_cpu}%")
    if ram > max_ram:
        breaches.append(f"RAM {ram}% > {max_ram}%")
    if disk > max_disk:
        breaches.append(f"Disco {drive} {disk}% > {max_disk}%")

    summary = f"CPU {cpu}% | RAM {ram}% | Disco {drive} {disk}%"
    if breaches:
        return ProbeResult(
            status="degraded",
            latency_ms=latency,
            message=f"Umbral superado: {', '.join(breaches)}",
            metrics=metrics,
        )
    return ProbeResult(status="up", latency_ms=latency, message=summary, metrics=metrics)


async def discover_windows_services(host: HostContext, timeout_sec: int = 15) -> list[dict]:
    """List Windows Services via WinRM for quick onboarding."""
    ps = (
        "Get-Service | Sort-Object Status, DisplayName | "
        "Select-Object -First 120 Name, DisplayName, @{Name='State';Expression={$_.Status.ToString()}} | "
        "ConvertTo-Json -Compress"
    )
    code, out, err = await asyncio.to_thread(_winrm_exec_ps_sync, host, ps, timeout_sec)
    if code != 0:
        raise RuntimeError(err or "No se pudieron listar servicios de Windows")

    rows = json.loads(out) if out else []
    if isinstance(rows, dict):
        rows = [rows]
    return [
        {
            "name": row["Name"],
            "display_name": f"{row['DisplayName']} ({row['Name']})",
            "state": row["State"],
            "suggested_check_type": "windows_service",
        }
        for row in rows
    ]
