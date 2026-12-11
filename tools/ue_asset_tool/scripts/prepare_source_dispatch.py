#!/usr/bin/env python3
"""Prepare original CPU dispatch data using existing source lowerers.

No Editor, source execution, artistic presets, or runtime admission. JSON goes
to stdout so the caller can publish atomically after reviewing the receipt.
"""
import argparse
import hashlib
import json
from pathlib import Path

from ueassettool.binding_plan import plan_emitter_current_curve_ports
from ueassettool.birth_program import (
    compile_spawn_birth, compile_spawn_graph_birth, compile_update_graph_step, compile_system_state_step,
    inspect_source_emitter_batch, ordered_emitter_dispatch_programs, compile_spawn_rate_step,
    compile_emitter_state_step)
from ueassettool.module_graph import (
    export_niagara_contract, compile_graph_contract, compile_module_source,
    reuse_source_policy_graphs, selected_system_stage_chain)
from summarize_niagara_contract import summarize


def prepare(source, pipeline, cache_root):
    source, pipeline, cache_root = map(Path, (source, pipeline, cache_root))
    digest = hashlib.sha256(source.read_bytes()).hexdigest()
    meta = json.loads((pipeline/'decoded_source_meta.json').read_bytes())
    if meta.get('source_sha256') != digest:
        raise ValueError('SOURCE_DISPATCH_ROOT_HASH_MISMATCH')
    motion = json.loads((pipeline/'motion_bindings.json').read_bytes())
    candidates = [{'source_engine': motion.get('source_engine'),
                   'source_module_graphs': json.loads(p.read_bytes()).get('graphs', {})}
                  for p in sorted(cache_root.glob('*/import_pipeline/module_graphs/*dispatch_bundle.json'))]
    for path in sorted(cache_root.glob('*/import_pipeline/module_graphs/source_system_*_module.json')):
        graph = json.loads(path.read_bytes())
        version = (None if graph.get('version_mode') == 'SINGLE_AVAILABLE_VERSION_UNVERIFIED_RUNTIME_SELECTION'
                   else graph.get('selected_version'))
        key = str(graph.get('source_identity')) + '|' + str(version)
        candidates.append({'source_engine': motion.get('source_engine'), 'source_module_graphs': {key: graph}})
    for _ in range(1 + sum(len(c['source_module_graphs']) for c in candidates)):
        if not reuse_source_policy_graphs(motion, candidates)['joined']:
            break
    else:
        raise ValueError('SOURCE_DISPATCH_GRAPH_CLOSURE_NOT_CONVERGED')
    contract = export_niagara_contract(source)
    document = summarize(contract)
    if document.get('source', {}).get('sha256') != digest:
        raise ValueError('SOURCE_DISPATCH_CONTRACT_HASH_MISMATCH')
    native = json.loads((cache_root/'source_native_curve_bindings.json').read_bytes())
    systems = document.get('systems', [])
    if len(systems) != 1:
        raise ValueError('SOURCE_DISPATCH_SYSTEM_ROOT_NOT_UNIQUE')
    asset = systems[0]['object']
    system_graph = compile_graph_contract(contract, asset+'.SystemUpdateScript', None)
    system_graph['source_sha256'] = digest
    system_chain = selected_system_stage_chain(system_graph, document, 'ENiagaraScriptUsage::SystemUpdateScript')
    module_calls = [call for call in system_chain['calls'] if call['kind'] == 'MODULE']
    if len(module_calls) != 1 or module_calls[0]['function_script'] != '/Niagara/Modules/System/SystemState.SystemState' \
            or system_chain['calls'][0]['kind'] != 'MODULE':
        raise ValueError('SOURCE_DISPATCH_SYSTEM_CALL_ORDER_UNLOWERED')
    active_emitters = [call['emitter'] for call in system_chain['calls']
                       if call['kind'] == 'EMITTER' and call['enabled']]
    component_refs = []
    for path in sorted((cache_root/'owner_components').glob('*.actor_plan.json')):
        plan = json.loads(path.read_bytes())
        for component in plan.get('components', []):
            if component.get('properties', {}).get('Asset', {}).get('object') != asset:
                continue
            owner = plan['source']
            if owner.get('engine') != document['source']['engine'] \
                    or hashlib.sha256(Path(owner['path']).read_bytes()).hexdigest() != owner['sha256']:
                raise ValueError('SOURCE_DISPATCH_SCS_OWNER_REVISION_MISMATCH')
            component_refs.append({'owner_plan_path': str(path),
                'owner_plan_sha256': hashlib.sha256(path.read_bytes()).hexdigest(),
                'source_owner': owner, 'member_guid': component['member_guid'],
                'member_name': component['member_name'], 'native_class': component['native_class'],
                'source_node': component['node'], 'source_particle_asset': asset})
    inspection = inspect_source_emitter_batch(motion, digest, include_programs=True)
    system_identity = '/Niagara/Modules/System/SystemState.SystemState'
    system_graphs = [g for g in motion['source_module_graphs'].values()
                     if g.get('source_identity') == system_identity]
    if len(system_graphs) != 1:
        raise ValueError('SOURCE_DISPATCH_SYSTEM_BODY_NOT_UNIQUE')
    sg = system_graphs[0]
    system = [compile_system_state_step(motion, sg, sg['source_sha256'], digest,
                                       initial_step=first) for first in (False, True)]
    emitters = []
    for emitter in active_emitters:
        scripts = motion['emitter_stage_scripts'][emitter]
        ordered = ordered_emitter_dispatch_programs(motion, inspection, emitter)
        spawn_graph = compile_graph_contract(contract, scripts['spawn'], None)
        update_graph = compile_graph_contract(contract, scripts['update'], None)
        spawn_graph['source_sha256'] = update_graph['source_sha256'] = digest
        spawn = compile_spawn_graph_birth(motion, emitter, spawn_graph, digest,
            dataset_fields={'Particles.Age': (1, 'float'),
                            'Particles.NormalizedAge': (1, 'float'),
                            'DataInstance.Alive': (1, 'bool')})
        if spawn['sim_target'] != 'ENiagaraSimTarget::CPUSim':
            raise ValueError('SOURCE_DISPATCH_GPU_POLICY_NOT_ADMITTED:' + emitter)
        fields = {name: (spawn['instructions'][reg]['width'], spawn['instructions'][reg]['kind'])
                  for name, reg in spawn['fields'].items()}
        initial = {'Particles.Initial.' + name[len('Particles.'):]: shape
                   for name, shape in fields.items() if name.startswith('Particles.')}
        plan = plan_emitter_current_curve_ports(document, native, source_script=scripts['update'])
        ports = plan['emitters'][emitter]['curve_ports']
        update = compile_update_graph_step(motion, emitter, update_graph, digest,
            current_fields=fields, initial_fields=initial, curve_ports=ports)
        emitters.append({'emitter': emitter, 'controller': ordered,
                         'spawn': spawn, 'update': update, 'curve_plan': plan})
    return {'schema': 'solum.prepared-source-cpu-dispatch/v1', 'source_root_sha256': digest,
            'runtime_admitted': False,
            'system_source_chain': system_chain,
            'source_component_refs': component_refs,
            'source_contract_ref': {'path': str(source), 'sha256': digest,
                                    'status': contract.get('status')},
            'native_curve_cache_ref': {'path': str(cache_root/'source_native_curve_bindings.json'),
                'sha256': hashlib.sha256((cache_root/'source_native_curve_bindings.json').read_bytes()).hexdigest()},
            'system_program': system[0], 'initial_system_program': system[1],
            'emitters': emitters, 'renderer_bindings': json.loads((pipeline/'active_renderers.json').read_bytes()),
            'remaining': ['CURRENT_COMPONENT_SYSTEM_INPUTS', 'SOURCE_CPU_RANDOM_DISPATCH',
                          'SCS_NATIVE_BINDING', 'SOURCE_ALLOCATION_AND_ORDER', 'MALI_EXECUTION']}


