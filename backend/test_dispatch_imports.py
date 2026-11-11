"""
Mine Dispatch Phase D3: Excel import (plan, trips, delays), exports,
search, shift picker, per-line plan figures and delay minutes.

In-memory SQLite through the real routes, on the D2 sample site
(day shift 2026-11-10, 08:00–20:00 Ulaanbaatar; the clock is 14:20).

Run from backend/:
    python -m unittest test_dispatch_imports -v
"""

from __future__ import annotations

import importlib.util
import io
import unittest
from datetime import datetime, timezone
from unittest.mock import patch

from alembic.migration import MigrationContext
from alembic.operations import Operations
from openpyxl import load_workbook
from sqlalchemy import inspect

from app.database import Base
from app.models.dispatch_records import DispatchDelay, DispatchDelayRevision, DispatchTrip, DispatchTripRevision
from app.models.user import User
from app.services.dispatch import import_service
from app.services.dispatch.export_service import DELAY_HEADERS, TRIP_HEADERS
from app.services.dispatch.import_columns import FIELDS, TEMPLATE_HEADERS
from test_dispatch_records import (
    BACKEND,
    BASE_TABLES,
    BEFORE_SHIFT,
    RECORD_TABLES,
    SETUP_TABLES,
    DispatchApiCase,
    at,
    make_engine,
)

UTC = timezone.utc
IMPORT_TABLES = ("dispatch_import_batches", "dispatch_import_aliases")


def csv_file(rows: list[list[str]]) -> bytes:
    return "\n".join(",".join(f'"{cell}"' if "," in cell else cell for cell in row) for row in rows).encode("utf-8")


class MigrationTests(unittest.TestCase):
    def test_dm3a_matches_the_models_and_downgrades(self):
        spec = importlib.util.spec_from_file_location(
            "dm3a", BACKEND / "alembic" / "versions" / "b3d5f7a9c1e4_dispatch_imports.py"
        )
        migration = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(migration)
        self.assertEqual(migration.down_revision, "a8d0f2b4c6e9")

        engine = make_engine(BASE_TABLES + SETUP_TABLES + RECORD_TABLES)
        with engine.begin() as connection:
            with Operations.context(MigrationContext.configure(connection)):
                migration.upgrade()
        inspector = inspect(engine)
        for name in IMPORT_TABLES:
            model = Base.metadata.tables[name]
            migrated = {c["name"]: c for c in inspector.get_columns(name)}
            self.assertEqual(set(migrated), {c.name for c in model.columns}, name)
            for column in model.columns:
                if not column.primary_key:
                    self.assertEqual(migrated[column.name]["nullable"], column.nullable, f"{name}.{column.name}")
            self.assertEqual({i["name"] for i in inspector.get_indexes(name)}, {i.name for i in model.indexes}, name)

        with engine.begin() as connection:
            with Operations.context(MigrationContext.configure(connection)):
                migration.downgrade()
        tables = set(inspect(engine).get_table_names())
        self.assertFalse(tables & set(IMPORT_TABLES))
        self.assertTrue(set(RECORD_TABLES) <= tables)
        engine.dispose()


class ColumnTests(unittest.TestCase):
    def test_every_template_header_maps_to_its_field(self):
        for dataset, headers in TEMPLATE_HEADERS.items():
            mapping = import_service.suggest_mapping(dataset, headers)
            self.assertEqual({k for k, v in mapping.items() if v is None}, set(), dataset)
            self.assertEqual(len(set(mapping.values())), len(FIELDS[dataset]), dataset)

    def test_english_and_partial_headers(self):
        mapping = import_service.suggest_mapping(
            "trips", ["Date", "Loaded at", "Dumped at", "Truck", "Excavator", "Material", "Dump point"]
        )
        self.assertEqual(mapping["truck"], 3)
        self.assertEqual(mapping["loader"], 4)
        self.assertEqual(mapping["dumped_at"], 2)
        mapping = import_service.suggest_mapping("plan", ["Экскаватор", "Машинист", "Ачилт/цаг", "Машин"])
        self.assertEqual((mapping["operator"], mapping["loads_per_hour"], mapping["truck"]), (1, 2, 3))


