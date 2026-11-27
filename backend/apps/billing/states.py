"""Reglas puras de la suscripción (RN-SUB-1..6, 11, 15, 17). Sin acceso a la base de datos."""
from __future__ import annotations

import datetime as dt
from dataclasses import dataclass

OPERATIONAL = ("trialing", "active", "grace")
OP_CLASSES = ("read", "export", "settle", "admin", "create")


@dataclass(frozen=True)
class Facts:
    status: str
    period_end: dt.date  # primer día no cubierto
    trial_ends_on: dt.date | None = None
    grace_days: int = 7
    extra_days: int = 0
    post_grace_mode: str = "restricted"
    cutoff: dt.time = dt.time(4, 0)


@dataclass(frozen=True)
class Evaluation:
    status: str
    grace_until: dt.date | None = None


def evaluate(facts: Facts, now_local: dt.datetime, has_open_operations: bool) -> Evaluation:
    """Estado que corresponde AHORA (hora local del tenant). Convergente: solo depende de hechos y reloj."""
    today = now_local.date()
    if facts.status in ("cancelled", "suspended"):  # solo los cambia una acción explícita
        return Evaluation(facts.status)
    if facts.status in ("trialing", "expired_trial"):
        ended = facts.trial_ends_on is not None and today >= facts.trial_ends_on
        return Evaluation("expired_trial" if ended else "trialing")
    if today < facts.period_end:
        return Evaluation("active")
    grace_until = facts.period_end + dt.timedelta(days=facts.grace_days + facts.extra_days)  # primer día sin gracia
    if today < grace_until:
        return Evaluation("grace", grace_until)
    if facts.status == "restricted":
        return Evaluation("restricted", grace_until)
    # Corte controlado (RN-SUB-5): sin operaciones abiertas, o a partir de la hora de corte tras el fin de gracia.
    cutoff_at = dt.datetime.combine(grace_until, facts.cutoff, tzinfo=now_local.tzinfo)
    if not has_open_operations or now_local >= cutoff_at:
        return Evaluation(facts.post_grace_mode, grace_until)
    return Evaluation("grace", grace_until)


@dataclass(frozen=True)
class Policy:
    allow_close_cash: bool = True
    allow_resolve_orders: bool = True
    allow_export: bool = True


def decide(status: str | None, op_class: str, policy: Policy, *, privileged: bool, has_pendings: bool) -> str | None:
    """``None`` = permitido; si no, el código de rechazo. Sin suscripción se trata como ``restricted``."""
    if op_class not in OP_CLASSES:
        raise ValueError(f"Clase de operación desconocida: {op_class}")
    if status in OPERATIONAL:
        return None
    export_blocked = op_class == "export" and not policy.allow_export
    settle_blocked = op_class == "settle" and not (policy.allow_close_cash or policy.allow_resolve_orders)
    if status in (None, "restricted", "expired_trial"):
        return "subscription_restricted" if op_class == "create" or export_blocked or settle_blocked else None
    if status == "suspended":
        if privileged:
            return "subscription_restricted" if op_class == "create" or export_blocked or settle_blocked else None
        if has_pendings and op_class in ("read", "settle") and not settle_blocked:
            return None
        return "account_suspended"
    if status == "cancelled":
        if privileged and op_class in ("read", "export") and not export_blocked:
            return None
        return "subscription_cancelled"
    return "subscription_restricted"  # estado desconocido: falla cerrado
