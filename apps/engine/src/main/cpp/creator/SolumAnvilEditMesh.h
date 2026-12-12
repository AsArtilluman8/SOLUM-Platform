#pragma once
// Anvil direct mesh editing + non-destructive modifier stack (portable C++17, no JNI/render deps).
// Polygon (n-gon) face-vertex mesh. The modifier evaluator validates its result before publication.
// Errors are stable codes (std::invalid_argument).
// Design: Download/SOLUM_CLAUDE_ANVIL/08_ANVIL_EDITMESH and _work/.../claude_level_design_01/EDITMESH_DOSSIER_RU.md
#include <algorithm>
#include <array>
#include <cmath>
#include <cstdint>
#include <map>
#include <set>
#include <stdexcept>
#include <string>
#include <unordered_map>
#include <unordered_set>
#include <utility>
#include <vector>

#ifdef SOLUM_ANVIL_HAS_MANIFOLD
#include <manifold/manifold.h>
#endif

namespace solum::creator::editmesh {

using Vec2 = std::array<double, 2>;
using Vec3 = std::array<double, 3>;
inline Vec3 operator+(const Vec3& a, const Vec3& b) { return {a[0] + b[0], a[1] + b[1], a[2] + b[2]}; }
inline Vec3 operator-(const Vec3& a, const Vec3& b) { return {a[0] - b[0], a[1] - b[1], a[2] - b[2]}; }
inline Vec3 operator*(const Vec3& a, double s) { return {a[0] * s, a[1] * s, a[2] * s}; }
inline double dot(const Vec3& a, const Vec3& b) { return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]; }
inline Vec3 cross(const Vec3& a, const Vec3& b) {
    return {a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]};
}
inline double length(const Vec3& a) { return std::sqrt(dot(a, a)); }
inline Vec3 normalized(const Vec3& a) {
    const double l = length(a);
    return l > 1e-15 ? a * (1.0 / l) : Vec3{0, 0, 0};
}
inline void need(bool ok, const char* code) {
    if (!ok) throw std::invalid_argument(code);
}

constexpr double kPi = 3.14159265358979323846;
constexpr std::size_t MaxVerts = 400000, MaxFaces = 400000, MaxFaceCorners = 256;
constexpr double MinFeature = 1e-4;  // 0.1 mm: below this an operation is rejected, not silently clamped

struct Face {
    std::vector<std::uint32_t> v;
    std::uint32_t group = 0;  // material slot / role index carried through every operation
    // UV projection axis (0/1/2 = X/Y/Z) inherited from the authored face this piece was cut from; -1 = take
    // the dominant axis of the face's own normal. Booleans set it so cut pieces and cut walls keep their chart.
    std::int8_t uvAxis = -1;
};
inline std::uint64_t edgeKey(std::uint32_t a, std::uint32_t b) {
    return a < b ? (std::uint64_t(a) << 32) | b : (std::uint64_t(b) << 32) | a;
}

struct Mesh {
    std::vector<Vec3> verts;
    std::vector<Face> faces;
    std::set<std::uint64_t> sharp;  // edges kept hard by subdivision (creases), by vertex pair

    void validate() const {
        need(verts.size() <= MaxVerts && faces.size() <= MaxFaces, "EDITMESH_BUDGET");
        for (const auto& p : verts)
            for (double x : p) need(std::isfinite(x) && std::abs(x) <= 1e5, "EDITMESH_VERTEX_RANGE");
        std::unordered_set<std::uint64_t> directed;
        for (const auto& f : faces) {
            need(f.v.size() >= 3 && f.v.size() <= MaxFaceCorners, "EDITMESH_FACE_CORNERS");
            for (std::size_t i = 0; i < f.v.size(); ++i) {
                const auto a = f.v[i], b = f.v[(i + 1) % f.v.size()];
                need(a < verts.size() && b < verts.size() && a != b, "EDITMESH_FACE_INDEX");
                // two faces using the same directed edge = inconsistent orientation / non-manifold
                need(directed.insert((std::uint64_t(a) << 32) | b).second, "EDITMESH_ORIENTATION");
            }
        }
    }
};

// ---------------------------------------------------------------- queries
inline Vec3 faceNormal(const Mesh& m, const Face& f) {  // Newell, robust for concave n-gons
    Vec3 n{0, 0, 0};
    for (std::size_t i = 0; i < f.v.size(); ++i) {
        const auto& a = m.verts[f.v[i]];
        const auto& b = m.verts[f.v[(i + 1) % f.v.size()]];
        n = n + Vec3{(a[1] - b[1]) * (a[2] + b[2]), (a[2] - b[2]) * (a[0] + b[0]), (a[0] - b[0]) * (a[1] + b[1])};
    }
    return normalized(n);
}
inline Vec3 faceCenter(const Mesh& m, const Face& f) {
    Vec3 c{0, 0, 0};
    for (auto i : f.v) c = c + m.verts[i];
    return c * (1.0 / f.v.size());
}
struct Stats {
    std::size_t verts = 0, faces = 0, edges = 0, boundaryEdges = 0, nonManifoldEdges = 0;
    long euler = 0;
    bool closed = false;
    double volume = 0, area = 0;
    Vec3 lo{0, 0, 0}, hi{0, 0, 0};
};
inline Stats stats(const Mesh& m) {
    Stats s;
    std::unordered_map<std::uint64_t, int> use;
    std::vector<char> used(m.verts.size(), 0);
    for (const auto& f : m.faces) {
        for (std::size_t i = 0; i < f.v.size(); ++i) {
            ++use[edgeKey(f.v[i], f.v[(i + 1) % f.v.size()])];
            used[f.v[i]] = 1;
        }
        const auto& o = m.verts[f.v[0]];
        for (std::size_t i = 1; i + 1 < f.v.size(); ++i) {  // fan: exact for planar convex, signed-consistent otherwise
            const auto a = m.verts[f.v[i]] - o, b = m.verts[f.v[i + 1]] - o;
            s.volume += dot(o, cross(m.verts[f.v[i]], m.verts[f.v[i + 1]])) / 6.0;
            s.area += 0.5 * length(cross(a, b));
        }
    }
    bool first = true;
    for (std::size_t i = 0; i < m.verts.size(); ++i) {
        if (!used[i]) continue;
        ++s.verts;
        for (int k = 0; k < 3; ++k) {
            s.lo[k] = first ? m.verts[i][k] : std::min(s.lo[k], m.verts[i][k]);
            s.hi[k] = first ? m.verts[i][k] : std::max(s.hi[k], m.verts[i][k]);
        }
        first = false;
    }
    s.faces = m.faces.size();
    s.edges = use.size();
    for (const auto& [k, n] : use) {
        if (n == 1) ++s.boundaryEdges;
        if (n > 2) ++s.nonManifoldEdges;
    }
    s.euler = long(s.verts) - long(s.edges) + long(s.faces);
    s.closed = s.boundaryEdges == 0 && s.nonManifoldEdges == 0 && s.faces > 0;
    return s;
}

