// Fluxter water body: wind-driven waves and water optics for lakes, rivers and the sea (CPU reference of the GPU path).
//
// Waves: a JONSWAP spectrum (Hasselmann et al. 1973) for the Orrery wind speed and the body's fetch, sampled into
// bands x directions Gerstner components (jittered, non-commensurate: no visible period) with deep-water dispersion
// w^2 = g k and a frequency-dependent cos^2s(theta/2) spread (Mitsuyasu) around the wind. The waves
// follow the weather: calm -> glassy, storm -> steep wind sea. Components shorter than the pixel footprint are not
// summed; their slope variance goes to the roughness instead (LEAN-style filtering), so distant water neither aliases
// nor turns glassy. Deterministic in (x, z, t): no simulation state.
// Optics: exact unpolarised Fresnel for n = 1.333, Snell refraction, pure-water absorption (Pope & Fry 1997) plus a
// per-body particle term, single-scattering in-water radiance.
#pragma once
#include <algorithm>
#include <cmath>
#include <cstdint>
#include <vector>
#include "SolumFluxterLiquids.h"

namespace solum::matter::fluxter {

struct WaveComponent { float dirX, dirZ, k, omega, amp, phase, steep; };

struct WaterBodySettings {
    float fetchM = 600.0f;          // distance the wind blows over the water (lake ~0.3-3 km, sea 100+ km)
    float windMs = 5.0f;
    float windDirX = 0.0f, windDirZ = -1.0f;   // direction the wind blows TO
    float gamma = 3.3f;             // JONSWAP peak enhancement
    float spreadS = 10.0f;          // cos^2s spreading exponent at the spectral peak; broadens away from it (Mitsuyasu 1975)
    float choppiness = 0.8f;        // Gerstner horizontal factor (<1 keeps the surface single-valued)
    int components = 40;            // frequency bands
    int directionsPerBand = 4;      // directions per band: no single plane wave per band -> no stripes or lattice
    float minWavelengthM = 0.04f;   // capillary cut-off
    uint32_t seed = 0xF1A7u;
    const LiquidProfile* liquid = nullptr;   // null = fresh water; viscosity damps ripples, surface tension sets dispersion
    // water column optics (1/m): pure water absorption (Pope & Fry 1997 at ~650/550/450 nm) + particles (labelled)
    float absorption[3] = {0.34f, 0.0565f, 0.0092f};
    float particleAbsorption[3] = {0.05f, 0.04f, 0.06f};
    float scattering[3] = {0.03f, 0.04f, 0.04f};
};

inline uint32_t wbHash(uint32_t a, uint32_t b) {
    uint32_t h = a * 0x9E3779B1u ^ (b + 0x7F4A7C15u + (a << 6) + (a >> 2));
    h ^= h >> 16; h *= 0x7feb352du; h ^= h >> 15; h *= 0x846ca68bu; h ^= h >> 16; return h;
}
inline float wbU01(uint32_t h) { return float(h & 0xFFFFFFu) / float(0x1000000); }

struct WaterBody {
    WaterBodySettings s;
    std::vector<WaveComponent> waves;
    float significantHeightM = 0, peakWavelengthM = 0;

