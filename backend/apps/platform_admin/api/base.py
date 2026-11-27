"""Base de la API de plataforma: sesión propia, CSRF y permiso declarado por método (denegar por defecto)."""
from __future__ import annotations

import uuid

from django.core.exceptions import ObjectDoesNotExist
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import IntegrityError
from rest_framework import authentication, exceptions
from rest_framework.authentication import CSRFCheck
from rest_framework.permissions import BasePermission
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.billing.services import BillingError
from apps.provisioning.services import ProvisioningError

from .. import services
from ..permissions import ROLE_PERMISSIONS

SESSION_USER = "platform_user_id"
SESSION_VERSION = "platform_session_version"


def enforce_csrf(request) -> None:
    check = CSRFCheck(lambda r: None)
    check.process_request(request)
    reason = check.process_view(request, None, (), {})
    if reason:
        raise exceptions.PermissionDenied(f"CSRF Failed: {reason}")


class PlatformPrincipal:
    is_authenticated = True

    def __init__(self, user):
        self.user_id, self.email, self.role = user.pk, user.email, user.role
        self.permissions = ROLE_PERMISSIONS.get(user.role, frozenset())
        self.actor = f"platform:{user.email}"

    def __str__(self):
        return self.actor


class PlatformSessionAuthentication(authentication.BaseAuthentication):
    """La sesión se revalida en cada petición: un usuario desactivado pierde el acceso de inmediato."""

    def authenticate(self, request):
        session = request._request.session
        try:
            user_id = uuid.UUID(str(session.get(SESSION_USER)))
        except (ValueError, TypeError):
            return None
        user = services.active_user(user_id, session.get(SESSION_VERSION) or 0)
        if user is None:
            session.flush()
            return None
        enforce_csrf(request)
        return PlatformPrincipal(user), None

    def authenticate_header(self, request):
        return "Session"


class HasPlatformPermission(BasePermission):
    message = "No tienes permiso para esta operación."

    def has_permission(self, request, view):
        if not isinstance(request.user, PlatformPrincipal):
            return False
        required = view.required_permissions.get(request.method.lower())
        if required == "":  # explícitamente: basta con estar autenticado
            return True
        return required is not None and required in request.user.permissions


class PlatformView(APIView):
    """``required_permissions = {"get": "platform.x.view"}``. Un método sin declarar se deniega."""

    subscription_exempt = True  # no es una operación de un restaurante
    authentication_classes = [PlatformSessionAuthentication]
    permission_classes = [HasPlatformPermission]
    required_permissions: dict[str, str] = {}

    def handle_exception(self, exc):
        if isinstance(exc, (BillingError, ProvisioningError)):
            return Response({"code": exc.code, "message": str(exc)}, status=409)
        if isinstance(exc, ObjectDoesNotExist):
            return Response({"code": "not_found", "message": "No existe."}, status=404)
        if isinstance(exc, DjangoValidationError):
            return Response({"code": "invalid", "message": "; ".join(exc.messages)}, status=400)
        if isinstance(exc, IntegrityError):
            return Response({"code": "conflict", "message": "Los datos chocan con un registro existente."}, status=409)
        return super().handle_exception(exc)
