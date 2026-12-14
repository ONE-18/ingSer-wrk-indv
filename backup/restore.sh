#!/usr/bin/env bash
# H6.3: restore only into a pre-created, explicitly marked temporary database.
set -Eeuo pipefail
exec 2>/dev/null
umask 077
export LC_ALL=C TZ=UTC
stage=arguments
target=-
basename=-
passfile=
log() {
    printf '%s stage=%s exit=%s target=%s file=%s\n' \
        "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$stage" "$1" "$target" "$basename"
}
cleanup() { if [[ -n $passfile ]]; then rm -f -- "$passfile"; fi; }
finish_error() {
    local rc=$1
    trap - ERR
    log "$rc" || :
    exit "$rc"
}
trap cleanup EXIT
trap 'finish_error $?' ERR
trap 'finish_error 130' INT
trap 'finish_error 143' TERM
trap 'finish_error 129' HUP
fail() { finish_error "$1"; }
# Do not read credentials or make any connection before these guards.
[[ $# == 3 ]] || fail 64
[[ $2 =~ ^h63_[0-9a-f]{32}$ && $3 == "$2" ]] || fail 64
target=$2
archive=$1
stage=config
[[ ${PGHOST:-db} == db && ${PGPORT:-5432} == 5432 && \
   ${PGUSER:-servicedesk_app} == servicedesk_app ]] || fail 64
# Discard all inherited libpq overrides, including service, passfile and options.
for variable in "${!PG@}"; do unset "$variable"; done
export PGHOST=db PGPORT=5432 PGUSER=servicedesk_app PGDATABASE=$target
export PGCONNECT_TIMEOUT=5
DB_PASSWORD_FILE=${DB_PASSWORD_FILE:-/run/secrets/app-db-password}
private_file() {
    [[ -f $1 && ! -L $1 && $(stat -c '%u:%a:%h' -- "$1") == "$UID:600:1" ]]
}
stage=directory
[[ -d /backups && ! -L /backups && $(realpath -e -- /backups) == /backups && \
   $(stat -c '%u:%a' -- /backups) == "$UID:700" ]] || fail 73
stage=archive
# Production archives stay at the root; synthetic copies stay out of retention.
if [[ $archive =~ ^/backups/servicedesk-[0-9]{8}T[0-9]{6}Z-[a-zA-Z0-9]{12}\.dump$ ]]; then
    :
elif [[ $archive == "/backups/$target/synthetic.dump" ]]; then
    [[ -d /backups/$target && ! -L /backups/$target && \
       $(stat -c '%u:%a' -- "/backups/$target") == "$UID:700" ]] || fail 65
else
    fail 65
fi
[[ $(realpath -e -- "$archive") == "$archive" ]] || fail 65
private_file "$archive" && private_file "$archive.sha256" || fail 65
[[ -s $archive ]] || fail 65
basename=${archive##*/}
stage=lock
if [[ -e /backups/.backup.lock || -L /backups/.backup.lock ]]; then
    private_file /backups/.backup.lock || fail 73
fi
# Same lock as H6.2; append-open never truncates an existing file.
exec 9>> /backups/.backup.lock
private_file /backups/.backup.lock || fail 73
if flock -n 9; then :; else fail 75; fi
stage=checksum
read -r digest _ < <(sha256sum -- "$archive")
[[ $digest =~ ^[0-9a-f]{64}$ ]] || fail 65
printf -v expected '%s  %s' "$digest" "$basename"
IFS= read -r marker < "$archive.sha256" || fail 65
[[ $marker == "$expected" && \
   $(stat -c '%s' -- "$archive.sha256") == $((${#expected} + 1)) ]] || fail 65
stage=validate
# No --dbname: read every archive item without connecting to any database.
timeout --kill-after=5s 120s pg_restore --file=/dev/null --exit-on-error \
    "$archive" >/dev/null
stage=credentials
[[ -f $DB_PASSWORD_FILE && ! -L $DB_PASSWORD_FILE && -r $DB_PASSWORD_FILE && \
   $(stat -c '%a' -- "$DB_PASSWORD_FILE") == 600 ]] || fail 78
# Match H6.2 secret files: permit one terminal LF, never embedded LF/CR or NUL.
if IFS= read -r -d '' password < "$DB_PASSWORD_FILE"; then fail 78; fi
password=${password%$'\n'}
[[ -n $password && $password != *$'\r'* && $password != *$'\n'* ]] || fail 78
password=${password//\\/\\\\}
password=${password//:/\\:}
passfile=$(mktemp /tmp/servicedesk-restore-pgpass.XXXXXXXXXXXX)
printf '%s:%s:%s:%s:%s\n' "$PGHOST" "$PGPORT" "$target" "$PGUSER" "$password" > "$passfile"
unset password
export PGPASSFILE=$passfile
stage=identity
# Static, read-only SQL; do not print the returned metadata.
metadata=$(timeout --kill-after=5s 10s psql -X -At --no-password \
    --dbname="$target" --set=ON_ERROR_STOP=1 --command="SELECT current_database(), current_user, pg_catalog.pg_get_userbyid(datdba), pg_catalog.shobj_description(oid, 'pg_database') FROM pg_catalog.pg_database WHERE datname = current_database();")
[[ $metadata == "$target|servicedesk_app|servicedesk_app|h63-recovery:${target#h63_}" ]] || fail 77
unset metadata
stage=restore
log 0
timeout --kill-after=5s 120s pg_restore --clean --if-exists --single-transaction \
    --exit-on-error --no-owner --no-privileges --no-password \
    --dbname="$target" "$archive" >/dev/null
stage=complete
log 0
