from django.contrib.auth.hashers import make_password
from drf_spectacular.utils import extend_schema
from rest_framework import serializers, status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.identity.services import MIN_PASSWORD_LENGTH
from apps.identity.throttles import LoginThrottle

from . import services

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
