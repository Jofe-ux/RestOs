"""Planes y suscripciones (tablas de PLATAFORMA, sin RLS; MODELO_DATOS §3 y §15).

El rol de aplicación no tiene privilegios sobre estas tablas: solo lee su propio estado por las vistas
``tenant_subscription_view`` y ``tenant_modules_view``.
"""
from __future__ import annotations

import datetime as dt

from django.contrib.postgres.fields import ArrayField
from django.db import models

from apps.tenancy.base import new_uuid


class PlatformModel(models.Model):
    id = models.UUIDField(primary_key=True, default=new_uuid, editable=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True

    def __str__(self):
        return str(self.id)


class BillingCycle(models.TextChoices):
    MONTHLY = "monthly"
    ANNUAL = "annual"


class Module(models.Model):
    """Catálogo de módulos (MODELO_NEGOCIO §4). ``core`` está siempre activo."""

    code = models.CharField(primary_key=True, max_length=40)
    name = models.CharField(max_length=80)
    depends_on = ArrayField(models.CharField(max_length=40), default=list, blank=True)
    is_core = models.BooleanField(default=False)

    class Meta:
        db_table = "modules"

    def __str__(self):
        return self.code


class Plan(PlatformModel):
    name = models.CharField(max_length=80, unique=True)
    is_active = models.BooleanField(default=True)
    trial_days = models.PositiveIntegerField(default=0)
    sort = models.IntegerField(default=0)

    class Meta:
        db_table = "plans"


class PlanPrice(PlatformModel):
    """Histórico por ``valid_from``: un precio nuevo es una fila nueva."""

    plan = models.ForeignKey(Plan, on_delete=models.PROTECT, related_name="prices")
    billing_cycle = models.CharField(max_length=10, choices=BillingCycle.choices)
    currency = models.CharField(max_length=3)
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    valid_from = models.DateField()

    class Meta:
        db_table = "plan_prices"
        constraints = [
            models.UniqueConstraint(fields=["plan", "billing_cycle", "currency", "valid_from"], name="plan_price_uniq"),
            models.CheckConstraint(condition=models.Q(amount__gte=0), name="plan_price_amount_ck"),
        ]


class PlanModule(PlatformModel):
    plan = models.ForeignKey(Plan, on_delete=models.CASCADE, related_name="modules")
    module = models.ForeignKey(Module, on_delete=models.PROTECT, db_column="module_code")
    included = models.BooleanField(default=True)
    addon_price = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)

    class Meta:
        db_table = "plan_modules"
        constraints = [models.UniqueConstraint(fields=["plan", "module"], name="plan_module_uniq")]


class LimitKey(models.TextChoices):
    BRANCHES = "max_branches"
    USERS = "max_users"
    POS_TERMINALS = "max_pos_terminals"
    KDS_SCREENS = "max_kds_screens"
    STORAGE_MB = "storage_mb"
    QR_ORDERS = "qr_orders_month"


class PlanLimit(PlatformModel):
    plan = models.ForeignKey(Plan, on_delete=models.CASCADE, related_name="limits")
    key = models.CharField(max_length=40, choices=LimitKey.choices)
    value = models.PositiveIntegerField(null=True, blank=True)  # NULL = ilimitado

    class Meta:
        db_table = "plan_limits"
        constraints = [models.UniqueConstraint(fields=["plan", "key"], name="plan_limit_uniq")]


class TenantModule(PlatformModel):
    class Source(models.TextChoices):
        PLAN = "plan"
        ADDON = "addon"
        MANUAL = "manual"

    tenant_id = models.UUIDField()
    module = models.ForeignKey(Module, on_delete=models.PROTECT, db_column="module_code")
    enabled = models.BooleanField(default=True)
    source = models.CharField(max_length=8, choices=Source.choices, default=Source.PLAN)
    enabled_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "tenant_modules"
        constraints = [models.UniqueConstraint(fields=["tenant_id", "module"], name="tenant_module_uniq")]


class TenantLimitOverride(PlatformModel):
    tenant_id = models.UUIDField()
    key = models.CharField(max_length=40, choices=LimitKey.choices)
    value = models.PositiveIntegerField(null=True, blank=True)

    class Meta:
        db_table = "tenant_limit_overrides"
        constraints = [models.UniqueConstraint(fields=["tenant_id", "key"], name="tenant_limit_uniq")]


class BillingPolicy(PlatformModel):
    class PostGrace(models.TextChoices):
        RESTRICTED = "restricted"
        SUSPENDED = "suspended"

    name = models.CharField(max_length=80, unique=True)
    notice_days = ArrayField(models.IntegerField(), default=list)
    grace_days = models.PositiveIntegerField(default=7)
    post_grace_mode = models.CharField(max_length=12, choices=PostGrace.choices, default=PostGrace.RESTRICTED)
    restriction_cutoff_local = models.TimeField(default=dt.time(4, 0))
    allow_close_cash = models.BooleanField(default=True)
    allow_resolve_orders = models.BooleanField(default=True)
    allow_export = models.BooleanField(default=True)
    is_default = models.BooleanField(default=False)

    class Meta:
        db_table = "billing_policies"
        constraints = [
            models.UniqueConstraint(fields=["is_default"], condition=models.Q(is_default=True), name="billing_policy_one_default")
        ]


