#pragma once
// Anvil UV unwrap: an edit mesh (welded topology) -> packed atlas UVs via pinned xatlas (MIT),
// plus measurable UV quality for CI. The edit mesh stays the source; the unwrap is a derived
// mesh whose vertices may be split on UV seams (xref points back to the source vertex).
// Requires linking solum_xatlas (tools/creator_core/cmake/Xatlas.cmake).
#include "SolumAnvilEditMesh.h"
#include <xatlas.h>
#include <chrono>
#include <memory>

namespace solum::creator::uv {
namespace em = solum::creator::editmesh;
using em::operator+;
using em::operator-;
using em::operator*;

constexpr std::size_t MaxUvTriangles = 200000;
constexpr std::uint32_t NoChart = UINT32_MAX;  // vertex of a face xatlas ignored (zero area)

struct UnwrapOptions {
    std::uint32_t resolution = 1024;  // target atlas side, texels
    std::uint32_t padding = 2;        // texels between charts (bilinear-safe)
};

struct Unwrap {
    std::vector<em::Vec3> pos;                 // per output vertex (seam-split)
    std::vector<em::Vec2> uv;                  // normalized [0,1] within its atlas page
    std::vector<em::Vec2> texel;               // same UVs in texels (isotropic, for metrics/raster)
    std::vector<std::uint32_t> xref, chart, atlas;  // per output vertex
    std::vector<std::uint32_t> idx;            // triangles, same order as the source triangulation
    std::vector<std::uint32_t> group;          // per triangle, carried from the edit-mesh face
    std::uint32_t width = 0, height = 0, atlasCount = 0, chartCount = 0;
    double ms = 0;
};

// Source triangulation shared by unwrap and metrics: welded indices into m.verts.
inline void sourceTriangles(const em::Mesh& m, std::vector<std::uint32_t>& idx, std::vector<std::uint32_t>& group) {
    idx.clear();
    group.clear();
    for (const auto& f : m.faces)
        for (const auto& t : em::triangulateFace(m, f)) {
            idx.insert(idx.end(), t.begin(), t.end());
            group.push_back(f.group);
        }
}

inline Unwrap unwrap(const em::Mesh& m, const UnwrapOptions& o = {}) {
    const auto t0 = std::chrono::steady_clock::now();
    m.validate();
    em::need(o.resolution >= 64 && o.resolution <= 8192 && o.padding <= 16, "UV_OPTIONS");
    Unwrap out;
    std::vector<std::uint32_t> idx;
    sourceTriangles(m, idx, out.group);
    em::need(!idx.empty(), "UV_EMPTY");
    em::need(idx.size() / 3 <= MaxUvTriangles, "UV_BUDGET");
    // xatlas silently ignores faces with area <= FLT_EPSILON in its own units, while the edit mesh accepts
    // features down to MinFeature (0.1 mm, triangle area ~5e-9 m^2). Feed xatlas a centred copy scaled to a
    // 1000-unit diagonal: the layout is scale-invariant, float precision is relative, and only truly
    // collapsed triangles stay ignored.
    em::Vec3 lo = m.verts[0], hi = m.verts[0];
    for (const auto& p : m.verts)
        for (int k = 0; k < 3; ++k) { lo[k] = std::min(lo[k], p[k]); hi[k] = std::max(hi[k], p[k]); }
    const double diag = em::length(hi - lo);
    em::need(std::isfinite(diag) && diag > 0, "UV_EMPTY");
    const double scale = 1000.0 / diag;
    const auto centre = (lo + hi) * 0.5;
    double area = 0;  // scaled surface area
    for (std::size_t t = 0; t < idx.size(); t += 3)
        area += 0.5 * em::length(em::cross(m.verts[idx[t + 1]] - m.verts[idx[t]], m.verts[idx[t + 2]] - m.verts[idx[t]]));
    area *= scale * scale;
    em::need(std::isfinite(area) && area > 0, "UV_EMPTY");
    std::vector<float> positions;
    positions.reserve(m.verts.size() * 3);
    for (const auto& p : m.verts)
        for (int k = 0; k < 3; ++k) positions.push_back(float((p[k] - centre[k]) * scale));

    const std::unique_ptr<xatlas::Atlas, decltype(&xatlas::Destroy)> atlas(xatlas::Create(), &xatlas::Destroy);
    xatlas::MeshDecl decl{};
    decl.vertexPositionData = positions.data();
    decl.vertexPositionStride = sizeof(float) * 3;
    decl.vertexCount = std::uint32_t(m.verts.size());
    decl.indexData = idx.data();
    decl.indexCount = std::uint32_t(idx.size());
    decl.indexFormat = xatlas::IndexFormat::UInt32;
    em::need(xatlas::AddMesh(atlas.get(), decl) == xatlas::AddMeshError::Success, "UV_ADD_MESH");
    xatlas::ChartOptions chart;
    xatlas::PackOptions pack;
    // resolution 0 + explicit texel density = exactly one page, cropped to the packed charts. The density
    // targets ~55% coverage of a resolution^2 page, so the page side lands near the requested resolution.
    pack.resolution = 0;
    pack.texelsPerUnit = float(o.resolution * std::sqrt(0.55 / area));
    pack.padding = o.padding;
    pack.bilinear = true;
    xatlas::Generate(atlas.get(), chart, pack);

    em::need(atlas->meshCount == 1 && atlas->meshes && atlas->atlasCount >= 1 && atlas->width && atlas->height,
             "UV_NO_ATLAS");
    em::need(atlas->width <= 8192 && atlas->height <= 8192, "UV_BUDGET");
    const auto& mesh = atlas->meshes[0];
    em::need(mesh.indexCount == idx.size() && mesh.indexArray && mesh.vertexArray, "UV_INCOMPLETE");
    out.width = atlas->width;
    out.height = atlas->height;
    out.atlasCount = atlas->atlasCount;
    out.chartCount = atlas->chartCount;
    for (std::uint32_t i = 0; i < mesh.vertexCount; ++i) {
        const auto& v = mesh.vertexArray[i];
        // xatlas leaves vertices of ignored (zero-area) faces outside every chart: index -1.
        em::need(v.xref < m.verts.size() && v.atlasIndex >= -1 && v.atlasIndex < std::int32_t(out.atlasCount) &&
                 v.chartIndex >= -1, "UV_VERTEX_MAPPING");
        out.pos.push_back(m.verts[v.xref]);
        out.xref.push_back(v.xref);
        out.chart.push_back(v.chartIndex < 0 ? NoChart : std::uint32_t(v.chartIndex));
        out.atlas.push_back(v.atlasIndex < 0 ? NoChart : std::uint32_t(v.atlasIndex));
        out.texel.push_back({double(v.uv[0]), double(v.uv[1])});
        out.uv.push_back({double(v.uv[0]) / out.width, double(v.uv[1]) / out.height});
    }
    for (std::uint32_t i = 0; i < mesh.indexCount; ++i) {
        em::need(mesh.indexArray[i] < mesh.vertexCount, "UV_INDEX");
        em::need(out.xref[mesh.indexArray[i]] == idx[i], "UV_TRIANGLE_ORDER");
        out.idx.push_back(mesh.indexArray[i]);
    }
    out.ms = std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now() - t0).count();
    return out;
}

