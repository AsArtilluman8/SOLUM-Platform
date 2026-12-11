// Lugh reflection probes: local, box-projected, GGX-prefiltered octahedral environment maps (octahedral instead of
// cubemaps: one 2D atlas holds every probe and roughness level; Filament's mobile feature level has no cubemap arrays).
// The cheap glossy-reflection path for SOLUM
// (SSR stays manual-only: it drops the owner's phone to 1–5 fps).
//
// In the host light lab (docs/research/LUGH_INTERIOR_LIGHT_PLAN.md), the restaurant's specular with these probes plus
// specular occlusion lands at x0.95–0.98 of the path-traced reference. Unshadowed sky specular indoors is x4–5.
//
// Fully automatic, no per-scene input:
//   placement  candidates on a grid over the bounds, `height` above the first floor found below the bounds' mid-height;
//              a candidate inside geometry (backface share > 25 %) is dropped
//   parallax   each probe's box comes from 6 axis rays (distance to the nearest wall, floor, ceiling)
//   capture    diffuse radiance at hits = albedo x (direct + probe-volume irradiance) / pi, sky on miss.
//              No specular in the capture: one-bounce glossy-in-glossy is the known limit of probes.
//   prefilter  level 0 = mirror; levels 1..L-1 = GGX roughness k/(L-1), importance sampled with N = V = R (split sum)
// Shading (CPU mirror of the shader): pick the nearest probe whose box contains p, intersect the reflection ray with
// the box, look up by the direction from the probe centre (Lagarde & Zanuttini 2012, "Local image-based lighting with
// parallax-corrected cubemaps"), and blend the two nearest roughness levels.
#pragma once
#include "SolumLughProbeVolume.h"

namespace solum::lugh {

struct ReflectionConfig {
    V3 lo, hi;
    float gridSpacing = 2.5f, height = 1.6f;
    int res = 64, levels = 5, captureSamples = 4, prefilterSamples = 96;
};

class ReflectionProbes {
public:
    struct Probe { V3 centre, bmin, bmax; std::vector<float> oct; };   // levels x res x res x RGB, octahedral

    explicit ReflectionProbes(const ReflectionConfig& c) : cfg_(c) {}
    const std::vector<Probe>& probes() const { return probes_; }

    void place(const RayScene& scene) {
        probes_.clear();
        for (float x = cfg_.lo.x + cfg_.gridSpacing * 0.5f; x < cfg_.hi.x; x += cfg_.gridSpacing)
            for (float z = cfg_.lo.z + cfg_.gridSpacing * 0.5f; z < cfg_.hi.z; z += cfg_.gridSpacing) {
                const V3 top{x, (cfg_.lo.y + cfg_.hi.y) * 0.5f, z}; RayHit h;
                if (!scene.closestHit(top, {0, -1, 0}, 1e3f, h)) continue;
                const V3 c{x, top.y - h.t + cfg_.height, z};
                int back = 0; const int N = 64;
                for (int i = 0; i < N; ++i) {   // fixed Fibonacci directions
                    const float zz = 1 - (2 * i + 1.f) / N, r = std::sqrt(1 - zz * zz), ph = i * 2.39996323f; RayHit g;
                    if (scene.closestHit(c, {r * std::cos(ph), zz, r * std::sin(ph)}, 1e3f, g) && g.backface) ++back;
                }
                if (back > N / 4) continue;
                Probe P; P.centre = c; const V3 ax[6] = {{1, 0, 0}, {-1, 0, 0}, {0, 1, 0}, {0, -1, 0}, {0, 0, 1}, {0, 0, -1}}; float dist[6];
                for (int a = 0; a < 6; ++a) { RayHit g; dist[a] = scene.closestHit(c, ax[a], 30, g) ? g.t : 30.f; }
                P.bmin = {c.x - dist[1], c.y - dist[3], c.z - dist[5]}; P.bmax = {c.x + dist[0], c.y + dist[2], c.z + dist[4]};
                P.oct.assign(size_t(cfg_.levels) * cfg_.res * cfg_.res * 3, 0.f);
                probes_.push_back(std::move(P));
            }
    }

