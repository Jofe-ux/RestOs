from django.core.cache import cache
from django.db import connections
from drf_spectacular.utils import extend_schema
from rest_framework.response import Response
from rest_framework.views import APIView

from .permissions import AllowPublic


class LiveView(APIView):
    subscription_exempt = True  # salud: no es una operacion del negocio
    authentication_classes = []
    permission_classes = [AllowPublic]

    @extend_schema(responses={200: dict}, summary="El proceso está vivo")
    def get(self, request):
        return Response({"status": "live"})


class ReadyView(APIView):
    subscription_exempt = True
    authentication_classes = []
    permission_classes = [AllowPublic]

    @extend_schema(responses={200: dict, 503: dict}, summary="Base de datos y Redis disponibles")
    def get(self, request):
        checks = {}
        try:
            with connections["default"].cursor() as cursor:
                cursor.execute("select 1")
            checks["database"] = "ok"
        except Exception:  # noqa: BLE001
            checks["database"] = "error"
        try:
            cache.set("health", "1", 5)
            checks["redis"] = "ok" if cache.get("health") == "1" else "error"
        except Exception:  # noqa: BLE001
            checks["redis"] = "error"
        ok = all(v == "ok" for v in checks.values())
        return Response({"status": "ready" if ok else "degraded", **checks}, status=200 if ok else 503)
