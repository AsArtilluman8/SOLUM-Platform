#pragma once
#include "SolumAnvilEditMesh.h"

namespace solum::creator::editmesh {

struct UvAtlas {
    TriMesh mesh;
    std::vector<Vec2> uv0Corners;  // In index order; original topology and material groups are untouched.
};

// Conservative authoring atlas: one chart per planar face, or per triangle
// for warped faces. Pack chart bounds deterministically with a shared scale.
// This does not replace the mesh-local UVs used by existing tiled materials.
inline UvAtlas uv_unwrap(const Mesh& source) {
    std::vector<std::size_t> faceEnds;
    UvAtlas out{triangulate(source, 35, &faceEnds), {}};
    const auto& mesh = out.mesh;
    auto& uv = out.uv0Corners;
    need(!mesh.idx.empty(), "EDITMESH_UV_EMPTY");
    uv.resize(mesh.idx.size());
    struct Chart {
        std::size_t begin, end;
        Vec2 size;
    };
    std::vector<Chart> charts;
    auto point = [&](std::size_t i) -> const Vec3& { return mesh.pos[mesh.idx[i]]; };
    auto chart = [&](std::size_t begin, std::size_t end) {
        const auto& origin = point(begin);
        const auto edge = point(begin + 1) - origin;
        const auto other = point(begin + 2) - origin;
        const auto cross3 = cross(edge, other);
        const double magnitude = length(cross3);
        need(magnitude > 0 && std::isfinite(magnitude), "EDITMESH_UV_DEGENERATE");
        const auto u = edge * (1 / length(edge)), n = cross3 * (1 / magnitude);
        const auto v = cross(n, u);
        Vec2 lo{0, 0}, hi{0, 0};
        for (auto i = begin; i < end; ++i) {
            const auto delta = point(i) - origin;
            if (i >= begin + 3 && std::abs(dot(delta, n)) > 1e-10 * length(delta)) return false;
            uv[i] = {dot(delta, u), dot(delta, v)};
            for (int k = 0; k < 2; ++k) {
                lo[k] = std::min(lo[k], uv[i][k]);
                hi[k] = std::max(hi[k], uv[i][k]);
            }
        }
        for (auto i = begin; i < end; ++i)
            for (int k = 0; k < 2; ++k) uv[i][k] -= lo[k];
        charts.push_back({begin, end, {hi[0] - lo[0], hi[1] - lo[1]}});
        return true;
    };
    std::size_t begin = 0;
    for (auto end : faceEnds) {
        if (end != begin && !chart(begin, end))
            for (auto i = begin; i < end; i += 3) chart(i, i + 3);
        begin = end;
    }
    double extent = 0, area = 0;
    for (const auto& c : charts) extent = std::max({extent, c.size[0], c.size[1]});
    // Geometric separation only; a baker still needs resolution-specific dilation.
    const double gap = extent * 0.002;
    for (const auto& c : charts) area += (c.size[0] + gap) * (c.size[1] + gap);
    const double width = std::max(extent + gap, std::sqrt(area));
    std::stable_sort(charts.begin(), charts.end(), [](const Chart& a, const Chart& b) {
        return a.size[1] > b.size[1];
    });
    double x = gap, y = gap, row = 0, right = 0;
    for (const auto& c : charts) {
        if (row > 0 && x + c.size[0] > width) {
            y += row + gap;
            x = gap;
            row = 0;
        }
        for (auto i = c.begin; i < c.end; ++i) {
            uv[i][0] += x;
            uv[i][1] += y;
        }
        right = std::max(right, x + c.size[0]);
        row = std::max(row, c.size[1]);
        x += c.size[0] + gap;
    }
    const double scale = 1 / (std::max(right, y + row) + gap);
    for (auto& p : uv) for (double& value : p) value *= scale;
    return out;
}

} // namespace solum::creator::editmesh
