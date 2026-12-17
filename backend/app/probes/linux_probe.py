import asyncio
import io
import json
import re
import time

import paramiko

from app.probes.base import HostContext, ProbeResult

_SAFE_UNIT_RE = re.compile(r"^[a-zA-Z0-9_.@:-]+$")


def ssh_exec_sync(host: HostContext, command: str, timeout_sec: int) -> tuple[int, str, str]:
    """Execute a single read-only command over SSH and return (exit_code, stdout, stderr)."""
    if not host.username:
        raise ValueError("El host Linux no tiene usuario SSH configurado")

    client = paramiko.SSHClient()
    client.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    connect_kwargs: dict = {
        "hostname": host.address,
        "port": host.port or 22,
        "username": host.username,
        "timeout": timeout_sec,
        "banner_timeout": timeout_sec,
        "auth_timeout": timeout_sec,
    }
    if host.auth_type == "ssh_key":
        if not host.secret:
            raise ValueError("Falta la llave privada SSH")
        key_file = io.StringIO(host.secret)
        pkey = None
        for loader in (paramiko.RSAKey, paramiko.Ed25519Key, paramiko.ECDSAKey):
            key_file.seek(0)
            try:
                pkey = loader.from_private_key(key_file)
                break
            except paramiko.SSHException:
                continue
        if pkey is None:
            raise ValueError("Formato de llave privada SSH no soportado")
        connect_kwargs["pkey"] = pkey
    else:
        connect_kwargs["password"] = host.secret or ""

    try:
        client.connect(**connect_kwargs)
        _, stdout, stderr = client.exec_command(command, timeout=timeout_sec)
        exit_code = stdout.channel.recv_exit_status()
        out = stdout.read().decode("utf-8", errors="ignore").strip()
        err = stderr.read().decode("utf-8", errors="ignore").strip()
        return exit_code, out, err
    finally:
        client.close()


async def test_linux_connection(host: HostContext, timeout_sec: int = 10) -> ProbeResult:
    started = time.perf_counter()
    try:
        code, out, err = await asyncio.to_thread(ssh_exec_sync, host, "hostname && uname -sr", timeout_sec)
        latency = round((time.perf_counter() - started) * 1000, 1)
        if code == 0:
            return ProbeResult(status="up", latency_ms=latency, message=f"SSH OK: {out.replace(chr(10), ' / ')}")
        return ProbeResult(status="down", latency_ms=latency, message=f"Error SSH ({code}): {err or out}")
    except Exception as exc:
        return ProbeResult(status="down", latency_ms=None, message=f"No se pudo conectar por SSH: {exc}")


async def run_linux_service_probe(config: dict, timeout_sec: int, host: HostContext | None) -> ProbeResult:
    """Verify that a systemd unit is active on a Linux host via SSH."""
    if not host:
        return ProbeResult(status="down", latency_ms=None, message="Falta el servidor Linux asociado")

    service_name = (config.get("service_name") or "").strip()
    if not service_name or not _SAFE_UNIT_RE.match(service_name):
        return ProbeResult(status="down", latency_ms=None, message="Nombre de servicio Linux inválido")

    started = time.perf_counter()
    cmd = f"systemctl is-active {service_name}"
    try:
        code, out, err = await asyncio.to_thread(ssh_exec_sync, host, cmd, timeout_sec)
        latency = round((time.perf_counter() - started) * 1000, 1)
    except Exception as exc:
        return ProbeResult(status="down", latency_ms=None, message=f"Error SSH en {host.name}: {exc}")

    state = out.strip().splitlines()[0] if out.strip() else "unknown"
    if code == 0 and state == "active":
        return ProbeResult(status="up", latency_ms=latency, message=f"Servicio {service_name}: active", metrics={"state": state})
    return ProbeResult(
        status="down",
        latency_ms=latency,
        message=f"Servicio {service_name} caído (estado: {err or state})",
        metrics={"state": state},
    )


