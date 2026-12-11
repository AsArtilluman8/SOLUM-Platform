"""Cold resource/contracts only; native images and artistic verdict remain separate."""
import copy
import struct
import unittest
from author_heavy_impact import ROLES, mesh, programme, material
from vfx_material_program import compile_program

class ImpactKitTests(unittest.TestCase):
    def test_meshes_are_bounded_and_reproducible(self):
        for source in ROLES:
            role=copy.deepcopy(source);payload,meta=mesh(role)
            self.assertEqual(payload,mesh(copy.deepcopy(source))[0])
            self.assertLessEqual(meta['vertices'],4096)
            self.assertEqual(meta['vertices'],role['per']*role['count'])
            self.assertEqual(len(payload),24+meta['vertices']*32+meta['indices']*2)
            for row in struct.iter_unpack('<8f',payload[24:24+meta['vertices']*32]):
                self.assertAlmostEqual(sum(x*x for x in row[5:]),1,places=5)

    def test_all_components_have_normals_and_typed_tangents(self):
        for source in ROLES:
            role=copy.deepcopy(source);mesh(role);p=programme(role)
            self.assertEqual(p['ports']['inputs']['Mesh.Normal'],'NORMAL')
            self.assertEqual(p['ports']['outputs']['TANGENTS'],'Mesh.Tangent')
            self.assertLess(len(p['stages']['UPDATE']['instructions']),512)

    def test_dust_is_current_view_bound_not_three_fixed_planes(self):
        role=copy.deepcopy(next(r for r in ROLES if r['id']=='dust'));mesh(role);p=programme(role)
        self.assertEqual(role['per'],6)
        self.assertEqual(p['frame_inputs']['viewRight']['keys'],['SOLUM.View.RightLocal.'+c for c in 'XYZ'])
        self.assertIn('Numeric::Exp',{i['op'] for i in p['stages']['UPDATE']['instructions']})

    def test_lit_surfaces_and_non_emissive_mass(self):
        for kwargs in ({},{'metallic':.8,'roughness':.28},{'dust':True},{'translucent':True}):
            p=compile_program(material(**kwargs))
            self.assertEqual(p['shading'],'lit')
        self.assertEqual(compile_program(material(contact=True))['shading'],'unlit')

if __name__=='__main__':unittest.main()
