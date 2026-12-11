// Shared Orrery frame environment for the CPU frame tools: P63 controller state -> Orrery atmosphere, clouds (dome),
// cloud shadow map, lighting, and a sky radiance query by direction (sky + clouds + sun disc). Same model and constants
// as render_orrery_clouds.cpp (which predates this header and keeps its own copy for its FX test modes).
#pragma once
#include "../../../apps/engine/src/main/cpp/orrery/SolumOrreryClouds.h"
#include "../../../apps/engine/src/main/cpp/orrery/SolumOrrerySkyAtmosphere.h"
#include "../env_harness.h"
#include <cstdio>
#include <functional>
#include <map>
#include <memory>

namespace frames {
namespace cl = solum::orrery::clouds;
namespace osky = solum::orrery::sky;
using namespace solum::orrery::env;

inline float presetCloudType(const std::string& p) {
    static const std::map<std::string, float> t = {{"Clear_Skies", 0.5f}, {"Partly_Cloudy", 0.5f}, {"Cloudy", 0.42f}, {"Overcast", 0.12f},
        {"Foggy", 0.05f}, {"Rain_Light", 0.2f}, {"Rain", 0.15f}, {"Rain_Thunderstorm", 0.95f}, {"Snow_Light", 0.2f}, {"Snow", 0.1f},
        {"Snow_Blizzard", 0.1f}, {"Sand_Dust_Calm", 0.5f}, {"Sand_Dust_Storm", 0.3f}};
    auto it = t.find(p); return it == t.end() ? 0.5f : it->second;
}

inline cl::Volume loadOrMakeVolume(const std::string& path, const std::function<cl::Volume()>& make) {
    cl::Volume v;
    if (FILE* f = std::fopen(path.c_str(), "rb")) {
        int hdr[2];
        if (std::fread(hdr, sizeof hdr, 1, f) == 1) {
            v.n = hdr[0]; v.channels = hdr[1]; v.v.resize(size_t(v.n) * v.n * v.n * v.channels);
            if (std::fread(v.v.data(), sizeof(float), v.v.size(), f) == v.v.size()) { std::fclose(f); return v; }
        }
        std::fclose(f);
    }
    v = make();
    if (FILE* f = std::fopen(path.c_str(), "wb")) { int hdr[2] = {v.n, v.channels}; std::fwrite(hdr, sizeof hdr, 1, f); std::fwrite(v.v.data(), sizeof(float), v.v.size(), f); std::fclose(f); }
    return v;
}

struct FrameSky {
    std::unique_ptr<SolumEnvironmentController> c, clear;
    osky::Params ap;
    std::unique_ptr<osky::Atmosphere> atm;
    osky::Atmosphere::Light lights[2];
    cl::CloudConfig cfg;
    cl::CloudLighting L;
    cl::Volume shape, detail;
    cl::Map2D weather;
    cl::CloudTextures tx;
    cl::CloudDome dome;
    cl::CloudShadowMap shadow;
    float observerKm = 0.0017f, sunVisRad = 0.02f, deck = 0, deckK = 0;
    cl::V3 cloudMean{0, 0, 0};
    bool sunUp = false;

