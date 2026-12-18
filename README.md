# ServiceDesk — Ingeniería de Servicios

Proyecto de clase: desarrollo en `/home/dev/ingSer` (lxc-dev) y despliegue futuro en una VM Linux con Docker Compose. Se conserva la arquitectura de la guía y se implementa solo lo necesario para ella.

## Estado y seguimiento

H1, H2.1–H2.3, H3.1–H3.4 y **H4.1 (objetivo #17)** están aceptados por el usuario. La base incluye usuario PostgreSQL específico, SQLAlchemy síncrono y `schema.sql` inicial con las tres entidades de la guía, sin gestor de migraciones. La API ofrece CRUD, comentarios, lectura de usuarios y salud; la web permite seleccionar un usuario sin contraseña y comentar con su autor automáticamente. Docker Compose gestiona web/API/BD. H2.4 conserva su entrega de verificación pendiente de aceptación explícita; no se cierra con H4.1. La selección de usuario no es autenticación real ni control de permisos. H4.3 (seguridad y operación básica en el LXC) está aceptado. H4.4 (#20) está aceptado como consolidación documental. Las comprobaciones de H4.P (#57) realizadas en LXC están aceptadas; los criterios de VM quedan diferidos al final, sin bloquear la Parte 2 ni crear una entrega académica independiente de Parte 1. H4.2 (HTTPS autofirmado en el entorno de desarrollo) está aceptado; el usuario confirmó el acceso por nombre y la confianza del certificado en Windows. El despliegue en VM lo realizará el usuario al terminar el proyecto completo, no antes de abordar la Parte 2.

Objetivos, decisiones, pruebas y entregas: https://project-viewer.proxlocal.duckdns.org/projects/ingSer-wrk-indv. La aprobación humana precede a cualquier commit; después se hace push verificado de la rama y se integra el trabajo aprobado en `master`, por instrucción expresa del usuario. Los SHAs y estados de publicación se registran en Project Viewer. No se incluyen cambios no aprobados ni se autorizan otros objetivos o despliegues por esa convención. Los avisos de commits se dan solo en la conversación.

Se mantiene `*.md` con excepción de `!README.md`. PLAN.md, DECISIONES.md y otros Markdown locales pueden seguir ignorados como apoyo histórico; no son la única fuente del estado vigente.

## Configuración de Compose

Un único `compose.yaml` define los siete servicios. El fragmento `x-service` reúne solo la política de reinicio y la rotación de logs; los límites, permisos y healthchecks permanecen explícitos por servicio. Las diferencias de cada instalación se expresan en `.env`, sin contraseñas ni tokens y sin necesidad de duplicar comandos en un override.

| Variable | Predeterminado | Ejemplo de esta VM |
| --- | --- | --- |
| `SERVICE_USER` | `1000:1000`, igual que la imagen API | `1001:1001` |
| `PUBLIC_URL` | `https://servicedesk.test` | `https://156.35.165.37` |
| `SYSTEM_NETWORK_INTERFACE` | `eth0` | `enX0` |
| `BACKUP_SCHEDULE_ENABLED` | `false` | `true`, activado expresamente |

`PUBLIC_URL` no lleva barra final: Compose añade `/grafana/` y `/alertmanager/`. No modifica el bind web, la confianza TLS ni los SAN del certificado. Se mantienen `WEB_BIND`, las rutas de almacenamiento y `TLS_KEY_GID` como parámetros separados. Los secretos continúan en sus archivos privados.

`.env.example` documenta los valores iniciales, no la configuración privada de una instalación existente. Si hay un `compose.override.yaml`, no basta con borrarlo: primero hay que trasladar sus valores a `.env` y contrastar la salida completa de `docker compose config --format json`, conservando identidades, comandos, volúmenes y automatizaciones. `docker compose config --quiet` valida sin arrancar ni recrear servicios.

## Preparación inicial y despliegue en VM Linux (H4.4)

**Receta para el despliegue que realizará el usuario al finalizar todo el proyecto, no despliegue realizado.** Preparar la VM o su acceso no es requisito para cerrar esta consolidación documental ni para avanzar con la Parte 2. Sus valores reales se concretarán al instalar; `192.168.1.128` pertenece al LXC de desarrollo, no es un destino VM. Esta guía no autoriza crear máquinas, cambiar host/firewall/DNS/Nginx Proxy Manager ni reiniciar equipos. H4.4 (#20) consolida documentación y evidencias progresivas para la **única entrega final conjunta de Partes 1 y 2** de H7.4 (#32): no exige ahora memoria terminada, vídeo grabado ni entrega académica separada de Parte 1.

### 1. Prerrequisitos que confirmar en la VM real

- Ubuntu 24.04 preparado por el operador, Git, Python 3.12 y uv, OpenSSL, Docker Engine y plugin Docker Compose, con acceso SSH por clave propia y huella de servidor verificada. La base pide Python 3.12 o posterior como herramienta, pero **el proyecto exige `>=3.12,<3.13`**: usar Python 3.12 para estos comandos. No instalar paquetes ni modificar privilegios automáticamente desde esta guía.
- Motor Docker disponible, con arranque al inicio habilitado por el operador; cuenta con acceso autorizado a Docker y capacidad/espacio suficiente para imágenes y almacenamiento persistente. `unless-stopped` no sustituye habilitar el motor ni demuestra arranque tras reboot. No crear unidades systemd propias ni cron para la aplicación.
- **Identidad y permisos coherentes**: comprobar `id -u` e `id -g` antes de crear secretos. La imagen API declara `USER 1000:1000`; `SERVICE_USER` permite seleccionar la identidad del operador para API, observabilidad y backup, sin cambiar la identidad de PostgreSQL o Nginx. El secreto de aplicación sigue siendo 0600. Ajustar la variable al propietario real de secretos y directorios; no hacerlos legibles a todos ni aplicar `chown` indiscriminados.
- Acceso propio del usuario al repositorio **privado** `ONE-18/ingSer-wrk-indv` desde la VM (por ejemplo, clave propia autorizada en GitHub). No copiar tokens, contraseñas, claves privadas ni secretos del LXC/Hermes a la VM, ni incluir credenciales en URLs o comandos. La clave de administración SSH y la de acceso Git tienen funciones distintas.
- Elegir IP de la VM, nombre de acceso y ruta local de datos. Puertos previstos: TCP22 (SSH por clave), TCP443 (HTTPS Nginx) y TCP80 (redirección y certificado público). Confirmar disponibilidad; no abrir puertos globalmente ni cerrar servicios ajenos. API8000 y PostgreSQL5432 quedan **solo internos**, sin publicación; verificar después su exposición real.

Consultas previas en la VM, sin instalar ni reiniciar nada:

```bash
cat /etc/os-release
id
python3.12 --version
uv --version
openssl version
git --version
docker version
docker compose version
systemctl is-enabled docker
ss -ltn
```

La consulta del motor no cambia systemd. Si falta un prerrequisito, acordar su preparación antes de continuar. Las herramientas verificadas en el LXC no acreditan su existencia ni versiones en la VM.

### 2. Clonar código aprobado y parametrizar antes del primer arranque

Desde la cuenta operadora de la VM, en un directorio padre elegido y sin un clon `ingSer` previo:

```bash
git clone --branch master --single-branch git@github.com:ONE-18/ingSer-wrk-indv.git ingSer
cd ingSer
git status --short
git rev-parse HEAD
```

Contrastar el SHA con la revisión de `master` aprobada en Project Viewer; no desplegar una punta posterior no revisada. La rama documental de trabajo no autoriza publicación ni despliegue. Mantener el directorio/nombre de proyecto (`ingser` en Compose) durante futuras actualizaciones para no apuntar a otro almacenamiento.

Usar **Bash**, ejecutar los bloques en orden y detenerse ante cualquier error. En esa misma sesión, configurar los valores reales, no los ejemplos del LXC:

```bash
set -eu
read -r -p 'IP de la VM confirmada por el operador: ' VM_IP
read -r -p 'Nombre DNS elegido para el certificado: ' VM_NAME
read -r -p 'Interfaz de red del host que se observará: ' SYSTEM_NETWORK_INTERFACE
: "${VM_IP:?Falta la IP real de la VM}"
: "${VM_NAME:?Falta el nombre elegido}"
: "${SYSTEM_NETWORK_INTERFACE:?Falta la interfaz del host}"
export VM_IP VM_NAME SYSTEM_NETWORK_INTERFACE
export DB_DATA_DIR=./data/vm/postgres
export TLS_KEY_GID="$(id -g)"
export SERVICE_USER="$(id -u):$(id -g)"
export PUBLIC_URL="https://$VM_NAME"
# Creación exclusiva: no sobrescribir la configuración de otra instalación.
(set -o noclobber; printf 'WEB_BIND=%s\nWEB_PORT=80\nDB_DATA_DIR=%s\nTLS_KEY_GID=%s\nSERVICE_USER=%s\nPUBLIC_URL=%s\nSYSTEM_NETWORK_INTERFACE=%s\n' \
  "$VM_IP" "$DB_DATA_DIR" "$TLS_KEY_GID" "$SERVICE_USER" "$PUBLIC_URL" "$SYSTEM_NETWORK_INTERFACE" > .env)
```

`.env` local solo contiene parámetros, **nunca credenciales**. Si ya existe, revisar/adaptar conscientemente esos parámetros en lugar de repetir su creación. No usar la IP predeterminada de `.env.example` en la VM. `WEB_BIND` limita la interfaz publicada y `DB_DATA_DIR` selecciona un bind mount: su ruta debe permanecer estable y no pertenecer a otra instalación. Las variables exportadas tienen precedencia sobre `.env`; mantenerlas coherentes o abrir una sesión sin sobrescrituras al operar después.

### 3. Directorios y secreto administrador nuevo, local y privado

Desde la raíz del clon, crear el directorio elegido y el secreto administrador sin mostrar su valor ni reemplazar uno existente. Este bloque es para instalación nueva; si detecta un secreto existente se detiene para revisar el estado, no lo rota:

```bash
mkdir -p -- "$DB_DATA_DIR"
python3.12 - <<'PYSECRET'
import os
import secrets
from pathlib import Path

if (os.getuid(), os.getgid()) != (1000, 1000):
    raise SystemExit('Se requiere operador UID/GID 1000:1000; detener y revisar')
directory = Path('secrets')
if directory.is_symlink():
    raise SystemExit('secrets no puede ser un enlace simbólico')
directory.mkdir(mode=0o700, exist_ok=True)
if not directory.is_dir() or directory.stat().st_mode & 0o077:
    raise SystemExit('secrets debe ser un directorio privado 0700')
fd = os.open(directory / 'db-dev-password', os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
with os.fdopen(fd, 'w') as stream:
    stream.write(secrets.token_urlsafe(32) + '\n')
print('Secreto administrador local creado, sin mostrar su valor')
PYSECRET
```

El nombre `db-dev-password` se conserva porque Compose referencia ese archivo también en la VM; **no indica copiar el secreto de desarrollo**. No preparar otro rol/BD ni leer el secreto administrador para aplicar SQL. No cambiar propietarios/permisos de datos existentes por rutina. Datos, `.env`, secretos, certificados y `.venv` son locales excluidos de Git y del contexto de imagen. Custodiarlos por separado del código; Git no es su backup.

### 4. Dependencias bloqueadas y pareja TLS propia de la VM

```bash
export PATH="$HOME/.local/bin:$PATH"
export UV_PYTHON_DOWNLOADS=never
uv sync --locked --python /usr/bin/python3.12
uv run --locked --python /usr/bin/python3.12 python scripts/create_dev_certificate.py \
  --hostname "$VM_NAME" --ip "$VM_IP"
stat -c '%a %u:%g %n' secrets secrets/db-dev-password secrets/tls secrets/tls/servicedesk.key
stat -c '%g' secrets/tls/servicedesk.key
```

Se necesita acceso a las dependencias de `uv.lock` y las imágenes fijadas por digest para build/arranque. `--locked` no actualiza el lockfile. Añadir `--offline` solo si se preparó previamente la caché requerida; una VM nueva no la hereda del LXC. No instalar las pruebas externas para arrancar la aplicación.

El generador incorpora el nombre, la **IP real** y 127.0.0.1 al SAN. Conserva una pareja existente y valida nombre/IP/fechas; no renueva ni rota automáticamente. Si falta un archivo o no cubren el destino, detenerse y acordar la corrección sin sobrescribir ni borrar claves. La clave queda 0640 y el certificado público 0644 en `secrets/tls`0700. Confirmar que `TLS_KEY_GID` en `.env` y en la sesión coincide con el **GID numérico real** de `stat`, pues puede heredarse del directorio. Si difiere, adaptar ese parámetro antes de Compose, no ampliar permisos. Solo Nginx recibe la pareja; solo API recibe `app-db-password`.

### 5. Arrancar solo BD, preparar rol y esquema, después el proyecto completo

```bash
docker compose config --quiet
docker compose up -d --wait db
uv run --locked --python /usr/bin/python3.12 python scripts/init_app_db.py
docker compose exec -T db psql -X -U servicedesk_app -d servicedesk \
  -v ON_ERROR_STOP=1 --single-transaction < schema.sql
docker compose up -d --build
docker compose ps
```

Detenerse si falla cualquier paso. Compose contiene `web` (Nginx), `api` (FastAPI) y una única `db` (PostgreSQL18 fijado por digest), con healthchecks y política `unless-stopped`; no hay segunda BD, perfil de pruebas ni servicios adicionales. En esta fase solo `db` arranca antes del bootstrap. `init_app_db.py` crea/conserva el secreto privado de aplicación, crea el rol por socket y **valida su contraseña desde el host Linux hacia la IP bridge privada** antes de conceder permisos. Ese acceso host→bridge requiere el Docker Engine Linux de esta receta, pero no publica5432. La aplicación usa después `db:5432` en la red Compose.

El esquema se aplica como `servicedesk_app` por socket interno y en una sola transacción: no necesita contraseña en argumentos ni descubrir una IP para instalar tablas. `schema.sql` crea tablas y usuarios demo sin borrar filas. `CREATE TABLE IF NOT EXISTS` permite repetir la preparación, pero **no migra, convierte ni valida un esquema previo diferente**. No hay migraciones, upgrades/downgrades ni inicialización automática de tablas en cada arranque.

### 6. Nombre, confianza TLS y verificación posterior

Para acceso por nombre, configurar su resolución **en el cliente autorizado** hacia la IP real (entrada hosts o DNS acordado); usar la IP directamente es válido si figura en SAN. No reutilizar automáticamente la entrada `servicedesk.test` del LXC si debe seguir accesible. No se modifica DNS global desde esta receta.

Transferir al cliente únicamente el certificado **público** `secrets/tls/servicedesk.crt`, por SSH verificado o por `http://IP_REAL_VM/servicedesk.crt`. Antes de confiar, comparar por un canal conocido la huella SHA256 del certificado codificado en **DER**, no el hash del texto PEM:

```bash
openssl x509 -in secrets/tls/servicedesk.crt -noout -fingerprint -sha256
# Cálculo equivalente sobre DER (también en la copia pública del cliente):
openssl x509 -in secrets/tls/servicedesk.crt -outform DER | openssl dgst -sha256
curl --fail-with-body --cacert secrets/tls/servicedesk.crt \
  --resolve "$VM_NAME:443:$VM_IP" "https://$VM_NAME/health"
curl --fail-with-body --cacert secrets/tls/servicedesk.crt "https://$VM_IP/health"
```

Instalar la confianza del certificado en navegador/sistema cliente según su política y verificar nombre/SAN y caducidad; **nunca transferir la clave privada ni usar `-k` como aceptación**. HTTP80 solo exceptúa la descarga del certificado público; el resto redirige a HTTPS443. Comprobar además web/recursos, CRUD y comentario mediante navegador→Nginx→API→PostgreSQL con datos sintéticos identificables, persistencia por SQL independiente y ausencia de acceso externo a PostgreSQL desde un cliente autorizado al destino/puerto exactos. Registrar origen, fecha, SHA, procedimiento y resultado real en #57; un healthcheck verde no acredita esos recorridos. No hacer escaneos ni limpiar filas ajenas.

El arranque automático debe demostrarse en la VM real con motor Docker y servicios sanos tras reboot **solo con autorización y ventana específicas**. Reiniciar API/web no equivale a ese ensayo. Reutilizar evidencia válida de #31 para #57 sin duplicar el reboot. Hasta entonces, reproducibilidad VM y recuperación completa permanecen pendientes.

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

## Ejecutar y actualizar con Git y Docker Compose

Después de la preparación inicial, operar desde la raíz del mismo clon en la VM confirmada (o en `/home/dev/ingSer` únicamente para desarrollo). Antes de actualizar, acordar los cambios aprobados, comprobar una copia de seguridad consistente y custodiada de datos/secretos y revisar el diff entrante, especialmente si cambia el esquema. Esta guía no crea backups programados ni autoriza restauraciones.

```bash
# Árbol limpio: no continuar si hay modificaciones o ficheros sin revisar.
set -eu
git status --short
test -z "$(git status --porcelain)"
test "$(git branch --show-current)" = master
git fetch origin
git log --oneline HEAD..origin/master
git diff --stat HEAD..origin/master
# Revisar contenido y contrastar el SHA destino con la aprobación en Project Viewer.
# Si contiene cambios no aprobados, detenerse; no ejecutar pull ni despliegue.
git pull --ff-only origin master
git rev-parse HEAD
docker compose config --quiet
# Actualiza el proyecto COMPLETO; no limitarlo a api.
docker compose up -d --build
docker compose ps
```

Son pasos con revisión humana intermedia, no un bloque a ejecutar a ciegas: detenerse ante errores, cambios locales, divergencia Git o SHA no aprobado. No usar reset/clean/stash automático para forzar árbol limpio ni merge/rebase/force-push para sortear `--ff-only`. Si el remoto avanza entre revisión y pull, cotejar el SHA final **antes** de Compose y detener el despliegue si ya no es el aprobado. No cambiar ruta de datos, nombre de proyecto ni secretos; no ejecutar `down -v`, borrar datos/secretos, rotar claves o repetir el bootstrap por una actualización ordinaria. Un cambio incompatible de esquema exige revisión específica: `schema.sql` no lo migra.

Tras el arranque, comprobar health, HTTPS con confianza y nombre válidos, recursos web y recorrido funcional acordado; registrar SHA/evidencia en Project Viewer. Conservar datos previos y limpiar solo pruebas propias. Un build correcto no demuestra aceptación funcional ni arranque tras reboot.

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

## Matriz progresiva de evidencias de Parte 1 (H4.4 / H4.P)

Inventario para la **única entrega final conjunta de Partes 1 y 2** de H7.4 (#32), según decisión #130. No es memoria final ni paquete académico terminado; tampoco exige cerrar #57 para documentar lo disponible o comenzar la preparación autorizada de Parte 2. Las notas canónicas de Project Viewer conservan resultados y SHAs; los apartados históricos de este README describen su entorno y fecha, no una nueva ejecución. H2.4 conserva su aceptación pendiente.

| Apartado / criterio | Evidencia disponible y alcance | Verificación actual #57 en LXC | VM y material final pendiente |
| --- | --- | --- | --- |
| Arquitectura y comunicaciones | Guía y H1/H4.1: cliente HTTPS → Nginx (web/proxy) → API → PostgreSQL; Compose/Dockerfile/configuración versionados. Web solo consume API; sin autenticación de aplicación. | Diseño reutilizable; no implica nueva medición de runtime. | Confirmar destino, recursos y comunicaciones reales; incorporar diagrama y explicación a documentación final. |
| Modelo y cuenta técnica | `schema.sql`, modelos y H2/H3: users/incidents/comments, claves, UTC y `servicedesk_app` no administrador. SQL/ASGI históricos no prueban VM. | Reutilizar evidencia dentro de su alcance; no ejecutar suites por consolidar README. | Preparar esquema/secretos nuevos en VM y documentar identidad técnica efectiva sin credenciales. |
| Crear, consultar, modificar y borrar incidencia; añadir comentario (guía p14) | Comprobaciones H3 y navegador H4.1 con SELECT independiente y limpieza selectiva; no aceptación integral actual. | **Verificado en LXC** (#57, nota #133): POST201, GET200, PUT200, comentario201 y DELETE204; GET posterior404. Incidencia/comentario propios retirados por la UI, SQL y huellas previas conservados. | Confirmar recorrido final y anexar resultados/capturas sanitizados sin datos privados. |
| Integración Web → API → PostgreSQL (guía p14) | H4.1 documenta recorrido real en su entorno de entonces; H4.2/H4.3 acreditan entrada Compose HTTPS, no todos los flujos funcionales actuales. | **Verificado en LXC** (#133): operaciones desde la web real, API y SELECT independiente antes/después del reinicio. El navegador usó una excepción del origen; no se usa como prueba de confianza TLS. | Demostrar despliegue real y recorrido en VM; no sustituir por ASGI ni healthcheck. |
| TLS, resolución y confianza | H4.2 aceptado: SAN nombre/IP del LXC, validación TLS, redirección y confianza Windows confirmada. Certificado público y clave privada diferenciados. | Validación actual con CA explícita y nombre/SAN en curl, sin -k (#133). La excepción del navegador solo permitió el recorrido funcional, no acredita confianza instalada en él. | Pareja VM local; cotejar GID/SAN/DER y validar confianza desde cliente. |
| Seguridad, logs y persistencia | H4.3 aceptado (#19, nota #129): identidades reales, secretos por archivo, logs acotados/UTC, mounts, ausencia de privileged/socket y solo web publicada en LXC. No auditoría global del firewall ni rotación forzada. | Inspección reutilizada, sin nuevos ensayos implícitos. | Revalidar permisos/publicaciones y almacenamiento efectivo en VM; justificar 22/80/443. |
| PostgreSQL inaccesible desde exterior (guía p14) | Compose y H4.3 muestran db sin puertos publicados; inspección no equivale a prueba externa. | **Verificado en LXC** (#133): conexión desde Hermes a 192.168.1.128:5432 rechazada, con HTTPS operativo en el mismo destino. Sin escaneo ni cambios de firewall. | Comprobación acotada al destino VM autorizado, distinguiendo cliente, interfaz y alcance. |
| Reinicio API y recuperación (guía p14) | Política y comandos documentados en H4.3, sin ensayo en esa revisión. Compose reinicia web junto a API en operación explícita. | **Verificado en LXC** (#133): reinicio autorizado API/web, respuesta HTTPS200 posterior y recarga/SQL con datos conservados. BD sin reinicio; tres servicios healthy. | Corroborar recuperación en entorno de entrega; no confundir con reboot. |
| Arranque automático tras reinicio VM (guía p14) | Docker habilitado en LXC y `unless-stopped` inspeccionado; no prueba de reboot. | No reiniciar LXC; reinicio API/web no cubre este criterio. | **Diferido al final**: el usuario desplegará entonces en su VM; registrar reboot/arranque con su permiso y ventana. Reutilizar evidencia válida de #31 en #57. |
| Preparación/despliegue/actualización Git + Compose | Receta H4.4 contrastada con fuentes actuales, sin transportar recursos privados. No ejecutada en VM nueva. | Receta documental contrastada con las fuentes; resultados LXC de #57 registrados en #133. No se ha ejecutado la receta en una VM nueva. | Ejecutar receta en VM autorizada; registrar SHA, aplicación real, salud, límites y actualización sin pérdida. |
| Documentación, código, configuraciones y audiovisuales | README y fuentes versionadas sirven de base; resultados/decisiones en Project Viewer. Se conservan contenidos de ambas partes (guía pp15–16 y pp31–33). | Recopilación progresiva, no entrega académica separada ni aceptación automática. | #32 reúne ambas partes, memorias/materiales reproducibles sin secretos y vídeos con límite de 5 minutos por parte; no se decide ahora un único PDF o vídeo ni se afirma grabación/entrega docente. |

### Resultado actual de H4.P en desarrollo

La nota #133 de Project Viewer registra el recorrido real del 2026-12-13 sobre el código de aplicación `ac6db35efe9cc9bd64ba3e8895905b83a2a59cc5`: creación, consulta, modificación, comentario y borrado desde la web de la incidencia propia #306 y comentario #41, con SELECT independiente. Tras el reinicio autorizado `docker compose restart --timeout 10 api`, Compose reinició también web; BD no se reinició ni recreó. API/web conservaron contenedor, imagen y mounts y cambiaron su hora de inicio. Se comprobaron edición y comentario conservados desde SQL y la web antes de borrar únicamente esos registros sintéticos; las huellas de las tres tablas volvieron exactamente al estado previo, sin restablecer secuencias.

La primera respuesta HTTPS200 se observó a los 13.71 segundos desde iniciar el comando y los tres servicios estaban observados healthy a los 27.433 segundos. Estos tiempos incluyen la operación y la observación: **no son una medición exacta de la ventana de indisponibilidad**. PostgreSQL rechazó conexión directa a 192.168.1.128:5432 desde Hermes, fuera del LXC de desarrollo; no demuestra todavía la exposición de una VM distinta.

El navegador de automatización rechazó inicialmente el autofirmado por autoridad no confiable. El recorrido funcional utilizó una excepción solo para el origen propio en ese perfil, sin desactivar globalmente la validación; se cerró la pestaña utilizada, pero no se afirma que haya expirado la excepción del perfil. **Esa excepción no es evidencia de aceptación TLS.** La cadena y el nombre/SAN se validaron por separado con curl, CA explícita y sin `-k`; la confianza Windows confirmada por el usuario es evidencia diferente. No se afirma confianza instalada en el navegador automatizado.

El usuario acepta los resultados de H4.P en LXC y la documentación de H4.4. H4.P conserva pendientes los criterios de despliegue, exposición y reboot/arranque automático en VM: **el usuario realizará el despliegue al terminar todo el proyecto**, sin que ello bloquee el desarrollo de la Parte 2 ni el cierre documental de H4.4. No se presentan esos criterios como superados ni se autoriza al agente a desplegar/reiniciar la VM. Las evidencias de la instalación final se incorporarán sin duplicar el ensayo de #31. No se crea una entrega académica separada de Parte 1.

Al actualizar la matriz, distinguir **documentado**, **verificado en LXC**, **verificado en VM** y **pendiente**, con fecha, SHA probado, origen, procedimiento, resultado y referencia concreta de evidencia. No rellenar resultados por inferencia ni marcar objetivos `done` sin aceptación. Los ensayos de Parte 2 permanecen en sus propios objetivos; no se añaden monitorización, backups programados, servicios de pruebas ni requisitos TDD en H4.4.


## Indicadores y alcance de monitorización (H5.1, aceptado)

Se definen antes de instalar monitorización permanente, conforme a la guía pp20–23. Esta fase **no implementa `/metrics`, Prometheus, Grafana ni alertas**; corresponden a H5.2–H5.4. La VM se desplegará por el usuario al terminar todo. Las métricas se separarán por contexto: `lxc_dev`/entorno final, origen y servicio; el LXC compartido no equivale al proceso API ni al host Proxmox.

### Qué se medirá y por qué

Fuentes y nombres siguientes son un diseño para H5.2, no series que ya publique la API. Ventana inicial propuesta de 5 minutos para tasas/percentiles; no fija umbrales de alerta ni objetivos de rendimiento.

| Indicador | Definición/unidad y fuente prevista | Justificación y alcance |
| --- | --- | --- |
| CPU | Tiempo de CPU acumulado y su tasa, en segundos y núcleos usados; para el cgroup visible, `cpu.stat/usage_usec`. Porcentaje solo con denominador/capacidad verificados. | Detectar presión/saturación. Distinguir cgroup delegado, vista de kernel y proceso; 4 CPUs de afinidad no prueban cuota ilimitada o reservada. No atribuir automáticamente `node_cpu_seconds_total` al uso exclusivo del LXC o ServiceDesk. |
| Memoria | Consumo en bytes del cgroup raíz visible (`memory.current`) y capacidad/límite efectivo si se conoce. `memory.max=max` significa sin límite en ese nivel, no ausencia de límites de ancestros. | Detectar presión sin representar RAM del kernel compartido como asignación del LXC. `MemAvailable` del exporter en LXCFS requiere corroboración y no se acepta para RAM del LXC por el solo hecho de existir. |
| Disco | Capacidad y bytes disponibles del filesystem que contiene los datos; porcentaje disponible = disponibles/capacidad. | Prevenir agotamiento del almacenamiento compartido. No equivale a tamaño de PostgreSQL, a I/O exclusivo de la aplicación ni a espacio de una capa overlay. |
| Red | Contadores de bytes RX/TX y sus tasas en B/s por interfaz LAN validada. | Detectar cambios de tráfico. En desarrollo `eth0` es una interfaz observada del LXC; no sumar indiscriminadamente loopback, bridges y veth. La interfaz del exporter aislado no es la LAN del LXC. |
| Carga | Load average 1/5/15 como referencia, con el contexto exacto de `/proc/loadavg` identificado. | Señal de trabajo en ejecución/espera; no porcentaje CPU ni diagnóstico suficiente por sí solo. Coincidir con una lectura del LXC no prueba aislamiento de la carga del kernel compartido. |
| Peticiones/RPS | Contador acumulado de respuestas API y tasa por segundo, por método/ruta normalizada/código. | Medir actividad del servicio. Separar `/health` y `/metrics` del tráfico de negocio para que las sondas no simulen demanda de usuarios. |
| Errores | Conteo y tasa de respuestas 5xx sobre peticiones de negocio; registrar 4xx por separado. Sin tráfico: sin muestra/N/A, no error demostrado ni disponibilidad garantizada. | Detectar fallos de servidor sin confundir validación/404 con avería. El 503 de salud pertenece a disponibilidad, no al contador de negocio. |
| Latencia | Histograma de duración HTTP en segundos, con media y p95 derivados; por ruta normalizada, sin IDs. | Detectar degradación. p95 es una estimación de la distribución; no es la media ni se obtiene promediando percentiles entre instancias.[6] |
| Disponibilidad API | Distinguir `up` del scrape, respuesta de proceso y resultado del recorrido HTTPS `/health`. | Un scrape correcto solo prueba acceso a métricas. `/health`200 acredita API y consulta de BD en ese instante; 503 puede demostrar API viva pero dependencia no disponible. |
| Disponibilidad PostgreSQL | Resultado de la consulta real `SELECT 1` del health existente, con la identidad técnica de aplicación. | Es el mínimo exigido de BD, no CRUD completo. Si API/sonda no pueden responder, estado BD desconocido/no observado; no inferir automáticamente que PostgreSQL cayó. No exige otro rol o una segunda BD. |

La instrumentación usará contadores para eventos, gauges para estados/consumo y un histograma para duración.[5] Etiquetas propuestas acotadas: método, plantilla de ruta y código; contexto/servicio en la recopilación. Por ejemplo, `/api/incidents/{incident_id}` y `/api/incidents/{incident_id}/comments`, no cada ID concreto. Rutas no reconocidas se agrupan como `unmatched`. Nunca usar usuario, email, título, comentario, query completa o ID como etiqueta; se sigue la recomendación de limitar cardinalidad.[4] No se crean SLO, cobertura, CI, nuevas suites o escenarios de carga por esta definición.

### Qué se comprobó realmente en el LXC

Evaluación acotada del 2026-12-13, artefactos `.git/h5-1-indicators/` y objetivo #21 en Project Viewer:

- El LXC presenta `/proc/meminfo` mediante LXCFS (mecanismo de virtualización descrito por su proyecto oficial).[3] En la captura: `MemTotal=8589934592` bytes. Dentro de la API y de Node Exporter sin adaptar `/proc`, el valor observado es `16542715904` bytes. Esta segunda vista no se puede presentar como RAM asignada al LXC ni como una medición autorizada de todos los recursos físicos Proxmox.
- Cgroup v2: se observaron afinidad/cpuset de 4 CPUs y `cpu.max=max 100000`, `memory.max=max` en la raíz visible. No son prueba de que los ancestros ocultos no limiten recursos. `memory.current` de esa raíz agrega su contexto delegado, no solo el ServiceDesk.
- Se probó la imagen oficial Node Exporter v1.13.1, fijada por el digest `sha256:011e2d12c5bff759b90804bda642664775d7b4b127bf5148539bb82d3f590bb7`. Los contenedores fueron efímeros: UID65534, raíz de contenedor solo lectura, capacidades retiradas, sin privilegios, Docker socket, host PID/network ni puertos publicados. Se retiraron todos; solo queda la imagen en caché, no un monitor permanente.
- El intento de montar archivos directamente sobre el `/proc` protegido del contenedor fue rechazado por runc y se retiró. No se cambiaron políticas ni privilegios. La alternativa empleó las opciones soportadas `--path.procfs`/`--path.rootfs`, leyendo únicamente archivos concretos de metadatos bajo otro directorio y un directorio vacío del filesystem del proyecto; nunca se montó `/` del LXC ni sus secretos.
- En esa alternativa la capacidad RAM coincidió con 8GiB, pero `MemAvailable` exportado fue `8586518528` frente a `5899927552` bytes observados en el LXC al finalizar la captura. La diferencia es compatible con una vista dependiente del contexto lector de LXCFS, no con una medida validada del agregado LXC; no se han aislado todas sus causas.[3] **Acertar el total no valida el consumo/disponible del LXC**. Esa serie no se usará como RAM disponible del LXC sin otra fuente corroborada.
- El filesystem probado coincidió en capacidad (`52521566208` bytes) con el que aloja el proyecto, sin leer sus datos. La captura observó 4.54 GB (8.65 %) disponibles. Es una advertencia de capacidad del LXC compartido, no una causa atribuida a esta aplicación; no se borró ni compactó nada.
- La red siguió perteneciendo al exporter aislado: no aparecía `eth0` del LXC aunque existía una fuente `/proc` alternativa. El código de v1.13.1 confirma que netdev usa Netlink por defecto; cambiar `path.procfs` por sí solo no cambia el namespace consultado por Netlink.[2]
- Todos los collectors habilitados informaron éxito incluso con esas diferencias. **Un scrape o collector verde no acredita el alcance semántico de las métricas.** CPU/carga coincidentes son lecturas de la vista visible, no prueba de consumo exclusivo del LXC, la API o el host físico.

### Decisión propuesta para H5.2, sin aplicarla todavía

No desplegar Node Exporter con sus valores Docker predeterminados y etiquetarlos como sistema LXC: su documentación advierte que dentro de Docker se debe comprobar el alcance del host.[1] Mantener el mecanismo de exportación del sistema, pero validar cada familia: filesystem mediante una referencia vacía/solo metadatos del mismo almacenamiento; red con fuente de la interfaz correcta (si se usa `/proc`, no dejar Netlink consultando otro namespace); consumo CPU/RAM mediante los contadores cgroup adecuados y límites identificados, sin interpretar `max` como infinito ni usar el `MemAvailable` engañoso. La lectura acotada de esos contadores es una alternativa a montar toda la raíz, usar `privileged` o introducir cAdvisor/socket Docker por defecto; su integración concreta queda por implementar y comprobar en H5.2.

No se ha validado aún un despliegue permanente que cubra todas las familias. Si una fuente exige privilegios/montajes excesivos, detenerse y acordar alternativa; no ampliar permisos o publicar servicios por inferencia. Las métricas que no tengan alcance validado se marcarán desconocidas/no aptas, en lugar de presentarlas como correctas. Al instalar en la VM final habrá que corroborar sus propios namespaces, cgroups, interfaz y filesystem; el LXC no sustituye esa comprobación.

Fuentes primarias consultadas: guía pp20–23; README y `collector/netdev_linux.go` del repositorio oficial `prometheus/node_exporter` en v1.13.1; README oficial `lxc/lxcfs`; documentación Prometheus «Instrumentation» y «Metric types». URLs y copia de las fuentes pertinentes en la evidencia auxiliar; son referencias técnicas, no autorizaciones de despliegue.

Sources:
[1] https://raw.githubusercontent.com/prometheus/node_exporter/v1.13.1/README.md — node-readme
[2] https://raw.githubusercontent.com/prometheus/node_exporter/v1.13.1/collector/netdev_linux.go — netdev
[3] https://raw.githubusercontent.com/lxc/lxcfs/main/README.md — lxcfs
[4] https://github.com/prometheus/docs/blob/a3b8f4859b5b03b570a4fe494c7a039930c35e6c/docs/practices/instrumentation.md — instrumentation
[5] https://github.com/prometheus/docs/blob/a3b8f4859b5b03b570a4fe494c7a039930c35e6c/docs/concepts/metric_types.md — types
[6] https://github.com/prometheus/docs/blob/a3b8f4859b5b03b570a4fe494c7a039930c35e6c/docs/practices/histograms.md — histograms


## Instrumentación y recopilación (H5.2, aceptado)

### Componentes y acceso

Compose añade únicamente Prometheus v3.17.0, fijado por digest. La instrumentación de la API también exporta las métricas de sistema, sin servicios Node Exporter ni Blackbox. Grafana y Alertmanager se incorporan en sus objetivos correspondientes. No añade otra BD, usuarios técnicos, autenticación ni puertos públicos: la API y Prometheus siguen internos; solo `web` publica 80/443. `/metrics` no figura en OpenAPI ni se reenvía desde Nginx: su acceso HTTPS público devuelve 404. La ausencia de publicación no sustituye autenticación frente a procesos con acceso a la red privada de Docker.

- **API (`api:8000/metrics`)**: `prometheus-client==0.26.0`, registry propio, contador `servicedesk_http_requests_total{method,route,status}` e histograma `servicedesk_http_request_duration_seconds`. Las rutas son plantillas, nunca IDs, query strings, cuerpos o usuarios; los métodos no previstos se agrupan como `OTHER` y las rutas desconocidas como `unmatched`. Se excluyen `/health` y `/metrics`; para tráfico de negocio se seleccionan las rutas `/api/...`, sin confundir documentación u otros 404 con operaciones de negocio. El histograma observa hasta el último body enviado; una respuesta incompleta/error previo cuenta una vez como fallo500, y un error posterior a una respuesta completada no la duplica.
- **Disponibilidad**: `servicedesk_api_up=1` significa que la API responde a ese scrape; `servicedesk_database_up` ejecuta un `SELECT 1` real con el mismo helper/límites que `/health` y el rol existente `servicedesk_app`. `up` de Prometheus indica scrape, no salud BD. Si la API/sonda no responde, la BD está **desconocida**, no demostrada caída.

### Recursos y fuentes aptas

La API recibe metadatos de solo lectura bajo `/run/system`. La red se monta como directorio `/proc/1/net` en `/run/system/network` y el colector lee únicamente `dev`; evita el bind individual de `/proc/1/net/dev` que impide arrancar el contenedor en el runtime comprobado de la VM. El directorio también hace visibles otros metadatos de red en solo lectura, pero el colector no los consulta. La carga viene de `/proc/loadavg`; no necesita leer datos de PostgreSQL para medir recursos. `servicedesk_system_source_info{source,view}` identifica el origen y `servicedesk_system_source_available{source}` indica si es legible y apto. Cuando una fuente falta o no es apta se omite su muestra, no se inventa consumo cero:

| Familia | Semántica y límite |
| --- | --- |
| `servicedesk_system_load1/5/15` | Carga de la vista proc/kernel disponible, no exclusiva de la API ni prueba de recursos físicos. |
| `servicedesk_system_network_receive_bytes_total` / `servicedesk_system_network_transmit_bytes_total` | Contadores de la interfaz elegida mediante `SYSTEM_NETWORK_INTERFACE` (`eth0` por defecto); no se consulta el namespace de red de Docker ni se suman interfaces. En la VM se ha verificado `enX0` y se fija en el override local. Una interfaz ausente marca fuente no disponible, sin cambiar a otra ni inventar cero. |
| `servicedesk_system_cpu_usage_seconds_total` | CPU acumulada del cgroup raíz visible, agregada y no exclusiva del ServiceDesk. Su tasa da cores consumidos. |
| `servicedesk_system_cpu_cpuset_cores` | Tamaño del cpuset visible, no reserva de CPU ni límite efectivo de todos los ancestros. |
| `servicedesk_system_cpu_quota_cores` | Solo cuota finita del nivel visible. `max` se marca no apto para esta muestra numérica; no se interpreta como recursos ilimitados. |
| `servicedesk_system_memory_current_bytes` | Memoria cargada al cgroup raíz visible; no `MemTotal - MemAvailable`, ni RSS exclusiva de la API. |
| `servicedesk_system_memory_total_bytes` | Capacidad de la vista proc, no RAM física verificada. En LXCFS se omite si la API tiene un límite propio finito que altere la vista. |
| `servicedesk_system_memory_available_bytes` | Se omite para LXCFS por la discrepancia observada en H5.1; no se presenta como disponible agregado del LXC. |
| `servicedesk_system_filesystem_size_bytes` / `servicedesk_system_filesystem_avail_bytes` | `statvfs` del filesystem de referencia vacío: capacidad/disponible, no tamaño de BD o de todos los montajes. |

El consumo/capacidad de estas vistas no garantiza un porcentaje efectivo contra límites ancestrales ocultos. En la VM final hay que corroborar cgroups, procedencia de proc, interfaz y filesystem; estas comprobaciones LXC no la sustituyen.

### Preparación y operación con Compose

Antes del `up` de la receta de instalación, crear también el directorio de Prometheus. Por defecto:

```sh
install -d -m 0700 data/dev/prometheus
docker compose config --quiet
docker compose up -d --build --wait --wait-timeout 120
```

Se mantienen los requisitos previos de secretos, certificado y bootstrap SQL de la receta completa. `PROMETHEUS_DATA_DIR` de `.env` puede apuntar a otro directorio existente, propiedad UID/GID1000 para el servicio Prometheus. No usarlo para datos PostgreSQL. `SYSTEM_FS_PATH` permite elegir una referencia vacía, sin información sensible, en el filesystem a observar; el valor por defecto `monitoring/filesystem` está incluido en Git. No borrar datos ni volúmenes para actualizar.

Prometheus usa UID1000, raíz solo lectura, capacidades retiradas y `no-new-privileges`, con256MiB de memoria. Su configuración conserva24h de métricas, objetivo128MiB de bloques y segmentos WAL16MiB; la retención **no es una cuota dura del directorio**, pues WAL, head y trabajo temporal también ocupan espacio. Revisar espacio compartido antes de desplegar; no limpiar otros proyectos automáticamente. Logs de Prometheus limitados a5MiB×2.

Comprobar targets sin publicar la consola ni levantar servidores auxiliares:

```sh
docker compose ps
docker compose exec -T api python -c 'import json,urllib.request; d=json.load(urllib.request.urlopen("http://prometheus:9090/api/v1/targets",timeout=5)); print([(t["labels"]["job"],t["health"]) for t in d["data"]["activeTargets"]])'
```

Hay un único job, `servicedesk-api`, que recopila aplicación, disponibilidad BD y sistema. `up` confirma que Prometheus pudo recopilar `/metrics`; `servicedesk_database_up` confirma la consulta SQL. Si la API no responde, la BD está desconocida, no demostrada caída. La comprobación HTTPS Nginx→API→BD permanece en el healthcheck de `web`, sin añadir una sonda externa permanente. Esta configuración no acredita DNS/firewall ni acceso externo de la VM final. Un contador sin peticiones no demuestra disponibilidad; no hay p95 significativo sin observaciones. Dashboards, consultas/umbrales de alertas y ensayos de caída/carga se reservan a los objetivos siguientes. Los procedimientos y resultados se registran en Project Viewer.


## Dashboard operativo (H5.3, aceptado)

### Interfaz para revisión

Abrir **https://servicedesk.test/grafana/** con la resolución/confianza TLS ya configuradas para ServiceDesk. Nginx publica Grafana bajo esa ruta, sin exponer el puerto3000. La portada es el dashboard **ServiceDesk**, con datasource Prometheus y dashboard provisionados desde los archivos versionados de `monitoring/grafana/`.

La previsualización permite lectura sin iniciar sesión, con el rol Grafana **Viewer**; no permite editar dashboards ni administrar. No es autenticación ni una garantía de privacidad frente a quien tenga acceso a esta web. Registro y formulario de acceso están desactivados; la cuenta administrativa se inicializa con un secreto aleatorio privado, nunca con el valor por defecto. No hay que introducir credenciales para revisar los paneles.

La pantalla presenta estado API/BD, recursos de sus vistas documentadas, RPS,4xx/5xx, duración y disponibilidad. Las consultas filtran el tráfico `/api/...`. Sin observaciones no se inventa una latencia ni un porcentaje de errores. Si la API deja de responder, se muestra indisponibilidad del scrape y la BD queda desconocida, no confirmada caída. La carga del kernel y CPU/RAM del cgroup compartido no son consumo exclusivo de ServiceDesk; los paneles identifican su fuente. Los umbrales visuales iniciales son propuestas justificadas, no reglas Alertmanager activadas ni ensayos de fallo ya realizados.

### Compose y montajes mínimos

Se utiliza sintaxis corta para los binds de configuración y metadatos de solo lectura. No se monta `/` ni `/proc` completo, Docker.sock, secretos ajenos ni se añaden exporters. Cada montaje conservado tiene un uso:

- **Datos de PostgreSQL, Prometheus y Grafana:** persisten al recrear contenedores. Eliminar estos montajes no simplifica de forma equivalente: puede ocultar datos existentes o perder cambios/histórico al reemplazar el contenedor. No se han trasladado ni borrado los datos previos.
- **Web/Nginx y configuración de Prometheus/Grafana:** cargan los archivos versionados en las imágenes oficiales; así no se necesitan imágenes propias extra para empaquetar cada configuración. La configuración de Grafana se agrupa en un solo directorio RO.
- **Metadatos de sistema en la API:** cgroup, meminfo, mountinfo, loadavg y netdev permiten observar las fuentes del entorno en lugar de las vistas Docker equivocadas; son lecturas RO. La referencia de filesystem está vacía y no expone archivos de negocio.
- **Secretos TLS/BD/Grafana:** permanecen como secretos Compose, no valores publicados en Git.

Antes de la primera instalación, añadir a los preparativos de la receta completa:

```sh
install -d -m 0700 data/dev/prometheus data/dev/grafana
python3 -c 'import os,secrets; p="secrets/grafana-admin-password"; fd=os.open(p,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600); os.write(fd,(secrets.token_urlsafe(36)+"\n").encode()); os.close(fd)'
docker compose config --quiet
docker compose up -d --build --wait --wait-timeout 900
```

La generación del secreto es **solo la primera vez**: si ya existe, conservarlo, no sobrescribirlo ni rotarlo para actualizar. `GRAFANA_DATA_DIR` permite una ruta existente propiedad UID/GID1000. Con sintaxis corta de bind, comprobar que todos los archivos/directorios fuente existen antes del `up`; un archivo inexistente no debe convertirse inadvertidamente en directorio. Grafana usa UID1000 y límite512MiB; su directorio persistente no pertenece a PostgreSQL. La receta sigue necesitando los secretos y el bootstrapSQL previos. No usar `down -v` para actualizar.

Grafana y sus paneles quedan disponibles para revisión humana **antes de aprobar o crear commits**. H5.2 tampoco se da por aceptado por continuar esta fase. Alertmanager, reglas de alerta, receptores y pruebas de notificaciones corresponden a H5.4 y no se activan en este objetivo.

En la primera instalación, Grafana puede tardar varios minutos en inicializar su SQLite interno: se permite hasta900s en esta receta. La web depende solo de que su contenedor se haya iniciado, **no** de que Grafana esté healthy; conserva la dependencia de API saludable. Mientras Grafana inicializa, ServiceDesk debe responder y `/grafana/` puede devolver502 temporal. En actualizaciones con datos ya inicializados no se repite ese bootstrap. No reiniciar ni borrar los datos de Grafana por un timeout de la primera inicialización.


## Alertas y notificaciones (H5.4, aceptado)

### Reglas mínimas

Prometheus evalúa `monitoring/alerts.yml` cada15s y envía alertas a Alertmanager interno. No se añaden Blackbox, Node Exporter ni alertas opcionales. Se utiliza únicamente el bot dedicado de Telegram, sin proceso o contenedor adicional:

| Nombre | Condición | Duración | Severidad | Motivo y límites |
| --- | --- | --- | --- | --- |
| `ServiceDeskAPIDown` | `up{job="servicedesk-api"} == 0` | 1min | critical | Detecta fallo sostenido del scrape API, no demuestra que PostgreSQL esté caído. Ausencia de target/muestras es desconocido, no un cero inventado. |
| `ServiceDeskHighCPU` | tasa CPU5min / cpuset visible >90%, con API accesible | 5min | warning | Umbral inicial de saturación sostenida; es CPU del cgroup compartido respecto a cpuset visible, no consumo exclusivo de API ni límites de ancestros. La ventana5min necesita muestras antes de estabilizarse. |
| `ServiceDeskHighHTTPErrorRate` | 5xx/respuestas de `/api/` >5%, con tráfico ≥0.1RPS y API accesible | 5min | warning | Evita avisos por muestras aisladas; Los 4xx no cuentan en el numerador de errores, pero sí entre las respuestas del denominador y en el mínimo de tráfico; las sondas quedan fuera del selector `/api/`. Sin tráfico o sin datos no se inventa una tasa. |

Cada regla incorpora nombre, descripción, condición, duración y severidad. Son umbrales iniciales justificados, no resultado de una calibración mediante carga ni ensayos de CPU o errores HTTP. El ensayo real de indisponibilidad API sí fue autorizado y ejecutado, como se documenta más abajo.

### Interfaz y límites actuales

Abrir **https://servicedesk.test/alertmanager/**. El proxy permite lectura GET/HEAD; bloquea POST/DELETE y otros métodos, por lo que no se pueden crear silencios ni modificar alertas a través de esta vista. No es autenticación: quien acceda a la web existente puede consultar las alertas. Alertmanager9093 no se publica en el host, y sus enlaces de acceso no sustituyen autorización para realizar cambios.

**Telegram está configurado mediante un bot dedicado a ServiceDesk.** La ruta `servicedesk-telegram` lee el token y el ID del chat desde secretos Compose (`secrets/telegram-bot-token` y `secrets/telegram-chat-id`, privados0600 y excluidos de Git), sin sus valores en YAML. `send_resolved: true` habilita los avisos de recuperación. La configuración activa se ha leído de vuelta. El ensayo autorizado de parada API demostró firing en Prometheus, recepción en Alertmanager y dos envíos Telegram sin errores; el usuario confirmó recibir ALERTA. El usuario confirmó también la recepción de RECUPERADA y aprobó la publicación. Ver una alerta en Alertmanager no demuestra entrega al receptor ni completa la fase8 de la guía. No se reutilizan cuentas, SMTP, bots, webhooks ni credenciales de Hermes. La validación de configuración y un `/start` recibido por el bot no prueban entrega de alertas: la cadena se comprueba observando la evaluación, los envíos y la recuperación del ensayo, distinguiendo aceptación del proveedor y confirmación humana.

Agrupación por nombre/severidad, espera inicial15s, cambios de grupo1min y repetición4h. El directorio `ALERTMANAGER_DATA_DIR` persiste deduplicación/silencios sin introducir otra BD de negocio. Prepararlo la primera vez, UID/GID1000:

```sh
install -d -m 0700 data/dev/alertmanager
docker compose config --quiet
docker compose up -d --wait --wait-timeout 120 alertmanager prometheus web
```

Con cambios posteriores en archivos bind de configuración, un `up` puede conservar un proceso con su configuración anterior. Recrear únicamente los servicios cuya configuración cambió, conservando los directorios de datos; por ejemplo:

```sh
docker compose up -d --no-deps --force-recreate --wait --wait-timeout 120 prometheus web
```

Validación focalizada de configuración:

```sh
docker compose run --rm --no-deps --entrypoint /bin/promtool prometheus check config /etc/prometheus/prometheus.yml
docker compose run --rm --no-deps --entrypoint /bin/amtool alertmanager check-config /etc/alertmanager/alertmanager.yml
```

Las reglas se han comprobado con entradas sintéticas aisladas de `promtool`: condiciones sostenidas, espera, recuperación API y ausencia de muestras. Eso **no** es un fallo real ni una notificación entregada; no se inyectaron esas series en Prometheus del proyecto. Las pruebas auxiliares permanecen fuera del repositorio.

### Ensayo controlado y evidencia

El usuario autorizó una única parada breve de API. Ensayo ejecutado el 14 de diciembre de 2026, 00:37:55–00:40:28 UTC: se detuvo solo API, Prometheus pasó por pending/firing, Alertmanager recibió ServiceDeskAPIDown y el usuario confirmó ALERTA en Telegram. Se arrancó el mismo contenedor, volvió a healthy, la regla quedó inactiva y se observó el segundo envío de recuperación. Tiempo desde iniciar la parada hasta finalizar la orden de arranque: 89.27s; dos envíos Telegram y cero fallos según contadores del receptor. Los seis servicios terminaron healthy, HTTPS200, y los contenedores noAPI junto con hashes/conteos de datos de BD permanecieron intactos. No se inyectaron alertas directamente ni se modificaron umbrales. El usuario confirmó RECUPERADA y aceptó la entrega. Para repetir el ensayo, obtener una nueva autorización específica. Sin permiso no detener API/BD, cargar CPU, generar errores de negocio ni reiniciar la VM. El objetivo H5.4 permanece en curso hasta completar y aceptar esa evidencia. La ausencia actual de alertas activas es un estado observado, no una prueba de entrega. No se ejecutan escenarios opcionales de disco/BD ni carga de fases posteriores por rutina.

El bot no incluye respuestas automáticas al comando `/start`: la integración solo envía notificaciones. Para una instalación nueva, crear un bot propio en BotFather, iniciarlo y preparar ambos archivos privados antes del `up`; no clonar ni publicar los secretos de desarrollo.


## Evaluación de Jobs y política de copias (H6.1, aceptado)

### Resultado real de la evaluación

Se evaluó primero la capacidad nativa, sin instalar otro programador ni modificar el daemon. En el LXC se comprobaron Compose5.8.1, DockerEngine29.10.1/API1.57 y endpointlocal `unix:///var/run/docker.sock`. La documentación oficial exige Compose≥5.8 y Engine≥29.10 **con la extensión Jobs habilitada**; la versión por sí sola no prueba esa última condición.[J1][J2]

El parser local acepta `jobs` y los triggers manual/programado. En un proyecto temporal UUID, sin BD/secretos/puertos ni datos del servicio y con imagen ya disponible, se observó:

| Comprobación | Resultado real | Alcance |
| --- | --- | --- |
| `compose config --quiet` con job manual y programado | Ambos retorno0 | Acredita sintaxis, no ejecución nativa. |
| Registro de job programado con `up --no-start` | Retorno1: extensión Jobs del Engine no habilitada | No se registró horario. Se usó un trigger anual futuro para evitar ejecuciones accidentales si el registro hubiera sido aceptado. |
| Job manual de éxito | Retorno0 y salida esperada | Compose advirtió que lo ejecutaba como servicio efímero alternativo; no ejecución nativa ni historialJobs. |
| Job manual con error deliberado | Retorno7 y salida esperada | El error se propaga al cliente en el modo alternativo; no prueba historial nativo. |
| Horario, solapamiento e historial/retención nativos | No ejercitados | Bloqueados por la extensión deshabilitada; no se atribuyen a las ejecuciones manuales. |
| Limpieza y preservación | Contenedores/redes propios retirados; seis servicios existentes con iguales IDs/StartedAt/mounts y healthy | Sin reinicios, escrituras de negocio, instalaciones ni cambios de configuración del daemon o de los servicios existentes; los recursos temporales propios se crearon y retiraron. |

No existe un comando independiente `docker compose jobs`; los jobs se declaran en YAML y se invocan con `run`/`up`. La ausencia de ese comando en la ayuda **no** es la razón del descarte. Tampoco se confunden con los modos job de Swarm.[J1]

La capacidad nativa documentada incluye horarioUTC/zona, política de solapamiento programado y registros de ejecución; no proporciona por sí sola rotación/validación de archivos `pg_dump`. Los disparos programados tampoco arrancan/esperan automáticamente sus servicios dependientes.[J1][J3] Habilitar la extensión requiere cambiar configuración del daemon y reiniciarlo, afectando potencialmente otros proyectos del LXC; Jobs además sigue siendo experimental.[J2] **No se ha hecho ni se solicita como requisito para completar esta guía.**

### Alternativa acordada, todavía no implementada ni activada

Para evitar cambios en el Docker compartido y mantener el despliegue autocontenido, se acuerda **un único contenedor de copias con cron y `pg_dump`**, integrado en Compose, sin Docker.sock, otro PostgreSQL, timerssystemd, cron del host ni dependencia de Hermes/NAS. El usuario ha aceptado esta alternativa; su implementación corresponde a H6.2 y no queda activada por aceptar H6.1. No introducirlo silenciosamente por el fallo de Jobs.

La exclusión mutua, errores y retención deben resolverse explícitamente en el proceso de copias: una sola ejecución sobre el destino, archivo parcial hasta terminar, errores registrados y rotación solo después de disponer de una nueva copia completa/verificada. Un fallo no debe borrar la última copia recuperable. La tarea no se habilita automáticamente por hacer `up` mientras falte validar restauración y aprobar la activación.

### Política acordada

| Aspecto | Acuerdo | Límites y verificación |
| --- | --- | --- |
| Qué | Backup lógico completo de `servicedesk` con `pg_dump` formato custom y rol existente `servicedesk_app` | No copiar en caliente el directorio de datos; no crear cuentas técnicas extra ni incluir secretos/Grafana/Prometheus en el dump de BD. Configuración de aplicación se conserva en Git y secretos se preparan separadamente. |
| Cuándo | Diario a las **03:00UTC** | Hora fija sin cambio estacional; no hay horario activado todavía. |
| Dónde | `./backups/postgres/`, fuera del directorio de datos PostgreSQL, parametrizable para la VM | Archivos privados0600/directorio0700, excluidosGit/imagen. Separación de directorio no es separación de disco/host: no cubre pérdida total del LXC ni del almacenamiento compartido. |
| Retención | **7 copias completas verificadas** de esta tarea | Las parciales/fallidas no cuentan. No borrar otras copias manuales ni archivos ajenos; aplicar rotación solo después de validar la nueva. |
| Verificación | Comprobar éxito `pg_dump`, contenido/lectura del archivo completo y prueba controlada de restauración con datos recuperados visibles por API | Existencia/hash o un índice `pg_restore --list` por sí solos no demuestran recuperación. El procedimiento concreto se implementa en H6.2 y la restauración se verifica en su objetivo, antes de autorizar horario. |
| RPO objetivo | **24h** | Objetivo, no resultado medido. Un backup fallido puede incumplirlo; la mera programación diaria no garantiza este RPO. |
| RTO objetivo | **30min** | Objetivo a medir en el ensayo de restauración, no promesa demostrada ahora. |

El espacio compartido observado al evaluar fue aproximadamente1.87GB libres: no garantiza capacidad futura para siete copias crecientes. Comprobar espacio antes de escribir y fallar conservando copias previas si no es suficiente; no limpiar imágenes, datos o copias ajenas automáticamente. No se ha generado aquí un backup nuevo ni se ha probado una restauración.

La restauración futura debe respetar el único servicio `db`, aislar solo datos sintéticos acordados y no sobrescribir la base de trabajo; cualquier borrado o simulación de pérdida requiere alcance/autorización específicos. No hay permiso para otro stack PostgreSQL ni para reiniciar la VM por esta política.

### Estado y siguiente paso

Evaluación acotada realizada; la planificación nativa no está disponible en este Engine con su configuración actual. El usuario ha aceptado el contenedor programador y la política anterior. La implementación de H6.2 permanece pendiente de iniciar. **No hay copias automáticas habilitadas**, ni se inicia H6.2 o un ensayo de restauración por entregar esta propuesta. Fuentes, comandos, retornos y límites resumidos en Project Viewer; los probes auxiliares quedan fuera del repositorio.

[J1] Docker Docs, Run jobs in Compose: https://docs.docker.com/compose/how-tos/jobs/
[J2] Docker Docs, Manage jobs in Docker Engine: https://docs.docker.com/engine/daemon/jobs/
[J3] Docker Docs, Jobs reference: https://docs.docker.com/reference/compose-file/jobs/


## Copias PostgreSQL verificables (H6.2, aceptado)

### Contenedor y puesta en marcha

El servicio `backup` reutiliza el cliente PostgreSQL18.7 de la misma imagen fijada que `db`; **no arranca otro servidor PostgreSQL**. Añade Supercronic0.2.52 (cron para contenedores), descargado desde su proyecto oficial con SHA256 fijado. Funciona como UID/GID1000, sin puertos, Docker.sock, privilegios o cuentas técnicas nuevas. El contexto `backup/` solo contiene los scripts y configuración públicos, sin enviar datos/secretos al build. La variante actual se ha comprobado en Linuxamd64 y rechaza otra arquitectura en lugar de ejecutar un binario incompatible.

El único almacenamiento persistente del servicio es `BACKUP_DATA_DIR`, por defecto `./backups/postgres`. Solo recibe el secreto existente de aplicación. `/tmp` es temporal para credenciales/TOC; un tmpfs vacío de solo lectura cubre el punto de volumen heredado de la imagenPostgreSQL, evitando otro volumen persistente anónimo. No contiene una segunda BD. Los montajes de los seis servicios anteriores permanecen intactos.

Preparar la ruta privada con propietario UID/GID1000, conservar los secretos ya inicializados y seguir la receta general de instalación. Para esta incorporación:

```sh
install -d -m 0700 backups/postgres
docker compose config --quiet
docker compose build backup
docker compose up -d --no-deps --wait --wait-timeout 60 backup
```

La BD debe estar previamente operativa. **`BACKUP_SCHEDULE_ENABLED=false` es el valor predeterminado y el desplegado.** En ese estado el contenedor solo espera (`sleep infinity`), sin cron ni copia inmediata. No cambiarlo a `true` hasta completar H6.3 y autorizar explícitamente la activación. La entrada cron ya preparada es `0 3 * * *` en UTC; no es una tarea programada activa.

### Ejecutar y comprobar una copia manual

```sh
docker compose exec -T backup /usr/local/bin/servicedesk-backup
docker compose exec -T backup bash -c 'cd /backups && sha256sum -c servicedesk-*.dump.sha256'
docker compose exec -T backup cat /backups/backup.log
```

Cada ejecución usa el rol existente `servicedesk_app` y una credencial temporal PGPASSFILE0600, no una contraseña en argumentos, Git o variables Docker inspeccionables. El secreto nunca se imprime; el archivo temporal se elimina al salir. No cambia roles ni datos. El registro privado contiene UTC, etapa, salida y nombre de archivo, no SQL ni errores de driver que puedan revelar contenido. La ejecución manual muestra ese resultado en su terminal y en `backup.log`; la futura ejecución por cron además lo emitirá al log del contenedor.

Los archivos completos se llaman `servicedesk-FECHAUTC-NONCE.dump`, con sidecar `.dump.sha256`; ambos privados0600 y directorio0700, excluidosGit/imagen. La validación no termina en el hash:

1. `pg_dump` custom debe finalizar correctamente, sin pedir contraseña y con tiempos acotados.
2. El TOC debe contener las tablas de datos `public.users`, `public.incidents` y `public.comments`, con el propietario esperado.
3. `pg_restore --exit-on-error --file=/dev/null` debe leer el archivo completo **sin conectar ni restaurar en una BD**.
4. Solo después se publican el dump y su sidecar, sin sobrescribir nombres preexistentes.

Esto demuestra lectura/integridad del archivo, **no restauración funcional ni cumplimiento de RPO/RTO**. Recuperar los datos y comprobarlos mediante API corresponde a H6.3; no se ha hecho sobre la base de trabajo.

### Retención, bloqueo y fallos

`flock` evita solapamientos de ejecuciones manuales y cron sobre el destino; ocupado devuelve75 sin crear otra copia. `BACKUP_KEEP=7` conserva siete pares completos reconocidos y con hash correcto. La rotación se ejecuta solo tras una nueva copia validada, manteniendo siempre esta última incluso si cambia el reloj. Nunca elimina archivos manuales, huérfanos, corruptos, enlaces o nombres fuera de su patrón; por ello puede haber archivos conservados adicionales que no cuentan como las siete copias verificadas.

Los fallos registran etapa/código y devuelven salida no cero. Solo se limpian los temporales de esa ejecución; no se rota ni borra una copia previa por fallar el dump o su verificación. `BACKUP_MIN_FREE_MB=128` exige esa reserva antes de comenzar; **no es una cuota dura ni garantiza capacidad para crecimiento futuro**. Las copias locales siguen sin cubrir pérdida del LXC/filesystem y no autorizan limpiar otros datos o imágenes.

### Evidencia alcanzada y límites

- Build y parser real de Supercronic correctos, sin ejecutar el horario. Se corrigieron los permisos de recorrido del directorio de crontab durante el build; no se necesitan privilegios de root al ejecutar.
- Copia real conservada de8822bytes con sidecar coincidente, TOC esperado y lectura íntegra correcta; el hash del script dentro de la imagen coincide con la fuente.
- Retención probada en directorio temporal propio con ocho duplicados explícitos de ese archivo y una nueva copia real: quedaron siete pares reconocidos y se conservaron el archivo ajeno al patrón, el enlace y el corrupto. Los duplicados son fixtures, no ocho backups independientes. Se retiró únicamente ese directorio de prueba.
- Un fallo de conexión local provocado solo en el contenedor de prueba devolvió error y conservó todos sus archivos previos; no se detuvo PostgreSQL ni se alteraron sus datos. Los checks focalizados del core con fixtures permanecen fuera del repositorio.
- Siete servicios healthy, seis anteriores sin recreación/reinicio o cambios de montajes; hashes/conteos de datos de BD y copias manuales previas conservados. Solo web mantiene puertos publicados y HTTPS de aplicación/monitores sigue operativo.

La aceptación de esta implementación **no activa el horario**. Sin restauración verificada y autorización posterior no hay backup automático operativo ni RPO/RTO medidos. Procedimientos, hashes y resultados están registrados en Project Viewer; los archivos de evidencia local no viajan en el clon.


## Recuperación aislada (H6.3, aceptado)

### Alcance y protección del destino

El ensayo requiere autorización específica para la base temporal, su pérdida simulada y su limpieza. Se mantiene **un solo contenedor/servidor `db`**; excepcionalmente se crea una **segunda base lógica temporal** `h63_<UUID hexadecimal>`, con propietario `servicedesk_app`. No se añade instancia/stack, rol, puerto ni servidor HTTP. La base original `servicedesk`, sus secuencias, la API pública y los montajes existentes no se modifican. El permiso de este ensayo no autoriza restaurar sobre la base de trabajo, detener servicios ni repetir automáticamente pérdidas o recuperaciones.

`backup/restore.sh` se envía por stdin a Bash en el contenedor existente de copias, que ya dispone del cliente PostgreSQL. Es una operación manual breve, no otro servidor o proceso permanente; no requiere construir/recrear servicios ni instalar el guion en su imagen. Restaura únicamente ese tipo de destino temporal. Antes de ejecutar la restauración exige:

- Tres argumentos explícitos: archivo custom absoluto dentro de `/backups/`, nombre temporal y confirmación idéntica del nombre. Rechaza `servicedesk`, bases del sistema y nombres mal formados antes de leer el secreto o conectar.
- Archivo y sidecar privados, regulares, sin enlaces y con checksum canónico coincidente; lectura completa del archivo. Utilizar solo copias propias de confianza, no archivos de terceros: el hash comprueba integridad, no procedencia.
- Bloqueo compartido con el proceso de copias; conexión con `servicedesk_app`, nunca con administrador. El propietario del destino debe ser ese mismo rol y su comentario debe coincidir con `h63-recovery:<UUID>`.
- Restauración de esquema/datos en una transacción con limpieza solo de los objetos de ese destino; no usa `--create`, no crea/elimina bases ni habilita cron. Credencial temporal privada y errores por etapa sin mostrar SQL, datos o secretos.

### Procedimiento paso a paso

1. Obtener permiso, comprobar espacio, conservar los IDs/montajes de servicios y huellas/conteos/secuencias de `servicedesk`. Mantener `BACKUP_SCHEDULE_ENABLED=false`. Guardar la evidencia fuera del árbol versionado y conservar la copia original privada.
2. Generar un UUID nuevo. Crear **solo esa base temporal**, como administrador del PostgreSQL existente, con propietario de aplicación y marcador. La administración se limita a crear/eliminar el destino; dump, restore y API usan el rol noadministrador:

   ```sh
   NONCE="$(python3 -c 'import uuid; print(uuid.uuid4().hex)')"
   TARGET="h63_$NONCE"
   DB_CONTAINER=ingser-db-1
   BACKUP_CONTAINER=ingser-backup-1
   docker exec -i "$DB_CONTAINER" psql -X -U postgres -d postgres \
     -v ON_ERROR_STOP=1 -v target="$TARGET" -v marker="h63-recovery:$NONCE" <<'SQL'
   CREATE DATABASE :"target" OWNER servicedesk_app TEMPLATE template0;
   COMMENT ON DATABASE :"target" IS :'marker';
   SQL
   ```

3. Escoger una copia H6.2 reconocida con su sidecar, no un archivo arbitrario. Usar nombres/IDs comprobados de los contenedores del proyecto (adaptarlos si cambia el nombre Compose). Restaurarla sin actualizar servicios, en el destino explícito:

   ```sh
   ARCHIVE='/backups/REEMPLAZAR-POR-COPIA-VERIFICADA.dump'
   docker exec -i "$BACKUP_CONTAINER" bash -s -- \
     "$ARCHIVE" "$TARGET" "$TARGET" < backup/restore.sh
   ```

   La orden falla si sigue el marcador de ejemplo, no existe el destino/marcador o alguna guarda no se cumple. No cambiar `PGDATABASE` del servicio ni usar `servicedesk-backup` para otra base: ese guion conserva su protección de origen `servicedesk`.
4. En un **proceso de comprobación separado**, configurar `DB_NAME=$TARGET`, IP privada actual del `db` existente y secreto local de aplicación; no editar Compose ni el entorno de la API desplegada. Antes de escribir, comprobar `current_database()`, rol efectivo y URL del motor contra el nombre temporal. Usar la aplicación FastAPI real con `httpx.ASGITransport`, sin servidor nuevo: `/health`, `GET /api/users`, `POST /api/incidents` con identificador UUID y `POST /api/incidents/{id}/comments`.
5. Crear un dump custom **de la base temporal**, con `pg_dump`, rol existente y PGPASSFILE privado; guardarlo exactamente como `/backups/$TARGET/synthetic.dump`, dentro de su subdirectorio propio0700, con sidecar `/backups/$TARGET/synthetic.dump.sha256` canónico (`SHA256`, dos espacios, `synthetic.dump` y un LF final). El guion no acepta otros nombres o subdirectorios para la copia sintética. Registrar huellas/conteos de sus tablas y secuencias. Esta copia del ensayo no sustituye ni rota la copia H6.2.
6. Simular pérdida eliminando **solo la incidencia UUID en el destino temporal** mediante `DELETE /api/incidents/{id}`. Comprobar204 y consulta404. Cerrar conexiones del motor de comprobación; restaurar la copia del ensayo con la misma orden protegida apuntando a `$TARGET`. Comparar todas las huellas/conteos/secuencias y consultar por API la incidencia y sus comentarios, incluidos IDs, contenido y fechas originales.
7. Cerrar las conexiones de prueba y, comprobando nombre UUID, propietario y marcador de esa ejecución, eliminar **solo su base temporal** con la conexión administrativa a `postgres`; no usar `DROP ... FORCE` ni terminar conexiones de otras bases. Retirar solo su subdirectorio de copias de prueba en `finally`. Comparar datos/secuencias originales, catálogo de bases y servicios con el inicio. Conservar archivo y sidecar H6.2. Un error de limpieza debe declararse, no resolverse ampliando el borrado.

La comprobación completa de desarrollo se conserva en `/home/dev/ingSer-tests/h63-recovery/verify_recovery.py`, fuera del repositorio por decisión del proyecto. Se ejecuta desde la raíz con `INGSER_ROOT` y el entorno uv fijado, únicamente con autorización para ese ensayo. No está incluida en un clon ni se exige para arrancar. El guion operativo de restauración sí está versionado y usa únicamente el cliente de la imagen H6.2 existente; no necesita las pruebas externas para ejecutarse.

### Evidencia y límites

Ensayo autorizado ejecutado el **14 de diciembre de 2026, 11:47:41–11:48:27UTC**, en una base lógica temporal del único servidor existente:

| Paso | Resultado observado |
| --- | --- |
| Restaurar copia H6.2 conservada,8822bytes | Restore real correcto; hashes/conteos de users, incidents y comments idénticos a la evidencia de esa copia, rol servicedesk_app. |
| Leer servicio recuperado | /health200 y GET /api/users200 con la API real dirigida únicamente al destino temporal. |
| Crear información | POST incidencia201 y comentario201, con UUID propio. |
| Copiar destino temporal | Dump custom real de9002bytes y sidecar en subdirectorio propio, fuera del patrón de retención de las copias ordinarias. |
| Simular pérdida | DELETE incidencia204 y GET404, solo en destino temporal; sin pérdida real en servicedesk. |
| Recuperar información | Restore protegido correcto; GET incidencia200 y comentarios200 con IDs, texto y fechas idénticos. Todas las huellas/conteos y secuencias del destino coinciden con el punto de copia. |
| Limpiar y preservar | Base/subdirectorio temporal eliminados; datos y secuencias originales, catálogo de bases y roles sin cambios. Los siete servicios conservaron ID/StartedAt/montajes y terminaron healthy; horariofalse. Copia H6.2 conservada. |

Se verificaron rechazos reales del guion por destino principal/confirmación incorrecta (64), checksum incorrecto (65) y destino UUID inexistente (2, etapa identity), sin ejecutar restauración de esos casos ni crear otra base para ellos. No se repitió la batería histórica ni se provocó una caída.

La restauración del dump sintético hasta datos visibles por API tardó **6.33s** desde iniciar la orden protegida. Es un tiempo de un ensayo pequeño y aislado, no el RTO demostrado del servicio público ni garantía futura. RPO/RTO conservan su análisis/objetivo H6.4; las copias automáticas siguen desactivadas y requieren permiso posterior.

La comprobación utilizó HTTP **ASGI en proceso con PostgreSQL real**, no mocks. No acredita navegador, proxy/TLS, escucha TCP del destino temporal, desastre completo ni despliegue/reinicio de la VM. La API pública siguió operativa por HTTPS y no cambió de base.

Durante la preparación, un build del helper terminó, pero las operaciones Docker de listado/inspección de imágenes y el up de backup excedieron sus tiempos de espera. No se llegó a recrear ningún servicio. Se contrastaron directamente los contenedores conocidos y se ejecutó el guion fuente por stdin en el cliente H6.2 existente; se retiraron del candidato las adiciones de empaquetado innecesarias. No se reinició/reconfiguró Docker ni se tocaron otros proyectos; la causa de esos timeouts no está diagnosticada. No atribuir el resultado a un despliegue de una imagen nueva.

La evidencia auxiliar queda en .git/h6-3-recovery/ y los resultados/decisiones en Project Viewer; no viaja con un clon. La aceptación de H6.3 no activa horarios ni autoriza repetir el ensayo. El análisis H6.4 conserva su alcance separado.


## RPO, RTO y continuidad (H6.4, aceptado)

### Objetivos acordados y alcance

Según la guía, pp27–28, **RPO** es la cantidad máxima de información que se acepta perder, expresada aquí como antigüedad temporal de los datos recuperables; **RTO** es el tiempo máximo objetivo para recuperar el servicio. La política aceptada en H6.1 fija **RPO24h y RTO30min**, copias diarias03:00UTC y retención máxima de7 completas verificadas. Son objetivos acordados, no valores conseguidos automáticamente por configurarlos. Las referencias históricas que los llamaban propuestas quedaron superadas por ese acuerdo.

H6.4 reutiliza el ensayo real H6.3 y comprueba la copia conservada **solo mediante lecturas**. No ejecuta otra copia, pérdida o restauración, ni modifica servicios o programación. El escenario es una base lógica temporal del único PostgreSQL, con API real ASGI y cliente PG ya disponibles, no recuperación completa de la VM o del servicio público.

### Mediciones y comparación

| Indicador | Objetivo o referencia | Resultado medido y significado |
| --- | --- | --- |
| RPO objetivo | 24h de información como máximo tolerable | No demostrado como protección periódica: cron sigue desactivado. |
| Antigüedad de última copia válida conservada | Publicación verificada 2026-12-14 10:20:01UTC | **1h 41min 53s** (6113.57s) a 2026-12-14 12:01:54UTC; archivo8822bytes, checksum correcto y restaurado funcionalmente en H6.3. Es edad desde publicación, no instante exacto del snapshot SQL ni un RPO máximo garantizado. |
| Información recuperada en el ensayo | Incidencia y comentario presentes al copiar | Ninguno perdido: IDs/contenido/fechas y huellas/conteos/secuencias coinciden. No se crearon/editaron registros adicionales después de copiar y antes del borrado simulado; **no permite afirmar RPO=0** ni medir pérdida de escrituras posteriores. |
| Recuperación medida frente a RTO30min | Desde solicitar borrado sintético hasta consulta API recuperada | **6.67s**, por marcasUTC; inferior a30min **en ese escenario aislado**, no RTO demostrado del servicio público. |
| Parte de restauración y verificación | Desde iniciar orden protegida hasta API visible | **6.33s**, reloj monotónico; es un subconjunto del intervalo anterior, no otra prueba independiente. |

La única copia ordinaria conservada en esa medición es `servicedesk-20261214T102000Z-rK7irbMfJjjg.dump`; no hay siete copias reales ya generadas. Sus pares privados y SHA256 coinciden con H6.2 y la restauración de H6.3. El registro marca `stage=verified exit=0` a10:20:01UTC y el archivo terminó de escribirse a10:20:00.646861UTC. No se instrumentó el punto exacto de snapshot de PostgreSQL: no confundir hora de publicación, mtime o nombre del archivo con ese punto. El dump sintético9002bytes sirvió al ensayo y se eliminó con su destino, no cuenta como copia ordinaria retenida.

Para el tiempo de recuperación se reutilizan estas marcas del **14 de diciembre de 2026**:

- Inicio del borrado simulado: **11:47:57.413672UTC**; pérdida confirmada por GET404 a11:47:57.753503UTC.
- Inicio de la orden protegida: **11:47:57.755018UTC**.
- Incidencia y comentario recuperados visibles por API: **11:48:04.086486UTC**.

El intervalo incluye ejecutar el guion, comprobar archivo/identidad, restaurar y verificar los datos. No incluye espera humana, obtención de autorización, creación inicial del destino, reinstalación/reinicio de PostgreSQL/API, recuperación del host/almacenamiento, DNS/TLS o validación en navegador. La preparación y limpieza del ensayo no se presentan como tiempo de recuperación. El tamaño pequeño, única ejecución y contenedores ya operativos impiden extrapolar a cargas mayores o a la VM final.

### Continuidad, errores y repetibilidad

1. Conservar configuración versionada y preparar secretos por separado; no publicar ni transportar credenciales dentro del dump o de la documentación. Una copia local fuera del directorio PG **no cubre pérdida del LXC, del disco o del filesystem compartido**. La recuperación de ese caso y el arranque en VM siguen sin medirse.
2. Revisar la fecha de la última **copia completa verificada**, su checksum y el resultado del proceso; para demostrar recuperación funcional seguir el procedimiento H6.3 con nuevo permiso de aislamiento/pérdida/limpieza. No repetirlo automáticamente por consultar H6.4 ni restaurar sobre `servicedesk` con el guion de ensayo.
3. Ante fallo de copia, leer el código de salida y las etapas UTC de `backups/postgres/backup.log` (o `/backups/backup.log` en el helper). No cuentan archivos parciales ni una nueva copia fallida; H6.2 conserva las anteriores y no rota por ese fallo. `healthy` del contenedor no acredita éxito/recencia del último backup. No hay una alerta específica de fallo de copia añadida a Telegram; la inspección de resultado/antigüedad es manual en el estado actual.
4. **Sin cron activo, la antigüedad aumenta hasta otra copia manual válida y puede superar24h**. Restauración aceptada no equivale a programación autorizada. Mantener `BACKUP_SCHEDULE_ENABLED=false` hasta permiso explícito posterior; después habrá que observar ejecuciones reales, no solo el parser o un contenedor saludable. No declarar hoy un RPO24h operativo garantizado.
5. Registrar para cada medición archivo, publicación verificada, fecha de consulta, punto de datos conocido o límite de precisión y marcas de pérdida/restore/API. Comparar con24h/30min solo dentro del escenario observado. Si cambia tamaño, entorno o se exige recuperar el servicio público, acordar otra prueba específica; no extender el permiso del ensayo ya terminado.

Evidencia de desarrollo: `.git/h6-4-continuity/measurement.json`, derivada de `.git/h6-3-recovery/verification.json` del artefacto publicado H6.3, más metadatos/checksum/log H6.2 y lectura del runtime. Los siete servicios siguen con los mismos IDs/StartedAt/montajes y healthy; `backup` espera con `sleep infinity`, sin cron. No se diagnosticaron ni repararon los timeouts Docker descritos en H6.3. Las evidencias locales y comprobaciones externas no viajan con un clon; resumen persistente en Project Viewer.

## Incidentes y recuperación en VM Uniovi (H7.2)

Ensayos autorizados del 16–17 de diciembre de 2026 en `156.35.165.37`, base de código `89e12a7a147b83ec3323c504b53df29668e5e6ae` más las reglas nuevas de esta entrega. Se verificó el circuito fallo/presión → Prometheus → Alertmanager → Telegram → recuperación; el usuario confirmó **ALERTA y RECUPERADA de los cuatro escenarios**. No son pruebas de reinicio de VM, pérdida de datos o restauración de backups.

| Escenario | Detección y diagnóstico | Recuperación y evidencia |
| --- | --- | --- |
| API detenida | `ServiceDeskAPIDown`: scrape inaccesible durante 1 minuto; pending y firing observados. | 92,84 s desde solicitar stop hasta completar la orden start, no duración HTTP exacta. HTTPS y BD sanos; conteos de las tres tablas preservados. `evidence/h7-2/api-incident.json`. |
| PostgreSQL detenido con API activa | Nueva `ServiceDeskDatabaseDown`: comprobación SELECT 1 falla durante 15 s mientras scrape API sigue disponible. `/health` devuelve 503. | Stop→start 56,44 s, bajo el máximo autorizado de 90 s. HTTPS vuelve a 200 y huellas ordenadas de las tres tablas idénticas. `db-incident.json`. |
| CPU alta regulada | Regla original: media de 5 minutos >90 % del cpuset visible durante otros 5 minutos. Carga con realimentación hacia 93 %, sin modificar umbrales. | Carga retirada a los 609,50 s, máximo CPU1m 94,66 %; dos envíos sin fallos y contenedor de estrés eliminado. Huellas preservadas. `cpu-regulated-incident.json`. |
| Poco espacio en filesystem aislado | Nueva `ServiceDeskFilesystemLowSpace`: <15 % disponible durante 30 s, fuente legible y scrape activo. 15 MiB escritos realmente en tmpfs de 16 MiB: 6,25 % disponible. | Archivo retirado, 100 % libre y recuperación enviada; target y contenedor temporales eliminados, configuración de scrape original restaurada. `disk-incident.json`. |

Los siete servicios terminaron saludables y con los mismos IDs en cada ensayo. Solo API o BD cambiaron su instante de arranque en su respectiva parada; CPU y disco no reiniciaron servicios. Las huellas de tablas no demuestran preservación de secuencias ni de todo el catálogo. Los contadores Telegram aumentaron en dos por escenario, sin fallos, y se contrastaron con la recepción humana; no se equipara un receptor saludable a entrega real.

### Seguridad, alcance y límites

- El primer intento de CPU con cuota fija se **abortó** a los 92,48 s por superar 98 % durante 30 s. No activó la alerta. Se conserva `cpu-incident.json` como resultado negativo, no como escenario superado. La cuota fija no limita el consumo total de la VM; el segundo intento reguló la carga y mantuvo los límites de aborto.
- Disco utilizó **tmpfs (memoria), no el disco raíz ni el volumen PostgreSQL**. Es un filesystem real aislado medido mediante el mismo `SystemCollector` de la aplicación, con un target temporal explícito `servicedesk-disk-exercise`. Demuestra detección de disponibilidad y recuperación del filesystem observado, no agotamiento físico del disco de datos. La regla también vigila el filesystem de referencia habitual de la API.
- El probe temporal no publica puertos del host, usa usuario 1001, raíz de solo lectura, sin capacidades, límite de 96 MiB y 0,25 CPU. Se verificó capacidad y scrape antes de escribir. El watchdog de 240 s restauraba la configuración y retiraba el probe si se perdía el control.
- CPU tuvo dos trabajadores de baja prioridad, sin red, memoria 64 MiB y cuota dinámica hasta 1,9 CPU, máximo 660 s y watchdog independiente. Abortos por salud, métricas, memoria disponible <256 MiB, p95 salud >1 s o CPU1m >98 % durante 30 s. La métrica CPU describe el cgroup raíz visible, no solo la API.
- Las configuraciones locales de UID/GID, IP y secretos no forman parte de esta entrega; no se publican valores privados. `BACKUP_SCHEDULE_ENABLED=false` se mantiene. No se ha reiniciado la VM: eso corresponde a H7.3 y requiere ventana propia.

### Archivos y comprobación sin provocar nuevos incidentes

Los JSON y guiones exactos utilizados se incluyen en el proyecto. `evidence/h7-2/api-incident.py` y `db-incident.py`, así como `scripts/cpu_regulated_incident.py`, `disk_incident.py` y `disk_probe.py`, son **procedimientos históricos del entorno ensayado, no herramientas genéricas listas para repetir**. Contienen destino/nombres/rutas de esa VM, algunos sobrescriben evidencia si se ejecutan de nuevo y el guion API no tiene watchdog externo. No ejecutarlos durante un build, test automático o revisión; una repetición necesita autorización nueva, revisión de guardas y salidas nuevas. La evidencia del intento CPU abortado se conserva sin recomendar repetir su generador.

Validación de reglas sin detener servicios ni generar carga (desde la raíz del proyecto):

```sh
IMAGE=$(docker inspect --format '{{.Config.Image}}' ingser-prometheus-1)
for FIXTURE in db-rule-test.yml disk-rule-test.yml; do
  docker run --rm --network none --read-only \
    --tmpfs /tmp:rw,noexec,nosuid,size=32m --cap-drop ALL \
    --entrypoint /bin/promtool \
    -v "$PWD/monitoring/alerts.yml:/etc/prometheus/alerts.yml:ro" \
    -v "$PWD/evidence/h7-2/$FIXTURE:/tests.yml:ro" \
    "$IMAGE" test rules /tests.yml || exit
done
docker compose exec -T prometheus promtool check rules /etc/prometheus/alerts.yml
```

Las pruebas de series controladas pasaron de RED sin cada regla a GREEN con ella; no se confunden con los incidentes reales anteriores. No se repiten incidentes por documentar o publicar esta entrega. Las marcas UTC, muestras y verificaciones completas están en `evidence/h7-2/`; decisiones y confirmaciones humanas en Project Viewer, objetivo #30, notas #178–#185 y cierre posterior.

## Memoria académica

La fuente única está en `docs/entrega/memoria.md`; el PDF derivado está en `docs/entrega/memoria.pdf`. El conversor no añade contenido académico propio. Las dependencias de generación se declaran en el grupo opcional `docs`, separado de las dependencias de la aplicación.

```bash
uv run --locked --group docs python scripts/render_markdown_pdf.py \
  --source docs/entrega/memoria.md --output docs/entrega/memoria.pdf
uv run --locked --group docs python -m pytest -q scripts/test_render_markdown_pdf.py
```
