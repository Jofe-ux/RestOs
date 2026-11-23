"""Idempotencia de escrituras reintentables (RN-IDEM, P-06).

``begin`` reserva la llave (INSERT ... ON CONFLICT). Si ya existe con el MISMO hash devuelve la respuesta
guardada (o ``in_progress`` si aún no terminó); con hash distinto lanza ``IdempotencyConflict``.
La reserva y la operación comparten transacción: si la operación falla, la reserva se revierte.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import timedelta

from django.db import connection
from django.utils import timezone

from apps.tenancy.context import get_current_tenant_id

from .models import IdempotencyKey

TTL = timedelta(hours=72)


class IdempotencyConflict(Exception):
    """La misma llave se reutilizó con un cuerpo distinto."""


@dataclass
class Replay:
    status: int | None
    body: object
    in_progress: bool


def hash_request(payload) -> str:
    return hashlib.sha256(json.dumps(payload, sort_keys=True, default=str).encode()).hexdigest()


def begin(scope: str, key: str, payload) -> Replay | None:
    """``None`` = primera vez (continuar con la operación). ``Replay`` = ya procesada."""
    tenant_id = get_current_tenant_id()
    digest = hash_request(payload)
    now = timezone.now()
    with connection.cursor() as cur:
        cur.execute(
            "insert into idempotency_keys (id, tenant_id, created_at, updated_at, scope, key, request_hash, expires_at) "
            "values (gen_random_uuid(), %s, %s, %s, %s, %s, %s, %s) on conflict (tenant_id, scope, key) do nothing",
            [tenant_id, now, now, scope, key, digest, now + TTL],
        )
        created = cur.rowcount == 1
    if created:
        return None
    row = IdempotencyKey.objects.get(scope=scope, key=key)
    if row.request_hash != digest:
        raise IdempotencyConflict(f"La llave {key!r} ya se usó con otro contenido.")
    return Replay(row.response_status, row.response_body, in_progress=row.response_status is None)


def finish(scope: str, key: str, status: int, body) -> None:
    IdempotencyKey.objects.filter(scope=scope, key=key).update(response_status=status, response_body=body)


def purge_expired() -> int:
    """Tarea de mantenimiento (rol de mantenimiento, fuera del contexto de un tenant)."""
    return IdempotencyKey.unscoped.filter(expires_at__lt=timezone.now()).delete()[0]
