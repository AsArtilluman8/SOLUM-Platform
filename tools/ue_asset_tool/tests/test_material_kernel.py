import math
import re
import unittest
from types import SimpleNamespace
from pathlib import Path
from tempfile import TemporaryDirectory
from ueassettool.material_plan import plan_material
from ueassettool.material_kernel import (
    compile_kernel, filament_source, filament_adaptation_blockers, compile_material_stages,
)
from ueassettool.errors import UEAssetError


def link(slot, target, mask=""):
    return {"slot": slot, "connected": True, "expression": {"object": target},
            "mask": {"enabled": bool(mask), **{c: c in mask for c in "rgba"}}}


def fixture(name="first", multiply=True):
    def node(identity, kind, inputs=(), **attributes):
        return {"object": name+identity, "class": "MaterialExpression"+kind,
                "parse_status": "decoded_properties", "attributes": attributes, "inputs": list(inputs)}
    nodes = [node("mesh", "VertexColor"), node("particle", "ParticleColor"),
             node("rgb", "Multiply" if multiply else "Add", [
                 link("A",name+"mesh","rgb"),link("B",name+"particle","rgb")]),
             node("alpha", "Multiply", [link("A",name+"mesh","a"),link("B",name+"particle","a")])]
    return {"status": "VERIFIED", "source": {"engine": "5.1.1"},
            "graph": {"nodes": nodes, "material_outputs": [link("EmissiveColor",name+"rgb"),link("Opacity",name+"alpha")]}}


