"""
Data Management Phase 1: checks, publish with history, undo, data health.

Run from backend/:
    python -m unittest test_data_engine -v
"""

from __future__ import annotations

import unittest
from datetime import UTC, date, datetime, timedelta
from types import SimpleNamespace

from fastapi import HTTPException
from sqlalchemy import create_engine, event, text
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import Base
from app.models.company import CompanySettings
from app.models.data_management import DataIssue, DataRecordVersion
from app.models.mine import MineSettings
from app.services.data import batch_service, health_service
from app.services.data.datasets import DATASETS

NOW = datetime(2026, 11, 6, 4, 0, tzinfo=UTC)  # 11-06 12:00 Ulaanbaatar
TENANT_A = {"company_id": 1, "mine_id": 1, "mine_name": "Pit A", "company_name": "A"}
TENANT_B = {"company_id": 2, "mine_id": 2, "mine_name": "Pit B", "company_name": "B"}
CORE_ONLY = {"core": True, "fuel": False, "dispatch": False}
TABLES = (
    "company_settings",
    "mine_settings",
    "equipment",
    "shift_patterns",
    "public.audit_logs",
    "data_sources",
    "data_batches",
    "data_issues",
    "data_record_versions",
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
        self.assertEqual((late["status"], late["days_late"]), ("late", 31))  # November's is not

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


if __name__ == "__main__":
    unittest.main()
