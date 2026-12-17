from datetime import timedelta

import pytest
from django.utils import timezone

from orders.models import WorkOrder

S = WorkOrder.Status


def test_api_requires_authentication(client, db):
    assert client.get("/api/orders/").status_code in (401, 403)
    assert client.get("/api/summary/").status_code in (401, 403)


def test_list_orders_paginated(client, reception, make_order):
    for _ in range(3):
        make_order()
    client.force_login(reception)
    r = client.get("/api/orders/")
    assert r.status_code == 200
    data = r.json()
    assert data["count"] == 3
    assert {"folio", "status", "is_overdue", "allowed_next_statuses"} <= set(data["results"][0])


def test_api_filters(client, reception, make_order):
    today = timezone.localdate()
    late = make_order(received_date=today - timedelta(days=9), due_date=today - timedelta(days=1))
    make_order(status=S.DELIVERED)
    client.force_login(reception)
    res = client.get("/api/orders/?overdue=true").json()["results"]
    assert [o["folio"] for o in res] == [late.folio]
    assert client.get("/api/orders/?status=entregada").json()["count"] == 1


def test_create_order_via_api(client, reception, clinic):
    today = timezone.localdate()
    client.force_login(reception)
    r = client.post("/api/orders/", {
        "clinic": clinic.pk, "case_ref": "CASO-API", "work_type": "guarda", "material": "pmma",
        "received_date": today.isoformat(), "due_date": (today + timedelta(days=4)).isoformat(), "price": "900.00",
    }, content_type="application/json")
    assert r.status_code == 201, r.content
    body = r.json()
    assert body["folio"].startswith("DL-") and body["status"] == "recibida"
    assert WorkOrder.objects.get(case_ref="CASO-API").created_by == reception


def test_api_rejects_bad_dates(client, reception, clinic):
    today = timezone.localdate()
    client.force_login(reception)
    r = client.post("/api/orders/", {
        "clinic": clinic.pk, "case_ref": "X", "work_type": "guarda", "material": "pmma",
        "received_date": today.isoformat(), "due_date": (today - timedelta(days=1)).isoformat(),
    }, content_type="application/json")
    assert r.status_code == 400 and "due_date" in r.json()


def test_status_cannot_be_changed_with_patch(client, reception, make_order):
    order = make_order()
    client.force_login(reception)
    r = client.patch(f"/api/orders/{order.pk}/", {"status": "entregada"}, content_type="application/json")
    assert r.status_code == 200
    order.refresh_from_db()
    assert order.status == S.RECEIVED


def test_status_action_valid_and_invalid(client, reception, make_order):
    order = make_order()
    client.force_login(reception)
    r = client.post(f"/api/orders/{order.pk}/status/", {"status": "entregada"}, content_type="application/json")
    assert r.status_code == 400
    r = client.post(f"/api/orders/{order.pk}/status/", {"status": "en_proceso", "note": "ok"}, content_type="application/json")
    assert r.status_code == 200 and r.json()["status"] == "en_proceso"
    assert order.history.get().note == "ok"


def test_delete_is_not_allowed(client, reception, make_order):
    order = make_order()
    client.force_login(reception)
    assert client.delete(f"/api/orders/{order.pk}/").status_code == 405


def test_summary(client, reception, make_order):
    today = timezone.localdate()
    make_order(received_date=today - timedelta(days=9), due_date=today - timedelta(days=1))
    make_order()
    client.force_login(reception)
    data = client.get("/api/summary/").json()
    assert data["open"] == 2 and data["overdue"] == 1
    assert data["by_status"]["recibida"] == 2


def test_basic_auth_works_for_scripts(client, reception, make_order):
    import base64
    token = base64.b64encode(b"recepcion:pw-demo-123").decode()
    r = client.get("/api/orders/", HTTP_AUTHORIZATION=f"Basic {token}")
    assert r.status_code == 200
