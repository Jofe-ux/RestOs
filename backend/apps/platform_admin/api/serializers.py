from decimal import Decimal

from rest_framework import serializers

from apps.billing.models import (
    BillingCycle,
    BillingPolicy,
    GraceExtension,
    LimitKey,
    Module,
    PaymentReport,
    Plan,
    PlatformAuditLog,
    Subscription,
    SubscriptionPayment,
)

AMOUNT = dict(max_digits=12, decimal_places=2)


class PlatformLoginSerializer(serializers.Serializer):
    email = serializers.EmailField(max_length=254)
    password = serializers.CharField(max_length=256, trim_whitespace=False)
    code = serializers.CharField(max_length=6)


class MeSerializer(serializers.Serializer):
    email = serializers.EmailField()
    role = serializers.CharField()
    permissions = serializers.ListField(child=serializers.CharField())


class ReasonSerializer(serializers.Serializer):
    reason = serializers.CharField(max_length=300)


class ResetSecondFactorInput(serializers.Serializer):
    email = serializers.EmailField(max_length=254)
    reason = serializers.CharField(max_length=300, min_length=10)


class PaymentReportSerializer(serializers.ModelSerializer):
    tenant_id = serializers.UUIDField(source="subscription.tenant_id")

    class Meta:
        model = PaymentReport
        fields = ["id", "subscription_id", "tenant_id", "amount", "currency", "paid_on", "reference", "status",
                  "resolution_note", "created_at"]


class VerifyReportInput(serializers.Serializer):
    method = serializers.CharField(max_length=32)
    period_end = serializers.DateField(required=False)


class GraceRequestSerializer(serializers.ModelSerializer):
    tenant_id = serializers.UUIDField(source="subscription.tenant_id")

    class Meta:
        model = GraceExtension
        fields = ["id", "subscription_id", "tenant_id", "reason", "status", "extra_days", "applies_to_period_end", "created_at"]


class ApproveGraceInput(serializers.Serializer):
    extra_days = serializers.IntegerField(min_value=1, max_value=90)


class ModuleSerializer(serializers.ModelSerializer):
    class Meta:
        model = Module
        fields = ["code", "name", "depends_on", "is_core"]


class PlanModuleInput(serializers.Serializer):
    module = serializers.CharField(max_length=40)
    included = serializers.BooleanField(default=True)
    addon_price = serializers.DecimalField(**AMOUNT, required=False, allow_null=True, min_value=0)


class PlanInput(serializers.Serializer):
    name = serializers.CharField(max_length=80)
    is_active = serializers.BooleanField(default=True)
    trial_days = serializers.IntegerField(min_value=0, max_value=365, default=0)
    sort = serializers.IntegerField(default=0)
    modules = PlanModuleInput(many=True, default=list)
    limits = serializers.DictField(child=serializers.IntegerField(min_value=0, allow_null=True), default=dict)

    def validate_limits(self, value):
        unknown = set(value) - set(LimitKey.values)
        if unknown:
            raise serializers.ValidationError(f"Límites desconocidos: {sorted(unknown)}")
        return value


class PlanSerializer(serializers.ModelSerializer):
    modules = serializers.SerializerMethodField()
    limits = serializers.SerializerMethodField()
    prices = serializers.SerializerMethodField()

    class Meta:
        model = Plan
        fields = ["id", "name", "is_active", "trial_days", "sort", "modules", "limits", "prices"]

    def get_modules(self, plan) -> list:
        return [
            {"module": m.module_id, "included": m.included, "addon_price": None if m.addon_price is None else str(m.addon_price)}
            for m in plan.modules.order_by("module_id")
        ]

    def get_limits(self, plan) -> dict:
        return {limit.key: limit.value for limit in plan.limits.all()}

    def get_prices(self, plan) -> list:
        return [
            {"billing_cycle": p.billing_cycle, "currency": p.currency, "amount": str(p.amount), "valid_from": str(p.valid_from)}
            for p in plan.prices.order_by("billing_cycle", "currency", "valid_from")
        ]


class PriceInput(serializers.Serializer):
    billing_cycle = serializers.ChoiceField(choices=BillingCycle.choices)
    currency = serializers.RegexField(r"^[A-Z]{3}$")
    amount = serializers.DecimalField(**AMOUNT, min_value=0)
    valid_from = serializers.DateField()