def refresh_spawn_preflight(preparation_path, pipeline, reused_motion=(), source_graphs=(), publish=False):
    """Recompute all enabled bodies in retained source order; never admit runtime."""
    from ueassettool.module_graph import _atomic_json
    preparation_path,pipeline=map(Path,(preparation_path,pipeline))
    original=preparation_path.read_bytes();packet=json.loads(original)
    motion_path=pipeline/'motion_bindings.json'
    expected=packet['source_inputs'].get(str(motion_path))
    if not expected or hashlib.sha256(motion_path.read_bytes()).hexdigest()!=expected:
        raise ValueError('SPAWN_PREFLIGHT_MOTION_IDENTITY_MISMATCH')
    motion=json.loads(motion_path.read_bytes())
    candidates=[json.loads(Path(path).read_bytes()) for path in reused_motion]
    graphs=[json.loads(Path(path).read_bytes()) for path in source_graphs]
    if graphs:
        candidates.append({'source_engine':motion['source_engine'],'source_module_graphs':{
            g['source_identity']+'|'+str(g['selected_version']):g for g in graphs}})
    reuse_source_policy_graphs(motion,candidates)
    order=packet['emitter_binding_order']
    disabled={r['emitter'] for r in packet['disabled_emitter_handles'] if r['enabled'] is False}
    if len(disabled)!=len(packet['disabled_emitter_handles']):
        raise ValueError('SPAWN_PREFLIGHT_DISABLED_HANDLE_STATE_INVALID')
    if len(order)!=len(set(order)) or set(order)&disabled or len(order)!=packet['emitter_controller_enabled_count']:
        raise ValueError('SPAWN_PREFLIGHT_ENABLED_SOURCE_ORDER_INVALID')
    rows=[]
    for emitter in order:
        try:
            program=compile_spawn_birth(motion,emitter)
            rows.append({'emitter':emitter,'program':program,'status':'BODY_LOWERED',
                'scope':'SOURCE_SPAWN_BODY_ONLY_NOT_RUNTIME_ADMISSION'})
        except ValueError as failure:
            rows.append({'emitter':emitter,'status':'BLOCKED','reason':str(failure),
                'owner':'ueassettool.birth_program.compile_spawn_birth',
                'action':'Retain explicit gap;do not execute incomplete body or omit sibling checks'})
    repo=Path(__file__).resolve().parents[3]
    identities={str(p.relative_to(repo)):hashlib.sha256(p.read_bytes()).hexdigest() for p in (
        repo/'tools/ue_asset_tool/src/ueassettool/birth_program.py',
        repo/'tools/ue_asset_tool/src/ueassettool/module_eval.py',
        repo/'apps/engine/src/main/java/com/solum/engine/vfx/SolumVfxBirthProgram.java')}
    packet['previous_preparation_sha256']=hashlib.sha256(original).hexdigest()
    packet['particle_spawn_preflight']={'rows':rows,'body_lowered':sum(r['status']=='BODY_LOWERED' for r in rows),
        'required_enabled_emitters':len(order),'compiler_identities':identities,
        'runtime_admitted':False,'device_executed':False}
    if publish:_atomic_json(preparation_path,packet)
    return {'body_lowered':packet['particle_spawn_preflight']['body_lowered'],'required':len(order),
        'failures':[{k:v for k,v in r.items() if k!='program'} for r in rows if r['status']!='BODY_LOWERED'],
        'published':publish,'runtime_admitted':False,'device_executed':False,
        'artifact_sha256':hashlib.sha256(preparation_path.read_bytes()).hexdigest() if publish else None}


