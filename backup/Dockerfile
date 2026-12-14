FROM postgres:18-bookworm@sha256:e742a2668255221388004f3a42b6150a2103f5054ab3a4a93ae9e4f01e551c35
ARG TARGETARCH
RUN test "$TARGETARCH" = "amd64"
ADD --checksum=sha256:e618162b8c48b42027460defcfebf68349011c99c65e263a9965623a035be48f --chmod=0755 https://github.com/aptible/supercronic/releases/download/v0.2.52/supercronic-linux-amd64 /usr/local/bin/supercronic
COPY --chmod=0755 backup.sh /usr/local/bin/servicedesk-backup
COPY --chmod=0755 entrypoint.sh /usr/local/bin/backup-entrypoint
COPY --chmod=0644 crontab /etc/backup/crontab
RUN chmod 0755 /etc/backup
ENV TZ=UTC BACKUP_DIR=/backups BACKUP_SCHEDULE_ENABLED=false
WORKDIR /backups
USER 1000:1000
ENTRYPOINT ["/usr/local/bin/backup-entrypoint"]
CMD []
