"""Ajustes SOLO para ejecutar migraciones (DDL) como restoos_owner.

La aplicación nunca usa estas credenciales en ejecución. Uso:

    python manage.py migrate --settings=config.settings.migrate

Con DB_NAME=restoos_test se migra la base de pruebas.
"""
from .base import *  # noqa: F401,F403
from .base import _db

DATABASES = {
    "default": _db("DB_OWNER_USER", "RESTOOS_OWNER_PASSWORD"),
    "platform": _db("DB_OWNER_USER", "RESTOOS_OWNER_PASSWORD"),
}
