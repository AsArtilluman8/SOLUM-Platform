"""Reuse source SCS/decal states in the existing recorded Filament proof.

No new simulation/renderer. This bounded adapter admits static source SCS poses,
source MID scalar changes and GAME decal fade semantics; it rejects moving poses,
unknown parameter overrides and incomplete clocks rather than guessing them.
"""
import argparse
import gzip
import hashlib
import json
import math
from pathlib import Path
import re
import shutil
import subprocess

from ueassettool.material_kernel import filament_mobile_decal_source
from stage_imported_vfx_layer import digest_file

REVISION = 'bd14f12b6ec2153ef168a4ae958be8f68d3cd68b'


def properties(row):
    result = {}
    for item in row['properties']:
        # These selected values are scalars/single objects, not reflected arrays.
        if item['array_index'] != 0:
            continue
        if item['name'] in result:
            raise ValueError('COMPONENT_PROPERTY_AMBIGUOUS:' + item['name'])
        result[item['name']] = item['value_ue_text']
    return result


def object_reference(text):
    values = re.findall(r'/[A-Za-z0-9_./:-]+', text)
    values = [v for v in values if not v.startswith('/Script/')]
    if len(values) != 1:
        raise ValueError('COMPONENT_MATERIAL_OBJECT_AMBIGUOUS')
    return values[0]


def scalar_overrides(text):
    result = {}
    matches = list(re.finditer(r'ParameterInfo=\(Name="([^"\n]+)"\)([^)]*)', text))
    if text and not matches:
        raise ValueError('COMPONENT_SCALAR_STORAGE_UNSUPPORTED')
    for match in matches:
        name = match[1]
        if name in result:
            raise ValueError('COMPONENT_SCALAR_OVERRIDE_DUPLICATE')
        values = re.findall(r'ParameterValue=([-+0-9.eE]+)', match[2])
        if len(values) > 1 or ('ParameterValue=' in match[2] and not values):
            raise ValueError('COMPONENT_SCALAR_VALUE_UNSUPPORTED')
        value = float(values[0]) if values else 0.0  # reflected zero struct member
        if not math.isfinite(value):
            raise ValueError('COMPONENT_SCALAR_NONFINITE')
        result[name] = value
    return result


def game_lifetime_opacity(time, spawn, props):
    """Pinned DecalComponent.cpp:72 and DecalRenderingShared.cpp:138-146.

    Explicit GAME destination semantics, not an inference of Commandlet
    rendering/PIE flags or an author visual-parity certificate.
    """
    names = ('FadeDuration', 'FadeStartDelay', 'FadeInDuration', 'FadeInStartDelay')
    duration, delay, in_duration, in_delay = (float(props[n]) for n in names)
    if not all(math.isfinite(x) for x in (time, spawn, duration, delay, in_duration, in_delay)):
        raise ValueError('COMPONENT_FADE_NONFINITE')
    if time == 0:
        return 1.0  # UE capture family without tick
    fade_out = ((spawn + delay + duration - time) / duration) if duration > 0 else time + 1
    fade_in = ((time - spawn - in_delay) / in_duration) if in_duration > 0 else time
    return max(0.0, min(1.0, fade_out, fade_in))


