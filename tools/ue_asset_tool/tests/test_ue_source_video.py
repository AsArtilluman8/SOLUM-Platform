import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).parents[1] / 'scripts'))
from assemble_ue_source_video import encode, frame_number, image_codec


class SourceVideoContracts(unittest.TestCase):
    def test_jpeg_payload_under_png_filename_is_detected(self):
        self.assertEqual(image_codec(bytes.fromhex('ffd8ffe000104a46')), 'mjpeg')
        self.assertEqual(image_codec(b'\x89PNG\r\n\x1a\n'), 'png')
        with self.assertRaises(ValueError):
            image_codec(b'<html>')
    def test_restore_not_animation_frame(self):
        self.assertEqual(frame_number('reference_0004.png'), 4)
        with self.assertRaises(ValueError):
            frame_number('reference_restore.png')

    def test_incomplete_sequence_rejected_before_encoder(self):
        with tempfile.TemporaryDirectory() as temp:
            source = Path(temp)
            (source / 'reference_0001.png').touch()
            with mock.patch('assemble_ue_source_video.subprocess.run') as process:
                with self.assertRaisesRegex(ValueError, 'INCOMPLETE'):
                    encode(source, source / 'output.mp4')
                process.assert_not_called()

    def test_encoder_failure_preserves_bounded_cause(self):
        with tempfile.TemporaryDirectory() as temp:
            source = Path(temp)
            (source / 'reference_0000.png').write_bytes(bytes.fromhex('ffd8ffe000104a46'))
            process = mock.Mock(returncode=1, stderr=b'ENCODER_CAUSE', stdout=b'')
            with mock.patch('assemble_ue_source_video.subprocess.run', return_value=process):
                result = encode(source, source / 'output.mp4')
            self.assertEqual(result['status'], 'ENCODE_FAILED')
            self.assertEqual(result['stderr'], 'ENCODER_CAUSE')
            self.assertEqual(json.loads((source / 'output.json').read_text())['parity'], 'NOT_TESTED')


if __name__ == '__main__':
    unittest.main()
