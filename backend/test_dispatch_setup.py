"""
Mine Dispatch Phase D1: data model, migration, defaults, measurement
rules and the setup API (board 08).

In-memory SQLite, the same harness as the Fuel tests.

Run from backend/:
    python -m unittest test_dispatch_setup -v
"""

from __future__ import annotations

import importlib.util
import os
import unittest
from datetime import date, datetime, time, timezone
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from zoneinfo import ZoneInfo

for key, value in {
    "DB_USER": "test",
    "DB_PASSWORD": "test",
    "DB_HOST": "localhost",
    "DB_NAME": "test",
    "SECRET_KEY": "test-secret-key-for-unit-tests-only",
}.items():
    os.environ.setdefault(key, value)

from alembic.migration import MigrationContext  # noqa: E402
from alembic.operations import Operations  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import create_engine, event, inspect  # noqa: E402
from sqlalchemy.orm import sessionmaker  # noqa: E402
from sqlalchemy.pool import StaticPool  # noqa: E402

from app.auth.dependencies import get_current_user  # noqa: E402
from app.database import Base, get_db  # noqa: E402
from app.main import app  # noqa: E402
from app.models.audit_log import AuditLog  # noqa: E402
from app.models.auth_company import Company  # noqa: E402
from app.models.company import CompanySettings  # noqa: E402
from app.models.dispatch import (  # noqa: E402
    DispatchAlertRule,
    DispatchDelayReason,
)
from app.models.mine import MineSettings  # noqa: E402
from app.scripts import seed_dispatch_demo  # noqa: E402
from app.services.dispatch import defaults, rules, setup_service  # noqa: E402
from app.services.module_license_service import enable_module, enabled_modules  # noqa: E402


BACKEND = Path(__file__).resolve().parent

DISPATCH_TABLES = (
    "dispatch_settings",
    "dispatch_shift_patterns",
    "dispatch_crews",
    "dispatch_materials",
    "dispatch_load_factors",
    "dispatch_points",
    "dispatch_routes",
    "dispatch_delay_reasons",
    "dispatch_alert_rules",
)

BASE_TABLES = (
    "public.companies",
    "public.users",
    "public.audit_logs",
    "company_settings",
    "mine_settings",
    "mine_modules",
    "equipment",
)

TENANTS = {
    1: {"company_id": 1, "mine_id": 1},
    2: {"company_id": 2, "mine_id": 2},
    3: {"company_id": 3, "mine_id": 3},
}


def make_engine(tables):
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    @event.listens_for(engine, "connect")
    def attach_public(dbapi_connection, _record):
        dbapi_connection.execute("ATTACH DATABASE ':memory:' AS public")

    for name in tables:
        Base.metadata.tables[name].create(engine)
    return engine


def seed_tenants(db, count=3):
    letters = "ABC"
    for i in range(1, count + 1):
        db.add_all([
            Company(id=i, company_name=f"Company {letters[i - 1]}", mine_name=f"Pit {letters[i - 1]}", is_active=True),
            CompanySettings(id=i, company_name=f"Company {letters[i - 1]}"),
            MineSettings(id=i, company_id=i, mine_name=f"Pit {letters[i - 1]}"),
        ])
    db.commit()


def person(role: str, user_id: int = 1, company_id: int = 1, name: str = "Д.Нямсүрэн"):
    return SimpleNamespace(
        id=user_id,
        company_id=company_id,
        role=role,
        full_name=name,
        email=f"user{user_id}@example.test",
        is_active=True,
    )


def load_migration(filename: str):
    spec = importlib.util.spec_from_file_location(filename, BACKEND / "alembic" / "versions" / filename)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


# ------------------------------------------------------------------
# Migration DM1 matches the models
# ------------------------------------------------------------------

