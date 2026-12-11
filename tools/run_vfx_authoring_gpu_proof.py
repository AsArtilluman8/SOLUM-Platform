#!/usr/bin/env python3
"""Project-resource-only branch of existing CoreV2 Filament proof; no new renderer/build."""
import argparse
import fcntl
import hashlib
import json
import math
import os
import re
import secrets
from pathlib import Path
import shutil
import struct
import subprocess
import tempfile
import time
import zipfile
import zlib

ROOT = Path(__file__).resolve().parents[1]
STUDIO_PROJECT_MAX_BYTES = 32 * 1024 * 1024


def studio_view_profile(value, studio, motion=False):
    """One explicit diagnostic variable; never infer an author's effective view."""
    if value is None:
        return 'FILAMENT_DEFAULT'
    if value != 'UE51_CONSTRUCTOR' or not studio or motion:
        raise ValueError('STUDIO_VIEW_PROFILE_REQUIRES_EXPLICIT_STILL_REVIEW')
    return value


def studio_input_files(studio):
    """Bound the complete cold collection, including PNG container overhead.

    One admitted 2048 RGBA resource can itself exceed16MiB encoded; the review
    collection also contains documents and two small unchanged regression slots.
    Device decode and aggregate resource budgets remain separately enforced.
    """
    files=list(Path(studio).rglob('*'))
    if len(files)>128 or any(p.is_symlink() for p in files):
        raise ValueError('STUDIO_PROJECT_FILE_BUDGET_OR_SYMLINK')
    files=[p for p in files if p.is_file()]
    if sum(p.stat().st_size for p in files)>STUDIO_PROJECT_MAX_BYTES:
        raise ValueError('STUDIO_PROJECT_BYTE_BUDGET')
    return files


def digest(path):
    value = hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            value.update(block)
    return value.hexdigest()


def needs_native_ui_support(jar,build,source):
    """Older proof jars lack the bridge; current targeted builds already own it."""
    with zipfile.ZipFile(jar) as archive:
        present='com/solum/engine/vfx/SolumVfxNativeStudio.class' in archive.namelist()
    if not present:return True
    if build.get('inputs_sha256',{}).get(str(source))!=digest(source):
        raise ValueError('COMPILED_NATIVE_UI_SOURCE_PROVENANCE_MISSING_OR_CHANGED')
    return False


def battery(allow_unavailable=False):
    try:
        result = subprocess.run(['/data/data/com.termux/files/usr/bin/termux-battery-status'],
                                # Same bounded IPC allowance as the outer phone
                                # guard. Observed Termux API responses exceed12s;
                                # this changes no temperature threshold/fallback.
                                capture_output=True, text=True, timeout=2 if allow_unavailable else 25, check=True)
        data = json.loads(result.stdout)
        temperature = data.get('temperature')
        if type(temperature) not in (float, int) or not 0 < temperature < 80:
            raise ValueError('BATTERY_TEMPERATURE_UNAVAILABLE')
        return {'battery_temperature_c': temperature, 'plugged': data.get('plugged'),
                'source': 'TERMUX_API_BATTERY_NOT_SOC_SENSOR'}
    except (OSError,ValueError,subprocess.SubprocessError) as error:
        if not allow_unavailable:raise
        return {'battery_temperature_c':None,'plugged':None,
                'source':'UNAVAILABLE_USER_AUTHORIZED_PREVIEW_EXCEPTION',
                'reason_code':type(error).__name__}


def no_gpu_owner():
    result = subprocess.run(['ps', '-eo', 'pid,args'], capture_output=True, text=True, check=True)
    for line in result.stdout.splitlines()[1:]:
        android_gpu=('app_process' in line and any(name in line for name in
            ('com.solum.engine.vfx.SolumVfx','com.solum.engine.vfx.SolumReel')))
        # The CPU-only authoring JVM shares this package prefix. It owns no
        # Android Engine/Surface and must not impersonate an active GPU test.
        if android_gpu or any(name in line for name in
                              ('record_queen_movie.py','run_vfx_visual_proof.sh')):
            raise ValueError('EXISTING_GPU_TEST_OWNER:' + line.split()[0])


def png(color, second=None):
    def chunk(kind, data):
        return struct.pack('>I', len(data)) + kind + data + struct.pack('>I', zlib.crc32(kind + data))
    width = 64 if second else 32
    row = bytes(color) * 32 + (bytes(second) * 32 if second else b'')
    return (b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', width,32,8,6,0,0,0))
            + chunk(b'IDAT', zlib.compress((b'\0' + row) * 32)) + chunk(b'IEND', b''))


def verified_example_payloads(assets,resources):
    """All independent dependency rejects BEFORE packaging or device execution."""
    if len(resources)>128:raise ValueError('EXAMPLE_RESOURCE_CLOSURE_BUDGET')
    assets=assets.resolve();payloads={};identities={};failures=[]
    for row in resources:
        if row['storage']=='PROCEDURAL':continue
        name=row['packaged_path'];path=(assets/name).resolve()
        reason=None
        if row['storage']!='PACKAGED':reason='PROJECT_PACK_REQUIRED'
        elif not name.startswith('env/p63/vfx/hero/') or assets not in path.parents:reason='PATH_ESCAPE'
        elif not path.is_file():reason='MISSING'
        elif path.stat().st_size!=row['bytes'] or digest(path)!=row['sha256']:reason='CONTENT_CHANGED'
        elif name in identities and identities[name]!=(row['bytes'],row['sha256']):reason='PATH_IDENTITY_CONFLICT'
        if reason:failures.append(dict(id=row['id'],reason=reason));continue
        payloads[name]=path;identities[name]=(row['bytes'],row['sha256'])
    if sum(p.stat().st_size for p in payloads.values())>32*1024*1024:
        failures.append(dict(id='PACK',reason='BYTE_BUDGET_32MIB'))
    if failures:raise ValueError('EXAMPLE_DEPENDENCY_BATCH_REJECTED:'+json.dumps(failures))
    return payloads


def write_asset_overlay(destination,manifest,payloads):
    with zipfile.ZipFile(destination,'w') as archive:
        archive.writestr('assets/env/p63/vfx/hero/hero_resource_manifest.json',json.dumps(manifest))
        for name,path in sorted(payloads.items()):
            archive.write(path,'assets/'+name)
    with zipfile.ZipFile(destination) as archive:
        if archive.testzip() is not None:raise ValueError('ASSET_OVERLAY_CRC_FAILED')
        if set(archive.namelist())!=set(['assets/env/p63/vfx/hero/hero_resource_manifest.json']+['assets/'+name for name in payloads]):
            raise ValueError('ASSET_OVERLAY_DEPENDENCY_CLOSURE_MISMATCH')


def validate_surface_evidence(proof, windows):
    """Require downstream mutually exclusive branch receipts, not plan selection."""
    surface=proof.get('surface_proof',{})
    if surface.get('status')!='SURFACE_DECAL_MECHANICS_PASS':
        raise ValueError('SURFACE_PROOF_NOT_COMPLETE')
    expected={'STONE':['stone_chips'],'METAL':['metal_sparks'],'WATER':['water_ripple','water_droplets']}
    conditional={layer for layers in expected.values() for layer in layers}
    for name,required in expected.items():
        rows=windows.get('09_SURFACE_'+name,{})
        for layer in conditional:
            count=rows.get(layer,{}).get('max_quads',0)
            if (layer in required)!=(count>0):
                raise ValueError('SURFACE_BRANCH_EXECUTION_MISMATCH:'+name+':'+layer)
    if surface.get('decal_uncertified_pixels')!=0 or surface.get('decal_certified_pixels',0)<=8 or surface.get('restore_pixels')!=0:
        raise ValueError('DECAL_CONTROL_OR_RESTORE_MISMATCH')
    if windows.get('11_DECAL_CERTIFIED',{}).get('impact_surface_decal',{}).get('max_quads',0)<=0:
        raise ValueError('CERTIFIED_DECAL_DOWNSTREAM_MISSING')
    if windows.get('10_DECAL_UNCERTIFIED',{}).get('impact_surface_decal',{}).get('max_quads',0)!=0:
        raise ValueError('UNCERTIFIED_DECAL_DOWNSTREAM_DRAWN')
    return surface