// ---------------------------------------------------------------- lint (report, never throws, never edits)
// Codes: EDITMESH_OPEN_EDGE / EDITMESH_NON_MANIFOLD_EDGE (one finding per edge, face = lowest face using it,
// a/b = edge vertices), EDITMESH_FLIPPED_NORMAL (one per face whose winding disagrees with its connected part;
// a closed part with negative volume is inside out), EDITMESH_DEGENERATE_FACE (< 3 corners, repeated corner,
// zero-length edge or zero area), EDITMESH_BELOW_MIN_FEATURE (edge or face width under MinFeature),
// EDITMESH_FACE_INDEX (corner out of range; such a face is skipped by every other check).
struct LintFinding {
    std::string code;
    std::uint32_t face = UINT32_MAX;
    std::uint32_t a = UINT32_MAX, b = UINT32_MAX;  // edge vertices for edge findings
};
struct LintReport {
    Stats stats;  // of the faces with valid indices
    std::vector<LintFinding> findings;
    bool clean() const { return findings.empty(); }
    std::size_t count(const std::string& code) const {
        return std::size_t(std::count_if(findings.begin(), findings.end(), [&](const LintFinding& f) { return f.code == code; }));
    }
};
inline LintReport lint(const Mesh& m) {
    LintReport r;
    const std::size_t nf = m.faces.size();
    std::vector<char> valid(nf, 1);
    Mesh checked;  // stats() needs in-range indices
    checked.verts = m.verts;
    for (std::size_t fi = 0; fi < nf; ++fi) {
        const auto& f = m.faces[fi];
        for (auto i : f.v)
            if (i >= m.verts.size()) valid[fi] = 0;
        if (!valid[fi]) r.findings.push_back({"EDITMESH_FACE_INDEX", std::uint32_t(fi), UINT32_MAX, UINT32_MAX});
        else if (!f.v.empty()) checked.faces.push_back(f);
    }
    r.stats = stats(checked);

    struct Use { std::uint32_t face; bool forward; };
    std::map<std::uint64_t, std::vector<Use>> edges;  // ordered: deterministic report
    for (std::size_t fi = 0; fi < nf; ++fi) {
        if (!valid[fi]) continue;
        const auto& f = m.faces[fi];
        const std::size_t n = f.v.size();
        bool degenerate = n < 3, small = false;
        double maxEdge = 0;
        std::set<std::uint32_t> corners;
        for (std::size_t j = 0; j < n; ++j) {
            const auto a = f.v[j], b = f.v[(j + 1) % n];
            if (!corners.insert(a).second) degenerate = true;
            const double len = length(m.verts[a] - m.verts[b]);
            maxEdge = std::max(maxEdge, len);
            if (len <= 1e-12) degenerate = true;
            else if (len < MinFeature) small = true;
            if (a != b) edges[edgeKey(a, b)].push_back({std::uint32_t(fi), a < b});
        }
        if (!degenerate) {
            Vec3 nw{0, 0, 0};  // Newell: |nw| = 2 * area
            for (std::size_t j = 0; j < n; ++j) {
                const auto& a = m.verts[f.v[j]];
                const auto& b = m.verts[f.v[(j + 1) % n]];
                nw = nw + Vec3{(a[1] - b[1]) * (a[2] + b[2]), (a[2] - b[2]) * (a[0] + b[0]), (a[0] - b[0]) * (a[1] + b[1])};
            }
            const double twiceArea = length(nw);
            if (twiceArea <= 1e-12 * maxEdge * maxEdge) degenerate = true;
            else if (twiceArea / maxEdge < MinFeature) small = true;  // sliver: width across the longest edge
        }
        if (degenerate) r.findings.push_back({"EDITMESH_DEGENERATE_FACE", std::uint32_t(fi), UINT32_MAX, UINT32_MAX});
        else if (small) r.findings.push_back({"EDITMESH_BELOW_MIN_FEATURE", std::uint32_t(fi), UINT32_MAX, UINT32_MAX});
    }

    // Orientation: walk parts across 2-face edges; parity flips across an edge both faces run the same way.
    std::vector<std::vector<std::pair<std::uint32_t, bool>>> adj(nf);  // (neighbour, consistent)
    std::vector<char> partOpen(nf, 0);
    for (const auto& [key, uses] : edges) {
        const auto a = std::uint32_t(key >> 32), b = std::uint32_t(key & 0xffffffffu);
        std::uint32_t lowest = uses[0].face;
        for (const auto& u : uses) lowest = std::min(lowest, u.face);
        if (uses.size() == 1) r.findings.push_back({"EDITMESH_OPEN_EDGE", lowest, a, b});
        if (uses.size() > 2) r.findings.push_back({"EDITMESH_NON_MANIFOLD_EDGE", lowest, a, b});
        if (uses.size() != 2) {
            for (const auto& u : uses) partOpen[u.face] = 1;
            continue;
        }
        if (uses[0].face == uses[1].face) continue;  // face folded onto itself: already degenerate
        const bool consistent = uses[0].forward != uses[1].forward;
        adj[uses[0].face].push_back({uses[1].face, consistent});
        adj[uses[1].face].push_back({uses[0].face, consistent});
    }
    std::vector<int> parity(nf, -1);
    for (std::size_t seed = 0; seed < nf; ++seed) {
        if (!valid[seed] || parity[seed] >= 0) continue;
        std::vector<std::uint32_t> part{std::uint32_t(seed)}, stack{std::uint32_t(seed)};
        parity[seed] = 0;
        bool closed = true;
        while (!stack.empty()) {
            const auto f = stack.back();
            stack.pop_back();
            if (partOpen[f]) closed = false;
            for (const auto& [g, consistent] : adj[f]) {
                if (parity[g] >= 0) continue;  // a conflict means non-orientable: nothing sensible to flag
                parity[g] = consistent ? parity[f] : 1 - parity[f];
                part.push_back(g);
                stack.push_back(g);
            }
        }
        std::size_t odd = 0;
        double volume = 0;  // signed, as if every odd face were turned back
        for (auto f : part) {
            odd += std::size_t(parity[f]);
            const auto& v = m.faces[f].v;
            double fv = 0;
            for (std::size_t i = 1; i + 1 < v.size(); ++i)
                fv += dot(m.verts[v[0]], cross(m.verts[v[i]], m.verts[v[i + 1]])) / 6.0;
            volume += parity[f] ? -fv : fv;
        }
        int flipped = 1;  // open part: the minority disagrees with the rest (tie: the faces unlike the seed)
        if (closed && volume < 0) flipped = 0;
        else if (!closed && odd * 2 > part.size()) flipped = 0;
        for (auto f : part)
            if (parity[f] == flipped) r.findings.push_back({"EDITMESH_FLIPPED_NORMAL", f, UINT32_MAX, UINT32_MAX});
    }
    std::stable_sort(r.findings.begin(), r.findings.end(),
                     [](const LintFinding& x, const LintFinding& y) { return x.face < y.face; });
    return r;
}

// Remove unused vertices (after extrude/merge), remapping faces and creases.
inline void compact(Mesh& m) {
    std::vector<std::uint32_t> map(m.verts.size(), UINT32_MAX);
    std::vector<Vec3> out;
    for (auto& f : m.faces)
        for (auto& i : f.v) {
            if (map[i] == UINT32_MAX) {
                map[i] = std::uint32_t(out.size());
                out.push_back(m.verts[i]);
            }
            i = map[i];
        }
    std::set<std::uint64_t> sharp;
    for (auto k : m.sharp) {
        const auto a = std::uint32_t(k >> 32), b = std::uint32_t(k & 0xffffffffu);
        if (a < map.size() && b < map.size() && map[a] != UINT32_MAX && map[b] != UINT32_MAX)
            sharp.insert(edgeKey(map[a], map[b]));
    }
    m.verts = std::move(out);
    m.sharp = std::move(sharp);
}

// ---------------------------------------------------------------- primitives (Y up, like SceneDocument / glTF)
inline void zUpToYUp(Mesh& m, const Vec3& pivot) {
    for (auto& p : m.verts) {
        const Vec3 d = p - pivot;
        p = pivot + Vec3{d[0], d[2], -d[1]};
    }
}
inline Mesh box(const Vec3& size, const Vec3& center = {0, 0, 0}) {
    for (double x : size) need(std::isfinite(x) && x >= MinFeature, "EDITMESH_BOX_SIZE");
    Mesh m;
    const Vec3 h = size * 0.5;
    for (int i = 0; i < 8; ++i)
        m.verts.push_back(center + Vec3{(i & 1) ? h[0] : -h[0], (i & 2) ? h[1] : -h[1], (i & 4) ? h[2] : -h[2]});
    // outward CCW
    m.faces = {{{0, 2, 3, 1}}, {{4, 5, 7, 6}}, {{0, 1, 5, 4}}, {{2, 6, 7, 3}}, {{0, 4, 6, 2}}, {{1, 3, 7, 5}}};
    return m;
}
inline Mesh cylinder(double radius, double height, unsigned segments, const Vec3& base = {0, 0, 0}) {
    need(std::isfinite(radius) && radius >= MinFeature && std::isfinite(height) && height >= MinFeature,
         "EDITMESH_CYLINDER_SIZE");
    need(segments >= 3 && segments <= 256, "EDITMESH_CYLINDER_SEGMENTS");
    Mesh m;
    for (unsigned z = 0; z < 2; ++z)
        for (unsigned i = 0; i < segments; ++i) {
            const double a = 2 * kPi * i / segments;
            m.verts.push_back(base + Vec3{radius * std::cos(a), radius * std::sin(a), z * height});
        }
    Face bottom, top;
    for (unsigned i = 0; i < segments; ++i) {
        top.v.push_back(segments + i);
        bottom.v.push_back(segments - 1 - i);
        const auto j = (i + 1) % segments;
        m.faces.push_back({{i, j, segments + j, segments + i}});
    }
    m.faces.push_back(bottom);
    m.faces.push_back(top);
    zUpToYUp(m, base);  // axis along +Y from `base`
    return m;
}
inline Mesh grid(double sx, double sy, unsigned nx, unsigned ny, const Vec3& center = {0, 0, 0}) {
    need(sx >= MinFeature && sy >= MinFeature && nx >= 1 && ny >= 1 && nx * ny <= 65536, "EDITMESH_GRID");
    Mesh m;
    for (unsigned j = 0; j <= ny; ++j)
        for (unsigned i = 0; i <= nx; ++i)
            m.verts.push_back(center + Vec3{sx * (double(i) / nx - .5), sy * (double(j) / ny - .5), 0});
    for (unsigned j = 0; j < ny; ++j)
        for (unsigned i = 0; i < nx; ++i) {
            const auto a = j * (nx + 1) + i;
            m.faces.push_back({{a, a + 1, a + nx + 2, a + nx + 1}});
        }
    zUpToYUp(m, center);  // lies in the XZ plane, normal +Y
    return m;
}

// ---------------------------------------------------------------- face operations
inline void checkFaces(const Mesh& m, const std::vector<std::uint32_t>& sel) {
    need(!sel.empty(), "EDITMESH_SELECTION_EMPTY");
    std::set<std::uint32_t> seen;
    for (auto f : sel) need(f < m.faces.size() && seen.insert(f).second, "EDITMESH_SELECTION_INVALID");
}

// Extrude a face region along its average normal (Blender "extrude region").
// Faces keep their indices (now the moved cap); side quads are appended.
inline void extrudeRegion(Mesh& m, const std::vector<std::uint32_t>& sel, double distance) {
    checkFaces(m, sel);
    need(std::isfinite(distance) && std::abs(distance) >= MinFeature && std::abs(distance) <= 1000,
         "EDITMESH_EXTRUDE_DISTANCE");
    std::unordered_set<std::uint64_t> inRegion;  // directed edges of region faces
    Vec3 n{0, 0, 0};
    for (auto fi : sel) {
        const auto& f = m.faces[fi];
        for (std::size_t i = 0; i < f.v.size(); ++i)
            inRegion.insert((std::uint64_t(f.v[i]) << 32) | f.v[(i + 1) % f.v.size()]);
        n = n + faceNormal(m, f);
    }
    n = normalized(n);
    need(length(n) > .5, "EDITMESH_EXTRUDE_NORMAL_UNDEFINED");
    std::unordered_map<std::uint32_t, std::uint32_t> dup;
    auto top = [&](std::uint32_t v) {
        auto it = dup.find(v);
        if (it != dup.end()) return it->second;
        const auto id = std::uint32_t(m.verts.size());
        m.verts.push_back(m.verts[v] + n * distance);
        dup[v] = id;
        return id;
    };
    std::vector<Face> sides;
    for (auto fi : sel) {
        auto& f = m.faces[fi];
        const auto orig = f.v;
        for (std::size_t i = 0; i < orig.size(); ++i) {
            const auto a = orig[i], b = orig[(i + 1) % orig.size()];
            if (!inRegion.count((std::uint64_t(b) << 32) | a))  // boundary of region
                sides.push_back({{a, b, top(b), top(a)}, f.group});
        }
        for (auto& v : f.v) v = top(v);
    }
    // creases on the region boundary follow the moved cap
    for (auto& s : sides) m.faces.push_back(s);
    compact(m);
    m.validate();
}

