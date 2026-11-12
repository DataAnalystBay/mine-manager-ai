"""
Mine Dispatch Phase D5: 01 Overview, 06 Productivity, the 02 live board
(read-only) and the event feed; trips closed by the truck's next load
(decision D5-1) and extra email addresses on alert rules (D5-2).

The numbers are worked out by hand from the D2 sample shift (day shift
2026-11-10, 08:00–20:00 Ulaanbaatar; plan 40 ore + 115 waste trips,
6,050 t; 42 t ore and 38 t waste per MT86 trip).

Run from backend/:
    python -m unittest test_dispatch_analytics -v
"""

from __future__ import annotations

import importlib.util
import unittest
from datetime import timedelta
from unittest.mock import MagicMock, patch

from alembic.migration import MigrationContext
from alembic.operations import Operations
from sqlalchemy import event, inspect

from app.models.dispatch_records import DispatchShift, DispatchTrip
from app.services.dispatch import notification_service
from test_dispatch_records import BACKEND, BASE_TABLES, SETUP_TABLES, TENANTS, at, make_engine
from test_dispatch_reports import ReportCase


class MigrationTests(unittest.TestCase):
    def test_dm3c_adds_and_removes_the_column(self):
        spec = importlib.util.spec_from_file_location(
            "dm3c", BACKEND / "alembic" / "versions" / "d7f9b1c3e5a8_dispatch_alert_emails.py"
        )
        migration = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(migration)
        self.assertEqual(migration.down_revision, "c5e7a9b1d3f6")
        engine = make_engine(BASE_TABLES + SETUP_TABLES)
        with engine.begin() as connection:
            connection.exec_driver_sql("ALTER TABLE dispatch_alert_rules DROP COLUMN recipient_emails")
        with engine.begin() as connection:
            with Operations.context(MigrationContext.configure(connection)):
                migration.upgrade()
        columns = {c["name"]: c for c in inspect(engine).get_columns("dispatch_alert_rules")}
        self.assertTrue(columns["recipient_emails"]["nullable"])
        with engine.begin() as connection:
            with Operations.context(MigrationContext.configure(connection)):
                migration.downgrade()
        self.assertNotIn("recipient_emails", {c["name"] for c in inspect(engine).get_columns("dispatch_alert_rules")})
        engine.dispose()


class AnalyticsCase(ReportCase):
    def setUp(self):
        super().setUp()
        clock = patch("app.routers.dispatch.analytics.utc_now", side_effect=lambda: self.clock["now"])
        clock.start()
        self.patches.append(clock)

    def sample_shift(self):
        """Published plan; four radio loads; returns the shift id."""

        shift = self.published_shift()
        self.as_user("Dispatcher")
        self.clock["now"] = at(380)
        self.trips = [
            self.load("MT86-01", "EX-01", 30),
            self.load("MT86-02", "EX-02", 40),
            self.load("MT86-03", "EX-02", 50),
            self.load("MT86-01", "EX-01", 60),
        ]
        return shift


# ------------------------------------------------------------------
# D5-1: the next load closes a trip
# ------------------------------------------------------------------

class NextLoadTests(AnalyticsCase):
    def test_next_load_closes_and_a_void_reopens(self):
        self.sample_shift()
        first, last = self.trips[0], self.trips[3]
        with self.Session() as db:
            row = db.get(DispatchTrip, first["id"])
            self.assertEqual((row.lifecycle, row.closed_by), ("closed", "next_load"))
            self.assertEqual(db.get(DispatchTrip, last["id"]).lifecycle, "open")
        listing = self.ok(self.client.get(f"/api/dispatch/trips?shift_id={first['shift_id']}"))
        self.assertEqual(listing["counts"]["open"], 3)  # each truck's last trip

        self.ok(self.client.post(f"/api/dispatch/trips/{last['id']}/correct", json={"reason": "Double tap", "void": True}))
        with self.Session() as db:
            row = db.get(DispatchTrip, first["id"])
            self.assertEqual((row.lifecycle, row.closed_by), ("open", None))

    def test_a_dump_time_can_still_be_added(self):
        self.sample_shift()
        first = self.trips[0]
        closed = self.ok(self.client.post(f"/api/dispatch/trips/{first['id']}/dump", json={"dumped_at": at(45).isoformat()}))
        self.assertEqual((closed["closed_by"], closed["dumped_at"][:16]), ("dump", at(45).isoformat()[:16]))
        # A dump wins over the next load: voiding the later load leaves it closed.
        self.ok(self.client.post(f"/api/dispatch/trips/{self.trips[3]['id']}/correct", json={"reason": "Wrong", "void": True}))
        with self.Session() as db:
            self.assertEqual(db.get(DispatchTrip, first["id"]).closed_by, "dump")


