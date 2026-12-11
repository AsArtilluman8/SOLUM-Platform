"""Narrow source wiring guard; not a native visual or quality proof."""
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]


class SmokeFlowContract(unittest.TestCase):
    def test_atlas_domain_is_recovered_before_cell_selection(self):
        for name in ('solum_vfx_smoke_v1', 'solum_vfx_lit_smoke_v1', 'solum_vfx_hero_energy_v1'):
            with self.subTest(material=name):
                source=(ROOT/'apps/engine/src/main/materials'/(name+'.mat')).read_text()
                self.assertIn('sourceUv.y = 1.0 - sourceUv.y;',source)
                self.assertLess(source.index('sourceUv.y ='),source.index('floor(uv * grid)'))

    def test_both_smoke_materials_displace_both_atlas_frames(self):
        for name in ('solum_vfx_smoke_v1', 'solum_vfx_lit_smoke_v1'):
            with self.subTest(material=name):
                source = (ROOT / 'apps/engine/src/main/materials' / (name + '.mat')).read_text()
                self.assertIn('highp vec2 materialLocal = featureFlowUv(local);', source)
                self.assertIn('highp vec2 paddedLocal = clamp(materialLocal,', source)
                compact = ''.join(source.split())
                self.assertIn('cell+paddedLocal*invGrid', compact)
                self.assertIn('nextCell+paddedLocal*invGrid', compact)
                self.assertIn('if(materialParams.vfxFlowControls.x<0.5)returnuv;', compact)
                self.assertIn('variable_surfaceControls.y', source)
                self.assertNotIn('getUV1().y', source)


if __name__ == '__main__':
    unittest.main()
