"""Source-generated GPU wrapper field closure, separate from graph body proof.

Previous-frame snapshots and UniqueID are emitted by the UE wrapper, not by
particle module graphs. Diagnose their providers before renderer integration.
"""
import hashlib
import gzip
import json
from pathlib import Path
import re
from ueassettool.gpu_composite_schedule import _function, certify_gpu_composite_schedule


def load_source_scripts(cache_root, system_path):
    """Read one retained Editor export, verifying both compressed/raw bytes."""
    root=Path(cache_root)
    rows=[r for r in json.loads((root/'manifest.json').read_bytes())['files']
          if r['system_path']==system_path]
    if len(rows)!=1:raise ValueError('GPU_DATASET_SOURCE_SYSTEM_NOT_UNIQUE:'+system_path)
    row=rows[0];path=root/row['file']
    if path.resolve().parent!=root.resolve():raise ValueError('GPU_DATASET_CACHE_PATH_INVALID')
    compressed=path.read_bytes()
    if hashlib.sha256(compressed).hexdigest()!=row['gzip_sha256']:
        raise ValueError('GPU_DATASET_COMPRESSED_IDENTITY_MISMATCH')
    raw=gzip.decompress(compressed)
    if hashlib.sha256(raw).hexdigest()!=row['raw_sha256']:
        raise ValueError('GPU_DATASET_RAW_IDENTITY_MISMATCH')
    scripts=json.loads(raw)['after']
    if len({s['path'] for s in scripts})!=len(scripts):raise ValueError('GPU_DATASET_DUPLICATE_SOURCE_SCRIPT')
    return scripts


def load_source_gpu_scripts(cache_root, system_path):
    return [s for s in load_source_scripts(cache_root, system_path)
            if s['path'].endswith('.GPUComputeScript')]


def source_particle_static_booleans(script, *, source_revision):
    """Read pinned compiler truth, not a persisted particle dataset field.

    NiagaraHlslTranslator.cpp2086-2095 prints CompileData.StaticVariables.
    This bounded contract admits only explicit Boolean particle constants;
    it does not certify runtime or fill an absent compiler input.
    """
    from ueassettool.gpu_composite_schedule import SOURCE_REVISION
    if source_revision != SOURCE_REVISION:
        raise ValueError('PARTICLE_STATIC_SOURCE_VERSION_UNPROVEN')
    if script.get('compile_status') != 'NCS_UpToDate' or script.get('source_synchronized') is not True:
        raise ValueError('PARTICLE_STATIC_COMPILED_SOURCE_REQUIRED')
    field='LastHlslTranslationGPU' if script['path'].endswith('.GPUComputeScript') else 'LastHlslTranslation'
    hlsl=script['vm_fields'][field]
    sections=hlsl.split('// Compile Data> Static Variables Input:')
    if len(sections)==1:return {}
    if len(sections)!=2:raise ValueError('PARTICLE_STATIC_SOURCE_SECTION_AMBIGUOUS')
    section=sections[1].split('\n\n',1)[0]
    if len(section)>65536:raise ValueError('PARTICLE_STATIC_SOURCE_SECTION_BUDGET')
    result={}
    for line in section.splitlines():
        if not re.match(r'\s*//\s*Variable:\s*Particles\.',line):continue
        match=re.fullmatch(r'\s*//\s*Variable:\s*(Particles\.[\w.]+)\((True|False)\)\s*',line)
        if match is None:raise ValueError('PARTICLE_STATIC_BOOLEAN_INPUT_UNPROVEN')
        name,value=match.groups()
        if name in result:raise ValueError('PARTICLE_STATIC_INPUT_DUPLICATE:'+name)
        result[name]=value=='True'
    return result