def studio_samples(raw):
    if raw is None:
        return [dict(id=f'{1+i*3+j:02}_{name.upper()}_{view}',effect=name,view=view,frames=12 if name=='slash' else 40)
                for i,name in enumerate(('smoke','fire','slash')) for j,view in enumerate(('FRONT','SIDE','BACK'))]
    if len(raw.encode())>8192:raise ValueError('STUDIO_SAMPLES_BYTE_BUDGET')
    try:rows=json.loads(raw)
    except ValueError as error:raise ValueError('STUDIO_SAMPLES_JSON') from error
    if not isinstance(rows,list) or not 1<=len(rows)<=12:raise ValueError('STUDIO_SAMPLES_COUNT')
    ids=set()
    for row in rows:
        if not isinstance(row,dict) or not {'id','effect','view','frames'}<=set(row) or set(row)-{'id','effect','view','frames','construction_timeline'}:raise ValueError('STUDIO_SAMPLES_SCHEMA')
        if 'construction_timeline' in row:
            t=row['construction_timeline']
            if (not isinstance(t,dict) or not {'source_sha256','layer_ids','packet'}<=set(t) or set(t)-{'source_sha256','layer_ids','packet','geometry_files'}
                    or not isinstance(t['source_sha256'],str) or not re.fullmatch('[0-9a-f]{64}',t['source_sha256'])
                    or not isinstance(t['layer_ids'],list) or not 1<=len(t['layer_ids'])<=24
                    or any(not isinstance(k,str) or not re.fullmatch('[A-Za-z0-9_.-]{1,96}',k) for k in t['layer_ids'])
                    or len(t['layer_ids'])!=len(set(t['layer_ids']))
                    or not isinstance(t['packet'],list) or not 5*len(t['layer_ids'])<=len(t['packet'])<=2048
                    or any(type(v) not in (int,float) or not math.isfinite(v) for v in t['packet'])):
                raise ValueError('STUDIO_CONSTRUCTION_TIMELINE_SCHEMA')
            if 'geometry_files' in t:
                files=t['geometry_files']
                if (not isinstance(files,list) or not 1<=len(files)<=len(t['layer_ids'])
                    or any(not isinstance(f,dict) or set(f)!={'layer','path','sha256'}
                        or type(f['layer'])is not int or not 0<=f['layer']<len(t['layer_ids'])
                        or not isinstance(f['path'],str) or not re.fullmatch(r'[A-Za-z0-9_-]+\.svxf',f['path'])
                        or not isinstance(f['sha256'],str) or not re.fullmatch('[0-9a-f]{64}',f['sha256']) for f in files)
                    or len({f['layer'] for f in files})!=len(files)):
                    raise ValueError('STUDIO_CONSTRUCTION_GEOMETRY_SCHEMA')
        ident=row['id']
        if (not isinstance(ident,str) or not re.fullmatch('[A-Z0-9_]{1,48}',ident)
                or ident in ('00_BASELINE','10_RESTORE') or ident in ids):raise ValueError('STUDIO_SAMPLES_ID')
        ids.add(ident)
        if row['effect'] not in ('smoke','fire','slash') or row['view'] not in ('FRONT','SIDE','BACK'):
            raise ValueError('STUDIO_SAMPLES_EFFECT_OR_VIEW')
        if type(row['frames'])is not int or not 1<=row['frames']<=120:raise ValueError('STUDIO_SAMPLES_FRAME_BUDGET')
    if sum(r['frames'] for r in rows)>720:raise ValueError('STUDIO_SAMPLES_TOTAL_FRAME_BUDGET')
    return rows


def studio_origins(examples):
    result={}
    for entry in examples['examples']:
        if 'origin' not in entry:continue
        origin=entry['origin']
        if (not isinstance(origin,list) or len(origin)!=3 or any(
                type(v) not in (int,float) or not math.isfinite(v) or abs(v)>100 for v in origin)):
            raise ValueError('STUDIO_PROJECT_ORIGIN_RANGE')
        result[entry['id']]=list(origin)
    return result


def studio_review_size(size):
    if size is None:return [384,384]
    if (not isinstance(size,list) or len(size)!=2 or any(type(v)is not int or not 384<=v<=1280 for v in size)
            or size[0]*size[1]>1024*1024):
        raise ValueError('STUDIO_REVIEW_VIEWPORT_RANGE')
    return list(size)


def validate_studio_samples(proof,samples,origins=None):
    rows=proof.get('examples')
    if not isinstance(rows,list) or len(rows)!=len(samples):raise ValueError('STUDIO_SAMPLES_RECEIPT_COUNT')
    for row,sample in zip(rows,samples):
        age=row.get('component_age_seconds')
        if (row.get('capture_id')!=sample['id'] or row.get('id')!=sample['effect']
                or row.get('view')!=sample['view'] or row.get('frame_count')!=sample['frames']
                or type(age) not in (int,float) or not math.isfinite(age)
                or abs(age-(sample['frames']-1)*.035)>.0001):
            raise ValueError('STUDIO_SAMPLES_NATIVE_IDENTITY_OR_CLOCK_MISMATCH')
        if origins and sample['effect'] in origins:
            actual=row.get('request_origin')
            if (not isinstance(actual,list) or len(actual)!=3 or any(
                    type(v) not in (int,float) or not math.isfinite(v) or abs(v-e)>1e-5
                    for v,e in zip(actual,origins[sample['effect']]))):
                raise ValueError('STUDIO_SAMPLES_NATIVE_REQUEST_ORIGIN_MISMATCH')


def validate_studio_dynamic_defaults(row):
    if (row.get('status')!='DYNAMIC_DEFAULT_ZERO_NATIVE_PROVEN' or row.get('same_presenter') is not True
            or row.get('disabled_to_zero_pixels',0)<=40
            or row.get('dithering_control')!='NONE_ALL_STATES_DIAGNOSTIC_ONLY'
            or any(type(row.get(key)) is not int or row[key]!=0 for key in ('source_repeat_pixels','zero_to_empty_pixels','zero_undo_pixels',
                'base_undo_pixels','absent_to_disabled_pixels','reopen_to_base_pixels'))):
        raise ValueError('DYNAMIC_DEFAULTS_NATIVE_PIXEL_OR_LIFECYCLE_UNPROVEN')


def validate_studio_dynamic_diversity(proof):
    """Explicit three-particle fixture gate; not a generic visual/particle-ID oracle."""
    rows=proof.get('examples');spans_count=0;vector_count=0
    if not isinstance(rows,list) or not rows:raise ValueError('DYNAMIC_DIVERSITY_NO_CAPTURES')
    if proof.get('restore_changed_pixels')!=0 or proof.get('environment_restored') is not True:
        raise ValueError('DYNAMIC_DIVERSITY_RESTORE_UNPROVEN')
    for row in rows:
        data=row.get('authored_dynamic0',{})
        spans=data.get('spans')
        if data.get('scope')!='INDEXED_UPLOAD_DYNAMIC0_NOT_PARTICLE_IDS_OR_GPU_READBACK' or not isinstance(spans,list) or not spans:
            raise ValueError('DYNAMIC_DIVERSITY_UPLOAD_UNAVAILABLE')
        for span in spans:
            vectors=span.get('vectors')
            if not isinstance(vectors,list):raise ValueError('DYNAMIC_DIVERSITY_VECTORS_MISSING')
            unique=set()
            for vector in vectors:
                if not isinstance(vector,list) or len(vector)!=4 or any(type(x) not in (int,float) or not math.isfinite(x) for x in vector):
                    raise ValueError('DYNAMIC_DIVERSITY_VECTOR_INVALID')
                unique.add(tuple(vector))
            if len(unique)<3:raise ValueError('DYNAMIC_DIVERSITY_GROUP_SHARED_OR_UNDER_SAMPLED')
            spans_count+=1;vector_count+=len(unique)
    return dict(spans=spans_count,vectors=vector_count)


def studio_environment(studio,lit_receiver,ambient_lux):
    if type(ambient_lux) not in (int,float) or not math.isfinite(ambient_lux) or not 0<=ambient_lux<=100000:
        raise ValueError('STUDIO_ENVIRONMENT_AMBIENT_RANGE')
    if not studio:
        if lit_receiver or ambient_lux:raise ValueError('STUDIO_ENVIRONMENT_REQUIRES_STUDIO')
        return None
    return dict(receiver='SCENE_LIT' if lit_receiver else 'UNLIT_DIAGNOSTIC',
                ambient_lux=float(ambient_lux),sun_lux=100000.0,sh_bands=1,sh_rgb=[1.0,1.0,1.0])


def validate_studio_environment_control(proof,requested):
    lux=proof.get('ambient_lux')
    if (type(lux) not in (int,float) or not math.isfinite(lux)
            or abs(lux-requested['ambient_lux'])>.01
            or proof.get('receiver_scene_lit') is not (requested['receiver']=='SCENE_LIT')
            or proof.get('ambient_installed') is not (requested['ambient_lux']>0)
            or proof.get('environment_restored') is not True):
        raise ValueError('STUDIO_ENVIRONMENT_ACTUAL_BINDING_OR_RESTORE_MISMATCH')


def studio_dependency_commands(root,row):
    """Pack identity belongs to the project, never its smoke/fire/slash position."""
    ops=[];pack=row.get('resource_pack')
    if pack is not None:
        if not isinstance(pack,str) or not pack or Path(pack).is_absolute() or '..' in Path(pack).parts:
            raise ValueError('STUDIO_PACK_PATH_ESCAPE')
        root=Path(root).resolve();file=(root/pack).resolve()
        if root not in file.parents or not file.is_file():raise ValueError('STUDIO_PACK_MISSING_OR_ESCAPE')
        ops.append(dict(op='pack.open',path=pack))
    return ops+[dict(op='load',path='effect.svfx'),dict(op='dependencies')]


def validate_warm_preview(proof):
    steps=proof.get('steps_per_snapshot',5)
    if type(steps)is not int or not 2<=steps<=120:raise ValueError('STUDIO_WARM_SAMPLE_STEPS')
    expected_age=(steps-1)*.035
    if steps!=5 and (proof.get('reopen_pixels_gt8')!=0 or proof.get('redo_undo_document_roundtrip')is not True):
        raise ValueError('STUDIO_WARM_REOPEN_OR_REDO_MISSING')
    rows=proof.get('updates',[]);textures=proof.get('texture_count',0)
    if (proof.get('status')!='WARM_COMPONENT_REPLACEMENT_PROVEN'
            or proof.get('source_component_parity_pixels_gt8')!=0 or proof.get('color_edit_pixels_gt8',0)<=40
            or proof.get('undo_pixels_gt8')!=0 or proof.get('invalid_candidate_kept_document')is not True
            or proof.get('soak_iterations')!=64 or proof.get('max_concurrent_components',99)>2
            or proof.get('components_after_close')!=0 or proof.get('textures_after_backend_release')!=0
            or proof.get('scene_restore_pixels_gt8')!=0 or not 0<textures<=256 or len(rows)!=68):
        raise ValueError('STUDIO_WARM_OWNER_PARITY_OR_RESTORE_FAILED')
    for i,row in enumerate(rows):
        if (row.get('update')!=i or row.get('textures')!=textures or row.get('components')!=1
                or abs(row.get('actual_age_seconds',-99)-expected_age)>.0001):
            raise ValueError('STUDIO_WARM_UPDATE_OR_CACHE_FAILED')
    if rows[1].get('document_sha256')!=rows[3].get('document_sha256') or rows[1].get('document_sha256')==rows[2].get('document_sha256'):
        raise ValueError('STUDIO_WARM_UNDO_DOCUMENT_IDENTITY_FAILED')


