// Orrery camera-lens weather: rain drops on the lens and frost (UDS Screen Droplets / Screen Frost), CPU reference of
// the full-screen pass.
//
// Drops: each drop is a small plano-convex water lens. It shows the scene behind the camera's view inverted and
// minified (sample = centre - (p - centre) * k), blurred because it is far out of focus, with a darker refracting rim
// and a specular highlight. Drops appear at a rate proportional to the rain rate times how much the lens faces into the
// rain (fall direction incl. wind); they grow by merging, and drops above a critical size slide down leaving a wet
// trail; small ones evaporate. Deterministic slots (no history): any frame can be evaluated from its time.
// Frost: crystals grow from the frame edges inward with a dendritic fractal front; frosted areas diffuse the scene
// (heavy blur) and scatter light (milky), crystal ridges sparkle.
// Rates and sizes are "lab" design values (no single reference for a lens); physics only gives the trends.
#pragma once
#include <algorithm>
#include <array>
#include <cmath>
#include <cstdint>
#include <vector>

namespace solum::orrery::screenfx {

using Px = std::array<float, 3>;

inline uint32_t sh(uint32_t a, uint32_t b) {
    uint32_t h = a * 0x9E3779B1u ^ (b + 0x7F4A7C15u + (a << 6) + (a >> 2));
    h ^= h >> 16; h *= 0x7feb352du; h ^= h >> 15; h *= 0x846ca68bu; h ^= h >> 16; return h;
}
inline float su(uint32_t h) { return float(h & 0xFFFFFFu) / float(0x1000000); }

struct DropSettings {
    int slots = 220;
    float minRadius = 0.004f, maxRadius = 0.028f;   // fraction of the image width
    float slideRadius = 0.017f;                     // above this the drop slides (gravity beats adhesion)
    float lifeS = 9.0f;
    float lensK = 0.55f;                            // minification of the inverted image inside a drop
};

// box blur (separable, radius r, repeated twice ~ Gaussian)
inline std::vector<Px> blurred(const std::vector<Px>& in, int W, int H, int r) {
    std::vector<Px> a = in, b(in.size());
    for (int pass = 0; pass < 2; ++pass) {
        for (int y = 0; y < H; ++y) {
            Px acc{0, 0, 0}; int n = 0;
            for (int x = -r; x <= r; ++x) { const auto& p = a[size_t(y) * W + std::clamp(x, 0, W - 1)]; for (int c = 0; c < 3; ++c) acc[c] += p[c]; ++n; }
            for (int x = 0; x < W; ++x) {
                for (int c = 0; c < 3; ++c) b[size_t(y) * W + x][c] = acc[c] / n;
                const auto& add = a[size_t(y) * W + std::clamp(x + r + 1, 0, W - 1)], &rem = a[size_t(y) * W + std::clamp(x - r, 0, W - 1)];
                for (int c = 0; c < 3; ++c) acc[c] += add[c] - rem[c];
            }
        }
        for (int x = 0; x < W; ++x) {
            Px acc{0, 0, 0}; int n = 0;
            for (int y = -r; y <= r; ++y) { const auto& p = b[size_t(std::clamp(y, 0, H - 1)) * W + x]; for (int c = 0; c < 3; ++c) acc[c] += p[c]; ++n; }
            for (int y = 0; y < H; ++y) {
                for (int c = 0; c < 3; ++c) a[size_t(y) * W + x][c] = acc[c] / n;
                const auto& add = b[size_t(std::clamp(y + r + 1, 0, H - 1)) * W + x], &rem = b[size_t(std::clamp(y - r, 0, H - 1)) * W + x];
                for (int c = 0; c < 3; ++c) acc[c] += add[c] - rem[c];
            }
        }
    }
    return a;
}

inline Px sample(const std::vector<Px>& im, int W, int H, float x, float y) {
    const int ix = std::clamp(int(x), 0, W - 1), iy = std::clamp(int(y), 0, H - 1);
    return im[size_t(iy) * W + ix];
}

// rain drops. wetRate: drops per second on the whole lens (rain rate x facing, caller), t: time (s)
inline void applyDrops(std::vector<Px>& img, int W, int H, float t, float wetRate, const DropSettings& s = {}) {
    if (wetRate <= 0) return;
    const auto blur = blurred(img, W, H, std::max(2, W / 90));
    // active slot count follows the rate (each slot lives lifeS, so N = rate * life)
    const int active = std::min(s.slots, int(wetRate * s.lifeS + 0.5f));
    const float aspect = float(H) / float(W);
    for (int k = 0; k < active; ++k) {
        const uint32_t h = sh(uint32_t(k), 0xD40Bu);
        const float life = s.lifeS * (0.6f + 0.8f * su(h));
        const float ph = su(sh(h, 1)) * life;
        const float cyc = std::floor((t + ph) / life), age = t + ph - cyc * life;
        const uint32_t e = sh(h, uint32_t(int(cyc) + 7777));
        float u0 = su(e), v0 = su(sh(e, 2)) * aspect;
        // grows quickly by coalescence, then evaporates in the last 30 % of its life
        const float rMax = s.minRadius + (s.maxRadius - s.minRadius) * std::pow(su(sh(e, 3)), 2.2f);
        const float grow = std::min(1.0f, age / (0.15f * life) + 0.3f);
        const float fade = std::clamp((life - age) / (0.3f * life), 0.0f, 1.0f);
        float r = rMax * grow * (0.6f + 0.4f * fade);
        // sliding: above the critical size the drop runs down, accelerating a little, wobbling sideways
        float vy = v0, trailTop = v0;
        if (rMax > s.slideRadius) {
            const float tStart = 0.2f * life;
            if (age > tStart) {
                const float a = age - tStart, sp = (rMax - s.slideRadius) * 6.0f;
                vy = v0 + sp * a + 0.02f * a * a;
                u0 += 0.004f * std::sin(a * 3.0f + su(sh(e, 4)) * 6.28f);
                r *= 0.85f;   // it leaves water behind in the trail
            }
        }
        if (vy - r > aspect) continue;
        const float cx = u0 * W, cy = vy * W, rp = r * W;
        // trail of the sliding drop: thin wet streak + beads
        if (vy > trailTop + 1e-4f) {
            const float x0 = cx, ya = trailTop * W, yb = cy - rp;
            for (int y = std::max(0, int(ya)); y < std::min(H, int(yb)); ++y) {
                const float wpx = std::max(1.0f, rp * 0.18f);
                for (int x = int(x0 - wpx); x <= int(x0 + wpx); ++x) {
                    if (x < 0 || x >= W) continue;
                    const float q = std::abs(x - x0) / wpx;
                    if (q > 1) continue;
                    const float a = 0.55f * (1 - q * q) * fade;
                    const Px s2 = sample(blur, W, H, x - (x - x0) * 2.0f, y + 3.0f);
                    auto& p = img[size_t(y) * W + x];
                    for (int c = 0; c < 3; ++c) p[c] = p[c] * (1 - a) + s2[c] * a * 0.9f;
                }
            }
        }
        // the drop lens
        const int x0 = std::max(0, int(cx - rp - 1)), x1 = std::min(W - 1, int(cx + rp + 1));
        const int y0 = std::max(0, int(cy - rp * 1.1f - 1)), y1 = std::min(H - 1, int(cy + rp * 1.1f + 1));
        for (int y = y0; y <= y1; ++y) for (int x = x0; x <= x1; ++x) {
            const float dx = (x + 0.5f - cx) / rp, dy = (y + 0.5f - cy) / (rp * 1.1f);   // slightly taller (gravity sag)
            const float q2 = dx * dx + dy * dy;
            if (q2 > 1) continue;
            const float q = std::sqrt(q2);
            // inverted, minified, defocused view through the drop
            const float sx = cx - dx * rp * s.lensK * 3.0f;
            const float sy = cy - dy * rp * s.lensK * 3.0f - rp * 1.5f;
            Px L = sample(blur, W, H, sx, sy);
            // rim: refraction toward grazing angles shows darker, total-internal-reflection band
            const float rim = 1.0f - 0.55f * std::pow(q, 6.0f);
            // highlight: small bright spot up-left (reflection of the bright sky)
            const float hx = dx + 0.35f, hy = dy + 0.4f, hl = std::exp(-(hx * hx + hy * hy) / 0.025f) * 0.35f;
            const float edgeAA = std::clamp((1 - q) * rp, 0.0f, 1.0f);
            const float a = edgeAA * fade;
            auto& p = img[size_t(y) * W + x];
            const Px& b = blur[size_t(y) * W + x];
            const float lum = 0.2126f * b[0] + 0.7152f * b[1] + 0.0722f * b[2];
            for (int c = 0; c < 3; ++c) p[c] = p[c] * (1 - a) + (L[c] * rim + lum * hl * 4.0f) * a;
        }
    }
}

// frost: amount 0..1 = how far the crystals have grown in from the edges
inline void applyFrost(std::vector<Px>& img, int W, int H, float amount, uint32_t seed = 0xF505u) {
    if (amount <= 0) return;
    const auto blur = blurred(img, W, H, std::max(3, W / 40));
    auto vn = [&](float x, float y, uint32_t sd) {
        const int a = int(std::floor(x)), b = int(std::floor(y)); const float fx = x - a, fy = y - b;
        const float ux = fx * fx * (3 - 2 * fx), uy = fy * fy * (3 - 2 * fy);
        auto h = [&](int i, int j) { return su(sh(uint32_t(i) * 7919u + uint32_t(j), sd)); };
        return (h(a, b) * (1 - ux) + h(a + 1, b) * ux) * (1 - uy) + (h(a, b + 1) * (1 - ux) + h(a + 1, b + 1) * ux) * uy;
    };
    // ridged multifractal: thin branching crystal ridges
    auto ridged = [&](float x, float y) {
        float v = 0, w = 0.5f, f = 1.0f;
        for (int o = 0; o < 5; ++o) { const float n = 1.0f - std::abs(vn(x * f, y * f, seed + o) * 2 - 1); v += w * n * n; w *= 0.5f; f *= 2.2f; }
        return v;
    };
    double meanL = 0; for (const auto& p : blur) meanL += 0.2126 * p[0] + 0.7152 * p[1] + 0.0722 * p[2]; meanL /= blur.size();
    // front depth from the nearest frame edge, in units of the image height; corners grow first (two edges cool them)
    const float aspect = float(W) / H, depth = 0.04f + 0.30f * amount;
    for (int y = 0; y < H; ++y) for (int x = 0; x < W; ++x) {
        const float u = (x + 0.5f) / W, v = (y + 0.5f) / H;
        const float ex = std::min(u, 1 - u) * aspect, ey = std::min(v, 1 - v);
        const float edge = std::min(ex, ey) * 0.75f + 0.25f * std::sqrt(ex * ey);   // rounder toward the corners
        // domain-warped ridges: feathery fronts instead of a smooth border
        const float wx = u * aspect * 6.0f + 0.8f * vn(u * aspect * 3.0f, v * 3.0f, seed + 50), wy = v * 6.0f + 0.8f * vn(u * aspect * 3.0f + 7.0f, v * 3.0f, seed + 51);
        const float cr = ridged(wx, wy);
        const float front = depth * (0.5f + 0.9f * cr);
        const float m = std::clamp((front - edge) / 0.015f, 0.0f, 1.0f);
        if (m <= 0) continue;
        // inner density: thicker frost near the edge, thin veil toward the front
        const float thick = std::clamp((front - edge) / std::max(0.02f, front) * 1.5f, 0.0f, 1.0f);
        const float fine = ridged(wx * 6.0f, wy * 6.0f);
        auto& p = img[size_t(y) * W + x];
        const Px& b = blur[size_t(y) * W + x];
        const float milk = (0.25f + 0.45f * thick) * (0.8f + 0.4f * fine);
        const float sparkle = float(meanL) * std::pow(std::clamp(fine, 0.0f, 1.0f), 10.0f) * 2.0f * thick;
        for (int c = 0; c < 3; ++c) {
            const float frosted = b[c] * (1 - milk) + float(meanL) * 1.15f * milk + sparkle;
            p[c] = p[c] * (1 - m) + frosted * m;
        }
    }
}

}  // namespace solum::orrery::screenfx
