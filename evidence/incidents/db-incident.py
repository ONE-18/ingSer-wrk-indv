import datetime
import json
from pathlib import Path
import ssl
import subprocess
import time
import urllib.error
import urllib.request

ROOT=Path(__file__).resolve().parents[2]
OUT=Path(__file__).with_suffix('.json')
report={'scenario':'PostgreSQL stop while API stays running','events':[]}
def event(name,**values):
    row={'event':name,'utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),**values}
    report['events'].append(row)
    OUT.write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps(row),flush=True)
def cmd(*args):return subprocess.check_output(args,cwd=ROOT,text=True,timeout=20).strip()
def ip(service):
    return cmd('docker','inspect','--format','{{range .NetworkSettings.Networks}}{{.IPAddress}}{{end}}',cmd('docker','compose','ps','-q',service))
def get(url):
    with urllib.request.urlopen(url,timeout=4) as r:return r.read().decode()
prom='http://'+ip('prometheus')+':9090'
am='http://'+ip('alertmanager')+':9093'
ca=ssl.create_default_context(cafile=str(ROOT/'secrets/tls/servicedesk.crt'))
def health():
    try:
        with urllib.request.urlopen('https://156.35.165.37/health',context=ca,timeout=4) as r:return r.status,json.load(r)
    except urllib.error.HTTPError as exc:return exc.code,json.load(exc)
def alerts():return [a for a in json.loads(get(prom+'/api/v1/alerts'))['data']['alerts'] if a['labels'].get('alertname')=='ServiceDeskDatabaseDown']
def counters():
    values={'sent':0,'failed':0}
    for line in get(am+'/metrics').splitlines():
        if 'integration="telegram"' not in line:continue
        if line.startswith('alertmanager_notifications_total{'):values['sent']+=float(line.rsplit(' ',1)[1])
        if line.startswith('alertmanager_notifications_failed_total{'):values['failed']+=float(line.rsplit(' ',1)[1])
    return values
def snapshot():
    data=json.loads(cmd('docker','inspect',*cmd('docker','compose','ps','-aq').splitlines()))
    return {c['Name']:{'id':c['Id'],'started':c['State']['StartedAt'],'health':c['State'].get('Health',{}).get('Status')} for c in data}
def fingerprint():
    sql="SELECT 'users',md5(coalesce(jsonb_agg(to_jsonb(t) ORDER BY id)::text,'')) FROM users t UNION ALL SELECT 'incidents',md5(coalesce(jsonb_agg(to_jsonb(t) ORDER BY id)::text,'')) FROM incidents t UNION ALL SELECT 'comments',md5(coalesce(jsonb_agg(to_jsonb(t) ORDER BY id)::text,'')) FROM comments t;"
    return cmd('docker','compose','exec','-T','db','psql','-X','-U','servicedesk_app','-d','servicedesk','-At','-c',sql)
report['sha']=cmd('git','rev-parse','HEAD')
report['before']=snapshot()
assert len(report['before'])==7 and all(v['health']=='healthy' for v in report['before'].values())
assert health()==(200,{'status':'ok','database':'ok'}) and not alerts()
rules=json.loads(get(prom+'/api/v1/rules'))
assert any(r.get('name')=='ServiceDeskDatabaseDown' for g in rules['data']['groups'] for r in g['rules'])
report['fingerprint_before']=fingerprint()
report['notifications_before']=counters()
# Recovery runs on host and survives SSH hangup; only targets the existing DB.
watchdog=subprocess.Popen(['sh','-c','sleep 75; docker start ingser-db-1'],cwd=ROOT,start_new_session=True,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,stdin=subprocess.DEVNULL)
report['watchdog_pid']=watchdog.pid
start=time.monotonic()
try:
    event('db_stop_requested')
    cmd('docker','compose','stop','--timeout','10','db')
    event('db_stopped')
    status,body=health()
    assert status==503 and body=={'status':'error','database':'unavailable'}
    event('health_503_verified')
    deadline=start+70
    last=None
    while time.monotonic()<deadline:
        current=alerts()
        state=current[0]['state'] if current else 'inactive'
        if state!=last:event('prometheus_state',state=state);last=state
        now=counters()
        if state=='firing' and now['sent']>=report['notifications_before']['sent']+1 and now['failed']==report['notifications_before']['failed']:
            received=json.loads(get(am+'/api/v2/alerts'))
            if any(a['labels'].get('alertname')=='ServiceDeskDatabaseDown' for a in received):
                report['firing_verified']=True
                event('telegram_alert_observed',counters=now)
                break
        time.sleep(3)
finally:
    event('db_recovery_requested')
    cmd('docker','start','ingser-db-1')
    report['stop_to_start_seconds']=time.monotonic()-start
    event('db_start_issued')

try:
    deadline=time.monotonic()+160
    while time.monotonic()<deadline:
        try:
            now=counters()
            if health()==(200,{'status':'ok','database':'ok'}) and not alerts() and now['sent']>=report['notifications_before']['sent']+2 and now['failed']==report['notifications_before']['failed']:
                report['recovery_verified']=True
                event('https_and_telegram_recovery_observed',counters=now)
                break
        except Exception:pass
        time.sleep(5)
    # Let the bounded independent watchdog finish before final state evidence.
    watchdog.wait(timeout=85)
    report['after']=snapshot()
    report['fingerprint_after']=fingerprint()
    assert report['fingerprint_before']==report['fingerprint_after']
    assert all(v['health']=='healthy' for v in report['after'].values())
    assert all(report['before'][n]['id']==v['id'] and (n=='/ingser-db-1' or report['before'][n]['started']==v['started']) for n,v in report['after'].items())
    assert report.get('firing_verified') and report.get('recovery_verified')
    report['preserved_data_and_other_services']=True
    event('scenario_passed')
finally:
    OUT.write_text(json.dumps(report,indent=2)+'\n')
