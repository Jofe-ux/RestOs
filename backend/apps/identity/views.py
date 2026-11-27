from django.utils.decorators import method_decorator
from django.views.decorators.csrf import ensure_csrf_cookie
from drf_spectacular.utils import extend_schema
from rest_framework import serializers, status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.tenancy.authentication import TenantSessionAuthentication

from . import services
from .authentication import IdentitySessionAuthentication
from .throttles import LoginThrottle

INVALID = {"code": "invalid_credentials", "message": "Credenciales no válidas."}


class LoginSerializer(serializers.Serializer):
    email = serializers.EmailField(max_length=254)
    password = serializers.CharField(max_length=256, trim_whitespace=False)


class SelectSerializer(serializers.Serializer):
    membership_id = serializers.UUIDField()


class MembershipOptionSerializer(serializers.Serializer):
    membership_id = serializers.UUIDField()
    tenant_id = serializers.UUIDField()
    name = serializers.CharField()


class LoginResponseSerializer(serializers.Serializer):
    memberships = MembershipOptionSerializer(many=True)


class SelectResponseSerializer(serializers.Serializer):
    tenant_id = serializers.UUIDField()
    membership_id = serializers.UUIDField()


class CsrfView(APIView):
    """Entrega la cookie CSRF al cliente (el frontend la devuelve en la cabecera X-CSRFToken)."""

    subscription_exempt = True
    authentication_classes: list = []
    permission_classes = [AllowAny]

    @method_decorator(ensure_csrf_cookie)
    @extend_schema(request=None, responses={204: None})
    def get(self, request):
        return Response(status=status.HTTP_204_NO_CONTENT)


class LoginView(APIView):
    subscription_exempt = True
    sessionless = True
    authentication_classes: list = []
    permission_classes = [AllowAny]
    throttle_classes = [LoginThrottle]

    @extend_schema(request=LoginSerializer, responses={200: LoginResponseSerializer})
    def post(self, request):
        data = LoginSerializer(data=request.data)
        if not data.is_valid():
            return Response(INVALID, status=status.HTTP_401_UNAUTHORIZED)
        result = services.authenticate(data.validated_data["email"], data.validated_data["password"])
        if not result.ok:
            if result.code == "mfa_required":
                body = {"code": "mfa_required", "message": "Se requiere verificación en dos pasos."}
            else:
                body = INVALID
            return Response(body, status=status.HTTP_401_UNAUTHORIZED)
        session = request._request.session
        session.flush()  # sesión nueva: evita la fijación de sesión
        session["identity_id"] = str(result.identity_id)
        return Response({"memberships": services.list_memberships(result.identity_id)})


class SelectView(APIView):
    subscription_exempt = True
    authentication_classes = [IdentitySessionAuthentication]
    permission_classes = [IsAuthenticated]

    @extend_schema(request=SelectSerializer, responses={200: SelectResponseSerializer})
    def post(self, request):
        data = SelectSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        identity_id = request.user.identity_id
        membership_id = data.validated_data["membership_id"]
        tenant_id = services.resolve_membership(identity_id, membership_id)
        if tenant_id is None:
            return Response(
                {"code": "membership_unavailable", "message": "Restaurante no disponible."},
                status=status.HTTP_403_FORBIDDEN,
            )
        session = request._request.session
        session.flush()
        session["identity_id"] = str(identity_id)
        session["tenant_id"] = str(tenant_id)
        session["membership_id"] = str(membership_id)
        return Response({"tenant_id": str(tenant_id), "membership_id": str(membership_id)})


class SessionStateSerializer(serializers.Serializer):
    authenticated = serializers.BooleanField()
    via = serializers.CharField(allow_null=True)
    memberships = MembershipOptionSerializer(many=True)
    current = MembershipOptionSerializer(allow_null=True)


class SessionView(APIView):
    """Estado de la sesión para el frontend: quién ha entrado y qué restaurante está elegido."""

    subscription_exempt = True
    authentication_classes = [IdentitySessionAuthentication]
    permission_classes = [AllowAny]

    @extend_schema(responses={200: SessionStateSerializer})
    def get(self, request):
        context = getattr(request._request, "tenant_ctx", None)
        if request.user is None:
            if context is not None and request._request.session.get("device_id"):  # sesión abierta con PIN
                current = {
                    "membership_id": str(context.membership_id),
                    "tenant_id": str(context.tenant_id),
                    "name": services.current_tenant_name(),
                }
                return Response({"authenticated": True, "via": "pin", "memberships": [current], "current": current})
            return Response({"authenticated": False, "via": None, "memberships": [], "current": None})
        memberships = services.list_memberships(request.user.identity_id)
        selected = request._request.session.get("membership_id")
        current = next((m for m in memberships if m["membership_id"] == selected), None)
        return Response({"authenticated": True, "via": "password", "memberships": memberships, "current": current})


class LogoutView(APIView):
    subscription_exempt = True
    # también cierra una sesión abierta con PIN, que no tiene identidad
    authentication_classes = [IdentitySessionAuthentication, TenantSessionAuthentication]
    permission_classes = [IsAuthenticated]

    @extend_schema(request=None, responses={204: None})
    def post(self, request):
        request._request.session.flush()
        return Response(status=status.HTTP_204_NO_CONTENT)
