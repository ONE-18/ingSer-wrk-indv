"""Read-only reboot snapshot. Does not initiate reboot or modify services."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import ssl
import subprocess
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('phase', choices=['before', 'after'])
parser.add_argument('--evidence-dir', type=Path, default=Path('evidence/reboot'))
args = parser.parse_args()
folder = ROOT / args.evidence_dir
folder.mkdir(parents=True, exist_ok=True)
out = folder / (args.phase + '.json')
if out.exists():
    raise SystemExit('Refusing to overwrite existing snapshot')

def cmd(*words):
    return subprocess.check_output(words, cwd=ROOT, text=True, timeout=20).strip()

ids = cmd('docker', 'compose', 'ps', '-aq').splitlines()
containers = json.loads(cmd('docker', 'inspect', *ids))
services = {c['Name']: {'id': c['Id'], 'started': c['State']['StartedAt'],
    'health': c['State'].get('Health', {}).get('Status'),
    'restart_policy': c['HostConfig']['RestartPolicy']['Name']} for c in containers}
if len(services) != 7 or not all(s['health'] == 'healthy' for s in services.values()):
    raise SystemExit('Stack not fully healthy; no successful snapshot written')
sql = "SELECT 'users',md5(coalesce(jsonb_agg(to_jsonb(t) ORDER BY id)::text,'')) FROM users t UNION ALL SELECT 'incidents',md5(coalesce(jsonb_agg(to_jsonb(t) ORDER BY id)::text,'')) FROM incidents t UNION ALL SELECT 'comments',md5(coalesce(jsonb_agg(to_jsonb(t) ORDER BY id)::text,'')) FROM comments t;"
report = {'phase': args.phase, 'utc': datetime.now(timezone.utc).isoformat(),
    'boot_id': Path('/proc/sys/kernel/random/boot_id').read_text().strip(),
    'uptime_seconds': float(Path('/proc/uptime').read_text().split()[0]),
    'sha': cmd('git', 'rev-parse', 'HEAD'), 'services': services,
    'docker_enabled': cmd('systemctl', 'is-enabled', 'docker'),
    'table_fingerprints': cmd('docker', 'compose', 'exec', '-T', 'db', 'psql', '-X', '-U', 'servicedesk_app', '-d', 'servicedesk', '-At', '-c', sql)}
ca = ssl.create_default_context(cafile=str(ROOT / 'secrets/tls/servicedesk.crt'))
for path in ['/health', '/', '/grafana/api/health', '/alertmanager/-/ready']:
    with urllib.request.urlopen('https://156.35.165.37' + path, context=ca, timeout=10) as response:
        body = response.read()
        report.setdefault('https', {})[path] = response.status
        if path == '/health' and json.loads(body) != {'status': 'ok', 'database': 'ok'}:
            raise SystemExit('Database health check failed')
# Private configuration is fingerprinted, never copied into evidence.
report['configuration_fingerprints'] = {
    name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest()
    for name in ['compose.yaml', 'compose.override.yaml', 'monitoring/prometheus.yml', 'monitoring/alerts.yml']}
if args.phase == 'after':
    before = json.loads((folder / 'before.json').read_text())
    if report['boot_id'] == before['boot_id']:
        raise SystemExit('Boot ID unchanged: real reboot not demonstrated')
    if report['table_fingerprints'] != before['table_fingerprints']:
        raise SystemExit('Table fingerprints changed')
    if report['configuration_fingerprints'] != before['configuration_fingerprints']:
        raise SystemExit('Configuration changed')
    if {n:s['id'] for n,s in services.items()} != {n:s['id'] for n,s in before['services'].items()}:
        raise SystemExit('Containers replaced: inspect before claiming unattended restart')
    report['comparison'] = 'new boot ID, same containers, configuration and table content'
out.write_text(json.dumps(report, indent=2) + '\n')
print(json.dumps({'snapshot': str(out), 'phase': args.phase, 'boot_id': report['boot_id'], 'healthy_services': len(services), 'https': report['https']}))
