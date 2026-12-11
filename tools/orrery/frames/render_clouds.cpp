// CPU reference frames of the P63 volumetric clouds, driven like the app (SolumAnalyticSkyRenderer.prepareAcceptedFrame):
//   density pass  = p63_10_cloud_volume_trace.mat with SOLUM_CLOUD_DENSITY_ONLY  (cloudRender0 = 0,0,1,0)
//   lighting pass = same source with SOLUM_CLOUD_LIGHTING_ONLY, reading the density pass (cloudRender0 = 0,0,0,1)
//   sky           = p63_3_analytic_sky.mat compositing the cloud frame (cloudRender0.y = 1, cloudPresentationManaged = 1)
// The app traces at 1/4 x 1/4 of the screen with a 4-phase 2x2 sub-pixel jitter and resolves the phases over time.
// Here: "single" = one phase at trace resolution (what one frame holds before history), "converged" = the 4 phases of
// the same trace resolution combined at their sub-pixel positions (what a perfect, ghost-free history reaches),
// "full" = the same shader at full screen resolution (upper bound of the method). Temporal artefacts need sequences.
// usage: render_clouds <pkg> <assets> <out dir> <scenario> <preset> <hhmm> <W> <H> <yawDeg> <pitchDeg>
#include "frame_common.h"
#include "sky_shader.h"
#include "cloud_density_shader.h"
#include "cloud_lighting_shader.h"
#include "sky_uniforms.h"
#include "../../../apps/engine/src/main/cpp/orrery/SolumOrreryExposure.h"
#include <chrono>
#include <thread>

using namespace solum::orrery::env;