# Columns later migrations add to DM1 tables (checked in their own tests).
LATER_COLUMNS = {
    "dispatch_settings": {"report_approver_roles"},  # DM3b c5e7a9b1d3f6
    "dispatch_alert_rules": {"recipient_emails"},  # DM3c d7f9b1c3e5a8
}

class MigrationTests(unittest.TestCase):
    def test_dm1_creates_the_model_tables_and_downgrade_removes_them(self):
        migration = load_migration("f7c9e1a3b5d8_dispatch_foundation.py")
        self.assertEqual(migration.down_revision, "e6b8d0f2a4c7")

        engine = make_engine(("company_settings", "mine_settings"))
        with engine.begin() as connection:
            with Operations.context(MigrationContext.configure(connection)):
                migration.upgrade()

        inspector = inspect(engine)
        for name in DISPATCH_TABLES:
            model = Base.metadata.tables[name]
            migrated = {c["name"]: c for c in inspector.get_columns(name)}
            later = LATER_COLUMNS.get(name, set())
            self.assertEqual(set(migrated), {c.name for c in model.columns} - later, name)
            for column in model.columns:
                if column.primary_key or column.name in later:
                    continue
                self.assertEqual(migrated[column.name]["nullable"], column.nullable, f"{name}.{column.name}")

            model_uniques = {
                c.name for c in model.constraints
                if c.__class__.__name__ == "UniqueConstraint" and c.name
            }
            migrated_uniques = {u["name"] for u in inspector.get_unique_constraints(name)}
            self.assertEqual(migrated_uniques, model_uniques, name)

            model_indexes = {i.name for i in model.indexes}
            migrated_indexes = {i["name"] for i in inspector.get_indexes(name)}
            self.assertEqual(migrated_indexes, model_indexes, name)

        with engine.begin() as connection:
            with Operations.context(MigrationContext.configure(connection)):
                migration.downgrade()
        remaining = set(inspect(engine).get_table_names())
        self.assertFalse(remaining & set(DISPATCH_TABLES))
        engine.dispose()


# ------------------------------------------------------------------
# Measurement rules (pure functions)
# ------------------------------------------------------------------