// Individual inset: each face shrinks inward by `amount` (in-plane), ring quads fill the gap.
inline void insetFaces(Mesh& m, const std::vector<std::uint32_t>& sel, double amount) {
    checkFaces(m, sel);
    need(std::isfinite(amount) && amount >= MinFeature && amount <= 100, "EDITMESH_INSET_AMOUNT");
    for (auto fi : sel) {
        const auto orig = m.faces[fi].v;
        const auto group = m.faces[fi].group;
        const auto nrm = faceNormal(m, m.faces[fi]);
        const std::size_t n = orig.size();
        std::vector<std::uint32_t> inner(n);
        for (std::size_t i = 0; i < n; ++i) {
            const auto& p = m.verts[orig[i]];
            const auto& prev = m.verts[orig[(i + n - 1) % n]];
            const auto& next = m.verts[orig[(i + 1) % n]];
            const auto d0 = normalized(cross(nrm, p - prev)), d1 = normalized(cross(nrm, next - p));
            const auto bis = normalized(d0 + d1);
            const double c = dot(bis, d0);
            need(c > .05, "EDITMESH_INSET_SHARP_CORNER");
            inner[i] = std::uint32_t(m.verts.size());
            m.verts.push_back(p + bis * (amount / c));
        }
        // inner polygon must keep orientation and not collapse
        Face test{inner, group};
        Vec3 nn{0, 0, 0};
        {
            const auto& fv = test.v;
            for (std::size_t i = 0; i < n; ++i) {
                const auto& a = m.verts[fv[i]];
                const auto& b = m.verts[fv[(i + 1) % n]];
                nn = nn + Vec3{(a[1] - b[1]) * (a[2] + b[2]), (a[2] - b[2]) * (a[0] + b[0]), (a[0] - b[0]) * (a[1] + b[1])};
            }
        }
        need(dot(nn, nrm) > 1e-10, "EDITMESH_INSET_TOO_LARGE");
        for (std::size_t i = 0; i < n; ++i) {  // every inner edge keeps its outer edge's direction
            const auto j = (i + 1) % n;
            const auto ie = m.verts[inner[j]] - m.verts[inner[i]];
            const auto oe = m.verts[orig[j]] - m.verts[orig[i]];
            need(length(ie) >= MinFeature && dot(ie, oe) > 0, "EDITMESH_INSET_TOO_LARGE");
        }
        m.faces[fi].v = inner;
        for (std::size_t i = 0; i < n; ++i) {
            const auto j = (i + 1) % n;
            m.faces.push_back({{orig[i], orig[j], inner[j], inner[i]}, group});
        }
    }
    m.validate();
}

// ---------------------------------------------------------------- loop cut (edge ring through quads)
// Cuts a loop across the quad ring that contains edge (a,b), at fraction t measured from a's side.
inline void loopCut(Mesh& m, std::uint32_t a, std::uint32_t b, double t) {
    need(std::isfinite(t) && t > 0.001 && t < 0.999, "EDITMESH_LOOPCUT_T");
    need(a < m.verts.size() && b < m.verts.size() && a != b, "EDITMESH_LOOPCUT_EDGE");
    std::unordered_map<std::uint64_t, std::vector<std::uint32_t>> edgeFaces;
    for (std::uint32_t fi = 0; fi < m.faces.size(); ++fi) {
        const auto& v = m.faces[fi].v;
        for (std::size_t i = 0; i < v.size(); ++i) edgeFaces[edgeKey(v[i], v[(i + 1) % v.size()])].push_back(fi);
    }
    need(edgeFaces.count(edgeKey(a, b)), "EDITMESH_LOOPCUT_EDGE");
    // ring: oriented edge (u side first) -> cut vertex
    std::map<std::uint64_t, std::pair<std::uint32_t, std::uint32_t>> ring;  // key -> (u, v)
    std::set<std::uint32_t> ringQuads;
    ring[edgeKey(a, b)] = {a, b};
    for (auto start : edgeFaces[edgeKey(a, b)]) {
        std::uint32_t u = a, w = b, f = start;
        while (true) {
            const auto& q = m.faces[f].v;
            if (q.size() != 4 || ringQuads.count(f)) break;
            int i = -1;
            for (int k = 0; k < 4; ++k)
                if (edgeKey(q[k], q[(k + 1) % 4]) == edgeKey(u, w)) i = k;
            if (i < 0) break;
            ringQuads.insert(f);
            std::uint32_t nu, nw;
            if (q[i] == u) { nu = q[(i + 3) % 4]; nw = q[(i + 2) % 4]; }
            else { nu = q[(i + 2) % 4]; nw = q[(i + 3) % 4]; }
            const auto key = edgeKey(nu, nw);
            if (ring.count(key)) break;  // closed loop
            ring[key] = {nu, nw};
            u = nu; w = nw;
            std::uint32_t nf = UINT32_MAX;
            for (auto g : edgeFaces[key])
                if (g != f) nf = g;
            if (nf == UINT32_MAX) break;  // open boundary
            f = nf;
        }
    }
    std::unordered_map<std::uint64_t, std::uint32_t> cut;
    for (const auto& [key, uv] : ring) {
        need(length(m.verts[uv.second] - m.verts[uv.first]) * std::min(t, 1 - t) >= MinFeature,
             "EDITMESH_LOOPCUT_TOO_SMALL");
        cut[key] = std::uint32_t(m.verts.size());
        m.verts.push_back(m.verts[uv.first] * (1 - t) + m.verts[uv.second] * t);
        if (m.sharp.count(key)) {  // a cut crease stays a crease on both halves
            m.sharp.insert(edgeKey(uv.first, cut[key]));
            m.sharp.insert(edgeKey(cut[key], uv.second));
        }
    }
    std::vector<Face> out;
    for (std::uint32_t fi = 0; fi < m.faces.size(); ++fi) {
        const auto& f = m.faces[fi];
        if (ringQuads.count(fi)) {
            const auto& q = f.v;
            int i = -1;
            for (int k = 0; k < 2; ++k)
                if (cut.count(edgeKey(q[k], q[k + 1])) && cut.count(edgeKey(q[k + 2], q[(k + 3) % 4]))) i = k;
            need(i >= 0, "EDITMESH_LOOPCUT_INTERNAL");
            const auto m1 = cut[edgeKey(q[i], q[i + 1])], m2 = cut[edgeKey(q[i + 2], q[(i + 3) % 4])];
            out.push_back({{q[i], m1, m2, q[(i + 3) % 4]}, f.group});
            out.push_back({{m1, q[i + 1], q[i + 2], m2}, f.group});
            continue;
        }
        Face g{{}, f.group};
        for (std::size_t k = 0; k < f.v.size(); ++k) {
            g.v.push_back(f.v[k]);
            auto it = cut.find(edgeKey(f.v[k], f.v[(k + 1) % f.v.size()]));
            if (it != cut.end()) g.v.push_back(it->second);
        }
        out.push_back(std::move(g));
    }
    m.faces = std::move(out);
    m.validate();
}

// ---------------------------------------------------------------- bisect / delete / fill (plane cut, hole repair)
enum class BisectKeep { Both, Positive, Negative };

// Drops flagged faces and the vertices nobody uses any more; an edit never leaves an empty mesh.
inline void dropFaces(Mesh& m, const std::vector<char>& drop, const char* emptyCode) {
    std::vector<Face> kept;
    for (std::size_t i = 0; i < m.faces.size(); ++i)
        if (!drop[i]) kept.push_back(std::move(m.faces[i]));
    need(!kept.empty(), emptyCode);
    m.faces = std::move(kept);
    compact(m);
    m.validate();
}

// Delete faces (Blender "delete faces"): the surrounding surface stays, the hole border becomes open.
inline void deleteFaces(Mesh& m, const std::vector<std::uint32_t>& sel) {
    checkFaces(m, sel);
    std::vector<char> drop(m.faces.size(), 0);
    for (auto f : sel) drop[f] = 1;
    dropFaces(m, drop, "EDITMESH_DELETE_ALL");
}

// Cut every face by the plane dot(normal, p) = offset (Blender "bisect"). A crossed edge gets one shared
// vertex, so both neighbours split along the same line and the surface stays watertight; vertices within
// 10 um of the plane count as on it (no sliver edges). `keep` drops the other half; the cut border is then
// open until `fillHoles`. A face crossing the plane more than twice (concave outline) is rejected, never
// cut into an ambiguous piece. Returns the number of faces split.
inline std::size_t bisect(Mesh& m, const Vec3& normal, double offset, BisectKeep keep) {
    const Vec3 n = normalized(normal);
    need(length(n) > .5 && std::isfinite(offset), "EDITMESH_BISECT_PLANE");
    constexpr double snap = MinFeature * 0.1;
    const std::size_t original = m.verts.size();
    std::vector<double> dist(original);
    std::vector<int> side(original);
    for (std::size_t i = 0; i < original; ++i) {
        dist[i] = dot(n, m.verts[i]) - offset;
        side[i] = dist[i] > snap ? 1 : dist[i] < -snap ? -1 : 0;
    }
    std::unordered_map<std::uint64_t, std::uint32_t> cut;
    auto cutVertex = [&](std::uint32_t a, std::uint32_t b) {
        const auto key = edgeKey(a, b);
        const auto it = cut.find(key);
        if (it != cut.end()) return it->second;
        const double t = dist[a] / (dist[a] - dist[b]);
        const Vec3 p = m.verts[a] + (m.verts[b] - m.verts[a]) * t;
        const auto id = std::uint32_t(m.verts.size());
        m.verts.push_back(p);
        if (m.sharp.count(key)) {  // a cut crease stays a crease on both halves
            m.sharp.insert(edgeKey(a, id));
            m.sharp.insert(edgeKey(id, b));
        }
        cut.emplace(key, id);
        return id;
    };
    std::vector<Face> out;
    std::vector<int> half;  // +1 / -1: which side of the plane each output face belongs to
    std::size_t split = 0;
    for (const auto& f : m.faces) {
        std::vector<int> signs;
        for (auto v : f.v)
            if (side[v] != 0) signs.push_back(side[v]);
        if (signs.empty()) {  // lies in the plane: it caps the half its normal points away from
            out.push_back(f);
            half.push_back(dot(faceNormal(m, f), n) < 0 ? 1 : -1);
            continue;
        }
        std::size_t changes = 0;
        for (std::size_t i = 0; i < signs.size(); ++i) changes += signs[i] != signs[(i + 1) % signs.size()];
        if (changes == 0) {
            out.push_back(f);
            half.push_back(signs[0]);
            continue;
        }
        need(changes == 2, "EDITMESH_BISECT_CONCAVE_FACE");
        Face a{{}, f.group}, b{{}, f.group};
        const std::size_t k = f.v.size();
        for (std::size_t i = 0; i < k; ++i) {
            const auto u = f.v[i], w = f.v[(i + 1) % k];
            if (side[u] >= 0) a.v.push_back(u);
            if (side[u] <= 0) b.v.push_back(u);
            if (side[u] * side[w] < 0) {
                const auto x = cutVertex(u, w);
                a.v.push_back(x);
                b.v.push_back(x);
            }
        }
        need(a.v.size() >= 3 && b.v.size() >= 3 && a.v.size() <= MaxFaceCorners && b.v.size() <= MaxFaceCorners,
             "EDITMESH_BISECT_INTERNAL");
        out.push_back(std::move(a));
        half.push_back(1);
        out.push_back(std::move(b));
        half.push_back(-1);
        ++split;
    }
    need(keep != BisectKeep::Both || split > 0, "EDITMESH_BISECT_NO_CUT");  // a cut that changes nothing is a mistake
    m.faces = std::move(out);
    std::vector<char> drop(m.faces.size(), 0);
    if (keep != BisectKeep::Both) {
        const int wanted = keep == BisectKeep::Positive ? 1 : -1;
        for (std::size_t i = 0; i < drop.size(); ++i) drop[i] = half[i] != wanted;
    }
    dropFaces(m, drop, "EDITMESH_BISECT_EMPTY");
    return split;
}

