"""
Switch a product module on for one mine (site).

Internal staff run this when a customer buys a module, e.g.:

    python -m app.scripts.enable_module \
        --company "Fluorspar Mine LLC" --mine "Main pit" --module fuel

Use --dry-run to check the names without writing anything.
"""

from __future__ import annotations

import argparse
import sys

from app.database import SessionLocal
from app.models.company import CompanySettings
from app.models.mine import MineSettings
from app.services.module_license_service import LICENSABLE_MODULES, enable_module


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--company", required=True, help="company_settings.company_name")
    parser.add_argument("--mine", required=True, help="mine_settings.mine_name")
    parser.add_argument("--module", required=True, choices=LICENSABLE_MODULES)
    parser.add_argument("--notes", default=None)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)

    with SessionLocal() as db:
        company = (
            db.query(CompanySettings)
            .filter(CompanySettings.company_name == args.company)
            .first()
        )
        if company is None:
            print(f"Company '{args.company}' not found in company_settings", file=sys.stderr)
            return 1

        mine = (
            db.query(MineSettings)
            .filter(
                MineSettings.company_id == company.id,
                MineSettings.mine_name == args.mine,
            )
            .first()
        )
        if mine is None:
            print(f"Mine '{args.mine}' not found for '{args.company}'", file=sys.stderr)
            return 1

        if args.dry_run:
            print(f"Would enable '{args.module}' for {company.company_name} / {mine.mine_name}")
            return 0

        row = enable_module(db, company.id, mine.id, args.module, notes=args.notes)
        print(
            f"Enabled '{row.module_key}' for {company.company_name} / {mine.mine_name} "
            f"(status {row.status})"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
