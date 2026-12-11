package com.solum.engine.vfx;

/** UE 5.1 current camera-noise numerical domain, not Niagara 3D curl/field noise.
 * Source permutation data and 1D gradient contract are version-bound to
 * Core/Private/Math/UnrealMath.cpp at bd14f12b6ec2153ef168a4ae958be8f68d3cd68b,
 * SHA256 3b8226b701087f26ddbcd8ecb386cce6ccaa29bd72b02559689999d42fbf77bb.
 * No procedural replacement table, hidden seed or frame-age substitution.
 */
public final class SolumVfxSourceNoise1D {
    private SolumVfxSourceNoise1D() { }
    private static final int[] PERMUTATION={
        63,9,212,205,31,128,72,59,137,203,195,170,181,115,165,40,116,139,175,225,132,99,222,2,41,15,197,93,169,90,228,43,221,38,206,204,73,17,97,10,96,47,32,138,136,30,219,
        78,224,13,193,88,134,211,7,112,176,19,106,83,75,217,85,0,98,140,229,80,118,151,117,251,103,242,81,238,172,82,110,4,227,77,243,46,12,189,34,188,200,161,68,76,171,194,
        57,48,247,233,51,105,5,23,42,50,216,45,239,148,249,84,70,125,108,241,62,66,64,240,173,185,250,49,6,37,26,21,244,60,223,255,16,145,27,109,58,102,142,253,120,149,160,
        124,156,79,186,135,127,14,121,22,65,54,153,91,213,174,24,252,131,192,190,202,208,35,94,231,56,95,183,163,111,147,25,67,36,92,236,71,166,1,187,100,130,143,237,178,158,
        104,184,159,177,52,214,230,119,87,114,201,179,198,3,248,182,39,11,152,196,113,20,232,69,141,207,234,53,86,180,226,74,150,218,29,133,8,44,123,28,146,89,101,154,220,126,
        155,122,210,168,254,162,129,33,18,209,61,191,199,157,245,55,164,167,215,246,144,107,235
    };
    private static float gradient(int hash,float distance) {
        int index=hash&15;
        float slope=(index<8?index-8:index-7)*0.125f;
        return slope*distance;
    }
    public static float sample(float position) {
        if(!Float.isFinite(position))throw new IllegalArgumentException("vfx_source_noise_position_nonfinite");
        float floor=(float)Math.floor(position);
        // Source converts the floor to int32. Do not emulate undefined native
        // conversion outside that range by silently saturating Java's cast.
        if(floor < -2147483648.0f || floor >= 2147483648.0f)
            throw new IllegalArgumentException("vfx_source_noise_int32_domain_exceeded");
        int cell=((int)floor)&255;
        float fraction=position-floor;
        float weight=fraction*fraction*fraction*(fraction*(fraction*6.0f-15.0f)+10.0f);
        float left=gradient(PERMUTATION[cell],fraction);
        float right=gradient(PERMUTATION[(cell+1)&255],fraction-1.0f);
        return 2.0f*(left+weight*(right-left));
    }
}
