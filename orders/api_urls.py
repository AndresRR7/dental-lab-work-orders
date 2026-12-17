from django.urls import include, path
from rest_framework.routers import DefaultRouter

from . import api

router = DefaultRouter()
router.register("orders", api.WorkOrderViewSet, basename="api-orders")
router.register("clinics", api.ClinicViewSet, basename="api-clinics")
router.register("technicians", api.TechnicianViewSet, basename="api-technicians")

urlpatterns = [
    path("summary/", api.summary, name="api-summary"),
    path("", include(router.urls)),
]
