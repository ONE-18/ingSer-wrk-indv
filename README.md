# ServiceDesk — Ingeniería de Servicios

Proyecto de clase en `/home/dev/ingSer`, lxc-dev. Se conserva la arquitectura de la guía y la implementación más sencilla que cumple el alcance acordado, sin infraestructura de producción por defecto.

## Estado y alcance

H1.2 aceptado con alcance documental, no como prueba de despliegue. H2.1 incorpora el rol técnico PostgreSQL, configuración SQLAlchemy síncrona y la primera migración Alembic de `incidents`. Todavía no hay endpoints POST/GET, web, usuarios ni comentarios; no se adelantan H2.2 ni H3. La portabilidad a la VM y la recuperación completa siguen pendientes de sus objetivos.

Decisiones del usuario (2026-12-11): sin autenticación, autorización, sesiones ni roles de acceso de la aplicación. Cualquiera con conectividad podrá usarla cuando exista. El rol técnico de base de datos no representa usuarios del dominio. Docker/Compose está permitido en lugar de unidades systemd propias. Desarrollo en lxc-dev; despliegue futuro en la VM desde Git, con preparación manual previa de Docker/Compose, Python/uv para estas herramientas, configuración, secretos, almacenamiento y TLS cuando corresponda. Git no transporta archivos privados.

Seguimiento vigente: Project Viewer, https://project-viewer.proxlocal.duckdns.org/projects/ingSer-wrk-indv. PLAN.md, DECISIONES.md y docs/arquitectura-guia.md son apoyo histórico ignorado; prevalecen las decisiones actuales de Project Viewer. Se conserva `*.md` con la única excepción `!README.md`. Los commits se avisan solo en la conversación; no se publica código ni se hace push/merge sin su autorización.

## PostgreSQL único y preparación manual

Compose contiene únicamente `db`, PostgreSQL18 fijado por digest, con healthcheck y persistencia en `data/dev/postgres` (parametrizable mediante `DB_DATA_DIR`). No hay puertos publicados, perfiles, anchors ni otra instancia para tests. El secreto administrador existente es `secrets/db-dev-password`, montado como `/run/secrets/db-password`; no leerlo, imprimirlo ni versionarlo. `pg_isready` prueba disponibilidad, no CRUD ni recuperación.

En otra copia/VM se deben preparar **antes** del arranque el directorio de datos y el secreto administrador local: directorio `secrets`0700 y archivo0600, con un valor privado nuevo entregado fuera de Git. No copiar los datos existentes ni ejecutar inicializaciones sobre otros proyectos. El bootstrap de aplicación exige ese directorio privado y un PostgreSQL ya healthy; usa `docker compose exec -T db psql` por socket, sin necesitar leer el secreto administrador.

```bash
cd /home/dev/ingSer                    # o raíz del clon en la VM Linux
export PATH="$HOME/.local/bin:$PATH"
export UV_PYTHON_DOWNLOADS=never
uv sync --locked --offline --python /usr/bin/python3
uv lock --check --offline --python /usr/bin/python3
docker compose config --quiet
docker compose up -d --no-recreate --pull never --wait db
uv run --locked --offline --python /usr/bin/python3 python scripts/init_app_db.py

# Solo para herramientas ejecutadas en el host Linux: IP bridge privada actual.
# No publica 5432, no modificar Compose para migrar.
DB_CONTAINER=$(docker compose ps -q db)
export DB_HOST=$(docker inspect --format '{{range .NetworkSettings.Networks}}{{.IPAddress}}{{end}}' "$DB_CONTAINER")
uv run --locked --offline --python /usr/bin/python3 alembic upgrade head
uv run --locked --offline --python /usr/bin/python3 alembic current
uv run --locked --offline --python /usr/bin/python3 alembic check
```

Python3.12 y dependencias ya fijadas en `uv.lock`, entorno local `.venv`. El modo offline requiere disponer previamente de la imagen fijada y de los paquetes del lockfile en la caché: una máquina nueva sin ellos necesita prepararlos expresamente, no eliminar `--locked` ni descargar otro Python automáticamente. La IP bridge se resuelve en cada arranque; el acceso directo desde host se documenta para Linux/VM Linux y no presupone equivalencia en Docker Desktop.

### Identidad y secreto de aplicación

`init_app_db.py` crea exclusivamente `servicedesk_app` con LOGIN, NOSUPERUSER, NOCREATEDB, NOCREATEROLE, NOREPLICATION y NOBYPASSRLS, sin membresías. Le concede CONNECT a `servicedesk` y USAGE/CREATE a `public`; será propietario de sus tablas y secuencia, no administrador del servidor ni propietario de la base/esquema. La misma identidad ejecuta Alembic y SQLAlchemy: no existe un rol adicional de migraciones.

