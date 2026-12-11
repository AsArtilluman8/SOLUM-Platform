#pragma once
#include "SolumGameplayGraph.h"
#include "../matter/SolumMatterCore.h"

namespace solum::creator::game {
// Trusted native allowlist, NOT declarations accepted from a graph or a second API/physics owner.
// Only existing pure Matter computations. No simulated bodies, scene writes or renderer callbacks.
inline HostBindings enginePureBindings() {
    HostBindings result;
    result.push_back({"matter.solid_mass", "SolumMatterCore", {Type::String, Type::Float, Type::Boolean},
        Type::Float, [](const std::vector<Value>& values) -> HostResult {
            const auto& id = std::get<std::string>(values[0]);
            for (const auto& preset : solum::matter::kPresets) {
                if (id != preset.id) continue;
                try {
                    auto profile = solum::matter::profile(preset);
                    return {true, solum::matter::solid_mass(profile, std::get<double>(values[1]),
                        std::get<bool>(values[2])).mass_kg, {}};
                } catch (const std::invalid_argument& rejected) {
                    return {false, {}, rejected.what()}; // Existing owner's constant reason codes.
                }
            }
            return {false, {}, "PRESET_NOT_REGISTERED"};
        }});
    result.push_back({"matter.box_volume", "SolumMatterCore", {Type::Vector}, Type::Float,
        [](const std::vector<Value>& values) -> HostResult {
            const auto& half = std::get<Vector>(values[0]).xyz;
            // Existing owner accepts float32 half extents. No copied volume formula.
            for (auto value : half)
                if (std::abs(value) > std::numeric_limits<float>::max())
                    return {false, {}, "BOX_COLLIDER_INVALID"};
            try {
                return {true, solum::matter::box_volume(static_cast<float>(half[0]),
                    static_cast<float>(half[1]), static_cast<float>(half[2])), {}};
            } catch (const std::invalid_argument& rejected) { return {false, {}, rejected.what()}; }
        }});
    return result;
}
} // namespace solum::creator::game
