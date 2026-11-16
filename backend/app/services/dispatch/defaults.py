"""
Default Dispatch setup for a new site (Target Design v1, board 08).

Created per site, idempotently: running it again adds only what is
missing and never changes or re-activates anything an administrator
has edited. Load factors are NOT defaulted: until the site enters its
own, nominal tonnes stay "not set" (missing is not zero).

Sources: the canvas defaults, which are assumptions until the mine
answers D4 (shifts), D7 (delay codes) and D8 (report recipients).
"""

from __future__ import annotations

from datetime import time

from sqlalchemy.orm import Session

from app.models.dispatch import (
    DispatchAlertRule,
    DispatchCrew,
    DispatchDelayReason,
    DispatchMaterial,
    DispatchSettings,
    DispatchShiftPattern,
)
from app.services.dispatch.common import insert_missing


SHIFT_PATTERNS = (
    # code, name (MN), name (EN), start, end, sort
    ("day", "Өдрийн ээлж", "Day shift", time(8, 0), time(20, 0), 1),
    ("night", "Шөнийн ээлж", "Night shift", time(20, 0), time(8, 0), 2),
)

CREWS = (
    ("A", "А баг"),
    ("B", "Б баг"),
)

MATERIALS = (
    # code, name (MN), name (EN), kind
    ("ore", "Жоншны хүдэр", "Fluorspar ore", "ore"),
    ("waste", "Хөрс", "Waste", "waste"),
)

# code, name (MN), name (EN), category, recorded_by, computed, notify, note_required
DELAY_REASONS = (
    ("breakdown", "Эвдрэл", "Breakdown", "technical", ["checker", "driver", "dispatcher"], False, True, False),
    ("planned_maintenance", "Төлөвлөгөөт засвар", "Planned maintenance", "technical", ["dispatcher"], False, False, False),
    ("refuelling", "Түлш авах", "Refuelling", "operating", ["driver", "checker"], False, False, False),
    ("queue", "Дараалалд", "In queue", "operating", ["system"], True, False, False),
    ("waiting_for_truck", "Машин хүлээсэн", "Waiting for truck", "operating", ["system"], True, False, False),
    ("road_repair", "Зам, талбай засвар", "Road or area repair", "operating", ["checker", "dispatcher"], False, False, False),
    ("weather", "Цаг агаар", "Weather", "operating", ["dispatcher"], False, False, False),
    ("poor_visibility", "Харагдац муу", "Poor visibility", "operating", ["dispatcher"], False, False, False),
    ("other", "Бусад (тайлбартай)", "Other (with a note)", "operating", ["any"], False, False, True),
    ("meal_break", "Хоол, завсарлага", "Meal break", "planned", ["checker"], False, False, False),
    ("shift_handover", "Ээлж хүлээлцэх", "Shift handover", "planned", ["dispatcher"], False, False, False),
    ("blasting", "Тэсэлгээ", "Blasting", "planned", ["dispatcher"], False, False, False),
)

# rule_key, params, severity, recipients, channels, requires
ALERT_RULES = (
    ("loader_no_trucks", {"minutes": 5}, "critical", ["dispatcher", "superintendent"], ["board", "sound"], None),
    ("too_many_trucks", {"match_factor": 1.2, "minutes": 10}, "warning", ["dispatcher"], ["board"], None),
    ("long_queue", {"trucks": 3}, "warning", ["dispatcher"], ["board"], None),
    ("open_trip", {"minutes": 40}, "warning", ["dispatcher"], ["board"], None),
    ("breakdown_not_accepted", {"minutes": 10}, "critical", ["maintenance lead", "superintendent"], ["board", "sms"], None),
    ("long_breakdown", {"minutes": 120}, "info", ["mine manager"], ["email"], None),
    ("long_refuel", {"minutes": 20}, "watch", ["dispatcher"], ["board"], None),
    ("checker_silent", {"minutes": 15}, "warning", ["dispatcher"], ["board"], None),
    ("low_forecast", {"percent_of_plan": 92}, "warning", ["superintendent", "mine manager"], ["board", "email"], None),
    ("speeding", {"over_limit_kmh": 5}, "warning", ["superintendent", "safety officer"], ["board"], "gps"),
)

