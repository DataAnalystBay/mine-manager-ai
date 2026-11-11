"""
Fuel Phase 4: actions, measured savings and the Executive Actions mirror.

Run from backend/:
    python -m unittest test_fuel_actions -v
"""

from __future__ import annotations

import unittest
from datetime import date, datetime, timedelta, timezone
from types import SimpleNamespace

from fastapi import HTTPException
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import Base
from app.models.auth_company import Company
from app.models.company import CompanySettings
from app.models.executive_action import ExecutiveAction
from app.models.fuel import FuelAnomaly, FuelPrice, FuelTransaction
from app.models.mine import MineSettings
from app.models.user import User
from app.schemas.equipment import EquipmentCreate
from app.schemas.fuel import TankCreate
from app.services.equipment_service import create_equipment
from app.services.fuel import action_service, anomaly_service, setup_service

UTC = timezone.utc
NOW = datetime(2026, 11, 25, 2, 0, tzinfo=UTC)  # 11-25 10:00 Ulaanbaatar

TENANT_A = {"company_id": 1, "mine_id": 1}
TENANT_B = {"company_id": 2, "mine_id": 2}

TABLES = (
    "public.companies",
    "public.users",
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
    "fuel_tank_dips",
    "fuel_anomalies",
    "fuel_actions",
    "executive_actions",
)


def person(user_id=9, role="Superintendent", name="С.Бат", company_id=1):
    return SimpleNamespace(id=user_id, full_name=name, email=f"u{user_id}@example.test", role=role, company_id=company_id)


def local(day, hour=8):
    return datetime(2026, 11, day, hour, 0, tzinfo=UTC) - timedelta(hours=8)


def create(**values):
    values.setdefault("title", "Check the air filter")
    return SimpleNamespace(model_dump=lambda exclude_unset=True: dict(values))


def update(**values):
    return SimpleNamespace(model_dump=lambda exclude_unset=True: dict(values))


class ActionServiceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)

        @event.listens_for(cls.engine, "connect")
        def attach_public(dbapi_connection, _record):
            dbapi_connection.execute("ATTACH DATABASE ':memory:' AS public")

        for name in TABLES:
            Base.metadata.tables[name].create(cls.engine)
        cls.Session = sessionmaker(bind=cls.engine)

    @classmethod
    def tearDownClass(cls):
        cls.engine.dispose()

    def setUp(self):
        anomaly_service._LAST_RUN.clear()
        self.db = self.Session()
        for name in reversed(TABLES):
            self.db.execute(Base.metadata.tables[name].delete())
        self.db.add_all([CompanySettings(id=1, company_name="A"), CompanySettings(id=2, company_name="B")])
        self.db.add_all([MineSettings(id=1, company_id=1, mine_name="Pit A"), MineSettings(id=2, company_id=2, mine_name="Pit B")])
        self.db.add_all([
            Company(id=1, company_name="A", mine_name="Pit A", is_active=True),
            Company(id=2, company_name="B", mine_name="Pit B", is_active=True),
        ])
        self.db.add_all([
            User(id=5, company_id=1, email="enkh@example.test", full_name="Б.Энх", role="Superintendent", hashed_password="x", is_active=True),
            User(id=6, company_id=2, email="other@example.test", full_name="Other", role="Superintendent", hashed_password="x", is_active=True),
        ])
        self.db.commit()
        self.tank = setup_service.create_tank(self.db, TENANT_A, TankCreate(code="Сав-01", capacity_l=60000))
        self.truck = create_equipment(self.db, TENANT_A, EquipmentCreate(
            code="MT86-04", equipment_class="haul_truck", fuel_tank_l=450, baseline_lph=32, baseline_source="manual"))
        self.db.add(FuelPrice(**TENANT_A, fuel_type="diesel", price_per_l=3150, effective_from=date(2026, 10, 1)))
        self.db.commit()

    def tearDown(self):
        self.db.close()

    def fills(self, days, litres_for):
        for index, day in enumerate(days):
            self.db.add(FuelTransaction(**TENANT_A, txn_type="fill", occurred_at=local(day), equipment_id=self.truck.id,
                                        tank_id=self.tank.id, litres=litres_for(day), hour_meter=1000 + index * 10,
                                        status="validated", flags=[], source="web", attendant_user_id=7 + day % 2))
        self.db.commit()

    def high_case(self):
        self.fills(range(1, 25), lambda day: 430 if day <= 12 else 320)
        anomaly_service.detect(self.db, TENANT_A, datetime(2026, 11, 13, 2, 0, tzinfo=UTC))
        return self.db.query(FuelAnomaly).filter_by(kind="lph_above_baseline").one()

    # --- create ------------------------------------------------------

    def test_create_from_a_case_sets_defaults_and_mirrors(self):
        case = self.high_case()
        action = action_service.create_action(self.db, TENANT_A, create(anomaly_id=case.id, owner_user_id=5, owner_team="Засвар",
                                                                         due_date=date(2026, 11, 28)), person(), NOW)
        self.assertEqual((action.savings_type, action.subject_type, action.subject_code), ("fuel_rate", "equipment", "MT86-04"))
        self.assertEqual(float(action.expected_litres_month), 3300.0)      # (43 − 32) L/h × 10 h/day × 30
        self.assertEqual(float(action.expected_cost), 3300 * 3150)
        self.assertEqual((action.owner_name, action.owner_team), ("Б.Энх", "Засвар"))
        self.assertEqual(self.db.get(FuelAnomaly, case.id).status, "investigating")

        mirror = self.db.get(ExecutiveAction, action.executive_action_id)
        self.assertEqual((mirror.kpi_key, mirror.status, mirror.source, mirror.priority), ("fuel", "open", "fuel", "high"))
        self.assertEqual(mirror.action_key, f"fuel-action-{action.id}")
        self.assertIn("estimate", mirror.expected_benefit)
        action_service.update_action(self.db, TENANT_A, action.id, update(status="in_progress"), person(), NOW)
        self.assertEqual(self.db.get(ExecutiveAction, action.executive_action_id).priority, "high")  # kept on update

    def test_owner_must_be_in_the_same_company(self):
        with self.assertRaises(HTTPException) as ctx:
            action_service.create_action(self.db, TENANT_A, create(owner_user_id=6), person(), NOW)
        self.assertEqual(ctx.exception.detail["code"], "owner_unknown")
        typed = action_service.create_action(self.db, TENANT_A, create(owner_name="Г.Төмөр", owner_team="Ээлжийн ахлах"), person(), NOW)
        self.assertEqual((typed.owner_user_id, typed.owner_name), (None, "Г.Төмөр"))

    # --- measured savings ----------------------------------------------

    def test_saving_needs_seven_days_of_fills_after_the_work(self):
        self.fills(range(1, 25), lambda day: 430 if day <= 12 else 320)
        action = action_service.create_action(self.db, TENANT_A, create(equipment_id=self.truck.id, savings_type="fuel_rate",
                                                                         started_on=date(2026, 11, 12)), person(), NOW)
        early = action_service.update_action(self.db, TENANT_A, action.id, update(done_on=date(2026, 11, 20)), person(), NOW)
        self.assertEqual(early.status, "measuring")
        self.assertEqual(early.measurement["after_days"], 5)
        self.assertFalse(early.measurement["ready"])
        with self.assertRaises(HTTPException) as ctx:
            action_service.verify(self.db, TENANT_A, action.id, SimpleNamespace(amount=None, note=None), person(3, "Mine Manager"), NOW)
        self.assertEqual(ctx.exception.detail["code"], "measurement_not_ready")

    def test_verified_saving_is_before_minus_after_times_hours(self):
        self.fills(range(1, 25), lambda day: 430 if day <= 12 else 320)
        action = action_service.create_action(self.db, TENANT_A, create(equipment_id=self.truck.id, savings_type="fuel_rate",
                                                                         started_on=date(2026, 11, 12)), person(), NOW)
        done = action_service.update_action(self.db, TENANT_A, action.id, update(done_on=date(2026, 11, 13)), person(), NOW)
        m = done.measurement
        self.assertEqual((m["before_rate"], m["after_rate"], m["after_hours"], m["after_days"]), (43.0, 32.0, 120.0, 12))
        self.assertTrue(m["ready"])
        self.assertEqual(m["litres"], 1320.0)                      # (43 − 32) × 120 h
        self.assertEqual(m["cost"], 1320 * 3150)

        manager = person(3, "Mine Manager", "Э.Дорж")
        verified = action_service.verify(self.db, TENANT_A, action.id, SimpleNamespace(amount=None, note="Шүүр сольсон"), manager, NOW)
        self.assertEqual((verified.status, float(verified.verified_litres), float(verified.verified_cost)), ("verified", 1320.0, 1320 * 3150))
        self.assertEqual(verified.verified_by_name, "Э.Дорж")
        self.assertEqual(self.db.get(ExecutiveAction, verified.executive_action_id).status, "completed")
        self.assertEqual(self.db.get(ExecutiveAction, verified.executive_action_id).priority, "medium")  # no source case

        summary = action_service.summary(self.db, TENANT_A, NOW)
        self.assertEqual((summary["verified_count"], summary["verified_cost"]), (1, 1320 * 3150))
        with self.assertRaises(HTTPException) as ctx:
            action_service.update_action(self.db, TENANT_A, action.id, update(title="x"), person(), NOW)
        self.assertEqual(ctx.exception.status_code, 409)

    def test_one_off_and_data_check_actions(self):
        self.db.add(FuelTransaction(**TENANT_A, txn_type="delivery", occurred_at=local(20, 10), tank_id=self.tank.id,
                                    litres=17800, invoiced_l=18000, supplier="Нийлүүлэгч Б", reference="INV-1",
                                    flags=["delivery_short"], status="needs_review", source="web"))
        self.db.commit()
        anomaly_service.detect(self.db, TENANT_A, NOW)
        case = self.db.query(FuelAnomaly).filter_by(kind="delivery_difference").one()
        claim = action_service.create_action(self.db, TENANT_A, create(title="Claim 200 L", anomaly_id=case.id), person(), NOW)
        self.assertEqual((claim.savings_type, float(claim.expected_cost), claim.expected_period), ("one_off", 200 * 3150, "one_off"))
        action_service.update_action(self.db, TENANT_A, claim.id, update(done_on=date(2026, 11, 25)), person(), NOW)
        manager = person(3, "Mine Manager")
        with self.assertRaises(HTTPException):
            action_service.verify(self.db, TENANT_A, claim.id, SimpleNamespace(amount=None, note=None), manager, NOW)
        paid = action_service.verify(self.db, TENANT_A, claim.id, SimpleNamespace(amount=628000, note="Кредит нот"), manager, NOW)
        self.assertEqual(float(paid.verified_cost), 628000)

        check = action_service.create_action(self.db, TENANT_A, create(title="Check unit numbers"), person(), NOW)
        self.assertEqual(check.savings_type, "none")
        with self.assertRaises(HTTPException) as ctx:
            action_service.verify(self.db, TENANT_A, check.id, SimpleNamespace(amount=None, note=None), manager, NOW)
        self.assertEqual(ctx.exception.detail["code"], "action_not_done")
        action_service.update_action(self.db, TENANT_A, check.id, update(done_on=date(2026, 11, 25)), person(), NOW)
        self.assertEqual(float(action_service.verify(self.db, TENANT_A, check.id, SimpleNamespace(amount=None, note=None), manager, NOW).verified_cost), 0)

    # --- board rules --------------------------------------------------

    def test_overdue_status_rules_cancel_and_tenants(self):
        late = action_service.create_action(self.db, TENANT_A, create(due_date=date(2026, 11, 20)), person(), NOW)
        action_service.create_action(self.db, TENANT_A, create(due_date=date(2026, 11, 30)), person(), NOW)
        summary = action_service.summary(self.db, TENANT_A, NOW)
        self.assertEqual((summary["open"], summary["overdue"]), (2, 1))
        self.assertEqual(summary["first_overdue"]["id"], late.id)

        with self.assertRaises(HTTPException) as ctx:
            action_service.update_action(self.db, TENANT_A, late.id, update(done_on=date(2026, 11, 1)), person(), NOW)
        self.assertEqual(ctx.exception.detail["code"], "date_invalid")       # before the start date
        with self.assertRaises(HTTPException):
            action_service.update_action(self.db, TENANT_A, late.id, update(done_on=date(2026, 12, 1)), person(), NOW)
        moved = action_service.update_action(self.db, TENANT_A, late.id, update(status="in_progress"), person(), NOW)
        self.assertEqual(moved.status, "in_progress")
        self.assertEqual(self.db.get(ExecutiveAction, moved.executive_action_id).status, "in_progress")

        mirror_id = moved.executive_action_id
        cancelled = action_service.update_action(self.db, TENANT_A, late.id, update(status="cancelled"), person(), NOW)
        self.assertEqual(cancelled.status, "cancelled")
        self.assertIsNone(self.db.get(ExecutiveAction, mirror_id))
        self.assertEqual(len(action_service.list_actions(self.db, TENANT_A)), 1)

        with self.assertRaises(HTTPException):
            action_service.get_action(self.db, TENANT_B, late.id)
        self.assertEqual(action_service.list_actions(self.db, TENANT_B), [])


if __name__ == "__main__":
    unittest.main()
