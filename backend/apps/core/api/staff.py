"""Personal, terminales y acceso por PIN."""
from django.conf import settings
from django.utils import timezone
from drf_spectacular.utils import extend_schema
from rest_framework import exceptions, serializers
from rest_framework.authentication import CSRFCheck
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.audit.services import record
from apps.core import pins, staff
from apps.core.access import request_access
from apps.core.models import Branch, Device, Membership, MembershipBranchRole, MembershipPin, Role
from apps.tenancy.context import tenant_context

TERMINAL_ERRORS = {
    "invalid_pin": (401, "PIN incorrecto."),
    "pin_locked": (423, "Demasiados intentos. Espera antes de volver a probar en esta terminal."),
    "pin_blocked": (423, "Tu PIN está bloqueado. Pide a un administrador que lo restablezca."),
    "terminal_locked": (423, "La terminal está bloqueada temporalmente."),
    "terminal_unknown": (403, "Este equipo no está vinculado como terminal."),
}


class EmployeeSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    display_name = serializers.CharField()
    status = serializers.CharField()
    roles = serializers.ListField(child=serializers.CharField())
    branch_ids = serializers.ListField(child=serializers.UUIDField())
    has_pin = serializers.BooleanField()
    pin_blocked = serializers.BooleanField()
    manageable = serializers.BooleanField()


class EmployeeListSerializer(serializers.Serializer):
    employees = EmployeeSerializer(many=True)
    assignable_roles = serializers.ListField(child=serializers.CharField())
    invitable_roles = serializers.ListField(child=serializers.CharField())


class EmployeeInput(serializers.Serializer):
    full_name = serializers.CharField(max_length=160)
    role = serializers.ChoiceField(choices=staff.STAFF_ROLES)
    branch_id = serializers.UUIDField()
    pin = serializers.CharField(max_length=pins.MAX_PIN)


class PinInput(serializers.Serializer):
    pin = serializers.CharField(max_length=pins.MAX_PIN)


class StatusInput(serializers.Serializer):
    active = serializers.BooleanField()


def _get(model, pk):
    found = model.objects.filter(pk=pk).first()
    if found is None:
        raise exceptions.NotFound()
    return found


def _set_pin(membership, pin: str) -> None:
    try:
        pins.set_pin(membership, pin)
    except pins.PinError as exc:
        raise serializers.ValidationError({"pin": [str(exc)]}) from exc


def _employees(access, memberships) -> list[dict]:
    memberships = list(memberships)
    assignments = {}
    for member_id, code, name, branch in MembershipBranchRole.objects.filter(
        membership__in=memberships
    ).values_list("membership_id", "role__base_code", "role__name", "branch_id"):
        assignments.setdefault(member_id, []).append((code or name, branch))
    credentials = dict(MembershipPin.objects.filter(membership__in=memberships).values_list("membership_id", "blocked_at"))
    allowed = set(staff.invitable_roles(access))
    if access.role_codes & {"PRO", "ADM"}:
        allowed |= set(Role.objects.filter(base_code="").values_list("name", flat=True))
    result = []
    for m in memberships:
        own = assignments.get(m.pk, [])
        reach = access.branch_ids is None or any(b in access.branch_ids for _, b in own)
        if not reach:
            continue
        result.append({
            "id": m.pk, "display_name": m.display_name, "status": m.status,
            "roles": sorted({c for c, _ in own}), "branch_ids": sorted({b for _, b in own}, key=str),
            "has_pin": m.pk in credentials, "pin_blocked": credentials.get(m.pk) is not None,
            "manageable": bool(own) and all(
                c in allowed and (access.branch_ids is None or b in access.branch_ids) for c, b in own
            ),
        })
    return result


class EmployeeListView(APIView):
    required_permissions = {"get": "core.user.view", "post": "core.user.create"}
    op_classes = {"post": "admin"}

    @extend_schema(responses={200: EmployeeListSerializer})
    def get(self, request):
        access = request_access(request)
        data = {
            "employees": _employees(access, Membership.objects.order_by("display_name", "pk")),
            "assignable_roles": list(staff.assignable_roles(access)),
            "invitable_roles": list(staff.invitable_roles(access)),
        }
        return Response(EmployeeListSerializer(data).data)

    @extend_schema(request=EmployeeInput, responses={201: EmployeeSerializer})
    def post(self, request):
        data = EmployeeInput(data=request.data)
        data.is_valid(raise_exception=True)
        access = request_access(request)
        branch = _get(Branch, data.validated_data["branch_id"])
        member = staff.create_employee(
            access, full_name=data.validated_data["full_name"].strip(),
            role_code=data.validated_data["role"], branch=branch,
        )
        _set_pin(member, data.validated_data["pin"])  # un PIN no válido revierte el alta completa
        return Response(EmployeeSerializer(_employees(access, [member])[0]).data, status=201)


class EmployeePinView(APIView):
    required_permissions = {"put": "core.user.create"}
    op_classes = {"put": "admin"}

    @extend_schema(request=PinInput, responses={204: None})
    def put(self, request, membership_id):
        data = PinInput(data=request.data)
        data.is_valid(raise_exception=True)
        member = _get(Membership, membership_id)
        if member.pk != request.user.membership_id:  # el propio PIN siempre se puede cambiar con permiso
            staff.ensure_can_manage(request_access(request), member)
        _set_pin(member, data.validated_data["pin"])
        return Response(status=204)


