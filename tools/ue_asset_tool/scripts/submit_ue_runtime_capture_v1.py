#!/usr/bin/env python3
"""One GPU-enabled UE job. Reuse 50 original inputs; isolate crashes per root."""
import argparse
import hashlib
import json
from pathlib import Path
import urllib.request
import submit_ue_stage2_material_field as prior
from ue_runtime_capture_native_v1 import HEADER, CPP, OWNER_HEADER, OWNER_CPP
import ue_runtime_owner_capture as owner_capture

CRASH_HELPER = Path(__file__).with_name('ue_runtime_crash_receipt.py').read_text()

SLUG = 'illuman8/solum-vfx50-render-synchronized-capture'
DIAGNOSTIC_SLUG = 'illuman8/solum-vfx50-runtime-crash-boundary'
OWNER_SLUG = 'illuman8/solum-source-owner-synchronized-capture'

EDITOR = r'''
import base64,gzip,hashlib,json,os,shutil,struct,subprocess
from pathlib import Path
import unreal
def digest_stream(stream):
 digest=hashlib.sha256()
 while True:
  chunk=stream.read(1024*1024)
  if not chunk:break
  digest.update(chunk)
 return digest.hexdigest()
out=Path(os.environ['SOLUM_STAGE2_OUTPUT']);out.mkdir(parents=True,exist_ok=True)
manifest=json.loads(Path(os.environ['SOLUM_UE_INPUT_MANIFEST']).read_text())
prior=json.loads(Path(os.environ['SOLUM_UE_PRIOR_INDEX']).read_text())
if len(manifest['roots'])!=50 or manifest['archive_sha256']!=prior['input_archive_sha256']:
 raise RuntimeError('CAPTURE_INPUT_IDENTITY_MISMATCH')
if prior['engine_version']!=unreal.SystemLibrary.get_engine_version():
 raise RuntimeError('CAPTURE_ENGINE_IDENTITY_MISMATCH')
path=os.environ['SOLUM_CAPTURE_ROOT']
original=next(r for r in manifest['roots'] if r['asset_path']==path)
result=json.loads(unreal.SolumNiagaraTruthLibrary.capture_runtime(unreal.load_object(None,path),str(out),480,1.0/60.0,0))
(out/'capture_native_result.json').write_text(json.dumps(result,ensure_ascii=False,indent=2))
result['engine_version']=unreal.SystemLibrary.get_engine_version()
result['original_input']=original
result['all_dependencies']='Original input archive+map supplement+retained Stage2 resource exports, NOT re-exported here'
peaks={};attributes={};identity={};errors=[];frames=0
raw=out/'frames.jsonl'
if raw.exists():
 canonical_digest=hashlib.sha256()
 with raw.open() as stream,gzip.open(out/'frames.jsonl.gz','wt',compresslevel=3,encoding='utf-8') as compressed:
  for frame in iter_native_frames(stream):
   line=json.dumps(frame,ensure_ascii=False,separators=(',',':'))+'\n'
   canonical_digest.update(line.encode('utf-8'));compressed.write(line);frames+=1
   for emitter in frame.get('emitters',[]):
    key=str(emitter['emitter_index']);n=emitter['instances']
    peaks[key]=max(peaks.get(key,0),n)
    attributes.setdefault(key,set())
    for a in emitter['attributes']:
     attributes[key].add(a['name'])
     for field,width,size in [('float32_le_aos_base64','float_components',4),('float16_le_aos_base64','half_components',2),('int32_le_aos_base64','int_components',4)]:
      payload=base64.b64decode(a[field],validate=True)
      if len(payload)!=n*a[width]*size:errors.append('INVALID_TYPED_ARRAY:'+key+':'+a['name'])
     if a['name'].split('.')[-1] in ('UniqueID','ID') and a['int_components']:
      b=base64.b64decode(a['int32_le_aos_base64']);vals=list(struct.unpack('<'+'i'*(len(b)//4),b))
      stride=a['int_components'];ids=[tuple(vals[i:i+stride]) for i in range(0,len(vals),stride)]
      identity[key]=dict(attribute=a['name'],available=True,duplicate_in_frame=len(set(ids))!=len(ids),temporal_identity='NOT_YET_CERTIFIED')
 with raw.open('rb') as original_stream,gzip.open(out/'frames.jsonl.gz','rb') as restored_stream:
  result['native_raw_state_sha256']=digest_stream(original_stream)
  result['canonical_state_sha256']=canonical_digest.hexdigest()
  if canonical_digest.hexdigest()!=digest_stream(restored_stream):
   raise RuntimeError('COMPRESSED_STATE_ROUNDTRIP_MISMATCH')
 raw.unlink() # own raw only; each JSON value preserved and canonical gzip hash verified
result['typed_readback_errors']=errors[:64];result['peak_instances']=peaks
by_name={e.get('cache_emitter_name',e['emitter_name']):e for e in result.get('emitters',[])}
result['target_readback_evidence']={}
for key,n in peaks.items():
 if key=='-1':continue
 # Cache layout is source emitter-handle name; no guess based on particle array index.
 # Metadata order is recorded separately; exact name join is checked below.
 matching=[]
 with gzip.open(out/'frames.jsonl.gz','rt') as check:
  for line in check:
   frame=json.loads(line)
   matching=[e for e in frame.get('emitters',[]) if str(e['emitter_index'])==key]
   if matching:break
 name=matching[0]['emitter_name'] if matching else None
 meta=by_name.get(name)
 result['target_readback_evidence'][key]=dict(emitter_name=name,sim_target=meta.get('sim_target') if meta else 'UNAVAILABLE',peak_instances=n,physical_readback='OBSERVED' if n>0 and meta else 'UNPROVEN')
result['attributes']={k:sorted(v) for k,v in attributes.items()};result['identity']=identity
if (out/'frames.jsonl.gz').exists():
 with gzip.open(out/'frames.jsonl.gz','rt') as audit_stream:
  result['layer_audit']=audit_frames((json.loads(line) for line in audit_stream),result.get('emitters',[]))
 (out/'layer_audit.json').write_text(json.dumps(result['layer_audit'],indent=2))
 if result['layer_audit']['typed_issues']:
  result['status']='CAPTURE_INCOMPLETE'
 result['state_layout']=result['layer_audit']['layouts']
result['birth_death_contract']='Frame boundary differences only after stable ID certification; particles born+dead inside one timestep UNAVAILABLE'
expected={'Age','Lifetime','Position','Velocity','SpriteSize','MeshScale','SpriteRotation','MeshOrientation','Color','SubImageIndex','DynamicMaterialParameter','RibbonID','RibbonLinkOrder'}
result['field_inventory']={k:{name:('CAPTURED' if any(a.split('.')[-1]==name for a in v) else 'UNAVAILABLE_OR_COMPILED_OUT') for name in sorted(expected)} for k,v in attributes.items() if k!='-1'}
pngs=sorted(p for p in out.glob('reference_*.png') if p.stem!='reference_restore')
try:
 from PIL import Image,ImageChops
 restore=Image.open(out/'reference_restore.png').convert('RGB')
 samples=sorted({0,len(pngs)//3,len(pngs)//2,len(pngs)-1}) if pngs else []
 result['visual_control']=dict(restore_captured=True,sampled_frames=len(samples),changed_samples=sum(ImageChops.difference(Image.open(pngs[i]).convert('RGB'),restore).getbbox() is not None for i in samples),parity='NOT_TESTED')
except Exception as exc:result['visual_control']=dict(status='UNAVAILABLE',reason=type(exc).__name__)
if pngs and shutil.which('ffmpeg'):
 signatures={p.read_bytes()[:3] for p in pngs}
 codec='mjpeg' if signatures=={b'\xff\xd8\xff'} else 'png' if signatures=={b'\x89PN'} else None
 if codec is None:raise RuntimeError('MIXED_OR_UNKNOWN_SOURCE_IMAGE_CODEC')
 cmd=['ffmpeg','-hide_banner','-loglevel','error','-y','-threads','1','-framerate','15','-c:v',codec,'-i',str(out/'reference_%04d.png'),'-c:v','libx264','-threads','1','-crf','18','-pix_fmt','yuv420p',str(out/'reference.mp4')]
 p=subprocess.run(cmd,capture_output=True,timeout=180)
 result['video_encoder']=dict(input_codec=codec,exit_code=p.returncode,stderr=p.stderr.decode(errors='replace')[-4096:])
 if p.returncode==0 and (out/'reference.mp4').stat().st_size>0:
  result['reference_video']='CAPTURED_ISOLATED_FIXTURE';result['video_frames']=len(pngs)
  for image in pngs:image.unlink()
 else:result['reference_video']='ENCODE_FAILED_PNGS_PRESERVED'
if result.get('status')=='CAPTURE_INITIALIZATION_FAILED':
 pass # preserve the earlier native failure; zero samples are its consequence
elif result.get('particle_samples',0)==0:result['status']='NO_PARTICLES_OBSERVED_NOT_A_PASS'
else:result['status']='STATE_CAPTURED_NOT_VISUAL_PARITY' if result.get('status')=='STATE_CAPTURED_NOT_VISUAL_PARITY' and not errors else 'CAPTURE_INCOMPLETE'
(out/'capture.json').write_text(json.dumps(result,ensure_ascii=False,indent=2))
(out/'stage2_index.json').write_text(json.dumps(dict(engine_version=result['engine_version'],input_archive_sha256=manifest['archive_sha256'],counts=dict(roots=1),errors=errors)))
print('SOLUM_RUNTIME_ROOT '+json.dumps(dict(path=path,status=result['status'],frames=frames,peaks=peaks)),flush=True)
'''
EDITOR = Path(__file__).with_name('ue_runtime_capture_stream.py').read_text()+'\n'+Path(__file__).with_name('ue_runtime_capture_audit.py').read_text()+'\n'+EDITOR

