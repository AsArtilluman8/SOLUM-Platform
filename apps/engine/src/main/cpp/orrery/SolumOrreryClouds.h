// Orrery volumetric clouds (CPU reference; the GPU material mirrors these functions).
//
// Why not the UDS graph: measured on the translated UDS Conservative_Density (tools/orrery/frames/probe_cloud_density.cpp),
// the Cloud_Profile LUT empties the lower layer at coverage 0-3 > 2.1, which is why UDS swaps to its "simplified"
// material and a flat overcast sky layer when overcast. Orrery uses one continuous model instead:
//
// Density (public Nubis principles, Schneider GPU Pro 7 2016 / SIGGRAPH 2017):
//   weather map (coverage field + type field), height gradient per cloud type (stratus .. cumulus .. cumulonimbus),
//   Perlin-Worley base shape, coverage remap (coverage 1 = closed deck), Worley detail erosion.
// Lighting:
//   sun and moon light through the atmosphere (illuminance at the layer), dual-lobe Henyey-Greenstein phase,
//   multiple scattering by octaves (Wrenninge 2015, as used by Hillaire 2016), sky ambient from above and ground bounce
//   from below, energy-conserving integration (Hillaire 2015).
// Optimisation (no screen history, so no ghosting under camera motion):
//   CloudDome: clouds are rendered into an observer-centred sky dome (azimuth x warped elevation), refreshed in
//   interleaved slices across frames, and crossfaded between two complete states. Per-pixel cost is one bilinear fetch;
//   tracing cost is fixed by the dome size, not by the screen resolution.
//
// Units: km, planet-centred coordinates (+Y up at the observer). Radiance in the same units as the atmosphere model
// (illuminance x sr^-1), so clouds and sky share exposure.
#pragma once
#include "SolumOrreryCloudNoise.h"
#include <array>
#include <cmath>
#include <functional>
#include <thread>

