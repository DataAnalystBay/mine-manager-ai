"""
Fuel monthly report and morning email (Target Design board 12).

Readable without logging in: a one-page monthly PDF for the director and
finance, a weekday morning email, and an alert for a new high case.
Every figure comes from records in the system. Cases marked restricted
are never included, and no person is named in a case title.
"""

from __future__ import annotations

import calendar
import html
import os
from datetime import date, datetime, timedelta
from io import BytesIO
from types import SimpleNamespace
from typing import Optional

from sqlalchemy.orm import Session

from app.models.company import CompanySettings
from app.models.fuel import FuelAnomaly, FuelTransaction
from app.models.mine import MineSettings
from app.services.fuel import action_service, anomaly_service, consumption, overview_service, reconciliation
from app.services.fuel.common import local_date, local_day_bounds, site_zone
from app.services.fuel.setup_service import get_settings, list_tanks

# Reports see what a superintendent sees: restricted cases stay out.
REPORT_READER = SimpleNamespace(id=None, role="Superintendent", company_id=None)

MN_MONTHS = ["1", "2", "3", "4", "5", "6", "7", "8", "9", "10", "11", "12"]
EN_MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September",
             "October", "November", "December"]
EN_SHORT = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]

CLASS_NAMES = {
    "mn": {"haul_truck": "Өөрөө буулгагч", "excavator": "Экскаватор", "loader": "Ачигч", "dozer": "Бульдозер",
           "light_vehicle": "Хөнгөн тэрэг", "other": "Бусад"},
    "en": {"haul_truck": "Haul truck", "excavator": "Excavator", "loader": "Loader", "dozer": "Dozer",
           "light_vehicle": "Light vehicle", "other": "Other"},
}

