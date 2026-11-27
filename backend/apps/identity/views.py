from django.utils.decorators import method_decorator
from django.views.decorators.csrf import ensure_csrf_cookie
from drf_spectacular.utils import extend_schema
from rest_framework import serializers, status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.tenancy.authentication import TenantSessionAuthentication

from . import security, services
from .authentication import IdentitySessionAuthentication
from .throttles import LoginThrottle

INVALID = {"code": "invalid_credentials", "message": "Credenciales no válidas."}
MFA_ERRORS = {
    "mfa_required": {"code": "mfa_required", "message": "Se requiere verificación en dos pasos."},
    "mfa_invalid": {"code": "mfa_invalid", "message": "El código no es válido."},
}


class LoginSerializer(serializers.Serializer):
    email = serializers.EmailField(max_length=254)
    password = serializers.CharField(max_length=256, trim_whitespace=False)
    code = serializers.CharField(max_length=20, required=False, allow_blank=True, default="")


class CodeSerializer(serializers.Serializer):
    code = serializers.CharField(max_length=20)


class DisableMfaSerializer(serializers.Serializer):
    password = serializers.CharField(max_length=256, trim_whitespace=False)
    code = serializers.CharField(max_length=20)


class MfaStatusSerializer(serializers.Serializer):
    enabled = serializers.BooleanField()
    recovery_left = serializers.IntegerField()


class MfaSetupSerializer(serializers.Serializer):
    secret = serializers.CharField()
    uri = serializers.CharField()


class RecoveryCodesSerializer(serializers.Serializer):
    recovery_codes = serializers.ListField(child=serializers.CharField())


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
        result = services.authenticate(
            data.validated_data["email"], data.validated_data["password"], data.validated_data["code"]
        )
        if not result.ok:
            body = MFA_ERRORS.get(result.code, INVALID)
            return Response(body, status=status.HTTP_401_UNAUTHORIZED)
        session = request._request.session
        session.flush()  # sesión nueva: evita la fijación de sesión
        session["identity_id"] = str(result.identity_id)
        session["session_version"] = result.session_version
        session["mfa"] = result.mfa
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
        carried = {key: session.get(key) for key in ("session_version", "mfa")}
        session.flush()
        session.update(carried)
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


class _MfaView(APIView):
    """Gestión del propio segundo factor. No usa la transacción del restaurante: sus fallos deben guardarse."""

    subscription_exempt = True
    sessionless = True
    authentication_classes = [IdentitySessionAuthentication]
    permission_classes = [IsAuthenticated]


class MfaView(_MfaView):
    @extend_schema(responses={200: MfaStatusSerializer})
    def get(self, request):
        details = security.get(request.user.identity_id)
        return Response({"enabled": details.mfa_enabled, "recovery_left": details.recovery_left})


class MfaSetupView(_MfaView):
    @extend_schema(request=None, responses={200: MfaSetupSerializer})
    def post(self, request):
        started = security.start_enrollment(request.user.identity_id)
        if started is None:
            return Response({"code": "mfa_already_enabled", "message": "Ya está activado."}, status=409)
        return Response({"secret": started[0], "uri": started[1]})


class MfaConfirmView(_MfaView):
    throttle_classes = [LoginThrottle]

    @extend_schema(request=CodeSerializer, responses={200: RecoveryCodesSerializer})
    def post(self, request):
        data = CodeSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        codes = security.confirm_enrollment(request.user.identity_id, data.validated_data["code"])
        if codes is None:
            return Response(MFA_ERRORS["mfa_invalid"], status=status.HTTP_400_BAD_REQUEST)
        request._request.session["mfa"] = True  # acaba de demostrar el segundo factor
        return Response({"recovery_codes": codes})


class MfaRecoveryCodesView(_MfaView):
    throttle_classes = [LoginThrottle]

    @extend_schema(request=CodeSerializer, responses={200: RecoveryCodesSerializer})
    def post(self, request):
        data = CodeSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        codes = security.regenerate_codes(request.user.identity_id, data.validated_data["code"])
        if codes is None:
            return Response(MFA_ERRORS["mfa_invalid"], status=status.HTTP_400_BAD_REQUEST)
        return Response({"recovery_codes": codes})


class MfaDisableView(_MfaView):
    throttle_classes = [LoginThrottle]

    @extend_schema(request=DisableMfaSerializer, responses={204: None})
    def post(self, request):
        data = DisableMfaSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        if not security.disable(request.user.identity_id, **data.validated_data):
            return Response(INVALID, status=status.HTTP_400_BAD_REQUEST)
        request._request.session["mfa"] = False
        return Response(status=status.HTTP_204_NO_CONTENT)
