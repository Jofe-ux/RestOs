from django.db import models

from .base import new_uuid


class Tenant(models.Model):
    """Tabla de PLATAFORMA (docs/MODELO_DATOS.md §2). Solo la lee/escribe restoos_platform.

    El rol de aplicación solo ve su propia fila mediante la vista ``tenant_self_view``.
    """

    class Status(models.TextChoices):
        PROVISIONING = "provisioning"
        ACTIVE = "active"
        FAILED = "failed_provisioning"
        CLOSED = "closed"

    id = models.UUIDField(primary_key=True, default=new_uuid, editable=False)
    slug = models.SlugField(unique=True)
    trade_name = models.CharField(max_length=160)
    legal_name = models.CharField(max_length=200, blank=True)
    currency = models.CharField(max_length=3, default="BOB")
    timezone = models.CharField(max_length=64, default="America/La_Paz")
    locale = models.CharField(max_length=8, default="es")
    status = models.CharField(max_length=24, choices=Status.choices, default=Status.PROVISIONING)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "tenants"

    def __str__(self):
        return self.trade_name
