// Fluxter river: analytic flow field + flow-mapped surface detail + stateless advected foam, and a waterfall sheet.
//
// No fluid solver. The flow is built from closed-form pieces that hold the physics that is visible:
//  * mean speed from Manning's equation V = R^(2/3) S^(1/2) / n (n = 0.035 natural channel, standard table value),
//    a lateral profile (fast in the middle, slow at the banks);
//  * rocks: potential flow around a cylinder superposed on the stream (water parts around the rock, stagnates in
//    front, accelerates at the sides), plus a turbulent wake behind it;
//  * surface detail: a short-wave spectrum (SolumFluxterWaterBody) advected by the flow with the two-phase flow-map
//    blend (Vlachos 2010, "Water Flow in Portal 2"), so ripples visibly travel with the current;
//  * foam: traced backward through the flow (stateless), sources at rock fronts, wakes and the waterfall plunge;
//  * waterfall: ballistic sheet leaving the lip with the river speed, breaking up (aerating) with fall distance.
#pragma once
#include "SolumFluxterWaterBody.h"
#include <vector>

namespace solum::matter::fluxter {

struct RiverRock { float x, z, radius; };

struct RiverSettings {
    float widthM = 8.0f;
    float depthM = 1.0f;
    float slope = 0.004f;          // bed slope (m/m)
    float manningN = 0.035f;       // clean natural channel (Chow 1959 table)
    float meanderAmpM = 2.0f, meanderLenM = 30.0f;
    float flowDirZ = 1.0f;         // river flows toward +z (downstream)
};

struct River {
    RiverSettings s;
    std::vector<RiverRock> rocks;
    float meanSpeed = 0;

    void build(const RiverSettings& set) {
        s = set;
        const float R = s.depthM * s.widthM / (s.widthM + 2 * s.depthM);   // hydraulic radius of a rectangular section
        meanSpeed = std::pow(R, 2.0f / 3.0f) * std::sqrt(s.slope) / s.manningN;
    }
    float centerX(float z) const { return s.meanderAmpM * std::sin(6.2831853f * z / s.meanderLenM); }
    float centerSlope(float z) const { return s.meanderAmpM * 6.2831853f / s.meanderLenM * std::cos(6.2831853f * z / s.meanderLenM); }
    // signed lateral offset from the centreline (m) and channel coordinate
    float lateral(float x, float z) const { return x - centerX(z); }

    // surface velocity (m/s) at (x, z). wake: 0..1 turbulence behind rocks
    void flow(float x, float z, float& vx, float& vz, float& wake) const {
        const float lat = lateral(x, z), half = 0.5f * s.widthM;
        const float e = std::clamp(std::abs(lat) / half, 0.0f, 1.0f);
        // lateral profile: power law across the channel, normalised so the section mean equals Manning's mean speed
        const float prof = std::pow(std::max(0.0f, 1.0f - e * e), 0.25f) * 1.2f;
        float tx = centerSlope(z) * s.flowDirZ, tz = s.flowDirZ;
        const float tl = std::sqrt(tx * tx + tz * tz); tx /= tl; tz /= tl;
        const float U = meanSpeed * prof * 1.15f;   // surface speed ~1.15 x depth mean (log profile)
        vx = tx * U; vz = tz * U; wake = 0;
        for (const auto& r : rocks) {
            const float dx = x - r.x, dz = z - r.z;
            const float r2 = dx * dx + dz * dz, a2 = r.radius * r.radius;
            if (r2 < a2) { vx = vz = 0; wake = 1; return; }
            if (r2 > 100 * a2) continue;
            // potential flow around a cylinder in the local stream frame: u = U(1 - a^2/r^2 cos2t), v = -U a^2/r^2 sin2t
            const float px = dx * tz - dz * tx, pz = dx * tx + dz * tz;    // pz along stream, px across
            const float th = std::atan2(px, pz), q = a2 / r2;
            const float ul = 1 - q * std::cos(2 * th), vl = -q * std::sin(2 * th);
            // back to world (stream frame: along = ul, across = vl)
            const float Ul = U;
            const float addX = (tx * (ul - 1) + tz * vl) * Ul, addZ = (tz * (ul - 1) - tx * vl) * Ul;
            vx += addX; vz += addZ;
            // turbulent wake: downstream, widening, decaying over ~8 radii
            if (pz > 0) {
                const float w = r.radius * (1.0f + 0.15f * pz / r.radius);
                wake = std::max(wake, std::exp(-(px * px) / (w * w)) * std::exp(-pz / (8 * r.radius)));
            }
        }
    }
};

// Two-phase flow-mapped surface detail: sample the detail field at two phases offset by half a period and blend.
// Returns the slope (sx, sz) of the advected detail.
template <class DetailFn>
inline void flowMappedSlope(float x, float z, float vx, float vz, float t, float periodS, DetailFn&& detail, float& sx, float& sz) {
    const float f1 = std::fmod(t / periodS, 1.0f), f2 = std::fmod(t / periodS + 0.5f, 1.0f);
    const float w1 = 1.0f - std::abs(2.0f * f1 - 1.0f), w2 = 1.0f - w1;
    float ax, az, bx, bz;
    // each phase uses its own offset so the two layers do not correlate (no visible pulsing)
    detail(x - vx * f1 * periodS, z - vz * f1 * periodS, 0.0f, ax, az);
    detail(x - vx * f2 * periodS + 13.7f, z - vz * f2 * periodS + 5.3f, 0.0f, bx, bz);
    // energy-preserving blend of two uncorrelated slope fields
    const float norm = 1.0f / std::sqrt(std::max(1e-3f, w1 * w1 + w2 * w2));
    sx = (ax * w1 + bx * w2) * norm; sz = (az * w1 + bz * w2) * norm;
}

struct Waterfall {
    float lipZ, lipY, poolY;   // the lip line z (river flows toward +z), lip water surface height, plunge pool level
    float halfWidth;
    float speed;               // horizontal speed at the lip (river surface speed)
    // sheet position: z at height y (ballistic from the lip)
    float sheetZ(float y) const { return lipZ + speed * std::sqrt(std::max(0.0f, 2.0f * (lipY - y) / 9.81f)); }
    float fallSpeed(float y) const { return std::sqrt(speed * speed + 2.0f * 9.81f * std::max(0.0f, lipY - y)); }
    // aeration 0..1 with fall distance (a falling sheet breaks up into white water within a few metres; labelled scale)
    float aeration(float y) const { return 1.0f - std::exp(-std::max(0.0f, lipY - y) / 1.2f); }
};

}  // namespace solum::matter::fluxter
