"""Source-owner manifest and bounded capture gates; not a Niagara simulator.

The saved actor plans and selected BeginPlay routes are the input authority.
Repeated system assets retain their SCS component identity. A successful recording
is an owner fixture, never evidence of original player/world presentation parity.
"""
import base64
import gzip
import hashlib
import json
from pathlib import Path
import shutil
import subprocess


def sha(path):
    digest = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(chunk)
    return digest.hexdigest()


def source_scenario(plan, binding):
    source = plan['source']
    if source['package'] != binding['owner'] or not source['engine'].startswith('5.1.1-'):
        raise ValueError('OWNER_SOURCE_VERSION_OR_IDENTITY_MISMATCH')
    # Not merely a serialized event name: its execution output must be routed.
    events = [row for row in binding['data_contracts']
              if 'MemberName="ReceiveBeginPlay"' in row.get('source_properties', {}).get(
                  'EventReference', {}).get('value_ue_text', '')]
    routed = [event['node'] for event in events if any(
        route['output'].startswith(event['node'] + ':') and route.get('targets')
        for route in binding['routes'])]
    if len(routed) != 1:
        raise ValueError('SOURCE_BEGINPLAY_TRIGGER_NOT_UNAMBIGUOUSLY_ROUTED')
    components = []
    names_by_node = {component['node']: component['member_name'] for component in plan['components']}
    for component in plan['components']:
        row = dict(name=component['member_name'], class_=component['class'])
        row['class'] = row.pop('class_')
        row.update(source_node=component['node'], parent_node=component['parent_node'],
                   parent_name=names_by_node.get(component['parent_node']),
                   attach_socket=component['attach_socket'],
                   relative_pose=component['relative_pose'])
        if row['class'] == 'NiagaraComponent':
            row['asset'] = component['properties']['Asset']['object']
        components.append(row)
    if len({row['name'] for row in components}) != len(components):
        raise ValueError('DUPLICATE_SOURCE_COMPONENT_IDENTITY')
    package = source['package']
    return dict(schema='solum.ue-source-owner-scenario/v1',
                scenario_id=hashlib.sha256(package.encode()).hexdigest()[:32],
                source=source, actor_class=package + '.' + package.rsplit('/', 1)[-1] + '_C',
                trigger='SOURCE_BEGINPLAY', trigger_node=routed[0],
                source_program_sha256=binding['source_program_sha256'],
                components=components, frames=720, dt=1.0 / 60.0,
                early_canary_steps=30, require_all_niagara_instances_observed=True,
                # Explicit measurement fixture, NOT recovered author-camera settings.
                view=dict(location_cm=[1800, -1800, 1300],
                          rotation_degrees=[-22, 135, 0], fov=60,
                          authority='EXPLICIT_CAPTURE_FIXTURE_NOT_SOURCE_CAMERA'),
                unresolved_external_context=['original scene/decal receiver/depth',
                    'player camera/shake and RadialBlur view composition',
                    'character/socket/animation and audio presentation'],
                original_assets_resaved=False, visual_parity='NOT_TESTED')


