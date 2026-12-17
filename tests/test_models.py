from datetime import timedelta

import pytest
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.utils import timezone

from orders.models import StatusChange, WorkOrder

S = WorkOrder.Status


def test_folio_is_sequential_per_year(make_order):
    a, b = make_order(), make_order()
    year = a.received_date.year
    assert a.folio == f"DL-{year}-0001"
    assert b.folio == f"DL-{year}-0002"


def test_due_date_before_received_is_rejected_by_db(make_order):
    today = timezone.localdate()
    with pytest.raises(IntegrityError), transaction.atomic():
        make_order(received_date=today, due_date=today - timedelta(days=1))


def test_model_clean_reports_bad_dates(make_order):
    today = timezone.localdate()
    order = make_order()
    order.received_date, order.due_date = today, today - timedelta(days=1)
    with pytest.raises(ValidationError):
        order.clean()


def test_happy_path_transitions_record_history_and_delivery(make_order, reception):
    order = make_order()
    for nxt in [S.IN_PROGRESS, S.TRY_IN, S.IN_PROGRESS, S.FINISHED, S.DELIVERED]:
        order.change_status(nxt, user=reception)
    order.refresh_from_db()
    assert order.status == S.DELIVERED
    assert order.delivered_date == timezone.localdate()
    assert order.history.count() == 5
    assert order.history.first().changed_by == reception


@pytest.mark.parametrize("start,target", [
    (S.RECEIVED, S.DELIVERED), (S.RECEIVED, S.FINISHED), (S.DELIVERED, S.IN_PROGRESS),
    (S.CANCELLED, S.IN_PROGRESS), (S.FINISHED, S.IN_PROGRESS),
])
def test_invalid_transitions_are_rejected(make_order, start, target):
    order = make_order(status=start)
    with pytest.raises(ValidationError):
        order.change_status(target)
    order.refresh_from_db()
    assert order.status == start
    assert StatusChange.objects.count() == 0


def test_remake_after_delivery_clears_delivered_date(make_order):
    order = make_order(status=S.DELIVERED, delivered_date=timezone.localdate())
    order.change_status(S.REMAKE, note="Ajuste de color")
    assert order.delivered_date is None
    assert order.history.get().note == "Ajuste de color"


def test_overdue_excludes_closed_orders(make_order):
    today = timezone.localdate()
    late = make_order(due_date=today - timedelta(days=2), received_date=today - timedelta(days=9))
    make_order(status=S.DELIVERED, due_date=today - timedelta(days=2), received_date=today - timedelta(days=9))
    make_order(status=S.CANCELLED, due_date=today - timedelta(days=2), received_date=today - timedelta(days=9))
    make_order()  # due in the future
    assert list(WorkOrder.objects.overdue()) == [late]
    assert late.is_overdue


def test_due_soon_window(make_order):
    today = timezone.localdate()
    soon = make_order(due_date=today + timedelta(days=2))
    make_order(due_date=today + timedelta(days=3))
    assert list(WorkOrder.objects.due_soon(days=2)) == [soon]


def test_search_matches_folio_case_and_clinic(make_order):
    order = make_order(case_ref="CASO-XYZ")
    make_order(case_ref="OTRO")
    assert list(WorkOrder.objects.search("xyz")) == [order]
    assert list(WorkOrder.objects.search(order.folio)) == [order]
    assert WorkOrder.objects.search("norte").count() == 2
