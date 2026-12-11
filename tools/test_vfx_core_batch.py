"""Cross-owner C4 bridge delivery;one shared packet,not per-capability missions."""
import copy,hashlib,json,subprocess,sys,tempfile,shutil
from pathlib import Path
import test_vfx_stage_native_compiler as native
from test_vfx_programme import fixture,instruction
from ueassettool.module_graph import compile_pure_stage_function,attach_source_stage_function,source_owner_frame_bindings,compile_source_module_outputs,attach_source_module_outputs
ROOT,LAB=native.ROOT,native.LAB
native.FOLDER=ROOT/'_work/vfx_stage_compiler_native_22';native.EXECUTABLE=native.FOLDER/'solum-vfx-stage-compiler'
CORE=LAB/'target_integration/core_global_bridge_java_03'
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def typed_source():
    source=fixture();source['position_frame']=dict(domain='UE_NIAGARA_SIMULATION_CM_ZUP',system_world_origin=[1099511627776,0,0])
    source['frame_inputs']={
        'aMin':dict(kind='int',width=1,units='INTEGER',keys=['Test.Int.Min']),
        'bMax':dict(kind='int',width=1,units='INTEGER',keys=['Test.Int.Max']),
        'cPayload':dict(kind='int',width=1,units='INTEGER',keys=['Test.Int.Payload']),
        'dTrue':dict(kind='bool',width=1,units='BOOLEAN',keys=['Test.Bool.True']),
        'eFalse':dict(kind='bool',width=1,units='BOOLEAN',keys=['Test.Bool.False']),
        'fPosition':source_owner_frame_bindings()['Engine.Owner.Position']}
    for name,spec in source['frame_inputs'].items():
        field='User.'+name;source['attributes'][field]=dict(kind=spec['kind'],width=spec['width'],initial=[False if spec['kind']=='bool'else 0]*spec['width'])
        for stage in source['stages'].values():
            stage['fields'][field]=len(stage['instructions']);stage['instructions'].append(instruction('FRAME_INPUT',spec['kind'],spec['width'],source_field=name))
    return source
def check_cold():
    native.identity();results=[];source=typed_source()
    def check(name,call,reason=None):
        try:
            call()
            if reason:raise AssertionError('EXPECTED_REJECT_NOT_SEEN')
            results.append(dict(name=name,status='PASS'))
        except Exception as error:
            if reason and reason in str(error):results.append(dict(name=name,status='EXPECTED_REJECT',reason=reason))
            else:results.append(dict(name=name,status='FAILED',reason=str(error)[-500:]))
    check('typed_native_compile',lambda:native.run(source,spirv=True))
    for name,change,reason in[
        ('int_vector',lambda s:s['frame_inputs']['aMin'].update(width=2,keys=['Test.Int.Min','Test.Int.Max']),'AUTHORED_FRAME_INPUT_TYPE_REQUIRED'),
        ('bool_units',lambda s:s['frame_inputs']['dTrue'].update(units='SCALAR'),'AUTHORED_FRAME_INPUT_UNITS'),
        ('missing_position_frame',lambda s:s.pop('position_frame'),'AUTHORED_FRAME_INPUT_UNITS'),
        ('nominal_wrong_domain',lambda s:s['position_frame'].update(domain='SOLUM_SIMULATION_METRES_YUP'),'AUTHORED_FRAME_INPUT_UNITS')]:
        bad=copy.deepcopy(source);change(bad);check(name,lambda b=bad:native.run(b,spirv=True),reason)
    p=native.SourceCompositionTests.pin;e=native.SourceCompositionTests.edge;g=native.SourceCompositionTests.graph
    graph=g('/CONTROL/OwnerInput.OwnerInput',[
        dict(id=0,kind='NiagaraNodeParameterMapGet',pins=[p('Engine.Owner.Position','output','/Script/Niagara.NiagaraPosition')]),
        dict(id=1,kind='NiagaraNodeOutput',pins=[p('Result','input','/Script/Niagara.NiagaraPosition')])],
        [e(0,'Engine.Owner.Position',1,'Result')])
    lower=compile_pure_stage_function(graph,external_bindings=source_owner_frame_bindings())
    check('external_missing_contract',lambda:compile_pure_stage_function(graph),'PURE_STAGE_NONMODULE_CURRENT_INPUT')
    document=fixture();document['position_frame']=source['position_frame'];document['attributes']['User.result']=dict(kind='position',width=3,initial=[0,0,0])
    attach_source_stage_function(document,lower,'User.result');check('connected_source_frame_native',lambda:native.run(document,spirv=True))
    malformed=copy.deepcopy(document);saved=copy.deepcopy(malformed)
    check('atomic_reject_already_written',lambda:attach_source_stage_function(malformed,lower,'User.result'),'SOURCE_STAGE_OUTPUT_ALREADY_WRITTEN')
    check('failed_attach_preserves_document',lambda:None if malformed==saved else (_ for _ in()).throw(AssertionError('PARTIAL_DOCUMENT_MUTATION')))
    # Every independent result is retained even when a sibling rejects.
    out=LAB/'evidence/core_c4_global_bridge_cold_01.json'
    result=dict(status='CORE_BRIDGE_COLD_PASS_NOT_GPU'if all(r['status']in('PASS','EXPECTED_REJECT')for r in results)else'CORE_BRIDGE_COLD_HAS_FAILURES',
        results=results,native_sha256=native.identity()['stage_compiler_sha256'],native_module_sha256=sha(native.FOLDER/'libsolum-vfx-stage-compiler.so'),whole_group_credit=0)
    out.write_text(json.dumps(result,indent=2)+'\n')
    folder=ROOT/'_work/vfx_core_bridge_cold_01';folder.mkdir(exist_ok=False)
    (folder/'typed.json').write_text(json.dumps(source,sort_keys=True,separators=(',',':')))
    print(json.dumps(result));return result