// ---------------------------------------------------------------- quality
struct Quality {
    std::size_t triangles = 0;
    std::size_t invalid = 0;       // non-finite / outside the page / triangle spans charts or pages
    std::size_t degenerate = 0;    // visible 3D triangle collapsed in UV
    std::size_t flipped = 0;       // winding opposite to its chart majority
    std::size_t overlapTexels = 0; // texel centres covered by two triangles
    std::size_t coveredTexels = 0; // texel centres covered by at least one triangle
    double utilization = 0;        // covered texels / all texels of all pages
    double areaWithin2x = 0;       // share of 3D area whose texel density is within [1/2, 2] of the mean
    double anisoWithin2 = 0;       // share of 3D area whose Jacobian singular-value ratio <= 2
    double worstDensity = 1;       // max(d/mean, mean/d) over visible triangles
};

inline double area2(const em::Vec2& a, const em::Vec2& b, const em::Vec2& c) {
    return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0]);
}

// True if p lies left of the directed edge a->b. The edge function is evaluated with the endpoints in a
// canonical (lexicographic) order, so two triangles sharing the edge get bit-identical values with opposite
// signs, and an exact tie is broken by the fixed symbolic perturbation p + (eps, eps^2). A texel centre on a
// shared edge therefore belongs to exactly one triangle: float noise never reports a false overlap.
inline bool leftOfEdge(const em::Vec2& a, const em::Vec2& b, const em::Vec2& p) {
    const bool swap = b[0] < a[0] || (b[0] == a[0] && b[1] < a[1]);
    const em::Vec2& lo = swap ? b : a;
    const em::Vec2& hi = swap ? a : b;
    double e = area2(lo, hi, p);
    if (e == 0) e = hi[1] != lo[1] ? lo[1] - hi[1] : hi[0] - lo[0];
    return swap ? e < 0 : e > 0;
}

