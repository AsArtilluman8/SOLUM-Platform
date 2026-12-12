// Fluxter lake frames: a lake with a shore and far hills under the Orrery sky. Wind-driven JONSWAP waves
// (SolumFluxterWaterBody.h), exact Fresnel, refraction to the bed with pure-water absorption, in-water scattering,
// sun glitter from the unresolved-slope roughness, reflected hills, rain ripples, wet shore band, rain haze.
// usage: render_fluxter_lake <pkg> <out> <scenario> <preset> <hhmm> <W> <H> <yawDeg> <pitchDeg>
//   env T (s), SEQ (frames at 30 fps), FETCH (m), CAMH (m above water), LIQUID (entry id), LIQUID_DOCUMENT (optional saved variants JSON)
#include "frame_common.h"
#include "orrery_frame_sky.h"
#include "../../../apps/engine/src/main/cpp/orrery/SolumOrreryPrecipitation.h"
#include "../../../apps/engine/src/main/cpp/orrery/SolumOrreryExposure.h"
#include "../../../apps/engine/src/main/cpp/orrery/SolumOrreryBloom.h"
#include "../../../apps/engine/src/main/cpp/matter/SolumFluxterWaterBody.h"
#include "../../../apps/engine/src/main/cpp/matter/SolumFluxterVariants.h"
#include <fstream>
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
// value noise lattices are axis-aligned and show as a grid; rotate each call by a seed-dependent angle and average two
// offset rotated lattices
static float vnoise(float x, float z, uint32_t seed) {
    const float a1 = 0.61f + seed * 0.37f, a2 = a1 + 1.1f;
    const float c1 = std::cos(a1), s1 = std::sin(a1), c2 = std::cos(a2), s2 = std::sin(a2);
    return 0.5f * (vnoise0(x * c1 - z * s1, x * s1 + z * c1, seed) + vnoise0(x * c2 - z * s2 + 17.3f, x * s2 + z * c2 + 5.1f, seed + 101u));
}
// terrain (scene stand-in, labelled): near shore with a sandy beach shelving into the lake (to -5 m), far hills at ~300 m
static float gRot = 0.0f;   // scene rotation about y (the "sun" view turns the lake toward the sun)
static float terrain(float xw, float zw) {
    const float cr = std::cos(gRot), sr = std::sin(gRot);
    const float x = xw * cr + zw * sr, z = -xw * sr + zw * cr;
    const float shore = 4.0f + 5.0f * vnoise(x / 14.0f, 0.0f, 11u) - 2.5f;
    const float d = -z - shore;     // distance out into the lake
    float h;
    if (d < 0) h = 0.35f - d * 0.04f;                       // land rising gently behind the camera
    else h = 0.35f - std::min(5.35f, d * 0.12f + d * d * 0.004f);
    const float far = -z - (260.0f + 60.0f * vnoise(x / 120.0f, 3.0f, 12u));
    if (far > 0) h = std::max(h, -5.0f + far * 0.35f * (0.6f + 0.8f * vnoise(x / 70.0f, z / 70.0f, 13u)));
    h += (vnoise(x / 3.0f, z / 3.0f, 14u) - 0.5f) * 0.12f + (vnoise(x / 0.7f, z / 0.7f, 15u) - 0.5f) * 0.03f;
    return std::min(h, 60.0f);
}
static V3 terrainNormal(float x, float z) {
    const float e = 0.05f;
    return normalize(V3(terrain(x - e, z) - terrain(x + e, z), 2 * e, terrain(x, z - e) - terrain(x, z + e)));
}
// march o + d t against the height field; returns t or -1
static float marchTerrain(V3 o, V3 d, float tMax) {
    float t = 0.02f, prev = 0, prevGap = o.y - terrain(o.x, o.z);
    while (t < tMax) {
        const V3 p = o + d * t;
        const float gap = p.y - terrain(p.x, p.z);
        if (gap < 0) {
            float a = prev, b = t;
            for (int i = 0; i < 8; ++i) { const float m = 0.5f * (a + b); const V3 q = o + d * m; if (q.y - terrain(q.x, q.z) < 0) b = m; else a = m; }
            return 0.5f * (a + b);
        }
        prev = t; prevGap = gap;
        t += std::clamp(gap * 0.5f, 0.03f + t * 0.002f, 8.0f);
    }
    (void)prevGap;
    return -1;
}