# ------------------------------------------------------------------
# 01 Overview
# ------------------------------------------------------------------

class OverviewTests(AnalyticsCase):
    def test_overview_numbers(self):
        shift = self.sample_shift()
        data = self.ok(self.client.get("/api/dispatch/overview"))
        self.assertEqual(data["shift"]["id"], shift)
        self.assertEqual(data["elapsed_pct"], round(380 / 720 * 100, 1))
        totals = data["totals"]
        self.assertEqual((totals["done_t"], totals["trips"], totals["planned_t"]), (160.0, 4, 6050.0))
        self.assertEqual(totals["so_far_t"], round(6050 * 380 / 720, 1))
        self.assertEqual(totals["so_far_trips"], round(155 * 380 / 720, 1))
        self.assertEqual(totals["pct"], round(160 / round(6050 * 380 / 720, 1) * 100, 1))
        self.assertEqual(totals["state"], "behind")
        self.assertEqual(totals["forecast_t"], round(160 + 160 / 380 * 340, 1))

        ore = next(m for m in data["materials"] if m["kind"] == "ore")
        self.assertEqual((ore["done_t"], ore["so_far_t"], ore["dump_point"]), (84.0, round(1680 * 380 / 720, 1), "CR"))
        ex1 = next(r for r in data["loaders"] if r["loader"] == "EX-01")
        self.assertEqual((ex1["trucks"], ex1["trips"], ex1["match_factor"], ex1["verdict"]), (1, 2, 0.25, "too_few"))
        self.assertEqual((ex1["reference_cycle_min"], ex1["reference_source"]), (18.0, "route_min"))  # one cycle only
        ex2 = next(r for r in data["loaders"] if r["loader"] == "EX-02")
        self.assertEqual((ex2["trucks"], ex2["match_factor"], ex2["verdict"]), (2, 1.0, "balanced"))
        self.assertEqual(data["cycle"]["avg"], 30.0)

        first_hour, second_hour = data["hourly"][0], data["hourly"][1]
        self.assertEqual((first_hour["tonnes"], second_hour["tonnes"], second_hour["cumulative_t"]), (118.0, 42.0, 160.0))
        self.assertIsNone(data["hourly"][7]["tonnes"])  # not reached yet
        self.assertEqual(data["history"][-1]["done_t"], 160.0)
        self.assertTrue(data["history"][-1]["current"])
        self.assertIsNotNone(data["history"][-1]["pattern_name"])  # shown by name, not by code
        self.assertEqual(data["reliability"]["radio"], 4)
        self.assertFalse(data["reliability"]["weighed"])

    def test_missing_factor_makes_tonnes_unknown(self):
        self.sample_shift()
        self.load("OLD-01", "EX-01", 70, material_id=self.ore)
        totals = self.ok(self.client.get("/api/dispatch/overview"))["totals"]
        self.assertIsNone(totals["done_t"])
        self.assertEqual((totals["known_t"], totals["trips_without_factor"]), (160.0, 1))
        self.assertIsNone(totals["forecast_t"])


# ------------------------------------------------------------------
# 06 Productivity
# ------------------------------------------------------------------

