"""
Core Intelligence report uploads (the "Upload reports" page).

POST /upload/production | /fleet | /plant | /safety take one Excel or CSV
file and publish it in one step. Since Data Management Phase 1 they run
through the shared engine (app/services/data/batch_service.py):

* the same rules as before (required columns, numbers, ranges, no
  duplicate dates), and a file with any error is still rejected whole;
* the file is kept, the values each day had before are kept, and the
  upload can be undone from Data Management > Imports.

Tenant ownership comes only from the signed-in user.
"""

from pathlib import Path

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.auth.dependencies import get_current_user, require_report_uploader
from app.database import get_db
from app.models.user import User
from app.services.data import batch_service
from app.services.data.common import utc_now
from app.services.tenant_service import resolve_authenticated_tenant

router = APIRouter(
    prefix="/upload",
    tags=["Upload Reports"],
    dependencies=[Depends(get_current_user)],
)

UPLOAD_FOLDER = Path("uploads")
UPLOAD_FOLDER.mkdir(parents=True, exist_ok=True)


def resolve_upload_tenant(db: Session, current_user: User) -> dict:
    """The tenant for report uploads; the frontend never decides it."""

    tenant = resolve_authenticated_tenant(db=db, current_user=current_user)
    missing = [key for key in ("company_id", "mine_id", "company_name", "mine_name") if tenant.get(key) is None]
    if missing:
        raise HTTPException(status_code=500, detail="Authenticated tenant configuration is incomplete.")
    return tenant


def save_file(file: UploadFile, report_type: str) -> tuple[str, str, bytes]:
    """Keep a copy of the uploaded report in the uploads folder."""

    original = Path(file.filename or "report.xlsx").name
    safe_filename = f"{report_type.lower()}_{original}"
    file_path = UPLOAD_FOLDER / safe_filename
    try:
        raw = file.file.read(batch_service.files.MAX_BYTES + 1)
        file_path.write_bytes(raw)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Unable to save uploaded file: {exc}") from exc
    return safe_filename, str(file_path), raw


def _upload(report_type: str, file: UploadFile, db: Session, current_user: User) -> dict:
    tenant = resolve_upload_tenant(db=db, current_user=current_user)
    filename, file_path, raw = save_file(file=file, report_type=report_type)
    try:
        result = batch_service.upload_one_step(db, tenant, report_type, filename, raw, current_user, utc_now())
    except HTTPException:
        db.rollback()
        batch_service.log_upload(db, tenant, report_type, filename, current_user, "Failed")
        db.commit()
        raise
    return {
        "message": f"{report_type} report uploaded and synchronized successfully.",
        "filename": filename,
        "file_path": file_path,
        "company_id": int(tenant["company_id"]),
        "mine_id": int(tenant["mine_id"]),
        "company_name": tenant["company_name"],
        "mine_name": str(tenant["mine_name"]).strip(),
        **result,
    }


@router.post("/production", dependencies=[Depends(require_report_uploader)])
async def upload_production(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Upload a Production report (report_date, ore/waste plan and actual)."""
    return _upload("Production", file, db, current_user)


@router.post("/fleet", dependencies=[Depends(require_report_uploader)])
async def upload_fleet(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Upload a Fleet report (report_date, availability, utilization)."""
    return _upload("Fleet", file, db, current_user)


@router.post("/plant", dependencies=[Depends(require_report_uploader)])
async def upload_plant(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Upload a Plant report (report_date, throughput plan and actual, recovery)."""
    return _upload("Plant", file, db, current_user)


@router.post("/safety", dependencies=[Depends(require_report_uploader)])
async def upload_safety(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Upload a Safety report (report_date, incidents, near misses, critical risks, score)."""
    return _upload("Safety", file, db, current_user)


@router.get("/history")
def get_upload_history(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """The twenty most recent uploads for the signed-in user's site."""

    tenant = resolve_upload_tenant(db=db, current_user=current_user)
    rows = db.execute(
        text(
            """
            SELECT report_type, file_name, uploaded_by, status, uploaded_at
            FROM public.upload_logs
            WHERE company_id = :company_id
              AND mine_id = :mine_id
            ORDER BY uploaded_at DESC
            LIMIT 20
            """
        ),
        {"company_id": int(tenant["company_id"]), "mine_id": int(tenant["mine_id"])},
    ).mappings().all()
    return [
        {
            "report_type": row["report_type"],
            "file_name": row["file_name"],
            "uploaded_by": row["uploaded_by"],
            "status": row["status"],
            "uploaded_at": str(row["uploaded_at"]),
        }
        for row in rows
    ]