    void build(const WaterBodySettings& set) {
        s = set; waves.clear();
        const float g = 9.81f, U = std::max(0.3f, s.windMs), F = std::max(10.0f, s.fetchM);
        const float alpha = 0.076f * std::pow(U * U / (F * g), 0.22f);
        const float wp = 22.0f * std::pow(g * g / (U * F), 1.0f / 3.0f);
        peakWavelengthM = 6.2831853f * g / (wp * wp);
        auto S = [&](float w) {
            const float sig = w <= wp ? 0.07f : 0.09f;
            const float r = std::exp(-(w - wp) * (w - wp) / (2 * sig * sig * wp * wp));
            return alpha * g * g / std::pow(w, 5.0f) * std::exp(-1.25f * std::pow(wp / w, 4.0f)) * std::pow(s.gamma, r);
        };
        // log-spaced frequency bands from 0.6 wp to the capillary cut-off
        const float wMin = 0.6f * wp, wMax = std::sqrt(g * 6.2831853f / s.minWavelengthM);
        const int n = std::max(4, s.components);
        const float lr = std::log(wMax / wMin);
        double m0 = 0;
        const float wl = std::sqrt(s.windDirX * s.windDirX + s.windDirZ * s.windDirZ) + 1e-6f;
        const float bx = s.windDirX / wl, bz = s.windDirZ / wl;
        const int nd = std::max(1, s.directionsPerBand);
        for (int i = 0; i < n; ++i) {
            const float u = (i + wbU01(wbHash(s.seed, uint32_t(i)))) / n;   // jittered: no commensurate frequencies
            const float w = wMin * std::exp(lr * u), dw = w * lr / n;
            // Mitsuyasu frequency-dependent spread: narrow at the peak, broad for short waves
            const float sp = w <= wp ? s.spreadS * std::pow(w / wp, 5.0f) : s.spreadS * std::pow(w / wp, -2.5f);
            const float sExp = std::max(0.5f, sp);
            const float e = S(w) * dw;    // band variance, split over the directions
            for (int j = 0; j < nd; ++j) {
                // stratified sampling of the cos^2s spread by inverting its CDF numerically (deterministic)
                const float target = (j + wbU01(wbHash(s.seed + 17u, uint32_t(i * 131 + j)))) / nd;
                float th = 0;
                {
                    const int M = 64; float cdf[M + 1]; cdf[0] = 0;
                    for (int q = 0; q < M; ++q) { const float c = -3.14159265f + (q + 0.5f) * 6.2831853f / M; cdf[q + 1] = cdf[q] + std::pow(std::max(0.0f, std::cos(0.5f * c)), 2 * sExp); }
                    const float tgt = target * cdf[M];
                    int q = 0; while (q < M - 1 && cdf[q + 1] < tgt) ++q;
                    const float f = (tgt - cdf[q]) / std::max(1e-12f, cdf[q + 1] - cdf[q]);
                    th = -3.14159265f + (q + f) * 6.2831853f / M;
                }
                const float cx = std::cos(th), sn = std::sin(th);
                WaveComponent wc;
                wc.dirX = bx * cx - bz * sn; wc.dirZ = bz * cx + bx * sn;
                // small per-direction frequency jitter inside the band
                const float wj = w * (1.0f + (wbU01(wbHash(s.seed + 5u, uint32_t(i * 131 + j))) - 0.5f) * lr / n);
                wc.k = wj * wj / g;
                wc.omega = s.liquid ? dispersionOmega(wc.k, *s.liquid) : wj;
                // viscous liquids cannot sustain short waves (Lamb damping): honey/oil/mud surfaces stay smooth
                const float survive = s.liquid ? waveSurvival(wc.k, wc.omega, *s.liquid) : 1.0f;
                wc.amp = std::sqrt(2.0f * e / nd) * survive;
                m0 += 0.5 * double(wc.amp) * wc.amp;
                wc.phase = 6.2831853f * wbU01(wbHash(s.seed + 3u, uint32_t(i * 131 + j)));
                wc.steep = 0;
                waves.push_back(wc);
            }
        }
        significantHeightM = 4.0f * float(std::sqrt(m0));
        // Gerstner steepness: total Q * k * a bounded by the choppiness, so crests never loop
        float sumKA = 0; for (auto& w : waves) sumKA += w.k * w.amp;
        const float q = sumKA > 0 ? s.choppiness / sumKA : 0;
        for (auto& w : waves) w.steep = q;
    }

