"""
Fuel Management refuses Load Checker accounts (a phone-only Mine Dispatch
role), the mirror of Dispatch refusing Fuel Attendants on its desktop
pages. Decided by the user on 2026-11-12.

- Every signed-in Fuel route carries require_fuel_reader (checked on the
  route table, so a new Fuel route without it fails here).
- The key-based device feed (/api/fuel/feed/v1) does not: devices have no
  user account.
- Load Checkers get 403; Dispatchers, Viewers and Fuel Attendants keep
  their access.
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

from fastapi.routing import APIRoute  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import create_engine, event  # noqa: E402
from sqlalchemy.orm import sessionmaker  # noqa: E402
from sqlalchemy.pool import StaticPool  # noqa: E402

from app.auth.dependencies import get_current_user, require_fuel_reader  # noqa: E402
from app.database import Base, get_db  # noqa: E402
from app.main import app  # noqa: E402
from app.models.auth_company import Company  # noqa: E402
from app.models.company import CompanySettings  # noqa: E402
from app.models.mine import MineSettings  # noqa: E402
from app.services.module_license_service import enable_module  # noqa: E402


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
    "fuel_shift_closes",
)


def _calls(dependant):
    """Every dependency callable in a route's dependency tree."""
    for sub in dependant.dependencies:
        yield sub.call
        yield from _calls(sub)


def fuel_routes():
    for route in app.routes:
        if isinstance(route, APIRoute) and route.path.startswith("/api/fuel"):
            yield route


class FuelRouteGuardTests(unittest.TestCase):
    def test_every_signed_in_fuel_route_refuses_load_checkers(self):
        missing = [
            f"{sorted(route.methods)} {route.path}"
            for route in fuel_routes()
            if not route.path.startswith("/api/fuel/feed/v1")
            and require_fuel_reader not in set(_calls(route.dependant))
        ]
        self.assertGreater(len(list(fuel_routes())), 20)
        self.assertEqual(missing, [], "Fuel routes without require_fuel_reader")

    def test_device_feed_is_not_a_user_route(self):
        feed = [route for route in fuel_routes() if route.path.startswith("/api/fuel/feed/v1")]
        self.assertTrue(feed)
        for route in feed:
            self.assertNotIn(require_fuel_reader, set(_calls(route.dependant)), route.path)


def make_user(role: str, user_id: int):
    return SimpleNamespace(
        id=user_id, company_id=1, role=role, full_name=role,
        email=f"user{user_id}@example.test", is_active=True,
    )


class FuelRoleAccessTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.engine = create_engine(
            "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool,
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
                CompanySettings(id=1, company_name="Company A"),
                MineSettings(id=1, company_id=1, mine_name="Pit A"),
            ])
            db.commit()
            enable_module(db, 1, 1, "fuel")
            enable_module(db, 1, 1, "dispatch")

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
            return {"company_id": 1, "mine_id": 1}

        cls.patches = [
            patch("app.services.module_license_service.resolve_authenticated_tenant", side_effect=tenant_for),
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

    def as_role(self, role, user_id):
        self.current["user"] = make_user(role, user_id)

    def test_load_checker_is_refused_everywhere_in_fuel(self):
        self.as_role("Load Checker", 9)
        for path in ("/api/fuel/settings", "/api/fuel/today", "/api/fuel/overview", "/api/fuel/transactions", "/api/fuel/tanks"):
            response = self.client.get(path)
            self.assertEqual(response.status_code, 403, path)
            self.assertIn("Load Checker", response.json()["detail"])
        fill = self.client.post("/api/fuel/transactions", json={"equipment_id": 1, "tank_id": 1, "litres": 100})
        self.assertEqual(fill.status_code, 403)

    def test_other_roles_keep_their_fuel_access(self):
        for role, user_id, path in (
            ("Dispatcher", 2, "/api/fuel/settings"),
            ("Viewer", 3, "/api/fuel/settings"),
            ("Fuel Attendant", 4, "/api/fuel/today"),
            ("Superintendent", 5, "/api/fuel/settings"),
        ):
            self.as_role(role, user_id)
            response = self.client.get(path)
            self.assertEqual(response.status_code, 200, f"{role} {path}: {response.text}")


if __name__ == "__main__":
    unittest.main()