async def run_linux_system_probe(config: dict, timeout_sec: int, host: HostContext | None) -> ProbeResult:
    """Collect CPU %, RAM %, and Disk % on a Linux host via SSH and evaluate thresholds."""
    if not host:
        return ProbeResult(status="down", latency_ms=None, message="Falta el servidor Linux asociado")

    mount_point = (config.get("disk_path") or "/").strip()
    if not re.match(r"^/[a-zA-Z0-9_./-]*$", mount_point):
        mount_point = "/"

    max_cpu = float(config.get("max_cpu_pct", 90))
    max_ram = float(config.get("max_ram_pct", 90))
    max_disk = float(config.get("max_disk_pct", 90))

    script = (
        "python3 -c 'import shutil,time,json; "
        "u=shutil.disk_usage(\"" + mount_point + "\"); "
        "disk=round(u.used*100/u.total,1); "
        "f=open(\"/proc/stat\"); a=list(map(int,f.readline().split()[1:])); f.close(); time.sleep(0.3); "
        "f=open(\"/proc/stat\"); b=list(map(int,f.readline().split()[1:])); f.close(); "
        "i1=a[3]+a[4]; i2=b[3]+b[4]; t1=sum(a); t2=sum(b); "
        "cpu=round(max(0.0,min(100.0,(1-(i2-i1)/max(1,t2-t1))*100)),1); "
        "meminfo={k:int(v.split()[0]) for k,v in (line.split(\":\") for line in open(\"/proc/meminfo\") if \":\" in line)}; "
        "ram=round((meminfo[\"MemTotal\"]-meminfo.get(\"MemAvailable\",meminfo[\"MemFree\"]))*100/meminfo[\"MemTotal\"],1); "
        "print(json.dumps({\"cpu_pct\":cpu,\"ram_pct\":ram,\"disk_pct\":disk}))' 2>/dev/null || "
        "sh -c 'DISK=$(df -P " + mount_point + " | awk \"NR==2{gsub(/%/,\\\"\\\");print \\$5}\"); "
        "RAM=$(free | awk \"/Mem:/{printf \\\"%.1f\\\", \\$3*100/\\$2}\"); "
        "CORES=$(nproc 2>/dev/null || echo 1); "
        "CPU=$(awk -v c=\"$CORES\" \"{v=\\$1*100/c; if(v>100)v=100; printf \\\"%.1f\\\", v}\" /proc/loadavg); "
        "echo \"{\\\"cpu_pct\\\":$CPU,\\\"ram_pct\\\":$RAM,\\\"disk_pct\\\":$DISK}\"'"
    )

    started = time.perf_counter()
    try:
        code, out, err = await asyncio.to_thread(ssh_exec_sync, host, script, timeout_sec)
        latency = round((time.perf_counter() - started) * 1000, 1)
    except Exception as exc:
        return ProbeResult(status="down", latency_ms=None, message=f"Error SSH en {host.name}: {exc}")

    if code != 0 or not out:
        return ProbeResult(status="down", latency_ms=latency, message=f"No se pudieron leer métricas Linux: {err or out}")

    try:
        metrics = json.loads(out.splitlines()[-1])
    except json.JSONDecodeError:
        return ProbeResult(status="down", latency_ms=latency, message=f"Respuesta de métricas inválida: {out}")

    cpu = float(metrics.get("cpu_pct", 0))
    ram = float(metrics.get("ram_pct", 0))
    disk = float(metrics.get("disk_pct", 0))

    breaches = []
    if cpu > max_cpu:
        breaches.append(f"CPU {cpu}% > {max_cpu}%")
    if ram > max_ram:
        breaches.append(f"RAM {ram}% > {max_ram}%")
    if disk > max_disk:
        breaches.append(f"Disco {mount_point} {disk}% > {max_disk}%")

    summary = f"CPU {cpu}% | RAM {ram}% | Disco {mount_point} {disk}%"
    if breaches:
        return ProbeResult(
            status="degraded",
            latency_ms=latency,
            message=f"Umbral superado: {', '.join(breaches)}",
            metrics=metrics,
        )
    return ProbeResult(status="up", latency_ms=latency, message=summary, metrics=metrics)


async def discover_linux_services(host: HostContext, timeout_sec: int = 12) -> list[dict]:
    """List systemd services on a Linux host for one-click onboarding."""
    cmd = "systemctl list-units --type=service --all --no-pager --plain --no-legend"
    code, out, err = await asyncio.to_thread(ssh_exec_sync, host, cmd, timeout_sec)
    if code != 0:
        raise RuntimeError(err or "No se pudo listar unidades systemd")

    items = []
    for line in out.splitlines()[:80]:
        parts = line.split(None, 4)
        if len(parts) >= 4:
            unit = parts[0]
            active = parts[2]
            desc = parts[4] if len(parts) > 4 else unit
            items.append(
                {
                    "name": unit,
                    "display_name": f"{unit} — {desc[:60]}",
                    "state": active,
                    "suggested_check_type": "linux_service",
                }
            )
    return items
