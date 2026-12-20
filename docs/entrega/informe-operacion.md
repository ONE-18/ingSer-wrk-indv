# Informe de operación de ServiceDesk

Ficha operativa — Fase 16 · Ingeniería de Servicios

**Instalación:** VM `156.35.165.37`, acceso mediante VPN de Uniovi.\
**Directorio de operación:** `/home/uo283611/ingSer-wrk-indv`.\
**Proyecto Docker Compose:** `ingser`.\
**Finalidad:** comprobar el servicio, localizar fallos y ejecutar recuperaciones controladas. Este documento es autónomo respecto de la memoria técnica.

## 1. Arquitectura y dependencias

```text
Navegador ──HTTPS──> web/Nginx ──HTTP interno──> api/FastAPI ──SQL──> db/PostgreSQL
                         │
                         ├── /grafana/ ──> grafana ──consulta──> prometheus
                         └── /alertmanager/ ──> alertmanager

prometheus ──scrape /metrics──> api
prometheus ──alertas──> alertmanager ──avisos──> Telegram
backup ──pg_dump──> db       backup ──escribe──> copias locales
```

| Servicio | Función y dependencia principal |
| --- | --- |
| `web` | Entrada HTTP/HTTPS, archivos web y proxy. Depende de la API para las operaciones de aplicación. |
| `api` | API REST, `/health` y `/metrics`; necesita PostgreSQL para los datos. |
| `db` | PostgreSQL, base `servicedesk`; rol de aplicación `servicedesk_app`. |
| `prometheus` | Recopila métricas de la API y evalúa las reglas. |
| `grafana` | Consulta Prometheus y muestra el dashboard. |
| `alertmanager` | Recibe alertas de Prometheus y envía avisos y recuperaciones. |
| `backup` | Genera y valida copias lógicas de PostgreSQL; ejecuta el horario con Supercronic. |

Solo Nginx publica `80/443` en la IP de la VM. PostgreSQL, API y Prometheus no tienen puertos publicados directamente. La selección de usuario de la aplicación **no es autenticación**.

### Acceso y recursos que deben conservarse

| Recurso | Ubicación o condición |
| --- | --- |
| Aplicación | `https://156.35.165.37/` |
| API documentada | `https://156.35.165.37/docs` |
| Salud | `https://156.35.165.37/health` |
| Grafana | `https://156.35.165.37/grafana/` |
| Alertmanager | `https://156.35.165.37/alertmanager/` |
| Certificado público | `secrets/tls/servicedesk.crt`; autofirmado y con SAN para la IP. |
| Configuración privada | `.env`, `compose.override.yaml`, `monitoring/alertmanager.vm.yml` y `secrets/`; no publicarlos ni sustituirlos por valores genéricos. |
| Copias del host | `backups/postgres/`; dentro del helper, `/backups`. |
| Persistencia de PostgreSQL | Destino efectivo de `DB_DATA_DIR`; conservarlo. No deducirlo de otra instalación ni cambiarlo durante una recuperación. |

En esta VM los servicios configurables usan UID/GID `1001:1001` y el colector de red observa `enX0`. No sustituirlos por los valores predeterminados de otra máquina. Los servicios mantienen sus identidades específicas cuando corresponde, como PostgreSQL o Nginx.

## 2. Cómo comprobar que el servicio está sano

**En el PC:** conectar la VPN y entrar con `ssh uniovi`. Las siguientes órdenes son Bash de la VM.

```bash
cd /home/uo283611/ingSer-wrk-indv
export BASE_URL='https://156.35.165.37'
export CA="$PWD/secrets/tls/servicedesk.crt"
set -o pipefail

docker compose config --quiet
docker compose ps --format 'table {{.Service}}\t{{.State}}\t{{.Status}}'
curl --fail --silent --show-error --cacert "$CA" "$BASE_URL/health"
printf '\n'
```

Resultado esperado: siete servicios en ejecución y saludables; `/health` devuelve HTTP `200` y `{"status":"ok","database":"ok"}`. Un `503` de este endpoint indica que la API responde pero su comprobación de base de datos falla. Un error de proxy o de conexión requiere comprobar también Nginx y la API.

```bash
for path in / /docs /grafana/api/health /alertmanager/-/ready; do
    curl --fail --silent --show-error --cacert "$CA" \
      -o /dev/null -w "$path HTTP %{http_code}\n" "$BASE_URL$path"
done

docker compose exec -T db psql -X -U servicedesk_app -d servicedesk \
  -v ON_ERROR_STOP=1 -c 'SELECT 1;'
systemctl is-active docker
systemctl is-enabled docker
```

