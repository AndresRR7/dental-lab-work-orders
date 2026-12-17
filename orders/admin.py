from django.contrib import admin

from .models import Clinic, StatusChange, Technician, WorkOrder

admin.site.site_header = "Laboratorio Dental Demo"
admin.site.site_title = "Órdenes de trabajo"
admin.site.index_title = "Administración"


class OverdueFilter(admin.SimpleListFilter):
    title = "atraso"
    parameter_name = "overdue"

    def lookups(self, request, model_admin):
        return [("yes", "Atrasadas"), ("no", "A tiempo o cerradas")]

    def queryset(self, request, queryset):
        if self.value() == "yes":
            return queryset.overdue()
        if self.value() == "no":
            return queryset.exclude(pk__in=queryset.overdue().values("pk"))
        return queryset


class StatusChangeInline(admin.TabularInline):
    model = StatusChange
    extra = 0
    can_delete = False
    readonly_fields = ["from_status", "to_status", "changed_by", "note", "created_at"]

    def has_add_permission(self, request, obj=None):
        return False


@admin.register(WorkOrder)
class WorkOrderAdmin(admin.ModelAdmin):
    list_display = ["folio", "clinic", "work_type", "material", "status", "due_date", "overdue", "technician", "urgent"]
    list_per_page = 30
    list_filter = ["status", OverdueFilter, "work_type", "material", "urgent", "clinic", "technician"]
    search_fields = ["folio", "case_ref", "clinic__name"]
    date_hierarchy = "received_date"
    list_select_related = ["clinic", "technician"]
    autocomplete_fields = ["clinic"]
    readonly_fields = ["folio", "status", "delivered_date", "created_by", "created_at", "updated_at"]
    inlines = [StatusChangeInline]

    @admin.display(boolean=True, description="atrasada")
    def overdue(self, obj):
        return obj.is_overdue

    def save_model(self, request, obj, form, change):
        if not change:
            obj.created_by = request.user
        super().save_model(request, obj, form, change)
        if not change:
            StatusChange.objects.create(
                order=obj, from_status="", to_status=obj.status, changed_by=request.user, note="Orden registrada"
            )


@admin.register(Clinic)
class ClinicAdmin(admin.ModelAdmin):
    list_display = ["name", "city", "phone", "active", "open_orders"]
    list_filter = ["active", "city"]
    search_fields = ["name"]

    def get_queryset(self, request):
        from django.db.models import Count, Q

        return super().get_queryset(request).annotate(
            _open=Count("orders", filter=~Q(orders__status__in=("entregada", "cancelada")))
        )

    @admin.display(description="órdenes abiertas", ordering="_open")
    def open_orders(self, obj):
        return obj._open


@admin.register(Technician)
class TechnicianAdmin(admin.ModelAdmin):
    list_display = ["name", "specialty", "active"]
    list_filter = ["active", "specialty"]


@admin.register(StatusChange)
class StatusChangeAdmin(admin.ModelAdmin):
    list_display = ["order", "from_status", "to_status", "changed_by", "created_at"]
    list_filter = ["to_status"]
