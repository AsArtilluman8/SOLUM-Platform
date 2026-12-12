import hashlib
import json
import os
import struct
import sys
import tempfile
import unittest
import zlib
from pathlib import Path
from unittest.mock import patch

from ueassettool.compression import (
    COMPRESSED_BUFFER_MAGIC,
    _oodle_block,
    decompress_compressed_buffer,
    decompress_legacy_chunked_zlib,
)
from ueassettool.errors import FormatError
from ueassettool.hashes import blake3_digest


FAKE_KRAKEN = r'''
#include <cstdint>
#include <cstddef>
#include <cstring>
typedef std::uint8_t byte;
int Kraken_Decompress(const byte* src, std::size_t src_len, byte* dst, std::size_t dst_len) {
    if (src_len != dst_len) return -1;
    std::memcpy(dst, src, dst_len);
    return (int)dst_len;
}
int main(int argc, char** argv) { return 42; }  // upstream CLI main must be renamed
'''


class OozBuildTests(unittest.TestCase):
    def test_build_links_all_units_with_upstream_main_renamed(self) -> None:
        from ueassettool.compression import OOZ_ADAPTER, ooz_build_command
        self.assertIn("#undef main", OOZ_ADAPTER.read_text(encoding="utf-8"))
        with tempfile.TemporaryDirectory() as td:
            source = Path(td)
            for name in ("kraken.cpp", "bitknit.cpp", "compress.cpp"):
                (source / name).write_text("", encoding="utf-8")
            command = ooz_build_command("g++", source, OOZ_ADAPTER, source / "ooz-helper")
            self.assertIn("-Dmain=ooz_upstream_main", command)
            self.assertIn(str(source / "compress.cpp"), command)
            self.assertEqual(command[-3:], [str(OOZ_ADAPTER), "-o", str(source / "ooz-helper")])

    def test_fake_upstream_builds_and_decodes_through_adapter(self) -> None:
        import platform
        import shutil
        if not (shutil.which("g++") or shutil.which("clang++")):
            self.skipTest("no C++ compiler")
        if platform.machine().lower() not in ("x86_64", "amd64", "i386", "i686"):
            self.skipTest("ooz build is x86-only")
        from ueassettool.compression import build_bundled_ooz
        with tempfile.TemporaryDirectory() as td:
            source = Path(td) / "ooz"
            source.mkdir()
            (source / "kraken.cpp").write_text(FAKE_KRAKEN, encoding="utf-8")
            with patch.dict(os.environ, {"UEASSET_OOZ_SOURCE": str(source)}):
                helper = build_bundled_ooz(force=True)
                self.assertEqual(_oodle_block(helper, b"abcd", 4, timeout=10), b"abcd")

    def test_windows_checkout_builds_only_decoder_units(self) -> None:
        import platform
        import shutil
        from ueassettool.compression import build_bundled_ooz
        if not (shutil.which("g++") or shutil.which("clang++")) or platform.machine() != "x86_64":
            self.skipTest("requires x86_64 C++ compiler")
        with tempfile.TemporaryDirectory() as td:
            source = Path(td)
            (source / "targetver.h").touch()
            (source / "stdafx.h").write_text('#error Windows header must not be used\n')
            decoder, _, _ = FAKE_KRAKEN.partition("int main(")
            (source / "kraken.cpp").write_text(
                '#include "stdafx.h"\n' + decoder
                + '// The decompressor will write outside of the target buffer.\n'
                + '#error Windows CLI must not be compiled\n'
            )
            for unit in ("bitknit.cpp", "lzna.cpp"):
                (source / unit).write_text('#include "stdafx.h"\n')
            with patch.dict(os.environ, {"UEASSET_OOZ_SOURCE": str(source)}):
                helper = build_bundled_ooz(force=True)
                self.assertEqual(_oodle_block(helper, b"abcd", 4, timeout=10), b"abcd")


