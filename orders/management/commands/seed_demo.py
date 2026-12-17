"""Load synthetic demo data: clinics, technicians, users and work orders.

Everything is fictional. Case references are codes like CASO-0001, never patient names.
"""
import random
from datetime import date, datetime, timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from orders.models import Clinic, StatusChange, Technician, WorkOrder

CLINICS = [
    ("Clínica Demo Norte", "Mérida"), ("Consultorio Demo Centro", "Mérida"),
    ("Clínica Demo Altabrisa", "Mérida"), ("Dental Demo Caucel", "Mérida"),
    ("Clínica Demo Kanasín", "Kanasín"), ("Consultorio Demo Progreso", "Progreso"),
]
TECHNICIANS = [
    ("Técnico Demo A", "Zirconia y CAD/CAM"), ("Técnico Demo B", "Cerámica"),
    ("Técnico Demo C", "Prótesis removible"), ("Técnico Demo D", "Acrílicos"),
]
PRICES = {
    "corona": 1450, "puente": 1350, "carilla": 2200, "incrustacion": 1100,
    "protesis_total": 6500, "protesis_removible": 4800, "guarda": 900,
}
TURNAROUND = {"corona": 7, "puente": 8, "carilla": 7, "incrustacion": 6,
              "protesis_total": 12, "protesis_removible": 10, "guarda": 4}
MATERIALS = {
    "corona": ["zirconia", "disilicato", "metal_porcelana"], "puente": ["zirconia", "metal_porcelana"],
    "carilla": ["disilicato"], "incrustacion": ["disilicato", "zirconia"],
    "protesis_total": ["acrilico"], "protesis_removible": ["acrilico", "pmma"], "guarda": ["pmma", "acrilico"],
}
DEMO_USERS = [
    # username, password, group, is_staff, is_superuser
    ("admin", "demo-admin-2026", None, True, True),
    ("recepcion", "demo-recepcion-2026", "recepcion", False, False),
    ("tecnico", "demo-tecnico-2026", "tecnicos", False, False),
]


