// Checks for SolumOrrerySkyAtmosphere.h (physical invariants, not visual taste).
#include "../../apps/engine/src/main/cpp/orrery/SolumOrrerySkyAtmosphere.h"
#include <cstdio>
using namespace solum::orrery::sky;
static int fails = 0;
static void check(bool ok, const char* what, double a = 0, double b = 0) { std::printf("%s %s (%.6g, %.6g)\n", ok ? "PASS" : "FAIL", what, a, b); fails += !ok; }
static float lum(V3 c) { return 0.2126f * c[0] + 0.7152f * c[1] + 0.0722f * c[2]; }
int main() {
    Params p;   // UDS Clear_Skies noon coefficients (from the parity-verified controller)
    p.rayleighScattering = {0.00674508f, 0.0163137f, 0.04f}; p.mieScattering = {0.011226f, 0.0123162f, 0.013996f};
    p.absorption = {0.897238f * 0.002f, 1.0f * 0.002f, 0.095307f * 0.002f}; p.mieG = 0.75f;
    Atmosphere a(p);
    const float r0 = p.bottomKm + 0.0016f;
    // 1. zenith transmittance equals the analytic column: exp(-(bR*8 + (bM+abs)*1.2 + bO*15)) (thin-shell limit)
    for (int c = 0; c < 3; ++c) {
        const double ana = std::exp(-(p.rayleighScattering[c] * 8.0 * (1 - std::exp(-100.0 / 8)) + (p.mieScattering[c] + p.mieAbsorption[c]) * 1.2 + p.absorption[c] * 15.0));
        check(std::fabs(a.transmittanceToTop(r0, 1.0f)[c] - ana) < 2e-3, "zenith transmittance = analytic column", a.transmittanceToTop(r0, 1.0f)[c], ana);
    }
    // 2. the ground blocks: below-horizon transmittance is zero
    check(lum(a.transmittanceToTop(r0, -0.05f)) == 0.0f, "planet shadows rays below the horizon");
    // 3. zenith radiance rises monotonically with sun elevation (no pinning)
    float prev = -1; bool mono = true;
    for (int e = -10; e <= 90; e += 5) {
        const float s = std::sin(e * 3.14159265f / 180); Atmosphere::Light l{{std::sqrt(1 - s * s), s, 0}, {1, 1, 1}};
        const float z = lum(a.radiance(0.0016f, {0, 1, 0}, &l, 1));
        if (z < prev) mono = false; prev = z;
    }
    check(mono, "zenith luminance monotone in sun elevation -10..90 deg");
    // 4. twilight is lit by the sky, not by the direct sun: sun at -4 deg still gives zenith > 0, sun at -20 deg ~ 0
    auto zen = [&](float deg) { const float s = std::sin(deg * 3.14159265f / 180); Atmosphere::Light l{{std::sqrt(1 - s * s), s, 0}, {1, 1, 1}}; return lum(a.radiance(0.0016f, {0, 1, 0}, &l, 1)); };
    check(zen(-4) > 0 && zen(-4) > 50 * zen(-20), "civil twilight zenith lit, astronomical night dark", zen(-4), zen(-20));
    check(zen(60) / zen(-4) > 50, "noon zenith >> civil twilight zenith", zen(60), zen(-4));
    // 5. sunset reddening of the direct beam and blue zenith at noon
    const V3 tH = a.transmittanceToTop(r0, 0.01f);
    check(tH[0] / tH[2] > 3, "horizon sun is red (T_R/T_B)", tH[0] / tH[2]);
    { const float s = std::sin(60 * 3.14159265f / 180); Atmosphere::Light l{{std::sqrt(1 - s * s), s, 0}, {1, 1, 1}};
      const V3 z = a.radiance(0.0016f, {0, 1, 0}, &l, 1); check(z[2] > z[1] && z[1] > z[0], "noon zenith is blue (B>G>R)", z[2], z[0]); }
    // 6. multiple scattering adds light but less than single scattering at noon
    { Params q = p; q.multiScattering = 0; Atmosphere b(q); const float s = 0.866f; Atmosphere::Light l{{0.5f, s, 0}, {1, 1, 1}};
      const float with = lum(a.radiance(0.0016f, {0, 1, 0}, &l, 1)), without = lum(b.radiance(0.0016f, {0, 1, 0}, &l, 1));
      check(with > without && with < 2 * without, "multiple scattering: adds < 100% at noon", with, without); }
    std::printf("%s (%d failures)\n", fails ? "FAILED" : "ALL PASS", fails);
    return fails ? 1 : 0;
}
