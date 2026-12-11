#pragma once
// Portable GAME logic owner, not VFX GraphSession, a renderer or an Unreal compatibility VM.
// Authoring loads once; the serial host drives lifecycle. No file I/O, JNI or JSON on dispatch.
#include "SolumCreatorContract.h"
#include <algorithm>
#include <array>
#include <cmath>
#include <cstdint>
#include <functional>
#include <limits>
#include <map>
#include <optional>
#include <utility>
#include <variant>
#include <vector>

namespace solum::creator::game {
enum class Type { Float, Integer, Boolean, String, Vector, Transform };
enum class Access { Private, Public };
struct Vector final {
    std::array<double, 3> xyz{};
    bool operator==(const Vector& rhs) const { return xyz == rhs.xyz; }
};
struct Transform final {
    // Translation metres, rotation quaternion xyzw, dimensionless scale. Mirroring is allowed.
    std::array<double, 10> trs{0, 0, 0, 0, 0, 0, 1, 1, 1, 1};
    bool operator==(const Transform& rhs) const { return trs == rhs.trs; }
};
using Value = std::variant<double, int64_t, bool, std::string, Vector, Transform>;
inline Type type(const Value& value) { return static_cast<Type>(value.index()); }
inline void validate(const Value& value) {
    if (const auto* number = std::get_if<double>(&value))
        require(std::isfinite(*number), "GAME_FLOAT_NONFINITE");
    else if (const auto* str = std::get_if<std::string>(&value)) text(*str, 0, 4096);
    else if (const auto* vector = std::get_if<Vector>(&value)) {
        for (double number : vector->xyz) require(std::isfinite(number), "GAME_VECTOR_NONFINITE");
    } else if (const auto* transform = std::get_if<Transform>(&value)) {
        for (double number : transform->trs) require(std::isfinite(number), "GAME_TRANSFORM_NONFINITE");
        double norm = 0;
        for (unsigned i = 3; i < 7; ++i) norm += transform->trs[i] * transform->trs[i];
        require(std::abs(norm - 1.0) <= 1e-6, "GAME_QUATERNION_NOT_UNIT");
        for (unsigned i = 7; i < 10; ++i)
            require(transform->trs[i] != 0, "GAME_SCALE_ZERO");
    }
}
inline void identifier(const std::string& value) {
    text(value, 1, 128);
    for (unsigned char ch : value)
        require((ch >= 'a' && ch <= 'z') || (ch >= 'A' && ch <= 'Z')
            || (ch >= '0' && ch <= '9') || ch == '_' || ch == '.' || ch == ':',
            "GAME_IDENTIFIER");
}
inline constexpr std::size_t End = std::numeric_limits<std::size_t>::max();
enum class Op { Constant, Read, Write, Add, Subtract, Multiply, Less, Equal,
                Branch, Sequence, Call, Emit, HostCall, Return, EndPath };
struct HostResult final { bool accepted; std::optional<Value> output; std::string reason; };
struct HostBinding final {
    std::string name, owner;
    std::vector<Type> inputs;
    std::optional<Type> output;
    // Trusted native PURE computation only. No world mutation, callbacks into Runtime or JNI.
    std::function<HostResult(const std::vector<Value>&)> invoke;
};
using HostBindings = std::vector<HostBinding>;
inline const HostBinding& hostBinding(const HostBindings& bindings, const std::string& name) {
    for (const auto& value : bindings) if (value.name == name) return value;
    throw ContractError("GAME_HOST_BINDING_MISSING");
}
struct Node final {
    Op op = Op::EndPath;
    std::size_t out = End, next = End;
    std::vector<std::size_t> args, branches;
    Value literal = false;
    std::string graph, name;
    std::size_t receiver = End; // Integer instance handle for Call; End means self.
    std::string authoringId; // Persistent source identity; execution still uses compact slots.
};
struct Variable final {
    std::string name;
    Value initial;
    Access access = Access::Private;
    // Authoring permission, independent of cross-graph access. Hidden by default.
    bool instanceEditable = false;
};
struct InstanceProperty final {
    std::string name;
    Value defaultValue, value;
    bool overridden = false;
};
struct Function final {
    std::string name;
    Access access = Access::Private;
    std::vector<Type> inputs, registers;
    std::optional<Type> output;
    std::vector<Node> nodes;
    std::string authoringId;
    std::size_t nextAuthoringNode = 0;
};
struct Graph final {
    std::string id;
    std::vector<Variable> variables;
    std::vector<Function> functions;
    std::map<std::string, std::string> events; // Event name -> local function; no UI-only permissions.
    std::map<std::string, std::vector<Type>> dispatchers;
    std::string authoringId;
};
struct Program final {
    std::vector<Graph> graphs;
    const Graph& graph(const std::string& id) const {
        for (const auto& value : graphs) if (value.id == id) return value;
        throw ContractError("GAME_GRAPH_MISSING");
    }
    static const Function& function(const Graph& graph, const std::string& name) {
        for (const auto& value : graph.functions) if (value.name == name) return value;
        throw ContractError("GAME_FUNCTION_MISSING");
    }
    static std::size_t variable(const Graph& graph, const std::string& name) {
        for (std::size_t i = 0; i < graph.variables.size(); ++i)
            if (graph.variables[i].name == name) return i;
        throw ContractError("GAME_VARIABLE_MISSING");
    }
    void validate(const HostBindings& bindings = {}) const {
        require(bindings.size() <= 128, "GAME_HOST_BINDING_BUDGET");
        std::set<std::string> hostNames;
        for (const auto& binding : bindings) {
            identifier(binding.name); identifier(binding.owner);
            require(hostNames.insert(binding.name).second, "GAME_HOST_BINDING_DUPLICATE");
            require(binding.invoke && binding.inputs.size() <= 16, "GAME_HOST_BINDING_SCHEMA");
            for (auto t : binding.inputs) require(t >= Type::Float && t <= Type::Transform, "GAME_TYPE");
            if (binding.output) require(*binding.output >= Type::Float && *binding.output <= Type::Transform,
                "GAME_TYPE");
        }
        require(!graphs.empty() && graphs.size() <= 64, "GAME_GRAPH_BUDGET");
        std::set<std::string> ids;
        for (const auto& g : graphs) {
            identifier(g.id); require(ids.insert(g.id).second, "GAME_GRAPH_DUPLICATE");
            require(g.variables.size() <= 128 && g.functions.size() <= 128
                && g.events.size() <= 128 && g.dispatchers.size() <= 128, "GAME_MEMBER_BUDGET");
            std::set<std::string> names;
            for (const auto& v : g.variables) {
                identifier(v.name); game::validate(v.initial);
                require(names.insert(v.name).second, "GAME_VARIABLE_DUPLICATE");
                require(v.access == Access::Private || v.access == Access::Public, "GAME_ACCESS");
            }
            names.clear();
            for (const auto& f : g.functions) {
                identifier(f.name); require(names.insert(f.name).second, "GAME_FUNCTION_DUPLICATE");
                require(f.access == Access::Private || f.access == Access::Public, "GAME_ACCESS");
                require(f.registers.size() <= 256 && f.inputs.size() <= 16
                    && f.inputs.size() <= f.registers.size() && !f.nodes.empty()
                    && f.nodes.size() <= 2048, "GAME_FUNCTION_BUDGET");
                for (auto t : f.registers) require(t >= Type::Float && t <= Type::Transform, "GAME_TYPE");
                if (f.output) require(*f.output >= Type::Float && *f.output <= Type::Transform, "GAME_TYPE");
                for (std::size_t i = 0; i < f.inputs.size(); ++i)
                    require(f.inputs[i] == f.registers[i], "GAME_INPUT_REGISTER_TYPE");
                for (const auto& n : f.nodes) validateNode(g, f, n, bindings);
            }
            for (const auto& [event, target] : g.events) {
                identifier(event);
                const auto& f = function(g, target);
                require(!f.output, "GAME_EVENT_RETURN_TYPE");
                if (event == "BeginPlay") require(f.inputs.empty(), "GAME_BEGINPLAY_SIGNATURE");
                if (event == "Tick") require(f.inputs == std::vector<Type>{Type::Float}, "GAME_TICK_SIGNATURE");
            }
            for (const auto& [name, signature] : g.dispatchers) {
                identifier(name); require(signature.size() <= 16, "GAME_DISPATCHER_ARITY");
                for (auto t : signature) require(t >= Type::Float && t <= Type::Transform, "GAME_TYPE");
            }
        }
    }
private:
    void validateNode(const Graph& g, const Function& f, const Node& n, const HostBindings& bindings) const {
        auto slot = [&](std::size_t i) {
            require(i < f.registers.size(), "GAME_REGISTER_RANGE"); return f.registers[i];
        };
        auto arity = [&](std::size_t size) { require(n.args.size() == size, "GAME_NODE_ARITY"); };
        auto target = [&](std::size_t i) { require(i == End || i < f.nodes.size(), "GAME_EDGE_RANGE"); };
        target(n.next);
        require(n.branches.size() <= 16 && n.args.size() <= 16, "GAME_NODE_PIN_BUDGET");
        for (auto i : n.args) (void)slot(i);
        for (auto i : n.branches) target(i);
        if (n.out != End) (void)slot(n.out);
        if (n.receiver != End) require(n.op == Op::Call && slot(n.receiver) == Type::Integer,
            "GAME_RECEIVER_TYPE");
        switch (n.op) {
            case Op::Constant:
                arity(0); game::validate(n.literal);
                require(slot(n.out) == type(n.literal), "GAME_CONSTANT_TYPE"); break;
            case Op::Read:
                arity(0); require(slot(n.out) == type(g.variables[variable(g, n.name)].initial),
                    "GAME_VARIABLE_TYPE"); break;
            case Op::Write:
                arity(1); require(slot(n.args[0]) == type(g.variables[variable(g, n.name)].initial),
                    "GAME_VARIABLE_TYPE"); break;
            case Op::Add: case Op::Subtract: case Op::Multiply: case Op::Less: case Op::Equal: {
                arity(2); auto a = slot(n.args[0]), b = slot(n.args[1]);
                require(a == b, "GAME_OPERAND_TYPE");
                require(n.op == Op::Equal || a == Type::Float || a == Type::Integer
                    || ((n.op == Op::Add || n.op == Op::Subtract) && a == Type::Vector),
                    "GAME_NUMERIC_TYPE");
                require(slot(n.out) == ((n.op == Op::Less || n.op == Op::Equal) ? Type::Boolean : a),
                    "GAME_RESULT_TYPE"); break;
            }
            case Op::Branch:
                arity(1); require(slot(n.args[0]) == Type::Boolean && n.branches.size() == 2,
                    "GAME_BRANCH_TYPE"); break;
            case Op::Sequence:
                arity(0); require(!n.branches.empty(), "GAME_SEQUENCE_EMPTY"); break;
            case Op::Call: {
                const auto& other = graph(n.graph.empty() ? g.id : n.graph);
                const auto& callee = function(other, n.name);
                require(other.id == g.id || callee.access == Access::Public, "GAME_PRIVATE_CALL");
                require(n.args.size() == callee.inputs.size(), "GAME_CALL_ARITY");
                for (std::size_t i = 0; i < n.args.size(); ++i)
                    require(slot(n.args[i]) == callee.inputs[i], "GAME_CALL_INPUT_TYPE");
                require(callee.output ? n.out != End && slot(n.out) == *callee.output : n.out == End,
                    "GAME_CALL_OUTPUT_TYPE");
                require(n.receiver != End || other.id == g.id, "GAME_CALL_RECEIVER_REQUIRED"); break;
            }
            case Op::Emit: {
                auto found = g.dispatchers.find(n.name);
                require(found != g.dispatchers.end(), "GAME_DISPATCHER_MISSING");
                require(n.args.size() == found->second.size(), "GAME_DISPATCHER_ARITY");
                for (std::size_t i = 0; i < n.args.size(); ++i)
                    require(slot(n.args[i]) == found->second[i], "GAME_DISPATCHER_TYPE");
                break;
            }
            case Op::HostCall: {
                const auto& binding = hostBinding(bindings, n.name);
                require(n.args.size() == binding.inputs.size(), "GAME_HOST_ARITY");
                for (std::size_t i = 0; i < n.args.size(); ++i)
                    require(slot(n.args[i]) == binding.inputs[i], "GAME_HOST_INPUT_TYPE");
                require(binding.output ? n.out != End && slot(n.out) == *binding.output : n.out == End,
                    "GAME_HOST_OUTPUT_TYPE");
                break;
            }
            case Op::Return:
                arity(f.output ? 1 : 0);
                if (f.output) require(slot(n.args[0]) == *f.output, "GAME_RETURN_TYPE");
                break;
            case Op::EndPath: arity(0); break;
            default: throw ContractError("GAME_OPCODE_UNKNOWN");
        }
    }
};

using InstanceId = int64_t; // Monotonic, never recycled. NOT an EntityID or a raw pointer.
enum class State { Created, Active, Faulted, Stopped };
struct Receipt final {
    bool accepted = false, stateChanged = false;
    std::string reason;
    std::size_t steps = 0;
    InstanceId instance = 0;
    std::string graph, function;
    std::size_t node = End;
    std::optional<Value> output;
    std::string diagnostic() const {
        return "OWNER=GameplayRuntime REASON_CODE=" + reason
            + " INPUT_STATE=instance:" + std::to_string(instance) + ";graph:" + graph
            + ";function:" + function + ";node:" + (node == End ? "NONE" : std::to_string(node))
            + " EXPECTED=TYPED_BOUNDED_EXECUTION ACTUAL="
            + (accepted ? "ACCEPTED" : stateChanged ? "REJECTED_STATE_MAY_HAVE_CHANGED" : "REJECTED")
            + " ACTION_TAKEN=" + (accepted ? "RETURN_RECEIPT" : "NO_AUTOMATIC_RETRY_INSPECT_INSTANCE");
    }
};

class Runtime final {
public:
    explicit Runtime(Program program, HostBindings bindings = {})
        : mProgram(std::move(program)), mHostBindings(std::move(bindings)) { mProgram.validate(mHostBindings); }
    InstanceId create(const std::string& graphId) {
        identifier(graphId);
        require(mInstances.size() < 256 && mNextId < std::numeric_limits<int64_t>::max(),
            "GAME_INSTANCE_BUDGET");
        const auto& graph = mProgram.graph(graphId);
        Instance instance; instance.graph = &graph;
        for (const auto& variable : graph.variables) instance.values.push_back(variable.initial);
        const auto id = ++mNextId;
        mInstances.emplace(id, std::move(instance));
        return id;
    }
    bool destroy(InstanceId id) { removeSubscriptions(id); return mInstances.erase(id) != 0; }
    State state(InstanceId id) const { return instance(id).state; }
    Value readPublic(InstanceId id, const std::string& name) const {
        identifier(name);
        const auto& value = instance(id);
        const auto index = Program::variable(*value.graph, name);
        require(value.graph->variables[index].access == Access::Public, "GAME_PRIVATE_VARIABLE");
        return value.values[index];
    }
    Receipt configure(InstanceId id, const std::string& name, Value initial) {
        return configureValue(id, name, std::move(initial), false, false);
    }
    // Cold editor snapshot only; not a runtime debugger or per-frame mirror.
    std::vector<InstanceProperty> instanceProperties(InstanceId id) const {
        const auto& value = instance(id);
        require(value.state == State::Created, "GAME_VARIABLE_CONFIG_STATE");
        std::vector<InstanceProperty> result;
        for (std::size_t i = 0; i < value.graph->variables.size(); ++i) {
            const auto& variable = value.graph->variables[i];
            if (variable.instanceEditable)
                result.push_back({variable.name, variable.initial, value.values[i],
                    !(value.values[i] == variable.initial)});
        }
        return result;
    }
    Receipt configureInstance(InstanceId id, const std::string& name, Value initial) {
        return configureValue(id, name, std::move(initial), true, false);
    }
    Receipt resetInstance(InstanceId id, const std::string& name) {
        return configureValue(id, name, false, true, true);
    }
private:
    Receipt configureValue(InstanceId id, const std::string& name, Value initial,
                           bool editor, bool reset) {
        return run([&](Context& context) {
            context.instance = id; identifier(name);
            auto& value = instance(id); context.graph = value.graph->id;
            context.function = editor ? "CONFIGURE_INSTANCE_PROPERTY" : "CONFIGURE_PUBLIC_VARIABLE";
            require(value.state == State::Created, "GAME_VARIABLE_CONFIG_STATE");
            const auto index = Program::variable(*value.graph, name);
            const auto& variable = value.graph->variables[index];
            if (editor) require(variable.instanceEditable, "GAME_VARIABLE_NOT_INSTANCE_EDITABLE");
            else require(variable.access == Access::Public, "GAME_PRIVATE_VARIABLE");
            if (reset) initial = variable.initial;
            game::validate(initial);
            require(type(initial) == type(value.graph->variables[index].initial), "GAME_VARIABLE_TYPE");
            if (value.values[index] == initial) return;
            value.values[index] = std::move(initial); context.changed = true;
        });
    }
public:
    Receipt start(InstanceId id) {
        return startAll({id});
    }
    Receipt startAll(const std::vector<InstanceId>& ids) {
        return run([&](Context& context) {
            require(!ids.empty() && ids.size() <= 256, "GAME_START_GROUP_BUDGET");
            std::set<InstanceId> unique;
            // Validate the ENTIRE group before changing any lifecycle state.
            for (auto id : ids) {
                context.instance = id;
                require(unique.insert(id).second, "GAME_START_GROUP_DUPLICATE");
                require(instance(id).state == State::Created, "GAME_BEGINPLAY_ONCE");
            }
            context.touched = ids;
            for (auto id : ids) instance(id).state = State::Active;
            context.changed = true;
            // All peers now exist/are active; BeginPlay is delivered in explicit host order.
            // A failure faults the entire activated group, with no promise to undo writes.
            for (auto id : ids)
                if (instance(id).graph->events.count("BeginPlay")) event(id, "BeginPlay", {}, context);
        });
    }
    Receipt stop(InstanceId id) {
        return run([&](Context& context) {
            context.instance = id;
            auto& value = instance(id);
            require(value.state == State::Active || value.state == State::Faulted, "GAME_STOP_STATE");
            value.state = State::Stopped; context.changed = true;
            removeSubscriptions(id);
        });
    }
    Receipt send(InstanceId id, const std::string& eventName, const std::vector<Value>& args = {}) {
        return run([&](Context& context) {
            require(eventName != "BeginPlay" && eventName != "Tick", "GAME_LIFECYCLE_HOST_ONLY");
            event(id, eventName, args, context);
        });
    }
    Receipt call(InstanceId id, const std::string& name, const std::vector<Value>& args = {}) {
        std::optional<Value> output;
        auto result = run([&](Context& context) {
            context.instance = id;
            identifier(name);
            auto& value = instance(id);
            context.graph = value.graph->id; context.function = name;
            const auto& target = Program::function(*value.graph, name);
            require(target.access == Access::Public, "GAME_PRIVATE_CALL");
            output = execute(id, target, args, context);
        });
        if (result.accepted) result.output = std::move(output);
        return result;
    }
    Receipt tick(InstanceId id, double seconds) {
        return run([&](Context& context) {
            context.instance = id;
            require(std::isfinite(seconds) && seconds >= 0, "GAME_TIMESTEP_INVALID");
            auto& value = instance(id);
            require(value.state == State::Active, "GAME_EVENT_NOT_ACTIVE");
            if (value.graph->events.count("Tick")) event(id, "Tick", {seconds}, context);
        });
    }
    int64_t subscribe(InstanceId source, const std::string& dispatcher,
                      InstanceId receiver, const std::string& eventName) {
        identifier(dispatcher); identifier(eventName);
        const auto& from = instance(source); const auto& to = instance(receiver);
        require((from.state == State::Created || from.state == State::Active)
            && (to.state == State::Created || to.state == State::Active), "GAME_SUBSCRIPTION_NOT_ACTIVE");
        auto signature = from.graph->dispatchers.find(dispatcher);
        require(signature != from.graph->dispatchers.end(), "GAME_DISPATCHER_MISSING");
        auto binding = to.graph->events.find(eventName);
        require(binding != to.graph->events.end() && eventName != "BeginPlay" && eventName != "Tick",
            "GAME_SUBSCRIPTION_EVENT");
        require(Program::function(*to.graph, binding->second).inputs == signature->second,
            "GAME_SUBSCRIPTION_TYPE");
        for (const auto& existing : mSubscriptions)
            require(existing.source != source || existing.receiver != receiver
                || existing.dispatcher != dispatcher || existing.event != eventName,
                "GAME_SUBSCRIPTION_DUPLICATE");
        require(mSubscriptions.size() < 1024 && mNextSubscription < std::numeric_limits<int64_t>::max(),
            "GAME_SUBSCRIPTION_BUDGET");
        const auto id = ++mNextSubscription;
        mSubscriptions.push_back({id, source, receiver, dispatcher, eventName});
        return id;
    }
    bool unsubscribe(int64_t token) {
        auto found = std::find_if(mSubscriptions.begin(), mSubscriptions.end(),
            [&](const Subscription& value) { return value.id == token; });
        if (found == mSubscriptions.end()) return false;
        mSubscriptions.erase(found); return true;
    }
    Runtime(const Runtime&) = delete;
    Runtime& operator=(const Runtime&) = delete;
    Runtime(Runtime&&) = delete; // Instance graph pointers refer into this immutable Program.
    Runtime& operator=(Runtime&&) = delete;
private:
    struct Instance { const Graph* graph = nullptr; std::vector<Value> values; State state = State::Created; };
    struct Context {
        std::size_t steps = 0, depth = 0; bool changed = false;
        std::vector<InstanceId> touched;
        InstanceId instance = 0; std::string graph, function; std::size_t node = End;
    };
    struct Subscription { int64_t id; InstanceId source, receiver; std::string dispatcher, event; };
    Program mProgram;
    HostBindings mHostBindings;
    std::map<InstanceId, Instance> mInstances;
    InstanceId mNextId = 0;
    int64_t mNextSubscription = 0;
    std::vector<Subscription> mSubscriptions;