def owner_manifest(base, donor_root):
    base, donor_root = Path(base), Path(donor_root)
    original = json.loads((base / 'input_manifest.json').read_text())
    routes_path = donor_root / 'translated/warrior/owner_execution_routes.json'
    bindings = {row['owner']: row for row in json.loads(routes_path.read_text())['bindings']}
    plans = donor_root / 'translated/warrior/owner_components'
    scenarios = []
    candidates = []
    for path in sorted(plans.glob('*.actor_plan.json')):
        plan = json.loads(path.read_text())
        package = plan['source']['package']
        binding = bindings.get(package)
        if not binding:
            candidates.append(dict(owner=package, status='UNASSESSED',
                                   reason='SOURCE_OWNER_ROUTE_NOT_AVAILABLE'))
            continue
        try:
            scenario = source_scenario(plan, binding)
        except ValueError as error:
            candidates.append(dict(owner=package, status='BLOCKED_SOURCE', reason=str(error)))
            continue
        # Package proof joins the immutable input archive, not an arbitrary local .uasset.
        relative = package.removeprefix('/Game/') + '.uasset'
        files = [row for row in original['files'] if row['path'] == relative]
        if len(files) != 1 or files[0]['sha256'] != plan['source']['sha256']:
            raise ValueError('SOURCE_OWNER_NOT_IN_VERIFIED_INPUT_ARCHIVE:' + package)
        scenario['input_file'] = files[0]
        scenario['plan_sha256'] = sha(path)
        # First new native mode proof is bounded to the requested Ultimate owner.
        # Other decoded owners are retained as candidates, not silently bulk-admitted.
        if package == '/Game/Barbar/Blueprints/BP_BarBar_Skill_Ultimate':
            scenarios.append(scenario)
        else:
            candidates.append(dict(owner=package, status='DEFERRED_NEW_OWNER_MODE_PROOF',
                                   trigger=scenario['trigger'], plan_sha256=scenario['plan_sha256']))
    if len(scenarios) != 1:
        raise ValueError('ULTIMATE_SOURCE_OWNER_SCENARIO_NOT_READY')
    covered = {row['asset'] for scenario in scenarios for row in scenario['components'] if row['class'] == 'NiagaraComponent'}
    return dict(schema='solum.ue-owner-runtime-manifest/v1',
                input_archive_sha256=original['archive_sha256'],
                input_manifest_sha256=sha(base / 'input_manifest.json'),
                routes_sha256=sha(routes_path), scenarios=scenarios,
                deferred_owners=candidates,
                original_roots=[dict(asset_path=row['asset_path'],
                    status='OWNER_INSTANCE_CAPTURE_REQUESTED' if row['asset_path'] in covered else 'UNASSESSED_OWNER_CONTEXT_RETAIN_OLD_RECORDING')
                    for row in original['roots']],
                limitation='Full SCS owner composition in explicit fixture; NOT full original gameplay/visual parity')


def validate_owner_result(scenario, result, early, traces):
    """All independent mismatches are reported; counters are not visual parity."""
    issues = []
    if result.get('actor_class') != scenario['actor_class']:
        issues.append('SOURCE_ACTOR_CLASS_MISMATCH')
    if result.get('status') != 'OWNER_STATE_CAPTURED_NOT_VISUAL_PARITY':
        issues.append('NATIVE_OWNER_CAPTURE_INCOMPLETE')
    if not early.get('pass') or early.get('shared_steps') != scenario['early_canary_steps']:
        issues.append('EARLY_OWNER_CANARY_FAILED_OR_MISSING')
    if result.get('shared_steps') != scenario['frames']:
        issues.append('SHARED_TIMELINE_INCOMPLETE')
    observed = result.get('source_components_before_beginplay', [])
    for expected in scenario['components']:
        matches = [row for row in observed if row['name'] == expected['name']]
        if len(matches) != 1:
            issues.append('SOURCE_COMPONENT_IDENTITY:' + expected['name'])
            continue
        actual = matches[0]
        if not actual['class'].endswith('.' + expected['class']):
            issues.append('SOURCE_COMPONENT_CLASS:' + expected['name'])
        if expected['class'] == 'NiagaraComponent' and actual.get('system') != expected['asset']:
            issues.append('SOURCE_COMPONENT_ASSET:' + expected['name'])
        if actual.get('attach_parent_name') != (expected['parent_name'] or 'None'):
            issues.append('SOURCE_COMPONENT_PARENT:' + expected['name'])
        for channel in ('translation_cm', 'scale'):
            original=expected['relative_pose'].get(channel)
            captured=actual.get('relative_pose', {}).get(channel)
            if not original or not captured or len(captured)!=3 or any(abs(a-b)>0.001 for a,b in zip(original,captured)):
                issues.append('SOURCE_COMPONENT_INITIAL_POSE:' + expected['name']+':'+channel)
    tracks = result.get('component_tracks', [])
    ids = [row['instance_id'] for row in tracks]
    if len(set(ids)) != len(ids):
        issues.append('DUPLICATE_CAPTURE_INSTANCE_ID')
    for expected in scenario['components']:
        if expected['class'] != 'NiagaraComponent':
            continue
        matches = [row for row in tracks if row.get('root_actor_component') and row['name'] == expected['name']]
        if len(matches) != 1:
            issues.append('NIAGARA_INSTANCE_TRACK:' + expected['name'])
            continue
        track = matches[0]
        if not track.get('active_observed') or track.get('particle_samples', 0) <= 0:
            issues.append('SOURCE_INSTANCE_ACTIVATION_OR_PARTICLES_UNPROVEN:' + expected['name'])
        audit = traces.get(track['instance_id'], {})
        if audit.get('steps') != scenario['frames'] or audit.get('issues'):
            issues.append('INSTANCE_SHARED_CLOCK_OR_TYPED_STATE:' + expected['name'])
        if track.get('native_cache_chunks', 0) <= 0:
            issues.append('INSTANCE_NATIVE_CACHE_MISSING:' + expected['name'])
    issues.extend('NATIVE:' + str(issue) for issue in result.get('failures', []))
    return dict(status='PASS_OWNER_RECORDING_NOT_VISUAL_PARITY' if not issues else 'FAIL_OWNER_RECORDING',
                issues=issues, source_components=len(observed), captured_instances=len(tracks),
                visual_parity='NOT_TESTED', external_context=scenario['unresolved_external_context'])


