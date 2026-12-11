#pragma once
#include "SolumGameplayGraph.h"
#include <charconv>

namespace solum::creator::game {
// Versioned authoring document. One codec for future UI/MCP and native host; no second VM.
class Document final {
public:
    static constexpr std::size_t ByteBudget = 1024 * 1024;
    static const char* typeLabel(Type type) { return typeName(type); }
    static Value decodeValue(const Json& value) { return readValue(value); }
    static void encodeValue(JsonWriter& writer, const Value& value) { writeValue(writer, value); }
    static void writeInstanceProperties(JsonWriter& w, const std::vector<InstanceProperty>& properties) {
        require(properties.size() <= 128, "GAME_MEMBER_BUDGET");
        w.StartArray();
        for (const auto& property : properties) {
            w.StartObject(); w.Key("name"); writeString(w, property.name);
            w.Key("defaultValue"); writeValue(w, property.defaultValue);
            w.Key("value"); writeValue(w, property.value);
            w.Key("overridden"); w.Bool(property.overridden); w.EndObject();
        }
        w.EndArray();
    }
    static Program decode(const std::string& raw) { return decode(raw, HostBindings{}); }
    static Program decode(const std::string& raw, const HostBindings& bindings) {
        return decodeImpl(raw, bindings, false);
    }
    // Editable documents can contain deliberately unconnected pins. They use a
    // distinct schema and can never enter Runtime without its strict validate().
    // Same Program and codec, not a second execution model.
    static Program decodeAuthoring(const std::string& raw) { return decodeImpl(raw, {}, true); }
    static std::string encodeAuthoring(const Program& program) { return encodeImpl(program, {}, true); }
private:
    static Program decodeImpl(const std::string& raw, const HostBindings& bindings, bool authoring) {
        auto document = parse(raw, ByteBudget);
        fields(document, {"schema", "version", "graphs"});
        require(string(document["schema"]) == (authoring ? "solum.gameplay.authoring" : "solum.gameplay.graph"), "GAME_DOCUMENT_SCHEMA");
        require(document["version"].IsUint() && (document["version"].GetUint() == 1
                || document["version"].GetUint() == 2 || (authoring && document["version"].GetUint() == 3)),
            "GAME_DOCUMENT_VERSION");
        const auto version = document["version"].GetUint();
        array(document["graphs"], 64);
        Program program;
        for (const auto& value : document["graphs"].GetArray()) {
            if(version==3) fields(value, {"id", "variables", "functions", "events", "dispatchers", "authoringId"});
            else fields(value, {"id", "variables", "functions", "events", "dispatchers"});
            Graph graph; graph.id = string(value["id"], 1, 128);
            if(version==3) graph.authoringId=string(value["authoringId"],1,128);
            array(value["variables"], 128);
            for (const auto& variable : value["variables"].GetArray()) {
                if (version == 1) fields(variable, {"name", "initial", "access"});
                else fields(variable, {"name", "initial", "access", "instanceEditable"});
                if (version >= 2) require(variable["instanceEditable"].IsBool(),
                    "GAME_INSTANCE_EDITABLE_TYPE");
                graph.variables.push_back({string(variable["name"], 1, 128),
                    readValue(variable["initial"]), readAccess(variable["access"]),
                    version >= 2 && variable["instanceEditable"].GetBool()});
            }
            array(value["functions"], 128);
            for (const auto& item : value["functions"].GetArray()) {
                if(version==3) fields(item, {"name", "access", "inputs", "output", "registers", "nodes", "authoringId", "nextAuthoringNode"});
                else fields(item, {"name", "access", "inputs", "output", "registers", "nodes"});
                Function function; function.name = string(item["name"], 1, 128);
                if(version==3){function.authoringId=string(item["authoringId"],1,128);require(item["nextAuthoringNode"].IsUint64(),"GAME_AUTHORING_COUNTER");function.nextAuthoringNode=item["nextAuthoringNode"].GetUint64();}
                function.access = readAccess(item["access"]);
                function.inputs = readTypes(item["inputs"], 16);
                function.registers = readTypes(item["registers"], 256);
                auto output = string(item["output"]);
                if (output != "VOID") function.output = readType(output);
                array(item["nodes"], 2048);
                for (const auto& n : item["nodes"].GetArray()) {
                    if(version==3) fields(n, {"op", "out", "next", "args", "branches", "literal", "graph", "name", "receiver", "authoringId"});
                    else fields(n, {"op", "out", "next", "args", "branches", "literal", "graph", "name", "receiver"});
                    Node node; node.op = readOp(string(n["op"]));
                    if(version==3) node.authoringId=string(n["authoringId"],1,128);
                    node.out = slot(n["out"]); node.next = slot(n["next"]);
                    node.receiver = slot(n["receiver"]);
                    node.graph = string(n["graph"], 0, 128); node.name = string(n["name"], 0, 128);
                    node.args = readSlots(n["args"]); node.branches = readSlots(n["branches"]);
                    node.literal = readValue(n["literal"]);
                    function.nodes.push_back(std::move(node));
                }
                graph.functions.push_back(std::move(function));
            }
            require(value["events"].IsObject() && value["events"].MemberCount() <= 128,
                "GAME_DOCUMENT_EVENTS");
            for (auto it = value["events"].MemberBegin(); it != value["events"].MemberEnd(); ++it) {
                auto name = string(it->name, 1, 128);
                require(graph.events.emplace(name, string(it->value, 1, 128)).second,
                    "GAME_EVENT_DUPLICATE");
            }
            require(value["dispatchers"].IsObject() && value["dispatchers"].MemberCount() <= 128,
                "GAME_DOCUMENT_DISPATCHERS");
            for (auto it = value["dispatchers"].MemberBegin(); it != value["dispatchers"].MemberEnd(); ++it) {
                auto name = string(it->name, 1, 128);
                require(graph.dispatchers.emplace(name, readTypes(it->value, 16)).second,
                    "GAME_DISPATCHER_DUPLICATE");
            }
            program.graphs.push_back(std::move(graph));
        }
        if (authoring) validateAuthoring(program); else program.validate(bindings);
        return program;
    }
public:
    static std::string encode(const Program& program, const HostBindings& bindings = {}) {
        return encodeImpl(program, bindings, false);
    }
private:
    static std::string encodeImpl(const Program& program, const HostBindings& bindings, bool authoring) {
        if (authoring) validateAuthoring(program); else program.validate(bindings);
        rapidjson::StringBuffer buffer; JsonWriter w(buffer);
        auto budget = [&] { require(buffer.GetSize() <= ByteBudget, "DOCUMENT_BYTE_BUDGET"); };
        w.StartObject(); w.Key("schema"); w.String(authoring ? "solum.gameplay.authoring" : "solum.gameplay.graph");
        // Keep legacy documents byte-stable when no editor exposure was authored.
        bool exposed = false;
        for (const auto& graph : program.graphs)
            for (const auto& variable : graph.variables) exposed |= variable.instanceEditable;
        bool identities=authoring&&!program.graphs.empty()&&!program.graphs[0].authoringId.empty();
        w.Key("version"); w.Uint(identities?3:exposed ? 2 : 1); w.Key("graphs"); w.StartArray();
        for (const auto& graph : program.graphs) {
            w.StartObject(); w.Key("id"); writeString(w, graph.id);
            if(identities){w.Key("authoringId");writeString(w,graph.authoringId);}
            w.Key("variables"); w.StartArray();
            for (const auto& variable : graph.variables) {
                w.StartObject(); w.Key("name"); writeString(w, variable.name);
                w.Key("initial"); writeValue(w, variable.initial);
                w.Key("access"); w.String(variable.access == Access::Private ? "PRIVATE" : "PUBLIC");
                if (exposed||identities) { w.Key("instanceEditable"); w.Bool(variable.instanceEditable); }
                w.EndObject(); budget();
            }
            w.EndArray(); w.Key("functions"); w.StartArray();
            for (const auto& function : graph.functions) {
                w.StartObject(); w.Key("name"); writeString(w, function.name);
                if(identities){w.Key("authoringId");writeString(w,function.authoringId);w.Key("nextAuthoringNode");w.Uint64(function.nextAuthoringNode);}
                w.Key("access"); w.String(function.access == Access::Private ? "PRIVATE" : "PUBLIC");
                w.Key("inputs"); writeTypes(w, function.inputs);
                w.Key("output"); w.String(function.output ? typeName(*function.output) : "VOID");
                w.Key("registers"); writeTypes(w, function.registers);
                w.Key("nodes"); w.StartArray();
                for (const auto& node : function.nodes) {
                    w.StartObject(); w.Key("op"); w.String(opName(node.op));
                    if(identities){w.Key("authoringId");writeString(w,node.authoringId);}
                    w.Key("out"); writeSlot(w, node.out); w.Key("next"); writeSlot(w, node.next);
                    w.Key("args"); writeSlots(w, node.args); w.Key("branches"); writeSlots(w, node.branches);
                    w.Key("literal"); writeValue(w, node.literal);
                    w.Key("graph"); writeString(w, node.graph); w.Key("name"); writeString(w, node.name);
                    w.Key("receiver"); writeSlot(w, node.receiver); w.EndObject(); budget();
                }
                w.EndArray(); w.EndObject();
            }
            w.EndArray(); w.Key("events"); w.StartObject();
            for (const auto& [name, target] : graph.events) {
                w.Key(name.data(), static_cast<rapidjson::SizeType>(name.size())); writeString(w, target);
            }
            w.EndObject(); w.Key("dispatchers"); w.StartObject();
            for (const auto& [name, types] : graph.dispatchers) {
                w.Key(name.data(), static_cast<rapidjson::SizeType>(name.size())); writeTypes(w, types);
            }
            w.EndObject(); w.EndObject(); budget();
        }
        w.EndArray(); w.EndObject(); budget();
        return {buffer.GetString(), buffer.GetSize()};
    }
private:
    static void validateAuthoring(const Program& program) {
        // Bounded structural storage, NOT permission to execute. Incomplete/type-
        // invalid authoring is editable; every runtime entry retains strict checks.
        require(!program.graphs.empty() && program.graphs.size() <= 64, "GAME_GRAPH_BUDGET");
        std::set<std::string> graphNames;
        const bool identities=!program.graphs.empty()&&!program.graphs.front().authoringId.empty();
        std::set<std::string> graphIds;
        for (const auto& graph : program.graphs) {
            if(identities){identifier(graph.authoringId);require(graphIds.insert(graph.authoringId).second,"GAME_AUTHORING_GRAPH_DUPLICATE");}
            else require(graph.authoringId.empty(),"GAME_AUTHORING_ID_PARTIAL");
            identifier(graph.id); require(graphNames.insert(graph.id).second, "GAME_GRAPH_DUPLICATE");
            require(graph.variables.size() <= 128 && !graph.functions.empty() && graph.functions.size() <= 128
                && graph.events.size() <= 128 && graph.dispatchers.size() <= 128, "GAME_MEMBER_BUDGET");
            std::set<std::string> names;
            for (const auto& variable : graph.variables) {
                identifier(variable.name); game::validate(variable.initial);
                require(names.insert(variable.name).second, "GAME_VARIABLE_DUPLICATE");
                require(variable.access == Access::Private || variable.access == Access::Public, "GAME_ACCESS");
            }
            names.clear();
            std::set<std::string> functionIds;
            for (const auto& function : graph.functions) {
                if(identities){identifier(function.authoringId);require(functionIds.insert(function.authoringId).second,"GAME_AUTHORING_FUNCTION_DUPLICATE");require(function.nextAuthoringNode<=1000000000,"GAME_AUTHORING_COUNTER");}
                else require(function.authoringId.empty()&&function.nextAuthoringNode==0,"GAME_AUTHORING_ID_PARTIAL");
                identifier(function.name); require(names.insert(function.name).second, "GAME_FUNCTION_DUPLICATE");
                require(function.access == Access::Private || function.access == Access::Public, "GAME_ACCESS");
                require(function.inputs.size() <= 16 && function.inputs.size() <= function.registers.size()
                    && function.registers.size() <= 256 && !function.nodes.empty() && function.nodes.size() <= 2048, "GAME_FUNCTION_BUDGET");
                for (auto t : function.registers) require(t >= Type::Float && t <= Type::Transform, "GAME_TYPE");
                for (std::size_t i=0; i<function.inputs.size(); ++i)
                    require(function.inputs[i] == function.registers[i], "GAME_INPUT_REGISTER_TYPE");
                if (function.output) require(*function.output >= Type::Float && *function.output <= Type::Transform, "GAME_TYPE");
                auto slot = [&](std::size_t i) { require(i == End || i < function.registers.size(), "GAME_REGISTER_RANGE"); };
                auto edge = [&](std::size_t i) { require(i == End || i < function.nodes.size(), "GAME_EDGE_RANGE"); };
                std::set<std::string> nodeIds;
                for (const auto& node : function.nodes) {
                    if(identities){identifier(node.authoringId);require(nodeIds.insert(node.authoringId).second,"GAME_AUTHORING_NODE_DUPLICATE");
                        require(node.authoringId.size()>1&&node.authoringId[0]=='n',"GAME_AUTHORING_NODE_ID");
                        std::size_t ordinal=0;auto result=std::from_chars(node.authoringId.data()+1,node.authoringId.data()+node.authoringId.size(),ordinal);
                        require(result.ec==std::errc{}&&result.ptr==node.authoringId.data()+node.authoringId.size()&&ordinal<function.nextAuthoringNode,"GAME_AUTHORING_NODE_ID");}
                    else require(node.authoringId.empty(),"GAME_AUTHORING_ID_PARTIAL");
                    (void)opName(node.op); game::validate(node.literal);
                    require(node.args.size() <= 16 && node.branches.size() <= 16, "GAME_NODE_PIN_BUDGET");
                    require(node.name.size() <= 128 && node.graph.size() <= 128, "GAME_DOCUMENT_STRING_BUDGET");
                    slot(node.out); slot(node.receiver); edge(node.next);
                    for (auto i : node.args) slot(i);
                    for (auto i : node.branches) edge(i);
                }
            }
            for (const auto& [name, target] : graph.events) {
                identifier(name); (void)Program::function(graph, target);
            }
            for (const auto& [name, types] : graph.dispatchers) {
                identifier(name); require(types.size() <= 16, "GAME_DISPATCHER_ARITY");
                for (auto t : types) require(t >= Type::Float && t <= Type::Transform, "GAME_TYPE");
            }
        }
    }
    static void array(const Json& value, std::size_t maximum) {
        require(value.IsArray() && value.Size() <= maximum, "GAME_DOCUMENT_ARRAY_BUDGET");
    }
    static const char* typeName(Type type) {
        switch (type) {
            case Type::Float: return "FLOAT"; case Type::Integer: return "INTEGER";
            case Type::Boolean: return "BOOLEAN"; case Type::String: return "STRING";
            case Type::Vector: return "VECTOR"; case Type::Transform: return "TRANSFORM";
        }
        throw ContractError("GAME_TYPE");
    }
    static Type readType(const std::string& name) {
        for (auto type : {Type::Float, Type::Integer, Type::Boolean, Type::String, Type::Vector, Type::Transform})
            if (name == typeName(type)) return type;
        throw ContractError("GAME_TYPE");
    }
    static Access readAccess(const Json& value) {
        auto name = string(value);
        require(name == "PRIVATE" || name == "PUBLIC", "GAME_ACCESS");
        return name == "PRIVATE" ? Access::Private : Access::Public;
    }
    static const char* opName(Op op) {
        switch (op) {
            case Op::Constant: return "CONSTANT"; case Op::Read: return "READ";
            case Op::Write: return "WRITE"; case Op::Add: return "ADD";
            case Op::Subtract: return "SUBTRACT"; case Op::Multiply: return "MULTIPLY";
            case Op::Less: return "LESS"; case Op::Equal: return "EQUAL";
            case Op::Branch: return "BRANCH"; case Op::Sequence: return "SEQUENCE";
            case Op::Call: return "CALL"; case Op::Emit: return "EMIT";
            case Op::HostCall: return "HOST_CALL";
            case Op::Return: return "RETURN"; case Op::EndPath: return "END_PATH";
        }
        throw ContractError("GAME_OPCODE_UNKNOWN");
    }
    static Op readOp(const std::string& name) {
        for (auto op : {Op::Constant, Op::Read, Op::Write, Op::Add, Op::Subtract, Op::Multiply,
                        Op::Less, Op::Equal, Op::Branch, Op::Sequence, Op::Call, Op::Emit,
                        Op::HostCall, Op::Return, Op::EndPath})
            if (name == opName(op)) return op;
        throw ContractError("GAME_OPCODE_UNKNOWN");
    }
    static std::size_t slot(const Json& value) {
        if (value.IsNull()) return End;
        require(value.IsUint() && value.GetUint() <= 2048, "GAME_DOCUMENT_SLOT");
        return value.GetUint();
    }
    static std::vector<std::size_t> readSlots(const Json& value) {
        array(value, 16); std::vector<std::size_t> result;
        for (const auto& item : value.GetArray()) result.push_back(slot(item));
        return result;
    }
    static void writeSlot(JsonWriter& w, std::size_t slot) {
        if (slot == End) w.Null(); else w.Uint64(slot);
    }
    static void writeSlots(JsonWriter& w, const std::vector<std::size_t>& slots) {
        w.StartArray(); for (auto slot : slots) writeSlot(w, slot); w.EndArray();
    }
    static std::vector<Type> readTypes(const Json& value, std::size_t maximum) {
        array(value, maximum); std::vector<Type> result;
        for (const auto& item : value.GetArray()) result.push_back(readType(string(item)));
        return result;
    }
    static void writeTypes(JsonWriter& w, const std::vector<Type>& types) {
        w.StartArray(); for (auto type : types) w.String(typeName(type)); w.EndArray();
    }
    static Value readValue(const Json& object) {
        fields(object, {"type", "value"});
        auto t = readType(string(object["type"])); const auto& v = object["value"];
        Value result;
        switch (t) {
            case Type::Float:
                require(v.IsNumber(), "GAME_DOCUMENT_FLOAT"); result = v.GetDouble(); break;
            case Type::Integer: {
                auto raw = string(v, 1, 20); int64_t number = 0;
                auto parsed = std::from_chars(raw.data(), raw.data() + raw.size(), number);
                require(parsed.ec == std::errc{} && parsed.ptr == raw.data() + raw.size(),
                    "GAME_DOCUMENT_INTEGER");
                result = number; break;
            }
            case Type::Boolean:
                require(v.IsBool(), "GAME_DOCUMENT_BOOLEAN"); result = v.GetBool(); break;
            case Type::String: result = string(v, 0, 4096); break;
            case Type::Vector: case Type::Transform: {
                const auto count = t == Type::Vector ? 3u : 10u;
                array(v, count); require(v.Size() == count, "GAME_DOCUMENT_VALUE_WIDTH");
                std::array<double, 10> numbers{};
                for (unsigned i = 0; i < count; ++i) {
                    require(v[i].IsNumber(), "GAME_DOCUMENT_VALUE_COMPONENT"); numbers[i] = v[i].GetDouble();
                }
                if (t == Type::Vector) result = Vector{{numbers[0], numbers[1], numbers[2]}};
                else result = Transform{numbers};
                break;
            }
        }
        game::validate(result); return result;
    }
    static void writeValue(JsonWriter& w, const Value& value) {
        game::validate(value); w.StartObject(); w.Key("type"); w.String(typeName(type(value))); w.Key("value");
        if (const auto* n = std::get_if<double>(&value)) w.Double(*n);
        else if (const auto* n = std::get_if<int64_t>(&value)) writeString(w, std::to_string(*n));
        else if (const auto* b = std::get_if<bool>(&value)) w.Bool(*b);
        else if (const auto* s = std::get_if<std::string>(&value)) writeString(w, *s);
        else if (const auto* v = std::get_if<Vector>(&value)) {
            w.StartArray(); for (auto n : v->xyz) w.Double(n); w.EndArray();
        } else if (const auto* t = std::get_if<Transform>(&value)) {
            w.StartArray(); for (auto n : t->trs) w.Double(n); w.EndArray();
        }
        w.EndObject();
    }
};
} // namespace solum::creator::game
