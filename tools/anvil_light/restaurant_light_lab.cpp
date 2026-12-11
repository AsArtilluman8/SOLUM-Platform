// SOLUM light lab (Lugh experiments, host CPU): one restaurant frame rendered by
//   REF  path-traced reference (direct with shadows + 3 diffuse bounces + sky through openings)
//   V0   current SOLUM model: shadowed direct + unshadowed sky IBL (Filament irradianceSH, no occlusion)
//   V1   V0 x ray-traced AO (0.6 m): upper bound of what GTAO can give
//   V2   shadowed direct + DDGI-like probe grid (L1 SH irradiance, 2 update passes = 2 bounces, backface probe
//        classification, facing weights, ray visibility = upper bound of DDGI depth-moment visibility)
//   V3   V2 x AO
// All variants share the same primary samples, so differences are the indirect model only.
// Simplifications (labelled, same for all variants): diffuse only, per-material mean albedo, geometric normals,
// glass passes light, sky radiance = Filament SH of the HDRI (irradiance-filtered, rotation unverified), rect
// lights as point Lambertian emitters.
//
// usage: restaurant_light_lab <in.txt> <scene.bin> <cam> <W> <spp> <out.bin> [probes.bin] [clampLum] [refCache.bin]
// refCache: an earlier output of the same camera/size; its REF (0) and sky mask (6) are reused and the path tracer is skipped
// (the reference only changes with the scene, not with the approximations), so an approximation edit costs seconds.
// clampLum > 0: per-sample luminance cap on the REF indirect path (firefly clamp, the UE path tracer's MaxPathIntensity
// idea; slightly biased, labelled). Output image 6 = sky mask (primary ray missed).
#include <algorithm>
#include <atomic>
#include <chrono>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <memory>
#include <cstdlib>
#include <fstream>
#include <string>
#include <thread>
#include <vector>
#include "../../apps/engine/src/main/cpp/lugh/SolumLughReflectionProbes.h"

struct V3 { float x, y, z; };
static inline V3 operator+(V3 a, V3 b) { return {a.x + b.x, a.y + b.y, a.z + b.z}; }
static inline V3 operator-(V3 a, V3 b) { return {a.x - b.x, a.y - b.y, a.z - b.z}; }
static inline V3 operator*(V3 a, float s) { return {a.x * s, a.y * s, a.z * s}; }
static inline V3 operator*(V3 a, V3 b) { return {a.x * b.x, a.y * b.y, a.z * b.z}; }
static inline float dot(V3 a, V3 b) { return a.x * b.x + a.y * b.y + a.z * b.z; }
static inline V3 cross(V3 a, V3 b) { return {a.y * b.z - a.z * b.y, a.z * b.x - a.x * b.z, a.x * b.y - a.y * b.x}; }
static inline V3 norm(V3 a) { float l = std::sqrt(dot(a, a)); return l > 0 ? a * (1 / l) : a; }
static inline float comp(V3 a, int i) { return i == 0 ? a.x : i == 1 ? a.y : a.z; }
static const float PI = 3.14159265f;

// ---------------- scene ----------------
enum Kind { OPAQUE = 0, GLASS = 1, HIDDEN = 2 };
struct Mat { V3 albedo; int kind; float rough = -1, metal = 0; bool spec() const { return rough >= 0; } };
struct Light { int type; V3 col, pos, fwd; float I, R, cosIn, cosOut; };   // type 0 dir, 1 point, 2 spot, 3 rect
struct Cam { V3 eye, fwd, up; float hfov, aspect; std::string label; };
static std::vector<Mat> mats; static std::vector<Light> lights; static std::vector<Cam> cams; static float sh[9][3];
static float skyScale = 1.0f;      // sky radiance used for LIGHTING (UE: dome emissive x SkyLight Intensity)
static float skyViewScale = -1.f;  // sky seen directly by the camera (UE: dome emissive); <0 = same as skyScale

struct Tri { V3 a, e1, e2; };
static std::vector<Tri> tris; static std::vector<uint8_t> tkind; static std::vector<uint16_t> tmat;

struct Node { float bmin[3], bmax[3]; int32_t left, count; };   // count>0: leaf, left = first index
static std::vector<Node> nodes; static std::vector<int32_t> idx;

static void buildBVH() {
    const int n = int(tris.size());
    idx.resize(n); std::vector<V3> cen(n), lo(n), hi(n);
    for (int i = 0; i < n; ++i) {
        idx[i] = i; const Tri& t = tris[i]; V3 b = t.a + t.e1, c = t.a + t.e2;
        lo[i] = {std::min({t.a.x, b.x, c.x}), std::min({t.a.y, b.y, c.y}), std::min({t.a.z, b.z, c.z})};
        hi[i] = {std::max({t.a.x, b.x, c.x}), std::max({t.a.y, b.y, c.y}), std::max({t.a.z, b.z, c.z})};
        cen[i] = (lo[i] + hi[i]) * 0.5f;
    }
    nodes.reserve(size_t(n) / 2);
    struct Job { int node, first, count; };
    std::vector<Job> st; nodes.push_back({}); st.push_back({0, 0, n});
    while (!st.empty()) {
        Job j = st.back(); st.pop_back();
        Node& nd = nodes[j.node];
        float bl[3] = {1e30f, 1e30f, 1e30f}, bh[3] = {-1e30f, -1e30f, -1e30f}, cl[3] = {1e30f, 1e30f, 1e30f}, ch[3] = {-1e30f, -1e30f, -1e30f};
        for (int k = j.first; k < j.first + j.count; ++k) {
            int i = idx[k];
            for (int a = 0; a < 3; ++a) {
                bl[a] = std::min(bl[a], comp(lo[i], a)); bh[a] = std::max(bh[a], comp(hi[i], a));
                cl[a] = std::min(cl[a], comp(cen[i], a)); ch[a] = std::max(ch[a], comp(cen[i], a));
            }
        }
        for (int a = 0; a < 3; ++a) { nd.bmin[a] = bl[a]; nd.bmax[a] = bh[a]; }
        if (j.count <= 4) { nd.left = j.first; nd.count = j.count; continue; }
        // binned SAH
        const int NB = 12; int bestA = -1, bestB = 0; float bestC = 1e30f;
        for (int a = 0; a < 3; ++a) {
            float ext = ch[a] - cl[a]; if (ext < 1e-6f) continue;
            int cnt[NB] = {}; float blo[NB][3], bhi[NB][3];
            for (int b = 0; b < NB; ++b) for (int c = 0; c < 3; ++c) { blo[b][c] = 1e30f; bhi[b][c] = -1e30f; }
            for (int k = j.first; k < j.first + j.count; ++k) {
                int i = idx[k]; int b = std::min(NB - 1, int(NB * (comp(cen[i], a) - cl[a]) / ext)); cnt[b]++;
                for (int c = 0; c < 3; ++c) { blo[b][c] = std::min(blo[b][c], comp(lo[i], c)); bhi[b][c] = std::max(bhi[b][c], comp(hi[i], c)); }
            }
            auto area = [](const float* l, const float* h) { float d0 = h[0] - l[0], d1 = h[1] - l[1], d2 = h[2] - l[2]; return d0 < 0 ? 0.f : d0 * d1 + d1 * d2 + d2 * d0; };
            float rA[NB]; int rN[NB]; float l[3] = {1e30f, 1e30f, 1e30f}, h[3] = {-1e30f, -1e30f, -1e30f}; int nn = 0;
            for (int b = NB - 1; b > 0; --b) { nn += cnt[b]; for (int c = 0; c < 3; ++c) { l[c] = std::min(l[c], blo[b][c]); h[c] = std::max(h[c], bhi[b][c]); } rA[b] = area(l, h); rN[b] = nn; }
            float L[3] = {1e30f, 1e30f, 1e30f}, H[3] = {-1e30f, -1e30f, -1e30f}; nn = 0;
            for (int b = 0; b < NB - 1; ++b) {
                nn += cnt[b]; for (int c = 0; c < 3; ++c) { L[c] = std::min(L[c], blo[b][c]); H[c] = std::max(H[c], bhi[b][c]); }
                if (nn == 0 || rN[b + 1] == 0) continue;
                float cst = area(L, H) * nn + rA[b + 1] * rN[b + 1];
                if (cst < bestC) { bestC = cst; bestA = a; bestB = b; }
            }
        }
        int mid;
        if (bestA < 0) mid = j.first + j.count / 2;
        else {
            float ext = ch[bestA] - cl[bestA];
            auto it = std::partition(idx.begin() + j.first, idx.begin() + j.first + j.count, [&](int i) {
                return std::min(NB - 1, int(NB * (comp(cen[i], bestA) - cl[bestA]) / ext)) <= bestB; });
            mid = int(it - idx.begin());
            if (mid == j.first || mid == j.first + j.count) mid = j.first + j.count / 2;
        }
        int L = int(nodes.size()); nodes.push_back({}); nodes.push_back({});
        nodes[j.node].left = L; nodes[j.node].count = 0;
        st.push_back({L, j.first, mid - j.first}); st.push_back({L + 1, mid, j.first + j.count - mid});
    }
    // reorder triangles for locality
    std::vector<Tri> t2(n); std::vector<uint8_t> k2(n); std::vector<uint16_t> m2(n);
    for (int i = 0; i < n; ++i) { t2[i] = tris[idx[i]]; k2[i] = tkind[idx[i]]; m2[i] = tmat[idx[i]]; }
    tris.swap(t2); tkind.swap(k2); tmat.swap(m2);
}