def refresh_particle_stage_preflight(preparation_path, reused_motion=(), source_graphs=(), publish=False,
        acquire_modules=(), gpu_source_cache=None):
    """Compile complete selected Spawn/Update graphs; collect all sibling gaps.

    Existing retained motion/curve data are reused. Only absent original caller
    graph IR is decoded once from the hash-verified root and retained in the
    same preparation artifact, not reacquired from Editor.
    """
    from ueassettool.module_graph import _atomic_json
    path=Path(preparation_path);pipeline=path.parent
    packet=json.loads(path.read_bytes());source=json.loads((pipeline/'decoded_source.json').read_bytes())
    meta=json.loads((pipeline/'decoded_source_meta.json').read_bytes())
    if hashlib.sha256((pipeline/'decoded_source.json').read_bytes()).hexdigest()!=meta['decoded_sha256']:
        raise ValueError('PARTICLE_PREFLIGHT_SUMMARY_IDENTITY_MISMATCH')
    root=source['source'];root_hash=root['sha256']
    if root_hash!=meta['source_sha256'] or hashlib.sha256(Path(root['path']).read_bytes()).hexdigest()!=root_hash:
        raise ValueError('PARTICLE_PREFLIGHT_ROOT_IDENTITY_MISMATCH')
    motion_path=pipeline/'motion_bindings.json'
    if hashlib.sha256(motion_path.read_bytes()).hexdigest()!=packet['source_inputs'].get(str(motion_path)):
        raise ValueError('PARTICLE_PREFLIGHT_MOTION_IDENTITY_MISMATCH')
    motion=json.loads(motion_path.read_bytes())
    candidates=[json.loads(Path(p).read_bytes()) for p in reused_motion]
    for p in source_graphs:
        graph=json.loads(Path(p).read_bytes())
        candidates.append({'source_engine':motion['source_engine'],'source_module_graphs':{
            graph['source_identity']+'|'+str(graph['selected_version']):graph}})
    # Targeted acquisition from retained exact source inventory, never guess a
    # version from the exposed/default version or retry Editor extraction.
    inventory=json.loads((pipeline/'module_sources.json').read_bytes())
    for identity in acquire_modules:
        calls=[c for s in motion['stages'] for c in s['function_calls'] if c.get('function_script')==identity]
        versions={c.get('selected_script_version') for c in calls}
        if not calls or None in versions:
            raise ValueError('PARTICLE_PREFLIGHT_MODULE_SELECTION_UNVERIFIED:'+identity)
        for version in versions:
            rows=[r for r in inventory['functions'] if r['identity']==identity and r['selected_script_version']==version]
            if len(rows)!=1:raise ValueError('PARTICLE_PREFLIGHT_MODULE_SOURCE_NOT_UNIQUE:'+identity)
            row=rows[0];key=identity+'|'+version
            cache=pipeline/'module_graphs'/('selected_'+hashlib.sha256(key.encode()).hexdigest()[:24]+'.json')
            if cache.exists():
                graph=json.loads(cache.read_bytes())
                if (graph['source_identity'],graph['selected_version'],graph['source_sha256'])!=(identity,version,row['source_sha256']):
                    raise ValueError('PARTICLE_PREFLIGHT_MODULE_CACHE_IDENTITY_MISMATCH:'+identity)
                if hashlib.sha256(Path(row['source_path']).read_bytes()).hexdigest()!=row['source_sha256']:
                    raise ValueError('PARTICLE_PREFLIGHT_MODULE_SOURCE_IDENTITY_MISMATCH:'+identity)
            else:
                graph=compile_module_source(Path(row['source_path']),identity,version,row['source_sha256'])
            suffix='/'+identity.split('.',1)[0][len('/Niagara/'):] + '.uasset'
            if row.get('source_scope')!='MOUNT_PACKAGE' or not row['source_path'].endswith(suffix):
                raise ValueError('PARTICLE_PREFLIGHT_MODULE_MOUNT_IDENTITY_MISMATCH:'+identity)
            # Existing reuse verifier reconstructs builtin paths from this
            # mount anchor and rechecks original bytes, not merely JSON names.
            graph['source_enum_root']=str(Path(row['source_path'][:-len(suffix)])/'Enums')
            if publish:_atomic_json(cache,graph)
            candidates.append({'source_engine':motion['source_engine'],'source_module_graphs':{key:graph}})
    for cached in sorted(pipeline.parents[1].glob('*/import_pipeline/module_graphs/*dispatch_bundle.json')):
        candidates.append({'source_engine':motion['source_engine'],
            'source_module_graphs':json.loads(cached.read_bytes()).get('graphs',{})})
    reuse_source_policy_graphs(motion,candidates)
    order=packet['emitter_binding_order']
    disabled={r['emitter'] for r in packet['disabled_emitter_handles'] if r['enabled'] is False}
    if len(order)!=len(set(order)) or set(order)&disabled or len(order)!=packet['emitter_controller_enabled_count']:
        raise ValueError('PARTICLE_PREFLIGHT_ENABLED_SOURCE_ORDER_INVALID')
    saved=packet.get('particle_stage_graphs')
    if saved is not None and saved['source_root_sha256']!=root_hash:
        raise ValueError('PARTICLE_PREFLIGHT_SAVED_GRAPH_IDENTITY_MISMATCH')
    if saved is None:
        contract=export_niagara_contract(root['path'])
        if contract['source']['sha256']!=root_hash:
            raise ValueError('PARTICLE_PREFLIGHT_DECODED_ROOT_IDENTITY_MISMATCH')
        graphs={}
        for emitter in order:
            for phase in ('spawn','update'):
                identity=motion['emitter_stage_scripts'][emitter][phase]
                graph=compile_graph_contract(contract,identity,None)
                graph['source_sha256']=root_hash;graphs[identity]=graph
        saved={'source_root_sha256':root_hash,'graphs':graphs}
        packet['particle_stage_graphs']=saved
        del contract
    namespace=json.loads((pipeline/'source_emitter_namespace_binding.json').read_bytes())['source_document']
    if namespace['source']['sha256']!=root_hash:
        raise ValueError('PARTICLE_PREFLIGHT_NAMESPACE_IDENTITY_MISMATCH')
    # Namespace acquisition retained controllers only; original saved summary
    # owns ParticleSpawn/Update scripts. Join proven aliases without inventing
    # a verified script in that reduced document.
    curve_document=dict(source,emitters=namespace['emitters'])
    native_path=pipeline.parents[1]/'source_native_curve_bindings.json'
    native=json.loads(native_path.read_bytes())
    # Persisted Attributes include fields emitted by UE's wrapper, not just
    # explicit Spawn graph outputs. Reuse one verified Editor export.
    gpu_datasets={}
    if gpu_source_cache is not None:
        from ueassettool.gpu_wrapper_fields import load_source_gpu_scripts, source_dataset_contract
        from ueassettool.gpu_particle_program import SOURCE_REVISION
        package=root['package'];system_path=package+'.'+package.rsplit('/',1)[1]
        for script in load_source_gpu_scripts(gpu_source_cache,system_path):
            dataset=source_dataset_contract(script,source_revision=SOURCE_REVISION)
            name=script['path'].split(':')[-1].removesuffix('.GPUComputeScript')
            if name in gpu_datasets:raise ValueError('PARTICLE_DATASET_EMITTER_NOT_UNIQUE:'+name)
            gpu_datasets[name]=dataset
    control_curves=plan_emitter_current_curve_ports(curve_document,native)
    # The System dispatch DI map owns these emission-module receivers, not the
    # ParticleUpdate DI map. Reuse exact aliases and native curve resources.
    for emitter in order:
        controller=packet['emitters'][emitter]
        for i,program in enumerate(controller['programs']):
            handlers={'/Niagara/Modules/Emitter/SpawnRate.SpawnRate':compile_spawn_rate_step,
                '/Niagara/Modules/Emitter/EmitterState.EmitterState':compile_emitter_state_step}
            handler=handlers.get(program['source_module_identity'])
            if handler is None:continue
            key=program['source_module_identity']+'|'+str(program['source_version'])
            graph=packet['controller_module_graphs'][key]
            extra={'curve_ports':control_curves['emitters'][emitter]['curve_ports']} if handler is compile_spawn_rate_step else {}
            controller['programs'][i]=handler(motion,emitter,graph,program['source_module_sha256'],root_hash,**extra)
            controller['initial_programs'][i]=handler(motion,emitter,graph,
                program['source_module_sha256'],root_hash,initial_step=True,**extra)
    rows=[]
    for emitter in order:
        row={'emitter':emitter,'runtime_admitted':False};scripts=motion['emitter_stage_scripts'][emitter]
        try:
            spawn=compile_spawn_graph_birth(motion,emitter,saved['graphs'][scripts['spawn']],root_hash,
                dataset_fields={'Particles.Age':(1,'float'),'Particles.NormalizedAge':(1,'float'),
                    'DataInstance.Alive':(1,'bool')})
            row['spawn']=spawn;row['spawn_status']='LOWERED'
            fields={name:(spawn['instructions'][reg]['width'],spawn['instructions'][reg]['kind'])
                    for name,reg in spawn['fields'].items()}
            dataset=gpu_datasets.get(emitter.rsplit('.',1)[-1])
            if spawn['sim_target']=='ENiagaraSimTarget::GPUComputeSim':
                if dataset is None:raise ValueError('PARTICLE_GPU_SOURCE_DATASET_REQUIRED:'+emitter)
                for name,(kind,width) in dataset['field_layout'].items():
                    if name.startswith(('Particles.Previous.','Particles.Initial.')):continue
                    shape=(width,kind)
                    if name in fields and fields[name]!=shape:
                        raise ValueError('PARTICLE_GPU_SOURCE_DATASET_TYPE_CONFLICT:'+name)
                    fields[name]=shape
            # These entry values are produced by the source base dataset loader.
            fields.update({'Particles.Age':(1,'float'),'Particles.NormalizedAge':(1,'float'),
                'DataInstance.Alive':(1,'bool')})
            initial={'Particles.Initial.'+name[len('Particles.'):]:shape
                for name,shape in fields.items() if name.startswith('Particles.')}
            plan=plan_emitter_current_curve_ports(curve_document,native,source_script=scripts['update'])
            update=compile_update_graph_step(motion,emitter,saved['graphs'][scripts['update']],root_hash,
                current_fields=fields,initial_fields=initial,curve_ports=plan['emitters'][emitter]['curve_ports'],
                previous_fields=dataset['previous_snapshots']['existing'] if dataset is not None else None)
            row.update(update=update,curve_plan=plan,status='STAGES_LOWERED')
            if dataset is not None:row['source_dataset_contract']=dataset
        except ValueError as error:
            row.update(status='BLOCKED',owner='source-particle-stage-preflight',reason=str(error),
                expected='Complete original Spawn/Update executable residual',actual='Unlowered source dependency',
                action='Retain gap;continue independent emitters;no runtime admission')
        rows.append(row)
    result={'rows':rows,'required_enabled_emitters':len(order),
        'reproduction_inputs':{'gpu_source_cache':str(gpu_source_cache) if gpu_source_cache is not None else None,
            'reused_motion':list(reused_motion),'source_graphs':list(source_graphs),'acquire_modules':list(acquire_modules)},
        'spawn_lowered':sum('spawn' in r for r in rows),
        'update_lowered':sum(r['status']=='STAGES_LOWERED' for r in rows),
        'source_root_sha256':root_hash,'native_curve_sha256':hashlib.sha256(native_path.read_bytes()).hexdigest(),
        'runtime_admitted':False,'device_executed':False}
    repo=Path(__file__).resolve().parents[3]
    result['compiler_identities']={str(p.relative_to(repo)):hashlib.sha256(p.read_bytes()).hexdigest()
        for p in (repo/'tools/ue_asset_tool/src/ueassettool/birth_program.py',
            repo/'tools/ue_asset_tool/src/ueassettool/module_eval.py',
            repo/'tools/ue_asset_tool/src/ueassettool/module_graph.py',Path(__file__).resolve(),
            repo/'tools/ue_asset_tool/src/ueassettool/gpu_wrapper_fields.py',
            repo/'tools/ue_asset_tool/src/ueassettool/gpu_composite_schedule.py',
            repo/'apps/engine/src/main/java/com/solum/engine/vfx/SolumVfxBirthProgram.java')}
    packet['particle_stage_preflight']=result
    control_graphs={}
    # These are the same previously prepared controller bundles consumed by
    # prepare()/inspect_saved_emitter_batch, not another source extraction.
    controller_pool=list(motion['source_module_graphs'].values())
    # The retained preparation already owns these exact controller graphs.
    # The identity/path/hash verification below still applies to every reuse.
    controller_pool.extend(packet.get('controller_module_graphs',{}).values())
    for candidate in candidates:controller_pool.extend(candidate.get('source_module_graphs',{}).values())
    for cached in sorted(pipeline.parents[1].glob('*/import_pipeline/module_graphs/*dispatch_bundle.json')):
        controller_pool.extend(json.loads(cached.read_bytes()).get('graphs',{}).values())
    for controller in [packet['system'],*[packet['emitters'][emitter] for emitter in order]]:
        for phase in ('programs','initial_programs'):
            for program in controller[phase]:
                key=program['source_module_identity']+'|'+str(program['source_version'])
                matches=[g for g in controller_pool
                    if g.get('source_identity')==program['source_module_identity']
                    and g.get('selected_version')==program['source_version']
                    and g.get('source_sha256')==program['source_module_sha256']]
                if not matches or any(g!=matches[0] for g in matches):
                    raise ValueError('PARTICLE_PREFLIGHT_CONTROL_GRAPH_AUTHORITY_MISSING:'+key)
                graph=matches[0]
                anchor=graph.get('source_enum_root')
                if not anchor:raise ValueError('PARTICLE_PREFLIGHT_CONTROL_SOURCE_ANCHOR_MISSING:'+key)
                original=Path(anchor).parent/(program['source_module_identity'].split('.',1)[0][len('/Niagara/'):] + '.uasset')
                if hashlib.sha256(original.read_bytes()).hexdigest()!=program['source_module_sha256']:
                    raise ValueError('PARTICLE_PREFLIGHT_CONTROL_SOURCE_IDENTITY_MISMATCH:'+key)
                control_graphs[key]=matches[0]
    packet['controller_module_graphs']=control_graphs
    if publish:
        _atomic_json(path,packet)
        # Runtime consumes compiled records, not repeated offline caller graphs.
        # Full source/IR remains in preparation for further dependency work.
        runtime_keys=('source','system','emitters','emitter_binding_order','disabled_emitter_handles',
            'source_system_dispatch','controller_module_graphs','particle_stage_preflight')
        runtime={key:packet[key] for key in runtime_keys}
        runtime.update(schema='solum.source-component-runtime-bundle/v1',
            preparation_ref={'path':str(path),'sha256':hashlib.sha256(path.read_bytes()).hexdigest()},
            runtime_admitted=False,device_executed=False)
        _atomic_json(pipeline/'source_component_runtime_bundle.json',runtime)
    return {k:v for k,v in result.items() if k!='rows'} | {
        'failures':[{k:v for k,v in r.items() if k not in ('spawn','update','curve_plan')}
                    for r in rows if r['status']=='BLOCKED'],
        'published':publish,'artifact_sha256':hashlib.sha256(path.read_bytes()).hexdigest() if publish else None}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source',nargs='?'); parser.add_argument('pipeline',nargs='?'); parser.add_argument('cache_root',nargs='?')
    parser.add_argument('--spawn-preflight',metavar='PREPARATION')
    parser.add_argument('--particle-stage-preflight',metavar='PREPARATION')
    parser.add_argument('--reuse-motion',action='append',default=[])
    parser.add_argument('--source-graph',action='append',default=[])
    parser.add_argument('--acquire-module',action='append',default=[],help='Compile an exact selected module from retained hashed inventory')
    parser.add_argument('--publish',action='store_true')
    parser.add_argument('--gpu-source-cache',help='Retained hash-verified UE compiled Attributes/wrapper export')
    args = parser.parse_args()
    if args.spawn_preflight and args.particle_stage_preflight:parser.error('Select exactly one preflight')
    if args.particle_stage_preflight:
        result=refresh_particle_stage_preflight(args.particle_stage_preflight,args.reuse_motion,args.source_graph,args.publish,args.acquire_module,args.gpu_source_cache)
    elif args.spawn_preflight:
        result=refresh_spawn_preflight(args.spawn_preflight,Path(args.spawn_preflight).parent,
            args.reuse_motion,args.source_graph,args.publish)
    else:
        if not all((args.source,args.pipeline,args.cache_root)):parser.error('source,pipeline,cache_root required')
        result=prepare(args.source,args.pipeline,args.cache_root)
    print(json.dumps(result,separators=(',', ':')))
