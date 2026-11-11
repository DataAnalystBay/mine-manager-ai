"""
Fuel Phase 3: consumption maths, baselines, day/night and fuel per tonne.

Run from backend/:
    python -m unittest test_fuel_consumption -v
"""

from __future__ import annotations

import unittest
from datetime import date, datetime, time, timedelta, timezone
from types import SimpleNamespace

from sqlalchemy import create_engine, event, text
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import Base
from app.models.company import CompanySettings
from app.models.fuel import FuelPrice, FuelTransaction
from app.models.mine import MineSettings
from app.schemas.equipment import EquipmentCreate
from app.schemas.fuel import TankCreate
from app.services.equipment_service import create_equipment
from app.services.fuel import consumption as c
from app.services.fuel import setup_service

UTC = timezone.utc
T0 = datetime(2026, 11, 1, 0, 0, tzinfo=UTC)  # 11-01 08:00 Ulaanbaatar

TENANT_A = {"company_id": 1, "mine_id": 1}
TENANT_B = {"company_id": 2, "mine_id": 2}

TABLES = (
    "company_settings",
    "mine_settings",
    "equipment",
    "fuel_tanks",
    "fuel_prices",
    "fuel_settings",
    "fuel_transactions",
    "fuel_telematics_readings",
)


def f(i, hours, litres, meter, flags=(), status="validated", unit=1):
    return c.Fill(id=i, equipment_id=unit, at=T0 + timedelta(hours=hours), litres=litres, meter=meter,
                  status=status, flags=list(flags))


class ConsumptionMathTests(unittest.TestCase):
    def test_period_uses_the_fill_before_as_anchor(self):
        fills = [f(1, 0, 300, 1000), f(2, 24, 320, 1010), f(3, 48, 330, 1020)]
        period = c.unit_period(fills, T0 + timedelta(hours=12), T0 + timedelta(hours=60))
        self.assertEqual(period.litres, 650)
        self.assertEqual(period.hours, 20)
        self.assertEqual(period.rate, 32.5)

    def test_broken_meter_fill_adds_litres_not_hours(self):
        fills = [f(1, 0, 300, 1000), f(2, 12, 100, None), f(3, 24, 220, 1010)]
        period = c.unit_period(fills, T0 + timedelta(hours=1), T0 + timedelta(hours=30))
        self.assertEqual(period.rate, 32.0)
        self.assertEqual(period.litres, 320)

    def test_stuck_meter_has_no_rate_only_a_reason(self):
        fills = [f(1, 0, 300, 3880), f(2, 24, 310, 3880, flags=["meter_not_moving"]), f(3, 48, 305, 3880, flags=["meter_not_moving"])]
        period = c.unit_period(fills, T0 + timedelta(hours=12), T0 + timedelta(hours=60))
        self.assertIsNone(period.rate)
        self.assertEqual(period.reason, "meter_not_moving")
        self.assertEqual(period.reason_since, T0 + timedelta(hours=24))

    def test_without_an_earlier_fill_the_first_fill_is_the_anchor(self):
        fills = [f(1, 0, 300, 1000), f(2, 24, 330, 1010)]
        period = c.unit_period(fills, T0, T0 + timedelta(days=3))
        self.assertEqual(period.rate, 33.0)
        self.assertEqual(period.litres, 630)
        single = c.unit_period([f(1, 0, 300, 1000)], T0, T0 + timedelta(days=1))
        self.assertEqual(single.reason, "not_enough_fills")

    def test_class_baseline_needs_five_rates(self):
        units = {1: SimpleNamespace(id=1, usage_meter="hours", equipment_class="haul_truck")}
        end = T0 + timedelta(days=10)
        four = {1: [f(i, i * 24, 30 + i, 1000 + i * 10) for i in range(5)]}  # 4 rates
        self.assertIsNone(c.class_baselines(four, units, end)["haul_truck"]["value"])
        seven = {1: [f(i, i * 24, 30 + i, 1000 + i * 10) for i in range(8)]}  # 7 rates: 3.1 .. 3.7 L/h
        self.assertEqual(c.class_baselines(seven, units, end)["haul_truck"]["value"], 3.4)

    def test_needs_review_fills_are_left_out_of_the_baseline(self):
        units = {1: SimpleNamespace(id=1, usage_meter="hours", equipment_class="haul_truck")}
        fills = {1: [f(i, i * 24, 320, 1000 + i * 10, status="needs_review" if i > 1 else "validated") for i in range(8)]}
        self.assertEqual(c.class_baselines(fills, units, T0 + timedelta(days=10))["haul_truck"]["rates"], 1)

    def test_admin_baseline_wins_over_the_class_median(self):
        classes = {"haul_truck": {"value": 30.2, "rates": 40, "source": "history"}}
        manual = SimpleNamespace(baseline_lph=32.0, baseline_source="manual", equipment_class="haul_truck")
        stale = SimpleNamespace(baseline_lph=28.0, baseline_source="history", equipment_class="haul_truck")
        self.assertEqual(c.unit_baseline(manual, classes), (32.0, "manual"))
        self.assertEqual(c.unit_baseline(stale, classes), (30.2, "history"))
        self.assertEqual(c.pct_vs(38.9, 32.0), 21.6)

    def test_day_window_including_overnight(self):
        self.assertTrue(c.is_day(datetime(2026, 11, 1, 9, 0), (time(8), time(20))))
        self.assertFalse(c.is_day(datetime(2026, 11, 1, 21, 0), (time(8), time(20))))
        self.assertTrue(c.is_day(datetime(2026, 11, 1, 23, 0), (time(20), time(8))))


