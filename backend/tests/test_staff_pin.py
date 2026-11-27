"""Personal, terminales y PIN (SEGURIDAD §2.3, P-26; MATRIZ §3.1; SoD-7)."""
import uuid
from datetime import timedelta

import pytest
from django.db import connections
from django.utils import timezone
from psycopg import errors
from rest_framework.test import APIClient

from apps.audit.models import AuditLog
from apps.core import pins
from apps.core.models import Device, Membership, MembershipPin, PinAttempt, PinTerminalState
from apps.identity import services as identity
from apps.tenancy.context import tenant_context

from .conftest import grant_role, sql_session

PIN = "2580"
BAD = "1111111"[:4] + "2"  # 5 dígitos, distinto del correcto


def _ip():
    return f"10.5.{uuid.uuid4().int % 250}.{uuid.uuid4().int % 250}"


def _member(tenant, role="CAJ", branch=None, pin=PIN):
    with tenant_context(tenant.id):
        member = Membership.objects.create(display_name=f"{role} {uuid.uuid4().hex[:4]}", status="active")
        grant_role(member, role, [branch or tenant.branches[0]])
        if pin:
            pins.set_pin(member, pin)
    return member


def _link(admin_client, branch, name="Caja 1"):
    r = admin_client.post("/api/v1/devices/", {"name": name, "branch_id": str(branch.id)}, format="json")
    assert r.status_code == 201, r.content
    return r


def _terminal(tenant, api_client_for, branch=None):
    """Equipo vinculado por el propietario; devuelve un cliente limpio que solo tiene la cookie del equipo."""
    response = _link(api_client_for(tenant), branch or tenant.branches[0])
    client = APIClient(REMOTE_ADDR=_ip())
    client.cookies[pins.COOKIE] = response.cookies[pins.COOKIE].value
    client.device_id = response.json()["id"]
    return client


def _login(client, member, pin=PIN):
    return client.post("/api/v1/terminal/login/", {"membership_id": str(member.id), "pin": pin}, format="json")


def _later(tenant, **delta):
    """Hace que los bloqueos temporales ya hayan vencido sin tocar los intentos."""
    past = timezone.now() - timedelta(**delta)
    with tenant_context(tenant.id):
        PinTerminalState.objects.update(locked_until=past)


# ------------------------------------------------------------------ vinculación y acceso
def test_vincular_deja_una_cookie_inaccesible_y_solo_el_hash(make_tenant, api_client_for):
    t = make_tenant()
    response = _link(api_client_for(t), t.branches[0])
    cookie = response.cookies[pins.COOKIE]
    assert cookie["httponly"] and cookie["samesite"] == "Strict" and cookie["path"] == "/api/"
    assert cookie.value not in str(response.json())
    with tenant_context(t.id):
        device = Device.objects.get()
        assert cookie.value not in device.token_hash and len(device.token_hash) == 64


@pytest.mark.parametrize("role", ["MES", "CAJ", "ENC", "GER"])
def test_solo_quien_administra_vincula_equipos(role, make_tenant, api_client_for):
    t = make_tenant()
    member = _member(t, role)
    r = api_client_for(t, member).post("/api/v1/devices/", {"name": "x", "branch_id": str(t.branches[0].id)}, format="json")
    assert r.status_code == 403


def test_flujo_con_pin_y_sesion_restringida(make_tenant, api_client_for):
    t = make_tenant("Local PIN")
    owner_pin = _member(t, "ADM")
    cashier = _member(t, "CAJ")
    _member(t, "MES", t.branches[1])  # otra sucursal: no aparece
    without_pin = _member(t, "MES", pin=None)
    client = _terminal(t, api_client_for)
    shown = client.get("/api/v1/terminal/").json()
    assert shown["branch_name"] == t.branches[0].name
    assert {m["membership_id"] for m in shown["members"]} == {str(owner_pin.id), str(cashier.id)}
    assert str(without_pin.id) not in str(shown)

    assert _login(client, cashier).status_code == 204
    state = client.get("/api/v1/auth/session/").json()
    assert state["via"] == "pin" and state["current"]["name"] == "Local PIN"
    assert [b["id"] for b in client.get("/api/v1/branches/").json()] == [str(t.branches[0].id)]
    other = client.get("/api/v1/me/", HTTP_X_BRANCH_ID=str(t.branches[1].id))
    assert other.status_code == 403
    assert client.post("/api/v1/auth/logout/").status_code == 204
    assert client.get("/api/v1/branches/").status_code in (401, 403)

    # un administrador con PIN no obtiene la administración
    assert _login(client, owner_pin).status_code == 204
    me = client.get("/api/v1/me/").json()
    assert [p for p in me["permissions"] if p.startswith("core.")] == ["core.notification.view"]
    assert client.get("/api/v1/employees/").status_code == 403
    assert client.post("/api/v1/branches/", {"code": "Z", "name": "z"}, format="json").status_code == 403


