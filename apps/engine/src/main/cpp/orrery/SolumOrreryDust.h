// Orrery sand/dust: airborne dust layer, visibility, sunlight dimming and reddening, wind-blown wisps, saltating sand,
// dust settling on surfaces. UDS Sand_Dust_Calm / Sand_Dust_Storm carry the same dust amount and differ in wind; here the
// wind decides how much dust is aloft, as in nature.
//
// Physics used:
//  * dust emission grows ~ u^3 above a threshold wind (Gillette 1978; Shao 2008, "Physics and Modelling of Wind Erosion"):
//    visibility V = Vhaze * (U / Ut)^-3 above Ut (src scaling; Vhaze, Ut lab);
//  * Koschmieder: extinction sigma = 3.912 / V (src);
//  * exponential dust layer with scale height Hs (lab, storms 0.5-2 km);
//  * single-scattering albedo of mineral dust ~0.9 at 550 nm, lower in the blue (iron oxides) -> orange light (trend src,
//    exact RGB lab); forward phase g ~0.7 (lab within reported 0.6-0.75);
//  * multiple scattering of an optically thick layer approximated by a diffuse source term (lab).
// Units: metres, seconds; radiometric quantities in the caller's units.
#pragma once
#include <algorithm>
#include <cmath>
#include <cstdint>

