"""API de roles y asignaciones."""
from drf_spectacular.utils import extend_schema
from rest_framework import exceptions, serializers
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core import roles
from apps.core.access import request_access
from apps.core.catalog import module_of
from apps.core.models import Membership, MembershipBranchRole, Permission, Role, RolePermission


class PermissionSerializer(serializers.Serializer):
    code = serializers.CharField()
    module = serializers.CharField()
    grantable = serializers.BooleanField()


class RoleSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    name = serializers.CharField()
    base_code = serializers.CharField()
    is_locked = serializers.BooleanField()
    is_system = serializers.BooleanField()
    permissions = serializers.ListField(child=serializers.CharField())


class RoleInput(serializers.Serializer):
    name = serializers.CharField(max_length=80)
    permissions = serializers.ListField(child=serializers.CharField(max_length=80), max_length=500)


class AssignmentSerializer(serializers.Serializer):
    branch_id = serializers.UUIDField()
    role_id = serializers.UUIDField()


class AssignmentsSerializer(serializers.Serializer):
    assignments = AssignmentSerializer(many=True)


def _serialize(queryset) -> list[dict]:
    granted: dict = {}
    for role_id, code in RolePermission.objects.values_list("role_id", "permission_id"):
        granted.setdefault(role_id, []).append(code)
    return [
        {"id": r.pk, "name": r.name, "base_code": r.base_code, "is_locked": r.is_locked, "is_system": r.is_system,
         "permissions": sorted(granted.get(r.pk, []))}
        for r in queryset
    ]


def _found(model, pk):
    obj = model.objects.filter(pk=pk).first()
    if obj is None:
        raise exceptions.NotFound()
    return obj


def _input(request):
    data = RoleInput(data=request.data)
    data.is_valid(raise_exception=True)
    return {"name": data.validated_data["name"], "permissions": set(data.validated_data["permissions"])}


class PermissionListView(APIView):
    required_permissions = {"get": "core.role.view"}

    @extend_schema(responses={200: PermissionSerializer(many=True)})
    def get(self, request):
        own = request_access(request).permissions
        data = [{"code": c, "module": module_of(c), "grantable": c in own}
                for c in Permission.objects.order_by("code").values_list("code", flat=True)]
        return Response(PermissionSerializer(data, many=True).data)


class RoleListView(APIView):
    required_permissions = {"get": "core.role.view", "post": "core.role.manage"}
    op_classes = {"post": "admin"}

    @extend_schema(responses={200: RoleSerializer(many=True)})
    def get(self, request):
        return Response(RoleSerializer(_serialize(Role.objects.order_by("name")), many=True).data)

    @extend_schema(request=RoleInput, responses={201: RoleSerializer})
    def post(self, request):
        role = roles.create_role(request_access(request), **_input(request))
        return Response(RoleSerializer(_serialize([role])[0]).data, status=201)


class RoleDetailView(APIView):
    required_permissions = {"put": "core.role.manage"}
    op_classes = {"put": "admin"}

    @extend_schema(request=RoleInput, responses={200: RoleSerializer})
    def put(self, request, role_id):
        role = _found(Role, role_id)
        role = roles.update_role(request_access(request), request.user.membership_id, role, **_input(request))
        return Response(RoleSerializer(_serialize([role])[0]).data)


class EmployeeRolesView(APIView):
    required_permissions = {"get": "core.user.view", "put": "core.user.manage_roles"}
    op_classes = {"put": "admin"}

    @extend_schema(responses={200: AssignmentsSerializer})
    def get(self, request, membership_id):
        member = _found(Membership, membership_id)
        rows = MembershipBranchRole.objects.filter(membership=member)
        visible = request_access(request).branch_ids
        if visible is not None:
            rows = rows.filter(branch_id__in=visible)
        data = {"assignments": [{"branch_id": r.branch_id, "role_id": r.role_id} for r in rows]}
        return Response(AssignmentsSerializer(data).data)

    @extend_schema(request=AssignmentsSerializer, responses={204: None})
    def put(self, request, membership_id):
        member = _found(Membership, membership_id)
        data = AssignmentsSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        pairs = [(a["branch_id"], a["role_id"]) for a in data.validated_data["assignments"]]
        roles.set_assignments(request_access(request), request.user.membership_id, member, pairs)
        return Response(status=204)
