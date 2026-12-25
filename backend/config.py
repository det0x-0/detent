from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parent.parent
APP_VERSION = "1.0.0"
PLACEHOLDER_KEY = "your_existing_omniroute_api_key"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ROOT / ".env", env_file_encoding="utf-8-sig", extra="ignore")

    omniroute_base_url: str = "http://localhost:20128/v1"
    omniroute_api_key: str = ""
    omniroute_model: str = ""
    ai_timeout_seconds: float = 120
    ai_max_file_chars: int = 12_000
    ai_max_total_chars: int = 60_000

    debounce_seconds: float = 0.8
    reconcile_seconds: float = 20
    max_files: int = 20_000
    # Bigger files are still hashed when they are text, but their content is not kept for diffs.
    max_content_bytes: int = 2_000_000

    store_path: Path = ROOT / "data" / "store"
    reports_path: Path = ROOT / "reports"
    risk_rules_path: Path = ROOT / "backend" / "risk_rules.json"
    demo_path: Path = ROOT / "data" / "demo_project"


@lru_cache
def get_settings() -> Settings:
    return Settings()
