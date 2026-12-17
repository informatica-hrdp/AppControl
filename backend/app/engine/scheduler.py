import asyncio
from datetime import datetime, timedelta, timezone
import logging

from sqlalchemy import delete, select, text

from app.config import settings
from app.database import AsyncSessionLocal, engine
from app.engine.state_machine import run_and_record_check
from app.models import AlertLog, CheckResult, Incident, ServiceCheck

logger = logging.getLogger("appcontrol.scheduler")

_SCHEDULER_LOCK_KEY = 918273645


async def purge_old_check_results(retention_days: int | None = None) -> int:
    """Delete historical CheckResult rows older than retention_days."""
    days = settings.results_retention_days if retention_days is None else retention_days
    if days <= 0:
        return 0
    cutoff = datetime.now(timezone.utc) - timedelta(days=days)
    async with AsyncSessionLocal() as db:
        res = await db.execute(delete(CheckResult).where(CheckResult.checked_at < cutoff))
        await db.commit()
        return res.rowcount or 0


async def purge_old_incidents(retention_days: int | None = None) -> int:
    """Delete resolved incidents older than retention_days (open incidents are kept)."""
    days = settings.incidents_retention_days if retention_days is None else retention_days
    if days <= 0:
        return 0
    cutoff = datetime.now(timezone.utc) - timedelta(days=days)
    async with AsyncSessionLocal() as db:
        res = await db.execute(
            delete(Incident).where(
                Incident.status == "resolved",
                Incident.resolved_at.is_not(None),
                Incident.resolved_at < cutoff,
            )
        )
        await db.commit()
        return res.rowcount or 0


async def purge_old_alert_logs(retention_days: int | None = None) -> int:
    """Delete alert log entries older than retention_days."""
    days = settings.alert_logs_retention_days if retention_days is None else retention_days
    if days <= 0:
        return 0
    cutoff = datetime.now(timezone.utc) - timedelta(days=days)
    async with AsyncSessionLocal() as db:
        res = await db.execute(delete(AlertLog).where(AlertLog.sent_at < cutoff))
        await db.commit()
        return res.rowcount or 0


class MonitoringScheduler:
    """Lightweight async background loop polling due ServiceChecks concurrently."""

    def __init__(self) -> None:
        self._task: asyncio.Task | None = None
        self._stop_event = asyncio.Event()
        self._last_purge_at: datetime | None = None

    def start(self) -> None:
        if not settings.scheduler_enabled or self._task:
            return
        self._stop_event.clear()
        self._task = asyncio.create_task(self._loop(), name="monitoring-scheduler")
        logger.info("Monitoring scheduler started (tick=%ss)", settings.scheduler_tick_seconds)

    async def stop(self) -> None:
        if not self._task:
            return
        self._stop_event.set()
        self._task.cancel()
        try:
            await self._task
        except asyncio.CancelledError:
            pass
        self._task = None
        logger.info("Monitoring scheduler stopped")

    async def _loop(self) -> None:
        while not self._stop_event.is_set():
            try:
                await self._run_due_checks()
                await self._maybe_purge_history()
            except Exception:
                logger.exception("Error in monitoring scheduler tick")

            try:
                await asyncio.wait_for(self._stop_event.wait(), timeout=settings.scheduler_tick_seconds)
            except asyncio.TimeoutError:
                pass

    async def _maybe_purge_history(self) -> None:
        now = datetime.now(timezone.utc)
        if self._last_purge_at and (now - self._last_purge_at) < timedelta(hours=12):
            return
        deleted_results = await purge_old_check_results()
        deleted_incidents = await purge_old_incidents()
        deleted_logs = await purge_old_alert_logs()
        self._last_purge_at = now
        if deleted_results:
            logger.info("Purged %s old check_results (>%sd)", deleted_results, settings.results_retention_days)
        if deleted_incidents:
            logger.info("Purged %s old incidents (>%sd)", deleted_incidents, settings.incidents_retention_days)
        if deleted_logs:
            logger.info("Purged %s old alert_logs (>%sd)", deleted_logs, settings.alert_logs_retention_days)

    async def _run_due_checks(self) -> None:
        if engine.dialect.name != "postgresql":
            await self._run_due_checks_unlocked()
            return

        # Advisory lock: avoids duplicated checks if multiple backend replicas run at once.
        async with engine.connect() as conn:
            acquired = bool(
                (await conn.execute(text("SELECT pg_try_advisory_lock(:key)"), {"key": _SCHEDULER_LOCK_KEY})).scalar()
            )
            if not acquired:
                return
            try:
                await self._run_due_checks_unlocked()
            finally:
                await conn.execute(text("SELECT pg_advisory_unlock(:key)"), {"key": _SCHEDULER_LOCK_KEY})

    async def _run_due_checks_unlocked(self) -> None:
        now = datetime.now(timezone.utc)
        async with AsyncSessionLocal() as db:
            stmt = select(ServiceCheck.id).where(
                ServiceCheck.enabled.is_(True),
                (ServiceCheck.next_check_at.is_(None)) | (ServiceCheck.next_check_at <= now),
            )
            due_ids = list((await db.execute(stmt)).scalars().all())

        if not due_ids:
            return

        # Run host-primary checks first so parent host status updates before children evaluate suppression
        async with AsyncSessionLocal() as db:
            checks = list((await db.execute(select(ServiceCheck).where(ServiceCheck.id.in_(due_ids)))).scalars().all())
            primary_ids = [c.id for c in checks if c.is_host_primary]
            child_ids = [c.id for c in checks if not c.is_host_primary]

        sem = asyncio.Semaphore(10)

        async def _run_one(check_id: int) -> None:
            async with sem:
                async with AsyncSessionLocal() as session:
                    check = await session.get(ServiceCheck, check_id)
                    if check and check.enabled:
                        await run_and_record_check(session, check)

        if primary_ids:
            await asyncio.gather(*(_run_one(cid) for cid in primary_ids), return_exceptions=True)
        if child_ids:
            await asyncio.gather(*(_run_one(cid) for cid in child_ids), return_exceptions=True)


scheduler = MonitoringScheduler()
