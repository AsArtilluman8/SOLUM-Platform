// Fluxter surface water: shallow water on terrain/pavement (puddles, run-off, drying, freezing).
//
// Fluxter is SOLUM's single liquids system (tools/naming/SOLUM_CODENAMES.json). This layer covers the thinnest regime:
// millimetres to centimetres of water on a bed height-field, fed by Orrery precipitation. Rivers, lakes and the sea stay
// on FluidPlane/FluidSurface (SolumMatterFluid.h); this grid is the same water, at puddle scale.
//
// Model: virtual-pipe shallow water (O'Brien & Hodgins 1995; Mei, Decaudin & Hu 2007 "Fast Hydraulic Erosion
// Simulation and Visualization on GPU"): each cell exchanges flux with its 4 neighbours through pipes accelerated by the
// water-surface height difference, flux scaled down if it would drain more than the cell holds (mass conserving).
// Source/sink terms: rain (Orrery mm/h), infiltration (porosity, decays as the surface saturates), evaporation
// (Orrery temperature, wind, sun), freezing to ice below 0 C. Fixed grid, fixed step, no allocation per step: the same
// kernel runs as a GPU compute pass.
//
// Units: metres, seconds, Celsius.
#pragma once
#include <algorithm>
#include <cmath>
#include <thread>
#include <vector>

namespace solum::matter::fluxter {

struct SurfaceWaterSettings {
    float cellM = 0.1f;
    float gravity = 9.81f;
    float pipeArea = 1.0f;          // pipe cross-section in units of cellM^2 (A = pipeArea * l^2; Mei et al.). Stable for
                                    // dt^2 * g * pipeArea / l^2 * 4 < 1  (l = 0.1 m: dt < 0.05 s)
    float damping = 0.995f;         // flux damping per step (bed friction stand-in)
    float infiltrationMaxMps = 3e-6f;   // ~11 mm/h into dry porous pavement joints (labelled)
    float infiltrationCapacityM = 0.004f;   // water a cell can absorb before it saturates
};

struct SurfaceWaterGrid {
    int nx = 0, nz = 0;
    float originX = 0, originZ = 0;
    SurfaceWaterSettings s;
    std::vector<float> bed, depth, ice, absorbed;      // bed height, water depth, ice thickness, infiltrated water (m)
    std::vector<float> fl, fr, ft, fb;                  // outflow flux to -x, +x, -z, +z (m^3/s per cell face)
    std::vector<float> porosity;                        // 0..1, scales infiltration

    void init(int nxIn, int nzIn, float ox, float oz, const SurfaceWaterSettings& set) {
        nx = nxIn; nz = nzIn; originX = ox; originZ = oz; s = set;
        const size_t n = size_t(nx) * nz;
        bed.assign(n, 0); depth.assign(n, 0); ice.assign(n, 0); absorbed.assign(n, 0);
        fl.assign(n, 0); fr.assign(n, 0); ft.assign(n, 0); fb.assign(n, 0); porosity.assign(n, 0.5f);
    }
    size_t idx(int i, int k) const { return size_t(k) * nx + size_t(i); }