def retry_context(index_path):
    raw=Path(index_path).read_bytes()
    expected=hashlib.sha256(raw).hexdigest()
    if expected not in ('f4e172c4ec329207ed1330ef4eab6c1aa88ba23b75512a9f1822d21e6ea08862',
                        '4acb9c4eb736593ea37dbeafe53213fe64a3e8414c5e49699de849ff4d93c163'):
        raise ValueError('RETRY_INDEX_NOT_VERIFIED_ORIGINAL_OR_V5')
    recovered_raw=(prior.RUNTIME/'ue_runtime_recovery_v3_result/recovered/recovered_runtime_capture_index.json').read_bytes()
    if hashlib.sha256(recovered_raw).hexdigest()!='e785df32c3f97fe356b4ea5d2c072161a52e52b76d8f1546a4c55304d0e8b42a':
        raise ValueError('RETRY_RECOVERY_INDEX_IDENTITY_MISMATCH')
    recovered=json.loads(recovered_raw)
    rows=recovered['roots']
    if len(rows)!=50 or len({r['asset_path'] for r in rows})!=50:raise ValueError('RETRY_ROOT_IDENTITY_INVALID')
    retained=[dict(asset_path=r['asset_path'],folder=r['folder'],status='RAW_STATE_RETAINED_NATIVE_SUMMARY_UNAVAILABLE',
                   particle_samples=r['particle_samples'],canonical_state_sha256=r['canonical_state_sha256'],
                   source_job='illuman8/solum-vfx50-recover-existing-ue-recordings/3',parity='NOT_TESTED')
              for r in rows if r['status']=='RAW_STATE_RECOVERED_NATIVE_SUMMARY_UNAVAILABLE']
    missing=[r['asset_path'] for r in rows if r['status']=='RECOVERY_UNAVAILABLE']
    if len(retained)!=31 or len(missing)!=19:raise ValueError('RETRY_RECOVERY_BASELINE_MISMATCH')
    original=json.loads(raw)
    if set(r['asset_path'] for r in original['roots'])!=set(r['asset_path'] for r in rows):raise ValueError('RETRY_SOURCE_ROOT_SET_MISMATCH')
    if expected=='4acb9c4eb736593ea37dbeafe53213fe64a3e8414c5e49699de849ff4d93c163':
        captures=[r for r in original['roots'] if r['status']=='STATE_CAPTURED_NOT_VISUAL_PARITY']
        if len(captures)!=1:raise ValueError('RETRY_V5_CAPTURE_COUNT_MISMATCH')
        row=captures[0]
        capture_path=prior.RUNTIME/'ue_runtime_capture_v5_result/runtime_capture'/row['folder']/'capture.json'
        capture_raw=capture_path.read_bytes()
        if hashlib.sha256(capture_raw).hexdigest()!='a860643f79377c62abb1888404cf8341e11018be97b0493bddda99cb8d09424f':
            raise ValueError('RETRY_V5_NATIVE_STATE_RECEIPT_IDENTITY_MISMATCH')
        capture=json.loads(capture_raw)
        if capture['system']!=row['asset_path'] or capture['typed_readback_errors'] or capture['particle_samples']<=0:
            raise ValueError('RETRY_V5_NATIVE_STATE_INVALID')
        retained.append(dict(asset_path=row['asset_path'],folder=row['folder'],
            status='STATE_RETAINED_NATIVE_SUMMARY_AVAILABLE',particle_samples=capture['particle_samples'],
            canonical_state_sha256=capture['canonical_state_sha256'],
            source_job='illuman8/solum-vfx50-original-runtime-capture/5',parity='NOT_TESTED'))
        missing=[r['asset_path'] for r in original['roots'] if r['status']=='FAILED']
        if len(retained)!=32 or len(missing)!=18:raise ValueError('RETRY_V5_BASELINE_MISMATCH')
    return dict(original_index_sha256=expected,missing=missing,retained=retained)


