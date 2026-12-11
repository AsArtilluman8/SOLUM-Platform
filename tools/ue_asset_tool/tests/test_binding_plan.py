import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
import copy
import sys

from ueassettool.binding_plan import plan_runtime_bindings, plan_native_curve_bindings


class BindingBreadthTests(unittest.TestCase):
    def test_curve_rows_resolve_source_order_and_instance_override_without_runtime_credit(self):
        from ueassettool.binding_plan import resolve_material_curve_rows
        atlas={'state':'VERIFIED_EXPORTED','source_format':'TSF_RGBA16F','height':256,
            'source_sha256':'a'*64,'sampling':{'color_space':'LINEAR_DATA','address_u':'CLAMP','address_v':'CLAMP'},
            'curve_atlas_source':{'source_order_verified':True,'source_sha256':'a'*64,
                'texture_height':256,'gradient_curves':['/A.A','/B.B','/C.C']}}
        kernel={'curve_atlas_rows':[{'parameter':'curveRow0','atlas':'/Atlas.Atlas','curve':'/C.C',
                                    'scalar_override':None},
                                   {'parameter':'curveRow1','atlas':'/Atlas.Atlas','curve':'/A.A',
                                    'scalar_override':1.25}]}
        result=resolve_material_curve_rows(kernel,{'/Atlas.Atlas':atlas})
        self.assertEqual(result[0]['uniform_value'],2.5/256)
        self.assertEqual(result[1]['uniform_value'],1.75/256)
        self.assertTrue(all(r['state']=='SOURCE_ROW_RESOLVED_PHYSICAL_UNVERIFIED' for r in result))
        self.assertTrue(all(r['physical_published'] is False for r in result))
        atlas['curve_atlas_source']['source_sha256']='b'*64
        self.assertTrue(all(r['state']=='BLOCKED' for r in resolve_material_curve_rows(kernel,{'/Atlas.Atlas':atlas})))
        self.assertTrue(all(r['state']=='BLOCKED' for r in resolve_material_curve_rows(kernel,{})))

    def test_shader_reject_does_not_hide_independent_resource_and_current_input_requirements(self):
        from ueassettool.binding_plan import assess_binding_requirements
        renderer={'owner':'/System.Emitter.Renderer','blockers':['UNSUPPORTED_OUTPUT'],
                  'input_obligations':['gameTime','dynamic0']}
        item={'material':'material.json','kernel':{
            'resources':[{'object':'/Good.Good','parameter':'tex0'},
                         {'object':'/Missing.Missing','parameter':'tex1'}],
            'curve_atlas_rows':[{'parameter':'curveRow0','binding_verified':False}]}}
        textures={'/Good.Good':{'state':'VERIFIED_EXPORTED','sampling':{
            'color_space':'LINEAR_DATA','address_u':'CLAMP','address_v':'CLAMP',
            'filter_state':'UNVERIFIED_DEVICE_PROFILE'}}}
        rows=assess_binding_requirements(renderer,item,textures,{})
        by_key={r['requirement']:r for r in rows}
        self.assertEqual(by_key['renderer:UNSUPPORTED_OUTPUT']['classification'],'CONFIRMED_GAP')
        self.assertEqual(by_key['texture:tex0']['classification'],'RETAINED_PREPARED')
        self.assertEqual(by_key['texture:tex1']['classification'],'CONFIRMED_GAP')
        self.assertEqual(by_key['filter:tex0']['classification'],'UNASSESSED')
        self.assertEqual(by_key['curve:curveRow0']['classification'],'UNASSESSED')
        self.assertIn('input:gameTime',by_key)
        self.assertIn('input:dynamic0',by_key)
        self.assertTrue(all(r['physical_executed'] is False for r in rows))