class Command(BaseCommand):
    help = "Carga datos sintéticos de demostración (borra las órdenes existentes)."

    def add_arguments(self, parser):
        parser.add_argument("--orders", type=int, default=120)
        parser.add_argument("--seed", type=int, default=42)
        parser.add_argument("--today", type=str, default=None, help="Fecha base AAAA-MM-DD (por defecto, hoy).")

    @transaction.atomic
    def handle(self, *args, **opts):
        rng = random.Random(opts["seed"])
        today = date.fromisoformat(opts["today"]) if opts["today"] else timezone.localdate()

        StatusChange.objects.all().delete()
        WorkOrder.objects.all().delete()
        clinics = [Clinic.objects.get_or_create(name=n, defaults={"city": c, "phone": f"999-000-{i:04d}"})[0]
                   for i, (n, c) in enumerate(CLINICS, 1)]
        techs = [Technician.objects.get_or_create(name=n, defaults={"specialty": s})[0] for n, s in TECHNICIANS]

        User = get_user_model()
        users = {}
        for username, password, group, staff, superuser in DEMO_USERS:
            user, _ = User.objects.get_or_create(username=username)
            user.set_password(password)
            user.is_staff, user.is_superuser = staff, superuser
            user.save()
            if group:
                user.groups.add(Group.objects.get_or_create(name=group)[0])
            users[username] = user
        reception = users["recepcion"]

        n_orders = opts["orders"]
        # Generate oldest first so folios increase with time.
        received_dates = sorted(today - timedelta(days=rng.randint(0, 75)) for _ in range(n_orders))
        S = WorkOrder.Status
        for i, received in enumerate(received_dates, 1):
            wtype = rng.choices(list(PRICES), weights=[30, 8, 10, 8, 6, 10, 8])[0]
            urgent = rng.random() < 0.15
            days = TURNAROUND[wtype] - (3 if urgent else 0)
            due = received + timedelta(days=days)
            units = rng.randint(2, 4) if wtype == "puente" else rng.randint(1, 3)
            price = Decimal(PRICES[wtype] * units) * (Decimal("1.3") if urgent else 1)
            order = WorkOrder.objects.create(
                clinic=rng.choice(clinics), case_ref=f"CASO-{i:04d}", work_type=wtype,
                material=rng.choice(MATERIALS[wtype]),
                teeth=", ".join(str(rng.choice([11, 12, 14, 16, 21, 24, 26, 36, 37, 46])) for _ in range(units)),
                shade=rng.choice(["A1", "A2", "A3", "B1", "B2", ""]), units=units, urgent=urgent,
                received_date=received, due_date=due, technician=rng.choice(techs),
                price=price.quantize(Decimal("0.01")), created_by=reception,
            )
            history = [(StatusChange(order=order, from_status="", to_status=S.RECEIVED,
                                     changed_by=reception, note="Orden registrada"), 0)]
            age = (today - received).days

            def step(frm, to, day_offset, note=""):
                history.append((StatusChange(order=order, from_status=frm, to_status=to,
                                             changed_by=rng.choice([reception, users["tecnico"]]), note=note),
                                min(day_offset, age)))

            final = S.RECEIVED
            if rng.random() < 0.03:
                step(S.RECEIVED, S.CANCELLED, 1, "Cancelada por la clínica")
                final = S.CANCELLED
            elif age >= 1:
                step(S.RECEIVED, S.IN_PROGRESS, 1)
                final = S.IN_PROGRESS
                late = rng.random() < 0.2  # some orders run late
                finish_day = days + (rng.randint(1, 4) if late else rng.randint(-2, 0))
                went_to_try_in = age >= 3 and rng.random() < 0.35
                if went_to_try_in:
                    step(S.IN_PROGRESS, S.TRY_IN, 3)
                    step(S.TRY_IN, S.IN_PROGRESS, 5, "Regresa de prueba")
                    final = S.IN_PROGRESS
                    finish_day = max(finish_day, 6)  # finishing happens after the try-in returns
                if age >= max(finish_day, 2):
                    step(final, S.FINISHED, finish_day)
                    final = S.FINISHED
                    if age >= finish_day + 1:
                        step(S.FINISHED, S.DELIVERED, finish_day + 1)
                        final = S.DELIVERED
                        order.delivered_date = received + timedelta(days=finish_day + 1)
                        if rng.random() < 0.06:
                            remake_day = finish_day + 4
                            step(S.DELIVERED, S.REMAKE, remake_day, "Ajuste de color")
                            final = S.REMAKE
                            order.delivered_date = None
                            # A remake gets a new promised date, a few days after it comes back.
                            order.due_date = received + timedelta(days=remake_day + rng.randint(3, 6))
                            if age >= remake_day + 1 and rng.random() < 0.6:
                                step(S.REMAKE, S.IN_PROGRESS, remake_day + 1)
                                final = S.IN_PROGRESS
                                if age >= remake_day + 3 and rng.random() < 0.6:
                                    step(S.IN_PROGRESS, S.FINISHED, remake_day + 3)
                                    step(S.FINISHED, S.DELIVERED, remake_day + 4)
                                    final = S.DELIVERED
                                    order.delivered_date = received + timedelta(days=min(remake_day + 4, age))
            order.status = final
            order.save(update_fields=["status", "delivered_date", "due_date"])
            created = StatusChange.objects.bulk_create([h for h, _ in history])
            for obj, (_, offset) in zip(created, history):
                stamp = timezone.make_aware(datetime.combine(received + timedelta(days=offset), datetime.min.time()).replace(hour=9 + rng.randint(0, 8)))
                StatusChange.objects.filter(pk=obj.pk).update(created_at=stamp)

        self.stdout.write(self.style.SUCCESS(
            f"Datos sintéticos cargados: {len(clinics)} clínicas, {len(techs)} técnicos, "
            f"{WorkOrder.objects.count()} órdenes, {StatusChange.objects.count()} cambios de estatus."
        ))
