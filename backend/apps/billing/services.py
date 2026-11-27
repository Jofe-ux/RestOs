"""Operaciones de PLATAFORMA sobre planes y suscripciones (superadministrador y tareas). Alias ``platform``.

Cada cambio queda en ``platform_audit_log`` dentro de la misma transacción: si la auditoría falla, la
operación se revierte.
"""
from __future__ import annotations

import calendar
import datetime as dt
import uuid
import zoneinfo

from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.tenancy.services import get_tenant_timezone

from . import hooks
from .models import (
    BillingCycle,
    BillingPolicy,
    GraceExtension,
    Module,
    PaymentReport,
    PlanModule,
    PlatformAuditLog,
    Subscription,
    SubscriptionPayment,
    TenantModule,
)
from .states import Evaluation, Facts, evaluate

DB = "platform"


class BillingError(Exception):
    code = "billing_error"


class InvalidTransition(BillingError):
    code = "invalid_transition"


class DuplicatePayment(BillingError):
    code = "duplicate_payment"


class ModuleError(BillingError):
    code = "module_error"


class PlanLimitExceeded(BillingError):
    code = "limit_reached"

    def __init__(self, excesses: dict[str, tuple[int, int]]):
        self.excesses = excesses  # clave -> (uso actual, límite del plan)
        detail = ", ".join(f"{k}: {used} en uso, límite {limit}" for k, (used, limit) in sorted(excesses.items()))
        super().__init__(f"El uso actual excede el plan ({detail}).")


def _audit(actor: str, action: str, entity, tenant_id=None, reason: str = "", **details) -> None:
    PlatformAuditLog.objects.create(
        actor=actor,
        action=action,
        entity_type=type(entity).__name__,
        entity_id=str(entity.pk),
        tenant_id=tenant_id,
        reason=reason,
        details={k: (v if v is None or isinstance(v, (int, bool, list, dict)) else str(v)) for k, v in details.items()},
    )


def add_cycle(start: dt.date, cycle: str) -> dt.date:
    months = 12 if cycle == BillingCycle.ANNUAL else 1
    index = start.month - 1 + months
    year, month = start.year + index // 12, index % 12 + 1
    return dt.date(year, month, min(start.day, calendar.monthrange(year, month)[1]))


def local_now(tenant_id: uuid.UUID, now: dt.datetime | None = None) -> dt.datetime:
    return (now or timezone.now()).astimezone(zoneinfo.ZoneInfo(get_tenant_timezone(tenant_id)))


def _locked(subscription_id: uuid.UUID) -> Subscription:
    return Subscription.objects.select_for_update().get(pk=subscription_id)


def _facts(sub: Subscription) -> Facts:
    policy = sub.billing_policy
    extra = sum(
        GraceExtension.objects.filter(subscription=sub, status="approved", applies_to_period_end=sub.current_period_end)
        .values_list("extra_days", flat=True)
    )
    return Facts(
        status=sub.status,
        period_end=sub.current_period_end,
        trial_ends_on=sub.trial_ends_on,
        grace_days=sub.grace_days if sub.grace_days is not None else policy.grace_days,
        extra_days=extra,
        post_grace_mode=policy.post_grace_mode,
        cutoff=policy.restriction_cutoff_local,
    )


def _apply(sub: Subscription, result: Evaluation, actor: str) -> bool:
    if (result.status, result.grace_until) == (sub.status, sub.grace_until):
        return False
    previous = sub.status
    sub.status, sub.grace_until = result.status, result.grace_until
    sub.version += 1
    sub.save(using=DB)
    if previous != sub.status:
        _audit(actor, "subscription.status", sub, sub.tenant_id, before=previous, after=sub.status)
        if sub.status in STATUS_NOTICES:
            title, severity = STATUS_NOTICES[sub.status]
            _later(sub.tenant_id, f"subscription:{sub.pk}:{sub.status}:{sub.current_period_end}", "subscription.status",
                   title, f"Vencimiento: {sub.current_period_end}.", severity)
    return True


STATUS_NOTICES = {
    "grace": ("La suscripción está en periodo de gracia", "warning"),
    "restricted": ("La suscripción quedó restringida", "critical"),
    "expired_trial": ("La prueba gratuita terminó", "critical"),
    "suspended": ("La cuenta quedó suspendida", "critical"),
}