class ImportCase(DispatchApiCase):
    def setUp(self):
        super().setUp()
        for name in IMPORT_TABLES:
            Base.metadata.tables[name].create(self.engine)
        clock = patch("app.routers.dispatch.imports.utc_now", side_effect=lambda: self.clock["now"])
        clock.start()
        self.patches.append(clock)
        self.as_user("Superintendent")

    def upload(self, dataset, rows, code=201, **form):
        response = self.client.post(
            "/api/dispatch/imports",
            data={"dataset": dataset, **{k: str(v) for k, v in form.items()}},
            files={"file": (f"{dataset}.csv", csv_file(rows), "text/csv")},
        )
        return self.ok(response, code)

    def commit(self, batch_id, code=200):
        return self.ok(self.client.post(f"/api/dispatch/imports/{batch_id}/commit"), code)


# ------------------------------------------------------------------
# Trips
# ------------------------------------------------------------------

TRIP_HEADER = TEMPLATE_HEADERS["trips"]


class TripImportTests(ImportCase):
    def rows(self):
        return [
            TRIP_HEADER,
            ["10.11.2026", "08:30", "08:50", "MT86-01", "А.Ганзориг", "EX-01", "Жоншны хүдэр", "CR", ""],
            ["10.11.2026", "09:00", "", "mt86 2", "", "EX-02", "waste", "D2", ""],
            ["10.11.2026", "09:10", "", "MT86-01", "", "EX-01", "ore", "CR", ""],
            ["10.11.2026", "09:10", "", "MT86-01", "", "EX-01", "ore", "CR", ""],   # twice in the file
            ["10.11.2026", "13:00", "", "OLD-01", "", "EX-01", "ore", "CR", ""],    # no factor for OLD
            ["10.11.2026", "ab:cd", "", "MT86-03", "", "EX-01", "ore", "CR", ""],   # bad time
            ["10.11.2026", "16:00", "", "MT86-03", "", "EX-01", "ore", "CR", ""],   # in the future
            ["10.11.2026", "10:00", "", "LG-01", "", "EX-01", "ore", "CR", ""],     # not a truck
            ["10.11.2026", "11:00", "", "MT86-03", "", "EX-02", "waste", "D2", ""], # already recorded
        ]

    def test_check_match_import_and_undo(self):
        self.as_user("Dispatcher")
        self.load("MT86-03", "EX-02", 180, material_id=self.waste)  # 11:00 by radio
        self.as_user("Superintendent")

        batch = self.upload("trips", self.rows())
        summary = batch["summary"]
        self.assertEqual((summary["rows"], summary["ready"], summary["error"], summary["duplicate"]), (9, 3, 4, 2))
        unknown = summary["unknown"]["equipment"][0]
        self.assertEqual((unknown["value"], unknown["suggestion"]["code"]), ("mt86 2", "MT86-02"))
        reasons = {e["row"]: e["reasons"] for e in summary["errors"]}
        self.assertEqual(reasons[3], ["truck_unknown"])
        self.assertEqual(reasons[7], ["bad_time"])
        self.assertEqual(reasons[8], ["in_future"])
        self.assertEqual(reasons[9], ["truck_role"])

        # Remember the name, then the row is ready.
        batch = self.ok(self.client.post(f"/api/dispatch/imports/{batch['id']}/aliases", json={
            "matches": [{"kind": "equipment", "value": "mt86 2", "target_id": self.eq["MT86-02"]}],
        }))
        self.assertEqual((batch["summary"]["ready"], batch["summary"]["error"]), (4, 3))
        self.assertEqual(batch["summary"]["no_load_factor"], 1)

        result = self.commit(batch["id"])
        self.assertEqual((result["status"], result["summary"]["imported"]), ("imported", 4))
        with self.Session() as db:
            trips = db.query(DispatchTrip).filter_by(import_batch_id=batch["id"]).order_by(DispatchTrip.loaded_at).all()
            self.assertEqual(len(trips), 4)
            self.assertEqual({t.source for t in trips}, {"excel"})
            first = trips[0]
            self.assertEqual(first.loaded_at.replace(tzinfo=UTC), at(30))
            self.assertEqual((first.lifecycle, first.closed_by, float(first.nominal_t)), ("closed", "dump", 42.0))
            old = next(t for t in trips if t.truck_equipment_id == self.eq["OLD-01"])
            self.assertIsNone(old.nominal_t)
            self.assertIn("no_load_factor", old.flags)

        # The same file again: every row is now a duplicate.
        again = self.upload("trips", self.rows())
        self.assertEqual(again["summary"]["duplicate"], 6)
        self.assertEqual(again["summary"]["ready"], 0)

        undone = self.ok(self.client.post(f"/api/dispatch/imports/{batch['id']}/undo"))
        self.assertEqual((undone["status"], undone["undone"]), ("undone", 4))
        with self.Session() as db:
            statuses = {t.status for t in db.query(DispatchTrip).filter_by(import_batch_id=batch["id"])}
            self.assertEqual(statuses, {"void"})
            channels = {r.channel for r in db.query(DispatchTripRevision).all()}
            self.assertEqual(channels, {"import_undo"})
        self.assertEqual(self.code(self.client.post(f"/api/dispatch/imports/{batch['id']}/undo"), 409),
                         "import_not_imported")
        history = self.ok(self.client.get("/api/dispatch/imports"))
        self.assertEqual([h["status"] for h in history], ["undone"])

    def test_shift_date_basis_puts_night_times_on_the_next_day(self):
        rows = [TRIP_HEADER, ["09.11.2026", "02:00", "", "MT86-01", "", "EX-01", "ore", "CR", ""]]
        calendar = self.upload("trips", rows)
        self.assertEqual(calendar["summary"]["date_from"], "2026-11-09")
        night = self.upload("trips", rows, date_basis="shift")
        self.assertEqual(night["summary"]["date_from"], "2026-11-10")
        self.commit(night["id"])
        with self.Session() as db:
            trip = db.query(DispatchTrip).filter_by(import_batch_id=night["id"]).one()
            # 2026-11-10 02:00 Ulaanbaatar = 2026-11-09 18:00 UTC, inside the 09.11 night shift.
            self.assertEqual(trip.loaded_at.replace(tzinfo=UTC), datetime(2026, 11, 9, 18, 0, tzinfo=UTC))

    def test_full_datetime_cells_and_missing_columns(self):
        rows = [["Ачилт", "Машин", "Экскаватор", "Материал"], ["2026-11-10 08:45:00", "MT86-01", "EX-01", "ore"]]
        batch = self.upload("trips", rows)
        self.assertEqual(batch["summary"]["ready"], 1)
        missing = self.upload("trips", [["Огноо", "Машин"], ["10.11.2026", "MT86-01"]])
        self.assertEqual(set(missing["summary"]["missing_columns"]), {"loaded_at", "loader"})
        self.assertEqual(self.code(self.client.post(f"/api/dispatch/imports/{missing['id']}/commit"), 422),
                         "column_missing")

    def test_material_comes_from_the_plan_when_the_file_has_none(self):
        rows = [["Огноо", "Ачилт", "Машин", "Экскаватор"], ["10.11.2026", "09:00", "MT86-01", "EX-01"]]
        batch = self.upload("trips", rows)
        self.assertEqual(batch["summary"]["errors"][0]["reasons"], ["material_missing"])
        self.published_shift()
        self.as_user("Superintendent")
        self.clock["now"] = at(380)
        batch = self.upload("trips", rows)
        self.assertEqual(batch["summary"]["ready"], 1)

    def test_mapping_can_be_changed(self):
        rows = [["When", "Unit", "Digger", "Stuff"], ["10.11.2026 08:45", "MT86-01", "EX-01", "ore"]]
        batch = self.upload("trips", rows)
        self.assertTrue(batch["summary"]["missing_columns"])
        batch = self.ok(self.client.put(f"/api/dispatch/imports/{batch['id']}/mapping", json={
            "mapping": {"loaded_at": 0, "truck": 1, "loader": 2, "material": 3},
            "options": {"date_format": "DD.MM.YYYY"},
        }))
        self.assertEqual((batch["summary"]["missing_columns"], batch["summary"]["ready"]), ([], 1))
        self.assertEqual(self.code(self.client.put(f"/api/dispatch/imports/{batch['id']}/mapping", json={
            "mapping": {"truck": 9}, "options": {}}), 422), "mapping_invalid")

    def test_roles_and_tenants(self):
        batch = self.upload("trips", self.rows())
        self.as_user("Dispatcher")
        self.assertEqual(self.client.get("/api/dispatch/imports").status_code, 403)
        self.assertEqual(self.client.post("/api/dispatch/imports", data={"dataset": "trips"},
                                          files={"file": ("t.csv", b"a\n1", "text/csv")}).status_code, 403)
        self.as_user("Superintendent", user_id=9, company_id=2)
        self.assertEqual(self.client.get(f"/api/dispatch/imports/{batch['id']}").status_code, 404)
        self.assertEqual(self.ok(self.client.get("/api/dispatch/imports")), [])

    def test_templates(self):
        for dataset in ("plan", "trips", "delays"):
            response = self.client.get(f"/api/dispatch/imports/template/{dataset}")
            self.assertEqual(response.status_code, 200)
            sheet = load_workbook(io.BytesIO(response.content)).active
            self.assertEqual([c.value for c in sheet[1]], TEMPLATE_HEADERS[dataset])
        self.assertEqual(self.code(self.client.get("/api/dispatch/imports/template/fills"), 422), "dataset_unknown")