def bundle(retry_index=None,diagnostic_limit=0,source_owner=False):
    if source_owner and (retry_index or diagnostic_limit):
        raise ValueError('OWNER_MODE_CANNOT_RETRY_ISOLATED_ROOTS')
    owner_manifest = owner_capture.owner_manifest(prior.BASE, prior.BASE.parents[1]) if source_owner else None
    if not isinstance(diagnostic_limit,int) or diagnostic_limit<0 or diagnostic_limit>50 or (diagnostic_limit and not retry_index):
        raise ValueError('DIAGNOSTIC_LIMIT_REQUIRES_VERIFIED_RETRY_INDEX')
    original = json.loads((prior.BASE / 'exporter_sources.json').read_text())
    plugin = dict(original['plugin'])
    h = 'Source/SolumNiagaraTruth/Public/SolumNiagaraTruthLibrary.h'
    cpp = 'Source/SolumNiagaraTruth/Private/SolumNiagaraTruthLibrary.cpp'
    build = 'Source/SolumNiagaraTruth/SolumNiagaraTruth.Build.cs'
    anchor = '    static FString ExportPackage(const FString& PackageName);'
    assert plugin[h].count(anchor)==1
    plugin[h] = plugin[h].replace(anchor,anchor+HEADER+(OWNER_HEADER if source_owner else ''))
    plugin[cpp] += CPP
    if source_owner:
        plugin[cpp] += OWNER_CPP
    if plugin[build].count('"Json", "Niagara"')!=1:raise ValueError('PLUGIN_BUILD_DEPENDENCY_ANCHOR_MISMATCH')
    plugin[build] = plugin[build].replace('"Json", "Niagara"','"RenderCore", "RHI", "Json", "Niagara", "NiagaraShader"')
    worker = Path(__file__).with_name('ue_stage2_editor_worker.py').read_text()
    worker = 'def stage2_main():' + worker.split('def stage2_main():',1)[1].split("\nif __name__ == '__main__':",1)[0]
    preflight = r"""    icd = prepare_existing_nvidia_icd(PUBLISHED / 'vulkan_provider')
    os.environ['VK_ICD_FILENAMES'] = str(icd)
    os.environ['LD_LIBRARY_PATH'] = '/usr/local/nvidia/lib64:' + os.environ.get('LD_LIBRARY_PATH','')
    import sys
    probe_home = Path(tempfile.mkdtemp(prefix='solum-vulkan-user-',dir='/tmp'))
    os.chown(probe_home,1000,1000)
    probe_env = {**os.environ,'HOME':str(probe_home),'XDG_CACHE_HOME':str(probe_home/'.cache')}
    probe_process = run_process([sys.executable,'-c',VULKAN_DEVICE_PROBE_SOURCE+'\nprint(json.dumps(probe()),flush=True)'], PUBLISHED, probe_env, 60, drop_to_user=True)
    if probe_process.returncode != 0:
        raise RuntimeError('FRESH_NONROOT_VULKAN_PROBE_FAILED_BEFORE_RESTORE')
    device = json.loads(probe_process.stdout)
    (PUBLISHED/'vulkan_environment.json').write_text(json.dumps(device,indent=2))
    emit(stage='runtime_capture_gpu_preflight',status=device['status'],create_instance=device.get('create_instance'),device_count=device.get('device_count'))
    if device['status'] != 'PHYSICAL_DEVICE_PRESENT_NOT_YET_UE_RHI_PASS':
        raise RuntimeError('VULKAN_DEVICE_PREFLIGHT_FAILED_BEFORE_EDITOR_RESTORE')
"""
    worker = worker.replace("    input_manifest = json.loads",preflight+"    input_manifest = json.loads",1)
    first = worker.index('    result = run_process([str(editor)')
    last = worker.index('    unchanged = all(',first)
    worker = worker[:first] + (owner_capture.OWNER_LOOP if source_owner else LOOP) + worker[last:]
    worker = worker.replace("'stage2_supplement.tar.gz'","'owner_runtime_capture.tar.gz'" if source_owner else "'runtime_capture_all50.tar.gz'")
    worker = worker.replace("output = home / 'stage2_output'", "output = PUBLISHED / 'runtime_capture'")
    worker = worker.replace("emit(stage='stage2_plugin_built'", "emit(stage='runtime_capture_plugin_built'")
    worker = worker.replace("stage='stage2_supplement_complete'", "stage='runtime_capture_attempts_published'")
    worker += "\n    if index['counts'].get('captured',0)==0:\n        raise RuntimeError('NO_RUNTIME_ROOT_CAPTURED_AFTER_DURABLE_RECEIPTS')\n"
    prefix = (prior.RUNTIME/'ue_cached_graph_receiver.py').read_text().split('\ndef main():',1)[0]
    probe_source=Path(__file__).with_name('ue_vulkan_environment_probe.py').read_text().split("if __name__=='__main__':",1)[0]
    context=retry_context(retry_index) if retry_index else None
    editor_source = (Path(owner_capture.__file__).read_text()+'\n'+owner_capture.OWNER_EDITOR) if source_owner else EDITOR
    source = ('OWNER_MANIFEST = '+repr(owner_manifest)+'\nDIAGNOSTIC_ROOT_LIMIT = '+repr(diagnostic_limit)+'\nRETRY_CAPTURE_CONTEXT = '+repr(context)+'\nSOLUM_PLUGIN_FILES = '+repr(plugin)+'\n'+(prior.RUNTIME/'ue_editor_cache.py').read_text()+'\n'+prefix+'\n'+probe_source+'\n'+CRASH_HELPER+'\nVULKAN_DEVICE_PROBE_SOURCE = '+repr(probe_source)+'\nEDITOR_SCRIPT = '+repr(editor_source)+'\n'+worker+"\nif __name__ == '__main__':\n try: stage2_main()\n except Exception as e:\n  emit(stage='runtime_capture_failed',reason=str(e) if isinstance(e,RuntimeError) else type(e).__name__)\n  raise SystemExit(2)\n")
    compile(editor_source,'capture_editor','exec');compile(source,'capture_bundle','exec')
    assert '-nullrhi' not in source
    receipt=dict(schema='SOLUM_UE_RUNTIME_CAPTURE_SUBMISSION_V1',slug=DIAGNOSTIC_SLUG if diagnostic_limit else SLUG,
        source_sha256=hashlib.sha256(source.encode()).hexdigest(),
        plugin_sha256={n:hashlib.sha256(v.encode()).hexdigest() for n,v in plugin.items()},
        scope=('diagnostic '+str(diagnostic_limit)+' root(s); ' if diagnostic_limit else '')+
            ('retry'+str(len(context['missing']))+' missing roots; reuse'+str(len(context['retained']))+' original recorded states' if context else 'all50 original roots; 480 steps@60Hz, 15FPS source capture; per-root process crash isolation'),
        diagnostic_limit=diagnostic_limit,
        retry_context=context,
        limitation='Isolated default-context fixture, not original Blueprint world/event choreography. IDs and per-timestep births/deaths only if available and validated; no parity claim',
        engine_source_commit=original['ue_header_reference'],approval='USER_20261009_ONE_GPU_CAPTURE_JOB',private=True)
    if source_owner:
        receipt.update(slug=OWNER_SLUG,owner_manifest=owner_manifest,
            scope='ONE source Ultimate Blueprint;9 original Niagara instances+3decals;720 shared steps@60Hz;early30step admission canary;other owner scenarios deferred',
            limitation=owner_manifest['limitation']+'; player camera/depth/audio and built mesh render-data not certified by this capture',
            approval='USER_20261009_FULL_OWNER_UPGRADE_AND_ONE_GATED_KAGGLE_JOB')
    return source,receipt