def source_cpu_single_caller_id_contract(script, *, source_revision):
    """Bind a sole active CPU random caller from original compiled UE output.

    GetUniqueCallerID is compiler request state, not a runtime seed. This
    bounded specialization accepts only one compiled scalar random site with
    source UniqueID/InstanceSeed and one local literal caller ID. Multiple sites
    need a per-call correspondence and deliberately receive no default.
    """
    from ueassettool.gpu_composite_schedule import SOURCE_REVISION
    if source_revision!=SOURCE_REVISION:raise ValueError('CALLER_ID_SOURCE_VERSION_UNPROVEN')
    if script.get('usage')!='ParticleUpdateScript' or not script.get('path','').endswith('.UpdateScript'):
        raise ValueError('CALLER_ID_SOURCE_STAGE_UNSUPPORTED')
    if script.get('compile_status')!='NCS_UpToDate' or script.get('source_synchronized') is not True:
        raise ValueError('CALLER_ID_CURRENT_COMPILED_SOURCE_REQUIRED')
    hlsl=script['vm_fields']['LastHlslTranslation']
    if not isinstance(hlsl,str) or len(hlsl)>4*1024*1024:raise ValueError('CALLER_ID_SOURCE_BUDGET')
    sites=list(re.finditer(r'\brand_float\s*\(',hlsl))
    if len(sites)!=1:raise ValueError('CALLER_ID_PER_CALL_CORRESPONDENCE_REQUIRED')
    pattern=r'\brand_float\s*\([^,;()]+,\s*Context\.Map\.Particles\.UniqueID\s*,\s*(Constant\d+)\s*,\s*Context\.Map\.Engine\.Emitter\.InstanceSeed\s*\)'
    match=re.search(pattern,hlsl)
    if match is None or match.start()!=sites[0].start():
        raise ValueError('CALLER_ID_RANDOM_SOURCE_SIGNATURE_UNPROVEN')
    enclosing=[]
    for function in re.finditer(r'\bvoid\s+(\w+)\s*\([^)]*\)\s*\{',hlsl):
        body=_function(hlsl,function[1])
        start=function.end()-1
        if start<=match.start()<start+len(body):enclosing.append((function[1],body,match.start()-start))
    if len(enclosing)!=1:raise ValueError('CALLER_ID_SOURCE_FUNCTION_NOT_UNIQUE')
    function,body,offset=enclosing[0]
    literals=re.findall(r'\bint\s+'+re.escape(match[1])+r'\s*=\s*(-?\d+)\s*;',body[:offset])
    if len(literals)!=1:raise ValueError('CALLER_ID_LOCAL_INT_LITERAL_UNPROVEN')
    value=int(literals[0])
    if not -(1<<31)<=value<(1<<31):raise ValueError('CALLER_ID_INT32_RANGE')
    # The source GetRandomInfo branch supplies the third seed for the compiled
    # nondeterministic per-particle scalar path. Reject a different provider.
    flags=re.findall(r'Out_IsDeterministic\s*=\s*(Constant\d+)\s*;',body)
    if len(flags)!=1 or not re.search(r'\bbool\s+'+re.escape(flags[0])+r'\s*=\s*false\s*;',body):
        raise ValueError('CALLER_ID_SOURCE_RANDOM_MODE_UNPROVEN')
    return dict(field='Translator.CallID',kind='int',width=1,value=value,
        source_script=script['path'],source_revision=source_revision,source_function=function,
        generated_hlsl_sha256=hashlib.sha256(hlsl.encode()).hexdigest(),
        correspondence='SOLE_SOURCE_CPU_SCALAR_RANDOM_CALLER',runtime_admitted=False)


def source_cpu_unique_id_contract(spawn, update, *, source_revision):
    """Prove the engine-owned persisted ID input; never synthesize its value.

    Pinned translator3533-3550 supplies TotalSpawnedParticles+ExecIndex before
    Spawn. The runtime must provide that counter/dispatch order separately.
    """
    from ueassettool.gpu_composite_schedule import SOURCE_REVISION
    if source_revision!=SOURCE_REVISION:raise ValueError('CPU_UNIQUE_ID_SOURCE_VERSION_UNPROVEN')
    if spawn.get('path','').removesuffix('.SpawnScript')!=update.get('path','').removesuffix('.UpdateScript') \
            or not spawn.get('path','').endswith('.SpawnScript') or not update.get('path','').endswith('.UpdateScript'):
        raise ValueError('CPU_UNIQUE_ID_COMPONENT_OWNER_MISMATCH')
    if spawn.get('usage') not in ('ParticleSpawnScript','ParticleSpawnScriptInterpolated') \
            or update.get('usage')!='ParticleUpdateScript':
        raise ValueError('CPU_UNIQUE_ID_SOURCE_USAGE_UNSUPPORTED')
    for script in (spawn,update):
        if script.get('compile_status')!='NCS_UpToDate' or script.get('source_synchronized') is not True:
            raise ValueError('CPU_UNIQUE_ID_COMPILED_SOURCE_REQUIRED')
    source=spawn['vm_fields']['LastHlslTranslation'];current=update['vm_fields']['LastHlslTranslation']
    if not re.search(r'Context\.Map(?:Spawn)?\.Particles\.UniqueID\s*=\s*Engine_Emitter_TotalSpawnedParticles\s*\+\s*ExecIndex\(\)\s*;',source):
        raise ValueError('CPU_UNIQUE_ID_BIRTH_PROVIDER_UNPROVEN')
    loads=re.findall(r'Context\.Map\.Particles\.UniqueID\s*=\s*InputDataInt\(0,\s*(\d+)\)\s*;',current)
    stores=re.findall(r'OutputDataInt\(0,\s*(\d+),\s*\w+,\s*Context\.Map(?:Update)?\.Particles\.UniqueID\)\s*;',source)
    if len(loads)!=1 or len(stores)!=1 or loads!=stores:
        raise ValueError('CPU_UNIQUE_ID_DATASET_BINDING_UNPROVEN')
    return {'field':'Particles.UniqueID','kind':'int','width':1,
            'birth_provider':'Engine_Emitter_TotalSpawnedParticles+ExecIndex',
            'runtime_admitted':False}


