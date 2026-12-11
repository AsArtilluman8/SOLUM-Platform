"""Bounded PNG16 UNORM -> existing SOLUM VFX RGBA16F NPY transport.

UE TextureSource TSF_RGBA16 is unsigned normalized, not IEEE half. The current
Android Bitmap.getPixels path quantizes it to 8 bits. Convert once at import,
record full-component error, then use the already-supported half-float upload.
"""
import hashlib
import math
import struct
import zlib
import re

from .errors import FormatError, BoundsError, UnsupportedError
from .media import _encode_source_npy

_MAX_RAW_PIXEL_BYTES = 32 * 1024 * 1024
# A legal maximal pixel image also has PNG filter bytes and zlib framing / block
# overhead. Keep the raw/decompressed limits independent of this bounded input
# transport allowance; the allowance never authorizes a larger decoded image.
_MAX_COMPRESSED_BYTES = _MAX_RAW_PIXEL_BYTES + 128 * 1024


def validate_source_rgba16f_transport(encoded, width, height):
    """Exact existing Android NPY ABI, no quantization or new runtime.

    Keep finite negative/HDR values and half bit patterns. Bound both header
    and pixels before scanning; match SolumVfxHalfFloatTexture.decode.
    """
    if (not isinstance(encoded,bytes) or len(encoded)<10
            or encoded[:8]!=b'\x93NUMPY\x01\x00'
            or type(width) is not int or type(height) is not int
            or not 1<=width<=4096 or not 1<=height<=4096):
        raise FormatError('VFX_SOURCE_HALF_HEADER_INVALID')
    size=struct.unpack_from('<H',encoded,8)[0];offset=10+size
    count=width*height*8
    if (not 1<=size<=4096 or offset>len(encoded) or count>_MAX_RAW_PIXEL_BYTES
            or offset+count!=len(encoded) or encoded[offset-1:offset]!=b'\n'):
        raise BoundsError('VFX_SOURCE_HALF_PAYLOAD_BOUNDS')
    try:header=encoded[10:offset].decode('ascii').strip()
    except UnicodeDecodeError as error:raise FormatError('VFX_SOURCE_HALF_HEADER_ASCII') from error
    match=re.fullmatch(r"\{'descr': '<f2', 'fortran_order': False, 'shape': \(1, ([0-9]+), ([0-9]+), 4\)\}",header)
    if not match or (match.group(1),match.group(2))!=(str(height),str(width)):
        raise FormatError('VFX_SOURCE_HALF_LAYOUT_MISMATCH')
    for (bits,) in struct.iter_unpack('<H',memoryview(encoded)[offset:]):
        if bits & 0x7c00 == 0x7c00:
            raise FormatError('VFX_SOURCE_HALF_NONFINITE')
    return {'transport_sha256':hashlib.sha256(encoded).hexdigest(),
            'transport_format':'RGBA16F_NPY','byte_identical':True,
            'max_component_absolute_error':0.0,'width':width,'height':height}

def _paeth(left, up, upper_left):
    predictor = left + up - upper_left
    a, b, c = abs(predictor - left), abs(predictor - up), abs(predictor - upper_left)
    return left if a <= b and a <= c else up if b <= c else upper_left


def convert_png16_rgba_unorm_to_half(png):
    return _convert_png16_unorm(png,grayscale=False)


def convert_png16_g16_unorm_to_float32(png):
    """Keep G16 normalized source precision; never pass through Bitmap/UNORM8."""
    return _convert_png16_unorm(png,grayscale=True)


