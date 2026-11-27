"""Personal de la plataforma: identidad SEPARADA de ``identities`` (SEGURIDAD §2.1)."""
from django.db import models

from apps.tenancy.base import new_uuid


class PlatformUser(models.Model):
    class Role(models.TextChoices):
        SUPERADMIN = "superadmin"
        BILLING = "billing"
        SUPPORT = "support"
        AUDITOR = "auditor"

    id = models.UUIDField(primary_key=True, default=new_uuid, editable=False)
    email = models.EmailField(unique=True)  # se guarda siempre en minúsculas
    password_hash = models.CharField(max_length=256)
    role = models.CharField(max_length=16, choices=Role.choices)
    totp_secret_enc = models.TextField()  # el segundo factor es obligatorio
    totp_last_step = models.BigIntegerField(default=0)
    is_active = models.BooleanField(default=True)
    failed_login_count = models.PositiveIntegerField(default=0)
    locked_until = models.DateTimeField(null=True, blank=True)
    last_login_at = models.DateTimeField(null=True, blank=True)
    session_version = models.PositiveIntegerField(default=1)  # cambiarla cierra todas sus sesiones
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "platform_users"
        constraints = [
            models.CheckConstraint(condition=~models.Q(totp_secret_enc=""), name="platform_user_totp_required")
        ]

    def __str__(self):
        return str(self.id)
