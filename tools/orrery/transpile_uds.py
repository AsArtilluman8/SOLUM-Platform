#!/usr/bin/env python3
"""One-shot assisted port: SOLUM's verified Java UDS-value classes -> C++ (same structure, same operation
order, Java numeric semantics via J:: helpers). Output is reviewed and then owned as C++; Java stays only as the
parity oracle (tools/orrery/run_uds_parity.sh).  usage: transpile_uds.py <java_dir> <out.h> Class..."""
import re, sys

def match_paren(s, i):  # s[i] == '(' or '{'
    open_c = s[i]; close_c = {'(': ')', '{': '}'}[open_c]; d = 0; q = False
    for k in range(i, len(s)):
        c = s[k]
        if c == '"' and s[k - 1] != '\\': q = not q
        if q: continue
        if c == open_c: d += 1
        elif c == close_c:
            d -= 1
            if d == 0: return k
    raise ValueError("unbalanced")

def strip_nested(src, short):
    out = src
    for m in list(re.finditer(r'\n(\s*)public static (?:final )?class (Input|Inputs|Output)\b[^{]*\{', src))[::-1]:
        b = match_paren(out, out.index('{', m.start() + 1 if out[m.start():].startswith('\n') else m.start()))
        name = m.group(2)
        gen = short + ('Output' if name == 'Output' else 'Input')
        out = out[:m.start()] + f"\n{m.group(1)}using {name} = {gen};" + out[b + 1:]
    return out

def wrap_calls(s, fname, pre, post):  # fname( ... )  ->  fname(pre ... post)
    i = 0
    while True:
        m = re.compile(r'(?<![\w.:])' + re.escape(fname) + r'\(').search(s, i)
        if not m: return s
        o = m.end() - 1; c = match_paren(s, o)
        s = s[:o + 1] + pre + s[o + 1:c] + post + s[c:]
        i = o + 1

def cast_int(s):
    while '(int)(' in s:
        i = s.index('(int)('); o = i + 5; c = match_paren(s, o)
        s = s[:i] + 'J::d2i(' + s[o:c + 1] + ')' + s[c + 1:]
    return s

