"""Entidades del módulo ``core`` necesarias en la fase 0 para demostrar el aislamiento.

Son entidades reales de MODELO_DATOS §3 en su forma mínima; el resto (roles, perfiles, sesiones...)
llega en las fases 1 y 2.
"""
from django.contrib.postgres.fields import ArrayField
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


# ---------------------------------------------------------------- semilla de un restaurante (fase 1)
class Role(TenantModel):
    """Rol del restaurante; los roles base se copian al crearlo (MATRIZ_ROLES_PERMISOS)."""

    name = models.CharField(max_length=80)
    base_code = models.CharField(max_length=3, blank=True)
    is_system = models.BooleanField(default=False)
    is_locked = models.BooleanField(default=False)

    class Meta:
        db_table = "roles"
        constraints = [models.UniqueConstraint(fields=["tenant_id", "name"], name="roles_tenant_name_uniq")]


class MembershipBranchRole(TenantModel):
    membership = models.ForeignKey(Membership, on_delete=models.PROTECT, db_constraint=False, related_name="branch_roles")
    branch = models.ForeignKey(Branch, on_delete=models.PROTECT, db_constraint=False, related_name="member_roles")
    role = models.ForeignKey(Role, on_delete=models.PROTECT, db_constraint=False, related_name="assignments")

    class Meta:
        db_table = "membership_branch_roles"
        constraints = [models.UniqueConstraint(fields=["membership", "branch", "role"], name="mbr_uniq")]


class EmployeeProfile(TenantModel):
    """Datos personales del empleado (acceso por permiso ``core.user.view``)."""

    membership = models.ForeignKey(Membership, on_delete=models.PROTECT, db_constraint=False, related_name="profiles")
    full_name = models.CharField(max_length=160)
    phone = models.CharField(max_length=32, blank=True)
    national_id = models.CharField(max_length=32, blank=True)
    hire_date = models.DateField(null=True, blank=True)
    notes = models.TextField(blank=True)

    class Meta:
        db_table = "employee_profiles"
        constraints = [models.UniqueConstraint(fields=["tenant_id", "membership"], name="employee_profile_uniq")]


class TenantSetting(TenantModel):
    key = models.CharField(max_length=64)
    value = models.JSONField(default=dict)

    class Meta:
        db_table = "tenant_settings"
        constraints = [models.UniqueConstraint(fields=["tenant_id", "key"], name="tenant_settings_key_uniq")]


class PaymentMethod(TenantModel):
    """Métodos de tarjeta y QR son registro manual (A-05, A-13)."""

    code = models.CharField(max_length=16)  # cash, card, qr, transfer, other
    name = models.CharField(max_length=60)
    is_active = models.BooleanField(default=True)
    requires_reference = models.BooleanField(default=False)

    class Meta:
        db_table = "payment_methods"
        constraints = [models.UniqueConstraint(fields=["tenant_id", "code"], name="payment_methods_code_uniq")]


class Permission(models.Model):
    """Catálogo GLOBAL de permisos (solo lectura en ejecución). Se vuelca desde ``catalog.py``."""

    code = models.CharField(primary_key=True, max_length=80)
    default_roles = ArrayField(models.CharField(max_length=3), default=list)

    class Meta:
        db_table = "permissions"

    def __str__(self):
        return self.code


class RolePermission(TenantModel):
    role = models.ForeignKey(Role, on_delete=models.CASCADE, db_constraint=False, related_name="grants")
    permission = models.ForeignKey(
        Permission, on_delete=models.PROTECT, db_column="permission_code", related_name="+", db_constraint=False
    )
    limit_value = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)  # tope de autorización

    class Meta:
        db_table = "role_permissions"
        constraints = [models.UniqueConstraint(fields=["role", "permission"], name="role_permission_uniq")]
