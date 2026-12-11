"""Explicit authored emission mode;legacy/source physical exposure unchanged."""
import unittest
from vfx_material_program import compile_program,binding_document,MaterialProgramError
from test_vfx_material_program import surface_fixture
class EmissionContractTests(unittest.TestCase):
    def test_default_unchanged(self):
        p=compile_program(surface_fixture());self.assertRegex(p['filament_source'],r'material.emissive = vec4\([^\n]*, 1\.0\)')
        self.assertEqual(p['color_contract'],'solum.lit-linear-emission-relative/v1')
    def test_explicit_independent(self):
        d=surface_fixture();d['color_contract']='LINEAR_SURFACE_EXPOSURE_INDEPENDENT_EMISSION';p=compile_program(d)
        self.assertRegex(p['filament_source'],r'material.emissive = vec4\([^\n]*, 0\.0\)')
        self.assertIn('color.contract\tsolum.lit-linear-emission-independent/v1',binding_document(p,b'host-only-not-filamat'))
    def test_unknown_rejected(self):
        d=surface_fixture();d['color_contract']='GUESS_BRIGHTNESS'
        with self.assertRaises(MaterialProgramError):compile_program(d)
if __name__=='__main__':unittest.main()
