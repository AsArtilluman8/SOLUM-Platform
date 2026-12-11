// Orrery cloud frames: SolumOrreryClouds.h (own model) over the Orrery physical sky (SolumOrrerySkyAtmosphere.h),
// lit by the frame state of the parity-verified P63 controller (sun/moon direction, lux, colour, UDS atmosphere values).
// usage: render_orrery_clouds <pkg> <out> <scenario> <preset> <hhmm> <W> <H> <yawDeg> <pitchDeg> [domeW domeH]
//   env REF=1: also trace every pixel directly (reference for the dome-cache error)
//   env SEQ=n: render n frames 0.5 s apart (wind/evolution), dome refreshed in 8 interleaved slices with crossfade
#include "frame_common.h"
#include "sky_shader.h"
#include "sky_uniforms.h"
#include "../../../apps/engine/src/main/cpp/orrery/SolumOrreryClouds.h"
#include "../../../apps/engine/src/main/cpp/orrery/SolumOrreryExposure.h"
#include "../../../apps/engine/src/main/cpp/orrery/SolumOrreryLensFlare.h"
#include "../../../apps/engine/src/main/cpp/orrery/SolumOrreryBloom.h"
#include "../../../apps/engine/src/main/cpp/orrery/SolumOrreryLightning.h"
#include "../../../apps/engine/src/main/cpp/orrery/SolumOrreryPrecipitation.h"
#include "../../../apps/engine/src/main/cpp/orrery/SolumOrrerySkyAtmosphere.h"
#include "../env_harness.h"
#include <chrono>
#include <cstdio>
#include <map>
#include <thread>
#include <atomic>

using namespace solum::orrery::env;
namespace cl = solum::orrery::clouds;
namespace osky = solum::orrery::sky;

// Orrery cloud type per weather preset: design table (0 stratus, 0.5 cumulus, 1 cumulonimbus). Coverage comes from the
// preset's UDS cloud coverage (0-10) / 10.
static float presetType(const std::string& p) {
    static const std::map<std::string, float> t = {{"Clear_Skies", 0.5f}, {"Partly_Cloudy", 0.5f}, {"Cloudy", 0.42f}, {"Overcast", 0.12f},
        {"Foggy", 0.05f}, {"Rain_Light", 0.2f}, {"Rain", 0.15f}, {"Thunderstorm", 0.95f}, {"Rain_Thunderstorm", 0.95f},
        {"Snow_Light", 0.2f}, {"Snow", 0.1f}, {"Blizzard", 0.1f}, {"Sand_Dust_Calm", 0.5f}, {"Sand_Dust_Storm", 0.3f}};
    auto it = t.find(p); return it == t.end() ? 0.5f : it->second;
}

static cl::Volume loadOrMake(const std::string& path, std::function<cl::Volume()> make) {
    cl::Volume v;
    if (FILE* f = std::fopen(path.c_str(), "rb")) {
        int hdr[2]; if (std::fread(hdr, sizeof hdr, 1, f) == 1) { v.n = hdr[0]; v.channels = hdr[1]; v.v.resize(size_t(v.n) * v.n * v.n * v.channels);
            if (std::fread(v.v.data(), sizeof(float), v.v.size(), f) == v.v.size()) { std::fclose(f); return v; } }
        std::fclose(f);
    }
    v = make();
    if (FILE* f = std::fopen(path.c_str(), "wb")) { int hdr[2] = {v.n, v.channels}; std::fwrite(hdr, sizeof hdr, 1, f); std::fwrite(v.v.data(), sizeof(float), v.v.size(), f); std::fclose(f); }
    return v;
}

// camera post: dual-filter bloom + lens dirt (SolumOrreryBloom.h), BLOOM=0 disables
static void post(std::vector<glsl::vec3>& g, int W, int H) {
    if (std::getenv("BLOOM") && std::string(std::getenv("BLOOM")) == "0") return;
    std::vector<std::array<float, 3>> a(g.size());
    for (size_t i = 0; i < g.size(); ++i) a[i] = {g[i].x, g[i].y, g[i].z};
    solum::orrery::bloom::apply(a, W, H, {});
    for (size_t i = 0; i < g.size(); ++i) g[i] = glsl::vec3(a[i][0], a[i][1], a[i][2]);
}

