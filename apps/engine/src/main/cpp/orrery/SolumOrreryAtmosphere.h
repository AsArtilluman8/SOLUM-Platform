#pragma once
// Orrery atmosphere: transmittance of DIRECT sun/moon light through the atmosphere, per RGB.
//
// Why: UDS (sky-atmosphere mode) keeps the directional light at full, white intensity until the sun is 6.5° below
// the horizon, because in Unreal the SkyAtmosphere component itself attenuates and reddens that light and the
// planet shadows it. Filament has no such step, so P63 lit scenes with white 5-lux light at sunset (measured by
// tools/orrery/study_environment.py). Orrery applies the missing physics explicitly.
//
// Model = the one SOLUM already uses for its aerial LUT (SolumUdsAerialTransmittanceLut): planet radius 6371 km,
// Rayleigh density exp(-h/8 km), Mie exp(-h/1.2 km), ozone-like absorption tent centred at 25 km, half-width 15 km;
// coefficients per km come from the current UDS atmosphere values (rayleighScatteringCoefficients, Mie,
// currentAbsorptionColor x currentAbsorptionIntensity). Added here: exact ray/planet intersection (the ground
// blocks the ray) and averaging over the sun disc so sunset fades over the disc's angular size instead of popping.
#include <algorithm>
#include <array>
#include <cmath>

#pragma STDC FP_CONTRACT OFF  // deterministic across devices/build flags
namespace solum::orrery {

struct AtmosphereCoefficients {
    std::array<double, 3> rayleighPerKm{0.0067450795, 0.016313719, 0.04};       // UDS noon values (study)
    std::array<double, 3> miePerKm{0.011225954, 0.012316228, 0.0139959995};
    std::array<double, 3> absorptionColor{0.8972378, 1.0, 0.09530699};
    double absorptionIntensity = 0.002;
};
constexpr double kPlanetRadiusKm = 6371.0, kAtmosphereTopKm = 100.0;
constexpr double kRayleighScaleKm = 8.0, kMieScaleKm = 1.2, kAbsorptionCentreKm = 25.0, kAbsorptionHalfWidthKm = 15.0;

struct Columns { double rayleigh = 0, mie = 0, absorption = 0; bool hitsGround = false; };

// Optical columns (km of "sea-level-equivalent" air) along a ray from altitude `altitudeKm` with elevation
// sin `sinElevation` (Y up), until the atmosphere top or the ground. Gauss-Legendre per segment, split near the
// observer where density changes fastest.
inline Columns opticalColumns(double altitudeKm, double sinElevation, int segments = 48) {
    Columns c;
    const double r0 = kPlanetRadiusKm + std::max(0.0, altitudeKm);
    const double mu = std::clamp(sinElevation, -1.0, 1.0);
    // ground hit: r(t)^2 = r0^2 + 2 r0 mu t + t^2 = R^2 has a positive root
    const double R = kPlanetRadiusKm, Rt = kPlanetRadiusKm + kAtmosphereTopKm;
    const double b = r0 * mu, disc = b * b - (r0 * r0 - R * R);
    if (mu < 0 && disc >= 0 && (-b - std::sqrt(disc)) > 0) { c.hitsGround = true; return c; }
    const double tTop = -b + std::sqrt(std::max(0.0, b * b - (r0 * r0 - Rt * Rt)));
    // non-uniform segmentation: t = tTop * u^2 puts samples near the observer
    static const double gx[4] = {-0.8611363115940526, -0.3399810435848563, 0.3399810435848563, 0.8611363115940526};
    static const double gw[4] = {0.3478548451374538, 0.6521451548625461, 0.6521451548625461, 0.3478548451374538};
    for (int s = 0; s < segments; ++s) {
        const double u0 = double(s) / segments, u1 = double(s + 1) / segments;
        for (int k = 0; k < 4; ++k) {
            const double u = 0.5 * (u0 + u1) + 0.5 * (u1 - u0) * gx[k];
            const double t = tTop * u * u, dt = tTop * 2.0 * u * 0.5 * (u1 - u0) * gw[k];
            const double r = std::sqrt(r0 * r0 + 2.0 * r0 * mu * t + t * t), h = std::max(0.0, r - R);
            c.rayleigh += std::exp(-h / kRayleighScaleKm) * dt;
            c.mie += std::exp(-h / kMieScaleKm) * dt;
            c.absorption += std::max(0.0, 1.0 - std::abs(h - kAbsorptionCentreKm) / kAbsorptionHalfWidthKm) * dt;
        }
    }
    return c;
}

inline std::array<double, 3> transmittance(const Columns& c, const AtmosphereCoefficients& a) {
    if (c.hitsGround) return {0, 0, 0};
    std::array<double, 3> t{};
    for (int i = 0; i < 3; ++i)
        t[i] = std::exp(-(std::max(0.0, a.rayleighPerKm[i]) * c.rayleigh + std::max(0.0, a.miePerKm[i]) * c.mie +
                          std::max(0.0, a.absorptionColor[i]) * std::max(0.0, a.absorptionIntensity) * c.absorption));
    return t;
}

// Direct light transmittance for a disc of angular radius `discRadiusRad` whose centre has elevation sin
// `sinElevation`: area-weighted average over horizontal strips of the disc (the planet cuts the disc from below).
inline std::array<double, 3> discTransmittance(double altitudeKm, double sinElevation, double discRadiusRad,
                                               const AtmosphereCoefficients& a, int strips = 9) {
    const double e0 = std::asin(std::clamp(sinElevation, -1.0, 1.0));
    std::array<double, 3> sum{};
    double wsum = 0;
    for (int k = 0; k < strips; ++k) {
        const double v = -1.0 + (2.0 * k + 1.0) / strips;          // strip centre in disc units
        const double w = std::sqrt(std::max(0.0, 1.0 - v * v));   // chord length = strip area weight
        const auto t = transmittance(opticalColumns(altitudeKm, std::sin(e0 + v * discRadiusRad)), a);
        for (int i = 0; i < 3; ++i) sum[i] += w * t[i];
        wsum += w;
    }
    for (auto& x : sum) x /= wsum;
    return sum;
}

}  // namespace solum::orrery
#pragma STDC FP_CONTRACT DEFAULT
