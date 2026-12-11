#pragma once
#include "SolumOrreryClouds.h"
#include "SolumOrrerySkyAtmosphere.h"

namespace solum::orrery::mobile {
inline constexpr int width = 256, height = 96, inputCount = 28;
inline constexpr size_t texels = size_t(width) * height;

// Immutable resources from the Orrery authoring model. Never generated on the render thread.
inline bool render(const float* in, float* rgba, float* depth) {
    using namespace clouds;
    for (int i = 0; i < inputCount; ++i) if (!std::isfinite(in[i])) return false;
    static const Volume shape = makeShapeVolume(64), detail = makeDetailVolume(32);
    static const Map2D weather = makeWeatherMap(256);
    const CloudTextures tx{&shape, &detail, &weather};
    CloudConfig cfg;
    cfg.coverage = std::clamp(in[0], 0.f, 1.f);
    cfg.densityScale = std::clamp(in[1], 0.f, 3.f);
    cfg.type = std::clamp(in[2], 0.f, 1.f);
    if (cfg.type < .3f) cfg.topKm = 4;
    cfg.time = std::max(0.f, in[3]);
    cfg.maxSteps = 40;
    cfg.lightSamples = 3;
    sky::Params params;
    for (int i = 0; i < 3; ++i) {
        params.rayleighScattering[i] = std::clamp(in[18+i], 0.f, 2.f);
        params.mieScattering[i] = std::clamp(in[21+i], 0.f, 2.f);
        params.absorption[i] = std::clamp(in[24+i], 0.f, 2.f);
    }
    params.mieG = std::clamp(in[27], -.99f, .99f);
    const sky::Atmosphere atmosphere(params);
    CloudLighting lighting;
    lighting.lightCount = 2;
    sky::Atmosphere::Light source[2];
    for (int k = 0; k < 2; ++k) {
        const float* p = in + 4 + 7*k;
        const V3 d(p[0],p[1],p[2]);
        if (length(d) < .01f) return false;
        const V3 dir = normalize(d);
        source[k].direction = {dir.x,dir.y,dir.z};
        for (int i = 0; i < 3; ++i)
            source[k].illuminance[i] = std::clamp(p[3+i], 0.f, 10.f) * std::clamp(p[6], 0.f, 100000.f);
        const auto transmittance = atmosphere.transmittanceToTop(
            params.bottomKm + .5f*(cfg.bottomKm + cfg.topKm), dir.y);
        lighting.lights[k] = {dir,
            V3(source[k].illuminance[0]*transmittance[0],
               source[k].illuminance[1]*transmittance[1],
               source[k].illuminance[2]*transmittance[2])};
    }
    V3 skySum(0.f), bounce(0.f);
    for (int e = 0; e < 4; ++e) for (int a = 0; a < 8; ++a) {
        const float el = (e + .5f) * .39269908f, az = a * .78539816f;
        const float ce = std::cos(el);
        const auto r = atmosphere.radiance(cfg.topKm,
            {std::sin(az)*ce,std::sin(el),std::cos(az)*ce},source,2,16);
        skySum += V3(r[0],r[1],r[2])*ce;
    }
    lighting.ambientTop = skySum * (.5f*3.14159265f/32.f);
    for (const auto& light : lighting.lights)
        bounce += light.illuminance * std::max(0.f, light.toLight.y);
    lighting.ambientBottom = (bounce*((1.f-.8f*cfg.coverage)/3.14159265f) + lighting.ambientTop)*.3f;
    const CloudDome projection;
    const V3 origin(0.f, cfg.planetRadiusKm + .001f, 0.f);
    for (int y = 0; y < height; ++y) for (int x = 0; x < width; ++x) {
        const V3 dir = projection.direction((x+.5f)/width,(y+.5f)/height);
        CloudResult cloud;
        if (cfg.coverage > .001f && cfg.densityScale > .001f)
            cloud = traceClouds(cfg,tx,lighting,origin,dir,hashf(hash3(x,y,7,0x51u)));
        const size_t j = size_t(y)*width+x;
        rgba[4*j] = std::clamp(cloud.radiance.x,0.f,65000.f);
        rgba[4*j+1] = std::clamp(cloud.radiance.y,0.f,65000.f);
        rgba[4*j+2] = std::clamp(cloud.radiance.z,0.f,65000.f);
        rgba[4*j+3] = 1.f - std::clamp(cloud.transmittance,0.f,1.f);
        depth[j] = std::max(0.f,cloud.depthKm);
        for (int c = 0; c < 4; ++c) if (!std::isfinite(rgba[4*j+c])) return false;
        if (!std::isfinite(depth[j])) return false;
    }
    return true;
}
}
