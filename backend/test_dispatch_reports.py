"""
Mine Dispatch Phase D4: shift report (approve, return, snapshot,
changes after approval, PDF, Excel, email), handover notes, the
checker's shift close, the alert rules engine and the morning email.

In-memory SQLite through the real routes, on the D2 sample site (day
shift 2026-11-10, 08:00–20:00 Ulaanbaatar = 00:00–12:00 UTC). No email
is ever sent: the Graph sender is replaced by a stub, or mail is not
configured and the attempt is logged as skipped.

Run from backend/:
    python -m unittest test_dispatch_reports -v
"""

from __future__ import annotations

import contextlib
import importlib.util
import io
import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import MagicMock, patch

from alembic.migration import MigrationContext
from alembic.operations import Operations
from openpyxl import load_workbook
from sqlalchemy import inspect

from app.database import Base
from app.models.dispatch_reports import DispatchAlert, DispatchEmailLog
from app.models.user import User
from app.scripts import dispatch_notifications
from app.services.dispatch import notification_service
from test_dispatch_records import (
    BACKEND,
    BASE_TABLES,
    RECORD_TABLES,
    REPORT_TABLES,
    SETUP_TABLES,
    SHIFT_END,
    TENANTS,
    DispatchApiCase,
    at,
    make_engine,
)

UTC = timezone.utc
TENANT = TENANTS[1]
AFTER_SHIFT = SHIFT_END + timedelta(minutes=10)  # 20:10 local


class MigrationTests(unittest.TestCase):
    def test_dm3b_matches_the_models_and_downgrades(self):
        spec = importlib.util.spec_from_file_location(
            "dm3b", BACKEND / "alembic" / "versions" / "c5e7a9b1d3f6_dispatch_reports_alerts.py"
        )
        migration = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(migration)
        self.assertEqual(migration.down_revision, "b3d5f7a9c1e4")

        engine = make_engine(BASE_TABLES + SETUP_TABLES + RECORD_TABLES)
        # DM1 created dispatch_settings without the D4 column.
        with engine.begin() as connection:
            connection.exec_driver_sql("ALTER TABLE dispatch_settings DROP COLUMN report_approver_roles")
        with engine.begin() as connection:
            with Operations.context(MigrationContext.configure(connection)):
                migration.upgrade()
        inspector = inspect(engine)
        self.assertIn("report_approver_roles", {c["name"] for c in inspector.get_columns("dispatch_settings")})
        for name in REPORT_TABLES:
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
        inspector = inspect(engine)
        self.assertFalse(set(inspector.get_table_names()) & set(REPORT_TABLES))
        self.assertNotIn("report_approver_roles", {c["name"] for c in inspector.get_columns("dispatch_settings")})
        engine.dispose()


class ReportCase(DispatchApiCase):
    def setUp(self):
        super().setUp()
        clock = patch("app.routers.dispatch.reports.utc_now", side_effect=lambda: self.clock["now"])
        clock.start()
        self.patches.append(clock)

    def add_people(self):
        with self.Session() as db:
            for user_id, role, email in ((21, "Mine Manager", "mm@example.test"), (22, "General Manager", "gm@example.test"),
                                         (23, "Superintendent", "sup@example.test"), (24, "Viewer", "viewer@example.test")):
                db.add(User(id=user_id, company_id=1, full_name=role, email=email, hashed_password="x", role=role,
                            is_active=True))
            db.commit()

    def day_shift_with_trips(self):
        """A published day shift with a few radio trips and a delay; returns the shift id."""

        shift = self.published_shift()
        self.as_user("Dispatcher")
        self.clock["now"] = at(380)
        self.load("MT86-01", "EX-01", 30)
        self.load("MT86-01", "EX-01", 60)
        self.load("MT86-02", "EX-02", 40)
        self.load("MT86-03", "EX-02", 50)
        self.as_user("Superintendent")  # refuelling is a checker or driver reason; supervisors record any
        self.ok(self.client.post("/api/dispatch/delays", json={
            "equipment_ids": [self.eq["MT86-02"]], "reason_id": self.reasons["refuelling"],
            "started_at": at(70).isoformat(), "ended_at": at(85).isoformat(),
        }), 201)
        self.as_user("Dispatcher")
        return shift

    def report(self, shift):
        return self.ok(self.client.get(f"/api/dispatch/shifts/{shift}/report"))

    def alerts(self, status="open"):
        return self.ok(self.client.get(f"/api/dispatch/alerts?status={status}"))

    def open_rules(self):
        return sorted(a["rule_key"] for a in self.alerts())


