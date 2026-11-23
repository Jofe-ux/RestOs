"""Outbox transaccional con secuencia por flujo (docs/TIEMPO_REAL.md §2.1–2.3, P-04).

* ``emit`` solo acumula en memoria; nada se escribe hasta ``flush_pending`` (gancho previo al COMMIT).
* ``flush_pending`` ordena los flujos por ``stream_key`` (comparación binaria) y toma sus contadores uno a
  uno con ``SELECT ... FOR UPDATE``: orden determinista, sin interbloqueos entre contadores. El bloqueo se
  mantiene hasta el COMMIT, por lo que ``seq`` queda en orden de confirmación, sin huecos.
* La creación de un contador inexistente usa ``INSERT ... ON CONFLICT DO NOTHING`` seguido de bloqueo.
"""
from __future__ import annotations

import json
import uuid
from contextvars import ContextVar

from django.db import connections
from django.utils import timezone

from apps.tenancy.context import TenantContextMissing, get_current_tenant_id
from apps.tenancy.hooks import register_pre_commit, register_reset

_pending: ContextVar[list | None] = ContextVar("outbox_pending", default=None)


def emit(
    event_type: str,
    entity_type: str,
    entity_id,
    routes: dict[str, dict],
    *,
    entity_version: int = 1,
    branch_id=None,
) -> uuid.UUID:
    """Registra un evento de dominio. ``routes`` = ``{stream_key: carga adaptada a ese canal}``."""
    if get_current_tenant_id() is None:
        raise TenantContextMissing("No se puede emitir un evento sin contexto de tenant.")
    if not routes:
        raise ValueError("Un evento debe tener al menos un flujo de destino.")
    event_id = uuid.uuid4()
    pending = _pending.get()
    if pending is None:
        pending = []
        _pending.set(pending)
    pending.append(
        {
            "event_id": event_id,
            "event_type": event_type,
            "entity_type": entity_type,
            "entity_id": str(entity_id),
            "entity_version": entity_version,
            "branch_id": branch_id,
            "routes": routes,
        }
    )
    return event_id


def discard_pending() -> None:
    _pending.set(None)


def flush_pending(using: str = "default") -> int:
    """Asigna ``seq`` por flujo e inserta las filas. Debe ser lo ÚLTIMO que hace la transacción."""
    pending = _pending.get()
    _pending.set(None)
    if not pending:
        return 0
    tenant_id = get_current_tenant_id()
    by_stream: dict[str, list[tuple[dict, dict]]] = {}
    for event in pending:
        for stream_key, payload in event["routes"].items():
            by_stream.setdefault(stream_key, []).append((event, payload))
    now = timezone.now()
    inserted = 0
    with connections[using].cursor() as cursor:
        for stream_key in sorted(by_stream, key=lambda k: k.encode("utf-8")):  # orden binario determinista
            items = by_stream[stream_key]
            cursor.execute(
                "insert into tenant_event_counters (id, tenant_id, created_at, updated_at, stream_key, last_seq) "
                "values (%s, %s, %s, %s, %s, 0) on conflict (tenant_id, stream_key) do nothing",
                [uuid.uuid4(), tenant_id, now, now, stream_key],
            )
            cursor.execute(
                "select last_seq from tenant_event_counters where tenant_id = %s and stream_key = %s for update",
                [tenant_id, stream_key],
            )
            last = cursor.fetchone()[0]
            cursor.execute(
                "update tenant_event_counters set last_seq = %s, updated_at = %s where tenant_id = %s and stream_key = %s",
                [last + len(items), now, tenant_id, stream_key],
            )
            for offset, (event, payload) in enumerate(items, start=1):
                cursor.execute(
                    "insert into outbox_events (id, tenant_id, created_at, stream_key, seq, event_id, branch_id, entity_type, "
                    "entity_id, entity_version, event_type, payload, publish_attempts) "
                    "values (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s::jsonb,0)",
                    [
                        uuid.uuid4(), tenant_id, now, stream_key, last + offset, event["event_id"], event["branch_id"],
                        event["entity_type"], event["entity_id"], event["entity_version"], event["event_type"],
                        json.dumps(payload),
                    ],
                )
                inserted += 1
    return inserted


def replay(stream_key: str, after_seq: int = 0, limit: int = 500) -> list[dict]:
    """Eventos de un flujo con ``seq > after_seq``, en orden. Es la fuente de reanudación (no Redis)."""
    from .models import OutboxEvent

    rows = OutboxEvent.objects.filter(stream_key=stream_key, seq__gt=after_seq).order_by("seq")[:limit]
    return [_to_message(r) for r in rows]


def stream_head(stream_key: str) -> int:
    from .models import TenantEventCounter

    counter = TenantEventCounter.objects.filter(stream_key=stream_key).first()
    return counter.last_seq if counter else 0


def _to_message(row) -> dict:
    return {
        "event_id": str(row.event_id),
        "type": row.event_type,
        "stream": row.stream_key,
        "seq": row.seq,
        "entity": {"type": row.entity_type, "id": row.entity_id, "version": row.entity_version},
        "occurred_at": row.created_at.isoformat(),
        "data": row.payload,
    }


register_pre_commit(flush_pending)
register_reset(discard_pending)
