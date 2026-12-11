"""One bounded device viewport per MCP stdio session, using Filament/Vulkan."""
import atexit
import fcntl
import hashlib
import json
import math
import os
from pathlib import Path
import re
import selectors
import struct
import subprocess
import sys
import tempfile
import time
import uuid

if __package__:
    from . import anvil_tools
else:
    import anvil_tools

ROOT=anvil_tools.ROOT
sys.path.insert(0,str(ROOT/'tools/ui_qt_probe'))
sys.path.insert(0,str(ROOT/'tools/creator_core'))
from blockout_review import pack
from render_anvil_stills import APK, LIB, thermal_admission

WORK=ROOT/'_work/creator_core_checks/anvil_preview'
SOURCE=ROOT/'tools/creator_core/AnvilLiveViewport.java'
SDK=ROOT.parent/'android-sdk'
BUNDLE=ROOT/'_work/matter_foundation_20261106/filament_bundle'
FILAMENT=BUNDLE/'package/classes.jar'
GLTF=BUNDLE/'device/gltfio_classes.jar'
ANDROID=SDK/'platforms/android-34/android.jar'
D8=SDK/'build-tools/35.0.0/d8'
ACK=re.compile(rb'ANVIL_PREVIEW_OK (\d+) (\d+) (\d+) (\d+)')
STATE=None


def sha(blob):
    return hashlib.sha256(blob).hexdigest()


def get(key):
    if STATE is None or key!=STATE.key:
        raise ValueError('ANVIL_PREVIEW_SESSION_MISSING')
    if STATE.process.poll() is not None:
        close()
        raise ValueError('ANVIL_PREVIEW_SESSION_EXITED')
    return STATE


def build():
    overlay=WORK/'viewport.zip'
    stamp=WORK/'viewport.json'
    inputs=(SOURCE,FILAMENT,GLTF,ANDROID,D8)
    if not all(p.is_file() for p in inputs) or not APK.is_file():
        raise ValueError('ANVIL_PREVIEW_EXISTING_SDK_OR_APK_MISSING')
    identity=sha(''.join(sha(p.read_bytes()) for p in inputs).encode())
    if overlay.is_file() and stamp.is_file() and json.loads(stamp.read_text())==[identity,sha(overlay.read_bytes())]:
        return overlay
    thermal_admission(WORK)
    with tempfile.TemporaryDirectory(dir=WORK,prefix='build-') as path:
        p=Path(path); classes=p/'classes'; classes.mkdir()
        for tag,cmd in (
            ('JAVAC',['javac','-J-Xmx128m','--release','8','-proc:none','-cp',
                       os.pathsep.join(map(str,(ANDROID,FILAMENT,GLTF))),'-d',classes,SOURCE]),
            ('JAR',['jar','cf',p/'viewport.jar','-C',classes,'.']),
            ('D8',[D8,'-JXmx128m','-JXX:ActiveProcessorCount=1','--release','--min-api','26',
                '--lib',ANDROID,'--classpath',FILAMENT,'--classpath',GLTF,'--output',p/'viewport.zip',p/'viewport.jar']),
        ):
            proc=subprocess.run(list(map(str,cmd)),capture_output=True,timeout=45)
            if proc.returncode:
                (WORK/'compile_error.txt').write_bytes(proc.stderr[-12000:])
                raise ValueError('ANVIL_PREVIEW_'+tag+'_FAILED')
        os.replace(p/'viewport.zip',overlay)
    anvil_tools.put_json(stamp,[identity,sha(overlay.read_bytes())])
    return overlay


def native(name,**params):
    r=anvil_tools.call(name,dict(params,dry_run=False))
    if not r['ok']:
        raise ValueError(r['errors'][0])
    return r['result']


def bounded_number(x,minimum,maximum):
    return type(x) in (int,float) and minimum<=x<=maximum


def preview_style(camera,palette):
    if set(camera)!={'yaw','elevation','target','distance'} or not (
        bounded_number(camera['yaw'],-360.,360.) and bounded_number(camera['elevation'],-80.,80.) and
        bounded_number(camera['distance'],.1,200.) and len(camera['target'])==3 and
        all(bounded_number(x,-1e4,1e4) for x in camera['target'])):
        raise ValueError('ANVIL_PREVIEW_CAMERA')
    if len(palette)>64 or any(not re.fullmatch(r'entity:[0-9a-f-]{36}',key) or
        len(value) not in (5,6) or not all(bounded_number(x,0.,1.) for x in value) for key,value in palette.items()):
        raise ValueError('ANVIL_PREVIEW_PALETTE')
    return (math.radians(camera['yaw']),camera['target'],camera['distance'],
            math.radians(camera['elevation']),{k:tuple(v) for k,v in palette.items()})


