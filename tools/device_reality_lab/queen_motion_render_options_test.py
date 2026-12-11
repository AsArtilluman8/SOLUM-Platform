import unittest
import queen_motion_render as render

class EnvironmentOptionsTests(unittest.TestCase):
    def test_authorized_small_memory_margin_is_bounded_default_unchanged(self):
        self.assertEqual(render.memory_limit_kib(),600*1024)
        self.assertEqual(render.memory_limit_kib(560),560*1024)
        self.assertEqual(render.memory_limit_kib(500),500*1024)
        for value in (0,499,601,float('nan')):
            with self.assertRaises(ValueError):render.memory_limit_kib(value)

    def test_city_reuses_canonical_uds_and_disables_diagnostic_lighting(self):
        opts=render.environment_overrides('city-day')
        self.assertEqual(opts['SOLUM_VFX_MEADOW_TIME'],'DAY')
        self.assertEqual(opts['SOLUM_VFX_STAGE'],'0')
        self.assertEqual(opts['SOLUM_VFX_REVIEW_SCENE_LIGHT'],'0')
        self.assertEqual(opts['SOLUM_VFX_REVIEW_CITY_SET'],'1')

    def test_default_neutral_is_unchanged(self):
        self.assertEqual(render.environment_overrides('neutral'),{})

    def test_unknown_profile_is_not_silently_neutral(self):
        with self.assertRaises(ValueError):render.environment_overrides('best-looking')
