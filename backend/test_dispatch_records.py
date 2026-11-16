"""
Mine Dispatch Phase D2: shifts, plans, assignments, trips, delays,
the time model and the phone sync.

In-memory SQLite through the real routes. The clock is patched so the
sample shift (day shift, 2026-11-10, 08:00–20:00 Ulaanbaatar) is fixed.

Run from backend/:
    python -m unittest test_dispatch_records -v
"""

from __future__ import annotations

import importlib.util
import os
import unittest
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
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

from alembic.migration import MigrationContext  # noqa: E402
from alembic.operations import Operations  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import create_engine, event, inspect  # noqa: E402
from sqlalchemy.orm import sessionmaker  # noqa: E402
from sqlalchemy.pool import StaticPool  # noqa: E402

from app.auth.dependencies import get_current_user  # noqa: E402
from app.database import Base, get_db  # noqa: E402
from app.main import app  # noqa: E402
from app.models.auth_company import Company  # noqa: E402
from app.models.company import CompanySettings  # noqa: E402
from app.models.dispatch import (  # noqa: E402
    DispatchDelayReason,
    DispatchLoadFactor,
    DispatchMaterial,
    DispatchPoint,
    DispatchRoute,
)
from app.models.dispatch_records import DispatchShift, DispatchTrip  # noqa: E402
from app.models.equipment import Equipment  # noqa: E402
from app.models.mine import MineSettings  # noqa: E402
from app.services.dispatch import cycle_reference, defaults, rules  # noqa: E402
from app.services.module_license_service import enable_module  # noqa: E402


UTC = timezone.utc
BACKEND = Path(__file__).resolve().parent

SETUP_TABLES = (
    "dispatch_settings", "dispatch_shift_patterns", "dispatch_crews", "dispatch_materials",
    "dispatch_load_factors", "dispatch_points", "dispatch_routes", "dispatch_delay_reasons", "dispatch_alert_rules",
)
RECORD_TABLES = (
    "dispatch_shifts", "dispatch_shift_plans", "dispatch_plan_loaders", "dispatch_plan_trucks", "dispatch_plan_items",
    "dispatch_assignments", "dispatch_trips", "dispatch_trip_events", "dispatch_trip_revisions", "dispatch_delays",
    "dispatch_delay_revisions", "dispatch_devices", "dispatch_sync_ops", "dispatch_sync_conflicts",
)
REPORT_TABLES = (
    "dispatch_shift_closes", "dispatch_handover_notes", "dispatch_shift_reports", "dispatch_alerts", "dispatch_email_log",
)
BASE_TABLES = (
    "public.companies", "public.users", "public.audit_logs", "company_settings", "mine_settings",
    "mine_modules", "equipment",
)

TENANTS = {1: {"company_id": 1, "mine_id": 1}, 2: {"company_id": 2, "mine_id": 2}}

# Day shift 2026-11-10 08:00–20:00 Ulaanbaatar = 00:00–12:00 UTC.
SHIFT_START = datetime(2026, 11, 10, 0, 0, tzinfo=UTC)
SHIFT_END = datetime(2026, 11, 10, 12, 0, tzinfo=UTC)
BEFORE_SHIFT = datetime(2026, 11, 9, 23, 0, tzinfo=UTC)


def at(minutes: float) -> datetime:
    """A moment `minutes` after the shift starts."""

    return SHIFT_START + timedelta(minutes=minutes)


def make_engine(tables):
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)

    # SQLite savepoints need SQLAlchemy to own the transaction.
    @event.listens_for(engine, "connect")
    def on_connect(dbapi_connection, _record):
        dbapi_connection.isolation_level = None
        dbapi_connection.execute("ATTACH DATABASE ':memory:' AS public")

    @event.listens_for(engine, "begin")
    def on_begin(connection):
        connection.exec_driver_sql("BEGIN")

    for name in tables:
        Base.metadata.tables[name].create(engine)
    return engine


def person(role: str, user_id: int = 1, company_id: int = 1, name: str = "Г.Мөнх-Эрдэнэ"):
    return SimpleNamespace(
        id=user_id, company_id=company_id, role=role, full_name=name,
        email=f"user{user_id}@example.test", is_active=True,
    )


# ------------------------------------------------------------------
# Pure rules
# ------------------------------------------------------------------

class RuleTests(unittest.TestCase):
    def test_delay_minutes_clip_to_the_window_and_count_overlap_once(self):
        spans = [
            rules.DelaySpan(at(-30), at(30), "operating"),  # 30 min inside
            rules.DelaySpan(at(20), at(60), "technical"),   # overlaps by 10
            rules.DelaySpan(at(100), None, "planned"),      # still running
        ]
        result = rules.allocate_delay_minutes(spans, at(0), at(120))
        self.assertEqual(result, {"technical": 40.0, "planned": 20.0, "operating": 20.0})

    def test_excavator_waiting(self):
        loads = [at(0), at(5), at(25)]
        self.assertEqual(rules.excavator_waiting_minutes(loads, 4.5), 0.5 + 15.5)
        self.assertIsNone(rules.excavator_waiting_minutes(loads, None))

    def test_reference_cycle_uses_the_median_once_there_are_enough(self):
        self.assertEqual(rules.reference_cycle([12, 13, 14, 15, 40], 9), 14)
        self.assertEqual(rules.reference_cycle([12, 13], 9), 9)
        self.assertIsNone(rules.reference_cycle([], None))

    def test_queue_estimate(self):
        self.assertEqual(rules.estimated_queue_minutes(14.4, 12.0, False), 14.4 - 12.0)
        self.assertEqual(rules.estimated_queue_minutes(10, 12.0, False), 0)
        self.assertEqual(rules.estimated_queue_minutes(30, 12.0, True), 0)
        self.assertEqual(rules.estimated_queue_minutes(None, 12.0, False), 0)

    def test_cycle_flags(self):
        self.assertEqual(rules.cycle_flag(9.2, 18, 45), rules.FLAG_CYCLE_BELOW_MIN)
        self.assertEqual(rules.cycle_flag(50, 18, 45), rules.FLAG_CYCLE_ABOVE_MAX)
        self.assertIsNone(rules.cycle_flag(20, 18, 45))
        self.assertIsNone(rules.cycle_flag(90, 18, 45, spans_delay=True))
        self.assertIsNone(rules.cycle_flag(None, 18, 45))

    def test_review_flags(self):
        self.assertTrue(rules.needs_review([rules.FLAG_POSSIBLE_DUPLICATE]))
        self.assertFalse(rules.needs_review([rules.FLAG_NO_LOAD_FACTOR, rules.FLAG_CLOCK_ADJUSTED]))


class MigrationTests(unittest.TestCase):
    def test_dm2_matches_the_models_and_downgrades(self):
        spec = importlib.util.spec_from_file_location(
            "dm2", BACKEND / "alembic" / "versions" / "a8d0f2b4c6e9_dispatch_records.py"
        )
        migration = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(migration)
        self.assertEqual(migration.down_revision, "f7c9e1a3b5d8")

        engine = make_engine(BASE_TABLES + SETUP_TABLES)
        with engine.begin() as connection:
            with Operations.context(MigrationContext.configure(connection)):
                migration.upgrade()

        inspector = inspect(engine)
        for name in RECORD_TABLES:
            model = Base.metadata.tables[name]
            migrated = {c["name"]: c for c in inspector.get_columns(name)}
            self.assertEqual(set(migrated), {c.name for c in model.columns}, name)
            for column in model.columns:
                if not column.primary_key:
                    self.assertEqual(migrated[column.name]["nullable"], column.nullable, f"{name}.{column.name}")
            self.assertEqual({i["name"] for i in inspector.get_indexes(name)}, {i.name for i in model.indexes}, name)
            self.assertEqual(
                {u["name"] for u in inspector.get_unique_constraints(name)},
                {c.name for c in model.constraints if c.__class__.__name__ == "UniqueConstraint" and c.name},
                name,
            )

        with engine.begin() as connection:
            with Operations.context(MigrationContext.configure(connection)):
                migration.downgrade()
        self.assertFalse(set(inspect(engine).get_table_names()) & set(RECORD_TABLES))
        engine.dispose()


