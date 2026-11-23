from django.db import models

from apps.tenancy.base import TenantModel


class AuditLog(TenantModel):
    """Bitácora de auditoría (clase A: solo inserción, MODELO_DATOS §16, SEGURIDAD §8).

    ``changes`` guarda solo los campos que cambiaron y que la entidad declaró auditables (§8.5).
    No hay cadena de hashes ni sellado criptográfico (A-14).
    """

    updated_at = None  # tabla de solo inserción: sin columna de actualización

    branch_id = models.UUIDField(null=True, blank=True)
    actor_type = models.CharField(max_length=16, default="membership")  # membership | system
    actor_membership_id = models.UUIDField(null=True, blank=True)
    actor_name_snapshot = models.CharField(max_length=160, blank=True)
    terminal_id = models.CharField(max_length=64, blank=True)
    ip = models.GenericIPAddressField(null=True, blank=True)
    action = models.CharField(max_length=80)
    entity_type = models.CharField(max_length=80)
    entity_id = models.CharField(max_length=64, blank=True)
    changes = models.JSONField(default=dict, blank=True)
    reason = models.CharField(max_length=300, blank=True)
    authorized_by_membership_id = models.UUIDField(null=True, blank=True)
    request_id = models.CharField(max_length=64, blank=True)
    result = models.CharField(max_length=16, default="ok")

    class Meta:
        db_table = "audit_log"
        indexes = [models.Index(fields=["tenant_id", "created_at"], name="audit_log_tenant_time_idx")]

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise PermissionError("audit_log es de solo inserción")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise PermissionError("audit_log es de solo inserción")
