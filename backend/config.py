import os
import secrets

BASE_DIR = os.path.abspath(os.path.dirname(__file__))


def _load_or_create_secret_key(base_dir):
    env_key = os.environ.get("HBMS_SECRET_KEY")
    if env_key:
        return env_key
    key_file = os.path.join(base_dir, ".hbms_secret_key")
    if os.path.exists(key_file):
        with open(key_file, "r", encoding="utf-8") as f:
            stored = f.read().strip()
            if stored:
                return stored
    generated = secrets.token_hex(32)
    with open(key_file, "w", encoding="utf-8") as f:
        f.write(generated)
    return generated


class Config:
    APP_NAME = os.environ.get("HBMS_APP_NAME", "Hospital Bed Management System")
    APP_SHORT_NAME = os.environ.get("HBMS_APP_SHORT_NAME", "HBMS")
    APP_TAGLINE = os.environ.get("HBMS_APP_TAGLINE", "Bed & Ward Operations")

    SECRET_KEY = _load_or_create_secret_key(BASE_DIR)
    DATABASE_PATH = os.environ.get("HBMS_DATABASE_PATH", os.path.join(BASE_DIR, "hbms.db"))
    AUTO_SEED_DEMO = os.environ.get("HBMS_SEED_DEMO", "0").lower() in ("1", "true", "yes")

    CORS_ORIGINS = [
        o.strip()
        for o in os.environ.get(
            "HBMS_CORS_ORIGINS",
            "http://127.0.0.1:3000,http://localhost:3000,http://127.0.0.1:5500,http://localhost:5500",
        ).split(",")
        if o.strip()
    ]

    MRN_PREFIX = os.environ.get("HBMS_MRN_PREFIX", "MRN-")
    MRN_START = int(os.environ.get("HBMS_MRN_START", "1001"))

    HOST = os.environ.get("HBMS_HOST", "127.0.0.1")
    PORT = int(os.environ.get("HBMS_PORT", "5000"))
    DEBUG = os.environ.get("HBMS_DEBUG", "1").lower() in ("1", "true", "yes")
    TOKEN_MAX_AGE_SECONDS = int(os.environ.get("HBMS_TOKEN_MAX_AGE_HOURS", "8")) * 3600

    RATE_LIMIT_ENABLED = os.environ.get("HBMS_RATE_LIMIT_ENABLED", "1").lower() in ("1", "true", "yes")
    RATE_LIMIT_WINDOW_SECONDS = int(os.environ.get("HBMS_RATE_LIMIT_WINDOW_SECONDS", "60"))
    RATE_LIMIT_DEFAULT_MAX = int(os.environ.get("HBMS_RATE_LIMIT_DEFAULT_MAX", "120"))
    RATE_LIMIT_AUTH_MAX = int(os.environ.get("HBMS_RATE_LIMIT_AUTH_MAX", "10"))