# ------------------------------------------------------------------
# Through the API
# ------------------------------------------------------------------

class DispatchApiCase(unittest.TestCase):
    """A fresh database per test, with the fluorspar sample set up."""

    def setUp(self):
        # D4 tables too: writes now re-check the alert rules.
        self.engine = make_engine(BASE_TABLES + SETUP_TABLES + RECORD_TABLES + REPORT_TABLES)
        self.Session = sessionmaker(bind=self.engine)
        self.clock = {"now": at(380)}  # 14:20 local
        self.current = {"user": person("Administrator")}

        with self.Session() as db:
            for i, letter in ((1, "A"), (2, "B")):
                db.add_all([
                    Company(id=i, company_name=f"Company {letter}", mine_name=f"Pit {letter}", is_active=True),
                    CompanySettings(id=i, company_name=f"Company {letter}"),
                    MineSettings(id=i, company_id=i, mine_name=f"Pit {letter}"),
                ])
            db.commit()
            for i in (1, 2):
                enable_module(db, i, i, "dispatch")
                defaults.ensure_defaults(db, TENANTS[i])
            self._seed_site(db)

        def override_db():
            db = self.Session()
            try:
                yield db
            finally:
                db.close()

        app.dependency_overrides[get_db] = override_db
        app.dependency_overrides[get_current_user] = lambda: self.current["user"]

        def tenant_for(db, current_user):
            return TENANTS[current_user.company_id]

        self.patches = [
            patch("app.services.module_license_service.resolve_authenticated_tenant", side_effect=tenant_for),
            patch("app.routers.dispatch.records.utc_now", side_effect=lambda: self.clock["now"]),
        ]
        for p in self.patches:
            p.start()
        self.client = TestClient(app)

    def tearDown(self):
        for p in self.patches:
            p.stop()
        app.dependency_overrides.clear()
        self.engine.dispose()

    def _seed_site(self, db):
        scope = dict(company_id=1, mine_id=1)
        ids = {}
        for code, model, cls, role in (
            ("MT86-01", "MT86", "haul_truck", "haul"), ("MT86-02", "MT86", "haul_truck", "haul"),
            ("MT86-03", "MT86", "haul_truck", "haul"), ("OLD-01", "OLD", "haul_truck", "haul"),
            ("EX-01", "SDLG", "excavator", "load"), ("EX-02", "SDLG", "excavator", "load"),
            ("LG-01", "SDLG", "loader", "support"),
        ):
            row = Equipment(**scope, code=code, model=model, equipment_class=cls, usage_meter="hours",
                            dispatch_role=role, is_active=True, has_driver_phone=False)
            db.add(row)
            db.flush()
            ids[code] = row.id
        self.eq = ids

        materials = {m.code: m.id for m in db.query(DispatchMaterial).filter_by(**scope)}
        self.ore, self.waste = materials["ore"], materials["waste"]
        for material, tonnes in ((self.ore, 42), (self.waste, 38)):
            db.add(DispatchLoadFactor(**scope, material_id=material, truck_model="MT86", tonnes=tonnes,
                                      valid_from=date(2026, 10, 15), is_void=False))
        points = {}
        for code, kind in (("B12", "load"), ("B07", "load"), ("CR", "dump"), ("D2", "dump")):
            row = DispatchPoint(**scope, code=code, kind=kind, name=code, status="active")
            db.add(row)
            db.flush()
            points[code] = row.id
        self.points = points
        ore_route = DispatchRoute(**scope, code="R1", from_point_id=points["B12"], to_point_id=points["CR"],
                                  cycle_min_minutes=18, cycle_max_minutes=45, is_active=True)
        waste_route = DispatchRoute(**scope, code="R2", from_point_id=points["B07"], to_point_id=points["D2"],
                                    cycle_min_minutes=9, cycle_max_minutes=30, is_active=True)
        db.add_all([ore_route, waste_route])
        db.flush()
        self.ore_route, self.waste_route = ore_route.id, waste_route.id
        self.reasons = {r.code: r.id for r in db.query(DispatchDelayReason).filter_by(**scope)}
        db.commit()

    # --- helpers --------------------------------------------------

    def as_user(self, role, user_id=1, company_id=1):
        self.current["user"] = person(role, user_id, company_id)

    def ok(self, response, code=200):
        self.assertEqual(response.status_code, code, response.text)
        return response.json()

    def code(self, response, status_code):
        self.assertEqual(response.status_code, status_code, response.text)
        return response.json()["detail"]["code"]

    def shift_id(self):
        self.clock["now"] = at(380)
        return self.ok(self.client.get("/api/dispatch/shifts/current"))["id"]

    def plan_body(self, checker_user_id=5):
        return {
            "loaders": [
                {
                    "loader_equipment_id": self.eq["EX-01"], "material_id": self.ore,
                    "load_point_id": self.points["B12"], "dump_point_id": self.points["CR"],
                    "route_id": self.ore_route, "planned_trips": 40, "planned_loads_per_hour": 13.3,
                    "checker_user_id": checker_user_id, "checker_name": "Х.Нармандах",
                    "trucks": [{"truck_equipment_id": self.eq["MT86-01"], "driver_name": "А.Ганзориг"}],
                },
                {
                    "loader_equipment_id": self.eq["EX-02"], "material_id": self.waste,
                    "load_point_id": self.points["B07"], "dump_point_id": self.points["D2"],
                    "route_id": self.waste_route, "planned_trips": 115, "planned_loads_per_hour": 13.3,
                    "checker_user_id": 6, "checker_name": "О.Сувд",
                    "trucks": [
                        {"truck_equipment_id": self.eq["MT86-02"]},
                        {"truck_equipment_id": self.eq["MT86-03"]},
                    ],
                },
            ],
            "items": [],
        }

    def published_shift(self):
        """Publish a plan before the shift starts; returns the shift id."""

        shift = self.shift_id()
        self.clock["now"] = BEFORE_SHIFT
        plan = self.ok(self.client.post(f"/api/dispatch/shifts/{shift}/plan", json={}), 201)
        self.ok(self.client.put(f"/api/dispatch/plans/{plan['id']}", json=self.plan_body()))
        self.ok(self.client.post(f"/api/dispatch/plans/{plan['id']}/publish"))
        self.clock["now"] = at(380)
        return shift

    def load(self, truck, loader, minutes, **extra):
        return self.ok(self.client.post("/api/dispatch/trips", json={
            "truck_equipment_id": self.eq[truck], "loader_equipment_id": self.eq[loader],
            "loaded_at": at(minutes).isoformat(), **extra,
        }), 201)