    void build(const SolumEnvironmentPackage& pkg, const std::string& preset, float hhmm, const std::string& cacheDir, float camKm,
               int domeW = 1024, int domeH = 320) {
        c = std::make_unique<SolumEnvironmentController>(pkg);
        c->setTimePaused(true); c->setTime(hhmm); c->selectWeather(preset, 0.0f);
        for (int i = 0; i < 300; ++i) c->update(1.0f / 30);   // 10 s: precipitation and surface wetness settle
        clear = std::make_unique<SolumEnvironmentController>(pkg);
        clear->getCelestialControls().weatherDrivesSky = true; clear->setCelestialOnlyMode(true);
        clear->setTimePaused(true); clear->setTime(hhmm); clear->selectWeather("Clear_Skies", 0.0f);
        for (int i = 0; i < 90; ++i) clear->update(1.0f / 30);
        // atmosphere coefficients from the preset's sky state in celestial-only mode (as the cloud tool)
        SolumEnvironmentController skyc(pkg);
        skyc.getCelestialControls().weatherDrivesSky = true; skyc.setCelestialOnlyMode(true);
        skyc.setTimePaused(true); skyc.setTime(hhmm); skyc.selectWeather(preset, 0.0f);
        for (int i = 0; i < 90; ++i) skyc.update(1.0f / 30);
        const SolumAnalyticSkyState& sky = skyc.getState().analyticSky;
        for (int i = 0; i < 3; ++i) {
            ap.rayleighScattering[i] = sky.udsAtmosphereRayleighCoefficients[size_t(i)];
            ap.mieScattering[i] = sky.udsAtmosphereMieCoefficients[size_t(i)];
            ap.absorption[i] = sky.udsAtmosphereAbsorptionColor[size_t(i)] * sky.udsAtmosphereAbsorptionIntensity;
        }
        ap.mieG = sky.udsCurrentMieAnisotropy;
        atm = std::make_unique<osky::Atmosphere>(ap);
        const auto& lit = clear->getState().lighting;
        const osky::V3 sunTo = osky::norm3({sky.sunDirection[0], sky.sunDirection[1], sky.sunDirection[2]});
        const osky::V3 moonTo = osky::norm3({sky.moonDirection[0], sky.moonDirection[1], sky.moonDirection[2]});
        lights[0] = {sunTo, osky::operator*(osky::V3{lit.sunColor[0], lit.sunColor[1], lit.sunColor[2]}, lit.sunLux)};
        lights[1] = {moonTo, osky::operator*(osky::V3{lit.moonColor[0], lit.moonColor[1], lit.moonColor[2]}, lit.moonLux)};
        sunVisRad = lit.sunRadiusRadians;
        observerKm = camKm;
        cfg.coverage = std::clamp(sky.udsCloudCoverage / 10.0f, 0.0f, 1.0f);
        cfg.type = presetCloudType(preset);
        if (cfg.type < 0.3f) cfg.topKm = 4.0f;
        const float midKm = 0.5f * (cfg.bottomKm + cfg.topKm);
        L.lightCount = 2;
        for (int l = 0; l < 2; ++l) {
            const osky::V3 T = atm->transmittanceToTop(ap.bottomKm + midKm, lights[l].direction[1]);
            const osky::V3 E = osky::operator*(lights[l].illuminance, T);
            L.lights[l].toLight = cl::V3(lights[l].direction[0], lights[l].direction[1], lights[l].direction[2]);
            L.lights[l].illuminance = lights[l].direction[1] > -0.1f ? cl::V3(E[0], E[1], E[2]) : cl::V3(0.0f);
        }
        {
            cl::V3 sum(0.0f); int n = 0;
            for (int e = 0; e < 4; ++e) for (int a = 0; a < 8; ++a) {
                const float el = (e + 0.5f) / 4 * 1.5707963f, az = a * 0.785398f;
                const auto R = atm->radiance(cfg.topKm, {std::sin(az) * std::cos(el), std::sin(el), std::cos(az) * std::cos(el)}, lights, 2, 16);
                sum += cl::V3(R[0], R[1], R[2]) * std::cos(el); ++n;
            }
            L.ambientTop = sum * (1.0f / n * 1.5707963f);
            cl::V3 Eg(0.0f);
            for (int l = 0; l < 2; ++l) Eg += L.lights[l].illuminance * std::max(0.0f, L.lights[l].toLight.y);
            L.ambientBottom = (Eg * (1.0f - 0.8f * cfg.coverage) * (1.0f / 3.14159265f) + L.ambientTop) * 0.3f;
        }
        shape = loadOrMakeVolume(cacheDir + "/orrery_noise_shape64.bin", [] { return cl::makeShapeVolume(64); });
        detail = loadOrMakeVolume(cacheDir + "/orrery_noise_detail32.bin", [] { return cl::makeDetailVolume(32); });
        weather = cl::makeWeatherMap(256);
        tx = {&shape, &detail, &weather};
        const cl::V3 origin(0.0f, cfg.planetRadiusKm + observerKm, 0.0f);
        dome.resize(domeW, domeH);
        dome.render(0, 1, [&](cl::V3 d, int x, int y) { return cl::traceClouds(cfg, tx, L, origin, d, cl::hashf(cl::hash3(x, y, 7, 0x51u))); });
        double opac = 0, wsum = 0, cmw = 0;
        for (int y = 0; y < domeH; ++y) for (int x = 0; x < domeW; ++x) {
            const cl::V3 d = dome.direction((x + 0.5f) / domeW, (y + 0.5f) / domeH); if (d.y < 0.02f) continue;
            const auto& t = dome.texel[size_t(y) * domeW + x];
            opac += 1.0 - t[3]; wsum += 1.0;
            if (t[3] < 0.95f) { cloudMean += cl::V3(t[0], t[1], t[2]) * (1.0f / std::max(0.05f, 1.0f - t[3])); cmw += 1; }
        }
        deck = float(opac / std::max(1.0, wsum)); deckK = deck * deck;
        if (cmw > 0) cloudMean = cloudMean * float(1.0 / cmw);
        sunUp = L.lights[0].toLight.y > -0.02f && (L.lights[0].illuminance.x + L.lights[0].illuminance.y) > 0.0f;
        if (sunUp) shadow.build(cfg, tx, L.lights[0].toLight, 0.0f, 0.0f, 60.0f, 256);
    }