def check_jni(revision='01'):
    folder=ROOT/'_work/vfx_core_bridge_cold_01';java=ROOT/'tools/java/com/solum/engine/vfx/SolumVfxCoreBridgeCheck.java'
    classes=folder/('classes'if revision=='01'else'classes_'+revision);classes.mkdir(exist_ok=False)
    commands=[['javac','-J-Xmx128m','-sourcepath','','-cp',str(CORE/'classes.jar'),'-d',str(classes),str(java)],
        ['java','-Xmx128m','-Djava.library.path='+str(native.FOLDER),'-cp',str(classes)+':'+str(CORE/'classes.jar'),
         'com.solum.engine.vfx.SolumVfxCoreBridgeCheck',str(folder/'typed.json'),str(ROOT/'_work/vfx_vertex_fixture_frame_bundle_01'),str(folder/('typed_'+revision+'.bin'))]]
    outputs=[]
    for command in commands:
        result=subprocess.run(command,capture_output=True,text=True,timeout=40);outputs.append(dict(returncode=result.returncode,stdout=result.stdout[-1800:],stderr=result.stderr[-1800:]))
        if result.returncode:break
    receipt=dict(status='CORE_BRIDGE_JNI_PASS_NOT_GPU'if len(outputs)==2 and all(r['returncode']==0 for r in outputs)else'CORE_BRIDGE_JNI_FAILED',commands=commands,results=outputs,
        source_sha256=sha(java),core_sha256=sha(CORE/'classes.jar'),whole_group_credit=0)
    (LAB/'evidence'/('core_c4_global_bridge_jni_'+revision+'.json')).write_text(json.dumps(receipt,indent=2)+'\n');print(json.dumps(receipt))
    if receipt['status']=='CORE_BRIDGE_JNI_FAILED':raise SystemExit(1)
