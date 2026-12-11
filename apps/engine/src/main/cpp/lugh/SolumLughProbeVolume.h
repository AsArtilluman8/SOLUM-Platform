// Lugh probe volume: dynamic diffuse global illumination for SOLUM (DDGI after Majercik, Guertin, Nowrouzezahrai,
// McGuire 2019, "Dynamic Diffuse Global Illumination with Ray-Traced Irradiance Fields", JCGT 8(2)).
//
// Chosen by the host light lab (tools/anvil_light, docs/research/LUGH_INTERIOR_LIGHT_PLAN.md): on the restaurant this
// model lands within 3–6 % of an unbiased path-traced reference, while the unshadowed sky IBL is 13–21x too bright.
//
// What it does: a grid of probes. Each probe stores an octahedral irradiance map and the first two moments of the hit
// distance; shading interpolates the 8 surrounding probes with a Chebyshev visibility test, so light does not leak
// through walls. Bounces accumulate over updates (hit radiance reads the volume itself). Updates are incremental: the
// caller gives a ray budget per call, and a scheduler picks probes (round robin by default; priority hooks for the
// perception "eyes": near the camera, in view, around a changed light).
//
// Lugh owns no geometry and no lights. The caller supplies:
//   RayScene      closest-hit rays (runtime: a Jolt collision-world adapter; host tests: the lab BVH)
//   DirectLight   shadowed direct irradiance at a point (the engine's light list)
//   SkyRadiance   radiance of rays that escape (Orrery sky)
// Constants taken from the paper: normal/view bias 0.2/0.8 x 0.3 x spacing, depth sharpness 50, weight crush below 0.2,
// hysteresis 0.97. Resolutions and spacing are config, not scene-tuned values.
#pragma once
#include <algorithm>
#include <cmath>
#include <cstdint>
#include <deque>
#include <functional>
#include <vector>

namespace solum::lugh {

struct V3 { float x = 0, y = 0, z = 0; };
inline V3 operator+(V3 a, V3 b) { return {a.x + b.x, a.y + b.y, a.z + b.z}; }
inline V3 operator-(V3 a, V3 b) { return {a.x - b.x, a.y - b.y, a.z - b.z}; }
inline V3 operator*(V3 a, float s) { return {a.x * s, a.y * s, a.z * s}; }
inline V3 operator*(V3 a, V3 b) { return {a.x * b.x, a.y * b.y, a.z * b.z}; }
inline float dot(V3 a, V3 b) { return a.x * b.x + a.y * b.y + a.z * b.z; }
inline V3 normalize(V3 a) { const float l = std::sqrt(dot(a, a)); return l > 0 ? a * (1 / l) : a; }
constexpr float kPi = 3.14159265f;

struct RayHit {
    float t = 0;
    V3 normal;            // geometric normal, facing the ray origin unless backface
    V3 diffuseAlbedo;     // linear, (1 - metallic) x base colour
    bool backface = false;
};
struct RayScene {
    virtual ~RayScene() = default;
    virtual bool closestHit(V3 origin, V3 dir, float tMax, RayHit& hit) const = 0;
};
using DirectLight = std::function<V3(V3 p, V3 n)>;   // irradiance E (shadowed), W/m^2-like units of the caller
using SkyRadiance = std::function<V3(V3 dir)>;

struct VolumeConfig {
    V3 lo, hi;                 // world bounds to cover
    float spacing = 0.35f;     // metres between probes
    int raysPerProbe = 128;
    float hysteresis = 0.97f;  // per-update blend toward the old value (paper default); first update replaces
    float invalidBackfaceShare = 0.25f;
};

// octahedral mapping (Cigolle et al. 2014), u,v in [-1,1]
inline V3 octDecode(float u, float v) {
    V3 n{u, v, 1 - std::fabs(u) - std::fabs(v)};
    if (n.z < 0) { const float x = (1 - std::fabs(n.y)) * (n.x >= 0 ? 1.f : -1.f), y = (1 - std::fabs(n.x)) * (n.y >= 0 ? 1.f : -1.f); n.x = x; n.y = y; }
    return normalize(n);
}
inline void octEncode(V3 n, float& u, float& v) {
    const float s = std::fabs(n.x) + std::fabs(n.y) + std::fabs(n.z); u = n.x / s; v = n.y / s;
    if (n.z < 0) { const float x = (1 - std::fabs(v)) * (u >= 0 ? 1.f : -1.f), y = (1 - std::fabs(u)) * (v >= 0 ? 1.f : -1.f); u = x; v = y; }
}

class ProbeVolume {
public:
    static constexpr int kIrr = 8, kDep = 16;   // interior texels per probe (atlas adds a 1-texel border)

