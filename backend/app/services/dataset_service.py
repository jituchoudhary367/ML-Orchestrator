"""Dataset service — file upload, storage, analysis retrieval."""
import hashlib
import json
import logging
from pathlib import Path

from fastapi import UploadFile
from sqlalchemy.orm import Session

from app.database.models.dataset import Dataset
from config import settings

logger = logging.getLogger(__name__)


class DatasetService:
    def __init__(self, db: Session):
        self.db = db

    async def upload(self, project_id: str, file: UploadFile) -> Dataset:
        """Save uploaded CSV to disk and create a Dataset record."""
        upload_dir = Path(settings.UPLOAD_DIR) / project_id
        upload_dir.mkdir(parents=True, exist_ok=True)

        dest_path = upload_dir / file.filename
        content = await file.read()

        with open(dest_path, "wb") as f:
            f.write(content)

        # Sync to Supabase
        from app.services.storage_service import StorageService
        StorageService().upload_file(str(dest_path))

        file_size = len(content)

        # Calculate file hash for version tracking
        content_hash = hashlib.sha256(content).hexdigest()

        # Determine file type
        ext = file.filename.split(".")[-1].lower() if "." in file.filename else "csv"
        if ext not in ["csv", "xlsx", "parquet", "json"]:
            ext = "csv"

        # Check if identical dataset exists in project
        existing = self.db.query(Dataset).filter(
            Dataset.project_id == project_id,
            Dataset.content_hash == content_hash
        ).first()
        if existing:
            return existing

        # Quick row/col count
        row_count = None
        col_count = None
        columns = []
        try:
            import pandas as pd
            if ext == "csv":
                df = pd.read_csv(dest_path, nrows=5)
                row_count = sum(1 for _ in open(dest_path, errors="ignore")) - 1
            elif ext == "xlsx":
                df = pd.read_excel(dest_path, nrows=5)
                row_count = pd.read_excel(dest_path, usecols=[0]).shape[0]
            elif ext == "parquet":
                df = pd.read_parquet(dest_path)
                row_count = df.shape[0]
                df = df.head(5)
            elif ext == "json":
                df = pd.read_json(dest_path)
                row_count = df.shape[0]
                df = df.head(5)

            col_count = len(df.columns)
            columns = list(df.columns)
        except Exception as e:
            logger.warning(f"Could not quick-profile dataset {file.filename}: {e}")

        # Find previous version
        last_version_ds = self.db.query(Dataset).filter(
            Dataset.project_id == project_id,
            Dataset.filename == file.filename
        ).order_by(Dataset.version.desc()).first()
        
        new_version = (last_version_ds.version + 1) if last_version_ds else 1
        parent_id = last_version_ds.id if last_version_ds else None

        dataset = Dataset(
            project_id=project_id,
            filename=file.filename,
            file_path=str(dest_path),
            file_size=file_size,
            file_type=ext,
            content_hash=content_hash,
            version=new_version,
            parent_id=parent_id,
            row_count=row_count,
            column_count=col_count,
            profile_json=json.dumps({"columns": columns}),
        )
        self.db.add(dataset)
        self.db.commit()
        self.db.refresh(dataset)

        logger.info(f"Uploaded dataset {dataset.id} for project {project_id}")
        return dataset

    def get_by_project(self, project_id: str) -> Dataset | None:
        return (
            self.db.query(Dataset)
            .filter(Dataset.project_id == project_id)
            .order_by(Dataset.created_at.desc())
            .first()
        )

    def get_analysis(self, dataset_id: str) -> dict | None:
        dataset = self.db.query(Dataset).filter(Dataset.id == dataset_id).first()
        if not dataset or not dataset.profile_json:
            return None
        result = json.loads(dataset.profile_json)
        result["dataset_id"] = dataset_id
        return result

    def save_analysis(self, dataset_id: str, analysis: dict, target_column: str | None = None):
        dataset = self.db.query(Dataset).filter(Dataset.id == dataset_id).first()
        if dataset:
            if target_column:
                analysis["target_column"] = target_column
            dataset.profile_json = json.dumps(analysis, default=str)
            self.db.commit()
