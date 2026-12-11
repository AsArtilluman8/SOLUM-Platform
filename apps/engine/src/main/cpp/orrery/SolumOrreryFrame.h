// Orrery light layer: what Orrery changes on top of the parity-verified P63 controller (SolumOrreryEnvironment.h).
//
// P63 runs the UDS "Sky Atmosphere" branch. In Unreal that branch leaves the directional lights unattenuated
// because UE's SkyAtmosphere component applies the atmospheric transmittance to them ("Atmosphere Sun Light").
// Filament has no such step, so P63 lit the scene with white, full-strength sun until the sun was 6.5° below the
// horizon. This layer supplies the missing step with the same convention as UE: the light's intensity and colour
// describe the light above the atmosphere, and the transmittance along the ray to the observer is applied per
// channel (SolumOrreryAtmosphere.h, coefficients from the frame's UDS atmosphere values).
//
// It reads only the finished frame state, so the P63 baseline stays bit-comparable with Java, and every
// difference Orrery makes is explicit and measurable (tools/orrery/study_orrery.cpp).
#pragma once
#include "SolumOrreryAtmosphere.h"
#include "SolumOrreryEnvironment.h"
#include <array>
#include <string>

namespace solum::orrery {

struct OrreryLightOptions {
    bool applyAtmosphere = true;
    // angular radii used to average the transmittance over the disc (real Sun / Moon, not the visual disc size)
    double sunDiscRadiusDeg = 0.2667;
    double moonDiscRadiusDeg = 0.2590;
    double minObserverAltitudeKm = 0.0005;
};

struct OrreryBodyLight {
    float lux = 0.0f;                        // renderer intensity
    std::array<float, 3> color{1, 1, 1};     // renderer colour; lux * color == P63 lux * P63 color * T
    std::array<double, 3> transmittance{1, 1, 1};
    double sinElevation = 0.0;
};

struct OrreryLight {
    OrreryBodyLight sun, moon;
    // light shafts: in-scattered sunlight, so they carry the transmitted sun colour and strength.
    // Relative to the shaft tint/strength the user sets (P63 used those unmodified).
    std::array<float, 3> shaftColor{1, 1, 1};
    float shaftIntensity = 0.0f;
    std::string status = "NOT_EVALUATED";
};

inline AtmosphereCoefficients frameAtmosphere(const env::SolumAnalyticSkyState& a) {
    AtmosphereCoefficients c;
    for (int i = 0; i < 3; ++i) {
        c.rayleighPerKm[i] = a.udsAtmosphereRayleighCoefficients[size_t(i)];
        c.miePerKm[i] = a.udsAtmosphereMieCoefficients[size_t(i)];
        c.absorptionColor[i] = a.udsAtmosphereAbsorptionColor[size_t(i)];
    }
    c.absorptionIntensity = a.udsAtmosphereAbsorptionIntensity;
    return c;
}

// lux*color*T split back into (lux', color') with the colour keeping P63's scale (max channel unchanged).
inline OrreryBodyLight attenuate(float lux, const std::vector<float>& color, const std::array<double, 3>& t, double sinElevation) {
    OrreryBodyLight b;
    b.transmittance = t;
    b.sinElevation = sinElevation;
    double maxC = 0, maxCT = 0, ct[3];
    for (int i = 0; i < 3; ++i) {
        ct[i] = double(color[size_t(i)]) * t[i];
        maxC = std::max(maxC, double(color[size_t(i)]));
        maxCT = std::max(maxCT, ct[i]);
    }
    if (maxC <= 0.0 || maxCT <= 0.0 || !(lux > 0.0f)) {
        b.lux = 0.0f;
        for (int i = 0; i < 3; ++i) b.color[i] = color[size_t(i)];
        return b;
    }
    b.lux = float(double(lux) * maxCT / maxC);
    for (int i = 0; i < 3; ++i) b.color[i] = float(ct[i] / maxCT * maxC);
    return b;
}

// Everything the layer reads from a finished frame. Kept flat so the JNI bridge can pass it as one float[].
struct LightInputs {
    double sunSin = 0, moonSin = 0;          // elevation sines of the bodies (= -Y of the light-ray directions)
    float sunLux = 0, moonLux = 0;
    std::vector<float> sunColor{1, 1, 1}, moonColor{1, 1, 1};
    AtmosphereCoefficients atmosphere;
    double observerAltitudeM = 1.6;
    std::array<float, 3> shaftTint{1, 1, 1};
    float shaftStrength = 0;
};

inline OrreryLight evaluateLight(const LightInputs& in, const OrreryLightOptions& o = {}) {
    OrreryLight out;
    const double alt = std::max(o.minObserverAltitudeKm, in.observerAltitudeM / 1000.0);
    std::array<double, 3> ts{1, 1, 1}, tm{1, 1, 1};
    if (o.applyAtmosphere) {
        constexpr double deg = 3.14159265358979323846 / 180.0;
        ts = discTransmittance(alt, in.sunSin, o.sunDiscRadiusDeg * deg, in.atmosphere);
        tm = discTransmittance(alt, in.moonSin, o.moonDiscRadiusDeg * deg, in.atmosphere);
    }
    out.sun = attenuate(in.sunLux, in.sunColor, ts, in.sunSin);
    out.moon = attenuate(in.moonLux, in.moonColor, tm, in.moonSin);
    const double maxT = std::max({ts[0], ts[1], ts[2]});
    for (int i = 0; i < 3; ++i) out.shaftColor[size_t(i)] = float(double(in.shaftTint[size_t(i)]) * (maxT > 0 ? ts[size_t(i)] / maxT : 0.0));
    out.shaftIntensity = float(double(in.shaftStrength) * maxT);
    out.status = o.applyAtmosphere ? "ORRERY_ATMOSPHERE_TRANSMITTANCE" : "P63_PASSTHROUGH";
    return out;
}

inline LightInputs lightInputs(env::SolumEnvironmentController& c) {
    LightInputs in;
    env::SolumEnvironmentState& st = c.getState();
    const env::SolumEnvironmentLightingState& l = st.lighting;
    const auto& k = c.getCelestialControls();
    // light-ray directions point down from the body: the body's elevation sine is the negated Y
    in.sunSin = -double(l.sunDirection[1]);
    in.moonSin = -double(l.moonDirection[1]);
    in.sunLux = l.sunLux; in.moonLux = l.moonLux;
    in.sunColor = l.sunColor; in.moonColor = l.moonColor;
    in.atmosphere = frameAtmosphere(st.analyticSky);
    in.observerAltitudeM = c.getCameraY();
    for (int i = 0; i < 3; ++i) in.shaftTint[size_t(i)] = k.lightShaftTint[size_t(i)];
    in.shaftStrength = k.lightShaftStrength;
    return in;
}

inline OrreryLight evaluateLight(env::SolumEnvironmentController& c, const OrreryLightOptions& o = {}) {
    return evaluateLight(lightInputs(c), o);
}

// Flat layout shared with Java (SolumOrreryNative): 26 inputs, 20 outputs.
constexpr int kLightInputCount = 26, kLightOutputCount = 20;
inline LightInputs unpackLightInputs(const float* f) {
    LightInputs in;
    in.sunSin = f[0]; in.moonSin = f[1]; in.sunLux = f[2]; in.moonLux = f[3];
    in.sunColor = {f[4], f[5], f[6]}; in.moonColor = {f[7], f[8], f[9]};
    for (int i = 0; i < 3; ++i) {
        in.atmosphere.rayleighPerKm[size_t(i)] = f[10 + i];
        in.atmosphere.miePerKm[size_t(i)] = f[13 + i];
        in.atmosphere.absorptionColor[size_t(i)] = f[16 + i];
        in.shaftTint[size_t(i)] = f[21 + i];
    }
    in.atmosphere.absorptionIntensity = f[19];
    in.observerAltitudeM = f[20];
    in.shaftStrength = f[24];
    // f[25]: 1 = apply the atmosphere (Orrery), 0 = pass P63 through unchanged
    return in;
}
inline void packLightOutput(const OrreryLight& o, float* f) {
    f[0] = o.sun.lux; f[4] = o.moon.lux; f[11] = o.shaftIntensity;
    for (int i = 0; i < 3; ++i) {
        f[1 + i] = o.sun.color[size_t(i)]; f[5 + i] = o.moon.color[size_t(i)]; f[8 + i] = o.shaftColor[size_t(i)];
        f[12 + i] = float(o.sun.transmittance[size_t(i)]); f[15 + i] = float(o.moon.transmittance[size_t(i)]);
    }
    f[18] = float(o.sun.sinElevation); f[19] = float(o.moon.sinElevation);
}

}  // namespace solum::orrery