def _convert_png16_unorm(png, *, grayscale):
    if not isinstance(png, bytes) or not png.startswith(b"\x89PNG\r\n\x1a\n"):
        raise FormatError("VFX_PNG16_SIGNATURE_INVALID")
    offset, ihdr, idat, ended = 8, None, bytearray(), False
    while offset + 12 <= len(png):
        length = struct.unpack_from(">I", png, offset)[0]
        kind = png[offset + 4:offset + 8]
        end = offset + 12 + length
        if length > _MAX_COMPRESSED_BYTES or end > len(png):
            raise BoundsError("VFX_PNG16_CHUNK_BOUNDS")
        payload = png[offset + 8:offset + 8 + length]
        checksum = struct.unpack_from(">I", png, offset + 8 + length)[0]
        if zlib.crc32(kind + payload) & 0xffffffff != checksum:
            raise FormatError("VFX_PNG16_CHUNK_CRC")
        if kind == b"IHDR":
            if ihdr is not None or length != 13:
                raise FormatError("VFX_PNG16_IHDR_COUNT_OR_LENGTH")
            ihdr = struct.unpack(">IIBBBBB", payload)
        elif kind == b"IDAT":
            if ihdr is None or ended:
                raise FormatError("VFX_PNG16_IDAT_ORDER")
            idat.extend(payload)
            if len(idat) > _MAX_COMPRESSED_BYTES:
                raise BoundsError("VFX_PNG16_COMPRESSED_BUDGET")
        elif kind == b"IEND":
            if length or end != len(png):
                raise FormatError("VFX_PNG16_TRAILING_BYTES")
            ended = True
            break
        elif kind[0] & 0x20 == 0:
            raise UnsupportedError("VFX_PNG16_UNKNOWN_CRITICAL_CHUNK")
        offset = end
    if ihdr is None or not ended or not idat:
        raise FormatError("VFX_PNG16_REQUIRED_CHUNKS_MISSING")
    width, height, depth, color, compression, filtering, interlace = ihdr
    bytes_per_pixel=2 if grayscale else 8
    if (width < 1 or height < 1 or width > 4096 or height > 4096
            or width * height * (4 if grayscale else bytes_per_pixel) > _MAX_RAW_PIXEL_BYTES
            or (depth, color, compression, filtering, interlace) != (16, 0 if grayscale else 6, 0, 0, 0)):
        raise UnsupportedError("VFX_PNG16_G16_NONINTERLACED_REQUIRED" if grayscale else "VFX_PNG16_RGBA_NONINTERLACED_REQUIRED")
    stride = width * bytes_per_pixel
    expected = height * (stride + 1)
    decompressor = zlib.decompressobj()
    scanlines = decompressor.decompress(bytes(idat), expected + 1)
    if (len(scanlines) != expected or not decompressor.eof
            or decompressor.unused_data or decompressor.unconsumed_tail):
        raise FormatError("VFX_PNG16_ZLIB_OR_SIZE_MISMATCH")
    pixels = bytearray(stride * height)
    previous = bytearray(stride)
    for y in range(height):
        start = y * (stride + 1)
        mode = scanlines[start]
        if mode > 4:
            raise UnsupportedError("VFX_PNG16_FILTER_UNSUPPORTED")
        row = bytearray(scanlines[start + 1:start + 1 + stride])
        if mode:
            for x in range(stride):
                left = row[x - bytes_per_pixel] if x >= bytes_per_pixel else 0
                up = previous[x]
                upper_left = previous[x - bytes_per_pixel] if x >= bytes_per_pixel else 0
                predictor = (left if mode == 1 else up if mode == 2
                             else (left + up) // 2 if mode == 3
                             else _paeth(left, up, upper_left))
                row[x] = (row[x] + predictor) & 255
        pixels[y * stride:(y + 1) * stride] = row
        previous = row
    element_size=4 if grayscale else 2
    encoding='<f' if grayscale else '<e'
    half = bytearray(len(pixels)//2*element_size)
    maximum_error = 0.0
    for index, (value,) in enumerate(struct.iter_unpack(">H", pixels)):
        normalized = value / 65535.0
        struct.pack_into(encoding, half, index * element_size, normalized)
        actual = struct.unpack_from(encoding, half, index * element_size)[0]
        maximum_error = max(maximum_error, abs(actual - normalized))
    encoded, layout = _encode_source_npy(bytes(half), width, height, 1, "TSF_R32F" if grayscale else "TSF_RGBA16F")
    if not math.isfinite(maximum_error):
        raise FormatError("VFX_PNG16_NONFINITE_CONVERSION")
    return encoded, {"schema": "solum.vfx-g16-float32-conversion/v1" if grayscale else "solum.vfx-unorm16-half-conversion/v1",
                     "status": "VERIFIED_CONVERSION_NOT_VISUAL_PASS",
                     "source_format": "TSF_G16" if grayscale else "TSF_RGBA16", "transport_format": "R32F_NPY" if grayscale else "RGBA16F_NPY",
                     "width": width, "height": height,
                     "source_png_sha256": hashlib.sha256(png).hexdigest(),
                     "transport_sha256": hashlib.sha256(encoded).hexdigest(),
                     "max_component_absolute_error": maximum_error,
                     "layout": layout, "physical_upload_verified": False}
