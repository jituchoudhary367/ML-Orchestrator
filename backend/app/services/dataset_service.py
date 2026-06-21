"""Dataset service — file upload, storage, analysis retrieval."""
import json
import logging
import shutil
from pathlib import Path
from datetime import datetime

from fastapi import UploadFile
from sqlalchemy.orm import Session

from config import settings
from app.database.models.dataset import Dataset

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

        file_size = len(content)

        # Quick row/col count
        row_count = None
        col_count = None
        columns = []
        try:
            import pandas as pd
            df = pd.read_csv(dest_path, nrows=5)
            row_count = sum(1 for _ in open(dest_path)) - 1
            col_count = len(df.columns)
            columns = list(df.columns)
        except Exception as e:
            logger.warning(f"Could not quick-profile dataset: {e}")

        dataset = Dataset(
            project_id=project_id,
            file_name=file.filename,
            file_path=str(dest_path),
            file_size_bytes=file_size,
            row_count=row_count,
            col_count=col_count,
            columns_json=json.dumps(columns),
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
        if not dataset or not dataset.statistics_json:
            return None
        result = json.loads(dataset.statistics_json)
        result["dataset_id"] = dataset_id
        return result

    def save_analysis(self, dataset_id: str, analysis: dict, target_column: str | None = None):
        dataset = self.db.query(Dataset).filter(Dataset.id == dataset_id).first()
        if dataset:
            dataset.statistics_json = json.dumps(analysis, default=str)
            if target_column:
                dataset.target_column = target_column
            self.db.commit()
