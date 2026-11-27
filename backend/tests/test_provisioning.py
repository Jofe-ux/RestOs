"""Aprovisionamiento (F1, AC-F1/F1b/F1c; MODELO_MULTI_TENANT §4.3.1; ISO-23..27)."""
import re
import threading
import uuid
from datetime import timedelta

import pytest
from django.core import mail
from django.core.management import call_command
from django.db import connections, transaction
from django.utils import timezone
from psycopg import errors
from rest_framework.test import APIClient

from apps.billing.models import Plan, PlanLimit, PlanModule, PlatformAuditLog, Subscription, TenantModule
from apps.core.models import Branch, Membership, MembershipBranchRole, PaymentMethod, Role, TenantSetting
from apps.identity import services as identity
from apps.identity.models import Identity
from apps.provisioning import services
from apps.provisioning.models import AuthToken, ProvisioningJob, TenantSeedLog
from apps.tenancy.context import tenant_context
from apps.tenancy.models import Tenant

from .conftest import sql_session
from .test_account_security import enroll

PASSWORD = "una-contrasena-larga-1"
ACCEPT = "/api/v1/auth/invitations/accept/"
SEEDED = [
    "tenant_event_counters", "tenant_settings", "payment_methods", "roles", "branches", "memberships",
    "employee_profiles", "membership_branch_roles", "role_permissions",
]
STEPS = ["counters", "settings", "payment_methods", "roles", "branches", "memberships", "employee_profiles",
         "membership_branch_roles", "audit"]


@pytest.fixture
def plan():
    plan = Plan.objects.create(name=f"Completo {uuid.uuid4().hex[:8]}", trial_days=14)
    for code in ("floor", "menu", "orders", "pos"):
        PlanModule.objects.create(plan=plan, module_id=code)
    PlanLimit.objects.create(plan=plan, key="max_branches", value=2)
    return plan


def _request(plan, **kw):
    slug = kw.pop("slug", f"local-{uuid.uuid4().hex[:8]}")
    data = dict(
        slug=slug, trade_name="Mi Local", plan_id=plan.pk, admin_name="Ana Dueña",
        admin_email=f"{slug}@ejemplo.test",
    )
    data.update(kw)
    return services.Request(**data)


def _provision(plan, key=None, **kw):
    request = _request(plan, **kw)
    job, created = services.provision(request, idempotency_key=key or uuid.uuid4().hex, actor="super")
    return request, job, created


def _token_from_mail():
    return re.search(r"#token=(\S+)", mail.outbox[-1].body).group(1)


def _client():
    return APIClient(REMOTE_ADDR=f"10.9.{uuid.uuid4().int % 250}.{uuid.uuid4().int % 250}")


def _counts(owner_conn, tenant_id):
    result = {}
    with owner_conn.transaction():
        owner_conn.execute("select set_config('app.tenant_id', %s, true)", [str(tenant_id)])
        for table in SEEDED:
            result[table] = owner_conn.execute(f"select count(*) from {table} where tenant_id = %s", [tenant_id]).fetchone()[0]
    return result


# ------------------------------------------------------------------ alta completa
def test_el_alta_deja_el_restaurante_listo(plan):
    _, job, created = _provision(plan, limits={"max_branches": 5})
    assert created and job.status == "db_committed"
    tenant = Tenant.objects.get(pk=job.tenant_id)
    assert tenant.status == "active"
    sub = Subscription.objects.get(tenant_id=tenant.id)
    assert sub.status == "trialing" and sub.plan_id == plan.pk
    assert set(TenantModule.objects.filter(tenant_id=tenant.id, enabled=True).values_list("module_id", flat=True)) == {
        "floor", "menu", "orders", "pos"}
    with tenant_context(tenant.id):
        assert Role.objects.count() == 13 and Role.objects.get(base_code="PRO").is_locked
        assert set(PaymentMethod.objects.values_list("code", flat=True)) == {"cash", "card", "qr", "transfer", "other"}
        assert TenantSetting.objects.get(key="pin_length").value == 4
        member = Membership.objects.get()
        assert member.status == "invited"
        assignment = MembershipBranchRole.objects.get()
        assert assignment.role.base_code == "PRO" and assignment.branch == Branch.objects.get()
    assert PlatformAuditLog.objects.filter(tenant_id=tenant.id, action="tenant.provision").exists()
    assert not mail.outbox  # el correo va después del COMMIT


