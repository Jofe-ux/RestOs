from rest_framework import mixins, viewsets

from apps.core.models import Branch

from .serializers import BranchSerializer


class BranchViewSet(
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    mixins.CreateModelMixin,
    viewsets.GenericViewSet,
):
    """Sucursales del tenant de la sesión. El identificador de otro tenant responde 404 (no 403)."""

    serializer_class = BranchSerializer

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):  # generación del esquema OpenAPI
            return Branch.unscoped.none()
        return Branch.objects.order_by("code")
