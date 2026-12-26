#!/bin/sh
# Scheduled PostgreSQL backups (audit INF-13), run by the `backup` compose
# service. Writes a compressed custom-format dump every BACKUP_INTERVAL_SECONDS
# and deletes dumps older than BACKUP_RETENTION_DAYS.
#
# These dumps stay on this host. Copy BACKUP_DIR off-site (object storage,
# another machine) and rehearse a restore regularly:
#   pg_restore --clean --if-exists -d "$DB_NAME" /backups/<file>.dump
# APP_ENCRYPTION_KEYS must be stored separately: without them the encrypted
# columns in a dump cannot be read.
set -eu

interval="${BACKUP_INTERVAL_SECONDS:-86400}"
retention="${BACKUP_RETENTION_DAYS:-14}"

while :; do
    stamp="$(date -u +%Y%m%dT%H%M%SZ)"
    target="/backups/${PGDATABASE}-${stamp}.dump"
    if pg_dump --format=custom --compress=9 --file="${target}.partial"; then
        mv "${target}.partial" "${target}"
        echo "backup written: ${target}"
    else
        rm -f "${target}.partial"
        echo "backup FAILED at ${stamp}" >&2
    fi
    find /backups -name "${PGDATABASE}-*.dump" -mtime +"${retention}" -delete
    sleep "${interval}"
done
