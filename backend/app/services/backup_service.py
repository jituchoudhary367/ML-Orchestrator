"""Verifiable Backup & Restore Utility for ML Orchestrator AI.

Supports:
- Archiving storage artifacts (datasets, cleaned data, features, models, deployments, reports)
  with a SHA-256 integrity manifest.
- Exporting SQLite database file copies safely via SQLite's online backup API.
- Restoring and verifying checksum integrity against manifest.json.
"""
from __future__ import annotations

import hashlib
import json
import sqlite3
import tarfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def create_backup_bundle(
    *,
    storage_dir: str | Path,
    backup_output_dir: str | Path,
    sqlite_db_path: str | Path | None = None,
) -> dict[str, Any]:
    """Create a verifiable tar.gz backup bundle with SHA-256 manifest."""
    src_storage = Path(storage_dir).resolve()
    out_dir = Path(backup_output_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    bundle_path = out_dir / f"ml_orch_backup_{ts}.tar.gz"
    manifest: dict[str, Any] = {
        "created_at": datetime.now(timezone.utc).isoformat(),
        "storage_files": {},
        "sqlite_db": None,
    }

    with tarfile.open(bundle_path, "w:gz") as tar:
        if src_storage.exists():
            for fp in sorted(src_storage.rglob("*")):
                if fp.is_file():
                    rel = fp.relative_to(src_storage).as_posix()
                    manifest["storage_files"][rel] = {
                        "sha256": _sha256_file(fp),
                        "size_bytes": fp.stat().st_size,
                    }
                    tar.add(fp, arcname=f"storage/{rel}")

        if sqlite_db_path and Path(sqlite_db_path).exists():
            tmp_db = out_dir / f".tmp_backup_{ts}.db"
            src_conn = None
            dst_conn = None
            try:
                src_conn = sqlite3.connect(str(sqlite_db_path))
                dst_conn = sqlite3.connect(str(tmp_db))
                with dst_conn:
                    src_conn.backup(dst_conn)
                manifest["sqlite_db"] = {
                    "sha256": _sha256_file(tmp_db),
                    "size_bytes": tmp_db.stat().st_size,
                }
                tar.add(tmp_db, arcname="database/ml_orchestrator.db")
            finally:
                if dst_conn is not None:
                    dst_conn.close()
                if src_conn is not None:
                    src_conn.close()
                tmp_db.unlink(missing_ok=True)

        manifest_bytes = json.dumps(manifest, indent=2).encode("utf-8")
        import io
        info = tarfile.TarInfo(name="manifest.json")
        info.size = len(manifest_bytes)
        tar.addfile(info, io.BytesIO(manifest_bytes))

    return {
        "bundle_path": str(bundle_path),
        "bundle_sha256": _sha256_file(bundle_path),
        "files_backed_up": len(manifest["storage_files"]),
        "database_included": manifest["sqlite_db"] is not None,
    }


def restore_backup_bundle(
    *,
    bundle_path: str | Path,
    target_storage_dir: str | Path,
    target_sqlite_db_path: str | Path | None = None,
) -> dict[str, Any]:
    """Extract backup bundle and deterministically verify every file's SHA-256 against manifest."""
    bundle = Path(bundle_path).resolve()
    dst_storage = Path(target_storage_dir).resolve()
    dst_storage.mkdir(parents=True, exist_ok=True)

    with tarfile.open(bundle, "r:gz") as tar:
        # Guard against tar slip / path traversal
        for member in tar.getmembers():
            member_path = (dst_storage / member.name).resolve()
            if not member_path.is_relative_to(dst_storage):
                raise ValueError(f"Unsafe tar member path rejected: {member.name}")

        manifest_file = tar.extractfile("manifest.json")
        if manifest_file is None:
            raise ValueError("Backup bundle missing manifest.json")
        manifest = json.loads(manifest_file.read().decode("utf-8"))

        verified_files = 0
        for rel, expected in manifest.get("storage_files", {}).items():
            member = tar.getmember(f"storage/{rel}")
            out_fp = (dst_storage / rel).resolve()
            if not out_fp.is_relative_to(dst_storage):
                raise ValueError(f"Unsafe storage target path rejected: {rel}")
            out_fp.parent.mkdir(parents=True, exist_ok=True)
            src_f = tar.extractfile(member)
            assert src_f is not None
            data = src_f.read()
            actual_hash = hashlib.sha256(data).hexdigest()
            if actual_hash != expected["sha256"]:
                raise ValueError(f"Checksum mismatch restoring {rel}: {actual_hash} != {expected['sha256']}")
            out_fp.write_bytes(data)
            verified_files += 1

        db_restored = False
        if target_sqlite_db_path and manifest.get("sqlite_db"):
            db_member = tar.getmember("database/ml_orchestrator.db")
            src_db = tar.extractfile(db_member)
            assert src_db is not None
            db_bytes = src_db.read()
            actual_db_hash = hashlib.sha256(db_bytes).hexdigest()
            if actual_db_hash != manifest["sqlite_db"]["sha256"]:
                raise ValueError("Database backup checksum mismatch")
            Path(target_sqlite_db_path).parent.mkdir(parents=True, exist_ok=True)
            Path(target_sqlite_db_path).write_bytes(db_bytes)
            db_restored = True

    return {
        "verified_files": verified_files,
        "database_restored": db_restored,
        "status": "verified_and_restored",
    }
