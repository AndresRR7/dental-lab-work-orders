from django import forms

from .models import Clinic, Technician, WorkOrder

DATE = forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d")


class WorkOrderForm(forms.ModelForm):
    class Meta:
        model = WorkOrder
        fields = [
            "clinic", "case_ref", "work_type", "material", "teeth", "shade", "units",
            "urgent", "received_date", "due_date", "technician", "price", "notes",
        ]
        widgets = {"received_date": DATE, "due_date": DATE, "notes": forms.Textarea(attrs={"rows": 3})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["clinic"].queryset = Clinic.objects.filter(active=True)
        self.fields["technician"].queryset = Technician.objects.filter(active=True)
        for name in ("received_date", "due_date"):
            self.fields[name].input_formats = ["%Y-%m-%d"]


class StatusChangeForm(forms.Form):
    new_status = forms.ChoiceField(label="Nuevo estatus", choices=[])
    note = forms.CharField(label="Nota", max_length=200, required=False)

    def __init__(self, order, *args, **kwargs):
        super().__init__(*args, **kwargs)
        labels = dict(WorkOrder.Status.choices)
        self.fields["new_status"].choices = [(s.value, labels[s]) for s in order.allowed_next_statuses()]


class OrderFilterForm(forms.Form):
    q = forms.CharField(label="Buscar", required=False, widget=forms.TextInput(attrs={"placeholder": "Folio, caso o clínica"}))
    status = forms.ChoiceField(label="Estatus", required=False, choices=[("", "Todos")] + WorkOrder.Status.choices)
    clinic = forms.ModelChoiceField(label="Clínica", required=False, queryset=Clinic.objects.all(), empty_label="Todas")
    technician = forms.ModelChoiceField(
        label="Técnico", required=False, queryset=Technician.objects.all(), empty_label="Todos"
    )
    overdue = forms.BooleanField(label="Solo atrasadas", required=False)
