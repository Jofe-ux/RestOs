"""Lo que el lado TENANT sabe de su suscripción: vistas filtradas por el contexto (alias ``default``).

Es la interfaz pública de billing para otros módulos (límites y módulos).
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field

from django.db import connection
from rest_framework.exceptions import APIException

from apps.tenancy.context import TenantContextMissing, get_current_tenant_id

from .states import Policy


@dataclass(frozen=True)
class SubscriptionState:
    status: str | None  # None = sin suscripción
    policy: Policy = field(default_factory=Policy)
    limits: dict = field(default_factory=dict)


class SubscriptionRequired(APIException):
    status_code = 402
    default_code = "subscription_restricted"
    default_detail = {"code": "subscription_restricted", "message": "La suscripción no permite esta operación."}


class LimitReached(APIException):
    status_code = 409
    default_code = "limit_reached"

    def __init__(self, key: str, limit: int):
        super().__init__({"code": "limit_reached", "message": "Se alcanzó el límite del plan.", "key": key, "limit": limit})


def current_state() -> SubscriptionState:
    if get_current_tenant_id() is None:
        raise TenantContextMissing("No se puede consultar la suscripción sin contexto de tenant.")
    with connection.cursor() as cur:
        cur.execute(
            "select status, allow_close_cash, allow_resolve_orders, allow_export, limits from tenant_subscription_view"
        )
        row = cur.fetchone()
    if row is None:
        return SubscriptionState(None)
    limits = json.loads(row[4]) if isinstance(row[4], str) else row[4]
    return SubscriptionState(row[0], Policy(row[1], row[2], row[3]), limits)


def enabled_modules() -> set[str]:
    if get_current_tenant_id() is None:
        raise TenantContextMissing("No se puede consultar los módulos sin contexto de tenant.")
    with connection.cursor() as cur:
        cur.execute("select module_code from tenant_modules_view")
        return {r[0] for r in cur.fetchall()}


def enforce_limit(key: str, count) -> None:
    """Valida un límite del plan ANTES de crear. ``count()`` devuelve el uso actual.

    Toma un bloqueo consultivo por (tenant, clave) hasta el COMMIT: dos altas simultáneas no superan el límite.
    Sin suscripción se deniega (falla cerrado). Un límite ausente o nulo es ilimitado.
    """
    state = current_state()
    if state.status is None:
        raise SubscriptionRequired()
    limit = state.limits.get(key)
    if limit is None:
        return
    with connection.cursor() as cur:
        cur.execute("select pg_advisory_xact_lock(hashtextextended(%s, 0))", [f"limit:{get_current_tenant_id()}:{key}"])
    if count() >= limit:
        raise LimitReached(key, limit)
