"""Datasets API routes — authenticated, tenant-isolated, bounded & path-safe uploads."""
import logging

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy.orm import Session

from app.api.rbac import (
    get_current_user,
    list_accessible_project_ids,
    require_data_scientist,
    verify_project_id_access,
)
from app.database.models.dataset import Dataset
from app.database.models.user import User
from app.database.session import get_db
from app.schemas.dataset import DatasetAnalysisResponse, DatasetUploadResponse
from app.services.dataset_service import DatasetService

logger = logging.getLogger(__name__)
router = APIRouter()


@router.get("", response_model=dict)
@router.get("/", response_model=dict)
def list_datasets(
    project_id: str | None = None,
    skip: int = 0,
    limit: int = 10,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """List datasets accessible to the current user, optionally filtered by project_id."""
    query = db.query(Dataset)
    if project_id:
        verify_project_id_access(db, project_id, current_user)
        query = query.filter(Dataset.project_id == project_id)
    else:
        allowed_ids = list_accessible_project_ids(db, current_user)
        if allowed_ids is not None:
            if not allowed_ids:
                return {"datasets": [], "total": 0}
            query = query.filter(Dataset.project_id.in_(allowed_ids))

    total = query.count()
    datasets = query.order_by(Dataset.created_at.desc()).offset(skip).limit(limit).all()
    datasets_data = [
        {
            "id": d.id,
            "project_id": d.project_id,
            "filename": d.filename,
            "file_size": d.file_size,
            "row_count": d.row_count,
            "column_count": d.column_count,
            "created_at": d.created_at.isoformat(),
        }
        for d in datasets
    ]
    return {"datasets": datasets_data, "total": total}


@router.post("/upload", response_model=DatasetUploadResponse, status_code=201)
async def upload_dataset(
    project_id: str = Form(...),
    file: UploadFile = File(...),
    current_user: User = Depends(require_data_scientist),
    db: Session = Depends(get_db),
):
    """Upload a CSV dataset securely and attach it to a project."""
    verify_project_id_access(db, project_id, current_user, require_write=True)

    if not file.filename or not file.filename.lower().endswith(".csv"):
        raise HTTPException(
            status_code=400,
            detail="Only CSV files are supported in this MVP version.",
        )

    dataset_service = DatasetService(db)
    dataset = await dataset_service.upload(project_id, file)
    return dataset


@router.get("/{dataset_id}/analysis", response_model=DatasetAnalysisResponse)
def get_dataset_analysis(
    dataset_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Retrieve the Stage-3 data analysis report for a dataset (tenant-isolated)."""
    dataset = db.query(Dataset).filter(Dataset.id == dataset_id).first()
    if not dataset:
        raise HTTPException(status_code=404, detail="Dataset or analysis not found")
    verify_project_id_access(db, dataset.project_id, current_user)

    dataset_service = DatasetService(db)
    analysis = dataset_service.get_analysis(dataset_id)
    if not analysis:
        raise HTTPException(status_code=404, detail="Dataset or analysis not found")
    return analysis