# ------------------------------------------------------------------
# 07 Shift report
# ------------------------------------------------------------------

class ShiftReportTests(ReportCase):
    def test_live_figures(self):
        shift = self.day_shift_with_trips()
        data = self.report(shift)
        self.assertEqual(data["status"], "in_progress")
        live = data["live"]
        self.assertEqual(live["totals"]["trips"], 4)
        self.assertEqual(live["totals"]["nominal_t"], 2 * 42 + 2 * 38)
        self.assertEqual(live["totals"]["planned_trips"], 155)
        ex1 = next(r for r in live["loaders"] if r["loader"] == "EX-01")
        self.assertEqual((ex1["trips"], ex1["planned_trips"], ex1["nominal_t"], ex1["done_pct"]), (2, 40, 84.0, 5.0))
        self.assertEqual(ex1["avg_cycle_min"], 30.0)
        refuel = next(r for r in live["delays"]["by_reason"] if r["reason_code"] == "refuelling")
        self.assertEqual((refuel["minutes"], refuel["equipment"]), (15.0, "MT86-02"))
        self.assertEqual(live["quality"]["radio"], 4)
        self.assertEqual(live["quality"]["closes_expected"], 2)

    def test_approve_freezes_the_snapshot_and_later_changes_are_listed(self):
        shift = self.day_shift_with_trips()
        self.as_user("Superintendent")
        self.assertEqual(self.code(self.client.post(f"/api/dispatch/shifts/{shift}/report/approve",
                                                    json={"confirmed": True}), 409), "shift_not_ended")
        self.clock["now"] = AFTER_SHIFT
        self.assertEqual(self.code(self.client.post(f"/api/dispatch/shifts/{shift}/report/approve",
                                                    json={"confirmed": False}), 422), "confirm_required")
        self.as_user("Viewer")
        self.assertEqual(self.code(self.client.post(f"/api/dispatch/shifts/{shift}/report/approve",
                                                    json={"confirmed": True}), 403), "not_report_approver")

        self.as_user("Superintendent")
        data = self.ok(self.client.post(f"/api/dispatch/shifts/{shift}/report/approve", json={"confirmed": True}))
        self.assertEqual((data["status"], data["snapshot"]["totals"]["nominal_t"]), ("approved", 160.0))
        self.assertEqual(self.ok(self.client.get(f"/api/dispatch/shifts/{shift}"))["status"], "approved")
        self.assertEqual(self.code(self.client.post(f"/api/dispatch/shifts/{shift}/report/approve",
                                                    json={"confirmed": True}), 409), "report_approved")

        # A correction after approval keeps its reason and is listed; the snapshot stays.
        self.as_user("Dispatcher")
        trips = self.ok(self.client.get(f"/api/dispatch/trips?shift_id={shift}"))["items"]
        target = next(t for t in trips if t["truck"] == "MT86-03")
        self.ok(self.client.post(f"/api/dispatch/trips/{target['id']}/correct",
                                 json={"reason": "Material was ore", "material_id": self.ore}))
        late = self.load("MT86-01", "EX-01", 700, material_id=self.ore)
        self.assertIn("after_approval", late["flags"])

        data = self.report(shift)
        self.assertTrue(data["changed_after_approval"])
        self.assertEqual([c["type"] for c in data["changes"]], ["trip", "trip"])
        self.assertIsNotNone(data["changes"][0]["revision_id"])
        self.assertEqual(data["snapshot"]["totals"]["nominal_t"], 160.0)
        self.assertEqual(data["live"]["totals"]["nominal_t"], 160.0 + 4 + 42)

    def test_review_blocks_approval_and_return_needs_a_reason(self):
        shift = self.day_shift_with_trips()
        self.as_user("Dispatcher")
        doubtful = self.load("MT86-01", "EX-01", 61)  # 1 minute after the last: possible duplicate
        self.assertEqual(doubtful["status"], "needs_review")
        self.clock["now"] = AFTER_SHIFT
        self.as_user("Superintendent")
        self.assertEqual(self.code(self.client.post(f"/api/dispatch/shifts/{shift}/report/approve",
                                                    json={"confirmed": True}), 409), "review_pending")
        self.assertEqual(self.client.post(f"/api/dispatch/shifts/{shift}/report/return", json={"reason": "x"}).status_code, 422)
        data = self.ok(self.client.post(f"/api/dispatch/shifts/{shift}/report/return",
                                        json={"reason": "Check trip #5 with the checker"}))
        self.assertEqual((data["status"], data["returned_reason"]), ("returned", "Check trip #5 with the checker"))

        self.as_user("Dispatcher")
        self.ok(self.client.post(f"/api/dispatch/trips/{doubtful['id']}/correct", json={"reason": "Double tap", "void": True}))
        self.as_user("Superintendent")
        data = self.ok(self.client.post(f"/api/dispatch/shifts/{shift}/report/approve", json={"confirmed": True}))
        self.assertEqual((data["status"], data["changed_after_approval"], data["changes"]), ("approved", False, []))

    def test_approver_roles_come_from_setup(self):
        shift = self.day_shift_with_trips()
        self.clock["now"] = AFTER_SHIFT
        self.as_user("Administrator")
        self.assertEqual(self.client.put("/api/dispatch/settings", json={"report_approver_roles": []}).status_code, 422)
        self.assertEqual(self.client.put("/api/dispatch/settings", json={"report_approver_roles": ["boss"]}).status_code, 422)
        self.ok(self.client.put("/api/dispatch/settings", json={"report_approver_roles": ["mine manager"]}))
        self.as_user("Superintendent")
        self.assertFalse(self.report(shift)["can_approve"])
        self.assertEqual(self.code(self.client.post(f"/api/dispatch/shifts/{shift}/report/approve",
                                                    json={"confirmed": True}), 403), "not_report_approver")
        self.as_user("Mine Manager")
        self.assertTrue(self.report(shift)["can_approve"])
        self.ok(self.client.post(f"/api/dispatch/shifts/{shift}/report/approve", json={"confirmed": True}))

    def test_pdf_and_excel(self):
        shift = self.day_shift_with_trips()
        self.ok(self.client.post(f"/api/dispatch/shifts/{shift}/handover-notes", json={"text": "Зам №3 тоосжилт ихтэй"}), 201)
        pdf = self.client.get(f"/api/dispatch/shifts/{shift}/report.pdf")
        self.assertEqual(pdf.status_code, 200)
        self.assertTrue(pdf.content.startswith(b"%PDF"))
        xlsx = self.client.get(f"/api/dispatch/shifts/{shift}/report.xlsx")
        book = load_workbook(io.BytesIO(xlsx.content))
        self.assertEqual(len(book.sheetnames), 4)
        rows = list(book.worksheets[1].values)
        self.assertEqual(rows[1][0], "EX-01")
        self.assertEqual(list(book.worksheets[3].values)[1][4], "Зам №3 тоосжилт ихтэй")

    def test_email_dry_run_stub_and_not_configured(self):
        shift = self.day_shift_with_trips()
        self.add_people()
        self.clock["now"] = AFTER_SHIFT
        self.as_user("Superintendent")
        preview = self.ok(self.client.post(f"/api/dispatch/shifts/{shift}/report/email", json={"dry_run": True}))
        self.assertEqual((preview["status"], preview["recipients"]), ("dry_run", 2))
        self.assertIn("160", preview["html"])

        with self.Session() as db:
            self.assertEqual(db.query(DispatchEmailLog).count(), 0)

        # Mail not configured: nothing goes out, the attempt is logged as skipped.
        result = self.ok(self.client.post(f"/api/dispatch/shifts/{shift}/report/email", json={"dry_run": False}))
        self.assertEqual(result["status"], "skipped")

        stub = MagicMock()
        with patch("app.services.dispatch.notification_service.send_graph_mail", stub):
            result = self.ok(self.client.post(f"/api/dispatch/shifts/{shift}/report/email", json={"dry_run": False}))
        self.assertEqual(result["status"], "sent")
        stub.assert_called_once()
        to, subject, _html, attachments = stub.call_args.args
        self.assertEqual(sorted(to), ["gm@example.test", "mm@example.test"])
        self.assertTrue(attachments[0][1].startswith(b"%PDF"))
        self.assertIsNotNone(self.report(shift)["emailed_at"])
        self.as_user("Dispatcher")
        self.assertEqual(self.client.post(f"/api/dispatch/shifts/{shift}/report/email", json={"dry_run": True}).status_code, 403)


