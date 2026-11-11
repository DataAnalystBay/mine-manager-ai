"""
Fuel Phase 5: the open data feed (keys, fills, tank levels, telematics)
and the Wialon connector.

Run from backend/:
    python -m unittest test_fuel_connectors -v
"""

from __future__ import annotations

import json
import os
import unittest
from datetime import date, datetime, timedelta, timezone
from types import SimpleNamespace
from unittest import mock
from urllib.parse import parse_qs

import httpx
from cryptography.fernet import Fernet
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import Base
from app.models.company import CompanySettings
from app.models.fuel import FuelConnector, FuelFeedEvent, FuelFeedKey, FuelTankDip, FuelTelematicsReading, FuelTransaction
from app.models.mine import MineSettings
from app.schemas.equipment import EquipmentCreate
from app.schemas.fuel import TankCreate
from app.services.equipment_service import create_equipment
from app.services.fuel import connector_service, feed_service, setup_service

UTC = timezone.utc
NOW = datetime(2026, 11, 11, 4, 0, tzinfo=UTC)
TENANT_A = {"company_id": 1, "mine_id": 1}
TENANT_B = {"company_id": 2, "mine_id": 2}
TABLES = (
    "company_settings",
    "mine_settings",
    "equipment",
    "fuel_tanks",
    "fuel_tank_calibrations",
    "fuel_prices",
    "fuel_settings",
    "fuel_transactions",
    "fuel_tank_dips",
    "fuel_import_aliases",
    "fuel_feed_keys",
    "fuel_feed_events",
    "fuel_telematics_readings",
    "fuel_connectors",
)


def admin():
    return SimpleNamespace(id=1, full_name="Admin", email="a@example.test", role="Administrator", company_id=1)


def iso(value: datetime) -> str:
    return value.isoformat().replace("+00:00", "Z")