class ShiftTests(DispatchApiCase):
    def test_current_shift_is_created_from_the_patterns(self):
        self.clock["now"] = at(380)
        body = self.ok(self.client.get("/api/dispatch/shifts/current"))
        self.assertEqual(body["pattern_code"], "day")
        self.assertEqual(body["shift_date"], "2026-11-10")
        self.assertEqual(body["status"], "active")
        self.assertEqual(body["starts_at"], SHIFT_START.isoformat())
        self.assertEqual(body["ends_at"], SHIFT_END.isoformat())

    def test_a_shift_made_by_a_simultaneous_request_is_used(self):
        # Phones syncing as a shift starts may all create it at once. Here
        # another request made it after this one looked: no error, one row.
        from app.models.dispatch import DispatchShiftPattern
        from app.services.dispatch import shift_service

        day = date(2026, 11, 12)
        with self.Session() as db:
            pattern = db.query(DispatchShiftPattern).filter_by(**TENANTS[1], code="day").one()
            made = shift_service.ensure_shift(db, TENANTS[1], pattern.id, day)
            db.commit()
            real_query, calls = db.query, []

            def query(*args, **kwargs):
                calls.append(args)
                if len(calls) == 1:  # this request's first look, before the other one committed
                    return SimpleNamespace(filter_by=lambda **_kw: SimpleNamespace(first=lambda: None))
                return real_query(*args, **kwargs)

            with patch.object(db, "query", side_effect=query):
                found = shift_service.ensure_shift(db, TENANTS[1], pattern.id, day)
            db.commit()
            self.assertEqual(found.id, made.id)
            self.assertEqual(db.query(DispatchShift).filter_by(**TENANTS[1], shift_date=day, pattern_id=pattern.id).count(), 1)

    def test_night_shift_crosses_midnight(self):
        self.clock["now"] = datetime(2026, 11, 10, 18, 0, tzinfo=UTC)  # 02:00 local on the 11th
        body = self.ok(self.client.get("/api/dispatch/shifts/current"))
        self.assertEqual(body["pattern_code"], "night")
        self.assertEqual(body["shift_date"], "2026-11-10")

    def test_shift_times_follow_setup(self):
        patterns = {p["code"]: p for p in self.ok(self.client.get("/api/dispatch/shift-patterns"))}
        self.ok(self.client.patch(f"/api/dispatch/shift-patterns/{patterns['day']['id']}", json={"start_time": "07:00", "end_time": "19:00"}))
        self.ok(self.client.patch(f"/api/dispatch/shift-patterns/{patterns['night']['id']}", json={"start_time": "19:00", "end_time": "07:00"}))
        body = self.ok(self.client.post("/api/dispatch/shifts", json={"pattern_id": patterns["day"]["id"], "shift_date": "2026-11-12"}), 201)
        self.assertEqual(body["starts_at"], datetime(2026, 11, 11, 23, 0, tzinfo=UTC).isoformat())

    def test_crews_rotate_from_the_anchor(self):
        self.ok(self.client.put("/api/dispatch/settings", json={"crew_rotation_anchor": "2026-11-01", "crew_rotation_days": 14}))
        patterns = {p["code"]: p["id"] for p in self.ok(self.client.get("/api/dispatch/shift-patterns"))}

        def crew(pattern, day):
            return self.ok(self.client.post("/api/dispatch/shifts", json={"pattern_id": patterns[pattern], "shift_date": day}), 201)["crew_name"]

        self.assertEqual(crew("day", "2026-11-05"), "А баг")
        self.assertEqual(crew("night", "2026-11-05"), "Б баг")
        self.assertEqual(crew("day", "2026-11-20"), "Б баг")


class PlanTests(DispatchApiCase):
    def test_draft_publish_reopen_versions(self):
        shift = self.shift_id()
        self.clock["now"] = BEFORE_SHIFT
        plan = self.ok(self.client.post(f"/api/dispatch/shifts/{shift}/plan", json={}), 201)
        self.assertEqual((plan["version"], plan["status"]), (1, "draft"))
        self.assertEqual(self.code(self.client.post(f"/api/dispatch/shifts/{shift}/plan", json={}), 409), "draft_exists")
        self.assertEqual(self.code(self.client.post(f"/api/dispatch/plans/{plan['id']}/publish"), 422), "plan_empty")

        saved = self.ok(self.client.put(f"/api/dispatch/plans/{plan['id']}", json=self.plan_body()))
        self.assertEqual(len(saved["loaders"]), 2)

        published = self.ok(self.client.post(f"/api/dispatch/plans/{plan['id']}/publish"))
        self.assertEqual(published["plan"]["status"], "published")
        self.assertEqual(published["assignments_created"], 3)
        self.assertEqual(published["checks"]["total_trips"], 155)
        self.assertEqual(published["checks"]["total_nominal_t"], 40 * 42 + 115 * 38)

        self.assertEqual(self.code(self.client.put(f"/api/dispatch/plans/{plan['id']}", json=self.plan_body()), 409), "plan_not_draft")
        self.assertEqual(self.code(self.client.post(f"/api/dispatch/shifts/{shift}/plan", json={}), 409), "plan_published")

        draft = self.ok(self.client.post(f"/api/dispatch/plans/{plan['id']}/reopen"), 201)
        self.assertEqual((draft["version"], draft["status"]), (2, "draft"))
        self.assertEqual(len(draft["loaders"]), 2)

        # Before the shift starts, a republish replaces the assignments.
        body = self.plan_body()
        body["loaders"][1]["trucks"] = [{"truck_equipment_id": self.eq["MT86-02"]}]
        self.ok(self.client.put(f"/api/dispatch/plans/{draft['id']}", json=body))
        again = self.ok(self.client.post(f"/api/dispatch/plans/{draft['id']}/publish"))
        self.assertEqual(again["assignments_created"], 2)
        self.clock["now"] = at(10)
        self.assertEqual(len(self.ok(self.client.get(f"/api/dispatch/shifts/{shift}/assignments"))), 2)

        with self.Session() as db:
            from app.models.dispatch_records import DispatchShiftPlan
            self.assertEqual(db.get(DispatchShiftPlan, plan["id"]).status, "superseded")

    def test_republish_after_the_shift_started_leaves_assignments(self):
        shift = self.published_shift()
        plan = self.ok(self.client.get(f"/api/dispatch/shifts/{shift}/plan"))
        draft = self.ok(self.client.post(f"/api/dispatch/plans/{plan['id']}/reopen"), 201)
        result = self.ok(self.client.post(f"/api/dispatch/plans/{draft['id']}/publish"))
        self.assertEqual(result["assignments_created"], 0)
        self.assertEqual(len(self.ok(self.client.get(f"/api/dispatch/shifts/{shift}/assignments"))), 3)

    def test_plan_validation(self):
        shift = self.shift_id()
        plan = self.ok(self.client.post(f"/api/dispatch/shifts/{shift}/plan", json={}), 201)
        url = f"/api/dispatch/plans/{plan['id']}"

        twice = self.plan_body()
        twice["loaders"][1]["trucks"] = [{"truck_equipment_id": self.eq["MT86-01"]}]
        self.assertEqual(self.code(self.client.put(url, json=twice), 422), "truck_already_assigned")

        wrong = self.plan_body()
        wrong["loaders"][0]["loader_equipment_id"] = self.eq["LG-01"]
        self.assertEqual(self.code(self.client.put(url, json=wrong), 422), "equipment_role")

    def test_check_warnings(self):
        shift = self.shift_id()
        plan = self.ok(self.client.post(f"/api/dispatch/shifts/{shift}/plan", json={}), 201)
        body = self.plan_body(checker_user_id=None)
        body["loaders"][0]["checker_name"] = None
        body["loaders"][0]["planned_trips"] = 500
        body["loaders"][1]["trucks"] = [
            {"truck_equipment_id": self.eq["OLD-01"], "uncertain": True, "uncertain_note": "16:30"},
        ]
        self.ok(self.client.put(f"/api/dispatch/plans/{plan['id']}", json=body))
        result = self.ok(self.client.post(f"/api/dispatch/plans/{plan['id']}/check"))
        codes = {w["code"] for w in result["warnings"]}
        self.assertTrue({
            "loader_without_checker", "over_loader_capacity", "truck_uncertain", "no_load_factor", "trucks_not_planned",
        } <= codes, codes)
        # A missing factor means no total, never a partial sum.
        self.assertIsNone(result["total_nominal_t"])

    def test_copy_from_previous_shift_keeps_the_time_of_day(self):
        first = self.shift_id()
        plan = self.ok(self.client.post(f"/api/dispatch/shifts/{first}/plan", json={}), 201)
        body = self.plan_body()
        body["items"] = [{
            "kind": "planned_delay", "reason_id": self.reasons["shift_handover"],
            "starts_at": at(0).isoformat(), "ends_at": at(20).isoformat(), "scope": "all",
        }]
        self.ok(self.client.put(f"/api/dispatch/plans/{plan['id']}", json=body))
        self.ok(self.client.post(f"/api/dispatch/plans/{plan['id']}/publish"))

        patterns = {p["code"]: p["id"] for p in self.ok(self.client.get("/api/dispatch/shift-patterns"))}
        nxt = self.ok(self.client.post("/api/dispatch/shifts", json={"pattern_id": patterns["day"], "shift_date": "2026-11-11"}), 201)
        copy = self.ok(self.client.post(f"/api/dispatch/shifts/{nxt['id']}/plan", json={"copy_from_shift_id": first}), 201)
        self.assertEqual(len(copy["loaders"]), 2)
        self.assertEqual(copy["items"][0]["starts_at"], (at(0) + timedelta(days=1)).isoformat())

    def test_roles(self):
        shift = self.shift_id()
        for role in ("Dispatcher", "Load Checker", "Viewer"):
            self.as_user(role, 9)
            self.assertEqual(self.client.post(f"/api/dispatch/shifts/{shift}/plan", json={}).status_code, 403, role)
        self.as_user("Superintendent", 9)
        self.ok(self.client.post(f"/api/dispatch/shifts/{shift}/plan", json={}), 201)


