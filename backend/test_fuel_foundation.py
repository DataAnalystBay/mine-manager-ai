"""
Fuel Management V1, Phase 1: tenant isolation, fill rules,
corrections, dips, roles and module licensing.

Run from backend/:
    python -m unittest test_fuel_foundation -v
"""

from __future__ import annotations

import unittest
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import patch

from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.auth.dependencies import (
    VALID_ROLES,
    normalize_role,
    require_administrator,
    require_fuel_recorder,
    require_fuel_supervisor,
)
from app.database import Base
from app.models.company import CompanySettings
from app.models.mine import MineSettings
from app.models.fuel import FuelTransaction, FuelTransactionRevision
from app.schemas.equipment import EquipmentCreate
from app.schemas.fuel import (
    CorrectionRequest,
    DipCreate,
    FillCheckRequest,
    FillCreate,
    PriceCreate,
    TankCreate,
)
from app.services import module_license_service as licensing
from app.services.equipment_service import create_equipment, list_equipment
from app.services.fuel import dip_service, setup_service, transaction_service
from app.services.fuel import validation as rules
from app.services.fuel.calibration import CalibrationError, dip_to_litres, parse_chart_csv


UTC = timezone.utc
NOW = datetime(2026, 11, 10, 2, 0, tzinfo=UTC)  # 10:00 in Ulaanbaatar

TENANT_A = {"company_id": 1, "mine_id": 1}
TENANT_B = {"company_id": 2, "mine_id": 2}

TABLES = (
    "company_settings",
    "mine_settings",
    "mine_modules",
    "equipment",
    "fuel_tanks",
    "fuel_tank_calibrations",
    "fuel_prices",
    "fuel_settings",
    "fuel_transactions",
    "fuel_telematics_readings",
    "fuel_transaction_revisions",
    "fuel_tank_dips",
)


def attendant(user_id: int = 7, name: str = "Д.Ганаа"):
    return SimpleNamespace(id=user_id, full_name=name, email="ganaa@example.test", role="Fuel Attendant")


# ------------------------------------------------------------
# Pure rules
# ------------------------------------------------------------