class FeedTests(unittest.TestCase):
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
        self.db.add_all([CompanySettings(id=1, company_name="A"), CompanySettings(id=2, company_name="B")])
        self.db.add_all([MineSettings(id=1, company_id=1, mine_name="Pit A"), MineSettings(id=2, company_id=2, mine_name="Pit B")])
        self.db.commit()
        self.truck = create_equipment(self.db, TENANT_A, EquipmentCreate(code="MT86-01", equipment_class="haul_truck", fuel_tank_l=450))
        self.tank = setup_service.create_tank(self.db, TENANT_A, TankCreate(code="Сав-01", capacity_l=60000))
        setup_service.upload_chart(self.db, TENANT_A, self.tank.id, [[0, 0], [300, 60000]], admin())
        self.truck_b = create_equipment(self.db, TENANT_B, EquipmentCreate(code="MT86-01", equipment_class="haul_truck", fuel_tank_l=450))
        self.key, self.raw = feed_service.create_key(self.db, TENANT_A, "Dispenser bridge", admin())

    def tearDown(self):
        self.db.close()

    # ---------------- keys ----------------

    def test_only_a_hash_of_the_key_is_kept(self):
        self.assertTrue(self.raw.startswith("fmk_"))
        self.assertEqual(self.key.key_prefix, self.raw[:12])
        self.assertNotIn(self.raw, (self.key.key_hash, self.key.key_prefix))
        self.assertEqual(len(self.key.key_hash), 64)
        self.assertNotIn("key", feed_service.serialize_key(self.key))

        found = feed_service.authenticate(self.db, self.raw, NOW)
        self.assertEqual(found.id, self.key.id)
        self.assertIsNotNone(self.db.get(FuelFeedKey, self.key.id).last_used_at)

    def test_wrong_missing_or_revoked_keys_are_refused(self):
        for raw in (None, "", "fmk_wrong", "not-a-key"):
            with self.assertRaises(HTTPException) as caught:
                feed_service.authenticate(self.db, raw, NOW)
            self.assertEqual(caught.exception.status_code, 401)

        feed_service.revoke_key(self.db, TENANT_A, self.key.id, NOW)
        with self.assertRaises(HTTPException) as caught:
            feed_service.authenticate(self.db, self.raw, NOW)
        self.assertEqual(caught.exception.status_code, 401)

        # Another site cannot revoke (or see) this site's keys.
        with self.assertRaises(HTTPException) as caught:
            feed_service.revoke_key(self.db, TENANT_B, self.key.id, NOW)
        self.assertEqual(caught.exception.status_code, 404)
        self.assertEqual(feed_service.list_keys(self.db, TENANT_B), [])

    def test_key_needs_a_name(self):
        with self.assertRaises(HTTPException) as caught:
            feed_service.create_key(self.db, TENANT_A, "  ", admin())
        self.assertEqual(caught.exception.detail["code"], "key_name_required")

    # ---------------- parsing ----------------

    def test_json_and_csv_bodies(self):
        self.assertEqual(feed_service.parse_items(b'[{"a": 1}]', "application/json"), [{"a": 1}])
        self.assertEqual(feed_service.parse_items(b'{"items": [{"a": 1}]}', "application/json"), [{"a": 1}])
        csv_body = "external_id,unit,litres\r\nd-1,MT86-01,300\r\n".encode("utf-8")
        self.assertEqual(feed_service.parse_items(csv_body, "text/csv"), [{"external_id": "d-1", "unit": "MT86-01", "litres": "300"}])
        self.assertEqual(feed_service.parse_items(b"", "application/json"), [])

        with self.assertRaises(HTTPException) as caught:
            feed_service.parse_items(b"[1, 2]", "application/json")
        self.assertEqual(caught.exception.status_code, 422)
        with self.assertRaises(HTTPException) as caught:
            feed_service.parse_items(b"{bad json", "application/json")
        self.assertEqual(caught.exception.status_code, 422)
        too_many = json.dumps([{"external_id": str(i)} for i in range(1001)]).encode()
        with self.assertRaises(HTTPException) as caught:
            feed_service.parse_items(too_many, "application/json")
        self.assertEqual(caught.exception.status_code, 413)

    # ---------------- fills ----------------

    def test_fills_land_with_the_usual_checks_and_pushing_twice_is_safe(self):
        items = [
            {"external_id": "d-1", "unit": "MT86-01", "tank": "Сав-01", "litres": 300, "hour_meter": 1000,
             "time": iso(NOW - timedelta(hours=6)), "attendant": "Pump 2"},
            {"external_id": "d-2", "unit": "MT86-01", "tank": "Сав-01", "litres": 280,
             "time": iso(NOW - timedelta(hours=2))},
            {"external_id": "d-3", "unit": "CAT-999", "tank": "Сав-01", "litres": 100, "hour_meter": 5,
             "time": iso(NOW - timedelta(hours=1))},
            {"unit": "MT86-01", "tank": "Сав-01", "litres": 100},
            {"external_id": "d-5", "unit": "MT86-01", "tank": "Сав-01", "litres": 999, "hour_meter": 1020,
             "time": iso(NOW - timedelta(hours=1))},
            {"external_id": "d-6", "unit": "MT86-01", "tank": "Сав-01", "litres": 50, "hour_meter": 1030,
             "time": iso(NOW + timedelta(days=1))},
        ]
        result = feed_service.ingest(self.db, self.key, "fill", items, NOW)
        self.assertEqual((result["accepted"], result["duplicate"], result["rejected"]), (2, 0, 4))
        by_id = {item.get("external_id", item["index"]): item for item in result["items"]}

        first = self.db.get(FuelTransaction, by_id["d-1"]["record_id"])
        self.assertEqual(first.source, "api")
        self.assertEqual(first.attendant_name, "Pump 2")
        self.assertNotIn("late_entry", first.flags)  # the dispenser's own time counts

        # No meter sent: "no meter reading", not "meter broken".
        second = self.db.get(FuelTransaction, by_id["d-2"]["record_id"])
        self.assertIn("meter_missing", second.flags)
        self.assertNotIn("meter_broken", second.flags)
        self.assertEqual(second.status, "needs_review")

        self.assertEqual(by_id["d-3"]["reason"], "unit_unknown")
        self.assertEqual(by_id[3]["reason"], "missing_field")
        self.assertEqual(by_id["d-5"]["reason"], "over_tank_capacity")
        self.assertEqual(by_id["d-6"]["reason"], "in_future")

        again = feed_service.ingest(self.db, self.key, "fill", items[:2], NOW)
        self.assertEqual((again["accepted"], again["duplicate"]), (0, 2))
        self.assertEqual(self.db.query(FuelTransaction).count(), 2)

        events = feed_service.list_events(self.db, TENANT_A)
        self.assertEqual({e.status for e in events}, {"accepted", "rejected"})
        rejected = next(e for e in events if e.external_id == "d-3")
        self.assertEqual(rejected.reason, "unit_unknown")
        self.assertEqual(rejected.payload["unit"], "CAT-999")
        self.assertEqual(feed_service.list_events(self.db, TENANT_B), [])

    def test_a_rejected_item_can_be_sent_again_once_its_machine_exists(self):
        item = {"external_id": "d-9", "unit": "LG-77", "tank": "Сав-01", "litres": 100, "hour_meter": 50,
                "time": iso(NOW - timedelta(hours=1))}
        first = feed_service.ingest(self.db, self.key, "fill", [item], NOW)
        self.assertEqual(first["items"][0]["reason"], "unit_unknown")

        create_equipment(self.db, TENANT_A, EquipmentCreate(code="LG-77", equipment_class="loader", fuel_tank_l=250))
        second = feed_service.ingest(self.db, self.key, "fill", [item], NOW)
        self.assertEqual(second["accepted"], 1)
        events = self.db.query(FuelFeedEvent).filter(FuelFeedEvent.external_id == "d-9").all()
        self.assertEqual([(e.status, e.reason) for e in events], [("accepted", None)])

        third = feed_service.ingest(self.db, self.key, "fill", [item], NOW)
        self.assertEqual(third["duplicate"], 1)
        self.assertEqual(self.db.query(FuelTransaction).count(), 1)

    # ---------------- tank levels ----------------

    def test_tank_levels_become_gauge_dips_at_most_every_15_minutes(self):
        result = feed_service.ingest(self.db, self.key, "tank_level", [
            {"external_id": "g-1", "tank": "Сав-01", "cm": 150, "time": iso(NOW - timedelta(hours=1))},
            {"external_id": "g-2", "tank": "Сав-01", "litres": 29000, "time": iso(NOW - timedelta(minutes=50))},
            {"external_id": "g-3", "tank": "Сав-01", "litres": 28000, "time": iso(NOW - timedelta(minutes=30))},
            {"external_id": "g-4", "tank": "Сав-01", "litres": 99000, "time": iso(NOW - timedelta(minutes=10))},
            {"external_id": "g-5", "tank": "Сав-99", "litres": 100, "time": iso(NOW - timedelta(minutes=5))},
        ], NOW)
        statuses = {item["external_id"]: item.get("reason", item["status"]) for item in result["items"]}
        self.assertEqual(statuses, {"g-1": "accepted", "g-2": "level_too_soon", "g-3": "accepted",
                                    "g-4": "bad_number", "g-5": "tank_unknown"})
        dips = self.db.query(FuelTankDip).order_by(FuelTankDip.measured_at).all()
        self.assertEqual([float(d.litres) for d in dips], [30000.0, 28000.0])
        self.assertEqual({d.source for d in dips}, {"gauge"})
        self.assertEqual(dips[0].calibration_version, 1)
        self.assertEqual(dips[0].measured_by_name, "Feed · Dispenser bridge")

    # ---------------- telematics ----------------

    def test_telematics_readings(self):
        result = feed_service.ingest(self.db, self.key, "telematics", [
            {"external_id": "t-1", "unit": "MT86-01", "engine_hours": "1012,5", "fuel_level_l": 210,
             "time": iso(NOW - timedelta(minutes=20))},
            {"external_id": "t-2", "unit": "MT86-01", "time": iso(NOW - timedelta(minutes=10))},
            {"external_id": "t-3", "unit": "MT86-01", "engine_hours": "lots", "time": iso(NOW)},
        ], NOW)
        self.assertEqual(result["accepted"], 1)
        self.assertEqual([i.get("reason") for i in result["items"][1:]], ["missing_field", "bad_number"])
        reading = self.db.query(FuelTelematicsReading).one()
        self.assertEqual((float(reading.engine_hours), float(reading.fuel_level_l), reading.source), (1012.5, 210.0, "feed"))
        self.assertIsNone(reading.odometer_km)
        self.assertEqual(reading.equipment_id, self.truck.id)

    def test_a_key_only_writes_to_its_own_site(self):
        # Site B's truck has the same code, but the key belongs to site A.
        feed_service.ingest(self.db, self.key, "telematics", [
            {"external_id": "t-9", "unit": "MT86-01", "engine_hours": 10, "time": iso(NOW)},
        ], NOW)
        reading = self.db.query(FuelTelematicsReading).one()
        self.assertEqual((reading.company_id, reading.mine_id, reading.equipment_id), (1, 1, self.truck.id))
        self.assertEqual(self.db.query(FuelFeedEvent).filter(FuelFeedEvent.mine_id == 2).count(), 0)


