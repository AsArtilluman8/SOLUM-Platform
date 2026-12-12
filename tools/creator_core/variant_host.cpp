// Path-free MCP bridge: one bounded stdin request, one native candidate on stdout.
#include "SolumVariantDocument.h"
#include <iostream>

namespace c = solum::creator;
namespace v = c::variants;

std::string execute(const c::Json& input) {
    c::fields(input, {"operation", "arguments"});
    auto operation = c::string(input["operation"]);
    const auto& args = input["arguments"];
    c::require(args.IsObject(), "OBJECT_REQUIRED");
    if (operation == "create" && args.HasMember("parent"))
        c::fields(args, {"document", "expected_revision", "id", "parent"});
    else if (operation == "create")
        c::fields(args, {"document", "expected_revision", "id", "graph", "parameters"});
    else if (operation == "override")
        c::fields(args, {"document", "expected_revision", "id", "key", "parameter"});
    else if (operation == "reset")
        c::fields(args, {"document", "expected_revision", "id", "key"});
    else if (operation == "list" && args.HasMember("id")) c::fields(args, {"document", "id"});
    else if (operation == "list") c::fields(args, {"document"});
    else c::require(false, "VARIANT_OPERATION_UNKNOWN");

    auto doc = args["document"].IsNull() && operation == "create" ? v::Document{} : v::Document::decode(args["document"]);
    auto id = args.HasMember("id") ? c::string(args["id"], 1, 128) : std::string{};
    bool changed = false;
    if (operation != "list") {
        c::require(args["expected_revision"].IsUint64(), "VARIANT_REVISION_TYPE");
        auto revision = args["expected_revision"].GetUint64();
        if (operation == "create") {
            if (args.HasMember("parent")) doc.create(revision, id, c::string(args["parent"], 1, 128));
            else doc.create(revision, id, args["graph"], v::readParameters(args["parameters"]));
            changed = true;
        } else {
            auto key = c::string(args["key"], 1, 128);
            changed = operation == "override" ? doc.overrideValue(revision, id, key, v::readParameter(args["parameter"]))
                                               : doc.reset(revision, id, key);
        }
    }

    rapidjson::StringBuffer b; c::JsonWriter w(b);
    w.StartObject(); w.Key("executed"); w.Bool(true); w.Key("changed"); w.Bool(changed);
    auto serialized = doc.encode();
    w.Key("document"); w.RawValue(serialized.data(), serialized.size(), rapidjson::kObjectType);
    if (!id.empty()) {
        w.Key("resolved"); w.StartObject();
        for (const auto& [key, p] : doc.resolve(id)) {
            c::writeString(w, key); w.StartObject();
            w.Key("parameter"); v::writeParameter(w, p.parameter);
            w.Key("definedBy"); c::writeString(w, p.definedBy); w.EndObject();
        }
        w.EndObject();
    }
    w.EndObject();
    return {b.GetString(), b.GetSize()};
}

int main() {
    try {
        std::string bytes(v::ByteBudget * 2 + 1, '\0');
        std::cin.read(bytes.data(), bytes.size());
        c::require(std::cin.eof() && !std::cin.bad(), "VARIANT_REQUEST_BUDGET");
        bytes.resize(static_cast<std::size_t>(std::cin.gcount()));
        // Request wrappers use two additional levels compared to the stored document.
        auto input = c::parse(bytes, v::ByteBudget * 2, 18);
        std::cout << execute(input) << '\n';
    } catch (const c::ContractError& e) {
        std::cerr << e.code << '\n'; return 1;
    }
}