TEXT = {
    "mn": {
        "report_title": "ТҮЛШНИЙ САРЫН ТАЙЛАН",
        "generated": "Гаргасан {date}",
        "spend": "Зардал",
        "spend_line": "{litres} л · ₮{price} / л",
        "lph": "Цагийн зарцуулалт",
        "lph_line": "суурь {b} · {pct}",
        "lpt": "Тонн тутмын түлш",
        "lpt_line": "₮{cost} / тн",
        "no_tonnes": "үйлдвэрлэлийн тонн алга",
        "variance": "Тайлбаргүй зөрүү",
        "variance_line": "{litres} л · {state}",
        "within": "хязгаарт",
        "outside": "хязгаараас гадуур",
        "savings": "Баталгаажсан хэмнэлт",
        "savings_line": "{litres} л · {n} арга хэмжээ",
        "quality": "Өгөгдлийн чанар",
        "quality_line": "{n} бүртгэл",
        "events": "Гол үйл явдал",
        "no_events": "Энэ сард онцлох үйл явдал алга.",
        "by_class": "Ангиллаар",
        "cols": ["АНГИЛАЛ", "ЛИТР", "Л/ЦАГ", "СУУРИАС"],
        "footer": "Олгосон түлшээр тооцсон. Хэмнэлтийг менежер баталгаажуулсны дараа л оруулна. AI тайлбар санал төдий.",
        "event_delivery": "{supplier}-ийн {date}-ний хүлээн авалт {litres} л дутуу{claimed}.",
        "claimed": ", нэхэмжилсэн",
        "event_saving": "{title}: {litres} л хэмнэж, баталгаажуулсан.",
        "event_saving_cost": "{title}: ₮{cost} хэмнэж, баталгаажуулсан.",
        "event_night": "Шөнийн ээлж өдрийнхөөс цагт {pct}% илүү зарцуулсан.",
        "event_case": "{title} — шалгаж байна.",
        "subject": "Түлш · {date} · Анхаарах {n} зүйл",
        "subject_none": "Түлш · {date}",
        "yesterday": "Өчигдөр {litres} л олгосон",
        "yesterday_plan": " (төлөвлөгөө {plan} л)",
        "mtd": "Сарын эхнээс {spend}",
        "mtd_plan_below": ", төлөвлөгөөнөөс {pct}% бага",
        "mtd_plan_above": ", төлөвлөгөөнөөс {pct}% их",
        "case_open": "Нээлттэй.",
        "case_investigating": "Шалгаж байна.",
        "case_action": "{title} · {due}",
        "actions_line": "Арга хэмжээ: {open} нээлттэй, {overdue} хугацаа хэтэрсэн. Энэ сарын баталгаажсан хэмнэлт {saved}.",
        "open_app": "Mine Manager AI-д нээх",
        "morning_footer": "Ажлын өдөр бүр {time}-д илгээнэ. Тоо бүр системд байгаа бүртгэлээс.",
        "alert_subject": "Түлш · Анхааруулга · {title}",
        "alert_intro": "Өндөр ач холбогдолтой шинэ тохиолдол илэрлээ:",
        "alert_footer": "AI-ийн тайлбар санал төдий; ямар ч бүртгэл өөрчлөөгүй.",
        "monthly_subject": "Түлшний сарын тайлан · {month}",
        "monthly_body": "{month}-ийн түлшний сарын тайлан хавсралтад байна.",
        "titles": {
            "stock_short": "{tank} тооцоот үлдэгдлээс {litres} л дутуу хаагдсан",
            "stock_over": "{tank} тооцоот үлдэгдлээс {litres} л илүү хаагдсан",
            "lph": "{code} {since} өдрөөс хойш цагт {pct}% илүү түлш зарцуулж байна",
            "duplicate": "Давхардсан байж болзошгүй олголт · {code}",
            "meter_not_moving": "{code} мото цаг хөдлөхгүй байна",
            "meter_backwards": "{code} мото цаг буурсан",
            "meter_broken": "{code} мото цаг эвдэрсэн гэж бүртгэгдсэн",
            "telematics_mismatch": "{code} мото цаг телематикаас зөрж байна",
            "delivery_short": "Хүлээн авалт нэхэмжлэхээс {pct}% дутуу · {supplier}",
            "delivery_over": "Хүлээн авалт нэхэмжлэхээс {pct}% илүү · {supplier}",
            "late": "{date}: {count} олголт 24 цагаас хойш бүртгэгдсэн",
            "missing_dip": "{tank}: {days} өдөр хэмжилт хийгдээгүй",
        },
    },
    "en": {
        "report_title": "MONTHLY FUEL REPORT",
        "generated": "Generated {date}",
        "spend": "Spend",
        "spend_line": "{litres} L · ₮{price} / L",
        "lph": "Fuel per hour",
        "lph_line": "baseline {b} · {pct}",
        "lpt": "Fuel per tonne",
        "lpt_line": "₮{cost} / t",
        "no_tonnes": "no production tonnes",
        "variance": "Unexplained variance",
        "variance_line": "{litres} L · {state}",
        "within": "within tolerance",
        "outside": "outside tolerance",
        "savings": "Verified savings",
        "savings_line": "{litres} L · {n} actions",
        "quality": "Data quality",
        "quality_line": "{n} records",
        "events": "Key events",
        "no_events": "Nothing notable this month.",
        "by_class": "By class",
        "cols": ["CLASS", "LITRES", "L/H", "VS BASELINE"],
        "footer": "Based on fuel dispensed. Savings are included only after a manager signs them off. AI explanations are suggestions.",
        "event_delivery": "{supplier}'s delivery on {date} was {litres} L short{claimed}.",
        "claimed": "; claimed",
        "event_saving": "{title}: {litres} L saved and verified.",
        "event_saving_cost": "{title}: ₮{cost} saved and verified.",
        "event_night": "The night shift used {pct}% more fuel per hour than the day shift.",
        "event_case": "{title} — being checked.",
        "subject": "Fuel · {date} · {n} things to note",
        "subject_none": "Fuel · {date}",
        "yesterday": "Yesterday {litres} L dispensed",
        "yesterday_plan": " (plan {plan} L)",
        "mtd": "Month to date {spend}",
        "mtd_plan_below": ", {pct}% below plan",
        "mtd_plan_above": ", {pct}% above plan",
        "case_open": "Open.",
        "case_investigating": "Being checked.",
        "case_action": "{title} · {due}",
        "actions_line": "Actions: {open} open, {overdue} overdue. Verified savings this month {saved}.",
        "open_app": "Open Mine Manager AI",
        "morning_footer": "Sent every working day at {time}. Every figure comes from records in the system.",
        "alert_subject": "Fuel · Alert · {title}",
        "alert_intro": "A new high-priority case was found:",
        "alert_footer": "AI explanations are suggestions; no record was changed.",
        "monthly_subject": "Monthly fuel report · {month}",
        "monthly_body": "The monthly fuel report for {month} is attached.",
        "titles": {
            "stock_short": "{tank} closed {litres} L below book stock",
            "stock_over": "{tank} closed {litres} L above book stock",
            "lph": "{code} has used {pct}% more fuel per hour since {since}",
            "duplicate": "Possible duplicate fill · {code}",
            "meter_not_moving": "{code} hour meter not moving",
            "meter_backwards": "{code} hour meter went backwards",
            "meter_broken": "{code} hour meter marked broken",
            "telematics_mismatch": "{code} hour meter differs from telematics",
            "delivery_short": "Delivery {pct}% below invoice · {supplier}",
            "delivery_over": "Delivery {pct}% above invoice · {supplier}",
            "late": "{date}: {count} fills entered more than 24 h late",
            "missing_dip": "{tank}: no dip for {days} days",
        },
    },
}