    explicit ProbeVolume(const VolumeConfig& c) : cfg_(c) {
        nx_ = int((c.hi.x - c.lo.x) / c.spacing) + 2; ny_ = int((c.hi.y - c.lo.y) / c.spacing) + 2; nz_ = int((c.hi.z - c.lo.z) / c.spacing) + 2;
        const size_t n = count();
        irr_.assign(n * kIrr * kIrr * 3, 0.f); dep_.assign(n * kDep * kDep * 2, 0.f);
        state_.assign(n, kUnseen); next_ = 0;
        // fixed spherical Fibonacci set; each update applies a fresh random rotation (paper: avoids banding)
        dirs_.resize(size_t(c.raysPerProbe));
        for (int i = 0; i < c.raysPerProbe; ++i) {
            const float z = 1 - (2 * i + 1.f) / c.raysPerProbe, r = std::sqrt(std::max(0.f, 1 - z * z)), ph = i * 2.39996323f;
            dirs_[size_t(i)] = {r * std::cos(ph), r * std::sin(ph), z};
        }
    }
    // warm-up (level load) uses 0 so each sweep fully replaces; per-frame updates use the paper's 0.97
    void setHysteresis(float h) { cfg_.hysteresis = h; }
    size_t count() const { return size_t(nx_) * ny_ * nz_; }
    int nx() const { return nx_; } int ny() const { return ny_; } int nz() const { return nz_; }
    V3 probePosition(size_t id) const {
        const int x = int(id % nx_), y = int((id / nx_) % ny_), z = int(id / (size_t(nx_) * ny_));
        return cfg_.lo + V3{float(x), float(y), float(z)} * cfg_.spacing;
    }
    bool valid(size_t id) const { return state_[id] == kValid; }
    bool seen(size_t id) const { return state_[id] != kUnseen; }

    // priority hook: these probes are updated before the round robin continues (e.g. near the camera, after a light
    // change). Duplicates are fine.
    void prioritize(const std::vector<size_t>& ids) { for (size_t id : ids) if (id < count()) queue_.push_back(id); }
    void prioritizeBox(V3 lo, V3 hi) {
        for (size_t id = 0; id < count(); ++id) { const V3 p = probePosition(id); if (p.x >= lo.x && p.x <= hi.x && p.y >= lo.y && p.y <= hi.y && p.z >= lo.z && p.z <= hi.z) queue_.push_back(id); }
    }

    // spend about `rayBudget` rays; returns the number of probes updated. Not thread-safe with sample() on the same
    // probes; the runtime double-buffers the atlas upload.
    int update(const RayScene& scene, const DirectLight& direct, const SkyRadiance& sky, int rayBudget) {
        int done = 0;
        std::vector<V3> L(dirs_.size()); std::vector<float> dist(dirs_.size()); std::vector<V3> d(dirs_.size());
        while (rayBudget >= int(dirs_.size())) {
            size_t id;
            if (!queue_.empty()) { id = queue_.front(); queue_.pop_front(); }
            else { id = next_; next_ = (next_ + 1) % count(); }
            updateProbe(id, scene, direct, sky, L, dist, d);
            rayBudget -= int(dirs_.size()); ++done; ++frame_;
        }
        return done;
    }

