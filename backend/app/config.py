from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    app_name: str = "AppControl"
    app_secret_key: str = "dev-insecure-secret-change-in-production"
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 720  # 12 hours

    admin_username: str = "admin"
    admin_email: str = "admin@empresa.local"
    admin_password: str = "Admin1234!"

    database_url: str = "sqlite+aiosqlite:///./appcontrol.db"
    docker_proxy_url: str = "http://docker-socket-proxy:2375"

    telegram_enabled: bool = False
    telegram_bot_token: str = ""
    telegram_chat_id: str = ""

    email_enabled: bool = False
    gmail_user: str = ""
    gmail_app_password: str = ""
    email_to: str = ""

    cors_origins: str = "*"
    scheduler_tick_seconds: int = 5
    scheduler_enabled: bool = True
    results_retention_days: int = 30
    incidents_retention_days: int = 180
    alert_logs_retention_days: int = 90

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")


settings = Settings()