namespace solum::orrery::dust {

struct V { float x, y, z; };
inline V operator+(V a, V b) { return {a.x + b.x, a.y + b.y, a.z + b.z}; }
inline V operator*(V a, float s) { return {a.x * s, a.y * s, a.z * s}; }
inline V operator*(V a, V b) { return {a.x * b.x, a.y * b.y, a.z * b.z}; }

struct DustSettings {
    float hazeVisibilityM = 4000.0f;   // dust haze that stays aloft in light wind (lab)
    float thresholdWindMs = 6.0f;      // emission threshold at 10 m (lab; 5-8 m/s typical for loose sand)
    float minVisibilityM = 80.0f;
    float scaleHeightM = 900.0f;
    V ssa{0.95f, 0.88f, 0.74f};        // single-scattering albedo RGB (lab, mineral dust trend)
    V extRatio{1.0f, 1.03f, 1.08f};    // extinction slightly higher in the blue (lab, coarse dust ~grey)
    float g = 0.7f;
    V sandAlbedo{0.56f, 0.45f, 0.31f};
};

struct DustState {
    float amount = 0;          // UDS dust 0..1
    float windMs = 0;
    float visibilityM = 1e9f;
    float sigma0 = 0;          // extinction at the ground (1/m, green)
    float saltation = 0;       // 0..1 sand grains hopping near the ground (wind above threshold)
    DustSettings s;
};

inline DustState makeDust(float udsDust, float windMs, const DustSettings& s = {}) {
    DustState d; d.s = s; d.amount = std::clamp(udsDust, 0.0f, 1.0f); d.windMs = windMs;
    if (d.amount <= 0) return d;
    const float ratio = std::max(1.0f, windMs / s.thresholdWindMs);
    d.visibilityM = std::max(s.minVisibilityM, s.hazeVisibilityM / (ratio * ratio * ratio) / d.amount);
    d.sigma0 = 3.912f / d.visibilityM;
    d.saltation = std::clamp((windMs - s.thresholdWindMs) / s.thresholdWindMs, 0.0f, 1.0f) * d.amount;
    return d;
}

// extinction RGB at height h (m)
// plus the saltation layer: sand driven along the ground in a sheet ~0.5 m deep (lab density)
inline V sigmaAt(const DustState& d, float h) { return d.s.extRatio * (d.sigma0 * std::exp(-std::max(0.0f, h) / d.s.scaleHeightM)); }
inline float saltationSigma(const DustState& d, float h) { return d.saltation * 0.12f * std::exp(-std::max(0.0f, h) / 0.45f); }
// sand streamers: narrow ribbons racing along the ground (sand moves at ~0.6 of the wind speed, lab)
inline float streamers(V p, float t, V windDir, float windMs);
// optical depth of the column above h toward direction elevation sin mu (plane-parallel)
inline V columnDepth(const DustState& d, float h, float mu) {
    const float tau = d.sigma0 * d.s.scaleHeightM * std::exp(-std::max(0.0f, h) / d.s.scaleHeightM) / std::max(0.05f, mu);
    return d.s.extRatio * tau;
}
inline V transmittance(V tau) { return {std::exp(-tau.x), std::exp(-tau.y), std::exp(-tau.z)}; }
inline float hg(float g, float c) { return (1 - g * g) / (4 * 3.14159265f * std::pow(1 + g * g - 2 * g * c, 1.5f)); }

// value noise for wisps
inline float dhash(int a, int b, int c) {
    uint32_t h = uint32_t(a) * 0x8da6b343u ^ uint32_t(b) * 0xd8163841u ^ uint32_t(c) * 0xcb1ab31fu;
    h ^= h >> 15; h *= 0x2c1b3c6du; h ^= h >> 12; h *= 0x297a2d39u; h ^= h >> 15; return float(h & 0xFFFFFF) / float(0x1000000);
}
inline float vnoise3(float x, float y, float z) {
    const int ix = int(std::floor(x)), iy = int(std::floor(y)), iz = int(std::floor(z));
    const float fx = x - ix, fy = y - iy, fz = z - iz;
    const float ux = fx * fx * (3 - 2 * fx), uy = fy * fy * (3 - 2 * fy), uz = fz * fz * (3 - 2 * fz);
    float r = 0;
    for (int k = 0; k < 2; ++k) for (int j = 0; j < 2; ++j) for (int i = 0; i < 2; ++i)
        r += dhash(ix + i, iy + j, iz + k) * (i ? ux : 1 - ux) * (j ? uy : 1 - uy) * (k ? uz : 1 - uz);
    return r;
}
// wind-advected wisps: density multiplier around 1 (mean preserved), streaks stretched along the wind
inline float wisps(V p, float t, V windDir, float windMs) {
    const V q = p + windDir * (-windMs * t);
    // stretch along the wind: coordinates in the wind frame
    const float along = q.x * windDir.x + q.z * windDir.z, across = -q.x * windDir.z + q.z * windDir.x;
    const float n = 0.55f * vnoise3(along * 0.012f, q.y * 0.08f, across * 0.04f) + 0.3f * vnoise3(along * 0.035f, q.y * 0.2f, across * 0.11f) +
                    0.15f * vnoise3(along * 0.1f, q.y * 0.5f, across * 0.3f);
    return std::clamp(0.25f + 1.5f * (n - 0.5f) * 2.0f + 0.75f, 0.1f, 2.2f);
}

inline float streamers(V p, float t, V windDir, float windMs) {
    const V q = p + windDir * (-0.6f * windMs * t);
    const float along = q.x * windDir.x + q.z * windDir.z, across = -q.x * windDir.z + q.z * windDir.x;
    const float n = 0.7f * vnoise3(along * 0.12f, p.y * 1.5f, across * 0.9f) + 0.3f * vnoise3(along * 0.4f, p.y * 3.0f, across * 2.5f);
    return std::clamp((n - 0.42f) * 5.0f, 0.0f, 2.5f);
}

struct Lighting { V sunDir; V esun; V ambient; };   // esun: sun irradiance above the dust layer; ambient: sky radiance mean

// diffuse light inside the layer at height h: direct sun after the column above + multiply scattered skylight/sunlight
inline V sunAt(const DustState& d, const Lighting& L, float h) { return L.esun * transmittance(columnDepth(d, h, L.sunDir.y)); }
inline V diffuseAt(const DustState& d, const Lighting& L, float h) {
    // the sun light removed from the direct beam above h, scattered (ssa) and spread downward ~half (lab), as radiance
    const V Tdir = transmittance(columnDepth(d, h, L.sunDir.y));
    const V lost{1 - Tdir.x, 1 - Tdir.y, 1 - Tdir.z};
    const V Tamb = transmittance(columnDepth(d, h, 0.5f));
    // light that scattered k times carries ssa^k: a thick layer deepens the colour (k ~ 1 + tau/2, lab)
    const float tau = d.sigma0 * d.s.scaleHeightM * std::exp(-std::max(0.0f, h) / d.s.scaleHeightM);
    const float k = 1.0f + std::min(6.0f, tau) * 0.5f;
    const V ms{std::pow(d.s.ssa.x, k), std::pow(d.s.ssa.y, k), std::pow(d.s.ssa.z, k)};
    return L.esun * (lost * ms * (std::max(0.0f, L.sunDir.y) * 0.5f / 3.14159265f)) + L.ambient * Tamb;
}

// march the view ray from the camera (position c, direction dir) to distance dist; background radiance bg is
// attenuated and the dust in-scatter added. nearM: range with wisps (beyond it the layer is smooth)
inline V applyAlongRay(const DustState& d, const Lighting& L, V c, V dir, float dist, V bg, float t, V windDir, float nearM = 400.0f, int steps = 40) {
    if (d.sigma0 <= 0) return bg;
    dist = std::min(dist, 20000.0f);
    V T{1, 1, 1}, acc{0, 0, 0};
    const float cosT = dir.x * L.sunDir.x + dir.y * L.sunDir.y + dir.z * L.sunDir.z;
    const float ph = hg(d.s.g, cosT);
    float prev = 0;
    for (int i = 0; i < steps; ++i) {
        const float f = (i + 1.0f) / steps, tt = dist * f * f, dt = tt - prev; prev = tt;
        const V p = c + dir * (tt - 0.5f * dt);
        V sg = sigmaAt(d, p.y);
        if (tt < nearM) sg = sg * wisps(p, t, windDir, d.windMs);
        if (d.saltation > 0 && p.y < 2.5f) sg = sg + d.s.extRatio * (saltationSigma(d, p.y) * (tt < nearM ? streamers(p, t, windDir, d.windMs) : 1.0f));
        const V Es = sunAt(d, L, p.y), Ed = diffuseAt(d, L, p.y);
        const V J = d.s.ssa * (Es * ph + Ed * 0.5f);   // diffuse term: isotropic share of the in-layer radiance (lab)
        const V tau = sg * dt, Ts = transmittance(tau);
        acc = acc + J * T * V{1 - Ts.x, 1 - Ts.y, 1 - Ts.z};
        T = T * Ts;
    }
    return bg * T + acc;
}

}  // namespace solum::orrery::dust
