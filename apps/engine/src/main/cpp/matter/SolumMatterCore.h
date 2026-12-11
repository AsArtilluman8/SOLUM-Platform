#pragma once
#include <array>
#include <algorithm>
#include <cmath>
#include <cstdint>
#include <limits>
#include <stdexcept>
#include <string>
#include <string_view>

// Portable authoring semantics. No JNI, Jolt, Android or rendering dependency.
namespace solum::matter {
struct Profile {
    std::string id;
    std::int64_t revision;
    double density_kg_m3;
    float friction, restitution;
    std::string provenance;
};
inline void require(bool condition, const char* reason) {
    if (!condition) throw std::invalid_argument(reason);
}
inline void validate(const Profile& p) {
    require(!p.id.empty() && p.id.size() <= 128, "ID_INVALID");
    for (unsigned char c : p.id)
        require((c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') ||
            (c >= '0' && c <= '9') || c == '_' || c == '.' || c == '-', "ID_INVALID");
    require(p.revision > 0, "REVISION_INVALID");
    // UTF-8 metadata budget. JNI additionally preserves the legacy UTF-16 wire budget.
    require(!p.provenance.empty() && p.provenance.size() <= 4096 &&
        std::any_of(p.provenance.begin(), p.provenance.end(), [](unsigned char c){return c > 32;}),
        "PROVENANCE_REQUIRED");
    require(std::isfinite(p.density_kg_m3) && p.density_kg_m3 > 0, "DENSITY_INVALID");
    require(std::isfinite(p.friction) && p.friction >= 0 && p.friction <= 1, "FRICTION_RANGE_0_1");
    require(std::isfinite(p.restitution) && p.restitution >= 0 && p.restitution <= 1, "RESTITUTION_RANGE_0_1");
}
inline std::int64_t next_revision(std::int64_t revision) {
    require(revision > 0 && revision < std::numeric_limits<std::int64_t>::max(), "REVISION_EXHAUSTED");
    return revision + 1;
}
enum class MassPolicy { ExplicitKg, SolidColliderVolume };
struct Binding { MassPolicy policy; double mass_kg; };
inline Binding explicit_mass(const Profile& p, double kg) {
    validate(p); require(std::isfinite(kg) && kg > 0, "MASS_OR_PROFILE_INVALID");
    return {MassPolicy::ExplicitKg, kg};
}
inline Binding solid_mass(const Profile& p, double volume_m3, bool certified_solid) {
    validate(p);
    require(certified_solid && std::isfinite(volume_m3) && volume_m3 > 0, "SOLID_VOLUME_UNPROVEN");
    double kg = p.density_kg_m3 * volume_m3;
    require(std::isfinite(kg) && kg > 0, "MASS_OR_PROFILE_INVALID");
    return {MassPolicy::SolidColliderVolume, kg};
}
inline double box_volume(float hx, float hy, float hz) {
    require(std::isfinite(hx) && std::isfinite(hy) && std::isfinite(hz) && hx > 0 && hy > 0 && hz > 0,
        "BOX_COLLIDER_INVALID");
    return 8.0 * hx * hy * hz;
}
inline void validate_solid_binding(const Profile& p, double volume, double kg) {
    double expected = solid_mass(p, volume, true).mass_kg;
    require(std::isfinite(kg) && std::abs(kg - expected) <= expected * 1e-9,
        "SOLID_VOLUME_MASS_MISMATCH");
}
inline void require_editable(bool simulation_running) {
    require(!simulation_running, "LIVE_MASS_EDIT_UNSUPPORTED");
}
struct Preset {
    const char *id, *label, *family;
    double density;
    float friction, restitution;
};
inline constexpr const char* kProvenance = "SOLUM_GAMEPLAY_PRESET_V1;"
    "density=representative_approximation;contact=authored_calibration_required;not_laboratory_measurement";
inline constexpr std::array<Preset, 8> kPresets {{
    {"solum.stone", "Stone", "stone", 2600, .72f, .05f},
    {"solum.rubber", "Rubber", "elastomer", 1100, .85f, .65f},
    {"solum.wood.oak.dry", "Dry oak", "wood", 700, .55f, .10f},
    {"solum.wood.pine.dry", "Dry pine", "wood", 500, .55f, .10f},
    {"solum.metal.steel", "Steel", "metal", 7850, .45f, .10f},
    {"solum.metal.aluminium", "Aluminium", "metal", 2700, .45f, .10f},
    {"solum.glass", "Glass", "glass", 2500, .35f, .05f},
    {"solum.cork", "Cork", "cork", 240, .65f, .15f}
}};
inline Profile profile(const Preset& preset) {
    Profile p {preset.id, 1, preset.density, preset.friction, preset.restitution, kProvenance};
    validate(p); return p;
}
} // namespace solum::matter