def source_dataset_contract(script, *, source_revision):
    """Typed persisted dataset plus source-proven wrapper birth initializers.

    This does not certify UniqueID production or Initial capture timing. Those
    remain explicit executor obligations, not inferred end-of-Spawn copies.
    """
    proof=inspect_gpu_wrapper_fields(script,[],source_revision=source_revision)
    if any(r['source_storage']=='Half' for r in proof['requirements']):
        raise ValueError('GPU_DATASET_HALF_STORAGE_CONVERSION_UNIMPLEMENTED')
    hlsl=script['vm_fields']['LastHlslTranslationGPU']
    init=_function(hlsl,'InitSpawnVariables')
    layout={r['field']:(r['kind'],r['width']) for r in proof['requirements']}
    zero={}
    for name,(kind,width) in layout.items():
        assignments=re.findall(r'Context\.MapSpawn\.'+re.escape(name)+r'(\.[xyzwrgba])?\s*=\s*([^;]+);',init)
        # Generated HLSL uses both vector swizzle alphabets, including for
        # Initial/Previous color snapshots. Validate a complete consistent
        # component set, not a single special field name.
        expected=({''},) if width==1 else tuple({'.'+c for c in alphabet[:width]}
                                                for alphabet in ('xyzw','rgba'))
        if len(assignments)!=width or {suffix for suffix,_ in assignments} not in expected \
                or any(value.strip() not in ('0','0.0f') for _,value in assignments):
            raise ValueError('GPU_DATASET_BIRTH_INITIALIZER_UNPROVEN:'+name)
        zero[name]=(kind,width)
    initial={}
    spawn=_function(hlsl,'SimulateMapSpawn')
    marker=spawn.find('//End Spawn Script!')
    for name in layout:
        if not name.startswith('Particles.Initial.'):continue
        source='Particles.'+name[len('Particles.Initial.'):]
        match=list(re.finditer(r'Context\.MapSpawn\.'+re.escape(name)+r'\s*=\s*Context\.MapSpawn\.'+re.escape(source)+r';',spawn))
        if marker<0 or len(match)!=1 or match[0].start()<marker \
                or re.search(r'Context\.MapSpawn\.'+re.escape(source)+r'(?:\.[xyzwrgba])?\s*=',spawn[marker:]):
            raise ValueError('GPU_DATASET_INITIAL_CAPTURE_TIMING_UNPROVEN:'+name)
        if layout.get(source)!=layout[name]:raise ValueError('GPU_DATASET_INITIAL_CAPTURE_TYPE_CONFLICT:'+name)
        initial[name]=source
    return {'field_layout':layout,'birth_zero_fields':zero,
            'initial_snapshots':initial,
            'unique_id_source':'Engine_Emitter_TotalSpawnedParticles+group_relative_ExecIndex',
            'previous_snapshots':{phase:{r['field']:r['provider']['bindings'][phase]
                for r in proof['requirements'] if r['provider']['kind']=='SOURCE_WRAPPER_PREVIOUS_SNAPSHOT'}
                for phase in ('birth','existing')},
            'source_script':proof['source_script'],
            'generated_hlsl_sha256':proof['generated_hlsl_sha256'],
            'runtime_admitted':False}