def test_flujo_de_punta_a_punta_invitacion_login_y_uso(plan, api_client_for):
    request, job, _ = _provision(plan)
    other_request, other_job, _ = _provision(plan)
    mail.outbox.clear()
    assert services.finish_provisioning(job.pk) == "completed"
    assert len(mail.outbox) == 1 and mail.outbox[0].to == [request.admin_email]
    token = _token_from_mail()
    assert not AuthToken.objects.filter(token_hash=token).exists()  # solo se guarda el hash

    client = _client()
    assert client.post(ACCEPT, {"token": token, "password": PASSWORD}, format="json").status_code == 204
    login = client.post("/api/v1/auth/login/", {"email": request.admin_email, "password": PASSWORD}, format="json")
    assert [m["name"] for m in login.json()["memberships"]] == ["Mi Local"]
    membership = login.json()["memberships"][0]["membership_id"]
    assert client.post("/api/v1/auth/select/", {"membership_id": membership}, format="json").status_code == 200
    enroll(client)  # el propietario administra solo con el segundo factor
    branches = client.get("/api/v1/branches/").json()
    assert [b["name"] for b in branches] == ["Principal"]  # AC-F1: solo sus datos
    # el límite del plan rige: 2 sucursales
    assert client.post("/api/v1/branches/", {"code": "B2", "name": "Dos"}, format="json").status_code == 201
    assert client.post("/api/v1/branches/", {"code": "B3", "name": "Tres"}, format="json").status_code == 409


def test_el_propietario_conserva_acceso_si_se_suspende(plan):
    from apps.billing import services as billing

    request, job, _ = _provision(plan)
    services.finish_provisioning(job.pk)
    client = _client()
    client.post(ACCEPT, {"token": _token_from_mail(), "password": PASSWORD}, format="json")
    m = client.post("/api/v1/auth/login/", {"email": request.admin_email, "password": PASSWORD}, format="json").json()
    client.post("/api/v1/auth/select/", {"membership_id": m["memberships"][0]["membership_id"]}, format="json")
    billing.suspend(Subscription.objects.get(tenant_id=job.tenant_id).pk, actor="super", reason="mora")
    assert client.get("/api/v1/branches/").status_code == 200  # RN-SUB-11: el propietario puede consultar


# ------------------------------------------------------------------ invitaciones
def test_la_invitacion_es_de_un_solo_uso_y_vence(plan):
    _, job, _ = _provision(plan)
    services.finish_provisioning(job.pk)
    token = _token_from_mail()
    client = _client()
    AuthToken.objects.filter(tenant_id=job.tenant_id).update(expires_at=timezone.now() - timedelta(seconds=1))
    expired = client.post(ACCEPT, {"token": token, "password": PASSWORD}, format="json")
    AuthToken.objects.filter(tenant_id=job.tenant_id).update(expires_at=timezone.now() + timedelta(days=1))
    assert client.post(ACCEPT, {"token": token, "password": PASSWORD}, format="json").status_code == 204
    reused = client.post(ACCEPT, {"token": token, "password": "otra-contrasena-larga"}, format="json")
    unknown = client.post(ACCEPT, {"token": "no-existe", "password": PASSWORD}, format="json")
    assert expired.status_code == reused.status_code == unknown.status_code == 400
    assert expired.json() == reused.json() == unknown.json()


def test_contrasena_corta_no_consume_la_invitacion(plan):
    _, job, _ = _provision(plan)
    services.finish_provisioning(job.pk)
    token = _token_from_mail()
    assert _client().post(ACCEPT, {"token": token, "password": "corta"}, format="json").status_code == 400
    assert _client().post(ACCEPT, {"token": token, "password": PASSWORD}, format="json").status_code == 204