MORNING_EMAIL_ROLES = ["mine manager", "general manager"]


def _scope(tenant: dict) -> dict:
    return {"company_id": tenant["company_id"], "mine_id": tenant["mine_id"]}


def ensure_settings(db: Session, tenant: dict) -> DispatchSettings:
    """The site's settings row, created with the defaults if missing."""

    row = db.query(DispatchSettings).filter_by(**_scope(tenant)).first()
    if row is None:
        # Several requests may arrive before the row exists: one makes it,
        # the others find it.
        insert_missing(
            db,
            DispatchSettings,
            dict(
                **_scope(tenant),
                timezone="Asia/Ulaanbaatar",
                checker_undo_minutes=2,
                min_load_interval_min=3.0,
                radio_match_window_min=5,
                report_approval_minutes=30,
                morning_email_enabled=False,
                morning_email_time="08:15",
                morning_email_roles=list(MORNING_EMAIL_ROLES),
                alert_repeat_minutes=15,
                crew_rotation_days=14,
                report_language="mn",
            ),
            ["company_id", "mine_id"],
        )
        db.commit()
        row = db.query(DispatchSettings).filter_by(**_scope(tenant)).one()
    return row


def ensure_defaults(db: Session, tenant: dict) -> dict[str, int]:
    """
    Create whatever default setup the site is missing.

    Returns how many rows of each kind were added (all zero on a
    second run).
    """

    scope = _scope(tenant)
    added = {"settings": 0, "shift_patterns": 0, "crews": 0, "materials": 0, "delay_reasons": 0, "alert_rules": 0}

    if db.query(DispatchSettings).filter_by(**scope).first() is None:
        ensure_settings(db, tenant)
        added["settings"] = 1

    existing = {r.code for r in db.query(DispatchShiftPattern.code).filter_by(**scope)}
    for code, name, name_en, start, end, sort in SHIFT_PATTERNS:
        if code not in existing:
            db.add(DispatchShiftPattern(
                **scope, code=code, name=name, name_en=name_en,
                start_time=start, end_time=end, sort=sort, is_active=True,
            ))
            added["shift_patterns"] += 1

    existing = {r.code for r in db.query(DispatchCrew.code).filter_by(**scope)}
    for code, name in CREWS:
        if code not in existing:
            db.add(DispatchCrew(**scope, code=code, name=name, is_active=True))
            added["crews"] += 1

    existing = {r.code for r in db.query(DispatchMaterial.code).filter_by(**scope)}
    for code, name, name_en, kind in MATERIALS:
        if code not in existing:
            db.add(DispatchMaterial(**scope, code=code, name=name, name_en=name_en, kind=kind, is_active=True))
            added["materials"] += 1

    existing = {r.code for r in db.query(DispatchDelayReason.code).filter_by(**scope)}
    for sort, (code, name, name_en, category, recorded_by, computed, notify, note) in enumerate(DELAY_REASONS, 1):
        if code not in existing:
            db.add(DispatchDelayReason(
                **scope, code=code, name=name, name_en=name_en, category=category,
                recorded_by=list(recorded_by), is_computed=computed,
                notify_maintenance=notify, note_required=note, sort=sort, is_active=True,
            ))
            added["delay_reasons"] += 1

    existing = {r.rule_key for r in db.query(DispatchAlertRule.rule_key).filter_by(**scope)}
    for rule_key, params, severity, recipients, channels, requires in ALERT_RULES:
        if rule_key not in existing:
            db.add(DispatchAlertRule(
                **scope, rule_key=rule_key, params=dict(params), severity=severity,
                recipient_roles=list(recipients), channels=list(channels),
                requires=requires, is_active=True,
            ))
            added["alert_rules"] += 1

    db.commit()
    return added
