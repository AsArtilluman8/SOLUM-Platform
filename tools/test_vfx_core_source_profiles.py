"""Executable source-admission challenges,not invented VFX implementations.

Original content is read from the already pinned local UE source. Missing
callee graphs are reported as a fixture/dependency boundary,not a missing math
function. Controlled DI callers use reviewed native registrations,not guessed
Niagara effects. No source export,network,engine edits or runtime credit.
"""
import copy
import hashlib
import json
import re
import unittest
from functools import lru_cache
from pathlib import Path
import vfx_core_analyze_111 as analysis

LAB=analysis.core.LAB
UE=analysis.core.RUNTIME/'stage2_ue_source/bd14f12b6ec2153ef168a4ae958be8f68d3cd68b'
EVIDENCE_INPUTS=set()
CONTENT_GROUPS={
    'VFX_BEAM_CONSTRUCTION','VFX_COLLISION_QUERIES','VFX_COLLISION_RESPONSE','VFX_CONSTRAINTS',
    'VFX_CROSS_PARTICLE_READ','VFX_CROSS_PARTICLE_SPAWN','VFX_GRID_FIELDS',
    'VFX_MESH_REPRODUCTION','VFX_MESH_SAMPLING','VFX_PARTICLE_EXPORT','VFX_PIVOT_PAINTER',
    'VFX_POSITION_CONSTRAINTS','VFX_REGION_MASKS','VFX_SCALABILITY','VFX_SKELETAL_SAMPLING',
    'VFX_SPLINE_SAMPLING'}


class RequiredProfileRejected(Exception):
    diagnostic_status='REQUIRED_PROFILE_REJECTED'
    def __init__(self,message,evidence):super().__init__(message);self.evidence=evidence


def pin(path,expected=None):
    path=Path(path);actual=analysis.sha(path)
    if expected and actual!=expected:raise ValueError('TEST_SOURCE_HASH_CHANGED:'+str(path))
    EVIDENCE_INPUTS.add(path);return actual


@lru_cache(maxsize=1)
def tables():
    paths=[LAB/'core_content_identities.jsonl',LAB/'core_source_inventory.jsonl',
        LAB/'evidence/core_c4_source_composition_cache_02.json']
    for path in paths:pin(path)
    identities={d['path']:d for line in paths[0].read_text().splitlines()for d in [json.loads(line)]}
    callables={d['key']:d for line in paths[1].read_text().splitlines()for d in [json.loads(line)]if d['kind']=='CALLABLE'}
    cache=json.loads(paths[2].read_bytes())['records']
    return identities,callables,cache,{}


def library_for(roots):
    """Only reachable existing cached callees;no whole-library memory load."""
    identities,_,cache,_=tables();library={};pending=list(roots);visited=set()
    while pending:
        graph=pending.pop();key=graph['source_identity']+'|'+str(graph['selected_version'])
        if key in visited:continue
        visited.add(key);library[key]=graph
        if len(visited)>96:raise ValueError('TEST_REACHABLE_GRAPH_BUDGET')
        for node in graph['nodes']:
            identity=node.get('function_script');version=node.get('selected_script_version')
            if not isinstance(identity,str)or not identity.startswith('/Niagara/'):continue
            path='Engine/Plugins/FX/Niagara/Content/'+identity[9:].split('.',1)[0]+'.uasset'
            record=cache.get(path)
            if record and record.get('graphs'):
                children=[]
                for entry in record['graphs']:
                    pin(entry['path'],entry['sha256']);pin(record['source_file'],record['source_sha256'])
                    children.append(json.loads(Path(entry['path']).read_bytes()))
            elif path in identities:
                try:children=graphs_for(path)
                except (ValueError,KeyError,OSError):continue # lowerer retains exact missing selected dependency
            else:continue
            for child in children:
                child_version=child['selected_version']
                if child_version!=version and not(version is None and len(children)==1):continue
                if child['source_identity'].casefold()!=identity.casefold():continue
                library[identity+'|'+str(version)]=child
                pending.append(child)
                if version is None and child_version is not None:
                    library[identity+'|None']=dict(child,version_mode='SINGLE_AVAILABLE_VERSION_UNVERIFIED_RUNTIME_SELECTION')
    return library


