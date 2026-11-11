"""
Idempotently create the Mine Dispatch sample site (Target Design v1):
a fluorspar open pit with 8 MT86 trucks, 3 SDLG excavators, a loader
and a dozer, its load and dump points, routes and load factors.

    python -m app.scripts.seed_dispatch_demo [--without-core]

Test users are created only when DISPATCH_DEMO_PASSWORD is set (8–128
characters): an administrator, a dispatcher, a shift supervisor and a
load checker, at the @fluorspar.test addresses below. The password is
never printed.

--without-core switches Core Intelligence off for the site, as for a
Dispatch-only customer.

Run it against a scratch or demo database only.
"""

from __future__ import annotations

import argparse
import os
from datetime import date

from app.auth.security import hash_password
from app.database import SessionLocal
from app.models.auth_company import Company
from app.models.company import CompanySettings
from app.models.dispatch import DispatchLoadFactor, DispatchMaterial, DispatchPoint, DispatchRoute
from app.models.equipment import Equipment
from app.models.mine import MineSettings
from app.models.user import User
from app.services.dispatch.defaults import ensure_defaults
from app.services.module_license_service import enable_module, suspend_module


COMPANY = "Жоншны уурхай ХХК"
COMPANY_EN = "Fluorspar Mine LLC"
MINE = "Төв карьер"
MINE_EN = "Central Pit"

USERS = (
    # email, name, role
    ("admin@fluorspar.test", "Д.Нямсүрэн", "Administrator"),
    ("dispatcher@fluorspar.test", "Г.Мөнх-Эрдэнэ", "Dispatcher"),
    ("supervisor@fluorspar.test", "Ц.Батболд", "Superintendent"),
    ("checker@fluorspar.test", "О.Сувд", "Load Checker"),
)

TRUCKS_WITHOUT_DRIVER_PHONE = {"MT86-01", "MT86-02"}

EQUIPMENT = (
    # code, model, class, dispatch role
    *((f"MT86-0{n}", "MT86", "haul_truck", "haul") for n in range(1, 9)),
    ("EX-01", "SDLG", "excavator", "load"),
    ("EX-02", "SDLG", "excavator", "load"),
    ("EX-03", "SDLG", "excavator", "load"),
    ("LG-01", "SDLG", "loader", "support"),
    ("BD-01", None, "dozer", "support"),
)

# code, kind, name, bench, materials, capacity, status, note
POINTS = (
    ("B12", "load", "Блок 12", "+1280", ("ore",), None, "active", None),
    ("B07", "load", "Блок 7", "+1295", ("waste",), None, "active", None),
    ("B15", "load", "Блок 15", "+1265", ("waste",), None, "active", None),
    ("B16", "load", "Блок 16", "+1265", ("waste",), None, "preparing", None),
    ("CRUSHER", "dump", "Бутлуур", None, ("ore",), 180, "active", None),
    ("ORE-STOCK", "dump", "Хүдрийн агуулах", None, ("ore",), None, "active", None),
    ("DUMP-1", "dump", "Хөрсний овоолго №1", None, ("waste",), None, "active", None),
    ("DUMP-2", "dump", "Хөрсний овоолго №2", None, ("waste",), None, "active", "Зүүн тал 85% дүүрсэн"),
    ("FUEL", "fuel", "Түлшний цэг", None, (), None, "active", None),
    ("WORKSHOP", "workshop", "Засварын газар", None, (), None, "active", None),
)

# road, from, to, km, cycle min, cycle max
ROUTES = (
    ("Зам №1", "B12", "CRUSHER", 2.4, 18, 45),
    ("Зам №2", "B07", "DUMP-2", 0.9, 9, 30),
    ("Зам №4", "B15", "DUMP-1", 2.6, 16, 45),
    ("Зам №3", "B12", "ORE-STOCK", 1.6, 14, 40),
)

# material, truck model, tonnes, valid from, source, trips
FACTORS = (
    ("ore", "MT86", 42, date(2026, 10, 15), "Туршилтын жинлэлт", 20),
    ("waste", "MT86", 38, date(2026, 10, 15), "Туршилтын жинлэлт", 20),
    ("low_grade", "MT86", 40, date(2026, 10, 15), "Тооцоолсон", None),
)