Las rutas deben responder `200`; Docker debe estar `active` y `enabled`. Una respuesta de salud correcta no prueba una restauración, el envío de Telegram, el estado de todos los archivos de copia ni las reglas de firewall.

## 3. Dónde mirar cuando falla

Primero identificar el síntoma y consultar un intervalo acotado, sin reiniciar todo el conjunto.

| Síntoma | Primera comprobación |
| --- | --- |
| No hay conexión HTTPS | VPN, IP, Docker, estado de `web` y certificado. |
| Error 502/504 del proxy | Estado y logs de `api`; conectividad y resolución interna desde Nginx. |
| `/health` devuelve 503 | Estado de `db`, logs de API/BD, permisos de los recursos privados y conectividad. |
| Grafana sin datos | Salud de Prometheus, target de la API, intervalo temporal y disponibilidad de la fuente. Sin tráfico puede no haber una muestra de latencia. |
| Alerta sin Telegram | Estado de la alerta en Prometheus/Alertmanager y logs del receptor. No mostrar el token ni el ID de chat. |
| Copia fallida o antigua | Planificador, `backup.log`, espacio, permisos y código/etapa de la última ejecución. |

```bash
docker compose logs --since 15m --tail 60 web api db
docker compose logs --since 15m --tail 60 prometheus grafana alertmanager backup
docker compose exec -T web nginx -t
journalctl -u docker --since '15 minutes ago' --no-pager -n 60
df -h . backups/postgres
```

Si la cuenta no puede leer el journal, solicitarlo al administrador del host. No ampliar privilegios ni reiniciar Docker como primer diagnóstico. Los logs se examinan localmente: antes de compartirlos deben retirarse datos personales, rutas sensibles y posibles credenciales.

```bash
openssl x509 -in "$CA" -noout -subject -issuer -dates -ext subjectAltName
docker compose exec -T prometheus wget -qO- http://127.0.0.1:9090/-/ready
```

No usar `curl -k` como prueba de HTTPS válido. Ante errores de confianza, comprobar primero el certificado público y el SAN; no regenerar claves ni modificar la confianza global de los clientes por rutina.

## 4. Principales alertas

Reglas versionadas en `monitoring/alerts.yml`:

| Alerta | Condición y espera | Interpretación y primera actuación |
| --- | --- | --- |
| `ServiceDeskAPIDown` | Scrape de la API fallido durante `1m`. | Comprobar API, red interna y Prometheus; no atribuirlo directamente a PostgreSQL. |
| `ServiceDeskDatabaseDown` | Métrica de BD igual a cero durante `15s`, con scrape de API operativo. | La comprobación `SELECT 1` falla; revisar `db`, conexión y permisos. |
| `ServiceDeskFilesystemLowSpace` | Menos del `15 %` disponible durante `30s`, con fuente apta y target accesible. | Identificar el filesystem y el job antes de limpiar. El job de ejercicio aislado no es el disco de la aplicación. |
| `ServiceDeskHighCPU` | Tasa de CPU de cinco minutos/cpuset visible mayor del `90 %`, durante `5m`. | Recursos de la vista observada, no CPU exclusiva de la API. Correlacionar carga y procesos; no provocar más estrés. |
| `ServiceDeskHighHTTPErrorRate` | Más del `5 %` de respuestas API `5xx`, durante `5m`, con al menos `0,1` respuestas/s. | Revisar logs de API, dependencia BD y tráfico. Excluye `4xx` y sondas. |

```bash
docker compose exec -T prometheus promtool check rules /etc/prometheus/alerts.yml
docker compose exec -T prometheus wget -qO- \
  http://127.0.0.1:9090/api/v1/alerts | python3 -m json.tool
curl --fail --silent --show-error --cacert "$CA" \
  "$BASE_URL/alertmanager/api/v2/alerts" | python3 -m json.tool
```

Una lista vacía en Alertmanager es normal si no hay alertas activas. Ver una alerta no acredita la entrega al receptor: distinguir evaluación, notificación y recepción. Las leyendas antiguas de algunos paneles de Grafana no sustituyen las reglas y etiquetas efectivas.

## 5. Recuperación del servicio

Las siguientes acciones cambian disponibilidad: ejecutarlas tras diagnosticar la causa y acordar la intervención. No crean una instalación nueva ni cambian los datos.

### Servicio detenido

```bash
# Elegir solo el servicio que esté detenido.
docker compose start db
docker compose start api
docker compose start web
```

No ejecutar las tres órdenes por rutina. Recuperar primero la dependencia que esté caída y repetir las comprobaciones del apartado 2. Si un contenedor termina de nuevo, consultar su error en vez de insistir con reinicios.

### API bloqueada o Nginx con resolución interna obsoleta

