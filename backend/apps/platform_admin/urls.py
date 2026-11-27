from django.urls import path

from .api import views as v

P = "platform/"
SUB = P + "subscriptions/<uuid:subscription_id>/"
TENANT = P + "tenants/<uuid:tenant_id>/"

urlpatterns = [
    path(P + "auth/login/", v.LoginView.as_view(), name="platform-login"),
    path(P + "auth/logout/", v.LogoutView.as_view(), name="platform-logout"),
    path(P + "auth/me/", v.MeView.as_view(), name="platform-me"),
    path(P + "tenants/", v.TenantListView.as_view(), name="platform-tenants"),
    path(TENANT, v.TenantDetailView.as_view(), name="platform-tenant"),
    path(TENANT + "invitation/", v.TenantInvitationView.as_view(), name="platform-tenant-invitation"),
    path(TENANT + "modules/<slug:code>/", v.TenantModuleView.as_view(), name="platform-tenant-module"),
    path(TENANT + "limits/", v.TenantLimitsView.as_view(), name="platform-tenant-limits"),
    path(P + "modules/", v.ModuleListView.as_view(), name="platform-modules"),
    path(P + "plans/", v.PlanListView.as_view(), name="platform-plans"),
    path(P + "plans/<uuid:plan_id>/", v.PlanDetailView.as_view(), name="platform-plan"),
    path(P + "plans/<uuid:plan_id>/prices/", v.PlanPriceView.as_view(), name="platform-plan-prices"),
    path(P + "subscriptions/", v.SubscriptionListView.as_view(), name="platform-subscriptions"),
    path(SUB, v.SubscriptionDetailView.as_view(), name="platform-subscription"),
    path(SUB + "payments/", v.PaymentListView.as_view(), name="platform-payments"),
    path(SUB + "suspend/", v.SubscriptionActionView.as_view(action="suspend"), name="platform-suspend"),
    path(SUB + "reactivate/", v.SubscriptionActionView.as_view(action="reactivate"), name="platform-reactivate"),
    path(SUB + "cancel/", v.SubscriptionActionView.as_view(action="cancel"), name="platform-cancel"),
    path(SUB + "change-plan/", v.ChangePlanView.as_view(), name="platform-change-plan"),
    path(SUB + "grace-extension/", v.GraceExtensionView.as_view(), name="platform-grace-extension"),
    path(P + "payments/<uuid:payment_id>/void/", v.PaymentVoidView.as_view(), name="platform-payment-void"),
    path(P + "billing-policies/", v.PolicyListView.as_view(), name="platform-policies"),
    path(P + "billing-policies/<uuid:policy_id>/", v.PolicyDetailView.as_view(), name="platform-policy"),
    path(P + "identities/reset-second-factor/", v.IdentitySecondFactorView.as_view(), name="platform-reset-mfa"),
    path(P + "payment-reports/", v.PaymentReportListView.as_view(), name="platform-reports"),
    path(P + "payment-reports/<uuid:report_id>/verify/", v.PaymentReportVerifyView.as_view(), name="platform-report-verify"),
    path(P + "payment-reports/<uuid:report_id>/reject/", v.PaymentReportRejectView.as_view(), name="platform-report-reject"),
    path(P + "grace-requests/", v.GraceRequestListView.as_view(), name="platform-grace-requests"),
    path(P + "grace-requests/<uuid:request_id>/approve/", v.GraceRequestApproveView.as_view(), name="platform-grace-approve"),
    path(P + "grace-requests/<uuid:request_id>/reject/", v.GraceRequestRejectView.as_view(), name="platform-grace-reject"),
    path(P + "audit/", v.AuditListView.as_view(), name="platform-audit"),
]
