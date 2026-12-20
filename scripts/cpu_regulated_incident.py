"""One authorized, bounded CPU incident; never invoke without a new window approval."""
import datetime
import json
import math
from pathlib import Path
import ssl
import subprocess
import sys
import time
import urllib.parse
import urllib.request
import uuid

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'evidence/incidents/cpu-regulated-incident.json'
NAME = 'ingser-h72-cpu-' + uuid.uuid4().hex[:10]
report = {'scenario': 'feedback-regulated CPU target 93 percent, maximum 660 seconds', 'events': [], 'samples': [], 'stress_name': NAME}
if OUT.exists():
    raise SystemExit('Refusing to overwrite existing evidence')
OUT.parent.mkdir(parents=True, exist_ok=True)

def save():
    OUT.write_text(json.dumps(report, indent=2) + '\n')

def event(name, **values):
    row = {'event': name, 'utc': datetime.datetime.now(datetime.timezone.utc).isoformat(), **values}
    report['events'].append(row)
    save()
    print(json.dumps(row), flush=True)

def cmd(*args):
    return subprocess.check_output(args, cwd=ROOT, text=True, timeout=15).strip()

def ip(service):
    return cmd('docker', 'inspect', '--format', '{{range .NetworkSettings.Networks}}{{.IPAddress}}{{end}}', cmd('docker', 'compose', 'ps', '-q', service))

PROM = 'http://' + ip('prometheus') + ':9090'
AM = 'http://' + ip('alertmanager') + ':9093'
CA = ssl.create_default_context(cafile=str(ROOT / 'secrets/tls/servicedesk.crt'))

def get(url):
    with urllib.request.urlopen(url, timeout=4) as response:
        return response.read().decode()

def alerts():
    return json.loads(get(PROM + '/api/v1/alerts'))['data']['alerts']

def cpu_alerts():
    return [a for a in alerts() if a['labels'].get('alertname') == 'ServiceDeskHighCPU']

def notifications():
    result = {'sent': 0, 'failed': 0}
    for line in get(AM + '/metrics').splitlines():
        if 'integration="telegram"' not in line:
            continue
        if line.startswith('alertmanager_notifications_total{'):
            result['sent'] += float(line.rsplit(' ', 1)[1])
        if line.startswith('alertmanager_notifications_failed_total{'):
            result['failed'] += float(line.rsplit(' ', 1)[1])
    return result

def sample():
    result = {'utc': datetime.datetime.now(datetime.timezone.utc).isoformat()}
    queries = {
        'cpu_1m': '100 * rate(servicedesk_system_cpu_usage_seconds_total[1m]) / servicedesk_system_cpu_cpuset_cores',
        'cpu_5m': '100 * rate(servicedesk_system_cpu_usage_seconds_total[5m]) / servicedesk_system_cpu_cpuset_cores',
        'cpu_source': 'servicedesk_system_source_available{source="cpu_usage"}',
        'cpuset_source': 'servicedesk_system_source_available{source="cpu_cpuset"}',
        'database_up': 'servicedesk_database_up',
        'api_up': 'up{job="servicedesk-api"}',
    }
    for name, query in queries.items():
        rows = json.loads(get(PROM + '/api/v1/query?' + urllib.parse.urlencode({'query': query})))['data']['result']
        if len(rows) != 1:
            raise RuntimeError('Missing/ambiguous metric: ' + name)
        value = float(rows[0]['value'][1])
        if not math.isfinite(value):
            raise RuntimeError('Invalid metric: ' + name)
        result[name] = value
    memory = dict(line.split(':', 1) for line in Path('/proc/meminfo').read_text().splitlines())
    result['mem_available_bytes'] = int(memory['MemAvailable'].split()[0]) * 1024
    started = time.monotonic()
    with urllib.request.urlopen('https://156.35.165.37/health', context=CA, timeout=4) as response:
        if response.status != 200 or json.load(response) != {'status': 'ok', 'database': 'ok'}:
            raise RuntimeError('Health failed')
    result['health_seconds'] = time.monotonic() - started
    report['samples'].append(result)
    save()
    for name in ['cpu_source', 'cpuset_source', 'database_up', 'api_up']:
        if result[name] != 1:
            raise RuntimeError('Source/dependency unavailable: ' + name)
    if result['mem_available_bytes'] < 256 * 1024 * 1024:
        raise RuntimeError('Available memory below 256 MiB')
    health_times = sorted(s['health_seconds'] for s in report['samples'])
    if health_times[math.ceil(.95 * len(health_times)) - 1] > 1:
        raise RuntimeError('Health p95 exceeds one second')
    return result

