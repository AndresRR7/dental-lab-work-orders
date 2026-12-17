from rest_framework import serializers

from .models import Clinic, StatusChange, Technician, WorkOrder


class ClinicSerializer(serializers.ModelSerializer):
    class Meta:
        model = Clinic
        fields = ["id", "name", "city", "phone", "active"]


class TechnicianSerializer(serializers.ModelSerializer):
    class Meta:
        model = Technician
        fields = ["id", "name", "specialty", "active"]


class StatusChangeSerializer(serializers.ModelSerializer):
    changed_by = serializers.CharField(source="changed_by.username", read_only=True, default=None)

    class Meta:
        model = StatusChange
        fields = ["from_status", "to_status", "changed_by", "note", "created_at"]


class WorkOrderSerializer(serializers.ModelSerializer):
    clinic_name = serializers.CharField(source="clinic.name", read_only=True)
    technician_name = serializers.CharField(source="technician.name", read_only=True, default=None)
    is_overdue = serializers.BooleanField(read_only=True)
    allowed_next_statuses = serializers.SerializerMethodField()
    history = StatusChangeSerializer(many=True, read_only=True)

    class Meta:
        model = WorkOrder
        fields = [
            "id", "folio", "clinic", "clinic_name", "case_ref", "work_type", "material", "teeth", "shade",
            "units", "urgent", "received_date", "due_date", "delivered_date", "status", "technician",
            "technician_name", "price", "notes", "is_overdue", "allowed_next_statuses", "history",
            "created_at", "updated_at",
        ]
        # Status only changes through the /status/ action, so the transition rules always apply.
        read_only_fields = ["folio", "status", "delivered_date"]

    def get_allowed_next_statuses(self, obj):
        return [s.value for s in obj.allowed_next_statuses()]

    def validate(self, attrs):
        received = attrs.get("received_date", getattr(self.instance, "received_date", None))
        due = attrs.get("due_date", getattr(self.instance, "due_date", None))
        if received and due and due < received:
            raise serializers.ValidationError({"due_date": "La fecha de entrega no puede ser anterior a la recepción."})
        return attrs

    def create(self, validated_data):
        request = self.context.get("request")
        if request and request.user.is_authenticated:
            validated_data["created_by"] = request.user
        order = super().create(validated_data)
        StatusChange.objects.create(
            order=order, from_status="", to_status=order.status,
            changed_by=validated_data.get("created_by"), note="Orden registrada",
        )
        return order


class StatusUpdateSerializer(serializers.Serializer):
    status = serializers.ChoiceField(choices=WorkOrder.Status.choices)
    note = serializers.CharField(max_length=200, required=False, allow_blank=True, default="")