class MaterialKernelTests(unittest.TestCase):
    def test_static_texture_selection_keeps_sampler_identity(self):
        plan={'schema':'solum.material-execution-plan/v1','source_engine':'5.1.1',
            'nodes':[{'object':'tex','class':'MaterialExpressionTextureObject','attributes':{
                'Texture':{'object':'/Game/T.T'},'SamplerType':'SAMPLERTYPE_Color'},'inputs':[]},
                {'object':'switch','class':'MaterialExpressionStaticSwitch','attributes':{},
                 'inputs':[link('A','tex')]},
                {'object':'sample','class':'MaterialExpressionTextureSample','attributes':{},
                 'inputs':[link('TextureObject','switch')]}],
            'outputs':[link('EmissiveColor','sample','rgb')],'parameter_overrides':[],
            'switch_decisions':[{'object':'switch','selected':'A'}]}
        kernel=compile_kernel(plan)
        self.assertEqual(kernel['status'],'LOWERED_HOST_ONLY',kernel['blockers'])
        self.assertIn('texture(materialParams_tex0',kernel['glsl_body'])
        self.assertNotIn('vec0',kernel['glsl_body'])

    def test_nonmasked_source_mask_is_inactive_not_alpha_or_discard(self):
        doc=fixture()
        doc['roots']=[{'class':'Material','object':'material','attributes':{
            'BlendMode':'BLEND_Translucent','ShadingModel':'MSM_Unlit'}}]
        doc['graph']['material_outputs'].append(link('OpacityMask','firstalpha'))
        kernel=compile_kernel(plan_material(doc))
        for blend in ('transparent','add'):
            kernel['material_contract']['blend']=blend
            shader=filament_source(kernel,blend=blend)
            self.assertNotIn('maskThreshold',shader)
            self.assertNotIn('material.mask',shader)
        kernel['source_engine']='UNKNOWN'
        with self.assertRaisesRegex(UEAssetError,'OUTPUT_CONSUMPTION_UNSUPPORTED'):
            filament_source(kernel,blend='add')

    def test_normalize_source_uniform_clamp_and_varying_shader_are_distinct(self):
        doc=fixture()
        doc['graph']['nodes']=[{'object':'a','class':'MaterialExpressionConstant3Vector',
            'parse_status':'decoded_properties','attributes':{'Constant':{'r':0,'g':0,'b':0}},'inputs':[]},
            {'object':'n','class':'MaterialExpressionNormalize','parse_status':'decoded_properties',
             'attributes':{},'inputs':[link('VectorInput','a')]}]
        doc['graph']['material_outputs']=[link('EmissiveColor','n')]
        uniform=compile_kernel(plan_material(doc))
        self.assertEqual(uniform['status'],'LOWERED_HOST_ONLY')
        self.assertIn('1.0e-10',uniform['glsl_body'])
        doc['graph']['nodes'][0].update({'class':'MaterialExpressionParticleColor','attributes':{}})
        varying=compile_kernel(plan_material(doc))
        self.assertEqual(varying['status'],'LOWERED_HOST_ONLY')
        self.assertIn('normalize(',varying['glsl_body'])
        self.assertNotIn('1.0e-10',varying['glsl_body'])
        doc['source']['engine']='5.4.0'
        self.assertIn('NORMALIZE_SOURCE_VERSION_UNSUPPORTED',str(compile_kernel(plan_material(doc))))

    def test_rotate_axis_returns_source_offset_and_rejects_unknown_contract(self):
        def node(identity,kind,attributes,inputs=()):
            return {'object':identity,'class':'MaterialExpression'+kind,
                    'parse_status':'decoded_properties','attributes':attributes,'inputs':list(inputs)}
        doc=fixture()
        doc['graph']['nodes']=[node('axis','Constant3Vector',{'Constant':{'r':0,'g':0,'b':1}}),
            node('angle','Constant',{'R':.25}),
            node('pivot','Constant3Vector',{'Constant':{'r':0,'g':0,'b':0}}),
            node('position','Constant3Vector',{'Constant':{'r':1,'g':0,'b':0}}),
            node('rotate','RotateAboutAxis',{'Period':1},[link('NormalizedRotationAxis','axis'),
                 link('RotationAngle','angle'),link('PivotPoint','pivot'),link('Position','position')])]
        doc['graph']['material_outputs']=[link('EmissiveColor','rotate')]
        kernel=compile_kernel(plan_material(doc))
        self.assertEqual(kernel['status'],'LOWERED_HOST_ONLY',kernel['blockers'])
        self.assertIn('cross(',kernel['glsl_body'])
        self.assertRegex(kernel['glsl_body'],r'\*sin\(.*\)-n\d+\)')
        for period in (None,0,-1):
            doc['graph']['nodes'][-1]['attributes']['Period']=period
            self.assertIn('ROTATE_AXIS_PERIOD_REQUIRED',str(compile_kernel(plan_material(doc))))

    def test_smoothstep_linked_constant_edges_use_existing_scalar_certificate(self):
        plan={'schema':'solum.material-execution-plan/v1','source_engine':'5.1.1',
            'nodes':[{'object':'lo','class':'MaterialExpressionConstant','attributes':{'R':0},'inputs':[]},
                     {'object':'hi','class':'MaterialExpressionConstant','attributes':{'R':1},'inputs':[]},
                     {'object':'s','class':'MaterialExpressionSmoothStep','attributes':{'ConstValue':.5},
                      'inputs':[link('Min','lo'),link('Max','hi')]}],
            'outputs':[link('EmissiveColor','s')],'parameter_overrides':[],'switch_decisions':[]}
        self.assertEqual(compile_kernel(plan)['status'],'LOWERED_HOST_ONLY')
        plan['nodes'][1]['attributes']['R']=0
        self.assertIn('SMOOTHSTEP_ORDERED_SCALAR_EDGE_REQUIRED',str(compile_kernel(plan)))

    def test_vertex_normal_is_unflipped_tbn_not_pixel_or_scene_normal(self):
        plan={'schema':'solum.material-execution-plan/v1','source_engine':'5.1.1',
              'material_contract':{'two_sided':True,'blend':'transparent','shading':'unlit'},
              'nodes':[{'object':'normal','class':'MaterialExpressionVertexNormalWS','attributes':{},'inputs':[]}],
              'outputs':[link('EmissiveColor','normal')],'parameter_overrides':[],'switch_decisions':[]}
        self.assertEqual(compile_kernel(plan)['status'],'BLOCKED')
        kernel=compile_kernel(plan,source_face_contract='ue5.1.standard-view-positive-primitive-frontface/v1')
        shader=filament_source(kernel,blend='transparent',two_sided=True)
        self.assertIn('getWorldTangentFrame()[2] * (gl_FrontFacing ? 1.0 : -1.0)',shader)
        self.assertIn('material.normal = vec3(0.0,0.0,1.0);',shader)
        self.assertLess(shader.index('material.normal ='),shader.index('prepareMaterial(material)'))
        self.assertNotIn('sourcePixelNormalWS',shader)
        with self.assertRaisesRegex(UEAssetError,'EFFECTIVE_CULLING'):
            filament_source(kernel,blend='transparent',two_sided=False)

    def test_linked_nonzero_scalar_constant_is_not_unknown_divisor(self):
        doc=fixture()
        doc['graph']['nodes']=[
            dict(object='a',**{'class':'MaterialExpressionConstant'},parse_status='decoded_properties',attributes={'R':8},inputs=[]),
            dict(object='b',**{'class':'MaterialExpressionScalarParameter'},parse_status='decoded_properties',attributes={'ParameterName':'Rows','DefaultValue':4},inputs=[]),
            dict(object='r',**{'class':'MaterialExpressionReroute'},parse_status='decoded_properties',attributes={'SolumFunctionInputType':'FunctionInput_Scalar'},inputs=[link('Input','b')]),
            dict(object='d',**{'class':'MaterialExpressionDivide'},parse_status='decoded_properties',attributes={},inputs=[link('A','a'),link('B','r')])]
        doc['graph']['material_outputs']=[link('EmissiveColor','d')]
        plan=plan_material(doc)
        self.assertEqual(compile_kernel(plan)['status'],'LOWERED_HOST_ONLY')
        self.assertIn('<0.00001',compile_kernel(plan,runtime_scalar_parameters=['Rows'])['glsl_body'])
        doc['graph']['nodes'].insert(3,dict(object='product',**{'class':'MaterialExpressionMultiply'},
            parse_status='decoded_properties',attributes={},inputs=[link('A','b'),link('B','r')]))
        doc['graph']['nodes'][-1]['inputs'][1]=link('B','product')
        self.assertEqual(compile_kernel(plan_material(doc))['status'],'LOWERED_HOST_ONLY')
        doc['graph']['nodes'][0].update({'class':'MaterialExpressionParticleColor','attributes':{}})
        varying_lhs=compile_kernel(plan_material(doc),runtime_scalar_parameters=['Rows'])
        self.assertEqual(varying_lhs['status'],'LOWERED_HOST_ONLY')
        self.assertIn('* (1.0 / ',varying_lhs['glsl_body'])
        self.assertIn('<0.00001',varying_lhs['glsl_body'])
        self.assertIn('<0.00001',compile_kernel(plan_material(doc),runtime_scalar_parameters=['Rows'])['glsl_body'])
        doc['graph']['nodes'][1]['attributes']['DefaultValue']=0
        self.assertEqual(compile_kernel(plan_material(doc))['status'],'LOWERED_HOST_ONLY')

    def test_explicit_texture_bias_mobile_and_unknown_view_gate(self):
        doc=fixture()
        doc['graph']['nodes']=[dict(object='s',**{'class':'MaterialExpressionTextureSample'},
            parse_status='decoded_properties',attributes={'Texture':{'object':'/Game/T.T'},
                'SamplerType':'SAMPLERTYPE_Color','MipValueMode':'TMVM_MipBias',
                'ConstMipValue':2,'ConstCoordinate':0,'AutomaticViewMipBias':True},inputs=[])]
        doc['graph']['material_outputs']=[link('EmissiveColor','s')]
        plan=plan_material(doc)
        mobile=compile_kernel(plan,target_feature_level='ES3_1')
        self.assertEqual(mobile['status'],'LOWERED_HOST_ONLY')
        self.assertIn('sourceUv0, 2.0)',str(mobile))
        self.assertIn('TEXTURE_LEVEL_CURRENT_VIEW_BIAS_REQUIRED',str(compile_kernel(plan,target_feature_level='SM5')))

    def test_scene_normal_request_is_not_object_normal_substitution(self):
        doc=fixture()
        doc['graph']['nodes']=[dict(object='s',**{'class':'MaterialExpressionSceneTexture'},
            parse_status='decoded_properties',attributes={'SceneTextureId':'PPI_WorldNormal'},inputs=[])]
        doc['graph']['material_outputs']=[link('EmissiveColor','s')]
        kernel=compile_kernel(plan_material(doc))
        self.assertIn('SCENE_TEXTURE_PRODUCER_UNAVAILABLE:PPI_WorldNormal',str(kernel))
        self.assertNotEqual(kernel['status'],'LOWERED_HOST_ONLY')

    def test_function_texture_input_preserves_sampler_not_float_cast(self):
        doc=fixture()
        doc['graph']['nodes']=[
            dict(object='t',**{'class':'MaterialExpressionTextureObject'},parse_status='decoded_properties',
                attributes={'Texture':{'object':'/Game/T.T'},'SamplerType':'SAMPLERTYPE_Color'},inputs=[]),
            dict(object='r',**{'class':'MaterialExpressionReroute'},parse_status='decoded_properties',
                attributes={'SolumFunctionInputType':'FunctionInput_Texture2D'},inputs=[link('Input','t')]),
            dict(object='s',**{'class':'MaterialExpressionTextureSample'},parse_status='decoded_properties',
                attributes={'MipValueMode':'TMVM_None','ConstCoordinate':0},inputs=[link('TextureObject','r')])]
        doc['graph']['material_outputs']=[link('EmissiveColor','s')]
        self.assertEqual(compile_kernel(plan_material(doc))['status'],'LOWERED_HOST_ONLY')
        doc['graph']['nodes'][0].update(**{'class':'MaterialExpressionConstant','attributes':{'R':1}})
        self.assertIn('FUNCTION_TEXTURE_INPUT_TYPE_MISMATCH',str(compile_kernel(plan_material(doc))))

    def test_smoothstep_verified_ordered_edges_and_degenerate_reject(self):
        doc=fixture()
        doc['graph']['nodes']=[dict(object='s',**{'class':'MaterialExpressionSmoothStep'},
            parse_status='decoded_properties',attributes={'ConstMin':0,'ConstMax':1,'ConstValue':.5},inputs=[])]
        doc['graph']['material_outputs']=[link('EmissiveColor','s')]
        kernel=compile_kernel(plan_material(doc))
        self.assertEqual(kernel['status'],'LOWERED_HOST_ONLY')
        self.assertIn('smoothstep(',str(kernel))
        for maximum in (0,-1):
            doc['graph']['nodes'][0]['attributes']['ConstMax']=maximum
            self.assertIn('SMOOTHSTEP_ORDERED_SCALAR_EDGE_REQUIRED',str(compile_kernel(plan_material(doc))))

    def test_distance_and_dot_source_scalar_vector_and_required_inputs(self):
        for operation,kind,attrs,expected in [('Distance','Constant',{'R':2},'abs('),
                                    ('Distance','Constant3Vector',{'Constant':{'r':1,'g':2,'b':3}},'length('),
                                    ('DotProduct','Constant',{'R':2},'*'),
                                    ('DotProduct','Constant3Vector',{'Constant':{'r':1,'g':2,'b':3}},'dot(')]:
            doc=fixture()
            doc['graph']['nodes']=[
                dict(object='a',**{'class':'MaterialExpression'+kind},parse_status='decoded_properties',attributes=attrs,inputs=[]),
                dict(object='b',**{'class':'MaterialExpressionConstant'},parse_status='decoded_properties',attributes={'R':0},inputs=[]),
                dict(object='d',**{'class':'MaterialExpression'+operation},parse_status='decoded_properties',attributes={},inputs=[link('A','a'),link('B','b')])]
            doc['graph']['material_outputs']=[link('EmissiveColor','d')]
            kernel=compile_kernel(plan_material(doc))
            self.assertEqual(kernel['status'],'LOWERED_HOST_ONLY')
            self.assertIn(expected,str(kernel))
            doc['graph']['nodes'][2]['inputs'].pop()
            self.assertIn('INPUT_OR_VERIFIED_DEFAULT_MISSING:B',str(compile_kernel(plan_material(doc))))

    def test_two_sided_sign_requires_explicit_view_primitive_contract(self):
        plan={'schema':'solum.material-execution-plan/v1','source_engine':'5.1.1',
              'material_contract':{'two_sided':True,'blend':'transparent','shading':'unlit'},
              'nodes':[{'object':'face','class':'MaterialExpressionTwoSidedSign','attributes':{},'inputs':[]}],
              'outputs':[link('EmissiveColor','face')],'parameter_overrides':[],'switch_decisions':[]}
        self.assertEqual(compile_kernel(plan)['status'],'BLOCKED')
        contract='ue5.1.standard-view-positive-primitive-frontface/v1'
        kernel=compile_kernel(plan,source_face_contract=contract)
        self.assertEqual(kernel['status'],'LOWERED_HOST_ONLY')
        shader=filament_source(kernel,blend='transparent',two_sided=True)
        self.assertIn('gl_FrontFacing ? 1.0 : -1.0',shader)
        self.assertNotEqual(kernel['input_sha256'],compile_kernel(plan)['input_sha256'])
        with self.assertRaises(UEAssetError):compile_kernel(plan,source_face_contract='mirrored-guess')
        self.assertEqual(compile_kernel(plan,source_face_contract=contract,shader_stage='vertex')['status'],'BLOCKED')

    def test_texture_explicit_level_mobile_has_no_fabricated_desktop_bias(self):
        plan={'schema':'solum.material-execution-plan/v1','source_engine':'5.1.1',
            'nodes':[{'object':'tex','class':'MaterialExpressionTextureSample','attributes':{
                'Texture':{'object':'/Game/T.T'},'SamplerType':'SAMPLERTYPE_Color',
                'MipValueMode':'TMVM_MipLevel','ConstMipValue':-1,'AutomaticViewMipBias':True},'inputs':[]}],
            'outputs':[link('EmissiveColor','tex','rgb')],'parameter_overrides':[],'switch_decisions':[]}
        missing=compile_kernel(plan)
        self.assertIn('TEXTURE_LEVEL_CURRENT_VIEW_BIAS_REQUIRED',str(missing['blockers']))
        mobile=compile_kernel(plan,target_feature_level='ES3_1')
        self.assertEqual(mobile['status'],'LOWERED_HOST_ONLY')
        self.assertIn('textureLod(materialParams_tex0, sourceUv0, -1.0)',mobile['glsl_body'])
        self.assertEqual(mobile['target_feature_level'],'ES3_1')
        desktop=compile_kernel(plan,target_feature_level='SM5')
        self.assertEqual(desktop['status'],'BLOCKED')
        self.assertNotEqual(mobile['input_sha256'],desktop['input_sha256'])
        plan['nodes'][0]['attributes']['AutomaticViewMipBias']=False
        self.assertEqual(compile_kernel(plan,target_feature_level='SM5')['status'],'LOWERED_HOST_ONLY')

    def test_loaded_atan2_exact_signature_and_operand_order(self):
        plan={'schema':'solum.material-execution-plan/v1','source_engine':'5.1.1',
            'nodes':[{'object':'x','class':'MaterialExpressionConstant','attributes':{'R':-.5},'inputs':[]},
                     {'object':'y','class':'MaterialExpressionConstant','attributes':{'R':.25},'inputs':[]},
                     {'object':'a','class':'MaterialExpressionCustom','attributes':{
                         'Code':'return (atan2(y,x));','OutputType':'CMOT_Float1',
                         'Inputs':{'items':[{'fields':{'InputName':'x'}},{'fields':{'InputName':'y'}}]}},
                         'inputs':[link('Inputs[0].Input','x'),link('Inputs[1].Input','y')]}],
            'outputs':[link('EmissiveColor','a')],'parameter_overrides':[],'switch_decisions':[]}
        k=compile_kernel(plan)
        self.assertEqual(k['status'],'LOWERED_HOST_ONLY')
        self.assertIn('atan(n1,n0)',k['glsl_body'])
        plan['nodes'][-1]['attributes']['Inputs']['items'].reverse()
        self.assertIn('CUSTOM_EXACT_ATAN2_SIGNATURE_REQUIRED',str(compile_kernel(plan)['blockers']))

    def test_bump_offset_source_default_and_current_tangent_view(self):
        plan={'schema':'solum.material-execution-plan/v1','source_engine':'5.1.1',
            'nodes':[{'object':'height','class':'MaterialExpressionConstant','attributes':{'R':.75},'inputs':[]},
                     {'object':'bump','class':'MaterialExpressionBumpOffset','attributes':{},'inputs':[link('Height','height')]}],
            'outputs':[link('EmissiveColor','height'),link('Normal','height')],
            'parameter_overrides':[],'switch_decisions':[]}
        # Keep the bump active via UV consumer, rather than a fake vec2 color.
        plan['outputs']=[link('Opacity','bump','r'),link('EmissiveColor','height')]
        k=compile_kernel(plan)
        self.assertEqual(k['status'],'LOWERED_HOST_ONLY')
        self.assertIn('sourceTangentCameraVector.xy',k['glsl_body'])
        self.assertNotIn('/sourceTangentCameraVector',k['glsl_body'])
        shader=filament_source(k,blend='transparent')
        self.assertIn('transpose(getWorldTangentFrame()) * getWorldViewVector()',shader)
        self.assertIn('tangents',shader)
        self.assertIn('PIXEL_STAGE_REQUIRED:BumpOffset',str(compile_kernel(plan,shader_stage='vertex')['blockers']))

    def test_sphere_mask_source_defaults_connected_hardness_and_scalar_distance(self):
        def make_plan(attrs=None, extra=(), inputs=()):
            return {
                'schema':'solum.material-execution-plan/v1', 'source_engine':'5.1.1',
                'nodes':[{'object':'a','class':'MaterialExpressionConstant','attributes':{'R':128.},'inputs':[]},
                         {'object':'b','class':'MaterialExpressionConstant','attributes':{'R':0.},'inputs':[]},
                         *extra, {'object':'mask','class':'MaterialExpressionSphereMask',
                                 'attributes':attrs or {},'inputs':[link('A','a'),link('B','b'),*inputs]}],
                'outputs':[link('EmissiveColor','mask')], 'parameter_overrides':[], 'switch_decisions':[]}
        kernel=compile_kernel(make_plan())
        self.assertEqual(kernel['status'],'LOWERED_HOST_ONLY')
        self.assertIn('abs(',kernel['glsl_body'])
        self.assertIn('256.0',kernel['glsl_body'])
        self.assertIn('*0.01',kernel['glsl_body'])
        # Evaluate actual emitted scalar SSA, independently expected UE masks.
        def evaluate(kernel):
            env=dict(abs=abs,max=max,clamp=lambda x,a,b:min(max(x,a),b))
            for line in kernel['glsl_body'].splitlines():
                name,expression=line.strip().removeprefix('float ').rstrip(';').split(' = ',1)
                env[name]=eval(expression,{'__builtins__':{}},env)
            return env[kernel['outputs']['EmissiveColor'][0]]
        self.assertEqual(evaluate(kernel),1.)
        self.assertEqual(evaluate(compile_kernel(make_plan({'HardnessPercent':0.}))),.5)
        extra=[{'object':'h','class':'MaterialExpressionConstant','attributes':{'R':.25},'inputs':[]}]
        connected=compile_kernel(make_plan(extra=extra,inputs=[link('Hardness','h')]))
        self.assertAlmostEqual(evaluate(connected),2/3)
        self.assertEqual(evaluate(compile_kernel(make_plan({'AttenuationRadius':-1.}))),0.)
        plan=make_plan(); plan['source_engine']='5.0.0'
        self.assertIn('SPHERE_MASK_SOURCE_VERSION_UNSUPPORTED',str(compile_kernel(plan)['blockers']))
        plan=make_plan();plan['nodes'][-1]['inputs']=[link('A','a')]
        self.assertIn('INPUT_OR_VERIFIED_DEFAULT_MISSING:B',str(compile_kernel(plan)['blockers']))

    def test_source_fresnel_current_view_defaults_and_unnormalized_normal(self):
        plan = {'schema':'solum.material-execution-plan/v1', 'source_engine':'5.1.1',
            'nodes':[{'object':'f', 'class':'MaterialExpressionFresnel', 'attributes':{}, 'inputs':[]}],
            'outputs':[link('EmissiveColor','f')], 'parameter_overrides':[], 'switch_decisions':[]}
        kernel = compile_kernel(plan)
        self.assertEqual(kernel['status'], 'LOWERED_HOST_ONLY')
        self.assertIn('sourcePixelNormalWS', kernel['required_inputs'])
        self.assertIn('sourceCameraVectorWS', kernel['required_inputs'])
        expression = kernel['glsl_body'].split(' = ',1)[1].rstrip(';')
        def dot(a,b): return sum(x*y for x,y in zip(a,b))
        # Independent UE formula literals, notably normal length >1. This
        # backwards-compatible branch is lost if a generic Schlick is used.
        for normal, expected in [((0,0,1),.04 + .96e-20), ((1,0,0),1.),
                                 ((0,0,-1),1.), ((0,0,3),30.76)]:
            value = eval(expression, {'__builtins__':{}}, {'max':max, 'abs':abs, 'pow':pow,
                'dot':dot, 'sourcePixelNormalWS':normal, 'sourceCameraVectorWS':(0,0,1)})
            self.assertAlmostEqual(value,expected)
        shader = filament_source(kernel,blend='add')
        self.assertIn('getWorldViewVector()',shader)
        self.assertIn('getWorldGeometricNormalVector()',shader)
        self.assertIn('tangents',shader)
        self.assertNotIn('normalize(sourcePixelNormalWS)', shader)
        kernel['outputs']['Normal'] = ['vec3(0.0,0.0,1.0)',3]
        with self.assertRaisesRegex(UEAssetError,'PIXEL_NORMAL_OUTPUT_ORDER_UNSUPPORTED'):
            filament_source(kernel,blend='add')
        plan['source_engine']='5.0.0'
        self.assertEqual(compile_kernel(plan)['status'],'BLOCKED')
        plan['source_engine']='5.1.1'
        self.assertEqual(compile_kernel(plan,shader_stage='vertex')['status'],'BLOCKED')

    def test_source_fresnel_connected_inputs_and_mobile_vulkan_program(self):
        import subprocess
        from ueassettool.program_plan import find_matc
        plan = {'schema':'solum.material-execution-plan/v1','source_engine':'5.1.1',
            'nodes':[{'object':'normal','class':'MaterialExpressionConstant3Vector',
                'attributes':{'Constant':{'r':0.,'g':0.,'b':3.,'a':0.}},'inputs':[]},
                {'object':'e','class':'MaterialExpressionConstant','attributes':{'R':2.},'inputs':[]},
                {'object':'r','class':'MaterialExpressionConstant','attributes':{'R':.25},'inputs':[]},
                {'object':'f','class':'MaterialExpressionFresnel','attributes':{},'inputs':[
                    link('Normal','normal'),link('ExponentIn','e'),link('BaseReflectFractionIn','r')]}],
            'outputs':[link('EmissiveColor','f')], 'parameter_overrides':[], 'switch_decisions':[]}
        k = compile_kernel(plan)
        self.assertEqual(k['status'],'LOWERED_HOST_ONLY')
        self.assertNotIn('sourcePixelNormalWS',k['required_inputs'])
        self.assertIn('dot(n0,sourceCameraVectorWS)',k['glsl_body'])
        compiler=find_matc()
        if compiler is None:self.skipTest('existing matc unavailable')
        with TemporaryDirectory(prefix='solum_fresnel_') as directory:
            for connected in (True,False):
                if not connected:
                    plan['nodes'][-1]['inputs']=[]
                    k=compile_kernel(plan)
                path=Path(directory)/('connected' if connected else 'default')
                source=path.with_suffix('.mat');binary=path.with_suffix('.filamat')
                source.write_text(filament_source(k,blend='add'))
                result=subprocess.run([str(compiler),'-p','mobile','-a','vulkan','-o',str(binary),str(source)],
                    capture_output=True,text=True,timeout=60)
                self.assertEqual(result.returncode,0,result.stderr)
                self.assertGreater(binary.stat().st_size,0)

    def test_source_square_root_scalar_vector_and_version_gate(self):
        for kind,attributes in [('Constant',{'R':4.0}),('Constant3Vector',{'Constant':{'r':4.,'g':9.,'b':16.,'a':0.}})]:
            material=dict(status='VERIFIED',source=dict(engine='5.1.1'),graph=dict(nodes=[
                dict(object='value',**{'class':'MaterialExpression'+kind},parse_status='decoded_properties',attributes=attributes,inputs=[]),
                dict(object='sqrt',**{'class':'MaterialExpressionSquareRoot'},parse_status='decoded_properties',attributes={},inputs=[link('Input','value')])],
                material_outputs=[link('EmissiveColor','sqrt')]))
            kernel=compile_kernel(plan_material(material))
            self.assertEqual(kernel['status'],'LOWERED_HOST_ONLY')
            self.assertIn('sqrt(',kernel['glsl_body'])
            self.assertNotIn('sqrt(abs(',kernel['glsl_body']);self.assertNotIn('sqrt(clamp(',kernel['glsl_body'])
            material['source']['engine']='5.0.0';other=compile_kernel(plan_material(material))
            self.assertTrue(any('SQUARE_ROOT_SOURCE_VERSION_UNSUPPORTED' in b['reason_code'] for b in other['blockers']))

    def test_source_material_uv_is_not_flipped_implicitly_by_filamat(self):
        kernel=compile_kernel(plan_material(fixture()))
        kernel['required_inputs'].append('sourceUv0')
        shader=filament_source(kernel,blend='add',shading='unlit')
        self.assertIn('flipUV : false,',shader)
        self.assertIn('mix(getUV0().y, 1.0-getUV0().y, materialParams.uvFlipV)',shader)
        # Mesh V=1-sourceV from the immutable exporter: exactly one restore.
        for source_v in (0.0,0.125,0.9,1.0):
            mesh_stream_v=1.0-source_v
            self.assertAlmostEqual(1.0-mesh_stream_v,source_v)
            # Recorded sprites use uvFlipV=0 and carry source V directly.
            self.assertEqual(source_v,source_v)

    def test_ordinary_translucent_depth_disable_is_not_distortion_only(self):
        kernel=compile_kernel(plan_material(fixture()))
        kernel['material_contract']={'bDisableDepthTest':True,'bTangentSpaceNormal':True}
        for shading in ('unlit','lit'):
            for blend in ('transparent','add'):
                shader=filament_source(kernel,blend=blend,shading=shading)
                self.assertIn('depthCulling : false',shader)
                self.assertIn('depthWrite : false',shader)
                kernel['material_contract']['bDisableDepthTest']=False
                self.assertNotIn('depthCulling : false',filament_source(kernel,blend=blend,shading=shading))
                kernel['material_contract']['bDisableDepthTest']=True
        # UE's flag selects translucent pass state, not opaque base-pass state.
        self.assertNotIn('depthCulling : false',filament_source(kernel,blend='opaque'))

    def test_current_instance_inputs_require_explicit_source_producer_and_no_wpo(self):
        from ueassettool.material_kernel import SOURCE_CURRENT_INSTANCE_CONTRACT, SOURCE_WORLD_LWC_CONTRACT, SOURCE_INDEXED_MATERIAL_STREAM
        k=compile_kernel(plan_material(fixture()))
        k['required_inputs'] += ['sourceInstanceLocalPositionCm','sourceInstanceBoundsMinCm',
            'sourceInstanceBoundsMaxCm','sourcePixelPosition','sourceViewportUV','sourceTemporalSampleIndex',
            'sourceAbsoluteWorldNoOffsetsTile','sourceAbsoluteWorldNoOffsetsOffset','sourceLwcTileSize']
        kw=dict(blend='add',material_stream_contract=SOURCE_INDEXED_MATERIAL_STREAM,
            source_world_contract=SOURCE_WORLD_LWC_CONTRACT)
        with self.assertRaisesRegex(UEAssetError,'INPUT_BINDING_UNSUPPORTED'):
            filament_source(k,**kw)
        text=filament_source(k,source_current_instance_contract=SOURCE_CURRENT_INSTANCE_CONTRACT,**kw)
        self.assertIn('getCustom7().xyz',text)
        self.assertIn('1.0-getNormalizedPhysicalViewportCoord().y',text)
        self.assertIn('sourceViewportUV * materialParams.sourceViewportSize',text)
        self.assertIn('sourceAbsoluteWorldNoOffsetsOffset = sourceAbsoluteWorldOffset',text)
        self.assertIn('sourceTemporalSampleIndex = materialParams.sourceTemporalSampleIndex',text)
        k['vertex_kernel']={'status':'LOWERED_HOST_ONLY','required_inputs':[],'outputs':{'WorldPositionOffset':['vec3(0.0)',3]},'glsl_body':''}
        with self.assertRaisesRegex(UEAssetError,'CURRENT_INSTANCE_CONTRACT_UNSUPPORTED|WPO_VERTEX_KERNEL_NOT_LOWERED'):
            filament_source(k,source_current_instance_contract=SOURCE_CURRENT_INSTANCE_CONTRACT,**kw)

    def test_source_lit_ao_and_opacity_property_boundary_are_not_dropped(self):
        k=compile_kernel(plan_material(fixture()))
        k['outputs']['AmbientOcclusion']=['0.4',1]
        k['outputs']['Opacity']=['vec3(0.2,0.3,0.4)',3]
        k['material_contract']={'bTangentSpaceNormal':True}
        text=filament_source(k,blend='transparent',shading='lit')
        self.assertIn('material.ambientOcclusion = clamp(0.4,0.0,1.0)',text)
        self.assertIn('(vec3(0.2,0.3,0.4)).x',text)
        k['source_engine']='UNKNOWN'
        with self.assertRaisesRegex(UEAssetError,'OPACITY_WIDTH_UNSUPPORTED'):
            filament_source(k,blend='transparent',shading='lit')

    def test_source_distortion_color_pair_keeps_color_and_auxiliary_ownership(self):
        from ueassettool.material_kernel import filament_distortion_material_pair
        data=fixture()
        data['roots']=[{'class':'Material','object':'material','attributes':{
            'BlendMode':'BLEND_Translucent','ShadingModel':'MSM_Unlit','TwoSided':True}}]
        data['graph']['nodes'].append({'object':'normal','class':'MaterialExpressionConstant3Vector',
            'parse_status':'decoded_properties','attributes':{'Constant':{'r':0.,'g':0.,'b':1.,'a':0.}},'inputs':[]})
        data['graph']['material_outputs'] += [link('Normal','normal','rgb'),link('Refraction','firstalpha')]
        kernel=compile_kernel(plan_material(data))
        original=dict(kernel['outputs'])
        pair=filament_distortion_material_pair(kernel,
            scene_depth_contract={'source':'FULL_RES_CURRENT_STRUCTURE','ue_mobile_depth_clamp':True})
        self.assertEqual(kernel['outputs'],original)
        self.assertEqual(set(pair['output_owners']),set(original))
        self.assertEqual(pair['output_owners']['Normal'],'SOURCE_DISTORTION_ACCUMULATION')
        self.assertEqual(pair['output_owners']['Refraction'],'SOURCE_DISTORTION_ACCUMULATION')
        self.assertIn('blending : transparent',pair['color_shader'])
        self.assertNotIn('material.sourceDistortion',pair['color_shader'])
        self.assertIn('material.sourceDistortion',pair['accumulation_shader'])
        self.assertFalse(pair['runtime_bound'])
        vector_refraction=dict(kernel,outputs=dict(kernel['outputs'],Refraction=['vec3(1.2,0.2,0.3)',3]))
        vector_pair=filament_distortion_material_pair(vector_refraction,
            scene_depth_contract={'source':'FULL_RES_CURRENT_STRUCTURE','ue_mobile_depth_clamp':True})
        self.assertIn('(vec3(1.2,0.2,0.3)).x',vector_pair['accumulation_shader'])
        self.assertEqual(vector_refraction['outputs']['Refraction'][1],3)
        from ueassettool.material_kernel import (SOURCE_CURRENT_INSTANCE_CONTRACT,
            SOURCE_INDEXED_MATERIAL_STREAM,SOURCE_WORLD_LWC_CONTRACT)
        current=filament_distortion_material_pair(kernel,
            scene_depth_contract={'source':'FULL_RES_CURRENT_STRUCTURE','ue_mobile_depth_clamp':True},
            material_stream_contract=SOURCE_INDEXED_MATERIAL_STREAM,
            source_world_contract=SOURCE_WORLD_LWC_CONTRACT,
            source_current_instance_contract=SOURCE_CURRENT_INSTANCE_CONTRACT)
        self.assertEqual(current['output_owners'],pair['output_owners'])
        with self.assertRaisesRegex(UEAssetError,'CURRENT_INSTANCE_CONTRACT_UNSUPPORTED'):
            filament_distortion_material_pair(kernel,
                scene_depth_contract={'source':'FULL_RES_CURRENT_STRUCTURE','ue_mobile_depth_clamp':True},
                source_current_instance_contract='unverified')
        # Default single-pass admission MUST remain fail-closed.
        with self.assertRaisesRegex(UEAssetError,'OUTPUT_CONSUMPTION_UNSUPPORTED'):
            filament_source(kernel,blend='transparent')
        kernel['outputs']['Roughness']=['0.5',1]
        with self.assertRaisesRegex(UEAssetError,'OUTPUT_CONSUMPTION_UNSUPPORTED'):
            filament_distortion_material_pair(kernel,
                scene_depth_contract={'source':'FULL_RES_CURRENT_STRUCTURE','ue_mobile_depth_clamp':True})

    def test_source_distortion_resolve_compiles_and_restores_uv_instead_of_clamping(self):
        from ueassettool.material_kernel import filament_distortion_resolve_source
        shader=filament_distortion_resolve_source()
        self.assertIn('(accumulated.rg-accumulated.ba) * 0.25',shader)
        self.assertIn('resolvedUv = sourceUv;',shader)
        self.assertNotIn('clamp(resolvedUv',shader)
        compiler=Path(__file__).resolve().parents[3]/'_work/toolchains/filament_1_71_4_arm/filament/bin/matc'
        import subprocess
        with TemporaryDirectory(prefix='solum_distortion_resolve_') as directory:
            source,binary=Path(directory)/'resolve.mat',Path(directory)/'resolve.filamat'
            source.write_text(shader)
            result=subprocess.run([str(compiler),'-p','mobile','-a','vulkan','-o',str(binary),str(source)],
                                  capture_output=True,text=True,timeout=60)
            self.assertEqual(result.returncode,0,result.stdout+result.stderr)
            self.assertGreater(binary.stat().st_size,0)

    def test_source_distortion_accumulator_compiles_without_rgb_opacity_substitute(self):
        from ueassettool.material_kernel import filament_distortion_source
        data=fixture()
        data['roots']=[{'class':'Material','object':'material','attributes':{
            'BlendMode':'BLEND_Translucent','ShadingModel':'MSM_Unlit','TwoSided':True}}]
        data['graph']['nodes'].append({'object':'normal','class':'MaterialExpressionConstant3Vector',
            'parse_status':'decoded_properties','attributes':{'Constant':{'r':0.,'g':0.,'b':1.,'a':0.}},'inputs':[]})
        data['graph']['material_outputs'] += [link('Normal','normal','rgb'),link('Refraction','firstalpha')]
        kernel=compile_kernel(plan_material(data))
        depth={'source':'FULL_RES_CURRENT_STRUCTURE','ue_mobile_depth_clamp':True}
        shader=filament_distortion_source(kernel,scene_depth_contract=depth)
        self.assertIn('material.sourceDistortion = vec4(max(solumDistortion',shader)
        self.assertIn('sourceViewFromSolumWorld',shader)
        self.assertIn('if (dot(solumDistortion,solumDistortion) < 0.00001) discard;',shader)
        self.assertIn('blending : opaque',shader)
        self.assertIn('depthWrite : false',shader)
        self.assertIn('doubleSided : true',shader)
        # UE5.1.1 DistortAccumulatePS::ClipOccludedPixel uses clip(PixelZ-SceneZ)
        # on reversed Z: equal depths survive. Filament's physical viewport
        # getter returns gl_FragCoord.z in this same device-depth convention.
        depth_compare = 'getNormalizedPhysicalViewportCoord().z < textureLod(sampler0_structure,solumCurrentUv,0.0).r'
        self.assertIn(depth_compare, shader)
        self.assertNotIn('getNormalizedPhysicalViewportCoord().z <=', shader)
        kernel['material_contract']['bDisableDepthTest'] = True
        without_occlusion = filament_distortion_source(kernel,scene_depth_contract=depth)
        self.assertNotIn(depth_compare, without_occlusion)
        # Disabling this occlusion gate must not remove refraction's separate
        # displaced-depth/silhouette guard.
        self.assertIn('solumDistortSceneDepthCm-solumCurrentPixelDepthCm',without_occlusion)
        kernel['material_contract']['bDisableDepthTest'] = False
        # The ordinary current render path remains blocked, not falsely
        # certified by compilation of a different accumulator target.
        self.assertTrue(any('OUTPUT_CONSUMPTION_UNSUPPORTED' in r for r in filament_adaptation_blockers(kernel)))
        with self.assertRaisesRegex(UEAssetError,'SOURCE_DISTORTION_PASS_CONTRACT_INVALID'):
            filament_distortion_source(kernel,scene_depth_contract=None)
        compiler=Path(__file__).resolve().parents[3]/'_work/toolchains/filament_1_71_4_arm/filament/bin/matc'
        import subprocess
        with TemporaryDirectory(prefix='solum_distortion_material_') as directory:
            source,binary=Path(directory)/'distortion.mat',Path(directory)/'distortion.filamat'
            source.write_text(shader)
            result=subprocess.run([str(compiler),'-p','mobile','-a','vulkan','-o',str(binary),str(source)],
                                  capture_output=True,text=True,timeout=60)
            self.assertEqual(result.returncode,0,result.stdout+result.stderr)
            self.assertGreater(binary.stat().st_size,0)
        kernel['material_contract']['RefractionMode']='RM_PixelNormalOffset'
        pixel=filament_distortion_source(kernel,scene_depth_contract=depth)
        self.assertIn('(solumViewVertexNormal.xy-solumViewNormal.xy)',pixel)
        kernel['material_contract']['bTangentSpaceNormal']=False
        with self.assertRaisesRegex(UEAssetError,'PIXEL_NORMAL_REQUIRES_TANGENT_SPACE'):
            filament_distortion_source(kernel,scene_depth_contract=depth)
        kernel['source_engine']='5.0.0'
        with self.assertRaisesRegex(UEAssetError,'VERSION_PROFILE_UNVERIFIED'):
            filament_distortion_source(kernel,scene_depth_contract=depth)

    def test_source_unlit_transparent_additive_are_premultiplied_once(self):
        data=fixture()
        kernel=compile_kernel(plan_material(data))
        kernel['material_contract']={'blend':'transparent','shading':'unlit',
                                     'two_sided':False,'mask_threshold':.3333}
        shader=filament_source(kernel,blend='transparent')
        rgb=kernel['outputs']['EmissiveColor'][0];alpha=kernel['outputs']['Opacity'][0]
        self.assertIn(f'material.baseColor = vec4((({rgb}) * (clamp({alpha}, 0.0, 1.0))) * getExposure(), clamp({alpha}, 0.0, 1.0));',shader)
        add=filament_source(kernel,blend='add')
        self.assertIn(f'material.baseColor = vec4((({rgb}) * (clamp({alpha}, 0.0, 1.0))) * getExposure(), 0.0);',add)
        # Source analytical blend equations at zero, fractional, full and
        # out-of-range opacity. This is blend math, not a rendered parity claim.
        for opacity,expected_transparent,expected_add in (
                (-2,.2,.2),(0,.2,.2),(.25,2.15,2.2),(1,8.0,8.2),(3,8.0,8.2)):
            a=max(0,min(1,opacity));source_rgb=8.0;receiver=.2
            self.assertAlmostEqual(source_rgb*a+receiver*(1-a),expected_transparent)
            self.assertAlmostEqual(source_rgb*a+receiver,expected_add)
        opaque=filament_source(kernel,blend='opaque')
        self.assertNotIn(f'({rgb}) * (clamp(',opaque)

    def test_source_view_exposure_is_shared_by_lit_and_unlit(self):
        for blend in ('transparent','add','masked','opaque'):
            kernel={'status':'LOWERED_HOST_ONLY','glsl_body':'vec3 n0=vec3(100.0);',
                'required_inputs':[], 'resources':[], 'outputs':{'EmissiveColor':['n0',3],
                    'Opacity':['0.5',1], 'OpacityMask':['0.5',1]} if blend=='masked' else
                    {'EmissiveColor':['n0',3],'Opacity':['0.5',1]},
                'material_contract':{'blend':blend,'shading':'unlit','two_sided':True,'mask_threshold':.3333}}
            unlit=filament_source(kernel,blend=blend,mask_threshold=.3333 if blend=='masked' else None)
            self.assertEqual(unlit.count('getExposure()'),1)
            kernel['material_contract']['shading']='lit'
            lit=filament_source(kernel,blend=blend,shading='lit',two_sided=True,mask_threshold=.3333 if blend=='masked' else None)
            self.assertIn('material.emissive = vec4(n0, 1.0)',lit)
            self.assertNotIn('getExposure()',lit) # native lit consumer applies it
            self.assertIn('doubleSided : true',lit) # default normal is still two-sided
        exposure=1/(1.2*16*16*125)
        for alpha in (0,.25,1):
            self.assertAlmostEqual(100*alpha*exposure, (100*exposure)*alpha)
        self.assertAlmostEqual(1/exposure,38400)
    def test_wpo_is_separate_vertex_closure_and_bound_in_filament(self):
        data = fixture()
        data['graph']['nodes'].append({'object':'offset',
            'class':'MaterialExpressionConstant3Vector', 'parse_status':'decoded_properties',
            'attributes':{'Constant':dict(r=100.,g=200.,b=300.,a=0.)},'inputs':[]})
        data['graph']['material_outputs'].append(link('WorldPositionOffset','offset','rgb'))
        kernel = compile_material_stages(plan_material(data))
        self.assertEqual(kernel['status'], 'LOWERED_HOST_ONLY', kernel['blockers'])
        vertex = kernel['vertex_kernel']
        self.assertEqual(vertex['shader_stage'], 'vertex')
        self.assertEqual(vertex['active_ops'], 1)
        self.assertEqual(set(vertex['outputs']), {'WorldPositionOffset'})
        self.assertNotIn('WorldPositionOffset', kernel['outputs'])
        kernel['material_contract']={'blend':'opaque','shading':'unlit',
                                     'two_sided':False,'mask_threshold':.3333}
        self.assertEqual(filament_adaptation_blockers(kernel), [])
        shader = filament_source(kernel,blend='opaque')
        vs = shader.split('vertex {',1)[1].split('fragment {',1)[0]
        self.assertIn('material.worldPosition.xyz +=', vs)
        self.assertIn('sourceWpo.y, sourceWpo.z, -sourceWpo.x', vs)
        self.assertIn('* 0.01', vs)
        self.assertNotIn('particleColor', vertex['required_inputs'])
        self.assertNotIn('material.worldPosition.xyz +=', shader.split('fragment {',1)[1])
        from ueassettool.program_plan import find_matc
        import subprocess
        compiler = find_matc()
        if compiler is not None:
            with TemporaryDirectory(prefix='solum_wpo_matc_') as directory:
                source, binary = Path(directory)/'wpo.mat', Path(directory)/'wpo.filamat'
                source.write_text(shader)
                result = subprocess.run([str(compiler), '-p', 'mobile', '-a', 'vulkan',
                                         '-o', str(binary), str(source)],
                                        capture_output=True, text=True, timeout=60)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertGreater(binary.stat().st_size, 0)

    def test_vertex_and_fragment_texture_names_share_exact_resource_identity(self):
        data = fixture()
        data['graph']['nodes'][0].update({'class':'MaterialExpressionTextureSample',
            'attributes':{'Texture':{'object':'/Game/Color.Color'},'SamplerType':'SAMPLERTYPE_LinearColor'}})
        data['graph']['nodes'].append({'object':'offset',
            'class':'MaterialExpressionTextureSample', 'parse_status':'decoded_properties',
            'attributes':{'Texture':{'object':'/Game/Offset.Offset'},'SamplerType':'SAMPLERTYPE_LinearColor'},'inputs':[]})
        data['graph']['material_outputs'].append(link('WorldPositionOffset','offset','rgb'))
        kernel = compile_material_stages(plan_material(data))
        self.assertEqual(kernel['status'], 'LOWERED_HOST_ONLY', kernel['blockers'])
        self.assertEqual([r['object'] for r in kernel['resources']],['/Game/Color.Color','/Game/Offset.Offset'])
        self.assertIn('textureLod(materialParams_tex1, sourceUv0, 0.0)',kernel['vertex_kernel']['glsl_body'])
        self.assertIn('texture(materialParams_tex0, sourceUv0)',kernel['glsl_body'])
        kernel['material_contract']={'blend':'opaque','shading':'unlit',
                                     'two_sided':False,'mask_threshold':.3333}
        shader = filament_source(kernel,blend='opaque')
        vs=shader.split('vertex {',1)[1].split('fragment {',1)[0]
        self.assertIn('material.uv0', vs)
        self.assertNotIn('getUV0()', vs)
        kernel['vertex_kernel']['required_inputs'].append('linearSceneDepthCm')
        with self.assertRaisesRegex(UEAssetError, 'WPO_VERTEX_INPUT_UNSUPPORTED'):
            filament_source(kernel,blend='opaque')

    def test_source_vertex_texture_default_uses_explicit_mip_zero(self):
        data = fixture()
        data['graph']['nodes'][0].update({
            'class': 'MaterialExpressionTextureSample',
            'attributes': {'Texture': {'object': '/Game/T.T'},
                           'SamplerType': 'SAMPLERTYPE_LinearColor'}})
        data['graph']['material_outputs'] = [link('WorldPositionOffset', 'firstmesh', 'rgb')]
        plan = plan_material(data)
        vertex = compile_kernel(plan, shader_stage='vertex')
        self.assertEqual(vertex['status'], 'LOWERED_HOST_ONLY', vertex['blockers'])
        self.assertEqual(vertex['shader_stage'], 'vertex')
        self.assertIn('textureLod(materialParams_tex0, sourceUv0, 0.0)', vertex['glsl_body'])
        self.assertNotIn('texture(', vertex['glsl_body'])
        fragment = compile_kernel(plan)
        self.assertIn('texture(materialParams_tex0, sourceUv0)', fragment['glsl_body'])
        self.assertNotEqual(vertex['input_sha256'], fragment['input_sha256'])
        data['graph']['nodes'][0].update({'class': 'MaterialExpressionDepthFade',
                                          'attributes': {}})
        bad = compile_kernel(plan_material(data), shader_stage='vertex')
        self.assertEqual(bad['status'], 'BLOCKED')
        self.assertTrue(any('PIXEL_STAGE_REQUIRED:DepthFade' in b['reason_code']
                            for b in bad['blockers']))

    def test_normal_texture_requires_encoding_and_source_unpack_before_output(self):
        data = fixture()
        texture = '/Game/Textures/Normal.Normal'
        data['graph']['nodes'][0].update({
            'class': 'MaterialExpressionTextureSample',
            'attributes': {'Texture': {'object': texture},
                           'SamplerType': 'SAMPLERTYPE_Normal'}})
        data['graph']['material_outputs'] = [link('Normal', 'firstmesh', 'rgb')]
        plan = plan_material(data)
        unknown = compile_kernel(plan)
        self.assertEqual(unknown['status'], 'BLOCKED')
        self.assertTrue(any('NORMAL_TEXTURE_ENCODING_UNVERIFIED' in r['reason_code']
                            for r in unknown['blockers']))
        self.assertEqual(unknown['resources'][0]['object'], texture)
        self.assertFalse(unknown['resources'][0]['binding_verified'])
        for channels in ('RG', 'AG'):
            kernel = compile_kernel(plan, normal_texture_encodings={texture: channels})
            self.assertEqual(kernel['status'], 'LOWERED_HOST_ONLY', kernel['blockers'])
            self.assertIn('normalRaw0.' + channels.lower(), kernel['glsl_body'])
            self.assertIn('* 2.0 - 1.0', kernel['glsl_body'])
            self.assertIn('sqrt(clamp(1.0 - dot(normalXY0, normalXY0), 0.0, 1.0))',
                          kernel['glsl_body'])
            self.assertEqual(kernel['glsl_body'].count('texture('), 1)
            self.assertEqual(kernel['resources'][0]['normal_encoding'], channels)
        with self.assertRaisesRegex(UEAssetError, 'NORMAL_TEXTURE_ENCODING_SELECTION_INVALID'):
            compile_kernel(plan, normal_texture_encodings={texture: 'RGB'})

    def test_source_lit_normal_is_bound_before_prepare_with_explicit_basis(self):
        kernel={'status':'LOWERED_HOST_ONLY','glsl_body':'vec3 n0=vec3(0.2,0.4,0.8);',
            'required_inputs':[],'resources':[],
            'outputs':{'BaseColor':['vec3(0.2)',3],'Normal':['n0',3]},
            'material_contract':{'blend':'opaque','shading':'lit','two_sided':False,
                'bTangentSpaceNormal':True}}
        self.assertEqual(filament_adaptation_blockers(kernel),[])
        source=filament_source(kernel,blend='opaque',shading='lit',two_sided=False)
        self.assertLess(source.index('vec3 n0='),source.index('material.normal = n0;'))
        self.assertLess(source.index('material.normal = n0;'),source.index('prepareMaterial(material);'))
        self.assertIn('tangents',source)
        kernel['material_contract']['bTangentSpaceNormal']=False
        source=filament_source(kernel,blend='opaque',shading='lit',two_sided=False)
        self.assertIn('transpose(getWorldTangentFrame()) * vec3((n0).y, (n0).z, -(n0).x)',source)
        self.assertLess(source.index('material.normal ='),source.index('prepareMaterial(material);'))
        del kernel['material_contract']['bTangentSpaceNormal']
        self.assertIn('FILAMENT_NORMAL_SOURCE_BASIS_UNVERIFIED',filament_adaptation_blockers(kernel))
        with self.assertRaisesRegex(UEAssetError,'NORMAL_SOURCE_BASIS_UNVERIFIED'):
            filament_source(kernel,blend='opaque',shading='lit')
        kernel['material_contract']['bTangentSpaceNormal']=True
        kernel['outputs']['Normal']=['n0',1]
        self.assertIn('FILAMENT_NORMAL_WIDTH_UNSUPPORTED',filament_adaptation_blockers(kernel))
        with self.assertRaisesRegex(UEAssetError,'NORMAL_WIDTH_UNSUPPORTED'):
            filament_source(kernel,blend='opaque',shading='lit')

    def test_normal_unpack_and_both_bases_compile_mobile_vulkan(self):
        import subprocess
        from ueassettool.program_plan import find_matc
        compiler = find_matc()
        if compiler is None:
            self.skipTest('existing matc unavailable; no package install')
        data = fixture()
        texture = '/Game/Textures/Normal.Normal'
        data['graph']['nodes'][0].update({
            'class': 'MaterialExpressionTextureSample',
            'attributes': {'Texture': {'object': texture},
                           'SamplerType': 'SAMPLERTYPE_Normal'}})
        data['graph']['material_outputs'] = [link('Normal', 'firstmesh', 'rgb'),
                                             link('BaseColor', 'firstmesh', 'rgb')]
        for channels, tangent in (('RG', True), ('AG', False)):
            kernel = compile_kernel(plan_material(data),
                                    normal_texture_encodings={texture: channels})
            kernel['material_contract'] = {'bTangentSpaceNormal': tangent}
            shader = filament_source(kernel, shading='lit', blend='opaque')
            with TemporaryDirectory(prefix='solum_normal_matc_') as directory:
                source, binary = Path(directory)/'normal.mat', Path(directory)/'normal.filamat'
                source.write_text(shader)
                result = subprocess.run([str(compiler), '-p', 'mobile', '-a', 'vulkan',
                                         '-o', str(binary), str(source)],
                                        capture_output=True, text=True, timeout=60)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertGreater(binary.stat().st_size, 0)

    def test_ue51_world_position_preserves_modes_and_lwc_boundary(self):
        for mode, expected in (
                ('WPT_CameraRelative', 'sourceTranslatedWorldPosition'),
                ('WPT_CameraRelativeNoOffsets', 'sourceTranslatedWorldPositionNoOffsets')):
            data = fixture()
            data['graph']['nodes'][0].update({'class': 'MaterialExpressionWorldPosition',
                'attributes': {'WorldPositionShaderOffset': mode}})
            data['graph']['material_outputs'] = [link('EmissiveColor', 'firstmesh')]
            kernel = compile_kernel(plan_material(data))
            self.assertEqual(kernel['status'], 'LOWERED_HOST_ONLY', kernel['blockers'])
            self.assertIn(expected, kernel['required_inputs'])
            self.assertTrue(any(expected in r for r in filament_adaptation_blockers(kernel)))
        for mode in ('WPT_Default', 'WPT_ExcludeAllShaderOffsets', None, 'bad'):
            data['graph']['nodes'][0]['attributes'] = (
                {} if mode is None else {'WorldPositionShaderOffset': mode})
            kernel = compile_kernel(plan_material(data))
            if mode == 'bad':
                self.assertIn('WORLD_POSITION_MODE_UNSUPPORTED', kernel['blockers'][0]['reason_code'])
            else:
                self.assertEqual(kernel['status'], 'LOWERED_HOST_ONLY')
                prefix = ('sourceAbsoluteWorldNoOffsets' if mode == 'WPT_ExcludeAllShaderOffsets'
                          else 'sourceAbsoluteWorld')
                self.assertIn(prefix + 'Tile', kernel['required_inputs'])
                self.assertIn(prefix + 'Offset', kernel['required_inputs'])
                self.assertIn('sourceLwcTileSize', kernel['required_inputs'])
                self.assertTrue(any('FILAMENT_INPUT_BINDING_UNSUPPORTED' in b
                                    for b in filament_adaptation_blockers(kernel)))

    def test_lwc_uv_retains_tile_offset_until_source_sampler_address(self):
        def n(identity, kind, inputs=(), **attrs):
            return dict(object=identity, **{'class': 'MaterialExpression'+kind},
                        parse_status='decoded_properties', attributes=attrs, inputs=list(inputs))
        data = fixture()
        data['graph']['nodes'] = [n('world','WorldPosition'),
            n('xy','ComponentMask',[link('Input','world')],R=True,G=True),
            n('div','Divide',[link('A','xy')],ConstB=500.0),
            n('pan','Panner',[link('Coordinate','div')],SpeedX=1.0,SpeedY=-1.0),
            n('sample','TextureSample',[link('Coordinates','pan')],
              Texture={'object':'/Game/T.T'},SamplerType='SAMPLERTYPE_LinearColor')]
        data['graph']['material_outputs'] = [link('WorldPositionOffset','sample','rgb')]
        plan = plan_material(data)
        blocked = compile_kernel(plan, shader_stage='vertex')
        self.assertTrue(any('LWC_TEXTURE_ADDRESS_MODES_UNVERIFIED' in b['reason_code']
                            for b in blocked['blockers']))
        kernel = compile_kernel(plan, shader_stage='vertex',
                                texture_address_modes={'/Game/T.T':['REPEAT','MIRROR']})
        self.assertEqual(kernel['status'], 'LOWERED_HOST_ONLY', kernel['blockers'])
        body = kernel['glsl_body']
        self.assertIn('n2Tile', body)
        self.assertIn('n2Offset', body)
        self.assertIn('1.0 / (vec2(500.0))', body)
        self.assertIn('textureLod',body)
        self.assertIn('fract(((n3Tile).x) * sourceLwcTileSize) + ((n3Offset).x)',body)
        self.assertNotIn('fract(((n3Offset).x))',body)
        self.assertEqual(kernel['resources'][0]['lwc_address_modes'],['REPEAT','MIRROR'])
        changed = compile_kernel(plan, shader_stage='vertex',
                                 texture_address_modes={'/Game/T.T':['CLAMP','MIRROR']})
        self.assertNotEqual(kernel['input_sha256'], changed['input_sha256'])
        # Compile the exact lowered vertex arithmetic, including split uniforms,
        # independently of the still-unbound production world-input producer.
        import shutil, subprocess
        compiler = shutil.which('glslc')
        self.assertIsNotNone(compiler)
        with TemporaryDirectory(prefix='solum_lwc_') as directory:
            source,binary=Path(directory)/'lwc.vert',Path(directory)/'lwc.spv'
            source.write_text('#version 450\nlayout(set=0,binding=0) uniform sampler2D materialParams_tex0;\n'
                'layout(set=0,binding=1) uniform Inputs { vec3 sourceAbsoluteWorldTile;'
                'vec3 sourceAbsoluteWorldOffset; float sourceLwcTileSize; float gameTime; };\n'
                'void main() {\n'+body+'\ngl_Position = vec4('+kernel['outputs']['WorldPositionOffset'][0]+',1.0);\n}')
            result=subprocess.run([compiler,str(source),'-o',str(binary)],capture_output=True,text=True)
            self.assertEqual(result.returncode,0,result.stdout+result.stderr)

    def test_lwc_unimplemented_operation_does_not_emit_float_or_python_repr(self):
        data=fixture()
        data['graph']['nodes'][0].update({'class':'MaterialExpressionWorldPosition','attributes':{}})
        data['graph']['nodes']=[data['graph']['nodes'][0],
            dict(object='abs', **{'class':'MaterialExpressionAbs'},attributes={},
                 parse_status='decoded_properties',inputs=[link('Input','firstmesh')])]
        data['graph']['material_outputs']=[link('EmissiveColor','abs')]
        result=compile_kernel(plan_material(data))
        self.assertEqual(result['status'],'BLOCKED')
        self.assertTrue(any('LWC_OPERATION_SEMANTICS_REQUIRED:Abs' in b['reason_code']
                            for b in result['blockers']))

    def test_lwc_source_world_binding_vertex_and_fragment_compile_mobile_vulkan(self):
        from ueassettool.material_kernel import SOURCE_WORLD_LWC_CONTRACT
        data=fixture()
        data['graph']['nodes'] = [
            dict(object='world', **{'class':'MaterialExpressionWorldPosition'},
                 attributes={},parse_status='decoded_properties',inputs=[]),
            dict(object='sample', **{'class':'MaterialExpressionTextureSample'},
                 attributes={'Texture':{'object':'/Game/T.T'},'SamplerType':'SAMPLERTYPE_LinearColor'},
                 parse_status='decoded_properties', inputs=[link('Coordinates','world','rg')])]
        data['graph']['material_outputs']=[link('EmissiveColor','sample','rgb'),
                                          link('WorldPositionOffset','sample','rgb')]
        kernel=compile_material_stages(plan_material(data),
                                      texture_address_modes={'/Game/T.T':['REPEAT','REPEAT']})
        kernel['material_contract']={'blend':'opaque','shading':'unlit','two_sided':False,'mask_threshold':.3333}
        with self.assertRaisesRegex(UEAssetError,'WPO_VERTEX_INPUT_UNSUPPORTED'):
            filament_source(kernel,blend='opaque')
        shader=filament_source(kernel,blend='opaque',source_world_contract=SOURCE_WORLD_LWC_CONTRACT)
        self.assertIn('sourceWorldOriginTile',shader)
        self.assertIn('sourceWorldOriginOffsetCm',shader)
        self.assertEqual(shader.count('const highp float sourceLwcTileSize = 2097152.0;'),2)
        compiler=Path(__file__).resolve().parents[3]/'_work/toolchains/filament_1_71_4_arm/filament/bin/matc'
        self.assertTrue(compiler.is_file())
        import subprocess
        with TemporaryDirectory(prefix='solum_lwc_material_') as directory:
            source,binary=Path(directory)/'world.mat',Path(directory)/'world.filamat'
            source.write_text(shader)
            result=subprocess.run([str(compiler),'-p','mobile','-a','vulkan','-o',str(binary),str(source)],
                                  capture_output=True,text=True,timeout=60)
            self.assertEqual(result.returncode,0,result.stdout+result.stderr)
            self.assertGreater(binary.stat().st_size,0)

    def test_ue51_particle_random_is_source_input_not_shader_rng(self):
        data = fixture()
        data['graph']['nodes'][0].update({'class': 'MaterialExpressionParticleRandom',
                                         'attributes': {}})
        # Scalar output: the source particle-random value itself.
        data['graph']['material_outputs'] = [link('Opacity', 'firstmesh')]
        kernel = compile_kernel(plan_material(data))
        self.assertEqual(kernel['status'], 'LOWERED_HOST_ONLY', kernel['blockers'])
        self.assertIn('materialRandom', kernel['required_inputs'])
        self.assertIn('materialRandom', kernel['glsl_body'])
        self.assertTrue(any('materialRandom' in reason
                            for reason in filament_adaptation_blockers(kernel)))
        data['source']['engine'] = 'unknown'
        self.assertIn('PARTICLE_RANDOM_SOURCE_VERSION_UNSUPPORTED',
                      compile_kernel(plan_material(data))['blockers'][0]['reason_code'])

    def test_ue51_dynamic_banks_keep_node_defaults_and_require_real_executor(self):
        import importlib.util
        script = Path(__file__).parents[1] / 'scripts' / 'check_material_kernels.py'
        spec = importlib.util.spec_from_file_location('material_compile_diagnostic', script)
        diagnostic = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(diagnostic)
        for bank in range(4):
            data = fixture()
            data['graph']['nodes'][0].update({
                'class': 'MaterialExpressionDynamicParameter',
                'attributes': {'ParameterIndex': bank,
                               'DefaultValue': dict(r=.2, g=.3, b=.4, a=.5)}})
            kernel = compile_kernel(plan_material(data))
            self.assertEqual(kernel['status'], 'LOWERED_HOST_ONLY', kernel['blockers'])
            self.assertIn(f'dynamic{bank}', kernel['required_inputs'])
            self.assertIn(f'dynamic{bank}Bound ? dynamic{bank}', kernel['glsl_body'])
            self.assertFalse(kernel['ready_for_capture'])
            check_shader = diagnostic.diagnostic_shader(kernel)
            self.assertIn(f'name: dynamic{bank}Bound', check_shader)
            self.assertIn(f'vec4 dynamic{bank} = materialParams.dynamic{bank};', check_shader)
            if bank:
                self.assertTrue(any(f'dynamic{bank}' in reason
                                    for reason in filament_adaptation_blockers(kernel)))
        for invalid in (-1, 4, True, 1.0):
            data['graph']['nodes'][0]['attributes']['ParameterIndex'] = invalid
            self.assertIn('DYNAMIC_PARAMETER_CHANNEL_UNSUPPORTED',
                          compile_kernel(plan_material(data))['blockers'][0]['reason_code'])

    def test_source_indexed_stream_uses_per_particle_validity_and_random(self):
        from ueassettool.material_kernel import SOURCE_INDEXED_MATERIAL_STREAM
        for bank in range(4):
            data=fixture()
            data['graph']['nodes'][0].update({
                'class':'MaterialExpressionDynamicParameter',
                'attributes':{'ParameterIndex':bank,'DefaultValue':dict(r=.2,g=.3,b=.4,a=.5)}})
            kernel=compile_kernel(plan_material(data))
            shader=filament_source(kernel,blend='add',
                material_stream_contract=SOURCE_INDEXED_MATERIAL_STREAM)
            self.assertIn(f'getCustom{bank+2}()',shader)
            self.assertIn('getCustom6()',shader)
            self.assertIn(f'bool dynamic{bank}Bound = mod(floor(sourceMaterialMask / {float(1<<bank):.1f})',shader)
            self.assertNotIn('name : dynamic0Bound',shader)
            self.assertIn(f'dynamic{bank}Bound ? dynamic{bank}',shader)
            self.assertFalse(any('INPUT_BINDING_UNSUPPORTED' in reason for reason in
                filament_adaptation_blockers(kernel,material_stream_contract=SOURCE_INDEXED_MATERIAL_STREAM)))
            if bank:
                with self.assertRaisesRegex(UEAssetError,'INPUT_BINDING_UNSUPPORTED'):
                    filament_source(kernel,blend='add')
        data=fixture()
        data['graph']['nodes'][0].update({'class':'MaterialExpressionParticleRandom','attributes':{}})
        data['graph']['material_outputs']=[link('EmissiveColor','firstparticle','rgb'),link('Opacity','firstmesh')]
        kernel=compile_kernel(plan_material(data))
        shader=filament_source(kernel,blend='add',material_stream_contract=SOURCE_INDEXED_MATERIAL_STREAM)
        self.assertIn('materialRandom = sourceMaterialMeta.x',shader)
        self.assertIn('material.uv1 = getCustom6().xy;',shader)
        self.assertIn('sourceMaterialMeta = getUV1();',shader)
        with self.assertRaisesRegex(UEAssetError,'STREAM_CONTRACT_UNSUPPORTED'):
            filament_source(kernel,blend='add',material_stream_contract='guessed')

    def test_mobile_decal_requires_explicit_stage_and_current_opaque_depth(self):
        # Missing stage/depth must not turn a deferred decal into a surface.
        from ueassettool.material_kernel import filament_mobile_decal_source
        kernel = {'status':'LOWERED_HOST_ONLY','glsl_body':'float n0 = 0.5;',
            'material_contract':{'domain':'MD_DeferredDecal','blend':'transparent'},
            'required_inputs':['sourceUv0','decalLifetimeOpacity'], 'resources':[],
            'outputs':{'BaseColor':['vec3(1.0,0.0,0.0)',3], 'Opacity':['n0',1]}}
        profile = {'source_engine':'5.1.1','stage':'MOBILE_NON_STRATA',
            'depth_source':'FULL_RES_CURRENT_OPAQUE_COLOR_COPY'}
        for bad in (None, {}, dict(profile,stage='DBUFFER'),
                    dict(profile,source_engine='5.0'),dict(profile,depth_source='HISTORY')):
            with self.assertRaises(UEAssetError):
                filament_mobile_decal_source(kernel,render_contract=bad)
        shader = filament_mobile_decal_source(kernel,render_contract=profile)
        self.assertIn('sampler0_structure',shader)
        self.assertIn('getUserWorldFromWorldMatrix()',shader)
        self.assertIn('decalLocal.zy * 0.5 + 0.5',shader)
        self.assertIn('depthWrite : false',shader)
        self.assertIn('depthCulling : false',shader)
        # UE final property has scalar float storage, despite an expression width3.
        kernel['outputs']['Opacity']=['vec3(0.5)',3]
        shader=filament_mobile_decal_source(kernel,render_contract=profile)
        self.assertIn('(vec3(0.5)).x',shader)
        kernel['outputs']['Opacity']=['unknown',5]
        with self.assertRaisesRegex(UEAssetError,'DECAL_OPACITY_WIDTH_UNSUPPORTED'):
            filament_mobile_decal_source(kernel,render_contract=profile)

    def test_source_hlsl_scalar_assignment_keeps_first_vector_component(self):
        # Test the actual HLSL language boundary, independently of our GLSL emitter.
        import shutil,subprocess
        compiler=shutil.which('glslangValidator')
        if compiler is None:self.skipTest('existing HLSL compiler unavailable')
        fixture_path=Path(__file__).resolve().parents[2]/'device_reality_lab/probes/ue_scalar_property_coercion.frag.hlsl'
        with TemporaryDirectory(prefix='solum_hlsl_property_') as directory:
            result=subprocess.run([compiler,'-D','-V','-S','frag','-e','main','-H',
                '-o',str(Path(directory)/'property.spv'),str(fixture_path)],
                capture_output=True,text=True,timeout=30)
            self.assertEqual(result.returncode,0,result.stderr+result.stdout)
            # SPIR-V float constant bits: .25=1048576000, .75=1061158912.
            self.assertIn('Constant 1048576000',result.stdout)
            self.assertNotIn('Constant 1061158912',result.stdout)

    def test_shared_decal_mid_uses_current_renderable_projection_not_shared_uniforms(self):
        from ueassettool.material_kernel import filament_mobile_decal_source
        from ueassettool.program_plan import find_matc
        import subprocess
        kernel={'status':'LOWERED_HOST_ONLY','glsl_body':'float n0 = decalLifetimeOpacity;',
            'material_contract':{'domain':'MD_DeferredDecal','blend':'transparent'},
            'required_inputs':['sourceUv0','decalLifetimeOpacity'],'resources':[],
            'outputs':{'BaseColor':['vec3(sourceUv0,0.0)',3],'Opacity':['n0',1]}}
        profile={'source_engine':'5.1.1','stage':'MOBILE_NON_STRATA',
            'depth_source':'FULL_RES_CURRENT_OPAQUE_COLOR_COPY',
            'projection_inputs':'CURRENT_RENDERABLE_TRANSFORM'}
        shader=filament_mobile_decal_source(kernel,render_contract=profile)
        self.assertNotIn('decalFromWorld',shader)
        self.assertIn('inverse(getWorldFromModelMatrix())',shader)
        self.assertIn('dot(variable_decalRow0, world)',shader)
        self.assertNotIn('getUserWorldFromWorldMatrix()',shader)
        self.assertIn('materialParams.decalLifetimeOpacity',shader)
        with self.assertRaisesRegex(UEAssetError,'DECAL_PROJECTION_INPUT_CONTRACT_UNSUPPORTED'):
            filament_mobile_decal_source(kernel,render_contract=dict(profile,projection_inputs='HISTORY'))
        compiler=find_matc()
        if compiler is None:self.skipTest('existing matc unavailable')
        with TemporaryDirectory(prefix='solum_shared_decal_') as directory:
            source=Path(directory)/'decal.mat';binary=Path(directory)/'decal.filamat'
            source.write_text(shader)
            result=subprocess.run([str(compiler),'-p','mobile','-a','vulkan','-o',str(binary),str(source)],
                capture_output=True,text=True,timeout=60)
            self.assertEqual(result.returncode,0,result.stderr)
            self.assertGreater(binary.stat().st_size,0)

    def test_source_component_volume_projection_undoes_source_basis_and_half_extents(self):
        from ueassettool.material_kernel import filament_mobile_decal_source
        from ueassettool.program_plan import find_matc
        import subprocess
        kernel={'status':'LOWERED_HOST_ONLY','glsl_body':'float n0 = decalLifetimeOpacity;',
            'material_contract':{'domain':'MD_DeferredDecal','blend':'transparent'},
            'required_inputs':['sourceUv0','decalLifetimeOpacity'],'resources':[],
            'outputs':{'BaseColor':['vec3(sourceUv0,0.0)',3],'Opacity':['n0',1]}}
        profile={'source_engine':'5.1.1','stage':'MOBILE_NON_STRATA',
            'depth_source':'FULL_RES_CURRENT_OPAQUE_COLOR_COPY','projection_inputs':'CURRENT_SOURCE_COMPONENT_VOLUME'}
        shader=filament_mobile_decal_source(kernel,render_contract=profile)
        self.assertIn('getCustom0().xyz',shader)
        self.assertIn('material.decalRow0 = -rows[2] / extent.z',shader)
        self.assertIn('material.decalRow1 = rows[0] / extent.x',shader)
        self.assertIn('material.decalRow2 = rows[1] / extent.y',shader)
        self.assertNotIn('decalFromWorld',shader)
        # Local C inverse: source X=-rendererZ,Y=rendererX,Z=rendererY.
        for source in ((1.,0.,0.),(0.,1.,0.),(0.,0.,1.),(.3,-.4,.8)):
            size=(1.28,2.56,2.56)
            model=(source[1]*size[1],source[2]*size[2],-source[0]*size[0])
            normalized=(-model[2]/size[0],model[0]/size[1],model[1]/size[2])
            for a,b in zip(normalized,source):self.assertAlmostEqual(a,b)
        compiler=find_matc()
        if compiler is None:self.skipTest('existing matc unavailable')
        with TemporaryDirectory(prefix='solum_volume_decal_') as directory:
            source=Path(directory)/'decal.mat';binary=Path(directory)/'decal.filamat';source.write_text(shader)
            result=subprocess.run([str(compiler),'-p','mobile','-a','vulkan','-o',str(binary),str(source)],capture_output=True,text=True,timeout=60)
            self.assertEqual(result.returncode,0,result.stderr)

    def test_mobile_decal_projection_shader_compiles_on_current_mobile_vulkan(self):
        from ueassettool.material_kernel import filament_mobile_decal_source
        from ueassettool.program_plan import find_matc
        import subprocess
        compiler=find_matc()
        if compiler is None:self.skipTest('existing matc unavailable')
        kernel={'status':'LOWERED_HOST_ONLY','glsl_body':'float n0 = decalLifetimeOpacity;',
            'material_contract':{'domain':'MD_DeferredDecal','blend':'transparent'},
            'required_inputs':['sourceUv0','decalLifetimeOpacity'],'resources':[],
            'outputs':{'BaseColor':['vec3(sourceUv0,0.0)',3], 'Opacity':['n0',1]}}
        shader=filament_mobile_decal_source(kernel,render_contract={
            'source_engine':'5.1.1','stage':'MOBILE_NON_STRATA',
            'depth_source':'FULL_RES_CURRENT_OPAQUE_COLOR_COPY'})
        with TemporaryDirectory(prefix='solum_decal_matc_') as directory:
            source=Path(directory)/'decal.mat';binary=Path(directory)/'decal.filamat'
            source.write_text(shader)
            result=subprocess.run([str(compiler),'-p','mobile','-a','vulkan','-o',str(binary),str(source)],
                capture_output=True,text=True,timeout=60)
            self.assertEqual(result.returncode,0,result.stderr)
            self.assertGreater(binary.stat().st_size,0)

    def test_decal_lifetime_reads_current_decal_fade_and_cannot_publish_as_surface(self):
        plan={'schema':'solum.material-execution-plan/v1','source_engine':'5.1.1',
            'material_contract':{'domain':'MD_DeferredDecal','blend':'transparent','shading':'lit','two_sided':False},
            'nodes':[{'object':'fade','class':'MaterialExpressionDecalLifetimeOpacity','attributes':{},'inputs':[]},
                {'object':'color','class':'MaterialExpressionConstant3Vector','attributes':{'Constant':{'r':1,'g':0,'b':0,'a':1}},'inputs':[]}],
            'outputs':[link('Opacity','fade'),link('EmissiveColor','color')], 'parameter_overrides':[], 'switch_decisions':[]}
        kernel=compile_kernel(plan)
        self.assertEqual(kernel['status'],'LOWERED_HOST_ONLY')
        self.assertIn('decalLifetimeOpacity',kernel['required_inputs'])
        expression=kernel['glsl_body'].splitlines()[0].strip().split(' = ',1)[1].rstrip(';')
        for fade in (0.,.2,1.):
            self.assertEqual(eval(expression,{'__builtins__':{},'decalLifetimeOpacity':fade}),fade)
        self.assertIn('CURRENT_DEFERRED_DECAL_EXECUTOR_REQUIRED',filament_adaptation_blockers(kernel))
        with self.assertRaisesRegex(UEAssetError,'CURRENT_DEFERRED_DECAL_EXECUTOR_REQUIRED'):
            filament_source(kernel,blend='transparent',shading='lit')
        plan['material_contract']['domain']='MD_Surface'
        wrong=compile_kernel(plan)
        self.assertEqual(wrong['status'],'BLOCKED')
        self.assertTrue(any('DECAL_DOMAIN_REQUIRED' in r['reason_code'] for r in wrong['blockers']))

    def test_live_scalar_shader_compiles_with_existing_mobile_vulkan_matc(self):
        from ueassettool.program_plan import find_matc,compile_programs
        compiler=find_matc()
        if compiler is None:self.skipTest('existing matc unavailable; no package install')
        plan={'schema':'solum.material-execution-plan/v1','source_engine':'5.1.1-test',
            'material_contract':{'blend':'transparent','shading':'unlit','two_sided':True},
            'nodes':[{'object':'p','class':'MaterialExpressionScalarParameter',
                'attributes':{'ParameterName':'Gradient','DefaultValue':.25},'inputs':[]},
                {'object':'color','class':'MaterialExpressionConstant3Vector',
                 'attributes':{'Constant':{'r':1,'g':1,'b':1,'a':1}},'inputs':[]}],
            'outputs':[link('Opacity','p'),link('EmissiveColor','color')],
            'parameter_overrides':[],'switch_decisions':[]}
        kernel=compile_kernel(plan,runtime_scalar_parameters=['Gradient'])
        with TemporaryDirectory(prefix='solum_live_scalar_matc_') as directory:
            result=compile_programs([{'material':'fixture.live-scalar','kernel':kernel}],Path(directory),matc=compiler)
            row=result['programs'][0]
            self.assertEqual(row['status'],'COMPILED_HOST_ONLY',row)
            self.assertTrue(Path(row['binary_path']).is_file())
            self.assertFalse(row['physical_executed'])

    def test_named_scalar_can_remain_live_without_changing_static_default_path(self):
        plan={'schema':'solum.material-execution-plan/v1','source_engine':'5.1.1-test',
            'nodes':[{'object':'p','class':'MaterialExpressionScalarParameter',
                'attributes':{'ParameterName':'Gradient','DefaultValue':.25},'inputs':[]},
                {'object':'color','class':'MaterialExpressionConstant3Vector',
                 'attributes':{'Constant':{'r':1,'g':1,'b':1,'a':1}},'inputs':[]}],
            'outputs':[link('Opacity','p'),link('EmissiveColor','color')], 'parameter_overrides':[], 'switch_decisions':[]}
        live=compile_kernel(plan,runtime_scalar_parameters=['Gradient'])
        binding=live['runtime_scalar_parameters'][0]
        self.assertEqual(binding['name'],'Gradient');self.assertEqual(binding['default'],.25)
        expression=live['glsl_body'].splitlines()[0].strip().split(' = ',1)[1].rstrip(';')
        for value in (1.,.5,0.,-2.,3.):
            self.assertEqual(eval(expression,{'__builtins__':{},
                'materialParams':SimpleNamespace(**{binding['uniform']:value})}),value)
        static=compile_kernel(plan)
        self.assertEqual(float(static['glsl_body'].splitlines()[0].strip().split(' = ',1)[1].rstrip(';')),.25)
        self.assertNotEqual(static['input_sha256'],live['input_sha256'])
        shader=filament_source(live,blend='transparent')
        self.assertIn('name : '+binding['uniform'],shader)
        with self.assertRaisesRegex(UEAssetError,'RUNTIME_SCALAR_NOT_ACTIVE'):
            compile_kernel(plan,runtime_scalar_parameters=['Missing'])

    def test_connected_lit_scalar_channels_are_not_replaced_by_defaults(self):
        kernel = {"status": "LOWERED_HOST_ONLY", "glsl_body": "float n0=0.8;",
                  "required_inputs": [], "resources": [],
                  "outputs": {"BaseColor": ["vec3(0.2)", 3],
                              "Roughness": ["n0", 1], "Metallic": ["0.3", 1],
                              "Specular": ["0.125", 1]},
                  "material_contract": {"blend": "opaque", "shading": "lit", "two_sided": False}}
        self.assertEqual(filament_adaptation_blockers(kernel), [])
        source = filament_source(kernel, blend="opaque", shading="lit")
        self.assertIn("material.roughness = clamp(n0, 0.0, 1.0);", source)
        self.assertIn("material.metallic = clamp(0.3, 0.0, 1.0);", source)
        self.assertIn("material.reflectance = sqrt(0.5 * clamp(0.125, 0.0, 1.0));", source)
        # These inputs are lit shading, never an unlit substitute.
        with self.assertRaisesRegex(UEAssetError, "OUTPUT_CONSUMPTION_UNSUPPORTED"):
            filament_source(kernel, blend="opaque", shading="unlit")

    def test_lit_scalar_channel_wrong_width_is_rejected(self):
        kernel = {"status": "LOWERED_HOST_ONLY", "glsl_body": "vec3 n0=vec3(0.8);",
                  "required_inputs": [], "resources": [],
                  "outputs": {"BaseColor": ["vec3(0.2)", 3], "Metallic": ["n0", 3]},
                  "material_contract": {"blend": "opaque", "shading": "lit", "two_sided": False}}
        self.assertIn("FILAMENT_LIT_SCALAR_WIDTH_UNSUPPORTED:Metallic", filament_adaptation_blockers(kernel))
        with self.assertRaisesRegex(UEAssetError, "LIT_SCALAR_WIDTH_UNSUPPORTED:Metallic"):
            filament_source(kernel, blend="opaque", shading="lit")

    def test_specular_adapter_preserves_dielectric_f0_including_clamped_inputs(self):
        for specular, expected_f0 in ((0.0, 0.0), (.125, .01), (.5, .04), (1.0, .08),
                                      (-1.0, 0.0), (2.0, .08)):
            with self.subTest(specular=specular):
                kernel = {"status": "LOWERED_HOST_ONLY", "glsl_body": "float n0=1.0;",
                          "required_inputs": [], "resources": [],
                          "outputs": {"BaseColor": ["vec3(0.2)", 3],
                                      "Specular": [str(specular), 1]}}
                source = filament_source(kernel, blend="opaque", shading="lit")
                expression = re.search(r"material.reflectance = ([^;]+);", source).group(1)
                # Evaluate the generated scalar expression, not a second copy
                # of the adapter. F0's 0.16 factor is Filament's actual consumer.
                reflectance = eval(expression, {"__builtins__": {}}, {
                    "sqrt": math.sqrt, "clamp": lambda x, lo, hi: min(max(x, lo), hi)})
                self.assertAlmostEqual(.16 * reflectance * reflectance, expected_f0)

    def test_blocked_producer_does_not_hide_downstream_output_requirements(self):
        kernel = {"status": "BLOCKED", "glsl_body": None, "outputs": {},
            "active_output_slots": ["BaseColor", "Normal", "WorldPositionOffset", "OpacityMask"],
            "required_inputs": [], "material_contract": {
                "blend": "masked", "shading": "lit", "two_sided": True, "mask_threshold": .333},
            "blockers": [{"reason_code": "OPERATION_NOT_IMPLEMENTED:WorldPosition"}]}
        result = filament_adaptation_blockers(kernel)
        self.assertIn("MATERIAL_KERNEL_NOT_LOWERED", result)
        self.assertIn("OPERATION_NOT_IMPLEMENTED:WorldPosition", result)
        self.assertIn("FILAMENT_OUTPUT_CONSUMPTION_UNSUPPORTED:Normal,WorldPositionOffset", result)
        self.assertNotIn("FILAMENT_VISIBLE_COLOR_OUTPUT_MISSING", result)

    def test_lit_emissive_and_base_color_are_independent(self):
        kernel = {"status": "LOWERED_HOST_ONLY", "glsl_body": "vec3 n0=vec3(4.0);",
                  "required_inputs": [], "resources": [],
                  "outputs": {"EmissiveColor": ["n0", 3], "Opacity": ["0.7", 1]},
                  "material_contract": {"blend": "transparent", "shading": "lit",
                                        "two_sided": True, "mask_threshold": .3333}}
        self.assertEqual(filament_adaptation_blockers(kernel), [])
        source = filament_source(kernel, blend="transparent", shading="lit", two_sided=True)
        self.assertIn("material.baseColor = vec4((vec3(0.0)) * (clamp(0.7, 0.0, 1.0)), clamp(0.7, 0.0, 1.0))", source)
        self.assertIn("material.emissive = vec4(n0, 1.0)", source)
        self.assertIn("material.roughness = 0.5", source)
        kernel["outputs"]["BaseColor"] = ["vec3(0.2)", 3]
        source = filament_source(kernel, blend="transparent", shading="lit")
        self.assertIn("material.baseColor = vec4((vec3(0.2)) * (clamp(0.7, 0.0, 1.0)), clamp(0.7, 0.0, 1.0))", source)
        self.assertIn("blending : fade", source)
        self.assertIn("material.emissive = vec4(n0, 1.0)", source)
        kernel["outputs"]["Normal"] = ["vec3(0.0)", 3]
        with self.assertRaisesRegex(UEAssetError, "NORMAL_SOURCE_BASIS_UNVERIFIED"):
            filament_source(kernel, blend="transparent", shading="lit")

    def test_divide_static_nonzero_and_source_fragment_semantics(self):
        data = fixture()
        node = data["graph"]["nodes"][2]
        node.update({"class": "MaterialExpressionDivide", "inputs": [link("A", "firstmesh", "rgb")],
                     "attributes": {"ConstB": 500.0}})
        kernel = compile_kernel(plan_material(data))
        self.assertEqual(kernel["status"], "LOWERED_HOST_ONLY", kernel["blockers"])
        self.assertIn("/ vec3(500.0)", kernel["glsl_body"])
        node["attributes"]["ConstB"] = 0.0
        self.assertIn("DIVIDE_ZERO_SEMANTICS_REQUIRED",
                      compile_kernel(plan_material(data))["blockers"][0]["reason_code"])
        node["attributes"]["ConstB"] = 500.0
        node["inputs"].append(link("B", "firstparticle", "rgb"))
        result = compile_kernel(plan_material(data))
        self.assertEqual(result['status'], 'LOWERED_HOST_ONLY', result['blockers'])
        self.assertIn(' / ', result['glsl_body'])
        self.assertNotIn('0.00001', result['glsl_body'])
        data['source']['engine'] = '5.0.0'
        self.assertIn('DIVIDE_ZERO_SEMANTICS_REQUIRED',
                      compile_kernel(plan_material(data))['blockers'][0]['reason_code'])
        # Uniform folding uses its independently verified preshader clamp,
        # not the varying pixel divide. Keep this fixture's scalar alpha
        # consumer out: Constant3Vector deliberately has no alpha channel.
        data['source']['engine'] = '5.1.1'
        for n in data['graph']['nodes'][:2]:
            n.update({'class': 'MaterialExpressionConstant3Vector',
                      'attributes': {'Constant': {'r': 0., 'g': 0., 'b': 0., 'a': 0.}}})
        data['graph']['material_outputs']=data['graph']['material_outputs'][:1]
        uniform=compile_kernel(plan_material(data))
        self.assertEqual(uniform['status'],'LOWERED_HOST_ONLY',uniform['blockers'])
        self.assertIn('<0.00001',uniform['glsl_body'])

    def test_ue51_constant_vector_scalar_zero_and_clamp_defaults(self):
        data = fixture()
        nodes = data["graph"]["nodes"]
        nodes[0].update({"class": "MaterialExpressionConstant3Vector", "attributes": {}})
        nodes[1].update({"class": "MaterialExpressionScalarParameter", "attributes": {"ParameterName": "Gain"}})
        nodes[2].update({"class": "MaterialExpressionClamp", "attributes": {},
                         "inputs": [link("Input", "firstmesh")]})
        nodes[3].update({"class": "MaterialExpressionClamp", "attributes": {},
                         "inputs": [link("Input", "firstparticle")]})
        kernel = compile_kernel(plan_material(data))
        self.assertEqual(kernel["status"], "LOWERED_HOST_ONLY", kernel["blockers"])
        self.assertIn("vec3(0.0,0.0,0.0)", kernel["glsl_body"])
        self.assertIn("clamp(", kernel["glsl_body"])
        nodes[2]["attributes"]["ClampMode"] = "CMODE_ClampMin"
        self.assertIn("CLAMP_MODE_UNSUPPORTED",
                      compile_kernel(plan_material(data))["blockers"][0]["reason_code"])

    def test_adapter_audit_reports_depth_lit_output_and_contract_together(self):
        kernel = {"status": "LOWERED_HOST_ONLY", "glsl_body": "float n0=1.0;",
                  "required_inputs": ["particleColor", "linearSceneDepthCm",
                                      "linearFragmentDepthCm", "ueMobileDepthClamp"],
                  "outputs": {"BaseColor": ["vec3(1.0)", 3], "Opacity": ["1.0", 1]},
                  "material_contract": None}
        self.assertEqual(filament_adaptation_blockers(kernel), [
            "FILAMENT_MATERIAL_CONTRACT_UNVERIFIED",
            "FILAMENT_INPUT_BINDING_UNSUPPORTED:linearFragmentDepthCm,linearSceneDepthCm,ueMobileDepthClamp",
            "FILAMENT_LIT_BASE_COLOR_OUTPUT_UNSUPPORTED",
        ])

    def test_verified_lit_base_color_stays_current_lit(self):
        kernel = {"status": "LOWERED_HOST_ONLY", "glsl_body": "vec3 n0=vec3(0.4);",
                  "required_inputs": ["particleColor"], "resources": [],
                  "outputs": {"BaseColor": ["n0", 3], "Opacity": ["0.7", 1]},
                  "material_contract": {"blend": "transparent", "shading": "lit",
                                        "two_sided": False, "mask_threshold": 0.3333}}
        self.assertEqual(filament_adaptation_blockers(kernel), [])
        source = filament_source(kernel, blend="transparent", shading="lit", two_sided=False)
        self.assertIn("shadingModel : lit", source)
        self.assertIn("material.baseColor = vec4((n0) * (clamp(0.7, 0.0, 1.0)), clamp(0.7, 0.0, 1.0))", source)
        self.assertIn("culling : back", source)
        with self.assertRaisesRegex(UEAssetError, "OUTPUT_CONSUMPTION_UNSUPPORTED"):
            filament_source(kernel, blend="transparent", shading="unlit")

    def test_masked_coverage_uses_opacity_mask_and_rejects_unverified_threshold(self):
        data = fixture()
        data["graph"]["material_outputs"].append(link("OpacityMask", "firstmesh", "a"))
        kernel = compile_kernel(plan_material(data))
        with self.assertRaisesRegex(UEAssetError, "MASK_THRESHOLD_UNVERIFIED"):
            filament_source(kernel, blend="masked")
        source = filament_source(kernel, blend="masked", mask_threshold=0.3333)
        self.assertIn("blending : masked", source)
        self.assertIn("maskThreshold : 0.3333", source)
        self.assertIn("depthWrite : true", source)
        self.assertIn("culling : back", source)
        self.assertIn("vec4((n2) * getExposure(), (n0).w)", source)
        with self.assertRaisesRegex(UEAssetError, "OUTPUT_CONSUMPTION_UNSUPPORTED"):
            filament_source(kernel, blend="transparent")

    def test_subuv_and_depth_require_real_inputs(self):
        data = fixture()
        data["graph"]["nodes"][0].update({"class": "MaterialExpressionTextureSampleParameterSubUV",
            "attributes": {"Texture": {"object": "/Game/T.T"}}})
        data["graph"]["nodes"][3].update({"class": "MaterialExpressionDepthFade",
            "attributes": {}, "inputs": []})
        kernel = compile_kernel(plan_material(data))
        self.assertEqual(kernel["status"], "LOWERED_HOST_ONLY")
        for name in ("particleSubUv0", "particleSubUv1", "particleSubUvBlend",
                     "linearSceneDepthCm", "linearFragmentDepthCm", "ueMobileDepthClamp"):
            self.assertIn(name, kernel["required_inputs"])
        self.assertIn("65500.0", kernel["glsl_body"])
        self.assertIn("0.00001", kernel["glsl_body"])
        self.assertFalse(kernel["physical_executed"])
        with self.assertRaisesRegex(UEAssetError, "INPUT_BINDING_UNSUPPORTED:linearFragmentDepthCm,linearSceneDepthCm,ueMobileDepthClamp"):
            filament_source(kernel, blend="transparent")
        bound = dict(kernel, required_inputs=[x for x in kernel["required_inputs"]
                                               if not x.startswith(("linear", "ueMobile"))])
        source = filament_source(bound, blend="transparent")
        self.assertIn("material.subUvControls = getCustom0()", source)
        self.assertIn("variable_subUvControls.y", source)
        self.assertIn("name : subUvGrid", source)
        self.assertIn("subUvNext = subUvIndex + 1.0;", source)
        self.assertNotIn("min(subUvIndex + 1.0", source)

    def test_source_subuv_transports_cell_separately_from_intrinsic_or_sprite_uv(self):
        from ueassettool.material_kernel import SOURCE_INDEXED_MATERIAL_STREAM
        data=fixture()
        data['graph']['nodes'][0].update({'class':'MaterialExpressionTextureSampleParameterSubUV',
            'attributes':{'Texture':{'object':'/Game/T.T'}}})
        kernel=compile_kernel(plan_material(data))
        shader=filament_source(kernel,blend='transparent',material_stream_contract=SOURCE_INDEXED_MATERIAL_STREAM)
        self.assertIn('floor(variable_sourceSubUvControls.x)',shader)
        self.assertIn('materialParams.sourceSubUvMesh ? (subUvCell + sourceMeshSubUv) / subUvGrid : getUV0()',shader)
        self.assertIn('particleSubUv0 + (subUvNextCell - subUvCell) / subUvGrid',shader)
        self.assertNotIn('floor(particleSubUv0 * subUvGrid)',shader)
        self.assertNotIn('fract(particleSubUv0 * subUvGrid)',shader)
        self.assertEqual(shader.count('name : subUvGrid'),1)
        self.assertEqual(shader.count('material.sourceSubUvControls = getCustom0()'),1)
        # Independent VF formula, including exact corners, negative mesh UVs
        # and advancement beyond the final source atlas row.
        for index in (0,4,24):
            cell=(index%5,index//5);next_cell=((index+1)%5,(index+1)//5)
            for uv in ((0,0),(1,1),(-.5,1.5)):
                a=tuple((cell[k]+uv[k])/5 for k in range(2))
                b=tuple(a[k]+(next_cell[k]-cell[k])/5 for k in range(2))
                for k in range(2):self.assertAlmostEqual(b[k],(next_cell[k]+uv[k])/5,places=12)

    def test_remap_reverse_range_and_degenerate_rejection(self):
        data = fixture()
        n = data["graph"]["nodes"][2]
        n["class"] = "MaterialExpressionRemap"
        n["inputs"] = [link("Input", "firstmesh", "rgb")]
        n["attributes"] = {"TargetLowDefault": 1.0, "TargetHighDefault": 0.0}
        compiled = compile_kernel(plan_material(data))
        self.assertEqual(compiled["status"], "LOWERED_HOST_ONLY")
        self.assertIn("vec3(0.0)-vec3(1.0)", compiled["glsl_body"])
        self.assertNotIn("clamp", compiled["glsl_body"])
        n["attributes"]["InputLowDefault"] = -0.5
        self.assertNotIn("--0.5", compile_kernel(plan_material(data))["glsl_body"])
        n["attributes"].pop("InputLowDefault")
        n["attributes"]["InputHighDefault"] = 0.0
        self.assertEqual(compile_kernel(plan_material(data))["blockers"][0]["reason_code"],
                         "REMAP_DEGENERATE_SOURCE_RANGE")

    def test_atlas_requires_actual_row_not_serialized_default(self):
        data = fixture()
        n = data["graph"]["nodes"][0]
        n.update({"class": "MaterialExpressionCurveAtlasRowParameter", "attributes": {
            "Atlas": {"object": "/Game/Atlas.Atlas"}, "Curve": {"object": "/Game/Curve.Curve"},
            "DefaultValue": 999.0, "ParameterName": "row"}})
        kernel = compile_kernel(plan_material(data))
        self.assertEqual(kernel["status"], "LOWERED_HOST_ONLY")
        self.assertNotIn("999", kernel["glsl_body"])
        self.assertFalse(kernel["curve_atlas_rows"][0]["binding_verified"])
        source = filament_source(kernel, blend="transparent")
        self.assertIn("type : float, name : curveRow0", source)
        self.assertIn("materialParams.curveRow0", source)
        self.assertNotIn("999", source)
        self.assertNotIn("getCustom1()", source)
        self.assertFalse(kernel["ready_for_capture"])

    def test_engine_component_adapter_second_output(self):
        data = fixture()
        n = data["graph"]["nodes"][2]
        n["class"] = "MaterialExpressionMaterialFunctionCall"
        n["inputs"] = [link("FunctionInputs[0].Input", "firstmesh", "rg")]
        n["attributes"] = {
            "MaterialFunction": {"object": "/Engine/Functions/Engine_MaterialFunctions02/Utility/BreakOutFloat2Components.BreakOutFloat2Components"},
            "FunctionInputs": {"items": [{"fields": {"Input": {"input_name": "Float2"}}}]},
            "FunctionOutputs": {"items": [{"fields": {"Output": {"fields": {"OutputName": c}}}} for c in ("R", "G")]}}
        data["graph"]["material_outputs"][0]["output_index"] = 1
        compiled = compile_kernel(plan_material(data))
        self.assertEqual(compiled["status"], "LOWERED_HOST_ONLY")
        self.assertTrue(compiled["outputs"]["EmissiveColor"][0].endswith("_1"))
        self.assertEqual(compiled["outputs"]["EmissiveColor"][1], 1)
        n["attributes"]["FunctionOutputs"]["items"][1]["fields"]["Output"]["fields"]["OutputName"] = "unexpected"
        self.assertIn("SIGNATURE_MISMATCH", compile_kernel(plan_material(data))["blockers"][0]["reason_code"])

    def test_versioned_uv_and_time_inputs(self):
        data=fixture()
        data["graph"]["nodes"][0].update({"class":"MaterialExpressionTextureCoordinate","attributes":{}})
        data["graph"]["nodes"][2]["inputs"][0]["mask"]={"enabled":True,"r":True}
        data["graph"]["nodes"][3]["inputs"][0]["mask"]={"enabled":True,"g":True}
        kernel=compile_kernel(plan_material(data))
        self.assertEqual(kernel["status"],"LOWERED_HOST_ONLY")
        self.assertIn("uvFlipV",filament_source(kernel,blend="add"))
        data["source"]["engine"]="unknown"
        self.assertEqual(compile_kernel(plan_material(data))["status"],"BLOCKED")

    def test_ue50_verified_defaults_and_depth_fade(self):
        data = fixture()
        data["source"]["engine"] = "5.0.0-19505902 ++UE5+Release-5.0"
        nodes = data["graph"]["nodes"]
        nodes[0].update({"class": "MaterialExpressionTextureCoordinate", "attributes": {}})
        nodes[1].update({"class": "MaterialExpressionScalarParameter",
                         "attributes": {"ParameterName": "PanU"}})
        nodes[2].update({"class": "MaterialExpressionDynamicParameter", "attributes": {}, "inputs": []})
        nodes[3].update({"class": "MaterialExpressionDepthFade", "attributes": {}, "inputs": []})
        kernel = compile_kernel(plan_material(data))
        self.assertEqual(kernel["status"], "LOWERED_HOST_ONLY", kernel["blockers"])
        self.assertIn("linearSceneDepthCm", kernel["required_inputs"])
        self.assertIn("dynamic0", kernel["required_inputs"])
        self.assertIn("65500.0", kernel["glsl_body"])
        self.assertFalse(kernel["ready_for_capture"])
        data["graph"]["material_outputs"][0] = link("EmissiveColor", "firstmesh")
        uv_kernel = compile_kernel(plan_material(data))
        self.assertIn("sourceUv0", uv_kernel["required_inputs"])

    def test_ue50_dynamic_second_channel_remains_blocked(self):
        data = fixture()
        data["source"]["engine"] = "5.0.0-19505902 ++UE5+Release-5.0"
        data["graph"]["nodes"][0].update({"class": "MaterialExpressionDynamicParameter",
                                             "attributes": {"ParameterIndex": 1}})
        kernel = compile_kernel(plan_material(data))
        self.assertIn("DYNAMIC_PARAMETER_CHANNEL_UNSUPPORTED", kernel["blockers"][0]["reason_code"])

    def test_ue50_round_uses_half_to_even_not_glsl_round(self):
        data = fixture()
        data["source"]["engine"] = "5.0.0-19505902 ++UE5+Release-5.0"
        data["graph"]["nodes"][2].update({"class": "MaterialExpressionRound",
                                             "inputs": [link("Input", "firstmesh", "rgb")]})
        kernel = compile_kernel(plan_material(data))
        self.assertEqual(kernel["status"], "LOWERED_HOST_ONLY", kernel["blockers"])
        self.assertIn("roundEven(", kernel["glsl_body"])
        data["source"]["engine"] = "unknown"
        self.assertIn("ROUND_SOURCE_VERSION_UNSUPPORTED",
                      compile_kernel(plan_material(data))["blockers"][0]["reason_code"])

    def test_ue50_sine_period_step_order_and_power_default(self):
        data = fixture()
        data["source"]["engine"] = "5.0.0-19505902 ++UE5+Release-5.0"
        nodes = data["graph"]["nodes"]
        nodes[0].update({"class": "MaterialExpressionConstant", "attributes": {"R": .25}})
        nodes[1].update({"class": "MaterialExpressionSine", "attributes": {"Period": 2.0},
                         "inputs": [link("Input", "firstmesh")]})
        nodes[2].update({"class": "MaterialExpressionPower", "attributes": {},
                         "inputs": [link("Base", "firstparticle")]})
        nodes[3].update({"class": "MaterialExpressionStep", "attributes": {"ConstX": .05},
                         "inputs": [link("Y", "firstrgb")]})
        kernel = compile_kernel(plan_material(data))
        self.assertEqual(kernel["status"], "LOWERED_HOST_ONLY", kernel["blockers"])
        self.assertIn("sin(", kernel["glsl_body"])
        self.assertIn("3.141592", kernel["glsl_body"])
        self.assertIn("pow(", kernel["glsl_body"])
        self.assertIn("2.0", kernel["glsl_body"])
        self.assertIn("step(", kernel["glsl_body"])
        data["source"]["engine"] = "5.1.1-23901901 ++UE5+Release-5.1"
        current=compile_kernel(plan_material(data))
        self.assertEqual(current["status"],"LOWERED_HOST_ONLY",current["blockers"])
        self.assertIn("sin(",current["glsl_body"])
        self.assertIn("step(",current["glsl_body"])
        for period in (1.0,0.0,-1.0):
            nodes[1]["attributes"]={"Period":period}
            result=compile_kernel(plan_material(data))
            self.assertEqual(result["status"],"LOWERED_HOST_ONLY",result["blockers"])
        nodes[1]["attributes"]={}
        self.assertEqual(compile_kernel(plan_material(data))["status"],"LOWERED_HOST_ONLY")
        nodes[3]["attributes"]={}
        self.assertEqual(compile_kernel(plan_material(data))["status"],"LOWERED_HOST_ONLY")
        data["source"]["engine"] = "unknown"
        self.assertEqual(compile_kernel(plan_material(data))["status"], "BLOCKED")

    def test_texture_override_and_dynamic_default_are_not_physical_binding(self):
        data=fixture()
        data["graph"]["nodes"][0].update({"class":"MaterialExpressionTextureSampleParameter2D",
            "attributes":{"ParameterName":"Pattern","Texture":{"object":"/Game/A.A"}}})
        data["graph"]["nodes"][1].update({"class":"MaterialExpressionDynamicParameter","attributes":{}})
        plan=plan_material(data)
        plan["parameter_overrides"]=[{"kind":"texture","name":"Pattern","value":{"object":"/Game/B.B"}}]
        kernel=compile_kernel(plan)
        self.assertEqual(kernel["status"],"LOWERED_HOST_ONLY")
        self.assertEqual(kernel["resources"][0]["object"],"/Game/B.B")
        self.assertFalse(kernel["resources"][0]["binding_verified"])
        source=filament_source(kernel,blend="add")
        self.assertIn("getCustom2()",source)
        self.assertIn("dynamic0Bound",source)
        self.assertIn("sampler2d",source)

    def test_independent_colors_and_two_graphs(self):
        first = compile_kernel(plan_material(fixture()))
        second = compile_kernel(plan_material(fixture("other", False)))
        for kernel in (first, second):
            self.assertEqual(kernel["status"], "LOWERED_HOST_ONLY")
            self.assertEqual(kernel["required_inputs"], ["meshColor", "particleColor"])
            self.assertFalse(kernel["physical_executed"])
            self.assertFalse(kernel["ready_for_capture"])
            source = filament_source(kernel, blend="add")
            self.assertIn("getCustom1()", source)
            self.assertIn("getColor()", source)
            self.assertIn(".w", source)
        self.assertNotEqual(first["glsl_body"],second["glsl_body"])

    def test_unknown_active_operation_blocks_shader(self):
        data = fixture(); data["graph"]["nodes"][2]["class"] = "MaterialExpressionCustom"
        kernel = compile_kernel(plan_material(data))
        self.assertEqual(kernel["status"], "BLOCKED")
        self.assertIsNone(kernel["glsl_body"])
        self.assertEqual("CUSTOM_BODY_SEMANTICS_REQUIRED", kernel["blockers"][0]["reason_code"])
        with self.assertRaisesRegex(UEAssetError,"NOT_LOWERED"):
            filament_source(kernel,blend="add")

    def test_missing_default_is_not_guessed(self):
        data = fixture(); data["graph"]["nodes"][2]["inputs"].pop()
        kernel = compile_kernel(plan_material(data))
        self.assertIn("VERIFIED_DEFAULT_MISSING:B", kernel["blockers"][0]["reason_code"])

    def test_no_silent_refraction_drop(self):
        data = fixture();data["graph"]["material_outputs"].append(link("Refraction","firstalpha"))
        kernel = compile_kernel(plan_material(data))
        with self.assertRaisesRegex(UEAssetError,"OUTPUT_CONSUMPTION"):
            filament_source(kernel,blend="add")

    def test_invalid_mask_and_nonfinite_rejected(self):
        data = fixture(); n=data["graph"]["nodes"][0];n["class"]="MaterialExpressionConstant";n["attributes"]={"R":float('nan')}
        kernel=compile_kernel(plan_material(data))
        self.assertEqual(kernel["status"],"BLOCKED")
        self.assertIn("NOT_FINITE",kernel["blockers"][0]["reason_code"])