class EmployeeStatusView(APIView):
    required_permissions = {"put": "core.user.create"}
    op_classes = {"put": "admin"}

    @extend_schema(request=StatusInput, responses={204: None})
    def put(self, request, membership_id):
        data = StatusInput(data=request.data)
        data.is_valid(raise_exception=True)
        member = _get(Membership, membership_id)
        if member.pk == request.user.membership_id:
            raise exceptions.PermissionDenied("No puedes darte de baja.")
        staff.set_active(request_access(request), member, data.validated_data["active"])
        return Response(status=204)


# ------------------------------------------------------------------ terminales
class DeviceSerializer(serializers.ModelSerializer):
    branch_id = serializers.UUIDField()
    branch_name = serializers.CharField(source="branch.name")

    class Meta:
        model = Device
        fields = ["id", "name", "kind", "branch_id", "branch_name", "last_seen_at", "revoked_at"]


class DeviceInput(serializers.Serializer):
    name = serializers.CharField(max_length=80)
    branch_id = serializers.UUIDField()
    kind = serializers.ChoiceField(choices=Device.Kind.choices, default="pos")


class DeviceListView(APIView):
    required_permissions = {"get": "core.device.view", "post": "core.device.manage"}
    op_classes = {"post": "admin"}

    @extend_schema(responses={200: DeviceSerializer(many=True)})
    def get(self, request):
        queryset = Device.objects.select_related("branch").order_by("revoked_at", "name", "pk")
        visible = request_access(request).branch_ids
        if visible is not None:
            queryset = queryset.filter(branch_id__in=visible)
        return Response(DeviceSerializer(queryset, many=True).data)

    @extend_schema(request=DeviceInput, responses={201: DeviceSerializer})
    def post(self, request):
        """Vincula ESTE navegador: el token queda en una cookie que el código de la página no puede leer."""
        data = DeviceInput(data=request.data)
        data.is_valid(raise_exception=True)
        branch = _get(Branch, data.validated_data["branch_id"])
        device, token = pins.create_device(branch, data.validated_data["name"], data.validated_data["kind"])
        record("device.link", "Device", device.pk, branch_id=branch.pk)
        response = Response(DeviceSerializer(device).data, status=201)
        response.set_cookie(
            pins.COOKIE, token, max_age=365 * 24 * 3600, httponly=True, samesite="Strict", secure=not settings.DEBUG,
            path="/api/",
        )
        return response


class DeviceRevokeView(APIView):
    required_permissions = {"post": "core.device.manage"}
    op_classes = {"post": "admin"}

    @extend_schema(request=None, responses={204: None})
    def post(self, request, device_id):
        device = _get(Device, device_id)
        if device.revoked_at is None:
            device.revoked_at = timezone.now()
            device.save(update_fields=["revoked_at", "updated_at"])
            record("device.revoke", "Device", device.pk, branch_id=device.branch_id)
        return Response(status=204)


class TerminalMemberSerializer(serializers.Serializer):
    membership_id = serializers.UUIDField(source="pk")
    name = serializers.CharField(source="display_name")


class TerminalSerializer(serializers.Serializer):
    name = serializers.CharField()
    branch_name = serializers.CharField()
    members = TerminalMemberSerializer(many=True)


class TerminalView(APIView):
    """Lo que muestra la pantalla de PIN de un equipo vinculado (sin sesión)."""

    subscription_exempt = True
    sessionless = True
    authentication_classes: list = []
    permission_classes = [AllowAny]

    @extend_schema(responses={200: TerminalSerializer})
    def get(self, request):
        token = request.COOKIES.get(pins.COOKIE)
        parsed = pins.read_token(token)
        if parsed:
            with tenant_context(parsed[0]):
                if device := pins.active_device(parsed[1], token):
                    data = {"name": device.name, "branch_name": device.branch.name, "members": pins.terminal_members(device)}
                    return Response(TerminalSerializer(data).data)
        status, message = TERMINAL_ERRORS["terminal_unknown"]
        return Response({"code": "terminal_unknown", "message": message}, status=status)


class TerminalLoginInput(serializers.Serializer):
    membership_id = serializers.UUIDField()
    pin = serializers.CharField(max_length=pins.MAX_PIN)


class TerminalLoginView(APIView):
    subscription_exempt = True
    sessionless = True
    authentication_classes: list = []
    permission_classes = [AllowAny]

    @extend_schema(request=TerminalLoginInput, responses={204: None})
    def post(self, request):
        check = CSRFCheck(lambda r: None)
        check.process_request(request._request)
        if reason := check.process_view(request._request, None, (), {}):
            raise exceptions.PermissionDenied(f"CSRF Failed: {reason}")
        data = TerminalLoginInput(data=request.data)
        data.is_valid(raise_exception=True)
        session = request._request.session
        # Una sesión previa en el equipo (p. ej. la persona anterior) se descarta ANTES de verificar.
        session.flush()
        result = pins.pin_login(
            request.COOKIES.get(pins.COOKIE), data.validated_data["membership_id"], data.validated_data["pin"]
        )
        if not result.ok:
            status, message = TERMINAL_ERRORS[result.code]
            body = {"code": result.code, "message": message, "retry_after": result.retry_after}
            return Response(body, status=status)
        session["tenant_id"] = str(result.tenant_id)
        session["membership_id"] = str(result.membership_id)
        session["device_id"] = str(result.device_id)
        session.set_expiry(pins.SESSION_SECONDS)
        return Response(status=204)
