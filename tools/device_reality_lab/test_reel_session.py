import importlib.util
from pathlib import Path
import tempfile
import unittest
import shutil

path=Path(__file__).with_name('reel_session.py')
if not path.exists():raise AssertionError('REEL_DURABLE_SESSION_NOT_IMPLEMENTED')
spec=importlib.util.spec_from_file_location('reel_session',path)
module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)

class RecoveryTests(unittest.TestCase):
    def test_changed_inputs_reject_resume(self):
        with self.assertRaises(ValueError):module.check_identity({'identity':'old'},'new')
    def test_gap_rejected(self):
        with self.assertRaises(ValueError):module.check_ranges([
            {'start':0,'frames':180},{'start':181,'frames':180}])
    def test_contiguous_counts(self):
        self.assertEqual(module.check_ranges([
            {'start':0,'frames':180},{'start':180,'frames':26}]),206)
    def test_same_identity_allowed(self):
        module.check_identity({'identity':'same'},'same')
    def test_real_sealed_part_and_corruption_reject(self):
        source=Path('/storage/emulated/0/Download/SOLUM_QUEEN_TRIAL/REEL_FULL_20261014/run_000_0000/part_000.mp4')
        if not source.exists():self.skipTest('Actual device recovery fixture not yet captured')
        with tempfile.TemporaryDirectory() as root:
            root=Path(root);target=root/'part.mp4';shutil.copyfile(source,target)
            state={'expected_frames':180,'parts':[{'start':0,'frames':180,
                'path':'part.mp4','sha256':module.digest(target)}]}
            self.assertEqual(module.validate_parts(root,state),180)
            with target.open('ab') as stream:stream.write(b'corrupt')
            with self.assertRaises(ValueError):module.validate_parts(root,state)

if __name__=='__main__':unittest.main()
