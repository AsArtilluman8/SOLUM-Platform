#pragma once
// Java numeric semantics needed for bit-faithful ports of SOLUM's Java UDS code:
// Math.max/min propagate NaN and order -0.0 < +0.0; Math.pow/sin/... are double-only;
// (int) casts saturate and map NaN to 0; Math.toRadians uses Java's constant multiply.
// Also the UE FRichCurve subset (constant/linear/unweighted cubic, endpoint extrapolation).
#include <algorithm>
#include <cmath>
#include <cstdio>
#include <charconv>
#include <cstdint>
#include <cstring>
#include <random>
#include <initializer_list>
#include <limits>
#include <stdexcept>
#include <string>
#include <type_traits>
#include <vector>

#if defined(__FAST_MATH__)
#error "Orrery needs IEEE float semantics (NaN checks, deterministic results); do not build it with -ffast-math"
#endif

namespace solum::orrery::J {
constexpr double PI = 3.141592653589793;
template <class A, class B> inline auto max(A a, B b) {
    using T = std::common_type_t<A, B>;
    const T x = T(a), y = T(b);
    if constexpr (std::is_floating_point_v<T>) {
        if (x != x) return x;
        if (y != y) return y;
        if (x == 0 && y == 0) return std::signbit(x) ? y : x;
    }
    return x >= y ? x : y;
}
template <class A, class B> inline auto min(A a, B b) {
    using T = std::common_type_t<A, B>;
    const T x = T(a), y = T(b);
    if constexpr (std::is_floating_point_v<T>) {
        if (x != x) return x;
        if (y != y) return y;
        if (x == 0 && y == 0) return std::signbit(x) ? x : y;
    }
    return x <= y ? x : y;
}
inline float abs(float v) { return std::fabs(v); }
inline double abs(double v) { return std::fabs(v); }
inline int abs(int v) { return v < 0 ? -v : v; }
inline double pow(double a, double b) { return std::pow(a, b); }
inline double sqrt(double a) { return std::sqrt(a); }
inline double exp(double a) { return std::exp(a); }
inline double log(double a) { return std::log(a); }
inline double sin(double a) { return std::sin(a); }
inline double cos(double a) { return std::cos(a); }
inline double tan(double a) { return std::tan(a); }
inline double asin(double a) { return std::asin(a); }
inline double acos(double a) { return std::acos(a); }
inline double atan(double a) { return std::atan(a); }
inline double atan2(double a, double b) { return std::atan2(a, b); }
inline double floor(double a) { return std::floor(a); }
inline double ceil(double a) { return std::ceil(a); }
inline double toRadians(double d) { return d * 0.017453292519943295; }
inline double toDegrees(double r) { return r * 57.29577951308232; }
template <class T> inline bool isFinite(T v) { return std::isfinite(v); }
template <class T> inline bool isNaN(T v) { return std::isnan(v); }
// Java String.format(Locale.US, "%.Nf", x): NaN/Infinity spelled as Java, and HALF_UP rounding applied to the
// shortest round-trip decimal of the (double-promoted) value — not C's exact-binary rounding.
inline std::string formatFixed(double v, int places) {
    if (v != v) return "NaN";
    if (std::isinf(v)) return v > 0 ? "Infinity" : "-Infinity";
    char buf[64];
    auto r = std::to_chars(buf, buf + sizeof buf, v, std::chars_format::scientific);
    std::string sci(buf, r.ptr);
    const bool neg = sci[0] == '-';
    if (neg) sci.erase(0, 1);
    const size_t e = sci.find('e');
    std::string digits = sci.substr(0, e);
    digits.erase(std::remove(digits.begin(), digits.end(), '.'), digits.end());
    const int exp10 = std::stoi(sci.substr(e + 1));
    // value = 0.d1d2d3... * 10^(exp10+1)
    int point = exp10 + 1;
    std::string intPart, frac;
    if (point <= 0) { intPart = "0"; frac = std::string(size_t(-point), '0') + digits; }
    else if (size_t(point) >= digits.size()) { intPart = digits + std::string(point - digits.size(), '0'); }
    else { intPart = digits.substr(0, point); frac = digits.substr(point); }
    if (frac.size() < size_t(places) + 1) frac += std::string(places + 1 - frac.size(), '0');
    const bool up = frac[places] >= '5';
    std::string num = intPart + frac.substr(0, places);
    if (up) {
        int k = int(num.size()) - 1;
        while (k >= 0 && num[k] == '9') num[k--] = '0';
        if (k < 0) num.insert(num.begin(), '1'); else ++num[k];
    }
    std::string out = num.substr(0, num.size() - places);
    if (places > 0) out += "." + num.substr(num.size() - places);
    bool zero = out.find_first_not_of("0.") == std::string::npos;
    return (neg && !zero ? "-" : neg ? "-" : "") + out;
}
inline int d2i(double v) {
    if (v != v) return 0;
    if (v >= 2147483647.0) return std::numeric_limits<int>::max();
    if (v <= -2147483648.0) return std::numeric_limits<int>::min();
    return int(v);
}

// ---- java.util.Random (48-bit LCG, bit-exact), Float.toString, floatToIntBits, Math.floorMod
struct Random {
    int64_t seed;
    explicit Random(int64_t s) : seed((s ^ 0x5DEECE66DLL) & ((1LL << 48) - 1)) {}
    int next(int bits) {
        seed = (seed * 0x5DEECE66DLL + 0xBLL) & ((1LL << 48) - 1);
        return int(int64_t(uint64_t(seed) >> (48 - bits)));
    }
    int nextInt() { return next(32); }
    int nextInt(int bound) {
        if (bound <= 0) throw std::invalid_argument("bound must be positive");
        int r = next(31);
        const int m = bound - 1;
        if ((bound & m) == 0) return int((int64_t(bound) * int64_t(r)) >> 31);
        for (int u = r; u - (r = u % bound) + m < 0; u = next(31)) {}
        return r;
    }
    float nextFloat() { return float(next(24)) / float(1 << 24); }
    double nextDouble() { return double((int64_t(next(26)) << 27) + next(27)) * 0x1.0p-53; }
    bool nextBoolean() { return next(1) != 0; }
    int64_t nextLong() { return (int64_t(next(32)) << 32) + next(32); }
};
inline int floorMod(int a, int b) { const int m = a % b; return (m != 0 && ((m < 0) != (b < 0))) ? m + b : m; }
inline int32_t floatToIntBits(float f) {
    if (f != f) return 0x7fc00000;
    int32_t i; std::memcpy(&i, &f, 4); return i;
}
// Java Float.toString / Double.toString (JDK 19+ shortest round-trip digits, Java layout rules).
template <class T> inline std::string toStringJ(T v) {
    if (v != v) return "NaN";
    if (std::isinf(v)) return v > 0 ? "Infinity" : "-Infinity";
    if (v == 0) return std::signbit(v) ? "-0.0" : "0.0";
    char buf[64];
    auto r = std::to_chars(buf, buf + sizeof buf, v, std::chars_format::scientific);
    std::string sci(buf, r.ptr);
    const bool neg = sci[0] == '-';
    if (neg) sci.erase(0, 1);
    const size_t e = sci.find('e');
    std::string digits = sci.substr(0, e);
    digits.erase(std::remove(digits.begin(), digits.end(), '.'), digits.end());
    int exp10 = std::stoi(sci.substr(e + 1));
    if (digits.size() == 1) {  // Java: a 1-digit shortest is replaced by the closest 2-digit decimal
        auto r2 = std::to_chars(buf, buf + sizeof buf, std::fabs(v), std::chars_format::scientific, 1);
        std::string s2(buf, r2.ptr);
        const size_t e2 = s2.find('e');
        std::string d2 = s2.substr(0, e2);
        d2.erase(std::remove(d2.begin(), d2.end(), '.'), d2.end());
        exp10 = std::stoi(s2.substr(e2 + 1));
        digits = d2.back() == '0' ? d2.substr(0, 1) : d2;
    }
    std::string out;
    const double a = std::fabs(double(v));
    if (a >= 1e-3 && a < 1e7) {
        const int point = exp10 + 1;
        if (point <= 0) out = "0." + std::string(size_t(-point), '0') + digits;
        else if (size_t(point) >= digits.size()) out = digits + std::string(point - digits.size(), '0') + ".0";
        else out = digits.substr(0, point) + "." + digits.substr(point);
    } else {
        out = digits.substr(0, 1) + "." + (digits.size() > 1 ? digits.substr(1) : "0") + "E" + std::to_string(exp10);
    }
    return (neg ? "-" : "") + out;
}
inline std::string str(float v) { return toStringJ(v); }
inline std::string str(double v) { return toStringJ(v); }
inline std::string str(int v) { return std::to_string(v); }
inline std::string str(int64_t v) { return std::to_string(v); }
inline std::string str(bool v) { return v ? "true" : "false"; }
inline std::string str(const std::string& v) { return v; }
inline std::string str(const char* v) { return v; }
template <class A, class B> inline void arraycopy(const A& src, int srcPos, B& dst, int dstPos, int n) {
    if (n < 0 || srcPos < 0 || dstPos < 0 || size_t(srcPos + n) > src.size() || size_t(dstPos + n) > dst.size())
        throw std::out_of_range("arraycopy");
    for (int i = 0; i < n; ++i) dst[dstPos + i] = src[srcPos + i];
}
// Math.round(float) -> int, Math.round(double) -> long: ties toward +inf, NaN -> 0, saturating
inline int round(float x) {
    if (x != x) return 0;
    const double r = std::floor(double(x) + 0.5);  // exact for every float
    if (r >= 2147483647.0) return 2147483647;
    if (r <= -2147483648.0) return int(-2147483647 - 1);
    return int(r);
}
inline int64_t round(double x) {
    if (x != x) return 0;
    if (std::fabs(x) >= 4503599627370496.0) {
        if (x >= 9223372036854775807.0) return std::numeric_limits<int64_t>::max();
        if (x <= -9223372036854775808.0) return std::numeric_limits<int64_t>::min();
        return int64_t(x);
    }
    double r = std::floor(x);
    if (x - r >= 0.5) r += 1.0;
    return int64_t(r);
}
inline double uniformRandom(double lo, double hi) {
    static thread_local std::mt19937_64 g{std::random_device{}()};
    return std::uniform_real_distribution<double>(lo, hi)(g);
}
// java.util.List subset over std::vector
template <class T> struct List : std::vector<T> {
    using std::vector<T>::vector;
    const T& get(int i) const { return this->at(size_t(i)); }
    T& get(int i) { return this->at(size_t(i)); }
    void add(const T& v) { this->push_back(v); }
    bool isEmpty() const { return this->empty(); }
    int size() const { return int(std::vector<T>::size()); }
};
// java.lang.String subset (ASCII; the environment code only uses identifiers and labels)
inline std::string toUpperCase(std::string s) { for (auto& c : s) if (c >= 'a' && c <= 'z') c = char(c - 32); return s; }
inline std::string toLowerCase(std::string s) { for (auto& c : s) if (c >= 'A' && c <= 'Z') c = char(c + 32); return s; }
inline std::string replace(std::string s, char a, char b) { for (auto& c : s) if (c == a) c = b; return s; }
inline std::string trim(const std::string& s) {
    size_t b = 0, e = s.size();
    while (b < e && uint8_t(s[b]) <= 0x20) ++b;
    while (e > b && uint8_t(s[e - 1]) <= 0x20) --e;
    return s.substr(b, e - b);
}
// String.hashCode over UTF-16 code units (ASCII/BMP input decoded from UTF-8)
inline int32_t hashCode(const std::string& s) {
    uint32_t h = 0;
    for (size_t i = 0; i < s.size();) {
        uint32_t c = uint8_t(s[i]), n = 1;
        if (c >= 0xF0) { c &= 0x07; n = 4; } else if (c >= 0xE0) { c &= 0x0F; n = 3; } else if (c >= 0xC0) { c &= 0x1F; n = 2; }
        for (uint32_t k = 1; k < n && i + k < s.size(); ++k) c = (c << 6) | (uint8_t(s[i + k]) & 0x3F);
        i += n;
        if (c >= 0x10000) { c -= 0x10000; h = 31 * h + (0xD800 + (c >> 10)); h = 31 * h + (0xDC00 + (c & 0x3FF)); }
        else h = 31 * h + c;
    }
    return int32_t(h);
}
// Java long arithmetic wraps (two's complement); signed overflow is UB in C++, so go through uint64
inline int64_t wmul(int64_t a, int64_t b) { return int64_t(uint64_t(a) * uint64_t(b)); }
inline int64_t wadd(int64_t a, int64_t b) { return int64_t(uint64_t(a) + uint64_t(b)); }
inline double log1p(double x) { return std::log1p(x); }
// insertion-ordered map (Java LinkedHashMap semantics for put/get/iteration)
template <class K, class V> struct LinkedMap {
    std::vector<std::pair<K, V>> items;
    void put(const K& k, const V& v) { for (auto& it : items) if (it.first == k) { it.second = v; return; } items.emplace_back(k, v); }
    const V* get(const K& k) const { for (auto& it : items) if (it.first == k) return &it.second; return nullptr; }
    bool containsKey(const K& k) const { return get(k) != nullptr; }
    size_t size() const { return items.size(); }
    auto begin() const { return items.begin(); }
    auto end() const { return items.end(); }
};
}  // namespace solum::orrery::J

