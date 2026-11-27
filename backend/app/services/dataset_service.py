"""Dataset service — file upload, storage, analysis retrieval."""
import hashlib
import json
import logging
import re
from pathlib import Path

from fastapi import HTTPException, UploadFile
from sqlalchemy.orm import Session

from app.database.models.dataset import Dataset
from config import settings

logger = logging.getLogger(__name__)

MAX_UPLOAD_BYTES = 100 * 1024 * 1024  # 100 MB safety cap
_CHUNK_SIZE = 1024 * 1024             # 1 MB read chunks
_SAFE_FILENAME_RE = re.compile(r"[^A-Za-z0-9._\-]")


def sanitize_upload_filename(raw_name: str | None) -> str:
    """Strip any path components and unsafe characters from uploaded filenames."""
    base = Path(raw_name or "").name
    if not base or base in (".", ".."):
        raise HTTPException(status_code=400, detail="Invalid filename.")
    cleaned = _SAFE_FILENAME_RE.sub("_", base).lstrip(".")
    if not cleaned:
        raise HTTPException(status_code=400, detail="Invalid filename.")
    return cleaned[:160]


class DatasetService:
    def __init__(self, db: Session):
        self.db = db

    async def upload(self, project_id: str, file: UploadFile) -> Dataset:
        """Stream uploaded CSV to a path-traversal-safe location within size limits."""
        safe_project_id = _SAFE_FILENAME_RE.sub("_", Path(project_id).name)
        safe_filename = sanitize_upload_filename(file.filename)

        upload_root = Path(settings.UPLOAD_DIR).resolve()
        upload_dir = (upload_root / safe_project_id).resolve()
        if not upload_dir.is_relative_to(upload_root):
            raise HTTPException(status_code=400, detail="Invalid project upload path.")
        upload_dir.mkdir(parents=True, exist_ok=True)

        dest_path = (upload_dir / safe_filename).resolve()
        if not dest_path.is_relative_to(upload_dir):
            raise HTTPException(status_code=400, detail="Path traversal rejected.")

        hasher = hashlib.sha256()
        file_size = 0
        try:
            with open(dest_path, "wb") as f:
                while True:
                    chunk = await file.read(_CHUNK_SIZE)
                    if not chunk:
                        break
                    file_size += len(chunk)
                    if file_size > MAX_UPLOAD_BYTES:
                        f.close()
                        dest_path.unlink(missing_ok=True)
                        raise HTTPException(
                            status_code=413,
                            detail=f"File exceeds maximum allowed upload limit ({MAX_UPLOAD_BYTES // (1024 * 1024)} MB).",
                        )
                    hasher.update(chunk)
                    f.write(chunk)
        except HTTPException:
            raise
        except Exception as exc:
            dest_path.unlink(missing_ok=True)
            raise HTTPException(status_code=500, detail="Failed to store uploaded dataset.") from exc

        if file_size == 0:
            dest_path.unlink(missing_ok=True)
            raise HTTPException(status_code=400, detail="Uploaded file is empty.")

        # Sync to Supabase
        from app.services.storage_service import StorageService
        StorageService().upload_file(str(dest_path))

        content_hash = hasher.hexdigest()

        # Determine file type
        ext = safe_filename.split(".")[-1].lower() if "." in safe_filename else "csv"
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
            Dataset.filename == safe_filename
        ).order_by(Dataset.version.desc()).first()
        
        new_version = (last_version_ds.version + 1) if last_version_ds else 1
        parent_id = last_version_ds.id if last_version_ds else None

        dataset = Dataset(
            project_id=project_id,
            filename=safe_filename,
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
