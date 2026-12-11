// Fluxter liquid profiles: one liquids system, many liquids. A profile is physical data (density, viscosity, surface
// tension, freezing point) plus optics (absorption/scattering per RGB, opacity) and behaviour flags. Everything else
// (waves, foam, ripples, buoyancy, sinking speed, drying) is DERIVED from these numbers by the same code, so water,
// sea water, blood, wine, oil, honey, swamp mud and lava differ because their physics differs, not by separate systems.
//
// Physics contract: solum::matter (SolumMatterFluid.h) stays the owner of buoyancy for Jolt bodies. This header adds
// the profile data and analytic helpers the renderer and gameplay share (draft, heave period, terminal sink speed,
// viscous wave damping), consistent with matter::buoyancy_factor.
//
// Values: "src" = textbook value at ~20 C (CRC Handbook / standard tables); "lab" = labelled design value (varies a
// lot in nature or no single reference value; replace with a measured one when available).
#pragma once
#include <algorithm>
#include <cmath>
#include <string>

namespace solum::matter::fluxter {

struct LiquidProfile {
    const char* name;
    float density;            // kg/m^3
    float viscosity;          // dynamic, Pa s
    float surfaceTension;     // N/m
    float freezeC;            // freezing point (C); NaN-like large value = does not freeze in game range
    float absorption[3];      // 1/m (RGB ~650/550/450 nm)
    float scattering[3];      // 1/m
    float foaminess;          // 0..1 how readily breaking/agitation makes persistent foam (lab)
    float emissiveK;          // > 0: glowing liquid at this temperature (K), e.g. lava
    bool  stains;             // leaves a coloured wet mark when it dries (wine, blood, mud)
};

// RGB absorption of pure water: Pope & Fry 1997 (src). Other optics are lab unless noted.
inline const LiquidProfile kLiquids[] = {
    //  name           rho     mu        sigma    freeze   absorption RGB              scattering RGB          foam  emit  stain
    {"fresh_water",   998.f,  1.0e-3f,  0.0728f,  0.0f,  {0.34f, 0.0565f, 0.0092f}, {0.002f, 0.003f, 0.005f}, 0.3f, 0.f, false},   // src
    {"lake_water",    998.f,  1.0e-3f,  0.0728f,  0.0f,  {0.39f, 0.10f, 0.07f},     {0.03f, 0.04f, 0.04f},    0.4f, 0.f, false},   // particles: lab
    {"sea_water",     1025.f, 1.08e-3f, 0.0735f, -1.9f,  {0.36f, 0.07f, 0.02f},     {0.01f, 0.02f, 0.03f},    0.8f, 0.f, false},   // rho, mu, freeze: src
    {"river_water",   999.f,  1.0e-3f,  0.0728f,  0.0f,  {0.49f, 0.18f, 0.17f},     {0.10f, 0.12f, 0.11f},    0.6f, 0.f, false},   // sediment: lab
    {"swamp_water",   1010.f, 1.2e-3f,  0.065f,   0.0f,  {1.6f, 1.9f, 3.2f},        {0.4f, 0.5f, 0.4f},       0.2f, 0.f, true},    // tannins/peat: lab
    {"mud",           1450.f, 30.0f,    0.07f,    0.0f,  {60.f, 70.f, 80.f},        {40.f, 40.f, 40.f},       0.0f, 0.f, true},    // lab (Bingham fluid in reality)
    {"blood",         1060.f, 3.5e-3f,  0.058f,  -0.5f,  {50.f, 2000.f, 1500.f},    {200.f, 200.f, 200.f},    0.1f, 0.f, true},    // rho, mu (high shear), sigma: src; optics lab
    {"red_wine",      990.f,  1.5e-3f,  0.047f,  -5.0f,  {2.0f, 60.f, 40.f},        {0.05f, 0.05f, 0.05f},    0.2f, 0.f, true},    // rho, sigma ~src; mu, optics lab
    {"milk",          1030.f, 2.0e-3f,  0.045f,  -0.5f,  {0.5f, 0.6f, 0.9f},        {300.f, 320.f, 340.f},    0.5f, 0.f, true},    // rho, mu: src; optics lab
    {"olive_oil",     911.f,  0.081f,   0.032f,  -6.0f,  {0.6f, 0.4f, 3.0f},        {0.01f, 0.01f, 0.01f},    0.0f, 0.f, true},    // rho, mu, sigma: src; optics lab
    {"honey",         1420.f, 8.0f,     0.05f,  -40.0f,  {1.0f, 6.0f, 25.f},        {0.5f, 0.5f, 0.5f},       0.0f, 0.f, true},    // rho src; mu varies 2-10 Pa s: lab
    {"lava_basalt",   2600.f, 300.f,    0.35f,  1000.f,  {1e3f, 1e3f, 1e3f},        {0.f, 0.f, 0.f},          0.0f, 1400.f, false},// rho src; mu 1e2-1e3: lab
};

inline const LiquidProfile* findLiquid(const std::string& name) {
    for (const auto& l : kLiquids) if (name == l.name) return &l;
    return nullptr;
}

constexpr float kG = 9.81f;

// Diffuse reflectance of an optically thick isotropic scattering layer with single-scattering albedo w (Hapke):
// (1 - sqrt(1 - w)) / (1 + sqrt(1 - w)). Covers clear water (w small -> faint) to milk/blood/mud (bright or deep red).
inline float thickLayerReflectance(float absorption, float scattering) {
    const float w = scattering / std::max(1e-6f, absorption + scattering), g = std::sqrt(std::max(0.0f, 1 - w));
    return (1 - g) / (1 + g);
}

// Floating box (wall-sided): equilibrium draft and heave natural period (added mass neglected; lab-accurate within ~20%)
inline float floatDraftM(float bodyDensity, float heightM, const LiquidProfile& l) {
    return std::min(heightM, heightM * bodyDensity / l.density);   // == height -> it sinks
}
inline bool floats(float bodyDensity, const LiquidProfile& l) { return bodyDensity < l.density; }
inline float heavePeriodS(float draftM) { return 6.2831853f * std::sqrt(std::max(1e-4f, draftM) / kG); }

// Terminal sinking speed of a sphere (diameter d) in the liquid: solves (rho_b - rho_l) V g = 3 pi mu d v + 0.5 rho_l Cd A v^2
// with Cd = 0.47 (sphere, src). Stokes term dominates in honey/mud, quadratic drag in water.
inline float terminalSinkSpeed(float bodyDensity, float diameterM, const LiquidProfile& l) {
    const float dRho = bodyDensity - l.density;
    if (dRho <= 0) return 0;
    const float V = 3.14159265f / 6 * diameterM * diameterM * diameterM, A = 3.14159265f / 4 * diameterM * diameterM;
    const float a = 0.5f * l.density * 0.47f * A, b = 3 * 3.14159265f * l.viscosity * diameterM, c = -dRho * V * kG;
    return (-b + std::sqrt(b * b - 4 * a * c)) / (2 * a);
}

// Viscous damping rate of a surface wave of wavenumber k (Lamb: gamma = 2 nu k^2). A wave component whose amplitude
// would decay within ~one period is not sustained: honey and oil lose their ripples, water keeps them.
inline float waveDampingRate(float k, const LiquidProfile& l) { return 2.0f * (l.viscosity / l.density) * k * k; }
inline float waveSurvival(float k, float omega, const LiquidProfile& l) {
    const float periods = omega / (6.2831853f * std::max(1e-6f, waveDampingRate(k, l)));   // periods per e-fold
    return std::clamp(periods / 3.0f, 0.0f, 1.0f);
}
// gravity-capillary dispersion: w^2 = g k + sigma/rho k^3 (src). Short ripples on water run faster than gravity alone.
inline float dispersionOmega(float k, const LiquidProfile& l) { return std::sqrt(kG * k + l.surfaceTension / l.density * k * k * k); }

}  // namespace solum::matter::fluxter