def project_components(capture, plan, frames, bindings):
    if (capture['engine_version'] != '5.1.1-23901901+++UE5+Release-5.1'
            or capture['scenario']['source']['sha256'] != plan['source']['sha256']
            or capture['scenario']['source']['package'] != plan['source']['package']
            or capture['owner_gate']['status'] != 'PASS_OWNER_RECORDING_NOT_VISUAL_PARITY'):
        raise ValueError('COMPONENT_SOURCE_OWNER_IDENTITY_MISMATCH')
    selected = [c for c in plan['components'] if c['native_class'] == '/Script/Engine.DecalComponent']
    source = {c['name']: c for c in capture['source_components_before_beginplay']
              if c['class'] == '/Script/Engine.DecalComponent'}
    if not selected or len(selected) > 32 or {c['member_name'] for c in selected} != set(source):
        raise ValueError('COMPONENT_SOURCE_DECAL_CLOSURE_MISMATCH')
    rows = []
    for component in selected:
        name = component['member_name']; initial = source[name]
        material = initial['decal_material']
        candidates = [b for b in bindings if b['owner'] == plan['source']['package'] and b['material'] == material]
        if len(candidates) != 1:
            raise ValueError('COMPONENT_SOURCE_MATERIAL_BINDING_UNAVAILABLE:' + name)
        volume = component['decal_volume']
        if volume['source_revision'] != REVISION or volume['status'] != 'VERIFIED_SOURCE_VOLUME_ONLY':
            raise ValueError('COMPONENT_VOLUME_SOURCE_UNVERIFIED')
        rows.append(dict(name=name, guid=component['member_guid'], source_material=material,
                         binding=candidates[0], initial=initial, states=[]))
    actor_pose = None; previous_time = -1.0; steps = 0
    for frame in frames:
        time = frame['world_time']
        if frame['step'] != steps or not math.isfinite(time) or time <= previous_time:
            raise ValueError('COMPONENT_SOURCE_CLOCK_INVALID')
        actors = [a for a in frame['actors'] if a['class'] == capture['actor_class']]
        if len(actors) != int(frame['source_actor_exists']):
            raise ValueError('COMPONENT_SOURCE_ACTOR_IDENTITY_INVALID')
        if actors:
            pose = actors[0]['pose']
            if actor_pose is None: actor_pose = pose
            if pose != actor_pose:
                raise ValueError('COMPONENT_MOVING_ACTOR_POSE_NOT_BOUND')
        components = {c['name']: c for c in actors[0]['components']} if actors else {}
        for row in rows:
            component = components.get(row['name'])
            state = dict(time=time, exists=component is not None, visible=False, material=None,
                         scalar_values=[], lifetime_opacity=0.0)
            if component:
                initial = row['initial']
                if component['class'] != '/Script/Engine.DecalComponent':
                    raise ValueError('COMPONENT_SOURCE_CLASS_CHANGED')
                if component['world_pose'] != initial['world_pose']:
                    raise ValueError('COMPONENT_MOVING_DECAL_POSE_NOT_BOUND:' + row['name'])
                props = properties(component['decal_state'])
                dynamic = properties(component['dynamic_material_state'])
                if object_reference(dynamic['Parent']) != row['source_material']:
                    raise ValueError('COMPONENT_DYNAMIC_PARENT_CHANGED')
                if dynamic['VectorParameterValues'] or dynamic['TextureParameterValues']:
                    raise ValueError('COMPONENT_NONSCALAR_DYNAMIC_OVERRIDE_NOT_BOUND')
                overrides = scalar_overrides(dynamic['ScalarParameterValues'])
                parameters = row['binding']['runtime_scalar_parameters']
                if set(overrides) - {p['name'] for p in parameters}:
                    raise ValueError('COMPONENT_DYNAMIC_SCALAR_UNBOUND')
                state.update(visible=component['visible'] and component['registered'],
                             material=component['decal_material'],
                             scalar_values=[overrides.get(p['name'], p['default']) for p in parameters],
                             lifetime_opacity=game_lifetime_opacity(time, 0.0, props))
                # Active=false is legitimate for a registered visible decal.
            row['states'].append(state)
        previous_time = time; steps += 1
    if steps != capture['shared_steps'] or steps > 2048:
        raise ValueError('COMPONENT_SOURCE_SHARED_CLOCK_INCOMPLETE')
    if actor_pose != dict(translation_cm=[0, 0, 0], scale=[1, 1, 1], quaternion_xyzw=[0, 0, 0, 1]):
        raise ValueError('COMPONENT_NONIDENTITY_SPAWN_NOT_BOUND')
    for row in rows:
        row['fade_screen_size'] = float(properties(row['initial']['decal_state'])['FadeScreenSize'])
        del row['initial']
    return rows


