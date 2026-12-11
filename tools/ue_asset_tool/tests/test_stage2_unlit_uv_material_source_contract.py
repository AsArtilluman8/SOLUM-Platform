import copy
import json
import os
import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import ue_stage2_unlit_uv_material_source_contract as subject


class FormulaTests(unittest.TestCase):
    def run_value(self,**overrides):
        self.queries=[]
        def query(*args):
            self.queries.append(args)
            return (2.,3.,4.,.5)
        args=dict(particle_color=(1.,2.,3.,.8),vertex_alpha=.5,dynamic_slots={0:(.2,0,0,0)},compiled_mask=1,valid_mask=1,
                  uv=(.25,.5),ddx=(.1,.2),ddy=(.3,.4),uv_parameter=(1.,1.,1.,1.),movement_parameter=.7,
                  debug_movement=False,depthfade=2.,scene_depth=12.,pixel_depth=10.,mobile=False,texture_query=query)
        args.update(overrides)
        return subject.evaluate(**args)

    def test_uv_offset_and_scaled_footprint(self):
        out=self.run_value()
        self.assertAlmostEqual(out['sampled_uv'][0],1.5)
        self.assertAlmostEqual(out['sampled_uv'][1],1.3)
        self.assertEqual(self.queries[0][1:],((.2,.4),(.6,.8)))

    def test_static_true_does_not_read_dormant_dynamic(self):
        out=self.run_value(debug_movement=True,dynamic_slots={})
        self.assertAlmostEqual(out['sampled_uv'][1],.8)

    def test_missing_validity_uses_default_movement_one(self):
        self.assertEqual(self.run_value(valid_mask=0)['sampled_uv'],(1.5,.5))

    def test_remap_is_not_clamped(self):
        self.assertEqual(self.run_value(debug_movement=True,movement_parameter=2.)['sampled_uv'],(1.5,-.5))

    def test_alpha_has_uv_and_vertex_factors(self):
        out=self.run_value();self.assertEqual(out['emissive'],(2.,6.,12.))
        self.assertAlmostEqual(out['opacity'],.2)
        self.assertEqual(self.run_value(vertex_alpha=0)['opacity'],0)
        self.assertEqual(self.run_value(uv=(.25,0))['opacity'],0)

    def test_depth_fade_and_unknown_static(self):
        self.assertEqual(self.run_value(scene_depth=10.)['opacity'],0)
        with self.assertRaisesRegex(ValueError,'STATIC_BOOL_REQUIRED'):
            self.run_value(debug_movement=None)


@unittest.skipUnless(all(os.getenv(k) for k in ('SOLUM_STAGE2_LEDGER','SOLUM_STAGE2_SOURCE_ROOT','SOLUM_STAGE2_EDITOR_ARCHIVE')),'saved source required')
class SavedTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data=json.loads(Path(os.environ['SOLUM_STAGE2_LEDGER']).read_bytes())
        cls.root=Path(os.environ['SOLUM_STAGE2_SOURCE_ROOT'])
        cls.cache=cls.root.parent/'stage2_export_cache'
        cls.index=json.loads(Path(os.environ['SOLUM_STAGE2_EDITOR_ARCHIVE']).with_name('index.json').read_bytes())
        cls.audit=json.loads((cls.root.parent/'stage2_material_instance_chain_audit.json').read_bytes())

    def test_actual_graph_retains_connected_remap(self):
        row,hashes=subject.inspect(self.data,self.cache,self.index,self.root,self.audit)
        self.assertEqual(len(row['nodes']),26)
        self.assertEqual(len(row['authored_only']),1)
        self.assertIn('/Script/InterchangeImport.MaterialExpressionRemap',row['classes'])
        self.assertEqual(len(hashes),7)

    def test_missing_original_provenance_rejected(self):
        audit=copy.deepcopy(self.audit);audit['original_package_verification']={}
        with self.assertRaisesRegex(ValueError,'AUTHORITY_MISSING'):
            subject.inspect(self.data,self.cache,self.index,self.root,audit)

    def test_only_exact_item_published(self):
        row,hashes=subject.inspect(self.data,self.cache,self.index,self.root,self.audit)
        d=copy.deepcopy(self.data);subject.publish(d,row,hashes)
        for key,r in self.data['stage2_active_dependency_worklist']['items'].items():
            if key!='MATERIAL_CHAIN_OBJECT::'+subject.PATH:
                self.assertEqual(r['control']['version_proofs'],d['stage2_active_dependency_worklist']['items'][key]['control']['version_proofs'])


if __name__=='__main__':unittest.main()
