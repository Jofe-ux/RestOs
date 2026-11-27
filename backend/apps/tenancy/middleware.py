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

from django.db import transaction
from django.http import JsonResponse
from django.urls import Resolver404, resolve

from .context import apply_db_context, request_meta, reset_request_context, revalidate_membership, set_request_context
from .hooks import run_pre_commit, run_reset, session_is_valid


@dataclass(frozen=True)
class TenantContext:
    tenant_id: uuid.UUID
    membership_id: uuid.UUID


def _parse(value) -> uuid.UUID | None:
    try:
        return uuid.UUID(str(value))
    except (ValueError, TypeError, AttributeError):
        return None


def _is_sessionless(request) -> bool:
    try:
        view = resolve(request.path_info).func
    except Resolver404:
        return False
    cls = getattr(view, "cls", None) or getattr(view, "view_class", None)
    return bool(getattr(cls, "sessionless", False))


class TenantContextMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        request.tenant_ctx = None
        if _is_sessionless(request):
            # Autenticación: no usa la sesión de restaurante. Envolverla en su transacción haría que un intento
            # fallido (respuesta >= 400) revirtiera el contador de bloqueo.
            return self.get_response(request)
        session = getattr(request, "session", None)
        tenant_id = _parse(session.get("tenant_id")) if session is not None else None
        membership_id = _parse(session.get("membership_id")) if session is not None else None
        if not (tenant_id and membership_id):
            return self.get_response(request)

        meta_token = request_meta.set({"ip": request.META.get("REMOTE_ADDR"), "request_id": request.headers.get("X-Request-ID", uuid.uuid4().hex)[:64]})
        tokens = set_request_context(tenant_id, membership_id)
        run_reset()
        try:
            with transaction.atomic(using="default"):
                apply_db_context("default", tenant_id, membership_id)
                if not (revalidate_membership("default") and session_is_valid(request)):
                    transaction.set_rollback(True, using="default")
                    invalid = True
                else:
                    invalid = False
                    request.tenant_ctx = TenantContext(tenant_id, membership_id)
                    response = self.get_response(request)
                    if response.status_code < 400:
                        run_pre_commit("default")
                    if response.status_code >= 400:
                        # Un error no deja escrituras a medias (DRF convierte excepciones en respuestas).
                        transaction.set_rollback(True, using="default")
        finally:
            run_reset()
            reset_request_context(tokens)
            request_meta.reset(meta_token)
        if invalid:
            request.session.flush()
            return JsonResponse({"code": "session_invalid", "message": "Sesión no válida."}, status=401)
        return response
