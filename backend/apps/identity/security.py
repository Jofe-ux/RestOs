"""Segundo factor de las cuentas de restaurante (TOTP y códigos de respaldo) y vigencia de las sesiones."""
from __future__ import annotations

import base64
import hashlib
import secrets
import uuid
from dataclasses import dataclass
from datetime import datetime

from django.contrib.auth.hashers import check_password
from django.db import connections
from django.utils import timezone

from . import totp

RECOVERY_CODES = 10


@dataclass(frozen=True)
class Security:
    email: str
    password_hash: str
    status: str
    mfa_enabled: bool
    mfa_secret_enc: str
    mfa_last_step: int
    session_version: int
    recovery_left: int
    locked_until: datetime | None


def _one(sql: str, params: list):
    with connections["default"].cursor() as cursor:
        cursor.execute(sql, params)
        return cursor.fetchone()


def get(identity_id: uuid.UUID) -> Security | None:
    row = _one(
        "select email, password_hash, status, mfa_enabled, mfa_secret_enc, mfa_last_step, session_version, "
        "recovery_left, locked_until from auth.get_security(%s)",
        [identity_id],
    )
    return Security(*row) if row else None


def normalize_recovery(code: str) -> str:
    return "".join(code.split()).replace("-", "").upper()


def _recovery_hash(code: str) -> str:
    return hashlib.sha256(normalize_recovery(code).encode()).hexdigest()


def verify_second_factor(identity_id: uuid.UUID, security: Security, code: str) -> bool:
    """Acepta un TOTP no usado o un código de respaldo (que se consume)."""
    compact = "".join(code.split())
    if len(compact) == totp.DIGITS and compact.isdigit():
        step = totp.matching_step(
            totp.decrypt(security.mfa_secret_enc), compact, timezone.now().timestamp(), security.mfa_last_step
        )
        return step is not None and _one("select auth.consume_totp_step(%s, %s)", [identity_id, step])[0]
    return _one("select auth.consume_recovery_code(%s, %s)", [identity_id, _recovery_hash(compact)])[0]


def start_enrollment(identity_id: uuid.UUID) -> tuple[str, str] | None:
    """``(secreto, uri otpauth)``; ``None`` si ya está activo."""
    security = get(identity_id)
    if security is None or security.mfa_enabled:
        return None
    secret = totp.new_secret()
    if not _one("select auth.start_mfa(%s, %s)", [identity_id, totp.encrypt(secret)])[0]:
        return None
    return secret, totp.provisioning_uri(secret, security.email)


def confirm_enrollment(identity_id: uuid.UUID, code: str) -> list[str] | None:
    """Activa el segundo factor y devuelve los códigos de respaldo (se muestran una sola vez)."""
    security = get(identity_id)
    if security is None or security.mfa_enabled or not security.mfa_secret_enc:
        return None
    step = totp.matching_step(totp.decrypt(security.mfa_secret_enc), code, timezone.now().timestamp(), 0)
    if step is None:
        return None
    codes = _new_codes()
    if not _one("select auth.enable_mfa(%s, %s, %s)", [identity_id, step, [_recovery_hash(c) for c in codes]])[0]:
        return None
    return _printable(codes)


def _new_codes() -> list[str]:
    return [base64.b32encode(secrets.token_bytes(7)).decode()[:10] for _ in range(RECOVERY_CODES)]


def _printable(codes: list[str]) -> list[str]:
    return [f"{c[:5]}-{c[5:]}" for c in codes]


def regenerate_codes(identity_id: uuid.UUID, code: str) -> list[str] | None:
    """Sustituye los códigos de respaldo. Exige un código vigente de la APLICACIÓN (no uno de respaldo)."""
    security = get(identity_id)
    if security is None or not security.mfa_enabled:
        return None
    if security.locked_until and security.locked_until > timezone.now():
        return None
    step = totp.matching_step(
        totp.decrypt(security.mfa_secret_enc), "".join(code.split()), timezone.now().timestamp(), security.mfa_last_step
    )
    ok = step is not None and _one("select auth.consume_totp_step(%s, %s)", [identity_id, step])[0]
    from .services import LOCK_MINUTES, MAX_ATTEMPTS

    _one("select auth.record_login_result(%s, %s, %s, %s)", [identity_id, ok, MAX_ATTEMPTS, LOCK_MINUTES])
    if not ok:
        return None
    codes = _new_codes()
    _one("select auth.set_recovery_codes(%s, %s)", [identity_id, [_recovery_hash(c) for c in codes]])
    return _printable(codes)


def disable(identity_id: uuid.UUID, password: str, code: str) -> bool:
    security = get(identity_id)
    if security is None or not security.mfa_enabled:
        return False
    if security.locked_until and security.locked_until > timezone.now():
        return False
    ok = check_password(password, security.password_hash) and verify_second_factor(identity_id, security, code)
    from .services import LOCK_MINUTES, MAX_ATTEMPTS

    _one("select auth.record_login_result(%s, %s, %s, %s)", [identity_id, ok, MAX_ATTEMPTS, LOCK_MINUTES])
    if ok:
        _one("select auth.disable_mfa(%s)", [identity_id])
    return ok


def check_identity_session(request) -> bool:
    """Una sesión con identidad vale mientras la cuenta siga activa y no se haya cambiado la contraseña."""
    raw = request.session.get("identity_id")
    if not raw:
        return True
    try:
        security = get(uuid.UUID(str(raw)))
    except ValueError:
        return False
    return bool(
        security and security.status == "active" and request.session.get("session_version") == security.session_version
    )
