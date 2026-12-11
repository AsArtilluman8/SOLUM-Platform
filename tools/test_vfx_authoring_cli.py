"""Real JSON -> canonical Java owner, no GPU or app installation."""
import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from PIL import Image

ROOT=Path(__file__).resolve().parents[1]
CLI=ROOT/'tools/vfx_author.py'


class AuthorCliTests(unittest.TestCase):
    def test_shared_lighting_configuration_preserves_authored_system_and_history(self):
        with tempfile.TemporaryDirectory() as temporary:
            root=Path(temporary)
            rows=self.invoke(root,[dict(op='create',archetype='SMOKE'),dict(op='layer.add',id='sentinel'),
                dict(op='export'),dict(op='lighting.configure',r=1,g=.28,b=.03,intensity=4000),
                dict(op='export'),dict(op='undo'),dict(op='export'),dict(op='redo'),dict(op='export'),
                dict(op='lighting.configure',r=1,g=.28,b=.03,intensity=4001),dict(op='export'),
                dict(op='lighting.configure',r=-1,g=.28,b=.03,intensity=4000),dict(op='export'),
                dict(op='save',path='lit.svfx')])
            self.assertTrue(all(v['status']=='PASS' for i,v in enumerate(rows) if i not in (9,11)),rows)
            before,after=rows[2]['document'],rows[4]['document']
            system=lambda doc:[line for line in doc.splitlines() if line.startswith(('system.','layer.'))]
            self.assertEqual(system(before),system(after))
            self.assertNotEqual(before,after)
            self.assertEqual(before,rows[6]['document'])
            self.assertEqual(after,rows[8]['document'])
            for i in (9,11):self.assertEqual(rows[i]['REASON_CODE'],'LIGHTING_CONFIGURATION_RANGE')
            self.assertEqual(after,rows[10]['document']);self.assertEqual(after,rows[12]['document'])
            reopened=self.invoke(root,[dict(op='load',path='lit.svfx'),dict(op='export')])
            self.assertEqual(after,reopened[-1]['document'])

    def test_mixed_interpolation_inspection_is_explicitly_readonly_not_resampled(self):
        with tempfile.TemporaryDirectory() as temporary:
            root=Path(temporary);source=root/'InspectorMixedCurve.java';classes=root/'classes';classes.mkdir()
            source.write_text('''
import java.io.File;
import java.util.Arrays;
import com.solum.engine.vfx.*;
import com.solum.engine.runtime.authoring.SolumCurveAssetV1;
public class InspectorMixedCurve {
 public static void main(String[] args) {
  SolumCurveAssetV1 c=new SolumCurveAssetV1("mixed.authority",7,Arrays.asList(
   new SolumCurveAssetV1.Key(0,.2,0,0,SolumCurveAssetV1.Interpolation.CONSTANT),
   new SolumCurveAssetV1.Key(.5,.4,0,0,SolumCurveAssetV1.Interpolation.LINEAR),
   new SolumCurveAssetV1.Key(1,.2,0,0,SolumCurveAssetV1.Interpolation.LINEAR)));
  SolumVfxAuthoringApi api=new SolumVfxAuthoringApi();
  if(!api.addLayer(SolumVfxSystem.authoringLayer("mixed")))throw new RuntimeException(api.status());
  if(!api.addModule("mixed",SolumVfxSystem.Module.scalar("mixed.drag",SolumVfxSystem.ModuleType.DRAG,
    SolumVfxParameterSource.curve(c))))throw new RuntimeException(api.status());
  if(!api.saveToFile(new File(args[0]).toPath(),api.documentRevision()))throw new RuntimeException(api.status());
  System.out.print(c.serialize());
 }
}''')
            compiled=subprocess.run(['javac','-J-Xmx256m','-sourcepath',str(ROOT/'apps/engine/src/main/java'),
                '-d',str(classes),str(source)],capture_output=True,text=True,timeout=90)
            self.assertEqual(compiled.returncode,0,compiled.stderr)
            fixture=subprocess.run(['java','-Xmx128m','-cp',str(classes),'InspectorMixedCurve',str(root/'mixed.svfx')],
                capture_output=True,text=True,timeout=30)
            self.assertEqual(fixture.returncode,0,fixture.stderr)
            rows=self.invoke(root,[dict(op='load',path='mixed.svfx'),dict(op='export'),
                dict(op='module.inspect',id='mixed',module_id='mixed.drag'),dict(op='export')])
            detail=rows[2]['module']['sources']['value']
            self.assertFalse(detail['editable']);self.assertNotIn('command',detail)
            self.assertEqual(detail['reason'],'CURVE_COMMAND_LAYOUT_UNSUPPORTED')
            self.assertEqual(detail['curve_asset'],fixture.stdout)
            self.assertEqual(rows[1]['document'],rows[3]['document'])

    def test_selected_module_inspection_preserves_precision_and_exact_curve_commands(self):
        with tempfile.TemporaryDirectory() as temporary:
            root=Path(temporary)
            commands=[dict(op='layer.add',id='details'),dict(op='layers.keep',ids=['details']),
                dict(op='module.add',id='details',module_id='motion',type='INITIAL_VELOCITY',x=0,y=0,z=0,value=0),
                dict(op='module.source',id='details',module_id='motion',slot='x',kind='CONSTANT',value=1.23456789e-7),
                dict(op='module.source',id='details',module_id='motion',slot='y',kind='RANDOM_RANGE',min=-2.1234567,max=2.1234567),
                dict(op='module.source',id='details',module_id='motion',slot='z',kind='NOISE',min=.2,max=.8,frequency=3.3333333),
                dict(op='module.source',id='details',module_id='motion',slot='value',kind='SIMPLE_FORMULA',
                    formula='HALF_SINE',scale=2,bias=.123456789,frequency=0),
                dict(op='module.add',id='details',module_id='drag',type='DRAG',x=0,y=0,z=0,value=0),
                dict(op='module.source',id='details',module_id='drag',slot='value',kind='CURVE_OVER_LIFETIME',
                    times=[0,.123456789,1],values=[.123456789,1e-7,.3],interpolation='CUBIC',
                    arrive=[0,0,0],leave=[0,0,0]),dict(op='export'),
                dict(op='module.inspect',id='details',module_id='motion'),dict(op='module.inspect',id='details',module_id='drag'),
                dict(op='module.inspect',id='details',module_id='missing'),dict(op='export'),dict(op='save',path='details.svfx')]
            rows=self.invoke(root,commands)
            self.assertTrue(all(r['status']=='PASS' for i,r in enumerate(rows) if i!=12),rows)
            self.assertEqual(rows[12]['status'],'REJECTED');self.assertEqual(rows[9]['document'],rows[13]['document'])
            for i in (10,11):self.assertEqual(rows[i]['document_revision'],rows[9]['document_revision'])
            motion,drag=rows[10]['module'],rows[11]['module']
            self.assertAlmostEqual(motion['sources']['x']['command']['value'],1.23456789e-7,delta=1e-14)
            curve=drag['sources']['value']
            self.assertTrue(curve['editable']);self.assertEqual(curve['command']['times'],[0,.123456789,1])
            self.assertEqual(curve['command']['values'],[.123456789,1e-7,.3])
            self.assertEqual(curve['command']['interpolation'],'CUBIC');self.assertIn('curve_asset',curve)
            replay=[dict(op='load',path='details.svfx')]
            for module in (motion,drag):
                for slot,source in module['sources'].items():
                    self.assertTrue(source['editable'])
                    replay.append(dict(op='module.source',id='details',module_id=module['id'],slot=slot,**source['command']))
            replay.append(dict(op='export'));restored=self.invoke(root,replay)
            self.assertTrue(all(r['status']=='PASS' for r in restored),restored)
            fields=lambda document:{k:v for k,v in (line.split('\t',1) for line in document.splitlines()[1:]) if not k.endswith('.revision')}
            self.assertEqual(fields(rows[9]['document']),fields(restored[-1]['document']))

    def test_module_stack_toggle_reorder_inspection_history_and_reopen(self):
        with tempfile.TemporaryDirectory() as temporary:
            root=Path(temporary)
            commands=[dict(op='layer.add',id='stack'),dict(op='layers.keep',ids=['stack']),
                dict(op='module.add',id='stack',module_id='motion',type='INITIAL_VELOCITY',x=1,y=2,z=3,value=0),
                dict(op='module.source',id='stack',module_id='motion',slot='x',kind='RANDOM_RANGE',min=-2,max=2),
                dict(op='module.add',id='stack',module_id='position',type='POSITION_OFFSET',x=.2,y=0,z=0,value=0),
                dict(op='module.add',id='stack',module_id='drag',type='DRAG',x=0,y=0,z=0,value=.2),
                dict(op='export'),dict(op='inspect'),
                dict(op='module.move',id='stack',module_id='position',delta=-1),dict(op='inspect'),dict(op='export'),
                dict(op='module.enabled',id='stack',module_id='motion',enabled=False),dict(op='inspect'),dict(op='export'),
                dict(op='undo'),dict(op='export'),dict(op='redo'),dict(op='export'),
                dict(op='module.move',id='stack',module_id='motion',delta=0),
                dict(op='module.enabled',id='stack',module_id='missing',enabled=True),
                dict(op='module.move',id='stack',module_id='motion',delta=1),dict(op='export'),
                dict(op='save',path='stack.svfx'),dict(op='module.remove',id='stack',module_id='position'),
                dict(op='export'),dict(op='load',path='stack.svfx'),dict(op='export')]
            rows=self.invoke(root,commands)
            for i,row in enumerate(rows):
                self.assertEqual(row['status'],'REJECTED' if i in (18,19,20) else 'PASS',(i,row))
            self.assertIn('MODULE_MOVE_REQUIRES_ADJACENT_STEP',rows[18]['REASON_CODE'])
            self.assertIn('MODULE_NOT_FOUND',rows[19]['REASON_CODE'])
            self.assertIn('MODULE_STAGE_ORDER',rows[20]['REASON_CODE'])
            stack=lambda i:next(l for l in rows[i]['layers'] if l['id']=='stack')['module_stack']
            own_order=lambda i:[m['id'] for m in stack(i) if m['id'] in ('motion','position','drag')]
            self.assertEqual(own_order(7),['motion','position','drag'])
            self.assertEqual(own_order(9),['position','motion','drag'])
            motion=next(m for m in stack(12) if m['id']=='motion')
            self.assertFalse(motion['enabled']);self.assertEqual(motion['stage'],'INITIALIZE')
            self.assertEqual(motion['source_kinds']['x'],'RANDOM_RANGE')
            fields=lambda i:dict(line.split('\t',1) for line in rows[i]['document'].splitlines()[1:])
            a,b=fields(10),fields(13)
            changed={k for k in a if a[k]!=b[k]}
            self.assertTrue(any(k.endswith('.enabled') for k in changed))
            self.assertTrue(all(k.endswith('.enabled') or k.endswith('.revision') for k in changed),changed)
            self.assertEqual(rows[10]['document'],rows[15]['document'])
            self.assertEqual(rows[13]['document'],rows[17]['document'])
            self.assertEqual(rows[17]['document'],rows[21]['document'])
            self.assertEqual(rows[17]['document'],rows[26]['document'])
            self.assertNotEqual(rows[24]['document'],rows[26]['document'])

    def test_erosion_sampling_contract_is_editable_preserved_and_atomic(self):
        with tempfile.TemporaryDirectory() as temporary:
            root=Path(temporary)
            erosion=dict(op='material.erosion',id='edge',mask='effekseer_cc0.noise03',
                         scale_u=1.7,scale_v=2.2,scroll_u=.3,scroll_v=-.2,invert=True)
            rows=self.invoke(root,[dict(op='layer.add',id='edge'),dict(op='layers.keep',ids=['edge']),
                dict(op='material.source',id='edge',field='dissolve',kind='CURVE_OVER_LIFETIME',
                     times=[0,.1,.8,1],values=[.1,0,.5,1]),dict(op='export'),erosion,
                dict(op='export'),dict(op='undo'),dict(op='export'),dict(op='redo'),dict(op='export'),
                dict(erosion,mask='missing'),dict(erosion,scale_u=0),dict(erosion,scroll_u=9),
                dict(op='export'),dict(op='save',path='erosion.svfx')])
            self.assertTrue(all(r['status']=='PASS' for r in rows[:10]),
                [(r['op'],r['status'],r.get('REASON_CODE')) for r in rows[:10]])
            self.assertEqual(rows[3]['document'],rows[7]['document'])
            self.assertEqual(rows[5]['document'],rows[9]['document'])
            self.assertEqual(rows[5]['document'],rows[13]['document'])
            self.assertTrue(all(r['status']=='REJECTED' for r in rows[10:13]))
            fields=lambda row:dict(line.split('\t',1) for line in row['document'].splitlines()[1:])
            a,b=fields(rows[3]),fields(rows[5])
            allowed=('material.erosionMask','material.maskScaleU','material.maskScaleV','material.maskScrollU',
                     'material.maskScrollV','material.maskInvert')
            self.assertFalse({k for k in a if a[k]!=b[k] and not(k.endswith('.revision') or k.endswith(allowed))})
            reopened=self.invoke(root,[dict(op='load',path='erosion.svfx'),dict(op='export')])
            self.assertEqual(rows[5]['document'],reopened[1]['document'])

    def test_atomic_surface_binding_from_empty_layer_preserves_sources_and_history(self):
        with tempfile.TemporaryDirectory() as temporary:
            root=Path(temporary)
            surface=dict(op='material.surface',id='surface',texture='effekseer_cc0.smoke01',columns=1,rows=1,
                         blend='ALPHA',lighting='SCENE_LIT',lighting_emission=.1)
            rows=self.invoke(root,[dict(op='layer.add',id='surface'),dict(op='layers.keep',ids=['surface']),
                dict(op='export'),surface,dict(op='export'),dict(op='undo'),dict(op='export'),dict(op='redo'),
                dict(op='export'),dict(surface,blend='ADDITIVE'),dict(op='export'),
                dict(surface,columns=0),dict(op='export'),dict(op='save',path='surface.svfx')])
            self.assertTrue(all(r['status']=='PASS' for r in rows[:9]),
                [(r['op'],r['status'],r.get('REASON_CODE')) for r in rows[:9]])
            self.assertEqual(rows[2]['document'],rows[6]['document'])
            self.assertEqual(rows[4]['document'],rows[8]['document'])
            self.assertEqual(rows[4]['document'],rows[10]['document'])
            self.assertEqual(rows[4]['document'],rows[12]['document'])
            self.assertEqual(rows[9]['status'],'REJECTED');self.assertEqual(rows[11]['status'],'REJECTED')
            fields=lambda row:dict(line.split('\t',1) for line in row['document'].splitlines()[1:])
            a,b=fields(rows[2]),fields(rows[4])
            expected=('material.texture','material.columns','material.rows','material.blend','material.lighting',
                      'material.lightingEmission','mask')
            unexpected={k for k in a if a[k]!=b[k] and not (k.endswith('.revision') or any(k.endswith(s) for s in expected))}
            self.assertFalse(unexpected,unexpected)
            reopened=self.invoke(root,[dict(op='load',path='surface.svfx'),dict(op='export')])
            self.assertEqual(rows[4]['document'],reopened[1]['document'])

    def test_saved_sources_sample_existing_math_not_an_adapter_reimplementation(self):
        from vfx_author import run
        with tempfile.TemporaryDirectory() as temporary:
            root=Path(temporary)
            result=run(root,dict(schema='solum.vfx.commands/v1',commands=[
                dict(op='layer.add',id='authored'),dict(op='layers.keep',ids=['authored']),
                dict(op='module.add',id='authored',module_id='motion',type='INITIAL_VELOCITY',x=0,y=0,z=0,value=0),
                dict(op='module.source',id='authored',module_id='motion',slot='x',kind='RANDOM_RANGE',min=-2,max=2),
                dict(op='material.source',id='authored',field='dissolve',kind='CURVE_OVER_LIFETIME',
                     times=[0,.12,.8,1],values=[.8,0,.2,1]),
                dict(op='material.source',id='authored',field='emissive',kind='CURVE_OVER_LIFETIME',
                     times=[0,.2,1],values=[0,2,0],interpolation='CUBIC',arrive=[0,0,0],leave=[0,0,0]),
                dict(op='material.source',id='authored',field='uvScroll',kind='SIMPLE_FORMULA',formula='HALF_SINE',
                     scale=2,bias=.25,frequency=1),
                dict(op='layer.size_source',id='authored',kind='NOISE',min=.2,max=.8,frequency=3),
                dict(op='material.gradient',id='authored',start=[4,.8,.1,1],end=[.1,.2,1,0]),
                dict(op='save',path='sample.svfx')]))
            self.assertTrue(all(r['status']=='PASS' for r in result['results']),
                [(r['op'],r['status'],r.get('REASON_CODE')) for r in result['results']])
            classes=ROOT/'_work/vfx_author_cli'/result['adapter_source_sha256']
            helper=ROOT/'tools/java/com/solum/engine/vfx/SolumVfxTypedSourceProof.java'
            compiled=subprocess.run(['javac','-J-Xmx128m','-cp',str(classes),'-d',str(root),str(helper)],
                capture_output=True,text=True,timeout=45)
            self.assertEqual(compiled.returncode,0,compiled.stderr)
            proof=subprocess.run(['java','-Xmx128m','-cp',str(root)+':'+str(classes),
                'com.solum.engine.vfx.SolumVfxTypedSourceProof',str(root/'sample.svfx')],
                capture_output=True,text=True,timeout=30)
            self.assertEqual(proof.returncode,0,proof.stderr)
            self.assertEqual(proof.stdout.strip(),'TYPED_SOURCE_SAVED_SEMANTICS_PASS')

    def test_typed_sources_history_reopen_and_exact_slot_retention(self):
        with tempfile.TemporaryDirectory() as temporary:
            root=Path(temporary)
            commands=[dict(op='layer.add',id='authored'),
                dict(op='module.add',id='authored',module_id='motion',type='INITIAL_VELOCITY',x=1,y=2,z=3,value=4),
                dict(op='export'),
                dict(op='module.source',id='authored',module_id='motion',slot='x',kind='RANDOM_RANGE',min=-2,max=2),
                dict(op='export'),
                dict(op='material.source',id='authored',field='dissolve',kind='CURVE_OVER_LIFETIME',
                     times=[0,.12,.8,1],values=[.8,0,.2,1],interpolation='LINEAR'),
                dict(op='layer.size_source',id='authored',kind='NOISE',min=.2,max=.8,frequency=3),
                dict(op='material.gradient',id='authored',start=[4,.8,.1,1],end=[.1,.2,1,0]),
                dict(op='export'),dict(op='undo'),dict(op='redo'),dict(op='export'),
                dict(op='save',path='typed.svfx')]
            rows=self.invoke(root,commands)
            self.assertTrue(all(r['status']=='PASS' for r in rows),[(r['op'],r['status'],r.get('REASON_CODE')) for r in rows])
            self.assertEqual(rows[8]['document'],rows[11]['document'])
            fields=lambda row:dict(line.split('\t',1) for line in row['document'].splitlines()[1:])
            before,after=fields(rows[2]),fields(rows[4])
            changed={k for k in before if before[k]!=after[k]}
            self.assertTrue(changed)
            module_prefix=next(k[:-2] for k,v in before.items() if k.endswith('.id') and v=='motion')
            self.assertTrue(all(k.startswith(module_prefix+'x.') or k.endswith('.revision') for k in changed),changed)
            self.assertIn('RANDOM_RANGE',rows[4]['document'])
            self.assertIn('NOISE',rows[8]['document'])
            self.assertIn('GRADIENT_OVER_LIFETIME',rows[8]['document'])
            reopened=self.invoke(root,[dict(op='load',path='typed.svfx'),dict(op='export')])
            self.assertEqual(rows[8]['document'],reopened[1]['document'])

    def test_typed_sources_fail_closed_and_keep_compiler_constraints(self):
        with tempfile.TemporaryDirectory() as temporary:
            root=Path(temporary)
            invalid=[dict(op='module.source',id='authored',module_id='motion',slot='typo',kind='CONSTANT',value=2),
                dict(op='module.source',id='authored',module_id='missing',slot='x',kind='CONSTANT',value=2),
                dict(op='material.source',id='authored',field='opacity',kind='NOISE',min=1,max=0,frequency=1),
                dict(op='material.source',id='authored',field='opacity',kind='NOISE',min=0,max=1,frequency=-1),
                dict(op='material.source',id='authored',field='opacity',kind='CONSTANT',value=1,frequency=3),
                dict(op='material.source',id='authored',field='opacity',kind='NATIVE_CURVE_LOOKUP'),
                dict(op='layer.size_source',id='authored',kind='CURVE_OVER_LIFETIME',times=[0,.8,.7,1],values=[0,1,1,0]),
                dict(op='layer.size_source',id='authored',kind='CURVE_OVER_LIFETIME',times=[.1,1],values=[0,1]),
                dict(op='layer.size_source',id='authored',kind='CURVE_OVER_LIFETIME',times=[0,1],values=[0,1],interpolation='CUBIC'),
                dict(op='material.source',id='authored',field='opacity',kind='CURVE_OVER_LIFETIME',times=[0,1],
                     values=[3.3e38,3.3e38],interpolation='CUBIC',arrive=[0,-3e38],leave=[3e38,0]),
                dict(op='material.gradient',id='authored',start=[1,1,1],end=[1,1,1,0]),
                dict(op='material.source',id='authored',field='unknown',kind='CONSTANT',value=1),
                dict(op='module.source',id='authored',module_id='rate',slot='value',kind='RANDOM_RANGE',min=1,max=2)]
            rows=self.invoke(root,[dict(op='layer.add',id='authored'),
                dict(op='module.add',id='authored',module_id='motion',type='INITIAL_VELOCITY',x=1,y=2,z=3,value=4),
                dict(op='module.add',id='authored',module_id='rate',type='SPAWN_RATE',x=0,y=0,z=0,value=1),
                dict(op='export'),*invalid,dict(op='export')])
            self.assertTrue(all(r['status']=='PASS' for r in rows[:4]),[(r['op'],r['status'],r.get('REASON_CODE')) for r in rows[:4]])
            for row in rows[4:-1]:
                self.assertEqual(row['status'],'REJECTED',row)
                self.assertEqual(row['document_revision'],rows[3]['document_revision'])
                self.assertEqual(row['ACTION_TAKEN'],'KEEP_PRIOR_DOCUMENT_CONTINUE_INDEPENDENT_COMMANDS')
            self.assertIn('PARAMETER_CURVE_INTERIOR_OVERFLOW',[r.get('REASON_CODE') for r in rows[4:-1]])
            self.assertEqual(rows[3]['document'],rows[-1]['document'])

    def test_flow_velocity_retains_other_features_and_rejects_bad_range(self):
        with tempfile.TemporaryDirectory() as temporary:
            rows=self.invoke(Path(temporary),[dict(op='create',archetype='FIRE'),
                dict(op='material.channel',id='fire_body',channel='EMISSIVE',resource='effekseer_cc0.gradient01',strength=4),
                dict(op='material.emission_mode',id='fire_body',mode='DENSITY_RGB'),
                dict(op='material.channel',id='fire_body',channel='FLOW',resource='effekseer_cc0.flow03',strength=.04),dict(op='export'),
                dict(op='material.flow_velocity',id='fire_body',u=.375,v=-.25),dict(op='export'),
                dict(op='material.flow_velocity',id='fire_body',u=9,v=0),dict(op='export'),
                dict(op='undo'),dict(op='redo'),dict(op='export')])
            self.assertEqual(rows[5]['status'],'PASS');self.assertEqual(rows[7]['status'],'REJECTED')
            self.assertEqual(rows[6]['document'],rows[8]['document']);self.assertEqual(rows[6]['document'],rows[11]['document'])
            def fields(row):return dict(line.split('\t',1) for line in row['document'].splitlines()[1:])
            a,b=fields(rows[4]),fields(rows[6]);changed={k for k in a if a[k]!=b[k]}
            self.assertEqual({k for k in changed if not k.endswith('.revision')},
                {'layer.0.material.features.flowSpeedU','layer.0.material.features.flowSpeedV'})
            self.assertIn('features.emissionMode\tDENSITY_RGB',rows[6]['document'])

    def test_density_rgb_mode_persistence_history_and_channel_copy(self):
        with tempfile.TemporaryDirectory() as temporary:
            root=Path(temporary)
            rows=self.invoke(root,[dict(op='create',archetype='FIRE'),dict(op='inspect')])
            layer=next(l['id'] for l in rows[1]['layers'] if l['renderer']!='LIGHT')
            rows=self.invoke(root,[dict(op='create',archetype='FIRE'),dict(op='export'),
                dict(op='material.channel',id=layer,channel='EMISSIVE',resource='effekseer_cc0.gradient01',strength=4),
                dict(op='material.emission_mode',id=layer,mode='DENSITY_RGB'),dict(op='export'),
                dict(op='material.channel',id=layer,channel='FLOW',resource='none',strength=0),dict(op='export'),
                dict(op='save',path='rgb.svfx'),dict(op='undo'),dict(op='redo'),dict(op='export'),
                dict(op='material.emission_mode',id=layer,mode='UNKNOWN'),dict(op='export'),
                dict(op='material.channel',id=layer,channel='EMISSIVE',resource='none',strength=0),dict(op='export')])
            self.assertTrue(all(r['status']=='PASS' for r in rows[:11]),
                            [(r.get('op'),r.get('status'),r.get('REASON_CODE')) for r in rows[:11]])
            self.assertTrue(rows[1]['document'].startswith('solum.vfx.authoring/v1\n'))
            self.assertTrue(rows[4]['document'].startswith('solum.vfx.authoring/v2\n'))
            self.assertIn('features.emissionMode\tDENSITY_RGB\n',rows[6]['document'])
            self.assertEqual(rows[6]['document'],rows[10]['document'])
            self.assertEqual(rows[11]['status'],'REJECTED')
            self.assertEqual(rows[13]['status'],'REJECTED')
            self.assertEqual(rows[10]['document'],rows[12]['document'])
            self.assertEqual(rows[10]['document'],rows[14]['document'])
            reopened=self.invoke(root,[dict(op='load',path='rgb.svfx'),dict(op='export'),
                dict(op='material.emission_mode',id=layer,mode='SCALAR'),dict(op='export')])
            self.assertEqual(reopened[1]['document'],rows[6]['document'])
            self.assertTrue(reopened[3]['document'].startswith('solum.vfx.authoring/v1\n'))

    def test_single_material_channel_edit_keeps_other_features_and_rejects_unknown(self):
        with tempfile.TemporaryDirectory() as temporary:
            rows=self.invoke(Path(temporary),[dict(op='create',archetype='SMOKE'),dict(op='export'),
                dict(op='material.channel',id='smoke_body',channel='NORMAL',resource='effekseer_cc0.normal03',strength=.56),dict(op='export'),
                dict(op='material.channel',id='smoke_body',channel='NORMAL',resource='none',strength=0),
                dict(op='export'),dict(op='undo'),dict(op='export'),dict(op='redo'),
                dict(op='material.channel',id='smoke_body',channel='UNKNOWN',resource='none',strength=0),
                dict(op='material.channel',id='smoke_body',channel='FLOW',resource='none',strength=1),dict(op='export')])
            self.assertEqual(rows[4]['status'],'PASS');self.assertNotEqual(rows[3]['document'],rows[5]['document'])
            self.assertEqual(rows[3]['document'],rows[7]['document']);self.assertEqual(rows[5]['document'],rows[11]['document'])
            self.assertEqual(rows[9]['status'],'REJECTED');self.assertEqual(rows[10]['status'],'REJECTED')
            # Only normal metadata and revisions change; all other source fields retained.
            def fields(document):
                return dict(line.split('\t',1) for line in document.splitlines()[1:])
            original=fields(rows[1]['document'])
            normal_fields=[value for key,value in original.items() if key.endswith('features.normal')]
            self.assertTrue(normal_fields);self.assertTrue(all(value=='none' for value in normal_fields))
            before,after=fields(rows[3]['document']),fields(rows[5]['document'])
            changed={key for key in before if before[key]!=after[key]}
            self.assertTrue(any('normal' in key.lower() for key in changed))
            self.assertTrue(all('normal' in key.lower() or 'revision' in key.lower() for key in changed),changed)

    def test_project_mesh_emission_renderer_reopen_and_atomic_rejects(self):
        from vfx_mesh_shapes import arc_ribbon
        with tempfile.TemporaryDirectory() as temporary:
            root=Path(temporary);payload,mesh=arc_ribbon();(root/'curve.svxm').write_bytes(payload)
            rows=self.invoke(root,[dict(op='resource.mesh',path='curve.svxm',alias='own.arc',max_vertices=mesh['vertices'],
                max_indices=mesh['indices'],basis='SOLUM_Y_UP'),
                dict(op='resources.save',path='mesh.svfxpack',provenance='Own procedural spatial fixture'),
                dict(op='pack.open',path='mesh.svfxpack'),dict(op='layer.add',id='arc'),
                dict(op='layer.resources',id='arc',mesh='@own.arc',mask='hero_atlas'),
                dict(op='layer.renderer',id='arc',renderer='MESH'),dict(op='layer.spawn',id='arc',shape='POINT'),
                dict(op='layer.emission',id='arc',budget=1,lifetime=1.4,radius=0),dict(op='export'),
                dict(op='undo'),dict(op='redo'),dict(op='export'),dict(op='save',path='arc.svfx')])
            self.assertTrue(all(r['status']=='PASS' for r in rows),[r for r in rows if r['status']!='PASS'])
            self.assertEqual(rows[8]['document'],rows[11]['document'])
            loaded=self.invoke(root,[dict(op='pack.open',path='mesh.svfxpack'),dict(op='load',path='arc.svfx'),
                dict(op='export'),dict(op='layer.emission',id='arc',budget=129,lifetime=1,radius=0),
                dict(op='layer.renderer',id='arc',renderer='VOLUME_HOOK'),
                dict(op='layer.emission',id='arc',budget=0,lifetime=1,radius=0),dict(op='export')])
            self.assertEqual(loaded[2]['document'],rows[8]['document']);self.assertEqual(loaded[6]['document'],loaded[2]['document'])
            self.assertEqual(loaded[3]['status'],'REJECTED');self.assertEqual(loaded[4]['status'],'REJECTED')
            self.assertEqual(loaded[5]['status'],'REJECTED')

    def invoke(self,project,commands):
        self.assertTrue(CLI.is_file(),'A07 JSON authoring entrypoint missing')
        run=subprocess.run(['python',str(CLI),'--project',str(project)],
            input=json.dumps(dict(schema='solum.vfx.commands/v1',commands=commands)),
            text=True,capture_output=True,timeout=90)
        self.assertEqual(run.returncode,0,run.stderr+'\n'+run.stdout)
        return json.loads(run.stdout)['results']

    def test_create_edit_undo_redo_save_load_same_owner(self):
        with tempfile.TemporaryDirectory() as temporary:
            root=Path(temporary)
            rows=self.invoke(root,[dict(op='create',archetype='FIRE'),
                dict(op='layer.add',id='cli.layer'),dict(op='export'),
                dict(op='layer.size',id='cli.layer',value=.5),dict(op='export'),
                dict(op='undo'),dict(op='export'),dict(op='redo'),
                dict(op='save',path='effect.svfx'),dict(op='load',path='effect.svfx'),
                dict(op='export'),dict(op='inspect'),dict(op='capabilities'),dict(op='validate')])
            self.assertTrue(all(row['status']=='PASS' for row in rows),[r for r in rows if r['status']!='PASS'])
            self.assertEqual(rows[2]['document'],rows[6]['document'])
            self.assertNotEqual(rows[2]['document'],rows[4]['document'])
            self.assertEqual(rows[4]['document'],rows[10]['document'])
            self.assertIn('cli.layer',[layer['id'] for layer in rows[11]['layers']])
            self.assertTrue((root/'effect.svfx').is_file())
            self.assertEqual(rows[13]['runtime_visual_status'],'NOT_RUN')

    def test_rejects_stale_unknown_and_path_escape_without_mutation(self):
        with tempfile.TemporaryDirectory() as temporary:
            root=Path(temporary)
            rows=self.invoke(root,[dict(op='export'),
                dict(op='create',archetype='FIRE',expected_revision=0),
                dict(op='not.an.operation'),dict(op='save',path='../escape.svfx'),
                dict(op='export')])
            self.assertEqual(rows[0]['document'],rows[4]['document'])
            for row in rows[1:4]:
                self.assertEqual(row['status'],'REJECTED')
                for field in ('OWNER','REASON_CODE','INPUT_STATE','EXPECTED','ACTUAL','ACTION_TAKEN'):
                    self.assertIn(field,row)
            self.assertFalse((root.parent/'escape.svfx').exists())

    def test_resources_gesture_pack_and_document_reopen(self):
        with tempfile.TemporaryDirectory() as temporary:
            root=Path(temporary);Image.new('RGBA',(32,32),(240,80,20,200)).save(root/'user.png')
            rows=self.invoke(root,[dict(op='resource.texture',path='user.png',alias='user.color',data=False),
                dict(op='resources.save',path='resources.svfxpack',provenance='Own original fixture'),
                dict(op='pack.open',path='resources.svfxpack'),dict(op='layer.add',id='user.layer'),
                dict(op='layer.texture',id='user.layer',texture='@user.color',columns=1,rows=1),
                dict(op='gesture',id='user.layer',target='OPACITY',curve_id='user.opacity',
                     x=[0,.5,1],y=[0,1,0],min=0,max=1,smoothing=0,max_deviation=0),
                dict(op='save',path='effect.svfx'),dict(op='export')])
            self.assertTrue(all(r['status']=='PASS' for r in rows),[r for r in rows if r['status']!='PASS'])
            loaded=self.invoke(root,[dict(op='pack.open',path='resources.svfxpack'),
                dict(op='load',path='effect.svfx'),dict(op='export')])
            self.assertTrue(all(r['status']=='PASS' for r in loaded),[r for r in loaded if r['status']!='PASS'])
            self.assertEqual(rows[-1]['document'],loaded[-1]['document'])
            self.assertIn(rows[0]['resource_id'],loaded[-1]['document'])
            baked=self.invoke(root,[dict(op='pack.open',path='resources.svfxpack'),
                dict(op='layer.baked',id='clip',texture=rows[0]['resource_id'],columns=2,rows=1,
                    frames=2,duration=1,onset=.2,repeat=True,fade_in=.1,fade_out=.1,size=.5),
                dict(op='validate'),dict(op='save',path='baked.svfx')])
            self.assertTrue(all(r['status']=='PASS' for r in baked),[r for r in baked if r['status']!='PASS'])

    def test_add_initialize_module_after_update_modules_is_one_transaction(self):
        with tempfile.TemporaryDirectory() as temporary:
            rows=self.invoke(Path(temporary),[dict(op='layer.add',id='flow'),dict(op='export'),
                dict(op='module.add',id='flow',module_id='flow.direction',type='BEAM_DIRECTION',
                    x=1,y=0,z=0,value=0),dict(op='export'),dict(op='undo'),dict(op='export'),
                dict(op='redo'),dict(op='validate')])
            self.assertTrue(all(row['status']=='PASS' for row in rows),[r for r in rows if r['status']!='PASS'])
            self.assertEqual(rows[1]['document'],rows[5]['document'])
            self.assertIn('flow.direction',rows[3]['document'])
            self.assertEqual(rows[2]['document_revision'],rows[0]['document_revision']+1)

    def test_atomic_layer_selection_keeps_consistent_subgraph(self):
        with tempfile.TemporaryDirectory() as temporary:
            rows=self.invoke(Path(temporary),[dict(op='create',archetype='PROJECTILE'),
                dict(op='export'),dict(op='layers.keep',ids=['projectile_trail']),
                dict(op='inspect'),dict(op='undo'),dict(op='export'),
                dict(op='layers.keep',ids=['missing']),dict(op='export')])
            self.assertEqual(rows[2]['status'],'PASS',rows[2])
            self.assertEqual([r['id'] for r in rows[3]['layers']],['projectile_trail'])
            self.assertEqual(rows[1]['document'],rows[5]['document'])
            self.assertEqual(rows[6]['status'],'REJECTED')
            self.assertEqual(rows[5]['document'],rows[7]['document'])

    def test_dependencies_are_catalog_backed_including_fire_atlas(self):
        with tempfile.TemporaryDirectory() as temporary:
            rows=self.invoke(Path(temporary),[dict(op='create',archetype='FIRE'),dict(op='dependencies')])
            self.assertEqual(rows[-1]['status'],'PASS',rows[-1])
            paths=[r['packaged_path'] for r in rows[-1]['resources']]
            self.assertTrue(any(p.endswith('effekseer_cc0_fire_flipbook_4x4.png') for p in paths))
            for row in rows[-1]['resources']:
                if row['packaged_path'].startswith('env/'):
                    self.assertEqual(len(row['sha256']),64)
                    self.assertGreater(row['bytes'],0)

    def test_explicit_creation_settings_are_one_transaction(self):
        with tempfile.TemporaryDirectory() as temporary:
            rows=self.invoke(Path(temporary),[dict(op='create',archetype='FIRE',theme='SOLAR_GOLD',
                speed=2,size=1.45,duration=2.6,sparks=28,attachment='WORLD'),dict(op='export')])
            self.assertEqual(rows[0]['status'],'PASS',rows[0])
            self.assertEqual(rows[0]['document_revision'],2)
            document=rows[1]['document']
            self.assertIn('recipe.theme\tSOLAR_GOLD',document)
            self.assertIn('recipe.attachment\tWORLD',document)
            self.assertIn('recipe.speed\t0x1.0p1',document)

    def test_unknown_field_and_symlink_cannot_mutate(self):
        with tempfile.TemporaryDirectory() as temporary:
            root=Path(temporary);(root/'outside').symlink_to(root.parent,target_is_directory=True)
            rows=self.invoke(root,[dict(op='export'),dict(op='create',archetype='FIRE',typo=True),
                dict(op='save',path='outside/escape.svfx'),dict(op='export')])
            self.assertEqual(rows[0]['document'],rows[-1]['document'])
            self.assertEqual(rows[1]['REASON_CODE'],'COMMAND_UNKNOWN_FIELD')
            self.assertEqual(rows[2]['REASON_CODE'],'PROJECT_SYMLINK_ESCAPE')

    def test_duplicate_json_key_nonfinite_and_bad_batch_reject(self):
        self.assertTrue(CLI.is_file())
        with tempfile.TemporaryDirectory() as temporary:
            for raw in ['{"schema":"x","schema":"solum.vfx.commands/v1","commands":[]}',
                        '{"schema":"solum.vfx.commands/v1","commands":[{"op":"layer.size","value":NaN}]}',
                        '{"schema":"solum.vfx.commands/v1","commands":[]}']:
                run=subprocess.run(['python',str(CLI),'--project',temporary],input=raw,
                    text=True,capture_output=True,timeout=10)
                self.assertNotEqual(run.returncode,0)
                result=json.loads(run.stdout);self.assertEqual(result['status'],'REJECTED')
                self.assertIn('REASON_CODE',result)

if __name__=='__main__':unittest.main()
