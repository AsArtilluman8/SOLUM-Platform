import unittest
from vfx_parent_closure import assess_parent, assess_retained_dependencies, completion_worklist, assess_owner_operations, assess_current_owner_inventory, assess_nested_owner_dependencies, assess_binding_findings, assess_saved_system_resources, assess_controller_receipts, assess_prepared_material_programs, build_shared_work_queue, read_binding_inputs, assess_retained_semantic_audit, reconcile_retained_renderer_audit, assess_cached_nested_packages, summarize_implementation, build_completion_ledger


class ParentClosureTests(unittest.TestCase):
    def test_renderer_policy_proof_rejects_stale_identity_and_never_promotes_effects(self):
        import hashlib,json,tempfile
        from pathlib import Path
        from vfx_parent_closure import record_renderer_policy_proof
        repo=Path(__file__).resolve().parents[2]
        required=[repo/'apps/engine/src/main/java/com/solum/engine/vfx'/name for name in
            ('SolumVfxSourceRendererOrder.java','SolumFilamentHeroVfxPresenter.java','SolumVfxBirthProgram.java')]
        required.append(repo/'tools/device_reality_lab/probes/SolumVfxImportedLayerProof.java')
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);proof=root/'proof';proof.mkdir();native=root/'native.so';native.write_bytes(b'fixture-not-device-library')
            identities=proof/'proof_source.sha256'
            identities.write_text(''.join(hashlib.sha256(path.read_bytes()).hexdigest()+'  '+str(path)+'\n'
                for path in required+[native]))
            (proof/'proof_command.txt').write_text('NATIVE_LIBRARY='+str(native)+'\n')
            (proof/'owner_command_audit.json').write_text(json.dumps(dict(status='PASS',failures=[],
                source_or_duplicate_commands=0,native_material_readback=True,instances=[dict(layers=2)],
                checked_layer_frames=6,nonempty_commands=2,expected_nonempty_commands=2)))
            (proof/'recorded_render_receipt.json').write_text(json.dumps(dict(mode='RECORDED_SOURCE_RENDER',
                restore_matches_source=True,restore_changed_pixels=0,native_admission_trace_requested=True,
                native_material_trace_requested=True,owner_instances=1,rendered_frames=3)))
            binding=root/'binding.json';binding.write_bytes(b'fixture-source-policy')
            restage=root/'restage.json';restage.write_text(json.dumps(dict(status='STAGED_NOT_PHYSICALLY_PROVEN',
                failures=[],components=1,examined=2,source_join_sha256='a'*64,
                binding_sha256={str(binding):hashlib.sha256(binding.read_bytes()).hexdigest()})))
            registry=root/'registry.json';registry.write_text(json.dumps(dict(active_workflow={},
                saved_effect_delivery=dict(ready_effects=7,implementation_percent=None))))
            record_renderer_policy_proof(registry,proof,restage)
            result=json.loads(registry.read_bytes())['saved_effect_delivery']
            self.assertEqual(result['ready_effects'],7);self.assertIsNone(result['implementation_percent'])
            self.assertFalse(result['shared_renderer_policy_proof']['autonomous_simulation'])
            original=registry.read_bytes();binding.write_bytes(b'changed')
            with self.assertRaisesRegex(ValueError,'BINDING_CHANGED'):
                record_renderer_policy_proof(registry,proof,restage)
            self.assertEqual(registry.read_bytes(),original)
            native.write_bytes(b'changed-native')
            with self.assertRaisesRegex(ValueError,'NATIVE_PROVENANCE'):
                record_renderer_policy_proof(registry,proof,restage)

    def test_saved_delivery_hash_join_not_name_and_no_recorded_credit(self):
        from vfx_parent_closure import reconcile_saved_effect_delivery
        source=dict(sha256='a'*64,engine='5.1.1')
        catalog=dict(niagara_systems=[dict(object='None.A',pack='P',source_sha256='a'*64,engine='5.1.1')])
        matrix=dict(rows=[dict(effect='/Game/A.A',source_sha256='a'*64,source_summary='summary',
            active_emitters=1,active_renderers=1,owners=[dict(emitter='A.Live')],
            calls=[dict(function='F',version=None,stage='spawn',emitter='A.Live'),
                dict(function='F',version='v1',stage='spawn',emitter='A.Live')])])
        summaries=dict(summary=dict(source=source,renderers=[dict(object='A.Live.Renderer',
            **{'class':'NiagaraSpriteRendererProperties'}),dict(object='A.Dead.Renderer',
            **{'class':'NiagaraSpriteRendererProperties'})]))
        result=reconcile_saved_effect_delivery(catalog,matrix,summaries)
        self.assertEqual(result['joined_source_inventory'],1)
        self.assertEqual(result['effects'][0]['effect'],'/Game/A.A')
        self.assertEqual(result['effects'][0]['authored_only_renderer_ids'],['A.Dead.Renderer'])
        self.assertEqual(len(result['semantic_call_index']),2)
        self.assertFalse(result['effects'][0]['ready']);self.assertIsNone(result['implementation_percent'])
        previous=dict(result);previous['effects'][0]['gate_evidence_refs']={'recorded':'finite-packet-pass'}
        repeated=reconcile_saved_effect_delivery(catalog,matrix,summaries,previous)
        self.assertEqual(repeated['effects'][0]['gate_evidence_refs'],{'recorded':'finite-packet-pass'})
        self.assertEqual(repeated['ready_effects'],0)
        with self.assertRaisesRegex(ValueError,'NOT_RESET'):
            reconcile_saved_effect_delivery(catalog,matrix,summaries,dict(ready_effects=1))

    def test_saved_delivery_continues_bad_sibling_and_refuses_silent_baseline_change(self):
        from vfx_parent_closure import reconcile_saved_effect_delivery
        catalog=dict(niagara_systems=[dict(object='Bad',pack='P',source_sha256='b'*64,engine='5.1'),
            dict(object='Good',pack='P',source_sha256='a'*64,engine='5.1')])
        matrix=dict(rows=[dict(effect='Good',source_sha256='a'*64,source_summary='summary',
            active_emitters=0,active_renderers=0,owners=[],calls=[])])
        result=reconcile_saved_effect_delivery(catalog,matrix,{'summary':dict(source=dict(sha256='a'*64,engine='5.1'))})
        self.assertEqual(len(result['effects']),2);self.assertEqual(result['joined_source_inventory'],1)
        self.assertEqual(result['independent_diagnostics'][0]['REASON_CODE'],'DELIVERY_MATRIX_HASH_JOIN_NOT_UNIQUE')
        with self.assertRaisesRegex(ValueError,'BASELINE_CHANGED'):
            reconcile_saved_effect_delivery(catalog,matrix,{},dict(baseline_digest='wrong'))

    def test_engine_function_gitdeps_use_exact_identity_and_conflict_safe_cache(self):
        import hashlib,tempfile
        from pathlib import Path
        from unittest.mock import patch,MagicMock
        from io import BytesIO
        from vfx_parent_closure import inspect_source_gitdeps,acquire_source_gitdeps
        identity='/Engine/Functions/A_0-1.A_0-1';path='Engine/Content/Functions/A_0-1.uasset';value=b'source'
        sha=hashlib.sha1(value).hexdigest()
        xml=('<DependencyManifest><File Name="'+path+'" Hash="'+sha+'"/>'
            '<Blob Hash="'+sha+'" PackHash="'+'a'*40+'" Size="6" PackOffset="0"/>'
            '<Pack Hash="'+'a'*40+'" RemotePath="UnrealEngine-123" Size="6" CompressedSize="30"/></DependencyManifest>').encode()
        process=MagicMock(stdout=BytesIO(xml),stderr=BytesIO());process.wait.return_value=0
        with patch('vfx_parent_closure.subprocess.Popen',return_value=process):
            locations=inspect_source_gitdeps({},'b'*40,[identity])
        self.assertEqual(locations['rows'][0]['file']['Hash'],sha)
        locations['rows'][0]['original_binary_identity_preserved']=True
        report=dict(current_source_gitdeps_locations=locations,current_source_gitdeps_transport=locations)
        with tempfile.TemporaryDirectory() as folder,patch('vfx_parent_closure.urllib.request.urlopen') as network:
            target=Path(folder)/'Functions/A_0-1.uasset';target.parent.mkdir();target.write_bytes(value)
            result=acquire_source_gitdeps(report,folder,prefix='Engine/Content/')
            network.assert_not_called();self.assertEqual(result['rows'][0]['status'],'REUSED_VERIFIED_ORIGINAL_REFERENCE')
        with self.assertRaisesRegex(ValueError,'CONTENT_ROOT'):acquire_source_gitdeps(report,'unused',prefix='Engine/')

    def renderer_core_fixture(self, directory):
        import json,hashlib
        from pathlib import Path
        source=Path(directory)/'source.json'
        rows=[];items=[];current=[]
        for index in range(2):
            owner=f'/Game/Test.Test.Emitter{index}.Renderer'
            serialized=f'/Game/Test.Test:Emitter{index}.Renderer'
            contract=dict(source_version='5.1.1',source_renderer=serialized,compiled_mask=1,
                bank_fields=['Particles.DynamicMaterialParameter',None,None,None],random_field='Particles.MaterialRandom')
            rows.append(dict(renderer=serialized,effect='/Game/Test.Test',source_renderer_material=contract))
            items.append(dict(id='RENDERER::'+owner,kind='RENDERER_CONSUMER'))
            current.append(dict(owner=owner,asset='/Game/Test.Test',source_identity_matches=True,input_failures=[],
                source_input_status='SAVED_SOURCE_DATASET_AND_CURRENT_FIELD_ROUTE',compiled_mask=1,
                bank_fields=contract['bank_fields'],random_field=contract['random_field'],
                source_contract_ref=str(source)+'#/current_material_dataset_bundle/rows/'+str(index)))
        source.write_text(json.dumps(dict(current_material_dataset_bundle=dict(rows=rows))))
        report=dict(completion_ledger=dict(items=items,implementation_reviews=[],parent_source_sha256='a'*64,source_scope_sha256='b'*64),
            current_renderer_inputs=dict(rows=current,provenance=[dict(path=str(source),sha256=hashlib.sha256(source.read_bytes()).hexdigest())]))
        return source,report

    def test_renderer_core_continues_bad_sibling_and_records_partial_only(self):
        import tempfile
        from pathlib import Path
        from types import SimpleNamespace
        from unittest.mock import patch
        from vfx_parent_closure import assess_selected_renderer_material_core
        repo=Path(__file__).resolve().parents[2]
        with tempfile.TemporaryDirectory() as directory:
            source,report=self.renderer_core_fixture(directory)
            report['current_renderer_inputs']['rows'][0]['compiled_mask']=0
            with patch('vfx_parent_closure.subprocess.run',return_value=SimpleNamespace(returncode=0,stderr='OK')):
                result=assess_selected_renderer_material_core(report,repo,source,Path(directory)/'receipt.json')
            self.assertEqual(result['partial_review_count'],1)
            self.assertEqual(len(result['independent_diagnostics']),1)
            self.assertFalse(result['binding_credit']);self.assertFalse(result['execution_credit'])
            self.assertEqual(report['completion_ledger']['implementation_reviews'][0]['verdict'],'PARTIAL')

    def test_renderer_core_failed_check_does_not_publish_reviews(self):
        import tempfile
        from pathlib import Path
        from types import SimpleNamespace
        from unittest.mock import patch
        from vfx_parent_closure import assess_selected_renderer_material_core
        repo=Path(__file__).resolve().parents[2]
        with tempfile.TemporaryDirectory() as directory:
            source,report=self.renderer_core_fixture(directory);receipt=Path(directory)/'receipt.json'
            with patch('vfx_parent_closure.subprocess.run',return_value=SimpleNamespace(returncode=1,stderr='controlled reject')):
                with self.assertRaisesRegex(ValueError,'CORE_CHECK_FAILED'):
                    assess_selected_renderer_material_core(report,repo,source,receipt)
            self.assertEqual(report['completion_ledger']['implementation_reviews'],[])
            self.assertFalse(receipt.exists())

    def test_renderer_core_never_downgrades_existing_complete_review(self):
        import tempfile
        from pathlib import Path
        from vfx_parent_closure import assess_selected_renderer_material_core
        with tempfile.TemporaryDirectory() as directory:
            source,report=self.renderer_core_fixture(directory)
            report['completion_ledger']['implementation_reviews']=[dict(id=report['completion_ledger']['items'][0]['id'],verdict='IMPLEMENTED')]
            with self.assertRaisesRegex(ValueError,'REFUSE_DOWNGRADE'):
                assess_selected_renderer_material_core(report,Path(__file__).resolve().parents[2],source,Path(directory)/'receipt.json')

    def test_renderer_core_stale_source_reconciliation_never_runs_tests(self):
        import tempfile
        from pathlib import Path
        from unittest.mock import patch
        from vfx_parent_closure import assess_selected_renderer_material_core
        with tempfile.TemporaryDirectory() as directory:
            source,report=self.renderer_core_fixture(directory)
            report['current_renderer_inputs']['provenance'][0]['sha256']='0'*64
            with patch('vfx_parent_closure.subprocess.run') as runner:
                with self.assertRaisesRegex(ValueError,'SOURCE_RECONCILIATION_STALE'):
                    assess_selected_renderer_material_core(report,Path(__file__).resolve().parents[2],source,Path(directory)/'receipt.json')
                runner.assert_not_called()
            self.assertEqual(report['completion_ledger']['implementation_reviews'],[])

    def test_renderer_core_reuses_only_same_runtime_source_and_member_test_result(self):
        import tempfile,json
        from pathlib import Path
        from types import SimpleNamespace
        from unittest.mock import patch
        from vfx_parent_closure import assess_selected_renderer_material_core
        repo=Path(__file__).resolve().parents[2]
        with tempfile.TemporaryDirectory() as directory:
            source,report=self.renderer_core_fixture(directory);receipt=Path(directory)/'receipt.json'
            with patch('vfx_parent_closure.subprocess.run',return_value=SimpleNamespace(returncode=0,stderr='OK')) as runner:
                assess_selected_renderer_material_core(report,repo,source,receipt)
                self.assertEqual(runner.call_count,1)
            with patch('vfx_parent_closure.subprocess.run') as runner:
                assess_selected_renderer_material_core(report,repo,source,receipt)
                runner.assert_not_called()
            old=json.loads(receipt.read_bytes());self.assertTrue(old['check']['runtime_test_reused'])
            old['inputs'][1]['sha256']='0'*64;receipt.write_text(json.dumps(old))
            with patch('vfx_parent_closure.subprocess.run',return_value=SimpleNamespace(returncode=0,stderr='OK')) as runner:
                assess_selected_renderer_material_core(report,repo,source,receipt)
                self.assertEqual(runner.call_count,1)
            self.assertFalse(json.loads(receipt.read_bytes())['check']['runtime_test_reused'])

    def test_scoped_diagnostic_owner_does_not_alias_unrelated_functions(self):
        import tempfile
        from pathlib import Path
        from vfx_parent_closure import scoped_current_owner_sha256
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/'owner.py'
            path.write_text('def checked():\n    return 1\n\ndef unrelated():\n    return 2\n')
            original=scoped_current_owner_sha256(path,'checked')
            path.write_text('def checked():\n    return 1\n\ndef unrelated():\n    return 3\n')
            self.assertEqual(scoped_current_owner_sha256(path,'checked'),original)
            path.write_text('def checked():\n    return 4\n\ndef unrelated():\n    return 3\n')
            self.assertNotEqual(scoped_current_owner_sha256(path,'checked'),original)
            with self.assertRaisesRegex(ValueError,'NOT_UNIQUE'):
                scoped_current_owner_sha256(path,'missing')
            path.write_text('@wrapper\ndef checked():\n    return 1\n')
            with self.assertRaisesRegex(ValueError,'DECORATED'):
                scoped_current_owner_sha256(path,'checked')
            path.write_text('def checked():\n    return 1\ndef checked():\n    return 2\n')
            with self.assertRaisesRegex(ValueError,'NOT_UNIQUE'):
                scoped_current_owner_sha256(path,'checked')

    def test_original_curve_bridge_keeps_real_signature_guards_and_source_guid(self):
        import copy
        from vfx_parent_closure import lower_original_curve_signature_node
        def pin(key,name,direction,typ):
            return dict(id=key,name=name,direction=direction,type={'object':typ})
        node=dict(id=7,kind='NiagaraNodeFunctionCall',function_script=None,
            source_properties={'NodeGuid':'01234567-89abcdef-01234567-89abcdef','Signature':{
                'properties':[dict(name='Name',value='SampleCurve',decode_status='decoded'),
                    dict(name='bMemberFunction',value=True,decode_status='decoded')]}},
            pins=[pin('r','Curve','input','/Script/Niagara.NiagaraDataInterfaceCurve'),
                pin('x','X','input','/Script/Niagara.NiagaraFloat'),
                pin('v','Value','output','/Script/Niagara.NiagaraFloat')])
        graph=dict(schema='solum.niagara-versioned-graph-ir/v1',nodes=[node])
        guid='0123456789ABCDEF0123456789ABCDEF'
        original=copy.deepcopy(graph)
        b,v,c=lower_original_curve_signature_node(graph,guid)
        self.assertEqual(v.width,1)
        self.assertEqual(b.instructions[-1]['op'],'NATIVE_CURVE')
        self.assertEqual(c['function'],'SampleCurve')
        self.assertEqual(graph,original)
        with self.assertRaisesRegex(ValueError,'NODE_NOT_UNIQUE'):
            lower_original_curve_signature_node(graph,'0'*32)
        wrong=copy.deepcopy(graph);wrong['nodes'][0]['pins'][0]['name']='ColorCurve'
        with self.assertRaisesRegex(ValueError,'SIGNATURE_OR_ENGINE_INVALID'):
            lower_original_curve_signature_node(wrong,guid)
        wrong=copy.deepcopy(graph);wrong['nodes'][0]['pins'][1]['type']['object']='/Script/CoreUObject.Vector3f'
        with self.assertRaisesRegex(ValueError,'SIGNATURE_OR_ENGINE_INVALID'):
            lower_original_curve_signature_node(wrong,guid)
        wrong=copy.deepcopy(graph);wrong['nodes'].append(copy.deepcopy(node))
        with self.assertRaisesRegex(ValueError,'NODE_NOT_UNIQUE'):
            lower_original_curve_signature_node(wrong,guid)

    def test_particle_clock_core_requires_current_selected_version_before_running(self):
        from pathlib import Path
        from vfx_parent_closure import assess_selected_particle_clock_core
        identity='/Niagara/Modules/Update/Lifetime/ParticleState.ParticleState'
        versions=('AE768863410258ABBB1ACA98A10435B9','5257D106491301709E7D6B9213DEE327')
        report=dict(completion_ledger=dict(items=[dict(id='REQ::GRAPH_FUNCTION_VERSION::'+identity+'@v')]))
        with self.assertRaisesRegex(ValueError,'REQUIREMENT_JOIN_MISSING'):
            assess_selected_particle_clock_core(report,Path('.'),Path('/unused'))
        report['completion_ledger']['items']=[dict(id='REQ::GRAPH_FUNCTION_VERSION::'+identity+'@'+v) for v in versions]
        with self.assertRaisesRegex(ValueError,'PREFLIGHT_STALE'):
            assess_selected_particle_clock_core(report,Path('.'),Path('/unused'))
        report['current_particle_stage_preflight']=dict(current_credit_allowed=True,rows=[])
        with self.assertRaisesRegex(ValueError,'VERSION_NOT_JOINED'):
            assess_selected_particle_clock_core(report,Path('.'),Path('/unused'))

    def test_particle_producer_boundaries_keep_unknowns_and_do_not_grant_credit(self):
        import tempfile
        from pathlib import Path
        from vfx_parent_closure import assess_particle_producer_boundaries
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)
            owner=root/'apps/engine/src/main/java/com/solum/engine/vfx'
            owner.mkdir(parents=True)
            (owner/'SolumVfxBirthProgram.java').write_text(
                'currentCurveResolver.resolve(c.curveReceiver) CURRENT_NATIVE_CURVE_RECEIVER_UNAVAILABLE')
            closure=dict(rows=[dict(id='curve',family='NATIVE_CURVE',consumers=[{},{}]),
                dict(id='rng',family='RNG_CONTEXT',consumers=[{}]),
                dict(id='unknown',family='FUTURE_SOURCE_PORT',consumers=[{}])])
            result=assess_particle_producer_boundaries(closure,root)
            self.assertEqual(result['assigned_input_groups'],2)
            self.assertEqual(result['unassigned_input_groups'],['unknown'])
            self.assertFalse(result['accounting_complete'])
            curve,rng=result['groups']
            self.assertEqual(curve['external_reads'],2)
            self.assertEqual(curve['boundary_review'],'EXISTING_PORT_NOT_SELECTED_PARENT_BINDING')
            self.assertEqual(rng['boundary_review'],'OWNER_CONTRACT_CHANGED_REASSESS')
            self.assertFalse(curve['implementation_credit'])
            self.assertFalse(curve['binding_credit'])
            self.assertFalse(curve['execution_credit'])
            # One unreadable family must not hide another family's members.
            (owner/'SolumVfxBirthProgram.java').unlink()
            result=assess_particle_producer_boundaries(closure,root)
            self.assertEqual(result['assigned_input_groups'],2)
            self.assertEqual(len(result['independent_diagnostics']),2)
            self.assertFalse(assess_particle_producer_boundaries(dict(rows=[]),root)['accounting_complete'])

    def test_implementation_axis_is_separate_and_revokes_changed_code_or_check(self):
        import tempfile,json,hashlib,copy
        from pathlib import Path
        from vfx_parent_closure import reconcile_implementation_reviews
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);owner=root/'owner';owner.write_text('tested implementation')
            source=root/'source';source.write_text('exact selected source')
            receipt=root/'check.json';receipt.write_text(json.dumps(dict(
                schema='solum.implementation-check/v1',status='PASS',implementation_only=True,requirement_ids=['a'])))
            review=dict(id='a',scope='SELECTED_REQUIREMENT_IMPLEMENTATION_ONLY',
                parent_source_sha256='a'*64,source_scope_sha256='b'*64,source_rule_sha256='c'*64,
                criterion='Selected LUT core with declared current input port',source_semantics='Pinned source lookup',
                verdict='IMPLEMENTED',remaining_binding='Current parent receiver not bound',
                remaining_execution='Full-parent execution not run',inputs=[dict(
                    role=role,path=str(path) if role!='CURRENT_OWNER' else 'owner',
                    sha256=hashlib.sha256(path.read_bytes()).hexdigest()) for role,path in
                    [('SOURCE',source),('CURRENT_OWNER',owner),('CHECK_RECEIPT',receipt)]])
            report=dict(completion_ledger=dict(items=[dict(id='a',source_rule_sha256='c'*64,closed=False),
                dict(id='b',closed=False)],revision=6,membership_sha256='fixed',
                parent_source_sha256='a'*64,source_scope_sha256='b'*64,implementation_reviews=[review]))
            result=reconcile_implementation_reviews(report,root)
            self.assertEqual(result['verified_implementation_percent'],50)
            self.assertIsNone(result['actual_implementation_percent'])
            self.assertFalse(result['assessment_complete'])
            self.assertFalse(report['completion_ledger']['items'][0]['closed'])
            owner.write_text('changed')
            self.assertEqual(reconcile_implementation_reviews(report,root)['implemented'],0)
            owner.write_text('tested implementation')
            receipt.write_text('{}')
            self.assertEqual(reconcile_implementation_reviews(report,root)['implemented'],0)
            # Conflicting duplicate decisions must revoke BOTH, not keep first.
            receipt.write_text(json.dumps(dict(schema='solum.implementation-check/v1',status='PASS',
                implementation_only=True,requirement_ids=['a'])))
            report['completion_ledger']['implementation_reviews'].append(copy.deepcopy(review))
            result=reconcile_implementation_reviews(report,root)
            self.assertEqual(result['implemented'],0)
            self.assertEqual(len(result['independent_diagnostics']),2)

    def test_implementation_percent_becomes_computable_only_after_all_items_reviewed(self):
        from vfx_parent_closure import reconcile_implementation_reviews
        from pathlib import Path
        report=dict(completion_ledger=dict(items=[dict(id='a',closed=True)],revision=6,
            membership_sha256='fixed',implementation_reviews=[]))
        result=reconcile_implementation_reviews(report,Path('.'))
        self.assertEqual(result['verified_implementation_percent'],0)
        self.assertIsNone(result['actual_implementation_percent'])
        self.assertFalse(result['assessment_complete'])

    def test_current_codegen_reuses_only_byte_identical_retained_shader(self):
        import tempfile,json,hashlib,copy
        from pathlib import Path
        from vfx_parent_closure import revalidate_retained_gpu_codegen
        from ueassettool.gpu_particle_program import compile_gpu_particle_program,SOURCE_REVISION
        program=dict(sim_target='ENiagaraSimTarget::GPUComputeSim',source_sha256='a'*64,
            source_identity='/A.E.UpdateScript',local_space=True,source_version=None,
            instructions=[dict(op='CONST',kind='float',width=1,args=[],values=[1.])],
            fields={'Particles.Age':0})
        curves={'lookup_resources':{},'bindings':[]}
        _,old=compile_gpu_particle_program(program,curves,source_revision=SOURCE_REVISION)
        with tempfile.TemporaryDirectory() as temporary:
            root=Path(temporary);base=root/'warrior/ultimate/import_pipeline';base.mkdir(parents=True)
            files={base/'source_component_runtime_bundle.json':dict(source={'sha256':'a'*64},
                particle_stage_preflight={'rows':[dict(spawn={**program,'source_identity':'/A.E.SpawnScript'},update=program)]}),
                base/'decoded_source.json':dict(source={'engine':'5.1.1-23901901 ++UE5+Release-5.1','sha256':'a'*64}),
                base.parents[1]/'source_native_curve_bindings.json':curves}
            identities={}
            for path,value in files.items():
                raw=json.dumps(value).encode();path.write_bytes(raw);identities[str(path)]=hashlib.sha256(raw).hexdigest()
            compiler=root/'tools/ue_asset_tool/src/ueassettool/gpu_particle_program.py'
            compiler.parent.mkdir(parents=True);compiler.write_bytes(b'current compiler')
            manifest=dict(input_identities=identities,source_revision=SOURCE_REVISION,programs=[old])
            result=revalidate_retained_gpu_codegen(base,manifest,root)
            self.assertEqual(len(result['outputs']),1);self.assertFalse(result['new_gpu_execution'])
            self.assertFalse(result['full_parent_parity'])
            changed=copy.deepcopy(manifest);changed['programs'][0]['shader_sha256']='b'*64
            with self.assertRaisesRegex(ValueError,'CODEGEN_CHANGED'):revalidate_retained_gpu_codegen(base,changed,root)
            changed=copy.deepcopy(manifest);changed['programs']*=2
            with self.assertRaisesRegex(ValueError,'PROGRAM_AMBIGUOUS'):revalidate_retained_gpu_codegen(base,changed,root)
            (base/'source_component_runtime_bundle.json').write_bytes(b'{}')
            with self.assertRaisesRegex(ValueError,'INPUT_HASH_CHANGED'):revalidate_retained_gpu_codegen(base,manifest,root)

    def test_indexed_facing_gap_is_source_scoped_batch_and_revoked_when_branch_changes(self):
        import tempfile
        from pathlib import Path
        from vfx_parent_closure import assess_indexed_facing_composition,reconcile_current_finish_queue
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);current=root/'apps/engine/src/main/java/com/solum/engine/vfx/SolumFilamentHeroVfxPresenter.java'
            current.parent.mkdir(parents=True)
            current.write_text('if(selectedBirth!=null && selectedBirth.has(SolumVfxBirthProgram.Field.MESH_ORIENTATION)) {\n'
                'if(velocityFrame!=null || hasModule(layer,SolumVfxSystem.ModuleType.ANGULAR_VELOCITY))\n'
                'throw new Error("vfx_source_mesh_orientation_facing_update_not_bound");\n'
                'selectedBirth.writeMappedMeshOrientation(x); } boolean initialAxisApplied=false;')
            source=root/'source/bd14f12b6ec2153ef168a4ae958be8f68d3cd68b/Engine/Plugins/FX/Niagara/Shaders/Private/NiagaraMeshParticleUtils.ush'
            source.parent.mkdir(parents=True);source.write_text('case MESH_FACING_VELOCITY:\n'
                'if (Params.FacingMode != MESH_FACING_DEFAULT) {SRT.Rotation = mul(SRT.Rotation, FacingMat);}')
            def row(name,mode):
                return dict(owner=name,asset='/A',source_class='/Script/Niagara.NiagaraMeshRendererProperties',
                    properties=[dict(name='FacingMode',value_ue_text=mode),
                        dict(name='MeshOrientationBinding',value_ue_text='bBindingExistsOnSource=True')])
            report={'current_renderer_property_transport':{'rows':[row('a','Velocity'),row('b','Velocity'),row('c','CameraPlane')]}}
            found=assess_indexed_facing_composition(report,root,root/'source')
            self.assertEqual(len(found['findings']),1)
            self.assertEqual([c['owner'] for c in found['findings'][0]['consumers']],['a','b'])
            self.assertFalse(found['execution_credit'])
            report['current_indexed_facing_composition']=found
            identity=found['findings'][0]['requirement_ids'][0]
            report['completion_ledger']={'items':[dict(id=identity,kind='BEHAVIOR_REQUIREMENT',
                package='RENDERER_RESOURCES',closed=False)],'membership_sha256':'fixed'}
            self.assertEqual(reconcile_current_finish_queue(report)['counts'],{'CONFIRMED_GAP':1})
            current.write_text('changed implementation')
            changed=assess_indexed_facing_composition(report,root,root/'source')
            self.assertEqual(changed['findings'],[])
            self.assertEqual(len(changed['independent_diagnostics']),1)
            report['current_indexed_facing_composition']=changed
            self.assertEqual(reconcile_current_finish_queue(report)['counts'],{'UNASSESSED':1})

    def test_renderer_conditionals_keep_inactive_active_unknown_and_no_credit_separate(self):
        from pathlib import Path
        from vfx_parent_closure import assess_renderer_conditional_requirements,reconcile_current_finish_queue
        source=Path('/root/.local/state/solum-codex/644af050bc09e8fe/stage2_ue_source')
        if not source.exists():self.skipTest('pinned Niagara source unavailable')
        identity='REQ::RENDERER_PROPERTY::/Script/Niagara.NiagaraMeshRendererProperties::LockedAxis'
        def report(value):
            return dict(current_renderer_property_transport=dict(rows=[dict(owner='mesh',properties=
                [dict(name='bLockedAxisEnable',value_ue_text=value)])],requirement_rows=
                [dict(id=identity,consumers=[dict(owner='mesh')])]))
        for selector,expected in [('False','SOURCE_INACTIVE'),('True','SOURCE_ACTIVE_OR_MIXED'),
                ('false','UNASSESSED'),(None,'UNASSESSED')]:
            r=report(selector);assessment=assess_renderer_conditional_requirements(r,source)
            self.assertEqual(assessment['rows'][0]['state'],expected)
            self.assertFalse(assessment['implementation_credit'])
            r['current_renderer_conditional_requirements']=assessment
            r['completion_ledger']=dict(membership_sha256='fixed',items=[dict(id=identity,kind='BEHAVIOR_REQUIREMENT',
                package='RENDERER_RESOURCES',closed=False)])
            self.assertEqual(reconcile_current_finish_queue(r)['counts'],{'UNASSESSED':1})
            self.assertEqual(r['completion_ledger']['items'][0]['source_branch_selection']['state'],expected)
        r=report('False');r['current_renderer_property_transport']['rows'][0]['properties'].append(
            dict(name='bLockedAxisEnable',value_ue_text='True'))
        self.assertEqual(assess_renderer_conditional_requirements(r,source)['rows'][0]['state'],'UNASSESSED')

    def test_renderer_conditional_changed_source_never_grants_inactive_credit(self):
        import tempfile
        from pathlib import Path
        from vfx_parent_closure import assess_renderer_conditional_requirements
        with tempfile.TemporaryDirectory() as directory:
            report=dict(current_renderer_property_transport=dict(rows=[dict(owner='r',properties=[
                dict(name='SortMode',value_ue_text='None')])],requirement_rows=[dict(
                    id='REQ::RENDERER_PROPERTY::/Script/Niagara.NiagaraSpriteRendererProperties::CustomSortingBinding',
                    consumers=[dict(owner='r')])]))
            result=assess_renderer_conditional_requirements(report,Path(directory))
            self.assertEqual(result['rows'][0]['state'],'UNASSESSED')
            self.assertEqual(len(result['independent_diagnostics']),3)
            self.assertFalse(result['execution_credit'])

    def test_material_preflight_reuses_source_and_continues_failed_sibling(self):
        import tempfile,json,hashlib
        from pathlib import Path
        from unittest.mock import patch
        from ueassettool.errors import UEAssetError
        from vfx_parent_closure import assess_current_material_closure
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);content=root/'Content';content.mkdir();contracts=root/'contracts';contracts.mkdir()
            raw=b'original-source';(content/'A.uasset').write_bytes(raw);(content/'B.uasset').write_bytes(raw)
            doc=dict(status='VERIFIED',source=dict(engine='5.1.1',path=str(content/'A.uasset'),
                sha256=hashlib.sha256(raw).hexdigest()),material_instances=[],graph={},roots=[])
            (contracts/'A.material.json').write_text(json.dumps(doc))
            report=dict(retained_dependency_join=dict(requirements=[dict(stable_id=
                'MATERIAL_CHAIN_OBJECT::/Game/'+name+'.'+name) for name in ('A','B')]))
            report['retained_dependency_join']['requirements'].append(dict(
                stable_id='MATERIAL_CHAIN_OBJECT::/Game/../Invalid.Invalid'))
            with patch('ueassettool.material.export_material_contract',side_effect=UEAssetError('EXPECTED_B_REJECT')), \
                 patch('ueassettool.material_functions.expand_functions',return_value=(doc,[])), \
                 patch('ueassettool.material_plan.plan_material',return_value={}), \
                 patch('ueassettool.material_kernel.compile_material_stages',return_value=dict(
                     status='LOWERED_HOST_ONLY',blockers=[],required_inputs=[],active_output_slots=[])), \
                 patch('ueassettool.material_kernel.filament_adaptation_blockers',return_value=[]):
                result=assess_current_material_closure(report,contracts)
            self.assertEqual([r['status'] for r in result['rows']],['LOWERED_HOST_ONLY',
                'UNASSESSED_SOURCE_OR_PLAN','UNASSESSED_SOURCE_OR_PLAN'])
            self.assertIn('EXPECTED_B_REJECT',result['rows'][1]['diagnostic']['ACTUAL'])
            self.assertTrue(result['documents'][0]['reused']);self.assertFalse(result['execution_credit'])
            self.assertFalse((contracts/'B.material.json').exists())

    def test_material_preflight_reuse_revokes_changed_or_absent_input(self):
        import tempfile,hashlib
        from pathlib import Path
        from vfx_parent_closure import retain_current_material_closure
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/'source';path.write_bytes(b'old')
            old=dict(input_identities={str(path):hashlib.sha256(b'old').hexdigest()},rows=[])
            self.assertTrue(retain_current_material_closure(old)['current_credit_allowed'])
            path.write_bytes(b'new')
            self.assertFalse(retain_current_material_closure(old)['current_credit_allowed'])
            path.unlink()
            self.assertEqual(len(retain_current_material_closure(old)['reuse_diagnostics']),1)
            self.assertFalse(retain_current_material_closure({})['current_credit_allowed'])

    def test_material_preflight_queue_keeps_list_diagnostics_and_does_not_promote_admission(self):
        from vfx_parent_closure import reconcile_current_finish_queue
        identity='REQ::MATERIAL_CHAIN_OBJECT::/Game/A.A'
        report=dict(current_material_closure=dict(current_credit_allowed=True,rows=[dict(
            id=identity,status='BLOCKED',consumer_requirements=['ONE','TWO'])]),completion_ledger=dict(
                membership_sha256='fixed',items=[dict(id=identity,closed=False,kind='BEHAVIOR_REQUIREMENT',
                    package='MATERIAL_PROGRAM')]))
        result=reconcile_current_finish_queue(report)
        self.assertEqual(result['counts'],{'UNASSESSED':1})
        self.assertIn('ONE',result['shared_batches'][0]['detail'])
        report['current_material_closure']['rows'][0]['status']='LOWERED_HOST_ONLY'
        self.assertEqual(reconcile_current_finish_queue(report)['counts'],{'PARTIAL':1})
        self.assertFalse(report['completion_ledger']['items'][0]['closed'])

    def test_renderer_source_property_batch_recovers_values_not_implementation(self):
        import tempfile,json,gzip,hashlib
        from pathlib import Path
        from vfx_parent_closure import assess_renderer_property_transport,reconcile_current_finish_queue
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);asset='/Game/A.A';owner=asset+'.E.R'
            source={'package':'/Game/A','status':'EXPORTED','package_saved':False,
                'package_dirty_after_load':True,'objects':[{'path':asset+':E.R',
                'class':'/Script/Niagara.NiagaraMeshRendererProperties','properties':[
                    {'name':'FacingMode','type':'ENiagaraMeshFacingMode','value_ue_text':'Velocity'}]}]}
            raw=gzip.compress(json.dumps(source).encode());rel='packages/'+hashlib.sha256(b'/Game/A').hexdigest()[:32]+'.json'
            (root/'packages').mkdir();(root/rel).write_bytes(raw)
            (root/'manifest.json').write_text(json.dumps({'schema':2,'source_sha256':'archive',
                'files':{rel:{'compact_bytes':len(raw),'source_sha256':'original'}}}))
            identity='REQ::RENDERER_PROPERTY::/Script/Niagara.NiagaraMeshRendererProperties::FacingMode'
            report={'saved_system_resources':{'systems':[{'asset':asset,'selected_renderer_dependencies':[
                {'object':owner,'serialized_property_names':['FacingMode']}]}]},
                'completion_ledger':{'items':[{'id':identity,'kind':'BEHAVIOR_REQUIREMENT',
                    'package':'RENDERER_RESOURCES','closed':False}],'membership_sha256':'fixed'}}
            found=assess_renderer_property_transport(report,root,[{'owner':owner,'program':{}}])
            self.assertEqual(found['recovered_renderers'],1)
            self.assertEqual(found['requirement_rows'][0]['consumers'][0]['value_ue_text'],'Velocity')
            self.assertTrue(found['rows'][0]['full_serialized_property_map_absent'])
            self.assertFalse(found['execution_credit'])
            self.assertEqual(found['supplied_binding_counts'],{'UNIQUE_PACKET':1})
            self.assertEqual(found['rows'][0]['controls_not_carried_by_supplied_packet'],['FacingMode'])
            report['current_renderer_property_transport']=found
            self.assertEqual(reconcile_current_finish_queue(report)['counts'],{'UNASSESSED':1})
            self.assertTrue(report['completion_ledger']['items'][0]['source_property_assessment']['source_values_available'])
            # A rejected independent sibling must not prevent the retained one.
            report['saved_system_resources']['systems'].insert(0,{'asset':'/Game/Missing.Missing',
                'selected_renderer_dependencies':[{'object':'/Game/Missing.Missing.E.R'}]})
            again=assess_renderer_property_transport(report,root)
            self.assertEqual(again['recovered_renderers'],1)
            self.assertEqual(len(again['independent_diagnostics']),1)
            self.assertEqual(again['rows'][0]['supplied_binding_state'],'PACKET_NOT_SUPPLIED')
            # Values cannot stay silently current after cache tampering.
            (root/rel).write_bytes(b'changed')
            stale=assess_renderer_property_transport(report,root)
            self.assertEqual(stale['recovered_renderers'],0)
            self.assertEqual(stale['requirement_rows'],[])

    def test_renderer_source_property_duplicate_owner_does_not_choose_first(self):
        import tempfile,json,hashlib
        from pathlib import Path
        from vfx_parent_closure import assess_renderer_property_transport
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);obj={'path':'/Game/A.A:E.R','class':'RendererProperties','properties':[]}
            raw=json.dumps({'package':'/Game/A','status':'EXPORTED','objects':[obj,obj]}).encode()
            rel='packages/'+hashlib.sha256(b'/Game/A').hexdigest()[:32]+'.json'
            (root/'packages').mkdir();(root/rel).write_bytes(raw)
            (root/'manifest.json').write_text(json.dumps({'schema':2,'files':{rel:{'compact_bytes':len(raw)}}}))
            found=assess_renderer_property_transport({'saved_system_resources':{'systems':[
                {'asset':'/Game/A.A','selected_renderer_dependencies':[{'object':'/Game/A.A.E.R'}]}]}},root)
        self.assertEqual(found['recovered_renderers'],0)
        self.assertEqual(found['independent_diagnostics'][0]['REASON_CODE'],'RENDERER_EXPORTED_OWNER_NOT_UNIQUE')

    def test_gitdeps_frontier_retains_previous_original_binary_metadata(self):
        from unittest.mock import patch,MagicMock
        from io import BytesIO
        from vfx_parent_closure import inspect_source_gitdeps
        path='Engine/Plugins/FX/Niagara/Content/Functions/A.uasset'
        xml=('<DependencyManifest><File Name="'+path+'" Hash="blob"/>'
            '<Blob Hash="blob" PackHash="pack" Size="5" PackOffset="0"/>'
            '<Pack Hash="pack" CompressedSize="30" Size="5"/></DependencyManifest>').encode()
        process=MagicMock(stdout=BytesIO(xml),stderr=BytesIO());process.wait.return_value=0
        with patch('vfx_parent_closure.subprocess.Popen',return_value=process):
            result=inspect_source_gitdeps(dict(current_source_gitdeps_locations={'rows':[
                dict(path=path,identity='/Niagara/Functions/A.A')]}),'a'*40)
        self.assertEqual(len(result['rows']),1)
        self.assertEqual(result['rows'][0]['file']['Hash'],'blob')
        self.assertFalse(result['rows'][0]['runtime_credit'])

    def test_verified_builtin_cache_replay_does_not_download_pack(self):
        import hashlib,tempfile
        from pathlib import Path
        from unittest.mock import patch
        from vfx_parent_closure import acquire_source_gitdeps
        value=b'original';path='Engine/Plugins/FX/Niagara/Content/Functions/A.uasset'
        row=dict(path=path,identity='/Niagara/Functions/A.A',original_binary_identity_preserved=True,
            file={'Hash':hashlib.sha1(value).hexdigest()},blob={'Size':str(len(value)),'PackOffset':'0'},
            pack={'Hash':'a'*40,'RemotePath':'UnrealEngine-123','Size':str(len(value)),'CompressedSize':'30'})
        report=dict(current_source_gitdeps_locations={'source_revision':'original','rows':[row]},
            current_source_gitdeps_transport={'source_revision':'transport','rows':[row]})
        with tempfile.TemporaryDirectory() as folder,patch('vfx_parent_closure.urllib.request.urlopen') as network:
            target=Path(folder)/'Functions/A.uasset';target.parent.mkdir();target.write_bytes(value)
            result=acquire_source_gitdeps(report,folder)
            network.assert_not_called()
            self.assertEqual(result['rows'][0]['status'],'REUSED_VERIFIED_ORIGINAL_REFERENCE')
            target.write_bytes(b'changed!')
            result=acquire_source_gitdeps(report,folder)
            network.assert_not_called()
            self.assertEqual(result['rows'][0]['status'],'SOURCE_PACK_UNASSESSED')
            self.assertEqual(target.read_bytes(),b'changed!')

    def test_failed_stage_blocks_all_consumers_without_call_defect_or_acceptance_credit(self):
        from vfx_parent_closure import reconcile_current_finish_queue
        items=[dict(id='CALL::'+name,kind='SELECTED_CALL_CONSUMER',package='PARTICLE_PROGRAM',
            closed=False,source_signature=dict(emitter='E',stage=phase+'_script',function=name,version=None),
            affected_assets=['A']) for name,phase in [('first','spawn'),('second','spawn'),('third','update')]]
        report=dict(completion_ledger={'items':items,'membership_sha256':'fixed'},
            current_particle_stage_preflight=dict(current_credit_allowed=True,rows=[dict(asset='A',rows=[
                dict(emitter='E',spawn=dict(status='REJECTED',diagnostic={'ACTUAL':'Numeric::PI'}),
                    update=dict(status='BLOCKED_BY_DEPENDENCY',reason='SPAWN_OUTPUT_FIELDS_UNAVAILABLE'))])]))
        result=reconcile_current_finish_queue(report)
        self.assertEqual(result['counts'],{'BLOCKED_BY_DEPENDENCY':3})
        self.assertEqual(len(result['shared_batches']),2)
        self.assertTrue(all(not row['closed'] for row in items))
        self.assertTrue(all(row['current_assessment']['status']!='CONFIRMED_GAP' for row in items))
        report['current_particle_stage_preflight']['current_credit_allowed']=False
        self.assertEqual(reconcile_current_finish_queue(report)['counts'],{'UNASSESSED':3})
        self.assertTrue(all('containing_stage_failure_refs' not in row for row in items))

    def test_gitdeps_acquisition_rejects_changed_source_and_keeps_original_hash(self):
        import gzip,hashlib,tempfile
        from pathlib import Path
        from unittest.mock import patch
        from io import BytesIO
        from vfx_parent_closure import acquire_source_gitdeps
        value=b'original source reference';compressed=gzip.compress(value)
        path='Engine/Plugins/FX/Niagara/Content/Functions/A.uasset'
        row=dict(path=path,identity='/Niagara/Functions/A.A',original_binary_identity_preserved=True,
            file={'Hash':hashlib.sha1(value).hexdigest()},blob={'Size':str(len(value)),'PackOffset':'0'},
            pack={'Hash':'a'*40,'RemotePath':'UnrealEngine-123','Size':str(len(value)),'CompressedSize':str(len(compressed))})
        report=dict(current_source_gitdeps_locations={'source_revision':'old','rows':[row]},
            current_source_gitdeps_transport={'source_revision':'new','rows':[row]})
        with tempfile.TemporaryDirectory() as folder,patch('vfx_parent_closure.urllib.request.urlopen',
                return_value=BytesIO(compressed)):
            result=acquire_source_gitdeps(report,Path(folder))
            self.assertEqual((Path(folder)/'Functions/A.uasset').read_bytes(),value)
            self.assertFalse(result['runtime_credit'])
        bad=dict(row,file={'Hash':'b'*40})
        report['current_source_gitdeps_transport']['rows']=[bad]
        with self.assertRaisesRegex(ValueError,'IDENTITY_CHANGED'):acquire_source_gitdeps(report,Path('unused'))

    def test_containing_stage_lowering_is_partial_not_call_execution_or_acceptance(self):
        from vfx_parent_closure import reconcile_current_finish_queue
        item=dict(id='CALL::one',kind='SELECTED_CALL_CONSUMER',package='PARTICLE_PROGRAM',
            closed=False,source_signature=dict(emitter='E',stage='spawn_script',function='F',version=None),
            affected_assets=['A'])
        report=dict(completion_ledger={'items':[item],'membership_sha256':'fixed'},
            current_particle_stage_preflight=dict(current_credit_allowed=True,rows=[dict(asset='A',rows=[
                dict(emitter='E',spawn={'status':'LOWERED_NOT_EXECUTED'},update={'status':'REJECTED'})])]))
        result=reconcile_current_finish_queue(report)
        self.assertEqual(result['counts'],{'PARTIAL':1})
        self.assertFalse(item['closed'])
        self.assertIn('CALL_EXECUTION',item['current_assessment']['remaining_boundary'])
        report['current_particle_stage_preflight']['current_credit_allowed']=False
        result=reconcile_current_finish_queue(report)
        self.assertEqual(result['counts'],{'UNASSESSED':1})

    def test_particle_preflight_current_hash_reuse_revokes_changed_and_external_inputs(self):
        import tempfile,hashlib,inspect
        from pathlib import Path
        from vfx_parent_closure import retain_particle_stage_preflight,assess_cached_particle_stages
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'input';path.write_bytes(b'first')
            saved=dict(rows=[dict(preflight_function_sha256=hashlib.sha256(
                inspect.getsource(assess_cached_particle_stages).encode()).hexdigest(),current_lowering_input_identities=[dict(path=str(path),
                sha256=hashlib.sha256(b'first').hexdigest())])])
            self.assertTrue(retain_particle_stage_preflight(saved,[folder])['current_credit_allowed'])
            self.assertFalse(retain_particle_stage_preflight(saved,[path/'forbidden'])['current_credit_allowed'])
            path.write_bytes(b'changed')
            self.assertFalse(retain_particle_stage_preflight(saved,[folder])['current_credit_allowed'])

    def test_particle_module_candidates_collect_all_missing_original_sources(self):
        from vfx_parent_closure import acquire_particle_module_candidates
        from pathlib import Path
        report=dict(current_particle_stage_preflight={'rows':[dict(unresolved_source_graph_candidates=[
            dict(identity='/Niagara/A.A',selected_version='None',available_source_paths=[]),
            dict(identity='/Niagara/B.B',selected_version='pinned',available_source_paths=[])])]})
        result=acquire_particle_module_candidates(report,Path('not-created'))
        self.assertEqual(len(result['rows']),2)
        self.assertTrue(all(r['status']=='UNASSESSED_SOURCE_MODULE' for r in result['rows']))
        self.assertFalse(result['runtime_credit'])

    def test_particle_preflight_root_failure_keeps_siblings_and_existing_execution(self):
        import json
        from pathlib import Path
        from unittest.mock import patch
        from subprocess import CompletedProcess
        from vfx_parent_closure import reconcile_particle_stage_preflight
        systems=[dict(asset=name,source_sha256=name*64,emitter_stage_owners=[{}]) for name in ('a','b','c')]
        report=dict(retained_dependency_join={'systems':systems},current_delivery_reconciliation={
            'source_body_execution_coverage':{'rows':[dict(asset='c',execution='NATIVE')]}})
        receipt=dict(asset='b',rows=[],independent_diagnostics=[dict(OWNER='B',REASON_CODE='GAP',
            INPUT_STATE='source',EXPECTED='typed',ACTUAL='unbound',ACTION_TAKEN='reject')])
        with patch('vfx_parent_closure.subprocess.run',side_effect=[
                CompletedProcess([],1,'','bounded failure'),CompletedProcess([],0,json.dumps(receipt),'')]) as worker:
            result=reconcile_particle_stage_preflight(report,Path('cache'),Path('motion'),Path('curves'),Path('source'))
        self.assertEqual(worker.call_count,2)
        self.assertEqual(len(result['rows']),3)
        self.assertEqual(len(result['independent_diagnostics']),2)
        self.assertEqual(result['rows'][2]['status'],'REUSE_EXISTING_BODY_EXECUTION')
        self.assertFalse(result['runtime_credit'])

    def test_source_caller_cache_lossless_dedup_keeps_stage_version_headers(self):
        import tempfile
        from pathlib import Path
        from vfx_parent_closure import pack_source_caller_graphs,write_source_caller_cache,load_source_caller_cache
        graphs={identity:dict(source_identity=identity,selected_version=version,version_mode='SERIALIZED',
            nodes=[{'id':1,'source_properties':{'Literal':[1,2,3]}}],edges=[],status='VERIFIED')
            for identity,version in [('Spawn','one'),('Update','two')]}
        refs,payloads=pack_source_caller_graphs(graphs)
        self.assertEqual(len(payloads),1)
        saved=dict(schema='solum.source-caller-graph-cache/v2',graphs=refs,graph_payloads=payloads)
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'cache.json';other=Path(folder)/'other.json'
            write_source_caller_cache(path,saved);write_source_caller_cache(other,saved)
            restored=load_source_caller_cache(path)
            self.assertEqual(path.read_bytes(),other.read_bytes())
            self.assertTrue(path.read_bytes().startswith(b'\x1f\x8b'))
            self.assertFalse(list(Path(folder).glob('.source-callers-*')))
        self.assertEqual(restored['graphs'],graphs)

    def test_source_caller_cache_changed_shared_payload_rejected(self):
        import tempfile,json
        from pathlib import Path
        from vfx_parent_closure import pack_source_caller_graphs,load_source_caller_cache
        refs,payloads=pack_source_caller_graphs({'A':dict(source_identity='A',nodes=[],edges=[])})
        next(iter(payloads.values()))['nodes']=[{'changed':True}]
        saved=dict(schema='solum.source-caller-graph-cache/v2',graphs=refs,graph_payloads=payloads)
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'cache.json';path.write_text(json.dumps(saved))
            with self.assertRaisesRegex(ValueError,'CONTENT_HASH'):load_source_caller_cache(path)

    def test_source_caller_replay_never_decodes_missing_roots_or_repeats_existing_body_proof(self):
        import tempfile
        from pathlib import Path
        from unittest.mock import patch
        from vfx_parent_closure import reconcile_source_caller_graph_cache
        report=dict(retained_dependency_join={'systems':[dict(asset='Existing',source_sha256='a'*64),
            dict(asset='New',source_sha256='b'*64)]},current_delivery_reconciliation={
                'source_body_execution_coverage':{'rows':[dict(asset='Existing',execution='CPU',emitter='E')]}})
        with tempfile.TemporaryDirectory() as folder,patch('vfx_parent_closure.subprocess.run') as worker:
            result=reconcile_source_caller_graph_cache(report,Path(folder))
        worker.assert_not_called()
        self.assertEqual([r['status'] for r in result['rows']],
            ['REUSE_EXISTING_SCOPED_BODY_IR_NO_REDECODE','SOURCE_CALLER_IR_NOT_PREPARED'])

    def test_source_caller_worker_failure_does_not_hide_independent_root(self):
        import tempfile,json
        from pathlib import Path
        from unittest.mock import patch
        from subprocess import CompletedProcess
        from vfx_parent_closure import reconcile_source_caller_graph_cache
        report=dict(retained_dependency_join={'systems':[dict(asset='A',source_sha256='a'*64),
            dict(asset='B',source_sha256='b'*64)]},current_delivery_reconciliation={
                'source_body_execution_coverage':{'rows':[]}})
        good=dict(status='REUSED_SOURCE_STRUCTURAL_IR',graphs=2,runtime_credit=False)
        with tempfile.TemporaryDirectory() as folder,patch('vfx_parent_closure.subprocess.run',side_effect=[
                CompletedProcess([],1,'','bounded failure'),CompletedProcess([],0,json.dumps(good),'')]) as worker:
            result=reconcile_source_caller_graph_cache(report,Path(folder),acquire=True)
        self.assertEqual(worker.call_count,2)
        self.assertEqual(result['rows'][1]['status'],'REUSED_SOURCE_STRUCTURAL_IR')
        self.assertEqual(result['independent_diagnostics'][0]['OWNER'],'A')
        self.assertFalse(result['rows'][1]['runtime_credit'])

    def test_curve_catalog_checks_all_siblings_without_current_execution_credit(self):
        import tempfile,json,hashlib
        from pathlib import Path
        from vfx_parent_closure import reconcile_native_curve_catalog
        resource=dict(channels=1,intervals=1,minimum=0,inverse=1,values=[0,1],source_sha256='a'*64)
        key=hashlib.sha256(json.dumps(resource,sort_keys=True,separators=(',',':')).encode()).hexdigest()
        def row(slot,lookup):return dict(effect='SomeNewEffect',script='SomeNewEffect.UpdateScript',
            slot=slot,receiver='Source.Receiver'+str(slot),lookup_ref=lookup,
            source_class='/Script/Niagara.NiagaraDataInterfaceCurve',source_sha256='a'*64,source_version='5.1')
        packet=dict(schema='solum.native-curve-bindings/v1',source_version='5.1',
            lookup_resources={key:resource},bindings=[row(0,'unknown'),{'effect':[]},row(1,key)])
        report=dict(systems=[{'asset':'SomeNewEffect'}],parent_source={'engine':'5.1'})
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'catalog.json';path.write_text(json.dumps(packet))
            result=reconcile_native_curve_catalog(report,path)
        self.assertEqual(result['selected_resources_verified'],1)
        self.assertEqual(len(result['independent_diagnostics']),2)
        self.assertFalse(result['rows'][0]['current_binding_verified'])
        self.assertFalse(result['rows'][0]['current_execution_verified'])

    def test_curve_catalog_wrong_source_version_does_not_reuse_resource_credit(self):
        import tempfile,json
        from pathlib import Path
        from vfx_parent_closure import reconcile_native_curve_catalog
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'catalog.json';path.write_text(json.dumps(dict(
                schema='solum.native-curve-bindings/v1',source_version='5.0')))
            result=reconcile_native_curve_catalog(dict(systems=[],parent_source={'engine':'5.1'}),path)
        self.assertEqual(result['rows'],[])
        self.assertIn('SOURCE_VERSION',result['independent_diagnostics'][0]['ACTUAL'])

    def test_curve_catalog_duplicate_quarantines_first_row_and_later_receiver_survives(self):
        import tempfile,json,hashlib
        from pathlib import Path
        from vfx_parent_closure import reconcile_native_curve_catalog
        resource=dict(channels=1,intervals=0,minimum=0,inverse=1,values=[1],source_sha256='a'*64)
        key=hashlib.sha256(json.dumps(resource,sort_keys=True,separators=(',',':')).encode()).hexdigest()
        def row(slot):return dict(effect='E',script='E.Update',slot=slot,receiver='E.Curve',
            lookup_ref=key,source_class='/Script/Niagara.NiagaraDataInterfaceCurve',source_sha256='a'*64,source_version='5.1')
        packet=dict(schema='solum.native-curve-bindings/v1',source_version='5.1',lookup_resources={key:resource},
            bindings=[row(0),row(0),row(1)])
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'catalog.json';path.write_text(json.dumps(packet))
            result=reconcile_native_curve_catalog(dict(systems=[{'asset':'E'}],parent_source={'engine':'5.1'}),path)
        self.assertEqual([r['slot'] for r in result['rows']],[1])
        self.assertEqual(result['selected_resources_verified'],1)
        self.assertIn('DUPLICATE',result['independent_diagnostics'][0]['ACTUAL'])

    def test_semantic_reuse_groups_exact_dependencies_not_names_or_effects(self):
        from vfx_parent_closure import build_semantic_reuse_index
        def rule(identity,digest):return dict(id=identity,kind='BEHAVIOR_REQUIREMENT',
            source_rule_sha256=digest,source_ref='#/source',current_code_owners=[])
        a='REQ::GRAPH_FUNCTION_VERSION::A@v1';b='REQ::GRAPH_FUNCTION_VERSION::A@v2'
        def call(identity,dep,asset):return dict(id=identity,kind='SELECTED_CALL_CONSUMER',
            dependencies=[dep],affected_assets=[asset],current_assessment={})
        items=[rule(a,'a'*64),rule(b,'b'*64),call('one',a,'Portal'),call('two',a,'Ultimate'),
            call('three',b,'Ultimate'),call('bad','unknown','Unknown')]
        result=build_semantic_reuse_index(dict(completion_ledger={'items':items}))
        self.assertEqual((result['selected_calls'],result['exactly_joined_calls'],result['shared_rule_units']),(4,3,2))
        largest=result['review_units'][0]
        self.assertEqual(largest['consumer_ids'],['one','two'])
        self.assertEqual(largest['affected_assets'],['Portal','Ultimate'])
        self.assertEqual(largest['no_automatic_credit_axes'],['binding','execution','parity'])
        self.assertEqual(result['independent_diagnostics'][0]['OWNER'],'bad')
        self.assertIsNone(result['actual_implementation_percent'])

    def test_inventory_reader_collects_all_bad_inputs_and_reuses_valid_alias(self):
        import tempfile,hashlib
        from pathlib import Path
        from vfx_parent_closure import inspect_json_inputs
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);good=root/'good.json';bad=root/'bad.json';array=root/'array.json'
            good.write_bytes(b'{"original":true}');bad.write_bytes(b'{broken');array.write_bytes(b'[]')
            docs,refs,errors=inspect_json_inputs(dict(bad=bad,missing=root/'missing.json',
                good=good,alias=good,array=array))
        self.assertEqual(set(docs),{'good','alias'})
        self.assertIs(docs['good'],docs['alias'])
        self.assertEqual({r['OWNER'] for r in errors},{'bad','missing','array'})
        self.assertEqual(len(refs),2)
        self.assertEqual(refs[0]['sha256'],hashlib.sha256(b'{"original":true}').hexdigest())

    def test_cli_bad_inventory_keeps_old_membership_and_checks_material_sibling(self):
        import tempfile,json,subprocess,sys
        from pathlib import Path
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);parent=root/'parent.json';routes=root/'routes.json'
            bindings=root/'bindings.json';programs=root/'programs.json';output=root/'report.json'
            parent.write_text('{broken');routes.write_text('[]');bindings.write_text('[]')
            programs.write_text('[]');old=dict(completion_ledger={'item_ids':['old-required'],'revision':6})
            output.write_text(json.dumps(old))
            p=subprocess.run([sys.executable,str(Path(__file__).with_name('vfx_parent_closure.py')),
                '--parent',str(parent),'--owner-routes',str(routes),'--bindings',str(bindings),
                '--prepared-programs',str(programs),'--output',str(output)],capture_output=True,text=True)
            result=json.loads(output.read_text())
        self.assertEqual(p.returncode,2,p.stderr)
        self.assertEqual(result['completion_ledger'],old['completion_ledger'])
        failure=result['last_failed_input_batch']
        self.assertEqual({r['OWNER'] for r in failure['independent_diagnostics'] if r['REASON_CODE']=='INVENTORY_INPUT_UNAVAILABLE'},
            {'parent','owner_routes'})
        self.assertTrue(failure['prepared_materials']['independent_diagnostics'])
        self.assertFalse(failure['baseline_replaced'])
        self.assertFalse(failure['current_credit_allowed'])

    def test_cli_broken_saved_report_preserved_and_all_input_failures_collected(self):
        import tempfile,json,subprocess,sys
        from pathlib import Path
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);parent=root/'parent.json';routes=root/'routes.json'
            bindings=root/'bindings.json';output=root/'report.json'
            parent.write_text('[]');routes.write_text('{broken');bindings.write_text('[]')
            output.write_bytes(b'{damaged-baseline')
            p=subprocess.run([sys.executable,str(Path(__file__).with_name('vfx_parent_closure.py')),
                '--parent',str(parent),'--owner-routes',str(routes),'--bindings',str(bindings),
                '--output',str(output)],capture_output=True,text=True)
            saved=output.read_bytes();diagnostic=json.loads(p.stdout)
        self.assertEqual(p.returncode,2,p.stderr)
        self.assertEqual(saved,b'{damaged-baseline')
        self.assertEqual(len(diagnostic['independent_diagnostics']),4)
        self.assertEqual(sum(r['REASON_CODE']=='PREVIOUS_REPORT_NOT_REPLACED'
            for r in diagnostic['independent_diagnostics']),1)
        self.assertEqual({r['OWNER'] for r in diagnostic['independent_diagnostics'] if r['REASON_CODE']=='INVENTORY_INPUT_UNAVAILABLE'},
            {'parent','owner_routes'})
        self.assertFalse(diagnostic['baseline_replaced'])

    def test_previous_report_never_silently_discards_baseline(self):
        import tempfile,json
        from pathlib import Path
        from vfx_parent_closure import load_previous_report
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'parent.json'
            self.assertEqual(load_previous_report(path),{})
            old=b'{"completion_ledger":{"revision":6}}'
            path.write_bytes(old)
            self.assertEqual(load_previous_report(path)['completion_ledger']['revision'],6)
            with self.assertRaisesRegex(ValueError,'BUDGET'):load_previous_report(path,budget=1)
            self.assertEqual(path.read_bytes(),old)
            path.write_bytes(b'{broken')
            with self.assertRaises(json.JSONDecodeError):load_previous_report(path)
            self.assertEqual(path.read_bytes(),b'{broken')
            path.write_bytes(b'[]')
            with self.assertRaisesRegex(ValueError,'SCHEMA'):load_previous_report(path)
            self.assertEqual(path.read_bytes(),b'[]')

    def test_bad_code_candidate_does_not_hide_later_sibling_or_read_outside_repo(self):
        import tempfile
        from pathlib import Path
        from vfx_parent_closure import audit_completion_links
        with tempfile.TemporaryDirectory() as folder:
            parent=Path(folder);repo=parent/'repo';repo.mkdir()
            (repo/'good.java').write_text('CurrentOwner')
            (parent/'outside.java').write_text('PrivateOutside')
            (repo/'link.java').symlink_to(parent/'outside.java')
            items=[dict(id='bad',source_ref='#/source',dependencies=[],current_code_owners=[
                dict(path='good.java',locations=None),dict(path='link.java',symbol='PrivateOutside')]),
                dict(id='good',source_ref='#/source',dependencies=[],current_code_owners=[
                    dict(path='good.java',symbol='CurrentOwner')])]
            report=dict(source={},completion_ledger={'items':items},finish_plan={})
            result=audit_completion_links(report,repo)
        self.assertEqual(result['rows'][1]['code_location_state'],'CANDIDATES_VERIFIED')
        self.assertEqual({r['REASON_CODE'] for r in result['independent_diagnostics']},
            {'OWNER_CANDIDATE_INVALID','OWNER_UNAVAILABLE'})
        self.assertIn('OWNER_PATH_ESCAPES_REPO',str(result['independent_diagnostics']))
        self.assertFalse(result['structural_links_valid'])

    def test_environment_frame_boundary_reports_connection_not_missing_api_or_parent_gap(self):
        import tempfile
        from pathlib import Path
        from vfx_parent_closure import assess_environment_frame_boundary
        base='apps/engine/src/main/java/com/solum/engine/'
        files={
            base+'environment/p63/SolumFilamentEnvironmentAdapter.java':
                'vfxRuntime.beginFrame( state.frameRevision, dt, runtimeActive || heroEnabled, vfxSceneQuery, '
                'vfxCameraPositionScratch[0], vfxCameraPositionScratch[1], vfxCameraPositionScratch[2], '
                'vfxCameraForwardScratch[0], vfxCameraForwardScratch[1], vfxCameraForwardScratch[2], '
                'state.fog.color[0], state.fog.color[1], state.fog.color[2]);',
            base+'vfx/SolumVfxRuntime.java':'public void beginFrame(SolumVfxFrameContext context) { frameContext = context; }',
            base+'vfx/SolumVfxFrameContext.java':'ambientFogB, null); this.worldValues = worldValues; worldValues==null?Float.NaN:'}
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            for name,text in files.items():
                path=root/name;path.parent.mkdir(parents=True,exist_ok=True);path.write_text(text)
            result=assess_environment_frame_boundary(root)
            (root/(base+'environment/p63/SolumFilamentEnvironmentAdapter.java')).write_text('vfxRuntime.beginFrame(actualContext);')
            changed=assess_environment_frame_boundary(root)
        self.assertEqual(result['state'],'CONFIRMED_ENVIRONMENT_CONNECTION_GAP_NOT_MISSING_RUNTIME_API')
        self.assertFalse(result['runtime_context_api_missing'])
        self.assertFalse(result['selected_parent_gap_certified'])
        self.assertEqual(changed['state'],'UNASSESSED_CURRENT_ENVIRONMENT_FRAME_WIRING')
        self.assertIsNone(changed['runtime_context_api_missing'])

    def test_batch_diagnostics_collect_all_independent_receipts_not_unknowns(self):
        from vfx_parent_closure import collect_batch_diagnostics
        def receipt(owner):return dict(OWNER=owner,REASON_CODE='FAILED_VALUE',INPUT_STATE=1,
            EXPECTED=2,ACTUAL=1,ACTION_TAKEN='KEEP_UNKNOWN')
        a=receipt('a');b=receipt('b')
        report=dict(first={'independent_diagnostics':[a]},second={'independent_diagnostics':[b,a]},
            metadata={'status':'UNASSESSED','reason':'Not implementation proof'},
            current_finish_queue={'shared_batches':[dict(status='CONFIRMED_GAP'),dict(status='BLOCKED_BY_DEPENDENCY')]})
        result=collect_batch_diagnostics(report)
        self.assertEqual(result['independent_causal_receipts'],2)
        self.assertEqual(len(result['shared_causal_groups']),2)
        self.assertEqual(len(next(r for r in result['causal_receipts'] if r['receipt']['OWNER']=='a')['refs']),2)
        self.assertEqual(len(result['current_confirmed_gap_refs']),1)
        self.assertIsNone(result['actual_implementation_percent'])

    def test_batch_diagnostics_identity_change_is_not_engine_implementation_gap(self):
        from vfx_parent_closure import collect_batch_diagnostics
        report=dict(artifacts=[dict(state='CURRENT_BYTES_CHANGED'),dict(state='CURRENT_BYTES_MATCH')],
            current_finish_queue={'shared_batches':[]})
        result=collect_batch_diagnostics(report)
        self.assertEqual(result['independent_causal_receipts'],0)
        self.assertEqual(len(result['recorded_evidence_identity_barriers']),1)
        self.assertEqual(result['current_confirmed_gap_refs'],[])

    def test_identity_sidecar_keeps_changed_missing_and_invalid_siblings(self):
        import tempfile,hashlib
        from pathlib import Path
        from vfx_parent_closure import reconcile_identity_sidecar
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);(root/'stable.bin').write_bytes(b'stable');(root/'changed.bin').write_bytes(b'new')
            identity=root/'identity.sha256'
            identity.write_text(hashlib.sha256(b'stable').hexdigest()+'  stable.bin\n'+
                hashlib.sha256(b'old').hexdigest()+'  changed.bin\n'+'a'*64+'  missing.bin\n'+'malformed\n')
            result=reconcile_identity_sidecar(identity,[root])
        self.assertEqual(result['counts'],{'CURRENT_BYTES_MATCH':1,'CURRENT_BYTES_CHANGED':1,'ARTIFACT_UNAVAILABLE':1})
        self.assertEqual(len(result['independent_diagnostics']),1)
        self.assertFalse(result['full_build_dependency_closure_verified'])

    def test_identity_sidecar_outside_root_never_read_or_full_build_certified(self):
        import tempfile
        from pathlib import Path
        from vfx_parent_closure import reconcile_identity_sidecar
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);identity=root/'identity.sha256';identity.write_text('a'*64+'  /outside/auth\n')
            result=reconcile_identity_sidecar(identity,[root])
            empty=reconcile_identity_sidecar(identity,[])
        self.assertEqual(result['rows'][0]['state'],'OUTSIDE_ALLOWED_ROOTS_NOT_READ')
        self.assertIsNone(result['rows'][0]['current_sha256'])
        self.assertFalse(result['full_build_dependency_closure_verified'])
        self.assertEqual(empty['independent_diagnostics'][0]['ACTUAL'],'IDENTITY_ALLOWED_ROOTS_REQUIRED')

    def test_completion_links_all_siblings_missing_dependencies_and_cycle(self):
        import tempfile
        from pathlib import Path
        from vfx_parent_closure import audit_completion_links
        items=[dict(id='a',source_ref='#/source/good',dependencies=['b','missing']),
            dict(id='b',source_ref='#/source/missing',dependencies=['a']),
            dict(id='c',source_ref='#/source/good',dependencies=[])]
        report=dict(source={'good':{}},completion_ledger={'items':items},finish_plan={})
        with tempfile.TemporaryDirectory() as folder:result=audit_completion_links(report,Path(folder))
        self.assertEqual(len(result['rows']),3)
        self.assertEqual({d['REASON_CODE'] for d in result['independent_diagnostics']},
            {'COMPLETION_DEPENDENCY_UNRESOLVED','COMPLETION_REFERENCE_UNRESOLVED','COMPLETION_DEPENDENCY_CYCLE'})
        self.assertEqual(result['rows'][2]['independent_errors'],0)
        self.assertFalse(result['structural_links_valid'])
        self.assertIsNone(result['actual_implementation_percent'])

    def test_completion_links_current_identity_and_symbols_not_behavior_credit(self):
        import tempfile,hashlib
        from pathlib import Path
        from vfx_parent_closure import audit_completion_links
        raw=b'actualHandler';digest=hashlib.sha256(raw).hexdigest()
        candidates=[dict(path='owner.java',symbol='actualHandler',sha256=digest),
            dict(path='owner.java',symbol='actualHandler',sha256='f'*64),
            dict(path='owner.java',symbol='absent',sha256=digest),
            dict(path='missing.java',symbol='missing')]
        items=[dict(id=str(i),source_ref='#/source',current_code_owners=[c]) for i,c in enumerate(candidates)]
        report=dict(source={},completion_ledger={'items':items},finish_plan={})
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);(root/'owner.java').write_bytes(raw)
            result=audit_completion_links(report,root)
        self.assertEqual(result['source_files_read'],2)
        self.assertEqual(result['rows'][0]['code_location_state'],'CANDIDATES_VERIFIED')
        self.assertFalse(result['rows'][0]['behavior_execution_certified'])
        self.assertEqual({d['REASON_CODE'] for d in result['independent_diagnostics']},
            {'OWNER_IDENTITY_CHANGED','OWNER_SYMBOL_UNRESOLVED','OWNER_UNAVAILABLE'})

    def test_completion_links_rfc6901_escaping_and_invalid_owner_keep_siblings(self):
        import tempfile
        from pathlib import Path
        from vfx_parent_closure import audit_completion_links
        report=dict(source={'a/b~c':{}},completion_ledger={'items':[
            dict(id='a',source_ref='#/source/a~1b~0c',current_code_owners=[dict(path=['bad'])]),
            dict(id='b',source_ref='#/source/a~1b~0c')]},finish_plan={})
        with tempfile.TemporaryDirectory() as folder:result=audit_completion_links(report,Path(folder))
        self.assertEqual(result['rows'][0]['references'][0]['state'],'RESOLVED_NOT_SEMANTIC_PROOF')
        self.assertEqual(result['rows'][1]['independent_errors'],0)
        self.assertEqual(result['independent_diagnostics'][0]['REASON_CODE'],'OWNER_CANDIDATE_INVALID')

    def test_completion_links_reject_external_paths_and_foreign_evidence(self):
        import tempfile
        from pathlib import Path
        from vfx_parent_closure import audit_completion_links
        report=dict(source={},completion_ledger={'items':[dict(id='a',source_ref='#/source',
            current_code_owners=[dict(path='../outside.java')],current_assessment={'evidence_refs':['file:///foreign']})]},finish_plan={})
        with tempfile.TemporaryDirectory() as folder:result=audit_completion_links(report,Path(folder))
        self.assertEqual(len(result['independent_diagnostics']),2)
        self.assertEqual(result['rows'][0]['code_candidates'][0]['state'],'OWNER_UNAVAILABLE')

    def diagnostic_namespace(self):
        from argparse import Namespace
        from vfx_parent_closure import DIAGNOSTIC_PATH_INPUTS,DIAGNOSTIC_LIST_INPUTS,DIAGNOSTIC_BOOL_INPUTS
        values={name:None for name in (*DIAGNOSTIC_PATH_INPUTS,*DIAGNOSTIC_LIST_INPUTS)}
        values.update({name:False for name in DIAGNOSTIC_BOOL_INPUTS})
        return Namespace(**values,current_controller_preflight=False)

    def test_resume_generic_parent_reuses_inputs_not_asset_name_or_long_refresh(self):
        import tempfile,json
        from pathlib import Path
        from vfx_parent_closure import diagnostic_inputs,apply_resume_inputs
        original=self.diagnostic_namespace()
        original.parent=Path('/different/Portal.actor_plan.json');original.bindings=[Path('/different/bindings.json')]
        original.output=Path('/old/output.json');original.renderer_inputs=Path('/shared/renderers.json')
        original.current_owner_inventory=True;original.current_controller_preflight=True
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'report.json';path.write_text(json.dumps({'diagnostic_inputs':diagnostic_inputs(original)}))
            resumed=self.diagnostic_namespace();apply_resume_inputs(resumed,path)
            self.assertEqual(resumed.output,path)
        self.assertEqual(resumed.parent,original.parent)
        self.assertEqual(resumed.bindings,original.bindings)
        self.assertTrue(resumed.current_owner_inventory)
        self.assertFalse(resumed.current_controller_preflight)

    def test_resume_explicit_scope_override_and_invalid_profile_reject(self):
        import tempfile,json
        from pathlib import Path
        from vfx_parent_closure import diagnostic_inputs,apply_resume_inputs
        original=self.diagnostic_namespace();original.parent=Path('/old/parent')
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'report.json';profile=diagnostic_inputs(original)
            path.write_text(json.dumps({'diagnostic_inputs':profile}))
            resumed=self.diagnostic_namespace();resumed.parent=Path('/new/parent');resumed.output=Path('/new/report')
            apply_resume_inputs(resumed,path)
            self.assertEqual(resumed.parent,Path('/new/parent'));self.assertEqual(resumed.output,Path('/new/report'))
            profile['paths']['shell_command']='must_not_execute'
            path.write_text(json.dumps({'diagnostic_inputs':profile}))
            with self.assertRaisesRegex(ValueError,'RESUME_INPUT_FIELDS_INVALID'):
                apply_resume_inputs(self.diagnostic_namespace(),path)

    def test_component_defaults_scoped_source_reuse_keeps_unknown_build_and_siblings(self):
        import tempfile,json
        from pathlib import Path
        from vfx_parent_closure import reconcile_component_defaults
        source={'package':'/A','sha256':'a'*64,'engine':'5.1.1'}
        components=[dict(identity='/A.Root',member_guid='b'*32,member_name='Root'),
            dict(identity='/A.Child',member_guid='c'*32,member_name='Child')]
        sample=[dict(member_guid='b'*32,member_name='Root',native_world=[1.0]*16),
            dict(member_guid='c'*32,member_name='Child',native_world=[float('nan')]*16)]
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'truth.json';path.write_text(json.dumps(dict(status='NATIVE_COMPONENT_TREE_PARTIAL_PASS',
                owners=[dict(source=source,initial={'components':sample},moved={'components':sample})])))
            result=reconcile_component_defaults(dict(parent_source=source,components=components),path)
        self.assertEqual(result['rows'][0]['state'],'RETAINED_SOURCE_COMPONENT_TREE_WITNESS')
        self.assertEqual(result['rows'][1]['state'],'UNASSESSED_COMPONENT_RECEIPT_JOIN')
        self.assertFalse(result['current_execution_certified'])
        self.assertEqual(result['rows'][0]['build_identity'],'UNAVAILABLE')
        self.assertEqual(len(result['independent_diagnostics']),1)

    def test_component_receipt_wrong_owner_hash_never_counts(self):
        import tempfile,json
        from pathlib import Path
        from vfx_parent_closure import reconcile_component_defaults
        source={'package':'/A','sha256':'a'*64,'engine':'5.1.1'}
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'truth.json';path.write_text(json.dumps(dict(status='NATIVE_COMPONENT_TREE_PARTIAL_PASS',
                owners=[dict(source=dict(source,sha256='b'*64))])))
            result=reconcile_component_defaults(dict(parent_source=source,components=[]),path)
        self.assertEqual(result['rows'],[])
        self.assertEqual(result['independent_diagnostics'][0]['REASON_CODE'],'COMPONENT_DEFAULT_RECEIPT_UNASSESSED')

    def test_finish_plan_all_remaining_ids_assigned_without_guessing_code_percent(self):
        from vfx_parent_closure import attach_finish_plan
        items=[dict(id='a',source_ref='#/a',closed=True),
            dict(id='b',source_ref='#/b',closed=False,dependencies=['a'],
                current_assessment={'status':'UNASSESSED','evidence_refs':[]}),
            dict(id='c',source_ref='#/c',closed=False,dependencies=['b'],
                current_assessment={'status':'PARTIAL','evidence_refs':['#/proof']})]
        queue=dict(counts={'CLOSED':1,'UNASSESSED':1,'PARTIAL':1},shared_batches=[
            dict(id='batch-b',package='OWNER_WORLD',item_ids=['b']),
            dict(id='batch-c',package='PARTICLE_PROGRAM',item_ids=['c'])])
        report=dict(completion_ledger=dict(items=items,revision=1,membership_sha256='fixed',scope='SUPPLIED'),
            current_finish_queue=queue)
        result=attach_finish_plan(report)
        self.assertEqual((result['accepted_contracts'],result['total_contracts'],result['remaining_contracts']),(1,3,2))
        self.assertEqual(result['verified_acceptance_percent'],33.333333)
        self.assertEqual(result['user_phase_progress']['classified'],2)
        self.assertEqual(result['user_phase_progress']['remaining_unassessed'],1)
        self.assertEqual(result['user_phase_progress']['percent'],66.67)
        self.assertIsNone(result['actual_implementation_percent'])
        self.assertFalse(result['user_requested_actual_implementation_percentage_task_complete'])
        self.assertEqual(result['unassigned_remaining'],0)
        self.assertEqual(items[2]['finish_batch_ids'],['batch-c'])
        self.assertEqual(queue['shared_batches'][1]['unclosed_dependencies'],['b'])
        self.assertEqual(result['independent_diagnostics'],[])

    def test_finish_plan_missing_assignment_stays_visible(self):
        from vfx_parent_closure import attach_finish_plan
        report=dict(completion_ledger=dict(items=[dict(id='a',source_ref='#/a',closed=False,
            current_assessment={'status':'UNASSESSED'})],revision=1,membership_sha256='fixed',scope='SUPPLIED'),
            current_finish_queue=dict(counts={'UNASSESSED':1},shared_batches=[]))
        result=attach_finish_plan(report)
        self.assertEqual(result['unassigned_remaining'],1)
        self.assertEqual(result['independent_diagnostics'][0]['REASON_CODE'],'FINISH_ASSIGNMENT_NOT_UNIQUE')
        self.assertEqual(result['verified_acceptance_percent'],0)

    def renderer_input_fixture(self, folder):
        import json
        from pathlib import Path
        repo=Path(folder);owners=repo/'apps/engine/src/main/java/com/solum/engine/vfx'
        owners.mkdir(parents=True)
        (owners/'SolumVfxBirthProgram.java').write_text('public enum Field { DYNAMIC("Particles.DynamicMaterialParameter",4), RANDOM("Particles.MaterialRandom",1); public final String sourceName; } RendererMaterialBindings')
        (owners/'SolumVfxImportedSemanticAdapter.java').write_text('sourceRendererMaterialBindings')
        (owners/'SolumFilamentHeroVfxPresenter.java').write_text('SourceMaterialHostInputs sourceMaterialBindings writeMesh')
        def source(emitter):
            return dict(effect='/Game/A.A',emitter='/Game/A.A:'+emitter,
                renderer='/Game/A.A:'+emitter+'.NiagaraMeshRendererProperties_0',unresolved=[],
                source_renderer_material=dict(schema='solum.vfx-source-renderer-material/v1',
                    source_renderer='/Game/A.A:'+emitter+'.NiagaraMeshRendererProperties_0',
                    source_emitter='/Game/A.A:'+emitter,source_version='5.1.1',
                    source_capture_sha256='a'*64,stream_contract='SOLUM_INDEXED39_BANKS0123_RANDOM_MASK_V1',
                    host_policy='PARTICLE_BINDINGS_EXCLUDE_HOST_STORE',compiled_mask=1,
                    bank_fields=['Particles.DynamicMaterialParameter',None,None,None],random_field='Particles.MaterialRandom',
                    source_vf_defaults=[1.0]*16+[0.0],source_programs=[dict(path='/Game/A.A:'+emitter+'.SpawnScript',
                        version='A'*32,source_synchronized=True,compile_status='NCS_UpToDate',attributes_sha256='b'*64)]))
        rows=[source('E'),source('F')]
        report={'renderer_reconciliation':{'renderers':[
            dict(owner='/Game/A.A.'+e+'.NiagaraMeshRendererProperties_0',asset='/Game/A.A',
                source_identity_matches=True,consumer_domain='SURFACE_OUTPUT',current_binding=None) for e in ('E','F')]+[
            dict(owner='/Game/A.A.Camera.Component',asset='/Game/A.A',source_identity_matches=True,
                consumer_domain='SOURCE_COMPONENT_INSTANCE',current_binding=None)]}}
        path=repo/'input.json';path.write_text(json.dumps({'current_material_dataset_bundle':{'rows':rows}}))
        return repo,path,rows,report

    def test_renderer_source_input_join_all_selected_and_camera_not_surface_gap(self):
        import tempfile
        from vfx_parent_closure import reconcile_renderer_inputs
        with tempfile.TemporaryDirectory() as folder:
            repo,path,rows,report=self.renderer_input_fixture(folder)
            result=reconcile_renderer_inputs(report,path,repo)
        self.assertEqual(result['counts'],{'SAVED_SOURCE_DATASET_AND_CURRENT_FIELD_ROUTE':2,
            'NOT_APPLICABLE_COMPONENT_OUTPUT':1})
        self.assertEqual(result['independent_diagnostics'],[])
        self.assertTrue(all(not row['full_closed'] for row in result['rows']))

    def test_renderer_input_faults_do_not_hide_independent_siblings(self):
        import tempfile,json
        from vfx_parent_closure import reconcile_renderer_inputs
        with tempfile.TemporaryDirectory() as folder:
            repo,path,rows,report=self.renderer_input_fixture(folder)
            rows[0]['source_renderer_material']['bank_fields'][0]=['bad']
            rows[0]['source_renderer_material']['compiled_mask']=True
            rows[0]['source_renderer_material']['source_programs'][0]['source_synchronized']=False
            path.write_text(json.dumps({'current_material_dataset_bundle':{'rows':[None,{'effect':[]},*rows]}}))
            result=reconcile_renderer_inputs(report,path,repo)
        self.assertEqual(result['rows'][1]['source_input_status'],'SAVED_SOURCE_DATASET_AND_CURRENT_FIELD_ROUTE')
        self.assertGreaterEqual(len(result['independent_diagnostics']),4)
        self.assertIn('COMPILED_MASK',result['rows'][0]['input_failures'])
        self.assertIn('SOURCE_COMPILED_PROGRAM_WITNESS',result['rows'][0]['input_failures'])

    def test_renderer_input_duplicate_identity_gets_no_credit(self):
        import tempfile,json
        from vfx_parent_closure import reconcile_renderer_inputs
        with tempfile.TemporaryDirectory() as folder:
            repo,path,rows,report=self.renderer_input_fixture(folder)
            path.write_text(json.dumps({'current_material_dataset_bundle':{'rows':rows+[rows[0]]}}))
            result=reconcile_renderer_inputs(report,path,repo)
        self.assertEqual(result['rows'][0]['source_input_status'],'UNASSESSED')
        self.assertEqual(result['rows'][1]['source_input_status'],'SAVED_SOURCE_DATASET_AND_CURRENT_FIELD_ROUTE')

    def test_renderer_input_wrong_effect_suffix_never_matches(self):
        import tempfile,json
        from vfx_parent_closure import reconcile_renderer_inputs
        with tempfile.TemporaryDirectory() as folder:
            repo,path,rows,report=self.renderer_input_fixture(folder)
            rows[0]['effect']='/Game/Other.Other'
            path.write_text(json.dumps({'current_material_dataset_bundle':{'rows':rows}}))
            result=reconcile_renderer_inputs(report,path,repo)
        self.assertEqual(result['rows'][0]['source_input_status'],'UNASSESSED')
        self.assertEqual(result['rows'][1]['source_input_status'],'SAVED_SOURCE_DATASET_AND_CURRENT_FIELD_ROUTE')

    def test_parent_decal_join_reuses_only_exact_material_and_owner(self):
        import tempfile,json
        from pathlib import Path
        from unittest.mock import patch
        from vfx_parent_closure import assess_retained_parent_decals
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'material.json';path.write_text(json.dumps({'source':{'sha256':'a'*64},
                'roots':[{'object':'/Game/M.M'}]}))
            program=dict(source_material=str(path),artifact_verified=True,shader_source_verified=True)
            report=dict(parent_source={'package':'/Owner'},components=[dict(identity='/Owner.Decal',
                **{'class':'DecalComponent'},material='/Game/M.M')])
            bindings=[dict(owner='/Other',material='/Game/M.M',state='BLOCKED',reason_code='WRONG_OWNER'),
                dict(owner='/Owner',material='/Game/M.M',state='BLOCKED',reason_code='CURRENT_INPUT_REQUIRED')]
            with patch('vfx_parent_closure.assess_prepared_material_programs',return_value={'programs':[program]}),patch(
                'vfx_parent_closure.read_binding_inputs',return_value=(bindings,[],[])):
                result=assess_retained_parent_decals(report,folder)
        self.assertEqual(result['source_identified'],1)
        self.assertEqual(result['host_artifact_verified'],1)
        self.assertEqual(result['physical_executed'],0)
        self.assertEqual(result['rows'][0]['remaining_boundary'],'CURRENT_INPUT_REQUIRED')

    def test_finish_queue_material_artifact_not_native_closure(self):
        import tempfile,json
        from pathlib import Path
        from vfx_parent_closure import reconcile_current_finish_queue
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'material.json';path.write_text(json.dumps({'source':{
                'package':'/Game/M','sha256':'a'*64,'engine':'5.1'}}))
            item=dict(id='REQ::MATERIAL_CHAIN_OBJECT::/Game/M.M',kind='BEHAVIOR_REQUIREMENT',
                package='MATERIAL_PROGRAM',closed=False,source_ref='#/source')
            program=dict(artifact_verified=True,shader_source_verified=True,source_material=str(path),role='COLOR')
            report=dict(completion_ledger=dict(items=[item],membership_sha256='fixed'),
                retained_material_programs={'programs':[program,dict(program,role='RESOLVE',source_material='synthetic')]})
            result=reconcile_current_finish_queue(report)
        self.assertEqual(result['counts'],{'PARTIAL':1})
        self.assertEqual(result['independent_diagnostics'],[])
        self.assertEqual(len(result['material_source_inputs']),1)
        self.assertFalse(item['closed'])

    def test_finish_queue_owner_symbols_are_candidates_not_implementation(self):
        from vfx_parent_closure import reconcile_current_finish_queue
        items=[dict(id='ACTION::'+str(i),kind='OWNER_ACTION',package='OWNER_WORLD',
            closed=False,source_ref='#/source') for i in range(2)]
        actions=[dict(stable_id=str(i),operation='Activate',existing_handler={'runtime_symbol':'OwnerLifecycleActions'})
            for i in range(2)]
        result=reconcile_current_finish_queue(dict(completion_ledger=dict(items=items,membership_sha256='fixed'),
            owner_operation_assessment={'operations':actions}))
        self.assertEqual(result['counts'],{'UNASSESSED':2})
        self.assertEqual(len(result['shared_batches']),1)
        self.assertEqual(result['shared_batches'][0]['detail'],'Activate')

    def test_finish_queue_retains_fixed_membership_and_partial_scope(self):
        from vfx_parent_closure import reconcile_current_finish_queue
        item=dict(id='CALL::a',kind='SELECTED_CALL_CONSUMER',package='PARTICLE_PROGRAM',closed=False,
            source_ref='#/source',affected_assets=['/A'],source_signature=dict(emitter='/A.E',
                stage='emitter_update_script',function='/State',version=None))
        report=dict(completion_ledger=dict(items=[item],membership_sha256='fixed'),
            current_controller_preflight=dict(systems=[dict(asset='/A',rows=[dict(emitter='/A.E',
                module='/State',version=None,status='BODY_LOWERED')])]))
        result=reconcile_current_finish_queue(report)
        self.assertEqual(result['counts'],{'PARTIAL':1})
        self.assertFalse(item['closed'])
        self.assertIsNone(result['full_implementation_percent'])
        self.assertEqual(result['membership_sha256'],'fixed')
        self.assertEqual(result['assessment_percent'],100)

    def test_finish_queue_ambiguous_calls_get_no_lowering_credit(self):
        import copy
        from vfx_parent_closure import reconcile_current_finish_queue
        item=dict(id='CALL::a',kind='SELECTED_CALL_CONSUMER',package='PARTICLE_PROGRAM',closed=False,
            source_ref='#/source',affected_assets=['/A'],source_signature=dict(emitter='/A.E',
                stage='emitter_update_script',function='/State',version=None))
        second=copy.deepcopy(item);second['id']='CALL::b'
        report=dict(completion_ledger=dict(items=[item,second],membership_sha256='fixed'),
            current_controller_preflight=dict(systems=[dict(asset='/A',rows=[dict(emitter='/A.E',
                module='/State',version=None,status='BODY_LOWERED')])]))
        result=reconcile_current_finish_queue(report)
        self.assertEqual(result['counts'],{'UNASSESSED':2})
        self.assertEqual(len(result['shared_batches']),1)

    def test_finish_queue_stale_lowering_and_missing_packet_not_code_gap(self):
        from vfx_parent_closure import reconcile_current_finish_queue
        item=dict(id='RENDERER::/A.R',kind='RENDERER_CONSUMER',package='RENDERER_RESOURCES',
            source_ref='#/renderer',closed=False)
        report=dict(completion_ledger=dict(items=[item],membership_sha256='fixed'),
            current_controller_preflight=dict(reuse_validation={'current_credit_allowed':False}))
        result=reconcile_current_finish_queue(report)
        self.assertEqual(result['counts'],{'UNASSESSED':1})
        self.assertIn('NOT_PROOF_OF_MISSING_CODE',item['current_assessment']['remaining_boundary'])

    def test_controller_preflight_reuses_dict_findings_and_keeps_independent_system(self):
        import tempfile,json
        from pathlib import Path
        from unittest.mock import patch
        from vfx_parent_closure import assess_current_controller_preflight
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'source.json'
            path.write_text(json.dumps({'source':{'sha256':'a'*64}}))
            good=dict(asset='/A',source_summary=str(path),source_sha256='a'*64,
                emitter_stage_owners=[{'emitter':'/A.E'}])
            bad=dict(good,asset='/B',source_summary=str(Path(folder)/'absent.json'))
            motion={'source_engine':'5.1.1-23901901 ++UE5+Release-5.1',
                    'emitter_stage_scripts':{'/A.E':{}},'stages':[]}
            findings=[dict(status='BODY_LOWERED',reason='NOT_RUNTIME_ADMISSION',emitter='/A.E'),
                      dict(status='CONFIRMED_GAP',reason='OPERATOR_UNLOWERED',detail='Boolean::LogicNot'),
                      dict(status='CONFIRMED_GAP',reason='OPERATOR_UNLOWERED',detail='Math::Other')]
            report={'retained_dependency_join':{'systems':[good,bad]}}
            with patch('ueassettool.motion_plan.plan_motion',return_value=motion),patch(
                    'ueassettool.birth_program.inspect_source_emitter_batch',return_value={'findings':findings}):
                result=assess_current_controller_preflight(report)
        self.assertEqual(result['counts'],{'BODY_LOWERED':1,'CONFIRMED_GAP':2})
        self.assertEqual(len(result['independent_diagnostics']),1)
        self.assertEqual(result['lowering_progress']['percent'],33.33)
        self.assertEqual(len(result['shared_causes']),3)
        self.assertFalse(result['systems'][0]['runtime_admitted'])

    def test_controller_cache_change_revokes_credit_not_evidence(self):
        import tempfile,hashlib
        from pathlib import Path
        from vfx_parent_closure import retain_current_controller_preflight
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'dependency';path.write_bytes(b'old')
            old=dict(shared_source_refs=[dict(path=str(path),sha256=hashlib.sha256(b'old').hexdigest())],
                     counts={'BODY_LOWERED':2})
            valid=retain_current_controller_preflight(old)
            self.assertTrue(valid['reuse_validation']['current_credit_allowed'])
            path.write_bytes(b'new')
            changed=retain_current_controller_preflight(old)
        self.assertFalse(changed['reuse_validation']['current_credit_allowed'])
        self.assertEqual(changed['counts'],{'BODY_LOWERED':2})
        self.assertEqual(changed['reuse_validation']['changed_dependencies'],[str(path)])

    def test_native_dispatch_new_cases_not_rejected_as_old_sample_count(self):
        from vfx_parent_closure import validate_native_dispatch_counts
        physical=dict(programs=[{'source_identity':'/A'+str(i)+'.SpawnScript'} for i in range(6)]+
                               [{'source_identity':'/A'+str(i)+'.UpdateScript'} for i in range(6) for _ in range(4)]+
                               [{'source_identity':'/A'+str(i)+'.SpawnScript',
                                 'stage':'append_spawn_and_update','survivors_bit_preserved':True,
                                 'newborn_fractional_age_verified':True} for i in range(6)],
                      spawn_programs_executed=6,update_dispatches=30,
                      compaction=[{}]*12,compaction_dispatches=12)
        counters=validate_native_dispatch_counts(physical)
        self.assertEqual(counters['body_receipt_records'],36)
        self.assertEqual(counters['body_dispatches'],42)
        physical['update_dispatches']=24
        with self.assertRaisesRegex(ValueError,'COUNTERS_DISAGREE'):
            validate_native_dispatch_counts(physical)

    def test_delivery_stale_gpu_preserves_cpu_and_keeps_gpu_unassessed(self):
        import tempfile, hashlib
        from pathlib import Path
        from vfx_parent_closure import reconcile_delivery_slices
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);packet=root/'source_component_runtime_bundle.json'
            packet.write_bytes(b'{}')
            rows=[dict(source_particle_stage='/A.C'+str(i)+'.SpawnScript',
                execution='CPU_TYPED_SOURCE_POOL',actual_births=1,active_requested_births=1,
                alive_at_end=0,updates=1) for i in range(6)]
            rows.append(dict(source_particle_stage='/A.G.SpawnScript',
                execution='NATIVE_GPU_SOURCE_POOL_RENDERER_MIRROR',actual_births=1,
                body_dispatches=1,compaction_dispatches=1,cpu_body_execution=0,alive_at_end=0))
            receipt=dict(status='PASS',packet_sha256=hashlib.sha256(b'{}').hexdigest(),
                partial_bind_rejected=True,rendered_frames=0,emitter_controllers_bound=12,
                emission_receipts=rows)
            report={'systems':[], 'retained_controller_receipts':{'receipts':[
                dict(asset='/A',path=str(root/'receipt.json'),sha256='a'*64,receipt=receipt)]},
                'retained_dependency_join':{'systems':[dict(asset='/A',emitter_stage_owners=[
                    dict(emitter=r['source_particle_stage'].removesuffix('.SpawnScript'),
                         stages={'spawn_script':r['source_particle_stage']}) for r in rows])]}}
            result=reconcile_delivery_slices(report,root)
        coverage=result['source_body_execution_coverage']
        self.assertEqual(coverage['closed'],6)
        self.assertEqual(coverage['total'],7)
        self.assertEqual(coverage['rows'][-1]['status'],'UNASSESSED_CURRENT_BODY_EXECUTION')
        self.assertIsNone(result['final_implementation_percent'])

    def test_delivery_missing_native_evidence_does_not_manufacture_percent(self):
        import tempfile
        from pathlib import Path
        from vfx_parent_closure import reconcile_delivery_slices
        with tempfile.TemporaryDirectory() as folder:
            r=reconcile_delivery_slices({'systems':[]},Path(folder))
        self.assertEqual(r['retained_scope_verified'],0)
        self.assertEqual(r['unassessed_slices'],1)
        self.assertIsNone(r['final_implementation_percent'])
        self.assertEqual(r['independent_diagnostics'][0]['ACTION_TAKEN'],
            'KEEP_SLICE_UNASSESSED_CONTINUE_INDEPENDENT_SLICES')

    def test_delivery_current_packet_is_not_full_binding_or_parity(self):
        import tempfile
        from pathlib import Path
        from vfx_parent_closure import reconcile_delivery_slices
        report={'systems':[{'asset':'/A','instance_count':2}],
                'renderer_reconciliation':{'renderers':[
                    {'asset':'/A','owner':'/A.E.R','current_binding':{'state':'BLOCKED'},
                     'scoped_source_particle_receipts':[{'status':'PASS'}]}]}}
        with tempfile.TemporaryDirectory() as folder:r=reconcile_delivery_slices(report,Path(folder))
        row=r['remaining_system_bindings'][0]
        self.assertEqual(row['current_packet_rows'],1)
        self.assertEqual(row['scoped_particle_rows'],1)
        self.assertFalse(row['full_parent_binding_verified'])
        self.assertIsNone(r['final_implementation_percent'])

    def test_disabled_single_version_resolves_without_exposed_guess(self):
        from vfx_parent_closure import resolve_unversioned_script_record
        props={'bVersioningEnabled':'False','ExposedVersion':'B'*32,
            'VersionData':"((Version=(VersionGuid="+'A'*32+") ,Source=/Script/NiagaraEditor.NiagaraScriptSource'\"/Niagara/Test.Test:Source_0\"'))"}
        result=resolve_unversioned_script_record('/Niagara/Test.Test',props)
        self.assertEqual(result['selected_version'],'A'*32)
        self.assertFalse(result['graph_execution_proven'])
        props['bVersioningEnabled']='True'
        self.assertIsNone(resolve_unversioned_script_record('/Niagara/Test.Test',props)['selected_version'])

    def test_source_alias_keeps_actual_guid_and_no_execution_credit(self):
        function='/F.F';key='GRAPH_FUNCTION_VERSION::'+function+'@'+'0'*32
        report={'retained_dependency_join':{'requirements':[{'stable_id':key}],
            'systems':[{'asset':'/A','calls':[{'function':function}]}]},
            'retained_version_inputs':{'functions':[{'function':function,
                'status':'PROVEN_DISABLED_VERSION_SINGLE_RECORD','selected_version':'A'*32,
                'original_export_sha256':'b'*64,'source_body':'/F.F:Source'}]}}
        result=build_completion_ledger(report)
        row=next(x for x in result['items'] if x['kind']=='SELECTED_CALL_CONSUMER')
        self.assertEqual(row['requirement_join'],'PROVEN_UNVERSIONED_REQUEST_ID')
        self.assertEqual(row['selected_source_record']['version'],'A'*32)
        self.assertEqual(row['dependencies'],['REQ::'+key])
        self.assertFalse(row['closed'])

    def test_missing_version_manifest_preserves_unknown_consumers(self):
        import tempfile
        from pathlib import Path
        from vfx_parent_closure import assess_retained_version_inputs
        with tempfile.TemporaryDirectory() as directory:
            result=assess_retained_version_inputs({'systems':[{'calls':[{'function':'/F.F'}]}]},Path(directory))
            self.assertEqual(len(result['functions']),1)
            self.assertIsNone(result['functions'][0]['selected_version'])
            self.assertEqual(result['diagnostic']['ACTION_TAKEN'],'NO_SELECTION_CREDIT_KEEP_OTHER_PARENT_BRANCHES')

    def test_child_source_revision_is_not_hidden_by_unchanged_parent(self):
        report={'retained_dependency_join':{'systems':[{'asset':'/A','source_sha256':'a','calls':[]}]}}
        first=build_completion_ledger(report)
        report['retained_dependency_join']['systems'][0]['source_sha256']='b'
        changed=build_completion_ledger(report,first)
        self.assertEqual(changed['baseline_change']['added'],[])
        self.assertTrue(changed['baseline_change']['scope_source_changed'])

    def test_exposed_version_does_not_select_missing_call_version(self):
        import tempfile,json,hashlib
        from pathlib import Path
        from vfx_parent_closure import assess_retained_version_inputs
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);(root/'packages').mkdir()
            function='/Niagara/Test.Test';package='/Niagara/Test'
            rel='packages/'+hashlib.sha256(package.encode()).hexdigest()[:32]+'.json'
            raw=json.dumps({'package':package,'status':'EXPORTED','scripts':[
                {'path':function,'exposed_version':'A'*32}]}).encode()
            (root/rel).write_bytes(raw)
            (root/'manifest.json').write_text(json.dumps({'files':{rel:{'compact_bytes':len(raw)}}}))
            result=assess_retained_version_inputs({'systems':[{'calls':[{'function':function},
                {'function':'/Niagara/Missing.Missing'}]}]},root)
            self.assertEqual(len(result['functions']),2)
            row=next(x for x in result['functions'] if x['function']==function)
            self.assertEqual(row['exposed_version'],'A'*32)
            self.assertIsNone(row['selected_version'])
            self.assertIn('versioning_enabled',row['missing_selection_inputs'])
            self.assertTrue(any(x['status']=='UNASSESSED' for x in result['functions']))

    def test_known_scope_percentage_is_separate_from_inventory(self):
        report={'implementation_summary':{'blocks':[{'id':'SOURCE_POSTPROCESS_DOMAIN',
            'status':'NOT_IMPLEMENTED','remaining_action':'Exact after-tonemap consumer'}]}}
        result=build_completion_ledger(report)
        self.assertEqual(result['user_progress']['known_scope_acceptance_percent'],0.0)
        self.assertIsNone(result['user_progress']['percent'])
        self.assertEqual(result['accounting']['supplied_scope_accounted_percent'],100.0)
        self.assertEqual(result['remaining_work'][0]['action'],'Exact after-tonemap consumer')

    def test_unknown_calls_share_source_review_without_selecting_candidate(self):
        result=build_completion_ledger({'retained_dependency_join':{'requirements':[
            {'stable_id':'GRAPH_FUNCTION_VERSION::/F@00000000000000000000000000000000'}],
            'systems':[{'asset':'/A','calls':[{'function':'/F','emitter':'one'},
                {'function':'/F','emitter':'two'}]}]}})
        work=result['remaining_work'][0]
        self.assertEqual(len(work['shared_function_groups']),1)
        self.assertEqual(len(work['obligation_ids']),2)
        calls=[row for row in result['items'] if row['kind']=='SELECTED_CALL_CONSUMER']
        self.assertTrue(all(not row['dependencies'] and not row['closed'] for row in calls))
        self.assertTrue(all(row['retained_version_candidates'] for row in calls))

    def test_full_parent_device_requires_owner_and_resource_branches(self):
        report={'components':[{'identity':'c','material':'/M'}],
            'implementation_summary':{'blocks':[{'id':'FULL_PARENT_DEVICE_EXECUTION'},
                {'id':'FULL_PARENT_VIDEO_QUALITY'}]}}
        result=build_completion_ledger(report)
        device=next(row for row in result['items'] if row['id']=='GATE::FULL_PARENT_DEVICE_EXECUTION')
        self.assertIn('INSTANCE::c',device['dependencies'])
        self.assertIn('RESOURCE::/M',device['dependencies'])
        self.assertNotIn('GATE::FULL_PARENT_VIDEO_QUALITY',device['dependencies'])

    def test_dependency_revision_changes_without_new_members(self):
        report={'retained_dependency_join':{'requirements':[{'stable_id':'GRAPH_FUNCTION_VERSION::/F@v'}],
            'systems':[{'asset':'/A','calls':[{'function':'/F','version':'v'}]}]}}
        first=build_completion_ledger(report)
        previous=dict(first,dependency_sha256='obsolete')
        result=build_completion_ledger(report,previous)
        self.assertEqual(result['baseline_change']['added'],[])
        self.assertTrue(result['baseline_change']['dependency_changed'])

    def test_guid_format_join_does_not_invent_missing_version(self):
        version='0123456789ABCDEF0123456789ABCDEF'
        result=build_completion_ledger({'retained_dependency_join':{'requirements':[
            {'stable_id':'GRAPH_FUNCTION_VERSION::/F@'+version}],
            'systems':[{'asset':'/A','calls':[{'function':'/F','version':'01234567-89abcdef-01234567-89abcdef'},
                {'function':'/F','version':None}]}]}})
        states=[row['requirement_join'] for row in result['items'] if row['kind']=='SELECTED_CALL_CONSUMER']
        self.assertCountEqual(states,['EXACT_ID','UNASSESSED_SOURCE_REQUIREMENT_JOIN'])

    def test_completion_ledger_keeps_unmatched_call_and_missing_resource(self):
        result=build_completion_ledger({'retained_dependency_join':{'systems':[
            {'asset':'/A','calls':[{'function':'/Unknown','version':'v','stage':'Spawn','emitter':'e'}]}]},
            'components':[{'identity':'c','asset':'/A'}]})
        self.assertTrue(any(row['kind']=='SELECTED_CALL_CONSUMER' for row in result['items']))
        self.assertIn('RESOURCE::/A',result['item_ids'])
        self.assertEqual(result['user_progress']['closed'],0)
        self.assertIsNone(result['user_progress']['percent'])
        ids=set(result['item_ids'])
        self.assertTrue(all(edge['dependency'] in ids for edge in result['dependency_edges']))

    def test_completion_ledger_shared_calls_are_consumers_not_new_capabilities(self):
        call={'function':'/F','version':'v','stage':'Spawn','emitter':'e'}
        report={'retained_dependency_join':{'requirements':[
            {'stable_id':'GRAPH_FUNCTION_VERSION::/F@v','family':'PARTICLE_PROGRAM'}],
            'systems':[{'asset':'/A','calls':[call,call]},
                       {'asset':'/B','calls':[call]}]}}
        result=build_completion_ledger(report)
        self.assertEqual(result['counts']['BEHAVIOR_REQUIREMENT'],1)
        self.assertEqual(result['counts']['SELECTED_CALL_CONSUMER'],3)
        self.assertTrue(all(r['requirement_join']=='EXACT_ID' for r in result['items']
                            if r['kind']=='SELECTED_CALL_CONSUMER'))

    def test_completion_ledger_revision_changes_only_explicit_membership_or_source(self):
        report={'parent_source':{'sha256':'a'*64},'components':[{'identity':'one'}]}
        first=build_completion_ledger(report)
        same=build_completion_ledger(report,first)
        self.assertEqual(same['revision'],first['revision'])
        report['components'].append({'identity':'two'})
        changed=build_completion_ledger(report,same)
        self.assertEqual(changed['baseline_change']['added'],['INSTANCE::two'])
        self.assertTrue(changed['baseline_change']['requires_review'])
        report['parent_source']['sha256']='b'*64
        source=build_completion_ledger(report,changed)
        self.assertTrue(source['baseline_change']['source_changed'])

    def test_completion_ledger_conditional_cache_refs_not_required_execution(self):
        report={'nested_source_cache':{'packages':[{'serialized_dependency_candidates':[
            {'package':'/Inactive'}]}]}}
        result=build_completion_ledger(report)
        self.assertEqual(result['user_progress']['total'],0)
        self.assertFalse(result['conditional_candidates'][0]['mandatory_execution'])

    def test_completion_ledger_unknowns_are_not_confirmed_defects(self):
        report={'implementation_summary':{'blocks':[{'id':'SOURCE_POSTPROCESS_DOMAIN',
            'status':'NOT_IMPLEMENTED'}]},'shared_work_queue':{'independent_diagnostics':[
                {'REASON_CODE':'BAD_INPUT'}]}}
        result=build_completion_ledger(report)
        self.assertEqual(result['confirmed_work_gaps'],['GATE::SOURCE_POSTPROCESS_DOMAIN'])
        self.assertEqual(len(result['run_diagnostics']),1)
        self.assertEqual(result['user_progress']['closed'],0)

    def test_completion_ledger_reuses_only_exact_reviewed_proof_and_revokes_stale(self):
        import tempfile,hashlib
        from pathlib import Path
        report={'parent_source':{'sha256':'a'*64},'components':[{'identity':'one'}],
            'current_owner_inventory':{'requirements':[{'current_code_owners':[
                {'path':'owner','sha256':'b'*64,'available':True}]}]}}
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/'proof.json';path.write_bytes(b'reviewed scoped proof')
            review={'id':'INSTANCE::one','parent_source_sha256':'a'*64,
                'scope':'FULL_SELECTED_CURRENT_CONTRACT','reviewer_verdict':'PASS',
                'axes':{axis:'PASS' for axis in ('source','implementation','binding','execution','parity')},
                'current_owner_sha256':{'owner':'b'*64},
                'evidence':[{'path':str(path),'sha256':hashlib.sha256(path.read_bytes()).hexdigest()}]}
            result=build_completion_ledger(report,{'reviewed_closures':[review,None,{'id':'INSTANCE::one','axes':[]} ]})
            self.assertEqual(result['member_progress']['closed'],1)
            self.assertEqual(len(result['review_diagnostics']),2)
            path.write_bytes(b'changed')
            stale=build_completion_ledger(report,result)
            self.assertEqual(stale['member_progress']['closed'],0)
            self.assertIsNone(stale['user_progress']['percent'])

    def test_completion_ledger_dependency_blocks_even_reviewed_consumer(self):
        result=build_completion_ledger({'components':[{'identity':'one','asset':'/Missing'}]})
        self.assertEqual(result['member_progress']['remaining'],2)
        self.assertFalse(any(row['closed'] for row in result['items']))

    def test_implementation_count_does_not_promote_names_old_notes_or_host_compile_to_done(self):
        report={'retained_dependency_join':{'requirements':[
            {'stable_id':'a','family':'NATIVE_DATA','prior_implementation':'PARTIAL_HOST_ONLY',
             'prior_implementation_evidence':'old host test'},
            {'stable_id':'b','family':'MATERIAL_PROGRAM','prior_implementation':'UNASSESSED'}],
            'shared_groups':[{'family':'NATIVE_DATA','requirement_ids':['a']},
                             {'family':'MATERIAL_PROGRAM','requirement_ids':['b']}]},
            'current_owner_inventory':{'requirements':[
                {'stable_id':'a','current_code_owners':[{'available':False}]},
                {'stable_id':'b','current_code_owners':[{'available':True}]}]},
            'retained_material_programs':{'programs':[{'artifact_verified':True,
                                                     'shader_source_verified':False}]}}
        result=summarize_implementation(report)
        self.assertEqual(result['total_blocks'],4)
        self.assertEqual(result['counts']['IMPLEMENTED'],0)
        self.assertEqual(result['counts']['PARTIAL'],0)
        self.assertEqual(result['requirement_counts']['UNASSESSED'],2)
        self.assertEqual(result['unmapped_requirement_ids'],[])
        self.assertEqual(result['completion_percent'],0)

    def test_bad_program_row_and_role_do_not_hide_good_programs(self):
        import tempfile,json
        from pathlib import Path
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/'programs.json';path.write_text(json.dumps({'programs':[
                None,{'id':'blocked','status':'BLOCKED'}],
                'source_distortion_preparation':{'programs':None},
                'source_distortion_resolve':{'programs':[{'id':'resolve','status':'BLOCKED'}]}}))
            result=assess_prepared_material_programs([path])
        self.assertEqual([r['id'] for r in result['programs']],['blocked','resolve'])
        self.assertEqual(len(result['independent_diagnostics']),2)

    def test_real_postprocess_source_domain_is_a_gap_not_missing_proof(self):
        result=summarize_implementation({'nested_source_cache':{'packages':[{
            'package':'/Game/Post','cache_sha256':'a'*64,'objects':[
                {'class':'/Script/Engine.Material','path':'/Game/Post.Post','properties':[
                    {'name':'MaterialDomain','value_ue_text':'MD_PostProcess'},
                    {'name':'BlendableLocation','value_ue_text':'BL_AfterTonemapping'}]}]}]}})
        self.assertEqual(result['counts']['NOT_IMPLEMENTED'],1)
        block=result['blocks'][0]
        self.assertEqual(block['id'],'SOURCE_POSTPROCESS_DOMAIN')
        self.assertIn('FILAMENT_MATERIAL_DOMAIN_UNSUPPORTED:MD_PostProcess',
                      block['source_requirements'][0]['reason_codes'])

    def test_changed_shader_does_not_invalidate_good_siblings_or_claim_current_compile(self):
        import tempfile,json,hashlib
        from pathlib import Path
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);binary=root/'a.filamat';binary.write_bytes(b'compiled')
            source=root/'a.mat';source.write_bytes(b'current source')
            good={'id':'a','status':'COMPILED_HOST_ONLY','binary_path':str(binary),
                'binary_sha256':hashlib.sha256(b'compiled').hexdigest(),'source_path':str(source),
                'source_sha256':hashlib.sha256(b'current source').hexdigest()}
            packet=root/'programs.json';packet.write_text(json.dumps({'programs':[
                {**good,'id':'changed','source_sha256':'0'*64},good]}))
            result=assess_prepared_material_programs([packet])
        self.assertEqual(len(result['independent_diagnostics']),1)
        self.assertEqual(sum(r['shader_source_verified'] for r in result['programs']),1)
        self.assertTrue(all(r['artifact_verified'] for r in result['programs']))
        self.assertFalse(any(r['runtime_certified'] for r in result['programs']))

    def test_nested_package_cache_reuses_gzip_decoder_and_follows_siblings_after_missing_reference(self):
        import tempfile,json,hashlib,gzip
        from pathlib import Path
        with tempfile.TemporaryDirectory() as directory:
            cache=Path(directory);(cache/'packages').mkdir();files={}
            for package,refs in [('/Game/A','/Engine/B.B /Game/Missing.Missing'),('/Engine/B','/Game/A.A')]:
                rel='packages/'+hashlib.sha256(package.encode()).hexdigest()[:32]+'.json'
                raw=gzip.compress(json.dumps({'package':package,'status':'EXPORTED','objects':[
                    {'path':package+'.Class','properties':[{'name':'Reference','value_ue_text':refs}]}]}).encode())
                (cache/rel).write_bytes(raw);files[rel]={'compact_bytes':len(raw),'source_sha256':'a'*64}
            (cache/'manifest.json').write_text(json.dumps({'schema':2,'files':files,'source_sha256':'b'*64}))
            result=assess_cached_nested_packages({'dependencies':[{'package':'/Game/A'}]},cache)
        self.assertEqual([p['package'] for p in result['packages']],['/Game/A','/Engine/B'])
        self.assertEqual(len(result['independent_diagnostics']),1)
        self.assertEqual(result['independent_diagnostics'][0]['OWNER'],'/Game/Missing')
        self.assertEqual(result['unvisited_packages'],[])
        self.assertFalse(any(p['runtime_certified'] for p in result['packages']))

    def test_renderer_reconciliation_reuses_scoped_proof_not_visual_credit_or_fake_camera_material_gap(self):
        receipt={'path':'proof.json','sha256':'a'*64,'receipt':{'rendered_frames':0,'UE_parity':False,
            'emission_receipts':[{'source_particle_stage':'/A.e.SpawnScript','actual_births':2}]}}
        surface={'owner':'/A.e.mesh','class':'NiagaraMeshRendererProperties'}
        camera={'owner':'/A.cam.component','class':'NiagaraComponentRendererProperties',
            'renderer_requirements':{'source_references':['/A.cam.component.CameraShakeSourceComponent_0']}}
        result=reconcile_retained_renderer_audit({'systems':[
            {'renderer_obligations':[{'owner':'/A.e.mesh','binding_state':'HOST_BINDABLE_PHYSICAL_UNVERIFIED'}]}],
            'retained_controller_receipts':{'receipts':[receipt]},
            'retained_semantic_audit':{'systems':[
                {'asset':'/A','source_identity_matches':True,'renderers':[surface,camera]}]}})
        self.assertEqual(result['retained_renderer_count'],2)
        self.assertEqual(result['with_scoped_particle_receipt'],1)
        self.assertEqual(result['with_current_binding'],1)
        self.assertEqual(result['component_domains'],1)
        self.assertEqual(result['renderers'][1]['material_unknown_interpretation'],
                         'NOT_A_MISSING_SURFACE_MATERIAL_REQUIREMENT')
        self.assertFalse(any(r['closed'] for r in result['renderers']))

    def test_saved_audit_stream_keeps_changed_source_and_other_selected_systems_separate(self):
        import tempfile,json
        from pathlib import Path
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/'audit.json';path.write_text(json.dumps({'rows':[
                {'effect':'/A','source_sha256':'bad','renderers':[{'motion_blockers':['old']}]},
                {'effect':'/Foreign'},
                {'effect':'/B','source_sha256':'b'*64,'source_summary_sha256':'c'*64,
                 'renderers':[{'motion_blockers':[]}]}]},indent=2))
            result=assess_retained_semantic_audit({'systems':[
                {'asset':'/A','source_sha256':'a'*64},
                {'asset':'/B','source_sha256':'b'*64,'source_summary_sha256':'c'*64},
                {'asset':'/Missing'}]},path)
        self.assertEqual(len(result['systems']),2)
        self.assertEqual(len(result['independent_diagnostics']),1)
        self.assertEqual(result['unrepresented_systems'],['/Missing'])
        self.assertTrue(result['systems'][1]['source_identity_matches'])
        self.assertTrue(all(s['state']=='HISTORICAL_REQUIREMENT_REVIEW_NOT_CURRENT_GAP_PROOF'
                            for s in result['systems']))

    def test_saved_audit_duplicate_quarantines_both_but_checks_later_assets(self):
        import tempfile,json
        from pathlib import Path
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'audit.json';path.write_text(json.dumps({'rows':[
                {'effect':'/A','source_sha256':'a'*64},
                {'effect':'/A','source_sha256':'a'*64},
                {'effect':'/B','source_sha256':'b'*64}]},indent=2))
            result=assess_retained_semantic_audit({'systems':[
                {'asset':'/A','source_sha256':'a'*64},{'asset':'/B','source_sha256':'b'*64}]},path)
        self.assertEqual([s['asset'] for s in result['systems']],['/B'])
        self.assertEqual(result['unrepresented_systems'],['/A'])
        self.assertEqual(result['independent_diagnostics'][0]['REASON_CODE'],'SEMANTIC_AUDIT_SELECTED_ROW_DUPLICATE')

    def test_saved_audit_invalid_row_and_renderer_shape_do_not_hide_siblings(self):
        import tempfile,json
        from pathlib import Path
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'audit.json';path.write_text(json.dumps({'rows':[
                None,{'effect':[]},{'effect':'/A','renderers':[None]},
                {'effect':'/B','source_sha256':'b'*64}]},indent=2))
            result=assess_retained_semantic_audit({'systems':[
                {'asset':'/A','source_sha256':'a'*64},{'asset':'/B','source_sha256':'b'*64}]},path)
        self.assertEqual([s['asset'] for s in result['systems']],['/B'])
        self.assertEqual(len(result['independent_diagnostics']),3)
        self.assertEqual(result['unrepresented_systems'],['/A'])

    def test_binding_reader_missing_file_bad_json_bad_row_do_not_hide_valid_siblings(self):
        import tempfile,json
        from pathlib import Path
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);bad=root/'bad.json';bad.write_text('{')
            good=root/'good.json';good.write_text(json.dumps({'bindings':[
                None,{'owner':'/A.r','requirement_assessments':[None]},
                {'owner':'/B.r','requirement_assessments':[{'classification':'CONFIRMED_GAP'}]}]}))
            rows,provenance,errors=read_binding_inputs([root/'missing.json',bad,good])
        self.assertEqual([r['owner'] for r in rows],['/B.r'])
        self.assertEqual(len(provenance),2)
        self.assertEqual(len(errors),4)
        self.assertTrue(all('CONTINUE_SIBLINGS' in e['ACTION_TAKEN'] for e in errors))

    def test_work_queue_keeps_all_requirements_external_unknowns_and_independent_errors(self):
        report={'retained_dependency_join':{
            'requirements':[{'stable_id':'one'},{'stable_id':'two'}],
            'shared_groups':[{'family':'NATIVE_DATA','requirement_ids':['one']}],
            'remaining_baseline_checks':['UNKNOWN_BRANCH_SELECTOR'],
            'independent_diagnostics':[{'REASON_CODE':'BAD_SOURCE'}]},
            'current_owner_inventory':{'requirements':[{'stable_id':'one','current_code_owners':[]}],
                'independent_diagnostics':[{'REASON_CODE':'BAD_OWNER'}]},
            'owner_operation_assessment':{'operations':[{'stable_id':'native-call'}],
                'required_current_inputs':['world']},
            'nested_owner_dependency_join':{'dependencies':[{'state':'UNASSESSED'}]},
            'independent_binding_findings':{'systems':[{'asset':'/B',
                'assessment_scope':'NO_CURRENT_PACKET_IN_INPUT_SET'}]},
            'retained_controller_receipts':{'receipts':[{'receipt':{'rendered_frames':0}}]}}
        result=build_shared_work_queue(report)
        self.assertEqual(result['coverage']['retained_requirements'],2)
        self.assertEqual(result['coverage']['unassigned_obligations'],2)
        self.assertEqual(len(result['independent_diagnostics']),2)
        self.assertEqual(result['coverage']['missing_current_binding_systems'],['/B'])
        self.assertEqual(result['external_boundaries']['current_owner_inputs'],['world'])
        self.assertEqual(result['external_boundaries']['nested_source_dependencies'][0]['state'],'UNASSESSED')
        self.assertFalse(result['packages'][0]['implementation_closed'])
        self.assertIsNone(result['user_progress'])

    def test_material_program_artifact_errors_keep_other_roles_and_no_runtime_credit(self):
        import tempfile,json,hashlib
        from pathlib import Path
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);binary=root/'good.filamat';binary.write_bytes(b'original')
            good={'id':'good','status':'COMPILED_HOST_ONLY','binary_path':str(binary),
                  'binary_sha256':hashlib.sha256(b'original').hexdigest()}
            packet=root/'programs.json';packet.write_text(json.dumps({'programs':[
                {**good,'id':'bad','binary_sha256':'0'*64},good],
                'source_distortion_color_preparation':[],
                'source_distortion_preparation':{'programs':[good]}}))
            result=assess_prepared_material_programs([packet])
        self.assertEqual(len(result['programs']),3)
        self.assertEqual(len(result['independent_diagnostics']),2)
        self.assertEqual(sum(r['artifact_verified'] for r in result['programs']),2)
        self.assertFalse(any(r['runtime_certified'] for r in result['programs']))

    def test_controller_receipt_raw_decoded_bridge_and_bad_sibling_keep_exact_scope(self):
        import tempfile,json,hashlib
        from pathlib import Path
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);decoded=b'{"source":"exact"}'
            digest=hashlib.sha256(decoded).hexdigest()
            (root/'decoded_source.json').write_bytes(decoded)
            (root/'decoded_source_meta.json').write_text(json.dumps(
                {'source_sha256':'a'*64,'decoded_sha256':digest}))
            receipt={'status':'PASS','gate':'SOURCE_CONTROLLER_NATIVE_ATOMIC_BIND','backend':'VULKAN',
                'source_sha256':digest,'actor_sha256':'b'*64,'rendered_frames':0,'UE_parity':False,
                'emitter_controllers_bound':1,'emission_receipts':[{'source_particle_stage':'/A.e.Spawn'}]}
            good=root/'good.json';good.write_text(json.dumps(receipt))
            bad=root/'bad.json';bad.write_text(json.dumps({**receipt,'source_sha256':'x'}))
            result=assess_controller_receipts({'systems':[{'asset':'/A','source_sha256':'a'*64,
                'emitter_stage_owners':[{'stages':{'spawn_script':'/A.e.Spawn'}}]}]},[bad,good],'b'*64)
        self.assertEqual(len(result['independent_diagnostics']),1)
        self.assertEqual(len(result['receipts']),1)
        self.assertEqual(result['receipts'][0]['raw_asset_sha256'],'a'*64)
        self.assertEqual(result['receipts'][0]['receipt']['rendered_frames'],0)
        self.assertFalse(result['full_parent_certified'])

    def test_all_saved_systems_checked_after_corrupt_sibling_with_inactive_renderer_excluded(self):
        import tempfile,json,hashlib
        from pathlib import Path
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/'good.json'
            raw=json.dumps({'source':{'sha256':'a'*64},'emitters':[{'object':'/A.e'}],
                'renderers':[{'object':'/A.e.renderer'},{'object':'/A.inactive.renderer'}],
                'game_dependencies':[{'object':'/Optional','optional':True}]}).encode()
            path.write_bytes(raw)
            good={'asset':'/A','source_sha256':'a'*64,'source_summary':str(path),
                  'source_summary_sha256':hashlib.sha256(raw).hexdigest(),
                  'emitter_stage_owners':[{'emitter':'/A.e'}]}
            bad={**good,'asset':'/Bad','source_summary_sha256':'b'*64}
            result=assess_saved_system_resources({'systems':[bad,good]})
        self.assertEqual(len(result['independent_diagnostics']),1)
        self.assertEqual(len(result['systems']),2)
        self.assertEqual(result['systems'][0]['state'],'CANDIDATE_CHANGED_SUMMARY_NOT_ADMITTED')
        self.assertFalse(result['systems'][0]['admitted'])
        self.assertEqual(len(result['systems'][0]['selected_renderer_dependencies']),1)
        self.assertEqual(len(result['systems'][0]['serialized_dependency_candidates']),1)
        self.assertFalse(result['baseline_certified'])

    def test_binding_findings_keep_all_errors_unknowns_and_missing_system_scope(self):
        parent={'systems':[{'asset':'/A.A'},{'asset':'/B.B'}]}
        binding={'owner':'/A.A.renderer','state':'BLOCKED','requirement_assessments':[
            {'owner':'old','requirement':'material','reason_code':'BAD','classification':'CONFIRMED_GAP'},
            {'requirement':'input','reason_code':'CURRENT_REQUIRED','classification':'UNASSESSED'}]}
        result=assess_binding_findings(parent,[binding,binding])
        self.assertEqual(len(result['findings']),2)
        self.assertEqual(result['findings'][0]['owner'],'/A.A.renderer')
        self.assertEqual(result['systems'][1]['state'],'UNASSESSED')
        self.assertFalse(result['baseline_certified'])

    def test_nested_roots_continue_after_missing_dependency_and_deduplicate_cycle(self):
        owner={'operations':[{'source_function_reference':'Class\'/Game/Helper.Helper_C\'',
            'source_object_dependencies':[{'resource':'/Game/Absent.Absent_C','selection':'SOURCE_DEFAULT'}]}]}
        audit={'blueprints':{'/Game/Helper':[{'path':'n','pins':[],
            'semantic_properties':{'FunctionReference':{'value_ue_text':'Class\'/Game/Helper.Helper_C\''}},
            'inventory_state':'CONDITIONAL_NOT_COMPILED_ACTIVE_PROOF'}]}}
        result=assess_nested_owner_dependencies(owner,audit)
        self.assertEqual(len(result['dependencies']),2)
        self.assertEqual(result['dependencies'][0]['state'],'RETAINED_SOURCE_JOIN_REQUIRED')
        self.assertEqual(len(result['dependencies'][1]['nodes']),1)
        self.assertFalse(result['baseline_certified'])

    def test_current_owner_scan_aggregates_missing_files_without_fake_parity(self):
        import tempfile
        from pathlib import Path
        requirements=[{'stable_id':name,'family':family,'affected_assets':['/A']}
            for name,family in [('one','PARTICLE_PROGRAM'),('two','OWNER_WORLD'),('three','PARTICLE_PROGRAM')]]
        with tempfile.TemporaryDirectory() as directory:
            result=assess_current_owner_inventory({'requirements':requirements},Path(directory))
        self.assertEqual(len(result['requirements']),3)
        self.assertEqual(result['source_files_read'],4)
        self.assertEqual(len(result['independent_diagnostics']),8)
        self.assertEqual(len(result['requirements'][0]['current_code_owners']),3)
        self.assertFalse(any(row['closed'] for row in result['requirements']))
        self.assertIsNone(result['user_progress'])

    def test_owner_actions_keep_unknown_siblings_without_current_credit(self):
        result=assess_owner_operations({'parent_source':{'package':'/Owner'}},
            {'bindings':[{'owner':'/Owner','source_program_sha256':'a'*64,
              'inputs':[{'input':'i1','operation':'Activate'},
                        {'input':'i2','node':'n2','operation':'K2Node_CallFunction'},
                        {'input':'i3','operation':'Delay'}],
              'data_contracts':[{'node':'n2','source_properties':{'FunctionReference':
                  {'value_ue_text':'Original.Helper'}},'pins':[{'identity':'p','name':'Class',
                  'default_object_path':'/Original.Actor','linked_owner_pin_guids':[]}]}]}]})
        self.assertEqual(len(result['operations']),3)
        self.assertIsNone(result['operations'][1]['existing_handler'])
        self.assertTrue(result['operations'][2]['existing_handler'])
        self.assertFalse(any(r['closed'] for r in result['operations']))
        self.assertFalse(result['baseline_certified'])
        self.assertEqual(result['operations'][1]['source_function_reference'],'Original.Helper')
        self.assertEqual(result['operations'][1]['source_object_dependencies'][0]['resource'],'/Original.Actor')

    def test_completion_baseline_reuses_scoped_proof_but_keeps_full_parent_open(self):
        coverage={'pre_video_checklist':{'total':2,'passed':1,'gates':[
            {'id':'SHARED','status':'PASS_HOST'}, {'id':'FULL_PARENT','status':'OPEN'}]}}
        result=completion_worklist(coverage)
        self.assertEqual((result['closed'],result['remaining'],result['percent']),(1,1,50.0))
        self.assertFalse(result['full_ultimate_ready'])
        self.assertFalse(result['ultimate_baseline_certified'])
        self.assertIsNone(result['ultimate_progress'])
        self.assertEqual(result['items'][0]['closure_scope'],'ORIGINAL_SHARED_PREREQUISITE')
        coverage['pre_video_checklist']['passed']=2
        with self.assertRaisesRegex(ValueError,'PRIOR_PASS_COUNT_DIVERGED'):
            completion_worklist(coverage)

    def test_other_actor_requirements_do_not_inflate_parent_scope(self):
        parent={'parent_source':{'package':'/Game/Chosen'},'systems':[{'asset':'/A'}]}
        rules=[{'item_key':'SOURCE_COMPONENT_INSTANCE::'+owner+':Component',
                'effect_refs':['/A'],'family':'OWNER_WORLD'}
               for owner in ['/Game/Chosen.Chosen_C','/Game/Other.Other_C']]
        result=assess_retained_dependencies(parent,{'rows':[
            {'effect':'/A','source_sha256':'a'*64,'calls':[]}]},{'contracts':rules})
        self.assertEqual(len(result['requirements']),1)
        self.assertEqual(len(result['excluded_other_owner_requirements']),1)

    def test_whole_parent_reuses_shared_requirements_without_certifying_runtime(self):
        parent=assess_parent({'components':[{'class':'NiagaraComponent',
            'properties':{'Asset':{'object':a}}} for a in ['/A.A','/B.B']]},[])
        matrix={'rows':[{'effect':a,'source_sha256':'a'*64,'calls':[
            {'function':'/Shared.Op','stage':'Update','version':'exact'}]} for a in ['/A.A','/B.B']]}
        coverage={'contracts':[{'item_key':'SHARED_RULE','family':'MATERIAL',
            'effect_refs':['/A.A','/B.B'],'implementation':'PARTIAL_HOST_ONLY'}]}
        result=assess_retained_dependencies(parent,matrix,coverage)
        self.assertEqual(len(result['systems']),2)
        self.assertEqual(len(result['requirements']),1)
        self.assertEqual(result['requirements'][0]['affected_assets'],['/A.A','/B.B'])
        self.assertFalse(result['baseline_certified'])
        self.assertIsNone(result['user_progress'])

    def test_batch_collects_errors_without_losing_independent_sibling(self):
        parent={'systems':[{'asset':a} for a in ['/A','/B','/C']]}
        rows=[{'effect':'/B','source_sha256':'bad','calls':[{}]},
              {'effect':'/C','source_sha256':'c'*64,'calls':[{'function':'/Valid','stage':'Spawn'}]}]
        result=assess_retained_dependencies(parent,{'rows':rows},{'contracts':[]})
        self.assertEqual(len(result['independent_diagnostics']),3)
        self.assertEqual(result['systems'][2]['calls'][0]['function'],'/Valid')
        self.assertEqual(result['systems'][2]['state'],'RETAINED_SOURCE_JOINED')

    def test_duplicate_requirement_and_source_rows_are_not_silent_pass(self):
        row={'effect':'/A','source_sha256':'a'*64,'calls':[]}
        rule={'item_key':'R','effect_refs':['/A'],'family':'X'}
        result=assess_retained_dependencies({'systems':[{'asset':'/A'}]},
            {'rows':[row,row]},{'contracts':[rule,rule]})
        self.assertEqual(len(result['independent_diagnostics']),2)
        self.assertEqual(len(result['requirements']),1)

    def test_independent_children_survive_blocked_sibling(self):
        parent={'components':[
            {'member_name':'one','class':'NiagaraComponent','properties':{'Asset':{'object':'/A.A'}}},
            {'member_name':'two','class':'NiagaraComponent','properties':{'Asset':{'object':'/B.B'}}},
            {'member_name':'decal','class':'DecalComponent','properties':{'DecalMaterial':{'object':'/M.M'}}}]}
        bindings=[{'owner':'/A.A.emitter.renderer','state':'BLOCKED','physical_executed':False,
                   'reason_code':'MATERIAL_UNSUPPORTED'},
                  {'owner':'/B.B.emitter.renderer','state':'HOST_BINDABLE_PHYSICAL_UNVERIFIED',
                   'physical_executed':False,'reason_code':None}]
        d=assess_parent(parent,bindings)
        self.assertEqual(len(d['components']),3)
        self.assertEqual(len(d['systems']),2)
        self.assertEqual(d['systems'][0]['classification'],'CONFIRMED_GAP')
        self.assertEqual(d['systems'][1]['classification'],'UNASSESSED')
        self.assertFalse(d['video_ready'])

    def test_unknown_pipeline_is_not_missing_implementation_claim(self):
        d=assess_parent({'components':[{'class':'NiagaraComponent','properties':{'Asset':{'object':'/X.X'}}}]},[])
        self.assertEqual(d['systems'][0]['reason'],'NO_MATCHED_RETAINED_BINDING_EVIDENCE')
        self.assertEqual(d['systems'][0]['classification'],'UNASSESSED')

    def test_repeated_system_preserves_instance_count(self):
        c={'class':'NiagaraComponent','properties':{'Asset':{'object':'/A.A'}}}
        d=assess_parent({'components':[c,c,c]},[])
        self.assertEqual(d['niagara_instances'],3)
        self.assertEqual(len(d['systems']),1)
        self.assertEqual(d['systems'][0]['instance_count'],3)

    def test_host_binding_keeps_independent_quality_and_input_obligations(self):
        parent={'components':[{'class':'NiagaraComponent','properties':{'Asset':{'object':'/A.A'}}}]}
        binding={'owner':'/A.A.emitter.renderer','state':'HOST_BINDABLE_PHYSICAL_UNVERIFIED',
                 'physical_executed':False,'runtime_input_obligations':['CURRENT_WORLD'],
                 'quality_obligations':['FILTER_UNVERIFIED_DEVICE_PROFILE']}
        row=assess_parent(parent,[binding])['systems'][0]['renderer_obligations'][0]
        self.assertEqual(row['runtime_inputs'],['CURRENT_WORLD'])
        self.assertEqual(row['quality_inputs'],['FILTER_UNVERIFIED_DEVICE_PROFILE'])
        self.assertEqual(row['classification'],'UNASSESSED')


if __name__ == '__main__': unittest.main()
