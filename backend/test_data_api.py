"""
Data Management API contract and roles, end to end through FastAPI
(in-memory SQLite), plus the old Core Upload endpoints on the new engine.

Run from backend/:
    python -m unittest test_data_api -v
"""

from __future__ import annotations

import os
import unittest
from types import SimpleNamespace
from unittest.mock import patch

for key, value in {"DB_USER": "test", "DB_PASSWORD": "test", "DB_HOST": "localhost", "DB_NAME": "test"}.items():
    os.environ.setdefault(key, value)

from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import create_engine, event, text  # noqa: E402
from sqlalchemy.orm import sessionmaker  # noqa: E402
from sqlalchemy.pool import StaticPool  # noqa: E402

from app.auth.dependencies import get_current_user  # noqa: E402
from app.database import Base, get_db  # noqa: E402
from app.main import app  # noqa: E402
from app.models.auth_company import Company  # noqa: E402
from app.models.company import CompanySettings  # noqa: E402
from app.models.mine import MineSettings  # noqa: E402
from app.services.module_license_service import suspend_module  # noqa: E402

TENANTS = {
    1: {"company_id": 1, "mine_id": 1, "company_name": "Company A", "mine_name": "Pit A"},
    2: {"company_id": 2, "mine_id": 2, "company_name": "Company B", "mine_name": "Pit B"},
}
TABLES = (
    "public.companies",
    "public.users",
    "public.audit_logs",
    "company_settings",
    "mine_settings",
    "mine_modules",
    "equipment",
    "shift_patterns",
    "data_sources",
    "data_batches",
    "data_issues",
    "data_record_versions",
    "data_email_log",
    "data_setup_steps",
)
DAILY = {
    "production_daily": "ore_plan NUMERIC, ore_actual NUMERIC, waste_plan NUMERIC, waste_actual NUMERIC",
    "fleet_daily": "availability NUMERIC, utilization NUMERIC",
    "plant_daily": "throughput_plan NUMERIC, throughput_actual NUMERIC, recovery NUMERIC",
    "safety_daily": "incidents INTEGER, near_misses INTEGER, critical_risks INTEGER, safety_score NUMERIC",
}
HEADER = "report_date,ore_plan,ore_actual,waste_plan,waste_actual\n"


def make_user(role: str, user_id: int, company_id: int = 1, name: str = "User"):
    return SimpleNamespace(id=user_id, company_id=company_id, role=role, full_name=name,
                           email=f"user{user_id}@example.test", is_active=True)


def production(*lines: str) -> bytes:
    return (HEADER + "\n".join(lines) + "\n").encode("utf-8")