def _tenant(db) -> tuple[Company, CompanySettings, MineSettings]:
    company = db.query(CompanySettings).filter_by(company_name=COMPANY).first()
    if company is None:
        company = CompanySettings(
            company_name=COMPANY, company_name_en=COMPANY_EN, company_name_mn=COMPANY,
            timezone="Asia/Ulaanbaatar", language="Mongolian",
        )
        db.add(company)
        db.flush()
    mine = db.query(MineSettings).filter_by(company_id=company.id, mine_name=MINE).first()
    if mine is None:
        mine = MineSettings(
            company_id=company.id, mine_name=MINE, mine_name_en=MINE_EN, mine_name_mn=MINE,
            site_code="FLUORSPAR-DEMO", mine_type="Open pit (fluorspar)",
            shift_pattern="2 x 12-hour shifts", operating_hours="24/7", calendar_type="continuous",
        )
        db.add(mine)
        db.flush()
    auth = db.query(Company).filter_by(company_name=COMPANY, mine_name=MINE).first()
    if auth is None:
        auth = Company(company_name=COMPANY, mine_name=MINE, is_active=True)
        db.add(auth)
        db.flush()
    db.commit()
    return auth, company, mine


def _users(db, auth: Company, password: str) -> int:
    if not 8 <= len(password) <= 128:
        raise ValueError("DISPATCH_DEMO_PASSWORD must contain 8 to 128 characters.")
    created = 0
    for email, name, role in USERS:
        user = db.query(User).filter(User.email == email).first()
        if user is not None:
            if user.company_id != auth.id:
                raise RuntimeError(f"{email} already belongs to another tenant.")
            user.role, user.full_name, user.is_active = role, name, True
            continue
        db.add(User(
            company_id=auth.id, full_name=name, email=email,
            hashed_password=hash_password(password), role=role, is_active=True,
        ))
        created += 1
    db.commit()
    return created


def seed(db, *, without_core: bool = False, password: str | None = None) -> dict:
    auth, company, mine = _tenant(db)
    tenant = {"company_id": company.id, "mine_id": mine.id}
    scope = dict(tenant)

    enable_module(db, company.id, mine.id, "dispatch", notes="Dispatch sample site")
    if without_core:
        suspend_module(db, company.id, mine.id, "core", notes="Dispatch-only sample site")
    ensure_defaults(db, tenant)

    if db.query(DispatchMaterial).filter_by(**scope, code="low_grade").first() is None:
        db.add(DispatchMaterial(**scope, code="low_grade", name="Бага агуулгатай хүдэр",
                                name_en="Low-grade ore", kind="ore", is_active=False))
    for code, model, equipment_class, role in EQUIPMENT:
        row = db.query(Equipment).filter_by(**scope, code=code).first()
        if row is None:
            row = Equipment(**scope, code=code, model=model, equipment_class=equipment_class,
                            usage_meter="hours", is_active=True)
            db.add(row)
        row.dispatch_role = role
        row.has_driver_phone = role == "haul" and code not in TRUCKS_WITHOUT_DRIVER_PHONE
    db.commit()

    materials = {m.code: m.id for m in db.query(DispatchMaterial).filter_by(**scope)}
    points = {}
    for code, kind, name, bench, allowed, capacity, status, note in POINTS:
        row = db.query(DispatchPoint).filter_by(**scope, code=code).first()
        if row is None:
            row = DispatchPoint(
                **scope, code=code, kind=kind, name=name, bench=bench,
                allowed_material_ids=[materials[m] for m in allowed] or None,
                capacity_tph=capacity, status=status, status_note=note,
            )
            db.add(row)
            db.flush()
        points[code] = row.id
    for road, start, end, km, low, high in ROUTES:
        exists = db.query(DispatchRoute).filter_by(
            **scope, code=road, from_point_id=points[start], to_point_id=points[end],
        ).first()
        if exists is None:
            db.add(DispatchRoute(
                **scope, code=road, from_point_id=points[start], to_point_id=points[end],
                distance_km=km, cycle_min_minutes=low, cycle_max_minutes=high, is_active=True,
            ))
    for material, model, tonnes, valid_from, source, trips in FACTORS:
        exists = db.query(DispatchLoadFactor).filter_by(
            **scope, material_id=materials[material], truck_model=model, valid_from=valid_from, is_void=False,
        ).first()
        if exists is None:
            db.add(DispatchLoadFactor(
                **scope, material_id=materials[material], truck_model=model, tonnes=tonnes,
                valid_from=valid_from, source=source, sample_trips=trips,
                created_by_name="Seed", is_void=False,
            ))
    db.commit()

    users = _users(db, auth, password) if password else 0
    return {"company_id": company.id, "mine_id": mine.id, "users_created": users}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--without-core", action="store_true", help="switch Core Intelligence off for the site")
    args = parser.parse_args(argv)
    with SessionLocal() as db:
        result = seed(db, without_core=args.without_core, password=os.getenv("DISPATCH_DEMO_PASSWORD"))
    print(
        f"Dispatch sample site ready: company {result['company_id']}, mine {result['mine_id']}, "
        f"{result['users_created']} new test users"
        + (" (Core switched off)" if args.without_core else "")
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
