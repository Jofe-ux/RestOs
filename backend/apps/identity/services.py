"""Autenticación de identidades globales mediante las funciones ``auth.*`` (MODELO_MULTI_TENANT §5.0).

Respuesta uniforme: cuenta inexistente, bloqueada, deshabilitada o contraseña errónea producen el MISMO
resultado, y siempre se verifica un hash (el real o uno ficticio) para igualar tiempos.
"""
from __future__ import annotations

import functools
import uuid
from dataclasses import dataclass

from django.contrib.auth.hashers import check_password, make_password
from django.db import connections
from django.utils import timezone

from . import security

MAX_ATTEMPTS = 5
LOCK_MINUTES = 15
MIN_PASSWORD_LENGTH = 12


@functools.cache
def _dummy_hash() -> str:
    return make_password("contrasena-ficticia-constante")


@dataclass(frozen=True)
class LoginResult:
    ok: bool
    identity_id: uuid.UUID | None = None
    code: str = "invalid_credentials"  # invalid_credentials | mfa_required | mfa_invalid | ok
    session_version: int = 0
    mfa: bool = False


def normalize_email(email: str) -> str:
    return email.strip().lower()


def create_identity(email: str, password: str, *, email_verified: bool = True):
    """Alta de una identidad (superadministrador, aprovisionamiento, pruebas). Alias ``platform``."""
    from .models import Identity

    if len(password) < MIN_PASSWORD_LENGTH:
        raise ValueError(f"La contraseña debe tener al menos {MIN_PASSWORD_LENGTH} caracteres.")
    now = timezone.now()
    return Identity.objects.create(
        email=normalize_email(email),
        password_hash=make_password(password),
        password_changed_at=now,
        email_verified_at=now if email_verified else None,
    )


def _rows(sql: str, params: list) -> list[tuple]:
    with connections["default"].cursor() as cur:
        cur.execute(sql, params)
        return cur.fetchall()


def authenticate(email: str, password: str, code: str = "") -> LoginResult:
    rows = _rows(
        "select identity_id, password_hash, status, mfa_enabled, locked_until from auth.get_credentials(%s)",
        [normalize_email(email)],
    )
    row = rows[0] if rows else None
    password_ok = check_password(password, row[1] if row else _dummy_hash())
    if row is None:
        return LoginResult(False)
    identity_id, _hash, status, mfa_enabled, locked_until = row
    if status != "active" or (locked_until is not None and locked_until > timezone.now()):
        return LoginResult(False)  # no se cuenta el intento: un bloqueo no se prolonga con tráfico del atacante

    def record(success: bool) -> None:
        _rows("select auth.record_login_result(%s, %s, %s, %s)", [identity_id, success, MAX_ATTEMPTS, LOCK_MINUTES])

    if not password_ok:
        record(False)
        return LoginResult(False)
    details = security.get(identity_id)
    if mfa_enabled:
        # El segundo factor se pide DESPUÉS de verificar la contraseña. El contador de fallos solo se reinicia
        # cuando ambos factores son correctos: si no, la contraseña daría intentos ilimitados de código.
        if not code.strip():
            return LoginResult(False, code="mfa_required")
        if not security.verify_second_factor(identity_id, details, code):
            record(False)
            return LoginResult(False, code="mfa_invalid")
    record(True)
    return LoginResult(True, identity_id=identity_id, code="ok", session_version=details.session_version, mfa=mfa_enabled)


def list_memberships(identity_id: uuid.UUID) -> list[dict]:
    rows = _rows("select membership_id, tenant_id, tenant_display_name from auth.list_memberships(%s)", [identity_id])
    return [{"membership_id": str(m), "tenant_id": str(t), "name": n} for m, t, n in rows]


def resolve_membership(identity_id: uuid.UUID, membership_id: uuid.UUID) -> uuid.UUID | None:
    rows = _rows("select tenant_id from auth.resolve_membership(%s, %s)", [identity_id, membership_id])
    return rows[0][0] if rows else None


def current_tenant_name() -> str:
    """Nombre del restaurante del contexto (vista ``tenant_self_view``)."""
    rows = _rows("select trade_name from tenant_self_view", [])
    return rows[0][0] if rows else ""


def reset_second_factor(email: str) -> str | None:
    """Restablecimiento por la PLATAFORMA (docs/RECUPERACION_SEGUNDO_FACTOR.md). Alias ``platform``.

    Quita el segundo factor y cierra todas las sesiones. Devuelve el correo, o ``None`` si no existe.
    """
    from django.db.models import F

    from .models import Identity

    identity = Identity.objects.filter(email=normalize_email(email)).first()
    if identity is None:
        return None
    Identity.objects.filter(pk=identity.pk).update(
        mfa_enabled=False, mfa_secret_enc="", mfa_last_step=0, mfa_recovery_hashes=None,
        session_version=F("session_version") + 1, updated_at=timezone.now(),
    )
    return identity.email
