// C++ side of the Orrery/UDS parity bench: reads Java oracle cases (ParityUds CASES), runs the C++ port with
// the same inputs and compares every output field. Floats: NaN==NaN, else |a-b| <= 1e-5*max(1,|a|,|b|).
#include "../../apps/engine/src/main/cpp/orrery/SolumOrreryUdsValues.h"
#include <cstdio>
#include <cstdlib>
#include <fstream>
#include <iostream>
#include <map>
#include <sstream>
using namespace solum::orrery::uds;

static std::vector<std::string> tokens(const std::string& s) {
    std::vector<std::string> r; std::string cur; bool q = false;
    for (char c : s) {
        if (c == '"') { q = !q; cur += c; continue; }
        if (c == ' ' && !q) { if (!cur.empty()) r.push_back(cur); cur.clear(); continue; }
        cur += c;
    }
    if (!cur.empty()) r.push_back(cur);
    return r;
}
static double num(const std::string& t) {
    if (t == "NaN") return std::numeric_limits<double>::quiet_NaN();
    if (t == "Infinity") return std::numeric_limits<double>::infinity();
    if (t == "-Infinity") return -std::numeric_limits<double>::infinity();
    return std::strtod(t.c_str(), nullptr);
}
struct Reader {
    std::vector<std::string> t; size_t i = 0;
    const std::string& next() { if (i >= t.size()) throw std::runtime_error("short line"); return t[i++]; }
    void operator()(const char*, float& v) { v = float(num(next())); }
    void operator()(const char*, double& v) { v = num(next()); }
    void operator()(const char*, int& v) { v = std::atoi(next().c_str()); }
    void operator()(const char*, bool& v) { v = next() == "1"; }
    void operator()(const char*, std::string& v) { v = next(); if (v.size() >= 2 && v.front() == '"') v = v.substr(1, v.size() - 2); }
    template <class T> void operator()(const char*, std::vector<T>& v) {
        std::string s = next(); s = s.substr(1, s.size() - 2); v.clear();
        std::stringstream ss(s); std::string x;
        while (std::getline(ss, x, ',')) v.push_back(T(num(x)));
    }
};
struct Stats { long cases = 0, fields = 0, exact = 0, bad = 0, excMismatch = 0; double worst = 0; std::string worstField; };
struct Comparer {
    Reader expected; Stats& st; std::string cls; std::string firstBad;
    bool close(double a, double b, const char* f) {
        ++st.fields;
        if (std::isnan(a) && std::isnan(b)) { ++st.exact; return true; }
        if (a == b) { ++st.exact; return true; }
        const double d = std::abs(a - b) / std::max({1.0, std::abs(a), std::abs(b)});
        if (d > st.worst) { st.worst = d; st.worstField = cls + "." + f; }
        return d <= 1e-5;
    }
    void report(bool ok, const char* f, const std::string& got, const std::string& want) {
        if (!ok) { ++st.bad; if (firstBad.empty()) firstBad = std::string(f) + " got " + got + " want " + want; }
    }
    void operator()(const char* f, const float& v) { float w; expected(f, w); report(close(v, w, f), f, std::to_string(v), std::to_string(w)); }
    void operator()(const char* f, const double& v) { double w; expected(f, w); report(close(v, w, f), f, std::to_string(v), std::to_string(w)); }
    void operator()(const char* f, const int& v) { int w; expected(f, w); ++st.fields; st.exact += v == w; report(v == w, f, std::to_string(v), std::to_string(w)); }
    void operator()(const char* f, const bool& v) { bool w; expected(f, w); ++st.fields; st.exact += v == w; report(v == w, f, std::to_string(v), std::to_string(w)); }
    void operator()(const char* f, const std::string& v) {
        std::string w; expected(f, w); ++st.fields; const std::string& g = v;
        st.exact += g == w; report(g == w, f, g, w);
    }
    template <class T> void operator()(const char* f, const std::vector<T>& v) {
        std::vector<T> w; expected(f, w);
        if (w.size() != v.size()) { report(false, f, "size", "size"); return; }
        for (size_t k = 0; k < v.size(); ++k) report(close(v[k], w[k], f), f, std::to_string(v[k]), std::to_string(w[k]));
    }
};