static inline bool boxHit(const Node& n, V3 o, V3 inv, float tmax, float& tn) {
    float t0 = 0, t1 = tmax;
    for (int a = 0; a < 3; ++a) {
        float oa = comp(o, a), ia = comp(inv, a);
        float ta = (n.bmin[a] - oa) * ia, tb = (n.bmax[a] - oa) * ia;
        if (ta > tb) std::swap(ta, tb);
        t0 = std::max(t0, ta); t1 = std::min(t1, tb);
        if (t0 > t1) return false;
    }
    tn = t0; return true;
}
// skipMask: bit k set -> triangles of kind k are transparent for this ray. anyHit: shadow rays
static inline int trace(V3 o, V3 d, float tmax, unsigned skipMask, bool anyHit, float& tOut) {
    V3 inv = {1 / (std::fabs(d.x) > 1e-12f ? d.x : 1e-12f), 1 / (std::fabs(d.y) > 1e-12f ? d.y : 1e-12f), 1 / (std::fabs(d.z) > 1e-12f ? d.z : 1e-12f)};
    int st[96]; int sp = 0; st[sp++] = 0; int hit = -1; float best = tmax;
    while (sp) {
        const Node& n = nodes[st[--sp]]; float tn;
        if (!boxHit(n, o, inv, best, tn)) continue;
        if (n.count > 0) {
            for (int k = n.left; k < n.left + n.count; ++k) {
                if (skipMask & (1u << tkind[k])) continue;
                const Tri& t = tris[k];
                V3 p = cross(d, t.e2); float det = dot(t.e1, p);
                if (std::fabs(det) < 1e-12f) continue;
                float id = 1 / det; V3 s = o - t.a; float u = dot(s, p) * id; if (u < 0 || u > 1) continue;
                V3 q = cross(s, t.e1); float v = dot(d, q) * id; if (v < 0 || u + v > 1) continue;
                float tt = dot(t.e2, q) * id;
                if (tt > 1e-4f && tt < best) { best = tt; hit = k; if (anyHit) { tOut = tt; return k; } }
            }
        } else {
            const Node& a = nodes[n.left]; const Node& b = nodes[n.left + 1]; float ta, tb;
            bool ha = boxHit(a, o, inv, best, ta), hb = boxHit(b, o, inv, best, tb);
            if (ha && hb) { if (ta < tb) { st[sp++] = n.left + 1; st[sp++] = n.left; } else { st[sp++] = n.left; st[sp++] = n.left + 1; } }
            else if (ha) st[sp++] = n.left; else if (hb) st[sp++] = n.left + 1;
        }
    }
    tOut = best; return hit;
}
static const unsigned CAMERA_SKIP = (1u << GLASS) | (1u << HIDDEN), LIGHT_SKIP = (1u << GLASS);

// ---------------- sampling ----------------
struct Rng { uint64_t s; float next() { s ^= s << 13; s ^= s >> 7; s ^= s << 17; return float((s >> 40) & 0xFFFFFF) / 16777216.0f; } };
static inline void basis(V3 n, V3& t, V3& b) { V3 a = std::fabs(n.x) > 0.9f ? V3{0, 1, 0} : V3{1, 0, 0}; t = norm(cross(a, n)); b = cross(n, t); }
static inline V3 cosSample(V3 n, Rng& r) {
    float u = r.next(), v = r.next(), rr = std::sqrt(u), ph = 2 * PI * v; V3 t, b; basis(n, t, b);
    return norm(t * (rr * std::cos(ph)) + b * (rr * std::sin(ph)) + n * std::sqrt(std::max(0.0f, 1 - u)));
}
static inline V3 sphereSample(Rng& r) { float z = 1 - 2 * r.next(), ph = 2 * PI * r.next(), s = std::sqrt(std::max(0.f, 1 - z * z)); return {s * std::cos(ph), z, s * std::sin(ph)}; }

// Filament irradianceSH (pre-scaled: result = E/pi), used here as the sky radiance in direction d (labelled)
static inline V3 skySH(V3 n) {
    float b[9] = {1, n.y, n.z, n.x, n.y * n.x, n.y * n.z, 3 * n.z * n.z - 1, n.z * n.x, n.x * n.x - n.y * n.y};
    V3 r{0, 0, 0}; for (int i = 0; i < 9; ++i) r = r + V3{sh[i][0], sh[i][1], sh[i][2]} * b[i];
    return V3{std::max(0.f, r.x), std::max(0.f, r.y), std::max(0.f, r.z)} * skyScale;
}

// direct irradiance at p (normal n) from all UE lights, with ray-traced shadows
static V3 directE(V3 p, V3 n) {
    V3 E{0, 0, 0}; V3 o = p + n * 2e-3f;
    for (const Light& L : lights) {
        if (L.type == 0) {
            V3 l = L.fwd * -1.f; float c = dot(n, l); if (c <= 0) continue; float t;
            if (trace(o, l, 1e4f, LIGHT_SKIP, true, t) >= 0) continue;
            E = E + L.col * (L.I * c);
        } else {
            V3 dv = L.pos - p; float d2 = dot(dv, dv), d = std::sqrt(d2); if (L.R > 0 && d > L.R) continue;
            V3 l = dv * (1 / d); float c = dot(n, l); if (c <= 0) continue;
            float att = 1, ca = dot(l * -1.f, L.fwd);
            if (L.type == 2) { float t = std::clamp((ca - L.cosOut) / std::max(1e-4f, L.cosIn - L.cosOut), 0.f, 1.f); att = t * t; }
            if (L.type == 3) att = std::max(0.f, ca);
            if (att <= 0) continue;
            float win = 1; if (L.R > 0) { float q = d / L.R; win = std::clamp(1 - q * q * q * q, 0.f, 1.f); win *= win; }
            float t; if (trace(o, l, d - 4e-3f, LIGHT_SKIP, true, t) >= 0) continue;
            E = E + L.col * (L.I * att * win * c / std::max(d2, 1e-4f));
        }
    }
    return E;
}

struct Hit { bool ok; V3 p, n; V3 rho; bool back; int mi; };
static Hit shade(V3 o, V3 d, unsigned skip) {
    float t; int k = trace(o, d, 1e4f, skip, false, t); Hit h{}; if (k < 0) return h;
    const Tri& tr = tris[k]; V3 n = norm(cross(tr.e1, tr.e2)); h.back = dot(n, d) > 0; if (h.back) n = n * -1.f;
    h.ok = true; h.p = o + d * t; h.n = n; h.mi = tmat[k]; h.rho = mats[h.mi].albedo; return h;
}

