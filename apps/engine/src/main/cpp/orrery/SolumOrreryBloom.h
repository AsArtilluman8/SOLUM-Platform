// Orrery camera bloom + lens dirt (CPU reference of the mobile GPU pass).
//
// Mobile dual-filter bloom (Marius Bjørge, "Bandwidth-Efficient Rendering", SIGGRAPH 2015): a chain of half-resolution
// downsamples (5-tap box/tent) and tent upsamples, summed back. No hard threshold: a small fraction of all scene energy
// is spread (energy-conserving: out = (1 - k) * hdr + k * blurred), so bright sources (sun, moon, specular) glow in
// proportion to their brightness and nothing pops at a threshold. Lens dirt: a procedural smudge/speck mask (no texture
// asset) modulating a wide bloom level, so dirt lights up only when a bright source is in or near the frame.
#pragma once
#include <algorithm>
#include <array>
#include <cmath>
#include <cstdint>
#include <vector>

namespace solum::orrery::bloom {

struct Img {
    int w = 0, h = 0;
    std::vector<std::array<float, 3>> p;
    Img() = default;
    Img(int W, int H) : w(W), h(H), p(size_t(W) * size_t(H), {0, 0, 0}) {}
    const std::array<float, 3>& at(int x, int y) const { return p[size_t(std::clamp(y, 0, h - 1)) * w + size_t(std::clamp(x, 0, w - 1))]; }
};

struct BloomSettings {
    float intensity = 0.04f;      // fraction of energy spread
    float falloff = 0.55f;        // weight ratio between successive (2x wider) levels
    int levels = 6;
    float dirtIntensity = 0.9f;   // relative to the wide bloom level
    uint32_t dirtSeed = 0xD1A7u;
};

inline Img downsample(const Img& s) {
    Img d(std::max(1, s.w / 2), std::max(1, s.h / 2));
    for (int y = 0; y < d.h; ++y) for (int x = 0; x < d.w; ++x) {
        const int sx = x * 2, sy = y * 2;
        // dual-filter downsample: centre 2x2 box (weight 1/2) + four diagonal 2x2 boxes (1/8 each)
        auto box2 = [&](int bx, int by) {
            std::array<float, 3> r{0, 0, 0};
            for (int j = 0; j < 2; ++j) for (int i = 0; i < 2; ++i) { const auto& t = s.at(bx + i, by + j); for (int c = 0; c < 3; ++c) r[size_t(c)] += 0.25f * t[size_t(c)]; }
            return r;
        };
        std::array<float, 3> o = box2(sx, sy);
        for (int c = 0; c < 3; ++c) o[size_t(c)] *= 0.5f;
        const int cx[4] = {-1, 1, -1, 1}, cy[4] = {-1, -1, 1, 1};
        for (int k = 0; k < 4; ++k) { const auto r = box2(sx + cx[k], sy + cy[k]); for (int c = 0; c < 3; ++c) o[size_t(c)] += 0.125f * r[size_t(c)]; }
        d.p[size_t(y) * d.w + x] = o;
    }
    return d;
}

// separable 5-tap binomial blur (sigma ~1 texel): rounds the kernel, a single bright texel no longer upsamples to a square
inline void blur5(Img& im) {
    const float w[5] = {1 / 16.f, 4 / 16.f, 6 / 16.f, 4 / 16.f, 1 / 16.f};
    Img t(im.w, im.h);
    for (int y = 0; y < im.h; ++y) for (int x = 0; x < im.w; ++x) {
        std::array<float, 3> o{0, 0, 0};
        for (int k = -2; k <= 2; ++k) { const auto& a = im.at(x + k, y); for (int c = 0; c < 3; ++c) o[size_t(c)] += w[k + 2] * a[size_t(c)]; }
        t.p[size_t(y) * im.w + x] = o;
    }
    for (int y = 0; y < im.h; ++y) for (int x = 0; x < im.w; ++x) {
        std::array<float, 3> o{0, 0, 0};
        for (int k = -2; k <= 2; ++k) { const auto& a = t.at(x, y + k); for (int c = 0; c < 3; ++c) o[size_t(c)] += w[k + 2] * a[size_t(c)]; }
        im.p[size_t(y) * im.w + x] = o;
    }
}

// tent upsample of the coarse level, added to the finer level
inline void upsampleAdd(const Img& coarse, Img& fine, float wCoarse) {
    for (int y = 0; y < fine.h; ++y) for (int x = 0; x < fine.w; ++x) {
        const float fx = (x + 0.5f) * coarse.w / fine.w - 0.5f, fy = (y + 0.5f) * coarse.h / fine.h - 0.5f;
        std::array<float, 3> o{0, 0, 0};
        const float off[3] = {-1, 0, 1}, wt[3] = {0.25f, 0.5f, 0.25f};
        for (int j = 0; j < 3; ++j) for (int i = 0; i < 3; ++i) {
            const float sx = fx + off[i], sy = fy + off[j];
            const int x0 = int(std::floor(sx)), y0 = int(std::floor(sy));
            const float ax = sx - x0, ay = sy - y0;
            for (int c = 0; c < 3; ++c) {
                const float v = (coarse.at(x0, y0)[size_t(c)] * (1 - ax) + coarse.at(x0 + 1, y0)[size_t(c)] * ax) * (1 - ay) +
                                (coarse.at(x0, y0 + 1)[size_t(c)] * (1 - ax) + coarse.at(x0 + 1, y0 + 1)[size_t(c)] * ax) * ay;
                o[size_t(c)] += wt[i] * wt[j] * v;
            }
        }
        auto& f = fine.p[size_t(y) * fine.w + x];
        for (int c = 0; c < 3; ++c) f[size_t(c)] = f[size_t(c)] + wCoarse * o[size_t(c)];
    }
}

inline float dirtMask(float u, float v, float aspect, uint32_t seed) {
    // soft specks (dust) + a few large smudges; deterministic
    float m = 0.0f;
    auto h = [](uint32_t x) { x ^= x >> 16; x *= 0x7feb352du; x ^= x >> 15; x *= 0x846ca68bu; x ^= x >> 16; return float(x & 0xFFFFFF) / float(0x1000000); };
    for (int i = 0; i < 70; ++i) {
        const float cx = h(seed + i * 3u), cy = h(seed + i * 3u + 1u), r = 0.008f + 0.035f * std::pow(h(seed + i * 3u + 2u), 3.0f);
        const float dx = (u - cx) * aspect, dy = v - cy, d = std::sqrt(dx * dx + dy * dy);
        m += std::clamp(1.0f - d / r, 0.0f, 1.0f) * (0.35f + 0.65f * h(seed + i * 7u + 5u));
    }
    for (int i = 0; i < 5; ++i) {
        const float cx = h(seed + 900u + i), cy = h(seed + 950u + i), r = 0.18f + 0.15f * h(seed + 990u + i);
        const float dx = (u - cx) * aspect, dy = v - cy, d = std::sqrt(dx * dx + dy * dy);
        m += 0.25f * std::exp(-(d * d) / (r * r));
    }
    return std::min(m, 1.5f);
}

// hdr: W*H linear RGB, modified in place
inline void apply(std::vector<std::array<float, 3>>& hdr, int W, int H, const BloomSettings& s) {
    std::vector<Img> chain;
    Img base(W, H); base.p = hdr;
    chain.push_back(downsample(base));
    for (int i = 1; i < s.levels && chain.back().w > 2 && chain.back().h > 2; ++i) chain.push_back(downsample(chain.back()));
    for (auto& lv : chain) blur5(lv);
    const Img wide = chain.size() > 3 ? chain[3] : chain.back();
    // level i is weighted falloff^i: the glow concentrates near the source and fades with distance (a lens/eye point
    // spread function falls off steeply); recursive accumulation acc_{i-1} = level_{i-1} + falloff * up(acc_i)
    for (int i = int(chain.size()) - 1; i > 0; --i) upsampleAdd(chain[size_t(i)], chain[size_t(i - 1)], s.falloff);
    float wsum = 0, w = 1; for (size_t i = 0; i < chain.size(); ++i, w *= s.falloff) wsum += w;
    const float norm = 1.0f / wsum;
    Img full(W, H);
    upsampleAdd(chain[0], full, norm);
    Img dirtSrc(W, H);
    upsampleAdd(wide, dirtSrc, 1.0f);
    const float aspect = float(W) / float(H);
    for (int y = 0; y < H; ++y) for (int x = 0; x < W; ++x) {
        const size_t i = size_t(y) * W + x;
        const float d = dirtMask((x + 0.5f) / W, (y + 0.5f) / H, aspect, s.dirtSeed) * s.dirtIntensity;
        for (int c = 0; c < 3; ++c)
            hdr[i][size_t(c)] = (1.0f - s.intensity) * hdr[i][size_t(c)] + s.intensity * (full.p[i][size_t(c)] + d * dirtSrc.p[i][size_t(c)]);
    }
}

}  // namespace solum::orrery::bloom
