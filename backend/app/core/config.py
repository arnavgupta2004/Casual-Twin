"""Service configuration, read from environment variables (prefix ``CAUSALTWIN_``)."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    """Runtime settings of the CausalTwin API."""

    model_config = SettingsConfigDict(env_prefix="CAUSALTWIN_", env_file=".env", extra="ignore")

    app_name: str = "CausalTwin API"
    environment: str = "development"
    log_level: str = "INFO"
    log_json: bool = True
    cors_origins: list[str] = Field(default_factory=lambda: ["http://localhost:5173", "http://localhost:3000"])

    # Guard rails on request size (simulation cost is linear in episodes x steps).
    max_episodes: int = 200
    max_steps: int = 2880
    max_telemetry_rows: int = 20000

    # Saved Phase 4 optimization package answering /api/v1/optimizer requests
    # (relative paths are resolved against the repository root).
    optimization_package_dir: str = "docs/optimization_artifacts"

    def resolved_optimization_package_dir(self) -> Path:
        path = Path(self.optimization_package_dir)
        return path if path.is_absolute() else REPO_ROOT / path


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Cached settings instance."""
    return Settings()