    // open-sky radiance (atmosphere + sun disc) dimmed under the deck, without clouds
    cl::V3 skyOnly(cl::V3 d, int steps = 16) const {
        const cl::V3 dd = d.y < 0.005f ? cl::normalize(cl::V3(d.x, 0.005f, d.z)) : d;
        const auto R = atm->radiance(observerKm, {dd.x, dd.y, dd.z}, lights, 2, steps);
        cl::V3 s(R[0], R[1], R[2]);
        const float cosD = cl::dot(dd, L.lights[0].toLight);
        if (cosD > std::cos(sunVisRad)) {
            const osky::V3 T = atm->transmittanceToTop(ap.bottomKm + observerKm, lights[0].direction[1]);
            const float omega = 6.2831853f * (1.0f - std::cos(sunVisRad));
            s += cl::V3(lights[0].illuminance[0] * T[0], lights[0].illuminance[1] * T[1], lights[0].illuminance[2] * T[2]) * (1.0f / omega);
        }
        return s * (1.0f - deckK) + cloudMean * deckK * 0.85f;
    }
    // sky + clouds as seen in direction d from the observer
    cl::V3 radiance(cl::V3 d, int steps = 16) const {
        const cl::V3 s = skyOnly(d, steps);
        const cl::V3 dd = d.y < dome.minSin ? cl::normalize(cl::V3(d.x, dome.minSin + 0.001f, d.z)) : d;
        const auto c = dome.sample(dd);
        cl::V3 Lc(c[0], c[1], c[2]);
        if (c[4] > 0) {
            const osky::Medium md = osky::medium(ap, 0.5f * (cfg.bottomKm + cfg.topKm) * 0.5f);
            const cl::V3 Ta(std::exp(-md.ext[0] * c[4]), std::exp(-md.ext[1] * c[4]), std::exp(-md.ext[2] * c[4]));
            Lc = Lc * Ta + s * (1.0f - c[3]) * (cl::V3(1.0f) - Ta);
        }
        return s * c[3] + Lc;
    }
    // sun illuminance at the ground (after atmosphere), without cloud shadow
    cl::V3 sunAtGround() const {
        if (!sunUp) return cl::V3(0.0f);
        const osky::V3 T = atm->transmittanceToTop(ap.bottomKm + 0.0005f, lights[0].direction[1]);
        return cl::V3(lights[0].illuminance[0] * T[0], lights[0].illuminance[1] * T[1], lights[0].illuminance[2] * T[2]);
    }
};

}  // namespace frames