def studio_record_effects(items):
    if items is None:return ['smoke','fire','slash']
    if (not isinstance(items,list) or not 1<=len(items)<=3 or any(not isinstance(item,str) for item in items)
            or len(set(items))!=len(items)
            or any(item not in ('smoke','fire','slash') for item in items)):
        raise ValueError('STUDIO_RECORD_EFFECT_SELECTION')
    return list(items)


def studio_capture_names(samples,*,control=False,warm=False,record=False):
    """Each execution mode admits only captures it actually produces."""
    if control:return ('00_BASELINE.png','control_frame.png','CONTROL_RESTORE.png')
    if warm:return ('00_BASELINE.png','WARM_SOURCE.png','WARM_SOURCE_REPEAT.png','WARM_00.png','WARM_01.png','WARM_02.png','WARM_03.png','WARM_RESTORE.png')
    if record:return ('00_BASELINE.png','10_RESTORE.png')
    return ('00_BASELINE.png',)+tuple(row['id']+'.png' for row in samples)+('10_RESTORE.png',)


def admit_studio_recording(project,evidence,identity,selected_effects=None):
    if len(evidence)!=3:raise ValueError('STUDIO_RECORD_THREE_EVIDENCE_RUNS_REQUIRED')
    admitted=[]
    selected=('smoke','fire','slash') if selected_effects is None else tuple(selected_effects)
    if not selected or set(selected)-{'smoke','fire','slash'} or len(set(selected))!=len(selected):
        raise ValueError('STUDIO_RECORD_EFFECT_SELECTION')
    for effect,directory in zip(('smoke','fire','slash'),evidence):
        if effect not in selected:continue
        directory=Path(directory).resolve(strict=True)
        receipt=json.loads((directory/'run_receipt.json').read_text())
        proof_file=directory/'project_gpu_receipt.json';proof=json.loads(proof_file.read_text())
        if (receipt.get('status') not in ('STUDIO_SPATIAL_REVIEW_CAPTURED','STUDIO_TEMPORAL_REVIEW_CAPTURED')
                or proof.get('status')!=receipt['status'] or receipt.get('gpu_executed')is not True
                or proof.get('restore_changed_pixels')!=0 or proof.get('environment_restored')is not True
                or receipt.get('proof_sha256')!=digest(proof_file)
                or any(receipt.get(k,False if k=='studio_bloom_requested' else None)!=v for k,v in identity.items())):
            raise ValueError('STUDIO_RECORD_NATIVE_EVIDENCE_IDENTITY:'+effect)
        old={}
        for file,sha in receipt.get('studio_inputs_sha256',{}).items():
            parts=Path(file).parts
            if effect in parts:
                suffix=Path(*parts[parts.index(effect)+1:]).as_posix()
                if suffix in old:raise ValueError('STUDIO_RECORD_DUPLICATE_INPUT:'+effect)
                old[suffix]=sha
        current={p.relative_to(Path(project)/effect).as_posix():digest(p)
                 for p in (Path(project)/effect).rglob('*') if p.is_file()}
        if not current or current!=old:raise ValueError('STUDIO_RECORD_PROJECT_CHANGED:'+effect)
        seen=set();images={}
        for row in proof.get('examples',[]):
            if row.get('id')!=effect:continue
            # Legacy assignment spans do not include native construction stage
            # renderables. Admit those only with complete actual GPU sequence
            # evidence; a declared timeline/layer count alone is insufficient.
            native=row.get('native_execution',{})
            native_ready=(native.get('native_gpu_stage_executed') is True
                and type(native.get('native_gpu_stages')) is int and native['native_gpu_stages']>0
                and native.get('native_gpu_accepted_stages')==native['native_gpu_stages']
                and native.get('minimum_accepted_sequence',0)>0)
            if row.get('native_assignments',0)<=0 and not native_ready:continue
            capture=row.get('capture_id','')
            if not isinstance(capture,str) or not re.fullmatch('[A-Z0-9_]{1,48}',capture):raise ValueError('STUDIO_RECORD_CAPTURE_ID')
            file=directory/(capture+'.png');sha=receipt.get('captures_sha256',{}).get(file.name)
            if not sha or file.is_symlink() or not file.is_file() or digest(file)!=sha:
                raise ValueError('STUDIO_RECORD_FRAME_CHANGED:'+effect)
            seen.add(row.get('view'));images[file.name]=sha
        if not {'FRONT','SIDE','BACK'}<=seen:raise ValueError('STUDIO_RECORD_THREE_NATIVE_VIEWS_REQUIRED:'+effect)
        admitted.append(dict(effect=effect,run=str(directory),receipt_sha256=digest(directory/'run_receipt.json'),
            proof_sha256=digest(proof_file),source_files=current,captures_sha256=images))
    return admitted


