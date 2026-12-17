from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.deps import get_current_user
from app.models import Host, Incident, ServiceCheck, User
from app.schemas import DashboardSummary

router = APIRouter(prefix="/api", tags=["dashboard"])


@router.get("/health")
async def health():
    return {"status": "ok"}


@router.get("/dashboard/summary", response_model=DashboardSummary)
async def dashboard_summary(
    _: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    hosts = list((await db.execute(select(Host))).scalars().all())
    checks = list((await db.execute(select(ServiceCheck))).scalars().all())
    open_incidents = list(
        (await db.execute(select(Incident).where(Incident.status == "open"))).scalars().all()
    )

    latencies = [c.last_latency_ms for c in checks if c.last_latency_ms is not None and c.enabled]
    avg_latency = round(sum(latencies) / len(latencies), 1) if latencies else None

    return DashboardSummary(
        total_hosts=len(hosts),
        hosts_up=sum(1 for h in hosts if h.status == "up"),
        hosts_down=sum(1 for h in hosts if h.status == "down"),
        total_checks=len(checks),
        checks_up=sum(1 for c in checks if c.enabled and c.status == "up"),
        checks_degraded=sum(1 for c in checks if c.enabled and c.status == "degraded"),
        checks_down=sum(1 for c in checks if c.enabled and c.status == "down"),
        checks_paused=sum(1 for c in checks if not c.enabled or c.status == "paused"),
        open_incidents=len(open_incidents),
        avg_latency_ms=avg_latency,
    )
