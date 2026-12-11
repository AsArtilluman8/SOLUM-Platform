// Orrery sky radiance scale: replaces P63's per-frame zenith pin (SolumAtmosphereDaylightRadianceAdapter::scale).
//
// P63 rescaled the analytic sky every frame so the zenith luminance always equals the preset's daylight reference
// (state.atmosphere.skyColor). With a low sun the physical zenith is dim, so the factor grows large and the whole
// sky, horizon glare included, is blown up: measured on CPU frames of p63_3_analytic_sky.mat (tools/orrery/frames),
// Clear_Skies zenith luminance stays 0.3913 from 07:00 to 17:00 and the 07:00 hemisphere mean is 2.5x noon.
//
// Orrery keeps P63's factor from the day's highest sun for the whole day.
// Noon is unchanged; every other time follows the optical model (the zenith darkens as the sun gets lower).
// The twilight gate (daylightSupport) is P63's, so the night branch and its continuity are unchanged.
#pragma once
#include "SolumOrreryEnvironment.h"

namespace solum::orrery {

// anchorScale: P63's own scale at the day's highest sun (the frame the reference was tuned for; Clear_Skies: 31.02).
// It is taken from that frame as is, because UDS also changes the atmosphere coefficients with the time of day and
// re-deriving it with the current coefficients would bring the pin back in through the side door.
inline float orreryDaylightRadianceScale(const env::SolumAnalyticSkyState& state, float anchorScale) {
    if (!state.udsAtmosphereControlValues || !(anchorScale > 0.0f)) return 1.0f;
    const float support = env::SolumAtmosphereDaylightRadianceAdapter::daylightSupport(state.sunDirection[1]);
    return 1.0f + (anchorScale - 1.0f) * support;
}

}  // namespace solum::orrery
