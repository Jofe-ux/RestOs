"""Ajustes de pruebas: misma topología de roles que producción, base restoos_test y Redis lógico 1."""
from .base import *  # noqa: F401,F403
from .base import REDIS_URL, _db

DATABASES = {
    "default": _db("DB_APP_USER", "RESTOOS_APP_PASSWORD", "DB_TEST_NAME"),
    "platform": _db("DB_PLATFORM_USER", "RESTOOS_PLATFORM_PASSWORD", "DB_TEST_NAME"),
}
CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.redis.RedisCache",
        "LOCATION": REDIS_URL.rsplit("/", 1)[0] + "/1",
        "KEY_PREFIX": "restoos-test",
    }
}
DEBUG = False
SESSION_COOKIE_SECURE = False
CSRF_COOKIE_SECURE = False
CHANNEL_LAYERS = {
    "default": {
        "BACKEND": "channels_redis.core.RedisChannelLayer",
        "CONFIG": {"hosts": [{"address": REDIS_URL.rsplit("/", 1)[0] + "/1", "socket_timeout": None}]},
    }
}
LOGIN_THROTTLE_RATE = "100000/min"  # una prueba dedicada la reduce con override_settings
EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"
ACCOUNT_EMAIL_IN_BACKGROUND = False
