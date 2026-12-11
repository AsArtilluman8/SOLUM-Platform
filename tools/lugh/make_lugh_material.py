#!/usr/bin/env python3
"""Generate the Lugh variant of Filament's gltfio base ubershader (opaque lit).

The gltfio template (Filament 1.71.4, Apache-2.0, libs/gltfio/materials/base.mat.in) stays unchanged, so every glTF PBR
input keeps working. Lugh adds, in the template's own hooks:
  * indirect diffuse from the probe volume atlas (DDGI-style, SolumLughProbeVolume.h)
  * indirect specular from the local octahedral reflection probes (box projected, SolumLughReflectionProbes.h)
  * split-sum env BRDF (Karis 2014 mobile fit) and specular occlusion from the material AO (Lagarde 2014)
The result is added as emissive, pre-multiplied by the camera exposure, so it is in the same units as Filament's lights.
The material then sets ambientOcclusion = 0: with specularAmbientOcclusion = simple (template default) this removes the
scene's global IBL (diffuse and specular) for Lugh surfaces only. Indoors the global sky IBL was 13-21x too bright.
Where no valid probe covers a pixel (outside the volume, i.e. exteriors) the surface keeps Filament's sky IBL, as the plan
specifies for exteriors; inside, the sky reaches surfaces only through the probes.
usage: make_lugh_material.py <filament_src_root> <out_dir>   -> solum_lugh_lit_{opaque,masked}.mat
Double-sidedness is per instance (gltfio sets MaterialInstance.setDoubleSided), as in the gltfio ubershaders.
"""
import re
import sys
from pathlib import Path