int main(int argc, char** argv) {
    if (argc < 11) { std::fprintf(stderr, "usage\n"); return 2; }
    const std::string assets = argv[2], outDir = argv[3], scenario = argv[4], preset = argv[5];
    const float hhmm = std::stof(argv[6]); const int W = std::stoi(argv[7]), H = std::stoi(argv[8]);
    const float yaw = std::stof(argv[9]) * 0.01745329f, pitch = std::stof(argv[10]) * 0.01745329f;
    const int threads = 3;

    const SolumEnvironmentPackage pkg = solum::orrery::harness::loadPackage(argv[1]);
    SolumEnvironmentController c(pkg);
    c.getCelestialControls().weatherDrivesSky = true;
    c.setCelestialOnlyMode(true);   // the P63 celestial stage (same setup as render_sky / study_orrery)
    c.setTimePaused(true); c.setTime(hhmm); c.selectWeather(preset, 0.0f);
    for (int i = 0; i < 90; ++i) c.update(1.0f / 30);
    SolumAnalyticSkyState& sky = c.getState().analyticSky;

    const std::string d = assets + "/private_premium/p63_3/sky/";
    auto moonAlbedo = frames::loadPng(d + "moon_color.png", true, false), moonNormal = frames::loadPng(d + "moon_normal.png", false, false);
    auto tiling = frames::loadPng(d + "tiling_stars.png", true, true), noise = frames::loadPng(d + "stars_noise.png", false, true);
    auto diverse = frames::loadPng(d + "cloud_diverse_2d.png", false, true), aurora = frames::loadPng(d + "aurora_clouds.png", false, true);
    auto profile = frames::loadPng(d + "cloud_profile.png", false, false), turbulence = frames::loadPng(d + "cloud_turbulence_2d.png", false, true);
    // PROFILE_FLIP=1: hypothesis test — the profile PNG's rows reversed (V axis orientation not proven by the export record)
    if (std::getenv("PROFILE_FLIP") && std::string(std::getenv("PROFILE_FLIP")) == "1") {
        std::vector<glsl::vec4> f(profile->px.size());
        for (int y = 0; y < profile->h; ++y) for (int x = 0; x < profile->w; ++x) f[size_t(y) * profile->w + x] = profile->px[size_t(profile->h - 1 - y) * profile->w + x];
        profile->px.swap(f);
    }
    auto formation = frames::loadNpyVolume(d + "cloud_formation_volume.npy", {0, 1, 2});
    auto occupancy = frames::loadNpyVolume(d + "cloud_formation_volume.npy", {0});
    auto erosion = frames::loadNpyVolume(d + "cloud_erosion_volume_32.npy", {0, 1, 2, 3});
    auto bindCommon = [&](auto& s) {   // SolumAnalyticSkyRenderer.bindResources
        s.setTexture("moonAlbedo", moonAlbedo.get()); s.setTexture("moonNormal", moonNormal.get());
        s.setTexture("tilingStars", tiling.get()); s.setTexture("starsNoise", noise.get());
        s.setTexture("cloudComposite", diverse.get()); s.setTexture("auroraShape", aurora.get());
    };
    auto bindCloud = [&](auto& s) {
        bindCommon(s);
        s.setTexture("cloudFormationVolume", formation.get()); s.setTexture("cloudErosionVolume", erosion.get());
        s.setTexture("cloudProfile", profile.get()); s.setTexture("cloudTurbulence", turbulence.get());
        s.setTexture("cloudWorldOccupancyR", occupancy.get()); s.setTexture("cloudDensityInput", diverse.get());
    };
    SkyUniformsPort port;
    glsl::CloudDensityShader dens; glsl::CloudLightingShader lite; glsl::SkyShader skyS;
    port.cloudPassInstance = &lite; port.cloudDensityInstance = &dens;
    port.applyUniforms(dens, sky); port.applyUniforms(lite, sky); port.applyUniforms(skyS, sky);
    bindCloud(dens); bindCloud(lite); bindCommon(skyS);
    skyS.setTexture("cloudDiverse", diverse.get());
    lite.setParameter("cloud0", sky.cloudCoverage, sky.cloudDensity, sky.cloudSoftness, 1.0f);
    lite.setParameter("cloudRender0", 0.0f, 0.0f, 0.0f, 1.0f); lite.setParameter("caelion0", 0.0f, 0.0f, 0.0f, 0.0f);
    dens.setParameter("cloud0", sky.cloudCoverage, sky.cloudDensity, sky.cloudSoftness, sky.analyticClouds ? 1.0f : 0.0f);
    dens.setParameter("cloudRender0", 0.0f, 0.0f, 1.0f, 0.0f); dens.setParameter("caelion0", 0.0f, 0.0f, 0.0f, 0.0f);
    glsl::Texture2D lut; lut.repeat = false;
    if (sky.udsAtmosphereControlValues) {
        std::vector<float> rgba(size_t(SolumUdsAerialTransmittanceLut::WIDTH * SolumUdsAerialTransmittanceLut::HEIGHT * 4));
        SolumUdsAerialTransmittanceLut::fill(sky, rgba);
        lut.w = SolumUdsAerialTransmittanceLut::WIDTH; lut.h = SolumUdsAerialTransmittanceLut::HEIGHT; lut.px.resize(size_t(lut.w * lut.h));
        for (size_t i = 0; i < lut.px.size(); ++i) lut.px[i] = glsl::vec4(rgba[i * 4], rgba[i * 4 + 1], rgba[i * 4 + 2], rgba[i * 4 + 3]);
        skyS.setTexture("atmosphereAerialLut", &lut);
        skyS.setParameter("atmosphereAerialLutControl", 1.0f, SolumUdsAerialTransmittanceLut::MAX_DEPTH_KM,
                          SolumUdsAerialTransmittanceLut::MIN_ELEVATION_SIN, SolumUdsAerialTransmittanceLut::MAX_ELEVATION_SIN);
    }
    const glsl::vec3 cam(0.0f, float(c.getCameraY()), 0.0f);
    for (auto* s : std::initializer_list<glsl::FilamentShim*>{&dens, &lite, &skyS}) s->cameraPosition = cam;

    // camera
    const glsl::vec3 fwd = glsl::normalize(glsl::vec3(std::sin(yaw) * std::cos(pitch), std::sin(pitch), -std::cos(yaw) * std::cos(pitch)));
    const glsl::vec3 right = glsl::normalize(glsl::cross(fwd, glsl::vec3(0, 1, 0))), up = glsl::cross(right, fwd);
    const float tanH = std::tan(0.5f * 70.0f * 0.01745329f);
    auto ray = [&](float sx, float sy, int w, int h) {   // sx, sy in pixels of a w x h target (centre = +0.5)
        const float u = (sx / w * 2 - 1) * tanH, v = (1 - sy / h * 2) * tanH * float(H) / float(W);
        return glsl::normalize(fwd + right * u + up * v);
    };
    glsl::mat4 proj; proj[0][0] = 1.0f / tanH; proj[1][1] = 1.0f / (tanH * float(H) / float(W));
    dens.clipFromView = proj; lite.clipFromView = proj; skyS.clipFromView = proj;

    // cloud frame at trace resolution (tw x th), phases 0..3
    auto traceCloud = [&](int tw, int th, int phase, std::vector<glsl::vec4>& out, std::vector<glsl::vec4>& meta) {
        out.assign(size_t(tw) * th, glsl::vec4(0.0f)); meta.assign(size_t(tw) * th, glsl::vec4(0.0f));
        glsl::Texture2D densTex; densTex.repeat = false; densTex.w = tw; densTex.h = th; densTex.px.assign(size_t(tw) * th, glsl::vec4(0.0f));
        for (int pass = 0; pass < 2; ++pass) {
            std::vector<std::thread> pool;
            for (int t = 0; t < threads; ++t) pool.emplace_back([&, t] {
                glsl::CloudDensityShader ds = dens; glsl::CloudLightingShader ls = lite;
                ds.setParameter("cloudSampling0", phase * 0.25f, 0.0f, 0.0f, 0.0f); ls.setParameter("cloudSampling0", phase * 0.25f, 0.0f, 0.0f, 0.0f);
                ls.setTexture("cloudDensityInput", &densTex);
                for (int y = t; y < th; y += threads) for (int x = 0; x < tw; ++x) {
                    const glsl::vec3 r = ray(x + 0.5f, y + 0.5f, tw, th);
                    glsl::MaterialInputs m;
                    if (pass == 0) {
                        ds.variable_eyeDirection = glsl::vec4(r, 0.0f);
                        ds.rayDx = ray(x + 1.5f, y + 0.5f, tw, th) - r; ds.rayDy = ray(x + 0.5f, y + 1.5f, tw, th) - r;
                        ds.material(m); densTex.px[size_t(th - 1 - y) * tw + x] = m.baseColor;
                    } else {
                        // the lighting pass traces the same jittered sub-pixel ray as the density pass
                        const float phaseIndex = float(phase), jx = std::fmod(phaseIndex, 2.0f) * 0.5f - 0.25f, jy = std::floor(phaseIndex * 0.5f) * 0.5f - 0.25f;
                        ls.rayDx = ray(x + 1.5f, y + 0.5f, tw, th) - r; ls.rayDy = ray(x + 0.5f, y + 1.5f, tw, th) - r;
                        ls.variable_eyeDirection = glsl::vec4(r, 0.0f);
                        ls.fragUv = glsl::vec2((x + 0.5f) / tw, 1.0f - (y + 0.5f) / th);
                        ls.material(m); out[size_t(y) * tw + x] = m.baseColor;
                        const glsl::vec4 dd = densTex.px[size_t(th - 1 - y) * tw + x];
                        meta[size_t(y) * tw + x] = glsl::vec4(dd.x, dd.y, dd.w, dd.z);
                        (void)jx; (void)jy;
                    }
                }
            });
            for (auto& th2 : pool) th2.join();
        }
    };
    // the density texture is addressed by viewport uv in the lighting pass: our densTex rows are top-down, uv.y is bottom-up
    // -> flip on lookup by storing rows bottom-up instead
    auto composite = [&](const std::vector<glsl::vec4>& cloud, const std::vector<glsl::vec4>& meta, int tw, int th, const std::string& tag) {
        glsl::Texture2D ct, mt; ct.repeat = mt.repeat = false; ct.w = mt.w = tw; ct.h = mt.h = th;
        ct.px.resize(cloud.size()); mt.px.resize(meta.size());
        for (int y = 0; y < th; ++y) for (int x = 0; x < tw; ++x) {   // texture row 0 = uv.y 0 = bottom of the screen
            ct.px[size_t(th - 1 - y) * tw + x] = cloud[size_t(y) * tw + x]; mt.px[size_t(th - 1 - y) * tw + x] = meta[size_t(y) * tw + x];
        }
        glsl::SkyShader s0 = skyS;
        s0.setTexture("cloudComposite", &ct); s0.setTexture("cloudMetadata", &mt);
        s0.setParameter("cloudRender0", 0.0f, 1.0f, 0.0f, 0.0f); s0.setParameter("cloudPresentationManaged", 1.0f);
        glsl::SkyShader::FwidthTape tape; tape.reset(W, H, glsl::SkyShader::kFwidthSites);
        std::vector<glsl::vec3> hdr(size_t(W) * H);
        for (int pass = 0; pass < 2; ++pass) {
            std::vector<std::thread> pool;
            for (int t = 0; t < threads; ++t) pool.emplace_back([&, t] {
                glsl::SkyShader s = s0; s.tape = &tape; s.pass = pass;
                for (int y = t; y < H; y += threads) for (int x = 0; x < W; ++x) {
                    s.px = x; s.py = y; s.variable_eyeDirection = glsl::vec4(ray(x + 0.5f, y + 0.5f, W, H), 0.0f);
                    s.fragUv = glsl::vec2((x + 0.5f) / W, 1.0f - (y + 0.5f) / H);
                    glsl::MaterialInputs m; s.material(m);
                    if (pass == 1) hdr[size_t(y) * W + x] = m.baseColor.xyz();
                }
            });
            for (auto& th2 : pool) th2.join();
        }
        std::vector<double> L(hdr.size()), w;
        for (size_t i = 0; i < hdr.size(); ++i) L[i] = 0.2126 * hdr[i].x + 0.7152 * hdr[i].y + 0.0722 * hdr[i].z;
        const auto ex = solum::orrery::autoExposure(L, w);
        const std::string base = outDir + "/" + scenario + "_" + tag;
        frames::writePng(base + ".png", W, H, hdr, 1.0f);
        frames::writePng(base + "_ae.png", W, H, hdr, float(ex.exposure));
        double cover = 0; for (const auto& v : cloud) cover += v.w; cover /= double(cloud.size());
        return std::pair<double, double>(cover, ex.exposure);
    };
    // the lighting pass samples cloudDensityInput by viewport uv (bottom-up): store density rows bottom-up as well
    // (handled inside traceCloud by sampling at fragUv; densTex rows are written top-down, so flip once here)
    std::printf("{\"scenario\":\"%s\",\"preset\":\"%s\",\"time\":%g,\"clouds\":%d,\"volumetric\":%d,\"coverage\":%.4f,\"density\":%.4f,\"quality\":%.0f,\"sunY\":%.4f,\"skyScale\":%.4g,\"sunLux\":%.4g",
                scenario.c_str(), c.getState().activePreset.c_str(), hhmm, int(sky.analyticClouds), int(sky.usingVolumetricClouds),
                sky.cloudCoverage, sky.cloudDensity, double(lite.materialParams.cloud2.w), sky.sunDirection[1], sky.udsDaylightRadianceScale, c.getState().lighting.sunLux);
    const int tw = (W + 3) / 4, th = (H + 3) / 4;
    std::vector<glsl::vec4> cl, me;
    auto t0 = std::chrono::steady_clock::now();
    traceCloud(tw, th, 0, cl, me);
    auto t1 = std::chrono::steady_clock::now();
    auto single = composite(cl, me, tw, th, "p63_single");
    // converged: the 4 jittered phases interleaved into a 2x trace grid (the resolve's ideal reconstruction)
    std::vector<glsl::vec4> cl2(size_t(tw * 2) * th * 2), me2(cl2.size());
    for (int ph = 0; ph < 4; ++ph) {
        std::vector<glsl::vec4> a, b; traceCloud(tw, th, ph, a, b);
        const int ox = ph % 2, oy = ph / 2;   // jitter x = -0.25/+0.25, y = -0.25/+0.25 (screen y down: dFdy grows downward)
        for (int y = 0; y < th; ++y) for (int x = 0; x < tw; ++x) {
            cl2[size_t(y * 2 + oy) * tw * 2 + size_t(x * 2 + ox)] = a[size_t(y) * tw + x]; me2[size_t(y * 2 + oy) * tw * 2 + size_t(x * 2 + ox)] = b[size_t(y) * tw + x];
        }
    }
    auto conv = composite(cl2, me2, tw * 2, th * 2, "p63_converged");
    std::vector<glsl::vec4> clF, meF; traceCloud(W, H, 0, clF, meF);
    auto t2 = std::chrono::steady_clock::now();
    auto full = composite(clF, meF, W, H, "p63_fullres");
    std::printf(",\"coverSingle\":%.4f,\"coverConverged\":%.4f,\"coverFull\":%.4f,\"aeSingle\":%.4g,\"aeFull\":%.4g,\"traceQuarterMs\":%.0f,\"traceFullMs\":%.0f}\n",
                single.first, conv.first, full.first, single.second, full.second,
                std::chrono::duration<double, std::milli>(t1 - t0).count(), std::chrono::duration<double, std::milli>(t2 - t1).count());
    return 0;
}
