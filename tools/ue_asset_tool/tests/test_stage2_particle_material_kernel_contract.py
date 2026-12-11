import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import ue_stage2_particle_material_kernel_contract as kernel


class MaterialKernelTest(unittest.TestCase):
    def test_atlas_index_is_first_exact_identity_not_display_name(self):
        self.assertEqual(kernel.curve_atlas_index('/Game/B.C', ['/Game/A.C','/Game/B.C','/Game/B.C']),1)

    def test_missing_curve_not_silently_row_zero(self):
        with self.assertRaisesRegex(ValueError,'CURVE_NOT_IN_ATLAS'):
            kernel.curve_atlas_index('/Game/C.C',['/Game/A.C'])

    def test_atlas_uses_height_and_half_texel_row_center(self):
        self.assertEqual(kernel.curve_atlas_uv(.2,0,256),(.2,.5/256))
        self.assertEqual(kernel.curve_atlas_uv(.2,2,256),(.2,2.5/256))

    def test_atlas_time_not_clamped_and_fractional_override_allowed(self):
        self.assertEqual(kernel.curve_atlas_uv(-.2,.25,128),(-.2,.75/128))

    def test_atlas_invalid_fixture_not_silent_default(self):
        with self.assertRaisesRegex(ValueError,'FIXTURE_UNSUPPORTED'):
            kernel.curve_atlas_uv(0,0,0)

    def test_color_lookup_does_not_double_decode_or_clamp(self):
        sampled = (2., -.1, .5, .7)
        self.assertIs(kernel.color_texture_lookup(sampled), sampled)

    def test_masks_independently_required(self):
        for compiled, valid in ((0, 1), (1, 0), (0, 0)):
            self.assertEqual(kernel.dynamic_parameter('NIAGARA', 0, compiled, valid, {0: 7}, 1), 1)
        self.assertEqual(kernel.dynamic_parameter('NIAGARA', 0, 1, 1, {0: 7}, 1), 7)

    def test_slot_identity_and_out_of_range(self):
        self.assertEqual(kernel.dynamic_parameter('NIAGARA', 3, 8, 8, {3: 9}, 1), 9)
        self.assertEqual(kernel.dynamic_parameter('NIAGARA', 4, 31, 31, {}, 1), 1)

    def test_legacy_does_not_apply_niagara_valid_mask(self):
        self.assertEqual(kernel.dynamic_parameter('LEGACY_PARTICLE', 0, 0, 0, {0: 4}, 1), 4)
        self.assertEqual(kernel.dynamic_parameter('OTHER', 0, 1, 1, {}, 1), 1)

    def test_missing_live_slot_fails_closed(self):
        with self.assertRaisesRegex(ValueError, 'SLOT_MISSING'):
            kernel.dynamic_parameter('NIAGARA', 0, 1, 1, {}, 1)

    def test_unknown_factory_fails_closed(self):
        with self.assertRaisesRegex(ValueError, 'FACTORY_UNKNOWN'):
            kernel.dynamic_parameter('UNKNOWN', 0, 1, 1, {}, 1)

    def test_if_equal_boundary_and_unconnected_equal(self):
        self.assertEqual(kernel.material_if(1, 0, 'G', 'E', 'L', 1), 'E')
        self.assertEqual(kernel.material_if(-2, 0, 'G', 'E', 'L', 1), 'L')
        self.assertEqual(kernel.material_if(0, 0, 'G', None, 'L', None), 'G')

    def test_if_preserves_selected_derivative_payload(self):
        payload = (3, (0.1, 0.2))
        self.assertIs(kernel.material_if(2, 0, payload, 'E', 'L', 0.1), payload)
        with self.assertRaisesRegex(ValueError, 'THRESHOLD_REQUIRED'):
            kernel.material_if(0, 0, 'G', 'E', 'L', None)

    def test_uv_and_footprint_scale_together(self):
        self.assertEqual(kernel.tiled_uv((1, 2), (.2, .4), (.4, .8), (2.5, 2.5)),
                         ((2.5, 5), (.5, 1), (1, 2)))

    def test_forward_coverage_strict_boundaries(self):
        self.assertEqual([kernel.derivative_coverage(x) for x in (0, .01, .25, .50, .75, 1)],
                         [0, 0, 8, 9, 13, 15])


if __name__ == '__main__':
    unittest.main()
