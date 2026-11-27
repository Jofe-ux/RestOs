"""API de plataforma (RF-PLT-01 a 12, 19). Solo usa el alias ``platform``: no alcanza datos de negocio."""
from django.core.exceptions import ValidationError
from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.billing import services as billing
from apps.billing.models import (
    BillingPolicy,
    GraceExtension,
    Module,
    PaymentReport,
    Plan,
    PlatformAuditLog,
    Subscription,
    SubscriptionPayment,
    TenantLimitOverride,
    TenantModule,
)
from apps.identity.throttles import LoginThrottle
from apps.provisioning import services as provisioning
from apps.tenancy import services as tenancy

from .. import services
from . import serializers as s
from .base import SESSION_USER, SESSION_VERSION, PlatformView, enforce_csrf

INVALID = {"code": "invalid_credentials", "message": "Credenciales no válidas."}
SESSION_SECONDS = 3600  # la sesión de plataforma vence tras una hora sin uso
PAGE = 50


def _valid(serializer_class, request, **kwargs):
    serializer = serializer_class(data=request.data, **kwargs)
    serializer.is_valid(raise_exception=True)
    return serializer.validated_data


def _page(request, queryset):
    try:
        offset = max(int(request.query_params.get("offset", 0)), 0)
    except ValueError:
        offset = 0
    return queryset[offset : offset + PAGE]


def _me(email: str, role: str) -> dict:
    from ..permissions import ROLE_PERMISSIONS

    return {"email": email, "role": role, "permissions": sorted(ROLE_PERMISSIONS.get(role, ()))}


class LoginView(APIView):
    subscription_exempt = True
    sessionless = True
    authentication_classes: list = []
    permission_classes = [AllowAny]
    throttle_classes = [LoginThrottle]
    required_permissions: dict = {}

    @extend_schema(request=s.PlatformLoginSerializer, responses={200: s.MeSerializer})
    def post(self, request):
        enforce_csrf(request._request)  # también el inicio de sesión exige CSRF
        data = s.PlatformLoginSerializer(data=request.data)
        if not data.is_valid():
            return Response(INVALID, status=status.HTTP_401_UNAUTHORIZED)
        user = services.authenticate(**data.validated_data)
        if user is None:
            return Response(INVALID, status=status.HTTP_401_UNAUTHORIZED)
        session = request._request.session
        session.flush()  # nunca se mezcla con una sesión de restaurante
        session[SESSION_USER] = str(user.pk)
        session[SESSION_VERSION] = user.session_version
        session.set_expiry(SESSION_SECONDS)
        return Response(_me(user.email, user.role))


class LogoutView(PlatformView):
    required_permissions = {"post": ""}

    @extend_schema(request=None, responses={204: None})
    def post(self, request):
        request._request.session.flush()
        return Response(status=status.HTTP_204_NO_CONTENT)


class MeView(PlatformView):
    required_permissions = {"get": ""}

    @extend_schema(responses={200: s.MeSerializer})
    def get(self, request):
        request._request.session.set_expiry(SESSION_SECONDS)
        return Response(_me(request.user.email, request.user.role))


# ------------------------------------------------------------------ restaurantes
def _tenant_data(tenants) -> list[dict]:
    tenants = list(tenants)
    subs: dict = {}
    for sub in Subscription.objects.filter(tenant_id__in=[t.id for t in tenants]).select_related("plan").order_by("created_at"):
        if sub.tenant_id not in subs or sub.status != "cancelled":
            subs[sub.tenant_id] = sub
    for tenant in tenants:
        tenant.subscription = subs.get(tenant.id)
    return tenants