def snapshot():
    ids = cmd('docker', 'compose', 'ps', '-aq').splitlines()
    data = json.loads(cmd('docker', 'inspect', *ids))
    return {c['Name']: {'id': c['Id'], 'started': c['State']['StartedAt'], 'health': c['State'].get('Health', {}).get('Status')} for c in data}

def fingerprint():
    sql = "SELECT 'users',md5(coalesce(jsonb_agg(to_jsonb(t) ORDER BY id)::text,'')) FROM users t UNION ALL SELECT 'incidents',md5(coalesce(jsonb_agg(to_jsonb(t) ORDER BY id)::text,'')) FROM incidents t UNION ALL SELECT 'comments',md5(coalesce(jsonb_agg(to_jsonb(t) ORDER BY id)::text,'')) FROM comments t;"
    return cmd('docker', 'compose', 'exec', '-T', 'db', 'psql', '-X', '-U', 'servicedesk_app', '-d', 'servicedesk', '-At', '-c', sql)

# The child supervisor and host watchdog both stop at the authorized deadline.
WORKER = '''import multiprocessing as mp, os, time

def burn():
    os.nice(19)
    end = time.monotonic() + 660
    x = 1
    while time.monotonic() < end:
        for _ in range(10000):
            x = (x * 1664525 + 1013904223) % 4294967296

children = [mp.Process(target=burn) for _ in range(2)]
try:
    for child in children: child.start()
    end = time.monotonic() + 660
    while time.monotonic() < end and any(p.is_alive() for p in children): time.sleep(.5)
finally:
    for child in children:
        if child.is_alive(): child.terminate()
    for child in children: child.join(2)
'''