class FillRuleTests(unittest.TestCase):
    truck = rules.EquipmentInfo(fuel_tank_l=Decimal("450"), usage_meter="hours", baseline_lph=Decimal("32"))

    def check(self, litres="405", meter="6399.6", previous=None, nearby=(), occurred=NOW, broken=False):
        return rules.check_fill(
            fill=rules.FillInput(
                occurred_at=occurred,
                litres=Decimal(litres),
                meter=Decimal(meter) if meter is not None else None,
                meter_broken=broken,
            ),
            equipment=self.truck,
            previous=previous,
            nearby=list(nearby),
            rules=rules.FillRules(),
            now=NOW,
        )

    def prior(self, meter="6388.2", hours_ago=11.4, litres="390"):
        return rules.PriorFill(
            occurred_at=NOW - timedelta(hours=hours_ago),
            litres=Decimal(litres),
            meter=Decimal(meter),
        )

    def test_rate_since_last_fill_matches_target_design(self):
        result = self.check(previous=self.prior())
        self.assertFalse(result.blocked)
        self.assertEqual(result.flags, [])
        self.assertEqual(result.status, "validated")
        self.assertEqual(result.meter_since_last, Decimal("11.4"))
        self.assertEqual(result.rate_since_last, Decimal("35.5"))

    def test_over_tank_capacity_is_blocked(self):
        result = self.check(litres="520")
        self.assertTrue(result.blocked)
        self.assertEqual(result.block_code, rules.BLOCK_OVER_TANK_CAPACITY)

    def test_zero_litres_is_blocked(self):
        self.assertEqual(self.check(litres="0").block_code, rules.BLOCK_LITRES_NOT_POSITIVE)

    def test_missing_meter_is_blocked_unless_marked_broken(self):
        self.assertEqual(self.check(meter=None).block_code, rules.BLOCK_METER_REQUIRED)
        broken = self.check(meter=None, broken=True)
        self.assertFalse(broken.blocked)
        self.assertEqual(broken.flags, [rules.FLAG_METER_BROKEN])
        self.assertIsNone(broken.rate_since_last)

    def test_future_fill_is_blocked(self):
        self.assertEqual(
            self.check(occurred=NOW + timedelta(hours=1)).block_code,
            rules.BLOCK_IN_FUTURE,
        )

    def test_meter_not_moving_and_backwards_need_review(self):
        same = self.check(meter="6388.2", previous=self.prior())
        self.assertEqual(same.flags, [rules.FLAG_METER_NOT_MOVING])
        self.assertEqual(same.status, "needs_review")
        back = self.check(meter="6300.0", previous=self.prior())
        self.assertEqual(back.flags, [rules.FLAG_METER_BACKWARDS])

    def test_duplicate_inside_window_only(self):
        near = rules.PriorFill(occurred_at=NOW - timedelta(minutes=4), litres=Decimal("405"), meter=None)
        far = rules.PriorFill(occurred_at=NOW - timedelta(minutes=30), litres=Decimal("405"), meter=None)
        self.assertIn(rules.FLAG_POSSIBLE_DUPLICATE, self.check(nearby=[near]).flags)
        self.assertNotIn(rules.FLAG_POSSIBLE_DUPLICATE, self.check(nearby=[far]).flags)

    def test_late_entry(self):
        late = self.check(occurred=NOW - timedelta(hours=30))
        self.assertIn(rules.FLAG_LATE_ENTRY, late.flags)

    def test_km_meter_reports_litres_per_100_km(self):
        pickup = rules.EquipmentInfo(fuel_tank_l=Decimal("80"), usage_meter="km")
        result = rules.check_fill(
            fill=rules.FillInput(occurred_at=NOW, litres=Decimal("42"), meter=Decimal("10300")),
            equipment=pickup,
            previous=rules.PriorFill(occurred_at=NOW - timedelta(days=1), litres=Decimal("40"), meter=Decimal("10000")),
            nearby=[],
            rules=rules.FillRules(),
            now=NOW,
        )
        self.assertEqual(result.rate_unit, "l_per_100km")
        self.assertEqual(result.rate_since_last, Decimal("14.0"))


class CalibrationTests(unittest.TestCase):
    def test_parse_csv_with_header_semicolons_and_decimal_comma(self):
        points = parse_chart_csv("cm;litres\n0;0\n100;20000\n200;41000,5\n")
        self.assertEqual(points, [[0.0, 0.0], [100.0, 20000.0], [200.0, 41000.5]])

    def test_interpolates_between_rows(self):
        self.assertEqual(dip_to_litres([[0, 0], [100, 20000], [200, 41000]], 150), 30500.0)

    def test_reading_outside_chart_is_refused(self):
        with self.assertRaises(CalibrationError) as ctx:
            dip_to_litres([[10, 100], [200, 41000]], 250)
        self.assertEqual(ctx.exception.code, "dip_outside_chart")

    def test_litres_going_down_is_refused(self):
        with self.assertRaises(CalibrationError):
            parse_chart_csv("0,0\n100,500\n150,400\n")


# ------------------------------------------------------------
# Roles
# ------------------------------------------------------------

class FuelRoleTests(unittest.TestCase):
    def user(self, role):
        return SimpleNamespace(role=role)

    def test_fuel_attendant_is_a_valid_role(self):
        self.assertIn(normalize_role("Fuel Attendant"), VALID_ROLES)

    def test_attendant_records_but_cannot_correct_or_change_setup(self):
        self.assertTrue(require_fuel_recorder(self.user("Fuel Attendant")))
        with self.assertRaises(HTTPException) as ctx:
            require_fuel_supervisor(self.user("Fuel Attendant"))
        self.assertEqual(ctx.exception.status_code, 403)
        with self.assertRaises(HTTPException):
            require_administrator(self.user("Fuel Attendant"))

    def test_viewer_cannot_record(self):
        with self.assertRaises(HTTPException) as ctx:
            require_fuel_recorder(self.user("Viewer"))
        self.assertEqual(ctx.exception.status_code, 403)

    def test_superintendent_can_correct(self):
        self.assertTrue(require_fuel_supervisor(self.user("Superintendent")))


