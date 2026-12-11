#!/usr/bin/env python3
"""Assisted port of SOLUM's Java environment system (P63 controller, control state, weather/time/celestial
systems, state classes, package) to C++ — same structure and operation order, Java semantics via J:: helpers.
The output is then owned as C++; Java stays the parity oracle (tools/orrery/run_env_parity.sh).
Reviewed per-construct fix-ups live in MANUAL below, so a re-run reproduces the header exactly.
usage: transpile_env.py <java_root> <out.h> <order.json>"""
import json, os, re, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from transpile_uds import cast_int, match_paren, wrap_calls  # noqa: E402

P63 = "com/solum/engine/environment/p63/"
VFX = "com/solum/engine/vfx/"
# per-class reviewed text substitutions applied to the Java source before the generic rules
MANUAL = {
    "SolumCelestialControlState": [
        ("""        ThreadLocalRandom random = ThreadLocalRandom.current();
        double z = random.nextDouble(-1.0, 1.0);
        double azimuth = random.nextDouble(0.0, Math.PI * 2.0);""",
         """        // Java: ThreadLocalRandom (non-deterministic by design, so no parity is possible here)
        double z = J::uniformRandom(-1.0, 1.0);
        double azimuth = J::uniformRandom(0.0, Math.PI * 2.0);"""),
    ],
    "SolumWeatherState": [("out.set(this);", "out.set(*this);"),
        ("public SolumWeatherState copy() {", "public SolumWeatherState copy() const {"),
        ("public void set(SolumWeatherState other) {", "public void set(const SolumWeatherState other) {")],
    "SolumEnvironmentController": [
        ("""        SolumWeatherState initial = envPackage.findPreset("Partly_Cloudy");
        if (initial == null) throw new IllegalArgumentException("environment_presets_empty");""",
         """        const SolumWeatherState* initialP = envPackage.findPreset("Partly_Cloudy");
        if (initialP == nullptr) throw new IllegalArgumentException("environment_presets_empty");
        const SolumWeatherState& initial = *initialP;"""),
        ("""        SolumWeatherState target = envPackage.findPreset(id);
        if (target == null || !id.equals(target.id))""",
         """        const SolumWeatherState* targetP = envPackage.findPreset(id);
        if (targetP == nullptr || !id.equals(targetP->id))"""),
        ("throw new IllegalArgumentException(\"unknown_weather_preset_\" + id);",
         "throw new IllegalArgumentException(\"unknown_weather_preset_\" + id);\n        const SolumWeatherState& target = *targetP;"),
        ("float result = value % range;", "float result = std::fmod(value, range);"),
        ("public SolumEnvironmentState update(float deltaSeconds) {", "public SolumEnvironmentState& update(float deltaSeconds) {"),
        ("if (envPackage.findPreset(decision.presetId) == null) {", "if (envPackage.findPreset(decision.presetId) == nullptr) {"),
        ("""        com.solum.engine.vfx.SolumVfxContract.SystemDefinition definition =
            envPackage.getVfxContract().findParticleSystem(systemId);
        return definition != null && definition.isDispatchable()""",
         """        return envPackage.getVfxContract().isParticleSystemDispatchable(systemId)"""),
    ],
    "SolumAnalyticSkyMaterial": [
        ("return SolumCelestialControlState.finiteClamp(value, min, max, fallback);",
         "if (Float.isNaN(value) || Float.isInfinite(value)) return fallback;\n        return Math.max(min, Math.min(max, value));"),
    ],
}


def data_enums(src, deferred, outer):
    """Java enums whose constants carry constructor arguments -> struct with static const instances.
    The instance definitions must follow the outermost class, so they are returned in `deferred`."""
    pos = 0
    while True:
        m = re.compile(r'\benum (\w+)\s*\{').search(src, pos)
        if not m:
            return src
        b = src.index('{', m.start()); e = match_paren(src, b)
        body = src[b + 1:e]
        semi = body.find(';')
        if semi < 0 or '(' not in body[:semi]:
            pos = e
            continue
        consts = re.findall(r'(\w+)\(((?:[^()]|\([^()]*\))*)\)', body[:semi])
        name = m.group(1)
        rest = body[semi + 1:]
        rest = re.sub(r'\b' + name + r'\(([^)]*)\)\s*\{', lambda c: f"{name}(int ordinalArg_, {c.group(1)}) : ordinalValue(ordinalArg_) {{", rest, count=1)
        decl = "".join(f"\n    static const {name} {c[0]};" for c in consts)
        head = (f"struct {name} {{\n    int ordinalValue = 0;{decl}\n    {name}() = default;\n"
                f"    int ordinal() const {{ return ordinalValue; }}\n"
                f"    bool operator==(const {name}& o) const {{ return ordinalValue == o.ordinalValue; }}\n"
                f"    bool operator!=(const {name}& o) const {{ return ordinalValue != o.ordinalValue; }}\n")
        q = f"{outer}::{name}" if outer else name
        for i, (cn, args) in enumerate(consts):
            deferred.append(f"inline const {q} {q}::{cn}{{{i}, {' '.join(args.split())}}};")
        src = src[:m.start()] + head + rest + "};" + src[e + 1:]
        src = re.sub(r'\b' + name + r'\.(' + '|'.join(c[0] for c in consts) + r')\b', name + r'::\1', src)


