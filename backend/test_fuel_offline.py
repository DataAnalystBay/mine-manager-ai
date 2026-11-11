"""
Fuel Phase 5: fills saved offline on the phone and sent later.

Run from backend/:
    python -m unittest test_fuel_offline -v
"""

from __future__ import annotations

import unittest
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

from pydantic import ValidationError
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import Base
from app.models.company import CompanySettings
from app.models.fuel import FuelTransaction
from app.models.mine import MineSettings
from app.schemas.equipment import EquipmentCreate
from app.schemas.fuel import FillCreate, TankCreate
from app.services.equipment_service import create_equipment
from app.services.fuel import setup_service, transaction_service

UTC = timezone.utc
NOW = datetime(2026, 11, 11, 2, 0, tzinfo=UTC)
TENANT_A = {"company_id": 1, "mine_id": 1}
TENANT_B = {"company_id": 2, "mine_id": 2}
TABLES = ("company_settings", "mine_settings", "equipment", "fuel_tanks", "fuel_settings", "fuel_transactions")


def person():
    return SimpleNamespace(id=7, full_name="Д.Ганаа", email="g@example.test", role="Fuel Attendant", company_id=1)


class OfflineFillTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
        for name in TABLES:
            Base.metadata.tables[name].create(cls.engine)
        cls.Session = sessionmaker(bind=cls.engine)

    @classmethod
    def tearDownClass(cls):
        cls.engine.dispose()

    def setUp(self):
        self.db = self.Session()
        for name in reversed(TABLES):
            self.db.execute(Base.metadata.tables[name].delete())
        self.db.add_all([CompanySettings(id=1, company_name="A"), CompanySettings(id=2, company_name="B")])
        self.db.add_all([MineSettings(id=1, company_id=1, mine_name="Pit A"), MineSettings(id=2, company_id=2, mine_name="Pit B")])
        self.db.commit()
        self.truck = create_equipment(self.db, TENANT_A, EquipmentCreate(code="MT86-01", equipment_class="haul_truck", fuel_tank_l=450))
        self.tank = setup_service.create_tank(self.db, TENANT_A, TankCreate(code="Сав-01", capacity_l=60000))
        self.truck_b = create_equipment(self.db, TENANT_B, EquipmentCreate(code="MT86-01", equipment_class="haul_truck", fuel_tank_l=450))
        self.tank_b = setup_service.create_tank(self.db, TENANT_B, TankCreate(code="Сав-01", capacity_l=60000))

    def tearDown(self):
        self.db.close()

    def fill(self, tenant=TENANT_A, **values):
        body = dict(equipment_id=self.truck.id, tank_id=self.tank.id, litres=300, hour_meter=1000,
                    occurred_at=NOW - timedelta(hours=30), source="phone")
        if tenant is TENANT_B:
            body.update(equipment_id=self.truck_b.id, tank_id=self.tank_b.id)
        body.update(values)
        return transaction_service.create_fill(self.db, tenant, FillCreate(**body), person(), NOW)

    def test_sending_the_same_offline_fill_twice_saves_it_once(self):
        first, check = self.fill(client_ref="phone-a1b2c3d4")
        self.assertFalse(check.get("duplicate_of_queue", False))
        again, repeat = self.fill(client_ref="phone-a1b2c3d4", litres=999)
        self.assertEqual(again.id, first.id)
        self.assertTrue(repeat["duplicate_of_queue"])
        self.assertEqual(float(again.litres), 300.0)
        self.assertEqual(self.db.query(FuelTransaction).count(), 1)

        # Another site may use the same phone id without clashing.
        other, _ = self.fill(tenant=TENANT_B, client_ref="phone-a1b2c3d4")
        self.assertNotEqual(other.id, first.id)

    def test_late_flag_uses_the_time_saved_on_the_phone(self):
        on_time, _ = self.fill(client_ref="phone-late-0001", recorded_at=NOW - timedelta(hours=29, minutes=55))
        self.assertNotIn("late_entry", on_time.flags)
        self.assertEqual(on_time.recorded_at.replace(tzinfo=UTC), NOW - timedelta(hours=29, minutes=55))

        typed_late, _ = self.fill(client_ref="phone-late-0002", hour_meter=1010, recorded_at=NOW - timedelta(minutes=1))
        self.assertIn("late_entry", typed_late.flags)

        # A phone clock in the future (or before the fill) is not believed.
        bad_clock, _ = self.fill(client_ref="phone-late-0003", hour_meter=1020, recorded_at=NOW + timedelta(days=2))
        self.assertIn("late_entry", bad_clock.flags)

    def test_client_ref_must_look_like_an_id(self):
        with self.assertRaises(ValidationError):
            FillCreate(equipment_id=1, tank_id=1, litres=10, hour_meter=1, client_ref="x")
        with self.assertRaises(ValidationError):
            FillCreate(equipment_id=1, tank_id=1, litres=10, hour_meter=1, client_ref="bad ref with spaces")


if __name__ == "__main__":
    unittest.main()
