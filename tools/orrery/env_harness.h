// Shared by the environment parity runner and the Orrery study: Java-format state dump, field assignment by
// name, and the package loader for the pkg.txt the Java oracle writes (tools/orrery/parity/ParityEnv.java).
#pragma once
#include "../../apps/engine/src/main/cpp/orrery/SolumOrreryEnvironmentVisit.h"
#include <cstdio>
#include <fstream>
#include <sstream>
#include <type_traits>
namespace solum::orrery::harness {
using namespace solum::orrery;
using namespace solum::orrery::env;
template <class T> concept Visitable = requires(T& t) { visitFields(t, [](const char*, auto&) {}); };
template <class T> struct IsSeq : std::false_type {};
template <class T> struct IsSeq<std::vector<T>> : std::true_type {};
template <class T> struct IsSeq<J::List<T>> : std::true_type {};
template <class T> struct IsMap : std::false_type {};
template <class K, class V> struct IsMap<J::LinkedMap<K, V>> : std::true_type {};

inline std::string esc(const std::string& s) {
    std::string o;
    for (char c : s) { if (c == '\\') o += "\\\\"; else if (c == '\n') o += "\\n"; else if (c == '\t') o += "\\t"; else o += c; }
    return o;
}
inline std::string hex32(uint32_t v) { char b[16]; std::snprintf(b, sizeof b, "%x", v); return b; }
inline std::string hex64(uint64_t v) { char b[24]; std::snprintf(b, sizeof b, "%llx", (unsigned long long)v); return b; }

template <class T> void dumpV(std::ostream& o, const std::string& path, T& v) {
    using U = std::remove_cv_t<T>;
    if constexpr (std::is_same_v<U, float>) o << path << "\tf" << hex32(uint32_t(J::floatToIntBits(v))) << '\n';
    else if constexpr (std::is_same_v<U, double>) { uint64_t b; double d = v; if (d != d) b = 0x7ff8000000000000ULL; else std::memcpy(&b, &d, 8); o << path << "\td" << hex64(b) << '\n'; }
    else if constexpr (std::is_same_v<U, bool>) o << path << "\tb" << (v ? 1 : 0) << '\n';
    else if constexpr (std::is_integral_v<U>) o << path << "\ti" << int64_t(v) << '\n';
    else if constexpr (std::is_same_v<U, std::string>) o << path << "\ts" << esc(v) << '\n';
    else if constexpr (std::is_enum_v<U>) o << path << "\te" << int(v) << '\n';
    else if constexpr (IsSeq<U>::value) { for (size_t i = 0; i < v.size(); ++i) dumpV(o, path + "[" + std::to_string(i) + "]", v[i]); o << path << "\tn" << v.size() << '\n'; }
    else if constexpr (IsMap<U>::value) { for (auto& it : v.items) dumpV(o, path + "{" + it.first + "}", it.second); o << path << "\tn" << v.size() << '\n'; }
    else if constexpr (Visitable<U>) visitFields(const_cast<U&>(v), [&](const char* n, auto& m) { dumpV(o, path.empty() ? std::string(n) : path + "." + n, m); });
    else static_assert(sizeof(U) == 0, "unhandled type");
}

using DDI = SolumDynamicDiffuseIrradiance;
inline void aux(std::ostream& o, SolumEnvironmentState& st) {
    std::vector<float> from = DDI::from(st);
    dumpV(o, "aux.from", from);
    int bands = DDI::bandsFor(from); dumpV(o, "aux.bands", bands);
    int64_t qf = DDI::quantizedFingerprint(from); dumpV(o, "aux.quantizedFingerprint", qf);
    DDI::DreamProfile prof = DDI::selectDreamProfile(st);
    int ord = prof.ordinal(); dumpV(o, "aux.profile", ord);
    std::vector<float> dream(DDI::DREAM_BANDS * DDI::DREAM_BANDS * 3);
    DDI::writeDreamRealityFrom(st, dream); dumpV(o, "aux.dream", dream);
    std::vector<float> par(DDI::DREAM_PARAMETER_COUNT);
    DDI::writeAppliedParameterVector(st, (st.frameRevision & 1) == 0, prof, par); dumpV(o, "aux.param", par);
    int64_t pfp = DDI::parameterFingerprint(par); dumpV(o, "aux.paramFingerprint", pfp);
    std::vector<float> sun(3); DDI::writeDreamSunColor(st.lighting.sunColor, prof, sun); dumpV(o, "aux.sun", sun);
    int h = SolumTimeSystem::clockHour(st.timeOfDay), m = SolumTimeSystem::clockMinute(st.timeOfDay);
    int clock = h * 100 + m; dumpV(o, "aux.clock", clock);
    float fc = SolumTimeSystem::fromClock(h + int(st.frameRevision % 7) - 3, m + int(st.frameRevision % 90) - 15); dumpV(o, "aux.fromClock", fc);
    float qi = SolumAnalyticSkyMaterial::qualityIndex(st.quality); dumpV(o, "aux.qualityIndex", qi);
}
inline float pf(const std::string& s) { uint32_t b = uint32_t(std::stoul(s.substr(1), nullptr, 16)); float f; std::memcpy(&f, &b, 4); return f; }
template <class T> void assignV(T& m, const std::string& v) {
    using U = std::remove_cv_t<T>;
    if constexpr (std::is_same_v<U, float>) m = pf(v);
    else if constexpr (std::is_same_v<U, bool>) m = v == "b1";
    else if constexpr (std::is_integral_v<U>) m = U(std::stoll(v.substr(1)));
    else if constexpr (std::is_same_v<U, std::string>) m = v.substr(1);
    else throw std::runtime_error("assign: unsupported type");
}
template <class S> bool assignField(S& s, const std::string& name, const std::string& v) {
    bool done = false;
    visitFields(s, [&](const char* n, auto& m) {
        using M = std::remove_cvref_t<decltype(m)>;
        if constexpr (std::is_arithmetic_v<M> || std::is_same_v<M, std::string>) if (!done && name == n) { assignV(m, v); done = true; }
    });
    return done;
}
inline std::vector<std::string> split(const std::string& l) { std::vector<std::string> p; std::stringstream ss(l); std::string x; while (std::getline(ss, x, '\t')) p.push_back(x); if (!l.empty() && l.back() == '\t') p.push_back(""); return p; }

inline SolumEnvironmentPackage loadPackage(const std::string& file) {
    SolumEnvironmentPackage pkg; std::ifstream in(file); std::string l; int mode = 0;
    SolumWeatherState w; SolumEnvironmentQuality q;
    auto flush = [&] { if (mode == 1) pkg.addPreset(w); if (mode == 2) pkg.addQuality(q); };
    while (std::getline(in, l)) {
        if (l == "PRESET") { flush(); mode = 1; w = SolumWeatherState(); continue; }
        if (l == "QUALITY") { flush(); mode = 2; q = SolumEnvironmentQuality(); continue; }
        auto p = split(l);
        if (p[0] == "VFX") { pkg.vfxContract.runtimeStatus = "VERIFIED_BY_JAVA_LOADER"; pkg.vfxContract.dispatchableParticleSystems.put(p[1], p[2] == "1"); continue; }
        const std::string name = p[0].substr(p[0].find('.') + 1);
        bool ok;
        if (p[0].rfind("pkg.", 0) == 0) {
            ok = true;
#define PF(f) if (name == #f) assignV(pkg.f, p[1]); else
            PF(schema) PF(schemaVersion) PF(packageId) PF(deterministicSeed) PF(initialTime) PF(dawn) PF(dusk) PF(previewDaySeconds)
            PF(sunIntensity) PF(sunDiskIntensity) PF(moonIntensity) PF(moonPhase) PF(moonScale) PF(starsIntensity) PF(lightningFrequency)
            PF(lightningSpawnPeriod) PF(lightningDurationMin) PF(lightningDurationMax) PF(lightningLightIntensity) PF(thunderDelayPerKm)
            PF(wetCoverageSeconds) PF(drySeconds) PF(puddleCoverage) PF(waterRoughness) ok = false;
#undef PF
        } else ok = mode == 1 ? assignField(w, name, p[1]) : assignField(q, name, p[1]);
        if (!ok) throw std::runtime_error("package field not mapped: " + p[0]);
    }
    flush();
    return pkg;
}

}  // namespace solum::orrery::harness
