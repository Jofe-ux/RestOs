"""Planes y suscripciones: estados, restricciones, módulos, límites, pagos y privilegios (RN-SUB, RN-MOD)."""
import datetime as dt
import threading
import uuid
import zoneinfo
from decimal import Decimal

import pytest
from django.db import connections
from django.urls import URLPattern, URLResolver, get_resolver
from psycopg import errors

from apps.billing import hooks, services
from apps.billing.middleware import SAFE_METHODS
from apps.billing.models import (
    BillingPolicy,
    GraceExtension,
    Plan,
    PlanLimit,
    PlanModule,
    PlatformAuditLog,
    Subscription,
    SubscriptionPayment,
    TenantLimitOverride,
    TenantModule,
)
from apps.billing.states import OP_CLASSES, Facts, Policy, decide, evaluate
from apps.core.models import Branch
from apps.tenancy.context import tenant_context

from .conftest import sql_session

TZ = zoneinfo.ZoneInfo("America/La_Paz")
DUE = dt.date(2027, 3, 10)


def at(day: dt.date, hour: int = 12) -> dt.datetime:
    return dt.datetime.combine(day, dt.time(hour), tzinfo=TZ)


def plus(days: int) -> dt.date:
    return DUE + dt.timedelta(days=days)


# ------------------------------------------------------------------ reglas puras
@pytest.mark.parametrize(
    "status, when, open_ops, expected",
    [
        ("active", at(plus(-1)), False, "active"),
        ("active", at(DUE, 0), False, "grace"),  # AC-SUB-01: vence hoy sin pago
        ("grace", at(plus(6), 23), False, "grace"),
        ("grace", at(plus(7), 0), False, "restricted"),  # AC-SUB-02: sin operaciones abiertas, corte inmediato
        ("grace", at(plus(7), 3), True, "grace"),  # AC-SUB-11: con una mesa abierta se espera al corte
        ("grace", at(plus(7), 4), True, "restricted"),  # hora de corte 04:00
        ("grace", at(plus(9), 1), True, "restricted"),
        ("restricted", at(plus(30)), True, "restricted"),
        ("restricted", at(plus(-1)), False, "active"),  # el vencimiento se movió al futuro
        ("suspended", at(plus(-1)), False, "suspended"),
        ("cancelled", at(plus(-1)), False, "cancelled"),
    ],
)
def test_evaluacion_de_estado(status, when, open_ops, expected):
    assert evaluate(Facts(status, DUE), when, open_ops).status == expected


def test_prueba_gratuita_y_modo_posterior_a_la_gracia():
    facts = Facts("trialing", DUE, trial_ends_on=DUE)
    assert evaluate(facts, at(plus(-1)), False).status == "trialing"
    assert evaluate(facts, at(DUE, 0), False).status == "expired_trial"
    assert evaluate(Facts("grace", DUE, post_grace_mode="suspended"), at(plus(8)), False).status == "suspended"
    extended = Facts("grace", DUE, extra_days=5)
    assert evaluate(extended, at(plus(11)), False) .status == "grace"
    assert evaluate(extended, at(plus(12)), False).status == "restricted"


def test_evaluacion_es_convergente():
    first = evaluate(Facts("active", DUE), at(plus(8)), False)
    again = evaluate(Facts(first.status, DUE), at(plus(8)), False)
    assert first == again


@pytest.mark.parametrize("status", ["trialing", "active", "grace"])
def test_operativos_permiten_todo(status):
    assert all(decide(status, c, Policy(), privileged=False, has_pendings=False) is None for c in OP_CLASSES)


@pytest.mark.parametrize("status", ["restricted", "expired_trial", None])
def test_restringido_solo_bloquea_crear(status):
    result = {c: decide(status, c, Policy(), privileged=False, has_pendings=False) for c in OP_CLASSES}
    assert result == {"read": None, "export": None, "settle": None, "admin": None, "create": "subscription_restricted"}


def test_suspendido_cancelado_y_politicas():
    d = lambda s, c, p=False, h=False, pol=None: decide(s, c, pol or Policy(), privileged=p, has_pendings=h)  # noqa: E731
    assert d("suspended", "read") == "account_suspended"
    assert d("suspended", "settle", h=True) is None and d("suspended", "read", h=True) is None
    assert d("suspended", "admin", h=True) == "account_suspended"
    assert d("suspended", "export", p=True) is None
    assert d("suspended", "create", p=True) == "subscription_restricted"
    assert d("cancelled", "export", p=True) is None
    assert d("cancelled", "settle", p=True) == "subscription_cancelled"
    assert d("cancelled", "read") == "subscription_cancelled"
    assert d("restricted", "export", pol=Policy(allow_export=False)) == "subscription_restricted"
    closed = Policy(allow_close_cash=False, allow_resolve_orders=False)
    assert d("restricted", "settle", pol=closed) == "subscription_restricted"
    with pytest.raises(ValueError):
        d("active", "otra")


