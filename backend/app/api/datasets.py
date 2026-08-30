"""Datasets API routes — upload, analysis retrieval."""
import logging

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.schemas.dataset import DatasetAnalysisResponse, DatasetUploadResponse
from app.services.dataset_service import DatasetService
from app.services.project_service import ProjectService

logger = logging.getLogger(__name__)
router = APIRouter()

@router.get("", response_model=dict)
@router.get("/", response_model=dict)
def list_datasets(project_id: str | None = None, skip: int = 0, limit: int = 10, db: Session = Depends(get_db)):
    """List datasets, optionally filtered by project_id."""
    from app.database.models.dataset import Dataset
    dataset_service = DatasetService(db)
    query = dataset_service.db.query(Dataset)
    if project_id:
        query = query.filter(Dataset.project_id == project_id)
    total = query.count()
    datasets = query.order_by(Dataset.created_at.desc()).offset(skip).limit(limit).all()
    # Serialize to match what frontend expects
    datasets_data = [
        {
            "id": d.id,
            "project_id": d.project_id,
            "filename": d.filename,
            "file_size": d.file_size,
            "row_count": d.row_count,
            "column_count": d.column_count,
            "created_at": d.created_at.isoformat()
        }
        for d in datasets
    ]
    return {"datasets": datasets_data, "total": total}



@router.post("/upload", response_model=DatasetUploadResponse, status_code=201)
async def upload_dataset(
    project_id: str = Form(...),
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
):
    """Upload a CSV dataset and attach it to a project."""
    # Validate project exists
    project_service = ProjectService(db)
    project = project_service.get(project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")

    # Validate file type (MVP: CSV only)
    if not file.filename or not file.filename.lower().endswith(".csv"):
        raise HTTPException(
            status_code=400,
            detail="Only CSV files are supported in this MVP version. "
                   "Excel / Parquet / JSON support is on the roadmap.",
        )

    dataset_service = DatasetService(db)
    dataset = await dataset_service.upload(project_id, file)
    return dataset


@router.get("/{dataset_id}/analysis", response_model=DatasetAnalysisResponse)
def get_dataset_analysis(dataset_id: str, db: Session = Depends(get_db)):
    """Retrieve the Stage-3 data analysis report for a dataset."""
    dataset_service = DatasetService(db)
    analysis = dataset_service.get_analysis(dataset_id)
    if not analysis:
        raise HTTPException(status_code=404, detail="Dataset or analysis not found")
    return analysis
