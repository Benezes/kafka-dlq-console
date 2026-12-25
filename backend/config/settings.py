from __future__ import annotations

import os
from pathlib import Path

from django.core.exceptions import ImproperlyConfigured

BASE_DIR = Path(__file__).resolve().parent.parent

SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY", "")
DEBUG = os.environ.get("DJANGO_DEBUG", "false").lower() in {"1", "true", "yes"}

if not SECRET_KEY:
    if DEBUG:
        SECRET_KEY = "dev-only-insecure-secret-key-change-me"
    else:
        raise ImproperlyConfigured("DJANGO_SECRET_KEY is required when DEBUG is false")

ALLOWED_HOSTS = [
    host.strip()
    for host in os.environ.get("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1").split(",")
    if host.strip()
]

CSRF_TRUSTED_ORIGINS = [
    origin.strip()
    for origin in os.environ.get(
        "DJANGO_CSRF_TRUSTED_ORIGINS",
        "http://localhost:5173,http://127.0.0.1:5173,http://localhost:8080,http://127.0.0.1:8080",
    ).split(",")
    if origin.strip()
]

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "corsheaders",
    "rest_framework",
    "apps.common",
    "apps.accounts",
    "apps.clusters",
    "apps.triage",
    "apps.replay",
    "apps.audit",
    "apps.licensing",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "corsheaders.middleware.CorsMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "apps.common.middleware.SecurityHeadersMiddleware",
    "apps.common.middleware.RequestSizeLimitMiddleware",
]

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    }
]

POSTGRES_HOST = os.environ.get("POSTGRES_HOST", "").strip()
if POSTGRES_HOST:
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.postgresql",
            "NAME": os.environ.get("POSTGRES_DB", "dlqconsole"),
            "USER": os.environ.get("POSTGRES_USER", "dlqconsole"),
            "PASSWORD": os.environ.get("POSTGRES_PASSWORD", ""),
            "HOST": POSTGRES_HOST,
            "PORT": os.environ.get("POSTGRES_PORT", "5432"),
            "CONN_MAX_AGE": 60,
        }
    }
else:
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": os.environ.get("SQLITE_PATH", str(BASE_DIR / "db.sqlite3")),
        }
    }

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator", "OPTIONS": {"min_length": 10}},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LANGUAGE_CODE = "en-us"
TIME_ZONE = "UTC"
USE_I18N = True
USE_TZ = True

STATIC_URL = "/static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
FRONTEND_DIST = Path(os.environ.get("FRONTEND_DIST", str(BASE_DIR.parent / "frontend" / "dist")))
STATICFILES_DIRS = [FRONTEND_DIST] if FRONTEND_DIST.exists() else []
WHITENOISE_ROOT = str(FRONTEND_DIST) if FRONTEND_DIST.exists() else None
STORAGES = {
    "staticfiles": {
        "BACKEND": "whitenoise.storage.CompressedStaticFilesStorage",
    }
}

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"
SESSION_COOKIE_SECURE = os.environ.get("DJANGO_SESSION_COOKIE_SECURE", "false").lower() in {"1", "true", "yes"}
CSRF_COOKIE_HTTPONLY = False
CSRF_COOKIE_SAMESITE = "Lax"
CSRF_COOKIE_SECURE = SESSION_COOKIE_SECURE
CSRF_FAILURE_VIEW = "apps.common.views.csrf_failure"

SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = "same-origin"
X_FRAME_OPTIONS = "DENY"
SECURE_BROWSER_XSS_FILTER = True

CORS_ALLOW_CREDENTIALS = True
CORS_ALLOWED_ORIGINS = CSRF_TRUSTED_ORIGINS if DEBUG else []

REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "rest_framework.authentication.SessionAuthentication",
    ],
    "DEFAULT_PERMISSION_CLASSES": [
        "rest_framework.permissions.IsAuthenticated",
    ],
    "DEFAULT_RENDERER_CLASSES": [
        "rest_framework.renderers.JSONRenderer",
    ],
    "DEFAULT_PARSER_CLASSES": [
        "rest_framework.parsers.JSONParser",
    ],
    "EXCEPTION_HANDLER": "apps.common.exceptions.api_exception_handler",
    "DEFAULT_THROTTLE_RATES": {
        "login": "10/min",
        "replay": "30/min",
    },
}