def inspect_gpu_wrapper_fields(script, layout, *, source_revision):
    schedule = certify_gpu_composite_schedule(script, source_revision=source_revision)
    hlsl = script['vm_fields']['LastHlslTranslationGPU']
    attributes = {'Particles.'+name for name in re.findall(r'Name="([\w.]+)"', script['vm_fields']['Attributes'])}
    store = _function(hlsl, 'StoreUpdateVariables')
    pattern = r'OutputData(Float|Int|Half)\(0,\s*(\d+),\s*WriteIndex,\s*Context\.MapUpdate\.(Particles\.[\w.]+)\);'
    matches = re.findall(pattern, store)
    if not matches or len(matches) != len(re.findall(r'OutputData(?:Float|Int|Half)\(', store)):
        raise ValueError('GPU_WRAPPER_OUTPUT_EXPRESSION_UNCLASSIFIED')
    records = {}
    for kind, register, expression in matches:
        candidates = [name for name in attributes if expression == name or expression.startswith(name+'.')]
        if not candidates: raise ValueError('GPU_WRAPPER_OUTPUT_ATTRIBUTE_MISSING:'+expression)
        name = max(candidates, key=len); suffix = expression[len(name):]
        if suffix not in ('', '.x', '.y', '.z', '.w', '.r', '.g', '.b', '.a'):
            raise ValueError('GPU_WRAPPER_COMPONENT_UNCLASSIFIED:'+expression)
        component = 0 if not suffix else (('rgba' if suffix[1] in 'rgba' else 'xyzw').index(suffix[1]))
        field = records.setdefault(name, {'source_storage':kind, 'components':{}})
        if kind != field['source_storage'] or component in field['components']:
            raise ValueError('GPU_WRAPPER_OUTPUT_TYPE_OR_COMPONENT_CONFLICT')
        field['components'][component] = int(register)
    snapshots = {}
    for function, phase in [('LoadUpdateVariables','existing'), ('HandlePreviousValuesForSpawn','birth')]:
        body = _function(hlsl, function)
        for destination, source in re.findall(r'Context\.Map(?:Update|Spawn)\.(Particles\.Previous\.[\w.]+)\s*=\s*Context\.Map(?:Update|Spawn)\.(Particles\.[\w.]+);', body):
            snapshots.setdefault(destination,{})[phase]=source
    known = {field['name']:field for field in layout}
    requirements = []
    for name, field in sorted(records.items()):
        components = field['components']; width = len(components)
        if set(components) != set(range(width)):
            raise ValueError('GPU_WRAPPER_OUTPUT_COMPONENT_GAP:'+name)
        kind = 'int' if field['source_storage']=='Int' else 'float'
        represented = name in known and known[name]['kind']==kind and known[name]['width']==width
        if name in snapshots:
            provider = {'kind':'SOURCE_WRAPPER_PREVIOUS_SNAPSHOT','bindings':snapshots[name]}
        elif name == 'Particles.UniqueID':
            main = re.sub(r'\s+','',_function(hlsl,'SimulateMainComputeCS'))
            expected = 'Context.MapSpawn.Particles.UniqueID=Engine_Emitter_TotalSpawnedParticles+ExecIndex();'
            if expected not in main: raise ValueError('GPU_WRAPPER_UNIQUE_ID_SOURCE_UNPROVEN')
            provider = {'kind':'SOURCE_WRAPPER_UNIQUE_ID','formula':'Engine_Emitter_TotalSpawnedParticles+group_relative_ExecIndex','encoding_required':'INT32_BITS_NOT_NUMERIC_FLOAT'}
        elif name.startswith('Particles.Initial.'):
            provider = {'kind':'SOURCE_INITIAL_RECORD','candidate_source_field':'Particles.'+name[len('Particles.Initial.'):],
                        'source_capture_timing':'UNASSESSED;trace original MapSpawn assignments before mapping to end-of-Spawn snapshot',
                        'limit':'Separate initial SSBO exists;its capture point and original renderer/current-record binding are not source-certified'}
        else:
            provider = {'kind':'PARTICLE_BODY_OR_RETAINED_CURRENT_RECORD'}
        requirements.append({'field':name,'kind':kind,'width':width,'source_storage':field['source_storage'],
            'source_registers':[components[i] for i in range(width)],'represented_in_body_layout':represented,
            'status':'REPRESENTABLE_EXECUTION_NOT_CERTIFIED' if represented else 'CONFIRMED_GAP',
            'provider':provider})
    return {'schema':'solum.source-gpu-wrapper-field-closure/v1','source_script':script['path'],
        'generated_hlsl_sha256':schedule['generated_hlsl_sha256'],
        'store_function_sha256':hashlib.sha256(store.encode()).hexdigest(),
        'requirements':requirements,'missing_fields':[r['field'] for r in requirements if not r['represented_in_body_layout']],
        'runtime_executed':False,'UE_parity':False}