    // one step. rainMps: rain rate (m/s of water), evapMps: potential evaporation (m/s), tempC: air/surface temperature
    void step(float dt, float rainMps, float evapMps, float tempC, int threads = 3) {
        const float l = s.cellM, area = l * l, A = s.pipeArea * area, g = s.gravity;
        // 1) sources/sinks
        parallel(threads, [&](int k0, int k1) {
            for (int k = k0; k < k1; ++k) for (int i = 0; i < nx; ++i) {
                const size_t c = idx(i, k);
                float d = depth[c] + rainMps * dt;
                // infiltration: decays linearly to zero as the absorbed water reaches the capacity
                const float cap = s.infiltrationCapacityM * porosity[c];
                const float inf = std::min(d, s.infiltrationMaxMps * porosity[c] * dt * std::max(0.0f, 1.0f - absorbed[c] / std::max(cap, 1e-6f)));
                d -= inf; absorbed[c] += inf;
                d = std::max(0.0f, d - evapMps * dt);
                absorbed[c] = std::max(0.0f, absorbed[c] - evapMps * 0.3f * dt);   // the pores dry slower than open water
                // freezing / melting (latent heat ignored: rate proportional to the temperature offset, labelled)
                if (tempC < 0.0f) { const float fr2 = std::min(d, -tempC * 2e-6f * dt); d -= fr2; ice[c] += fr2; }
                else if (ice[c] > 0.0f) { const float m = std::min(ice[c], tempC * 3e-6f * dt); ice[c] -= m; d += m; }
                depth[c] = d;
            }
        });
        // 2) pipe fluxes from surface-height differences (ice is part of the bed for flow)
        parallel(threads, [&](int k0, int k1) {
            for (int k = k0; k < k1; ++k) for (int i = 0; i < nx; ++i) {
                const size_t c = idx(i, k);
                const float h = bed[c] + ice[c] + depth[c];
                auto dh = [&](int ii, int kk) { if (ii < 0 || kk < 0 || ii >= nx || kk >= nz) return h - (bed[c] + ice[c]);   // open boundary: drains
                                                 const size_t n2 = idx(ii, kk); return h - (bed[n2] + ice[n2] + depth[n2]); };
                float L = std::max(0.0f, (fl[c] + dt * A * g * dh(i - 1, k) / l) * s.damping);
                float R = std::max(0.0f, (fr[c] + dt * A * g * dh(i + 1, k) / l) * s.damping);
                float T = std::max(0.0f, (ft[c] + dt * A * g * dh(i, k - 1) / l) * s.damping);
                float B = std::max(0.0f, (fb[c] + dt * A * g * dh(i, k + 1) / l) * s.damping);
                const float out = (L + R + T + B) * dt;
                const float vol = depth[c] * area;
                if (out > vol && out > 0) { const float kf = vol / out; L *= kf; R *= kf; T *= kf; B *= kf; }
                fl[c] = L; fr[c] = R; ft[c] = T; fb[c] = B;
            }
        });
        // 3) depth update from net flux
        parallel(threads, [&](int k0, int k1) {
            for (int k = k0; k < k1; ++k) for (int i = 0; i < nx; ++i) {
                const size_t c = idx(i, k);
                float in = 0;
                if (i > 0) in += fr[idx(i - 1, k)];
                if (i < nx - 1) in += fl[idx(i + 1, k)];
                if (k > 0) in += fb[idx(i, k - 1)];
                if (k < nz - 1) in += ft[idx(i, k + 1)];
                const float out = fl[c] + fr[c] + ft[c] + fb[c];
                depth[c] = std::max(0.0f, depth[c] + dt * (in - out) / area);
            }
        });
    }

    // bilinear query at world (x, z)
    void sample(float x, float z, float& waterDepth, float& iceThickness, float& absorbedWater) const {
        const float fx = (x - originX) / s.cellM - 0.5f, fz = (z - originZ) / s.cellM - 0.5f;
        const int i0 = int(std::floor(fx)), k0 = int(std::floor(fz));
        const float ax = fx - i0, az = fz - k0;
        waterDepth = iceThickness = absorbedWater = 0;
        if (i0 < 0 || k0 < 0 || i0 + 1 >= nx || k0 + 1 >= nz) return;
        auto bl = [&](const std::vector<float>& v) {
            return (v[idx(i0, k0)] * (1 - ax) + v[idx(i0 + 1, k0)] * ax) * (1 - az) + (v[idx(i0, k0 + 1)] * (1 - ax) + v[idx(i0 + 1, k0 + 1)] * ax) * az;
        };
        waterDepth = bl(depth); iceThickness = bl(ice); absorbedWater = bl(absorbed);
    }
    double totalWater() const { double t = 0; for (float d : depth) t += d; return t * s.cellM * s.cellM; }

private:
    template <class Fn> void parallel(int threads, Fn&& fn) {
        if (threads <= 1) { fn(0, nz); return; }
        std::vector<std::thread> pool;
        for (int t = 0; t < threads; ++t) pool.emplace_back([&, t] { fn(nz * t / threads, nz * (t + 1) / threads); });
        for (auto& th : pool) th.join();
    }
};

// Potential evaporation from open water (labelled engineering approximation of the Penman form): grows with air
// temperature, wind and absorbed sunlight; ~0.1-0.3 mm/h on a mild overcast day, ~0.5-1 mm/h in sun and wind.
inline float potentialEvaporationMps(float tempC, float windMs, float sunWm2, float relHumidity) {
    const float es = 0.6108f * std::exp(17.27f * tempC / (tempC + 237.3f));          // kPa saturation vapour pressure
    const float deficit = es * (1.0f - std::clamp(relHumidity, 0.0f, 1.0f));
    const float aero = (0.26f * (1.0f + 0.54f * windMs)) * deficit;                    // mm/day per kPa (Penman wind fn)
    const float rad = std::max(0.0f, sunWm2) * 0.0353f * 0.7f;                         // mm/day from absorbed radiation
    return (aero + rad) / 1000.0f / 86400.0f;
}

}  // namespace solum::matter::fluxter
