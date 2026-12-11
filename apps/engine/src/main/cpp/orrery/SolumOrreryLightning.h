// Orrery lightning: cloud-to-ground bolt geometry, flash timing, cloud illumination and thunder delay.
//
// Geometry: a stepped leader is a downward random walk in ~50 m steps with ~20-30 deg deviations that keeps branching
// (Rakov & Uman 2003, "Lightning: Physics and Effects"); the return stroke lights the whole connected channel, the
// main channel brightest, branches fading with their order. Deterministic from a seed (same bolt on every device).
// Timing (src, Rakov & Uman medians): 3-5 return strokes per flash, ~60 ms apart, each a ~1 ms peak with a ~0.1-0.3 s
// continuing-current tail on some strokes. Thunder arrives distance / 343 m/s later (src).
// Brightness: the channel and the cloud glow are given in units relative to the daylight sun illuminance ("lab"):
// a real return stroke is far brighter than any display can show; what matters on screen is the ratio to the scene.
#pragma once
#include <algorithm>
#include <cmath>
#include <cstdint>
#include <vector>

namespace solum::orrery::lightning {

struct P3 { float x, y, z; };
inline P3 operator+(P3 a, P3 b) { return {a.x + b.x, a.y + b.y, a.z + b.z}; }
inline P3 operator*(P3 a, float s) { return {a.x * s, a.y * s, a.z * s}; }

struct Segment { P3 a, b; float intensity; int order; };   // metres; intensity 1 = main channel

inline uint32_t lhash(uint32_t a, uint32_t b) {
    uint32_t h = a * 0x9E3779B1u ^ (b + 0x7F4A7C15u + (a << 6) + (a >> 2));
    h ^= h >> 16; h *= 0x7feb352du; h ^= h >> 15; h *= 0x846ca68bu; h ^= h >> 16; return h;
}
inline float lu01(uint32_t h) { return float(h & 0xFFFFFFu) / float(0x1000000); }

struct BoltSettings {
    float stepM = 50.0f;            // stepped-leader step length (src: 10-200 m, typ. 50 m)
    float deviationRad = 0.45f;     // per-step direction scatter (~26 deg, lab within observed tortuosity)
    float branchProbability = 0.12f;   // per step (lab)
    float branchDecay = 0.45f;      // intensity factor per branch order (lab)
    int maxSegments = 2500;
};

// cloud-to-ground bolt from (x, cloudBase, z) to the ground near (x + drift)
inline std::vector<Segment> makeBolt(P3 top, uint32_t seed, const BoltSettings& s = {}) {
    std::vector<Segment> out;
    struct Tip { P3 p, dir; float inten; int order; float remaining; uint32_t rng; };
    std::vector<Tip> tips;
    tips.push_back({top, {0, -1, 0}, 1.0f, 0, top.y, seed});
    uint32_t counter = 0;
    while (!tips.empty() && int(out.size()) < s.maxSegments) {
        Tip t = tips.back(); tips.pop_back();
        while (t.p.y > 0 && t.remaining > 0 && int(out.size()) < s.maxSegments) {
            const uint32_t h = lhash(t.rng, counter++);
            // tortuous step: perturb direction, keep a downward bias for the main channel (it reaches the ground)
            const float a1 = (lu01(h) - 0.5f) * 2 * s.deviationRad, a2 = (lu01(lhash(h, 1)) - 0.5f) * 2 * s.deviationRad;
            P3 d{t.dir.x + std::sin(a1), t.dir.y, t.dir.z + std::sin(a2)};
            d.y -= t.order == 0 ? 0.55f : 0.25f;
            const float l = std::sqrt(d.x * d.x + d.y * d.y + d.z * d.z); d = d * (1.0f / l);
            const float stepL = s.stepM * (0.5f + lu01(lhash(h, 2)));
            P3 n = t.p + d * stepL;
            if (n.y < 0) { n = t.p + d * (t.p.y / std::max(1e-3f, -d.y)); }
            out.push_back({t.p, n, t.inten, t.order});
            t.p = n; t.dir = {t.dir.x * 0.6f + d.x * 0.4f, -1, t.dir.z * 0.6f + d.z * 0.4f};
            if (t.order > 0) t.remaining -= stepL;
            if (lu01(lhash(h, 3)) < s.branchProbability * (t.order == 0 ? 1.0f : 0.5f) && t.order < 4) {
                const float side = (lu01(lhash(h, 4)) - 0.5f) * 2.0f;
                tips.push_back({t.p, {side * 1.2f, -0.6f, (lu01(lhash(h, 5)) - 0.5f) * 2.4f}, t.inten * s.branchDecay, t.order + 1,
                                t.p.y * (0.2f + 0.5f * lu01(lhash(h, 6))), lhash(h, 7)});
            }
        }
    }
    return out;
}

// flash brightness envelope at time t (s) after the first return stroke: several strokes with sharp peaks and
// continuing-current tails (stroke count/spacing from the seed, Rakov & Uman medians)
inline float flashEnvelope(float t, uint32_t seed) {
    if (t < 0) return 0;
    const int strokes = 3 + int(lu01(lhash(seed, 11)) * 3);   // 3-5
    float e = 0, ts = 0;
    for (int k = 0; k < strokes; ++k) {
        if (k > 0) ts += 0.03f + 0.07f * lu01(lhash(seed, 20 + k));    // 30-100 ms interstroke
        const float dt = t - ts;
        if (dt < 0) break;
        const float peak = k == 0 ? 1.0f : 0.5f + 0.4f * lu01(lhash(seed, 40 + k));
        const bool cc = lu01(lhash(seed, 60 + k)) < 0.4f;            // ~40% with continuing current (lab)
        e += peak * (std::exp(-dt / 0.004f) + (cc ? 0.25f * std::exp(-dt / 0.12f) : 0.03f * std::exp(-dt / 0.03f)));
    }
    return e;
}

inline float thunderDelayS(float distanceM) { return distanceM / 343.0f; }

}  // namespace solum::orrery::lightning
