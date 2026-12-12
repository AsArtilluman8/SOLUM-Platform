#pragma once
// Replayable mesh recipe (solum.anvil.mesh_recipe v1): base primitive + ordered edit ops + modifier stack.
// The recipe, not baked vertices, is the editable source: the same JSON is produced by UI, graph and MCP.
// Faces are chosen by geometric queries (normal + region), which survive edits earlier in the history
// better than raw indices; raw indices are still accepted for exact replays.
#include "SolumAnvilEditMesh.h"
#include "SolumCreatorContract.h"
#include <algorithm>
#include <chrono>

namespace solum::creator::anvil {
namespace em = solum::creator::editmesh;
using em::operator+;
using em::operator-;
using em::operator*;

constexpr std::size_t MaxRecipeOps = 256;

inline double num(const Json& v, double lo, double hi, const char* code) {
    require(v.IsNumber(), code);
    const double x = v.GetDouble();
    require(std::isfinite(x) && x >= lo && x <= hi, code);
    return x;
}
inline unsigned uint(const Json& v, unsigned lo, unsigned hi, const char* code) {
    require(v.IsUint() && v.GetUint() >= lo && v.GetUint() <= hi, code);
    return v.GetUint();
}
inline em::Vec3 vec3(const Json& v, double lim, const char* code) {
    require(v.IsArray() && v.Size() == 3, code);
    return {num(v[0], -lim, lim, code), num(v[1], -lim, lim, code), num(v[2], -lim, lim, code)};
}
inline bool has(const Json& o, const char* k) { return o.HasMember(k); }

// {"indices":[..]} | {"normal":[x,y,z],"min_dot":0.9?,"box":{"min":[..],"max":[..]}?}
inline std::vector<std::uint32_t> selectFaces(const em::Mesh& m, const Json& s) {
    require(s.IsObject(), "RECIPE_SELECTOR");
    std::vector<std::uint32_t> out;
    if (has(s, "indices")) {
        fields(s, {"indices"});
        require(s["indices"].IsArray() && s["indices"].Size() <= em::MaxFaces, "RECIPE_SELECTOR");
        for (const auto& i : s["indices"].GetArray()) out.push_back(uint(i, 0, UINT32_MAX - 1, "RECIPE_SELECTOR"));
        return out;
    }
    if (has(s, "normal") && has(s, "box") && has(s, "min_dot")) fields(s, {"normal", "min_dot", "box"});
    else if (has(s, "normal") && has(s, "box")) fields(s, {"normal", "box"});
    else if (has(s, "normal") && has(s, "min_dot")) fields(s, {"normal", "min_dot"});
    else if (has(s, "normal")) fields(s, {"normal"});
    else fields(s, {"box"});
    em::Vec3 n{0, 0, 0}, lo{-1e9, -1e9, -1e9}, hi{1e9, 1e9, 1e9};
    double minDot = 0.9;
    const bool useNormal = has(s, "normal");
    if (useNormal) {
        n = em::normalized(vec3(s["normal"], 1e3, "RECIPE_SELECTOR_NORMAL"));
        require(em::length(n) > .5, "RECIPE_SELECTOR_NORMAL");
    }
    if (has(s, "min_dot")) minDot = num(s["min_dot"], -1, 1, "RECIPE_SELECTOR_MIN_DOT");
    if (has(s, "box")) {
        const auto& b = s["box"];
        require(b.IsObject(), "RECIPE_SELECTOR_BOX");
        fields(b, {"min", "max"});
        lo = vec3(b["min"], 1e5, "RECIPE_SELECTOR_BOX");
        hi = vec3(b["max"], 1e5, "RECIPE_SELECTOR_BOX");
    }
    for (std::uint32_t i = 0; i < m.faces.size(); ++i) {
        if (useNormal && em::dot(em::faceNormal(m, m.faces[i]), n) < minDot) continue;
        const auto c = em::faceCenter(m, m.faces[i]);
        bool in = true;
        for (int k = 0; k < 3; ++k) in = in && c[k] >= lo[k] && c[k] <= hi[k];
        if (in) out.push_back(i);
    }
    return out;
}

// {"pairs":[[a,b],..]} | {"min_angle":deg,"box"?:{"min":[..],"max":[..]}} (edge midpoint inside box)
inline em::EdgeList selectEdges(const em::Mesh& m, const Json& s) {
    require(s.IsObject(), "RECIPE_EDGE_SELECTOR");
    em::EdgeList out;
    if (has(s, "pairs")) {
        fields(s, {"pairs"});
        require(s["pairs"].IsArray() && s["pairs"].Size() <= em::MaxFaces, "RECIPE_EDGE_SELECTOR");
        for (const auto& p : s["pairs"].GetArray()) {
            require(p.IsArray() && p.Size() == 2, "RECIPE_EDGE_SELECTOR");
            out.push_back({uint(p[0], 0, UINT32_MAX - 1, "RECIPE_EDGE_SELECTOR"), uint(p[1], 0, UINT32_MAX - 1, "RECIPE_EDGE_SELECTOR")});
        }
        return out;
    }
    has(s, "box") ? fields(s, {"min_angle", "box"}) : fields(s, {"min_angle"});
    const double deg = num(s["min_angle"], 1, 179, "RECIPE_EDGE_ANGLE");
    em::Vec3 lo{-1e9, -1e9, -1e9}, hi{1e9, 1e9, 1e9};
    if (has(s, "box")) {
        const auto& b = s["box"];
        require(b.IsObject(), "RECIPE_SELECTOR_BOX");
        fields(b, {"min", "max"});
        lo = vec3(b["min"], 1e5, "RECIPE_SELECTOR_BOX");
        hi = vec3(b["max"], 1e5, "RECIPE_SELECTOR_BOX");
    }
    for (const auto& e : em::edgesByAngle(m, deg)) {
        const auto c = (m.verts[e.first] + m.verts[e.second]) * 0.5;
        bool in = true;
        for (int k = 0; k < 3; ++k) in = in && c[k] >= lo[k] && c[k] <= hi[k];
        if (in) out.push_back(e);
    }
    return out;
}

// Edge spanning coordinate `at` along `axis` (first in face order): loop cut anchor by geometry.
inline std::pair<std::uint32_t, std::uint32_t> edgeAcross(const em::Mesh& m, int axis, double at, double& t) {
    for (const auto& f : m.faces)
        for (std::size_t i = 0; i < f.v.size(); ++i) {
            auto a = f.v[i], b = f.v[(i + 1) % f.v.size()];
            const auto d = em::normalized(m.verts[b] - m.verts[a]);
            if (std::abs(std::abs(d[axis]) - 1) > 1e-6) continue;
            if (m.verts[a][axis] > m.verts[b][axis]) std::swap(a, b);
            if (m.verts[a][axis] < at - 1e-9 && m.verts[b][axis] > at + 1e-9) {
                t = (at - m.verts[a][axis]) / (m.verts[b][axis] - m.verts[a][axis]);
                return {a, b};
            }
        }
    require(false, "RECIPE_LOOPCUT_NO_EDGE_AT");
    return {0, 0};
}

inline void creaseByAngle(em::Mesh& m, double degrees) {
    std::unordered_map<std::uint64_t, std::vector<std::uint32_t>> ef;
    for (std::uint32_t fi = 0; fi < m.faces.size(); ++fi) {
        const auto& v = m.faces[fi].v;
        for (std::size_t i = 0; i < v.size(); ++i) ef[em::edgeKey(v[i], v[(i + 1) % v.size()])].push_back(fi);
    }
    const double c = std::cos(degrees * em::kPi / 180);
    for (const auto& [k, fs] : ef)
        if (fs.size() == 2 && em::dot(em::faceNormal(m, m.faces[fs[0]]), em::faceNormal(m, m.faces[fs[1]])) < c)
            m.sharp.insert(k);
}

inline em::Mesh baseMesh(const Json& b) {
    require(b.IsObject() && has(b, "primitive"), "RECIPE_BASE");
    const auto kind = string(b["primitive"], 3, 16);
    if (kind == "box") {
        fields(b, {"primitive", "size", "center"});
        return em::box(vec3(b["size"], 1000, "RECIPE_BOX_SIZE"), vec3(b["center"], 1e5, "RECIPE_CENTER"));
    }
    if (kind == "cylinder") {
        fields(b, {"primitive", "radius", "height", "segments", "base"});
        return em::cylinder(num(b["radius"], 1e-4, 1000, "RECIPE_CYLINDER"), num(b["height"], 1e-4, 1000, "RECIPE_CYLINDER"),
                            uint(b["segments"], 3, 256, "RECIPE_CYLINDER"), vec3(b["base"], 1e5, "RECIPE_CENTER"));
    }
    if (kind == "grid") {
        fields(b, {"primitive", "size", "divisions", "center"});
        require(b["size"].IsArray() && b["size"].Size() == 2 && b["divisions"].IsArray() && b["divisions"].Size() == 2,
                "RECIPE_GRID");
        return em::grid(num(b["size"][0], 1e-4, 1000, "RECIPE_GRID"), num(b["size"][1], 1e-4, 1000, "RECIPE_GRID"),
                        uint(b["divisions"][0], 1, 256, "RECIPE_GRID"), uint(b["divisions"][1], 1, 256, "RECIPE_GRID"),
                        vec3(b["center"], 1e5, "RECIPE_CENTER"));
    }
    require(false, "RECIPE_PRIMITIVE_UNSUPPORTED");
    return {};
}

inline em::Modifier modifier(const Json& o) {
    require(o.IsObject() && has(o, "kind"), "RECIPE_MODIFIER");
    em::Modifier md;
    const auto kind = string(o["kind"], 4, 16);
    const bool en = has(o, "enabled");
    if (en) {
        require(o["enabled"].IsBool(), "RECIPE_MODIFIER");
        md.enabled = o["enabled"].GetBool();
    }
    if (kind == "mirror") {
        en ? fields(o, {"kind", "axis", "enabled"}) : fields(o, {"kind", "axis"});
        md.kind = em::Modifier::Kind::Mirror;
        md.axis = int(uint(o["axis"], 0, 2, "RECIPE_MIRROR_AXIS"));
    } else if (kind == "array") {
        en ? fields(o, {"kind", "count", "offset", "enabled"}) : fields(o, {"kind", "count", "offset"});
        md.kind = em::Modifier::Kind::Array;
        md.count = uint(o["count"], 1, 1024, "RECIPE_ARRAY_COUNT");
        md.offset = vec3(o["offset"], 1000, "RECIPE_ARRAY_OFFSET");
    } else if (kind == "array_path") {
        en ? fields(o, {"kind", "path", "count", "spacing", "closed", "enabled"})
           : fields(o, {"kind", "path", "count", "spacing", "closed"});
        md.kind = em::Modifier::Kind::ArrayPath;
        require(o["path"].IsArray() && o["path"].Size() >= 2 && o["path"].Size() <= 4096, "RECIPE_PATH");
        for (const auto& p : o["path"].GetArray()) md.path.push_back(vec3(p, 1e5, "RECIPE_PATH"));
        md.count = uint(o["count"], 0, 4096, "RECIPE_ARRAY_COUNT");
        md.spacing = num(o["spacing"], 0, 1000, "RECIPE_PATH_SPACING");
        require(md.count > 0 || md.spacing > 0, "RECIPE_ARRAY_COUNT");
        require(o["closed"].IsBool(), "RECIPE_PATH");
        md.closed = o["closed"].GetBool();
    } else if (kind == "solidify") {
        en ? fields(o, {"kind", "thickness", "enabled"}) : fields(o, {"kind", "thickness"});
        md.kind = em::Modifier::Kind::Solidify;
        md.amount = num(o["thickness"], -10, 10, "RECIPE_SOLIDIFY");
    } else if (kind == "subdivide") {
        en ? fields(o, {"kind", "levels", "enabled"}) : fields(o, {"kind", "levels"});
        md.kind = em::Modifier::Kind::Subdivide;
        md.levels = uint(o["levels"], 1, 4, "RECIPE_SUBDIVIDE_LEVELS");
    } else if (kind == "boolean") {
        en ? fields(o, {"kind", "operation", "operand", "enabled"}) : fields(o, {"kind", "operation", "operand"});
        md.kind = em::Modifier::Kind::Boolean;
        const auto op = string(o["operation"], 5, 12);
        if (op == "union") md.booleanOp = em::BooleanOp::Union;
        else if (op == "difference") md.booleanOp = em::BooleanOp::Difference;
        else if (op == "intersection") md.booleanOp = em::BooleanOp::Intersection;
        else require(false, "RECIPE_BOOLEAN_OPERATION");
        const auto& operand = o["operand"];
        require(operand.IsObject() && has(operand, "primitive"), "RECIPE_BOOLEAN_OPERAND");
        const auto primitive = string(operand["primitive"], 3, 16);
        require(primitive == "box" || primitive == "cylinder", "RECIPE_BOOLEAN_OPERAND");
        try { md.operand = baseMesh(operand); }
        catch (const std::invalid_argument& e) { throw ContractError(std::string(e.what()) + "_OPERAND"); }
    } else if (kind == "weld") {
        en ? fields(o, {"kind", "distance", "enabled"}) : fields(o, {"kind", "distance"});
        md.kind = em::Modifier::Kind::Weld;
        md.amount = num(o["distance"], 1e-6, 1, "RECIPE_WELD");
    } else {
        require(false, "RECIPE_MODIFIER_UNSUPPORTED");
    }
    return md;
}

struct RecipeResult {
    em::Mesh source, evaluated;
    std::vector<std::pair<std::string, std::size_t>> selected;  // op label -> faces matched (agent feedback)
    double ms = 0;
};

// Applies ops in order; on failure the error names the op index so an agent can fix that step.
inline RecipeResult evalRecipe(const Json& r) {
    const auto t0 = std::chrono::steady_clock::now();
    require(r.IsObject(), "RECIPE_TYPE");
    fields(r, {"schema", "version", "base", "ops", "modifiers"});
    require(string(r["schema"], 1, 64) == "solum.anvil.mesh_recipe", "RECIPE_SCHEMA");
    require(r["version"].IsUint() && r["version"].GetUint() == 1, "RECIPE_VERSION");
    require(r["ops"].IsArray() && r["ops"].Size() <= MaxRecipeOps, "RECIPE_OPS");
    require(r["modifiers"].IsArray() && r["modifiers"].Size() <= 32, "RECIPE_MODIFIERS");
    RecipeResult out;
    em::Mesh m;
    try {
        m = baseMesh(r["base"]);
    } catch (const std::invalid_argument& e) {
        throw ContractError(std::string(e.what()) + "_BASE");
    }
    std::size_t index = 0;
    for (const auto& op : r["ops"].GetArray()) {
        require(op.IsObject() && has(op, "op"), "RECIPE_OP");
        const auto name = string(op["op"], 3, 24);
        const std::string label = std::to_string(index) + ":" + name;
        try {
#ifdef SOLUM_ANVIL_BENCH
            const auto started = em::benchmarkClock();
#endif
            if (name == "extrude") {
                fields(op, {"op", "faces", "distance", "individual"});
                const auto sel = selectFaces(m, op["faces"]);
                out.selected.push_back({label, sel.size()});
                require(op["individual"].IsBool(), "RECIPE_OP");
                const double d = num(op["distance"], -1000, 1000, "EDITMESH_EXTRUDE_DISTANCE");
                if (op["individual"].GetBool()) {
                    em::checkFaces(m, sel);
                    for (auto f : sel) em::extrudeRegion(m, {f}, d);
                } else {
                    em::extrudeRegion(m, sel, d);
                }
            } else if (name == "inset") {
                fields(op, {"op", "faces", "amount"});
                const auto sel = selectFaces(m, op["faces"]);
                out.selected.push_back({label, sel.size()});
                em::insetFaces(m, sel, num(op["amount"], 0, 100, "EDITMESH_INSET_AMOUNT"));
            } else if (name == "bevel") {
                fields(op, {"op", "edges", "width", "segments"});
                const auto sel = selectEdges(m, op["edges"]);
                out.selected.push_back({label, sel.size()});
                em::bevelEdges(m, sel, num(op["width"], 0, 100, "EDITMESH_BEVEL_WIDTH"),
                               uint(op["segments"], 1, 16, "EDITMESH_BEVEL_SEGMENTS"));
            } else if (name == "loop_cut") {
                fields(op, {"op", "axis", "at"});
                double t = 0;
                const auto [a, b] = edgeAcross(m, int(uint(op["axis"], 0, 2, "RECIPE_AXIS")), num(op["at"], -1e5, 1e5, "RECIPE_AT"), t);
                em::loopCut(m, a, b, t);
            } else if (name == "subdivide") {
                fields(op, {"op", "levels"});
                em::subdivide(m, uint(op["levels"], 1, 4, "EDITMESH_SUBDIVIDE_LEVELS"));
            } else if (name == "crease_by_angle") {
                fields(op, {"op", "degrees"});
                creaseByAngle(m, num(op["degrees"], 1, 179, "RECIPE_CREASE_ANGLE"));
            } else if (name == "assign_group") {
                fields(op, {"op", "faces", "group"});
                const auto sel = selectFaces(m, op["faces"]);
                out.selected.push_back({label, sel.size()});
                em::checkFaces(m, sel);
                const auto g = uint(op["group"], 0, 63, "RECIPE_GROUP");
                for (auto f : sel) m.faces[f].group = g;
            } else if (name == "weld") {
                fields(op, {"op", "distance"});
                em::weld(m, num(op["distance"], 1e-6, 1, "EDITMESH_WELD_DISTANCE"));
            } else if (name == "bisect") {  // plane: dot(normal, p) = offset; positive = side the normal points to
                fields(op, {"op", "normal", "offset", "keep"});
                const auto keep = string(op["keep"], 4, 8);
                require(keep == "both" || keep == "positive" || keep == "negative", "EDITMESH_BISECT_KEEP");
                const auto split = em::bisect(m, vec3(op["normal"], 1e3, "EDITMESH_BISECT_PLANE"),
                                              num(op["offset"], -1e5, 1e5, "EDITMESH_BISECT_PLANE"),
                                              keep == "both"       ? em::BisectKeep::Both
                                              : keep == "positive" ? em::BisectKeep::Positive
                                                                   : em::BisectKeep::Negative);
                out.selected.push_back({label, split});
            } else if (name == "delete_faces") {
                fields(op, {"op", "faces"});
                const auto sel = selectFaces(m, op["faces"]);
                out.selected.push_back({label, sel.size()});
                em::deleteFaces(m, sel);
            } else if (name == "fill_holes") {
                fields(op, {"op"});
                out.selected.push_back({label, em::fillHoles(m)});
            } else if (name == "uv_project") {  // basic planar UV: chart axis 0/1/2 = X/Y/Z, -1 = own normal
                fields(op, {"op", "faces", "axis"});
                const auto sel = selectFaces(m, op["faces"]);
                out.selected.push_back({label, sel.size()});
                em::checkFaces(m, sel);
                require(op["axis"].IsInt() && op["axis"].GetInt() >= -1 && op["axis"].GetInt() <= 2, "RECIPE_UV_AXIS");
                for (auto f : sel) m.faces[f].uvAxis = std::int8_t(op["axis"].GetInt());
            } else {
                require(false, "RECIPE_OP_UNSUPPORTED");
            }
#ifdef SOLUM_ANVIL_BENCH
            em::benchmarkStep("operation", label, started, m);
#endif
        } catch (const std::invalid_argument& e) {  // edit-mesh core code -> contract code naming the step
            throw ContractError(std::string(e.what()) + "_OP" + std::to_string(index));
        } catch (const ContractError& e) {
            throw ContractError(e.code + "_OP" + std::to_string(index));
        }
        ++index;
    }
    std::vector<em::Modifier> stack;
    for (const auto& md : r["modifiers"].GetArray()) stack.push_back(modifier(md));
    out.source = m;
    try {
        out.evaluated = em::evaluate(m, stack);
    } catch (const std::invalid_argument& e) {
        throw ContractError(std::string(e.what()) + "_MODIFIERS");
    }
    out.ms = std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now() - t0).count();
    return out;
}

