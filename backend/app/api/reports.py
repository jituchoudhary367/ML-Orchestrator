"""
Reports API — generate, list, download, and schedule recurring reports.
"""
import json
import os
from datetime import datetime
from typing import Optional

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.database.models.user import User
from app.database.session import get_db
from app.api.rbac import get_current_user

router = APIRouter()


class ScheduleReportRequest(BaseModel):
    project_id: str
    interval_days: int = 7
    recipients: list[str] = []  # list of email addresses


@router.get("")
def list_reports(
    project_id: Optional[str] = None,
    skip: int = 0,
    limit: int = 20,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """List all generated reports. Files live in storage/reports/."""
    from config import settings
    reports_dir = os.path.join(settings.STORAGE_DIR, "reports")
    os.makedirs(reports_dir, exist_ok=True)

    files = []
    for fname in sorted(os.listdir(reports_dir), reverse=True):
        if not fname.endswith(".html"):
            continue
        parts = fname.replace(".html", "").split("_report_")
        if len(parts) == 2:
            pid, ts = parts
            if project_id and pid != project_id:
                continue
            fpath = os.path.join(reports_dir, fname)
            files.append({
                "id": fname,
                "project_id": pid,
                "filename": fname,
                "generated_at": ts,
                "size_bytes": os.path.getsize(fpath),
            })

    return {
        "total": len(files),
        "reports": files[skip : skip + limit],
    }


@router.post("/generate/{project_id}")
def generate_report(
    project_id: str,
    background_tasks: BackgroundTasks,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Trigger async report generation for a completed project."""
    background_tasks.add_task(_generate_report_task, project_id, db)
    return {"status": "generating", "project_id": project_id}


@router.get("/download/{filename}")
def download_report(
    filename: str,
    current_user: User = Depends(get_current_user),
):
    from config import settings
    fpath = os.path.join(settings.STORAGE_DIR, "reports", filename)
    if not os.path.exists(fpath):
        raise HTTPException(status_code=404, detail="Report not found")
    return FileResponse(fpath, media_type="text/html", filename=filename)


@router.post("/schedule")
def schedule_report(
    req: ScheduleReportRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    # Persisted as a simple metadata file for now (Celery Beat integration in Wave 4)
    from config import settings
    schedule_dir = os.path.join(settings.STORAGE_DIR, "report_schedules")
    os.makedirs(schedule_dir, exist_ok=True)
    schedule_file = os.path.join(schedule_dir, f"{req.project_id}.json")
    with open(schedule_file, "w") as f:
        json.dump({
            "project_id": req.project_id,
            "interval_days": req.interval_days,
            "recipients": req.recipients,
            "created_by": current_user.id,
            "created_at": datetime.utcnow().isoformat(),
        }, f)
    return {"status": "scheduled", "interval_days": req.interval_days}


def _generate_report_task(project_id: str, db: Session):
    """Background task to generate a project report."""
    try:
        from app.services.report_service import ReportService
        from app.database.session import SessionLocal
        bg_db = SessionLocal()
        try:
            svc = ReportService(bg_db)
            svc.generate_html_report(project_id)
        finally:
            bg_db.close()
    except Exception as e:
        import logging
        logging.getLogger(__name__).error(f"Report generation failed: {e}")
