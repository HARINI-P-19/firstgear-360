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
    # Browser session: httpOnly cookie. The Next.js server proxies /api/v1 so the cookie is first-party.
    session_cookie_name: str = "fg360_session"
    cookie_secure: bool = False  # set true when served over HTTPS
    # Login throttling (failed attempts inside the window)
    login_window_minutes: int = 15
    login_max_failures_per_email: int = 5
    login_max_failures_per_ip: int = 30
    # Peers allowed to set X-Forwarded-For (the Next.js server). CIDR list. Docker networks: 172.16.0.0/12
    trusted_proxies: str = "127.0.0.1/32,::1/128"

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
    # Leave & recovery defaults (editable in Settings)
    sick_leave_counts_as_used: bool = False
    sick_leave_requires_approval: bool = True
    offer_expiry_hours: int = 12
    offer_candidates: int = 3
    business_name: str = "FirstGear Driving School"

    # Optional SMS gateway (needs internet + a provider account). Empty = in-app notifications only.
    sms_gateway_url: str = ""
    sms_gateway_token: str = ""

    @property
    def trusted_proxy_networks(self) -> list:
        import ipaddress
        out = []
        for part in self.trusted_proxies.split(","):
            if part.strip():
                out.append(ipaddress.ip_network(part.strip(), strict=False))
        return out

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


DEFAULT_SECRETS = {"dev-only-secret-change-me-in-dotenv-file-0123456789", "docker-demo-secret-change-me-0123456789abcdef",
                   "replace-me", "replace-with-a-long-random-secret", ""}


def check_production_safety(s: Settings) -> None:
    """Refuse to start with a well-known secret outside development/test: anyone could mint an admin token."""
    if s.environment in ("development", "test"):
        return
    if s.jwt_secret in DEFAULT_SECRETS or len(s.jwt_secret) < 32:
        raise RuntimeError("JWT_SECRET is a default or shorter than 32 characters. Set a long random value in backend/.env "
                           "(python -c \"import secrets; print(secrets.token_urlsafe(48))\").")
    if s.fleet_ingest_key in ("dev-fleet-key", "replace-me", "replace-with-random-device-key", ""):
        raise RuntimeError("FLEET_INGEST_KEY is a default value. Set a random key in backend/.env.")


@lru_cache
def get_settings() -> Settings:
    return Settings()