// One current recipe, shared by every caller; history holds only validated revisions.
// Zero-based indices: add inserts before index (size appends); move's `to` is
// the final index after removal. A same-index move is a no-op, not an undo step.
class RecipeEdits {
public:
    static constexpr unsigned MaxHistory = 32;
    static constexpr unsigned MaxActions = 64;
    static constexpr std::size_t MaxBytes = 1024 * 1024;

    explicit RecipeEdits(const Json& recipe) {
        encodeRecipe(recipe);
        evalRecipe(recipe);
        static_cast<Json&>(current_) = ownedCopy(recipe, current_.GetAllocator());
    }

    const Json& recipe() const { return current_; }
    std::string encode() const { return encodeRecipe(current_); }
    // Counts accepted changes (edits, undo, redo) since open; a rejected action leaves it unchanged.
    std::uint64_t revision() const { return revision_; }

    void apply(const Json& action) {
        require(action.IsObject() && has(action, "action"), "RECIPE_EDIT_ACTION");
        const auto kind = string(action["action"], 3, 8);
        if (kind == "undo" || kind == "redo") {
            fields(action, {"action"});
            if (kind == "undo") restore(undo_, redo_, "RECIPE_UNDO_EMPTY");
            else restore(redo_, undo_, "RECIPE_REDO_EMPTY");
            ++revision_;
            return;
        }
        if (kind == "add") fields(action, {"action", "target", "index", "value"});
        else if (kind == "remove") fields(action, {"action", "target", "index"});
        else if (kind == "enable") fields(action, {"action", "target", "index", "enabled"});
        else if (kind == "move") fields(action, {"action", "target", "index", "to"});
        else require(false, "RECIPE_EDIT_ACTION");
        const auto target = string(action["target"], 3, 9);
        require(target == "ops" || target == "modifiers", "RECIPE_EDIT_TARGET");
        if (kind == "enable") require(target == "modifiers" && action["enabled"].IsBool(), "RECIPE_MODIFIER");
        const auto size = current_[target.c_str()].Size();
        const bool insert = kind == "add";
        require(insert || size > 0, "RECIPE_EDIT_INDEX");
        const auto index = uint(action["index"], 0, insert ? size : size - 1, "RECIPE_EDIT_INDEX");
        const auto to = kind == "move" ? uint(action["to"], 0, size - 1, "RECIPE_EDIT_INDEX") : index;
        if (kind == "move" && index == to) return;
        if (insert) require(size < (target == "ops" ? MaxRecipeOps : 32), "RECIPE_EDIT_LIST_LIMIT");

        rapidjson::Document candidate;
        auto& alloc = candidate.GetAllocator();
        candidate.CopyFrom(current_, alloc);
        auto list = candidate[target.c_str()].GetArray();
        if (insert) {
            auto value = ownedCopy(action["value"], alloc);
            list.PushBack(value, alloc);
            std::rotate(list.Begin() + index, list.End() - 1, list.End());
        } else if (kind == "remove") {
            list.Erase(list.Begin() + index);
        } else if (kind == "enable") {
            auto& mod = list[index];
            if (mod.HasMember("enabled")) mod["enabled"].SetBool(action["enabled"].GetBool());
            else mod.AddMember("enabled", action["enabled"].GetBool(), alloc);
        } else if (index < to) {
            std::rotate(list.Begin() + index, list.Begin() + index + 1, list.Begin() + to + 1);
        } else {
            std::rotate(list.Begin() + to, list.Begin() + index, list.Begin() + index + 1);
        }
        // A later step can depend on topology produced by an earlier one.
        // Reject an invalid candidate before touching either history or current.
        encodeRecipe(candidate);
        evalRecipe(candidate);
        remember(undo_);
        current_.Swap(candidate);
        redo_.clear();
        ++revision_;
    }

private:
    using History = std::vector<rapidjson::Document>;
    rapidjson::Document current_;
    History undo_, redo_;
    std::uint64_t revision_ = 0;