// Close every open border loop with one n-gon (Blender "fill" on a whole border). The cap winds against
// its neighbours, so orientation stays consistent; it takes the group of the face along its first edge.
// A vertex where two borders meet (bow-tie) is rejected instead of guessing a loop. Returns caps added.
inline std::size_t fillHoles(Mesh& m) {
    std::unordered_set<std::uint64_t> directed;
    for (const auto& f : m.faces)
        for (std::size_t i = 0; i < f.v.size(); ++i)
            directed.insert((std::uint64_t(f.v[i]) << 32) | f.v[(i + 1) % f.v.size()]);
    std::unordered_map<std::uint32_t, std::uint32_t> next, group;  // border edge a->b gives cap edge b->a
    for (const auto& f : m.faces)
        for (std::size_t i = 0; i < f.v.size(); ++i) {
            const auto a = f.v[i], b = f.v[(i + 1) % f.v.size()];
            if (directed.count((std::uint64_t(b) << 32) | a)) continue;
            need(next.emplace(b, a).second, "EDITMESH_FILL_NONMANIFOLD");
            group.emplace(b, f.group);
        }
    need(!next.empty(), "EDITMESH_FILL_NO_HOLES");
    std::vector<Face> caps;
    std::unordered_set<std::uint32_t> done;
    for (const auto& f : m.faces)  // face order, not hash order: replays give identical caps
        for (auto start : f.v) {
            if (!next.count(start) || done.count(start)) continue;
            Face cap{{}, group[start]};
            auto u = start;
            while (!done.count(u)) {
                done.insert(u);
                cap.v.push_back(u);
                need(cap.v.size() <= MaxFaceCorners, "EDITMESH_FILL_HOLE_TOO_LARGE");
                const auto it = next.find(u);
                need(it != next.end(), "EDITMESH_FILL_NONMANIFOLD");
                u = it->second;
            }
            need(u == start && cap.v.size() >= 3, "EDITMESH_FILL_NONMANIFOLD");
            caps.push_back(std::move(cap));
        }
    for (auto& c : caps) m.faces.push_back(std::move(c));
    m.validate();
    return caps.size();
}

// ---------------------------------------------------------------- bevel (chamfer / rounded edges)
using EdgeList = std::vector<std::pair<std::uint32_t, std::uint32_t>>;

// Edges whose two faces meet at more than `degrees` (the hard edges of a blockout), in face order.
inline EdgeList edgesByAngle(const Mesh& m, double degrees) {
    std::unordered_map<std::uint64_t, std::vector<std::uint32_t>> ef;
    std::vector<Vec3> fn(m.faces.size());
    for (std::uint32_t fi = 0; fi < m.faces.size(); ++fi) {
        fn[fi] = faceNormal(m, m.faces[fi]);
        const auto& v = m.faces[fi].v;
        for (std::size_t i = 0; i < v.size(); ++i) ef[edgeKey(v[i], v[(i + 1) % v.size()])].push_back(fi);
    }
    const double c = std::cos(degrees * kPi / 180);
    EdgeList out;
    std::unordered_set<std::uint64_t> seen;
    for (const auto& f : m.faces)
        for (std::size_t i = 0; i < f.v.size(); ++i) {
            const auto a = f.v[i], b = f.v[(i + 1) % f.v.size()];
            const auto& fs = ef[edgeKey(a, b)];
            if (fs.size() == 2 && dot(fn[fs[0]], fn[fs[1]]) < c && seen.insert(edgeKey(a, b)).second) out.push_back({a, b});
        }
    return out;
}

inline Vec3 newellSum(const Mesh& m, const std::vector<std::uint32_t>& fv) {  // unnormalised: length = 2 * area
    Vec3 n{0, 0, 0};
    for (std::size_t i = 0; i < fv.size(); ++i) {
        const auto& a = m.verts[fv[i]];
        const auto& b = m.verts[fv[(i + 1) % fv.size()]];
        n = n + Vec3{(a[1] - b[1]) * (a[2] + b[2]), (a[2] - b[2]) * (a[0] + b[0]), (a[0] - b[0]) * (a[1] + b[1])};
    }
    return n;
}

