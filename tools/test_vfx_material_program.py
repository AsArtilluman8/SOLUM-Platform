import copy
import unittest
import tempfile
from pathlib import Path

from vfx_material_program import compile_program, binding_document, MaterialProgramError, directional_warp_nodes, height_warp_nodes


def fixture():
    return {
        'schema': 'solum.vfx.material-functions/v1', 'id': 'flow',
        'blend': 'transparent', 'color_contract': 'EXPOSURE_RELATIVE',
        'nodes': [
            {'id': 'uv', 'function': 'UV', 'params': {}, 'inputs': {}},
            {'id': 'pan', 'function': 'Pan', 'params': {'speed': [.2, -.1]},
             'inputs': {'uv': {'node': 'uv'}}},
            {'id': 'image', 'function': 'Sample',
             'params': {'resource': 'noise.abc', 'color_space': 'LINEAR_DATA'},
             'inputs': {'uv': {'node': 'pan'}}},
            {'id': 'particle', 'function': 'ParticleColor', 'params': {}, 'inputs': {}},
            {'id': 'tint', 'function': 'Multiply', 'params': {},
             'inputs': {'a': {'node': 'image', 'channels': 'rgb'},
                        'b': {'node': 'particle', 'channels': 'rgb'}}},
            {'id': 'gain', 'function': 'Parameter', 'params': {'name': 'Intensity', 'default': 2.0},
             'inputs': {}},
            {'id': 'color', 'function': 'Multiply', 'params': {},
             'inputs': {'a': {'node': 'tint'}, 'b': {'node': 'gain'}}},
        ],
        'outputs': {'color': {'node': 'color'}, 'opacity': {'node': 'image', 'channels': 'a'}},
    }


def surface_fixture():
    values={'base_color':('Color',[.2,.3,.4]),'emissive':('Color',[.1,.2,.3]),
        'opacity':('Scalar',1),'roughness':('Scalar',.7),'metallic':('Scalar',.2),'specular':('Scalar',.4)}
    return dict(schema='solum.vfx.material-functions/v2',id='surface',shading='lit',blend='opaque',
        color_contract='LINEAR_SURFACE_EMISSION_RELATIVE',
        nodes=[dict(id=k,function=op,params={'value':value},inputs={}) for k,(op,value) in values.items()],
        outputs={k:{'node':k} for k in values})

def construction_fixture():
    graph=fixture()
    graph['nodes'][2]['params'].update(resource='layer_texture',color_space='SRGB_COLOR')
    graph['nodes'].append(dict(id='opacity',function='Multiply',params={},inputs={
        'a':dict(node='image',channels='a'),'b':dict(node='particle',channels='a')}))
    graph['outputs']['opacity']=dict(node='opacity')
    return graph

