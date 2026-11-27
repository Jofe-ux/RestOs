"""Identidad global (tablas de PLATAFORMA, sin RLS): solo credenciales, ningún dato personal (MODELO_DATOS §3).

El rol de aplicación no puede leer estas tablas; la autenticación usa las funciones ``auth.*``.
"""

from django.contrib.postgres.fields import ArrayField
from django.db import models

from apps.tenancy.base import new_uuid

from .fields import CIEmail


class Identity(models.Model):
    class Status(models.TextChoices):
        ACTIVE = "active"
        LOCKED = "locked"
        DISABLED = "disabled"

    id = models.UUIDField(primary_key=True, default=new_uuid, editable=False)
    email = CIEmail(unique=True)
    password_hash = models.CharField(max_length=256)
    mfa_secret_enc = models.TextField(blank=True, default="")
    mfa_enabled = models.BooleanField(default=False)
    mfa_last_step = models.BigIntegerField(default=0, db_default=0)  # un código no sirve dos veces
    mfa_recovery_hashes = ArrayField(models.CharField(max_length=64), null=True, blank=True)
    session_version = models.PositiveIntegerField(default=1, db_default=1)  # cambiarla cierra todas las sesiones
    email_verified_at = models.DateTimeField(null=True, blank=True)
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.ACTIVE)
    password_changed_at = models.DateTimeField(null=True, blank=True)
    failed_login_count = models.IntegerField(default=0)
    locked_until = models.DateTimeField(null=True, blank=True)
    last_login_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "identities"

    def __str__(self):
        return str(self.id)


class IdentityMembership(models.Model):
    """Índice de plataforma mantenido por un trigger de ``memberships``; no se escribe desde la aplicación."""

    id = models.UUIDField(primary_key=True, default=new_uuid, editable=False)
    identity = models.ForeignKey(Identity, on_delete=models.CASCADE, related_name="memberships")
    membership_id = models.UUIDField(unique=True)
    tenant_id = models.UUIDField()
    tenant_display_name = models.CharField(max_length=160)
    status = models.CharField(max_length=16)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "identity_memberships"
        indexes = [models.Index(fields=["identity"], name="idm_identity_idx")]

    def __str__(self):
        return str(self.membership_id)
