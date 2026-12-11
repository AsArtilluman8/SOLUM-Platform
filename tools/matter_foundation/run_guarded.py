#!/usr/bin/env python3
"""One isolated serial native job with bounded RSS, reserve and thermal pause/resume."""
from pathlib import Path
import json, os, signal, subprocess, sys, time
root=Path(__file__).resolve().parents[2]
out=root/'_work/matter_foundation_20261106/filament_bundle'
out.mkdir(parents=True,exist_ok=True)
log=out/'build.log'
def temperature():
    try:return float(json.loads(subprocess.check_output(['termux-battery-status'],text=True,timeout=8))['temperature'])
    except Exception:return None
def available():
    for line in Path('/proc/meminfo').read_text().splitlines():
        if line.startswith('MemAvailable:'):return int(line.split()[1])*1024
    return 0
def group_rss(group):
    rss=0
    for p in Path('/proc').iterdir():
        if not p.name.isdecimal():continue
        try:
            if os.getpgid(int(p.name))!=group:continue
            for line in (p/'status').read_text().splitlines():
                if line.startswith('VmRSS:'):rss+=int(line.split()[1])*1024;break
        except (OSError,ValueError):pass
    return rss
receipt={'owner':'FILAMENT_BUNDLE_GUARD','stage':'STARTED','max_rss_bytes':0,'thermal_pauses':0,
    'rss_limit_bytes':850*1024*1024,'reserve_stop_bytes':768*1024*1024,'temperature_pause_c':45,
    'command':['python','tools/matter_foundation/filament_bundle.py','--build']}
if available()<1024**3:raise SystemExit('PHONE_MEMORY_PREFLIGHT_REFUSED')
t=temperature()
if t is None or t>=45:raise SystemExit('PHONE_THERMAL_PREFLIGHT_REFUSED')
receipt['temperature_before_c']=t
with log.open('w') as stream:
    process=subprocess.Popen(receipt['command'],cwd=root,stdout=stream,stderr=subprocess.STDOUT,start_new_session=True)
    receipt['pid']=process.pid;receipt['pgid']=process.pid
    last_temp=time.monotonic();paused=False
    try:
        while process.poll() is None:
            rss=group_rss(process.pid);receipt['max_rss_bytes']=max(rss,receipt['max_rss_bytes'])
            if rss>receipt['rss_limit_bytes'] or available()<receipt['reserve_stop_bytes']:
                receipt.update(stage='PHONE_MEMORY_STOP',reason='RSS_OR_AVAILABLE_RESERVE');os.killpg(process.pid,signal.SIGTERM);break
            if time.monotonic()-last_temp>20:
                t=temperature();receipt['temperature_latest_c']=t;last_temp=time.monotonic()
                if (t is None or t>=45) and not paused:
                    os.killpg(process.pid,signal.SIGSTOP);paused=True;receipt['thermal_pauses']+=1;receipt['stage']='THERMAL_PAUSED'
                elif t is not None and t<=41 and paused:
                    os.killpg(process.pid,signal.SIGCONT);paused=False;receipt['stage']='RUNNING'
            receipt['last_update_epoch']=time.time()
            (out/'guard.json').write_text(json.dumps(receipt,indent=2)+'\n')
            time.sleep(2)
        if paused:
            try:os.killpg(process.pid,signal.SIGCONT)
            except ProcessLookupError:pass
        code=process.wait(timeout=15)
        if receipt['stage'] not in ('PHONE_MEMORY_STOP',):receipt['stage']='PASS' if code==0 else 'FAILED'
        receipt['exit_code']=code
    finally:
        if process.poll() is None:
            os.killpg(process.pid,signal.SIGCONT);os.killpg(process.pid,signal.SIGTERM)
        (out/'guard.json').write_text(json.dumps(receipt,indent=2)+'\n')
print(json.dumps(receipt))
raise SystemExit(receipt.get('exit_code',1))