    // irradiance E at p with normal n seen from direction view (camera -> p). Returns false when no valid probe covers p
    // (the caller must show that, never substitute a constant).
    bool irradiance(V3 p, V3 n, V3 view, V3& E) const {
        const V3 pb = p + (n * 0.2f + view * -0.8f) * (0.3f * cfg_.spacing);
        const V3 q = (pb - cfg_.lo) * (1 / cfg_.spacing);
        const int ix = int(std::floor(q.x)), iy = int(std::floor(q.y)), iz = int(std::floor(q.z));
        const float fx = q.x - ix, fy = q.y - iy, fz = q.z - iz;
        V3 acc; float W = 0;
        for (int c = 0; c < 8; ++c) {
            const int x = ix + (c & 1), y = iy + ((c >> 1) & 1), z = iz + ((c >> 2) & 1);
            if (x < 0 || y < 0 || z < 0 || x >= nx_ || y >= ny_ || z >= nz_) continue;
            const size_t id = (size_t(z) * ny_ + y) * nx_ + x; if (state_[id] != kValid) continue;
            const V3 pp = probePosition(id), dirTo = normalize(pp - p);
            float w = (dot(dirTo, n) + 1) * 0.5f; w = w * w + 0.2f;   // smooth backface
            const V3 pr = pb - pp; const float dl = std::sqrt(dot(pr, pr)); const V3 dd = dl > 1e-5f ? pr * (1 / dl) : n;
            float m[2]; sampleOct(&dep_[id * kDep * kDep * 2], kDep, 2, dd, m);
            if (dl > m[0]) { const float var = std::fabs(m[1] - m[0] * m[0]), t = dl - m[0]; float ch = var / (var + t * t); ch = std::max(ch * ch * ch, 0.f); w *= std::max(0.05f, ch); }
            w = std::max(1e-6f, w); if (w < 0.2f) w *= w * w / (0.2f * 0.2f);
            w *= ((c & 1) ? fx : 1 - fx) * (((c >> 1) & 1) ? fy : 1 - fy) * (((c >> 2) & 1) ? fz : 1 - fz);
            float e[3]; sampleOct(&irr_[id * kIrr * kIrr * 3], kIrr, 3, n, e);
            acc = acc + V3{e[0], e[1], e[2]} * w; W += w;
        }
        if (W <= 1e-8f) return false;
        E = acc * (kPi / W);   // stored texels are the cosine-weighted mean radiance = E / pi
        return true;
    }

    // GPU atlas: probe id -> tile (id % tilesPerRow, id / tilesPerRow), square-ish so it stays under mobile texture limits
    // (26k probes at 16x16 depth = 2916^2). Each tile is (k+2)^2 with a mirrored octahedral border, so hardware bilinear
    // filtering is seamless (Majercik 2019, Fig. 4). Irradiance RGB, depth RG (mean, mean^2).
    // RGBA: rgb = cosine-weighted mean radiance (E/pi), a = 1 for a valid probe, 0 for one inside geometry or never updated
    void writeIrradianceAtlas(std::vector<float>& rgba, int& w, int& h) const {
        std::vector<float> rgb; writeAtlas(irr_, kIrr, 3, rgb, w, h); rgba.assign(size_t(w) * h * 4, 0.f);
        const int tile = kIrr + 2, cols = tilesPerRow();
        for (int y = 0; y < h; ++y) for (int x = 0; x < w; ++x) {
            const size_t id = size_t(y / tile) * cols + size_t(x / tile); float* o = &rgba[(size_t(y) * w + x) * 4]; const float* i = &rgb[(size_t(y) * w + x) * 3];
            o[0] = i[0]; o[1] = i[1]; o[2] = i[2]; o[3] = id < count() && state_[id] == kValid ? 1.f : 0.f;
        }
    }
    const VolumeConfig& config() const { return cfg_; }
    void writeDepthAtlas(std::vector<float>& rg, int& w, int& h) const { writeAtlas(dep_, kDep, 2, rg, w, h); }
    int tilesPerRow() const { return int(std::ceil(std::sqrt(double(count())))); }

private:
    enum : uint8_t { kUnseen = 0, kValid = 1, kInvalid = 2 };
    VolumeConfig cfg_;
    int nx_ = 0, ny_ = 0, nz_ = 0;
    std::vector<float> irr_, dep_;
    std::vector<uint8_t> state_;
    std::vector<V3> dirs_;
    std::deque<size_t> queue_;
    size_t next_ = 0; uint64_t frame_ = 1;