class RuleTests(unittest.TestCase):
    def test_load_factor_is_picked_by_date_and_void_rows_are_ignored(self):
        factors = [
            rules.FactorRow(id=1, tonnes=Decimal("42"), valid_from=date(2026, 10, 15)),
            rules.FactorRow(id=2, tonnes=Decimal("43"), valid_from=date(2026, 11, 11)),
            rules.FactorRow(id=3, tonnes=Decimal("99"), valid_from=date(2026, 11, 1), is_void=True),
        ]
        self.assertIsNone(rules.pick_load_factor(factors, date(2026, 10, 14)))
        self.assertEqual(rules.pick_load_factor(factors, date(2026, 10, 15)).id, 1)
        self.assertEqual(rules.pick_load_factor(factors, date(2026, 11, 10)).id, 1)
        self.assertEqual(rules.pick_load_factor(factors, date(2026, 11, 11)).id, 2)

    def test_nominal_tonnes_and_missing_factor(self):
        self.assertEqual(rules.nominal_tonnes(118, Decimal("38")), Decimal("4484"))
        self.assertIsNone(rules.nominal_tonnes(118, None))
        self.assertTrue(rules.factor_fits_payload(Decimal("42"), Decimal("60")))
        self.assertFalse(rules.factor_fits_payload(Decimal("61"), Decimal("60")))
        self.assertTrue(rules.factor_fits_payload(Decimal("61"), None))

    def test_night_shift_crosses_midnight_in_site_time(self):
        zone = ZoneInfo("Asia/Ulaanbaatar")
        start, end = rules.shift_window(date(2026, 11, 10), time(20, 0), time(8, 0), zone)
        self.assertEqual(start, datetime(2026, 11, 10, 12, 0, tzinfo=timezone.utc))
        self.assertEqual(end, datetime(2026, 11, 11, 0, 0, tzinfo=timezone.utc))
        day_start, day_end = rules.shift_window(date(2026, 11, 11), time(8, 0), time(20, 0), zone)
        self.assertEqual(day_start, end)
        self.assertEqual(rules.shift_minutes(time(20, 0), time(8, 0)), 720)
        self.assertEqual(rules.shift_minutes(time(8, 0), time(20, 0)), 720)
        self.assertTrue(rules.crosses_midnight(time(20, 0), time(8, 0)))
        self.assertFalse(rules.crosses_midnight(time(8, 0), time(20, 0)))

    def test_time_model_with_the_canvas_numbers(self):
        # Board 05: 8 trucks × 380 min, 209 operating, 410 planned, 190 technical.
        model = rules.time_model(total=3040, operating=209, planned=410, technical=190)
        self.assertEqual(model.worked, 2231)
        self.assertAlmostEqual(model.availability, 0.9375)
        self.assertEqual(round(model.availability * 100, 1), 93.8)
        self.assertEqual(round(model.utilisation * 100, 1), 78.3)

    def test_time_model_refuses_impossible_minutes(self):
        with self.assertRaises(ValueError):
            rules.time_model(total=100, operating=-1, planned=0, technical=0)
        with self.assertRaises(ValueError):
            rules.time_model(total=100, operating=60, planned=30, technical=20)

    def test_availability_and_utilisation_are_unknown_without_time(self):
        self.assertIsNone(rules.availability(0, 0))
        self.assertIsNone(rules.utilisation(0, 100, 100))
        self.assertIsNone(rules.utilisation(None, 100, 0))

    def test_match_factor(self):
        # EX-02: 4 trucks × 4.5 min load ÷ 12.0 min cycle without queue.
        self.assertAlmostEqual(rules.match_factor(4, 4.5, 12.0), 1.5)
        self.assertEqual(rules.match_factor(0, 4.6, 23.0), 0.0)
        self.assertIsNone(rules.match_factor(3, None, 23.0))
        self.assertIsNone(rules.match_factor(3, 4.6, None))
        self.assertIsNone(rules.match_factor(3, 4.6, 0))

    def test_load_to_load_cycles(self):
        loads = [
            datetime(2026, 11, 10, 6, 30, tzinfo=timezone.utc),
            datetime(2026, 11, 10, 6, 0, tzinfo=timezone.utc),
            datetime(2026, 11, 10, 6, 14, 24, tzinfo=timezone.utc),
        ]
        self.assertEqual(rules.load_to_load_cycles(loads), [14.4, 15.6])
        self.assertEqual(rules.load_to_load_cycles(loads[:1]), [])

    def test_plan_so_far_is_prorated_and_clamped(self):
        self.assertEqual(rules.plan_so_far(8900, 335, 670), 4450)
        self.assertEqual(rules.plan_so_far(8900, -5, 670), 0)
        self.assertEqual(rules.plan_so_far(8900, 900, 670), 8900)
        self.assertIsNone(rules.plan_so_far(8900, 10, 0))


# ------------------------------------------------------------------
# Defaults
# ------------------------------------------------------------------