Cuando esté justificado reiniciar ambos componentes, con PostgreSQL operativo:

```bash
docker compose restart api web
docker compose ps --format 'table {{.Service}}\t{{.State}}\t{{.Status}}'
curl --fail --silent --show-error --cacert "$CA" "$BASE_URL/health"
printf '\n'
```

Permitir el tiempo de arranque y repetir la comprobación si aún no está listo. No considerar el reinicio terminado hasta recuperar HTTPS y la salud de BD.

### Después de un reinicio de la VM

Docker debe arrancar mediante systemd y los contenedores mediante su política de reinicio. Comprobar `systemctl is-active docker`, `docker compose ps` y HTTPS antes de intervenir manualmente. Registrar si fue necesaria una recuperación manual; no presentarla como arranque automático correcto. No reiniciar la VM para una comprobación ordinaria.

### Fallo de almacenamiento o de datos

Conservar datos y copias, determinar el alcance y detener las escrituras únicamente mediante un procedimiento acordado. **No** ejecutar `docker compose down -v`, borrar `DB_DATA_DIR`, eliminar volúmenes, lanzar de nuevo la inicialización de la BD o aplicar `schema.sql` sobre una base existente para intentar repararla. Un reinicio no recupera datos eliminados.

Una actualización desde Git requiere revisión del cambio, configuración privada preservada y ventana propia. Esta ficha no ordena un `pull`, build o recreación como parte de cada diagnóstico.

## 6. Copias de seguridad y restauración

### Política y comprobación de copias

Horario configurado: **03:00 UTC diariamente**. Retención: hasta **siete copias completas verificadas**; los archivos ajenos, corruptos o sin validar no se borran por esa política. Objetivos: **RPO 24 horas y RTO 30 minutos**, no garantías medidas. Las copias locales no cubren la pérdida completa del host o disco.

```bash
docker compose exec -T backup printenv BACKUP_SCHEDULE_ENABLED TZ
cat backup/crontab
docker compose logs --since 24h --tail 30 backup
```

En esta instalación el horario está activado (`true`, `UTC`). Contrastar el registro y la antigüedad de las copias; un proceso de cron activo no acredita por sí solo un backup reciente.

**Validar la copia más reciente sin restaurarla:**

```bash
docker compose exec -T backup bash -c '
set -euo pipefail
cd /backups
latest=$(printf "%s\n" servicedesk-*.dump | sort | tail -n 1)
[[ -f "$latest" && -f "$latest.sha256" ]]
printf "Copia: %s\n" "$latest"
sha256sum --check "$latest.sha256"
timeout --kill-after=5s 120s pg_restore --exit-on-error --file=/dev/null "$latest"
printf "Integridad y lectura completa correctas; no se ha restaurado una base.\n"
'
```

**Copia manual**, si se ha decidido crearla; escribe un archivo nuevo y aplica la retención:

```bash
docker compose exec -T backup /usr/local/bin/servicedesk-backup
```

Debe finalizar con `stage=complete exit=0`. Fallos relevantes: `64` argumentos/configuración; `65` archivo o validación; `73` directorio, permisos o espacio; `75` bloqueo ocupado; `78` credencial no utilizable. Consultar también la etapa y la salida, ya que las herramientas internas pueden devolver otros códigos. No imprimir los secretos para diagnosticarlos.

### Restauración protegida: únicamente en una base temporal

**Alcance actual:** `backup/restore.sh` solo permite restaurar a una base lógica temporal precreada. Rechaza la base principal `servicedesk`; no crea ni elimina bases. No está instalado como ejecutable dentro de la imagen del helper: se entrega por stdin al Bash de ese contenedor. No hace falta construir otra imagen ni levantar otro servidor PostgreSQL.

La restauración funcional de una copia de esta VM no se ha ensayado. Los pasos siguientes son un procedimiento a ejecutar con mantenimiento acordado, copia propia confiable y espacio suficiente; no una evidencia de que ya se realizaron. No desactivar el horario por rutina: el restaurador y el backup comparten un bloqueo. Si se obtiene `75`, esperar a que termine el otro trabajo y revisar antes de reintentar.

**1. Elegir el archivo.** Listar los nombres desde el helper y seleccionar explícitamente una copia con su sidecar; no usar dumps de terceros.

```bash
docker compose exec -T backup bash -c 'printf "%s\n" /backups/servicedesk-*.dump'
# Sustituir por el nombre completo de una copia verificada de esta instalación.
ARCHIVE='/backups/servicedesk-AAAAMMDDTHHMMSSZ-NONCE.dump'
NONCE="$(python3 -c 'import uuid; print(uuid.uuid4().hex)')"
TARGET="h63_$NONCE"
printf 'Destino temporal nuevo: %s\n' "$TARGET"
```

