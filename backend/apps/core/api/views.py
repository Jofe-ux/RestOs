from drf_spectacular.utils import extend_schema
from rest_framework import mixins, viewsets
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.billing.access import current_state, enabled_modules, enforce_limit
from apps.core.access import mfa_enrollment_required, request_access
from apps.core.models import Branch, Membership

from .serializers import BranchSerializer, CurrentMemberSerializer


class BranchViewSet(
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    mixins.CreateModelMixin,
    viewsets.GenericViewSet,
):
    """Sucursales del tenant de la sesión. El identificador de otro tenant responde 404 (no 403)."""

    serializer_class = BranchSerializer
    op_classes = {"create": "admin"}  # configurar sucursales (RN-SUB-6)
    # Cualquier miembro lista SUS sucursales (RB-1); crear exige permiso.
    required_permissions = {"list": "", "retrieve": "", "create": "core.branch.create"}

    def perform_create(self, serializer):
        enforce_limit("max_branches", lambda: Branch.objects.filter(is_active=True).count())  # RN-SUB-14
        serializer.save()

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):  # generación del esquema OpenAPI
            return Branch.unscoped.none()
        queryset = Branch.objects.order_by("code")
        visible = request_access(self.request).branch_ids
        return queryset if visible is None else queryset.filter(id__in=visible)


class MeView(APIView):
    """Lo que el frontend necesita saber de la membresía activa. La autorización la hace cada endpoint."""

    subscription_exempt = True  # debe poder leerse también con la cuenta suspendida, para explicarlo
    required_permissions = {"get": ""}

    @extend_schema(responses={200: CurrentMemberSerializer})
    def get(self, request):
        access = request_access(request)
        membership = Membership.objects.get(pk=request.user.membership_id)
        branches = Branch.objects.order_by("code")
        if access.branch_ids is not None:
            branches = branches.filter(id__in=access.branch_ids)
        data = {
            "membership_id": membership.pk,
            "display_name": membership.display_name,
            "roles": sorted(access.role_codes),
            "permissions": sorted(access.permissions),
            "modules": sorted(enabled_modules()),
            "branch_id": access.branch_id,
            "branches": branches,
            "subscription_status": current_state().status,
            "mfa_enrollment_required": mfa_enrollment_required(request, access),
        }
        return Response(CurrentMemberSerializer(data).data)