def verify_studio_movie(file,expected_frames=180):
    if type(expected_frames)is not int or not 1<=expected_frames<=601:
        raise ValueError('STUDIO_RECORD_EXPECTED_FRAME_BUDGET')
    if not file.is_file() or not 0<file.stat().st_size<=16*1024*1024:raise ValueError('STUDIO_RECORD_MOVIE_BYTE_BUDGET')
    data=subprocess.run(['ffprobe','-v','error','-count_frames','-select_streams','v:0',
        '-show_entries','stream=width,height,nb_read_frames,r_frame_rate,duration','-of','json',str(file)],
        capture_output=True,text=True,check=True,timeout=20)
    stream=json.loads(data.stdout)['streams'][0]
    if (stream.get('width')!=384 or stream.get('height')!=384 or stream.get('nb_read_frames')!=str(expected_frames)
            or stream.get('r_frame_rate')!='60/1' or abs(float(stream.get('duration',0))-expected_frames/60)>.04):
        raise ValueError('STUDIO_RECORD_MOVIE_FRAME_OR_CLOCK_MISMATCH')
    subprocess.run(['ffmpeg','-v','error','-xerror','-threads','1','-i',str(file),'-f','null','-'],
        capture_output=True,check=True,timeout=30)
    return dict(path=str(file),sha256=digest(file),bytes=file.stat().st_size,stream=stream,
                full_decode='PASS',capture_clock_hz=60,realtime_fps='NOT_MEASURED')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--compiled', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--sdk', type=Path, default=Path('/data/data/com.termux/files/home/android-sdk'))
    parser.add_argument('--apk', type=Path, default=Path('/storage/emulated/0/Download/SOLUM_APK/SOLUM_ENGINE_LATEST.apk'))
    parser.add_argument('--runtime-carrier',type=Path,help='Explicit non-APK ZIP of accepted runtime DEX/libc++;control-host only,no APK build/install')
    parser.add_argument('--preview-profile',type=Path,help='Saved bounded preview contract;exclusive with individual preview overrides')
    parser.add_argument('--compiler-heap-mib',type=int,choices=(64,96,128,256),default=256)
    parser.add_argument('--dex-heap-mib',type=int,choices=(96,128,256,384),default=384)
    parser.add_argument('--native', type=Path, default=ROOT / '_work/filament_v1714_patchcheck/out/cmake-filament-jni-arm64-v5/libfilament-jni.so')
    parser.add_argument('--facing-native',type=Path,help='Explicit existing VFX math JNI candidate with surface ABI1; no second renderer')
    parser.add_argument('--stage-native',type=Path,help='Trusted existing cold C++ stage compiler JNI;no native build')
    parser.add_argument('--stage-support-dir',type=Path,help='Trusted existing shaderc/glslang dependencies for stage compiler')
    parser.add_argument('--atlas-lod0', action='store_true', help='Diagnostic-only energy material LOD0, never replaces production assets')
    parser.add_argument('--atlas-uv', action='store_true', help='Diagnostic-only fragment output of actual GPU UV attributes')
    parser.add_argument('--curves', action='store_true', help='A04 curve/time/path branch of the same presenter, at most eight stills')
    parser.add_argument('--image', type=Path, help='A05 prepared32x32 sRGB color fixture directory; uses same resource proof')
    parser.add_argument('--video', type=Path, help='A06 prepared2frame32px sRGB atlas diagnostic; same executor')
    parser.add_argument('--examples', type=Path, help='A08 command-generated fire/trail/impact projects; keyframes first')
    parser.add_argument('--record', action='store_true', help='After A08 keyframe gates, existing hardware Reel capture,393frames at512sq')
    parser.add_argument('--surfaces', action='store_true', help='A08 certified finite receiver, Stone/Metal/Water and isolated decal controls')
    parser.add_argument('--studio', type=Path, help='V2 spatial review projects: fixed-state front/side/back, no quality PASS')
    parser.add_argument('--allow-unavailable-temperature',action='store_true',
                        help='Explicit user-authorized preview exception only; missing temperature is recorded UNAVAILABLE, known >45C still stops')
    parser.add_argument('--studio-bloom',action='store_true',help='Explicit shared Filament bloom view preset, not effect tuning/quality proof')
    parser.add_argument('--studio-lit-receiver',action='store_true',help='Diagnostic plane receives actual Filament scene light')
    parser.add_argument('--studio-view-profile', choices=('UE51_CONSTRUCTOR',),
                        help='Explicit existing source-film diagnostic; NOT author camera parity or a product default')
    parser.add_argument('--studio-ambient-lux',type=float,default=0,help='Opt-in constant1bandSH irradiance; not a sky/production environment')
    parser.add_argument('--studio-samples',help='Bounded JSON phase array: id/effect/view/frames; no timing/quality PASS')
    parser.add_argument('--studio-dynamic-defaults',action='store_true',help='Explicit first sampled fixture: native bound-zero/disabled/absent/Undo/reopen, same presenter; not AAA')
    parser.add_argument('--studio-evidence',nargs=3,type=Path,help='Existing native keyframe run directories for smoke/fire/slash, required for studio recording')
    parser.add_argument('--studio-record-effects',nargs='+',choices=('smoke','fire','slash'),help='Record only selected clips; preserve unrelated verified movies')
    parser.add_argument('--studio-warm',action='store_true',help='One-Engine component replacement/Undo/cache proof; NOT live Graph UI')
    parser.add_argument('--studio-warm-frames',type=int,default=5,help='Explicit active sample frame count for warm proof; same source/candidate clock,2..120')
    parser.add_argument('--studio-control',action='store_true',help='Bounded240s persistent native control host, on-demand actual frames; not continuous playback')
    parser.add_argument('--studio-native-ui',type=Path,help='Explicit UI-only native library; requires studio-control, same Engine/frame')
    parser.add_argument('--studio-control-size',nargs=2,type=int,metavar=('WIDTH','HEIGHT'),help='Bounded offscreen control viewport, default384x384')
    parser.add_argument('--studio-review-size',nargs=2,type=int,metavar=('WIDTH','HEIGHT'),help='Explicit still review resolution, max1Mpx; not FPS or recording')
    args = parser.parse_args()
    saved_profile=None;profile_pin=None
    if args.preview_profile:
        if (not args.studio_control or args.studio_control_size is not None or args.studio_bloom
                or args.studio_lit_receiver or args.studio_ambient_lux!=0 or args.studio_view_profile is not None):
            parser.error('SAVED_PREVIEW_PROFILE_REQUIRES_CONTROL_WITHOUT_OVERRIDES')
        from vfx_public_bundle import preview_profile
        raw=args.preview_profile.read_bytes();saved_profile=preview_profile(raw);profile_pin=hashlib.sha256(raw).hexdigest()
        args.studio_control_size=[saved_profile['width'],saved_profile['height']]
        args.studio_bloom=saved_profile['bloom'];args.studio_lit_receiver=saved_profile['receiver_lit'];args.studio_ambient_lux=saved_profile['ambient_lux']
    carrier_identity=None
    if args.runtime_carrier:
        if not args.studio_control:parser.error('RUNTIME_CARRIER_REQUIRES_BOUNDED_CONTROL_HOST')
        with zipfile.ZipFile(args.runtime_carrier) as archive:
            carrier_identity=json.loads(archive.read('solum-runtime-carrier.json'))
            files=carrier_identity.get('files',{})
            if (carrier_identity.get('schema')!='solum.vfx.accepted-runtime-carrier/v1'
                    or set(files)!={'classes.dex','lib/arm64-v8a/libc++_shared.so'}
                    or set(archive.namelist())!=set(files)|{'solum-runtime-carrier.json'}
                    or len(archive.namelist())!=3):parser.error('RUNTIME_CARRIER_LAYOUT')
            for name,pin in files.items():
                entry=archive.getinfo(name)
                if entry.file_size>32*1024*1024 or hashlib.sha256(archive.read(name)).hexdigest()!=pin:
                    parser.error('RUNTIME_CARRIER_IDENTITY')
        args.apk=args.runtime_carrier
    if not 2<=args.studio_warm_frames<=120 or (args.studio_warm_frames!=5 and not args.studio_warm):
        parser.error('STUDIO_WARM_SAMPLE_STEPS_CONTEXT')
    if args.studio_bloom and not args.studio:parser.error('STUDIO_BLOOM_REQUIRES_STUDIO')
    if args.studio_dynamic_defaults and (not args.studio or args.record or args.studio_control or args.studio_warm):
        parser.error('DYNAMIC_DEFAULTS_REQUIRE_STILL_STUDIO')
    try:view_profile=studio_view_profile(args.studio_view_profile, bool(args.studio),
        args.record or args.studio_control or args.studio_warm)
    except ValueError as error:parser.error(str(error))
    try:review_size=studio_review_size(args.studio_review_size)
    except ValueError as error:parser.error(str(error))
    if args.studio_review_size and (not args.studio or args.record or args.studio_control or args.studio_warm):
        parser.error('STUDIO_REVIEW_SIZE_REQUIRES_STILL_REVIEW_ONLY')
    if args.studio_native_ui and (not args.studio_control or not args.studio_native_ui.is_file()):
        parser.error('STUDIO_NATIVE_UI_REQUIRES_CONTROL_AND_LIBRARY')
    if args.studio_control_size and (not args.studio_control or
            any(v<384 or v>1280 for v in args.studio_control_size) or
            args.studio_control_size[0]*args.studio_control_size[1]>1024*1024):
        parser.error('STUDIO_CONTROL_SIZE_REQUIRES_CONTROL_MAX_1MPIXEL_384_TO_1280')
    try:environment=studio_environment(args.studio,args.studio_lit_receiver,args.studio_ambient_lux)
    except ValueError as error:parser.error(str(error))
    if args.studio_warm and (not args.studio or args.record or args.studio_samples is not None):
        parser.error('STUDIO_WARM_REQUIRES_STUDIO_ONLY')
    if args.studio_control and (not args.studio or args.record or args.studio_warm or args.studio_samples is not None):
        parser.error('STUDIO_CONTROL_REQUIRES_STUDIO_ONLY')
    try:record_effects=studio_record_effects(args.studio_record_effects)
    except ValueError as error:parser.error(str(error))
    if args.studio_record_effects is not None and not (args.studio and args.record):parser.error('STUDIO_RECORD_SELECTION_REQUIRES_STUDIO_RECORD')
    if args.studio_samples and not args.studio:parser.error('STUDIO_SAMPLES_REQUIRE_STUDIO')
    try:samples=studio_samples(args.studio_samples)
    except ValueError as error:parser.error(str(error))
    if args.atlas_lod0 and args.atlas_uv: parser.error('Choose one material diagnostic')
    if args.curves and (args.atlas_lod0 or args.atlas_uv): parser.error('Curve proof uses existing production materials')
    if args.image and (args.curves or args.atlas_lod0 or args.atlas_uv): parser.error('Image proof uses ordinary production resource branch')
    if args.video and (args.image or args.curves or args.atlas_lod0 or args.atlas_uv): parser.error('Video proof uses production baked clip branch')
    if args.examples and (args.video or args.image or args.curves or args.atlas_lod0 or args.atlas_uv): parser.error('Examples use production native branch')
    if args.record and not (args.examples or args.studio):parser.error('Recording requires --examples or --studio')
    if args.studio and args.record and (not args.studio_evidence or args.studio_samples is not None):
        parser.error('Studio recording requires --studio-evidence and uses recorded clips, not --studio-samples')
    if args.surfaces and not args.examples:parser.error('Surface proof requires --examples')
    if args.studio and any((args.examples,args.surfaces,args.video,args.image,args.curves,args.atlas_uv,args.atlas_lod0)):
        parser.error('Studio review is an independent production-material capture mode')
    args.output.mkdir(parents=True, exist_ok=True)
    if args.studio_control and any((args.output/name).exists() for name in ('control_access.json','control_ready.json')):
        parser.error('CONTROL_OUTPUT_MUST_BE_FRESH_NO_STALE_CHANNEL_REUSE')
    receipt_path = args.output / 'run_receipt.json'
    receipt = {'kind': 'SOLUM_AUTHORING_GPU_RESOURCE_PROOF_V1', 'status': 'STARTED',
               'performance_verdict': 'NOT_MEASURED', 'final_vfx_visual_verdict': 'NOT_RUN',
               'apk_build': False, 'native_build': False, 'soc_temperature': 'UNAVAILABLE',
               'foreground_gpu_use': 'NOT_CONTROLLED_NO_TIMING_CLAIM', 'thermal_cap_c': 45}
    receipt['temperature_unavailable_user_override']=args.allow_unavailable_temperature
    receipt['studio_bloom_requested']=args.studio_bloom
    receipt['material_mode'] = ('UV_ATTRIBUTE_DIAGNOSTIC_ONLY' if args.atlas_uv else
                                'LOD0_DIAGNOSTIC_ONLY' if args.atlas_lod0 else 'EXISTING_PRODUCTION_MATERIAL')
    if environment is not None:receipt['studio_environment_control']=environment
    if args.studio:receipt['studio_samples']=samples

    def save():
        temporary = receipt_path.with_suffix('.json.tmp')
        temporary.write_text(json.dumps(receipt, indent=2) + '\n')
        temporary.replace(receipt_path)

    lock = (ROOT / '_work/vfx_authoring_gpu.lock').open('a')
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        lock.close()
        print(json.dumps({'status': 'FAIL', 'reason': 'AUTHORING_GPU_OWNER_LOCK_BUSY',
                          'ACTION_TAKEN': 'NO_RECEIPT_OR_OUTPUT_MUTATION'}))
        return 1
    try:
        if receipt_path.exists():
            previous = json.loads(receipt_path.read_text())
            if previous.get('kind') != receipt['kind']:
                print(json.dumps({'status': 'FAIL', 'reason': 'OUTPUT_BELONGS_TO_OTHER_MISSION'}))
                return 1
            history = previous.get('attempt_history', [])
            old_proof = args.output / 'project_gpu_receipt.json'
            history.append({'status': previous.get('status'), 'reason': previous.get('REASON_CODE'),
                            'probe_sha256': previous.get('probe_sha256'),
                            'proof': json.loads(old_proof.read_text()) if old_proof.exists() else None})
            receipt['attempt_history'] = history[-3:]
        save()
        no_gpu_owner()
        if shutil.disk_usage(args.output).free < 256 * 1024 * 1024:
            raise ValueError('BOUNDED_PROOF_STORAGE_REQUIRED_256MIB')
        build = json.loads((args.compiled / 'compile_receipt.json').read_text())
        jar = args.compiled / 'classes.jar'
        if build.get('status') != 'TARGETED_JAVA_COMPILE_PASS' or digest(jar) != build['artifact_sha256']:
            raise ValueError('CURRENT_COMPILED_VFX_REQUIRED')
        if any(digest(Path(path)) != sha for path, sha in build['inputs_sha256'].items()):
            raise ValueError('COMPILED_INPUT_CHANGED')
        probe = ROOT / 'tools/device_reality_lab/probes/SolumVfxCoreV2Proof.java'
        support=[ROOT/'tools/device_reality_lab/probes'/name for name in ('SolumReelEncoder.java','SolumReelRecorder.java','SolumVfxWarmPreviewProof.java','SolumVfxStudioControlHost.java')]
        support.append(ROOT/'tools/device_reality_lab/probes/SolumSourceViewColorGrading.java')
        receipt['studio_view_profile']=view_profile
        receipt['author_view_parity']='UNAVAILABLE_EFFECTIVE_AUTHOR_CAMERA_NOT_CAPTURED'
        native_ui_source=ROOT/'apps/engine/src/main/java/com/solum/engine/vfx/SolumVfxNativeStudio.java'
        if needs_native_ui_support(jar,build,native_ui_source):support.append(native_ui_source)
        receipt['probe_support_inputs_sha256']={str(p):digest(p) for p in support}
        receipt.update(compiled_artifact_sha256=digest(jar), probe_sha256=digest(probe),
                       apk_sha256=None if carrier_identity else digest(args.apk), native_sha256=digest(args.native),
                       runner_sha256=digest(Path(__file__)))
        if carrier_identity:receipt.update(runtime_carrier_sha256=digest(args.apk),
            runtime_carrier_kind='ACCEPTED_DEX_NATIVE_ZIP_NOT_APK',runtime_carrier_identity=carrier_identity)
        if saved_profile:receipt.update(preview_profile=saved_profile,preview_profile_sha256=profile_pin)
        fixture = args.output / 'project'
        fixture.mkdir(exist_ok=True)
        (fixture / 'red.png').write_bytes(png([255,0,0,255]))
        (fixture / 'green.png').write_bytes(png([0,255,0,255]))
        (fixture / 'atlas.png').write_bytes(png([255,0,0,255],[0,255,0,255]))
        (fixture / 'erosion.png').write_bytes(png([0,0,0,255],[255,255,255,255]))
        if args.surfaces or args.studio:
            receiver = ROOT/'tools/device_reality_lab'/('authoring_lit_receiver.mat' if args.studio_lit_receiver else 'authoring_receiver.mat')
            matc = ROOT/'_work/toolchains/filament_1_71_4_arm/filament/bin/matc'
            subprocess.run([str(matc),'-p','mobile','-a','all','-S','-o',str(fixture/'receiver.filamat'),str(receiver)],
                           check=True,timeout=60,stdout=subprocess.DEVNULL)
            receipt['receiver_source_sha256']=digest(receiver)
            receipt['receiver_material_sha256']=digest(fixture/'receiver.filamat')
        studio_inputs={}
        if args.studio:
            studio=args.studio.resolve()
            files=studio_input_files(studio)
            studio_inputs={str(p):digest(p) for p in files}
            examples=json.loads((studio/'examples.json').read_text())
            ids=[r['id'] for r in examples['examples']]
            control_ids=args.studio_control and 1<=len(ids)<=16 and len(set(ids))==len(ids) and all(
                isinstance(name,str)and re.fullmatch('[A-Za-z0-9_-]{1,64}',name)for name in ids)
            if examples['schema']!='solum.vfx.studio-review/v2' or not(control_ids or not args.studio_control and ids==['smoke','fire','slash']):
                raise ValueError('STUDIO_THREE_REVIEW_PROJECTS_REQUIRED')
            if any(digest(studio/r['id']/'effect.svfx')!=r['document_sha256'] for r in examples['examples']):
                raise ValueError('STUDIO_DOCUMENT_CHANGED')
            receipt['studio_project_origins']=studio_origins(examples)
            if receipt['studio_project_origins'] and args.studio_control:
                raise ValueError('STUDIO_PROJECT_ORIGIN_UNSUPPORTED_CONTROL_CONTEXT')
            receipt['studio_inputs_sha256']=studio_inputs
            # Admission is independent of capture compilation/GPU. Use the same
            # trusted ABI candidate and source-verified core as the consumer;
            # otherwise canonical v5 loads can fail before the actual render.
            from vfx_author import run as author_commands
            receipt['stage']='STUDIO_DEPENDENCY_PREFLIGHT'
            dependency_queries=[];dependency_failures=[];studio_dependencies=[]
            for row in examples['examples']:
                name=row['id'];project=args.studio/name
                try:
                    result=author_commands(project,dict(schema='solum.vfx.commands/v1',
                        commands=studio_dependency_commands(project,row)),
                        native_library=args.facing_native,
                        native_sha256=digest(args.facing_native) if args.facing_native else None,
                        stage_library=args.stage_native,stage_sha256=digest(args.stage_native) if args.stage_native else None,
                        consumer_library=args.native if args.stage_native else None,
                        consumer_sha256=digest(args.native) if args.stage_native else None,
                        compiled_authoring=args.compiled)['results']
                    dependency_queries.append(dict(id=name,results=result))
                    rejected=[r for r in result if r.get('status')!='PASS']
                    if rejected:
                        dependency_failures.append(dict(id=name,rejected=rejected));continue
                    for resource in result[-1]['resources']:
                        if resource['storage']=='PROJECT_FILE':
                            rel=resource['packaged_path']
                            if not rel.startswith('project:'):raise ValueError('STUDIO_PROJECT_PATH_INVALID')
                            source=(project/rel[8:]).resolve()
                            if project.resolve() not in source.parents or not source.is_file():raise ValueError('STUDIO_PROJECT_ESCAPE')
                            if source.stat().st_size!=resource['bytes'] or digest(source)!=resource['sha256']:raise ValueError('STUDIO_PROJECT_PAYLOAD_CHANGED')
                        else:studio_dependencies.append(resource)
                except (OSError,ValueError,KeyError,subprocess.SubprocessError) as error:
                    dependency_failures.append(dict(id=name,reason=str(error)[:1024]))
            receipt['studio_dependency_queries']=dependency_queries
            receipt['studio_dependency_failures']=dependency_failures
            save()
            if dependency_failures:raise ValueError('STUDIO_DEPENDENCIES_REJECTED_BATCH:'+','.join(r['id'] for r in dependency_failures))
        if args.examples:
            examples=json.loads((args.examples/'examples.json').read_text())
            if examples['schema']!='solum.vfx.authoring-examples/v1' or [r['id'] for r in examples['examples']]!=['fire','trail','impact']:
                raise ValueError('AUTHORING_THREE_EXAMPLES_REQUIRED')
            for row in examples['examples']:
                name=row['id'];source=args.examples/name/'effect.svfx'
                if row['host_status']!='PASS' or digest(source)!=row['document_sha256']:
                    raise ValueError('AUTHORING_EXAMPLE_DOCUMENT_CHANGED:'+name)
                destination=fixture/'examples'/name;destination.mkdir(parents=True,exist_ok=True)
                shutil.copyfile(source,destination/'effect.svfx')
            receipt['example_document_hashes']={r['id']:r['document_sha256'] for r in examples['examples']}
        if args.video:
            prepared=json.loads((args.video/'preparation.json').read_text())
            rows=[r for r in prepared['outputs'] if r['file']=='atlas.png']
            if (prepared['schema']!='solum.vfx.video-preparation/v1' or prepared['frame_count']!=2
                    or prepared['grid']!=[2,1] or len(rows)!=1
                    or rows[0]['width']!=64 or rows[0]['height']!=32
                    or rows[0]['color_space']!='SRGB_COLOR'
                    or digest(args.video/'atlas.png')!=rows[0]['sha256']):
                raise ValueError('VIDEO_PROOF_TWOFRAME_FIXTURE_REQUIRED')
            shutil.copyfile(args.video/'atlas.png',fixture/'atlas.png')
            receipt['video_preparation_sha256']=digest(args.video/'preparation.json')
            receipt['video_atlas_sha256']=rows[0]['sha256']
        if args.image:
            prepared = json.loads((args.image/'preparation.json').read_text())
            rows = [r for r in prepared['outputs'] if r['file']=='texture.png']
            if prepared['schema']!='solum.vfx.image-preparation/v1' or len(rows)!=1:
                raise ValueError('IMAGE_PREPARATION_CONTRACT_REQUIRED')
            row=rows[0];image=args.image/'texture.png'
            if row['width']!=32 or row['height']!=32 or row['color_space']!='SRGB_COLOR' or digest(image)!=row['sha256']:
                raise ValueError('IMAGE_CONTROL_FIXTURE_OR_HASH_INVALID')
            shutil.copyfile(image,fixture/'red.png')
            receipt['image_preparation_sha256']=digest(args.image/'preparation.json')
            receipt['image_texture_sha256']=row['sha256']
        vertices = (-.8,-.8,0, 0,0, 0,0,1, .8,-.8,0, .99,0, 0,0,1, 0,.8,0, .5,.99, 0,0,1)
        (fixture / 'triangle.svxm').write_bytes(b'SVXMESH2' + struct.pack('<4I',2,3,3,8)
                                                + struct.pack('<24f', *vertices) + struct.pack('<3H',0,1,2))
        android = args.sdk / 'platforms/android-34/android.jar'
        filament = ROOT / '_work/device_twin_java_prereq/filament/classes.jar'
        gltfio = ROOT / '_work/device_twin_java_prereq/gltfio/classes.jar'
        with tempfile.TemporaryDirectory(prefix='solum-authoring-gpu-') as temporary:
            work = Path(temporary)
            classes = work / 'classes'; classes.mkdir()
            subprocess.run(['javac', '-J-Xmx'+str(args.compiler_heap_mib)+'m', '-J-XX:ActiveProcessorCount=1', '-J-XX:CICompilerCount=2', '-source', '8', '-target', '8', '-proc:none', '-sourcepath', '',
                            '-cp', ':'.join(map(str, [android,jar,filament,gltfio])), '-d', str(classes), str(probe),*map(str,support)],
                           check=True, timeout=90)
            probe_jar = work / 'probe.jar'
            with zipfile.ZipFile(probe_jar, 'w') as archive:
                for path in sorted(classes.rglob('*.class')):
                    archive.write(path, path.relative_to(classes).as_posix())
            admission_env=dict(os.environ)
            if args.image: admission_env['SOLUM_VFX_AUTHORING_IMAGE']='1'
            if args.video: admission_env['SOLUM_VFX_AUTHORING_VIDEO']='1'
            subprocess.run(['java', '-Xmx128m', '-cp', ':'.join(map(str,[probe_jar,jar,android,filament,gltfio])),
                            'com.solum.engine.vfx.SolumVfxCoreV2Proof','--project-admission',str(fixture)],
                           check=True, timeout=30,env=admission_env)
            dex = work / 'dex'; dex.mkdir()
            dex_inputs=[jar,probe,*support,android,filament,gltfio,
                        args.sdk/'build-tools/35.0.0/lib/d8.jar']
            dex_key=hashlib.sha256(json.dumps({str(p):digest(p) for p in dex_inputs},sort_keys=True).encode()).hexdigest()
            dex_cache=ROOT/'_work/vfx_studio_dex_cache'/dex_key
            cached=dex_cache/'classes.dex';identity=dex_cache/'sha256.txt'
            if cached.is_file() and identity.is_file() and digest(cached)==identity.read_text().strip():
                shutil.copyfile(cached,dex/'classes.dex');receipt['dex_cache']='VERIFIED_HIT'
            else:
                subprocess.run([str(args.sdk / 'build-tools/35.0.0/d8'), '-JXmx'+str(args.dex_heap_mib)+'M', '-JXX:ActiveProcessorCount=1', '--release', '--min-api', '26',
                                '--lib', str(android), '--output', str(dex), str(jar), str(probe_jar)], check=True, timeout=120)
                dex_cache.mkdir(parents=True,exist_ok=True)
                shutil.copyfile(dex/'classes.dex',cached);identity.write_text(digest(cached)+'\n')
                receipt['dex_cache']='BUILT_AND_HASHED'
            receipt['dex_cache_key']=dex_key
            overlay = work / 'overlay.zip'
            with zipfile.ZipFile(overlay, 'w') as archive:
                for path in sorted(dex.glob('*.dex')): archive.write(path, path.name)
            # Existing materials, unchanged: package only declared hash-verified prerequisites.
            assets = ROOT / 'apps/engine/src/main/assets'
            manifest_path = assets / 'env/p63/vfx/hero/hero_resource_manifest.json'
            manifest = json.loads(manifest_path.read_text())
            payloads = {}
            for artifact in manifest['artifacts']:
                path = (assets / artifact['path']).resolve()
                if assets.resolve() not in path.parents or not artifact['path'].startswith('env/p63/vfx/hero/'):
                    raise ValueError('PACKAGED_ASSET_PATH_ESCAPE')
                if path.stat().st_size != artifact['bytes'] or digest(path) != artifact['sha256']:
                    raise ValueError('EXISTING_PACKAGED_ASSET_CHANGED:' + artifact['role'])
                payloads[artifact['path']] = path
            if args.examples:
                from vfx_author import run as author_commands
                dependencies=[]
                for name in ('fire','trail','impact'):
                    result=author_commands(args.examples/name,dict(schema='solum.vfx.commands/v1',commands=[
                        dict(op='load',path='effect.svfx'),dict(op='dependencies')]))['results']
                    if any(r['status']!='PASS' for r in result):
                        raise ValueError('EXAMPLE_DEPENDENCY_QUERY_REJECTED:'+name)
                    dependencies+=result[-1]['resources']
                payloads.update(verified_example_payloads(assets,dependencies))
                receipt['example_resource_closure']=dependencies
                receipt['packaged_dependency_paths']=sorted(payloads)
            if args.studio:
                payloads.update(verified_example_payloads(assets,studio_dependencies))
                receipt['studio_packaged_dependencies']=studio_dependencies
            if args.atlas_lod0 or args.atlas_uv:
                source = ROOT / 'apps/engine/src/main/materials/solum_vfx_hero_energy_v1.mat'
                text = source.read_text()
                if args.atlas_lod0:
                    if text.count('textureGrad(') != 3: raise ValueError('LOD0_DIAGNOSTIC_SOURCE_CHANGED')
                    modified = text.replace('textureGrad(', 'textureLod(').replace(', atlasDx, atlasDy)', ', 0.0)').replace(',atlasDx,atlasDy)', ',0.0)')
                else:
                    target = 'if (materialParams.vfxTextureSemantic > 0.5) {'
                    if text.count(target) != 1: raise ValueError('UV_DIAGNOSTIC_SOURCE_CHANGED')
                    modified = text.replace(target, target + '\n material.baseColor = vec4(getUV0(), getUV1().y, 1.0); return;\n')
                candidate_source = work / 'energy_lod0.mat'
                candidate_source.write_text(modified)
                candidate = work / 'energy_lod0.filamat'
                matc = ROOT / '_work/toolchains/filament_1_71_4_arm/filament/bin/matc'
                subprocess.run([str(matc), '-p', 'mobile', '-a', 'all', '-S', '-o', str(candidate),
                                str(candidate_source)], check=True, timeout=120)
                changed = 0
                for artifact in manifest['artifacts']:
                    if artifact['role'] == 'FILAMENT_MATERIAL':
                        receipt['source_material_sha256'] = artifact['sha256']
                        payloads[artifact['path']] = candidate
                        artifact.update(bytes=candidate.stat().st_size, sha256=digest(candidate))
                        changed += 1
                if changed != 1: raise ValueError('DIAGNOSTIC_ENERGY_ROLE_AMBIGUOUS')
                receipt.update(diagnostic_source_sha256=digest(candidate_source),
                               diagnostic_material_sha256=digest(candidate), material_compiler_sha256=digest(matc))
                (args.output / 'diagnostic_energy.mat').write_text(modified)
            asset_zip = work / 'assets.zip'
            write_asset_overlay(asset_zip,manifest,payloads)
            libraries = work / 'lib'; libraries.mkdir()
            shutil.copyfile(args.native, libraries / 'libfilament-jni.so')
            if digest(libraries/'libfilament-jni.so')!=receipt['native_sha256']:raise ValueError('NATIVE_LIBRARY_CHANGED_BEFORE_LOAD')
            if args.facing_native:
                symbols=subprocess.check_output(['readelf','--dyn-syms','--wide',str(args.facing_native)],text=True,timeout=15)
                for symbol in ('Java_com_solum_engine_vfx_SolumVfxMeshFacing_nCameraPosition',
                               'Java_com_solum_engine_vfx_SolumVfxSurfaceNative_nVersion',
                               'Java_com_solum_engine_vfx_SolumVfxSurfaceNative_nAppend'):
                    if symbol not in symbols:raise ValueError('VFX_CPP_CANDIDATE_EXPORT_MISSING:'+symbol)
                receipt['facing_native_sha256']=digest(args.facing_native)
                receipt['facing_native_role']='EXISTING_VFX_MATH_JNI_CPP_SURFACE_ABI1'
                shutil.copyfile(args.facing_native,libraries/'libsolum-vfx-facing.so')
                if digest(libraries/'libsolum-vfx-facing.so')!=receipt['facing_native_sha256']:
                    raise ValueError('VFX_CPP_CANDIDATE_COPY_IDENTITY')
            if args.studio_native_ui:
                shutil.copyfile(args.studio_native_ui,libraries/'libsolum-vfx-studio.so')
                receipt['native_ui_sha256']=digest(args.studio_native_ui)
            if args.stage_native:
                if args.stage_native.name!='libsolum-vfx-stage-compiler.so' or args.stage_support_dir is None:
                    raise ValueError('STAGE_NATIVE_AND_SUPPORT_REQUIRED')
                dependencies=[args.stage_native,*[args.stage_support_dir/name for name in ('libshaderc_shared.so','libglslang.so')]]
                receipt['stage_native_inputs_sha256']={}
                for source in dependencies:
                    if not source.is_file() or source.stat().st_size>32*1024*1024:raise ValueError('STAGE_NATIVE_DEPENDENCY_UNSAFE')
                    pin=digest(source);destination=libraries/source.name;shutil.copyfile(source,destination)
                    if digest(destination)!=pin or digest(source)!=pin:raise ValueError('STAGE_NATIVE_DEPENDENCY_CHANGED')
                    receipt['stage_native_inputs_sha256'][str(source)]=pin
            with zipfile.ZipFile(args.apk) as archive:
                with archive.open('lib/arm64-v8a/libc++_shared.so') as source:
                    with (libraries / 'libc++_shared.so').open('wb') as destination:
                        shutil.copyfileobj(source, destination, 1024 * 1024)
            receipt['before'] = battery(args.allow_unavailable_temperature)
            if receipt['before']['battery_temperature_c'] is not None and receipt['before']['battery_temperature_c'] > 45: raise ValueError('THERMAL_CAP_EXCEEDED')
            no_gpu_owner()
            if digest(probe) != receipt['probe_sha256']: raise ValueError('PROBE_CHANGED_DURING_PREPARATION')
            if any(digest(Path(p))!=sha for p,sha in receipt['probe_support_inputs_sha256'].items()):
                raise ValueError('RECORDER_SOURCE_CHANGED_DURING_PREPARATION')
            if any(digest(Path(path)) != sha for path, sha in build['inputs_sha256'].items()):
                raise ValueError('COMPILED_INPUT_CHANGED_BEFORE_GPU')
            if args.preview_profile and digest(args.preview_profile)!=profile_pin:raise ValueError('PREVIEW_PROFILE_CHANGED_BEFORE_GPU')
            if any(digest(Path(path))!=sha for path,sha in studio_inputs.items()):raise ValueError('STUDIO_INPUT_CHANGED_BEFORE_GPU')
            env = dict(os.environ, CLASSPATH=str(overlay) + ':' + str(args.apk),
                       LD_LIBRARY_PATH=str(libraries) + ':/system/lib64:/vendor/lib64',
                       SOLUM_VFX_AUTHORING_PROJECT=str(fixture.resolve()), SOLUM_VFX_TEXTURE_DECODE_RECEIPTS='1',
                       SOLUM_VFX_LAYER_RECEIPTS='1')
            for key in ('SOLUM_VFX_STUDIO_PROJECTS','SOLUM_VFX_STUDIO_AMBIENT_LUX','SOLUM_VFX_STUDIO_BLOOM',
                        'SOLUM_VFX_STUDIO_SAMPLES','SOLUM_VFX_STUDIO_TEMPORAL','SOLUM_VFX_STUDIO_RECORD',
                        'SOLUM_VFX_STUDIO_RECORD_EFFECTS','SOLUM_VFX_STUDIO_WARM','SOLUM_VFX_STUDIO_WARM_FRAMES','SOLUM_VFX_STUDIO_CONTROL','SOLUM_VFX_CONTROL_KEY','SOLUM_VFX_STUDIO_NATIVE_UI','SOLUM_VFX_CONTROL_WIDTH','SOLUM_VFX_CONTROL_HEIGHT',
                        'SOLUM_VFX_REVIEW_WIDTH','SOLUM_VFX_REVIEW_HEIGHT','SOLUM_VFX_CONTROL_PROFILE_SHA'):env.pop(key,None)
            energies = [item['sha256'] for item in manifest['artifacts'] if item['role'] == 'FILAMENT_MATERIAL']
            if len(energies) != 1: raise ValueError('ENERGY_MATERIAL_ROLE_AMBIGUOUS')
            env['SOLUM_VFX_EXPECTED_ENERGY_SHA'] = energies[0]
            if args.atlas_uv: env['SOLUM_VFX_AUTHORING_UV_DEBUG'] = '1'
            if args.curves: env['SOLUM_VFX_AUTHORING_CURVES'] = '1'
            if args.image: env['SOLUM_VFX_AUTHORING_IMAGE'] = '1'
            if args.video: env['SOLUM_VFX_AUTHORING_VIDEO'] = '1'
            if args.examples: env['SOLUM_VFX_AUTHORING_EXAMPLES'] = '1'
            if args.record:env['SOLUM_VFX_AUTHORING_RECORD']='1'
            if args.surfaces:env['SOLUM_VFX_AUTHORING_SURFACES']='1'
            if args.studio:
                env['SOLUM_VFX_STUDIO_PROJECTS']=str(args.studio.resolve())
                env['SOLUM_VFX_STUDIO_BLOOM']='1' if args.studio_bloom else '0'
                env['SOLUM_VFX_STUDIO_VIEW_PROFILE']=view_profile
                env['SOLUM_VFX_STUDIO_AMBIENT_LUX']=str(environment['ambient_lux'])
                env['SOLUM_VFX_STUDIO_SAMPLES']=json.dumps(samples,separators=(',',':'))
                if args.studio_review_size:
                    env['SOLUM_VFX_REVIEW_WIDTH'],env['SOLUM_VFX_REVIEW_HEIGHT']=map(str,review_size)
                    receipt['studio_review_viewport']=review_size
                if args.studio_samples is not None:env['SOLUM_VFX_STUDIO_TEMPORAL']='1'
                if args.studio_dynamic_defaults:env['SOLUM_VFX_STUDIO_DYNAMIC_DEFAULTS']='1'
                if args.studio_warm:
                    env['SOLUM_VFX_STUDIO_WARM']='1'
                    env['SOLUM_VFX_STUDIO_WARM_FRAMES']=str(args.studio_warm_frames)
                    receipt['studio_warm_frames']=args.studio_warm_frames
                if args.studio_control:
                    env['SOLUM_VFX_STUDIO_CONTROL']='1';env['SOLUM_VFX_CONTROL_KEY']=secrets.token_hex(32)
                    env['SOLUM_VFX_CONTROL_BUILD_SHA']=receipt['compiled_artifact_sha256']
                    env['SOLUM_VFX_CONTROL_NATIVE_SHA']=receipt['native_sha256']
                    if profile_pin:env['SOLUM_VFX_CONTROL_PROFILE_SHA']=profile_pin
                    if saved_profile and 'origin' in saved_profile:
                        env['SOLUM_VFX_CONTROL_ORIGIN']=','.join(map(str,saved_profile['origin']))
                        receipt['studio_control_origin']=saved_profile['origin']
                    if saved_profile and 'camera' in saved_profile:
                        env['SOLUM_VFX_CONTROL_CAMERA']=','.join(map(str,saved_profile['camera']))
                        receipt['studio_control_camera']=saved_profile['camera']
                    if args.studio_native_ui:env['SOLUM_VFX_STUDIO_NATIVE_UI']='1'
                    if args.studio_control_size:
                        env['SOLUM_VFX_CONTROL_WIDTH'],env['SOLUM_VFX_CONTROL_HEIGHT']=map(str,args.studio_control_size)
                        receipt['control_viewport']=args.studio_control_size
                if args.record:
                    env['SOLUM_VFX_STUDIO_RECORD']='1';env['SOLUM_VFX_LAYER_RECEIPTS']='0'
                    env['SOLUM_VFX_STUDIO_RECORD_EFFECTS']=','.join(record_effects)
                    record_identity={k:receipt[k] for k in ('compiled_artifact_sha256','apk_sha256','native_sha256')}
                    record_identity['expected_energy_sha256']=energies[0]
                    record_identity['studio_bloom_requested']=args.studio_bloom
                    record_identity['studio_environment_control']=receipt['studio_environment_control']
                    receipt['reused_keyframe_evidence']=admit_studio_recording(args.studio,args.studio_evidence,record_identity,record_effects)
            receipt['expected_energy_sha256'] = energies[0]
            # Bound ART's probe heap rather than raising the phone's process RSS
            # allowance for a hardware-codec capture. Rendering settings unchanged.
            receipt['studio_java_heap_limit_mib']=96 if args.studio else None
            command = ['/system/bin/app_process', *(['-Xmx96m'] if args.studio else []), '/system/bin', 'com.solum.engine.vfx.SolumVfxCoreV2Proof',
                       str(args.apk), str(args.output.resolve()), str(asset_zip)]
            receipt.update(stage='GPU_RUNNING', command=command, assets_sha256=digest(asset_zip))
            save()
            with (args.output / 'gpu_resource.log').open('w') as log:
                if args.record or args.studio_warm or args.studio_control:
                    if args.record and (args.output/'native_recording').exists():raise ValueError('VIDEO_OUTPUT_ALREADY_EXISTS')
                    process=subprocess.Popen(command,env=env,stdout=log,stderr=subprocess.STDOUT)
                    deadline=time.monotonic()+(270 if args.studio_control else 120);next_thermal=0
                    access_created=False
                    receipt['thermal_samples']=[]
                    try:
                        while process.poll() is None:
                            if time.monotonic()>deadline:raise ValueError('NATIVE_CONTROL_DEADLINE_270S' if args.studio_control else 'A08_RECORDING_DEADLINE_120S')
                            if args.studio_control and (args.output/'control_ready.json').exists() and not (args.output/'control_access.json').exists():
                                ready=json.loads((args.output/'control_ready.json').read_text())
                                access=args.output/'control_access.json'
                                descriptor=os.open(access,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
                                access_created=True
                                with os.fdopen(descriptor,'w') as stream:
                                    json.dump(dict(schema='solum.vfx.control-access/v1',port=ready['port'],key=env['SOLUM_VFX_CONTROL_KEY']),stream)
                                receipt['stage']='NATIVE_CONTROL_ACCEPTING';save()
                            if time.monotonic()>=next_thermal:
                                sample=battery(args.allow_unavailable_temperature);receipt['thermal_samples'].append(sample);save()
                                if sample['battery_temperature_c'] is not None and sample['battery_temperature_c']>45:raise ValueError('A08_RECORDING_THERMAL_STOP')
                                next_thermal=time.monotonic()+5
                            time.sleep(.1)
                        result=subprocess.CompletedProcess(command,process.returncode)
                    finally:
                        if process.poll() is None:
                            process.terminate()
                            try:process.wait(timeout=3)
                            except subprocess.TimeoutExpired:process.kill();process.wait()
                        if access_created:(args.output/'control_access.json').unlink(missing_ok=True)
                else:
                    result = subprocess.run(command, env=env, stdout=log, stderr=subprocess.STDOUT, timeout=75)
            receipt.update(process_exit=result.returncode, after=battery(args.allow_unavailable_temperature))
            if result.returncode: raise ValueError('GPU_RESOURCE_PROCESS_FAILED_SEE_LOG')
            proof = json.loads((args.output / 'project_gpu_receipt.json').read_text())
            expected_status = 'STUDIO_NATIVE_CONTROL_COMPLETE' if args.studio_control else 'STUDIO_WARM_PREVIEW_PROVEN' if args.studio_warm else 'STUDIO_NATIVE_VIDEOS_CAPTURED' if args.studio and args.record else 'STUDIO_TEMPORAL_REVIEW_CAPTURED' if args.studio_samples is not None else 'STUDIO_SPATIAL_REVIEW_CAPTURED' if args.studio else 'GPU_AUTHORING_EXAMPLES_MECHANICS_PASS' if args.examples else 'GPU_BAKED_CLIP_MECHANICS_PASS' if args.video else 'GPU_CURVE_MECHANICS_PASS' if args.curves else 'UV_ATTRIBUTE_CAPTURE_COMPLETE' if args.atlas_uv else 'GPU_RESOURCE_MECHANICS_PASS'
            if proof.get('status') != expected_status: raise ValueError('GPU_RESOURCE_RECEIPT_NOT_ACCEPTED')
            if args.studio:
                validate_studio_environment_control(proof,environment)
                if args.studio_control:
                    control=proof.get('control',{})
                    if control.get('status')!='NATIVE_CONTROL_COMPLETE' or control.get('restore_pixels_gt8')!=0:
                        raise ValueError('NATIVE_CONTROL_INCOMPLETE_OR_RESTORE_FAILED')
                elif args.studio_warm:validate_warm_preview(proof.get('warm_update',{}))
                elif not args.record:validate_studio_samples(proof,samples,receipt.get('studio_project_origins'))
                if args.studio_dynamic_defaults:validate_studio_dynamic_defaults(proof.get('dynamic_defaults',{}))
            if args.studio and args.record:
                video_rows=proof.get('videos',[])
                if len(video_rows)!=len(record_effects) or {r.get('id') for r in video_rows}!=set(record_effects):
                    raise ValueError('STUDIO_RECORD_VIDEO_ROWS')
                receipt['videos']=[verify_studio_movie(args.output/'native_recording'/row['id']/'reel.mp4',row.get('frames')) for row in video_rows]
                progress_file=args.output/'native_recording/video_progress.json'
                progress=json.loads(progress_file.read_text());progress['host_decode_verification']='PASS'
                progress['verified_movies']=[row['sha256'] for row in receipt['videos']]
                temporary=progress_file.with_suffix('.json.tmp');temporary.write_text(json.dumps(progress,indent=2)+'\n');temporary.replace(progress_file)
                if proof.get('restore_changed_pixels')!=0:raise ValueError('STUDIO_RECORD_SCENE_RESTORE')
            if args.record and not args.studio:
                movie=args.output/'native_recording/reel.mp4'
                if not movie.is_file() or not 0<movie.stat().st_size<=16*1024*1024:raise ValueError('A08_VIDEO_BYTE_BUDGET_OR_MISSING')
                metadata=subprocess.run(['ffprobe','-v','error','-count_frames','-select_streams','v:0',
                    '-show_entries','stream=width,height,nb_read_frames,r_frame_rate,duration','-of','json',str(movie)],
                    capture_output=True,text=True,check=True,timeout=20)
                stream=json.loads(metadata.stdout)['streams'][0]
                if (stream['width']!=512 or stream['height']!=512 or stream['nb_read_frames']!='393'
                        or stream['r_frame_rate']!='60/1' or abs(float(stream['duration'])-6.55)>.04):
                    raise ValueError('A08_VIDEO_FRAME_CLOCK_OR_DIMENSIONS_MISMATCH')
                subprocess.run(['ffmpeg','-v','error','-threads','1','-i',str(movie),'-f','null','-'],
                    capture_output=True,check=True,timeout=30)
                receipt['video_validation']=dict(**stream,sha256=digest(movie),bytes=movie.stat().st_size,full_decode='PASS')
            uploads = {}
            for line in (args.output / 'gpu_resource.log').read_text().splitlines():
                if line.startswith('VFX_TEXTURE_UPLOAD '):
                    fields = dict(item.split('=', 1) for item in line.split()[1:] if '=' in item)
                    uploads[fields['RESOURCE']] = fields
            expected_uploads = () if args.examples or args.studio else ((proof['atlas_texture_id'],7,8192),) if args.video else ((proof['red_texture_id'],6,4096),) if args.curves else ((proof['red_texture_id'], 6, 4096), (proof['green_texture_id'], 6, 4096),
                                (proof['erosion_texture_id'] + '.mask', 7, 8192), (proof['atlas_texture_id'], 7, 8192))
            for identity, levels, byte_count in expected_uploads:
                actual = uploads.get(identity, {})
                expected_format='SRGB8_A8' if args.video or (args.image and identity==proof['red_texture_id']) else 'RGBA8'
                if (actual.get('NATIVE_FORMAT') != expected_format or actual.get('LEVELS') != str(levels)
                        or actual.get('SOURCE_MIP_REQUEST') != 'AVERAGE' or actual.get('BYTES') != str(byte_count)):
                    raise ValueError('NATIVE_TEXTURE_PROFILE_MISMATCH:' + identity)
            receipt['native_texture_uploads'] = {identity: uploads[identity] for identity, _, _ in expected_uploads}
            if args.examples or (args.studio and not args.record and not args.studio_warm and not args.studio_control):
                windows={};observed={}
                for line in (args.output/'gpu_resource.log').read_text().splitlines():
                    if line.startswith('VFX_LAYER_RECEIPT '):
                        fields=dict(item.split('=',1) for item in line.split()[1:] if '=' in item)
                        row=observed.setdefault(fields['LAYER'],dict(max_quads=0,max_light=0))
                        row['max_quads']=max(row['max_quads'],int(fields['QUADS']))
                        row['max_light']=max(row['max_light'],float(fields['LIGHT']))
                    elif line.startswith('PROJECT_RESOURCE_CAPTURE='):
                        windows[line.split()[0].split('=',1)[1]]=observed;observed={}
                receipt['targeted_layer_execution']=windows
                if args.surfaces:receipt['surface_validation']=validate_surface_evidence(proof,windows)
                # Counts are execution evidence, not per-layer image contribution
                # or an AAA verdict. Unobserved/conditional rows stay explicit.
                coverage=[]
                for index,example in enumerate(proof['examples'],1):
                    seen=windows.get(example.get('capture_id',f'{index:02}_{example["id"].upper()}'),{})
                    for layer in example['layer_contracts']:
                        row=seen.get(layer['id'],dict(max_quads=0,max_light=0))
                        coverage.append(dict(example=example['id'],**layer,**row,
                            execution_status='OBSERVED' if row['max_quads']>0 or row['max_light']>0 else 'UNOBSERVED',
                            visual_contribution='NOT_INDEPENDENTLY_PROVEN'))
                receipt['example_layer_coverage']=coverage
            if receipt['after']['battery_temperature_c'] is not None and receipt['after']['battery_temperature_c'] > 45: raise ValueError('POST_PROOF_THERMAL_CAP_EXCEEDED')
            receipt.update(status=proof['status'], stage='COMPLETE', gpu_executed=True,
                           proof_sha256=digest(args.output / 'project_gpu_receipt.json'))
            names = ('00_BASELINE.png','01_FIRE.png','02_TRAIL.png','03_IMPACT.png','07_RESTORE.png') if args.examples else ('00_BASELINE.png','01_BEFORE_ONSET.png','02_EARLY.png','03_LATE.png','04_REPEAT.png','05_ONCE_END.png','06_FADE.png','07_RESTORE.png','08_NO_FADE_CONTROL.png') if args.video else ('00_BASELINE.png','01_SIZE_EARLY.png','02_SIZE_LATE.png','03_OPACITY_EARLY.png','04_OPACITY_LATE.png','05_PATH_NARROW.png','06_PATH_WIDE.png','07_RESTORE.png') if args.curves else ('00_BASELINE.png','01_RED.png','02_GREEN.png','03_MESH.png','04_EROSION.png',
                     '05_ATLAS_EARLY.png','06_ATLAS_LATE.png','07_RESTORE.png')
            if args.studio:
                names=studio_capture_names(samples,control=args.studio_control,warm=args.studio_warm,record=args.record)
            receipt['captures_sha256'] = {name: digest(args.output / name) for name in names}
            if args.surfaces:
                for name in ('08_RECEIVER_BASELINE','09_SURFACE_STONE','09_SURFACE_METAL','09_SURFACE_WATER',
                             '10_DECAL_UNCERTIFIED','11_DECAL_CERTIFIED','12_RECEIVER_RESTORE'):
                    receipt['captures_sha256'][name+'.png']=digest(args.output/(name+'.png'))
            obsolete = args.output / '04_RESTORE.png'
            if obsolete.exists() and receipt_path.exists() and 'previous' in locals():
                expected = previous.get('captures_sha256', {}).get(obsolete.name)
                if expected and digest(obsolete) == expected:
                    obsolete.unlink()
                    receipt['removed_obsolete_own_capture'] = obsolete.name
        save()
        print(json.dumps({'status': receipt['status'], 'before': receipt['before'], 'after': receipt['after'],
                          'output': str(args.output), 'performance_verdict': 'NOT_MEASURED'}))
        return 0
    except (OSError, ValueError, KeyError, subprocess.SubprocessError) as error:
        receipt.update(status='FAIL', OWNER='run_vfx_authoring_gpu_proof', REASON_CODE=str(error)[:1024],
                       INPUT_STATE=receipt.get('stage','PREPARE'), EXPECTED='GPU_RESOURCE_DRAW_AND_RESTORE',
                       ACTUAL='NOT_PROVEN', ACTION_TAKEN='STOP_NO_BLIND_RERUN')
        save()
        print(json.dumps({'status': 'FAIL', 'reason': receipt['REASON_CODE'], 'output': str(args.output)}))
        return 1
    finally:
        lock.close()


if __name__ == '__main__':
    raise SystemExit(main())