def lang_of(value: Optional[str]) -> str:
    return "en" if str(value or "").lower().startswith("en") else "mn"


def num(value, digits: int = 0) -> str:
    if value is None:
        return "—"
    return f"{float(value):,.{digits}f}"


def money(value, lang: str) -> str:
    if value is None:
        return "—"
    if abs(value) >= 1_000_000:
        return f"₮{value / 1_000_000:,.1f} сая" if lang == "mn" else f"₮{value / 1_000_000:,.1f}M"
    return f"₮{value:,.0f}"


def signed(value, digits: int = 1, suffix: str = "") -> str:
    if value is None:
        return "—"
    sign = "+" if value > 0 else "−" if value < 0 else ""
    return f"{sign}{abs(value):,.{digits}f}{suffix}"


def month_label(first: date, lang: str) -> str:
    return f"{first.year} оны {MN_MONTHS[first.month - 1]}-р сар" if lang == "mn" else f"{EN_MONTHS[first.month - 1]} {first.year}"


def day_label(value, lang: str) -> str:
    if isinstance(value, str):
        value = date.fromisoformat(value[:10])
    return f"{value.month:02d}.{value.day:02d}" if lang == "mn" else f"{value.day} {EN_SHORT[value.month - 1]}"


def anomaly_title(kind: str, params: dict, lang: str) -> str:
    t = TEXT[lang]["titles"]
    p = params or {}
    if kind == "stock_variance":
        return t["stock_short" if (p.get("variance") or 0) < 0 else "stock_over"].format(tank=p.get("tank"), litres=num(abs(p.get("variance") or 0)))
    if kind == "lph_above_baseline":
        return t["lph"].format(code=p.get("code"), pct=num(p.get("pct")), since=day_label(p["since"], lang) if p.get("since") else "—")
    if kind == "possible_duplicate":
        return t["duplicate"].format(code=p.get("code"))
    if kind == "meter_problem":
        return t.get(p.get("flag") or "meter_not_moving", t["meter_not_moving"]).format(code=p.get("code"))
    if kind == "delivery_difference":
        key = "delivery_short" if (p.get("difference") or 0) < 0 else "delivery_over"
        return t[key].format(pct=num(abs(p.get("difference_pct") or 0), 1), supplier=p.get("supplier") or p.get("tank") or "—")
    if kind == "late_entry":
        return t["late"].format(date=day_label(p["date"], lang) if p.get("date") else "—", count=p.get("count"))
    if kind == "missing_dip":
        return t["missing_dip"].format(tank=p.get("tank"), days=p.get("days"))
    return kind


def site_names(db: Session, tenant: dict, lang: str) -> tuple[str, str]:
    company = db.query(CompanySettings).filter(CompanySettings.id == tenant["company_id"]).first()
    mine = db.query(MineSettings).filter(MineSettings.id == tenant["mine_id"]).first()
    company_name = (company and ((company.company_name_mn if lang == "mn" else company.company_name_en) or company.company_name)) or ""
    mine_name = (mine and ((mine.mine_name_mn if lang == "mn" else mine.mine_name_en) or mine.mine_name)) or ""
    return company_name, mine_name


# ------------------------------------------------------------
# Month figures
# ------------------------------------------------------------

