#!/usr/bin/env bash
# Logical archive validation is not a functional restore test.
set -Eeuo pipefail
exec 2>/dev/null
umask 077
export LC_ALL=C TZ=UTC
unset PGPASSWORD PGOPTIONS PGSERVICE PGSERVICEFILE PGHOSTADDR
BACKUP_DIR=${BACKUP_DIR:-/backups}
BACKUP_KEEP=${BACKUP_KEEP:-7}
BACKUP_MIN_FREE_MB=${BACKUP_MIN_FREE_MB:-128}
DB_PASSWORD_FILE=${DB_PASSWORD_FILE:-/run/secrets/app-db-password}
export PGHOST=${PGHOST:-db} PGPORT=${PGPORT:-5432}
export PGDATABASE=${PGDATABASE:-servicedesk} PGUSER=${PGUSER:-servicedesk_app}
export PGCONNECT_TIMEOUT=${PGCONNECT_TIMEOUT:-5}
stage=config
basename=-
logging=false
partial= passfile= toc= marker_tmp=
log() {
    local line
    printf -v line '%s stage=%s exit=%s file=%s' "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$stage" "$1" "$basename"
    printf '%s\n' "$line"
    if [[ $logging == true ]]; then printf '%s\n' "$line" >> "$BACKUP_DIR/backup.log"; fi
}
cleanup() {
    local path
    for path in "$partial" "$passfile" "$toc" "$marker_tmp"; do
        if [[ -n $path ]]; then rm -f -- "$path"; fi
    done
}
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
fail() { finish_error "$1"; }
uint() { [[ $1 =~ ^(0|[1-9][0-9]{0,8})$ ]]; }
# Only the accepted application identity; no administrator fallback.
[[ $# == 0 && $PGDATABASE == servicedesk && $PGUSER == servicedesk_app ]] || fail 64
uint "$BACKUP_KEEP" && (( BACKUP_KEEP >= 1 )) || fail 64
uint "$BACKUP_MIN_FREE_MB" || fail 64
uint "$PGCONNECT_TIMEOUT" && (( PGCONNECT_TIMEOUT >= 1 && PGCONNECT_TIMEOUT <= 120 )) || fail 64
uint "$PGPORT" && (( PGPORT >= 1 && PGPORT <= 65535 )) || fail 64
[[ $PGHOST =~ ^[a-zA-Z0-9_][a-zA-Z0-9_.-]*$ ]] || fail 64
stage=directory
[[ $BACKUP_DIR == /* && -d $BACKUP_DIR && ! -L $BACKUP_DIR ]] || fail 73
[[ $(cd -P -- "$BACKUP_DIR" && pwd) == "$BACKUP_DIR" ]] || fail 73
[[ $(stat -c '%u:%a' -- "$BACKUP_DIR") == "$UID:700" ]] || fail 73
private_file() {
    [[ -f $1 && ! -L $1 && $(stat -c '%u:%a:%h' -- "$1") == "$UID:600:1" ]]
}
# The private directory is the trust boundary; never truncate existing lock/log.
for name in .backup.lock backup.log; do
    path=$BACKUP_DIR/$name
    if [[ -e $path || -L $path ]]; then private_file "$path" || fail 73; fi
done
stage=lock
exec 9>> "$BACKUP_DIR/.backup.lock"
if flock -n 9; then :; else fail 75; fi
# Lock losers only write stdout, not the shared persistent log.
logging=true
: >> "$BACKUP_DIR/backup.log"
stage=space
read -r available block_size < <(stat -f -c '%a %S' -- "$BACKUP_DIR")
(( available * block_size >= BACKUP_MIN_FREE_MB * 1024 * 1024 )) || fail 73
stage=credentials
[[ -f $DB_PASSWORD_FILE && ! -L $DB_PASSWORD_FILE && -r $DB_PASSWORD_FILE ]] || fail 78
[[ $(stat -c '%a' -- "$DB_PASSWORD_FILE") == 600 ]] || fail 78
# Read through EOF without command substitution; a NUL delimiter is rejected.
if IFS= read -r -d '' password < "$DB_PASSWORD_FILE"; then fail 78; fi
password=${password%$'\n'}
[[ -n $password && $password != *$'\r'* && $password != *$'\n'* ]] || fail 78
password=${password//\\/\\\\}
password=${password//:/\\:}
passfile=$(mktemp /tmp/servicedesk-pgpass.XXXXXXXXXXXX)
printf '%s:%s:%s:%s:%s\n' "$PGHOST" "$PGPORT" "$PGDATABASE" "$PGUSER" "$password" > "$passfile"
unset password
export PGPASSFILE=$passfile
stage=dump
partial=$(mktemp "$BACKUP_DIR/.servicedesk-partial.XXXXXXXXXXXX")
nonce=${partial##*.}
basename=servicedesk-$(date -u +%Y%m%dT%H%M%SZ)-$nonce.dump
final=$BACKUP_DIR/$basename
[[ ! -e $final && ! -L $final && ! -e $final.sha256 && ! -L $final.sha256 ]] || fail 73
timeout --kill-after=5s 120s pg_dump --format=custom --no-password --lock-wait-timeout=5s --file="$partial"
stage=verify
[[ -s $partial ]] || fail 65
toc=$(mktemp /tmp/servicedesk-toc.XXXXXXXXXXXX)
timeout --kill-after=5s 120s pg_restore --list "$partial" > "$toc"
for table in users incidents comments; do
    grep -Eq "^[0-9]+; [0-9]+ [0-9]+ TABLE DATA public $table servicedesk_app$" "$toc" || fail 65
done
# No --dbname: render every archive item to /dev/null, never connect/restore.
timeout --kill-after=5s 120s pg_restore --exit-on-error --file=/dev/null "$partial"
read -r digest _ < <(sha256sum -- "$partial")
marker_tmp=$(mktemp "$BACKUP_DIR/.servicedesk-marker.XXXXXXXXXXXX")
printf '%s  %s\n' "$digest" "$basename" > "$marker_tmp"
stage=publish
# Hard links publish without replacing a preexisting path; marker comes last.
ln -- "$partial" "$final"
rm -- "$partial"
partial=
ln -- "$marker_tmp" "$final.sha256"
rm -- "$marker_tmp"
marker_tmp=
stage=verified
log 0
stage=retention
# A strict canonical checksum sidecar identifies complete task-owned archives.
# Corrupt/unverifiable candidates are kept, never counted or deleted.
verified_candidate() {
    local file=$1 line actual expected
    private_file "$file" && private_file "$file.sha256" || return 1
    [[ -s $file ]] || return 1
    read -r actual _ < <(sha256sum -- "$file") || return 1
    printf -v expected '%s  %s' "$actual" "${file##*/}"
    IFS= read -r line < "$file.sha256" || return 1
    [[ $line == "$expected" && $(stat -c '%s' -- "$file.sha256") == $((${#expected} + 1)) ]]
}
shopt -s nullglob
candidates=()
for file in "$BACKUP_DIR"/servicedesk-*.dump; do
    name=${file##*/}
    [[ $name =~ ^servicedesk-[0-9]{8}T[0-9]{6}Z-[a-zA-Z0-9]{12}\.dump$ ]] || continue
    if verified_candidate "$file"; then candidates+=("$name"); fi
done
if (( ${#candidates[@]} > BACKUP_KEEP )); then
    mapfile -t ordered < <(printf '%s\n' "${candidates[@]}" | sort -r)
    kept=1
    for name in "${ordered[@]}"; do
        file=$BACKUP_DIR/$name
        # Always keep the new valid copy, including after a clock correction.
        [[ $file != "$final" ]] || continue
        if (( kept < BACKUP_KEEP )); then
            kept=$((kept + 1))
        elif verified_candidate "$file"; then
            rm -- "$file.sha256"
            rm -- "$file"
        fi
    done
fi
stage=complete
log 0
