#!/usr/bin/env bash
set -euo pipefail
export TZ=UTC
# Both "backup" and the installed command explicitly request one manual run.
if (( $# )); then
    if [[ $1 == backup || $1 == /usr/local/bin/servicedesk-backup ]]; then
        shift
        exec /usr/local/bin/servicedesk-backup "$@"
    fi
    printf '%s stage=entrypoint exit=64\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)"
    exit 64
fi
case ${BACKUP_SCHEDULE_ENABLED:-false} in
    false)
        printf '%s stage=schedule-disabled exit=0\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)"
        exec sleep infinity
        ;;
    true)
        supercronic -test /etc/backup/crontab
        exec supercronic /etc/backup/crontab
        ;;
    *)
        printf '%s stage=schedule-invalid exit=64\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)"
        exit 64
        ;;
esac
