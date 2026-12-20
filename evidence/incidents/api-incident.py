import datetime
import json
from pathlib import Path
import re
import ssl
import subprocess
import time
import urllib.request

ROOT=Path.home()/'ingSer-wrk-indv'
OUT=ROOT/'evidence/h7-2'
OUT.mkdir(parents=True,exist_ok=True)
report={'scenario':'API stop, detection, Telegram alert, restart and recovery','events':[]}
def event(name,**values):
    row={'event':name,'utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),**values}
    report['events'].append(row)
    print(json.dumps(row),flush=True)
def cmd(*args):return subprocess.check_output(args,cwd=ROOT,text=True,timeout=25).strip()
def ip(service):
    cid=cmd('docker','compose','ps','-q',service)
    return cmd('docker','inspect','--format','{{range .NetworkSettings.Networks}}{{.IPAddress}}{{end}}',cid)
def get(url):
    with urllib.request.urlopen(url,timeout=5) as r:return r.read().decode()
prom='http://'+ip('prometheus')+':9090'
am='http://'+ip('alertmanager')+':9093'
def alerts():return json.loads(get(prom+'/api/v1/alerts'))['data']['alerts']
def api_alerts():return [a for a in alerts() if a['labels'].get('alertname')=='ServiceDeskAPIDown']
def counters():
    text=get(am+'/metrics')
    result={'sent':0,'failed':0}
    for line in text.splitlines():
        if 'integration="telegram"' not in line:continue
        if line.startswith('alertmanager_notifications_total{'):result['sent']+=float(line.rsplit(' ',1)[1])
        if line.startswith('alertmanager_notifications_failed_total{'):result['failed']+=float(line.rsplit(' ',1)[1])
    return result
def snapshot():
    ids=cmd('docker','compose','ps','-aq').splitlines()
    data=json.loads(cmd('docker','inspect',*ids))
    return {c['Name']:{'id':c['Id'],'started':c['State']['StartedAt'],'state':c['State']['Status'],'health':c['State'].get('Health',{}).get('Status')} for c in data}
def counts():
    return cmd('docker','compose','exec','-T','db','psql','-X','-U','servicedesk_app','-d','servicedesk','-At','-c','SELECT (SELECT count(*) FROM users),(SELECT count(*) FROM incidents),(SELECT count(*) FROM comments);')
report['sha']=cmd('git','rev-parse','HEAD')
report['before']=snapshot()
assert len(report['before'])==7 and all(v['health']=='healthy' for v in report['before'].values())
assert not api_alerts(), 'API alert already active'
report['counts_before']=counts()
report['notifications_before']=counters()
start=time.monotonic()
stopped=False
try:
    event('stop_requested')
    # Mark before issuing stop so a partial timeout still enters recovery.
    stopped=True
    cmd('docker','compose','stop','--timeout','10','api')
    event('api_stopped')
    deadline=time.monotonic()+130
    firing=False
    last=None
    while time.monotonic()<deadline:
        current=api_alerts()
        state=current[0]['state'] if current else 'inactive'
        if state!=last:event('prometheus_state',state=state);last=state
        if state=='firing':
            firing=True
            active=json.loads(get(am+'/api/v2/alerts'))
            if any(a['labels'].get('alertname')=='ServiceDeskAPIDown' for a in active):
                now=counters()
                if now['sent']>=report['notifications_before']['sent']+1 and now['failed']==report['notifications_before']['failed']:
                    event('alertmanager_telegram_delivery_observed',counters=now)
                    report['firing_verified']=True
                    break
        time.sleep(5)
    if not report.get('firing_verified'):raise RuntimeError('Alert/Telegram delivery not verified before safety deadline')
finally:
    if stopped:
        event('recovery_requested')
        subprocess.run(['docker','compose','start','api'],cwd=ROOT,check=True,timeout=30)
        event('api_start_issued')
    report['outage_window_seconds']=time.monotonic()-start
    (OUT/'api-incident.json').write_text(json.dumps(report,indent=2)+'\n')

try:
    deadline=time.monotonic()+150
    ca=ssl.create_default_context(cafile=str(ROOT/'secrets/tls/servicedesk.crt'))
    while time.monotonic()<deadline:
        try:
            with urllib.request.urlopen('https://156.35.165.37/health',context=ca,timeout=5) as r:
                healthy=json.load(r)=={'status':'ok','database':'ok'}
            current=api_alerts()
            now=counters()
            if healthy and not current and now['sent']>=report['notifications_before']['sent']+2 and now['failed']==report['notifications_before']['failed']:
                report['recovery_verified']=True
                event('https_and_alert_recovery_verified',counters=now)
                break
        except Exception:pass
        time.sleep(5)
    if not report.get('recovery_verified'):raise RuntimeError('Recovery delivery not verified before deadline')
    report['after']=snapshot()
    report['counts_after']=counts()
    assert report['counts_before']==report['counts_after']
    assert all(v['health']=='healthy' for v in report['after'].values())
    assert all(report['before'][name]['id']==value['id'] and (name=='/ingser-api-1' or report['before'][name]['started']==value['started']) for name,value in report['after'].items())
    report['preserved_data_and_other_services']=True
    event('scenario_passed')
finally:
    (OUT/'api-incident.json').write_text(json.dumps(report,indent=2)+'\n')
