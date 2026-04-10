from __future__ import annotations

from dataclasses import dataclass
import os
from typing import Optional

BASE_DIR = os.path.dirname(os.path.abspath(__file__))


def _get_bool(name: str, default: bool = False) -> bool:
    value = os.getenv(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def _get_int(name: str, default: int) -> int:
    value = os.getenv(name)
    if value is None or not value.strip():
        return default
    try:
        return int(value)
    except ValueError:
        return default


def _get_value(name: str, default: str) -> str:
    value = os.getenv(name)
    if value is None or not value.strip():
        return default
    return value


@dataclass(frozen=True)
class AppConfig:
    app_host: str
    app_port: int
    secret_key: str
    sqlite_path: str
    templates_path: str
    log_level: str

    gmail_credentials_file: str
    gmail_token_file: str
    gmail_poll_interval: int
    gmail_poll_enabled: bool
    gmail_mark_as_read: bool
    gmail_from_email: Optional[str]

    dashboard_username: Optional[str]
    dashboard_password: Optional[str]

    whatsapp_enabled: bool
    whatsapp_verify_token: Optional[str]
    whatsapp_access_token: Optional[str]
    whatsapp_phone_number_id: Optional[str]
    whatsapp_api_base: str


def load_config() -> AppConfig:
    return AppConfig(
        app_host=os.getenv("APP_HOST", "127.0.0.1"),
        app_port=_get_int("APP_PORT", 5000),
        secret_key=os.getenv("FLASK_SECRET_KEY", "dev-secret-change-me"),
        sqlite_path=_get_value(
            "SQLITE_PATH", os.path.join(BASE_DIR, "auto_responder.db")
        ),
        templates_path=_get_value(
            "TEMPLATES_PATH", os.path.join(BASE_DIR, "templates.yaml")
        ),
        log_level=os.getenv("LOG_LEVEL", "INFO"),
        gmail_credentials_file=_get_value(
            "GMAIL_CREDENTIALS_FILE", os.path.join(BASE_DIR, "credentials.json")
        ),
        gmail_token_file=_get_value(
            "GMAIL_TOKEN_FILE", os.path.join(BASE_DIR, "token.json")
        ),
        gmail_poll_interval=_get_int("GMAIL_POLL_INTERVAL_SECONDS", 120),
        gmail_poll_enabled=_get_bool("GMAIL_POLL_ENABLED", True),
        gmail_mark_as_read=_get_bool("GMAIL_MARK_AS_READ", True),
        gmail_from_email=os.getenv("GMAIL_FROM_EMAIL"),
        dashboard_username=os.getenv("DASHBOARD_USERNAME"),
        dashboard_password=os.getenv("DASHBOARD_PASSWORD"),
        whatsapp_enabled=_get_bool("WHATSAPP_ENABLED", False),
        whatsapp_verify_token=os.getenv("WHATSAPP_VERIFY_TOKEN"),
        whatsapp_access_token=os.getenv("WHATSAPP_ACCESS_TOKEN"),
        whatsapp_phone_number_id=os.getenv("WHATSAPP_PHONE_NUMBER_ID"),
        whatsapp_api_base=os.getenv(
            "WHATSAPP_API_BASE", "https://graph.facebook.com/v19.0"
        ),
    )
