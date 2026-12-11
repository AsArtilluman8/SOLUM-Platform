"""Split UE5.1 LWC expressions, never flattened before sampler addressing.

Authority: UE5.1.1 bd14f12b6ec2153ef168a4ae958be8f68d3cd68b,
LWCOperations.ush (Add/Multiply/Divide/Frac) and MaterialTemplate.ush
1962-1998 (Wrap deliberately does NOT fract the final Offset: derivatives).
The caller supplies the source tile size and world Tile/Offset producer.
"""
from dataclasses import dataclass
from .errors import UEAssetError


@dataclass(frozen=True)
class LwcValue:
    tile: str
    offset: str


def scalar_type(width):
    return 'float' if width == 1 else 'vec' + str(width)


def mask(value, channels):
    suffix = '.' + channels
    return LwcValue(f'({value.tile}){suffix}', f'({value.offset}){suffix}')


def widen(value, source_width, width):
    if source_width == width:
        return value
    if source_width != 1:
        raise UEAssetError('LWC_VECTOR_WIDTH_MISMATCH')
    return LwcValue(f'vec{width}({value.tile})', f'vec{width}({value.offset})')


def promote(value, width):
    return value if isinstance(value, LwcValue) else LwcValue(scalar_type(width)+'(0.0)', value)


def to_float(value, tile_size='sourceLwcTileSize'):
    return f'(({value.tile}) * {tile_size} + ({value.offset}))'


def binary(kind, a, b, width):
    lhs, rhs = promote(a, width), promote(b, width)
    if kind in ('Add', 'Subtract'):
        op = '+' if kind == 'Add' else '-'
        return LwcValue(f'(({lhs.tile}) {op} ({rhs.tile}))',
                        f'(({lhs.offset}) {op} ({rhs.offset}))')
    if kind == 'Multiply':
        if not isinstance(a, LwcValue):
            return LwcValue(f'(({rhs.tile}) * ({a}))', f'(({a}) * ({rhs.offset}))')
        if not isinstance(b, LwcValue):
            return LwcValue(f'(({lhs.tile}) * ({b}))', f'(({lhs.offset}) * ({b}))')
        return LwcValue(f'(({lhs.tile}) * {to_float(rhs)} + ({rhs.tile}) * ({lhs.offset}))',
                        f'(({lhs.offset}) * ({rhs.offset}))')
    if kind == 'Divide' and not isinstance(b, LwcValue):
        # LWCDivide(LWC,float) is LWCMultiply(LWC,rcp(float)), not
        # conversion to float followed by division.
        return binary('Multiply', lhs, f'(1.0 / ({b}))', width)
    raise UEAssetError('LWC_BINARY_SEMANTICS_UNSUPPORTED:' + kind)


def address_uv(value, modes):
    if not isinstance(modes, (list, tuple)) or len(modes) != 2:
        raise UEAssetError('LWC_TEXTURE_ADDRESS_MODES_UNVERIFIED')
    parts = []
    for axis, mode in zip('xy', modes):
        scalar = mask(value, axis)
        if mode == 'REPEAT':
            parts.append(f'(fract(({scalar.tile}) * sourceLwcTileSize) + ({scalar.offset}))')
        elif mode in ('CLAMP', 'MIRROR'):
            # UE's Mirror/Clamp deliberately use ToFloat; the actual sampler
            # performs addressing, not a guessed software mirror.
            parts.append(to_float(scalar))
        else:
            raise UEAssetError('LWC_TEXTURE_ADDRESS_MODE_UNSUPPORTED:' + str(mode))
    return 'vec2(' + ','.join(parts) + ')'