class EmitterCurveNamespaceTests(unittest.TestCase):
    def test_namespace_uses_source_emitter_property_not_display_or_object_suffix(self):
        import copy,hashlib
        from ueassettool.binding_plan import plan_emitter_current_curve_ports
        root='/Game/T.T';emitter=root+'.Object_7';engine='5.1.1-23901901 ++UE5+Release-5.1'
        source={'source':{'engine':engine,'sha256':'a'*64},'systems':[{'object':root,'emitters':[
            {'id':'0'*31+'1','name':'WRONG_DISPLAY','enabled':True,'emitter':{'object':emitter}},
            {'id':'0'*31+'2','name':'Disabled','enabled':False,'emitter':{'object':root+'.Disabled'}}]}],
            'emitters':[{'object':emitter,'truth_status':'VERIFIED','unique_emitter_name':'CompiledAlias'}]}
        resource={'channels':1,'minimum':0.,'inverse':1.,'intervals':1,
                  'values':[0.,1.],'source_sha256':'b'*64}
        key=hashlib.sha256(json.dumps(resource,sort_keys=True,separators=(',',':')).encode()).hexdigest()
        native={'source_version':engine,'status':'SOURCE_DEFAULT_DATA_TRANSPORT_READY_NOT_EXECUTION',
            'bindings':[{'effect':root,'script':root+':SystemUpdateScript@ABC',
                'compiled_owner':'CompiledAlias.Function.Curve','receiver':root+':SystemUpdateScript.DI_0',
                'lookup_ref':key,'source_sha256':'b'*64}], 'lookup_resources':{key:resource}}
        plan=plan_emitter_current_curve_ports(source,native)
        self.assertEqual(set(plan['emitters']),{emitter})
        self.assertEqual(set(plan['emitters'][emitter]['curve_ports']),{'Function.Curve'})
        bad=copy.deepcopy(source);bad['emitters'][0].pop('unique_emitter_name')
        with self.assertRaisesRegex(ValueError,'UNIQUE_NAMESPACE_UNVERIFIED'):
            plan_emitter_current_curve_ports(bad,native)
        bad=copy.deepcopy(native);bad['lookup_resources'][key]['values'][0]=1.
        with self.assertRaisesRegex(ValueError,'LOOKUP_REVISION_MISMATCH'):
            plan_emitter_current_curve_ports(source,bad)
        script=emitter+'.UpdateScript'
        source['scripts']=[{'object':script,'status':'VERIFIED','usage':'ENiagaraScriptUsage::ParticleUpdateScript'}]
        selected=dict(native['bindings'][0],script=root+':Object_7.UpdateScript@'+'1'*32,
            compiled_owner='Emitter.Function.Curve',receiver=root+':Object_7.UpdateScript.DI_0')
        native['bindings'].extend([selected,dict(selected,script=root+':Other.UpdateScript@'+'2'*32,
            compiled_owner='Emitter.Other.Curve')])
        scoped=plan_emitter_current_curve_ports(source,native,source_script=script)
        self.assertEqual(set(scoped['emitters'][emitter]['curve_ports']),{'Function.Curve'})
        with self.assertRaisesRegex(ValueError,'SOURCE_SCRIPT_UNVERIFIED'):
            plan_emitter_current_curve_ports(source,native,source_script=root+'.Other.UpdateScript')
        bad=copy.deepcopy(native);bad['bindings'][1]['script']=root+':Object_7.UpdateScript@BAD'
        with self.assertRaisesRegex(ValueError,'COMPILED_SCRIPT_ID_UNVERIFIED'):
            plan_emitter_current_curve_ports(source,bad,source_script=script)


