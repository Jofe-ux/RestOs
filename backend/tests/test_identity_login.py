"""Identidad global, inicio de sesión y selección de tenant (MODELO_MULTI_TENANT §5.0; ISO-17..21, 29)."""
import uuid

import pytest
from django.test import override_settings
from psycopg import errors
from rest_framework.test import APIClient

from apps.identity import services
from apps.identity.models import Identity, IdentityMembership

from .conftest import sql_session

PASSWORD = "una-contrasena-larga-1"
LOGIN = "/api/v1/auth/login/"
SELECT = "/api/v1/auth/select/"
LOGOUT = "/api/v1/auth/logout/"


def _email():
    return f"{uuid.uuid4().hex[:10]}@ejemplo.test"


def _ip():
    return f"10.{uuid.uuid4().int % 250}.{uuid.uuid4().int % 250}.{uuid.uuid4().int % 250}"


@pytest.fixture
def make_identity():
    def factory(email=None, password=PASSWORD):
        return services.create_identity(email or _email(), password)

    return factory


@pytest.fixture
def link(owner_conn):
    """Vincula una membresía a una identidad (en producción lo hacen funciones de invitación/aprovisionamiento)."""

    def factory(tenant, identity, membership=None):
        membership = membership or tenant.membership
        with owner_conn.transaction():
            owner_conn.execute("select set_config('app.tenant_id', %s, true)", [str(tenant.id)])
            owner_conn.execute("update memberships set identity_id = %s where id = %s", [identity.id, membership.id])
        return membership

    return factory


def _client(**kw):
    return APIClient(REMOTE_ADDR=_ip(), **kw)


def _login(client, email, password=PASSWORD):
    return client.post(LOGIN, {"email": email, "password": password}, format="json")


# ------------------------------------------------------------------ inicio de sesión
def test_login_devuelve_solo_los_restaurantes_de_esa_identidad(make_tenant, make_identity, link):
    a, b, ajeno = make_tenant("Alfa"), make_tenant("Beta"), make_tenant("Ajeno")
    ana, otra = make_identity(), make_identity()
    link(a, ana)
    link(b, ana)
    link(ajeno, otra)
    r = _login(_client(), ana.email)
    assert r.status_code == 200
    assert {m["name"] for m in r.json()["memberships"]} == {"Alfa", "Beta"}
    assert {m["tenant_id"] for m in r.json()["memberships"]} == {str(a.id), str(b.id)}


def test_login_no_distingue_cuenta_inexistente_contrasena_erronea_o_deshabilitada(make_tenant, make_identity, link):
    t = make_tenant()
    ok, deshabilitada = make_identity(), make_identity()
    link(t, ok)
    Identity.objects.filter(pk=deshabilitada.pk).update(status="disabled")
    respuestas = [
        _login(_client(), _email()),  # no existe
        _login(_client(), ok.email, "otra-contrasena-mala"),  # contraseña errónea
        _login(_client(), deshabilitada.email),  # contraseña correcta pero cuenta deshabilitada
    ]
    assert {r.status_code for r in respuestas} == {401}
    assert len({str(r.json()) for r in respuestas}) == 1  # cuerpos idénticos


def test_login_correo_insensible_a_mayusculas_y_espacios(make_identity):
    ident = make_identity("Persona.Mixta@Ejemplo.TEST")
    assert _login(_client(), "  persona.mixta@ejemplo.test ").status_code == 200
    assert _login(_client(), ident.email.upper()).status_code == 200


def test_bloqueo_tras_cinco_fallos_incluso_con_la_contrasena_correcta(make_identity):
    ident = make_identity()
    for _ in range(5):
        assert _login(_client(), ident.email, "incorrecta-incorrecta").status_code == 401
    ident.refresh_from_db()
    assert ident.failed_login_count == 5 and ident.locked_until is not None
    assert _login(_client(), ident.email).status_code == 401  # bloqueada: ni con la contraseña buena


def test_un_acceso_correcto_reinicia_el_contador(make_identity):
    ident = make_identity()
    for _ in range(3):
        _login(_client(), ident.email, "incorrecta-incorrecta")
    assert _login(_client(), ident.email).status_code == 200
    ident.refresh_from_db()
    assert ident.failed_login_count == 0 and ident.last_login_at is not None


