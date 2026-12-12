#pragma once
// Compatibility declarations for the pinned powzix/ooz decoder units.
#include <cassert>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <immintrin.h>

using byte = uint8_t;
using uint8 = uint8_t;
using uint16 = uint16_t;
using uint32 = uint32_t;
using uint64 = uint64_t;
using int16 = int16_t;
using int32 = int32_t;
using int64 = int64_t;
using uint = unsigned int;
#define __forceinline inline __attribute__((always_inline))
#define _byteswap_ushort __builtin_bswap16
#define _byteswap_ulong __builtin_bswap32
#define _byteswap_uint64 __builtin_bswap64
inline bool _BitScanReverse(unsigned long* index, uint32 x) {
    if (!x) return false;
    *index = 31 - __builtin_clz(x);
    return true;
}
inline bool _BitScanForward(unsigned long* index, uint32 x) {
    if (!x) return false;
    *index = __builtin_ctz(x);
    return true;
}
#undef _rotl
inline uint32 _rotl(uint32 x, int n) {
    return (x << (n & 31)) | (x >> ((-n) & 31));
}
