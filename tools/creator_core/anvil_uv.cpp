#include "../../apps/engine/src/main/cpp/creator/SolumAnvilEditRecipe.h"
#include "../../apps/engine/src/main/cpp/creator/SolumAnvilUv.h"
#include <iostream>

int main() {
    using namespace solum::creator;
    try {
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