# ------------------------------------------------------------------
# Delays
# ------------------------------------------------------------------

class DelayImportTests(ImportCase):
    def test_check_import_and_undo(self):
        self.ok(self.client.post("/api/dispatch/delays", json={
            "equipment_ids": [self.eq["MT86-02"]], "reason_id": self.reasons["meal_break"],
            "started_at": at(30).isoformat(), "ended_at": at(50).isoformat(),
        }), 201)
        rows = [
            TEMPLATE_HEADERS["delays"],
            ["10.11.2026", "09:00", "09:45", "MT86-01", "Эвдрэл", "Гидравлик хоолой"],
            ["10.11.2026", "10:00", "", "MT86-02", "refuelling", ""],
            ["10.11.2026", "11:00", "11:20", "EX-01", "Дараалалд", ""],   # computed: never recorded
            ["10.11.2026", "11:00", "11:20", "MT86-03", "other", ""],     # needs a note
            ["10.11.2026", "12:00", "11:00", "MT86-03", "weather", ""],   # ends before it starts
            ["10.11.2026", "08:30", "08:50", "MT86-02", "meal_break", ""],  # already recorded
        ]
        batch = self.upload("delays", rows)
        summary = batch["summary"]
        self.assertEqual((summary["ready"], summary["error"], summary["duplicate"]), (2, 3, 1))
        reasons = {e["row"]: e["reasons"] for e in summary["errors"]}
        self.assertEqual(reasons, {4: ["reason_unknown"], 5: ["note_required"], 6: ["delay_end_before_start"]})

        result = self.commit(batch["id"])
        self.assertEqual(result["summary"]["imported"], 2)
        with self.Session() as db:
            ids = result["records"]["delay_ids"]
            delays = db.query(DispatchDelay).filter(DispatchDelay.id.in_(ids)).order_by(DispatchDelay.started_at).all()
            self.assertEqual([d.source for d in delays], ["excel", "excel"])
            self.assertEqual(delays[0].category, "technical")
            self.assertIsNone(delays[1].ended_at)

        self.ok(self.client.post(f"/api/dispatch/imports/{batch['id']}/undo"))
        with self.Session() as db:
            self.assertEqual({d.status for d in db.query(DispatchDelay).filter(DispatchDelay.id.in_(ids))}, {"void"})
            self.assertEqual({r.channel for r in db.query(DispatchDelayRevision).all()}, {"import_undo"})


