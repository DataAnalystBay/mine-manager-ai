"""
Data Management late-report emails, run every minute by the server's
scheduler (cron or Windows Task Scheduler), the same way as
app/scripts/fuel_notifications.py and app/scripts/dispatch_notifications.py.

For every mine with Data Management sources it emails the owner of each
source whose report is past its due time (daily: the next day at the due
time; monthly: the due day of the next month), once per late report.

Safe to run often or late: the send log stops any email going twice.
Two runs never overlap: on PostgreSQL a second run that starts while one
is still going exits at once. Without the MS_GRAPH_* settings nothing is
sent and each attempt is logged as skipped. See docs/data/DATA_NOTIFICATIONS.md.

    python -m app.scripts.data_notifications             # send what is due
    python -m app.scripts.data_notifications --dry-run   # only list it; changes nothing
"""

from __future__ import annotations

import argparse
import sys

from sqlalchemy import text

from app.database import SessionLocal
from app.services.data import notification_service
from app.services.data.common import utc_now

# Any fixed number; PostgreSQL advisory locks are per database.
LOCK_KEY = 704_455_202


def _lock(engine):
    """
    A connection holding the run lock, None when there is no lock to take
    (not PostgreSQL), or False when another run holds it.
    """

    if engine.dialect.name != "postgresql":
        return None
    connection = engine.connect()
    if connection.execute(text("SELECT pg_try_advisory_lock(:key)"), {"key": LOCK_KEY}).scalar():
        return connection
    connection.close()
    return False


def _unlock(connection) -> None:
    if connection:
        connection.execute(text("SELECT pg_advisory_unlock(:key)"), {"key": LOCK_KEY})
        connection.close()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--dry-run", action="store_true", help="List what is due without changing or sending anything")
    args = parser.parse_args(argv)

    now = utc_now()
    failed = 0
    with SessionLocal() as db:
        tenants = notification_service.data_tenants(db)
        if not tenants:
            print("No mine has Data Management sources yet.")
            return 0

        lock = _lock(db.get_bind()) if not args.dry_run else None
        if lock is False:
            print("Another run is still going; this one stops.")
            return 0
        try:
            for tenant in tenants:
                label = f"company {tenant['company_id']} / mine {tenant['mine_id']}"
                try:
                    results = notification_service.run_tenant(db, tenant, now, dry_run=args.dry_run)
                except Exception as exc:  # one mine's failure must not stop the others
                    db.rollback()
                    print(f"{label}: failed ({exc})")
                    failed += 1
                    continue
                if not results:
                    print(f"{label}: nothing late")
                for result in results:
                    print(f"{label}: {result['source']} {result['period']} -> {result['status']}"
                          f" ({result.get('recipients', 0)} recipients)"
                          f"{' · ' + result['error'] if result.get('error') else ''}")
                    failed += result["status"] == "failed"
        finally:
            _unlock(lock)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
