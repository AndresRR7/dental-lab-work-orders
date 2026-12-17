from datetime import timedelta

import pytest
from django.urls import reverse
from django.utils import timezone

from orders.models import WorkOrder

S = WorkOrder.Status


def test_anonymous_is_redirected_to_login(client, db):
    for name in ["dashboard", "order_list", "order_create", "order_export"]:
        r = client.get(reverse(name))
        assert r.status_code == 302
        assert r.url.startswith(reverse("login"))


def test_login_page_renders(client, db):
    assert client.get(reverse("login")).status_code == 200


def test_dashboard_counts_overdue(client, reception, make_order):
    today = timezone.localdate()
    make_order(received_date=today - timedelta(days=10), due_date=today - timedelta(days=1))
    make_order()
    client.force_login(reception)
    r = client.get(reverse("dashboard"))
    assert r.status_code == 200
    assert r.context["open_count"] == 2
    assert len(r.context["overdue"]) == 1


def test_list_filters_by_status_and_overdue(client, reception, make_order):
    today = timezone.localdate()
    late = make_order(received_date=today - timedelta(days=10), due_date=today - timedelta(days=1))
    done = make_order(status=S.DELIVERED)
    client.force_login(reception)
    r = client.get(reverse("order_list"), {"overdue": "on"})
    assert list(r.context["orders"]) == [late]
    r = client.get(reverse("order_list"), {"status": "entregada"})
    assert list(r.context["orders"]) == [done]


def test_detail_shows_folio_and_history(client, reception, make_order):
    order = make_order()
    client.force_login(reception)
    r = client.get(order.get_absolute_url())
    assert r.status_code == 200
    assert order.folio in r.content.decode()


def test_reception_can_create_order_with_folio_and_history(client, reception, clinic):
    today = timezone.localdate()
    client.force_login(reception)
    r = client.post(reverse("order_create"), {
        "clinic": clinic.pk, "case_ref": "CASO-NEW", "work_type": "carilla", "material": "disilicato",
        "teeth": "11", "shade": "A2", "units": 1, "received_date": today.isoformat(),
        "due_date": (today + timedelta(days=7)).isoformat(), "price": "2200",
    })
    order = WorkOrder.objects.get(case_ref="CASO-NEW")
    assert r.status_code == 302 and r.url == order.get_absolute_url()
    assert order.folio.startswith("DL-")
    assert order.created_by == reception
    assert order.history.count() == 1


def test_form_rejects_due_date_before_received(client, reception, clinic):
    today = timezone.localdate()
    client.force_login(reception)
    r = client.post(reverse("order_create"), {
        "clinic": clinic.pk, "case_ref": "CASO-BAD", "work_type": "corona", "material": "zirconia",
        "units": 1, "received_date": today.isoformat(), "due_date": (today - timedelta(days=1)).isoformat(),
        "price": "100",
    })
    assert r.status_code == 200
    assert "anterior a la recepción" in r.content.decode()
    assert not WorkOrder.objects.filter(case_ref="CASO-BAD").exists()


def test_technician_cannot_create_or_edit_but_can_change_status(client, technician_user, make_order):
    order = make_order()
    client.force_login(technician_user)
    assert client.get(reverse("order_create")).status_code == 403
    assert client.get(reverse("order_update", args=[order.pk])).status_code == 403
    r = client.post(reverse("order_status", args=[order.pk]), {"new_status": "en_proceso", "note": "Inicia"})
    assert r.status_code == 302
    order.refresh_from_db()
    assert order.status == S.IN_PROGRESS
    assert order.history.get().changed_by == technician_user


def test_invalid_status_change_from_form_is_ignored(client, reception, make_order):
    order = make_order()
    client.force_login(reception)
    client.post(reverse("order_status", args=[order.pk]), {"new_status": "entregada"})
    order.refresh_from_db()
    assert order.status == S.RECEIVED


def test_status_change_requires_post(client, reception, make_order):
    order = make_order()
    client.force_login(reception)
    assert client.get(reverse("order_status", args=[order.pk])).status_code == 405


def test_csv_export_respects_filters(client, reception, make_order):
    make_order(status=S.DELIVERED, case_ref="ENTREGADA")
    open_order = make_order(case_ref="ABIERTA")
    client.force_login(reception)
    r = client.get(reverse("order_export"), {"status": "recibida"})
    body = r.content.decode("utf-8-sig")
    assert r["Content-Type"].startswith("text/csv")
    assert open_order.folio in body and "ENTREGADA" not in body
    assert body.splitlines()[0].startswith("folio,clinica")


def test_admin_pages_load(client, db, make_order):
    from tests.conftest import make_user

    make_order()
    admin = make_user("boss", staff=True)
    admin.is_superuser = True
    admin.save()
    client.force_login(admin)
    for url in ["/admin/", "/admin/orders/workorder/", "/admin/orders/workorder/?overdue=yes", "/admin/orders/clinic/",
                "/admin/orders/technician/", "/admin/orders/statuschange/"]:
        assert client.get(url).status_code == 200, url
