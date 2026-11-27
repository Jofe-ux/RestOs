from django.urls import path

from . import api

urlpatterns = [
    path("subscription/", api.SubscriptionView.as_view(), name="subscription"),
    path("subscription/payment-reports/", api.PaymentReportView.as_view(), name="subscription-report"),
    path("subscription/grace-extensions/", api.GraceRequestView.as_view(), name="subscription-grace"),
]
