"""Candidate recipe guards, not artistic acceptance or GPU simulation tests."""
import tempfile
import unittest
from pathlib import Path
from PIL import Image
from vfx_studio_quality_examples import layers,lossless_png,program_source
from vfx_material_program import compile_program


class QualityCandidateTests(unittest.TestCase):
    def test_normalized_atlas_does_not_require_integer_pixel_cells(self):
        from vfx_studio_examples import commands
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);Image.new('RGBA',(13,11),(200,100,40,200)).save(root/'atlas.png')
            prefix=[dict(op='resource.texture',path='atlas.png',alias='atlas',data=False),
                dict(op='resources.save',path='atlas.svfxpack',provenance='Fractional normalized-UV cell contract'),
                dict(op='pack.open',path='atlas.svfxpack'),dict(op='create',archetype='SMOKE')]
            clip=dict(op='layer.baked',id='fractional',texture='@atlas',columns=5,rows=5,frames=25,
                      duration=1,onset=0,repeat=False,fade_in=.04,fade_out=.1,size=1)
            try:rows=commands(root,prefix+[clip,dict(op='validate')])
            except ValueError as error:self.fail('Valid normalized atlas rejected: '+str(error))
            self.assertTrue(all(r['status']=='PASS' for r in rows))
            # At least one texel per frame per axis remains a real lower bound.
            with self.assertRaises(ValueError):commands(root,prefix+[dict(clip,columns=16,frames=80)])

    def test_impact_and_wave_have_distinct_causal_timelines_without_repeat(self):
        impact,ii=layers('impact');wave,wi=layers('wave')
        self.assertEqual(len(ii),6);self.assertEqual(len(wi),8)
        self.assertTrue(all(not row['repeat'] for row in impact+wave if row['op']=='layer.baked'))
        phases=[r['onset'] for r in wave if r['op']=='layer.baked' and '.thermal.' in r['id']]
        self.assertEqual(phases,[.18,.37,.56])
        self.assertTrue(any(r['op']=='module.add' and r['type']=='INITIAL_VELOCITY'
                            and r['x']==2.8 for r in wave))
        for rows in (impact,wave):
            for row in rows:
                if row['op']=='module.add':self.assertEqual(set(row),{'op','id','module_id','type','x','y','z','value'})
            self.assertTrue(any(r.get('type')=='GRAVITY' for r in rows))

    def test_shared_front_material_consumes_particle_age_and_qualified_textures(self):
        result=compile_program(program_source('profile.abc','noise.abc'))
        self.assertIn('solumParticleNormalizedAge',result['required_inputs'])
        self.assertEqual({r['resource'] for r in result['textures']},{'profile.abc','noise.abc'})
        self.assertEqual({r['name'] for r in result['parameters']},{'Warp','Radiance'})

    def test_lossless_container_compression_preserves_input_pixels_and_source(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);a=root/'raw.png';b=root/'compressed.png'
            Image.new('RGBA',(64,64),(123,40,7,83)).save(a,compress_level=0)
            original=a.read_bytes();receipt=lossless_png(a,b)
            self.assertEqual(a.read_bytes(),original);self.assertTrue(receipt['pixel_identity'])
            self.assertLess(b.stat().st_size,a.stat().st_size)


if __name__=='__main__':unittest.main()