class TenantListView(PlatformView):
    required_permissions = {"get": "platform.tenant.view", "post": "platform.tenant.create"}

    @extend_schema(responses={200: s.TenantSerializer(many=True)})
    def get(self, request):
        queryset = tenancy.platform_tenants()
        if term := request.query_params.get("q", "").strip():
            queryset = queryset.filter(trade_name__icontains=term)
        return Response(s.TenantSerializer(_tenant_data(_page(request, queryset)), many=True).data)

    @extend_schema(request=s.ProvisionInput, responses={201: s.ProvisionResultSerializer, 200: s.ProvisionResultSerializer})
    def post(self, request):
        key = request.headers.get("Idempotency-Key", "").strip()
        if not key or len(key) > 128:
            return Response(
                {"code": "idempotency_key_required", "message": "Falta la cabecera Idempotency-Key."}, status=400
            )
        data = _valid(s.ProvisionInput, request)
        job, created = provisioning.provision(
            provisioning.Request(**data), idempotency_key=key, actor=request.user.actor
        )
        # Después del COMMIT. Si el correo falla, el barrido lo reintenta: el restaurante ya existe.
        state = provisioning.finish_provisioning(job.pk)
        body = {"tenant_id": job.tenant_id, "job_id": job.pk, "job_status": state, "created": created}
        return Response(s.ProvisionResultSerializer(body).data, status=201 if created else 200)


class TenantDetailView(PlatformView):
    required_permissions = {"get": "platform.tenant.view"}

    @extend_schema(responses={200: s.TenantDetailSerializer})
    def get(self, request, tenant_id):
        tenant = _tenant_data([tenancy.platform_tenants().get(pk=tenant_id)])[0]
        tenant.modules = sorted(
            TenantModule.objects.filter(tenant_id=tenant_id, enabled=True).values_list("module_id", flat=True)
        )
        tenant.limit_overrides = dict(TenantLimitOverride.objects.filter(tenant_id=tenant_id).values_list("key", "value"))
        tenant.provisioning_status = provisioning.job_status(tenant_id)
        return Response(s.TenantDetailSerializer(tenant).data)


class TenantInvitationView(PlatformView):
    required_permissions = {"post": "platform.tenant.manage"}

    @extend_schema(request=None, responses={200: None})
    def post(self, request, tenant_id):
        return Response({"job_status": provisioning.resend_invitation(tenant_id, actor=request.user.actor)})


class TenantModuleView(PlatformView):
    required_permissions = {"put": "platform.tenant.manage", "delete": "platform.tenant.manage"}

    @extend_schema(request=None, responses={204: None})
    def put(self, request, tenant_id, code):
        billing.enable_module(tenant_id, code, actor=request.user.actor)
        return Response(status=204)

    @extend_schema(request=None, responses={204: None})
    def delete(self, request, tenant_id, code):
        billing.disable_module(tenant_id, code, actor=request.user.actor)
        return Response(status=204)


class TenantLimitsView(PlatformView):
    required_permissions = {"put": "platform.tenant.manage"}

    @extend_schema(request=s.LimitOverridesInput, responses={204: None})
    def put(self, request, tenant_id):
        billing.set_limit_overrides(tenant_id, _valid(s.LimitOverridesInput, request)["limits"], actor=request.user.actor)
        return Response(status=204)


# ------------------------------------------------------------------ planes
class ModuleListView(PlatformView):
    required_permissions = {"get": "platform.plan.view"}

    @extend_schema(responses={200: s.ModuleSerializer(many=True)})
    def get(self, request):
        return Response(s.ModuleSerializer(Module.objects.order_by("code"), many=True).data)


def _save_plan(request, plan):
    data = _valid(s.PlanInput, request)
    return billing.save_plan(plan, actor=request.user.actor, **data)


class PlanListView(PlatformView):
    required_permissions = {"get": "platform.plan.view", "post": "platform.plan.manage"}

    @extend_schema(responses={200: s.PlanSerializer(many=True)})
    def get(self, request):
        return Response(s.PlanSerializer(Plan.objects.order_by("sort", "name"), many=True).data)

    @extend_schema(request=s.PlanInput, responses={201: s.PlanSerializer})
    def post(self, request):
        return Response(s.PlanSerializer(_save_plan(request, None)).data, status=201)


class PlanDetailView(PlatformView):
    required_permissions = {"get": "platform.plan.view", "put": "platform.plan.manage"}

    @extend_schema(responses={200: s.PlanSerializer})
    def get(self, request, plan_id):
        return Response(s.PlanSerializer(Plan.objects.get(pk=plan_id)).data)

    @extend_schema(request=s.PlanInput, responses={200: s.PlanSerializer})
    def put(self, request, plan_id):
        return Response(s.PlanSerializer(_save_plan(request, Plan.objects.get(pk=plan_id))).data)