// path-traced incoming radiance along (o,d), depth bounces left
static V3 radiance(V3 o, V3 d, int depth, Rng& r) {
    V3 thr{1, 1, 1}, L{0, 0, 0};
    for (int b = 0; b <= depth; ++b) {
        Hit h = shade(o, d, LIGHT_SKIP);
        if (!h.ok) { L = L + thr * skySH(d); break; }
        L = L + thr * h.rho * directE(h.p, h.n) * (1 / PI);
        thr = thr * h.rho; o = h.p + h.n * 2e-3f; d = cosSample(h.n, r);
    }
    return L;
}

// ---------------- probes ----------------
struct Grid { V3 lo; float sp; int nx, ny, nz; std::vector<float> sh; std::vector<uint8_t> valid; };   // sh: 4 coeffs x RGB per probe
static Grid G;
static inline V3 shIrr(const float* c, V3 n) {   // L1 radiance SH -> irradiance (cosine convolution)
    const float Y0 = 0.282095f, Y1 = 0.488603f, A0 = PI, A1 = 2 * PI / 3;
    float b[4] = {A0 * Y0, A1 * Y1 * n.y, A1 * Y1 * n.z, A1 * Y1 * n.x};
    V3 e{0, 0, 0}; for (int i = 0; i < 4; ++i) e = e + V3{c[i * 3], c[i * 3 + 1], c[i * 3 + 2]} * b[i];
    return {std::max(0.f, e.x), std::max(0.f, e.y), std::max(0.f, e.z)};
}
static V3 probeE(V3 p, V3 n, bool visibility) {
    V3 q = (p + n * 0.05f - G.lo) * (1 / G.sp);
    int ix = int(std::floor(q.x)), iy = int(std::floor(q.y)), iz = int(std::floor(q.z));
    float fx = q.x - ix, fy = q.y - iy, fz = q.z - iz; V3 acc{0, 0, 0}; float W = 0;
    for (int c = 0; c < 8; ++c) {
        int x = ix + (c & 1), y = iy + ((c >> 1) & 1), z = iz + ((c >> 2) & 1);
        if (x < 0 || y < 0 || z < 0 || x >= G.nx || y >= G.ny || z >= G.nz) continue;
        size_t id = (size_t(z) * G.ny + y) * G.nx + x; if (!G.valid[id]) continue;
        float w = ((c & 1) ? fx : 1 - fx) * (((c >> 1) & 1) ? fy : 1 - fy) * (((c >> 2) & 1) ? fz : 1 - fz);
        V3 pp = G.lo + V3{float(x), float(y), float(z)} * G.sp, dv = pp - p; float dl = std::sqrt(dot(dv, dv));
        V3 dir = dl > 1e-4f ? dv * (1 / dl) : n;
        float face = (dot(dir, n) + 1) * 0.5f; w *= face * face + 0.2f;
        if (visibility) { float t; if (trace(p + n * 2e-3f, dir, dl, LIGHT_SKIP, true, t) >= 0) w *= 0.02f; }
        acc = acc + shIrr(&G.sh[id * 12], n) * w; W += w;
    }
    return W > 1e-6f ? acc * (1 / W) : V3{-1, -1, -1};   // -1: no probe coverage (reported, never hidden)
}
static void buildProbes(V3 lo, V3 hi, float sp, int rays) {
    G.lo = lo; G.sp = sp; G.nx = int((hi.x - lo.x) / sp) + 2; G.ny = int((hi.y - lo.y) / sp) + 2; G.nz = int((hi.z - lo.z) / sp) + 2;
    size_t N = size_t(G.nx) * G.ny * G.nz; G.sh.assign(N * 12, 0); G.valid.assign(N, 1);
    std::vector<float> next(N * 12);
    unsigned nt = std::max(1u, std::min(6u, std::thread::hardware_concurrency()));
    for (int pass = 0; pass < 2; ++pass) {   // pass 0: direct only at hits (1 bounce); pass 1: + previous probes (2 bounces)
        std::atomic<size_t> ctr{0};
        auto work = [&]() {
            for (size_t id; (id = ctr.fetch_add(64)) < N;) for (size_t j = id; j < std::min(N, id + 64); ++j) {
                int x = int(j % G.nx), y = int((j / G.nx) % G.ny), z = int(j / (size_t(G.nx) * G.ny));
                V3 p = G.lo + V3{float(x), float(y), float(z)} * G.sp; Rng r{0x9E3779B97F4A7C15ull ^ (j * 0x100000001B3ull + 7)};
                float c[12] = {}; int back = 0;
                for (int i = 0; i < rays; ++i) {
                    V3 d = sphereSample(r); Hit h = shade(p, d, LIGHT_SKIP); V3 L;
                    if (!h.ok) L = skySH(d);
                    else {
                        if (h.back) { ++back; continue; }
                        V3 E = directE(h.p, h.n);
                        if (pass == 1) { V3 Ei = probeE(h.p, h.n, false); if (Ei.x >= 0) E = E + Ei; }
                        L = h.rho * E * (1 / PI);
                    }
                    float y4[4] = {0.282095f, 0.488603f * d.y, 0.488603f * d.z, 0.488603f * d.x};
                    for (int k = 0; k < 4; ++k) { c[k * 3] += L.x * y4[k]; c[k * 3 + 1] += L.y * y4[k]; c[k * 3 + 2] += L.z * y4[k]; }
                }
                if (pass == 0) G.valid[j] = back < rays / 4;   // DDGI-style: probe inside geometry sees back faces
                for (int k = 0; k < 12; ++k) next[j * 12 + k] = c[k] * 4 * PI / rays;
            }
        };
        std::vector<std::thread> th; for (unsigned i = 0; i < nt; ++i) th.emplace_back(work); for (auto& t : th) t.join();
        G.sh = next;
    }
}


