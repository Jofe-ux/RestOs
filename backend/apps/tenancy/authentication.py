from rest_framework import authentication, exceptions
from rest_framework.authentication import CSRFCheck


class TenantPrincipal:
    """Representa a una membresía autenticada dentro de un tenant (no a una identidad global)."""

    is_authenticated = True

    def __init__(self, ctx):
        self.tenant_id = ctx.tenant_id
        self.membership_id = ctx.membership_id

    def __str__(self):
        return f"membership:{self.membership_id}"


class TenantSessionAuthentication(authentication.BaseAuthentication):
    """Autenticación por sesión del servidor. El middleware ya validó y fijó el contexto."""

    def authenticate(self, request):
        ctx = getattr(request._request, "tenant_ctx", None)
        if ctx is None:
            return None
        self._enforce_csrf(request)
        return TenantPrincipal(ctx), None

    def authenticate_header(self, request):
        return "Session"

    def _enforce_csrf(self, request):
        check = CSRFCheck(lambda r: None)
        check.process_request(request)
        reason = check.process_view(request, None, (), {})
        if reason:
            raise exceptions.PermissionDenied(f"CSRF Failed: {reason}")
