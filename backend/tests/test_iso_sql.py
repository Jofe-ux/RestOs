"""Pruebas de aislamiento con SQL DIRECTO usando el rol de aplicación (sin ORM, sin middleware).

Demuestran que las garantías viven en la base de datos (docs/MODELO_MULTI_TENANT.md §11):
ISO-01, 02, 03, 04, 05, 11, 12 (a nivel SQL), 13, 16 (parcial), 22 (parcial).
"""
import os
import uuid

import pytest
from psycopg import errors

from apps.core.models import Branch
from apps.tenancy.context import tenant_context

from .conftest import connect, sql_session

TENANT_TABLES = [
    "branches", "memberships", "branch_settings", "audit_log", "outbox_events", "tenant_event_counters", "idempotency_keys",
    "roles", "membership_branch_roles", "employee_profiles", "tenant_settings", "payment_methods", "role_permissions",
    "devices", "membership_pins", "pin_terminal_states", "pin_attempts",
    "notifications", "notification_reads",
]
APPEND_ONLY_TABLES = {"audit_log", "pin_attempts", "notifications", "notification_reads"}  # clase A (MODELO_DATOS §16)
PLATFORM_TABLES = [
    "tenants", "identities", "identity_memberships", "modules", "plans", "plan_prices", "plan_modules", "plan_limits",
    "tenant_modules", "tenant_limit_overrides", "billing_policies", "subscriptions", "subscription_payments",
    "payment_reports", "grace_extensions", "platform_audit_log",
    "provisioning_jobs", "tenant_seed_log", "auth_tokens", "platform_users",
    "permissions",
]
SYSTEM_TABLES = ["django_migrations"]


def _two(make_tenant):
    return make_tenant("Tenant A"), make_tenant("Tenant B")


def test_iso01_toda_tabla_de_negocio_tiene_tenant_id_rls_forzada_y_politicas(owner_conn):
    rows = owner_conn.execute(
        """
        select c.relname, c.relrowsecurity, c.relforcerowsecurity
        from pg_class c join pg_namespace n on n.oid = c.relnamespace
        where n.nspname = 'public' and c.relkind = 'r'
        """
    ).fetchall()
    tables = {r[0]: (r[1], r[2]) for r in rows}
    # Toda tabla debe estar CLASIFICADA: tenant, plataforma o sistema. Una tabla nueva sin clasificar falla.
    unclassified = set(tables) - set(TENANT_TABLES) - set(PLATFORM_TABLES) - set(SYSTEM_TABLES)
    assert not unclassified, f"Tablas sin clasificar (MODELO_DATOS §15): {unclassified}"
    for table in TENANT_TABLES:
        enabled, forced = tables[table]
        assert enabled and forced, f"{table}: RLS no está habilitada y forzada"
        has_tenant_id = owner_conn.execute(
            "select 1 from information_schema.columns where table_name=%s and column_name='tenant_id' and is_nullable='NO'", [table]
        ).fetchone()
        assert has_tenant_id, f"{table}: falta tenant_id NOT NULL"
        cmds = {r[0] for r in owner_conn.execute("select cmd from pg_policies where tablename=%s", [table]).fetchall()}
        required = {"SELECT", "INSERT"} if table in APPEND_ONLY_TABLES else {"SELECT", "INSERT", "UPDATE"}
        assert required <= cmds, f"{table}: faltan políticas por comando ({cmds})"
        if table in APPEND_ONLY_TABLES:
            assert "UPDATE" not in cmds and "DELETE" not in cmds, f"{table}: clase A no debe tener política de UPDATE/DELETE"
        uniq = owner_conn.execute(
            """select 1 from pg_constraint where conrelid = %s::regclass and contype='u'
               and (select array_agg(attname order by attname) from pg_attribute
                    where attrelid = conrelid and attnum = any(conkey)) = array['id','tenant_id']::name[]""",
            [table],
        ).fetchone()
        assert uniq, f"{table}: falta UNIQUE (tenant_id, id)"
    # La tabla de plataforma NO tiene RLS (no es de tenant) y es inaccesible para el rol de aplicación (ISO-13).
    assert tables["tenants"] == (False, False)


