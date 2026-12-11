// Orrery precipitation: physical rain and snow fields, impacts (splashes), puddle ripples and wet/snowy surfaces.
//
// Physical basis (public literature):
//   drop sizes      Marshall & Palmer 1948: N(D) = N0 exp(-L D), N0 = 8000 m^-3 mm^-1, L = 4.1 R^-0.21 mm^-1
//   fall speed      Atlas, Srivastava & Sekhon 1973: v(D) = 9.65 - 10.3 exp(-0.6 D) m/s (D in mm)
//   rain visibility empirical V ~ 10 R^-0.66 km  -> extinction 3.912 / V (labelled approximation)
//   wet surfaces    Lagarde 2012 ("Water drop 2a/2b"): porous darkening, smoothness, puddle water layer, ripples
//   snow            flakes 2-10 mm, fall 0.5-1.5 m/s, sway; accumulation on up-facing surfaces
// The fields are deterministic functions of (cell, time): no simulation state, no history, identical on CPU and GPU,
// any frame can be evaluated independently (the camera can cut, rewind or jump).
//
// Units: metres, seconds, mm for drop diameter, mm/h for rain rate.
#pragma once
#include <algorithm>
#include <cmath>
#include <cstdint>

namespace solum::orrery::precip {

struct P3 { float x = 0, y = 0, z = 0; };

inline uint32_t hashU(uint32_t a, uint32_t b, uint32_t c) {
    uint32_t h = a * 0x9E3779B1u ^ (b + 0x7F4A7C15u) * 0x85EBCA77u ^ (c + 0x165667B1u) * 0xC2B2AE3Du;
    h ^= h >> 16; h *= 0x7feb352du; h ^= h >> 15; h *= 0x846ca68bu; h ^= h >> 16;
    return h;
}
inline float u01(uint32_t h) { return float(h & 0xFFFFFFu) / float(0x1000000); }
inline float wrapCell(float v, float c) { const float m = std::fmod(v, c); return m < 0 ? m + c : m; }

// UDS weather values are normalised 0..1. Orrery maps them to physical rates (design table, labelled):
// rain 0.3 -> 2 mm/h (light), 0.7 -> 12.5 mm/h (moderate-heavy), 1.0 -> 50 mm/h (thunderstorm downpour);
// wind 1.0 -> 15 m/s; snow 1.0 -> 5 mm/h water equivalent (blizzard).
inline float rainRateFromUds(float rain) { return rain > 0.01f ? 0.5f * std::exp(4.6f * rain) : 0.0f; }
inline float windFromUds(float w) { return 15.0f * w; }
inline float snowRateFromUds(float s) { return s > 0.01f ? 5.0f * s : 0.0f; }

inline float mpLambda(float R) { return 4.1f * std::pow(std::max(R, 0.01f), -0.21f); }
constexpr float kMpN0 = 8000.0f;
inline float terminalVelocity(float Dmm) { return std::max(0.1f, 9.65f - 10.3f * std::exp(-0.6f * Dmm)); }
// drops per m^3 with diameter >= Dmin
inline float dropDensity(float R, float Dmin) { const float L = mpLambda(R); return kMpN0 / L * std::exp(-L * Dmin); }
inline float sampleDiameter(float R, float Dmin, float u) { return Dmin - std::log(std::max(1e-6f, 1.0f - u)) / mpLambda(R); }
inline float rainExtinctionPerM(float R) {
    if (R <= 0) return 0.0f;
    const float visKm = 10.0f * std::pow(R, -0.66f);
    return 3.912f / (visKm * 1000.0f);
}

struct FieldSettings {
    float cellM = 1.0f;          // horizontal cell size
    float columnM = 12.0f;       // vertical repeat of the field around the camera (visible height near the camera)
    float minDiameterMm = 0.9f;  // rendered drops; smaller ones go into the haze term
    int maxPerCell = 20000;
};

// Calls fn(position, velocity, diameterMm) for every rain drop in the cells within `radius` of the camera.
template <class Fn>
inline void forEachDrop(P3 cam, float radius, float time, float R, P3 wind, const FieldSettings& s, Fn&& fn) {
    if (R <= 0) return;
    const float perCell = dropDensity(R, s.minDiameterMm) * s.cellM * s.cellM * s.columnM;
    const int ci0 = int(std::floor((cam.x - radius) / s.cellM)), ci1 = int(std::floor((cam.x + radius) / s.cellM));
    const int ck0 = int(std::floor((cam.z - radius) / s.cellM)), ck1 = int(std::floor((cam.z + radius) / s.cellM));
    const float top = cam.y + s.columnM * 0.5f;
    for (int ck = ck0; ck <= ck1; ++ck) for (int ci = ci0; ci <= ci1; ++ci) {
        const uint32_t cs = hashU(uint32_t(ci), uint32_t(ck), 0xA1u);
        int n = int(perCell); if (u01(cs) < perCell - float(n)) ++n;
        n = std::min(n, s.maxPerCell);
        for (int k = 0; k < n; ++k) {
            const uint32_t h = hashU(cs, uint32_t(k), 0x51u);
            const float D = sampleDiameter(R, s.minDiameterMm, u01(h));
            const float v = terminalVelocity(D);
            const float fall = std::fmod(u01(hashU(h, 1, 2)) * s.columnM + v * time, s.columnM);
            P3 p;
            p.y = top - fall;
            // drift with the wind over the fall from the top of the column: drops stream along the slanted path
            const float tFall = fall / v;
            // wind drift wrapped inside the cell: the field stays uniform around the camera at any wind speed
            // (a drop leaving its cell re-enters on the opposite side; statistically invisible)
            p.x = ci * s.cellM + wrapCell(u01(hashU(h, 3, 4)) * s.cellM + wind.x * tFall, s.cellM);
            p.z = ck * s.cellM + wrapCell(u01(hashU(h, 5, 6)) * s.cellM + wind.z * tFall, s.cellM);
            fn(p, P3{wind.x, -v, wind.z}, D);
        }
    }
}

// snow flakes: diameter 2..10 mm (exponential), fall 0.6..1.4 m/s, horizontal sway 0.1-0.4 m at 0.5-1.5 Hz
inline float snowDensity(float S) { return 100.0f * S; }   // aggregate flakes (>= 2 mm) per m^3 per mm/h water equivalent (labelled; moderate snow ~300 /m^3)
template <class Fn>
inline void forEachFlake(P3 cam, float radius, float time, float S, P3 wind, const FieldSettings& s, Fn&& fn) {
    if (S <= 0) return;
    const float perCell = snowDensity(S) * s.cellM * s.cellM * s.columnM;
    const int ci0 = int(std::floor((cam.x - radius) / s.cellM)), ci1 = int(std::floor((cam.x + radius) / s.cellM));
    const int ck0 = int(std::floor((cam.z - radius) / s.cellM)), ck1 = int(std::floor((cam.z + radius) / s.cellM));
    const float top = cam.y + s.columnM * 0.5f;
    for (int ck = ck0; ck <= ck1; ++ck) for (int ci = ci0; ci <= ci1; ++ci) {
        const uint32_t cs = hashU(uint32_t(ci), uint32_t(ck), 0x5Bu);
        int n = int(perCell); if (u01(cs) < perCell - float(n)) ++n;
        n = std::min(n, s.maxPerCell);
        for (int k = 0; k < n; ++k) {
            const uint32_t h = hashU(cs, uint32_t(k), 0x77u);
            const float D = 2.0f - 2.5f * std::log(std::max(1e-4f, 1.0f - u01(h) * 0.96f));
            const float v = 0.6f + 0.8f * u01(hashU(h, 9, 1));
            const float fall = std::fmod(u01(hashU(h, 1, 2)) * s.columnM + v * time, s.columnM);
            const float tFall = fall / v;
            const float amp = 0.1f + 0.3f * u01(hashU(h, 7, 7)), w = 3.1416f * (1.0f + 2.0f * u01(hashU(h, 8, 8))), ph = 6.283f * u01(hashU(h, 9, 9));
            P3 p;
            p.y = top - fall;
            p.x = ci * s.cellM + wrapCell(u01(hashU(h, 3, 4)) * s.cellM + wind.x * tFall + amp * std::sin(w * time + ph), s.cellM);
            p.z = ck * s.cellM + wrapCell(u01(hashU(h, 5, 6)) * s.cellM + wind.z * tFall + amp * std::cos(w * 0.8f * time + ph), s.cellM);
            fn(p, P3{wind.x + amp * w * std::cos(w * time + ph), -v, wind.z - amp * w * 0.8f * std::sin(w * 0.8f * time + ph)}, D);
        }
    }
}

// Splash crowns: impacts of drops with D >= 2 mm on a horizontal surface at height groundY. Each 0.5 m cell holds
// periodic impact slots whose rate matches the drop number flux; a splash lives ~70 ms (crown + secondary droplets).
struct Splash { P3 pos; float age = 0, D = 0; uint32_t seed = 0; };
constexpr float kSplashLife = 0.07f;
template <class Fn>
inline void forEachSplash(P3 cam, float radius, float time, float R, float groundY, Fn&& fn) {
    if (R <= 0) return;
    const float cell = 0.5f, Dmin = 2.0f;   // only drops >= 2 mm throw a visible crown (smaller ones just wet the surface)
    const float flux = dropDensity(R, Dmin) * terminalVelocity(Dmin + 1.0f / mpLambda(R));   // impacts / m^2 / s
    const float rateCell = flux * cell * cell;
    const int slots = std::max(1, std::min(64, int(std::ceil(rateCell * kSplashLife * 4.0f))));
    const float period = float(slots) / std::max(rateCell, 1e-4f);
    const int ci0 = int(std::floor((cam.x - radius) / cell)), ci1 = int(std::floor((cam.x + radius) / cell));
    const int ck0 = int(std::floor((cam.z - radius) / cell)), ck1 = int(std::floor((cam.z + radius) / cell));
    for (int ck = ck0; ck <= ck1; ++ck) for (int ci = ci0; ci <= ci1; ++ci) for (int k = 0; k < slots; ++k) {
        const uint32_t h = hashU(uint32_t(ci), uint32_t(ck), 0xC0u + uint32_t(k));
        const float t = time + u01(h) * period;
        const float age = std::fmod(t, period);
        if (age > kSplashLife) continue;
        const uint32_t ev = hashU(h, uint32_t(std::floor(t / period)), 3);   // a new position every impact
        Splash sp;
        sp.pos = P3{(ci + u01(ev)) * cell, groundY, (ck + u01(hashU(ev, 1, 1))) * cell};
        sp.age = age; sp.D = sampleDiameter(R, Dmin, u01(hashU(ev, 2, 2))); sp.seed = ev;
        fn(sp);
    }
}

// Ripple height-field gradient on a puddle at (x, z): expanding rings from impacts (capillary wave ~0.3 m/s,
// wavelength ~1.5 cm, life 0.6 s). Returns d(height)/dx, d(height)/dz (dimensionless slopes).
inline void rippleSlope(float x, float z, float time, float R, float& sx, float& sz) {
    sx = sz = 0;
    if (R <= 0) return;
    const float cell = 0.12f, life = 0.6f, speed = 0.3f, lambda = 0.015f;
    const float flux = dropDensity(R, 0.6f) * terminalVelocity(1.2f);
    const float period = 1.0f / std::max(flux * cell * cell, 1e-3f);
    const int ci = int(std::floor(x / cell)), ck = int(std::floor(z / cell));
    for (int dk = -1; dk <= 1; ++dk) for (int di = -1; di <= 1; ++di) {
        const uint32_t h = hashU(uint32_t(ci + di), uint32_t(ck + dk), 0xE1u);
        const float t = time + u01(h) * period, age = std::fmod(t, period);
        if (age > life) continue;
        const uint32_t ev = hashU(h, uint32_t(std::floor(t / period)), 9);
        const float cx = (ci + di + u01(ev)) * cell, cz = (ck + dk + u01(hashU(ev, 1, 1))) * cell;
        const float dx = x - cx, dz = z - cz, d = std::sqrt(dx * dx + dz * dz) + 1e-5f;
        const float r = age * speed, k = 6.2831853f / lambda;
        const float env = std::exp(-((d - r) * (d - r)) / (2.0f * 0.012f * 0.012f)) * (1.0f - age / life) * (1.0f - age / life);
        const float slope = 0.35f * env * std::cos(k * (d - r)) * k * lambda;   // amplitude x k, normalised
        sx += slope * dx / d; sz += slope * dz / d;
    }
}

// Lagarde wet surface: porosity darkens (water fills pores, less diffuse scattering), smoothness rises; a puddle is a
// water layer of depth (0..1) over the surface with its own smooth interface and ripples.
struct SurfaceParams { float albedo[3] = {0.2f, 0.2f, 0.2f}; float roughness = 0.8f; float porosity = 0.6f; };
inline SurfaceParams wetSurface(SurfaceParams s, float wetness, float puddleDepth) {
    const float w = std::clamp(wetness, 0.0f, 1.0f);
    const float dark = 1.0f - 0.55f * s.porosity * w;
    for (float& a : s.albedo) a *= dark;
    s.roughness = s.roughness + (std::min(s.roughness, 0.1f) - s.roughness) * w;   // fully wet: water film, ~0.1
    if (puddleDepth > 0.0f) {
        const float p = std::clamp(puddleDepth, 0.0f, 1.0f);
        for (float& a : s.albedo) a *= 1.0f - 0.65f * p;   // the water layer absorbs/forward-scatters: the bed reads dark
        s.roughness = s.roughness + (0.02f - s.roughness) * p;
    }
    return s;
}

}  // namespace solum::orrery::precip