# ------------------------------------------------------------
# Wialon
# ------------------------------------------------------------

SERVER_KEY = Fernet.generate_key().decode()
STAMP = int((NOW - timedelta(minutes=7)).timestamp())


class FakeWialon:
    """Answers like the Wialon Remote API and records what was asked."""

    def __init__(self, token="good-token", engine_hours=1234, fail=None):
        self.token = token
        self.engine_hours = engine_hours
        self.fail = fail
        self.calls = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        if self.fail == "network":
            raise httpx.ConnectError("no route", request=request)
        form = {k: v[0] for k, v in parse_qs(request.content.decode()).items()}
        svc, params = form["svc"], json.loads(form["params"])
        self.calls.append((str(request.url), svc, params, form.get("sid")))
        if svc == "token/login":
            return httpx.Response(200, json={"eid": "sid-1"} if params["token"] == self.token else {"error": 8})
        if form.get("sid") != "sid-1":
            return httpx.Response(200, json={"error": 1})
        if svc == "core/search_items":
            return httpx.Response(200, json={"items": [
                {"nm": "MT86-01", "id": 101, "mu": 0, "cneh": self.engine_hours, "cnm": 5678, "pos": {"t": STAMP},
                 "sens": {"1": {"id": 3, "n": "Fuel level", "t": "fuel level"}}},
                {"nm": "Unknown 7", "id": 102, "mu": 0, "cneh": 10, "cnm": 1, "pos": {"t": STAMP}},
            ]})
        if svc == "core/batch":
            return httpx.Response(200, json=[{"3": 210.44}])
        if svc == "core/logout":
            return httpx.Response(200, json={"error": 0})
        return httpx.Response(200, json={"error": 4})


