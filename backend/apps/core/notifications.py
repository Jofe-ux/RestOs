"""Notificaciones internas: se guardan en el restaurante y se anuncian por el canal ``tenant``.

El anuncio en tiempo real NO lleva el contenido: todos los miembros comparten ese canal. Cada persona pide
la lista y solo ve lo que sus permisos y sucursales le permiten.
"""
from __future__ import annotations

import uuid

from apps.realtime.services import emit
from apps.tenancy.context import tenant_context

from .models import Notification

BILLING_PERMISSION = "core.settings.view"  # administradores y gerentes (RN-SUB-4)
STAFF_PERMISSION = "core.user.view"


def notify(key: str, kind: str, title: str, body: str = "", *, severity: str = "info", permission: str = "",
           branch_id=None) -> Notification | None:
    """Dentro del contexto del tenant. ``key`` evita duplicados; devuelve ``None`` si ya existía."""
    item, created = Notification.objects.get_or_create(
        dedup_key=key[:200],
        defaults={"kind": kind, "title": title[:160], "body": body[:400], "severity": severity,
                  "required_permission": permission, "branch_id": branch_id},
    )
    if not created:
        return None
    emit("notification.created", "Notification", item.pk, {"t": {"kind": kind, "severity": severity}})
    return item


def notify_subscription(tenant_id: uuid.UUID, key: str, kind: str, title: str, body: str, severity: str = "info") -> None:
    """Avisos que origina la plataforma (suscripción, pagos). Lo registra ``billing.hooks``."""
    with tenant_context(tenant_id):
        notify(key, kind, title, body, severity=severity, permission=BILLING_PERMISSION)
