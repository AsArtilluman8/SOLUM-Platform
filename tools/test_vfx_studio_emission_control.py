import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from vfx_studio_examples import commands
from vfx_studio_material_control import prepare


class EmissionControlTests(unittest.TestCase):
    def test_palette_can_target_one_layer_without_recoloring_smoke_and_other_roles(self):
        with tempfile.TemporaryDirectory() as temporary:
            root=Path(temporary);source=root/'source';fire=source/'fire';fire.mkdir(parents=True)
            commands(fire,[dict(op='create',archetype='FIRE'),dict(op='save',path='effect.svfx')])
            (source/'examples.json').write_text(json.dumps(dict(schema='solum.vfx.studio-review/v2',
                examples=[dict(id='fire',resource_pack=None)])))
            before=(fire/'effect.svfx').read_text();out=root/'out'
            result=prepare(source,out,effect='fire',channel='EMISSIVE',resource=None,strength=4,
                emission_mode='DENSITY_RGB',ramp_keys=[[0,.08,0,0],[1,1,.9,.6]],layers=['fire_body'])
            after=(out/'fire/effect.svfx').read_text()
            a=dict(line.split('\t',1) for line in before.splitlines()[1:]);b=dict(line.split('\t',1) for line in after.splitlines()[1:])
            prefix=next(key.rsplit('.id',1)[0] for key,value in a.items() if key.endswith('.id') and value=='fire_body')
            changed={key for key in set(a)|set(b) if a.get(key)!=b.get(key)}
            self.assertTrue(changed)
            # RGB enables authoring/v2 globally; it explicitly writes SCALAR on
            # otherwise unchanged legacy layers. Normalize that schema default.
            self.assertFalse([key for key in changed if not key.endswith('.revision')
                and not key.startswith(prefix+'.material.')
                and not(key.endswith('.features.emissionMode') and a.get(key,'SCALAR')==b.get(key,'SCALAR'))])
            self.assertEqual(result['layers'],['fire_body']);self.assertEqual((fire/'effect.svfx').read_text(),before)
            for selection in (['missing'],[['invalid']],[],['fire_body','fire_body']):
                with self.subTest(selection=selection),self.assertRaisesRegex(ValueError,'CONTROL_'):
                    prepare(source,root/'rejected',effect='fire',channel='EMISSIVE',resource=None,strength=4,
                        emission_mode='DENSITY_RGB',ramp_keys=[[0,0,0,0],[1,1,1,1]],layers=selection)
                self.assertFalse((root/'rejected').exists())

    def test_canonical_mode_only_control_preserves_every_other_field(self):
        with tempfile.TemporaryDirectory() as temporary:
            root=Path(temporary);source=root/'source';fire=source/'fire';fire.mkdir(parents=True)
            commands(fire,[dict(op='create',archetype='FIRE'),dict(op='save',path='effect.svfx')])
            (source/'examples.json').write_text(json.dumps(dict(schema='solum.vfx.studio-review/v2',
                examples=[dict(id='fire',resource_pack=None)])))
            original={p.relative_to(source):hashlib.sha256(p.read_bytes()).hexdigest() for p in source.rglob('*') if p.is_file()}
            scalar=root/'scalar';rgb=root/'rgb'
            prepare(source,scalar,effect='fire',channel='EMISSIVE',resource='none',strength=4,
                    emission_mode='SCALAR',ramp_keys=[[0,.2,0,0],[1,1,1,1]])
            prepare(scalar,rgb,effect='fire',channel='EMISSIVE',resource=None,strength=None,emission_mode='DENSITY_RGB')
            def fields(path):return dict(row.split('\t',1) for row in path.read_text().splitlines()[1:])
            a,b=fields(scalar/'fire/effect.svfx'),fields(rgb/'fire/effect.svfx')
            self.assertTrue((rgb/'fire/effect.svfx').read_text().startswith('solum.vfx.authoring/v2\n'))
            for key,value in a.items():
                if not key.endswith('.revision'):self.assertEqual(value,b[key],key)
            additions=set(b)-set(a)
            self.assertTrue(additions);self.assertTrue(all(k.endswith('.features.emissionMode') for k in additions))
            self.assertEqual((scalar/'fire/emission_ramp.png').read_bytes(),(rgb/'fire/emission_ramp.png').read_bytes())
            prepare(rgb,root/'disabled',effect='fire',channel='EMISSIVE',resource='none',strength=0,emission_mode='SCALAR')
            self.assertTrue((root/'disabled/fire/effect.svfx').read_text().startswith('solum.vfx.authoring/v1\n'))
            self.assertEqual(original,{p.relative_to(source):hashlib.sha256(p.read_bytes()).hexdigest() for p in source.rglob('*') if p.is_file()})
            with self.assertRaises(FileExistsError):
                prepare(source,rgb,effect='fire',channel='EMISSIVE',resource=None,strength=None,emission_mode='SCALAR')

    def test_invalid_mode_rejects_without_publication(self):
        with tempfile.TemporaryDirectory() as temporary:
            root=Path(temporary);source=root/'source';source.mkdir()
            (source/'examples.json').write_text(json.dumps(dict(schema='solum.vfx.studio-review/v2')))
            with self.assertRaisesRegex(ValueError,'CONTROL_EMISSION_MODE'):
                prepare(source,root/'out',effect='fire',channel='NORMAL',resource='none',strength=0,emission_mode='DENSITY_RGB')
            self.assertFalse((root/'out').exists())


if __name__=='__main__':unittest.main()
