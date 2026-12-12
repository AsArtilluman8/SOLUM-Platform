#include "SolumFluxterVariants.h"
#include <cassert>
#include <fstream>
#include <iostream>
#include <sstream>

namespace c = solum::creator;
namespace v = c::variants;
namespace fx = solum::matter::fluxter;

template<class F> void reject(const char* reason, F test) {
    try { test(); assert(false); }
    catch (const c::ContractError& e) { assert(e.code == reason); }
}

int main(int argc, char** argv) {
    auto imported = fx::migrateLiquidCatalog();
    if (argc == 2 && std::string(argv[1]) == "--export-fluxter") {
        imported.save(std::cout); return 0;
    }
    for (const auto& liquid : fx::kLiquids) {
        auto adapted = fx::resolveLiquid(imported, liquid.name, liquid.name);
        assert(fx::legacyParameters(adapted) == fx::legacyParameters(liquid));
    }
    assert(!imported.undo(imported.revision()));
    assert(!imported.list().at("lake_water").values.count("matter.density"));
    v::Document doc;
    auto graph = c::parse(R"({"nodes":[{"id":"output","type":"test.Liquid"}],"output":"output"})");
    doc.create(0, "water", graph, {{"matter.density", {998., "base-table"}},
        {"matter.viscosity", {.001, "base-table"}}, {"matter.combustion", {false, "test-fixture"}},
        {"matter.thermalConductivity", {.6, "test-fixture"}},
        {"matter.sound", {std::string("splash"), "test-fixture"}},
        {"appearance.tint", {std::array<double, 3>{.1, .2, .3}, "test-fixture"}}});
    doc.create(1, "river", std::string("water"));
    doc.create(2, "rapids", std::string("river"));
    assert(&doc.base("rapids") == &doc.list().at("water"));
    assert(doc.resolve("rapids").at("matter.density").definedBy == "water");
    assert(doc.overrideValue(3, "river", "matter.density", {999., "river-sample"}));
    assert(doc.overrideValue(4, "rapids", "matter.density", {1000., "rapids-sample"}));
    assert(doc.overrideValue(5, "water", "matter.density", {997., "new-base"}));
    assert(!doc.overrideValue(6, "water", "matter.density", {997., "new-base"}));
    assert(doc.resolve("rapids").at("matter.density").parameter.provenance == "rapids-sample");
    assert(doc.reset(6, "rapids", "matter.density"));
    assert(doc.resolve("rapids").at("matter.density").definedBy == "river");
    assert(doc.undo(7));
    assert(doc.resolve("rapids").at("matter.density").definedBy == "rapids");
    assert(doc.redo(8));
    assert(doc.reset(9, "river", "matter.density"));
    auto value = doc.resolve("rapids").at("matter.density");
    assert(value.definedBy == "water" && value.parameter.provenance == "new-base");
    assert(std::get<double>(value.parameter.value) == 997.);
    assert(!doc.reset(10, "rapids", "matter.density"));
    reject("VARIANT_RESET_BASE", [&] { doc.reset(10, "water", "matter.density"); });
    reject("VARIANT_REVISION_STALE", [&] { doc.overrideValue(0, "water", "matter.density", {1., "test"}); });
    reject("VARIANT_VALUE_TYPE", [&] { doc.overrideValue(10, "rapids", "matter.density", {false, "test"}); });
    reject("VARIANT_PARAMETER_NOT_EXPOSED", [&] { doc.overrideValue(10, "rapids", "hidden", {1., "test"}); });
    reject("TEXT_BUDGET_OR_NUL", [&] { doc.overrideValue(10, "rapids", "matter.density", {1., ""}); });
    assert(doc.revision() == 10 && doc.list().at("rapids").values.empty());

    assert(argc == 2);
    { std::ofstream out(argv[1], std::ios::binary); doc.save(out); }
    std::ifstream in(argv[1], std::ios::binary);
    auto reopened = v::Document::load(in);
    assert(reopened.encode() == doc.encode() && !reopened.undo(10));
    std::ostringstream bad; bad.setstate(std::ios::badbit);
    reject("VARIANT_SAVE_FAILED", [&] { doc.save(bad); });
    std::istringstream huge(std::string(v::ByteBudget + 1, ' '));
    reject("VARIANT_LOAD_FAILED_OR_BUDGET", [&] { v::Document::load(huge); });
    auto fromLegacy = v::Document::decode(std::string(R"({"schema":"solum.authoring.variants","version":1,"revision":7,"entries":[{"id":"water","graph":{"nodes":[]},"parameters":{"matter.density":{"value":998,"provenance":"legacy-source"}}}]})"));
    assert(fromLegacy.revision() == 7 && c::parse(fromLegacy.encode())["version"].GetUint() == 2);
    assert(fromLegacy.resolve("water").at("matter.density").parameter.provenance == "legacy-source");
    reject("VARIANT_CYCLE", [] {
        v::Document::decode(std::string(R"({"schema":"solum.authoring.variants","version":2,"revision":0,"entries":[{"id":"a","parent":"b","overrides":{}},{"id":"b","parent":"a","overrides":{}}]})"));
    });
    reject("VARIANT_ID_UNKNOWN", [] {
        v::Document::decode(std::string(R"({"schema":"solum.authoring.variants","version":2,"revision":0,"entries":[{"id":"a","parent":"missing","overrides":{}}]})"));
    });
    c::AuthoringHistory<int, 2> h;
    h.record(1); h.record(2); h.record(3);
    assert(h.undoDepth() == 2 && h.restore(false, 4) == 3 && h.restore(false, 3) == 2);
    assert(h.restore(true, 2) == 3);
    h.record(3); assert(h.redoDepth() == 0);
    std::cout << "PASS C++ variant lineage, provenance, migration, history and file round-trip\n";
}
