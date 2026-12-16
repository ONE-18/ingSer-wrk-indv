H7.1 — Carga de solo lectura en VM Uniovi

Evidencia histórica: 2026-12-16, 22:21:28–22:23:30 UTC.
Base probada: 535efcb541562f1ca143f45f85b385ace81d78aa.
Destino: https://156.35.165.37/api/incidents?limit=20.
Generador y servicio en la misma VM, condición admitida por el usuario.

Tres etapas de 30 segundos a 5, 10 y 20 RPS, pausas de 15 segundos,
concurrencia máxima de 4. 1050 peticiones completadas, sin errores ni
descartes. Los resultados completos y muestras están en result.json.
No se alcanzó saturación ni se midió capacidad máxima.

scripts/load_test.py es la versión reutilizable del generador: raíz del
proyecto relativa al archivo, URL y salida explícitas. El original exacto
utilizado está en generator-executed.py, junto a los resultados históricos;
no se atribuye una nueva ejecución a la versión parametrizada.

Reproducción (desde la raíz; requiere autorización de ventana y destino):
  uv run --locked python scripts/load_test.py --base-url https://156.35.165.37 --output reports/vm/h7-1-new-run

Requiere despliegue Compose local, acceso Docker, Prometheus interno,
httpx del entorno uv y certificado público local secrets/tls/servicedesk.crt.
No sobrescribe directorios de resultados existentes. No ejecuta escrituras
de negocio. Aborta por errores, salud, CPU >70% o p95 >1 segundo.
Las lecturas CPU usan rate de 1 minuto y no son exclusivas de la API.
memory_current no disponible se conserva como null, no como cero.

No incluye secretos, cuerpos de respuestas de negocio ni datos personales.
Project Viewer: proyecto ingSer-wrk-indv, objetivo #29, nota #176.