// ---------------- DDGI-like volume (Majercik et al. 2019, "Dynamic Diffuse Global Illumination with Ray-Traced
// Irradiance Fields"): per probe an octahedral irradiance map (8x8) and depth moments (16x16), Chebyshev visibility,
// backface/normal/view bias, recursive bounces through the previous volume. Parameters follow the paper's defaults
// where it gives them (bias 0.3 x spacing, depth sharpness 50, weight crush 0.2); resolution/spacing are lab choices.
struct DDGI { V3 lo; float sp; int nx, ny, nz; std::vector<float> irr; std::vector<float> dep; std::vector<uint8_t> valid; };
static DDGI D; static const int IR = 8, DR = 16;
static inline V3 octDecode(float u, float v) {   // u,v in [-1,1]
    V3 n{u, v, 1 - std::fabs(u) - std::fabs(v)};
    if (n.z < 0) { float x = (1 - std::fabs(n.y)) * (n.x >= 0 ? 1 : -1), y = (1 - std::fabs(n.x)) * (n.y >= 0 ? 1 : -1); n.x = x; n.y = y; }
    return norm(n);
}
static inline void octEncode(V3 n, float& u, float& v) {
    float s = std::fabs(n.x) + std::fabs(n.y) + std::fabs(n.z); u = n.x / s; v = n.y / s;
    if (n.z < 0) { float x = (1 - std::fabs(v)) * (u >= 0 ? 1 : -1), y = (1 - std::fabs(u)) * (v >= 0 ? 1 : -1); u = x; v = y; }
}
// bilinear lookup in a probe's RxR octahedral map with C channels (texel centres, clamp at the border: lab simplification)
static inline void octSample(const float* map, int R, int C, V3 dir, float* out) {
    float u, v; octEncode(dir, u, v); float fx = (u * 0.5f + 0.5f) * R - 0.5f, fy = (v * 0.5f + 0.5f) * R - 0.5f;
    int x0 = int(std::floor(fx)), y0 = int(std::floor(fy)); float ax = fx - x0, ay = fy - y0;
    for (int c = 0; c < C; ++c) out[c] = 0;
    for (int k = 0; k < 4; ++k) {
        int x = std::clamp(x0 + (k & 1), 0, R - 1), y = std::clamp(y0 + (k >> 1), 0, R - 1);
        float w = ((k & 1) ? ax : 1 - ax) * ((k >> 1) ? ay : 1 - ay);
        for (int c = 0; c < C; ++c) out[c] += w * map[(y * R + x) * C + c];
    }
}
static V3 ddgiE(V3 p, V3 n, V3 view /* from camera to p */) {
    V3 bias = (n * 0.2f + view * -0.8f) * (0.3f * D.sp); V3 pb = p + bias;
    V3 q = (pb - D.lo) * (1 / D.sp);
    int ix = int(std::floor(q.x)), iy = int(std::floor(q.y)), iz = int(std::floor(q.z));
    float fx = q.x - ix, fy = q.y - iy, fz = q.z - iz; V3 acc{0, 0, 0}; float W = 0;
    for (int c = 0; c < 8; ++c) {
        int x = ix + (c & 1), y = iy + ((c >> 1) & 1), z = iz + ((c >> 2) & 1);
        if (x < 0 || y < 0 || z < 0 || x >= D.nx || y >= D.ny || z >= D.nz) continue;
        size_t id = (size_t(z) * D.ny + y) * D.nx + x; if (!D.valid[id]) continue;
        V3 pp = D.lo + V3{float(x), float(y), float(z)} * D.sp;
        V3 dirTo = norm(pp - p); float w = (dot(dirTo, n) + 1) * 0.5f; w = w * w + 0.2f;
        V3 pr = pb - pp; float d = std::sqrt(dot(pr, pr)); V3 dd = d > 1e-5f ? pr * (1 / d) : n;
        float m[2]; octSample(&D.dep[id * DR * DR * 2], DR, 2, dd, m);
        if (d > m[0]) { float var = std::fabs(m[1] - m[0] * m[0]), t = d - m[0]; float ch = var / (var + t * t); ch = std::max(ch * ch * ch, 0.f); w *= std::max(0.05f, ch); }
        w = std::max(1e-6f, w);
        if (w < 0.2f) w *= w * w / (0.2f * 0.2f);
        float tw = ((c & 1) ? fx : 1 - fx) * (((c >> 1) & 1) ? fy : 1 - fy) * (((c >> 2) & 1) ? fz : 1 - fz);
        w *= tw;
        float e[3]; octSample(&D.irr[id * IR * IR * 3], IR, 3, n, e);
        acc = acc + V3{e[0], e[1], e[2]} * w; W += w;
    }
    return W > 1e-8f ? acc * (PI / W) : V3{-1, -1, -1};   // stored value = cosine-weighted mean radiance = E/pi
}
static void buildDDGI(V3 lo, V3 hi, float sp, int rays, int bounces) {
    D.lo = lo; D.sp = sp; D.nx = int((hi.x - lo.x) / sp) + 2; D.ny = int((hi.y - lo.y) / sp) + 2; D.nz = int((hi.z - lo.z) / sp) + 2;
    size_t N = size_t(D.nx) * D.ny * D.nz; D.irr.assign(N * IR * IR * 3, 0); D.dep.assign(N * DR * DR * 2, 0); D.valid.assign(N, 1);
    std::vector<float> nirr(D.irr.size());
    // spherical Fibonacci ray set (fixed; the paper rotates it per frame, here many rays at once)
    std::vector<V3> dirs(rays); for (int i = 0; i < rays; ++i) { float z = 1 - (2 * i + 1.f) / rays, r = std::sqrt(1 - z * z), ph = i * 2.39996323f; dirs[i] = {r * std::cos(ph), r * std::sin(ph), z}; }
    const float maxD = 1.5f * sp * 1.732f;
    unsigned nt = std::max(1u, std::min(6u, std::thread::hardware_concurrency()));
    for (int pass = 0; pass < bounces; ++pass) {
        std::atomic<size_t> ctr{0};
        auto work = [&]() {
            std::vector<V3> L(rays); std::vector<float> dist(rays);
            for (size_t j; (j = ctr.fetch_add(1)) < N;) {
                int x = int(j % D.nx), y = int((j / D.nx) % D.ny), z = int(j / (size_t(D.nx) * D.ny));
                V3 p = D.lo + V3{float(x), float(y), float(z)} * D.sp; int back = 0;
                for (int i = 0; i < rays; ++i) {
                    Hit h = shade(p, dirs[i], LIGHT_SKIP);
                    if (!h.ok) { L[i] = skySH(dirs[i]); dist[i] = maxD; continue; }
                    float t = std::sqrt(dot(h.p - p, h.p - p)); dist[i] = std::min(t, maxD);
                    if (h.back) { ++back; L[i] = {0, 0, 0}; dist[i] = t * 0.2f; continue; }
                    V3 E = directE(h.p, h.n);
                    if (pass > 0) { V3 Ei = ddgiE(h.p, h.n, dirs[i]); if (Ei.x >= 0) E = E + Ei; }
                    L[i] = h.rho * E * (1 / PI);
                }
                if (pass == 0) D.valid[j] = back < rays / 4;
                float* ir = &nirr[j * IR * IR * 3];
                for (int ty = 0; ty < IR; ++ty) for (int tx = 0; tx < IR; ++tx) {
                    V3 td = octDecode(((tx + 0.5f) / IR) * 2 - 1, ((ty + 0.5f) / IR) * 2 - 1); V3 a{0, 0, 0}; float ws = 0;
                    for (int i = 0; i < rays; ++i) { float w = dot(td, dirs[i]); if (w <= 0) continue; a = a + L[i] * w; ws += w; }
                    a = a * (1 / std::max(1e-6f, ws)); ir[(ty * IR + tx) * 3] = a.x; ir[(ty * IR + tx) * 3 + 1] = a.y; ir[(ty * IR + tx) * 3 + 2] = a.z;
                }
                if (pass == 0) {
                    float* dp = &D.dep[j * DR * DR * 2];
                    for (int ty = 0; ty < DR; ++ty) for (int tx = 0; tx < DR; ++tx) {
                        V3 td = octDecode(((tx + 0.5f) / DR) * 2 - 1, ((ty + 0.5f) / DR) * 2 - 1); float m1 = 0, m2 = 0, ws = 0;
                        for (int i = 0; i < rays; ++i) { float w = dot(td, dirs[i]); if (w <= 0.55f) continue; float w2 = w * w, w16 = w2 * w2; w16 *= w16; w16 *= w16; w = w16 * w16 * w16 * w2;   /* w^50 */ m1 += w * dist[i]; m2 += w * dist[i] * dist[i]; ws += w; }
                        dp[(ty * DR + tx) * 2] = ws > 0 ? m1 / ws : maxD; dp[(ty * DR + tx) * 2 + 1] = ws > 0 ? m2 / ws : maxD * maxD;
                    }
                }
            }
        };
        std::vector<std::thread> th; for (unsigned i = 0; i < nt; ++i) th.emplace_back(work); for (auto& t : th) t.join();
        D.irr = nirr;
    }
}


