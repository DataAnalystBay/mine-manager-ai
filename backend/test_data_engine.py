"""
Data Management Phase 1: checks, publish with history, undo, data health.

Run from backend/:
    python -m unittest test_data_engine -v
"""

from __future__ import annotations

import unittest
from datetime import UTC, date, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import patch

from fastapi import HTTPException
from sqlalchemy import create_engine, event, text
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import Base
from app.models.company import CompanySettings
from app.models.auth_company import Company
from app.models.data_management import DataEmailLog, DataIssue, DataRecordVersion
from app.models.mine import MineSettings
from app.models.user import User
from app.services.data import batch_service, grid_service, health_service, notification_service, setup_service
from app.services.data.datasets import DATASETS

NOW = datetime(2026, 11, 6, 4, 0, tzinfo=UTC)  # 11-06 12:00 Ulaanbaatar
TENANT_A = {"company_id": 1, "mine_id": 1, "mine_name": "Pit A", "company_name": "A"}
TENANT_B = {"company_id": 2, "mine_id": 2, "mine_name": "Pit B", "company_name": "B"}
CORE_ONLY = {"core": True, "fuel": False, "dispatch": False}
TABLES = (
    "public.companies",
    "public.users",
    "company_settings",
    "mine_settings",
    "equipment",
    "shift_patterns",
    "public.audit_logs",
    "data_sources",
    "data_batches",
    "data_issues",
    "data_record_versions",
    "data_email_log",
    "data_setup_steps",
)
DAILY = {
    "production_daily": "ore_plan NUMERIC, ore_actual NUMERIC, waste_plan NUMERIC, waste_actual NUMERIC, product_coal NUMERIC",
    "fleet_daily": "availability NUMERIC, utilization NUMERIC",
    "plant_daily": "throughput_plan NUMERIC, throughput_actual NUMERIC, recovery NUMERIC",
    "safety_daily": "incidents INTEGER, near_misses INTEGER, critical_risks INTEGER, safety_score NUMERIC",
}
HEADER = "report_date,ore_plan,ore_actual,waste_plan,waste_actual\n"


def person(name="С.Бат"):
    return SimpleNamespace(id=5, full_name=name, email="s@example.test", role="Mine Manager", company_id=1)


def csv(*lines: str, header: str = HEADER) -> bytes:
    return (header + "\n".join(lines) + "\n").encode("utf-8")


class DataEngineTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)

        @event.listens_for(cls.engine, "connect")
        def attach_public(dbapi_connection, _record):
            dbapi_connection.execute("ATTACH DATABASE ':memory:' AS public")

        for name in TABLES:
            Base.metadata.tables[name].create(cls.engine)
        with cls.engine.begin() as conn:
            for table, columns in DAILY.items():
                conn.execute(text(
                    f"CREATE TABLE public.{table} (id INTEGER PRIMARY KEY, company_id INTEGER, mine_id INTEGER, "
                    f"mine_name VARCHAR(100), report_date DATE NOT NULL, {columns}, "
                    "created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP, UNIQUE (company_id, mine_id, report_date))"
                ))
            conn.execute(text(
                "CREATE TABLE public.upload_logs (id INTEGER PRIMARY KEY, report_type VARCHAR(50), file_name VARCHAR(255), "
                "uploaded_by VARCHAR(100), status VARCHAR(50), uploaded_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP, "
                "company_id INTEGER, mine_id INTEGER)"
            ))
        cls.Session = sessionmaker(bind=cls.engine)

    @classmethod
    def tearDownClass(cls):
        cls.engine.dispose()

    def setUp(self):
        self.db = self.Session()
        for name in reversed(TABLES):
            self.db.execute(Base.metadata.tables[name].delete())
        for table in list(DAILY) + ["upload_logs"]:
            self.db.execute(text(f"DELETE FROM public.{table}"))
        self.db.add_all([CompanySettings(id=1, company_name="A"), CompanySettings(id=2, company_name="B")])
        self.db.add_all([MineSettings(id=1, company_id=1, mine_name="Pit A"), MineSettings(id=2, company_id=2, mine_name="Pit B")])
        self.db.commit()

    def tearDown(self):
        self.db.close()

    # ---------------- helpers ----------------

    def upload(self, raw: bytes, tenant=TENANT_A, dataset="core.production", name="production.csv"):
        batch = batch_service.create_batch(self.db, tenant, dataset, name, raw, person())
        return batch, batch_service.run_check(self.db, tenant, batch, NOW)

    def publish(self, raw: bytes, tenant=TENANT_A, accept=True, **kw):
        batch, _ = self.upload(raw, tenant, **kw)
        return batch, batch_service.publish(self.db, tenant, batch, person(), NOW, accept_warnings=accept)

    def gold(self, day: int, table="production_daily", tenant=TENANT_A):
        return self.db.execute(
            text(f"SELECT * FROM public.{table} WHERE company_id = :c AND mine_id = :m AND report_date = :d"),
            {"c": tenant["company_id"], "m": tenant["mine_id"], "d": date(2026, 11, day)},
        ).mappings().first()

    # ---------------- checks ----------------

    def test_errors_stop_the_whole_file(self):
        batch, result = self.upload(csv(
            "01.11.2026,1000,950,4000,3900",
            "02.11.2026,1000,abc,4000,3900",        # not a number
            "03.11.2026,1000,-5,4000,3900",          # negative
            "04.11.2026,1000,,4000,3900",            # missing value
            "09.11.2026,1000,900,4000,3900",         # future (today is 11-06)
            "05.11.2026,1000,900,4000,3900",
            "05.11.2026,1000,910,4000,3900",         # same day twice
        ))
        rules = sorted((i.row, i.rule) for i in result.errors)
        self.assertEqual(rules, [(3, "bad_number"), (4, "out_of_range"), (5, "missing_value"), (6, "date_in_future"),
                                 (7, "duplicate_date"), (8, "duplicate_date")])
        self.assertEqual(batch.summary["error_rows"], 6)
        self.assertEqual(self.db.query(DataIssue).filter_by(batch_id=batch.id, severity="error").count(), 6)
        with self.assertRaises(HTTPException) as caught:
            batch_service.publish(self.db, TENANT_A, batch, person(), NOW, accept_warnings=True)
        self.assertEqual(caught.exception.detail["code"], "has_errors")
        self.assertIsNone(self.gold(1))  # nothing written

    def test_ranges_whole_numbers_and_missing_columns(self):
        _, fleet = self.upload(csv("01.11.2026,120,80", header="report_date,availability,utilization\n"),
                               dataset="core.fleet", name="fleet.csv")
        self.assertEqual([(e.field, e.rule) for e in fleet.errors], [("availability", "out_of_range")])
        _, safety = self.upload(csv("01.11.2026,1.5,0,0,90", header="report_date,incidents,near_misses,critical_risks,safety_score\n"),
                                dataset="core.safety", name="safety.csv")
        self.assertEqual([(e.field, e.rule) for e in safety.errors], [("incidents", "not_whole")])
        _, missing = self.upload(csv("01.11.2026,1000,950", header="report_date,ore_plan,ore_actual\n"))
        self.assertEqual(sorted(e.field for e in missing.errors if e.rule == "column_missing"), ["waste_actual", "waste_plan"])

    def test_mongolian_headers_and_formats_are_understood(self):
        raw = "Огноо;Хүдрийн төлөвлөгөө;Хүдрийн гүйцэтгэл;Хөрсний төлөвлөгөө;Хөрсний гүйцэтгэл\n01.11.2026;1 000;950,5;4000;3900\n"
        batch, result = self.upload(raw.encode("utf-8"))
        self.assertEqual(result.errors, [])
        self.assertEqual(result.records[0].values, {"ore_plan": 1000.0, "ore_actual": 950.5, "waste_plan": 4000.0, "waste_actual": 3900.0})

    def test_far_from_plan_is_a_warning(self):
        _, result = self.upload(csv("01.11.2026,1000,150,4000,3900"))
        self.assertEqual([(w.rule, w.field, w.params["pct"]) for w in result.warnings], [("far_from_plan", "ore_actual", 15.0)])

    # ---------------- publish, history, undo ----------------

    def test_publishing_keeps_the_old_values_and_undo_restores_them(self):
        first, counts = self.publish(csv("01.11.2026,1000,950,4000,3900", "02.11.2026,1000,980,4000,4100"))
        self.assertEqual(counts, {"inserted": 2, "updated": 0, "unchanged": 0})
        self.db.execute(text("UPDATE public.production_daily SET product_coal = 77 WHERE report_date = :d"), {"d": date(2026, 11, 2)})
        self.db.commit()

        batch, result = self.upload(csv("01.11.2026,1000,950,4000,3900", "02.11.2026,1000,990,4000,4100",
                                        "03.11.2026,1000,1010,4000,4000"))
        self.assertEqual((batch.summary["new_days"], batch.summary["changed_days"], batch.summary["unchanged_days"]), (1, 1, 1))
        change = next(w for w in result.warnings if w.rule == "replaces_published")
        self.assertEqual((change.params["old"]["ore_actual"], change.params["new"]["ore_actual"]), (980.0, 990.0))
        with self.assertRaises(HTTPException) as caught:
            batch_service.publish(self.db, TENANT_A, batch, person(), NOW)
        self.assertEqual(caught.exception.detail["code"], "warnings_not_accepted")
        counts = batch_service.publish(self.db, TENANT_A, batch, person(), NOW, accept_warnings=True)
        self.assertEqual(counts, {"inserted": 1, "updated": 1, "unchanged": 1})
        self.assertEqual(float(self.gold(2)["ore_actual"]), 990.0)
        self.assertEqual(float(self.gold(2)["product_coal"]), 77.0)  # other columns kept

        changes = health_service.history(self.db, TENANT_A, "core.production")
        latest_day2 = next(h for h in changes if h["record_date"] == "2026-11-02")
        self.assertEqual((latest_day2["action"], latest_day2["old_values"]["ore_actual"], latest_day2["new_values"]["ore_actual"]),
                         ("updated", 980.0, 990.0))
        self.assertEqual(latest_day2["batch_filename"], "production.csv")
        accepted = self.db.query(DataIssue).filter_by(batch_id=batch.id, severity="warning").all()
        self.assertEqual({i.status for i in accepted}, {"accepted"})

        undone = batch_service.undo(self.db, TENANT_A, batch, person(), NOW)
        self.assertEqual(undone, {"restored": 1, "removed": 1})
        self.assertEqual(float(self.gold(2)["ore_actual"]), 980.0)
        self.assertIsNone(self.gold(3))
        self.assertEqual(batch.status, "undone")
        statuses = [r[0] for r in self.db.execute(text("SELECT status FROM public.upload_logs ORDER BY id")).all()]
        self.assertEqual(statuses, ["Success", "Success", "Undone"])
        self.assertEqual(first.status, "published")

    def test_undo_is_refused_once_a_later_file_changed_the_day(self):
        first, _ = self.publish(csv("01.11.2026,1000,950,4000,3900"))
        second, _ = self.publish(csv("01.11.2026,1000,960,4000,3900"))
        with self.assertRaises(HTTPException) as caught:
            batch_service.undo(self.db, TENANT_A, first, person(), NOW)
        self.assertEqual((caught.exception.detail["code"], caught.exception.detail["days"]), ("changed_later", ["2026-11-01"]))
        # Undo the later one first, then the earlier one is safe to undo.
        batch_service.undo(self.db, TENANT_A, second, person(), NOW)
        self.assertEqual(float(self.gold(1)["ore_actual"]), 950.0)
        batch_service.undo(self.db, TENANT_A, first, person(), NOW)
        self.assertIsNone(self.gold(1))
        self.assertEqual(self.db.query(DataRecordVersion).count(), 4)

    def test_the_same_file_twice_is_caught(self):
        raw = csv("01.11.2026,1000,950,4000,3900")
        first, _ = self.publish(raw)
        batch, result = self.upload(raw)
        self.assertEqual([w.rule for w in result.warnings], ["same_file"])
        self.assertEqual(result.warnings[0].params["batch_id"], first.id)
        self.assertEqual(batch.summary["unchanged_days"], 1)

    def test_confirmed_column_matches_are_remembered(self):
        raw = csv("01.11.2026,1000,950,4000,3900", header="Day,A,B,C,D\n")
        batch = batch_service.create_batch(self.db, TENANT_A, "core.production", "odd.csv", raw, person())
        self.assertIsNone(batch.mapping["ore_plan"])
        batch_service.set_mapping(self.db, TENANT_A, batch, {"report_date": 0, "ore_plan": 1, "ore_actual": 2, "waste_plan": 3, "waste_actual": 4},
                                  {"date_format": "DD.MM.YYYY"})
        batch_service.publish(self.db, TENANT_A, batch, person(), NOW)
        again = batch_service.create_batch(self.db, TENANT_A, "core.production", "odd2.csv",
                                           csv("02.11.2026,1000,950,4000,3900", header="Day,A,B,C,D\n"), person())
        self.assertEqual(again.mapping["waste_actual"], 4)
        self.assertEqual(again.options["remembered_from"], batch.id)
        with self.assertRaises(HTTPException):
            batch_service.set_mapping(self.db, TENANT_A, again, {"report_date": 9}, None)

    def test_a_published_file_fixes_open_errors_for_the_same_days(self):
        broken, _ = self.upload(csv("01.11.2026,1000,abc,4000,3900"))
        self.publish(csv("01.11.2026,1000,950,4000,3900"))
        issue = self.db.query(DataIssue).filter_by(batch_id=broken.id).one()
        self.assertEqual(issue.status, "fixed")
        batch_service.discard(self.db, TENANT_A, broken, person(), NOW)
        self.assertEqual(broken.status, "discarded")

    def test_the_old_one_step_upload_now_keeps_history(self):
        with self.assertRaises(HTTPException) as caught:
            batch_service.upload_one_step(self.db, TENANT_A, "Production", "p.csv", csv("01.11.2026,1000,x,4000,3900"), person(), NOW)
        self.assertEqual(caught.exception.status_code, 400)
        self.assertIn("row 2 ore_actual: bad number", caught.exception.detail["message"])
        first = batch_service.upload_one_step(self.db, TENANT_A, "Production", "p.csv", csv("01.11.2026,1000,950,4000,3900"), person(), NOW)
        self.assertEqual((first["processed_rows"], first["inserted_rows"], first["updated_rows"]), (1, 1, 0))
        again = batch_service.upload_one_step(self.db, TENANT_A, "Production", "p.csv", csv("01.11.2026,1000,970,4000,3900"), person(), NOW)
        self.assertEqual(again["updated_rows"], 1)  # warnings are accepted, as before
        versions = self.db.query(DataRecordVersion).order_by(DataRecordVersion.id).all()
        self.assertEqual([(v.action, (v.old_values or {}).get("ore_actual")) for v in versions], [("created", None), ("updated", 950.0)])

    # ---------------- data health ----------------

    def test_missing_days_are_counted_not_zero(self):
        self.publish(csv("01.11.2026,1000,950,4000,3900", "02.11.2026,1000,950,4000,3900", "04.11.2026,1000,950,4000,3900"))
        quality = health_service.dataset_quality(self.db, TENANT_A, DATASETS["core.production"], date(2026, 11, 1), date(2026, 11, 6))
        self.assertEqual((quality["expected"], quality["present"], quality["missing"], quality["score"]),
                         (5, 3, ["2026-11-03", "2026-11-05"], 60.0))
        never = health_service.dataset_quality(self.db, TENANT_A, DATASETS["core.fleet"], date(2026, 11, 1), date(2026, 11, 6))
        self.assertIsNone(never["score"])  # no data is not 0%

    def test_a_monthly_report_is_judged_by_month(self):
        # Sent once a month, dated the 1st (as Achit-Ikht's reports are).
        self.publish(csv("01.09.2026,1000,950,4000,3900", "01.10.2026,1000,950,4000,3900"))
        rows = health_service.ensure_sources(self.db, TENANT_A, CORE_ONLY)
        production = next(r for r in rows if r.key == "core.production")
        self.assertEqual(production.expected, "monthly")
        ds = DATASETS["core.production"]
        today = date(2026, 11, 6)
        october = health_service.dataset_quality(self.db, TENANT_A, ds, date(2026, 10, 1), today, "monthly")
        self.assertEqual((october["expected"], october["present"], october["score"]), (1, 1, 100.0))
        november = health_service.dataset_quality(self.db, TENANT_A, ds, date(2026, 11, 1), today, "monthly")
        self.assertIsNone(november["score"])  # not due until the month is over
        august = health_service.dataset_quality(self.db, TENANT_A, ds, date(2026, 8, 1), today, "monthly")
        self.assertEqual(august["started"], "2026-09-01")
        shown = health_service.serialize_source(self.db, TENANT_A, production, today)
        self.assertEqual(shown["status"], "ok")  # October's report is in
        late = health_service.serialize_source(self.db, TENANT_A, production, date(2026, 12, 6))
        self.assertEqual((late["status"], late["days_late"]), ("late", 1))  # a day past November's due day (12.05)

    def test_sources_follow_the_modules_switched_on(self):
        self.publish(csv("03.11.2026,1000,950,4000,3900"))
        rows = health_service.ensure_sources(self.db, TENANT_A, CORE_ONLY)
        self.assertEqual([r.key for r in rows], ["core.production", "core.fleet", "core.plant", "core.safety"])
        shown = {s["key"]: s for s in (health_service.serialize_source(self.db, TENANT_A, r, date(2026, 11, 6)) for r in rows)}
        self.assertEqual((shown["core.production"]["status"], shown["core.production"]["days_late"]), ("late", 2))
        self.assertEqual(shown["core.fleet"]["status"], "never")
        overview = health_service.overview(self.db, TENANT_A, CORE_ONLY, date(2026, 11, 1), NOW)
        self.assertEqual(len(overview["quality"]), 4)
        self.assertIsNone(overview["fuel"])

    def test_sources_made_by_a_simultaneous_request_are_used(self):
        # The first visit opens several requests at once. Here another one
        # made the sources after this one looked: no error, the same rows.
        made = health_service.ensure_sources(self.db, TENANT_A, CORE_ONLY)
        real_query, calls = self.db.query, []

        def query(*args, **kwargs):
            calls.append(args)
            if len(calls) == 1:  # this request's first look, before the other one committed
                return SimpleNamespace(filter_by=lambda **_kw: SimpleNamespace(all=lambda: []))
            return real_query(*args, **kwargs)

        with patch.object(self.db, "query", side_effect=query):
            rows = health_service.ensure_sources(self.db, TENANT_A, CORE_ONLY)
        self.assertEqual([r.key for r in rows], ["core.production", "core.fleet", "core.plant", "core.safety"])
        self.assertEqual([r.id for r in rows], [r.id for r in made])
        self.assertGreater(len(calls), 1)  # it looked again after losing the race

    def test_fuel_and_dispatch_sources_appear_when_licensed(self):
        rows = health_service.ensure_sources(self.db, TENANT_A, {"core": False, "fuel": True, "dispatch": True})
        self.assertEqual([r.key for r in rows], [
            "fuel.fills", "fuel.dips", "fuel.imports", "fuel.feed", "fuel.wialon",
            "dispatch.trips", "dispatch.delays", "dispatch.imports",
        ])
        # Their tables are not in this test database: shown as unavailable, never an error page.
        shown = health_service.serialize_source(self.db, TENANT_A, rows[-1], date(2026, 11, 6))
        self.assertEqual((shown["module"], shown["status"]), ("dispatch", "never"))

    def test_one_site_never_sees_another(self):
        batch, _ = self.publish(csv("01.11.2026,1000,950,4000,3900"), tenant=TENANT_B)
        with self.assertRaises(HTTPException) as caught:
            batch_service.get_batch(self.db, TENANT_A, batch.id)
        self.assertEqual(caught.exception.status_code, 404)
        self.assertIsNone(self.gold(1, tenant=TENANT_A))
        self.assertIsNotNone(self.gold(1, tenant=TENANT_B))
        self.assertEqual(batch_service.list_batches(self.db, TENANT_A), [])
        self.assertEqual(health_service.history(self.db, TENANT_A), [])

    # ---------------- v2: due times and the late-report email ----------------

    def production_source(self):
        return next(r for r in health_service.ensure_sources(self.db, TENANT_A, CORE_ONLY) if r.key == "core.production")

    def make_owner(self, email="owner@example.test", user_id=7):
        if self.db.get(Company, 1) is None:
            self.db.add(Company(id=1, company_name="A", mine_name="Pit A", is_active=True))
        self.db.add(User(id=user_id, company_id=1, full_name="Б.Ганзориг", email=email, hashed_password="x",
                         role="Superintendent", is_active=True))
        self.db.commit()
        return user_id

    def test_a_daily_report_is_late_only_after_its_due_time(self):
        self.publish(csv("04.11.2026,1000,950,4000,3900"))
        row = self.production_source()
        before = datetime(2026, 11, 6, 1, 30, tzinfo=UTC)  # 09:30 Ulaanbaatar: 11.05's report is not due yet
        after = datetime(2026, 11, 6, 2, 30, tzinfo=UTC)   # 10:30
        self.assertEqual(health_service.serialize_source(self.db, TENANT_A, row, before)["status"], "ok")
        shown = health_service.serialize_source(self.db, TENANT_A, row, after)
        self.assertEqual((shown["status"], shown["days_late"], shown["late_period"]), ("late", 1, "2026-11-05"))
        self.assertEqual((shown["due_time"], shown["due_day"], shown["alert_enabled"]), ("10:00", 5, True))
        row.due_time = "11:00"
        self.assertEqual(health_service.serialize_source(self.db, TENANT_A, row, after)["status"], "ok")

    def test_a_monthly_report_is_late_after_its_due_day(self):
        self.publish(csv("01.09.2026,1000,950,4000,3900", "01.10.2026,1000,950,4000,3900"))
        row = self.production_source()
        self.assertEqual(row.expected, "monthly")
        early = health_service.serialize_source(self.db, TENANT_A, row, datetime(2026, 12, 4, 4, 0, tzinfo=UTC))
        self.assertEqual(early["status"], "ok")  # November's report is due 12.05
        late = health_service.serialize_source(self.db, TENANT_A, row, datetime(2026, 12, 12, 4, 0, tzinfo=UTC))
        self.assertEqual((late["status"], late["days_late"], late["late_period"]), ("late", 7, "2026-11"))

    def test_due_settings_are_checked(self):
        row = self.production_source()

        def change(**values):
            return health_service.update_source(self.db, TENANT_A, row.id,
                                                SimpleNamespace(model_dump=lambda exclude_unset=True: values), person())

        for bad, code in (({"due_time": "25:00"}, "due_time_invalid"), ({"due_day": 30}, "due_day_invalid")):
            with self.assertRaises(HTTPException) as caught:
                change(**bad)
            self.assertEqual(caught.exception.detail["code"], code)
        saved = change(due_time="09:30", due_day=3, alert_enabled=False)
        self.assertEqual((saved.due_time, saved.due_day, saved.alert_enabled), ("09:30", 3, False))

    def test_a_late_report_emails_its_owner_once(self):
        owner = self.make_owner()
        self.publish(csv("04.11.2026,1000,950,4000,3900"))
        row = self.production_source()
        row.owner_user_id = owner
        self.db.commit()
        sent = []

        def sender(to, subject, body, attachments):
            sent.append((to, subject))

        at = datetime(2026, 11, 6, 2, 30, tzinfo=UTC)
        first = notification_service.run_tenant(self.db, TENANT_A, at, sender=sender, modules=CORE_ONLY)
        self.assertEqual([(r["source"], r["period"], r["status"]) for r in first], [("core.production", "2026-11-05", "sent")])
        self.assertEqual(sent[0][0], ["owner@example.test"])
        self.assertIn("11.05", sent[0][1])
        # Every minute after: nothing more for the same late report, even a day later.
        self.assertEqual(notification_service.run_tenant(self.db, TENANT_A, at + timedelta(minutes=1), sender=sender, modules=CORE_ONLY), [])
        self.assertEqual(notification_service.run_tenant(self.db, TENANT_A, at + timedelta(days=1), sender=sender, modules=CORE_ONLY), [])
        # 11.05 arrives; then 11.06 is late: that is a new report, so a new email.
        self.publish(csv("05.11.2026,1000,950,4000,3900"))
        later = notification_service.run_tenant(self.db, TENANT_A, at + timedelta(days=2), sender=sender, modules=CORE_ONLY)
        self.assertEqual([r["period"] for r in later], ["2026-11-06"])
        self.assertEqual(len(sent), 2)
        self.assertEqual(self.db.query(DataEmailLog).filter_by(status="sent").count(), 2)

    def test_no_email_without_an_owner_who_has_one(self):
        self.publish(csv("04.11.2026,1000,950,4000,3900"))
        at = datetime(2026, 11, 6, 2, 30, tzinfo=UTC)
        sent = []
        sender = lambda to, subject, body, attachments: sent.append(to)  # noqa: E731
        self.assertEqual(notification_service.run_tenant(self.db, TENANT_A, at, sender=sender, modules=CORE_ONLY), [])
        row = self.production_source()
        row.owner_user_id = self.make_owner(email="")
        self.db.commit()
        skipped = notification_service.run_tenant(self.db, TENANT_A, at, sender=sender, modules=CORE_ONLY)
        self.assertEqual([(r["status"], r["recipients"]) for r in skipped], [("skipped", 0)])
        self.assertEqual(notification_service.run_tenant(self.db, TENANT_A, at, sender=sender, modules=CORE_ONLY), [])
        self.assertEqual(sent, [])

    def test_a_dry_run_or_a_switched_off_email_sends_nothing(self):
        owner = self.make_owner()
        self.publish(csv("04.11.2026,1000,950,4000,3900"))
        row = self.production_source()
        row.owner_user_id = owner
        self.db.commit()
        at = datetime(2026, 11, 6, 2, 30, tzinfo=UTC)
        sent = []
        sender = lambda to, subject, body, attachments: sent.append(to)  # noqa: E731
        dry = notification_service.run_tenant(self.db, TENANT_A, at, sender=sender, modules=CORE_ONLY, dry_run=True)
        self.assertEqual([r["status"] for r in dry], ["dry_run"])
        self.assertEqual((sent, self.db.query(DataEmailLog).count()), ([], 0))
        row = self.production_source()
        row.alert_enabled = False
        self.db.commit()
        self.assertEqual(notification_service.run_tenant(self.db, TENANT_A, at, sender=sender, modules=CORE_ONLY), [])
        self.assertEqual(sent, [])
        self.assertEqual(notification_service.data_tenants(self.db), [{"company_id": 1, "mine_id": 1}])

    # ---------------- v2: the all-sources grid and the to-do list ----------------

    def publish_at(self, raw: bytes, at: datetime, tenant=TENANT_A):
        batch = batch_service.create_batch(self.db, tenant, "core.production", "p.csv", raw, person())
        batch_service.run_check(self.db, tenant, batch, at)
        return batch_service.publish(self.db, tenant, batch, person(), at, accept_warnings=True)

    def test_the_grid_shows_each_day(self):
        self.publish_at(csv("02.11.2026,1000,950,4000,3900"), datetime(2026, 11, 3, 0, 0, tzinfo=UTC))  # 08:00 next day: on time
        self.publish_at(csv("03.11.2026,1000,950,4000,3900"), datetime(2026, 11, 5, 4, 0, tzinfo=UTC))  # a day after its due time
        at = datetime(2026, 11, 6, 1, 0, tzinfo=UTC)  # 09:00 on 11.06: 11.05's report is not due yet
        shown = grid_service.grid(self.db, TENANT_A, CORE_ONLY, date(2026, 11, 1), date(2026, 11, 7), at)
        self.assertEqual(shown["days"][0], "2026-11-01")
        production = next(r for r in shown["daily"] if r["key"] == "core.production")
        self.assertEqual(production["cells"], ["not_started", "ok", "late", "missing", "waiting", "waiting", "future"])
        self.assertEqual((production["present"], production["expected_count"]), (2, 3))
        fleet = next(r for r in shown["daily"] if r["key"] == "core.fleet")
        self.assertEqual(set(fleet["cells"][:6]), {"not_started"})  # nothing ever sent: not started, never 0 or missing

    def test_a_monthly_source_is_shown_month_by_month(self):
        self.publish_at(csv("01.09.2026,1000,950,4000,3900"), datetime(2026, 10, 2, 4, 0, tzinfo=UTC))
        self.publish_at(csv("01.10.2026,1000,950,4000,3900"), datetime(2026, 11, 6, 4, 0, tzinfo=UTC))
        shown = grid_service.grid(self.db, TENANT_A, CORE_ONLY, date(2026, 12, 1), date(2026, 12, 31),
                                  datetime(2026, 12, 12, 4, 0, tzinfo=UTC))
        self.assertEqual(shown["months"][-1], "2026-12")
        production = next(r for r in shown["monthly"] if r["key"] == "core.production")
        self.assertEqual(production["cells"], ["not_started"] * 8 + ["ok", "late", "missing", "waiting"])
        self.assertNotIn("core.production", [r["key"] for r in shown["daily"]])

    def test_to_do_puts_late_reports_first_and_keeps_mine(self):
        owner = self.make_owner()
        self.publish(csv("02.11.2026,1000,950,4000,3900", "04.11.2026,1000,950,4000,3900"))
        row = self.production_source()
        row.owner_user_id, row.owner_name = owner, "Б.Ганзориг"
        self.db.commit()
        self.upload(csv("05.11.2026,abc,950,4000,3900"))  # waiting with an error, uploaded by person() (id 5)
        items = grid_service.todo(self.db, TENANT_A, CORE_ONLY, NOW)
        self.assertEqual([i["kind"] for i in items], ["late", "errors", "missing", "unowned"])
        self.assertEqual((items[0]["source"], items[0]["period"]), ("core.production", "2026-11-05"))
        self.assertEqual(items[2]["days"], ["2026-11-03"])  # the late day itself is not listed twice
        self.assertEqual(items[3]["sources"], ["core.fleet", "core.plant", "core.safety"])
        mine = grid_service.todo(self.db, TENANT_A, CORE_ONLY, NOW, user=SimpleNamespace(id=owner), scope="mine", manager=False)
        self.assertEqual([i["kind"] for i in mine], ["late", "missing"])
        uploader = grid_service.todo(self.db, TENANT_A, CORE_ONLY, NOW, user=SimpleNamespace(id=5), scope="mine", manager=False)
        self.assertEqual([i["kind"] for i in uploader], ["errors"])

    def test_my_work_for_a_superintendent_and_for_a_manager(self):
        owner = self.make_owner()
        self.publish(csv("02.11.2026,1000,950,4000,3900", "04.11.2026,1000,950,4000,3900"))
        row = self.production_source()
        row.owner_user_id, row.owner_name = owner, "Б.Ганзориг"
        self.db.commit()
        mine = grid_service.my_work(self.db, TENANT_A, CORE_ONLY, NOW, user=SimpleNamespace(id=owner), manager=False)
        self.assertEqual(mine["role"], "super")
        self.assertEqual([s["key"] for s in mine["sources"]], ["core.production"])
        self.assertEqual([t["kind"] for t in mine["tasks"]], ["late", "missing"])
        self.assertEqual(len(mine["days"]), 14)
        self.assertEqual(mine["imports"], [])  # the file was uploaded by someone else (id 5)
        # Published at NOW (11.06 12:00): 11.02 and 11.04 came after their due times; 11.03 and 11.05 never came.
        self.assertEqual(mine["on_time"], {"on_time": 0, "late": 2, "missing": 2, "expected": 4})
        uploader = grid_service.my_work(self.db, TENANT_A, CORE_ONLY, NOW, user=SimpleNamespace(id=5), manager=False)
        self.assertEqual((len(uploader["imports"]), uploader["sources"]), (1, []))
        boss = grid_service.my_work(self.db, TENANT_A, CORE_ONLY, NOW, user=person(), manager=True)
        self.assertEqual(boss["role"], "manager")
        self.assertEqual([(t["owner_name"], t["expected"]) for t in boss["team"]], [("Б.Ганзориг", 4)])
        self.assertIn("unowned", [t["kind"] for t in boss["tasks"]])
        self.assertEqual({s["key"] for s in boss["sources"]}, {"core.production", "core.fleet", "core.plant", "core.safety"})

    # ---------------- v2: first day at a new site ----------------

    def test_first_day_steps_come_from_the_site_data(self):
        from app.models.equipment import Equipment

        rows = health_service.ensure_sources(self.db, TENANT_A, CORE_ONLY)
        for row in rows:
            row.created_at = datetime(2026, 11, 10, 2, 0, tzinfo=UTC)  # switched on 11.10
        self.db.commit()
        at = datetime(2026, 11, 12, 4, 0, tzinfo=UTC)

        def steps():
            shown = setup_service.setup(self.db, TENANT_A, CORE_ONLY, at)
            return shown, {s["key"]: s for s in shown["steps"]}

        shown, step = steps()
        self.assertEqual([s["key"] for s in shown["steps"]], list(setup_service.STEPS))
        self.assertEqual((shown["started"], shown["done"], shown["complete"]), ("2026-11-10", 1, False))
        self.assertEqual(step["sources"]["facts"], {"count": 4, "modules": ["core"]})
        self.assertFalse(step["master_data"]["done"])  # no equipment yet
        self.assertEqual(step["owners"]["facts"], {"owned": 0, "total": 4})
        self.assertEqual(step["history"]["facts"], {"first_day": None})
        self.assertFalse(step["alerts"]["done"])
        self.assertEqual(step["first_week"]["facts"], {"due": "2026-11-17", "due_passed": False})

        # Past data, every unit complete, an owner with an account for each source.
        self.publish(csv("04.11.2026,1000,950,4000,3900"))
        self.db.add(Equipment(company_id=1, mine_id=1, code="HT01", equipment_class="haul_truck", model="CAT 777", is_active=True))
        owner = self.make_owner()
        for row in health_service.ensure_sources(self.db, TENANT_A, CORE_ONLY):
            row.owner_user_id, row.owner_name = owner, "Б.Ганзориг"
        self.db.commit()
        shown, step = steps()
        self.assertEqual({k for k, s in step.items() if s["done"]}, {"sources", "master_data", "owners", "history", "alerts"})
        self.assertEqual(step["history"]["facts"], {"first_day": "2026-11-04"})
        self.assertTrue(all(s["automatic"] for k, s in step.items() if k != "first_week"))

        # One email switched off: step 5 is open again.
        self.production_source().alert_enabled = False
        self.db.commit()
        shown, step = steps()
        self.assertEqual((step["alerts"]["done"], step["alerts"]["facts"]), (False, {"on": 3, "with_account": 4}))

        # Steps 2-6 can be marked by hand; the first step and unknown ones cannot.
        setup_service.mark(self.db, TENANT_A, "alerts", True, person())
        setup_service.mark(self.db, TENANT_A, "first_week", True, person())
        setup_service.mark(self.db, TENANT_A, "first_week", True, person())  # twice is fine
        shown, step = steps()
        self.assertEqual((shown["done"], shown["complete"]), (6, True))
        self.assertEqual((step["first_week"]["marked_by"], step["first_week"]["automatic"]), ("С.Бат", False))
        for bad in ("sources", "anything"):
            with self.assertRaises(HTTPException) as caught:
                setup_service.mark(self.db, TENANT_A, bad, True, person())
            self.assertEqual(caught.exception.detail["code"], "setup_step_unknown")
        setup_service.mark(self.db, TENANT_A, "first_week", False, person())
        shown, step = steps()
        self.assertEqual((shown["done"], step["first_week"]["marked_by"]), (5, None))
        # Another site has its own steps.
        other = setup_service.setup(self.db, TENANT_B, CORE_ONLY, at)
        self.assertEqual([s["key"] for s in other["steps"] if s["done"]], ["sources"])

    # ---------------- v2: upload problems (board 04b) ----------------

    @staticmethod
    def workbook(sheets: dict) -> bytes:
        import io

        from openpyxl import Workbook

        book = Workbook()
        book.remove(book.active)
        for name, rows in sheets.items():
            sheet = book.create_sheet(name)
            for row in rows:
                sheet.append(row)
        out = io.BytesIO()
        book.save(out)
        return out.getvalue()

    def test_a_file_with_several_sheets_suggests_the_dated_one_and_remembers_the_choice(self):
        header = ["report_date", "ore_plan", "ore_actual", "waste_plan", "waste_actual"]
        raw = self.workbook({
            "Summary": [["Month", "Total"], ["November", "123"]],
            "Daily": [header, ["03.11.2026", 1000, 950, 4000, 3900], ["04.11.2026", 1000, 960, 4000, 3950],
                      ["05.11.2026", 1000, 970, 4000, 3980]],
            "Notes": [["Prepared by the planning team"]],
        })
        batch = batch_service.create_batch(self.db, TENANT_A, "core.production", "mine.xlsx", raw, person())
        options = batch.options
        self.assertEqual((options["sheet"], options["ask_sheet"], options["ask_header"]), ("Daily", True, False))
        self.assertEqual([(s["name"], s["dated"]) for s in options["sheets"]], [("Summary", False), ("Daily", True), ("Notes", False)])
        self.assertEqual(batch.columns, header)
        self.assertEqual(len(batch.rows), 3)
        self.assertFalse(options["layout_confirmed"])
        # The person confirms the suggestion; the next file with the same sheets is read the same way, without asking.
        batch = batch_service.set_mapping(self.db, TENANT_A, batch, batch.mapping, {"confirm_layout": True})
        self.assertEqual((batch.options["ask_sheet"], batch.options["layout_confirmed"]), (False, True))
        batch_service.run_check(self.db, TENANT_A, batch, NOW)
        batch_service.publish(self.db, TENANT_A, batch, person(), NOW, accept_warnings=True)
        again = batch_service.create_batch(self.db, TENANT_A, "core.production", "mine2.xlsx", raw, person())
        self.assertEqual((again.options["ask_sheet"], again.options["layout_from"], again.options["remembered_from"]),
                         (False, batch.id, batch.id))
        # Choosing a sheet by name: no question; an unknown sheet is refused.
        picked = batch_service.create_batch(self.db, TENANT_A, "core.production", "mine.xlsx", raw, person(), sheet="Summary")
        self.assertEqual((picked.options["sheet"], picked.options["ask_sheet"], picked.columns), ("Summary", False, ["Month", "Total"]))
        with self.assertRaises(HTTPException) as caught:
            batch_service.create_batch(self.db, TENANT_A, "core.production", "mine.xlsx", raw, person(), sheet="Nope")
        self.assertEqual(caught.exception.detail["code"], "sheet_missing")

    def test_a_header_below_a_title_is_suggested_and_can_be_chosen(self):
        raw = ("Production report, November 2026,,,\n,,,,\n" + HEADER + "03.11.2026,1000,950,4000,3900\n").encode("utf-8")
        batch = batch_service.create_batch(self.db, TENANT_A, "core.production", "titled.csv", raw, person())
        options = batch.options
        self.assertEqual((options["header_row"], options["ask_header"], options["sheets"]), (3, True, []))
        self.assertEqual(batch.columns[:2], ["report_date", "ore_plan"])
        self.assertEqual(options["top"][0][0], "Production report")
        self.assertEqual(len(batch.rows), 1)
        chosen = batch_service.create_batch(self.db, TENANT_A, "core.production", "titled.csv", raw, person(), header_row=3)
        self.assertEqual((chosen.options["ask_header"], chosen.options["layout_confirmed"], chosen.options["top"]), (False, True, []))
        first = batch_service.create_batch(self.db, TENANT_A, "core.production", "titled.csv", raw, person(), header_row=1)
        self.assertEqual(first.columns[0], "Production report")  # the person's choice wins
        for bad in (2, 11):  # a blank row, or past the first 10
            with self.assertRaises(HTTPException) as caught:
                batch_service.create_batch(self.db, TENANT_A, "core.production", "titled.csv", raw, person(), header_row=bad)
            self.assertEqual(caught.exception.detail["code"], "header_row_invalid")
        # A normal file asks nothing.
        plain, _ = self.upload(csv("03.11.2026,1000,950,4000,3900"))
        self.assertEqual((plain.options["ask_header"], plain.options["ask_sheet"], plain.options["header_row"]), (False, False, 1))

    def test_a_file_that_looks_like_another_report_says_so(self):
        fleet = "report_date,availability,utilization\n03.11.2026,91,78\n".encode("utf-8")
        batch = batch_service.create_batch(self.db, TENANT_A, "core.production", "fleet.csv", fleet, person())
        self.assertEqual(batch.options["looks_like"], {"dataset": "core.fleet", "columns": ["availability", "utilization"]})
        right = batch_service.create_batch(self.db, TENANT_A, "core.fleet", "fleet.csv", fleet, person())
        self.assertNotIn("looks_like", right.options)
        production, _ = self.upload(csv("03.11.2026,1000,950,4000,3900"))
        self.assertNotIn("looks_like", production.options)


if __name__ == "__main__":
    unittest.main()