    // RapidJSON CopyFrom can retain StringRef/insitu pointers from callers.
    static Json ownedCopy(const Json& value, rapidjson::Document::AllocatorType& alloc) {
        Json copy;
        if (value.IsString()) {
            copy.SetString(value.GetString(), value.GetStringLength(), alloc);
        } else if (value.IsArray()) {
            copy.SetArray();
            copy.Reserve(value.Size(), alloc);
            for (const auto& item : value.GetArray()) copy.PushBack(ownedCopy(item, alloc), alloc);
        } else if (value.IsObject()) {
            copy.SetObject();
            for (const auto& member : value.GetObject())
                copy.AddMember(ownedCopy(member.name, alloc), ownedCopy(member.value, alloc), alloc);
        } else {
            copy.CopyFrom(value, alloc);
        }
        return copy;
    }

    static std::string encodeRecipe(const Json& recipe) {
        rapidjson::StringBuffer buffer;
        JsonWriter writer(buffer);
        require(recipe.Accept(writer), "RECIPE_EDIT_ENCODING");
        require(buffer.GetSize() <= MaxBytes, "RECIPE_EDIT_BYTE_BUDGET");
        return {buffer.GetString(), buffer.GetSize()};
    }

    void remember(History& history) {
        history.emplace_back(); // allocate before swapping the current revision out
        history.back().Swap(current_);
        if (history.size() > MaxHistory) history.erase(history.begin());
    }

