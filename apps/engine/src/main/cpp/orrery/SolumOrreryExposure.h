// Orrery camera exposure: UE histogram auto exposure as UDS configures it, so sky and scene light share one
// exposure owner (P63 instead pinned only the sky's zenith; see SolumOrrerySky.h).
//
// UDS evidence (decoded Ultra_Dynamic_Sky blueprint, _work/private_uds_p63_10):
//  - "Static Properties - Exposure": AutoExposureMethod = Exposure Metering Mode; AutoExposureBiasCurve =
//    Sun Light Intensity > 5000 ? "Exposure Compensation Curve for Physical Light Intensity" : "Exposure Compensation
//    Curve"; AutoExposureMin/MaxBrightness = Exposure Brightness Range bounds; r.EyeAdaptation.BlackHistogramBucketInfluence 0.5.
//  - "Current Exposure Bias": Bias = ThreeTimeFloats(Day, Dawn/Dusk, Night) + Cloudy*LocalOvercast + Foggy*Fog/10
//    + Dusty*DustAmount + Interior*CachedInvertedGlobalOcclusion  ->  AutoExposureBias ("AP - Exposure Bias").
//  - CDO: Apply Exposure Settings = true, Sun Light Intensity = 5 (non-physical curve), Exposure Brightness Range =
//    (-10, 20). The bias variables and the metering mode are not serialized in the CDO, so they are the zero defaults
//    (all biases 0, metering mode enum 0 = Histogram).
//  - Exposure_Compensation_Curve keys (CurveFloat, cubic, user tangents) below, from its decoded contract.
// UE conventions used (engine behaviour, not UDS data): EV100 = log2(L * 100 / 12.5); the histogram average maps to
// middle grey 0.18; the average is taken over the 10..90 % luminance percentiles (UE default Low/High Percent).
// Approximations: no temporal adaptation speed (a still frame is fully adapted), the black-bucket influence is
// applied to the lowest 1/64 of the EV range only.
#pragma once
#include <algorithm>
#include <array>
#include <cmath>
#include <vector>

namespace solum::orrery {

struct CurveKey { double time, value, arrive, leave; };

// FRichCurve cubic segment with unweighted user tangents (Hermite == Bezier with control points +-tangent*dt/3).
inline double evalCurve(const std::vector<CurveKey>& k, double t) {
    if (k.empty()) return 0.0;
    if (t <= k.front().time) return k.front().value;   // constant extrapolation (UE default)
    if (t >= k.back().time) return k.back().value;
    size_t i = 0;
    while (i + 1 < k.size() && k[i + 1].time < t) ++i;
    const CurveKey &a = k[i], &b = k[i + 1];
    const double dt = b.time - a.time, s = (t - a.time) / dt;
    const double p0 = a.value, p1 = a.value + a.leave * dt / 3.0, p2 = b.value - b.arrive * dt / 3.0, p3 = b.value;
    const double u = 1.0 - s;
    return u * u * u * p0 + 3 * u * u * s * p1 + 3 * u * s * s * p2 + s * s * s * p3;
}

inline const std::vector<CurveKey>& udsExposureCompensationCurve() {
    static const std::vector<CurveKey> k = {
        {-9.215537071228027, -1.5109806060791016, 0.23734037578105927, 0.23734037578105927},
        {-4.470390796661377, -0.5060486793518066, 0.2252441644668579, 0.2252441644668579},
        {-0.5965927243232727, 0.43038633465766907, 0.2755199372768402, 0.2755199372768402},
        {1.100000023841858, 1.0287050008773804, 0.5409168601036072, -0.007714714389294386},
        {10.0, 1.0, 0.0, 0.0}};
    return k;
}

struct ExposureSettings {
    double minEv100 = -10.0, maxEv100 = 20.0;       // UDS Exposure Brightness Range
    double lowPercent = 0.10, highPercent = 0.90;   // UE histogram defaults
    double bias = 0.0;                              // UDS Current Exposure Bias (all zero by default)
    double blackBucketInfluence = 0.5;              // UDS console variable
};

struct ExposureResult { double averageLuminance = 0, ev100 = 0, compensationEv = 0, exposure = 1; };

inline double ev100FromLuminance(double l) { return std::log2(std::max(l, 1e-12) * 100.0 / 12.5); }

// luminance: scene-linear luminance samples (weights optional, e.g. solid angle for a panorama)
inline ExposureResult autoExposure(const std::vector<double>& luminance, const std::vector<double>& weight, const ExposureSettings& s = {}) {
    struct S { double ev, w; };
    std::vector<S> v; v.reserve(luminance.size());
    double total = 0;
    const double blackLimit = s.minEv100 + (s.maxEv100 - s.minEv100) / 64.0;
    for (size_t i = 0; i < luminance.size(); ++i) {
        const double ev = std::clamp(ev100FromLuminance(luminance[i]), s.minEv100, s.maxEv100);
        double w = weight.empty() ? 1.0 : weight[i];
        if (ev <= blackLimit) w *= s.blackBucketInfluence;
        v.push_back({ev, w}); total += w;
    }
    std::sort(v.begin(), v.end(), [](const S& a, const S& b) { return a.ev < b.ev; });
    double acc = 0, sum = 0, wsum = 0;
    for (const S& x : v) {
        const double lo = std::max(acc, s.lowPercent * total), hi = std::min(acc + x.w, s.highPercent * total);
        if (hi > lo) { sum += x.ev * (hi - lo); wsum += hi - lo; }
        acc += x.w;
    }
    ExposureResult r;
    r.ev100 = wsum > 0 ? sum / wsum : s.minEv100;
    r.averageLuminance = std::exp2(r.ev100) * 12.5 / 100.0;
    r.compensationEv = evalCurve(udsExposureCompensationCurve(), r.ev100) + s.bias;
    r.exposure = 0.18 / r.averageLuminance * std::exp2(r.compensationEv);
    return r;
}

}  // namespace solum::orrery