# ------------------------------------------------------------------
# Plan
# ------------------------------------------------------------------

PLAN_ROWS = [
    TEMPLATE_HEADERS["plan"],
    ["EX-01", "Т.Бат-Очир", "О.Сувд", "B12", "Жоншны хүдэр", "CR", "40", "13.3", "MT86-01", "А.Ганзориг", "", ""],
    ["", "", "", "", "", "", "", "", "MT86-02", "М.Цогтбаяр", "", ""],
    ["EX-02", "П.Мягмарсүрэн", "", "B07", "Хөрс", "D2", "115", "13,3", "MT86-03, OLD-01",
     "Н.Эрдэнэбаатар, Д.Пүрэвдорж", "тийм", "Засварын дараа"],
    ["LG-01", "", "", "B07", "Хөрс", "D2", "10", "", "MT86-02", "", "", ""],
]


class PlanImportTests(ImportCase):
    def test_import_into_a_new_draft_and_undo(self):
        shift = self.shift_id()
        self.clock["now"] = BEFORE_SHIFT
        batch = self.upload("plan", PLAN_ROWS, shift_id=shift)
        summary = batch["summary"]
        self.assertEqual((summary["ready"], summary["error"], summary["loaders"], summary["trucks"]), (3, 1, 2, 4))
        self.assertEqual(summary["errors"][0]["reasons"], ["loader_role", "truck_twice"])

        self.commit(batch["id"])
        plan = self.ok(self.client.get(f"/api/dispatch/shifts/{shift}/plan"))
        self.assertEqual((plan["version"], plan["status"]), (1, "draft"))
        ex1, ex2 = plan["loaders"]
        self.assertEqual((ex1["operator_name"], ex1["checker_name"], ex1["planned_trips"]), ("Т.Бат-Очир", "О.Сувд", 40))
        self.assertEqual(ex1["route_id"], self.ore_route)
        self.assertEqual([(t["truck_equipment_id"], t["driver_name"]) for t in ex1["trucks"]],
                         [(self.eq["MT86-01"], "А.Ганзориг"), (self.eq["MT86-02"], "М.Цогтбаяр")])
        self.assertEqual(ex2["planned_loads_per_hour"], 13.3)
        self.assertEqual([(t["driver_name"], t["uncertain"], t["uncertain_note"]) for t in ex2["trucks"]],
                         [("Н.Эрдэнэбаатар", True, "Засварын дараа"), ("Д.Пүрэвдорж", True, "Засварын дараа")])
        self.assertIsNone(ex2["note"])

        self.ok(self.client.post(f"/api/dispatch/imports/{batch['id']}/undo"))
        plan = self.ok(self.client.get(f"/api/dispatch/shifts/{shift}/plan"))
        self.assertEqual((plan["status"], plan["loaders"]), ("draft", []))

    def test_import_needs_a_shift_and_keeps_planned_items(self):
        batch = self.upload("plan", PLAN_ROWS)
        self.assertEqual(batch["summary"]["missing_options"], ["shift_id"])
        self.assertEqual(self.code(self.client.post(f"/api/dispatch/imports/{batch['id']}/commit"), 422), "shift_required")

        shift = self.shift_id()
        self.clock["now"] = BEFORE_SHIFT
        draft = self.ok(self.client.post(f"/api/dispatch/shifts/{shift}/plan", json={}), 201)
        self.ok(self.client.put(f"/api/dispatch/plans/{draft['id']}", json={"loaders": [], "items": [{
            "kind": "planned_delay", "reason_id": self.reasons["shift_handover"],
            "starts_at": at(0).isoformat(), "ends_at": at(20).isoformat(), "scope": "all",
        }]}))
        self.ok(self.client.put(f"/api/dispatch/imports/{batch['id']}/mapping", json={
            "mapping": batch["mapping"], "options": {"shift_id": shift}}))
        self.commit(batch["id"])
        plan = self.ok(self.client.get(f"/api/dispatch/shifts/{shift}/plan"))
        self.assertEqual((plan["id"], len(plan["loaders"]), len(plan["items"])), (draft["id"], 2, 1))

    def test_import_over_a_published_plan_starts_a_new_version(self):
        shift = self.published_shift()
        self.as_user("Superintendent")
        batch = self.upload("plan", PLAN_ROWS[:3], shift_id=shift)
        self.assertEqual(batch["summary"]["plan_status"], "published")
        self.commit(batch["id"])
        plan = self.ok(self.client.get(f"/api/dispatch/shifts/{shift}/plan"))
        self.assertEqual((plan["version"], plan["status"], len(plan["loaders"])), (2, "draft", 1))

        self.ok(self.client.post(f"/api/dispatch/plans/{plan['id']}/publish"))
        self.assertEqual(self.code(self.client.post(f"/api/dispatch/imports/{batch['id']}/undo"), 409), "plan_not_draft")


