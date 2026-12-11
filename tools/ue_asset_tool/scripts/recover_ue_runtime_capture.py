"""Recover recorded UE state only. No UE restore, simulation or replacement values."""
import base64
import gzip
import hashlib
import json
from pathlib import Path
from ue_runtime_capture_stream import iter_native_frames

def recover_root(source, target):
    raw=source/'frames.jsonl'
    if not raw.is_file():raise ValueError('ORIGINAL_NATIVE_TRACE_UNAVAILABLE')
    target.mkdir(parents=True,exist_ok=True)
    frames=0;accepted=0;particles=0;peaks={};attributes={};last=None
    canonical=hashlib.sha256()
    with raw.open(encoding='utf-8') as stream,gzip.open(target/'frames.jsonl.gz','wt',encoding='utf-8',compresslevel=3) as output:
        for frame in iter_native_frames(stream):
            if last is not None and frame['step']<=last['step']:raise ValueError('NON_MONOTONIC_NATIVE_STEPS')
            line=json.dumps(frame,ensure_ascii=False,separators=(',',':'))+'\n'
            canonical.update(line.encode('utf-8'));output.write(line)
            frames+=1;accepted+=bool(frame.get('cache_frame_accepted'));last=frame
            for emitter in frame.get('emitters',[]):
                key=str(emitter['emitter_index']);n=emitter['instances']
                if n<0:raise ValueError('NEGATIVE_NATIVE_INSTANCE_COUNT')
                if emitter['emitter_index']>=0:particles+=n
                peaks[key]=max(peaks.get(key,0),n)
                attributes.setdefault(key,set())
                for a in emitter['attributes']:
                    attributes[key].add(a['name'])
                    for field,width,size in [('float32_le_aos_base64','float_components',4),('float16_le_aos_base64','half_components',2),('int32_le_aos_base64','int_components',4)]:
                        if len(base64.b64decode(a[field],validate=True))!=n*a[width]*size:
                            raise ValueError('NATIVE_TYPED_ARRAY_SHAPE_MISMATCH')
    digest=hashlib.sha256()
    with gzip.open(target/'frames.jsonl.gz','rb') as restored:
        while True:
            chunk=restored.read(1024*1024)
            if not chunk:break
            digest.update(chunk)
    if digest.hexdigest()!=canonical.hexdigest():raise ValueError('RECOVERY_GZIP_ROUNDTRIP_MISMATCH')
    result=dict(schema='SOLUM_UE_RECORDED_STATE_RECOVERY_V1',status='RAW_STATE_RECOVERED_NATIVE_SUMMARY_UNAVAILABLE' if particles>0 and accepted>0 else 'NO_PARTICLES_OBSERVED_NOT_A_PASS',frames=frames,accepted_frames=accepted,particle_samples=particles,peak_instances=peaks,attributes={k:sorted(v) for k,v in attributes.items()},canonical_state_sha256=canonical.hexdigest(),compressed_bytes=(target/'frames.jsonl.gz').stat().st_size,source_native_cache_paths=[p.name for p in sorted(source.glob('cache_*.uasset'))],identity='NOT_CERTIFIED',native_final_summary='UNAVAILABLE_IN_V3_POSTPROCESS_FAILURE',parity='NOT_TESTED',last_step=last.get('step') if last else None,last_world_time=last.get('world_time') if last else None)
    pngs=sorted(source.glob('reference_[0-9][0-9][0-9][0-9].png'))
    result['reference_images']=len(pngs)
    result['visual_control']='UNAVAILABLE'
    try:
        from PIL import Image,ImageChops
        restore=Image.open(source/'reference_restore.png').convert('RGB')
        sampled=sorted({0,len(pngs)//3,len(pngs)//2,len(pngs)-1}) if pngs else []
        result['visual_control']=dict(samples=len(sampled),changed_samples=sum(ImageChops.difference(Image.open(pngs[i]).convert('RGB'),restore).getbbox() is not None for i in sampled),parity='NOT_TESTED')
    except (ImportError,OSError) as error:result['visual_control']=dict(status='UNAVAILABLE',reason=type(error).__name__)
    import shutil,subprocess
    result['reference_video']='UNAVAILABLE'
    if pngs and shutil.which('ffmpeg'):
        signatures={p.read_bytes()[:3] for p in pngs}
        codec='mjpeg' if signatures=={b'\xff\xd8\xff'} else 'png' if signatures=={b'\x89PN'} else None
        if codec is None:raise ValueError('MIXED_OR_UNKNOWN_SOURCE_IMAGE_CODEC')
        process=subprocess.run(['ffmpeg','-hide_banner','-loglevel','error','-y','-threads','1','-framerate','15','-c:v',codec,'-i',str(source/'reference_%04d.png'),'-c:v','libx264','-threads','1','-crf','18','-pix_fmt','yuv420p',str(target/'reference.mp4')],capture_output=True,timeout=180)
        result['video_encoder']=dict(input_codec=codec,exit_code=process.returncode,stderr=process.stderr.decode(errors='replace')[-4096:])
        video=target/'reference.mp4'
        if process.returncode==0 and video.is_file() and video.stat().st_size>0:result['reference_video']='RECOVERED_UE_SOURCE_NOT_SOLUM'
        else:result['reference_video']='ENCODE_FAILED'
    (target/'capture.json').write_text(json.dumps(result,indent=2))
    return result

def recover_tree(source, output):
    index=json.loads((source/'runtime_capture_index.json').read_text())
    if index['counts']['roots']!=50:raise ValueError('RECOVERY_SOURCE_ROOT_COUNT_NOT_50')
    output.mkdir(parents=True,exist_ok=True)
    rows=[]
    for original in index['roots']:
        folder=original.get('folder')
        if not folder or len(folder)!=32 or any(c not in '0123456789abcdef' for c in folder):raise ValueError('INVALID_ORIGINAL_CAPTURE_FOLDER')
        try:result=recover_root(source/'runtime_capture'/folder,output/folder)
        except Exception as error:result=dict(status='RECOVERY_UNAVAILABLE',reason=str(error) if isinstance(error,ValueError) else type(error).__name__)
        rows.append(dict(asset_path=original['asset_path'],folder=folder,original_status=original['status'],original_reason=original.get('reason'),**result))
        receipt=dict(schema='SOLUM_UE_V3_RECOVERY_INDEX_V1',source_job='illuman8/solum-vfx50-original-runtime-capture/3',engine_version=index['engine_version'],input_archive_sha256=index['input_archive_sha256'],roots=rows,counts=dict(roots=len(rows),recovered=sum(r['status']=='RAW_STATE_RECOVERED_NATIVE_SUMMARY_UNAVAILABLE' for r in rows)),visual_parity='NOT_TESTED')
        (output/'recovered_runtime_capture_index.json').write_text(json.dumps(receipt,indent=2))
        print(json.dumps(dict(stage='recovered_root',asset=original['asset_path'],status=result['status'],frames=result.get('frames'),particles=result.get('particle_samples'))),flush=True)
    return receipt

def recovery_bundle(origin=None):
    helper=Path(__file__).with_name('ue_runtime_capture_stream.py').read_text()
    own_source=Path(__file__).read_text().rsplit("\nif __name__=='__main__':",1)[0]
    own_source=own_source.replace('from ue_runtime_capture_stream import iter_native_frames\n','')
    code=helper+'\n'+own_source
    if origin is not None:
        code+='\nVERIFIED_ORIGIN = '+repr(origin)+'\n'
        code+='''
if __name__ == '__main__':
 import tempfile,urllib.request,shutil
 source=Path(tempfile.mkdtemp(prefix='solum-verified-v3-',dir='/tmp'))
 total=0
 for item in VERIFIED_ORIGIN:
  name=item['name'];relative=Path(name)
  if relative.is_absolute() or '..' in relative.parts:raise RuntimeError('ORIGIN_PATH_ESCAPE')
  target=source/relative;target.parent.mkdir(parents=True,exist_ok=True)
  received=0;digest=hashlib.sha256()
  with urllib.request.urlopen(item['url'],timeout=90) as remote,target.open('wb') as local:
   while True:
    chunk=remote.read(1024*1024)
    if not chunk:break
    received+=len(chunk);total+=len(chunk)
    if received>512*1024**2 or total>2*1024**3 or shutil.disk_usage(source).free<4*1024**3:raise RuntimeError('RECOVERY_DOWNLOAD_STORAGE_BOUND')
    local.write(chunk);digest.update(chunk)
  if item.get('sha256') and digest.hexdigest()!=item['sha256']:raise RuntimeError('ORIGIN_HASH_MISMATCH')
  print(json.dumps(dict(stage='verified_origin_download',name=name,bytes=received,sha256=digest.hexdigest())),flush=True)
 if hashlib.sha256((source/'runtime_capture_index.json').read_bytes()).hexdigest()!='f4e172c4ec329207ed1330ef4eab6c1aa88ba23b75512a9f1822d21e6ea08862':raise RuntimeError('ORIGIN_INDEX_NOT_EXACT_V3')
 recover_tree(source,Path('/kaggle/working/recovered'))
'''
    else:code+='''
if __name__ == '__main__':
 candidates=[p.parent for p in Path('/kaggle/input').rglob('runtime_capture_index.json')]
 Path('/kaggle/working/mount_inventory.json').write_text(json.dumps(dict(input_roots=[p.name for p in Path('/kaggle/input').iterdir()],capture_index_paths=[str(p) for p in candidates]),indent=2))
 if len(candidates)!=1:raise RuntimeError('EXACT_V3_CAPTURE_INPUT_NOT_MOUNTED')
 if hashlib.sha256((candidates[0]/'runtime_capture_index.json').read_bytes()).hexdigest()!='f4e172c4ec329207ed1330ef4eab6c1aa88ba23b75512a9f1822d21e6ea08862':raise RuntimeError('MOUNTED_CAPTURE_INDEX_NOT_EXACT_V3')
 recover_tree(candidates[0],Path('/kaggle/working/recovered'))
'''
    compile(code,'ue_recording_recovery','exec')
    return code

if __name__=='__main__':
    import argparse
    p=argparse.ArgumentParser();p.add_argument('--submit',action='store_true');a=p.parse_args()
    if not a.submit:
        code=recovery_bundle()
        print(json.dumps(dict(status='RECOVERY_BUNDLE_SYNTAX_VALID',bytes=len(code))))
    else:
        import urllib.request
        import submit_ue_stage2_material_field as prior
        from collect_ue_runtime_capture import list_outputs
        import urllib.parse
        headers={'Authorization':'Bearer '+prior.TOKEN.read_text().strip()}
        remote_original=list_outputs('solum-vfx50-original-runtime-capture',headers)
        available={f['fileName']:f for f in remote_original['files']}
        index_name='runtime_capture_index.json'
        with urllib.request.urlopen(available[index_name]['url'],timeout=40) as response:raw=response.read(1024*1024)
        expected='f4e172c4ec329207ed1330ef4eab6c1aa88ba23b75512a9f1822d21e6ea08862'
        if hashlib.sha256(raw).hexdigest()!=expected:raise RuntimeError('AUTHENTICATED_ORIGIN_NOT_EXACT_V3')
        index=json.loads(raw)
        traces=[r for r in index['roots'] if 'runtime_capture/'+r['folder']+'/frames.jsonl' in available]
        names=[index_name]+['runtime_capture/'+r['folder']+'/frames.jsonl' for r in traces]
        # Bounded source-video samples for first two actually recorded roots.
        for row in traces[:2]:
            prefix='runtime_capture/'+row['folder']+'/reference_'
            names.extend(n for n in available if n.startswith(prefix) and n.endswith('.png'))
        origin=[]
        session_ids=set()
        for name in names:
            url=available[name]['url'];parts=urllib.parse.urlparse(url)
            if parts.scheme!='https' or parts.hostname!='www.kaggleusercontent.com':raise RuntimeError('UNEXPECTED_ORIGIN_HOST')
            path=parts.path.split('/')
            if len(path)<4 or path[1]!='kf':raise RuntimeError('UNEXPECTED_ORIGIN_SESSION_PATH')
            session_ids.add(path[2])
            origin.append(dict(name=name,url=url,sha256=expected if name==index_name else None))
        if len(session_ids)!=1:raise RuntimeError('MIXED_ORIGIN_SESSIONS')
        code=recovery_bundle(origin)
        slug='illuman8/solum-vfx50-recover-existing-ue-recordings'
        body=dict(slug=slug,newTitle='SOLUM VFX50 recover existing UE recordings',text=code,language='python',kernelType='script',isPrivate=True,enableInternet=True,enableGpu=False,datasetDataSources=[],kernelDataSources=[])
        req=urllib.request.Request('https://www.kaggle.com/api/v1/kernels/push',data=json.dumps(body).encode(),method='POST',headers={'Authorization':'Bearer '+prior.TOKEN.read_text().strip(),'Content-Type':'application/json'})
        remote=json.load(urllib.request.urlopen(req,timeout=60))
        result={k:remote.get(k) for k in ('versionNumber','error','ref')}
        receipt=dict(schema='SOLUM_UE_V3_RECOVERY_SUBMISSION_V1',source_sha256=hashlib.sha256(code.encode()).hexdigest(),remote=result,source_job='illuman8/solum-vfx50-original-runtime-capture/3',origin_index_sha256=expected,origin_session_ids=sorted(session_ids),recorded_roots=len(traces),selected_source_video_roots=2,download_files=len(names),input_mode='VERIFIED_ORIGINAL_OUTPUT_URLS_NOT_KERNEL_MOUNT',no_editor_restore=True)
        old_path=prior.RUNTIME/'ue_runtime_recovery_submission_receipt.json'
        if old_path.exists():
            old=json.loads(old_path.read_text());version=old.get('remote',{}).get('versionNumber')
            if version:
                saved=prior.RUNTIME/'archive'/('ue_runtime_recovery_receipt_v'+str(version)+'.json');saved.parent.mkdir(exist_ok=True)
                if not saved.exists():saved.write_text(old_path.read_text())
                source_saved=saved.with_suffix('.py')
                if not source_saved.exists():source_saved.write_text((prior.RUNTIME/'ue_runtime_recovery_job.py').read_text())
        (prior.RUNTIME/'ue_runtime_recovery_job.py').write_text(code)
        (prior.RUNTIME/'ue_runtime_recovery_submission_receipt.json').write_text(json.dumps(receipt,indent=2))
        print(json.dumps(receipt))
        if not remote.get('versionNumber') or remote.get('error'):raise SystemExit(2)
