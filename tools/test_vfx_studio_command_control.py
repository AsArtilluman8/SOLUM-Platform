"""Native command controls stay editable and preserve immutable source fixtures."""
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from vfx_studio_examples import commands
from vfx_studio_command_control import prepare


class CommandControlTests(unittest.TestCase):
    def test_duration_edit_retains_authored_layers_and_reopens(self):
        with tempfile.TemporaryDirectory() as temporary:
            root=Path(temporary);source=root/'source';effect=source/'fire';effect.mkdir(parents=True)
            commands(effect,[dict(op='create',archetype='FIRE'),dict(op='layer.add',id='custom.lobe'),
                dict(op='save',path='effect.svfx')])
            (source/'examples.json').write_text(json.dumps(dict(schema='solum.vfx.studio-review/v2',
                examples=[dict(id='fire',resource_pack=None,host_status='PASS')])))
            prepare(source,root/'out',effect='fire',edits=[dict(op='recipe.duration',value=3.8)])
            result=commands(root/'out/fire',[dict(op='load',path='effect.svfx'),dict(op='export')])[-1]['document']
            fields=dict(line.split('\t',1) for line in result.splitlines()[1:] if '\t' in line)
            self.assertAlmostEqual(float.fromhex(fields['recipe.durationSeconds']),3.8,places=5)
            self.assertIn('custom.lobe',fields.values())
            original=(effect/'effect.svfx').read_text()
            self.assertEqual(result.split('system.id\t',1)[1],original.split('system.id\t',1)[1])
            with self.assertRaises(ValueError):
                prepare(source,root/'invalid',effect='fire',edits=[dict(op='recipe.duration',value=.1)])
            self.assertFalse((root/'invalid').exists())
            self.assertEqual((effect/'effect.svfx').read_text(),original)

    def test_curve_commands_reopen_without_mutating_source(self):
        with tempfile.TemporaryDirectory() as temporary:
            root=Path(temporary);source=root/'source';effect=source/'fire';effect.mkdir(parents=True)
            commands(effect,[dict(op='create',archetype='FIRE'),dict(op='save',path='effect.svfx')])
            (source/'examples.json').write_text(json.dumps(dict(schema='solum.vfx.studio-review/v2',
                examples=[dict(id='fire',resource_pack=None,host_status='PASS')])))
            before=(effect/'effect.svfx').read_bytes()
            edits=[dict(op='layer.emission',id='fire_body',budget=1,lifetime=.4,radius=0),
                dict(op='gesture',id='fire_body',target='OPACITY',curve_id='pulse',x=[0,.2,1],y=[0,1,0],
                     min=0,max=1,smoothing=0,max_deviation=0),
                dict(op='material.source',id='fire_body',field='dissolve',kind='CURVE_OVER_LIFETIME',
                     times=[0,.2,1],values=[0,.1,1]),
                dict(op='material.gradient',id='fire_body',start=[3,1,.1,1],end=[.4,.05,.01,0]),
                dict(op='material.erosion',id='fire_body',mask='effekseer_cc0.noise03',scale_u=2,scale_v=1,
                     scroll_u=.2,scroll_v=-.3,invert=False)]
            result=prepare(source,root/'out',effect='fire',edits=edits)
            self.assertEqual((effect/'effect.svfx').read_bytes(),before)
            self.assertEqual(result['control']['operation_count'],5)
            self.assertTrue(result['examples'][0]['layers'])
            output=root/'out/fire'
            rows=commands(output,[dict(op='load',path='effect.svfx'),dict(op='export')])
            self.assertEqual(hashlib.sha256(rows[-1]['document'].encode()).hexdigest(),result['examples'][0]['document_sha256'])
            self.assertIn('pulse',rows[-1]['document'])
            with self.assertRaises(FileExistsError):prepare(source,root/'out',effect='fire',edits=edits)

    def test_non_edit_commands_reject_before_publication(self):
        with tempfile.TemporaryDirectory() as temporary:
            root=Path(temporary)
            for op in ('save','load','create','pack.open','resources.save','export','undo'):
                with self.assertRaisesRegex(ValueError,'COMMAND_CONTROL_'):
                    prepare(root,root/op,effect='fire',edits=[dict(op=op)])
                self.assertFalse((root/op).exists())


if __name__=='__main__':unittest.main()
