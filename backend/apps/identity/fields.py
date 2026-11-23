from django.db import models


class CIEmail(models.EmailField):
    """Correo insensible a mayúsculas (columna ``citext``; la extensión se crea en el script de inicio)."""

    def db_type(self, connection):
        return "citext"
