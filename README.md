# ServiceDesk — Ingeniería de Servicios

Proyecto de clase en `/home/dev/ingSer`, lxc-dev. Se mantiene la arquitectura de la guía y se elige la implementación más sencilla que cumpla sus requisitos. No añadir infraestructura de producción por defecto.

## Estado actual

Decisiones confirmadas por el usuario el 2026-12-11: no implementar autenticación, autorización ni roles de acceso; cualquiera con conectividad a la máquina podrá usar la aplicación. Los usuarios del dominio no representan sesiones autenticadas. Docker y Docker Compose están permitidos en lugar de unidades systemd propias. Desarrollar en lxc-dev y desplegar en la VM desde el repositorio mediante Docker Compose. Preparar previamente Docker/Compose, configuración, secretos, directorios persistentes y TLS necesarios: los archivos privados no llegan mediante Git. No se utilizará mensajería externa para avisos de commits; se comunican en la conversación. El receptor de alertas operativas queda por acordar, sin bot de mensajería.

Entorno Python y un único servicio PostgreSQL `db`. No hay perfiles, `x-database`, anchors ni servicio `db-test`. Todavía no existen API, esquema funcional, interfaz, Nginx/TLS ni monitorización.

## Uso

```bash
cd /home/dev/ingSer
export PATH="$HOME/.local/bin:$PATH"
export UV_PYTHON_DOWNLOADS=never
uv sync --locked --python /usr/bin/python3
uv run --locked --python /usr/bin/python3 pytest tests -q
docker compose config -q
docker compose up -d --wait db
docker compose ps
docker compose logs db
docker compose stop db
```

Python3.12 y dependencias bloqueadas en uv.lock, entorno .venv local. La imagen PostgreSQL ya está fijada por digest. Los datos se conservan en `data/dev/postgres`, sin trasladarlos ni borrarlos al simplificar. DB_DATA_DIR permite cambiar la ruta si hace falta. Se usa la red predeterminada de Compose y no se publica el puerto de PostgreSQL en el host.

La única contraseña activa se monta como secreto `db-password` desde el archivo privado existente `secrets/db-dev-password` (0600, directorio0700). No se imprime ni versiona. En otra copia deben crearse ese secreto y el directorio de datos antes de arrancar; no copiar secretos a Git. El nombre físico del archivo y la ruta de datos se conservan para no introducir una migración innecesaria.

Healthcheck con pg_isready. Se conserva un límite sencillo de memoria y rotación de logs por compartir lxc-dev con otros proyectos. El healthcheck indica disponibilidad de PostgreSQL; no sustituye las pruebas funcionales de CRUD/comentarios ni la recuperación exigida por la guía.

El usuario postgres se ha usado únicamente para inicializar/comprobar el servidor. La futura API deberá usar un usuario específico no administrador, como exige la guía. No añadir roles separados de migración por defecto.

## Comprobaciones de esta simplificación

Dos tests correctos: servicio único con healthcheck/persistencia y exclusión de archivos privados. Configuración Compose válida, arranque healthy y consulta SQL real a servicedesk. Sin puertos publicados. El antiguo contenedor db-test se retira, pero sus archivos de datos y secreto se conservan inactivos; no se ha borrado información. Al terminar, db queda detenido como antes de esta tarea.

Los informes anteriores en reports/ son históricos y describen la versión inicial con dos bases; el estado vigente se recoge en reports/db-simplification.json. El informe actual de pytest está en reports/pytest-bootstrap.txt.

## Próximo paso

Crear las tablas y el usuario de aplicación, y desarrollar el primer recorrido de crear/consultar una incidencia con FastAPI, usando este mismo servicio db y datos sintéticos identificables. No añadir otro stack ni otra instancia de PostgreSQL. Mantener las pruebas necesarias de la guía sin convertir la práctica en una plataforma de producción.

## Decisiones mínimas y seguimiento

El usuario acepta el 2026-12-11 las reglas propuestas como elecciones sencillas de implementación, no requisitos adicionales de la guía: estados `open/in_progress/resolved/closed`, prioridades `low/medium/high/critical`, borrado físico de una incidencia y sus comentarios en una transacción, sin eliminar usuarios referenciados. Se mantiene la propuesta técnica mínima: FastAPI, SQLAlchemy síncrono y Alembic. Estas decisiones no implican que el modelo o la API estén implementados.

El seguimiento vigente de objetivos, decisiones, verificaciones y entregas se registra en Project Viewer: https://project-viewer.proxlocal.duckdns.org/projects/ingSer-wrk-indv. La documentación local PLAN.md, DECISIONES.md y docs/arquitectura-guia.md puede conservarse como apoyo ignorado por Git; las correcciones nuevas de Project Viewer prevalecen sobre sus pasajes históricos. Se mantiene `*.md`, con la excepción `!README.md`; no es necesario versionar otros Markdown.

H1.1 (decisiones) y H1.4 (trazabilidad) aceptados por el usuario. H1.3 (base reproducible) verificado técnicamente y pendiente de aceptación. H1.2 (recursos/puertos completos) sigue pendiente. No hay migraciones, rol técnico de aplicación ni incremento API: corresponden a H2.

## Verificación de H1.3 — 2026-12-11

- `UV_PYTHON_DOWNLOADS=never uv sync --locked --offline --python /usr/bin/python3`: correcto, sin descargar ni cambiar el lockfile.
- `uv lock --check --offline --python /usr/bin/python3`: correcto.
- `uv run --locked --offline --python /usr/bin/python3 pytest tests/test_project_configuration.py -q -p no:cacheprovider`: **2 passed** (configuración/exclusiones, no API).
- `docker compose config --quiet`: correcto; un único servicio `db`, sin perfiles, anchors ni puertos publicados.
- Se arrancó el contenedor existente sin recrearlo ni descargar imagen. SQL real sobre `servicedesk` correcto; una tabla sintética de nombre único conservó su registro después de `docker compose restart db`.
- Se retiró exclusivamente la tabla propia; la lista de tablas previas y los mounts se conservaron. Se verificó salud durante la prueba y ausencia de puertos publicados. `db` quedó de nuevo detenido, salida 0, como al inicio.
- Comprobadas exclusiones Git de datos, secretos, entornos, informes y Markdown; README, lockfile y ejemplo sin secretos siguen siendo versionables. Se conservaron los permisos privados 0600/0700 del secreto y su directorio, sin leer ni imprimir el valor.

Los resultados actuales, la entrega y el commit se registran en Project Viewer. Evidencia local auxiliar en `.git/h1-3-verification/`; no es una dependencia de ejecución ni viaja en el repositorio. Estos checks no prueban CRUD, un rol no administrador, recuperación completa, recursos/puertos del host ni portabilidad VM.

La base se consolida en la rama existente `build/base-reproducible`, que ya corresponde a este cambio. Commits locales incrementales autorizados durante desarrollo y avisados en la conversación con mensaje, repositorio, rama y hash; sin mensajería externa. Push y merge requieren autorización; no se realizan por completar esta revisión.
