#!/bin/bash
# Back up the database once a day. Runs in the stet-backup container, where
# /backups is the folder backups/daily.
#
# Each backup is restored into an empty scratch database and its answers are
# counted before it is kept, so every file in the folder is known to work.
# If the computer was asleep or off, the backup is made once it is back.

set -uo pipefail
export PGOPTIONS="-c client_min_messages=warning"

part=/backups/unfinished.part
scratch=stet_backup_check
keep_days=30

log() { echo "$(date '+%F %T') $*"; }

count() { psql -XAtq -d "$1" -c "SELECT count(*) FROM $2"; }

back_up() {
    local file=$1 before after restored words
    # You may be studying meanwhile, so count your answers before and after.
    before=$(count "$PGDATABASE" review_log) &&
        pg_dump -Fc -f "$part" &&
        after=$(count "$PGDATABASE" review_log) &&
        dropdb --if-exists --force "$scratch" &&
        createdb "$scratch" &&
        pg_restore --exit-on-error -d "$scratch" "$part" &&
        restored=$(count "$scratch" review_log) &&
        words=$(count "$scratch" term) &&
        dropdb "$scratch" || return 1
    if ((words == 0 || restored < before || restored > after)); then
        log "The restored copy has $words words and $restored answers, not $before to $after"
        return 1
    fi
    mv "$part" "$file" || return 1
    log "Backed up $words words and $restored answers to $(basename "$file")"
}

# Keep the last 30 days, and the first backup of each month for good.
prune() {
    local file day month="" oldest
    oldest=$(date -d "$keep_days days ago" +%F)
    for file in /backups/stet-????-??-??.dump; do
        day=${file#/backups/stet-}
        day=${day%.dump}
        if [[ ${day%-*} != "$month" ]]; then
            month=${day%-*}
        elif [[ $day < $oldest ]]; then
            rm -- "/backups/stet-$day.dump"
        fi
    done
}

while true; do
    # A study day starts at 4 a.m.
    file=/backups/stet-$(date -d '4 hours ago' +%F).dump
    if [[ -e $file ]]; then
        sleep 60
    elif back_up "$file"; then
        prune
    else
        log "The backup failed. Trying again in 5 minutes."
        sleep 300
    fi
done
