"""Central configuration. Every host, port and business rule comes from env vars
(see backend/.env.example) so the three team machines can point at each other
over the LAN without code changes."""
from functools import lru_cache
from decimal import Decimal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "FirstGear 360"
    environment: str = "development"  # development | test | demo | production
    database_url: str = "postgresql+psycopg://firstgear:firstgear@localhost:5432/firstgear"
    jwt_secret: str = "dev-only-secret-change-me-in-dotenv-file-0123456789"
    jwt_expiry_minutes: int = 12 * 60
    cors_origins: str = "http://localhost:3000"

    # AI engine (Machine 1). Ollama must only be reachable on the trusted LAN.
    ollama_url: str = "http://localhost:11434"
    ollama_model: str = "gemma3:4b"
    ollama_timeout_s: float = 60.0
    tesseract_cmd: str = "tesseract"
    upload_dir: str = "./uploads"
    max_upload_mb: int = 8

    # GPS devices / CARLA bridge authenticate with this header key: X-Device-Key
    fleet_ingest_key: str = "dev-fleet-key"
    # School depot (map centre, route start). Demo default: Chennai.
    school_lat: float = 13.0850
    school_lng: float = 80.2101

    # Optional local routing engine (OSRM). Empty = straight-line fallback.
    osrm_url: str = ""

    # Business rules (FirstGear spec, all overridable)
    timezone: str = "Asia/Kolkata"
    open_hour: int = 6
    close_hour: int = 20
    late_cancel_hours: int = 3
    extra_lesson_fee: Decimal = Decimal("450")
    gst_rate_percent: Decimal = Decimal("18")
    business_gstin: str = "29ABCDE1234F1Z5"  # demo GSTIN, replace in .env
    # Learner's licence rules are state/regulation dependent, so configurable.
    ll_validity_days: int = 180
    ll_min_days_before_dl_test: int = 30
    retest_wait_days: int = 7
    location_stale_seconds: int = 120

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
