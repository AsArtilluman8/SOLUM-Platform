// Orrery camera lens flare: sun visibility + procedural flare elements (no texture assets).
//
// Visibility (the part that decides whether the flare may appear at all):
//   * 16 samples on a Vogel disc of 1.6x the sun's screen radius are tested against the scene depth ("is this sample
//     the sky?"), so a building edge crossing the sun fades the flare proportionally instead of toggling it
//     (UDS/P63 used 3 samples, which pops on thin or moving occluders).
//   * multiplied by the cloud transmittance toward the sun (Orrery cloud dome), so clouds dim it physically.
//   * off-screen: the visibility fades over a margin outside the frame, the flare never cuts at the border.
//   * temporal smoothing with a short half-life (no flicker from sub-pixel motion, still reacts within ~0.1 s).
// Elements (screen space, aspect-correct, additive in scene-referred units before tone mapping):
//   glare core + 6-spoke starburst at the sun, halo ring around the screen centre, hexagonal aperture ghosts along the
//   sun-centre axis with chromatic offset, all scaled by the visible sun illuminance relative to a reference.
#pragma once
#include <algorithm>
#include <array>
#include <cmath>
#include <functional>

namespace solum::orrery::flare {

struct Rgb { float r = 0, g = 0, b = 0; };

struct FlareSettings {
    float strength = 1.0f;          // per-project artistic scale
    float sunRadiusScale = 1.6f;    // visibility disc radius / sun screen radius
    float offscreenMargin = 0.15f;  // NDC units outside [-1,1] over which the flare fades
    float halfLifeSec = 0.05f;
    float ghostStrength = 0.035f, haloStrength = 0.02f, starStrength = 0.08f, glareStrength = 0.35f;
};

// sun position in NDC ([-1,1], +y up), screen aspect = width / height
struct FlareState {
    float smoothedVisibility = 0.0f;
    bool initialised = false;
};

// isSky(ndcX, ndcY) -> 1 when the scene depth at that point is the far plane (sky), 0 when geometry covers it
inline float sunDiscVisibility(float sunX, float sunY, float sunRadiusNdcY, float aspect, const FlareSettings& s,
                               const std::function<float(float, float)>& isSky) {
    const float rad = sunRadiusNdcY * s.sunRadiusScale;
    float vis = 0.0f;
    const int N = 16;
    for (int i = 0; i < N; ++i) {
        const float r = std::sqrt((i + 0.5f) / N) * rad, a = i * 2.39996323f;   // golden angle
        const float x = sunX + std::cos(a) * r / aspect, y = sunY + std::sin(a) * r;
        if (x < -1 || x > 1 || y < -1 || y > 1) { vis += 1.0f; continue; }   // off-screen samples: no occluder info -> open
        vis += isSky(x, y);
    }
    vis /= float(N);
    // off-screen fade
    const float ox = std::max(0.0f, std::abs(sunX) - 1.0f), oy = std::max(0.0f, std::abs(sunY) - 1.0f);
    vis *= std::clamp(1.0f - std::max(ox, oy) / s.offscreenMargin, 0.0f, 1.0f);
    return vis;
}

inline float smoothVisibility(FlareState& st, float target, float dt, const FlareSettings& s) {
    if (!st.initialised) { st.smoothedVisibility = target; st.initialised = true; return target; }
    const float k = 1.0f - std::exp2(-dt / std::max(1e-4f, s.halfLifeSec));
    st.smoothedVisibility += (target - st.smoothedVisibility) * k;
    return st.smoothedVisibility;
}

inline float hexMask(float x, float y, float radius, float soft) {
    // regular hexagon distance (flat top)
    const float ax = std::abs(x), ay = std::abs(y);
    const float d = std::max(ax * 0.8660254f + ay * 0.5f, ay);
    return std::clamp((radius - d) / (radius * soft), 0.0f, 1.0f);
}

// additive flare at pixel (px, py) in NDC. intensity: visible sun illuminance in the same units as the scene radiance.
inline Rgb evaluate(float px, float py, float sunX, float sunY, float aspect, float visibility, Rgb sunColor, float intensity,
                    const FlareSettings& s) {
    Rgb o;
    if (visibility <= 1e-4f || intensity <= 0.0f) return o;
    const float k = visibility * intensity * s.strength;
    // aspect-correct offsets (units of screen height)
    const float dx = (px - sunX) * aspect, dy = py - sunY, dist = std::sqrt(dx * dx + dy * dy);
    // glare core (veiling glare of the lens) and starburst (diffraction at 6 aperture blades -> 6 spokes)
    const float glare = s.glareStrength * 0.0009f / (dist * dist + 0.0009f);
    const float ang = std::atan2(dy, dx);
    const float spokes = std::pow(std::abs(std::cos(ang * 3.0f)), 60.0f) + 0.5f * std::pow(std::abs(std::cos(ang * 3.0f + 1.5708f)), 120.0f);
    const float star = s.starStrength * spokes * std::exp(-dist * 9.0f);
    const float core = (glare + star) * k;
    o.r += core * sunColor.r; o.g += core * sunColor.g; o.b += core * sunColor.b;
    // halo: chromatic ring around the screen centre on the far side of the sun
    {
        const float cx = -sunX * 0.25f * aspect, cy = -sunY * 0.25f;
        const float hx = px * aspect - cx, hy = py - cy, hr = std::sqrt(hx * hx + hy * hy);
        const float R = 0.62f, w = 0.035f;
        auto ring = [&](float rr) { const float t = (hr - rr) / w; return std::exp(-t * t); };
        const float centreFade = std::clamp(1.0f - std::sqrt(sunX * sunX + sunY * sunY) * 0.6f, 0.0f, 1.0f);
        const float hk = s.haloStrength * k * centreFade;
        o.r += hk * ring(R + 0.012f) * sunColor.r; o.g += hk * ring(R) * sunColor.g; o.b += hk * ring(R - 0.012f) * sunColor.b;
    }
    // ghosts: reflections between lens elements, mirrored through the optical centre
    struct Ghost { float t, size, tr, tg, tb; };
    static const Ghost ghosts[] = {
        {-0.35f, 0.050f, 0.9f, 0.7f, 0.4f}, {0.25f, 0.035f, 0.4f, 0.9f, 0.6f}, {0.55f, 0.080f, 0.5f, 0.6f, 1.0f},
        {0.85f, 0.022f, 1.0f, 0.6f, 0.3f}, {1.25f, 0.120f, 0.35f, 0.55f, 0.9f}, {1.55f, 0.060f, 0.8f, 0.9f, 0.5f}};
    const float ax = -sunX, ay = -sunY;   // axis from the sun through the centre
    for (const Ghost& g : ghosts) {
        const float gx = (sunX + (ax - sunX) * g.t) * aspect, gy = sunY + (ay - sunY) * g.t;
        const float lx = px * aspect - gx, ly = py - gy;
        // chromatic aberration: slightly different radius per channel
        const float m0 = hexMask(lx, ly, g.size * 1.03f, 0.25f), m1 = hexMask(lx, ly, g.size, 0.25f), m2 = hexMask(lx, ly, g.size * 0.97f, 0.25f);
        const float gk = s.ghostStrength * k;
        o.r += gk * m0 * g.tr * sunColor.r; o.g += gk * m1 * g.tg * sunColor.g; o.b += gk * m2 * g.tb * sunColor.b;
    }
    return o;
}

}  // namespace solum::orrery::flare
