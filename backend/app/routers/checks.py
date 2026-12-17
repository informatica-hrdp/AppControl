from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.deps import get_current_user, require_roles
from app.engine.state_machine import run_and_record_check
from app.models import CheckResult, Host, ServiceCheck, User
from app.schemas import CheckResultOut, ServiceCheckCreate, ServiceCheckOut, ServiceCheckUpdate

router = APIRouter(prefix="/api/checks", tags=["checks"])


async def _to_check_out(db: AsyncSession, c: ServiceCheck, host_names: dict[int, str] | None = None) -> ServiceCheckOut:
    host_name = None
    if c.host_id:
        if host_names is not None:
            host_name = host_names.get(c.host_id)
        else:
            host = await db.get(Host, c.host_id)
            host_name = host.name if host else None
    return ServiceCheckOut(
        id=c.id,
        name=c.name,
        check_type=c.check_type,
        host_id=c.host_id,
        host_name=host_name,
        parent_check_id=c.parent_check_id,
        is_host_primary=c.is_host_primary,
        config=c.config or {},
        interval_seconds=c.interval_seconds,
        timeout_seconds=c.timeout_seconds,
        failure_threshold=c.failure_threshold,
        cooldown_minutes=c.cooldown_minutes,
        enabled=c.enabled,
        status=c.status,
        consecutive_failures=c.consecutive_failures,
        last_latency_ms=c.last_latency_ms,
        last_message=c.last_message,
        last_metrics=c.last_metrics,
        last_checked_at=c.last_checked_at,
        next_check_at=c.next_check_at,
        created_at=c.created_at,
    )


async def _recompute_host_status(db: AsyncSession, host_id: int | None) -> None:
    """Recompute a host status from its enabled primary check (unknown if there is none)."""
    if host_id is None:
        return
    host = await db.get(Host, host_id)
    if not host:
        return
    primary = (
        await db.execute(
            select(ServiceCheck)
            .where(
                ServiceCheck.host_id == host_id,
                ServiceCheck.is_host_primary.is_(True),
                ServiceCheck.enabled.is_(True),
            )
            .order_by(ServiceCheck.id.asc())
        )
    ).scalars().first()
    if primary is None or primary.status == "unknown":
        host.status = "unknown"
    elif primary.status == "down":
        host.status = "down"
    elif primary.status in ("up", "degraded"):
        host.status = "up"
    else:
        host.status = "unknown"


@router.get("", response_model=list[ServiceCheckOut])
async def list_checks(
    _: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    hosts = (await db.execute(select(Host))).scalars().all()
    host_names = {h.id: h.name for h in hosts}
    checks = (await db.execute(select(ServiceCheck).order_by(ServiceCheck.id.asc()))).scalars().all()
    return [await _to_check_out(db, c, host_names) for c in checks]


@router.post("", response_model=ServiceCheckOut, status_code=status.HTTP_201_CREATED)
async def create_check(
    body: ServiceCheckCreate,
    _: User = Depends(require_roles("admin")),
    db: AsyncSession = Depends(get_db),
):
    if body.host_id is not None:
        host = await db.get(Host, body.host_id)
        if not host:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Nodo asociado no encontrado")

    if body.parent_check_id is not None:
        parent = await db.get(ServiceCheck, body.parent_check_id)
        if not parent:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Chequeo padre no encontrado")

    check = ServiceCheck(
        name=body.name,
        check_type=body.check_type,
        host_id=body.host_id,
        parent_check_id=body.parent_check_id,
        is_host_primary=body.is_host_primary,
        config=body.config,
        interval_seconds=body.interval_seconds,
        timeout_seconds=body.timeout_seconds,
        failure_threshold=body.failure_threshold,
        cooldown_minutes=body.cooldown_minutes,
        enabled=body.enabled,
        status="unknown" if body.enabled else "paused",
    )
    db.add(check)
    await db.flush()
    await _recompute_host_status(db, check.host_id)
    await db.commit()
    await db.refresh(check)
    return await _to_check_out(db, check)


@router.patch("/{check_id}", response_model=ServiceCheckOut)
async def update_check(
    check_id: int,
    body: ServiceCheckUpdate,
    _: User = Depends(require_roles("admin")),
    db: AsyncSession = Depends(get_db),
):
    check = await db.get(ServiceCheck, check_id)
    if not check:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Chequeo no encontrado")

    old_host_id = check.host_id

    for field in (
        "name",
        "host_id",
        "parent_check_id",
        "is_host_primary",
        "config",
        "interval_seconds",
        "timeout_seconds",
        "failure_threshold",
        "cooldown_minutes",
        "enabled",
    ):
        if field in body.model_fields_set:
            val = getattr(body, field)
            if val is not None or field in ("host_id", "parent_check_id"):
                setattr(check, field, val)

    if body.enabled is False:
        check.status = "paused"
    elif body.enabled is True and check.status == "paused":
        check.status = "unknown"
        check.next_check_at = None
    elif "config" in body.model_fields_set or "interval_seconds" in body.model_fields_set:
        check.next_check_at = None

    await db.flush()
    for host_id in {old_host_id, check.host_id}:
        await _recompute_host_status(db, host_id)
    await db.commit()
    await db.refresh(check)
    return await _to_check_out(db, check)


@router.post("/{check_id}/toggle", response_model=ServiceCheckOut)
async def toggle_check(
    check_id: int,
    _: User = Depends(require_roles("admin", "operator")),
    db: AsyncSession = Depends(get_db),
):
    check = await db.get(ServiceCheck, check_id)
    if not check:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Chequeo no encontrado")
    check.enabled = not check.enabled
    if not check.enabled:
        check.status = "paused"
    else:
        check.status = "unknown"
        check.next_check_at = None
    await db.flush()
    await _recompute_host_status(db, check.host_id)
    await db.commit()
    await db.refresh(check)
    return await _to_check_out(db, check)


@router.post("/{check_id}/run", response_model=ServiceCheckOut)
async def run_check_now(
    check_id: int,
    _: User = Depends(require_roles("admin", "operator")),
    db: AsyncSession = Depends(get_db),
):
    check = await db.get(ServiceCheck, check_id)
    if not check:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Chequeo no encontrado")
    if not check.enabled:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="El chequeo está pausado; activalo antes de ejecutarlo",
        )
    await run_and_record_check(db, check)
    await db.refresh(check)
    return await _to_check_out(db, check)


@router.delete("/{check_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_check(
    check_id: int,
    _: User = Depends(require_roles("admin")),
    db: AsyncSession = Depends(get_db),
):
    check = await db.get(ServiceCheck, check_id)
    if not check:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Chequeo no encontrado")
    host_id = check.host_id
    await db.delete(check)
    await db.flush()
    await _recompute_host_status(db, host_id)
    await db.commit()


@router.get("/{check_id}/results", response_model=list[CheckResultOut])
async def get_check_results(
    check_id: int,
    limit: int = Query(default=30, ge=1, le=200),
    _: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    stmt = (
        select(CheckResult)
        .where(CheckResult.check_id == check_id)
        .order_by(CheckResult.checked_at.desc())
        .limit(limit)
    )
    rows = list((await db.execute(stmt)).scalars().all())
    return rows
