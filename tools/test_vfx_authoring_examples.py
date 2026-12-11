import importlib.util
import tempfile
import unittest
from pathlib import Path


class ExampleTests(unittest.TestCase):
    def test_three_examples_are_saved_commands_not_source_edits(self):
        self.assertIsNotNone(importlib.util.find_spec('vfx_authoring_examples'),
                             'A08 shared authoring example generator missing')
        import vfx_authoring_examples
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)/'examples'
            result=vfx_authoring_examples.prepare(root)
            self.assertEqual([r['id'] for r in result['examples']],['fire','trail','impact'])
            for row in result['examples']:
                self.assertEqual(row['host_status'],'PASS')
                self.assertTrue((root/row['id']/'effect.svfx').is_file())
                self.assertTrue((root/row['id']/'commands.json').is_file())
                self.assertEqual(row['runtime_visual_status'],'NOT_RUN')
            self.assertEqual(result['examples'][1]['layers'],1)
            with self.assertRaises(FileExistsError):vfx_authoring_examples.prepare(root)

if __name__=='__main__':unittest.main()