// floating / sinking test bodies (lake-local coordinates). Pose is quasi-static (draft from densities, heave/pitch/roll
// from the wave field under the hull): the frame reference for what Matter/Jolt buoyancy produces on device.
struct Floater { float lx, lz, yaw, hx, hy, hz, density; V3 albedo; const char* name; };
struct FloaterPose { V3 c, ax, ay, az; float hx, hy, hz; V3 albedo; bool sunk; };
static bool rayObb(V3 o, V3 d, const FloaterPose& f, float& t, V3& n) {
    const V3 rel = o - f.c;
    const V3 axes[3] = {f.ax, f.ay, f.az}; const float he[3] = {f.hx, f.hy, f.hz};
    float t0 = -1e30f, t1 = 1e30f; int ax = -1; float sg = 1;
    for (int i = 0; i < 3; ++i) {
        const float e = dot(axes[i], rel), dd = dot(axes[i], d);
        if (std::abs(dd) < 1e-8f) { if (std::abs(e) > he[i]) return false; continue; }
        float a = (-he[i] - e) / dd, b = (he[i] - e) / dd, s2 = -1;
        if (a > b) { std::swap(a, b); s2 = 1; }
        if (a > t0) { t0 = a; ax = i; sg = s2; }
        t1 = std::min(t1, b);
    }
    if (t0 > t1 || t0 < 1e-4f || ax < 0) return false;
    t = t0; n = axes[ax] * sg;
    return true;
}

