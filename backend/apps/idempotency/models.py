from django.db import models

from apps.tenancy.base import TenantModel


class IdempotencyKey(TenantModel):
    """Llaves temporales de idempotencia (72 h, P-06). Las llaves permanentes viven en las filas de negocio."""

    scope = models.CharField(max_length=80)
    key = models.CharField(max_length=128)
    request_hash = models.CharField(max_length=64)
    response_status = models.IntegerField(null=True, blank=True)
    response_body = models.JSONField(null=True, blank=True)
    expires_at = models.DateTimeField()

    class Meta:
        db_table = "idempotency_keys"
        constraints = [models.UniqueConstraint(fields=["tenant_id", "scope", "key"], name="idem_scope_key_uniq")]
        indexes = [models.Index(fields=["expires_at"], name="idem_expires_idx")]