def test_sin_cookie_o_con_cookie_falsa_no_hay_terminal(make_tenant, api_client_for):
    t = make_tenant()
    member = _member(t)
    forged = APIClient()
    forged.cookies[pins.COOKIE] = "falsa:firma"
    for client in (APIClient(), forged):
        assert client.get("/api/v1/terminal/").status_code == 403
        assert _login(client, member).json()["code"] == "terminal_unknown"
    assert pins.read_token(None) is None


def test_revocar_la_terminal_cierra_sus_sesiones(make_tenant, api_client_for):
    t = make_tenant()
    member = _member(t)
    client = _terminal(t, api_client_for)
    assert _login(client, member).status_code == 204
    assert client.get("/api/v1/branches/").status_code == 200
    api_client_for(t).post(f"/api/v1/devices/{client.device_id}/revoke/")
    assert client.get("/api/v1/branches/").status_code == 401
    assert _login(client, member).json()["code"] == "terminal_unknown"


def test_la_sesion_de_pin_no_sirve_sin_la_cookie_del_equipo(make_tenant, api_client_for):
    t = make_tenant()
    member = _member(t)
    client = _terminal(t, api_client_for)
    _login(client, member)
    del client.cookies[pins.COOKIE]  # sesión robada y usada en otro equipo
    assert client.get("/api/v1/branches/").status_code == 401


def test_csrf_en_el_acceso_con_pin(make_tenant, api_client_for):
    t = make_tenant()
    member = _member(t)
    client = _terminal(t, api_client_for)
    strict = APIClient(enforce_csrf_checks=True)
    strict.cookies = client.cookies
    assert _login(strict, member).status_code == 403


def test_persona_de_otra_sucursal_o_restaurante_no_entra(make_tenant, api_client_for):
    t, other = make_tenant(), make_tenant()
    client = _terminal(t, api_client_for)
    for stranger in (_member(t, "MES", t.branches[1]), _member(other)):
        r = _login(client, stranger)
        assert r.status_code == 401 and r.json()["code"] == "invalid_pin"


# ------------------------------------------------------------------ contadores P-26
def test_contador_a_bloquea_a_la_persona_en_esa_terminal_y_se_duplica(make_tenant, api_client_for):
    t = make_tenant()
    ana, luis = _member(t), _member(t, "MES")
    one, two = _terminal(t, api_client_for), _terminal(t, api_client_for)
    assert [_login(one, ana, BAD).status_code for _ in range(2)] == [401, 401]
    third = _login(one, ana, BAD)
    assert third.status_code == 423 and third.json()["code"] == "pin_locked" and third.json()["retry_after"] == 300
    assert _login(one, ana).json()["code"] == "pin_locked"  # ni con el PIN correcto
    assert _login(one, luis).status_code == 204  # la terminal sigue disponible para los demás
    assert _login(two, ana).status_code == 204  # y ella en otra terminal
    one.post("/api/v1/auth/logout/")
    _later(t, seconds=1)
    for expected in (600, 1200, 1800, 1800):
        results = [_login(one, ana, BAD) for _ in range(3)]
        if results[-1].json()["code"] == "pin_blocked":
            break
        assert results[-1].json()["retry_after"] == expected
        _later(t, seconds=1)


def test_un_acceso_correcto_reinicia_el_contador_a(make_tenant, api_client_for):
    t = make_tenant()
    ana = _member(t)
    client = _terminal(t, api_client_for)
    _login(client, ana, BAD)
    _login(client, ana, BAD)
    assert _login(client, ana).status_code == 204
    client.post("/api/v1/auth/logout/")
    assert [_login(client, ana, BAD).status_code for _ in range(2)] == [401, 401]