def _class_rows(cons: dict) -> list[dict]:
    totals: dict[str, dict] = {}
    for unit in cons["units"]:
        entry = totals.setdefault(unit["equipment_class"], {"litres": 0.0, "rate_litres": 0.0, "hours": 0.0, "base": 0.0, "base_hours": 0.0})
        entry["litres"] += unit["litres"] or 0
        if unit["rate"] is not None and unit["hours"] and unit["usage_meter"] != "km":
            entry["rate_litres"] += unit["rate"] * unit["hours"]
            entry["hours"] += unit["hours"]
            if unit["baseline"]:
                entry["base"] += unit["baseline"] * unit["hours"]
                entry["base_hours"] += unit["hours"]
    counts = {c["equipment_class"]: c["units"] for c in cons["classes"]}
    rows = []
    for cls, v in sorted(totals.items(), key=lambda item: -item[1]["litres"]):
        rate = round(v["rate_litres"] / v["hours"], 1) if v["hours"] else None
        base = round(v["base"] / v["base_hours"], 1) if v["base_hours"] else None
        rows.append({
            "equipment_class": cls,
            "units": counts.get(cls, 0),
            "litres": round(v["litres"], 1),
            "rate": rate,
            "vs_baseline_pct": round((rate - base) / base * 100, 1) if rate is not None and base else None,
        })
    return [r for r in rows if r["litres"]]


def month_stock(db: Session, tenant: dict, first: date, last: date) -> dict:
    """Sum of daily stock variances in the month, leaving out days a
    manager closed as explained."""

    settings = get_settings(db, tenant)
    explained = {
        (a.subject_id, (a.params or {}).get("date"))
        for a in db.query(FuelAnomaly).filter(
            FuelAnomaly.company_id == tenant["company_id"],
            FuelAnomaly.mine_id == tenant["mine_id"],
            FuelAnomaly.kind == "stock_variance",
            FuelAnomaly.close_kind == "explained",
        )
    }
    variance = expected = 0.0
    periods = 0
    for tank in list_tanks(db, tenant, active_only=True):
        day = first
        while day <= last:
            entry = reconciliation.daily_reconciliation(db, tenant, tank.id, day)
            if entry is not None and (tank.id, day.isoformat()) not in explained:
                variance += entry["variance"]
                expected += entry["expected"]
                periods += 1
            day += timedelta(days=1)
    pct = round(variance / expected * 100, 2) if expected else None
    tolerance = float(settings.stock_tolerance_pct)
    return {
        "variance": round(variance, 1),
        "pct": pct,
        "periods": periods,
        "tolerance_pct": tolerance,
        "within": pct is not None and abs(pct) <= tolerance,
    }


def key_events(db: Session, tenant: dict, first: date, last: date, cons: dict, saved: dict, lang: str) -> list[str]:
    t = TEXT[lang]
    events: list[str] = []
    deliveries = (
        db.query(FuelAnomaly)
        .filter(
            FuelAnomaly.company_id == tenant["company_id"],
            FuelAnomaly.mine_id == tenant["mine_id"],
            FuelAnomaly.kind == "delivery_difference",
            FuelAnomaly.visibility != "restricted",
            FuelAnomaly.first_day >= first,
            FuelAnomaly.first_day <= last,
        )
        .all()
    )
    short = sorted((a for a in deliveries if (a.params or {}).get("difference", 0) < 0), key=lambda a: a.params["difference"])
    if short:
        a = short[0]
        claimed = any(r.savings_type == "one_off" for r in action_service.for_anomaly(db, tenant, a.id))
        events.append(t["event_delivery"].format(
            supplier=a.params.get("supplier") or a.params.get("tank"),
            date=day_label(a.params["date"], lang),
            litres=num(abs(a.params["difference"])),
            claimed=t["claimed"] if claimed else "",
        ))
    for row in sorted(saved["rows"], key=lambda r: -float(r.verified_cost or 0))[:1]:
        if row.verified_litres:
            events.append(t["event_saving"].format(title=row.title, litres=num(row.verified_litres)))
        elif row.verified_cost:
            events.append(t["event_saving_cost"].format(title=row.title, cost=num(row.verified_cost)))
    day_rate, night_rate = cons["day_night"]["day"], cons["day_night"]["night"]
    if day_rate and night_rate and night_rate > day_rate * 1.03:
        events.append(t["event_night"].format(pct=num((night_rate - day_rate) / day_rate * 100)))
    if len(events) < 3:
        open_cases = anomaly_service.list_anomalies(db, tenant, REPORT_READER, status="active")
        for case in open_cases:
            if case.severity == "high" and len(events) < 3:
                events.append(t["event_case"].format(title=anomaly_title(case.kind, case.params, lang)))
    return events[:3]