class ProductivityTests(AnalyticsCase):
    def test_trucks_loaders_and_fleet_for_one_shift(self):
        shift = self.sample_shift()
        data = self.ok(self.client.get(f"/api/dispatch/productivity?shift_id={shift}"))
        trucks = {r["truck"]: r for r in data["trucks"]}
        mt1 = trucks["MT86-01"]
        self.assertEqual((mt1["trips"], mt1["tonnes"], mt1["worked_h"], mt1["avg_cycle"]), (2, 84.0, 6.3, 30.0))
        self.assertEqual(mt1["tph"], round(84 / (380 / 60), 1))
        self.assertIsNone(mt1["vs_route_pct"])  # the only truck with cycles on its route
        self.assertEqual((trucks["MT86-02"]["tonnes"], trucks["MT86-02"]["avg_cycle"]), (38.0, None))
        loaders = {r["loader"]: r for r in data["loaders"]}
        self.assertEqual((loaders["EX-01"]["loads"], loaders["EX-01"]["tonnes"], loaders["EX-01"]["load_time_min"]), (2, 84.0, 4.5))
        self.assertEqual(loaders["EX-01"]["waiting_min"], round(30 - 60 / 13.3, 1))
        self.assertEqual((loaders["EX-01"]["match_factor"], loaders["EX-01"]["verdict"]), (0.25, "too_few"))
        self.assertEqual((loaders["EX-02"]["match_factor"], loaders["EX-02"]["verdict"]), (1.0, "balanced"))
        fleet = data["fleet"]
        self.assertEqual((fleet["tonnes"], fleet["worked_h"], fleet["avg_cycle"], fleet["trips_with_split"]), (160.0, 19.0, 30.0, 0))
        self.assertEqual(fleet["tph"], round(160 / 19.0, 1))
        self.assertIsNone(data["baseline"])
        self.assertEqual(data["routes"][0]["trips"], 2)

    def test_query_count_does_not_grow_with_the_period(self):
        """A period is read in a fixed set of grouped queries, not ~35 per shift."""

        shift = self.sample_shift()
        with self.Session() as db:
            current = db.get(DispatchShift, shift)
            for back in range(1, 7):
                old = DispatchShift(**TENANTS[1], pattern_id=current.pattern_id, shift_date=current.shift_date - timedelta(days=back),
                                    starts_at=current.starts_at - timedelta(days=back), ends_at=current.ends_at - timedelta(days=back))
                db.add(old)
                db.flush()
                for minutes in (30, 60, 90):
                    db.add(DispatchTrip(**TENANTS[1], shift_id=old.id, truck_equipment_id=self.eq["MT86-01"],
                                        loader_equipment_id=self.eq["EX-01"], material_id=self.ore, route_id=self.ore_route,
                                        loaded_at=old.starts_at + timedelta(minutes=minutes), cycle_min=30, nominal_t=42))
            db.commit()

        def statements(url):
            seen = []
            listener = lambda *args, **kwargs: seen.append(1)  # noqa: E731
            event.listen(self.engine, "before_cursor_execute", listener)
            try:
                data = self.ok(self.client.get(url))
            finally:
                event.remove(self.engine, "before_cursor_execute", listener)
            return len(seen), data

        one, _ = statements("/api/dispatch/productivity?from=2026-11-10&to=2026-11-10")
        week, data = statements("/api/dispatch/productivity?from=2026-11-04&to=2026-11-10")
        self.assertEqual(data["fleet"]["trips"], 4 + 6 * 3)
        self.assertGreaterEqual(data["shifts"], 7)  # the fixture's own nearby shifts add one more
        self.assertLessEqual(week, one + 3)

    def test_date_range_and_limits(self):
        self.sample_shift()
        data = self.ok(self.client.get("/api/dispatch/productivity?from=2026-11-10&to=2026-11-10"))
        self.assertEqual((data["shifts"], data["from"], data["to"]), (1, "2026-11-10", "2026-11-10"))
        self.assertEqual(self.code(self.client.get("/api/dispatch/productivity?from=2026-09-01&to=2026-11-10"), 422), "range_too_long")
        self.assertEqual(self.code(self.client.get("/api/dispatch/productivity?from=2026-11-11&to=2026-11-10"), 422), "range_invalid")
        self.as_user("Viewer")
        self.assertEqual(self.client.get("/api/dispatch/productivity").status_code, 200)


# ------------------------------------------------------------------
# 02 Live board and the event feed
# ------------------------------------------------------------------

