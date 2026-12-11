// Fluxter river + waterfall frames under the Orrery sky (CPU reference).
// A meandering channel (Manning speed), rocks with potential-flow parting and wakes, flow-mapped ripples that travel
// with the current, foam advected through the flow (stateless backward trace), a waterfall sheet that aerates with fall
// distance, plunge pool foam and mist. Water optics as the lake tool (Fresnel, refraction, absorption, glossy reflection).
// usage: render_fluxter_river <pkg> <out> <scenario> <preset> <hhmm> <W> <H> <yawDeg> <pitchDeg>
//   env T, SEQ, CAMX, CAMZ, CAMH
#include "frame_common.h"
#include "orrery_frame_sky.h"
#include "../../../apps/engine/src/main/cpp/orrery/SolumOrreryPrecipitation.h"
#include "../../../apps/engine/src/main/cpp/orrery/SolumOrreryExposure.h"
#include "../../../apps/engine/src/main/cpp/orrery/SolumOrreryBloom.h"
#include "../../../apps/engine/src/main/cpp/matter/SolumFluxterRiver.h"
#include <thread>

namespace pr = solum::orrery::precip;
namespace fx = solum::matter::fluxter;
using frames::cl::V3;
using frames::cl::dot;
using frames::cl::normalize;

static float vnoise0(float x, float z, uint32_t seed) {
    const int a = int(std::floor(x)), b = int(std::floor(z)); const float u = x - a, v = z - b;
    auto h = [&](int i, int j) { return pr::u01(pr::hashU(uint32_t(i), uint32_t(j), seed)); };
    const float su = u * u * (3 - 2 * u), sv = v * v * (3 - 2 * v);
    return (h(a, b) * (1 - su) + h(a + 1, b) * su) * (1 - sv) + (h(a, b + 1) * (1 - su) + h(a + 1, b + 1) * su) * sv;
}
static float vnoise(float x, float z, uint32_t seed) {
    const float a1 = 0.61f + seed * 0.37f, a2 = a1 + 1.1f;
    const float c1 = std::cos(a1), s1 = std::sin(a1), c2 = std::cos(a2), s2 = std::sin(a2);
    return 0.5f * (vnoise0(x * c1 - z * s1, x * s1 + z * c1, seed) + vnoise0(x * c2 - z * s2 + 17.3f, x * s2 + z * c2 + 5.1f, seed + 101u));
}

static fx::River river;
static fx::Waterfall fall;
static const float kCliffH = 6.0f, kUpLevel = 5.6f;

static float smooth01(float e0, float e1, float x) { const float t = std::clamp((x - e0) / (e1 - e0), 0.0f, 1.0f); return t * t * (3 - 2 * t); }

// scene terrain (labelled stand-in): channel carved in banks, a 6 m cliff with the waterfall, plunge pool, rocks
static float terrain(float x, float z) {
    const float lat = std::abs(river.lateral(x, z)), half = 0.5f * river.s.widthM;
    float h;
    if (lat < half) h = -river.s.depthM * (1.0f - (lat / half) * (lat / half)) - 0.05f;
    else { const float e = lat - half; h = -0.05f + std::min(e * 0.45f, 0.75f + (e - 1.67f) * 0.05f); }   // shelving gravel bank
    h += (vnoise(x / 4.0f, z / 4.0f, 5u) - 0.5f) * 0.25f + (lat > half ? (vnoise(x / 15.0f, z / 15.0f, 6u) - 0.3f) * 2.0f * smooth01(half, half + 8, lat) : 0.0f);
    // plunge pool
    const float px = x - river.centerX(fall.lipZ + 3), pz = z - (fall.lipZ + 3.0f);
    const float pd = std::sqrt(px * px + pz * pz);
    if (pd < 6.5f) h = std::min(h, -2.2f * (1 - (pd / 6.5f) * (pd / 6.5f)) - 0.05f);
    // cliff: upstream ground is kCliffH higher; rock face with ledges
    // the face line wanders (buttresses and gullies at several scales); the face is steep but not a wall
    const float faceOff = (vnoise0(x * 0.15f, 1.0f, 7u) - 0.5f) * 3.0f + (vnoise0(x * 0.6f, 2.0f, 8u) - 0.5f) * 1.2f + (vnoise0(x * 2.3f, 3.0f, 10u) - 0.5f) * 0.35f;
    const bool inFall = std::abs(river.lateral(x, fall.lipZ)) < fall.halfWidth + 0.5f;
    const float up = smooth01(fall.lipZ + 0.3f, fall.lipZ - 1.1f, z + (inFall ? 0.0f : faceOff));
    h += up * kCliffH;
    // rocks in the stream
    for (const auto& r : river.rocks) {
        const float dx = x - r.x, dz = z - r.z, d2 = dx * dx + dz * dz;
        if (d2 < r.radius * r.radius) h = std::max(h, -0.3f + std::sqrt(r.radius * r.radius - d2) * 1.3f + (vnoise(x * 4, z * 4, 9u) - 0.5f) * 0.08f);
    }
    return h;
}
static V3 terrainNormal(float x, float z) {
    const float e = 0.05f;
    return normalize(V3(terrain(x - e, z) - terrain(x + e, z), 2 * e, terrain(x, z - e) - terrain(x, z + e)));
}
static float marchTerrain(V3 o, V3 d, float tMax) {
    float t = 0.02f, prev = 0;
    while (t < tMax) {
        const V3 p = o + d * t;
        const float gap = p.y - terrain(p.x, p.z);
        if (gap < 0) {
            float a = prev, b = t;
            for (int i = 0; i < 8; ++i) { const float m = 0.5f * (a + b); const V3 q = o + d * m; if (q.y - terrain(q.x, q.z) < 0) b = m; else a = m; }
            return 0.5f * (a + b);
        }
        prev = t;
        t += std::clamp(gap * 0.4f, 0.02f + t * 0.002f, 4.0f);
    }
    return -1;
}