def monthly_data(db: Session, tenant: dict, first: date, now: datetime, lang: str = "mn") -> dict:
    first = first.replace(day=1)
    last = first.replace(day=calendar.monthrange(first.year, first.month)[1])
    zone = site_zone(get_settings(db, tenant).timezone)
    today = local_date(now, zone)
    last = min(last, today)
    ov = overview_service.overview(db, tenant, REPORT_READER, now, first)
    cons = consumption.consumption(db, tenant, first, last)
    saved = action_service.verified_in(db, tenant, first, last)
    stock = month_stock(db, tenant, first, last)
    company, mine = site_names(db, tenant, lang)
    return {
        "month": first.isoformat()[:7],
        "from": first,
        "to": last,
        "company": company,
        "mine": mine,
        "generated": today,
        "litres": ov["litres"],
        "spend": ov["spend"],
        "price_per_l": ov["price_per_l"],
        "plan": ov["plan"],
        "kpis": cons["kpis"],
        "stock": stock,
        "savings": {"count": saved["count"], "cost": saved["cost"], "litres": saved["litres"]},
        "quality": ov["quality"],
        "classes": _class_rows(cons),
        "events": key_events(db, tenant, first, last, cons, saved, lang),
        "language": lang,
    }


# ------------------------------------------------------------
# PDF
# ------------------------------------------------------------