class AssignmentTests(DispatchApiCase):
    def test_move_closes_the_old_row_and_keeps_history(self):
        shift = self.published_shift()
        self.as_user("Dispatcher", 3)
        moved = self.ok(self.client.post(f"/api/dispatch/shifts/{shift}/assignments", json={
            "truck_equipment_id": self.eq["MT86-03"], "loader_equipment_id": self.eq["EX-01"], "reason": "EX-01 waits",
        }), 201)
        self.assertEqual(moved["source"], "dispatcher")
        self.assertEqual(moved["route_id"], self.ore_route)

        history = [
            r for r in self.ok(self.client.get(f"/api/dispatch/shifts/{shift}/assignments/history"))
            if r["truck_equipment_id"] == self.eq["MT86-03"]
        ]
        self.assertEqual(len(history), 2)
        self.assertEqual(history[0]["valid_to"], at(380).isoformat())
        self.assertIsNone(history[1]["valid_to"])
        self.assertEqual(self.code(self.client.post(f"/api/dispatch/shifts/{shift}/assignments", json={
            "truck_equipment_id": self.eq["MT86-03"], "loader_equipment_id": self.eq["EX-01"],
        }), 422), "already_there")

    def test_preview_changes_nothing(self):
        shift = self.published_shift()
        for minutes in (0, 15, 30, 45, 60, 75):
            self.load("MT86-02", "EX-02", minutes)
        before = self.ok(self.client.get(f"/api/dispatch/shifts/{shift}/assignments"))
        preview = self.ok(self.client.post(f"/api/dispatch/shifts/{shift}/assignments/preview", json={
            "truck_equipment_id": self.eq["MT86-03"], "loader_equipment_id": self.eq["EX-01"],
        }))
        self.assertTrue(preview["is_forecast"])
        self.assertEqual(preview["from_loader_id"], self.eq["EX-02"])
        self.assertLess(preview["from_match_after"], preview["from_match_before"])
        self.assertEqual(self.ok(self.client.get(f"/api/dispatch/shifts/{shift}/assignments")), before)
        ex2 = next(e for e in preview["effects"] if e["loader_id"] == self.eq["EX-02"])
        self.assertEqual((ex2["cycle_min"], ex2["cycle_source"]), (15.0, "shift"))  # five 15-minute cycles

    def test_preview_change_by_hand(self):
        """MT86-01 leaves EX-01 (truck-limited) for EX-02 (already at its loading limit).

        By hand: 340 min (5.67 h) of the shift are left. EX-01's cycle is its
        route minimum, 18 min (no cycles measured yet), so one truck makes
        60 / 18 = 3.33 loads/h x 42 t. EX-02 with two trucks on a 9-minute
        cycle already loads 13.3/h, its limit, so a third truck only queues.
        The shift loses that truck's output for the rest of the shift (793 t),
        not a whole shift (1,680 t), and gains nothing at EX-02.
        """
        shift = self.published_shift()
        preview = self.ok(self.client.post(f"/api/dispatch/shifts/{shift}/assignments/preview", json={
            "truck_equipment_id": self.eq["MT86-01"], "loader_equipment_id": self.eq["EX-02"],
        }))
        hours_left = 340 / 60
        one_truck = round(60 / 18 * hours_left * 42)
        self.assertEqual(one_truck, 793)
        self.assertEqual(preview["remaining_hours"], round(hours_left, 2))

        effects = {e["loader_id"]: e for e in preview["effects"]}
        ex1, ex2 = effects[self.eq["EX-01"]], effects[self.eq["EX-02"]]
        self.assertEqual((ex1["kind"], ex1["change_t"]), ("ore", -one_truck))
        self.assertEqual((ex1["loads_per_hour_before"], ex1["loads_per_hour_after"]), (3.3, 0.0))
        self.assertEqual((ex1["cycle_min"], ex1["cycle_source"], ex1["cycle_measured"]), (18.0, "route_min", False))
        self.assertTrue(ex2["at_limit_before"])
        self.assertEqual((ex2["kind"], ex2["change_t"]), ("waste", 0))
        self.assertEqual((ex2["loads_per_hour_before"], ex2["loads_per_hour_after"], ex2["loading_limit_per_hour"]), (13.3, 13.3, 13.3))

        # The panel shows only the change; it equals the per-excavator parts.
        self.assertEqual((preview["change_total_t"], preview["change_ore_t"]), (-one_truck, -one_truck))
        before, after = preview["forecast_before"], preview["forecast_after"]
        self.assertEqual(after["total_t"] - before["total_t"], -one_truck)
        self.assertEqual(after["ore_t"] - before["ore_t"], -one_truck)