def graphs_for(path):
    from ueassettool.contracts import export_niagara_contract
    from ueassettool.module_graph import compile_graph_contract
    identities,_,cache,_=tables();identity=identities[path]
    source=Path(identity['source_file']);source_hash=pin(source,identity['source_sha256'])
    if path in cache and cache[path].get('graphs'):
        return [json.loads(Path(e['path']).read_bytes())for e in cache[path].get('graphs',[])]
    # Test cache only. Do not mutate the original source/closure manifests.
    folder=analysis.core.ROOT/'_work/vfx_core111_source_profiles';folder.mkdir(exist_ok=True)
    file=folder/(source_hash+'.json')
    frontend=pin(analysis.core.ROOT/'tools/ue_asset_tool/src/ueassettool/module_graph.py')
    exporter=pin(analysis.core.ROOT/'tools/ue_asset_tool/src/ueassettool/contracts.py')
    if file.exists():
        saved=json.loads(file.read_bytes())
        if saved.get('source_sha256')==source_hash and saved.get('frontend')==frontend and saved.get('exporter')==exporter:
            pin(file);return saved['graphs']
    contract=export_niagara_contract(source)
    scripts=[s for s in contract['scripts']if s['object'].rpartition('.')[2].casefold()==source.stem.casefold()]
    if len(scripts)!=1:raise ValueError('TEST_SOURCE_ROOT_SCRIPT_UNAVAILABLE:'+path)
    script=scripts[0];name=script['object'].rpartition('.')[2]
    reference='/Niagara/'+path.split('/Content/',1)[1][:-7]+'.'+name
    versions=[v['version']['guid']for v in script['versions']]or[None]
    graphs=[]
    for version in versions:
        graph=compile_graph_contract(contract,reference,version);graph['source_sha256']=source_hash;graphs.append(graph)
    analysis.write(file,json.dumps(dict(source_sha256=source_hash,frontend=frontend,exporter=exporter,graphs=graphs))+'\n')
    pin(file);return graphs


def compile_lowered(lower):
    import test_vfx_stage_native_compiler as native
    from ueassettool.module_graph import attach_source_stage_function
    native.FOLDER=analysis.core.ROOT/'_work/vfx_stage_compiler_native_29'
    native.EXECUTABLE=native.FOLDER/'solum-vfx-stage-compiler'
    native.identity()
    source=native.fixture();callers={}
    # Explicit unit-valued controlled caller inputs,not inferred UE defaults.
    source['position_frame']=dict(domain='UE_NIAGARA_SIMULATION_CM_ZUP',system_world_origin=[0,0,0])
    for binding in lower['bindings']:
        if any(k in binding for k in ('external','intrinsic')):continue
        if 'state'in binding:field=binding['state']['field']
        elif binding.get('required'):
            field='User.argument'+str(binding['parameter']);callers[binding['name']]=field
        else:continue # preserve actual saved optional/default values
        kind=binding['kind'];width=binding['width']
        values=([1 if i%5==0 else 0 for i in range(16)]if kind=='matrix'else[True if kind=='bool'else 1]*width)
        source['attributes'][field]=dict(kind=kind,width=width,initial=values)
    result_type=lower['result_type'];field='User.result'
    source['attributes'][field]=dict(**result_type,initial=[False if result_type['kind']=='bool'else 0]*result_type['width'])
    attach_source_stage_function(source,lower,field,callers)
    reply=native.run(source,spirv=True)
    return hashlib.sha256(reply['stages']['INITIALIZE']['shader'].encode()).hexdigest()


