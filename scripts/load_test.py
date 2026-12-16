import argparse
import asyncio
from datetime import datetime, timezone
import json
import math
from pathlib import Path
import ssl
import subprocess
import time
import urllib.parse
import urllib.request
import httpx

ROOT=Path(__file__).resolve().parents[1]
parser=argparse.ArgumentParser(description='Carga HTTPS de solo lectura: ejecutar solo con autorización de ventana y destino.')
parser.add_argument('--base-url', required=True)
parser.add_argument('--output', type=Path, required=True, help='Directorio nuevo para no sobrescribir evidencias anteriores')
args=parser.parse_args()
OUT=args.output.resolve()
if OUT.exists():
    parser.error('El directorio de salida ya existe; elige uno nuevo')
OUT.mkdir(parents=True,exist_ok=True)
BASE=args.base_url.rstrip('/')
if not BASE.startswith('https://'):
    parser.error('Se requiere HTTPS')
CA=ssl.create_default_context(cafile=str(ROOT/'secrets/tls/servicedesk.crt'))
CPU='100 * rate(servicedesk_system_cpu_usage_seconds_total[1m]) / servicedesk_system_cpu_cpuset_cores'
QUERIES={'cpu_percent':CPU,'cpu_source':'servicedesk_system_source_available{source="cpu_usage"}','cpuset_source':'servicedesk_system_source_available{source="cpu_cpuset"}','cpuset':'servicedesk_system_cpu_cpuset_cores','memory_current':'servicedesk_system_memory_current_bytes','memory_available':'servicedesk_system_memory_available_bytes','memory_total':'servicedesk_system_memory_total_bytes','api_up':'up{job="servicedesk-api"}','db_up':'servicedesk_database_up'}

def cmd(args):
    return subprocess.check_output(args,cwd=ROOT,text=True,timeout=15).strip()
container=cmd(['docker','compose','ps','-q','prometheus'])
ip=cmd(['docker','inspect','--format','{{range .NetworkSettings.Networks}}{{.IPAddress}}{{end}}',container])
PROM='http://'+ip+':9090'
report={'start_utc':datetime.now(timezone.utc).isoformat(),'git_sha':cmd(['git','rev-parse','HEAD']),'branch':cmd(['git','branch','--show-current']),'target':BASE+'/api/incidents?limit=20','limits':{'rates':[5,10,20],'seconds_per_stage':30,'pause_seconds':15,'concurrency':4,'cpu_percent':70,'p95_seconds':1},'samples':[],'stages':[],'aborted':False}
def sample():
    values={'utc':datetime.now(timezone.utc).isoformat()}
    for name,query in QUERIES.items():
        with urllib.request.urlopen(PROM+'/api/v1/query?'+urllib.parse.urlencode({'query':query}),timeout=5) as r:
            data=json.load(r)
        assert data['status']=='success'
        series=data['data']['result']
        values[name]=float(series[0]['value'][1]) if len(series)==1 else None
    report['samples'].append(values)
    return values

def validate(values):
    for name in ['cpu_percent','cpu_source','cpuset_source','cpuset','api_up','db_up']:
        if values[name] is None or not math.isfinite(values[name]):
            raise RuntimeError('Missing or invalid metric: '+name)
    for name in ['cpu_source','cpuset_source','api_up','db_up']:
        if values[name]!=1: raise RuntimeError('Unhealthy source/dependency: '+name)
    if values['cpu_percent']>70: raise RuntimeError('CPU exceeds 70 percent: '+str(values['cpu_percent']))

def percentile(values,p):
    if not values:return None
    ordered=sorted(values)
    return ordered[max(0,math.ceil(p*len(ordered))-1)]

async def main():
    active=set()
    try:
        pre=await asyncio.to_thread(sample)
        validate(pre)
        async with httpx.AsyncClient(verify=CA,timeout=5,limits=httpx.Limits(max_connections=4),follow_redirects=False,trust_env=False) as client:
            health=await client.get(BASE+'/health')
            assert health.status_code==200 and health.json()=={'status':'ok','database':'ok'}
            for index,rate in enumerate([5,10,20]):
                stage={'target_rps':rate,'scheduled':0,'completed':0,'skipped_concurrency':0,'errors':[],'latencies':[],'start_utc':datetime.now(timezone.utc).isoformat()}
                report['stages'].append(stage)
                async def hit():
                    start=time.perf_counter()
                    try:
                        response=await client.get(report['target'])
                        elapsed=time.perf_counter()-start
                        stage['latencies'].append(elapsed)
                        if response.status_code!=200:
                            stage['errors'].append('HTTP '+str(response.status_code))
                        else:stage['completed']+=1
                    except Exception as exc:
                        stage['errors'].append(type(exc).__name__)
                start=time.monotonic()
                next_monitor=start+5
                for tick in range(rate*30):
                    await asyncio.sleep(max(0,start+tick/rate-time.monotonic()))
                    if stage['errors']:raise RuntimeError('Request error')
                    if stage['latencies'] and percentile(stage['latencies'],.95)>1:raise RuntimeError('p95 exceeds 1 second')
                    if time.monotonic()>=next_monitor:
                        validate(await asyncio.to_thread(sample))
                        h=await client.get(BASE+'/health')
                        if h.status_code!=200:raise RuntimeError('Health failure')
                        next_monitor=time.monotonic()+5
                    stage['scheduled']+=1
                    if len(active)>=4:
                        stage['skipped_concurrency']+=1
                    else:
                        task=asyncio.create_task(hit())
                        active.add(task)
                        task.add_done_callback(active.discard)
                if active:await asyncio.gather(*list(active))
                await asyncio.sleep(max(0,start+30-time.monotonic()))
                stage['elapsed_seconds']=time.monotonic()-start
                stage['completed_rps']=stage['completed']/stage['elapsed_seconds']
                for label,p in [('p50_seconds',.50),('p95_seconds',.95),('p99_seconds',.99)]:stage[label]=percentile(stage['latencies'],p)
                if stage['errors'] or stage['p95_seconds'] is None or stage['p95_seconds']>1:raise RuntimeError('Stage failed')
                validate(await asyncio.to_thread(sample))
                print(json.dumps({k:v for k,v in stage.items() if k!='latencies'}),flush=True)
                if index<2:await asyncio.sleep(15)
    except Exception as exc:
        report['aborted']=True
        report['reason']=str(exc)
        print('ABORTED',str(exc),flush=True)
    finally:
        if active:await asyncio.gather(*list(active),return_exceptions=True)
        try:report['postflight']=await asyncio.to_thread(sample)
        except Exception as exc:report['postflight_error']=type(exc).__name__
        report['end_utc']=datetime.now(timezone.utc).isoformat()
        (OUT/'result.json').write_text(json.dumps(report,indent=2)+'\n')
        print('RESULT',OUT/'result.json',flush=True)
        print('ABORTED',report['aborted'],flush=True)

asyncio.run(main())