    void removeSubscriptions(InstanceId id) {
        mSubscriptions.erase(std::remove_if(mSubscriptions.begin(), mSubscriptions.end(),
            [&](const Subscription& s) { return s.source == id || s.receiver == id; }), mSubscriptions.end());
    }

    Instance& instance(InstanceId id) {
        auto at = mInstances.find(id); require(at != mInstances.end(), "GAME_INSTANCE_STALE"); return at->second;
    }
    const Instance& instance(InstanceId id) const {
        auto at = mInstances.find(id); require(at != mInstances.end(), "GAME_INSTANCE_STALE"); return at->second;
    }
    template<class Action> Receipt run(Action action) {
        Context context;
        auto receipt = [&](bool accepted, const std::string& reason) {
            return Receipt{accepted, context.changed, reason, context.steps,
                context.instance, context.graph, context.function, context.node, {}};
        };
        try { action(context); return receipt(true, "GAME_EXECUTED"); }
        catch (const ContractError& error) {
            // Execution faults stop participants. Completed variable writes are NOT rolled back.
            for (auto id : context.touched) {
                auto& value = instance(id);
                if (value.state == State::Active) { value.state = State::Faulted; context.changed = true; }
                removeSubscriptions(id);
            }
            return receipt(false, error.code);
        }
    }
    void event(InstanceId id, const std::string& name, const std::vector<Value>& args, Context& context) {
        context.instance = id;
        identifier(name);
        auto& value = instance(id);
        context.graph = value.graph->id; context.function = name;
        context.node = End;
        require(value.state == State::Active, "GAME_EVENT_NOT_ACTIVE");
        auto found = value.graph->events.find(name);
        require(found != value.graph->events.end(), "GAME_EVENT_MISSING");
        execute(id, Program::function(*value.graph, found->second), args, context);
    }
    std::optional<Value> execute(InstanceId id, const Function& function,
                                 const std::vector<Value>& args, Context& context) {
        auto& value = instance(id);
        context.instance = id; context.graph = value.graph->id; context.function = function.name;
        context.node = End;
        require(value.state == State::Active, "GAME_CALL_NOT_ACTIVE");
        require(args.size() == function.inputs.size(), "GAME_ARGUMENT_ARITY");
        for (std::size_t i = 0; i < args.size(); ++i) {
            require(type(args[i]) == function.inputs[i], "GAME_ARGUMENT_TYPE"); game::validate(args[i]);
        }
        require(++context.depth <= 16, "GAME_CALL_DEPTH_BUDGET");
        if (std::find(context.touched.begin(), context.touched.end(), id) == context.touched.end())
            context.touched.push_back(id);
        std::vector<std::optional<Value>> registers(function.registers.size());
        for (std::size_t i = 0; i < args.size(); ++i) registers[i] = args[i];
        auto read = [&](std::size_t slot) -> const Value& {
            require(slot < registers.size() && registers[slot].has_value(), "GAME_READ_UNINITIALIZED");
            return *registers[slot];
        };
        auto write = [&](std::size_t slot, Value result) {
            game::validate(result); require(type(result) == function.registers[slot], "GAME_RESULT_TYPE");
            registers[slot] = std::move(result);
        };
        std::vector<std::size_t> pending;
        std::size_t pc = 0;
        for (;;) {
            if (pc == End) {
                if (pending.empty()) {
                    require(!function.output, "GAME_RETURN_MISSING");
                    --context.depth; return {};
                }
                pc = pending.back(); pending.pop_back(); continue;
            }
            context.instance = id; context.graph = value.graph->id; context.function = function.name;
            context.node = pc;
            require(++context.steps <= 10000, "GAME_STEP_BUDGET");
            const auto& n = function.nodes[pc];
            pc = n.next;
            switch (n.op) {
                case Op::Constant: write(n.out, n.literal); break;
                case Op::Read: write(n.out, value.values[Program::variable(*value.graph, n.name)]); break;
                case Op::Write:
                    value.values[Program::variable(*value.graph, n.name)] = read(n.args[0]);
                    context.changed = true; break;
                case Op::Add: case Op::Subtract: case Op::Multiply:
                case Op::Less: case Op::Equal:
                    write(n.out, numeric(n.op, read(n.args[0]), read(n.args[1]))); break;
                case Op::Branch:
                    pc = n.branches[std::get<bool>(read(n.args[0])) ? 0 : 1]; break;
                case Op::Sequence:
                    require(pending.size() + n.branches.size() <= 64, "GAME_SEQUENCE_DEPTH_BUDGET");
                    pending.push_back(pc);
                    for (std::size_t i = n.branches.size(); i > 1; --i) pending.push_back(n.branches[i-1]);
                    pc = n.branches[0]; break;
                case Op::Call: {
                    auto receiver = n.receiver == End ? id : std::get<int64_t>(read(n.receiver));
                    auto& other = instance(receiver);
                    require(other.graph->id == (n.graph.empty() ? value.graph->id : n.graph),
                        "GAME_RECEIVER_GRAPH_MISMATCH");
                    const auto& target = Program::function(*other.graph, n.name);
                    require(other.graph == value.graph || target.access == Access::Public, "GAME_PRIVATE_CALL");
                    std::vector<Value> arguments;
                    for (auto slot : n.args) arguments.push_back(read(slot));
                    auto result = execute(receiver, target, arguments, context);
                    if (result) write(n.out, std::move(*result));
                    break;
                }
                case Op::Emit: {
                    std::vector<Value> arguments;
                    for (auto slot : n.args) arguments.push_back(read(slot));
                    // Stable insertion order. Runtime execution cannot edit subscriptions or destroy
                    // instances; the serial host can do so only between dispatches.
                    for (const auto& subscription : mSubscriptions)
                        if (subscription.source == id && subscription.dispatcher == n.name)
                            event(subscription.receiver, subscription.event, arguments, context);
                    break;
                }
                case Op::HostCall: {
                    const auto& binding = hostBinding(mHostBindings, n.name);
                    std::vector<Value> arguments;
                    for (auto slot : n.args) arguments.push_back(read(slot));
                    HostResult returned{false, {}, "HOST_EXCEPTION"};
                    try { returned = binding.invoke(arguments); }
                    catch (const std::exception&) { throw ContractError("GAME_HOST_EXCEPTION:" + binding.owner); }
                    if (!returned.accepted) {
                        identifier(returned.reason);
                        throw ContractError("GAME_HOST_REJECTED:" + binding.owner + ":" + returned.reason);
                    }
                    require(returned.output.has_value() == binding.output.has_value(), "GAME_HOST_RETURN_ARITY");
                    if (returned.output) write(n.out, std::move(*returned.output));
                    break;
                }
                case Op::Return: {
                    std::optional<Value> result;
                    if (function.output) result = read(n.args[0]);
                    --context.depth; return result;
                }
                case Op::EndPath: pc = End; break;
                default: throw ContractError("GAME_OPCODE_UNKNOWN");
            }
        }
    }
    static Value numeric(Op op, const Value& left, const Value& right) {
        if (op == Op::Equal) return left == right;
        if (const auto* a = std::get_if<double>(&left)) {
            double b = std::get<double>(right);
            if (op == Op::Less) return *a < b;
            double result = op == Op::Add ? *a + b : op == Op::Subtract ? *a - b : *a * b;
            require(std::isfinite(result), "GAME_FLOAT_OVERFLOW"); return result;
        }
        if (const auto* a = std::get_if<int64_t>(&left)) {
            int64_t b = std::get<int64_t>(right), result = 0;
            if (op == Op::Less) return *a < b;
            bool overflow = op == Op::Add ? __builtin_add_overflow(*a, b, &result)
                : op == Op::Subtract ? __builtin_sub_overflow(*a, b, &result)
                                    : __builtin_mul_overflow(*a, b, &result);
            require(!overflow, "GAME_INTEGER_OVERFLOW"); return result;
        }
        Vector result, a = std::get<Vector>(left), b = std::get<Vector>(right);
        for (unsigned i = 0; i < 3; ++i)
            result.xyz[i] = op == Op::Add ? a.xyz[i] + b.xyz[i] : a.xyz[i] - b.xyz[i];
        game::validate(result); return result;
    }
};
} // namespace solum::creator::game