def test_correo_con_identidad_previa_se_vincula_sin_cambiar_su_contrasena(plan):
    email = f"{uuid.uuid4().hex[:8]}@ejemplo.test"
    existing = identity.create_identity(email, "contrasena-original-1")
    _, first, _ = _provision(plan, admin_email=email.upper())
    services.finish_provisioning(first.pk)
    r = _client().post(ACCEPT, {"token": _token_from_mail(), "password": "contrasena-del-atacante"}, format="json")
    assert r.status_code == 204  # misma respuesta que para una cuenta nueva
    assert Identity.objects.filter(email=email).count() == 1
    assert identity.authenticate(email, "contrasena-original-1").ok
    assert not identity.authenticate(email, "contrasena-del-atacante").ok
    assert len(identity.list_memberships(existing.id)) == 1


def test_identidad_deshabilitada_no_canjea_la_invitacion(plan):
    email = f"{uuid.uuid4().hex[:8]}@ejemplo.test"
    existing = identity.create_identity(email, PASSWORD)
    Identity.objects.filter(pk=existing.pk).update(status="disabled")
    _, job, _ = _provision(plan, admin_email=email)
    services.finish_provisioning(job.pk)
    assert _client().post(ACCEPT, {"token": _token_from_mail(), "password": PASSWORD}, format="json").status_code == 400
    assert AuthToken.objects.get(tenant_id=job.tenant_id).used_at is None


# ------------------------------------------------------------------ idempotencia y recuperación
def test_repetir_la_solicitud_no_duplica(plan):  # AC-F1b
    request, job, _ = _provision(plan, key="clave-1-" + uuid.uuid4().hex)
    again, created = services.provision(request, idempotency_key=job.idempotency_key, actor="super")
    assert not created and again.pk == job.pk
    assert Tenant.objects.filter(slug=request.slug).count() == 1
    assert Subscription.objects.filter(tenant_id=job.tenant_id).count() == 1
    assert AuthToken.objects.filter(tenant_id=job.tenant_id).count() == 1
    with pytest.raises(services.IdempotencyMismatch):
        services.provision(_request(plan), idempotency_key=job.idempotency_key, actor="super")


def test_solicitudes_simultaneas_con_la_misma_clave_crean_un_solo_restaurante(plan):
    request, key = _request(plan), uuid.uuid4().hex
    results, failures = [], []

    def work():
        try:
            results.append(services.provision(request, idempotency_key=key, actor="super"))
        except Exception as exc:  # noqa: BLE001
            failures.append(exc)
        finally:
            connections.close_all()

    threads = [threading.Thread(target=work) for _ in range(4)]
    for th in threads:
        th.start()
    for th in threads:
        th.join(60)
    assert not failures, failures
    assert sorted(created for _, created in results) == [False, False, False, True]
    assert len({job.tenant_id for job, _ in results}) == 1
    assert Tenant.objects.filter(slug=request.slug).count() == 1


def test_identificador_ya_usado(plan):
    request, _, _ = _provision(plan)
    with pytest.raises(services.SlugTaken):
        _provision(plan, slug=request.slug)


def test_el_barrido_completa_un_trabajo_interrumpido_una_sola_vez(plan):  # AC-F1c
    request, job, _ = _provision(plan)
    mail.outbox.clear()

    def sent():  # el barrido también retoma trabajos de otras pruebas: se cuentan solo los de este destinatario
        return sum(m.to == [request.admin_email] for m in mail.outbox)

    services.sweep_pending()
    assert sent() == 0  # aún no pasaron 5 minutos
    ProvisioningJob.objects.filter(pk=job.pk).update(updated_at=timezone.now() - timedelta(minutes=6))
    assert services.sweep_pending() >= 1
    assert sent() == 1
    assert services.finish_provisioning(job.pk) == "completed"
    services.sweep_pending(older_than=timedelta(0))
    assert sent() == 1
    assert ProvisioningJob.objects.get(pk=job.pk).status == "completed"