# ------------------------------------------------------------------ ciclo de vida en la base
def _sub(tenant) -> Subscription:
    return Subscription.objects.get(pk=tenant.subscription.pk)


def _due(tenant, days_ago: int) -> dt.date:
    """Mueve el vencimiento de la suscripción a ``days_ago`` días atrás (hora local)."""
    day = services.local_now(tenant.id).date() - dt.timedelta(days=days_ago)
    Subscription.objects.filter(pk=tenant.subscription.pk).update(current_period_end=day, base_period_end=day)
    return day


def test_evaluacion_programada_es_idempotente_y_audita_una_vez(make_tenant):
    t = make_tenant()
    _due(t, 0)
    assert services.evaluate_all() == 1
    version = _sub(t).version
    assert services.evaluate_all() == 0  # AC-SUB-08
    sub = _sub(t)
    assert sub.status == "grace" and sub.version == version
    assert PlatformAuditLog.objects.filter(tenant_id=t.id, action="subscription.status").count() == 1


def test_corte_controlado_usa_las_operaciones_abiertas(make_tenant, monkeypatch):
    t = make_tenant()
    due = _due(t, 7)
    monkeypatch.setattr(hooks, "_open_operations", [lambda tenant_id: True])
    services.reevaluate(t.subscription.pk, now=at(due + dt.timedelta(days=7), 2))
    assert _sub(t).status == "grace"
    services.reevaluate(t.subscription.pk, now=at(due + dt.timedelta(days=7), 5))
    assert _sub(t).status == "restricted"


def test_pago_verificado_reactiva_y_extiende_desde_el_vencimiento_anterior(make_tenant):
    t = make_tenant()
    due = _due(t, 20)
    services.evaluate_all()
    assert _sub(t).status == "restricted"
    services.register_payment(
        t.subscription.pk, actor="admin", amount=Decimal("100.00"), currency="BOB", method="transfer", reference="T-1",
        paid_on=due, period_end=services.local_now(t.id).date() + dt.timedelta(days=30),
    )
    sub = _sub(t)
    assert sub.status == "active" and sub.current_period_start == due
    assert PlatformAuditLog.objects.filter(tenant_id=t.id, action="payment.register").exists()


def test_pago_que_no_cubre_la_mora_no_reactiva(make_tenant):
    t = make_tenant()
    _due(t, 70)
    services.evaluate_all()
    services.register_payment(t.subscription.pk, actor="a", amount=10, currency="BOB", method="cash", paid_on=dt.date.today())
    assert _sub(t).status == "restricted"  # un solo mes no alcanza a cubrir 70 días de mora


def test_referencia_de_pago_duplicada(make_tenant):
    a, b = make_tenant("A"), make_tenant("B")
    kwargs = dict(actor="a", amount=10, currency="BOB", method="qr", reference="R-9", paid_on=dt.date.today())
    services.register_payment(a.subscription.pk, **kwargs)
    with pytest.raises(services.DuplicatePayment):
        services.register_payment(b.subscription.pk, **kwargs)
    assert SubscriptionPayment.objects.filter(subscription=b.subscription).count() == 0


def test_anular_pago_exige_motivo_recalcula_y_conserva_la_fila(make_tenant):
    t = make_tenant()
    due = _due(t, 20)
    payment = services.register_payment(
        t.subscription.pk, actor="a", amount=10, currency="BOB", method="cash", paid_on=due,
        period_end=services.local_now(t.id).date() + dt.timedelta(days=10),
    )
    with pytest.raises(services.InvalidTransition):
        services.void_payment(payment.pk, actor="a", reason="  ")
    services.void_payment(payment.pk, actor="a", reason="comprobante falso")
    sub = _sub(t)
    assert sub.current_period_end == due and sub.status == "restricted"
    assert SubscriptionPayment.objects.get(pk=payment.pk).void_reason == "comprobante falso"
    with pytest.raises(services.InvalidTransition):
        services.void_payment(payment.pk, actor="a", reason="otra vez")


