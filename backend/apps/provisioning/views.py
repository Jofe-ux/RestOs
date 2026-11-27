from django.contrib.auth.hashers import make_password
from drf_spectacular.utils import extend_schema
from rest_framework import exceptions, serializers, status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core import staff
from apps.core.access import request_access
from apps.core.catalog import ROLES
from apps.core.models import Branch, Membership
from apps.identity.services import MIN_PASSWORD_LENGTH
from apps.identity.throttles import LoginThrottle

from . import accounts, services

INVALID = {"code": "invalid_invitation", "message": "La invitación no es válida o ya venció."}


class AcceptSerializer(serializers.Serializer):
    token = serializers.CharField(max_length=128)
    password = serializers.CharField(min_length=MIN_PASSWORD_LENGTH, max_length=256, trim_whitespace=False)


class AcceptInvitationView(APIView):
    """Canje público de una invitación de un solo uso. La respuesta no revela si la cuenta ya existía."""

    subscription_exempt = True
    sessionless = True
    authentication_classes: list = []
    permission_classes = [AllowAny]
    throttle_classes = [LoginThrottle]

    @extend_schema(request=AcceptSerializer, responses={204: None})
    def post(self, request):
        data = AcceptSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        # El hash se calcula SIEMPRE antes de consultar el token: mismo coste exista o no.
        password_hash = make_password(data.validated_data["password"])
        if not services.accept_invitation(data.validated_data["token"], password_hash):
            return Response(INVALID, status=status.HTTP_400_BAD_REQUEST)
        return Response(status=status.HTTP_204_NO_CONTENT)


class ForgotSerializer(serializers.Serializer):
    email = serializers.EmailField(max_length=254)


class ForgotPasswordView(APIView):
    """Responde siempre igual, exista o no la cuenta."""

    subscription_exempt = True
    sessionless = True
    authentication_classes: list = []
    permission_classes = [AllowAny]
    throttle_classes = [LoginThrottle]

    @extend_schema(request=ForgotSerializer, responses={204: None})
    def post(self, request):
        data = ForgotSerializer(data=request.data)
        if data.is_valid():
            accounts.request_recovery(data.validated_data["email"])
        return Response(status=status.HTTP_204_NO_CONTENT)


class ResetPasswordView(APIView):
    subscription_exempt = True
    sessionless = True
    authentication_classes: list = []
    permission_classes = [AllowAny]
    throttle_classes = [LoginThrottle]

    @extend_schema(request=AcceptSerializer, responses={204: None})
    def post(self, request):
        data = AcceptSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        password_hash = make_password(data.validated_data["password"])
        if not accounts.reset_password(data.validated_data["token"], password_hash):
            body = {"code": "invalid_recovery", "message": "El enlace no es válido o ya venció."}
            return Response(body, status=status.HTTP_400_BAD_REQUEST)
        request._request.session.flush()
        return Response(status=status.HTTP_204_NO_CONTENT)


# ------------------------------------------------------------------ invitaciones de personal
class StaffInvitationSerializer(serializers.Serializer):
    full_name = serializers.CharField(max_length=160)
    email = serializers.EmailField(max_length=254)
    role = serializers.ChoiceField(choices=list(ROLES))
    branch_id = serializers.UUIDField()


class StaffInvitationResultSerializer(serializers.Serializer):
    id = serializers.UUIDField()


class StaffInvitationView(APIView):
    required_permissions = {"post": "core.user.create"}
    op_classes = {"post": "admin"}

    @extend_schema(request=StaffInvitationSerializer, responses={201: StaffInvitationResultSerializer})
    def post(self, request):
        data = StaffInvitationSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        values = data.validated_data
        branch = Branch.objects.filter(pk=values["branch_id"]).first()
        if branch is None:
            raise exceptions.NotFound()
        try:
            member = staff.invite_member(
                request_access(request), full_name=values["full_name"].strip(), email=values["email"],
                role_code=values["role"], branch=branch,
            )
        except staff.AlreadyMember:
            body = {"code": "already_member", "message": "Esa persona ya está en el restaurante."}
            return Response(body, status=status.HTTP_409_CONFLICT)
        accounts.send_staff_invitation(member.pk)
        return Response({"id": str(member.pk)}, status=status.HTTP_201_CREATED)


class StaffInvitationResendView(APIView):
    required_permissions = {"post": "core.user.create"}
    op_classes = {"post": "admin"}

    @extend_schema(request=None, responses={204: None})
    def post(self, request, membership_id):
        member = Membership.objects.filter(pk=membership_id).first()
        if member is None:
            raise exceptions.NotFound()
        staff.ensure_can_invite(request_access(request), member)
        if not accounts.send_staff_invitation(member.pk):
            body = {"code": "not_pending", "message": "Esa persona no tiene una invitación pendiente."}
            return Response(body, status=status.HTTP_409_CONFLICT)
        return Response(status=status.HTTP_204_NO_CONTENT)
