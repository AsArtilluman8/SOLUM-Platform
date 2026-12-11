// Orrery weather frames: a small test scene (paved ground with puddles, a building wall, a pillar, a bench) under the
// Orrery sky/clouds (orrery_frame_sky.h) with physical precipitation (SolumOrreryPrecipitation.h): motion-blurred rain
// drops refracting the sky, splash crowns, puddle ripples, wet/snowy materials, rain haze, cloud shadows, bloom.
// usage: render_orrery_weather <pkg> <out> <scenario> <preset> <hhmm> <W> <H> <yawDeg> <pitchDeg>
//   env T=seconds (weather time), SEQ=n (video frames at 30 fps), SHUTTER=1/s (default 50)
#include "frame_common.h"
#include "orrery_frame_sky.h"
#include "../../../apps/engine/src/main/cpp/orrery/SolumOrreryPrecipitation.h"
#include "../../../apps/engine/src/main/cpp/orrery/SolumOrreryExposure.h"
#include "../../../apps/engine/src/main/cpp/orrery/SolumOrreryBloom.h"
#include "../../../apps/engine/src/main/cpp/orrery/SolumOrreryDust.h"
#include "../../../apps/engine/src/main/cpp/orrery/SolumOrreryScreenFx.h"
#include "../../../apps/engine/src/main/cpp/matter/SolumFluxterSurfaceWater.h"
#include <chrono>
#include <atomic>
#include <thread>

namespace pr = solum::orrery::precip;
using frames::cl::V3;
using frames::cl::dot;
using frames::cl::normalize;

struct Box { V3 lo, hi; float albedo[3]; float roughness, porosity; };
struct Hit { float t = 1e30f; V3 n{0, 1, 0}; int mat = -1; };   // mat -1 sky, 0 ground, 1.. boxes

static bool rayBox(V3 o, V3 d, const Box& b, float& t, V3& n) {
    float t0 = -1e30f, t1 = 1e30f; int ax = -1; float sgn = 1;
    const float oo[3] = {o.x, o.y, o.z}, dd[3] = {d.x, d.y, d.z}, lo[3] = {b.lo.x, b.lo.y, b.lo.z}, hi[3] = {b.hi.x, b.hi.y, b.hi.z};
    for (int i = 0; i < 3; ++i) {
        if (std::abs(dd[i]) < 1e-8f) { if (oo[i] < lo[i] || oo[i] > hi[i]) return false; continue; }
        float a = (lo[i] - oo[i]) / dd[i], c = (hi[i] - oo[i]) / dd[i]; float s = -1;
        if (a > c) { std::swap(a, c); s = 1; }
        if (a > t0) { t0 = a; ax = i; sgn = s; }
        t1 = std::min(t1, c);
    }
    if (t0 > t1 || t0 < 1e-4f || ax < 0) return false;
    t = t0; n = V3(0, 0, 0); (ax == 0 ? n.x : ax == 1 ? n.y : n.z) = (dd[ax] > 0 ? -1.0f : 1.0f); (void)sgn;
    return true;
}