def test_suspender_reactivar_y_cancelar(make_tenant):
    t = make_tenant()
    with pytest.raises(services.InvalidTransition):
        services.suspend(t.subscription.pk, actor="a", reason="")
    services.suspend(t.subscription.pk, actor="a", reason="fraude")
    assert services.evaluate_all() == 0 and _sub(t).status == "suspended"
    services.reactivate(t.subscription.pk, actor="a", reason="resuelto")
    assert _sub(t).status == "active"
    services.cancel(t.subscription.pk, actor="a", reason="a pedido del cliente")
    assert _sub(t).status == "cancelled"
    with pytest.raises(services.InvalidTransition):
        services.register_payment(t.subscription.pk, actor="a", amount=1, currency="BOB", method="cash", paid_on=dt.date.today())
    with tenant_context(t.id):
        assert Branch.objects.count() == 2  # AC-SUB-06: no se borró nada


def test_extension_de_gracia_vale_solo_para_su_vencimiento(make_tenant):
    t = make_tenant()
    due = _due(t, 8)
    extension = GraceExtension.objects.create(
        subscription=t.subscription, applies_to_period_end=due, requested_by="m", reason="banco"
    )
    services.approve_grace_extension(extension.pk, actor="a", extra_days=10)
    services.evaluate_all()
    assert _sub(t).status == "grace" and _sub(t).grace_until == due + dt.timedelta(days=17)
    with pytest.raises(services.InvalidTransition):
        services.approve_grace_extension(extension.pk, actor="a", extra_days=10)
    _due(t, 9)  # otro vencimiento: la extensión anterior ya no cuenta
    services.evaluate_all()
    assert _sub(t).status == "restricted"


def test_alta_con_prueba(make_tenant):
    t = make_tenant(subscribed=False)
    plan = Plan.objects.create(name=f"Prueba {uuid.uuid4().hex[:6]}", trial_days=14)
    sub = services.create_subscription(t.id, plan, actor="a", start=dt.date(2027, 1, 1))
    assert (sub.status, sub.trial_ends_on) == ("trialing", dt.date(2027, 1, 15))


def test_solo_una_suscripcion_vigente_por_restaurante(make_tenant):
    t = make_tenant()
    from django.db import IntegrityError

    with pytest.raises(IntegrityError):
        services.create_subscription(t.id, t.subscription.plan, actor="a")


# ------------------------------------------------------------------ cumplimiento en la API
def _set_status(tenant, status):
    Subscription.objects.filter(pk=tenant.subscription.pk).update(status=status)


@pytest.mark.parametrize(
    "status, role, read, admin_write",
    [
        ("active", "PRO", 200, 201), ("grace", "PRO", 200, 201), ("restricted", "PRO", 200, 201),
        # suspendido o cancelado: quien no es propietario ni administrador queda fuera
        ("suspended", "CON", 403, 403), ("cancelled", "CON", 403, 403),
        # el propietario conserva el acceso; con la cuenta cancelada solo consulta
        ("suspended", "PRO", 200, 201), ("cancelled", "PRO", 200, 403),
    ],
)
def test_api_segun_estado(make_tenant, api_client_for, status, role, read, admin_write):
    t = make_tenant(role=role)
    _set_status(t, status)
    client = api_client_for(t)
    assert client.get("/api/v1/branches/").status_code == read
    created = client.post("/api/v1/branches/", {"code": "N1", "name": "Nueva"}, format="json")
    assert created.status_code == admin_write
    with tenant_context(t.id):
        assert Branch.objects.filter(code="N1").exists() == (admin_write == 201)


def test_suspendido_con_privilegio_puede_leer(make_tenant, api_client_for, monkeypatch):
    t = make_tenant(role="CON")
    _set_status(t, "suspended")
    monkeypatch.setattr(hooks, "_privileged", [lambda membership_id: membership_id == t.membership.id])
    assert api_client_for(t).get("/api/v1/branches/").status_code == 200


def test_crear_se_rechaza_en_restringido_con_402_y_sin_efectos(make_tenant, api_client_for, monkeypatch):
    """Una escritura de clase ``create`` en ``restricted`` responde 402 y no deja datos."""
    from apps.core.api.views import BranchViewSet

    monkeypatch.setattr(BranchViewSet, "op_classes", {"create": "create"})
    t = make_tenant()
    _set_status(t, "restricted")
    r = api_client_for(t).post("/api/v1/branches/", {"code": "N1", "name": "x"}, format="json")
    assert r.status_code == 402 and r.json()["code"] == "subscription_restricted"
    with tenant_context(t.id):
        assert not Branch.objects.filter(code="N1").exists()