// Each selected edge becomes a strip of `segments` faces; its two faces shrink by `width`, measured in each face
// perpendicular to the edge. segments=1 is a flat chamfer, more give a rounded profile (a circular arc where the
// faces meet at 90 degrees). Where bevelled edges meet, the vertex becomes a cap n-gon; where an unbevelled edge
// leaves a bevelled corner, its end slides along it (slides wanted by both neighbour faces are averaged: exact for
// right angles). Limits, as stable codes: bevelled edges need two faces and their vertices one connected fan; a width
// that collapses or flips any face edge is EDITMESH_BEVEL_TOO_LARGE. On any error the mesh is left untouched.
inline void bevelEdges(Mesh& target, const EdgeList& edges, double width, unsigned segments) {
    need(!edges.empty(), "EDITMESH_SELECTION_EMPTY");
    need(std::isfinite(width) && width >= MinFeature && width <= 100, "EDITMESH_BEVEL_WIDTH");
    need(segments >= 1 && segments <= 16, "EDITMESH_BEVEL_SEGMENTS");
    target.validate();  // unique directed edges: each side of an edge belongs to exactly one face corner
    Mesh m = target;
    auto dkey = [](std::uint32_t a, std::uint32_t b) { return (std::uint64_t(a) << 32) | b; };
    std::unordered_map<std::uint64_t, std::pair<std::uint32_t, std::uint32_t>> side;  // a->b : (face, corner of a)
    std::vector<std::uint32_t> cornersAt(m.verts.size(), 0);
    for (std::uint32_t fi = 0; fi < m.faces.size(); ++fi) {
        const auto& v = m.faces[fi].v;
        for (std::uint32_t i = 0; i < v.size(); ++i) {
            side[dkey(v[i], v[(i + 1) % v.size()])] = {fi, i};
            ++cornersAt[v[i]];
        }
    }
    std::unordered_set<std::uint64_t> bev;
    std::map<std::uint32_t, std::pair<std::uint32_t, std::uint32_t>> touched;  // vertex -> a corner to start its fan
    for (const auto& e : edges) {
        const auto a = e.first, b = e.second;
        need(a != b && side.count(dkey(a, b)) && side.count(dkey(b, a)), "EDITMESH_BEVEL_EDGE");
        need(bev.insert(edgeKey(a, b)).second, "EDITMESH_BEVEL_EDGE");
        touched.emplace(a, side[dkey(a, b)]);
        touched.emplace(b, side[dkey(b, a)]);
    }
    need(m.faces.size() + bev.size() * segments + touched.size() <= MaxFaces, "EDITMESH_BUDGET");

    // chain[f][i]: what replaces corner i of face f (one or two points, in face order)
    std::vector<std::vector<std::vector<std::uint32_t>>> chain(m.faces.size());
    for (std::uint32_t fi = 0; fi < m.faces.size(); ++fi)
        for (auto v : m.faces[fi].v) chain[fi].push_back({v});
    std::unordered_map<std::uint64_t, std::uint32_t> slid;                  // unbevelled edge end v->u : new end
    std::unordered_map<std::uint64_t, std::vector<std::uint32_t>> profile;  // bevelled edge end v->u : R_0..R_s
    // A flat end can cross the original vertex inside one strip segment.
    std::unordered_map<std::uint64_t, unsigned> profileCorner;
    std::vector<Face> added;
    auto newVert = [&](const Vec3& p) {
        m.verts.push_back(p);
        return std::uint32_t(m.verts.size() - 1);
    };

    for (const auto& tv : touched) {
        const auto v = tv.first;
        // Find the incoming boundary (if any), then walk across outgoing edges.
        auto start = tv.second;
        bool open = false;
        do {
            const auto& f = m.faces[start.first].v;
            const auto it = side.find(dkey(v, f[(start.second + f.size() - 1) % f.size()]));
            if (it == side.end()) {
                open = true;
                break;
            }
            start = it->second;
        } while (start != tv.second);
        std::vector<std::pair<std::uint32_t, std::uint32_t>> fan;
        auto cur = start;
        do {
            need(fan.size() < cornersAt[v], "EDITMESH_BEVEL_NONMANIFOLD");
            fan.push_back(cur);
            const auto& f = m.faces[cur.first].v;
            const auto it = side.find(dkey(f[(cur.second + 1) % f.size()], v));
            if (it == side.end()) break;
            cur = {it->second.first, std::uint32_t((it->second.second + 1) % m.faces[it->second.first].v.size())};
        } while (cur != start);
        need(fan.size() == cornersAt[v], "EDITMESH_BEVEL_NONMANIFOLD");
        const std::size_t K = fan.size(), E = K + (open ? 1 : 0);
        auto incoming = [&](std::size_t k) { return (k + E - 1) % E; };
        auto nextOf = [&](std::size_t k) {
            const auto& f = m.faces[fan[k].first].v;
            return f[(fan[k].second + 1) % f.size()];
        };
        auto prevOf = [&](std::size_t k) {
            const auto& f = m.faces[fan[k].first].v;
            return f[(fan[k].second + f.size() - 1) % f.size()];
        };
        const Vec3 P = m.verts[v];
        auto edgeEnd = [&](std::size_t k) { return k == K ? prevOf(0) : nextOf(k); };
        std::vector<char> bevE(E);
        for (std::size_t k = 0; k < E; ++k) bevE[k] = bev.count(edgeKey(v, edgeEnd(k))) ? 1 : 0;

        // Ends of unbevelled edges slide using only the faces actually incident to them.
        std::vector<std::uint32_t> Q(E, v);
        for (std::size_t k = 0; k < E; ++k) {
            if (bevE[k]) continue;
            const auto kp = incoming(k), kn = (k + 1) % E;
            const Vec3 d = normalized(m.verts[edgeEnd(k)] - P);
            double sum = 0;
            int cnt = 0;
            if (k < K && bevE[kp]) {
                const double s = length(cross(d, normalized(m.verts[edgeEnd(kp)] - P)));
                need(s > .05, "EDITMESH_BEVEL_SHARP_CORNER");
                sum += width / s;
                ++cnt;
            }
            if ((!open || k != K - 1) && bevE[kn]) {
                const double s = length(cross(d, normalized(m.verts[edgeEnd(kn)] - P)));
                need(s > .05, "EDITMESH_BEVEL_SHARP_CORNER");
                sum += width / s;
                ++cnt;
            }
            if (cnt) {
                Q[k] = newVert(P + d * (sum / cnt));
                slid[dkey(v, edgeEnd(k))] = Q[k];
            }
        }
        for (std::size_t k = 0; k < K; ++k) {
            const auto kp = incoming(k);
            auto& ch = chain[fan[k].first][fan[k].second];
            if (bevE[kp] && bevE[k]) {  // both edges bevelled: offset-lines intersection, as in inset
                const Vec3 nrm = faceNormal(m, m.faces[fan[k].first]);
                const Vec3 d0 = normalized(cross(nrm, P - m.verts[prevOf(k)]));
                const Vec3 d1 = normalized(cross(nrm, m.verts[nextOf(k)] - P));
                const Vec3 bis = normalized(d0 + d1);
                const double c = dot(bis, d0);
                need(c > .05, "EDITMESH_BEVEL_SHARP_CORNER");
                ch = {newVert(P + bis * (width / c))};
            } else if (bevE[kp]) {
                ch = {Q[k]};
            } else if (bevE[k]) {
                ch = {Q[kp]};
            } else if (Q[kp] == Q[k]) {
                ch = {Q[k]};
            } else {
                ch = {Q[kp], Q[k]};
            }
        }
        // On a flat fan with one bevel, keep the end on the two existing radial edges.
        // Their shared point v may lie inside a strip segment, rather than at a profile sample.
        const auto bevelCount = std::size_t(std::count(bevE.begin(), bevE.end(), 1));
        if (E >= 4 && bevelCount == 1) {
            const auto n = faceNormal(m, m.faces[fan[0].first]);
            const auto planar = std::all_of(fan.begin(), fan.end(), [&](const auto& c) {
                const auto& f = m.faces[c.first];
                return dot(n, faceNormal(m, f)) > 1 - 1e-10 &&
                       std::all_of(f.v.begin(), f.v.end(), [&](auto x) {
                           return std::abs(dot(n, m.verts[x] - P)) < MinFeature * 1e-3;
                       });
            });
            if (planar) {
                const std::size_t k = std::find(bevE.begin(), bevE.end(), 1) - bevE.begin();
                const auto kp = incoming(k), kn = (k + 1) % E;
                const auto A = Q[kp], B = Q[kn];
                const Vec3 a = m.verts[A] - P, b = m.verts[B] - P;
                const auto key = dkey(v, edgeEnd(k));
                auto& r = profile[key];
                r.push_back(A);
                std::vector<std::uint32_t> toA{v}, fromB{B};
                for (unsigned j = 1; j < segments; ++j) {
                    if (2 * j == segments) {
                        r.push_back(v);
                    } else {
                        const double t = 0.5 * kPi * j / segments;
                        // Both radial points are `width` off the selected edge. Match the
                        // transverse position of the standard profile, on the proper ray.
                        const double d = std::cos(t) - std::sin(t);
                        r.push_back(newVert(P + (d > 0 ? a * d : b * -d)));
                        (d > 0 ? toA : fromB).push_back(r.back());
                    }
                }
                r.push_back(B);
                if (segments % 2) profileCorner[key] = segments / 2;
                std::reverse(toA.begin() + 1, toA.end());
                toA.push_back(A);
                std::reverse(fromB.begin() + 1, fromB.end());
                fromB.push_back(v);
                if (kp < K) chain[fan[kp].first][fan[kp].second] = std::move(toA);
                const auto after = (kn + 1) % E;
                if (after < K && (!open || kn != K - 1))
                    chain[fan[after].first][fan[after].second] = std::move(fromB);
                continue;
            }
        }
        // profile points at v for each bevelled edge: from fan[k]'s corner (A) to fan[k+1]'s corner (B)
        for (std::size_t k = 0; k < K; ++k) {
            if (!bevE[k]) continue;
            const auto kn = (k + 1) % K;
            const auto A = chain[fan[k].first][fan[k].second].back();
            const auto B = chain[fan[kn].first][fan[kn].second].front();
            std::vector<std::uint32_t> r;
            for (std::size_t j = 0; j < k && r.empty(); ++j) {  // straight edge through v: share the same arc
                if (!bevE[j]) continue;
                const auto& o = profile[dkey(v, nextOf(j))];
                if (o.front() == B && o.back() == A) r.assign(o.rbegin(), o.rend());
            }
            if (r.empty()) {
                r.push_back(A);
                const Vec3 d = normalized(m.verts[nextOf(k)] - P);
                const Vec3 a3 = m.verts[A], b3 = m.verts[B];
                const Vec3 knee = P + d * (0.5 * (dot(a3 - P, d) + dot(b3 - P, d)));
                const Vec3 la = a3 - knee, lb = b3 - knee;
                for (unsigned s = 1; s < segments; ++s) {
                    const double t = 0.5 * kPi * s / segments;
                    r.push_back(newVert(knee + la * (1 - std::sin(t)) + lb * (1 - std::cos(t))));
                }
                r.push_back(B);
            }
            profile[dkey(v, nextOf(k))] = std::move(r);
        }
        if (open && bevelCount == K - 1) continue;  // strip ends alone form the rim
        // the hole left at v, walked fan-forward; the cap is its reverse
        std::vector<std::uint32_t> cyc;
        for (std::size_t k = 0; k < K; ++k) {
            for (auto x : chain[fan[k].first][fan[k].second])
                if (cyc.empty() || cyc.back() != x) cyc.push_back(x);
            if (bevE[k]) {
                const auto& r = profile[dkey(v, nextOf(k))];
                for (std::size_t s = 1; s + 1 < r.size(); ++s) cyc.push_back(r[s]);
            }
        }
        while (cyc.size() > 1 && cyc.front() == cyc.back()) cyc.pop_back();
        if (cyc.size() < 3) continue;  // the two sides already meet edge to edge
        std::set<std::uint64_t> de;
        for (std::size_t i = 0; i < cyc.size(); ++i) de.insert(dkey(cyc[i], cyc[(i + 1) % cyc.size()]));
        std::size_t cancelled = 0;
        for (std::size_t i = 0; i < cyc.size(); ++i) cancelled += de.count(dkey(cyc[(i + 1) % cyc.size()], cyc[i]));
        if (cancelled == cyc.size()) continue;  // e.g. a loop-cut vertex on a straight bevelled edge: no cap needed
        need(cancelled == 0, "EDITMESH_BEVEL_VERTEX_UNSUPPORTED");
        Face cap{std::vector<std::uint32_t>(cyc.rbegin(), cyc.rend()), m.faces[fan[0].first].group};
        need(length(newellSum(m, cap.v)) > MinFeature * MinFeature, "EDITMESH_BEVEL_VERTEX_UNSUPPORTED");
        added.push_back(std::move(cap));
    }

    // rebuild faces; every original edge must keep its direction and a real length
    for (std::uint32_t fi = 0; fi < m.faces.size(); ++fi) {
        auto& f = m.faces[fi];
        const auto n = f.v.size();
        bool changed = false;
        for (std::size_t i = 0; i < n; ++i) changed = changed || chain[fi][i].size() != 1 || chain[fi][i][0] != f.v[i];
        if (!changed) continue;
        const Vec3 nrm = faceNormal(m, f);
        for (std::size_t i = 0; i < n; ++i) {
            const auto j = (i + 1) % n;
            const Vec3 ne = m.verts[chain[fi][j].front()] - m.verts[chain[fi][i].back()];
            const Vec3 oe = m.verts[f.v[j]] - m.verts[f.v[i]];
            need(length(ne) >= MinFeature && dot(ne, oe) > 0, "EDITMESH_BEVEL_TOO_LARGE");
        }
        std::vector<std::uint32_t> nv;
        for (std::size_t i = 0; i < n; ++i)
            for (auto x : chain[fi][i])
                if (nv.empty() || nv.back() != x) nv.push_back(x);
        while (nv.size() > 1 && nv.front() == nv.back()) nv.pop_back();
        need(nv.size() >= 3 && dot(newellSum(m, nv), nrm) > 1e-10, "EDITMESH_BEVEL_TOO_LARGE");
        f.v = std::move(nv);
    }
    // strips, in input order (deterministic face order)
    for (const auto& e : edges) {
        const auto& fs = side[dkey(e.first, e.second)];
        const auto& Rv = profile.at(dkey(e.first, e.second));  // at first: R_0 in the face with first->second
        const auto& Ru = profile.at(dkey(e.second, e.first));  // at second: R_0 in the other face
        const auto cv = profileCorner.find(dkey(e.first, e.second));
        const auto cu = profileCorner.find(dkey(e.second, e.first));
        for (unsigned r = 0; r < segments; ++r) {
            Face strip{{Ru[segments - r], Rv[r]}, m.faces[fs.first].group};
            if (cv != profileCorner.end() && cv->second == r) strip.v.push_back(e.first);
            strip.v.push_back(Rv[r + 1]);
            strip.v.push_back(Ru[segments - r - 1]);
            if (cu != profileCorner.end() && cu->second == segments - r - 1) strip.v.push_back(e.second);
            added.push_back(std::move(strip));
        }
    }
    for (auto& f : added) m.faces.push_back(std::move(f));
    std::set<std::uint64_t> sharp;  // bevelled creases disappear; others follow their slid ends
    for (auto k : m.sharp) {
        if (bev.count(k)) continue;
        const auto a = std::uint32_t(k >> 32), b = std::uint32_t(k & 0xffffffffu);
        const auto ia = slid.find(dkey(a, b)), ib = slid.find(dkey(b, a));
        sharp.insert(edgeKey(ia != slid.end() ? ia->second : a, ib != slid.end() ? ib->second : b));
    }
    m.sharp = std::move(sharp);
    compact(m);
    m.validate();
    target = std::move(m);
}