int main(int argc, char** argv) {
    if (argc < 10) { std::fprintf(stderr, "usage\n"); return 2; }
    const std::string outDir = argv[2], scenario = argv[3], preset = argv[4];
    const float hhmm = std::stof(argv[5]); const int W = std::stoi(argv[6]), H = std::stoi(argv[7]);
    const float yaw = std::stof(argv[8]) * 0.01745329f, pitch = std::stof(argv[9]) * 0.01745329f;
    const float T0 = std::getenv("T") ? std::stof(std::getenv("T")) : 10.0f;
    const int seq = std::getenv("SEQ") ? std::stoi(std::getenv("SEQ")) : 0;

    const auto pkg = solum::orrery::harness::loadPackage(argv[1]);
    frames::FrameSky sky;
    sky.build(pkg, preset, hhmm, outDir + "/..", 0.002f);
    const auto& st = sky.c->getState();
    const float R = pr::rainRateFromUds(st.precipitation.rain);

    fx::RiverSettings rs; river.build(rs);
    fall = {-45.0f, kUpLevel, 0.0f, 0.5f * rs.widthM - 0.6f, river.meanSpeed * 1.15f};
    river.rocks = {{river.centerX(-22) + 1.2f, -22, 0.7f}, {river.centerX(-12) - 1.6f, -12, 0.55f}, {river.centerX(-4) + 0.6f, -4, 0.5f},
                   {river.centerX(-30) - 0.5f, -30, 0.45f}};
    // short-wave detail spectrum carried by the current (river surface roughness ~ wind ripples + turbulence)
    fx::WaterBodySettings dws; dws.windMs = 3.0f + pr::windFromUds(st.wind.speed) * 0.3f; dws.fetchM = 40.0f; dws.components = 24; dws.directionsPerBand = 3;
    dws.spreadS = 2.0f; dws.windDirX = 0; dws.windDirZ = 1;
    fx::WaterBody detail; detail.build(dws);
    std::fprintf(stderr, "toSun %.2f %.2f %.2f; ", sky.L.lights[0].toLight.x, sky.L.lights[0].toLight.y, sky.L.lights[0].toLight.z);
    std::fprintf(stderr, "%s: river mean speed %.2f m/s (Manning n=%.3f S=%.3f), waterfall %.1f m, rain %.1f mm/h\n",
                 preset.c_str(), river.meanSpeed, rs.manningN, rs.slope, kUpLevel, R);

    const float camX = std::getenv("CAMX") ? std::stof(std::getenv("CAMX")) : 7.5f;
    const float camZ = std::getenv("CAMZ") ? std::stof(std::getenv("CAMZ")) : 6.0f;
    const float camH = std::getenv("CAMH") ? std::stof(std::getenv("CAMH")) : 1.7f;
    const V3 cam(camX, std::max(terrain(camX, camZ), 0.0f) + camH, camZ);
    const V3 fwd(std::sin(yaw) * std::cos(pitch), std::sin(pitch), -std::cos(yaw) * std::cos(pitch));
    const V3 right = normalize(V3(-fwd.z, 0, fwd.x)), up(right.y * fwd.z - right.z * fwd.y, right.z * fwd.x - right.x * fwd.z, right.x * fwd.y - right.y * fwd.x);
    const float tf = std::tan(0.5f * 65.0f * 0.01745329f), tv = tf * float(H) / float(W), pixAng = 2.0f * tf / W;

    const V3 Esun = sky.sunAtGround();
    const V3 toSun = sky.L.lights[0].toLight;
    V3 skyIrrUp(0.0f);
    {
        int n = 0;
        for (int e = 0; e < 6; ++e) for (int a = 0; a < 12; ++a) {
            const float el = std::asin((e + 0.5f) / 6.0f), az = a * 0.5235988f;
            skyIrrUp += sky.radiance(V3(std::sin(az) * std::cos(el), std::sin(el), -std::cos(az) * std::cos(el)), 12); ++n;
        }
        skyIrrUp = skyIrrUp * (1.0f / n);
    }
    const float sigmaRain = pr::rainExtinctionPerM(R);
    const V3 hazeL = skyIrrUp * 0.9f;
    const float absorb[3] = {0.34f + 0.15f, 0.0565f + 0.12f, 0.0092f + 0.16f};   // pure water + river particles/CDOM (labelled)
    const float scat[3] = {0.10f, 0.12f, 0.11f};

    auto sunShadow = [&](V3 p) { return sky.sunUp ? sky.shadow.sample(p.x / 1000.0f, std::max(0.0f, p.y) / 1000.0f, p.z / 1000.0f, sky.cfg) : 0.0f; };
    auto shadeTerrain = [&](V3 p, V3 viewD) {
        const V3 n = terrainNormal(p.x, p.z);
        const float lat = std::abs(river.lateral(p.x, p.z)), half = 0.5f * river.s.widthM;
        V3 alb;
        if (n.y < 0.7f) {   // rock face: sedimentary strata, iron staining, dark wet streaks below seeps, moss on ledges
            const float strata = vnoise0(p.y * 2.6f + vnoise0(p.x * 0.3f, 0, 11u) * 1.5f, 0.5f, 12u);
            alb = V3(0.27f, 0.25f, 0.22f) * (0.7f + 0.5f * strata) + V3(0.04f, 0.015f, 0.0f) * vnoise0(p.x * 0.8f, p.y * 0.5f, 13u);
            const float seep = smooth01(0.6f, 0.85f, vnoise0(p.x * 1.7f, 0.3f, 14u)) * smooth01(kCliffH, kCliffH - 3.0f, p.y);
            alb = alb * (1 - 0.45f * seep);
            if (n.y > 0.35f) alb = alb * 0.6f + V3(0.05f, 0.08f, 0.03f) * 0.8f;   // ledges hold moss/soil
        }
        else if (lat < half + 0.8f && p.y < 0.8f) alb = V3(0.28f, 0.25f, 0.20f);   // gravel / wet bank
        else alb = V3(0.09f, 0.13f, 0.05f);                                     // grass
        for (const auto& r : river.rocks) { const float dx = p.x - r.x, dz = p.z - r.z; if (dx * dx + dz * dz < r.radius * r.radius * 1.1f) alb = V3(0.24f, 0.23f, 0.22f); }
        alb = alb * (0.8f + 0.4f * vnoise(p.x * 3, p.z * 3 + p.y * 2, 21u));
        float rough = 0.9f;
        // wet band at the waterline, wet spray zone near the waterfall
        const float level = p.z < fall.lipZ ? kUpLevel : 0.0f;
        if (p.y < level + 0.15f) { alb = alb * 0.6f; rough = 0.3f; }
        const float dfall = std::abs(p.z - (fall.lipZ + 2.5f));
        if (dfall < 6.0f && p.y < kCliffH + 0.5f) { alb = alb * (1 - 0.35f * (1 - dfall / 6.0f)); rough = std::min(rough, 0.35f); }
        if (R > 0) { alb = alb * (1 - 0.35f * st.surface.wetness); rough = std::min(rough, 0.9f - 0.6f * st.surface.wetness); }
        const float sh = sunShadow(p);
        V3 col = alb * (Esun * (std::max(0.0f, dot(n, toSun)) * sh / 3.14159265f) + skyIrrUp * (0.55f + 0.45f * n.y));
        if (rough < 0.6f && sh > 0) {
            const V3 hv = normalize(toSun - viewD); const float a = rough * rough, nh = std::max(0.0f, dot(n, hv));
            const float dn = nh * nh * (a * a - 1) + 1;
            col += Esun * (a * a / (3.14159f * dn * dn) * 0.04f * std::max(0.0f, dot(n, toSun)) * sh * 0.25f);
        }

        return col;
    };

    // foam: traced backward through the flow; sources at rock fronts, rock wakes and the plunge pool
    auto foamAt = [&](float x, float z, float t) {
        float px = x, pz = z, acc = 0;
        const float dt = 0.4f, life = 5.0f;
        for (int i = 0; i < 14; ++i) {
            float vx, vz, wk; river.flow(px, pz, vx, vz, wk);
            const float age = i * dt;
            float src = wk * 0.6f;
            for (const auto& r : river.rocks) {
                const float dx = px - r.x, dz = pz - r.z, d = std::sqrt(dx * dx + dz * dz);
                if (d < r.radius * 1.35f && dz < 0.2f * r.radius) src = std::max(src, 1.0f - (d - r.radius) / (0.35f * r.radius));
            }
            const float plx = px - river.centerX(fall.lipZ + 3), plz = pz - fall.sheetZ(0.0f);
            const float pd = std::sqrt(plx * plx + plz * plz);
            src = std::max(src, std::clamp(1.4f - pd / 3.0f, 0.0f, 1.0f));
            acc += src * std::exp(-age / life) * (dt / 1.2f);
            px -= vx * dt; pz -= vz * dt;
        }
        (void)t;
        return std::clamp(acc, 0.0f, 1.0f);
    };

    auto waterRadiance = [&](V3 d, V3 p0, float tHit, float time, float level, auto&& traceSurroundings) {
        const float foot = tHit * pixAng / std::sqrt(std::max(0.03f, std::abs(d.y)));
        float vx, vz, wk; river.flow(p0.x, p0.z, vx, vz, wk);
        if (level > 1.0f) { vx = 0; vz = river.meanSpeed; wk = 0; }   // above the falls: plain stream
        // approach to the lip: the surface draws down and speeds up (smooth glassy tongue)
        float sx = 0, sz = 0;
        float unresolved = 0;
        auto det = [&](float x, float z, float, float& ox, float& oz) {
            const auto s = detail.sample(x, z, time, foot);
            ox = -s.nx / s.ny; oz = -s.nz / s.ny; unresolved = s.unresolvedSlopeVar;
        };
        fx::flowMappedSlope(p0.x, p0.z, vx, vz, time, 1.6f, det, sx, sz);
        const float rough = 1.0f + 2.5f * wk;   // turbulence behind rocks
        sx *= rough; sz *= rough;
        if (level > 1.0f) { const float glass = smooth01(fall.lipZ - 6, fall.lipZ, p0.z); sx *= 1 - 0.8f * glass; sz *= 1 - 0.8f * glass; }
        if (R > 0) { float rx, rz; pr::rippleSlope(p0.x, p0.z, time, R, rx, rz); const float fade = std::exp(-(foot / 0.006f) * (foot / 0.006f)); sx += rx * fade; sz += rz * fade; }
        V3 n = normalize(V3(-sx, 1, -sz));
        if (dot(n, d) > 0) n = normalize(n - d * (dot(n, d) + 0.01f));
        const float cosI = std::max(0.0f, -dot(d, n)), F = fx::fresnelWater(cosI);
        const float var = unresolved * rough * rough + 0.002f * wk;
        // glossy reflection, fixed Vogel pattern
        const int nr = var > 1e-4f ? 8 : 1;
        V3 Lr(0.0f);
        for (int k = 0; k < nr; ++k) {
            V3 nk = n;
            if (nr > 1) { const float u1 = (k + 0.5f) / nr, ang = k * 2.39996323f, g = std::sqrt(-2 * std::log(1 - u1 * 0.95f)) * std::sqrt(var * 0.5f);
                          nk = normalize(n + V3(g * std::cos(ang), 0, g * std::sin(ang))); }
            V3 r = normalize(d - nk * (2 * dot(d, nk)));
            if (r.y < 0.005f) r = normalize(V3(r.x, 0.005f, r.z));
            Lr += traceSurroundings(p0 + V3(0, 0.01f, 0), r);
        }
        Lr = Lr * (1.0f / nr);
        V3 spec(0.0f);
        const float sh = sunShadow(p0);
        if (sky.sunUp && sh > 0) {
            const float a2 = std::max(2.0f * var, 2e-4f);
            const V3 hv = normalize(toSun - d); const float nh = std::max(0.0f, dot(n, hv)), nl = std::max(0.0f, dot(n, toSun));
            const float dn = nh * nh * (a2 - 1) + 1, D = a2 / (3.14159f * dn * dn);
            const float k = std::sqrt(a2) * 0.5f, G = (cosI / (cosI * (1 - k) + k)) * (nl / (nl * (1 - k) + k));
            if (2.0f * var > 2e-4f) spec = Esun * (D * G * fx::fresnelWater(std::max(0.0f, dot(hv, toSun))) / std::max(1e-3f, 4 * cosI) * sh);
        }
        // refraction to the bed with absorption and in-water scattering
        const float eta = 1.0f / 1.333f, c2 = 1 - eta * eta * (1 - cosI * cosI);
        const V3 tdir = normalize(d * eta + n * (eta * cosI - std::sqrt(std::max(0.0f, c2))));
        const float tB = marchTerrain(p0 - V3(0, 0.005f, 0), tdir, 12.0f);
        const float path = tB > 0 ? tB : 12.0f;
        V3 Lu(0.0f);
        V3 bedCol(0.0f);
        if (tB > 0) { const V3 q = p0 + tdir * tB; const V3 bn = terrainNormal(q.x, q.z);
                      bedCol = V3(0.28f, 0.25f, 0.20f) * (0.8f + 0.4f * vnoise(q.x * 3, q.z * 3, 21u)) * std::max(0.3f, bn.y); }
        for (int c = 0; c < 3; ++c) {
            const float ext = absorb[c] + scat[c], Tv = std::exp(-ext * path);
            const float Ed = (c == 0 ? Esun.x : c == 1 ? Esun.y : Esun.z) * std::max(0.0f, toSun.y) * sh + (c == 0 ? skyIrrUp.x : c == 1 ? skyIrrUp.y : skyIrrUp.z) * 3.14159f;
            const float kd = ext * 1.2f;
            float scatL = 0; const int N = 6;
            for (int i = 0; i < N; ++i) { const float s = (i + 0.5f) / N * path; scatL += std::exp(-kd * (-tdir.y * s)) * std::exp(-ext * s) * (path / N); }
            scatL *= scat[c] * Ed / (4 * 3.14159f);
            const float bedDepth = std::max(0.0f, level - (p0 + tdir * path).y);
            const float bed = (c == 0 ? bedCol.x : c == 1 ? bedCol.y : bedCol.z) / 3.14159f * Ed * std::exp(-kd * bedDepth) * Tv;
            (c == 0 ? Lu.x : c == 1 ? Lu.y : Lu.z) = (scatL + bed) * (1 - F);
        }
        V3 col = Lr * F + spec + Lu;
        // foam: advected, textured by an advected lace (two-phase like the ripples)
        if (level < 1.0f) {
            const float fm = foamAt(p0.x, p0.z, time);
            if (fm > 0.01f) {
                const float f1 = std::fmod(time / 2.0f, 1.0f), f2 = std::fmod(time / 2.0f + 0.5f, 1.0f), w1 = 1 - std::abs(2 * f1 - 1);
                const float l1 = vnoise((p0.x - vx * f1 * 2) * 3.5f, (p0.z - vz * f1 * 2) * 1.8f, 51u), l2 = vnoise((p0.x - vx * f2 * 2) * 3.5f + 7, (p0.z - vz * f2 * 2) * 1.8f, 52u);
                const float lace = std::clamp((l1 * w1 + l2 * (1 - w1)) * 2.4f - 0.6f + fm * 0.8f, 0.0f, 1.0f);
                const float a = std::clamp(fm * 1.3f, 0.0f, 1.0f) * lace;
                const V3 Lf = V3(0.8f) * (Esun * (std::max(0.0f, toSun.y) * sh / 3.14159f) + skyIrrUp);
                col = col * (1 - a) + Lf * a;
            }
        }
        return col;
    };

    // surroundings for reflections: terrain or sky (no water-in-water)
    auto traceSurroundings = [&](V3 o, V3 d) {
        const float tR = marchTerrain(o, d, 400.0f);
        if (tR > 0) return shadeTerrain(o + d * tR, d);
        return sky.radiance(d, 12);
    };

    std::vector<V3> hdr(size_t(W) * H);
    std::vector<float> depthBuf(size_t(W) * H, 1e30f);
    const float windMsLocal = pr::windFromUds(st.wind.speed), wdirL = st.wind.directionDeg * 0.01745329f;
    const V3 mistDrift = V3(std::sin(wdirL), 0, -std::cos(wdirL)) * (0.12f * windMsLocal);   // plume lean per metre of rise
    // rainbow colour for a view direction: Gaussian bands at the primary (R 42.3, G 41.6, B 40.8 deg) and secondary
    // (reversed, ~50.5-53 deg, ~0.43 x) bow angles from the antisolar point (Descartes/Newton, src); band width ~0.5 deg
    // (sun disc + drop size spread, lab). Returns a multiplier on the sun irradiance (lab strength).
    auto rainbow = [&](V3 d) {
        if (!sky.sunUp || toSun.y > 0.72f) return V3(0.0f);
        const float g = std::acos(std::clamp(dot(d, toSun * -1.0f), -1.0f, 1.0f)) * 57.29578f;
        auto band = [&](float c, float w) { return std::exp(-((g - c) / w) * ((g - c) / w)); };
        V3 b(band(42.3f, 0.55f), band(41.6f, 0.55f), band(40.8f, 0.55f));
        b += V3(band(50.4f, 0.8f), band(51.5f, 0.8f), band(52.6f, 0.8f)) * 0.43f;
        // supernumerary-free; dim the inside of the bow less than the outside (Alexander's dark band is outside primary)
        if (g < 40.5f) b += V3(0.06f);
        return b * (1.0f / (4 * 3.14159f));
    };

    // ---- waterfall VFX: water ropes/drops leaving the sheet, impact spray plume, splashes (deterministic slots, no history)
    auto splat = [&](float sx, float sy, float depth, float rpx, float alpha, V3 L, float softM, bool streakTex, uint32_t seed) {
        const int x0 = std::max(0, int(sx - rpx - 1)), x1 = std::min(W - 1, int(sx + rpx + 1));
        const int y0 = std::max(0, int(sy - rpx - 1)), y1 = std::min(H - 1, int(sy + rpx + 1));
        for (int y = y0; y <= y1; ++y) for (int x = x0; x <= x1; ++x) {
            const size_t i = size_t(y) * W + x;
            const float dz = depthBuf[i] - depth;
            if (dz <= 0) continue;
            const float dx = (x + 0.5f - sx) / std::max(0.5f, rpx), dy = (y + 0.5f - sy) / std::max(0.5f, rpx), r2 = dx * dx + dy * dy;
            if (r2 > 1.0f) continue;
            float a = alpha * (1 - r2) * (1 - r2);
            V3 Lp = L;
            if (streakTex) {
                const float nz = vnoise(dx * 2.2f + seed % 97, dy * 2.2f + (seed >> 8) % 89, 81u) * 0.65f + vnoise(dx * 5.0f + seed % 53, dy * 5.0f, 82u) * 0.35f;
                a *= smooth01(0.25f, 0.7f, nz * 0.75f + 0.35f * (1 - r2));
                // billow shading: lit from above, the underside and the core are in the cloud's own shadow
                Lp = L * (0.55f + 0.45f * std::clamp(0.5f - dy * 0.6f + (nz - 0.5f) * 0.6f, 0.0f, 1.0f));
            }
            a *= std::clamp(dz / softM, 0.0f, 1.0f);   // soft particles: fade where the sprite meets geometry
            if (a < 1e-4f) continue;
            hdr[i] = hdr[i] * (1 - a) + Lp * a;
        }
    };
    auto project = [&](V3 p, float& sx, float& sy, float& depth) {
        const V3 v = p - cam; depth = dot(v, fwd);
        if (depth < 0.2f) return false;
        sx = (dot(v, right) / depth / tf * 0.5f + 0.5f) * W; sy = (0.5f - dot(v, up) / depth / tv * 0.5f) * H;
        return true;
    };
    auto waterfallVfx = [&](float time) {
        const float hph = 0.6f;   // droplet-cloud phase function anisotropy (forward scattering, lab)
        auto lightAt = [&](V3 p, V3 viewD, float albedo) {
            const float sh = sunShadow(p);
            const float cosT = dot(viewD, toSun);
            const float ph = (1 - hph * hph) / (4 * 3.14159f * std::pow(1 + hph * hph - 2 * hph * cosT, 1.5f));
            return (Esun * (sh * (ph * 2.2f + 0.08f)) + Esun * (sh * 1.0f) * rainbow(viewD) * 1.2f + skyIrrUp) * albedo;
        };
        const float fallH = fall.lipY;
        // 1) ropes and drops detaching from the sheet face (ballistic with drag), motion-blurred
        {
            const int slots = 2600;
            for (int k = 0; k < slots; ++k) {
                const uint32_t h = pr::hashU(uint32_t(k), 11u, 0xFA11u);
                const float life = 0.6f + 0.6f * pr::u01(h);
                const float ph0 = pr::u01(pr::hashU(h, 1, 1)) * life;
                const float cyc = std::floor((time + ph0) / life), age = time + ph0 - cyc * life;
                const uint32_t e = pr::hashU(h, uint32_t(cyc), 2);
                const float lat0 = (pr::u01(e) * 2 - 1) * (fall.halfWidth + 0.2f);
                const float y0 = fallH - (0.15f + 0.85f * pr::u01(pr::hashU(e, 3, 3))) * fallH * 0.9f;
                const float vy0 = -std::sqrt(2 * 9.81f * (fallH - y0));
                const float vz0 = fall.speed + 0.6f + 2.2f * pr::u01(pr::hashU(e, 4, 4)), vx0 = (pr::u01(pr::hashU(e, 5, 5)) - 0.5f) * 1.6f;
                const float kd = 0.8f;   // linear drag 1/s for mm-cm drops (lab)
                auto pos = [&](float t) {
                    const float f = (1 - std::exp(-kd * t)) / kd;
                    return V3(river.centerX(fall.lipZ) + lat0 + vx0 * f, y0 + vy0 * f - 9.81f / kd * (t - f), fall.sheetZ(y0) + (vz0 - fall.speed) * f + fall.speed * f);
                };
                const V3 p = pos(age);
                if (p.y < 0.0f) continue;
                const V3 q = pos(std::max(0.0f, age - 1.0f / 60));
                float ax, ay, da, bx, by, db;
                if (!project(p, ax, ay, da) || !project(q, bx, by, db)) continue;
                const float sizeM = 0.02f + 0.06f * pr::u01(pr::hashU(e, 6, 6));
                const float rpx = std::max(0.6f, sizeM * W / (2 * tf * da));
                const V3 L = lightAt(p, normalize(p - cam), 0.9f);
                const float len = std::hypot(bx - ax, by - ay);
                const int n = std::max(1, int(len / std::max(0.7f, rpx)));
                const float a = std::min(0.9f, 0.85f * rpx / std::max(rpx, len) * 1.8f) * std::min(1.0f, age * 8);
                for (int i = 0; i <= n; ++i) { const float f = float(i) / n; splat(ax + (bx - ax) * f, ay + (by - ay) * f, da, rpx, a, L, 0.3f, false, e); }
            }
        }
        // 2) impact spray plume: droplets thrown out of the plunge line, decelerating in air, spreading and fading
        {
            const int slots = 4200;
            const float zImp = fall.sheetZ(0.0f);
            const float vImp = fall.fallSpeed(0.0f);
            for (int k = 0; k < slots; ++k) {
                const uint32_t h = pr::hashU(uint32_t(k), 21u, 0x5B4Au);
                const float life = 1.6f + 2.4f * pr::u01(h);
                const float ph0 = pr::u01(pr::hashU(h, 1, 1)) * life;
                const float cyc = std::floor((time + ph0) / life), age = time + ph0 - cyc * life;
                const uint32_t e = pr::hashU(h, uint32_t(cyc), 2);
                const float lat0 = (pr::u01(e) * 2 - 1) * fall.halfWidth;
                // launch: mostly downstream/outward and up, speed a fraction of the impact speed (lab 0.15-0.45)
                const float ang = (pr::u01(pr::hashU(e, 3, 3)) - 0.5f) * 2.6f;
                const float sp = vImp * (0.15f + 0.3f * pr::u01(pr::hashU(e, 4, 4)));
                const float up0 = 0.35f + 0.6f * pr::u01(pr::hashU(e, 5, 5));
                const V3 v0(std::sin(ang) * sp * (1 - up0 * 0.5f), sp * up0, std::cos(ang) * sp * (1 - up0 * 0.5f));
                const float kd = 1.6f;   // strong drag: fine spray slows quickly, then drifts and rises with the entrained air
                const float f = (1 - std::exp(-kd * age)) / kd;
                const float sink = 0.6f;   // settling minus entrained updraft (m/s), lab
                V3 p(river.centerX(fall.lipZ) + lat0 + v0.x * f + mistDrift.x * age * 2.0f, 0.1f + v0.y * f - sink * (age - f) + 0.35f * age * age * 0.2f, zImp + 0.3f + v0.z * f + mistDrift.z * age * 2.0f);
                if (p.y < 0.0f) p.y = 0.0f;
                float sx, sy, dd;
                if (!project(p, sx, sy, dd)) continue;
                const float u = age / life;
                const float sizeM = (0.18f + 0.9f * u) * (0.5f + 0.9f * pr::u01(pr::hashU(e, 6, 6)));
                const float rpx = sizeM * W / (2 * tf * dd);
                if (rpx < 0.5f) continue;
                const float a = 0.5f * std::pow(1 - u, 1.3f) * std::min(1.0f, age * 6);
                splat(sx, sy, dd, rpx, a, lightAt(p, normalize(p - cam), 0.95f), 0.8f, true, e);
            }
        }
    };

    auto renderFrame = [&](float time) {
        std::vector<std::thread> pool;
        for (int th = 0; th < 3; ++th) pool.emplace_back([&, th] {
            for (int y = th; y < H; y += 3) for (int x = 0; x < W; ++x) {
                const V3 d = normalize(fwd + right * (((x + 0.5f) / W * 2 - 1) * tf) + up * ((1 - (y + 0.5f) / H * 2) * tv));
                // primary: nearest of terrain, downstream water (y=0, z > lip), upstream water (y=kUpLevel, z < lip)
                float tBest = marchTerrain(cam, d, 600.0f); int what = tBest > 0 ? 0 : -1; if (tBest < 0) tBest = 1e30f;
                float level = 0;
                for (int w = 0; w < 2; ++w) {
                    const float lv = w == 0 ? 0.0f : kUpLevel;
                    if (std::abs(d.y) < 1e-5f) continue;
                    const float t = (lv - cam.y) / d.y;
                    if (t <= 0 || t >= tBest) continue;
                    const V3 p = cam + d * t;
                    if ((w == 0) != (p.z > fall.lipZ)) continue;
                    if (terrain(p.x, p.z) >= lv) continue;
                    tBest = t; what = 1; level = lv;
                }
                // waterfall sheet: z(t) = sheetZ(y(t)); search for a sign change inside the falls' box
                float tSheet = -1;
                {
                    const float z0 = fall.lipZ - 0.2f, z1 = fall.sheetZ(0.0f) + 0.3f;
                    float ta = std::abs(d.z) > 1e-5f ? (z0 - cam.z) / d.z : -1, tb = std::abs(d.z) > 1e-5f ? (z1 - cam.z) / d.z : -1;
                    if (ta > tb) std::swap(ta, tb);
                    ta = std::max(ta, 0.01f); tb = std::min(tb, tBest);
                    if (tb > ta) {
                        auto g = [&](float t) { const V3 p = cam + d * t; return p.z - fall.sheetZ(std::clamp(p.y, 0.0f, fall.lipY)); };
                        float prevT = ta, prevG = g(ta);
                        for (int i = 1; i <= 32; ++i) {
                            const float t = ta + (tb - ta) * i / 32, gv = g(t);
                            if ((gv > 0) != (prevG > 0)) {
                                float a = prevT, b = t, ga = prevG;
                                for (int k = 0; k < 10; ++k) { const float m = 0.5f * (a + b), gm = g(m); if ((gm > 0) == (ga > 0)) { a = m; ga = gm; } else b = m; }
                                const V3 p = cam + d * (0.5f * (a + b));
                                if (p.y > 0.0f && p.y < fall.lipY && std::abs(river.lateral(p.x, fall.lipZ)) < fall.halfWidth) { tSheet = 0.5f * (a + b); break; }
                            }
                            prevT = t; prevG = gv;
                        }
                    }
                }
                V3 col; float dist = tBest;
                if (what == 0) col = shadeTerrain(cam + d * tBest, d);
                else if (what == 1) col = waterRadiance(d, cam + d * tBest, tBest, time, level, traceSurroundings);
                else { col = sky.radiance(d, 20); dist = 3000; }
                if (tSheet > 0) {
                    const V3 p = cam + d * tSheet;
                    const float fallH = fall.lipY;
                    const float drop = fall.lipY - p.y, aer = fall.aeration(p.y), vf = fall.fallSpeed(p.y);
                    const float lat = river.lateral(p.x, fall.lipZ);
                    // water ropes: anisotropic fbm, long along the fall and scrolling with the local fall speed. The
                    // scroll uses the travelled distance s(y) = integral of v so streaks stretch as the water accelerates.
                    const float sTrav = drop + time * fall.speed + 4.9f * 0.0f;
                    auto ropes = [&](float l, float yy) {
                        float v = 0, w = 0.5f, f = 3.0f;
                        for (int o = 0; o < 4; ++o) { v += w * vnoise0(l * f + o * 7.3f, yy * f * 0.05f, 61u + o); w *= 0.55f; f *= 2.1f; }
                        return v / 0.9f;
                    };
                    const float yy = (p.y + vf * time);
                    const float streak = ropes(lat, yy);
                    (void)sTrav;
                    // fingers: the sheet tears into separate ropes with fall distance; ragged, widening edges
                    const float rag = (vnoise0(p.y * 0.9f + vf * time * 0.25f, lat > 0 ? 3.0f : 9.0f, 63u) - 0.5f) * (0.2f + 1.4f * aer);
                    const float edge = smooth01(fall.halfWidth + rag, fall.halfWidth + rag - 0.35f, std::abs(lat));
                    // the sheet stays continuous; it only tears into separate ropes in the lowest part and at the edges
                    const float low = smooth01(0.55f, 0.95f, drop / fallH);
                    const float edgeTear = smooth01(fall.halfWidth - 1.2f, fall.halfWidth, std::abs(lat));
                    const float tear = (0.05f + 0.35f * std::max(low, edgeTear));
                    const float body = smooth01(tear, tear + 0.15f, streak);
                    const float op = std::clamp(0.55f * (1 - aer) + (0.75f + 0.25f * body) * aer, 0.0f, 1.0f) * edge * (0.25f + 0.75f * body);
                    // normal: the sheet faces +z, tilted by the trajectory, bumped by the rope relief (for a wet sheen)
                    const float e = 0.02f;
                    const float gx = (ropes(lat + e, yy) - ropes(lat - e, yy)) / (2 * e);
                    const float vzv = fall.speed, vyv = -std::sqrt(2 * 9.81f * std::max(0.0f, drop));
                    V3 nsh = normalize(V3(0, vzv, -vyv));   // perpendicular to the velocity, pointing out (+z, up)
                    nsh = normalize(nsh + V3(-gx * 0.15f, 0, 0));
                    const float sh = sunShadow(p);
                    const float ndl = dot(nsh, toSun);
                    // aerated water: strongly multiple-scattering (albedo ~0.85, lab); wrap lighting + transmission when
                    // the sun is behind the sheet (it glows)
                    const float wrap = std::max(0.0f, (ndl + 0.5f) / 1.5f), back = std::max(0.0f, -ndl) * 0.45f;
                    const V3 white = V3(0.62f + 0.38f * streak) * (Esun * ((wrap + back) * sh / 3.14159f) + skyIrrUp * (0.85f + 0.15f * nsh.y));
                    // glassy un-aerated water near the lip: Fresnel reflection of the sky + the rock seen through it
                    const float cosI = std::max(0.05f, -dot(d, nsh)), Fr = fx::fresnelWater(cosI);
                    V3 rr = normalize(d - nsh * (2 * dot(d, nsh))); if (rr.y < 0.02f) rr = normalize(V3(rr.x, 0.02f, rr.z));
                    const V3 glassy = col * V3(0.42f, 0.5f, 0.42f) * (1 - Fr) + sky.radiance(rr, 8) * Fr;
                    V3 sheet = glassy * (1 - aer) + white * aer;
                    // wet sheen on the ropes
                    if (sh > 0) {
                        const V3 hv = normalize(toSun - d); const float a2 = 0.06f, nh = std::max(0.0f, dot(nsh, hv));
                        const float dn = nh * nh * (a2 - 1) + 1;
                        sheet += Esun * (a2 / (3.14159f * dn * dn) * Fr * std::max(0.0f, ndl) * sh * 0.25f * (1 - 0.6f * aer));
                    }
                    col = col * (1 - op) + sheet * op;
                    dist = std::min(dist, tSheet);
                }
                // mist: rising, wind-drifted cloud of fine droplets over the plunge pool; forward-scattering (HG g=0.7);
                // primary and secondary rainbow at the Descartes angles around the antisolar point
                {
                    const V3 P(river.centerX(fall.lipZ + 3), 0.0f, fall.sheetZ(0.0f) + 1.0f);
                    const float tEnd = std::min(dist, 90.0f);
                    float Tm = 1; V3 Lm(0.0f);
                    const int N = 32;
                    const float cosT = dot(d, toSun);
                    const float ph = (1 - 0.49f) / (4 * 3.14159f * std::pow(1 + 0.49f - 1.4f * cosT, 1.5f));
                    const V3 bow = rainbow(d) * 0.35f;
                    for (int i = 0; i < N; ++i) {
                        const float t = (i + 0.5f) / N * tEnd; const V3 p = cam + d * t;
                        // the plume leans downstream with the outflow and the wind
                        const float dx = p.x - P.x - mistDrift.x * std::max(0.0f, p.y), dz = p.z - P.z - mistDrift.z * std::max(0.0f, p.y) - 0.25f * std::max(0.0f, p.y);
                        const float r = std::sqrt(dx * dx + dz * dz);
                        if (r > 18) continue;
                        const float billow = vnoise(p.x * 0.45f - mistDrift.x * time * 0.3f, (p.y - time * 0.9f) * 0.5f + p.z * 0.35f, 71u) * 0.6f +
                                             vnoise(p.x * 1.3f, (p.y - time * 1.6f) * 1.2f + p.z, 72u) * 0.4f;
                        const float rho = 0.55f * std::exp(-r / 3.5f) * std::exp(-std::max(0.0f, p.y) / 2.2f) * smooth01(0.25f, 0.85f, billow);
                        if (rho < 1e-4f) continue;
                        const float sh = sunShadow(p);
                        const V3 Ls = Esun * ((ph + 0.0f) * sh) + Esun * sh * bow + skyIrrUp * 0.95f;
                        const float dtau = rho * tEnd / N;
                        Lm += Ls * (Tm * (1 - std::exp(-dtau)));
                        Tm *= std::exp(-dtau);
                    }
                    col = col * Tm + Lm;
                }
                const float Tr = std::exp(-sigmaRain * std::min(dist, 3000.0f));
                col = col * Tr + hazeL * (1 - Tr);
                hdr[size_t(y) * W + x] = col;
                depthBuf[size_t(y) * W + x] = dist;
            }
        });
        for (auto& t : pool) t.join();
        if (!std::getenv("NOVFX")) waterfallVfx(time);
    };

    auto finish = [&](const std::string& tag, double expoIn) {
        std::vector<std::array<float, 3>> a(hdr.size());
        for (size_t i = 0; i < hdr.size(); ++i) a[i] = {hdr[i].x, hdr[i].y, hdr[i].z};
        double expo = expoIn;
        if (expo <= 0) {
            std::vector<double> lum(hdr.size()), w(hdr.size(), 1.0);
            for (size_t i = 0; i < hdr.size(); ++i) lum[i] = std::min(0.2126 * hdr[i].x + 0.7152 * hdr[i].y + 0.0722 * hdr[i].z, 1e4);
            expo = solum::orrery::autoExposure(lum, w).exposure;
        }
        solum::orrery::bloom::apply(a, W, H, {});
        std::vector<glsl::vec3> g(hdr.size());
        for (size_t i = 0; i < hdr.size(); ++i) g[i] = glsl::vec3(a[i][0], a[i][1], a[i][2]);
        frames::writePng(outDir + "/" + scenario + "_" + tag + ".png", W, H, g, float(expo));
        return expo;
    };
    renderFrame(T0);
    const double expo = finish("river", -1);
    for (int f = 0; f < seq; ++f) { renderFrame(T0 + f / 30.0f); char tag[32]; std::snprintf(tag, sizeof tag, "seq%03d", f); finish(tag, expo); }
    std::printf("{\"scenario\":\"%s\",\"preset\":\"%s\",\"time\":%g,\"riverSpeed\":%.2f,\"rainMmH\":%.2f,\"exposure\":%.4g}\n",
                scenario.c_str(), preset.c_str(), hhmm, river.meanSpeed, R, expo);
    return 0;
}
