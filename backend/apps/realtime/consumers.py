"""Consumidor WebSocket con contexto de tenant (docs/MODELO_MULTI_TENANT.md §6).

* El tenant sale de la SESIÓN del servidor (cookie HttpOnly), nunca del mensaje.
* En el *handshake* se fija el contexto y se REVALIDA la membresía con RLS activa.
* El cliente solo pide canales de una lista permitida; el servidor construye el nombre del grupo.
  Cualquier ``tenant_id``, ``group`` o nombre ajeno enviado por el cliente se rechaza.
* Fase 0: solo existe el canal de nivel tenant (``tenant``). Los canales de sucursal y su autorización
  por permiso llegan con las fases 2 y 3 (TIEMPO_REAL §2.2, §3).
"""
from __future__ import annotations

import uuid

from channels.db import database_sync_to_async
from channels.generic.websocket import AsyncJsonWebsocketConsumer

from apps.tenancy.context import revalidate_membership, tenant_context

ALLOWED_CHANNELS = {"tenant"}
CLOSE_UNAUTHENTICATED = 4401


def group_name(tenant_id: uuid.UUID, channel: str) -> str:
    return f"t.{tenant_id}.{channel}"


@database_sync_to_async
def _validate_session(tenant_id, membership_id) -> bool:
    with tenant_context(tenant_id, membership_id):
        return revalidate_membership()


class TenantConsumer(AsyncJsonWebsocketConsumer):
    tenant_id: uuid.UUID | None = None

    async def connect(self):
        session = self.scope.get("session")
        try:
            tenant_id = uuid.UUID(str(session.get("tenant_id")))
            membership_id = uuid.UUID(str(session.get("membership_id")))
        except (ValueError, TypeError, AttributeError):
            await self.close(code=CLOSE_UNAUTHENTICATED)
            return
        if not await _validate_session(tenant_id, membership_id):
            await self.close(code=CLOSE_UNAUTHENTICATED)
            return
        self.tenant_id = tenant_id
        self.groups_joined: set[str] = set()
        await self.accept()

    async def receive_json(self, content, **kwargs):
        if not isinstance(content, dict) or set(content) - {"type", "channel"}:
            # Claves no previstas (p. ej. tenant_id o group): el cliente no decide el ámbito.
            await self.send_json({"type": "error", "code": "invalid_message"})
            return
        kind, channel = content.get("type"), content.get("channel")
        if kind == "ping":
            await self.send_json({"type": "pong"})
        elif kind == "subscribe":
            if channel not in ALLOWED_CHANNELS:
                await self.send_json({"type": "error", "code": "forbidden_channel"})
                return
            name = group_name(self.tenant_id, channel)
            await self.channel_layer.group_add(name, self.channel_name)
            self.groups_joined.add(name)
            await self.send_json({"type": "subscribed", "channel": channel})
        else:
            await self.send_json({"type": "error", "code": "invalid_message"})

    async def event_message(self, event):
        await self.send_json({"type": "event", **event["payload"]})

    async def disconnect(self, code):
        for name in getattr(self, "groups_joined", ()):
            await self.channel_layer.group_discard(name, self.channel_name)