// ---------------------------------------------------------------- Catmull-Clark with creases
inline void subdivide(Mesh& m, unsigned levels) {
    need(levels >= 1 && levels <= 4, "EDITMESH_SUBDIVIDE_LEVELS");
    for (unsigned lv = 0; lv < levels; ++lv) {
        need(m.faces.size() * 4 <= MaxFaces, "EDITMESH_BUDGET");
        const auto nv = m.verts.size();
        std::unordered_map<std::uint64_t, std::vector<std::uint32_t>> edgeFaces;
        std::vector<Vec3> fp(m.faces.size());
        for (std::uint32_t fi = 0; fi < m.faces.size(); ++fi) {
            fp[fi] = faceCenter(m, m.faces[fi]);
            const auto& v = m.faces[fi].v;
            for (std::size_t i = 0; i < v.size(); ++i) edgeFaces[edgeKey(v[i], v[(i + 1) % v.size()])].push_back(fi);
        }
        auto hard = [&](std::uint64_t k) { return edgeFaces[k].size() != 2 || m.sharp.count(k); };
        // edge points
        std::unordered_map<std::uint64_t, std::uint32_t> ep;
        std::vector<Vec3> verts = m.verts;
        for (const auto& [k, fs] : edgeFaces) {
            const auto a = std::uint32_t(k >> 32), b = std::uint32_t(k & 0xffffffffu);
            Vec3 p = (m.verts[a] + m.verts[b]) * 0.5;
            if (!hard(k)) p = (m.verts[a] + m.verts[b] + fp[fs[0]] + fp[fs[1]]) * 0.25;
            ep[k] = std::uint32_t(verts.size());
            verts.push_back(p);
        }
        // vertex points
        std::vector<std::vector<std::uint32_t>> vFaces(nv);
        std::vector<std::vector<std::uint64_t>> vEdges(nv);
        for (std::uint32_t fi = 0; fi < m.faces.size(); ++fi)
            for (auto v : m.faces[fi].v) vFaces[v].push_back(fi);
        for (const auto& [k, fs] : edgeFaces) {
            vEdges[k >> 32].push_back(k);
            vEdges[k & 0xffffffffu].push_back(k);
        }
        for (std::uint32_t v = 0; v < nv; ++v) {
            if (vFaces[v].empty()) continue;
            std::vector<std::uint64_t> hardEdges;
            for (auto k : vEdges[v])
                if (hard(k)) hardEdges.push_back(k);
            const auto& P = m.verts[v];
            if (hardEdges.size() >= 3) continue;  // corner stays
            if (hardEdges.size() == 2) {           // crease / boundary rule
                Vec3 s{0, 0, 0};
                for (auto k : hardEdges) {
                    const auto o = std::uint32_t(k >> 32) == v ? std::uint32_t(k & 0xffffffffu) : std::uint32_t(k >> 32);
                    s = s + m.verts[o];
                }
                verts[v] = P * 0.75 + s * 0.125;
                continue;
            }
            const double n = double(vFaces[v].size());
            Vec3 F{0, 0, 0}, R{0, 0, 0};
            for (auto f : vFaces[v]) F = F + fp[f];
            F = F * (1.0 / n);
            for (auto k : vEdges[v]) {
                const auto a = std::uint32_t(k >> 32), b = std::uint32_t(k & 0xffffffffu);
                R = R + (m.verts[a] + m.verts[b]) * 0.5;
            }
            R = R * (1.0 / double(vEdges[v].size()));
            verts[v] = (F + R * 2.0 + P * (n - 3.0)) * (1.0 / n);
        }
        std::vector<Face> faces;
        std::set<std::uint64_t> sharp;
        for (auto k : m.sharp) {
            if (!ep.count(k)) continue;
            sharp.insert(edgeKey(std::uint32_t(k >> 32), ep[k]));
            sharp.insert(edgeKey(ep[k], std::uint32_t(k & 0xffffffffu)));
        }
        for (std::uint32_t fi = 0; fi < m.faces.size(); ++fi) {
            const auto& v = m.faces[fi].v;
            const auto c = std::uint32_t(verts.size());
            verts.push_back(fp[fi]);
            const auto n = v.size();
            for (std::size_t i = 0; i < n; ++i) {
                const auto prev = v[(i + n - 1) % n], cur = v[i], next = v[(i + 1) % n];
                faces.push_back({{cur, ep[edgeKey(cur, next)], c, ep[edgeKey(prev, cur)]}, m.faces[fi].group});
            }
        }
        m.verts = std::move(verts);
        m.faces = std::move(faces);
        m.sharp = std::move(sharp);
    }
    m.validate();
}

// ---------------------------------------------------------------- whole-mesh modifiers
inline void append(Mesh& dst, const Mesh& src, const Vec3& offset = {0, 0, 0}) {
    need(dst.verts.size() + src.verts.size() <= MaxVerts && dst.faces.size() + src.faces.size() <= MaxFaces,
         "EDITMESH_BUDGET");
    const auto base = std::uint32_t(dst.verts.size());
    for (const auto& p : src.verts) dst.verts.push_back(p + offset);
    for (auto f : src.faces) {
        for (auto& i : f.v) i += base;
        dst.faces.push_back(std::move(f));
    }
    for (auto k : src.sharp) dst.sharp.insert(edgeKey(std::uint32_t(k >> 32) + base, std::uint32_t(k & 0xffffffffu) + base));
}

// Merge vertices closer than `dist` (grid hash) and drop faces that collapse.
inline void weld(Mesh& m, double dist) {
    need(std::isfinite(dist) && dist > 0 && dist <= 1, "EDITMESH_WELD_DISTANCE");
    std::unordered_map<std::uint64_t, std::vector<std::uint32_t>> cells;
    auto cell = [&](const Vec3& p, int dx, int dy, int dz) {
        const auto x = std::int64_t(std::floor(p[0] / dist)) + dx, y = std::int64_t(std::floor(p[1] / dist)) + dy,
                   z = std::int64_t(std::floor(p[2] / dist)) + dz;
        return (std::uint64_t(x & 0x1fffff) << 42) | (std::uint64_t(y & 0x1fffff) << 21) | std::uint64_t(z & 0x1fffff);
    };
    std::vector<std::uint32_t> map(m.verts.size());
    for (std::uint32_t i = 0; i < m.verts.size(); ++i) {
        map[i] = i;
        bool found = false;
        for (int dx = -1; dx <= 1 && !found; ++dx)
            for (int dy = -1; dy <= 1 && !found; ++dy)
                for (int dz = -1; dz <= 1 && !found; ++dz) {
                    auto it = cells.find(cell(m.verts[i], dx, dy, dz));
                    if (it == cells.end()) continue;
                    for (auto j : it->second)
                        if (length(m.verts[i] - m.verts[j]) <= dist) { map[i] = j; found = true; break; }
                }
        if (!found) cells[cell(m.verts[i], 0, 0, 0)].push_back(i);
    }
    std::vector<Face> faces;
    for (auto f : m.faces) {
        Face g{{}, f.group};
        for (auto i : f.v) {
            const auto j = map[i];
            if (g.v.empty() || g.v.back() != j) g.v.push_back(j);
        }
        while (g.v.size() > 1 && g.v.front() == g.v.back()) g.v.pop_back();
        if (g.v.size() >= 3) faces.push_back(std::move(g));
    }
    std::set<std::uint64_t> sharp;
    for (auto k : m.sharp) {
        const auto a = map[k >> 32], b = map[k & 0xffffffffu];
        if (a != b) sharp.insert(edgeKey(a, b));
    }
    m.faces = std::move(faces);
    m.sharp = std::move(sharp);
    compact(m);
}

