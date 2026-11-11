"""
Fuel Phase 2: reconciliation, deliveries, transfers and end of shift.

Run from backend/:
    python -m unittest test_fuel_stock -v
"""

from __future__ import annotations

import unittest
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from types import SimpleNamespace

from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import Base
from app.models.company import CompanySettings
from app.models.fuel import FuelTankDip, FuelTransaction
from app.models.mine import MineSettings
from app.schemas.equipment import EquipmentCreate
from app.schemas.fuel import (
    CorrectionRequest,
    DeliveryCreate,
    DeliveryPreviewRequest,
    FillCreate,
    ShiftCloseRequest,
    TankCreate,
    TransferCreate,
)
from app.services.equipment_service import create_equipment
from app.services.fuel import delivery_service, reconciliation, setup_service, shift_service, transaction_service
from app.services.fuel import validation as rules

UTC = timezone.utc
# 2026-11-10 10:00 in Ulaanbaatar (UTC+8)
NOW = datetime(2026, 11, 10, 2, 0, tzinfo=UTC)
DAY1_DIP = datetime(2026, 11, 8, 23, 0, tzinfo=UTC)   # 11-09 07:00 local
DAY2_DIP = datetime(2026, 11, 9, 23, 0, tzinfo=UTC)   # 11-10 07:00 local

TENANT_A = {"company_id": 1, "mine_id": 1}
TENANT_B = {"company_id": 2, "mine_id": 2}

TABLES = (
    "company_settings",
    "mine_settings",
    "equipment",
    "fuel_tanks",
    "fuel_tank_calibrations",
    "fuel_prices",
    "fuel_settings",
    "fuel_transactions",
    "fuel_telematics_readings",
    "fuel_transaction_revisions",
    "fuel_tank_dips",
    "fuel_shift_closes",
)


def person(user_id=7, name="Д.Ганаа", role="Fuel Attendant"):
    return SimpleNamespace(id=user_id, full_name=name, email=f"u{user_id}@example.test", role=role, company_id=1)


class ReconcileMathTests(unittest.TestCase):
    def test_expected_and_variance(self):
        moves = reconciliation.Movements(fills=Decimal("405"))
        result = reconciliation.reconcile(Decimal("10000"), Decimal("9600"), moves, Decimal("0.5"))
        self.assertEqual(result["expected"], 9595.0)
        self.assertEqual(result["variance"], 5.0)
        self.assertEqual(result["variance_pct"], 0.05)
        self.assertTrue(result["within_tolerance"])

    def test_tolerance_is_percent_of_expected_stock(self):
        # Target Design example: −320 L on 38,420 L expected = −0.83 %.
        moves = reconciliation.Movements()
        result = reconciliation.reconcile(Decimal("38420"), Decimal("38100"), moves, Decimal("0.5"))
        self.assertEqual(result["variance"], -320.0)
        self.assertEqual(result["variance_pct"], -0.83)
        self.assertFalse(result["within_tolerance"])

    def test_receipts_and_transfers(self):
        moves = reconciliation.Movements(fills=Decimal("100"), receipts=Decimal("1000"),
                                         transfers_out=Decimal("200"), transfers_in=Decimal("50"))
        result = reconciliation.reconcile(Decimal("5000"), Decimal("5750"), moves, Decimal("0.5"))
        self.assertEqual(result["expected"], 5750.0)
        self.assertEqual(result["variance"], 0.0)