def _later(tenant_id, key, kind, title, body, severity="info") -> None:
    """El aviso se escribe en el restaurante solo si la operación de plataforma se confirma."""
    transaction.on_commit(lambda: hooks.notify(tenant_id, key, kind, title, body, severity), using=DB)


def send_due_notices(now: dt.datetime | None = None) -> int:
    """Avisos previos al vencimiento según la política (RN-SUB-2). Repetirlo no duplica avisos."""
    sent = 0
    for sub in Subscription.objects.filter(status__in=["trialing", "active"]).select_related("billing_policy"):
        remaining = (sub.current_period_end - local_now(sub.tenant_id, now).date()).days
        due = [d for d in sub.billing_policy.notice_days if 0 < remaining <= d]
        if due:
            step = min(due)
            hooks.notify(
                sub.tenant_id, f"subscription:{sub.pk}:due:{sub.current_period_end}:{step}", "subscription.due",
                "La suscripción vence pronto", f"Vence el {sub.current_period_end} (en {remaining} días).", "warning",
            )
            sent += 1
    return sent


def reevaluate(subscription_id: uuid.UUID, now: dt.datetime | None = None, actor: str = "system") -> bool:
    """Evalúa una suscripción. Devuelve ``True`` si cambió algo (ejecutarla dos veces no repite efectos)."""
    with transaction.atomic(using=DB):
        sub = _locked(subscription_id)
        result = evaluate(_facts(sub), local_now(sub.tenant_id, now), hooks.has_open_operations(sub.tenant_id))
        return _apply(sub, result, actor)


def evaluate_all(now: dt.datetime | None = None) -> int:
    ids = list(Subscription.objects.exclude(status__in=["cancelled", "suspended"]).values_list("id", flat=True))
    changed = sum(reevaluate(i, now) for i in ids)
    send_due_notices(now)
    return changed


# ------------------------------------------------------------------ módulos
def _modules() -> dict[str, Module]:
    return {m.code: m for m in Module.objects.all()}


def check_plan_modules(plan) -> None:
    """Un plan debe incluir las dependencias de cada módulo incluido (RN-MOD-1)."""
    catalog = _modules()
    included = {pm.module_id for pm in PlanModule.objects.filter(plan=plan, included=True)} | {
        c for c, m in catalog.items() if m.is_core
    }
    missing = {c: sorted(set(catalog[c].depends_on) - included) for c in included if set(catalog[c].depends_on) - included}
    if missing:
        raise ModuleError(f"El plan no incluye dependencias: {missing}")


def sync_plan_modules(tenant_id: uuid.UUID, plan) -> None:
    """Habilita los módulos del plan y desactiva (sin borrar datos) los que venían de un plan anterior."""
    check_plan_modules(plan)
    included = {pm.module_id for pm in PlanModule.objects.filter(plan=plan, included=True)}
    current = {tm.module_id: tm for tm in TenantModule.objects.filter(tenant_id=tenant_id)}
    for code in included:
        row = current.get(code) or TenantModule(tenant_id=tenant_id, module_id=code, enabled=False)
        if not row.enabled:
            row.enabled, row.source, row.enabled_at = True, "plan", timezone.now()
            row.save(using=DB)
    for code, row in current.items():
        if row.enabled and row.source == "plan" and code not in included:
            row.enabled = False
            row.save(using=DB)
    _check_enabled_dependencies(tenant_id)


def _check_enabled_dependencies(tenant_id: uuid.UUID) -> None:
    catalog = _modules()
    enabled = set(TenantModule.objects.filter(tenant_id=tenant_id, enabled=True).values_list("module_id", flat=True))
    enabled |= {c for c, m in catalog.items() if m.is_core}
    broken = {c: sorted(set(catalog[c].depends_on) - enabled) for c in enabled if set(catalog[c].depends_on) - enabled}
    if broken:
        raise ModuleError(f"Módulos activos sin sus dependencias: {broken}")