def compact_trace(path, expected_frames, dt=None, start_step=0):
    """Compress and verify before dropping our own temporary native JSONL."""
    path = Path(path)
    compressed = path.with_suffix(path.suffix + '.gz')
    digest = hashlib.sha256()
    steps = 0
    issues = []
    particle_samples = 0
    with path.open() as source, gzip.open(compressed, 'wt', compresslevel=3, encoding='utf-8') as target:
        for line in source:
            row = json.loads(line)
            if row['step'] != start_step+steps:
                issues.append('NONCONTIGUOUS_SHARED_STEP')
            if dt is not None and abs(row.get('world_time', -1)-(start_step+steps+1)*dt) > 0.005:
                issues.append('SHARED_WORLD_TIME_MISMATCH')
            for emitter in row.get('emitters', []):
                count = emitter['instances']
                if emitter['emitter_index'] >= 0:
                    particle_samples += count
                for attribute in emitter['attributes']:
                    if not attribute.get('shape_valid'):
                        issues.append('NATIVE_ATTRIBUTE_SHAPE')
                    for key, components, width in [('float32_le_aos_base64','float_components',4),
                            ('float16_le_aos_base64','half_components',2),('int32_le_aos_base64','int_components',4)]:
                        if len(base64.b64decode(attribute[key], validate=True)) != count * attribute[components] * width:
                            issues.append('TYPED_PAYLOAD_SIZE')
            text = json.dumps(row, ensure_ascii=False, separators=(',', ':')) + '\n'
            digest.update(text.encode());target.write(text);steps += 1
            if len(issues) > 64:
                raise ValueError('TOO_MANY_TYPED_TRACE_ISSUES')
    restored = hashlib.sha256()
    with gzip.open(compressed, 'rb') as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b''):
            restored.update(chunk)
    if digest.hexdigest() != restored.hexdigest():
        raise ValueError('OWNER_TRACE_ROUNDTRIP_MISMATCH')
    if steps != expected_frames:
        issues.append('BOUNDED_TRACE_INCOMPLETE')
    path.unlink()  # only the verified generated capture raw, NEVER source inputs
    return dict(steps=steps, first_step=start_step, issues=sorted(set(issues)), particle_samples=particle_samples,
                canonical_state_sha256=digest.hexdigest(), bytes=compressed.stat().st_size)


