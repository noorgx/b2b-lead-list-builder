"""12-factor settings from the environment (prefix LEADLIST_)."""

from __future__ import annotations

from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="LEADLIST_", env_file=".env", extra="ignore")

    data_dir: Path = Path("data")
    api_keys: str = Field(default="", description="Comma-separated API keys, 24+ chars each")
    user_agent: str = "leadlist/1.0 (+https://example.com/bot)"
    overpass_url: str = "https://overpass-api.de/api/interpreter"
    wikidata_url: str = "https://query.wikidata.org/sparql"
    crawl_host_delay: float = 1.0
    log_level: str = "INFO"

    @property
    def control_db(self) -> Path:
        return self.data_dir / "control.sqlite"

    @property
    def queue_db(self) -> Path:
        return self.data_dir / "queue.sqlite"

    def keys(self) -> set[str]:
        keys = {k.strip() for k in self.api_keys.split(",") if k.strip()}
        if any(len(k) < 24 for k in keys):
            raise ValueError("API keys must be at least 24 characters")
        return keys
