import copy
import json
import os
import sys
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import ue_stage2_lava_material_source_contract as subject


class KernelTests(unittest.TestCase):
    def evaluate(self, dynamic, sample, valid=1):
        return subject.evaluate((2,3,4,.01), {0:(dynamic,0,0,0)}, 1, valid,
                                (0,0), (0,0), (0,0), lambda *args:(sample,0,0,1))

    def test_dissolve_less_equal_greater(self):
        self.assertEqual([self.evaluate(d,.5)['opacity_mask'] for d in (.4,.5,.6)], [1,0,0])

    def test_missing_valid_mask_uses_default_not_live_value(self):
        self.assertEqual(self.evaluate(0,.5,valid=0)['opacity_mask'],0)

    def test_color_alpha_not_graph_opacity(self):
        self.assertEqual(self.evaluate(0,.5), dict(emissive=(2,3,4),opacity=1,opacity_mask=1))

    def test_query_receives_tiled_footprint(self):
        calls=[]
        def query(*args):
            calls.append(args)
            return (.5,0,0,1)
        subject.evaluate((1,1,1,1), {}, 0, 0, (1,2), (.2,.4), (.4,.8), query)
        self.assertEqual(calls,[((2.5,5),(.5,1),(1,2))])


@unittest.skipUnless(all(os.getenv(k) for k in ('SOLUM_STAGE2_LEDGER','SOLUM_STAGE2_SOURCE_ROOT','SOLUM_STAGE2_EDITOR_ARCHIVE')), 'saved source inputs required')
class SavedTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data=json.loads(Path(os.environ['SOLUM_STAGE2_LEDGER']).read_bytes())
        cls.root=Path(os.environ['SOLUM_STAGE2_SOURCE_ROOT'])
        cls.cache=cls.root.parent/'stage2_export_cache'
        cls.index=json.loads(Path(os.environ['SOLUM_STAGE2_EDITOR_ARCHIVE']).with_name('index.json').read_bytes())
        cls.audit=json.loads((cls.root.parent/'stage2_material_instance_chain_audit.json').read_bytes())

    def test_real_graph_and_source_hashes(self):
        row, hashes=subject.inspect(self.data,self.cache,self.index,self.root,self.audit)
        self.assertEqual(len(row['nodes']),7)
        self.assertEqual(len(row['authored_only']),2)
        self.assertEqual(len(hashes),6)

    def test_atlas_source_identities_used_by_pending_common_kernel(self):
        self.assertEqual(len(subject.kernel.verify_curve_atlas_sources(self.root/subject.mi.UE_COMMIT)),2)

    def test_missing_original_authority_rejected(self):
        audit=copy.deepcopy(self.audit);audit['original_package_verification']={}
        with self.assertRaisesRegex(ValueError,'AUTHORITY_MISSING'):
            subject.inspect(self.data,self.cache,self.index,self.root,audit)

    def test_only_exact_source_item_promoted(self):
        row, hashes=subject.inspect(self.data,self.cache,self.index,self.root,self.audit)
        d=copy.deepcopy(self.data);subject.publish(d,row,hashes)
        target='MATERIAL_CHAIN_OBJECT::'+subject.PATH
        for key,item in self.data['stage2_active_dependency_worklist']['items'].items():
            if key!=target:
                self.assertEqual(item['control']['version_proofs'],d['stage2_active_dependency_worklist']['items'][key]['control']['version_proofs'])
        rule=d['stage2_active_dependency_worklist']['items'][target]['control']['version_proofs'][subject.VERSION]['rule']
        self.assertEqual(rule['execution'],'NOT_TESTED')


if __name__=='__main__': unittest.main()
