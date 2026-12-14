from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from django.core.exceptions import ValidationError
from django.db import connection, connections
from django.test import TransactionTestCase
from .models import (
    Booking,
    Customer,
    Employee,
    Flat,
    Floor,
    Lead,
    Project,
    Site,
    Stage,
    Tower,
)
from .reservations import hold


class ReservationRace(TransactionTestCase):
    def test_single_winner(self):
        if connection.vendor == "sqlite" and "memory" in str(
            connection.settings_dict["NAME"]
        ):
            self.skipTest(
                "Use a file-backed SQLite test database for realistic locking."
            )
        admin = Employee.objects.create_superuser("operator")
        site = Site.objects.create(
            project=Project.objects.create(code="p", name="Project"), name="Site"
        )
        floor = Floor.objects.create(
            name="1", tower=Tower.objects.create(site=site, name="A")
        )
        flat = Flat.objects.create(
            floor=floor,
            number="101",
            layout="1 BHK",
            price=100,
            base_price=100,
            area=10,
        )
        stage = Stage.objects.create(name="Qualified")
        lead_ids = [
            Lead.objects.create(
                customer=Customer.objects.create(name=name, mobile="123456789"),
                owner=admin,
                site=site,
                source="Call",
                stage=stage,
            ).pk
            for name in ("First", "Second")
        ]
        start = Barrier(2)

        def compete(lead_id):
            try:
                start.wait(timeout=15)
                hold(admin, lead_id, flat.pk)
                return True
            except ValidationError:
                return False
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as workers:
            self.assertCountEqual(workers.map(compete, lead_ids), [True, False])
        self.assertEqual(Booking.objects.filter(flat=flat, state="On hold").count(), 1)
