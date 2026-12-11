#!/usr/bin/env python3
"""Bounded JSON adapter to the existing Java VFX authoring owner (host tools)."""
import argparse
import base64
import fcntl
import hashlib
import json
import math
import os
import shutil
from pathlib import Path
import subprocess
import sys
import tempfile
import select
import threading
import time

ROOT=Path(__file__).resolve().parents[1]
JAVA=ROOT/'tools/java/com/solum/engine/vfx/SolumVfxAuthoringCli.java'
MAX_INPUT=1024*1024


def host_api_classpath():
    """Trusted local compile/runtime API dependencies, never command JSON paths.

    Typed-stage admission references Filament even in cold authoring. Including
    its API does not load a renderer or create an Android Engine on the host.
    Pin bytes in the same build identity so stale classes cannot mask changes.
    """
    paths=[ROOT/'_work/device_twin_java_prereq/filament/classes.jar',
           ROOT.parent/'android-sdk/platforms/android-34/android.jar']
    if any(not p.is_file()or p.is_symlink()or p.stat().st_size>128*1024*1024 for p in paths):
        raise ValueError('COMMAND_HOST_API_DEPENDENCY_MISSING_OR_UNSAFE')
    return paths


def pairs(items):
    result={}
    for key,value in items:
        if key in result:raise ValueError('COMMAND_DUPLICATE_JSON_KEY')
        result[key]=value
    return result


def encode(value):
    if isinstance(value,list):
        if value and all(isinstance(v,str) for v in value):
            import re
            if len(value)>24 or any(not re.fullmatch(r'[A-Za-z0-9_.-]+',v) for v in value):
                raise ValueError('COMMAND_ID_ARRAY_INVALID')
            value=','.join(value)
        elif not 2<=len(value)<=256 or any(type(v) not in (int,float) or not math.isfinite(v) for v in value):
            raise ValueError('COMMAND_POINT_ARRAY_INVALID')
        else:value=','.join(map(str,value))
    elif type(value) is bool:value='true' if value else 'false'
    elif type(value) in (int,float):
        if not math.isfinite(value):raise ValueError('COMMAND_NUMBER_NONFINITE')
        value=str(value)
    elif not isinstance(value,str):raise ValueError('COMMAND_VALUE_TYPE_UNSUPPORTED')
    if len(value)>8192:raise ValueError('COMMAND_VALUE_BUDGET')
    return base64.b64encode(value.encode('utf-8')).decode('ascii')


