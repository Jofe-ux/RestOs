"""Notificaciones y exportación de datos."""
from django.db.models import Q
from django.utils import timezone
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema
from rest_framework import exceptions, serializers
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.audit.services import record
from apps.core import export
from apps.core.access import request_access
from apps.core.models import Notification, NotificationRead


class NotificationSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    created_at = serializers.DateTimeField()
    kind = serializers.CharField()
    title = serializers.CharField()
    body = serializers.CharField(allow_blank=True)
    severity = serializers.CharField()
    read = serializers.BooleanField()


class NotificationListSerializer(serializers.Serializer):
    unread = serializers.IntegerField()
    notifications = NotificationSerializer(many=True)


def _visible(request):
    access = request_access(request)
    queryset = Notification.objects.filter(Q(required_permission="") | Q(required_permission__in=access.permissions))
    if access.branch_ids is not None:
        queryset = queryset.filter(Q(branch_id__isnull=True) | Q(branch_id__in=access.branch_ids))
    return queryset


class NotificationListView(APIView):
    required_permissions = {"get": "core.notification.view"}

    @extend_schema(responses={200: NotificationListSerializer})
    def get(self, request):
        queryset = _visible(request)
        mine = NotificationRead.objects.filter(membership_id=request.user.membership_id)
        read = set(mine.values_list("notification_id", flat=True))
        items = list(queryset.order_by("-created_at", "-pk")[:50])
        for item in items:
            item.read = item.pk in read
        data = {"unread": queryset.exclude(pk__in=read).count(), "notifications": items}
        return Response(NotificationListSerializer(data).data)


class NotificationReadView(APIView):
    required_permissions = {"post": "core.notification.view"}
    op_classes = {"post": "read"}  # marcar como leída no es una operación del negocio

    @extend_schema(request=None, responses={204: None})
    def post(self, request, notification_id):
        item = _visible(request).filter(pk=notification_id).first()
        if item is None:
            raise exceptions.NotFound()
        NotificationRead.objects.get_or_create(notification=item, membership_id=request.user.membership_id)
        return Response(status=204)


class ExportView(APIView):
    required_permissions = {"get": "core.data.export"}
    op_classes = {"get": "export"}

    @extend_schema(responses={200: OpenApiTypes.OBJECT})
    def get(self, request):
        include = request.query_params.get("include_personal") == "1"
        reason = request.query_params.get("reason", "").strip()
        if include:
            if "core.data.export_personal" not in request_access(request).permissions:
                raise exceptions.PermissionDenied("No puedes exportar datos personales sin enmascarar.")
            if len(reason) < 10:
                raise serializers.ValidationError({"reason": ["Explica el motivo (al menos 10 caracteres)."]})
        data = export.build(include)
        record("data.export", "Export", "", reason=reason, after={"personal_data": include})
        response = Response(data)
        stamp = timezone.now().strftime("%Y%m%d-%H%M")
        response["Content-Disposition"] = f'attachment; filename="restoos-{data["restaurant"]["slug"]}-{stamp}.json"'
        return response