def test_correo_caido_conserva_el_restaurante_y_reintenta(plan, monkeypatch):
    _, job, _ = _provision(plan)

    def boom(*a, **k):
        raise ConnectionError("proveedor caído")

    monkeypatch.setattr(services, "send_mail", boom)
    assert services.finish_provisioning(job.pk) == "db_committed"
    saved = ProvisioningJob.objects.get(pk=job.pk)
    assert saved.attempts == 1 and "proveedor" in saved.last_error
    assert Tenant.objects.get(pk=job.tenant_id).status == "active"
    for _ in range(services.MAX_ATTEMPTS - 1):
        state = services.finish_provisioning(job.pk)
    assert state == "failed"


def test_error_antes_del_commit_no_deja_nada(plan, monkeypatch, owner_conn):
    request = _request(plan)
    monkeypatch.setattr(services.tenancy, "activate_tenant", lambda tenant_id: (_ for _ in ()).throw(RuntimeError("corte")))
    with pytest.raises(RuntimeError):
        services.provision(request, idempotency_key="k-" + request.slug, actor="super")
    assert not Tenant.objects.filter(slug=request.slug).exists()
    assert not ProvisioningJob.objects.filter(idempotency_key="k-" + request.slug).exists()
    assert owner_conn.execute(
        "select count(*) from tenant_seed_log l where not exists (select 1 from tenants t where t.id = l.tenant_id)"
    ).fetchone()[0] == 0


# ------------------------------------------------------------------ función de siembra (ISO-23..26)
def _new_tenant():
    return Tenant.objects.create(slug=f"s-{uuid.uuid4().hex[:10]}", trade_name="Semilla", status="provisioning")


def _seed_args(tenant_id):
    return [tenant_id, 1, uuid.uuid4(), "Admin", "admin@ejemplo.test", uuid.uuid4(), "CEN", "Principal"]


SEED_SQL = "select provisioning.seed_tenant(%s, %s, %s, %s, %s, %s, %s, %s)"


def test_iso23_privilegios_del_aprovisionador_son_exactamente_los_permitidos(owner_conn):
    from importlib import import_module

    allowed = {
        **import_module("apps.provisioning.migrations.0002_seed_and_invitations").PROVISIONER_GRANTS,
        **import_module("apps.provisioning.migrations.0003_seed_role_permissions").EXTRA_GRANTS,
    }
    expected = {(table, priv) for table, privs in allowed.items() for priv in privs}
    real = set(owner_conn.execute(
        "select table_name, privilege_type from information_schema.role_table_grants where grantee = 'restoos_provisioner'"
    ).fetchall())
    assert real == expected
    assert not owner_conn.execute(
        "select count(*) from information_schema.column_privileges c where grantee = 'restoos_provisioner' "
        "and not exists (select 1 from information_schema.role_table_grants t where t.grantee = c.grantee "
        "and t.table_name = c.table_name and t.privilege_type = c.privilege_type)"
    ).fetchone()[0]
    role = owner_conn.execute(
        "select rolcanlogin, rolsuper, rolbypassrls from pg_roles where rolname = 'restoos_provisioner'").fetchone()
    assert role == (False, False, False)


def test_el_rol_de_invitaciones_solo_tiene_lo_minimo(owner_conn):
    real = set(owner_conn.execute(
        "select table_name, column_name, privilege_type from information_schema.column_privileges "
        "where grantee = 'restoos_invitations'").fetchall())
    updates = {(t, c) for t, c, p in real if p == "UPDATE"}
    assert updates == {("auth_tokens", "used_at"), ("auth_tokens", "identity_id"), ("auth_tokens", "updated_at"),
                       ("memberships", "identity_id"), ("memberships", "status"), ("memberships", "accepted_at"),
                       ("memberships", "updated_at")}
    assert {t for t, _, _ in real} == {"auth_tokens", "tenants", "identities", "memberships"}
    assert not [r for r in real if r[2] == "DELETE"]
    assert owner_conn.execute(
        "select rolcanlogin, rolsuper, rolbypassrls from pg_roles where rolname = 'restoos_invitations'"
    ).fetchone() == (False, False, False)


@pytest.mark.parametrize("role", ["app", "owner"])
def test_solo_la_plataforma_ejecuta_la_siembra(role, owner_conn):
    for name in ("restoos_app", "restoos_auth", "restoos_invitations", "public"):
        assert not owner_conn.execute(
            "select has_function_privilege(%s, "
            "'provisioning.seed_tenant(uuid, integer, uuid, text, text, uuid, text, text)', 'EXECUTE')", [name]
        ).fetchone()[0], name
    if role == "app":
        with sql_session("app") as cur:
            with pytest.raises(errors.InsufficientPrivilege):
                cur.execute(SEED_SQL, _seed_args(uuid.uuid4()))