// Rasterizes one triangle at texel centres; adjacent triangles partition shared edges exactly.
template <class F>
inline void rasterTexels(const em::Vec2& a, const em::Vec2& b, const em::Vec2& c, std::uint32_t w, std::uint32_t h, F&& f) {
    const double ar = area2(a, b, c);
    if (!(std::abs(ar) > 1e-12)) return;
    const em::Vec2& B = ar > 0 ? b : c;  // counter-clockwise order a, B, C
    const em::Vec2& C = ar > 0 ? c : b;
    const int x0 = std::max(0, int(std::floor(std::min({a[0], b[0], c[0]}))));
    const int x1 = std::min(int(w) - 1, int(std::ceil(std::max({a[0], b[0], c[0]}))));
    const int y0 = std::max(0, int(std::floor(std::min({a[1], b[1], c[1]}))));
    const int y1 = std::min(int(h) - 1, int(std::ceil(std::max({a[1], b[1], c[1]}))));
    for (int y = y0; y <= y1; ++y)
        for (int x = x0; x <= x1; ++x) {
            const em::Vec2 p{x + 0.5, y + 0.5};
            if (!leftOfEdge(a, B, p) || !leftOfEdge(B, C, p) || !leftOfEdge(C, a, p)) continue;
            f(x, y, area2(b, c, p) / ar, area2(c, a, p) / ar, area2(a, b, p) / ar);
        }
}