class SourceContentProfileTests(unittest.TestCase):
    def exercise_member(self,group,member,path):
        from ueassettool.module_graph import compile_pure_stage_function,compile_source_module_outputs
        observations=[];rejected=[]
        try:graphs=graphs_for(path)
        except (ValueError,KeyError,OSError)as error:
            raise RequiredProfileRejected('SOURCE_DECODING_BOUNDARY:'+str(error),dict(group=group,member=member,stage='EXTRACTION'))
        if not graphs:raise RequiredProfileRejected('SOURCE_SELECTED_GRAPHS_UNAVAILABLE',dict(group=group,member=member))
        library=library_for(graphs)
        enum_root=UE/'Engine/Plugins/FX/Niagara/Content/Enums'
        for graph in graphs:
            from ueassettool.module_graph import source_owner_frame_bindings
            state=source_owner_frame_bindings()
            types={'/Script/Niagara.NiagaraFloat':('float',1),'/Script/Niagara.NiagaraInt32':('int',1),
                '/Script/Niagara.NiagaraID':('int',2),
                '/Script/Niagara.NiagaraBool':('bool',1),'/Script/Niagara.NiagaraPosition':('position',3),
                '/Script/CoreUObject.Vector2f':('float',2),'/Script/CoreUObject.Vector3f':('float',3),
                '/Script/CoreUObject.Vector4f':('float',4),'/Script/CoreUObject.LinearColor':('float',4),
                '/Script/CoreUObject.Quat4f':('float',4),'/Script/Niagara.NiagaraMatrix':('matrix',4)}
            for node in graph['nodes']:
                if node['kind']!='NiagaraNodeParameterMapGet':continue
                for p in node['pins']:
                    shape=types.get(p['type'].get('object'));name=p['name']
                    if p['direction']=='output'and shape and name.startswith(('Particles.','Emitter.','System.')):
                        state[name]=dict(kind=shape[0],width=shape[1],field='State_'+hashlib.sha256(name.encode()).hexdigest()[:12])
            # Independent declared terminals,not just the first rejection.
            outputs=[p['name']for n in graph['nodes']if n['kind']=='NiagaraNodeOutput'
                for p in n['pins']if p['direction']=='input'and p['type'].get('object')not in(None,'None','/Script/Niagara.NiagaraParameterMap')]
            module=any(n['kind']=='NiagaraNodeParameterMapSet'for n in graph['nodes'])
            if not outputs and not module:
                rejected.append(dict(version=graph['selected_version'],stage='SOURCE_OUTPUT',reason='TEST_VALUE_OR_MAP_OUTPUT_UNAVAILABLE'));continue
            for backend in ('GPUComputeSim','CPUSim'):
                context=dict(usage='ENiagaraScriptUsage::ParticleUpdateScript',sim_target='ENiagaraSimTarget::'+backend,
                    local_space=False,determinism=True)
                if module:
                    requested=sorted({p['name']for n in graph['nodes']if n['kind']=='NiagaraNodeParameterMapSet'
                        for p in n['pins']if p['direction']=='input'and p['type'].get('object')not in(None,'None','/Script/Niagara.NiagaraParameterMap')
                        and p['type'].get('subcategory')!='DynamicAddPin'})
                else:requested=outputs
                for output in requested:
                    item=dict(version=graph['selected_version'],backend=backend,output=output)
                    try:
                        if module:
                            result=compile_source_module_outputs(graph,[output],function_graphs=library,compiler_context=context,
                                enum_root=enum_root,external_bindings=state,numeric_type=dict(kind='float',width=1))
                            lower=result['outputs'].get(output)
                            if lower is None:raise ValueError('SOURCE_MODULE_OUTPUT_REJECTED:'+json.dumps(result.get('boundaries',[]))[:1600])
                        else:
                            lower=compile_pure_stage_function(graph,function_graphs=library,compiler_context=context,enum_root=enum_root,
                                numeric_type=dict(kind='float',width=1),output_name=output,external_bindings=state)
                        item['operations']=sorted({node['op']for node in lower['function']['instructions']})
                        item['shader_sha256']=compile_lowered(lower);item['status']='NATIVE_COLD_ADMITTED_NOT_RUNTIME'
                    except (ValueError,KeyError,OSError)as error:
                        item.update(status='REJECTED',reason=str(error)[:1800]);rejected.append(item)
                    observations.append(item)
        self._vfx_observations=observations
        if rejected:raise RequiredProfileRejected('SOURCE_TO_CURRENT_NATIVE_ADMISSION_REJECTED',
            dict(group=group,member=member,source=path,controlled_context='ParticleUpdate/local=false/determinism=true/Float1;not source defaults',
                observations=observations,rejections=rejected,whole_group_credit=0))
        self.assertTrue(observations,'NO_OUTPUT_WAS_TESTED')


DI_CALLS={
    'VFX_AUDIO_INPUT':'UNiagaraDataInterfaceAudioOscilloscope::GetAudioBufferNumChannels',
    'VFX_LANDSCAPE_INPUTS':'UNiagaraDataInterfaceLandscape::GetHeight',
    'VFX_NEIGHBOR_GRID':'UNiagaraDataInterfaceNeighborGrid3D::MaxNeighborsPerCell',
    'VFX_OCCLUSION_QUERIES':'UNiagaraDataInterfaceOcclusion::QueryOcclusionFactorWithCircleGPU',
    'VFX_PHYSICS_INPUTS':'UNiagaraDataInterfacePhysicsAsset::GetNumBoxes',
    'VFX_RENDER_TARGET_FIELDS':'UNiagaraDataInterfaceIntRenderTarget2D::GetValue'}


def variable_type(expression,owner):
    kinds={'Float':'/Script/Niagara.NiagaraFloat','Int':'/Script/Niagara.NiagaraInt32',
        'Bool':'/Script/Niagara.NiagaraBool','Position':'/Script/Niagara.NiagaraPosition',
        'Vec2':'/Script/CoreUObject.Vector2f','Vec3':'/Script/CoreUObject.Vector3f',
        'Vec4':'/Script/CoreUObject.Vector4f'}
    for key,value in kinds.items():
        if 'Get'+key+'Def()'in expression:return value
    if 'GetClass()'in expression:return '/Script/Niagara.'+owner.removeprefix('U')
    raise ValueError('TEST_NATIVE_REGISTRATION_TYPE_UNAVAILABLE:'+expression)