// ---------------- specular (UE/Filament standard model: GGX, Smith height-correlated, Schlick; alpha = roughness^2) ----
// Materials with unknown roughness stay diffuse-only (listed by the exporter; nothing invented).
static inline V3 F0of(const Mat& m) { return V3{0.04f, 0.04f, 0.04f} * (1 - m.metal) + m.albedo * m.metal; }
static inline V3 diffAlb(const Mat& m) { return m.albedo * (m.spec() ? 1 - m.metal : 1.f); }
static inline V3 brdf(const Mat& m, V3 n, V3 v, V3 l) {   // f(v,l), without the cosine
    V3 fd = diffAlb(m) * (1 / PI);
    if (!m.spec()) return fd;
    float r = std::max(0.045f, m.rough), a = r * r, a2 = a * a;
    V3 h = norm(v + l); float NoH = std::max(0.f, dot(n, h)), NoV = std::max(1e-4f, dot(n, v)), NoL = std::max(1e-4f, dot(n, l)), VoH = std::max(0.f, dot(v, h));
    float dd = NoH * NoH * (a2 - 1) + 1, D = a2 / (PI * dd * dd);
    float Vis = 0.5f / (NoL * std::sqrt(NoV * NoV * (1 - a2) + a2) + NoV * std::sqrt(NoL * NoL * (1 - a2) + a2));
    float fw = std::pow(1 - VoH, 5.f); V3 F0 = F0of(m), F = F0 * (1 - fw) + V3{fw, fw, fw};
    return fd * (1 - (F0.x + F0.y + F0.z) / 3) + F * (D * Vis);   // diffuse reduced by the reflected share (energy, lab)
}
// split-sum environment BRDF, Karis 2014 mobile analytic fit (UE EnvBRDFApprox)
static inline V3 envBRDF(V3 F0, float rough, float NoV) {
    float c0[4] = {-1, -0.0275f, -0.572f, 0.022f}, c1[4] = {1, 0.0425f, 1.04f, -0.04f}, r[4];
    for (int i = 0; i < 4; ++i) r[i] = rough * c0[i] + c1[i];
    float a004 = std::min(r[0] * r[0], std::exp2(-9.28f * NoV)) * r[0] + r[1];
    float A = -1.04f * a004 + r[2], B = 1.04f * a004 + r[3];
    return F0 * A + V3{B, B, B};
}
// Lagarde & de Rousiers 2014 specular occlusion from AO
static inline float specOcc(float NoV, float ao, float rough) { return std::clamp(std::pow(NoV + ao, std::exp2(-16 * rough - 1)) - 1 + ao, 0.f, 1.f); }
// direct outgoing radiance toward v from all lights (shadowed), full BRDF
static V3 directLo(V3 p, V3 n, V3 v, const Mat& m) {
    V3 Lo{0, 0, 0}; V3 o = p + n * 2e-3f;
    for (const Light& L : lights) {
        V3 l; V3 Ei;
        if (L.type == 0) { l = L.fwd * -1.f; float c = dot(n, l); if (c <= 0) continue; float t; if (trace(o, l, 1e4f, LIGHT_SKIP, true, t) >= 0) continue; Ei = L.col * (L.I * c); }
        else {
            V3 dv = L.pos - p; float d2 = dot(dv, dv), d = std::sqrt(d2); if (L.R > 0 && d > L.R) continue;
            l = dv * (1 / d); float c = dot(n, l); if (c <= 0) continue;
            float att = 1, ca = dot(l * -1.f, L.fwd);
            if (L.type == 2) { float t = std::clamp((ca - L.cosOut) / std::max(1e-4f, L.cosIn - L.cosOut), 0.f, 1.f); att = t * t; }
            if (L.type == 3) att = std::max(0.f, ca);
            if (att <= 0) continue;
            float win = 1; if (L.R > 0) { float q = d / L.R; win = std::clamp(1 - q * q * q * q, 0.f, 1.f); win *= win; }
            float t; if (trace(o, l, d - 4e-3f, LIGHT_SKIP, true, t) >= 0) continue;
            Ei = L.col * (L.I * att * win * c / std::max(d2, 1e-4f));
        }
        Lo = Lo + Ei * brdf(m, n, v, l);
    }
    return Lo;
}
static inline V3 reflectv(V3 d, V3 n) { return d - n * (2 * dot(d, n)); }
// sample next direction: mixture of cosine (diffuse) and GGX-D (specular) lobes; returns weight f*cos/pdf
static bool sampleBRDF(const Mat& m, V3 n, V3 v, Rng& r, V3& l, V3& w) {
    float ps = m.spec() ? 0.5f : 0.f;
    float rr = std::max(0.045f, m.rough), a = rr * rr, a2 = a * a;
    if (r.next() < ps) {
        float u = r.next(), ph = 2 * PI * r.next(), ct = std::sqrt((1 - u) / (1 + (a2 - 1) * u)), st = std::sqrt(std::max(0.f, 1 - ct * ct));
        V3 t, b; basis(n, t, b); V3 h = norm(t * (st * std::cos(ph)) + b * (st * std::sin(ph)) + n * ct);
        l = reflectv(v * -1.f, h);
    } else l = cosSample(n, r);
    float NoL = dot(n, l); if (NoL <= 0) return false;
    float pdfD = NoL / PI, pdfS = 0;
    if (ps > 0) { V3 h = norm(v + l); float NoH = std::max(0.f, dot(n, h)), VoH = std::max(1e-4f, dot(v, h)); float dd = NoH * NoH * (a2 - 1) + 1; pdfS = a2 / (PI * dd * dd) * NoH / (4 * VoH); }
    float pdf = ps * pdfS + (1 - ps) * pdfD; if (pdf <= 1e-8f) return false;
    w = brdf(m, n, v, l) * (NoL / pdf); return true;
}
// full path from a primary hit: direct + `bounces` indirect bounces (next-event estimation for lights, sky on miss)
static V3 pathFrom(Hit h, V3 v, int bounces, Rng& r, float clampLum) {
    V3 L = directLo(h.p, h.n, v, mats[h.mi]), thr{1, 1, 1}, Lind{0, 0, 0};
    for (int b = 0; b < bounces; ++b) {
        V3 l, w; if (!sampleBRDF(mats[h.mi], h.n, v, r, l, w)) break;
        thr = thr * w; Hit g = shade(h.p + h.n * 2e-3f, l, LIGHT_SKIP);
        if (!g.ok) { Lind = Lind + thr * skySH(l); break; }
        if (g.back) break;
        Lind = Lind + thr * directLo(g.p, g.n, l * -1.f, mats[g.mi]);
        h = g; v = l * -1.f;
    }
    if (clampLum > 0) { float lu = 0.2126f * Lind.x + 0.7152f * Lind.y + 0.0722f * Lind.z; if (lu > clampLum) Lind = Lind * (clampLum / lu); }
    return L + Lind;
}