def enable_module(tenant_id: uuid.UUID, code: str, *, actor: str, source: str = "addon") -> None:
    """Activa un módulo si el plan lo incluye o lo ofrece como add-on y sus dependencias están activas."""
    with transaction.atomic(using=DB):
        sub = Subscription.objects.select_for_update().exclude(status="cancelled").filter(tenant_id=tenant_id).first()
        if sub is None:
            raise ModuleError("El restaurante no tiene una suscripción vigente.")
        offer = PlanModule.objects.filter(plan=sub.plan, module_id=code).first()
        if offer is None or not (offer.included or offer.addon_price is not None):
            raise ModuleError(f"El plan no incluye el módulo «{code}» ni lo ofrece como adicional.")
        row = TenantModule.objects.filter(tenant_id=tenant_id, module_id=code).first()
        row = row or TenantModule(tenant_id=tenant_id, module_id=code)
        row.enabled, row.source, row.enabled_at = True, source, timezone.now()
        row.save(using=DB)
        _check_enabled_dependencies(tenant_id)
        _audit(actor, "module.enable", row, tenant_id, module=code, source=source)


def disable_module(tenant_id: uuid.UUID, code: str, *, actor: str) -> None:
    with transaction.atomic(using=DB):
        if Module.objects.get(pk=code).is_core:
            raise ModuleError("El módulo central no se puede desactivar.")
        row = TenantModule.objects.select_for_update().get(tenant_id=tenant_id, module_id=code)
        row.enabled = False
        row.save(using=DB)
        _check_enabled_dependencies(tenant_id)  # falla (y revierte) si otro módulo activo depende de este
        _audit(actor, "module.disable", row, tenant_id, module=code)


# ------------------------------------------------------------------ ciclo de vida
def create_subscription(
    tenant_id: uuid.UUID,
    plan,
    *,
    actor: str,
    start: dt.date | None = None,
    billing_cycle: str = BillingCycle.MONTHLY,
    currency: str = "BOB",
    agreed_amount=None,
    policy: BillingPolicy | None = None,
    trial: bool = True,
) -> Subscription:
    with transaction.atomic(using=DB):
        start = start or local_now(tenant_id).date()
        in_trial = trial and plan.trial_days > 0
        period_end = start + dt.timedelta(days=plan.trial_days) if in_trial else add_cycle(start, billing_cycle)
        sub = Subscription.objects.create(
            tenant_id=tenant_id,
            plan=plan,
            billing_policy=policy or BillingPolicy.objects.get(is_default=True),
            status="trialing" if in_trial else "active",
            billing_cycle=billing_cycle,
            billing_currency=currency,
            agreed_amount=agreed_amount,
            started_on=start,
            current_period_start=start,
            current_period_end=period_end,
            base_period_end=period_end,
            trial_ends_on=period_end if in_trial else None,
        )
        sync_plan_modules(tenant_id, plan)
        _audit(actor, "subscription.create", sub, tenant_id, plan=plan.name, status=sub.status)
        return sub


def register_payment(
    subscription_id: uuid.UUID,
    *,
    actor: str,
    amount,
    currency: str,
    method: str,
    reference: str = "",
    paid_on: dt.date,
    period_start: dt.date | None = None,
    period_end: dt.date | None = None,
    exchange_rate=None,
    now: dt.datetime | None = None,
) -> SubscriptionPayment:
    """Pago VERIFICADO por la plataforma (RN-SUB-9): extiende el periodo y reactiva."""
    try:
        with transaction.atomic(using=DB):
            sub = _locked(subscription_id)
            if sub.status == "cancelled":
                raise InvalidTransition("Una suscripción cancelada no admite pagos.")
            # Por defecto continúa desde el vencimiento anterior; tras una prueba, desde el fin de la prueba.
            start = period_start or sub.current_period_end
            end = period_end or add_cycle(start, sub.billing_cycle)
            if end <= sub.current_period_end:
                raise InvalidTransition("El periodo pagado no extiende el vencimiento actual.")
            payment = SubscriptionPayment.objects.create(
                subscription=sub,
                amount=amount,
                currency=currency,
                exchange_rate=exchange_rate,
                method=method,
                reference=reference,
                paid_on=paid_on,
                period_start=start,
                period_end=end,
                registered_by=actor,
            )
            sub.current_period_start, sub.current_period_end = start, end
            sub.status, sub.grace_until, sub.status_reason = "active", None, ""
            sub.version += 1
            sub.save(using=DB)
            _audit(actor, "payment.register", payment, sub.tenant_id, amount=amount, currency=currency, period_end=end)
            _apply(sub, evaluate(_facts(sub), local_now(sub.tenant_id, now), hooks.has_open_operations(sub.tenant_id)), actor)
            return payment
    except IntegrityError as exc:
        if "sub_payment_reference_uniq" in str(exc):
            raise DuplicatePayment("Ya existe un pago vigente con ese método y referencia.") from exc
        raise


