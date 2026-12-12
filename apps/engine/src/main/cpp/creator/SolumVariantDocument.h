#pragma once
#include "SolumAuthoringHistory.h"
#include "SolumCreatorContract.h"
#include <array>
#include <algorithm>
#include <cmath>
#include <cstdint>
#include <istream>
#include <map>
#include <ostream>
#include <variant>
#include <vector>

namespace solum::creator::variants {
using Value = std::variant<bool, double, std::string, std::array<double, 3>>;
struct Parameter {
    Value value;
    std::string provenance;
    bool operator==(const Parameter& rhs) const { return value == rhs.value && provenance == rhs.provenance; }
};
using Parameters = std::map<std::string, Parameter>;
struct Resolved {
    Parameter parameter;
    std::string definedBy;
};
struct Entry {
    std::string parent; // Empty for the base; otherwise the graph lives only on the root.
    std::string graph; // Domain-owned JSON object, not interpreted or executed by this codec.
    Parameters values; // Base defaults or sparse overrides.
};

inline constexpr std::size_t ByteBudget = 256 * 1024;
inline constexpr char Schema[] = "solum.authoring.variants";
inline void number(double n) { require(std::isfinite(n), "VARIANT_NUMBER"); }
inline void validate(const Parameter& p) {
    text(p.provenance, 1, 512);
    if (auto n = std::get_if<double>(&p.value)) number(*n);
    if (auto s = std::get_if<std::string>(&p.value)) text(*s, 0, 512);
    if (auto v = std::get_if<std::array<double, 3>>(&p.value)) for (auto n : *v) number(n);
}
inline Parameter readParameter(const Json& json) {
    fields(json, {"value", "provenance"});
    const auto& v = json["value"];
    Parameter p{false, string(json["provenance"])};
    if (v.IsBool()) p.value = v.GetBool();
    else if (v.IsNumber()) p.value = v.GetDouble();
    else if (v.IsString()) p.value = string(v, 0);
    else {
        require(v.IsArray() && v.Size() == 3, "VARIANT_VALUE_TYPE");
        std::array<double, 3> vec{};
        for (unsigned i = 0; i < vec.size(); ++i) {
            require(v[i].IsNumber(), "VARIANT_VALUE_TYPE");
            vec[i] = v[i].GetDouble();
        }
        p.value = vec;
    }
    validate(p);
    return p;
}
inline void writeParameter(JsonWriter& w, const Parameter& p) {
    w.StartObject(); w.Key("value");
    if (auto b = std::get_if<bool>(&p.value)) w.Bool(*b);
    else if (auto n = std::get_if<double>(&p.value)) w.Double(*n);
    else if (auto s = std::get_if<std::string>(&p.value)) writeString(w, *s);
    else { w.StartArray(); for (auto component : std::get<std::array<double, 3>>(p.value)) w.Double(component); w.EndArray(); }
    w.Key("provenance"); writeString(w, p.provenance); w.EndObject();
}
inline Parameters readParameters(const Json& json) {
    require(json.IsObject() && json.MemberCount() <= 64, "VARIANT_PARAMETER_BUDGET");
    Parameters result;
    for (const auto& m : json.GetObject()) {
        require(result.emplace(string(m.name, 1, 128), readParameter(m.value)).second, "FIELD_DUPLICATE");
    }
    return result;
}
inline std::string jsonObject(const Json& graph) {
    require(graph.IsObject(), "VARIANT_GRAPH_OBJECT");
    rapidjson::StringBuffer b; JsonWriter w(b);
    require(graph.Accept(w) && b.GetSize() <= 16384, "VARIANT_GRAPH_BUDGET");
    return {b.GetString(), b.GetSize()};
}

class Document final {
    using State = std::map<std::string, Entry>;
    State entries_;
    AuthoringHistory<State> history_;
    std::uint64_t revision_ = 0;