def close_classes(src):
    """class/enum headers -> struct/enum class; add ';' after each class body."""
    out = src
    pos = 0
    while True:
        m = re.compile(r'\b(?:(?:public|private|protected|static|final|abstract)\s+)*(class|enum|interface)\s+(\w+)[^{;]*\{').search(out, pos)
        if not m:
            return out
        b = out.index('{', m.start())
        e = match_paren(out, b)
        kind, name = m.group(1), m.group(2)
        head = f"enum class {name} {{" if kind == "enum" else f"struct {name} {{"
        body = out[b + 1:e]
        if kind == "enum":
            body = re.sub(r'\s*;\s*$', '', body)
        if kind != "enum" and re.search(r'\b' + name + r'\(\s*[\w:]', body) and not re.search(r'\b' + name + r'\(\s*\)', body):
            body = f"\n    {name}() = default;" + body
        out = out[:m.start()] + head + body + "};" + out[e + 1:]
        pos = m.start() + len(head)


def signature_refs(src, classes):
    """Object parameters -> references (Java passes object references)."""
    obj = r'(?:const\s+)?(?:Solum\w+(?:::\w+)?|\w+Input|\w+Output|std::vector<[^>]+>|J::LinkedMap<[^>]+>)'
    def sig(m):
        params = m.group(2)
        params = re.sub(r'(?<![\w&:<])(' + obj + r')\s+(\w+)(?=\s*[,)]|\s*$)', r'\1& \2', params)
        return m.group(1) + params + ')'
    return re.sub(r'((?:static\s+)?[\w:<>,]+[&*]?\s+\w+\()([^()]*)\)(?=\s*(?:\{|const|throws))', sig, src)


