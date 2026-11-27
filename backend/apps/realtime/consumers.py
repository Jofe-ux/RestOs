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

from .services import replay, stream_head

ALLOWED_CHANNELS = {"tenant"}
STREAM_OF_CHANNEL = {"tenant": "t"}
REPLAY_LIMIT = 500
CLOSE_UNAUTHENTICATED = 4401


def group_name(tenant_id: uuid.UUID, channel: str) -> str:
    return f"t.{tenant_id}.{channel}"


@database_sync_to_async
def _validate_session(tenant_id, membership_id) -> bool:
    with tenant_context(tenant_id, membership_id):
        return revalidate_membership()


@database_sync_to_async
def _replay(tenant_id, membership_id, stream: str, after: int) -> tuple[list[dict], int] | None:
    """Eventos posteriores a ``after`` desde PostgreSQL; ``None`` si la membresía ya no es válida."""
    with tenant_context(tenant_id, membership_id):
        if not revalidate_membership():
            return None
        return replay(stream, after, REPLAY_LIMIT), stream_head(stream)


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
        self.membership_id = membership_id
        self.groups_joined: set[str] = set()
        await self.accept()

    async def receive_json(self, content, **kwargs):
        allowed = {"type", "channel", "after"} if isinstance(content, dict) and content.get("type") == "resume" else {"type", "channel"}
        if not isinstance(content, dict) or set(content) - allowed:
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
        elif kind == "resume":
            await self._resume(channel, content.get("after"))
        else:
            await self.send_json({"type": "error", "code": "invalid_message"})

    async def _resume(self, channel, after):
        """El cliente detectó un hueco o se reconectó: recibe, en orden, lo posterior a ``after``."""
        if channel not in ALLOWED_CHANNELS:
            await self.send_json({"type": "error", "code": "forbidden_channel"})
            return
        if not isinstance(after, int) or isinstance(after, bool) or after < 0:
            await self.send_json({"type": "error", "code": "invalid_message"})
            return
        result = await _replay(self.tenant_id, self.membership_id, STREAM_OF_CHANNEL[channel], after)
        if result is None:
            await self.close(code=CLOSE_UNAUTHENTICATED)
            return
        events, head = result
        for event in events:
            await self.send_json(event)
        last = events[-1]["seq"] if events else after
        await self.send_json({"type": "resumed", "channel": channel, "head": head, "more": last < head})

    async def event_message(self, event):
        # El sobre es el de TIEMPO_REAL §4: ``type`` es el tipo de EVENTO. Un evento se reconoce por su ``seq``;
        # los mensajes de control (subscribed, resumed, pong, error) no lo llevan.
        await self.send_json(event["payload"])

    async def disconnect(self, code):
        for name in getattr(self, "groups_joined", ()):
            await self.channel_layer.group_discard(name, self.channel_name)