def test_identidad_con_2fa_pide_el_codigo(make_identity):
    ident = make_identity()
    Identity.objects.filter(pk=ident.pk).update(mfa_enabled=True)
    client = _client()
    r = _login(client, ident.email)
    assert r.status_code == 401 and r.json()["code"] == "mfa_required"
    assert "restoos_sid" not in r.cookies or not client.session.get("identity_id")
    assert _login(client, ident.email, "contrasena-mala-mala").json()["code"] == "invalid_credentials"  # sin 2FA si falla la clave


def test_contrasena_guardada_con_argon2_y_politica_de_longitud(make_identity):
    assert make_identity().password_hash.startswith("argon2")
    with pytest.raises(ValueError):
        services.create_identity(_email(), "corta")


def test_limite_de_intentos_por_origen(make_identity):
    ident = make_identity()
    ip = _ip()
    with override_settings(LOGIN_THROTTLE_RATE="3/min"):
        codes = [APIClient(REMOTE_ADDR=ip).post(LOGIN, {"email": ident.email, "password": "x" * 12}, format="json").status_code for _ in range(5)]
    assert codes[:3] == [401, 401, 401] and codes[3:] == [429, 429]


# ------------------------------------------------------------------ selección de tenant y sesión
def test_flujo_completo_login_seleccion_uso_y_logout(make_tenant, make_identity, link):
    t = make_tenant("Mi Local")
    ident = make_identity()
    membership = link(t, ident)
    client = _client()
    assert client.get("/api/v1/branches/").status_code in (401, 403)  # sin sesión
    memberships = _login(client, ident.email).json()["memberships"]
    assert client.get("/api/v1/branches/").status_code in (401, 403)  # identificado, pero sin tenant elegido
    r = client.post(SELECT, {"membership_id": memberships[0]["membership_id"]}, format="json")
    assert r.status_code == 200 and r.json()["tenant_id"] == str(t.id)
    names = {b["name"] for b in client.get("/api/v1/branches/").json()}
    assert names == {b.name for b in t.branches}
    assert membership.id  # la sesión actúa como esa membresía
    assert client.post(LOGOUT, format="json").status_code == 204
    assert client.get("/api/v1/branches/").status_code in (401, 403)


def test_seleccion_de_membresia_ajena_o_inexistente_da_la_misma_respuesta(make_tenant, make_identity, link):
    mia, ajena = make_tenant("Mia"), make_tenant("Ajena")
    yo, otro = make_identity(), make_identity()
    link(mia, yo)
    membership_ajena = link(ajena, otro)
    client = _client()
    _login(client, yo.email)
    r1 = client.post(SELECT, {"membership_id": str(membership_ajena.id)}, format="json")
    r2 = client.post(SELECT, {"membership_id": str(uuid.uuid4())}, format="json")
    assert r1.status_code == r2.status_code == 403 and r1.json() == r2.json()
    assert client.get("/api/v1/branches/").status_code in (401, 403)


def test_el_identificador_de_identidad_lo_pone_el_servidor_no_el_cliente(make_tenant, make_identity, link):
    mia, ajena = make_tenant("Mia"), make_tenant("Ajena")
    yo, otro = make_identity(), make_identity()
    link(mia, yo)
    m_ajena = link(ajena, otro)
    client = _client()
    _login(client, yo.email)
    r = client.post(SELECT, {"membership_id": str(m_ajena.id), "identity_id": str(otro.id)}, format="json")
    assert r.status_code == 403


def test_identidad_deshabilitada_despues_del_login_no_puede_elegir_tenant(make_tenant, make_identity, link):
    t = make_tenant()
    ident = make_identity()
    m = link(t, ident)
    client = _client()
    _login(client, ident.email)
    Identity.objects.filter(pk=ident.pk).update(status="disabled")
    assert client.post(SELECT, {"membership_id": str(m.id)}, format="json").status_code == 401  # la sesión queda revocada


