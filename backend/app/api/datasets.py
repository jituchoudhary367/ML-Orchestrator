"""Datasets API routes — upload, analysis retrieval."""
import logging
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Form
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.services.dataset_service import DatasetService
from app.services.project_service import ProjectService
from app.schemas.dataset import DatasetUploadResponse, DatasetAnalysisResponse

logger = logging.getLogger(__name__)
router = APIRouter()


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
