// Parity of advanceClouds against the Java oracle (ParityCloudMovement): defaults + 300 runs x 200 frames.
#include "../../apps/engine/src/main/cpp/orrery/SolumOrreryCloudMovement.h"
#include <cstdio>
#include <cstdlib>
#include <fstream>
#include <sstream>
using namespace solum::orrery::uds;
static float hx(const std::string& s) { return s == "NaN" ? NAN : std::strtof(s.c_str(), nullptr); }
int main(int, char** argv) {
    std::ifstream f(argv[1]); std::string line; int fails = 0, runs = 0; long exact = 0, values = 0;
    while (std::getline(f, line)) {
        std::istringstream s(line); std::string tag; s >> tag;
        if (tag == "DEFAULTS") {
            std::string v[11]; for (auto& x : v) s >> x;
            CloudMovementState d;
            const bool ok = (v[0] == "true") == d.exactCloudValues && hx(v[1]) == d.noiseVerticalMovement && hx(v[2]) == d.directionDegrees &&
                hx(v[3]) == d.cloudSpeed && hx(v[4]) == d.udwWindValue && hx(v[5]) == d.formationTextureScale && hx(v[6]) == d.volumetricCloudsScale &&
                (v[7] == "true") == d.moveWithTimeOfDay && (v[8] == "true") == d.timePaused && hx(v[9]) == d.timeSpeed && hx(v[10]) == d.timeOfDayMovementMultiplier;
            std::printf("%s defaults match SolumCelestialControlState\n", ok ? "PASS" : "FAIL"); fails += !ok; continue;
        }
        std::string v[11]; for (auto& x : v) s >> x;
        CloudMovementState c;
        c.exactCloudValues = hx(v[0]) != 0; c.noiseVerticalMovement = hx(v[1]); c.directionDegrees = hx(v[2]); c.cloudSpeed = hx(v[3]);
        c.udwWindValue = hx(v[4]); c.formationTextureScale = hx(v[5]); c.volumetricCloudsScale = hx(v[6]); c.moveWithTimeOfDay = hx(v[7]) != 0;
        c.timePaused = hx(v[8]) != 0; c.timeSpeed = hx(v[9]); c.timeOfDayMovementMultiplier = hx(v[10]);
        int moved = 0;
        for (int fr = 0; fr < 200; ++fr) {
            const float dt = fr % 37 == 0 ? (fr % 74 == 0 ? NAN : -0.01f) : float(1.0 / 30 + (fr % 5) * 0.002);
            moved += advanceClouds(c, dt);
        }
        std::string bar; int wantMoved; std::string w[4]; s >> bar >> wantMoved >> w[0] >> w[1] >> w[2] >> w[3];
        const float got[4] = {c.positionXCm, c.positionYCm, c.positionZCm, c.cloudsBTime};
        bool ok = moved == wantMoved;
        for (int k = 0; k < 4; ++k) {
            const float e = hx(w[k]); ++values; exact += got[k] == e;
            ok = ok && std::abs(got[k] - e) <= 1e-5f * std::max(1.0f, std::abs(e));
        }
        ++runs; if (!ok && fails++ < 5) std::printf("  MISMATCH run %d\n", runs);
    }
    std::printf("%s cloud movement: %d runs x 200 frames, bit-exact %.2f%%\n", fails ? "FAIL" : "PASS", runs, 100.0 * exact / std::max(1L, values));
    return fails ? 1 : 0;
}