int main(int argc, char** argv) {
    if (argc < 10) { std::fprintf(stderr, "usage\n"); return 2; }
    const std::string outDir = argv[2], scenario = argv[3], preset = argv[4];
    const float hhmm = std::stof(argv[5]); const int W = std::stoi(argv[6]), H = std::stoi(argv[7]);
    float yaw = std::string(argv[8]) == "sun" ? 0.0f : std::stof(argv[8]) * 0.01745329f;
    const float pitch = std::stof(argv[9]) * 0.01745329f;
    const float T0 = std::getenv("T") ? std::stof(std::getenv("T")) : 10.0f;
    const int seq = std::getenv("SEQ") ? std::stoi(std::getenv("SEQ")) : 0;

    const auto pkg = solum::orrery::harness::loadPackage(argv[1]);
    frames::FrameSky sky;
    sky.build(pkg, preset, hhmm, outDir + "/..", 0.002f);
    const auto& st = sky.c->getState();
    const float R = pr::rainRateFromUds(st.precipitation.rain);
    const float windMs = pr::windFromUds(st.wind.speed);
    const float wdir = st.wind.directionDeg * 0.01745329f;

    fx::WaterBodySettings ws;
    ws.windMs = windMs; ws.windDirX = std::sin(wdir); ws.windDirZ = -std::cos(wdir);
    ws.fetchM = std::getenv("FETCH") ? std::stof(std::getenv("FETCH")) : 600.0f;
    const char* liquidId = std::getenv("LIQUID");
    if (!liquidId) liquidId = "lake_water";
    fx::LiquidProfile authored{};
    const fx::LiquidProfile* liquid;
    if (const char* path = std::getenv("LIQUID_DOCUMENT")) {
        try {
            std::ifstream input(path, std::ios::binary);
            authored = fx::resolveLiquid(fx::authoring::Document::load(input), liquidId, liquidId);
            liquid = &authored;
        } catch (const solum::creator::ContractError& e) {
            std::fprintf(stderr, "%s\n", e.code.c_str()); return 2;
        }
    } else {
        liquid = fx::findLiquid(liquidId);
        if (!liquid) { std::fprintf(stderr, "unknown LIQUID\n"); return 2; }
    }
    ws.liquid = liquid;
    for (int c = 0; c < 3; ++c) { ws.absorption[c] = liquid->absorption[c]; ws.particleAbsorption[c] = 0.0f; ws.scattering[c] = liquid->scattering[c]; }
    fx::WaterBody water; water.build(ws);
    fx::FoamField foamField; foamField.build(water, {});
    std::fprintf(stderr, "liquid %s rho %.0f mu %.3g; ", liquid->name, liquid->density, liquid->viscosity);
    std::fprintf(stderr, "%s: wind %.1f m/s fetch %.0f m -> Hs %.3f m, peak wavelength %.2f m, rain %.1f mm/h, deck %.2f\n",
                 preset.c_str(), windMs, ws.fetchM, water.significantHeightM, water.peakWavelengthM, R, sky.deck);

    if (std::string(argv[8]) == "sun") { const V3 ts = sky.L.lights[0].toLight; yaw = std::atan2(ts.x, -ts.z); gRot = yaw; }
    const float camH = std::getenv("CAMH") ? std::stof(std::getenv("CAMH")) : 2.0f;
    const V3 cam(0, terrain(0, 0) + camH, 0);
    const V3 fwd(std::sin(yaw) * std::cos(pitch), std::sin(pitch), -std::cos(yaw) * std::cos(pitch));
    const V3 right = normalize(V3(-fwd.z, 0, fwd.x)), up(right.y * fwd.z - right.z * fwd.y, right.z * fwd.x - right.x * fwd.z, right.x * fwd.y - right.y * fwd.x);
    const float tf = std::tan(0.5f * 70.0f * 0.01745329f), tv = tf * float(H) / float(W), pixAng = 2.0f * tf / W;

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
    const float aerial = 0.00012f;   // clear-air extinction near the ground for the hills (labelled)

    auto shadeTerrain = [&](V3 p, V3 viewD, float wetBandTop) {
        const V3 n = terrainNormal(p.x, p.z);
        const float hgt = p.y;
        V3 alb = hgt < 0.9f ? V3(0.46f, 0.40f, 0.30f) : V3(0.10f, 0.14f, 0.05f);   // sand / grass
        if (hgt < 0.9f && hgt > 0.6f) { const float k = (hgt - 0.6f) / 0.3f; alb = alb * (1 - k) + V3(0.10f, 0.14f, 0.05f) * k; }
        alb = alb * (0.85f + 0.3f * vnoise(p.x * 2, p.z * 2, 21u));
        float rough = 0.9f;
        if (hgt < 0) alb = alb * 0.6f;                      // submerged: wet, darker
        else if (hgt < wetBandTop) { const float w = 1 - hgt / wetBandTop; alb = alb * (1 - 0.5f * w); rough = 0.9f - 0.7f * w; }
        if (R > 0 && hgt >= 0) { alb = alb * (1 - 0.35f * st.surface.wetness); rough = std::min(rough, 0.9f - 0.6f * st.surface.wetness); }
        const float sh = sky.sunUp ? sky.shadow.sample(p.x / 1000.0f, p.y / 1000.0f, p.z / 1000.0f, sky.cfg) : 0.0f;
        V3 col = alb * (Esun * (std::max(0.0f, dot(n, toSun)) * sh / 3.14159265f) + skyIrrUp * (0.55f + 0.45f * n.y));
        if (rough < 0.6f && sh > 0) {
            const V3 hv = normalize(toSun - viewD); const float a = rough * rough, nh = std::max(0.0f, dot(n, hv));
            const float dn = nh * nh * (a * a - 1) + 1;
            col += Esun * (a * a / (3.14159f * dn * dn) * 0.04f * std::max(0.0f, dot(n, toSun)) * sh * 0.25f);
        }
        return col;
    };

    // test bodies: densities are textbook values (wood ~600, ice 917, steel 7850; the barrel is a sealed shell, mean 150)
    const std::vector<Floater> floaters = {
        {-2.5f, -13.0f, 0.4f, 1.1f, 0.16f, 0.16f, 600.0f, V3(0.32f, 0.22f, 0.13f), "log"},
        {1.5f, -11.0f, 1.1f, 0.35f, 0.3f, 0.35f, 917.0f, V3(0.75f, 0.85f, 0.9f), "ice"},
        {4.0f, -15.0f, 0.2f, 0.3f, 0.45f, 0.3f, 150.0f, V3(0.55f, 0.12f, 0.08f), "barrel"},
        {-0.5f, -9.5f, 0.7f, 0.2f, 0.2f, 0.2f, 7850.0f, V3(0.45f, 0.45f, 0.48f), "steel"},
    };
    for (const auto& f : floaters)
        std::fprintf(stderr, "  %s rho %.0f: %s, draft %.2f m of %.2f, heave period %.2f s, sink speed %.2f m/s\n", f.name, f.density,
                     fx::floats(f.density, *liquid) ? "floats" : "sinks", fx::floatDraftM(f.density, 2 * f.hy, *liquid), 2 * f.hy,
                     fx::heavePeriodS(fx::floatDraftM(f.density, 2 * f.hy, *liquid)), fx::terminalSinkSpeed(f.density, 2 * f.hy, *liquid));
    std::vector<FloaterPose> poses;
    auto updatePoses = [&](float time) {
        poses.clear();
        const float cr = std::cos(gRot), sr = std::sin(gRot);
        auto toWorld = [&](float lx, float lz) { return std::pair<float, float>(lx * cr - lz * sr, lx * sr + lz * cr); };
        for (const auto& f : floaters) {
            auto [wx, wz] = toWorld(f.lx, f.lz);
            const float yw = f.yaw + gRot;
            V3 ax(std::cos(yw), 0, std::sin(yw)), az(-std::sin(yw), 0, std::cos(yw));
            FloaterPose P; P.hx = f.hx; P.hy = f.hy; P.hz = f.hz; P.albedo = f.albedo;
            P.sunk = !fx::floats(f.density, *liquid);
            if (P.sunk) {   // resting on the bed
                P.c = V3(wx, terrain(wx, wz) + f.hy, wz); P.ax = ax; P.ay = V3(0, 1, 0); P.az = az;
            } else {
                // hull-averaged wave height and slope (sample the 4 corners: a long log follows long waves only)
                float hs[4]; const float sx[4] = {-1, 1, -1, 1}, sz[4] = {-1, -1, 1, 1};
                for (int k = 0; k < 4; ++k) {
                    const V3 q = V3(wx, 0, wz) + ax * (sx[k] * f.hx) + az * (sz[k] * f.hz);
                    hs[k] = water.sample(q.x, q.z, time).height;
                }
                const float hm = 0.25f * (hs[0] + hs[1] + hs[2] + hs[3]);
                const float dX = ((hs[1] + hs[3]) - (hs[0] + hs[2])) / (4 * f.hx), dZ = ((hs[2] + hs[3]) - (hs[0] + hs[1])) / (4 * f.hz);
                const float draft = fx::floatDraftM(f.density, 2 * f.hy, *liquid);
                const V3 upv = normalize(V3(0, 1, 0) - ax * dX - az * dZ);
                P.c = V3(wx, hm - draft + f.hy, wz);
                P.ay = upv; P.ax = normalize(ax - upv * dot(ax, upv)); P.az = normalize(V3(P.ax.y * upv.z - P.ax.z * upv.y, P.ax.z * upv.x - P.ax.x * upv.z, P.ax.x * upv.y - P.ax.y * upv.x));
                if (dot(P.az, az) < 0) P.az = P.az * -1.0f;
            }
            poses.push_back(P);
        }
    };
    auto hitFloaters = [&](V3 o, V3 d, float tMax, float& t, V3& n, int& idx) {
        idx = -1; t = tMax;
        for (size_t i = 0; i < poses.size(); ++i) { float ti; V3 ni; if (rayObb(o, d, poses[i], ti, ni) && ti < t) { t = ti; n = ni; idx = int(i); } }
        return idx >= 0;
    };
    auto shadeFloater = [&](V3 p, V3 n, int idx, float underwater) {
        V3 alb = poses[size_t(idx)].albedo;
        if (p.y < 0.05f) alb = alb * 0.7f;   // wet waterline
        const float sh = sky.sunUp ? sky.shadow.sample(p.x / 1000.0f, 0.0f, p.z / 1000.0f, sky.cfg) : 0.0f;
        return alb * (Esun * (std::max(0.0f, dot(n, toSun)) * sh * underwater / 3.14159265f) + skyIrrUp * (0.6f + 0.4f * n.y));
    };

    std::vector<V3> hdr(size_t(W) * H);
    auto renderFrame = [&](float time) {
        updatePoses(time);
        std::vector<std::thread> pool;
        for (int th = 0; th < 3; ++th) pool.emplace_back([&, th] {
            for (int y = th; y < H; y += 3) for (int x = 0; x < W; ++x) {
                const V3 d = normalize(fwd + right * (((x + 0.5f) / W * 2 - 1) * tf) + up * ((1 - (y + 0.5f) / H * 2) * tv));
                const float tWater = d.y < -1e-4f ? -cam.y / d.y : 1e30f;
                const float tT = marchTerrain(cam, d, std::min(2500.0f, tWater));
                V3 col; float dist;
                float tO; V3 nO; int iO;
                const float tFirst = std::min(tWater, tT > 0 ? tT : 1e30f);
                if (hitFloaters(cam, d, std::min(tFirst + 0.0f, 2500.0f), tO, nO, iO) && (cam + d * tO).y > -0.02f) {
                    dist = tO;
                    col = shadeFloater(cam + d * tO, nO, iO, 1.0f);
                } else if (tT > 0 && tT < tWater) {
                    dist = tT;
                    const V3 p = cam + d * tT;
                    col = shadeTerrain(p, d, 0.12f + 0.4f * water.significantHeightM);
                    const float Ta = std::exp(-aerial * dist);
                    col = col * Ta + sky.skyOnly(normalize(V3(d.x, 0.02f, d.z)), 12) * (1 - Ta);
                } else if (tWater < 1e29f) {
                    dist = tWater;
                    const V3 p0 = cam + d * tWater;
                    const float foot = tWater * pixAng / std::sqrt(std::max(0.03f, -d.y));
                    auto ws2 = water.sample(p0.x, p0.z, time, foot);
                    V3 n(ws2.nx, ws2.ny, ws2.nz);
                    if (R > 0) {   // rain rings on the lake surface, filtered by the footprint
                        float sx, sz; pr::rippleSlope(p0.x, p0.z, time, R, sx, sz);
                        const float fade = std::exp(-(foot / 0.006f) * (foot / 0.006f));
                        n = normalize(n + V3(-sx * fade, 0, -sz * fade));
                        ws2.unresolvedSlopeVar += 0.004f * std::min(1.0f, R / 20.0f) * (1 - fade);   // unresolved rain roughness (labelled)
                    }
                    if (dot(n, d) > 0) n = normalize(n - d * (dot(n, d) + 0.01f));   // back-facing wave normal: clamp
                    const float cosI = std::max(0.0f, -dot(d, n));
                    const float F = fx::fresnelWater(cosI);
                    // reflection (blurred toward the hemisphere mean by the unresolved slope variance)
                    // glossy reflection: the unresolved waves tilt the mirror; average 4 reflected rays with normals drawn
                    // from the unresolved slope distribution (Gaussian, per-axis variance var/2) -> hills smear into
                    // vertical streaks as on real water instead of fading to grey
                    const float rough2 = std::min(1.0f, 2.0f * ws2.unresolvedSlopeVar);   // GGX alpha^2 ~ 2 * slope variance
                    const int nr = rough2 > 1e-4f ? 12 : 1;   // fixed Vogel pattern: smooth (no per-pixel noise)
                    V3 Lr(0.0f);
                    for (int k = 0; k < nr; ++k) {
                        V3 nk = n;
                        if (nr > 1) {
                            const float u1 = (k + 0.5f) / nr, ang = k * 2.39996323f;
                            const float g = std::sqrt(-2 * std::log(1 - u1 * 0.95f)) * std::sqrt(ws2.unresolvedSlopeVar * 0.5f);
                            nk = normalize(n + V3(g * std::cos(ang), 0, g * std::sin(ang)));
                        }
                        V3 r = normalize(d - nk * (2 * dot(d, nk)));
                        if (r.y < 0.005f) r = normalize(V3(r.x, 0.005f, r.z));
                        const float tR = marchTerrain(p0 + V3(0, 0.01f, 0), r, 1500.0f);
                        if (tR > 0) {
                            const V3 q = p0 + r * tR;
                            V3 Lt = shadeTerrain(q, r, 0.12f);
                            const float Ta = std::exp(-aerial * tR);
                            Lr += Lt * Ta + sky.skyOnly(normalize(V3(r.x, 0.02f, r.z)), 12) * (1 - Ta);
                        } else Lr += sky.radiance(r, 12);
                    }
                    Lr = Lr * (1.0f / nr);
                    // sun glitter: GGX with the unresolved roughness (the sun disc itself is in Lr when resolved)
                    V3 spec(0.0f);
                    if (sky.sunUp) {
                        const float sh = sky.shadow.sample(p0.x / 1000.0f, 0.0f, p0.z / 1000.0f, sky.cfg);
                        const float a2 = std::max(rough2, 2e-4f);
                        const V3 hv = normalize(toSun - d); const float nh = std::max(0.0f, dot(n, hv)), nl = std::max(0.0f, dot(n, toSun));
                        const float dn = nh * nh * (a2 - 1) + 1, D = a2 / (3.14159f * dn * dn);
                        const float k = std::sqrt(a2) * 0.5f, G = (cosI / (cosI * (1 - k) + k)) * (nl / (nl * (1 - k) + k));
                        if (rough2 > 2e-4f) spec = Esun * (D * G * fx::fresnelWater(std::max(0.0f, dot(hv, toSun))) / std::max(1e-3f, 4 * cosI) * sh);
                    }
                    // refraction into the water: path to the bed, absorption, single scattering of the downwelling light
                    const float eta = 1.0f / 1.333f;
                    const float c2 = 1 - eta * eta * (1 - cosI * cosI);
                    const V3 tdir = normalize(d * eta + n * (eta * cosI - std::sqrt(std::max(0.0f, c2))));
                    float tB = marchTerrain(p0 - V3(0, 0.005f, 0), tdir, 40.0f);
                    float tUo; V3 nUo; int iUo;
                    const bool objUnder = hitFloaters(p0 - V3(0, 0.005f, 0), tdir, tB > 0 ? tB : 40.0f, tUo, nUo, iUo);
                    if (objUnder) tB = tUo;
                    const float path = tB > 0 ? tB : 40.0f;
                    V3 Lu(0.0f);
                    const float sunDepthCos = std::max(0.2f, std::sqrt(std::max(0.0f, 1 - eta * eta * (1 - toSun.y * toSun.y))));
                    for (int c = 0; c < 3; ++c) {
                        // wind stirs sediment in the shallows: particle terms grow near the shore (labelled)
                        const float stir = 1.0f + std::max(0.0f, windMs - 4.0f) * 0.6f * std::exp(-std::max(0.0f, -terrain(p0.x, p0.z)) / 1.5f);
                        const float a = ws.absorption[c] + 0.05f * (stir - 1.0f), b = ws.scattering[c] * stir, ext = a + b;
                        const float Tv = std::exp(-ext * path);
                        const float Edown = (c == 0 ? Esun.x : c == 1 ? Esun.y : Esun.z) * std::max(0.0f, toSun.y) * (1 - fx::fresnelWater(std::max(0.0f, toSun.y))) +
                                            (c == 0 ? skyIrrUp.x : c == 1 ? skyIrrUp.y : skyIrrUp.z) * 3.14159f * 0.93f;
                        // in-scatter along the view path: downwelling light attenuated with depth (vertical ext along the sun path)
                        // and the view path, isotropic phase (labelled single scattering)
                        const float kd = ext / sunDepthCos;
                        // multiple scattering of the water column (Hapke thick-layer reflectance), truncated by the path
                        // to the bed; clear water -> faint, milky/bloody/muddy liquids -> their body colour
                        const float scat = fx::thickLayerReflectance(a, b) * Edown / 3.14159f * (1 - Tv);
                        float bed = 0;
                        if (tB > 0) {
                            const V3 q = p0 + tdir * tB;
                            const float bedDepth = std::max(0.0f, -q.y);
                            const V3 bn = objUnder ? nUo : terrainNormal(q.x, q.z);
                            const V3 oa = objUnder ? poses[size_t(iUo)].albedo * 0.8f : V3(0.46f, 0.40f, 0.30f) * 0.6f;
                            const float alb = c == 0 ? oa.x : c == 1 ? oa.y : oa.z;
                            // caustic-free bed lighting: downwelling light through the bed depth
                            bed = alb / 3.14159f * Edown * std::exp(-kd * bedDepth) * std::max(0.3f, bn.y) * Tv;
                        }
                        (c == 0 ? Lu.x : c == 1 ? Lu.y : Lu.z) = (scat + bed) * (1 - F);
                    }
                    col = Lr * F + spec + Lu;
                    // foam: whitecaps where the wave crests fold (Gerstner Jacobian), scaled to the Monahan fraction, and
                    // a surf band where the water is shallower than the waves (labelled thresholds)
                    {
                        const float wc = fx::whitecapFraction(windMs) * liquid->foaminess / 0.4f;
                        const float jT = 0.2f + 2.5f * wc;
                        // whitecaps are aerated, torn patches, not solid white: modulate by a lacy texture
                        const float laceN = 0.6f * vnoise(p0.x * 3.0f, p0.z * 3.0f, 43u) + 0.4f * vnoise(p0.x * 9.0f, p0.z * 9.0f, 44u);
                        const float laceW = std::clamp(laceN * 2.2f - 0.5f, 0.15f, 1.0f);
                        float foam = foamField.whitecapSource(p0.x, p0.z, time, foot) * laceW * std::min(1.0f, liquid->foaminess / 0.4f); (void)jT;
                        // aged foam drifting in lines (windrows); thin lacy texture from a fine noise
                        if (!std::getenv("NOFOAMLINES")) {
                            const float lines = foamField.foam(p0.x, p0.z, time);
                            const float lace = std::clamp(vnoise(p0.x * 2.5f, p0.z * 2.5f, 41u) * 1.6f - 0.3f, 0.0f, 1.0f);
                            foam = std::max(foam, std::min(1.0f, lines * 1.5f) * lace * std::min(1.0f, liquid->foaminess / 0.4f));
                        }
                        const float depth = -terrain(p0.x, p0.z);
                        const float surf = water.significantHeightM * 1.3f + 0.03f;
                        if (depth < surf) {
                            const float streak = vnoise(p0.x * 3.0f + time * 0.4f, p0.z * 6.0f, 31u) * vnoise(p0.x * 9.0f, p0.z * 15.0f - time * 0.7f, 32u);
                            foam = std::max(foam, std::clamp((1 - depth / surf) * 1.6f * streak * 2.2f - 0.2f, 0.0f, 1.0f) * std::min(1.0f, water.significantHeightM * 8) * std::min(1.0f, liquid->foaminess / 0.4f));
                        }
                        if (foam > 0) {
                            const float sh = sky.sunUp ? sky.shadow.sample(p0.x / 1000.0f, 0.0f, p0.z / 1000.0f, sky.cfg) : 0.0f;
                            const V3 Lf = V3(0.8f) * (Esun * (std::max(0.0f, toSun.y) * sh / 3.14159f) + skyIrrUp);
                            col = col * (1 - foam) + Lf * foam;
                        }
                    }
                } else {
                    dist = 3000;
                    col = sky.radiance(d, 20);
                }
                const float Tr = std::exp(-sigmaRain * dist);
                col = col * Tr + hazeL * (1 - Tr);
                hdr[size_t(y) * W + x] = col;
            }
        });
        for (auto& t : pool) t.join();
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
    const double expo = finish("lake", -1);
    for (int f = 0; f < seq; ++f) { renderFrame(T0 + f / 30.0f); char tag[32]; std::snprintf(tag, sizeof tag, "seq%03d", f); finish(tag, expo); }
    std::printf("{\"scenario\":\"%s\",\"preset\":\"%s\",\"time\":%g,\"windMs\":%.2f,\"fetchM\":%.0f,\"Hs\":%.3f,\"peakWavelength\":%.2f,\"rainMmH\":%.2f,\"exposure\":%.4g}\n",
                scenario.c_str(), preset.c_str(), hhmm, windMs, ws.fetchM, water.significantHeightM, water.peakWavelengthM, R, expo);
    return 0;
}
