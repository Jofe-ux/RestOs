"""Infraestructura de pruebas de la fase 0.

* La base ``restoos_test`` se migra con el rol propietario (como en un despliegue real).
* Las pruebas usan los roles reales de aplicación: nunca un superusuario ni ``BYPASSRLS``.
* Los datos de las pruebas se confirman (commit): se limpian al inicio de la sesión.
"""
import os
import subprocess
import sys
import uuid
from contextlib import contextmanager
from pathlib import Path

import psycopg
import pytest
from django.contrib.sessions.backends.cache import SessionStore
from rest_framework.test import APIClient

BACKEND_DIR = Path(__file__).resolve().parent.parent


def _dsn(role: str) -> dict:
    users = {
        "owner": ("DB_OWNER_USER", "RESTOOS_OWNER_PASSWORD"),
        "app": ("DB_APP_USER", "RESTOOS_APP_PASSWORD"),
        "platform": ("DB_PLATFORM_USER", "RESTOOS_PLATFORM_PASSWORD"),
    }[role]
    return dict(
        host=os.environ["DB_HOST"],
        port=os.environ.get("DB_PORT", "5432"),
        dbname=os.environ["DB_TEST_NAME"],
        user=os.environ[users[0]],
        password=os.environ[users[1]],
    )


def connect(role: str, autocommit: bool = False) -> psycopg.Connection:
    return psycopg.connect(**_dsn(role), autocommit=autocommit)


@pytest.fixture(scope="session", autouse=True)
def _prepare_database(django_db_blocker):
    """Migra la base de pruebas como propietario y la deja sin datos; luego permite el acceso del ORM."""
    env = {**os.environ, "DJANGO_SETTINGS_MODULE": "config.settings.migrate", "DB_NAME": os.environ["DB_TEST_NAME"]}
    subprocess.run([sys.executable, "manage.py", "migrate", "--noinput"], cwd=BACKEND_DIR, env=env, check=True)
    with connect("owner", autocommit=True) as conn:
        conn.execute("TRUNCATE tenants, identities, identity_memberships, plans, platform_audit_log, platform_users CASCADE")
    with django_db_blocker.unblock():
        yield


@pytest.fixture
def owner_conn():
    with connect("owner", autocommit=True) as conn:
        yield conn


@contextmanager
def sql_session(role: str, tenant_id=None):
    """Transacción SQL directa con el rol indicado, opcionalmente con contexto de tenant. Siempre revierte."""
    conn = connect(role)
    try:
        with conn.cursor() as cur:
            if tenant_id is not None:
                cur.execute("select set_config('app.tenant_id', %s, true)", [str(tenant_id)])
            yield cur
    finally:
        conn.rollback()
        conn.close()


def grant_role(membership, role_code, branches):
    """Crea (si falta) el rol base con sus permisos y lo asigna en las sucursales dadas. Dentro del contexto."""
    from apps.core.catalog import ROLES, defaults_for
    from apps.core.models import MembershipBranchRole, Role, RolePermission

    role, created = Role.objects.get_or_create(base_code=role_code, defaults={"name": ROLES[role_code], "is_system": True})
    if created:
        for code in sorted(defaults_for(role_code)):
            RolePermission.objects.create(role=role, permission_id=code)
    for branch in branches:
        MembershipBranchRole.objects.get_or_create(membership=membership, branch=branch, role=role)
    return role


@pytest.fixture
def make_tenant():
    from apps.core.models import Branch, Membership
    from apps.tenancy.context import tenant_context
    from apps.tenancy.models import Tenant

    def factory(name="Restaurante", status="active", branches=2, membership_status="active", subscribed=True, role="PRO"):
        tenant = Tenant.objects.create(slug=f"{name.lower().replace(' ', '-')}-{uuid.uuid4().hex[:8]}", trade_name=name, status=status)
        with tenant_context(tenant.id):
            membership = Membership.objects.create(display_name=f"Admin {name}", status=membership_status)
            made = [Branch.objects.create(code=f"S{i + 1}", name=f"{name} sucursal {i + 1}") for i in range(branches)]
        if subscribed:  # sin suscripción el restaurante no puede crear nada (falla cerrado)
            from apps.billing.models import Plan
            from apps.billing.services import create_subscription

            plan = Plan.objects.create(name=f"Pruebas {uuid.uuid4().hex[:10]}")
            tenant.subscription = create_subscription(tenant.id, plan, actor="pruebas")
        if role:
            with tenant_context(tenant.id):
                grant_role(membership, role, made)
        tenant.membership = membership
        tenant.branches = made
        return tenant

    return factory


@pytest.fixture
def api_client_for():
    def factory(tenant, membership=None):
        client = APIClient()
        session = SessionStore()
        session["tenant_id"] = str(tenant.id)
        session["membership_id"] = str((membership or tenant.membership).id)
        session["mfa"] = True  # segundo factor ya verificado
        session.save()
        client.cookies["restoos_sid"] = session.session_key
        return client

    return factory


@pytest.fixture
def make_tenant_async(make_tenant):
    from asgiref.sync import sync_to_async

    async def factory(*args, **kwargs):
        return await sync_to_async(make_tenant)(*args, **kwargs)

    return factory
