"""Environment-backed settings kept away from the teaching core."""

import os
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Optional


@dataclass(frozen=True)
class Settings:
    ocr_mode: str = "auto"
    vision_fallback_mode: str = "provider"
    memory_mode: str = "memory"
    decision_mode: str = "rules"
    llm_provider: str = "mock"
    llm_model: str = "teaching-mock-v1"
    aws_region: str = "us-east-1"
    aws_access_key_id: Optional[str] = None
    aws_secret_access_key: Optional[str] = None
    aws_session_token: Optional[str] = None
    google_api_key: Optional[str] = None
    google_application_credentials: Optional[str] = None
    google_cloud_project: Optional[str] = None
    google_cloud_location: str = "us-central1"
    google_sheet_id: Optional[str] = None
    google_sheet_worksheet: str = "Payments"
    google_service_account_json: Optional[str] = None
    owner_alert_target: str = "owner@example.com"
    app_timezone: str = "Asia/Manila"
    multimodal_fallback_enabled: bool = True
    timestamp_freshness_hours: int = 24
    enable_timestamp_check: bool = True
    enable_duplicate_check: bool = True
    seed_duplicate_reference: Optional[str] = "GC-DUPLICATE-0001"
    telegram_bot_token: Optional[str] = None
    telegram_webhook_secret: Optional[str] = None


@lru_cache
def get_settings() -> Settings:
    env = _read_dotenv(Path(".env"))
    return Settings(
        ocr_mode=_get_choice("OCR_MODE", env, "auto", {"auto", "mock", "paddle"}),
        vision_fallback_mode=_get_choice(
            "VISION_FALLBACK_MODE", env, "provider", {"off", "mock", "provider"}
        ),
        memory_mode=_get_choice("MEMORY_MODE", env, "memory", {"memory", "google_sheets"}),
        decision_mode=_get_choice("DECISION_MODE", env, "rules", {"rules", "llm"}),
        llm_provider=_get("LLM_PROVIDER", env, "mock"),
        llm_model=_get("LLM_MODEL", env, "teaching-mock-v1"),
        aws_region=_get("AWS_REGION", env, "us-east-1"),
        aws_access_key_id=_blank_to_none(_get("AWS_ACCESS_KEY_ID", env, "")),
        aws_secret_access_key=_blank_to_none(_get("AWS_SECRET_ACCESS_KEY", env, "")),
        aws_session_token=_blank_to_none(_get("AWS_SESSION_TOKEN", env, "")),
        google_api_key=_blank_to_none(_get("GOOGLE_API_KEY", env, "")),
        google_application_credentials=_blank_to_none(
            _get("GOOGLE_APPLICATION_CREDENTIALS", env, "")
        ),
        google_cloud_project=_blank_to_none(_get("GOOGLE_CLOUD_PROJECT", env, "")),
        google_cloud_location=_get("GOOGLE_CLOUD_LOCATION", env, "us-central1"),
        google_sheet_id=_blank_to_none(_get("GOOGLE_SHEET_ID", env, "")),
        google_sheet_worksheet=_get("GOOGLE_SHEET_WORKSHEET", env, "Payments"),
        google_service_account_json=_blank_to_none(
            _get("GOOGLE_SERVICE_ACCOUNT_JSON", env, "")
        ),
        owner_alert_target=_get("OWNER_ALERT_TARGET", env, "owner@example.com"),
        app_timezone=_get("APP_TIMEZONE", env, "Asia/Manila"),
        multimodal_fallback_enabled=_get_bool(
            "MULTIMODAL_FALLBACK_ENABLED", env, True
        ),
        timestamp_freshness_hours=int(_get("TIMESTAMP_FRESHNESS_HOURS", env, "24")),
        enable_timestamp_check=_get_bool("ENABLE_TIMESTAMP_CHECK", env, True),
        enable_duplicate_check=_get_bool("ENABLE_DUPLICATE_CHECK", env, True),
        seed_duplicate_reference=_blank_to_none(
            _get("SEED_DUPLICATE_REFERENCE", env, "GC-DUPLICATE-0001")
        ),
        telegram_bot_token=_blank_to_none(_get("TELEGRAM_BOT_TOKEN", env, "")),
        telegram_webhook_secret=_blank_to_none(_get("TELEGRAM_WEBHOOK_SECRET", env, "")),
    )


def _read_dotenv(path: Path) -> dict[str, str]:
    if not path.exists():
        return {}
    values: dict[str, str] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        values[key.strip()] = value.strip().strip('"').strip("'")
    return values


def _get(name: str, env: dict[str, str], default: str) -> str:
    return os.getenv(name) or env.get(name) or default


def _get_bool(name: str, env: dict[str, str], default: bool) -> bool:
    value = _get(name, env, str(default))
    return value.lower() in {"1", "true", "yes", "on"}


def _get_choice(name: str, env: dict[str, str], default: str, allowed: set[str]) -> str:
    value = _get(name, env, default).lower()
    return value if value in allowed else default


def _blank_to_none(value: str) -> Optional[str]:
    return value or None