class MaterialProgramTests(unittest.TestCase):
    def test_height_warp_uses_source_difference_and_existing_gpu_kernel(self):
        for mode in ('slope','distance_to_top'):
            doc=fixture()
            nodes,uv=height_warp_nodes('height',{'node':'uv'},'height.verified',.4,.1,mode)
            doc['nodes'][2]['inputs']['uv']=uv;doc['nodes']+=nodes
            compiled=compile_program(doc)
            self.assertIn('fract(',compiled['filament_source'])
            samples=[n for n in nodes if n['function']=='Sample']
            self.assertEqual(len(samples),4 if mode=='slope' else 5)
            self.assertTrue(all(n['params']['wrap']=='REPEAT' and n['params']['filter']=='LINEAR' for n in samples))
            self.assertFalse(any(n['function']=='Divide' for n in nodes))
            self.assertEqual({t['resource'] for t in compiled['textures']},{'noise.abc','height.verified'})
            self.assertLessEqual(len(doc['nodes']),64)

    def test_height_warp_controls_fail_before_any_artifact(self):
        for amount,epsilon,mode in ((True,.1,'slope'),(.2,0,'slope'),(1.1,.1,'slope'),(.2,.3,'slope'),(.2,.1,'unknown')):
            with self.subTest(amount=amount,epsilon=epsilon,mode=mode),self.assertRaises(MaterialProgramError):
                height_warp_nodes('height',{'node':'uv'},'height.verified',amount,epsilon,mode)

    def test_directional_warp_is_typed_gpu_math_with_verified_sampler_contract(self):
        doc=fixture()
        expansion,uv,coverage=directional_warp_nodes('warp',{'node':'uv'},'warp.verified',90,.4)
        doc['nodes'][2]['inputs']['uv']=uv
        doc['nodes'][2]['params'].update(filter='NEAREST',wrap='CLAMP')
        doc['nodes']+=expansion
        doc['outputs']['opacity']=coverage
        program=compile_program(doc)
        self.assertEqual(len(program['textures']),2)
        textures={t['resource']:t for t in program['textures']}
        self.assertEqual(textures['warp.verified']['filter'],'NEAREST')
        self.assertEqual(textures['warp.verified']['wrap'],'REPEAT')
        self.assertEqual(textures['noise.abc']['wrap'],'CLAMP')
        self.assertIn('step(',program['filament_source'])
        self.assertIn('vec2(',program['filament_source'])
        binding=binding_document(program,b'host-admission-not-filamat')
        self.assertTrue(binding.startswith('solum.vfx.authored-material-binding/v6\n'))
        self.assertIn('shading\tunlit\n',binding)
        self.assertIn('.filter\tNEAREST\n',binding)

    def test_sampler_contract_rejects_unknown_modes_and_conflicting_reuse(self):
        for key,value in [('filter','ANISOTROPIC_UNBOUND'),('wrap','MAGIC')]:
            doc=fixture();doc['nodes'][2]['params'][key]=value
            with self.subTest(key=key),self.assertRaises(MaterialProgramError):compile_program(doc)
        doc=fixture();other=copy.deepcopy(doc['nodes'][2]);other['id']='other'
        other['params']['filter']='NEAREST';doc['nodes'].append(other)
        with self.assertRaisesRegex(MaterialProgramError,'SAMPLER_RESOURCE_CONFLICT'):compile_program(doc)

    def test_explicit_trilinear_is_preserved_without_changing_linear_default(self):
        doc=fixture();doc['nodes'][2]['params']['filter']='TRILINEAR'
        trilinear=compile_program(doc)
        self.assertIn('texture.0.filter\tTRILINEAR\n',binding_document(trilinear,b'host-only'))
        doc['nodes'][2]['params']['filter']='LINEAR'
        linear=compile_program(doc)
        self.assertEqual(trilinear['filament_source'],linear['filament_source'])
        self.assertIn('texture.0.filter\tLINEAR\n',binding_document(linear,b'host-only'))

    def test_trilinear_atlas_requires_an_explicit_gutter_contract(self):
        doc=fixture();doc['nodes'][2]=dict(id='image',function='Flipbook',params=dict(
            resource='atlas.verified',color_space='LINEAR_DATA',columns=4,rows=4,filter='TRILINEAR'),inputs={})
        with self.assertRaisesRegex(MaterialProgramError,'ATLAS_MIP_LAYOUT_UNSUPPORTED'):compile_program(doc)

    def test_warp_inputs_and_vector_widths_fail_closed(self):
        for angle,strength in [(float('nan'),.2),(181,.2),(0,2),(True,.2)]:
            with self.subTest(angle=angle,strength=strength),self.assertRaises(MaterialProgramError):
                directional_warp_nodes('warp',{'node':'uv'},'map',angle,strength)
        for value in ([1],[1,2,3],[True,0],[0,float('nan')]):
            doc=fixture();doc['nodes'].append(dict(id='bad',function='Vector2',params={'value':value},inputs={}))
            with self.subTest(value=value),self.assertRaises(MaterialProgramError):compile_program(doc)

    def test_sampler_v6_roundtrip_and_wrap_mismatch_do_not_mutate_document(self):
        from vfx_studio_examples import commands
        from vfx_author import run
        from PIL import Image
        doc=fixture()
        # This exercises native-program descriptor admission/persistence; fake
        # shader bytes are NOT GPU or Filamat compatibility evidence.
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);Image.new('RGBA',(4,4),(50,100,150,255)).save(root/'image.png')
            texture=dict(op='resource.texture',path='image.png',alias='image',data=True)
            rid=commands(root,[texture])[0]['resource_id']
            doc['nodes'][2]['params'].update(resource=rid,filter='NEAREST',wrap='CLAMP')
            text=binding_document(compile_program(doc),b'host-admission-not-filamat')
            (root/'material.svfxmat').write_text(text)
            rows=commands(root,[texture,dict(op='resource.material',path='material.svfxmat',alias='material'),
                dict(op='resources.save',path='resources.svfxpack',provenance='Sampler v6 host descriptor test'),
                dict(op='create',archetype='SMOKE'),dict(op='inspect')])
            layer=rows[-1]['layers'][0]['id']
            rows=commands(root,[dict(op='pack.open',path='resources.svfxpack'),dict(op='create',archetype='SMOKE'),
                dict(op='export'),dict(op='material.program',id=layer,resource=rows[1]['resource_id']),dict(op='export'),
                dict(op='undo'),dict(op='export'),dict(op='redo'),dict(op='export'),dict(op='save',path='effect.svfx')])
            self.assertEqual(rows[2]['document'],rows[6]['document'])
            self.assertEqual(rows[4]['document'],rows[8]['document'])
            reopened=commands(root,[dict(op='pack.open',path='resources.svfxpack'),dict(op='load',path='effect.svfx'),dict(op='export')])[-1]
            self.assertEqual(rows[4]['document'],reopened['document'])
            for old,new in [('.filter\tNEAREST','.filter\tBAD'),('.wrap\tCLAMP','.wrap\tBAD')]:
                (root/'bad.svfxmat').write_text(text.replace(old,new))
                with self.subTest(bad=new),self.assertRaises(ValueError):commands(root,[dict(op='resource.material',path='bad.svfxmat',alias='bad')])
            (root/'repeat.svfxmat').write_text(text.replace('.wrap\tCLAMP','.wrap\tREPEAT'))
            # Resource creation can precede texture availability; assignment
            # must reject an incompatible wrap instead of silently changing it.
            items=run(root,dict(schema='solum.vfx.commands/v1',commands=[
                dict(op='pack.open',path='resources.svfxpack'),dict(op='load',path='effect.svfx'),dict(op='export'),
                dict(op='resource.material',path='repeat.svfxmat',alias='repeat'),
                dict(op='material.program',id=layer,resource='@repeat'),dict(op='export')]))['results']
            self.assertEqual(items[4]['status'],'REJECTED',items)
            self.assertEqual(items[2]['document'],items[5]['document'])

    def test_lit_surface_uses_existing_pbr_kernel_with_separate_color_emission(self):
        doc=surface_fixture();program=compile_program(doc);shader=program['filament_source']
        self.assertEqual(program['shading'],'lit')
        self.assertIn('shadingModel : lit',shader)
        for field in ('material.emissive','material.roughness','material.metallic','material.reflectance'):
            self.assertIn(field,shader)
        self.assertNotIn('getExposure()',shader)
        encoded=binding_document(program,b'host-only-not-filamat')
        self.assertTrue(encoded.startswith('solum.vfx.authored-material-binding/v5\n'))
        self.assertIn('shading\tlit\n',encoded)
        self.assertIn('particle.dynamic\tNONE\n',encoded)

    def test_lit_contract_does_not_relax_legacy_or_accept_unbound_outputs(self):
        for key,value in (('shading','unlit'),('blend','add'),('color_contract','EXPOSURE_RELATIVE')):
            doc=surface_fixture();doc[key]=value
            with self.subTest(key=key),self.assertRaises(MaterialProgramError):compile_program(doc)
        doc=surface_fixture();doc['outputs']['refraction']={'node':'opacity'}
        with self.assertRaises(MaterialProgramError):compile_program(doc)
        doc=fixture();doc['shading']='lit'
        with self.assertRaises(MaterialProgramError):compile_program(doc)

    def test_lit_program_save_undo_reopen_preserves_depth_and_lighting(self):
        from vfx_studio_examples import commands
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);(root/'surface.svfxmat').write_text(binding_document(compile_program(surface_fixture()),b'host-only-not-filamat'))
            rows=commands(root,[dict(op='resource.material',path='surface.svfxmat',alias='surface'),
                dict(op='resources.save',path='resources.svfxpack',provenance='Lit cold schema proof'),
                dict(op='pack.open',path='resources.svfxpack'),dict(op='create',archetype='SMOKE'),dict(op='inspect')])
            layer=rows[-1]['layers'][0]['id']
            rows=commands(root,[dict(op='pack.open',path='resources.svfxpack'),dict(op='create',archetype='SMOKE'),
                dict(op='export'),dict(op='material.program',id=layer,resource=rows[0]['resource_id']),dict(op='export'),
                dict(op='undo'),dict(op='export'),dict(op='redo'),dict(op='export'),dict(op='save',path='effect.svfx')])
            data=dict(line.split('\t',1) for line in rows[4]['document'].splitlines()[1:])
            self.assertEqual(data['layer.0.material.lighting'],'SCENE_LIT')
            self.assertEqual(data['layer.0.material.blend'],'OPAQUE')
            self.assertEqual(data['layer.0.material.depth'],'TEST_AND_WRITE')
            self.assertEqual(rows[2]['document'],rows[6]['document']);self.assertEqual(rows[4]['document'],rows[8]['document'])
            reopened=commands(root,[dict(op='pack.open',path='resources.svfxpack'),dict(op='load',path='effect.svfx'),dict(op='export')])[-1]
            self.assertEqual(rows[4]['document'],reopened['document'])
            # Cold tuple admission must not become a blanket depth bypass.
            from vfx_author import run
            original=rows[4]['document']
            for key,value in [('lighting','UNLIT'),('blend','ALPHA'),('depth','TEST_NO_WRITE')]:
                with self.subTest(mismatched=key):
                    changed=original.replace('layer.0.material.'+key+'\t'+data['layer.0.material.'+key],
                        'layer.0.material.'+key+'\t'+value)
                    self.assertNotEqual(original,changed)
                    (root/'mismatched.svfx').write_text(changed)
                    rejected=run(root,dict(schema='solum.vfx.commands/v1',commands=[
                        dict(op='pack.open',path='resources.svfxpack'),dict(op='load',path='effect.svfx'),
                        dict(op='export'),dict(op='load',path='mismatched.svfx'),dict(op='export')]))['results']
                    self.assertEqual(rejected[3]['status'],'REJECTED',rejected)
                    self.assertEqual(rejected[2]['document'],rejected[4]['document'])
            # The same authored ID without its verified pack must fail closed.
            missing=run(root,dict(schema='solum.vfx.commands/v1',commands=[
                dict(op='create',archetype='SMOKE'),dict(op='export'),
                dict(op='load',path='effect.svfx'),dict(op='export')]))['results']
            self.assertEqual(missing[2]['status'],'REJECTED',missing)
            self.assertEqual(missing[1]['document'],missing[3]['document'])
            legacy=rows[2]['document'].replace('layer.0.material.depth\tTEST_NO_WRITE',
                'layer.0.material.depth\tTEST_AND_WRITE')
            self.assertNotEqual(legacy,rows[2]['document'])
            (root/'legacy_write.svfx').write_text(legacy)
            rejected=run(root,dict(schema='solum.vfx.commands/v1',commands=[
                dict(op='create',archetype='SMOKE'),dict(op='export'),
                dict(op='load',path='legacy_write.svfx'),dict(op='export')]))['results']
            self.assertEqual(rejected[2]['status'],'REJECTED',rejected)
            self.assertEqual(rejected[1]['document'],rejected[3]['document'])

    def test_dynamic_parameter_is_per_particle_with_explicit_default_and_layout(self):
        doc=fixture();doc['nodes'].append(dict(id='custom',function='DynamicParameter',
            params={'default':[.15,.35,.65,.9]},inputs={}))
        doc['outputs']['color']={'node':'custom','channels':'rgb'}
        doc['outputs']['opacity']={'node':'custom','channels':'a'}
        try:program=compile_program(doc)
        except MaterialProgramError as error:self.fail('Particle parameter unavailable: '+str(error))
        self.assertIn('dynamic0',program['required_inputs'])
        self.assertEqual(program['kernel']['dynamic_inputs']['custom']['default'],dict(r=.15,g=.35,b=.65,a=.9))
        binding=binding_document(program,b'host-admission-not-filamat')
        self.assertTrue(binding.startswith('solum.vfx.authored-material-binding/v4\n'))
        self.assertIn('particle.dynamic\tINDEXED_DYNAMIC0_CUSTOM2_V1\n',binding)
        self.assertIn('particle.clock\tNONE\n',binding)

    def test_dynamic_binding_roundtrips_zero_values_and_module_enable(self):
        from vfx_studio_examples import commands
        doc=dict(schema='solum.vfx.material-functions/v1',id='custom',blend='transparent',
            color_contract='EXPOSURE_RELATIVE',nodes=[dict(id='data',function='DynamicParameter',
                params={'default':[1,.3,.1,1]},inputs={})],
            outputs=dict(color={'node':'data','channels':'rgb'},opacity={'node':'data','channels':'a'}))
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);binding=binding_document(compile_program(doc),b'host-admission-not-filamat')
            (root/'dynamic.svfxmat').write_text(binding)
            rows=commands(root,[dict(op='resource.material',path='dynamic.svfxmat',alias='dynamic'),
                dict(op='resources.save',path='dynamic.svfxpack',provenance='Host Dynamic0 contract'),
                dict(op='create',archetype='SMOKE'),dict(op='inspect')])
            layer=rows[-1]['layers'][0]['id'];identity=rows[0]['resource_id']
            rows=commands(root,[dict(op='pack.open',path='dynamic.svfxpack'),dict(op='create',archetype='SMOKE'),
                dict(op='material.program',id=layer,resource=identity),
                dict(op='module.add',id=layer,module_id='data',type='DYNAMIC_MATERIAL_0',x=0,y=0,z=0,value=0),
                dict(op='export'),dict(op='module.enabled',id=layer,module_id='data',enabled=False),
                dict(op='export'),dict(op='undo'),dict(op='export'),dict(op='redo'),dict(op='export'),
                dict(op='save',path='dynamic.svfx')])
            self.assertNotEqual(rows[4]['document'],rows[6]['document'])
            self.assertEqual(rows[4]['document'],rows[8]['document'])
            self.assertEqual(rows[6]['document'],rows[10]['document'])
            reopened=commands(root,[dict(op='pack.open',path='dynamic.svfxpack'),dict(op='load',path='dynamic.svfx'),dict(op='export')])[-1]
            self.assertEqual(rows[6]['document'],reopened['document'])
            (root/'bad.svfxmat').write_text(binding.replace('INDEXED_DYNAMIC0_CUSTOM2_V1','CUSTOM0_ZW'))
            with self.assertRaisesRegex(ValueError,'PARTICLE_DYNAMIC_CONTRACT'):
                commands(root,[dict(op='resource.material',path='bad.svfxmat',alias='bad')])

    def test_dynamic_parameter_default_must_be_four_finite_numbers(self):
        for default in ([1,2,3],[True,1,2,3],[1,2,3,float('nan')],None):
            doc=fixture();doc['nodes'].append(dict(id='custom',function='DynamicParameter',params={'default':default},inputs={}))
            with self.subTest(default=default),self.assertRaises(MaterialProgramError):
                compile_program(doc)

    def test_sampler_v6_keeps_lit_atlas_dynamic_and_age_features(self):
        from vfx_studio_examples import commands
        variants={}
        lit=surface_fixture();lit['nodes'] += [dict(id='uv',function='UV',params={},inputs={}),
            dict(id='image',function='Sample',params=dict(resource='texture.verified',color_space='LINEAR_DATA',filter='NEAREST'),inputs=dict(uv={'node':'uv'}))]
        lit['outputs']['base_color']={'node':'image','channels':'rgb'};variants['lit']=lit
        atlas=fixture();atlas['nodes'][2]=dict(id='image',function='Flipbook',params=dict(
            resource='texture.verified',color_space='LINEAR_DATA',filter='NEAREST',columns=2,rows=2),inputs={})
        variants['atlas']=atlas
        dynamic=fixture();dynamic['nodes'][2]['params']['filter']='NEAREST'
        dynamic['nodes'].append(dict(id='custom',function='DynamicParameter',params={'default':[1,2,3,4]},inputs={}))
        dynamic['outputs']['color']={'node':'custom','channels':'rgb'};variants['dynamic']=dynamic
        age=fixture();age['nodes'][2]['params']['filter']='NEAREST'
        age['nodes'].append(dict(id='age',function='ParticleNormalizedAge',params={},inputs={}))
        age['outputs']['opacity']={'node':'age'};variants['age']=age
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            for name,doc in variants.items():
                with self.subTest(name=name):
                    text=binding_document(compile_program(doc),b'host-descriptor-not-filamat')
                    self.assertTrue(text.startswith('solum.vfx.authored-material-binding/v6\n'))
                    (root/(name+'.svfxmat')).write_text(text)
                    commands(root,[dict(op='resource.material',path=name+'.svfxmat',alias=name)])
                    # Feature metadata cannot disagree with its color contract.
                    opposite='unlit' if name=='lit' else 'lit'
                    (root/'bad.svfxmat').write_text(text.replace('shading\t'+('lit' if name=='lit' else 'unlit'), 'shading\t'+opposite))
                    with self.assertRaisesRegex(ValueError,'SHADING'):
                        commands(root,[dict(op='resource.material',path='bad.svfxmat',alias='bad')])

    def test_flipbook_uses_particle_frames_and_preserves_particle_age(self):
        doc=fixture()
        doc['nodes'][2]=dict(id='image',function='Flipbook',params=dict(
            resource='noise.abc',color_space='LINEAR_DATA',columns=5,rows=5),inputs={})
        doc['nodes'].append(dict(id='age',function='ParticleNormalizedAge',params={},inputs={}))
        doc['outputs']['opacity']={'node':'age'}
        try:program=compile_program(doc)
        except MaterialProgramError as error:self.fail('Author flipbook unavailable: '+str(error))
        self.assertEqual(program['atlas'],dict(columns=5,rows=5))
        self.assertTrue({'particleSubUv0','particleSubUv1','particleSubUvBlend',
            'solumParticleNormalizedAge'}<=set(program['required_inputs']))
        binding=binding_document(program,b'host-admission-not-filamat')
        self.assertTrue(binding.startswith('solum.vfx.authored-material-binding/v3\n'))
        self.assertIn('atlas.columns\t5\n',binding)
        self.assertIn('particle.clock\tNORMALIZED_AGE_SECONDS_CUSTOM0_ZW\n',binding)

    def test_flipbook_assignment_roundtrips_grid_without_stale_static_uv(self):
        from vfx_studio_examples import commands
        doc=fixture();doc['nodes'][2]=dict(id='image',function='Flipbook',params=dict(
            resource='noise.abc',color_space='LINEAR_DATA',columns=5,rows=5),inputs={})
        with tempfile.TemporaryDirectory() as temp:
            from PIL import Image
            root=Path(temp);Image.new('RGBA',(13,11),(255,128,64,255)).save(root/'atlas.png')
            texture=dict(op='resource.texture',path='atlas.png',alias='atlas',data=True)
            resource=commands(root,[texture])[0]['resource_id']
            doc['nodes'][2]['params']['resource']=resource
            binding=binding_document(compile_program(doc),b'host-admission-not-filamat')
            (root/'flip.svfxmat').write_text(binding)
            ops=[texture,dict(op='resource.material',path='flip.svfxmat',alias='flip'),
                dict(op='resources.save',path='flip.svfxpack',provenance='Host SubUV contract'),
                dict(op='create',archetype='SMOKE'),dict(op='inspect')]
            rows=commands(root,ops);layer=rows[-1]['layers'][0]['id']
            rows=commands(root,[dict(op='pack.open',path='flip.svfxpack'),dict(op='create',archetype='SMOKE'),
                dict(op='export'),dict(op='material.program',id=layer,resource=rows[1]['resource_id']),
                dict(op='export'),dict(op='undo'),dict(op='export'),dict(op='redo'),dict(op='export'),
                dict(op='save',path='flip.svfx')])
            saved=dict(line.split('\t',1) for line in rows[4]['document'].splitlines()[1:])
            self.assertEqual(tuple(saved['layer.0.material.'+key] for key in ('columns','rows','playback')),('5','5','ANIMATED'))
            self.assertEqual(rows[2]['document'],rows[6]['document'])
            self.assertEqual(rows[4]['document'],rows[8]['document'])
            reopened=commands(root,[dict(op='pack.open',path='flip.svfxpack'),dict(op='load',path='flip.svfx'),dict(op='export')])[-1]
            self.assertEqual(rows[4]['document'],reopened['document'])
            from vfx_author import run
            rejected=run(root,dict(schema='solum.vfx.commands/v1',commands=[
                dict(op='pack.open',path='flip.svfxpack'),dict(op='load',path='flip.svfx'),
                dict(op='layer.renderer',id=layer,renderer='MESH'),dict(op='export')]))['results']
            self.assertEqual(rejected[2]['status'],'REJECTED')
            self.assertEqual(rejected[3]['document'],rows[4]['document'])
            (root/'bad.svfxmat').write_text(binding.replace('atlas.columns\t5\n','atlas.columns\t0\n'))
            with self.assertRaisesRegex(ValueError,'PARTICLE_ATLAS_CONTRACT'):
                commands(root,[dict(op='resource.material',path='bad.svfxmat',alias='bad')])

    def test_flipbook_rejects_invalid_or_conflicting_grids(self):
        for grid in (0,17,True,2.5):
            doc=fixture();doc['nodes'][2]=dict(id='image',function='Flipbook',params=dict(
                resource='noise.abc',color_space='LINEAR_DATA',columns=grid,rows=5),inputs={})
            with self.subTest(grid=grid),self.assertRaisesRegex(MaterialProgramError,'FUNCTION_ATLAS_GRID_INVALID'):
                compile_program(doc)
        doc['nodes'][2]['params']['columns']=5
        doc['nodes'].append(dict(id='other',function='Flipbook',params=dict(
            resource='other.abc',color_space='LINEAR_DATA',columns=4,rows=4),inputs={}))
        with self.assertRaisesRegex(MaterialProgramError,'FUNCTION_ATLAS_GRID_CONFLICT'):
            compile_program(doc)

    def test_particle_clock_functions_are_not_presentation_uniforms(self):
        for function,required in [('ParticleAge','solumParticleAgeSeconds'),
                                  ('ParticleNormalizedAge','solumParticleNormalizedAge')]:
            with self.subTest(function=function):
                doc=fixture();doc['nodes'].append(dict(id='age',function=function,params={},inputs={}))
                doc['outputs']['opacity']={'node':'age'}
                try:program=compile_program(doc)
                except MaterialProgramError as error:self.fail('Particle input unavailable: '+str(error))
                self.assertIn(required,program['required_inputs'])
                self.assertIn('getCustom0()',program['filament_source'])
                binding=binding_document(program,b'host-contract-not-filamat')
                self.assertTrue(binding.startswith('solum.vfx.authored-material-binding/v2\n'))
                self.assertIn('particle.clock\tNORMALIZED_AGE_SECONDS_CUSTOM0_ZW\n',binding)

    def test_particle_clock_is_opt_in_and_legacy_binding_stays_v1(self):
        from ueassettool.material_kernel import compile_kernel,filament_source
        from ueassettool.errors import UEAssetError
        program=compile_program(fixture())
        self.assertTrue(binding_document(program,b'host').startswith('solum.vfx.authored-material-binding/v1\n'))
        plan=dict(schema='solum.material-execution-plan/v1',source_engine='5.1.1',
            nodes=[dict(object='age',**{'class':'MaterialExpressionSolumParticleAgeSeconds'},attributes={},inputs=[])],
            outputs=[dict(slot='Opacity',connected=True,expression={'object':'age'})])
        source_import=compile_kernel(plan)
        self.assertEqual(source_import['status'],'BLOCKED')
        self.assertTrue(any('AUTHORED_PARTICLE_INPUT_CONTRACT_REQUIRED' in str(b) for b in source_import['blockers']))
        doc=fixture();doc['nodes'].append(dict(id='age',function='ParticleAge',params={},inputs={}))
        doc['outputs']['opacity']={'node':'age'}
        program=compile_program(doc)
        with self.assertRaisesRegex(UEAssetError,'FILAMENT_INPUT_BINDING_UNSUPPORTED'):
            filament_source(program['kernel'],blend='transparent',two_sided=True)

    def test_particle_clock_binding_uses_existing_history_and_rejects_bad_contract(self):
        from vfx_studio_examples import commands
        doc=dict(schema='solum.vfx.material-functions/v1',id='age',blend='transparent',
            color_contract='EXPOSURE_RELATIVE',nodes=[
                dict(id='color',function='Color',params={'value':[1,.4,.1]},inputs={}),
                dict(id='age',function='ParticleNormalizedAge',params={},inputs={})],
            outputs=dict(color={'node':'color'},opacity={'node':'age'}))
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);binding=binding_document(compile_program(doc),b'host-admission-not-filamat')
            (root/'age.svfxmat').write_text(binding)
            rows=commands(root,[dict(op='resource.material',path='age.svfxmat',alias='age'),
                dict(op='resources.save',path='age.svfxpack',provenance='Host v2 binding contract'),
                dict(op='pack.open',path='age.svfxpack'),dict(op='create',archetype='SMOKE'),dict(op='inspect')])
            layer=rows[-1]['layers'][0]['id']
            ops=[dict(op='pack.open',path='age.svfxpack'),dict(op='create',archetype='SMOKE'),
                dict(op='export'),dict(op='material.program',id=layer,resource=rows[0]['resource_id']),dict(op='export'),
                dict(op='undo'),dict(op='export'),dict(op='redo'),dict(op='export'),dict(op='save',path='age.svfx')]
            result=commands(root,ops)
            self.assertEqual(result[2]['document'],result[6]['document'])
            self.assertEqual(result[4]['document'],result[8]['document'])
            reopened=commands(root,[dict(op='pack.open',path='age.svfxpack'),dict(op='load',path='age.svfx'),dict(op='export')])[-1]
            self.assertEqual(result[4]['document'],reopened['document'])
            (root/'bad.svfxmat').write_text(binding.replace('NORMALIZED_AGE_SECONDS_CUSTOM0_ZW','PRESENTATION_TIME'))
            with self.assertRaisesRegex(ValueError,'PARTICLE_CLOCK_CONTRACT'):
                commands(root,[dict(op='resource.material',path='bad.svfxmat',alias='bad')])

    def test_compiles_functions_using_existing_kernel_with_honest_origin(self):
        source = fixture()
        result = compile_program(source)
        self.assertEqual(result['kernel']['status'], 'LOWERED_HOST_ONLY')
        self.assertEqual(result['origin'], 'SOLUM_AUTHORED')
        self.assertEqual(result['math_profile'], 'UE_5_1_1_BUILTIN_EXPRESSIONS')
        self.assertEqual(result['required_inputs'], ['gameTime', 'particleColor', 'sourceUv0', 'validatedSamplers'])
        self.assertEqual(result['textures'][0]['resource'], 'noise.abc')
        self.assertEqual(result['parameters'][0]['name'], 'Intensity')
        self.assertIn('gameTime', result['filament_source'])
        self.assertNotIn('getExposure()', result['filament_source'])
        self.assertIn('clamp(', result['filament_source'])
        self.assertEqual(source, fixture())
        self.assertEqual(result, compile_program(copy.deepcopy(source)))

    def test_rejects_cycle_missing_dependency_unknown_input_and_nonfinite(self):
        for change in ('cycle', 'missing', 'operation', 'input', 'nan', 'exposure'):
            with self.subTest(change=change):
                doc = fixture()
                if change == 'cycle': doc['nodes'][0]['inputs'] = {'x': {'node': 'color'}}
                if change == 'missing': doc['outputs']['color']['node'] = 'absent'
                if change == 'operation': doc['nodes'][0]['function'] = 'DepthFade'
                if change == 'input': doc['nodes'][1]['inputs']['Age'] = {'node': 'uv'}
                if change == 'nan': doc['nodes'][1]['params']['speed'][0] = float('nan')
                if change == 'exposure': doc['color_contract'] = 'GUESS'
                with self.assertRaises(MaterialProgramError): compile_program(doc)

    def test_source_default_exposure_is_unchanged(self):
        from ueassettool.material_kernel import filament_source
        result = compile_program(fixture())
        self.assertIn('getExposure()', filament_source(result['kernel'], blend='transparent', two_sided=True))
        self.assertNotIn('getExposure()', result['filament_source'])

    def test_order_independent_lowering_and_distortion_composition(self):
        doc=fixture()
        doc['nodes'].extend([
            {'id':'offset','function':'Scalar','params':{'value':.07},'inputs':{}},
            {'id':'flow','function':'Multiply','params':{},'inputs':
                {'a':{'node':'image','channels':'rg'},'b':{'node':'offset'}}},
            {'id':'distort','function':'Add','params':{},'inputs':
                {'a':{'node':'uv'},'b':{'node':'flow'}}},
            {'id':'detail','function':'Sample','params':{'resource':'detail.abc','color_space':'SRGB_COLOR'},
                'inputs':{'uv':{'node':'distort'}}},
        ])
        doc['nodes'][4]['inputs']['a']={'node':'detail','channels':'rgb'}
        doc['nodes'].reverse()
        result=compile_program(doc)
        self.assertEqual(len(result['textures']),2)
        self.assertIn('sourceUv0', result['required_inputs'])

    def test_each_advertised_function_has_executable_lowering(self):
        from vfx_material_program import OPS
        tested={'UV','ParticleColor','Parameter','Pan','Sample','Multiply','Add','Divide','Subtract','Saturate','Scalar'}
        extras={
            'Fract': ({},{'value':{'node':'gain'}}),
            'Vector2': ({'value':[.2,.3]},{}),
            'Append': ({},{'a':{'node':'uv'},'b':{'node':'gain'}}),
            'Step': ({},{'edge':{'node':'gain'},'value':{'node':'gain'}}),
            'DynamicParameter': ({'default':[1,1,1,1]},{}),
            'Flipbook': ({'resource':'noise.abc','color_space':'LINEAR_DATA','columns':5,'rows':5},{}),
            'ParticleAge': ({},{}),
            'ParticleNormalizedAge': ({},{}),
            'Color': ({'value':[1,.5,.1]},{}),
            'Power': ({},{'a':{'node':'gain'},'b':{'node':'gain'}}),
            'Mix': ({},{'a':{'node':'tint'},'b':{'node':'tint'},'weight':{'node':'gain'}}),
            'Clamp': ({},{'value':{'node':'gain'},'min':{'node':'gain'},'max':{'node':'gain'}}),
            'OneMinus': ({},{'value':{'node':'gain'}}),
            'Abs': ({},{'value':{'node':'gain'}}),
        }
        for function,(params,inputs) in extras.items():
            with self.subTest(function=function):
                doc=fixture();doc['nodes'].append(dict(id='check',function=function,params=params,inputs=inputs))
                doc['outputs']['color']={'node':'check',**({'channels':'rgb'} if function in ('Flipbook','DynamicParameter') else {'channels':'r'} if function=='Vector2' else {})}
                compile_program(doc);tested.add(function)
        self.assertEqual(tested,set(OPS))

    def test_instance_override_reuses_program_and_changes_only_declared_uniform(self):
        program=compile_program(fixture());binary=b'host-only-contract'
        a=binding_document(program,binary)
        b=binding_document(program,binary,{'Intensity':4})
        aa=dict(line.split('\t',1) for line in a.splitlines()[1:])
        bb=dict(line.split('\t',1) for line in b.splitlines()[1:])
        self.assertEqual([key for key in aa if aa[key]!=bb[key]],['parameter.0.value'])
        self.assertEqual(bb['parameter.0.value'],'4.0')
        for override in ({'NotDeclared':3},{'Intensity':float('inf')},{'Intensity':True}):
            with self.assertRaises(MaterialProgramError):binding_document(program,binary,override)

    def test_derive_instance_needs_no_shader_compile_and_rejects_changed_binary(self):
        import hashlib
        import json
        from vfx_material_program import derive_instance
        with tempfile.TemporaryDirectory() as temporary:
            root=Path(temporary);compiled=root/'compiled';compiled.mkdir()
            source=fixture();program=compile_program(source);binary=b'host-only-not-native'
            (compiled/'functions.json').write_text(json.dumps(source))
            (compiled/'program.filamat').write_bytes(binary)
            (compiled/'program.mat').write_text(program['filament_source'])
            (compiled/'program.svfxmat').write_text(binding_document(program,binary))
            (compiled/'receipt.json').write_text(json.dumps(dict(schema='solum.vfx.material-build/v1',
                source_sha256=program['source_sha256'],binary_sha256=hashlib.sha256(binary).hexdigest(),
                binding_sha256=hashlib.sha256((compiled/'program.svfxmat').read_bytes()).hexdigest())))
            result=derive_instance(compiled,root/'variant',{'Intensity':3})
            self.assertFalse(result['shader_compiler_executed'])
            self.assertEqual((root/'variant/program.filamat').read_bytes(),binary)
            self.assertIn('parameter.0.value\t3.0\n',(root/'variant/program.svfxmat').read_text())
            (compiled/'program.filamat').write_bytes(b'changed')
            with self.assertRaisesRegex(MaterialProgramError,'COMPILED_BUNDLE_CHANGED'):
                derive_instance(compiled,root/'invalid',{'Intensity':4})
            self.assertFalse((root/'invalid').exists())

    def test_canonical_program_history_pack_save_reopen_and_missing_texture_reject(self):
        from vfx_studio_examples import commands
        from test_vfx_project_resources import png
        with tempfile.TemporaryDirectory() as temporary:
            root=Path(temporary);(root/'image.png').write_bytes(png())
            texture=dict(op='resource.texture',path='image.png',alias='flow.image',data=True)
            resource_id=commands(root,[texture])[0]['resource_id']
            source=fixture();source['nodes'][2]['params']['resource']=resource_id
            program=compile_program(source)
            # CPU contract fixture, NOT an executable/visual proof of these bytes.
            (root/'program.svfxmat').write_text(binding_document(program,b'host-admission-fixture'))
            material=dict(op='resource.material',path='program.svfxmat',alias='flow.material')
            ops=[texture,material,dict(op='resources.save',path='resources.svfxpack',provenance='host contract fixture'),
                dict(op='pack.open',path='resources.svfxpack'),dict(op='create',archetype='FIRE'),dict(op='export'),
                dict(op='material.program',id='fire_body',resource='@flow.material'),dict(op='export'),
                dict(op='undo'),dict(op='export'),dict(op='redo'),dict(op='export'),dict(op='save',path='effect.svfx')]
            rows=commands(root,ops)
            fields=dict(line.split('\t',1) for line in rows[7]['document'].splitlines()[1:] if '\t' in line)
            prefix=next(key[:-3] for key,value in fields.items() if key.startswith('layer.') and key.endswith('.id') and value=='fire_body')
            self.assertEqual(fields[prefix+'.material.columns'],'1')
            self.assertEqual(fields[prefix+'.material.rows'],'1')
            self.assertEqual(fields[prefix+'.material.playback'],'STATIC')
            self.assertNotEqual(rows[5]['document'],rows[7]['document'])
            self.assertEqual(rows[5]['document'],rows[9]['document'])
            self.assertEqual(rows[7]['document'],rows[11]['document'])
            reopened=commands(root,[dict(op='pack.open',path='resources.svfxpack'),
                dict(op='load',path='effect.svfx'),dict(op='export')])[-1]
            self.assertEqual(rows[7]['document'],reopened['document'])
            # Missing pack must not silently replace a function program with
            # the stock texture shader simply because a legacy texture exists.
            with self.assertRaises(ValueError):
                commands(root,[dict(op='load',path='effect.svfx')])
            source['nodes'][2]['params']['color_space']='SRGB_COLOR'
            (root/'wrong.svfxmat').write_text(binding_document(compile_program(source),b'host-admission-fixture'))
            with self.assertRaisesRegex(ValueError,'TEXTURE_MISSING_OR_INTERPRETATION'):
                commands(root,[texture,dict(op='resource.material',path='wrong.svfxmat',alias='bad'),
                    dict(op='resources.save',path='wrong.svfxpack',provenance='must reject')])
            self.assertFalse((root/'wrong.svfxpack').exists())
            (root/'image.png').write_bytes(b'changed')
            with self.assertRaises(ValueError):
                commands(root,[dict(op='pack.open',path='resources.svfxpack')])


if __name__ == '__main__': unittest.main()