    static const Entry& get(const State& state, const std::string& id) {
        auto found = state.find(id);
        require(found != state.end(), "VARIANT_ID_UNKNOWN");
        return found->second;
    }
    static std::vector<std::string> lineage(const State& state, const std::string& id) {
        std::vector<std::string> chain;
        auto next = id;
        do {
            require(chain.size() < 32, "VARIANT_LINEAGE_BUDGET");
            require(std::find(chain.begin(), chain.end(), next) == chain.end(), "VARIANT_CYCLE");
            chain.push_back(next);
            next = get(state, next).parent;
        } while (!next.empty());
        return chain;
    }
    static void validateState(const State& state) {
        require(state.size() <= 64, "VARIANT_ENTRY_BUDGET");
        for (const auto& [id, entry] : state) {
            text(id, 1, 128);
            require(entry.values.size() <= 64, "VARIANT_PARAMETER_BUDGET");
            const auto chain = lineage(state, id);
            const auto& base = get(state, chain.back());
            if (entry.parent.empty()) require(!entry.graph.empty(), "VARIANT_GRAPH_OBJECT");
            else require(entry.graph.empty(), "VARIANT_GRAPH_ON_CHILD");
            for (const auto& [key, p] : entry.values) {
                text(key, 1, 128); validate(p);
                auto declared = base.values.find(key);
                require(declared != base.values.end(), "VARIANT_PARAMETER_NOT_EXPOSED");
                require(declared->second.value.index() == p.value.index(), "VARIANT_VALUE_TYPE");
            }
        }
    }
    static std::string encodeState(const State& state, std::uint64_t revision) {
        rapidjson::StringBuffer b; JsonWriter w(b);
        w.StartObject(); w.Key("schema"); w.String(Schema); w.Key("version"); w.Uint(2);
        w.Key("revision"); w.Uint64(revision); w.Key("entries"); w.StartArray();
        for (const auto& [id, entry] : state) {
            w.StartObject(); w.Key("id"); writeString(w, id);
            if (entry.parent.empty()) {
                w.Key("graph"); w.RawValue(entry.graph.data(), entry.graph.size(), rapidjson::kObjectType);
                w.Key("parameters");
            } else {
                w.Key("parent"); writeString(w, entry.parent); w.Key("overrides");
            }
            w.StartObject();
            for (const auto& [key, p] : entry.values) { writeString(w, key); writeParameter(w, p); }
            w.EndObject(); w.EndObject();
        }
        w.EndArray(); w.EndObject();
        require(b.GetSize() <= ByteBudget, "VARIANT_DOCUMENT_BUDGET");
        return {b.GetString(), b.GetSize()};
    }
    void expect(std::uint64_t expected) const { require(expected == revision_, "VARIANT_REVISION_STALE"); }
    void canAdvance() const { require(revision_ < MaxRevision, "VARIANT_REVISION_BUDGET"); }
    void commit(State next) {
        canAdvance(); validateState(next);
        // Reserve room for any legal revision, including a future undo/redo.
        encodeState(next, MaxRevision);
        history_.record(entries_); entries_ = std::move(next); ++revision_;
    }
public:
    // Exact through JS, including MCP clients.
    static constexpr std::uint64_t MaxRevision = 9007199254740991ULL;
    std::uint64_t revision() const { return revision_; }
    const State& list() const { return entries_; }
    const Entry& base(const std::string& id) const { return get(entries_, lineage(entries_, id).back()); }
    std::map<std::string, Resolved> resolve(const std::string& id) const {
        std::map<std::string, Resolved> result;
        auto chain = lineage(entries_, id);
        for (auto i = chain.rbegin(); i != chain.rend(); ++i) {
            for (const auto& [key, p] : get(entries_, *i).values) result.insert_or_assign(key, Resolved{p, *i});
        }
        return result;
    }
    void create(std::uint64_t expected, const std::string& id, const Json& graph, Parameters parameters) {
        expect(expected);
        auto next = entries_;
        // Depth limit applies to the whole stored document, not only to the embedded graph.
        auto embedded = jsonObject(graph);
        parse("{\"entries\":[{\"graph\":" + embedded + "}]}", ByteBudget);
        require(next.emplace(id, Entry{"", std::move(embedded), std::move(parameters)}).second, "VARIANT_ID_EXISTS");
        commit(std::move(next));
    }
    void create(std::uint64_t expected, const std::string& id, const std::string& parent) {
        expect(expected); text(parent, 1, 128); get(entries_, parent);
        auto next = entries_;
        require(next.emplace(id, Entry{parent, "", {}}).second, "VARIANT_ID_EXISTS");
        commit(std::move(next));
    }
    // On a base this changes its existing default; on a variant it pins one local value.
    bool overrideValue(std::uint64_t expected, const std::string& id, const std::string& key, Parameter p) {
        expect(expected);
        const auto& local = get(entries_, id).values;
        auto old = local.find(key);
        if (old != local.end() && old->second == p) return false;
        const auto& defaults = base(id).values;
        require(defaults.count(key) != 0, "VARIANT_PARAMETER_NOT_EXPOSED");
        require(defaults.at(key).value.index() == p.value.index(), "VARIANT_VALUE_TYPE");
        auto next = entries_; next.at(id).values.insert_or_assign(key, std::move(p));
        commit(std::move(next)); return true;
    }
    bool reset(std::uint64_t expected, const std::string& id, const std::string& key) {
        expect(expected);
        require(!get(entries_, id).parent.empty(), "VARIANT_RESET_BASE");
        require(base(id).values.count(key) != 0, "VARIANT_PARAMETER_NOT_EXPOSED");
        auto next = entries_;
        if (!next.at(id).values.erase(key)) return false;
        commit(std::move(next)); return true;
    }
    bool undo(std::uint64_t expected) { return restore(expected, false); }
    bool redo(std::uint64_t expected) { return restore(expected, true); }
    std::string encode() const { return encodeState(entries_, revision_); }
    void save(std::ostream& out) const {
        out << encode(); require(bool(out), "VARIANT_SAVE_FAILED");
    }
    static Document load(std::istream& in) {
        std::string bytes(ByteBudget + 1, '\0');
        in.read(bytes.data(), bytes.size());
        require(in.eof() && !in.bad(), "VARIANT_LOAD_FAILED_OR_BUDGET");
        bytes.resize(static_cast<std::size_t>(in.gcount()));
        return decode(bytes);
    }
    static Document decode(const std::string& raw) { return decode(parse(raw, ByteBudget)); }
    static Document decode(const Json& json) {
        fields(json, {"schema", "version", "revision", "entries"});
        require(string(json["schema"]) == Schema, "VARIANT_SCHEMA");
        const auto& v = json["version"];
        require(v.IsUint() && (v.GetUint() == 1 || v.GetUint() == 2), "VARIANT_VERSION");
        require(json["revision"].IsUint64() && json["revision"].GetUint64() <= MaxRevision, "VARIANT_REVISION_BUDGET");
        const auto& items = json["entries"];
        require(items.IsArray() && items.Size() <= 64, "VARIANT_ENTRY_BUDGET");
        Document result;
        result.revision_ = json["revision"].GetUint64();
        for (const auto& item : items.GetArray()) {
            require(item.IsObject(), "OBJECT_REQUIRED");
            Entry entry;
            if (v.GetUint() == 2 && item.HasMember("parent")) {
                fields(item, {"id", "parent", "overrides"});
                entry.parent = string(item["parent"], 1, 128);
                entry.values = readParameters(item["overrides"]);
            } else {
                // v1 flat graphs become independent bases without inventing lineage or provenance.
                fields(item, {"id", "graph", "parameters"});
                entry.graph = jsonObject(item["graph"]);
                parse("{\"entries\":[{\"graph\":" + entry.graph + "}]}", ByteBudget);
                entry.values = readParameters(item["parameters"]);
            }
            require(result.entries_.emplace(string(item["id"], 1, 128), std::move(entry)).second, "VARIANT_ID_EXISTS");
        }
        validateState(result.entries_);
        encodeState(result.entries_, MaxRevision);
        return result;
    }
private:
    bool restore(std::uint64_t expected, bool redo) {
        expect(expected);
        if (!(redo ? history_.redoDepth() : history_.undoDepth())) return false;
        canAdvance(); entries_ = history_.restore(redo, std::move(entries_)); ++revision_; return true;
    }
};
} // namespace solum::creator::variants
