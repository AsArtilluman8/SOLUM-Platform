"""Cold asset checks only: these do NOT prove GPU execution or art quality."""
import struct
import hashlib
import unittest
import tempfile
from pathlib import Path
from author_crimson_descent import ROLES, DURATION, mesh, programme, combat_material, runtime_collection
from author_black_red_slash import canonical_mesh, LAYERS, stage

class CombatAuthoringTests(unittest.TestCase):
    def test_complete_timeline_and_bounded_resources(self):
        self.assertEqual(len(ROLES),14)
        self.assertEqual(len({r['id'] for r in ROLES}),14)
        self.assertLessEqual(len(ROLES)*2+2,32)
        for role in ROLES:
            self.assertLess(role['birth']+role.get('life',0),DURATION)
        self.assertEqual(sum(r['shape']=='sphere' for r in ROLES),2)

    def test_mesh_layout_indices_and_finite_vertices(self):
        import math
        for role in ROLES:
            payload,meta=mesh(role);converted=canonical_mesh(payload)
            version,n,ni,stride,uv=struct.unpack_from('<5I',converted,8)
            self.assertEqual((version,stride,uv),(3,8,1))
            self.assertEqual(len(converted),28+n*32+ni*2)
            self.assertEqual(n,meta['vertices'])
            self.assertTrue(all(math.isfinite(x) for x in struct.unpack_from('<%df'%(n*8),converted,28)))
            self.assertLess(max(struct.unpack_from('<%dH'%ni,converted,28+n*32)),n)
        self.assertEqual(len({hashlib.sha256(mesh(role)[0]).hexdigest() for role in ROLES}),4)

    def test_typed_only_stages(self):
        for role in ROLES:
            p=programme(role);code=p['stages']['UPDATE']['instructions']
            self.assertLess(len(code),512)
            self.assertEqual(p['ports']['domain'],'MESH_VERTICES')
            self.assertEqual(p['execution_profile'],'FIXED_POPULATION_ACCEPTED_SEQUENCE_V1')
            self.assertFalse(any(c['op']=='CONVERT' for c in code))
            for number,row in enumerate(code):
                self.assertTrue(all(type(x)is int and 0<=x<number for x in row['args']))

    def test_previous_slash_definition_preserved(self):
        self.assertEqual(len(LAYERS),6)
        self.assertEqual(stage(LAYERS[0])['id'],'authored_dark_blade')
        self.assertEqual(combat_material('unused','solid')['blend'],'transparent')

    def test_runtime_collection_keeps_original_editable_sources(self):
        with tempfile.TemporaryDirectory() as tmp:
            project=Path(tmp)/'source';project.mkdir()
            (project/'effect.svfx').write_text('fixture')
            (project/'energy_master').mkdir();(project/'energy_master/functions.json').write_text('{}')
            (project/'layer_material').mkdir()
            for name in ('program.filamat','program.svfxmat','functions.json','program.mat'):
                (project/'layer_material'/name).write_text(name)
            target=Path(tmp)/'runtime';runtime_collection(project,target)
            self.assertTrue((project/'energy_master/functions.json').exists())
            self.assertTrue((project/'layer_material/functions.json').exists())
            self.assertTrue((target/'slash/layer_material/program.filamat').exists())
            self.assertTrue((target/'slash/layer_material/program.svfxmat').exists())
            self.assertFalse((target/'slash/energy_master').exists())
            self.assertFalse((target/'slash/layer_material/functions.json').exists())

if __name__=='__main__':unittest.main()
