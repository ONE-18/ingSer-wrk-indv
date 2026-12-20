# ServiceDesk

## Memoria de la práctica individual de Ingeniería de Servicios

**Nombre:** Juan Granda

**UO:** uo283611

**IP de la máquina virtual:** 156.35.165.37

**Vídeo demostrativo en OneDrive personal:** [ENLACE](https://unioviedo-my.sharepoint.com/:x:/g/personal/uo283611_uniovi_es/cQoYesXsH562SqT-v9dYAhqcEgUDFLglT_JAqjylK6oQNJJ1pQ)

**Curso:** 2026–2027

<!-- pagebreak -->

# Índice

[TOC]

<!-- pagebreak -->

# 1. Descripción del problema

ServiceDesk es una aplicación para registrar y gestionar incidencias. Permite crear, consultar, modificar y eliminar incidencias, así como consultar y añadir comentarios asociados. Cada comentario queda vinculado a una incidencia y a una identidad del dominio.

La solución separa la presentación, la lógica de negocio y la persistencia. El navegador utiliza una API REST y no accede directamente a PostgreSQL. Nginx proporciona un punto de entrada HTTPS común para la interfaz y los servicios publicados.

El alcance funcional no incluye autenticación ni autorización de acceso. El selector de identidad de la interfaz permite atribuir comentarios, pero no verifica la identidad de quien realiza la operación. Esta simplificación limita el uso de la aplicación a un entorno controlado. La conexión con la base de datos sí utiliza un rol técnico con privilegios restringidos.

# 2. Arquitectura y comunicaciones

## 2.1. Componentes

La instalación se ejecuta en una máquina virtual Ubuntu 26.04, con dirección IP `156.35.165.37`. Docker Engine y Docker Compose gestionan siete servicios: `web`, `api`, `db`, `prometheus`, `grafana`, `alertmanager` y `backup`.

Nginx sirve los archivos estáticos y actúa como proxy inverso. FastAPI implementa la API y consulta PostgreSQL mediante SQLAlchemy y psycopg. La observabilidad se apoya en Prometheus, Grafana y Alertmanager; las notificaciones se entregan a Telegram. El servicio de copias utiliza herramientas cliente de PostgreSQL, sin levantar una segunda instancia de base de datos.

```mermaid
flowchart TB
    %% layout: grid 3
    cliente["Cliente<br/>VPN + HTTPS 443"]
    web["Nginx<br/>web y reverse proxy"]
    grafana["Grafana<br/>consultas a Prometheus"]
    db["PostgreSQL 18<br/>db:5432, sin publicación"]
    api["FastAPI<br/>lógica + SystemCollector"]
    prometheus["Prometheus<br/>scrape API:8000/metrics"]
    backup["Backup<br/>pg_dump · diario 03:00 UTC"]
    telegram["Telegram<br/>ALERTA / RECUPERADA"]
    alertmanager["Alertmanager<br/>agrupación y envío"]
    cliente --> web
    web --> api
    web --> grafana
    grafana --> prometheus
    prometheus --> api
    prometheus --> alertmanager
    api --> db
    alertmanager --> telegram
    backup --> db
```

La base de datos, la API y los servicios de observabilidad se comunican mediante la red privada de Compose. Solo Nginx publica los puertos 80 y 443; el puerto 22 del host se utiliza para administración SSH. PostgreSQL no publica el puerto 5432 en el host.

## 2.2. Flujo de una petición

El cliente solicita la interfaz a Nginx por HTTPS. El JavaScript utiliza rutas relativas del mismo origen para llamar a `/api/`. Nginx reenvía esas peticiones a `api:8000`; la API valida los datos, realiza la operación SQL como `servicedesk_app` y devuelve JSON con el código HTTP correspondiente. La respuesta vuelve al cliente a través del mismo proxy.

```mermaid
sequenceDiagram
    participant cliente as Cliente
    participant nginx as Nginx
    participant api as API
    participant postgres as PostgreSQL
    cliente->>nginx: HTTPS: petición REST
    nginx->>api: HTTP privado /api/...
    api->>postgres: SQL como servicedesk_app
    postgres-->>api: Resultado / transacción
    api-->>nginx: JSON + código HTTP
    nginx-->>cliente: Respuesta HTTPS
```

Este esquema evita exponer Uvicorn y la base de datos directamente. El tráfico entre el navegador y la máquina virtual se cifra con TLS; la comunicación entre contenedores permanece en la red privada de la instalación.

# 3. Tecnologías y configuración de la instalación

## 3.1. Plataforma

La API utiliza Python 3.12, FastAPI, Pydantic, SQLAlchemy y psycopg. Las dependencias se fijan en `uv.lock` y se instalan de forma reproducible. La interfaz emplea HTML, CSS y JavaScript, sin un framework de cliente ni un proceso de compilación con npm. PostgreSQL 18 proporciona la persistencia.

Los Dockerfiles y Compose definen imágenes fijadas por digest, comprobaciones de salud, políticas de reinicio y montajes de solo lectura cuando es posible. El código de la aplicación, la configuración, los secretos y los datos persistentes se gestionan por separado.

La cuenta de despliegue tiene UID/GID `1001:1001`. Los permisos de los archivos privados y de los directorios persistentes se ajustan a las identidades de los contenedores. La interfaz de red del host utilizada para las métricas es `enX0`; su nombre se configura mediante `SYSTEM_NETWORK_INTERFACE`, sin seleccionar automáticamente bridges, loopback o interfaces virtuales.

La observación de la VM del 20 de diciembre de 2026 identifica dos CPU visibles, `MemTotal` de 1.713.942.528 bytes y un filesystem raíz de 19.170.832.384 bytes. Son recursos observados en el sistema invitado, no una caracterización del hardware físico ni de la cuota exclusiva de cada componente. La plataforma es Ubuntu 26.04.

## 3.2. Parámetros y persistencia

La API se conecta a `db:5432`, a la base `servicedesk`, con el rol `servicedesk_app`. La contraseña se obtiene de un archivo secreto y no aparece en el código ni en el YAML de servicios. El motor de base de datos se crea al necesitar una conexión, no durante la importación del módulo.

Los datos de PostgreSQL se conservan en almacenamiento persistente. Prometheus, Grafana y Alertmanager mantienen sus respectivos estados fuera del filesystem efímero de los contenedores. Las copias se escriben en un directorio privado independiente.

`schema.sql` contiene la definición inicial de las tablas. No implementa un sistema de migraciones: una modificación incompatible del esquema existente requiere un procedimiento específico.

## 3.3. Arranque y gestión de servicios

systemd gestiona Docker en el host. El motor está habilitado para arrancar con el sistema y los contenedores utilizan la política `unless-stopped`. Compose centraliza el ciclo de vida de los componentes, en lugar de definir una unidad systemd independiente para cada aplicación.

La guía solicita expresamente una unidad systemd de la aplicación. Esta instalación acredita la gestión del motor por systemd y del servicio por Docker, pero no dispone de una unidad `servicedesk-api` ni se aporta una aceptación docente de esa sustitución. Se distingue el objetivo operativo demostrado del cumplimiento literal de esa petición.

Las dependencias y las comprobaciones de salud permiten ordenar el arranque y conocer el estado de cada servicio. Una parada voluntaria no se revierte automáticamente, y un estado `unhealthy` no provoca por sí mismo el reinicio del contenedor. Estas diferencias se tienen en cuenta al diagnosticar fallos.

# 4. Diseño de la base de datos

El modelo contiene tres tablas: `users`, `incidents` y `comments`. Los identificadores son claves primarias enteras generadas mediante identity. Los campos obligatorios se definen como `NOT NULL`.

| Tabla | Campos principales | Restricciones |
|---|---|---|
| `users` | `id`, `name`, `email` | Correo electrónico único |
| `incidents` | `id`, `title`, `description`, `priority`, `status`, `created_at`, `updated_at` | Prioridades y estados acotados; fechas coherentes |
| `comments` | `id`, `incident_id`, `user_id`, `comment`, `created_at` | Claves externas a incidencia y usuario |

```mermaid
flowchart TB
    users["users: identidad del comentario"]
    incidents["incidents: incidencia"]
    comments["comments: texto y fecha"]
    users -->|user_id| comments
    incidents -->|incident_id| comments
```

Las prioridades admitidas son `low`, `medium`, `high` y `critical`; los estados son `open`, `in_progress`, `resolved` y `closed`. Los valores predeterminados son `medium` y `open`. Las fechas se almacenan con zona horaria y la API las devuelve en UTC. `updated_at` no puede preceder a `created_at`.

La API actualiza `updated_at` mediante SQLAlchemy; no existe un trigger que lo mantenga ante cualquier SQL externo. Las operaciones administrativas directas deben conservar esa coherencia. `NOT NULL` no prohíbe cadenas vacías y la unicidad del correo no valida su formato.

Los comentarios referencian una incidencia y una identidad válidas. El borrado de una incidencia elimina sus comentarios mediante `CASCADE`, pero conserva las identidades. El borrado de una identidad referenciada está restringido. El rol de la aplicación no es superusuario y no puede crear bases de datos ni roles.

# 5. API e interfaz web

## 5.1. Contratos REST

FastAPI genera el contrato OpenAPI en `/openapi.json`. La documentación interactiva se encuentra en `/docs`.

| Operación | Ruta | Respuesta correcta |
|---|---|---|
| Crear incidencia | POST `/api/incidents` | 201 y objeto persistido |
| Listar incidencias | GET `/api/incidents` | 200 y array paginado |
| Consultar detalle | GET `/api/incidents/{id}` | 200 y detalle |
| Modificar incidencia | PUT `/api/incidents/{id}` | 200 y objeto actualizado |
| Borrar incidencia | DELETE `/api/incidents/{id}` | 204, sin cuerpo |
| Consultar comentarios | GET `/api/incidents/{id}/comments` | 200 y array |
| Añadir comentario | POST `/api/incidents/{id}/comments` | 201 y comentario |
| Consultar identidades | GET `/api/users` | 200, identificador y nombre |
| Comprobar salud | GET `/health` | 200 con BD disponible; 503 en caso contrario |

La creación y modificación de incidencias requieren título y descripción. Prioridad y estado son opcionales y tienen valores predeterminados. PUT sustituye los campos de entrada; no tiene la semántica de una modificación parcial PATCH. El listado admite `offset` no negativo y `limit` entre 1 y 100, con orden ascendente por identificador.

Los comentarios requieren un `user_id` existente y un texto. Las referencias inexistentes devuelven 404 y las entradas inválidas, 422. Las transacciones se confirman antes de responder, por lo que un resultado correcto representa una escritura persistida.

```json
{"title":"Impresora","description":"No responde","priority":"medium","status":"open"}
```

Ejemplos de lectura por HTTPS, sin modificar datos:

```bash
curl --cacert secrets/tls/servicedesk.crt https://156.35.165.37/health
curl --cacert secrets/tls/servicedesk.crt https://156.35.165.37/api/incidents/0
```

La revisión del 20 de diciembre obtuvo HTTP 200 y `{"status":"ok","database":"ok"}` en el primer caso, y HTTP 404 con `{"detail":"Incidencia no encontrada"}` en el segundo. La consulta de comentarios usa GET `/api/incidents/{id}/comments`; su creación usa POST a la misma ruta con `user_id` y `comment`. Las escrituras no se repitieron durante esa revisión.

## 5.2. Comportamiento de la interfaz

La web permite recorrer las incidencias, crear una nueva, consultar su detalle, modificar sus campos y eliminarla. Los comentarios se consultan y añaden desde el detalle de la incidencia. Las peticiones se realizan mediante la API y los errores se muestran sin convertir respuestas fallidas en operaciones correctas.

La selección de identidad sirve únicamente para atribuir un comentario. No sustituye a un sistema de inicio de sesión ni acredita permisos de acceso.

# 6. Nginx, HTTPS y seguridad

## 6.1. Proxy y certificado

Nginx sirve los estáticos y reenvía `/api/` y `/health` a FastAPI. Grafana y Alertmanager se integran por subrutas; `/metrics` permanece fuera de la publicación de Nginx. Las llamadas del navegador son del mismo origen y no requieren una configuración CORS adicional.

El certificado TLS es autofirmado. Proporciona cifrado, pero la confianza exige comprobar huella, SAN y vigencia e instalar únicamente el certificado público en el cliente. La clave privada permanece local y solo se monta en Nginx. HTTP redirige con 308 a HTTPS, excepto la descarga del certificado público. Las comprobaciones documentadas de HTTPS utilizaron una CA explícita y validación del nombre, sin desactivar la verificación con `curl -k`.

## 6.2. Aislamiento y exposición

Los secretos se distribuyen por servicio mediante archivos privados de solo lectura. No se monta el socket Docker ni se utiliza modo privilegiado para la aplicación. La cuenta de conexión a PostgreSQL dispone únicamente de los permisos necesarios.

Los metadatos de sistema se montan en solo lectura. Para la red se monta `/proc/1/net` y se lee únicamente `dev`; el colector sigue observando el namespace del host, no el de su propio contenedor. La selección explícita de `enX0` evita confundir el tráfico del host con el de interfaces auxiliares.

El servicio UFW está activo y habilitado. Una comprobación desde el PC conectado por VPN verificó que el puerto 443 acepta conexiones y el 5432 las rechaza. Esto demuestra la exposición observada desde ese origen, pero no constituye una auditoría completa de todas las reglas de filtrado.

Grafana ofrece lectura anónima con rol Viewer. El proxy de Alertmanager permite consulta y bloquea métodos de escritura. Estas restricciones no hacen privados los paneles frente a un cliente que ya tenga conectividad.

## 6.3. Logs

Docker recoge los logs de Nginx, la API y PostgreSQL. La configuración del núcleo utiliza rotación `json-file` de 5 MiB por archivo y dos archivos por servicio. Los registros permiten relacionar peticiones, códigos HTTP, errores de dependencias, inicios y checkpoints de la base de datos.

La revisión de logs complementa las métricas: una alerta identifica una condición, mientras que los registros ayudan a explicar el evento. Antes de compartirlos se comprueba que no contengan contraseñas, tokens, claves o información privada.

Extractos reales de una misma comprobación del 20 de diciembre, con direcciones anonimizadas:

```text
web-1 | 2026-12-20T18:17:13.587364066Z [IP anonimizada] - - [20/Dec/2026:18:17:13 +0000] "GET /health HTTP/1.1" 200 31 "-" "curl/8.22.0" "-"
api-1 | 2026-12-20T18:17:13.587153139Z INFO: [IP anonimizada] - "GET /health HTTP/1.1" 200 OK
```

La correlación muestra el paso por proxy y API, no una prueba de escritura. Los checkpoints de PostgreSQL también están registrados; los extractos completos seleccionados se conservan en `evidence/deployment/log-samples.txt`. El arranque del motor se consulta con `journalctl -u docker`; los registros por contenedor, con `docker compose logs --since 15m --tail 60 SERVICIO`.

# 7. Monitorización y alertas

## 7.1. Métricas y disponibilidad

La API publica métricas con `prometheus-client`. `servicedesk_http_requests_total` contabiliza peticiones por método, plantilla de ruta y código de respuesta; `servicedesk_http_request_duration_seconds` registra duraciones. Se excluyen `/health` y `/metrics` del tráfico de negocio y se evita usar identificadores, correos, textos o consultas completas como etiquetas.

Las métricas de sistema abarcan CPU, memoria, espacio de filesystem, red y carga. CPU representa el consumo del cgroup raíz visible respecto al cpuset, no el uso exclusivo de la API. Memoria distingue capacidad, consumo y disponibilidad; una fuente ausente o no apta se marca mediante `servicedesk_system_source_available`, sin inventar una lectura de cero. El filesystem observado es una referencia concreta, no una medida del tamaño de la base de datos.

`GET /health` ejecuta un `SELECT 1` real con el rol de aplicación. Devuelve 200 si la base está disponible y 503 si la comprobación falla. La disponibilidad del scrape y la de PostgreSQL son señales diferentes: si la API no responde, no puede deducirse automáticamente que la base de datos esté caída.

## 7.2. Recopilación y visualización

Prometheus recopila las métricas cada 15 segundos. Grafana provisiona el datasource y el dashboard ServiceDesk desde archivos de configuración. Los paneles muestran recursos, tasa de peticiones, errores, latencias y disponibilidad.

La revisión detectó que el panel principal de RAM consulta `memory_current`, sin serie disponible en esta VM, y que varias leyendas describen un entorno anterior o umbrales propuestos distintos de las reglas efectivas. Deben adaptarse antes de presentar el dashboard como representación completa de esta instalación; los datos ausentes no se interpretan como cero.

Las series sin muestras no se convierten artificialmente en tasas o percentiles válidos. La retención temporal de Prometheus está configurada en 24 horas, con un objetivo de tamaño para su almacenamiento que no se interpreta como una cuota dura de disco.

## 7.3. Reglas y notificaciones

| Alerta | Condición | Duración |
|---|---|---|
| `ServiceDeskAPIDown` | Scrape API no disponible | 1 minuto |
| `ServiceDeskDatabaseDown` | SELECT 1 falla mientras el scrape API responde | 15 segundos |
| `ServiceDeskHighCPU` | Media CPU de 5 minutos superior al 90 % del cpuset | 5 minutos sostenidos |
| `ServiceDeskHighHTTPErrorRate` | Más del 5 % de respuestas 5xx con al menos 0,1 RPS de negocio | 5 minutos |
| `ServiceDeskFilesystemLowSpace` | Menos del 15 % disponible, fuente apta y scrape activo | 30 segundos |

Alertmanager agrupa y deduplica las alertas antes de enviarlas a un bot de Telegram. El token y el identificador de chat se leen desde secretos privados. La configuración envía tanto el aviso de fallo como el de recuperación. En los cuatro escenarios, los registros relacionan el disparo y la resolución con incrementos de los contadores de envío sin fallos de la integración. Esos contadores no prueban por sí solos la recepción humana de cada mensaje; no se aportan aquí capturas de la conversación.

```mermaid
sequenceDiagram
    participant prometheus as Prometheus
    participant api as API
    participant alertmanager as Alertmanager
    participant telegram as Telegram
    prometheus->>api: Scrape /metrics
    api-->>prometheus: Fuentes y SELECT 1
    prometheus->>alertmanager: Regla firing / resuelta
    alertmanager->>telegram: Aviso y recuperación
```

# 8. Pruebas y análisis de rendimiento

## 8.1. Validación funcional

Se verificaron creación, consulta, modificación y borrado de incidencias, así como creación y consulta de comentarios. Las operaciones se contrastaron con consultas SQL independientes. Tras completar las comprobaciones se eliminaron los datos sintéticos utilizados.

También se verificaron las respuestas HTTPS de la raíz, `/health`, los recursos de la web y los accesos a Grafana y Alertmanager. La comprobación de salud confirmó la disponibilidad de PostgreSQL.

## 8.2. Carga gradual

La prueba aplicó peticiones GET a `/api/incidents?limit=20` a través de HTTPS, Nginx, la API y PostgreSQL. El generador se ejecutó en la misma máquina virtual. Se utilizaron tres escalones de 30 segundos, pausas de 15 segundos y un máximo de cuatro solicitudes simultáneas.

| Carga objetivo | Peticiones completadas | RPS observadas | Latencia p95 |
|---|---|---|---|
| 5 RPS | 150 | 4,9998 | 38,17 ms |
| 10 RPS | 300 | 9,9999 | 55,79 ms |
| 20 RPS | 600 | 19,9657 | 49,12 ms |

Se completaron 1.050 peticiones sin errores ni descartes. La CPU máxima muestreada fue del 67,03 %. La memoria disponible pasó de 801.816.576 a 764.444.672 bytes, sobre una capacidad observada de 1.714.073.600 bytes. El muestreo se realizó aproximadamente cada cinco segundos sobre una recopilación cada quince segundos.

La latencia no aumentó de forma monótona entre escalones. Las ventanas cortas no permiten obtener una curva de capacidad ni identificar un cuello de botella concluyente. No se alcanzó saturación: el resultado acredita el funcionamiento en las cargas aplicadas, no una capacidad máxima. El generador compartió recursos con la aplicación, circunstancia que forma parte del alcance de la medición.

# 9. Copias de seguridad y recuperación

## 9.1. Automatización y retención

La planificación de copias está activada mediante `BACKUP_SCHEDULE_ENABLED=true`. Supercronic ejecuta diariamente, a las 03:00 UTC, el comando `/usr/local/bin/servicedesk-backup`. La política conserva hasta siete copias completas verificadas en un directorio privado independiente de los datos de PostgreSQL.

El proceso utiliza `pg_dump` en formato custom y el rol `servicedesk_app`. Los archivos tienen permisos 0600 y el directorio, 0700. Un bloqueo `flock` evita ejecuciones simultáneas. Antes de crear una copia se comprueban parámetros, credenciales, espacio disponible y permisos.

La publicación se realiza después de validar la copia. Se comprueba que el archivo contiene las tres tablas esperadas, se recorre el archivo completo mediante `pg_restore` sin escribir en una base y se genera un checksum SHA-256. La retención solo se aplica después de obtener una copia nueva válida; un fallo no elimina las copias anteriores.

## 9.2. Verificación de una primera copia

El 17 de diciembre de 2026, a las 20:02:02 UTC, se completó una copia inicial de 7.660 bytes. Se comprobaron el checksum, los permisos, el índice del archivo y su lectura completa. El proceso de planificación quedó en ejecución y los siete servicios permanecieron saludables.

Esta primera copia se lanzó manualmente para validar el mecanismo después de activar el horario. No se presenta como una ejecución de la ventana diaria de las 03:00 UTC, que queda bajo la planificación automática. La política de retención establece un máximo de siete copias; no implica que existan ya siete archivos históricos.

## 9.3. Restauración y objetivos de continuidad

El procedimiento de recuperación comprueba la procedencia e integridad del archivo y exige un destino lógico temporal identificado y protegido. El restaurador rechaza la base principal `servicedesk` y no crea ni elimina bases por sí mismo. Para validar una restauración deben comprobarse los datos mediante la API y consultas SQL, incluyendo relaciones, identificadores y fechas.

No se ha realizado una restauración funcional de la primera copia generada en esta VM. La validación de su creación e integridad no sustituye ese ensayo. Por tanto, no se presenta un tiempo de restauración medido para la copia actual ni un RTO completo del servicio público.

Los objetivos definidos son RPO de 24 horas y RTO de 30 minutos. La ejecución diaria limita la antigüedad prevista de la última copia, siempre que finalice correctamente. Las copias almacenadas en el mismo host no cubren la pérdida completa de la máquina o de su disco; una copia externa y alertas por antigüedad o fallo mejorarían esa cobertura.

# 10. Simulación de incidentes y recuperación

## 10.1. API no disponible

Se detuvo la API y Prometheus pasó por los estados pendiente y activo de `ServiceDeskAPIDown`. La integración registró el envío de la notificación de fallo. Tras arrancar la API, volvió la respuesta HTTPS correcta y se registró el envío de recuperación. El intervalo desde solicitar la parada hasta completar la orden de arranque fue de 92,84 segundos; no equivale al tiempo exacto de indisponibilidad HTTP.

## 10.2. PostgreSQL no disponible

Se detuvo PostgreSQL manteniendo la API en ejecución. `/health` devolvió 503 y la alerta específica distinguió la dependencia no disponible de un scrape inaccesible. El intervalo entre la solicitud de parada y el arranque fue de 56,44 segundos. Después se verificaron HTTP 200, la recuperación notificada y la igualdad de las huellas ordenadas de las tres tablas.

## 10.3. CPU alta

Se aplicó carga regulada hacia el 93 % de CPU, con límites de duración, memoria y concurrencia. La condición de la regla original se mantuvo el tiempo requerido, sin rebajar su umbral. La CPU máxima de un minuto fue del 94,66 % y la carga se retiró a los 609,50 segundos. Se verificaron la alerta, la recuperación, la retirada del recurso temporal y la conservación de los datos.

## 10.4. Espacio de filesystem

Se utilizó un filesystem temporal aislado de 16 MiB, medido por el mismo colector de la aplicación. Una escritura real de 15 MiB dejó el 6,25 % disponible y activó `ServiceDeskFilesystemLowSpace`. Al retirar el archivo volvió el 100 % de espacio disponible y se registró el envío de recuperación.

La prueba se realizó sobre un filesystem en memoria, no llenando el disco de la base de datos ni la raíz. Permite comprobar la detección de espacio disponible y el circuito de alertas sobre un destino acotado. Al terminar se eliminaron los recursos temporales y se restauró la configuración de recopilación.

## 10.5. Arranque tras reiniciar la máquina

El primer reinicio falló: el runtime no pudo montar individualmente `/proc/1/net/dev` y la recuperación posterior fue manual. Se sustituyó ese bind por el directorio `/proc/1/net`, de solo lectura, y el colector pasó a leer `network/dev`. La evidencia conserva el fallo; no se presenta esa recuperación manual como arranque automático.

En el segundo ensayo se verificó un reinicio real de la máquina virtual. El cambio de identificador de arranque confirmó el nuevo inicio del sistema. Docker arrancó automáticamente y los siete servicios alcanzaron estado saludable sin órdenes manuales de arranque posteriores.

Las comprobaciones compararon los identificadores de contenedor, la configuración y las huellas de las tres tablas. La web, la API, Grafana y Alertmanager respondieron por HTTPS y las métricas de red estuvieron disponibles. La revisión completa se realizó unos 17 minutos después del reinicio; ese intervalo no permite establecer el instante exacto en que el servicio volvió a estar disponible.

La igualdad de huellas solo acredita el estado representado en los snapshots; un conjunto vacío no demuestra por sí solo la persistencia de una incidencia de prueba a través de un reinicio.

# 11. Operación básica

La revisión normal comprueba el estado de los servicios, la validez de la configuración y la disponibilidad de la aplicación. Los siguientes comandos permiten consultar el estado sin modificar datos:

```sh
docker compose ps
docker compose config --quiet
systemctl is-active docker
systemctl is-enabled docker
curl --fail-with-body --cacert secrets/tls/servicedesk.crt https://156.35.165.37/health
docker compose logs --tail 100 --timestamps web api db backup
```

Las operaciones que afectan a la disponibilidad o a los datos se realizan con un alcance y una recuperación definidos. La revisión de copias distingue entre planificación activa, copia reciente, integridad del archivo y restauración funcional. Una comprobación de salud correcta no sustituye ninguna de estas verificaciones.

## 11.1. Ficha de operación

El informe autónomo `docs/entrega/informe-operacion.md` desarrolla la fase 16. Para el relevo de administración, esta es su ficha resumida:

| Necesidad | Referencia operativa |
|---|---|
| Arquitectura y dependencias | Nginx -> API -> PostgreSQL; Prometheus, Grafana, Alertmanager y helper de backup. |
| Salud | Siete contenedores saludables, HTTPS y `/health` 200 con BD disponible. |
| Diagnóstico | Logs acotados del componente, métricas y journal de Docker; no reiniciar todo por rutina. |
| Alertas | Cinco reglas con sus ventanas; distinguir envío y recepción. |
| Recuperación | Arrancar solo el servicio detenido después de comprobar su dependencia y preservar datos. |
| Restauración | Destino lógico temporal protegido; nunca sobrescribir `servicedesk` con el helper. |
| Cierre | Verificar servicio, datos, salud y alcance real del resultado; registrar causa y acción. |

# 12. Conclusiones

ServiceDesk integra una interfaz web, una API y una base de datos con una capa operativa de métricas, visualización, notificaciones y copias. La separación de componentes permite distinguir fallos de aplicación, dependencia y recursos, y comprobar su recuperación.

Las pruebas funcionales confirmaron la persistencia de incidencias y comentarios. La carga gradual completó 1.050 peticiones sin errores en los niveles aplicados. Los ensayos de API, base de datos, CPU y filesystem verificaron detección, aviso y recuperación, y el reinicio real confirmó el arranque automático del conjunto. La planificación diaria de backups está activa y la primera copia se ha validado.

Los resultados se limitan a las condiciones ensayadas. No se ha determinado la capacidad máxima ni un RTO completo del servicio público. Como mejoras se plantean la autenticación de la aplicación, el almacenamiento externo de copias y una alerta específica por fallo o antigüedad de los backups.

# Referencias

1. Guía de la práctica individual de Ingeniería de Servicios, curso 2026–2027.
2. Código y configuración del proyecto: https://github.com/ONE-18/ingSer-wrk-indv
