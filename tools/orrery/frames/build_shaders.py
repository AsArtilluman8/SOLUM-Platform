#!/usr/bin/env python3
"""Builds the CPU reference-frame sources from the live P63 sources (no hand copies):
  sky_shader.h     <- p63_3_analytic_sky.mat              (glsl2cpp.py; + setParameter by name = MaterialInstance)
  sky_uniforms.h   <- SolumAnalyticSkyRenderer.applyUniforms/cloudSunTransmittance + SolumUdsAerialTransmittanceLut
                      (transpile_env.port, the same rules as the parity-verified controller port)"""
import os, re, subprocess, sys
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, "../../.."))
sys.path.insert(0, os.path.join(ROOT, "tools/orrery"))
import transpile_env  # noqa: E402
P63 = os.path.join(ROOT, "apps/engine/src/main/java/com/solum/engine/environment/p63/")
MAT = os.path.join(ROOT, "apps/engine/src/main/materials/")
TYPES = {"float": ["float"], "float2": ["float"] * 2, "float3": ["float"] * 3, "float4": ["float"] * 4, "int": ["int"], "bool": ["bool"]}


def method(src, signature_regex):
    m = re.search(signature_regex, src)
    assert m, signature_regex
    start = src.rfind("\n", 0, m.start()) + 1
    b = src.index("{", m.end() - 1)
    e = transpile_env.match_paren(src, b)
    return src[start:e + 1]


def shader(mat, out, name, *defines):
    subprocess.run([sys.executable, os.path.join(HERE, "glsl2cpp.py"), MAT + mat, os.path.join(HERE, out), name, *defines], check=True)
    src = open(MAT + mat).read()
    params = re.findall(r"\{\s*type\s*:\s*(\w+)\s*,\s*name\s*:\s*(\w+)", src[:src.index("fragment")])
    s = ["    // MaterialInstance.setParameter by name (unknown names are an error, like Filament)"]
    for arity in (1, 2, 3, 4):
        s.append(f"    void setParameter(const std::string& n, " + ", ".join(f"float a{i}" for i in range(arity)) + ") {")
        for t, n in params:
            if len(TYPES.get(t, [])) == arity and TYPES[t][0] == "float":
                if arity == 1:
                    s.append(f'        if (n == "{n}") {{ materialParams.{n} = a0; return; }}')
                else:
                    s.append(f'        if (n == "{n}") {{ materialParams.{n} = vec{arity}(' + ", ".join(f"a{i}" for i in range(arity)) + "); return; }")
        s.append('        throw std::invalid_argument("setParameter: no float' + str(arity) + ' parameter " + n);')
        s.append("    }")
    s.append("    void setParameter(const std::string& n, bool v) {")
    for t, n in params:
        if t == "bool":
            s.append(f'        if (n == "{n}") {{ materialParams.{n} = v; return; }}')
    s.append('        setParameter(n, v ? 1.0f : 0.0f);')
    s.append("    }")
    s.append("    void setParameter(const std::string& n, int v) {")
    for t, n in params:
        if t == "int":
            s.append(f'        if (n == "{n}") {{ materialParams.{n} = v; return; }}')
    s.append('        throw std::invalid_argument("setParameter: no int parameter " + n);')
    s.append("    }")
    s.append("    void setTexture(const std::string& n, const Texture3D* t) {")
    for t, n in params:
        if t.lower() == "sampler3d":
            s.append(f'        if (n == "{n}") {{ materialParams_{n} = t; return; }}')
    s.append('        throw std::invalid_argument("setTexture: no sampler3d " + n);')
    s.append("    }")
    s.append("    void setTexture(const std::string& n, const Texture2D* t) {")
    for t, n in params:
        if t.startswith("sampler") and t.lower() != "sampler3d":
            s.append(f'        if (n == "{n}") {{ materialParams_{n} = t; return; }}')
    s.append('        throw std::invalid_argument("setTexture: no sampler " + n);')
    s.append("    }")
    path = os.path.join(HERE, out)
    h = open(path).read()
    i = h.rindex("};\n}  // namespace glsl")
    h = h[:i] + "\n".join(s) + "\n" + h[i:]
    h = h.replace('#include "filament_shim.h"', '#include "filament_shim.h"\n#include <stdexcept>\n#include <string>')
    open(path, "w").write(h)