    // capture work is split into jobs (probe x row band of 8 texel rows) so it can be spread over frames
    int jobCount() const { return int(probes_.size()) * ((cfg_.res + 7) / 8); }
    void runJob(int job, const RayScene& scene, const DirectLight& direct, const SkyRadiance& sky, const ProbeVolume* volume) {
        const int bands = (cfg_.res + 7) / 8, R = cfg_.res; Probe& P = probes_[size_t(job / bands)]; const int y0 = (job % bands) * 8;
        for (int y = y0; y < std::min(R, y0 + 8); ++y) for (int x = 0; x < R; ++x) {
            V3 acc; uint64_t seed = uint64_t(job) * 7919 + uint64_t(y) * R + x + 1;
            for (int s = 0; s < cfg_.captureSamples; ++s) {
                const V3 d = octDecode(((x + rnd(seed)) / R) * 2 - 1, ((y + rnd(seed)) / R) * 2 - 1); RayHit h; V3 L;
                if (!scene.closestHit(P.centre, d, 1e4f, h)) L = sky(d);
                else if (h.backface) L = {};
                else { const V3 hp = P.centre + d * h.t; V3 E = direct(hp, h.normal), Ei; if (volume && volume->irradiance(hp, h.normal, d, Ei)) E = E + Ei; L = h.diffuseAlbedo * E * (1 / kPi); }
                acc = acc + L * (1.f / cfg_.captureSamples);
            }
            float* c = texel(P, 0, x, y); c[0] = acc.x; c[1] = acc.y; c[2] = acc.z;
        }
    }
    // after all capture jobs of a probe: GGX-prefilter its roughness levels
    void prefilter(size_t probe) {
        Probe& P = probes_[probe]; const int R = cfg_.res;
        for (int lvl = 1; lvl < cfg_.levels; ++lvl) for (int y = 0; y < R; ++y) for (int x = 0; x < R; ++x) {
            const float rough = float(lvl) / (cfg_.levels - 1), a = rough * rough, a2 = a * a;
            const V3 n = octDecode(((x + 0.5f) / R) * 2 - 1, ((y + 0.5f) / R) * 2 - 1); V3 t, b; basis(n, t, b);
            V3 acc; float ws = 0; uint64_t seed = (probe * 131 + lvl) * 1000003 + uint64_t(y) * R + x + 1;
            for (int s = 0; s < cfg_.prefilterSamples; ++s) {
                const float u = rnd(seed), ph = 2 * kPi * rnd(seed), ct = std::sqrt((1 - u) / (1 + (a2 - 1) * u)), st = std::sqrt(std::max(0.f, 1 - ct * ct));
                const V3 h = normalize(t * (st * std::cos(ph)) + b * (st * std::sin(ph)) + n * ct);
                const V3 l = h * (2 * dot(n, h)) - n; const float NoL = dot(n, l); if (NoL <= 0) continue;
                acc = acc + fetch(P, 0, l) * NoL; ws += NoL;
            }
            acc = acc * (1 / std::max(1e-6f, ws)); float* c = texel(P, lvl, x, y); c[0] = acc.x; c[1] = acc.y; c[2] = acc.z;
        }
    }
    // GPU atlas: probe i occupies row i, roughness level l occupies column l; each tile (res+2)^2 with a mirrored
    // octahedral border for seamless bilinear filtering. RGB.
    void writeAtlas(std::vector<float>& rgb, int& w, int& h) const {
        const int k = cfg_.res, tile = k + 2; w = cfg_.levels * tile; h = int(probes_.size()) * tile; rgb.assign(size_t(w) * h * 3, 0.f);
        for (size_t i = 0; i < probes_.size(); ++i) for (int l = 0; l < cfg_.levels; ++l)
            for (int ty = -1; ty <= k; ++ty) for (int tx = -1; tx <= k; ++tx) {
                int sx = tx, sy = ty;
                if (sy < 0 || sy >= k) { sx = k - 1 - sx; sy = sy < 0 ? 0 : k - 1; }
                if (sx < 0 || sx >= k) { sy = k - 1 - sy; sx = sx < 0 ? 0 : k - 1; }
                sx = std::clamp(sx, 0, k - 1); sy = std::clamp(sy, 0, k - 1);
                const float* m = &probes_[i].oct[((size_t(l) * k + sy) * k + sx) * 3];
                float* o = &rgb[((size_t(i) * tile + ty + 1) * w + size_t(l) * tile + tx + 1) * 3]; o[0] = m[0]; o[1] = m[1]; o[2] = m[2];
            }
    }

