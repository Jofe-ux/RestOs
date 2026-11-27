"""Correos de cuenta: recuperación de contraseña e invitaciones de personal (alias ``default``)."""
from __future__ import annotations

import logging
import secrets
import threading
import uuid

from django.conf import settings
from django.core.mail import send_mail
from django.db import connections, transaction

from .services import token_hash

logger = logging.getLogger(__name__)


def _send(subject: str, body: str, to: str) -> None:
    def deliver() -> None:
        try:
            send_mail(subject, body, settings.DEFAULT_FROM_EMAIL, [to])
        except Exception:  # noqa: BLE001  la persona puede pedir otro enlace
            logger.exception("No se pudo enviar un correo de cuenta")

    if settings.ACCOUNT_EMAIL_IN_BACKGROUND:
        # La respuesta no espera al correo: su duración no revela si la cuenta existe.
        threading.Thread(target=deliver, daemon=True).start()
    else:
        deliver()


def _scalar(sql: str, params: list):
    with connections["default"].cursor() as cursor:
        cursor.execute(sql, params)
        return cursor.fetchone()[0]


def request_recovery(email: str) -> None:
    raw = secrets.token_urlsafe(32)
    with transaction.atomic(using="default"):
        send = _scalar("select auth.create_recovery(%s, %s)", [email.strip().lower(), token_hash(raw)])
    if send:
        link = f"{settings.FRONTEND_URL}/restablecer#token={raw}"
        _send(
            "Restablece tu contraseña de RestoOS",
            f"Para definir una contraseña nueva abre este enlace (vence en 30 minutos):\n\n{link}\n\n"
            "Si no lo pediste, ignora este mensaje.\n",
            email.strip().lower(),
        )


def reset_password(raw_token: str, password_hash: str) -> bool:
    with transaction.atomic(using="default"):
        return _scalar("select auth.reset_password(%s, %s)", [token_hash(raw_token), password_hash])


def send_staff_invitation(membership_id: uuid.UUID) -> bool:
    """Dentro del contexto del tenant. El correo sale solo si la transacción se confirma."""
    raw = secrets.token_urlsafe(32)
    email = _scalar("select auth.create_invitation(%s, %s)", [membership_id, token_hash(raw)])
    if email is None:
        return False
    link = f"{settings.FRONTEND_URL}/invitacion#token={raw}"
    transaction.on_commit(
        lambda: _send(
            "Te invitaron a RestoOS",
            f"Activa tu acceso con este enlace (vence en 7 días):\n\n{link}\n",
            email,
        )
    )
    return True
