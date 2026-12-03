"""Centralised application configuration.

All settings are read from environment variables (loaded from a local ``.env``
file in development). Never hard-code secrets — see ``.env.example`` for the
full list of variables the app understands.
"""
from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # --- Core ---
    APP_NAME: str = "FootballDNA API"
    APP_VERSION: str = "2.0.0"
    ENVIRONMENT: str = "development"
    API_PREFIX: str = "/api/v1"

    # --- Database ---
    DATABASE_URL: str

    # --- Security / JWT ---
    SECRET_KEY: str = "change-me-in-production"
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60 * 24  # 1 day
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7

    # --- CORS (comma-separated origins, or "*") ---
    CORS_ORIGINS: str = "*"

    # --- football-data.org ---
    FOOTBALL_API_KEY: str = ""
    FOOTBALL_API_BASE: str = "https://api.football-data.org/v4"
    # Leagues we follow (football-data.org free-tier codes), in display order.
    # Comma-separated so it can be overridden with an env var.
    COMPETITIONS: str = "PL,CL,PD,SA,BL1,FL1"
    FOOTBALL_CACHE_TTL: int = 60  # seconds — protects the 10 req/min free limit

    # --- StatsBomb (open data is free; paid API needs credentials) ---
    STATSBOMB_USERNAME: str = ""
    STATSBOMB_PASSWORD: str = ""
    STATSBOMB_OPEN_DATA_BASE: str = (
        "https://raw.githubusercontent.com/statsbomb/open-data/master/data"
    )

    # --- Email (SMTP). Works with a Gmail app password:
    # host smtp.gmail.com, port 587, username = the Gmail address,
    # password = the 16-character app password. Empty = email disabled.
    SMTP_HOST: str = ""
    SMTP_PORT: int = 587
    SMTP_USERNAME: str = ""
    SMTP_PASSWORD: str = ""
    MAIL_FROM: str = ""  # defaults to SMTP_USERNAME
    FRONTEND_URL: str = "https://footballdna-frontend.vercel.app"

    # Brevo (free, 300/day) sends over HTTPS, which Render's free plan allows.
    # MAIL_FROM must be a sender address verified in Brevo.
    BREVO_API_KEY: str = ""
    # Show "Forgot password?" only after a real reset email has been confirmed
    # delivered from production. Email can be configured but not yet working
    # (e.g. Brevo hasn't activated the account), so this is a separate switch.
    PASSWORD_RESET_LIVE: bool = False

    @property
    def email_enabled(self) -> bool:
        if self.BREVO_API_KEY:
            return bool(self.MAIL_FROM)
        return bool(self.SMTP_HOST and self.SMTP_USERNAME and self.SMTP_PASSWORD)

    # --- Third-party stubs ---
    SENDGRID_API_KEY: str = ""
    STRIPE_SECRET_KEY: str = ""
    GOOGLE_CLIENT_ID: str = ""
    GOOGLE_CLIENT_SECRET: str = ""

    @property
    def competition_codes(self) -> list[str]:
        return [c.strip().upper() for c in self.COMPETITIONS.split(",") if c.strip()]

    @property
    def cors_origin_list(self) -> list[str]:
        if self.CORS_ORIGINS.strip() == "*":
            return ["*"]
        return [o.strip() for o in self.CORS_ORIGINS.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    s = Settings()
    if s.ENVIRONMENT == "production" and s.SECRET_KEY in ("", "change-me-in-production"):
        # Anyone could forge login tokens with the default key. Refuse to start.
        raise RuntimeError("SECRET_KEY must be set to a long random value in production")
    return s


settings = get_settings()
