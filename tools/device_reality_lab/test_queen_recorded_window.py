"""Capture options must not move recorded world owners to the portal origin."""
import unittest,tempfile
from pathlib import Path
import queen_motion_render as r
class RecordedWindow(unittest.TestCase):
    def test_external_source_uses_explicit_window_not_portal_placement(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);(root/'assets/env/p63/vfx/imported_layer').mkdir(parents=True)
            (root/'assets/env/p63/vfx/imported_layer/binding.json').write_text('{}')
            got=r.recorded_window_options(root,'binding.json',257)
            self.assertEqual(got['SOLUM_VFX_SOURCE_WINDOW_START_FRAME'],'257')
            self.assertEqual(got['SOLUM_VFX_RECORDED_BINDING'],'binding.json')
            self.assertNotIn('SOLUM_VFX_PRESENTATION_ORIGIN',got)
    def test_rejects_path_escape_and_negative_source_frame(self):
        for name,frame in [('../binding.json',0),('binding.json',-1)]:
            with self.assertRaises(ValueError):r.recorded_window_options(Path('/tmp'),name,frame)
if __name__=='__main__':unittest.main()
