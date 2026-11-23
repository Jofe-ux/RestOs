"""Infraestructura transversal de la fase 1: auditoría (clase A), outbox con secuencia, idempotencia."""
import threading
import uuid

import pytest
from django.db import connections
from psycopg import errors

from apps.audit.models import AuditLog
from apps.audit.services import record, register_auditable
from apps.idempotency import services as idem
from apps.realtime import publisher
from apps.realtime.models import OutboxEvent
from apps.realtime.services import emit, replay, stream_head
from apps.tenancy.context import TenantContextMissing, tenant_context

from .conftest import sql_session


# ---------------------------------------------------------------- auditoría
def test_audit_registra_solo_campos_permitidos_y_enmascara(make_tenant):
    t = make_tenant()
    register_auditable("Cliente", {"name", "phone", "pin_hash", "password"})
    with tenant_context(t.id, t.membership.id):
        record(
            "cliente.editar", "Cliente", "1",
            before={"name": "Ana", "phone": "70012345", "pin_hash": "x", "password": "p", "otro": 1},
            after={"name": "Ana María", "phone": "70099999", "pin_hash": "y", "password": "q", "otro": 2},
        )
        row = AuditLog.objects.get()
    assert row.changes == {"name": ["Ana", "Ana María"], "phone": ["****2345", "****9999"]}
    assert row.actor_membership_id == t.membership.id and row.actor_type == "membership"


def test_audit_sin_contexto_falla():
    with pytest.raises(TenantContextMissing):
        record("x", "Y")


def test_audit_es_de_solo_insercion_incluso_para_el_propietario(make_tenant, owner_conn):
    t = make_tenant()
    with tenant_context(t.id):
        record("a", "E", "1")
        pk = AuditLog.objects.get().id
    with sql_session("app", t.id) as cur:  # el rol de aplicación: sin privilegio
        with pytest.raises(errors.InsufficientPrivilege):
            cur.execute("update audit_log set action='x' where id=%s", [pk])
    with sql_session("app", t.id) as cur:
        with pytest.raises(errors.InsufficientPrivilege):
            cur.execute("delete from audit_log where id=%s", [pk])
    # El propietario (FORCE RLS) no tiene política de UPDATE/DELETE: la operación afecta 0 filas y la fila queda intacta.
    with owner_conn.transaction():
        owner_conn.execute("select set_config('app.tenant_id', %s, true)", [str(t.id)])
        assert owner_conn.execute("select count(*) from audit_log where id=%s", [pk]).fetchone()[0] == 1  # lo ve
        assert owner_conn.execute("update audit_log set action='x' where id=%s", [pk]).rowcount == 0
        assert owner_conn.execute("delete from audit_log where id=%s", [pk]).rowcount == 0
        assert owner_conn.execute("select action from audit_log where id=%s", [pk]).fetchone()[0] == "a"


def test_audit_se_revierte_con_la_operacion(make_tenant):
    t = make_tenant()
    with pytest.raises(RuntimeError):
        with tenant_context(t.id):
            record("a", "E", "1")
            raise RuntimeError("falla la operación")
    with tenant_context(t.id):
        assert AuditLog.objects.count() == 0


def test_audit_aislada_por_tenant(make_tenant):
    a, b = make_tenant("A"), make_tenant("B")
    with tenant_context(a.id):
        record("a", "E")
    with tenant_context(b.id):
        assert AuditLog.objects.count() == 0


# ---------------------------------------------------------------- outbox
def _emit(stream, n=1):
    for _ in range(n):
        emit("pedido.creado", "Order", uuid.uuid4(), {stream: {"k": 1}})


def test_outbox_seq_contigua_y_orden_de_flujo(make_tenant):
    t = make_tenant()
    with tenant_context(t.id):
        _emit("t", 3)
    with tenant_context(t.id):
        _emit("t", 2)
        assert [m["seq"] for m in replay("t")] == [1, 2, 3]  # lo no confirmado aún no existe
    with tenant_context(t.id):
        assert [m["seq"] for m in replay("t")] == [1, 2, 3, 4, 5]
        assert [m["seq"] for m in replay("t", after_seq=3)] == [4, 5]
        assert stream_head("t") == 5 and stream_head("otro") == 0


def test_outbox_rollback_no_deja_eventos_ni_avanza_el_contador(make_tenant):
    t = make_tenant()
    with pytest.raises(RuntimeError):
        with tenant_context(t.id):
            _emit("t", 2)
            raise RuntimeError("revierte")
    with tenant_context(t.id):
        assert stream_head("t") == 0 and OutboxEvent.objects.count() == 0
        _emit("t")  # el evento pendiente del intento fallido no se filtra a la siguiente transacción
    with tenant_context(t.id):
        assert [m["seq"] for m in replay("t")] == [1]


def test_outbox_un_evento_varios_flujos_con_carga_propia(make_tenant):
    t = make_tenant()
    with tenant_context(t.id):
        emit("pedido.creado", "Order", "7", {"k:1": {"items": 3}, "t": {"id": "7"}})
    with tenant_context(t.id):
        assert replay("k:1")[0]["data"] == {"items": 3}
        assert replay("t")[0]["data"] == {"id": "7"}
        assert replay("k:1")[0]["event_id"] == replay("t")[0]["event_id"]


def test_outbox_aislado_por_tenant(make_tenant):
    a, b = make_tenant("A"), make_tenant("B")
    with tenant_context(a.id):
        _emit("t", 2)
    with tenant_context(b.id):
        assert replay("t") == [] and stream_head("t") == 0
    with sql_session("app", b.id) as cur:
        cur.execute("select count(*) from outbox_events")
        assert cur.fetchone()[0] == 0


