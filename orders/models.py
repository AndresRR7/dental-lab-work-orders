"""Data model: clinics, technicians, work orders and their status history.

All records in the demo are synthetic.
"""
from datetime import timedelta

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models, transaction
from django.db.models import Q
from django.utils import timezone


class Clinic(models.Model):
    name = models.CharField("nombre", max_length=120, unique=True)
    city = models.CharField("ciudad", max_length=80, default="Mérida")
    phone = models.CharField("teléfono", max_length=20, blank=True)
    active = models.BooleanField("activa", default=True)

    class Meta:
        verbose_name = "clínica"
        verbose_name_plural = "clínicas"
        ordering = ["name"]

    def __str__(self):
        return self.name


class Technician(models.Model):
    name = models.CharField("nombre", max_length=120)
    specialty = models.CharField("especialidad", max_length=80, blank=True)
    active = models.BooleanField("activo", default=True)

    class Meta:
        verbose_name = "técnico"
        verbose_name_plural = "técnicos"
        ordering = ["name"]

    def __str__(self):
        return self.name


class WorkOrderQuerySet(models.QuerySet):
    CLOSED = ("entregada", "cancelada")

    def open(self):
        return self.exclude(status__in=self.CLOSED)

    def overdue(self, today=None):
        """Open orders whose due date is before today."""
        today = today or timezone.localdate()
        return self.open().filter(due_date__lt=today)

    def due_soon(self, days=2, today=None):
        today = today or timezone.localdate()
        return self.open().filter(due_date__gte=today, due_date__lte=today + timedelta(days=days))

    def search(self, text):
        if not text:
            return self
        return self.filter(
            Q(folio__icontains=text) | Q(case_ref__icontains=text) | Q(clinic__name__icontains=text)
        )