DATA_UPLOAD_MAX_MEMORY_SIZE = 1_048_576
FILE_UPLOAD_MAX_MEMORY_SIZE = 1_048_576
DATA_UPLOAD_MAX_NUMBER_FIELDS = 200

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "filters": {
        "redact": {"()": "apps.common.logging.RedactingFilter"},
    },
    "formatters": {
        "standard": {
            "format": "%(asctime)s %(levelname)s %(name)s %(message)s",
        }
    },
    "handlers": {
        "console": {
            "class": "logging.StreamHandler",
            "filters": ["redact"],
            "formatter": "standard",
        }
    },
    "root": {"handlers": ["console"], "level": os.environ.get("LOG_LEVEL", "INFO")},
    "loggers": {
        "django.security": {"handlers": ["console"], "level": "INFO", "propagate": False},
        "apps": {"handlers": ["console"], "level": "INFO", "propagate": False},
    },
}

DLQ_CONSOLE_ENCRYPTION_KEY = os.environ.get("DLQ_CONSOLE_ENCRYPTION_KEY", "")
DLQ_CONSOLE_ADMIN_USERNAME = os.environ.get("DLQ_CONSOLE_ADMIN_USERNAME", "admin")
DLQ_CONSOLE_ADMIN_PASSWORD = os.environ.get("DLQ_CONSOLE_ADMIN_PASSWORD", "")
DLQ_CONSOLE_LICENSE_KEY = os.environ.get("DLQ_CONSOLE_LICENSE_KEY", "")
DLQ_CONSOLE_LICENSE_PUBLIC_KEY = Path(
    os.environ.get(
        "DLQ_CONSOLE_LICENSE_PUBLIC_KEY",
        str(BASE_DIR / "apps" / "licensing" / "keys" / "public_key.pem"),
    )
)
DLQ_CONSOLE_REPLAY_RATE_PER_SEC = float(os.environ.get("DLQ_CONSOLE_REPLAY_RATE_PER_SEC", "10"))
DLQ_CONSOLE_RETRY_HEADER = os.environ.get("DLQ_CONSOLE_RETRY_HEADER", "x-dlq-replay-count")
DLQ_CONSOLE_MAX_SCAN_MESSAGES = int(os.environ.get("DLQ_CONSOLE_MAX_SCAN_MESSAGES", "20000"))
DLQ_CONSOLE_SCAN_PAGE_SIZE = int(os.environ.get("DLQ_CONSOLE_SCAN_PAGE_SIZE", "50"))
DLQ_CONSOLE_MAX_PAYLOAD_BYTES = int(os.environ.get("DLQ_CONSOLE_MAX_PAYLOAD_BYTES", "262144"))
DLQ_CONSOLE_MAX_HEADER_BYTES = int(os.environ.get("DLQ_CONSOLE_MAX_HEADER_BYTES", "16384"))
DLQ_CONSOLE_MAX_BATCH_REPLAY = int(os.environ.get("DLQ_CONSOLE_MAX_BATCH_REPLAY", "2000"))
DLQ_CONSOLE_SCAN_TIMEOUT_SEC = float(os.environ.get("DLQ_CONSOLE_SCAN_TIMEOUT_SEC", "30"))
DLQ_CONSOLE_NEWER_STATE_MAX_MESSAGES = int(os.environ.get("DLQ_CONSOLE_NEWER_STATE_MAX_MESSAGES", "50000"))
DLQ_CONSOLE_NEWER_STATE_TIMEOUT_SEC = float(os.environ.get("DLQ_CONSOLE_NEWER_STATE_TIMEOUT_SEC", "10"))
DLQ_CONSOLE_MAX_GROUP_REPAIR = int(os.environ.get("DLQ_CONSOLE_MAX_GROUP_REPAIR", "1000"))
DLQ_CONSOLE_MAX_CONSUMER_GROUPS = int(os.environ.get("DLQ_CONSOLE_MAX_CONSUMER_GROUPS", "200"))