class Subscription(PlatformModel):
    class Status(models.TextChoices):
        TRIALING = "trialing"
        ACTIVE = "active"
        GRACE = "grace"
        RESTRICTED = "restricted"
        SUSPENDED = "suspended"
        CANCELLED = "cancelled"
        EXPIRED_TRIAL = "expired_trial"

    tenant_id = models.UUIDField()
    plan = models.ForeignKey(Plan, on_delete=models.PROTECT, related_name="subscriptions")
    billing_policy = models.ForeignKey(BillingPolicy, on_delete=models.PROTECT)
    status = models.CharField(max_length=16, choices=Status.choices)
    billing_cycle = models.CharField(max_length=10, choices=BillingCycle.choices, default=BillingCycle.MONTHLY)
    billing_currency = models.CharField(max_length=3, default="BOB")
    agreed_amount = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    discount_pct = models.DecimalField(max_digits=5, decimal_places=2, default=0)
    started_on = models.DateField()
    current_period_start = models.DateField()
    current_period_end = models.DateField()  # primer día NO cubierto (fecha de vencimiento)
    base_period_end = models.DateField()  # vencimiento sin ningún pago: referencia al anular pagos
    grace_days = models.PositiveIntegerField(null=True, blank=True)  # sobrescribe la política
    grace_until = models.DateField(null=True, blank=True)
    trial_ends_on = models.DateField(null=True, blank=True)
    cancel_requested_at = models.DateTimeField(null=True, blank=True)
    status_reason = models.CharField(max_length=300, blank=True)
    version = models.PositiveIntegerField(default=1)

    class Meta:
        db_table = "subscriptions"
        constraints = [
            models.UniqueConstraint(
                fields=["tenant_id"], condition=~models.Q(status="cancelled"), name="subscription_one_current"
            )
        ]


class SubscriptionPayment(PlatformModel):
    """Sin borrado; un pago se anula con motivo y su importe nunca se edita (clase B)."""

    subscription = models.ForeignKey(Subscription, on_delete=models.PROTECT, related_name="payments")
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    currency = models.CharField(max_length=3)
    exchange_rate = models.DecimalField(max_digits=14, decimal_places=6, null=True, blank=True)
    method = models.CharField(max_length=32)
    reference = models.CharField(max_length=120, blank=True)
    paid_on = models.DateField()
    period_start = models.DateField()
    period_end = models.DateField()
    registered_by = models.CharField(max_length=120)
    voided_at = models.DateTimeField(null=True, blank=True)
    void_reason = models.CharField(max_length=300, blank=True)
    voided_by = models.CharField(max_length=120, blank=True)

    class Meta:
        db_table = "subscription_payments"
        constraints = [
            models.CheckConstraint(condition=models.Q(amount__gt=0), name="sub_payment_amount_ck"),
            models.CheckConstraint(condition=models.Q(period_end__gt=models.F("period_start")), name="sub_payment_period_ck"),
            models.UniqueConstraint(
                fields=["method", "reference"],
                condition=models.Q(voided_at__isnull=True) & ~models.Q(reference=""),
                name="sub_payment_reference_uniq",
            ),
        ]


class PaymentReport(PlatformModel):
    class Status(models.TextChoices):
        PENDING = "pending"
        VERIFIED = "verified"
        REJECTED = "rejected"

    subscription = models.ForeignKey(Subscription, on_delete=models.PROTECT, related_name="reports")
    reported_by_membership_id = models.UUIDField()
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    currency = models.CharField(max_length=3)
    paid_on = models.DateField()
    reference = models.CharField(max_length=120, blank=True)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDING)
    resolved_by = models.CharField(max_length=120, blank=True)
    resolved_payment = models.ForeignKey(SubscriptionPayment, on_delete=models.PROTECT, null=True, blank=True)
    resolution_note = models.CharField(max_length=300, blank=True, default="", db_default="")

    class Meta:
        db_table = "payment_reports"


class GraceExtension(PlatformModel):
    class Status(models.TextChoices):
        PENDING = "pending"
        APPROVED = "approved"
        REJECTED = "rejected"

    subscription = models.ForeignKey(Subscription, on_delete=models.PROTECT, related_name="extensions")
    applies_to_period_end = models.DateField()  # la extensión vale solo para ese vencimiento
    requested_by = models.CharField(max_length=120)
    reason = models.CharField(max_length=300)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDING)
    approved_by = models.CharField(max_length=120, blank=True)
    extra_days = models.PositiveIntegerField(default=0)

    class Meta:
        db_table = "grace_extensions"


class PlatformAuditLog(models.Model):
    """Auditoría de plataforma (clase A: solo inserción)."""

    id = models.UUIDField(primary_key=True, default=new_uuid, editable=False)
    created_at = models.DateTimeField(auto_now_add=True)
    actor = models.CharField(max_length=120)
    action = models.CharField(max_length=80)
    entity_type = models.CharField(max_length=80)
    entity_id = models.CharField(max_length=64, blank=True)
    tenant_id = models.UUIDField(null=True, blank=True)
    details = models.JSONField(default=dict, blank=True)
    reason = models.CharField(max_length=300, blank=True)

    class Meta:
        db_table = "platform_audit_log"
        indexes = [models.Index(fields=["tenant_id", "created_at"], name="platform_audit_tenant_idx")]

    def __str__(self):
        return f"{self.action}:{self.entity_id}"
