import os
import logging
from pathlib import Path
from typing import Optional

from supabase import create_client, Client
from config import settings

logger = logging.getLogger(__name__)

class StorageService:
    def __init__(self):
        self.url = settings.SUPABASE_URL
        self.key = settings.SUPABASE_KEY
        self.bucket = settings.SUPABASE_BUCKET
        self.client: Optional[Client] = None
        
        if self.url and self.key:
            try:
                self.client = create_client(self.url, self.key)
            except Exception as e:
                logger.error(f"Failed to initialize Supabase client: {e}")

    def _get_remote_path(self, local_path: str) -> str:
        """Convert a local path (e.g. ./storage/uploads/file.csv) to a remote path (uploads/file.csv)."""
        try:
            return Path(local_path).resolve().relative_to(Path(settings.STORAGE_DIR).resolve()).as_posix()
        except ValueError:
            # Fallback if it's not relative to STORAGE_DIR
            return Path(local_path).name

    def upload_file(self, local_path: str) -> bool:
        """Upload a local file to Supabase Storage."""
        if not self.client:
            logger.warning("Supabase client not initialized. Skipping upload.")
            return False
            
        try:
            remote_path = self._get_remote_path(local_path)
            with open(local_path, "rb") as f:
                res = self.client.storage.from_(self.bucket).upload(
                    file=f,
                    path=remote_path,
                    file_options={"upsert": "true"}
                )
            logger.info(f"Uploaded {local_path} to {remote_path} in {self.bucket}")
            return True
        except Exception as e:
            logger.error(f"Failed to upload {local_path} to Supabase: {e}")
            return False

    def download_file(self, local_path: str) -> bool:
        """Download a file from Supabase Storage to local disk if it doesn't exist locally."""
        # If it's already there locally (e.g. from a previous step), skip download
        if os.path.exists(local_path):
            return True
            
        if not self.client:
            logger.warning("Supabase client not initialized. Skipping download.")
            return False
            
        try:
            remote_path = self._get_remote_path(local_path)
            Path(local_path).parent.mkdir(parents=True, exist_ok=True)
            with open(local_path, "wb") as f:
                res = self.client.storage.from_(self.bucket).download(remote_path)
                f.write(res)
            logger.info(f"Downloaded {remote_path} to {local_path}")
            return True
        except Exception as e:
            logger.error(f"Failed to download {remote_path} from Supabase: {e}")
            return False
