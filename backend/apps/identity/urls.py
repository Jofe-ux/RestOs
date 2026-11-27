from django.urls import path

from . import views

urlpatterns = [
    path("auth/csrf/", views.CsrfView.as_view(), name="auth-csrf"),
    path("auth/login/", views.LoginView.as_view(), name="auth-login"),
    path("auth/select/", views.SelectView.as_view(), name="auth-select"),
    path("auth/session/", views.SessionView.as_view(), name="auth-session"),
    path("auth/mfa/", views.MfaView.as_view(), name="auth-mfa"),
    path("auth/mfa/setup/", views.MfaSetupView.as_view(), name="auth-mfa-setup"),
    path("auth/mfa/confirm/", views.MfaConfirmView.as_view(), name="auth-mfa-confirm"),
    path("auth/mfa/recovery-codes/", views.MfaRecoveryCodesView.as_view(), name="auth-mfa-recovery"),
    path("auth/mfa/disable/", views.MfaDisableView.as_view(), name="auth-mfa-disable"),
    path("auth/logout/", views.LogoutView.as_view(), name="auth-logout"),
]
