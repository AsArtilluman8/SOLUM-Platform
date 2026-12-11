// CPU reference frames of the P63 sky material (p63_3_analytic_sky.mat), driven exactly like the app:
// controller (parity-verified C++ port) -> SolumAnalyticSkyState -> applyUniforms (ported from Java) -> shader per pixel.
// Output: linear HDR -> camera exposure (app default 1.0, Camera.setExposure(float)) -> ACES (Hill RRT+ODT fit,
// an approximation of Filament's ACES tone mapper) -> sRGB PNG. Clouds are NOT composited here (cloudRender0 = 0,
// the volumetric cloud pass is the separate material p63_10_cloud_volume_trace.mat, checked as its own system).
// usage: render_sky <pkg.txt> <assets dir> <out dir> <scenario> <preset> <time hhmm> [view: pano|sun|moon] [w h]
#include "sky_shader.h"
#include "sky_uniforms.h"
#include "../../../apps/engine/src/main/cpp/orrery/SolumOrrerySky.h"
#include "../../../apps/engine/src/main/cpp/orrery/SolumOrreryExposure.h"
#include "../../../apps/engine/src/main/cpp/orrery/SolumOrrerySkyAtmosphere.h"
#include "../env_harness.h"
#include <png.h>
#include <cstdio>
#include <thread>
#include <memory>

using namespace solum::orrery::env;

static std::unique_ptr<glsl::Texture2D> loadPng(const std::string& path, bool srgb, bool repeat) {
    png_image img{}; img.version = PNG_IMAGE_VERSION;
    if (!png_image_begin_read_from_file(&img, path.c_str())) throw std::runtime_error("png read failed: " + path);
    img.format = PNG_FORMAT_RGBA;
    std::vector<uint8_t> buf(PNG_IMAGE_SIZE(img));
    if (!png_image_finish_read(&img, nullptr, buf.data(), 0, nullptr)) throw std::runtime_error("png decode failed: " + path);
    auto t = std::make_unique<glsl::Texture2D>();
    t->w = int(img.width); t->h = int(img.height); t->repeat = repeat; t->px.resize(size_t(t->w) * size_t(t->h));
    auto lin = [&](uint8_t v) { float c = v / 255.0f; return srgb ? (c <= 0.04045f ? c / 12.92f : std::pow((c + 0.055f) / 1.055f, 2.4f)) : c; };
    // Filament samples the texture with V=0 at the first uploaded row (Bitmap rows top-down, no flip)
    for (size_t i = 0; i < t->px.size(); ++i) t->px[i] = glsl::vec4(lin(buf[i * 4]), lin(buf[i * 4 + 1]), lin(buf[i * 4 + 2]), buf[i * 4 + 3] / 255.0f);
    return t;
}

static float aces(float x) { return std::clamp((x * (2.51f * x + 0.03f)) / (x * (2.43f * x + 0.59f) + 0.14f), 0.0f, 1.0f); }
static glsl::vec3 tonemap(glsl::vec3 c) {
    // Hill fit: sRGB -> (RRT_SAT) AP1, fitted RRT+ODT curve, back to sRGB
    const float a[9] = {0.59719f, 0.35458f, 0.04823f, 0.07600f, 0.90834f, 0.01566f, 0.02840f, 0.13383f, 0.83777f};
    const float b[9] = {1.60475f, -0.53108f, -0.07367f, -0.10208f, 1.10813f, -0.00605f, -0.00327f, -0.07276f, 1.07602f};
    glsl::vec3 v(a[0] * c.x + a[1] * c.y + a[2] * c.z, a[3] * c.x + a[4] * c.y + a[5] * c.z, a[6] * c.x + a[7] * c.y + a[8] * c.z);
    auto f = [](float x) { float n = x * (x + 0.0245786f) - 0.000090537f, d = x * (0.983729f * x + 0.4329510f) + 0.238081f; return n / d; };
    v = glsl::vec3(f(v.x), f(v.y), f(v.z));
    return glsl::vec3(std::clamp(b[0] * v.x + b[1] * v.y + b[2] * v.z, 0.f, 1.f), std::clamp(b[3] * v.x + b[4] * v.y + b[5] * v.z, 0.f, 1.f),
                      std::clamp(b[6] * v.x + b[7] * v.y + b[8] * v.z, 0.f, 1.f));
}
static uint8_t srgb8(float l) { float s = l <= 0.0031308f ? l * 12.92f : 1.055f * std::pow(l, 1.0f / 2.4f) - 0.055f; return uint8_t(std::lround(std::clamp(s, 0.f, 1.f) * 255.f)); }