LOOP = r'''
    if not shutil.which('nvidia-smi'):
        raise RuntimeError('GPU_RUNTIME_NOT_AVAILABLE_NO_NULLRHI_FALLBACK')
    emit(stage='runtime_capture_start', roots=50, context='ISOLATED_GAME_WORLD_DEFAULTS', gpu_requested=True)
    rows=list(RETRY_CAPTURE_CONTEXT['retained']) if RETRY_CAPTURE_CONTEXT else [];errors=[]
    shared_texture_failures=0
    # Known Ultimate selected as earliest cross-target fixture, no effect-specific simulation code.
    roots=sorted(input_manifest['roots'], key=lambda r:('Ultimate' not in r['asset_path'],r['asset_path']))
    if RETRY_CAPTURE_CONTEXT:
        all_paths={r['asset_path'] for r in roots}
        retained_paths={r['asset_path'] for r in rows}
        missing_paths=set(RETRY_CAPTURE_CONTEXT['missing'])
        if all_paths!=retained_paths|missing_paths or retained_paths&missing_paths:
            raise RuntimeError('RETRY_INPUT_ROOT_SET_MISMATCH')
        roots=[r for r in roots if r['asset_path'] in missing_paths]
        emit(stage='runtime_retry_plan',roots_to_execute=len(roots),retained_original_states=len(rows))
    if DIAGNOSTIC_ROOT_LIMIT:
        for remaining in roots[DIAGNOSTIC_ROOT_LIMIT:]:
            rows.append(dict(asset_path=remaining['asset_path'],status='BLOCKED_DIAGNOSTIC_NOT_LAUNCHED',
                             reason='WAIT_EXACT_CAUSAL_BOUNDARY_BEFORE_RETRY_SIBLINGS'))
        roots=roots[:DIAGNOSTIC_ROOT_LIMIT]
    for number,row in enumerate(roots):
        name=hashlib.sha256(row['asset_path'].encode()).hexdigest()[:32]
        target=output/name;target.mkdir();os.chown(target,1000,1000)
        rootenv={**env,'SOLUM_STAGE2_OUTPUT':str(target),'SOLUM_CAPTURE_ROOT':row['asset_path']}
        crash_root=project.parent/'Saved'/'Crashes'
        crash_before={p.name for p in crash_root.glob('crashinfo-*')}
        log=target/'editor.log'
        emit(stage='runtime_root_start',number=number+1,path=row['asset_path'])
        try:
            result=run_process([str(editor),str(project),'-run=pythonscript','-script='+str(editor_script),'-unattended','-AllowCommandletRendering','-RenderOffscreen','-vulkan','-nosplash','-nop4','-DisablePlugins=ObjectMixer,LightMixer','-abslog='+str(log)],engine,rootenv,900)
            receipt_path=target/'capture.json'
            if result.returncode!=0 or not receipt_path.is_file():
                raise RuntimeError('ROOT_EDITOR_FAILURE_OR_CAPTURE_MISSING')
            captured=json.loads(receipt_path.read_text())
            rows.append(dict(asset_path=row['asset_path'],folder=name,status=captured['status'],reason=captured.get('reason'),initialization=captured.get('initialization'),frames=captured.get('frames_written'),particles=captured.get('particle_samples'),reference_video=captured.get('reference_video')))
            if captured['status']!='STATE_CAPTURED_NOT_VISUAL_PARITY':errors.append(dict(owner=row['asset_path'],reason='CAPTURE_INCOMPLETE'))
        except Exception as exc:
            error=dict(owner=row['asset_path'],reason='ROOT_CAPTURE_FAILED',detail=str(exc)[:240]);errors.append(error)
            rows.append(dict(asset_path=row['asset_path'],folder=name,status='FAILED',reason=error))
        crash_receipt=publish_crash_receipt(crash_root,crash_before,target)
        phase_path=target/'capture_phase.json'
        phase=json.loads(phase_path.read_text()) if phase_path.exists() else {}
        if rows[-1]['status']=='FAILED':
            rows[-1]['last_phase']=phase
            raw_trace=target/'frames.jsonl'
            if raw_trace.is_file():
                # Preserve completed-prefix evidence even if Python/native final
                # postprocessing never ran. Never count it as a complete capture.
                import gzip
                with raw_trace.open('rb') as partial,gzip.open(target/'partial_frames.jsonl.gz','wb',compresslevel=3) as packed:
                    shutil.copyfileobj(partial,packed,1024*1024)
                rows[-1]['partial_trace']='PARTIAL_NOT_CERTIFIED_COMPLETE'
            stacks=[r.get('fields',{}).get('CallStack','') for r in crash_receipt['crashes']]
            if phase.get('phase')=='GPU_FLUSH' and any('FRDGSystemTextures' in stack for stack in stacks):
                shared_texture_failures+=1
                if shared_texture_failures>=2:
                    for remaining in roots[number+1:]:
                        rows.append(dict(asset_path=remaining['asset_path'],status='BLOCKED_NOT_LAUNCHED',reason='REPEATED_SHARED_SYSTEM_TEXTURE_CRASH'))
                    errors.append(dict(owner='UE_RENDER_BOOT',reason='REPEATED_SHARED_SYSTEM_TEXTURE_CRASH',action='STOP_IDENTICAL_CRASHES_KEEP_INDEPENDENT_EVIDENCE'))
        if rows[-1].get('status')=='CAPTURE_INITIALIZATION_FAILED' and rows[-1].get('reason')=='WORLD_FX_COMPUTE_DISPATCH_UNAVAILABLE':
            for remaining in roots[number+1:]:
                rows.append(dict(asset_path=remaining['asset_path'],status='BLOCKED_NOT_LAUNCHED',reason='SHARED_CAPTURE_INITIALIZATION_FAILURE'))
            errors.append(dict(owner='UE_CAPTURE_INITIALIZATION',reason='SHARED_CAPTURE_INITIALIZATION_FAILURE',action='STOP_REPEATED_ROOT_LAUNCHES'))
        if log.exists() and 'Cannot find a compatible Vulkan driver' in log.read_text(errors='replace'):
            for remaining in roots[number+1:]:
                rows.append(dict(asset_path=remaining['asset_path'],status='BLOCKED_NOT_LAUNCHED',reason='SHARED_ENGINE_VULKAN_ICD_FAILURE'))
            errors.append(dict(owner='UE_RENDER_BOOT',reason='SHARED_ENGINE_VULKAN_ICD_FAILURE',action='STOP_REPEATED_ROOT_LAUNCHES'))
        index=dict(schema='SOLUM_UE_RUNTIME_CAPTURE_ALL50_V1',engine_version=prior['engine_version'],input_archive_sha256=input_manifest['archive_sha256'],counts=dict(roots=len(rows),captured=sum(x['status']=='STATE_CAPTURED_NOT_VISUAL_PARITY' for x in rows),retained_original_states=sum(x['status'] in ('RAW_STATE_RETAINED_NATIVE_SUMMARY_UNAVAILABLE','STATE_RETAINED_NATIVE_SUMMARY_AVAILABLE') for x in rows)),roots=rows,errors=errors,visual_parity='NOT_TESTED',context='DEFAULT_ISOLATED_WORLD_NOT_AUTHOR_BLUEPRINT')
        (output/'stage2_index.json').write_text(json.dumps(index,indent=2))
        shutil.copy2(output/'stage2_index.json',PUBLISHED/'runtime_capture_index.json')
        # Early durable self-check result in this SAME job. Never call a zero-sample capture a PASS.
        if number==0:
            emit(stage='runtime_first_root_selfcheck',actual=rows[-1],readback=captured.get('target_readback_evidence',{}) if 'captured' in locals() else 'UNAVAILABLE')
        if shutil.disk_usage(output).free < 4*1024**3:
            raise RuntimeError('REMOTE_STORAGE_BOUND_AFTER_DURABLE_INDEX')
        if any(e.get('reason') in ('SHARED_ENGINE_VULKAN_ICD_FAILURE','SHARED_CAPTURE_INITIALIZATION_FAILURE','REPEATED_SHARED_SYSTEM_TEXTURE_CRASH') for e in errors):break
    if len(rows)!=50:raise RuntimeError('RUNTIME_ROOT_SET_INCOMPLETE')
'''

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--submit',action='store_true');parser.add_argument('--retry-index',type=Path);parser.add_argument('--diagnostic-limit',type=int,default=0);parser.add_argument('--source-owner',action='store_true');args=parser.parse_args()
    source,receipt=bundle(args.retry_index,args.diagnostic_limit,args.source_owner)
    target=prior.RUNTIME/('ue_runtime_owner_submission_receipt.json' if args.source_owner else 'ue_runtime_capture_submission_receipt.json')
    source_path=prior.RUNTIME/('ue_runtime_owner_job.py' if args.source_owner else 'ue_runtime_capture_job.py')
    if target.exists():
        old=json.loads(target.read_text())
        if old.get('remote'):
            version=old['remote'].get('versionNumber')
            saved=prior.RUNTIME/'archive'/old['slug'].rsplit('/',1)[-1]/('ue_runtime_capture_submission_receipt_v'+str(version)+'.json')
            saved.parent.mkdir(parents=True,exist_ok=True)
            if not saved.exists():saved.write_text(target.read_text())
            previous_source=source_path
            previous_saved=saved.with_name('ue_runtime_capture_job_v'+str(version)+'.py')
            if previous_source.exists() and not previous_saved.exists():previous_saved.write_text(previous_source.read_text())
    target.write_text(json.dumps(receipt,indent=2))
    source_path.write_text(source)
    if not args.submit:
        print(json.dumps(dict(status='LOCAL_BUNDLE_SYNTAX_VALID_NOT_UE_COMPILE',bytes=len(source),scope=receipt['scope'])));return
    body=dict(slug=receipt['slug'],newTitle='SOLUM source owner synchronized capture' if args.source_owner else 'SOLUM VFX50 runtime crash boundary' if args.diagnostic_limit else 'SOLUM VFX50 render synchronized capture',text=source,language='python',kernelType='script',isPrivate=True,enableInternet=False,enableGpu=True,
        datasetDataSources=['illuman8/solum-ue511-editor-chunks-private','illuman8/solum-vfx50-native-inputs-20260927','illuman8/solum-vfx50-map-supplement-20260927'],kernelDataSources=['illuman8/solum-vfx50-native-export-repair/1'])
    request=urllib.request.Request('https://www.kaggle.com/api/v1/kernels/push',data=json.dumps(body).encode(),method='POST',headers={'Authorization':'Bearer '+prior.TOKEN.read_text().strip(),'Content-Type':'application/json'})
    with urllib.request.urlopen(request,timeout=60) as response:result=json.load(response)
    receipt['remote']={k:result.get(k) for k in ('versionNumber','error','errorMessage','message','ref') if k in result}
    target.write_text(json.dumps(receipt,indent=2))
    print(json.dumps(receipt['remote']))
    if not result.get('versionNumber') or result.get('error'):raise SystemExit(2)

if __name__=='__main__':main()
