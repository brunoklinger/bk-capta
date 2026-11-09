from pathlib import Path
from decimal import Decimal, InvalidOperation
import os
import re
from urllib.parse import urlsplit
from django.core.exceptions import ImproperlyConfigured
from dotenv import load_dotenv
import dj_database_url

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")

# Preserve the local override used in Bloco 1; set both flags False in production.
DEBUG = os.getenv("BKCAPTA_DEBUG", os.getenv("DEBUG", "True")).lower() == "true"
def private_setting(name):
    value = os.getenv(name, "")
    if not value and os.getenv(name + "_FILE"):
        value = Path(os.environ[name + "_FILE"]).read_text().strip()
    return value


SECRET_KEY = private_setting("SECRET_KEY")
if DEBUG:
    SECRET_KEY = SECRET_KEY or "dev-only-change-me"
elif (len(SECRET_KEY) < 50 or len(set(SECRET_KEY)) < 5
      or SECRET_KEY.startswith("django-insecure-")):
    raise ImproperlyConfigured("SECRET_KEY must be a strong random value of at least 50 characters in production.")

ALLOWED_HOSTS = [x.strip() for x in os.getenv(
    "ALLOWED_HOSTS", "127.0.0.1,localhost" if DEBUG else ""
).split(",") if x.strip()]
CSRF_TRUSTED_ORIGINS = [x.strip() for x in os.getenv("CSRF_TRUSTED_ORIGINS", "").split(",") if x.strip()]
if not DEBUG:
    if not ALLOWED_HOSTS or any("*" in host for host in ALLOWED_HOSTS):
        raise ImproperlyConfigured("Set explicit ALLOWED_HOSTS in production; wildcards are not allowed.")
    if not CSRF_TRUSTED_ORIGINS:
        raise ImproperlyConfigured("Set CSRF_TRUSTED_ORIGINS to the public HTTPS origins in production.")
    for origin in CSRF_TRUSTED_ORIGINS:
        parsed = urlsplit(origin)
        if (parsed.scheme != "https" or not parsed.netloc or parsed.path
                or parsed.query or parsed.fragment or parsed.username or "*" in origin):
            raise ImproperlyConfigured("CSRF_TRUSTED_ORIGINS must contain explicit HTTPS origins without a path.")

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "core",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "bkcapta.urls"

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
                "core.commercial.commercial_context",
            ],
        },
    },
]

WSGI_APPLICATION = "bkcapta.wsgi.application"

database_url = private_setting("DATABASE_URL")
if not DEBUG and not database_url.startswith(("postgres://", "postgresql://")):
    raise ImproperlyConfigured("Set DATABASE_URL to a PostgreSQL database in production.")
DATABASES = {
    "default": dj_database_url.parse(
        database_url or f"sqlite:///{BASE_DIR / 'db.sqlite3'}",
        conn_max_age=600,
        conn_health_checks=True,
    )
}

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LANGUAGE_CODE = "pt-br"
TIME_ZONE = "America/Sao_Paulo"
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage"},
}

MEDIA_URL = "/media/"
MEDIA_ROOT = Path(os.getenv("MEDIA_ROOT", str(BASE_DIR / "media")))

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

LOGIN_URL = "login"
LOGIN_REDIRECT_URL = "dashboard"
LOGOUT_REDIRECT_URL = "login"

# A pilot is contracted and activated by the operator; there is no payment API.
BKCAPTA_REQUIRE_APPROVAL = os.getenv(
    "BKCAPTA_REQUIRE_APPROVAL", "False" if DEBUG else "True"
).lower() == "true"
BKCAPTA_SUPPORT_EMAIL = os.getenv("BKCAPTA_SUPPORT_EMAIL", "").strip()
BKCAPTA_SUPPORT_WHATSAPP = os.getenv("BKCAPTA_SUPPORT_WHATSAPP", "5538998918047").strip()
if BKCAPTA_SUPPORT_WHATSAPP and not re.fullmatch(r"55\d{11}", BKCAPTA_SUPPORT_WHATSAPP):
    raise ImproperlyConfigured("BKCAPTA_SUPPORT_WHATSAPP must contain 55, DDD and nine digits.")
try:
    BKCAPTA_MONTHLY_PRICE = Decimal(os.getenv("BKCAPTA_MONTHLY_PRICE", "39.90"))
    if (not BKCAPTA_MONTHLY_PRICE.is_finite() or BKCAPTA_MONTHLY_PRICE <= 0
            or BKCAPTA_MONTHLY_PRICE.as_tuple().exponent < -2):
        raise ValueError
except (InvalidOperation, ValueError):
    raise ImproperlyConfigured("BKCAPTA_MONTHLY_PRICE must be a positive BRL amount with at most two decimals.")
BKCAPTA_CAKTO_CHECKOUT_URL = os.getenv("BKCAPTA_CAKTO_CHECKOUT_URL", "").strip()
if BKCAPTA_CAKTO_CHECKOUT_URL:
    checkout = urlsplit(BKCAPTA_CAKTO_CHECKOUT_URL)
    if (checkout.scheme != "https" or checkout.netloc != "pay.cakto.com.br"
            or not re.fullmatch(r"/[A-Za-z0-9_-]+/?", checkout.path)
            or checkout.query or checkout.fragment):
        raise ImproperlyConfigured("Configure the exact HTTPS pay.cakto.com.br offer URL, without tracking parameters.")

SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")

# The HTTPS proxy must strip client-supplied X-Forwarded-Proto and set it itself.
SECURE_SSL_REDIRECT = not DEBUG
SECURE_REDIRECT_EXEMPT = [r"^health/$"]
SESSION_COOKIE_SECURE = not DEBUG
CSRF_COOKIE_SECURE = not DEBUG
SECURE_HSTS_SECONDS = 0 if DEBUG else 3600
# Enable only when HTTPS is verified for every subdomain and preload is intended.
SECURE_HSTS_INCLUDE_SUBDOMAINS = False
SECURE_HSTS_PRELOAD = False


# Send server-side request exceptions to the platform logs without exposing them to users.
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "handlers": {
        "console": {"class": "logging.StreamHandler"},
    },
    "loggers": {
        "django.request": {
            "handlers": ["console"],
            "level": "ERROR",
            "propagate": False,
        },
    },
}
