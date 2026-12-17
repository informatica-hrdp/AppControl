from html import escape
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import AlertLog, NotificationSettings
from app.notifiers.email_smtp import send_gmail_message
from app.notifiers.telegram import send_telegram_message
from app.security import decrypt_secret


async def get_notification_settings(db: AsyncSession) -> NotificationSettings | None:
    result = await db.execute(select(NotificationSettings).limit(1))
    return result.scalar_one_or_none()


async def dispatch_alert(
    db: AsyncSession,
    *,
    incident_id: int | None,
    event_type: str,  # "down" | "degraded" | "recovered" | "test"
    title: str,
    detail: str,
) -> list[AlertLog]:
    """Dispatch notification across enabled channels (Telegram & Gmail) and persist AlertLog."""
    cfg = await get_notification_settings(db)
    if not cfg:
        return []

    logs: list[AlertLog] = []

    if cfg.telegram_enabled:
        token = decrypt_secret(cfg.encrypted_telegram_token)
        chat_id = cfg.telegram_chat_id or ""
        tg_text = f"<b>{escape(title)}</b>\n{escape(detail)}"
        ok, msg = await send_telegram_message(token or "", chat_id, tg_text)
        log = AlertLog(
            incident_id=incident_id,
            channel="telegram",
            event_type=event_type,
            recipient=chat_id or "unconfigured",
            success=ok,
            detail=msg,
        )
        db.add(log)
        logs.append(log)

    if cfg.email_enabled:
        app_pw = decrypt_secret(cfg.encrypted_gmail_app_password)
        recipients = cfg.email_to or ""
        ok, msg = await send_gmail_message(
            cfg.gmail_user or "",
            app_pw or "",
            recipients,
            f"[AppControl] {title}",
            f"{title}\n\n{detail}\n",
        )
        log = AlertLog(
            incident_id=incident_id,
            channel="email",
            event_type=event_type,
            recipient=recipients or "unconfigured",
            success=ok,
            detail=msg,
        )
        db.add(log)
        logs.append(log)

    return logs
