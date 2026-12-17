#!/bin/bash
# Replace everything in the app with what a backup holds.
#
#   scripts/restore.sh backups/daily/stet-2026-12-18.dump
#
# The backup is read into a separate database first, so a damaged file changes
# nothing. What the app holds now is saved to backups/ before it is replaced.

set -euo pipefail

if [[ $# -ne 1 || ! -f $1 ]]; then
    echo "Usage: scripts/restore.sh BACKUP_FILE" >&2
    exit 1
fi
backup=$(cd "$(dirname "$1")" && pwd)/$(basename "$1")
cd "$(dirname "$0")/.."

db() { docker compose exec -T -e PGOPTIONS="-c client_min_messages=warning" db "$@"; }
count() { db psql -U stet -XAtq -d "$1" -c "SELECT count(*) FROM $2" </dev/null; }
contents() {
    local words answers
    words=$(count "$1" term)
    answers=$(count "$1" review_log)
    echo "$words words and $answers answers"
}

docker compose up -d --wait db
db dropdb -U stet --if-exists --force stet_restored </dev/null
db createdb -U stet stet_restored </dev/null
echo "Reading $backup"
if ! db pg_restore -U stet -d stet_restored --exit-on-error <"$backup"; then
    db dropdb -U stet stet_restored </dev/null
    echo "That file can't be restored. Nothing changed." >&2
    exit 1
fi

in_backup=$(contents stet_restored)
in_app=$(contents stet)
echo "The backup holds $in_backup."
echo "The app holds $in_app."
read -r -p "Replace what's in the app with the backup? [y/N] " reply
if [[ $reply != [yY]* ]]; then
    db dropdb -U stet stet_restored </dev/null
    echo "Nothing changed."
    exit 1
fi

# From here on, start the app again whatever happens.
trap 'docker compose up -d' EXIT
docker compose stop app backup
mkdir -p backups
saved=backups/before-restore-$(date +%F-%H%M%S).dump
db pg_dump -U stet -d stet -Fc </dev/null >"$saved"
echo "Saved what the app held to $saved"
db psql -U stet -d postgres -Xq -v ON_ERROR_STOP=1 \
    -c "ALTER DATABASE stet RENAME TO stet_replaced; ALTER DATABASE stet_restored RENAME TO stet" \
    -c "DROP DATABASE stet_replaced" </dev/null
restored=$(contents stet)
echo "Restored $restored."