// Mirror across the plane axis=0 (axis 0/1/2 = X/Y/Z); vertices on the plane are welded.
inline void mirror(Mesh& m, int axis, double weldDist = 1e-4) {
    need(axis >= 0 && axis <= 2, "EDITMESH_MIRROR_AXIS");
    Mesh copy = m;
    for (auto& p : copy.verts) p[axis] = -p[axis];
    for (auto& f : copy.faces) std::reverse(f.v.begin(), f.v.end());
    // faces lying exactly on the mirror plane would double up: drop both copies
    auto onPlane = [&](const Mesh& mm, const Face& f) {
        for (auto i : f.v)
            if (std::abs(mm.verts[i][axis]) > weldDist) return false;
        return true;
    };
    m.faces.erase(std::remove_if(m.faces.begin(), m.faces.end(), [&](const Face& f) { return onPlane(m, f); }), m.faces.end());
    copy.faces.erase(std::remove_if(copy.faces.begin(), copy.faces.end(), [&](const Face& f) { return onPlane(copy, f); }), copy.faces.end());
    for (auto& p : m.verts)
        if (std::abs(p[axis]) <= weldDist) p[axis] = 0;
    for (auto& p : copy.verts)
        if (std::abs(p[axis]) <= weldDist) p[axis] = 0;
    append(m, copy);
    weld(m, weldDist);
    m.validate();
}

inline void arrayLinear(Mesh& m, unsigned count, const Vec3& offset) {
    need(count >= 1 && count <= 1024, "EDITMESH_ARRAY_COUNT");
    for (double x : offset) need(std::isfinite(x) && std::abs(x) <= 1000, "EDITMESH_ARRAY_OFFSET");
    need(m.faces.size() * count <= MaxFaces, "EDITMESH_BUDGET");
    const Mesh one = m;
    for (unsigned i = 1; i < count; ++i) append(m, one, offset * double(i));
    m.validate();
}

// Copies placed along a polyline (cornice dentils, fence posts, chair rows). Local +X follows the
// path tangent, local +Y stays up (world +Y); `spacing` is arc length between copies (0 = `count` evenly).
inline void arrayAlongPath(Mesh& m, const std::vector<Vec3>& path, unsigned count, double spacing = 0,
                           bool closed = false) {
    need(path.size() >= 2 && path.size() <= 4096, "EDITMESH_PATH_POINTS");
    need(std::isfinite(spacing) && spacing >= 0, "EDITMESH_PATH_SPACING");
    std::vector<Vec3> pts = path;
    if (closed) pts.push_back(path.front());
    std::vector<double> acc{0};
    for (std::size_t i = 1; i < pts.size(); ++i) {
        const double l = length(pts[i] - pts[i - 1]);
        need(std::isfinite(l) && l >= MinFeature, "EDITMESH_PATH_DEGENERATE");
        acc.push_back(acc.back() + l);
    }
    const double total = acc.back();
    if (spacing > 0) {
        double intervals = total / spacing;
        need(intervals <= 4096, "EDITMESH_ARRAY_COUNT");
        // A closed path never repeats the first copy at its seam.
        count = closed ? unsigned(std::ceil(intervals - 1e-9))
                       : unsigned(std::floor(intervals + 1e-9)) + 1;
        if (closed && count == 0) count = 1;
    }
    need(count >= 1 && count <= 4096 && m.faces.size() * count <= MaxFaces, "EDITMESH_ARRAY_COUNT");
    const double step = spacing > 0 ? spacing : (closed ? total / count : (count > 1 ? total / (count - 1) : 0));
    const Mesh one = m;
    m = Mesh{};
    for (unsigned c = 0; c < count; ++c) {
        const double s = std::min(total, step * c);
        std::size_t seg = 1;
        while (seg + 1 < acc.size() && acc[seg] < s) ++seg;
        const double t = (s - acc[seg - 1]) / (acc[seg] - acc[seg - 1]);
        const Vec3 pos = pts[seg - 1] * (1 - t) + pts[seg] * t;
        const Vec3 tx = normalized(pts[seg] - pts[seg - 1]);
        Vec3 up{0, 1, 0};
        if (std::abs(dot(tx, up)) > .999) up = {0, 0, 1};
        const Vec3 ty = normalized(up - tx * dot(up, tx)), tz = cross(tx, ty);
        Mesh copy = one;
        for (auto& p : copy.verts) p = pos + tx * p[0] + ty * p[1] + tz * p[2];
        append(m, copy);
    }
    m.validate();
}

// Give an open surface (cloth panel, leaf, shell) real thickness with a closed rim.
inline void solidify(Mesh& m, double thickness) {
    need(std::isfinite(thickness) && std::abs(thickness) >= MinFeature && std::abs(thickness) <= 10,
         "EDITMESH_SOLIDIFY_THICKNESS");
    const auto n = std::uint32_t(m.verts.size());
    std::vector<Vec3> vn(n, Vec3{0, 0, 0});
    for (const auto& f : m.faces) {
        const auto fn = faceNormal(m, f);
        for (auto i : f.v) vn[i] = vn[i] + fn;
    }
    std::unordered_map<std::uint64_t, int> use;
    std::vector<std::pair<std::uint32_t, std::uint32_t>> boundary;
    for (const auto& f : m.faces)
        for (std::size_t i = 0; i < f.v.size(); ++i) ++use[edgeKey(f.v[i], f.v[(i + 1) % f.v.size()])];
    for (const auto& f : m.faces)
        for (std::size_t i = 0; i < f.v.size(); ++i) {
            const auto a = f.v[i], b = f.v[(i + 1) % f.v.size()];
            if (use[edgeKey(a, b)] == 1) boundary.push_back({a, b});
        }
    need(2 * m.verts.size() <= MaxVerts && 2 * m.faces.size() + boundary.size() <= MaxFaces,
         "EDITMESH_BUDGET");
    for (std::uint32_t i = 0; i < n; ++i) m.verts.push_back(m.verts[i] - normalized(vn[i]) * thickness);
    const auto sharp = m.sharp;
    for (auto k : sharp) m.sharp.insert(edgeKey(std::uint32_t(k >> 32) + n, std::uint32_t(k) + n));
    const auto faces = m.faces;
    for (auto f : faces) {
        for (auto& i : f.v) i += n;
        std::reverse(f.v.begin(), f.v.end());
        m.faces.push_back(f);
    }
    for (auto [a, b] : boundary) m.faces.push_back({{b, a, a + n, b + n}});
    if (thickness < 0)
        for (auto& f : m.faces) std::reverse(f.v.begin(), f.v.end());
    m.validate();
}

// ---------------------------------------------------------------- output: triangles with split normals and UVs
struct TriMesh {
    std::vector<Vec3> pos, nrm;
    std::vector<std::uint32_t> idx, group;  // group per triangle
    std::vector<Vec2> uv;  // one per pos, in mesh-local meters; not packed into an atlas
};
inline int dominantAxis(const Vec3& n) {
    int ax = 0;  // ties (including a zero normal): X, then Y, then Z
    for (int k = 1; k < 3; ++k)
        if (std::abs(n[k]) > std::abs(n[ax])) ax = k;
    return ax;
}
inline std::vector<std::array<std::uint32_t, 3>> triangulateFace(const Mesh& m, const Face& f) {
    std::vector<std::array<std::uint32_t, 3>> out;
    if (f.v.size() == 3) return {{f.v[0], f.v[1], f.v[2]}};
    const auto n = faceNormal(m, f);
    const int ax = dominantAxis(n);
    const int u = (ax + 1) % 3, w = (ax + 2) % 3;
    const double s = n[ax] >= 0 ? 1 : -1;
    std::vector<std::uint32_t> poly = f.v;
    auto P = [&](std::uint32_t i) { return std::array<double, 2>{m.verts[i][u], m.verts[i][w]}; };
    auto area = [&](std::uint32_t a, std::uint32_t b, std::uint32_t c) {
        const auto A = P(a), B = P(b), C = P(c);
        return s * ((B[0] - A[0]) * (C[1] - A[1]) - (B[1] - A[1]) * (C[0] - A[0]));
    };
    std::size_t guard = 0;
    while (poly.size() > 3 && guard++ < 100000) {
        bool clipped = false;
        for (std::size_t i = 0; i < poly.size(); ++i) {
            const auto a = poly[(i + poly.size() - 1) % poly.size()], b = poly[i], c = poly[(i + 1) % poly.size()];
            if (area(a, b, c) <= 1e-14) continue;
            bool inside = false;
            for (auto q : poly) {
                if (q == a || q == b || q == c) continue;
                if (area(a, b, q) >= 0 && area(b, c, q) >= 0 && area(c, a, q) >= 0) { inside = true; break; }
            }
            if (inside) continue;
            out.push_back({a, b, c});
            poly.erase(poly.begin() + std::ptrdiff_t(i));
            clipped = true;
            break;
        }
        if (!clipped) {  // degenerate / non-planar remainder: fan, never drop area
            for (std::size_t i = 1; i + 1 < poly.size(); ++i) out.push_back({poly[0], poly[i], poly[i + 1]});
            return out;
        }
    }
    out.push_back({poly[0], poly[1], poly[2]});
    return out;
}
// Normals are smoothed across edges whose dihedral angle is below `smoothAngleDeg`, and never across creases.
inline TriMesh triangulate(const Mesh& m, double smoothAngleDeg = 35,
                           std::vector<std::size_t>* faceEnds = nullptr,
                           std::vector<std::uint32_t>* sourceVertices = nullptr) {
    if (faceEnds) faceEnds->clear();
    if (sourceVertices) sourceVertices->clear();
    TriMesh t;
    const double cosLimit = std::cos(smoothAngleDeg * kPi / 180);
    std::vector<Vec3> fn(m.faces.size());
    std::vector<std::vector<std::uint32_t>> vFaces(m.verts.size());
    for (std::uint32_t i = 0; i < m.faces.size(); ++i) {
        fn[i] = faceNormal(m, m.faces[i]);
        for (auto v : m.faces[i].v) vFaces[v].push_back(i);
    }
    // crease neighbours per vertex (empty for most meshes)
    std::vector<std::vector<std::uint32_t>> creaseNb(m.sharp.empty() ? 0 : m.verts.size());
    for (auto k : m.sharp) {
        const auto a = std::uint32_t(k >> 32), b = std::uint32_t(k & 0xffffffffu);
        creaseNb[a].push_back(b);
        creaseNb[b].push_back(a);
    }
    auto contains = [&](std::uint32_t face, std::uint32_t v) {
        const auto& fv = m.faces[face].v;
        return std::find(fv.begin(), fv.end(), v) != fv.end();
    };
    auto sharesCrease = [&](std::uint32_t v, std::uint32_t f, std::uint32_t g) {
        for (auto o : creaseNb[v])
            if (contains(f, o) && contains(g, o)) return true;
        return false;
    };
    for (std::uint32_t fi = 0; fi < m.faces.size(); ++fi) {
        const auto& fv = m.faces[fi].v;
        const auto start = std::uint32_t(t.pos.size());
        const auto inherited = m.faces[fi].uvAxis;
        const int ax = inherited >= 0 && inherited <= 2 ? inherited : dominantAxis(fn[fi]);
        const int u = (ax + 1) % 3, w = (ax + 2) % 3;
        const double sign = fn[fi][ax] < 0 ? -1 : 1;
        // Per-face corners already have independent indices: never weld UVs across sharp
        // edges, even if a coplanar crease has identical coordinates on both sides.
        // Non-sharp faces on the same signed axis agree in UV space.
        for (auto v : fv) {
            Vec3 n{0, 0, 0};
            for (auto g : vFaces[v])
                if (dot(fn[g], fn[fi]) >= cosLimit && (creaseNb.empty() || g == fi || !sharesCrease(v, fi, g))) n = n + fn[g];
            t.pos.push_back(m.verts[v]);
            if (sourceVertices) sourceVertices->push_back(v);
            t.nrm.push_back(normalized(n));
            t.uv.push_back({m.verts[v][u], sign * m.verts[v][w]});
        }
        for (const auto& tri : triangulateFace(m, m.faces[fi])) {
            for (auto v : tri)
                t.idx.push_back(start + std::uint32_t(std::find(fv.begin(), fv.end(), v) - fv.begin()));
            t.group.push_back(m.faces[fi].group);
        }
        if (faceEnds) faceEnds->push_back(t.idx.size());
    }
    return t;
}

