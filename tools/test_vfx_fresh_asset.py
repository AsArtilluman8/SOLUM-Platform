"""Portable cold admission/atomic-failure tests; not app/visual proof."""
import copy
import json
from pathlib import Path
import struct
import tempfile
import unittest
from unittest.mock import patch
from test_vfx_semantic_plan import fixture
from vfx_fresh_asset import assemble,snapshot,sprite_program,FreshAssetError,encode,sha,need
from vfx_material_program import compile_program
from vfx_author import run


def prepare_role_fixtures(root):
    """Analytic resource/binding controls,not another artistic effect family."""
    from PIL import Image
    root=Path(root);root.mkdir(parents=True,exist_ok=False)
    checker=Image.new('RGBA',(64,64));flow=Image.new('RGBA',(64,64))
    for y in range(64):
        for x in range(64):
            checker.putpixel((x,y),(220,90,30,255) if (x//8+y//8)%2 else (30,120,220,255))
            flow.putpixel((x,y),(round(x*255/63),round(y*255/63),128,255))
    encoded_normal=[230,128,200]
    images={'checker':(checker,'srgb'),'flow':(flow,'linear'),
            'normal':(Image.new('RGBA',(16,16),tuple(encoded_normal)+(255,)),'linear')}
    rows=[]
    for name,(img,role) in images.items():
        file=root/(name+'.png');img.save(file)
        rows.append(dict(id=name,file=file.name,sha256=sha(file.read_bytes()),color_space=role,
            alpha_mode='straight',license='OWN_ANALYTIC_TEST_FIXTURE',source='SOLUM material-role test',usage='LOCAL_ONLY'))
    catalog=encode(dict(schema='solum.vfx.resource-catalog/v2',images=rows));(root/'catalog.json').write_bytes(catalog)
    references={r['id']:dict(kind='catalog_rgba',resource_id=r['id'],sha256=r['sha256']) for r in rows}
    base=sprite_program(dict(surface_model='lit',emission=0,roughness=.7,sprite=dict(
        fixed_uv=dict(rect=[0,0,1,1],row_origin='top'),over_life={},blend='alpha')),'layer_texture')
    def node(ident,fn,params=None,**inputs):return dict(id=ident,function=fn,params=params or {},inputs=inputs)
    def ref(ident,channels=None):return dict(node=ident,**({'channels':channels} if channels else {}))
    files=[]
    for variant in ('reference','sampled','flowed','flat'):
        graph=copy.deepcopy(base);graph['id']='material_roles'
        graph['nodes'] += [node('flow_image','Sample',dict(resource='flow',color_space='LINEAR_DATA',filter='LINEAR',wrap='CLAMP'),uv=ref('uv')),
            node('flow_strength','Parameter',dict(name='FlowStrength',default=.2 if variant=='flowed' else 0)),
            node('flow_delta','Multiply',a=ref('flow_image','rg'),b=ref('flow_strength')),
            node('flow_uv','Add',a=ref('uv'),b=ref('flow_delta'))]
        graph['nodes'][1]['inputs']['uv']=ref('flow_uv')
        inputs={'flow':dict(resource=references['flow'],color_space='LINEAR_DATA')}
        if variant in ('reference','flat'):
            # Independent numeric reference,not the sampling implementation.
            normal=[0,0,1] if variant=='flat' else [2*v/255-1 for v in encoded_normal]
            graph['nodes'].append(node('normal_reference','Color',dict(value=normal)))
            graph['outputs']['normal']=ref('normal_reference')
        else:
            inputs['normal']=dict(resource=references['normal'],color_space='LINEAR_DATA')
            graph['nodes'] += [node('normal_image','Sample',dict(resource='normal',color_space='LINEAR_DATA',filter='LINEAR',wrap='CLAMP'),uv=ref('uv')),
                node('two','Scalar',dict(value=2)),node('one3','Color',dict(value=[1,1,1])),
                node('normal_scale','Multiply',a=ref('normal_image','rgb'),b=ref('two')),
                node('normal_signed','Subtract',a=ref('normal_scale'),b=ref('one3'))]
            graph['outputs']['normal']=ref('normal_signed')
        intent=dict(duration_s=4,seed=612,assumptions=['Analytic material role control;not AAA/authoring-time/family proof'],unknowns=[],layers=[
            dict(kind='particles',role='same lit card',start_s=0,end_s=4,count=1,position_m=[0,0,1.2],
                alignment='plane',plane_normal=[0,-1,0],plane_up=[0,0,1],size_m=2.4,lifetime_s=3.5,
                resource=references['checker'],material_functions=graph,material_inputs=inputs)])
        file=root/(variant+'.json');file.write_bytes(encode(intent));files.append(str(file))
    result=dict(catalog=str(root/'catalog.json'),catalog_sha256=sha(catalog),intents=files,
        expected_normal=[2*v/255-1 for v in encoded_normal],source='OWN_ANALYTIC_TEST_NOT_DONOR_OR_ART')
    (root/'fixture_receipt.json').write_bytes(encode(result));return result


def review_role_captures(primary,control):
    """One aggregate role gate: independent normal constant,negative control,
    flow response and unchanged-source drift. No artistic/FPS acceptance.
    Thresholds are fixed before capture:<=16pixels differ>3 for parity/drift;
    >100pixels differ>8 for normal and flow negative controls.
    """
    from PIL import Image,ImageChops
    primary=Path(primary);control=Path(control)
    owners=[json.loads((p/'run_receipt.json').read_text()) for p in (primary,control)]
    proofs=[json.loads((p/'project_gpu_receipt.json').read_text()) for p in (primary,control)]
    for key in ('compiled_artifact_sha256','probe_sha256','apk_sha256','native_sha256','facing_native_sha256',
                'studio_bloom_requested','studio_environment_control','studio_view_profile'):
        need(owners[0].get(key)==owners[1].get(key),'ROLE_CAPTURE_IDENTITY_MISMATCH:'+key)
    for d in proofs:
        need(d['gpu_executed'] and d['restore_changed_pixels']==0 and d['environment_restored'],'ROLE_CAPTURE_RESTORE')
    selected={}
    geometry=[];physical=[];source_documents={}
    for folder,owner,d in zip((primary,control),owners,proofs):
        manifests=[Path(k) for k in owner['studio_inputs_sha256'] if Path(k).name=='examples.json']
        need(len(manifests)==1,'ROLE_SOURCE_COLLECTION')
        manifest=manifests[0];need(sha(manifest.read_bytes())==owner['studio_inputs_sha256'][str(manifest)],'ROLE_COLLECTION_HASH')
        for label in ('ROLE_REFERENCE','ROLE_SAMPLED','ROLE_FLOWED','ROLE_FLAT','ROLE_REFERENCE_RECHECK'):
            rows=[row for row in d['examples'] if row['capture_id']==label]
            if not rows:continue
            need(len(rows)==1 and rows[0]['view']=='FRONT' and rows[0]['frame_count']==48,'ROLE_CAPTURE_PHASE')
            file=folder/(label+'.png')
            need(sha(file.read_bytes())==owner['captures_sha256'][file.name],'ROLE_CAPTURE_HASH')
            selected[label]=(file,rows[0])
            document=manifest.parent/rows[0]['id']/'effect.svfx'
            raw=document.read_bytes();need(sha(raw)==owner['studio_inputs_sha256'][str(document)],'ROLE_DOCUMENT_HASH')
            lines=dict(line.split('\t',1) for line in raw.decode().splitlines()[1:])
            geometry.append({k:v for k,v in lines.items() if k.startswith('construction.') and k!='construction.source.json'})
            source=json.loads(lines['construction.source.json'])['semantic_program']
            source_documents[label]=source
            scene=copy.deepcopy(source['scene']);scene.pop('materials')
            physical.append(dict(scene=scene,layers=source['layers'],anchors=source['anchors'],phases=source['phases']))
    need(len(selected)==5,'ROLE_CAPTURE_SET')
    need(all(x==geometry[0] for x in geometry) and all(x==physical[0] for x in physical),'ROLE_PHYSICAL_PARITY')
    a=copy.deepcopy(source_documents['ROLE_SAMPLED']);b=copy.deepcopy(source_documents['ROLE_FLOWED'])
    a.pop('provenance');b.pop('provenance')
    gain=next(n for n in b['scene']['materials']['m0']['authored_functions']['nodes'] if n['id']=='flow_strength')
    need(gain['params']['default']==.2,'ROLE_FLOW_CONTROL_VALUE');gain['params']['default']=0
    need(a==b,'ROLE_FLOW_CHANGED_OTHER_INPUTS')
    ages=[row['component_age_seconds'] for _,row in selected.values()]
    need(max(ages)-min(ages)<1e-6,'ROLE_CAPTURE_CLOCK_MISMATCH')
    def difference(left,right,threshold):
        with Image.open(selected[left][0]) as a,Image.open(selected[right][0]) as b:
            need(a.size==b.size==(384,384),'ROLE_CAPTURE_SIZE')
            delta=ImageChops.difference(a.convert('RGB'),b.convert('RGB'))
            values=list(delta.get_flattened_data() if hasattr(delta,'get_flattened_data') else delta.getdata())
            return dict(pixels_above=sum(max(p)>threshold for p in values),threshold=threshold,
                        max_channel=max(max(p) for p in values),pixels=len(values))
    metrics=dict(normal_parity=difference('ROLE_REFERENCE','ROLE_SAMPLED',3),
        normal_response=difference('ROLE_REFERENCE','ROLE_FLAT',8),
        flow_response=difference('ROLE_SAMPLED','ROLE_FLOWED',8),
        source_drift=difference('ROLE_REFERENCE','ROLE_REFERENCE_RECHECK',3))
    checks=dict(normal_parity=metrics['normal_parity']['pixels_above']<=16,
        normal_not_ignored=metrics['normal_response']['pixels_above']>100,
        flow_not_ignored=metrics['flow_response']['pixels_above']>100,
        source_drift=metrics['source_drift']['pixels_above']<=16)
    result=dict(OWNER='VFX_MATERIAL_ROLE_CONSUMER_REVIEW',status='PASS' if all(checks.values()) else 'FAIL',
        REASON_CODE='INDEPENDENT_NORMAL_AND_FLOW_BINDING_CONTROLS',INPUT_STATE=dict(primary=str(primary),control=str(control)),
        EXPECTED='numeric normal equals texture-normal;flat/flow change pixels;unchanged source restores',
        ACTUAL=dict(checks=checks,metrics=metrics),ACTION_TAKEN='retain all captures;no threshold adjustment or asset tuning',
        artistic_verdict='NOT_APPLICABLE_DIAGNOSTIC',performance='NOT_MEASURED')
    output=primary/'role_comparison.json';need(not output.exists(),'ROLE_REVIEW_OUTPUT_EXISTS');output.write_bytes(encode(result))
    return result


def package(root,phase_curve=False):
    source=fixture()['program'];material=source['scene']['materials']['body']
    material['sprite'].update(filter='linear_cell_clamp',resource=dict(path='texture.png',sha256=sha(b'fixture'),
        color_space='srgb',alpha_mode='straight'))
    if phase_curve:source['phases'][0]['visibility']=[[0,0],[1,1]]
    blobs={'program.json':encode(source),'recipe.json':encode(source['scene']),
        'native_report.json':encode(dict(native_compiler_sha256='a'*64,bindings=[dict(layer='body',start=0,span=3)])),
        'texture.png':b'fixture','particles.svxf':b'SVXPART2'+struct.pack('<3I',12,18,50),
        'base.svxm':b'SVXMESH2'+struct.pack('<4I',2,12,18,8)}
    row=dict(layer='body',material='body',particles=3,packet_kind='PARTICLE_BIRTHS',files={
        'particles.svxf':dict(path='particles.svxf',sha256=sha(blobs['particles.svxf'])),
        'base.svxm':dict(path='base.svxm',sha256=sha(blobs['base.svxm']))})
    blobs['derived_batches.json']=encode(dict(generator='solum.pcg32-plane-sprite/v1',batches=[row]))
    for name,raw in blobs.items():(root/name).write_bytes(raw)
    (root/'manifest.json').write_bytes(encode(dict(schema='solum.vfx.semantic-cook/v1',files={k:sha(v) for k,v in blobs.items()})))
    return blobs


class FreshAssetTests(unittest.TestCase):
    def test_same_pixels_in_color_and_data_slots_are_not_coalesced(self):
        from test_vfx_material_program import construction_fixture
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);prepared=root/'prepared';prepared.mkdir();blobs=package(prepared)
            recipe=json.loads(blobs['recipe.json']);m=recipe['materials']['body']
            m.pop('emission',None);m.pop('roughness',None);m['surface_model']='unlit'
            graph=construction_fixture();graph['nodes'] += [
                dict(id='data',function='Sample',params=dict(resource='mask',color_space='LINEAR_DATA',filter='LINEAR',wrap='CLAMP'),inputs={'uv':{'node':'uv'}}),
                dict(id='masked',function='Multiply',params={},inputs={'a':{'node':'opacity'},'b':{'node':'data','channels':'r'}})]
            graph['outputs']['opacity']={'node':'masked'}
            graph['nodes'][2]['params'].update(filter='LINEAR',wrap='CLAMP')
            m['authored_functions']=graph
            data=copy.deepcopy(m['sprite']['resource']);data['color_space']='linear'
            m['material_inputs']={'mask':dict(color_space='LINEAR_DATA',resource=data)}
            blobs['recipe.json']=encode(recipe);(prepared/'recipe.json').write_bytes(blobs['recipe.json'])
            (prepared/'manifest.json').write_bytes(encode(dict(schema='solum.vfx.semantic-cook/v1',files={k:sha(v) for k,v in blobs.items()})))
            with patch('vfx_fresh_asset.commands',side_effect=FreshAssetError('STOP_BEFORE_JAVA')) as call:
                with self.assertRaisesRegex(FreshAssetError,'STOP_BEFORE_JAVA'):
                    assemble(prepared,root/'out',native_library='unused',native_sha256='a'*64)
                ops=call.call_args.args[1]
                self.assertEqual(len(ops),2);self.assertEqual({r['data'] for r in ops},{True,False})
                self.assertEqual(len({r['alias'] for r in ops}),2)
                self.assertEqual(ops[0]['path'],ops[1]['path'])
            self.assertFalse((root/'out').exists())

    def test_multiple_graph_inputs_resolve_roles_and_exact_slot_set(self):
        from test_vfx_material_program import construction_fixture
        from vfx_material_program import construction_graph,MaterialProgramError
        graph=construction_fixture()
        graph['nodes'] += [dict(id='mask',function='Sample',params=dict(resource='density',color_space='LINEAR_DATA'),inputs={'uv':{'node':'uv'}}),
            dict(id='masked',function='Multiply',params={},inputs={'a':{'node':'opacity'},'b':{'node':'mask','channels':'r'}})]
        graph['outputs']['opacity']={'node':'masked'}
        inputs={'density':{'color_space':'LINEAR_DATA'}};before=copy.deepcopy(graph)
        bound=construction_graph(graph,{'layer_texture':'texture.color','density':'texture.mask'},inputs=inputs)
        compiled=compile_program(bound)
        self.assertEqual({x['resource']:x['color_space'] for x in compiled['textures']},
            {'texture.color':'SRGB_COLOR','texture.mask':'LINEAR_DATA'})
        self.assertEqual(graph,before)
        for roles,ids in [({},'primary'),({'density':{'color_space':'SRGB_COLOR'}},'primary'),
                          (inputs,{'layer_texture':'primary'}),(dict(inputs,unused={'color_space':'LINEAR_DATA'}),'primary')]:
            with self.subTest(roles=roles),self.assertRaises(MaterialProgramError):construction_graph(graph,ids,inputs=roles)

    def test_authored_graph_resolves_symbolic_texture_without_mutating_source(self):
        from test_vfx_material_program import construction_fixture as graph_fixture
        graph=graph_fixture();graph['nodes'][2]['params'].update(resource='layer_texture',color_space='SRGB_COLOR')
        material=dict(surface_model='unlit',authored_functions=graph,sprite=dict(
            fixed_uv=dict(rect=[0,0,1,1],row_origin='top'),over_life={},blend='alpha'))
        before=copy.deepcopy(material);resolved=sprite_program(material,'texture.registered')
        self.assertEqual(resolved['nodes'][2]['params']['resource'],'texture.registered')
        self.assertEqual(material,before)
        compiled=compile_program(resolved)
        self.assertIn('gameTime',compiled['required_inputs'])
        self.assertIn('particleColor',compiled['required_inputs'])
        self.assertEqual(compiled['textures'][0]['resource'],'texture.registered')
        for bad in [dict(material,emission=1),dict(material,surface_model='lit')]:
            with self.assertRaises(FreshAssetError):sprite_program(bad,'texture.registered')

    def test_authored_graph_missing_slots_and_unbound_particle_inputs_reject(self):
        from test_vfx_material_program import construction_fixture as graph_fixture
        from vfx_material_program import construction_graph,MaterialProgramError
        graph=graph_fixture();graph['nodes'][2]['params'].update(resource='layer_texture',color_space='SRGB_COLOR')
        for resource,color_space in [('file:///secret','SRGB_COLOR'),('layer_texture','LINEAR_DATA')]:
            bad=copy.deepcopy(graph);bad['nodes'][2]['params'].update(resource=resource,color_space=color_space)
            with self.assertRaises(MaterialProgramError):construction_graph(bad)
        for function,params in [('ParticleAge',{}),('ParticleNormalizedAge',{}),('DynamicParameter',{'default':[0,0,0,0]})]:
            bad=copy.deepcopy(graph);bad['nodes'].append(dict(id='unbound',function=function,params=params,inputs={}))
            bad['outputs']['opacity']=dict(node='unbound',**({'channels':'a'} if function=='DynamicParameter' else {}))
            with self.subTest(function=function),self.assertRaises(MaterialProgramError):construction_graph(bad)
        bad=copy.deepcopy(graph);bad['outputs']['opacity']=dict(node='image',channels='a')
        with self.assertRaisesRegex(MaterialProgramError,'CONSTRUCTION_PARTICLE_OPACITY_REQUIRED'):construction_graph(bad)
        bad=copy.deepcopy(graph);bad['nodes'][3]['function']='Color';bad['nodes'][3]['params']={'value':[1,1,1]}
        with self.assertRaises(MaterialProgramError):construction_graph(bad)

    def test_graph_sampler_wrap_is_admitted_by_existing_texture_owner(self):
        from test_vfx_material_program import construction_fixture
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);prepared=root/'prepared';prepared.mkdir();blobs=package(prepared)
            recipe=json.loads(blobs['recipe.json']);material=recipe['materials']['body']
            material.pop('emission',None);material.pop('roughness',None)
            graph=construction_fixture();graph['nodes'][2]['params'].update(filter='LINEAR',wrap='REPEAT')
            material['authored_functions']=graph;material['surface_model']='unlit'
            blobs['recipe.json']=encode(recipe)
            (prepared/'recipe.json').write_bytes(blobs['recipe.json'])
            (prepared/'manifest.json').write_bytes(encode(dict(schema='solum.vfx.semantic-cook/v1',files={k:sha(v) for k,v in blobs.items()})))
            with patch('vfx_fresh_asset.commands',side_effect=FreshAssetError('STOP_BEFORE_JAVA')) as call:
                with self.assertRaisesRegex(FreshAssetError,'STOP_BEFORE_JAVA'):
                    assemble(prepared,root/'out',native_library='unused',native_sha256='a'*64)
                self.assertEqual(call.call_args.args[1][0]['wrap'],'REPEAT')
            self.assertFalse((root/'out').exists())

    def test_authored_lit_graph_uses_same_resolver_without_surface_overrides(self):
        from vfx_material_program import construction_graph
        basic=dict(surface_model='lit',roughness=.7,emission=1,sprite=dict(
            fixed_uv=dict(rect=[0,0,1,1],row_origin='top'),blend='alpha'))
        graph=sprite_program(basic,'layer_texture')
        material=dict(surface_model='lit',sprite=basic['sprite'],authored_functions=graph)
        compiled=compile_program(sprite_program(material,'texture.bound'))
        self.assertEqual(compiled['shading'],'lit')
        self.assertEqual(compiled['textures'][0]['resource'],'texture.bound')
        self.assertEqual(construction_graph(graph),graph)

    def test_lit_sprite_reuses_surface_graph_and_keeps_albedo_emission_separate(self):
        material=dict(surface_model='lit',roughness=.8,emission=0,sprite=dict(
            fixed_uv=dict(rect=[0,0,1,1],row_origin='top'),blend='alpha',filter='linear_cell_clamp'))
        before=copy.deepcopy(material);document=sprite_program(material,'texture.test')
        self.assertEqual(document['outputs']['base_color'],dict(node='tint'))
        self.assertEqual(document['outputs']['emissive'],dict(node='radiance'))
        self.assertEqual(document['nodes'][4]['params']['default'],0)
        compiled=compile_program(document)
        self.assertEqual(compiled['shading'],'lit');self.assertEqual(material,before)
        for bad in [dict(material,roughness=-1),dict(material,roughness=True),
                    dict(material,sprite=dict(material['sprite'],blend='additive'))]:
            with self.assertRaises(FreshAssetError):sprite_program(bad,'texture.test')
    def test_explicit_linear_sampler_and_emission_reuse_canonical_material_compiler(self):
        material=dict(surface_model='unlit',emission=2.5,sprite=dict(
            fixed_uv=dict(rect=[0,0,1,1],row_origin='top'),blend='alpha',filter='linear_cell_clamp',over_life={}))
        before=copy.deepcopy(material);document=sprite_program(material,'texture.test')
        self.assertEqual(document['nodes'][1]['params']['filter'],'LINEAR')
        self.assertEqual(document['nodes'][1]['params']['wrap'],'CLAMP')
        self.assertEqual(document['nodes'][4]['params']['default'],2.5)
        self.assertEqual(document['blend'],'transparent')
        compiled=compile_program(document);self.assertIn('filament_source',compiled)
        self.assertEqual(material,before)

    def test_unknown_material_feature_is_not_silently_dropped(self):
        base=dict(surface_model='unlit',emission=1,sprite=dict(fixed_uv=dict(rect=[0,0,1,1],row_origin='top')))
        for field,value in [('atlas',{}),('uv_warp',{}),('filter','guess')]:
            value_material=copy.deepcopy(base);value_material['sprite'][field]=value
            with self.subTest(field=field),self.assertRaises(FreshAssetError):sprite_program(value_material,'texture.test')

    def test_snapshot_hash_and_symlink_guard(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);blobs=package(root)
            loaded,_=snapshot(root);self.assertEqual(loaded,blobs)
            (root/'texture.png').write_bytes(b'changed')
            with self.assertRaises(FreshAssetError):snapshot(root)
            (root/'texture.png').unlink();(root/'texture.png').symlink_to(root/'program.json')
            with self.assertRaises(ValueError):snapshot(root)
    def test_empty_transport_lock_is_verified_but_not_imported_as_payload(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);blobs=package(root)
            name='.vfx-image-cook.lock';(root/name).write_bytes(b'')
            manifest=json.loads((root/'manifest.json').read_text());manifest['files'][name]=sha(b'')
            (root/'manifest.json').write_bytes(encode(manifest))
            loaded,_=snapshot(root);self.assertEqual(loaded,blobs)
            (root/name).write_bytes(b'not a lock')
            with self.assertRaises(FreshAssetError):snapshot(root)

    def test_phase_gap_is_found_before_any_shader_or_java_work(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);prepared=root/'prepared';prepared.mkdir();package(prepared,phase_curve=True)
            with patch('vfx_fresh_asset.commands') as call,patch('vfx_fresh_asset.build_program') as shader:
                with self.assertRaisesRegex(FreshAssetError,'FRESH_PHASE_CURVES_NOT_CONNECTED'):
                    assemble(prepared,root/'out',native_library='unused',native_sha256='a'*64)
                call.assert_not_called();shader.assert_not_called()
            self.assertFalse((root/'out').exists())

    def test_failed_owner_never_publishes_and_existing_output_is_untouched(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);prepared=root/'prepared';prepared.mkdir();package(prepared)
            with patch('vfx_fresh_asset.commands',side_effect=FreshAssetError('TEST_OWNER_FAILURE')):
                with self.assertRaisesRegex(FreshAssetError,'TEST_OWNER_FAILURE'):
                    assemble(prepared,root/'out',native_library='unused',native_sha256='a'*64)
            self.assertFalse((root/'out').exists())
            (root/'out').mkdir();marker=root/'out/keep';marker.write_text('user')
            with self.assertRaisesRegex(FreshAssetError,'OUTPUT_EXISTS'):
                assemble(prepared,root/'out',native_library='unused',native_sha256='a'*64)
            self.assertEqual(marker.read_text(),'user')

    def test_native_library_cannot_be_selected_by_untrusted_command_and_needs_pin(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);library=root/'libsolum-vfx-facing.so';library.write_bytes(b'not a library')
            with self.assertRaisesRegex(ValueError,'NATIVE_LIBRARY_IDENTITY'):
                run(root,{},native_library=library,native_sha256='0'*64)
            with self.assertRaisesRegex(ValueError,'NATIVE_LIBRARY_PIN_REQUIRED'):
                run(root,{},native_library=library)


if __name__=='__main__':
    import sys
    if len(sys.argv)==3 and sys.argv[1]=='--prepare-role-fixtures':
        print(json.dumps(prepare_role_fixtures(sys.argv[2])));raise SystemExit(0)
    if len(sys.argv)==4 and sys.argv[1]=='--review-role-captures':
        result=review_role_captures(sys.argv[2],sys.argv[3]);print(json.dumps(result))
        raise SystemExit(0 if result['status']=='PASS' else 1)
    suite=unittest.TestSuite(unittest.defaultTestLoader.loadTestsFromNames([
        '__main__.FreshAssetTests','test_vfx_design_intent']))
    raise SystemExit(0 if unittest.TextTestRunner().run(suite).wasSuccessful() else 1)