def finalize_owner_capture(out, scenario, result):
    out = Path(out)
    traces = {}
    for track in result.get('component_tracks', []):
        track_dir = out / 'components' / track['instance_id']
        raw = track_dir / 'frames.jsonl'
        if raw.is_file():
            first=track['first_observed_step']
            traces[track['instance_id']] = compact_trace(raw, scenario['frames']-first, scenario['dt'], first)
        (track_dir / 'capture.json').write_text(json.dumps(track, ensure_ascii=False, indent=2))
    if (out / 'world_frames.jsonl').exists():
        result['world_trace'] = compact_trace(out / 'world_frames.jsonl', scenario['frames'], scenario['dt'])
    early_path = out / 'owner_early_canary.json'
    early = json.loads(early_path.read_text()) if early_path.exists() else {}
    result['trace_audit'] = traces
    result['owner_gate'] = validate_owner_result(scenario, result, early, traces)
    if result.get('world_trace', {}).get('issues') or not result.get('world_trace'):
        result['owner_gate']['issues'].append('WORLD_TRACE_INCOMPLETE')
        result['owner_gate']['status'] = 'FAIL_OWNER_RECORDING'
    for track in result.get('component_tracks', []):
        if traces.get(track['instance_id'], {}).get('issues') or track['instance_id'] not in traces:
            result['owner_gate']['issues'].append('INSTANCE_TRACE_INVALID:' + track['instance_id'])
            result['owner_gate']['status'] = 'FAIL_OWNER_RECORDING'
        if traces.get(track['instance_id'], {}).get('particle_samples') != track['particle_samples']:
            result['owner_gate']['issues'].append('NATIVE_TYPED_PARTICLE_COUNT_MISMATCH:' + track['instance_id'])
            result['owner_gate']['status'] = 'FAIL_OWNER_RECORDING'
    pngs = sorted(out.glob('reference_[0-9]*.png'))
    if pngs and shutil.which('ffmpeg'):
        signatures = {path.read_bytes()[:3] for path in pngs}
        codec = 'mjpeg' if signatures == {b'\xff\xd8\xff'} else 'png' if signatures == {b'\x89PN'} else None
        if codec:
            process = subprocess.run(['ffmpeg','-hide_banner','-loglevel','error','-y','-threads','1',
                '-framerate','15','-c:v',codec,'-i',str(out/'reference_%04d.png'),
                '-c:v','libx264','-threads','1','-crf','18','-pix_fmt','yuv420p',str(out/'reference.mp4')],
                capture_output=True,timeout=180)
            result['video_encoder'] = dict(exit_code=process.returncode,
                stderr=process.stderr.decode(errors='replace')[-2048:])
            if process.returncode == 0 and (out/'reference.mp4').stat().st_size > 0:
                for path in pngs:
                    path.unlink()
                result['reference_video'] = 'OWNER_FIXTURE_CAPTURED_NOT_GAMEPLAY_PARITY'
    if not (out / 'reference_restore.png').exists():
        result['owner_gate']['issues'].append('RESTORE_IMAGE_MISSING')
        result['owner_gate']['status'] = 'FAIL_OWNER_RECORDING'
    return result


OWNER_EDITOR = r'''
import os
import unreal
out=Path(os.environ['SOLUM_STAGE2_OUTPUT']);out.mkdir(parents=True,exist_ok=True)
scenario=json.loads(os.environ['SOLUM_OWNER_SCENARIO'])
manifest=json.loads(Path(os.environ['SOLUM_UE_INPUT_MANIFEST']).read_text())
prior=json.loads(Path(os.environ['SOLUM_UE_PRIOR_INDEX']).read_text())
if unreal.SystemLibrary.get_engine_version()!=prior['engine_version']:
 raise RuntimeError('OWNER_ENGINE_VERSION_MISMATCH')
if manifest['archive_sha256']!=os.environ['SOLUM_OWNER_INPUT_SHA256']:
 raise RuntimeError('OWNER_INPUT_ARCHIVE_MISMATCH')
actor_class=unreal.load_class(None,scenario['actor_class'])
if actor_class is None:raise RuntimeError('SOURCE_OWNER_CLASS_NOT_LOADABLE')
result=json.loads(unreal.SolumNiagaraTruthLibrary.capture_owner_runtime(actor_class,str(out),json.dumps(scenario),scenario['frames'],scenario['dt']))
(out/'capture_native_result.json').write_text(json.dumps(result,indent=2))
result['engine_version']=unreal.SystemLibrary.get_engine_version()
result['scenario']=scenario
result=finalize_owner_capture(out,scenario,result)
(out/'capture.json').write_text(json.dumps(result,ensure_ascii=False,indent=2))
print('SOLUM_OWNER_CAPTURE '+json.dumps(result['owner_gate']),flush=True)
'''


