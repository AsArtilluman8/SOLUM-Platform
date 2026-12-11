// Checks of Orrery direct-light transmittance: analytic zenith columns, physical monotonicity and colour,
// ground occlusion, smooth sunset (no pop), cost.
#include "../../apps/engine/src/main/cpp/orrery/SolumOrreryAtmosphere.h"
#include <chrono>
#include <cstdio>
using namespace solum::orrery;
int fails = 0;
void need(bool ok, const char* what) { std::printf("%s %s\n", ok ? "PASS" : "FAIL", what); fails += !ok; }
int main() {
    // zenith columns: integral of exp(-h/H) from 0 to top = H (1 - exp(-top/H)); tent area = halfWidth
    const auto z = opticalColumns(0.0, 1.0);
    std::printf("zenith columns: rayleigh %.6f (8) mie %.6f (1.2) absorption %.6f (15)\n", z.rayleigh, z.mie, z.absorption);
    need(std::abs(z.rayleigh - 8.0 * (1 - std::exp(-100.0 / 8))) < 1e-4 && std::abs(z.mie - 1.2) < 1e-4 && std::abs(z.absorption - 15.0) < 0.01,
         "zenith columns match the analytic integrals");
    // horizon air mass vs zenith: Chapman asymptote sqrt(pi R / (2H)) = sqrt(pi*6371/16) ≈ 35.37 for H = 8 km
    const auto h = opticalColumns(0.0, 0.0);
    std::printf("horizon/zenith rayleigh air mass: %.2f (Chapman approx 35.37)\n", h.rayleigh / z.rayleigh);
    need(std::abs(h.rayleigh / z.rayleigh - std::sqrt(3.14159265358979 * 6371.0 / 16.0)) < 0.1, "horizon air mass matches the Chapman function");
    const AtmosphereCoefficients a;
    const double sunRadius = 0.5 * 0.53 * 3.14159265358979 / 180;
    double prevG = 1e9; bool mono = true, redder = true; double maxStep = 0;
    std::array<double, 3> prev{};
    for (double e = 90; e >= -3; e -= 0.05) {
        const auto t = discTransmittance(0.002, std::sin(e * 3.14159265358979 / 180), sunRadius, a);
        if (t[1] > prevG + 1e-12) mono = false;
        if (e < 20 && e > 0.5 && !(t[0] >= t[1] && t[1] >= t[2])) redder = false;
        if (e < 89.9) for (int i = 0; i < 3; ++i) maxStep = std::max(maxStep, std::abs(t[i] - prev[i]));
        prevG = t[1]; prev = t;
    }
    need(mono, "transmittance never increases as the sun goes down");
    need(redder, "low sun light is warm: R >= G >= B below 20 degrees");
    need(maxStep < 0.03, "no pop: max change per 0.05 degree < 0.03");
    std::printf("  max change per 0.05 deg: %.4f\n", maxStep);
    for (double e : {60.0, 30.0, 10.0, 5.0, 2.0, 0.5, 0.0, -0.2, -0.3, -1.0, -5.0}) {
        const auto t = discTransmittance(0.002, std::sin(e * 3.14159265358979 / 180), sunRadius, a);
        std::printf("  sun %6.2f deg: T = %.4f %.4f %.4f\n", e, t[0], t[1], t[2]);
    }
    const auto below = discTransmittance(0.002, std::sin(-0.3 * 3.14159265358979 / 180), sunRadius, a);
    need(below[0] == 0 && below[1] == 0 && below[2] == 0, "sun fully below the horizon gives no direct light");
    const auto noon = discTransmittance(0.002, std::sin(60 * 3.14159265358979 / 180), sunRadius, a);
    need(noon[2] > 0.5 && noon[0] > noon[2], "high sun: mostly transmitted, slightly yellow");
    // from a 3 km mountain the sun sets later (horizon dip ≈ 1.76°)
    const auto mtn = discTransmittance(3.0, std::sin(-1.0 * 3.14159265358979 / 180), sunRadius, a);
    need(mtn[0] > 0, "from 3 km altitude the sun is still visible at -1 degree (horizon dip)");
    const auto t0 = std::chrono::steady_clock::now();
    volatile double sink = 0;
    for (int i = 0; i < 1000; ++i) sink += discTransmittance(0.002, std::sin((i % 90) * 0.0174533), sunRadius, a)[0];
    const double us = std::chrono::duration<double, std::micro>(std::chrono::steady_clock::now() - t0).count() / 1000;
    std::printf("cost: %.1f us per evaluation (once per frame for sun, once for moon)\n", us);
    need(us < 500, "cheap enough to run every frame on the CPU");
    std::printf("%s (%d failures)\n", fails ? "FAIL" : "PASS", fails);
    return fails ? 1 : 0;
}
