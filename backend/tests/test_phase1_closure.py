"""Criterios de salida de la fase 1 que faltaban: AC-SUB-04 y 05, AC-RT-11, 14 y 15, ISO-07, 10, 18, 19, 27 y 28."""
import asyncio
import datetime as dt
import json
import re
import statistics
import threading
import time
import uuid

import pytest
from asgiref.sync import sync_to_async
from channels.testing import WebsocketCommunicator
from django.contrib.sessions.backends.cache import SessionStore
from django.db import connections
from django.test.utils import CaptureQueriesContext
from psycopg import errors
from rest_framework.test import APIClient

from apps.billing import services as billing
from apps.billing.models import GraceExtension, PaymentReport, PlatformAuditLog, Subscription
from apps.core.models import Branch, Membership, Notification
from apps.core.notifications import notify
from apps.identity import services as identity
from apps.identity.models import Identity
from apps.realtime.consumers import TenantConsumer
from apps.realtime.publisher import publish_tenant
from apps.realtime.services import emit, replay, stream_head
from apps.tenancy.context import tenant_context

from .conftest import grant_role, sql_session

API = "/api/v1/"
PASSWORD = "una-contrasena-larga-1"


def _sub(tenant):
    return Subscription.objects.get(pk=tenant.subscription.pk)


def _set(tenant, **values):
    Subscription.objects.filter(pk=tenant.subscription.pk).update(**values)