    struct Sample { float height, dx, dz, nx, ny, nz, unresolvedSlopeVar, jacobian; };   // jacobian < ~0.3: crest folding -> whitecap foam
    // footprintM: pixel footprint on the water; components with wavelength < 2 footprints are filtered out
    Sample sample(float x, float z, float t, float footprintM = 0.0f) const {
        Sample r{0, 0, 0, 0, 1, 0, 0, 1};
        float sx = 0, sz = 0, jxx = 0, jzz = 0, jxz = 0;
        for (const auto& w : waves) {
            const float lambda = 6.2831853f / w.k;
            const float ka = w.k * w.amp;
            if (lambda < 2.0f * footprintM) { r.unresolvedSlopeVar += 0.5f * ka * ka; continue; }
            const float fade = std::clamp((lambda - 2.0f * footprintM) / (2.0f * footprintM + 1e-6f), 0.0f, 1.0f);
            if (fade < 1.0f) r.unresolvedSlopeVar += 0.5f * ka * ka * (1.0f - fade * fade);
            const float ph = w.k * (w.dirX * x + w.dirZ * z) - w.omega * t + w.phase;
            const float c = std::cos(ph), s2 = std::sin(ph);
            r.height += fade * w.amp * c;
            r.dx -= fade * w.steep * w.amp * w.dirX * s2;
            r.dz -= fade * w.steep * w.amp * w.dirZ * s2;
            sx += -fade * ka * w.dirX * s2;
            sz += -fade * ka * w.dirZ * s2;
            const float q = fade * w.steep * ka * c;
            jxx -= q * w.dirX * w.dirX; jzz -= q * w.dirZ * w.dirZ; jxz -= q * w.dirX * w.dirZ;
        }
        r.jacobian = (1 + jxx) * (1 + jzz) - jxz * jxz;
        const float l = std::sqrt(sx * sx + 1 + sz * sz);
        r.nx = -sx / l; r.ny = 1 / l; r.nz = -sz / l;
        return r;
    }
};

// Monahan & O'Muircheartaigh (1980) whitecap fraction for 10 m wind speed (fully developed sea; less for short fetch)
inline float whitecapFraction(float windMs) { return std::min(0.2f, 3.84e-6f * std::pow(std::max(0.0f, windMs), 3.41f)); }

// Foam lines and streaks ("windrows"): foam made at breaking crests drifts with the surface current and gathers into
// lines where Langmuir circulation converges (rows parallel to the wind, spacing tens of metres, onset ~3 m/s wind).
// Stateless Lagrangian evaluation: trace the surface parcel backward through the current for a few steps, sum the
// whitecap source met along the way weighted by the foam decay, and by the area compression exp(-integral div).
// A river or authored flow map adds to the current (flow callback). Cost: steps x (dominant components), no history.
struct FoamSettings {
    float lifetimeS = 45.0f;          // residual (streak) foam half-life: the thin scum that survives the whitecap and
                                      // gathers in lines lasts minutes (fresh whitecap foam itself fades in ~5-20 s; labelled)
    float driftFraction = 0.03f;      // surface drift ~3% of wind speed (wind drift rule of thumb)
    float langmuirSpacingM = 18.0f;   // windrow spacing (labelled; observed ~2-50 m)
    float langmuirConvergence = 0.006f;   // cross-wind convergence speed per m/s of wind above onset (labelled)
    int steps = 16;
    float stepS = 6.0f;
};
struct FoamField {
    const WaterBody* body = nullptr;
    FoamSettings s;
    std::vector<int> dominant;   // indices of the steepest components (cheap breaking proxy)
    void build(const WaterBody& b, const FoamSettings& set, int count = 24) {
        body = &b; s = set; dominant.clear();
        std::vector<std::pair<float, int>> ka;
        // breaking happens on the energetic waves near the spectral peak, not on short ripples (which have the largest
        // slope k*a but carry no energy): rank the components no shorter than half the peak wavelength by amplitude
        for (size_t i = 0; i < b.waves.size(); ++i)
            if (6.2831853f / b.waves[i].k >= 0.5f * b.peakWavelengthM) ka.push_back({b.waves[i].amp, int(i)});
        std::sort(ka.begin(), ka.end(), [](auto& a, auto& c) { return a.first > c.first; });
        for (int i = 0; i < std::min<int>(count, int(ka.size())); ++i) dominant.push_back(ka[size_t(i)].second);
        // calibrate the breaking threshold so the area fraction below it equals the Monahan whitecap fraction
        std::vector<float> js;
        for (int i = 0; i < 4096; ++i) {
            const float x = (wbU01(wbHash(77u, uint32_t(i))) - 0.5f) * 200.0f, z = (wbU01(wbHash(78u, uint32_t(i))) - 0.5f) * 200.0f;
            js.push_back(jacobianCheap(x, z, wbU01(wbHash(79u, uint32_t(i))) * 100.0f));
        }
        std::sort(js.begin(), js.end());
        const float wc = whitecapFraction(b.s.windMs);
        jThreshold = wc > 1e-5f ? js[size_t(std::clamp(wc, 0.0f, 0.5f) * (js.size() - 1))] : -1e9f;
        jWidth = std::max(0.005f, (js[size_t(std::min(0.5f, wc * 1.5f + 0.002f) * (js.size() - 1))] - jThreshold));
    }
    float jThreshold = -1e9f, jWidth = 0.1f;
    // compression of the surface along the wind (the down-wind face of a crest): breaking patches come out elongated
    // along the crest (across the wind) instead of round blobs from the full determinant
    float jacobianCheap(float x, float z, float t) const {
        const auto& b = body->s;
        const float wl = std::sqrt(b.windDirX * b.windDirX + b.windDirZ * b.windDirZ) + 1e-6f;
        const float ex = b.windDirX / wl, ez = b.windDirZ / wl;
        float j = 1;
        for (int i : dominant) {
            const auto& w = body->waves[size_t(i)];
            const float c = std::cos(w.k * (w.dirX * x + w.dirZ * z) - w.omega * t + w.phase);
            const float along = w.dirX * ex + w.dirZ * ez;
            j -= w.steep * w.k * w.amp * c * along * along;
        }
        return j;
    }
    // surface current (m/s) and its divergence at (x, z)
    void current(float x, float z, float& vx, float& vz, float& div) const {
        const auto& b = body->s;
        const float wl = std::sqrt(b.windDirX * b.windDirX + b.windDirZ * b.windDirZ) + 1e-6f;
        const float ex = b.windDirX / wl, ez = b.windDirZ / wl;   // along wind
        const float cx = -ez, cz = ex;                             // cross wind
        const float drift = s.driftFraction * b.windMs;
        const float conv = s.langmuirConvergence * std::max(0.0f, b.windMs - 3.0f);
        const float kL = 6.2831853f / s.langmuirSpacingM;
        const float yc = x * cx + z * cz;
        // slow meander of the rows along the wind so they are not ruler-straight
        const float yl = yc + 3.0f * std::sin((x * ex + z * ez) * 0.05f);
        const float vc = -conv * std::sin(kL * yl);   // converges at yl = 0, L, 2L ...
        vx = ex * drift + cx * vc; vz = ez * drift + cz * vc;
        div = -conv * kL * std::cos(kL * yl);
    }
    // fresh whitecap coverage 0..1: fully white below the calibrated threshold, fading over jWidth above it
    // footprintM: pixel footprint; foam patches smaller than it average to the mean coverage (no sparkle)
    float whitecapSource(float x, float z, float t, float footprintM = 0.0f) const {
        const float mean = whitecapFraction(body->s.windMs);
        const float res = std::clamp(footprintM / (0.15f * body->peakWavelengthM), 0.0f, 1.0f);
        if (res >= 1.0f) return mean;
        return mean * res + (1 - res) * std::clamp(1.0f - (jacobianCheap(x, z, t) - jThreshold) / jWidth, 0.0f, 1.0f);
    }
    float foam(float x, float z, float t) const {
        if (body->s.windMs < 2.0f) return 0.0f;
        float px = x, pz = z, acc = 0, comp = 0;   // comp: integral of divergence along the backward path
        const float decay = std::log(2.0f) / s.lifetimeS;
        for (int i = 1; i <= s.steps; ++i) {
            float vx, vz, div; current(px, pz, vx, vz, div);
            px -= vx * s.stepS; pz -= vz * s.stepS; comp += div * s.stepS;
            const float age = i * s.stepS;
            // foam created 'age' seconds ago at the parcel's past position, thinned by decay, concentrated by convergence
            acc += whitecapSource(px, pz, t - age) * std::exp(-decay * age) * std::exp(std::clamp(-comp, -3.0f, 3.0f)) * (s.stepS / s.lifetimeS);
        }
        return std::clamp(acc, 0.0f, 1.0f);
    }
};


// unpolarised Fresnel reflectance, air -> water (n = 1.333), cosI = cos of the incidence angle
inline float fresnelWater(float cosI) {
    const float n = 1.333f;
    cosI = std::clamp(cosI, 0.0f, 1.0f);
    const float sinT2 = (1 - cosI * cosI) / (n * n);
    if (sinT2 >= 1) return 1;
    const float cosT = std::sqrt(1 - sinT2);
    const float rs = (cosI - n * cosT) / (cosI + n * cosT), rp = (n * cosI - cosT) / (n * cosI + cosT);
    return 0.5f * (rs * rs + rp * rp);
}

}  // namespace solum::matter::fluxter