def wialon_settings(**values):
    body = dict(host="hst-api.wialon.com/wialon/ajax.html", token="good-token", match_by="name",
                fuel_sensor="fuel level", enabled=True)
    body.update(values)
    return SimpleNamespace(**body)


@mock.patch.dict(os.environ, {"FUEL_CONNECTOR_KEY": SERVER_KEY})
class WialonConnectorTests(FeedTests):
    """Same database set-up as the feed tests; the feed tests are not rerun."""

    def setUp(self):
        super().setUp()
        self.truck.telematics_ref = "mt86-01 "
        self.db.commit()

    def http(self, fake):
        return httpx.Client(transport=httpx.MockTransport(fake))

    def save(self, **values):
        return connector_service.save_connector(self.db, TENANT_A, wialon_settings(**values), admin())

    def test_token_is_stored_encrypted_and_the_address_cleaned(self):
        row = self.save()
        self.assertEqual(row.host, "https://hst-api.wialon.com")
        self.assertNotIn("good-token", row.token_encrypted)
        self.assertEqual(connector_service._decrypt(row), "good-token")
        shown = connector_service.serialize(self.db, TENANT_A, row, NOW)
        self.assertTrue(shown["token_set"])
        self.assertNotIn("good-token", json.dumps(shown, default=str))

        # Saving again without a token keeps the one stored.
        row = self.save(token="", match_by="id")
        self.assertEqual((connector_service._decrypt(row), row.match_by), ("good-token", "id"))

    def test_settings_that_cannot_be_saved(self):
        for values, code in ((dict(host=""), "host_required"), (dict(host="http://plain.example"), "host_required"),
                             (dict(token=""), "token_required")):
            with self.assertRaises(HTTPException) as caught:
                self.save(**values)
            self.assertEqual(caught.exception.detail["code"], code)
        with mock.patch.dict(os.environ, {"FUEL_CONNECTOR_KEY": ""}):
            self.assertFalse(connector_service.key_configured())
            with self.assertRaises(HTTPException) as caught:
                self.save()
            self.assertEqual(caught.exception.detail["code"], "connector_key_missing")
        with self.assertRaises(HTTPException) as caught:
            connector_service.test_connection(self.db, TENANT_A, NOW, http=self.http(FakeWialon()))
        self.assertEqual(caught.exception.detail["code"], "connector_missing")

    def test_connection_reports_matches_and_saves_nothing(self):
        self.save()
        fake = FakeWialon()
        result = connector_service.test_connection(self.db, TENANT_A, NOW, http=self.http(fake))
        self.assertEqual((result["units"], result["matched"], result["unmatched"], result["sensors_found"]),
                         (2, 1, ["Unknown 7"], 1))
        self.assertEqual(fake.calls[0][0], "https://hst-api.wialon.com/wialon/ajax.html")
        self.assertEqual([c[1] for c in fake.calls], ["token/login", "core/search_items", "core/batch", "core/logout"])
        self.assertEqual(fake.calls[2][2]["params"][0]["params"], {"unitId": 101, "sensors": [3], "flags": 1})
        self.assertEqual(connector_service.get_connector(self.db, TENANT_A).status, "ok")
        self.assertEqual(self.db.query(FuelTelematicsReading).count(), 0)

    def test_sync_saves_one_reading_per_machine_and_time(self):
        self.save()
        result = connector_service.sync(self.db, TENANT_A, NOW, http=self.http(FakeWialon()))
        self.assertEqual((result["matched"], result["saved"]), (1, 1))
        reading = self.db.query(FuelTelematicsReading).one()
        self.assertEqual((float(reading.engine_hours), float(reading.odometer_km), float(reading.fuel_level_l)),
                         (1234.0, 5678.0, 210.4))
        self.assertEqual((reading.source, reading.equipment_id), ("wialon", self.truck.id))
        self.assertEqual(reading.at.replace(tzinfo=UTC), datetime.fromtimestamp(STAMP, tz=UTC))
        self.assertIsNotNone(connector_service.get_connector(self.db, TENANT_A).last_sync_at)

        again = connector_service.sync(self.db, TENANT_A, NOW, http=self.http(FakeWialon()))
        self.assertEqual(again["saved"], 0)
        shown = connector_service.serialize(self.db, TENANT_A, connector_service.get_connector(self.db, TENANT_A), NOW)
        self.assertEqual((shown["readings_24h"], shown["units_24h"]), (1, 1))

    def test_engine_hours_sent_in_seconds_are_converted(self):
        self.save()
        connector_service.sync(self.db, TENANT_A, NOW, http=self.http(FakeWialon(engine_hours=1234 * 3600)))
        self.assertEqual(float(self.db.query(FuelTelematicsReading).one().engine_hours), 1234.0)

    def test_match_by_unit_id(self):
        self.truck.telematics_ref = "101"
        self.db.commit()
        self.save(match_by="id")
        result = connector_service.test_connection(self.db, TENANT_A, NOW, http=self.http(FakeWialon()))
        self.assertEqual((result["matched"], result["unmatched"]), (1, ["Unknown 7"]))

    def test_refused_token_and_no_signal(self):
        self.save()
        with self.assertRaises(HTTPException) as caught:
            connector_service.test_connection(self.db, TENANT_A, NOW, http=self.http(FakeWialon(token="other")))
        self.assertEqual(caught.exception.detail["code"], "wialon_login_failed")
        row = connector_service.get_connector(self.db, TENANT_A)
        self.assertEqual((row.status, row.last_error), ("error", "wialon_login_failed"))

        with self.assertRaises(HTTPException) as caught:
            connector_service.sync(self.db, TENANT_A, NOW, http=self.http(FakeWialon(fail="network")))
        self.assertEqual(caught.exception.detail["code"], "wialon_unreachable")

        # A token saved under another server key must be entered again.
        with mock.patch.dict(os.environ, {"FUEL_CONNECTOR_KEY": Fernet.generate_key().decode()}):
            with self.assertRaises(HTTPException) as caught:
                connector_service.test_connection(self.db, TENANT_A, NOW, http=self.http(FakeWialon()))
            self.assertEqual(caught.exception.detail["code"], "token_required")

    def test_connectors_belong_to_one_site(self):
        self.save()
        self.assertIsNone(connector_service.get_connector(self.db, TENANT_B))
        self.assertEqual(connector_service.connector_tenants(self.db), [TENANT_A])
        self.assertEqual(self.db.query(FuelConnector).count(), 1)