# ------------------------------------------------------------------
# Handover notes, shift close, the checker's summary
# ------------------------------------------------------------------

class CloseAndNotesTests(ReportCase):
    def test_notes_by_role(self):
        shift = self.shift_id()
        for role, text in (("Load Checker", "EX-02-ын шүдний адаптер сул"), ("Dispatcher", "Зам №3 усална"),
                           ("Superintendent", "Блок 12 тэсэлгээ")):
            self.as_user(role)
            self.ok(self.client.post(f"/api/dispatch/shifts/{shift}/handover-notes",
                                     json={"text": text, "equipment_id": self.eq["EX-02"]}), 201)
        notes = self.ok(self.client.get(f"/api/dispatch/shifts/{shift}/handover-notes"))
        self.assertEqual([n["author_role"] for n in notes], ["checker", "dispatcher", "supervisor"])
        self.assertEqual(notes[0]["equipment"], "EX-02")
        self.as_user("Viewer")
        self.assertEqual(self.client.post(f"/api/dispatch/shifts/{shift}/handover-notes", json={"text": "hi there"}).status_code, 403)

    def test_shift_close_from_the_phone(self):
        shift = self.day_shift_with_trips()
        self.as_user("Load Checker", user_id=5)
        op = {
            "client_uuid": "close-0001-ex01", "seq": 10, "type": "shift.close", "device_time": at(370).isoformat(),
            "payload": {"loader_equipment_id": self.eq["EX-01"], "counts": {str(self.eq["MT86-01"]): 3},
                        "confirmed": True, "handover_note": "Блок 12-т ус хуримтлагдсан"},
        }
        body = {"device_id": "phone-ex01-abc", "device_now": at(370).isoformat(), "ops": [op]}
        first = self.ok(self.client.post("/api/dispatch/sync", json=body))["results"][0]
        self.assertEqual(first["result"], "accepted")
        self.assertEqual(first["mismatch"], [{"truck_equipment_id": self.eq["MT86-01"], "phone": 3, "server": 2}])
        again = self.ok(self.client.post("/api/dispatch/sync", json=body))["results"][0]
        self.assertEqual(again["result"], "duplicate")

        summary = self.ok(self.client.get("/api/dispatch/phone/shift-summary"))
        ex1 = summary["loaders"][0]
        self.assertEqual((ex1["code"], ex1["loads"], ex1["planned_trips"]), ("EX-01", 2, 40))
        self.assertIsNotNone(ex1["closed_at"])

        self.as_user("Superintendent")
        quality = self.report(shift)["live"]["quality"]
        self.assertEqual((quality["closes_sent"], quality["close_mismatches"]), (1, 1))
        self.assertEqual(self.report(shift)["live"]["notes"][0]["author_role"], "checker")


