from django.urls import path

from . import views

urlpatterns = [
    path("auth/invitations/accept/", views.AcceptInvitationView.as_view(), name="auth-invitation-accept"),
]
