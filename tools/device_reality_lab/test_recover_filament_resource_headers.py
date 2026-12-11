import unittest
import struct
from recover_filament_resource_headers import material_packets, compiler_options


def chunk(tag, payload):
    return struct.pack('<8sI', tag, len(payload))+payload


def packet(name='fixture'):
    return (chunk(b'SREV_TAM', struct.pack('<I',71))+
            chunk(b'EMAN_TAM', name.encode()+b'\0')+
            chunk(b'MRPC_TAM', b'-a vulkan -p mobile\0'))


class ResourceRecoveryTests(unittest.TestCase):
    def test_exact_boundaries_skip_marker_inside_payload(self):
        first = packet()+chunk(b'GLSL_TAM', b'arbitrary SREV_TAM data')
        second = packet('second')
        parsed = material_packets(first+second)
        self.assertEqual([x['bytes'] for x in parsed], [first,second])
        self.assertEqual(parsed[1]['offset'],len(first))

    def test_version_not_assumed(self):
        with self.assertRaisesRegex(ValueError,'VERSION_UNSUPPORTED'):
            material_packets(chunk(b'SREV_TAM',struct.pack('<I',70)))

    def test_truncated_header(self):
        with self.assertRaisesRegex(ValueError,'HEADER_TRUNCATED'):
            material_packets(packet()+b'partial')

    def test_truncated_payload(self):
        with self.assertRaisesRegex(ValueError,'PAYLOAD_TRUNCATED'):
            material_packets(packet()[:-1])

    def test_missing_identity(self):
        with self.assertRaisesRegex(ValueError,'METADATA_INCOMPLETE'):
            material_packets(chunk(b'SREV_TAM',struct.pack('<I',71)))

    def test_duplicate_identity(self):
        with self.assertRaisesRegex(ValueError,'DUPLICATE_METADATA'):
            material_packets(packet()+chunk(b'EMAN_TAM',b'other\0'))

    def test_trailing_padding_not_silently_ignored(self):
        with self.assertRaisesRegex(ValueError,'HEADER_TRUNCATED'):
            material_packets(packet()+b'\0')

    def test_only_known_saved_compiler_flags(self):
        self.assertEqual(compiler_options('-a vulkan -p mobile'),['-a','vulkan','-p','mobile'])
        with self.assertRaisesRegex(ValueError,'OPTIONS_UNSUPPORTED'):
            compiler_options('-o /unexpected/output')


if __name__ == '__main__':
    unittest.main()