class DefaultsTests(unittest.TestCase):
    def setUp(self):
        self.engine = make_engine(BASE_TABLES + DISPATCH_TABLES)
        self.db = sessionmaker(bind=self.engine)()
        seed_tenants(self.db, 2)

    def tearDown(self):
        self.db.close()
        self.engine.dispose()

    def test_defaults_match_the_canvas_and_are_idempotent(self):
        added = defaults.ensure_defaults(self.db, TENANTS[1])
        self.assertEqual(added, {
            "settings": 1, "shift_patterns": 2, "crews": 2, "materials": 2,
            "delay_reasons": 12, "alert_rules": 10,
        })

        reasons = {r.code: r for r in self.db.query(DispatchDelayReason).filter_by(company_id=1)}
        categories = {}
        for r in reasons.values():
            categories[r.category] = categories.get(r.category, 0) + 1
        self.assertEqual(categories, {"technical": 2, "operating": 7, "planned": 3})
        self.assertTrue(reasons["queue"].is_computed)
        self.assertEqual(reasons["waiting_for_truck"].recorded_by, ["system"])
        self.assertTrue(reasons["breakdown"].notify_maintenance)
        self.assertTrue(reasons["other"].note_required)

        rules_by_key = {r.rule_key: r for r in self.db.query(DispatchAlertRule).filter_by(company_id=1)}
        self.assertEqual(rules_by_key["loader_no_trucks"].params, {"minutes": 5})
        self.assertEqual(rules_by_key["loader_no_trucks"].severity, "critical")
        self.assertEqual(rules_by_key["speeding"].requires, "gps")

        settings = defaults.ensure_settings(self.db, TENANTS[1])
        self.assertEqual(settings.morning_email_time, "08:15")
        self.assertEqual(settings.checker_undo_minutes, 2)

        self.assertEqual(sum(defaults.ensure_defaults(self.db, TENANTS[1]).values()), 0)

    def test_defaults_never_overwrite_admin_changes(self):
        defaults.ensure_defaults(self.db, TENANTS[1])
        reason = self.db.query(DispatchDelayReason).filter_by(company_id=1, code="weather").one()
        reason.name = "Салхи, цас"
        rule = self.db.query(DispatchAlertRule).filter_by(company_id=1, rule_key="long_refuel").one()
        rule.is_active = False
        self.db.commit()

        defaults.ensure_defaults(self.db, TENANTS[1])
        self.db.expire_all()
        self.assertEqual(self.db.get(DispatchDelayReason, reason.id).name, "Салхи, цас")
        self.assertFalse(self.db.get(DispatchAlertRule, rule.id).is_active)

    def test_defaults_are_per_site(self):
        defaults.ensure_defaults(self.db, TENANTS[1])
        self.assertEqual(self.db.query(DispatchDelayReason).filter_by(company_id=2).count(), 0)


class DemoSeedTests(unittest.TestCase):
    def test_seed_builds_the_sample_site_and_is_idempotent(self):
        engine = make_engine(BASE_TABLES + DISPATCH_TABLES)
        db = sessionmaker(bind=engine)()
        try:
            first = seed_dispatch_demo.seed(db, without_core=True, password="test-password-only")
            self.assertEqual(first["users_created"], 4)
            tenant = {"company_id": first["company_id"], "mine_id": first["mine_id"]}
            self.assertEqual(
                enabled_modules(db, tenant["company_id"], tenant["mine_id"]),
                {"core": False, "fuel": False, "dispatch": True},
            )
            summary = setup_service.setup_summary(db, tenant)
            self.assertEqual(summary["missing"], [])
            self.assertEqual(summary["haul_trucks"], 8)
            self.assertEqual(summary["loading_units"], 3)
            self.assertEqual(summary["routes"], 4)

            second = seed_dispatch_demo.seed(db, without_core=True, password="test-password-only")
            self.assertEqual(second["users_created"], 0)
            self.assertEqual(setup_service.setup_summary(db, tenant), summary)
        finally:
            db.close()
            engine.dispose()


# ------------------------------------------------------------------
# Setup API (board 08), end to end
# ------------------------------------------------------------------

class SetupApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.engine = make_engine(BASE_TABLES + DISPATCH_TABLES)
        cls.Session = sessionmaker(bind=cls.engine)
        with cls.Session() as db:
            seed_tenants(db, 3)
            enable_module(db, 1, 1, "dispatch")
            enable_module(db, 3, 3, "dispatch")

        def override_db():
            db = cls.Session()
            try:
                yield db
            finally:
                db.close()

        cls.current = {"user": person("Administrator")}
        app.dependency_overrides[get_db] = override_db
        app.dependency_overrides[get_current_user] = lambda: cls.current["user"]

        def tenant_for(db, current_user):
            return TENANTS[current_user.company_id]

        cls.patches = [
            patch("app.services.module_license_service.resolve_authenticated_tenant", side_effect=tenant_for),
            patch("app.routers.equipment.resolve_authenticated_tenant", side_effect=tenant_for),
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

    def setUp(self):
        self.as_user("Administrator")

    def as_user(self, role, user_id=1, company_id=1):
        self.current["user"] = person(role, user_id, company_id)

    def ok(self, response, code=200):
        self.assertEqual(response.status_code, code, response.text)
        return response.json()

    def error_code(self, response, status_code):
        self.assertEqual(response.status_code, status_code, response.text)
        return response.json()["detail"]["code"]

    # --- licence and roles ----------------------------------------

    def test_unlicensed_site_is_refused(self):
        self.as_user("Administrator", 21, company_id=2)
        self.assertEqual(self.client.get("/api/dispatch/settings").status_code, 403)
        self.assertEqual(self.client.post("/api/dispatch/setup/defaults").status_code, 403)

    def test_roles(self):
        self.as_user("Load Checker", 5)
        self.assertEqual(self.client.get("/api/dispatch/materials").status_code, 403)
        self.as_user("Fuel Attendant", 6)
        self.assertEqual(self.client.get("/api/dispatch/materials").status_code, 403)
        self.as_user("Dispatcher", 7)
        self.ok(self.client.get("/api/dispatch/materials"))
        self.assertEqual(
            self.client.post("/api/dispatch/materials", json={"code": "x", "name": "x"}).status_code, 403
        )
        self.as_user("Viewer", 8)
        self.ok(self.client.get("/api/dispatch/alert-rules"))
        self.assertEqual(
            self.client.put("/api/dispatch/settings", json={"checker_undo_minutes": 3}).status_code, 403
        )

    # --- the whole setup flow on site 1 ---------------------------

    def test_full_setup_flow(self):
        client = self.client

        summary = self.ok(client.get("/api/dispatch/setup/summary"))
        self.assertIn("load_factors", summary["missing"])

        first = self.ok(client.post("/api/dispatch/setup/defaults"))["added"]
        self.assertEqual(first["delay_reasons"], 12)
        again = self.ok(client.post("/api/dispatch/setup/defaults"))["added"]
        self.assertEqual(sum(again.values()), 0)
        with self.Session() as db:
            audits = db.query(AuditLog).filter(AuditLog.action == "CREATE_DISPATCH_DEFAULTS").count()
        self.assertEqual(audits, 1)

        # Settings
        settings = self.ok(client.get("/api/dispatch/settings"))
        self.assertEqual(settings["morning_email_time"], "08:15")
        self.assertEqual(settings["timezone"], "Asia/Ulaanbaatar")
        changed = self.ok(client.put("/api/dispatch/settings", json={
            "morning_email_time": "07:30", "morning_email_enabled": True,
        }))
        self.assertEqual(changed["morning_email_time"], "07:30")
        self.assertEqual(client.put("/api/dispatch/settings", json={"morning_email_time": "7:30"}).status_code, 422)
        self.assertEqual(client.put("/api/dispatch/settings", json={"timezone": "Mars/Base"}).status_code, 422)
        self.assertEqual(
            client.put("/api/dispatch/settings", json={"morning_email_roles": ["boss"]}).status_code, 422
        )

        # Shift patterns
        patterns = {p["code"]: p for p in self.ok(client.get("/api/dispatch/shift-patterns"))}
        self.assertTrue(patterns["night"]["crosses_midnight"])
        self.assertEqual(patterns["night"]["minutes"], 720)
        self.assertEqual(self.error_code(client.post("/api/dispatch/shift-patterns", json={
            "code": "day", "name": "x", "start_time": "07:00", "end_time": "19:00",
        }), 409), "code_taken")
        self.assertEqual(client.post("/api/dispatch/shift-patterns", json={
            "code": "zero", "name": "x", "start_time": "07:00", "end_time": "07:00",
        }).status_code, 422)
        self.assertEqual(self.error_code(client.patch(
            f"/api/dispatch/shift-patterns/{patterns['day']['id']}", json={"end_time": "08:00"},
        ), 422), "shift_zero_length")

        # Equipment through the shared registry
        for code in ("mt86-01", "mt86-02"):
            self.ok(client.post("/api/equipment", json={
                "code": code, "model": "MT86", "equipment_class": "haul_truck",
                "dispatch_role": "haul", "nominal_payload_t": 60, "has_driver_phone": code == "mt86-02",
            }), 201)
        self.ok(client.post("/api/equipment", json={
            "code": "ex-01", "model": "SDLG", "equipment_class": "excavator", "dispatch_role": "load",
        }), 201)
        self.ok(client.post("/api/equipment", json={
            "code": "lg-01", "model": "SDLG", "equipment_class": "loader", "dispatch_role": "support",
            "fuel_tank_l": 300,
        }), 201)

        equipment = {e["code"]: e for e in self.ok(client.get("/api/dispatch/equipment"))}
        self.assertEqual(equipment["MT86-02"]["modules"], ["dispatch"])
        self.assertTrue(equipment["MT86-02"]["has_driver_phone"])
        # Fuel is not licensed here, so the Fuel fields do not count.
        self.assertEqual(equipment["LG-01"]["modules"], ["dispatch"])

        sources = {s["key"]: s for s in self.ok(client.get("/api/dispatch/data-sources"))}
        self.assertEqual(sources["driver_phone"]["detail"], {"trucks_with_phone": 1, "trucks": 2})
        self.assertEqual(sources["fuel_module"]["status"], "not_licensed")
        self.assertEqual(sources["gps"]["status"], "not_connected")

        # Materials and dated load factors
        materials = {m["code"]: m for m in self.ok(client.get("/api/dispatch/materials"))}
        ore, waste = materials["ore"]["id"], materials["waste"]["id"]

        current = self.ok(client.get("/api/dispatch/load-factors/current", params={
            "material_id": ore, "truck_model": "MT86", "on_date": "2026-11-10",
        }))
        self.assertTrue(current["missing"])
        self.assertIsNone(current["factor"])

        factor = self.ok(client.post("/api/dispatch/load-factors", json={
            "material_id": ore, "truck_model": "MT86", "tonnes": 42, "valid_from": "2026-10-15",
            "source": "Туршилтын жинлэлт", "sample_trips": 20,
        }), 201)
        self.assertEqual(factor["created_by_name"], "Д.Нямсүрэн")
        self.ok(client.post("/api/dispatch/load-factors", json={
            "material_id": waste, "truck_model": "MT86", "tonnes": 38, "valid_from": "2026-10-15",
        }), 201)
        self.ok(client.post("/api/dispatch/load-factors", json={
            "material_id": ore, "truck_model": "MT86", "tonnes": 43, "valid_from": "2026-11-11",
        }), 201)

        def tonnes_on(day):
            body = self.ok(client.get("/api/dispatch/load-factors/current", params={
                "material_id": ore, "truck_model": "MT86", "on_date": day,
            }))
            return None if body["missing"] else body["factor"]["tonnes"]

        self.assertIsNone(tonnes_on("2026-10-14"))
        self.assertEqual(tonnes_on("2026-11-10"), 42)
        self.assertEqual(tonnes_on("2026-11-11"), 43)

        self.assertEqual(self.error_code(client.post("/api/dispatch/load-factors", json={
            "material_id": ore, "truck_model": "MT86", "tonnes": 44, "valid_from": "2026-11-11",
        }), 409), "factor_exists")
        self.assertEqual(self.error_code(client.post("/api/dispatch/load-factors", json={
            "material_id": ore, "truck_model": "MT86", "tonnes": 61, "valid_from": "2026-12-01",
        }), 422), "factor_above_payload")

        # Voiding needs a reason; afterwards the date can be entered again.
        newest = next(
            f for f in self.ok(client.get("/api/dispatch/load-factors", params={"material_id": ore}))
            if f["valid_from"] == "2026-11-11"
        )
        self.assertEqual(
            client.post(f"/api/dispatch/load-factors/{newest['id']}/void", json={"reason": "x"}).status_code, 422
        )
        voided = self.ok(client.post(
            f"/api/dispatch/load-factors/{newest['id']}/void", json={"reason": "Буруу оруулсан"},
        ))
        self.assertTrue(voided["is_void"])
        self.assertEqual(voided["void_reason"], "Буруу оруулсан")
        self.assertEqual(self.error_code(client.post(
            f"/api/dispatch/load-factors/{newest['id']}/void", json={"reason": "Дахин"},
        ), 409), "already_void")
        self.assertEqual(tonnes_on("2026-11-11"), 42)
        self.ok(client.post("/api/dispatch/load-factors", json={
            "material_id": ore, "truck_model": "MT86", "tonnes": 42.5, "valid_from": "2026-11-11",
        }), 201)
        self.assertEqual(tonnes_on("2026-11-11"), 42.5)
        # Voided rows stay visible in the history.
        history = self.ok(client.get("/api/dispatch/load-factors", params={"material_id": ore}))
        self.assertEqual(len(history), 3)
        active = self.ok(client.get("/api/dispatch/load-factors", params={"material_id": ore, "include_void": False}))
        self.assertEqual(len(active), 2)

        # Points and routes
        block = self.ok(client.post("/api/dispatch/points", json={
            "kind": "load", "code": "B12", "name": "Блок 12", "bench": "+1280", "allowed_material_ids": [ore],
        }), 201)
        crusher = self.ok(client.post("/api/dispatch/points", json={
            "kind": "dump", "code": "CR", "name": "Бутлуур", "capacity_tph": 180, "allowed_material_ids": [ore],
        }), 201)
        self.assertEqual(crusher["capacity_tph"], 180)
        self.assertEqual(self.error_code(client.post("/api/dispatch/points", json={
            "kind": "dump", "code": "D9", "name": "x", "allowed_material_ids": [9999],
        }), 422), "material_not_found")

        route = self.ok(client.post("/api/dispatch/routes", json={
            "code": "Зам №1", "from_point_id": block["id"], "to_point_id": crusher["id"],
            "distance_km": 2.4, "cycle_min_minutes": 18, "cycle_max_minutes": 45,
        }), 201)
        self.assertEqual(route["distance_km"], 2.4)
        self.assertEqual(self.error_code(client.post("/api/dispatch/routes", json={
            "code": "back", "from_point_id": crusher["id"], "to_point_id": block["id"],
        }), 422), "route_points")
        self.assertEqual(self.error_code(client.post("/api/dispatch/routes", json={
            "code": "Зам №1", "from_point_id": block["id"], "to_point_id": crusher["id"],
        }), 409), "route_exists")
        self.assertEqual(self.error_code(client.patch(
            f"/api/dispatch/routes/{route['id']}", json={"cycle_min_minutes": 50},
        ), 422), "cycle_limits")
        self.ok(client.patch(f"/api/dispatch/routes/{route['id']}", json={"cycle_max_minutes": 50}))

        # Delay reasons
        reasons = {r["code"]: r for r in self.ok(client.get("/api/dispatch/delay-reasons"))}
        self.assertEqual(len(reasons), 12)
        queue = reasons["queue"]
        self.assertEqual(self.error_code(client.patch(
            f"/api/dispatch/delay-reasons/{queue['id']}", json={"category": "technical"},
        ), 422), "computed_reason")
        renamed = self.ok(client.patch(f"/api/dispatch/delay-reasons/{queue['id']}", json={"name": "Дараалал"}))
        self.assertEqual(renamed["name"], "Дараалал")
        self.assertEqual(client.post("/api/dispatch/delay-reasons", json={
            "code": "power", "name": "Цахилгаан", "category": "technical", "recorded_by": ["system"],
        }).status_code, 422)
        power = self.ok(client.post("/api/dispatch/delay-reasons", json={
            "code": "power", "name": "Цахилгаан тасарсан", "category": "technical",
            "recorded_by": ["dispatcher"], "notify_maintenance": True,
        }), 201)
        self.assertFalse(power["is_computed"])

        # Alert rules
        rule_list = self.ok(client.get("/api/dispatch/alert-rules"))
        self.assertEqual(rule_list[0]["rule_key"], "loader_no_trucks")
        self.assertEqual(len(rule_list), 10)
        breakdown = next(r for r in rule_list if r["rule_key"] == "breakdown_not_accepted")
        self.assertEqual(breakdown["unavailable_channels"], ["sms"])

        changed_rule = self.ok(client.patch("/api/dispatch/alert-rules/loader_no_trucks", json={
            "params": {"minutes": 7}, "channels": ["board"],
        }))
        self.assertEqual(changed_rule["params"], {"minutes": 7})
        self.assertEqual(self.error_code(client.patch("/api/dispatch/alert-rules/too_many_trucks", json={
            "params": {"minutes": 10},
        }), 422), "rule_params")
        self.assertEqual(client.patch("/api/dispatch/alert-rules/open_trip", json={
            "params": {"minutes": 0},
        }).status_code, 422)
        self.assertEqual(client.patch("/api/dispatch/alert-rules/open_trip", json={
            "channels": ["pager"],
        }).status_code, 422)
        self.assertEqual(client.patch("/api/dispatch/alert-rules/nope", json={"is_active": False}).status_code, 404)

        # Summary: what still blocks a first shift
        summary = self.ok(client.get("/api/dispatch/setup/summary"))
        self.assertEqual(summary["points"], {"load": 1, "dump": 1})
        self.assertEqual(summary["missing"], [])

        # Every write was audited.
        with self.Session() as db:
            actions = {a.action for a in db.query(AuditLog).filter(AuditLog.entity_type == "DISPATCH_SETUP")}
        self.assertTrue({
            "UPDATE_DISPATCH_SETTINGS", "CREATE_DISPATCH_LOAD_FACTOR", "VOID_DISPATCH_LOAD_FACTOR",
            "CREATE_DISPATCH_POINT", "CREATE_DISPATCH_ROUTE", "UPDATE_DISPATCH_ROUTE",
            "UPDATE_DISPATCH_DELAY_REASON", "CREATE_DISPATCH_DELAY_REASON", "UPDATE_DISPATCH_ALERT_RULE",
        } <= actions)

    # --- tenant isolation -----------------------------------------

    def test_other_sites_see_nothing(self):
        self.as_user("Administrator", 1, company_id=1)
        self.ok(self.client.post("/api/dispatch/setup/defaults"))
        point = self.ok(self.client.post("/api/dispatch/points", json={
            "kind": "load", "code": "ISO-1", "name": "Блок 7",
        }), 201)

        self.as_user("Administrator", 31, company_id=3)
        self.assertEqual(self.ok(self.client.get("/api/dispatch/points")), [])
        self.assertEqual(self.ok(self.client.get("/api/dispatch/delay-reasons")), [])
        self.assertEqual(
            self.client.patch(f"/api/dispatch/points/{point['id']}", json={"name": "x"}).status_code, 404
        )
        # Site 3 gets its own defaults, independent of site 1.
        self.assertEqual(self.ok(self.client.post("/api/dispatch/setup/defaults"))["added"]["delay_reasons"], 12)


if __name__ == "__main__":
    unittest.main()