def test_membresia_suspendida_desaparece_de_la_lista_y_no_se_puede_elegir(make_tenant, make_identity, link, owner_conn):
    t = make_tenant()
    ident = make_identity()
    m = link(t, ident)
    assert IdentityMembership.objects.get(membership_id=m.id).status == "active"
    with owner_conn.transaction():
        owner_conn.execute("select set_config('app.tenant_id', %s, true)", [str(t.id)])
        owner_conn.execute("update memberships set status = 'suspended' where id = %s", [m.id])
    assert IdentityMembership.objects.get(membership_id=m.id).status == "suspended"  # el índice sigue a la membresía
    client = _client()
    assert _login(client, ident.email).json()["memberships"] == []
    assert client.post(SELECT, {"membership_id": str(m.id)}, format="json").status_code == 403


def test_tenant_cerrado_no_aparece_ni_se_puede_elegir(make_tenant, make_identity, link):
    t = make_tenant()
    ident = make_identity()
    m = link(t, ident)
    from apps.tenancy.models import Tenant

    Tenant.objects.filter(pk=t.id).update(status="closed")
    client = _client()
    assert _login(client, ident.email).json()["memberships"] == []
    assert client.post(SELECT, {"membership_id": str(m.id)}, format="json").status_code == 403


def test_cambia_el_identificador_de_sesion_al_iniciar_y_al_elegir(make_tenant, make_identity, link):
    t = make_tenant()
    ident = make_identity()
    m = link(t, ident)
    client = _client()
    client.cookies["restoos_sid"] = "sesion-sembrada-por-un-atacante"
    _login(client, ident.email)
    despues_login = client.cookies["restoos_sid"].value
    assert despues_login != "sesion-sembrada-por-un-atacante"
    client.post(SELECT, {"membership_id": str(m.id)}, format="json")
    assert client.cookies["restoos_sid"].value != despues_login


def test_csrf_se_exige_en_seleccion_y_cierre(make_tenant, make_identity, link):
    t = make_tenant()
    ident = make_identity()
    m = link(t, ident)
    client = _client(enforce_csrf_checks=True)
    assert client.get("/api/v1/auth/csrf/").status_code == 204
    token = client.cookies["csrftoken"].value
    assert _login(client, ident.email).status_code == 200
    assert client.post(SELECT, {"membership_id": str(m.id)}, format="json").status_code == 403  # sin cabecera
    ok = client.post(SELECT, {"membership_id": str(m.id)}, format="json", HTTP_X_CSRFTOKEN=token)
    assert ok.status_code == 200
    assert client.post(LOGOUT, format="json").status_code == 403
    assert client.post(LOGOUT, format="json", HTTP_X_CSRFTOKEN=token).status_code == 204


# ------------------------------------------------------------------ privilegios en la base de datos
def test_la_aplicacion_no_lee_tablas_de_identidad_pero_si_ejecuta_las_funciones(make_identity):
    ident = make_identity()
    for table in ("identities", "identity_memberships"):
        with sql_session("app") as cur:
            with pytest.raises(errors.InsufficientPrivilege):
                cur.execute(f"select * from {table}")
    with sql_session("app") as cur:
        cur.execute("select identity_id from auth.get_credentials(%s)", [ident.email])
        assert cur.fetchone()[0] == ident.id


def test_la_plataforma_no_ejecuta_las_funciones_de_autenticacion():
    with sql_session("platform") as cur:
        with pytest.raises(errors.InsufficientPrivilege):
            cur.execute("select * from auth.get_credentials('x@y.z')")


def test_restoos_auth_no_tiene_privilegios_sobre_tablas_de_tenant(owner_conn):
    tablas = [
        r[0]
        for r in owner_conn.execute(
            "select c.relname from pg_class c join pg_namespace n on n.oid=c.relnamespace "
            "where n.nspname='public' and c.relkind='r' and c.relrowsecurity"
        ).fetchall()
    ]
    assert {"branches", "memberships", "audit_log", "outbox_events"} <= set(tablas)
    for t in tablas:
        for priv in ("SELECT", "INSERT", "UPDATE", "DELETE"):
            assert not owner_conn.execute("select has_table_privilege('restoos_auth', %s, %s)", [t, priv]).fetchone()[0], (t, priv)