class PlanPriceView(PlatformView):
    required_permissions = {"post": "platform.plan.manage"}

    @extend_schema(request=s.PriceInput, responses={201: s.PlanSerializer})
    def post(self, request, plan_id):
        plan = Plan.objects.get(pk=plan_id)
        billing.add_price(plan, actor=request.user.actor, **_valid(s.PriceInput, request))
        return Response(s.PlanSerializer(plan).data, status=201)


# ------------------------------------------------------------------ suscripciones y pagos
def _subscription(subscription_id):
    return Subscription.objects.select_related("plan").get(pk=subscription_id)


def _subscription_response(subscription_id, code=200):
    return Response(s.SubscriptionSerializer(_subscription(subscription_id)).data, status=code)


class SubscriptionListView(PlatformView):
    required_permissions = {"get": "platform.subscription.view"}

    @extend_schema(responses={200: s.SubscriptionSerializer(many=True)})
    def get(self, request):
        queryset = Subscription.objects.select_related("plan").order_by("current_period_end", "id")
        if wanted := request.query_params.get("status"):
            queryset = queryset.filter(status=wanted)
        return Response(s.SubscriptionSerializer(_page(request, queryset), many=True).data)


class SubscriptionDetailView(PlatformView):
    required_permissions = {"get": "platform.subscription.view"}

    @extend_schema(responses={200: s.SubscriptionSerializer})
    def get(self, request, subscription_id):
        return _subscription_response(subscription_id)


class PaymentListView(PlatformView):
    required_permissions = {"get": "platform.subscription.view", "post": "platform.payment.register"}

    @extend_schema(responses={200: s.PaymentSerializer(many=True)})
    def get(self, request, subscription_id):
        _subscription(subscription_id)
        payments = SubscriptionPayment.objects.filter(subscription_id=subscription_id).order_by("-paid_on", "-created_at")
        return Response(s.PaymentSerializer(_page(request, payments), many=True).data)

    @extend_schema(request=s.PaymentInput, responses={201: s.PaymentSerializer})
    def post(self, request, subscription_id):
        data = _valid(s.PaymentInput, request)
        payment = billing.register_payment(subscription_id, actor=request.user.actor, **data)
        return Response(s.PaymentSerializer(payment).data, status=201)


class PaymentVoidView(PlatformView):
    required_permissions = {"post": "platform.payment.void"}

    @extend_schema(request=s.ReasonSerializer, responses={200: s.PaymentSerializer})
    def post(self, request, payment_id):
        billing.void_payment(payment_id, actor=request.user.actor, **_valid(s.ReasonSerializer, request))
        return Response(s.PaymentSerializer(SubscriptionPayment.objects.get(pk=payment_id)).data)


class SubscriptionActionView(PlatformView):
    """Suspender, reactivar y cancelar: siempre con motivo."""

    required_permissions = {"post": "platform.subscription.manage"}
    action = None  # nombre del servicio de billing

    @extend_schema(request=s.ReasonSerializer, responses={200: s.SubscriptionSerializer})
    def post(self, request, subscription_id):
        data = _valid(s.ReasonSerializer, request)
        getattr(billing, self.action)(subscription_id, actor=request.user.actor, reason=data["reason"])
        return _subscription_response(subscription_id)


class ChangePlanView(PlatformView):
    required_permissions = {"post": "platform.subscription.manage"}

    @extend_schema(request=s.ChangePlanInput, responses={200: s.SubscriptionSerializer})
    def post(self, request, subscription_id):
        plan = Plan.objects.filter(is_active=True).filter(pk=_valid(s.ChangePlanInput, request)["plan_id"]).first()
        if plan is None:
            raise ValidationError("El plan no existe o no está activo.")
        billing.change_plan(subscription_id, plan, actor=request.user.actor)
        return _subscription_response(subscription_id)


class GraceExtensionView(PlatformView):
    required_permissions = {"post": "platform.subscription.manage"}

    @extend_schema(request=s.ExtensionInput, responses={200: s.SubscriptionSerializer})
    def post(self, request, subscription_id):
        billing.grant_grace_extension(subscription_id, actor=request.user.actor, **_valid(s.ExtensionInput, request))
        return _subscription_response(subscription_id)


