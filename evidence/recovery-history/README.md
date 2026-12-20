# Procedencia de los registros históricos de recuperación

Estos registros se copiaron en solo lectura el 17 de diciembre de 2026 desde `/home/dev/ingSer/.git/` en `lxc-dev` para que la entrega no dependa de archivos ocultos que no viajan con Git. No contienen el dump ni sus credenciales. Son históricos del LXC, no pruebas repetidas en la VM Uniovi.

- `real-backup.log`: Copia, copia verificada y completada, 14/12/2026 10:20:01 UTC.
- `restore-from-backup.log`: Restauración, restauración de esa copia sobre destino aislado, 14/12/2026 11:47:45–46 UTC.
- `synthetic-restore.log`: Restauración, restauración de la pérdida sintética aislada, 14/12/2026 11:48:01 UTC.
- `measurement.json`: Medición, medición original y límites de RPO/RTO, 14/12/2026 12:01:54 UTC.

Los nombres de archivo y UUID son identificadores técnicos, no contraseñas. Los checksums acreditan integridad de las fuentes seleccionadas, no que una copia local actual cumpla RPO24h. La referencia a copias automáticas desactivadas correspondía al estado anterior a su activación en la VM el 17 de diciembre de 2026, documentada en `evidence/deployment/backup-activation.json`. Esa activación posterior no convierte estos registros históricos en una restauración de la copia actual de la VM.