int main(int argc, char** argv) {
    if (argc < 10) { std::fprintf(stderr, "usage\n"); return 2; }
    const std::string outDir = argv[2], scenario = argv[3], preset = argv[4];
    const float hhmm = std::stof(argv[5]); const int W = std::stoi(argv[6]), H = std::stoi(argv[7]);
    const bool aimMoon = std::string(argv[8]) == "moon", aimSun = std::string(argv[8]) == "sun";
    float yaw = (aimMoon || aimSun) ? 0.0f : std::stof(argv[8]) * 0.01745329f, pitch = std::stof(argv[9]) * 0.01745329f;
    const int DW = argc > 11 ? std::stoi(argv[10]) : 1024, DH = argc > 11 ? std::stoi(argv[11]) : 320;
    const bool ref = std::getenv("REF") && std::string(std::getenv("REF")) == "1";
    const int seq = std::getenv("SEQ") ? std::stoi(std::getenv("SEQ")) : 0;

    const SolumEnvironmentPackage pkg = solum::orrery::harness::loadPackage(argv[1]);
    SolumEnvironmentController c(pkg);
    c.getCelestialControls().weatherDrivesSky = true; c.setCelestialOnlyMode(true);
    c.setTimePaused(true); c.setTime(hhmm); c.selectWeather(preset, 0.0f);
    for (int i = 0; i < 90; ++i) c.update(1.0f / 30);
    const SolumAnalyticSkyState& sky = c.getState().analyticSky;
    // Light above the cloud layer does not depend on the weather: UDS dims "Current Sun Light Intensity" for cloudiness
    // (its stand-in for cloud occlusion). Orrery occludes physically, so sun/moon come from the clear-sky state at the
    // same time; only the atmosphere coefficients come from the active preset.
    SolumEnvironmentController clear(pkg);
    clear.getCelestialControls().weatherDrivesSky = true; clear.setCelestialOnlyMode(true);
    clear.setTimePaused(true); clear.setTime(hhmm); clear.selectWeather("Clear_Skies", 0.0f);
    if (std::getenv("AURORA") && std::string(std::getenv("AURORA")) == "1") clear.getCelestialControls().udsAuroraEnabled = true;   // UDS "Aurora Night" switch
    for (int i = 0; i < 90; ++i) clear.update(1.0f / 30);
    const auto& lit = clear.getState().lighting;

    // atmosphere from the frame's UDS coefficients (as render_sky ORRERY=2)
    osky::Params ap;
    for (int i = 0; i < 3; ++i) {
        ap.rayleighScattering[i] = sky.udsAtmosphereRayleighCoefficients[size_t(i)];
        ap.mieScattering[i] = sky.udsAtmosphereMieCoefficients[size_t(i)];
        ap.absorption[i] = sky.udsAtmosphereAbsorptionColor[size_t(i)] * sky.udsAtmosphereAbsorptionIntensity;
    }
    ap.mieG = sky.udsCurrentMieAnisotropy;
    const osky::Atmosphere atm(ap);
    const osky::V3 sunTo = osky::norm3({sky.sunDirection[0], sky.sunDirection[1], sky.sunDirection[2]});
    const osky::V3 moonTo = osky::norm3({sky.moonDirection[0], sky.moonDirection[1], sky.moonDirection[2]});
    osky::Atmosphere::Light lights[2] = {{sunTo, osky::operator*(osky::V3{lit.sunColor[0], lit.sunColor[1], lit.sunColor[2]}, lit.sunLux)},
                                         {moonTo, osky::operator*(osky::V3{lit.moonColor[0], lit.moonColor[1], lit.moonColor[2]}, lit.moonLux)}};
    const float sunVisRad = lit.sunRadiusRadians * (std::getenv("SUN_SCALE") ? std::stof(std::getenv("SUN_SCALE")) : 1.0f);
    const float moonScale = std::getenv("MOON_SCALE") ? std::stof(std::getenv("MOON_SCALE")) : 1.0f;
    const float observerKm = std::getenv("CAM_KM") ? std::stof(std::getenv("CAM_KM")) : std::max(0.001f, float(c.getCameraY()) / 1000.0f);   // CAM_KM: e.g. a mountain or aircraft view

    cl::CloudConfig cfg;
    cfg.coverage = std::clamp(sky.udsCloudCoverage / 10.0f, 0.0f, 1.0f);
    cfg.type = presetType(preset);
    if (cfg.type < 0.3f) cfg.topKm = 4.0f;                   // stratiform decks are shallow
    const float midKm = 0.5f * (cfg.bottomKm + cfg.topKm);
    cl::CloudLighting L;
    L.lightCount = 2;
    for (int l = 0; l < 2; ++l) {
        const osky::V3 T = atm.transmittanceToTop(ap.bottomKm + midKm, lights[l].direction[1]);
        const osky::V3 E = osky::operator*(lights[l].illuminance, T);
        L.lights[l].toLight = cl::V3(lights[l].direction[0], lights[l].direction[1], lights[l].direction[2]);
        L.lights[l].illuminance = lights[l].direction[1] > -0.1f ? cl::V3(E[0], E[1], E[2]) : cl::V3(0.0f);
    }
    // ambient: mean sky radiance over the upper hemisphere seen from the layer top; ground bounce from the lit ground
    {
        cl::V3 sum(0.0f); int n = 0;
        for (int e = 0; e < 4; ++e) for (int a = 0; a < 8; ++a) {
            const float el = (e + 0.5f) / 4 * 1.5707963f, az = a * 0.785398f;
            const auto R = atm.radiance(cfg.topKm, {std::sin(az) * std::cos(el), std::sin(el), std::cos(az) * std::cos(el)}, lights, 2, 16);
            sum += cl::V3(R[0], R[1], R[2]) * std::cos(el); ++n;
        }
        L.ambientTop = sum * (1.0f / n * 1.5707963f);   // cos-weighted mean -> irradiance/pi
        cl::V3 Eg(0.0f);
        for (int l = 0; l < 2; ++l) Eg += L.lights[l].illuminance * std::max(0.0f, L.lights[l].toLight.y);
        L.ambientBottom = (Eg * (1.0f - 0.8f * cfg.coverage) * (1.0f / 3.14159265f) + L.ambientTop) * 0.3f;   // ground albedo 0.3 (labelled)
    }

    const auto tGen0 = std::chrono::steady_clock::now();
    const std::string cache = outDir + "/../";
    const cl::Volume shape = loadOrMake(cache + "orrery_noise_shape64.bin", [] { return cl::makeShapeVolume(64); });
    const cl::Volume detail = loadOrMake(cache + "orrery_noise_detail32.bin", [] { return cl::makeDetailVolume(32); });
    const cl::Map2D weather = cl::makeWeatherMap(256);
    const double genMs = std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now() - tGen0).count();
    const cl::CloudTextures tx{&shape, &detail, &weather};

    const cl::V3 origin(0.0f, cfg.planetRadiusKm + observerKm, 0.0f);
    auto jitter = [](int x, int y) { return cl::hashf(cl::hash3(x, y, 7, 0x51u)); };
    auto trace = [&](cl::V3 d, int x, int y) { return cl::traceClouds(cfg, tx, L, origin, d, jitter(x, y)); };

    // view ("moon"/"sun": aim at the body, pitch argument = degrees below it to keep the horizon in frame)
    if (aimMoon || aimSun) {
        const osky::V3 b = aimMoon ? moonTo : sunTo;
        yaw = std::atan2(b[0], -b[2]);
        pitch = std::max(0.1f, std::asin(std::clamp(b[1], -1.0f, 1.0f)) - pitch);
    }
    const cl::V3 fwd(std::sin(yaw) * std::cos(pitch), std::sin(pitch), -std::cos(yaw) * std::cos(pitch));
    const cl::V3 right = cl::normalize(cl::V3(-fwd.z, 0, fwd.x)), up(right.y * fwd.z - right.z * fwd.y, right.z * fwd.x - right.x * fwd.z, right.x * fwd.y - right.y * fwd.x);
    const float tf = std::tan(0.5f * 70.0f * 0.01745329f);
    const bool pano = std::getenv("PANO") && std::string(std::getenv("PANO")) == "1";
    auto dirOf = [&](int x, int y) {
        if (pano) {   // azimuth 0..360 from -Z, elevation -8..90 deg
            const float az = (x + 0.5f) / W * 6.2831853f, el = (-8.0f + (1.0f - (y + 0.5f) / H) * 98.0f) * 0.01745329f;
            return cl::V3(std::sin(az) * std::cos(el), std::sin(el), -std::cos(az) * std::cos(el));
        }
        const float u = ((x + 0.5f) / W * 2 - 1) * tf, v = (1 - (y + 0.5f) / H * 2) * tf * H / W;
        return cl::normalize(fwd + right * u + up * v);
    };
    // sky per pixel (computed once; clouds composite over it)
    std::vector<cl::V3> skyL(size_t(W) * H);
    {
        std::vector<std::thread> pool;
        for (int th = 0; th < 3; ++th) pool.emplace_back([&, th] {
            for (int y = th; y < H; y += 3) for (int x = 0; x < W; ++x) {
                const cl::V3 d = dirOf(x, y);
                const auto R = atm.radiance(observerKm, {d.x, d.y, d.z}, lights, 2, 24);
                cl::V3 s(R[0], R[1], R[2]);
                // sun disc (real angular radius 0.2667 deg), radiance = E / solid angle, after the atmosphere
                // sun disc: UDS visual radius (Current Sun Radius, 1.2 deg) x SUN_SCALE, carrying the sun's illuminance over
                // its solid angle, with limb darkening (u = 0.6, solar visible band)
                const float cosD = cl::dot(d, L.lights[0].toLight);
                if (cosD > std::cos(sunVisRad) && d.y > -0.01f) {
                    const osky::V3 T = atm.transmittanceToTop(ap.bottomKm + observerKm, lights[0].direction[1]);
                    const float omega = 6.2831853f * (1.0f - std::cos(sunVisRad));
                    const float rr = std::acos(std::min(1.0f, cosD)) / sunVisRad, mu = std::sqrt(std::max(0.0f, 1.0f - rr * rr));
                    const float limb = (1.0f - 0.6f * (1.0f - mu)) / (1.0f - 0.6f / 3.0f);   // normalised so the disc integral is kept
                    s += cl::V3(lights[0].illuminance[0] * T[0], lights[0].illuminance[1] * T[1], lights[0].illuminance[2] * T[2]) * (limb / omega);
                }
                skyL[size_t(y) * W + x] = s;
            }
        });
        for (auto& t : pool) t.join();
    }
    // stars + moon disc from the P63 celestial functions (exact UDS star/moon payloads), driven by the clear-sky state:
    // the clouds occlude them physically in the composite. Two passes for the shader's fwidth tape (as render_sky).
    {
        const std::string assets = std::getenv("ASSETS") ? std::getenv("ASSETS") : "apps/engine/src/main/assets";
        const std::string d = assets + "/private_premium/p63_3/sky/";
        SolumAnalyticSkyState& csky = clear.getState().analyticSky;
        glsl::SkyShader base; SkyUniformsPort port; port.applyUniforms(base, csky);
        auto moonAlbedo = frames::loadPng(d + "moon_color.png", true, false), moonNormal = frames::loadPng(d + "moon_normal.png", false, false);
        auto tiling = frames::loadPng(d + "tiling_stars.png", true, true), noise = frames::loadPng(d + "stars_noise.png", false, true);
        auto aurora = frames::loadPng(d + "aurora_clouds.png", false, true);
        base.setTexture("moonAlbedo", moonAlbedo.get()); base.setTexture("moonNormal", moonNormal.get());
        base.setTexture("tilingStars", tiling.get()); base.setTexture("starsNoise", noise.get()); base.setTexture("auroraShape", aurora.get());
        base.resolution = glsl::vec2(float(W), float(H));
        base.materialParams.moonExact0.x *= moonScale; base.materialParams.moon0.x *= moonScale;   // MOON_SCALE: project setting, 1 = UDS size
        const glsl::vec3 sT(sunTo[0], sunTo[1], sunTo[2]), mT(moonTo[0], moonTo[1], moonTo[2]);
        const glsl::vec3 m2s = glsl::normalize(glsl::vec3(csky.moonToSunDirection[0], csky.moonToSunDirection[1], csky.moonToSunDirection[2]));
        const osky::V3 tmA = atm.transmittanceToTop(ap.bottomKm + observerKm, moonTo[1]);
        const glsl::vec3 moonT(tmA[0], tmA[1], tmA[2]);
        glsl::SkyShader::FwidthTape tape; tape.reset(W, H, glsl::SkyShader::kFwidthSites);
        std::atomic<double> moonEnergy{0.0};
        std::vector<cl::V3> moonBuf(size_t(W) * H, cl::V3(0.0f));
        for (int pass = 0; pass < 2; ++pass) {
            std::vector<std::thread> pool;
            for (int th = 0; th < 3; ++th) pool.emplace_back([&, th] {
                glsl::SkyShader sh = base; sh.tape = &tape; sh.pass = pass;
                for (int y = th; y < H; y += 3) for (int x = 0; x < W; ++x) {
                    const cl::V3 dv = dirOf(x, y); const glsl::vec3 v(dv.x, dv.y, dv.z);
                    sh.px = x; sh.py = y; sh.variable_eyeDirection = glsl::vec4(v, 0.0f);
                    sh.fragUv = glsl::vec2((x + 0.5f) / W, 1.0f - (y + 0.5f) / H);
                    const float moonMaskRadius = sh.materialParams.moonExactValues > 0.5f ? sh.materialParams.moonExact0.x * 0.5f : sh.materialParams.moon0.x;
                    const float moonMask = sh.angularDiskMask(v, mT, moonMaskRadius) * sh.materialParams.moon0.w;
                    glsl::vec3 col = sh.analyticStars(v, sT, 0.0f, moonMask);
                    col += sh.analyticAurora(v, sT);
                    float resolved = 0.0f;
                    const glsl::vec3 mc = sh.analyticMoon(v, mT, m2s, moonT, 0.0f, resolved);
                    if (pass == 1) {   // disc energy: radiance x pixel solid angle
                        float dOmega;
                        if (pano) dOmega = (6.2831853f / W) * (98.0f * 0.01745329f / H) * std::sqrt(std::max(0.0f, 1.0f - dv.y * dv.y));
                        else { const float pw = 2.0f * tf / W; const float cosC = cl::dot(dv, fwd); dOmega = pw * pw * cosC * cosC * cosC; }
                        moonEnergy.fetch_add(double(0.2126f * mc.x + 0.7152f * mc.y + 0.0722f * mc.z) * dOmega);
                        if (dv.y > -0.02f) moonBuf[size_t(y) * W + x] = cl::V3(std::max(0.0f, mc.x), std::max(0.0f, mc.y), std::max(0.0f, mc.z));
                    }
                    if (pass == 1 && dv.y > -0.02f) skyL[size_t(y) * W + x] += cl::V3(std::max(0.0f, col.x), std::max(0.0f, col.y), std::max(0.0f, col.z));
                }
            });
            for (auto& t : pool) t.join();
        }
        const float moonE = 0.2126f * lights[1].illuminance[0] + 0.7152f * lights[1].illuminance[1] + 0.0722f * lights[1].illuminance[2];
        // Orrery: the disc carries the moonlight it casts (like the sun disc). P63's disc carried ~4% of it, which read as
        // a dull coin without glow. Only when the whole disc is in the frame (energy measured); MOON_ENERGY=0 keeps P63.
        const float target = moonE * moonT.y;
        float k = 1.0f;
        const bool keep = std::getenv("MOON_ENERGY") && std::string(std::getenv("MOON_ENERGY")) == "0";
        if (!keep && moonEnergy.load() > 1e-9 && target > 0) k = float(target / moonEnergy.load());
        // displayed disc: capped so lunar detail survives tone mapping at night exposure (the eye resolves the maria);
        // MOON_DISC_CAP sets the cap (default 5x the P63 disc)
        k = std::min(k, std::getenv("MOON_DISC_CAP") ? std::stof(std::getenv("MOON_DISC_CAP")) : 5.0f);
        for (size_t i = 0; i < moonBuf.size(); ++i) skyL[i] += moonBuf[i] * k;
        std::fprintf(stderr, "moon disc energy %.4g vs moonlight %.4g -> scale %.2f\n", moonEnergy.load(), target, k);
    }
    // aerial perspective between the observer and the cloud: Rayleigh+Mie extinction at the mean path height (labelled
    // approximation), in-scatter toward the sky radiance of the same direction
    const osky::Medium md = osky::medium(ap, midKm * 0.5f);
    auto composite = [&](const cl::V3& s, float Tc, cl::V3 Lc, float depth) {
        if (depth > 0) {
            const cl::V3 Ta(std::exp(-md.ext[0] * depth), std::exp(-md.ext[1] * depth), std::exp(-md.ext[2] * depth));
            Lc = Lc * Ta + s * (1.0f - Tc) * (cl::V3(1.0f) - Ta);
        }
        return s * Tc + Lc;
    };
    auto writeFrame = [&](const std::string& tag, const std::vector<cl::V3>& hdr) {
        std::vector<double> lum(hdr.size()), wgt(hdr.size(), 1.0);
        for (size_t i = 0; i < hdr.size(); ++i) lum[i] = 0.2126 * hdr[i].x + 0.7152 * hdr[i].y + 0.0722 * hdr[i].z;
        const auto ex = solum::orrery::autoExposure(lum, wgt);
        std::vector<glsl::vec3> g(hdr.size());
        for (size_t i = 0; i < hdr.size(); ++i) g[i] = glsl::vec3(hdr[i].x, hdr[i].y, hdr[i].z);
        post(g, W, H); frames::writePng(outDir + "/" + scenario + (pano ? "_pano_" : "_") + tag + ".png", W, H, g, float(ex.exposure));
        return ex.exposure;
    };

    cl::CloudDome dome; dome.resize(DW, DH);
    auto t0 = std::chrono::steady_clock::now();
    dome.render(0, 1, trace);
    const double domeMs = std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now() - t0).count();
    // Air below a cloud deck is lit by the deck, not by the open sky: blend the clear-sky radiance toward the mean cloud
    // radiance by the solid-angle-weighted opacity of the upper hemisphere (labelled approximation of the
    // cloud-shadowed atmosphere; exact treatment = atmosphere march with the cloud shadow map, GPU stage).
    double opac = 0, wsum = 0; cl::V3 cloudMean(0.0f); double cmw = 0;
    for (int y = 0; y < DH; ++y) for (int x = 0; x < DW; ++x) {
        const cl::V3 d = dome.direction((x + 0.5f) / DW, (y + 0.5f) / DH); if (d.y < 0.02f) continue;
        const auto& t = dome.texel[size_t(y) * DW + x];
        const double w = 1.0;   // the warped v already concentrates rows at the horizon; uniform weight is close to solid angle there
        opac += w * (1.0 - t[3]); wsum += w;
        if (t[3] < 0.95f) { cloudMean += cl::V3(t[0], t[1], t[2]) * (1.0f / std::max(0.05f, 1.0f - t[3])); cmw += 1; }
    }
    const float deck = float(opac / std::max(1.0, wsum)), deckK = deck * deck;
    if (cmw > 0) cloudMean = cloudMean * float(1.0 / cmw);
    for (auto& v : skyL) v = v * (1.0f - deckK) + cloudMean * deckK * 0.85f;
    // cloud shadow map (60 x 60 km around the observer) -> ground shadows and crepuscular rays
    cl::CloudShadowMap shadow;
    const bool sunUp = L.lights[0].toLight.y > -0.02f && (L.lights[0].illuminance.x + L.lights[0].illuminance.y) > 0.0f;
    const auto tSh0 = std::chrono::steady_clock::now();
    if (sunUp) shadow.build(cfg, tx, L.lights[0].toLight, 0.0f, 0.0f, 60.0f, 256);
    const double shadowMs = std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now() - tSh0).count();
    // Single scattering of sunlight in the air below the clouds, with and without the cloud shadow. The difference is
    // subtracted from the (unshadowed) sky radiance: shafts of light and shadow come out of the same model as the sky.
    const float muS = L.lights[0].toLight.y;
    auto shaftDelta = [&](cl::V3 d, float maxT, cl::V3* unshadowed = nullptr) {
        cl::V3 acc(0.0f), opt(0.0f), un(0.0f);
        // under a closed deck the sky radiance is already replaced by deck light (deckK): only the open part gets shafts
        if (!sunUp || maxT <= 0) return acc;
        const float mu = cl::dot(d, L.lights[0].toLight);
        const float pR = 3.0f / (16.0f * 3.14159265f) * (1.0f + mu * mu);
        const float g = ap.mieG, pM = (1 - g * g) / (4 * 3.14159265f * std::pow(1 + g * g - 2 * g * mu, 1.5f));
        const int N = 40;
        float prev = 0;
        for (int k = 0; k < N; ++k) {
            const float f = (k + 0.5f) / N, t = maxT * f * f, dt = maxT * ((k + 1.0f) * (k + 1.0f) - float(k) * float(k)) / float(N * N);
            const float h = observerKm + d.y * t + t * t / (2.0f * cfg.planetRadiusKm);
            if (h < 0) break;
            if (h > cfg.bottomKm + 0.2f) { prev = t; continue; }   // above the cloud base the dome already carries the light
            const osky::Medium m = osky::medium(ap, h);
            const cl::V3 ext(m.ext[0], m.ext[1], m.ext[2]);
            opt += ext * (t - prev); prev = t;
            const float sh = shadow.sample(d.x * t, h, d.z * t, cfg);
            const osky::V3 Ts = atm.transmittanceToTop(ap.bottomKm + h, muS);
            const cl::V3 Tv(std::exp(-opt.x), std::exp(-opt.y), std::exp(-opt.z));
            const cl::V3 sc(m.scatR[0] * pR + m.scatM[0] * pM, m.scatR[1] * pR + m.scatM[1] * pM, m.scatR[2] * pR + m.scatM[2] * pM);
            const cl::V3 E(lights[0].illuminance[0] * Ts[0], lights[0].illuminance[1] * Ts[1], lights[0].illuminance[2] * Ts[2]);
            acc += Tv * sc * E * ((sh - 1.0f) * dt * (1.0f - deckK));
            un += Tv * sc * E * dt;
        }
        if (unshadowed) *unshadowed = un;
        return acc;
    };
    // ground (only visible from altitude; CAM_KM): grey-green albedo 0.15 (labelled scene stand-in), lit by sun x cloud
    // shadow + sky ambient, then aerial perspective toward the horizon sky radiance
    const cl::V3 groundAlbedo(0.13f, 0.15f, 0.10f);
    auto groundL = [&](cl::V3 d, float t, const cl::V3& horizonSky) {
        const float sh = shadow.sample(d.x * t, 0.0f, d.z * t, cfg);
        const osky::V3 Tg = atm.transmittanceToTop(ap.bottomKm + 0.0005f, muS);
        const cl::V3 Esun = sunUp ? cl::V3(lights[0].illuminance[0] * Tg[0], lights[0].illuminance[1] * Tg[1], lights[0].illuminance[2] * Tg[2]) * (std::max(0.0f, muS) * sh) : cl::V3(0.0f);
        const cl::V3 Lg = groundAlbedo * (Esun * (1.0f / 3.14159265f) + L.ambientTop * (1.0f - 0.7f * deck));
        const osky::Medium m0 = osky::medium(ap, observerKm * 0.5f);
        const cl::V3 Ta(std::exp(-m0.ext[0] * t), std::exp(-m0.ext[1] * t), std::exp(-m0.ext[2] * t));
        return Lg * Ta + horizonSky * (cl::V3(1.0f) - Ta);
    };
    // shadowed fraction r = (un + delta) / un of the air light, applied only to the air light actually in the pixel
    // (bounded by the pixel itself): the model's own single scattering can exceed what the sky LUT carries at low sun
    auto applyShafts = [&](cl::V3 px, cl::V3 d, float maxT, cl::V3 airInPixel) {
        cl::V3 un(0.0f);
        const cl::V3 dl = shaftDelta(d, maxT, &un);
        auto ch = [](float p, float u, float del, float a) {
            if (u <= 1e-12f) return p;
            const float r = std::clamp((u + del) / u, 0.0f, 1.0f), air = std::min({p, u, a});
            return p - air * (1.0f - r);
        };
        return cl::V3(ch(px.x, un.x, dl.x, airInPixel.x), ch(px.y, un.y, dl.y, airInPixel.y), ch(px.z, un.z, dl.z, airInPixel.z));
    };
    std::vector<cl::V3> hdr(size_t(W) * H);
    double cover = 0;
    // horizon sky per column for the ground's aerial perspective (pixel just above the horizon in the same azimuth)
    for (int y = 0; y < H; ++y) for (int x = 0; x < W; ++x) {
        const cl::V3 d = dirOf(x, y);
        const size_t i = size_t(y) * W + x;
        const float horizonDip = -std::sqrt(std::max(0.0f, 2.0f * observerKm / cfg.planetRadiusKm));
        if (d.y < horizonDip + 0.0005f && observerKm > 0.01f) {
            const float t = std::min(observerKm / std::max(1e-4f, -d.y), 400.0f);
            const auto hs = atm.radiance(observerKm, {d.x, 0.02f, d.z}, lights, 2, 12);
            const cl::V3 hsky = cl::V3(hs[0], hs[1], hs[2]) * (1.0f - deckK) + cloudMean * deckK * 0.85f;
            const osky::Medium m0 = osky::medium(ap, observerKm * 0.5f);
            const cl::V3 airG = hsky * cl::V3(1.0f - std::exp(-m0.ext[0] * t), 1.0f - std::exp(-m0.ext[1] * t), 1.0f - std::exp(-m0.ext[2] * t));
            hdr[i] = applyShafts(groundL(d, t, hsky), d, t, airG);
            continue;
        }
        if (d.y < dome.minSin) { hdr[i] = skyL[i]; continue; }
        const auto s = dome.sample(d);
        hdr[i] = composite(skyL[i], s[3], cl::V3(s[0], s[1], s[2]), s[4]);
        const float rayEnd = s[4] > 0 ? s[4] : 40.0f;
        // air light in this pixel: the visible sky part (s * Tc) plus the haze in front of the cloud
        cl::V3 airC = skyL[i] * s[3];
        if (s[4] > 0) airC += skyL[i] * (1.0f - s[3]) * cl::V3(1.0f - std::exp(-md.ext[0] * s[4]), 1.0f - std::exp(-md.ext[1] * s[4]), 1.0f - std::exp(-md.ext[2] * s[4]));
        hdr[i] = applyShafts(hdr[i], d, std::min(rayEnd, 40.0f), airC);
        cover += 1.0 - s[3];
    }
    std::fprintf(stderr, "shadow map %.0f ms\n", shadowMs);
    const double expo = writeFrame("orrery_dome", hdr);
    const double expoFlare = expo;
    // LIGHTNING=1: a cloud-to-ground flash at LKM km in the view direction (fixed exposure of the dark frame, as a camera)
    if (std::getenv("LIGHTNING") && !pano) {
        namespace lt = solum::orrery::lightning;
        const float distKm = std::getenv("LKM") ? std::stof(std::getenv("LKM")) : 4.0f;
        const uint32_t seed = std::getenv("LSEED") ? uint32_t(std::stoul(std::getenv("LSEED"))) : 7u;
        const float offX = std::getenv("LOFF") ? std::stof(std::getenv("LOFF")) : 0.0f;   // sideways offset, fraction of distance
        const cl::V3 hf = cl::normalize(cl::V3(fwd.x, 0, fwd.z)), hr(-hf.z, 0, hf.x);
        const cl::V3 base = (hf + hr * offX) * (distKm * 1000.0f);
        const auto bolt = lt::makeBolt({base.x, cfg.bottomKm * 1000.0f + 300.0f, base.z}, seed);
        const auto& pst = c.getState().precipitation;
        const float R = solum::orrery::precip::rainRateFromUds(pst.rain);
        const float sigmaRain = solum::orrery::precip::rainExtinctionPerM(R);
        // the heavy-rain core of a storm cell is a few km across; the observer sits in it, the bolt usually falls from
        // the next cell: rain path = min(distance, LRAIN m) (lab, default 800 m)
        const float rainPath = std::getenv("LRAIN") ? std::stof(std::getenv("LRAIN")) : 800.0f;
        auto rainT = [&](float r) { return std::exp(-sigmaRain * std::min(r, rainPath)); };
        const float pixAng = 2.0f * tf / W;
        const cl::V3 camM(0.0f, observerKm * 1000.0f, 0.0f);
        const cl::V3 flashPos(base.x, cfg.bottomKm * 1000.0f + 600.0f, base.z);
        std::fprintf(stderr, "lightning: %zu segments, %.1f km, rain %.1f mm/h (extinction %.2g /m), thunder after %.1f s\n",
                     bolt.size(), distKm, R, sigmaRain, lt::thunderDelayS(distKm * 1000.0f));
        auto renderFlash = [&](float env, std::vector<cl::V3>& out) {
            out = hdr;
            if (env <= 0) return;
            // 1) clouds lit by the flash as a point source: E = I / (r^2 + r0^2) (r0 ~ 500 m: the light leaves a lit
            //    volume inside the cloud, not a point), radiance = albedo E / pi on the cloud opacity. Peak luminous
            //    intensity I ~ 2e8 cd (lab, within the 1e7-1e9 cd range reported for return strokes); env = envelope
            const float Ipeak = 2.0e8f, r0 = 500.0f;
            const cl::V3 tint(0.82f, 0.86f, 1.0f);
            for (int y = 0; y < H; ++y) for (int x = 0; x < W; ++x) {
                const cl::V3 d = dirOf(x, y);
                const size_t i = size_t(y) * W + x;
                if (d.y < dome.minSin) continue;
                const auto sv = dome.sample(d);
                if (sv[3] >= 0.999f || sv[4] <= 0) continue;
                const cl::V3 P = camM + d * (sv[4] * 1000.0f);
                const cl::V3 q = P - flashPos; const float r2 = cl::dot(q, q);
                const float rc = std::sqrt(cl::dot(P - camM, P - camM));
                const float E = env * Ipeak / (r2 + r0 * r0);
                out[i] += tint * ((1.0f - sv[3]) * 0.9f / 3.14159f * E * rainT(rc));
            }
            // light scattered out of the direct beam by the rain is not lost: it arrives as a broad glow around the
            // bolt (forward-scattering drops, ~half of the scattered light within ~0.4 rad; lab)
            {
                const float rB = std::sqrt(cl::dot(flashPos - camM, flashPos - camM));
                const float Ecam = env * Ipeak / (rB * rB);
                const float f = (1.0f - rainT(rB)) * 0.25f, w = 0.7f;
                const cl::V3 fdir = cl::normalize(cl::V3(base.x, cfg.bottomKm * 500.0f, base.z) - camM);
                for (int y = 0; y < H; ++y) for (int x = 0; x < W; ++x) {
                    const float ang = std::acos(std::clamp(cl::dot(dirOf(x, y), fdir), -1.0f, 1.0f));
                    out[size_t(y) * W + x] += tint * (f * Ecam / (3.14159f * w * w) * std::exp(-ang * ang / (w * w)));
                }
            }
            // 2) the channel: line source, pixel radiance ~ P_l / (4 pi r alpha) (P_l lab), dimmed by rain between the
            //    bolt and the camera and by the cloud where the channel is inside it
            auto project = [&](cl::V3 p, float& sx, float& sy) {
                const cl::V3 v = cl::normalize(p - camM);
                const float z = cl::dot(v, fwd); if (z < 0.05f) return false;
                sx = (cl::dot(v, right) / z / tf * 0.5f + 0.5f) * W; sy = (0.5f - cl::dot(v, up) / z / (tf * H / W) * 0.5f) * H;
                return true;
            };
            const float Il = 2.0e8f / 5000.0f;   // peak intensity spread over ~5 km of channel (cd per metre)
            for (const auto& sg : bolt) {
                const cl::V3 a(sg.a.x, sg.a.y, sg.a.z), b(sg.b.x, sg.b.y, sg.b.z);
                float ax, ay, bx, by;
                if (!project(a, ax, ay) || !project(b, bx, by)) continue;
                const cl::V3 mid = (a + b) * 0.5f; const float r = std::sqrt(cl::dot(mid - camM, mid - camM));
                // line source: pixel radiance = intensity per length / (distance x pixel angle)
                float L = env * sg.intensity * Il / (r * pixAng) * rainT(r);
                const float len = std::hypot(bx - ax, by - ay);
                const int n = std::max(1, int(len * 2));
                for (int k = 0; k <= n; ++k) {
                    const float f = float(k) / n, sx = ax + (bx - ax) * f, sy = ay + (by - ay) * f;
                    const int ix = int(sx), iy = int(sy);
                    if (ix < 0 || iy < 0 || ix >= W || iy >= H) continue;
                    float vis = 1.0f;
                    const float hgt = a.y + (b.y - a.y) * f;
                    if (hgt > cfg.bottomKm * 1000.0f) {
                        const auto sv = dome.sample(dirOf(ix, iy));
                        vis = sv[3] + (1.0f - sv[3]) * 0.12f;   // inside the cloud: mostly hidden, diffuse glow carries it
                    }
                    // 2x2 anti-aliased deposit, branches thinner
                    const float fx = sx - ix, fy = sy - iy, w = sg.order == 0 ? 1.0f : 0.7f;
                    const float ws[4] = {(1 - fx) * (1 - fy), fx * (1 - fy), (1 - fx) * fy, fx * fy};
                    const int ox[4] = {0, 1, 0, 1}, oy[4] = {0, 0, 1, 1};
                    for (int q = 0; q < 4; ++q) {
                        const int px = ix + ox[q], py = iy + oy[q]; if (px >= W || py >= H) continue;
                        out[size_t(py) * W + px] += cl::V3(0.85f, 0.88f, 1.0f) * (L * vis * w * ws[q] / n * len * 0.5f);
                    }
                }
            }
        };
        double lexpo = expo;
        auto writeFixed = [&](const std::string& tag, const std::vector<cl::V3>& img) {
            std::vector<glsl::vec3> g(img.size());
            for (size_t i = 0; i < img.size(); ++i) g[i] = glsl::vec3(img[i].x, img[i].y, img[i].z);
            post(g, W, H); frames::writePng(outDir + "/" + scenario + "_" + tag + ".png", W, H, g, float(lexpo));
        };
        std::vector<cl::V3> img;
        // still: the frame integrates the envelope over a 1/30 s exposure starting at the first stroke
        auto frameEnv = [&](float t0) { float e = 0; for (int k = 0; k < 64; ++k) e += lt::flashEnvelope(t0 + (k + 0.5f) / 64 / 30.0f, seed); return e / 64.0f; };
        renderFlash(frameEnv(0.0f), img);
        {   // still: exposed for the flash frame, as a photographer would (the dark frame at this exposure is near black)
            std::vector<double> lum(img.size()), w(img.size(), 1.0);
            for (size_t i = 0; i < img.size(); ++i) lum[i] = std::min(1e6, 0.2126 * img[i].x + 0.7152 * img[i].y + 0.0722 * img[i].z);
            lexpo = solum::orrery::autoExposure(lum, w).exposure;
            std::fprintf(stderr, "lightning exposure %.4g (dark frame %.4g)\n", lexpo, expo);
        }
        writeFixed("lightning", img);
        // sequence: a fixed exposure between the dark and the flash frame (eye/camera cannot adapt within a flash)
        lexpo = std::sqrt(lexpo * expo) * (std::getenv("LEXPO") ? std::stof(std::getenv("LEXPO")) : 1.0f);
        if (const char* ls = std::getenv("LSEQ")) {
            const int n = std::stoi(ls);
            for (int f = 0; f < n; ++f) {
                const float t0 = (f - 4) / 30.0f;   // 4 dark frames first
                renderFlash(frameEnv(t0), img);
                char tag[32]; std::snprintf(tag, sizeof tag, "lseq%03d", f); writeFixed(tag, img);
            }
        }
    }
    // FLARESEQ=n: a building silhouette slides across the sun; the lens flare must fade with the covered part of the disc
    if (const char* fs = std::getenv("FLARESEQ")) {
        namespace fl = solum::orrery::flare;
        const int n = std::stoi(fs);
        const cl::V3 sd = L.lights[0].toLight;
        const float fz = cl::dot(sd, fwd);
        const float tv = tf * float(H) / float(W), aspect = float(W) / float(H);
        const float sunX = cl::dot(sd, right) / fz / tf, sunY = cl::dot(sd, up) / fz / tv;
        const float sunR = std::tan(sunVisRad) / tv;
        // cloud transmittance toward the sun, averaged over the disc
        float cloudT = 0; for (int k = 0; k < 5; ++k) { const float o = (k - 2) * 0.002f; cloudT += dome.sample(cl::normalize(sd + right * o)) [3]; } cloudT /= 5;
        const osky::V3 Ts = atm.transmittanceToTop(ap.bottomKm + observerKm, muS);
        const fl::Rgb sunCol{lights[0].illuminance[0] * Ts[0], lights[0].illuminance[1] * Ts[1], lights[0].illuminance[2] * Ts[2]};
        const float sunMax = std::max({sunCol.r, sunCol.g, sunCol.b, 1e-6f});
        const fl::Rgb tint{sunCol.r / sunMax, sunCol.g / sunMax, sunCol.b / sunMax};
        fl::FlareSettings fset; fl::FlareState fst;
        const cl::V3 facade = groundAlbedo * L.ambientTop * 0.6f;
        for (int f = 0; f < n; ++f) {
            // building: right edge moves from left of the sun to right of it; roof above the sun
            const float edge = sunX - 0.35f + 0.7f * float(f) / float(std::max(1, n - 1));
            const float roof = sunY + 0.25f;
            auto isSky = [&](float x, float y) { return (x < edge && y < roof) ? 0.0f : 1.0f; };
            const float target = fl::sunDiscVisibility(sunX, sunY, sunR, aspect, fset, isSky) * cloudT;
            const float vis = fl::smoothVisibility(fst, target, 1.0f / 30.0f, fset);
            std::vector<glsl::vec3> g(hdr.size());
            for (int y = 0; y < H; ++y) for (int x = 0; x < W; ++x) {
                const size_t i = size_t(y) * W + x;
                const float nx = (x + 0.5f) / W * 2 - 1, ny = 1 - (y + 0.5f) / H * 2;
                cl::V3 v = isSky(nx, ny) > 0.5f ? hdr[i] : facade;
                const fl::Rgb fr = fl::evaluate(nx, ny, sunX, sunY, aspect, vis, tint, sunMax, fset);
                g[i] = glsl::vec3(v.x + fr.r, v.y + fr.g, v.z + fr.b);
            }
            char tag[48]; std::snprintf(tag, sizeof tag, "flare%03d", f);
            post(g, W, H); frames::writePng(outDir + "/" + scenario + "_" + tag + ".png", W, H, g, float(expoFlare));
            std::fprintf(stderr, "flare %d edge %.3f target %.3f vis %.3f cloudT %.3f\n", f, edge, target, vis, cloudT);
        }
    }
    double refMs = 0, meanErr = 0, flickSumG = 0, flickMaxG = 0;
    if (ref) {
        std::vector<cl::V3> rh(hdr.size());
        t0 = std::chrono::steady_clock::now();
        std::vector<std::thread> pool;
        for (int th = 0; th < 3; ++th) pool.emplace_back([&, th] {
            for (int y = th; y < H; y += 3) for (int x = 0; x < W; ++x) {
                const size_t i = size_t(y) * W + x; const cl::V3 d = dirOf(x, y);
                const auto r = trace(d, x, y);
                rh[i] = composite(skyL[i], r.transmittance, r.radiance, r.depthKm);
            }
        });
        for (auto& t : pool) t.join();
        refMs = std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now() - t0).count();
        for (size_t i = 0; i < hdr.size(); ++i) {
            const double a = 0.2126 * hdr[i].x + 0.7152 * hdr[i].y + 0.0722 * hdr[i].z, b = 0.2126 * rh[i].x + 0.7152 * rh[i].y + 0.0722 * rh[i].z;
            meanErr += std::abs(a - b) / std::max(1e-6, b);
        }
        meanErr /= double(hdr.size());
        writeFrame("orrery_ref", rh);
    }
    // motion sequence: dome refreshed in 8 interleaved slices (one per frame), shown as crossfade between the last two
    // complete domes -> no camera-space history, no reprojection
    if (seq > 0) {
        // triple buffer: A (older complete), B (newer complete) are shown as a crossfade; C is built one slice per frame.
        // Every displayed texel moves monotonically from A to B, so no texel pops when its slice is refreshed.
        cl::CloudDome A = dome, B = dome, C = dome;
        const int slices = 8;
        // TIMESCALE: timelapse factor (stress test of the slice crossfade); frame interval 1/30 s of game time x factor
        const float dtFrame = (1.0f / 30.0f) * (std::getenv("TIMESCALE") ? std::stof(std::getenv("TIMESCALE")) : 1.0f);
        std::vector<float> prevLum; double flickSum = 0, flickMax = 0;
        for (int f = 0; f < seq; ++f) {
            const int k = f % slices;
            if (k == 0) { A = B; B = C; cfg.time += dtFrame * slices; }
            C.render(k, slices, trace);
            const float a = float(k + 1) / slices;
            for (int y = 0; y < H; ++y) for (int x = 0; x < W; ++x) {
                const cl::V3 d = dirOf(x, y); const size_t i = size_t(y) * W + x;
                if (d.y < dome.minSin) { hdr[i] = skyL[i]; continue; }
                auto p = A.sample(d), q = B.sample(d);
                std::array<float, 5> s; for (int c2 = 0; c2 < 4; ++c2) s[c2] = p[c2] + (q[c2] - p[c2]) * a; s[4] = q[4] > 0 ? q[4] : p[4];
                hdr[i] = composite(skyL[i], s[3], cl::V3(s[0], s[1], s[2]), s[4]);
            }
            // temporal stability: mean / max per-pixel relative luminance change between consecutive frames
            std::vector<float> lum(hdr.size());
            for (size_t i = 0; i < hdr.size(); ++i) lum[i] = 0.2126f * hdr[i].x + 0.7152f * hdr[i].y + 0.0722f * hdr[i].z;
            if (!prevLum.empty() && f > slices * 2) {
                double m = 0, mx = 0;
                for (size_t i = 0; i < lum.size(); ++i) { const double dd = std::abs(lum[i] - prevLum[i]) / std::max(1e-4f, prevLum[i]); m += dd; mx = std::max(mx, dd); }
                m /= double(lum.size()); flickSum += m; flickMax = std::max(flickMax, mx);
            }
            prevLum.swap(lum);
            flickSumG = flickSum; flickMaxG = flickMax;
            char tag[32]; std::snprintf(tag, sizeof tag, "seq%03d", f);
            std::vector<glsl::vec3> g(hdr.size());
            for (size_t i = 0; i < hdr.size(); ++i) g[i] = glsl::vec3(hdr[i].x, hdr[i].y, hdr[i].z);
            post(g, W, H); frames::writePng(outDir + "/" + scenario + "_" + tag + ".png", W, H, g, float(expo));   // fixed exposure across the sequence
        }
    }
    if (seq > 0) std::fprintf(stderr, "seq stability: mean frame-to-frame rel change %.5f, max pixel %.4f\n", seq > 2 * 8 + 1 ? flickSumG / (seq - 2 * 8 - 1) : 0.0, flickMaxG);
    std::printf("{\"scenario\":\"%s\",\"preset\":\"%s\",\"time\":%g,\"coverage\":%.3f,\"type\":%.2f,\"sunY\":%.4f,\"sunLux\":%.4g,"
                "\"deckOpacity\":%.3f,\"dome\":[%d,%d],\"domeRays\":%d,\"domeMs\":%.0f,\"refMs\":%.0f,\"domeVsRefMeanRelErr\":%.4f,\"cover\":%.3f,\"exposure\":%.4g,\"noiseGenMs\":%.0f}\n",
                scenario.c_str(), preset.c_str(), hhmm, cfg.coverage, cfg.type, sunTo[1], lit.sunLux, deck, DW, DH, DW * DH, domeMs, refMs, meanErr,
                cover / double(W * H), expo, genMs);
    return 0;
}
