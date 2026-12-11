import copy,json,tempfile,unittest
from pathlib import Path
from vfx_design_intent import build,guided_schema
from vfx_semantic_plan import cook,PlanError
def fixture():
    return dict(duration_s=4,seed=17,assumptions=['scale is a design choice'],unknowns=['hidden depth'],layers=[
        dict(kind='particles',role='free author role',start_s=.5,end_s=2.5,position_m=[1,2,3],
            birth_window_s=[.1,.3],lifetime_s=1,count=3,size_m=.4,velocity_mps=[0,0,.2],
            resource=dict(kind='procedural_mask',color=[230,120,40],contours=[dict(points=[[.2,.2],[.8,.2],[.8,.8],[.2,.8]],feather=1)])),
        dict(kind='light',role='brief accent',start_s=.5,end_s=1.5,position_m=[1,2,3],color=[255,200,150],power=20)])
def make(value):return build(json.dumps(value),analysis_sha256='a'*64)
class DesignIntentTests(unittest.TestCase):
    def test_typed_material_input_jobs_are_distinct_from_primary_and_data_is_explicit(self):
        from test_vfx_material_program import construction_fixture
        raw=fixture();raw['layers']=raw['layers'][:1];layer=raw['layers'][0]
        graph=construction_fixture();graph['nodes'] += [
            dict(id='mask',function='Sample',params=dict(resource='mask',color_space='LINEAR_DATA'),inputs={'uv':{'node':'uv'}}),
            dict(id='masked',function='Multiply',params={},inputs={'a':{'node':'opacity'},'b':{'node':'mask','channels':'r'}})]
        graph['outputs']['opacity']={'node':'masked'}
        layer.update(material_functions=graph,material_inputs=dict(mask=dict(resource=copy.deepcopy(layer['resource']),color_space='LINEAR_DATA')))
        result=make(raw)['proposal'];jobs=result['resource_jobs']
        self.assertEqual(len(jobs),2);self.assertNotIn('slot',jobs[0]);self.assertEqual(jobs[1]['slot'],'mask')
        self.assertEqual(jobs[1]['color_space'],'LINEAR_DATA')
        self.assertEqual(result['program']['scene']['materials']['m0']['material_inputs'],{'mask':{'color_space':'LINEAR_DATA'}})
        bad=copy.deepcopy(raw);bad['layers'][0]['material_inputs']['mask']['resource']=None
        with self.assertRaises(PlanError):make(bad)
        bad=copy.deepcopy(raw);bad['layers'][0]['material_inputs']['mask']['color_space']='SRGB_COLOR'
        with self.assertRaises(PlanError):make(bad)

    def test_material_graph_is_source_authority_and_rejects_duplicate_surface_controls(self):
        from test_vfx_material_program import construction_fixture as graph_fixture
        raw=fixture();raw['layers']=raw['layers'][:1]
        graph=graph_fixture();graph['nodes'][2]['params'].update(resource='layer_texture',color_space='SRGB_COLOR')
        raw['layers'][0]['material_functions']=graph
        source=make(raw)['proposal']['program'];material=source['scene']['materials']['m0']
        self.assertEqual(material['authored_functions'],graph)
        self.assertNotIn('emission',material);self.assertNotIn('roughness',material)
        self.assertEqual(material['sprite']['blend'],'alpha')
        for field,value in [('emission',2),('roughness',.5),('surface_model','unlit'),('blend','alpha')]:
            bad=copy.deepcopy(raw);bad['layers'][0][field]=value
            with self.assertRaisesRegex(PlanError,'INTENT_GRAPH_OWNS_SURFACE_FIELDS'):make(bad)

    def test_path_authoring_is_explicit_and_preserves_finite_geometry_phase(self):
        raw=fixture();raw['layers']=raw['layers'][:1]
        old=raw['layers'][0];raw['layers']=[dict(role='beam',kind='sweep',start_s=0,end_s=2,
            path=dict(kind='polyline',points=[[0,0,0],[2,0,0]]),radius_m=.05,resolution=[16,8],resource=old['resource'])]
        source=make(raw)['proposal']['program'];node=source['layers'][0]['node']
        self.assertEqual(node['op'],'sweep');self.assertEqual(node['material'],'m0')
        self.assertEqual(node['animation']['visibility'][0],[0,0]);self.assertEqual(node['animation']['visibility'][-1],[1,0])
        self.assertNotIn('fade',source['scene']['materials']['m0']['sprite'])
        for changes in [dict(radius_m=-1),dict(resolution=[5000,8]),dict(count=2),
                        dict(path=dict(kind='polyline',points=[[0,0,0],[1,0,0]],radius=[1,1])),
                        dict(width_over_phase=[[0,1],[1,1]])]:
            bad=copy.deepcopy(raw);bad['layers'][0].update(changes)
            with self.assertRaises(PlanError):make(bad)
    def test_native_birth_velocity_and_lit_material_are_typed_optional_capabilities(self):
        raw=fixture();raw['layers']=raw['layers'][:1]
        raw['layers'][0].update(velocity_spread_mps=[1,2,3],radial_speed_mps=[.5,2],surface_model='lit',roughness=.8)
        p=make(raw)['proposal']['program'];node=p['layers'][0]['node']
        self.assertEqual(node['motion']['velocity_spread'],[1,2,3])
        self.assertEqual(node['motion']['radial_speed'],[.5,2])
        self.assertEqual(p['provenance']['particle_generator'],'solum.pcg32-modifiers/v4')
        self.assertEqual(p['scene']['materials']['m0']['surface_model'],'lit')
        for changes in [dict(velocity_spread_mps=[-1,0,0]),dict(radial_speed_mps=[2,1]),
                        dict(surface_model='unlit',roughness=.8),dict(blend='additive'),dict(roughness=2)]:
            bad=copy.deepcopy(raw);bad['layers'][0].update(changes)
            with self.assertRaises(PlanError):make(bad)
    def test_seeded_distribution_size_and_lifetime_ranges_are_native_inputs(self):
        p=fixture();p['layers']=p['layers'][:1]
        p['layers'][0].update(distribution='sphere',size_m=[.1,.7],lifetime_s=[.4,1.2])
        source=make(p)['proposal']['program'];node=source['layers'][0]['node']
        self.assertEqual(node['distribution'],'sphere');self.assertEqual(node['size'],[.1,.7])
        self.assertEqual(node['motion']['life'],[.2,.6])
        self.assertEqual(node['motion']['birth'],[.05,.15])
        self.assertEqual(make(p)['proposal']['program'],source)
        p['layers'][0]['lifetime_s']=[.4,1.8]
        with self.assertRaisesRegex(PlanError,'INTENT_LIFETIME_EXCEEDS_PHASE'):make(p)
    def test_linear_hdr_and_alpha_keys_remain_normalized_not_global_clock_or_rgb8(self):
        p=fixture();p['layers']=p['layers'][:1]
        colors=[[0,[1,.2,0],4],[1,[0,.1,1],.5]];alphas=[[0,0],[.2,1],[1,0]]
        p['layers'][0].update(color_over_life_linear=colors,alpha_over_life=alphas,tint_linear=[.2,.4,.8,.7])
        source=make(p)['proposal']['program'];over=source['scene']['materials']['m0']['sprite']['over_life']
        self.assertEqual(over,dict(colors=colors,alphas=alphas))
        self.assertEqual(source['layers'][0]['instance_tint'],[.2,.4,.8,.7])
        self.assertNotIn('baked_frames',source)
        over['colors'][0][1][0]=0;self.assertEqual(colors[0][1][0],1)
    def test_modifier_range_gradient_and_distribution_invalid_inputs_fail_closed(self):
        for field,value in [('size_m',[1,.1]),('size_m',[True,1]),('lifetime_s',[0,1]),
                ('lifetime_s',[.1,3]),('distribution','path'),('distribution',None),
                ('color_over_life_linear',[[0,[255,0,0],1]]),
                ('color_over_life_linear',[[0,[1,0,0],True]]),
                ('color_over_life_linear',None),('alpha_over_life',[[0,1],[0,0]]),
                ('tint_linear',[1,1,1,2]),('tint_linear',[True,0,0,1]),('tint_linear',None),
                ('alpha_over_life',[[1,2]]),('alpha_over_life',[[i/9,1] for i in range(9)])]:
            p=fixture();p['layers'][0][field]=value
            with self.subTest(field=field,value=value),self.assertRaises(PlanError):make(p)
    def test_range_defaults_use_shortest_life_for_fade_and_longest_for_rate_tail(self):
        p=fixture();p['layers']=p['layers'][:1];n=p['layers'][0];n.pop('count');n.pop('birth_window_s')
        n.update(spawn_rate_hz=2,lifetime_s=[.1,.5])
        source=make(p)['proposal']['program'];node=source['layers'][0]['node']
        self.assertEqual(node['motion']['birth'],[0,.75])
        self.assertAlmostEqual(source['scene']['materials']['m0']['sprite']['fade']['fade_out']['seconds'],.02)
        n['fade_out_s']=.2
        with self.assertRaisesRegex(PlanError,'INTENT_FADE_SECONDS'):make(p)
    def test_sprite_modifier_units_and_ranges_remain_editable_source_not_baked_python_rotation(self):
        p=fixture();p['layers']=p['layers'][:1]
        p['layers'][0].update(rotation_rad=.25,angular_velocity_rad_s=[-.5,.75])
        source=make(p)['proposal']['program'];node=source['layers'][0]['node']
        self.assertEqual(source['provenance']['particle_generator'],'solum.pcg32-modifiers/v4')
        self.assertEqual(node['rotation'],.25);self.assertEqual(node['angular_velocity'],[-.5,.75])
        for value in ([1,-1],None,True,10001):
            p['layers'][0]['rotation_rad']=value
            with self.assertRaises(PlanError):make(p)
    def test_rate_is_explicit_native_schedule_not_python_birth_generation(self):
        p=fixture();p['layers']=p['layers'][:1];layer=p['layers'][0];layer.pop('count')
        layer.update(spawn_rate_hz=10,max_particles=32,birth_window_s=[0,1.5],lifetime_s=.5)
        result=make(p)['proposal']['program'];node=result['layers'][0]['node']
        self.assertEqual(result['provenance']['particle_generator'],'solum.pcg32-emitter/v3')
        self.assertEqual(node['count'],32) # native capacity,NOT15Python-generated births
        self.assertEqual(node['motion']['emission'],dict(mode='rate',rate_hz=10))
        self.assertEqual(node['motion']['birth'],[0,.75])
        for changes in (dict(count=3),dict(spawn_rate_hz=None),dict(spawn_rate_hz=0),dict(max_particles=0)):
            q=copy.deepcopy(p);q['layers'][0].update(changes)
            with self.assertRaises(PlanError):make(q)
    def test_duration_authoring_has_one_clock_and_derives_document_extent(self):
        p=fixture();del p['duration_s']
        for layer in p['layers']:layer['duration_s']=layer.pop('end_s')-layer['start_s']
        result=make(p)['proposal']['program'];self.assertEqual(result['scene']['duration'],2.5)
        self.assertEqual(result['phases'][0]['end'],2.5)
        p['layers'][0]['end_s']=2.5
        with self.assertRaisesRegex(PlanError,'INTENT_ONE_PHASE_CLOCK'):make(p)
    def test_guided_schema_does_not_expose_engine_ids_or_competing_life_clock(self):
        schema=guided_schema();branches=schema['properties']['layers']['items']['anyOf']
        for branch in branches:
            keys=branch['properties'];self.assertNotIn('birth_window_s',keys);self.assertNotIn('lifetime_s',keys)
            self.assertNotIn('end_s',keys);self.assertNotIn('material',keys)
        self.assertEqual(branches[0]['properties']['kind']['enum'],['particles'])
    def test_guided_schema_witness_and_wrong_kind(self):
        try:import jsonschema
        except ImportError:self.skipTest('optional existing jsonschema package unavailable;no installation')
        schema=guided_schema();jsonschema.Draft202012Validator.check_schema(schema)
        witness=fixture();witness.pop('duration_s');witness.pop('seed')
        for layer in witness['layers']:
            layer['duration_s']=layer.pop('end_s')-layer['start_s']
            for name in ('birth_window_s','lifetime_s','peak_s'):layer.pop(name,None)
        jsonschema.validate(witness,schema);make(witness)
        witness['layers'][0]['kind']='coherent_rgba'
        with self.assertRaises(jsonschema.ValidationError):jsonschema.validate(witness,schema)
    def test_one_canonical_programme_with_deterministic_ids(self):
        raw=fixture();before=copy.deepcopy(raw);a=make(raw);b=make(raw)
        self.assertEqual(a,b);self.assertEqual(raw,before)
        p=a['proposal']['program'];self.assertEqual(p['schema'],'solum.vfx.construction/v1')
        self.assertEqual([l['id'] for l in p['layers']],['layer0','layer1'])
        self.assertEqual(p['layers'][0]['node']['motion']['birth'],[.05,.15])
        self.assertEqual(p['layers'][0]['node']['motion']['life'],.5)
        self.assertIsInstance(p['layers'][0]['provenance'],str)
        self.assertIn('over_life',p['scene']['materials']['m0']['sprite'])
        self.assertEqual(p['scene']['materials']['m0']['sprite']['fade']['fade_in']['seconds'],.04)
    def test_complex_resource_stays_real_provider_requirement(self):
        raw=fixture();raw['layers'][0]['resource']=dict(kind='coherent_rgba',description='coherent detailed density,not flat polygon',temporal=True)
        plan=make(raw);self.assertEqual(plan['proposal']['resource_jobs'][0]['kind'],'COHERENT_RGBA_ML')
        with tempfile.TemporaryDirectory() as t:
            with self.assertRaisesRegex(PlanError,'COHERENT_RGBA_PROVIDER_NOT_CONNECTED'):
                cook(plan,Path(t)/'out',lowerer=lambda _:self.fail(),resource_scope=lambda *_:self.fail())
    def test_limits_and_unknown_representation_do_not_simplify(self):
        variants=[]
        for key,value in [('kind','ribbon'),('count',129),('start_s',3),('lifetime_s',3),('velocity_mps',[True,0,0]),('spread_m',[-1,0,0]),('renderer_code','run')]:
            v=fixture();v['layers'][0][key]=value;variants.append(v)
        v=fixture();v['layers']=[];variants.append(v)
        v=fixture();v['layers'][0]['resource']['file']='/private';variants.append(v)
        for value in variants:
            with self.assertRaises(PlanError):make(value)
    def test_same_mechanics_unrelated_roles_and_positions_not_effect_classes(self):
        a=make(fixture());v=fixture();v['layers'][0]['role']='ui transition';v['layers'][0]['position_m']=[-2,1,0]
        b=make(v);self.assertEqual(a['proposal']['program']['layers'][0]['node'],b['proposal']['program']['layers'][0]['node'])
        self.assertEqual(b['proposal']['program']['anchors'][1]['position'],[-2,1,0])
    def test_duplicate_keys_overflow_or_utf8_do_not_generate_source(self):
        for raw in ('{"duration_s":1,"duration_s":2}',json.dumps(fixture()).replace('"size_m": 0.4','"size_m": 1e309')):
            with self.assertRaises(PlanError):build(raw,analysis_sha256='a'*64)
if __name__=='__main__':unittest.main()