def test_iso02_con_contexto_de_a_solo_se_ven_filas_de_a(make_tenant):
    a, b = _two(make_tenant)
    for table in TENANT_TABLES:
        with sql_session("app", a.id) as cur:
            cur.execute(f'select distinct tenant_id from "{table}"')
            assert {r[0] for r in cur.fetchall()} <= {a.id}, f"{table} muestra filas de otro tenant"
    with sql_session("app", a.id) as cur:
        cur.execute("select count(*) from branches")
        assert cur.fetchone()[0] == 2  # las 2 sucursales de A, ninguna de B
        cur.execute("select id from branches where id = %s", [b.branches[0].id])
        assert cur.fetchall() == []  # ni siquiera pidiendo el id exacto de B


def test_iso03_sin_contexto_no_hay_datos_de_negocio(make_tenant):
    make_tenant("Tenant A")
    for table in TENANT_TABLES:
        with sql_session("app") as cur:
            cur.execute(f'select count(*) from "{table}"')
            assert cur.fetchone()[0] == 0, f"{table} devolvió filas sin contexto"


def test_iso04_no_se_puede_insertar_con_el_tenant_de_otro(make_tenant):
    a, b = _two(make_tenant)
    with sql_session("app", a.id) as cur:
        with pytest.raises(errors.InsufficientPrivilege):  # new row violates row-level security policy
            cur.execute(
                "insert into branches (id, tenant_id, name, code, is_active, created_at, updated_at) "
                "values (%s, %s, 'x', 'ZZ', true, now(), now())",
                [uuid.uuid4(), b.id],
            )


def test_iso04b_sin_contexto_tampoco_se_puede_insertar(make_tenant):
    a, _ = _two(make_tenant)
    with sql_session("app") as cur:
        with pytest.raises(errors.InsufficientPrivilege):
            cur.execute(
                "insert into branches (id, tenant_id, name, code, is_active, created_at, updated_at) "
                "values (%s, %s, 'x', 'ZZ', true, now(), now())",
                [uuid.uuid4(), a.id],
            )


def test_iso05_update_y_delete_de_filas_ajenas(make_tenant):
    a, b = _two(make_tenant)
    with sql_session("app", a.id) as cur:
        cur.execute("update branches set name = 'hackeado' where id = %s", [b.branches[0].id])
        assert cur.rowcount == 0  # RLS oculta la fila: no hay nada que actualizar
    # DELETE ni siquiera está concedido a la aplicación en tablas de configuración (clase F)
    with sql_session("app", a.id) as cur:
        with pytest.raises(errors.InsufficientPrivilege):
            cur.execute("delete from branches where id = %s", [b.branches[0].id])
    # mover una fila propia al tenant de otro tampoco es posible (WITH CHECK del UPDATE)
    with sql_session("app", a.id) as cur:
        with pytest.raises(errors.InsufficientPrivilege):
            cur.execute("update branches set tenant_id = %s where id = %s", [b.id, a.branches[0].id])
    # y B conserva sus datos intactos
    with tenant_context(b.id):
        assert Branch.objects.get(id=b.branches[0].id).name != "hackeado"


def test_iso11_la_clave_foranea_compuesta_impide_apuntar_a_otro_tenant(make_tenant):
    a, b = _two(make_tenant)
    with sql_session("app", a.id) as cur:
        # configuración de A que apunta a una sucursal de B: el tenant_id es de A, el branch_id es de B
        with pytest.raises(errors.ForeignKeyViolation):
            cur.execute(
                "insert into branch_settings (id, tenant_id, branch_id, key, value, created_at, updated_at) "
                "values (%s, %s, %s, 'k', '{}', now(), now())",
                [uuid.uuid4(), a.id, b.branches[0].id],
            )
    with sql_session("app", a.id) as cur:  # control positivo: apuntar a una sucursal propia sí funciona
        cur.execute(
            "insert into branch_settings (id, tenant_id, branch_id, key, value, created_at, updated_at) "
            "values (%s, %s, %s, 'k', '{}', now(), now())",
            [uuid.uuid4(), a.id, a.branches[0].id],
        )
        assert cur.rowcount == 1


