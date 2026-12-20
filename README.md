# ServiceDesk

Aplicación de incidencias con API REST, interfaz web, PostgreSQL, HTTPS, monitorización, alertas y copias lógicas. El despliegue consta de siete servicios Docker Compose y mantiene los datos fuera de los contenedores.

## Documentación

- [Memoria técnica](docs/entrega/memoria.md) y [PDF](docs/entrega/memoria.pdf).
- [Informe de operación](docs/entrega/informe-operacion.md): ficha autónoma con salud, diagnóstico, alertas y recuperación.
- [Enunciado de la práctica](ingenieria-de-servicios-practica-individual-2026-2027.pdf).

El código y las evidencias complementan la memoria; no sustituyen los resultados observados ni acreditan ensayos que no se hayan ejecutado.

## Arquitectura e interfaces

```text
Navegador -> Nginx (HTTPS) -> API FastAPI -> PostgreSQL
                 |              |
                 |              +-> /metrics <- Prometheus <- Grafana
                 +-> Grafana           |
                 +-> Alertmanager <----+ -> notificaciones Telegram

Helper de backup -> PostgreSQL -> archivos locales y checksums
```

| Servicio | Función |
| --- | --- |
| `web` | Nginx, archivos estáticos, HTTPS y proxy. |
| `api` | Incidencias, comentarios, usuarios, salud y métricas. |
| `db` | PostgreSQL, base `servicedesk`, rol no administrador `servicedesk_app`. |
| `prometheus` | Scrapes y evaluación de reglas. |
| `grafana` | Dashboard de estado, tráfico, latencia y recursos observados. |
| `alertmanager` | Agrupación y envío de notificaciones. |
| `backup` | Copias custom, validación, retención y planificación. |

Instalación de la VM, accesible con VPN de Uniovi:

| Interfaz | URL |
| --- | --- |
| Aplicación | https://156.35.165.37/ |
| Swagger | https://156.35.165.37/docs |
| Salud | https://156.35.165.37/health |
| Grafana | https://156.35.165.37/grafana/ |
| Alertmanager | https://156.35.165.37/alertmanager/ |

Solo Nginx publica `80/443`. API, PostgreSQL y Prometheus permanecen internos. La selección de usuario en la interfaz identifica al autor del comentario, **no autentica ni aplica autorización**.

## Configuración

`compose.yaml` define el conjunto. Una única extensión `x-service` comparte reinicio y rotación de logs; los permisos, límites y healthchecks permanecen explícitos por servicio. `.env.example` documenta parámetros públicos, no credenciales.

| Parámetro | Uso |
| --- | --- |
| `SERVICE_USER` | UID:GID de API, monitorización y backup; la VM usa `1001:1001`. No altera la identidad específica de PostgreSQL o Nginx. |
| `PUBLIC_URL` | Origen HTTPS sin barra final; la VM usa `https://156.35.165.37`. |
| `WEB_BIND`, `WEB_PORT` | Dirección de publicación y puerto HTTP; HTTPS se publica en 443. |
| `TLS_KEY_GID` | Grupo adicional que permite leer la clave TLS privada 0640. |
| `SYSTEM_NETWORK_INTERFACE` | Interfaz concreta de la fuente proc; `enX0` en esta VM. |
| `DB_DATA_DIR` | Persistencia de PostgreSQL; conservar su destino durante actualizaciones. |
| `PROMETHEUS_DATA_DIR`, `GRAFANA_DATA_DIR`, `ALERTMANAGER_DATA_DIR` | Persistencia de monitorización. |
| `SYSTEM_FS_PATH` | Directorio de referencia para observar espacio; no representa todos los discos del host. |
| `BACKUP_DATA_DIR` | Directorio exclusivo de copias; distinto de los datos de PostgreSQL. |
| `BACKUP_SCHEDULE_ENABLED` | Planificación; predeterminado `false`, activado expresamente en esta instalación. |
| `BACKUP_MIN_FREE_MB` | Reserva previa al dump; no es una cuota dura de crecimiento. |

