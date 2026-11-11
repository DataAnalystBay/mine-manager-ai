"""
Marks an approved shift report as changed (tech plan section 2.4).

After approval, trip and delay corrections still need a reason; each one
also sets the report's `changed_after_approval` and is listed in
`changes`. The approved snapshot is never rewritten, so the report shows
both. Kept apart from report_service so the trip and delay services can
call it without importing the whole report.
"""

from __future__ import annotations

from typing import Optional

from sqlalchemy.orm import Session

from app.models.dispatch_reports import DispatchShiftReport
from app.services.dispatch.common import iso, scope, utc_now


def mark_changed(
    db: Session,
    tenant: dict,
    shift_id: Optional[int],
    record_type: str,
    record_id: int,
    revision_id: Optional[int] = None,
) -> bool:
    """Record a change to an approved shift. Returns True when the report was approved."""

    if shift_id is None:
        return False
    report = db.query(DispatchShiftReport).filter_by(**scope(tenant), shift_id=shift_id, status="approved").first()
    if report is None:
        return False
    report.changed_after_approval = True
    report.changes = [
        *(report.changes or []),
        {"type": record_type, "id": record_id, "revision_id": revision_id, "at": iso(utc_now())},
    ]
    db.flush()
    return True
