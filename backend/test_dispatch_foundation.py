"""
Mine Dispatch Phase D0: the shared foundation.

- T1  Core can be switched off per site; Core routers refuse those users
- T2  Dispatch fields on the shared equipment registry
- T3  Dispatcher and Load Checker roles
- the `dispatch` licence key

In-memory SQLite, the same harness as the Fuel tests.

Run from backend/:
    python -m unittest test_dispatch_foundation -v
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
    "SECRET_KEY": "test-secret-key-for-unit-tests-only",
}.items():
    os.environ.setdefault(key, value)

from fastapi import APIRouter, Depends, FastAPI, HTTPException  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import create_engine, event  # noqa: E402
from sqlalchemy.orm import sessionmaker  # noqa: E402
from sqlalchemy.pool import StaticPool  # noqa: E402

from app.auth import dependencies as auth  # noqa: E402
from app.auth.dependencies import get_current_user  # noqa: E402
from app.auth.jwt_handler import create_access_token  # noqa: E402
from app.database import Base, get_db  # noqa: E402
from app.main import app  # noqa: E402
from app.models.auth_company import Company  # noqa: E402
from app.models.company import CompanySettings  # noqa: E402
from app.models.mine import MineSettings  # noqa: E402
from app.models.user import User  # noqa: E402
from app.routers.users import ALLOWED_ROLES  # noqa: E402
from app.scripts import enable_module as enable_module_script  # noqa: E402
from app.services import module_license_service as licensing  # noqa: E402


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
    # Switching Dispatch on also creates its default setup (Phase D1).
    "dispatch_settings",
    "dispatch_shift_patterns",
    "dispatch_crews",
    "dispatch_materials",
    "dispatch_delay_reasons",
    "dispatch_alert_rules",
)


def make_engine():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    @event.listens_for(engine, "connect")
    def attach_public(dbapi_connection, _record):
        dbapi_connection.execute("ATTACH DATABASE ':memory:' AS public")

    for name in TABLES:
        Base.metadata.tables[name].create(engine)
    return engine


def seed_tenants(db):
    db.add_all([
        Company(id=1, company_name="Company A", mine_name="Pit A", is_active=True),
        Company(id=2, company_name="Company B", mine_name="Pit B", is_active=True),
        CompanySettings(id=1, company_name="Company A"),
        CompanySettings(id=2, company_name="Company B"),
        MineSettings(id=1, company_id=1, mine_name="Pit A"),
        MineSettings(id=2, company_id=2, mine_name="Pit B"),
    ])
    db.commit()


def person(role: str, user_id: int = 5, company_id: int = 1):
    return SimpleNamespace(
        id=user_id,
        company_id=company_id,
        role=role,
        full_name="User",
        email=f"user{user_id}@example.test",
        is_active=True,
    )


# ------------------------------------------------------------------
# Licensing service (T1 + dispatch key)
# ------------------------------------------------------------------

class LicensingTests(unittest.TestCase):
    def setUp(self):
        self.engine = make_engine()
        self.db = sessionmaker(bind=self.engine)()
        seed_tenants(self.db)

    def tearDown(self):
        self.db.close()
        self.engine.dispose()

    def test_defaults_core_on_fuel_and_dispatch_off(self):
        self.assertEqual(
            licensing.enabled_modules(self.db, 1, 1),
            {"core": True, "fuel": False, "dispatch": False},
        )

    def test_dispatch_can_be_enabled_per_site(self):
        licensing.enable_module(self.db, 1, 1, "dispatch")
        self.assertTrue(licensing.is_module_enabled(self.db, 1, 1, "dispatch"))
        self.assertFalse(licensing.is_module_enabled(self.db, 2, 2, "dispatch"))
        self.assertEqual(licensing.MODULE_LABELS["dispatch"], "Mine Dispatch")

    def test_core_can_be_switched_off_and_back_on(self):
        licensing.enable_module(self.db, 1, 1, "dispatch")
        licensing.suspend_module(self.db, 1, 1, "core", notes="Dispatch-only customer")
        self.assertEqual(
            licensing.enabled_modules(self.db, 1, 1),
            {"core": False, "fuel": False, "dispatch": True},
        )
        # Other sites keep Core.
        self.assertTrue(licensing.is_module_enabled(self.db, 2, 2, "core"))

        with self.assertRaises(HTTPException) as ctx:
            licensing.ensure_module_enabled(self.db, TENANTS[1], "core")
        self.assertEqual(ctx.exception.status_code, 403)
        self.assertIn("Core Intelligence", ctx.exception.detail)

        licensing.enable_module(self.db, 1, 1, "core")
        self.assertTrue(licensing.is_module_enabled(self.db, 1, 1, "core"))

    def test_suspending_a_module_turns_it_off(self):
        licensing.enable_module(self.db, 1, 1, "dispatch")
        licensing.suspend_module(self.db, 1, 1, "dispatch")
        self.assertFalse(licensing.is_module_enabled(self.db, 1, 1, "dispatch"))

    def test_unknown_module_is_refused(self):
        with self.assertRaises(ValueError):
            licensing.enable_module(self.db, 1, 1, "maintenance")
        with self.assertRaises(ValueError):
            licensing.suspend_module(self.db, 1, 1, "maintenance")

    def test_script_switches_core_off(self):
        Session = sessionmaker(bind=self.engine)
        with patch.object(enable_module_script, "SessionLocal", Session):
            code = enable_module_script.main([
                "--company", "Company A", "--mine", "Pit A", "--module", "core", "--suspend",
            ])
            self.assertEqual(code, 0)
            code = enable_module_script.main([
                "--company", "Company A", "--mine", "Pit A", "--module", "dispatch",
            ])
            self.assertEqual(code, 0)
        self.db.expire_all()
        self.assertEqual(
            licensing.enabled_modules(self.db, 1, 1),
            {"core": False, "fuel": False, "dispatch": True},
        )

    def test_script_dry_run_writes_nothing(self):
        Session = sessionmaker(bind=self.engine)
        with patch.object(enable_module_script, "SessionLocal", Session):
            code = enable_module_script.main([
                "--company", "Company A", "--mine", "Pit A", "--module", "core", "--suspend", "--dry-run",
            ])
        self.assertEqual(code, 0)
        self.assertTrue(licensing.is_module_enabled(self.db, 1, 1, "core"))


# ------------------------------------------------------------------
# Core router guard (T1)
# ------------------------------------------------------------------

class CoreGuardTests(unittest.TestCase):
    """The guard reads the real bearer token, so these use real users."""

    @classmethod
    def setUpClass(cls):
        cls.engine = make_engine()
        cls.Session = sessionmaker(bind=cls.engine)
        with cls.Session() as db:
            seed_tenants(db)
            db.add_all([
                User(id=1, company_id=1, full_name="A", email="a@example.test",
                     hashed_password="x", role="Mine Manager", is_active=True),
                User(id=2, company_id=2, full_name="B", email="b@example.test",
                     hashed_password="x", role="Mine Manager", is_active=True),
            ])
            db.commit()

        def override_db():
            db = cls.Session()
            try:
                yield db
            finally:
                db.close()

        router = APIRouter()

        @router.get("/core-thing")
        def core_thing():
            return {"ok": True}

        cls.app = FastAPI()
        cls.app.include_router(router, dependencies=[Depends(licensing.require_core_module)])
        cls.app.dependency_overrides[get_db] = override_db
        cls.client = TestClient(cls.app)

    @classmethod
    def tearDownClass(cls):
        cls.engine.dispose()

    def setUp(self):
        with self.Session() as db:
            db.query(licensing.MineModule).delete()
            db.commit()

    def token(self, user_id, company_id, email):
        return {"Authorization": "Bearer " + create_access_token(
            {"sub": email, "user_id": user_id, "company_id": company_id}
        )}

    def test_core_site_passes(self):
        response = self.client.get("/core-thing", headers=self.token(1, 1, "a@example.test"))
        self.assertEqual(response.status_code, 200)

    def test_core_switched_off_is_refused(self):
        with self.Session() as db:
            licensing.suspend_module(db, 1, 1, "core")
        response = self.client.get("/core-thing", headers=self.token(1, 1, "a@example.test"))
        self.assertEqual(response.status_code, 403)
        self.assertIn("Core Intelligence", response.json()["detail"])
        # Another site keeps Core.
        other = self.client.get("/core-thing", headers=self.token(2, 2, "b@example.test"))
        self.assertEqual(other.status_code, 200)

    def test_requests_without_a_valid_token_are_left_to_the_endpoint(self):
        with self.Session() as db:
            licensing.suspend_module(db, 1, 1, "core")
        self.assertEqual(self.client.get("/core-thing").status_code, 200)
        bad = {"Authorization": "Bearer not-a-token"}
        self.assertEqual(self.client.get("/core-thing", headers=bad).status_code, 200)

    def test_main_app_guards_core_routers_only(self):
        def guarded(path_prefix):
            routes = [
                route for route in app.routes
                if getattr(route, "path", "").startswith(path_prefix) and hasattr(route, "dependant")
            ]
            self.assertTrue(routes, f"no routes under {path_prefix}")
            return all(
                any(dep.call is licensing.require_core_module for dep in route.dependant.dependencies)
                for route in routes
            ), any(
                any(dep.call is licensing.require_core_module for dep in route.dependant.dependencies)
                for route in routes
            )

        for prefix in ("/api/production", "/api/fleet", "/api/executive-actions", "/api/dashboard"):
            every, _ = guarded(prefix)
            self.assertTrue(every, f"{prefix} should require Core")

        for prefix in ("/api/auth", "/api/users", "/api/modules", "/api/equipment", "/api/fuel", "/api/config"):
            _, some = guarded(prefix)
            self.assertFalse(some, f"{prefix} must not require Core")


# ------------------------------------------------------------------
# Roles (T3)
# ------------------------------------------------------------------

class RoleTests(unittest.TestCase):
    def test_new_roles_are_valid(self):
        self.assertIn(auth.normalize_role("Dispatcher"), auth.VALID_ROLES)
        self.assertIn(auth.normalize_role("Load Checker"), auth.VALID_ROLES)
        self.assertIn(auth.normalize_role("load_checker"), auth.VALID_ROLES)
        self.assertIn("Dispatcher", ALLOWED_ROLES)
        self.assertIn("Load Checker", ALLOWED_ROLES)

    def check(self, dependency, allowed, refused):
        for role in allowed:
            self.assertTrue(dependency(person(role)), role)
        for role in refused:
            with self.assertRaises(HTTPException, msg=role) as ctx:
                dependency(person(role))
            self.assertEqual(ctx.exception.status_code, 403)

    def test_reader(self):
        self.check(
            auth.require_dispatch_reader,
            allowed=["Viewer", "Dispatcher", "Superintendent", "Mine Manager", "General Manager", "Administrator"],
            refused=["Load Checker", "Fuel Attendant"],
        )

    def test_recorder(self):
        self.check(
            auth.require_dispatch_recorder,
            allowed=["Load Checker", "Dispatcher", "Superintendent", "Administrator"],
            refused=["Viewer", "Fuel Attendant"],
        )

    def test_dispatcher(self):
        self.check(
            auth.require_dispatcher,
            allowed=["Dispatcher", "Superintendent", "Mine Manager", "General Manager", "Administrator"],
            refused=["Load Checker", "Viewer", "Fuel Attendant"],
        )

    def test_approver_is_superintendent_and_above(self):
        self.check(
            auth.require_dispatch_approver,
            allowed=["Superintendent", "Mine Manager", "General Manager", "Administrator"],
            refused=["Dispatcher", "Load Checker", "Viewer", "Fuel Attendant"],
        )

    def test_new_roles_cannot_record_fuel(self):
        for role in ("Dispatcher", "Load Checker"):
            with self.assertRaises(HTTPException):
                auth.require_fuel_recorder(person(role))
            with self.assertRaises(HTTPException):
                auth.require_administrator(person(role))


# ------------------------------------------------------------------
# Shared equipment registry fields (T2), through the API
# ------------------------------------------------------------------

class EquipmentFieldTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.engine = make_engine()
        cls.Session = sessionmaker(bind=cls.engine)
        with cls.Session() as db:
            seed_tenants(db)

        def override_db():
            db = cls.Session()
            try:
                yield db
            finally:
                db.close()

        cls.current = {"user": person("Administrator", 1)}
        app.dependency_overrides[get_db] = override_db
        app.dependency_overrides[get_current_user] = lambda: cls.current["user"]

        def tenant_for(db, current_user):
            return TENANTS[current_user.company_id]

        cls.patches = [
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

    def test_fuel_style_create_gets_neutral_dispatch_defaults(self):
        response = self.client.post("/api/equipment", json={
            "code": "mt86-01", "model": "MT86", "equipment_class": "haul_truck",
            "fuel_tank_l": 450, "baseline_lph": 32, "baseline_source": "manufacturer",
        })
        self.assertEqual(response.status_code, 201, response.text)
        body = response.json()
        self.assertIsNone(body["dispatch_role"])
        self.assertIsNone(body["nominal_payload_t"])
        self.assertFalse(body["has_driver_phone"])
        self.assertEqual(body["baseline_lph"], 32)

    def test_dispatch_fields_round_trip(self):
        created = self.client.post("/api/equipment", json={
            "code": "mt86-08", "model": "MT86", "equipment_class": "haul_truck",
            "dispatch_role": "haul", "nominal_payload_t": 60, "has_driver_phone": True,
        })
        self.assertEqual(created.status_code, 201, created.text)
        self.assertEqual(created.json()["dispatch_role"], "haul")
        self.assertEqual(created.json()["nominal_payload_t"], 60)
        self.assertTrue(created.json()["has_driver_phone"])

        loader = self.client.post("/api/equipment", json={
            "code": "lg-01", "model": "SDLG", "equipment_class": "loader", "dispatch_role": "support",
        })
        self.assertEqual(loader.json()["dispatch_role"], "support")

        changed = self.client.patch(
            f"/api/equipment/{created.json()['id']}",
            json={"has_driver_phone": False, "nominal_payload_t": 55},
        )
        self.assertEqual(changed.status_code, 200, changed.text)
        self.assertFalse(changed.json()["has_driver_phone"])
        self.assertEqual(changed.json()["nominal_payload_t"], 55)
        # Untouched fields keep their values.
        self.assertEqual(changed.json()["dispatch_role"], "haul")

        listed = {row["code"]: row for row in self.client.get("/api/equipment").json()}
        self.assertEqual(listed["MT86-08"]["nominal_payload_t"], 55)

    def test_invalid_dispatch_fields_are_refused(self):
        bad = [
            {"code": "x-1", "dispatch_role": "hauler"},
            {"code": "x-2", "nominal_payload_t": 0},
            {"code": "x-3", "nominal_payload_t": 900},
        ]
        for body in bad:
            self.assertEqual(self.client.post("/api/equipment", json=body).status_code, 422, body)

        row = self.client.post("/api/equipment", json={"code": "ex-01", "dispatch_role": "load"}).json()
        response = self.client.patch(f"/api/equipment/{row['id']}", json={"has_driver_phone": None})
        self.assertEqual(response.status_code, 422)

    def test_only_administrators_change_the_registry(self):
        self.current["user"] = person("Dispatcher", 7)
        try:
            response = self.client.post("/api/equipment", json={"code": "mt86-02", "dispatch_role": "haul"})
            self.assertEqual(response.status_code, 403)
        finally:
            self.current["user"] = person("Administrator", 1)

    def test_modules_endpoint_reports_dispatch(self):
        self.assertEqual(
            self.client.get("/api/modules").json(),
            {"core": True, "fuel": False, "dispatch": False},
        )


if __name__ == "__main__":
    unittest.main()