def run(project,document,*,native_library=None,native_sha256=None,stage_library=None,stage_sha256=None,consumer_library=None,consumer_sha256=None,compiled_authoring=None,_stream=False):
    # Trusted host configuration, NEVER an executable path from command JSON.
    # Ordinary non-construction authoring does not require loading this library.
    import re
    libraries=[]
    for file,pin,name in ((native_library,native_sha256,'libsolum-vfx-facing.so'),
                          (stage_library,stage_sha256,'libsolum-vfx-stage-compiler.so'),
                          (consumer_library,consumer_sha256,'libfilament-jni.so')):
        if file is None and pin is None:continue
        if file is None or not isinstance(pin,str) or not re.fullmatch('[0-9a-f]{64}',pin):
            raise ValueError('NATIVE_LIBRARY_PIN_REQUIRED')
        file=Path(file)
        if (file.is_symlink() or file.name!=name or not file.is_file()
                or file.stat().st_size>32*1024*1024
                or hashlib.sha256(file.read_bytes()).hexdigest()!=pin):
            raise ValueError('NATIVE_LIBRARY_IDENTITY')
        libraries.append((file.resolve(strict=True),pin))
    if not isinstance(document,dict) or document.get('schema')!='solum.vfx.commands/v1' or set(document)!={'schema','commands'}:
        raise ValueError('COMMAND_SCHEMA_INVALID')
    commands=document['commands']
    if not isinstance(commands,list) or not 1<=len(commands)<=128:
        raise ValueError('COMMAND_BATCH_BUDGET')
    lines=[]
    for command in commands:
        if not isinstance(command,dict) or not isinstance(command.get('op'),str) or len(command)>24:
            raise ValueError('COMMAND_OBJECT_INVALID')
        lines.append('\t'.join(encode(k)+':'+encode(v) for k,v in sorted(command.items())))
    project=Path(project).resolve(strict=True)
    if not project.is_dir():raise ValueError('COMMAND_PROJECT_DIRECTORY_REQUIRED')
    sources=sorted((ROOT/'apps/engine/src/main/java/com/solum/engine/vfx').glob('*.java'))
    sources += [ROOT/'apps/engine/src/main/java/com/solum/engine/runtime/authoring/SolumCurveAssetV1.java',JAVA]
    core_jar=None
    if compiled_authoring is not None:
        compiled_authoring=Path(compiled_authoring).resolve(strict=True)
        core=json.loads((compiled_authoring/'compile_receipt.json').read_text())
        core_jar=compiled_authoring/'classes.jar'
        if (not isinstance(core,dict) or not isinstance(core.get('inputs_sha256'),dict)
                or core.get('status')!='TARGETED_JAVA_COMPILE_PASS' or not core_jar.is_file()
                or core_jar.stat().st_size>16*1024*1024
                or hashlib.sha256(core_jar.read_bytes()).hexdigest()!=core.get('artifact_sha256')):
            raise ValueError('COMPILED_AUTHORING_IDENTITY')
        for source in sources:
            if source==JAVA:continue
            if hashlib.sha256(source.read_bytes()).hexdigest()!=core['inputs_sha256'].get(str(source)):
                raise ValueError('COMPILED_AUTHORING_SOURCE_STALE')
    api_classpath=host_api_classpath()
    api_pins={str(p):hashlib.sha256(p.read_bytes()).hexdigest()for p in api_classpath}
    stamp=hashlib.sha256()
    for source in sources:
        stamp.update(str(source).encode());stamp.update(source.read_bytes())
    if core_jar:stamp.update(core['artifact_sha256'].encode())
    for path,pin in api_pins.items():stamp.update(path.encode());stamp.update(pin.encode())
    identity=stamp.hexdigest()
    build=ROOT/'_work/vfx_author_cli';build.mkdir(parents=True,exist_ok=True)
    with (build/'build.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        classes=build/identity
        if not (classes/'READY').is_file():
            # Only CLI's transitive JVM-compatible owners compile; no presenter,
            # Android/Filament build, APK, dependency installation or device process.
            with tempfile.TemporaryDirectory(prefix='compile-',dir=build) as temporary:
                target=Path(temporary)/'classes';target.mkdir()
                compile_command=['javac','-J-Xmx64m' if core_jar else '-J-Xmx256m','-J-XX:ActiveProcessorCount=1','-J-XX:CICompilerCount=2','-sourcepath',
                                 '' if core_jar else str(ROOT/'apps/engine/src/main/java')]
                compile_command += ['-cp',os.pathsep.join(map(str,([core_jar]if core_jar else[])+api_classpath))]
                result=subprocess.run(compile_command+['-d',str(target),str(JAVA)],capture_output=True,text=True,timeout=90)
                if result.returncode:
                    raise ValueError('COMMAND_ADAPTER_COMPILE_FAILED:'+result.stderr[-2000:])
                (target/'READY').write_text(identity+'\n')
                target.rename(classes)
    classpath=os.pathsep.join(map(str,[classes,*([core_jar]if core_jar else[]),*api_classpath]))
    native_scope=None;java_options=[];native_pins={}
    if libraries:
        # Keep the same pinned bytes in a Bionic-visible private directory for
        # the whole JVM lease,including persistent sessions. No global install.
        termux_tmp=Path('/data/data/com.termux/files/usr/tmp')
        native_scope=tempfile.TemporaryDirectory(prefix='solum-cli-native-',dir=termux_tmp if termux_tmp.is_dir() else None)
        try:
            for file,pin in libraries:
                staged=Path(native_scope.name)/file.name;shutil.copyfile(file,staged)
                if hashlib.sha256(staged.read_bytes()).hexdigest()!=pin:raise ValueError('NATIVE_LIBRARY_CHANGED_BEFORE_LOAD')
                native_pins[str(staged)]=pin
            java_options=['-Djava.library.path='+native_scope.name]
        except BaseException:native_scope.cleanup();raise
    if _stream:
        try:return AuthoringSession(project,classpath,identity,api_pins,java_options,native_scope,native_pins)
        except BaseException:
            if native_scope:native_scope.cleanup()
            raise
    def execute(options):
        return subprocess.run(['java','-Xmx64m','-XX:ActiveProcessorCount=1','-XX:CICompilerCount=2',*options,'-cp',classpath,'com.solum.engine.vfx.SolumVfxAuthoringCli',str(project)],
            input='\n'.join(lines)+'\n',text=True,capture_output=True,timeout=60)
    try:result=execute(java_options)
    finally:
        if native_scope:native_scope.cleanup()
    if result.returncode:raise ValueError('COMMAND_ADAPTER_PROCESS_FAILED')
    response=json.loads(result.stdout)
    if any(hashlib.sha256(Path(path).read_bytes()).hexdigest()!=pin for path,pin in api_pins.items()):
        raise ValueError('COMMAND_HOST_API_DEPENDENCY_CHANGED')
    response['adapter_source_sha256']=identity
    response['host_api_sha256']=api_pins
    return response


class AuthoringSession:
    """Transport lease of ONE existing Java AuthoringApi,not a recipe/history owner."""
    def __init__(self,project,classpath,identity,api_pins,java_options=(),native_scope=None,native_pins=None):
        self.identity=identity;self.api_pins=api_pins;self.lock=threading.Lock();self.buffer=b'';self.count=0
        self.native_scope=native_scope;self.native_pins=native_pins or {}
        self.lease=(project/'.vfx-authoring-owner.lock').open('a')
        try:fcntl.flock(self.lease,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:
            self.lease.close()
            if self.native_scope:self.native_scope.cleanup()
            raise ValueError('PROJECT_AUTHORING_OWNER_BUSY')
        self.log=tempfile.TemporaryFile()
        heap=os.environ.get('SOLUM_VFX_AUTHORING_HEAP_MIB','128')
        if heap not in ('64','96','128'):
            self.log.close();self.lease.close()
            if self.native_scope:self.native_scope.cleanup()
            raise ValueError('AUTHORING_HEAP_PROFILE_INVALID')
        self.jvm_heap_mib=int(heap)
        try:self.process=subprocess.Popen(['java','-Xmx'+heap+'m','-XX:+UseSerialGC','-XX:ActiveProcessorCount=1','-XX:CICompilerCount=2',*java_options,'-cp',classpath,
            'com.solum.engine.vfx.SolumVfxAuthoringCli',str(project),'--stream'],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=self.log)
        except BaseException:
            self.log.close();self.lease.close()
            if self.native_scope:self.native_scope.cleanup()
            raise

    def request(self,command):
        with self.lock:
            if self.process.poll()is not None:raise ValueError('AUTHORING_OWNER_PROCESS_EXIT:'+str(self.process.returncode))
            if self.count>=1024:raise ValueError('AUTHORING_SESSION_COMMAND_BUDGET_SAVE_AND_REOPEN')
            if not isinstance(command,dict)or not isinstance(command.get('op'),str)or len(command)>24:
                raise ValueError('COMMAND_OBJECT_INVALID')
            line='\t'.join(encode(k)+':'+encode(v)for k,v in sorted(command.items())).encode()+b'\n'
            if len(line)>262144:raise ValueError('COMMAND_TRANSPORT_BUDGET')
            if any(hashlib.sha256(Path(p).read_bytes()).hexdigest()!=h for p,h in self.api_pins.items()):
                raise ValueError('COMMAND_HOST_API_DEPENDENCY_CHANGED')
            if any(hashlib.sha256(Path(p).read_bytes()).hexdigest()!=h for p,h in self.native_pins.items()):
                raise ValueError('COMMAND_NATIVE_DEPENDENCY_CHANGED')
            self.process.stdin.write(line);self.process.stdin.flush();self.count+=1;end=time.monotonic()+60
            while b'\n'not in self.buffer:
                left=end-time.monotonic()
                if left<=0 or not select.select([self.process.stdout],[],[],left)[0]:raise ValueError('AUTHORING_OWNER_RESPONSE_TIMEOUT')
                chunk=os.read(self.process.stdout.fileno(),65536)
                if not chunk:raise ValueError('AUTHORING_OWNER_RESPONSE_EOF')
                self.buffer+=chunk
                if len(self.buffer)>8*1024*1024:raise ValueError('AUTHORING_OWNER_RESPONSE_BUDGET')
            raw,self.buffer=self.buffer.split(b'\n',1);reply=json.loads(raw)
            if reply.get('schema')!='solum.vfx.command-results/v1'or len(reply.get('results',[]))!=1:
                raise ValueError('AUTHORING_OWNER_RESPONSE_IDENTITY')
            if self.log.tell()>65536:self.log.seek(0);self.log.truncate()
            return reply['results'][0]

    def close(self):
        with self.lock:
            if getattr(self,'closed',False):return
            self.closed=True
            try:
                self.process.stdin.close()
                try:self.process.wait(timeout=2)
                except subprocess.TimeoutExpired:
                    self.process.terminate()
                    try:self.process.wait(timeout=2)
                    except subprocess.TimeoutExpired:self.process.kill();self.process.wait(timeout=2)
            finally:
                self.process.stdout.close();self.log.close();self.lease.close()
                if self.native_scope:self.native_scope.cleanup()


def open_session(project,**trusted_config):
    return run(project,dict(schema='solum.vfx.commands/v1',commands=[dict(op='inspect')]),_stream=True,**trusted_config)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--project',type=Path,required=True)
    parser.add_argument('--public-bundle',type=Path,help='Build local rights-gated bundle; does not publish or replace an existing file')
    parser.add_argument('--rights',default='rights.json')
    parser.add_argument('--document',default='effect.svfx')
    parser.add_argument('--pack',default='resources.svfxpack')
    parser.add_argument('--native-library',type=Path,help='Trusted local construction JNI library; requires SHA256 pin,not command data')
    parser.add_argument('--native-sha256')
    parser.add_argument('--compiled-authoring',type=Path,help='Explicit source/hash-verified targeted core jar; compile only CLI adapter')
    args=parser.parse_args()
    try:
        if args.public_bundle:
            from vfx_public_bundle import export_bundle
            print(json.dumps(export_bundle(args.project,args.public_bundle,rights=args.rights,document=args.document,pack=args.pack)))
            return 0
        raw=sys.stdin.buffer.read(MAX_INPUT+1)
        if len(raw)>MAX_INPUT:raise ValueError('COMMAND_INPUT_BYTE_BUDGET')
        document=json.loads(raw.decode('utf-8'),object_pairs_hook=pairs,
                            parse_constant=lambda value: (_ for _ in ()).throw(ValueError('COMMAND_NUMBER_NONFINITE')))
        print(json.dumps(run(args.project,document,native_library=args.native_library,native_sha256=args.native_sha256,
                             compiled_authoring=args.compiled_authoring),ensure_ascii=False))
        return 0
    except (OSError,ValueError,subprocess.TimeoutExpired) as error:
        if isinstance(getattr(error,'receipt',None),dict):
            print(json.dumps(error.receipt));return 1
        reason=str(error).split(':')[0] if isinstance(error,ValueError) else type(error).__name__
        print(json.dumps(dict(status='REJECTED',OWNER='VFX_AUTHORING_CLI',REASON_CODE=reason,
            INPUT_STATE='BOUNDED_JSON_COMMAND_BATCH',EXPECTED='CANONICAL_AUTHORING_RESULT',
            ACTUAL='BATCH_NOT_COMPLETED',ACTION_TAKEN='NO_RETRY_INSPECT_COMMAND_RESULTS')))
        return 1

if __name__=='__main__':raise SystemExit(main())
