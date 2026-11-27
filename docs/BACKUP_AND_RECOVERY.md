# Backup & Recovery Runbook for ML Orchestrator AI

## 1. Scope & Frequency
| Component | Storage Mechanism | Recommended Frequency | Retention |
|---|---|---|---|
| PostgreSQL (`projects`, `agent_execution_records`, `evidence_records`, `claim_records`, `evaluation_*`, `observability_*`) | `pg_dump --format=custom` | Daily full + WAL archiving / 1h snapshot | 30 days |
| Artifact Storage (`uploads`, `cleaned`, `features`, `models`, `deployments`, `reports`) | Object storage / volume snapshot (`create_backup_bundle`) | Daily or post-release | 30 days |
| MLflow Metadata & Artifacts | PostgreSQL/SQLite backend + `/mlflow/artifacts` volume | Daily aligned with PostgreSQL | 30 days |
| Qdrant Vector Collection (`ml_orchestrator_runs`) | Qdrant collection snapshot API (`/collections/ml_orchestrator_runs/snapshots`) | Weekly / daily incremental | 14 days |
| Configuration & Secrets | Managed via Secrets Manager / Vault / K8s Secrets (never baked in Docker images) | Versioned on change | Encrypted |

## 2. Automated Verification Bundle (SQLite / Local Volume)
Use `app.services.backup_service.create_backup_bundle()` and `restore_backup_bundle()`, which verify SHA-256 checksums for every restored file and database image and block tar-slip path traversal.

## 3. PostgreSQL Production Backup & Restore Procedure
```bash
# Backup
pg_dump -Fc -U "$POSTGRES_USER" -h "$POSTGRES_HOST" "$POSTGRES_DB" > "mlorch_$(date +%Y%m%dT%H%M%SZ).dump"

# Restore into clean target DB
pg_restore --clean --if-exists -U "$POSTGRES_USER" -h "$POSTGRES_HOST" -d "$POSTGRES_DB" mlorch_YYYYMMDDTHHMMSSZ.dump
```

## 4. Qdrant Snapshot Procedure
```bash
curl -X POST "${QDRANT_URL}/collections/ml_orchestrator_runs/snapshots"
```

## 5. Known Limitations
- Docker Compose configuration is a single-host development/staging baseline and relies on named local volumes; production HA requires managed PostgreSQL (Multi-AZ), managed Redis with AOF persistence, remote object storage (S3/GCS), and external secrets injection.
- Live PostgreSQL `pg_dump` restore against AWS/managed RDS was not executed in this local sandbox; SQLite + artifact bundle backup & checksum-verified restore IS covered by automated tests in `backend/tests/test_hardening_suite.py`.