// A vertex link must be one cycle (interior) or one chain (boundary).
// Directed-edge uniqueness alone misses two otherwise valid fans touching at one vertex.
inline void validateModifierMesh(const Mesh& m) {
    m.validate();
    need(!m.faces.empty(), "EDITMESH_STACK_EMPTY");
    using Index = std::uint32_t;
    std::vector<std::map<Index, Index>> links(m.verts.size());
    for (const auto& f : m.faces) {
        std::set<Index> corners;
        for (std::size_t j = 0, n = f.v.size(); j < n; ++j) {
            need(corners.insert(f.v[j]).second, "EDITMESH_STACK_REPEATED_CORNER");
            links[f.v[j]].emplace(f.v[(j + n - 1) % n], f.v[(j + 1) % n]);
        }
        const auto normal = faceNormal(m, f);
        for (const auto& tri : triangulateFace(m, f)) {
            const auto area = cross(m.verts[tri[1]] - m.verts[tri[0]], m.verts[tri[2]] - m.verts[tri[0]]);
            need(length(area) > 1e-15, "EDITMESH_STACK_DEGENERATE_TRIANGLE");
            need(dot(area, normal) > 0, "EDITMESH_STACK_TRIANGLE_NORMAL");
        }
    }
    for (const auto& link : links) {
        if (link.empty()) continue;
        std::set<Index> ends;
        for (const auto& [from, to] : link) ends.insert(to);
        auto start = link.begin()->first;
        unsigned boundaries = 0;
        for (const auto& [from, to] : link)
            if (!ends.count(from)) { start = from; ++boundaries; }
        need(boundaries <= 1, "EDITMESH_STACK_VERTEX_FAN");
        auto at = start;
        std::size_t visited = 0;
        for (auto it = link.find(at); it != link.end(); it = link.find(at)) {
            ++visited;
            at = it->second;
            if (at == start) break;
        }
        need(visited == link.size(), "EDITMESH_STACK_VERTEX_FAN");
    }
}

enum class BooleanOp { Union, Difference, Intersection };
#ifdef SOLUM_ANVIL_HAS_MANIFOLD
// `groups[id]` / `uvAxes[id]`: role and UV chart axis of the authored face behind Manifold face id `id`.
inline manifold::Manifold booleanSolid(const Mesh& mesh, std::vector<std::uint32_t>& groups,
                                       std::vector<std::int8_t>* uvAxes = nullptr) {
    validateModifierMesh(mesh);
    manifold::MeshGL64 data;
    for (const auto& p : mesh.verts) data.vertProperties.insert(data.vertProperties.end(), p.begin(), p.end());
    for (const auto& face : mesh.faces) {
        const auto id = groups.size();
        groups.push_back(face.group);
        if (uvAxes)
            uvAxes->push_back(face.uvAxis >= 0 && face.uvAxis <= 2 ? face.uvAxis
                                                                   : std::int8_t(dominantAxis(faceNormal(mesh, face))));
        for (const auto& tri : triangulateFace(mesh, face)) {
            need(data.faceID.size() < MaxFaces, "EDITMESH_BOOLEAN_BUDGET");
            data.triVerts.insert(data.triVerts.end(), tri.begin(), tri.end());
            data.faceID.push_back(id);
        }
    }
    manifold::Manifold solid(data);
    need(solid.Status() == manifold::Manifold::Error::NoError && solid.Volume() > 0,
         "EDITMESH_BOOLEAN_REQUIRES_SOLID");
    return solid;
}
#endif

// Union / difference / intersection of two closed solids; neither input is touched. Every output triangle keeps the
// role (group) and UV chart axis of the authored face it was cut from: walls of a cut carry the operand's role and
// chart. A result with no volume (e.g. disjoint intersection) is EDITMESH_BOOLEAN_EMPTY, never an empty mesh.
inline Mesh booleanMesh(const Mesh& mesh, const Mesh& operand, BooleanOp op) {
#ifdef SOLUM_ANVIL_HAS_MANIFOLD
    std::vector<std::uint32_t> groups;
    std::vector<std::int8_t> uvAxes;
    const auto a = booleanSolid(mesh, groups, &uvAxes), b = booleanSolid(operand, groups, &uvAxes);
    const auto result = op == BooleanOp::Union ? a + b : op == BooleanOp::Difference ? a - b : a ^ b;
    need(result.Status() == manifold::Manifold::Error::NoError, "EDITMESH_BOOLEAN_FAILED");
    need(!result.IsEmpty() && result.Volume() > 0, "EDITMESH_BOOLEAN_EMPTY");
    need(result.NumVert() <= MaxVerts && result.NumTri() <= MaxFaces, "EDITMESH_BOOLEAN_BUDGET");
    const auto data = result.GetMeshGL64();
    Mesh out;
    // Position-only inputs: no property seams to merge on conversion back to the edit mesh.
    need(data.mergeFromVert.empty() && data.numProp == 3, "EDITMESH_BOOLEAN_MESH_FORMAT");
    for (std::size_t i = 0; i < data.vertProperties.size(); i += 3)
        out.verts.push_back({data.vertProperties[i], data.vertProperties[i+1], data.vertProperties[i+2]});
    for (std::size_t i = 0; i < data.faceID.size(); ++i) {
        need(data.faceID[i] < groups.size(), "EDITMESH_BOOLEAN_FACE_ID");
        Face f;
        f.group = groups[data.faceID[i]];
        f.uvAxis = uvAxes[data.faceID[i]];
        for (unsigned j = 0; j < 3; ++j) f.v.push_back(std::uint32_t(data.triVerts[3*i+j]));
        out.faces.push_back(std::move(f));
    }
    need(out.faces.size() == result.NumTri(), "EDITMESH_BOOLEAN_MESH_FORMAT");
    need(stats(out).closed, "EDITMESH_BOOLEAN_NOT_CLOSED");
    return out;
#else
    (void)mesh; (void)operand; (void)op;
    throw std::invalid_argument("EDITMESH_BOOLEAN_BACKEND_UNAVAILABLE");
#endif
}

// ---------------------------------------------------------------- non-destructive modifier stack
struct Modifier {
    enum class Kind { Mirror, Array, ArrayPath, Solidify, Subdivide, Weld, Boolean };
    Kind kind = Kind::Mirror;
    bool enabled = true;
    int axis = 0;
    unsigned count = 1, levels = 1;
    double amount = 0, spacing = 0;
    bool closed = false;
    Vec3 offset{0, 0, 0};
    std::vector<Vec3> path;
    BooleanOp booleanOp = BooleanOp::Difference;
    Mesh operand;
};
#ifdef SOLUM_ANVIL_BENCH
// Host benchmark hook; neither clocks nor observers enter production builds.
std::uint64_t benchmarkClock();
void benchmarkStep(const char* type, const std::string& name, std::uint64_t start, const Mesh& mesh);
#endif
// The base mesh is never modified; the stack is re-evaluated (cheap for authoring sizes).
inline Mesh evaluate(const Mesh& base, const std::vector<Modifier>& stack) {
    need(stack.size() <= 32, "EDITMESH_STACK_DEPTH");
    base.validate();
    Mesh m = base;
    bool active = false;
    for (const auto& md : stack) {
        if (!md.enabled) continue;
        active = true;
#ifdef SOLUM_ANVIL_BENCH
        const auto started = benchmarkClock();
#endif
        switch (md.kind) {
            case Modifier::Kind::Mirror: mirror(m, md.axis, md.amount > 0 ? md.amount : 1e-4); break;
            case Modifier::Kind::Array: arrayLinear(m, md.count, md.offset); break;
            case Modifier::Kind::ArrayPath: arrayAlongPath(m, md.path, md.count, md.spacing, md.closed); break;
            case Modifier::Kind::Solidify: solidify(m, md.amount); break;
            case Modifier::Kind::Subdivide: subdivide(m, md.levels); break;
            case Modifier::Kind::Weld: weld(m, md.amount); break;
            case Modifier::Kind::Boolean: m = booleanMesh(m, md.operand, md.booleanOp); break;
        }
#ifdef SOLUM_ANVIL_BENCH
        benchmarkStep("modifier", std::to_string(static_cast<int>(md.kind)), started, m);
#endif
    }
    if (active) validateModifierMesh(m);
    return m;
}

}  // namespace solum::creator::editmesh
