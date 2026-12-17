import csv

from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.core.exceptions import PermissionDenied, ValidationError
from django.db.models import Count, F, Q, Sum
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse
from django.utils import timezone
from django.views import View
from django.views.generic import CreateView, DetailView, ListView, TemplateView, UpdateView

from .forms import OrderFilterForm, StatusChangeForm, WorkOrderForm
from .models import Technician, WorkOrder, WorkOrderQuerySet


def can_edit_orders(user):
    """Front desk (group 'recepcion') and admins can create and edit orders."""
    return user.is_staff or user.groups.filter(name="recepcion").exists()


class ReceptionRequiredMixin(LoginRequiredMixin):
    def dispatch(self, request, *args, **kwargs):
        if request.user.is_authenticated and not can_edit_orders(request.user):
            raise PermissionDenied("Solo recepción puede crear o editar órdenes.")
        return super().dispatch(request, *args, **kwargs)


def apply_filters(qs, data):
    form = OrderFilterForm(data or None)
    if data and form.is_valid():
        cd = form.cleaned_data
        qs = qs.search(cd.get("q"))
        if cd.get("status"):
            qs = qs.filter(status=cd["status"])
        if cd.get("clinic"):
            qs = qs.filter(clinic=cd["clinic"])
        if cd.get("technician"):
            qs = qs.filter(technician=cd["technician"])
        if cd.get("overdue"):
            qs = qs.overdue()
    return qs, form


class DashboardView(LoginRequiredMixin, TemplateView):
    template_name = "orders/dashboard.html"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        today = timezone.localdate()
        qs = WorkOrder.objects.all()
        labels = dict(WorkOrder.Status.choices)
        by_status = {row["status"]: row["n"] for row in qs.values("status").annotate(n=Count("id"))}
        ctx["by_status"] = [(labels[s], by_status.get(s, 0)) for s in WorkOrder.Status.values]
        ctx["open_count"] = qs.open().count()
        ctx["overdue"] = qs.overdue(today).select_related("clinic", "technician")
        ctx["due_soon"] = qs.due_soon(2, today).select_related("clinic", "technician")
        month_start = today.replace(day=1)
        delivered = qs.filter(status=WorkOrder.Status.DELIVERED, delivered_date__gte=month_start)
        ctx["delivered_month"] = delivered.count()
        ctx["on_time_month"] = delivered.filter(delivered_date__lte=F("due_date")).count()
        ctx["revenue_month"] = delivered.aggregate(t=Sum("price"))["t"] or 0
        closed = WorkOrderQuerySet.CLOSED
        ctx["by_technician"] = (
            Technician.objects.filter(active=True)
            .annotate(
                open_orders=Count("orders", filter=~Q(orders__status__in=closed)),
                overdue_orders=Count(
                    "orders",
                    filter=~Q(orders__status__in=closed) & Q(orders__due_date__lt=today),
                ),
            )
            .order_by("-open_orders", "name")
        )
        ctx["today"] = today
        return ctx


class OrderListView(LoginRequiredMixin, ListView):
    template_name = "orders/order_list.html"
    context_object_name = "orders"
    paginate_by = 20

    def get_queryset(self):
        qs = WorkOrder.objects.select_related("clinic", "technician")
        qs, self.filter_form = apply_filters(qs, self.request.GET)
        return qs

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["filter_form"] = self.filter_form
        params = self.request.GET.copy()
        params.pop("page", None)
        ctx["querystring"] = params.urlencode()
        ctx["can_edit"] = can_edit_orders(self.request.user)
        return ctx


class OrderDetailView(LoginRequiredMixin, DetailView):
    model = WorkOrder
    template_name = "orders/order_detail.html"
    context_object_name = "order"

    def get_queryset(self):
        return WorkOrder.objects.select_related("clinic", "technician", "created_by")

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx.setdefault("status_form", StatusChangeForm(self.object))
        ctx["history"] = self.object.history.select_related("changed_by")
        ctx["can_edit"] = can_edit_orders(self.request.user)
        return ctx


class OrderCreateView(ReceptionRequiredMixin, CreateView):
    model = WorkOrder
    form_class = WorkOrderForm
    template_name = "orders/order_form.html"

    def form_valid(self, form):
        form.instance.created_by = self.request.user
        response = super().form_valid(form)
        StatusChange = self.object.history.model
        StatusChange.objects.create(
            order=self.object, from_status="", to_status=self.object.status, changed_by=self.request.user,
            note="Orden registrada",
        )
        messages.success(self.request, f"Orden {self.object.folio} registrada.")
        return response

    def get_success_url(self):
        return self.object.get_absolute_url()


class OrderUpdateView(ReceptionRequiredMixin, UpdateView):
    model = WorkOrder
    form_class = WorkOrderForm
    template_name = "orders/order_form.html"

    def get_success_url(self):
        messages.success(self.request, f"Orden {self.object.folio} actualizada.")
        return self.object.get_absolute_url()


class OrderStatusView(LoginRequiredMixin, View):
    def post(self, request, pk):
        order = get_object_or_404(WorkOrder, pk=pk)
        form = StatusChangeForm(order, request.POST)
        if form.is_valid():
            try:
                order.change_status(form.cleaned_data["new_status"], user=request.user, note=form.cleaned_data["note"])
                messages.success(request, f"{order.folio}: ahora está «{order.get_status_display()}».")
            except ValidationError as exc:
                messages.error(request, " ".join(exc.messages))
        else:
            messages.error(request, "Elige un estatus válido.")
        return redirect(order.get_absolute_url())


class OrderExportView(LoginRequiredMixin, View):
    """Download the current filtered list as CSV (opens in Excel)."""

    def get(self, request):
        qs, _ = apply_filters(WorkOrder.objects.select_related("clinic", "technician"), request.GET)
        response = HttpResponse(content_type="text/csv; charset=utf-8")
        response["Content-Disposition"] = 'attachment; filename="ordenes.csv"'
        response.write("\ufeff")  # BOM so Excel shows accents correctly
        writer = csv.writer(response)
        writer.writerow([
            "folio", "clinica", "caso", "tipo", "material", "piezas", "urgente", "recepcion",
            "entrega_prometida", "entrega_real", "estatus", "atrasada", "tecnico", "precio_mxn",
        ])
        for o in qs:
            writer.writerow([
                o.folio, o.clinic.name, o.case_ref, o.get_work_type_display(), o.get_material_display(), o.teeth,
                "sí" if o.urgent else "no", o.received_date.isoformat(), o.due_date.isoformat(),
                o.delivered_date.isoformat() if o.delivered_date else "", o.get_status_display(),
                "sí" if o.is_overdue else "no", o.technician.name if o.technician else "", o.price,
            ])
        return response


WorkOrder.get_absolute_url = lambda self: reverse("order_detail", args=[self.pk])
