from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.deps import require_roles
from app.models import AlertLog, NotificationSettings, User
from app.notifiers.manager import dispatch_alert, get_notification_settings
from app.schemas import AlertLogOut, NotificationSettingsOut, NotificationSettingsUpdate
from app.security import encrypt_secret

router = APIRouter(prefix="/api/notifications", tags=["notifications"])


def _to_out(cfg: NotificationSettings) -> NotificationSettingsOut:
    return NotificationSettingsOut(
        telegram_enabled=cfg.telegram_enabled,
        has_telegram_token=bool(cfg.encrypted_telegram_token),
        telegram_chat_id=cfg.telegram_chat_id,
        email_enabled=cfg.email_enabled,
        gmail_user=cfg.gmail_user,
        has_gmail_app_password=bool(cfg.encrypted_gmail_app_password),
        email_to=cfg.email_to,
        updated_at=cfg.updated_at,
    )


@router.get("/config", response_model=NotificationSettingsOut)
async def get_config(
    _: User = Depends(require_roles("admin")),
    db: AsyncSession = Depends(get_db),
):
    cfg = await get_notification_settings(db)
    if not cfg:
        cfg = NotificationSettings()
        db.add(cfg)
        await db.commit()
        await db.refresh(cfg)
    return _to_out(cfg)


@router.put("/config", response_model=NotificationSettingsOut)
async def update_config(
    body: NotificationSettingsUpdate,
    _: User = Depends(require_roles("admin")),
    db: AsyncSession = Depends(get_db),
):
    cfg = await get_notification_settings(db)
    if not cfg:
        cfg = NotificationSettings()
        db.add(cfg)

    cfg.telegram_enabled = body.telegram_enabled
    cfg.telegram_chat_id = body.telegram_chat_id
    if body.telegram_bot_token:
        cfg.encrypted_telegram_token = encrypt_secret(body.telegram_bot_token)

    cfg.email_enabled = body.email_enabled
    cfg.gmail_user = body.gmail_user
    cfg.email_to = body.email_to
    if body.gmail_app_password:
        cfg.encrypted_gmail_app_password = encrypt_secret(body.gmail_app_password)

    cfg.updated_at = datetime.now(timezone.utc)
    await db.commit()
    await db.refresh(cfg)
    return _to_out(cfg)


@router.post("/test", response_model=list[AlertLogOut])
async def test_notifications(
    user: User = Depends(require_roles("admin")),
    db: AsyncSession = Depends(get_db),
):
    logs = await dispatch_alert(
        db,
        incident_id=None,
        event_type="test",
        title="Prueba de alerta AppControl",
        detail=f"Mensaje de prueba disparado por '{user.username}'. Si recibís esto, el canal está operativo.",
    )
    await db.commit()
    for log in logs:
        await db.refresh(log)
    return logs


@router.get("/logs", response_model=list[AlertLogOut])
async def list_alert_logs(
    limit: int = Query(default=100, ge=1, le=300),
    _: User = Depends(require_roles("admin", "operator")),
    db: AsyncSession = Depends(get_db),
):
    stmt = select(AlertLog).order_by(AlertLog.sent_at.desc()).limit(limit)
    return list((await db.execute(stmt)).scalars().all())
