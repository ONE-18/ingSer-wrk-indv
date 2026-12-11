# ServiceDesk — Ingeniería de Servicios

Proyecto de clase: desarrollo en `/home/dev/ingSer` (lxc-dev) y despliegue futuro en una VM Linux con Docker Compose. Se conserva la arquitectura de la guía y se implementa solo lo necesario para ella.

## Estado y seguimiento

H1 aceptado. H2.1 prepara el usuario PostgreSQL específico, SQLAlchemy síncrono y un **`schema.sql` inicial**, sin gestor de migraciones. Incluye las tres entidades de la página9: usuarios, incidencias y comentarios. Todavía no existen endpoints ni interfaz web. No hay autenticación, sesiones ni roles de acceso en la aplicación. La cuenta técnica de PostgreSQL sí es obligatoria según la guía.

Objetivos, decisiones, pruebas y entregas: https://project-viewer.proxlocal.duckdns.org/projects/ingSer-wrk-indv. La simplificación de H2.1 está pendiente de revisión del usuario: **no hacer commit antes de su aprobación; al aprobar los cambios y crear el commit, también hacer push de la rama y verificarlo**. Sin merge ni despliegue implícitos. Los avisos de commits se dan solo en la conversación.

Se mantiene `*.md` con excepción de `!README.md`. PLAN.md, DECISIONES.md y otros Markdown locales pueden seguir ignorados como apoyo histórico; no son la única fuente del estado vigente.

## Preparación de la base

Compose contiene un único `db`, PostgreSQL18 fijado por digest, con healthcheck y persistencia en `data/dev/postgres` (`DB_DATA_DIR` permite cambiar el destino). No publica puertos, no usa perfiles ni otra instancia para tests. Antes de arrancar una copia nueva:

- Instalar Docker/Compose y Python3.12 con uv para las herramientas actuales.
- Preparar el directorio de datos elegido y el secreto administrador local: `secrets`0700 y `secrets/db-dev-password`0600. No llegan mediante Git ni deben imprimirse o versionarse. No reutilizar ni borrar datos de otra instalación.
- Disponer de la imagen fijada y las dependencias de `uv.lock`. Los comandos offline siguientes presuponen esa preparación; en una VM nueva puede ser necesario descargar esos artefactos previamente, manteniendo el lockfile y sin cambiar el runtime.

```bash
cd /home/dev/ingSer                    # o raíz del clon en la VM Linux
export PATH="$HOME/.local/bin:$PATH"
export UV_PYTHON_DOWNLOADS=never
uv sync --locked --offline --python /usr/bin/python3
docker compose config --quiet
docker compose up -d --no-recreate --pull never --wait db
uv run --locked --offline --python /usr/bin/python3 python scripts/init_app_db.py

docker compose exec -T db psql -X -U servicedesk_app -d servicedesk \
  -v ON_ERROR_STOP=1 --single-transaction < schema.sql
```

El último comando crea las tablas desde SQL como usuario de aplicación, usando el socket interno del contenedor: no requiere publicar5432 ni descubrir una IP para instalar el esquema. `schema.sql` se aplica al preparar la base; `CREATE TABLE IF NOT EXISTS` permite repetirlo sin borrar datos, pero **no actualiza ni convierte tablas existentes**. No hay revisiones, autogeneración, upgrades/downgrades ni historial de migraciones.

### Usuario específico

`init_app_db.py` prepara únicamente `servicedesk_app`, sin superusuario, creación de BD/roles, replicación, bypassRLS ni membresías. Le concede acceso a `servicedesk` y creación/uso de tablas en `public`; no lo convierte en propietario de la base o del esquema. La aplicación nunca usa `postgres`.

El script genera una vez un secreto dedicado privado en `secrets/app-db-password`0600; conserva el existente y verifica que autentica antes de conceder permisos. No rota contraseñas ni imprime credenciales. Usa `psql` por socket para preparar la cuenta sin leer el secreto administrador y rechaza una cuenta preexistente privilegiada o sin su secreto local. Las cuentas existentes de esta copia se conservan.

## Esquema inicial

`schema.sql` define las tres entidades de la página9. Todos sus campos son NOT NULL y los identificadores son INTEGER identity y clave primaria. `app/models.py` las representa como `User`, `Incident` y `Comment`, sin crear tablas desde el ORM.

### Usuarios (`users`, tres campos)

- `id`: INTEGER identity, clave primaria.
- `name`: TEXT NOT NULL.
- `email`: TEXT NOT NULL UNIQUE. La unicidad no añade normalización ni reglas de formato.

Son datos del dominio, no cuentas de acceso: no hay login, autorización ni roles de aplicación. No se cargan usuarios de demostración permanentes.