def void_payment(payment_id: uuid.UUID, *, actor: str, reason: str, now: dt.datetime | None = None) -> None:
    """Anula (nunca borra) un pago y recalcula la suscripción (RN-SUB-10)."""
    if not reason.strip():
        raise InvalidTransition("La anulación requiere un motivo.")
    with transaction.atomic(using=DB):
        payment = SubscriptionPayment.objects.get(pk=payment_id)
        sub = _locked(payment.subscription_id)
        payment.refresh_from_db(using=DB)
        if payment.voided_at is not None:
            raise InvalidTransition("El pago ya está anulado.")
        payment.voided_at, payment.void_reason, payment.voided_by = timezone.now(), reason.strip()[:300], actor
        payment.save(using=DB, update_fields=["voided_at", "void_reason", "voided_by", "updated_at"])
        remaining = list(sub.payments.filter(voided_at__isnull=True).order_by("-period_end")[:1])
        if remaining:
            sub.current_period_start, sub.current_period_end = remaining[0].period_start, remaining[0].period_end
        else:
            sub.current_period_start, sub.current_period_end = sub.started_on, sub.base_period_end
        if sub.status not in ("suspended", "cancelled"):
            # Sin pagos y con prueba, vuelve a regir la prueba; si no, se recalcula desde cero.
            sub.status = "trialing" if not remaining and sub.trial_ends_on else "active"
            sub.grace_until = None
        sub.version += 1
        sub.save(using=DB)
        _audit(actor, "payment.void", payment, sub.tenant_id, reason=payment.void_reason)
        _apply(sub, evaluate(_facts(sub), local_now(sub.tenant_id, now), hooks.has_open_operations(sub.tenant_id)), actor)


def _set_status(subscription_id, *, actor: str, action: str, allowed: tuple[str, ...], status: str, reason: str) -> None:
    sub = _locked(subscription_id)
    if sub.status not in allowed:
        raise InvalidTransition(f"No se puede pasar de «{sub.status}» a «{status}».")
    before = sub.status
    sub.status, sub.status_reason = status, reason[:300]
    if status == "cancelled":
        sub.cancel_requested_at = timezone.now()
    sub.version += 1
    sub.save(using=DB)
    _audit(actor, action, sub, sub.tenant_id, reason=sub.status_reason, before=before, after=status)


def suspend(subscription_id: uuid.UUID, *, actor: str, reason: str) -> None:
    """Solo el superadministrador, con motivo (RN-SUB-11)."""
    if not reason.strip():
        raise InvalidTransition("La suspensión requiere un motivo.")
    with transaction.atomic(using=DB):
        _set_status(
            subscription_id, actor=actor, action="subscription.suspend",
            allowed=("trialing", "active", "grace", "restricted", "expired_trial"), status="suspended", reason=reason,
        )


def reactivate(subscription_id: uuid.UUID, *, actor: str, reason: str, now: dt.datetime | None = None) -> None:
    """Levanta una suspensión. Si sigue sin pago, la evaluación la devuelve a gracia o restringido."""
    with transaction.atomic(using=DB):
        _set_status(
            subscription_id, actor=actor, action="subscription.reactivate",
            allowed=("suspended",), status="active", reason=reason,
        )
        sub = _locked(subscription_id)
        if sub.trial_ends_on and not sub.payments.filter(voided_at__isnull=True).exists():
            sub.status = "trialing"
            sub.save(using=DB)
        _apply(sub, evaluate(_facts(sub), local_now(sub.tenant_id, now), hooks.has_open_operations(sub.tenant_id)), actor)


def cancel(subscription_id: uuid.UUID, *, actor: str, reason: str) -> None:
    """Cancela conservando todos los datos (RN-SUB-8 y 17)."""
    with transaction.atomic(using=DB):
        _set_status(
            subscription_id, actor=actor, action="subscription.cancel",
            allowed=("trialing", "active", "grace", "restricted", "suspended", "expired_trial"),
            status="cancelled", reason=reason,
        )