class OwnerTimelineBindingTests(unittest.TestCase):
    def test_native_delivery_accounts_for_every_owner_input_without_host_as_scene_credit(self):
        from ueassettool.binding_plan import plan_owner_native_delivery
        packet=json.loads(Path('/storage/emulated/0/Download/SOLUM_VFX_DONORS/translated/warrior/owner_execution_routes.json').read_bytes())
        report=plan_owner_native_delivery(packet)
        original=[(b['owner'],r['input'],r['operation']) for b in packet['bindings'] for r in b['inputs']]
        actual=[(b['owner'],r['input'],r['operation']) for b in report['owners'] for r in b['calls']]
        self.assertEqual(actual,original)
        self.assertEqual(len(report['owners']),17)
        self.assertEqual(report['input_count'],96)
        self.assertEqual(sum(r['count'] for r in report['groups']),96)
        self.assertEqual(report['scene_certified_calls'],0)
        groups={r['operation']:r for r in report['groups']}
        self.assertEqual(groups['CreateDynamicMaterialInstance']['count'],6)
        self.assertEqual(groups['SetDecalMaterial']['count'],12)
        self.assertEqual(groups['SetDecalMaterial']['reason'],'CURRENT_DEFERRED_DECAL_EXECUTOR_REQUIRED')
        self.assertEqual(groups['Activate']['count'],14)
        self.assertEqual(groups['Delay']['state'],'HOST_IMPLEMENTED_CURRENT_WORLD_BINDING_REQUIRED')
        self.assertEqual(groups['SetScalarParameterValue']['state'],'API_IMPLEMENTED_CURRENT_MID_BINDING_REQUIRED')
        changed=copy.deepcopy(packet)
        changed['bindings'][0]['inputs'][0]['operation']='NewUnknownNativeOperation'
        row=plan_owner_native_delivery(changed)['owners'][0]['calls'][0]
        self.assertEqual(row['state'],'UNASSESSED')
        self.assertFalse(row['scene_certified'])
        changed=copy.deepcopy(packet)
        changed['bindings'][0]['inputs'].append(copy.deepcopy(changed['bindings'][0]['inputs'][0]))
        with self.assertRaisesRegex(ValueError,'DUPLICATE'):
            plan_owner_native_delivery(changed)

    def test_native_scalar_calls_keep_original_receiver_inputs_and_then(self):
        from ueassettool.binding_plan import plan_owner_execution_routes
        source=json.loads(Path('/storage/emulated/0/Download/SOLUM_VFX_DONORS/translated/three_pack_source_behavior_requirements.json').read_bytes())['stage2_warrior_owner_semantic_program_v1']
        result=plan_owner_execution_routes(source);count=0
        for binding in result['bindings']:
            operations={op['node']:op for op in source['programs'][binding['owner']]['operations']}
            rows={row['node']:row for row in binding['native_scalar_calls']}
            self.assertEqual(set(rows),{path for path,op in operations.items() if op.get('native_operation')=='SetScalarParameterValue'})
            for path,row in rows.items():
                count+=1;pins={p['name']:p for p in operations[path]['pins']}
                for name,key in [('execute','exec_input'),('self','receiver_pin'),('ParameterName','parameter_pin'),('Value','value_pin'),('then','then_output')]:
                    self.assertEqual(row[key],pins[name]['identity'])
                producer=operations[pins['self']['linked_owner_pin_guids'][0].rsplit(':',1)[0]]
                declaration=producer['member_binding']['declaration']
                self.assertEqual(row['member_guid'],declaration['VarGuid'])
                self.assertEqual(row['member_name'],declaration['VarName'].strip('"'))
        self.assertEqual(count,6)

    def test_owner_data_contracts_preserve_all_admitted_typed_pins_and_identity(self):
        from ueassettool.binding_plan import plan_owner_execution_routes
        source=json.loads(Path('/storage/emulated/0/Download/SOLUM_VFX_DONORS/translated/three_pack_source_behavior_requirements.json').read_bytes())['stage2_warrior_owner_semantic_program_v1']
        result=plan_owner_execution_routes(source)
        self.assertEqual(len(result['bindings']),17)
        linked=resources=0
        for binding in result['bindings']:
            operations=source['programs'][binding['owner']]['operations']
            rows={r['node']:r for r in binding['data_contracts']}
            self.assertEqual(set(rows),{op['node'] for op in operations})
            for op in operations:
                row=rows[op['node']]
                expected=[p for p in op['pins'] if p['type']['PinCategory']['value_ue_text']!='exec']
                self.assertEqual(row['pins'],expected)
                self.assertEqual(row['source_properties'],op.get('source_properties',{}))
                self.assertEqual(row['member_binding'],op.get('member_binding'))
                self.assertEqual(row['execution'],'CURRENT_OWNER_HANDLER_REQUIRED')
                linked+=sum(bool(p['linked_owner_pin_guids']) for p in expected)
                resources+=sum(bool(p.get('default_object_path')) for p in expected)
                if row['pins']:
                    row['pins'][0]['name']='MUTATED_TEST_COPY'
                    self.assertNotEqual(expected[0]['name'],'MUTATED_TEST_COPY')
        self.assertGreater(linked,0)
        self.assertGreater(resources,0)

    def test_connected_delay_members_keep_authoritative_guid_and_double_to_float_boundary(self):
        from ueassettool.binding_plan import plan_owner_execution_routes
        source=json.loads(Path('/storage/emulated/0/Download/SOLUM_VFX_DONORS/translated/three_pack_source_behavior_requirements.json').read_bytes())['stage2_warrior_owner_semantic_program_v1']
        rows=[m for b in plan_owner_execution_routes(source)['bindings'] for m in b.get('real_members',[])]
        self.assertEqual(len(rows),2,'typed current-member producers are absent')
        self.assertEqual({(m['member_name'],m['member_guid'],m['source_type']) for m in rows},
            {('Lifetime','0EAF6A04424294E55B4E5B9E13F2D0BE','double'),
             ('LifeTime','DB3B06FA452F81D522E01F938ACABFB7','double')})
        self.assertTrue(all(m['conversion']=='DOUBLE_TO_FLOAT' for m in rows))
        self.assertTrue(all('default' not in m for m in rows))

    def test_owner_timeline_controls_come_from_connected_source_pins(self):
        from ueassettool.binding_plan import plan_owner_execution_routes
        ledger=Path('/storage/emulated/0/Download/SOLUM_VFX_DONORS/translated/three_pack_source_behavior_requirements.json')
        source=json.loads(ledger.read_bytes())['stage2_warrior_owner_semantic_program_v1']
        bindings=plan_owner_execution_routes(source)['bindings']
        controls=[r for b in bindings for r in b.get('timeline_controls',[])]
        self.assertEqual(len(controls),6,'no native Timeline control bindings')
        self.assertEqual({r['control'] for r in controls},{'PLAY_FROM_START'})
        for binding in bindings:
            prog=source['programs'][binding['owner']]
            ops={r['node']:r for r in prog['operations']}
            for row in binding['timeline_controls']:
                pin=next(p for p in ops[row['node']]['pins'] if p['name']=='PlayFromStart')
                self.assertEqual(row['exec_input'],pin['identity'])
                self.assertIn(row['exec_input'],{r['input'] for r in binding['inputs']})

    def test_owner_delay_bindings_do_not_replace_connected_duration_with_editor_default(self):
        # A linked Duration is current data, not the serialized 0.2 default.
        from ueassettool.binding_plan import plan_owner_execution_routes
        ledger=Path('/storage/emulated/0/Download/SOLUM_VFX_DONORS/translated/three_pack_source_behavior_requirements.json')
        source=json.loads(ledger.read_bytes())['stage2_warrior_owner_semantic_program_v1']
        bindings=plan_owner_execution_routes(source)['bindings']
        rows=[r for b in bindings for r in b.get('delay_actions',[])]
        self.assertEqual(len(rows),15,'source Delay actions have no executable binding')
        self.assertEqual(sum(r['duration']['mode']=='LITERAL' for r in rows),13)
        self.assertEqual(sum(r['duration']['mode']=='CURRENT_OUTPUT' for r in rows),2)
        ultimate=next(b for b in bindings if b['owner'].endswith('BP_BarBar_Skill_Ultimate'))
        self.assertEqual(sorted(r['duration']['value'] for r in ultimate['delay_actions']),
                         [.2,.2,2.85,2.9,3.0])
        for binding in bindings:
            prog=source['programs'][binding['owner']]
            ops={r['node']:r for r in prog['operations']}
            for row in binding['delay_actions']:
                op=ops[row['node']]
                self.assertEqual(row['source_node_guid'],op['source_properties']['NodeGuid']['value_ue_text'])
                self.assertEqual(row['completed_output'],next(p['identity'] for p in op['pins'] if p['name']=='then'))
                pin=next(p for p in op['pins'] if p['name']=='Duration')
                if pin['linked_owner_pin_guids']:
                    self.assertEqual(row['duration']['output'],pin['linked_owner_pin_guids'][0])
                    self.assertNotIn('value',row['duration'])

    def test_owner_execution_routes_preserve_sequence_order_and_exact_continuations(self):
        # Dropped native continuations or sorting Sequence pins must fail this test.
        import ueassettool.binding_plan as planner
        self.assertTrue(hasattr(planner, 'plan_owner_execution_routes'),
                        'canonical owner continuation compiler is missing')
        ledger=Path('/storage/emulated/0/Download/SOLUM_VFX_DONORS/translated/three_pack_source_behavior_requirements.json')
        source=json.loads(ledger.read_bytes())['stage2_warrior_owner_semantic_program_v1']
        result=planner.plan_owner_execution_routes(source)
        self.assertEqual(len(result['bindings']),17)
        ultimate=next(r for r in result['bindings'] if r['owner'].endswith('BP_BarBar_Skill_Ultimate'))
        sequence=next(r for r in ultimate['inputs'] if r['node'].endswith('K2Node_ExecutionSequence_0'))
        self.assertEqual(sequence['mode'],'SEQUENCE')
        routes={r['output']:r['targets'] for r in ultimate['routes']}
        targets=[routes[r][0].rsplit(':',1)[0].rsplit('.',1)[-1] for r in sequence['outputs']]
        self.assertEqual(targets,['K2Node_Timeline_0','K2Node_CallFunction_0',
                                  'K2Node_CallFunction_2','K2Node_CallFunction_1'])
        self.assertTrue(any(i['operation']=='CreateDynamicMaterialInstance' for i in ultimate['inputs']))
        self.assertTrue(any(i['operation']=='Delay' for i in ultimate['inputs']))
        self.assertEqual(result['runtime'],'NOT_RUN')
        for binding in result['bindings']:
            inputs={r['input'] for r in binding['inputs']}
            self.assertTrue(all(t in inputs for r in binding['routes'] for t in r['targets']))
        from ueassettool.cli import main
        with TemporaryDirectory() as temporary:
            output=Path(temporary)/'routes.json'
            self.assertEqual(main(['bind-owner-execution',str(ledger),'-o',str(output)]),0)
            self.assertEqual(json.loads(output.read_bytes())['count'],17)
        damaged=copy.deepcopy(source)
        next(iter(damaged['programs'].values()))['operations'][0]['node']='invented'
        with self.assertRaisesRegex(ValueError,'SOURCE_PROGRAM_HASH_CHANGED'):
            planner.plan_owner_execution_routes(damaged)

    def test_owner_material_scalar_metadata_joins_all_six_receivers_without_asset_name_rules(self):
        from ueassettool.binding_plan import plan_owner_material_scalar_bindings
        directory=Path('/storage/emulated/0/Download/SOLUM_VFX_DONORS/translated/warrior')
        owners=json.loads((directory/'owner_timeline_bindings.json').read_bytes())
        materials=json.loads((directory/'owner_materials/kernels.json').read_bytes())
        result=plan_owner_material_scalar_bindings(owners,materials['kernels'])
        self.assertEqual(result['count'],6)
        self.assertEqual(len({r['material_parent'] for r in result['bindings']}),3)
        for row in result['bindings']:
            self.assertEqual(row['scalar']['name'],'Gradient')
            self.assertEqual(row['scalar']['default'],0.)
            self.assertEqual(row['scalar']['uniform'],'ueScalar_2523561c32e9d8df')
            self.assertEqual(row['material_domain'],'MD_DeferredDecal')
            self.assertFalse(row['physical_executed'])
        damaged=copy.deepcopy(materials['kernels'])
        damaged[0]['kernel']['runtime_scalar_parameters'][0]['uniform']='different'
        with self.assertRaisesRegex(ValueError,'OWNER_MATERIAL_SCALAR_METADATA_CHANGED'):
            plan_owner_material_scalar_bindings(owners,damaged)
        with self.assertRaisesRegex(ValueError,'OWNER_MATERIAL_PROGRAM_MISSING'):
            plan_owner_material_scalar_bindings(owners,[])
        from ueassettool.cli import main
        with TemporaryDirectory() as temporary:
            output=Path(temporary)/'mid-bindings.json'
            self.assertEqual(main(['bind-owner-material-scalars',str(directory/'owner_timeline_bindings.json'),
                str(directory/'owner_materials/kernels.json'),'-o',str(output)]),0)
            self.assertEqual(json.loads(output.read_bytes())['count'],6)

    def test_cli_exports_existing_accepted_owner_without_reexporting_assets(self):
        from ueassettool.cli import main
        ledger='/storage/emulated/0/Download/SOLUM_VFX_DONORS/translated/three_pack_source_behavior_requirements.json'
        with TemporaryDirectory() as directory:
            output=Path(directory)/'owner.json'
            self.assertEqual(main(['bind-owner-timelines',ledger,'-o',str(output)]),0)
            result=json.loads(output.read_text())
            self.assertEqual(result['count'],6)
            self.assertEqual(result['runtime'],'NOT_RUN')

    def test_saved_owner_tracks_and_continuations_preserve_source_time_and_identity(self):
        from ueassettool.binding_plan import plan_owner_timeline_bindings
        data=json.loads(Path('/storage/emulated/0/Download/SOLUM_VFX_DONORS/translated/three_pack_source_behavior_requirements.json').read_bytes())
        result=plan_owner_timeline_bindings(data['stage2_warrior_owner_semantic_program_v1'])
        self.assertEqual(len(result['bindings']),6)
        ultimate=next(r for r in result['bindings'] if r['owner'].endswith('BP_BarBar_Skill_Ultimate'))
        self.assertEqual(ultimate['length'],.8)
        self.assertEqual(ultimate['tracks'][0]['keys'],[{'time':0.,'value':1.},{'time':.8,'value':0.}])
        self.assertIn('K2Node_CallFunction_8:',ultimate['tracks'][0]['targets'][0])
        self.assertIn('K2Node_CallFunction_4:',ultimate['finished_targets'][0])
        self.assertFalse(ultimate['autoplay'])
        action=ultimate['update_scalar_actions'][0]
        self.assertEqual(action['parameter'],'Gradient')
        self.assertEqual(action['member_name'],'DecalCrack')
        self.assertEqual(action['member_guid'],'9FDAF6EB4B01B0E10BE53AAF8D048E5F')
        self.assertEqual(action['material_parent'],'/Game/Barbar/Materials/Decals/StandartDecals/MI_Decal_Crack_thick.MI_Decal_Crack_thick')
        self.assertIn('K2Node_CallMaterialParameterCollectionFunction_0',action['material_creation_node'])
        self.assertEqual(action['value_output'],ultimate['tracks'][0]['output'])
        triple=next(r for r in result['bindings'] if r['owner'].endswith('BP_BarBar_Skill_SlashHeavyProjX3'))
        self.assertIn('K2Node_CallFunction_16:',triple['update_scalar_actions'][0]['continuation_targets'][0])
        slash=next(r for r in result['bindings'] if r['owner'].endswith('BP_BarBar_Skill_SlashCrack'))
        self.assertEqual(slash['length'],1.)
        self.assertEqual(slash['tracks'][0]['keys'][-1]['time'],.3)
        self.assertEqual(result['runtime'],'NOT_RUN')
        changed=copy.deepcopy(data['stage2_warrior_owner_semantic_program_v1'])
        next(p for p in changed['programs'].values() if p['timelines'])['timelines'][0]['tracks'][0]['curve_source_rule']['keys'][0]['value']=9
        with self.assertRaisesRegex(ValueError,'SOURCE_PROGRAM_HASH_CHANGED'):
            plan_owner_timeline_bindings(changed)


class NativeCurveBindingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
        from ue_stage2_emitter_sample_curve_packet import load_di_rows
        cls.data=json.loads(Path('/storage/emulated/0/Download/SOLUM_VFX_DONORS/translated/three_pack_source_behavior_requirements.json').read_bytes())
        cls.rows=load_di_rows(cls.data,Path('/storage/emulated/0/Download/SOLUM_VFX_DONORS/editor_native_export_v1/stage2_di_only_v1/stage2_final_acquisition.tar.gz'))

    def build(self,data=None,rows=None,version='5.1.1-23901901 ++UE5+Release-5.1'):
        return plan_native_curve_bindings(data if data is not None else self.data,
            rows if rows is not None else self.rows,pack='Warrior',source_version=version)

    def test_all_warrior_receivers_transferred_without_runtime_credit(self):
        result=self.build()
        self.assertGreater(result['count'],500)
        self.assertEqual({r['channels'] for r in result['lookup_resources'].values()},{1,3,4})
        self.assertEqual(len({r['effect'] for r in result['bindings']}),28)
        self.assertTrue(all(r['execution']=='NOT_RUN' for r in result['bindings']))
        self.assertTrue(all(len(r['values'])==r['channels']*(r['intervals']+1) for r in result['lookup_resources'].values()))
        self.assertTrue(all(r['lookup_ref'] in result['lookup_resources'] for r in result['bindings']))
        self.assertLess(result['unique_lookup_count'],result['count'])

    def test_changed_source_receiver_identity_rejects(self):
        rows=copy.deepcopy(self.rows)
        r=next(r for r in self.data['stage2_curve_default_store_binding_v1']['records'] if '/Game/Barbar/' in r['effect'])
        stage=next(s for s in rows[r['effect']]['stages'] if s['script']+'@'+s['version']==r['script'])
        stage['cached_default_data_interfaces'][r['index']]['object']='wrong.receiver'
        with self.assertRaisesRegex(ValueError,'RECEIVER_IDENTITY_CHANGED'):self.build(rows=rows)

    def test_version_does_not_borrow_ue511_data(self):
        with self.assertRaisesRegex(ValueError,'EXACT_SOURCE_VERSION_REQUIRED'):self.build(version='5.0')


