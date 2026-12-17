from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.deps import get_current_user, require_roles
from app.models import Host, Incident, ServiceCheck, User
from app.schemas import IncidentOut

router = APIRouter(prefix="/api/incidents", tags=["incidents"])


@router.get("", response_model=list[IncidentOut])
async def list_incidents(
    status_filter: str | None = Query(default=None, alias="status"),
    limit: int = Query(default=100, ge=1, le=500),
    _: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    stmt = select(Incident).order_by(Incident.started_at.desc()).limit(limit)
    if status_filter in ("open", "resolved"):
        stmt = stmt.where(Incident.status == status_filter)
    incidents = list((await db.execute(stmt)).scalars().all())

    checks = {c.id: c for c in (await db.execute(select(ServiceCheck))).scalars().all()}
    hosts = {h.id: h.name for h in (await db.execute(select(Host))).scalars().all()}

    out = []
    for inc in incidents:
        chk = checks.get(inc.check_id)
        out.append(
            IncidentOut(
                id=inc.id,
                check_id=inc.check_id,
                check_name=chk.name if chk else None,
                host_name=hosts.get(chk.host_id) if chk and chk.host_id else None,
                status=inc.status,
                severity=inc.severity,
                started_at=inc.started_at,
                resolved_at=inc.resolved_at,
                summary=inc.summary,
                suppressed_by_parent=inc.suppressed_by_parent,
                acknowledged=inc.acknowledged,
                acknowledged_by=inc.acknowledged_by,
                acknowledged_at=inc.acknowledged_at,
            )
        )
    return out


@router.post("/{incident_id}/ack", response_model=IncidentOut)
async def acknowledge_incident(
    incident_id: int,
    user: User = Depends(require_roles("admin", "operator")),
    db: AsyncSession = Depends(get_db),
):
    inc = await db.get(Incident, incident_id)
    if not inc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Incidente no encontrado")
    inc.acknowledged = True
    inc.acknowledged_by = user.username
    inc.acknowledged_at = datetime.now(timezone.utc)
    await db.commit()
    await db.refresh(inc)

    chk = await db.get(ServiceCheck, inc.check_id)
    host = await db.get(Host, chk.host_id) if chk and chk.host_id else None
    return IncidentOut(
        id=inc.id,
        check_id=inc.check_id,
        check_name=chk.name if chk else None,
        host_name=host.name if host else None,
        status=inc.status,
        severity=inc.severity,
        started_at=inc.started_at,
        resolved_at=inc.resolved_at,
        summary=inc.summary,
        suppressed_by_parent=inc.suppressed_by_parent,
        acknowledged=inc.acknowledged,
        acknowledged_by=inc.acknowledged_by,
        acknowledged_at=inc.acknowledged_at,
    )