    void restore(History& from, History& to, const char* empty) {
        require(!from.empty(), empty);
        remember(to);
        current_.Swap(from.back());
        from.pop_back();
    }
};

// Common stateless transport for editor and MCP: run a batch against the supplied
// recipe, return a candidate only if the entire batch succeeds. Native callers
// that already own an editing session can apply individual actions directly.
inline std::string editRecipe(const Json& recipe, const Json& actions, std::uint64_t* revision = nullptr) {
    require(actions.IsArray() && actions.Size() <= RecipeEdits::MaxActions, "RECIPE_EDIT_ACTIONS");
    RecipeEdits edits(recipe);
    for (const auto& action : actions.GetArray()) edits.apply(action);
    if (revision) *revision = edits.revision();
    return edits.encode();
}

inline void writeRecipeResult(JsonWriter& w, const RecipeResult& r, bool withMesh) {
    const auto s = em::stats(r.evaluated);
    const auto t = em::triangulate(r.evaluated);
    w.StartObject();
    w.Key("verts"); w.Uint64(s.verts);
    w.Key("faces"); w.Uint64(s.faces);
    w.Key("triangles"); w.Uint64(t.idx.size() / 3);
    w.Key("closed"); w.Bool(s.closed);
    w.Key("euler"); w.Int64(s.euler);
    w.Key("volume_m3"); w.Double(s.volume);
    w.Key("area_m2"); w.Double(s.area);
    w.Key("bounds"); w.StartArray();
    for (const auto& p : {s.lo, s.hi}) { w.StartArray(); for (double x : p) w.Double(x); w.EndArray(); }
    w.EndArray();
    w.Key("source_faces"); w.Uint64(r.source.faces.size());
    w.Key("creases"); w.Uint64(r.source.sharp.size());
    w.Key("selected"); w.StartObject();
    for (const auto& [k, n] : r.selected) { w.Key(k.c_str()); w.Uint64(n); }
    w.EndObject();
    w.Key("eval_ms"); w.Double(r.ms);
    if (withMesh) {  // compact triangle payload for previews: positions, normals, indices, group per triangle
        w.Key("mesh"); w.StartObject();
        w.Key("positions"); w.StartArray(); for (const auto& p : t.pos) for (double x : p) w.Double(x); w.EndArray();
        w.Key("normals"); w.StartArray(); for (const auto& p : t.nrm) for (double x : p) w.Double(x); w.EndArray();
        w.Key("uv0"); w.StartArray(); for (const auto& p : t.uv) for (double x : p) w.Double(x); w.EndArray();
        w.Key("indices"); w.StartArray(); for (auto i : t.idx) w.Uint(i); w.EndArray();
        w.Key("groups"); w.StartArray(); for (auto g : t.group) w.Uint(g); w.EndArray();
        w.EndObject();
    }
    w.EndObject();
}

}  // namespace solum::creator::anvil