// ---------------- reflection probes: automatic placement, box projection, GGX prefilter ----------------
// Placement rule (universal, no per-scene input): candidates on a 2.5 m grid at 1.6 m above the floor level of the volume;
// a candidate is kept if it is not inside geometry (backface test, as DDGI). Its parallax box comes from 6 axis rays
// (distance to the nearest wall/floor/ceiling). Capture = what the engine can afford: diffuse radiance at hits from
// direct light + the DDGI volume (no specular in the capture), sky on miss. 5 roughness levels prefiltered with GGX.
static const int CR = 32, CL = 5;
struct RProbe { V3 c, bmin, bmax; std::vector<float> cube; };   // CL levels x 6 faces x CR x CR x 3
static std::vector<RProbe> RP;
static inline V3 cubeDir(int face, float u, float v) {   // u,v in [-1,1]
    switch (face) { case 0: return norm({1, -v, -u}); case 1: return norm({-1, -v, u}); case 2: return norm({u, 1, v});
                    case 3: return norm({u, -1, -v}); case 4: return norm({u, -v, 1}); default: return norm({-u, -v, -1}); }
}
static inline void cubeTex(V3 d, int& face, int& x, int& y) {
    float ax = std::fabs(d.x), ay = std::fabs(d.y), az = std::fabs(d.z), u, v;
    if (ax >= ay && ax >= az) { face = d.x > 0 ? 0 : 1; u = d.x > 0 ? -d.z / ax : d.z / ax; v = -d.y / ax; }
    else if (ay >= az) { face = d.y > 0 ? 2 : 3; u = d.x / ay; v = d.y > 0 ? d.z / ay : -d.z / ay; }
    else { face = d.z > 0 ? 4 : 5; u = d.z > 0 ? d.x / az : -d.x / az; v = -d.y / az; }
    x = std::clamp(int((u * 0.5f + 0.5f) * CR), 0, CR - 1); y = std::clamp(int((v * 0.5f + 0.5f) * CR), 0, CR - 1);
}
static inline V3 cubeFetch(const RProbe& P, int lvl, V3 d) {
    int f, x, y; cubeTex(d, f, x, y); const float* c = &P.cube[((((size_t)lvl * 6 + f) * CR + y) * CR + x) * 3]; return {c[0], c[1], c[2]};
}
static void buildReflectionProbes(V3 lo, V3 hi) {
    std::vector<V3> cand;
    for (float x = lo.x + 1.25f; x < hi.x; x += 2.5f) for (float z = lo.z + 1.25f; z < hi.z; z += 2.5f) {
        // floor under the column: first opaque hit downward from mid-height
        V3 top{x, (lo.y + hi.y) * 0.5f, z}; float t; int k = trace(top, {0, -1, 0}, 10, LIGHT_SKIP, false, t);
        if (k < 0) continue; cand.push_back({x, top.y - t + 1.6f, z});
    }
    for (V3 c : cand) {
        int back = 0; const int N = 64; Rng r{uint64_t(c.x * 1000 + c.z * 7 + 99)};
        for (int i = 0; i < N; ++i) { Hit h = shade(c, sphereSample(r), LIGHT_SKIP); if (h.ok && h.back) ++back; }
        if (back > N / 4) continue;
        RProbe P; P.c = c; float dist[6]; V3 ax[6] = {{1, 0, 0}, {-1, 0, 0}, {0, 1, 0}, {0, -1, 0}, {0, 0, 1}, {0, 0, -1}};
        for (int a = 0; a < 6; ++a) { float t; dist[a] = trace(c, ax[a], 30, LIGHT_SKIP, false, t) >= 0 ? t : 30; }
        P.bmin = {c.x - dist[1], c.y - dist[3], c.z - dist[5]}; P.bmax = {c.x + dist[0], c.y + dist[2], c.z + dist[4]};
        P.cube.assign((size_t)CL * 6 * CR * CR * 3, 0); RP.push_back(std::move(P));
    }
    unsigned nt = std::max(1u, std::min(6u, std::thread::hardware_concurrency()));
    std::atomic<size_t> ctr{0}; const size_t tasks = RP.size() * 6 * CR;
    auto cap = [&]() { for (size_t j; (j = ctr.fetch_add(1)) < tasks;) {
        RProbe& P = RP[j / (6 * CR)]; int f = int((j / CR) % 6), y = int(j % CR);
        for (int x = 0; x < CR; ++x) {
            V3 acc{0, 0, 0}; Rng r{j * 131 + x + 5};
            for (int s = 0; s < 4; ++s) {   // 4 jittered rays per texel
                V3 d = cubeDir(f, ((x + r.next()) / CR) * 2 - 1, ((y + r.next()) / CR) * 2 - 1);
                Hit h = shade(P.c, d, LIGHT_SKIP); V3 L;   // same visibility as light transport (blocker included)
                if (!h.ok) L = skySH(d);
                else { const Mat& m = mats[h.mi]; V3 E = directE(h.p, h.n); V3 Ei = ddgiE(h.p, h.n, d); if (Ei.x >= 0) E = E + Ei; L = diffAlb(m) * E * (1 / PI); }
                acc = acc + L * 0.25f;
            }
            float* c = &P.cube[((((size_t)0 * 6 + f) * CR + y) * CR + x) * 3]; c[0] = acc.x; c[1] = acc.y; c[2] = acc.z;
        } } };
    { std::vector<std::thread> th; for (unsigned i = 0; i < nt; ++i) th.emplace_back(cap); for (auto& t : th) t.join(); }
    ctr = 0;
    auto pre = [&]() { for (size_t j; (j = ctr.fetch_add(1)) < tasks;) {
        RProbe& P = RP[j / (6 * CR)]; int f = int((j / CR) % 6), y = int(j % CR);
        for (int lvl = 1; lvl < CL; ++lvl) for (int x = 0; x < CR; ++x) {
            float rough = float(lvl) / (CL - 1), a = rough * rough, a2 = a * a;
            V3 n = cubeDir(f, ((x + 0.5f) / CR) * 2 - 1, ((y + 0.5f) / CR) * 2 - 1), t, b; basis(n, t, b);
            V3 acc{0, 0, 0}; float ws = 0; Rng r{j * 977 + x * 13 + lvl};
            for (int s = 0; s < 96; ++s) {   // GGX importance samples, N = V = R (split-sum convention)
                float u = r.next(), ph = 2 * PI * r.next(), ct = std::sqrt((1 - u) / (1 + (a2 - 1) * u)), st = std::sqrt(std::max(0.f, 1 - ct * ct));
                V3 h = norm(t * (st * std::cos(ph)) + b * (st * std::sin(ph)) + n * ct); V3 l = reflectv(n * -1.f, h);
                float NoL = dot(n, l); if (NoL <= 0) continue; acc = acc + cubeFetch(P, 0, l) * NoL; ws += NoL;
            }
            acc = acc * (1 / std::max(1e-6f, ws)); float* c = &P.cube[((((size_t)lvl * 6 + f) * CR + y) * CR + x) * 3]; c[0] = acc.x; c[1] = acc.y; c[2] = acc.z;
        } } };
    { std::vector<std::thread> th; for (unsigned i = 0; i < nt; ++i) th.emplace_back(pre); for (auto& t : th) t.join(); }
}
// prefiltered radiance for reflection direction R at p (box-projected, nearest containing probe)
static V3 probeSpec(V3 p, V3 R, float rough, bool& found) {
    int best = -1; float bd = 1e30f;
    for (int i = 0; i < int(RP.size()); ++i) {
        const RProbe& P = RP[i];
        bool in = p.x >= P.bmin.x && p.x <= P.bmax.x && p.y >= P.bmin.y && p.y <= P.bmax.y && p.z >= P.bmin.z && p.z <= P.bmax.z;
        V3 dv = p - P.c; float d = dot(dv, dv) + (in ? 0 : 1e6f); if (d < bd) { bd = d; best = i; }
    }
    found = best >= 0 && bd < 1e6f; if (best < 0) return {0, 0, 0};
    const RProbe& P = RP[best];
    float tmax = 1e30f;   // exit distance of ray p+R t from the box
    for (int a = 0; a < 3; ++a) { float rd = comp(R, a); if (std::fabs(rd) < 1e-6f) continue; float t = ((rd > 0 ? (a == 0 ? P.bmax.x : a == 1 ? P.bmax.y : P.bmax.z) : (a == 0 ? P.bmin.x : a == 1 ? P.bmin.y : P.bmin.z)) - comp(p, a)) / rd; tmax = std::min(tmax, std::max(0.f, t)); }
    V3 d = found ? norm(p + R * tmax - P.c) : R;
    float lv = std::clamp(rough, 0.f, 1.f) * (CL - 1); int l0 = int(lv), l1 = std::min(CL - 1, l0 + 1); float fl = lv - l0;
    return cubeFetch(P, l0, d) * (1 - fl) + cubeFetch(P, l1, d) * fl;
}

