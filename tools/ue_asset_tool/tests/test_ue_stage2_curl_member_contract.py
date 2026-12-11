import copy
import json
import os
from pathlib import Path
import sys
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import ue_stage2_curl_member_contract as s

class Numeric(unittest.TestCase):
    def test_source_curl_orientation(self):
        self.assertEqual(s.curl_from_jacobian(((0,1,2,0),(3,4,5,0),(6,7,8,0))),(-2,4,-2))
        self.assertEqual(s.curl_from_jacobian(((1,2,3,0),(2,4,5,0),(3,5,6,0))),(0,0,0))
    def test_debug_capacity_and_disabled_path(self):
        self.assertEqual(s.debug_allocation(True,4,3),(4,True))
        self.assertEqual(s.debug_allocation(True,4,4),(4,False))
        self.assertEqual(s.debug_allocation(False,4,0),(0,False))
        self.assertEqual(s.debug_allocation(True,0,0),(0,False))
    def test_wrapper_coordinates_and_intrinsic_are_independent(self):
        self.assertEqual(s.coordinate_reference((1000,0,0),(0,0,0),50,(2,0,0),3,True,False),(44,0,0))
        self.assertEqual(s.coordinate_reference((1000,0,0),(0,0,0),50,(2,0,0),3,True,True),(5500,0,0))
        self.assertEqual(s.force_reference((1,2,3),10,.5,True,(4,5,6),False),((5,10,15),(4,5,6)))
        self.assertEqual(s.force_reference((1,2,3),10,.5,True,(4,5,6),True),((5,10,15),(9,15,21)))

@unittest.skipUnless(os.getenv('SOLUM_STAGE2_LEDGER'),'exact ledger required')
class Saved(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data=json.loads(Path(os.environ['SOLUM_STAGE2_LEDGER']).read_bytes())
        cls.root=Path('/root/.local/state/solum-codex/644af050bc09e8fe/stage2_ue_source')/s.COMMIT
        cls.graphs=s.field.shared.load_graphs(cls.data,Path(os.environ['SOLUM_STAGE2_EDITOR_ARCHIVE']),s.field.SPECS)
    def test_exact_source_and_only_member_proofs_changed(self):
        after=s.build(copy.deepcopy(self.data),self.graphs,self.root)
        allowed={'REACHABLE_SCRIPTLESS_SIGNATURE::'+s.GRAPH.split('::',1)[1]+':'+guid+':'+name for name,(guid,_) in s.MEMBERS.items()}
        for key,row in self.data['stage2_active_dependency_worklist']['items'].items():
            for version,proof in row['control']['version_proofs'].items():
                if key not in allowed or version!=s.VERSION:
                    self.assertEqual(proof,after['stage2_active_dependency_worklist']['items'][key]['control']['version_proofs'][version])
    def test_saved_version_and_pin_change_rejected(self):
        for mutation in ('version','link'):
            g=copy.deepcopy(self.graphs[s.GRAPH])
            if mutation=='version':g['engine_version']='5.0'
            else:g['nodes'][6]['pins'][0]['linked_pin_keys']=[]
            with self.assertRaisesRegex(ValueError,'GRAPH_CHANGED'):s.verify(self.root,g)
    def test_parent_requires_matching_children_and_quality_enum(self):
        analysis=json.loads(Path('/storage/emulated/0/Download/SOLUM_VFX_DONORS/editor_native_export_v1/stage2_supplement_v1/analysis.json').read_bytes())
        d=s.build(copy.deepcopy(self.data),self.graphs,self.root)
        after=s.build_parent(d,self.graphs,self.root,analysis)
        self.assertEqual(after['stage2_active_dependency_worklist']['items'][s.GRAPH]['control']['version_proofs'][s.VERSION]['writer'],'ue_stage2_curl_parent_v1')
        a=copy.deepcopy(analysis);path='/Niagara/Enums/ENiagaraCurlNoiseQuality.ENiagaraCurlNoiseQuality'
        a['enum_tables'][path][0]['value']=3
        with self.assertRaisesRegex(ValueError,'QUALITY_ENUM_CHANGED'):s.build_parent(d,self.graphs,self.root,a)
        edge=d['stage2_active_dependency_worklist']['items'][s.GRAPH]['control']['outgoing_graph_edges'][0]
        next(r for r in d['stage2_active_dependency_worklist']['items'].values() if r['control']['id']==edge)['control']['version_proofs'][s.VERSION]['ue_rule']='UNASSESSED'
        with self.assertRaisesRegex(ValueError,'CHILD_UNPROVEN'):s.build_parent(d,self.graphs,self.root,analysis)

if __name__=='__main__':unittest.main()
