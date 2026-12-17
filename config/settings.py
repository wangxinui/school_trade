"""Django settings for the campus lost & found / second-hand trading platform.

DB defaults to SQLite so a clean checkout runs without external services; set
DB_ENGINE=mysql (and DB_* vars) to run against MySQL per contract.md.
"""
import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent

SECRET_KEY = os.environ.get(
    "SECRET_KEY",
    "django-insecure-campus-trade-dev-only-change-me",
)
DEBUG = os.environ.get("DEBUG", "1") == "1"
ALLOWED_HOSTS = [h for h in os.environ.get("ALLOWED_HOSTS", "*").split(",") if h]

INSTALLED_APPS = [
    "django.contrib.contenttypes",
    "django.contrib.staticfiles",
    "rest_framework",
    "core",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.middleware.common.CommonMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"

# ---- Database ----
# Default SQLite for zero-config dev/tests; MySQL supported via env.
DB_ENGINE = os.environ.get("DB_ENGINE", "sqlite")
if DB_ENGINE == "mysql":
    import pymysql  # noqa: F401

    pymysql.install_as_MySQLdb()
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.mysql",
            "NAME": os.environ.get("DB_NAME", "school_trade"),
            "USER": os.environ.get("DB_USER", "root"),
            "PASSWORD": os.environ.get("DB_PASSWORD", ""),
            "HOST": os.environ.get("DB_HOST", "127.0.0.1"),
            "PORT": os.environ.get("DB_PORT", "3306"),
            "OPTIONS": {"charset": "utf8mb4"},
        }
    }
else:
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": BASE_DIR / "db.sqlite3",
        }
    }

# ---- i18n / time (BR-08: store UTC, display UTC+8 on the client) ----
LANGUAGE_CODE = "zh-hans"
TIME_ZONE = "UTC"
USE_I18N = True
USE_TZ = True

STATIC_URL = "/static/"
STATICFILES_DIRS = [BASE_DIR / "static"]

MEDIA_URL = "/media/"
MEDIA_ROOT = BASE_DIR / "media"

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": ["core.auth.BearerTokenAuthentication"],
    # No Django auth app in this project: anonymous users are None, not AnonymousUser.
    "UNAUTHENTICATED_USER": None,
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
    "DEFAULT_PARSER_CLASSES": [
        "rest_framework.parsers.JSONParser",
        "rest_framework.parsers.MultiPartParser",
    ],
    "EXCEPTION_HANDLER": "core.errors.exception_handler",
}

# ---- Domain rules ----
# Q-02 (open): campus email domain whitelist, placeholder until the maintainer
# supplies the real list. Comma-separated in env, lowercase matched.
EMAIL_DOMAIN_WHITELIST = [
    d.strip().lower()
    for d in os.environ.get("EMAIL_DOMAIN_WHITELIST", "stu.example.edu.cn").split(",")
    if d.strip()
]

# Auth token lifetime (seconds). Default 7 days.
TOKEN_TTL = int(os.environ.get("TOKEN_TTL", str(60 * 60 * 24 * 7)))

# Uploads (ADR-004: server re-validates type/size before persisting).
MAX_IMAGE_COUNT = 5
MAX_IMAGE_BYTES = 5 * 1024 * 1024
ALLOWED_IMAGE_TYPES = ("image/jpeg", "image/png")

# Business thresholds (prd.md §5.3 / Q-05).
EXPIRE_DAYS = {"lost": 90, "found": 90, "sell": 60}
RESERVE_TIMEOUT_HOURS = 48
HANDOVER_TIMEOUT_DAYS = 7
REPORT_RATE_LIMIT = 3  # BR-10: same user -> same target, 3 per 24h