FUNCS = r'''
    #define LUGH_MAX_REFL 64
    vec2 lughOctEncode(highp vec3 n) {
        n /= (abs(n.x) + abs(n.y) + abs(n.z));
        vec2 e = n.xy;
        if (n.z < 0.0) e = (1.0 - abs(n.yx)) * vec2(n.x >= 0.0 ? 1.0 : -1.0, n.y >= 0.0 ? 1.0 : -1.0);
        return e;
    }
    highp vec2 lughTileUV(highp float id, float k, vec3 dir, highp vec2 invSize) {
        highp float perRow = materialParams.lughVolumeDims.w;
        highp float row = floor(id / perRow), col = id - row * perRow;
        highp vec2 o = vec2(col, row) * (k + 2.0) + 1.0;
        return (o + (lughOctEncode(dir) * 0.5 + 0.5) * k) * invSize;
    }
    // irradiance E at p (normal n, view = camera -> p); Majercik 2019 sampling, same code as ProbeVolume::irradiance
    bool lughIrradiance(highp vec3 p, vec3 n, vec3 view, out vec3 E) {
        highp float sp = materialParams.lughVolumeLo.w;
        highp vec3 pb = p + (n * 0.2 - view * 0.8) * (0.3 * sp);
        highp vec3 q = (pb - materialParams.lughVolumeLo.xyz) / sp;
        highp vec3 dims = materialParams.lughVolumeDims.xyz;
        highp vec3 i0 = floor(q); vec3 f = vec3(q - i0);
        vec3 acc = vec3(0.0); float W = 0.0;
        for (int c = 0; c < 8; c++) {
            vec3 off = vec3(float(c & 1), float((c >> 1) & 1), float((c >> 2) & 1));
            highp vec3 g = i0 + off;
            if (any(lessThan(g, vec3(0.0))) || any(greaterThanEqual(g, dims))) continue;
            highp float id = (g.z * dims.y + g.y) * dims.x + g.x;
            highp vec3 pp = materialParams.lughVolumeLo.xyz + g * sp;
            vec3 dirTo = normalize(vec3(pp - p));
            float w = (dot(dirTo, n) + 1.0) * 0.5; w = w * w + 0.2;
            highp vec3 pr = pb - pp; highp float dl = length(pr); vec3 dd = dl > 1e-5 ? vec3(pr / dl) : n;
            highp vec2 m = textureLod(materialParams_lughDepth, lughTileUV(id, 16.0, dd, materialParams.lughAtlasInv.zw), 0.0).rg;
            if (dl > m.x) { highp float var = abs(m.y - m.x * m.x), t = dl - m.x; float ch = float(var / (var + t * t)); ch = max(ch * ch * ch, 0.0); w *= max(0.05, ch); }
            w = max(1e-6, w); if (w < 0.2) w *= w * w / 0.04;
            vec3 tw = mix(1.0 - f, f, off); w *= tw.x * tw.y * tw.z;
            vec4 irr = textureLod(materialParams_lughIrradiance, lughTileUV(id, 8.0, n, materialParams.lughAtlasInv.xy), 0.0);
            w *= irr.a;   // alpha = probe validity
            acc += irr.rgb * w; W += w;
        }
        if (W <= 1e-8) return false;
        E = acc * (PI / W);
        return true;
    }
    // prefiltered radiance from the nearest reflection probe whose box contains p (Lagarde & Zanuttini 2012)
    bool lughReflection(highp vec3 p, vec3 R, float rough, out vec3 L) {
        int best = -1; highp float bd = 1e30; int cnt = int(materialParams.lughReflInfo.x);
        for (int i = 0; i < LUGH_MAX_REFL; i++) {
            if (i >= cnt) break;
            highp vec3 mn = materialParams.lughReflMin[i].xyz, mx = materialParams.lughReflMax[i].xyz;
            if (any(lessThan(p, mn)) || any(greaterThan(p, mx))) continue;
            highp vec3 dv = p - materialParams.lughReflCentre[i].xyz; highp float d = dot(dv, dv);
            if (d < bd) { bd = d; best = i; }
        }
        if (best < 0) return false;
        highp vec3 mn = materialParams.lughReflMin[best].xyz, mx = materialParams.lughReflMax[best].xyz, c = materialParams.lughReflCentre[best].xyz;
        highp vec3 Rs = vec3(abs(R.x) < 1e-5 ? 1e-5 : R.x, abs(R.y) < 1e-5 ? 1e-5 : R.y, abs(R.z) < 1e-5 ? 1e-5 : R.z);
        highp vec3 tf = max((mn - p) / Rs, (mx - p) / Rs);
        highp float t = max(0.0, min(min(tf.x, tf.y), tf.z));
        vec3 d = normalize(vec3(p + vec3(R) * t - c));
        float res = materialParams.lughReflInfo.y, levels = materialParams.lughReflInfo.z;
        float lv = clamp(rough, 0.0, 1.0) * (levels - 1.0), l0 = floor(lv), l1 = min(levels - 1.0, l0 + 1.0);
        highp vec2 e = (lughOctEncode(d) * 0.5 + 0.5) * res + 1.0;
        highp vec2 uv0 = (vec2(l0, float(best)) * (res + 2.0) + e) * materialParams.lughReflAtlasInv.xy;
        highp vec2 uv1 = (vec2(l1, float(best)) * (res + 2.0) + e) * materialParams.lughReflAtlasInv.xy;
        L = mix(textureLod(materialParams_lughReflection, uv0, 0.0).rgb, textureLod(materialParams_lughReflection, uv1, 0.0).rgb, lv - l0);
        return true;
    }
    vec3 lughEnvBRDF(vec3 f0, float rough, float NoV) {   // Karis 2014 (UE EnvBRDFApprox)
        const vec4 c0 = vec4(-1.0, -0.0275, -0.572, 0.022), c1 = vec4(1.0, 0.0425, 1.04, -0.04);
        vec4 r = rough * c0 + c1;
        float a004 = min(r.x * r.x, exp2(-9.28 * NoV)) * r.x + r.y;
        vec2 AB = vec2(-1.04, 1.04) * a004 + r.zw;
        return f0 * AB.x + AB.y;
    }
    float lughSpecOcc(float NoV, float ao, float rough) {   // Lagarde & de Rousiers 2014
        return clamp(pow(NoV + ao, exp2(-16.0 * rough - 1.0)) - 1.0 + ao, 0.0, 1.0);
    }
'''