class ReferenceCycleTests(DispatchApiCase):
    """T8: a route's reference cycle. Order: the 14-shift median (at least
    10 clean cycles), else this shift's median (at least 5), else the
    route's set minimum (18 min on the ore route here)."""

    def old_shifts(self, current_id, count, days_back=30):
        """`count` earlier shifts, newest first, one a day from `days_back` days before."""

        with self.Session() as db:
            current = db.get(DispatchShift, current_id)
            ids = []
            for k in range(count):
                back = timedelta(days=days_back + k)
                row = DispatchShift(**TENANTS[1], pattern_id=current.pattern_id, shift_date=current.shift_date - back,
                                    starts_at=current.starts_at - back, ends_at=current.ends_at - back)
                db.add(row)
                db.flush()
                ids.append(row.id)
            db.commit()
        return ids

    def cycles(self, shift_id, minutes, **extra):
        with self.Session() as db:
            shift = db.get(DispatchShift, shift_id)
            for i, value in enumerate(minutes):
                db.add(DispatchTrip(**TENANTS[1], shift_id=shift_id, truck_equipment_id=self.eq["MT86-01"],
                                    loader_equipment_id=self.eq["EX-01"], material_id=self.ore, route_id=self.ore_route,
                                    loaded_at=shift.starts_at + timedelta(minutes=30 * (i + 1)), cycle_min=value, **extra))
            db.commit()

    def ref(self, shift_id):
        with self.Session() as db:
            info = cycle_reference.References(db, TENANTS[1], db.get(DispatchShift, shift_id)).info(self.ore_route)
        return info["cycle_min"], info["source"]

    def test_median_and_each_fallback_level(self):
        current = self.shift_id()
        self.assertEqual(self.ref(current), (18.0, "route_min"))
        self.cycles(current, [20, 22, 24, 26])
        self.assertEqual(self.ref(current), (18.0, "route_min"))  # four of this shift's cycles: not enough
        self.cycles(current, [28])
        self.assertEqual(self.ref(current), (24.0, "shift"))  # median of 20, 22, 24, 26, 28

        old = self.old_shifts(current, 1)[0]
        self.cycles(old, [25, 25, 25, 25])
        self.assertEqual(self.ref(current), (24.0, "shift"))  # nine in the window: still this shift
        self.cycles(old, [25])
        self.assertEqual(self.ref(current), (25.0, "history"))  # ten: 20 22 24 25 25 | 25 25 25 26 28
        # From the old shift only its own five count, not the later shift's: "shift", not "history".
        self.assertEqual(self.ref(old), (25.0, "shift"))

    def test_window_stops_at_fourteen_shifts(self):
        current = self.shift_id()
        with self.Session() as db:
            starts = db.get(DispatchShift, current).starts_at
            in_window = db.query(DispatchShift).filter_by(**TENANTS[1]).filter(DispatchShift.starts_at <= starts).count()
        # Enough old shifts that the oldest falls just outside the 14.
        old = self.old_shifts(current, cycle_reference.REFERENCE_SHIFTS - in_window + 1)
        self.cycles(old[-1], [60] * 10)
        self.assertEqual(self.ref(current), (18.0, "route_min"))
        self.cycles(old[0], [25] * 10)
        self.assertEqual(self.ref(current), (25.0, "history"))

    def test_void_delay_and_outlier_cycles_are_left_out(self):
        current = self.shift_id()
        old = self.old_shifts(current, 1)[0]
        self.cycles(old, [25] * 9)
        self.cycles(old, [40], status="void")
        self.cycles(old, [40], cycle_spans_delay=True)
        self.cycles(old, [90], flags=[rules.FLAG_CYCLE_ABOVE_MAX], status="needs_review")
        self.cycles(old, [5], flags=[rules.FLAG_CYCLE_BELOW_MIN], status="needs_review")
        self.assertEqual(self.ref(current), (18.0, "route_min"))  # nine clean cycles only
        self.cycles(old, [25])
        self.assertEqual(self.ref(current), (25.0, "history"))

    def test_new_shift_with_history_uses_the_measured_cycle(self):
        """The case from the 02 check: a shift with no cycles of its own and
        13 earlier shifts behind it gets the route's ~25 min, not the 18-min
        minimum. One EX-01 truck then makes 60 / 25 = 2.4 loads/h; moving it
        to the full EX-02 loses 2.4 x 5.67 h x 42 t = 571 t, not 793 t."""

        shift = self.published_shift()
        for old in self.old_shifts(shift, 13):
            self.cycles(old, [24, 25, 26])
        self.assertEqual(self.ref(shift), (25.0, "history"))

        preview = self.ok(self.client.post(f"/api/dispatch/shifts/{shift}/assignments/preview", json={
            "truck_equipment_id": self.eq["MT86-01"], "loader_equipment_id": self.eq["EX-02"],
        }))
        ex1 = next(e for e in preview["effects"] if e["loader_id"] == self.eq["EX-01"])
        self.assertEqual((ex1["cycle_min"], ex1["cycle_source"], ex1["cycle_measured"]), (25.0, "history", True))
        self.assertEqual(ex1["change_t"], -round(60 / 25 * 340 / 60 * 42))
        self.assertEqual(ex1["change_t"], -571)


class TripTests(DispatchApiCase):
    def test_load_opens_a_trip_with_nominal_tonnes(self):
        self.published_shift()
        trip = self.load("MT86-01", "EX-01", 30)
        self.assertEqual(trip["lifecycle"], "open")
        self.assertEqual(trip["status"], "validated")
        self.assertEqual(trip["material_id"], self.ore)
        self.assertEqual(trip["nominal_t"], 42)
        self.assertIsNone(trip["weighed_t"])
        self.assertEqual(trip["source"], "dispatcher_radio")
        self.assertEqual(trip["seq"], 1)
        self.assertIsNone(trip["cycle_min"])

    def test_dump_or_confirmation_closes_a_trip(self):
        self.published_shift()
        first = self.load("MT86-01", "EX-01", 30)
        closed = self.ok(self.client.post(f"/api/dispatch/trips/{first['id']}/dump", json={"dumped_at": at(40).isoformat()}))
        self.assertEqual((closed["lifecycle"], closed["closed_by"]), ("closed", "dump"))
        self.assertEqual(self.code(self.client.post(f"/api/dispatch/trips/{first['id']}/dump", json={}), 409), "trip_closed")

        second = self.load("MT86-01", "EX-01", 60)
        confirmed = self.ok(self.client.post(f"/api/dispatch/trips/{second['id']}/dump", json={"confirm": True}))
        self.assertEqual(confirmed["closed_by"], "dispatcher_confirm")
        self.assertIsNone(confirmed["dumped_at"])

        third = self.load("MT86-01", "EX-01", 90)
        self.assertEqual(self.code(self.client.post(
            f"/api/dispatch/trips/{third['id']}/dump", json={"dumped_at": at(80).isoformat()},
        ), 422), "dump_before_load")

    def test_factor_is_taken_by_date_and_old_trips_keep_their_tonnes(self):
        self.published_shift()
        trip = self.load("MT86-01", "EX-01", 30)
        self.ok(self.client.post("/api/dispatch/load-factors", json={
            "material_id": self.ore, "truck_model": "MT86", "tonnes": 50, "valid_from": "2026-11-10",
        }), 201)
        newer = self.load("MT86-01", "EX-01", 60)
        self.assertEqual(newer["nominal_t"], 50)
        self.assertEqual(self.ok(self.client.get(f"/api/dispatch/trips/{trip['id']}"))["nominal_t"], 42)

    def test_missing_factor_is_not_zero(self):
        self.shift_id()
        trip = self.ok(self.client.post("/api/dispatch/trips", json={
            "truck_equipment_id": self.eq["OLD-01"], "loader_equipment_id": self.eq["EX-01"],
            "loaded_at": at(30).isoformat(), "material_id": self.ore,
        }), 201)
        self.assertIsNone(trip["nominal_t"])
        self.assertIn("no_load_factor", trip["flags"])
        self.assertEqual(trip["status"], "validated")

    def test_cycles_are_load_to_load_and_flagged_against_the_route(self):
        self.published_shift()
        self.load("MT86-01", "EX-01", 0)
        good = self.load("MT86-01", "EX-01", 25)
        self.assertEqual(good["cycle_min"], 25)
        self.assertEqual(good["status"], "validated")
        short = self.load("MT86-01", "EX-01", 34.2)
        self.assertEqual(short["cycle_min"], 9.2)
        self.assertIn("cycle_below_min", short["flags"])
        self.assertEqual(short["status"], "needs_review")

    def test_possible_duplicate_goes_to_review(self):
        self.published_shift()
        self.load("MT86-01", "EX-01", 30)
        twin = self.load("MT86-01", "EX-01", 32)
        self.assertIn("possible_duplicate", twin["flags"])
        self.assertEqual(twin["status"], "needs_review")

    def test_truck_not_in_plan_or_on_another_loader(self):
        self.published_shift()
        stray = self.ok(self.client.post("/api/dispatch/trips", json={
            "truck_equipment_id": self.eq["OLD-01"], "loader_equipment_id": self.eq["EX-01"],
            "loaded_at": at(30).isoformat(), "material_id": self.ore,
        }), 201)
        self.assertIn("not_in_plan", stray["flags"])
        wrong = self.load("MT86-02", "EX-01", 40, material_id=self.ore)
        self.assertIn("assignment_mismatch", wrong["flags"])

    def test_correction_keeps_the_original_and_needs_a_reason(self):
        self.published_shift()
        trip = self.load("MT86-01", "EX-01", 30)
        url = f"/api/dispatch/trips/{trip['id']}"
        self.assertEqual(self.client.post(f"{url}/correct", json={"material_id": self.waste}).status_code, 422)
        self.assertEqual(self.client.post(f"{url}/correct", json={"reason": "x", "material_id": self.waste}).status_code, 422)
        self.assertEqual(self.code(self.client.post(f"{url}/correct", json={"reason": "Nothing"}), 422), "no_changes")

        corrected = self.ok(self.client.post(f"{url}/correct", json={"reason": "Wrong button", "material_id": self.waste}))
        self.assertEqual(corrected["status"], "corrected")
        self.assertEqual(corrected["nominal_t"], 38)

        history = self.ok(self.client.get(f"{url}/history"))
        self.assertEqual(len(history), 1)
        self.assertEqual(history[0]["reason"], "Wrong button")
        self.assertEqual(history[0]["before"]["material_id"], self.ore)
        self.assertEqual(history[0]["before"]["nominal_t"], 42)
        self.assertEqual(history[0]["after"]["material_id"], self.waste)

    def test_void_never_deletes_and_cycles_follow(self):
        self.published_shift()
        self.load("MT86-01", "EX-01", 0)
        middle = self.load("MT86-01", "EX-01", 20)
        last = self.load("MT86-01", "EX-01", 40)
        self.assertEqual(last["cycle_min"], 20)

        url = f"/api/dispatch/trips/{middle['id']}"
        voided = self.ok(self.client.post(f"{url}/correct", json={"reason": "Wrong tap", "void": True}))
        self.assertEqual(voided["status"], "void")
        self.assertEqual(self.ok(self.client.get(f"/api/dispatch/trips/{last['id']}"))["cycle_min"], 40)
        self.assertEqual(self.code(self.client.post(f"{url}/correct", json={"reason": "Again", "void": True}), 409), "trip_void")
        with self.Session() as db:
            self.assertIsNotNone(db.get(DispatchTrip, middle["id"]))

    def test_mark_reviewed_is_logged(self):
        self.published_shift()
        self.load("MT86-01", "EX-01", 30)
        twin = self.load("MT86-01", "EX-01", 32)
        url = f"/api/dispatch/trips/{twin['id']}"
        self.assertEqual(self.ok(self.client.post(f"{url}/mark-reviewed", json={}))["status"], "validated")
        self.assertEqual(len(self.ok(self.client.get(f"{url}/history"))), 1)
        self.assertEqual(self.code(self.client.post(f"{url}/mark-reviewed", json={}), 409), "not_in_review")

    def test_list_tabs(self):
        shift = self.published_shift()
        first = self.load("MT86-01", "EX-01", 0)
        self.ok(self.client.post(f"/api/dispatch/trips/{first['id']}/dump", json={"dumped_at": at(10).isoformat()}))
        self.load("MT86-01", "EX-01", 2)
        third = self.load("MT86-02", "EX-02", 20)
        self.ok(self.client.post(f"/api/dispatch/trips/{third['id']}/correct", json={"reason": "Fix it", "note": "x"}))

        body = self.ok(self.client.get("/api/dispatch/trips", params={"shift_id": shift}))
        self.assertEqual(body["counts"], {"all": 3, "open": 2, "review": 1, "corrected": 1, "void": 0})
        review = self.ok(self.client.get("/api/dispatch/trips", params={"shift_id": shift, "tab": "review"}))
        self.assertEqual(len(review["items"]), 1)
        self.assertEqual(review["items"][0]["truck"], "MT86-01")

    def test_roles_and_tenants(self):
        self.published_shift()
        trip = self.load("MT86-01", "EX-01", 30)
        body = {"truck_equipment_id": self.eq["MT86-01"], "loader_equipment_id": self.eq["EX-01"]}
        for role in ("Load Checker", "Viewer"):
            self.as_user(role, 9)
            self.assertEqual(self.client.post("/api/dispatch/trips", json=body).status_code, 403, role)
            self.assertEqual(self.client.post(f"/api/dispatch/trips/{trip['id']}/correct", json={"reason": "Nope", "void": True}).status_code, 403, role)

        self.as_user("Administrator", 21, company_id=2)
        self.assertEqual(self.ok(self.client.get("/api/dispatch/trips"))["items"], [])
        self.assertEqual(self.client.get(f"/api/dispatch/trips/{trip['id']}").status_code, 404)


