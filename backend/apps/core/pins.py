"""Terminales vinculadas y verificación de PIN (SEGURIDAD §2.3, política única P-26).

Tres contadores:

* **A** persona en una terminal: 3 fallos seguidos bloquean 5 min (se duplica al repetirse, hasta 30).
* **B** persona en todas las terminales: 10 fallos en una hora bloquean hasta que un administrador restablezca el PIN.
* **C** terminal: 20 fallos en 10 minutos (de quien sea) bloquean la terminal 5 minutos.

La verificación se serializa por terminal y por persona (``FOR UPDATE``) y su transacción SIEMPRE se confirma:
un intento fallido queda registrado aunque la respuesta sea un error.
"""
from __future__ import annotations

import hashlib
import secrets
import uuid
from dataclasses import dataclass
from datetime import timedelta

from django.contrib.auth.hashers import check_password, make_password
from django.core import signing
from django.utils import timezone

from apps.audit.services import record
from apps.tenancy.context import get_current_tenant_id, tenant_context

from .models import Device, Membership, MembershipBranchRole, MembershipPin, PinAttempt, PinTerminalState, TenantSetting
from .notifications import STAFF_PERMISSION, notify

SALT = "restoos.device"
COOKIE = "restoos_device"
SESSION_SECONDS = 30 * 60
A_FAILS, A_BASE_MINUTES, A_MAX_MINUTES = 3, 5, 30
B_FAILS, B_WINDOW = 10, timedelta(hours=1)
C_FAILS, C_WINDOW, C_LOCK = 20, timedelta(minutes=10), timedelta(minutes=5)
MAX_PIN = 6


class PinError(ValueError):
    pass


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def create_device(branch, name: str, kind: str) -> tuple[Device, str]:
    """Dentro del contexto del tenant. Devuelve la terminal y su token firmado (no se vuelve a mostrar)."""
    device = Device(branch=branch, name=name, kind=kind, token_hash="")
    token = signing.dumps(
        {"t": str(get_current_tenant_id()), "d": str(device.pk), "n": secrets.token_urlsafe(12)}, salt=SALT
    )
    device.token_hash = _hash(token)
    device.save()
    return device, token


def read_token(token: str | None) -> tuple[uuid.UUID, uuid.UUID] | None:
    """``(tenant_id, device_id)`` si la firma es válida. No basta: hay que comprobar la terminal en la base."""
    if not token:
        return None
    try:
        data = signing.loads(token, salt=SALT)
        return uuid.UUID(data["t"]), uuid.UUID(data["d"])
    except (signing.BadSignature, KeyError, ValueError, TypeError):
        return None


def active_device(device_id: uuid.UUID, token: str, *, lock: bool = False) -> Device | None:
    queryset = Device.objects.select_for_update() if lock else Device.objects
    device = queryset.filter(pk=device_id, revoked_at__isnull=True).first()
    if device is None or not secrets.compare_digest(device.token_hash, _hash(token)):
        return None
    return device


def validate_pin(pin: str) -> None:
    setting = TenantSetting.objects.filter(key="pin_length").first()
    minimum = max(4, int(setting.value) if setting else 4)
    if not (pin.isascii() and pin.isdigit() and minimum <= len(pin) <= MAX_PIN):
        raise PinError(f"El PIN debe tener entre {minimum} y {MAX_PIN} dígitos.")
    if len(set(pin)) == 1:
        raise PinError("El PIN no puede repetir un solo dígito.")


def set_pin(membership: Membership, pin: str) -> None:
    """Define o restablece el PIN: levanta los bloqueos de la persona."""
    validate_pin(pin)
    MembershipPin.objects.update_or_create(
        membership=membership, defaults={"pin_hash": make_password(pin), "set_at": timezone.now(), "blocked_at": None}
    )
    PinTerminalState.objects.filter(membership=membership).update(consecutive_fails=0, lock_count=0, locked_until=None)
    record("pin.set", "MembershipPin", membership.pk)


def terminal_members(device: Device) -> list[Membership]:
    """Personas activas con PIN y algún rol en la sucursal de la terminal."""
    ids = MembershipBranchRole.objects.filter(branch_id=device.branch_id).values_list("membership_id", flat=True)
    with_pin = MembershipPin.objects.filter(membership_id__in=ids).values_list("membership_id", flat=True)
    return list(Membership.objects.filter(pk__in=with_pin, status="active").order_by("display_name", "pk"))


@dataclass(frozen=True)
class PinResult:
    ok: bool
    code: str = "ok"  # ok | invalid_pin | pin_locked | pin_blocked | terminal_locked | terminal_unknown
    retry_after: int | None = None
    tenant_id: uuid.UUID | None = None
    membership_id: uuid.UUID | None = None
    device_id: uuid.UUID | None = None


