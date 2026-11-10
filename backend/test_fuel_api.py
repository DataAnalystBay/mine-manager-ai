"""
Fuel Management API contract, end to end through FastAPI routes,
dependencies and response models (in-memory SQLite).

Run from backend/:
    python -m unittest test_fuel_api -v
"""

from __future__ import annotations

import os
import unittest
from types import SimpleNamespace
from unittest.mock import patch

for key, value in {
    "DB_USER": "test",
    "DB_PASSWORD": "test",
    "DB_HOST": "localhost",
    "DB_NAME": "test",
}.items():
    os.environ.setdefault(key, value)

from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import create_engine, event  # noqa: E402
from sqlalchemy.orm import sessionmaker  # noqa: E402
from sqlalchemy.pool import StaticPool  # noqa: E402

from app.auth.dependencies import get_current_user  # noqa: E402
from app.database import Base, get_db  # noqa: E402
from app.main import app  # noqa: E402
from app.models.auth_company import Company  # noqa: E402
from app.models.company import CompanySettings  # noqa: E402
from app.models.mine import MineSettings  # noqa: E402
from app.services.module_license_service import enable_module  # noqa: E402


TENANTS = {
    1: {"company_id": 1, "mine_id": 1},
    2: {"company_id": 2, "mine_id": 2},
}

TABLES = (
    "public.companies",
    "public.users",
    "public.audit_logs",
    "company_settings",
    "mine_settings",
    "mine_modules",
    "equipment",
    "fuel_tanks",
    "fuel_tank_calibrations",
    "fuel_prices",
    "fuel_settings",
    "fuel_transactions",
    "fuel_transaction_revisions",
    "fuel_tank_dips",
)


def make_user(role: str, user_id: int, company_id: int = 1, name: str = "User"):
    return SimpleNamespace(
        id=user_id,
        company_id=company_id,
        role=role,
        full_name=name,
        email=f"user{user_id}@example.test",
        is_active=True,
    )


class FuelApiContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.engine = create_engine(
            "sqlite://",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )

        @event.listens_for(cls.engine, "connect")
        def attach_public(dbapi_connection, _record):
            dbapi_connection.execute("ATTACH DATABASE ':memory:' AS public")

        for name in TABLES:
            Base.metadata.tables[name].create(cls.engine)
        cls.Session = sessionmaker(bind=cls.engine)

        with cls.Session() as db:
            db.add_all([
                Company(id=1, company_name="Company A", mine_name="Pit A", is_active=True),
                Company(id=2, company_name="Company B", mine_name="Pit B", is_active=True),
                CompanySettings(id=1, company_name="Company A"),
                CompanySettings(id=2, company_name="Company B"),
                MineSettings(id=1, company_id=1, mine_name="Pit A"),
                MineSettings(id=2, company_id=2, mine_name="Pit B"),
            ])
            db.commit()
            enable_module(db, 1, 1, "fuel")

        def override_db():
            db = cls.Session()
            try:
                yield db
            finally:
                db.close()

        cls.current = {"user": make_user("Administrator", 1)}
        app.dependency_overrides[get_db] = override_db
        app.dependency_overrides[get_current_user] = lambda: cls.current["user"]

        def tenant_for(db, current_user):
            return TENANTS[current_user.company_id]

        cls.patches = [
            patch("app.services.module_license_service.resolve_authenticated_tenant", side_effect=tenant_for),
            patch("app.routers.equipment.resolve_authenticated_tenant", side_effect=tenant_for),
            patch("app.routers.modules.resolve_authenticated_tenant", side_effect=tenant_for),
        ]
        for p in cls.patches:
            p.start()

        cls.client = TestClient(app)

    @classmethod
    def tearDownClass(cls):
        for p in cls.patches:
            p.stop()
        app.dependency_overrides.clear()
        cls.engine.dispose()

    def as_user(self, role, user_id, company_id=1, name="User"):
        self.current["user"] = make_user(role, user_id, company_id, name)

    def test_full_phase1_flow(self):
        client = self.client

        # --- setup as administrator --------------------------------
        self.as_user("Administrator", 1, name="Admin")
        self.assertEqual(client.get("/api/modules").json(), {"core": True, "fuel": True})

        truck = client.post("/api/equipment", json={
            "code": "mt86-04", "model": "MT86", "equipment_class": "haul_truck",
            "fuel_tank_l": 450, "baseline_lph": 32, "baseline_source": "manufacturer",
        })
        self.assertEqual(truck.status_code, 201, truck.text)
        truck_id = truck.json()["id"]
        self.assertEqual(truck.json()["code"], "MT86-04")

        tank = client.post("/api/fuel/tanks", json={"code": "Сав-01", "kind": "storage", "capacity_l": 60000})
        self.assertEqual(tank.status_code, 201, tank.text)
        tank_id = tank.json()["id"]

        chart = client.post(
            f"/api/fuel/tanks/{tank_id}/calibration",
            files={"file": ("chart.csv", "cm,litres\n0,0\n100,20000\n300,60000\n", "text/csv")},
        )
        self.assertEqual(chart.status_code, 201, chart.text)
        self.assertEqual(chart.json()["version"], 1)

        price = client.post("/api/fuel/prices", json={"price_per_l": 3150, "effective_from": "2026-01-01"})
        self.assertEqual(price.status_code, 201, price.text)

        settings = client.put("/api/fuel/settings", json={"duplicate_window_min": 15})
        self.assertEqual(settings.status_code, 200, settings.text)
        self.assertEqual(settings.json()["duplicate_window_min"], 15)

        tanks = client.get("/api/fuel/tanks").json()
        self.assertEqual(tanks[0]["chart_version"], 1)

        # --- attendant records on the phone ------------------------
        self.as_user("Fuel Attendant", 7, name="Д.Ганаа")
        self.assertEqual(client.post("/api/fuel/tanks", json={"code": "X", "capacity_l": 1}).status_code, 403)

        blocked = client.post("/api/fuel/transactions/check", json={
            "equipment_id": truck_id, "tank_id": tank_id, "litres": 520, "hour_meter": 6400,
        })
        self.assertEqual(blocked.status_code, 200, blocked.text)
        self.assertTrue(blocked.json()["blocked"])
        self.assertEqual(blocked.json()["block_code"], "over_tank_capacity")

        refused = client.post("/api/fuel/transactions", json={
            "equipment_id": truck_id, "tank_id": tank_id, "litres": 520, "hour_meter": 6400, "source": "phone",
        })
        self.assertEqual(refused.status_code, 422)
        self.assertEqual(refused.json()["detail"]["code"], "over_tank_capacity")

        first = client.post("/api/fuel/transactions", json={
            "equipment_id": truck_id, "tank_id": tank_id, "litres": 390, "hour_meter": 6388.2,
            "occurred_at": "2026-11-09T22:10:00", "source": "phone",
        })
        self.assertEqual(first.status_code, 201, first.text)

        second = client.post("/api/fuel/transactions", json={
            "equipment_id": truck_id, "tank_id": tank_id, "litres": 405, "hour_meter": 6399.6,
            "occurred_at": "2026-11-10T09:34:00", "source": "phone",
        })
        self.assertEqual(second.status_code, 201, second.text)
        body = second.json()
        self.assertEqual(body["check"]["rate_since_last"], 35.5)
        self.assertEqual(body["transaction"]["attendant_name"], "Д.Ганаа")
        self.assertEqual(body["transaction"]["meter_since_last"], 11.4)
        fill_id = body["transaction"]["id"]

        dip_preview = client.post("/api/fuel/dips/preview", json={"tank_id": tank_id, "dip_cm": 190.5})
        self.assertEqual(dip_preview.status_code, 200, dip_preview.text)
        self.assertEqual(dip_preview.json()["litres"], 38100.0)

        dip = client.post("/api/fuel/dips", json={"tank_id": tank_id, "dip_cm": 190.5, "source": "phone"})
        self.assertEqual(dip.status_code, 201, dip.text)

        self.assertEqual(client.patch(f"/api/fuel/transactions/{fill_id}", json={"reason": "test", "litres": 400}).status_code, 403)

        # --- supervisor reviews --------------------------------------
        self.as_user("Superintendent", 9, name="С.Бат")
        listing = client.get("/api/fuel/transactions", params={"page_size": 10})
        self.assertEqual(listing.status_code, 200, listing.text)
        self.assertEqual(listing.json()["total"], 2)
        self.assertEqual(listing.json()["summary"]["litres"], 795.0)
        self.assertEqual(listing.json()["summary"]["cost"], 795 * 3150)

        corrected = client.patch(
            f"/api/fuel/transactions/{fill_id}",
            json={"reason": "Бичих алдаа, насосны зурагтай тулгасан", "litres": 400},
        )
        self.assertEqual(corrected.status_code, 200, corrected.text)
        self.assertEqual(corrected.json()["status"], "corrected")

        history = client.get(f"/api/fuel/transactions/{fill_id}/history").json()
        self.assertEqual([entry["kind"] for entry in history], ["corrected", "created"])
        self.assertEqual(history[0]["changes"]["litres"], {"from": 405.0, "to": 400.0})

        progress = client.get("/api/fuel/setup-progress")
        self.assertEqual(progress.status_code, 200, progress.text)
        steps = {step["key"]: step for step in progress.json()["steps"]}
        self.assertTrue(steps["tanks_and_charts"]["done"])
        self.assertTrue(steps["first_dips"]["done"])

        # --- the attendant's own day ---------------------------------
        self.as_user("Fuel Attendant", 7, name="Д.Ганаа")
        today = client.get("/api/fuel/today")
        self.assertEqual(today.status_code, 200, today.text)

    def test_unlicensed_site_and_viewer_are_refused(self):
        self.as_user("Administrator", 21, company_id=2)
        self.assertEqual(self.client.get("/api/modules").json(), {"core": True, "fuel": False})
        self.assertEqual(self.client.get("/api/fuel/tanks").status_code, 403)

        self.as_user("Viewer", 22, company_id=1)
        self.assertEqual(self.client.get("/api/fuel/tanks").status_code, 200)
        self.assertEqual(
            self.client.post("/api/fuel/transactions/check", json={"equipment_id": 1, "tank_id": 1, "litres": 1}).status_code,
            403,
        )


if __name__ == "__main__":
    unittest.main()