created = False
watchdog = None
report['sha'] = cmd('git', 'rev-parse', 'HEAD')
try:
    report['before'] = snapshot()
    if len(report['before']) != 7 or not all(c['health'] == 'healthy' for c in report['before'].values()):
        raise RuntimeError('Services not all healthy')
    if alerts():
        raise RuntimeError('Preexisting alerts; do not conflate incidents')
    preflight = sample()
    if preflight['cpu_1m'] >= 90:
        raise RuntimeError('CPU already above 90 percent before stress')
    report['fingerprint_before'] = fingerprint()
    report['notifications_before'] = notifications()
    image = cmd('docker', 'image', 'inspect', 'ingser-api', '--format', '{{.Id}}')
    report['stress_image'] = image
    cmd('docker', 'create', '--name', NAME, '--network', 'none', '--read-only', '--cap-drop', 'ALL', '--security-opt', 'no-new-privileges:true', '--cpus', '0.5', '--cpu-shares', '2', '--memory', '64m', '--memory-swap', '64m', '--pids-limit', '16', '--user', '1001:1001', '--restart', 'no', '--entrypoint', '/usr/local/bin/python', image, '-c', WORKER)
    created = True
    watchdog_code = 'import subprocess,time; time.sleep(660); subprocess.run(["docker","stop","--time","2",' + repr(NAME) + '],timeout=15,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)'
    watchdog = subprocess.Popen([sys.executable, '-c', watchdog_code], cwd=ROOT, start_new_session=True, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    report['watchdog_pid'] = watchdog.pid
    event('stress_start_requested', cpu_limit=1.9, initial_cpu_quota=0.5, target_percent=93, workers=2, memory_limit_mib=64)
    started = time.monotonic()
    cmd('docker', 'start', NAME)
    deadline = started + 660
    high_since = None
    last_state = None
    next_progress = started
    quota = 0.5
    def root_cpu_seconds():
        fields = dict(line.split() for line in Path('/sys/fs/cgroup/cpu.stat').read_text().splitlines())
        return int(fields['usage_usec']) / 1000000
    previous_usage = root_cpu_seconds()
    previous_time = time.monotonic()
    cores = len(__import__('os').sched_getaffinity(0))
    while time.monotonic() < deadline:
        current = sample()
        now = time.monotonic()
        usage = root_cpu_seconds()
        fast_cpu = 100 * (usage - previous_usage) / ((now - previous_time) * cores)
        previous_usage, previous_time = usage, now
        # Same root cgroup as exported metric, but short delta avoids a one-minute control lag.
        if now - started > 4:
            quota = round(max(0.1, min(1.9, quota + max(-0.25, min(0.15, (93 - fast_cpu) * cores / 100 * 0.65)))), 3)
            if current['cpu_1m'] > 97:
                quota = max(0.1, round(quota - 0.15, 3))
            cmd('docker', 'update', '--cpus', str(quota), NAME)
        current['cpu_short_interval_percent'] = fast_cpu
        current['stress_quota_cores'] = quota
        if current['cpu_1m'] > 98:
            high_since = high_since or now
            if now - high_since >= 30:
                raise RuntimeError('CPU1m exceeds 98 percent for 30 seconds')
        else:
            high_since = None
        current_alerts = cpu_alerts()
        state = current_alerts[0]['state'] if current_alerts else 'inactive'
        if state != last_state:
            event('prometheus_state', state=state)
            last_state = state
        if now >= next_progress:
            print(json.dumps({'progress': 'stress', **current}), flush=True)
            next_progress = now + 30
        if state == 'firing':
            am_alerts = json.loads(get(AM + '/api/v2/alerts'))
            counters = notifications()
            if any(a['labels'].get('alertname') == 'ServiceDeskHighCPU' for a in am_alerts) and counters['sent'] >= report['notifications_before']['sent'] + 1 and counters['failed'] == report['notifications_before']['failed']:
                report['firing_verified'] = True
                event('cpu_alert_delivery_observed', counters=counters)
                break
        if cmd('docker', 'inspect', '--format', '{{.State.Running}}', NAME) != 'true':
            raise RuntimeError('Stress process exited early')
        time.sleep(min(5, max(0, deadline - time.monotonic())))
    if not report.get('firing_verified'):
        report['outcome'] = 'threshold_not_demonstrated_within_limits'
except Exception as exc:
    report['outcome'] = 'aborted'
    report['reason'] = str(exc)
    event('aborted', reason=str(exc))
finally:
    if created:
        event('stress_stop_requested')
        try:
            cmd('docker', 'stop', '--time', '2', NAME)
            report['stress_elapsed_seconds'] = time.monotonic() - started
            cmd('docker', 'rm', NAME)
            report['stress_removed'] = True
            # Cancel only this watchdog after independently verifying container removal.
            if watchdog and watchdog.poll() is None:
                watchdog.terminate()
                watchdog.wait(timeout=5)
            event('stress_removed')
        except Exception as exc:
            event('cleanup_error', reason=str(exc))
    save()

if report.get('firing_verified'):
    try:
        deadline = time.monotonic() + 360
        while time.monotonic() < deadline:
            sample()
            counters = notifications()
            if not cpu_alerts() and counters['sent'] >= report['notifications_before']['sent'] + 2 and counters['failed'] == report['notifications_before']['failed']:
                report['recovery_verified'] = True
                report['outcome'] = 'passed'
                event('cpu_recovery_delivery_observed', counters=counters)
                break
            time.sleep(5)
        if not report.get('recovery_verified'):
            report['outcome'] = 'recovery_not_verified_within_window'
    except Exception as exc:
        report['outcome'] = 'postflight_error'
        report['reason'] = str(exc)

try:
    report['after'] = snapshot()
    report['fingerprint_after'] = fingerprint()
    report['preserved_data_and_services'] = report.get('fingerprint_before') == report['fingerprint_after'] and report.get('before') == report['after']
    report['postflight'] = sample()
except Exception as exc:
    report['postflight_error'] = str(exc)
event('finished', outcome=report.get('outcome'), preserved=report.get('preserved_data_and_services'), removed=report.get('stress_removed'))
raise SystemExit(0 if report.get('outcome') == 'passed' else 1)
