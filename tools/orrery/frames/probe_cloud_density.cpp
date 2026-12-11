// Probes the P63 cloud density function (udsCloudDensityInvariant from p63_10_cloud_volume_trace.mat) per preset:
// fraction of non-zero samples and mean extinction by normalised height, plus the profile texture terms.
#include "frame_common.h"
#include "cloud_density_shader.h"
#include "sky_uniforms.h"
using namespace solum::orrery::env;
int main(int argc, char** argv) {
    const SolumEnvironmentPackage pkg = solum::orrery::harness::loadPackage(argv[1]);
    const std::string d = std::string(argv[2]) + "/private_premium/p63_3/sky/";
    auto profile = frames::loadPng(d + "cloud_profile.png", false, false), turbulence = frames::loadPng(d + "cloud_turbulence_2d.png", false, true);
    auto formation = frames::loadNpyVolume(d + "cloud_formation_volume.npy", {0, 1, 2});
    auto erosion = frames::loadNpyVolume(d + "cloud_erosion_volume_32.npy", {0, 1, 2, 3});
    for (int a = 3; a < argc; ++a) {
        SolumEnvironmentController c(pkg); c.getCelestialControls().weatherDrivesSky = true; c.setCelestialOnlyMode(true);
        c.setTimePaused(true); c.setTime(1200); c.selectWeather(argv[a], 0); for (int i = 0; i < 90; ++i) c.update(1.f / 30);
        SolumAnalyticSkyState& sky = c.getState().analyticSky;
        SkyUniformsPort port; glsl::CloudDensityShader s; port.cloudDensityInstance = &s; port.applyUniforms(s, sky);
        s.setParameter("cloud0", sky.cloudCoverage, sky.cloudDensity, sky.cloudSoftness, 1.0f);
        s.setTexture("cloudFormationVolume", formation.get()); s.setTexture("cloudErosionVolume", erosion.get());
        s.setTexture("cloudProfile", profile.get()); s.setTexture("cloudTurbulence", turbulence.get());
        glsl::mat4 proj; proj[1][1] = 1.0f / std::tan(0.5f * 0.7f); s.clipFromView = proj;
        auto ctx = s.makeCloudDensityInvariant(1.0f, s.materialParams.cloud2.w);
        std::printf("%s: coverage03=%.3f layer1Density=%.3f threshold=%.3f thicknessKm=%.3f baseKm=%.3f extScale=%.3f\n", argv[a], ctx.coverage03, ctx.layer1Density,
                    std::pow(1.0f - ctx.layer1Density / 6.5f, 3.0f) - 0.25f, s.materialParams.cloud1.y, s.materialParams.cloud1.x, ctx.layer1ExtinctionScale);
        for (int hb = 0; hb < 10; ++hb) {
            const float nh = (hb + 0.5f) / 10.0f; int nz = 0, n = 0; double sum = 0;
            for (int i = 0; i < 40; ++i) for (int j = 0; j < 40; ++j) {
                const glsl::vec3 p(i * 0.6f - 12.0f, nh * s.materialParams.cloud1.y, j * 0.6f - 12.0f);
                float fl = 0; const float e = s.udsCloudDensityInvariant(p, nh, s.materialParams.cloud1.y, 1.0f, 0.0f, s.materialParams.cloud2.w, 5.0f, 0.1f, ctx, fl);
                nz += e > 0; sum += e; ++n;
            }
            const glsl::vec3 pr = profile->sample(glsl::vec2(std::clamp(ctx.layer1Density / 3.0f, 0.f, 1.f), 1.0f - nh)).xyz();
            std::printf("  h=%.2f nonzero=%5.1f%% meanExt=%.4f  profile(r,g,b)=(%.3f %.3f %.3f)\n", nh, 100.0 * nz / n, sum / n, pr.x, pr.y, pr.z);
        }
    }
}