    // prefiltered radiance for a dominant reflection direction R at p. false = p is in no probe box (caller decides
    // visibly, e.g. falls back to the probe volume irradiance, never to the unshadowed sky indoors)
    bool radiance(V3 p, V3 R, float roughness, V3& out) const {
        int best = -1; float bd = 1e30f;
        for (int i = 0; i < int(probes_.size()); ++i) {
            const Probe& P = probes_[size_t(i)];
            if (p.x < P.bmin.x || p.x > P.bmax.x || p.y < P.bmin.y || p.y > P.bmax.y || p.z < P.bmin.z || p.z > P.bmax.z) continue;
            const V3 dv = p - P.centre; const float d = dot(dv, dv); if (d < bd) { bd = d; best = i; }
        }
        if (best < 0) return false;
        const Probe& P = probes_[size_t(best)];
        float tmax = 1e30f; const float o[3] = {p.x, p.y, p.z}, r[3] = {R.x, R.y, R.z}, lo[3] = {P.bmin.x, P.bmin.y, P.bmin.z}, hi[3] = {P.bmax.x, P.bmax.y, P.bmax.z};
        for (int a = 0; a < 3; ++a) { if (std::fabs(r[a]) < 1e-6f) continue; tmax = std::min(tmax, std::max(0.f, ((r[a] > 0 ? hi[a] : lo[a]) - o[a]) / r[a])); }
        const V3 d = normalize(p + R * tmax - P.centre);
        const float lv = std::clamp(roughness, 0.f, 1.f) * (cfg_.levels - 1); const int l0 = int(lv), l1 = std::min(cfg_.levels - 1, l0 + 1); const float fl = lv - float(l0);
        out = fetch(P, l0, d) * (1 - fl) + fetch(P, l1, d) * fl; return true;
    }

private:
    ReflectionConfig cfg_;
    std::vector<Probe> probes_;
    static float rnd(uint64_t& s) { s ^= s << 13; s ^= s >> 7; s ^= s << 17; return float((s >> 40) & 0xFFFFFF) / 16777216.f; }
    static void basis(V3 n, V3& t, V3& b) {
        const V3 a = std::fabs(n.x) > 0.9f ? V3{0, 1, 0} : V3{1, 0, 0};
        t = normalize(V3{a.y * n.z - a.z * n.y, a.z * n.x - a.x * n.z, a.x * n.y - a.y * n.x}); b = {n.y * t.z - n.z * t.y, n.z * t.x - n.x * t.z, n.x * t.y - n.y * t.x};
    }
    float* texel(Probe& P, int lvl, int x, int y) { const int R = cfg_.res; return &P.oct[((size_t(lvl) * R + y) * R + x) * 3]; }
    V3 fetch(const Probe& P, int lvl, V3 d) const {   // bilinear in the octahedral map (edge clamp; the GPU atlas has borders)
        float u, v; octEncode(d, u, v); const int R = cfg_.res;
        const float fx = (u * 0.5f + 0.5f) * R - 0.5f, fy = (v * 0.5f + 0.5f) * R - 0.5f; const int x0 = int(std::floor(fx)), y0 = int(std::floor(fy));
        const float wx = fx - x0, wy = fy - y0; V3 acc;
        for (int k = 0; k < 4; ++k) {
            const int x = std::clamp(x0 + (k & 1), 0, R - 1), y = std::clamp(y0 + (k >> 1), 0, R - 1);
            const float w = ((k & 1) ? wx : 1 - wx) * ((k >> 1) ? wy : 1 - wy);
            const float* c = &P.oct[((size_t(lvl) * R + y) * R + x) * 3]; acc = acc + V3{c[0], c[1], c[2]} * w;
        }
        return acc;
    }
};

}  // namespace solum::lugh
