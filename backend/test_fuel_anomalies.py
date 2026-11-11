"""
Fuel Phase 3: anomaly detectors, explanations, investigation and closing.

Run from backend/:
    python -m unittest test_fuel_anomalies -v
"""

from __future__ import annotations

import unittest
from datetime import date, datetime, timedelta, timezone
from types import SimpleNamespace

from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import Base
from app.models.company import CompanySettings
from app.models.fuel import FuelAnomaly, FuelPrice, FuelTankDip, FuelTransaction
from app.models.mine import MineSettings
from app.schemas.equipment import EquipmentCreate
from app.schemas.fuel import TankCreate
from app.services.equipment_service import create_equipment
from app.services.fuel import anomaly_service, explanations, setup_service

UTC = timezone.utc
NOW = datetime(2026, 11, 10, 2, 0, tzinfo=UTC)  # 11-10 10:00 Ulaanbaatar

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
    "fuel_tank_dips",
    "fuel_anomalies",
)


def person(user_id=9, role="Superintendent", name="С.Бат"):
    return SimpleNamespace(id=user_id, full_name=name, email=f"u{user_id}@example.test", role=role, company_id=1)


def local(day, hour=8, minute=0):
    return datetime(2026, 11, day, hour, minute, tzinfo=UTC) - timedelta(hours=8)


def close_data(kind="explained", reason="reading_error", note=None, refs=(), visibility=None):
    return SimpleNamespace(
        kind=kind, reason=reason, note=note, visibility=visibility,
        evidence_refs=[SimpleNamespace(type=t, id=i) for t, i in refs],
    )


class ExplanationTests(unittest.TestCase):
    def test_ranking_follows_the_evidence(self):
        one_day = explanations.explain("stock_variance", {"outside_days_7": 1, "receipts": 0, "variance": -320, "variance_pct": -0.83})
        self.assertEqual(one_day["causes"][0]["code"], "reading_error")
        self.assertEqual(one_day["causes"][0]["likelihood"], "more_likely")
        self.assertEqual(one_day["close_reasons"][-1], "unexplained_watch")

        repeated = explanations.explain("stock_variance", {"outside_days_7": 4, "same_sign_days_7": 4, "receipts": 0, "variance": -300})
        self.assertEqual(repeated["causes"][0]["code"], "leak_or_chart")

        engine = explanations.explain("lph_above_baseline", {"hours_per_day": 15, "tanks": 1, "attendants": 3})
        self.assertEqual(engine["causes"][0]["code"], "engine_fault")
        self.assertEqual(engine["steps"][0], "maintenance_check")

    def test_first_step_skips_delivery_check_without_a_delivery(self):
        self.assertEqual(explanations.first_step("stock_variance", {"receipts": 0}), "redip_shift_change")
        self.assertEqual(explanations.first_step("lph_above_baseline", {}), "maintenance_check")


