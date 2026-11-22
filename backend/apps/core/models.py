"""Entidades del módulo ``core`` necesarias en la fase 0 para demostrar el aislamiento.

Son entidades reales de MODELO_DATOS §3 en su forma mínima; el resto (roles, perfiles, sesiones...)
llega en las fases 1 y 2.
"""
from django.db import models

from apps.tenancy.base import TenantModel


class Branch(TenantModel):
    """Sucursal (tabla de tenant, ámbito tenant)."""

    name = models.CharField(max_length=120)
    code = models.CharField(max_length=24)
    is_active = models.BooleanField(default=True)

    class Meta:
        db_table = "branches"
        constraints = [models.UniqueConstraint(fields=["tenant_id", "code"], name="branches_tenant_code_uniq")]


class Membership(TenantModel):
    """Relación persona–tenant (mínima: sin identidad global todavía)."""

    class Status(models.TextChoices):
        INVITED = "invited"
        ACTIVE = "active"
        SUSPENDED = "suspended"
        ENDED = "ended"

    display_name = models.CharField(max_length=160)
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.ACTIVE)

    class Meta:
        db_table = "memberships"


class BranchSetting(TenantModel):
    """Ajuste de sucursal. Hija de ``Branch`` con clave foránea COMPUESTA (tenant_id, branch_id)."""

    # La restricción real es compuesta y se crea en la migración; Django no la modela.
    branch = models.ForeignKey(Branch, on_delete=models.PROTECT, db_constraint=False, related_name="settings")
    key = models.CharField(max_length=64)
    value = models.JSONField(default=dict)

    class Meta:
        db_table = "branch_settings"
        constraints = [models.UniqueConstraint(fields=["branch", "key"], name="branch_settings_branch_key_uniq")]