namespace solum::orrery::clouds {

struct V3 {
    float x = 0, y = 0, z = 0;
    V3() = default;
    constexpr V3(float a, float b, float c) : x(a), y(b), z(c) {}
    explicit constexpr V3(float s) : x(s), y(s), z(s) {}
    V3 operator+(V3 o) const { return {x + o.x, y + o.y, z + o.z}; }
    V3 operator-(V3 o) const { return {x - o.x, y - o.y, z - o.z}; }
    V3 operator*(V3 o) const { return {x * o.x, y * o.y, z * o.z}; }
    V3 operator*(float s) const { return {x * s, y * s, z * s}; }
    V3& operator+=(V3 o) { x += o.x; y += o.y; z += o.z; return *this; }
};
inline float dot(V3 a, V3 b) { return a.x * b.x + a.y * b.y + a.z * b.z; }
inline float length(V3 a) { return std::sqrt(dot(a, a)); }
inline V3 normalize(V3 a) { return a * (1.0f / length(a)); }
inline V3 vexp(V3 a) { return {std::exp(a.x), std::exp(a.y), std::exp(a.z)}; }

// Per-project configuration. Defaults are Orrery design values (not UDS data), chosen from physical ranges:
// cumulus bases 0.6-2 km, tops of towering cumulus 6-8 km, cloud extinction 20-100 /km.
struct CloudConfig {
    float planetRadiusKm = 6360.0f;
    float bottomKm = 1.5f, topKm = 6.0f;
    float coverage = 0.5f;              // 0 clear .. 1 closed deck
    float type = 0.5f;                  // 0 stratus .. 0.5 cumulus .. 1 cumulonimbus
    float typeVariation = 0.25f;        // weather-map G spreads the type locally
    float densityScale = 1.0f;
    float extinctionPerKm = 45.0f;      // at density 1
    float albedo = 0.99f;               // single-scattering albedo of water droplets (~0.999); slightly lowered for mobile tone
    float weatherScaleKm = 48.0f, shapeScaleKm = 5.0f, detailScaleKm = 0.8f;
    float detailStrength = 0.33f;
    float phaseForward = 0.8f, phaseBackward = -0.3f, phaseBlend = 0.75f;
    int msOctaves = 3; float msA = 0.5f, msB = 0.5f, msC = 0.5f;
    float maxDistanceKm = 90.0f;
    int maxSteps = 128, lightSamples = 6;
    float lightRangeKm = 3.0f;
    // animation: wind in km/s, evolution speed (vertical scroll of the shape volume, tiles/s)
    float windX = 0.012f, windZ = 0.004f, evolve = 0.0004f, time = 0.0f;
};

struct CloudLight { V3 toLight{0, 1, 0}; V3 illuminance{0, 0, 0}; };   // illuminance at the layer (after the atmosphere)

struct CloudLighting {
    CloudLight lights[2];
    int lightCount = 1;
    V3 ambientTop{0, 0, 0};       // mean sky radiance over the upper hemisphere at the layer
    V3 ambientBottom{0, 0, 0};    // ground-bounce radiance below the layer
};

struct CloudTextures { const Volume* shape = nullptr; const Volume* detail = nullptr; const Map2D* weather = nullptr; };

inline float heightGradient(float h, float type) {
    auto rr = [](float v, float a, float b, float c, float d) { return saturate(remap(v, a, b, c, d)); };
    const float stratus = rr(h, 0.0f, 0.08f, 0.0f, 1.0f) * rr(h, 0.16f, 0.26f, 1.0f, 0.0f);
    const float cumulus = rr(h, 0.0f, 0.14f, 0.0f, 1.0f) * rr(h, 0.32f, 0.62f, 1.0f, 0.0f);
    const float cumulonimbus = rr(h, 0.0f, 0.08f, 0.0f, 1.0f) * rr(h, 0.65f, 1.0f, 1.0f, 0.0f);
    return type < 0.5f ? stratus + (cumulus - stratus) * (type * 2.0f) : cumulus + (cumulonimbus - cumulus) * (type * 2.0f - 1.0f);
}

struct DensitySample { float density = 0, height = 0; };

// cheap = shape only (used to skip empty space and for distant light samples)
inline DensitySample cloudDensity(const CloudConfig& c, const CloudTextures& tx, V3 p, bool cheap) {
    DensitySample s;
    const float r = length(p);
    s.height = saturate((r - c.planetRadiusKm - c.bottomKm) / (c.topKm - c.bottomKm));
    if (r < c.planetRadiusKm + c.bottomKm || r > c.planetRadiusKm + c.topKm) return s;
    // horizontal position: the tangent plane at the observer (x, z); clouds are far smaller than the planet
    const float wx = p.x + c.windX * c.time, wz = p.z + c.windZ * c.time;
    float wm[2];
    tx.weather->sample(wx / c.weatherScaleKm, wz / c.weatherScaleKm, wm);
    // coverage remap: the field is thresholded by the global coverage; at coverage 1 every column is cloud
    const float cov = c.coverage >= 0.999f ? 1.0f : saturate(remap(wm[0], 1.05f - c.coverage * 1.25f, 1.35f - c.coverage * 1.25f, 0.0f, 1.0f)) * saturate(c.coverage * 4.0f);
    if (cov <= 0.0f) return s;
    const float type = saturate(c.type + (wm[1] - 0.5f) * 2.0f * c.typeVariation);
    // shape skews downwind with height (sheared tops)
    const float shear = s.height * 0.6f;
    float sh[4];
    tx.shape->sample((wx + shear * c.windX * 40.0f) / c.shapeScaleKm, (r - c.planetRadiusKm) / c.shapeScaleKm + c.evolve * c.time,
                     (wz + shear * c.windZ * 40.0f) / c.shapeScaleKm, sh);
    // uneven base and top: the low-frequency Worley channel moves the profile up/down by up to ~6% of the layer
    const float grad = heightGradient(saturate(s.height + (sh[1] - 0.5f) * 0.12f), type);
    if (grad <= 0.0f) return s;
    const float fbm = sh[1] * 0.625f + sh[2] * 0.25f + sh[3] * 0.125f;
    float base = saturate(remap(sh[0], fbm - 1.0f, 1.0f, 0.0f, 1.0f)) * grad;
    // closed decks keep structure on top and bottom only through the gradient and the detail erosion
    base = saturate(remap(base, 1.0f - cov, 1.0f, 0.0f, 1.0f)) * cov;
    if (base <= 0.0f) return s;
    if (!cheap) {
        float d[3];
        tx.detail->sample(wx / c.detailScaleKm, (r - c.planetRadiusKm) / c.detailScaleKm + c.evolve * c.time * 4.0f, wz / c.detailScaleKm, d);
        const float hf = d[0] * 0.625f + d[1] * 0.25f + d[2] * 0.125f;
        // billowy (inverted) at the base, wispy at the top
        const float mod = hf + (1.0f - 2.0f * hf) * saturate(s.height * 4.0f);
        base = saturate(remap(base, mod * c.detailStrength, 1.0f, 0.0f, 1.0f));
    }
    s.density = base * c.densityScale;
    return s;
}

inline float hg(float cosT, float g) {
    const float d = 1.0f + g * g - 2.0f * g * cosT;
    return (1.0f - g * g) / (4.0f * 3.14159265f * d * std::sqrt(d));
}

// first segment of the ray inside the shell [Rb, Rt]; returns false when there is none before the ground
inline bool shellSegment(V3 o, V3 d, float Rb, float Rt, float Rp, float& t0, float& t1) {
    auto hit = [&](float R, float& a, float& b) {
        const float B = dot(o, d), C = dot(o, o) - R * R, D = B * B - C;
        if (D < 0) return false;
        const float s = std::sqrt(D); a = -B - s; b = -B + s; return true;
    };
    const float r = length(o);
    float a, b, ga, gb;
    const bool ground = hit(Rp, ga, gb) && ga > 0;
    if (r < Rb) {                                   // below the layer
        if (ground) return false;
        hit(Rb, a, b); t0 = b; hit(Rt, a, b); t1 = b; return true;
    }
    if (r <= Rt) {                                  // inside
        t0 = 0;
        float ba, bb;
        if (hit(Rb, ba, bb) && ba > 0) t1 = ba; else { hit(Rt, a, b); t1 = b; }
        return true;
    }
    if (!hit(Rt, a, b) || b < 0) return false;      // above
    t0 = std::max(a, 0.0f);
    float ba, bb;
    t1 = (hit(Rb, ba, bb) && ba > 0) ? ba : b;
    return true;
}

struct CloudResult { V3 radiance{0, 0, 0}; float transmittance = 1.0f; float depthKm = -1.0f; };

inline CloudResult traceClouds(const CloudConfig& c, const CloudTextures& tx, const CloudLighting& lit, V3 origin, V3 dir, float jitter) {
    CloudResult out;
    const float Rp = c.planetRadiusKm, Rb = Rp + c.bottomKm, Rt = Rp + c.topKm;
    float t0, t1;
    if (!shellSegment(origin, dir, Rb, Rt, Rp, t0, t1)) return out;
    t1 = std::min(t1, c.maxDistanceKm);
    if (t0 >= t1) return out;
    const float thickness = c.topKm - c.bottomKm;
    float cosT[2], phase[2][4];
    for (int l = 0; l < lit.lightCount; ++l) {
        cosT[l] = dot(dir, lit.lights[l].toLight);
        for (int o = 0, n = std::min(c.msOctaves, 4); o < n; ++o) {
            const float k = std::pow(c.msC, float(o));
            phase[l][o] = hg(cosT[l], c.phaseForward * k) * c.phaseBlend + hg(cosT[l], c.phaseBackward * k) * (1.0f - c.phaseBlend);
        }
    }
    static const float lightOffsets[8] = {0.03f, 0.09f, 0.2f, 0.38f, 0.66f, 1.1f, 1.8f, 3.0f};
    float T = 1.0f, depthWeight = 0, depthSum = 0;
    V3 L(0.0f);
    float t = t0, emptyRun = 0;
    const float baseStep = thickness / 56.0f;
    for (int i = 0; i < c.maxSteps && t < t1 && T > 0.004f; ++i) {
        const float dt = baseStep * (1.0f + t / 10.0f) * (emptyRun > 2 ? 2.0f : 1.0f);
        const V3 p = origin + dir * (t + dt * jitter);
        DensitySample cs = cloudDensity(c, tx, p, true);
        if (cs.density <= 0.0f) { ++emptyRun; t += dt; continue; }
        if (emptyRun > 2) { t -= dt * 0.5f; emptyRun = 0; continue; }   // step back into the edge at fine resolution
        emptyRun = 0;
        const DensitySample s = cloudDensity(c, tx, p, false);
        if (s.density > 0.0f) {
            const float sigmaT = s.density * c.extinctionPerKm, sigmaS = sigmaT * c.albedo;
            V3 S(0.0f);
            for (int l = 0; l < lit.lightCount; ++l) {
                const CloudLight& li = lit.lights[l];
                if (li.illuminance.x + li.illuminance.y + li.illuminance.z <= 0.0f) continue;
                float tau = 0, prev = 0;
                for (int k = 0; k < c.lightSamples; ++k) {
                    const float off = lightOffsets[k] * c.lightRangeKm / 3.0f;
                    const DensitySample ls = cloudDensity(c, tx, p + li.toLight * off, k >= 3);
                    tau += ls.density * c.extinctionPerKm * (off - prev);
                    prev = off;
                }
                float ms = 0, a = 1, b = 1;
                for (int o = 0, n = std::min(c.msOctaves, 4); o < n; ++o, a *= c.msA, b *= c.msB) ms += a * phase[l][o] * std::exp(-tau * b);
                // deep cloud: light that has diffused through optical depth tau. Two-stream conservative-scattering
                // transmission 1 / (1 + 0.75 tau (1 - g)) (Bohren 1987), emitted isotropically. The octave series
                // decays as exp(-tau/4) and underestimates this regime (bases of overcast and storm decks).
                // The diffuse field inside the cloud is ~isotropic with radiance E * Td / pi, so the in-scattered source
                // is sigma_s * E * Td / pi, independent of view and light elevation (side and back faces stay sunlit-grey).
                // Faded in with tau so thin edges keep the single-scattering look of the octave series.
                const float diffuse = 1.0f / (1.0f + 0.75f * tau * (1.0f - c.phaseForward)) * (1.0f / 3.14159265f) * std::min(1.0f, tau * 0.25f);
                ms = std::max(ms, diffuse);
                S += li.illuminance * ms;
            }
            // ambient: isotropic sky light from above, ground bounce from below; occlusion grows with depth into the layer
            // sky light is occluded by the cloud above the sample (two cheap upward samples), ground bounce by the cloud below
            const float h = s.height;
            const V3 upDir = normalize(p);
            const float tauUp = (cloudDensity(c, tx, p + upDir * 0.25f, true).density * 0.25f +
                                 cloudDensity(c, tx, p + upDir * 0.8f, true).density * 0.55f) * c.extinctionPerKm;
            const float tauDown = cloudDensity(c, tx, p - upDir * 0.3f, true).density * 0.3f * c.extinctionPerKm;
            // multiple scattering lets sky light diffuse deep into the cloud: soften the occlusion (octave-like 0.25)
            const V3 amb = lit.ambientTop * std::exp(-tauUp * 0.25f) + lit.ambientBottom * std::exp(-tauDown * 0.25f) * (1.0f - h) * 0.5f;
            S += amb;
            S = S * sigmaS;
            const float Ts = std::exp(-sigmaT * dt);
            L += S * (T * (1.0f - Ts) / sigmaT);
            depthSum += t * T * (1.0f - Ts); depthWeight += T * (1.0f - Ts);
            T *= Ts;
        }
        t += dt;
    }
    out.radiance = L;
    // the march stops at T < 0.4%: treat the rest as opaque, otherwise the sun disc (~7e4 x sky radiance) leaks through
    out.transmittance = T > 0.004f ? T : 0.0f;
    out.depthKm = depthWeight > 1e-4f ? depthSum / depthWeight : -1.0f;
    return out;
}

// Observer-centred dome cache. u = azimuth / 2pi (azimuth 0 = -Z, increasing toward +X), v = sqrt of the normalised
// elevation sine, so the horizon (where clouds are thin and distant) gets most of the rows.
struct CloudDome {
    int w = 0, h = 0;
    float minSin = -0.06f;
    std::vector<std::array<float, 5>> texel;   // radiance rgb, transmittance, depth km
    void resize(int W, int H) { w = W; h = H; texel.assign(size_t(W) * size_t(H), {0, 0, 0, 1, -1}); }
    V3 direction(float u, float v) const {
        const float s = minSin + (1.0f - minSin) * v * v, cosE = std::sqrt(std::max(0.0f, 1.0f - s * s)), az = u * 6.2831853f;
        return {std::sin(az) * cosE, s, -std::cos(az) * cosE};
    }
    void uv(V3 d, float& u, float& v) const {
        float az = std::atan2(d.x, -d.z); if (az < 0) az += 6.2831853f;
        u = az / 6.2831853f;
        v = std::sqrt(saturate((d.y - minSin) / (1.0f - minSin)));
    }
    // slice k of n: texels whose (x + y * 3) % n == k  (interleaved so every slice covers the whole sky)
    template <class Fn> void render(int slice, int slices, Fn&& fn, int threads = 3) {
        std::vector<std::thread> pool;
        for (int th = 0; th < threads; ++th) pool.emplace_back([&, th] {
            for (int y = th; y < h; y += threads) for (int x = 0; x < w; ++x) {
                if (slices > 1 && (x + y * 3) % slices != slice) continue;
                const float u = (x + 0.5f) / w, v = (y + 0.5f) / h;
                const CloudResult r = fn(direction(u, v), x, y);
                texel[size_t(y) * w + x] = {r.radiance.x, r.radiance.y, r.radiance.z, r.transmittance, r.depthKm};
            }
        });
        for (auto& t : pool) t.join();
    }
    std::array<float, 5> sample(V3 d) const {
        float u, v; uv(d, u, v);
        const float fx = u * w - 0.5f, fy = std::clamp(v * h - 0.5f, 0.0f, float(h - 1));
        const int x0 = int(std::floor(fx)), y0 = int(std::floor(fy)), y1 = std::min(y0 + 1, h - 1);
        const float ax = fx - x0, ay = fy - y0;
        std::array<float, 5> o{0, 0, 0, 0, 0};
        float dw = 0;
        for (int k = 0; k < 4; ++k) {
            const int xx = wrap(x0 + (k & 1), w), yy = (k >> 1) ? y1 : y0;
            const float wgt = ((k & 1) ? ax : 1 - ax) * ((k >> 1) ? ay : 1 - ay);
            const auto& t = texel[size_t(yy) * w + xx];
            for (int c = 0; c < 4; ++c) o[c] += wgt * t[c];
            if (t[4] > 0) { o[4] += wgt * t[4]; dw += wgt; }
        }
        o[4] = dw > 0 ? o[4] / dw : -1.0f;
        return o;
    }
};

// Cloud shadow map: transmittance of sunlight through the whole layer, stored on the layer-bottom plane (x, z) around the
// observer. A point below the layer at height h reads it at its projection along the sun direction. Feeds ground
// shadows, crepuscular rays (single scattering in the air below the clouds) and the scene's directional light.
struct CloudShadowMap {
    int n = 0; float extentKm = 0, cx = 0, cz = 0;
    V3 toSun{0, 1, 0};
    std::vector<float> T;
    void build(const CloudConfig& c, const CloudTextures& tx, V3 toSunDir, float centerX, float centerZ, float extent, int res, int threads = 3) {
        n = res; extentKm = extent; cx = centerX; cz = centerZ; toSun = toSunDir; T.assign(size_t(n) * n, 1.0f);
        if (toSun.y <= 0.02f) { toSun.y = 0.02f; toSun = normalize(toSun); }
        const float thickness = c.topKm - c.bottomKm, len = thickness / toSun.y;
        const int steps = 24;
        std::vector<std::thread> pool;
        for (int th = 0; th < threads; ++th) pool.emplace_back([&, th] {
            for (int j = th; j < n; j += threads) for (int i = 0; i < n; ++i) {
                const float x = cx + ((i + 0.5f) / n - 0.5f) * extentKm, z = cz + ((j + 0.5f) / n - 0.5f) * extentKm;
                float tau = 0;
                for (int k = 0; k < steps; ++k) {
                    const float t = (k + 0.5f) / steps * len;
                    const V3 p(x + toSun.x * t, c.planetRadiusKm + c.bottomKm + toSun.y * t, z + toSun.z * t);
                    tau += cloudDensity(c, tx, p, k % 2 == 1).density * c.extinctionPerKm * (len / steps);
                }
                // diffuse floor: light that diffused through the cloud still reaches the ground (two-stream, isotropic)
                T[size_t(j) * n + i] = std::max(std::exp(-tau), 1.0f / (1.0f + 0.75f * tau * (1.0f - c.phaseForward)) * 0.5f * std::min(1.0f, tau));
            }
        });
        for (auto& t : pool) t.join();
    }
    // world point (x, h above sea level, z) in km
    float sample(float x, float hKm, float z, const CloudConfig& c) const {
        if (n == 0 || hKm >= c.topKm) return 1.0f;
        const float up = std::max(0.0f, c.bottomKm - hKm) / std::max(toSun.y, 0.02f);
        const float px = x + toSun.x * up, pz = z + toSun.z * up;
        const float u = (px - cx) / extentKm + 0.5f, v = (pz - cz) / extentKm + 0.5f;
        if (u < 0 || u > 1 || v < 0 || v > 1) return 1.0f;
        const float fx = u * n - 0.5f, fy = v * n - 0.5f;
        const int x0 = std::clamp(int(std::floor(fx)), 0, n - 1), y0 = std::clamp(int(std::floor(fy)), 0, n - 1);
        const int x1 = std::min(x0 + 1, n - 1), y1 = std::min(y0 + 1, n - 1);
        const float ax = std::clamp(fx - x0, 0.0f, 1.0f), ay = std::clamp(fy - y0, 0.0f, 1.0f);
        const float a = T[size_t(y0) * n + x0] + (T[size_t(y0) * n + x1] - T[size_t(y0) * n + x0]) * ax;
        const float b = T[size_t(y1) * n + x0] + (T[size_t(y1) * n + x1] - T[size_t(y1) * n + x0]) * ax;
        return a + (b - a) * ay;
    }
};

}  // namespace solum::orrery::clouds