class ConsumptionServiceTests(unittest.TestCase):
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
                "report_date DATE, ore_actual NUMERIC, waste_actual NUMERIC)"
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
        self.t1 = create_equipment(self.db, TENANT_A, EquipmentCreate(code="MT86-01", equipment_class="haul_truck", fuel_tank_l=450))
        self.t4 = create_equipment(self.db, TENANT_A, EquipmentCreate(
            code="MT86-04", equipment_class="haul_truck", fuel_tank_l=450, baseline_lph=32, baseline_source="manual"))
        self.loader = create_equipment(self.db, TENANT_A, EquipmentCreate(code="LG-01", equipment_class="loader", fuel_tank_l=250))
        self.db.add(FuelPrice(**TENANT_A, fuel_type="diesel", price_per_l=3150, effective_from=date(2026, 10, 1)))
        self.db.commit()

    def tearDown(self):
        self.db.close()

    def add(self, unit, day, litres, meter, hour=8, flags=(), status="validated", tenant=TENANT_A):
        at = datetime(2026, 11, day, hour, 0, tzinfo=UTC) - timedelta(hours=8)  # local time -> UTC
        self.db.add(FuelTransaction(**tenant, txn_type="fill", occurred_at=at, equipment_id=unit.id, tank_id=self.tank.id,
                                    litres=litres, hour_meter=meter, status=status, flags=list(flags), source="web"))
        self.db.commit()

    def test_period_rates_baselines_and_flags(self):
        for day in range(1, 11):
            self.add(self.t1, day, 320, 1000 + day * 10)          # 32 L/h
            self.add(self.t4, day, 389, 2000 + day * 10)          # 38.9 L/h vs manual 32
            self.add(self.loader, day, 300, 3880, flags=["meter_not_moving"] if day > 1 else ())
        data = c.consumption(self.db, TENANT_A, date(2026, 11, 2), date(2026, 11, 10))
        units = {u["code"]: u for u in data["units"]}
        self.assertEqual(units["MT86-04"]["rate"], 38.9)
        self.assertEqual(units["MT86-04"]["baseline_source"], "manual")
        self.assertEqual(units["MT86-04"]["vs_baseline_pct"], 21.6)
        self.assertEqual(units["MT86-04"]["flag"], "watch")
        self.assertEqual(units["MT86-01"]["rate"], 32.0)
        self.assertIsNone(units["LG-01"]["rate"])
        self.assertEqual(units["LG-01"]["reason"], "meter_not_moving")
        self.assertEqual(data["units"][0]["code"], "MT86-04")  # most above baseline first
        self.assertEqual(data["kpis"]["fleet_lph"], 35.5)
        self.assertEqual(data["kpis"]["price_per_l"], 3150.0)
        self.assertIsNone(data["kpis"]["haul_lpt"])  # no production report rows
        self.assertEqual(data["day_night"]["day_start"], "08:00")
        self.assertIsNotNone(data["day_night"]["day"])
        self.assertEqual(c.consumption(self.db, TENANT_B, date(2026, 11, 2), date(2026, 11, 10))["units"], [])

    def test_open_case_flag_and_class_filter(self):
        for day in range(1, 5):
            self.add(self.t4, day, 389, 2000 + day * 10)
        data = c.consumption(self.db, TENANT_A, date(2026, 11, 2), date(2026, 11, 4),
                             equipment_class="haul_truck", open_cases={self.t4.id: 77})
        unit = next(u for u in data["units"] if u["code"] == "MT86-04")
        self.assertEqual((unit["flag"], unit["anomaly_id"]), ("case", 77))
        self.assertTrue(all(u["equipment_class"] == "haul_truck" for u in data["units"]))

    def test_site_fuel_per_tonne_from_the_production_report(self):
        for day in range(1, 4):
            self.add(self.t1, day, 400, 1000 + day * 10)
            self.db.execute(text(
                "INSERT INTO public.production_daily (company_id, mine_id, report_date, ore_actual, waste_actual) "
                "VALUES (1, 1, :d, 400, 600)"), {"d": date(2026, 11, day)})
        self.db.commit()
        data = c.consumption(self.db, TENANT_A, date(2026, 11, 1), date(2026, 11, 3))
        self.assertEqual(data["kpis"]["tonnes"], 3000.0)
        self.assertEqual(data["kpis"]["haul_lpt"], 0.4)
        self.assertEqual(data["kpis"]["cost_per_tonne"], 1260)
        self.assertEqual(data["sources"]["tonnes"], "production_report")


if __name__ == "__main__":
    unittest.main()