class ProvisionInput(serializers.Serializer):
    slug = serializers.SlugField(max_length=50)
    trade_name = serializers.CharField(max_length=160)
    legal_name = serializers.CharField(max_length=200, required=False, allow_blank=True, default="")
    plan_id = serializers.UUIDField()
    admin_name = serializers.CharField(max_length=160)
    admin_email = serializers.EmailField()
    branch_name = serializers.CharField(max_length=120, default="Principal")
    branch_code = serializers.CharField(max_length=24, default="CEN")
    currency = serializers.RegexField(r"^[A-Z]{3}$", default="BOB")
    timezone = serializers.CharField(max_length=64, default="America/La_Paz")
    billing_cycle = serializers.ChoiceField(choices=BillingCycle.choices, default="monthly")
    trial = serializers.BooleanField(default=True)
    limits = serializers.DictField(child=serializers.IntegerField(min_value=0, allow_null=True), default=dict)

    def validate_timezone(self, value):
        import zoneinfo

        if value not in zoneinfo.available_timezones():
            raise serializers.ValidationError("Zona horaria desconocida.")
        return value


class ProvisionResultSerializer(serializers.Serializer):
    tenant_id = serializers.UUIDField()
    job_id = serializers.UUIDField()
    job_status = serializers.CharField()
    created = serializers.BooleanField()


class SubscriptionSerializer(serializers.ModelSerializer):
    plan_name = serializers.CharField(source="plan.name")

    class Meta:
        model = Subscription
        fields = [
            "id", "tenant_id", "plan_id", "plan_name", "status", "billing_cycle", "billing_currency", "agreed_amount",
            "started_on", "current_period_start", "current_period_end", "grace_until", "trial_ends_on",
            "status_reason", "version",
        ]


class TenantSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    slug = serializers.CharField()
    trade_name = serializers.CharField()
    status = serializers.CharField()
    currency = serializers.CharField()
    timezone = serializers.CharField()
    created_at = serializers.DateTimeField()
    subscription = SubscriptionSerializer(allow_null=True)


class TenantDetailSerializer(TenantSerializer):
    modules = serializers.ListField(child=serializers.CharField())
    limit_overrides = serializers.DictField()
    provisioning_status = serializers.CharField(allow_null=True)


class LimitOverridesInput(serializers.Serializer):
    limits = serializers.DictField(child=serializers.IntegerField(min_value=0, allow_null=True))

    def validate_limits(self, value):
        unknown = set(value) - set(LimitKey.values)
        if unknown:
            raise serializers.ValidationError(f"Límites desconocidos: {sorted(unknown)}")
        return value


class PaymentInput(serializers.Serializer):
    amount = serializers.DecimalField(**AMOUNT, min_value=Decimal("0.01"))
    currency = serializers.RegexField(r"^[A-Z]{3}$")
    method = serializers.CharField(max_length=32)
    # Obligatoria: es lo que impide registrar dos veces el mismo pago.
    reference = serializers.CharField(max_length=120)
    paid_on = serializers.DateField()
    period_start = serializers.DateField(required=False)
    period_end = serializers.DateField(required=False)


class PaymentSerializer(serializers.ModelSerializer):
    class Meta:
        model = SubscriptionPayment
        fields = [
            "id", "subscription_id", "amount", "currency", "method", "reference", "paid_on", "period_start",
            "period_end", "registered_by", "voided_at", "void_reason", "voided_by",
        ]


class ChangePlanInput(serializers.Serializer):
    plan_id = serializers.UUIDField()


class ExtensionInput(serializers.Serializer):
    extra_days = serializers.IntegerField(min_value=1, max_value=90)
    reason = serializers.CharField(max_length=300)


class PolicySerializer(serializers.ModelSerializer):
    notice_days = serializers.ListField(child=serializers.IntegerField(min_value=1, max_value=365), max_length=10)
    grace_days = serializers.IntegerField(min_value=0, max_value=90)

    class Meta:
        model = BillingPolicy
        fields = [
            "id", "name", "notice_days", "grace_days", "post_grace_mode", "restriction_cutoff_local",
            "allow_close_cash", "allow_resolve_orders", "allow_export", "is_default",
        ]
        read_only_fields = ["id", "is_default"]


class AuditSerializer(serializers.ModelSerializer):
    class Meta:
        model = PlatformAuditLog
        fields = ["id", "created_at", "actor", "action", "entity_type", "entity_id", "tenant_id", "details", "reason"]