    static float hashU(uint64_t x) { x ^= x >> 33; x *= 0xff51afd7ed558ccdull; x ^= x >> 33; x *= 0xc4ceb9fe1a85ec53ull; x ^= x >> 33; return float(x >> 40) / 16777216.f; }
    // random rotation (uniform quaternion, Shoemake)
    static void randomRotation(uint64_t seed, float m[9]) {
        const float u1 = hashU(seed), u2 = hashU(seed + 1), u3 = hashU(seed + 2);
        const float a = std::sqrt(1 - u1), b = std::sqrt(u1);
        const float qx = a * std::sin(2 * kPi * u2), qy = a * std::cos(2 * kPi * u2), qz = b * std::sin(2 * kPi * u3), qw = b * std::cos(2 * kPi * u3);
        m[0] = 1 - 2 * (qy * qy + qz * qz); m[1] = 2 * (qx * qy - qz * qw); m[2] = 2 * (qx * qz + qy * qw);
        m[3] = 2 * (qx * qy + qz * qw); m[4] = 1 - 2 * (qx * qx + qz * qz); m[5] = 2 * (qy * qz - qx * qw);
        m[6] = 2 * (qx * qz - qy * qw); m[7] = 2 * (qy * qz + qx * qw); m[8] = 1 - 2 * (qx * qx + qy * qy);
    }
    static void sampleOct(const float* map, int R, int C, V3 dir, float* out) {
        float u, v; octEncode(dir, u, v);
        const float fx = (u * 0.5f + 0.5f) * R - 0.5f, fy = (v * 0.5f + 0.5f) * R - 0.5f;
        const int x0 = int(std::floor(fx)), y0 = int(std::floor(fy)); const float ax = fx - x0, ay = fy - y0;
        for (int c = 0; c < C; ++c) out[c] = 0;
        for (int k = 0; k < 4; ++k) {
            const int x = std::clamp(x0 + (k & 1), 0, R - 1), y = std::clamp(y0 + (k >> 1), 0, R - 1);
            const float w = ((k & 1) ? ax : 1 - ax) * ((k >> 1) ? ay : 1 - ay);
            for (int c = 0; c < C; ++c) out[c] += w * map[(y * R + x) * C + c];
        }
    }
    void updateProbe(size_t id, const RayScene& scene, const DirectLight& direct, const SkyRadiance& sky,
                     std::vector<V3>& L, std::vector<float>& dist, std::vector<V3>& d) {
        const V3 p = probePosition(id); float rot[9]; randomRotation(frame_ * 0x9E3779B97F4A7C15ull + id, rot);
        const float maxD = 1.5f * cfg_.spacing * 1.7320508f; int back = 0;
        for (size_t i = 0; i < dirs_.size(); ++i) {
            const V3 s = dirs_[i]; d[i] = {rot[0] * s.x + rot[1] * s.y + rot[2] * s.z, rot[3] * s.x + rot[4] * s.y + rot[5] * s.z, rot[6] * s.x + rot[7] * s.y + rot[8] * s.z};
            RayHit h;
            if (!scene.closestHit(p, d[i], 1e4f, h)) { L[i] = sky(d[i]); dist[i] = maxD; continue; }
            dist[i] = std::min(h.t, maxD);
            if (h.backface) { ++back; L[i] = {}; dist[i] = h.t * 0.2f; continue; }
            const V3 hp = p + d[i] * h.t; V3 E = direct(hp, h.normal), Ei;
            if (irradiance(hp, h.normal, d[i], Ei)) E = E + Ei;   // previous state of the volume = one more bounce
            L[i] = h.diffuseAlbedo * E * (1 / kPi);
        }
        const bool first = state_[id] == kUnseen;
        state_[id] = back > int(cfg_.invalidBackfaceShare * dirs_.size()) ? kInvalid : kValid;
        const float keep = first ? 0.f : cfg_.hysteresis;   // NB: an invalid probe keeps updating (lights may move)
        float* ir = &irr_[id * kIrr * kIrr * 3];
        for (int ty = 0; ty < kIrr; ++ty) for (int tx = 0; tx < kIrr; ++tx) {
            const V3 td = octDecode(((tx + 0.5f) / kIrr) * 2 - 1, ((ty + 0.5f) / kIrr) * 2 - 1); V3 a; float ws = 0;
            for (size_t i = 0; i < dirs_.size(); ++i) { const float w = dot(td, d[i]); if (w <= 0) continue; a = a + L[i] * w; ws += w; }
            a = a * (1 / std::max(1e-6f, ws)); float* o = &ir[(ty * kIrr + tx) * 3];
            o[0] = keep * o[0] + (1 - keep) * a.x; o[1] = keep * o[1] + (1 - keep) * a.y; o[2] = keep * o[2] + (1 - keep) * a.z;
        }
        float* dp = &dep_[id * kDep * kDep * 2];
        for (int ty = 0; ty < kDep; ++ty) for (int tx = 0; tx < kDep; ++tx) {
            const V3 td = octDecode(((tx + 0.5f) / kDep) * 2 - 1, ((ty + 0.5f) / kDep) * 2 - 1); float m1 = 0, m2 = 0, ws = 0;
            for (size_t i = 0; i < dirs_.size(); ++i) {
                float w = dot(td, d[i]); if (w <= 0.55f) continue;   // w^50 < 1e-13 below this
                float w2 = w * w, w16 = w2 * w2; w16 *= w16; w16 *= w16; w = w16 * w16 * w16 * w2;   // w^50 (depth sharpness)
                m1 += w * dist[i]; m2 += w * dist[i] * dist[i]; ws += w;
            }
            float* o = &dp[(ty * kDep + tx) * 2]; const float a = ws > 0 ? m1 / ws : maxD, b = ws > 0 ? m2 / ws : maxD * maxD;
            o[0] = keep * o[0] + (1 - keep) * a; o[1] = keep * o[1] + (1 - keep) * b;
        }
    }
    void writeAtlas(const std::vector<float>& src, int k, int C, std::vector<float>& out, int& w, int& h) const {
        const int tile = k + 2, cols = tilesPerRow(), rows = int((count() + size_t(cols) - 1) / size_t(cols));
        w = cols * tile; h = rows * tile; out.assign(size_t(w) * h * C, 0.f);
        for (size_t id = 0; id < count(); ++id) {
            const int col = int(id % size_t(cols)), row = int(id / size_t(cols));
            const float* m = &src[id * k * k * C];
            for (int ty = -1; ty <= k; ++ty) for (int tx = -1; tx <= k; ++tx) {
                // octahedral border: mirror across the edge (Majercik 2019, Fig. 4)
                int sx = tx, sy = ty;
                if (sy < 0 || sy >= k) { sx = k - 1 - sx; sy = sy < 0 ? 0 : k - 1; }
                if (sx < 0 || sx >= k) { sy = k - 1 - sy; sx = sx < 0 ? 0 : k - 1; }
                sx = std::clamp(sx, 0, k - 1); sy = std::clamp(sy, 0, k - 1);
                float* o = &out[((size_t(row) * tile + ty + 1) * w + size_t(col) * tile + tx + 1) * C];
                for (int c = 0; c < C; ++c) o[c] = m[(sy * k + sx) * C + c];
            }
        }
    }
};

}  // namespace solum::lugh
