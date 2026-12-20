import datetime
import json
import os
from pathlib import Path
import ssl
import subprocess
import sys
import time
import urllib.request

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'evidence/incidents/disk-incident.json'
NAME='ingser-h72-disk'
if OUT.exists():raise SystemExit('Evidence already exists')
report={'events':[], 'samples':[], 'filesystem':'isolated tmpfs 16MiB, not root/data disk'}
def cmd(*a):return subprocess.check_output(a,cwd=ROOT,text=True,timeout=20).strip()
def event(name,**kw):
    row={'event':name,'utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),**kw}
    report['events'].append(row);OUT.write_text(json.dumps(report,indent=2)+'\n');print(json.dumps(row),flush=True)
def get(url):
    with urllib.request.urlopen(url,timeout=5) as r:return r.read().decode()
def snapshot():
    rows=json.loads(cmd('docker','inspect',*cmd('docker','compose','ps','-aq').splitlines()))
    return {r['Name']:{'id':r['Id'],'started':r['State']['StartedAt'],'health':r['State'].get('Health',{}).get('Status')} for r in rows}
def fingerprint():
    sql="SELECT 'users',md5(coalesce(jsonb_agg(to_jsonb(t) ORDER BY id)::text,'')) FROM users t UNION ALL SELECT 'incidents',md5(coalesce(jsonb_agg(to_jsonb(t) ORDER BY id)::text,'')) FROM incidents t UNION ALL SELECT 'comments',md5(coalesce(jsonb_agg(to_jsonb(t) ORDER BY id)::text,'')) FROM comments t;"
    return cmd('docker','compose','exec','-T','db','psql','-X','-U','servicedesk_app','-d','servicedesk','-At','-c',sql)
def container_ip(name):return cmd('docker','inspect','--format','{{range .NetworkSettings.Networks}}{{.IPAddress}}{{end}}',name)
promid=cmd('docker','compose','ps','-q','prometheus')
prom='http://'+container_ip(promid)+':9090'
am='http://'+container_ip(cmd('docker','compose','ps','-q','alertmanager'))+':9093'
def alerts():return json.loads(get(prom+'/api/v1/alerts'))['data']['alerts']
def own_alert():return [a for a in alerts() if a['labels'].get('alertname')=='ServiceDeskFilesystemLowSpace' and a['labels'].get('job')=='servicedesk-disk-exercise']
def counters():
    d={'sent':0,'failed':0}
    for l in get(am+'/metrics').splitlines():
        if 'integration="telegram"' in l:
            if l.startswith('alertmanager_notifications_total{'):d['sent']+=float(l.rsplit(' ',1)[1])
            if l.startswith('alertmanager_notifications_failed_total{'):d['failed']+=float(l.rsplit(' ',1)[1])
    return d
cfg=ROOT/'monitoring/prometheus.yml'
original=cfg.read_bytes()
report['before']=snapshot();assert len(report['before'])==7 and all(v['health']=='healthy' for v in report['before'].values())
assert not alerts(), 'Preexisting alerts'
report['fingerprint_before']=fingerprint();report['notifications_before']=counters()
network=next(iter(json.loads(cmd('docker','inspect',promid))[0]['NetworkSettings']['Networks']))
image=cmd('docker','image','inspect','ingser-api','--format','{{.Id}}')
report['image']=image
created=False;watchdog=None;changed=False
try:
    cmd('docker','create','--name',NAME,'--network',network,'--read-only','--cap-drop','ALL','--security-opt','no-new-privileges:true','--user','1001:1001','--memory','96m','--memory-swap','96m','--cpus','0.25','--pids-limit','16','--tmpfs','/run/system/filesystem:rw,noexec,nosuid,size=16m,uid=1001,gid=1001,mode=0700','-e','SYSTEM_METRICS_DIR=/run/system','-e','PYTHONPATH=/app','-v',str(ROOT/'scripts/disk_probe.py')+':/probe.py:ro','--entrypoint','/app/.venv/bin/python',image,'/probe.py')
    created=True
    # Independent host watchdog: restore exact config and remove only our probe at 240s.
    backup=ROOT/'reports/vm/prometheus-before-disk.yml';backup.write_bytes(original)
    code='import pathlib,time,subprocess;time.sleep(240);p=pathlib.Path('+repr(str(cfg))+');p.write_bytes(pathlib.Path('+repr(str(backup))+').read_bytes());subprocess.run(["docker","kill","--signal","HUP",'+repr(promid)+']);subprocess.run(["docker","rm","-f",'+repr(NAME)+'])'
    watchdog=subprocess.Popen([sys.executable,'-c',code],start_new_session=True,stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    cmd('docker','start',NAME)
    probe='http://'+container_ip(NAME)+':9101/metrics'
    for _ in range(20):
        try:get(probe);break
        except Exception:time.sleep(1)
    def measure():
        metrics={l.split()[0]:float(l.split()[1]) for l in get(probe).splitlines() if l and not l.startswith('#')}
        size=metrics['servicedesk_system_filesystem_size_bytes'];available=metrics['servicedesk_system_filesystem_avail_bytes']
        assert size==16*1024*1024
        row={'utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),'size':size,'available':available,'available_fraction':available/size}
        report['samples'].append(row);return row
    baseline=measure();assert baseline['available_fraction']>.95
    event('isolated_filesystem_verified',**baseline)
    import yaml
    config=yaml.safe_load(original)
    config['scrape_configs'].append({'job_name':'servicedesk-disk-exercise','static_configs':[{'targets':[container_ip(NAME)+':9101']}]})
    cfg.write_text(yaml.safe_dump(config,sort_keys=False));changed=True
    cmd('docker','compose','exec','-T','prometheus','promtool','check','config','/etc/prometheus/prometheus.yml')
    cmd('docker','kill','--signal','HUP',promid)
    time.sleep(17)
    # Validate real target is healthy and scraping the exact isolated capacity before allocation.
    targets=json.loads(get(prom+'/api/v1/targets'))['data']['activeTargets']
    assert any(t['labels'].get('job')=='servicedesk-disk-exercise' and t['health']=='up' for t in targets)
    fill="import os; p='/run/system/filesystem/fill'; s=os.statvfs('/run/system/filesystem'); assert s.f_blocks*s.f_frsize==16777216; f=open(p,'wb'); f.write(b'x'*(15*1024*1024)); f.flush(); os.fsync(f.fileno()); f.close()"
    cmd('docker','exec',NAME,'/app/.venv/bin/python','-c',fill)
    filled=measure();assert .04<filled['available_fraction']<.15
    event('filesystem_occupied',**filled)
    deadline=time.monotonic()+100
    while time.monotonic()<deadline:
        rows=own_alert();c=counters()
        if rows and rows[0]['state']=='firing' and c['sent']>=report['notifications_before']['sent']+1 and c['failed']==report['notifications_before']['failed']:
            report['firing_verified']=True;event('telegram_alert_observed',counters=c);break
        time.sleep(3)
    if not report.get('firing_verified'):raise RuntimeError('Firing/send not observed within window')
    cmd('docker','exec',NAME,'/app/.venv/bin/python','-c',"from pathlib import Path;Path('/run/system/filesystem/fill').unlink()")
    recovered=measure();assert recovered['available_fraction']>.95
    event('occupancy_removed',**recovered)
    deadline=time.monotonic()+90
    while time.monotonic()<deadline:
        c=counters()
        if not own_alert() and c['sent']>=report['notifications_before']['sent']+2 and c['failed']==report['notifications_before']['failed']:
            report['recovery_verified']=True;event('telegram_recovery_observed',counters=c);break
        time.sleep(3)
    assert report.get('recovery_verified')
    report['outcome']='passed'
except Exception as exc:
    report['outcome']='failed';event('failure',reason=str(exc))
finally:
    if changed:
        cfg.write_bytes(original);cmd('docker','kill','--signal','HUP',promid)
        assert cfg.read_bytes()==original
    if created:
        cmd('docker','rm','-f',NAME)
        assert subprocess.run(['docker','inspect',NAME],capture_output=True).returncode!=0
    if watchdog and watchdog.poll() is None:
        watchdog.terminate();watchdog.wait(timeout=5)
    report['cleanup_verified']=True
    report['after']=snapshot();report['fingerprint_after']=fingerprint()
    report['preserved_data_and_services']=report['before']==report['after'] and report['fingerprint_before']==report['fingerprint_after']
    ca=ssl.create_default_context(cafile=str(ROOT/'secrets/tls/servicedesk.crt'))
    with urllib.request.urlopen('https://156.35.165.37/health',context=ca,timeout=5) as r:assert json.load(r)=={'status':'ok','database':'ok'}
    assert report['preserved_data_and_services']
    event('finished',outcome=report['outcome'],cleanup=True,preserved=True)
sys.exit(0 if report['outcome']=='passed' else 1)