namespace solum::orrery::uds {
// UE FRichCurve, extracted-key subset (SolumUdsRichCurve / SolumCurveAssetV1.sample).
struct RichCurve {
    static constexpr int LINEAR = 0, CONSTANT = 1, CUBIC = 2;
    struct Key { double time, value, arriveTangent, leaveTangent; int interpolation; };
    std::vector<Key> keys;
    RichCurve(std::initializer_list<Key> k) : keys(k) {
        if (keys.empty()) throw std::invalid_argument("uds_curve_keys_missing");
        for (size_t i = 0; i < keys.size(); ++i) {
            const auto& x = keys[i];
            if (!std::isfinite(x.time) || !std::isfinite(x.value) || !std::isfinite(x.arriveTangent) || !std::isfinite(x.leaveTangent))
                throw std::invalid_argument("uds_curve_key_invalid_" + std::to_string(i));
            if (i > 0 && keys[i - 1].time >= x.time) throw std::invalid_argument("uds_curve_key_order_invalid_" + std::to_string(i));
            if (x.interpolation < 0 || x.interpolation > 2)
                throw std::invalid_argument("uds_curve_interpolation_unsupported_" + std::to_string(x.interpolation));
        }
    }
    float evaluate(double time) const {
        const double input = std::isfinite(time) ? time : keys.front().time;
        if (input <= keys.front().time) return float(keys.front().value);
        if (input >= keys.back().time) return float(keys.back().value);
        for (size_t i = 1; i < keys.size(); ++i) {
            const Key& next = keys[i];
            if (input >= next.time) continue;
            const Key& prev = keys[i - 1];
            const double duration = next.time - prev.time, alpha = (input - prev.time) / duration;
            if (prev.interpolation == CONSTANT) return float(prev.value);
            if (prev.interpolation == LINEAR) return float(prev.value + (next.value - prev.value) * alpha);
            const double a2 = alpha * alpha, a3 = a2 * alpha, t0 = prev.leaveTangent * duration, t1 = next.arriveTangent * duration;
            return float((2.0 * a3 - 3.0 * a2 + 1.0) * prev.value + (a3 - 2.0 * a2 + alpha) * t0 + (-2.0 * a3 + 3.0 * a2) * next.value +
                         (a3 - a2) * t1);
        }
        return float(keys.back().value);
    }
};
inline RichCurve curve(std::initializer_list<RichCurve::Key> k) { return RichCurve(k); }
inline RichCurve::Key key(double time, double value, double arrive, double leave, int interpolation) {
    return {time, value, arrive, leave, interpolation};
}
}  // namespace solum::orrery::uds