int main(int argc, char** argv) {
    if (argc < 7) { std::fprintf(stderr, "usage\n"); return 2; }
    const std::string assets = argv[2], outDir = argv[3], scenario = argv[4], preset = argv[5];
    const float hhmm = std::stof(argv[6]);
    const std::string view = argc > 7 ? argv[7] : "pano";
    const int W = argc > 9 ? std::stoi(argv[8]) : (view == "pano" ? 1024 : 768), H = argc > 9 ? std::stoi(argv[9]) : (view == "pano" ? 320 : 432);

    const SolumEnvironmentPackage pkg = solum::orrery::harness::loadPackage(argv[1]);
    SolumEnvironmentController c(pkg);
    c.getCelestialControls().weatherDrivesSky = true;
    c.setCelestialOnlyMode(true);
    c.setTimePaused(true); c.setTime(hhmm); c.selectWeather(preset, 0.0f);
    for (int i = 0; i < 90; ++i) c.update(1.0f / 30);
    SolumAnalyticSkyState& sky = c.getState().analyticSky;
    // ORRERY=1: Orrery sky changes on top of the P63 state (SolumOrrerySky.h)
    // ORRERY=1: P63 shader + Orrery daylight scale + auto exposure. ORRERY=2: Orrery physical atmosphere
    // (SolumOrrerySkyAtmosphere.h, UE SkyAtmosphere model with the UDS coefficients) + P63 celestial functions + auto exposure.
    const std::string orreryMode = std::getenv("ORRERY") ? std::getenv("ORRERY") : "0";
    const bool orrery = orreryMode == "1" || orreryMode == "2", physical = orreryMode == "2";
    float referenceSunY = -1.0f, anchorScale = 1.0f;
    if (orrery) {
        SolumEnvironmentController probe(pkg);
        probe.getCelestialControls().weatherDrivesSky = true; probe.setCelestialOnlyMode(true); probe.setTimePaused(true);
        probe.selectWeather(preset, 0.0f);
        for (int t = 0; t < 2400; t += 5) { probe.setTime(float(t)); probe.update(1.0f / 30);
            const auto& ps = probe.getState().analyticSky;
            if (ps.sunDirection[1] > referenceSunY) { referenceSunY = ps.sunDirection[1]; anchorScale = ps.udsDaylightRadianceScale; } }
        sky.udsDaylightRadianceScale = solum::orrery::orreryDaylightRadianceScale(sky, anchorScale);
    }

    glsl::SkyShader base;
    SkyUniformsPort port;
    port.applyUniforms(base, sky);
    // resources (SolumAnalyticSkyResources: first existing path, srgb flag, sampler wrap)
    const std::string d = assets + "/private_premium/p63_3/sky/";
    auto moonAlbedo = loadPng(d + "moon_color.png", true, false), moonNormal = loadPng(d + "moon_normal.png", false, false);
    auto tiling = loadPng(d + "tiling_stars.png", true, true), noise = loadPng(d + "stars_noise.png", false, true);
    auto diverse = loadPng(d + "cloud_diverse_2d.png", false, true), aurora = loadPng(d + "aurora_clouds.png", false, true);
    base.setTexture("moonAlbedo", moonAlbedo.get()); base.setTexture("moonNormal", moonNormal.get());
    base.setTexture("tilingStars", tiling.get()); base.setTexture("starsNoise", noise.get());
    base.setTexture("cloudDiverse", diverse.get()); base.setTexture("cloudComposite", diverse.get());
    base.setTexture("cloudMetadata", diverse.get()); base.setTexture("auroraShape", aurora.get());
    // ensureAtmosphereAerialLut
    glsl::Texture2D lut; lut.repeat = false;
    if (sky.udsAtmosphereControlValues) {
        std::vector<float> rgba(size_t(SolumUdsAerialTransmittanceLut::WIDTH * SolumUdsAerialTransmittanceLut::HEIGHT * 4));
        SolumUdsAerialTransmittanceLut::fill(sky, rgba);
        lut.w = SolumUdsAerialTransmittanceLut::WIDTH; lut.h = SolumUdsAerialTransmittanceLut::HEIGHT; lut.px.resize(size_t(lut.w * lut.h));
        for (size_t i = 0; i < lut.px.size(); ++i) lut.px[i] = glsl::vec4(rgba[i * 4], rgba[i * 4 + 1], rgba[i * 4 + 2], rgba[i * 4 + 3]);
        base.setTexture("atmosphereAerialLut", &lut);
        base.setParameter("atmosphereAerialLutControl", 1.0f, SolumUdsAerialTransmittanceLut::MAX_DEPTH_KM,
                          SolumUdsAerialTransmittanceLut::MIN_ELEVATION_SIN, SolumUdsAerialTransmittanceLut::MAX_ELEVATION_SIN);
    } else {
        base.setTexture("atmosphereAerialLut", diverse.get());
        base.setParameter("atmosphereAerialLutControl", 0.0f, SolumUdsAerialTransmittanceLut::MAX_DEPTH_KM,
                          SolumUdsAerialTransmittanceLut::MIN_ELEVATION_SIN, SolumUdsAerialTransmittanceLut::MAX_ELEVATION_SIN);
    }
    base.setParameter("cloudRender0", 0.0f, 0.0f, 0.0f, 0.0f);
    base.setParameter("cloudPresentationManaged", 1.0f);
    base.cameraPosition = glsl::vec3(0.0f, float(c.getCameraY()), 0.0f);
    base.resolution = glsl::vec2(float(W), float(H));

    // view rays (Filament: +Y up, camera looks along -Z at azimuth 0)
    glsl::vec3 fwd(0, 0, -1);
    auto dirOf = [&](int x, int y) {
        if (view == "pano") {
            const float az = (x + 0.5f) / W * 6.2831853f, el = (-8.0f + (1.0f - (y + 0.5f) / H) * 98.0f) * 0.01745329f;
            return glsl::vec3(std::sin(az) * std::cos(el), std::sin(el), -std::cos(az) * std::cos(el));
        }
        const glsl::vec3 right = glsl::normalize(glsl::cross(fwd, glsl::vec3(0, 1, 0))), up = glsl::cross(right, fwd);
        const float t = std::tan(0.5f * 70.0f * 0.01745329f), u = ((x + 0.5f) / W * 2 - 1) * t, v = (1 - (y + 0.5f) / H * 2) * t * H / W;
        return glsl::normalize(fwd + right * u + up * v);
    };
    if (view != "pano") {
        glsl::vec3 target = view == "sun" ? sky.sunDirection.size() ? glsl::vec3(sky.sunDirection[0], sky.sunDirection[1], sky.sunDirection[2]) : fwd
                                          : glsl::vec3(sky.moonDirection[0], sky.moonDirection[1], sky.moonDirection[2]);
        target = glsl::normalize(target);
        const float el = std::asin(std::clamp(target.y, -1.f, 1.f)), pitch = std::max(el, 0.12f);   // keep some horizon in view
        glsl::vec3 h = glsl::normalize(glsl::vec3(target.x, 0, target.z));
        fwd = glsl::normalize(h * std::cos(pitch) + glsl::vec3(0, std::sin(pitch), 0));
    }

    // Orrery physical atmosphere for this frame
    namespace osky = solum::orrery::sky;
    osky::Params ap;
    for (int i = 0; i < 3; ++i) {
        ap.rayleighScattering[i] = sky.udsAtmosphereRayleighCoefficients[size_t(i)];
        ap.mieScattering[i] = sky.udsAtmosphereMieCoefficients[size_t(i)];
        ap.absorption[i] = sky.udsAtmosphereAbsorptionColor[size_t(i)] * sky.udsAtmosphereAbsorptionIntensity;
    }
    ap.mieG = sky.udsCurrentMieAnisotropy;
    std::unique_ptr<osky::Atmosphere> atm;
    osky::Atmosphere::Light lights[2];
    const auto& lit = c.getState().lighting;
    const glsl::vec3 sunTo = glsl::normalize(glsl::vec3(sky.sunDirection[0], sky.sunDirection[1], sky.sunDirection[2]));
    const glsl::vec3 moonTo = glsl::normalize(glsl::vec3(sky.moonDirection[0], sky.moonDirection[1], sky.moonDirection[2]));
    const float observerKm = float(c.getCameraY()) / 1000.0f;
    glsl::vec3 sunT(1.0f), moonT(1.0f);
    if (physical) {
        atm = std::make_unique<osky::Atmosphere>(ap);
        lights[0] = {{sunTo.x, sunTo.y, sunTo.z}, osky::operator*(osky::V3{lit.sunColor[0], lit.sunColor[1], lit.sunColor[2]}, lit.sunLux)};
        lights[1] = {{moonTo.x, moonTo.y, moonTo.z}, osky::operator*(osky::V3{lit.moonColor[0], lit.moonColor[1], lit.moonColor[2]}, lit.moonLux)};
        const float r0 = ap.bottomKm + std::max(observerKm, 0.001f);
        const auto ts = atm->transmittanceToTop(r0, sunTo.y), tm = atm->transmittanceToTop(r0, moonTo.y);
        sunT = glsl::vec3(ts[0], ts[1], ts[2]); moonT = glsl::vec3(tm[0], tm[1], tm[2]);
    }
    auto physicalPixel = [&](glsl::SkyShader& s, const glsl::vec3& v) {
        const auto L = atm->radiance(observerKm, {v.x, v.y, v.z}, lights, 2);
        glsl::vec3 color(L[0], L[1], L[2]);
        const float moonMaskRadius = s.materialParams.moonExactValues > 0.5f ? s.materialParams.moonExact0.x * 0.5f : s.materialParams.moon0.x;
        const float moonMask = s.angularDiskMask(v, moonTo, moonMaskRadius) * s.materialParams.moon0.w;
        color += s.analyticStars(v, sunTo, 0.0f, moonMask);
        color += s.analyticAurora(v, sunTo);
        color += s.analyticSun(v, sunTo, sunT, 0.0f);
        float resolved = 0.0f;
        color += s.analyticMoon(v, moonTo, glsl::normalize(glsl::vec3(sky.moonToSunDirection[0], sky.moonToSunDirection[1], sky.moonToSunDirection[2])), moonT, 0.0f, resolved);
        return glsl::max(color, glsl::vec3(0.0f));
    };

    glsl::SkyShader::FwidthTape tape; tape.reset(W, H, glsl::SkyShader::kFwidthSites);
    std::vector<glsl::vec3> hdr(size_t(W) * size_t(H));
    const int threads = 3;   // thermal budget (owner: 65 °C)
    for (int pass = 0; pass < 2; ++pass) {
        std::vector<std::thread> pool;
        for (int t = 0; t < threads; ++t) pool.emplace_back([&, t] {
            glsl::SkyShader s = base; s.tape = &tape; s.pass = pass;
            for (int y = t; y < H; y += threads) for (int x = 0; x < W; ++x) {
                s.px = x; s.py = y;
                s.variable_eyeDirection = glsl::vec4(dirOf(x, y), 0.0f);
                s.fragUv = glsl::vec2((x + 0.5f) / W, 1.0f - (y + 0.5f) / H);
                glsl::vec3 out;
                if (physical) out = physicalPixel(s, s.variable_eyeDirection.xyz());
                else { glsl::MaterialInputs m; s.material(m); out = m.baseColor.xyz(); }
                if (pass == 1) hdr[size_t(y) * size_t(W) + size_t(x)] = out;
            }
        });
        for (auto& th : pool) th.join();
    }
    // P63: fixed app exposure 1.0. ORRERY=1: UDS-configured UE auto exposure over the frame (SolumOrreryExposure.h),
    // pano weighted by solid angle (cos elevation), sky only (no scene geometry in these frames).
    float exposure = 1.0f;
    solum::orrery::ExposureResult ex;
    if (orrery) {
        std::vector<double> L(hdr.size()), w(hdr.size());
        for (int y = 0; y < H; ++y) for (int x = 0; x < W; ++x) {
            const size_t i = size_t(y) * size_t(W) + size_t(x); const glsl::vec3 v = hdr[i];
            L[i] = 0.2126 * v.x + 0.7152 * v.y + 0.0722 * v.z;
            w[i] = view == "pano" ? std::max(0.0, double(dirOf(x, y).y) >= -0.01 ? std::sqrt(std::max(0.0, 1.0 - double(dirOf(x, y).y) * dirOf(x, y).y)) : 0.0) : 1.0;
        }
        ex = solum::orrery::autoExposure(L, w);
        exposure = float(ex.exposure);
    }
    std::vector<uint8_t> rgb(size_t(W) * size_t(H) * 3);
    double sumL = 0, maxL = 0; size_t nonFinite = 0;
    for (size_t i = 0; i < hdr.size(); ++i) {
        glsl::vec3 v = hdr[i];
        if (!std::isfinite(v.x) || !std::isfinite(v.y) || !std::isfinite(v.z)) { ++nonFinite; v = glsl::vec3(1, 0, 1); }
        const double L = 0.2126 * v.x + 0.7152 * v.y + 0.0722 * v.z; sumL += L; maxL = std::max(maxL, L);
        const glsl::vec3 o = tonemap(v * exposure);
        rgb[i * 3] = srgb8(o.x); rgb[i * 3 + 1] = srgb8(o.y); rgb[i * 3 + 2] = srgb8(o.z);
    }
    const std::string base_name = outDir + "/" + scenario + "_" + view + (physical ? "_orrery2" : orrery ? "_orrery" : "");
    png_image img{}; img.version = PNG_IMAGE_VERSION; img.width = png_uint_32(W); img.height = png_uint_32(H); img.format = PNG_FORMAT_RGB;
    if (!png_image_write_to_file(&img, (base_name + ".png").c_str(), 0, rgb.data(), 0, nullptr)) throw std::runtime_error("png write failed");
    FILE* f = std::fopen((base_name + ".hdr.bin").c_str(), "wb"); std::fwrite(hdr.data(), sizeof(glsl::vec3), hdr.size(), f); std::fclose(f);
    std::printf("{\"scenario\":\"%s\",\"view\":\"%s\",\"preset\":\"%s\",\"time\":%g,\"w\":%d,\"h\":%d,\"meanL\":%.6g,\"maxL\":%.6g,\"nonFinite\":%zu,"
                "\"sunDir\":[%.5f,%.5f,%.5f],\"moonDir\":[%.5f,%.5f,%.5f],\"udsAtmosphere\":%d,\"exactSun\":%d,\"exactMoon\":%d,\"exactStars\":%d,\"aurora\":%d,\"orrery\":%d,\"skyScale\":%.6g,\"refSunY\":%.5f,\"exposure\":%.6g,\"avgEv100\":%.4f,\"compEv\":%.4f}\n",
                scenario.c_str(), view.c_str(), c.getState().activePreset.c_str(), hhmm, W, H, sumL / double(hdr.size()), maxL, nonFinite,
                sky.sunDirection[0], sky.sunDirection[1], sky.sunDirection[2], sky.moonDirection[0], sky.moonDirection[1], sky.moonDirection[2],
                int(sky.udsAtmosphereControlValues), int(sky.udsExactSunValues), int(sky.udsExactMoonValues), int(sky.udsExactStarValues), int(sky.udsAuroraEnabled), int(orrery), sky.udsDaylightRadianceScale, referenceSunY, exposure, ex.ev100, ex.compensationEv);
    return 0;
}
