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


# ---------------------------------------------------------------- terminales y PIN (SEGURIDAD §2.3, P-26)
class Device(TenantModel):
    """Terminal vinculada por un administrador. Del token solo se guarda el hash; revocar no borra."""

    class Kind(models.TextChoices):
        POS = "pos"
        WAITER = "waiter"
        KDS = "kds"
        DISPLAY = "display"

    branch = models.ForeignKey(Branch, on_delete=models.PROTECT, db_constraint=False, related_name="devices")
    name = models.CharField(max_length=80)
    kind = models.CharField(max_length=8, choices=Kind.choices, default=Kind.POS)
    token_hash = models.CharField(max_length=64)
    last_seen_at = models.DateTimeField(null=True, blank=True)
    locked_until = models.DateTimeField(null=True, blank=True)  # contador C
    revoked_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "devices"


class MembershipPin(TenantModel):
    """PIN por restaurante (no por identidad). ``blocked_at``: contador B, solo lo levanta un administrador."""

    membership = models.ForeignKey(Membership, on_delete=models.PROTECT, db_constraint=False, related_name="pins")
    pin_hash = models.CharField(max_length=256)
    set_at = models.DateTimeField()
    blocked_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "membership_pins"
        constraints = [models.UniqueConstraint(fields=["membership"], name="membership_pin_uniq")]


class PinTerminalState(TenantModel):
    """Contador A: fallos consecutivos de una persona en una terminal."""

    membership = models.ForeignKey(Membership, on_delete=models.PROTECT, db_constraint=False, related_name="+")
    device = models.ForeignKey(Device, on_delete=models.PROTECT, db_constraint=False, related_name="+")
    consecutive_fails = models.PositiveIntegerField(default=0)
    lock_count = models.PositiveIntegerField(default=0)
    locked_until = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "pin_terminal_states"
        constraints = [models.UniqueConstraint(fields=["membership", "device"], name="pin_terminal_state_uniq")]


class PinAttempt(TenantModel):
    """Intentos de PIN (solo inserción): base de los contadores B y C."""

    updated_at = None
    membership_id = models.UUIDField(null=True, blank=True)
    device = models.ForeignKey(Device, on_delete=models.PROTECT, db_constraint=False, related_name="+")
    success = models.BooleanField()
    at = models.DateTimeField()

    class Meta:
        db_table = "pin_attempts"
        indexes = [
            models.Index(fields=["tenant_id", "device", "at"], name="pin_attempt_device_idx"),
            models.Index(fields=["tenant_id", "membership_id", "at"], name="pin_attempt_member_idx"),
        ]


# ---------------------------------------------------------------- notificaciones internas
class Notification(TenantModel):
    updated_at = None
    kind = models.CharField(max_length=60)
    title = models.CharField(max_length=160)
    body = models.CharField(max_length=400, blank=True)
    severity = models.CharField(max_length=10, default="info")  # info | warning | critical
    dedup_key = models.CharField(max_length=200)
    required_permission = models.CharField(max_length=80, blank=True)  # "" = todos los miembros
    branch_id = models.UUIDField(null=True, blank=True)

    class Meta:
        db_table = "notifications"
        constraints = [models.UniqueConstraint(fields=["tenant_id", "dedup_key"], name="notification_dedup_uniq")]
        indexes = [models.Index(fields=["tenant_id", "created_at"], name="notification_time_idx")]


class NotificationRead(TenantModel):
    updated_at = None
    notification = models.ForeignKey(Notification, on_delete=models.CASCADE, db_constraint=False, related_name="reads")
    membership = models.ForeignKey(Membership, on_delete=models.PROTECT, db_constraint=False, related_name="+")

    class Meta:
        db_table = "notification_reads"
        constraints = [models.UniqueConstraint(fields=["notification", "membership"], name="notification_read_uniq")]
