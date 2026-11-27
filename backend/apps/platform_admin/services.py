"""Alta y autenticación del personal de plataforma. Alias ``platform``."""
from __future__ import annotations

import functools
import uuid
from datetime import timedelta

from django.conf import settings
from django.contrib.auth.hashers import check_password, make_password
from django.core.mail import send_mail
from django.db import transaction
from django.utils import timezone

from apps.billing.models import PlatformAuditLog
from apps.identity import services as identity_services
from apps.identity import totp

from .models import PlatformUser

DB = "platform"
MIN_PASSWORD_LENGTH = 12
MAX_ATTEMPTS = 5
LOCK = timedelta(minutes=15)


@functools.cache
def _dummy_hash() -> str:
    return make_password("contrasena-ficticia-de-plataforma")


def audit(actor: str, action: str, entity_id="", *, tenant_id=None, entity_type="PlatformUser", details=None) -> None:
    PlatformAuditLog.objects.create(
        actor=actor, action=action, entity_type=entity_type, entity_id=str(entity_id), tenant_id=tenant_id,
        details=details or {},
    )


def create_user(email: str, password: str, role: str, *, actor: str) -> tuple[PlatformUser, str]:
    """Devuelve el usuario y la URI ``otpauth`` (el secreto se muestra una sola vez, al crearlo)."""
    if len(password) < MIN_PASSWORD_LENGTH:
        raise ValueError(f"La contraseña debe tener al menos {MIN_PASSWORD_LENGTH} caracteres.")
    if role not in PlatformUser.Role.values:
        raise ValueError(f"Rol desconocido: {role}")
    email = email.strip().lower()
    secret = totp.new_secret()
    with transaction.atomic(using=DB):
        user = PlatformUser.objects.create(
            email=email, password_hash=make_password(password), role=role, totp_secret_enc=totp.encrypt(secret)
        )
        audit(actor, "platform_user.create", user.pk, details={"role": role})
    return user, totp.provisioning_uri(secret, email)


def authenticate(email: str, password: str, code: str) -> PlatformUser | None:
    """Correo, contraseña y TOTP juntos. Cualquier fallo devuelve ``None`` sin distinguir la causa."""
    email = email.strip().lower()
    with transaction.atomic(using=DB):
        user = PlatformUser.objects.select_for_update().filter(email=email).first()
        password_ok = check_password(password, user.password_hash if user else _dummy_hash())
        if user is None or not user.is_active or (user.locked_until and user.locked_until > timezone.now()):
            return None
        step = None
        if password_ok:
            step = totp.matching_step(
                totp.decrypt(user.totp_secret_enc), code, timezone.now().timestamp(), user.totp_last_step
            )
        if step is None:
            user.failed_login_count += 1
            if user.failed_login_count >= MAX_ATTEMPTS:
                user.locked_until = timezone.now() + LOCK
                user.failed_login_count = 0
            user.save(using=DB)
            audit(f"platform:{email}", "platform.login_failed", user.pk, details={"locked": user.locked_until is not None})
            return None
        user.totp_last_step = step
        user.failed_login_count, user.locked_until, user.last_login_at = 0, None, timezone.now()
        user.save(using=DB)
        audit(f"platform:{email}", "platform.login", user.pk)
        return user


def active_user(user_id: uuid.UUID, session_version: int) -> PlatformUser | None:
    return PlatformUser.objects.filter(pk=user_id, is_active=True, session_version=session_version).first()


def deactivate(user_id: uuid.UUID, *, actor: str) -> None:
    with transaction.atomic(using=DB):
        user = PlatformUser.objects.select_for_update().get(pk=user_id)
        user.is_active = False
        user.session_version += 1
        user.save(using=DB)
        audit(actor, "platform_user.deactivate", user.pk)


def reset_identity_second_factor(email: str, *, actor: str, reason: str) -> bool:
    """Restablece el segundo factor de una cuenta de restaurante, con auditoría y aviso a la persona."""
    with transaction.atomic(using=DB):
        found = identity_services.reset_second_factor(email)
        if found is None:
            return False
        PlatformAuditLog.objects.create(
            actor=actor, action="identity.reset_second_factor", entity_type="Identity", entity_id="",
            reason=reason.strip()[:300], details={"email": found},
        )
        transaction.on_commit(
            lambda: send_mail(
                "Se restableció tu verificación en dos pasos",
                "El equipo de RestoOS desactivó la verificación en dos pasos de tu cuenta y cerró tus sesiones.\n"
                "Si no lo pediste, cambia tu contraseña y contacta con soporte.\n",
                settings.DEFAULT_FROM_EMAIL,
                [found],
                fail_silently=True,
            ),
            using=DB,
        )
    return True


def reset_second_factor(email: str, *, actor: str, reason: str) -> str:
    """Segundo factor nuevo para una cuenta de plataforma. Devuelve la URI ``otpauth``."""
    with transaction.atomic(using=DB):
        user = PlatformUser.objects.select_for_update().get(email=email.strip().lower())
        secret = totp.new_secret()
        user.totp_secret_enc, user.totp_last_step = totp.encrypt(secret), 0
        user.failed_login_count, user.locked_until = 0, None
        user.session_version += 1
        user.save(using=DB)
        PlatformAuditLog.objects.create(
            actor=actor, action="platform_user.reset_second_factor", entity_type="PlatformUser", entity_id=str(user.pk),
            reason=reason.strip()[:300],
        )
    return totp.provisioning_uri(secret, user.email)