class BindingPlanTests(unittest.TestCase):
    def test_source_material_variant_is_required_and_payload_preserved(self):
        with TemporaryDirectory() as directory:
            material=Path(directory)/'m.json'
            material.write_text(json.dumps({'roots':[{'class':'Material','object':'/Game/M.M'}]}))
            record={'stream_contract':'SOLUM_INDEXED39_BANKS0123_RANDOM_MASK_V1'}
            renderers={'schema':'solum.vfx-active-renderer-plan/v1','active_renderer_count':1,
                'renderers':[{'owner':'Emitter.Mesh','kind':'MESH','material':'/Game/M.M',
                              'blockers':[],'source_renderer_material':record}]}
            kernels=[{'material':str(material),'kernel':{'status':'LOWERED_HOST_ONLY',
                                                       'resources':[],'required_inputs':[]}}]
            program={'source_material':str(material),'status':'COMPILED_HOST_ONLY',
                     'binary_path':'verified.filamat','binary_sha256':'verified'}
            rejected=plan_runtime_bindings(renderers,kernels,{'textures':[]},{'programs':[program]})
            self.assertEqual(rejected['bindings'][0]['reason_code'],
                             'SOURCE_MATERIAL_PROGRAM_STREAM_CONTRACT_MISMATCH')
            program['material_stream_contract']=record['stream_contract']
            accepted=plan_runtime_bindings(renderers,kernels,{'textures':[]},{'programs':[program]})
            self.assertEqual(accepted['host_bindable_count'],1)
            self.assertEqual(accepted['bindings'][0]['source_renderer_material'],record)
            self.assertFalse(accepted['bindings'][0]['physical_executed'])
            renderers['renderers'][0]['source_renderer_material']=None
            unmatched=plan_runtime_bindings(renderers,kernels,{'textures':[]},{'programs':[program]})
            self.assertEqual(unmatched['host_bindable_count'],0)
            self.assertEqual(unmatched['bindings'][0]['reason_code'],
                             'SOURCE_MATERIAL_PROGRAM_WITHOUT_RENDERER_BINDING')
    def test_live_scalar_shader_is_not_admitted_without_current_parameter_executor(self):
        with TemporaryDirectory() as directory:
            material=Path(directory)/'m.json'
            material.write_text(json.dumps({'roots':[{'class':'Material','object':'/Game/M.M'}]}))
            renderers={'schema':'solum.vfx-active-renderer-plan/v1','active_renderer_count':1,
                'renderers':[{'owner':'Emitter.Mesh','kind':'MESH','material':'/Game/M.M','blockers':[]}]}
            kernels=[{'material':str(material),'kernel':{'status':'LOWERED_HOST_ONLY',
                'resources':[],'required_inputs':[],'runtime_scalar_parameters':[
                    {'name':'Gradient','uniform':'ueScalar_123','default':.25,'requires_initialization':True}]}}]
            programs={'programs':[{'source_material':str(material),'status':'COMPILED_HOST_ONLY',
                'binary_path':'verified.filamat','binary_sha256':'verified'}]}
            result=plan_runtime_bindings(renderers,kernels,{'textures':[]},programs)
            self.assertEqual(result['host_bindable_count'],0)
            self.assertEqual(result['bindings'][0]['reason_code'],'CURRENT_NAMED_MATERIAL_PARAMETER_EXECUTOR_REQUIRED')
            self.assertEqual(result['bindings'][0]['runtime_scalar_parameters'][0]['default'],.25)

    def test_exact_renderer_program_texture_join_and_ribbon_fail_closed(self):
        with TemporaryDirectory() as temporary:
            material = Path(temporary) / "material.json"
            material.write_text(json.dumps({"roots": [{"class": "Material", "object": "/Game/M.M"}]}))
            kernel = {"source_kind": "DIRECT_MATERIAL", "material": str(material),
                      "instance": None, "kernel": {"status": "LOWERED_HOST_ONLY",
                      "required_inputs": ["sourceUv0", "particleColor"],
                      "resources": [{"object": "/Game/T.T", "parameter": "tex0"}]}}
            renderers = {"schema": "solum.vfx-active-renderer-plan/v1", "active_renderer_count": 2,
                         "renderers": [
                             {"owner": "E.Mesh", "kind": "MESH", "material": "/Game/M.M",
                              "sub_image_size": {"x": 8.0, "y": 8.0},
                              "sub_image_blend": True,
                              "blockers": [], "input_obligations": ["sourceUv0", "particleColor"]},
                             {"owner": "E.Ribbon", "kind": "RIBBON",
                              "material": "/Niagara/Default.Default", "blockers": [
                                  "ENGINE_MATERIAL_CONTRACT_REQUIRED"]}]}
            resources = {"textures": [{"object": "/Game/T.T", "state": "VERIFIED_EXPORTED",
                                       "output_path": "/verified/t.png", "output_sha256": "texture-hash",
                                       "source_format": "TSF_BGRA8",
                                       "sampling": {"color_space": "SRGB_COLOR", "address_u": "REPEAT",
                                                    "address_v": "REPEAT", "filter_state":
                                                    "UNVERIFIED_DEVICE_PROFILE"}}]}
            programs = {"programs": [{"source_material": str(material),
                                      "status": "COMPILED_HOST_ONLY", "binary_path": "/verified/m.filamat",
                                      "binary_sha256": "program-hash"}]}
            plan = plan_runtime_bindings(renderers, [kernel], resources, programs)
            self.assertEqual(plan["binding_count"], 2)
            first, second = plan["bindings"]
            self.assertEqual(first["state"], "HOST_BINDABLE_PHYSICAL_UNVERIFIED")
            self.assertEqual(first["sub_image_size"], {"x": 8.0, "y": 8.0})
            self.assertIs(first["sub_image_blend"], True)
            self.assertIsNone(second["sub_image_blend"])
            self.assertEqual(first["program"]["sha256"], "program-hash")
            self.assertEqual(first["textures"][0]["color_space"], "SRGB_COLOR")
            self.assertEqual(first["textures"][0]["wrap"], "REPEAT")
            self.assertEqual((first["textures"][0]["wrap_u"], first["textures"][0]["wrap_v"]),
                             ("REPEAT", "REPEAT"))
            self.assertIn("FILTER_UNVERIFIED_DEVICE_PROFILE", first["quality_obligations"])
            self.assertEqual(second["state"], "BLOCKED")
            self.assertEqual(second["reason_code"], "ENGINE_MATERIAL_CONTRACT_REQUIRED")
            self.assertFalse(plan["ready_for_capture"])

    def test_missing_or_ambiguous_sampling_never_promotes_host_binding(self):
        with TemporaryDirectory() as temporary:
            material = Path(temporary) / "material.json"
            material.write_text(json.dumps({"roots": [{"class": "Material", "object": "/Game/M.M"}]}))
            renderer = {"schema": "solum.vfx-active-renderer-plan/v1", "active_renderer_count": 1,
                        "renderers": [{"owner": "E.Sprite", "kind": "SPRITE",
                                       "material": "/Game/M.M", "blockers": []}]}
            kernel = [{"material": str(material), "kernel": {"status": "LOWERED_HOST_ONLY",
                       "resources": [{"object": "/Game/T.T", "parameter": "tex0"}]}}]
            programs = {"programs": [{"source_material": str(material),
                                      "status": "COMPILED_HOST_ONLY", "binary_path": "p",
                                      "binary_sha256": "h"}]}
            texture = {"object": "/Game/T.T", "state": "VERIFIED_EXPORTED",
                       "output_path": "t", "output_sha256": "h", "source_format": "TSF_G8",
                       "sampling": {"color_space": "SRGB_COLOR", "address_u": "REPEAT",
                                    "address_v": "CLAMP"}}
            plan = plan_runtime_bindings(renderer, kernel, {"textures": [texture]}, programs)
            self.assertEqual(plan["bindings"][0]["state"], "HOST_BINDABLE_PHYSICAL_UNVERIFIED")
            self.assertEqual((plan["bindings"][0]["textures"][0]["wrap_u"],
                              plan["bindings"][0]["textures"][0]["wrap_v"]),
                             ("REPEAT", "CLAMP"))
            texture['source_format']='TSF_G16'
            texture['sampling']['color_space']='LINEAR_DATA'
            blocked=plan_runtime_bindings(renderer,kernel,{'textures':[texture]},programs)
            self.assertEqual(blocked['bindings'][0]['reason_code'],'FLOAT32_RED_TRANSPORT_UNAVAILABLE')
            texture.update(runtime_upload_state='FLOAT32_RED_TRANSPORT_PREPARED_PHYSICAL_UNVERIFIED',
                runtime_float_path='exact.npy',runtime_float_sha256='float-hash')
            exact=plan_runtime_bindings(renderer,kernel,{'textures':[texture]},programs)['bindings'][0]['textures'][0]
            self.assertEqual(exact['path'],'exact.npy')
            self.assertEqual(exact['transport_format'],'R32F_NPY')
            texture['source_format']='TSF_G8'
            texture["sampling"]["address_v"] = "REPEAT"
            texture["sampling"]["color_space"] = None
            plan = plan_runtime_bindings(renderer, kernel, {"textures": [texture]}, programs)
            self.assertEqual(plan["bindings"][0]["reason_code"], "TEXTURE_SAMPLING_UNKNOWN")


if __name__ == "__main__":
    unittest.main()