def monthly_pdf(db: Session, tenant: dict, first: date, now: datetime, lang: str = "mn") -> bytes:
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    from app.services.report_localization import ensure_report_pdf_fonts

    data = monthly_data(db, tenant, first, now, lang)
    t = TEXT[lang]
    fonts = ensure_report_pdf_fonts("mn")  # DejaVu in both languages: it has the ₮ sign
    regular, bold = fonts["regular"], fonts["bold"]
    navy, muted, line = colors.HexColor("#10234f"), colors.HexColor("#475569"), colors.HexColor("#e2e8f0")

    def style(name, size, font=regular, color=colors.HexColor("#0f172a"), leading=None, **kw):
        return ParagraphStyle(name, fontName=font, fontSize=size, leading=leading or size * 1.3, textColor=color, **kw)

    s_kicker = style("kicker", 8, bold, muted)
    s_title = style("title", 20, bold, navy)
    s_sub = style("sub", 10, regular, muted)
    s_label = style("label", 8, bold, muted)
    s_value = style("value", 17, bold, navy)
    s_small = style("small", 8, regular, muted)
    s_h2 = style("h2", 12, bold, navy, spaceBefore=6)
    s_body = style("body", 10, regular)
    s_cell = style("cell", 9, regular)
    s_cell_b = style("cellb", 8, bold, muted)

    esc = html.escape
    k = data["kpis"]
    stock = data["stock"]
    saved = data["savings"]
    quality = data["quality"]

    def tile(label, value, line_text):
        return [Paragraph(esc(label), s_label), Paragraph(esc(value), s_value), Paragraph(esc(line_text), s_small)]

    tiles = [
        tile(t["spend"], money(data["spend"], lang) if data["spend"] is not None else "—",
             t["spend_line"].format(litres=num(data["litres"]), price=num(data["price_per_l"])) if data["price_per_l"] else ""),
        tile(t["lph"], f"{num(k['fleet_lph'], 1)} {'л/цаг' if lang == 'mn' else 'L/h'}" if k["fleet_lph"] is not None else "—",
             t["lph_line"].format(b=num(k["fleet_baseline"], 1), pct=signed(k["fleet_vs_pct"], 0, "%")) if k["fleet_baseline"] else ""),
        tile(t["lpt"], f"{num(k['haul_lpt'], 2)} {'л/тн' if lang == 'mn' else 'L/t'}" if k["haul_lpt"] is not None else "—",
             t["lpt_line"].format(cost=num(k["cost_per_tonne"])) if k["cost_per_tonne"] else t["no_tonnes"]),
        tile(t["variance"], signed(stock["pct"], 2, "%") if stock["pct"] is not None else "—",
             t["variance_line"].format(litres=signed(stock["variance"], 0), state=t["within"] if stock["within"] else t["outside"]) if stock["pct"] is not None else ""),
        tile(t["savings"], money(saved["cost"], lang),
             t["savings_line"].format(litres=num(saved["litres"]), n=saved["count"])),
        tile(t["quality"], f"{num(quality['passing_pct'])}%" if quality["passing_pct"] is not None else "—",
             t["quality_line"].format(n=num(quality["records"]))),
    ]
    grid = Table([tiles[0:3], tiles[3:6]], colWidths=[58 * mm] * 3)
    grid.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("BOX", (0, 0), (-1, -1), 0.5, line),
        ("INNERGRID", (0, 0), (-1, -1), 0.5, line),
        ("TOPPADDING", (0, 0), (-1, -1), 8),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
        ("LEFTPADDING", (0, 0), (-1, -1), 8),
    ]))

    class_rows = [[Paragraph(esc(c), s_cell_b) for c in t["cols"]]]
    names = CLASS_NAMES[lang]
    for row in data["classes"]:
        class_rows.append([
            Paragraph(esc(f"{names.get(row['equipment_class'], row['equipment_class'])} ({row['units']})"), s_cell),
            Paragraph(num(row["litres"]), s_cell),
            Paragraph(num(row["rate"], 1) if row["rate"] is not None else "—", s_cell),
            Paragraph(signed(row["vs_baseline_pct"], 0, "%") if row["vs_baseline_pct"] is not None else "—", s_cell),
        ])
    classes = Table(class_rows, colWidths=[78 * mm, 34 * mm, 30 * mm, 32 * mm])
    classes.setStyle(TableStyle([
        ("LINEBELOW", (0, 0), (-1, -1), 0.4, line),
        ("ALIGN", (1, 0), (-1, -1), "RIGHT"),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]))

    story = [
        Paragraph(esc(t["report_title"]), s_kicker),
        Paragraph(esc(month_label(data["from"], lang)), s_title),
        Paragraph(esc(f"{data['company']} · {data['mine']}  ·  {t['generated'].format(date=day_label(data['generated'], lang))}  ·  Mine Manager AI"), s_sub),
        Spacer(1, 8 * mm),
        grid,
        Spacer(1, 6 * mm),
        Paragraph(esc(t["events"]), s_h2),
    ]
    for event in data["events"] or [t["no_events"]]:
        story.append(Paragraph(f"• {esc(event)}", s_body))
    story += [Spacer(1, 4 * mm), Paragraph(esc(t["by_class"]), s_h2), classes, Spacer(1, 6 * mm), Paragraph(esc(t["footer"]), s_small)]

    buffer = BytesIO()
    doc = SimpleDocTemplate(
        buffer, pagesize=A4, leftMargin=16 * mm, rightMargin=16 * mm, topMargin=16 * mm, bottomMargin=16 * mm,
        title=f"{t['report_title']} · {data['month']}", author="Mine Manager AI",
    )
    doc.build(story)
    return buffer.getvalue()


def pdf_filename(first: date) -> str:
    return f"fuel_report_{first.isoformat()[:7]}.pdf"


# ------------------------------------------------------------
# Emails
# ------------------------------------------------------------

def app_url(path: str = "/app/fuel") -> str:
    base = (os.getenv("APP_BASE_URL") or os.getenv("FRONTEND_URL") or "http://localhost:5173").rstrip("/")
    return f"{base}{path}"


def _wrap_html(paragraphs: list[str], button: tuple[str, str], footer: str) -> str:
    body = "".join(f'<p style="margin:0 0 12px;font-size:15px;line-height:1.5;color:#0f172a">{p}</p>' for p in paragraphs)
    label, href = button
    return (
        '<div style="font-family:Inter,Segoe UI,Arial,sans-serif;max-width:560px">'
        f"{body}"
        f'<p style="margin:18px 0"><a href="{html.escape(href)}" style="background:#1d4ed8;color:#ffffff;padding:10px 16px;'
        f'border-radius:10px;text-decoration:none;font-weight:700">{html.escape(label)}</a></p>'
        f'<p style="margin:0;font-size:12px;color:#64748b">{html.escape(footer)}</p></div>'
    )


