"""ISO-08 (WebSocket), ISO-09 (Celery), ISO-15 (caché): el contexto de tenant fuera de HTTP."""
import asyncio
import uuid

import pytest
from asgiref.sync import sync_to_async
from channels.layers import get_channel_layer
from channels.testing import WebsocketCommunicator
from django.contrib.sessions.backends.cache import SessionStore

from apps.core.models import Branch
from apps.realtime.consumers import TenantConsumer, group_name
from apps.tenancy import cache as tenant_cache
from apps.tenancy.context import TenantContextMissing, tenant_context
from apps.tenancy.tasks import tenant_task


def _session_for(tenant, membership=None):
    session = SessionStore()
    session["tenant_id"] = str(tenant.id)
    session["membership_id"] = str((membership or tenant.membership).id)
    session.save()
    return session


async def _connect(tenant, membership=None, session=None):
    comm = WebsocketCommunicator(TenantConsumer.as_asgi(), "/ws/")
    comm.scope["session"] = session if session is not None else await sync_to_async(_session_for)(tenant, membership)
    connected, code = await comm.connect()
    return comm, connected, code


@pytest.mark.asyncio
async def test_iso08_websocket_sin_sesion_o_con_membresia_ajena_se_rechaza(make_tenant_async):
    a, b = await make_tenant_async("Tenant A"), await make_tenant_async("Tenant B")
    comm = WebsocketCommunicator(TenantConsumer.as_asgi(), "/ws/")
    comm.scope["session"] = {}
    connected, code = await comm.connect()
    assert not connected and code == 4401
    comm, connected, code = await _connect(a, membership=b.membership)  # tenant A con la membresía de B
    assert not connected and code == 4401
    c = await make_tenant_async("Tenant C", status="closed")
    comm, connected, code = await _connect(c)
    assert not connected and code == 4401


@pytest.mark.asyncio
async def test_iso08_cada_cliente_solo_recibe_eventos_de_su_tenant(make_tenant_async):
    a, b = await make_tenant_async("Tenant A"), await make_tenant_async("Tenant B")
    ca, ok_a, _ = await _connect(a)
    cb, ok_b, _ = await _connect(b)
    assert ok_a and ok_b
    for comm in (ca, cb):
        await comm.send_json_to({"type": "subscribe", "channel": "tenant"})
        assert (await comm.receive_json_from())["type"] == "subscribed"
    layer = get_channel_layer()
    for i in range(20):  # ráfaga de eventos del tenant A
        await layer.group_send(group_name(a.id, "tenant"), {"type": "event.message", "payload": {"n": i}})
    got = [await ca.receive_json_from() for _ in range(20)]
    assert [m["n"] for m in got] == list(range(20))
    assert await cb.receive_nothing(timeout=0.3)  # B no recibe ninguno
    await ca.disconnect()
    await cb.disconnect()


@pytest.mark.asyncio
async def test_iso08_el_cliente_no_puede_elegir_tenant_ni_grupo(make_tenant_async):
    a, b = await make_tenant_async("Tenant A"), await make_tenant_async("Tenant B")
    cb, ok, _ = await _connect(b)
    assert ok
    for bad in (
        {"type": "subscribe", "channel": "tenant", "tenant_id": str(a.id)},
        {"type": "subscribe", "group": group_name(a.id, "tenant")},
        {"type": "subscribe", "channel": f"t.{a.id}.tenant"},
        {"type": "subscribe", "channel": "cash"},
        {"type": "desconocido"},
    ):
        await cb.send_json_to(bad)
        assert (await cb.receive_json_from())["type"] == "error"
    await get_channel_layer().group_send(group_name(a.id, "tenant"), {"type": "event.message", "payload": {"secret": 1}})
    assert await cb.receive_nothing(timeout=0.3)
    await cb.disconnect()


def test_iso09_tarea_de_tenant_sin_tenant_se_rechaza_y_con_tenant_ve_solo_lo_suyo(make_tenant):
    a, b = make_tenant("Tenant A"), make_tenant("Tenant B")

    @tenant_task
    def contar():
        return sorted(Branch.objects.values_list("code", flat=True)), str(Branch.objects.first().tenant_id)

    with pytest.raises(TenantContextMissing):
        contar.apply(args=[None], throw=True)
    codes_a, tid_a = contar.apply(args=[str(a.id)], throw=True).get()
    codes_b, tid_b = contar.apply(args=[str(b.id)], throw=True).get()
    assert tid_a == str(a.id) and tid_b == str(b.id)
    assert codes_a == ["S1", "S2"] and codes_b == ["S1", "S2"]
    # al terminar la tarea no queda contexto
    from apps.tenancy.context import get_current_tenant_id

    assert get_current_tenant_id() is None


def test_iso15_la_cache_exige_contexto_y_aisla_por_prefijo(make_tenant):
    a, b = make_tenant("Tenant A"), make_tenant("Tenant B")
    with pytest.raises(TenantContextMissing):
        tenant_cache.set("menu", "x")
    with tenant_context(a.id):
        tenant_cache.set("menu", "menu de A")
        assert tenant_cache.get("menu") == "menu de A"
        key_a = tenant_cache.tenant_key("menu")
    with tenant_context(b.id):
        assert tenant_cache.get("menu") is None  # mismo nombre, otro tenant
        tenant_cache.set("menu", "menu de B")
    with tenant_context(a.id):
        assert tenant_cache.get("menu") == "menu de A"
    assert key_a.startswith(f"t:{a.id}:") and str(uuid.UUID(key_a.split(":")[1])) == str(a.id)
    asyncio.get_event_loop_policy()  # evita aviso de políticas en algunas versiones
