import struct
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from ueassettool.binary import BinaryReader
from ueassettool.errors import BoundsError, FormatError
from ueassettool.package import UnrealPackage


class SoftSubPathTest(unittest.TestCase):
    def decode(self, raw, version=1017, size=None):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'paths.bin'
            path.write_bytes(struct.pack('<i', len(raw) if size is None else size) + raw)
            with BinaryReader(path) as reader:
                package = SimpleNamespace(reader=reader, summary=SimpleNamespace(file_version_ue5=version))
                result = UnrealPackage._soft_sub_path(package)
                self.assertEqual(reader.position, reader.size)
                return result

    def test_utf8_and_legacy(self):
        self.assertEqual(self.decode('Graph.Узел'.encode()), 'Graph.Узел')
        self.assertEqual(self.decode(b'Graph\0'), 'Graph')
        self.assertEqual(self.decode(b''), '')
        self.assertEqual(self.decode(b'A\0\0\0', size=-2), 'A')

    def test_invalid(self):
        with self.assertRaises(FormatError):
            self.decode(b'Graph', version=1016)
        with self.assertRaises(FormatError):
            self.decode(b'\xff')
        with self.assertRaises(BoundsError):
            self.decode(b'A', size=12)