OWNER_LOOP = r'''
    if input_manifest['archive_sha256'] != OWNER_MANIFEST['input_archive_sha256']:
        raise RuntimeError('OWNER_INPUT_ARCHIVE_IDENTITY_MISMATCH')
    if not shutil.which('nvidia-smi'):
        raise RuntimeError('OWNER_GPU_RUNTIME_UNAVAILABLE')
    rows=[];errors=[]
    scenarios=OWNER_MANIFEST['scenarios']
    emit(stage='owner_capture_start',scenarios=len(scenarios),full_original_gameplay_parity=False)
    for number,scenario in enumerate(scenarios):
        expected_file=project_dir/'Content'/scenario['input_file']['path']
        if hashlib.sha256(expected_file.read_bytes()).hexdigest()!=scenario['source']['sha256']:
            raise RuntimeError('SOURCE_BLUEPRINT_HASH_MISMATCH_BEFORE_RUN')
        target=output/scenario['scenario_id'];target.mkdir();os.chown(target,1000,1000)
        rootenv={**env,'SOLUM_STAGE2_OUTPUT':str(target),'SOLUM_OWNER_SCENARIO':json.dumps(scenario),
            'SOLUM_OWNER_INPUT_SHA256':OWNER_MANIFEST['input_archive_sha256']}
        crash_root=project.parent/'Saved'/'Crashes'
        crash_before={p.name for p in crash_root.glob('crashinfo-*')}
        emit(stage='owner_source_beginplay_start',owner=scenario['source']['package'])
        log=target/'editor.log'
        launch_error=None
        result=subprocess.CompletedProcess(args=[],returncode=-1)
        try:
            result=run_process([str(editor),str(project),'-run=pythonscript','-script='+str(editor_script),
                '-unattended','-AllowCommandletRendering','-RenderOffscreen','-vulkan','-nosplash','-nop4',
                '-DisablePlugins=ObjectMixer,LightMixer','-abslog='+str(log)],engine,rootenv,1800)
        except Exception as exc:
            launch_error=dict(reason='OWNER_PROCESS_EXCEPTION',type=type(exc).__name__,detail=str(exc)[:240])
        crash=publish_crash_receipt(crash_root,crash_before,target)
        receipt=target/'capture.json'
        captured=json.loads(receipt.read_text()) if receipt.exists() else {}
        passed=result.returncode==0 and captured.get('owner_gate',{}).get('status')=='PASS_OWNER_RECORDING_NOT_VISUAL_PARITY'
        row=dict(owner=scenario['source']['package'],folder=scenario['scenario_id'],
            status='OWNER_STATE_CAPTURED_NOT_VISUAL_PARITY' if passed else 'OWNER_CAPTURE_FAILED',
            owner_gate=captured.get('owner_gate'),editor_exit=result.returncode)
        if launch_error:row['launch_error']=launch_error
        rows.append(row)
        if not passed:
            phase=target/'capture_phase.json'
            row['last_phase']=json.loads(phase.read_text()) if phase.exists() else 'NO_NATIVE_PHASE'
            errors.append(dict(owner=scenario['source']['package'],reason='OWNER_CAPTURE_GATE_FAILED',
                actual=row,action='STOP_BULK_AFTER_FAILED_OWNER_CANARY_KEEP_RECEIPTS'))
        index=dict(schema='solum.ue-owner-capture-index/v1',engine_version=prior['engine_version'],
            input_archive_sha256=input_manifest['archive_sha256'],counts=dict(owners=len(rows),
                captured=sum(x['status']=='OWNER_STATE_CAPTURED_NOT_VISUAL_PARITY' for x in rows)),
            owners=rows,errors=errors,manifest=OWNER_MANIFEST,visual_parity='NOT_TESTED')
        (output/'stage2_index.json').write_text(json.dumps(index,indent=2))
        shutil.copy2(output/'stage2_index.json',PUBLISHED/'owner_capture_index.json')
        # The first failing actual source owner stops long sibling work, not a
        # zero-particle isolated root that can be mislabelled a whole-effect PASS.
        if not passed:break
        if shutil.disk_usage(output).free < 4*1024**3:
            raise RuntimeError('OWNER_REMOTE_STORAGE_BOUND_AFTER_INDEX')
'''