def test_iso12_el_contexto_no_sobrevive_a_la_transaccion_en_la_misma_conexion(make_tenant):
    a, b = _two(make_tenant)
    conn = connect("app")
    try:
        pid = conn.execute("select pg_backend_pid()").fetchone()[0]
        conn.rollback()
        for tenant in (a, b, a):
            with conn.cursor() as cur:
                cur.execute("select set_config('app.tenant_id', %s, true)", [str(tenant.id)])
                cur.execute("select distinct tenant_id from branches")
                assert {r[0] for r in cur.fetchall()} == {tenant.id}
            conn.commit()
            # misma conexión, sin contexto: nada
            assert conn.execute("select pg_backend_pid()").fetchone()[0] == pid
            assert conn.execute("select count(*) from branches").fetchone()[0] == 0
            assert conn.execute("select nullif(current_setting('app.tenant_id', true), '')").fetchone()[0] is None
            conn.commit()
        # una transacción que FALLA tampoco deja contexto
        with pytest.raises(errors.UndefinedTable):
            conn.execute("select set_config('app.tenant_id', %s, true)", [str(a.id)])
            conn.execute("select * from tabla_que_no_existe")
        conn.rollback()
        assert conn.execute("select count(*) from branches").fetchone()[0] == 0
    finally:
        conn.rollback()
        conn.close()


def test_iso13_el_rol_de_aplicacion_no_lee_tablas_de_plataforma(make_tenant):
    a, _ = _two(make_tenant)
    with sql_session("app", a.id) as cur:
        with pytest.raises(errors.InsufficientPrivilege):
            cur.execute("select * from tenants")
    with sql_session("app", a.id) as cur:  # lo único visible: su propia fila, por la vista
        cur.execute("select id, status from tenant_self_view")
        assert cur.fetchall() == [(a.id, "active")]
    with sql_session("app") as cur:
        cur.execute("select count(*) from tenant_self_view")
        assert cur.fetchone()[0] == 0


def test_iso16_la_plataforma_no_tiene_privilegios_sobre_tablas_de_negocio(make_tenant):
    a, _ = _two(make_tenant)
    for table in TENANT_TABLES:
        for stmt in (f'select 1 from "{table}"', f'delete from "{table}"', f'update "{table}" set tenant_id = tenant_id'):
            with sql_session("platform", a.id) as cur:
                with pytest.raises(errors.InsufficientPrivilege):
                    cur.execute(stmt)
        with sql_session("platform", a.id) as cur:
            with pytest.raises(errors.InsufficientPrivilege):
                cur.execute(f'insert into "{table}" (id) values (gen_random_uuid())')


def test_iso22_ningun_rol_de_aplicacion_omite_rls(owner_conn):
    rows = owner_conn.execute("select rolname, rolsuper, rolbypassrls from pg_roles where rolname like 'restoos\\_%'").fetchall()
    assert {r[0] for r in rows} >= {"restoos_owner", "restoos_app", "restoos_platform", "restoos_provisioner", "restoos_auth", "restoos_maintenance"}
    for name, superuser, bypass in rows:
        assert not superuser, f"{name} es superusuario"
        assert not bypass, f"{name} tiene BYPASSRLS"


@pytest.mark.skipif(os.environ.get("DB_POOLER") != "1", reason="solo con PgBouncer en modo transacción (DB_POOLER=1)")
def test_iso12_pooler_la_conexion_de_servidor_se_reutiliza_entre_clientes_sin_heredar_contexto(make_tenant):
    """Dos CLIENTES distintos terminan usando la MISMA conexión de servidor y el segundo no ve nada del primero."""
    a, _ = _two(make_tenant)
    first = connect("app")
    server_pid = None
    try:
        with first.cursor() as cur:
            cur.execute("select set_config('app.tenant_id', %s, true)", [str(a.id)])
            cur.execute("select pg_backend_pid(), count(*) from branches")
            server_pid, visible = cur.fetchone()
            assert visible == 2
        first.commit()
    finally:
        first.close()
    pids = set()
    for _ in range(5):  # varios clientes nuevos: en algún momento recibirán la misma conexión de servidor
        second = connect("app")
        try:
            with second.cursor() as cur:
                cur.execute("select pg_backend_pid(), count(*), nullif(current_setting('app.tenant_id', true), '') from branches")
                pid, visible, ctx = cur.fetchone()
                pids.add(pid)
                assert visible == 0 and ctx is None, "el contexto de un cliente anterior sobrevivió en la conexión de servidor"
            second.commit()
        finally:
            second.close()
    assert server_pid in pids, "no se llegó a reutilizar la conexión de servidor: la prueba no demostraría nada"
