"""Métricas privadas por aplicación; fuentes acotadas leídas solo al recopilar."""
import os
import math
from pathlib import Path
from time import perf_counter
from threading import Lock
from typing import Callable

from fastapi import FastAPI, Response
from starlette.types import ASGIApp, Message, Receive, Scope, Send


class AvailabilityCollector:
    def __init__(self, database_available: Callable[[], bool]):
        self.database_available = database_available

    def describe(self):
        from prometheus_client.core import GaugeMetricFamily

        yield GaugeMetricFamily("servicedesk_api_up", "API que responde a este scrape.")
        yield GaugeMetricFamily("servicedesk_database_up", "SELECT 1 real con la configuración de salud.")

    def collect(self):
        from prometheus_client.core import GaugeMetricFamily

        yield GaugeMetricFamily("servicedesk_api_up", "API que responde a este scrape.", value=1)
        yield GaugeMetricFamily(
            "servicedesk_database_up", "SELECT 1 real con la configuración de salud.",
            value=int(self.database_available()),
        )


# Los nombres describen la vista, no una atribución al host físico o a la API.
SYSTEM_SOURCES = {
    "load": ("load1", "Carga de la vista kernel disponible; no exclusiva de la API.", "proc_view"),
    "network": ("network_receive_bytes_total", "Bytes recibidos por la interfaz configurada de la fuente proc del entorno.", "proc_network_view"),
    "cpu_usage": ("cpu_usage_seconds_total", "CPU acumulada del cgroup raíz visible; no exclusiva de la API.", "cgroup_root"),
    "cpu_cpuset": ("cpu_cpuset_cores", "CPUs del cpuset visible; no reserva ni límite efectivo ancestral.", "cgroup_root"),
    "cpu_quota": ("cpu_quota_cores", "Cuota finita en este nivel; no incluye ancestros ocultos.", "cgroup_root"),
    "memory_current": ("memory_current_bytes", "Memoria cargada al cgroup raíz visible, no MemTotal menos MemAvailable.", "cgroup_root"),
    "memory_total": ("memory_total_bytes", "MemTotal de proc_view; capacidad de esa vista, no RAM física verificada.", "proc_view"),
    "memory_available": ("memory_available_bytes", "MemAvailable de proc_view no LXCFS; no consumo del cgroup.", "proc_view"),
    "filesystem": ("filesystem_size_bytes", "Capacidad del filesystem de referencia; no tamaño de BD ni de todos los montajes.", "filesystem_reference"),
}


def _unsigned(text: str) -> int:
    text = text.strip()
    if not text.isascii() or not text.isdecimal():
        raise ValueError("Contador inválido")
    value = int(text)
    # Evitar infinitos o desbordamientos al convertir a muestras Prometheus.
    if value > 2**64 - 1:
        raise ValueError("Contador fuera de rango")
    return value


def _cpuset_count(text: str) -> int:
    count, previous = 0, -1
    for part in text.strip().split(","):
        bounds = part.split("-")
        if len(bounds) not in (1, 2):
            raise ValueError("Cpuset inválido")
        start, end = _unsigned(bounds[0]), _unsigned(bounds[-1])
        if start <= previous or end < start:
            raise ValueError("Cpuset inválido")
        count += end - start + 1
        previous = end
    return count


def _meminfo(text: str, field: str) -> int:
    for line in text.splitlines():
        parts = line.split()
        if parts and parts[0] == field + ":":
            if len(parts) != 3 or parts[2] != "kB":
                break
            return _unsigned(parts[1]) * 1024
    raise ValueError("Meminfo inválido")


def _lxcfs_meminfo(text: str) -> bool:
    lines = text.splitlines()
    if not lines:
        raise ValueError("Mountinfo vacío")
    lxcfs = False
    for line in lines:
        before, separator, after = line.partition(" - ")
        fields, filesystem = before.split(), after.split()
        if not separator or len(fields) < 6 or len(filesystem) < 3:
            raise ValueError("Mountinfo inválido")
        if fields[4] == "/proc/meminfo" and filesystem[0] == "fuse.lxcfs":
            lxcfs = True
    return lxcfs