def stage(capture_path, plan_path, binding_path, kernel_path, program_dir, output, matc):
    capture_path, plan_path, binding_path, kernel_path = map(Path, (capture_path, plan_path, binding_path, kernel_path))
    capture = json.loads(capture_path.read_text()); plan = json.loads(plan_path.read_text())
    trace_path = capture_path.parent / 'world_frames.jsonl.gz'
    digest = hashlib.sha256()
    def frames():
        expanded = 0
        with gzip.open(trace_path, 'rb') as stream:
            for line in stream:
                expanded += len(line)
                if expanded > 256 * 1024 * 1024 or len(line) > 4 * 1024 * 1024:
                    raise ValueError('COMPONENT_WORLD_TRACE_SIZE_BOUND')
                digest.update(line)
                yield json.loads(line)
    rows = project_components(capture, plan, frames(), json.loads(binding_path.read_text())['bindings'])
    if digest.hexdigest() != capture['world_trace']['canonical_state_sha256']:
        raise ValueError('COMPONENT_WORLD_TRACE_SOURCE_HASH_MISMATCH')
    kernels = json.loads(kernel_path.read_text())['kernels']
    assets = Path(output) / 'assets/env/p63/vfx/imported_layer'; assets.mkdir(parents=True, exist_ok=True)
    def copy(path, expected):
        path = Path(path)
        if digest_file(path) != expected: raise ValueError('COMPONENT_RESOURCE_SHA_CHANGED')
        name = expected + path.suffix; destination = assets / name
        if destination.exists():
            if digest_file(destination) != expected: raise ValueError('COMPONENT_STAGING_CONFLICT')
        else: shutil.copyfile(path, destination)
        return dict(asset_path='env/p63/vfx/imported_layer/' + name, sha256=expected, byte_length=path.stat().st_size)
    programs = {}
    for row in rows:
        binding = row.pop('binding')
        identity = row['source_material']; basename = identity.rsplit('.', 1)[-1] + '.material.json'
        candidates = [k['kernel'] for k in kernels if Path(k['instance']).name == basename
                      and json.loads(Path(k['instance']).read_text())['source']['package'] == identity.rsplit('.', 1)[0]]
        if len(candidates) != 1: raise ValueError('COMPONENT_ORIGINAL_KERNEL_UNAVAILABLE')
        kernel = candidates[0]
        shader = filament_mobile_decal_source(kernel, render_contract=dict(
            source_engine='5.1.1', stage='MOBILE_NON_STRATA',
            depth_source='FULL_RES_CURRENT_OPAQUE_COLOR_COPY', projection_inputs='CURRENT_SOURCE_COMPONENT_VOLUME'))
        sha = hashlib.sha256(shader.encode()).hexdigest()
        source = Path(program_dir) / (sha + '.mat'); binary = source.with_suffix('.filamat')
        source.parent.mkdir(parents=True, exist_ok=True)
        if source.exists() and digest_file(source) != sha: raise ValueError('COMPONENT_SHADER_CACHE_CONFLICT')
        if not source.exists(): source.write_text(shader)
        if not binary.exists():
            result = subprocess.run([str(matc), '-p', 'mobile', '-a', 'all', '-S', '-o', str(binary), str(source)], capture_output=True, text=True, timeout=120)
            if result.returncode: raise ValueError('COMPONENT_SHADER_COMPILE_REJECTED:' + result.stderr[-2048:])
        programs[identity] = dict(program=copy(binary, digest_file(binary)), shader_sha256=sha,
            scalar_parameters=binding['runtime_scalar_parameters'], textures=[])
        for texture in binding['textures']:
            staged = dict(texture); staged.pop('path'); staged.update(copy(texture['path'], texture['sha256']))
            staged['id'] = 'recorded.texture.' + texture['sha256'][:20]
            programs[identity]['textures'].append(staged)
    root_path = assets / 'binding.json'; root = json.loads(root_path.read_text())
    if root['source_capture_sha256'] != digest_file(capture_path): raise ValueError('COMPONENT_PARTICLE_OWNER_CAPTURE_MISMATCH')
    result = dict(schema='solum.recorded-source-components/v1', actor_plan=plan,
        source_capture_sha256=digest_file(capture_path), world_trace_sha256=digest.hexdigest(),
        step_count=capture['shared_steps'], components=rows, materials=programs,
        lifetime_policy='SOURCE_GAME_COMPONENT_FADE_NOT_COMMANDLET_VISUAL_CERTIFICATION',
        source_revision=REVISION, physical_execution=False)
    root['source_components'] = result
    root_path.write_text(json.dumps(root, indent=2) + '\n')
    receipt = dict(schema=result['schema'], components=len(rows), materials=len(programs),
                   steps=result['step_count'], physical_execution=False, binding_sha256=digest_file(root_path),
                   provenance={str(p): digest_file(p) for p in (capture_path, plan_path, binding_path, kernel_path, trace_path)})
    (Path(output) / 'source_component_staging_receipt.json').write_text(json.dumps(receipt, indent=2) + '\n')
    return receipt


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    for name in ('capture', 'actor-plan', 'bindings', 'kernels', 'program-dir', 'output', 'matc'):
        p.add_argument('--' + name, required=True)
    a = p.parse_args()
    print(json.dumps(stage(a.capture, a.actor_plan, a.bindings, a.kernels, a.program_dir, a.output, a.matc)))
