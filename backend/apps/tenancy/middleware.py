"""Middleware de contexto de tenant (docs/MODELO_MULTI_TENANT.md §5).

Orden obligatorio para cada petición con sesión de tenant:

1. Leer ``tenant_id`` y ``membership_id`` de la sesión del servidor (Redis). NO se consulta ninguna
   tabla tenant antes de fijar el contexto.
2. Abrir una transacción y fijar ``app.tenant_id`` con ``set_config(..., true)``.
3. REVALIDAR con RLS activa: la membresía existe y está activa y el tenant sigue activo.
4. Solo entonces se ejecuta la vista.

Una petición sin sesión de tenant no abre transacción ni fija contexto: cualquier consulta de
negocio devuelve cero filas (RLS) o falla de forma explícita en el ORM.
"""
from __future__ import annotations

import uuid
from dataclasses import dataclass

from django.db import connections, transaction
from django.http import JsonResponse

from .context import apply_db_context, reset_request_context, set_request_context


@dataclass(frozen=True)
class TenantContext:
    tenant_id: uuid.UUID
    membership_id: uuid.UUID


def _parse(value) -> uuid.UUID | None:
    try:
        return uuid.UUID(str(value))
    except (ValueError, TypeError, AttributeError):
        return None


def _revalidate(using: str) -> bool:
    """Con el contexto ya fijado: membresía activa y tenant activo (leído por la vista del propio tenant)."""
    with connections[using].cursor() as cursor:
        cursor.execute(
            "select exists(select 1 from memberships where id = nullif(current_setting('app.membership_id', true), '')::uuid "
            "and status = 'active') and exists(select 1 from tenant_self_view where status = 'active')"
        )
        return bool(cursor.fetchone()[0])


class TenantContextMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        request.tenant_ctx = None
        session = getattr(request, "session", None)
        tenant_id = _parse(session.get("tenant_id")) if session is not None else None
        membership_id = _parse(session.get("membership_id")) if session is not None else None
        if not (tenant_id and membership_id):
            return self.get_response(request)

        tokens = set_request_context(tenant_id, membership_id)
        try:
            with transaction.atomic(using="default"):
                apply_db_context("default", tenant_id, membership_id)
                if not _revalidate("default"):
                    transaction.set_rollback(True, using="default")
                    invalid = True
                else:
                    invalid = False
                    request.tenant_ctx = TenantContext(tenant_id, membership_id)
                    response = self.get_response(request)
                    if response.status_code >= 400:
                        # Un error no deja escrituras a medias (DRF convierte excepciones en respuestas).
                        transaction.set_rollback(True, using="default")
        finally:
            reset_request_context(tokens)
        if invalid:
            request.session.flush()
            return JsonResponse({"code": "session_invalid", "message": "Sesión no válida."}, status=401)
        return response
