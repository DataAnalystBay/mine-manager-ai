"""
Rule-based explanations for fuel anomalies (Target Design board 05).

For each anomaly kind this library lists the possible causes, ranks each
one from the evidence ("more_likely" / "possible" / "less_likely"),
says what would confirm it, and lists suggested checks and the reasons
a case can be closed with.

Only codes and numbers leave this module; the browser shows the
Mongolian or English text. These are suggestions: nothing here changes
a record or decides who is responsible.
"""

from __future__ import annotations

from typing import Callable

MORE = "more_likely"
POSSIBLE = "possible"
LESS = "less_likely"

_ORDER = {MORE: 0, POSSIBLE: 1, LESS: 2}


def _stock_single_day(ev: dict) -> bool:
    return ev.get("outside_days_7", 1) <= 1


def _stock_repeated(ev: dict) -> bool:
    return ev.get("same_sign_days_7", 0) >= 3


# kind -> list of (cause code, how likely given the evidence, confirm code)
CAUSES: dict[str, list[tuple[str, Callable[[dict], str], str]]] = {
    "stock_variance": [
        ("reading_error", lambda ev: MORE if _stock_single_day(ev) else POSSIBLE, "redip"),
        ("delivery_measurement", lambda ev: MORE if ev.get("receipts", 0) > 0 else LESS, "compare_delivery_dips"),
        ("unrecorded_movement", lambda ev: POSSIBLE if ev.get("variance", 0) < 0 else LESS, "check_totalizer"),
        ("temperature", lambda ev: POSSIBLE if abs(ev.get("variance_pct") or 0) < 1 else LESS, "compare_temperature"),
        ("leak_or_chart", lambda ev: MORE if _stock_repeated(ev) else LESS, "inspect_tank_chart"),
    ],
    "lph_above_baseline": [
        (
            "engine_fault",
            lambda ev: MORE if ev.get("hours_per_day", 0) >= 4 and (ev.get("tanks", 0) >= 2 or ev.get("attendants", 0) >= 2) else POSSIBLE,
            "maintenance_inspection",
        ),
        (
            "fuel_not_reaching_engine",
            lambda ev: MORE if ev.get("tanks", 0) <= 1 and ev.get("attendants", 0) <= 1 else POSSIBLE,
            "check_unit_numbers",
        ),
        ("heavier_work", lambda ev: LESS if ev.get("dispatch_same_route") else POSSIBLE, "compare_route_load"),
        ("meter_error", lambda ev: POSSIBLE if ev.get("hours_irregular") else LESS, "compare_meter_log"),
    ],
    "possible_duplicate": [
        ("double_entry", lambda ev: MORE if ev.get("same_meter") else POSSIBLE, "ask_attendant_totalizer"),
        ("two_real_fills", lambda ev: LESS if ev.get("same_meter") else POSSIBLE, "check_totalizer"),
    ],
    "meter_problem": [
        ("meter_faulty", lambda ev: MORE if ev.get("not_moving", 0) >= 2 or ev.get("broken", 0) >= 1 or abs(ev.get("diff_pct") or 0) > 10 else POSSIBLE, "read_meter_on_unit"),
        ("typing_error", lambda ev: MORE if ev.get("backwards", 0) == 1 and ev.get("not_moving", 0) == 0 else POSSIBLE, "compare_meter_log"),
        ("meter_replaced", lambda ev: POSSIBLE if ev.get("backwards", 0) else LESS, "check_maintenance_log"),
    ],
    "delivery_difference": [
        ("dip_settling", lambda ev: POSSIBLE, "redip_after_settling"),
        ("temperature", lambda ev: POSSIBLE if ev.get("temperature") is not None else POSSIBLE, "compare_temperature"),
        ("supplier_quantity", lambda ev: MORE if (ev.get("difference_pct") or 0) <= -1 else POSSIBLE, "raise_with_supplier"),
        ("recording_error", lambda ev: LESS, "check_delivery_note"),
    ],
    "late_entry": [
        ("no_signal", lambda ev: POSSIBLE, "check_phone_coverage"),
        ("paper_backlog", lambda ev: MORE if ev.get("count", 0) >= 3 else POSSIBLE, "ask_shift_lead"),
    ],
    "missing_dip": [
        ("dip_skipped", lambda ev: MORE if ev.get("days", 0) >= 2 else POSSIBLE, "ask_shift_lead"),
        ("recorded_on_paper", lambda ev: POSSIBLE, "import_paper_dips"),
        ("tank_not_used", lambda ev: MORE if ev.get("movements", 0) == 0 else LESS, "check_movements"),
    ],
}

STEPS: dict[str, list[str]] = {
    "stock_variance": ["redip_shift_change", "compare_delivery_dips", "check_totalizer", "inspect_tank_chart"],
    "lph_above_baseline": ["maintenance_check", "verify_unit_numbers", "recheck_after_3_days"],
    "possible_duplicate": ["compare_totalizer", "void_extra_record"],
    "meter_problem": ["read_meter_on_unit", "correct_reading", "report_maintenance"],
    "delivery_difference": ["redip_after_settling", "compare_temperature", "raise_with_supplier"],
    "late_entry": ["check_phone_coverage", "enter_at_pump"],
    "missing_dip": ["dip_each_shift_change", "import_paper_dips"],
}

# Reasons a case can be closed as explained (board 11). Every kind also
# accepts "unexplained_watch" (keep watching) — listed last.
CLOSE_REASONS: dict[str, list[str]] = {
    "stock_variance": ["reading_error", "chart_wrong", "recording_error", "leak_fault", "delivery_short"],
    "lph_above_baseline": ["engine_fault_fixed", "recording_error", "heavier_work", "meter_error"],
    "possible_duplicate": ["duplicate_voided", "two_real_fills"],
    "meter_problem": ["meter_repaired", "reading_corrected", "meter_replaced"],
    "delivery_difference": ["settling_redip", "temperature", "supplier_credit", "recording_error"],
    "late_entry": ["no_signal", "backlog_entered"],
    "missing_dip": ["dips_imported", "tank_not_used"],
}

DISMISS_REASONS = ["not_an_issue", "known_condition", "duplicate_case"]

WATCH = "unexplained_watch"


def close_reasons(kind: str) -> list[str]:
    return CLOSE_REASONS.get(kind, []) + [WATCH]


def explain(kind: str, evidence: dict) -> dict:
    """Ranked causes and suggested steps for one anomaly."""

    causes = []
    for index, (code, rank, confirm) in enumerate(CAUSES.get(kind, [])):
        try:
            likelihood = rank(evidence or {})
        except Exception:  # evidence from an older detector version
            likelihood = POSSIBLE
        causes.append({"code": code, "likelihood": likelihood, "confirm": confirm, "_order": index})
    causes.sort(key=lambda c: (_ORDER[c["likelihood"]], c["_order"]))
    for cause in causes:
        cause.pop("_order")
    return {
        "causes": causes,
        "steps": _steps(kind, evidence or {}),
        "close_reasons": close_reasons(kind),
        "dismiss_reasons": list(DISMISS_REASONS),
    }


def _steps(kind: str, evidence: dict) -> list[str]:
    steps = list(STEPS.get(kind) or [])
    if kind == "stock_variance" and not evidence.get("receipts"):
        steps = [s for s in steps if s != "compare_delivery_dips"]  # no delivery in the period
    return steps


def first_step(kind: str, evidence: dict) -> str | None:
    steps = _steps(kind, evidence or {})
    return steps[0] if steps else None
