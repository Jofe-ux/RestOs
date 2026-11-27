"""Aprovisionamiento (tablas de PLATAFORMA, FLUJOS_OPERATIVOS F1)."""
from django.db import models

from apps.tenancy.base import new_uuid


class ProvisioningJob(models.Model):
    class Status(models.TextChoices):
        REQUESTED = "requested"
        DB_COMMITTED = "db_committed"
        NOTIFIED = "notified"
        COMPLETED = "completed"
        FAILED = "failed"

    id = models.UUIDField(primary_key=True, default=new_uuid, editable=False)
    idempotency_key = models.CharField(max_length=128, unique=True)
    payload_hash = models.CharField(max_length=64)
    tenant_id = models.UUIDField()
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.REQUESTED)
    seed_version = models.PositiveIntegerField()
    attempts = models.PositiveIntegerField(default=0)
    last_error = models.CharField(max_length=500, blank=True)
    requested_by = models.CharField(max_length=120)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "provisioning_jobs"
        indexes = [models.Index(fields=["status", "updated_at"], name="prov_job_pending_idx")]

    def __str__(self):
        return f"{self.idempotency_key}:{self.status}"


class TenantSeedLog(models.Model):
    """Solo inserción: hace idempotente la siembra. Lo escribe la función ``provisioning.seed_tenant``."""

    id = models.UUIDField(primary_key=True, default=new_uuid, editable=False)
    tenant_id = models.UUIDField()
    seed_version = models.PositiveIntegerField()
    applied_at = models.DateTimeField()

    class Meta:
        db_table = "tenant_seed_log"
        constraints = [models.UniqueConstraint(fields=["tenant_id", "seed_version"], name="tenant_seed_uniq")]

    def __str__(self):
        return f"{self.tenant_id}:v{self.seed_version}"


class AuthToken(models.Model):
    """Enlace de un solo uso. Solo se guarda el hash del token."""

    class Kind(models.TextChoices):
        INVITE = "invite"
        RECOVERY = "recovery"
        EMAIL_VERIFY = "email_verify"

    id = models.UUIDField(primary_key=True, default=new_uuid, editable=False)
    kind = models.CharField(max_length=16, choices=Kind.choices)
    identity_id = models.UUIDField(null=True, blank=True)
    tenant_id = models.UUIDField(null=True, blank=True)
    membership_id = models.UUIDField(null=True, blank=True)
    email = models.EmailField()  # destinatario: la plataforma no lee las tablas del tenant
    token_hash = models.CharField(max_length=64, unique=True)
    expires_at = models.DateTimeField()
    used_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "auth_tokens"

    def __str__(self):
        return f"{self.kind}:{self.id}"
