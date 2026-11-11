"""
Excel exports for the trip log (04) and delays (05).

The trip sheet starts with the import template's columns, so an export
can be corrected in Excel and imported again. Tonnes are always
labelled nominal; a missing factor stays blank, never 0.
"""

from __future__ import annotations

import io
from datetime import datetime
from typing import Optional

from openpyxl import Workbook
from openpyxl.styles import Font
from sqlalchemy.orm import Session

from app.models.dispatch import DispatchDelayReason, DispatchMaterial, DispatchPoint
from app.models.dispatch_records import DispatchDelay, DispatchTrip
from app.models.equipment import Equipment
from app.services.dispatch import rules, shift_service
from app.services.dispatch.common import as_utc, scope

MAX_EXPORT_ROWS = 20_000

TRIP_HEADERS = {
    "mn": ["Огноо", "Ачилт", "Буулгалт", "Машин", "Жолооч", "Экскаватор", "Материал", "Буулгах цэг", "Тэмдэглэл",
           "№", "Тонн (нэрлэсэн)", "Эргэлт, мин", "Эх үүсвэр", "Төлөв", "Тэмдэглэгээ"],
    "en": ["Date", "Loaded", "Dumped", "Truck", "Driver", "Loader", "Material", "Dump point", "Note",
           "No.", "Tonnes (nominal)", "Cycle, min", "Source", "Status", "Flags"],
}

DELAY_HEADERS = {
    "mn": ["Огноо", "Эхэлсэн", "Дууссан", "Техник", "Шалтгаан", "Тэмдэглэл", "Ангилал", "Мин", "Бүртгэсэн", "Эх үүсвэр", "Төлөв"],
    "en": ["Date", "Started", "Ended", "Equipment", "Reason", "Note", "Category", "Min", "Recorded by", "Source", "Status"],
}

LABELS = {
    "mn": {
        "checker_phone": "Бүртгэгчийн утас", "driver_phone": "Жолоочийн утас", "dispatcher_radio": "Диспетчер (радио)",
        "excel": "Excel импорт", "gps": "GPS", "api": "API", "plan": "Төлөвлөгөө",
        "validated": "Хэвийн", "needs_review": "Хянах", "corrected": "Засагдсан", "void": "Хүчингүй",
        "technical": "Техникийн", "operating": "Үйл ажиллагааны", "planned": "Төлөвлөгөөт",
        "open": "Нээлттэй",
    },
    "en": {
        "checker_phone": "Checker phone", "driver_phone": "Driver phone", "dispatcher_radio": "Dispatcher (radio)",
        "excel": "Excel import", "gps": "GPS", "api": "API", "plan": "Plan",
        "validated": "OK", "needs_review": "Review", "corrected": "Corrected", "void": "Void",
        "technical": "Technical", "operating": "Operating", "planned": "Planned",
        "open": "Open",
    },
}


def _book(title: str, headers: list[str]):
    book = Workbook()
    sheet = book.active
    sheet.title = title[:31]
    sheet.append(headers)
    for cell in sheet[1]:
        cell.font = Font(bold=True)
    sheet.freeze_panes = "A2"
    return book, sheet


def _finish(book, sheet) -> bytes:
    for column in sheet.columns:
        sheet.column_dimensions[column[0].column_letter].width = 16
    buffer = io.BytesIO()
    book.save(buffer)
    return buffer.getvalue()


def _local(value: Optional[datetime], zone):
    return as_utc(value).astimezone(zone) if value is not None else None


def trips_xlsx(db: Session, tenant: dict, trips: list[DispatchTrip], lang: str = "mn") -> bytes:
    lang = lang if lang in TRIP_HEADERS else "mn"
    zone = shift_service.zone_for(db, tenant)
    labels = LABELS[lang]
    equipment = {e.id: e.code for e in db.query(Equipment).filter_by(**scope(tenant)).all()}
    materials = {m.id: m for m in db.query(DispatchMaterial).filter_by(**scope(tenant)).all()}
    points = {p.id: p.name or p.code for p in db.query(DispatchPoint).filter_by(**scope(tenant)).all()}

    book, sheet = _book("Рейс" if lang == "mn" else "Trips", TRIP_HEADERS[lang])
    for trip in trips[:MAX_EXPORT_ROWS]:
        loaded = _local(trip.loaded_at, zone)
        dumped = _local(trip.dumped_at, zone)
        material = materials.get(trip.material_id)
        material_name = (material.name_en or material.name) if material and lang == "en" else (material.name if material else "")
        status = labels.get(trip.status, trip.status)
        if trip.lifecycle == "open" and trip.status != "void":
            status = f"{status} · {labels['open']}"
        sheet.append([
            loaded.strftime("%d.%m.%Y"),
            loaded.strftime("%H:%M"),
            dumped.strftime("%H:%M") if dumped else "",
            equipment.get(trip.truck_equipment_id, ""),
            trip.driver_name or "",
            equipment.get(trip.loader_equipment_id, ""),
            material_name,
            points.get(trip.dump_point_id, ""),
            trip.note or "",
            trip.seq,
            float(trip.nominal_t) if trip.nominal_t is not None else None,
            float(trip.cycle_min) if trip.cycle_min is not None else None,
            labels.get(trip.source, trip.source),
            status,
            ", ".join(trip.flags or []),
        ])
    return _finish(book, sheet)


def delays_xlsx(db: Session, tenant: dict, delays: list[DispatchDelay], shift, now: datetime, lang: str = "mn") -> bytes:
    lang = lang if lang in DELAY_HEADERS else "mn"
    zone = shift_service.zone_for(db, tenant)
    labels = LABELS[lang]
    equipment = {e.id: e.code for e in db.query(Equipment).filter_by(**scope(tenant)).all()}
    reasons = {r.id: r for r in db.query(DispatchDelayReason).filter_by(**scope(tenant)).all()}

    book, sheet = _book("Зогсолт" if lang == "mn" else "Delays", DELAY_HEADERS[lang])
    for row in delays[:MAX_EXPORT_ROWS]:
        started = _local(row.started_at, zone)
        ended = _local(row.ended_at, zone)
        reason = reasons.get(row.reason_id)
        reason_name = ((reason.name_en or reason.name) if lang == "en" else reason.name) if reason else ""
        minutes = None
        if shift is not None:
            minutes = round(rules.clipped_minutes(as_utc(row.started_at), as_utc(row.ended_at) if row.ended_at else None,
                                                  as_utc(shift.starts_at), min(as_utc(now), as_utc(shift.ends_at))), 1)
        sheet.append([
            started.strftime("%d.%m.%Y"),
            started.strftime("%H:%M"),
            ended.strftime("%H:%M") if ended else "",
            equipment.get(row.equipment_id, ""),
            reason_name,
            row.note or "",
            labels.get(row.category, row.category),
            minutes,
            row.recorded_by_name or "",
            labels.get(row.source, row.source),
            labels.get(row.status, row.status),
        ])
    return _finish(book, sheet)