class SystemCollector:
    def describe(self):
        from prometheus_client.core import CounterMetricFamily, GaugeMetricFamily

        # Nunca collect() aquí: registrar/importar/generar OpenAPI no hace I/O.
        for source, (suffix, help_text, _) in SYSTEM_SOURCES.items():
            family = CounterMetricFamily if source in ("cpu_usage", "network") else GaugeMetricFamily
            yield family("servicedesk_system_" + suffix, help_text)
        yield GaugeMetricFamily("servicedesk_system_load5", "Carga media a cinco minutos de la vista proc.")
        yield GaugeMetricFamily("servicedesk_system_load15", "Carga media a quince minutos de la vista proc.")
        yield CounterMetricFamily("servicedesk_system_network_transmit_bytes_total", "Bytes transmitidos por la interfaz configurada de la fuente proc del entorno.")
        yield GaugeMetricFamily("servicedesk_system_filesystem_avail_bytes", "Bytes disponibles del filesystem de referencia.")
        yield GaugeMetricFamily("servicedesk_system_source_available", "1 si la fuente es legible y apta; 0 si falta, es inválida o no apta.", labels=["source"])
        yield GaugeMetricFamily("servicedesk_system_source_info", "Origen acotado de cada fuente; no prueba de aislamiento o límites ancestrales.", labels=["source", "view"])

    def collect(self):
        from prometheus_client.core import CounterMetricFamily, GaugeMetricFamily

        values = {}
        root_value = os.environ.get("SYSTEM_METRICS_DIR")
        if root_value:
            root = Path(root_value)
            cgroup = root / "cgroup"
            # Cada fallo afecta solo a su fuente; nunca exponer excepciones o rutas.
            for source in SYSTEM_SOURCES:
                try:
                    if source == "load":
                        loads = [float(v) for v in (root / "loadavg").read_text().split()[:3]]
                        if len(loads) != 3 or not all(math.isfinite(v) and v >= 0 for v in loads):
                            raise ValueError("Carga inválida")
                        values[source], values["load5"], values["load15"] = loads
                    elif source == "network":
                        # Solo la interfaz acordada: sin etiquetas arbitrarias o namespaces propios.
                        # Montar el directorio evita el bind individual de un archivo
                        # procfs dependiente del namespace; seguimos leyendo el mismo dev.
                        rows = dict(line.strip().split(":", 1) for line in (root / "network" / "dev").read_text().splitlines()[2:])
                        fields = rows[os.environ.get("SYSTEM_NETWORK_INTERFACE", "eth0")].split()
                        if len(fields) != 16:
                            raise ValueError("Red inválida")
                        rx, tx = _unsigned(fields[0]), _unsigned(fields[8])
                        values[source], values["network_transmit"] = rx, tx
                    elif source == "cpu_usage":
                        fields = dict(line.split() for line in (cgroup / "cpu.stat").read_text().splitlines())
                        values[source] = _unsigned(fields["usage_usec"]) / 1_000_000
                    elif source == "cpu_cpuset":
                        values[source] = _cpuset_count((cgroup / "cpuset.cpus.effective").read_text())
                    elif source == "cpu_quota":
                        quota, period = (cgroup / "cpu.max").read_text().split()
                        quota_value, period_value = _unsigned(quota), _unsigned(period)
                        if not quota_value or not period_value:
                            raise ValueError("Cuota inválida")
                        values[source] = quota_value / period_value
                    elif source == "memory_current":
                        values[source] = _unsigned((cgroup / "memory.current").read_text())
                    elif source in ("memory_total", "memory_available"):
                        lxcfs = _lxcfs_meminfo((root / "mountinfo").read_text())
                        if lxcfs:
                            if source == "memory_available":
                                continue  # LXCFS depende del lector: no es RAM agregada.
                            # Vista propia de la API: un límite finito hace MemTotal
                            # virtualizado no apto como capacidad del entorno anfitrión.
                            if Path("/sys/fs/cgroup/memory.max").read_text().strip() != "max":
                                continue
                        field = "MemTotal" if source == "memory_total" else "MemAvailable"
                        value = _meminfo((root / "meminfo").read_text(), field)
                        if source == "memory_total" and not value:
                            raise ValueError("Capacidad inválida")
                        values[source] = value
                    elif source == "filesystem":
                        stats = os.statvfs(root / "filesystem")
                        size = stats.f_blocks * stats.f_frsize
                        available = stats.f_bavail * stats.f_frsize
                        if size <= 0 or not 0 <= available <= size:
                            raise ValueError("Filesystem inválido")
                        values[source] = size
                        values["filesystem_available"] = available
                except (OSError, ValueError, KeyError, OverflowError, UnicodeError):
                    continue
        available = GaugeMetricFamily(
            "servicedesk_system_source_available", "1 si la fuente es legible y apta; 0 si falta, es inválida o no apta.",
            labels=["source"],
        )
        info = GaugeMetricFamily(
            "servicedesk_system_source_info", "Origen acotado de cada fuente; no prueba de aislamiento o límites ancestrales.",
            labels=["source", "view"],
        )
        for source, (suffix, help_text, view) in SYSTEM_SOURCES.items():
            available.add_metric([source], int(source in values))
            info.add_metric([source, view], 1)
            if source in values:
                family = CounterMetricFamily if source in ("cpu_usage", "network") else GaugeMetricFamily
                yield family("servicedesk_system_" + suffix, help_text, value=values[source])
        if "load" in values:
            yield GaugeMetricFamily("servicedesk_system_load5", "Carga media a cinco minutos de la vista proc.", value=values["load5"])
            yield GaugeMetricFamily("servicedesk_system_load15", "Carga media a quince minutos de la vista proc.", value=values["load15"])
        if "network" in values:
            yield CounterMetricFamily("servicedesk_system_network_transmit_bytes_total", "Bytes transmitidos por la interfaz configurada de la fuente proc del entorno.", value=values["network_transmit"])
        if "filesystem_available" in values:
            yield GaugeMetricFamily(
                "servicedesk_system_filesystem_avail_bytes", "Bytes disponibles del filesystem de referencia.",
                value=values["filesystem_available"],
            )
        yield available
        yield info