class WorkOrder(models.Model):
    class Status(models.TextChoices):
        RECEIVED = "recibida", "Recibida"
        IN_PROGRESS = "en_proceso", "En proceso"
        TRY_IN = "prueba", "En prueba"
        FINISHED = "terminada", "Terminada"
        DELIVERED = "entregada", "Entregada"
        REMAKE = "retrabajo", "Retrabajo"
        CANCELLED = "cancelada", "Cancelada"

    class WorkType(models.TextChoices):
        CROWN = "corona", "Corona"
        BRIDGE = "puente", "Puente"
        VENEER = "carilla", "Carilla"
        INLAY = "incrustacion", "Incrustación"
        FULL_DENTURE = "protesis_total", "Prótesis total"
        PARTIAL_DENTURE = "protesis_removible", "Prótesis removible"
        NIGHT_GUARD = "guarda", "Guarda oclusal"

    class Material(models.TextChoices):
        ZIRCONIA = "zirconia", "Zirconia"
        DISILICATE = "disilicato", "Disilicato de litio"
        PFM = "metal_porcelana", "Metal-porcelana"
        ACRYLIC = "acrilico", "Acrílico"
        PMMA = "pmma", "PMMA"

    # Which statuses an order may move to from each status.
    TRANSITIONS = {
        Status.RECEIVED: {Status.IN_PROGRESS, Status.CANCELLED},
        Status.IN_PROGRESS: {Status.TRY_IN, Status.FINISHED, Status.CANCELLED},
        Status.TRY_IN: {Status.IN_PROGRESS, Status.FINISHED, Status.CANCELLED},
        Status.FINISHED: {Status.DELIVERED, Status.REMAKE},
        Status.DELIVERED: {Status.REMAKE},
        Status.REMAKE: {Status.IN_PROGRESS, Status.CANCELLED},
        Status.CANCELLED: set(),
    }

    folio = models.CharField("folio", max_length=16, unique=True, editable=False)
    clinic = models.ForeignKey(Clinic, on_delete=models.PROTECT, related_name="orders", verbose_name="clínica")
    case_ref = models.CharField(
        "referencia del caso", max_length=30,
        help_text="Código interno del caso, nunca el nombre del paciente.",
    )
    work_type = models.CharField("tipo de trabajo", max_length=20, choices=WorkType.choices)
    material = models.CharField("material", max_length=20, choices=Material.choices)
    teeth = models.CharField("piezas", max_length=40, blank=True, help_text="Ej. 16, 17")
    shade = models.CharField("color", max_length=10, blank=True)
    units = models.PositiveSmallIntegerField("unidades", default=1)
    urgent = models.BooleanField("urgente", default=False)
    received_date = models.DateField("fecha de recepción", default=timezone.localdate)
    due_date = models.DateField("fecha de entrega prometida")
    delivered_date = models.DateField("fecha de entrega real", null=True, blank=True, editable=False)
    status = models.CharField("estatus", max_length=12, choices=Status.choices, default=Status.RECEIVED)
    technician = models.ForeignKey(
        Technician, on_delete=models.SET_NULL, null=True, blank=True,
        related_name="orders", verbose_name="técnico",
    )
    price = models.DecimalField("precio (MXN)", max_digits=10, decimal_places=2, default=0)
    notes = models.TextField("notas", blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name="created_orders", editable=False,
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    objects = WorkOrderQuerySet.as_manager()

    class Meta:
        verbose_name = "orden de trabajo"
        verbose_name_plural = "órdenes de trabajo"
        ordering = ["due_date", "folio"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(due_date__gte=models.F("received_date")),
                name="due_date_not_before_received_date",
            ),
            models.CheckConstraint(condition=models.Q(units__gte=1), name="units_at_least_one"),
            models.CheckConstraint(condition=models.Q(price__gte=0), name="price_not_negative"),
        ]
        indexes = [models.Index(fields=["status", "due_date"])]

    def __str__(self):
        return f"{self.folio} · {self.get_work_type_display()}"

    def clean(self):
        if self.received_date and self.due_date and self.due_date < self.received_date:
            raise ValidationError({"due_date": "La fecha de entrega no puede ser anterior a la recepción."})

    def save(self, *args, **kwargs):
        if not self.folio:
            with transaction.atomic():
                self.folio = self._next_folio()
                super().save(*args, **kwargs)
            return
        super().save(*args, **kwargs)

    def _next_folio(self):
        year = (self.received_date or timezone.localdate()).year
        prefix = f"DL-{year}-"
        last = (
            WorkOrder.objects.select_for_update()
            .filter(folio__startswith=prefix)
            .order_by("-folio")
            .values_list("folio", flat=True)
            .first()
        )
        n = int(last.rsplit("-", 1)[1]) + 1 if last else 1
        return f"{prefix}{n:04d}"

    @property
    def is_closed(self):
        return self.status in WorkOrderQuerySet.CLOSED

    @property
    def is_overdue(self):
        return not self.is_closed and self.due_date < timezone.localdate()

    def allowed_next_statuses(self):
        order = list(self.Status)
        return sorted(self.TRANSITIONS[self.Status(self.status)], key=order.index)

    def change_status(self, new_status, user=None, note=""):
        """Move the order to new_status if the transition is allowed, and record it in the history."""
        new_status = self.Status(new_status)
        if new_status not in self.TRANSITIONS[self.Status(self.status)]:
            raise ValidationError(
                f"No se puede pasar de «{self.get_status_display()}» a «{new_status.label}»."
            )
        with transaction.atomic():
            old = self.status
            self.status = new_status
            if new_status == self.Status.DELIVERED:
                self.delivered_date = timezone.localdate()
            elif old == self.Status.DELIVERED:
                self.delivered_date = None  # remake after delivery
            self.save(update_fields=["status", "delivered_date", "updated_at"])
            StatusChange.objects.create(
                order=self, from_status=old, to_status=new_status,
                changed_by=user if user and user.is_authenticated else None, note=note,
            )
        return self


class StatusChange(models.Model):
    order = models.ForeignKey(WorkOrder, on_delete=models.CASCADE, related_name="history")
    from_status = models.CharField(max_length=12, choices=WorkOrder.Status.choices, blank=True)  # blank = order created
    to_status = models.CharField(max_length=12, choices=WorkOrder.Status.choices)
    changed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True
    )
    note = models.CharField(max_length=200, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "cambio de estatus"
        verbose_name_plural = "historial de estatus"
        ordering = ["created_at", "id"]

    def __str__(self):
        return f"{self.order.folio}: {self.from_status} → {self.to_status}"
