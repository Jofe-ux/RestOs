import uuid

from rest_framework import authentication, exceptions
from rest_framework.authentication import CSRFCheck

from .security import check_identity_session


class IdentityPrincipal:
    is_authenticated = True

    def __init__(self, identity_id: uuid.UUID):
        self.identity_id = identity_id

    def __str__(self):
        return f"identity:{self.identity_id}"


class IdentitySessionAuthentication(authentication.BaseAuthentication):
    """Sesión del servidor con una identidad ya autenticada (con o sin tenant elegido). Exige CSRF."""

    def authenticate(self, request):
        session = request._request.session
        try:
            identity_id = uuid.UUID(str(session.get("identity_id")))
        except (ValueError, TypeError):
            return None
        if not check_identity_session(request._request):  # contraseña cambiada o cuenta deshabilitada
            session.flush()
            return None
        check = CSRFCheck(lambda r: None)
        check.process_request(request)
        reason = check.process_view(request, None, (), {})
        if reason:
            raise exceptions.PermissionDenied(f"CSRF Failed: {reason}")
        return IdentityPrincipal(identity_id), None

    def authenticate_header(self, request):
        return "Session"