class CompressionTests(unittest.TestCase):
    def test_android_oodle_abi_writes_complete_durable_receipt(self) -> None:
        """Catches swapping Android Oodle's INPUT SIZE OUTPUT ABI or losing its receipt."""
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            helper = root / "android_oodle_helper.py"
            helper.write_text(
                f"#!{sys.executable}\n"
                "import pathlib, sys\n"
                "if len(sys.argv) != 4:\n"
                "    raise SystemExit(31)\n"
                "source, raw_size, output = sys.argv[1], int(sys.argv[2]), sys.argv[3]\n"
                "if pathlib.Path(source).read_bytes() != b'encoded' or raw_size != 4:\n"
                "    raise SystemExit(32)\n"
                "pathlib.Path(output).write_bytes(b'PASS')\n",
                encoding="utf-8",
            )
            helper.chmod(0o755)
            receipt = root / "receipt.json"
            with patch.dict(os.environ, {
                "UEASSET_OODLE_HELPER_ABI": "android",
                "UEASSET_OODLE_RECEIPT": str(receipt),
            }):
                decoded = _oodle_block(helper, b"encoded", 4, timeout=20)

            self.assertEqual(decoded, b"PASS")
            saved = json.loads(receipt.read_text(encoding="utf-8"))
            self.assertEqual(saved["status"], "COMPLETE")
            self.assertEqual(saved["helper_abi"], "android")
            self.assertEqual(saved["expected_size"], 4)
            self.assertEqual(saved["actual_size"], 4)
            self.assertEqual(saved["exit_code"], 0)

    def test_android_oodle_failure_receipt_preserves_exit_code(self) -> None:
        """Catches an external decoder failure disappearing without causal evidence."""
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            helper = root / "failing_android_oodle_helper.py"
            helper.write_text(
                f"#!{sys.executable}\n"
                "raise SystemExit(23)\n",
                encoding="utf-8",
            )
            helper.chmod(0o755)
            receipt = root / "receipt.json"
            with patch.dict(os.environ, {
                "UEASSET_OODLE_HELPER_ABI": "android",
                "UEASSET_OODLE_RECEIPT": str(receipt),
            }):
                with self.assertRaisesRegex(FormatError, "exit 23"):
                    _oodle_block(helper, b"encoded", 4, timeout=20)

            saved = json.loads(receipt.read_text(encoding="utf-8"))
            self.assertEqual(saved["status"], "FAILED")
            self.assertEqual(saved["exit_code"], 23)
            self.assertEqual(saved["action_taken"], "OUTPUT_REJECTED")

    def test_uncompressed_zero_exponent_compressed_buffer(self) -> None:
        raw = b"official-layout-uncompressed-payload" * 3
        header = struct.pack(">II", COMPRESSED_BUFFER_MAGIC, 0)
        header += bytes((0, 0, 0, 0))
        header += struct.pack(">IQQ", 1, len(raw), 64 + len(raw))
        header += blake3_digest(raw)
        self.assertEqual(len(header), 64)
        crc = zlib.crc32(header[8:]) & 0xFFFFFFFF
        header = header[:4] + struct.pack(">I", crc) + header[8:]
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "buffer.bin"
            path.write_bytes(header + raw)
            parsed, decoded = decompress_compressed_buffer(path, 0)
        self.assertEqual(decoded, raw)
        self.assertEqual(parsed.block_size_exponent, 0)
        self.assertEqual(parsed.block_table_size, 0)
        self.assertEqual(parsed.raw_hash, blake3_digest(raw).hex())

        corrupted = bytearray(header + raw)
        corrupted[40] ^= 1
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "bad-crc.bin"
            path.write_bytes(corrupted)
            with self.assertRaisesRegex(FormatError, "header CRC32"):
                decompress_compressed_buffer(path, 0)

    def test_oodle_container_can_store_verbatim_block(self) -> None:
        raw = b"abcdefgh"
        table = struct.pack(">I", len(raw))
        header = (bytes((3, 3, 0, 3)) + struct.pack(">IQQ", 1, len(raw), 64 + len(table) + len(raw))
                  + blake3_digest(raw) + table)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "mixed.bin"
            framed = struct.pack(">II", COMPRESSED_BUFFER_MAGIC, zlib.crc32(header)) + header
            path.write_bytes(framed + raw)
            with patch("ueassettool.compression.find_oodle_helper") as helper:
                self.assertEqual(decompress_compressed_buffer(path, 0)[1], raw)
                helper.assert_not_called()
            path.write_bytes(framed + raw[::-1])
            with self.assertRaisesRegex(FormatError, "BLAKE3"):
                decompress_compressed_buffer(path, 0)

    def test_legacy_serialize_compressed_zlib_chunks(self) -> None:
        chunks = [b"A" * 31, bytes(range(31)), b"last-chunk"]
        compressed = [zlib.compress(item) for item in chunks]
        raw = b"".join(chunks)
        table = b"".join(
            struct.pack("<QQ", len(encoded), len(decoded))
            for encoded, decoded in zip(compressed, chunks)
        )
        header = struct.pack(
            "<IIQQQ", 0x9E2A83C1, 0, 31,
            sum(map(len, compressed)), len(raw),
        )
        stored = header + table + b"".join(compressed)
        prefix = b"prefix"
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "legacy.bin"
            path.write_bytes(prefix + stored)
            manifest, decoded = decompress_legacy_chunked_zlib(
                path, len(prefix), len(stored), len(raw),
            )
        self.assertEqual(decoded, raw)
        self.assertEqual(manifest["chunk_count"], 3)
        self.assertEqual(manifest["raw_sha256"], hashlib.sha256(raw).hexdigest())


if __name__ == "__main__":
    unittest.main()