El script genera una vez `secrets/app-db-password`0600 dentro del directorio0700, sin imprimirlo ni colocarlo en argumentos/URLs. `psql` cifra la contraseña al establecerla. Una repetición conserva valor y archivo, valida la conexión con ese secreto antes de ampliar permisos y no rota contraseñas. Rechaza un rol existente privilegiado/con membresías, sin secreto local o con un secreto que no autentica. Si falla una preparación parcial, revisar manualmente el caso; no borrar el rol ni sobrescribir el secreto para forzar su continuación.

`app/db.py` construye un objeto SQLAlchemy `URL`, no concatena credenciales. Crea motores síncronos con parámetros de SQL ocultos, logging SQL desactivado, conexión acotada y sesión horaria UTC; importar el módulo no abre conexiones. No contiene credenciales ni usa `postgres` como fallback.

| Variable | Predeterminado | Uso |
| --- | --- | --- |
| `DB_HOST` | `db` | Nombre interno para la futura API contenerizada; IP bridge solo en herramientas del host |
| `DB_PORT` | `5432` | Puerto interno, no publicación en host |
| `DB_NAME` | `servicedesk` | Base del proyecto |
| `DB_USER` | `servicedesk_app` | Único rol admitido por esta configuración; rechaza `postgres` y otros |
| `DB_PASSWORD_FILE` | `<raíz del proyecto>/secrets/app-db-password` | Archivo privado local; en futuro contenedor indicar su ruta de montaje |

No incluir contraseñas en `.env`, URLs, logs o comandos. `.env.example` solo ilustra la ruta de datos de Compose; las variables de las herramientas del host se exportan explícitamente. Datos, secretos, entornos, informes y evidencias privadas están excluidos de Git; `.dockerignore` tampoco incorpora secretos al contexto de imagen. Aún no se construye ni despliega una API.

## Esquema de H2.1

Migración `0001_incidents`, de base sin tablas de aplicación a `public.incidents` (más `public.alembic_version`). Alembic aplica la migración una sola vez; repetir `upgrade head` conserva registros. No ejecuta `create_all`, seed, borrado de datos ni cambios de tablas ajenas.

| Campo | Tipo PostgreSQL / regla |
| --- | --- |
| `id` | INTEGER identity, clave primaria |
| `title` | TEXT NOT NULL |
| `description` | TEXT NOT NULL |
| `priority` | VARCHAR(10) NOT NULL; CHECK low/medium/high/critical; default de servidor `medium` |
| `status` | VARCHAR(20) NOT NULL; CHECK open/in_progress/resolved/closed; default de servidor `open` |
| `created_at` | TIMESTAMPTZ NOT NULL; default de servidor `now()` |
| `updated_at` | TIMESTAMPTZ NOT NULL; default de servidor `now()`; CHECK updated_at >= created_at |

Las fechas representan instantes; las conexiones de aplicación devuelven UTC. El ORM actualiza `updated_at` con `clock_timestamp()` en UPDATE, incluso dentro de la misma transacción; no hay triggers. Un UPDATE SQL directo debe mantener `updated_at` explícitamente. No se añaden límites de título ni flujos de estado adicionales todavía. Los usuarios y comentarios de la guía pertenecen al incremento H3, no a esta migración.

Para futuras migraciones se conserva `migrations/script.py.mako`. Revisar manualmente cualquier autogeneración antes de ejecutarla. `alembic upgrade head --sql` genera SQL sin conectar y sin leer credenciales. **No ejecutar `downgrade` en esta base compartida**: la reversión de la primera migración elimina `incidents`. No usar `drop_all`, truncados ni otra instancia/SQLite como sustituto de PostgreSQL.

## Pruebas focalizadas y cierre

Con `db` healthy, bootstrap y migración aplicados, y `DB_HOST` exportado como arriba:

```bash
uv run --locked --offline --python /usr/bin/python3 python -m pytest \
  tests/test_database.py tests/test_database_config.py tests/test_database_bootstrap.py \
  tests/test_project_configuration.py -q -p no:cacheprovider
# Restituir el estado detenido si ese era el estado inicial del servicio:
docker compose stop db
```

Las pruebas comprueban rol real no administrador, esquema, defaults/restricciones, fechas UTC, creación/lectura/cambio mediante SQLAlchemy, rollback y repetición de Alembic con una fila propia. Esa única fila confirmada temporalmente se identifica por UUID y se elimina selectivamente en `finally`; las demás escrituras se revierten. No borran registros ajenos ni reinicializan la base. Las pruebas unitarias de configuración/negativas del bootstrap no modifican privilegios reales.

Evidencias locales de esta entrega bajo `.git/h2-1/`: RED por ausencia real de rol (`01-red-role.txt`) y tabla (`06-red-schema.txt`), GREEN, comprobación de metadata, inventarios y estado final. No son dependencias de ejecución ni se publican. Las pruebas de H1.3 y su comprobación de persistencia previa permanecen en `.git/h1-3-verification/`; los informes antiguos bajo `reports/` son históricos. Estas pruebas no acreditan endpoints, interfaz, recuperación completa, puertos del host ni portabilidad a la VM.
