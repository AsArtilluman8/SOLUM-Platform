#include <xatlas.h>

#include <cmath>
#include <cstdio>
#include <memory>

namespace {
int fail(const char* reason) {
    std::fprintf(stderr, "xatlas smoke: %s\n", reason);
    return 1;
}
}

int main() {
    // Indexed quad: two triangles sharing an edge.
    const float positions[][3] = {{0, 0, 0}, {1, 0, 0}, {1, 1, 0}, {0, 1, 0}};
    const uint32_t indices[] = {0, 1, 2, 0, 2, 3};
    const std::unique_ptr<xatlas::Atlas, decltype(&xatlas::Destroy)> atlas(
        xatlas::Create(), &xatlas::Destroy);
    xatlas::MeshDecl input{};
    input.vertexPositionData = positions;
    input.vertexPositionStride = sizeof(positions[0]);
    input.vertexCount = 4;
    input.indexData = indices;
    input.indexCount = 6;
    input.indexFormat = xatlas::IndexFormat::UInt32;
    if (xatlas::AddMesh(atlas.get(), input) != xatlas::AddMeshError::Success)
        return fail("could not add the indexed quad");
    xatlas::Generate(atlas.get());

    if (atlas->meshCount != 1 || !atlas->meshes || !atlas->chartCount ||
        !atlas->atlasCount || !atlas->width || !atlas->height)
        return fail("no packed atlas for the input mesh");
    const auto& mesh = atlas->meshes[0];
    if (mesh.indexCount != input.indexCount || !mesh.indexArray || !mesh.vertexArray)
        return fail("incomplete output mesh");
    for (uint32_t i = 0; i < mesh.indexCount; ++i) {
        if (mesh.indexArray[i] >= mesh.vertexCount)
            return fail("output index out of bounds");
        const auto& v = mesh.vertexArray[mesh.indexArray[i]];
        if (v.xref != indices[i] || v.atlasIndex < 0 ||
            static_cast<uint32_t>(v.atlasIndex) >= atlas->atlasCount)
            return fail("invalid source vertex or atlas mapping");
        if (!std::isfinite(v.uv[0]) || !std::isfinite(v.uv[1]) ||
            v.uv[0] < 0 || v.uv[0] > atlas->width || v.uv[1] < 0 || v.uv[1] > atlas->height)
            return fail("UV outside the atlas");
    }
    for (uint32_t i = 0; i < mesh.indexCount; i += 3) {
        const auto& a = mesh.vertexArray[mesh.indexArray[i]];
        const auto& b = mesh.vertexArray[mesh.indexArray[i + 1]];
        const auto& c = mesh.vertexArray[mesh.indexArray[i + 2]];
        const float area2 = (b.uv[0] - a.uv[0]) * (c.uv[1] - a.uv[1]) -
                            (b.uv[1] - a.uv[1]) * (c.uv[0] - a.uv[0]);
        if (a.atlasIndex != b.atlasIndex || a.atlasIndex != c.atlasIndex ||
            !(std::abs(area2) > 0))
            return fail("triangle spans atlases or has degenerate UVs");
    }
    return 0;
}
