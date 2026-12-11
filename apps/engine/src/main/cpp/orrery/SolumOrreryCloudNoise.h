// Orrery cloud noise: tileable procedural volumes generated in-engine (no third-party texture assets).
//
// Layout follows the public Nubis description (Schneider, "Real-Time Volumetric Cloudscapes", GPU Pro 7, 2016):
//   shape  volume  (R = Perlin-Worley, G/B/A = Worley fBm at 2x/4x/8x frequency)
//   detail volume  (R/G/B = Worley fBm at increasing frequency)
//   weather map 2D (R = coverage field, G = cloud-type field)
// Every texel is a deterministic function of (seed, size), so the volumes are reproducible across devices and can be
// cached on disk or regenerated on load. All lookups wrap (period = volume size).
#pragma once
#include <algorithm>
#include <cmath>
#include <cstdint>
#include <vector>

namespace solum::orrery::clouds {

inline uint32_t hash3(int x, int y, int z, uint32_t seed) {
    uint32_t h = seed * 0x9E3779B1u ^ uint32_t(x) * 0x85EBCA77u ^ uint32_t(y) * 0xC2B2AE3Du ^ uint32_t(z) * 0x27D4EB2Fu;
    h ^= h >> 15; h *= 0x2C1B3C6Du; h ^= h >> 12; h *= 0x297A2D39u; h ^= h >> 15;
    return h;
}
inline float hashf(uint32_t h) { return float(h & 0xFFFFFFu) / float(0x1000000); }
inline int wrap(int i, int p) { const int m = i % p; return m < 0 ? m + p : m; }

// gradient noise with integer period p (lattice cells per tile), output ~[-1, 1]
inline float perlin3(float x, float y, float z, int p, uint32_t seed) {
    const int xi = int(std::floor(x)), yi = int(std::floor(y)), zi = int(std::floor(z));
    const float fx = x - float(xi), fy = y - float(yi), fz = z - float(zi);
    auto grad = [&](int dx, int dy, int dz) {
        const uint32_t h = hash3(wrap(xi + dx, p), wrap(yi + dy, p), wrap(zi + dz, p), seed);
        // 12 edge directions of a cube
        static const float g[12][3] = {{1,1,0},{-1,1,0},{1,-1,0},{-1,-1,0},{1,0,1},{-1,0,1},{1,0,-1},{-1,0,-1},{0,1,1},{0,-1,1},{0,1,-1},{0,-1,-1}};
        const float* v = g[h % 12u];
        return v[0] * (fx - float(dx)) + v[1] * (fy - float(dy)) + v[2] * (fz - float(dz));
    };
    auto fade = [](float t) { return t * t * t * (t * (t * 6.0f - 15.0f) + 10.0f); };
    const float u = fade(fx), v = fade(fy), w = fade(fz);
    auto lerp = [](float a, float b, float t) { return a + (b - a) * t; };
    return lerp(lerp(lerp(grad(0,0,0), grad(1,0,0), u), lerp(grad(0,1,0), grad(1,1,0), u), v),
                lerp(lerp(grad(0,0,1), grad(1,0,1), u), lerp(grad(0,1,1), grad(1,1,1), u), v), w);
}

// cellular noise with period p: 1 - distance to the nearest feature point (one point per cell), in [0, 1]
inline float worley3(float x, float y, float z, int p, uint32_t seed) {
    const int xi = int(std::floor(x)), yi = int(std::floor(y)), zi = int(std::floor(z));
    float best = 1e9f;
    for (int dz = -1; dz <= 1; ++dz) for (int dy = -1; dy <= 1; ++dy) for (int dx = -1; dx <= 1; ++dx) {
        const int cx = xi + dx, cy = yi + dy, cz = zi + dz;
        const uint32_t h = hash3(wrap(cx, p), wrap(cy, p), wrap(cz, p), seed);
        const float px = float(cx) + hashf(h), py = float(cy) + hashf(h * 0x5bd1e995u + 1u), pz = float(cz) + hashf(h * 0x1b873593u + 7u);
        const float d2 = (px - x) * (px - x) + (py - y) * (py - y) + (pz - z) * (pz - z);
        best = std::min(best, d2);
    }
    return std::clamp(1.0f - std::sqrt(best), 0.0f, 1.0f);
}

inline float remap(float v, float l0, float h0, float l1, float h1) { return l1 + (v - l0) * (h1 - l1) / (h0 - l0); }
inline float saturate(float v) { return std::clamp(v, 0.0f, 1.0f); }

// three-octave Worley fBm, base frequency f cells per tile
inline float worleyFbm(float x, float y, float z, int f, uint32_t seed) {
    return worley3(x * f, y * f, z * f, f, seed) * 0.625f + worley3(x * 2 * f, y * 2 * f, z * 2 * f, 2 * f, seed + 1) * 0.25f +
           worley3(x * 4 * f, y * 4 * f, z * 4 * f, 4 * f, seed + 2) * 0.125f;
}

struct Volume {
    int n = 0, channels = 4;
    std::vector<float> v;   // [z][y][x][c]
    // trilinear, wrapping; u in tile units (1 = one period)
    void sample(float x, float y, float z, float* out) const {
        x = x * n - 0.5f; y = y * n - 0.5f; z = z * n - 0.5f;
        const int x0 = int(std::floor(x)), y0 = int(std::floor(y)), z0 = int(std::floor(z));
        const float fx = x - x0, fy = y - y0, fz = z - z0;
        for (int c = 0; c < channels; ++c) out[c] = 0;
        for (int k = 0; k < 8; ++k) {
            const int dx = k & 1, dy = (k >> 1) & 1, dz = k >> 2;
            const float w = (dx ? fx : 1 - fx) * (dy ? fy : 1 - fy) * (dz ? fz : 1 - fz);
            const float* t = &v[((size_t(wrap(z0 + dz, n)) * n + size_t(wrap(y0 + dy, n))) * n + size_t(wrap(x0 + dx, n))) * size_t(channels)];
            for (int c = 0; c < channels; ++c) out[c] += w * t[c];
        }
    }
};

struct Map2D {
    int n = 0, channels = 2;
    std::vector<float> v;   // [y][x][c]
    void sample(float x, float y, float* out) const {
        x = x * n - 0.5f; y = y * n - 0.5f;
        const int x0 = int(std::floor(x)), y0 = int(std::floor(y));
        const float fx = x - x0, fy = y - y0;
        for (int c = 0; c < channels; ++c) out[c] = 0;
        for (int k = 0; k < 4; ++k) {
            const int dx = k & 1, dy = k >> 1;
            const float w = (dx ? fx : 1 - fx) * (dy ? fy : 1 - fy);
            const float* t = &v[(size_t(wrap(y0 + dy, n)) * n + size_t(wrap(x0 + dx, n))) * size_t(channels)];
            for (int c = 0; c < channels; ++c) out[c] += w * t[c];
        }
    }
};

// Perlin-Worley (Schneider): Perlin fBm remapped onto the inverted Worley cells -> billowy, connected masses
inline Volume makeShapeVolume(int n = 64, uint32_t seed = 0x0A11E5u) {
    Volume vol; vol.n = n; vol.channels = 4; vol.v.resize(size_t(n) * n * n * 4);
    for (int z = 0; z < n; ++z) for (int y = 0; y < n; ++y) for (int x = 0; x < n; ++x) {
        const float u = (x + 0.5f) / n, v = (y + 0.5f) / n, w = (z + 0.5f) / n;
        float perlin = 0, amp = 0.5f; int f = 4;
        for (int o = 0; o < 5; ++o, amp *= 0.5f, f *= 2) perlin += amp * perlin3(u * f, v * f, w * f, f, seed + 11 + o);
        perlin = saturate(perlin * 0.9f + 0.5f);
        const float wf = worleyFbm(u, v, w, 4, seed + 31);
        float* t = &vol.v[((size_t(z) * n + y) * n + x) * 4];
        t[0] = saturate(remap(perlin, wf - 1.0f, 1.0f, 0.0f, 1.0f));
        t[1] = worleyFbm(u, v, w, 8, seed + 41);
        t[2] = worleyFbm(u, v, w, 16, seed + 51);
        t[3] = worleyFbm(u, v, w, 32, seed + 61);
    }
    return vol;
}

inline Volume makeDetailVolume(int n = 32, uint32_t seed = 0xDE7A11u) {
    Volume vol; vol.n = n; vol.channels = 3; vol.v.resize(size_t(n) * n * n * 3);
    for (int z = 0; z < n; ++z) for (int y = 0; y < n; ++y) for (int x = 0; x < n; ++x) {
        const float u = (x + 0.5f) / n, v = (y + 0.5f) / n, w = (z + 0.5f) / n;
        float* t = &vol.v[((size_t(z) * n + y) * n + x) * 3];
        t[0] = worleyFbm(u, v, w, 2, seed + 1);
        t[1] = worleyFbm(u, v, w, 4, seed + 2);
        t[2] = worleyFbm(u, v, w, 8, seed + 3);
    }
    return vol;
}

// weather map: R = coverage field (Perlin fBm, broad structure), G = type variation field
inline Map2D makeWeatherMap(int n = 256, uint32_t seed = 0x3EA7u) {
    Map2D m; m.n = n; m.channels = 2; m.v.resize(size_t(n) * n * 2);
    for (int y = 0; y < n; ++y) for (int x = 0; x < n; ++x) {
        const float u = (x + 0.5f) / n, v = (y + 0.5f) / n;
        float c = 0, a = 0.5f; int f = 4;
        for (int o = 0; o < 6; ++o, a *= 0.5f, f *= 2) c += a * perlin3(u * f, v * f, 0.37f, f, seed + o);
        const float cells = worley3(u * 6, v * 6, 0.5f, 6, seed + 17);
        float t = 0; a = 0.5f; f = 2;
        for (int o = 0; o < 3; ++o, a *= 0.5f, f *= 2) t += a * perlin3(u * f, v * f, 0.71f, f, seed + 40 + o);
        m.v[(size_t(y) * n + x) * 2] = saturate(0.5f + c * 0.85f + (cells - 0.5f) * 0.35f);
        m.v[(size_t(y) * n + x) * 2 + 1] = saturate(0.5f + t);
    }
    return m;
}

}  // namespace solum::orrery::clouds
