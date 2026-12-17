from datetime import timedelta

import pytest
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.utils import timezone

from orders.models import Clinic, Technician, WorkOrder


def make_user(username, group=None, staff=False):
    user = get_user_model().objects.create_user(username=username, password="pw-demo-123", is_staff=staff)
    if group:
        user.groups.add(Group.objects.get_or_create(name=group)[0])
    return user


@pytest.fixture
def reception(db):
    return make_user("recepcion", "recepcion")


@pytest.fixture
def technician_user(db):
    return make_user("tecnico", "tecnicos")


@pytest.fixture
def clinic(db):
    return Clinic.objects.create(name="Clínica Demo Norte")


@pytest.fixture
def technician(db):
    return Technician.objects.create(name="Técnico Demo A")


@pytest.fixture
def make_order(clinic, technician):
    def _make(**kwargs):
        today = timezone.localdate()
        data = dict(
            clinic=clinic, case_ref="CASO-TEST", work_type="corona", material="zirconia",
            received_date=today - timedelta(days=3), due_date=today + timedelta(days=4),
            technician=technician, price=1450,
        )
        data.update(kwargs)
        return WorkOrder.objects.create(**data)
    return _make