def _seconds(until, now) -> int:
    return max(1, int((until - now).total_seconds()))


def pin_login(token: str | None, membership_id: uuid.UUID, pin: str) -> PinResult:
    parsed = read_token(token)
    if parsed is None:
        return PinResult(False, "terminal_unknown")
    tenant_id, device_id = parsed
    with tenant_context(tenant_id):  # al salir sin excepción se confirma, también tras un fallo
        return _verify(tenant_id, device_id, token, membership_id, pin)


def _verify(tenant_id, device_id, token, membership_id, pin) -> PinResult:
    device = active_device(device_id, token, lock=True)
    if device is None:
        return PinResult(False, "terminal_unknown")
    now = timezone.now()
    if device.locked_until and device.locked_until > now:
        return PinResult(False, "terminal_locked", _seconds(device.locked_until, now))

    member = next((m for m in terminal_members(device) if m.pk == membership_id), None)
    credential = MembershipPin.objects.select_for_update().filter(membership=member).first() if member else None
    state = None
    if credential is not None:
        if credential.blocked_at:
            return PinResult(False, "pin_blocked")
        state, _ = PinTerminalState.objects.get_or_create(membership=member, device=device)
        if state.locked_until and state.locked_until > now:
            return PinResult(False, "pin_locked", _seconds(state.locked_until, now))

    # Siempre se calcula un hash, exista o no la persona.
    correct = check_password(pin, credential.pin_hash) if credential else bool(make_password(pin)) and False
    PinAttempt.objects.create(device=device, membership_id=member.pk if member else None, success=correct, at=now)
    if correct:
        state.consecutive_fails, state.lock_count, state.locked_until = 0, 0, None
        state.save()
        device.last_seen_at = now
        device.save(update_fields=["last_seen_at", "updated_at"])
        record("pin.login", "Device", device.pk, branch_id=device.branch_id, actor_name=member.display_name)
        return PinResult(True, tenant_id=tenant_id, membership_id=member.pk, device_id=device.pk)

    result = PinResult(False, "invalid_pin")
    if credential is not None:
        state.consecutive_fails += 1
        if state.consecutive_fails >= A_FAILS:
            minutes = min(A_BASE_MINUTES * 2**state.lock_count, A_MAX_MINUTES)
            state.locked_until = now + timedelta(minutes=minutes)
            state.lock_count += 1
            state.consecutive_fails = 0
            record("pin.locked", "Membership", member.pk, branch_id=device.branch_id, reason=f"{minutes} minutos")
            result = PinResult(False, "pin_locked", minutes * 60)
        state.save()
        since = max(now - B_WINDOW, credential.set_at)
        if PinAttempt.objects.filter(membership_id=member.pk, success=False, at__gt=since).count() >= B_FAILS:
            credential.blocked_at = now
            credential.save(update_fields=["blocked_at", "updated_at"])
            record("pin.blocked", "Membership", member.pk, branch_id=device.branch_id)
            notify(
                f"pin.blocked:{credential.pk}:{now.isoformat()}", "pin.blocked", "PIN bloqueado",
                f"El PIN de {member.display_name} quedó bloqueado por intentos fallidos.", severity="warning",
                permission=STAFF_PERMISSION, branch_id=device.branch_id,
            )
            result = PinResult(False, "pin_blocked")
    since = now - C_WINDOW
    if device.locked_until:
        since = max(since, device.locked_until)  # los fallos anteriores al último bloqueo ya se castigaron
    if PinAttempt.objects.filter(device=device, success=False, at__gt=since).count() >= C_FAILS:
        device.locked_until = now + C_LOCK
        device.save(update_fields=["locked_until", "updated_at"])
        record("terminal.locked", "Device", device.pk, branch_id=device.branch_id)
        notify(
            f"terminal.locked:{device.pk}:{now.isoformat()}", "terminal.locked", "Terminal bloqueada",
            f"«{device.name}» se bloqueó por intentos fallidos.", severity="warning",
            permission=STAFF_PERMISSION, branch_id=device.branch_id,
        )
        result = PinResult(False, "terminal_locked", int(C_LOCK.total_seconds()))
    return result


def check_terminal_session(request) -> bool:
    """Una sesión abierta con PIN exige que su terminal siga vinculada, sea este navegador y el PIN no esté bloqueado."""
    device_id = request.session.get("device_id")
    if not device_id:
        return True
    token = request.COOKIES.get(COOKIE)
    parsed = read_token(token)
    if parsed is None or str(parsed[1]) != device_id or active_device(parsed[1], token) is None:
        return False
    return not MembershipPin.objects.filter(
        membership_id=request.session.get("membership_id"), blocked_at__isnull=False
    ).exists()