# ------------------------------------------------------------------
# Alert rules
# ------------------------------------------------------------------

class AlertRuleTests(ReportCase):
    def test_loader_without_trucks_raises_and_clears(self):
        shift = self.published_shift()
        self.as_user("Dispatcher")
        self.clock["now"] = at(60)
        self.ok(self.client.post(f"/api/dispatch/shifts/{shift}/assignments", json={
            "truck_equipment_id": self.eq["MT86-01"], "loader_equipment_id": self.eq["EX-02"], "at": at(60).isoformat(),
        }), 201)
        self.clock["now"] = at(63)
        self.assertNotIn("loader_no_trucks", self.open_rules())
        self.clock["now"] = at(66)
        raised = [a for a in self.alerts() if a["rule_key"] == "loader_no_trucks"]
        self.assertEqual((len(raised), raised[0]["subject_label"], raised[0]["severity"]), (1, "EX-01", "critical"))
        self.assertGreaterEqual(raised[0]["payload"]["minutes"], 5)

        self.ok(self.client.post(f"/api/dispatch/shifts/{shift}/assignments", json={
            "truck_equipment_id": self.eq["MT86-01"], "loader_equipment_id": self.eq["EX-01"], "at": at(66).isoformat(),
        }), 201)
        self.assertNotIn("loader_no_trucks", self.open_rules())
        cleared = [a for a in self.alerts("cleared") if a["rule_key"] == "loader_no_trucks"]
        self.assertEqual(len(cleared), 1)

    def test_breakdown_rules_and_acknowledge(self):
        self.as_user("Dispatcher")
        self.clock["now"] = at(372)
        breakdown = self.ok(self.client.post("/api/dispatch/delays", json={
            "equipment_ids": [self.eq["MT86-01"]], "reason_id": self.reasons["breakdown"], "started_at": at(360).isoformat(),
        }), 201)[0]
        self.assertIn("breakdown_not_accepted", self.open_rules())
        self.ok(self.client.post(f"/api/dispatch/delays/{breakdown['id']}/maintenance-ack", json={"by_name": "Б.Энх"}))
        self.assertNotIn("breakdown_not_accepted", self.open_rules())

        self.clock["now"] = at(490)
        self.assertIn("long_breakdown", self.open_rules())
        self.ok(self.client.post(f"/api/dispatch/delays/{breakdown['id']}/end", json={"ended_at": at(489).isoformat()}))
        self.assertNotIn("long_breakdown", self.open_rules())

        self.as_user("Superintendent")
        self.ok(self.client.post("/api/dispatch/delays", json={
            "equipment_ids": [self.eq["MT86-02"]], "reason_id": self.reasons["refuelling"], "started_at": at(460).isoformat(),
        }), 201)
        self.as_user("Dispatcher")
        refuel = next(a for a in self.alerts() if a["rule_key"] == "long_refuel")
        self.assertEqual(refuel["subject_label"], "MT86-02")
        acked = self.ok(self.client.post(f"/api/dispatch/alerts/{refuel['id']}/ack"))
        self.assertEqual((acked["status"], acked["acknowledged_by_name"]), ("acknowledged", "Г.Мөнх-Эрдэнэ"))
        self.assertEqual(next(a for a in self.alerts() if a["id"] == refuel["id"])["status"], "acknowledged")
        self.as_user("Viewer")
        self.assertEqual(self.client.post(f"/api/dispatch/alerts/{refuel['id']}/ack").status_code, 403)

    def test_truck_not_seen_checker_silent_and_low_forecast(self):
        shift = self.published_shift()
        self.as_user("Dispatcher")
        self.clock["now"] = at(345)
        self.load("MT86-01", "EX-01", 300)
        rules = self.open_rules()
        self.assertIn("open_trip", rules)
        self.assertEqual(rules.count("checker_silent"), 2)
        forecast = next(a for a in self.alerts() if a["rule_key"] == "low_forecast")
        self.assertLess(forecast["payload"]["percent"], 92)
        self.load("MT86-01", "EX-01", 344)
        self.assertNotIn("open_trip", self.open_rules())

        self.as_user("Load Checker", user_id=5)
        self.ok(self.client.post("/api/dispatch/sync", json={"device_id": "phone-five-001", "device_now": at(345).isoformat(),
                                                             "ops": []}))
        self.as_user("Dispatcher")
        silent = [a for a in self.alerts() if a["rule_key"] == "checker_silent"]
        self.assertEqual([a["subject_id"] for a in silent], ["6"])
        self.assertTrue(silent[0]["payload"]["never_seen"])
        self.assertEqual(self.ok(self.client.get(f"/api/dispatch/alerts?shift_id={shift}&status=all"))[0]["shift_id"], shift)

    def test_too_many_trucks_queue_disabled_and_gps_rules(self):
        shift = self.published_shift()
        self.as_user("Dispatcher")
        self.clock["now"] = at(100)
        self.ok(self.client.post(f"/api/dispatch/shifts/{shift}/assignments", json={
            "truck_equipment_id": self.eq["MT86-01"], "loader_equipment_id": self.eq["EX-02"], "at": at(100).isoformat(),
        }), 201)
        self.clock["now"] = at(105)
        self.assertNotIn("too_many_trucks", self.open_rules())
        self.clock["now"] = at(111)
        many = next(a for a in self.alerts() if a["rule_key"] == "too_many_trucks")
        self.assertEqual((many["subject_label"], many["payload"]["trucks"]), ("EX-02", 3))
        self.assertGreater(many["payload"]["match_factor"], 1.2)
        self.assertNotIn("long_queue", self.open_rules())

        self.as_user("Administrator")
        self.ok(self.client.patch("/api/dispatch/alert-rules/long_queue", json={"params": {"trucks": 1}}))
        self.ok(self.client.patch("/api/dispatch/alert-rules/loader_no_trucks", json={"is_active": False}))
        rules = self.open_rules()
        self.assertIn("long_queue", rules)
        self.assertNotIn("loader_no_trucks", rules)
        self.assertNotIn("speeding", rules)


