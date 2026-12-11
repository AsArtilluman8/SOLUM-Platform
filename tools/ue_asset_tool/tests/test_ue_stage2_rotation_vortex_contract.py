import copy
import json
import os
from pathlib import Path
import sys
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import ue_stage2_rotation_vortex_contract as s


class Equations(unittest.TestCase):
    def test_vortex_cross_order_initial_and_usage(self):
        args=((10,20,30),(1,0,0),(0,0,1),200,False,True,.25,.75,1)
        self.assertEqual(s.vortex_reference(*args,True,.1),(10,-180,30))
        self.assertEqual(s.vortex_reference(*args,False,.1),(10,0,30))
        self.assertEqual(s.vortex_reference((0,0,0),(1,0,0),(0,0,1),200,True,True,.25,.75,2,True,0),(0,-112.5,0))

    def test_rotation_not_dt_scaled_and_always_enabled(self):
        v,enabled=s.rotation_reference((1,2,3),(0,0,1))
        self.assertEqual(v,(1,2,3+s.math.tau));self.assertTrue(enabled)

    def test_native_pow_clamps_negative_base(self):
        self.assertEqual(s.vortex_reference((1,2,3),(1,0,0),(0,0,1),200,True,False,-1,2,.5,True,0),(1,2,3))


@unittest.skipUnless(all(os.getenv(k) for k in ('SOLUM_STAGE2_LEDGER','SOLUM_STAGE2_EDITOR_ARCHIVE','SOLUM_STAGE2_UE_SOURCE')),'exact source inputs required')
class Saved(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data=json.loads(Path(os.environ['SOLUM_STAGE2_LEDGER']).read_bytes())
        cls.graphs=s.shared.load_graphs(cls.data,Path(os.environ['SOLUM_STAGE2_EDITOR_ARCHIVE']),s.SPECS)
        cls.root=Path(os.environ['SOLUM_STAGE2_UE_SOURCE'])

    def test_exact_children_and_version_no_unrelated_changes(self):
        d=s.build(copy.deepcopy(self.data),self.graphs,self.root)
        for k,r in self.data['stage2_active_dependency_worklist']['items'].items():
            for v,p in r['control']['version_proofs'].items():
                if k not in s.SPECS or v!=s.VERSION:
                    self.assertEqual(p,d['stage2_active_dependency_worklist']['items'][k]['control']['version_proofs'][v])

    def test_clock_operation_version_and_edges_reject(self):
        for key,g in self.graphs.items():
            c=copy.deepcopy(g);c['resolved_version']='wrong'
            with self.assertRaisesRegex(ValueError,'VERSION_CHANGED'):s.verify_graph(self.data,key,c)
            c=copy.deepcopy(g);c['nodes'][0]['pins'][0]['linked_pin_keys']=[]
            with self.assertRaisesRegex(ValueError,'GRAPH_CHANGED'):s.verify_graph(self.data,key,c)

    def test_persistent_guid_defaults_not_adjacent_pin_values(self):
        defaults,sha=s.shared.parameter_map_defaults(self.data,self.graphs[s.VORTEX],(4,12,14,20))
        self.assertEqual(defaults['Module.Use Influence Falloff'],('false',[]))
        self.assertEqual(defaults['Module.Invert Influence Falloff'],('true',[]))
        self.assertEqual(defaults,s.DEFAULTS[s.VORTEX])

    def test_enum_branch_order_cannot_be_relabelled(self):
        d=copy.deepcopy(self.data)
        d['stage2_selection_batch']['enum_display_maps'][s.ENUM_PATH]['NewEnumerator0']='Mesh'
        with self.assertRaisesRegex(ValueError,'ENUM_JOIN_CHANGED'):s.verify_enum(d)

if __name__=='__main__':unittest.main()
