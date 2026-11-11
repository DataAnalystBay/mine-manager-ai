"""
Fuel Phase 4: monthly PDF, morning email, recipients and send schedule.

Run from backend/:
    python -m unittest test_fuel_reports -v
"""

from __future__ import annotations

import unittest
from datetime import date, datetime, timedelta, timezone
from types import SimpleNamespace

from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import Base
from app.models.auth_company import Company
from app.models.company import CompanySettings
from app.models.fuel import FuelAnomaly, FuelEmailLog, FuelPrice, FuelTransaction
from app.models.mine import MineSettings
from app.models.user import User
from app.schemas.equipment import EquipmentCreate
from app.schemas.fuel import TankCreate
from app.services.equipment_service import create_equipment
from app.services.fuel import anomaly_service, notification_service, report_service, setup_service
from app.services.graph_mail_service import MailNotConfigured
from app.services.module_license_service import enable_module

UTC = timezone.utc
TENANT = {"company_id": 1, "mine_id": 1}

TABLES = (
    "public.companies",
    "public.users",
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
    "fuel_tank_dips",
    "fuel_anomalies",
    "fuel_monthly_plans",
    "fuel_import_batches",
    "fuel_actions",
    "fuel_email_log",
    "executive_actions",
)


def at_local(day: date, hour: int, minute: int = 0) -> datetime:
    return datetime(day.year, day.month, day.day, hour, minute, tzinfo=UTC) - timedelta(hours=8)


def weekday_on_or_after(day: date, weekend: bool = False) -> date:
    while (day.weekday() >= 5) != weekend:
        day += timedelta(days=1)
    return day


class Sender:
    def __init__(self, error=None):
        self.calls = []
        self.error = error

    def __call__(self, to, subject, html, attachments=()):
        if self.error:
            raise self.error
        self.calls.append({"to": list(to), "subject": subject, "html": html, "attachments": list(attachments)})


class ReportTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)

        @event.listens_for(cls.engine, "connect")
        def attach_public(dbapi_connection, _record):
            dbapi_connection.execute("ATTACH DATABASE ':memory:' AS public")

        for name in TABLES:
            Base.metadata.tables[name].create(cls.engine)
        cls.Session = sessionmaker(bind=cls.engine)

    @classmethod
    def tearDownClass(cls):
        cls.engine.dispose()

    def setUp(self):
        anomaly_service._LAST_RUN.clear()
        self.db = self.Session()
        for name in reversed(TABLES):
            self.db.execute(Base.metadata.tables[name].delete())
        self.db.add(CompanySettings(id=1, company_name="Ачит-Ихт ХХК"))
        self.db.add(MineSettings(id=1, company_id=1, mine_name="Pit A"))
        self.db.add(Company(id=11, company_name="Ачит-Ихт ХХК", mine_name="Pit A", is_active=True))
        users = [
            (1, "gm@example.test", "General Manager", True),
            (2, "mm@example.test", "Mine Manager", True),
            (3, "viewer@example.test", "Viewer", True),
            (4, "old.gm@example.test", "General Manager", False),
            (5, "admin@example.test", "Administrator", True),
        ]
        for uid, email, role, active in users:
            self.db.add(User(id=uid, company_id=11, email=email, full_name=f"User {uid}", role=role, hashed_password="x", is_active=active))
        self.db.commit()
        enable_module(self.db, 1, 1, "fuel")
        self.tank = setup_service.create_tank(self.db, TENANT, TankCreate(code="Сав-01", capacity_l=60000))
        self.truck = create_equipment(self.db, TENANT, EquipmentCreate(
            code="MT86-04", equipment_class="haul_truck", fuel_tank_l=450, baseline_lph=32, baseline_source="manual"))
        self.db.add(FuelPrice(**TENANT, fuel_type="diesel", price_per_l=3150, effective_from=date(2026, 1, 1)))
        self.db.commit()

    def tearDown(self):
        self.db.close()

    def high_case(self, today: date):
        for index in range(8):
            day = today - timedelta(days=8 - index)
            self.db.add(FuelTransaction(**TENANT, txn_type="fill", occurred_at=at_local(day, 8), equipment_id=self.truck.id,
                                        tank_id=self.tank.id, litres=320 if index < 2 else 440, hour_meter=1000 + index * 10,
                                        status="validated", flags=[], source="web", attendant_user_id=7 + index % 2,
                                        attendant_name="Д.Ганаа"))
        self.db.commit()
        anomaly_service.detect(self.db, TENANT, at_local(today, 9))
        return self.db.query(FuelAnomaly).filter_by(kind="lph_above_baseline").one()

    def settings(self, **values):
        notification_service.update_settings(self.db, TENANT, SimpleNamespace(model_dump=lambda exclude_unset=True: values))

    # --- content -------------------------------------------------------

    def test_monthly_pdf_uses_the_mongolian_font(self):
        now = at_local(date(2026, 11, 12), 10)
        self.high_case(date(2026, 11, 12))
        pdf = report_service.monthly_pdf(self.db, TENANT, date(2026, 11, 1), now, "mn")
        self.assertTrue(pdf.startswith(b"%PDF"))
        self.assertIn(b"DejaVu", pdf)
        self.assertTrue(report_service.monthly_pdf(self.db, TENANT, date(2026, 11, 1), now, "en").startswith(b"%PDF"))
        data = report_service.monthly_data(self.db, TENANT, date(2026, 11, 1), now, "mn")
        self.assertEqual(data["company"], "Ачит-Ихт ХХК")
        self.assertEqual(data["classes"][0]["equipment_class"], "haul_truck")
        self.assertTrue(any("MT86-04" in event for event in data["events"]))

    def test_morning_email_counts_open_cases_and_leaves_restricted_out(self):
        today = weekday_on_or_after(date(2026, 11, 12))
        case = self.high_case(today)
        message = report_service.morning_email(self.db, TENANT, at_local(today, 7, 31), "mn")
        self.assertIn("Анхаарах 1 зүйл", message["subject"])
        self.assertIn("MT86-04", message["html"])
        self.assertIn("/app/fuel", message["html"])
        self.assertNotIn("Д.Ганаа", message["html"] + message["text"])   # no person named

        case.visibility = "restricted"
        self.db.commit()
        hidden = report_service.morning_email(self.db, TENANT, at_local(today, 7, 31), "en")
        self.assertNotIn("MT86-04", hidden["html"])
        self.assertTrue(hidden["subject"].startswith("Fuel · "))

    def test_recipients_are_chosen_by_role(self):
        self.assertEqual(notification_service.recipients(self.db, TENANT), ["gm@example.test", "mm@example.test"])
        self.settings(email_roles=["Administrator"])
        self.assertEqual(notification_service.recipients(self.db, TENANT), ["admin@example.test"])

    # --- schedule ------------------------------------------------------

    def test_morning_email_is_due_once_after_the_set_time_on_weekdays(self):
        self.settings(email_morning_enabled=True, email_morning_time="07:30")
        weekday = weekday_on_or_after(date(2026, 11, 12))
        weekend = weekday_on_or_after(date(2026, 11, 12), weekend=True)
        self.assertEqual(notification_service.due(self.db, TENANT, at_local(weekday, 7, 20)), [])
        self.assertEqual(notification_service.due(self.db, TENANT, at_local(weekday, 7, 31)), [("morning", weekday.isoformat())])
        self.assertEqual(notification_service.due(self.db, TENANT, at_local(weekend, 9)), [])

        sender = Sender()
        results = notification_service.run_tenant(self.db, TENANT, at_local(weekday, 7, 31), sender=sender)
        self.assertEqual([r["status"] for r in results], ["sent"])
        self.assertEqual(sender.calls[0]["to"], ["gm@example.test", "mm@example.test"])
        self.assertEqual(notification_service.run_tenant(self.db, TENANT, at_local(weekday, 7, 46), sender=sender), [])
        self.assertEqual(len(sender.calls), 1)

    def test_monthly_pdf_is_attached_on_the_set_day(self):
        self.settings(email_monthly_enabled=True, email_monthly_day=2)
        self.assertEqual(notification_service.due(self.db, TENANT, at_local(date(2026, 12, 1), 9)), [])
        self.assertEqual(notification_service.due(self.db, TENANT, at_local(date(2026, 12, 2), 9)), [("monthly", "2026-11")])
        sender = Sender()
        notification_service.run_tenant(self.db, TENANT, at_local(date(2026, 12, 2), 9), sender=sender)
        name, content, mime = sender.calls[0]["attachments"][0]
        self.assertEqual((name, mime), ("fuel_report_2026-11.pdf", "application/pdf"))
        self.assertTrue(content.startswith(b"%PDF"))
        self.assertEqual(notification_service.due(self.db, TENANT, at_local(date(2026, 12, 3), 9)), [])

    def test_alerts_go_once_and_unconfigured_email_is_retried(self):
        today = weekday_on_or_after(date(2026, 11, 12))
        case = self.high_case(today)
        self.settings(email_alerts_enabled=True)
        now = at_local(today, 10)
        self.assertEqual(notification_service.due(self.db, TENANT, now), [("alert", str(case.id))])

        skipped = notification_service.run_tenant(self.db, TENANT, now, sender=Sender(MailNotConfigured("not configured")))
        self.assertEqual(skipped[0]["status"], "skipped")
        self.assertEqual(notification_service.due(self.db, TENANT, now), [("alert", str(case.id))])  # tried again next run

        sender = Sender()
        notification_service.run_tenant(self.db, TENANT, now, sender=sender)
        self.assertIn("MT86-04", sender.calls[0]["subject"])
        self.assertEqual(notification_service.due(self.db, TENANT, now), [])
        statuses = [row.status for row in self.db.query(FuelEmailLog).order_by(FuelEmailLog.id)]
        self.assertEqual(statuses, ["skipped", "sent"])

    def test_test_email_goes_only_to_the_person_who_asked(self):
        sender = Sender()
        me = SimpleNamespace(id=2, full_name="User 2", email="mm@example.test", role="Mine Manager", company_id=11)
        row = notification_service.send_test(self.db, TENANT, at_local(date(2026, 11, 12), 10), me, sender=sender)
        self.assertEqual((row.status, row.automatic, row.sent_by_name), ("sent", False, "User 2"))
        self.assertEqual(sender.calls[0]["to"], ["mm@example.test"])
        self.assertEqual(notification_service.fuel_tenants(self.db), [TENANT])


if __name__ == "__main__":
    unittest.main()
