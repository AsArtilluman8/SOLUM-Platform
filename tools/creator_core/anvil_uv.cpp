#include "../../apps/engine/src/main/cpp/creator/SolumAnvilEditRecipe.h"
#include "../../apps/engine/src/main/cpp/creator/SolumAnvilUv.h"
#include <iostream>

namespace {
void selfTest() {
    using namespace solum::creator::editmesh;
    Mesh surface;
    surface.verts = {{0,0,0}, {1,0,0}, {0,1,0}, {0,-1,0}};
    surface.faces = {{{0,1,2}, 3}, {{1,0,3}, 3}};
    auto joined = [](const UvAtlas& a) {
        return a.uv0Corners[0] == a.uv0Corners[4] && a.uv0Corners[1] == a.uv0Corners[3];
    };
    need(joined(uv_unwrap(surface)), "UV_TEST_PLANAR_ADJACENCY");
    surface.sharp.insert(edgeKey(0, 1));
    need(!joined(uv_unwrap(surface)), "UV_TEST_CREASE");
    surface.sharp.clear();
    surface.faces[1].group = 7;
    const auto roles = uv_unwrap(surface);
    need(!joined(roles) && roles.mesh.group == std::vector<std::uint32_t>{3, 7}, "UV_TEST_ROLE_SEAM");
    surface.faces[1].group = 3;
    surface.verts[3][2] = .5;
    const auto curved = uv_unwrap(surface);
    need(joined(curved), "UV_TEST_SMOOTH_BEND");
    const auto& p = curved.uv0Corners;
    auto distance = [&](int a, int b) { return std::hypot(p[a][0]-p[b][0], p[a][1]-p[b][1]); };
    need(std::abs(distance(4,5)/distance(0,1) - std::sqrt(1.25)) < 1e-8, "UV_TEST_CONFORMAL_BEND");
    surface.verts[3][2] = 1;
    need(!joined(uv_unwrap(surface)), "UV_TEST_HARD_BEND");
}
} // namespace

int main(int argc, char** argv) {
    using namespace solum::creator;
    try {
        if (argc == 2 && std::string(argv[1]) == "--self-test") {
            selfTest();
            std::cout << "Anvil native UV tests passed\n";
            return 0;
        }
        constexpr std::size_t budget = 1 << 20;
        std::string input(budget + 1, '\0');
        std::cin.read(input.data(), input.size());
        require(!std::cin.bad(), "ANVIL_INPUT_READ");
        input.resize(static_cast<std::size_t>(std::cin.gcount()));
        const auto recipe = anvil::evalRecipe(parse(input, budget));
        const auto atlas = editmesh::uv_unwrap(recipe.evaluated);
        rapidjson::StringBuffer buf;
        JsonWriter out(buf);
        out.StartObject();
        out.Key("positions"); out.StartArray();
        for (const auto& p : atlas.mesh.pos) for (double x : p) out.Double(x);
        out.EndArray();
        out.Key("indices"); out.StartArray();
        for (auto i : atlas.mesh.idx) out.Uint(i);
        out.EndArray();
        out.Key("sourceVertices"); out.StartArray();
        for (auto v : atlas.sourceVertices) out.Uint(v);
        out.EndArray();
        out.Key("uv0Corners"); out.StartArray();
        for (const auto& uv : atlas.uv0Corners) for (double x : uv) out.Double(x);
        out.EndArray();
        out.EndObject();
        std::cout << buf.GetString() << '\n';
    } catch (const std::exception& e) {
        std::cerr << e.what() << '\n';
        return 1;
    }
}