def morning_email(db: Session, tenant: dict, now: datetime, lang: str = "mn") -> dict:
    t = TEXT[lang]
    settings = get_settings(db, tenant)
    zone = site_zone(settings.timezone)
    today = local_date(now, zone)
    yesterday = today - timedelta(days=1)
    start, end = local_day_bounds(yesterday, zone)
    litres = sum(
        float(row.litres)
        for row in db.query(FuelTransaction).filter(
            FuelTransaction.company_id == tenant["company_id"],
            FuelTransaction.mine_id == tenant["mine_id"],
            FuelTransaction.txn_type == "fill",
            FuelTransaction.status != "void",
            FuelTransaction.occurred_at >= start,
            FuelTransaction.occurred_at < end,
        )
    )
    ov = overview_service.overview(db, tenant, REPORT_READER, now, yesterday.replace(day=1))
    plan = ov["plan"]

    lines: list[tuple[str, str]] = []  # (bold lead, rest)
    first_line = t["yesterday"].format(litres=num(litres))
    if plan["per_day"]:
        first_line += t["yesterday_plan"].format(plan=num(plan["per_day"]))
    mtd = t["mtd"].format(spend=money(ov["spend"], lang) if ov["spend"] is not None else f"{num(ov['litres'])} L")
    if plan["vs_pct"] is not None and abs(plan["vs_pct"]) >= 0.5:
        mtd += (t["mtd_plan_below"] if plan["vs_pct"] < 0 else t["mtd_plan_above"]).format(pct=num(abs(plan["vs_pct"])))
    lines.append((first_line, ". " + mtd + "."))

    cases = [a for a in anomaly_service.list_anomalies(db, tenant, REPORT_READER, status="active") if a.severity in ("high", "medium")][:3]
    for case in cases:
        state = t["case_investigating"] if case.status == "investigating" else t["case_open"]
        actions = [r for r in action_service.for_anomaly(db, tenant, case.id) if r.status in action_service.OPEN_STATUSES]
        extra = ""
        if actions and actions[0].due_date:
            extra = " " + t["case_action"].format(title=actions[0].title, due=day_label(actions[0].due_date, lang)) + "."
        lines.append((anomaly_title(case.kind, case.params, lang), ". " + state + extra))

    summary = action_service.summary(db, tenant, now)
    lines.append(("", t["actions_line"].format(open=summary["open"], overdue=summary["overdue"], saved=money(summary["verified_cost"], lang))))

    subject = (t["subject"].format(date=day_label(today, lang), n=len(cases)) if cases
               else t["subject_none"].format(date=day_label(today, lang)))
    footer = t["morning_footer"].format(time=settings.email_morning_time or "07:30")
    html_lines = [f"<strong>{html.escape(lead)}</strong>{html.escape(rest)}" if lead else html.escape(rest) for lead, rest in lines]
    text_lines = [f"{lead}{rest}" for lead, rest in lines]
    return {
        "subject": subject,
        "html": _wrap_html(html_lines, (t["open_app"], app_url("/app/fuel")), footer),
        "text": "\n\n".join(text_lines + [f"{t['open_app']}: {app_url('/app/fuel')}", footer]),
        "items": len(cases),
        "date": today,
    }


def alert_email(anomaly: FuelAnomaly, lang: str = "mn") -> dict:
    t = TEXT[lang]
    title = anomaly_title(anomaly.kind, anomaly.params, lang)
    link = app_url(f"/app/fuel/anomalies?id={anomaly.id}")
    return {
        "subject": t["alert_subject"].format(title=title),
        "html": _wrap_html([html.escape(t["alert_intro"]), f"<strong>{html.escape(title)}</strong>"], (t["open_app"], link), t["alert_footer"]),
        "text": f"{t['alert_intro']}\n\n{title}\n\n{t['open_app']}: {link}\n\n{t['alert_footer']}",
    }


def monthly_email(first: date, lang: str = "mn") -> dict:
    t = TEXT[lang]
    label = month_label(first, lang)
    return {
        "subject": t["monthly_subject"].format(month=label),
        "html": _wrap_html([html.escape(t["monthly_body"].format(month=label))], (t["open_app"], app_url("/app/fuel/report")), ""),
        "text": f"{t['monthly_body'].format(month=label)}\n\n{t['open_app']}: {app_url('/app/fuel/report')}",
    }
