#pragma once
#include "SolumFluxterLiquids.h"
#include "../creator/SolumVariantDocument.h"
#include <limits>

namespace solum::matter::fluxter {
namespace authoring = solum::creator::variants;

// Keep the legacy source attribution honest: the table mixes source and lab values;
// do not silently initialize Matter channels that the legacy profile did not carry.
inline authoring::Parameters legacyParameters(const LiquidProfile& p) {
    constexpr const char* legacy = "Fluxter kLiquids (legacy table; see SolumFluxterLiquids.h for source/lab notes)";
    auto rgb = [](const float (&v)[3]) { return std::array<double, 3>{v[0], v[1], v[2]}; };
    return {{"matter.density", {double(p.density), legacy}},
            {"matter.viscosity", {double(p.viscosity), legacy}},
            {"surfaceTension", {double(p.surfaceTension), legacy}},
            {"freezeC", {double(p.freezeC), legacy}},
            {"appearance.absorption", {rgb(p.absorption), legacy}},
            {"appearance.scattering", {rgb(p.scattering), legacy}},
            {"appearance.foaminess", {double(p.foaminess), legacy}},
            {"appearance.emissiveK", {double(p.emissiveK), legacy}},
            {"stains", {p.stains, legacy}}};
}

inline authoring::Document migrateLiquidCatalog() {
    using solum::creator::parse;
    authoring::Document doc;
    const auto& base = kLiquids[0];
    const auto defaults = legacyParameters(base);
    // The existing analytic LiquidProfile is the output node. Keys are its exposed inputs.
    const auto graph = parse(R"({"nodes":[{"id":"liquid","type":"fluxter.LiquidProfile"}],"output":"liquid"})");
    doc.create(doc.revision(), base.name, graph, defaults);
    for (std::size_t i = 1; i < sizeof(kLiquids) / sizeof(kLiquids[0]); ++i) {
        const auto& profile = kLiquids[i];
        doc.create(doc.revision(), profile.name, std::string(base.name));
        for (const auto& [key, p] : legacyParameters(profile)) {
            if (!(p == defaults.at(key))) doc.overrideValue(doc.revision(), profile.name, key, p);
        }
    }
    return authoring::Document::decode(doc.encode()); // Opening a migrated catalog starts fresh history.
}

// Resolve on the authoring/cook path, not per frame. The caller supplies the
// retained runtime label, with the same lifetime contract as LiquidProfile::name.
inline LiquidProfile resolveLiquid(const authoring::Document& doc, const std::string& id, const char* label) {
    using solum::creator::require;
    const auto graph = solum::creator::parse(doc.base(id).graph);
    require(graph.HasMember("nodes") && graph["nodes"].IsArray() && graph["nodes"].Size() == 1 &&
            graph["nodes"][0].IsObject() && graph["nodes"][0].HasMember("type") &&
            solum::creator::string(graph["nodes"][0]["type"]) == "fluxter.LiquidProfile",
            "FLUXTER_PROFILE_GRAPH");
    auto resolved = doc.resolve(id);
    auto value = [&](const char* key) -> const authoring::Value& {
        auto it = resolved.find(key);
        require(it != resolved.end(), "FLUXTER_PROFILE_PARAMETER_MISSING");
        return it->second.parameter.value;
    };
    auto asFloat = [](double n, double lo, double hi) {
        require(n >= lo && n <= hi, "FLUXTER_PROFILE_RANGE");
        return static_cast<float>(n);
    };
    constexpr auto max = std::numeric_limits<float>::max();
    auto scalar = [&](const char* key, double lo = 0, double hi = std::numeric_limits<float>::max()) {
        auto n = std::get_if<double>(&value(key));
        require(n != nullptr, "FLUXTER_PROFILE_TYPE");
        return asFloat(*n, lo, hi);
    };
    auto rgb = [&](const char* key, float (&output)[3]) {
        auto v = std::get_if<std::array<double, 3>>(&value(key));
        require(v != nullptr, "FLUXTER_PROFILE_TYPE");
        for (unsigned i = 0; i < v->size(); ++i) output[i] = asFloat((*v)[i], 0, max);
    };
    auto stains = std::get_if<bool>(&value("stains"));
    require(stains != nullptr, "FLUXTER_PROFILE_TYPE");
    LiquidProfile p{label, scalar("matter.density", std::numeric_limits<float>::min()),
        scalar("matter.viscosity"), scalar("surfaceTension"), scalar("freezeC", -max), {}, {},
        scalar("appearance.foaminess", 0, 1), scalar("appearance.emissiveK"), *stains};
    rgb("appearance.absorption", p.absorption);
    rgb("appearance.scattering", p.scattering);
    return p;
}
} // namespace solum::matter::fluxter
