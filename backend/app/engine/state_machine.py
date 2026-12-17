from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import CheckResult, Host, Incident, ServiceCheck
from app.notifiers.manager import dispatch_alert
from app.probes.base import HostContext, ProbeResult
from app.probes.dispatcher import execute_check
from app.security import decrypt_secret


def _as_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt


def build_host_context(host: Host | None) -> HostContext | None:
    if not host:
        return None
    return HostContext(
        id=host.id,
        name=host.name,
        host_type=host.host_type,
        address=host.address,
        port=host.port,
        username=host.username,
        auth_type=host.auth_type,
        secret=decrypt_secret(host.encrypted_secret),
        winrm_use_ssl=host.winrm_use_ssl,
        winrm_transport=host.winrm_transport,
        verify_ssl=host.verify_ssl,
    )


async def _is_parent_down(db: AsyncSession, check: ServiceCheck, host: Host | None) -> bool:
    if check.parent_check_id:
        parent = await db.get(ServiceCheck, check.parent_check_id)
        if parent and parent.status == "down":
            return True
    if check.parent_check_id and not check.is_host_primary and host and host.status == "down":
        return True
    return False


def _format_duration(started_at: datetime, ended_at: datetime) -> str:
    seconds = max(0, int((ended_at - _as_utc(started_at)).total_seconds()))
    mins, secs = divmod(seconds, 60)
    hours, mins = divmod(mins, 60)
    if hours:
        return f"{hours}h {mins}m {secs}s"
    if mins:
        return f"{mins}m {secs}s"
    return f"{secs}s"


async def run_and_record_check(db: AsyncSession, check: ServiceCheck) -> ProbeResult:
    """Execute a check, update state machine, manage incidents, and dispatch alerts."""
    host = await db.get(Host, check.host_id) if check.host_id else None
    host_ctx = build_host_context(host)
    result = await execute_check(check.check_type, check.config or {}, check.timeout_seconds, host_ctx)

    now = datetime.now(timezone.utc)
    check.last_checked_at = now
    check.next_check_at = now + timedelta(seconds=check.interval_seconds)
    check.last_latency_ms = result.latency_ms
    check.last_message = result.message
    check.last_metrics = result.metrics

    db.add(
        CheckResult(
            check_id=check.id,
            status=result.status,
            latency_ms=result.latency_ms,
            message=result.message,
            metrics=result.metrics,
            checked_at=now,
        )
    )

    if check.is_host_primary and host:
        host.status = "up" if result.status in ("up", "degraded") else "down"

    host_label = host.name if host else "Sin host"
    previous_status = check.status

    if result.status == "down":
        check.consecutive_failures += 1
        if check.consecutive_failures >= check.failure_threshold:
            check.status = "down"
            open_res = await db.execute(
                select(Incident).where(Incident.check_id == check.id, Incident.status == "open")
            )
            open_incident = open_res.scalar_one_or_none()
            suppressed = await _is_parent_down(db, check, host)

            if not open_incident:
                incident = Incident(
                    check_id=check.id,
                    status="open",
                    severity="critical",
                    started_at=now,
                    summary=result.message,
                    suppressed_by_parent=suppressed,
                )
                db.add(incident)
                await db.flush()

                last_alert = _as_utc(check.last_alert_at)
                cooldown_ok = not last_alert or (now - last_alert) >= timedelta(minutes=check.cooldown_minutes)
                if not suppressed and cooldown_ok:
                    check.last_alert_at = now
                    await dispatch_alert(
                        db,
                        incident_id=incident.id,
                        event_type="down",
                        title=f"CAÍDA: {check.name}",
                        detail=(
                            f"Host: {host_label}\n"
                            f"Tipo: {check.check_type}\n"
                            f"Detalle: {result.message}\n"
                            f"Hora (UTC): {now.strftime('%Y-%m-%d %H:%M:%S')}"
                        ),
                    )

    elif result.status == "degraded":
        check.consecutive_failures = 0
        check.status = "degraded"
        if previous_status not in ("degraded", "down"):
            incident = Incident(
                check_id=check.id,
                status="open",
                severity="warning",
                started_at=now,
                summary=result.message,
                suppressed_by_parent=False,
            )
            db.add(incident)
            await db.flush()
            last_alert = _as_utc(check.last_alert_at)
            cooldown_ok = not last_alert or (now - last_alert) >= timedelta(minutes=check.cooldown_minutes)
            if cooldown_ok:
                check.last_alert_at = now
                await dispatch_alert(
                    db,
                    incident_id=incident.id,
                    event_type="degraded",
                    title=f"ADVERTENCIA: {check.name}",
                    detail=f"Host: {host_label}\nTipo: {check.check_type}\nDetalle: {result.message}",
                )

    else:
        # Probe returned UP
        was_unhealthy = previous_status in ("down", "degraded")
        check.consecutive_failures = 0
        check.status = "up"

        open_res = await db.execute(
            select(Incident).where(Incident.check_id == check.id, Incident.status == "open")
        )
        open_incidents = list(open_res.scalars().all())
        for inc in open_incidents:
            inc.status = "resolved"
            inc.resolved_at = now
            if was_unhealthy and not inc.suppressed_by_parent:
                downtime = _format_duration(inc.started_at, now)
                await dispatch_alert(
                    db,
                    incident_id=inc.id,
                    event_type="recovered",
                    title=f"RECUPERADO: {check.name}",
                    detail=(
                        f"Host: {host_label}\n"
                        f"Tiempo afectado: {downtime}\n"
                        f"Estado: {result.message}"
                    ),
                )

    await db.commit()
    return result