# ------------------------------------------------------------
# Database-backed services
# ------------------------------------------------------------

class FuelServiceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.engine = create_engine(
            "sqlite://",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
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
        self.db.add_all([
            CompanySettings(id=1, company_name="Company A"),
            CompanySettings(id=2, company_name="Company B"),
        ])
        self.db.add_all([
            MineSettings(id=1, company_id=1, mine_name="Pit A"),
            MineSettings(id=2, company_id=2, mine_name="Pit B"),
        ])
        self.db.commit()

        self.truck = create_equipment(
            self.db, TENANT_A,
            EquipmentCreate(code="mt86-01", model="MT86", equipment_class="haul_truck",
                            fuel_tank_l=450, baseline_lph=32, baseline_source="manufacturer"),
        )
        self.tank = setup_service.create_tank(
            self.db, TENANT_A, TankCreate(code="Сав-02", kind="service", capacity_l=20000)
        )

    def tearDown(self):
        self.db.close()

    def fill(self, litres=405, meter=6399.6, when=NOW, tenant=TENANT_A, user=None, **extra):
        return transaction_service.create_fill(
            self.db, tenant,
            FillCreate(equipment_id=self.truck.id, tank_id=self.tank.id, litres=litres,
                       hour_meter=meter, occurred_at=when, source="phone", **extra),
            user or attendant(), NOW,
        )

    # --- licensing -------------------------------------------------

    def test_core_is_implicit_and_fuel_is_off_until_enabled(self):
        self.assertEqual(licensing.enabled_modules(self.db, 1, 1), {"core": True, "fuel": False, "dispatch": False})
        with self.assertRaises(HTTPException) as ctx:
            licensing.ensure_module_enabled(self.db, TENANT_A, "fuel")
        self.assertEqual(ctx.exception.status_code, 403)

        licensing.enable_module(self.db, 1, 1, "fuel")
        self.assertTrue(licensing.is_module_enabled(self.db, 1, 1, "fuel"))
        self.assertFalse(licensing.is_module_enabled(self.db, 2, 2, "fuel"))

    def test_require_module_dependency_uses_the_callers_tenant(self):
        dependency = licensing.require_module("fuel")
        with patch.object(licensing, "resolve_authenticated_tenant", return_value=TENANT_A):
            with self.assertRaises(HTTPException):
                dependency(db=self.db, current_user=attendant())
            licensing.enable_module(self.db, 1, 1, "fuel")
            self.assertEqual(dependency(db=self.db, current_user=attendant()), TENANT_A)

    # --- tenant isolation -----------------------------------------

    def test_other_tenant_sees_nothing(self):
        row, _ = self.fill()
        self.assertEqual(transaction_service.list_transactions(self.db, TENANT_B)["total"], 0)
        self.assertEqual(list_equipment(self.db, TENANT_B), [])
        self.assertEqual(setup_service.list_tanks(self.db, TENANT_B), [])
        with self.assertRaises(HTTPException) as ctx:
            transaction_service.get_transaction(self.db, TENANT_B, row.id)
        self.assertEqual(ctx.exception.status_code, 404)

    def test_other_tenants_machine_cannot_be_used(self):
        with self.assertRaises(HTTPException) as ctx:
            self.fill(tenant=TENANT_B)
        self.assertEqual(ctx.exception.status_code, 404)

    # --- fills -----------------------------------------------------

    def test_fill_saves_attendant_and_rate_since_last(self):
        self.fill(litres=390, meter=6388.2, when=NOW - timedelta(hours=11.4))
        row, check = self.fill()
        self.assertEqual(row.attendant_name, "Д.Ганаа")
        self.assertEqual(row.status, "validated")
        self.assertEqual(check["rate_since_last"], 35.5)
        self.assertEqual(self.truck.code, "MT86-01")

        listing = transaction_service.list_transactions(self.db, TENANT_A)
        self.assertEqual(listing["total"], 2)
        self.assertEqual(listing["items"][0]["meter_since_last"], 11.4)
        self.assertEqual(listing["summary"]["litres"], 795.0)

    def test_blocked_fill_is_not_saved(self):
        with self.assertRaises(HTTPException) as ctx:
            self.fill(litres=520)
        self.assertEqual(ctx.exception.status_code, 422)
        self.assertEqual(ctx.exception.detail["code"], rules.BLOCK_OVER_TANK_CAPACITY)
        self.assertEqual(self.db.query(FuelTransaction).count(), 0)

    def test_duplicate_is_flagged_for_review(self):
        self.fill(meter=6399.6, when=NOW - timedelta(minutes=4))
        row, _ = self.fill(meter=6399.6)
        self.assertEqual(row.status, "needs_review")
        self.assertIn(rules.FLAG_POSSIBLE_DUPLICATE, row.flags)
        self.assertIn(rules.FLAG_METER_NOT_MOVING, row.flags)

    def test_check_does_not_save(self):
        result = transaction_service.check_fill(
            self.db, TENANT_A,
            FillCheckRequest(equipment_id=self.truck.id, tank_id=self.tank.id, litres=405, hour_meter=6399.6),
            NOW,
        )
        self.assertFalse(result["blocked"])
        self.assertEqual(self.db.query(FuelTransaction).count(), 0)

    def test_cost_uses_the_price_of_each_fill_day(self):
        setup_service.create_price(self.db, TENANT_A, PriceCreate(price_per_l=3100, effective_from="2026-10-01"), attendant())
        setup_service.create_price(self.db, TENANT_A, PriceCreate(price_per_l=3150, effective_from="2026-11-01"), attendant())
        self.fill(litres=100, meter=6000, when=datetime(2026, 10, 20, 2, 0, tzinfo=UTC))
        self.fill(litres=200, meter=6100, when=NOW)
        summary = transaction_service.list_transactions(self.db, TENANT_A)["summary"]
        self.assertEqual(summary["cost"], 100 * 3100 + 200 * 3150)
        self.assertEqual(summary["price_per_l"], 3150.0)

    # --- corrections ----------------------------------------------

    def test_correction_needs_a_reason_and_keeps_the_original(self):
        row, _ = self.fill(litres=420)
        with self.assertRaises(Exception):
            CorrectionRequest(reason=" ", litres=260)

        supervisor = SimpleNamespace(id=9, full_name="С.Бат", email="bat@example.test", role="Superintendent")
        corrected = transaction_service.correct_transaction(
            self.db, TENANT_A, row.id,
            CorrectionRequest(reason="Бичих алдаа, насосны зурагтай тулгасан", litres=260),
            supervisor, NOW,
        )
        self.assertEqual(float(corrected.litres), 260.0)
        self.assertEqual(corrected.status, "corrected")

        revision = self.db.query(FuelTransactionRevision).one()
        self.assertEqual(revision.before["litres"], 420.0)
        self.assertEqual(revision.after["litres"], 260.0)
        self.assertEqual(revision.changed_by_name, "С.Бат")

        history = transaction_service.transaction_history(self.db, TENANT_A, row.id)
        self.assertEqual([h["kind"] for h in history], ["corrected", "created"])
        self.assertEqual(history[0]["changes"]["litres"], {"from": 420.0, "to": 260.0})
        self.assertEqual(history[1]["changes"]["litres"]["to"], 420.0)

    def test_correction_cannot_break_the_rules(self):
        row, _ = self.fill()
        supervisor = SimpleNamespace(id=9, full_name="С.Бат", email=None, role="Superintendent")
        with self.assertRaises(HTTPException) as ctx:
            transaction_service.correct_transaction(
                self.db, TENANT_A, row.id, CorrectionRequest(reason="test", litres=600), supervisor, NOW,
            )
        self.assertEqual(ctx.exception.detail["code"], rules.BLOCK_OVER_TANK_CAPACITY)

    def test_voided_fill_drops_out_of_lists(self):
        row, _ = self.fill()
        supervisor = SimpleNamespace(id=9, full_name="С.Бат", email=None, role="Superintendent")
        transaction_service.correct_transaction(
            self.db, TENANT_A, row.id, CorrectionRequest(reason="Давхар бүртгэл", void=True), supervisor, NOW,
        )
        self.assertEqual(transaction_service.list_transactions(self.db, TENANT_A)["total"], 0)

    # --- today -----------------------------------------------------

    def test_today_lists_only_the_attendants_own_fills(self):
        self.fill(user=attendant(7, "Д.Ганаа"))
        self.fill(meter=6500, user=attendant(8, "О.Сараа"), when=NOW - timedelta(minutes=30))
        today = transaction_service.today_for_user(self.db, TENANT_A, attendant(7), NOW)
        self.assertEqual(today["fills"], 1)
        self.assertEqual(today["items"][0]["attendant_name"], "Д.Ганаа")

    # --- dips ------------------------------------------------------

    def test_dip_converts_cm_with_the_current_chart(self):
        setup_service.upload_chart(self.db, TENANT_A, self.tank.id, [[0, 0], [100, 10000], [200, 20000]], attendant())
        dip = dip_service.record_dip(self.db, TENANT_A, DipCreate(tank_id=self.tank.id, dip_cm=112.4), attendant(), NOW)
        self.assertEqual(float(dip.litres), 11240.0)
        self.assertEqual(dip.calibration_version, 1)

        setup_service.upload_chart(self.db, TENANT_A, self.tank.id, [[0, 0], [200, 21000]], attendant())
        tank = setup_service.serialize_tank(self.db, TENANT_A, self.tank)
        self.assertEqual(tank["chart_version"], 2)
        self.assertEqual(tank["last_dip"]["litres"], 11240.0)

    def test_dip_without_chart_or_outside_chart_is_refused(self):
        with self.assertRaises(HTTPException) as ctx:
            dip_service.record_dip(self.db, TENANT_A, DipCreate(tank_id=self.tank.id, dip_cm=50), attendant(), NOW)
        self.assertEqual(ctx.exception.detail["code"], "chart_missing")

        setup_service.upload_chart(self.db, TENANT_A, self.tank.id, [[10, 100], [200, 20000]], attendant())
        with self.assertRaises(HTTPException) as ctx:
            dip_service.record_dip(self.db, TENANT_A, DipCreate(tank_id=self.tank.id, dip_cm=250), attendant(), NOW)
        self.assertEqual(ctx.exception.detail["code"], "dip_outside_chart")

    # --- first day -------------------------------------------------

    def test_setup_progress_counts_what_is_done(self):
        progress = setup_service.setup_progress(self.db, TENANT_A, None, NOW)
        steps = {s["key"]: s for s in progress["steps"]}
        self.assertTrue(steps["equipment"]["done"])
        self.assertFalse(steps["tanks_and_charts"]["done"])
        self.assertFalse(steps["price"]["done"])
        self.assertTrue(steps["history_import"]["available"])  # Phase 2: Excel import is live
        self.assertEqual(progress["baseline_days_collected"], 0)
        self.assertEqual(len(progress["daily"]), 14)
        self.assertTrue(all(day["litres"] is None for day in progress["daily"]))

        self.fill()
        progress = setup_service.setup_progress(self.db, TENANT_A, None, NOW)
        self.assertEqual(progress["baseline_days_collected"], 1)
        self.assertEqual(progress["daily"][-1]["litres"], 405.0)


if __name__ == "__main__":
    unittest.main()