def controlled_call_graph(record,pins):
    """Controlled caller of a real registered API,NOT an original asset graph."""
    from ueassettool.module_graph import compile_graph_contract
    identity='/Game/CORE111_TEST/'+record['resolved_name']+'.'+record['resolved_name']
    source=identity+'.NiagaraScriptSource_0';nodes=[];edges=[]
    def pin_value(id,name,direction,kind):
        return dict(reference=dict(pin_id=id),name=name,direction=direction,
            type=dict(subcategory_object=kind))
    call_pins=[];inputs=[];outputs=[]
    for i,(direction,name,kind)in enumerate(pins):
        id='call-pin-'+str(i);call_pins.append(pin_value(id,name,direction,kind))
        if direction=='input':
            index=i+2;out_id='formal-'+str(i)
            nodes.append(dict(export_index=index,**{'class':'NiagaraNodeInput'},
                properties={'Input':{'name':name},'Usage':'ENiagaraInputNodeUsage::Parameter'},
                pins=[pin_value(out_id,name,'output',kind)]))
            edges.append(dict(from_node=1,from_pin_id=id,to_node=index,to_pin_id=out_id,target_resolved=True))
            inputs.append((name,kind))
        else:outputs.append((id,name,kind))
    name=record['resolved_name']
    signature=dict(properties=[dict(name=k,value=v,decode_status='decoded')for k,v in
        [('Name',name),('OwnerName',record['owner'].removeprefix('U')),('bMemberFunction',True),('bRequiresContext',False)]])
    nodes.append(dict(export_index=1,**{'class':'NiagaraNodeFunctionCall'},
        properties=dict(Signature=signature),pins=call_pins))
    id,name,kind=outputs[0]
    nodes.append(dict(export_index=1000,**{'class':'NiagaraNodeOutput'},properties={},
        pins=[pin_value('return',name,'input',kind)]))
    edges.append(dict(from_node=1000,from_pin_id='return',to_node=1,to_pin_id=id,target_resolved=True))
    raw=dict(status='VERIFIED',scripts=[dict(object=identity,exposed_version='CONTROLLED_TEST',
        versions=[dict(version=dict(guid='CONTROLLED_TEST'),source=dict(object=source))])],
        graph=dict(status='VERIFIED',graphs=[dict(graph=source+'.NiagaraGraph_0',nodes=nodes,edges=edges)]))
    return compile_graph_contract(raw,identity,'CONTROLLED_TEST')


class InterfaceProfileTests(unittest.TestCase):
    def exercise_interface(self,group,key):
        from ueassettool.module_graph import compile_pure_stage_function
        _,callables,_,_=tables();record=callables[key]
        source=UE/'Engine/Plugins/FX/Niagara/Source'/record['path'];pin(source)
        raw=source.read_bytes()
        blob=hashlib.sha1(b'blob '+str(len(raw)).encode()+b'\0'+raw).hexdigest()
        self.assertEqual(blob,record['git_blob'],'PINNED_NATIVE_REGISTRATION_CHANGED')
        text=raw.decode();match=re.search(r'\b\w+\.Name\s*=\s*'+re.escape(record['name_expression'])+r'\s*;',text)
        self.assertIsNotNone(match,'NATIVE_REGISTRATION_ASSIGNMENT_UNAVAILABLE')
        end=text.find('\n\t}',match.end());block=text[match.start():end if end>=0 else len(text)]
        pins=[]
        if group=='VFX_OCCLUSION_QUERIES':
            # GetFunctions73-95:the existing old inventory missed AddInput/
            # AddOutput syntax. Reviewed source,not guessed empty signature.
            pins=[('input','Occlusion interface','/Script/Niagara.NiagaraDataInterfaceOcclusion'),
                ('input','Sample Center World Position','/Script/Niagara.NiagaraPosition'),
                ('input','Sample Window Diameter World','/Script/Niagara.NiagaraFloat'),
                ('input','Samples per ring','/Script/Niagara.NiagaraFloat'),
                ('input','Number of sample rings','/Script/Niagara.NiagaraFloat'),
                ('output','Visibility Fraction','/Script/Niagara.NiagaraFloat'),
                ('output','Sample Fraction','/Script/Niagara.NiagaraFloat')]
        else:
            for p in record['pins']:
                expression=p['source_expression'];names=re.findall(r'TEXT\("([^"]+)"\)',expression)
                self.assertEqual(len(names),1,'NATIVE_PIN_NAME_UNAVAILABLE')
                self.assertIn(expression,block,'NATIVE_PIN_EXPRESSION_DRIFT')
                pins.append(('input'if p['direction']=='Inputs'else'output',names[0],variable_type(expression,record['owner'])))
        for _,name,_ in pins:self.assertIn('TEXT("'+name+'")',block)
        self.assertTrue(any(p[0]=='input'for p in pins)and any(p[0]=='output'for p in pins))
        graph=controlled_call_graph(record,pins)
        try:
            lower=compile_pure_stage_function(graph,compiler_context=dict(
                usage='ENiagaraScriptUsage::ParticleUpdateScript',sim_target='ENiagaraSimTarget::GPUComputeSim'))
            compile_lowered(lower)
        except ValueError as error:
            raise RequiredProfileRejected('SOURCE_DI_CALL_ADMISSION_REJECTED:'+str(error),
                dict(group=group,member=key,fixture='CONTROLLED_CALLER_FROM_PINNED_NATIVE_REGISTRATION_NOT_ORIGINAL_ASSET',
                    source=str(source),git_blob=blob,pins=pins,stage='SOURCE_CALL_BINDING',
                    expected='registered member call admitted with typed interface provider',actual=str(error),
                    limitation='Does not prove underlying math/storage absent or DI runtime parity. No fallback value substituted.'))