class PolicyListView(PlatformView):
    required_permissions = {"get": "platform.subscription.view"}

    @extend_schema(responses={200: s.PolicySerializer(many=True)})
    def get(self, request):
        return Response(s.PolicySerializer(BillingPolicy.objects.order_by("name"), many=True).data)


class PolicyDetailView(PlatformView):
    required_permissions = {"patch": "platform.subscription.manage"}

    @extend_schema(request=s.PolicySerializer, responses={200: s.PolicySerializer})
    def patch(self, request, policy_id):
        policy = BillingPolicy.objects.get(pk=policy_id)
        changes = _valid(s.PolicySerializer, request, instance=policy, partial=True)
        return Response(s.PolicySerializer(billing.update_policy(policy_id, changes, actor=request.user.actor)).data)


class IdentitySecondFactorView(PlatformView):
    """Ver docs/RECUPERACION_SEGUNDO_FACTOR.md: la identidad se verifica ANTES de usar esto."""

    required_permissions = {"post": "platform.identity.reset_mfa"}

    @extend_schema(request=s.ResetSecondFactorInput, responses={204: None})
    def post(self, request):
        data = _valid(s.ResetSecondFactorInput, request)
        if not services.reset_identity_second_factor(actor=request.user.actor, **data):
            return Response({"code": "not_found", "message": "No existe una cuenta con ese correo."}, status=404)
        return Response(status=204)


def _listing(request, model, serializer):
    queryset = model.objects.select_related("subscription").order_by("created_at", "id")
    if wanted := request.query_params.get("status", "pending"):
        queryset = queryset.filter(status=wanted)
    return Response(serializer(_page(request, queryset), many=True).data)


class PaymentReportListView(PlatformView):
    required_permissions = {"get": "platform.subscription.view"}

    @extend_schema(responses={200: s.PaymentReportSerializer(many=True)})
    def get(self, request):
        return _listing(request, PaymentReport, s.PaymentReportSerializer)


class PaymentReportVerifyView(PlatformView):
    required_permissions = {"post": "platform.payment.register"}

    @extend_schema(request=s.VerifyReportInput, responses={204: None})
    def post(self, request, report_id):
        billing.verify_payment_report(report_id, actor=request.user.actor, **_valid(s.VerifyReportInput, request))
        return Response(status=204)


class PaymentReportRejectView(PlatformView):
    required_permissions = {"post": "platform.payment.register"}

    @extend_schema(request=s.ReasonSerializer, responses={204: None})
    def post(self, request, report_id):
        billing.reject_payment_report(report_id, actor=request.user.actor, **_valid(s.ReasonSerializer, request))
        return Response(status=204)


class GraceRequestListView(PlatformView):
    required_permissions = {"get": "platform.subscription.view"}

    @extend_schema(responses={200: s.GraceRequestSerializer(many=True)})
    def get(self, request):
        return _listing(request, GraceExtension, s.GraceRequestSerializer)


class GraceRequestApproveView(PlatformView):
    required_permissions = {"post": "platform.subscription.manage"}

    @extend_schema(request=s.ApproveGraceInput, responses={204: None})
    def post(self, request, request_id):
        billing.resolve_grace_request(request_id, actor=request.user.actor, **_valid(s.ApproveGraceInput, request))
        return Response(status=204)


class GraceRequestRejectView(PlatformView):
    required_permissions = {"post": "platform.subscription.manage"}

    @extend_schema(request=s.ReasonSerializer, responses={204: None})
    def post(self, request, request_id):
        reason = _valid(s.ReasonSerializer, request)["reason"]
        billing.resolve_grace_request(request_id, actor=request.user.actor, extra_days=None, reason=reason)
        return Response(status=204)


class AuditListView(PlatformView):
    required_permissions = {"get": "platform.audit.view"}

    @extend_schema(responses={200: s.AuditSerializer(many=True)})
    def get(self, request):
        queryset = PlatformAuditLog.objects.order_by("-created_at", "-id")
        if tenant := request.query_params.get("tenant_id"):
            queryset = queryset.filter(tenant_id=tenant)  # un valor mal formado responde 400
        return Response(s.AuditSerializer(_page(request, queryset), many=True).data)
