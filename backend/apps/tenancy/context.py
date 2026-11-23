"""Contexto de tenant: variable de contexto (ORM) + variable de sesión de PostgreSQL (RLS).

Reglas (docs/MODELO_MULTI_TENANT.md §5):

* ``set_config('app.tenant_id', ..., true)`` equivale a ``SET LOCAL``: dura solo la transacción,
  por lo que no se filtra entre peticiones aunque la conexión se reutilice.
* El contexto se fija SIEMPRE dentro de una transacción explícita.
* El tenant sale de la sesión autenticada, nunca de datos que envía el cliente.
"""
from __future__ import annotations

import uuid
from contextlib import contextmanager
from contextvars import ContextVar

from django.db import connections, transaction

from .hooks import run_pre_commit, run_reset

_current_tenant: ContextVar[uuid.UUID | None] = ContextVar("current_tenant", default=None)
_current_membership: ContextVar[uuid.UUID | None] = ContextVar("current_membership", default=None)


# Metadatos de la petición para auditoría (ip, request_id, terminal); los fija el middleware.
request_meta: ContextVar[dict | None] = ContextVar("request_meta", default=None)


class TenantContextMissing(RuntimeError):
    """Se intentó una consulta de negocio sin contexto de tenant."""


def get_current_tenant_id() -> uuid.UUID | None:
    return _current_tenant.get()


def get_current_membership_id() -> uuid.UUID | None:
    return _current_membership.get()


def apply_db_context(using: str, tenant_id: uuid.UUID, membership_id: uuid.UUID | None = None) -> None:
    """Fija las variables de sesión de PostgreSQL. Debe llamarse DENTRO de una transacción."""
    connection = connections[using]
    if not connection.in_atomic_block:
        raise RuntimeError("El contexto de tenant solo puede fijarse dentro de una transacción.")
    with connection.cursor() as cursor:
        cursor.execute(
            "select set_config('app.tenant_id', %s, true), set_config('app.membership_id', %s, true)",
            [str(tenant_id), str(membership_id) if membership_id else ""],
        )


def revalidate_membership(using: str = "default") -> bool:
    """Con el contexto ya fijado: membresía activa y tenant activo (vista del propio tenant).

    Se ejecuta en CADA petición y en cada conexión WebSocket, antes de cualquier consulta de negocio.
    """
    with connections[using].cursor() as cursor:
        cursor.execute(
            "select exists(select 1 from memberships where id = nullif(current_setting('app.membership_id', true), '')::uuid "
            "and status = 'active') and exists(select 1 from tenant_self_view where status = 'active')"
        )
        return bool(cursor.fetchone()[0])


@contextmanager
def tenant_context(tenant_id: uuid.UUID, membership_id: uuid.UUID | None = None, using: str = "default"):
    """Abre una transacción con el contexto de un único tenant (consumidores, tareas, pruebas)."""
    tenant_id = uuid.UUID(str(tenant_id))
    membership_id = uuid.UUID(str(membership_id)) if membership_id else None
    token_t = _current_tenant.set(tenant_id)
    token_m = _current_membership.set(membership_id)
    run_reset()
    try:
        with transaction.atomic(using=using):
            apply_db_context(using, tenant_id, membership_id)
            yield
            run_pre_commit(using)  # solo si el cuerpo terminó sin error: el outbox toma su contador al final
    finally:
        run_reset()
        _current_tenant.reset(token_t)
        _current_membership.reset(token_m)


def set_request_context(tenant_id: uuid.UUID, membership_id: uuid.UUID):
    """Para el middleware: devuelve los tokens necesarios para restaurar las variables de contexto."""
    return _current_tenant.set(tenant_id), _current_membership.set(membership_id)


def reset_request_context(tokens) -> None:
    _current_tenant.reset(tokens[0])
    _current_membership.reset(tokens[1])