class Session:
    def __init__(self,document,camera,palette):
        self.key=uuid.uuid4().hex
        self.doc=document
        self.style=preview_style(camera,palette)
        self.process=None
        self.tmp=None
        self.started=time.monotonic()
        self.seq=0
        self.buffer=b''
        WORK.mkdir(parents=True,exist_ok=True)
        self.lock=(WORK/'viewport.lock').open('a')
        try:
            fcntl.flock(self.lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
            thermal_admission(WORK)
            overlay=build()
            self.geo=native('anvil.inspect',document=document)['geometry']
            self.tmp=tempfile.TemporaryDirectory(dir=WORK,prefix='session-')
            self.path=Path(self.tmp.name)
            self.write_glb('base.glb',self.geo)
            env=dict(os.environ,CLASSPATH=f'{overlay}:{APK}',LD_LIBRARY_PATH=f'{LIB}:/system/lib64:/vendor/lib64')
            self.process=subprocess.Popen(['/system/bin/app_process','-Xmx128m','/system/bin',
                 'com.solum.engine.creator.AnvilLiveViewport',str(self.path)],env=env,
                 stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
        except BaseException:
            self.close()
            raise

    def close(self):
        if self.process is not None:
            try:
                if self.process.poll() is None:
                    self.process.stdin.write(b'CLOSE\n');self.process.stdin.flush()
                    self.process.wait(timeout=5)
            except (OSError,subprocess.TimeoutExpired):
                if self.process.poll() is None:
                    self.process.terminate()
                    try:
                        self.process.wait(timeout=2)
                    except subprocess.TimeoutExpired:
                        self.process.kill();self.process.wait(timeout=2)
            finally:
                self.process.stdin.close();self.process.stdout.close()
        if self.tmp is not None:
            self.tmp.cleanup()
        self.lock.close()

    def write_glb(self,name,geometry):
        angle,target,distance,elev,palette=self.style
        blob,_=pack(geometry,angle,target,distance,palette,smooth=True,elevation=elev)
        if not 0<len(blob)<8*2**20:
            raise ValueError('ANVIL_PREVIEW_GLB_BUDGET')
        (self.path/name).write_bytes(blob)

    def exchange(self,message,count,want):
        if self.seq>=12:
            raise ValueError('ANVIL_PREVIEW_FRAME_LIMIT')
        guard=thermal_admission(self.path)
        clock=time.monotonic()
        self.process.stdin.write((message+'\n').encode('ascii'));self.process.stdin.flush()
        fd=self.process.stdout.fileno()
        with selectors.DefaultSelector() as selector:
            selector.register(fd,selectors.EVENT_READ)
            while True:
                while b'\n' in self.buffer:
                    line,_,self.buffer=self.buffer.partition(b'\n')
                    match=ACK.fullmatch(line.strip())
                    if match:
                        a=tuple(map(int,match.groups()))
                        if a[:3]!=(self.seq,count,want):
                            raise ValueError('ANVIL_PREVIEW_FRAME_COHORT')
                        png=self.path/'pending.png';raw=png.read_bytes()
                        if raw[:8]!=b'\x89PNG\r\n\x1a\n' or struct.unpack('>II',raw[16:24])!=(1280,720):
                            raise ValueError('ANVIL_PREVIEW_PNG_SHAPE')
                        path=self.path/'current.png';os.replace(png,path)
                        self.seq+=1
                        return dict(frame_path=str(path),frame_sha256=sha(raw),worker_pid=self.process.pid,
                                    backend='VULKAN',frame_index=a[0],loaded_renderables=count,
                                    retained_renderables=want-count,total_renderables=want,
                                    device_readback_ms=a[3],command_ms=round(1000*(time.monotonic()-clock)),guard=guard)
                    if b'ANVIL_PREVIEW_' in line:
                        reason=re.search(rb'ANVIL_PREVIEW_[A-Z_]+',line)
                        if reason: raise ValueError(reason[0].decode())
                remaining=18-(time.monotonic()-clock)
                if remaining<=0 or not selector.select(remaining):
                    raise ValueError('ANVIL_PREVIEW_FRAME_TIMEOUT')
                data=os.read(fd,4096)
                if not data or len(self.buffer)+len(data)>16384:
                    raise ValueError('ANVIL_PREVIEW_WORKER_NO_ACK')
                self.buffer+=data

    def apply(self,revision,operations):
        if revision!=self.doc['revision']:
            raise ValueError('SCENE_REVISION_STALE')
        if any(op.get('op')=='erase' for op in operations if isinstance(op,dict)):
            raise ValueError('ANVIL_ERASE_REQUIRES_OFFLINE_APPLY_AND_REOPEN')
        clock=time.monotonic()
        candidate=native('anvil.apply',document=self.doc,expected_revision=revision,operations=operations)['document']
        if candidate['revision']==revision:
            return dict(no_change=True,revision=revision,worker_pid=self.process.pid)
        ids={o['id'] for o in self.doc['entities']}
        candidate_ids={o['id'] for o in candidate['entities']}
        touched={op['prism']['id'] if 'prism' in op else op['entity'] for op in operations}
        geo=native('anvil.inspect',document=candidate)['geometry']
        changed={o['id']:o for o in geo['objects'] if o['id'] in touched}
        if not changed or len(changed)>24:
            raise ValueError('ANVIL_PREVIEW_DELTA_BUDGET')
        upsert=[]
        for i,(key,o) in enumerate(changed.items()):
            name=f'delta_{i}.glb'
            self.write_glb(name,dict(geo,objects=[o]))
            upsert.append(dict(id=key,file=name))
        manifest=self.path/'delta.json'
        manifest.write_text(json.dumps(dict(upsert=upsert,remove=sorted(ids-candidate_ids))),encoding='utf-8')
        result=self.exchange('APPLY',len(changed),len(geo['objects']))
        self.doc,self.geo=candidate,geo
        return dict(result,authoring_ms=round((time.monotonic()-clock)*1000),
                    revision=candidate['revision'],document=candidate,changed_ids=list(changed))


def close():
    global STATE
    value,STATE=STATE,None
    if value is not None:
        value.close()


atexit.register(close)


def call(tool,args):
    global STATE
    dry=args.get('dry_run',True)
    if dry:
        return dict(tool=tool,ok=True,dry_run=True,errors=[],result=dict(executed=False))
    action=tool.split('.')[-1]
    try:
        if action=='open':
            if STATE is not None and STATE.process.poll() is not None: close()
            if STATE is not None: raise ValueError('ANVIL_PREVIEW_ALREADY_OPEN')
            STATE=Session(args['document'],args['camera'],args['palette'])
            try:
                frame=STATE.exchange('OPEN',len(STATE.geo['objects']),len(STATE.geo['objects']))
            except BaseException:
                close();raise
            r=dict(frame,session=STATE.key,revision=STATE.doc['revision'])
        elif action=='apply':
            view=get(args['session'])
            try:
                r=dict(view.apply(args['expected_revision'],args['operations']),session=view.key)
            except (OSError,ValueError) as e:
                # A failure at device publication can leave the GPU ahead of the logical
                # revision. Discard that worker; the caller retains its prior document.
                if str(e).startswith(('ANVIL_PREVIEW_', 'ANVIL_STILL_RESERVE')) or isinstance(e,OSError):
                    close()
                raise
        elif action=='close':
            get(args['session']);close();r=dict(closed=True)
        else:
            raise ValueError('ANVIL_PREVIEW_ACTION')
        return dict(tool=tool,ok=True,dry_run=False,errors=[],result=r)
    except (ValueError,OSError,subprocess.SubprocessError) as e:
        reason=str(e) if isinstance(e,ValueError) and re.fullmatch(r'[A-Z_0-9]+',str(e)) else (
            'ANVIL_PREVIEW_BUSY' if isinstance(e,BlockingIOError) else 'ANVIL_PREVIEW_'+type(e).__name__.upper())
        return dict(tool=tool,ok=False,dry_run=False,errors=[reason],result=dict(receipt=dict(
            OWNER='ANVIL_LIVE_PREVIEW',REASON_CODE=reason,INPUT_STATE=action,EXPECTED='CURRENT_VULKAN_FRAME',
            ACTUAL='NO_NEW_FRAME_PUBLISHED',ACTION_TAKEN='KEEP_CANONICAL_DOCUMENT')))