int main(int argc, char** argv) {
    if (argc < 10) { std::fprintf(stderr, "usage\n"); return 2; }
    const std::string outDir = argv[2], scenario = argv[3], preset = argv[4];
    const float hhmm = std::stof(argv[5]); const int W = std::stoi(argv[6]), H = std::stoi(argv[7]);
    const float yaw = std::stof(argv[8]) * 0.01745329f, pitch = std::stof(argv[9]) * 0.01745329f;
    const float T0 = std::getenv("T") ? std::stof(std::getenv("T")) : 10.0f;
    const int seq = std::getenv("SEQ") ? std::stoi(std::getenv("SEQ")) : 0;
    const float shutter = 1.0f / (std::getenv("SHUTTER") ? std::stof(std::getenv("SHUTTER")) : 50.0f);
    // artistic rain visibility (project setting): physically a drop crosses a pixel in a small fraction of the shutter,
    // so streaks are near-invisible except when backlit; games raise their opacity. 1 = physical.
    const float rainVisibility = std::getenv("RAIN_VIS") ? std::stof(std::getenv("RAIN_VIS")) : 2.0f;

    const auto pkg = solum::orrery::harness::loadPackage(argv[1]);
    frames::FrameSky sky;
    sky.build(pkg, preset, hhmm, outDir + "/..", 0.0017f);
    const auto& st = sky.c->getState();
    const float R = pr::rainRateFromUds(st.precipitation.rain), S = pr::snowRateFromUds(st.precipitation.snow);
    const float windMs = pr::windFromUds(st.wind.speed);
    const float wdir = st.wind.directionDeg * 0.01745329f;
    const pr::P3 wind{std::sin(wdir) * windMs, 0.0f, -std::cos(wdir) * windMs};
    const float wet = st.surface.wetness, puddle = st.surface.puddle, snowCover = st.surface.snowCover;
    std::fprintf(stderr, "%s: rain %.2f -> %.1f mm/h, snow %.2f -> %.1f mm/h, wind %.1f m/s, wet %.2f puddle %.2f snowCover %.2f deck %.2f\n",
                 preset.c_str(), st.precipitation.rain, R, st.precipitation.snow, S, windMs, wet, puddle, snowCover, sky.deck);

    // scene (Orrery test props; materials are labelled stand-ins)
    std::vector<Box> boxes = {
        {V3(-12, 0, -16), V3(5, 7, -13), {0.38f, 0.36f, 0.33f}, 0.85f, 0.5f},    // building wall (concrete)
        {V3(-3.0f, 0, -6.5f), V3(-2.5f, 3.2f, -6.0f), {0.30f, 0.30f, 0.32f}, 0.7f, 0.3f},   // pillar
        {V3(2.0f, 0, -5.5f), V3(4.2f, 0.55f, -4.8f), {0.42f, 0.30f, 0.20f}, 0.75f, 0.7f},   // wooden bench block
    };
    const V3 cam(0, 1.7f, 0);
    const V3 fwd(std::sin(yaw) * std::cos(pitch), std::sin(pitch), -std::cos(yaw) * std::cos(pitch));
    const V3 right = normalize(V3(-fwd.z, 0, fwd.x)), up(right.y * fwd.z - right.z * fwd.y, right.z * fwd.x - right.x * fwd.z, right.x * fwd.y - right.y * fwd.x);
    const float tf = std::tan(0.5f * 70.0f * 0.01745329f), tv = tf * float(H) / float(W);
    auto dirOf = [&](float px, float py) { return normalize(fwd + right * (((px) / W * 2 - 1) * tf) + up * ((1 - (py) / H * 2) * tv)); };
    auto project = [&](V3 p, float& sx, float& sy, float& depth) {
        const V3 v = p - cam; depth = dot(v, fwd);
        if (depth < 0.05f) return false;
        sx = (dot(v, right) / depth / tf * 0.5f + 0.5f) * W; sy = (0.5f - dot(v, up) / depth / tv * 0.5f) * H;
        return true;
    };
    auto trace = [&](V3 o, V3 d) {
        Hit h;
        if (d.y < -1e-5f) { const float t = -o.y / d.y; if (t > 1e-4f) { h.t = t; h.n = V3(0, 1, 0); h.mat = 0; } }
        for (size_t i = 0; i < boxes.size(); ++i) { float t; V3 n; if (rayBox(o, d, boxes[i], t, n) && t < h.t) { h.t = t; h.n = n; h.mat = int(i) + 1; } }
        return h;
    };
    // lighting terms
    V3 Esun = sky.sunAtGround();
    const V3 toSun = sky.L.lights[0].toLight;
    V3 skyIrrUp(0.0f);   // cosine-weighted sky irradiance on an up-facing surface / pi  (= mean radiance)
    {
        int n = 0;
        for (int e = 0; e < 6; ++e) for (int a = 0; a < 12; ++a) {
            const float el = std::asin((e + 0.5f) / 6.0f), az = a * 0.5235988f;
            skyIrrUp += sky.radiance(V3(std::sin(az) * std::cos(el), std::sin(el), -std::cos(az) * std::cos(el)), 12); ++n;
        }
        skyIrrUp = skyIrrUp * (1.0f / n);
    }
    // ---- dust (UDS Sand_Dust_*): the wind decides how much is aloft
    namespace du = solum::orrery::dust;
    const du::DustState dust = du::makeDust(st.precipitation.dust, windMs);
    const du::V windDirD{std::sin(wdir), 0.0f, -std::cos(wdir)};
    du::Lighting dlit{{toSun.x, toSun.y, toSun.z}, {Esun.x, Esun.y, Esun.z}, {skyIrrUp.x, skyIrrUp.y, skyIrrUp.z}};
    if (dust.sigma0 > 0) {
        const du::V e = du::sunAt(dust, dlit, 0.5f), a = du::diffuseAt(dust, dlit, 0.5f);
        std::fprintf(stderr, "dust: visibility %.0f m (sigma %.4f /m), saltation %.2f, sun at ground x%.3f\n", dust.visibilityM, dust.sigma0, dust.saltation, e.y / std::max(1e-6f, Esun.y));
        Esun = V3(e.x, e.y, e.z); skyIrrUp = V3(a.x, a.y, a.z);
    }
    auto dustRay = [&](V3 o, V3 d, float dist, V3 bg, float time) {
        const du::V r = du::applyAlongRay(dust, dlit, {o.x, o.y, o.z}, {d.x, d.y, d.z}, dist, {bg.x, bg.y, bg.z}, time, windDirD);
        return V3(r.x, r.y, r.z);
    };
    const float sigmaRain = pr::rainExtinctionPerM(R) + (S > 0 ? 0.0012f * S : 0.0f);   // snow visibility (labelled)
    const float explicitRadius = 6.0f;    // drops within this distance are rendered, beyond -> haze
    const V3 hazeL = skyIrrUp * 0.9f;

    // ---- ground: 0.6 m pavers, grout, per-tile tint; bed relief (labelled design: ~1.5 cm over metres, grout 3 mm deep)
    auto vn = [](float x2, float z2) {
        const int a = int(std::floor(x2)), b = int(std::floor(z2)); const float u = x2 - a, v = z2 - b;
        auto h = [](int i, int j) { return pr::u01(pr::hashU(uint32_t(i), uint32_t(j), 0x77u)); };
        const float su = u * u * (3 - 2 * u), sv = v * v * (3 - 2 * v);
        return (h(a, b) * (1 - su) + h(a + 1, b) * su) * (1 - sv) + (h(a, b + 1) * (1 - su) + h(a + 1, b + 1) * su) * sv;
    };
    auto groutAt = [](float x, float z) { const float tx = x / 0.6f, tz = z / 0.6f; return (tx - std::floor(tx) < 0.04f || tz - std::floor(tz) < 0.04f) ? 1.0f : 0.0f; };
    // box-filtered grout coverage over a pixel footprint (in tile units): exact integral of the periodic stripe, so
    // distant joints fade to their mean (4%) instead of aliasing into bright/dark streaks
    auto stripeInt = [](float t) { const float fl = std::floor(t); return fl * 0.04f + std::min(t - fl, 0.04f); };
    auto groutFiltered = [&](float x, float z, float footM) {
        const float f = std::max(1e-4f, footM / 0.6f);
        const float tx = x / 0.6f, tz = z / 0.6f;
        const float gx = (stripeInt(tx + 0.5f * f) - stripeInt(tx - 0.5f * f)) / f, gz = (stripeInt(tz + 0.5f * f) - stripeInt(tz - 0.5f * f)) / f;
        return std::clamp(gx + gz - gx * gz, 0.0f, 1.0f);
    };
    // settled pavers: a quarter of the tiles sit 2-10 mm low with a dished centre (labelled design; typical of old paving)
    auto sunk = [](float x, float z) {
        const float tx = x / 0.6f, tz = z / 0.6f; const int ix = int(std::floor(tx)), iz = int(std::floor(tz));
        const uint32_t hh = pr::hashU(uint32_t(ix), uint32_t(iz), 0x5Bu);
        if (pr::u01(hh) > 0.25f) return 0.0f;
        const float u = tx - ix - 0.5f, v = tz - iz - 0.5f;
        return (0.002f + 0.008f * pr::u01(pr::hashU(hh, 1, 1))) * (1.0f - 1.5f * (u * u + v * v));
    };
    auto bedAt = [&](float x, float z) { return (vn(x / 3.0f, z / 3.0f) * 0.65f + vn(x / 1.1f, z / 1.1f) * 0.35f) * 0.03f - groutAt(x, z) * 0.003f
                                                - sunk(x, z); };   // worn pavement: ~3 cm relief over metres + settled pavers

    // ---- Fluxter surface water: rain lands, soaks into joints, flows downhill into puddles, evaporates, freezes
    namespace fx = solum::matter::fluxter;
    fx::SurfaceWaterGrid water;
    const float tempC = std::getenv("TEMP_C") ? std::stof(std::getenv("TEMP_C")) : (S > 0 ? -3.0f : 10.0f);   // labelled: no air temperature in the P63 state
    const float rainMinutes = std::getenv("RAIN_MIN") ? std::stof(std::getenv("RAIN_MIN")) 
        : 10.0f;
    {
        const auto t0 = std::chrono::steady_clock::now();
        fx::SurfaceWaterSettings ws; ws.damping = std::getenv("DAMP") ? std::stof(std::getenv("DAMP")) : 0.99f; ws.cellM = 0.1f;
        water.init(200, 200, -10.0f, -18.0f, ws);   // 20 m x 20 m in front of the camera
        for (int k = 0; k < water.nz; ++k) for (int i = 0; i < water.nx; ++i) {
            const float x = water.originX + (i + 0.5f) * ws.cellM, z = water.originZ + (k + 0.5f) * ws.cellM;
            // the 10 cm grid resolves the relief, not the 2.4 cm grout lines: grout is a sub-cell feature (mean porosity,
            // and the fine bed is applied when the water surface is shaded)
            water.bed[water.idx(i, k)] = bedAt(x, z) + groutAt(x, z) * 0.003f;
            water.porosity[water.idx(i, k)] = 0.15f + 0.75f * 0.13f;
        }
        // the rain that fell before the frame: rainMinutes of rain delivered over the first simulated minute (time
        // compression of the source only, labelled), then the water flows and settles; snow (tempC < 0) freezes it
        const float liquid = (S > 0 && tempC < 0) ? 0.0f : R;
        const float rainMps = liquid / 1000.0f / 3600.0f * rainMinutes;
        const float evap = fx::potentialEvaporationMps(tempC, windMs, 0.0f, 0.9f);
        const float dt = 0.05f;
        if (R > 0 || S > 0) for (int it = 0; it < 2400; ++it) water.step(dt, it < 1200 ? rainMps : R / 3.6e6f, evap, tempC, 3);
        {   // checkerboard diagnostic: mean |level - mean of 4 neighbours| over wet cells
            double acc = 0; int n = 0;
            for (int k = 1; k < water.nz - 1; ++k) for (int i = 1; i < water.nx - 1; ++i) {
                const size_t c = water.idx(i, k); if (water.depth[c] < 0.001f) continue;
                auto L = [&](size_t q) { return water.bed[q] + water.depth[q]; };
                acc += std::abs(L(c) - 0.25f * (L(water.idx(i - 1, k)) + L(water.idx(i + 1, k)) + L(water.idx(i, k - 1)) + L(water.idx(i, k + 1)))); ++n;
            }
            int p1 = 0; float mx = 0; double ab = 0; for (size_t c = 0; c < water.depth.size(); ++c) { p1 += water.depth[c] > 0.001f; mx = std::max(mx, water.depth[c]); ab += water.absorbed[c]; }
            std::fprintf(stderr, "fluxter cells >1mm %.1f%%, max depth %.1f mm, absorbed %.3f m^3\n", 100.0 * p1 / water.depth.size(), mx * 1000, ab * 0.01);
            std::fprintf(stderr, "fluxter level roughness %.3f mm over %d wet cells\n", n ? acc / n * 1000 : 0.0, n);
        }
        std::fprintf(stderr, "fluxter: %.0f min of %.1f mm/h, %.2f m^3 on 400 m^2, %.0f ms\n", rainMinutes, liquid, water.totalWater(),
                     std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now() - t0).count());
    }

    auto groundMat = [&](float x, float z, pr::SurfaceParams& m, float& puddleDepth, float& snowAmt, float footM) {
        const float tx = x / 0.6f, tz = z / 0.6f;
        const int ix = int(std::floor(tx)), iz = int(std::floor(tz));
        const float grout = groutFiltered(x, z, footM);
        // per-tile tint, filtered to its mean when a pixel covers several tiles (no aliasing fans in the distance)
        const float tileF = std::clamp(footM / 0.6f * 1.5f - 0.25f, 0.0f, 1.0f);
        const float tint = 1.0f + (0.4f * pr::u01(pr::hashU(uint32_t(ix), uint32_t(iz), 3)) - 0.2f) * (1.0f - tileF);
        m.albedo[0] = 0.24f * tint; m.albedo[1] = 0.22f * tint; m.albedo[2] = 0.20f * tint;
        for (float& a : m.albedo) a = a * (1 - grout) + 0.12f * grout;
        m.roughness = 0.75f; m.porosity = 0.55f + 0.35f * grout;
        float wd, ice, ab; water.sample(x, z, wd, ice, ab);
        // water surface level from the grid, intersected with the fine bed (grout, sub-cell relief): crisp shorelines
        if (wd > 0.0002f) {
            const float fxg = (x - water.originX) / water.s.cellM - 0.5f, fzg = (z - water.originZ) / water.s.cellM - 0.5f;
            const int i0 = std::clamp(int(std::floor(fxg)), 0, water.nx - 2), k0 = std::clamp(int(std::floor(fzg)), 0, water.nz - 2);
            const float ax = std::clamp(fxg - i0, 0.0f, 1.0f), az = std::clamp(fzg - k0, 0.0f, 1.0f);
            auto lv = [&](int i, int k) { const size_t c = water.idx(i, k); return water.bed[c] + water.depth[c]; };
            const float level = (lv(i0, k0) * (1 - ax) + lv(i0 + 1, k0) * ax) * (1 - az) + (lv(i0, k0 + 1) * (1 - ax) + lv(i0 + 1, k0 + 1) * ax) * az;
            wd = std::max(0.0f, level - bedAt(x, z));
        }
        // a water film thicker than the surface roughness (~0.5 mm) reads as a mirror puddle; full at 2 mm
        // (a residual film < 1 mm left on slopes by the cell solver is surface wetness, not a puddle)
        { const float t = std::clamp((wd - 0.0004f) / 0.0016f, 0.0f, 1.0f); puddleDepth = t * t * (3 - 2 * t); }
        const float hgt = bedAt(x, z) / 0.03f;
        snowAmt = std::clamp(snowCover * 1.4f - (hgt - 0.5f) * 0.3f, 0.0f, 1.0f);
    };

    auto renderFrame = [&](float time, std::vector<V3>& hdr, std::vector<float>& depthBuf) {
        hdr.assign(size_t(W) * H, V3(0.0f)); depthBuf.assign(size_t(W) * H, 1e30f);
        std::vector<std::thread> pool;
        for (int th = 0; th < 3; ++th) pool.emplace_back([&, th] {
            for (int y = th; y < H; y += 3) for (int x = 0; x < W; ++x) {
                const V3 d = dirOf(x + 0.5f, y + 0.5f);
                const Hit h = trace(cam, d);
                V3 col;
                float dist = 1e30f;
                if (h.mat < 0) {
                    col = sky.radiance(d, 20);
                    const float pathM = std::min(2500.0f, sky.cfg.bottomKm * 1000.0f / std::max(0.05f, d.y));
                    const float Tr = std::exp(-sigmaRain * std::max(0.0f, pathM - explicitRadius));
                    col = col * Tr + hazeL * (1.0f - Tr);
                    if (dust.sigma0 > 0) col = dustRay(cam, d, 20000.0f, col, time);
                } else {
                    dist = h.t;
                    const V3 p = cam + d * h.t;
                    pr::SurfaceParams m; float pd = 0, snowAmt = 0;
                    if (h.mat == 0) groundMat(p.x, p.z, m, pd, snowAmt, h.t * 2.0f * tf / W / std::max(0.05f, std::abs(d.y)));
                    else {
                        const Box& b = boxes[size_t(h.mat - 1)];
                        for (int c = 0; c < 3; ++c) m.albedo[c] = b.albedo[c];
                        m.roughness = b.roughness; m.porosity = b.porosity;
                        // vertical faces stay wet but hold no puddles; tops collect snow
                        snowAmt = h.n.y > 0.5f ? std::clamp(snowCover * 1.3f, 0.0f, 1.0f) : 0.0f;
                    }
                    const float wetHere = h.n.y > 0.5f ? wet : wet * 0.85f;   // rain-facing; covered faces would be drier
                    m = pr::wetSurface(m, snowAmt > 0.3f ? 0.0f : wetHere, snowAmt > 0.3f ? 0.0f : pd);
                    V3 n = h.n;
                    if (pd > 0.2f && h.mat == 0 && !std::getenv("NORIPPLE")) {   // ripples on the water layer
                        float sx, sz; pr::rippleSlope(p.x, p.z, time, R, sx, sz);
                        // rings finer than the pixel footprint average out (no aliasing sparkle at distance)
                        const float foot = h.t * 2.0f * tf / W, fade = std::exp(-(foot / 0.006f) * (foot / 0.006f));
                        n = normalize(V3(-sx * pd * fade, 1.0f, -sz * pd * fade));
                    }
                    V3 albedo(m.albedo[0], m.albedo[1], m.albedo[2]);
                    float rough = m.roughness;
                    if (st.surface.dust > 0) {   // settled dust: up-facing surfaces and the windward faces (material_dust_coverage)
                        const float windward = std::max(0.0f, -(h.n.x * windDirD.x + h.n.z * windDirD.z)) * 0.35f;
                        const float cov = std::clamp(st.surface.dust * (std::max(0.0f, h.n.y) * 1.2f + windward) *
                                                     (0.6f + 0.8f * du::vnoise3(p.x * 1.3f, p.y * 1.3f, p.z * 1.3f)), 0.0f, 0.9f);
                        albedo = albedo + (V3(dust.s.sandAlbedo.x, dust.s.sandAlbedo.y, dust.s.sandAlbedo.z) - albedo) * cov;
                        rough = rough + (0.95f - rough) * cov;
                    }
                    if (snowAmt > 0.0f) {   // snow: high albedo, rough, slightly blue in shade
                        albedo = albedo + (V3(0.88f, 0.9f, 0.93f) - albedo) * snowAmt;
                        rough = rough + (0.65f - rough) * snowAmt;
                    }
                    // sun with cloud shadow and scene shadow
                    float sh = sky.sunUp ? sky.shadow.sample(p.x / 1000.0f, p.y / 1000.0f, p.z / 1000.0f, sky.cfg) : 0.0f;
                    if (sh > 0.0f && dot(n, toSun) > 0.0f) { const Hit s2 = trace(p + n * 0.002f, toSun); if (s2.mat >= 0) sh = 0.0f; }
                    const float ndl = std::max(0.0f, dot(n, toSun));
                    const V3 amb = skyIrrUp * (0.55f + 0.45f * n.y) + skyIrrUp * 0.15f * (1.0f - n.y) * 0.3f;
                    col = albedo * (Esun * (ndl * sh / 3.14159265f) + amb);
                    // specular: Fresnel-weighted environment reflection (water F0 0.02, others 0.04); roughness blurs the
                    // reflection toward the ambient level, plus the sun highlight
                    const V3 rdir = normalize(d - n * (2.0f * dot(d, n)));
                    const float cosV = std::max(0.0f, -dot(d, n));
                    const float F0 = pd > 0.2f ? 0.02f : 0.04f, F = F0 + (1 - F0) * std::pow(1 - cosV, 5.0f);
                    V3 env;
                    if (rdir.y > 0) {
                        const Hit occ = trace(p + n * 0.002f, rdir);
                        if (occ.mat >= 0) {   // one bounce: diffuse shading of the reflected surface (ambient + sun)
                            const V3 q = p + rdir * occ.t;
                            const Box& b = boxes[size_t(occ.mat - 1)];
                            const V3 ab(b.albedo[0] * (1 - 0.4f * wet), b.albedo[1] * (1 - 0.4f * wet), b.albedo[2] * (1 - 0.4f * wet));
                            float sq = sky.sunUp ? sky.shadow.sample(q.x / 1000.0f, q.y / 1000.0f, q.z / 1000.0f, sky.cfg) : 0.0f;
                            env = ab * (Esun * (std::max(0.0f, dot(occ.n, toSun)) * sq / 3.14159265f) + skyIrrUp * (0.55f + 0.45f * occ.n.y));
                        } else env = sky.radiance(rdir, 12);
                    } else env = skyIrrUp * 0.2f;
                    const float gloss = std::clamp(1.0f - rough * 1.6f, 0.0f, 1.0f);
                    col += (env * gloss + skyIrrUp * (1.0f - gloss)) * (F * (0.3f + 0.7f * gloss));
                    if (sh > 0 && ndl > 0) {
                        const V3 hv = normalize(toSun - d);
                        const float a = std::max(0.02f, rough * rough), nh = std::max(0.0f, dot(n, hv));
                        const float dn = nh * nh * (a * a - 1) + 1, D = a * a / (3.14159265f * dn * dn);
                        col += Esun * (D * F * ndl * sh * 0.25f);
                    }
                    // haze between camera and surface (rain beyond the explicit-drop radius)
                    const float Tr = std::exp(-sigmaRain * std::max(0.0f, h.t - explicitRadius));
                    col = col * Tr + hazeL * (1.0f - Tr);
                    if (dust.sigma0 > 0) col = dustRay(cam, d, h.t, col, time);
                }
                hdr[size_t(y) * W + x] = col;
                depthBuf[size_t(y) * W + x] = dist;
            }
        });
        for (auto& t : pool) t.join();

        // ---- particles (single thread splat; deterministic)
        // a rain drop is a tiny wide-angle lens: it shows the bright sky above/behind it, plus a sun glint
        const V3 dropL = sky.radiance(normalize(V3(fwd.x * 0.3f, 1.0f, fwd.z * 0.3f)), 12) * 0.7f + skyIrrUp * 0.3f;
        auto splat = [&](float sx, float sy, float depth, float radiusPx, float alpha, V3 L) {
            const int x0 = int(std::floor(sx - radiusPx - 1)), x1 = int(std::ceil(sx + radiusPx + 1));
            const int y0 = int(std::floor(sy - radiusPx - 1)), y1 = int(std::ceil(sy + radiusPx + 1));
            for (int y = std::max(0, y0); y <= std::min(H - 1, y1); ++y) for (int x = std::max(0, x0); x <= std::min(W - 1, x1); ++x) {
                const size_t i = size_t(y) * W + x;
                if (depth >= depthBuf[i]) continue;
                const float dx = x + 0.5f - sx, dy = y + 0.5f - sy, r2 = (dx * dx + dy * dy) / std::max(0.25f, radiusPx * radiusPx);
                const float a = alpha * std::exp(-2.0f * r2);
                if (a < 1e-4f) continue;
                hdr[i] = hdr[i] * (1 - a) + L * a;
            }
        };
        auto streak = [&](float ax, float ay, float bx, float by, float depth, float widthPx, float alpha, V3 L) {
            const float lx = bx - ax, ly = by - ay, len = std::sqrt(lx * lx + ly * ly);
            const int steps = std::max(1, int(len / std::max(0.5f, widthPx * 0.7f)));
            // energy: the drop spends shutter/steps at each position -> alpha per stamp scales by 1/steps (drop is not
            // a line; it is a moving point), so long fast streaks are faint, as on a real sensor
            const float aStep = std::min(1.0f, alpha * std::max(1.0f, widthPx) / std::max(widthPx, len) * 1.6f);
            for (int k = 0; k <= steps; ++k) { const float f = float(k) / steps; splat(ax + lx * f, ay + ly * f, depth, widthPx * 0.5f, aStep, L); }
        };
        const pr::P3 camP{cam.x, cam.y, cam.z};
        pr::FieldSettings fs; fs.minDiameterMm = 1.5f;   // smaller drops: haze term
        if (R > 0) {
            pr::forEachDrop(camP, explicitRadius, time, R, wind, fs, [&](pr::P3 p, pr::P3 v, float D) {
                const V3 pa(p.x, p.y, p.z), pb(p.x - v.x * shutter, p.y - v.y * shutter, p.z - v.z * shutter);
                float ax, ay, da, bx, by, db;
                if (!project(pa, ax, ay, da) || !project(pb, bx, by, db)) return;
                if (da > explicitRadius || da < 0.3f) return;
                if ((ax < -20 && bx < -20) || (ax > W + 20 && bx > W + 20) || (ay < -40 && by < -40) || (ay > H + 40 && by > H + 40)) return;
                if (p.y < 0.0f) return;
                const float pxPerM = W / (2.0f * tf * da);
                const float wReal = D * 0.001f * pxPerM;
                const float defocus = da < 1.5f ? (1.5f - da) * 3.0f : 0.0f;   // very near drops are out of focus
                const float wpx = std::max(0.7f, wReal + defocus);
                // a drop thinner than the drawn line covers only wReal / wpx of it (energy conserved under the clamp/defocus)
                const float cover = std::min(1.0f, wReal / wpx);
                // brightness variation per drop + forward glint when the sun is behind the drops
                const float glint = sky.sunUp ? std::pow(std::max(0.0f, dot(normalize(pa - cam), toSun)), 40.0f) : 0.0f;
                const V3 L = dropL * (0.8f + 0.4f * pr::u01(pr::hashU(uint32_t(D * 1000), uint32_t(p.x * 100), 1))) + Esun * (glint * 0.02f);
                streak(ax, ay, bx, by, da, wpx, std::min(1.0f, 0.55f * rainVisibility * cover), L);
            });
            if (!std::getenv("NOSPLASH")) pr::forEachSplash(camP, 12.0f, time, R, 0.0f, [&](const pr::Splash& sp) {
                const float f = sp.age / pr::kSplashLife;
                // crown rim: ~12 droplets on a growing ring, rising then collapsing
                const float rimR = 0.004f * sp.D * (0.6f + 1.6f * f), rimH = 0.0035f * sp.D * std::sin(3.14159f * f);
                const float a = 0.45f * (1.0f - f);
                const V3 L = dropL * 1.1f;
                for (int k = 0; k < 12; ++k) {
                    const float ang = k * 0.5236f + pr::u01(sp.seed) * 6.28f;
                    const V3 q(sp.pos.x + std::cos(ang) * rimR, sp.pos.y + rimH, sp.pos.z + std::sin(ang) * rimR);
                    float sx, sy, dd; if (!project(q, sx, sy, dd)) continue;
                    const float pxPerM = W / (2.0f * tf * dd);
                    const float rp = 0.0012f * pxPerM;   // sub-pixel droplets cover only part of the pixel
                    splat(sx, sy, dd - 0.02f, std::max(0.5f, rp), a * 0.7f * std::min(1.0f, (rp / 0.5f) * (rp / 0.5f) + 0.15f), L);
                }
                // secondary droplets thrown out on ballistic paths
                for (int k = 0; k < 5; ++k) {
                    const uint32_t hh = pr::hashU(sp.seed, uint32_t(k), 77);
                    const float ang = 6.283f * pr::u01(hh), vh = 0.4f + 0.8f * pr::u01(pr::hashU(hh, 1, 1)), vv = 0.6f + 0.9f * pr::u01(pr::hashU(hh, 2, 2));
                    const float t = sp.age;
                    const V3 q(sp.pos.x + std::cos(ang) * vh * t, sp.pos.y + vv * t - 4.9f * t * t, sp.pos.z + std::sin(ang) * vh * t);
                    if (q.y < 0) continue;
                    float sx, sy, dd; if (!project(q, sx, sy, dd)) continue;
                    const float pxPerM = W / (2.0f * tf * dd);
                    const float rp = 0.0009f * pxPerM;
                    splat(sx, sy, dd - 0.02f, std::max(0.5f, rp), a * 0.6f * std::min(1.0f, (rp / 0.5f) * (rp / 0.5f) + 0.15f), L);
                }
            });
        }
        if (dust.saltation > 0) {
            // saltating grains: hops of ~0.5-3 m at ~0.6 of the wind speed, 5-30 cm high (Bagnold; lab spread), cell 0.5 m
            const float u = 0.6f * windMs;
            const V3 sandL = V3(dust.s.sandAlbedo.x, dust.s.sandAlbedo.y, dust.s.sandAlbedo.z) * (Esun * (std::max(0.0f, toSun.y) / 3.14159f) + skyIrrUp) * 1.1f;
            const float cell = 0.5f;
            const int R2 = int(10.0f / cell);
            for (int ck = -R2; ck <= R2; ++ck) for (int ci = -R2; ci <= R2; ++ci) {
                const int n = int(dust.saltation * 3.0f + 0.5f);
                for (int k = 0; k < n; ++k) {
                    const uint32_t h0 = pr::hashU(uint32_t(ci + 4096), uint32_t(ck + 4096), uint32_t(k) * 31u + 5u);
                    const float hopT = 0.25f + 0.35f * pr::u01(h0), hopH = 0.05f + 0.25f * pr::u01(pr::hashU(h0, 1, 1));
                    const float ph = pr::u01(pr::hashU(h0, 2, 2)) * hopT;
                    const float cyc = std::floor((time + ph) / hopT), a = (time + ph - cyc * hopT) / hopT;
                    const uint32_t e = pr::hashU(h0, uint32_t(int(cyc) + 100000), 3);
                    // each hop starts somewhere in the cell (cells move with nothing: statistically stationary field)
                    const float x0 = (ci + pr::u01(e)) * cell, z0 = (ck + pr::u01(pr::hashU(e, 4, 4))) * cell;
                    auto pos = [&](float aa) { return V3(x0 + windDirD.x * u * hopT * aa, 4.0f * hopH * aa * (1 - aa), z0 + windDirD.z * u * hopT * aa); };
                    const V3 pa = pos(a), pb = pos(std::max(0.0f, a - shutter / hopT));
                    float ax, ay, da, bx, by, db;
                    if (!project(pa, ax, ay, da) || !project(pb, bx, by, db)) continue;
                    if (da < 0.4f || ax < -5 || ax > W + 5 || ay < -5 || ay > H + 5) continue;
                    const float pxPerM = W / (2.0f * tf * da);
                    const float wReal = 0.0006f * pxPerM, wpx = std::max(0.7f, wReal);
                    streak(ax, ay, bx, by, da, wpx, std::min(1.0f, 0.9f * wReal / wpx * 3.0f), sandL);
                }
            }
        }
        if (S > 0) {
            pr::FieldSettings sf;
            const float shCam = sky.sunUp ? sky.shadow.sample(0.0f, 0.002f, 0.0f, sky.cfg) : 0.0f;
            const V3 flakeL = V3(0.9f) * (skyIrrUp + Esun * (std::max(0.0f, toSun.y) * shCam * 0.25f / 3.14159f));
            pr::forEachFlake(camP, explicitRadius, time, S, wind, sf, [&](pr::P3 p, pr::P3 v, float D) {
                if (p.y < 0) return;
                const V3 pa(p.x, p.y, p.z), pb(p.x - v.x * shutter, p.y - v.y * shutter, p.z - v.z * shutter);
                float ax, ay, da, bx, by, db;
                if (!project(pa, ax, ay, da) || !project(pb, bx, by, db)) return;
                if (da > explicitRadius || da < 0.3f || ax < -10 || ax > W + 10 || ay < -10 || ay > H + 10) return;
                const float pxPerM = W / (2.0f * tf * da);
                const float defocus = da < 1.2f ? (1.2f - da) * 4.0f : 0.0f;
                const float wReal = D * 0.001f * pxPerM, wpx = std::max(0.8f, wReal + defocus);
                streak(ax, ay, bx, by, da, wpx, std::min(1.0f, 0.85f * std::min(1.0f, wReal / wpx) * 1.5f), flakeL);
            });
        }
    };

    std::vector<V3> hdr; std::vector<float> depthBuf;
    // camera-lens weather (UDS screen droplets / screen frost). LENSFX=1 enables; rate and frost amount are lab mappings:
    // drops/s on the lens = 0.6 x rain mm/h x how much the lens faces the fall direction (rain + wind drift);
    // frost grows when the air is below 0 C: amount = clamp(-T / 8 C) (or FROST=0..1)
    const bool lensFx = std::getenv("LENSFX") != nullptr;
    float fxTime = T0;
    auto lensWeather = [&](std::vector<std::array<float, 3>>& a) {
        if (!lensFx) return;
        if (R > 0 && !(S > 0 && tempC < 0)) {
            const V3 fall = normalize(V3(windDirD.x * windMs, -6.5f, windDirD.z * windMs));   // ~6.5 m/s typical drop speed
            const float facing = std::max(0.0f, -dot(fwd, fall)) * 0.7f + 0.3f;               // some drops always reach it (lab)
            solum::orrery::screenfx::applyDrops(a, W, H, fxTime, 0.6f * R * facing);
        }
        const float frost = std::getenv("FROST") ? std::stof(std::getenv("FROST")) : std::clamp(-tempC / 8.0f, 0.0f, 1.0f);
        solum::orrery::screenfx::applyFrost(a, W, H, frost);
    };
    auto finish = [&](const std::string& tag, double exposureIn) {
        std::vector<std::array<float, 3>> a(hdr.size());
        for (size_t i = 0; i < hdr.size(); ++i) a[i] = {hdr[i].x, hdr[i].y, hdr[i].z};
        lensWeather(a);
        double expo = exposureIn;
        if (expo <= 0) {
            std::vector<double> lum(hdr.size()), w(hdr.size(), 1.0);
            for (size_t i = 0; i < hdr.size(); ++i) lum[i] = 0.2126 * hdr[i].x + 0.7152 * hdr[i].y + 0.0722 * hdr[i].z;
            expo = solum::orrery::autoExposure(lum, w).exposure;
        }
        solum::orrery::bloom::apply(a, W, H, {});
        std::vector<glsl::vec3> g(hdr.size());
        (void)0;
        for (size_t i = 0; i < hdr.size(); ++i) g[i] = glsl::vec3(a[i][0], a[i][1], a[i][2]);
        frames::writePng(outDir + "/" + scenario + "_" + tag + ".png", W, H, g, float(expo));
        return expo;
    };
    renderFrame(T0, hdr, depthBuf);
    const double expo = finish("weather", -1.0);
    for (int f = 0; f < seq; ++f) {
        renderFrame(T0 + f / 30.0f, hdr, depthBuf); fxTime = T0 + f / 30.0f;
        char tag[32]; std::snprintf(tag, sizeof tag, "seq%03d", f);
        finish(tag, expo);
    }
    std::printf("{\"scenario\":\"%s\",\"preset\":\"%s\",\"time\":%g,\"rainMmH\":%.2f,\"snowMmH\":%.2f,\"windMs\":%.2f,\"wet\":%.2f,\"puddle\":%.2f,\"snowCover\":%.2f,\"deck\":%.3f,\"exposure\":%.4g}\n",
                scenario.c_str(), preset.c_str(), hhmm, R, S, windMs, wet, puddle, snowCover, sky.deck, expo);
    return 0;
}
