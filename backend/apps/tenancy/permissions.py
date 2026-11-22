from rest_framework.permissions import BasePermission

from .authentication import TenantPrincipal


class IsTenantMember(BasePermission):
    """Exige una membresía autenticada con contexto de tenant. Denegar por defecto."""

    message = "Se requiere una sesión de restaurante."

    def has_permission(self, request, view):
        return isinstance(request.user, TenantPrincipal)


class AllowPublic(BasePermission):
    def has_permission(self, request, view):
        return True
