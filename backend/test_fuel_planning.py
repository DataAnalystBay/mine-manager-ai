"""
Fuel Phase 5: planning and forecast (board 09).

Run from backend/:
    python -m unittest test_fuel_planning -v
"""

from __future__ import annotations

import math
import unittest
from datetime import date, datetime, timedelta, timezone
from types import SimpleNamespace
from unittest import mock

from sqlalchemy import create_engine, event, text
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import Base
from app.models.company import CompanySettings
from app.models.fuel import FuelPrice, FuelTransaction
from app.models.mine import MineSettings
from app.schemas.equipment import EquipmentCreate
from app.schemas.fuel import SettingsUpdate, TankCreate
from app.services.equipment_service import create_equipment
from app.services.fuel import plan_service, planning_service, setup_service

UTC = timezone.utc
NOW = datetime(2026, 11, 11, 4, 0, tzinfo=UTC)  # 11-11 12:00 Ulaanbaatar
TODAY = date(2026, 11, 11)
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
    "fuel_tank_dips",
    "fuel_monthly_plans",
    "fuel_telematics_readings",
)
# The 14 full days before today.
HISTORY = [TODAY - timedelta(days=14 - i) for i in range(14)]


def admin():
    return SimpleNamespace(id=1, full_name="Admin", email="a@example.test", role="Administrator", company_id=1)


class PlanningTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)

        @event.listens_for(cls.engine, "connect")
        def attach_public(dbapi_connection, _record):
            dbapi_connection.execute("ATTACH DATABASE ':memory:' AS public")

        for name in TABLES:
            Base.metadata.tables[name].create(cls.engine)
        with cls.engine.begin() as conn:
            conn.execute(text(
                "CREATE TABLE public.production_daily (id INTEGER PRIMARY KEY, company_id INTEGER, mine_id INTEGER, "
                "report_date DATE, ore_plan NUMERIC, waste_plan NUMERIC, ore_actual NUMERIC, waste_actual NUMERIC)"
            ))
        cls.Session = sessionmaker(bind=cls.engine)

    @classmethod
    def tearDownClass(cls):
        cls.engine.dispose()

    def setUp(self):
        self.db = self.Session()
        for name in reversed(TABLES):
            self.db.execute(Base.metadata.tables[name].delete())
        self.db.execute(text("DELETE FROM public.production_daily"))
        self.db.add_all([CompanySettings(id=1, company_name="A"), CompanySettings(id=2, company_name="B")])
        self.db.add_all([MineSettings(id=1, company_id=1, mine_name="Pit A"), MineSettings(id=2, company_id=2, mine_name="Pit B")])
        self.db.commit()
        self.tank = setup_service.create_tank(self.db, TENANT_A, TankCreate(code="Сав-01", capacity_l=60000))
        self.truck = create_equipment(self.db, TENANT_A, EquipmentCreate(
            code="MT86-01", equipment_class="haul_truck", fuel_tank_l=450, baseline_lph=32, baseline_source="manual"))
        self.loader = create_equipment(self.db, TENANT_A, EquipmentCreate(
            code="LG-01", equipment_class="loader", fuel_tank_l=250, baseline_lph=100, baseline_source="manual"))
        self.db.add(FuelPrice(**TENANT_A, fuel_type="diesel", price_per_l=3150, effective_from=date(2026, 10, 1)))
        self.db.commit()

    def tearDown(self):
        self.db.close()

    def add(self, unit, day: date, litres, meter, tenant=TENANT_A):
        at = datetime(day.year, day.month, day.day, 10, 0, tzinfo=UTC) - timedelta(hours=8)  # 10:00 site time
        self.db.add(FuelTransaction(**tenant, txn_type="fill", occurred_at=at, equipment_id=unit.id, tank_id=self.tank.id,
                                    litres=litres, hour_meter=meter, status="validated", flags=[], source="web"))

    def two_weeks(self):
        # Haul truck 400 L a day (40 L/h); the loader alternates 50 / 150 L.
        for i, day in enumerate(HISTORY):
            self.add(self.truck, day, 400, 1000 + i * 10)
            self.add(self.loader, day, 50 if i % 2 else 150, 3000 + i * 5)
        self.db.commit()

    def plan(self, stock=None, **settings):
        if settings:
            setup_service.update_settings(self.db, TENANT_A, SettingsUpdate(**settings))
        summary = {"book_litres": stock, "measured_litres": stock}
        with mock.patch.object(planning_service.reconciliation, "site_summary", return_value=summary):
            return planning_service.planning(self.db, TENANT_A, NOW)

    def test_daily_need_forecast_and_band(self):
        self.two_weeks()
        plan_service.set_plan(self.db, TENANT_A, date(2026, 11, 1), 15000, admin())
        data = self.plan()

        self.assertEqual((data["history_days"], data["method"]), (14, "history"))
        self.assertEqual(data["daily_by_class"], {"haul_truck": 400.0, "loader": 100.0})
        self.assertEqual(data["daily_need"], 500.0)
        # 11-01 .. 11-10 already happened: 10 days × 500 L.
        self.assertEqual(data["actual"], 5000.0)
        self.assertEqual(data["remaining_days"], 19)
        self.assertEqual(data["forecast"], 5000.0 + 19 * 500)
        band = round(1.28 * 50 * math.sqrt(19), 1)  # daily totals 450 / 550: σ = 50
        self.assertEqual((data["forecast_low"], data["forecast_high"]), (14500.0 - band, 14500.0 + band))
        self.assertEqual(data["vs_plan_pct"], round((14500 - 15000) / 15000 * 100, 1))
        self.assertEqual(data["forecast_cost"], 14500 * 3150)

        series = {point["date"]: point for point in data["series"]}
        self.assertEqual(len(series), 30)
        self.assertEqual(series[date(2026, 11, 10)]["actual"], 5000.0)
        self.assertNotIn("forecast", series[date(2026, 11, 10)])
        self.assertEqual(series[TODAY]["forecast"], 5000.0)
        self.assertEqual(series[date(2026, 11, 30)]["forecast"], 14500.0)
        self.assertEqual(series[date(2026, 11, 30)]["plan"], 15000.0)

        self.assertEqual([w["from"] for w in data["weeks"]][:2], [date(2026, 11, 12), date(2026, 11, 19)])
        self.assertEqual(data["demand"][0], {"equipment_class": "haul_truck", "weeks": [2800] * 4})

    def test_a_new_site_counts_from_its_first_fill(self):
        for i, day in enumerate(HISTORY[-5:]):
            self.add(self.truck, day, 300, 1000 + i * 10)
        self.db.commit()
        data = self.plan()
        self.assertEqual((data["history_days"], data["daily_need"]), (5, 300.0))

        empty = planning_service.planning(self.db, TENANT_B, NOW)
        self.assertEqual((empty["method"], empty["daily_need"], empty["forecast"]), ("none", 0.0, 0.0))

    def test_haul_trucks_follow_the_production_plan(self):
        self.two_weeks()

        def production(day, plan=None, actual=None):
            self.db.execute(text(
                "INSERT INTO public.production_daily (company_id, mine_id, report_date, ore_plan, waste_plan, ore_actual, waste_actual) "
                "VALUES (1, 1, :d, :op, :wp, :oa, :wa)"),
                {"d": day, "op": plan and plan * 0.4, "wp": plan and plan * 0.6, "oa": actual and actual * 0.4, "wa": actual and actual * 0.6})

        for day in HISTORY:
            production(day, actual=1000)
        for offset in range(20):
            production(TODAY + timedelta(days=offset), plan=1200)
        self.db.commit()
        data = self.plan()
        self.assertEqual((data["method"], data["haul_scale"]), ("production_plan", 1.2))
        self.assertEqual(data["daily_by_class"]["haul_truck"], 480.0)
        self.assertEqual(data["daily_need"], 580.0)

        # A plan far above what the pit has done is capped at 1.5×.
        self.db.execute(text("UPDATE public.production_daily SET ore_plan = 4000, waste_plan = 6000 WHERE ore_plan IS NOT NULL"))
        self.db.commit()
        self.assertEqual(self.plan()["haul_scale"], 1.5)

    def test_reorder_dates(self):
        self.two_weeks()
        self.assertEqual(self.plan(stock=6000)["reorder"]["status"], "no_safety_level")

        data = self.plan(stock=6000, safety_stock_l=2000, supplier_lead_days=2, order_size_l=20000, default_supplier="Supplier A")
        reorder = data["reorder"]
        # (6,000 − 2,000) ÷ 500 L a day = 8 days.
        self.assertEqual(reorder["status"], "ok")
        self.assertEqual(reorder["safety_date"], date(2026, 11, 19))
        self.assertEqual(reorder["order_by"], date(2026, 11, 16))  # − 2 lead − 1 buffer
        self.assertEqual(reorder["delivery_by"], date(2026, 11, 18))
        self.assertFalse(reorder["urgent"])
        self.assertEqual((reorder["order_size_l"], reorder["supplier"]), (20000.0, "Supplier A"))
        self.assertEqual(data["stock"]["days_of_cover"], 12.0)

        # Order-by already passed: order today.
        late = self.plan(stock=3000)["reorder"]
        self.assertTrue(late["urgent"])
        self.assertEqual((late["order_by"], late["delivery_by"]), (TODAY, date(2026, 11, 13)))

        self.assertEqual(self.plan(stock=None)["reorder"]["status"], "no_stock")

        # An admin can empty the safety level and supplier again.
        cleared = self.plan(stock=6000, safety_stock_l=None, default_supplier=None)["reorder"]
        self.assertEqual((cleared["status"], cleared["supplier"]), ("no_safety_level", None))

    def test_what_if_estimates(self):
        self.two_weeks()
        what_if = self.plan()["what_if"]
        self.assertEqual(what_if["haul_litres_month"], 12000)          # 400 L × 30
        self.assertEqual(what_if["distance_litres_month"], 1200)       # +10%
        self.assertEqual(what_if["month_cost"], 500 * 30 * 3150)
        self.assertEqual(what_if["price_cost_month"], round(500 * 30 * 3150 * 0.05))
        # MT86-01 runs 40 L/h against 32: 8 L/h × 130 h / 14 days × 30.
        unit = what_if["units"][0]
        self.assertEqual(unit["code"], "MT86-01")
        self.assertEqual(unit["litres_month"], round(8 * 130 / 14 * 30))
        self.assertEqual([u["code"] for u in what_if["units"]], ["MT86-01"])  # the loader is under its baseline


if __name__ == "__main__":
    unittest.main()
