#pragma once
#include "SolumAnvilEditMesh.h"

namespace solum::creator::editmesh {

struct UvAtlas {
    TriMesh mesh;
    std::vector<Vec2> uv0Corners;  // In index order; original topology and groups are untouched.
    std::vector<std::uint32_t> sourceVertices;  // Per render vertex, before face-corner splitting.
};

namespace uv_detail {
struct Chart {
    std::vector<std::size_t> triangles;
    Vec2 size{};
};

// Least-squares conformal map: minimize the two Cauchy-Riemann residuals
// on each triangle, weighted by surface area. Two pinned vertices remove
// the similarity nullspace. Solve the normal equations matrix-free with
// Jacobi-preconditioned CG, starting with the chart's planar projection.
inline bool conformal(const std::vector<std::array<std::size_t, 3>>& faces,
                      const std::vector<Vec3>& points, std::vector<Vec2>& uv) {
    using Row = std::array<double, 6>;
    struct Equation { std::array<std::size_t, 6> ids; Row a, b; };
    std::vector<Equation> equations;
    std::size_t pin = 0;
    double span = 0;
    for (std::size_t i = 1; i < uv.size(); ++i) {
        double d = std::hypot(uv[i][0] - uv[0][0], uv[i][1] - uv[0][1]);
        if (d > span) { pin = i; span = d; }
    }
    const std::size_t n = 2 * uv.size();
    std::vector<double> x(n), diag(n), r(n), d(n), q(n);
    for (std::size_t i = 0; i < uv.size(); ++i)
        for (int j = 0; j < 2; ++j) x[2*i+j] = (uv[i][j] - uv[0][j]) / span;
    for (auto f : faces) {
        // Use the longest edge as local X for a stable surface basis.
        for (int j = 0; j < 3; ++j) {
            if (length(points[f[1]] - points[f[0]]) >=
                std::max(length(points[f[2]] - points[f[1]]), length(points[f[0]] - points[f[2]]))) break;
            std::rotate(f.begin(), f.begin()+1, f.end());
        }
        const auto e = points[f[1]] - points[f[0]], g = points[f[2]] - points[f[0]];
        const double l = length(e), a = length(cross(e, g)), s = dot(e, g) / l, w = 1 / std::sqrt(a);
        const double dx[] = {-1/(l*w), 1/(l*w), 0};  // +/- sqrt(a)/l
        const double dy[] = {(s-l)*w, -s*w, l*w};
        Equation eq{};
        for (int j = 0; j < 3; ++j) {
            eq.ids[2*j] = 2*f[j]; eq.ids[2*j+1] = 2*f[j]+1;
            eq.a[2*j] = dx[j]; eq.a[2*j+1] = -dy[j];
            eq.b[2*j] = dy[j]; eq.b[2*j+1] = dx[j];
        }
        for (int j = 0; j < 6; ++j) diag[eq.ids[j]] += eq.a[j]*eq.a[j] + eq.b[j]*eq.b[j];
        equations.push_back(eq);
    }
    auto apply = [&](const std::vector<double>& v, std::vector<double>& result) {
        std::fill(result.begin(), result.end(), 0);
        for (const auto& eq : equations) {
            double a = 0, b = 0;
            for (int j = 0; j < 6; ++j) { a += eq.a[j]*v[eq.ids[j]]; b += eq.b[j]*v[eq.ids[j]]; }
            for (int j = 0; j < 6; ++j) result[eq.ids[j]] += eq.a[j]*a + eq.b[j]*b;
        }
        result[0] = result[1] = result[2*pin] = result[2*pin+1] = 0;
    };
    apply(x, q);
    double rz = 0;
    for (std::size_t i = 0; i < n; ++i) { r[i] = -q[i]; d[i] = r[i]/diag[i]; rz += r[i]*d[i]; }
    const double tolerance = std::max(1e-26, rz*1e-20);
    for (std::size_t step = 0; rz > tolerance && step < std::min(n*2, std::size_t(512)); ++step) {
        apply(d, q);
        double dq = 0;
        for (std::size_t i = 0; i < n; ++i) dq += d[i]*q[i];
        if (!(dq > 0)) return false;
        const double alpha = rz/dq;
        double next = 0;
        for (std::size_t i = 0; i < n; ++i) {
            x[i] += alpha*d[i]; r[i] -= alpha*q[i]; next += r[i]*r[i]/diag[i];
        }
        for (std::size_t i = 0; i < n; ++i) d[i] = r[i]/diag[i] + (next/rz)*d[i];
        rz = next;
    }
    if (!(rz <= tolerance)) return false;
    for (std::size_t i = 0; i < uv.size(); ++i) uv[i] = {x[2*i], x[2*i+1]};
    return true;
}

// Pack integer bounding rectangles; padding belongs to the rectangle on its
// right/top, with an additional outer margin on the left/bottom.
constexpr int AtlasPixels = 1024, Padding = 4;
struct Placement { int x = 0, y = 0; bool rotate = false; };
inline bool pack(const std::vector<Chart>& charts, double scale, bool bottomLeft,
                 std::vector<Placement>& out) {
    std::array<int, AtlasPixels> skyline;
    skyline.fill(Padding);
    for (std::size_t i = 0; i < charts.size(); ++i) {
        int bestScore = AtlasPixels + 1, bestTop = 0, bestW = 0;
        Placement best;
        for (int turn = 0; turn < 2; ++turn) {
            const int w = int(std::ceil(charts[i].size[turn]*scale)) + Padding;
            const int h = int(std::ceil(charts[i].size[1-turn]*scale)) + Padding;
            // Sliding maximum of the skyline over the rectangle width.
            std::array<int, AtlasPixels> queue;
            int head = 0, tail = 0;
            for (int j = Padding; j < AtlasPixels; ++j) {
                while (head < tail && skyline[queue[tail-1]] <= skyline[j]) --tail;
                queue[tail++] = j;
                const int x = j - w + 1;
                if (queue[head] < x) ++head;
                if (x < Padding) continue;
                const int y = skyline[queue[head]], top = y + h;
                const int score = bottomLeft ? y : top;
                if (top <= AtlasPixels && (score < bestScore || (score == bestScore && x < best.x))) {
                    bestScore = score; bestTop = top; bestW = w; best = {x, y, turn != 0};
                }
            }
        }
        if (!bestW) return false;
        std::fill_n(skyline.begin()+best.x, bestW, bestTop);
        out[i] = best;
    }
    return true;
}
} // namespace uv_detail

inline UvAtlas uv_unwrap(const Mesh& source) {
    using namespace uv_detail;
    UvAtlas out;
    out.mesh = triangulate(source, 35, nullptr, &out.sourceVertices);
    const auto& mesh = out.mesh;
    const auto count = mesh.idx.size()/3;
    need(count != 0, "EDITMESH_UV_EMPTY");
    auto vertex = [&](std::size_t corner) { return out.sourceVertices[mesh.idx[corner]]; };
    std::vector<Vec3> normals(count);
    std::vector<double> areas(count);
    std::map<std::uint64_t, std::array<std::size_t, 2>> edges;
    const auto missing = mesh.idx.size();
    std::vector<std::size_t> adjacent(missing, missing), seam(missing, missing);
    for (std::size_t t = 0; t < count; ++t) {
        const auto a = source.verts[vertex(3*t)], b = source.verts[vertex(3*t+1)], c = source.verts[vertex(3*t+2)];
        const auto n = cross(b-a, c-a);
        areas[t] = length(n);
        need(areas[t] > 0 && std::isfinite(areas[t]), "EDITMESH_UV_DEGENERATE");
        normals[t] = n*(1/areas[t]);
        for (std::size_t j = 0; j < 3; ++j) {
            const auto corner = 3*t+j;
            const auto key = edgeKey(vertex(corner), vertex(3*t+(j+1)%3));
            auto& e = edges.try_emplace(key, std::array<std::size_t, 2>{missing, missing}).first->second;
            if (e[0] == missing) e[0] = corner;
            else if (e[1] == missing) e[1] = corner;
            else e[1] = missing+1;  // Non-manifold edge: no adjacency.
        }
    }
    const double cosLimit = std::cos(35*kPi/180);
    for (const auto& entry : edges) {
        const auto a = entry.second[0], b = entry.second[1];
        if (b >= missing) continue;
        if (!source.sharp.count(entry.first) && mesh.group[a/3] == mesh.group[b/3] &&
            vertex(a) != vertex(b) && dot(normals[a/3], normals[b/3]) >= cosLimit) {
            adjacent[a] = b/3; adjacent[b] = a/3;
        } else {
            seam[a] = b/3; seam[b] = a/3;
        }
    }
    std::vector<Chart> charts;
    std::vector<std::size_t> owner(count, missing);
    auto& uv = out.uv0Corners;
    uv.resize(missing);
    double extent = 0;
    for (std::size_t seed = 0; seed < count; ++seed) {
        if (owner[seed] != missing) continue;
        Chart chart;
        chart.triangles.push_back(seed); owner[seed] = seed;
        for (std::size_t i = 0; i < chart.triangles.size(); ++i) {
            for (int j = 0; j < 3; ++j) {
                auto t = adjacent[3*chart.triangles[i]+j];
                // Bound cumulative curvature to keep closed shells from becoming one island.
                if (t == missing || owner[t] != missing || dot(normals[seed], normals[t]) < cosLimit) continue;
                bool cut = false;
                for (int k = 0; k < 3; ++k)
                    if (seam[3*t+k] != missing && owner[seam[3*t+k]] == seed) cut = true;
                // Do not weld a seam by reaching its other side through a different path.
                if (!cut) {
                    chart.triangles.push_back(t); owner[t] = seed;
                }
            }
        }
        std::map<std::uint32_t, std::size_t> local;
        std::vector<Vec3> points;
        std::vector<std::array<std::size_t, 3>> faces;
        Vec3 normal{};
        double area = 0;
        for (auto t : chart.triangles) {
            std::array<std::size_t, 3> f;
            for (int j = 0; j < 3; ++j) {
                auto v = vertex(3*t+j);
                auto [it, added] = local.emplace(v, points.size());
                if (added) points.push_back(source.verts[v]);
                f[j] = it->second;
            }
            faces.push_back(f);
            normal = normal + normals[t]*areas[t]; area += areas[t];
        }
        normal = normal*(1/length(normal));
        auto u = cross(Vec3{1,0,0}, normal);
        if (length(u) < 0.5) u = cross(Vec3{0,1,0}, normal);
        u = normalized(u);
        const auto v = cross(normal, u);
        std::vector<Vec2> flat;
        for (const auto& p : points) flat.push_back({dot(p-points[0], u), dot(p-points[0], v)});
        auto mapped = flat;
        auto mappedArea = [&](const std::vector<Vec2>& coords) {
            double sum = 0;
            for (auto f : faces) {
                const auto a = coords[f[0]], b = coords[f[1]], c = coords[f[2]];
                const double det = (b[0]-a[0])*(c[1]-a[1]) - (b[1]-a[1])*(c[0]-a[0]);
                if (!(det > 0) || !std::isfinite(det)) return 0.0;
                sum += det;
            }
            return sum;
        };
        double mappedSize = conformal(faces, points, mapped) ? mappedArea(mapped) : 0;
        // A bounded cone gives a useful projection if the numerical solve fails or flips.
        if (!mappedSize) { mapped.swap(flat); mappedSize = mappedArea(mapped); }
        need(mappedSize > 0, "EDITMESH_UV_PARAMETERIZATION");
        const double density = std::sqrt(area/mappedSize);
        Vec2 lo = mapped[0], hi = lo;
        for (const auto& p : mapped) for (int k = 0; k < 2; ++k) {
            lo[k] = std::min(lo[k], p[k]); hi[k] = std::max(hi[k], p[k]);
        }
        for (int k = 0; k < 2; ++k) chart.size[k] = (hi[k]-lo[k])*density;
        for (std::size_t i = 0; i < faces.size(); ++i) for (int j = 0; j < 3; ++j) {
            auto p = mapped[faces[i][j]];
            uv[3*chart.triangles[i]+j] = {(p[0]-lo[0])*density, (p[1]-lo[1])*density};
        }
        extent = std::max({extent, chart.size[0], chart.size[1]});
        charts.push_back(std::move(chart));
    }
    std::stable_sort(charts.begin(), charts.end(), [](const Chart& a, const Chart& b) {
        return std::max(a.size[0], a.size[1]) > std::max(b.size[0], b.size[1]);
    });
    double lo = 0, hi = AtlasPixels/extent;
    std::vector<Placement> best(charts.size()), trial(charts.size());
    for (int i = 0; i < 20; ++i) {
        const double mid = (lo+hi)/2;
        if (pack(charts, mid, false, trial) || pack(charts, mid, true, trial)) { lo = mid; best.swap(trial); }
        else hi = mid;
    }
    need(lo > 0, "EDITMESH_UV_ATLAS_FULL");
    for (std::size_t i = 0; i < charts.size(); ++i) {
        const auto& p = best[i];
        for (auto t : charts[i].triangles) for (int j = 0; j < 3; ++j) {
            auto& c = uv[3*t+j];
            if (p.rotate) c = {charts[i].size[1]-c[1], c[0]};
            c = {(c[0]*lo+p.x)/AtlasPixels, (c[1]*lo+p.y)/AtlasPixels};
        }
    }
    return out;
}

} // namespace solum::creator::editmesh