def port(path, cls):
    src = open(path).read()
    for a, b in MANUAL.get(cls, []):
        assert a in src, (cls, a)
        src = src.replace(a, b)
    src = re.sub(r'^package .*?;\n|^import .*?;\n', '', src, flags=re.M)
    src = re.sub(r'"\s*\n?\s*\+\s*"', '" "', src)
    rep = [
        (r'\bprivate \w+\(\)\s*\{\s*\}', ''),
        (r'\b(?:public|private|protected) static final String (\w+)\s*=', r'static inline const std::string \1 ='),
        (r'\b(?:public|private|protected) static final float\[\]\[\] (\w+)\s*=', r'static inline const std::vector<std::vector<float>> \1 ='),
        (r'\b(?:public|private|protected) static final (float|double|int)\[\] (\w+)\s*=', r'static inline const std::vector<\1> \2 ='),
        (r'\b(?:public|private|protected) static final (float|double|int|long|boolean) (\w+)\s*=', r'static constexpr \1 \2 ='),
        (r'\bstatic final (float|double|int|long|boolean) (\w+)\s*=', r'static constexpr \1 \2 ='),
        (r'\bstatic final String (\w+)\s*=', r'static inline const std::string \1 ='),
        (r'\b(?:public|private|protected)\s+', ''),
        (r'\bstatic (float|double|int|long|boolean|String) (\w+)\s*(=|;)', r'static inline \1 \2 \3'),
        (r'\bfinal ', ''),
        (r'\bboolean\b', 'bool'), (r'\bString\b', 'std::string'), (r'\blong\b', 'int64_t'),
        (r'SolumUdsRichCurve\.Key', 'RichCurve::Key'), (r'\bSolumUdsRichCurve\b', 'RichCurve'),
        (r'\bSolumUds(\w+)\.(Inputs|Input)\b', r'\1Input'), (r'\bSolumUds(\w+)\.Output\b', r'\1Output'),
        (r'\b((?:Solum|Environment)\w+)\.(?=[A-Za-z_])', r'\1::'),
        (r'\bList<', 'J::List<'), (r'\bArrayList<', 'J::List<'),
        (r'\b(?:Map|LinkedHashMap|HashMap)<std::string,\s*', 'J::LinkedMap<std::string, '),
        (r'\bnew (?:std::vector|J::LinkedMap|J::List)<[^>]*>\(\)', '{}'), (r'\bnew (?:ArrayList|LinkedHashMap|HashMap)<>\(\)', '{}'),
        (r'Collections::unmodifiable(?:List|Map)\((\w+)\)|Collections\.unmodifiable(?:List|Map)\((\w+)\)', r'\1\2'),
        (r'\bnew (float|double|int)\[\]\s*\{', r'std::vector<\1>{'),
        (r'\bnew (float|double|int)\[([^\]]+)\]', r'std::vector<\1>(\2)'),
        (r'\b(float|double|int)\[\]\[\] (\w+)(?=\s*[,)])', r'auto&& \2'),
        (r'\b(float|double|int)\[\] (\w+)(?=\s*[,)])', r'auto&& \2'),
        (r'\b(float|double|int)\[\] (\w+)\s*(?=[=;{])', r'std::vector<\1> \2 '),
        (r'\bstatic (float|double|int)\[\] (\w+)\(', r'static std::vector<\1> \2('),
        (r'\bMath\.(\w+)\(', r'J::\1('), (r'\bMath\.PI\b', 'J::PI'),
        (r'\b(?:Float|Double)\.isFinite\(', 'J::isFinite('), (r'\b(?:Float|Double)\.isNaN\(', 'J::isNaN('),
        (r'\b(?:Float|Double)\.isInfinite\(', 'std::isinf('),
        (r'\bFloat\.floatToIntBits\(', 'J::floatToIntBits('), (r'\bFloat\.toString\(', 'J::str('), (r'\bString\.valueOf\(', 'J::str('),
        (r'\bFloat\.MAX_VALUE\b', 'std::numeric_limits<float>::max()'), (r'\bFloat\.MIN_VALUE\b', 'std::numeric_limits<float>::denorm_min()'),
        (r'\bFloat\.NaN\b', 'std::numeric_limits<float>::quiet_NaN()'), (r'\bDouble\.NaN\b', 'std::numeric_limits<double>::quiet_NaN()'),
        (r'\bFloat\.POSITIVE_INFINITY\b', 'std::numeric_limits<float>::infinity()'),
        (r'\bLong\.MIN_VALUE\b', 'std::numeric_limits<int64_t>::min()'), (r'\bLong\.MAX_VALUE\b', 'std::numeric_limits<int64_t>::max()'),
        (r'\bInteger\.MAX_VALUE\b', 'std::numeric_limits<int>::max()'),
        (r'\bSystem\.arraycopy\(', 'J::arraycopy('),
        (r'\bthrow new IllegalArgumentException\(', 'throw std::invalid_argument('),
        (r'\bthrow new IllegalStateException\(', 'throw std::logic_error('),
        (r'\bnew Random\(', 'J::Random('), (r'(?<![\w:])Random\b', 'J::Random'),
        (r'\bthis\.', 'this->'),
        (r'(\w|\))\.length\b(?!\()', r'\1.size()'),
        (r'(\d)[dD]\b', r'\1'),
        (r'\.clone\(\)', ''),
    ]
    for a, b in rep:
        src = re.sub(a, b, src)
    # float remainder: Java % on float -> fmod
    src = re.sub(r'(\((?:[^()]|\([^()]*\))*\)|[\w.]+) % (\d+\.\d+f)', r'std::fmod(\1, \2)', src)
    # local variable shadowing a method of the same name: qualify the call with the class
    src = re.sub(r'\b(float|int|bool|double) (\w+) = \2\(', lambda m: f"{m.group(1)} {m.group(2)} = {cls}::{m.group(2)}(", src)
    src = re.sub(r'(?<![\w"])(\d+(?:_\d+)+)', lambda m: m.group(1).replace('_', ''), src)
    src = re.sub(r'"([^"\\]*)"\.equals\(([^()]*(?:\([^()]*\))?[^()]*)\)', r'(\2 == "\1")', src)
    src = re.sub(r'\b([\w.:\[\]>-]+(?:\(\))?)\.equals\(((?:[^()]|\([^()]*\))*)\)', r'(\1 == \2)', src)
    src = re.sub(r'\b[\w.\[\]>-]+ == null\b', 'false', src)
    src = re.sub(r'\b[\w.\[\]>-]+ != null\b', 'true', src)
    # object members created with new X() -> value members
    src = re.sub(r'\b((?:Solum|Environment)\w*(?:::\w+)?|\w+Input|\w+Output) (\w+)\s*=\s*\n?\s*new \1\(\);', r'\1 \2{};', src)
    src = re.sub(r'\bnew ((?:Solum|Environment)\w*(?:::\w+)?|\w+Input|\w+Output)\(', r'\1(', src)
    # Java object locals bound to an existing object are aliases: keep them references in C++
    src = re.sub(r'(?<![\w:&*<])((?:Solum|Environment)\w*(?:::\w+)?) (\w+)(\s*)=(\s*)(?!new\b|nullptr\b)([A-Za-z_][\w.\[\]>-]*);', r'\1& \2\3=\4\5;', src)
    src = re.sub(r'(?<![\w.])null\b', 'nullptr', src)
    # getters that return a member object: Java hands out the reference, so must C++
    src = re.sub(r'\b((?:Solum|Environment)\w*) (get\w+)\(\)\s*\{\s*return (\w+);\s*\}', r'\1& \2() { return \3; }', src)
    # Java string concatenation: make the left literal a std::string so `"a" + 3` never becomes pointer arithmetic
    src = re.sub(r'(?<![\w)\]"])("(?:[^"\\]|\\.)*")(?=\s*\+)', r'std::string(\1)', src)
    src = re.sub(r'(\w+)\s*>>>\s*(\d+)', r'int(uint32_t(\1) >> \2)', src)
    src = re.sub(r'([\w.]+(?:\(\))?)\.toUpperCase\(\)', r'J::toUpperCase(\1)', src)
    src = re.sub(r'([\w.]+(?:\(\))?)\.toLowerCase\(\)', r'J::toLowerCase(\1)', src)
    src = re.sub(r'(J::\w+\([^()]*\)|[\w.]+)\.replace\(', r'J::replace(\1, ', src)
    src = re.sub(r'([\w.]+(?:\(\))?)\.trim\(\)', r'J::trim(\1)', src)
    src = re.sub(r'([\w.]+(?:\(\))?)\.hashCode\(\)', r'J::hashCode(\1)', src)
    src = re.sub(r'\.isEmpty\(\)', '.empty()', src)
    # Java zero-initialises every field; C++ must too (locals are definitely-assigned in Java, so {} is harmless)
    src = re.sub(r'(?m)^(\s*(?:static inline )?(?:float|int|bool|double|int64_t)) (\w+(?:\s*,\s*\w+)*);',
                 lambda m: m.group(1) + ' ' + ', '.join(n.strip() + '{}' for n in m.group(2).split(',')) + ';', src)
    # wrapping long arithmetic in the fingerprint hashes (Java semantics, no C++ UB)
    src = re.sub(r'return seed \* 31L \+ (.*);', r'return J::wadd(J::wmul(seed, 31L), int64_t(\1));', src)
    src = re.sub(r'\b(\w+) \*= (0x[0-9a-fA-F]+L);', r'\1 = J::wmul(\1, \2);', src)
    src = re.sub(r'int64_t hash = (0x[0-9a-fA-F]+)L;', r'int64_t hash = int64_t(\1ULL);', src)
    src = cast_int(src)
    deferred = []
    src = data_enums(src, deferred, cls)
    src = close_classes(src)
    if deferred:
        src += "\n" + "\n".join(deferred) + "\n"
    src = signature_refs(src, None)
    return src


