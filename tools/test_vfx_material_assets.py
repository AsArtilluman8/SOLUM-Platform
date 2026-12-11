"""Material source lowering only; no shader/native/quality claims."""
import copy
import json
import unittest
import tempfile
from pathlib import Path
from tools.vfx_material_assets import compile_instance,MaterialAssetError,SCHEMA
from tools.vfx_material_assets import bundled_masters,import_bundled_master


def master():
    return dict(schema=SCHEMA,id='material.flow',revision=1,label='Текущая энергия',
        description='Движущаяся поверхность; не самостоятельный готовый эффект.',
        parameters=[dict(id='speed',label='Скорость потока',description='Движение рисунка по U.',
            type='number',unit='uv_per_second',default=.4,min=-8,max=8),
            dict(id='mask',label='Маска',description='Подготовленный ресурс плотности.',
            type='texture',unit='resource_id',default='effekseer_cc0.noise03')],
        functions=[dict(kind='FlowVelocity',inputs=dict(u={'parameter':'speed'},v=0)),
            dict(kind='Erosion',inputs=dict(mask={'parameter':'mask'},scale_u=1,scale_v=1,
                scroll_u=0,scroll_v=0,invert=False))])


def raw(value):return json.dumps(value,ensure_ascii=False).encode()


class MaterialAssetTests(unittest.TestCase):
    def test_content_addressed_resource_ids_are_not_short_entity_ids(self):
        m=master();resource='control.emission.'+'a'*64
        value=compile_instance(raw(m),{'mask':resource},'layer')['commands'][-1]['mask']
        self.assertEqual(value,resource)
        for invalid in ('@alias','../outside','https://example.com/image','a'*257):
            with self.subTest(invalid=invalid),self.assertRaises(MaterialAssetError):
                compile_instance(raw(m),{'mask':invalid},'layer')
    def test_lifetime_curve_preserves_exact_keys_and_does_not_accept_seconds(self):
        m=master();m['parameters'].append(dict(id='fade',label='Появление и исчезновение',description='Доля времени жизни.',
            type='curve',unit='unitless',min=0,max=1,default=dict(domain='NORMALIZED_LIFETIME',times=[0,.07,.6,1],values=[0,1,.8,0])))
        m['functions'].append(dict(kind='LifetimeCurve',inputs=dict(field='opacity',curve={'parameter':'fade'},gain=.8)))
        c=compile_instance(raw(m),{},'layer')['commands'][-1]
        self.assertEqual(c['kind'],'CURVE_OVER_LIFETIME');self.assertEqual(c['times'],[0,.07,.6,1])
        self.assertEqual(c['values'],[0,.8,.8*.8,0])
        bad=copy.deepcopy(m);bad['parameters'][-1]['default']['domain']='SECONDS'
        with self.assertRaises(MaterialAssetError):compile_instance(raw(bad),{},'layer')
        bad=copy.deepcopy(m);bad['functions'][-1]['inputs']['gain']=2
        with self.assertRaisesRegex(MaterialAssetError,'TARGET_RANGE'):compile_instance(raw(bad),{},'layer')
    def test_channel_zero_weight_disables_binding_without_losing_authored_resource(self):
        m=master();m['parameters'].append(dict(id='weight',label='Сила',description='Ноль отключает канал.',
            type='number',unit='unitless',default=.08,min=0,max=.35))
        m['functions'].append(dict(kind='Channel',inputs=dict(channel='FLOW',resource='effekseer_cc0.flow03',strength={'parameter':'weight'})))
        self.assertEqual(compile_instance(raw(m),dict(weight=0),'layer')['commands'][-1]['resource'],'none')
        self.assertEqual(compile_instance(raw(m),{},'layer')['commands'][-1]['resource'],'effekseer_cc0.flow03')
    def test_library_import_is_immutable_confined_and_not_a_path_api(self):
        source=bundled_masters()[0]
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);ref=import_bundled_master(root,source['name'],source['master_sha256'])
            self.assertEqual(ref,import_bundled_master(root,source['name'],source['master_sha256']))
            self.assertEqual(compile_instance((root/ref['file']).read_bytes(),{},'layer')['master_id'],source['master_id'])
            for name,sha in (('../escape',source['master_sha256']),(source['name'],'0'*64)):
                with self.assertRaises(MaterialAssetError):import_bundled_master(root,name,sha)
            (root/ref['file']).write_text('user-owned conflict')
            with self.assertRaisesRegex(MaterialAssetError,'EXISTING_FILE_CONFLICT'):
                import_bundled_master(root,source['name'],source['master_sha256'])
    def test_hdr_gradient_preserves_alpha_and_rejects_invalid_color(self):
        m=master();m['parameters'].append(dict(id='warm',label='Тёплое свечение',description='Линейный HDR.',
            type='color',unit='linear_hdr',default=[4,.7,.1,1]))
        m['functions'].append(dict(kind='Gradient',inputs=dict(start={'parameter':'warm'},end=[.1,.2,.4,0])))
        self.assertEqual(compile_instance(raw(m),{},'layer')['commands'][-1]['start'],[4,.7,.1,1])
        for value in ([1,1,1,2],[-1,0,0,1],[1,1,65,1],[1,2,3],[True,0,0,1]):
            with self.subTest(value=value):
                with self.assertRaises(MaterialAssetError):compile_instance(raw(m),dict(warm=value),'layer')
    def test_inherit_override_and_reset_are_distinct_source_states(self):
        source=master();a=compile_instance(raw(source),{},'layer')
        b=compile_instance(raw(source),dict(speed=1.2),'layer')
        self.assertEqual(a['commands'][0]['u'],.4);self.assertEqual(b['commands'][0]['u'],1.2)
        source['parameters'][0]['default']=.8
        self.assertEqual(compile_instance(raw(source),{},'layer')['commands'][0]['u'],.8)
        self.assertEqual(compile_instance(raw(source),dict(speed=1.2),'layer')['commands'][0]['u'],1.2)
        self.assertNotEqual(a['master_sha256'],compile_instance(raw(source),{},'layer')['master_sha256'])
    def test_callers_cannot_mutate_compiled_overrides(self):
        overrides=dict(speed=1);p=compile_instance(raw(master()),overrides,'layer');overrides['speed']=2
        self.assertEqual(p['effective_values']['speed'],1)
        self.assertEqual(p['overrides']['speed'],1)
    def test_bad_override_and_unknown_parameters_reject(self):
        for override in (dict(speed=float('nan')),dict(speed=True),dict(speed=9),dict(mask=12),dict(missing=1)):
            with self.subTest(override=override):
                with self.assertRaises(MaterialAssetError):compile_instance(raw(master()),override,'layer')
    def test_unknown_function_unused_parameter_and_injected_command_reject(self):
        for edit in ('unknown','unused','extra','reference'):
            m=copy.deepcopy(master())
            if edit=='unknown':m['functions'][0]['kind']='ExecShader'
            elif edit=='unused':m['functions'].pop()
            elif edit=='extra':m['functions'][0]['inputs']['op']='save'
            else:m['functions'][0]['inputs']['u']={'parameter':'missing'}
            with self.subTest(edit=edit):
                with self.assertRaises(MaterialAssetError):compile_instance(raw(m),{},'layer')
    def test_duplicate_json_and_budgets_reject(self):
        with self.assertRaisesRegex(MaterialAssetError,'DUPLICATE_JSON'):
            compile_instance(b'{"schema":1,"schema":2}',{},'layer')
        with self.assertRaises(MaterialAssetError):compile_instance(b' '*65537,{},'layer')
    def test_seconds_cannot_silently_be_used_as_uv_speed(self):
        m=master();m['parameters'][0]['unit']='seconds'
        with self.assertRaisesRegex(MaterialAssetError,'TYPE_OR_UNIT'):
            compile_instance(raw(m),{},'layer')


if __name__=='__main__':unittest.main()