class DelayTests(DispatchApiCase):
    def start(self, equipment, reason, minutes, end=None, **extra):
        body = {
            "equipment_ids": [self.eq[e] for e in equipment], "reason_id": self.reasons[reason],
            "started_at": at(minutes).isoformat(), **extra,
        }
        if end is not None:
            body["ended_at"] = at(end).isoformat()
        return self.client.post("/api/dispatch/delays", json=body)

    def test_start_and_end(self):
        self.published_shift()
        rows = self.ok(self.start(["MT86-01"], "breakdown", 100), 201)
        self.assertEqual(rows[0]["category"], "technical")
        self.assertIsNone(rows[0]["ended_at"])
        url = f"/api/dispatch/delays/{rows[0]['id']}"
        ended = self.ok(self.client.post(f"{url}/end", json={"ended_at": at(150).isoformat()}))
        self.assertEqual(ended["ended_at"], at(150).isoformat())
        self.assertEqual(self.code(self.client.post(f"{url}/end", json={}), 409), "delay_ended")

    def test_all_equipment_entry_is_grouped(self):
        self.published_shift()
        rows = self.ok(self.start(["MT86-01", "MT86-02", "EX-01"], "shift_handover", 0, 20), 201)
        self.assertEqual(len(rows), 3)
        self.assertEqual(len({r["group_uuid"] for r in rows}), 1)
        self.assertIsNotNone(rows[0]["group_uuid"])

    def test_rules(self):
        self.published_shift()
        self.assertEqual(self.code(self.start(["MT86-01"], "queue", 10), 422), "computed_reason")
        self.assertEqual(self.code(self.start(["MT86-01"], "other", 10), 422), "note_required")
        self.ok(self.start(["MT86-01"], "other", 10, note="Дугуй шалгах"), 201)

        self.as_user("Load Checker", 5)
        self.assertEqual(self.code(self.start(["MT86-02"], "weather", 30), 403), "reason_not_allowed")
        self.ok(self.start(["MT86-02"], "meal_break", 30, 60), 201)

    def test_overlap_is_flagged(self):
        self.published_shift()
        first = self.ok(self.start(["MT86-01"], "refuelling", 50), 201)[0]
        self.ok(self.start(["MT86-01"], "breakdown", 60), 201)
        body = self.ok(self.client.get("/api/dispatch/delays", params={"equipment_id": self.eq["MT86-01"]}))
        older = next(d for d in body["items"] if d["id"] == first["id"])
        self.assertIn("overlap", older["flags"])
        self.assertEqual(older["status"], "needs_review")

    def test_correction_and_void_keep_history(self):
        self.published_shift()
        row = self.ok(self.start(["MT86-01"], "refuelling", 50, 60), 201)[0]
        url = f"/api/dispatch/delays/{row['id']}"
        changed = self.ok(self.client.post(f"{url}/correct", json={"reason": "Was a breakdown", "reason_id": self.reasons["breakdown"]}))
        self.assertEqual((changed["category"], changed["status"]), ("technical", "corrected"))
        history = self.ok(self.client.get(f"{url}/history"))
        self.assertEqual(history[0]["before"]["category"], "operating")
        self.assertEqual(self.ok(self.client.post(f"{url}/correct", json={"reason": "Never happened", "void": True}))["status"], "void")
        self.assertEqual(self.code(self.client.post(f"{url}/correct", json={"reason": "Again", "void": True}), 409), "delay_void")

    def test_maintenance_notice(self):
        self.published_shift()
        row = self.ok(self.start(["MT86-01"], "breakdown", 100), 201)[0]
        url = f"/api/dispatch/delays/{row['id']}"
        self.assertIsNotNone(self.ok(self.client.post(f"{url}/notify-maintenance"))["maintenance_notified_at"])
        acked = self.ok(self.client.post(f"{url}/maintenance-ack", json={"by_name": "Б.Энх", "expected_ready_at": at(500).isoformat()}))
        self.assertEqual(acked["maintenance_ack_by_name"], "Б.Энх")
        self.assertEqual(acked["expected_ready_at"], at(500).isoformat())

    def test_time_model(self):
        shift = self.published_shift()
        self.ok(self.start(["MT86-01"], "breakdown", 100, 200), 201)   # 100 technical
        self.ok(self.start(["MT86-02"], "refuelling", 30, 45), 201)    # 15 operating
        self.ok(self.start(["MT86-03"], "meal_break", 300, 330), 201)  # 30 planned
        self.clock["now"] = at(380)
        body = self.ok(self.client.get(f"/api/dispatch/shifts/{shift}/time-model"))
        self.assertEqual(body["trucks"], 3)
        self.assertEqual(body["total"], 3 * 380)
        self.assertEqual(body["technical"], 100)
        self.assertEqual(body["operating"], 15)
        self.assertEqual(body["planned"], 30)
        self.assertEqual(body["worked"], 3 * 380 - 145)
        self.assertAlmostEqual(body["availability"], (1140 - 100) / 1140)
        self.assertAlmostEqual(body["utilisation"], 995 / 1040)

    def test_time_model_is_unknown_with_no_trucks(self):
        shift = self.shift_id()
        body = self.ok(self.client.get(f"/api/dispatch/shifts/{shift}/time-model"))
        self.assertIsNone(body["availability"])
        self.assertIsNone(body["worked"])

    def test_cycle_across_a_delay_is_left_out(self):
        self.published_shift()
        self.load("MT86-01", "EX-01", 0)
        self.ok(self.start(["MT86-01"], "breakdown", 30, 200), 201)
        trip = self.load("MT86-01", "EX-01", 220)
        self.assertEqual(trip["cycle_min"], 220)
        self.assertTrue(trip["cycle_spans_delay"])
        self.assertNotIn("cycle_above_max", trip["flags"])

    def test_computed_delays_follow_the_load_log(self):
        shift = self.published_shift()
        # 13.3 loads/h = 4.51 min a load: the 30-min gap is mostly waiting.
        self.load("MT86-02", "EX-02", 0)
        self.load("MT86-03", "EX-02", 5)
        self.load("MT86-02", "EX-02", 35)
        body = self.ok(self.client.get("/api/dispatch/delays", params={"shift_id": shift}))
        waiting = next(c for c in body["computed"] if c["reason_code"] == "waiting_for_truck")
        self.assertEqual(waiting["equipment"], "EX-02")
        self.assertFalse(waiting["estimated"])
        self.assertAlmostEqual(waiting["minutes"], (5 - 60 / 13.3) + (30 - 60 / 13.3), places=0)