### Incidencias (`incidents`, siete campos)

| Campo | Tipo/regla |
| --- | --- |
| `id` | INTEGER identity, clave primaria |
| `title`, `description` | TEXT NOT NULL |
| `priority` | low/medium/high/critical; predeterminado medium |
| `status` | open/in_progress/resolved/closed; predeterminado open |
| `created_at`, `updated_at` | TIMESTAMPTZ NOT NULL; predeterminado now(); updated_at >= created_at |

Las conexiones SQLAlchemy devuelven UTC. El ORM actualiza `updated_at` al modificar una incidencia; SQL directo debe mantenerlo explícitamente. No hay triggers ni reglas de negocio adicionales. No se imponen límites de longitud a nombres, emails, títulos, descripciones ni comentarios.

### Comentarios (`comments`, cinco campos)

- `id`: INTEGER identity, clave primaria.
- `incident_id`: INTEGER NOT NULL, referencia `incidents.id` con ON DELETE CASCADE.
- `user_id`: INTEGER NOT NULL, referencia `users.id` con ON DELETE RESTRICT.
- `comment`: TEXT NOT NULL.
- `created_at`: TIMESTAMPTZ NOT NULL DEFAULT now().

Una incidencia y un usuario pueden tener varios comentarios. El borrado físico de una incidencia elimina sus comentarios en la misma transacción; conserva los usuarios. No se permite borrar un usuario referenciado. Los comentarios no tienen `updated_at`. Las referencias SQL sin cualificar permiten comprobar el esquema inicial bajo un search_path temporal; los modelos ORM apuntan a `public`.

La simplificación no elimina ni reconstruye las tablas existentes. Esta copia conserva la antigua tabla auxiliar `alembic_version` como residuo histórico inerte; ningún código o prueba la consulta. Una instalación nueva con `schema.sql` no la crea. No es necesario borrarla para ejecutar la aplicación y no se eliminan datos para ocultar el estado anterior.

## Configuración de aplicación

`app/db.py` construye la URL SQLAlchemy desde un archivo secreto, sin concatenar contraseñas ni usar el administrador como alternativa. Importarlo no conecta. La configuración admite:

| Variable | Predeterminado |
| --- | --- |
| `DB_HOST` | `db` (red interna Compose para la futura API) |
| `DB_PORT` | 5432, puerto interno |
| `DB_NAME` | servicedesk |
| `DB_USER` | servicedesk_app, único usuario técnico admitido |
| `DB_PASSWORD_FILE` | `<raíz>/secrets/app-db-password` |

No introducir credenciales en URLs, `.env`, argumentos o logs. Datos, secretos, entornos e informes se mantienen fuera de Git y del contexto de imagen. La API aún no está construida ni desplegada.

## Pruebas locales, fuera de Git

Las pruebas se conservan en `/home/dev/ingSer-tests/`, **fuera de la carpeta del código y del repositorio**. No existe un directorio `tests/` dentro de esta copia; se mantiene su exclusión en `.gitignore` para evitar reintroducirlo. Las pruebas no se incluyen en un clon ni en el despliegue y no son un requisito de arranque. Las dependencias de desarrollo se conservan para las verificaciones locales. Para ejecutarlas desde la raíz del código se establece `INGSER_ROOT` con esa raíz y se pasa la carpeta externa a pytest; los resultados se registran en Project Viewer.

Las pruebas focalizadas locales usan el único PostgreSQL, sin otro servicio ni base de pruebas. Para acceder desde el host Linux se descubre su IP privada bridge y se pasa como `DB_HOST`, sin publicar5432. La inicialización se prueba desde cero y aditivamente sobre incidencias existentes, con esquemas UUID temporales de la misma base, propiedad de `servicedesk_app`; se revierten sus transacciones y se retiran vacíos sin CASCADE. Las pruebas sobre `public` usan marcadores UUID, rollback o limpieza selectiva, nunca truncados ni borrado de datos ajenos.

Se verifican los campos exactos de las tres entidades, email único, claves foráneas, nulabilidad, estados/prioridades, UTC y valores predeterminados, borrado de usuario referenciado rechazado, borrado de incidencia con sus comentarios conservando usuario, repetición del SQL sin pérdida de filas y lectura/escritura SQLAlchemy. Estas pruebas no acreditan endpoints HTTP ni portabilidad de la VM. Tras verificaciones que arrancan una base inicialmente detenida se restituye su estado detenido.

Puertos previstos de la VM:22 para SSH por claves,443 para Nginx/HTTPS y80 solo si se usa para redirección. API/BD no publicadas. Su exposición efectiva y TLS se comprobarán al desplegar los componentes. No modificar servicios ajenos del LXC compartido ni hacer reboot para estas pruebas.
