import os
from pathlib import Path
from typing import Optional
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    # Groq API Key (free - https://console.groq.com/keys)
    groq_api_key: str = ""

    # Google Gemini (optional alternative)
    gemini_api_key: str = ""

    # OpenAI (legacy / fallback)
    openai_api_key: str = ""

    # Qdrant Database Settings
    qdrant_path: str = "./qdrant_db"
    qdrant_url: str = ""
    qdrant_api_key: str = ""

    # Server
    host: str = "127.0.0.1"
    port: int = 8000
    repos_dir: str = "./cloned_repos"

    model_config = SettingsConfigDict(
        env_file=os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), ".env"),
        env_file_encoding="utf-8",
        extra="ignore"
    )

    @property
    def clean_repos_dir(self) -> Path:
        path = Path(self.repos_dir).resolve()
        path.mkdir(parents=True, exist_ok=True)
        return path

    @property
    def clean_qdrant_path(self) -> Optional[Path]:
        if self.qdrant_path:
            path = Path(self.qdrant_path).resolve()
            if self.qdrant_url:
                return None
            path.parent.mkdir(parents=True, exist_ok=True)
            return path
        return None


settings = Settings()
