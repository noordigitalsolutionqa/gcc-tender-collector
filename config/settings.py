import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
DEBUG = os.environ.get("GCC_DEBUG", "1") == "1"
SECRET_KEY = os.environ.get("GCC_SECRET_KEY") or (
    "local-development-only" if DEBUG else os.environ["GCC_SECRET_KEY"]
)
ALLOWED_HOSTS = os.environ.get("GCC_HOSTS", "localhost,127.0.0.1").split(",")
ROOT_URLCONF = "config.urls"
INSTALLED_APPS = [
    "django.contrib.admin", "django.contrib.auth", "django.contrib.contenttypes",
    "django.contrib.sessions", "django.contrib.messages", "django.contrib.staticfiles",
    "tenders",
]
MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]
TEMPLATES = [{
    "BACKEND": "django.template.backends.django.DjangoTemplates",
    "APP_DIRS": True,
    "OPTIONS": {"context_processors": [
        "django.template.context_processors.request",
        "django.contrib.auth.context_processors.auth",
        "django.contrib.messages.context_processors.messages",
    ]},
}]
DATABASES = {"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": BASE_DIR / "db.sqlite3"}}
if os.environ.get("GCC_DB_NAME"):
    DATABASES["default"] = {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": os.environ["GCC_DB_NAME"],
        "USER": os.environ.get("GCC_DB_USER", ""),
        "PASSWORD": os.environ.get("GCC_DB_PASSWORD", ""),
        "HOST": os.environ.get("GCC_DB_HOST", "localhost"),
        "PORT": os.environ.get("GCC_DB_PORT", "5432"),
    }
USE_TZ = True
TIME_ZONE = "UTC"
STATIC_URL = "/static/"
STATIC_ROOT = BASE_DIR / "static"
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
LOGIN_URL = "/accounts/login/"

LOGIN_REDIRECT_URL = "/account/"
LOGOUT_REDIRECT_URL = "/"

GCC_SITE_URL = os.environ.get("GCC_SITE_URL", "").rstrip("/")
GCC_DIGEST_ENABLED = os.environ.get("GCC_DIGEST_ENABLED", "0") == "1"
EMAIL_HOST = os.environ.get("GCC_SMTP_HOST", "localhost")
EMAIL_PORT = int(os.environ.get("GCC_SMTP_PORT", "587"))
EMAIL_HOST_USER = os.environ.get("GCC_SMTP_USER", "")
EMAIL_HOST_PASSWORD = os.environ.get("GCC_SMTP_PASSWORD", "")
EMAIL_USE_TLS = os.environ.get("GCC_SMTP_TLS", "1") == "1"
EMAIL_TIMEOUT = 20
DEFAULT_FROM_EMAIL = os.environ.get("GCC_FROM_EMAIL", "tenders@localhost")