def uniforms():
    r = open(P63 + "SolumAnalyticSkyRenderer.java").read()
    parts = [method(r, r"private void applyUniforms\(MaterialInstance instance, SolumAnalyticSkyState state\)\s*\{"),
             method(r, r"private static void cloudSunTransmittance\(\s*SolumAnalyticSkyState state, float\[\] result\)\s*\{")]
    for helper in ("clampUnit", "smoothStep"):
        parts.append(method(r, r"private static float " + helper + r"\([^)]*\)\s*\{"))
    consts = re.findall(r"\n(\s*private static final float\[\] LEGACY_\w+ =[^;]+;)", r)
    java = ("public final class SkyUniformsPort {\n" + "\n".join(consts) + "\n"
            "    SolumEnvironmentIsolationMode isolationMode = SolumEnvironmentIsolationMode.ACCEPTED_COMBINED;\n"
            "    SkyResourceFlags resources = new SkyResourceFlags();\n"
            "    float[] mappedCloudPositionScratch = new float[3];\n"
            "    float[] cloudSunTransmittanceScratch = new float[3];\n"
            "    SKYSHADER_PTR cloudPassInstance = null;\n    SKYSHADER_PTR cloudDensityInstance = null;\n"
            + "\n".join(parts) + "\n}\n")
    java = java.replace("private void applyUniforms(MaterialInstance instance,", "public <Inst> void applyUniforms(Inst instance,")
    java = java.replace("instance == cloudPassInstance || instance == cloudDensityInstance",
                        "(void*)&instance == cloudPassInstance || (void*)&instance == cloudDensityInstance")
    tmp = os.path.join(HERE, "_SkyUniformsPort.java"); open(tmp, "w").write(java)
    cpp = transpile_env.port(tmp, "SkyUniformsPort")
    os.remove(tmp)
    cpp = cpp.replace("SKYSHADER_PTR", "void*").replace("void* cloudPassInstance = nullptr;", "void* cloudPassInstance = nullptr;")
    cpp = re.sub(r"<Inst>\s*template <class Inst>", "template <class Inst>", cpp)
    cpp = cpp.replace("SkyResourceFlags resources = new SkyResourceFlags();", "SkyResourceFlags resources{};")
    cpp = cpp.replace("void applyUniforms(Inst& instance,", "template <class Inst> void applyUniforms(Inst& instance,")
    cpp = cpp.replace("void applyUniforms(Inst instance,", "template <class Inst> void applyUniforms(Inst& instance,")
    cpp = re.sub(r"<Inst>\s*(template <class Inst>\s*)?void applyUniforms", "template <class Inst> void applyUniforms", cpp)
    lut = transpile_env.port(P63 + "SolumUdsAerialTransmittanceLut.java", "SolumUdsAerialTransmittanceLut")
    out = ["// Generated by tools/orrery/frames/build_shaders.py from SolumAnalyticSkyRenderer / SolumUdsAerialTransmittanceLut.",
           "#pragma once", '#include "../../../apps/engine/src/main/cpp/orrery/SolumOrreryEnvironment.h"',
           "namespace solum::orrery::env {",
           "struct SkyResourceFlags { float starTextureAvailable = 1, cloudTextureAvailable = 1, cloudTurbulenceAvailable = 1, cloudDiverseAvailable = 1, auroraTextureAvailable = 1; };",
           lut, cpp, "}  // namespace solum::orrery::env"]
    open(os.path.join(HERE, "sky_uniforms.h"), "w").write("\n".join(out) + "\n")


shader("p63_3_analytic_sky.mat", "sky_shader.h", "SkyShader")
shader("p63_10_cloud_volume_trace.mat", "cloud_density_shader.h", "CloudDensityShader", "SOLUM_CLOUD_DENSITY_ONLY")
shader("p63_10_cloud_volume_trace.mat", "cloud_lighting_shader.h", "CloudLightingShader", "SOLUM_CLOUD_LIGHTING_ONLY")
uniforms()
print("ok")