def prepare_main(diagnostic=False,axes=False):
    base=ROOT/'_work/vfx_vertex_fixture_factory_03';stamp=json.loads((base/'manifest.json').read_bytes())
    source=json.loads((base/'source.json').read_bytes());source['id']='core_cross_owner_bridge'
    source['position_frame']=dict(domain='UE_NIAGARA_SIMULATION_CM_ZUP',system_world_origin=[0,0,0])
    compose_modules(source)
    demand=lane_demand_controls()if axes else[]
    for index,case in enumerate(demand):
        source['functions']['lane_demand'+str(index)]=case['lowered']['function']
        for row,values in enumerate(case['rows']):source['attributes']['User.demand'+str(index)+'row'+str(row)]=dict(kind='float',width=4,initial=values)
    frames=typed_source()['frame_inputs'];frames['gMatrix']=source_owner_frame_bindings()['Engine.Owner.SystemLocalToWorld'];source['frame_inputs']=frames
    expected={'aMin':('int',[-2147483648]),'bMax':('int',[2147483647]),'cPayload':('int',[0x7fc01234]),
        'dTrue':('bool',[True]),'eFalse':('bool',[False]),'fPosition':('position',[0,25,0])}
    if axes:
        for key,axis,answer in(('hXAxis','X',[1,0,0]),('iYAxis','Y',[0,1,0]),('jZAxis','Z',[0,0,1])):
            frames[key]=source_owner_frame_bindings()['Engine.Owner.System'+axis+'Axis'];expected[key]=('float',answer)
    for phase in('INITIALIZE','UPDATE'):
        stage=source['stages'].setdefault(phase,dict(instructions=[],fields={}));code=stage['instructions'];checks=[]
        def add(v):index=len(code);code.append(v);return index
        for key,(kind,values)in expected.items():
            actual=add(instruction('FRAME_INPUT',kind,len(values),source_field=key));value=add(instruction('CONST',kind,len(values),values=values))
            checks.append(add(instruction('CMP_EQ'if kind in('int','bool')else'Numeric::CmpEQ','bool',args=[actual,value])))
        matrix=add(instruction('FRAME_INPUT','matrix',4,source_field='gMatrix'))
        row=add(instruction('Matrix::Row3','float',4,args=[matrix]));value=add(instruction('CONST','float',4,values=[0,25,0,1]))
        checks.append(add(instruction('Numeric::CmpEQ','bool',args=[row,value])))
        for index,case in enumerate(demand):
            args=[add(instruction('CURRENT_PARTICLE_FIELD','float',4,source_field='User.demand'+str(index)+'row'+str(row)))for row in range(3)]
            actual=add(instruction('CALL','float',4,args=args,function='lane_demand'+str(index)))
            answer=add(instruction('CONST','float',4,values=case['expected']))
            checks.append(add(instruction('Numeric::CmpEQ','bool',args=[actual,answer])))
        gate=add(instruction('Boolean::LogicAnd','bool',args=checks))
        for name,answer in(('User.A',6),('User.B',9)):
            actual=add(instruction('CURRENT_PARTICLE_FIELD',source_field=name));reference=add(instruction('CONST',values=[answer]))
            if phase=='UPDATE':
                match=add(instruction('Numeric::CmpEQ','bool',args=[actual,reference]));gate=add(instruction('Boolean::LogicAnd','bool',args=[gate,match]))
        old=stage['fields'].get('Particles.Position')
        current=add(instruction('CURRENT_PARTICLE_FIELD','float',3,source_field='Particles.Position'))
        if old is None:old=current
        stage['fields']['Particles.Position']=add(instruction('SELECT','float',3,args=[gate,old,current]))
    extra={'UV1':('Port.Uv1',2,[.125,.25]),'TANGENTS':('Port.Tangent',4,[0,0,0,1])}
    extra.update({'CUSTOM'+str(i):('Port.Custom'+str(i),4,[.25,.5,.75,1])for i in range(8)})
    for semantic,(name,width,values)in extra.items():
        source['attributes'][name]=dict(kind='float',width=width,initial=values);source['ports']['outputs'][semantic]=name
        stage=source['stages']['OUTPUT'];stage['fields'][name]=len(stage['instructions']);stage['instructions'].append(instruction('CONST','float',width,values=values))
    for i in range(256-len(source['attributes'])):source['attributes']['A.Pad'+str(i).zfill(3)]=dict(kind='float',width=1,initial=[0])
    if len(source['ports']['outputs'])!=13 or len(source['attributes'])!=256:raise ValueError('GLOBAL_BRIDGE_13_PORTS_256_FIELDS')
    out=ROOT/('_work/vfx_vertex_fixture_core_bridge_axes_01'if axes else'_work/vfx_vertex_fixture_core_bridge_diag_01'if diagnostic else'_work/vfx_vertex_fixture_core_bridge_02');reused=out.exists()
    raw=json.dumps(source,sort_keys=True,separators=(',',':'))
    if reused:
        if(out/'source.json').read_text()!=raw or(out/'programme.bin').read_bytes()!=(out/'fresh.bin').read_bytes():raise ValueError('BRIDGE_RESUME_SOURCE_OR_PACKET_DRIFT')
    else:
        out.mkdir(exist_ok=False);(out/'source.json').write_text(raw)
    helper=ROOT/'tools/java/com/solum/engine/vfx/SolumVfxNativeStageCompilerCheck.java'
    with tempfile.TemporaryDirectory(prefix='solum-core-bridge-')as temp:
        r=subprocess.run(['javac','-J-Xmx128m','-sourcepath','','-cp',str(CORE/'classes.jar'),'-d',temp,str(helper)],capture_output=True,text=True,timeout=30)
        if r.returncode:raise ValueError(r.stderr[-1000:])
        for leaf in(()if reused else('programme.bin','fresh.bin')):
            r=subprocess.run(['java','-Xmx128m','-Djava.library.path='+str(native.FOLDER),'-cp',temp+':'+str(CORE/'classes.jar'),
                'com.solum.engine.vfx.SolumVfxNativeStageCompilerCheck',str(out/'source.json'),str(out/leaf),'--emit'],capture_output=True,text=True,timeout=30)
            if r.returncode:raise ValueError(r.stderr[-1200:])
    if(out/'programme.bin').read_bytes()!=(out/'fresh.bin').read_bytes():raise ValueError('BRIDGE_RECOOK_MISMATCH')
    shutil.copyfile(base/'mesh.bin',out/'mesh.bin')
    # Authored ports already contain source UVs. Match the existing imported
    # material owner: Filament defaults flipUV=true, which would flip again.
    material='''material {name: CoreBridgeAllAttributes,shadingModel:unlit,blending:opaque,culling:none,flipUV:false,
        requires:[uv0,uv1,color,tangents,custom0,custom1,custom2,custom3,custom4,custom5,custom6,custom7]}
        vertex {void materialVertex(inout MaterialVertexInputs material){bool channelsValid=true;
    '''
    for i in range(8):material+='channelsValid=channelsValid&&all(lessThanEqual(abs(getCustom'+str(i)+'()-vec4(.25,.5,.75,1.)),vec4(.001)));\n'
    material+='if(!channelsValid)material.worldPosition.xyz=vec3(10000.);}}\n'
    material+='fragment {void material(inout MaterialInputs material){prepareMaterial(material);if(any(greaterThan(abs(getUV1()-vec2(.125,.25)),vec2(.001))))discard;'
    material+='if(abs(abs(getWorldNormalVector().z)-1.)>.001)discard;material.baseColor=getColor()*vec4(.5+.5*getUV0().x,.5+.5*getUV0().y,1.,1.);}}'
    if diagnostic:
        # Observe every channel without hiding the geometry on the first fault.
        # This is diagnostic-only; it never substitutes for the strict material.
        material='material {name:CoreBridgeChannelDiagnostic,shadingModel:unlit,blending:opaque,culling:none,flipUV:false,requires:[uv0,uv1,color,tangents,custom0,custom1,custom2,custom3,custom4,custom5,custom6,custom7],variables:[channelFault]}\n'
        material+='vertex {void materialVertex(inout MaterialVertexInputs material){float mask=0.;'
        for i in range(8):
            material+='if(any(greaterThan(abs(getCustom'+str(i)+'()-vec4(.25,.5,.75,1.)),vec4(.001))))mask+='+str(float(1<<i))+';'
        material+='material.channelFault=vec4(mask/255.,0.,0.,0.);}}\n'
        material+='fragment {void material(inout MaterialInputs material){prepareMaterial(material);float uv=any(greaterThan(abs(getUV1()-vec2(.125,.25)),vec2(.001)))?1.:.1;material.baseColor=vec4(variable_channelFault.x,uv,.25+.75*abs(getWorldNormalVector().z),1.);}}'
    if(out/'factory.mat').exists()and(out/'factory.mat').read_text()!=material:
        previous=(out/'factory.mat').read_bytes();(out/('failed_material_'+hashlib.sha256(previous).hexdigest()[:12]+'.txt')).write_bytes(previous)
    (out/'factory.mat').write_text(material)
    matc=ROOT/'_work/toolchains/filament_1_71_4_arm/filament/bin/matc'
    r=subprocess.run([str(matc),'-p','mobile','-a','vulkan','-S','-o',str(out/'factory.filamat'),str(out/'factory.mat')],capture_output=True,text=True,timeout=30)
    if r.returncode:raise ValueError('BRIDGE_MATERIAL:'+r.stderr[-1500:])
    result=dict(stamp,fields=256,native_frame_inputs=True,core_bridge_inputs=True,frame_input_cases=len(expected)+1,ordered_module_values={'User.A':6,'User.B':9},
        all_vertex_semantics=sorted(source['ports']['outputs']),diagnostic_channels=diagnostic,lane_demand_cases=len(demand),scope='Typed ABI04+owner inputs+all13high-index ports+material consumes every UV/custom/tangent/color channel;NOT_YET_EXECUTED',
        files={name:sha(out/name)for name in stamp['files']})
    (out/'manifest.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(dict(status='CORE_BRIDGE_MAIN_PREPARED_NOT_GPU',output=str(out))))
    if axes:
        jni=json.loads((LAB/'evidence/core_c4_global_bridge_jni_03.json').read_bytes());assert jni['status']=='CORE_BRIDGE_JNI_PASS_NOT_GPU'
        negatives=json.loads((LAB/'evidence/core_c4_simulation_assignment_exact_rejects_01.json').read_bytes())['results']
        proof=dict(schema='solum.vfx.scoped-native-proof/v1',profile='CORE_BRIDGE_CHANNEL_INPUTS',status='SCOPED_NATIVE_COLD_PASS_NOT_GPU',
            native_sha256=native.identity()['stage_compiler_sha256'],native_module_sha256=sha(native.FOLDER/'libsolum-vfx-stage-compiler.so'),
            main=str(out),source_sha256=sha(out/'source.json'),controlled_cases=result['frame_input_cases'],negative_controls=negatives,whole_group_credit=0)
        (LAB/'evidence/core_c4_owner_axes_bridge_cold_01.json').write_text(json.dumps(proof,indent=2)+'\n')
def lane_demand_controls():
    p=native.SourceCompositionTests.pin;e=native.SourceCompositionTests.edge
    v='/Script/CoreUObject.Vector4f';m='/Script/Niagara.NiagaraMatrix'
    nodes=[dict(id=i,kind='NiagaraNodeInput',source_properties={'Input':{'name':'Row'+str(i)}},pins=[p('Value','output',v)])for i in range(3)]
    nodes.extend([
        dict(id=3,kind='NiagaraNodeOp',op='PACK',pins=[p('Row'+str(i),'input',v)for i in range(4)]+[p('Matrix','output',m)]),
        dict(id=4,kind='NiagaraNodeFunctionCall',signature=dict(name='FastMatrixToQuaternion'),source_properties={'Signature':{'properties':[
            dict(name='Name',value='FastMatrixToQuaternion',decode_status='decoded'),dict(name='OwnerName',value='FastPathLibrary',decode_status='decoded')]}},
            pins=[p('Mat','input',m),p('Quat','output','/Script/CoreUObject.Quat4f')]),
        dict(id=5,kind='NiagaraNodeOutput',pins=[p('Result','input','/Script/CoreUObject.Quat4f')])])
    edges=[e(i,'Value',3,'Row'+str(i))for i in range(3)]+[e(3,'Matrix',4,'Mat'),e(4,'Quat',5,'Result')]
    graph=native.SourceCompositionTests.graph('/CONTROL/MatrixLaneDemand.MatrixLaneDemand',nodes,edges)
    context=dict(usage='ENiagaraScriptUsage::ParticleUpdateScript',sim_target='ENiagaraSimTarget::GPUComputeSim')
    lowered=compile_pure_stage_function(graph,compiler_context=context)
    if any(n['op']=='UNAVAILABLE_SOURCE_INPUT'for n in lowered['function']['instructions']):raise ValueError('POISON_ESCAPED_NATIVE_SOURCE')
    negatives=[]
    full=copy.deepcopy(graph);full['nodes'][-1]['pins']=[p('Result','input',m)]
    full['edges'][-1]=e(3,'Matrix',5,'Result')
    live=copy.deepcopy(graph);live['edges']=[edge for edge in live['edges']if not(edge['target_node']==3 and edge['target_pin']=='Row0')]
    for name,bad,reason in(('full_matrix_requires_row3',full,'MODULE_EVAL_INPUT_VALUE_MISSING:Row3'),('rotation_requires_row0',live,'MODULE_EVAL_INPUT_VALUE_MISSING:Row0')):
        try:compile_pure_stage_function(bad,compiler_context=context)
        except ValueError as error:
            if str(error)!=reason:raise
            negatives.append(dict(name=name,status='EXPECTED_REJECT',reason=reason))
        else:raise ValueError('LIVE_MATRIX_ROW_GUESSED:'+name)
    receipt=LAB/'evidence/core_c4_lane_demand_cold_controls_01.json'
    if receipt.exists():raise ValueError('DEMAND_CONTROL_ALREADY_EXISTS')
    receipt.write_text(json.dumps(dict(status='COLD_DEMAND_CONTROLS_PASS_NOT_GPU',negative_controls=negatives,source_function=lowered,whole_group_credit=0),indent=2)+'\n')
    return[dict(lowered=lowered,rows=[[1,0,0,0],[0,1,0,0],[0,0,1,0]],expected=[0,0,0,1]),
        dict(lowered=lowered,rows=[[-1,0,0,0],[0,-1,0,0],[0,0,1,0]],expected=[0,0,1,0])]
def compose_modules(source):
    p=native.SourceCompositionTests.pin;e=native.SourceCompositionTests.edge;g=native.SourceCompositionTests.graph
    map_type='/Script/Niagara.NiagaraParameterMap'
    nodes=[dict(id=0,kind='NiagaraNodeInput',source_properties={'Input':{'name':'InputMap'}},pins=[p('Map','output',map_type)]),
        dict(id=1,kind='NiagaraNodeParameterMapGet',pins=[p('Source','input',map_type),p('User.A','output'),p('User.B','output')]),
        dict(id=2,kind='NiagaraNodeOp',op='Numeric::Mul',pins=[p('A','input'),p('Two','input',literal='2.0'),p('Value','output')]),
        dict(id=3,kind='NiagaraNodeOp',op='Numeric::Add',pins=[p('A','input'),p('B','input'),p('Value','output')]),
        dict(id=4,kind='NiagaraNodeParameterMapSet',pins=[p('Source','input',map_type),p('User.A','input'),p('User.B','input'),p('Dest','output',map_type)]),
        dict(id=5,kind='NiagaraNodeOutput',pins=[p('OutputMap','input',map_type)])]
    edges=[e(0,'Map',1,'Source'),e(0,'Map',4,'Source'),e(1,'User.A',2,'A'),e(1,'User.A',3,'A'),e(1,'User.B',3,'B'),
        e(2,'Value',4,'User.A'),e(3,'Value',4,'User.B'),e(4,'Dest',5,'OutputMap')]
    graph=g('/CONTROL/TwoFieldModule.TwoFieldModule',nodes,edges)
    state={name:dict(kind='float',width=1,field=name)for name in('User.A','User.B')}
    for name,value in(('User.A',3),('User.B',0)):source['attributes'][name]=dict(kind='float',width=1,initial=[value])
    module=compile_source_module_outputs(graph,['User.A','User.B'],external_bindings=state)
    attach_source_module_outputs(source,module,{'User.A':'User.A','User.B':'User.B'},phases=('INITIALIZE',))
    second=copy.deepcopy(graph);second['source_identity']='/CONTROL/FollowingModule.FollowingModule'
    next(n for n in second['nodes']if n['id']==4)['pins']=[p for p in next(n for n in second['nodes']if n['id']==4)['pins']if p['id']!='User.A']
    second['edges']=[edge for edge in second['edges']if not(edge['target_node']==4 and edge['target_pin']=='User.A')]
    module=compile_source_module_outputs(second,['User.B'],external_bindings=state)
    attach_source_module_outputs(source,module,{'User.B':'User.B'},phases=('INITIALIZE',))
def prepare_assignment():
    """One connected legacy-default packet;not global Position aliasing."""
    p=native.SourceCompositionTests.pin;e=native.SourceCompositionTests.edge
    g=native.SourceCompositionTests.graph('/CONTROL/LinkedSimulationPosition.LinkedSimulationPosition',[
        dict(id=0,kind='NiagaraNodeInput',source_properties={'Input':{'name':'Value'}},pins=[p('Value','output','/Script/Niagara.NiagaraPosition')]),
        dict(id=1,kind='NiagaraNodeParameterMapGet',default_pin_bindings={'Value':'Default'},pins=[dict(p('Value','output','/Script/CoreUObject.Vector3f'),name='Module.Value'),p('Default','input','/Script/CoreUObject.Vector3f',literal='0,0,0')]),
        dict(id=2,kind='NiagaraNodeOutput',pins=[p('Result','input','/Script/CoreUObject.Vector3f')])],
        [e(0,'Value',1,'Default'),e(1,'Value',2,'Result')])
    lowered=compile_pure_stage_function(g)
    source=fixture();source['position_frame']=dict(domain='UE_NIAGARA_SIMULATION_CM_ZUP',system_world_origin=[1e12,-1e12,1e12])
    source['functions']['legacy_default']=lowered['function'];expected={}
    for i,values in enumerate(([1,2,3],[-32,.5,1024],[0,0,0])):
        field='User.input'+str(i);out='User.assigned'+str(i)
        source['attributes'][field]=dict(kind='position',width=3,initial=values)
        source['attributes'][out]=dict(kind='float',width=3,initial=[0,0,0]);expected[out]=values
        for stage in source['stages'].values():
            code=stage['instructions'];arg=len(code);code.append(instruction('CURRENT_PARTICLE_FIELD','position',3,source_field=field))
            stage['fields'][out]=len(code);code.append(instruction('CALL','float',3,args=[arg],function='legacy_default'))
    negatives=[]
    for label,change in [('float_operand',lambda s:s['functions']['legacy_default']['parameters'][0].update(kind='float')),
                         ('float2_result',lambda s:next(n for n in s['functions']['legacy_default']['instructions']if n['op']=='Position::ToSimulationVector').update(width=2)),
                         ('missing_frame',lambda s:s.pop('position_frame'))]:
        bad=copy.deepcopy(source);change(bad)
        try:native.run(bad,spirv=True)
        except ValueError as error:negatives.append(dict(label=label,status='EXPECTED_REJECT',reason=str(error)[-400:]))
        else:raise ValueError('SIMULATION_ASSIGNMENT_BAD_TYPE_ACCEPTED:'+label)
    native.run(source,spirv=True)
    folder=ROOT/'_work/vfx_vertex_fixture_simulation_assignment_01'
    pack=dict(family='UE51_LINKED_DEFAULT_SIMULATION_ASSIGNMENT',source=source,expected=expected)
    native.prepare_added_input_main(folder,controlled_fixture=pack,core_jar=CORE/'classes.jar')
    receipt=dict(schema='solum.vfx.scoped-native-proof/v1',status='SCOPED_NATIVE_COLD_PASS_NOT_GPU',
        native_sha256=native.identity()['stage_compiler_sha256'],native_module_sha256=sha(native.FOLDER/'libsolum-vfx-stage-compiler.so'),
        main=str(folder),source_sha256=sha(folder/'source.json'),controlled_cases=len(expected),negative_controls=negatives,
        scope='Explicit linked-default Position->simulationfloat3,not world position/direction alias;large origin remains unchanged',whole_group_credit=0)
    (LAB/'evidence/core_c4_simulation_assignment_cold_01.json').write_text(json.dumps(receipt,indent=2)+'\n');print(json.dumps(receipt))
def assignment_rejects():
    results=[]
    for kind,width,destination in(('float',3,3),('position',3,2),('matrix',4,3)):
        source=fixture();source['position_frame']=dict(domain='UE_NIAGARA_SIMULATION_CM_ZUP',system_world_origin=[0,0,0])
        source['attributes']['User.bad']=dict(kind='float',width=destination,initial=[0]*destination)
        code=source['stages']['INITIALIZE']['instructions'];arg=len(code)
        code.append(instruction('CONST',kind,width,values=[0]*(16 if kind=='matrix'else width)))
        source['stages']['INITIALIZE']['fields']['User.bad']=len(code)
        code.append(instruction('Position::ToSimulationVector','float',destination,args=[arg]))
        try:native.run(source,spirv=True)
        except ValueError as error:
            if'GPU_POSITION_SIMULATION_VECTOR_ASSIGNMENT_SHAPE'not in str(error):raise
            results.append(dict(operand=[kind,width],destination=destination,status='EXPECTED_REJECT',reason='GPU_POSITION_SIMULATION_VECTOR_ASSIGNMENT_SHAPE'))
        else:raise ValueError('SIMULATION_ASSIGNMENT_NATIVE_SHAPE_ACCEPTED')
    out=LAB/'evidence/core_c4_simulation_assignment_exact_rejects_01.json'
    if out.exists():raise ValueError('ASSIGNMENT_REJECT_RECEIPT_EXISTS')
    out.write_text(json.dumps(dict(status='EXACT_ASSIGNMENT_SHAPE_REJECTS_PASS',results=results,native_sha256=native.identity()['stage_compiler_sha256'],whole_group_credit=0),indent=2)+'\n');print(json.dumps(results))
def module_batch():
    manifest=LAB/'evidence/core_c4_source_composition_cache_02.json';cache=json.loads(manifest.read_bytes());library={};modules=[]
    for record in cache['records'].values():
        for entry in record.get('graphs',[]):
            path=Path(entry['path'])
            if sha(path)!=entry['sha256']:raise ValueError('MODULE_BATCH_CACHED_GRAPH_DRIFT')
            graph=json.loads(path.read_bytes());library[graph['source_identity']+'|'+str(graph['selected_version'])]=graph
            if len(record['graphs'])==1:
                alias=copy.copy(graph);alias['version_mode']='SINGLE_AVAILABLE_VERSION_UNVERIFIED_RUNTIME_SELECTION'
                library[graph['source_identity']+'|None']=alias
            if'/Modules/'in record['path']:modules.append((record,entry,graph))
    results=[]
    kinds={'/Script/Niagara.NiagaraFloat':('float',1),'/Script/Niagara.NiagaraInt32':('int',1),'/Script/Niagara.NiagaraBool':('bool',1),
        '/Script/Niagara.NiagaraPosition':('position',3),'/Script/CoreUObject.Vector3f':('float',3),'/Script/CoreUObject.Vector2f':('float',2),
        '/Script/CoreUObject.Vector4f':('float',4),'/Script/CoreUObject.LinearColor':('float',4)}
    for record,entry,graph in modules:
        declared={};state=source_owner_frame_bindings()
        for node in graph['nodes']:
            if node['kind']not in('NiagaraNodeParameterMapGet','NiagaraNodeParameterMapSet'):continue
            for pin in node['pins']:
                if pin['type'].get('subcategory')=='DynamicAddPin':continue
                t=kinds.get(pin['type'].get('object'));name=pin['name']
                if not t:continue
                if node['kind']=='NiagaraNodeParameterMapSet'and name.startswith(('Output.Module.','Particles.')):declared[name]=t
                if node['kind']=='NiagaraNodeParameterMapGet'and name.startswith('Particles.'):
                    state[name]=dict(kind=t[0],width=t[1],field='State_'+hashlib.sha256(name.encode()).hexdigest()[:12])
        context=dict(usage='ENiagaraScriptUsage::ParticleUpdateScript',sim_target='ENiagaraSimTarget::GPUComputeSim',local_space=False,determinism=True)
        switches={n['switch_parameter']:False for n in graph['nodes']if n['kind']=='NiagaraNodeStaticSwitch'and n.get('switch_parameter')and not n.get('source_properties',{}).get('bSetByCompiler')}
        try:lowered=compile_source_module_outputs(graph,list(declared),function_graphs=library,compiler_context=context,switches=switches,
            enum_root=LAB.parent/'stage2_ue_source/bd14f12b6ec2153ef168a4ae958be8f68d3cd68b/Engine/Plugins/FX/Niagara/Content/Enums',external_bindings=state)
        except Exception as error:
            results.append(dict(path=record['path'],version=graph['selected_version'],status='BOUNDARY',reason=str(error)));continue
        outputs=[]
        for name,lower in lowered['outputs'].items():
            source=fixture();source['position_frame']=dict(domain='UE_NIAGARA_SIMULATION_CM_ZUP',system_world_origin=[0,0,0])
            field='User.result';t=lower['result_type'];source['attributes'][field]=dict(**t,initial=[False if t['kind']=='bool'else 0]*t['width'])
            callers={}
            for b in lower['bindings']:
                if'external'in b or'intrinsic'in b:continue
                target=b.get('state',{}).get('field')or'Input_'+str(b['parameter'])
                source['attributes'][target]=dict(kind=b['kind'],width=b['width'],initial=[True if b['kind']=='bool'else 1]*b['width'])
                if'state'not in b:callers[b['name']]=target
            try:
                attach_source_stage_function(source,lower,field,callers);native.run(source,spirv=True)
                outputs.append(dict(name=name,status='CONNECTED_NATIVE_COLD_NOT_RUNTIME',source_fields=len(source['attributes'])))
            except Exception as error:outputs.append(dict(name=name,status='BOUNDARY',reason=str(error)[-300:]))
        results.append(dict(path=record['path'],version=graph['selected_version'],graph_sha256=entry['sha256'],outputs=outputs,boundaries=lowered['boundaries'],
            caller_profile='EXPLICIT_FALSE_MODULE_SWITCHES/TRUE_DETERMINISM/UNIT_STATE_INPUTS_NOT_SOURCE_DEFAULTS',status='ALL_INDEPENDENT_OUTPUTS_REVIEWED_NOT_MODULE_ACCEPTANCE'))
    receipt=dict(status='MODULE_MAP_BATCH_REVIEWED_NOT_RUNTIME_OR_WHOLE_MODULE_ACCEPTANCE',modules=len(results),results=results,
        scope='All7retained module roots;explicit caller profile.Each requested terminal output routed by actual map path;independent errors collected. No claims about unselected effects or branches.',whole_group_credit=0)
    (LAB/'evidence/core_c4_global_module_map_batch_01.json').write_text(json.dumps(receipt,indent=2)+'\n');print(json.dumps(receipt))
if __name__=='__main__':
    action=sys.argv[1]
    if action=='cold':
        if check_cold()['status']!='CORE_BRIDGE_COLD_PASS_NOT_GPU':raise SystemExit(1)
    elif action=='jni':check_jni()
    elif action=='jni-final':check_jni('02')
    elif action=='jni-axes':check_jni('03')
    elif action=='prepare-main':prepare_main()
    elif action=='prepare-diagnostic':prepare_main(True)
    elif action=='prepare-axes':prepare_main(axes=True)
    elif action=='source-batch':native.review_mass_composition('core_c4_mass_composition_admission_12.json','core_c4_source_composition_cache_02.json',whole_math_contexts=True,owner_bindings=True)
    elif action=='native-batch':native.review_mass_native('core_c4_mass_composition_admission_12.json','core_c4_mass_native_admission_12.json')
    elif action=='source-final':native.review_mass_composition('core_c4_mass_composition_admission_13.json','core_c4_source_composition_cache_02.json',whole_math_contexts=True,owner_bindings=True)
    elif action=='native-final':native.review_mass_native('core_c4_mass_composition_admission_13.json','core_c4_mass_native_admission_13.json',reuse_previous=True,reuse_revision='12',reuse_native_revision='12')
    elif action=='source-wrap':native.review_mass_composition('core_c4_mass_composition_admission_14.json','core_c4_source_composition_cache_02.json',whole_math_contexts=True,owner_bindings=True)
    elif action=='native-wrap':native.review_mass_native('core_c4_mass_composition_admission_14.json','core_c4_mass_native_admission_14.json',reuse_previous=True,reuse_revision='13',reuse_native_revision='13')
    elif action=='source-assignment':native.review_mass_composition('core_c4_mass_composition_admission_15.json','core_c4_source_composition_cache_02.json',whole_math_contexts=True,owner_bindings=True)
    elif action=='native-assignment':native.review_mass_native('core_c4_mass_composition_admission_15.json','core_c4_mass_native_admission_15.json')
    elif action=='prepare-assignment':prepare_assignment()
    elif action=='assignment-rejects':assignment_rejects()
    elif action=='source-demand':native.review_mass_composition('core_c4_mass_composition_admission_16.json','core_c4_source_composition_cache_02.json',whole_math_contexts=True,owner_bindings=True)
    elif action=='native-demand':native.review_mass_native('core_c4_mass_composition_admission_16.json','core_c4_mass_native_admission_16.json',reuse_previous=True,reuse_revision='15',reuse_native_revision='15')
    elif action=='source-axes':native.review_mass_composition('core_c4_mass_composition_admission_17.json','core_c4_source_composition_cache_02.json',whole_math_contexts=True,owner_bindings=True)
    elif action=='native-axes':native.review_mass_native('core_c4_mass_composition_admission_17.json','core_c4_mass_native_admission_17.json',reuse_previous=True,reuse_revision='15',reuse_native_revision='15')
    elif action=='source-effect-guard':native.review_mass_composition('core_c4_mass_composition_admission_18.json','core_c4_source_composition_cache_02.json',whole_math_contexts=True,owner_bindings=True)
    elif action=='native-effect-guard':native.review_mass_native('core_c4_mass_composition_admission_18.json','core_c4_mass_native_admission_18.json',reuse_previous=True,reuse_revision='17',reuse_native_revision='17')
    elif action=='module-batch':module_batch()
    else:raise SystemExit('UNKNOWN_CORE_BRIDGE_ACTION')