def approve_grace_extension(extension_id: uuid.UUID, *, actor: str, extra_days: int, now: dt.datetime | None = None) -> None:
    if extra_days <= 0:
        raise InvalidTransition("La extensión debe ser de al menos un día.")
    with transaction.atomic(using=DB):
        extension = GraceExtension.objects.get(pk=extension_id)
        sub = _locked(extension.subscription_id)
        extension.refresh_from_db(using=DB)
        if extension.status != "pending":
            raise InvalidTransition("La solicitud ya fue resuelta.")
        extension.status, extension.approved_by, extension.extra_days = "approved", actor, extra_days
        extension.save(using=DB)
        _audit(actor, "grace.approve", extension, sub.tenant_id, extra_days=extra_days)
        _apply(sub, evaluate(_facts(sub), local_now(sub.tenant_id, now), hooks.has_open_operations(sub.tenant_id)), actor)


def change_plan(subscription_id: uuid.UUID, plan, *, actor: str) -> None:
    """Cambio de plan validando el uso actual contra los límites nuevos (RN-SUB-13)."""
    with transaction.atomic(using=DB):
        sub = _locked(subscription_id)
        if sub.status == "cancelled":
            raise InvalidTransition("Una suscripción cancelada no cambia de plan.")
        limits = dict(plan.limits.values_list("key", "value"))
        limits.update(_overrides(sub.tenant_id))
        excesses = {}
        for key, provider in hooks.usage_providers().items():
            limit = limits.get(key)
            if limit is not None and (used := provider(sub.tenant_id)) > limit:
                excesses[key] = (used, limit)
        if excesses:
            raise PlanLimitExceeded(excesses)
        before = sub.plan.name
        sub.plan = plan
        sub.version += 1
        sub.save(using=DB)
        sync_plan_modules(sub.tenant_id, plan)
        _audit(actor, "subscription.change_plan", sub, sub.tenant_id, before=before, after=plan.name)


def _overrides(tenant_id: uuid.UUID) -> dict:
    from .models import TenantLimitOverride

    return dict(TenantLimitOverride.objects.filter(tenant_id=tenant_id).values_list("key", "value"))


# ------------------------------------------------------------------ catálogo y ajustes (superadministrador)
def save_plan(plan, *, actor: str, name: str, is_active: bool, trial_days: int, sort: int, modules: list[dict], limits: dict):
    """Crea o reemplaza un plan. Los restaurantes ya suscritos NO cambian de módulos hasta cambiar de plan."""
    from .models import Plan, PlanLimit

    with transaction.atomic(using=DB):
        creating = plan is None
        plan = Plan.objects.create(name=name) if creating else Plan.objects.select_for_update().get(pk=plan.pk)
        plan.name, plan.is_active, plan.trial_days, plan.sort = name, is_active, trial_days, sort
        plan.save(using=DB)
        catalog = _modules()
        codes = [m["module"] for m in modules]
        if unknown := sorted(set(codes) - set(catalog)):
            raise ModuleError(f"Módulos desconocidos: {unknown}")
        if len(codes) != len(set(codes)):
            raise ModuleError("Un módulo aparece repetido.")
        PlanModule.objects.filter(plan=plan).delete()
        for m in modules:
            PlanModule.objects.create(
                plan=plan, module_id=m["module"], included=m.get("included", True), addon_price=m.get("addon_price")
            )
        check_plan_modules(plan)
        PlanLimit.objects.filter(plan=plan).delete()
        for key, value in limits.items():
            PlanLimit.objects.create(plan=plan, key=key, value=value)
        _audit(actor, "plan.create" if creating else "plan.update", plan, modules=sorted(codes), limits=limits)
        return plan


def add_price(plan, *, actor: str, billing_cycle: str, currency: str, amount, valid_from: dt.date):
    """Un precio nuevo es una fila nueva (histórico)."""
    from .models import PlanPrice

    with transaction.atomic(using=DB):
        price = PlanPrice.objects.create(
            plan=plan, billing_cycle=billing_cycle, currency=currency, amount=amount, valid_from=valid_from
        )
        _audit(actor, "plan.price", price, plan=plan.name, amount=amount, currency=currency, valid_from=valid_from)
        return price