def test_escritura_sin_clase_declarada_falla_cerrado(make_tenant, api_client_for, monkeypatch):
    from apps.core.api.views import BranchViewSet

    monkeypatch.setattr(BranchViewSet, "op_classes", {})
    t = make_tenant()
    _set_status(t, "restricted")
    assert api_client_for(t).post("/api/v1/branches/", {"code": "N", "name": "x"}, format="json").status_code == 402


def test_sin_suscripcion_se_puede_leer_pero_no_crear_sucursales(make_tenant, api_client_for):
    t = make_tenant(subscribed=False)
    client = api_client_for(t)
    assert client.get("/api/v1/branches/").status_code == 200
    assert client.post("/api/v1/branches/", {"code": "N", "name": "x"}, format="json").status_code == 402


def test_modulo_no_habilitado_responde_403_y_conserva_datos(make_tenant, api_client_for, monkeypatch):
    from apps.core.api.views import BranchViewSet

    monkeypatch.setattr(BranchViewSet, "required_module", "inventory", raising=False)
    t = make_tenant()
    client = api_client_for(t)
    r = client.get("/api/v1/branches/")
    assert r.status_code == 403 and r.json()["code"] == "module_not_enabled"
    PlanModule.objects.create(plan=t.subscription.plan, module_id="menu")
    PlanModule.objects.create(plan=t.subscription.plan, module_id="inventory", included=False, addon_price=50)
    services.sync_plan_modules(t.id, t.subscription.plan)
    services.enable_module(t.id, "inventory", actor="a")
    assert client.get("/api/v1/branches/").status_code == 200
    services.disable_module(t.id, "inventory", actor="a")
    assert client.get("/api/v1/branches/").status_code == 403
    assert TenantModule.objects.filter(tenant_id=t.id, module_id="inventory", enabled=False).exists()


def test_cada_vista_con_escritura_declara_su_clase():
    """SEG-16: ninguna operación de escritura de tenant queda sin clasificar."""

    def walk(patterns):
        for p in patterns:
            if isinstance(p, URLResolver):
                yield from walk(p.url_patterns)
            elif isinstance(p, URLPattern):
                yield p.callback

    missing = []
    for callback in walk(get_resolver().url_patterns):
        cls = getattr(callback, "cls", None) or getattr(callback, "view_class", None)
        if cls is None or getattr(cls, "subscription_exempt", False):
            continue
        actions = getattr(callback, "actions", None)
        if actions:
            writes = [a for m, a in actions.items() if m not in SAFE_METHODS]
        else:
            writes = [m for m in ("post", "put", "patch", "delete") if hasattr(cls, m)]
        declared = getattr(cls, "op_classes", {})
        missing += [f"{cls.__name__}.{w}" for w in writes if declared.get(w) not in OP_CLASSES]
    assert not missing, f"Vistas de escritura sin op_class: {missing}"


# ------------------------------------------------------------------ módulos y límites
def test_modulos_dependencias(make_tenant):
    t = make_tenant()
    plan = t.subscription.plan
    with pytest.raises(services.ModuleError):
        services.enable_module(t.id, "kds", actor="a")  # el plan no lo ofrece
    PlanModule.objects.create(plan=plan, module_id="kds")
    with pytest.raises(services.ModuleError):
        services.check_plan_modules(plan)  # falta «orders»
    for code in ("floor", "menu", "orders"):
        PlanModule.objects.create(plan=plan, module_id=code)
    services.sync_plan_modules(t.id, plan)
    with pytest.raises(services.ModuleError):
        services.disable_module(t.id, "orders", actor="a")  # kds depende de orders
    assert TenantModule.objects.get(tenant_id=t.id, module_id="orders").enabled
    with pytest.raises(services.ModuleError):
        services.disable_module(t.id, "core", actor="a")


def test_limite_de_sucursales_con_sobrescritura(make_tenant, api_client_for):
    t = make_tenant()  # ya tiene 2 sucursales
    PlanLimit.objects.create(plan=t.subscription.plan, key="max_branches", value=2)
    client = api_client_for(t)
    r = client.post("/api/v1/branches/", {"code": "N1", "name": "x"}, format="json")
    assert r.status_code == 409 and r.json()["code"] == "limit_reached" and r.json()["limit"] == "2"
    TenantLimitOverride.objects.create(tenant_id=t.id, key="max_branches", value=3)
    assert client.post("/api/v1/branches/", {"code": "N1", "name": "x"}, format="json").status_code == 201
    assert client.post("/api/v1/branches/", {"code": "N2", "name": "x"}, format="json").status_code == 409