def port(path, cls):
    src = open(path).read()
    short = cls.replace('SolumUds', '')
    src = re.sub(r'^package .*?;\n|^import .*?;\n', '', src, flags=re.M)
    src = strip_nested(src, short)
    if cls == 'SolumUdsSunLensFlare':  # Java ctor-class Preset -> C++ aggregate declared first
        m = re.search(r'\n\s*public static final class Preset\s*\{', src)
        e = match_paren(src, src.index('{', m.start() + 1)); src = src[:m.start()] + src[e + 1:]
        src = re.sub(r'(public final class \w+\s*\{)', r"""\1
    struct Preset {
        std::string name;
        float flareLineIntensity, flareLineLength, flareLineWidth, flareLineCurve, lensDistortion;
        std::vector<std::vector<float>> scalePosition, color;
        std::vector<std::string> texture;
        std::vector<bool> useDistortion;
    };""", src, count=1)
        src = re.sub(r'public static final Preset (\w+)\s*=\s*new Preset\(', r'static inline const Preset \1 = Preset(', src)
        while '= Preset(' in src:
            i = src.index('= Preset(') + 8; e = match_paren(src, i)
            src = src[:i] + '{' + src[i + 1:e] + '}' + src[e + 1:]
        src = re.sub(r'\bnew (?:float\[\]\[\]|String\[\]|boolean\[\])\s*\{', '{', src)
        src = re.sub(r'public static final float\[\]\[\] (\w+)\s*=', r'static inline const std::vector<std::vector<float>> \1 =', src)
        src = re.sub(r'public static Preset (\w+)\(', r'static const Preset& \1(', src)
    src = re.sub(r'\bpublic final class (\w+)\s*\{', r'struct \1 {', src, count=1)
    src = src.rstrip()
    assert src.endswith('}'); src = src[:-1] + '};\n'
    src = re.sub(r'\n\s*private \w+\(\)\s*\{\s*\}', '', src)                       # private ctor
    src = re.sub(r'"\s*\n?\s*\+\s*"', '" "', src)                                  # "a" + "b"
    rep = [
        (r'\b(?:public|private) static final String (\w+)\s*=', r'static inline const std::string \1 ='),
        (r'\b(?:public|private) static final SolumUdsRichCurve\[\] (\w+)\s*=', r'static inline const std::vector<RichCurve> \1 ='),
        (r'\b(?:public|private) static final SolumUdsRichCurve (\w+)\s*=', r'static inline const RichCurve \1 ='),
        (r'\b(?:public|private) static final float\[\] (\w+)\s*=', r'static inline const std::vector<float> \1 ='),
        (r'\b(?:public|private) static final double\[\] (\w+)\s*=', r'static inline const std::vector<double> \1 ='),
        (r'\b(?:public|private) static final (float|double|int|long|boolean) (\w+)\s*=', r'static constexpr \1 \2 ='),
        (r'\b(?:public|private) static ', 'static '),
        (r'\bfinal ', ''),
        (r'\bboolean\b', 'bool'), (r'\bString\b', 'std::string'), (r'\blong\b', 'int64_t'),
        (r'SolumUdsRichCurve\.Key', 'RichCurve::Key'), (r'\bSolumUdsRichCurve\b', 'RichCurve'),
        (r'\bSolumUds(\w+)\.(Inputs|Input)\b', r'\1Input'), (r'\bSolumUds(\w+)\.Output\b', r'\1Output'),
        (r'\bSolumUds(\w+)\.(?=\w)', r'SolumUds\1::'),
        (r'\bnew (float|double|int)\[\]\s*\{', r'std::vector<\1>{'),
        (r'\bnew (float|double|int)\[([^\]]+)\]', r'std::vector<\1>(\2)'),
        (r'\b(float|double|int)\[\] (\w+)\s*(?=[=;])', r'std::vector<\1> \2 '),          # locals
        (r'\b(float|double|int)\[\]\[\] (\w+)(?=\s*[,)])', r'auto&& \2'),
        (r'\b(float|double|int)\[\] (\w+)(?=\s*[,)])', r'auto&& \2'),                    # params
        (r'\bMath\.(\w+)\(', r'J::\1('), (r'\bMath\.PI\b', 'J::PI'),
        (r'\b(?:Float|Double)\.isFinite\(', 'J::isFinite('), (r'\b(?:Float|Double)\.isNaN\(', 'J::isNaN('),
        (r'\bFloat\.MAX_VALUE\b', 'std::numeric_limits<float>::max()'), (r'\bFloat\.NaN\b', 'std::numeric_limits<float>::quiet_NaN()'),
        (r'\bDouble\.NaN\b', 'std::numeric_limits<double>::quiet_NaN()'),
        (r'\bthrow new IllegalArgumentException\(', 'throw std::invalid_argument('),
        (r'\bthrow new IllegalStateException\(', 'throw std::logic_error('),
        (r'(\w)\.length\b', r'\1.size()'),
        (r'(\d)[dD]\b', r'\1'),
    ]
    for a, b in rep: src = re.sub(a, b, src)
    src = re.sub(r'\b[\w.\[\]]+ == null\b', 'false', src)
    src = re.sub(r'\b[\w.\[\]]+ != null\b', 'true', src)
    src = re.sub(r'\bnew (\w+)\(\)', r'\1{}', src)
    src = re.sub(r'(?<![\w"])((?:\w|\.|\(|\))+) % ', r'J::fmodJ(\1, ', src) if False else src
    for helper in ('curve', 'key'):  # per-class private helpers -> shared free functions
        m = re.search(r'\n\s*static [\w:<>]+ ' + helper + r'\([^)]*\)\s*\{', src)
        if m:
            e = match_paren(src, src.index('{', m.start() + 1))
            src = src[:m.start()] + src[e + 1:]
    # explicit, reviewed fix-ups (Java semantics that regex cannot infer)
    manual = [
        ('next %= 29.53;', 'next = std::fmod(next, 29.53);'),
        ('double result = value % modulus;', 'double result = std::fmod(value, modulus);'),
        ('std::vector<double> cross = cross(', 'std::vector<double> cross = SolumUdsMoonTrajectory::cross('),
        ('(((green - blue) / delta) % 6.0f)', 'std::fmod((green - blue) / delta, 6.0f)'),
        ('(hue + 180.0f) % 360.0f', 'std::fmod(hue + 180.0f, 360.0f)'),
        ('sector % 2.0f', 'std::fmod(sector, 2.0f)'),
        ('"SOURCE_REQUEST_" + output.volumetricRenderingMode', '"SOURCE_REQUEST_" + std::to_string(output.volumetricRenderingMode)'),
        ('static float[][] CURVE_RGB =', 'static inline const std::vector<std::vector<float>> CURVE_RGB ='),
    ]
    for a, b in manual:
        if a in src: src = src.replace(a, b)
    src = re.sub(r'(?<![\w"])(\d+(?:_\d+)+)', lambda m: m.group(1).replace('_', ''), src)  # 1_000 literals only
    src = re.sub(r'"([\w +]+)"\.equals\((\w+)\)', r'(\2 == "\1")', src)
    src = re.sub(r'\b(\w+)\.equals\((\w+)\)', r'(\1 == \2)', src)
    src = re.sub(r'\bstatic (float|double|int)\[\] (\w+)\(', r'static std::vector<\1> \2(', src)
    src = src.replace('''return std::string.format(Locale.US,
            "%s preset=%s depthVisibility=%.3f clearSkyBrightness=%.3f line=%s",
            RUNTIME_BOUNDARY, preset(preset).name, visibility, brightness, FLARE_LINE_STATUS);''', '''return RUNTIME_BOUNDARY + " preset=" + SolumUdsSunLensFlare::preset(preset).name + " depthVisibility=" +
            J::formatFixed(visibility, 3) + " clearSkyBrightness=" + J::formatFixed(brightness, 3) + " line=" + FLARE_LINE_STATUS;''')
    src = cast_int(src)
    src = wrap_calls(src, 'curve', '{', '}')
    # evaluate(Input in, Output out) -> const Input& / Output&
    src = re.sub(r'static void (\w+)\((Inputs|Input) (\w+), Output (\w+)\)', r'static void \1(const \2& \3, Output& \4)', src)
    src = re.sub(r'(static [\w:<>]+ \w+\([^)]*?)\b(\w+Input|\w+Output|Inputs|Input|Output) (\w+)(?=[,)])', r'\1\2& \3', src)
    for _ in range(4):
        src = re.sub(r'(static [\w:<>]+ \w+\((?:[^)]*?,\s*)?)(?<!const )\b(\w*Inputs?)& ', r'\1const \2& ', src)
    # method signatures (may span lines): Java object params are references
    def sig(m):
        params = m.group(2)
        params = re.sub(r'(?<![\w&])(?:const )?(\w*Inputs?)&?\s+(\w+)', r'const \1& \2', params)
        params = re.sub(r'(?<![\w&])(\w*Output)&?\s+(\w+)', r'\1& \2', params)
        return m.group(1) + params + ')'
    src = re.sub(r'(static [\w:<>]+ \w+\()([^)]*)\)', sig, src)
    return src

if __name__ == "__main__":
    java, outp, classes = sys.argv[1], sys.argv[2], sys.argv[3:]
    body = ["// Assisted port of SOLUM's verified Java UDS-value classes (tools/orrery/transpile_uds.py), then owned as C++.",
            "// Provenance of every constant/curve: the original Java class javadoc (kept below) and its contract JSON.",
            "// Parity: tools/orrery/run_uds_parity.sh (Java = oracle).",
            "#pragma once", '#include "SolumOrreryJavaMath.h"', '#include "SolumOrreryUdsTypes.h"', "#include <stdexcept>", "",
            "// Determinism: no FMA contraction inside Orrery value code, whatever the build flags (NDK/clang default is on).",
            "#pragma STDC FP_CONTRACT OFF",
            "namespace solum::orrery::uds {"]
    for c in classes: body.append(port(f"{java}/{c}.java", c))
    body.append("}  // namespace solum::orrery::uds")
    body.append("#pragma STDC FP_CONTRACT DEFAULT")
    open(outp, "w").write("\n".join(body) + "\n")