template <class Cls, class In, class Out, class VI, class VO>
static void runCase(const std::string& cls, const std::vector<std::string>& in, const std::vector<std::string>& res, Stats& st,
                    VI visitIn, VO visitOut, int& printed) {
    Reader r{in, 2}; In input; visitIn(input, r);
    Out out; std::string exc; bool threw = false;
    try { Cls::evaluate(input, out); } catch (const std::exception& e) { threw = true; exc = e.what(); }
    ++st.cases;
    const bool javaThrew = res[0] == "EXC";
    if (threw || javaThrew) {
        const bool same = threw && javaThrew && res.size() > 1 && res[1] == exc;
        if (!same) { ++st.excMismatch; if (printed++ < 5) std::printf("  EXC mismatch %s: c++ %s / java %s\n", cls.c_str(), threw ? exc.c_str() : "-", javaThrew ? res[1].c_str() : "-"); }
        return;
    }
    Comparer c{Reader{res, 1}, st, cls, {}};
    visitOut(static_cast<const Out&>(out), c);
    if (!c.firstBad.empty() && printed++ < 5) std::printf("  MISMATCH %s: %s\n", cls.c_str(), c.firstBad.c_str());
}

#define UDS(C, S, I, O) {#C, [](auto& in, auto& res, Stats& st, int& p) { runCase<C, S##I, S##O>(#C, in, res, st, \
    [](auto& s, auto& f) { visit##S##I(s, f); }, [](auto& s, auto& f) { visit##S##O(s, f); }, p); }}
int main(int argc, char** argv) {
    using Fn = void (*)(const std::vector<std::string>&, const std::vector<std::string>&, Stats&, int&);
    std::map<std::string, Fn> table = {
        UDS(SolumUdsSunTrajectory, SunTrajectory, Input, Output), UDS(SolumUdsMoonTrajectory, MoonTrajectory, Input, Output),
        UDS(SolumUdsSunValues, SunValues, Input, Output), UDS(SolumUdsMoonValues, MoonValues, Input, Output),
        UDS(SolumUdsStarValues, StarValues, Input, Output), UDS(SolumUdsAuroraValues, AuroraValues, Input, Output),
        UDS(SolumUdsAtmosphereValues, AtmosphereValues, Input, Output), UDS(SolumUdsCloudValues, CloudValues, Input, Output),
        UDS(SolumUdsCloudCoverageValues, CloudCoverageValues, Input, Output), UDS(SolumUdsCloudLayerValues, CloudLayerValues, Input, Output),
        UDS(SolumUdsCloudOpticalValues, CloudOpticalValues, Input, Output), UDS(SolumUdsCloudRadianceValues, CloudRadianceValues, Input, Output),
        UDS(SolumUdsCloudTransportValues, CloudTransportValues, Input, Output),
        UDS(SolumUdsCloudViewSamplingValues, CloudViewSamplingValues, Input, Output),
        UDS(SolumUdsCloudFogLightingValues, CloudFogLightingValues, Input, Output),
        UDS(SolumUdsCloudEmissiveColors, CloudEmissiveColors, Input, Output),
    };
    int fails = 0;
    for (int a = 1; a < argc; ++a) {
        std::ifstream f(argv[a]); std::string line; Stats st; std::string cls; int printed = 0;
        while (std::getline(f, line)) {
            const auto bar = line.find(" | ");
            auto in = tokens(line.substr(0, bar)); auto res = tokens(line.substr(bar + 3));
            cls = in[1];
            auto it = table.find(cls);
            if (it == table.end()) { std::printf("no C++ port registered for %s\n", cls.c_str()); return 2; }
            it->second(in, res, st, printed);
        }
        const bool ok = st.cases > 0 && st.bad == 0 && st.excMismatch == 0;
        fails += !ok;
        std::printf("%s %-34s cases %5ld  fields %7ld  exact %6.2f%%  worst rel %.1e (%s)\n", ok ? "PASS" : "FAIL", cls.c_str(), st.cases,
                    st.fields, 100.0 * st.exact / std::max(1L, st.fields), st.worst, st.worstField.c_str());
    }
    std::printf("%s (%d classes failing)\n", fails ? "FAIL" : "PASS", fails);
    return fails ? 1 : 0;
}
