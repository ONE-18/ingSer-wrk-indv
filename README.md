# ServiceDesk — Ingeniería de Servicios

Proyecto de clase: desarrollo en `/home/dev/ingSer` (lxc-dev) y despliegue futuro en una VM Linux con Docker Compose. Se conserva la arquitectura de la guía y se implementa solo lo necesario para ella.

## Estado y seguimiento

H1, H2.1–H2.3, H3.1–H3.4 y **H4.1 (objetivo #17)** están aceptados por el usuario. La base incluye usuario PostgreSQL específico, SQLAlchemy síncrono y `schema.sql` inicial con las tres entidades de la guía, sin gestor de migraciones. La API ofrece CRUD, comentarios, lectura de usuarios y salud; la web permite seleccionar un usuario sin contraseña y comentar con su autor automáticamente. Docker Compose gestiona web/API/BD. H2.4 conserva su entrega de verificación pendiente de aceptación explícita; no se cierra con H4.1. La selección de usuario no es autenticación real ni control de permisos. H4.2 (HTTPS autofirmado en el entorno de desarrollo) está aceptado; el usuario confirmó el acceso por nombre y la confianza del certificado en Windows. El despliegue en VM sigue pendiente.

Objetivos, decisiones, pruebas y entregas: https://project-viewer.proxlocal.duckdns.org/projects/ingSer-wrk-indv. La aprobación humana precede a cualquier commit; después se hace push verificado de la rama y se integra el trabajo aprobado en `master`, por instrucción expresa del usuario. Los SHAs y estados de publicación se registran en Project Viewer. No se incluyen cambios no aprobados ni se autorizan otros objetivos o despliegues por esa convención. Los avisos de commits se dan solo en la conversación.

Se mantiene `*.md` con excepción de `!README.md`. PLAN.md, DECISIONES.md y otros Markdown locales pueden seguir ignorados como apoyo histórico; no son la única fuente del estado vigente.

## Preparación de la base

Compose gestiona `web` (Nginx), `api` (FastAPI) y una única instancia `db` (PostgreSQL18 fijado por digest), con healthchecks y política `unless-stopped`. La BD conserva persistencia en `data/dev/postgres` (`DB_DATA_DIR` permite cambiar el destino); ni BD ni API publican puertos del host. Solo `web` publica `${WEB_BIND:-192.168.1.128}:${WEB_PORT:-80}` para redirección y el puerto443 para HTTPS. No hay perfiles, segunda BD o instancia de tests. Antes de arrancar una copia nueva:

- Instalar Docker/Compose, OpenSSL y Python3.12 con uv para las herramientas actuales.
- Preparar el directorio de datos elegido y el secreto administrador local: `secrets`0700 y `secrets/db-dev-password`0600. No llegan mediante Git ni deben imprimirse o versionarse. No reutilizar ni borrar datos de otra instalación.
- Disponer de la imagen fijada y las dependencias de `uv.lock`. Los comandos offline siguientes presuponen esa preparación; en una VM nueva puede ser necesario descargar esos artefactos previamente, manteniendo el lockfile y sin cambiar el runtime.

```bash
cd /home/dev/ingSer                    # o raíz del clon en la VM Linux
export PATH="$HOME/.local/bin:$PATH"
export UV_PYTHON_DOWNLOADS=never
uv sync --locked --offline --python /usr/bin/python3
uv run --locked --offline --python /usr/bin/python3 python scripts/create_dev_certificate.py \
  --hostname servicedesk.test --ip 192.168.1.128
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

Son datos del dominio, no cuentas de acceso: no hay login, autorización ni roles de aplicación. La inicialización con `schema.sql` incluye **Ana (demo)** y **Alex (demo)**, solicitados para probar el selector sin contraseña. Usan emails de ejemplo `ana.demo@example.invalid` y `alex.demo@example.invalid`; `ON CONFLICT (email) DO NOTHING` permite repetir la inicialización sin duplicarlos ni renombrar usuarios existentes. No tienen contraseña ni permisos especiales.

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

No introducir credenciales en URLs, `.env`, argumentos o logs. Datos, secretos, entornos e informes se mantienen fuera de Git y del contexto de imagen. La API se implementa en `app/main.py`; importar el módulo no lee secretos ni abre conexiones. El motor se crea de forma diferida al atender la primera petición de datos. La API se ejecuta en su contenedor Compose; no necesita un proceso SSH del agente. La web y el proxy usan el mismo Compose.

## Salud de API y PostgreSQL (H3.4, aceptado y publicado)

`GET /health` comprueba la disponibilidad de PostgreSQL mediante `SELECT 1` con el mismo usuario técnico y configuración privada de la aplicación. Devuelve:

| HTTP | Cuerpo JSON |
| --- | --- |
| `200` | `{"status":"ok","database":"ok"}` |
| `503` | `{"status":"error","database":"unavailable"}` |

La respuesta no incluye errores del driver, hosts, rutas de secretos ni credenciales. También devuelve `503` si la configuración de base de datos no es válida o no se puede leer su secreto. Importar la aplicación o consultar OpenAPI no abre conexiones ni lee el secreto.

Cada comprobación abre y cierra una conexión corta con el driver psycopg ya instalado, reutilizando `database_url()`, sin esperar al pool de peticiones de negocio ni modificar su configuración. `connect_timeout=2` acota la conexión según libpq y `statement_timeout=2000` limita cada sentencia a 2 segundos. Son límites de conexión/servidor, **no un plazo total estricto del HTTP**, especialmente durante resolución DNS o conexión a varias direcciones. No hay reintentos propios ni infraestructura adicional. `SELECT 1` comprueba acceso a la base; no demuestra corrección de esquema, CRUD o recuperación de todos los flujos.

- **Salud:** estado actual de API y su dependencia, reflejado en `/health`.
- **Proceso vivo (liveness):** que el proceso responde no implica que PostgreSQL esté disponible; un `503` no debe provocar por sí solo bucles de reinicio de la API. No se añade otro endpoint ni política de reinicio.
- **Métrica:** medición que permite analizar estado o evolución; la instrumentación corresponde a la Parte 2 y no sustituye `/health`.
- **Log:** registro de eventos y errores para diagnóstico, no una respuesta de estado.
- **Alerta:** notificación ante una condición definida, basada en las señales observadas; no se implementa en este objetivo.

Cuando exista un servidor accesible: `curl --fail-with-body "$API_BASE_URL/health"`, usando la URL real del operador. El contrato `200/503` figura en OpenAPI. En la verificación original de H3.4 todavía no había servidor TCP, proxy ni TLS; ese límite es histórico y queda superado por el despliegue Compose y H4.2 descritos después. Una comprobación local con destino rechazado permite verificar `503` sin detener PostgreSQL; no equivale a simular la caída y recuperación real de la dependencia, ni al reinicio API/VM de la guía.

## Pruebas locales, fuera de Git

La estrategia vigente **no es TDD**: desarrollar funcionalidad y realizar comprobaciones breves. Las pruebas de aceptación se limitan a la guía: objetivo H4.P (#57) para Parte 1 y objetivos operativos correspondientes para Parte 2, según decisión #110 de Project Viewer. No se exige RED/GREEN, cobertura, CI, un framework ni ampliar la suite por cada cambio. Las pruebas existentes se conservan como apoyo y se reutilizan solo cuando sean pertinentes.

Las pruebas se conservan en `/home/dev/ingSer-tests/`, **fuera de la carpeta del código y del repositorio**. No existe un directorio `tests/` dentro de esta copia; se mantiene su exclusión en `.gitignore` para evitar reintroducirlo. Las pruebas no se incluyen en un clon ni en el despliegue y no son un requisito de arranque. Las dependencias de desarrollo se conservan para las verificaciones locales. Para ejecutarlas desde la raíz del código se establece `INGSER_ROOT` con esa raíz y se pasa la carpeta externa a pytest; los resultados se registran en Project Viewer.

Las pruebas focalizadas locales usan el único PostgreSQL, sin otro servicio ni base de pruebas. Para acceder desde el host Linux se descubre su IP privada bridge y se pasa como `DB_HOST`, sin publicar5432. La inicialización se prueba desde cero y aditivamente sobre incidencias existentes, con esquemas UUID temporales de la misma base, propiedad de `servicedesk_app`; se revierten sus transacciones y se retiran vacíos sin CASCADE. Las pruebas sobre `public` usan marcadores UUID, rollback o limpieza selectiva, nunca truncados ni borrado de datos ajenos.

Se verifican los campos exactos de las tres entidades, email único, claves foráneas, nulabilidad, estados/prioridades, UTC y valores predeterminados, borrado de usuario referenciado rechazado, borrado de incidencia con sus comentarios conservando usuario, repetición del SQL sin pérdida de filas y lectura/escritura SQLAlchemy. Además se prueban CRUD/listado paginado, GET/POST de comentarios, aislamiento entre incidencias, referencias inexistentes sin inserción, errores, valores predeterminados, cascada conservando usuarios y OpenAPI/Swagger con la aplicación ASGI real mediante `httpx.ASGITransport` y `AsyncClient`, sin mocks de API y con persistencia PostgreSQL real comprobada por SELECT. Es un recorrido HTTP en proceso: no acredita escucha TCP, proxy, TLS ni portabilidad de la VM. Tras verificaciones que arrancan una base inicialmente detenida se restituye su estado detenido.

Puertos previstos de la VM:22 para SSH por claves,443 para Nginx/HTTPS y80 solo si se usa para redirección. API/BD no publicadas. Su exposición efectiva y TLS se comprobarán al desplegar los componentes. No modificar servicios ajenos del LXC compartido ni hacer reboot para estas pruebas.

## API de incidencias y comentarios (H3.2 y H3.3 aceptados)

Solo se implementan estos endpoints de negocio:

| Método y ruta | Resultado |
| --- | --- |
| `POST /api/incidents` | `201`, incidencia persistida |
| `GET /api/incidents?offset=0&limit=20` | `200`, array de incidencias ordenado por id ASC |
| `GET /api/incidents/{incident_id}` | `200`, detalle de la incidencia |
| `PUT /api/incidents/{incident_id}` | `200`, incidencia reemplazada |
| `DELETE /api/incidents/{incident_id}` | `204`, sin cuerpo |
| `GET /api/incidents/{incident_id}/comments` | `200`, array de comentarios de esa incidencia por id ASC |
| `POST /api/incidents/{incident_id}/comments` | `201`, comentario persistido |

Entrada POST y PUT: objeto JSON con `title` y `description` de tipo string obligatorios, sin límites de longitud ni reglas adicionales. `priority` es opcional, predeterminado `medium`, valores `low/medium/high/critical`; `status` es opcional, predeterminado `open`, valores `open/in_progress/resolved/closed`. No se admite null para estos campos. La salida contiene `id` entero, `title`, `description`, `priority`, `status`, `created_at` y `updated_at` (fechas ISO8601 UTC).

POST y PUT confirman la transacción y recargan la fila antes de responder; cada petición usa una sesión corta, que revierte cualquier transacción no confirmada al cerrarse. GET de detalle usa la clave primaria. No se crean tablas desde la API ni se ocultan errores de base de datos como respuestas de éxito.

- GET de detalle, PUT o DELETE inexistente: `404`, `{"detail":"Incidencia no encontrada"}`.
- Identificador no entero, JSON mal formado, campos obligatorios ausentes, tipos o literales inválidos: `422`, sin insertar, modificar ni borrar filas. Los parámetros offset/limit inválidos también devuelven 422. Respuesta estándar de validación `{"detail":[{"loc":["body","title"],"msg":"Field required","type":"missing"}]}`; puede contener información adicional de validación.

El listado devuelve un array JSON directamente, sin envoltorio, total ni metadatos. `offset` es entero >=0 (predeterminado0) y `limit` entero de1 a100 (predeterminado20); orden estable por `id ASC`, array vacío si no quedan filas. No incluye filtros, búsqueda ni orden configurable. Estos valores y la forma de paginar son elecciones propuestas de implementación, no requisitos adicionales de la guía. Cada petición consulta el estado actual: no se ofrece una instantánea entre páginas concurrentes.

PUT sustituye los cuatro campos de entrada: `title` y `description` obligatorios; omitir `priority` o `status` los restablece a `medium` y `open`, no conserva los anteriores. Mantiene `id` y `created_at`; el ORM cambia `updated_at` cuando hay modificación efectiva. No hay PATCH. DELETE confirma una única transacción de borrado físico; PostgreSQL elimina los comentarios por la FK CASCADE y conserva los usuarios, sin borrados manuales parciales.

### Comentarios por incidencia

`incident_id` es un parámetro de ruta entero en ambos métodos. GET comprueba primero que la incidencia existe: devuelve `404` con `{"detail":"Incidencia no encontrada"}` si no existe; si existe, devuelve un array directo (vacío `[]` si no tiene comentarios), solo de esa incidencia, ordenado por `id ASC`. No hay paginación, filtros, búsqueda ni parámetros query en este endpoint. La paginación pertenece únicamente al listado de incidencias.

POST requiere JSON con `user_id` entero y `comment` string, ambos obligatorios y no nulos, sin límites de longitud ni reglas adicionales (se admite texto vacío). `user_id` debe proceder de una fila **ya existente en `users`**: es un usuario del dominio, no una identidad autenticada ni una credencial. La inicialización incluye los dos usuarios de ejemplo documentados; no hay creación/edición/borrado HTTP de usuarios ni autenticación o autorización; la UI permite seleccionar un autor existente mediante GET /api/users. El identificador de incidencia se toma exclusivamente de la ruta; campos extra del JSON se ignoran y nunca sobrescriben `incident_id`.

La sesión comprueba incidencia y después usuario. POST devuelve `404` con `{"detail":"Incidencia no encontrada"}` o `{"detail":"Usuario no encontrado"}` según la referencia ausente; si faltan ambas, se informa primero de la incidencia. No inserta filas en esos casos. Al crear, confirma la transacción y recarga el comentario antes del `201`. Las FK existentes siguen siendo la garantía de integridad en PostgreSQL; no hay nuevas migraciones ni tablas.

Respuesta de POST y cada elemento de GET: **exactamente** `id`, `incident_id`, `user_id` (enteros), `comment` (string) y `created_at` (ISO8601 UTC). Ejemplos ilustrativos de contrato, no datos sembrados ni una ejecución publicada:

```json
{"user_id":1,"comment":"Revisando la incidencia"}
```

```json
{"id":1,"incident_id":1,"user_id":1,"comment":"Revisando la incidencia","created_at":"2026-12-11T12:00:00Z"}
```

Un identificador de ruta no entero, JSON mal formado, cuerpo no objeto, campos ausentes, null o tipos inválidos producen `422` con el formato estándar `HTTPValidationError` descrito arriba, sin insertar comentarios. Se usan los tipos básicos de Pydantic, sin un régimen de validación estricto adicional. No se implementan PUT/PATCH/DELETE de comentarios. Borrar la incidencia mediante el DELETE ya existente elimina sus comentarios por CASCADE y conserva el usuario.

- Contrato JSON OpenAPI en `/openapi.json`, con tipos, respuestas y ejemplo de entrada; Swagger integrado en `/docs`. Su HTML se ha comprobado en proceso, no se ha probado cargar sus recursos externos en un navegador.

Ejemplos para el servidor Compose de desarrollo: configurar `API_BASE_URL=https://servicedesk.test` (o la URL real del operador, sin barra final). `INCIDENT_ID` se obtiene del POST anterior. Estos ejemplos usan el mismo origen web/API.
```bash
: "${API_BASE_URL:?Configura la URL base real de la API}"
curl --fail-with-body -X POST "$API_BASE_URL/api/incidents" \
  -H 'Content-Type: application/json' \
  -d '{"title":"No se puede imprimir","description":"La impresora no responde"}'
: "${INCIDENT_ID:?Usa el id devuelto por el POST}"
curl --fail-with-body "$API_BASE_URL/api/incidents/$INCIDENT_ID"
curl --fail-with-body "$API_BASE_URL/api/incidents?offset=0&limit=20"
curl --fail-with-body -X PUT "$API_BASE_URL/api/incidents/$INCIDENT_ID" \
  -H 'Content-Type: application/json' \
  -d '{"title":"Impresora revisada","description":"Sustituir datos de la incidencia","priority":"low","status":"resolved"}'
# USER_ID procede de un registro existente en users; no es una credencial.
: "${USER_ID:?Usa el id entero de un usuario existente en users}"
curl --fail-with-body -X POST "$API_BASE_URL/api/incidents/$INCIDENT_ID/comments" \
  -H 'Content-Type: application/json' \
  -d "{\"user_id\":$USER_ID,\"comment\":\"Revisando la incidencia\"}"
curl --fail-with-body "$API_BASE_URL/api/incidents/$INCIDENT_ID/comments"
curl --fail-with-body -X DELETE "$API_BASE_URL/api/incidents/$INCIDENT_ID"
```

La verificación local se ejecuta desde la raíz del código con `INGSER_ROOT` y `PYTHONPATH` apuntando a esa raíz, `DB_HOST` igual a la IP privada bridge del único `db` ya preparado, y:

```bash
UV_PYTHON_DOWNLOADS=never uv run --locked --offline --python /usr/bin/python3 \
  python -m pytest -q -p no:cacheprovider /home/dev/ingSer-tests/test_incident_api.py \
  /home/dev/ingSer-tests/test_incident_crud.py \
  /home/dev/ingSer-tests/test_incident_comments.py
```

No se incluyen autenticación real, creación/edición/borrado de usuarios, edición/borrado HTTP de comentarios, despliegue definitivo TLS/VM. No se añaden dependencias, servicios ni puertos por estas pruebas.

## Interfaz web (H4.1, aceptado)

`web/index.html`, `web/styles.css` y `web/app.js` implementan una interfaz española en HTML, CSS y JavaScript vanilla, sin framework, build, npm, CDN, fuentes ni imágenes remotas. Permite listado paginado de 20 incidencias por ID ascendente, alta, detalle, edición de los cuatro campos (incluido estado), consulta/alta de comentarios y borrado con confirmación explícita. Las etiquetas son españolas y los valores enviados son los literales del contrato API. Título, descripción y comentario admiten texto vacío, sin máximos artificiales. Las fechas UTC de la API se muestran en español y en la zona horaria local del navegador, indicada en el detalle.

Arquitectura de la guía: **Navegador → Interfaz web → API REST → PostgreSQL**. El navegador consume exclusivamente rutas HTTP relativas `/api/...` del mismo origen; nunca accede a SQL, secretos o conexiones PostgreSQL. El servicio `web` de Compose sirve `web/` mediante Nginx y encamina `/api/` y `/health` al contenedor `api`, sin exponer el puerto de API. Solo los puertos80/443 de web se publican en la IP LAN indicada; HTTP redirige a HTTPS salvo la descarga del certificado público. No se monta el frontend en FastAPI ni se añade CORS. HTTPS y certificado autofirmado de H4.2 están aceptados, con acceso desde Windows confirmado por el usuario. Otros clientes deben configurar su propia confianza y resolución. No se afirma despliegue o aceptación en la VM. Abrir `index.html` con `file://` no es un método funcional de integración.

Al entrar se elige un **usuario ya existente** por su nombre. GET `/api/users` devuelve un array de `id` y `name`, ordenado por nombre e ID; no expone email ni crea usuarios. Los comentarios utilizan automáticamente ese usuario, sin introducir IDs. La cabecera indica el usuario elegido y permite **Cambiar usuario**. Se recuerda únicamente su ID en `sessionStorage` de la pestaña; al recargar se valida contra la lista actual, y si ya no existe se vuelve a la selección. Si el almacenamiento está bloqueado, la selección funciona en memoria hasta recargar. No se elige automáticamente al primer usuario. Si no existen usuarios o la API falla, se muestra la situación con opción de reintentar.

Esta entrada sin contraseña es una comodidad de interfaz, **no verifica identidad ni protege el acceso**: cualquiera puede elegir cualquier usuario existente y la API permanece accesible. No hay contraseñas, tokens, cookies de login, sesiones de servidor, autorización, roles ni creación de usuarios desde la web. Cambiar de usuario limpia el editor y los borradores locales, no los datos guardados. Todos los datos se muestran mediante DOM seguro (`textContent`/`value`), sin interpretar HTML. Se muestran cargas, vacíos y errores HTTP/red/422; las operaciones bloquean temporalmente los controles para evitar dobles envíos y cambios de selección durante peticiones. No se reintentan escrituras automáticamente: ante una respuesta perdida conviene consultar los datos antes de repetir. La API no ofrece idempotencia ni instantáneas de paginación; una página completa habilita la siguiente sin afirmar que existan más filas.

### Verificación y límites de la entrega

Se implementa primero y se realizan comprobaciones estáticas breves, **sin TDD, nuevas suites, cobertura ni CI** (decisión #110). No se ejecuta la batería de API/BD por rutina. Se completó una comprobación breve en navegador real: crear, seleccionar y recargar detalle, editar estado/prioridad, añadir y consultar un comentario, mostrar el 404 de usuario inexistente conservando borrador, cancelar y confirmar borrado. Un SELECT independiente confirmó la edición y el comentario; después del DELETE confirmó la cascada y la conservación del usuario antes de limpiar exclusivamente el usuario sintético. Se inspeccionaron vistas de escritorio y móvil sin desbordamiento horizontal y sin errores JavaScript observados; el texto con etiquetas se mostró como texto, no HTML. No se ensayó la navegación por varias páginas completas ni todos los posibles fallos de red. El adaptador efímero bajo `.git/` montó estáticos solo en runtime, con Uvicorn en loopback y túnel SSH local: ambos quedaron detenidos y PostgreSQL volvió a su estado inicial detenido, con conteos intactos. Es verificación de desarrollo, no servidor permanente ni despliegue H4.2, y no sustituye la aceptación completa #57. El adaptador no se incluye en las fuentes.

H2.4 sigue pendiente de aceptación. Las pruebas de aceptación Parte 1 del objetivo #57 y los ensayos reales de fallos (#30), reinicio (#57) y arranque (#31) siguen pendientes; la comprobación estática no los cierra. No se crean suites ni archivos de pruebas; se adapta únicamente el caso OpenAPI externo existente al endpoint de lectura de usuarios. H4.1 está aceptado; futuros cambios requieren su propia aprobación antes de commit, push e integración en master. No iniciar otros objetivos por esta aceptación.

La revisión humana está disponible en `https://servicedesk.test/`, servida por Docker Compose. Ya no hay un servidor SSH del agente que deba mantenerse activo. La resolución del nombre y la confianza del certificado se explican en la sección H4.2; no se ha verificado el despliegue en VM. La aprobación de H4.1 incluye web, selector, GET /api/users, Compose y usuarios de ejemplo. Su consolidación y SHA final quedan registrados en Project Viewer.

## Ejecutar y actualizar con Docker Compose

Después de la preparación inicial de BD, esquema y secretos descrita arriba:

```bash
cd /home/dev/ingSer
# Reconstruye la API si cambió el código y deja los servicios en segundo plano.
docker compose up -d --build
docker compose ps
```

`web.depends_on.api` mantiene `condition: service_healthy` y añade `restart: true`: cuando una actualización explícita de Compose recrea la API con `docker compose up -d --build`, Compose reinicia también `web` para que Nginx vuelva a resolver `api:8000` y no conserve la IP anterior. No hace falta un comando adicional de reinicio: usar `docker compose up -d --build` para el proyecto completo, sin limitar la actualización solo al servicio `api`. Esta dependencia cubre las actualizaciones y reinicios explícitos gestionados por Compose; no propaga a `web` los reinicios automáticos de la API tras una caída en runtime.

La aplicación sigue funcionando al terminar el comando o cerrar el agente. `web` sirve los archivos estáticos montados en solo lectura y hace proxy a `api:8000`; la API conecta a `db:5432` con `servicedesk_app`. No se expone el puerto de PostgreSQL ni el de Uvicorn. El Dockerfile utiliza Python3.12 y uv fijados por digest, `uv.lock`, sin dependencias dev; la API ejecuta como UID/GID1000 para leer el archivo secreto privado existente, montado solo en ese servicio. Nginx usa su usuario no privilegiado. No se añaden migraciones ni inicialización automática de tablas.

La IP y puerto HTTP de web se adaptan con `WEB_BIND` y `WEB_PORT` (véase `.env.example`); cambiarlo puede ampliar exposición y debe ser una elección explícita del operador. En otra VM debe indicarse su IP de acceso. La configuración actual sirve HTTPS de desarrollo LAN en443 y redirige HTTP desde80; no constituye una prueba de arranque o despliegue en la VM.

La sustitución del antiguo adaptador por Compose mantuvo exactamente el mismo contenedor, imagen y mounts de la BD y comprobó los hashes de sus filas. El selector sin contraseña se comprobó en navegador: entrada por nombre, comentario con autor automático, restauración al recargar la pestaña y Cambiar usuario. Solo se limpiaron registros sintéticos propios, conservando los datos creados durante la revisión del usuario. La comprobación OpenAPI existente se adaptó al GET /api/users y pasó; no se añadió una suite.

## HTTPS autofirmado (H4.2, aceptado)

URL elegida: **https://servicedesk.test/**. También funciona **https://192.168.1.128/**, porque el certificado incluye ambos destinos en SAN. El puerto anterior8091 deja de publicarse. Se mantiene una sola entrada Nginx de Compose; API y BD siguen internas. Nginx escucha sin privilegios en8080/8443 del contenedor, publicados como80/443 en la IP LAN indicada. No se ha tocado Nginx Proxy Manager, DNS global, firewall ni otros servicios.

### Resolver el nombre y confiar en el certificado

El nombre elegido no se configura automáticamente en los equipos. Añadir en DNS local o en el archivo hosts del equipo cliente:

```text
192.168.1.128 servicedesk.test
```

En Linux el archivo es `/etc/hosts`; en Windows, `C:\Windows\System32\drivers\etc\hosts`, con los permisos de administración correspondientes. Sin esa entrada se puede usar directamente la URL HTTPS por IP.

El certificado es autofirmado: el navegador mostrará un aviso hasta configurarlo como confiable en el equipo/navegador. El agente no ha instalado esa confianza en tu ordenador. Se puede descargar únicamente el certificado **público** en `http://192.168.1.128/servicedesk.crt` (o la misma ruta bajo HTTPS después de confiar). Antes de confiar, comprobar su huella SHA256 por un canal conocido; la huella de esta instalación figura en la entrega de Project Viewer y puede consultarse con:

```bash
openssl x509 -in secrets/tls/servicedesk.crt -noout -fingerprint -sha256
```

La descarga pública HTTP es la única excepción a la redirección general308, y permite preparar confianza sin desactivar validación TLS. No se publica la clave privada. No usar `curl -k` como prueba de aceptación ni instalar la clave privada en el cliente.

### Generar la pareja y ejecutar

```bash
uv run --locked --offline --python /usr/bin/python3 python scripts/create_dev_certificate.py \
  --hostname servicedesk.test --ip 192.168.1.128
docker compose up -d --build
```

El generador usa OpenSSL: RSA2048/SHA256,365días, uso serverAuth y SAN DNSservicedesk.test/IP192.168.1.128/IP127.0.0.1. La pareja queda en `secrets/tls/`, excluida de Git y del contexto de imagen. El directorio es0700, certificado0644 y clave0640: solo propietario/grupo pueden leer la clave, sin acceso para otros. El contenedor Nginx añade el grupo `TLS_KEY_GID` (1000 aquí) para leer el archivo secreto, sin elevar su usuario ni montar el secreto de la aplicación. Este valor debe coincidir con el GID real del archivo `servicedesk.key`: el generador fija el modo0640, pero conserva el grupo que herede del usuario/directorio. Comprobarlo con `stat -c "%g" secrets/tls/servicedesk.key` y configurar TLS_KEY_GID con ese número si es distinto, antes de ejecutar Compose. La API y la BD no reciben la clave TLS.

Si ambos archivos existen, el generador los conserva y valida nombre/IP/fechas; no los sustituye ni renueva automáticamente. Si falta uno, se detiene sin sobrescribir. Cambiar nombre/IP o renovar un certificado requiere una decisión explícita. Para otra VM, usar su IP al generar una pareja apropiada y adaptar WEB_BIND/DNS; no asumir que la pareja privada llega mediante Git.

### Comprobación breve realizada

Se validaron la configuración Nginx y Compose y se recreó **solo web**. API y BD conservaron ID/imagen/mounts/StartedAt y todas las filas previas conservaron sus hashes. Los tres servicios están healthy. El healthcheck de web usa HTTPS con `curl --cacert`, verificando también el SANIP127.0.0.1.

Ejemplo de comprobación sin depender de un cambio de DNS del equipo y sin omitir validación:

```bash
curl --cacert secrets/tls/servicedesk.crt \
  --resolve servicedesk.test:443:192.168.1.128 https://servicedesk.test/health
curl --cacert secrets/tls/servicedesk.crt https://192.168.1.128/health
```

Ambas respuestas fueron200. También respondieron por HTTPS raíz, JS/CSS, usuarios, OpenAPI y Swagger; HTTP redirige preservando ruta y query. Un nombre distinto y la ausencia de confianza explícita fueron rechazados por el cliente TLS. El certificado descargado coincide byte a byte con el generado, y repetir el generador no alteró certificado ni clave. No se añadieron suites ni TDD. El usuario confirmó posteriormente que funciona desde Windows tras configurar nombre y confianza. No se afirma que otros clientes estén configurados; el despliegue VM y las pruebas completas del objetivo #57 siguen pendientes.


## Operación y seguridad básica (H4.3, aceptado)

La revisión se hizo sobre los contenedores reales del LXC de desarrollo, no sobre una VM nueva. API ejecuta con UID 1000, Nginx con UID 101 y los procesos PostgreSQL con UID 999. Ningún servicio usa `privileged`, capacidades adicionales o el socket Docker. La aplicación conecta como `servicedesk_app`, sin superusuario, creación de roles/BD, replicación ni bypass de RLS. Esto no añade autenticación: cualquier cliente con conectividad puede usar la aplicación.

Solo Nginx publica 80/443 en la IP LAN. API y BD no publican puertos. Los secretos se montan por archivo, en solo lectura y solo en el servicio que los necesita; no aparecen como valores en variables de entorno ni están versionados. Las fuentes locales permitidas para COPY son `app/`, `pyproject.toml` y `uv.lock`, excluyendo cachés. La clave TLS no se sirve por HTTP; `/servicedesk.crt` es únicamente el certificado público. No se modificó el firewall global del LXC compartido ni se auditaron servicios ajenos.

Los tres servicios usan logs `json-file` con `max-size: 5m` y `max-file: 2`. Se comprobaron estos límites en Docker, sin provocar la rotación con tráfico artificial. Los timestamps observados son UTC: Nginx usa `+0000`, PostgreSQL registra en UTC y Docker añade prefijos UTC a las salidas de API. Las muestras revisadas son peticiones sintéticas 200/404 y checkpoints de BD, sin cuerpos de incidencias/comentarios ni secretos. SQLAlchemy tiene `echo=False` y `hide_parameters=True`; PostgreSQL no registra todas las sentencias. Las URLs sí se registran: no introducir secretos en rutas o parámetros.

Desde la carpeta del proyecto, estos son comandos operativos disponibles, **no órdenes ejecutadas durante esta revisión**:

```bash
# Estado y logs acotados del proyecto.
docker compose ps
docker compose logs --tail 100 --timestamps web api db

# Operación habitual: crear/actualizar y dejar en segundo plano.
docker compose up -d --build

# Solo cuando se decida interrumpir el servicio: parada voluntaria y arranque.
docker compose stop
docker compose start

# Reinicio explícito de API existente, sin aplicar cambios de configuración.
# Compose reinicia también web por depends_on.api.restart: true.
docker compose restart api
```

La política `unless-stopped` reacciona a la salida del proceso; una parada voluntaria no se trata como un fallo ni se revierte automáticamente, tampoco al reiniciar Docker. Un estado `unhealthy` por sí solo no reinicia un contenedor. `service_healthy` ordena el arranque de dependencias, pero no garantiza recuperación transparente ante cualquier fallo posterior. La recreación de API mediante Compose reinicia web para que Nginx actualice su upstream; no se promete ese comportamiento para recreaciones ajenas a Compose.

Los datos PostgreSQL permanecen en el bind mount `data/dev/postgres` (o `DB_DATA_DIR`), no en la capa efímera del contenedor. No borrar datos o secretos para resolver fallos ni usar limpiezas globales. Docker está habilitado al inicio en este LXC; no se verificó un reinicio de la máquina ni el arranque de una futura VM.

### Evidencia y límites de H4.3

Se verificaron configuración efectiva, identidades, rol SQL, permisos y distribución de secretos, puertos, persistencia, healthchecks, logs y política de reinicio. Peticiones HTTPS con validación de CA y nombre devolvieron 200 en `/health`, 404 en una ruta API sintética y 404 para `/servicedesk.key`. Las peticiones se correlacionaron con logs de web/API y se revisaron muestras reales de BD. Las huellas de las tres tablas y los IDs/horas de inicio de los contenedores no cambiaron; web/API/BD siguieron saludables. No hubo escrituras de negocio ni reinicios de servicios.

Esta revisión no ejecutó la aceptación funcional completa #57, caídas/reinicios reales de #30 ni reinicio de máquina de #31. Esos ensayos requieren su autorización y evidencia propias; no se presentan como superados por inspeccionar la configuración. Los comandos de parada/arranque anteriores están documentados, no ensayados en esta entrega. Resultados y artefactos detallados en Project Viewer, objetivo #19.
