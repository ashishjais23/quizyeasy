from pathlib import Path
from typing import List
from pydantic_settings import BaseSettings, SettingsConfigDict


ROOT_DIR = Path(__file__).resolve().parents[2]
BACKEND_DIR = Path(__file__).resolve().parents[1]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=[str(ROOT_DIR / ".env"), str(BACKEND_DIR / ".env")],
        env_file_encoding="utf-8",
        extra="ignore",
    )

    llm_provider: str = "gemini"
    gemini_api_key: str = ""
    gemini_model: str = "gemini-4-hydrogen"

    openai_api_key: str = ""
    openai_base_url: str = "https://api.openai.com/v1"
    openai_model: str = "gpt-4o-mini"

    host: str = "127.0.0.1"
    port: int = 8000
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"
    max_file_size_mb: int = 50
    rate_limit_requests_per_minute: int = 30
    enable_local_ocr: bool = True
    database_path: str = str(BACKEND_DIR / "data" / "quizlens.db")
    upload_dir: str = str(BACKEND_DIR / "data" / "uploads")

    @property
    def cors_origin_list(self) -> List[str]:
        return [o.strip().rstrip("/") for o in self.cors_origins.split(",") if o.strip()]

    @property
    def max_file_size_bytes(self) -> int:
        return self.max_file_size_mb * 1024 * 1024

    def is_ai_configured(self) -> bool:
        if self.llm_provider == "openai":
            return bool(self.openai_api_key and not self.openai_api_key.startswith("your_"))
        return bool(self.gemini_api_key and not self.gemini_api_key.startswith("your_"))

    def active_model_name(self) -> str:
        return self.openai_model if self.llm_provider == "openai" else self.gemini_model


settings = Settings()
