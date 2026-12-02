#!/usr/bin/env bash
set -euo pipefail

BACKUP_DIR="${BACKUP_DIR:-./backups}"
TIMESTAMP="$(date +%Y%m%d_%H%M%S)"
mkdir -p "$BACKUP_DIR"

docker exec jbh-postgres pg_dump -U "${POSTGRES_USER:-postgres}" "${POSTGRES_DB:-ai_job_hunter}" \
  | gzip > "${BACKUP_DIR}/ai_job_hunter_${TIMESTAMP}.sql.gz"

echo "Backup written to ${BACKUP_DIR}/ai_job_hunter_${TIMESTAMP}.sql.gz"
