"""Configuración base de RestoOS (monolito modular).

Dos alias de base de datos hablan con la MISMA base PostgreSQL pero con roles distintos
(docs/MODELO_MULTI_TENANT.md §4):

* ``default``  -> restoos_app      (sujeto a RLS; peticiones de tenant)
* ``platform`` -> restoos_platform (solo tablas de plataforma)

Una operación lógica nunca abarca ambos alias en la misma transacción.
"""
import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent.parent


def env(name: str, default: str | None = None) -> str:
    value = os.environ.get(name, default)
    if value is None:
        raise RuntimeError(f"Falta la variable de entorno {name}")
    return value


SECRET_KEY = env("DJANGO_SECRET_KEY")
DEBUG = env("DJANGO_DEBUG", "0") == "1"
ALLOWED_HOSTS = [h for h in env("DJANGO_ALLOWED_HOSTS", "localhost").split(",") if h]

INSTALLED_APPS = [
    "corsheaders",
    "channels",
    "rest_framework",
    "drf_spectacular",
    "apps.tenancy",
    "apps.core",
    "apps.identity",
    "apps.billing",
    "apps.provisioning",
    "apps.platform_admin",
    "apps.audit",
    "apps.realtime",
    "apps.idempotency",
]

MIDDLEWARE = [
    "corsheaders.middleware.CorsMiddleware",
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    # Fija el contexto de tenant dentro de una transacción y revalida la membresía (MODELO_MULTI_TENANT §5).
    "apps.tenancy.middleware.TenantContextMiddleware",
    # Estado de la suscripcion y modulos; debe ir despues del contexto de tenant.
    "apps.billing.middleware.SubscriptionMiddleware",
]

ROOT_URLCONF = "config.urls"
ASGI_APPLICATION = "config.asgi.application"
WSGI_APPLICATION = "config.wsgi.application"
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"


def _db(user_var: str, password_var: str, name_var: str = "DB_NAME") -> dict:
    return {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": env(name_var, "restoos"),
        "USER": env(user_var),
        "PASSWORD": env(password_var),
        "HOST": env("DB_HOST", "db"),
        "PORT": env("DB_PORT", "5432"),
        # Conexiones persistentes: hacen que ISO-12 (no heredar contexto) sea una prueba real.
        "CONN_MAX_AGE": int(env("DB_CONN_MAX_AGE", "60")),
        # Preparado para PgBouncer en modo transacción (se valida después, ver ARQUITECTURA §12).
        "DISABLE_SERVER_SIDE_CURSORS": True,
        # El contexto de tenant lo gestiona el middleware con una transacción explícita.
        "ATOMIC_REQUESTS": False,
        # Con PgBouncer en modo transacción no se pueden usar sentencias preparadas del lado del servidor.
        "OPTIONS": {"prepare_threshold": None} if env("DB_POOLER", "0") == "1" else {},
    }


DATABASES = {
    "default": _db("DB_APP_USER", "RESTOOS_APP_PASSWORD"),
    "platform": _db("DB_PLATFORM_USER", "RESTOOS_PLATFORM_PASSWORD"),
}
DATABASE_ROUTERS = ["apps.tenancy.routers.PlatformRouter"]

REDIS_URL = env("REDIS_URL", "redis://redis:6379/0")
CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.redis.RedisCache",
        "LOCATION": REDIS_URL,
        "KEY_PREFIX": "restoos",
    }
}
# Sesiones del servidor en Redis (P-01): cookie HttpOnly, Secure fuera de desarrollo.
SESSION_ENGINE = "django.contrib.sessions.backends.cache"
SESSION_COOKIE_NAME = "restoos_sid"
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"
SESSION_COOKIE_SECURE = not DEBUG
PASSWORD_HASHERS = [
    "django.contrib.auth.hashers.Argon2PasswordHasher",
    "django.contrib.auth.hashers.PBKDF2PasswordHasher",
]
LOGIN_THROTTLE_RATE = "20/min"
# Propietario y administrador no tienen permisos hasta activar y usar el segundo factor (P-17).
MFA_REQUIRED_FOR_ADMINS = True
# Correo: en desarrollo se imprime en consola. El proveedor real es una decisión pendiente (O-08).
EMAIL_BACKEND = env("DJANGO_EMAIL_BACKEND", "django.core.mail.backends.console.EmailBackend")
# La recuperación envía en segundo plano para no revelar, por la demora, si la cuenta existe.
ACCOUNT_EMAIL_IN_BACKGROUND = True
DEFAULT_FROM_EMAIL = env("DJANGO_DEFAULT_FROM_EMAIL", "no-responder@restoos.test")
FRONTEND_URL = env("FRONTEND_URL", "http://localhost:5173")
CSRF_COOKIE_SECURE = not DEBUG
SESSION_COOKIE_AGE = 12 * 3600

CHANNEL_LAYERS = {
    "default": {
        "BACKEND": "channels_redis.core.RedisChannelLayer",
        # La capa de canales espera mensajes con lecturas bloqueantes de varios segundos: el cliente no debe cortarlas
        # (redis-py 8 aplica por defecto un límite de lectura que cerraba las conexiones inactivas).
        "CONFIG": {"hosts": [{"address": REDIS_URL, "socket_timeout": None}]},
    }
}

CORS_ALLOWED_ORIGINS = [o for o in env("DJANGO_CORS_ORIGINS", "").split(",") if o]
CORS_ALLOW_CREDENTIALS = True
CSRF_TRUSTED_ORIGINS = CORS_ALLOWED_ORIGINS

REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": ["apps.tenancy.authentication.TenantSessionAuthentication"],
    "DEFAULT_PERMISSION_CLASSES": [
        "apps.tenancy.permissions.IsTenantMember",
        "apps.core.access.HasDeclaredPermission",  # cada vista declara su permiso
    ],
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
    "UNAUTHENTICATED_USER": None,
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
    "DEFAULT_PARSER_CLASSES": ["rest_framework.parsers.JSONParser"],
}
SPECTACULAR_SETTINGS = {
    "TITLE": "RestoOS API",
    "DESCRIPTION": "API de RestoOS (nombre provisional). Fase 0: base multi-tenant.",
    "VERSION": "0.1.0",
    "SERVE_INCLUDE_SCHEMA": False,
    "ENUM_NAME_OVERRIDES": {"BillingCycleEnum": "apps.billing.models.BillingCycle"},
}

LANGUAGE_CODE = "es"
TIME_ZONE = "UTC"
USE_TZ = True
USE_I18N = True

CELERY_BROKER_URL = REDIS_URL
CELERY_TASK_ALWAYS_EAGER = False
CELERY_BEAT_SCHEDULE = {
    "billing-evaluate-subscriptions": {"task": "billing.evaluate_subscriptions", "schedule": 3600.0},
    "provisioning-sweep": {"task": "provisioning.sweep", "schedule": 300.0},
    "realtime-publish": {"task": "realtime.publish", "schedule": 2.0},
}

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {"context_processors": ["django.template.context_processors.request"]},
    }
]