class StockServiceTests(unittest.TestCase):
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
        self.main = setup_service.create_tank(self.db, TENANT_A, TankCreate(code="Сав-01", capacity_l=60000))
        self.service = setup_service.create_tank(self.db, TENANT_A, TankCreate(code="Сав-02", capacity_l=20000))
        setup_service.upload_chart(self.db, TENANT_A, self.main.id, [[0, 0], [300, 60000]], person())

    def tearDown(self):
        self.db.close()

    def dip(self, tank, litres, at, tenant=TENANT_A):
        row = FuelTankDip(**tenant, tank_id=tank.id, measured_at=at, litres=litres, source="phone")
        self.db.add(row)
        self.db.commit()
        return row

    def fill(self, litres, at, meter, tank=None, user=None):
        row, _ = transaction_service.create_fill(
            self.db, TENANT_A,
            FillCreate(equipment_id=self.truck.id, tank_id=(tank or self.main).id, litres=litres, hour_meter=meter, occurred_at=at),
            user or person(), NOW,
        )
        return row

    # --- reconciliation ---------------------------------------------

    def test_daily_reconciliation_uses_first_dip_of_the_day(self):
        self.dip(self.main, 10000, DAY1_DIP)
        self.fill(405, DAY1_DIP + timedelta(hours=3), 6000)
        self.dip(self.main, 9500, DAY2_DIP)
        self.dip(self.main, 9400, DAY2_DIP + timedelta(hours=6))  # later dip the same day is not the closing one

        result = reconciliation.daily_reconciliation(self.db, TENANT_A, self.main.id, DAY2_DIP.date() + timedelta(days=1))
        self.assertEqual(result["expected"], 9595.0)
        self.assertEqual(result["measured"], 9500.0)
        self.assertEqual(result["variance"], -95.0)
        self.assertEqual(result["variance_pct"], -0.99)
        self.assertFalse(result["within_tolerance"])

    def test_void_fill_is_ignored(self):
        self.dip(self.main, 10000, DAY1_DIP)
        row = self.fill(405, DAY1_DIP + timedelta(hours=3), 6000)
        transaction_service.correct_transaction(
            self.db, TENANT_A, row.id, CorrectionRequest(reason="Давхар", void=True), person(9, role="Superintendent"), NOW
        )
        self.dip(self.main, 10000, DAY2_DIP)
        result = reconciliation.daily_reconciliation(self.db, TENANT_A, self.main.id, datetime(2026, 11, 10).date())
        self.assertEqual(result["variance"], 0.0)
        self.assertTrue(result["within_tolerance"])

    def test_transfer_moves_stock_between_tanks(self):
        self.dip(self.main, 10000, DAY1_DIP)
        self.dip(self.service, 2000, DAY1_DIP)
        delivery_service.create_transfer(
            self.db, TENANT_A,
            TransferCreate(from_tank_id=self.main.id, to_tank_id=self.service.id, litres=1000, occurred_at=DAY1_DIP + timedelta(hours=2)),
            person(), NOW,
        )
        self.dip(self.main, 9000, DAY2_DIP)
        self.dip(self.service, 3000, DAY2_DIP)
        day = datetime(2026, 11, 10).date()
        self.assertEqual(reconciliation.daily_reconciliation(self.db, TENANT_A, self.main.id, day)["variance"], 0.0)
        self.assertEqual(reconciliation.daily_reconciliation(self.db, TENANT_A, self.service.id, day)["variance"], 0.0)

    def test_transfer_to_same_tank_is_refused(self):
        with self.assertRaises(HTTPException) as ctx:
            delivery_service.create_transfer(
                self.db, TENANT_A, TransferCreate(from_tank_id=self.main.id, to_tank_id=self.main.id, litres=10), person(), NOW
            )
        self.assertEqual(ctx.exception.detail["code"], "transfer_same_tank")

    def test_book_stock_and_summary(self):
        self.dip(self.main, 10000, DAY2_DIP)
        self.fill(400, DAY2_DIP + timedelta(hours=1), 6000)
        book = reconciliation.book_stock(self.db, TENANT_A, self.main.id, NOW)
        self.assertEqual(book["book_litres"], 9600.0)

        # 700 L dispensed in each of the last 7 full days -> 100 L/day average
        for offset in range(1, 8):
            self.fill(100, NOW - timedelta(days=offset), 5000 - offset * 10)
        summary = reconciliation.site_summary(self.db, TENANT_A, NOW)
        self.assertEqual(summary["daily_avg_dispensed"], 100.0)
        self.assertEqual(summary["tanks_total"], 2)
        self.assertEqual(reconciliation.site_summary(self.db, TENANT_B, NOW)["tanks_total"], 0)

    def test_history_marks_days_without_a_dip(self):
        self.dip(self.main, 10000, DAY1_DIP)
        self.dip(self.main, 10000, DAY2_DIP)
        history = reconciliation.history(self.db, TENANT_A, self.main.id, 3, NOW)
        self.assertFalse(history[0].get("missing", False))
        self.assertTrue(history[1]["missing"])
        self.assertTrue(history[1]["first_dip"])  # the tank's first dip: nothing to balance against yet
        self.assertTrue(history[2]["missing"])
        self.assertFalse(history[2]["first_dip"])

    def test_first_day_closes_at_the_next_dip_of_the_day(self):
        self.dip(self.main, 10000, DAY2_DIP)
        self.fill(400, DAY2_DIP + timedelta(hours=1), 6000)
        self.dip(self.main, 9600, DAY2_DIP + timedelta(hours=2))
        result = reconciliation.daily_reconciliation(self.db, TENANT_A, self.main.id, datetime(2026, 11, 10).date())
        self.assertIsNotNone(result)
        self.assertEqual(result["opening"], 10000.0)
        self.assertEqual(result["fills"], 400.0)
        self.assertEqual(result["variance"], 0.0)

    # --- deliveries ---------------------------------------------------

    def test_delivery_uses_dips_and_flags_a_short_delivery(self):
        request = dict(tank_id=self.main.id, before_cm=50, after_cm=140, invoiced_l=18100)
        preview = delivery_service.preview(self.db, TENANT_A, DeliveryPreviewRequest(**request), NOW)
        self.assertEqual(preview["before_litres"], 10000.0)
        self.assertEqual(preview["after_litres"], 28000.0)
        self.assertEqual(preview["received"], 18000.0)
        self.assertEqual(preview["difference"], -100.0)
        self.assertFalse(preview["within_tolerance"])

        with self.assertRaises(HTTPException) as ctx:
            delivery_service.create(self.db, TENANT_A, DeliveryCreate(**request, supplier="Нийлүүлэгч А", reference="INV-1"), person(), NOW)
        self.assertEqual(ctx.exception.detail["code"], "confirmation_required")

        row = delivery_service.create(
            self.db, TENANT_A,
            DeliveryCreate(**request, supplier="Нийлүүлэгч А", reference="INV-1", vehicle_plate="23-45 УБА", confirmed=True),
            person(), NOW,
        )
        self.assertEqual(float(row.litres), 18000.0)
        self.assertEqual(row.flags, [rules.FLAG_DELIVERY_SHORT])
        self.assertEqual(row.status, "needs_review")
        self.assertEqual(self.db.query(FuelTankDip).filter_by(tank_id=self.main.id).count(), 2)

        # The delivery period balances exactly: received = after − before.
        period = reconciliation.latest_period(self.db, TENANT_A, self.main.id)
        self.assertEqual(period["variance"], 0.0)

    def test_delivery_within_tolerance_is_validated(self):
        row = delivery_service.create(
            self.db, TENANT_A,
            DeliveryCreate(tank_id=self.main.id, before_cm=50, after_cm=140, invoiced_l=18050,
                           supplier="Нийлүүлэгч А", reference="INV-2", confirmed=True),
            person(), NOW,
        )
        self.assertEqual(row.flags, [])
        self.assertEqual(row.status, "validated")

    def test_delivery_uses_recent_last_dip_or_asks_for_one(self):
        with self.assertRaises(HTTPException) as ctx:
            delivery_service.preview(self.db, TENANT_A, DeliveryPreviewRequest(tank_id=self.main.id, after_cm=140, invoiced_l=1000), NOW)
        self.assertEqual(ctx.exception.detail["code"], "dip_before_required")

        self.dip(self.main, 10000, NOW - timedelta(hours=1))
        preview = delivery_service.preview(self.db, TENANT_A, DeliveryPreviewRequest(tank_id=self.main.id, after_cm=140, invoiced_l=18000), NOW)
        self.assertEqual(preview["before_source"], "dip")
        self.assertEqual(preview["received"], 18000.0)

    # --- end of shift --------------------------------------------------

    def test_shift_close_needs_a_closing_dip(self):
        attendant = person()
        self.dip(self.main, 10000, DAY2_DIP)
        self.fill(405, NOW - timedelta(hours=2), 6000, user=attendant)

        current = shift_service.current_shift(self.db, TENANT_A, attendant, NOW)
        self.assertEqual(current["fills"], 1)
        self.assertFalse(current["can_close"])
        self.assertTrue(current["lines"][0]["needs_closing_dip"])
        with self.assertRaises(HTTPException) as ctx:
            shift_service.close_shift(self.db, TENANT_A, ShiftCloseRequest(), attendant, NOW)
        self.assertEqual(ctx.exception.detail["code"], "closing_dip_required")

        self.dip(self.main, 9590, NOW - timedelta(minutes=5))
        current = shift_service.current_shift(self.db, TENANT_A, attendant, NOW)
        self.assertTrue(current["can_close"])
        line = current["lines"][0]
        self.assertEqual(line["expected"], 9595.0)
        self.assertEqual(line["variance"], -5.0)
        self.assertTrue(line["within_tolerance"])

        closed = shift_service.close_shift(self.db, TENANT_A, ShiftCloseRequest(), attendant, NOW)
        self.assertEqual(closed.fills, 1)
        # The next shift starts at this close.
        self.assertEqual(shift_service.shift_start(self.db, TENANT_A, attendant, NOW + timedelta(hours=1)), NOW)
        self.assertEqual(shift_service.current_shift(self.db, TENANT_A, attendant, NOW + timedelta(hours=1))["fills"], 0)

    def test_shift_counts_only_the_attendants_own_fills(self):
        self.dip(self.main, 10000, DAY2_DIP)
        self.fill(405, NOW - timedelta(hours=2), 6000, user=person(7))
        self.fill(300, NOW - timedelta(hours=1), 6010, user=person(8, "О.Сараа"))
        current = shift_service.current_shift(self.db, TENANT_A, person(7), NOW)
        self.assertEqual(current["fills"], 1)
        self.assertEqual(current["litres"], 405.0)
        # The tank balance still counts both attendants' fills.
        self.assertEqual(current["lines"][0]["fills"], 705.0)


if __name__ == "__main__":
    unittest.main()