# ------------------------------------------------------------------
# Pages: exports, search, shift picker, plan figures, delay minutes
# ------------------------------------------------------------------

class PageDataTests(ImportCase):
    def test_trip_export_and_reimport(self):
        self.as_user("Dispatcher")
        self.load("MT86-01", "EX-01", 30, material_id=self.ore)
        self.load("OLD-01", "EX-01", 60, material_id=self.ore)
        shift = self.shift_id()
        response = self.client.get(f"/api/dispatch/trips/export.xlsx?shift_id={shift}")
        self.assertEqual(response.status_code, 200)
        sheet = load_workbook(io.BytesIO(response.content)).active
        rows = list(sheet.values)
        self.assertEqual(list(rows[0]), TRIP_HEADERS["mn"])
        self.assertEqual(len(rows), 3)
        by_truck = {row[3]: row for row in rows[1:]}
        self.assertEqual((by_truck["MT86-01"][1], by_truck["MT86-01"][10]), ("08:30", 42))
        self.assertIsNone(by_truck["OLD-01"][10])  # no factor: blank, never 0
        english = load_workbook(io.BytesIO(self.client.get(f"/api/dispatch/trips/export.xlsx?shift_id={shift}&lang=en").content))
        self.assertEqual(next(english.active.values)[0], "Date")

        # The export imports again as duplicates only.
        self.as_user("Superintendent")
        uploaded = self.ok(self.client.post("/api/dispatch/imports", data={"dataset": "trips"},
                                            files={"file": ("trips.xlsx", response.content, "application/octet-stream")}), 201)
        self.assertEqual((uploaded["summary"]["duplicate"], uploaded["summary"]["ready"]), (2, 0))

    def test_trip_search_and_totals(self):
        self.as_user("Dispatcher")
        self.load("MT86-01", "EX-01", 30, material_id=self.ore)
        self.load("MT86-02", "EX-01", 40, driver_name="М.Цогтбаяр", material_id=self.ore)
        shift = self.shift_id()
        found = self.ok(self.client.get(f"/api/dispatch/trips?shift_id={shift}&q=MT86-02"))
        self.assertEqual([t["truck"] for t in found["items"]], ["MT86-02"])
        self.assertEqual(self.ok(self.client.get(f"/api/dispatch/trips?shift_id={shift}&q=%231"))["items"][0]["seq"], 1)
        self.assertEqual(self.ok(self.client.get(f"/api/dispatch/trips?shift_id={shift}&q=Цогт"))["total"], 1)
        listing = self.ok(self.client.get(f"/api/dispatch/trips?shift_id={shift}"))
        self.assertEqual((listing["nominal_t"], listing["trips_without_factor"]), (84.0, 0))
        self.load("OLD-01", "EX-01", 60, material_id=self.ore)
        listing = self.ok(self.client.get(f"/api/dispatch/trips?shift_id={shift}"))
        self.assertEqual((listing["nominal_t"], listing["trips_without_factor"]), (None, 1))

    def test_nearby_shifts(self):
        shifts = self.ok(self.client.get("/api/dispatch/shifts/nearby"))
        self.assertEqual(len(shifts), 5)
        self.assertEqual([s["is_current"] for s in shifts], [False, False, True, False, False])
        self.assertEqual([s["pattern_code"] for s in shifts], ["day", "night", "day", "night", "day"])
        self.assertEqual(shifts[2]["shift_date"], "2026-11-10")
        self.assertEqual(sorted(s["starts_at"] for s in shifts), [s["starts_at"] for s in shifts])

    def test_people_lists_load_checkers_of_this_company(self):
        with self.Session() as db:
            for user_id, company, role, name in ((5, 1, "Load Checker", "О.Сувд"), (6, 1, "Dispatcher", "Г.Мөнх"),
                                                 (7, 2, "Load Checker", "Other company")):
                db.add(User(id=user_id, company_id=company, full_name=name, email=f"u{user_id}@example.test",
                            hashed_password="x", role=role, is_active=True))
            db.commit()
        self.assertEqual(self.ok(self.client.get("/api/dispatch/people")), [{"id": 5, "name": "О.Сувд"}])
        self.assertEqual([p["id"] for p in self.ok(self.client.get("/api/dispatch/people?role=dispatcher"))], [6])

    def test_plan_check_figures_per_line(self):
        shift = self.published_shift()
        plan = self.ok(self.client.get(f"/api/dispatch/shifts/{shift}/plan"))
        checks = self.ok(self.client.post(f"/api/dispatch/plans/{plan['id']}/check"))
        ex1, ex2 = checks["lines"]
        self.assertEqual((ex1["nominal_t"], ex1["trucks"], ex1["match_factor"]), (1680.0, 1, 0.25))
        self.assertEqual((ex2["nominal_t"], ex2["match_factor"]), (4370.0, 1.0))
        self.assertEqual({m["material_id"]: m["nominal_t"] for m in checks["by_material"]},
                         {self.ore: 1680.0, self.waste: 4370.0})
        self.assertEqual((checks["trucks_planned"], checks["trucks_active"]), (3, 4))
        self.assertEqual((checks["people_named"], checks["people_needed"]), (1, 5))

    def test_delay_minutes_by_reason_and_export(self):
        self.as_user("Dispatcher")
        self.ok(self.client.post("/api/dispatch/delays", json={
            "equipment_ids": [self.eq["MT86-01"]], "reason_id": self.reasons["breakdown"],
            "started_at": at(60).isoformat(), "ended_at": at(105).isoformat(),
        }), 201)
        self.ok(self.client.post("/api/dispatch/delays", json={
            "equipment_ids": [self.eq["MT86-02"], self.eq["MT86-03"]], "reason_id": self.reasons["road_repair"],
            "started_at": at(360).isoformat(),
        }), 201)
        shift = self.shift_id()
        listing = self.ok(self.client.get(f"/api/dispatch/delays?shift_id={shift}"))
        minutes = sorted(item["minutes"] for item in listing["items"])
        self.assertEqual(minutes, [20.0, 20.0, 45.0])  # running ones count to now (14:20)
        self.assertEqual([(r["reason_code"], r["minutes"]) for r in listing["by_reason"]],
                         [("breakdown", 45.0), ("road_repair", 40.0)])

        response = self.client.get(f"/api/dispatch/delays/export.xlsx?shift_id={shift}")
        rows = list(load_workbook(io.BytesIO(response.content)).active.values)
        self.assertEqual(list(rows[0]), DELAY_HEADERS["mn"])
        self.assertEqual(len(rows), 4)
        self.assertEqual(rows[1][3:5], ("MT86-01", "Эвдрэл"))
        self.assertEqual(rows[1][7], 45)


if __name__ == "__main__":
    unittest.main()
