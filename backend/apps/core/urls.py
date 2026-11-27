from django.urls import path
from rest_framework.routers import DefaultRouter

from .api.views import BranchViewSet, MeView

router = DefaultRouter(trailing_slash=True)
router.include_root_view = False
router.register("branches", BranchViewSet, basename="branch")

urlpatterns = [path("me/", MeView.as_view(), name="me"), *router.urls]
