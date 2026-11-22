from rest_framework.routers import DefaultRouter

from .api.views import BranchViewSet

router = DefaultRouter(trailing_slash=True)
router.include_root_view = False
router.register("branches", BranchViewSet, basename="branch")

urlpatterns = router.urls
