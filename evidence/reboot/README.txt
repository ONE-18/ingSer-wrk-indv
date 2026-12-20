Reinicio — Reinicio real de la VM: fallo inicial, corrección y segundo ensayo

Entorno: 156.35.165.37, /home/uo283611/ingSer-wrk-indv.
Base previa: 97c222886cf69236e2c52f21a30f21aa17331985.

1. Fallo inicial y recuperación manual
before.json y boot-failure.json conservan el estado anterior y el fallo del
primer reinicio. La API no pudo montar /proc/1/net/dev; Prometheus quedó
detenido. manual-recovery.json acredita la recuperación posterior, no un
arranque automático correcto. No se atribuye el fallo a una actualización
o versión concreta sin prueba causal.

2. Corrección y regresión
Compose monta /proc/1/net en /run/system/network, en solo lectura. El
colector lee network/dev y selecciona SYSTEM_NETWORK_INTERFACE: eth0 por
defecto y enX0 en esta VM mediante el override privado. La interfaz ausente
marca la fuente como no disponible, sin cambiar a otra ni inventar cero.
El directorio también expone otros metadatos de red en solo lectura, no
consultados por el colector. No se añaden capacidades ni host networking.
test_network_source.py comprueba lectura RX/TX, ausencia de fuente,
selección explícita de interfaz y montaje del directorio en Compose.

3. Segundo reinicio: evidencia de arranque automático
retest-1/before.json y retest-1/after.json corresponden al segundo ensayo,
tras un reinicio manual de la VM. No se emitieron operaciones reparadoras
up/start/restart desde el agente después de ese reinicio.
- Boot ID previo: b48df16e-fa5c-4290-8b49-6681be237de9.
- Boot ID posterior: 78db2e83-ccdc-4ec0-8c39-1045f95ede10.
- Siete servicios healthy, mismos IDs y configuración entre snapshots.
- Huellas ordenadas de users/incidents/comments iguales; no es una prueba
  de todo el catálogo, secuencias o volúmenes externos.
- HTTPS con CA/SAN válidos en /health, /, Grafana y Alertmanager: 200.
- El resultado /health también verifica disponibilidad de PostgreSQL.

Cronología observada del 17/12/2026 (CET = UTC+01): inicio del sistema a
las 16:09:02 CET; contenedores lanzados entre 15:09:14.583 y 15:09:14.692 UTC.
La comprobación completa llegó aproximadamente 17 minutos después. Estos
StartedAt no identifican el instante de salud ni disponibilidad pública.
Sin observación continua no se declara downtime exacto ni RTO medido.

4. Reproducción de comprobaciones y límites
uv run --locked python -m pytest -q evidence/reboot/test_network_source.py
uv run --locked python scripts/reboot_check.py before --evidence-dir evidence/reboot/NUEVO-INTENTO
# Solo después de autorizar y realizar un reinicio manual:
uv run --locked python scripts/reboot_check.py after --evidence-dir evidence/reboot/NUEVO-INTENTO

El checker consulta estado y crea evidencia: no reinicia ni repara servicios,
ni sobrescribe snapshots. No debe repetirse un reboot solo para publicar.
Durante estos ensayos las copias automáticas estaban desactivadas; esta
evidencia no describe su programación actual ni verifica restauraciones.
Las configuraciones privadas se representan por huellas, sin exportar sus
valores. Los ensayos auxiliares de montaje quedan fuera de este bloque.
