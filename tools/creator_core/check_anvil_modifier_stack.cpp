#include "../../apps/engine/src/main/cpp/creator/SolumAnvilEditRecipe.h"
#include <fstream>
#include <iomanip>
#include <iostream>
#include <iterator>

namespace anvil = solum::creator::anvil;
using namespace solum::creator::editmesh;
using solum::creator::parse;

static void checkMesh(const Mesh& m, bool closed) {
    validateModifierMesh(m);
    need(stats(m).closed == closed, "wrong boundary state");
    if (closed) {
        std::vector<std::uint32_t> groups;
        need(booleanSolid(m, groups).NumTri() > 0, "not a closed Manifold solid");
    }
    const auto t = triangulate(m);
    for (std::size_t i = 0; i < t.idx.size(); i += 3) {
        const auto a = t.idx[i], b = t.idx[i+1], c = t.idx[i+2];
        const auto n = cross(t.pos[b] - t.pos[a], t.pos[c] - t.pos[a]);
        need(length(n) > 1e-15, "degenerate rendered triangle");
        for (auto v : {a, b, c})
            need(std::abs(length(t.nrm[v]) - 1) < 1e-10 && dot(t.nrm[v], n) > 0, "bad rendered normal");
    }
}

static void obj(const Mesh& m, const std::string& path) {
    const auto t = triangulate(m);
    std::ofstream o(path);
    o << std::setprecision(17);
    for (const auto& p : t.pos) o << "v " << p[0] << ' ' << p[1] << ' ' << p[2] << '\n';
    for (const auto& n : t.nrm) o << "vn " << n[0] << ' ' << n[1] << ' ' << n[2] << '\n';
    for (std::size_t i = 0; i < t.idx.size(); i += 3) {
        o << "f";
        for (unsigned j = 0; j < 3; ++j) o << ' ' << t.idx[i+j]+1 << "//" << t.idx[i+j]+1;
        o << '\n';
    }
    o.close();
    need(bool(o), "OBJ write failed");
}

template <class F> static void rejects(F f, const std::string& code) {
    try { f(); }
    catch (const std::invalid_argument& e) { need(e.what() == code, e.what()); return; }
    throw std::runtime_error("unexpected acceptance: " + code);
}

int main(int argc, char** argv) try {
    need(argc == 3, "usage: test recipe.json output-dir");
    std::ifstream input(argv[1]);
    const std::string bytes((std::istreambuf_iterator<char>(input)), {});
    const auto recipe = parse(bytes, 1024 * 1024);
    const auto result = anvil::evalRecipe(recipe);
    const auto original = triangulate(result.source);
    Mesh current = result.source;
    for (const auto& spec : recipe["modifiers"].GetArray()) {
        const auto mod = anvil::modifier(spec);
        const auto start = std::chrono::steady_clock::now();
        auto next = evaluate(current, {mod});
        const double ms = std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now() - start).count();
        checkMesh(next, mod.kind != Modifier::Kind::Mirror);
        auto off = mod;
        off.enabled = false;
        const auto unchanged = triangulate(evaluate(current, {off})), before = triangulate(current);
        need(unchanged.pos == before.pos && unchanged.idx == before.idx && unchanged.nrm == before.nrm, "disabled modifier changed mesh");
        std::cout << spec["kind"].GetString() << ": " << ms << " ms\n";
        current = std::move(next);
    }
    need(triangulate(current).pos == triangulate(result.evaluated).pos, "stack differs from ordered evaluation");
    anvil::RecipeEdits editor(recipe);
    editor.apply(parse(R"({"action":"move","target":"modifiers","index":4,"to":3})", 1024));
    const auto moved = anvil::evalRecipe(editor.recipe());
    need(stats(moved.evaluated).volume > stats(result.evaluated).volume, "move did not change cutting result");
    editor.apply(parse(R"({"action":"enable","target":"modifiers","index":3,"enabled":false})", 1024));
    editor.apply(parse(R"({"action":"undo"})", 1024));
    need(anvil::evalRecipe(editor.recipe()).evaluated.verts == moved.evaluated.verts, "undo did not restore enable state");
    need(triangulate(moved.source).pos == original.pos && triangulate(moved.source).idx == original.idx, "source changed");

    Mesh a = box({2,2,2}), b = box({2,2,2}, {1,0,0});
    for (auto& f : b.faces) f.group = 9;
    for (const auto& [op, volume] : {std::pair{BooleanOp::Union, 12.}, {BooleanOp::Difference, 4.}, {BooleanOp::Intersection, 4.}}) {
        const auto mesh = booleanMesh(a, b, op);
        checkMesh(mesh, true);
        need(std::abs(stats(mesh).volume - volume) < 1e-9, "incorrect Boolean volume");
        need(std::any_of(mesh.faces.begin(), mesh.faces.end(), [](const auto& f) {return f.group == 9;}), "operand group lost");
    }
    rejects([&] { booleanMesh(result.source, a, BooleanOp::Union); }, "EDITMESH_BOOLEAN_REQUIRES_SOLID");
    rejects([&] { booleanMesh(a, a, BooleanOp::Difference); }, "EDITMESH_BOOLEAN_EMPTY");
    Mesh bad{{{0,0,0},{1,0,0},{0,1,0},{0,-1,0},{-1,0,0}}, {{{0,1,2}},{{0,3,4}}}, {}};
    rejects([&] { validateModifierMesh(bad); }, "EDITMESH_STACK_VERTEX_FAN");
    bad = Mesh{{{0,0,0},{1,0,0},{2,0,0}}, {{{0,1,2}}}, {}};
    rejects([&] { validateModifierMesh(bad); }, "EDITMESH_STACK_DEGENERATE_TRIANGLE");
    obj(result.source, std::string(argv[2]) + "/before.obj");
    obj(result.evaluated, std::string(argv[2]) + "/after.obj");
    std::cout << "PASS modifier stack\n";
    return 0;
} catch (const std::exception& e) {
    std::cerr << e.what() << '\n';
    return 1;
}
