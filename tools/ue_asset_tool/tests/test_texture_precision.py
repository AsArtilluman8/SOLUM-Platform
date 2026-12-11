import struct
import unittest

from ueassettool.errors import FormatError, UnsupportedError
from ueassettool.media import _encode_source_png
from ueassettool.texture_precision import convert_png16_rgba_unorm_to_half


class TexturePrecisionTests(unittest.TestCase):
    def test_original_half_identity_and_independent_rejects(self):
        import hashlib
        from ueassettool.media import _encode_source_npy
        from ueassettool.texture_precision import validate_source_rgba16f_transport
        from ueassettool.errors import BoundsError
        raw=struct.pack('<4e',-2.0,8.0,0.25,1.0)
        encoded,_=_encode_source_npy(raw,1,1,1,'TSF_RGBA16F')
        receipt=validate_source_rgba16f_transport(encoded,1,1)
        self.assertTrue(receipt['byte_identical'])
        self.assertEqual(receipt['transport_sha256'],hashlib.sha256(encoded).hexdigest())
        self.assertEqual(encoded[-8:],raw)
        for bad,w,h in ((encoded[:-1],1,1),(encoded,2,1),
                        (encoded[:-8]+struct.pack('<4H',0x7c00,0,0,0),1,1)):
            with self.subTest(width=w,bytes=len(bad)):
                with self.assertRaises((FormatError,BoundsError)):
                    validate_source_rgba16f_transport(bad,w,h)

    def test_original_half_resource_reject_clears_stale_credit(self):
        import tempfile
        from pathlib import Path
        from ueassettool.resource_plan import _prepare_half_transport
        with tempfile.TemporaryDirectory() as root:
            target=Path(root)/'source.npy';target.write_bytes(b'\x93NUMPY\x01\x00\xff\xff')
            row={'source_format':'TSF_RGBA16F','state':'VERIFIED_EXPORTED',
                 'width':1,'height':1,'runtime_half_source_sha256':'stale'}
            _prepare_half_transport(row,target)
            self.assertIsNone(row['runtime_half_source_sha256'])
            self.assertEqual(row['runtime_upload_state'],'PRECISION_PRESERVING_PATH_REQUIRED')

    def test_png16_compressed_transport_allows_bounded_zlib_overhead(self):
        import zlib
        from ueassettool.errors import BoundsError
        def chunk(kind, data):
            return (struct.pack('>I', len(data)) + kind + data
                    + struct.pack('>I', zlib.crc32(kind + data) & 0xffffffff))
        header = chunk(b'IHDR', struct.pack('>IIBBBBB', 1, 1, 16, 6, 0, 0, 0))
        # Valid transport budget, deliberately invalid compressed payload. The
        # decompressed-size / EOF guards must reject it, not the old raw-size
        # compressed budget. Avoid converting millions of test pixels.
        for extra, expected in ((8192, FormatError), (256 * 1024, BoundsError)):
            png = (b'\x89PNG\r\n\x1a\n' + header
                   + chunk(b'IDAT', zlib.compress(bytes(9)) + bytes(32 * 1024 * 1024 + extra))
                   + chunk(b'IEND', b''))
            with self.assertRaises(expected):
                convert_png16_rgba_unorm_to_half(png)

    def test_java_g16_float_payload_decoder_preserves_bits_and_rejects_wrong_layout(self):
        import shutil,subprocess,tempfile
        from pathlib import Path
        from ueassettool.texture_precision import convert_png16_g16_unorm_to_float32
        if not shutil.which('javac'):self.skipTest('JDK unavailable')
        encoded,_=convert_png16_g16_unorm_to_float32(_encode_source_png(struct.pack('<2H',32767,32768),2,1,'TSF_G16'))
        java='''package com.solum.engine.vfx;
import java.nio.*;import java.nio.file.*;
public class FloatRedCheck {
static void denied(Runnable r){try{r.run();throw new AssertionError("bad payload accepted");}catch(IllegalArgumentException expected){}}
public static void main(String[] a)throws Exception{
byte[] b=Files.readAllBytes(Paths.get(a[0]));
if(!SolumVfxHalfFloatTexture.isFloat32Red(b))throw new AssertionError("format not recognized");
ByteBuffer p=SolumVfxHalfFloatTexture.decodeFloat32Red(b,2,1);
if(p.remaining()!=8 || !(p.getFloat()<p.getFloat()))throw new AssertionError("G16 precision lost");
denied(()->SolumVfxHalfFloatTexture.decodeFloat32Red(b,1,2));
int offset=10+((b[8]&255)|((b[9]&255)<<8));
ByteBuffer.wrap(b).order(ByteOrder.LITTLE_ENDIAN).putInt(offset,0x7fc00000);
denied(()->SolumVfxHalfFloatTexture.decodeFloat32Red(b,2,1));
}}
'''
        with tempfile.TemporaryDirectory(prefix='solum-g16-java-') as directory:
            root=Path(directory);fixture=root/'fixture.npy';fixture.write_bytes(encoded)
            harness=root/'FloatRedCheck.java';harness.write_text(java)
            source=Path(__file__).resolve().parents[3]/'apps/engine/src/main/java/com/solum/engine/vfx/SolumVfxHalfFloatTexture.java'
            result=subprocess.run(['javac','-J-Xmx128m','-d',str(root),str(source),str(harness)],capture_output=True,text=True)
            self.assertEqual(result.returncode,0,result.stderr)
            result=subprocess.run(['java','-Xmx128m','-cp',str(root),'com.solum.engine.vfx.FloatRedCheck',str(fixture)],capture_output=True,text=True)
            self.assertEqual(result.returncode,0,result.stderr)
    def test_g16_preserves_distinct_adjacent_codes_in_float32_transport(self):
        from ueassettool.texture_precision import convert_png16_g16_unorm_to_float32
        source=struct.pack('<6H',0,1,32767,32768,65534,65535)
        png=_encode_source_png(source,6,1,'TSF_G16')
        npy,receipt=convert_png16_g16_unorm_to_float32(png)
        header=struct.unpack_from('<H',npy,8)[0]
        values=struct.unpack_from('<6f',npy,10+header)
        self.assertEqual(values[0],0.);self.assertEqual(values[-1],1.)
        self.assertNotEqual(values[2],values[3])
        self.assertLess(receipt['max_component_absolute_error'],3e-8)
        self.assertEqual(receipt['transport_format'],'R32F_NPY')
        self.assertEqual(receipt['layout']['shape'],[1,1,6])
    def test_rgba16_source_to_existing_half_transport(self):
        source = struct.pack("<8H", 0, 65535, 32768, 1000,
                             65535, 1, 30000, 50000)
        png = _encode_source_png(source, 2, 1, "TSF_RGBA16")
        npy, receipt = convert_png16_rgba_unorm_to_half(png)
        self.assertEqual(receipt["status"], "VERIFIED_CONVERSION_NOT_VISUAL_PASS")
        self.assertEqual(receipt["layout"]["shape"], [1, 1, 2, 4])
        self.assertLess(receipt["max_component_absolute_error"], 0.00025)
        self.assertIn(b"'descr': '<f2'", npy[:128])
        header = struct.unpack_from("<H", npy, 8)[0]
        values = struct.unpack_from("<8e", npy, 10 + header)
        self.assertEqual(values[0], 0.0)
        self.assertEqual(values[1], 1.0)
        self.assertAlmostEqual(values[2], 32768 / 65535.0, delta=0.00025)

    def test_corrupt_or_wrong_precision_fails_closed(self):
        png = _encode_source_png(struct.pack("<4H", 1, 2, 3, 4), 1, 1, "TSF_RGBA16")
        damaged = bytearray(png)
        damaged[-5] ^= 1
        with self.assertRaisesRegex(FormatError, "CRC"):
            convert_png16_rgba_unorm_to_half(bytes(damaged))
        rgb8 = _encode_source_png(bytes([1, 2, 3, 4]), 1, 1, "TSF_RGBA8")
        with self.assertRaisesRegex(UnsupportedError, "RGBA_NONINTERLACED_REQUIRED"):
            convert_png16_rgba_unorm_to_half(rgb8)


if __name__ == "__main__":
    unittest.main()
