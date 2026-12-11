import json
import copy
import hashlib
import math
from pathlib import Path
import unittest

from ueassettool.module_eval import (
    _literal, _operator, _gpu_random, _gpu_integer_random, _cpu_vector_vm_random, _convert_outputs, bind_callsite_parameters, UnresolvedCallInput,
    module_constant_input, evaluate_graph, evaluate_assignment_call, resolve_callsite_static_switches,
    resolve_compiler_static_switches)
from ueassettool.module_graph import compile_graph_contract
from ueassettool.module_graph import compile_module_source
from ueassettool.module_sources import inventory_module_sources
from ueassettool.contracts import export_niagara_contract
from test_module_graph import graph_fixture


class ModuleEvalTest(unittest.TestCase):
    def test_enum_decode_matches_full_contract_without_graph_or_dependency_scan(self):
        from unittest.mock import patch
        from ueassettool.contracts import export_niagara_enum_contract
        path=Path('/storage/emulated/0/Download/SOLUM_VFX_DONORS/ue51_builtin_selected/Enums/ENiagara_SizeScaleMode.uasset')
        if not path.is_file():self.skipTest('pinned UE5.1 enum unavailable')
        full=export_niagara_contract(path)
        with patch('ueassettool.contracts.BlueprintGraphDecoder',side_effect=AssertionError('enum requested graph scan')), \
             patch('ueassettool.contracts._dependencies',side_effect=AssertionError('enum requested dependency scan')):
            narrow=export_niagara_enum_contract(path)
        self.assertEqual(narrow,{'status':full['status'],'exports':full['exports']})

    def test_radians_to_degrees_source_scalar_float_only(self):
        from ueassettool.birth_program import Builder
        for value in (-math.pi,0.,math.pi/2,math.pi,2*math.pi):
            self.assertEqual(_operator('Numeric::RadiansToDegrees',{'A':value}),180.0/math.pi*value)
            b=Builder('ENiagaraSimTarget::CPUSim')
            self.assertEqual(b.operator('Numeric::RadiansToDegrees',{'A':value}).width,1)
        for value in (1,True,(1.,2.),float('inf'),float('nan')):
            with self.assertRaises(ValueError):_operator('Numeric::RadiansToDegrees',{'A':value})
            with self.assertRaises(ValueError):Builder('ENiagaraSimTarget::CPUSim').operator('Numeric::RadiansToDegrees',{'A':value})

    def test_degree_trig_source_float_widths_and_position_policy(self):
        from ueassettool.module_eval import _validate_numeric_position_contract
        from ueassettool.birth_program import Builder
        for op,fn in (('Numeric::Sine(Degrees)',math.sin),('Numeric::Cosine(Degrees)',math.cos)):
            for value in (-360.,-90.,0.,90.,180.,(0.,90.),(0.,90.,180.),(0.,90.,180.,270.)):
                actual=_operator(op,{'A':value});seq=value if isinstance(value,tuple) else (value,)
                expected=tuple(fn(math.pi/180.0*v) for v in seq)
                self.assertEqual(actual,expected[0] if len(seq)==1 else expected)
                b=Builder('ENiagaraSimTarget::CPUSim');result=b.operator(op,{'A':value})
                self.assertEqual(result.width,len(seq))
                self.assertEqual(b.instructions[result.register]['op'],'SIN' if 'Sine' in op else 'COS')
            for value in (1,True,float('inf'),(),(1.,2),[float('nan')]):
                with self.assertRaises(ValueError):_operator(op,{'A':value})
            with self.assertRaises(ValueError):Builder('ENiagaraSimTarget::CPUSim').operator(op,{'A':True})
            with self.assertRaisesRegex(ValueError,'TRIG_POSITION_CONTRACT_INVALID'):
                _validate_numeric_position_contract(op,['/Script/Niagara.NiagaraPosition'],'/Script/CoreUObject.Vector3f')

    def test_particle_event_gpu_rejects_before_body_but_cpu_context_remains_supported(self):
        graph=self.integer_select_fixture()
        for context in (
            dict(usage='ENiagaraScriptUsage::ParticleEventScript',sim_target='ENiagaraSimTarget::CPUSim'),
            dict(usage='ENiagaraScriptUsage::ParticleUpdateScript',sim_target='ENiagaraSimTarget::GPUComputeSim')):
            result=evaluate_graph(graph,{'Selector':1},compiler_context=context)
            self.assertEqual(result,{'Result':11.0})
        gpu=dict(usage='ENiagaraScriptUsage::ParticleEventScript',sim_target='ENiagaraSimTarget::GPUComputeSim')
        # Even an otherwise unsupported body must reject at source admission,
        # not report a downstream node failure or invoke an alternate executor.
        invalid=copy.deepcopy(graph);invalid['nodes'][0]['kind']='DiagnosticMustNotExecute'
        for selected in (graph,invalid):
            with self.assertRaisesRegex(ValueError,'MODULE_EVAL_PARTICLE_EVENT_GPU_SOURCE_UNSUPPORTED'):
                evaluate_graph(selected,{'Selector':1},compiler_context=gpu)

    @staticmethod
    def integer_select_fixture():
        f={'object':'/Script/Niagara.NiagaraFloat'};i={'object':'/Script/Niagara.NiagaraInt32'}
        options=[dict(id='case'+str(c),name='Display label is not case '+str(9-c),
                      direction='input',type=f,literal=str(10.+c)) for c in range(3)]
        graph={'schema':'solum.niagara-versioned-graph-ir/v1','status':'STRUCTURAL_IR_ONLY','executable':False,
            'nodes':[{'id':1,'kind':'NiagaraNodeInput','source_properties':{'Input':{'name':'Selector'}},
                      'pins':[dict(id='selector',name='Selector',direction='output',type=i)]},
                     {'id':2,'kind':'NiagaraNodeSelect','source_properties':{'NumOptionsPerVariable':3},
                      'pins':options+[dict(id='selector',name='Selector',direction='input',type=i),
                                      dict(id='result',name='Result',direction='output',type=f)]},
                     {'id':3,'kind':'NiagaraNodeOutput',
                      'pins':[dict(id='result',name='Result',direction='input',type=f)]}],
            'edges':[dict(source_node=1,source_pin='selector',target_node=2,target_pin='selector'),
                     dict(source_node=2,source_pin='result',target_node=3,target_pin='result')]}
        return graph

    def test_integer_select_case_identity_and_unmatched_default(self):
        graph=self.integer_select_fixture()
        for selector,expected in ((0,10.),(1,11.),(2,12.),(-1,0.),(3,0.),(-(1<<31),0.),((1<<31)-1,0.)):
            self.assertEqual(evaluate_graph(graph,{'Selector':selector}),{'Result':expected})
        for selector in (True,1.,1<<31):
            with self.assertRaisesRegex(ValueError,'CONDITION_NOT_INT32'):
                evaluate_graph(graph,{'Selector':selector})

    def test_integer_select_validates_unchosen_branches_and_count(self):
        graph=self.integer_select_fixture()
        for count in (None,True,1,2,4):
            bad=copy.deepcopy(graph);bad['nodes'][1]['source_properties']['NumOptionsPerVariable']=count
            with self.assertRaisesRegex(ValueError,'INTEGER_CASE_COUNT_INVALID'):
                evaluate_graph(bad,{'Selector':0})
        bad=copy.deepcopy(graph);bad['nodes'][1]['pins'][2]['type']={'object':'/Script/Niagara.NiagaraInt32'}
        with self.assertRaisesRegex(ValueError,'SELECT_BRANCH_UNSUPPORTED'):
            evaluate_graph(bad,{'Selector':0})
        bad=copy.deepcopy(graph);pins=bad['nodes'][1]['pins'];pins[0],pins[3]=pins[3],pins[0]
        with self.assertRaisesRegex(ValueError,'INTEGER_PIN_ORDER_INVALID'):
            evaluate_graph(bad,{'Selector':0})

    def test_integer_select_case_major_outputs_and_nonzero_typed_defaults(self):
        from ueassettool.module_eval import _integer_select_outputs
        types={'Float':'/Script/Niagara.NiagaraFloat','Int':'/Script/Niagara.NiagaraInt32',
               'Bool':'/Script/Niagara.NiagaraBool','Quat':'/Script/CoreUObject.Quat4f',
               'Color':'/Script/CoreUObject.LinearColor','Position':'/Script/Niagara.NiagaraPosition'}
        defaults=[0.,0,False,(0.,0.,0.,1.),(1.,1.,1.,1.),(0.,0.,0.)]
        outputs=[dict(id=name,name=name,type={'object':kind}) for name,kind in types.items()]
        inputs=[dict(id=f'{c}:{o["id"]}',name='label',type=o['type']) for c in range(2) for o in outputs]
        inputs.append(dict(id='selector',name='Selector',type={'object':'/Script/Niagara.NiagaraInt32'}))
        visited=[]
        def read(node,pin):
            visited.append(pin['id'])
            return -1 if pin['id']=='selector' else defaults[list(types).index(pin['id'].split(':')[1])]
        actual=_integer_select_outputs({'source_properties':{'NumOptionsPerVariable':2}},inputs,outputs,read)
        self.assertEqual([v for _,v in actual],defaults)
        self.assertEqual(visited,['selector']+[p['id'] for p in inputs[:-1]])
        reserved=copy.deepcopy(outputs);reserved[2]['name']='Emitter.Determinism'
        with self.assertRaisesRegex(ValueError,'DEFAULT_COMPILE_CONTEXT_REQUIRED'):
            _integer_select_outputs({'source_properties':{'NumOptionsPerVariable':2}},inputs,reserved,read)
        bad=copy.deepcopy(outputs);bad[0]['type']={'object':'/UnknownStruct'}
        with self.assertRaisesRegex(ValueError,'SELECT_BRANCH_UNSUPPORTED'):
            _integer_select_outputs({'source_properties':{'NumOptionsPerVariable':2}},inputs,bad,read)

    def test_fast_matrix_signature_rejects_member_and_context_flags(self):
        from ueassettool.birth_program import Builder, Ref
        matrix_type='/Script/Niagara.NiagaraMatrix';quat_type='/Script/CoreUObject.Quat4f'
        def pin(id,name,direction,type):return dict(id=id,name=name,direction=direction,type={'object':type})
        graph={'schema':'solum.niagara-versioned-graph-ir/v1','status':'STRUCTURAL_IR_ONLY','executable':False,
            'nodes':[
                {'id':1,'kind':'NiagaraNodeInput','source_properties':{'Input':{'name':'Mat'}},
                 'pins':[pin('mat','Mat','output',matrix_type)]},
                {'id':2,'kind':'NiagaraNodeFunctionCall','source_properties':{'Signature':{'properties':[
                    dict(name='Name',value='FastMatrixToQuaternion',decode_status='decoded'),
                    dict(name='OwnerName',value='FastPathLibrary',decode_status='decoded')]}},
                 'pins':[pin('mat','Mat','input',matrix_type),pin('quat','Quat','output',quat_type)]},
                {'id':3,'kind':'NiagaraNodeOutput','pins':[pin('quat','Quat','input',quat_type)]}],
            'edges':[dict(source_node=1,source_pin='mat',target_node=2,target_pin='mat'),
                     dict(source_node=2,source_pin='quat',target_node=3,target_pin='quat')]}
        parameters={'Mat':((1.,0.,0.,0.),(0.,1.,0.,0.),(0.,0.,1.,0.),(0.,0.,0.,1.))}
        for flags in ({},{'bMemberFunction':False,'bRequiresContext':False}):
            selected=copy.deepcopy(graph);selected['nodes'][1]['source_properties']['Signature']['properties'].extend(
                dict(name=k,value=v,decode_status='decoded') for k,v in flags.items())
            builder=Builder('ENiagaraSimTarget::CPUSim')
            result=evaluate_graph(selected,parameters,intrinsics={
                'Solum.BirthLowering':builder,'Solum.SourceEngine':'5.1.1-23901901 ++UE5+Release-5.1'})['Quat']
            self.assertIsInstance(result,Ref);self.assertEqual(result.width,4)
        for flags in ({'bMemberFunction':True},{'bRequiresContext':True},{'bMemberFunction':0}):
            selected=copy.deepcopy(graph);selected['nodes'][1]['source_properties']['Signature']['properties'].extend(
                dict(name=k,value=v,decode_status='decoded') for k,v in flags.items())
            with self.assertRaisesRegex(ValueError,'SIGNATURE_OR_ENGINE_INVALID'):
                evaluate_graph(selected,parameters,intrinsics={'Solum.BirthLowering':Builder('ENiagaraSimTarget::CPUSim'),
                    'Solum.SourceEngine':'5.1.1-23901901 ++UE5+Release-5.1'})

    def test_translator_caller_id_requires_explicit_compiled_source_provider(self):
        t={'object':'/Script/Niagara.NiagaraInt32'}
        graph={'schema':'solum.niagara-versioned-graph-ir/v1','status':'STRUCTURAL_IR_ONLY','executable':False,
            'nodes':[{'id':1,'kind':'NiagaraNodeInput','source_properties':{
                'Usage':'ENiagaraInputNodeUsage::TranslatorConstant','Input':{'name':'Translator.CallID'}},
                'pins':[{'id':'value','name':'Translator.CallID','direction':'output','type':t}]},
                {'id':2,'kind':'NiagaraNodeOutput','pins':[{'id':'value','name':'Result','direction':'input','type':t}]}],
            'edges':[{'source_node':1,'source_pin':'value','target_node':2,'target_pin':'value'}]}
        with self.assertRaisesRegex(ValueError,'FUNCTION_INPUT_MISSING:Translator.CallID'):
            evaluate_graph(graph,{})
        for value in (-(1<<31),882693397,(1<<31)-1):
            self.assertEqual(evaluate_graph(graph,{},intrinsics={'Solum.SourceCallerID':lambda:value}),{'Result':value})
        for value in (True,1.,1<<31):
            with self.assertRaisesRegex(ValueError,'SOURCE_CALLER_ID_INT32_REQUIRED'):
                evaluate_graph(graph,{},intrinsics={'Solum.SourceCallerID':lambda:value})
        ordinary=copy.deepcopy(graph);ordinary['nodes'][0]['source_properties']['Usage']='ENiagaraInputNodeUsage::Parameter'
        with self.assertRaisesRegex(ValueError,'FUNCTION_INPUT_MISSING:Translator.CallID'):
            evaluate_graph(ordinary,{},intrinsics={'Solum.SourceCallerID':lambda:123})

    def test_disabled_map_writes_do_not_execute_or_require_their_value_branch(self):
        maptype='/Script/Niagara.NiagaraParameterMap';float_type='/Script/Niagara.NiagaraFloat'
        def pin(id,name,direction,type):return dict(id=id,name=name,direction=direction,type={'object':type})
        graph={'schema':'solum.niagara-versioned-graph-ir/v1','status':'STRUCTURAL_IR_ONLY','executable':False,
            'nodes':[
                {'id':1,'kind':'NiagaraNodeInput','source_properties':{'Input':{'name':'InputMap'}},
                 'pins':[pin('map','InputMap','output',maptype)]},
                {'id':2,'kind':'NiagaraNodeInput','source_properties':{'Input':{'name':'MissingOrRandomProducer'}},
                 'pins':[pin('value','Input','output',float_type)]},
                {'id':3,'kind':'NiagaraNodeParameterMapSet',
                 'source_properties':{'EnabledState':'ENodeEnabledState::Disabled'},
                 'pins':[pin('map','Source','input',maptype),pin('value','Particles.Color','input',float_type),
                         pin('out','Dest','output',maptype)]},
                {'id':4,'kind':'NiagaraNodeOutput','pins':[pin('map','OutputMap','input',maptype)]}],
            'edges':[{'source_node':1,'source_pin':'map','target_node':3,'target_pin':'map'},
                     {'source_node':2,'source_pin':'value','target_node':3,'target_pin':'value'},
                     {'source_node':3,'source_pin':'out','target_node':4,'target_pin':'map'}]}
        parameters={'InputMap':{'Particles.Color':7.}}
        self.assertEqual(evaluate_graph(graph,parameters),{'Particles.Color':7.})
        active=copy.deepcopy(graph);active['nodes'][2]['source_properties']['EnabledState']='ENodeEnabledState::Enabled'
        with self.assertRaisesRegex(ValueError,'MissingOrRandomProducer'):
            evaluate_graph(active,parameters)
        disabled_call=copy.deepcopy(graph);disabled_call['nodes'][2]['kind']='NiagaraNodeFunctionCall'
        disabled_call['nodes'][2]['function_script']='/UnknownMustNotExecute'
        self.assertEqual(evaluate_graph(disabled_call,parameters),{'Particles.Color':7.})
        invalid=copy.deepcopy(disabled_call)
        invalid['nodes'][2]['pins'][-1]['type']['object']=float_type
        with self.assertRaisesRegex(ValueError,'DISABLED_NON_MAP_OUTPUT_INVALID'):
            evaluate_graph(invalid,parameters)

    def test_target_reciprocal_and_zero_divide_are_not_host_defaults(self):
        from ueassettool.birth_program import Builder, Ref
        f='/Script/Niagara.NiagaraFloat'
        def graph(op):
            names=['A'] if op in ('Numeric::RcpFast','Numeric::RSqrt') else ['A','B']
            nodes=[{'id':i+1,'kind':'NiagaraNodeInput','source_properties':{'Input':{'name':name}},
                    'pins':[{'id':'value','name':name,'direction':'output','type':{'object':f}}]}
                   for i,name in enumerate(names)]
            nodes += [{'id':3,'kind':'NiagaraNodeOp','op':op,'pins':[
                *[{'id':name,'name':name,'direction':'input','type':{'object':f}} for name in names],
                {'id':'result','name':'Result','direction':'output','type':{'object':f}}]},
                {'id':4,'kind':'NiagaraNodeOutput','pins':[
                    {'id':'result','name':'Result','direction':'input','type':{'object':f}}]}]
            edges=[{'source_node':i+1,'source_pin':'value','target_node':3,'target_pin':name}
                   for i,name in enumerate(names)]
            edges.append({'source_node':3,'source_pin':'result','target_node':4,'target_pin':'result'})
            return {'schema':'solum.niagara-versioned-graph-ir/v1','status':'STRUCTURAL_IR_ONLY',
                    'executable':False,'nodes':nodes,'edges':edges}
        for op,inputs,expected in [('Numeric::RcpFast',{'A':-2.},'RCP'),
                                   ('Numeric::RSqrt',{'A':0.},'RSQRT'),
                                   ('Numeric::RSqrt',{'A':-1.},'RSQRT'),
                                   ('Numeric::Div',{'A':2.,'B':0.},'Numeric::Div')]:
            builder=Builder('ENiagaraSimTarget::GPUComputeSim')
            result=evaluate_graph(graph(op),inputs,intrinsics={'Solum.BirthLowering':builder})['Result']
            self.assertIsInstance(result,Ref)
            self.assertEqual(builder.instructions[result.register]['op'],expected)
        self.assertEqual(evaluate_graph(graph('Numeric::Div'),{'A':6.,'B':2.}),{'Result':3.})
        self.assertEqual(evaluate_graph(graph('Numeric::RSqrt'),{'A':4.}),{'Result':.5})
        with self.assertRaisesRegex(ValueError,'RSQRT_DOMAIN_INVALID'):
            evaluate_graph(graph('Numeric::RSqrt'),{'A':0.})
        with self.assertRaisesRegex(ValueError,'RCP_FAST_BACKEND_REQUIRED'):
            evaluate_graph(graph('Numeric::RcpFast'),{'A':2.})
        with self.assertRaises(ValueError):
            evaluate_graph(graph('Numeric::Div'),{'A':2.,'B':0.})

    def test_source_cross_literal_respects_orientation_and_shape(self):
        self.assertEqual(_operator('Vector3::Cross',{'A':(1.,0.,0.),'B':(0.,1.,0.)}),(0.,0.,1.))
        self.assertEqual(_operator('Vector3::Cross',{'A':(0.,1.,0.),'B':(1.,0.,0.)}),(0.,0.,-1.))
        self.assertEqual(_operator('Vector3::Cross',{'A':(2.,3.,4.),'B':(2.,3.,4.)}),(0.,0.,0.))
        for args in ({'A':(1.,2.,3.)},{'A':(1.,2.),'B':(1.,2.,3.)},{'A':True,'B':(1.,2.,3.)}):
            with self.assertRaises(ValueError):_operator('Vector3::Cross',args)

    def test_source_named_vector2_literal_keeps_type_and_components(self):
        from ueassettool.module_eval import _literal
        for kind in ('Vector2D','Vector2f'):
            pin={'literal':'(Y=-2.5,X=1.000000)','type':{'object':'/Script/CoreUObject.'+kind}}
            self.assertEqual(_literal(pin),(1.,-2.5))
            for value in ('(X=1)','(X=1,X=2,Y=3)','(X=1,Y=2,Z=3)','(X=nan,Y=2)',
                          '(X=1,Y=inf)','(R=1,G=2)','(X=true,Y=2)','(X=1,Y=2,)'):
                with self.subTest(kind=kind,value=value):
                    with self.assertRaisesRegex(ValueError,'MODULE_EVAL_VECTOR2_LITERAL_INVALID'):
                        _literal({**pin,'literal':value})
        with self.assertRaisesRegex(ValueError,'MODULE_EVAL_LITERAL_UNSUPPORTED'):
            _literal({'literal':'(X=1,Y=2)','type':{'object':'/Script/Niagara.NiagaraFloat'}})

    def test_default_binding_reads_current_map_and_previous_write_wins(self):
        m={'object':'/Script/Niagara.NiagaraParameterMap'}
        f={'object':'/Script/Niagara.NiagaraFloat'}
        def pin(key,name,direction,typ,literal=None):
            return {'id':key,'name':name,'direction':direction,'type':typ,'literal':literal}
        graph={'schema':'solum.niagara-versioned-graph-ir/v1','status':'STRUCTURAL_IR_ONLY',
            'executable':False,'nodes':[
                {'id':1,'kind':'NiagaraNodeInput','source_properties':{'Input':{'name':'InputMap'}},
                 'pins':[pin('map','Map','output',m)]},
                {'id':2,'kind':'NiagaraNodeParameterMapGet','default_pin_bindings':{'age':'default'},
                 'pins':[pin('source','Source','input',m),pin('default','None','input',f,'0'),
                         pin('age','Module.Age','output',f)]},
                {'id':3,'kind':'NiagaraNodeOutput','pins':[pin('value','Result','input',f)]}],
            'edges':[{'source_node':1,'source_pin':'map','target_node':2,'target_pin':'source'},
                     {'source_node':2,'source_pin':'age','target_node':3,'target_pin':'value'}],
            'script_variable_defaults':[{'properties':[
                {'name':'Variable','value':{'name':'Module.Age','type_definition':{'properties':[
                    {'name':'ClassStructOrEnum','value':f}]}}},
                {'name':'DefaultMode','value':'ENiagaraDefaultMode::Binding'},
                {'name':'DefaultBinding','value':{'properties':[
                    {'name':'Name','value':'Emitter.LoopedAge'}]}}]}]}
        def decoded(value):
            if isinstance(value,dict):
                if 'name' in value and 'value' in value:
                    value['decode_status']='decoded'
                for item in list(value.values()):decoded(item)
            elif isinstance(value,list):
                for item in value:decoded(item)
        decoded(graph['script_variable_defaults'])
        call={'display_name':'Burst'}
        stage={'rapid_iteration_parameters':[{'name':'Constants.Emitter.Burst.Age','value':0.}]}
        bound=bind_callsite_parameters(stage,call,source_graph=graph)
        self.assertNotIn('Module.Age',bound)
        stage['typed_assignments']=[{'target_name':'Burst.Age','source_kind':'LITERAL_OVERRIDE',
                                    'target_type':f,'literal':'0.75'}]
        bound=bind_callsite_parameters(stage,call,source_graph=graph)
        self.assertEqual(bound['Module.Age'],.75)
        self.assertEqual(evaluate_graph(graph,{'InputMap':{'Emitter.LoopedAge':.25}}),{'Result':.25})
        self.assertEqual(evaluate_graph(graph,{'InputMap':{'Emitter.LoopedAge':.25,'Module.Age':.75}}),{'Result':.75})
        with self.assertRaisesRegex(ValueError,'DEFAULT_BINDING_TARGET_MISSING'):
            evaluate_graph(graph,{'InputMap':{}})
        bad=copy.deepcopy(graph)
        bad['script_variable_defaults'][0]['properties'][0]['value']['type_definition']['properties'][0]['value']={'object':'/Script/Niagara.NiagaraInt32'}
        with self.assertRaisesRegex(ValueError,'DEFAULT_BINDING_TYPE_UNVERIFIED'):
            evaluate_graph(bad,{'InputMap':{'Emitter.LoopedAge':.25}})

    def test_original_spawn_rate_retains_fractional_birth_remainder(self):
        import json
        base=Path('/storage/emulated/0/Download/SOLUM_VFX_DONORS/translated/warrior/slash_heavy_proj/import_pipeline')
        path=base/'module_graphs/source_emitter_dispatch_bundle.json'
        if not path.exists():self.skipTest('source emitter bundle unavailable')
        motion=json.loads((base/'motion_bindings.json').read_bytes());graphs=json.loads(path.read_bytes())['graphs']
        stage=next(s for s in motion['stages'] if s['script'].endswith('Lava_SplashesLocal_7.EmitterUpdateScript'))
        call=next(c for c in stage['function_calls'] if c['display_name']=='SpawnRate')
        graph=graphs[call['function_script']+'|None'];parameters=bind_callsite_parameters(stage,call,assignment_graphs=graphs)
        switches=resolve_callsite_static_switches(graph,call,graph['source_enum_root'])
        switches.update(resolve_compiler_static_switches(graph,stage['usage']))
        age=0.;remainder=0.;counts=[]
        for dt in (.03,.04,.031):
            age+=dt;parameters['InputMap']={**parameters,'Emitter.LoopedAge':age,
                'Emitter.Module.SpawnRemainder':remainder,'Engine.DeltaTime':dt,
                'Engine.Emitter.SpawnCountScale':1.}
            result=evaluate_graph(graph,parameters,switches=switches,function_graphs=graphs,
                compiler_context={'usage':stage['usage']})
            info=result['Emitter.Module.SpawnOutputInfo'];counts.append(info['Count'])
            self.assertAlmostEqual(info['IntervalDt'],.1)
            remainder=result['Emitter.Module.SpawnRemainder']
        self.assertEqual(counts,[0,0,1]);self.assertAlmostEqual(remainder,.01)

    def test_original_emitter_state_current_inputs_not_runtime_admission(self):
        import json
        base=Path('/storage/emulated/0/Download/SOLUM_VFX_DONORS/translated/warrior/slash_heavy_proj/import_pipeline')
        bundle=base/'module_graphs/source_emitter_dispatch_bundle.json'
        if not bundle.exists():self.skipTest('source emitter bundle unavailable')
        motion=json.loads((base/'motion_bindings.json').read_bytes())
        graphs=json.loads(bundle.read_bytes())['graphs']
        stage=next(s for s in motion['stages'] if s['script'].endswith('Lava_SplashesLocal_7.EmitterUpdateScript'))
        call=next(c for c in stage['function_calls'] if c['display_name']=='EmitterState')
        graph=graphs[call['function_script']+'|None']
        parameters=bind_callsite_parameters(stage,call,assignment_graphs=graphs)
        switches=resolve_callsite_static_switches(graph,call,graph['source_enum_root'])
        switches.update(resolve_compiler_static_switches(graph,stage['usage']))
        # Explicit controlled current system/emitter inputs. NOT original
        # engine lifecycle capture and not admission of a live scheduler.
        parameters['InputMap']={**parameters,'Emitter.Age':.1,'Emitter.CurrentLoopDuration':1.,
            'Emitter.DistanceTraveled':0.,'Emitter.ExecutionState':'Active','Emitter.ExecutionStateSource':0,
            'Emitter.LoopCount':0,'Emitter.LoopedAge':.1,'Engine.DeltaTime':.1,
            'Engine.Emitter.NumParticles':0,'Engine.Owner.LODDistanceFraction':0.,
            'Engine.Owner.Velocity':(0.,0.,0.),'System.ExecutionState':'Active','System.ExecutionStateSource':0}
        result=evaluate_graph(graph,parameters,switches=switches,function_graphs=graphs,
            compiler_context={'usage':stage['usage']})
        self.assertIn('Emitter.ExecutionState',result)
        self.assertGreaterEqual(result['Emitter.Age'],.1)

    def test_source_execution_state_priority_enum_is_exact(self):
        for i,name in enumerate(('Scalability','Internal','Owner','InternalCompletion')):
            self.assertEqual(_literal({'name':'Source','literal':name,
                'type':{'object':'/Script/Niagara.ENiagaraExecutionStateSource'}}),i)
        with self.assertRaisesRegex(ValueError,'EXECUTION_STATE_SOURCE_LITERAL_UNSUPPORTED'):
            _literal({'name':'Source','literal':'Unknown','type':{
                'object':'/Script/Niagara.ENiagaraExecutionStateSource'}})

    def test_source_operation_saved_output_label_is_not_opcode(self):
        def pin(id,name,direction,literal=None):
            return dict(id=id,name=name,direction=direction,literal=literal,
                type={'object':'/Script/Niagara.NiagaraInt32'})
        graph={'schema':'solum.niagara-versioned-graph-ir/v1','status':'STRUCTURAL_IR_ONLY',
            'executable':False,
            'nodes':[{'id':1,'kind':'NiagaraNodeOp','op':'Numeric::Max','pins':[
                pin('a','A','input','1'),pin('b','B','input','3'),pin('count','Count','output')]},
                {'id':2,'kind':'NiagaraNodeOutput','pins':[pin('out','Value','input')]}],
            'edges':[dict(source_node=1,source_pin='count',target_node=2,target_pin='out')]}
        self.assertEqual(evaluate_graph(graph,{}),{'Value':3})

    def test_source_float_to_int_convert_truncates_not_floor(self):
        source={'id':'input','type':{'object':'/Script/Niagara.NiagaraFloat'}}
        target={'id':'output','type':{'object':'/Script/Niagara.NiagaraInt32'}}
        node={'source_properties':{'Connections':{'count':1,'items':[{
            'SourcePinId':'input','DestinationPinId':'output',
            'SourcePath':{'count':1,'items':['Value']},
            'DestinationPath':{'count':1,'items':['Value']}}]}}}
        for value,expected in ((1.9,1),(-1.9,-1),(0.,0),(-2147483648.,-2147483648)):
            self.assertEqual(_convert_outputs(node,[source],[target],lambda n,p:value),[(target,expected)])
        for value in (2147483648.,-2147483649.,float('nan'),True):
            with self.assertRaises(ValueError):
                _convert_outputs(node,[source],[target],lambda n,p:value)

    def test_numeric_display_labels_do_not_replace_operand_positions(self):
        def pin(key,name,direction,literal=None):
            return dict(id=key,name=name,direction=direction,literal=literal,
                type={'object':'/Script/Niagara.NiagaraFloat'})
        for op,labels,values,expected in (
                ('Numeric::Mul',['Cos(Theta)','Cos(Theta)'],['2','3'],6.),
                ('Numeric::Sine(Radians)',['Phi'],[str(math.pi/2)],1.),
                ('Numeric::Sine(Degrees)',['Artist Angle'],['90'],1.),
                ('Numeric::Cosine(Degrees)',['Artist Angle'],['180'],-1.),
                ('Numeric::RadiansToDegrees',['Artist Angle'],[str(math.pi)],180.),
                ('Numeric::Sqrt',['1 - Cos^2(Theta)'],['4'],2.),
                ('Numeric::OneMinus',['Cos^2(Theta)'],['0.25'],.75)):
            with self.subTest(op=op):
                graph={'schema':'solum.niagara-versioned-graph-ir/v1','status':'STRUCTURAL_IR_ONLY',
                    'executable':False,'nodes':[{'id':1,'kind':'NiagaraNodeOp','op':op,
                        'pins':[pin(str(i),label,'input',value) for i,(label,value) in enumerate(zip(labels,values))]
                            +[pin('result','Artist Label','output')]},
                        {'id':2,'kind':'NiagaraNodeOutput','pins':[pin('out','Value','input')]}],
                    'edges':[dict(source_node=1,source_pin='result',target_node=2,target_pin='out')]}
                self.assertAlmostEqual(evaluate_graph(graph,{})['Value'],expected)

    def test_source_fast_modulo_keeps_dividend_sign(self):
        self.assertEqual(_operator('Numeric::FModFast',{'A':(-3.,3.,-2.),'B':2.}),(-1.,1.,-0.))
        with self.assertRaisesRegex(ValueError,'FMOD_FAST_ZERO'):
            _operator('Numeric::FModFast',{'A':1.,'B':0.})

    def test_source_int_to_bool_convert_preserves_typed_assignment(self):
        source = {"id": "input", "type": {"object": "/Script/Niagara.NiagaraInt32"}}
        target = {"id": "output", "type": {"object": "/Script/Niagara.NiagaraBool"}}
        node = {"source_properties": {"Connections": {"count": 1, "items": [{
            "SourcePinId": "input", "DestinationPinId": "output",
            "SourcePath": {"count": 1, "items": ["Value"]},
            "DestinationPath": {"count": 1, "items": ["Value"]}}]}}}
        for value in (0, 1, -1, 7, -2 ** 31, 2 ** 31 - 1):
            self.assertEqual(_convert_outputs(node, [source], [target], lambda n,p: value),
                             [(target, value != 0)])
        for value in (1.0, True, 2 ** 31):
            with self.assertRaisesRegex(ValueError, "CONVERT_INT32_INVALID"):
                _convert_outputs(node, [source], [target], lambda n,p: value)

    def test_source_integer_inputs_remain_integer_and_rng_max_is_exclusive(self):
        pin = {"name": "Seed", "type": {"object": "/Script/Niagara.NiagaraInt32"}}
        self.assertIs(type(_literal({**pin, "literal": "123"})), int)
        self.assertIs(type(_literal({**pin, "value_source": "NO_VALUE"})), int)
        # Pinned UE5.1.1 LexFromString(int32) uses Atoi,not a strict whole
        # token parser;the previous rejected1.25 expectation was incorrect.
        for text,want in (('0.000000',0),('1.25',1),('-1.75',-1),('1_000',1),
                ('2e2',2),(' +007tail',7),('0x10',0),('nonsense',0),('',0),
                ('.25',0),('2147483647.0',2147483647),('-2147483648.0',-2147483648)):
            self.assertEqual(_literal({**pin,'literal':text}),want)
        for text in ('2147483648','-2147483649','999999999999999999999'):
            with self.assertRaisesRegex(ValueError,'INT_LITERAL_RANGE_INVALID'):_literal({**pin,'literal':text})
        with self.assertRaisesRegex(ValueError,'INT_LITERAL_UNSUPPORTED'):_literal({**pin,'literal':'１２'})
        self.assertEqual(_operator("Numeric::Div", {"A": -7, "B": 3}), -2)
        self.assertIs(type(_operator("Numeric::Add", {"A": 4, "B": 1})), int)
        with self.assertRaisesRegex(ValueError, "INTEGER_OVERFLOW"):
            _operator("Numeric::Add", {"A": 2 ** 31 - 1, "B": 1})
        for seeded in (False, True):
            for maximum in (0, 1, 2, 7, 2 ** 24):
                for tick in range(16):
                    state = {"source_release": "UE5.1.1", "sim_target": "ENiagaraSimTarget::GPUComputeSim",
                             "linear_thread_id": 19, "emitter_tick_counter": tick,
                             "deterministic_counter": 0, "nondeterministic_counter": -1}
                    args = {"Max": maximum}
                    if seeded:
                        args.update({"Seed 1": tick, "Seed 2": -381, "Seed 3": 752})
                    actual = _gpu_integer_random("Numeric::SeededRand Integer" if seeded else "Numeric::Rand Integer",
                                                 args, {"Niagara.GpuRandom": state})
                    self.assertIs(type(actual), int)
                    self.assertGreaterEqual(actual, 0)
                    self.assertLessEqual(actual, max(0, maximum - 1))
                    self.assertEqual(state["deterministic_counter"] if seeded else
                                     state["nondeterministic_counter"], 1 if seeded else -2)
        before = dict(state)
        for maximum in (-1, 2 ** 24 + 1, 3.0, True):
            with self.assertRaisesRegex(ValueError, "INTEGER_RANGE_UNVERIFIED"):
                _gpu_integer_random("Numeric::Rand Integer", {"Max": maximum}, {"Niagara.GpuRandom": state})
            self.assertEqual(state, before)

    def test_unused_static_switch_output_does_not_read_pruned_rng_seed(self):
        value_type = {"object": "/Script/Niagara.NiagaraFloat"}
        def pin(key, name, direction, literal=None):
            return {"id": key, "name": name, "direction": direction,
                    "type": value_type, "literal": literal}
        graph = {"schema": "solum.niagara-versioned-graph-ir/v1",
                 "status": "STRUCTURAL_IR_ONLY", "executable": False,
                 "nodes": [
                    {"id": 1, "kind": "NiagaraNodeOp", "op": "Numeric::Rand Float",
                     "pins": [pin("max", "Max", "input", "1.0"),
                              pin("rng", "Result", "output")]},
                    {"id": 2, "kind": "NiagaraNodeStaticSwitch", "switch_parameter": "Use",
                     "switch_properties": {"SwitchType": "ENiagaraStaticSwitchType::Bool"},
                     "pins": [pin("yt", "Y if true", "input", "7.0"),
                              pin("yf", "Y if false", "input", "3.0"),
                              pin("seedt", "Seed1 if true", "input"),
                              pin("seedf", "Seed1 if false", "input"),
                              pin("y", "Y", "output"), pin("seed", "Seed1", "output")]},
                    {"id": 3, "kind": "NiagaraNodeOutput",
                     "pins": [pin("out", "Value", "input")]}],
                 "edges": [{"source_node": 1, "source_pin": "rng", "target_node": 2, "target_pin": "seedf"},
                           {"source_node": 2, "source_pin": "y", "target_node": 3, "target_pin": "out"}]}
        # No RNG context supplied: the unused branch must NOT request one.
        self.assertEqual(evaluate_graph(graph, {}, {"Use": False}), {"Value": 3.0})
        graph["edges"][-1]["source_pin"] = "seed"
        with self.assertRaisesRegex(ValueError, "RNG_CONTEXT_MISSING"):
            evaluate_graph(graph, {}, {"Use": False})

    def test_source_pin_set_static_switch_uses_selector_guid_not_caller_name(self):
        scalar={'object':'/Script/Niagara.NiagaraFloat'}
        boolean={'object':'/Script/Niagara.NiagaraBool'}
        def pin(key,name,direction,typ=scalar,literal=None):
            return {'id':key,'name':name,'direction':direction,'type':typ,'literal':literal}
        selector=pin('selector','Enabled','input',boolean,'true');selector['persistent_guid']='source-guid'
        switch={'id':2,'kind':'NiagaraNodeStaticSwitch','switch_parameter':'InternalName',
            'source_properties':{'SelectorGuid':'source-guid','SwitchTypeData':{
                'properties':[{'name':'bExposeAsPin','value':True,'decode_status':'decoded'}]}},
            'pins':[selector,pin('yes','Value if true','input',literal='7.0'),
                pin('no','Value if false','input',literal='3.0'),pin('value','Value','output')]}
        graph={'schema':'solum.niagara-versioned-graph-ir/v1','status':'STRUCTURAL_IR_ONLY',
            'executable':False,'source_identity':'/Niagara/Test.Test','selected_version':'v',
            'nodes':[switch,{'id':3,'kind':'NiagaraNodeOutput','pins':[pin('out','Value','input')]}],
            'edges':[{'source_node':2,'source_pin':'value','target_node':3,'target_pin':'out'}]}
        call={'function_script':'/Niagara/Test.Test','selected_script_version':'v','input_pins':[]}
        self.assertEqual(resolve_callsite_static_switches(graph,call,None),{})
        self.assertEqual(evaluate_graph(graph,{}, {'InternalName':False}),{'Value':7.0})
        graph['nodes'].append({'id':1,'kind':'NiagaraNodeInput',
            'source_properties':{'Input':{'name':'CurrentConstant'}},
            'pins':[pin('input','Input','output',boolean)]})
        graph['edges'].append({'source_node':1,'source_pin':'input','target_node':2,'target_pin':'selector'})
        self.assertEqual(evaluate_graph(graph,{'CurrentConstant':False}),{'Value':3.0})
        with self.assertRaisesRegex(ValueError,'FUNCTION_INPUT_MISSING:CurrentConstant'):
            evaluate_graph(graph,{})
        unknown=copy.deepcopy(switch);unknown['id']=4;unknown['source_properties']['SelectorGuid']='missing'
        graph['nodes'].append(unknown)
        self.assertEqual(evaluate_graph(graph,{'CurrentConstant':True}),{'Value':7.0})

    def test_pin_selector_field_slice_preserves_last_write_without_unrelated_engine_input(self):
        from ueassettool.module_eval import _constant_selector_value
        boolean={'object':'/Script/Niagara.NiagaraBool'}
        mapping={'object':'/Script/Niagara.NiagaraParameterMap'}
        scalar={'object':'/Script/Niagara.NiagaraFloat'}
        def pin(key,name,direction,typ,literal=None):
            return {'id':key,'name':name,'direction':direction,'type':typ,'literal':literal}
        graph={'nodes':[
            {'id':1,'kind':'NiagaraNodeInput','source_properties':{'Input':{'name':'InputMap'}},
                'pins':[pin('map','Input','output',mapping)]},
            {'id':2,'kind':'NiagaraNodeInput','source_properties':{'Input':{'name':'Engine.DeltaTime'}},
                'pins':[pin('dt','Input','output',scalar)]},
            {'id':3,'kind':'NiagaraNodeParameterMapSet','pins':[
                pin('source','Source','input',mapping),pin('unused','Local.DeltaTime','input',scalar),
                pin('enabled','Module.Enabled','input',boolean,'true'),pin('map','Dest','output',mapping)]},
            {'id':4,'kind':'NiagaraNodeReroute','pins':[pin('in','Input','input',mapping),pin('out','Output','output',mapping)]},
            {'id':5,'kind':'NiagaraNodeParameterMapGet','pins':[
                pin('source','Source','input',mapping),pin('enabled','Module.Enabled','output',boolean)]}],
            'edges':[
                {'source_node':1,'source_pin':'map','target_node':3,'target_pin':'source'},
                {'source_node':2,'source_pin':'dt','target_node':3,'target_pin':'unused'},
                {'source_node':3,'source_pin':'map','target_node':4,'target_pin':'in'},
                {'source_node':4,'source_pin':'out','target_node':5,'target_pin':'source'}]}
        self.assertIs(_constant_selector_value(graph,5,'enabled',{'InputMap':{'Module.Enabled':False}},{}),True)
        graph['nodes'][2]['pins'][2]['literal']='false'
        self.assertIs(_constant_selector_value(graph,5,'enabled',{'InputMap':{'Module.Enabled':True}},{}),False)

    def test_source_generic_random_uses_vector_draw_and_never_float_alias(self):
        state = {"source_release": "UE5.1.1", "sim_target": "ENiagaraSimTarget::GPUComputeSim",
                 "linear_thread_id": 17, "emitter_tick_counter": 29,
                 "deterministic_counter": 0, "nondeterministic_counter": -1}
        vector_state, scalar_state = dict(state), dict(state)
        vector = _gpu_random("Numeric::Rand", {"Max": (1.0, 1.0, 1.0)},
                             {"Niagara.GpuRandom": vector_state})
        scalar = _gpu_random("Numeric::Rand Float", {"Max": (1.0, 1.0, 1.0)},
                             {"Niagara.GpuRandom": scalar_state})
        self.assertEqual(vector_state["nondeterministic_counter"], -2)
        self.assertEqual(scalar_state["nondeterministic_counter"], -4)
        self.assertEqual(vector[0], scalar[0])
        self.assertNotEqual(vector[1:], scalar[1:])
        for bad_op, args, reason in (("Numeric::Rand", {"Max": 3}, "INTEGER_UNLOWERED"),
                                    ("Numeric::Rand Integer", {"Max": 3}, "OPERATOR_UNSUPPORTED")):
            with self.assertRaisesRegex(ValueError, reason):
                _gpu_random(bad_op, args, {"Niagara.GpuRandom": state})
        self.assertEqual(state["nondeterministic_counter"], -1)
        with self.assertRaisesRegex(ValueError, "CONTEXT_MISSING"):
            _gpu_random("Numeric::Rand", {"Max": 1.0},
                        {"Niagara.GpuRandom": {**state, "source_release": "UE5.2"}})

    def test_saved_random_pin_labels_use_source_operator_pin_order(self):
        import copy
        value_type = {"object": "/Script/CoreUObject.Vector2f"}
        graph = {"schema": "solum.niagara-versioned-graph-ir/v1",
                 "status": "STRUCTURAL_IR_ONLY", "executable": False,
                 "nodes": [
                    {"id": 1, "kind": "NiagaraNodeOp", "op": "Numeric::Rand",
                     "pins": [{"id": "range", "name": "Range", "direction": "input",
                               "type": value_type, "literal": "2.0,3.0"},
                              {"id": "random", "name": "Random", "direction": "output",
                               "type": value_type}]},
                    {"id": 2, "kind": "NiagaraNodeOutput", "pins": [
                        {"id": "out", "name": "Value", "direction": "input", "type": value_type}]}],
                 "edges": [{"source_node": 1, "source_pin": "random",
                            "target_node": 2, "target_pin": "out"}]}
        state = {"source_release": "UE5.1.1", "sim_target": "ENiagaraSimTarget::GPUComputeSim",
                 "linear_thread_id": 17, "emitter_tick_counter": 29,
                 "deterministic_counter": 0, "nondeterministic_counter": -1}
        wanted = _gpu_random("Numeric::Rand", {"Max": (2., 3.)}, {"Niagara.GpuRandom": dict(state)})
        self.assertEqual(evaluate_graph(graph, {}, intrinsics={"Niagara.GpuRandom": dict(state)}),
                         {"Value": wanted})
        current_labels = copy.deepcopy(graph)
        current_labels["nodes"][0]["pins"][0]["name"] = "A"
        current_labels["nodes"][0]["pins"][1]["name"] = "Result"
        self.assertEqual(evaluate_graph(current_labels, {}, intrinsics={"Niagara.GpuRandom": dict(state)}),
                         {"Value": wanted})
        for pin in graph["nodes"][0]["pins"]:
            pin["type"] = {"object": "/Script/Niagara.NiagaraInt32"}
        graph["nodes"][0]["pins"][0]["literal"] = "3"
        with self.assertRaisesRegex(ValueError, "INTEGER_UNLOWERED"):
            evaluate_graph(graph, {}, intrinsics={"Niagara.GpuRandom": dict(state)})

    def test_source_native_coordinate_space_enum_is_not_guessed(self):
        pin = {"name": "space", "type": {"category": "Enum",
                    "object": "/Script/Niagara.ENiagaraCoordinateSpace"}}
        for name, ordinal in (("Simulation", 0), ("World", 1), ("Local", 2)):
            self.assertEqual(_literal({**pin, "literal": name}), ordinal)
        with self.assertRaisesRegex(ValueError, "COORDINATE_SPACE_LITERAL_UNSUPPORTED"):
            _literal({**pin, "literal": "Camera"})

    def test_source_yiq_color_kernel_and_unknown_hlsl_rejection(self):
        import copy
        root = Path("/storage/emulated/0/Download/SOLUM_VFX_DONORS/ue51_builtin_selected")
        path = root / "Functions/LinearColor/HueShiftLinearColor.uasset"
        if not path.is_file():
            self.skipTest("exact color source absent")
        identity = "/Niagara/Functions/LinearColor/HueShiftLinearColor.HueShiftLinearColor"
        graph = compile_module_source(path, identity, None, hashlib.sha256(path.read_bytes()).hexdigest())
        result = evaluate_graph(graph, {"Hue": 0., "Saturation": 1., "Value": 1.,
                                       "LinearColor": (2., 0., 0., .25)})
        color = next(iter(result.values()))
        self.assertAlmostEqual(color[0], 2.)
        self.assertAlmostEqual(color[1], 0.)
        self.assertAlmostEqual(color[3], .25)
        # Changes to source bytes cannot silently inherit the known kernel.
        bad = copy.deepcopy(graph)
        for node in bad["nodes"]:
            if node["kind"] == "NiagaraNodeCustomHlsl":
                node["source_properties"]["CustomHlsl"] += " OutputColor.a = 0;"
        with self.assertRaisesRegex(ValueError, "HLSL_KERNEL_UNLOWERED"):
            evaluate_graph(bad, {"Hue": 0., "Saturation": 1., "Value": 1.,
                                 "LinearColor": (2., 0., 0., .25)})
    def test_cpu_vector_vm_random_matches_independent_cpp_register(self):
        import random
        import shutil
        import struct
        import subprocess
        import tempfile
        compiler = shutil.which("g++")
        if not compiler:
            self.skipTest("C++ numeric reference compiler absent")
        source = r'''
#include <cstdint>
#include <cstring>
#include <iostream>
int main() {
  uint32_t seed, lane; float maximum;
  while (std::cin >> seed >> lane >> maximum) {
    float fractions[4];
    for (int k=0;k<4;k++) {
      seed=seed*196314165u+907633515u;
      uint32_t bits=0x3f800000u|(seed>>9); float value;
      std::memcpy(&value,&bits,4); fractions[k]=value-1.0f;
    }
    float result=fractions[lane]*maximum; uint32_t bits;
    std::memcpy(&bits,&result,4);
    std::cout << seed << " " << bits << "\n";
  }
}'''
        rng = random.Random(917)
        cases, expected = [], []
        for release in ("UE5.0.0", "UE5.1.1"):
            for lane in range(4):
                for _ in range(32):
                    seed = rng.randrange(2 ** 32)
                    maximum = struct.unpack("<f", struct.pack("<f",
                        rng.uniform(-1000, 1000)))[0]
                    state = {"source_release": release,
                        "sim_target": "ENiagaraSimTarget::CPUSim",
                        "current_seed": seed, "lane_index": lane}
                    result = _cpu_vector_vm_random("Numeric::Rand Float", {"Max": maximum},
                                                   {"Niagara.CpuVectorVmRandom": state})
                    expected.append((state["current_seed"],
                        struct.unpack("<I", struct.pack("<f", result))[0]))
                    cases.append(f"{seed} {lane} {maximum}")
        with tempfile.TemporaryDirectory(prefix="solum-cpu-vm-rng-") as directory:
            root = Path(directory)
            (root / "reference.cpp").write_text(source)
            subprocess.run([compiler, "-O2", "-std=c++11", str(root / "reference.cpp"),
                            "-o", str(root / "reference")], check=True,
                           capture_output=True, timeout=30)
            actual = subprocess.run([str(root / "reference")],
                                    input="\n".join(cases), text=True, check=True,
                                    capture_output=True, timeout=10).stdout.splitlines()
        self.assertEqual([tuple(map(int, line.split())) for line in actual], expected)

    def test_cpu_vector_vm_random_requires_current_context_and_no_partial_mutation(self):
        state = {"source_release": "UE5.1.1", "sim_target": "ENiagaraSimTarget::CPUSim",
                 "current_seed": 123, "lane_index": 2}
        args = {"Max": 2.0}
        with self.assertRaisesRegex(ValueError, "RNG_CONTEXT_MISSING"):
            _cpu_vector_vm_random("Numeric::Rand Float", args, {})
        with self.assertRaisesRegex(ValueError, "CPU_SEEDED_RNG_UNLOWERED"):
            _cpu_vector_vm_random("Numeric::SeededRand Float", args,
                                  {"Niagara.CpuVectorVmRandom": state})
        self.assertEqual(state["current_seed"], 123)
        with self.assertRaisesRegex(ValueError, "CPU_RNG_LANE_UNVERIFIED"):
            _cpu_vector_vm_random("Numeric::Rand Float", args,
                                  {"Niagara.CpuVectorVmRandom": {**state, "lane_index": 4}})
        with self.assertRaisesRegex(ValueError, "RNG_RANGE_NONFINITE"):
            _cpu_vector_vm_random("Numeric::Rand Float", {"Max": 1e300},
                                  {"Niagara.CpuVectorVmRandom": state})
        self.assertEqual(state["current_seed"], 123)

    def test_selected_graph_cpu_rng_dispatch_stays_context_bound(self):
        value_type = {"object": "/Script/Niagara.NiagaraFloat"}
        graph = {"schema": "solum.niagara-versioned-graph-ir/v1",
                 "status": "STRUCTURAL_IR_ONLY", "executable": False,
                 "nodes": [
                    {"id": 1, "kind": "NiagaraNodeOp", "op": "Numeric::Rand Float",
                     "pins": [{"id": "max", "name": "Max", "direction": "input",
                               "type": value_type, "literal": "2.0"},
                              {"id": "result", "name": "Result", "direction": "output",
                               "type": value_type}]},
                    {"id": 2, "kind": "NiagaraNodeOutput", "pins": [
                        {"id": "out", "name": "Value", "direction": "input",
                         "type": value_type}]}],
                 "edges": [{"source_node": 1, "source_pin": "result",
                            "target_node": 2, "target_pin": "out"}]}
        state = {"source_release": "UE5.0.0", "sim_target": "ENiagaraSimTarget::CPUSim",
                 "current_seed": 1, "lane_index": 0}
        expected_state = dict(state)
        expected = _cpu_vector_vm_random("Numeric::Rand Float", {"Max": 2.0},
                                         {"Niagara.CpuVectorVmRandom": expected_state})
        self.assertEqual(evaluate_graph(graph, {}, intrinsics={
            "Niagara.CpuVectorVmRandom": state}), {"Value": expected})
        self.assertEqual(state, expected_state)
        with self.assertRaisesRegex(ValueError, "RNG_BACKEND_AMBIGUOUS"):
            evaluate_graph(graph, {}, intrinsics={"Niagara.CpuVectorVmRandom": state,
                                                 "Niagara.GpuRandom": {}})

    def test_shader_rng_matches_independent_cpp_wrapping_and_float_reference(self):
        import random
        import shutil
        import struct
        import subprocess
        import tempfile
        compiler = shutil.which("g++")
        if not compiler:
            self.skipTest("C++ numeric reference compiler absent")
        # Source shader arithmetic transcribed into unsigned C++ to make
        # wrapping defined. Scope operator math/counter behavior, NOT Mali or
        # compiled Niagara scheduling. No engine/artifact build is performed.
        source = r'''
#include <cstdint>
#include <iostream>
#include <iomanip>
int main() {
  int seeded, vectorDraw, width; int64_t a,b,c,dc,nc; uint32_t thread,tick; float maximum;
  while (std::cin >> seeded >> vectorDraw >> width >> a >> b >> c >> dc >> nc >> thread >> tick >> maximum) {
    float result[4];
    int iterations=(seeded||vectorDraw)?1:width;
    for(int k=0;k<iterations;k++) {
      uint32_t count=seeded?uint32_t(++dc):uint32_t(--nc), v[4];
      int n=seeded && width<4?3:4;
      if(n==3) {v[0]=uint32_t(a);v[1]=uint32_t(b);v[2]=count|(uint32_t(c)<<16);}
      else {v[0]=count;v[1]=seeded?uint32_t(a):thread;v[2]=seeded?uint32_t(b):tick;v[3]=seeded?uint32_t(c):thread;}
      for(int j=0;j<n;j++) v[j]=v[j]*1664525u+1013904223u;
      for(int j=0;j<2;j++) {
        v[0]+=v[1]*v[n-1];v[1]+=v[2]*v[0];v[2]+=v[0]*v[1];if(n==4)v[3]+=v[1]*v[2];
      }
      if(seeded||vectorDraw) for(int j=0;j<width;j++) result[j]=float((v[j]>>8)&0x00ffffffu)/16777216.0f*maximum;
      else result[k]=float((v[0]>>8)&0x00ffffffu)/16777216.0f*maximum;
    }
    // bit representation also checks signed counter rollover.
    std::cout << int32_t(uint32_t(dc)) << " " << int32_t(uint32_t(nc)) << std::setprecision(9);
    for(int j=0;j<width;j++)std::cout<<" "<<result[j];std::cout<<"\n";
  }
}'''
        rng = random.Random(803)
        cases, expected = [], []
        import itertools
        for release, vector_draw, seeded in itertools.product(("UE5.0.0", "UE5.1.1"), (False, True), (False, True)):
            for width in range(1,5):
                for _ in range(32):
                    seeds = [rng.randrange(-(2**31), 2**31) for _ in range(3)]
                    thread, tick = rng.randrange(2**32), rng.randrange(2**32)
                    dc, nc = rng.choice((0,7,2**31-1)), rng.choice((-1,-7,-2**31))
                    maximum = struct.unpack("<f", struct.pack("<f", rng.uniform(-400,400)))[0]
                    state = {"source_release":release, "sim_target":"ENiagaraSimTarget::GPUComputeSim",
                        "linear_thread_id":thread,"emitter_tick_counter":tick,
                        "deterministic_counter":dc,"nondeterministic_counter":nc}
                    args = {"Max": maximum if width==1 else (maximum,)*width}
                    if seeded: args.update(zip(("Seed 1","Seed 2","Seed 3"),seeds))
                    opcode = ("Numeric::SeededRand" if seeded else "Numeric::Rand") + ("" if vector_draw else " Float")
                    values = _gpu_random(opcode,
                                         args, {"Niagara.GpuRandom":state})
                    expected.append((state["deterministic_counter"], state["nondeterministic_counter"],
                                     (values,) if width==1 else values))
                    cases.append(" ".join(map(str,(int(seeded),int(vector_draw),width,*seeds,dc,nc,thread,tick,maximum))))
        with tempfile.TemporaryDirectory(prefix="solum_source_rng_") as directory:
            root=Path(directory); (root/"reference.cpp").write_text(source)
            subprocess.run([compiler,"-O2","-std=c++11",str(root/"reference.cpp"),"-o",str(root/"reference")],
                           check=True,capture_output=True,timeout=30)
            result=subprocess.run([str(root/"reference")],input="\n".join(cases),text=True,
                                  check=True,capture_output=True,timeout=10)
        lines=result.stdout.splitlines(); self.assertEqual(len(lines),len(expected))
        for line,(dc,nc,values) in zip(lines,expected):
            fields=line.split(); self.assertEqual((int(fields[0]),int(fields[1])),(dc,nc))
            self.assertEqual([struct.pack("<f",float(x)) for x in fields[2:]],
                             [struct.pack("<f",x) for x in values])

    def test_source_rng_counters_and_undefined_context_do_not_become_hash_defaults(self):
        state = {"source_release": "UE5.0.0", "sim_target": "ENiagaraSimTarget::GPUComputeSim",
                 "linear_thread_id": 7, "emitter_tick_counter": 13,
                 "deterministic_counter": 0, "nondeterministic_counter": -1}
        ctx = {"Niagara.GpuRandom": state}
        op = "Numeric::SeededRand Float"
        args = {"Max": (1, 2, 3), "Seed 1": 0, "Seed 2": -1, "Seed 3": 123}
        first = _gpu_random(op, args, ctx)
        self.assertEqual(state["deterministic_counter"], 1)
        self.assertEqual(state["nondeterministic_counter"], -1)
        self.assertNotEqual(first, _gpu_random(op, args, ctx))
        self.assertEqual(state["deterministic_counter"], 2)
        _gpu_random("Numeric::Rand Float", {"Max": (1, 2, 3)}, ctx)
        self.assertEqual(state["nondeterministic_counter"], -4)
        self.assertEqual(state["deterministic_counter"], 2)
        before = dict(state)
        with self.assertRaisesRegex(ValueError, "RNG_RANGE_NONFINITE"):
            _gpu_random(op, {**args, "Max": 1e300}, ctx)
        self.assertEqual(state, before)
        with self.assertRaisesRegex(ValueError, "RNG_CONTEXT_MISSING"):
            _gpu_random(op, args, {})
        state["sim_target"] = "ENiagaraSimTarget::CPUSim"
        with self.assertRaisesRegex(ValueError, "RNG_BACKEND_UNLOWERED"):
            _gpu_random(op, args, ctx)
        state["sim_target"] = "ENiagaraSimTarget::GPUComputeSim"
        with self.assertRaisesRegex(ValueError, "RNG_SEED_UNVERIFIED"):
            _gpu_random(op, {**args, "Seed 1": True}, ctx)
        with self.assertRaisesRegex(ValueError, "NUMERIC_TYPE_UNSUPPORTED"):
            _operator("Numeric::Normalize", {"A": (True, False)})

    def test_exact_source_quaternion_chain_and_multichannel_convert(self):
        import math
        import random
        from ueassettool.module_sources import _sha256
        root = Path("/storage/emulated/0/Download/SOLUM_VFX_DONORS/ue50_builtin_selected")
        registry = {}
        paths = ("DynamicInputs/TypeConversions/MakeQuatFromAxisAngle", "Functions/Rotation/AxisAngleToQuaternion")
        for rel in paths:
            path = root / (rel + ".uasset")
            if not path.is_file():
                self.skipTest("exact quaternion source absent")
            identity = "/Niagara/" + rel + "." + path.stem
            registry[identity + "|None"] = compile_module_source(path, identity, None, _sha256(path))
        graph = registry["/Niagara/" + paths[0] + ".MakeQuatFromAxisAngle|None"]
        rng = random.Random(729)
        for normalize in (False, True):
            for _ in range(64):
                axis = tuple(rng.uniform(-3, 3) for _ in range(3))
                angle = rng.uniform(-720, 720)
                params = {"InputMap": {"Module.Axis": axis, "Module.AngleInDegrees": angle,
                                       "Module.NormalizeAxis": normalize}}
                result = evaluate_graph(graph, params, function_graphs=registry)["Quaternion"]
                length = math.sqrt(sum(a * a for a in axis)) if normalize else 1
                expected = tuple(a / length * math.sin(math.radians(angle) / 2) for a in axis) + (
                    math.cos(math.radians(angle) / 2),)
                for actual, target in zip(result, expected):
                    self.assertAlmostEqual(actual, target, places=12)
        self.assertEqual(evaluate_graph(graph, {}, function_graphs=registry)["Quaternion"], (0, 0, 0, 1))
        # Real body on a synthetic call-site: source snapshot is BEFORE a later
        # angle write. Outer Module aliases cannot override this invocation.
        from ueassettool.module_eval import _stage_function_read
        map_type = {"object": "/Script/Niagara.NiagaraParameterMap", "container": "none"}
        quat_type = {"object": "/Script/CoreUObject.Quat4f", "container": "none"}
        float_type = {"object": "/Script/Niagara.NiagaraFloat", "container": "none"}
        def node(index, kind, name):
            return {"object": name, "export_index": index, "class": kind, "pins": [
                {"pin_id":"map", "name":"InputMap", "direction":"input", "type":map_type}]}
        call = {"node":"quat", "display_name":"MakeQuatFromAxisAngle",
                "function_script":graph["source_identity"], "selected_script_version":None}
        stage = {"usage":"ENiagaraScriptUsage::ParticleSpawnScript", "nodes":[
            {"object":"input", "export_index":1, "class":"NiagaraNodeInput", "pins":[]},
            node(2,"NiagaraNodeParameterMapSet","first"), node(3,"NiagaraNodeFunctionCall","quat"),
            node(4,"NiagaraNodeParameterMapSet","later"), node(5,"NiagaraNodeParameterMapSet","bind"),
            node(6,"NiagaraNodeFunctionCall","consumer")], "function_calls":[call],
            "edges":[{"source_node":a,"source_pin":"out","target_node":b,"target_pin":"map"}
                     for a,b in ((1,2),(2,3),(2,4),(4,5),(5,6))], "typed_assignments":[
                {"target_node":index,"target_name":"MakeQuatFromAxisAngle.AngleInDegrees",
                 "target_type":float_type,"source_kind":"LITERAL_OVERRIDE","literal":value}
                for index,value in ((2,"90"),(4,"270"))]}
        stage["nodes"][2]["pins"].append({"pin_id":"out","name":"Quaternion","direction":"output", "type":quat_type})
        row = {"target_node":5,"target_name":"Consumer.Orientation","target_type":quat_type,
               "source_node":3,"source_pin":"out","source_kind":"LINKED_FUNCTION_UNEXECUTED",
               "source_function":graph["source_identity"],"source_function_version":None}
        stage["typed_assignments"].append(row)
        result = bind_callsite_parameters(stage,{"node":"consumer","display_name":"Consumer"},
            {"InputMap":{"Module.AngleInDegrees":999}},assignment_graphs=registry)
        for actual,target in zip(result["Module.Orientation"],(math.sqrt(.5),0,0,math.sqrt(.5))):
            self.assertAlmostEqual(actual,target)
        self.assertEqual(result["InputMap"]["MakeQuatFromAxisAngle.AngleInDegrees"],270)
        with self.assertRaisesRegex(ValueError,"OUTPUT_UNVERIFIED"):
            _stage_function_read(stage,{**row,"target_type":float_type},{},registry,())
        with self.assertRaisesRegex(ValueError,"IDENTITY_MISMATCH"):
            _stage_function_read(stage,{**row,"source_function":"wrong"},{},registry,())
        with self.assertRaisesRegex(ValueError,"CYCLE_OR_DEPTH"):
            _stage_function_read(stage,row,{},registry,("quat",))
        # A malformed cached binding must preserve a causal rejection, not
        # escape the batch as an AttributeError or invent a quaternion.
        for broken in ([], "corrupted", {"graph": []}):
            invalid = {**registry, graph["source_identity"] + "|None": broken}
            with self.assertRaisesRegex(ValueError, "FUNCTION_SOURCE_MISSING"):
                _stage_function_read(stage, row, {}, invalid, ())
            deferred = bind_callsite_parameters(stage, {"node": "consumer", "display_name": "Consumer"},
                assignment_graphs=invalid, defer_unresolved=True)
            self.assertIsInstance(deferred["Module.Orientation"], UnresolvedCallInput)
            self.assertEqual(deferred["Module.Orientation"].reason_code, "MODULE_EVAL_FUNCTION_SOURCE_MISSING")
        with self.assertRaisesRegex(ValueError, "FUNCTION_SOURCE_MISSING"):
            evaluate_graph(graph, {})
        with self.assertRaisesRegex(ValueError, "NORMALIZE_DOMAIN_UNDEFINED"):
            evaluate_graph(graph, {"InputMap": {"Module.Axis": (0, 0, 0), "Module.NormalizeAxis": True}},
                           function_graphs=registry)
        for op in ("Numeric::Sine(Radians)", "Numeric::Cosine(Radians)", "Numeric::DegreesToRadians"):
            with self.assertRaisesRegex(ValueError, "NUMERIC_NONFINITE"):
                _operator(op, {"A": float("nan")})
        with self.assertRaisesRegex(ValueError, "DEGREES_SCALAR_ONLY"):
            _operator("Numeric::DegreesToRadians", {"A": (1, 2)})

    def test_generated_assignment_body_and_downstream_linked_input(self):
        import copy
        m = {"object": "/Script/Niagara.NiagaraParameterMap"}
        f = {"object": "/Script/Niagara.NiagaraFloat"}
        def pin(ident, name, direction, typ, literal=None):
            return {"id": ident, "pin_id": ident, "name": name, "direction": direction,
                    "type": typ, "literal": literal}
        graph = {"schema": "solum.niagara-versioned-graph-ir/v1", "status": "STRUCTURAL_IR_ONLY",
            "executable": False, "source_identity": "local.Set", "selected_version": "v1",
            "version_mode": "SINGLE_AVAILABLE_VERSION_UNVERIFIED_RUNTIME_SELECTION", "nodes": [
                {"id": 1, "kind": "NiagaraNodeInput", "source_properties": {"Input": {"name": "InputMap"}},
                 "pins": [pin("out", "Input", "output", m)]},
                {"id": 2, "kind": "NiagaraNodeParameterMapGet", "default_pin_bindings": {"out": "default"},
                 "pins": [pin("source", "Source", "input", m), pin("out", "Module.Particles.Size", "output", f),
                          pin("default", "None", "input", f, "3")]},
                {"id": 3, "kind": "NiagaraNodeParameterMapSet", "pins": [pin("source", "Source", "input", m),
                    pin("value", "Particles.Size", "input", f), pin("out", "Dest", "output", m)]},
                {"id": 4, "kind": "NiagaraNodeOutput", "pins": [pin("out", "OutputMap", "input", m)]}],
            "edges": [{"source_node": 1, "source_pin": "out", "target_node": 2, "target_pin": "source"},
                      {"source_node": 1, "source_pin": "out", "target_node": 3, "target_pin": "source"},
                      {"source_node": 2, "source_pin": "out", "target_node": 3, "target_pin": "value"},
                      {"source_node": 3, "source_pin": "out", "target_node": 4, "target_pin": "out"}]}
        call = {"node": "assignment", "display_name": "Set", "node_class": "NiagaraNodeAssignment",
                "function_script": "local.Set", "selected_script_version": None}
        stage = {"nodes": [
            {"object": "input", "export_index": 1, "class": "NiagaraNodeInput", "pins": []},
            {"object": "assignment", "export_index": 2, "class": "NiagaraNodeAssignment",
             "source_properties": {"AssignmentTargets": {"count": 1, "items": [{"name": "Particles.Size"}]},
                "AssignmentDefaultValues": {"count": 1, "items": [""]},
                "FunctionScript": {"object": "local.Set"}}, "pins": [pin("map", "InputMap", "input", m)]},
            {"object": "override", "export_index": 3, "class": "NiagaraNodeParameterMapSet",
             "pins": [pin("map", "Source", "input", m)]},
            {"object": "init", "export_index": 4, "class": "NiagaraNodeFunctionCall",
             "pins": [pin("map", "InputMap", "input", m)]}],
            "function_calls": [call], "edges": [
                {"source_node": 1, "source_pin": "out", "target_node": 2, "target_pin": "map"},
                {"source_node": 2, "source_pin": "out", "target_node": 3, "target_pin": "map"},
                {"source_node": 3, "source_pin": "out", "target_node": 4, "target_pin": "map"}],
            "typed_assignments": [{"target_node": 3, "target_name": "Init.Size",
                "source_kind": "LINKED_PARAMETER_READ", "source_parameter": "Particles.Size"}]}
        graphs = {"local.Set|None": graph}
        params = {"InputMap": {"Particles.Size": 999, "User.Tint": 1, "Module.Particles.Size": 88}}
        before = copy.deepcopy(params)
        self.assertEqual(evaluate_assignment_call(stage, call, params, assignment_graphs=graphs), {"Particles.Size": 3})
        init = {"node": "init", "display_name": "Init"}
        result = bind_callsite_parameters(stage, init, params, assignment_graphs=graphs)
        self.assertEqual(result["Module.Size"], 3)
        self.assertEqual(result["InputMap"]["Particles.Size"], 3)
        self.assertEqual(params, before)
        # Same body through the existing nested graph executor, with exact
        # Module alias entry/exit and restoration of the outer Module scope.
        parent = {"schema": "solum.niagara-versioned-graph-ir/v1", "status": "STRUCTURAL_IR_ONLY",
            "executable": False, "nodes": [
                {"id": 1, "kind": "NiagaraNodeInput", "source_properties": {"Input": {"name": "InputMap"}},
                 "pins": [pin("out", "Input", "output", m)]},
                {"id": 2, "kind": "NiagaraNodeAssignment", "function_script": "local.Set",
                 "selected_script_version": None, "function_display_name": "Set",
                 "pins": [pin("map", "InputMap", "input", m), pin("out", "OutputMap", "output", m)]},
                {"id": 3, "kind": "NiagaraNodeOutput", "pins": [pin("out", "OutputMap", "input", m)]}],
            "edges": [{"source_node": 1, "source_pin": "out", "target_node": 2, "target_pin": "map"},
                      {"source_node": 2, "source_pin": "out", "target_node": 3, "target_pin": "out"}]}
        nested = evaluate_graph(parent, {"InputMap": {"Set.Particles.Size": 9,
            "Module.Particles.Size": 88}}, function_graphs={"local.Set": {"graph": graph}})
        self.assertEqual(nested["Particles.Size"], 9)
        self.assertEqual(nested["Module.Particles.Size"], 88)
        self.assertEqual(evaluate_graph(parent, {"InputMap": {"Module.Particles.Size": 88}},
            function_graphs={"local.Set": {"graph": graph}})["Particles.Size"], 3)
        stage["rapid_iteration_parameters"] = [{"name": "Emitter.Set.Particles.Size", "value": 5}]
        self.assertEqual(evaluate_assignment_call(stage, call, params, assignment_graphs=graphs), {"Particles.Size": 5})
        stage["rapid_iteration_parameters"][0]["value"] = (1, 2)
        with self.assertRaisesRegex(ValueError, "VALUE_TYPE_MISMATCH"):
            evaluate_assignment_call(stage, call, params, assignment_graphs=graphs)
        stage["rapid_iteration_parameters"][0]["value"] = float("nan")
        with self.assertRaisesRegex(ValueError, "NUMERIC_NONFINITE"):
            evaluate_assignment_call(stage, call, params, assignment_graphs=graphs)
        stage["rapid_iteration_parameters"][0]["value"] = 5
        with self.assertRaisesRegex(ValueError, "WRITES_UNLOWERED"):
            evaluate_assignment_call(stage, call)
        bad = copy.deepcopy(graph)
        bad["source_identity"] = "other"
        with self.assertRaisesRegex(ValueError, "GRAPH_IDENTITY_MISMATCH"):
            evaluate_assignment_call(stage, call, assignment_graphs={"local.Set|None": bad})
        bad = copy.deepcopy(graph)
        bad["version_mode"] = "SERIALIZED_SELECTED"
        with self.assertRaisesRegex(ValueError, "GRAPH_VERSION_MISMATCH"):
            evaluate_assignment_call(stage, call, assignment_graphs={"local.Set|None": bad})
        # A generated default may read an Engine constant. Absence of actual
        # context must not execute the Get's autogenerated numeric default.
        engine_graph = copy.deepcopy(graph)
        engine_graph["nodes"].insert(1, {"id": 5, "kind": "NiagaraNodeInput",
            "source_properties": {"Input": {"name": "Begin Defaults"},
                "Usage": "ENiagaraInputNodeUsage::TranslatorConstant"},
            "pins": [pin("out", "Input", "output", m)]})
        engine_graph["nodes"].insert(2, {"id": 6, "kind": "NiagaraNodeParameterMapGet",
            "default_pin_bindings": {"out": "default"}, "pins": [pin("source", "Source", "input", m),
                pin("out", "Engine.DeltaTime", "output", f), pin("default", "None", "input", f, "0")]})
        engine_graph["edges"].extend([
            {"source_node": 5, "source_pin": "out", "target_node": 6, "target_pin": "source"},
            {"source_node": 6, "source_pin": "out", "target_node": 2, "target_pin": "default"}])
        with self.assertRaisesRegex(ValueError, "ENGINE_CONTEXT_MISSING:Engine.DeltaTime"):
            evaluate_graph(engine_graph, {})
        self.assertEqual(evaluate_graph(engine_graph, {"InputMap": {"Engine.DeltaTime": 0.016}})[
            "Particles.Size"], 0.016)
        # An override prunes the Engine-default branch and does not demand it.
        self.assertEqual(evaluate_graph(engine_graph, {"Module.Particles.Size": 4})["Particles.Size"], 4)
        stage["nodes"][1]["source_properties"]["AssignmentTargets"]["items"][0]["name"] = "Wrong"
        with self.assertRaisesRegex(ValueError, "GRAPH_TARGETS_MISMATCH"):
            evaluate_assignment_call(stage, call, assignment_graphs=graphs)

    def test_deferred_binding_rejects_only_when_selected_branch_reads_it(self):
        m = {"object": "/Script/Niagara.NiagaraParameterMap"}
        f = {"object": "/Script/Niagara.NiagaraFloat"}
        def pin(ident, name, direction, typ, literal=None):
            return {"id": ident, "name": name, "direction": direction,
                    "type": typ, "literal": literal}
        graph = {"schema": "solum.niagara-versioned-graph-ir/v1",
                 "status": "STRUCTURAL_IR_ONLY", "executable": False, "nodes": [
            {"id": 1, "kind": "NiagaraNodeInput", "source_properties": {
                "Input": {"name": "InputMap"}}, "pins": [pin("map", "Map", "output", m)]},
            {"id": 2, "kind": "NiagaraNodeParameterMapGet",
             "default_pin_bindings": {"value": "default"}, "pins": [
                pin("source", "Source", "input", m), pin("default", "None", "input", f, "99"),
                pin("value", "Module.Hue", "output", f)]},
            {"id": 3, "kind": "NiagaraNodeStaticSwitch", "switch_parameter": "AdjustHue",
             "pins": [pin("yes", "Result if true", "input", f),
                      pin("no", "Result if false", "input", f, "0"),
                      pin("out", "Result", "output", f)]},
            {"id": 4, "kind": "NiagaraNodeOutput", "pins": [
                pin("out", "Result", "input", f)]}], "edges": [
            {"source_node": 1, "source_pin": "map", "target_node": 2, "target_pin": "source"},
            {"source_node": 2, "source_pin": "value", "target_node": 3, "target_pin": "yes"},
            {"source_node": 3, "source_pin": "out", "target_node": 4, "target_pin": "out"}]}
        call = {"display_name": "InitializeParticle001"}
        stage = {"rapid_iteration_parameters": [
            {"name": "Emitter.InitializeParticle001.Hue", "value": 5},
            {"name": "Emitter.InitializeParticle.Hue", "value": 7}],
            "typed_assignments": [{"target_name": "InitializeParticle001.Hue",
                                   "source_kind": "LINKED_DYNAMIC_INPUT"}]}
        with self.assertRaisesRegex(ValueError, "DYNAMIC_INPUT_UNLOWERED"):
            bind_callsite_parameters(stage, call)
        params = bind_callsite_parameters(stage, call, defer_unresolved=True)
        self.assertIsInstance(params["Module.Hue"], UnresolvedCallInput)
        self.assertEqual(evaluate_graph(graph, params, {"AdjustHue": False}), {"Result": 0})
        # Active unknown is neither the rapid value (5) nor the source default (99).
        with self.assertRaisesRegex(ValueError,
                "CALL_DYNAMIC_INPUT_UNLOWERED:InitializeParticle001.Hue"):
            evaluate_graph(graph, params, {"AdjustHue": True})
        with self.assertRaisesRegex(ValueError, "DYNAMIC_INPUT_UNLOWERED"):
            module_constant_input(graph, params, "Module.Hue")
        with self.assertRaises(TypeError):
            json.dumps(params)  # A pending input cannot silently become recipe data.
        self.assertEqual(evaluate_graph(graph,
            {**params, "InputMap": {"Module.Hue": 3}}, {"AdjustHue": True}), {"Result": 3})

    def test_default_pin_is_guid_bound_and_overridden_before_evaluation(self):
        m = {"object": "/Script/Niagara.NiagaraParameterMap"}
        f = {"object": "/Script/Niagara.NiagaraFloat"}
        def pin(ident, name, direction, typ, literal=None):
            return {"id": ident, "name": name, "direction": direction,
                    "type": typ, "literal": literal}
        graph = {"schema": "solum.niagara-versioned-graph-ir/v1",
                 "status": "STRUCTURAL_IR_ONLY", "executable": False, "nodes": [
            {"id": 1, "kind": "NiagaraNodeInput", "source_properties": {
                "Input": {"name": "InputMap"}}, "pins": [pin("map", "Map", "output", m)]},
            # Must NOT execute this absent-source default when Module.Value is set.
            {"id": 2, "kind": "NiagaraNodeFunctionCall", "function_script": "/Missing",
             "pins": [pin("fallback", "Result", "output", f)]},
            {"id": 3, "kind": "NiagaraNodeParameterMapGet",
             "default_pin_bindings": {"value": "default"}, "pins": [
                pin("source", "Source", "input", m), pin("default", "None", "input", f),
                pin("unused", "None", "input", f, "999"),
                pin("value", "Module.Value", "output", f)]},
            {"id": 4, "kind": "NiagaraNodeOutput", "pins": [
                pin("result", "Result", "input", f)]}], "edges": [
            {"source_node": 1, "source_pin": "map", "target_node": 3, "target_pin": "source"},
            {"source_node": 2, "source_pin": "fallback", "target_node": 3, "target_pin": "default"},
            {"source_node": 3, "source_pin": "value", "target_node": 4, "target_pin": "result"}]}
        self.assertEqual(evaluate_graph(graph, {"Module.Value": 3}), {"Result": 3})
        # The actual function InputMap wins over an outer same-name value.
        self.assertEqual(evaluate_graph(graph, {"InputMap": {"Module.Value": 7},
                                              "Module.Value": 3}), {"Result": 7})
        with self.assertRaisesRegex(ValueError, "FUNCTION_SOURCE_MISSING"):
            evaluate_graph(graph, {})
        graph["edges"].pop(1)
        graph["nodes"][2]["pins"][1]["literal"] = "2.5"
        self.assertEqual(evaluate_graph(graph, {}), {"Result": 2.5})
        # Permuting pins does not select the other default (999).
        graph["nodes"][2]["pins"].reverse()
        self.assertEqual(evaluate_graph(graph, {}), {"Result": 2.5})
        graph["nodes"][2].pop("default_pin_bindings")
        with self.assertRaisesRegex(ValueError, "PARAMETER_MISSING"):
            evaluate_graph(graph, {})

    def test_real_ue511_vector_replication_source_identity_and_values(self):
        path = Path("/storage/emulated/0/Download/SOLUM_VFX_DONORS/ue51_builtin_selected/"
                    "DynamicInputs/TypeConversions/VectorFromFloat.uasset")
        if not path.is_file():
            self.skipTest("exact official UE5.1.1 VectorFromFloat package unavailable")
        self.assertEqual(hashlib.sha1(path.read_bytes()).hexdigest(),
                         "9aab2e7b7c09cfa18f2894e6a9935b66355a6dc9")
        graph = compile_graph_contract(export_niagara_contract(path),
            "/Niagara/DynamicInputs/TypeConversions/VectorFromFloat.VectorFromFloat", None)
        self.assertEqual(graph["selected_version"], "826a2d4a-4a2aa857-e8f1f280-36d657c4")
        self.assertEqual(graph["node_count"], 4)
        for value in (-2.5, 0.0, 3.75):
            self.assertEqual(evaluate_graph(graph, {"Module.Value": value}),
                             {"Vec3": (value, value, value)})

    def test_real_ue50_nested_random_uses_source_script_context(self):
        source = Path("/storage/emulated/0/Download/SOLUM_VFX_DONORS/"
                      "ue50_builtin_selected/Functions/V2/CalculateRandomRangeFloat.uasset")
        if not source.is_file():
            self.skipTest("exact UE5.0 nested random source unavailable")
        graph = compile_module_source(source,
            "/Niagara/Functions/V2/CalculateRandomRangeFloat.CalculateRandomRangeFloat",
            None, hashlib.sha256(source.read_bytes()).hexdigest())
        switches = resolve_compiler_static_switches(
            graph, "ENiagaraScriptUsage::ParticleSpawnScriptInterpolated", determinism=False)
        self.assertEqual(switches, {31: "Particle", 38: "Spawn",
                                    39: "Particle", 40: "Particle", 32: False})
        with self.assertRaisesRegex(ValueError, "DETERMINISM_UNVERIFIED"):
            resolve_compiler_static_switches(graph,
                "ENiagaraScriptUsage::ParticleSpawnScriptInterpolated")
        with self.assertRaisesRegex(ValueError, "SCRIPT_USAGE_UNVERIFIED"):
            resolve_compiler_static_switches(graph, "ENiagaraScriptUsage::Unknown")

    def test_source_usage_selector_does_not_evaluate_other_contexts(self):
        f = {"object": "/Script/Niagara.NiagaraFloat"}
        graph = {"schema": "solum.niagara-versioned-graph-ir/v1",
                 "status": "STRUCTURAL_IR_ONLY", "executable": False, "nodes": [
            {"id": 1, "kind": "NiagaraNodeFunctionCall", "function_script": "/Missing",
             "pins": [{"id": "bad", "name": "Result", "direction": "output", "type": f}]},
            {"id": 2, "kind": "NiagaraNodeUsageSelector", "pins": [
                {"id": "p", "name": "Result if Particle", "direction": "input", "type": f, "literal": "3"},
                {"id": "e", "name": "Result if Emitter", "direction": "input", "type": f, "literal": "5"},
                {"id": "s", "name": "Result if System", "direction": "input", "type": f},
                {"id": "out", "name": "Result", "direction": "output", "type": f}]},
            {"id": 3, "kind": "NiagaraNodeOutput", "pins": [
                {"id": "out", "name": "Result", "direction": "input", "type": f}]}],
            "edges": [{"source_node": 1, "source_pin": "bad", "target_node": 2, "target_pin": "s"},
                      {"source_node": 2, "source_pin": "out", "target_node": 3, "target_pin": "out"}]}
        for usage, expected in (("ParticleSpawnScriptInterpolated", 3),
                                ("ParticleUpdateScript", 3), ("ParticleEventScript", 3),
                                ("EmitterSpawnScript", 5)):
            switches = resolve_compiler_static_switches(graph, "ENiagaraScriptUsage::" + usage)
            self.assertEqual(evaluate_graph(graph, {}, switches), {"Result": expected})
        switches = resolve_compiler_static_switches(graph, "ENiagaraScriptUsage::SystemUpdateScript")
        with self.assertRaisesRegex(ValueError, "FUNCTION_SOURCE_MISSING"):
            evaluate_graph(graph, {}, switches)

    def test_real_simulation_position_requires_explicit_local_world_truth(self):
        root = Path("/storage/emulated/0/Download/SOLUM_VFX_DONORS")
        for ue, version in (("ue50", None),
                            ("ue51", "5e5c52f5-4019f23c-552181aa-77342473")):
            with self.subTest(ue=ue):
                source = root / (ue + "_builtin_selected/Functions/Localspace/SimulationPosition.uasset")
                if not source.is_file():
                    self.skipTest("exact SimulationPosition source unavailable")
                graph = compile_module_source(source,
                    "/Niagara/Functions/Localspace/SimulationPosition.SimulationPosition",
                    version, hashlib.sha256(source.read_bytes()).hexdigest())
                usage = "ENiagaraScriptUsage::ParticleSpawnScriptInterpolated"
                with self.assertRaisesRegex(ValueError, "LOCAL_SPACE_UNVERIFIED"):
                    resolve_compiler_static_switches(graph, usage)
                switches = resolve_compiler_static_switches(graph, usage, local_space=True)
                output = "OutPosition" if ue == "ue50" else "SimulationPosition"
                self.assertEqual(evaluate_graph(graph, {"Engine.Owner.Position": (11, 22, 33)}, switches),
                                 {output: (0.0, 0.0, 0.0)})
                switches = resolve_compiler_static_switches(graph, usage, local_space=False)
                self.assertEqual(evaluate_graph(graph, {"Engine.Owner.Position": (11, 22, 33)}, switches),
                                 {output: (11, 22, 33)})
                if ue == "ue51":
                    with self.assertRaisesRegex(ValueError, "FUNCTION_INPUT_MISSING"):
                        evaluate_graph(graph, {}, switches)
                else:
                    # UE5.0 reads the actual Engine constant via a MapGet;
                    # its editor default is NOT runtime world-position truth.
                    with self.assertRaisesRegex(ValueError, "ENGINE_CONTEXT_MISSING:Engine.Owner.Position"):
                        evaluate_graph(graph, {}, switches)

    def test_real_ue50_initialize_v2_callsite_switches(self):
        root = Path("/storage/emulated/0/Download/SOLUM_VFX_DONORS")
        summary_path = root / ("translated/_matrix_cache/Heal/"
            "ef5decd2ffebd940b1c9ef7f98542ce35674d22b98ed3b8025ad2d308d9f6e13"
            ".niagara.summary.json")
        graph_path = root / ("translated/ue50_selected/shared_graphs/"
                             "01c984be5b3a76e854fa1e55.json")
        enum_root = root / "ue50_builtin_selected/Enums"
        if not all(path.is_file() for path in (
                summary_path, graph_path,
                enum_root / "Ribbons/ENiagara_UnsetDirectSet.uasset")):
            self.skipTest("exact UE5.0 initializer source and enums unavailable")
        from ueassettool.motion_plan import plan_motion
        motion = plan_motion(json.loads(summary_path.read_text()))
        emitter = "None.Vfx_Antidote.NE_PointLocatio"
        spawn = next(row for row in motion["stages"] if row["script"] ==
                     motion["emitter_stage_scripts"][emitter]["spawn"])
        call = next(row for row in spawn["function_calls"] if
                    (row.get("function_script") or "").endswith(
                        "/V2/InitializeParticle.InitializeParticle"))
        graph = json.loads(graph_path.read_text())["graph"]
        switches = resolve_callsite_static_switches(graph, call, enum_root)
        self.assertEqual(len(switches), 20)
        self.assertEqual(switches["Sprite Size Mode"], "Uniform")
        self.assertEqual(switches["Position Mode"], "Simulation Position")

    def test_enum_switch_uses_pinned_asset_labels_not_branch_order(self):
        root = Path("/storage/emulated/0/Download/SOLUM_VFX_DONORS/"
                    "ue51_builtin_selected/Enums")
        if not (root / "ENiagara_SizeScaleMode.uasset").is_file():
            self.skipTest("pinned UE5.1 enum asset unavailable")
        graph = {"source_identity": "/Niagara/Test.Test", "selected_version": "version-a",
                 "nodes": [{"kind": "NiagaraNodeStaticSwitch",
                            "switch_parameter": "Sprite Size Mode",
                            "source_properties": {"SwitchTypeData": {"properties": [
                                {"name": "Enum", "value": {"object":
                                 "/Niagara/Enums/ENiagara_SizeScaleMode.ENiagara_SizeScaleMode"}}]}},
                            "pins": [{"direction": "output", "name": "Map"},
                                     {"direction": "input", "name": "Map if Random Uniform"},
                                     {"direction": "input", "name": "Map if Uniform"}]}]}
        call = {"function_script": "/Niagara/Test.Test",
                "selected_script_version": "version-a",
                "input_pins": [{"name": "Sprite Size Mode", "literal": "NewEnumerator3"}]}
        self.assertEqual(resolve_callsite_static_switches(graph, call, root),
                         {"Sprite Size Mode": "Uniform"})
        call["selected_script_version"] = "other-version"
        with self.assertRaisesRegex(ValueError, "VERSION_MISMATCH"):
            resolve_callsite_static_switches(graph, call, root)

    def test_typed_enum_literal_preserves_identity_until_source_resolution(self):
        pin = {"name": "Randomness Mode", "literal": "NewEnumerator0",
               "type": {"category": "Enum", "object":
                        "/Niagara/Enums/ENiagaraRandomnessMode.ENiagaraRandomnessMode"}}
        self.assertEqual(_literal(pin), "NewEnumerator0")
        pin["literal"] = "invented"
        with self.assertRaisesRegex(ValueError, "ENUM_LITERAL_UNSUPPORTED"):
            _literal(pin)

    def test_real_ue50_vector_from_float_replicates_scalar_to_xyz(self):
        source = Path("/storage/emulated/0/Download/SOLUM_VFX_DONORS/"
                      "ue50_builtin_selected/DynamicInputs/TypeConversions/"
                      "VectorFromFloat.uasset")
        if not source.is_file():
            self.skipTest("exact UE5.0 VectorFromFloat package unavailable")
        graph = compile_graph_contract(export_niagara_contract(source),
            "/Niagara/DynamicInputs/TypeConversions/"
            "VectorFromFloat.VectorFromFloat", None)
        self.assertEqual(graph["selected_version"],
                         "826a2d4a-4a2aa857-e8f1f280-36d657c4")
        self.assertEqual(evaluate_graph(graph, {"Module.Value": 0.25})["Vec3"],
                         (0.25, 0.25, 0.25))

    def test_real_ue50_spawnrate_carries_remainder_across_frames(self):
        source = Path("/storage/emulated/0/Download/SOLUM_VFX_DONORS/"
                      "ue50_builtin_selected/Modules/Emitter/SpawnRate.uasset")
        if not source.is_file():
            self.skipTest("exact UE5.0 SpawnRate package unavailable")
        graph = compile_graph_contract(export_niagara_contract(source),
            "/Niagara/Modules/Emitter/SpawnRate.SpawnRate", None)
        self.assertEqual(graph["selected_version"],
                         "649c92bd-4730379c-14ec1a88-c14a4c1c")
        state = {"Module.SpawnRate": 10.0,
                 "Transient.ScalabilityEmitterSpawnCountScale": 1.0,
                 "Engine.Emitter.SpawnCountScale": 1.0,
                 "Emitter.Module.SpawnRemainder": 0.0,
                 "Engine.DeltaTime": 1 / 60,
                 "Emitter.LoopedAge": 0.0,
                 "Module.SpawnGroup": 0,
                 "Module.Spawn Probability": 1.0}
        counts = []
        for frame in range(12):
            state["Emitter.LoopedAge"] = frame / 60
            state = evaluate_graph(graph, state,
                {"Use Spawn Probability": False, "Scale Spawn Count": False})
            info = state["Emitter.Module.SpawnOutputInfo"]
            counts.append(info["Count"])
            self.assertAlmostEqual(info["IntervalDt"], 0.1)
            self.assertEqual(state["Output.Module.HasSpawnedThisFrame"],
                             info["Count"] > 0)
        self.assertEqual(counts, [0, 0, 0, 0, 0, 0, 1, 0, 0, 0, 0, 0])
        self.assertAlmostEqual(state["Emitter.Module.SpawnRemainder"], 1.0)

    def test_real_ue50_rate_and_burst_produce_independent_spawn_infos(self):
        root = Path("/storage/emulated/0/Download/SOLUM_VFX_DONORS")
        rate_package = root / "ue50_builtin_selected/Modules/Emitter/SpawnRate.uasset"
        burst_graph = root / ("translated/ue50_selected/shared_graphs/"
                              "d3bd54c39aa8761ee9057702.json")
        if not rate_package.is_file() or not burst_graph.is_file():
            self.skipTest("exact UE5.0 emission source unavailable")
        rate = compile_graph_contract(export_niagara_contract(rate_package),
            "/Niagara/Modules/Emitter/SpawnRate.SpawnRate", None)
        burst = json.loads(burst_graph.read_text())["graph"]
        rate_state = {"Module.SpawnRate": 10.0,
                      "Transient.ScalabilityEmitterSpawnCountScale": 1.0,
                      "Engine.Emitter.SpawnCountScale": 1.0,
                      "Emitter.Module.SpawnRemainder": 0.0,
                      "Engine.DeltaTime": 1 / 60,
                      "Emitter.LoopedAge": 0.0,
                      "Module.SpawnGroup": 0,
                      "Module.Spawn Probability": 1.0}
        burst_common = {"Module.Spawn Count": 1,
                        "Module.Spawn Time": 0.0,
                        "Engine.DeltaTime": 1 / 60,
                        "Module.Spawn Group": 0,
                        "Module.Spawn Probability": 1.0,
                        "Transient.ScalabilityEmitterSpawnCountScale": 1.0,
                        "Engine.Emitter.SpawnCountScale": 1.0,
                        "Emitter.LoopCount": 0,
                        "Module.Loop Count Limit": 1,
                        "Transient.SpawningbCanEverSpawn": True}
        combined = []
        for frame in range(12):
            age = frame / 60
            rate_state["Emitter.LoopedAge"] = age
            rate_state = evaluate_graph(rate, rate_state,
                {"Use Spawn Probability": False, "Scale Spawn Count": False})
            burst_state = evaluate_graph(burst,
                {**burst_common, "Module.Age": age, "Emitter.LoopedAge": age},
                {"Use Spawn Probability": False, "UseLoopCountLimit": False})
            rate_info = rate_state["Emitter.Module.SpawnOutputInfo"]
            burst_info = burst_state["Emitter.Module.SpawnBurst"]
            combined.append((rate_info["Count"], burst_info["Count"]))
        self.assertEqual(combined,
            [(0, 0), (0, 1), (0, 0), (0, 0), (0, 0), (0, 0),
             (1, 0), (0, 0), (0, 0), (0, 0), (0, 0), (0, 0)])

    def test_real_ue51_warrior_selected_burst_version_birth_window(self):
        root = Path("/storage/emulated/0/Download/SOLUM_VFX_DONORS/"
                    "ue51_builtin_selected/Modules/Emitter")
        source = root / "SpawnBurst_Instantaneous.uasset"
        if not source.is_file():
            self.skipTest("exact UE5.1 Warrior burst source unavailable")
        graph = compile_graph_contract(export_niagara_contract(source),
            "/Niagara/Modules/Emitter/SpawnBurst_Instantaneous.SpawnBurst_Instantaneous",
            "2bf98148-4c8c7d22-b0e909bb-fe8aac7d")
        self.assertEqual(graph["version_mode"], "SERIALIZED_SELECTED")
        common = {"Module.Spawn Count": 1, "Module.Spawn Time": 0.0,
                  "Engine.DeltaTime": 1 / 60, "Module.Spawn Group": 0,
                  "Module.Spawn Probability": 1.0,
                  "Transient.ScalabilityEmitterSpawnCountScale": 1.0,
                  "Engine.Emitter.SpawnCountScale": 1.0,
                  "Emitter.LoopCount": 0, "Module.Loop Count Limit": 1,
                  "Transient.SpawningbCanEverSpawn": True}
        for frame, expected in ((0, 0), (1, 1), (2, 0), (6, 0)):
            age = frame / 60
            result = evaluate_graph(graph,
                {**common, "Module.Age": age, "Emitter.LoopedAge": age},
                {"Use Spawn Probability": False, "UseLoopCountLimit": False})
            self.assertEqual(result["Emitter.Module.SpawnBurst"]["Count"], expected)

    def test_source_spawnrate_numeric_operator_bundle(self):
        self.assertEqual(_operator("Numeric::OneMinus", {"A": 0.25}), 0.75)
        self.assertEqual(_operator("Numeric::Floor", {"A": (-0.25, 2.9)}), (-1, 2))
        self.assertEqual(_operator("Numeric::Rcp", {"A": (2.0, 4.0)}), (0.5, 0.25))
        self.assertEqual(_operator("Numeric::Madd", {"A": 2.0, "B": (3.0, 4.0),
                                                     "C": 1.0}), (7.0, 9.0))
        with self.assertRaisesRegex(ValueError, "MODULE_EVAL_RECIPROCAL_ZERO"):
            _operator("Numeric::Rcp", {"A": 0.0})
        with self.assertRaisesRegex(ValueError, "MODULE_EVAL_OP_ARITY_UNSUPPORTED"):
            _operator("Numeric::Madd", {"A": 2.0, "B": 3.0})

    def test_source_matrix_transform_uses_ue_row_vector_and_distinguishes_position(self):
        self.assertAlmostEqual(_operator('Numeric::TWO_PI',{}),2*math.pi)
        self.assertAlmostEqual(_operator('Numeric::Sine',{'Angle':.25,'Period':1.}),1.)
        self.assertAlmostEqual(_operator('Numeric::Cosine',{'Angle':.25,'Period':1.}),0.)
        self.assertEqual(_operator('Numeric::Dot',{'A':(1.,2.,3.),'B':(4.,5.,6.)}),32.)
        self.assertEqual(_operator('Numeric::Length',{'A':(3.,4.,0.)}),5.)
        self.assertEqual(_operator('Numeric::Sqrt',{'A':(4.,9.)}),(2.,3.))
        with self.assertRaisesRegex(ValueError,'MODULE_EVAL_PERIODIC_DOMAIN_INVALID'):
            _operator('Numeric::Sine',{'Angle':1.,'Period':0.})
        matrix=((0.,1.,0.,0.),(-2.,0.,0.,0.),(0.,0.,3.,0.),(10.,20.,30.,1.))
        args={'M':matrix,'V':(1.,2.,3.)}
        self.assertEqual(_operator('Matrix::TransformVector',args),(-4.,1.,9.))
        self.assertEqual(_operator('Matrix::TransformPosition',args),(6.,21.,39.))
        with self.assertRaisesRegex(ValueError,'MODULE_EVAL_MATRIX_SHAPE_INVALID'):
            _operator('Matrix::TransformVector',{'M':matrix,'V':(1.,2.)})
        with self.assertRaisesRegex(ValueError,'MODULE_EVAL_MATRIX_ROWS_INVALID'):
            _operator('Matrix::TransformVector',{'M':matrix[:3],'V':(1.,2.,3.)})

    def test_real_ue50_deactivation_graph_latches_and_fades_after_owner_stop(self):
        root = Path("/storage/emulated/0/Download/SOLUM_VFX_DONORS")
        custom = root / ("packages/portal_and_savepoint_vfx_5_4/payload/"
                         "Portal and SavePoint VFX 5.4/PortalVFX/__GenericSource/NE/"
                         "NMS_infiniteDeactivate.uasset")
        saturate = root / "ue50_builtin_selected/Functions/Math/SaturateFloat.uasset"
        if not custom.is_file() or not saturate.is_file():
            self.skipTest("exact UE5.0 deactivation source packages unavailable")
        graph = compile_graph_contract(export_niagara_contract(custom),
            "/Game/PortalVFX/__GenericSource/NE/"
            "NMS_infiniteDeactivate.NMS_infiniteDeactivate", None)
        child = compile_graph_contract(export_niagara_contract(saturate),
            "/Niagara/Functions/Math/SaturateFloat.SaturateFloat", None)
        # UE5.0 selected CPUSim/Particle branches in this exact source graph;
        # no visual or native runtime parity is implied by this host trace.
        functions = {child["source_identity"]: {
            "graph": child, "switches": {7: "CPUSim", 8: "Particle"}}}
        state = {"Engine.Time": 0.0, "Engine.Owner.ExecutionState": "Active",
                 "Particles.DeactivateTime": 0.0,
                 "Particles.GotDeactivate?": False,
                 "Module.New ENiagara Execution State001": "Active",
                 "Module.FadeDuration": 1.0}
        for time, owner, latched, fade, alive in (
                (0.0, "Active", False, 0.0, True),
                (1.9, "Active", False, 0.0, True),
                (2.0, "Inactive", True, 0.0, True),
                (2.5, "Inactive", True, 0.5, True),
                (3.0, "Inactive", True, 1.0, True),
                (3.01, "Inactive", True, 1.0, False)):
            state["Engine.Time"] = time
            state["Engine.Owner.ExecutionState"] = owner
            state = evaluate_graph(graph, state, function_graphs=functions)
            self.assertIs(state["Particles.GotDeactivate?"], latched)
            self.assertAlmostEqual(state["Output.Module.FadeValue"], fade)
            self.assertIs(state["DataInstance.Alive"], alive)
            if latched:
                self.assertEqual(state["Particles.DeactivateTime"], 2.0)

    def test_real_ue50_portal_and_heal_burst_birth_windows_match(self):
        root = Path("/storage/emulated/0/Download/SOLUM_VFX_DONORS/translated/ue50_selected/shared_graphs")
        names = ("d3bd54c39aa8761ee9057702", "986fcfae8227b0129782f4f3")
        if not all((root / (name + ".json")).is_file() for name in names):
            self.skipTest("exact UE5.0 Portal/Heal graphs unavailable")
        common = {"Module.Spawn Count": 1, "Module.Spawn Time": 0.0,
                  "Engine.DeltaTime": 1 / 60, "Module.Spawn Group": 0,
                  "Module.Spawn Probability": 1.0,
                  "Transient.ScalabilityEmitterSpawnCountScale": 1.0,
                  "Engine.Emitter.SpawnCountScale": 1.0}
        for name in names:
            graph = json.loads((root / (name + ".json")).read_text())["graph"]
            self.assertEqual(graph["version_mode"], "SERIALIZED_SELECTED")
            for age, expected in ((0.0, False), (1 / 60, True), (2 / 60, False)):
                values = {**common, "Module.Age": age,
                          "Emitter.LoopCount": 0, "Module.Loop Count Limit": 1,
                          "Emitter.LoopedAge": age,
                          "Transient.SpawningbCanEverSpawn": True}
                result = evaluate_graph(graph, values,
                    {"Use Spawn Probability": False, "UseLoopCountLimit": False})
                self.assertIs(result["Output.Module.HasSpawnedThisFrame"], expected)
                self.assertEqual(result["Emitter.Module.SpawnBurst"]["Count"],
                                 1.0 if expected else 0.0)

    def test_real_ue50_heal_particle_dies_at_lifetime_boundary(self):
        path = Path("/storage/emulated/0/Download/SOLUM_VFX_DONORS/translated/ue50_selected/shared_graphs/d116463b29fa8d42c0760abc.json")
        if not path.is_file():
            self.skipTest("exact UE5.0 Heal ParticleState graph unavailable")
        graph = json.loads(path.read_text())["graph"]
        self.assertEqual(graph["selected_version"],
                         "ae768863-410258ab-bb1aca98-a10435b9")
        state = {"Engine.DeltaTime": 1 / 60, "Particles.Age": 0.0,
                 "Particles.Lifetime": 1.0, "DataInstance.Alive": True,
                 "Module.DeltaTime": 1 / 60, "Module.Lifetime": 1.0,
                 "Module.Loop Particles Lifetime": False,
                 "Module.Let Infinitely Lived Particles Die When Emitter Deactivates": False,
                 "Emitter.ExecutionState": "Active", "System.ExecutionState": "Active",
                 "Transient.FirstFrame": True}
        for frame in range(1, 61):
            state = evaluate_graph(graph, state,
                {"Kill Particles When Lifetime Has Elapsed": True})
            if frame == 59:
                self.assertIs(state["DataInstance.Alive"], True)
        self.assertIs(state["DataInstance.Alive"], False)
        self.assertAlmostEqual(state["Particles.NormalizedAge"], 1.0)

    def test_real_ue50_portal_particle_alive_branch_independent_of_saturate(self):
        path = Path("/storage/emulated/0/Download/SOLUM_VFX_DONORS/translated/ue50_selected/shared_graphs/4b14a15d2c222e97f4c45c45.json")
        if not path.is_file():
            self.skipTest("exact UE5.0 Portal ParticleState graph unavailable")
        graph = json.loads(path.read_text())["graph"]
        self.assertEqual(graph["selected_version"],
                         "5257d106-49130170-9e7d6b92-13dee327")
        # The only unsupported nested SaturateFloat feeds NormalizedAge, not
        # Alive. A projection proves the latter without pretending the full
        # selected module or its normalized-age output is executable.
        state = {"Engine.DeltaTime": 1 / 60, "Particles.Age": 0.0,
                 "Particles.Lifetime": 1.0, "DataInstance.Alive": True,
                 "Module.DeltaTime": 1 / 60, "Module.Lifetime": 1.0,
                 "Module.Loop Particles Lifetime": False,
                 "Module.Let Infinitely Lived Particles Die When Emitter Deactivates": False,
                 "Emitter.ExecutionState": 1, "System.ExecutionState": 1,
                 "Transient.FirstFrame": True}
        for frame in range(1, 61):
            state = evaluate_graph(graph, state,
                {"Kill Particles When Lifetime Has Elapsed": True},
                omit_independent_fields={"Particles.NormalizedAge"})
            self.assertNotIn("Particles.NormalizedAge", state)
            if frame == 59:
                self.assertIs(state["DataInstance.Alive"], True)
        self.assertIs(state["DataInstance.Alive"], False)
        self.assertAlmostEqual(state["Particles.Age"], 1.0)

    def test_real_ue50_portal_particle_state_lifetime_switch_changes_alive(self):
        path = Path("/storage/emulated/0/Download/SOLUM_VFX_DONORS/translated/ue50_selected/shared_graphs/4b14a15d2c222e97f4c45c45.json")
        if not path.is_file():
            self.skipTest("exact UE5.0 Portal ParticleState graph unavailable")
        graph = json.loads(path.read_text())["graph"]
        state = {"Engine.DeltaTime": 1 / 60, "Particles.Age": 1.0,
                 "Particles.Lifetime": 1.0, "DataInstance.Alive": True,
                 "Module.DeltaTime": 1 / 60, "Module.Lifetime": 1.0,
                 "Module.Loop Particles Lifetime": False,
                 "Module.Let Infinitely Lived Particles Die When Emitter Deactivates": False,
                 "Emitter.ExecutionState": "Active", "System.ExecutionState": "Active",
                 "Transient.FirstFrame": False}
        result = lambda kill: evaluate_graph(graph, state,
            {"Kill Particles When Lifetime Has Elapsed": kill},
            omit_independent_fields={"Particles.NormalizedAge"})
        self.assertIs(result(False)["DataInstance.Alive"], True)
        self.assertIs(result(True)["DataInstance.Alive"], False)

    def test_portal_and_heal_serialized_particle_state_policies_differ(self):
        root = Path("/storage/emulated/0/Download/SOLUM_VFX_DONORS/translated")
        paths = (root / "portal/NS_ArchGate.niagara.summary.json",
                 root / "heal/Vfx_HpUp.niagara.summary.json")
        if not all(path.is_file() for path in paths):
            self.skipTest("Portal/Heal serialized call sites unavailable")
        policies = []
        for path in paths:
            document = json.loads(path.read_text())
            values = []
            for script in document["scripts"]:
                if script.get("usage") != "ENiagaraScriptUsage::ParticleUpdateScript":
                    continue
                for call in script.get("function_calls", []):
                    if call.get("function_script") != (
                            "/Niagara/Modules/Update/Lifetime/ParticleState.ParticleState"):
                        continue
                    pins = [pin for pin in call.get("input_pins", []) if pin.get("name") ==
                            "Kill Particles When Lifetime Has Elapsed"]
                    self.assertEqual(len(pins), 1)
                    self.assertEqual(call.get("selected_script_version"),
                        "5257d106-49130170-9e7d6b92-13dee327" if path == paths[0]
                        else "ae768863-410258ab-bb1aca98-a10435b9")
                    values.append(pins[0]["literal"])
            policies.append(values)
        self.assertIn("false", policies[0])
        self.assertIn("true", policies[0])
        self.assertTrue(policies[1] and set(policies[1]) == {"true"})

    def test_projection_rejects_field_with_downstream_map_reader(self):
        path = Path("/storage/emulated/0/Download/SOLUM_VFX_DONORS/translated/ue50_selected/shared_graphs/4b14a15d2c222e97f4c45c45.json")
        if not path.is_file():
            self.skipTest("exact UE5.0 Portal ParticleState graph unavailable")
        graph = json.loads(path.read_text())["graph"]
        with self.assertRaisesRegex(ValueError, "MODULE_EVAL_PROJECTION_FIELD_READ"):
            evaluate_graph(graph, {},
                {"Kill Particles When Lifetime Has Elapsed": True},
                omit_independent_fields={"Particles.Age"})

    def test_ue50_spawn_graph_scalar_and_boolean_operators(self):
        self.assertEqual(_operator("Numeric::Mul", {"A": 2, "B": 3, "C": 4}), 24)
        self.assertEqual(_operator("Numeric::Max", {"A": 0, "B": 1}), 1)
        self.assertTrue(_operator("Numeric::CmpNEQ", {"A": 1, "B": 0}))
        self.assertFalse(_operator("Numeric::CmpLT", {"A": 0, "B": 0}))
        self.assertTrue(_operator("Numeric::CmpGE", {"A": 0, "B": 0}))
        self.assertTrue(_operator("Boolean::LogicAnd", {"A": True,
            "B": True, "C": True}))
        self.assertFalse(_operator("Boolean::LogicOr", {"A": False, "B": False}))
        with self.assertRaisesRegex(ValueError, "MODULE_EVAL_BOOLEAN_TYPE_UNSUPPORTED"):
            _operator("Boolean::LogicAnd", {"A": 1, "B": True})

    def test_ue50_unlinked_int_pin_uses_typed_default_not_editor_autogenerated(self):
        pin = {"name": "B", "literal": None, "value_source": "NO_VALUE",
               "autogenerated_default": "1.0",
               "type": {"object": "/Script/Niagara.NiagaraInt32"}}
        self.assertEqual(_literal(pin), 0)
        pin["value_source"] = "UNKNOWN"
        with self.assertRaisesRegex(ValueError, "MODULE_EVAL_INPUT_VALUE_MISSING"):
            _literal(pin)

    def test_ue51_unlinked_vector3_pin_keeps_source_zero_not_editor_hint(self):
        pin={'name':'Range Min','literal':None,'value_source':'NO_VALUE',
             'autogenerated_default':'1,1,1','type':{'object':'/Script/CoreUObject.Vector3f'}}
        self.assertEqual(_literal(pin),(0.,0.,0.))
        for value in ('UNKNOWN','LINKED_GRAPH'):
            with self.assertRaisesRegex(ValueError,'MODULE_EVAL_INPUT_VALUE_MISSING'):
                _literal({**pin,'value_source':value})
        with self.assertRaisesRegex(ValueError,'MODULE_EVAL_INPUT_VALUE_MISSING'):
            _literal({**pin,'type':{'object':'/Script/CoreUObject.Quat4f'}})

    def test_named_linear_color_literal_preserves_channels_without_clamping(self):
        pin={'name':'Color','literal':'(A=0.25,B=3,G=2,R=-1)',
             'type':{'object':'/Script/CoreUObject.LinearColor'}}
        self.assertEqual(_literal(pin),(-1.,2.,3.,.25))
        for value in ('(R=1,G=1,B=1)','(R=1,R=2,B=3,A=1)','(R=nan,G=1,B=1,A=1)'):
            with self.assertRaisesRegex(ValueError,'MODULE_EVAL_COLOR_LITERAL_INVALID'):
                _literal({**pin,'literal':value})

    def test_source_vector2_text_literal_is_typed_and_complete(self):
        pin={'literal':'X=-1.25 Y=2e1','type':{'object':'/Script/CoreUObject.Vector2f'}}
        self.assertEqual(_literal(pin),(-1.25,20.))
        for text in ('X=0','X=1 Y=nan','X=1 Y=2 Z=3','X=1 Y=2,Y=3'):
            with self.assertRaisesRegex(ValueError,'MODULE_EVAL_VECTOR2_LITERAL_INVALID'):
                _literal({**pin,'literal':text})
        with self.assertRaises(ValueError):
            _literal({**pin,'type':{'object':'/Script/CoreUObject.Vector3f'}})

    def test_static_switch_does_not_execute_inactive_function(self):
        integer = "/Script/Niagara.NiagaraInt32"
        def pin(ident, name, direction, literal=None):
            return {"id": ident, "name": name, "direction": direction,
                    "type": {"object": integer}, "literal": literal}
        graph = {"schema": "solum.niagara-versioned-graph-ir/v1",
                 "status": "STRUCTURAL_IR_ONLY", "executable": False,
                 "nodes": [
                     {"id": 1, "kind": "NiagaraNodeFunctionCall",
                      "pins": [pin("unsupported-out", "Result", "output")]},
                     {"id": 2, "kind": "NiagaraNodeStaticSwitch",
                      "switch_parameter": "Use Spawn Probability",
                      "pins": [pin("true-in", "Result if true", "input"),
                               pin("false-in", "Result if false", "input", "7"),
                               pin("switch-out", "Result", "output")]},
                     {"id": 3, "kind": "NiagaraNodeOutput",
                      "pins": [pin("final-in", "Value", "input")]}],
                 "edges": [
                     {"source_node": 1, "source_pin": "unsupported-out",
                      "target_node": 2, "target_pin": "true-in"},
                     {"source_node": 2, "source_pin": "switch-out",
                      "target_node": 3, "target_pin": "final-in"}]}
        self.assertEqual(evaluate_graph(graph, {}, {"Use Spawn Probability": False}),
                         {"Value": 7.0})
        with self.assertRaisesRegex(ValueError, "MODULE_EVAL_FUNCTION_SOURCE_MISSING"):
            evaluate_graph(graph, {}, {"Use Spawn Probability": True})

    def test_real_versioned_module_graph_has_generic_host_result(self):
        root = Path("/storage/emulated/0/Download/SOLUM_VFX_DONORS/translated/warrior/slash_heavy_proj/import_pipeline/module_graphs")
        artifacts = list(root.glob("*.json")) if root.is_dir() else []
        matching = [json.loads(path.read_text())["graph"] for path in artifacts
                    if path.name != "index.json"
                    and json.loads(path.read_text()).get("state") == "STRUCTURAL_IR_READY"
                    and json.loads(path.read_text())["graph"]["source_identity"].endswith("ScaleMeshSize.ScaleMeshSize")]
        if not matching:
            self.skipTest("real UE source graph not available in host test environment")
        graph, = matching
        initial = {"Particles.Initial.Scale": (2.0, 3.0, 4.0),
                   "Module.Initial Mesh Scale": (1.0, 2.0, 3.0),
                   "Module.Scale Factor": (2.0, 2.0, 2.0),
                   "Transient.MeshScaleFactor": (1.0, 1.0, 1.0)}
        result = evaluate_graph(graph, initial)
        self.assertEqual(result["Particles.Scale"], (2.0, 4.0, 6.0))
        self.assertEqual(result["Transient.MeshScaleFactor"], (2.0, 2.0, 2.0))
        self.assertEqual(initial["Transient.MeshScaleFactor"], (1.0, 1.0, 1.0))

    def test_unsupported_active_node_fails_closed(self):
        source = graph_fixture()
        source["graph"]["graphs"][0]["nodes"][1]["pins"][0]["type"]["subcategory_object"] = "/Script/Niagara.NiagaraParameterMap"
        source["graph"]["graphs"][0]["nodes"][0]["class"] = "NiagaraNodeCustomHlsl"
        graph = compile_graph_contract(source, "/Niagara/Modules/Foo.Foo", "v1")
        with self.assertRaisesRegex(ValueError, "MODULE_EVAL_HLSL_SOURCE_MISSING"):
            evaluate_graph(graph, {})

    def test_ue51_if_uses_persistent_guids_not_transient_pin_ids(self):
        def pin(pin_id, guid, name, direction, kind, literal=None):
            return {"id": pin_id, "persistent_guid": guid, "name": name,
                    "direction": direction, "type": {"object": kind}, "literal": literal}
        boolean = "/Script/Niagara.NiagaraBool"
        integer = "/Script/Niagara.NiagaraInt32"
        if_node = {"id": 1, "kind": "NiagaraNodeIf", "pins": [
            pin("transient-cond", "guid-cond", "Condition", "input", boolean, "true"),
            pin("transient-true", "guid-true", "Value if True", "input", integer, "4"),
            pin("transient-false", "guid-false", "Value if False", "input", integer, "9"),
            pin("transient-out", "guid-out", "Value", "output", integer)],
            "source_properties": {"ConditionPinGuid": "guid-cond",
                "PathAssociatedPinGuids": {"count": 1, "items": [{
                    "properties": [
                        {"name": "OutputPinGuid", "value": "guid-out", "decode_status": "decoded"},
                        {"name": "InputTruePinGuid", "value": "guid-true", "decode_status": "decoded"},
                        {"name": "InputFalsePinGuid", "value": "guid-false", "decode_status": "decoded"}]}]}}}
        graph = {"schema": "solum.niagara-versioned-graph-ir/v1",
                 "status": "STRUCTURAL_IR_ONLY", "executable": False,
                 "nodes": [if_node, {"id": 2, "kind": "NiagaraNodeOutput",
                                      "pins": [pin("final-in", None, "Value", "input", integer)]}],
                 "edges": [{"source_node": 1, "source_pin": "transient-out",
                            "target_node": 2, "target_pin": "final-in"}]}
        self.assertEqual(evaluate_graph(graph, {}), {"Value": 4.0})
        if_node["pins"][0]["literal"] = "false"
        self.assertEqual(evaluate_graph(graph, {}), {"Value": 9.0})
        if_node["source_properties"]["PathAssociatedPinGuids"]["items"][0]["properties"][1]["value"] = "wrong-guid"
        with self.assertRaisesRegex(ValueError, "MODULE_EVAL_IF_PATH_GUID_INVALID"):
            evaluate_graph(graph, {})

    def test_serialized_selected_drag_graph_executes_both_switch_states(self):
        root = Path("/storage/emulated/0/Download/SOLUM_VFX_DONORS/translated/warrior/slash_heavy_proj/import_pipeline/module_graphs")
        graphs = [data["graph"] for path in root.glob("*.json") if path.name != "index.json"
                  and (data := json.loads(path.read_text())).get("state") == "STRUCTURAL_IR_READY"
                  and data["graph"]["source_identity"].endswith("Drag.Drag")]
        if not graphs:
            self.skipTest("real UE source graph not available in host test environment")
        graph, = graphs
        self.assertEqual(graph["version_mode"], "SERIALIZED_SELECTED")
        initial = {"Module.Drag": 1.0, "Transient.PhysicsDrag": 2.0,
                   "Module.Rotational Drag": 0.2, "Transient.PhysicsRotationalDrag": 3.0}
        enabled = evaluate_graph(graph, initial,
                                 {"Use Linear Drag": True, "Use Rotational Drag": True})
        self.assertEqual(enabled["Transient.PhysicsDrag"], 3.0)
        self.assertEqual(enabled["Transient.PhysicsRotationalDrag"], 23.0)
        disabled = evaluate_graph(graph, initial,
                                  {"Use Linear Drag": False, "Use Rotational Drag": False})
        self.assertEqual(disabled["Transient.PhysicsDrag"], 2.0)
        self.assertEqual(disabled["Transient.PhysicsRotationalDrag"], 3.0)
        with self.assertRaisesRegex(ValueError, "MODULE_EVAL_SWITCH_VALUE_MISSING"):
            evaluate_graph(graph, initial)

    def test_second_donor_uses_its_selected_version_not_module_name(self):
        base = Path("/storage/emulated/0/Download/SOLUM_VFX_DONORS/translated/warrior/ultimate_chain_shield/import_pipeline")
        if not (base / "motion_bindings.json").is_file():
            self.skipTest("second donor not available in host test environment")
        motion = json.loads((base / "motion_bindings.json").read_text())
        source = json.loads((base / "status.json").read_text())["inputs"][0]["path"]
        mount = {"Niagara": "/storage/emulated/0/Download/SOLUM_VFX_DONORS/ue51_builtin_selected"}
        rows = inventory_module_sources(motion, source, mount)["functions"]
        row = next(item for item in rows if item["identity"].endswith("Drag.Drag"))
        graph = compile_module_source(Path(row["source_path"]), row["identity"],
                                      row["selected_script_version"], row["source_sha256"])
        self.assertEqual(graph["version_mode"], "SERIALIZED_SELECTED")
        self.assertEqual(graph["node_count"], 20)
        result = evaluate_graph(graph, {
            "Module.Drag": 1.0, "Transient.PhysicsDrag": 2.0,
            "Module.Rotational Drag": 0.2, "Transient.PhysicsRotationalDrag": 3.0,
            "Module.Ignore Mass": False},
            {"Use Linear Drag": True, "Use Rotational Drag": True})
        self.assertEqual(result["Transient.PhysicsDrag"], 3.0)
        self.assertAlmostEqual(result["Transient.PhysicsRotationalDrag"], 0.23)

    def test_real_nested_normalized_execution_index_uses_ue_branch_and_context(self):
        base = Path("/storage/emulated/0/Download/SOLUM_VFX_DONORS/translated/warrior/slash_heavy_proj/import_pipeline")
        inventory = base / "nested_module_sources.json"
        if not inventory.is_file():
            self.skipTest("versioned UE nested source inventory unavailable")
        rows = json.loads(inventory.read_text())["functions"]
        row = next((item for item in rows if item["identity"].endswith(
            "NormalizedExecutionIndex.NormalizedExecutionIndex")), None)
        if row is None or row["source_path"] is None:
            self.skipTest("exact UE nested function source unavailable")
        graph = compile_module_source(Path(row["source_path"]), row["identity"],
                                      row["selected_script_version"], row["source_sha256"])
        self.assertEqual(graph["version_mode"], "SERIALIZED_SELECTED")
        current = {"Engine Execution Count": 10}
        self.assertEqual(evaluate_graph(graph, {**current,
            "Normalized Range Includes One": False},
            intrinsics={"Util::ExecIndex": 3})["Normalized Exec Index"], 0.3)
        self.assertAlmostEqual(evaluate_graph(graph, {**current,
            "Normalized Range Includes One": True},
            intrinsics={"Util::ExecIndex": 3})["Normalized Exec Index"], 1 / 3)
        with self.assertRaisesRegex(ValueError, "MODULE_EVAL_EXEC_INDEX_CONTEXT_MISSING"):
            evaluate_graph(graph, {**current, "Normalized Range Includes One": True})


if __name__ == "__main__":
    unittest.main()
