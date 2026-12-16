from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "postgresql+asyncpg://app:app@localhost:5432/app"
    jwt_secret: str = "troque-este-segredo-em-producao"
    jwt_alg: str = "HS256"
    jwt_expira_min: int = 120
    cors_origins: str = (
        "http://127.0.0.1:5173,http://localhost:5173,"
        "http://127.0.0.1:8081,http://localhost:8081,"
        "http://127.0.0.1:19006,http://localhost:19006"
    )
    # Assistente (fase 2)
    openrouter_api_key: str = ""
    openrouter_base_url: str = "https://openrouter.ai/api/v1"
    openrouter_model: str = "nvidia/nemotron-3-nano-omni-30b-a3b-reasoning:free"
    assistente_db_url: str = "postgresql://leitor:leitor@localhost:5432/app"
    # Mensageria Telegram
    telegram_bot_token: str = ""
    telegram_chat_id: str = ""
    # Kill switch do polling (T-06): TELEGRAM_POLLING_DISABLED=1 desliga a task de getUpdates
    telegram_polling_disabled: bool = False


@lru_cache
def get_settings() -> Settings:
    return Settings()