class AnomalyServiceTests(unittest.TestCase):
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
        anomaly_service._LAST_RUN.clear()
        self.db = self.Session()
        for name in reversed(TABLES):
            self.db.execute(Base.metadata.tables[name].delete())
        self.db.add_all([CompanySettings(id=1, company_name="A"), CompanySettings(id=2, company_name="B")])
        self.db.add_all([MineSettings(id=1, company_id=1, mine_name="Pit A"), MineSettings(id=2, company_id=2, mine_name="Pit B")])
        self.db.commit()
        self.tank = setup_service.create_tank(self.db, TENANT_A, TankCreate(code="Сав-01", capacity_l=60000))
        self.truck = create_equipment(self.db, TENANT_A, EquipmentCreate(
            code="MT86-04", equipment_class="haul_truck", fuel_tank_l=450, baseline_lph=32, baseline_source="manual"))
        self.loader = create_equipment(self.db, TENANT_A, EquipmentCreate(code="LG-01", equipment_class="loader", fuel_tank_l=250))
        self.db.add(FuelPrice(**TENANT_A, fuel_type="diesel", price_per_l=3150, effective_from=date(2026, 10, 1)))
        self.db.commit()

    def tearDown(self):
        self.db.close()

    def fill(self, unit, at, litres, meter, flags=(), attendant=7, status=None):
        row = FuelTransaction(**TENANT_A, txn_type="fill", occurred_at=at, equipment_id=unit.id, tank_id=self.tank.id,
                              litres=litres, hour_meter=meter, flags=list(flags), source="web",
                              status=status or ("needs_review" if flags else "validated"), attendant_user_id=attendant)
        self.db.add(row)
        self.db.commit()
        return row

    def dip(self, at, litres):
        row = FuelTankDip(**TENANT_A, tank_id=self.tank.id, measured_at=at, litres=litres, source="phone")
        self.db.add(row)
        self.db.commit()
        return row

    def active(self, kind=None, user=None):
        return anomaly_service.list_anomalies(self.db, TENANT_A, user or person(), "active", kind)

    # --- fuel per hour ----------------------------------------------

    def high_lph_week(self):
        for day in (1, 2):
            self.fill(self.truck, local(day), 320, 1000 + day * 10)
        rows = [self.fill(self.truck, local(day), 430, 1000 + day * 10, attendant=7 + day % 2) for day in range(3, 8)]
        return rows

    def test_fuel_per_hour_above_baseline_for_three_days(self):
        self.high_lph_week()
        result = anomaly_service.detect(self.db, TENANT_A, NOW)
        cases = self.active("lph_above_baseline")
        self.assertEqual(len(cases), 1, result)
        case = cases[0]
        self.assertEqual(case.severity, "high")             # +34 % >= 2 x 15 %
        self.assertEqual(case.params["pct"], 34)
        self.assertEqual(case.params["since"], "2026-11-03")
        self.assertEqual(float(case.est_litres), 550.0)      # (43 − 32) L/h × 10 h × 5 days
        self.assertEqual(float(case.est_cost), 550 * 3150)
        self.assertNotIn("Д.", str(case.params))             # nobody is named
        detail = anomaly_service.detail(self.db, TENANT_A, case)
        self.assertEqual(detail["explanation"]["causes"][0]["code"], "engine_fault")
        self.assertEqual(len(detail["records"]), 5)

        again = anomaly_service.detect(self.db, TENANT_A, NOW)
        self.assertEqual((again["opened"], again["updated"]), (0, 1))
        self.assertEqual(self.db.query(FuelAnomaly).filter_by(kind="lph_above_baseline").count(), 1)

    def test_case_resolves_itself_when_the_records_are_voided(self):
        rows = self.high_lph_week()
        anomaly_service.detect(self.db, TENANT_A, NOW)
        for row in rows:
            row.status = "void"
        self.db.commit()
        result = anomaly_service.detect(self.db, TENANT_A, NOW)
        self.assertEqual(result["resolved"], 1)
        case = self.db.query(FuelAnomaly).filter_by(kind="lph_above_baseline").one()
        self.assertEqual((case.status, case.close_kind), ("closed", "resolved"))
        self.assertEqual(case.history[-1]["event"], "resolved")

    def test_two_days_above_is_not_yet_a_case(self):
        for day in (1, 2):
            self.fill(self.truck, local(day), 320, 1000 + day * 10)
        for day in (3, 4):
            self.fill(self.truck, local(day), 430, 1000 + day * 10)
        anomaly_service.detect(self.db, TENANT_A, NOW)
        self.assertEqual(self.active("lph_above_baseline"), [])

    # --- stock, duplicates, meters, deliveries, late, missing dips ----

    def test_stock_variance_outside_tolerance(self):
        self.dip(local(8, 7), 10000)
        self.fill(self.truck, local(8, 10), 405, 1000)
        closing = self.dip(local(9, 7), 9500)
        anomaly_service.detect(self.db, TENANT_A, NOW)
        case = self.active("stock_variance")[0]
        self.assertEqual(case.key, f"stock_variance:{self.tank.id}:{closing.id}")
        self.assertEqual(case.severity, "medium")            # −0.99 % < 2 × 0.5 %
        self.assertEqual(case.params["variance"], -95.0)
        detail = anomaly_service.detail(self.db, TENANT_A, case)
        self.assertEqual(detail["explanation"]["causes"][0]["code"], "reading_error")
        self.assertEqual([r["type"] for r in detail["records"]], ["dip", "transaction", "dip"])

    def test_possible_duplicate_and_its_resolution(self):
        first = self.fill(self.truck, local(8, 9, 0), 380, 1200)
        self.fill(self.truck, local(8, 9, 4), 380, 1200, flags=["possible_duplicate"])
        anomaly_service.detect(self.db, TENANT_A, NOW)
        case = self.active("possible_duplicate")[0]
        self.assertTrue(case.evidence["same_meter"])
        self.assertEqual(case.params["minutes"], 4)
        detail = anomaly_service.detail(self.db, TENANT_A, case)
        self.assertEqual(detail["explanation"]["causes"][0]["code"], "double_entry")

        first.status = "void"
        self.db.commit()
        self.assertEqual(anomaly_service.detect(self.db, TENANT_A, NOW)["resolved"], 1)

    def test_meter_not_moving_is_one_case_per_unit(self):
        self.fill(self.loader, local(6), 300, 3880)
        self.fill(self.loader, local(7), 310, 3880, flags=["meter_not_moving"])
        self.fill(self.loader, local(8), 305, 3880, flags=["meter_not_moving"])
        anomaly_service.detect(self.db, TENANT_A, NOW)
        cases = self.active("meter_problem")
        self.assertEqual(len(cases), 1)
        self.assertEqual(cases[0].params["fills"], 2)
        self.assertEqual(cases[0].params["since"], "2026-11-07")
        detail = anomaly_service.detail(self.db, TENANT_A, cases[0])
        self.assertEqual(detail["explanation"]["causes"][0]["code"], "meter_faulty")

    def test_delivery_difference_and_late_entries(self):
        self.db.add(FuelTransaction(**TENANT_A, txn_type="delivery", occurred_at=local(5, 10), tank_id=self.tank.id,
                                    litres=17800, invoiced_l=18000, supplier="Нийлүүлэгч Б", reference="INV-1",
                                    flags=["delivery_short"], status="needs_review", source="web"))
        self.db.commit()
        self.fill(self.truck, local(6, 8), 300, 1000, flags=["late_entry"])
        self.fill(self.truck, local(6, 20), 300, 1010, flags=["late_entry"])
        anomaly_service.detect(self.db, TENANT_A, NOW)
        delivery = self.active("delivery_difference")[0]
        self.assertEqual(delivery.severity, "medium")         # −1.11 % >= 2 × 0.5 %
        self.assertEqual(delivery.params["difference"], -200.0)
        self.assertEqual(float(delivery.est_litres), 200.0)
        late = self.active("late_entry")
        self.assertEqual(len(late), 1)
        self.assertEqual(late[0].params["count"], 2)
        self.assertEqual(late[0].subject_type, "day")

    def test_missing_dips_are_grouped_into_runs(self):
        self.dip(local(5, 7), 10000)
        self.dip(local(8, 7), 10000)
        anomaly_service.detect(self.db, TENANT_A, NOW)
        runs = sorted(self.active("missing_dip"), key=lambda a: a.first_day)
        self.assertEqual([(a.params["since"], a.params["days"]) for a in runs], [("2026-11-06", 2), ("2026-11-09", 1)])
        self.assertEqual(self.active("stock_variance"), [])

    # --- investigate and close (board 11) ------------------------------

    def test_close_rules_visibility_and_tenants(self):
        self.dip(local(8, 7), 10000)
        closing = self.dip(local(9, 7), 9500)
        anomaly_service.detect(self.db, TENANT_A, NOW)
        case = self.active("stock_variance")[0]
        sup, manager = person(), person(5, role="Mine Manager", name="Э.Дорж")

        investigating = anomaly_service.start_investigation(self.db, TENANT_A, case.id, sup, NOW)
        self.assertEqual(investigating.status, "investigating")

        def code(data, user=sup):
            with self.assertRaises(HTTPException) as ctx:
                anomaly_service.close(self.db, TENANT_A, case.id, data, user, NOW)
            return ctx.exception.status_code, ctx.exception.detail["code"]

        self.assertEqual(code(close_data(reason="bogus")), (422, "close_reason_invalid"))
        self.assertEqual(code(close_data()), (422, "close_evidence_required"))
        self.assertEqual(code(close_data(refs=[("dip", 99999)])), (422, "evidence_invalid"))
        self.assertEqual(code(close_data(kind="dismissed", reason="not_an_issue")), (422, "close_note_required"))
        self.assertEqual(code(close_data(refs=[("dip", closing.id)], visibility="restricted")), (403, "visibility_forbidden"))

        closed = anomaly_service.close(self.db, TENANT_A, case.id,
                                       close_data(reason="reading_error", note="Дахин хэмжихэд 9,595 л", refs=[("dip", closing.id)],
                                                  visibility="restricted"), manager, NOW)
        self.assertEqual((closed.status, closed.close_kind, closed.closed_by_name), ("closed", "explained", "Э.Дорж"))
        self.assertEqual(closed.evidence_refs, [{"type": "dip", "id": closing.id}])

        # Restricted: hidden from a superintendent, visible to managers.
        self.assertNotIn(case.id, [a.id for a in anomaly_service.list_anomalies(self.db, TENANT_A, sup)])
        with self.assertRaises(HTTPException):
            anomaly_service.get_anomaly(self.db, TENANT_A, case.id, sup)
        self.assertEqual(anomaly_service.get_anomaly(self.db, TENANT_A, case.id, manager).id, case.id)

        # Closing twice, reopening by detection, other tenants.
        self.assertEqual(code(close_data(note="again"), user=manager), (409, "anomaly_closed"))
        anomaly_service.detect(self.db, TENANT_A, NOW)
        self.assertEqual(anomaly_service.get_anomaly(self.db, TENANT_A, case.id, manager).status, "closed")
        self.assertEqual(anomaly_service.list_anomalies(self.db, TENANT_B, manager), [])
        with self.assertRaises(HTTPException):
            anomaly_service.get_anomaly(self.db, TENANT_B, case.id, manager)

    def test_detection_runs_again_only_after_a_change(self):
        # Row timestamps come from the real clock, so this test uses it too.
        now = datetime.now(UTC) + timedelta(seconds=5)
        self.assertIsNotNone(anomaly_service.detect_if_stale(self.db, TENANT_A, now))
        self.assertIsNone(anomaly_service.detect_if_stale(self.db, TENANT_A, now + timedelta(minutes=1)))
        self.assertIsNotNone(anomaly_service.detect_if_stale(self.db, TENANT_A, now + timedelta(minutes=1), force=True))
        self.assertIsNotNone(anomaly_service.detect_if_stale(self.db, TENANT_A, now + timedelta(minutes=30)))


if __name__ == "__main__":
    unittest.main()
