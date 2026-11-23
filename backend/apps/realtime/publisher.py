"""Publicación del outbox hacia Redis (difusión en vivo). La FUENTE de reanudación es PostgreSQL.

Un publicador por flujo (bloqueo consultivo transaccional) lee en orden las filas sin publicar y las envía
al grupo de Channels; si Redis falla, las filas quedan sin publicar y un barrido posterior las envía:
no se pierde ningún evento confirmado (TIEMPO_REAL §2.3, §12).
"""
from __future__ import annotations

from asgiref.sync import async_to_sync
from channels.layers import get_channel_layer
from django.db import connection
from django.utils import timezone

from apps.tenancy.context import get_current_tenant_id, tenant_context
from apps.tenancy.services import list_active_tenant_ids

from .models import OutboxEvent
from .services import _to_message


def group_for(tenant_id, stream_key: str) -> str:
    """El grupo de difusión sigue el mismo esquema que el consumidor: ``t.<tenant>.<canal>``."""
    channel = "tenant" if stream_key == "t" else stream_key.replace(":", ".")
    return f"t.{tenant_id}.{channel}"


def publish_stream(stream_key: str, batch: int = 200) -> int:
    """Publica en orden los eventos pendientes de un flujo (dentro del contexto del tenant)."""
    tenant_id = get_current_tenant_id()
    with connection.cursor() as cursor:
        cursor.execute("select pg_try_advisory_xact_lock(hashtextextended(%s, 0))", [f"{tenant_id}:{stream_key}"])
        if not cursor.fetchone()[0]:
            return 0  # otro publicador atiende este flujo
    layer = get_channel_layer()
    sent = 0
    rows = list(OutboxEvent.objects.filter(stream_key=stream_key, published_at__isnull=True).order_by("seq")[:batch])
    for row in rows:
        row.publish_attempts += 1
        try:
            async_to_sync(layer.group_send)(group_for(tenant_id, stream_key), {"type": "event.message", "payload": _to_message(row)})
        except Exception:  # noqa: BLE001  Redis caído: se conserva en la base y se reintenta; el orden NO se salta
            OutboxEvent.unscoped.filter(pk=row.pk).update(publish_attempts=row.publish_attempts)
            break
        OutboxEvent.unscoped.filter(pk=row.pk).update(published_at=timezone.now(), publish_attempts=row.publish_attempts)
        sent += 1
    return sent


def publish_tenant(tenant_id) -> int:
    total = 0
    with tenant_context(tenant_id):
        streams = list(
            OutboxEvent.objects.filter(published_at__isnull=True).values_list("stream_key", flat=True).distinct()
        )
    for stream_key in sorted(streams):
        with tenant_context(tenant_id):
            total += publish_stream(stream_key)
    return total


def publish_all() -> int:
    """Barrido de plataforma: enumera tenants (solo tablas de plataforma) y publica cada uno con su contexto."""
    return sum(publish_tenant(t) for t in list_active_tenant_ids())