def test_limite_resiste_altas_simultaneas(make_tenant, api_client_for):
    t = make_tenant()
    PlanLimit.objects.create(plan=t.subscription.plan, key="max_branches", value=3)
    clients = [api_client_for(t) for _ in range(6)]
    codes: list[int] = []

    def work(i):
        try:
            codes.append(clients[i].post("/api/v1/branches/", {"code": f"C{i}", "name": "x"}, format="json").status_code)
        finally:
            connections.close_all()

    threads = [threading.Thread(target=work, args=(i,)) for i in range(6)]
    for th in threads:
        th.start()
    for th in threads:
        th.join(60)
    assert sorted(codes) == [201, 409, 409, 409, 409, 409]
    with tenant_context(t.id):
        assert Branch.objects.count() == 3


def test_cambio_de_plan_rechaza_excesos_y_sincroniza_modulos(make_tenant):
    t = make_tenant()
    small = Plan.objects.create(name=f"Chico {uuid.uuid4().hex[:6]}")
    PlanLimit.objects.create(plan=small, key="max_branches", value=1)
    with pytest.raises(services.PlanLimitExceeded) as info:
        services.change_plan(t.subscription.pk, small, actor="a")  # AC-SUB-07
    assert info.value.excesses == {"max_branches": (2, 1)} and _sub(t).plan_id == t.subscription.plan_id
    big = Plan.objects.create(name=f"Grande {uuid.uuid4().hex[:6]}")
    PlanModule.objects.create(plan=big, module_id="floor")
    services.change_plan(t.subscription.pk, big, actor="a")
    assert _sub(t).plan_id == big.pk
    assert TenantModule.objects.get(tenant_id=t.id, module_id="floor").enabled


# ------------------------------------------------------------------ aislamiento y privilegios
def test_la_aplicacion_solo_ve_su_propio_estado(make_tenant):
    a, b = make_tenant("A"), make_tenant("B")
    _set_status(b, "suspended")
    for table in ("subscriptions", "plans", "subscription_payments", "platform_audit_log", "tenant_modules", "billing_policies"):
        with sql_session("app", a.id) as cur:
            with pytest.raises(errors.InsufficientPrivilege):
                cur.execute(f"select * from {table}")
    with sql_session("app", a.id) as cur:
        cur.execute("select tenant_id, status from tenant_subscription_view")
        assert cur.fetchall() == [(a.id, "active")]
        cur.execute("select module_code from tenant_modules_view")
        assert cur.fetchall() == [("core",)]
    with sql_session("app") as cur:  # sin contexto no hay filas
        cur.execute("select count(*) from tenant_subscription_view")
        assert cur.fetchone()[0] == 0
        cur.execute("select count(*) from tenant_modules_view")
        assert cur.fetchone()[0] == 0
    with sql_session("owner") as cur:  # sobre las vistas, el rol de aplicación solo puede leer
        for view in ("tenant_subscription_view", "tenant_modules_view"):
            for priv in ("INSERT", "UPDATE", "DELETE"):
                cur.execute("select has_table_privilege('restoos_app', %s, %s)", [view, priv])
                assert cur.fetchone()[0] is False, (view, priv)


def test_pagos_y_auditoria_de_plataforma_son_inalterables(make_tenant):
    t = make_tenant()
    payment = services.register_payment(
        t.subscription.pk, actor="a", amount=10, currency="BOB", method="cash", paid_on=dt.date.today()
    )
    for stmt in ("update subscription_payments set amount = 1", "delete from subscription_payments",
                 "update platform_audit_log set actor = 'x'", "delete from platform_audit_log"):
        with sql_session("platform") as cur:
            with pytest.raises(errors.InsufficientPrivilege):
                cur.execute(stmt)
    # incluso anulando, no se puede cambiar el importe a la vez
    with sql_session("owner") as cur:
        with pytest.raises(errors.CheckViolation):
            cur.execute(
                "update subscription_payments set amount = 1, voided_at = now(), void_reason = 'x' where id = %s", [payment.pk]
            )
    with sql_session("owner") as cur:
        with pytest.raises(errors.RestrictViolation):
            cur.execute("delete from subscription_payments where id = %s", [payment.pk])


def test_datos_de_referencia():
    from apps.billing.models import Module

    assert Module.objects.count() == 14 and Module.objects.get(pk="core").is_core
    policy = BillingPolicy.objects.get(is_default=True)
    assert (policy.grace_days, policy.notice_days, policy.post_grace_mode) == (7, [15, 7, 3, 1], "restricted")
    catalog = {m.code: m.depends_on for m in Module.objects.all()}
    assert all(dep in catalog for deps in catalog.values() for dep in deps)
