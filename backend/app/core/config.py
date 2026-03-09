from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    PROJECT_NAME: str = "经期管理"
    APP_BASE_PATH: str = "/period-management"
    API_V1_STR: str = "/api/v1"

    SECRET_KEY: str = "change-this-secret"
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60 * 24 * 7

    DATABASE_URL: str = "sqlite:///./period_stats.db"
    SQL_ECHO: bool = False

    CORS_ORIGINS: str = "http://localhost:5173,http://127.0.0.1:5173,http://localhost:3000,http://127.0.0.1:3000"
    APP_TIMEZONE: str = "America/New_York"
    ADMIN_LOGIN_ALIAS: str = "admin"
    ADMIN_EMAIL: str = "admin@example.com"
    ADMIN_PASSWORD: str = "12345678"
    ADMIN_FORCE_PASSWORD_SYNC: bool = True
    BUTLER_BOT_USERNAME: str = "butler_bot"
    BUTLER_BOT_PASSWORD: str = "ButlerBot_ChangeMe1"
    TASK_BOT_USERNAME: str = "task_bot"
    TASK_BOT_PASSWORD: str = "TaskBot_ChangeMe1"
    GAME_BOT_USERNAME: str = "game_bot"
    GAME_BOT_PASSWORD: str = "GameBot_ChangeMe1"
    DEEPSEEK_CHAT_URL: str = "https://api.deepseek.com/v1/chat/completions"
    DEEPSEEK_MODEL: str = "deepseek-chat"
    DEEPSEEK_TIMEOUT_SECONDS: int = 45
    ANALYTICS_ASSISTANT_CONTEXT_LIMIT: int = 12

    @property
    def cors_origins_list(self) -> list[str]:
        return [origin.strip() for origin in self.CORS_ORIGINS.split(",") if origin.strip()]

    @property
    def app_base_path(self) -> str:
        raw = (self.APP_BASE_PATH or "").strip()
        if raw in {"", "/"}:
            return ""
        return "/" + raw.strip("/")

    @property
    def api_prefix(self) -> str:
        api_v1 = "/" + self.API_V1_STR.strip("/")
        return f"{self.app_base_path}{api_v1}"


@lru_cache
def get_settings() -> Settings:
    return Settings()
