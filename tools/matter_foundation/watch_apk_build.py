#!/usr/bin/env python3
"""Watch only one explicitly selected Gradle daemon and its children on the phone."""
from pathlib import Path
import json, os, signal, subprocess, sys, time, shutil

root=Path(__file__).resolve().parents[2]
target=int(sys.argv[1]);command=Path('/proc',str(target),'cmdline').read_bytes()
if b'org.gradle.launcher.daemon.bootstrap.GradleDaemon' not in command:
    raise SystemExit('NOT_THE_SELECTED_GRADLE_DAEMON')
out=Path(sys.argv[2]) if len(sys.argv)>2 else root/'_work/matter_foundation_20261106/apk_guard.json'
receipt={'owner':'MATTER_APK_BUILD_GUARD','pid':target,'stage':'WATCHING',
    'max_rss_bytes':0,'thermal_pauses':0,'rss_limit_bytes':900*1024**2,
    'reserve_bytes':768*1024**2,'pause_c':45,'resume_c':41}
paused=set();next_temperature=0
def processes():
    records={}
    for path in Path('/proc').iterdir():
        if not path.name.isdecimal():continue
        try:
            fields={s.split(':',1)[0]:s.split(':',1)[1].strip() for s in (path/'status').read_text().splitlines() if ':' in s}
            records[int(path.name)]=(int(fields['PPid']),int(fields.get('VmRSS','0 kB').split()[0])*1024)
        except (OSError,ValueError,KeyError):pass
    selected={target} if target in records else set()
    while True:
        added={pid for pid,(parent,rss) in records.items() if parent in selected}-selected
        if not added:break
        selected.update(added)
    return selected,sum(records[pid][1] for pid in selected)
def send(pids,sig):
    for pid in pids:
        try:os.kill(pid,sig)
        except ProcessLookupError:pass
try:
    while True:
        pids,rss=processes()
        if not pids:receipt['stage']='PROCESS_FINISHED';break
        receipt['max_rss_bytes']=max(receipt['max_rss_bytes'],rss)
        available=next(int(row.split()[1])*1024 for row in Path('/proc/meminfo').read_text().splitlines() if row.startswith('MemAvailable:'))
        receipt['available_bytes']=available
        receipt['disk_free_bytes']=shutil.disk_usage(root).free
        if receipt['disk_free_bytes']<256*1024**2:
            send(paused,signal.SIGCONT);paused.clear();send(pids,signal.SIGTERM)
            receipt.update(stage='DISK_STOP',reason='KEEP_256_MIB_RESERVE');break
        if rss>receipt['rss_limit_bytes'] or available<receipt['reserve_bytes']:
            send(paused,signal.SIGCONT);paused.clear();send(pids,signal.SIGTERM)
            receipt.update(stage='MEMORY_STOP',reason='RSS_OR_RESERVE');break
        if time.monotonic()>=next_temperature:
            try:temperature=float(json.loads(subprocess.check_output(['termux-battery-status'],text=True,timeout=10))['temperature'])
            except Exception:temperature=None
            receipt['temperature_c']=temperature;next_temperature=time.monotonic()+20
            if temperature is None or temperature>=45:
                if not paused:receipt['thermal_pauses']+=1
                paused.update(pids);send(paused,signal.SIGSTOP);receipt['stage']='THERMAL_PAUSED'
            elif temperature<=41 and paused:
                send(paused,signal.SIGCONT);paused.clear();receipt['stage']='WATCHING'
        receipt['last_update_epoch']=time.time();out.write_text(json.dumps(receipt,indent=2)+'\n')
        time.sleep(2)
finally:
    send(paused,signal.SIGCONT)
    out.write_text(json.dumps(receipt,indent=2)+'\n')
print(json.dumps(receipt))