# ------------------------------------------------------------
# Where telematics shows: consumption, data quality, meter cases
# ------------------------------------------------------------

class TelematicsUseTests(FeedTests):
    """Fills say the meter moved 40 h; telematics says the engine ran 20 h."""

    def setUp(self):
        super().setUp()
        for i, day in enumerate((8, 9, 10)):
            at = datetime(2026, 11, day, 2, 0, tzinfo=UTC)  # 10:00 site time
            self.db.add(FuelTransaction(**TENANT_A, txn_type="fill", occurred_at=at, equipment_id=self.truck.id,
                                        tank_id=self.tank.id, litres=300, hour_meter=1000 + i * 20, status="validated",
                                        flags=[], source="web"))
            self.db.add(FuelTelematicsReading(**TENANT_A, equipment_id=self.truck.id, at=at + timedelta(minutes=10),
                                              engine_hours=5000 + i * 10, source="wialon"))
        self.db.commit()

    def test_consumption_shows_telematics_hours_over_the_same_span(self):
        from app.services.fuel import consumption

        data = consumption.consumption(self.db, TENANT_A, date(2026, 11, 9), date(2026, 11, 10))
        unit = next(u for u in data["units"] if u["code"] == "MT86-01")
        self.assertEqual((unit["hours"], unit["telematics_hours"]), (40.0, 20.0))

    def test_data_quality_lists_meters_that_differ_from_telematics(self):
        from app.services.fuel import quality_service

        result = quality_service.month_quality(self.db, TENANT_A, date(2026, 11, 1), NOW)["telematics"]
        self.assertEqual((result["units_with_data"], result["units_compared"]), (1, 1))
        self.assertEqual(result["mismatch"], [{"equipment_id": self.truck.id, "code": "MT86-01", "meter_hours": 40.0,
                                               "telematics_hours": 20.0, "diff_pct": 100.0}])
        self.assertEqual(quality_service.month_quality(self.db, TENANT_B, date(2026, 11, 1), NOW)["telematics"]["units_with_data"], 0)

    def test_meter_drift_becomes_a_meter_problem_case(self):
        from app.services.fuel import anomaly_service, consumption, telematics
        from app.services.fuel.common import site_zone

        start = datetime(2026, 11, 1, tzinfo=UTC)
        equipment = consumption.active_equipment(self.db, TENANT_A)
        fills = consumption.load_fills(self.db, TENANT_A, start, NOW, equipment)
        engine = telematics.load_hours(self.db, TENANT_A, start, NOW)
        cases = anomaly_service._meter_problems(start, site_zone(None), equipment, fills, engine)
        self.assertEqual(len(cases), 1)
        case = cases[0]
        self.assertEqual((case.kind, case.params["flag"], case.key), ("meter_problem", "telematics_mismatch",
                                                                       f"meter_problem:{self.truck.id}:telematics"))
        self.assertEqual((case.evidence["meter_hours"], case.evidence["telematics_hours"], case.evidence["diff_pct"]),
                         (40.0, 20.0, 100.0))
        # Without telematics there is nothing to compare.
        self.assertEqual(anomaly_service._meter_problems(start, site_zone(None), equipment, fills, {}), [])

    def test_small_differences_are_not_flagged(self):
        from app.services.fuel import telematics

        fills = [SimpleNamespace(at=NOW - timedelta(days=2), meter=1000.0), SimpleNamespace(at=NOW, meter=1021.0)]
        readings = [(NOW - timedelta(days=2), 500.0), (NOW, 520.0)]
        self.assertEqual(telematics.compare(fills, readings)["mismatch"], False)  # +5%
        self.assertIsNone(telematics.compare(fills, [(NOW - timedelta(days=2), 500.0), (NOW, 505.0)]))  # < 10 h
        self.assertIsNone(telematics.compare(fills, [(NOW - timedelta(days=5), 500.0)]))  # no reading near the fills


def load_tests(loader, tests, pattern):
    # The classes below FeedTests reuse its set-up; run each test once.
    suite = unittest.TestSuite()
    suite.addTests(loader.loadTestsFromTestCase(FeedTests))
    inherited = set(loader.getTestCaseNames(FeedTests))
    for case in (WialonConnectorTests, TelematicsUseTests):
        suite.addTests(case(name) for name in loader.getTestCaseNames(case) if name not in inherited)
    return suite


if __name__ == "__main__":
    unittest.main()