class DataApiTests(unittest.TestCase):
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
            # Site B has Core switched off (a Dispatch- or Data-only customer).
            suspend_module(db, 2, 2, "core")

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
            patch("app.services.tenant_service.resolve_authenticated_tenant", side_effect=tenant_for),
            patch("app.services.module_license_service.resolve_authenticated_tenant", side_effect=tenant_for),
            patch("app.routers.upload.resolve_authenticated_tenant", side_effect=tenant_for),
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

    def new_import(self, raw: bytes, dataset="core.production", name="production.csv"):
        return self.client.post("/api/data/imports", data={"dataset": dataset}, files={"file": (name, raw, "text/csv")})

    def test_wizard_publish_history_and_undo(self):
        client = self.client
        self.as_user("Superintendent", 11, name="С.Бат")
        created = self.new_import(production("01.11.2026,1000,950,4000,3900", "02.11.2026,1000,980,4000,4100"))
        self.assertEqual(created.status_code, 201, created.text)
        batch = created.json()
        self.assertEqual(batch["mapping"], {"report_date": 0, "ore_plan": 1, "ore_actual": 2, "waste_plan": 3, "waste_actual": 4})
        self.assertEqual(len(batch["preview"]), 2)

        checked = client.post(f"/api/data/imports/{batch['id']}/check").json()
        self.assertEqual((checked["status"], checked["summary"]["new_days"], checked["summary"]["errors"]), ("checked", 2, 0))
        published = client.post(f"/api/data/imports/{batch['id']}/publish", json={})
        self.assertEqual(published.status_code, 200, published.text)
        self.assertEqual(published.json()["result"], {"inserted": 2, "updated": 0, "unchanged": 0})

        # A second file changes a published day: a warning to accept.
        second = self.new_import(production("02.11.2026,1000,990,4000,4100")).json()
        refused = client.post(f"/api/data/imports/{second['id']}/publish", json={})
        self.assertEqual((refused.status_code, refused.json()["detail"]["code"]), (409, "warnings_not_accepted"))
        warning = next(i for i in client.get(f"/api/data/imports/{second['id']}").json()["issues"] if i["rule"] == "replaces_published")
        self.assertEqual((warning["params"]["old"]["ore_actual"], warning["params"]["new"]["ore_actual"]), (980.0, 990.0))
        accepted = client.post(f"/api/data/imports/{second['id']}/publish", json={"accept_warnings": True})
        self.assertEqual(accepted.json()["result"]["updated"], 1)

        changes = client.get("/api/data/history", params={"dataset": "core.production"}).json()
        self.assertEqual([c["action"] for c in changes], ["updated", "created", "created"])
        self.assertEqual(changes[0]["changed_by_name"], "С.Бат")

        # Undo is for Mine Managers and above.
        self.assertEqual(client.post(f"/api/data/imports/{second['id']}/undo").status_code, 403)
        self.as_user("Mine Manager", 12, name="Э.Дорж")
        undone = client.post(f"/api/data/imports/{second['id']}/undo")
        self.assertEqual(undone.status_code, 200, undone.text)
        self.assertEqual(undone.json()["result"], {"restored": 1, "removed": 0})
        value = self.engine.connect().execute(text("SELECT ore_actual FROM public.production_daily WHERE report_date = '2026-11-02'")).scalar()
        self.assertEqual(float(value), 980.0)
        self.assertEqual([b["status"] for b in client.get("/api/data/imports").json()][:2], ["undone", "published"])

    def test_errors_issues_sources_and_reference_data(self):
        client = self.client
        self.as_user("Administrator", 1)
        broken = self.new_import(production("01.10.2026,1000,abc,4000,3900")).json()
        checked = client.post(f"/api/data/imports/{broken['id']}/check").json()
        self.assertEqual(checked["summary"]["errors"], 1)
        refused = client.post(f"/api/data/imports/{broken['id']}/publish", json={"accept_warnings": True})
        self.assertEqual((refused.status_code, refused.json()["detail"]["code"]), (422, "has_errors"))
        issue = client.get("/api/data/issues").json()[0]
        self.assertEqual((issue["rule"], issue["row_number"], issue["field"]), ("bad_number", 2, "ore_actual"))
        self.assertEqual(client.patch(f"/api/data/issues/{issue['id']}", json={"status": "ignored"}).status_code, 409)
        noted = client.patch(f"/api/data/issues/{issue['id']}", json={"owner_name": "Б.Болд", "note": "Re-send"}).json()
        self.assertEqual(noted["owner_name"], "Б.Болд")
        overview = client.get("/api/data/overview", params={"month": "2026-10"}).json()
        self.assertEqual((overview["issues"]["errors"], overview["issues"]["waiting_imports"]), (1, 1))
        self.assertEqual([q["dataset"] for q in overview["quality"]], ["core.production", "core.fleet", "core.plant", "core.safety"])

        sources = client.get("/api/data/sources").json()
        self.assertEqual([s["key"] for s in sources], ["core.production", "core.fleet", "core.plant", "core.safety"])
        updated = client.patch(f"/api/data/sources/{sources[0]['id']}", json={"owner_name": "Уурхайн инженер"})
        self.assertEqual(updated.json()["owner_name"], "Уурхайн инженер")
        self.as_user("Superintendent", 13)
        self.assertEqual(client.patch(f"/api/data/sources/{sources[0]['id']}", json={"owner_name": "x"}).status_code, 403)

        self.assertEqual(client.get("/api/data/master-data").json()["equipment"]["active"], 0)
        keys = [k["key"] for k in client.get("/api/data/kpis").json()]
        self.assertIn("ore_attainment", keys)
        self.assertNotIn("fuel_rate", keys)  # Fuel is not switched on here
        template = client.get("/api/data/templates/core.fleet.xlsx")
        self.assertEqual(template.status_code, 200)
        self.assertTrue(template.headers["content-type"].startswith("application/vnd.openxmlformats"))

    def test_the_old_upload_page_keeps_working_with_history(self):
        client = self.client
        self.as_user("Superintendent", 14, name="Upload user")
        ok = client.post("/upload/plant", files={"file": ("plant.csv", b"report_date,throughput_plan,throughput_actual,recovery\n2026-11-01,500,480,91.5\n", "text/csv")})
        self.assertEqual(ok.status_code, 200, ok.text)
        body = ok.json()
        self.assertEqual((body["processed_rows"], body["inserted_rows"], body["updated_rows"], body["mine_name"]), (1, 1, 0, "Pit A"))
        self.assertEqual(body["filename"], "plant_plant.csv")
        bad = client.post("/upload/plant", files={"file": ("plant.csv", b"report_date,throughput_plan,throughput_actual,recovery\n2026-11-02,500,480,140\n", "text/csv")})
        self.assertEqual(bad.status_code, 400)
        self.assertIn("recovery: out of range", bad.json()["detail"]["message"])
        history = client.get("/upload/history").json()
        self.assertEqual({h["status"] for h in history}, {"Success", "Failed"})
        imports = client.get("/api/data/imports", params={"dataset": "core.plant"}).json()
        self.assertEqual({(i["channel"], i["status"]) for i in imports}, {("upload", "published"), ("upload", "checked")})

    def test_roles_and_sites(self):
        client = self.client
        self.as_user("Viewer", 21)
        self.assertEqual(client.get("/api/data/overview").status_code, 403)
        self.as_user("Fuel Attendant", 22)
        self.assertEqual(client.get("/api/data/imports").status_code, 403)

        self.as_user("Administrator", 1)
        mine = self.new_import(production("03.11.2026,1000,950,4000,3900")).json()
        self.as_user("Administrator", 31, company_id=2)
        self.assertEqual(client.get(f"/api/data/imports/{mine['id']}").status_code, 404)
        # Core is off at site B: Data Management still opens, without Core's reports.
        self.assertEqual(client.get("/api/data/datasets").json(), [])
        self.assertEqual(self.new_import(production("03.11.2026,1000,950,4000,3900")).status_code, 404)
        self.assertEqual(client.get("/api/data/overview").status_code, 200)
        self.assertEqual(client.get("/api/data/sources").json(), [])

    def test_people_and_due_settings(self):
        client = self.client
        with self.Session() as db:
            from app.models.user import User
            if db.get(User, 41) is None:
                db.add_all([
                    User(id=41, company_id=1, full_name="Б.Ганзориг", email="g@example.test", hashed_password="x", role="Superintendent", is_active=True),
                    User(id=42, company_id=1, full_name="Viewer V", email="v@example.test", hashed_password="x", role="Viewer", is_active=True),
                    User(id=43, company_id=2, full_name="Other site", email="o@example.test", hashed_password="x", role="Mine Manager", is_active=True),
                ])
                db.commit()
        self.as_user("Superintendent", 41)
        self.assertEqual(client.get("/api/data/people").status_code, 403)
        self.assertEqual(client.get("/api/data/email-log").status_code, 403)
        self.as_user("Mine Manager", 12)
        people = client.get("/api/data/people").json()
        self.assertIn({"id": 41, "name": "Б.Ганзориг", "role": "superintendent", "has_email": True}, people)
        self.assertNotIn(42, [p["id"] for p in people])  # viewers cannot own a source
        self.assertNotIn(43, [p["id"] for p in people])  # another site's people
        source = next(s for s in client.get("/api/data/sources").json() if s["key"] == "core.production")
        self.assertEqual((source["due_time"], source["due_day"], source["alert_enabled"]), ("10:00", 5, True))
        bad = client.patch(f"/api/data/sources/{source['id']}", json={"due_time": "7am"})
        self.assertEqual((bad.status_code, bad.json()["detail"]["code"]), (422, "due_time_invalid"))
        saved = client.patch(f"/api/data/sources/{source['id']}", json={"owner_user_id": 41, "owner_name": "Б.Ганзориг",
                                                                       "due_time": "09:00", "alert_enabled": False})
        self.assertEqual(saved.status_code, 200, saved.text)
        self.assertEqual((saved.json()["due_time"], saved.json()["alert_enabled"], saved.json()["owner_user_id"]), ("09:00", False, 41))
        self.assertEqual(client.get("/api/data/email-log").json(), [])

    def test_grid_and_to_do_routes(self):
        client = self.client
        self.as_user("Viewer", 21)
        self.assertEqual(client.get("/api/data/grid").status_code, 403)
        self.assertEqual(client.get("/api/data/todo").status_code, 403)
        self.as_user("Superintendent", 41)
        shown = client.get("/api/data/grid", params={"month": "2026-11"})
        self.assertEqual(shown.status_code, 200, shown.text)
        self.assertEqual((shown.json()["first"], shown.json()["last"]), ("2026-11-01", "2026-11-30"))
        self.assertEqual(len(client.get("/api/data/grid", params={"last": 14}).json()["days"]), 14)
        self.assertEqual(client.get("/api/data/grid", params={"last": 3}).status_code, 422)
        self.assertNotIn("unowned", [i["kind"] for i in client.get("/api/data/todo").json()])  # owners are set by managers
        self.assertEqual(client.get("/api/data/todo", params={"scope": "mine"}).status_code, 200)
        self.as_user("Mine Manager", 12)
        client.get("/api/data/sources")
        self.assertIn("unowned", [i["kind"] for i in client.get("/api/data/todo").json()])
        self.assertEqual(client.get("/api/data/my-work").json()["role"], "manager")
        self.as_user("Superintendent", 41)
        self.assertEqual(client.get("/api/data/my-work").json()["role"], "super")
        self.as_user("Viewer", 21)
        self.assertEqual(client.get("/api/data/my-work").status_code, 403)

    def test_setup_steps_route(self):
        client = self.client
        self.as_user("Viewer", 21)
        self.assertEqual(client.get("/api/data/setup").status_code, 403)
        self.as_user("Superintendent", 41)
        shown = client.get("/api/data/setup")
        self.assertEqual(shown.status_code, 200, shown.text)
        self.assertEqual([s["n"] for s in shown.json()["steps"]], [1, 2, 3, 4, 5, 6])
        self.assertEqual(client.put("/api/data/setup/history", json={"done": True}).status_code, 403)
        self.as_user("Mine Manager", 12, name="М.Сарнай")
        marked = client.put("/api/data/setup/history", json={"done": True})
        self.assertEqual(marked.status_code, 200, marked.text)
        history = next(s for s in marked.json()["steps"] if s["key"] == "history")
        self.assertEqual((history["done"], history["marked_by"]), (True, "М.Сарнай"))
        self.assertEqual(client.put("/api/data/setup/sources", json={"done": True}).json()["detail"]["code"], "setup_step_unknown")
        self.as_user("Administrator", 31, company_id=2)
        other = next(s for s in client.get("/api/data/setup").json()["steps"] if s["key"] == "history")
        self.assertIsNone(other["marked_by"])  # site B never sees site A's marks
        self.as_user("Mine Manager", 12)
        cleared = client.put("/api/data/setup/history", json={"done": False}).json()
        self.assertIsNone(next(s for s in cleared["steps"] if s["key"] == "history")["marked_by"])

    def test_upload_with_a_chosen_header_row(self):
        self.as_user("Superintendent", 41)
        raw = ("Production report,,,,\n" + HEADER + "03.11.2026,1000,950,4000,3900\n").encode("utf-8")
        asked = self.new_import(raw, name="titled.csv")
        self.assertEqual(asked.status_code, 201, asked.text)
        self.assertEqual((asked.json()["options"]["header_row"], asked.json()["options"]["ask_header"]), (2, True))
        chosen = self.client.post("/api/data/imports", data={"dataset": "core.production", "header_row": "2"},
                                  files={"file": ("titled.csv", raw, "text/csv")})
        self.assertEqual(chosen.status_code, 201, chosen.text)
        self.assertEqual(chosen.json()["options"]["ask_header"], False)
        bad = self.client.post("/api/data/imports", data={"dataset": "core.production", "header_row": "11"},
                               files={"file": ("titled.csv", raw, "text/csv")})
        self.assertEqual((bad.status_code, bad.json()["detail"]["code"]), (422, "header_row_invalid"))
        confirmed = self.client.put(f"/api/data/imports/{asked.json()['id']}/mapping",
                                    json={"mapping": asked.json()["mapping"], "options": {"confirm_layout": True}})
        self.assertEqual(confirmed.json()["options"]["ask_header"], False)
        for batch_id in (asked.json()["id"], chosen.json()["id"]):
            self.client.post(f"/api/data/imports/{batch_id}/discard")


if __name__ == "__main__":
    unittest.main()