def test_contador_b_bloquea_hasta_restablecer_el_pin(make_tenant, api_client_for):
    t = make_tenant()
    ana = _member(t)
    terminals = [_terminal(t, api_client_for, t.branches[0]) for _ in range(5)]
    codes = []
    for client in terminals:
        codes += [_login(client, ana, BAD).json()["code"] for _ in range(2)]
    assert codes[:9] == ["invalid_pin"] * 9 and codes[9] == "pin_blocked"
    fresh = _terminal(t, api_client_for)
    assert _login(fresh, ana).json()["code"] == "pin_blocked"
    with tenant_context(t.id):
        assert AuditLog.objects.filter(action="pin.blocked").count() == 1
    admin = api_client_for(t)
    assert admin.put(f"/api/v1/employees/{ana.id}/pin/", {"pin": "9753"}, format="json").status_code == 204
    assert _login(fresh, ana, "9753").status_code == 204


def test_contador_c_bloquea_la_terminal_para_todos(make_tenant, api_client_for):
    t = make_tenant()
    people = [_member(t, "MES") for _ in range(11)]
    client = _terminal(t, api_client_for)
    codes = [_login(client, people[i // 2], BAD).json()["code"] for i in range(20)]
    assert codes[:19] == ["invalid_pin"] * 19 and codes[19] == "terminal_locked"
    assert _login(client, people[10]).json()["code"] == "terminal_locked"
    assert _login(_terminal(t, api_client_for), people[10]).status_code == 204


def test_los_fallos_se_guardan_aunque_haya_una_sesion_abierta(make_tenant, api_client_for):
    """Un intento fallido nunca se revierte con la transacción de la petición."""
    t = make_tenant()
    ana, luis = _member(t), _member(t, "MES")
    client = _terminal(t, api_client_for)
    assert _login(client, luis).status_code == 204  # queda una sesión de restaurante en el navegador
    assert _login(client, ana, BAD).status_code == 401
    with tenant_context(t.id):
        assert PinAttempt.objects.filter(membership_id=ana.id, success=False).count() == 1


def test_el_bloqueo_de_cuenta_funciona_con_una_sesion_abierta(make_tenant, api_client_for):
    t = make_tenant()
    victim = identity.create_identity(f"{uuid.uuid4().hex[:8]}@ejemplo.test", "contrasena-correcta-1")
    attacker = api_client_for(t)  # sesión de restaurante válida
    for _ in range(5):
        r = attacker.post(
            "/api/v1/auth/login/", {"email": victim.email, "password": "incorrecta-incorrecta"}, format="json",
            REMOTE_ADDR=_ip(),
        )
        assert r.status_code == 401
        attacker = api_client_for(t)
    victim.refresh_from_db()
    assert victim.failed_login_count == 5 and victim.locked_until is not None


def test_intentos_simultaneos_no_superan_el_limite(make_tenant, api_client_for):
    import threading

    t = make_tenant()
    ana = _member(t)
    base = _terminal(t, api_client_for)
    codes = []

    def work():
        client = APIClient(REMOTE_ADDR=_ip())
        client.cookies[pins.COOKIE] = base.cookies[pins.COOKIE].value
        try:
            codes.append(_login(client, ana, BAD).json()["code"])
        finally:
            connections.close_all()

    threads = [threading.Thread(target=work) for _ in range(8)]
    for th in threads:
        th.start()
    for th in threads:
        th.join(60)
    assert sorted(codes) == ["invalid_pin"] * 2 + ["pin_locked"] * 6
    with tenant_context(t.id):
        assert PinAttempt.objects.count() == 3  # los rechazados por bloqueo ni siquiera prueban el PIN


# ------------------------------------------------------------------ personal
def _employee(client, branch, role="MES", **kw):
    body = {"full_name": "Persona Nueva", "role": role, "branch_id": str(branch.id), "pin": PIN, **kw}
    return client.post("/api/v1/employees/", body, format="json")


def test_el_administrador_crea_personal_y_queda_auditado(make_tenant, api_client_for):
    t = make_tenant()
    client = api_client_for(t)
    for role in ("MES", "COC", "CAJ", "GER", "ENC"):
        client.get("/api/v1/me/")
        with tenant_context(t.id):
            grant_role(t.membership, "PRO", [])
        with tenant_context(t.id):
            from apps.core.catalog import ROLES, defaults_for
            from apps.core.models import Role, RolePermission

            r_, created = Role.objects.get_or_create(base_code=role, defaults={"name": ROLES[role]})
            if created:
                for code in defaults_for(role):
                    RolePermission.objects.create(role=r_, permission_id=code)
        r = _employee(client, t.branches[1], role)
        assert r.status_code == 201, (role, r.content)
        assert r.json()["roles"] == [role] and r.json()["has_pin"]
    listing = client.get("/api/v1/employees/").json()
    assert "PRO" not in listing["assignable_roles"] and "ADM" not in listing["assignable_roles"]
    with tenant_context(t.id):
        assert AuditLog.objects.filter(action="employee.create").count() == 5


@pytest.mark.parametrize("role", ["PRO", "ADM", "CON", "AUD", "XXX"])
def test_los_roles_globales_no_se_crean_con_pin(role, make_tenant, api_client_for):
    t = make_tenant()
    assert _employee(api_client_for(t), t.branches[0], role).status_code == 400


def test_un_encargado_solo_gestiona_personal_operativo_de_su_sucursal(make_tenant, api_client_for):
    t = make_tenant()
    boss = _member(t, "ENC")
    manager_to_be = _member(t, "GER")
    waiter_here, waiter_there = _member(t, "MES"), _member(t, "MES", t.branches[1])
    client = api_client_for(t, boss)
    assert _employee(client, t.branches[0], "MES").status_code == 201
    assert _employee(client, t.branches[0], "GER").status_code == 403
    assert _employee(client, t.branches[1], "MES").status_code == 403
    status = lambda m: client.put(f"/api/v1/employees/{m.id}/status/", {"active": False}, format="json").status_code  # noqa: E731
    assert status(waiter_here) == 204
    assert status(waiter_there) == 403 and status(manager_to_be) == 403 and status(t.membership) == 403
    assert status(boss) == 403  # nadie se da de baja a sí mismo
    pin = client.put(f"/api/v1/employees/{t.membership.id}/pin/", {"pin": "1357"}, format="json")
    assert pin.status_code == 403  # no puede cambiar el PIN del propietario
    listed = {e["id"]: e for e in client.get("/api/v1/employees/").json()["employees"]}
    assert str(waiter_there.id) not in listed
    assert listed[str(waiter_here.id)]["manageable"] and not listed[str(manager_to_be.id)]["manageable"]


@pytest.mark.parametrize("bad", ["12", "123", "1234567", "abcd", "0000", "12 4"])
def test_pin_no_valido_no_crea_a_nadie(bad, make_tenant, api_client_for):
    t = make_tenant()
    with tenant_context(t.id):
        grant_role(t.membership, "MES", [])
        before = Membership.objects.count()
    r = _employee(api_client_for(t), t.branches[0], "MES", pin=bad)
    assert r.status_code == 400
    with tenant_context(t.id):
        assert Membership.objects.count() == before


def test_dar_de_baja_impide_entrar_y_corta_la_sesion(make_tenant, api_client_for):
    t = make_tenant()
    ana = _member(t, "MES")
    client = _terminal(t, api_client_for)
    _login(client, ana)
    api_client_for(t).put(f"/api/v1/employees/{ana.id}/status/", {"active": False}, format="json")
    assert client.get("/api/v1/branches/").status_code == 401
    assert _login(client, ana).json()["code"] == "invalid_pin"


def test_el_pin_se_guarda_con_hash_y_los_intentos_no_se_alteran(make_tenant, api_client_for):
    t = make_tenant()
    ana = _member(t)
    _login(_terminal(t, api_client_for), ana)
    with tenant_context(t.id):
        stored = MembershipPin.objects.get(membership=ana).pin_hash
    assert stored.startswith("argon2") and PIN not in stored
    for stmt in ("update pin_attempts set success = true", "delete from pin_attempts"):
        with sql_session("app", t.id) as cur:
            with pytest.raises(errors.InsufficientPrivilege):
                cur.execute(stmt)