class SyncTests(DispatchApiCase):
    DEVICE = "device-0000-aaaa"

    def op(self, uid, seq, kind, minutes, payload=None, base=None):
        return {
            "client_uuid": f"client-{uid:08d}", "seq": seq, "type": kind,
            "device_time": at(minutes).isoformat(), "payload": payload or {}, "base": base or {},
        }

    def load_op(self, uid, seq, truck, loader, minutes, **extra):
        return self.op(uid, seq, "load.create", minutes, {
            "truck_equipment_id": self.eq[truck], "loader_equipment_id": self.eq[loader], **extra,
        })

    def send(self, ops, device_now=None, device=None):
        return self.ok(self.client.post("/api/dispatch/sync", json={
            "device_id": device or self.DEVICE,
            "device_now": (device_now or self.clock["now"]).isoformat(),
            "ops": ops,
        }))

    def setUp(self):
        super().setUp()
        self.shift = self.published_shift()
        self.as_user("Load Checker", 5)

    def trips(self):
        self.as_user("Dispatcher", 3)
        body = self.ok(self.client.get("/api/dispatch/trips", params={"shift_id": self.shift}))
        self.as_user("Load Checker", 5)
        return body["items"]

    def test_resending_a_batch_never_double_counts(self):
        ops = [self.load_op(1, 1, "MT86-01", "EX-01", 30), self.load_op(2, 2, "MT86-01", "EX-01", 60)]
        first = self.send(ops)
        self.assertEqual([r["result"] for r in first["results"]], ["accepted", "accepted"])
        second = self.send(ops)
        self.assertEqual([r["result"] for r in second["results"]], ["duplicate", "duplicate"])
        self.assertEqual(second["results"][0]["record"], first["results"][0]["record"])
        self.assertEqual(len(self.trips()), 2)

    def test_ops_apply_in_sequence_order(self):
        self.send([self.load_op(2, 2, "MT86-01", "EX-01", 60), self.load_op(1, 1, "MT86-01", "EX-01", 30)])
        seqs = {t["loaded_at"]: t["seq"] for t in self.trips()}
        self.assertEqual(seqs[at(30).isoformat()], 1)
        self.assertEqual(seqs[at(60).isoformat()], 2)

    def test_a_missing_seq_can_arrive_later(self):
        self.send([self.load_op(3, 3, "MT86-01", "EX-01", 90)])
        self.send([self.load_op(1, 1, "MT86-01", "EX-01", 30)])
        by_time = sorted(self.trips(), key=lambda t: t["loaded_at"])
        self.assertEqual(by_time[1]["cycle_min"], 60)

    def test_small_clock_difference_is_left_alone(self):
        self.send([self.load_op(1, 1, "MT86-01", "EX-01", 30)], device_now=self.clock["now"] - timedelta(seconds=90))
        trip = self.trips()[0]
        self.assertEqual(trip["loaded_at"], at(30).isoformat())
        self.assertNotIn("clock_adjusted", trip["flags"])

    def test_large_clock_difference_is_corrected_and_the_raw_time_kept(self):
        # The phone is 10 minutes slow: it says 30, the truth is 40.
        self.send([self.load_op(1, 1, "MT86-01", "EX-01", 30)], device_now=self.clock["now"] - timedelta(minutes=10))
        trip = self.trips()[0]
        self.assertEqual(trip["loaded_at"], at(40).isoformat())
        self.assertIn("clock_adjusted", trip["flags"])
        with self.Session() as db:
            row = db.get(DispatchTrip, trip["id"])
            self.assertEqual(row.device_loaded_at.replace(tzinfo=UTC), at(30))

    def test_truck_moved_while_offline_makes_a_conflict(self):
        self._make_conflict()

    def _make_conflict(self):
        self.as_user("Dispatcher", 3)
        self.clock["now"] = at(300)
        self.ok(self.client.post(f"/api/dispatch/shifts/{self.shift}/assignments", json={
            "truck_equipment_id": self.eq["MT86-02"], "loader_equipment_id": self.eq["EX-01"],
        }), 201)
        self.clock["now"] = at(380)
        self.as_user("Load Checker", 5)

        result = self.send([self.load_op(1, 1, "MT86-02", "EX-02", 310)])["results"][0]
        self.assertEqual(result["result"], "conflict")
        self.assertEqual(result["code"], "assignment_mismatch")
        trip = self.trips()[0]
        self.assertEqual(trip["status"], "needs_review")
        self.assertEqual(trip["loader"], "EX-02")
        conflicts = self.ok(self.client.get("/api/dispatch/phone/conflicts"))
        self.assertEqual(len(conflicts), 1)
        self.assertEqual(conflicts[0]["detail"]["assigned_loader_id"], self.eq["EX-01"])
        return result["conflict_id"], trip["id"]

    def _resolve(self, conflict_id, choice, **extra):
        return self.send([self.op(50, 50, "conflict.resolve", 380, {"conflict_id": conflict_id, "choice": choice, **extra})])["results"][0]

    def _history(self, trip_id):
        self.as_user("Dispatcher", 3)
        body = self.ok(self.client.get(f"/api/dispatch/trips/{trip_id}/history"))
        self.as_user("Load Checker", 5)
        return body

    def test_conflict_keep(self):
        conflict_id, trip_id = self._make_conflict()
        self.assertEqual(self._resolve(conflict_id, "keep")["result"], "accepted")
        self.assertEqual(self.ok(self.client.get("/api/dispatch/phone/conflicts")), [])
        trip = self.trips()[0]
        self.assertEqual(trip["truck"], "MT86-02")
        # Still in the dispatcher's review list.
        self.assertEqual(trip["status"], "needs_review")
        self.assertEqual(self._history(trip_id)[0]["channel"], "sync_resolution")

    def test_conflict_other_truck_keeps_the_original(self):
        conflict_id, trip_id = self._make_conflict()
        result = self._resolve(conflict_id, "other_truck", truck_equipment_id=self.eq["MT86-03"])
        self.assertEqual(result["result"], "accepted")
        trip = self.trips()[0]
        self.assertEqual((trip["truck"], trip["status"]), ("MT86-03", "corrected"))
        self.assertEqual(self._history(trip_id)[0]["before"]["truck_equipment_id"], self.eq["MT86-02"])

    def test_conflict_cancel_voids_with_the_original_kept(self):
        conflict_id, trip_id = self._make_conflict()
        self.assertEqual(self._resolve(conflict_id, "cancel")["result"], "accepted")
        self.assertEqual(self.trips(), [])
        with self.Session() as db:
            self.assertEqual(db.get(DispatchTrip, trip_id).status, "void")
        self.assertEqual(self._history(trip_id)[0]["before"]["status"], "needs_review")

    def test_radio_trip_is_linked_not_doubled(self):
        self.as_user("Dispatcher", 3)
        radio = self.load("MT86-01", "EX-01", 100)
        self.as_user("Load Checker", 5)
        result = self.send([self.load_op(1, 1, "MT86-01", "EX-01", 103)])["results"][0]
        self.assertEqual(result["result"], "accepted")
        self.assertTrue(result["linked_to_radio"])
        self.assertEqual(result["record"]["id"], radio["id"])
        trips = self.trips()
        self.assertEqual(len(trips), 1)
        self.assertEqual(trips[0]["loaded_at"], at(100).isoformat())

    def test_two_radio_candidates_go_to_review(self):
        self.as_user("Dispatcher", 3)
        self.load("MT86-01", "EX-01", 100)
        self.load("MT86-01", "EX-01", 104)
        self.as_user("Load Checker", 5)
        result = self.send([self.load_op(1, 1, "MT86-01", "EX-01", 102)])["results"][0]
        self.assertEqual(result["result"], "accepted")
        phone = next(t for t in self.trips() if t["source"] == "checker_phone")
        self.assertIn("possible_duplicate", phone["flags"])
        self.assertEqual(phone["status"], "needs_review")

    def test_undo_inside_the_window_voids_with_a_revision(self):
        result = self.send([self.load_op(1, 1, "MT86-01", "EX-01", 30)])["results"][0]
        undo = self.send([self.op(2, 2, "load.undo", 31, {"target_client_uuid": "client-00000001"})])["results"][0]
        self.assertEqual(undo["result"], "accepted")
        self.assertEqual(self.trips(), [])
        self.assertEqual(self._history(result["record"]["id"])[0]["channel"], "phone_undo")

    def test_undo_after_the_window_is_rejected(self):
        self.send([self.load_op(1, 1, "MT86-01", "EX-01", 30)])
        undo = self.send([self.op(2, 2, "load.undo", 40, {"target_client_uuid": "client-00000001"})])["results"][0]
        self.assertEqual((undo["result"], undo["code"]), ("rejected", "undo_window_passed"))
        self.assertEqual(len(self.trips()), 1)

    def test_undo_of_a_trip_the_dispatcher_changed(self):
        trip_id = self.send([self.load_op(1, 1, "MT86-01", "EX-01", 30)])["results"][0]["record"]["id"]
        self.as_user("Dispatcher", 3)
        self.ok(self.client.post(f"/api/dispatch/trips/{trip_id}/correct", json={"reason": "Fix note", "note": "x"}))
        self.as_user("Load Checker", 5)
        undo = self.send([self.op(2, 2, "load.undo", 31, {"target_client_uuid": "client-00000001"})])["results"][0]
        self.assertEqual((undo["result"], undo["code"]), ("conflict", "target_changed"))
        self.assertEqual(self.trips()[0]["status"], "corrected")

    def test_load_after_approval_is_kept_and_flagged(self):
        with self.Session() as db:
            db.get(DispatchShift, self.shift).status = "approved"
            db.commit()
        self.send([self.load_op(1, 1, "MT86-01", "EX-01", 30)])
        trip = self.trips()[0]
        self.assertIn("after_approval", trip["flags"])
        self.assertEqual(trip["status"], "needs_review")

    def test_a_rejected_op_does_not_block_the_rest(self):
        ops = [
            self.op(1, 1, "load.create", 30, {"truck_equipment_id": 99999, "loader_equipment_id": self.eq["EX-01"]}),
            self.load_op(2, 2, "MT86-01", "EX-01", 40),
        ]
        results = self.send(ops)["results"]
        self.assertEqual((results[0]["result"], results[0]["code"]), ("rejected", "equipment_not_found"))
        self.assertEqual(results[1]["result"], "accepted")
        self.assertEqual(len(self.trips()), 1)
        # A resend gets the same answer, without applying anything.
        again = self.send(ops)["results"]
        self.assertEqual(again[0]["original_result"], "rejected")

    def test_time_in_the_future_is_rejected(self):
        result = self.send([self.load_op(1, 1, "MT86-01", "EX-01", 400)])["results"][0]
        self.assertEqual((result["result"], result["code"]), ("rejected", "time_in_future"))

    def test_delay_ops(self):
        started = self.send([self.op(1, 1, "delay.start", 30, {
            "equipment_id": self.eq["MT86-01"], "reason_id": self.reasons["meal_break"],
        })])["results"][0]
        self.assertEqual(started["result"], "accepted")
        ended = self.send([self.op(2, 2, "delay.end", 60, {"target_client_uuid": "client-00000001"})])["results"][0]
        self.assertEqual(ended["result"], "accepted")
        again = self.send([self.op(3, 3, "delay.end", 61, {"target_client_uuid": "client-00000001"})])["results"][0]
        self.assertEqual((again["result"], again["code"]), ("conflict", "target_changed"))

    def test_device_heartbeat_and_owner(self):
        self.send([])
        with self.Session() as db:
            from app.models.dispatch_records import DispatchDevice
            device = db.query(DispatchDevice).filter_by(device_id=self.DEVICE).one()
            self.assertEqual(device.user_id, 5)
            self.assertIsNotNone(device.last_seen_at)

        self.as_user("Load Checker", 6)
        response = self.client.post("/api/dispatch/sync", json={
            "device_id": self.DEVICE, "device_now": self.clock["now"].isoformat(), "ops": [],
        })
        self.assertEqual(self.code(response, 403), "device_other_user")
        self.as_user("Superintendent", 7)
        self.send([])

    def test_devices_are_per_site(self):
        self.send([self.load_op(1, 1, "MT86-01", "EX-01", 30)])
        self.as_user("Administrator", 21, company_id=2)
        with self.Session() as db:
            count = db.query(DispatchTrip).filter_by(company_id=2).count()
        self.assertEqual(count, 0)
        self.assertEqual(self.ok(self.client.get("/api/dispatch/phone/conflicts")), [])

    def test_roles(self):
        self.as_user("Viewer", 9)
        self.assertEqual(self.client.post("/api/dispatch/sync", json={
            "device_id": self.DEVICE, "device_now": self.clock["now"].isoformat(), "ops": [],
        }).status_code, 403)

    def test_phone_context_shows_this_checkers_loader(self):
        body = self.ok(self.client.get("/api/dispatch/phone/context"))
        self.assertEqual(len(body["loaders"]), 1)
        loader = body["loaders"][0]
        self.assertEqual(loader["code"], "EX-01")
        self.assertEqual([t["code"] for t in loader["trucks"]], ["MT86-01"])
        self.assertTrue(any(f["tonnes"] == 42 for f in loader["factors"]))
        self.assertIn("meal_break", [r["code"] for r in body["reasons"]])
        self.assertNotIn("weather", [r["code"] for r in body["reasons"]])
        self.assertNotIn("queue", [r["code"] for r in body["reasons"]])

        self.as_user("Load Checker", 77)
        other = self.ok(self.client.get("/api/dispatch/phone/context"))
        self.assertEqual((other["loaders"], other["missing"]), ([], "not_assigned"))


if __name__ == "__main__":
    unittest.main()