`PUBLIC_URL` no modifica los SAN ni la confianza del certificado. No trasladar un override de otra máquina sin revisar identidades, rutas y URLs. La configuración privada de la VM se conserva localmente; no forma parte del repositorio.

## Preparación de una instalación nueva

**No repetir este apartado para recuperar o actualizar una instalación existente.** Requiere Docker/Compose, uv, Python 3.12, OpenSSL, acceso privado a las credenciales y permisos adecuados para los destinos persistentes.

1. Clonar el repositorio en el único directorio de trabajo elegido y preparar `.env` a partir del ejemplo, adaptando IP, UID:GID, interfaz y rutas.
2. Crear los directorios de persistencia requeridos por los bind mounts. Los de monitorización deben ser escribibles por `SERVICE_USER`; el de backup debe ser privado 0700 y propiedad del usuario del helper. No cambiar propietarios de árboles ajenos.
3. Aprovisionar en `secrets/` los archivos privados declarados por Compose: `db-dev-password`, `grafana-admin-password`, `telegram-bot-token` y `telegram-chat-id`. El secreto lógico `db-password` referencia el archivo `db-dev-password`; su nombre no implica copiar credenciales de otra instalación. Los directorios son privados y las contraseñas/tokens no se imprimen ni se incluyen en `.env` o Git. No usar archivos vacíos como credenciales.
4. Generar TLS para la IP y nombre elegidos. El script conserva parejas existentes y no renueva automáticamente una pareja incompleta o inválida:

   ```bash
   uv sync --locked
   uv run --locked python scripts/create_dev_certificate.py \
     --hostname servicedesk.test --ip IP_REAL_DE_LA_VM
   ```

   Sustituir `IP_REAL_DE_LA_VM` por la IP efectiva. La clave es 0640 y su grupo debe corresponder a `TLS_KEY_GID`; el certificado público es 0644. Configurar aparte la resolución DNS y la confianza del cliente si se accede por nombre.

5. Iniciar únicamente PostgreSQL y preparar el rol de aplicación. El inicializador crea o conserva `secrets/app-db-password`, rechaza roles privilegiados y no requiere mostrar la contraseña administrativa:

   ```bash
   docker compose up -d --wait --wait-timeout 60 db
   uv run --locked python scripts/init_app_db.py
   ```

6. Aplicar el esquema **solo a la base nueva**, con el rol de aplicación:

   ```bash
   docker compose exec -T db psql -X -U servicedesk_app -d servicedesk \
     -v ON_ERROR_STOP=1 --single-transaction < schema.sql
   ```

   `schema.sql` no es un sistema de migraciones. No ejecutarlo como reparación de una base existente.

7. Validar y arrancar el proyecto, después de revisar los parámetros y permisos:

   ```bash
   docker compose config --quiet
   docker compose up -d --build
   docker compose ps
   ```

   El horario de copias no debe activarse por el mero hecho de completar el bootstrap: verificar recuperación y acordar la política antes de habilitarlo en una nueva instalación.

## Comprobaciones ordinarias

En la VM actual:

```bash
cd /home/uo283611/ingSer-wrk-indv
export CA="$PWD/secrets/tls/servicedesk.crt"
docker compose config --quiet
docker compose ps --format 'table {{.Service}}\t{{.State}}\t{{.Status}}'
curl --fail --silent --show-error --cacert "$CA" https://156.35.165.37/health
```

Esperado: siete servicios saludables y `{"status":"ok","database":"ok"}`. El [informe de operación](docs/entrega/informe-operacion.md) contiene el diagnóstico y la recuperación por componente. No reiniciar todo el conjunto para investigar un único fallo.

El certificado es autofirmado. Verificarlo con `--cacert`; no usar `-k` como prueba de seguridad. La publicación de puertos de Compose no acredita por sí sola el estado de todas las reglas de firewall.

## Actualizaciones

Revisar el diff y la compatibilidad de esquema, conservar configuración privada y datos, acordar una ventana y comprobar una copia recuperable. Las modificaciones locales impiden actualizar a ciegas: no resolverlas con `reset --hard`, `clean`, borrado de datos o sobrescritura de secretos.

