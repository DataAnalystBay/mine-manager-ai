"""
Core dashboard hotfix: KPI detail is scoped by company_id + mine_id, and
the risk register no longer fails with a NameError on `is_coal`.

Two companies run mines with the same display name. Each must only ever
see its own KPI detail; a third company with that name and no data gets
"no data", never another company's numbers.

Run from backend/:
    python -m unittest test_dashboard_tenant_isolation -v
"""

from __future__ import annotations

import os
import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

for key, value in {"DB_USER": "test", "DB_PASSWORD": "test", "DB_HOST": "localhost", "DB_NAME": "test"}.items():
    os.environ.setdefault(key, value)

from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import create_engine, event, text  # noqa: E402
from sqlalchemy.orm import sessionmaker  # noqa: E402
from sqlalchemy.pool import StaticPool  # noqa: E402

from app.auth.dependencies import get_current_user  # noqa: E402
from app.database import Base, get_db  # noqa: E402
from app.main import app  # noqa: E402
from app.routers import dashboard  # noqa: E402
from app.services.executive_pdf import executive_kpi_pdf_data  # noqa: E402
from app.services.kpi_detail_service import KPI_CONFIG, get_kpi_detail  # noqa: E402

SHARED_NAME = "North Pit"


def tenant(company_id, mine_id, mine_name, profile="standard_mine"):
    return {
        "auth_company_id": company_id,
        "company_id": company_id,
        "mine_id": mine_id,
        "company_name": f"Company {company_id}",
        "mine_name": mine_name,
        "mine_type": "Open Pit",
        "operation_profile": profile,
    }


TENANTS = {
    1: tenant(1, 11, SHARED_NAME),
    2: tenant(2, 22, SHARED_NAME),
    3: tenant(3, 33, SHARED_NAME),  # same name, no data at all
    4: tenant(4, 44, "Coal Pit", "coal_surface_v1"),
    5: tenant(5, 55, "Cathode Plant", "sxew_copper"),
}

# Distinct dates per company make any cross-tenant row easy to spot.
DATES = {
    1: ["2026-11-01", "2026-11-02", "2026-11-03"],
    2: ["2026-11-10", "2026-11-11", "2026-11-12", "2026-11-13", "2026-11-14"],
    4: ["2026-11-01", "2026-11-02"],
    5: ["2026-11-01", "2026-11-02"],
}


def rows_for(company_id):
    """Daily rows for one company; values differ by company and day."""
    base = {1: 0, 2: 20, 4: 0, 5: 0}[company_id]
    rows = []
    for day, report_date in enumerate(DATES[company_id]):
        rows.append({
            "report_date": report_date,
            # Companies 1, 4 and 5 run at 80-84% of ore plan (below 95%).
            "ore_actual": 80 + base + day * 2,
            "ore_plan": 100,
            "waste_actual": 90 + base + day,
            "waste_plan": 120,
            "availability": 70 + base / 2 + day,
            "utilization": 60 + base / 2 + day,
            "throughput_actual": 900 + base * 10 + day * 10,
            "throughput_plan": 1000,
            "recovery": 80 + base / 4 + day,
            "plant_availability": 91,
            "incidents": (3 if company_id == 1 else 0) + day,
            "near_misses": 4 + day,
            "critical_risks": 1 if company_id == 1 else 0,
            "safety_score": 85 + base / 4 + day,
        })
    return rows


def make_user(company_id):
    return SimpleNamespace(
        id=company_id,
        company_id=company_id,
        role="General Manager",
        full_name="User",
        email=f"user{company_id}@example.test",
        is_active=True,
    )


class DashboardTenantIsolationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)

        @event.listens_for(cls.engine, "connect")
        def attach_public(dbapi_connection, _record):
            dbapi_connection.execute("ATTACH DATABASE ':memory:' AS public")

        Base.metadata.tables["kpi_targets"].create(cls.engine)
        tenant_columns = (
            "id INTEGER PRIMARY KEY, company_id INTEGER, mine_id INTEGER, "
            "mine_name VARCHAR(100), report_date DATE NOT NULL"
        )
        with cls.engine.begin() as conn:
            conn.execute(text(
                f"CREATE TABLE public.production_daily ({tenant_columns}, ore_plan NUMERIC, ore_actual NUMERIC, "
                "waste_plan NUMERIC, waste_actual NUMERIC, ash_pct NUMERIC, moisture_pct NUMERIC, "
                "calorific_value NUMERIC)"
            ))
            conn.execute(text(
                f"CREATE TABLE public.fleet_daily ({tenant_columns}, availability NUMERIC, utilization NUMERIC)"
            ))
            conn.execute(text(
                f"CREATE TABLE public.plant_daily ({tenant_columns}, throughput_plan NUMERIC, "
                "throughput_actual NUMERIC, recovery NUMERIC, availability NUMERIC)"
            ))
            conn.execute(text(
                f"CREATE TABLE public.safety_daily ({tenant_columns}, incidents INTEGER, near_misses INTEGER, "
                "critical_risks INTEGER, safety_score NUMERIC)"
            ))
            for company_id in DATES:
                site = TENANTS[company_id]
                for row in rows_for(company_id):
                    params = {**row, "company_id": company_id, "mine_id": site["mine_id"],
                              "mine_name": site["mine_name"]}
                    conn.execute(text(
                        "INSERT INTO public.production_daily (company_id, mine_id, mine_name, report_date, "
                        "ore_plan, ore_actual, waste_plan, waste_actual, ash_pct, moisture_pct, calorific_value) "
                        "VALUES (:company_id, :mine_id, :mine_name, :report_date, :ore_plan, :ore_actual, "
                        ":waste_plan, :waste_actual, 12, 9, 5800)"
                    ), params)
                    conn.execute(text(
                        "INSERT INTO public.fleet_daily (company_id, mine_id, mine_name, report_date, "
                        "availability, utilization) VALUES (:company_id, :mine_id, :mine_name, :report_date, "
                        ":availability, :utilization)"
                    ), params)
                    conn.execute(text(
                        "INSERT INTO public.plant_daily (company_id, mine_id, mine_name, report_date, "
                        "throughput_plan, throughput_actual, recovery, availability) VALUES (:company_id, "
                        ":mine_id, :mine_name, :report_date, :throughput_plan, :throughput_actual, :recovery, "
                        ":plant_availability)"
                    ), params)
                    conn.execute(text(
                        "INSERT INTO public.safety_daily (company_id, mine_id, mine_name, report_date, "
                        "incidents, near_misses, critical_risks, safety_score) VALUES (:company_id, :mine_id, "
                        ":mine_name, :report_date, :incidents, :near_misses, :critical_risks, :safety_score)"
                    ), params)
        cls.Session = sessionmaker(bind=cls.engine)

        def override_db():
            db = cls.Session()
            try:
                yield db
            finally:
                db.close()

        cls.current = {"user": make_user(1)}
        cls.overrides = {
            get_db: override_db,
            dashboard.get_db: override_db,
            get_current_user: lambda: cls.current["user"],
        }
        app.dependency_overrides.update(cls.overrides)

        def tenant_for(db, current_user):
            return TENANTS[current_user.company_id]

        cls.patcher = patch("app.routers.dashboard.resolve_authenticated_tenant", side_effect=tenant_for)
        cls.patcher.start()
        cls.client = TestClient(app)

    @classmethod
    def tearDownClass(cls):
        cls.patcher.stop()
        for dependency in cls.overrides:
            app.dependency_overrides.pop(dependency, None)
        cls.engine.dispose()

    def get_as(self, company_id, path, **params):
        self.current["user"] = make_user(company_id)
        return self.client.get(path, params=params)

    def kpi_detail(self, company_id, kpi_name):
        response = self.get_as(company_id, "/api/dashboard/kpi-detail", kpi_name=kpi_name, days=7)
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()

    @staticmethod
    def driver(body, name):
        return next(item["value"] for item in body["operational_drivers"] if item["name"] == name)

    # --------------------------------------------------------
    # Bug 1: KPI detail tenant isolation
    # --------------------------------------------------------

    def test_same_mine_name_each_company_sees_only_its_own_history(self):
        for kpi_name in ("mine_health", "ore", "waste", "fleet", "plant", "safety"):
            for company_id in (1, 2):
                with self.subTest(kpi=kpi_name, company=company_id):
                    body = self.kpi_detail(company_id, kpi_name)
                    dates = [item["date"] for item in body["daily_values"]]
                    self.assertEqual(dates, DATES[company_id])
                    self.assertTrue(body["operational_drivers"])

    def test_same_mine_name_each_company_sees_only_its_own_drivers(self):
        checks = {
            "ore": ("Ore Actual", "ore_actual"),
            "waste": ("Waste Actual", "waste_actual"),
            "fleet": ("Fleet Availability", "availability"),
            "plant": ("Plant Recovery", "recovery"),
            "safety": ("Recordable Incidents", "incidents"),
            "mine_health": ("Safety Score", "safety_score"),
        }
        for kpi_name, (driver_name, column) in checks.items():
            for company_id in (1, 2):
                with self.subTest(kpi=kpi_name, company=company_id):
                    latest = rows_for(company_id)[-1][column]
                    body = self.kpi_detail(company_id, kpi_name)
                    self.assertAlmostEqual(self.driver(body, driver_name), float(latest))

        # The two companies really do differ, so the checks above can tell them apart.
        self.assertNotEqual(rows_for(1)[-1]["ore_actual"], rows_for(2)[-1]["ore_actual"])

    def test_same_mine_name_without_data_does_not_borrow_another_company(self):
        for kpi_name in ("mine_health", "ore", "fleet", "plant", "safety"):
            with self.subTest(kpi=kpi_name):
                response = self.get_as(3, "/api/dashboard/kpi-detail", kpi_name=kpi_name, days=7)
                self.assertEqual(response.status_code, 400, response.text)
                self.assertIn("No KPI data available", response.json()["detail"])

    def test_kpi_detail_without_tenant_ids_raises_value_error(self):
        db = MagicMock()
        for company_id, mine_id in ((None, None), (1, None), (None, 11)):
            with self.subTest(company_id=company_id, mine_id=mine_id):
                with self.assertRaises(ValueError):
                    get_kpi_detail(db=db, mine_name=SHARED_NAME, kpi_name="ore",
                                   company_id=company_id, mine_id=mine_id)
        db.execute.assert_not_called()

    def test_kpi_detail_with_tenant_ids_ignores_mine_name(self):
        with self.Session() as db:
            body = get_kpi_detail(db=db, mine_name="Somebody Else's Pit", kpi_name="ore",
                                  company_id=2, mine_id=22)
        self.assertEqual([item["date"] for item in body["daily_values"]], DATES[2])

    # --------------------------------------------------------
    # Bug 2: risk register NameError on is_coal
    # --------------------------------------------------------

    def test_risk_register_ore_below_95_returns_production_risk(self):
        expected = {
            1: ("Ore production below target", "Mine Operations"),
            4: ("ROM coal production below plan", "Mine Operations"),
            5: ("Cathode production below target", "Process Operations"),
        }
        for company_id, (title, owner) in expected.items():
            with self.subTest(company=company_id, profile=TENANTS[company_id]["operation_profile"]):
                response = self.get_as(company_id, "/api/dashboard/risk-register")
                self.assertEqual(response.status_code, 200, response.text)
                body = response.json()
                self.assertEqual(body["status"], "Risk register generated from live KPIs")
                production = [risk for risk in body["risks"] if risk["title"] == title]
                self.assertEqual(len(production), 1, body["risks"])
                self.assertEqual(production[0]["owner"], owner)
                self.assertEqual(production[0]["category"], "Production")

    def test_risk_register_ore_on_plan_has_no_production_risk(self):
        response = self.get_as(2, "/api/dashboard/risk-register")
        self.assertEqual(response.status_code, 200, response.text)
        titles = [risk["title"] for risk in response.json()["risks"]]
        self.assertNotIn("Ore production below target", titles)

    # --------------------------------------------------------
    # Executive KPI PDF: KPI detail comes from the right tenant
    # --------------------------------------------------------

    def pdf_data(self, company_id, kpi_key):
        """Build the PDF data, recording each get_kpi_detail call and result."""
        site = TENANTS[company_id]
        calls = []

        def recording(**kwargs):
            call = {"kwargs": kwargs, "result": None}
            calls.append(call)
            call["result"] = get_kpi_detail(**kwargs)
            return call["result"]

        with self.Session() as db, patch.object(executive_kpi_pdf_data, "get_kpi_detail", side_effect=recording):
            data = executive_kpi_pdf_data.load_live_kpi_pdf_data(
                db=db,
                company_id=company_id,
                mine_id=site["mine_id"],
                mine_name=site["mine_name"],
                operation_profile=site["operation_profile"],
                kpi_key=kpi_key,
                days=7,
            )
        return data, calls

    def test_pdf_uses_kpi_detail_of_its_own_tenant(self):
        for company_id in (1, 2):
            with self.subTest(company=company_id):
                data, calls = self.pdf_data(company_id, "ore")

                self.assertEqual(len(calls), 1)
                self.assertEqual(calls[0]["kwargs"]["company_id"], company_id)
                self.assertEqual(calls[0]["kwargs"]["mine_id"], TENANTS[company_id]["mine_id"])
                detail = calls[0]["result"]
                self.assertEqual([item["date"] for item in detail["daily_values"]], DATES[company_id])
                self.assertAlmostEqual(self.driver(detail, "Ore Actual"), float(rows_for(company_id)[-1]["ore_actual"]))

                # Target, drivers and recommendations in the PDF come from that detail.
                self.assertEqual(data["kpi_data"]["target_value"], KPI_CONFIG["ore"]["target"])
                self.assertEqual(
                    [cause["cause"] for cause in data["root_cause_data"]],
                    [driver["name"] for driver in detail["top_drivers"]],
                )
                self.assertEqual(
                    data["ai_insight_data"]["business_implication"],
                    KPI_CONFIG["ore"]["recommendations"][0],
                )
                self.assertEqual(data["metadata"]["company_id"], company_id)

    def test_pdf_same_mine_name_without_data_gets_no_kpi_detail(self):
        data, calls = self.pdf_data(3, "ore")
        self.assertEqual(calls[0]["kwargs"]["company_id"], 3)
        self.assertIsNone(calls[0]["result"])  # raised "No KPI data", caught by the fallback
        self.assertNotIn("Ore Actual", [cause["cause"] for cause in data["root_cause_data"]])
        self.assertNotEqual(
            data["ai_insight_data"]["business_implication"],
            KPI_CONFIG["ore"]["recommendations"][0],
        )

    def test_pdf_safety_keeps_safety_score_target(self):
        # KPI detail's safety counts incidents (target 0); the PDF shows the safety score.
        data, _ = self.pdf_data(1, "safety")
        kpi = data["kpi_data"]
        self.assertEqual(kpi["target_value"], 100.0)
        self.assertEqual(kpi["unit"], "%")
        self.assertAlmostEqual(kpi["current_value"], float(rows_for(1)[-1]["safety_score"]))
        self.assertAlmostEqual(kpi["achievement_percentage"], kpi["current_value"])
        self.assertIn("Recordable Incidents", [cause["cause"] for cause in data["root_cause_data"]])


if __name__ == "__main__":
    unittest.main()
