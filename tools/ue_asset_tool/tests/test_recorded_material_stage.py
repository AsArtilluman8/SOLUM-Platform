import importlib.util
import json
from pathlib import Path
import tempfile
import sys
import unittest
import struct
import math
import gzip
import hashlib
import base64
from unittest.mock import patch

SCRIPT=Path(__file__).resolve().parents[3]/'tools/device_reality_lab/stage_recorded_vfx_materials.py'
sys.path.insert(0,str(SCRIPT.parent))
spec=importlib.util.spec_from_file_location('recorded_material_stage',SCRIPT)
stage=importlib.util.module_from_spec(spec);spec.loader.exec_module(stage)


class RecordedMaterialStageTests(unittest.TestCase):
    def test_light_resource_inventory_does_not_require_material_or_mesh_slots(self):
        row=dict(renderer_class='/Script/Niagara.NiagaraLightRendererProperties',source_renderer='fixture.Light',
            source_materials=[],source_meshes=[],source_properties={},input_gaps=[])
        stage.join_recorded_resource_requests([row],{}, {}, {}, {},catalog=True)
        self.assertEqual(row['remaining_join_actions'],[])
        self.assertFalse(row['admitted']);self.assertFalse(row['physical_executed'])
    def test_light_profile_preserves_source_radius_default_without_recipe_light(self):
        def binding(name,raw,exists=False):
            return '(DataSetVariable=(Name="'+name+'"),RootVariable=(VarData=('+','.join(str(v) for v in raw)+')),BoundVariable=(),bIsCachedParticleValue=True'+(',bBindingExistsOnSource=True' if exists else '')+')'
        p=dict(RendererEnabledBinding='(ParamMapVariable=())',bUseInverseSquaredFalloff='True',
            bAffectsTranslucency='False',bAlphaScalesBrightness='False',bOverrideInverseExposureBlend='False',
            bAllowInCullProxies='True',ColorAdd='(X=0,Y=0,Z=0)',RadiusScale='100',RendererVisibility='0',SortOrderHint='0')
        p['PositionBinding']=binding('Position',[],True)
        p['ColorBinding']=binding('Color',list(__import__('struct').pack('<4f',1,1,1,1)),True)
        p['RadiusBinding']=binding('LightRadius',list(__import__('struct').pack('<f',100)))
        p['LightRenderingEnabledBinding']=binding('LightEnabled',list(__import__('struct').pack('<i',-1)),True)
        p['RendererVisibilityTagBinding']=binding('VisibilityTag',[0,0,0,0])
        p['VolumetricScatteringBinding']=binding('LightVolumetricScattering',[0,0,0,0])
        result=stage.source_light_profile(p)
        self.assertEqual(result['readers']['radius']['default'],[100])
        self.assertEqual(result['radius_scale'],100)
        self.assertEqual(result['source_shading_path'],'DEFERRED_ONLY')
        self.assertEqual(result['inverse_exposure_blend'],'CURRENT_NIAGARA_SETTINGS_REQUIRED')
        self.assertFalse(result['physical_execution'])
    def test_source_ribbon_profile_keeps_native_id_age_and_uniform_smooth_uv(self):
        def binding(name,exists=True):
            return '(DataSetVariable=(Name="'+name+'"),BoundVariable=(),bIsCachedParticleValue=True'+(',bBindingExistsOnSource=True' if exists else '')+')'
        p=dict(Shape='Plane',FacingMode='Screen',WidthSegmentationCount='1',CurveTension='0.000000',
            TessellationMode='Automatic',TessellationFactor='16',TessellationAngle='15.000000',
            bUseConstantFactor='False',bScreenSpaceTessellation='True',SortOrderHint='1',
            RendererEnabledBinding='(ParamMapVariable=(),BoundVariable=())',
            UV0Settings='(TilingLength=100,Offset=(X=0,Y=0),Scale=(X=1,Y=1))')
        for key,name in [('PositionBinding','Position'),('ColorBinding','Color'),('RibbonIdBinding','RibbonID'),
                ('RibbonWidthBinding','RibbonWidth'),('RibbonTwistBinding','RibbonTwist'),('NormalizedAgeBinding','NormalizedAge')]:
            p[key]=binding(name)
        p['RibbonLinkOrderBinding']=binding('RibbonLinkOrder',False)
        result=stage.source_ribbon_profile(p,['particleColor','sourceUv0'])
        self.assertEqual(result['sort_key'],'Particles.NormalizedAge')
        self.assertEqual(result['uv0']['distribution'],0);self.assertTrue(result['uv0']['leading_smooth'])
        self.assertIsNone(result['renderer_order']['visibility_field'])
        self.assertFalse(result['physical_execution'])
        with self.assertRaisesRegex(ValueError,'RAW_FRAME_OR_UV1'):
            stage.source_ribbon_profile(p,['sourceVertexNormalWS'])
        p['NormalizedAgeBinding']=binding('NormalizedAge',False)
        with self.assertRaisesRegex(ValueError,'NORMALIZED_AGE_DATASET_REQUIRED'):
            stage.source_ribbon_profile(p,['particleColor'])
    def test_ribbon_direct_export_omission_is_zero_not_constructor_defaults(self):
        p=stage.source_ribbon_uv_profile('(TilingLength=100.000000,Offset=(X=0.000000,Y=0.000000),Scale=(X=1.000000,Y=1.000000))','DIRECT_NO_DEFAULTS')
        self.assertEqual(p['distribution'],0)
        self.assertTrue(p['leading_smooth']);self.assertTrue(p['trailing_smooth'])
        self.assertEqual(p['scale'],[1,1]);self.assertFalse(p['override_u'])
    def test_ribbon_direct_export_explicit_enum_and_edge_values_are_preserved(self):
        p=stage.source_ribbon_uv_profile('(DistributionMode=ScaledUsingRibbonSegmentLength,LeadingEdgeMode=Locked,TrailingEdgeMode=Locked,TilingLength=100,Offset=(X=0,Y=0),Scale=(X=1,Y=1))','DIRECT_NO_DEFAULTS')
        self.assertEqual(p['distribution'],1);self.assertFalse(p['leading_smooth']);self.assertFalse(p['trailing_smooth'])
    def test_ribbon_uv_unknown_export_context_is_not_treated_as_zero(self):
        with self.assertRaisesRegex(ValueError,'EXPORT_CONTEXT_UNASSESSED'):
            stage.source_ribbon_uv_profile('()','ARRAY_INITIALIZED_DEFAULTS')
    def test_max_only_source_bounds_input_is_published_without_intrinsic_position_request(self):
        with tempfile.TemporaryDirectory() as temporary:
            root=Path(temporary)
            (root/'stage2_index.json').write_text(json.dumps(dict(engine_version='5.1.1-23901901',
                owner_mesh_bounds_file='bounds.json')))
            (root/'bounds.json').write_text(json.dumps(dict(rows=[dict(object='/Game/M.M',
                status='ACTUAL_STATIC_MESH_GET_BOUNDS_NOT_SOLUM_EXECUTED',
                min_ue_cm=[-1,-2,-3],max_ue_cm=[1,2,3])])))
            (root/'mesh.json').write_text('{}')
            (root/'capture.json').write_text(json.dumps(dict(context='ISOLATED_GAME_WORLD_IDENTITY_TRANSFORM_NO_BLUEPRINT_INPUTS')))
            row=dict(consumer='MESH',particle_peak=1,mesh=dict(metadata=str(root/'mesh.json')))
            with patch.object(stage,'mesh_identity',return_value='/Game/M.M'):
                value=stage.source_current_instance_inputs(dict(required_inputs=['sourceInstanceBoundsMaxCm']),
                    row,root/'capture.json',root)
            self.assertEqual(value['required_inputs'],['sourceInstanceBoundsMaxCm'])
            self.assertEqual(value['bounds_max_cm'],[1,2,3])

    def test_serialized_mesh_bounds_are_exact_source_and_postload_gated(self):
        from types import SimpleNamespace
        summary=SimpleNamespace(saved_by_engine_version=SimpleNamespace(major=5,minor=0),
            file_version_ue4=522,custom_versions=[dict(guid='9c54d522-a8264fbe-94210746-61b482d0',version=44)])
        package=SimpleNamespace(summary=summary,exports=[SimpleNamespace(class_name='StaticMesh',is_asset=True)])
        props=dict(properties=[dict(name='ExtendedBounds',decode_status='decoded',raw=dict(sha256='property'),
            value=dict(terminated=True,properties=[
                dict(name='Origin',decode_status='decoded',value=dict(x=-.5,y=0,z=1)),
                dict(name='BoxExtent',decode_status='decoded',value=dict(x=2,y=3,z=4))]))])
        metadata=dict(source=dict(path='source.uasset',sha256='source'))
        with patch('ueassettool.package.UnrealPackage') as loader, \
                patch('ueassettool.properties.PropertyParser') as parser, \
                patch.object(stage,'digest_file',return_value='source'), \
                patch.object(stage,'mesh_identity',return_value='/Game/M.M'):
            loader.return_value.__enter__.return_value=package
            parser.return_value.parse_export.return_value=props
            result=stage.serialized_source_mesh_bounds(metadata)
            self.assertEqual(result['bounds_min_cm'],[-2.5,-3,-3])
            self.assertEqual(result['bounds_max_cm'],[1.5,3,5])
            self.assertEqual(result['bounds_property_sha256'],'property')
            summary.custom_versions[0]['version']=0
            with self.assertRaisesRegex(ValueError,'POSTLOAD_PRESERVATION_UNASSESSED'):
                stage.serialized_source_mesh_bounds(metadata)
            summary.custom_versions[0]['version']=44;summary.saved_by_engine_version.minor=2
            with self.assertRaisesRegex(ValueError,'POSTLOAD_PRESERVATION_UNASSESSED'):
                stage.serialized_source_mesh_bounds(metadata)
            summary.saved_by_engine_version.minor=0
            props['properties'][0]['value']['properties'][1]['value']['x']=0
            with self.assertRaisesRegex(ValueError,'NONFINITE_OR_DEGENERATE'):
                stage.serialized_source_mesh_bounds(metadata)

    def test_native_resource_references_preserve_engine_plugin_mounts_not_classes(self):
        self.assertEqual(stage.native_object_references(
            "(Mesh=/Script/Engine.StaticMesh'\"/Engine/BasicShapes/Sphere.Sphere\"')"),
            ['/Engine/BasicShapes/Sphere.Sphere'])
        self.assertEqual(stage.native_object_references(
            "/Script/Engine.Material'/Niagara/DefaultAssets/DefaultSpriteMaterial.DefaultSpriteMaterial'"),
            ['/Niagara/DefaultAssets/DefaultSpriteMaterial.DefaultSpriteMaterial'])
        self.assertEqual(stage.native_object_references("/Game/A.A /ExamplePlugin/B.B /Game/A.A"),
            ['/ExamplePlugin/B.B','/Game/A.A'])

    def test_catalog_program_batch_reuses_current_kernel_and_quarantines_legacy_siblings(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);source=root/'Source.uasset';source.write_bytes(b'original')
            contracts=[];candidates={}
            for name in ('Ready','Legacy'):
                identity='/Game/Example/'+name+'.'+name
                contract=root/(name+'.json');contract.write_text(json.dumps(dict(
                    material_instances=[dict(object=identity)],source=dict(path=str(source),sha256=stage.digest_file(source)))))
                kernel=dict(status='LOWERED_HOST_ONLY',blockers=[],outputs={'EmissiveColor':['1.0',1]})
                if name=='Ready':kernel.update(source_engine='5.1.1',material_contract=dict(blend='add',shading='unlit'))
                kernels=root/(name+'_kernels.json');kernels.write_text(json.dumps(dict(kernels=[dict(instance=str(contract),kernel=kernel)])))
                sha=hashlib.sha256(json.dumps(kernel,sort_keys=True,separators=(',',':')).encode()).hexdigest()
                candidates[identity]=[dict(path=str(kernels),status='LOWERED_HOST_ONLY',blockers=[],kernel_sha256=sha)]
            legacy_of_ready=dict(kernel,status='LOWERED_HOST_ONLY')
            legacy_of_ready.pop('material_contract',None);legacy_of_ready.pop('source_engine',None)
            duplicate=root/'old.json';duplicate.write_text(json.dumps(dict(kernels=[dict(instance=str(root/'Ready.json'),kernel=legacy_of_ready)])))
            ready='/Game/Example/Ready.Ready'
            candidates[ready].append(dict(path=str(duplicate),status='LOWERED_HOST_ONLY',blockers=[],
                kernel_sha256=hashlib.sha256(json.dumps(legacy_of_ready,sort_keys=True,separators=(',',':')).encode()).hexdigest()))
            row=dict(source_system='/Game/Example/Effect.Effect',source_renderer='renderer',
                kernel_candidates=candidates,prepared_program_candidates={m:[] for m in candidates})
            ledger=root/'ledger.json';ledger.write_text(json.dumps(dict(schema='solum.recorded-catalog-resource-inventory/v1',rows=[row])))
            def compile_programs(path,output,*args):
                output.mkdir(parents=True)
                records=json.loads(path.read_text())['kernels']
                self.assertEqual(len(records),1)
                self.assertIn('material_contract',records[0]['kernel'])
                return dict(rows=[dict(source_identity=records[0]['instance'])],failures=[])
            with patch.object(stage,'prepare',side_effect=compile_programs):
                receipt=stage.prepare_catalog_programs(ledger,root/'out','matc',{},'/Game/Example/')
            self.assertEqual(len(receipt['rows']),1)
            self.assertEqual(len(receipt['failures']),1)
            self.assertEqual(len(receipt['candidate_rejections']),2)
            self.assertEqual(receipt['affected_systems'],1)
            self.assertIn('CURRENT_SOURCE_KERNEL_REQUIRED',receipt['failures'][0]['ACTUAL'])

    def test_catalog_material_preparation_batches_native_missing_resources_only(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);source=root/'Content/Test/Anchor.uasset';source.parent.mkdir(parents=True);source.write_bytes(b'source')
            anchor=root/'anchor.json';anchor.write_text(json.dumps(dict(source=dict(path=str(source),
                package='/Game/Test/Anchor',sha256=stage.digest_file(source),engine='5.1.1-exact'))))
            header=root/'capture.json';header.write_text(json.dumps(dict(system='system',original_input=dict(saved_engine='5.1.1-exact'))))
            native=dict(source_metadata=str(header),source_system='system',native_properties={'actual':True},input_gaps=[],
                renderer_class='NiagaraMeshRendererProperties',source_renderer='renderer',source_materials=['M','N'],kernel_candidates={'M':[],'N':[]})
            ledger=root/'ledger.json';ledger.write_text(json.dumps(dict(schema='solum.recorded-catalog-resource-inventory/v1',
                rows=[native,dict(native,source_renderer='no-header',native_properties=None,kernel_candidates={'X':[]}),
                      dict(native,source_renderer='unsafe',input_gaps=['UNSAFE'],kernel_candidates={'Y':[]})],
                provenance={str(header):stage.digest_file(header)})))
            with patch.object(stage,'prepare_material_dependencies',return_value=dict(blocker_counts={})), \
                    patch.object(stage,'prepare_selected_material_resources',return_value=dict(failures=[])) as prepare:
                result=stage.prepare_catalog_material_resources(ledger,anchor,root/'out')
                document,selected,*_=prepare.call_args.args
                self.assertEqual(selected,['M','N']);self.assertEqual(result['affected_systems'],1)
                self.assertEqual(result['affected_renderers'],1)
                self.assertEqual({r['material']['object'] for r in document['renderers']},{'M','N'})
                self.assertNotIn('game_dependencies',document) # Never guess Material vs Instance class.
            header.write_text('changed')
            with self.assertRaisesRegex(ValueError,'CATALOG_MATERIAL_NATIVE_HEADER_STALE'):
                stage.prepare_catalog_material_resources(ledger,anchor,root/'out')

    def test_catalog_staging_collects_failures_and_keeps_pending_not_ready(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);join=root/'join.json'
            roots=[dict(asset='bad',folder='a'*32,status='RESOURCES_JOINED_NOT_ADMITTED',bundle='bad.json'),
                dict(asset='pending',folder='b'*32,status='PENDING_RECORDED_PACKET'),
                dict(asset='later',folder='c'*32,status='RESOURCES_JOINED_NOT_ADMITTED',bundle='also_bad.json')]
            join.write_text(json.dumps(dict(schema='solum.recorded-catalog-bundle-join/v1',roots=roots)))
            with patch.object(stage,'stage_render_assets',side_effect=ValueError('INPUT_NOT_READY')) as prepare:
                result=stage.stage_catalog_render_assets(join,root/'packets',root/'assets',None,None)
            self.assertEqual(prepare.call_count,2);self.assertEqual(result['rejected'],2);self.assertEqual(result['deferred'],1)
            self.assertEqual(result['staged'],0);self.assertFalse(result['ready_for_capture'])
            self.assertEqual(len(json.loads((root/'assets/catalog_staging_receipt.json').read_text())['rows']),3)

    def test_current_material_program_policy_reuses_exact_repair_or_rejects(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);old=root/'old.filamat';old.write_bytes(b'oldbinary');old.with_suffix('.mat').write_text('old shader')
            new=root/'new.filamat';new.write_bytes(b'newbinary');new.with_suffix('.mat').write_text('current shader')
            sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
            receipt=root/'material_preparation.json';receipt.write_text(json.dumps(dict(depth_contract=dict(source='depth'))))
            material=dict(receipt=str(receipt),programs=dict(color=dict(path=str(old),sha256=sha(old),source_sha256=sha(old.with_suffix('.mat')))))
            kernel=dict(material_contract=dict(blend='transparent',shading='unlit'),required_inputs=[])
            repaired={sha(new.with_suffix('.mat')):dict(path=str(new),sha256=sha(new),source_path=str(new.with_suffix('.mat')),source_sha256=sha(new.with_suffix('.mat')))}
            with patch.object(stage,'filament_source',return_value='current shader'):
                result=stage.select_current_source_programs(kernel,material,repaired)
                self.assertEqual(result['color']['path'],str(new))
                self.assertEqual(material['programs']['color']['path'],str(old))
                with self.assertRaisesRegex(ValueError,'SOURCE_CURRENT_SHADER_POLICY_NOT_PREPARED'):
                    stage.select_current_source_programs(kernel,material,{})

    def test_packet_selects_exact_capture_from_batch_provenance_not_first_path(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);a=root/'a/capture.json';b=root/'b/capture.json';a.parent.mkdir();b.parent.mkdir()
            a.write_text('a');b.write_text('b');provenance={str(p):hashlib.sha256(p.read_bytes()).hexdigest() for p in (a,b)}
            self.assertEqual(stage.recorded_bundle_capture_path(dict(provenance=provenance,packet=dict(source_metadata=str(b)))),str(b))
            with self.assertRaisesRegex(ValueError,'RECORDED_CAPTURE_SOURCE_AMBIGUOUS'):
                stage.recorded_bundle_capture_path(dict(provenance=provenance))
            b.write_text('changed')
            with self.assertRaisesRegex(ValueError,'RECORDED_CAPTURE_SOURCE_CHANGED'):
                stage.recorded_bundle_capture_path(dict(provenance=provenance,packet=dict(source_metadata=str(b))))

    def test_catalog_bundle_join_collects_all_bad_renderers_and_pending_roots(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);packets=root/'packets';packets.mkdir();asset='/Game/Test/A.A'
            header=root/'capture.json';header.write_text(json.dumps(dict(system=asset,original_input=dict(asset_path=asset),context='fixture')))
            packet=packets/('a'*32+'.svrp');packet.write_bytes(b'not parsed because there are no admitted rows')
            packet.with_suffix('.svrp.json').write_text(json.dumps(dict(system=asset,source_metadata=str(header),
                packet_sha256=hashlib.sha256(packet.read_bytes()).hexdigest(),catalog_inputs=dict(metadata=hashlib.sha256(header.read_bytes()).hexdigest()))))
            entries=[dict(source_system=asset,instance_id='a'*32,source_renderer='R1',renderer_class='Sprite',remaining_join_actions=['GAP1']),
                dict(source_system=asset,instance_id='a'*32,source_renderer='R2',renderer_class='Mesh',remaining_join_actions=['GAP2']),
                dict(source_system='/Game/Test/B.B',instance_id='b'*32)]
            ledger=root/'inventory.json';ledger.write_text(json.dumps(dict(schema='solum.recorded-catalog-resource-inventory/v1',provenance={},rows=entries)))
            with patch.object(stage,'audit_recorded_temporal_tracks',return_value=[]):
                result=stage.recorded_catalog_bundles(ledger,packets,root/'joined')
            self.assertEqual(result['rejected'],1);self.assertEqual(result['pending'],1)
            self.assertEqual(len(result['failures']),2)
            self.assertEqual({f['OWNER'] for f in result['failures']},{'R1','R2'})

    def test_current_primitive_bounds_reused_for_explicit_isolated_context(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);header=root/'capture.json'
            header.write_text(json.dumps(dict(context='ISOLATED_GAME_WORLD_IDENTITY_TRANSFORM_NO_BLUEPRINT_INPUTS')))
            (root/'stage2_index.json').write_text(json.dumps(dict(errors=[],engine_version='5.1.1-test',owner_mesh_bounds_file='bounds.json')))
            (root/'bounds.json').write_text(json.dumps(dict(rows=[dict(object='mesh',status='ACTUAL_STATIC_MESH_GET_BOUNDS_NOT_SOLUM_EXECUTED',
                min_ue_cm=[-1,-2,-3],max_ue_cm=[1,2,3])])))
            mesh=root/'mesh.json';mesh.write_text('{}')
            with patch.object(stage,'mesh_identity',return_value='mesh'):
                result=stage.source_current_instance_inputs(dict(required_inputs=['sourceInstanceLocalPositionCm']),
                    dict(consumer='MESH',mesh=dict(metadata=str(mesh))),header,root)
            self.assertEqual(result['bounds_min_cm'],[-1,-2,-3])
            header.write_text(json.dumps(dict(context='UNKNOWN_GAMEPLAY_VIEW')))
            with self.assertRaisesRegex(ValueError,'CURRENT_INSTANCE_CAPTURE_CONTEXT_UNSUPPORTED'):
                stage.source_current_instance_inputs(dict(required_inputs=['sourceInstanceLocalPositionCm']),dict(consumer='MESH'),header,root)

    def test_catalog_source_cache_gzip_identity_and_inactive_filters(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);saved=root/'source';saved.mkdir();packets=root/'packets';packets.mkdir()
            asset='/Game/Test/A.A';index=root/'index.json'
            index.write_text(json.dumps(dict(engine_version='5.1.1',roots=[
                dict(asset_path=asset,folder='a'*32,status='STATE_CAPTURED_NOT_VISUAL_PARITY'),
                dict(asset_path='/Game/Test/B.B',folder='b'*32,status='STATE_CAPTURED_NOT_VISUAL_PARITY')])))
            props=[dict(name='bLocalSpace',value_ue_text='True')]
            renderer=dict(path=asset+':E.Sprite',class_='/Script/Niagara.NiagaraSpriteRendererProperties',
                properties=[dict(name='Material',value_ue_text='/Game/Mat.Mat')]);renderer['class']=renderer.pop('class_')
            document=dict(schema='SOLUM_UE_EDITOR_SYSTEM_V1',engine_version='5.1.1',system=dict(path=asset),
                emitters=[dict(enabled=True,id='guid',instance='E',name='E',selected_data=dict(properties=props),renderers=[
                    renderer,dict(renderer,path=asset+':E.Disabled',properties=[dict(name='bIsEnabled',value_ue_text='False')])]),
                    dict(enabled=False,renderers=[renderer])])
            (saved/('a'*32+'.json')).write_bytes(gzip.compress(json.dumps(document).encode()))
            (saved/('b'*32+'.json')).write_bytes(gzip.compress(json.dumps(dict(document,engine_version='5.0')).encode()))
            result=stage.audit_recorded_catalog(index,[],packets,source_components=saved)
            inventory=result['rows'][0]['source_renderer_inventory']
            self.assertEqual(len(inventory),1);self.assertTrue(inventory[0]['local_space'])
            self.assertEqual(inventory[0]['source_properties']['Material'],'/Game/Mat.Mat')
            self.assertEqual(result['counts']['saved_source_renderer_inventories'],1)
            self.assertEqual(result['rows'][1]['source_renderer_inventory'],[])
            self.assertIn('SOURCE_COMPONENT_IDENTITY_MISMATCH',[i['REASON_CODE'] for i in result['rows'][1]['issues']])

    def test_catalog_resources_keep_all_roots_and_quarantine_independent_errors(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);resources=root/'resources';resources.mkdir();(resources/'kernels.json').write_text('{bad')
            source=root/'source.json';source.write_text('{}');sha=hashlib.sha256(source.read_bytes()).hexdigest()
            asset='/Game/Test/A.A';owner=asset+':E.Sprite'
            props=dict(Material='/Game/Mat.Mat');kind='/Script/Niagara.NiagaraSpriteRendererProperties'
            entry=dict(owner=owner,renderer_class=kind,source_emitter='E',source_handle='a'*32,
                local_space=True,source_properties=props,meshes=[],materials=['/Game/Mat.Mat'],material_selection='EXPLICIT_SOURCE_PROPERTY')
            header=root/'capture.json';renderer=dict(owner=owner,properties=dict(properties=[dict(name=k,value_ue_text=v) for k,v in props.items()]))
            renderer['class']=kind
            header.write_text(json.dumps(dict(system=asset,emitters=[dict(emitter_handle='a'*32,local_space=True,
                cache_emitter_name='E',renderers=[renderer])])))
            readiness=root/'readiness.json';readiness.write_text(json.dumps(dict(schema='solum.recorded-catalog-readiness/v1',rows=[
                dict(asset=asset,folder='a'*32,local_capture_metadata=[str(header)],source_renderer_inventory=[entry],
                    source_renderer_evidence=dict(path=str(source),sha256=sha)),
                dict(asset='/Game/Test/B.B',folder='b'*32,local_capture_metadata=[],source_renderer_inventory=[dict(entry,owner='/Game/Test/B.B:E.Sprite')])])) )
            rec=root/'rec.json';rec.write_text(json.dumps(dict(current_material_dataset_bundle=dict(rows=[]))))
            result=stage.catalog_resource_inventory(readiness,rec,resources,root/'inventory.json')
            self.assertEqual(result['source_systems'],2);self.assertEqual(len(result['rows']),2)
            self.assertEqual(len(result['errors']),1)
            self.assertIsNotNone(result['rows'][0]['native_properties'])
            self.assertIsNone(result['rows'][1]['cache_emitter'])
            self.assertIn('SOURCE_NATIVE_RENDERER_HEADER_UNAVAILABLE',result['rows'][1]['remaining_join_actions'])
            self.assertNotIn('RECORDED_SPRITE_RESOURCE_RECIPE_NOT_CONNECTED',result['shared_join_actions'])
            self.assertEqual(result['shared_join_actions']['ORIGINAL_MATERIAL_PROGRAM_NOT_PREPARED'],2)
            self.assertFalse(result['physical_execution'])

    def test_catalog_collects_independent_gaps_without_claiming_fixture_parity(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);headers=root/'capture';headers.mkdir();packets=root/'packets';packets.mkdir()
            a='/Game/Test/A.A';b='/Game/Test/B.B';c='/Game/Test/C.C'
            index=root/'index.json';index.write_text(json.dumps(dict(roots=[
                dict(asset_path=a,folder='a'*32,status='STATE_CAPTURED_NOT_VISUAL_PARITY'),
                dict(asset_path=b,folder='b'*32,status='CAPTURE_INCOMPLETE'),
                dict(asset_path=c,folder='c'*32,status='FAILED',reason='timeout')])) )
            first=headers/('a'*32);first.mkdir();(first/'capture.json').write_text('{bad')
            second=headers/('b'*32);second.mkdir()
            (second/'empty_tail_recovery.json').write_text(json.dumps(dict(
                status='STATE_RECOVERED_EMPTY_TAIL_METADATA_BUG',original_native_cache_valid=False,
                native_final_chunk_valid=False)))
            (second/'capture.json').write_text(json.dumps(dict(system=b)))
            ledger=root/'owner.json';ledger.write_text(json.dumps(dict(rows=[dict(source_system=b,source_renderer='R')])) )
            (packets/'invalid.svrp.json').write_text('{bad')
            result=stage.audit_recorded_catalog(index,[headers],packets,ledger)
            self.assertEqual(result['counts']['source_recordings_available'],2)
            self.assertEqual(result['counts']['local_headers'],1)
            self.assertEqual(result['counts']['owner_fixture_covered'],1)
            self.assertIsNone(result['counts']['fully_executed_effects'])
            self.assertEqual(len(result['rows']),3)
            self.assertEqual(result['rows'][0]['issues'][0]['REASON_CODE'],'LOCAL_METADATA_INVALID')
            self.assertEqual(result['rows'][2]['issues'][0]['REASON_CODE'],'SOURCE_RECORDING_UNAVAILABLE')
            self.assertEqual(len(result['packet_errors']),1)
            self.assertEqual(result['rows'][1]['execution'],'UNASSESSED')

    def test_catalog_rejects_identity_mismatch_packet_hash_and_unsafe_folder(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);headers=root/'capture';headers.mkdir();packets=root/'packets';packets.mkdir()
            asset='/Game/Test/A.A';index=root/'index.json'
            index.write_text(json.dumps(dict(roots=[
                dict(asset_path=asset,folder='a'*32,status='STATE_CAPTURED_NOT_VISUAL_PARITY'),
                dict(asset_path='/Game/Test/B.B',folder='../outside',status='STATE_CAPTURED_NOT_VISUAL_PARITY')])))
            folder=headers/('a'*32);folder.mkdir()
            (folder/'capture.json').write_text(json.dumps(dict(system='/Game/Other.A')))
            (packets/'a.svrp').write_bytes(b'packet')
            (packets/'a.svrp.json').write_text(json.dumps(dict(system=asset,packet_sha256='wrong')))
            result=stage.audit_recorded_catalog(index,[headers],packets)
            reasons={i['REASON_CODE'] for row in result['rows'] for i in row['issues']}
            self.assertTrue({'CAPTURE_IDENTITY_MISMATCH','PACKET_IDENTITY_INVALID','CATALOG_FOLDER_INVALID'}<=reasons)
            self.assertEqual(result['counts']['checked_packets'],0)

    def test_temporal_packet_audit_does_not_hide_empty_leading_frames(self):
        def string(value):
            data=value.encode();return struct.pack('>I',len(data))+data
        def frame(step,rows):
            data=b'\x00'*16*rows
            return struct.pack('>dQII',(step+1)/60,step,rows,1)+string('Particles.Position')+struct.pack('>I',len(data))+data
        with tempfile.TemporaryDirectory() as directory:
            packet=Path(directory)/'source.svrp'
            header=b'SVRP0001'+string('system')+string('capture')+struct.pack('>I',1)+string('emitter')+struct.pack('>I',3)
            packet.write_bytes(header+frame(0,0)+frame(1,1)+frame(2,0))
            row=stage.audit_recorded_temporal_tracks(packet)[0]
            self.assertEqual(row['frames'],3)
            self.assertEqual(row['first_nonempty_step'],1)
            self.assertAlmostEqual(row['first_nonempty_time'],2/60)
            self.assertEqual(row['nonempty_frames'],1)
            packet.write_bytes(header+frame(0,0)+frame(0,1)+frame(2,0))
            with self.assertRaisesRegex(ValueError,'TEMPORAL_CLOCK_NOT_MONOTONIC'):
                stage.audit_recorded_temporal_tracks(packet)

    def test_source_mip_request_is_independent_of_pixel_transport(self):
        self.assertEqual(stage.source_mip_request({},5,1,'Texture2D')['request'],'FROM_GROUP')
        self.assertEqual(stage.source_mip_request({},5,1,'CurveLinearColorAtlas')['request'],'NONE')
        self.assertEqual(stage.source_mip_request({'MipGenSettings':'TMGS_NoMipmaps'},5,1,'Texture2D')['request'],'NONE')
        self.assertEqual(stage.source_mip_request({'MipGenSettings':'TMGS_SimpleAverage'},5,1,'Texture2D')['request'],'AVERAGE')
        self.assertEqual(stage.source_mip_request({},5,0,'Texture2D')['request'],'UNKNOWN')
        self.assertEqual(stage.source_mip_request({'MipGenSettings':'TMGS_Sharpen4'},5,1,'Texture2D')['request'],'UNKNOWN')
        # A group request does not prove an effective device-profile filter.
        self.assertFalse(stage.source_mip_request({},5,1,'Texture2D')['effective_profile_verified'])

    def test_spatial_receipt_separates_anchor_from_large_camera_facing_extent(self):
        camera=dict(location_cm=[-1000,0,0],rotation_degrees=[0,0,0],fov=60,
                    authority='EXPLICIT_CAPTURE_FIXTURE_NOT_SOURCE_CAMERA')
        # C(UE X,Y,Z)=(Y,Z,-X): the anchor is 10m in front of the camera.
        # A large sheet through it is NOT a camera-attached particle.
        bounds=[-30,-30,0,30,30,0]
        report=stage.source_camera_spatial_receipt(camera,[0,0,0],bounds,
            {0:[-30,-30,0],1:[30,30,0]}, {0:[-30,-30,0],1:[30,30,0]})
        self.assertAlmostEqual(report['anchor_depth_m'],10)
        self.assertEqual(report['source_extent_m'],[60,60,0])
        self.assertEqual(report['bounds_depth_conservative_m'],[10,10])
        self.assertEqual(report['uploaded_sample_depth_error_m'],0)
        self.assertFalse(report['anchor_at_or_behind_near_plane'])
        shifted=stage.source_camera_spatial_receipt(camera,[0,0,0],bounds,
            {0:[0,0,0]}, {0:[0,0,1]},uploaded_anchor_m=[0,0,1])
        self.assertAlmostEqual(shifted['uploaded_sample_depth_error_m'],1)
        self.assertEqual(shifted['uploaded_anchor_error_m'],1)
        self.assertEqual(report['visual_parity'],'NOT_CERTIFIED')
        with self.assertRaisesRegex(ValueError,'SOURCE_SPATIAL_SAMPLE_IDENTITY_MISMATCH'):
            stage.source_camera_spatial_receipt(camera,[0,0,0],bounds,{0:[0,0,0]}, {})

    def test_spatial_receipt_rejects_unknown_or_nonfinite_camera(self):
        with self.assertRaisesRegex(ValueError,'SOURCE_CURRENT_VIEW_UNAVAILABLE'):
            stage.source_camera_spatial_receipt(None,[0,0,0],[0]*6,{0:[0]*3},{0:[0]*3})
        camera=dict(location_cm=[0,0,0],rotation_degrees=[0,float('nan'),0],fov=60)
        with self.assertRaisesRegex(ValueError,'SOURCE_SPATIAL_INPUT_INVALID'):
            stage.source_camera_spatial_receipt(camera,[0,0,0],[0]*6,{0:[0]*3},{0:[0]*3})

    def test_retained_g16_default_color_requires_gray_channels_not_red_only(self):
        from ueassettool.resource_plan import source_g16_sample_channels
        resources=Path('/storage/emulated/0/Download/SOLUM_VFX_DONORS/translated/warrior/ultimate_chain_shield/import_pipeline/resources.json')
        if not resources.exists():self.skipTest('optional retained source fixture unavailable')
        row=next(r for r in json.loads(resources.read_text())['textures'] if r['object'].endswith('T_tiling_noise_008.T_tiling_noise_008'))
        self.assertEqual(source_g16_sample_channels(row),'GRAY_RGB_ONE')
        self.assertEqual(stage.source_texture_transport(row)['sample_channels'],'GRAY_RGB_ONE')
        self.assertEqual(source_g16_sample_channels(dict(source_format='TSF_RGBA16F')),'IDENTITY')
        changed=dict(row,source_sha256='0'*64)
        with self.assertRaisesRegex(Exception,'CHANNEL_HASH_CHANGED'):
            source_g16_sample_channels(changed)

    def test_source_uv_restage_changes_only_builder_policy_and_is_idempotent(self):
        shader='material {\n    name : SolumImportedMaterial,\n}\nvertex {\nmaterial.uv0.x += 2.0;\n}\nfragment {\n// exact graph\n}\n'
        fixed=stage._explicit_source_uv_shader(shader)
        self.assertEqual(fixed.replace('    flipUV : false,\n',''),shader)
        self.assertEqual(stage._explicit_source_uv_shader(fixed),fixed)
        explicit=shader.replace('name : SolumImportedMaterial,','name : SolumImportedMaterial,\n    flipUV : true,')
        self.assertEqual(stage._explicit_source_uv_shader(explicit),fixed)
        with self.assertRaisesRegex(ValueError,'DOMAIN_UNVERIFIED'):
            stage._explicit_source_uv_shader(shader.replace('SolumImportedMaterial','UnknownMaterial'))
        with self.assertRaisesRegex(ValueError,'POLICY_UNVERIFIED'):
            stage._explicit_source_uv_shader(explicit.replace('flipUV : true,','flipUV : maybe,'))

    def test_retained_author_map_context_is_not_final_view_or_constant_linked_location(self):
        asset=Path('/storage/emulated/0/Download/SOLUM_VFX_DONORS/packages/arpg_vfx_barbarianwarrior/payload/ARPG VFX - BarbarianWarrior UE5.1+/ARPG VFX - BarbarianWarrior UE5.1-5.7/Content/Barbar/Maps/Showcase.umap')
        if not asset.exists():self.skipTest('optional retained original UE5.1 map fixture not available')
        self.assertEqual(stage.digest_file(asset),'1302e780117030a4178fc6a341f55f76d7cd6c7841ba4d6950a2ba83bff80fad')
        with tempfile.TemporaryDirectory() as directory:
            config=Path(directory)/'DefaultEngine.ini';config.write_text(
                '[/Script/Engine.RendererSettings]\nr.DefaultFeature.AutoExposure.ExtendDefaultLuminanceRange=True\n'
                '[/Script/Other]\nSecurityToken=SHOULD_NEVER_BE_EXPORTED\n')
            result=stage.source_map_presentation_inputs(asset,config)
        self.assertEqual(result['status'],'SOURCE_TAGS_RETAINED_NOT_FINAL_VIEW')
        self.assertEqual(len(result['postprocess_volumes']),1);self.assertEqual(len(result['spawn_calls']),9)
        self.assertFalse(result['source_final_view']);self.assertFalse(result['solum_execution'])
        self.assertNotIn('SHOULD_NEVER_BE_EXPORTED',json.dumps(result))
        self.assertFalse(result['authored_renderer_config']['effective_renderer_cvars'])
        for spawn in result['spawn_calls']:
            pins={p['name']:p for p in spawn['fields']}
            self.assertEqual(pins['SpawnTransform_Location']['state'],'CURRENT_LINKED_INPUT_REQUIRED')
            self.assertEqual(pins['SpawnTransform_Scale']['default_value'],'1.000000,1.000000,1.000000')
        overrides={r['parameter']:r for r in result['postprocess_volumes'][0]['overrides']}
        self.assertEqual(overrides['BloomMethod']['value'],'BM_FFT')
        self.assertEqual(overrides['BloomIntensity']['value'],5)
        self.assertEqual(overrides['AutoExposureSpeedUp']['state'],'NATIVE_CONSTRUCTOR_REQUIRED')
        for spawn in result['spawn_calls']:
            parent=next(p for p in spawn['fields'] if p['name']=='SpawnTransform')
            self.assertEqual(parent['state'],'SOURCE_SPLIT_INPUTS_REQUIRED')
        with patch('ueassettool.blueprint.BlueprintGraphDecoder.decode',side_effect=stage.UEAssetError('unsupported sibling graph')):
            partial=stage.source_map_presentation_inputs(asset)
        self.assertEqual(partial['status'],'PARTIAL_SOURCE_CONTEXT');self.assertEqual(len(partial['postprocess_volumes']),1)
        self.assertEqual(partial['failures'][0]['REASON_CODE'],'SOURCE_CONTEXT_GRAPH_UNASSESSED')

    def test_native_texture_format_audit_collects_all_mismatches(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);assets=root/'assets';folder=assets/'assets/env/p63/vfx/imported_layer';folder.mkdir(parents=True)
            proof=root/'proof';proof.mkdir();rows=[]
            for index,fmt in enumerate(('RGBA16F_NPY','R32F_NPY')):
                payload=folder/('%d.npy'%index);payload.write_bytes(b'verified '+bytes([index]))
                rows.append(dict(id=str(index),asset_path='env/p63/vfx/imported_layer/'+payload.name,
                    sha256=stage.digest_file(payload),byte_length=payload.stat().st_size,color_space='LINEAR_DATA',
                    source_transport=dict(format=fmt,source_format='TSF_RGBA16' if index==0 else 'TSF_G16')))
            binding=folder/'component.json';binding.write_text(json.dumps(dict(layers=[dict(source_owner='meshOwner',textures=rows)])))
            (folder/'binding.json').write_text(json.dumps(dict(owner_instances=[dict(binding_asset='env/p63/vfx/imported_layer/component.json')])))
            log=proof/'device.log';log.write_text('VFX_TEXTURE_UPLOAD RESOURCE=0 NATIVE_FORMAT=RGBA8 TRANSPORT=UBYTE BYTES=8 GPU_TEXEL_FETCH=NOT_MEASURED\n')
            failed=stage.audit_owner_texture_uploads(proof,assets)
            self.assertEqual(failed['status'],'FAIL');self.assertEqual(len(failed['failures']),2)
            log.write_text('VFX_TEXTURE_UPLOAD RESOURCE=0 NATIVE_FORMAT=RGBA16F TRANSPORT=HALF BYTES=8 GPU_TEXEL_FETCH=NOT_MEASURED\n'
                'VFX_TEXTURE_UPLOAD RESOURCE=1 NATIVE_FORMAT=R32F TRANSPORT=FLOAT BYTES=8 GPU_TEXEL_FETCH=NOT_MEASURED\n'
                'VFX_TEXTURE_UPLOAD RESOURCE=commonCache NATIVE_FORMAT=RGBA8 TRANSPORT=UBYTE BYTES=4 GPU_TEXEL_FETCH=NOT_MEASURED\n')
            passed=stage.audit_owner_texture_uploads(proof,assets)
            self.assertEqual(passed['status'],'PASS_SCOPED');self.assertEqual(passed['checked_resources'],2)
            self.assertEqual(passed['outside_source_scope'][0]['OWNER'],'commonCache')
            self.assertEqual(passed['gpu_texel_fetch'],'NOT_MEASURED')
            rows[0]['sha256']='0'*64;binding.write_text(json.dumps(dict(layers=[dict(source_owner='meshOwner',textures=rows)])))
            self.assertEqual(stage.audit_owner_texture_uploads(proof,assets)['status'],'FAIL')

    def test_source_precision_transport_reuses_verified_cache_and_preserves_original(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);png=root/'source.png';png.write_bytes(b'original source bytes')
            half=root/'source.npy';half.write_bytes(b'existing converted transport')
            source=dict(output_path=str(png),output_sha256=stage.digest_file(png),state='VERIFIED_EXPORTED',
                source_format='TSF_RGBA16',sampling=dict(color_space='LINEAR_DATA'),
                runtime_upload_state='HALF_TRANSPORT_PREPARED_PHYSICAL_UNVERIFIED',
                runtime_half_path=str(half),runtime_half_sha256=stage.digest_file(half),
                runtime_half_source_sha256=stage.digest_file(png),runtime_half_max_component_absolute_error=.00024)
            selected=stage.source_texture_transport(source)
            self.assertEqual(selected['path'],str(half));self.assertEqual(selected['format'],'RGBA16F_NPY')
            self.assertEqual(png.read_bytes(),b'original source bytes')
            for patch_value in (dict(runtime_half_source_sha256='0'*64),dict(runtime_half_sha256='0'*64),
                                dict(runtime_upload_state='UNASSESSED'),dict(sampling=dict(color_space='SRGB'))):
                with self.subTest(patch_value=patch_value),self.assertRaises(ValueError):
                    stage.source_texture_transport(dict(source,**patch_value))
            source.update(source_format='TSF_BGRA8')
            self.assertEqual(stage.source_texture_transport(source)['path'],str(png))
            for fmt in ('TSF_RGBA32F','TSF_R16F',None):
                with self.subTest(fmt=fmt),self.assertRaisesRegex(ValueError,'SOURCE_TEXTURE_PRECISION_FORMAT_UNSUPPORTED'):
                    stage.source_texture_transport(dict(source,source_format=fmt))

    def test_precision_restage_collects_sibling_errors_and_keeps_bindings_unchanged(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);assets=root/'assets/env/p63/vfx/imported_layer';assets.mkdir(parents=True)
            resource=root/'resources.json';resource.write_text(json.dumps(dict(textures=[dict(object='texture') ])))
            kernel=root/'kernels.json';kernel.write_text('{}')
            layer=lambda owner:dict(source_owner=owner,layer_id=owner,textures=[dict(object='texture',sha256='old')])
            binding=assets/'component_0000.binding.json';binding.write_text(json.dumps(dict(layers=[layer('first'),layer('second')])))
            bundle=root/'bundle.json';bundle.write_text(json.dumps(dict(rows=[dict(native_owner=o,material=dict(kernel_path=str(kernel))) for o in ('first','second')])))
            join=root/'join.json';join.write_text(json.dumps(dict(failures=[],components=[dict(instance_id='component_0000',bundle=str(bundle))])))
            before=binding.read_bytes()
            with patch.object(stage,'source_texture_transport',side_effect=ValueError('MISSING_PREPARED_TRANSPORT')):
                result=stage.restage_owner_texture_precision(join,root)
            self.assertEqual(result['status'],'REJECTED');self.assertEqual(result['examined'],2)
            self.assertEqual(len(result['failures']),2);self.assertEqual(binding.read_bytes(),before)

    def test_texture_decode_receipt_is_independent_channels_not_material_tuning(self):
        line='VFX_TEXTURE_DECODE RESOURCE=noise DEFAULT='+','.join(['0']*9)+' STRAIGHT='+','.join(['7d9546']*9)+' PREMULTIPLIED=false BOUNDARY=ANDROID_DECODE_BEFORE_GPU_UPLOAD'
        result=stage._audit_straight_texture_decode(line)
        self.assertEqual(result['status'],'PASS_COLD_DECODE_ONLY');self.assertEqual(result['recovered_zero_alpha_rgb'],9)
        self.assertEqual(result['gpu_texture_fetch'],'NOT_TESTED')
        self.assertEqual(stage._audit_straight_texture_decode(line+'\n'+line)['status'],'FAIL')
        self.assertEqual(stage._audit_straight_texture_decode(line.replace('false','true'))['status'],'FAIL')
        self.assertEqual(stage._audit_straight_texture_decode(line.replace('7d9546','ff7d9546'))['status'],'FAIL')
        self.assertEqual(stage._audit_straight_texture_decode('')['status'],'NOT_REQUESTED')

    def test_material_upload_expectation_uses_source_mask_defaults_and_hdr_color(self):
        data=','.join(map(str,struct.pack('<4f',1,1,1,1)))
        row=dict(source_renderer_properties=dict(properties=[dict(name='ColorBinding',
            value_ue_text='(DataSetVariable=(Name="Color"),RootVariable=(VarData=('+data+')),bBindingExistsOnSource=True)')]),
            source_renderer_material=dict(host_policy='PARTICLE_BINDINGS_EXCLUDE_HOST_STORE',compiled_mask=1,
                bank_fields=['Particles.DynamicMaterialParameter',None,None,None],random_field='Particles.MaterialRandom',
                source_vf_defaults=[1]*16+[0]))
        def attribute(name,values):
            return dict(name=name,float_components=len(values),half_components=0,int_components=0,
                float32_le_aos_base64=base64.b64encode(struct.pack('<'+'f'*len(values),*values)).decode())
        emitter=dict(instances=1,attributes=[attribute('Color',[25,2,0,1]),
            attribute('DynamicMaterialParameter',[.5,0,2,1]),attribute('DynamicMaterialParameter1',[9,9,9,9]),
            attribute('MaterialRandom',[.25])])
        vertex=[2,3,4,.125,.75,0,1,0,.5,.25,1,1]
        payload=struct.pack('<8sIIIII',b'SVXMESH3',3,3,3,12,2)+struct.pack('<'+'f'*36,*(vertex*3))+struct.pack('<3H',0,1,2)
        expected=stage._source_mesh_material_attributes(row,emitter,0,payload)[0]
        self.assertEqual(len(expected),31);self.assertEqual(expected[:10],[.125,.75,25,2,0,1,.5,.25,1,1])
        self.assertEqual(expected[10:14],[.5,0,2,1]);self.assertEqual(expected[14:26],[1]*12)
        self.assertEqual(expected[26:],[.25,1,2,3,4])
        # Defaults are used only when the source binding itself is disconnected.
        row['source_renderer_properties']['properties'][0]['value_ue_text']=row['source_renderer_properties']['properties'][0]['value_ue_text'].replace(',bBindingExistsOnSource=True','')
        self.assertEqual(stage._source_mesh_material_attributes(row,emitter,0,payload)[0][2:6],[1]*4)
        row['source_renderer_material']['host_policy']='UNKNOWN'
        with self.assertRaisesRegex(ValueError,'HOST_STORE_UNASSESSED'):
            stage._source_mesh_material_attributes(row,emitter,0,payload)

    def test_shared_exposure_restage_changes_no_graph_or_alpha(self):
        from types import SimpleNamespace
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);output=root/'stage';folder=output/'assets/env/p63/vfx/imported_layer';folder.mkdir(parents=True)
            original='material {\n culling : none\n}\nfragment {\n material.baseColor = vec4((n0) * (clamp(a, 0.0, 1.0)), a);\n}\n'
            exposed=original.replace(' culling : none',' doubleSided : true,\n culling : none').replace(
                'vec4((n0) * (clamp(a, 0.0, 1.0)), a)',
                'vec4(((n0) * (clamp(a, 0.0, 1.0))) * getExposure(), a)')
            source=root/'old.mat';source.write_text(original);binary=root/'old.filamat';binary.write_bytes(b'old')
            (folder/'old.filamat').write_bytes(b'old');receipt=root/'prepared.json';receipt.write_text('{"depth_contract":{}}')
            contract=dict(blend='transparent',shading='unlit',two_sided=True,bDisableDepthTest=False)
            kernel=dict(material_contract=contract,required_inputs=[]);sha=hashlib.sha256(json.dumps(kernel,sort_keys=True,separators=(',',':')).encode()).hexdigest()
            kp=root/'kernels.json';kp.write_text(json.dumps(dict(kernels=[dict(kernel=kernel)])))
            program=dict(path=str(binary),source_sha256=stage.digest_file(source),sha256=stage.digest_file(binary))
            bundle=root/'bundle.json';bundle.write_text(json.dumps(dict(instance_id='component_0000',rows=[dict(native_owner='owner',
                material=dict(programs=dict(color=program),kernel_path=str(kp),kernel_sha256=sha,receipt=str(receipt)))])))
            binding=folder/'component_0000.binding.json';binding.write_text(json.dumps(dict(layers=[dict(source_owner='owner',
                source_material_contract=contract,program=dict(asset_path='env/p63/vfx/imported_layer/old.filamat',sha256=program['sha256'],byte_length=3))])))
            join=root/'join.json';join.write_text(json.dumps(dict(components=[dict(bundle=str(bundle))],failures=[])))
            def compiler(command,**options):
                Path(command[command.index('-o')+1]).write_bytes(b'exposed');return SimpleNamespace(returncode=0,stderr='')
            with patch.object(stage,'filament_source',return_value=exposed),patch.object(stage.subprocess,'run',side_effect=compiler):
                result=stage.restage_owner_material_depth(join,output,'matc',shared_emission=True)
            self.assertEqual(result['failures'],[]);self.assertEqual(len(result['changes']),1)
            self.assertEqual(source.read_text(),original)
            with patch.object(stage,'filament_source',return_value=exposed):
                audit=stage.audit_owner_material_contracts(join,output)
            self.assertEqual((audit['examined'],audit['passed'],audit['failed']),(1,1,0))
            self.assertEqual(audit['visual_parity'],'UNVERIFIED')
            with patch.object(stage,'filament_source',return_value=exposed.replace('clamp(a,','clamp(a*2,')):
                audit=stage.audit_owner_material_contracts(join,output)
            self.assertEqual(audit['failed'],1)
            self.assertIn('SOURCE_TO_BACKEND_PROGRAM_MISMATCH',audit['rows'][0]['reasons'])
            current=binding.read_bytes()
            with patch.object(stage,'filament_source',return_value=exposed.replace('clamp(a,','clamp(a*2,')):
                rejected=stage.restage_owner_material_depth(join,output,'matc',shared_emission=True)
            self.assertEqual(len(rejected['failures']),1);self.assertEqual(binding.read_bytes(),current)
            # Producer and auditor must not both agree on the same old bug:
            # even a mocked generator returning the compiled text cannot
            # certify missing lit premultiplication/specular fade.
            contract['shading']='lit';kernel['outputs']={'BaseColor':['n0',3],'Opacity':['a',1]}
            sha=hashlib.sha256(json.dumps(kernel,sort_keys=True,separators=(',',':')).encode()).hexdigest()
            kp.write_text(json.dumps(dict(kernels=[dict(kernel=kernel)])))
            bd=json.loads(bundle.read_text());bd['rows'][0]['material']['kernel_sha256']=sha
            bundle.write_text(json.dumps(bd))
            doc=json.loads(binding.read_text());doc['layers'][0]['source_material_contract']=contract
            binding.write_text(json.dumps(doc))
            with patch.object(stage,'filament_source',return_value=exposed):
                independent=stage.audit_owner_material_contracts(join,output)
            self.assertIn('FILAMENT_LIT_PREMULTIPLIED_FADE_CONTRACT_VIOLATION',independent['rows'][0]['reasons'])

    def test_depth_policy_restage_is_shared_and_fail_closed_without_original_edits(self):
        from types import SimpleNamespace
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);output=root/'stage';folder=output/'assets/env/p63/vfx/imported_layer';folder.mkdir(parents=True)
            old_shader='material {\n depthWrite : false,\n culling : none\n}\nfragment {\n ORIGINAL_BODY\n}\n'
            shader=old_shader.replace(' culling : none',' depthCulling : false,\n culling : none')
            source=root/'old.mat';source.write_text(old_shader);binary=root/'old.filamat';binary.write_bytes(b'old')
            receipt=root/'material_preparation.json';receipt.write_text(json.dumps(dict(depth_contract={})))
            contract=dict(blend='transparent',shading='lit',two_sided=True,bDisableDepthTest=True)
            kernel=dict(material_contract=contract,required_inputs=[])
            sha=hashlib.sha256(json.dumps(kernel,sort_keys=True,separators=(',',':')).encode()).hexdigest()
            kp=root/'kernels.json';kp.write_text(json.dumps(dict(kernels=[dict(kernel=kernel)])))
            program=dict(path=str(binary),source_sha256=stage.digest_file(source),sha256=stage.digest_file(binary))
            old_asset='env/p63/vfx/imported_layer/old.filamat';(output/'assets'/old_asset).write_bytes(b'old')
            bundles=[];bindings=[];components=[]
            for i in range(3):
                owner='source.owner';identity=f'component_{i:04d}'
                bundle=root/(identity+'.json');bundle.write_text(json.dumps(dict(instance_id=identity,rows=[dict(native_owner=owner,
                    material=dict(programs=dict(color=program),kernel_path=str(kp),kernel_sha256=sha,receipt=str(receipt)))])))
                binding=folder/(identity+'.binding.json');binding.write_text(json.dumps(dict(layers=[dict(source_owner=owner,
                    source_material_contract=contract,program=dict(asset_path=old_asset,sha256=program['sha256'],byte_length=3))])))
                bundles.append(bundle);bindings.append(binding);components.append(dict(bundle=str(bundle)))
            join=root/'join.json';join.write_text(json.dumps(dict(components=components,failures=[])))
            def compile_fake(command,**options):
                Path(command[command.index('-o')+1]).write_bytes(b'new');return SimpleNamespace(returncode=0,stderr='')
            originals=[p.read_bytes() for p in bundles]+[source.read_bytes(),binary.read_bytes()]
            with patch.object(stage,'filament_source',return_value=shader),patch.object(stage.subprocess,'run',side_effect=compile_fake) as compile_run:
                result=stage.restage_owner_material_depth(join,output,'fake-matc')
                self.assertFalse(result['failures']);self.assertEqual(result['examined'],3)
                self.assertEqual(result['compiled_shared_programs'],1);self.assertEqual(len(result['changes']),3)
                self.assertEqual(compile_run.call_count,1)
            self.assertEqual(originals,[p.read_bytes() for p in bundles]+[source.read_bytes(),binary.read_bytes()])
            current=[p.read_bytes() for p in bindings]
            with patch.object(stage,'filament_source',return_value=shader.replace('ORIGINAL_BODY','UNRELATED_EDIT')):
                rejected=stage.restage_owner_material_depth(join,output,'fake-matc')
            self.assertEqual(len(rejected['failures']),3);self.assertEqual(rejected['changes'],[])
            self.assertEqual(current,[p.read_bytes() for p in bindings])

            # The independently proven UV repair must survive later depth checks:
            # exact existing programs are validated without recompilation.
            (output/'material_depth_policy_restage.json').write_text(json.dumps(result))
            uv_shader=shader.replace('material {','material {\n flipUV : false,',1)
            uv_asset='env/p63/vfx/imported_layer/uv.filamat'
            (output/'assets'/uv_asset).write_bytes(b'uv')
            uv_program=dict(asset_path=uv_asset,sha256=stage.digest_file(output/'assets'/uv_asset),byte_length=2)
            uv_changes=[]
            for change,binding in zip(result['changes'],bindings):
                document=json.loads(binding.read_text());document['layers'][0]['program']=uv_program
                binding.write_text(json.dumps(document))
                uv_changes.append(dict(change,program_kind='program',new_program=uv_program,
                    source_shader_sha256=hashlib.sha256(uv_shader.encode()).hexdigest()))
            (output/'material_uv_policy_restage.json').write_text(json.dumps(dict(
                status='STAGED_NOT_PHYSICALLY_PROVEN',source_join_sha256=stage.digest_file(join),changes=uv_changes)))
            current=[p.read_bytes() for p in bindings]
            with patch.object(stage,'filament_source',return_value=uv_shader),patch.object(stage.subprocess,'run') as compile_run:
                verified=stage.restage_owner_material_depth(join,output,'fake-matc')
            self.assertEqual(verified['failures'],[]);self.assertEqual(verified['changes'],[])
            compile_run.assert_not_called()
            self.assertEqual(current,[p.read_bytes() for p in bindings])

    def test_source_mesh_geometry_preserves_volume_owner_trs_and_binding_defaults(self):
        def binding(name,default,bound):
            data=','.join(map(str,struct.pack('<'+'f'*len(default),*default)))
            return '(DataSetVariable=(Name="'+name+'"),RootVariable=(VarData=('+data+'))'+(',bBindingExistsOnSource=True' if bound else '')+')'
        props=dict(Meshes='((Mesh=/Script/Engine.StaticMesh\'"/Game/M.M"\'))',bLockedAxisEnable='False',
            PositionBinding=binding('Position',(0,0,0),True),ScaleBinding=binding('Scale',(1,1,1),True),
            MeshOrientationBinding=binding('MeshOrientation',(0,0,0,1),False),
            CameraOffsetBinding=binding('CameraOffset',(0,),False))
        row=dict(local_space=False,source_facing_mode='Default',source_renderer_properties=dict(
            properties=[dict(name=k,value_ue_text=v) for k,v in props.items()]))
        attrs=[dict(name=name,float_components=len(values),half_components=0,int_components=0,
            float32_le_aos_base64=base64.b64encode(struct.pack('<'+'f'*len(values),*values)).decode())
            for name,values in [('Position',(100,200,300)),('Scale',(2,3,4))]]
        emitter=dict(instances=1,attributes=attrs)
        frame=dict(component_pose=dict(translation_cm=[1000,2000,3000],scale=[5,6,7],quaternion_xyzw=[0,0,0,1]))
        vertices=[(0,0,0),(1,0,0),(0,1,0),(0,0,1)]
        bounds,samples=stage._source_mesh_geometry(row,frame,emitter,0,None,vertices)
        self.assertEqual(bounds,[2,3,-1,5,7,1])
        self.assertEqual(stage._source_mesh_anchor(row,frame,emitter,0),[2,3,-1])
        self.assertEqual(samples[3],[2,3,1])
        row['local_space']=True
        bounds,samples=stage._source_mesh_geometry(row,frame,emitter,0,None,vertices)
        self.assertEqual(bounds,[32,51,-15,50,79,-5])
        self.assertEqual(stage._source_mesh_anchor(row,frame,emitter,0),[32,51,-15])
        # A disconnected default orientation must not be overridden by a
        # coincidentally present dataset field (the old State.has mistake).
        emitter['attributes'].append(dict(name='MeshOrientation',float_components=4,half_components=0,int_components=0,
            float32_le_aos_base64=base64.b64encode(struct.pack('<4f',1,0,0,0)).decode()))
        self.assertEqual(stage._source_mesh_geometry(row,frame,emitter,0,None,vertices)[0],bounds)
        row['source_renderer_properties']['properties'][0]['value_ue_text']='((Mesh=M,Scale=(X=2,Y=1,Z=1)))'
        with self.assertRaisesRegex(ValueError,'NONDEFAULT_RESOURCE'):
            stage._source_mesh_geometry(row,frame,emitter,0,None,vertices)

    def test_renderer_policy_restage_is_signed_stable_and_batch_fail_closed(self):
        def properties(mode='None',hint='0'):
            return dict(SortMode=mode,bSortOnlyWhenTranslucent='True',SortOrderHint=hint,RendererVisibility='0',
                RendererEnabledBinding='(ParamMapVariable=(TypeDefHandle=(RegisteredTypeIndex=76)))',
                PositionBinding='(DataSetVariable=(Name="Position"),bBindingExistsOnSource=True,bIsCachedParticleValue=True)',
                RendererVisibilityTagBinding='(DataSetVariable=(Name="VisibilityTag"),bIsCachedParticleValue=True)')
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);output=root/'stage';assets=output/'assets/env/p63/vfx/imported_layer'
            assets.mkdir(parents=True);components=[];bindings=[];bundles=[]
            for index in range(2):
                identity='component_'+str(index).zfill(4);bundle=root/(identity+'.bundle.json')
                native=[];layers=[]
                for suffix,hint in [('first','0'),('front','-1'),('equal','0')]:
                    owner=identity+'.'+suffix
                    native.append(dict(native_owner=owner,source_renderer_properties=dict(properties=[
                        dict(name=k,value_ue_text=v) for k,v in properties(hint=hint).items()])))
                    layers.append(dict(source_owner=owner,unchanged_material='original.'+suffix))
                bundle.write_text(json.dumps(dict(packet=dict(canonical_frame_sha256='a'*64),rows=native)))
                binding=assets/(identity+'.binding.json')
                binding.write_text(json.dumps(dict(recorded_source=dict(canonical_frame_sha256='a'*64),layers=layers)))
                components.append(dict(instance_id=identity,bundle=str(bundle)));bindings.append(binding);bundles.append(bundle)
            join=root/'join.json';join.write_text(json.dumps(dict(status='RESOURCES_JOINED_NOT_ADMITTED',failures=[],components=components)))
            result=stage.restage_owner_renderer_order(join,output)
            self.assertEqual(result['status'],'STAGED_NOT_PHYSICALLY_PROVEN');self.assertEqual(result['examined'],6)
            for binding in bindings:
                rows=json.loads(binding.read_text())['layers']
                self.assertEqual([r['unchanged_material'] for r in rows],['original.front','original.first','original.equal'])
                self.assertEqual([r['source_renderer_order']['draw_rank'] for r in rows],[0,1,2])
            before=[path.read_bytes() for path in bindings]
            bad=json.loads(bundles[1].read_text())
            for row in bad['rows'][1:]:
                for prop in row['source_renderer_properties']['properties']:
                    if prop['name']=='SortMode':prop['value_ue_text']='UNASSESSED'
            bundles[1].write_text(json.dumps(bad))
            result=stage.restage_owner_renderer_order(join,output)
            self.assertEqual(result['status'],'REJECTED');self.assertEqual(result['examined'],6)
            self.assertEqual(len(result['failures']),2)
            self.assertEqual([path.read_bytes() for path in bindings],before)

    def test_source_renderer_order_preserves_binding_alias_and_rejects_unhandled_host_hint(self):
        p=dict(SortMode='ViewDistance',bSortOnlyWhenTranslucent='True',SortOrderHint='0',RendererVisibility='0',
            RendererEnabledBinding='(ParamMapVariable=(TypeDefHandle=(RegisteredTypeIndex=76)))',
            PositionBinding='(DataSetVariable=(Name="Position"),bBindingExistsOnSource=True,bIsCachedParticleValue=True)',
            RendererVisibilityTagBinding='(DataSetVariable=(Name="VisibilityTag"),bIsCachedParticleValue=True)',
            CustomSortingBinding='(DataSetVariable=(Name="NormalizedAge"),bBindingExistsOnSource=True,bIsCachedParticleValue=True)')
        result=stage.source_renderer_order_profile(p)
        self.assertEqual(result['mode'],'VIEW_DISTANCE');self.assertTrue(result['only_translucent'])
        self.assertIsNone(result['visibility_field']);self.assertIsNone(result['custom_field'])
        p['SortMode']='CustomAscending';result=stage.source_renderer_order_profile(p)
        self.assertEqual(result['custom_field'],'Particles.NormalizedAge')
        p['SortOrderHint']='-1'
        self.assertEqual(stage.source_renderer_order_profile(p)['sort_order_hint'],-1)
        p['SortOrderHint']=str(1<<31)
        with self.assertRaisesRegex(ValueError,'ORDER_HINT'):stage.source_renderer_order_profile(p)
        p['SortOrderHint']='0';p['RendererEnabledBinding']='(ParamMapVariable=(Name="Emitter.Enabled"))'
        with self.assertRaisesRegex(ValueError,'ENABLED_HOST'):stage.source_renderer_order_profile(p)
        p['RendererEnabledBinding']='(ParamMapVariable=(TypeDefHandle=(RegisteredTypeIndex=76)))'
        p['PositionBinding']='(DataSetVariable=(Name="OtherPosition"),bBindingExistsOnSource=True,bIsCachedParticleValue=True)'
        with self.assertRaisesRegex(ValueError,'POSITION_ALIAS'):stage.source_renderer_order_profile(p)

    def test_light_order_has_no_mesh_sort_or_visibility_binding(self):
        p=dict(SortOrderHint='0',
            RendererEnabledBinding='(ParamMapVariable=(TypeDefHandle=(RegisteredTypeIndex=76)))',
            PositionBinding='(DataSetVariable=(Name="Position"),bBindingExistsOnSource=True,bIsCachedParticleValue=True)')
        result=stage.source_renderer_order_profile(p,light=True)
        self.assertEqual(result['mode'],'NONE')
        self.assertFalse(result['only_translucent'])
        self.assertIsNone(result['visibility_field'])
        self.assertIn('Light per-particle',result['source_authority'])
        with self.assertRaisesRegex(ValueError,'SORT_MODE'):
            stage.source_renderer_order_profile(p)

    def test_source_sprite_profile_requires_real_binding_defaults_and_keeps_global_setting_open(self):
        def binding(name,default,bound=False):
            data=','.join(map(str,struct.pack('<'+'f'*len(default),*default)))
            return '(DataSetVariable=(Name="'+name+'"),RootVariable=(VarData=('+data+'))'+(
                ',bBindingExistsOnSource=True' if bound else '')+')'
        p=dict(Alignment='VelocityAligned',FacingMode='FaceCamera',bRemoveHMDRollInVR='False',
            bUseMaterialCutoutTexture='False',SubImageSize='(X=1.000000,Y=1.000000)',
            PivotInUVSpace='(X=0.500000,Y=0.500000)',bSubImageBlend='False',PixelCoverageMode='Automatic')
        for key,name,value,bound in [
                ('PositionBinding','Position',(0,0,0),True),('ColorBinding','Color',(1,1,1,1),True),
                ('SpriteSizeBinding','SpriteSize',(50,50),True),('VelocityBinding','Velocity',(0,0,0),True),
                ('SpriteFacingBinding','SpriteFacing',(1,0,0),False),
                ('SpriteAlignmentBinding','SpriteAlignment',(1,0,0),False),
                ('SpriteRotationBinding','SpriteRotation',(0,),True),('CameraOffsetBinding','CameraOffset',(0,),False),
                ('UVScaleBinding','UVScale',(1,1),False),('PivotOffsetBinding','PivotOffset',(.5,.5),False),
                ('SubImageIndexBinding','SubImageIndex',(0,),False)]:p[key]=binding(name,value,bound)
        profile=stage.source_sprite_profile(p)
        self.assertEqual(profile['alignment'],'VELOCITY')
        self.assertEqual(profile['source_rotation_units'],'DEGREES_RAW_DATASET_VF_CONVERTS_PI_OVER_180_THEN_ROTATION_SCALE_1')
        self.assertEqual(profile['pixel_coverage_global_selection'],'CURRENT_SOURCE_CONFIG_REQUIRED')
        self.assertEqual(profile['pivot_uv'],[.5,.5])
        p['PivotInUVSpace']='(X=0.500000,Y=0.000000)'
        self.assertEqual(stage.source_sprite_profile(p)['pivot_uv'],[.5,0])
        p['PivotInUVSpace']='(X=1e999,Y=0.500000)'
        with self.assertRaisesRegex(ValueError,'PIVOT_NONFINITE'):stage.source_sprite_profile(p)
        p['PivotInUVSpace']='(X=0.500000,Y=0.500000)'
        self.assertTrue(stage.source_sprite_profile(p,True)['local_space'])
        self.assertFalse(stage.source_sprite_profile(p,False)['local_space'])
        p['bRemoveHMDRollInVR']='True'
        with self.assertRaisesRegex(ValueError,'NON_HMD'):stage.source_sprite_profile(p,True)
        p['bRemoveHMDRollInVR']='False'
        p['SpriteFacingBinding']=binding('SpriteFacing',(0,1,0))
        with self.assertRaisesRegex(ValueError,'DEFAULT_BYTES'):stage.source_sprite_profile(p)

    def test_owner_framing_maps_local_trs_not_world_and_rejects_invalid_footer(self):
        def text(value):
            data=value.encode();return struct.pack('>I',len(data))+data
        data=struct.pack('<3f',100,0,0)+bytes(4)
        base=text('source')+text('digest')+struct.pack('>I',1)+text('mesh')+struct.pack('>I',2)
        base+=struct.pack('>dqII',.1,0,1,1)+text('Particles.Position')+struct.pack('>I',16)+data
        base+=struct.pack('>dqIII',.2,1,0,0,0)
        pose=(1000,2000,3000,2,3,4,0,0,math.sqrt(.5),math.sqrt(.5))
        footer=text('component_0000')+struct.pack('>I',2)+struct.pack('>???10d',True,True,False,*pose)
        footer+=struct.pack('>???',False,False,True)
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);packet=root/'packet.svrp';metadata=root/'mesh.json'
            metadata.write_text(json.dumps(dict(geometry=dict(bounds_min=[0,0,0],bounds_max=[0,0,0]))))
            row=dict(mesh=dict(metadata=str(metadata)),local_space=True)
            packet.write_bytes(b'SVRP0001'+base)
            self.assertEqual(stage.recorded_mesh_bounds(packet,dict(mesh=row)),[0,0,-1,0,0,-1])
            packet.write_bytes(b'SVRP0002'+base+footer)
            for actual,expected in zip(stage.recorded_mesh_bounds(packet,dict(mesh=row)),[22,30,-10,22,30,-10]):
                self.assertAlmostEqual(actual,expected)
            row['local_space']=False
            self.assertEqual(stage.recorded_mesh_bounds(packet,dict(mesh=row)),[0,0,-1,0,0,-1])
            packet.write_bytes(packet.read_bytes()+b'x')
            with self.assertRaisesRegex(ValueError,'TRAILING_BYTES'):stage.recorded_mesh_bounds(packet,dict(mesh=row))
            packet.write_bytes(b'SVRP0002'+base+footer[:-1])
            with self.assertRaisesRegex(ValueError,'TRUNCATED'):stage.recorded_mesh_bounds(packet,dict(mesh=row))

    def test_owner_material_selection_visits_source_object_dependencies_and_keeps_blockers(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);source=root/'owner.uasset';source.write_bytes(b'original owner')
            actor=root/'actor.json';actor.write_text(json.dumps(dict(source=dict(
                path=str(source),sha256=stage.digest_file(source)))))
            ledger=root/'ledger.json';materials=['/Game/Ready.Ready','/Game/Blocked.Blocked']
            ledger.write_text(json.dumps(dict(provenance={str(actor):stage.digest_file(actor)},
                rows=[dict(source_renderer='renderer',renderer_class='NiagaraSpriteRendererProperties',
                    source_materials=materials,kernel_candidates={m:[] for m in materials})])))
            def discovery(manifest,contracts,**options):
                doc=json.loads(manifest.read_text())
                self.assertEqual(doc['renderers'][0]['references'],[dict(object=m) for m in materials])
                return dict(material_plans=[dict(material=m,plan={'fixture':m}) for m in materials])
            def compile_kernel(plan,**options):
                self.assertIn('texture_address_modes',options)
                blocked='Blocked' in plan['fixture']
                return dict(status='BLOCKED' if blocked else 'LOWERED_HOST_ONLY',
                    blockers=[dict(reason_code='SOURCE_FUNCTION_MISSING')] if blocked else [])
            resources=dict(texture_count=0,texture_verified_count=0,blocker_counts={})
            with patch.object(stage,'preflight',discovery),patch.object(stage,'prepare_normal_sampling_inputs',
                    return_value=dict(encodings={},address_modes={})),patch.object(stage,'compile_material_stages',compile_kernel),\
                    patch.object(stage,'_material_identity',lambda r,_:r['material']),\
                    patch.object(stage,'prepare_resources',return_value=resources):
                result=stage.prepare_owner_material_resources(ledger,actor,root,root/'output')
            self.assertEqual(result['examined'],2);self.assertEqual(result['prepared'],1)
            self.assertEqual(len(result['failures']),1);self.assertFalse(result['native_admission'])

    def test_source_kernel_error_does_not_abort_other_materials(self):
        records=[dict(material='bad',kernel=dict(material_contract=dict(blend='transparent',shading='unlit'),outputs={})),
                 dict(material='good',kernel=dict(material_contract=dict(blend='transparent',shading='unlit'),outputs={}))]
        def shader(kernel,**options):
            if not hasattr(shader,'called'):
                shader.called=True;raise stage.UEAssetError('SOURCE_BINDING_REQUIRED')
            return 'source program'
        result=self.run_stage(records,shader)
        self.assertEqual(len(result['rows']),1);self.assertEqual(len(result['failures']),1)
        self.assertEqual(result['status'],'REJECTED')

    def test_existing_v4_tangent_mesh_not_rejected_by_old_staging_guard(self):
        metadata=dict(geometry=dict(vertex_count=3,triangle_count=1))
        for version,components in ((3,8),(3,12),(4,12),(4,16)):
            payload=struct.pack('<8sIIIII',('SVXMESH'+str(version)).encode(),version,3,3,components,2)+bytes(3*components*4+6)
            self.assertEqual(stage.verify_mesh(payload,metadata),(3,3))
        bad=struct.pack('<8sIIIII',b'SVXMESH4',4,3,3,8,2)+bytes(3*8*4+6)
        with self.assertRaisesRegex(ValueError,'ABI'):stage.verify_mesh(bad,metadata)

    def test_local_velocity_facing_matches_literal_owner_srt(self):
        def binding(name,values,bound=False):
            data=','.join(str(v) for v in struct.pack('<'+'f'*len(values),*values))
            return '(DataSetVariable=(Name="'+name+'"),RootVariable=(VarData=('+data+'))'+(',bBindingExistsOnSource=True' if bound else '')+')'
        props=dict(Meshes='((Mesh=/Script/Engine.StaticMesh\'"/Game/M.M"\'))',bLockedAxisEnable='False',
            PositionBinding=binding('Position',(0,0,0)),ScaleBinding=binding('Scale',(1,1,1)),
            MeshOrientationBinding=binding('MeshOrientation',(0,0,0,1)),
            CameraOffsetBinding=binding('CameraOffset',(0,)),VelocityBinding=binding('Velocity',(0,1,0)))
        row=dict(local_space=True,source_facing_mode='Velocity',source_renderer_properties=dict(
            properties=[dict(name=k,value_ue_text=v) for k,v in props.items()]))
        frame=dict(component_pose=dict(translation_cm=[0,0,0],scale=[2,3,4],
            quaternion_xyzw=[0,math.sqrt(.5),0,math.sqrt(.5)]))
        bounds,samples=stage._source_mesh_geometry(row,frame,dict(instances=1,attributes=[]),0,None,
            [(0,0,0),(0,0,-1),(1,0,0),(0,1,0)])
        for actual,expected in zip(bounds,[0,0,0,3,2,4]):self.assertAlmostEqual(actual,expected)
        for index,expected in [(1,[3,0,0]),(2,[0,0,4]),(3,[0,2,0])]:
            for actual,value in zip(samples[index],expected):self.assertAlmostEqual(actual,value)

    def test_owner_inventory_keeps_repeated_instances_and_independent_reasons(self):
        renderer=dict(owner='/Game/A.A:emitter.MeshRenderer',class_='/Script/Niagara.NiagaraMeshRendererProperties',
            properties=dict(properties=[dict(name='Meshes',value_ue_text="/Game/Mesh.M"),
                dict(name='FacingMode',value_ue_text='Velocity')]))
        renderer['class']=renderer.pop('class_')
        component=dict(system='/Game/A.A',emitters=[dict(emitter_handle='a'*32,cache_emitter_name='emitter',local_space=False,renderers=[renderer])])
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);capture=root/'capture.json';rec=root/'reconciliation.json';resources=root/'resources';resources.mkdir()
            capture.write_text(json.dumps(dict(owner_gate=dict(status='PASS_OWNER_RECORDING_NOT_VISUAL_PARITY'),
                component_tracks=[dict(component,instance_id='component_0000'),dict(component,instance_id='component_0001')])))
            rec.write_text(json.dumps(dict(current_material_dataset_bundle=dict(rows=[]))))
            result=stage.owner_resource_inventory(capture,rec,resources,root/'result.json')
            self.assertEqual(result['source_renderer_instances'],2)
            self.assertEqual(result['source_systems'],1)
            self.assertEqual(result['shared_join_actions']['MATERIAL_SLOT_SELECTION_UNASSESSED'],2)
            self.assertEqual(result['shared_join_actions']['ORIGINAL_GEOMETRY_PAYLOAD_NOT_PREPARED'],2)
            self.assertFalse(result['admitted']);self.assertFalse(result['physical_execution'])
    def test_recorded_command_audit_rejects_duplicates_missing_layers_and_bad_restore(self):
        asset='/Game/A.A';layer='_Game_A.A.mesh'
        bundle=dict(source=dict(asset_path=asset),rows=[dict(cache_emitter='mesh',mesh=dict(index_count=6))])
        frames=[dict(cache_frame_accepted=True,emitters=[dict(emitter_name='mesh',emitter_index=0,instances=2)]),
                dict(cache_frame_accepted=True,emitters=[dict(emitter_name='mesh',emitter_index=0,instances=0)])]
        log='VFX_FILAMENT_INDEXED_ADMISSION FRAME=1 LAYER='+layer+' SLOT=0 INDEX_COUNT=12 PREPARED_COMMANDS=1 MATCHING_SOURCE_COMMANDS=0 DUPLICATE=0\n'
        receipt=dict(rendered_frames=2,restore_matches_source=True)
        result=stage.audit_recorded_render(bundle,frames,log,receipt)
        self.assertEqual(result['status'],'PASS');self.assertEqual(result['checked_layer_frames'],2)
        for broken in ('',log+log,log.replace('INDEX_COUNT=12','INDEX_COUNT=24'),
                       log.replace('DUPLICATE=0','DUPLICATE=1')):
            self.assertEqual(stage.audit_recorded_render(bundle,frames,broken,receipt)['status'],'FAIL')
        receipt['restore_matches_source']=False
        self.assertEqual(stage.audit_recorded_render(bundle,frames,log,receipt)['status'],'FAIL')

    def test_recorded_command_audit_sprite_and_original_complete_empty_tick(self):
        bundle=dict(source=dict(asset_path='/Game/A.A'),rows=[dict(cache_emitter='sprite',consumer='SPRITE',mesh=None)])
        frames=[dict(cache_frame_accepted=True,emitters=[dict(emitter_name='sprite',emitter_index=0,instances=2)]),
                dict(cache_frame_accepted=False,component_complete=True,emitters=None)]
        log='VFX_FILAMENT_INDEXED_ADMISSION FRAME=1 LAYER=_Game_A.A.sprite SLOT=0 INDEX_COUNT=12 PREPARED_COMMANDS=1 MATCHING_SOURCE_COMMANDS=0 DUPLICATE=0\n'
        result=stage.audit_recorded_render(bundle,frames,log,dict(rendered_frames=2,restore_matches_source=True))
        self.assertEqual(result['status'],'PASS');self.assertEqual(result['source_frames'],2)
        extra=log.replace('FRAME=1','FRAME=2')
        self.assertEqual(stage.audit_recorded_render(bundle,frames,log+extra,dict(rendered_frames=2,restore_matches_source=True))['status'],'FAIL')

    def test_full_owner_command_audit_held_and_dead_frames_are_not_omitted(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);track=root/'component_0000'/'frames.jsonl.gz';track.parent.mkdir()
            frames=[dict(step=0,cache_frame_accepted=True,source_tick_count=7,
                emitters=[dict(emitter_name='sprite',emitter_index=0,instances=2)]),
                dict(step=1,same_source_tick_as_last_capture=True,source_tick_count=7,component_exists=True),
                dict(step=2,component_complete=True,component_active=False,emitters=[])]
            raw=b''.join((json.dumps(frame)+'\n').encode() for frame in frames)
            track.write_bytes(gzip.compress(raw))
            bundle=root/'bundle.json';bundle.write_text(json.dumps(dict(instance_id='component_0000',
                source=dict(asset_path='/Game/A.A'),rows=[dict(cache_emitter='sprite',consumer='SPRITE')],
                provenance={str(track):stage.digest_file(track)},
                packet=dict(source_trace_sha256=hashlib.sha256(raw).hexdigest()))))
            join=root/'join.json';join.write_text(json.dumps(dict(failures=[],components=[dict(bundle=str(bundle))])))
            manifest=root/'manifest.json';manifest.write_text(json.dumps(dict(shared_steps=3)))
            layer='component_0000._Game_A.A.sprite'
            log=''.join('VFX_FILAMENT_INDEXED_ADMISSION FRAME='+str(frame)+' LAYER='+layer+
                ' SLOT=0 INDEX_COUNT=12 PREPARED_COMMANDS=1 MATCHING_SOURCE_COMMANDS=0 DUPLICATE=0\n'
                for frame in (1,2))
            receipt=dict(owner_instances=1,rendered_frames=3,restore_matches_source=True,restore_changed_pixels=0)
            result=stage.audit_recorded_owner_render(join,manifest,log,receipt)
            self.assertEqual(result['status'],'PASS');self.assertEqual(result['checked_layer_frames'],3)
            missing=stage.audit_recorded_owner_render(join,manifest,'',dict(receipt,native_admission_trace_requested=False))
            self.assertEqual(missing['status'],'BLOCKED');self.assertEqual(len(missing['failures']),1)
            self.assertEqual(missing['failures'][0]['REASON_CODE'],'NATIVE_COMMAND_TRACE_NOT_AVAILABLE')
            self.assertEqual(stage.audit_recorded_owner_render(join,manifest,'',
                dict(receipt,native_admission_trace_requested=True))['status'],'FAIL')
            for broken in (log.splitlines()[0],log+log.splitlines()[0],log.replace('DUPLICATE=0','DUPLICATE=1')):
                self.assertEqual(stage.audit_recorded_owner_render(join,manifest,broken,receipt)['status'],'FAIL')
            dead=log+'VFX_FILAMENT_INDEXED_ADMISSION FRAME=3 LAYER='+layer+' SLOT=0 INDEX_COUNT=12 PREPARED_COMMANDS=1 MATCHING_SOURCE_COMMANDS=0 DUPLICATE=0\n'
            self.assertEqual(stage.audit_recorded_owner_render(join,manifest,dead,receipt)['status'],'FAIL')
            frames[1]['source_tick_count']=8
            track.write_bytes(gzip.compress(b''.join((json.dumps(f)+'\n').encode() for f in frames)))
            data=json.loads(bundle.read_text());data['provenance'][str(track)]=stage.digest_file(track)
            bundle.write_text(json.dumps(data))
            with self.assertRaisesRegex(ValueError,'CAUSAL_AUTHORITY'):
                stage.audit_recorded_owner_render(join,manifest,log,receipt)

    def run_stage(self,records,shader):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);path=root/'kernels.json';path.write_text(json.dumps(dict(kernels=records)))
            def compile_program(argv,**kwargs):
                Path(argv[argv.index('-o')+1]).write_bytes(b'compiled')
                return type('Result',(),dict(returncode=0,stderr=''))()
            with patch.object(stage,'filament_source',shader),patch.object(stage.subprocess,'run',compile_program):
                return stage.prepare(path,root/'output','matc',None)
    def test_preparation_does_not_claim_execution(self):
        record=dict(material='source',kernel=dict(outputs=dict(Opacity=['opacity',1]),
            material_contract=dict(blend='transparent',shading='unlit')))
        receipt=self.run_stage([record],lambda *a,**kw:'material source')
        self.assertEqual(receipt['status'],'PREPARED_NOT_EXECUTED')
        self.assertFalse(receipt['physical_execution']);self.assertFalse(receipt['scene_admitted'])
        self.assertEqual(receipt['rows'][0]['stream_contract'],stage.SOURCE_INDEXED_MATERIAL_STREAM)
    def test_independent_failures_are_collected_without_ready_claim(self):
        receipt=self.run_stage([dict(material='a'),dict(material='b')],lambda *a,**kw:'unused')
        self.assertEqual(receipt['status'],'REJECTED');self.assertEqual(len(receipt['failures']),2)
        self.assertEqual(receipt['rows'],[])
    def test_unknown_output_is_not_silently_removed(self):
        record=dict(material='source',kernel=dict(outputs=dict(Unknown=['unknown',1]),
            material_contract=dict(blend='transparent',shading='unlit')))
        def reject(*args,**kwargs):raise ValueError('UNKNOWN_OUTPUT')
        receipt=self.run_stage([record],reject)
        self.assertEqual(receipt['status'],'REJECTED')
        self.assertIn('UNKNOWN_OUTPUT',receipt['failures'][0]['ACTUAL'])
