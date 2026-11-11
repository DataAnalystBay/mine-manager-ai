"""
Fuel Management API contract, end to end through FastAPI routes,
dependencies and response models (in-memory SQLite).

Run from backend/:
    python -m unittest test_fuel_api -v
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

from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import create_engine, event  # noqa: E402
from sqlalchemy.orm import sessionmaker  # noqa: E402
from sqlalchemy.pool import StaticPool  # noqa: E402

from app.auth.dependencies import get_current_user  # noqa: E402
from app.database import Base, get_db  # noqa: E402
from app.main import app  # noqa: E402
from app.models.auth_company import Company  # noqa: E402
from app.models.company import CompanySettings  # noqa: E402
from app.models.mine import MineSettings  # noqa: E402
from app.services.module_license_service import enable_module  # noqa: E402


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
    "fuel_tanks",
    "fuel_tank_calibrations",
    "fuel_prices",
    "fuel_settings",
    "fuel_transactions",
    "fuel_telematics_readings",
    "fuel_feed_keys",
    "fuel_feed_events",
    "fuel_connectors",
    "fuel_transaction_revisions",
    "fuel_tank_dips",
    "fuel_shift_closes",
    "fuel_import_batches",
    "fuel_import_aliases",
    "fuel_anomalies",
    "fuel_monthly_plans",
    "fuel_actions",
    "fuel_email_log",
    "executive_actions",
)


def make_user(role: str, user_id: int, company_id: int = 1, name: str = "User"):
    return SimpleNamespace(
        id=user_id,
        company_id=company_id,
        role=role,
        full_name=name,
        email=f"user{user_id}@example.test",
        is_active=True,
    )


class FuelApiContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.engine = create_engine(
            "sqlite://",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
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
                Company(id=2, company_name="Company B", mine_name="Pit B", is_active=True),
                CompanySettings(id=1, company_name="Company A"),
                CompanySettings(id=2, company_name="Company B"),
                MineSettings(id=1, company_id=1, mine_name="Pit A"),
                MineSettings(id=2, company_id=2, mine_name="Pit B"),
            ])
            db.commit()
            enable_module(db, 1, 1, "fuel")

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
            patch("app.services.module_license_service.resolve_authenticated_tenant", side_effect=tenant_for),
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

    def as_user(self, role, user_id, company_id=1, name="User"):
        self.current["user"] = make_user(role, user_id, company_id, name)

    def test_full_phase1_flow(self):
        client = self.client

        # --- setup as administrator --------------------------------
        self.as_user("Administrator", 1, name="Admin")
        self.assertEqual(client.get("/api/modules").json(), {"core": True, "fuel": True, "dispatch": False})

        truck = client.post("/api/equipment", json={
            "code": "mt86-04", "model": "MT86", "equipment_class": "haul_truck",
            "fuel_tank_l": 450, "baseline_lph": 32, "baseline_source": "manufacturer",
        })
        self.assertEqual(truck.status_code, 201, truck.text)
        truck_id = truck.json()["id"]
        self.assertEqual(truck.json()["code"], "MT86-04")

        tank = client.post("/api/fuel/tanks", json={"code": "Сав-01", "kind": "storage", "capacity_l": 60000})
        self.assertEqual(tank.status_code, 201, tank.text)
        tank_id = tank.json()["id"]

        chart = client.post(
            f"/api/fuel/tanks/{tank_id}/calibration",
            files={"file": ("chart.csv", "cm,litres\n0,0\n100,20000\n300,60000\n", "text/csv")},
        )
        self.assertEqual(chart.status_code, 201, chart.text)
        self.assertEqual(chart.json()["version"], 1)

        price = client.post("/api/fuel/prices", json={"price_per_l": 3150, "effective_from": "2026-01-01"})
        self.assertEqual(price.status_code, 201, price.text)

        settings = client.put("/api/fuel/settings", json={"duplicate_window_min": 15})
        self.assertEqual(settings.status_code, 200, settings.text)
        self.assertEqual(settings.json()["duplicate_window_min"], 15)

        tanks = client.get("/api/fuel/tanks").json()
        self.assertEqual(tanks[0]["chart_version"], 1)

        # --- attendant records on the phone ------------------------
        self.as_user("Fuel Attendant", 7, name="Д.Ганаа")
        self.assertEqual(client.post("/api/fuel/tanks", json={"code": "X", "capacity_l": 1}).status_code, 403)

        blocked = client.post("/api/fuel/transactions/check", json={
            "equipment_id": truck_id, "tank_id": tank_id, "litres": 520, "hour_meter": 6400,
        })
        self.assertEqual(blocked.status_code, 200, blocked.text)
        self.assertTrue(blocked.json()["blocked"])
        self.assertEqual(blocked.json()["block_code"], "over_tank_capacity")

        refused = client.post("/api/fuel/transactions", json={
            "equipment_id": truck_id, "tank_id": tank_id, "litres": 520, "hour_meter": 6400, "source": "phone",
        })
        self.assertEqual(refused.status_code, 422)
        self.assertEqual(refused.json()["detail"]["code"], "over_tank_capacity")

        first = client.post("/api/fuel/transactions", json={
            "equipment_id": truck_id, "tank_id": tank_id, "litres": 390, "hour_meter": 6388.2,
            "occurred_at": "2026-11-09T22:10:00", "source": "phone",
        })
        self.assertEqual(first.status_code, 201, first.text)

        second = client.post("/api/fuel/transactions", json={
            "equipment_id": truck_id, "tank_id": tank_id, "litres": 405, "hour_meter": 6399.6,
            "occurred_at": "2026-11-10T09:34:00", "source": "phone",
        })
        self.assertEqual(second.status_code, 201, second.text)
        body = second.json()
        self.assertEqual(body["check"]["rate_since_last"], 35.5)
        self.assertEqual(body["transaction"]["attendant_name"], "Д.Ганаа")
        self.assertEqual(body["transaction"]["meter_since_last"], 11.4)
        fill_id = body["transaction"]["id"]

        dip_preview = client.post("/api/fuel/dips/preview", json={"tank_id": tank_id, "dip_cm": 190.5})
        self.assertEqual(dip_preview.status_code, 200, dip_preview.text)
        self.assertEqual(dip_preview.json()["litres"], 38100.0)

        dip = client.post("/api/fuel/dips", json={"tank_id": tank_id, "dip_cm": 190.5, "source": "phone"})
        self.assertEqual(dip.status_code, 201, dip.text)

        self.assertEqual(client.patch(f"/api/fuel/transactions/{fill_id}", json={"reason": "test", "litres": 400}).status_code, 403)

        # --- supervisor reviews --------------------------------------
        self.as_user("Superintendent", 9, name="С.Бат")
        listing = client.get("/api/fuel/transactions", params={"page_size": 10})
        self.assertEqual(listing.status_code, 200, listing.text)
        self.assertEqual(listing.json()["total"], 2)
        self.assertEqual(listing.json()["summary"]["litres"], 795.0)
        self.assertEqual(listing.json()["summary"]["cost"], 795 * 3150)

        corrected = client.patch(
            f"/api/fuel/transactions/{fill_id}",
            json={"reason": "Бичих алдаа, насосны зурагтай тулгасан", "litres": 400},
        )
        self.assertEqual(corrected.status_code, 200, corrected.text)
        self.assertEqual(corrected.json()["status"], "corrected")

        history = client.get(f"/api/fuel/transactions/{fill_id}/history").json()
        self.assertEqual([entry["kind"] for entry in history], ["corrected", "created"])
        self.assertEqual(history[0]["changes"]["litres"], {"from": 405.0, "to": 400.0})

        progress = client.get("/api/fuel/setup-progress")
        self.assertEqual(progress.status_code, 200, progress.text)
        steps = {step["key"]: step for step in progress.json()["steps"]}
        self.assertTrue(steps["tanks_and_charts"]["done"])
        self.assertTrue(steps["first_dips"]["done"])

        # --- the attendant's own day ---------------------------------
        self.as_user("Fuel Attendant", 7, name="Д.Ганаа")
        today = client.get("/api/fuel/today")
        self.assertEqual(today.status_code, 200, today.text)

    def test_phase2_stock_delivery_shift_and_import(self):
        client = self.client
        self.as_user("Administrator", 1, name="Admin")
        truck = client.post("/api/equipment", json={"code": "LG-07", "equipment_class": "loader", "fuel_tank_l": 250}).json()
        tank = client.post("/api/fuel/tanks", json={"code": "Сав-09", "capacity_l": 20000}).json()
        other = client.post("/api/fuel/tanks", json={"code": "FT-09", "kind": "bowser", "capacity_l": 8000}).json()
        for tank_id in (tank["id"], other["id"]):
            client.post(
                f"/api/fuel/tanks/{tank_id}/calibration",
                files={"file": ("c.csv", "cm,litres\n0,0\n200,20000\n", "text/csv")},
            )

        # Attendant: delivery, transfer, fills, closing dip, close the shift
        self.as_user("Fuel Attendant", 31, name="Б.Энх")
        preview = client.post("/api/fuel/deliveries/preview", json={
            "tank_id": tank["id"], "before_cm": 20, "after_cm": 120, "invoiced_l": 10000,
        })
        self.assertEqual(preview.status_code, 200, preview.text)
        self.assertEqual(preview.json()["received"], 10000.0)
        self.assertTrue(preview.json()["within_tolerance"])

        delivery = client.post("/api/fuel/deliveries", json={
            "tank_id": tank["id"], "before_cm": 20, "after_cm": 120, "invoiced_l": 10000,
            "supplier": "Нийлүүлэгч А", "reference": "INV-9", "confirmed": True,
        })
        self.assertEqual(delivery.status_code, 201, delivery.text)
        self.assertEqual(delivery.json()["difference"], 0.0)

        transfer = client.post("/api/fuel/transfers", json={"from_tank_id": tank["id"], "to_tank_id": other["id"], "litres": 1000})
        self.assertEqual(transfer.status_code, 201, transfer.text)
        self.assertEqual(transfer.json()["dest_tank_code"], "FT-09")

        fill = client.post("/api/fuel/transactions", json={
            "equipment_id": truck["id"], "tank_id": tank["id"], "litres": 200, "hour_meter": 100, "source": "phone",
        })
        self.assertEqual(fill.status_code, 201, fill.text)

        shift = client.get("/api/fuel/shift/current").json()
        self.assertFalse(shift["can_close"])
        self.assertEqual(client.post("/api/fuel/shift/close", json={}).status_code, 422)

        self.assertEqual(client.post("/api/fuel/dips", json={"tank_id": tank["id"], "dip_cm": 108, "source": "phone"}).status_code, 201)
        shift = client.get("/api/fuel/shift/current").json()
        self.assertTrue(shift["can_close"], shift)
        line = shift["lines"][0]
        # Opening = the dip after the delivery (12,000 L); then 1,000 L transferred out and a 200 L fill.
        self.assertEqual(line["expected"], 10800.0)
        self.assertEqual(line["variance"], 0.0)
        closed = client.post("/api/fuel/shift/close", json={"lines": [{"tank_id": tank["id"], "totalizer_start": 100, "totalizer_end": 300}]})
        self.assertEqual(closed.status_code, 201, closed.text)
        self.assertEqual(closed.json()["lines"][0]["totalizer_litres"], 200.0)

        self.assertEqual(client.post("/api/fuel/imports", data={"dataset": "fills"},
                                     files={"file": ("f.csv", "a;b\n1;2\n", "text/csv")}).status_code, 403)

        # Supervisor: reconciliation, delivery list, import, data quality
        self.as_user("Superintendent", 32, name="С.Бат")
        summary = client.get("/api/fuel/stock/summary")
        self.assertEqual(summary.status_code, 200, summary.text)
        self.assertGreaterEqual(summary.json()["tanks_total"], 2)
        recon = client.get(f"/api/fuel/tanks/{tank['id']}/reconciliation/history", params={"days": 3})
        self.assertEqual(recon.status_code, 200, recon.text)
        self.assertEqual(len(recon.json()), 3)
        deliveries = client.get("/api/fuel/deliveries").json()
        self.assertEqual(deliveries[0]["reference"], "INV-9")
        self.assertEqual(client.get("/api/fuel/shift/closes").json()[0]["attendant_name"], "Б.Энх")

        csv_text = "Огноо;Цаг;Техник;Литр;Мото цаг;Сав\n01.11.2026;08:00;LG 7;150;50;Сав-09\n"
        upload = client.post("/api/fuel/imports", data={"dataset": "fills"},
                             files={"file": ("history.csv", csv_text.encode("utf-8"), "text/csv")})
        self.assertEqual(upload.status_code, 201, upload.text)
        batch = upload.json()
        self.assertEqual(batch["mapping"]["equipment"], 2)
        self.assertEqual(batch["summary"]["unknown"]["equipment"][0]["suggestion"]["code"], "LG-07")

        matched = client.post(f"/api/fuel/imports/{batch['id']}/aliases",
                              json={"matches": [{"kind": "equipment", "value": "LG 7", "target_id": truck["id"]}]})
        self.assertEqual(matched.json()["summary"]["ready"], 1, matched.text)
        committed = client.post(f"/api/fuel/imports/{batch['id']}/commit")
        self.assertEqual(committed.status_code, 200, committed.text)
        self.assertEqual(committed.json()["summary"]["imported"], 1)
        self.assertEqual(client.get("/api/fuel/imports").json()[0]["status"], "imported")
        undone = client.post(f"/api/fuel/imports/{batch['id']}/undo")
        self.assertEqual(undone.json()["voided"], 1)

        quality = client.get("/api/fuel/data-quality", params={"month": "2026-11"})
        self.assertEqual(quality.status_code, 200, quality.text)
        template = client.get("/api/fuel/imports/templates/fills")
        self.assertEqual(template.status_code, 200)
        self.assertTrue(template.content.startswith(b"PK"))

        flagged = client.get("/api/fuel/transactions", params={"flag": "possible_duplicate"})
        self.assertEqual(flagged.status_code, 200, flagged.text)
        self.assertEqual(client.get("/api/fuel/transactions", params={"flag": "bogus"}).status_code, 422)

    def test_phase3_consumption_anomalies_overview_and_plan(self):
        from datetime import datetime, timedelta, timezone

        from app.models.fuel import FuelTransaction
        from app.services.fuel import anomaly_service

        anomaly_service._LAST_RUN.clear()
        client = self.client
        self.as_user("Administrator", 1, name="Admin")
        truck = client.post("/api/equipment", json={
            "code": "MT77-01", "equipment_class": "haul_truck", "fuel_tank_l": 450,
            "baseline_lph": 32, "baseline_source": "manual", "baseline_reason": "Manufacturer figure",
        }).json()
        tank = client.post("/api/fuel/tanks", json={"code": "Сав-77", "capacity_l": 30000}).json()

        # Baseline changes need a reason, kept in the audit log.
        refused = client.patch(f"/api/equipment/{truck['id']}", json={"baseline_lph": 33})
        self.assertEqual(refused.status_code, 422, refused.text)
        self.assertEqual(refused.json()["detail"]["code"], "baseline_reason_required")
        self.assertEqual(client.patch(f"/api/equipment/{truck['id']}", json={"baseline_lph": 32, "baseline_reason": "Back to manufacturer"}).status_code, 200)

        # Monthly plan: administrators set it, supervisors read it.
        today = (datetime.now(timezone.utc) + timedelta(hours=8)).date()
        month = today.isoformat()[:7]
        plan = client.put(f"/api/fuel/plans/{month}", json={"litres": 66000})
        self.assertEqual(plan.status_code, 200, plan.text)
        self.assertEqual(plan.json()["litres"], 66000.0)

        # Two normal days, then five days at 43 L/h against a 32 L/h baseline.
        with self.Session() as db:
            for index, offset in enumerate(range(8, 1, -1)):
                day = today - timedelta(days=offset)
                at = datetime(day.year, day.month, day.day, 0, 0, tzinfo=timezone.utc)  # 08:00 local
                db.add(FuelTransaction(company_id=1, mine_id=1, txn_type="fill", occurred_at=at, equipment_id=truck["id"],
                                       tank_id=tank["id"], litres=320 if index < 2 else 430, hour_meter=5000 + index * 10,
                                       status="validated", flags=[], source="excel", attendant_user_id=40 + index % 2))
            db.commit()

        self.as_user("Superintendent", 41, name="С.Бат")
        self.assertEqual(client.put(f"/api/fuel/plans/{month}", json={"litres": 1}).status_code, 403)
        self.assertEqual(client.get("/api/fuel/plans").json()[0]["litres"], 66000.0)

        cons = client.get("/api/fuel/consumption", params={"from": (today - timedelta(days=6)).isoformat(), "to": today.isoformat()})
        self.assertEqual(cons.status_code, 200, cons.text)
        unit = next(u for u in cons.json()["units"] if u["code"] == "MT77-01")
        self.assertEqual(unit["rate"], 43.0)
        self.assertEqual(unit["vs_baseline_pct"], 34.4)
        self.assertEqual(unit["flag"], "case")
        self.assertEqual(client.get("/api/fuel/consumption", params={"from": "2026-01-01", "to": "2026-12-31"}).status_code, 422)

        listed = client.get("/api/fuel/anomalies", params={"status": "active", "kind": "lph_above_baseline"})
        self.assertEqual(listed.status_code, 200, listed.text)
        case = next(a for a in listed.json()["items"] if a["subject_code"] == "MT77-01")
        self.assertEqual(case["severity"], "high")
        self.assertFalse(listed.json()["can_restrict"])

        detail = client.get(f"/api/fuel/anomalies/{case['id']}")
        self.assertEqual(detail.status_code, 200, detail.text)
        self.assertEqual(detail.json()["explanation"]["causes"][0]["code"], "engine_fault")
        self.assertEqual(len(detail.json()["records"]), 5)
        record = detail.json()["records"][0]

        self.assertEqual(client.post(f"/api/fuel/anomalies/{case['id']}/investigate").json()["status"], "investigating")
        restricted = client.post(f"/api/fuel/anomalies/{case['id']}/close", json={
            "kind": "explained", "reason": "engine_fault_fixed", "evidence_refs": [{"type": "transaction", "id": record["id"]}],
            "visibility": "restricted",
        })
        self.assertEqual(restricted.status_code, 403, restricted.text)
        closed = client.post(f"/api/fuel/anomalies/{case['id']}/close", json={
            "kind": "explained", "reason": "engine_fault_fixed", "note": "Форсунк сольсон",
            "evidence_refs": [{"type": "transaction", "id": record["id"]}],
        })
        self.assertEqual(closed.status_code, 200, closed.text)
        self.assertEqual((closed.json()["status"], closed.json()["close_kind"]), ("closed", "explained"))

        overview = client.get("/api/fuel/overview")
        self.assertEqual(overview.status_code, 200, overview.text)
        body = overview.json()
        self.assertEqual(body["plan"]["litres"], 66000.0)
        self.assertIn("counts", body["anomalies"])
        self.assertEqual(body["savings"], {"count": 0, "cost": 0, "litres": 0})  # Phase 4: verified savings
        self.assertIn("overdue", body["actions"])

        # Viewers see the Overview but not the anomaly list; attendants use the phone.
        self.as_user("Viewer", 42)
        self.assertEqual(client.get("/api/fuel/overview").status_code, 200)
        self.assertEqual(client.get("/api/fuel/anomalies").status_code, 403)
        self.as_user("Fuel Attendant", 43)
        self.assertEqual(client.get("/api/fuel/overview").status_code, 403)
        self.assertEqual(client.get("/api/fuel/consumption").status_code, 403)

    def test_phase4_actions_reports_and_email(self):
        client = self.client
        self.as_user("Superintendent", 51, name="С.Бат")
        created = client.post("/api/fuel/actions", json={
            "title": "Check unit numbers on 7 fills", "owner_name": "С.Бат", "owner_team": "Түлшний ахлах", "due_date": "2026-01-01",
        })
        self.assertEqual(created.status_code, 201, created.text)
        action = created.json()
        self.assertEqual((action["status"], action["savings_type"]), ("assigned", "none"))

        board = client.get("/api/fuel/actions").json()
        self.assertTrue(any(item["id"] == action["id"] and item["overdue"] for item in board["items"]))
        self.assertGreaterEqual(board["summary"]["overdue"], 1)
        self.assertFalse(board["can_verify"])

        refused = client.patch(f"/api/fuel/actions/{action['id']}", json={"status": "verified"})
        self.assertEqual(refused.status_code, 422)
        today = client.get("/api/fuel/overview").json()["today"]
        done = client.patch(f"/api/fuel/actions/{action['id']}", json={"done_on": today})
        self.assertEqual(done.json()["status"], "measuring", done.text)
        self.assertEqual(client.post(f"/api/fuel/actions/{action['id']}/verify", json={}).status_code, 403)

        self.as_user("Viewer", 52)
        self.assertEqual(client.get("/api/fuel/actions").status_code, 200)
        self.assertEqual(client.post("/api/fuel/actions", json={"title": "x"}).status_code, 403)
        pdf = client.get("/api/fuel/reports/monthly.pdf")
        self.assertEqual(pdf.status_code, 200, pdf.text)
        self.assertEqual(pdf.headers["content-type"], "application/pdf")
        self.assertTrue(pdf.content.startswith(b"%PDF"))
        self.assertEqual(client.get("/api/fuel/reports/morning-preview").status_code, 403)

        self.as_user("Mine Manager", 53, name="Э.Дорж")
        verified = client.post(f"/api/fuel/actions/{action['id']}/verify", json={"note": "Шалгасан"})
        self.assertEqual(verified.status_code, 200, verified.text)
        self.assertEqual((verified.json()["status"], verified.json()["verified_by_name"]), ("verified", "Э.Дорж"))
        preview = client.get("/api/fuel/reports/morning-preview")
        self.assertEqual(preview.status_code, 200, preview.text)
        self.assertTrue(preview.json()["subject"].startswith("Түлш · "))
        self.assertEqual(client.get("/api/fuel/reports/monthly", params={"month": "2026-11"}).status_code, 200)
        with patch.dict(os.environ, {"MS_GRAPH_TENANT_ID": "", "MS_GRAPH_CLIENT_ID": "", "MS_GRAPH_CLIENT_SECRET": "", "MS_GRAPH_SENDER": ""}):
            sent = client.post("/api/fuel/reports/send", json={"kind": "test"})
        self.assertEqual(sent.status_code, 422, sent.text)
        self.assertEqual(sent.json()["detail"]["code"], "email_not_configured")
        self.assertEqual(client.get("/api/fuel/email-log").json()[0]["status"], "skipped")
        self.assertEqual(client.put("/api/fuel/email-settings", json={"email_morning_enabled": True}).status_code, 403)

        self.as_user("Administrator", 1, name="Admin")
        settings = client.put("/api/fuel/email-settings", json={
            "email_morning_enabled": True, "email_morning_time": "07:15", "email_roles": ["Mine Manager"], "report_language": "en",
        })
        self.assertEqual(settings.status_code, 200, settings.text)
        self.assertEqual((settings.json()["email_morning_time"], settings.json()["email_roles"]), ("07:15", ["Mine Manager"]))
        self.assertEqual(client.put("/api/fuel/email-settings", json={"email_morning_time": "25:00"}).status_code, 422)
        self.assertEqual(client.put("/api/fuel/email-settings", json={"email_roles": ["Boss"]}).status_code, 422)

    def test_phase5_planning_feed_and_connectors(self):
        import httpx
        from cryptography.fernet import Fernet

        from app.services.fuel import connector_service, feed_service

        client = self.client
        self.as_user("Administrator", 1, name="Admin")
        truck = client.post("/api/equipment", json={"code": "P5-01", "equipment_class": "haul_truck", "fuel_tank_l": 450})
        self.assertEqual(truck.status_code, 201, truck.text)
        tank = client.post("/api/fuel/tanks", json={"code": "P5-TANK", "kind": "storage", "capacity_l": 60000})
        self.assertEqual(tank.status_code, 201, tank.text)
        settings = client.put("/api/fuel/settings", json={
            "safety_stock_l": 5000, "supplier_lead_days": 3, "order_size_l": 20000, "default_supplier": "Supplier A",
        })
        self.assertEqual(settings.status_code, 200, settings.text)
        self.assertEqual((settings.json()["supplier_lead_days"], settings.json()["default_supplier"]), (3, "Supplier A"))

        # --- planning ------------------------------------------------
        planning = client.get("/api/fuel/planning")
        self.assertEqual(planning.status_code, 200, planning.text)
        self.assertEqual((planning.json()["reorder"]["lead_days"], planning.json()["reorder"]["order_size_l"]), (3, 20000.0))
        self.as_user("Fuel Attendant", 61)
        self.assertEqual(client.get("/api/fuel/planning").status_code, 403)
        self.as_user("Viewer", 62)
        self.assertEqual(client.get("/api/fuel/planning").status_code, 200)
        request = {"title": "Order 20,000 L diesel · Supplier A", "owner_team": "Procurement", "due_date": "2026-11-20"}
        self.assertEqual(client.post("/api/fuel/planning/purchase-request", json=request).status_code, 403)
        self.as_user("Superintendent", 63, name="С.Бат")
        created = client.post("/api/fuel/planning/purchase-request", json=request)
        self.assertEqual(created.status_code, 201, created.text)
        board = client.get("/api/fuel/actions").json()["items"]
        action = next(item for item in board if item["id"] == created.json()["id"])
        self.assertEqual((action["title"], action["owner_team"], action["savings_type"]),
                         ("Order 20,000 L diesel · Supplier A", "Procurement", "none"))

        # --- who manages the feed ------------------------------------
        self.assertEqual(client.get("/api/fuel/feed-events").status_code, 403)
        self.as_user("Mine Manager", 64)
        self.assertEqual(client.get("/api/fuel/feed-events").status_code, 200)
        self.assertEqual(client.get("/api/fuel/feed-keys").status_code, 403)
        self.assertEqual(client.post("/api/fuel/feed-keys", json={"name": "x"}).status_code, 403)
        self.assertEqual(client.get("/api/fuel/connectors/wialon").status_code, 403)

        self.as_user("Administrator", 1, name="Admin")
        made = client.post("/api/fuel/feed-keys", json={"name": "Dispenser bridge"})
        self.assertEqual(made.status_code, 201, made.text)
        raw_key = made.json()["key"]
        listed = client.get("/api/fuel/feed-keys").json()
        self.assertTrue(listed and all("key" not in row and "key_hash" not in row for row in listed))

        # --- pushes --------------------------------------------------
        fills = [
            {"external_id": "p5-1", "unit": "P5-01", "tank": "P5-TANK", "litres": 300, "hour_meter": 1200, "time": "2026-11-01T02:00:00Z"},
            {"external_id": "p5-2", "unit": "NOPE-9", "tank": "P5-TANK", "litres": 100, "hour_meter": 5, "time": "2026-11-01T03:00:00Z"},
        ]
        self.assertEqual(client.post("/api/fuel/feed/v1/fills", json=fills).status_code, 401)
        self.assertEqual(client.post("/api/fuel/feed/v1/fills", json=fills, headers={"X-Fuel-Key": "fmk_wrong"}).status_code, 401)
        pushed = client.post("/api/fuel/feed/v1/fills", json=fills, headers={"X-Fuel-Key": raw_key})
        self.assertEqual(pushed.status_code, 200, pushed.text)
        self.assertEqual((pushed.json()["accepted"], pushed.json()["rejected"]), (1, 1))
        self.assertEqual(pushed.json()["items"][1]["reason"], "unit_unknown")
        again = client.post("/api/fuel/feed/v1/fills", json=fills[:1], headers={"X-Fuel-Key": raw_key})
        self.assertEqual(again.json()["duplicate"], 1)

        levels = client.post("/api/fuel/feed/v1/tank-levels", content="external_id,tank,litres,time\ng-1,P5-TANK,30000,2026-11-01T04:00:00Z\n",
                             headers={"X-Fuel-Key": raw_key, "Content-Type": "text/csv"})
        self.assertEqual(levels.json()["accepted"], 1, levels.text)
        readings = client.post("/api/fuel/feed/v1/telematics", headers={"X-Fuel-Key": raw_key},
                               json={"items": [{"external_id": "t-1", "unit": "P5-01", "engine_hours": 1201, "time": "2026-11-01T02:05:00Z"}]})
        self.assertEqual(readings.json()["accepted"], 1, readings.text)
        too_many = client.post("/api/fuel/feed/v1/telematics", headers={"X-Fuel-Key": raw_key},
                               json=[{"external_id": str(i)} for i in range(1001)])
        self.assertEqual(too_many.status_code, 413)

        events = client.get("/api/fuel/feed-events").json()
        self.assertTrue({"fill", "tank_level", "telematics"} <= {e["kind"] for e in events})
        self.assertEqual(client.get("/api/fuel/feed-keys").json()[0]["last_used_at"] is not None, True)

        revoked = client.post(f"/api/fuel/feed-keys/{made.json()['id']}/revoke")
        self.assertIsNotNone(revoked.json()["revoked_at"])
        self.assertEqual(client.post("/api/fuel/feed/v1/fills", json=fills, headers={"X-Fuel-Key": raw_key}).status_code, 401)

        # A key for a site without Fuel Management is refused.
        with self.Session() as db:
            _, other_key = feed_service.create_key(db, TENANTS[2], "Other site", make_user("Administrator", 21, 2))
        self.assertEqual(client.post("/api/fuel/feed/v1/fills", json=fills, headers={"X-Fuel-Key": other_key}).status_code, 403)

        # --- Wialon ---------------------------------------------------
        with patch.dict(os.environ, {"FUEL_CONNECTOR_KEY": ""}):
            self.assertFalse(client.get("/api/fuel/connectors/wialon").json()["key_configured"])
            refused = client.put("/api/fuel/connectors/wialon", json={"host": "hst-api.wialon.com", "token": "t" * 72})
            self.assertEqual(refused.json()["detail"]["code"], "connector_key_missing")

        def wialon(request):
            svc = request.content.decode()
            if "token%2Flogin" in svc:
                return httpx.Response(200, json={"eid": "sid-1"})
            if "core%2Fsearch_items" in svc:
                return httpx.Response(200, json={"items": [{"nm": "P5-01", "id": 7, "cneh": 1210, "cnm": 0, "pos": {"t": 1793000000}}]})
            return httpx.Response(200, json={"error": 0})

        real_client = httpx.Client
        with patch.dict(os.environ, {"FUEL_CONNECTOR_KEY": Fernet.generate_key().decode()}):
            saved = client.put("/api/fuel/connectors/wialon", json={"host": "hst-api.wialon.com", "token": "t" * 72})
            self.assertEqual(saved.status_code, 200, saved.text)
            self.assertTrue(saved.json()["token_set"])
            self.assertNotIn("t" * 72, saved.text)
            with patch.object(connector_service.httpx, "Client",
                              side_effect=lambda **kw: real_client(transport=httpx.MockTransport(wialon))):
                tested = client.post("/api/fuel/connectors/wialon/test")
            self.assertEqual(tested.status_code, 200, tested.text)
            self.assertEqual((tested.json()["units"], tested.json()["matched"]), (1, 0))  # no telematics ref set yet
            self.assertEqual(client.get("/api/fuel/connectors/wialon").json()["status"], "ok")

    def test_unlicensed_site_and_viewer_are_refused(self):
        self.as_user("Administrator", 21, company_id=2)
        self.assertEqual(self.client.get("/api/modules").json(), {"core": True, "fuel": False, "dispatch": False})
        self.assertEqual(self.client.get("/api/fuel/tanks").status_code, 403)

        self.as_user("Viewer", 22, company_id=1)
        self.assertEqual(self.client.get("/api/fuel/tanks").status_code, 200)
        self.assertEqual(
            self.client.post("/api/fuel/transactions/check", json={"equipment_id": 1, "tank_id": 1, "litres": 1}).status_code,
            403,
        )


if __name__ == "__main__":
    unittest.main()
