from django.core.exceptions import ValidationError as DjangoValidationError
from django.db.models import Count, Q, Sum
from django.utils import timezone
from rest_framework import status, viewsets
from rest_framework.decorators import action, api_view
from rest_framework.response import Response

from .models import Clinic, Technician, WorkOrder, WorkOrderQuerySet
from .serializers import (
    ClinicSerializer,
    StatusUpdateSerializer,
    TechnicianSerializer,
    WorkOrderSerializer,
)


class ClinicViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = Clinic.objects.all()
    serializer_class = ClinicSerializer


class TechnicianViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = Technician.objects.all()
    serializer_class = TechnicianSerializer


class WorkOrderViewSet(viewsets.ModelViewSet):
    """CRUD for work orders. Status changes go through POST /api/orders/{id}/status/."""

    serializer_class = WorkOrderSerializer
    http_method_names = ["get", "post", "put", "patch", "head", "options"]  # no DELETE: orders are cancelled, not erased

    def get_queryset(self):
        qs = WorkOrder.objects.select_related("clinic", "technician").prefetch_related("history__changed_by")
        p = self.request.query_params
        qs = qs.search(p.get("q"))
        if p.get("status"):
            qs = qs.filter(status=p["status"])
        if p.get("clinic"):
            qs = qs.filter(clinic_id=p["clinic"])
        if p.get("technician"):
            qs = qs.filter(technician_id=p["technician"])
        if p.get("overdue") in ("1", "true", "yes"):
            qs = qs.overdue()
        ordering = p.get("ordering")
        if ordering in {"due_date", "-due_date", "received_date", "-received_date", "folio", "-folio"}:
            qs = qs.order_by(ordering)
        return qs

    @action(detail=True, methods=["post"], url_path="status")
    def change_status(self, request, pk=None):
        order = self.get_object()
        payload = StatusUpdateSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        try:
            order.change_status(payload.validated_data["status"], user=request.user, note=payload.validated_data["note"])
        except DjangoValidationError as exc:
            return Response({"detail": " ".join(exc.messages)}, status=status.HTTP_400_BAD_REQUEST)
        return Response(self.get_serializer(order).data)


@api_view(["GET"])
def summary(request):
    """Counts used by the dashboard, as JSON."""
    today = timezone.localdate()
    qs = WorkOrder.objects.all()
    by_status = {s: 0 for s in WorkOrder.Status.values}
    for row in qs.values("status").annotate(n=Count("id")):
        by_status[row["status"]] = row["n"]
    month_start = today.replace(day=1)
    delivered = qs.filter(status=WorkOrder.Status.DELIVERED, delivered_date__gte=month_start)
    return Response({
        "today": today,
        "open": qs.open().count(),
        "overdue": qs.overdue(today).count(),
        "due_soon": qs.due_soon(2, today).count(),
        "by_status": by_status,
        "delivered_this_month": delivered.count(),
        "revenue_delivered_this_month": delivered.aggregate(t=Sum("price"))["t"] or 0,
        "closed_statuses": list(WorkOrderQuerySet.CLOSED),
    })