class RequestMetricsMiddleware:
    """ASGI puro: una observación al último body enviado, o al error previo."""
    def __init__(self, app: ASGIApp, metrics_factory: Callable):
        self.app, self.metrics_factory = app, metrics_factory

    async def __call__(self, scope: Scope, receive: Receive, send: Send):
        if scope["type"] != "http" or scope["path"] in ("/health", "/metrics"):
            await self.app(scope, receive, send)
            return
        _, requests, duration = self.metrics_factory()
        method = scope["method"]
        if method not in {"GET", "POST", "PUT", "DELETE", "PATCH", "HEAD", "OPTIONS"}:
            method = "OTHER"
        started, status, recorded = perf_counter(), 500, False

        def record(code: int):
            nonlocal recorded
            if recorded:
                return
            recorded = True
            route = getattr(scope.get("route"), "path", "unmatched")
            requests.labels(method=method, route=route, status=str(code)).inc()
            duration.labels(method=method, route=route).observe(perf_counter() - started)

        async def measured_send(message: Message):
            nonlocal status
            if message["type"] == "http.response.start":
                status = message["status"]
            await send(message)
            if message["type"] == "http.response.body" and not message.get("more_body", False):
                record(status)

        try:
            await self.app(scope, receive, measured_send)
        finally:
            # Excepción no manejada o respuesta incompleta antes del último body.
            # Si el body terminó, ni background tasks ni errores tardíos duplican.
            if not recorded:
                record(500)


def install_monitoring(app: FastAPI, database_available: Callable[[], bool]):
    """Registro propio/idempotente; sin collectors globales de proceso o runtime."""
    if hasattr(app.state, "metrics_registry"):
        return
    # client_python instala collectors globales y lee /proc al importarse.
    # Diferir incluso ese import hasta una petición evita I/O al cargar la API.
    lock = Lock()
    metrics_set = None

    def metrics_factory():
        nonlocal metrics_set
        with lock:
            if metrics_set is None:
                from prometheus_client import CollectorRegistry, Counter, Histogram

                registry = CollectorRegistry(auto_describe=True)
                requests = Counter(
                    "servicedesk_http_requests_total", "Respuestas HTTP excluyendo health y metrics.",
                    ["method", "route", "status"], registry=registry,
                )
                duration = Histogram(
                    "servicedesk_http_request_duration_seconds", "Duración hasta el último response.body o error, en segundos.",
                    ["method", "route"], registry=registry,
                )
                registry.register(AvailabilityCollector(database_available))
                registry.register(SystemCollector())
                metrics_set = registry, requests, duration
                app.state.metrics_registry = registry
        return metrics_set

    app.add_middleware(RequestMetricsMiddleware, metrics_factory=metrics_factory)

    @app.get("/metrics", include_in_schema=False)
    def metrics():
        from prometheus_client import generate_latest
        from prometheus_client.exposition import CONTENT_TYPE_LATEST

        # Endpoint interno: el proxy público debe negar esta ruta; no es auth.
        registry, _, _ = metrics_factory()
        return Response(generate_latest(registry), headers={"Content-Type": CONTENT_TYPE_LATEST})

    app.state.metrics_registry = None
