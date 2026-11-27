"""Lo que el restaurante hace con su suscripción: consultarla, reportar un pago y pedir más gracia."""
from decimal import Decimal

from django.db import connection
from drf_spectacular.utils import extend_schema
from rest_framework import serializers
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.audit.services import record, register_auditable

register_auditable("PaymentReport", {"amount", "currency", "paid_on", "reference"})


class ReportSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    created_at = serializers.DateTimeField()
    amount = serializers.DecimalField(max_digits=12, decimal_places=2)
    currency = serializers.CharField()
    paid_on = serializers.DateField()
    reference = serializers.CharField()
    status = serializers.CharField()
    resolution_note = serializers.CharField(allow_blank=True)


class ExtensionSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    created_at = serializers.DateTimeField()
    reason = serializers.CharField()
    status = serializers.CharField()
    extra_days = serializers.IntegerField()


class OwnSubscriptionSerializer(serializers.Serializer):
    status = serializers.CharField(allow_null=True)
    plan_name = serializers.CharField(allow_null=True)
    current_period_end = serializers.DateField(allow_null=True)
    grace_until = serializers.DateField(allow_null=True)
    payment_reports = ReportSerializer(many=True)
    grace_extensions = ExtensionSerializer(many=True)


class ReportInput(serializers.Serializer):
    amount = serializers.DecimalField(max_digits=12, decimal_places=2, min_value=Decimal("0.01"))
    currency = serializers.RegexField(r"^[A-Z]{3}$")
    paid_on = serializers.DateField()
    reference = serializers.CharField(max_length=120)


class GraceReasonInput(serializers.Serializer):
    reason = serializers.CharField(max_length=300, min_length=5)


class CreatedSerializer(serializers.Serializer):
    id = serializers.UUIDField()


def _rows(sql: str) -> list[dict]:
    with connection.cursor() as cursor:
        cursor.execute(sql)
        names = [c[0] for c in cursor.description]
        return [dict(zip(names, row, strict=True)) for row in cursor.fetchall()]


def subscription_snapshot() -> dict:
    """Suscripción del restaurante del contexto, con sus reportes y solicitudes (vistas filtradas)."""
    found = _rows("select status, plan_name, current_period_end, grace_until from tenant_subscription_view")
    data = found[0] if found else {"status": None, "plan_name": None, "current_period_end": None, "grace_until": None}
    data["payment_reports"] = _rows("select * from tenant_payment_reports_view order by created_at desc limit 50")
    data["grace_extensions"] = _rows("select * from tenant_grace_extensions_view order by created_at desc limit 20")
    return data


def _call(sql: str, params: list):
    with connection.cursor() as cursor:
        cursor.execute(sql, params)
        return cursor.fetchone()[0]


class SubscriptionView(APIView):
    required_permissions = {"get": "core.subscription.view"}

    @extend_schema(responses={200: OwnSubscriptionSerializer})
    def get(self, request):
        return Response(OwnSubscriptionSerializer(subscription_snapshot()).data)


class PaymentReportView(APIView):
    required_permissions = {"post": "core.subscription.view"}
    op_classes = {"post": "settle"}  # reportar un pago se permite con la cuenta restringida (RN-SUB-6)

    @extend_schema(request=ReportInput, responses={201: CreatedSerializer})
    def post(self, request):
        data = ReportInput(data=request.data)
        data.is_valid(raise_exception=True)
        v = data.validated_data
        created = _call(
            "select billing.report_payment(%s, %s, %s, %s)",
            [v["amount"], v["currency"], v["paid_on"], v["reference"].strip()],
        )
        if created is None:
            body = {"code": "report_rejected", "message": "Ya existe un reporte pendiente con esa referencia, hay "
                    "demasiados pendientes o no hay una suscripción vigente."}
            return Response(body, status=409)
        record("billing.report_payment", "PaymentReport", created, after={k: str(v[k]) for k in v})
        return Response({"id": created}, status=201)


class GraceRequestView(APIView):
    required_permissions = {"post": "core.subscription.view"}
    op_classes = {"post": "settle"}

    @extend_schema(request=GraceReasonInput, responses={201: CreatedSerializer})
    def post(self, request):
        data = GraceReasonInput(data=request.data)
        data.is_valid(raise_exception=True)
        created = _call("select billing.request_grace_extension(%s)", [data.validated_data["reason"]])
        if created is None:
            body = {"code": "request_rejected", "message": "Ya hay una solicitud pendiente o la suscripción no la admite."}
            return Response(body, status=409)
        record("billing.request_grace_extension", "GraceExtension", created, reason=data.validated_data["reason"])
        return Response({"id": created}, status=201)
