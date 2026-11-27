from django.urls import path

from . import views

urlpatterns = [
    path("auth/csrf/", views.CsrfView.as_view(), name="auth-csrf"),
    path("auth/login/", views.LoginView.as_view(), name="auth-login"),
    path("auth/select/", views.SelectView.as_view(), name="auth-select"),
    path("auth/session/", views.SessionView.as_view(), name="auth-session"),
    path("auth/logout/", views.LogoutView.as_view(), name="auth-logout"),
]