// ---------------- main ----------------
int main(int argc, char** argv) {
    if (argc < 7) { std::fprintf(stderr, "usage\n"); return 1; }
    auto T0 = std::chrono::steady_clock::now();
    auto sec = [&]() { return std::chrono::duration<double>(std::chrono::steady_clock::now() - T0).count(); };
    { std::ifstream f(argv[1]); std::string tag;
      while (f >> tag) {
          if (tag == "mat") { Mat m; f >> m.albedo.x >> m.albedo.y >> m.albedo.z >> m.kind >> m.rough >> m.metal; mats.push_back(m); }
          else if (tag == "light") { Light l; float inD, outD; f >> l.type >> l.col.x >> l.col.y >> l.col.z >> l.pos.x >> l.pos.y >> l.pos.z >> l.fwd.x >> l.fwd.y >> l.fwd.z >> l.I >> l.R >> inD >> outD;
              l.cosIn = std::cos(inD * PI / 180); l.cosOut = std::cos(outD * PI / 180); lights.push_back(l); }
          else if (tag == "cam") { Cam c; f >> c.label >> c.eye.x >> c.eye.y >> c.eye.z >> c.fwd.x >> c.fwd.y >> c.fwd.z >> c.up.x >> c.up.y >> c.up.z >> c.hfov >> c.aspect; cams.push_back(c); }
          else if (tag == "sh") { for (int i = 0; i < 9; ++i) f >> sh[i][0] >> sh[i][1] >> sh[i][2]; }
          else if (tag == "skyscale") f >> skyScale;
          else if (tag == "skyview") f >> skyViewScale;
      } }
    { std::ifstream f(argv[2], std::ios::binary); int64_t n; f.read((char*)&n, 8);
      std::vector<float> v(size_t(n) * 9); f.read((char*)v.data(), v.size() * 4); tmat.resize(n); f.read((char*)tmat.data(), n * 2);
      tris.resize(n); tkind.resize(n);
      for (int64_t i = 0; i < n; ++i) { V3 a{v[i * 9], v[i * 9 + 1], v[i * 9 + 2]}, b{v[i * 9 + 3], v[i * 9 + 4], v[i * 9 + 5]}, c{v[i * 9 + 6], v[i * 9 + 7], v[i * 9 + 8]};
          tris[i] = {a, b - a, c - a}; tkind[i] = uint8_t(mats[tmat[i]].kind); } }
    buildBVH(); std::fprintf(stderr, "bvh %zu nodes %.1fs\n", nodes.size(), sec());

    const Cam& C = cams[std::atoi(argv[3])]; const int W = std::atoi(argv[4]), H = int(W / C.aspect + 0.5f), spp = std::atoi(argv[5]);
    // probes: interior box of the visible restaurant (lab bounds), 0.5 m spacing, cached
    const char* probePath = argc > 7 ? argv[7] : nullptr; bool loaded = false;
    if (probePath) { std::ifstream f(probePath, std::ios::binary);
        if (f) { f.read((char*)&G.lo, 12); f.read((char*)&G.sp, 4); f.read((char*)&G.nx, 12); size_t N = size_t(G.nx) * G.ny * G.nz;
                 G.sh.resize(N * 12); G.valid.resize(N); f.read((char*)G.sh.data(), N * 48); f.read((char*)G.valid.data(), N); loaded = bool(f); } }
    double tProbe = 0;
    if (!loaded) { double t0 = sec(); buildProbes({-9.0f, 0.1f, -7.0f}, {5.7f, 5.3f, 5.3f}, 0.5f, 256); tProbe = sec() - t0;
        if (probePath) { std::ofstream f(probePath, std::ios::binary); f.write((char*)&G.lo, 12); f.write((char*)&G.sp, 4); f.write((char*)&G.nx, 12);
            size_t N = size_t(G.nx) * G.ny * G.nz; f.write((char*)G.sh.data(), N * 48); f.write((char*)G.valid.data(), N); }
        size_t nv = 0; for (auto v : G.valid) nv += v; std::fprintf(stderr, "probes %dx%dx%d valid %zu  %.1fs\n", G.nx, G.ny, G.nz, nv, tProbe); }

    // DDGI volume, 0.35 m spacing, 256 rays, 3 bounces (cached next to the L1 probes)
    double tDdgi = 0;
    { std::string dpath = probePath ? std::string(probePath) + ".ddgi" : std::string(); bool ok = false;
      if (!dpath.empty()) { std::ifstream f(dpath, std::ios::binary);
          if (f) { f.read((char*)&D.lo, 12); f.read((char*)&D.sp, 4); f.read((char*)&D.nx, 12); size_t N = size_t(D.nx) * D.ny * D.nz;
                   D.irr.resize(N * IR * IR * 3); D.dep.resize(N * DR * DR * 2); D.valid.resize(N);
                   f.read((char*)D.irr.data(), D.irr.size() * 4); f.read((char*)D.dep.data(), D.dep.size() * 4); f.read((char*)D.valid.data(), N); ok = bool(f); } }
      if (!ok) { double t0 = sec(); buildDDGI({-9.0f, 0.1f, -7.0f}, {5.7f, 5.3f, 5.3f}, 0.35f, 256, 3); tDdgi = sec() - t0;
          size_t nv = 0; for (auto v : D.valid) nv += v; std::fprintf(stderr, "ddgi %dx%dx%d valid %zu  %.1fs\n", D.nx, D.ny, D.nz, nv, tDdgi);
          if (!dpath.empty()) { std::ofstream f(dpath, std::ios::binary); f.write((char*)&D.lo, 12); f.write((char*)&D.sp, 4); f.write((char*)&D.nx, 12);
              f.write((char*)D.irr.data(), D.irr.size() * 4); f.write((char*)D.dep.data(), D.dep.size() * 4); f.write((char*)D.valid.data(), D.valid.size()); } } }
    // engine module (SolumLughProbeVolume) on the same scene, single thread: throughput for the A3 budget
    std::unique_ptr<solum::lugh::ProbeVolume> lughVol; std::unique_ptr<solum::lugh::ReflectionProbes> lughRefl; double tLugh = 0, lughRays = 0;
    if (std::getenv("LUGH")) {
        struct Scene : solum::lugh::RayScene {
            bool closestHit(solum::lugh::V3 o, solum::lugh::V3 d, float tMax, solum::lugh::RayHit& h) const override {
                Hit g = shade({o.x, o.y, o.z}, {d.x, d.y, d.z}, LIGHT_SKIP); if (!g.ok) return false;
                V3 dv = g.p - V3{o.x, o.y, o.z}; h.t = std::sqrt(dot(dv, dv)); if (h.t > tMax) return false;
                h.normal = {g.n.x, g.n.y, g.n.z}; V3 a = diffAlb(mats[g.mi]); h.diffuseAlbedo = {a.x, a.y, a.z}; h.backface = g.back; return true; }
        } scene;
        auto direct = [](solum::lugh::V3 p, solum::lugh::V3 n) { V3 e = directE({p.x, p.y, p.z}, {n.x, n.y, n.z}); return solum::lugh::V3{e.x, e.y, e.z}; };
        auto sky = [](solum::lugh::V3 d) { V3 e = skySH({d.x, d.y, d.z}); return solum::lugh::V3{e.x, e.y, e.z}; };
        solum::lugh::VolumeConfig vc; vc.lo = {-9.0f, 0.1f, -7.0f}; vc.hi = {5.7f, 5.3f, 5.3f}; vc.spacing = 0.35f;
        vc.raysPerProbe = std::getenv("LUGH_RAYS") ? std::atoi(std::getenv("LUGH_RAYS")) : 128;
        lughVol = std::make_unique<solum::lugh::ProbeVolume>(vc); lughVol->setHysteresis(0.f);
        double t0 = sec(); const int sweeps = 3; const int budget = int(lughVol->count()) * vc.raysPerProbe;
        for (int s2 = 0; s2 < sweeps; ++s2) lughVol->update(scene, direct, sky, budget);
        tLugh = sec() - t0; lughRays = double(sweeps) * budget;
        std::fprintf(stderr, "lugh volume %zu probes, %d rays/probe, %d sweeps: %.1fs single thread = %.0f probe rays/ms (each ray: closest hit + %zu shadow rays)\n",
                     lughVol->count(), vc.raysPerProbe, sweeps, tLugh, lughRays / (tLugh * 1000), lights.size());
        solum::lugh::ReflectionConfig rc; rc.lo = vc.lo; rc.hi = vc.hi; lughRefl = std::make_unique<solum::lugh::ReflectionProbes>(rc);
        double t1 = sec(); lughRefl->place(scene);
        for (int j = 0; j < lughRefl->jobCount(); ++j) lughRefl->runJob(j, scene, direct, sky, lughVol.get());
        for (size_t i = 0; i < lughRefl->probes().size(); ++i) lughRefl->prefilter(i);
        std::fprintf(stderr, "lugh reflection probes %zu: %.1fs single thread (place + capture + prefilter)\n", lughRefl->probes().size(), sec() - t1);
        if (const char* ex = std::getenv("LUGH_EXPORT")) {   // GPU atlases for the device still (half floats)
            auto writeHalf = [&](const std::string& path, const std::vector<float>& v, int w, int h, int cin, int cout) {
                std::ofstream f(path, std::ios::binary); int hd[3] = {w, h, cout}; f.write((char*)hd, 12);
                std::vector<_Float16> o(size_t(w) * h * cout, (_Float16)0.f);
                for (size_t i = 0; i < size_t(w) * h; ++i) for (int c = 0; c < cout; ++c) o[i * cout + c] = (_Float16)(c < cin ? v[i * cin + c] : 1.f);
                f.write((char*)o.data(), o.size() * 2); };
            std::vector<float> a; int w, h; std::string d(ex);
            lughVol->writeIrradianceAtlas(a, w, h); writeHalf(d + "/irr.f16", a, w, h, 4, 4); int iw = w, ih = h;
            lughVol->writeDepthAtlas(a, w, h); writeHalf(d + "/dep.f16", a, w, h, 2, 2); int dw = w, dh = h;
            lughRefl->writeAtlas(a, w, h); writeHalf(d + "/refl.f16", a, w, h, 3, 4);
            std::ofstream m(d + "/meta.txt"); const auto& c = lughVol->config();
            m << c.lo.x << ' ' << c.lo.y << ' ' << c.lo.z << ' ' << c.spacing << '\n' << lughVol->nx() << ' ' << lughVol->ny() << ' ' << lughVol->nz() << ' ' << lughVol->tilesPerRow() << '\n'
              << iw << ' ' << ih << ' ' << dw << ' ' << dh << '\n' << lughRefl->probes().size() << ' ' << rc.res << ' ' << rc.levels << ' ' << w << ' ' << h << '\n';
            for (const auto& P : lughRefl->probes()) m << P.centre.x << ' ' << P.centre.y << ' ' << P.centre.z << ' ' << P.bmin.x << ' ' << P.bmin.y << ' ' << P.bmin.z << ' ' << P.bmax.x << ' ' << P.bmax.y << ' ' << P.bmax.z << '\n';
            std::fprintf(stderr, "lugh export -> %s (irr %dx%d, depth %dx%d, refl %dx%d)\n", ex, iw, ih, dw, dh, w, h);
        }
    }
    double tRP0 = sec(); buildReflectionProbes({-9.0f, 0.1f, -7.0f}, {5.7f, 5.3f, 5.3f}); double tRP = sec() - tRP0;
    std::fprintf(stderr, "reflection probes %zu  %.1fs\n", RP.size(), tRP);
    V3 f = norm(C.fwd), rgt = norm(cross(f, C.up)), up = cross(rgt, f);
    const float tx = std::tan(C.hfov * PI / 360), ty = tx / C.aspect;
    const int NV = 11;  // REF, V0, V1, V2, V3, DIRECT, SKYMASK, V4 DDGI, V5 DDGI x AO, V6 +sky spec x SO, V7 +reflection probes x SO
    const float clampLum = argc > 8 ? float(std::atof(argv[8])) : 0.f;
    std::vector<float> refCache; const bool useRef = argc > 9;
    if (useRef) { std::ifstream rf(argv[9], std::ios::binary); int hh[3] = {}; rf.read((char*)hh, 12);
        if (!rf || hh[0] != W || hh[1] != H || hh[2] < 7) { std::fprintf(stderr, "refCache mismatch\n"); return 2; }
        refCache.resize(size_t(hh[2]) * W * H * 3); rf.read((char*)refCache.data(), refCache.size() * 4); }
    std::vector<float> img(size_t(NV) * W * H * 3, 0.f); std::vector<uint8_t> noProbe(size_t(W) * H, 0);
    std::atomic<int> row{0}; double tRender0 = sec();
    auto work = [&]() {
        for (int y; (y = row.fetch_add(1)) < H;) for (int x = 0; x < W; ++x) {
            Rng r{(uint64_t(y) * 7919 + x) * 0x2545F4914F6CDD1Dull + 1}; V3 acc[NV] = {};
            for (int s = 0; s < spp; ++s) {
                float u = (x + r.next()) / W * 2 - 1, v = 1 - (y + r.next()) / H * 2;
                V3 d = norm(f + rgt * (u * tx) + up * (v * ty));
                Hit h = shade(C.eye, d, CAMERA_SKIP);
                if (!h.ok) { V3 s2 = skySH(d) * (skyViewScale >= 0 ? skyViewScale / skyScale : 1.f); for (int k = 0; k < NV; ++k) acc[k] = acc[k] + (k == 6 ? V3{1, 1, 1} : s2); continue; }
                const Mat& M = mats[h.mi]; V3 wo = d * -1.f; V3 rd = diffAlb(M);
                V3 dir = directLo(h.p, h.n, wo, M);
                V3 o = h.p + h.n * 2e-3f;
                V3 full = useRef ? V3{0, 0, 0} : pathFrom(h, wo, 3, r, clampLum);
                // AO: 2 cosine rays per sample, 0.6 m
                float ao = 0; for (int a = 0; a < 2; ++a) { float t; ao += trace(o, cosSample(h.n, r), 0.6f, LIGHT_SKIP, true, t) < 0 ? 0.5f : 0.f; }
                V3 ibl = rd * skySH(h.n);
                V3 pe = probeE(h.p, h.n, true); if (pe.x < 0) { noProbe[size_t(y) * W + x] = 1; pe = {0, 0, 0}; }
                V3 pg = rd * pe * (1 / PI);
                // specular environment (split sum): sky IBL (unshadowed) or reflection probes, x specular occlusion
                V3 specSky{0, 0, 0}, specRP{0, 0, 0}; float so = 1;
                if (M.spec()) {
                    float NoV = std::max(1e-4f, dot(h.n, wo)), rr = M.rough; V3 R = reflectv(d, h.n);
                    float k = (1 - rr) * (std::sqrt(1 - rr) + rr); R = norm(h.n * (1 - k) + R * k);   // Frostbite dominant direction
                    V3 eb = envBRDF(F0of(M), rr, NoV); so = specOcc(NoV, ao, rr);
                    specSky = eb * skySH(R); bool fnd; specRP = eb * probeSpec(h.p, R, rr, fnd);
                    if (lughRefl) { solum::lugh::V3 o2; specRP = lughRefl->radiance({h.p.x, h.p.y, h.p.z}, {R.x, R.y, R.z}, rr, o2) ? eb * V3{o2.x, o2.y, o2.z} : V3{0, 0, 0}; }
                }
                acc[0] = acc[0] + full; acc[1] = acc[1] + dir + ibl + specSky; acc[2] = acc[2] + dir + ibl * ao + specSky * so;
                acc[3] = acc[3] + dir + pg; acc[4] = acc[4] + dir + pg * ao; acc[5] = acc[5] + dir;
                V3 de = ddgiE(h.p, h.n, d); if (de.x < 0) de = {0, 0, 0};
                if (lughVol) { solum::lugh::V3 e; de = lughVol->irradiance({h.p.x, h.p.y, h.p.z}, {h.n.x, h.n.y, h.n.z}, {d.x, d.y, d.z}, e) ? V3{e.x, e.y, e.z} : V3{0, 0, 0}; }
                V3 dg = rd * de * (1 / PI); acc[7] = acc[7] + dir + dg; acc[8] = acc[8] + dir + dg * ao;
                acc[9] = acc[9] + dir + dg * ao + specSky * so; acc[10] = acc[10] + dir + dg * ao + specRP * so;
            }
            for (int k = 0; k < NV; ++k) { float* o = &img[((size_t(k) * H + y) * W + x) * 3]; o[0] = acc[k].x / spp; o[1] = acc[k].y / spp; o[2] = acc[k].z / spp; }
        }
    };
    unsigned nt = std::max(1u, std::min(6u, std::thread::hardware_concurrency()));
    std::vector<std::thread> th; for (unsigned i = 0; i < nt; ++i) th.emplace_back(work); for (auto& t : th) t.join();
    if (useRef) for (int k : {0, 6}) std::copy(refCache.begin() + size_t(k) * W * H * 3, refCache.begin() + size_t(k + 1) * W * H * 3, img.begin() + size_t(k) * W * H * 3);
    size_t np = 0; for (auto v : noProbe) np += v;
    std::FILE* o = std::fopen(argv[6], "wb"); int hdr[3] = {W, H, NV}; std::fwrite(hdr, 4, 3, o); std::fwrite(img.data(), 4, img.size(), o); std::fclose(o);
    std::printf("{\"cam\":\"%s\",\"W\":%d,\"H\":%d,\"spp\":%d,\"render_s\":%.1f,\"probe_s\":%.1f,\"ddgi_s\":%.1f,\"rprobe_s\":%.1f,\"rprobes\":%zu,\"no_probe_px\":%zu,\"threads\":%u}\n",
                C.label.c_str(), W, H, spp, sec() - tRender0, tProbe, tDdgi, tRP, RP.size(), np, nt);
    return 0;
}
