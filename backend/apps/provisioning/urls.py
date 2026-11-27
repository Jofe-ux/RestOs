from django.urls import path

from . import views

urlpatterns = [
    path("auth/password/forgot/", views.ForgotPasswordView.as_view(), name="auth-password-forgot"),
    path("auth/password/reset/", views.ResetPasswordView.as_view(), name="auth-password-reset"),
    path("employees/invitations/", views.StaffInvitationView.as_view(), name="staff-invitation"),
    path("employees/<uuid:membership_id>/invitation/", views.StaffInvitationResendView.as_view(), name="staff-invitation-resend"),
    path("auth/invitations/accept/", views.AcceptInvitationView.as_view(), name="auth-invitation-accept"),
]