PARAMS = r''',
        // Lugh (probe volume + reflection probes), see SolumLughProbeVolume.h / SolumLughReflectionProbes.h
        { type : float, name : lughEnabled },
        // KHR_materials_specular factors (as gltfio specular.mat.in; no specular textures: 8-sampler limit). The
        // provider sets the KHR defaults 1 / white, the asset loader overwrites them for materials that use the extension.
        { type : float, name : specularStrength },
        { type : float3, name : specularColorFactor },
        { type : sampler2d, name : lughIrradiance, precision : medium },
        { type : sampler2d, name : lughDepth, precision : high },
        { type : sampler2d, name : lughReflection, precision : medium },
        { type : float4, name : lughVolumeLo, precision : high },
        { type : float4, name : lughVolumeDims, precision : high },
        { type : float4, name : lughAtlasInv, precision : high },
        { type : float4, name : lughReflInfo },
        { type : float2, name : lughReflAtlasInv, precision : high },
        { type : float4[64], name : lughReflCentre, precision : high },
        { type : float4[64], name : lughReflMin, precision : high },
        { type : float4[64], name : lughReflMax, precision : high }'''

FRAGMENT = r'''
        #if defined(SHADING_MODEL_LIT)
        material.specularFactor = materialParams.specularStrength;
        material.specularColorFactor = materialParams.specularColorFactor;
        if (materialParams.lughEnabled > 0.5) {
            highp vec3 P = getUserWorldPosition();
            vec3 N = getWorldNormalVector(), V = getWorldViewVector();
            float NoV = max(dot(N, V), 1e-4);
            float ao = material.ambientOcclusion;
            vec3 diffuseColor = material.baseColor.rgb * (1.0 - material.metallic);
            vec3 f0d = min(vec3(0.16 * material.reflectance * material.reflectance) * materialParams.specularColorFactor, vec3(1.0))
                     * materialParams.specularStrength;   // KHR_materials_specular dielectric F0
            vec3 f0 = mix(f0d, material.baseColor.rgb, material.metallic);
            vec3 ind = vec3(0.0), E, Ls;
            bool covered = lughIrradiance(P, N, -V, E);   // outside every valid probe: exterior, keep the sky IBL
            if (covered) {
            ind += diffuseColor * E * (ao / PI);
            float r = material.roughness;
            vec3 R = reflect(-V, N);
            float k = (1.0 - r) * (sqrt(1.0 - r) + r);   // dominant specular direction (Lagarde & de Rousiers 2014)
            R = normalize(mix(N, R, k));
            if (lughReflection(P, R, r, Ls)) ind += Ls * lughEnvBRDF(f0, r, NoV) * lughSpecOcc(NoV, ao, r);
            material.emissive.rgb += ind * getExposure();   // template emissive.w = 0: pre-expose like the lights
            material.ambientOcclusion = 0.0;                // removes the global IBL for this pixel (see header)
            }
        }
        #endif
'''


def main(src_root, out_dir):
    for blending in ('opaque', 'masked'):
        make(src_root, blending, Path(out_dir) / ('solum_lugh_lit_%s.mat' % blending))


def make(src_root, blending, out):
    t = (Path(src_root) / 'libs/gltfio/materials/base.mat.in').read_text()
    t = (t.replace('${SHADINGMODEL}', 'lit').replace('${BLENDING}', blending).replace('${DOUBLESIDED}', 'false')
          .replace('${TRANSPARENCY}', 'default').replace('${CUSTOM_VERTEX}', '').replace('${CUSTOM_PARAMS}', PARAMS)
          .replace('${CUSTOM_FRAGMENT}', FRAGMENT))
    t = t.replace('name : base_lit_%s,' % blending, 'name : solum_lugh_lit_%s,' % blending)
    # feature level 1 allows 8 material samplers: the 3 clear-coat maps make room for the 3 Lugh atlases. Clear-coat
    # factors stay; a glTF material with clear-coat textures keeps the standard gltfio material (provider rule).
    for m in ('clearCoatMap', 'clearCoatRoughnessMap', 'clearCoatNormalMap'):
        t, n = re.subn(r'\n\s*\{ type : sampler2d, name : %s \},' % m, '', t); assert n == 1, m
    t, n = re.subn(r'\n\s*if \(materialParams\.clearCoat(Normal|Roughness)?Index > -1\) \{.*?\n\s*\}', '', t, flags=re.S); assert n == 3, n
    head = 'fragment {\n    void material('
    assert head in t, 'template layout changed'
    t = t.replace(head, 'fragment {\n' + FUNCS + '\n    void material(')
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    Path(out).write_text('// GENERATED by tools/lugh/make_lugh_material.py from Filament gltfio base.mat.in (Apache-2.0). Do not edit.\n' + t)
    print(out)


if __name__ == '__main__':
    main(*sys.argv[1:3])
