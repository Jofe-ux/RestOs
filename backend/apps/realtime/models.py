from django.db import models

from apps.tenancy.base import TenantModel


class TenantEventCounter(TenantModel):
    """Contador de secuencia por flujo (TIEMPO_REAL §2.1). Se incrementa como ÚLTIMO bloqueo de la transacción."""

    stream_key = models.CharField(max_length=120)
    last_seq = models.BigIntegerField(default=0)

    class Meta:
        db_table = "tenant_event_counters"
        constraints = [models.UniqueConstraint(fields=["tenant_id", "stream_key"], name="event_counter_stream_uniq")]


class OutboxEvent(TenantModel):
    """Una fila por canal: ``(tenant_id, stream_key, seq)`` es contigua y está en orden de confirmación."""

    updated_at = None
    stream_key = models.CharField(max_length=120)
    seq = models.BigIntegerField()
    event_id = models.UUIDField()
    branch_id = models.UUIDField(null=True, blank=True)
    entity_type = models.CharField(max_length=80)
    entity_id = models.CharField(max_length=64, blank=True)
    entity_version = models.IntegerField(default=1)
    event_type = models.CharField(max_length=80)
    payload = models.JSONField(default=dict)
    published_at = models.DateTimeField(null=True, blank=True)
    publish_attempts = models.IntegerField(default=0)

    class Meta:
        db_table = "outbox_events"
        constraints = [models.UniqueConstraint(fields=["tenant_id", "stream_key", "seq"], name="outbox_stream_seq_uniq")]
        indexes = [models.Index(fields=["tenant_id", "stream_key", "published_at"], name="outbox_unpublished_idx")]
