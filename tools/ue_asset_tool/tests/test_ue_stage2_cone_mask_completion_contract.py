import copy
import json
import os
from pathlib import Path
import sys
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import ue_stage2_cone_mask_completion_contract as s


class Geometry(unittest.TestCase):
    def test_no_half_angle_and_radial_selection(self):
        self.assertEqual(s.cone_reference((1,0,0),(1,0,0),(0,0,0),45,45,0,2,False),1)
        self.assertAlmostEqual(s.cone_reference((1,0,0),(1,0,0),(0,0,0),45,45,0,2,True),.5)
        self.assertEqual(s.cone_reference((1,0,0),(0,1,0),(0,0,0),45,45,0,2,False),0)

    def test_degenerate_inputs_not_full_coverage(self):
        self.assertEqual(s.cone_reference((0,0,0),(1,0,0),(0,0,0),45,45,0,2,False),0)
        self.assertEqual(s.cone_reference((1,0,0),(0,0,0),(0,0,0),45,45,0,2,False),0)
        self.assertEqual(s.cone_reference((1,0,0),(1,0,0),(0,0,0),-1,0,0,2,False),0)


@unittest.skipUnless(all(os.getenv(n) for n in ('SOLUM_STAGE2_LEDGER','SOLUM_STAGE2_EDITOR_ARCHIVE','SOLUM_STAGE2_UE_SOURCE')),'exact source inputs required')
class Saved(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data=json.loads(Path(os.environ['SOLUM_STAGE2_LEDGER']).read_bytes())
        cls.graphs=s.shared.load_graphs(cls.data,Path(os.environ['SOLUM_STAGE2_EDITOR_ARCHIVE']),s.SPECS)
        cls.root=Path(os.environ['SOLUM_STAGE2_UE_SOURCE'])

    def test_only_selected_source_version_changes(self):
        d=s.build(copy.deepcopy(self.data),self.graphs,self.root)
        for k,r in self.data['stage2_active_dependency_worklist']['items'].items():
            for version,proof in r['control']['version_proofs'].items():
                if k!=s.KEY or version!=s.VERSION:self.assertEqual(proof,d['stage2_active_dependency_worklist']['items'][k]['control']['version_proofs'][version])

    def test_edge_and_version_changes_rejected(self):
        g=copy.deepcopy(self.graphs[s.KEY]);g['engine_version']='5.0'
        with self.assertRaisesRegex(ValueError,'VERSION_CHANGED'):s.verify_graph(g)
        g=copy.deepcopy(self.graphs[s.KEY]);g['nodes'][30]['pins'][0]['linked_pin_keys']=[]
        with self.assertRaisesRegex(ValueError,'GRAPH_CHANGED'):s.verify_graph(g)

if __name__=='__main__':unittest.main()