La actualización aprobada debe conservar el proyecto `ingser` y los destinos persistentes. Tras incorporar únicamente la revisión elegida, validar con `docker compose config --quiet` y, si corresponde reconstruir, usar `docker compose up -d --build` para el proyecto completo. La dependencia declarada de `web` permite que Nginx vuelva a resolver la API tras una recreación gestionada por Compose. Un reinicio automático aislado en runtime no ofrece esa misma propagación.

Nunca usar `docker compose down -v`, volver a inicializar tablas o modificar `DB_DATA_DIR` como actualización ordinaria. Al terminar comprobar HTTPS, datos y salud, no solo el resultado del build.

## Monitorización, alertas y continuidad

- `/metrics` aporta contadores HTTP, histogramas de latencia, disponibilidad de BD y fuentes de recursos acotadas. Una fuente ausente no se sustituye por cero.
- `up` confirma scrape; `servicedesk_database_up` confirma `SELECT 1` cuando la API responde. No confundir caída de API con caída de BD.
- `monitoring/alerts.yml` define cinco alertas: API caída, BD no disponible, poco espacio, CPU sostenida y errores HTTP. El espacio corresponde al filesystem observado; la CPU y la red no se atribuyen exclusivamente a la aplicación.
- Backups: 03:00 UTC, hasta siete copias válidas, checksum y lectura completa. La retención preserva archivos no reconocidos o no verificables. No sustituye una copia fuera del host.
- `backup/restore.sh` restaura únicamente en una base lógica temporal protegida y precreada, mediante stdin al Bash del helper. No está instalado como un comando de la imagen y no sobrescribe la base principal.
- RPO 24 horas y RTO 30 minutos son objetivos. La copia de la VM no tiene un ensayo funcional de restauración acreditado; no se presenta la validación del archivo como tal.

## Evidencias y verificaciones

| Directorio | Contenido y límites |
| --- | --- |
| `evidence/load-test/` | Carga de solo lectura ejecutada en la VM. Etapas 5/10/20 RPS, 1.050 solicitudes sin errores. No demuestra capacidad máxima. |
| `evidence/incidents/` | Caídas y recuperación de API/BD, CPU regulada, espacio aislado y pruebas de reglas. Conserva también un intento de CPU abortado. |
| `evidence/reboot/` | Fallo inicial, recuperación manual y segundo reinicio real satisfactorio; no se declara downtime exacto sin observación continua. |
| `evidence/deployment/` | Comprobaciones de exposición, funcionalidad y activación de backups; cada registro describe su momento, no un estado perpetuo. |
| `evidence/recovery-history/` | Copia y restauración en un entorno anterior, con procedencia explícita. No acredita restauración de la copia actual de esta VM. |

Los JSON, logs y programas capturados conservan sus bytes y sus resultados medidos. Las rutas de salida de las herramientas actuales se adaptan a los nombres de directorio publicados. No se repiten ensayos ni se altera la evidencia para aparentar una validación nueva.

Los generadores de incidentes son procedimientos históricos con destinos y límites concretos, no tareas para ejecutar en un build o una revisión. Algunos pueden sobrescribir archivos si se reutilizan sin elegir una salida nueva. No lanzar carga, fallos, reinicios o restauraciones por consultar documentación.

### Pruebas focalizadas existentes

```bash
uv run --locked --group docs python -m pytest -q \
  scripts/test_render_markdown_pdf.py evidence/reboot/test_network_source.py
```

Las pruebas unitarias no sustituyen ensayos operativos. Las verificaciones externas que no viajan con el repositorio no deben presentarse como una suite disponible en el clon.

### Regenerar la memoria

El contenido visible parte exclusivamente de `docs/entrega/memoria.md`; el conversor aporta formato y enlaces, no prosa académica:

```bash
uv run --locked --group docs python scripts/render_markdown_pdf.py \
  --source docs/entrega/memoria.md --output docs/entrega/memoria.pdf
```

La portada contiene nombre, UO, IP y enlace de vídeo. Comprobar además los permisos de acceso del enlace y el máximo de cinco minutos indicado en el enunciado.