inline Quality measure(const Unwrap& u) {
    Quality q;
    q.triangles = u.idx.size() / 3;
    std::vector<double> a3(q.triangles), aUv(q.triangles);
    std::vector<int> sign(q.triangles, 0);
    std::vector<char> bad(q.triangles, 0);
    double total3 = 0, totalUv = 0, surface = 0;
    for (std::size_t t = 0; t < q.triangles; ++t) {
        const auto i0 = u.idx[3 * t], i1 = u.idx[3 * t + 1], i2 = u.idx[3 * t + 2];
        surface += 0.5 * em::length(em::cross(u.pos[i1] - u.pos[i0], u.pos[i2] - u.pos[i0]));
    }
    for (std::size_t t = 0; t < q.triangles; ++t) {
        const auto i0 = u.idx[3 * t], i1 = u.idx[3 * t + 1], i2 = u.idx[3 * t + 2];
        if (u.chart[i0] == NoChart || u.chart[i1] == NoChart || u.chart[i2] == NoChart) {
            // Ignored by xatlas: acceptable only for an invisible sliver (same rule as the density metrics).
            bad[t] = 1;
            if (0.5 * em::length(em::cross(u.pos[i1] - u.pos[i0], u.pos[i2] - u.pos[i0])) > 1e-9 * surface) ++q.invalid;
            continue;
        }
        bool ok = u.chart[i0] == u.chart[i1] && u.chart[i0] == u.chart[i2] &&
                  u.atlas[i0] == u.atlas[i1] && u.atlas[i0] == u.atlas[i2];
        for (auto i : {i0, i1, i2})
            ok = ok && std::isfinite(u.texel[i][0]) && std::isfinite(u.texel[i][1]) && u.texel[i][0] >= 0 &&
                 u.texel[i][1] >= 0 && u.texel[i][0] <= u.width && u.texel[i][1] <= u.height;
        if (!ok) { ++q.invalid; bad[t] = 1; continue; }
        a3[t] = 0.5 * em::length(em::cross(u.pos[i1] - u.pos[i0], u.pos[i2] - u.pos[i0]));
        const double s = 0.5 * area2(u.texel[i0], u.texel[i1], u.texel[i2]);
        aUv[t] = std::abs(s);
        sign[t] = s > 0 ? 1 : s < 0 ? -1 : 0;
        total3 += a3[t];
        totalUv += aUv[t];
    }
    if (!(total3 > 0) || !(totalUv > 0)) {
        q.degenerate = q.triangles;
        return q;
    }
    const double mean = totalUv / total3;
    // Winding majority per chart, weighted by UV area.
    std::unordered_map<std::uint32_t, double> chartSign;
    for (std::size_t t = 0; t < q.triangles; ++t)
        if (!bad[t]) chartSign[u.chart[u.idx[3 * t]]] += sign[t] * aUv[t];
    double within2x = 0, aniso2 = 0;
    for (std::size_t t = 0; t < q.triangles; ++t) {
        if (bad[t] || a3[t] <= 1e-9 * total3) continue;  // invisible slivers carry no texels
        const auto i0 = u.idx[3 * t], i1 = u.idx[3 * t + 1], i2 = u.idx[3 * t + 2];
        const double d = aUv[t] / a3[t];
        if (d < 1e-3 * mean) { ++q.degenerate; continue; }
        const double maj = chartSign[u.chart[i0]];
        if ((maj > 0 && sign[t] < 0) || (maj < 0 && sign[t] > 0)) ++q.flipped;
        const double r = std::max(d / mean, mean / d);
        q.worstDensity = std::max(q.worstDensity, std::sqrt(r));  // linear (edge-length) scale
        if (r <= 4) within2x += a3[t];                            // area ratio 4 == length ratio 2
        // Jacobian 3D-triangle frame -> texel space; singular values from the 2x2 closed form.
        const auto e1 = u.pos[i1] - u.pos[i0], e2 = u.pos[i2] - u.pos[i0];
        const double l1 = em::length(e1);
        const auto x = e1 * (1.0 / l1);
        const double qx = em::dot(e2, x), qy = em::length(em::cross(x, e2));
        const em::Vec2 u1{u.texel[i1][0] - u.texel[i0][0], u.texel[i1][1] - u.texel[i0][1]};
        const em::Vec2 u2{u.texel[i2][0] - u.texel[i0][0], u.texel[i2][1] - u.texel[i0][1]};
        // J * [[l1, qx], [0, qy]] = [u1 u2]
        const double j00 = u1[0] / l1, j10 = u1[1] / l1;
        const double j01 = (u2[0] - j00 * qx) / qy, j11 = (u2[1] - j10 * qx) / qy;
        const double E = (j00 + j11) / 2, F = (j00 - j11) / 2, G = (j10 + j01) / 2, H = (j10 - j01) / 2;
        const double Q = std::hypot(E, H), R = std::hypot(F, G);
        const double s1 = Q + R, s2 = std::abs(Q - R);
        if (s2 > 0 && s1 / s2 <= 2) aniso2 += a3[t];
    }
    q.areaWithin2x = within2x / total3;
    q.anisoWithin2 = aniso2 / total3;
    // Overlap and coverage per atlas page.
    std::vector<std::uint32_t> owner(std::size_t(u.width) * u.height);
    std::size_t covered = 0;
    for (std::uint32_t page = 0; page < u.atlasCount; ++page) {
        std::fill(owner.begin(), owner.end(), 0u);
        for (std::size_t t = 0; t < q.triangles; ++t) {
            if (bad[t] || u.atlas[u.idx[3 * t]] != page) continue;
            rasterTexels(u.texel[u.idx[3 * t]], u.texel[u.idx[3 * t + 1]], u.texel[u.idx[3 * t + 2]], u.width, u.height,
                         [&](int x, int y, double, double, double) {
                             auto& o = owner[std::size_t(y) * u.width + std::size_t(x)];
                             if (o) ++q.overlapTexels;
                             else { o = std::uint32_t(t + 1); ++covered; }
                         });
        }
    }
    q.coveredTexels = covered;
    q.utilization = double(covered) /(double(u.width) * u.height * u.atlasCount);
    return q;
}

}  // namespace solum::creator::uv
