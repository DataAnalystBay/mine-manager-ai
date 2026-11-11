"""
Mine Dispatch alerts and emails, run every minute by the server's
scheduler (cron or Windows Task Scheduler), the same way as
app/scripts/fuel_notifications.py.

For every mine with Dispatch switched on it:
  1. checks the alert rules against the records (raise / clear),
  2. sends the morning email once it is due (once per local day),
  3. emails new alerts whose rule has the email channel.

Safe to run often or late: durations come from the records, and the
send log stops any email going twice. Two runs never overlap: on
PostgreSQL a second run that starts while one is still going exits at
once. Without the MS_GRAPH_* settings nothing is sent and each attempt
is logged as skipped. See docs/dispatch/DISPATCH_NOTIFICATIONS.md.

    python -m app.scripts.dispatch_notifications             # do what is due
    python -m app.scripts.dispatch_notifications --dry-run   # only list it; changes nothing
    python -m app.scripts.dispatch_notifications --preview-morning out.html
                                                             # write today's morning email, send nothing
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from sqlalchemy import text

from app.database import SessionLocal
from app.services.dispatch import notification_service
from app.services.dispatch.common import utc_now

# Any fixed number; PostgreSQL advisory locks are per database.
LOCK_KEY = 704_455_101


def _lock(engine):
    """
    A connection holding the run lock, None when there is no lock to take
    (not PostgreSQL), or False when another run holds it. The lock lives
    on its own connection, so the sessions' commits never release it,
    and PostgreSQL drops it if the process dies.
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
    parser.add_argument("--preview-morning", metavar="FILE",
                        help="Write each mine's morning email (HTML) to FILE and send nothing")
    args = parser.parse_args(argv)

    now = utc_now()
    failed = 0
    with SessionLocal() as db:
        tenants = notification_service.dispatch_tenants(db)
        if not tenants:
            print("No mine has Mine Dispatch switched on.")
            return 0

        if args.preview_morning:
            pages = []
            for tenant in tenants:
                message = notification_service.morning_message(db, tenant, now)
                pages.append(f"<h2>{message['subject']}</h2>{message['html']}")
            db.rollback()
            Path(args.preview_morning).write_text("<meta charset='utf-8'>" + "<hr>".join(pages), encoding="utf-8")
            print(f"Morning email preview written to {args.preview_morning}; nothing was sent.")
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
                for result in results:
                    if result["kind"] == "alerts":
                        print(f"{label}: alerts raised {result['raised']}, cleared {result['cleared']}, open {result['open']}")
                        continue
                    print(f"{label}: {result['kind']} {result['key']} -> {result['status']}"
                          f" ({result.get('recipients', 0)} recipients)"
                          f"{' · ' + result['error'] if result.get('error') else ''}")
                    failed += result["status"] == "failed"
        finally:
            _unlock(lock)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
