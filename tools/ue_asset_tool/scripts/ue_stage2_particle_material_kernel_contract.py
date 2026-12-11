"""UE 5.1 source kernels only; no shader, execution or visual proof credit.

Texture values/derivatives and VF inputs remain caller-owned typed inputs.
This intentionally does not invent sampling, blend or coverage permutations.
"""
from ue_stage2_particle_material_completion_contract import SOURCE_SHA
import hashlib
import math


def verify_sources(root):
    expected = dict(SOURCE_SHA)
    expected['Engine/Shaders/Private/MaterialTexture.ush'] = (
        '824739df31757c275707e2bc54d9ccea2fc8b407dcee2db5667d5066820a1f93')
    expected['Engine/Source/Runtime/Engine/Private/Materials/MaterialExpressions.cpp'] = (
        'c8b673a2d95329bbaa5f0218cceb3282947893707057ce418f0cc8f41b678d13')
    expected['Engine/Source/Runtime/Engine/Private/Materials/HLSLMaterialTranslator.cpp'] = (
        'a1be0ed7d57acecba53c39b4414276579fc1185bd7e2113141aa1d7094a8d9cd')
    for path, digest in expected.items():
        if hashlib.sha256((root / path).read_bytes()).hexdigest() != digest:
            raise ValueError('MATERIAL_KERNEL_SOURCE_IDENTITY_MISMATCH:' + path)
    return expected


def color_texture_lookup(value):
    """MaterialTexture.ush color lookup is identity AFTER resource sampling.

Hardware resource format/sRGB decode is separate. Do not double-decode here.
"""
    return value


def curve_atlas_uv(input_time, resolved_row, actual_height):
    """CurveAtlasRowParameter::Compile finite UV fixture, not curve evaluation.

The row default comes from Atlas.GetCurveIndex, not stale serialized DefaultValue.
Resolved scalar override may be fractional. Time is unclamped; sampler owns clamp.
Height must be the actual texture property, not curve count or texture width.
Unsupported finite-fixture inputs reject without defining a UE fallback.
"""
    if (not all(math.isfinite(x) for x in (input_time, resolved_row, actual_height))
            or actual_height <= 0):
        raise ValueError('MATERIAL_KERNEL_ATLAS_FINITE_FIXTURE_UNSUPPORTED')
    return (input_time, (resolved_row + .5) / actual_height)


def curve_atlas_index(curve_identity, ordered_gradient_identities):
    """CurveLinearColorAtlas.cpp GetCurveIndex: first identity match.

Missing curve is unresolved input, never silently row0. This is not the custom
primitive-data branch, nor does it resolve a later scalar parameter override.
"""
    if not curve_identity:
        raise ValueError('MATERIAL_KERNEL_CURVE_NOT_IN_ATLAS')
    try:
        return ordered_gradient_identities.index(curve_identity)
    except ValueError:
        raise ValueError('MATERIAL_KERNEL_CURVE_NOT_IN_ATLAS') from None


def verify_curve_atlas_sources(root):
    expected = {
        'Engine/Source/Runtime/Engine/Private/Curves/CurveLinearColorAtlas.cpp':
        'e5b22a7a97c7f5618d40f78d959f3de67bf573b80a89e70fe7cc29a35652d2a0',
        'Engine/Source/Runtime/Engine/Classes/Curves/CurveLinearColorAtlas.h':
        'b1213cafef3f378c3caa8910fd2226c3fdfd8583152c641ab5d1ba7e70d9a6c3',
    }
    for path, sha in expected.items():
        if hashlib.sha256((root / path).read_bytes()).hexdigest() != sha:
            raise ValueError('MATERIAL_KERNEL_ATLAS_SOURCE_CHANGED:'+path)
    return expected


def dynamic_parameter(factory, index, compiled_mask, valid_mask, slots, default):
    """MaterialTemplate.ush GetDynamicParameter; masks are NOT interchangeable."""
    if factory == 'NIAGARA':
        if index in range(4) and compiled_mask & (1 << index) and valid_mask & (1 << index):
            if index not in slots:
                raise ValueError('MATERIAL_KERNEL_REQUIRED_DYNAMIC_SLOT_MISSING')
            return slots[index]
    elif factory == 'LEGACY_PARTICLE':
        if index == 0:
            if index not in slots:
                raise ValueError('MATERIAL_KERNEL_REQUIRED_DYNAMIC_SLOT_MISSING')
            return slots[index]
    elif factory != 'OTHER':
        raise ValueError('MATERIAL_KERNEL_FACTORY_UNKNOWN')
    return default


def material_if(a, b, greater, equal, less, threshold):
    """Finite scalar branch of both analytic and non-analytic If lowering.

Equal=None means unconnected equality input. Branch values may carry typed
derivative payloads: return the selected payload, never average derivatives.
"""
    if equal is None:
        return greater if a >= b else less
    if threshold is None:
        raise ValueError('MATERIAL_KERNEL_IF_THRESHOLD_REQUIRED')
    if abs(a - b) > threshold:
        return greater if a >= b else less
    return equal


def tiled_uv(uv, ddx, ddy, tiling):
    """TextureCoordinate without unmirror flags; scale footprint with UV."""
    if any(len(x) != 2 for x in (uv, ddx, ddy, tiling)):
        raise ValueError('MATERIAL_KERNEL_UV_DIMENSION')
    return tuple(tuple(x[i] * tiling[i] for i in range(2)) for x in (uv, ddx, ddy))


def derivative_coverage(mask):
    """UE forward masked coverage helper; not a universal alpha test."""
    coverage = 0
    for threshold, bits in ((0.01, 0x8), (0.25, 0x9), (0.50, 0xD), (0.75, 0xF)):
        if mask > threshold:
            coverage = bits
    return coverage
