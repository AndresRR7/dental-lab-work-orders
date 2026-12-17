from io import StringIO

from django.contrib.auth import get_user_model
from django.core.management import call_command

from orders.models import Clinic, WorkOrder


def test_seed_is_deterministic_and_repeatable(db):
    call_command("seed_demo", "--orders", "40", "--today", "2026-12-16", stdout=StringIO())
    first = list(WorkOrder.objects.order_by("folio").values_list("folio", "status", "due_date"))
    call_command("seed_demo", "--orders", "40", "--today", "2026-12-16", stdout=StringIO())
    second = list(WorkOrder.objects.order_by("folio").values_list("folio", "status", "due_date"))
    assert first == second and len(first) == 40
    assert Clinic.objects.count() == 6
    assert get_user_model().objects.filter(username__in=["admin", "recepcion", "tecnico"]).count() == 3


def test_seed_history_matches_current_status(db):
    call_command("seed_demo", "--orders", "60", "--today", "2026-12-16", stdout=StringIO())
    for order in WorkOrder.objects.prefetch_related("history"):
        history = list(order.history.all())
        assert history[-1].to_status == order.status
        for a, b in zip(history, history[1:]):
            assert a.to_status == b.from_status
            assert b.to_status in WorkOrder.TRANSITIONS[WorkOrder.Status(a.to_status)]
