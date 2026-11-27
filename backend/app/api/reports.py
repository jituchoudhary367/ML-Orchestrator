"""
Reports API — generate, list, download, and schedule recurring reports (RBAC + path-safe).
"""
import json
import os
from datetime import datetime
from pathlib import Path

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.api.rbac import (
    get_current_user,
    list_accessible_project_ids,
    require_data_scientist,
    verify_project_id_access,
)
from app.database.models.user import User
from app.database.session import get_db

router = APIRouter()


class ScheduleReportRequest(BaseModel):
    project_id: str
    interval_days: int = 7
    recipients: list[str] = []


@router.get("")
def list_reports(
    project_id: str | None = None,
    skip: int = 0,
    limit: int = 20,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """List generated reports scoped to accessible projects."""
    from config import settings
    if project_id:
        verify_project_id_access(db, project_id, current_user)
        allowed_set = {project_id}
    else:
        allowed_ids = list_accessible_project_ids(db, current_user)
        allowed_set = set(allowed_ids) if allowed_ids is not None else None

    reports_dir = Path(settings.STORAGE_DIR).resolve() / "reports"
    reports_dir.mkdir(parents=True, exist_ok=True)

    files = []
    for fname in sorted(os.listdir(reports_dir), reverse=True):
        if not fname.endswith(".html"):
            continue
        parts = fname.replace(".html", "").split("_report_")
        if len(parts) == 2:
            pid, ts = parts
            if allowed_set is not None and pid not in allowed_set:
                continue
            fpath = (reports_dir / fname).resolve()
            if not fpath.is_relative_to(reports_dir):
                continue
            files.append({
                "id": fname,
                "project_id": pid,
                "filename": fname,
                "generated_at": ts,
                "size_bytes": fpath.stat().st_size,
            })

    return {
        "total": len(files),
        "reports": files[skip : skip + limit],
    }


@router.post("/generate/{project_id}")
def generate_report(
    project_id: str,
    background_tasks: BackgroundTasks,
    current_user: User = Depends(require_data_scientist),
    db: Session = Depends(get_db),
):
    """Trigger async report generation for an accessible project."""
    verify_project_id_access(db, project_id, current_user, require_write=True)
    background_tasks.add_task(_generate_report_task, project_id, db)
    return {"status": "generating", "project_id": project_id}


@router.get("/download/{filename}")
def download_report(
    filename: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Download a report with strict path traversal prevention and project isolation."""
    from config import settings
    if Path(filename).name != filename or ".." in filename or "/" in filename or "\\" in filename:
        raise HTTPException(status_code=400, detail="Invalid report filename.")

    parts = filename.replace(".html", "").split("_report_")
    if len(parts) == 2:
        verify_project_id_access(db, parts[0], current_user)

    reports_dir = (Path(settings.STORAGE_DIR) / "reports").resolve()
    fpath = (reports_dir / filename).resolve()
    if not fpath.is_relative_to(reports_dir) or not fpath.is_file():
        raise HTTPException(status_code=404, detail="Report not found")
    return FileResponse(str(fpath), media_type="text/html", filename=filename)


@router.post("/schedule")
def schedule_report(
    req: ScheduleReportRequest,
    current_user: User = Depends(require_data_scientist),
    db: Session = Depends(get_db),
):
    verify_project_id_access(db, req.project_id, current_user, require_write=True)
    from config import settings
    safe_pid = Path(req.project_id).name
    schedule_dir = (Path(settings.STORAGE_DIR) / "report_schedules").resolve()
    schedule_dir.mkdir(parents=True, exist_ok=True)
    schedule_file = (schedule_dir / f"{safe_pid}.json").resolve()
    if not schedule_file.is_relative_to(schedule_dir):
        raise HTTPException(status_code=400, detail="Invalid project_id.")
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
        from app.database.session import SessionLocal
        from app.services.report_service import ReportService
        bg_db = SessionLocal()
        try:
            svc = ReportService(bg_db)
            svc.generate_html_report(project_id)
        finally:
            bg_db.close()
    except Exception as e:
        import logging
        logging.getLogger(__name__).error(f"Report generation failed: {e}")