# ------------------------------------------------------------------
# Emails: alerts, repeat limit, morning email, the script
# ------------------------------------------------------------------

class EmailTests(ReportCase):
    def run_minute(self, now, sender=None, dry_run=False):
        with self.Session() as db:
            return notification_service.run_tenant(db, TENANT, now, dry_run=dry_run, sender=sender)

    def test_alert_email_once_and_the_repeat_limit(self):
        self.published_shift()
        self.add_people()
        stub = MagicMock()
        self.run_minute(at(380), stub)
        sent = [call.args[1] for call in stub.call_args_list]
        self.assertEqual(len(sent), 1)
        self.assertIn("төлөвлөгөө", sent[0])  # low_forecast is the email rule raised here
        self.run_minute(at(381), stub)
        self.assertEqual(stub.call_count, 1)

        # The same issue cleared and raised again inside 15 minutes: not notified again.
        self.as_user("Administrator")
        self.ok(self.client.patch("/api/dispatch/alert-rules/low_forecast", json={"is_active": False}))
        self.run_minute(at(382), stub)
        self.ok(self.client.patch("/api/dispatch/alert-rules/low_forecast", json={"is_active": True}))
        self.run_minute(at(383), stub)
        self.assertEqual(stub.call_count, 1)
        with self.Session() as db:
            states = [a.notify_status for a in db.query(DispatchAlert).filter_by(rule_key="low_forecast").order_by(DispatchAlert.id)]
        self.assertEqual(states, ["sent", "suppressed"])

        self.ok(self.client.patch("/api/dispatch/alert-rules/low_forecast", json={"is_active": False}))
        self.run_minute(at(384), stub)
        self.ok(self.client.patch("/api/dispatch/alert-rules/low_forecast", json={"is_active": True}))
        self.run_minute(at(400), stub)
        self.assertEqual(stub.call_count, 2)

    def test_failed_send_is_retried_and_dry_run_changes_nothing(self):
        self.published_shift()
        self.add_people()
        dry = self.run_minute(at(380), MagicMock(), dry_run=True)
        self.assertEqual(dry[0]["status"], "dry_run")
        with self.Session() as db:
            self.assertEqual(db.query(DispatchAlert).count(), 0)
            self.assertEqual(db.query(DispatchEmailLog).count(), 0)

        broken = MagicMock(side_effect=RuntimeError("Graph down"))
        result = self.run_minute(at(380), broken)
        self.assertEqual([r["status"] for r in result if r["kind"] == "alert"], ["failed"])
        stub = MagicMock()
        self.run_minute(at(381), stub)
        stub.assert_called_once()

    def test_morning_email(self):
        self.day_shift_with_trips()
        self.add_people()
        self.as_user("Administrator")
        self.ok(self.client.put("/api/dispatch/settings", json={"morning_email_enabled": True, "morning_email_time": "08:15"}))
        morning = datetime(2026, 11, 11, 0, 15, tzinfo=UTC)  # 08:15 Ulaanbaatar

        stub = MagicMock()
        self.run_minute(morning - timedelta(minutes=5), stub)
        self.assertFalse(any("ээлжийн тайлан" in call.args[1] for call in stub.call_args_list))
        self.run_minute(morning + timedelta(minutes=1), stub)
        mails = [call for call in stub.call_args_list if "ээлжийн тайлан" in call.args[1]]
        self.assertEqual(len(mails), 1)
        to, subject, body, _attachments = mails[0].args
        self.assertEqual(sorted(to), ["gm@example.test", "mm@example.test"])
        self.assertIn("2026-11-11", subject)
        self.assertIn("160 тн", body)
        self.assertIn("Батлагдаагүй", body)
        self.run_minute(morning + timedelta(minutes=2), stub)
        self.assertEqual(len([c for c in stub.call_args_list if "ээлжийн тайлан" in c.args[1]]), 1)

        # Preview through the API, nothing sent.
        self.clock["now"] = morning + timedelta(minutes=3)
        self.as_user("Superintendent")
        preview = self.ok(self.client.get("/api/dispatch/email/morning/preview"))
        self.assertEqual((preview["recipients"], preview["date"], len(preview["shifts"])), (2, "2026-11-11", 2))
        log = self.ok(self.client.get("/api/dispatch/email/log"))
        self.assertEqual([r["kind"] for r in log if r["kind"] == "morning"], ["morning"])

    def test_morning_email_not_configured_is_logged_once_a_day(self):
        self.day_shift_with_trips()
        self.add_people()
        self.as_user("Administrator")
        self.ok(self.client.put("/api/dispatch/settings", json={"morning_email_enabled": True}))
        morning = datetime(2026, 11, 11, 0, 20, tzinfo=UTC)
        first = self.run_minute(morning)
        self.assertEqual([r["status"] for r in first if r["kind"] == "morning"], ["skipped"])
        second = self.run_minute(morning + timedelta(minutes=1))
        self.assertEqual([r for r in second if r["kind"] == "morning"], [])

    def test_script_dry_run_and_run(self):
        self.published_shift()
        out = io.StringIO()
        with patch.object(dispatch_notifications, "SessionLocal", self.Session), \
                patch.object(dispatch_notifications, "utc_now", return_value=at(380)), contextlib.redirect_stdout(out):
            self.assertEqual(dispatch_notifications.main(["--dry-run"]), 0)
        self.assertIn("alerts raised", out.getvalue())
        with self.Session() as db:
            self.assertEqual(db.query(DispatchAlert).count(), 0)

        out = io.StringIO()
        with patch.object(dispatch_notifications, "SessionLocal", self.Session), \
                patch.object(dispatch_notifications, "utc_now", return_value=at(380)), \
                patch("app.services.dispatch.notification_service.send_graph_mail", MagicMock()), \
                contextlib.redirect_stdout(out):
            self.assertEqual(dispatch_notifications.main([]), 0)
        with self.Session() as db:
            self.assertGreater(db.query(DispatchAlert).filter_by(company_id=1).count(), 0)


if __name__ == "__main__":
    unittest.main()
