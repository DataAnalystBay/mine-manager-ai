"""
Send the Fuel morning email, monthly PDF and high-case alerts that are due.

Run every 15 minutes from the server's scheduler (cron or Windows Task
Scheduler). Each mine's own settings decide what goes out and when; the
send log makes repeated runs safe. Without the MS_GRAPH_* settings
nothing is sent and each attempt is logged as skipped.

    python -m app.scripts.fuel_notifications            # send what is due
    python -m app.scripts.fuel_notifications --dry-run  # only list it
"""

from __future__ import annotations

import argparse
import sys

from app.database import SessionLocal
from app.services.fuel import notification_service
from app.services.fuel.common import utc_now


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--dry-run", action="store_true", help="List what is due without sending or logging")
    args = parser.parse_args(argv)

    now = utc_now()
    failed = 0
    with SessionLocal() as db:
        tenants = notification_service.fuel_tenants(db)
        if not tenants:
            print("No mine has Fuel Management switched on.")
            return 0
        for tenant in tenants:
            results = notification_service.run_tenant(db, tenant, now, dry_run=args.dry_run)
            label = f"company {tenant['company_id']} / mine {tenant['mine_id']}"
            if not results:
                print(f"{label}: nothing due")
            for result in results:
                print(f"{label}: {result['kind']} {result['period_key']} -> {result['status']}"
                      f" ({result['recipients']} recipients){' · ' + result['error'] if result.get('error') else ''}")
                failed += result["status"] == "failed"
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