class LiveTests(AnalyticsCase):
    def test_lanes_stages_idle_and_support(self):
        shift = self.sample_shift()
        self.as_user("Superintendent")
        self.ok(self.client.post("/api/dispatch/delays", json={
            "equipment_ids": [self.eq["MT86-03"]], "reason_id": self.reasons["breakdown"], "started_at": at(55).isoformat(),
        }), 201)
        self.clock["now"] = at(62)
        data = self.ok(self.client.get(f"/api/dispatch/shifts/{shift}/live"))
        lanes = {lane["loader"]: lane for lane in data["lanes"]}
        mt1 = lanes["EX-01"]["trucks"][0]
        self.assertEqual((mt1["truck"], mt1["stage"], mt1["estimated"], mt1["trips"]), ("MT86-01", "loading", True, 2))
        mt3 = next(t for t in lanes["EX-02"]["trucks"] if t["truck"] == "MT86-03")
        self.assertEqual((mt3["stage"], mt3["estimated"]), ("breakdown", False))
        self.assertEqual({row["truck"]: row["state"] for row in data["idle"]}, {"OLD-01": "not_planned"})
        self.assertEqual([row["code"] for row in data["support"]], ["LG-01"])
        self.assertEqual((data["kpis"]["trips"], data["kpis"]["trucks_working"], data["kpis"]["trucks_total"]), (4, 2, 4))
        self.assertEqual((lanes["EX-02"]["reference_cycle_min"], lanes["EX-02"]["reference_source"]), (9.0, "route_min"))

        self.clock["now"] = at(66)
        data = self.ok(self.client.get(f"/api/dispatch/shifts/{shift}/live"))
        mt1 = {lane["loader"]: lane for lane in data["lanes"]}["EX-01"]["trucks"][0]
        self.assertEqual(mt1["stage"], "hauling")

        self.clock["now"] = at(260)  # no load for over two cycles: no guess at where it is
        data = self.ok(self.client.get(f"/api/dispatch/shifts/{shift}/live"))
        mt1 = {lane["loader"]: lane for lane in data["lanes"]}["EX-01"]["trucks"][0]
        self.assertEqual((mt1["stage"], mt1["estimated"]), ("overdue", False))

    def test_event_feed_with_cursor(self):
        shift = self.sample_shift()
        feed = self.ok(self.client.get(f"/api/dispatch/shifts/{shift}/events"))
        kinds = [item["kind"] for item in feed["items"]]
        self.assertEqual(kinds.count("load"), 4)
        self.assertIn("alert", kinds)  # raised by the re-check after the writes
        loads = [item for item in feed["items"] if item["kind"] == "load"]
        self.assertEqual(loads[0]["at"][:16], at(60).isoformat()[:16])  # newest first
        seen = {item["id"] for item in feed["items"]}
        self.assertEqual(len(seen), len(feed["items"]))  # ids are unique
        # The cursor is inclusive: a repeat may come back, the page drops it by id.
        again = self.ok(self.client.get(f"/api/dispatch/shifts/{shift}/events", params={"after": feed["cursor"]}))
        self.assertTrue({item["id"] for item in again["items"]} <= seen)
        # A radio load entered late, for a time before the newest event, still arrives.
        newest = max(item["at"] for item in feed["items"])
        self.load("MT86-02", "EX-02", 70)
        newer = self.ok(self.client.get(f"/api/dispatch/shifts/{shift}/events", params={"after": feed["cursor"]}))
        fresh = [item for item in newer["items"] if item["id"] not in seen]
        self.assertIn(("load", "MT86-02"), [(i["kind"], i["truck"]) for i in fresh])
        late = next(i for i in fresh if i["kind"] == "load")
        self.assertLess(late["at"], newest)
        self.assertIsNotNone(late["recorded_at"])


# ------------------------------------------------------------------
# D5-2: extra email addresses on alert rules
# ------------------------------------------------------------------

class AlertEmailTests(AnalyticsCase):
    def test_extra_addresses_get_the_alert(self):
        self.as_user("Administrator")
        rule = self.ok(self.client.patch("/api/dispatch/alert-rules/long_breakdown",
                                         json={"recipient_emails": ["Lead@Mine.test", "lead@mine.test", " "]}))
        self.assertEqual(rule["recipient_emails"], ["lead@mine.test"])
        self.assertEqual(self.client.patch("/api/dispatch/alert-rules/long_breakdown",
                                           json={"recipient_emails": ["not-an-address"]}).status_code, 422)

        self.as_user("Superintendent")
        self.clock["now"] = at(10)
        self.ok(self.client.post("/api/dispatch/delays", json={
            "equipment_ids": [self.eq["MT86-01"]], "reason_id": self.reasons["breakdown"], "started_at": at(0).isoformat(),
        }), 201)
        stub = MagicMock()
        with self.Session() as db:
            notification_service.run_tenant(db, TENANTS[1], at(130), sender=stub)
        mails = [call.args for call in stub.call_args_list if "Удаан эвдрэл" in call.args[1]]
        self.assertEqual(len(mails), 1)
        self.assertEqual(mails[0][0], ["lead@mine.test"])


if __name__ == "__main__":
    unittest.main()
