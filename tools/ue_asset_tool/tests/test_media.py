import struct
import unittest
import zlib

from ueassettool.errors import FormatError
from ueassettool.media import (
    _normalize_texture_source_png,
    _texture_sampling_contract,
    _decode_uedelta_bgra8, _decode_uedelta_texture_source, _uedelta_view_rectangles,
    _encode_source_hdr, _encode_source_npy, blake3_digest,
    _ogg_crc32, _verify_recovered_compressed_buffer_payload,
    validate_hdr, validate_jpeg, validate_npy, validate_ogg,
    validate_png, validate_wav,
)


def png_chunk(kind: bytes, payload: bytes) -> bytes:
    return struct.pack(">I", len(payload)) + kind + payload + struct.pack(">I", zlib.crc32(kind + payload) & 0xFFFFFFFF)


class MediaTests(unittest.TestCase):
    def test_ue51_internal_bgra_png_is_not_a_ready_rgba_resource(self):
        # UE Compress stores BGRA bytes as PNG RGBA; the decoder must restore
        # display RGB. Distinct R/B and nonopaque A catch no-op and alpha damage.
        ihdr=struct.pack('>IIBBBBB',2,1,8,6,0,0,0)
        source=(b'\x89PNG\r\n\x1a\n'+png_chunk(b'IHDR',ihdr)
            +png_chunk(b'IDAT',zlib.compress(bytes([0,8,16,240,64,9,17,200,255])))
            +png_chunk(b'IEND',b''))
        from PIL import Image
        import io
        result,receipt=_normalize_texture_source_png(source,'TSF_BGRA8',5,1)
        pixels=list(Image.open(io.BytesIO(result)).get_flattened_data())
        self.assertEqual(pixels,[(240,16,8,64),(200,17,9,255)])
        self.assertEqual(receipt['transform'],'UE51_INTERNAL_PNG_BGRA8_RB_TO_RGBA')
        self.assertEqual(_normalize_texture_source_png(source,'TSF_RGBA16',5,1),(source,None))
        with self.assertRaisesRegex(Exception,'PNG_BGRA_SOURCE_VERSION_UNVERIFIED'):
            _normalize_texture_source_png(source,'TSF_BGRA8',5,7)
        # 5.2 has no proof of its own; it must not inherit 5.1/5.3.
        with self.assertRaisesRegex(Exception,'PNG_BGRA_SOURCE_VERSION_UNVERIFIED'):
            _normalize_texture_source_png(source,'TSF_BGRA8',5,2)

    def test_ue53_internal_bgra_png_synthetic_header_swaps_rb(self):
        # Synthetic 5.3 header: 2x1 RGBA8 PNG holding BGRA bytes (Z of a
        # normal map in stored "red"). Decoded RGB must put Z in blue.
        from PIL import Image
        import io
        ihdr=struct.pack('>IIBBBBB',2,1,8,6,0,0,0)
        source=(b'\x89PNG\r\n\x1a\n'+png_chunk(b'IHDR',ihdr)
            +png_chunk(b'IDAT',zlib.compress(bytes([0,255,128,127,255,250,120,130,200])))
            +png_chunk(b'IEND',b''))
        result,receipt=_normalize_texture_source_png(source,'TSF_BGRA8',5,3)
        pixels=list(Image.open(io.BytesIO(result)).get_flattened_data())
        self.assertEqual(pixels,[(127,128,255,255),(130,120,250,200)])
        self.assertEqual(receipt['transform'],'UE53_INTERNAL_PNG_BGRA8_RB_TO_RGBA')
        self.assertIn('UE5.3',receipt['authority'])
        self.assertTrue(receipt['alpha_preserved'])

    def test_bgra_fixture_verdict_rejects_unswapped_normal_map(self):
        import importlib.util
        from pathlib import Path
        script=Path(__file__).resolve().parents[1]/'scripts'/'verify_png_bgra_fixture.py'
        spec=importlib.util.spec_from_file_location('verify_png_bgra_fixture',script)
        module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
        self.assertEqual(module.normal_map_verdict([128,128,250,255],[250,128,128,255]),[])
        self.assertTrue(module.normal_map_verdict([250,128,128,255],[128,128,250,255]))

    def test_internal_png_rb_normalization_preserves_all_five_filter_modes(self):
        from PIL import Image
        import io
        rows=[bytes([8,16,240,64,9,17,200,255]),bytes([32,48,128,80,64,96,160,200])]
        for mode in range(5):
            scan=bytearray();previous=bytes(8)
            for raw in rows:
                scan.append(mode)
                for x, value in enumerate(raw):
                    left=raw[x-4] if x>=4 else 0
                    up=previous[x];ul=previous[x-4] if x>=4 else 0
                    p=left+up-ul;dist=[abs(p-left),abs(p-up),abs(p-ul)]
                    paeth=(left,up,ul)[dist.index(min(dist))]
                    predictor=(0,left,up,(left+up)//2,paeth)[mode]
                    scan.append((value-predictor)&255)
                previous=raw
            source=(b'\x89PNG\r\n\x1a\n'+png_chunk(b'IHDR',struct.pack('>IIBBBBB',2,2,8,6,0,0,0))
                +png_chunk(b'IDAT',zlib.compress(scan))+png_chunk(b'IEND',b''))
            result,_=_normalize_texture_source_png(source,'TSF_BGRA8',5,1)
            self.assertEqual(list(Image.open(io.BytesIO(result)).get_flattened_data()),
                [(240,16,8,64),(200,17,9,255),(128,48,32,80),(160,96,64,200)])

    def test_ue51_curve_atlas_sampling_uses_its_own_constructor_not_texture2d(self):
        d=_texture_sampling_contract({},5,1,'CurveLinearColorAtlas')
        self.assertEqual(d['color_space'],'LINEAR_DATA')
        self.assertEqual(d['address_u'],'CLAMP')
        self.assertEqual(d['address_v'],'CLAMP')
        self.assertEqual(d['filter'],'LINEAR')
        self.assertEqual(d['filter_state'],'SOURCE_BILINEAR_PHYSICAL_UNVERIFIED')
        tagged=_texture_sampling_contract({'SRGB':True,'AddressY':'TA_Mirror','Filter':'TF_Nearest'},
                                          5,1,'CurveLinearColorAtlas')
        self.assertEqual(tagged['color_space'],'SRGB_COLOR')
        self.assertEqual(tagged['address_v'],'MIRROR')
        self.assertNotIn('filter',tagged)
        self.assertIsNone(_texture_sampling_contract({},5,0,'CurveLinearColorAtlas')['color_space'])

    def test_ue51_texture_sampling_preserves_tagged_and_constructor_defaults(self) -> None:
        default = _texture_sampling_contract({}, 5, 1, "Texture2D")
        self.assertEqual(default["color_space"], "SRGB_COLOR")
        self.assertEqual(default["address_u"], "REPEAT")
        self.assertEqual(default["address_v"], "REPEAT")
        self.assertEqual(default["color_space_basis"], "UE5.1_TEXTURE2D_CONSTRUCTOR_DEFAULT")
        tagged = _texture_sampling_contract(
            {"SRGB": False, "AddressX": "TA_Clamp", "AddressY": "TA_Mirror"},
            5, 1, "Texture2D")
        self.assertEqual(tagged["color_space"], "LINEAR_DATA")
        self.assertEqual(tagged["address_u"], "CLAMP")
        self.assertEqual(tagged["address_v"], "MIRROR")
        self.assertEqual(tagged["color_space_basis"], "TAGGED_PROPERTY")
        ue50=_texture_sampling_contract({},5,0,'Texture2D')
        self.assertEqual(ue50['color_space'],'SRGB_COLOR')
        self.assertEqual(ue50['address_u'],'REPEAT')
        self.assertEqual(ue50['address_v'],'REPEAT')
        self.assertEqual(ue50['color_space_basis'],'UE5.0_TEXTURE2D_CONSTRUCTOR_DEFAULT')
        self.assertIsNone(_texture_sampling_contract({},5,2,'Texture2D')['color_space'])
        self.assertIsNone(_texture_sampling_contract({"AddressX": "TA_Unknown"}, 5, 1,
                                                      "Texture2D")["address_u"])

    def test_recovered_payload_requires_full_serialized_hash_and_size(self) -> None:
        raw = b"exact recovered TextureSource bytes"
        expected = blake3_digest(raw).hex()
        result = _verify_recovered_compressed_buffer_payload(
            raw, expected_size=len(raw), expected_blake3=expected,
        )
        self.assertEqual(result["status"], "VERIFIED")
        with self.assertRaisesRegex(FormatError, "serialized RawHash"):
            _verify_recovered_compressed_buffer_payload(
                raw + b"!", expected_size=len(raw) + 1, expected_blake3=expected,
            )

    def test_multi_mip_uedelta_uses_exact_split_rectangles_and_texture_source_guid(self) -> None:
        width, height = 140, 500
        raw = bytearray()
        for mip_width, mip_height in ((140, 500), (70, 250)):
            for y in range(mip_height):
                for x in range(mip_width):
                    raw.extend(((x + y) & 255, (y * 3) & 255, (x * 5) & 255, 255))
        delta = bytearray(raw)
        offset = 0
        for mip_width, mip_height in ((140, 500), (70, 250)):
            stride = mip_width * 4
            for start_x, rect_width, start_y, rect_height in _uedelta_view_rectangles(mip_width, mip_height, 4):
                byte_x, byte_width = start_x * 4, rect_width * 4
                for local_y in range(rect_height - 1, 0, -1):
                    row = offset + (start_y + local_y) * stride + byte_x
                    previous = row - stride
                    for x in range(byte_width):
                        delta[row + x] = (raw[row + x] - raw[previous + x]) & 255
            offset += mip_width * mip_height * 4
        digest = blake3_digest(bytes(raw))[:16]
        source_id = "-".join(
            f"{int.from_bytes(digest[index:index + 4], 'little'):08x}"
            for index in range(0, 16, 4)
        )
        decoded, contract = _decode_uedelta_texture_source(
            bytes(delta), width=width, height=height, source_format="TSF_BGRA8",
            num_mips=2, num_slices=1, source_id=source_id,
        )
        self.assertEqual(decoded, bytes(raw))
        self.assertTrue(contract["texture_source_id_match"])
        self.assertGreater(len(contract["mips"][0]["split_rectangles"]), 1)

    def test_ogg_opus_pages_require_crc_sequence_and_eos(self) -> None:
        packet = b"OpusHead" + bytes((1, 2)) + struct.pack("<HIhB", 312, 48000, 0, 0)
        page = bytearray(b"OggS" + bytes((0, 0x06)))
        page += struct.pack("<QII", 0, 0x12345678, 0)
        page += b"\0\0\0\0" + bytes((1, len(packet))) + packet
        page[22:26] = struct.pack("<I", _ogg_crc32(page))
        result = validate_ogg(bytes(page))
        self.assertEqual((result["codec"], result["channels"]), ("Opus", 2))
        page[-1] ^= 1
        with self.assertRaisesRegex(FormatError, "page CRC32"):
            validate_ogg(bytes(page))

    def test_uedelta_inverse_resets_every_32_rows_and_checks_extrema(self) -> None:
        width, height = 2, 33
        raw = bytearray()
        for y in range(height):
            for x in range(width):
                raw.extend(((10 + y + x) & 255, (20 + y) & 255, (30 + x) & 255, 255))
        delta = bytearray(raw)
        stride = width * 4
        for y in range(height):
            if y % 32 == 0:
                continue
            row, previous = y * stride, (y - 1) * stride
            for x in range(stride):
                delta[row + x] = (raw[row + x] - raw[previous + x]) & 255
        color_info = {
            "items": [{
                "properties": [
                    {
                        "name": "ColorMin", "decode_status": "decoded",
                        "value": {"r": 30 / 255, "g": 20 / 255, "b": 10 / 255, "a": 1.0},
                    },
                    {
                        "name": "ColorMax", "decode_status": "decoded",
                        "value": {"r": 31 / 255, "g": 52 / 255, "b": 43 / 255, "a": 1.0},
                    },
                ]
            }]
        }
        decoded, validation = _decode_uedelta_bgra8(
            bytes(delta), width=width, height=height, source_format="TSF_BGRA8",
            num_mips=1, num_slices=1, layer_color_info=color_info,
        )
        self.assertEqual(decoded, bytes(raw))
        self.assertTrue(validation["layer_color_info_match"])
        color_info["items"][0]["properties"][0]["value"]["b"] = 0.0
        with self.assertRaisesRegex(FormatError, "does not match LayerColorInfo"):
            _decode_uedelta_bgra8(
                bytes(delta), width=width, height=height, source_format="TSF_BGRA8",
                num_mips=1, num_slices=1, layer_color_info=color_info,
            )

    def test_jpeg_sof_dimensions(self) -> None:
        sof = bytes((8,)) + struct.pack(">HHB", 1, 2, 3)
        sof += bytes((1, 0x11, 0, 2, 0x11, 1, 3, 0x11, 1))
        sos = bytes((3, 1, 0, 2, 0x11, 3, 0x11, 0, 63, 0))
        raw = b"\xff\xd8\xff\xc0" + struct.pack(">H", len(sof) + 2) + sof
        raw += b"\xff\xda" + struct.pack(">H", len(sos) + 2) + sos + b"\x01\x02\xff\xd9"
        result = validate_jpeg(raw)
        self.assertEqual((result["width"], result["height"], result["components"]), (2, 1, 3))

    def test_bgre8_uedelta_selects_unique_source_verified_reset(self) -> None:
        width, height = 8, 64
        raw = bytearray()
        for y in range(height):
            for x in range(width):
                raw.extend((205 + (x % 2), 203 + (y % 3), 207 + (y % 4), 127))
        delta = bytearray(raw)
        stride = width * 4
        for y in range(1, height):
            row, previous = y * stride, (y - 1) * stride
            for x in range(stride):
                delta[row + x] = (raw[row + x] - raw[previous + x]) & 255
        scale = 2.0 ** (127 - 136)
        color_info = {
            "items": [{"properties": [
                {"name": "ColorMin", "decode_status": "decoded", "value": {
                    "r": (207.5) * scale, "g": (203.5) * scale,
                    "b": (205.5) * scale, "a": 1.0,
                }},
                {"name": "ColorMax", "decode_status": "decoded", "value": {
                    "r": (210.5) * scale, "g": (205.5) * scale,
                    "b": (206.5) * scale, "a": 1.0,
                }},
            ]}]
        }
        decoded, validation = _decode_uedelta_bgra8(
            bytes(delta), width=width, height=height, source_format="TSF_BGRE8",
            num_mips=1, num_slices=1, layer_color_info=color_info,
        )
        self.assertEqual(decoded, bytes(raw))
        self.assertEqual(validation["predictor_reset_rows"], 64)
        hdr = _encode_source_hdr(decoded, width, height, "TSF_BGRE8")
        self.assertEqual(validate_hdr(hdr)["channels"], "RGBE")

    def test_volume_npy_layout_and_length(self) -> None:
        raw = bytes((3, 2, 1, 4, 7, 6, 5, 8))
        encoded, layout = _encode_source_npy(raw, 2, 1, 1, "TSF_BGRA8")
        validation = validate_npy(encoded)
        self.assertEqual(validation["shape"], [1, 1, 2, 4])
        self.assertEqual(layout["channel_order"], "RGBA")
        self.assertTrue(encoded.endswith(bytes((1, 2, 3, 4, 5, 6, 7, 8))))

    def test_png_crc_and_dimensions(self) -> None:
        data = b"\x89PNG\r\n\x1a\n"
        data += png_chunk(b"IHDR", struct.pack(">IIBBBBB", 1, 1, 8, 0, 0, 0, 0))
        data += png_chunk(b"IDAT", zlib.compress(b"\0\x7f"))
        data += png_chunk(b"IEND", b"")
        result = validate_png(data)
        self.assertEqual((result["width"], result["height"]), (1, 1))
        corrupted = bytearray(data)
        corrupted[-5] ^= 1
        with self.assertRaisesRegex(FormatError, "CRC mismatch"):
            validate_png(bytes(corrupted))

    def test_pcm_wav_bounds(self) -> None:
        fmt = struct.pack("<HHIIHH", 1, 1, 44100, 88200, 2, 16)
        body = b"fmt " + struct.pack("<I", len(fmt)) + fmt + b"data" + struct.pack("<I", 2) + b"\0\0"
        wav = b"RIFF" + struct.pack("<I", len(body) + 4) + b"WAVE" + body
        result = validate_wav(wav)
        self.assertEqual(result["sample_rate"], 44100)
        bad_rate = bytearray(wav)
        struct.pack_into("<I", bad_rate, 28, 1)
        with self.assertRaisesRegex(FormatError, "byte rate"):
            validate_wav(bytes(bad_rate))
        with self.assertRaisesRegex(FormatError, "RIFF length"):
            validate_wav(wav + b"x")


if __name__ == "__main__":
    unittest.main()