def test_siembra_exige_restaurante_en_aprovisionamiento_y_version_conocida():
    active = Tenant.objects.create(slug=f"a-{uuid.uuid4().hex[:8]}", trade_name="Activo", status="active")
    for args in (_seed_args(active.id), _seed_args(uuid.uuid4()), [_new_tenant().id, 99, *_seed_args(None)[2:]]):
        with sql_session("platform") as cur:
            with pytest.raises(errors.InvalidParameterValue):
                cur.execute(SEED_SQL, args)


def test_iso24_la_siembra_repetida_no_duplica(owner_conn):
    tenant = _new_tenant()
    with transaction.atomic(using="platform"), connections["platform"].cursor() as cur:
        cur.execute("select set_config('app.tenant_id', 'previo', true)")
        cur.execute(SEED_SQL, _seed_args(tenant.id))
        assert cur.fetchone()[0] is True
        cur.execute("select current_setting('app.tenant_id', true)")
        assert cur.fetchone()[0] == "previo"  # restaura el contexto anterior
    first = _counts(owner_conn, tenant.id)
    with transaction.atomic(using="platform"), connections["platform"].cursor() as cur:
        cur.execute(SEED_SQL, _seed_args(tenant.id))
        assert cur.fetchone()[0] is False
    assert _counts(owner_conn, tenant.id) == first and first["roles"] == 13
    assert TenantSeedLog.objects.filter(tenant_id=tenant.id).count() == 1


@pytest.mark.parametrize("step", STEPS)
def test_iso25_un_fallo_en_cualquier_paso_revierte_todo(step, owner_conn):
    tenant = _new_tenant()
    with pytest.raises(Exception, match="fallo inyectado"):
        with transaction.atomic(using="platform"), connections["platform"].cursor() as cur:
            cur.execute("select set_config('provisioning.fail_after', %s, true)", [step])
            cur.execute(SEED_SQL, _seed_args(tenant.id))
    assert set(_counts(owner_conn, tenant.id).values()) == {0}
    assert not TenantSeedLog.objects.filter(tenant_id=tenant.id).exists()
    assert not PlatformAuditLog.objects.filter(tenant_id=tenant.id).exists()


def test_iso26_dos_conexiones_siembran_una_sola_vez(owner_conn):
    tenant = _new_tenant()
    results, failures = [], []
    barrier = threading.Barrier(2)

    def work():
        try:
            with transaction.atomic(using="platform"), connections["platform"].cursor() as cur:
                barrier.wait(10)
                cur.execute(SEED_SQL, _seed_args(tenant.id))
                results.append(cur.fetchone()[0])
        except Exception as exc:  # noqa: BLE001
            failures.append(exc)
        finally:
            connections.close_all()

    threads = [threading.Thread(target=work) for _ in range(2)]
    for th in threads:
        th.start()
    for th in threads:
        th.join(60)
    assert not failures, failures
    assert sorted(results) == [False, True]
    counts = _counts(owner_conn, tenant.id)
    assert counts["roles"] == 13 and counts["memberships"] == 1 and counts["branches"] == 1


def test_el_registro_de_siembra_es_inalterable():
    with sql_session("platform") as cur:
        with pytest.raises(errors.InsufficientPrivilege):
            cur.execute("delete from tenant_seed_log")


def test_comando_de_consola(plan, capsys):
    slug = f"cmd-{uuid.uuid4().hex[:8]}"
    args = ["provision_tenant", "--slug", slug, "--name", "Por consola", "--plan", plan.name,
            "--admin-name", "Ana", "--admin-email", f"{slug}@ejemplo.test", "--key", slug]
    call_command(*args)
    call_command(*args)
    out = capsys.readouterr().out
    assert "creado" in out and "ya existía" in out
    assert Tenant.objects.filter(slug=slug).count() == 1
