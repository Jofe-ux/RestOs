from django.urls import path
from rest_framework.routers import DefaultRouter

from .api import staff
from .api.views import BranchViewSet, MeView

router = DefaultRouter(trailing_slash=True)
router.include_root_view = False
router.register("branches", BranchViewSet, basename="branch")

urlpatterns = [
    path("me/", MeView.as_view(), name="me"),
    path("employees/", staff.EmployeeListView.as_view(), name="employees"),
    path("employees/<uuid:membership_id>/pin/", staff.EmployeePinView.as_view(), name="employee-pin"),
    path("employees/<uuid:membership_id>/status/", staff.EmployeeStatusView.as_view(), name="employee-status"),
    path("devices/", staff.DeviceListView.as_view(), name="devices"),
    path("devices/<uuid:device_id>/revoke/", staff.DeviceRevokeView.as_view(), name="device-revoke"),
    path("terminal/", staff.TerminalView.as_view(), name="terminal"),
    path("terminal/login/", staff.TerminalLoginView.as_view(), name="terminal-login"),
    *router.urls,
]