class AdditionalRendererProfileTests(unittest.TestCase):
    def test_controlled_caller_fixture_reaches_current_native_compiler(self):
        from ueassettool.module_graph import compile_pure_stage_function
        graph=controlled_call_graph(dict(resolved_name='NumericControl',owner='ControlledFixture'),[
            ('input','A','/Script/Niagara.NiagaraFloat'),('input','B','/Script/Niagara.NiagaraFloat'),
            ('output','Result','/Script/Niagara.NiagaraFloat')])
        node=next(n for n in graph['nodes']if n['kind']=='NiagaraNodeFunctionCall')
        node.update(kind='NiagaraNodeOp',op='Numeric::Add')
        lower=compile_pure_stage_function(graph)
        self.assertEqual(len(lower['bindings']),2)
        self.assertTrue(compile_lowered(lower))

    def test_mesh_flipbook_properties_survive_real_source_decoder(self):
        from tools.ue_asset_tool.scripts.summarize_niagara_contract import renderer_summary
        values=dict(bEnableMeshFlipbook=True,FirstFlipbookFrame={'object':'/Game/Test/Frame00.Frame00'},
            FlipbookSuffixFormat='{frame}',FlipbookSuffixNumDigits=2,NumFlipbookFrames=3)
        row=renderer_summary(dict(**{'class':'NiagaraMeshRendererProperties'},object='controlled.Mesh',truth_status='VERIFIED',
            properties=[dict(name=k,value=v)for k,v in values.items()]))
        self.assertEqual(row['mesh_serialized_bindings'],values)
        row['mesh_serialized_bindings']['FirstFlipbookFrame']['object']='changed'
        self.assertEqual(values['FirstFlipbookFrame']['object'],'/Game/Test/Frame00.Frame00')
        self._vfx_observations=[dict(stage='SOURCE_PROPERTY_TRANSPORT',physical_execution='UNAVAILABLE',
            scope='All five mesh flipbook source property identities preserved;frame-selection runtime not proven')]


AdditionalRendererProfileTests.test_mesh_flipbook_properties_survive_real_source_decoder._vfx_group='VFX_MESH_FLIPBOOK'
AdditionalRendererProfileTests.test_controlled_caller_fixture_reaches_current_native_compiler._vfx_group='VFX_GRAPH_PROGRAMMING'


for _group,_key in DI_CALLS.items():
    def _case(self,group=_group,key=_key):self.exercise_interface(group,key)
    _case._vfx_group=_group;_case._vfx_member=_key
    setattr(InterfaceProfileTests,'test_'+_group,_case)


def _members():
    _,groups=analysis.core.read()
    for group in groups:
        if group['id']not in CONTENT_GROUPS:continue
        for member in group['variants']:
            if member['kind']=='CONTENT_FUNCTION':
                yield group['id'],member['identity'],member['source_variants'][0]['path'],member['candidate_id']


for _group,_member,_path,_candidate in _members():
    def _case(self,group=_group,member=_member,path=_path):self.exercise_member(group,member,path)
    _case._vfx_group=_group;_case._vfx_member=_member
    setattr(SourceContentProfileTests,'test_'+_group+'_'+_candidate,_case)