El marcador de ejemplo no es un archivo válido: no continuar sin sustituirlo. Mantener estas variables en la misma sesión. No reutilizar el nombre de una base temporal anterior.

**2. Crear solo el destino temporal**, mediante el administrador del PostgreSQL existente. La cuenta administrativa se limita a este mantenimiento; la restauración usa el rol de aplicación.

```bash
docker compose exec -T db psql -X -U postgres -d postgres \
  -v ON_ERROR_STOP=1 -v "target=$TARGET" -v "marker=h63-recovery:$NONCE" <<'SQL'
CREATE DATABASE :"target" OWNER servicedesk_app TEMPLATE template0;
COMMENT ON DATABASE :"target" IS :'marker';
SQL
```

Si la creación falla, detener el procedimiento. No eliminar una base preexistente para reutilizar su nombre.

**3. Restaurar en ese destino:**

```bash
docker compose exec -T backup bash -s -- \
  "$ARCHIVE" "$TARGET" "$TARGET" < backup/restore.sh
```

Las guardas exigen `h63_` seguido de 32 hexadecimales, confirmación idéntica, propietario `servicedesk_app`, comentario `h63-recovery:<UUID>`, directorio privado, archivo y sidecar regulares sin enlaces y con checksum canónico. La lectura completa precede a la restauración transaccional. `stage=complete exit=0` indica que la orden terminó, no que la aplicación pública esté leyendo ese destino.

**4. Comprobar las tablas recuperadas**, sin cambiar la API desplegada:

```bash
docker compose exec -T db psql -X -U servicedesk_app -d "$TARGET" \
  -v ON_ERROR_STOP=1 <<'SQL'
SELECT current_database(), current_user;
SELECT count(*) AS users FROM users;
SELECT count(*) AS incidents FROM incidents;
SELECT count(*) AS comments FROM comments;
SELECT count(*) AS orphan_comments FROM comments c
LEFT JOIN incidents i ON i.id=c.incident_id WHERE i.id IS NULL;
SQL
```

Comparar con la información disponible del punto de copia y revisar esquema, relaciones y datos esperados; los recuentos por sí solos no prueban igualdad completa. La validación funcional por API y la eventual promoción de datos a la base principal requieren un plan específico. **No cambiar `DB_NAME` de la API pública ni sobrescribir `servicedesk` como atajo.** Este restaurador no proporciona una recuperación directa del servicio público.

**5. Conservar evidencia y retirar únicamente el destino temporal**, una vez cerradas sus conexiones y verificado el resultado. La siguiente orden solo genera un DROP si coinciden nombre, patrón, propietario y marcador:

```bash
docker compose exec -T db psql -X -U postgres -d postgres \
  -v ON_ERROR_STOP=1 -v "target=$TARGET" -v "marker=h63-recovery:$NONCE" <<'SQL'
SELECT format('DROP DATABASE %I', datname)
FROM pg_database
WHERE datname = :'target'
  AND datname ~ '^h63_[0-9a-f]{32}$'
  AND pg_get_userbyid(datdba) = 'servicedesk_app'
  AND shobj_description(oid, 'pg_database') = :'marker'
\gexec
SELECT count(*) AS temporary_database_remaining
FROM pg_database WHERE datname = :'target';
SQL
```

Esperado: recuento `0`. No usar `FORCE`, cerrar conexiones ajenas ni ampliar el borrado si falla. Conservar el dump original y su checksum. Finalizar repitiendo la salud del servicio y comprobando que los datos principales no se han modificado.

## 7. Comandos esenciales y criterio de cierre

| Objetivo | Orden o apartado |
| --- | --- |
| Estado de componentes | `docker compose ps` |
| Salud de aplicación y BD | `curl --fail --cacert "$CA" "$BASE_URL/health"` |
| Configuración sintácticamente válida, sin volcarla | `docker compose config --quiet` |
| Diagnóstico acotado | `docker compose logs --since 15m --tail 60 SERVICIO` |
| API tras una parada | `docker compose start api` |
| Comprobar PostgreSQL | `docker compose exec -T db psql -X -U servicedesk_app -d servicedesk -c 'SELECT 1;'` |
| Copia manual | `docker compose exec -T backup /usr/local/bin/servicedesk-backup` |
| Restauración | Procedimiento protegido del apartado 6; nunca sobre `servicedesk`. |

Una intervención termina cuando se ha comprobado el servicio afectado, HTTPS y la salud de PostgreSQL; se ha confirmado conservación de los datos pertinentes; y se ha registrado causa, acción, resultado y cualquier limitación pendiente. Un contenedor arrancado o una orden con salida cero no sustituye estas verificaciones.