def main():
    java, outp, order_path = sys.argv[1], sys.argv[2], sys.argv[3]
    order = json.load(open(order_path))["order"]
    # the only Java cycle (finiteClamp) is broken in MANUAL; the material constants must precede their users
    order.remove("SolumAnalyticSkyMaterial")
    order.insert(order.index("SolumCelestialControlState"), "SolumAnalyticSkyMaterial")
    body = ["// Assisted port of SOLUM's Java environment system (tools/orrery/transpile_env.py), then owned as C++.",
            "// Parity: tools/orrery/run_env_parity.sh (the Java controller is the oracle).",
            "#pragma once", '#include "SolumOrreryUdsValues.h"', "#include <ctime>", "#include <stdexcept>", "#include <string>", "#include <vector>", "",
            "#pragma STDC FP_CONTRACT OFF", "namespace solum::orrery::env {", "using namespace solum::orrery::uds;",
            "// Java string concatenation with primitives (Float.toString etc.)",
            "inline std::string operator+(const std::string& a, float b) { return a + J::str(b); }",
            "inline std::string operator+(const std::string& a, double b) { return a + J::str(b); }",
            "inline std::string operator+(const std::string& a, int b) { return a + std::to_string(b); }",
            "inline std::string operator+(const std::string& a, int64_t b) { return a + std::to_string(b); }",
            "inline std::string operator+(const std::string& a, bool b) { return a + (b ? \"true\" : \"false\"); }",
            "inline std::string operator+(float a, const std::string& b) { return J::str(a) + b; }",
            "inline std::string operator+(int a, const std::string& b) { return std::to_string(a) + b; }"]
    for c in order:
        path = f"{java}/{P63}{c}.java"
        if not os.path.exists(path):
            path = f"{java}/{VFX}{c}.java"
        body.append(f"// ---- {c}")
        hand = os.path.join(os.path.dirname(os.path.abspath(__file__)), "env_hand", c + ".inc")
        body.append(open(hand).read() if os.path.exists(hand) else port(path, c))
    body += ["}  // namespace solum::orrery::env", "#pragma STDC FP_CONTRACT DEFAULT"]
    open(outp, "w").write("\n".join(body) + "\n")


if __name__ == "__main__":
    main()
