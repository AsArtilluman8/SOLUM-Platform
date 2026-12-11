// stdin: "x sinElevation rR rG rB mR mG mB aR aG aB aI" per line -> stdout: "x tR tG tB" (Orrery disc transmittance,
// observer at 2 m, sun disc radius 0.265 deg). Used by study_environment.py for the before/after comparison.
#include "../../apps/engine/src/main/cpp/orrery/SolumOrreryAtmosphere.h"
#include <cstdio>
int main() {
    double x, s; solum::orrery::AtmosphereCoefficients a;
    while (std::scanf("%lf %lf %lf %lf %lf %lf %lf %lf %lf %lf %lf %lf", &x, &s, &a.rayleighPerKm[0], &a.rayleighPerKm[1], &a.rayleighPerKm[2],
                      &a.miePerKm[0], &a.miePerKm[1], &a.miePerKm[2], &a.absorptionColor[0], &a.absorptionColor[1], &a.absorptionColor[2],
                      &a.absorptionIntensity) == 12) {
        const auto t = solum::orrery::discTransmittance(0.002, s, 0.265 * 3.14159265358979 / 180, a);
        std::printf("%g %.9g %.9g %.9g\n", x, t[0], t[1], t[2]);
    }
}