def set_limit_overrides(tenant_id: uuid.UUID, limits: dict, *, actor: str) -> None:
    """Reemplaza las sobrescrituras del restaurante (un diccionario vacío vuelve a los límites del plan)."""
    from .models import TenantLimitOverride

    with transaction.atomic(using=DB):
        sub = Subscription.objects.select_for_update().exclude(status="cancelled").get(tenant_id=tenant_id)
        before = _overrides(tenant_id)
        TenantLimitOverride.objects.filter(tenant_id=tenant_id).delete()
        for key, value in limits.items():
            TenantLimitOverride.objects.create(tenant_id=tenant_id, key=key, value=value)
        _audit(actor, "tenant.limits", sub, tenant_id, before=before, after=limits)


def grant_grace_extension(subscription_id: uuid.UUID, *, actor: str, extra_days: int, reason: str) -> None:
    """Extensión concedida directamente por la plataforma (RN-SUB-12)."""
    with transaction.atomic(using=DB):
        sub = _locked(subscription_id)
        if sub.status in ("cancelled", "suspended"):
            raise InvalidTransition("La suscripción no admite extensiones en su estado actual.")
        extension = GraceExtension.objects.create(
            subscription=sub, applies_to_period_end=sub.current_period_end, requested_by=actor, reason=reason[:300]
        )
        approve_grace_extension(extension.pk, actor=actor, extra_days=extra_days)


def update_policy(policy_id: uuid.UUID, changes: dict, *, actor: str) -> BillingPolicy:
    with transaction.atomic(using=DB):
        policy = BillingPolicy.objects.select_for_update().get(pk=policy_id)
        before = {k: str(getattr(policy, k)) for k in changes}
        for key, value in changes.items():
            setattr(policy, key, value)
        policy.save(using=DB)
        _audit(actor, "policy.update", policy, before=before, after={k: str(v) for k, v in changes.items()})
        return policy


# ------------------------------------------------------------------ solicitudes de los restaurantes
def _pending(model, pk):
    item = model.objects.select_for_update().get(pk=pk)
    if item.status != "pending":
        raise InvalidTransition("La solicitud ya fue resuelta.")
    return item


def verify_payment_report(report_id: uuid.UUID, *, actor: str, method: str, period_end: dt.date | None = None) -> None:
    """Convierte un reporte en un pago verificado (RN-SUB-9)."""
    with transaction.atomic(using=DB):
        report = _pending(PaymentReport, report_id)
        payment = register_payment(
            report.subscription_id, actor=actor, amount=report.amount, currency=report.currency, method=method,
            reference=report.reference, paid_on=report.paid_on, period_end=period_end,
        )
        report.status, report.resolved_by, report.resolved_payment = "verified", actor, payment
        report.save(using=DB)
        sub = report.subscription
        _audit(actor, "payment_report.verify", report, sub.tenant_id)
        _later(sub.tenant_id, f"report:{report.pk}", "billing.report_verified", "Pago verificado",
               f"Se verificó el pago {report.reference}.")


def reject_payment_report(report_id: uuid.UUID, *, actor: str, reason: str) -> None:
    with transaction.atomic(using=DB):
        report = _pending(PaymentReport, report_id)
        report.status, report.resolved_by, report.resolution_note = "rejected", actor, reason.strip()[:300]
        report.save(using=DB)
        sub = report.subscription
        _audit(actor, "payment_report.reject", report, sub.tenant_id, reason=report.resolution_note)
        _later(sub.tenant_id, f"report:{report.pk}", "billing.report_rejected", "Pago rechazado",
               f"{report.reference}: {report.resolution_note}", "warning")


def resolve_grace_request(extension_id: uuid.UUID, *, actor: str, extra_days: int | None, reason: str = "") -> None:
    """Aprueba (``extra_days``) o rechaza una solicitud de extensión (RN-SUB-12)."""
    with transaction.atomic(using=DB):
        extension = _pending(GraceExtension, extension_id)
        tenant_id = extension.subscription.tenant_id
        if extra_days:
            approve_grace_extension(extension.pk, actor=actor, extra_days=extra_days)
            title, body = "Extensión de gracia aprobada", f"{extra_days} días adicionales."
        else:
            extension.status, extension.approved_by = "rejected", actor
            extension.save(using=DB)
            _audit(actor, "grace.reject", extension, tenant_id, reason=reason)
            title, body = "Extensión de gracia rechazada", reason.strip()[:300]
        _later(tenant_id, f"grace:{extension.pk}", "billing.grace", title, body)
