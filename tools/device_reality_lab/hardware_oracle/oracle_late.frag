#version 450
#extension GL_GOOGLE_include_directive : require
#include "oracle_late_lighting.glsl"
// Compiled modes:0 forward PBR,1 current attributes,2 late PBR,
// 3/4 separate transport-cost controls (NEVER substituted in primary A/B).
#ifndef LATE_MODE
#define LATE_MODE 0
#endif
layout(location=0) in vec2 surfaceUv;
#if LATE_MODE == 1
layout(location=0) out uvec2 currentAttributes;
#else
layout(location=0) out vec4 outColor;
#endif
#if LATE_MODE == 2 || LATE_MODE == 4
layout(input_attachment_index=0,set=0,binding=0) uniform usubpassInput attributes;
#endif
void main() {
    vec2 uv;
#if LATE_MODE == 2 || LATE_MODE == 4
    uvec2 bits = subpassLoad(attributes).xy;
    if ((bits.x&0x80000000u)==0u) { outColor=vec4(0); return; }
    uv = uintBitsToFloat(uvec2(bits.x&0x7fffffffu,bits.y));
#else
    uv=surfaceUv;
    // Same analytic alpha coverage BEFORE lighting and BEFORE attribute storage.
    if (fract(uv.x*5.0+uv.y*3.0)<0.25) discard;
#endif
#if LATE_MODE == 1
    // UV is nonnegative in this fixture. Sign bit is explicit coverage validity;
    // all 31 magnitude bits are preserved, no quantization or approximation.
    currentAttributes = floatBitsToUint(uv)|uvec2(0x80000000u,0u);
#elif LATE_MODE == 3 || LATE_MODE == 4
    outColor=vec4(uv,0.25,1.0);
#else
    outColor=identicalLighting(uv);
#endif
}
