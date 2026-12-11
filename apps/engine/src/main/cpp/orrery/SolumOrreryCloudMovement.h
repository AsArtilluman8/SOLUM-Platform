#pragma once
// Orrery cloud movement — port of SolumUdsCloudMovement.advance (UDS "Increment/Update Cloud Movement" graphs,
// sha256 a7d2aaf6…/eb4ebd92… per the Java source). Wind pans the cloud field in UE centimetres; ordinary cloud
// speed and the optional time-of-day phase are kept separate exactly as in UDS (time of day never accelerates
// position). Defaults are SolumCelestialControlState's (checked by tools/orrery/run_uds_parity.sh).
#include "SolumOrreryUdsValues.h"

#pragma STDC FP_CONTRACT OFF  // deterministic across devices/build flags
namespace solum::orrery::uds {
struct CloudMovementState {
    bool exactCloudValues = true;
    float noiseVerticalMovement = 0.25f, directionDegrees = 180.0f, cloudSpeed = 0x1.666666p-2f, udwWindValue = 2.0f;
    float formationTextureScale = 1.0f, volumetricCloudsScale = 1.0f;
    bool moveWithTimeOfDay = false, timePaused = true;
    float timeSpeed = 1.0f, timeOfDayMovementMultiplier = 1.0f;
    float positionXCm = 0, positionYCm = 0, positionZCm = 0, cloudsBTime = 0;  // integrated state
};
// Returns false (and changes nothing) when exact UDS cloud values are off or deltaSeconds is not a positive finite.
inline bool advanceClouds(CloudMovementState& c, float deltaSeconds) {
    if (!c.exactCloudValues || !std::isfinite(deltaSeconds) || deltaSeconds <= 0.0f) return false;
    const float vertical = c.noiseVerticalMovement;
    const float inverseLength = 1.0f / float(J::sqrt(1.0f + vertical * vertical));
    const double angle = J::toRadians(c.directionDegrees - 180.0f);
    const float vx = float(J::cos(angle)) * inverseLength * 0.02f;
    const float vy = float(J::sin(angle)) * inverseLength * 0.02f;
    const float vz = -vertical * inverseLength * 0.02f;
    const float offset = c.cloudSpeed * SolumUdsCloudValues::udwWindMultiplier(c.udwWindValue) * deltaSeconds;
    const float panScaleCm = SolumUdsCloudValues::currentBaseCloudScaleKm(c.formationTextureScale, c.volumetricCloudsScale) * 100000.0f;
    c.positionXCm += vx * offset * panScaleCm;
    c.positionYCm += vy * offset * panScaleCm;
    c.positionZCm += vz * offset * panScaleCm;
    c.cloudsBTime += offset;
    if (c.moveWithTimeOfDay && !c.timePaused) c.cloudsBTime += deltaSeconds * c.timeSpeed * c.timeOfDayMovementMultiplier / 25.0f;
    return true;
}
}  // namespace solum::orrery::uds
#pragma STDC FP_CONTRACT DEFAULT
