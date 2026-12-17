from contextlib import asynccontextmanager
import asyncio
import logging

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import select
from sqlalchemy.exc import OperationalError

from app.config import settings
from app.database import AsyncSessionLocal, Base, engine
from app.engine.scheduler import scheduler
from app.models import NotificationSettings, User
from app.routers import auth, checks, dashboard, hosts, incidents, notifications
from app.security import encrypt_secret, hash_password

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")


async def seed_initial_data() -> None:
    """Create initial admin user and notification settings if database is empty."""
    async with AsyncSessionLocal() as db:
        existing_user = (await db.execute(select(User).limit(1))).scalar_one_or_none()
        if not existing_user:
            db.add(
                User(
                    username=settings.admin_username,
                    email=settings.admin_email,
                    password_hash=hash_password(settings.admin_password),
                    role="admin",
                )
            )

        existing_notif = (await db.execute(select(NotificationSettings).limit(1))).scalar_one_or_none()
        if not existing_notif:
            db.add(
                NotificationSettings(
                    telegram_enabled=settings.telegram_enabled,
                    encrypted_telegram_token=encrypt_secret(settings.telegram_bot_token),
                    telegram_chat_id=settings.telegram_chat_id or None,
                    email_enabled=settings.email_enabled,
                    gmail_user=settings.gmail_user or None,
                    encrypted_gmail_app_password=encrypt_secret(settings.gmail_app_password),
                    email_to=settings.email_to or None,
                )
            )
        await db.commit()


async def init_database(max_attempts: int = 10, base_delay: float = 1.0) -> None:
    """Wait for the database to accept connections, then create tables and seed data."""
    last_exc: Exception | None = None
    for attempt in range(1, max_attempts + 1):
        try:
            async with engine.begin() as conn:
                await conn.run_sync(Base.metadata.create_all)
            await seed_initial_data()
            return
        except (OperationalError, OSError) as exc:
            last_exc = exc
            delay = min(base_delay * attempt, 5.0)
            logger.warning(
                "Base de datos no disponible (intento %s/%s): %s. Reintentando en %.1fs",
                attempt,
                max_attempts,
                exc,
                delay,
            )
            await engine.dispose()
            await asyncio.sleep(delay)
    raise RuntimeError("No se pudo conectar a la base de datos tras varios intentos") from last_exc


@asynccontextmanager
async def lifespan(_: FastAPI):
    await init_database()
    scheduler.start()
    try:
        yield
    finally:
        await scheduler.stop()


app = FastAPI(title=settings.app_name, version="0.1.0", lifespan=lifespan)

origins = [o.strip() for o in settings.cors_origins.split(",") if o.strip()]
app.add_middleware(
    CORSMiddleware,
    allow_origins=origins or ["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(hosts.router)
app.include_router(checks.router)
app.include_router(incidents.router)
app.include_router(notifications.router)
app.include_router(dashboard.router)