def test_restoos_auth_es_un_rol_sin_login_ni_bypass(owner_conn):
    row = owner_conn.execute(
        "select rolcanlogin, rolsuper, rolbypassrls, rolcreaterole, rolcreatedb from pg_roles where rolname='restoos_auth'"
    ).fetchone()
    assert row == (False, False, False, False, False)


def test_funciones_auth_endurecidas(owner_conn):
    rows = owner_conn.execute(
        """select p.proname, p.prosecdef, pg_get_userbyid(p.proowner), p.proconfig
           from pg_proc p join pg_namespace n on n.oid = p.pronamespace where n.nspname = 'auth'"""
    ).fetchall()
    nombres = {r[0] for r in rows}
    assert {"get_credentials", "list_memberships", "resolve_membership", "record_login_result", "sync_identity_membership"} <= nombres
    for nombre, secdef, owner, config in rows:
        expected = "restoos_invitations" if nombre in ("accept_invitation", "create_invitation") else "restoos_auth"
        assert secdef and owner == expected, nombre
        assert any("search_path=pg_catalog, pg_temp" in c for c in config), nombre
    for rol in ("restoos_platform", "public"):
        assert not owner_conn.execute(
            "select has_function_privilege(%s, 'auth.list_memberships(uuid)', 'EXECUTE')", [rol]
        ).fetchone()[0]


def test_list_memberships_solo_devuelve_filas_de_la_identidad_pedida(make_tenant, make_identity, link):
    a, b = make_tenant("A"), make_tenant("B")
    uno, dos = make_identity(), make_identity()
    link(a, uno)
    link(b, dos)
    with sql_session("app") as cur:
        cur.execute("select tenant_display_name from auth.list_memberships(%s)", [uno.id])
        assert [r[0] for r in cur.fetchall()] == ["A"]
        cur.execute("select count(*) from auth.list_memberships(%s)", [uuid.uuid4()])
        assert cur.fetchone()[0] == 0


def test_la_aplicacion_no_puede_vincular_una_identidad_a_una_membresia(make_tenant, make_identity):
    t = make_tenant()
    ident = make_identity()
    with sql_session("app", t.id) as cur:
        with pytest.raises(errors.InsufficientPrivilege):
            cur.execute("update memberships set identity_id = %s where id = %s", [ident.id, t.membership.id])
    with sql_session("app", t.id) as cur:
        with pytest.raises(errors.InsufficientPrivilege):
            cur.execute("insert into memberships (id, display_name, status, identity_id) values (gen_random_uuid(), 'x', 'active', %s)", [ident.id])
    with sql_session("app", t.id) as cur:  # lo normal sigue funcionando
        cur.execute("update memberships set display_name = 'Nuevo nombre' where id = %s", [t.membership.id])
        assert cur.rowcount == 1


def test_quitar_el_vinculo_elimina_la_fila_del_indice(make_tenant, make_identity, link, owner_conn):
    t = make_tenant()
    ident = make_identity()
    m = link(t, ident)
    assert IdentityMembership.objects.filter(membership_id=m.id).exists()
    with owner_conn.transaction():
        owner_conn.execute("select set_config('app.tenant_id', %s, true)", [str(t.id)])
        owner_conn.execute("update memberships set identity_id = null where id = %s", [m.id])
    assert not IdentityMembership.objects.filter(membership_id=m.id).exists()


def test_estado_de_la_sesion_en_cada_etapa(make_tenant, make_identity, link):
    a, b = make_tenant("Uno"), make_tenant("Dos")
    ident = make_identity()
    m = link(a, ident)
    link(b, ident)
    client = _client()
    url = "/api/v1/auth/session/"
    assert client.get(url).json() == {"authenticated": False, "via": None, "memberships": [], "current": None}
    _login(client, ident.email)
    state = client.get(url).json()
    assert state["authenticated"] and state["current"] is None and len(state["memberships"]) == 2
    client.post(SELECT, {"membership_id": str(m.id)}, format="json")
    assert client.get(url).json()["current"]["name"] == "Uno"
    client.post(LOGOUT, format="json")
    assert client.get(url).json()["authenticated"] is False