def _staff(role="superadmin"):
    from urllib.parse import parse_qs, urlparse

    from apps.identity import totp
    from apps.platform_admin import services

    email = f"{role}-{uuid.uuid4().hex[:8]}@ejemplo.test"
    _, uri = services.create_user(email, PASSWORD, role, actor="pruebas")
    secret = parse_qs(urlparse(uri).query)["secret"][0]
    client = APIClient(REMOTE_ADDR=f"10.1.{uuid.uuid4().int % 250}.{uuid.uuid4().int % 250}")
    body = {"email": email, "password": PASSWORD, "code": totp.code_at(secret, int(time.time() // 30))}
    assert client.post(API + "platform/auth/login/", body, format="json").status_code == 200
    return client


def _member(tenant, role):
    with tenant_context(tenant.id):
        member = Membership.objects.create(display_name=f"{role} {uuid.uuid4().hex[:4]}", status="active")
        grant_role(member, role, [tenant.branches[0]])
    return member


REPORT = {"amount": "150.00", "currency": "BOB", "paid_on": "2027-01-01"}


# ------------------------------------------------------------------ reporte y verificación de pagos
def test_ac_sub_05_reportar_verificar_y_reactivar_sin_reiniciar(
    make_tenant, api_client_for, django_capture_on_commit_callbacks
):
    t = make_tenant()
    today = billing.local_now(t.id).date()
    _set(t, status="restricted", current_period_end=today - dt.timedelta(days=10))
    terminal = api_client_for(t)  # la misma sesión antes y después
    body = {**REPORT, "paid_on": str(today), "reference": uuid.uuid4().hex}
    created = terminal.post(API + "subscription/payment-reports/", body, format="json")
    assert created.status_code == 201, created.content  # «reportar pagos» se permite en restringido
    assert terminal.post(API + "subscription/payment-reports/", body, format="json").status_code == 409
    mine = terminal.get(API + "subscription/").json()
    assert mine["status"] == "restricted" and mine["payment_reports"][0]["status"] == "pending"

    staff = _staff("billing")
    listed = staff.get(API + "platform/payment-reports/").json()
    assert [r for r in listed if r["id"] == created.json()["id"]][0]["tenant_id"] == str(t.id)
    url = f"{API}platform/payment-reports/{created.json()['id']}/"
    verify = {"method": "transfer", "period_end": str(today + dt.timedelta(days=30))}
    assert staff.post(url + "verify/", verify, format="json").status_code == 204
    assert staff.post(url + "verify/", verify, format="json").json()["code"] == "invalid_transition"
    after = terminal.get(API + "subscription/").json()
    assert after["status"] == "active" and after["payment_reports"][0]["status"] == "verified"
    assert _sub(t).payments.count() == 1
    with tenant_context(t.id):
        assert Notification.objects.filter(kind="billing.report_verified").exists()


def test_rechazar_un_reporte_explica_el_motivo(make_tenant, api_client_for):
    t = make_tenant()
    client = api_client_for(t)
    created = client.post(API + "subscription/payment-reports/", {**REPORT, "reference": "R-x"}, format="json").json()
    staff = _staff()
    r = staff.post(f"{API}platform/payment-reports/{created['id']}/reject/", {"reason": "No llegó el dinero"},
                   format="json")
    assert r.status_code == 204
    mine = client.get(API + "subscription/").json()["payment_reports"][0]
    assert mine["status"] == "rejected" and mine["resolution_note"] == "No llegó el dinero"
    assert _sub(t).payments.count() == 0
    assert PaymentReport.objects.get(pk=created["id"]).resolved_by.startswith("platform:")


def test_pedir_extension_de_gracia_y_resolverla(make_tenant, api_client_for):
    t = make_tenant()
    due = billing.local_now(t.id).date() - dt.timedelta(days=9)
    _set(t, status="restricted", current_period_end=due)
    client = api_client_for(t)
    url = API + "subscription/grace-extensions/"
    first = client.post(url, {"reason": "El banco tardó"}, format="json")
    assert first.status_code == 201
    assert client.post(url, {"reason": "otra vez"}, format="json").status_code == 409  # ya hay una pendiente
    staff = _staff()
    assert [g["reason"] for g in staff.get(API + "platform/grace-requests/").json() if g["id"] == first.json()["id"]]
    approve = f"{API}platform/grace-requests/{first.json()['id']}/approve/"
    assert staff.post(approve, {"extra_days": 20}, format="json").status_code == 204
    assert _sub(t).status == "grace"
    assert client.get(API + "subscription/").json()["grace_extensions"][0]["extra_days"] == 20
    second = client.post(url, {"reason": "Pido más días"}, format="json").json()["id"]
    reject = f"{API}platform/grace-requests/{second}/reject/"
    assert staff.post(reject, {"reason": "ya se concedió"}, format="json").status_code == 204
    assert GraceExtension.objects.get(pk=second).status == "rejected"
    assert PlatformAuditLog.objects.filter(tenant_id=t.id, action="grace.reject").exists()


def test_iso18_los_puentes_solo_actuan_sobre_el_restaurante_del_contexto(make_tenant):
    a, b = make_tenant("A"), make_tenant("B")
    call = "select billing.report_payment(10, 'BOB', current_date, %s)"
    with sql_session("app", a.id) as cur:
        cur.execute("select set_config('app.membership_id', %s, true)", [str(a.membership.id)])
        cur.execute(call, ["ref-a"])
        report = cur.fetchone()[0]
        cur.execute("select count(*) from tenant_payment_reports_view")
        assert cur.fetchone()[0] == 1
        cur.execute("select set_config('app.tenant_id', %s, true)", [str(b.id)])
        cur.execute("select count(*) from tenant_payment_reports_view where id = %s", [report])
        assert cur.fetchone()[0] == 0  # B no ve lo de A
    with sql_session("app") as cur:  # sin contexto no hacen nada
        cur.execute(call, ["x"])
        assert cur.fetchone()[0] is None
        cur.execute("select billing.request_grace_extension('motivo')")
        assert cur.fetchone()[0] is None
    for stmt in ("select * from payment_reports", "insert into payment_reports (id) values (gen_random_uuid())",
                 "update grace_extensions set status = 'approved'"):
        with sql_session("app", a.id) as cur:
            with pytest.raises(errors.InsufficientPrivilege):
                cur.execute(stmt)


def test_iso19_las_funciones_puente_estan_endurecidas(owner_conn):
    rows = owner_conn.execute(
        """select n.nspname, p.proname, p.proconfig, pg_get_functiondef(p.oid), pg_get_function_identity_arguments(p.oid),
                  pg_get_userbyid(p.proowner)
           from pg_proc p join pg_namespace n on n.oid = p.pronamespace
           where p.prosecdef and n.nspname in ('public', 'auth', 'billing', 'provisioning')
             and not exists (select 1 from pg_depend d where d.objid = p.oid and d.deptype = 'e')"""
    ).fetchall()
    assert len(rows) >= 15
    for schema, name, config, definition, arguments, owner in rows:
        label = f"{schema}.{name}"
        assert any(c.startswith("search_path=pg_catalog, pg_temp") for c in config or []), label
        body = definition.split("$fn$")[1] if "$fn$" in definition else definition
        assert not re.search(r"\bEXECUTE\b(?!\s+FUNCTION)", body, re.IGNORECASE), f"{label}: SQL dinámico"
        assert not re.search(r"tenant[a-z_]*\s+uuid\[\]", arguments), f"{label}: lista de restaurantes"
        assert owner.startswith("restoos_") and owner not in ("restoos_owner", "restoos_app"), label
    with_public = owner_conn.execute(
        """select p.proname from pg_proc p join pg_namespace n on n.oid = p.pronamespace
           where p.prosecdef and n.nspname in ('public', 'auth', 'billing', 'provisioning')
             and has_function_privilege('public', p.oid, 'EXECUTE')"""
    ).fetchall()
    assert with_public == []


# ------------------------------------------------------------------ avisos
def test_avisos_de_vencimiento_y_de_estado_sin_duplicados(make_tenant, django_capture_on_commit_callbacks):
    t = make_tenant()
    today = billing.local_now(t.id).date()
    _set(t, current_period_end=today + dt.timedelta(days=6))
    billing.evaluate_all()
    billing.evaluate_all()
    with tenant_context(t.id):
        assert Notification.objects.filter(kind="subscription.due").count() == 1  # RN-SUB-2, AC-SUB-08
    _set(t, current_period_end=today)
    billing.evaluate_all()
    with tenant_context(t.id):
        assert Notification.objects.filter(kind="subscription.status", severity="warning").count() == 1


def test_cada_persona_ve_solo_las_notificaciones_que_le_corresponden(make_tenant, api_client_for):
    t = make_tenant()
    with tenant_context(t.id):
        notify("a", "x", "Para todos")
        notify("b", "x", "Para administración", permission="core.settings.view")
        notify("c", "x", "De la otra sucursal", branch_id=t.branches[1].id)
        assert notify("a", "x", "Repetida") is None
    waiter = api_client_for(t, _member(t, "MES"))
    seen = waiter.get(API + "notifications/").json()
    assert [n["title"] for n in seen["notifications"]] == ["Para todos"] and seen["unread"] == 1
    owner = api_client_for(t)
    everything = owner.get(API + "notifications/").json()
    assert everything["unread"] == 3
    first = everything["notifications"][0]["id"]
    assert owner.post(f"{API}notifications/{first}/read/").status_code == 204
    assert owner.post(f"{API}notifications/{first}/read/").status_code == 204
    assert owner.get(API + "notifications/").json()["unread"] == 2
    assert waiter.get(API + "notifications/").json()["unread"] == 1  # la lectura es de cada persona
    hidden = next(n["id"] for n in everything["notifications"] if n["title"] == "Para administración")
    assert waiter.post(f"{API}notifications/{hidden}/read/").status_code == 404


# ------------------------------------------------------------------ exportación
def _export(client, query=""):
    return client.get(API + "export/" + query)


def test_ac_sub_04_e_iso10_exportar_con_la_cuenta_restringida_sin_cruces(make_tenant, api_client_for):
    a, b = make_tenant("Alfa Export"), make_tenant("Beta Export")
    with tenant_context(a.id):
        from apps.core.models import EmployeeProfile

        EmployeeProfile.objects.create(membership=a.membership, full_name="Ana", phone="70012345", national_id="1234567")
        notify("n", "x", "Aviso de Alfa")
    _set(a, status="restricted")
    response = _export(api_client_for(a))
    assert response.status_code == 200 and "attachment; filename=" in response["Content-Disposition"]
    text = response.content.decode()
    data = json.loads(text)
    assert data["restaurant"]["trade_name"] == "Alfa Export" and len(data["branches"]) == 2
    with tenant_context(b.id):
        foreign = {str(x.id) for x in Branch.objects.all()} | {str(b.membership.id), str(b.id)}
    foreign.add(str(b.subscription.pk))
    assert not [value for value in foreign if value in text] and "Beta Export" not in text  # ISO-10
    profile = data["employee_profiles"][0]
    assert profile["phone"] == "****2345" and "70012345" not in text and not data["personal_data_included"]
    assert "token_hash" not in text and "pin_hash" not in text and "password" not in text


def test_exportar_datos_personales_exige_permiso_y_motivo(make_tenant, api_client_for):
    t = make_tenant()
    with tenant_context(t.id):
        from apps.audit.models import AuditLog
        from apps.core.models import EmployeeProfile

        EmployeeProfile.objects.create(membership=t.membership, full_name="Ana", phone="70012345")
    owner = api_client_for(t)
    assert _export(owner, "?include_personal=1").status_code == 400
    full = _export(owner, "?include_personal=1&reason=Auditoria+laboral+solicitada")
    assert full.status_code == 200 and "70012345" in full.content.decode()
    with tenant_context(t.id):
        assert AuditLog.objects.get(action="data.export").reason == "Auditoria laboral solicitada"
    auditor = api_client_for(t, _member(t, "AUD"))
    assert _export(auditor).status_code == 200  # M-9: exporta enmascarado
    assert _export(auditor, "?include_personal=1&reason=quiero+todos+los+datos").status_code == 403
    assert _export(api_client_for(t, _member(t, "MES"))).status_code == 403


# ------------------------------------------------------------------ aislamiento restante
def test_iso07_una_sucursal_ajena_en_cuerpo_consulta_o_cabecera_no_entrega_nada(make_tenant, api_client_for):
    a, b = make_tenant("A"), make_tenant("B")
    client = api_client_for(a)
    foreign = str(b.branches[0].id)
    assert client.get(API + "me/", HTTP_X_BRANCH_ID=foreign).status_code in (200, 403)
    waiter = api_client_for(a, _member(a, "MES"))
    assert waiter.get(API + "me/", HTTP_X_BRANCH_ID=foreign).status_code == 403
    listed = client.get(f"{API}branches/?branch_id={foreign}&tenant_id={b.id}").json()
    assert foreign not in json.dumps(listed)
    for url, body in (
        ("employees/", {"full_name": "X", "role": "MES", "branch_id": foreign, "pin": "2580"}),
        ("devices/", {"name": "X", "branch_id": foreign}),
        ("employees/invitations/", {"full_name": "X", "email": "x@ejemplo.test", "role": "MES", "branch_id": foreign}),
    ):
        r = client.post(API + url, body, format="json")
        assert r.status_code in (403, 404), (url, r.status_code)
    assert client.post(API + "branches/", {"code": "ZZ", "name": "z", "branch_id": foreign}, format="json").status_code == 201
    with tenant_context(b.id):
        assert Branch.objects.count() == 2


def test_iso27_antes_de_elegir_restaurante_no_se_consulta_ninguna_tabla_de_tenant(make_tenant, owner_conn):
    tenant_tables = {
        r[0] for r in owner_conn.execute(
            "select relname from pg_class c join pg_namespace n on n.oid = c.relnamespace "
            "where n.nspname = 'public' and relkind = 'r' and relrowsecurity"
        ).fetchall()
    }
    ident = identity.create_identity(f"{uuid.uuid4().hex[:8]}@ejemplo.test", PASSWORD)
    client = APIClient(REMOTE_ADDR="10.1.9.9")
    with CaptureQueriesContext(connections["default"]) as queries:
        assert client.post(API + "auth/login/", {"email": ident.email, "password": PASSWORD}, format="json").status_code == 200
        client.get(API + "auth/session/")
        for url in ("branches/", "me/", "employees/", "notifications/", "export/", "subscription/", "roles/", "devices/"):
            assert client.get(API + url).status_code in (401, 403), url
    sql = " ".join(q["sql"].lower() for q in queries.captured_queries)
    assert sql
    touched = {t for t in tenant_tables if re.search(rf'(from|join|into|update)\s+"?{t}\b', sql)}
    assert not touched, touched


def test_iso28_los_fallos_de_login_tardan_parecido():
    ident = identity.create_identity(f"{uuid.uuid4().hex[:8]}@ejemplo.test", PASSWORD)
    locked = identity.create_identity(f"{uuid.uuid4().hex[:8]}@ejemplo.test", PASSWORD)
    Identity.objects.filter(pk=locked.pk).update(locked_until=dt.datetime.now(dt.UTC) + dt.timedelta(hours=1))
    identity.authenticate("calentamiento@ejemplo.test", PASSWORD)

    def median(email, password):
        samples = []
        for _ in range(4):
            Identity.objects.filter(pk=ident.pk).update(failed_login_count=0, locked_until=None)
            start = time.perf_counter()
            assert not identity.authenticate(email, password).ok
            samples.append(time.perf_counter() - start)
        return statistics.median(samples)

    times = {
        "inexistente": median(f"{uuid.uuid4().hex}@ejemplo.test", PASSWORD),
        "erronea": median(ident.email, "contrasena-erronea-1"),
        "bloqueada": median(locked.email, PASSWORD),
    }
    # Margen amplio: comprueba que en los tres casos se calcula un hash Argon2 (sin él, la diferencia sería enorme).
    assert max(times.values()) < min(times.values()) * 3, times


# ------------------------------------------------------------------ tiempo real
def _seqs(tenant):
    with tenant_context(tenant.id):
        return [m["seq"] for m in replay("t", limit=1000)]


def test_ac_rt_11_confirmar_en_orden_inverso_no_deja_huecos(make_tenant):
    t = make_tenant()
    a_started, b_done = threading.Event(), threading.Event()
    seen_after_b: list[list[int]] = []

    def first():
        try:
            with tenant_context(t.id):
                emit("e", "X", "A", {"t": {"who": "A"}})
                a_started.set()
                b_done.wait(20)
        finally:
            connections.close_all()

    thread = threading.Thread(target=first)
    thread.start()
    assert a_started.wait(20)
    with tenant_context(t.id):  # B empieza después y confirma antes
        emit("e", "X", "B", {"t": {"who": "B"}})
    seen_after_b.append(_seqs(t))
    b_done.set()
    thread.join(30)
    with tenant_context(t.id):
        events = replay("t")
    assert seen_after_b == [[1]]
    assert [(e["seq"], e["data"]["who"]) for e in events] == [(1, "B"), (2, "A")]


def test_ac_rt_15_dos_restaurantes_no_comparten_secuencia(make_tenant):
    a, b = make_tenant("A"), make_tenant("B")

    def work(tenant):
        try:
            for _ in range(6):
                with tenant_context(tenant.id):
                    emit("e", "X", str(tenant.id), {"t": {"owner": str(tenant.id)}})
        finally:
            connections.close_all()

    threads = [threading.Thread(target=work, args=(x,)) for x in (a, b)]
    for th in threads:
        th.start()
    for th in threads:
        th.join(60)
    for tenant in (a, b):
        with tenant_context(tenant.id):
            events = replay("t")
        assert [e["seq"] for e in events] == [1, 2, 3, 4, 5, 6]
        assert {e["data"]["owner"] for e in events} == {str(tenant.id)}


@sync_to_async
def _session(tenant_id, membership_id):
    session = SessionStore()
    session["tenant_id"], session["membership_id"] = str(tenant_id), str(membership_id)
    session.save()
    return session


async def test_ac_rt_14_el_cliente_reanuda_desde_el_ultimo_que_vio(make_tenant_async):
    t = await make_tenant_async("Reanuda")

    @sync_to_async
    def produce(n):
        for i in range(n):
            with tenant_context(t.id):
                notify(f"n{uuid.uuid4().hex}", "prueba", f"Aviso {i}")

    await produce(3)
    communicator = WebsocketCommunicator(TenantConsumer.as_asgi(), "/ws/")
    communicator.scope["session"] = await _session(t.id, t.membership.id)
    assert (await communicator.connect())[0]
    await communicator.send_json_to({"type": "subscribe", "channel": "tenant"})
    assert (await communicator.receive_json_from())["type"] == "subscribed"
    await communicator.send_json_to({"type": "resume", "channel": "tenant", "after": 1})
    got = [await communicator.receive_json_from() for _ in range(3)]
    assert [(m["type"], m["seq"]) for m in got[:2]] == [("notification.created", 2), ("notification.created", 3)]
    assert got[2] == {"type": "resumed", "channel": "tenant", "head": 3, "more": False}
    assert "Aviso" not in json.dumps(got)  # el canal no lleva el contenido
    await produce(1)
    await sync_to_async(publish_tenant)(t.id)
    live = [await communicator.receive_json_from() for _ in range(4)]
    assert [m["seq"] for m in live] == [1, 2, 3, 4]  # publica lo pendiente en orden; el cliente descarta lo ya visto
    for bad in ({"type": "resume", "channel": "tenant", "after": -1}, {"type": "resume", "channel": "tenant", "after": "1"},
                {"type": "resume", "channel": "otro", "after": 0}, {"type": "resume", "channel": "tenant", "after": 0, "tenant_id": "x"}):
        await communicator.send_json_to(bad)
        assert (await communicator.receive_json_from())["type"] == "error"
    await communicator.disconnect()
    await asyncio.sleep(0)
    with_head = await sync_to_async(lambda: _head(t.id))()
    assert with_head == 4


def _head(tenant_id):
    with tenant_context(tenant_id):
        return stream_head("t")


async def test_una_conexion_inactiva_sigue_recibiendo(make_tenant_async):
    """El cliente de Redis no debe cortar la espera del canal: una conexión quieta recibe el siguiente evento."""
    t = await make_tenant_async("Quieta")
    communicator = WebsocketCommunicator(TenantConsumer.as_asgi(), "/ws/")
    communicator.scope["session"] = await _session(t.id, t.membership.id)
    assert (await communicator.connect())[0]
    await communicator.send_json_to({"type": "subscribe", "channel": "tenant"})
    await communicator.receive_json_from()
    await asyncio.sleep(12)  # más que dos esperas bloqueantes de la capa de canales

    @sync_to_async
    def produce():
        with tenant_context(t.id):
            notify(f"q{uuid.uuid4().hex}", "prueba", "Tarde")
        publish_tenant(t.id)

    await produce()
    live = await communicator.receive_json_from(timeout=5)
    assert live["type"] == "notification.created" and live["seq"] == 1
    await communicator.disconnect()
