"""
Read engine hours, mileage and fuel level from each mine's Wialon account.

Run every 15 minutes from the server's scheduler (cron or Windows Task
Scheduler), next to fuel_notifications. Needs the server setting
FUEL_CONNECTOR_KEY (the key the Wialon tokens were saved with). A time
already stored for a machine is skipped, so repeated runs are safe.

    python -m app.scripts.fuel_connectors
"""

from __future__ import annotations

import argparse
import sys

from fastapi import HTTPException

from app.database import SessionLocal
from app.services.fuel import connector_service
from app.services.fuel.common import utc_now
from app.services.module_license_service import is_module_enabled


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.parse_args(argv)

    now = utc_now()
    failed = 0
    with SessionLocal() as db:
        tenants = [t for t in connector_service.connector_tenants(db)
                   if is_module_enabled(db, t["company_id"], t["mine_id"], "fuel")]
        if not tenants:
            print("No mine has a Wialon connector switched on.")
            return 0
        for tenant in tenants:
            label = f"company {tenant['company_id']} / mine {tenant['mine_id']}"
            try:
                result = connector_service.sync(db, tenant, now)
            except HTTPException as exc:
                detail = exc.detail if isinstance(exc.detail, dict) else {"code": str(exc.detail)}
                print(f"{label}: failed · {detail.get('code')} · {detail.get('message', '')}")
                failed += 1
                continue
            unmatched = f" · not matched: {', '.join(result['unmatched'])}" if result["unmatched"] else ""
            print(f"{label}: {result['units']} units, {result['matched']} matched, {result['saved']} readings saved{unmatched}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
