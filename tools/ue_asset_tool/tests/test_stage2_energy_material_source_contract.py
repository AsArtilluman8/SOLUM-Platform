import copy
import json
import os
from pathlib import Path
import sys
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import ue_stage2_energy_material_source_contract as subject


class FormulaTests(unittest.TestCase):
    def value(self,**changes):
        self.queries=[]
        def query(resource,uv,sampler):
            self.queries.append((resource,uv,sampler))
            return (.8,.6,.4,1.) if resource=='Tile Tex' else ((1.,1.,1.,1.) if resource=='CurveAtlas' else (0.,0.,0.,1.))
        args=dict(uv=(.3,.4),particle_color=(1.,2.,3.,.5),vertex_alpha=.5,
          dynamic_slots={0:(.2,1.,1.,.7)},compiled_mask=1,valid_mask=1,current_game_time=2.,
          parameters={'Curve Control':(1.,0.,.8,0.),'MultiplyLerp':(1.,1.,1.,.5),
            'Noise UV':(1.,1.,0.,99.),'Noise2 UV':(1.,1.,.1,.2),
            'Tile UV':(1.,1.,.3,.4),'Tile Control':(-2.,2.,5.,0.),
            'Refraction':(0.,1.,0.,2.),'Noise':-1.,'Noise2':.5,'Depthfade':100.},
          use_dynamic_offset=False,use_depthfade=False,offset_row=0.,mask_row=2.,atlas_height=256.,
          scene_depth=20.,pixel_depth=10.,mobile=False,texture_query=query)
        args.update(changes)
        return subject.evaluate(**args)

    def test_crop_exact_edges_and_no_clamp_in_custom_clamps(self):
        self.assertEqual([subject.crop((v,v)) for v in (-.1,0.,.1,1.,1.01)],[0.,0.,1.,1.,0.])
        self.assertEqual(subject.crop((0.,.5),(2.,1.)),-1.)

    def test_power_zero_negative_source_semantics(self):
        self.assertEqual(subject.positive_power(-2.,.5),0.)
        self.assertEqual(subject.positive_power(0.,-1.),0.)
        self.assertEqual(subject.positive_power(2.,3.),8.)

    def test_current_game_time_pans_both_noise_and_tile(self):
        self.value()
        self.assertEqual(self.queries[3][1],(.5,.8))
        self.assertAlmostEqual(self.queries[5][1][0],.9)
        self.assertAlmostEqual(self.queries[5][1][1],1.2)

    def test_noise_y_offset_is_dynamic_alpha_not_noise_uv_alpha(self):
        self.value()
        self.assertAlmostEqual(self.queries[0][1][1],1.1)

    def test_atlas_row_centers_use_texture_height(self):
        self.value()
        self.assertEqual(self.queries[1],('CurveAtlas',(.4,.5/256),'SAMPLERTYPE_LinearColor'))
        self.assertEqual(self.queries[2],('CurveAtlas',(.4,2.5/256),'SAMPLERTYPE_LinearColor'))

    def test_effective_sampler_and_three_rgb_requests(self):
        self.value()
        queries=self.queries[4:]
        self.assertEqual(len(queries),3)
        self.assertTrue(all(q[2]=='SAMPLERTYPE_LinearColor' for q in queries))
        self.assertAlmostEqual(queries[0][1][0]-queries[1][1][0],.005)
        self.assertAlmostEqual(queries[1][1][0]-queries[2][1][0],.005)

    def test_refraction_does_not_follow_depth_or_vertex_alpha(self):
        base=self.value()
        changed=self.value(vertex_alpha=0.,use_depthfade=True)
        self.assertEqual(changed['opacity'],0.)
        self.assertEqual(changed['refraction'],base['refraction'])
        self.assertAlmostEqual(base['refraction'],1.04)
        self.assertEqual(base['normal'],(0.,1.,0.))

    def test_static_offset_and_invalid_static(self):
        self.assertAlmostEqual(self.value(use_dynamic_offset=True)['offset'],.6)
        with self.assertRaisesRegex(ValueError,'STATIC_BOOL_REQUIRED'):
            self.value(use_dynamic_offset=None)

    def test_noise_uv_alpha_and_tile_desaturation_are_not_clamped(self):
        value=self.value()
        grey=.8*.3+.6*.59+.4*.11
        expected=(.8*3.-grey*2.)*2.
        self.assertAlmostEqual(value['emissive'][0],expected)
        self.assertAlmostEqual(value['opacity'],.2)


@unittest.skipUnless(all(os.getenv(k) for k in ('SOLUM_STAGE2_LEDGER','SOLUM_STAGE2_SOURCE_ROOT','SOLUM_STAGE2_EDITOR_ARCHIVE')),'saved inputs required')
class SavedTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data=json.loads(Path(os.environ['SOLUM_STAGE2_LEDGER']).read_bytes())
        cls.root=Path(os.environ['SOLUM_STAGE2_SOURCE_ROOT'])
        cls.cache=cls.root.parent/'stage2_export_cache'
        cls.index=json.loads(Path(os.environ['SOLUM_STAGE2_EDITOR_ARCHIVE']).with_name('index.json').read_bytes())
        cls.audit=json.loads((cls.root.parent/'stage2_material_instance_chain_audit.json').read_bytes())
        cls.dep=cls.root.parent/'stage2_particle_material_dependency_audit.json'

    def inspect(self,audit=None):
        return subject.inspect(self.data,self.cache,self.index,self.root,audit or self.audit,self.dep)

    def test_real_graphs_and_preverified_function_join(self):
        graphs,bindings,hashes=self.inspect()
        self.assertEqual(len(graphs[subject.PATH]['nodes']),82)
        self.assertEqual(len(graphs[subject.PATH]['authored_only']),5)
        self.assertEqual(len(graphs),5)
        self.assertEqual(len(bindings),10)
        self.assertEqual(len(hashes),10)

    def test_missing_original_authority_rejected(self):
        audit=copy.deepcopy(self.audit);audit['original_package_verification']={}
        with self.assertRaisesRegex(ValueError,'AUTHORITY_MISSING'):
            self.inspect(audit)

    def test_exact_material_only_source_promotion(self):
        graphs,bindings,hashes=self.inspect()
        data=copy.deepcopy(self.data);subject.publish(data,graphs,bindings,hashes)
        for key,r in self.data['stage2_active_dependency_worklist']['items'].items():
            if key!='MATERIAL_CHAIN_OBJECT::'+subject.PATH:
                self.assertEqual(r['control']['version_proofs'],data['stage2_active_dependency_worklist']['items'][key]['control']['version_proofs'])
        rule=data['stage2_active_dependency_worklist']['items']['MATERIAL_CHAIN_OBJECT::'+subject.PATH]['control']['version_proofs'][subject.VERSION]['rule']
        self.assertEqual(rule['execution'],'NOT_TESTED')


if __name__=='__main__':unittest.main()
