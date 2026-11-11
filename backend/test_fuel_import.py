"""
Fuel Phase 2: Excel / CSV import and data quality.

Run from backend/:
    python -m unittest test_fuel_import -v
"""

from __future__ import annotations

import io
import unittest
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from types import SimpleNamespace

from fastapi import HTTPException
from openpyxl import Workbook, load_workbook
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import Base
from app.models.company import CompanySettings
from app.models.fuel import FuelTankDip, FuelTransaction
from app.models.mine import MineSettings
from app.schemas.equipment import EquipmentCreate
from app.schemas.fuel import TankCreate
from app.services.equipment_service import create_equipment
from app.services.fuel import import_service as imp
from app.services.fuel import quality_service, setup_service
from app.services.fuel import validation as rules

UTC = timezone.utc
NOW = datetime(2026, 11, 10, 2, 0, tzinfo=UTC)
TENANT = {"company_id": 1, "mine_id": 1}
SUPERVISOR = SimpleNamespace(id=9, full_name="С.Бат", email="bat@example.test", role="Superintendent")

TABLES = (
    "company_settings",
    "mine_settings",
    "equipment",
    "fuel_tanks",
    "fuel_tank_calibrations",
    "fuel_prices",
    "fuel_settings",
    "fuel_transactions",
    "fuel_telematics_readings",
    "fuel_transaction_revisions",
    "fuel_tank_dips",
    "fuel_import_batches",
    "fuel_import_aliases",
)


class ParsingTests(unittest.TestCase):
    def test_numbers(self):
        self.assertEqual(imp.parse_number("405"), Decimal("405"))
        self.assertEqual(imp.parse_number("6,399.6"), Decimal("6399.6"))
        self.assertEqual(imp.parse_number("405,5"), Decimal("405.5"))
        self.assertEqual(imp.parse_number("1 234,5"), Decimal("1234.5"))
        self.assertIsNone(imp.parse_number(""))
        with self.assertRaises(ValueError):
            imp.parse_number("abc")

    def test_dates(self):
        self.assertEqual(imp.parse_datetime("10.11.2026", "DD.MM.YYYY"), datetime(2026, 11, 10))
        self.assertEqual(imp.parse_datetime("10.11.2026 09:42", "DD.MM.YYYY"), datetime(2026, 11, 10, 9, 42))
        self.assertEqual(imp.parse_datetime("2026-11-10 00:00:00", "DD.MM.YYYY"), datetime(2026, 11, 10))
        self.assertEqual(imp.parse_datetime("11/10/2026", "MM/DD/YYYY"), datetime(2026, 11, 10))
        self.assertEqual(imp.parse_datetime("46336", "DD.MM.YYYY").date(), date(2026, 11, 10))
        with self.assertRaises(ValueError):
            imp.parse_datetime("31.02.2026", "DD.MM.YYYY")

    def test_times(self):
        self.assertEqual(imp.parse_time("09:42").minute, 42)
        self.assertEqual(imp.parse_time("0.5").hour, 12)

    def test_mongolian_headers_are_matched(self):
        columns = ["Огноо", "Цаг", "Техник", "Литр", "Мото цаг", "Сав", "Түлшчин"]
        mapping = imp.suggest_mapping("fills", columns)
        self.assertEqual(mapping["date"], 0)
        self.assertEqual(mapping["time"], 1)
        self.assertEqual(mapping["equipment"], 2)
        self.assertEqual(mapping["litres"], 3)
        self.assertEqual(mapping["hour_meter"], 4)
        self.assertEqual(mapping["tank"], 5)
        self.assertEqual(mapping["attendant"], 6)

    def test_read_csv_with_semicolons(self):
        columns, rows = imp.read_table("x.csv", "Огноо;Литр\n10.11.2026;405\n".encode("utf-8"))
        self.assertEqual(columns, ["Огноо", "Литр"])
        self.assertEqual(rows, [["10.11.2026", "405"]])

    def test_read_xlsx(self):
        book = Workbook()
        book.active.append(["Огноо", "Литр"])
        book.active.append([datetime(2026, 11, 10, 9, 42), 405])
        buffer = io.BytesIO()
        book.save(buffer)
        columns, rows = imp.read_table("x.xlsx", buffer.getvalue())
        self.assertEqual(columns, ["Огноо", "Литр"])
        self.assertEqual(imp.parse_datetime(rows[0][0], "DD.MM.YYYY"), datetime(2026, 11, 10, 9, 42))

    def test_template_has_mongolian_headers(self):
        sheet = load_workbook(io.BytesIO(imp.template_bytes("fills"))).active
        self.assertEqual(sheet["A1"].value, "Огноо")
        self.assertEqual(sheet["C1"].value, "Техник")


class ImportFlowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
        for name in TABLES:
            Base.metadata.tables[name].create(cls.engine)
        cls.Session = sessionmaker(bind=cls.engine)

    @classmethod
    def tearDownClass(cls):
        cls.engine.dispose()

    def setUp(self):
        self.db = self.Session()
        for name in reversed(TABLES):
            self.db.execute(Base.metadata.tables[name].delete())
        self.db.add(CompanySettings(id=1, company_name="A"))
        self.db.add(MineSettings(id=1, company_id=1, mine_name="Pit A"))
        self.db.commit()
        self.truck = create_equipment(self.db, TENANT, EquipmentCreate(code="MT86-04", equipment_class="haul_truck", fuel_tank_l=450))
        self.tank = setup_service.create_tank(self.db, TENANT, TankCreate(code="Сав-01", capacity_l=60000))
        setup_service.upload_chart(self.db, TENANT, self.tank.id, [[0, 0], [300, 60000]], SUPERVISOR)

    def tearDown(self):
        self.db.close()

    def batch(self, text, dataset="fills"):
        return imp.create_batch(self.db, TENANT, dataset, "fills.csv", text.encode("utf-8"), SUPERVISOR)

    FILLS = (
        "Огноо;Цаг;Техник;Литр;Мото цаг;Сав\n"
        "01.11.2026;08:00;MT86-04;400;6000.0;Сав-01\n"   # ready
        "01.11.2026;20:00;MT86-4;380;6011.5;Сав-01\n"    # unknown name until matched
        "02.11.2026;08:00;MT86-04;520;6023;Сав-01\n"     # more than the 450 L tank
        "02.11.2026;09:00;MT86-04;400;6000;Сав-01\n"     # meter went backwards
        "01.11.2026;08:03;MT86-04;400;6000.0;Сав-01\n"   # repeats the first row
        "02.11.2026;10:00;MT86-04;300;6030;\n"           # no tank
    )

    def test_check_match_import_and_undo(self):
        batch = self.batch(self.FILLS)
        summary = imp.validate(self.db, TENANT, batch, NOW)
        self.assertEqual(summary["rows"], 6)
        unknown = summary["unknown"]["equipment"]
        self.assertEqual(unknown[0]["value"], "MT86-4")
        self.assertEqual(unknown[0]["suggestion"]["id"], self.truck.id)

        imp.save_aliases(self.db, TENANT, [{"kind": "equipment", "value": "MT86-4", "target_id": self.truck.id}])
        results, summary = imp.check_rows(self.db, TENANT, batch, NOW)
        by_row = {r.index: r for r in results}
        self.assertEqual(by_row[0].status, "ready")
        self.assertEqual(by_row[1].status, "ready")
        self.assertEqual(by_row[2].status, "error")
        self.assertIn(rules.BLOCK_OVER_TANK_CAPACITY, by_row[2].reasons)
        self.assertEqual(by_row[3].status, "review")
        self.assertIn(rules.FLAG_METER_BACKWARDS, by_row[3].values["flags"])
        self.assertEqual(by_row[4].status, "duplicate")
        self.assertEqual(by_row[5].status, "error")
        self.assertIn("tank_missing", by_row[5].reasons)
        self.assertEqual(summary["errors"][0]["row"], 4)  # spreadsheet row number

        summary = imp.commit(self.db, TENANT, batch, SUPERVISOR, NOW)
        self.assertEqual(summary["imported"], 3)
        rows = self.db.query(FuelTransaction).filter_by(import_batch_id=batch.id).all()
        self.assertEqual(len(rows), 3)
        self.assertTrue(all(r.source == "excel" for r in rows))
        self.assertEqual(sum(1 for r in rows if r.status == "needs_review"), 1)

        # The same file again: everything already there is skipped.
        again = self.batch(self.FILLS)
        _results, summary = imp.check_rows(self.db, TENANT, again, NOW)
        self.assertEqual(summary["ready"], 0)
        self.assertGreaterEqual(summary["duplicate"], 3)

        voided = imp.undo(self.db, TENANT, batch, SUPERVISOR, NOW)
        self.assertEqual(voided, 3)
        self.assertEqual(batch.status, "undone")
        self.assertTrue(all(r.status == "void" for r in self.db.query(FuelTransaction).filter_by(import_batch_id=batch.id)))
        with self.assertRaises(HTTPException):
            imp.undo(self.db, TENANT, batch, SUPERVISOR, NOW)

    def test_missing_required_column(self):
        batch = self.batch("Огноо;Литр\n01.11.2026;400\n")
        summary = imp.validate(self.db, TENANT, batch, NOW)
        self.assertIn("equipment", summary["missing_columns"])
        with self.assertRaises(HTTPException):
            imp.commit(self.db, TENANT, batch, SUPERVISOR, NOW)

    def test_deliveries_import_flags_shortfalls(self):
        text = (
            "Огноо;Сав;Нийлүүлэгч;Нэхэмжлэх;Нэхэмжилсэн литр;Хүлээн авсан литр\n"
            "05.11.2026;Сав-01;Нийлүүлэгч Б;DN-5521;18000;17800\n"
            "06.11.2026;Сав-01;Нийлүүлэгч А;INV-0921;18000;18010\n"
        )
        batch = self.batch(text, "deliveries")
        summary = imp.commit(self.db, TENANT, batch, SUPERVISOR, NOW)
        self.assertEqual(summary["imported"], 2)
        short = self.db.query(FuelTransaction).filter_by(reference="DN-5521").one()
        self.assertEqual(short.flags, [rules.FLAG_DELIVERY_SHORT])
        self.assertEqual(float(short.litres), 17800.0)

    def test_dips_import_uses_the_chart(self):
        batch = self.batch("Огноо;Цаг;Сав;См\n09.11.2026;07:00;Сав-01;150\n", "dips")
        summary = imp.commit(self.db, TENANT, batch, SUPERVISOR, NOW)
        self.assertEqual(summary["imported"], 1)
        dip = self.db.query(FuelTankDip).one()
        self.assertEqual(float(dip.litres), 30000.0)
        imp.undo(self.db, TENANT, batch, SUPERVISOR, NOW)
        self.assertTrue(self.db.query(FuelTankDip).one().is_void)

    def test_month_quality(self):
        batch = self.batch(self.FILLS)
        imp.save_aliases(self.db, TENANT, [{"kind": "equipment", "value": "MT86-4", "target_id": self.truck.id}])
        imp.commit(self.db, TENANT, batch, SUPERVISOR, NOW)
        quality = quality_service.month_quality(self.db, TENANT, date(2026, 11, 1), NOW)
        self.assertEqual(quality["records"], 3)
        self.assertEqual(quality["needs_review"], 1)
        self.assertEqual(quality["flags"][rules.FLAG_METER_BACKWARDS], 1)
        self.assertEqual(quality["missing_dips"][0]["days"], 10)  # 1–10 Nov, no dips at all


if __name__ == "__main__":
    unittest.main()