def test_outbox_columnas_inmutables_y_sin_borrado(make_tenant):
    t = make_tenant()
    with tenant_context(t.id):
        _emit("t")
    with sql_session("app", t.id) as cur:
        with pytest.raises(errors.InsufficientPrivilege):
            cur.execute("update outbox_events set seq = 99")
    with sql_session("app", t.id) as cur:
        with pytest.raises(errors.InsufficientPrivilege):
            cur.execute("delete from outbox_events")
    with sql_session("app", t.id) as cur:  # lo único editable: estado de publicación
        cur.execute("update outbox_events set publish_attempts = publish_attempts + 1")
        assert cur.rowcount == 1


def _run_threads(target, count):
    errors_: list[BaseException] = []

    def wrap(i):
        try:
            target(i)
        except BaseException as exc:  # noqa: BLE001
            errors_.append(exc)
        finally:
            connections.close_all()

    threads = [threading.Thread(target=wrap, args=(i,)) for i in range(count)]
    for th in threads:
        th.start()
    for th in threads:
        th.join(60)
    assert not errors_, errors_


def test_outbox_concurrencia_mismo_flujo_sin_huecos_ni_duplicados(make_tenant):
    t = make_tenant()
    workers, per = 8, 5

    def work(_):
        for _ in range(per):
            with tenant_context(t.id):
                _emit("t")

    _run_threads(work, workers)
    with tenant_context(t.id):
        seqs = sorted(m["seq"] for m in replay("t", limit=1000))
    assert seqs == list(range(1, workers * per + 1))


def test_outbox_concurrencia_flujos_en_orden_opuesto_sin_interbloqueo(make_tenant):
    t = make_tenant()

    def work(i):
        streams = ["k:1", "k:2", "t"] if i % 2 else ["t", "k:2", "k:1"]  # el código ordena internamente
        for _ in range(4):
            with tenant_context(t.id):
                emit("e", "X", "1", {s: {} for s in streams})

    _run_threads(work, 8)
    with tenant_context(t.id):
        for s in ("k:1", "k:2", "t"):
            assert [m["seq"] for m in replay(s, limit=1000)] == list(range(1, 33))


def test_outbox_inicializacion_concurrente_del_contador(make_tenant):
    t = make_tenant()

    def work(_):
        with tenant_context(t.id):
            _emit("nuevo")

    _run_threads(work, 10)  # todos intentan crear el mismo contador a la vez
    with tenant_context(t.id):
        assert [m["seq"] for m in replay("nuevo")] == list(range(1, 11))


def test_outbox_publicador_marca_publicados_y_sobrevive_a_redis_caido(make_tenant, monkeypatch):
    t = make_tenant()
    with tenant_context(t.id):
        _emit("t", 3)
    with tenant_context(t.id):
        assert publisher.publish_stream("t") == 3
        assert OutboxEvent.objects.filter(published_at__isnull=True).count() == 0

    with tenant_context(t.id):
        _emit("t", 2)

    class Caido:
        async def group_send(self, *a, **k):
            raise ConnectionError("redis caído")

    monkeypatch.setattr(publisher, "get_channel_layer", lambda: Caido())
    with tenant_context(t.id):
        assert publisher.publish_stream("t") == 0  # nada se pierde: queda pendiente
        pendientes = OutboxEvent.objects.filter(published_at__isnull=True).order_by("seq")
        assert [e.seq for e in pendientes] == [4, 5]
        assert [m["seq"] for m in replay("t", after_seq=3)] == [4, 5]  # la reanudación sale de PostgreSQL
    monkeypatch.undo()
    assert publisher.publish_tenant(t.id) == 2


# ---------------------------------------------------------------- idempotencia
def test_idempotencia_repite_respuesta_y_detecta_conflicto(make_tenant):
    t = make_tenant()
    with tenant_context(t.id):
        assert idem.begin("pedido.crear", "k1", {"mesa": 4}) is None
        idem.finish("pedido.crear", "k1", 201, {"id": "x"})
    with tenant_context(t.id):
        replay_ = idem.begin("pedido.crear", "k1", {"mesa": 4})
        assert (replay_.status, replay_.body, replay_.in_progress) == (201, {"id": "x"}, False)
    with tenant_context(t.id):
        with pytest.raises(idem.IdempotencyConflict):
            idem.begin("pedido.crear", "k1", {"mesa": 5})


def test_idempotencia_misma_llave_en_otro_tenant_o_alcance_es_independiente(make_tenant):
    a, b = make_tenant("A"), make_tenant("B")
    with tenant_context(a.id):
        assert idem.begin("s", "k", {}) is None
        assert idem.begin("otro", "k", {}) is None
    with tenant_context(b.id):
        assert idem.begin("s", "k", {}) is None


def test_idempotencia_se_revierte_con_la_operacion(make_tenant):
    t = make_tenant()
    with pytest.raises(RuntimeError):
        with tenant_context(t.id):
            idem.begin("s", "k", {})
            raise RuntimeError("falla")
    with tenant_context(t.id):
        assert idem.begin("s", "k", {}) is None  # la reserva no quedó


def test_idempotencia_concurrente_solo_uno_ejecuta(make_tenant):
    t = make_tenant()
    winners: list[int] = []

    def work(i):
        with tenant_context(t.id):
            if idem.begin("s", "k", {"a": 1}) is None:
                winners.append(i)

    _run_threads(work, 8)
    assert len(winners) == 1
