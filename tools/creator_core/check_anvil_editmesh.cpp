// Host check for SolumAnvilEditMesh.h: builds models only through editing ops, checks topology/volume,
// times every op on this device (Termux host = the phone CPU), writes OBJ + JSON report.
//   clang++ -std=c++17 -O2 -Wall -Wextra -Werror tools/creator_core/check_anvil_editmesh.cpp -o /tmp/em && /tmp/em <outdir>
// Boolean cases (18-20) need Manifold: bash tools/creator_core/check_anvil_editmesh.sh
#include "../../apps/engine/src/main/cpp/creator/SolumAnvilEditMesh.h"
#include <chrono>
#include <cstdio>
#include <fstream>
#include <functional>
#include <iostream>
#include <sstream>

using namespace solum::creator::editmesh;
static int failures = 0;
static std::ostringstream report;
static bool firstCase = true;

static void check(bool ok, const std::string& what) {
    if (!ok) { ++failures; std::cerr << "FAIL " << what << "\n"; }
}
template <class F> static double timed(F&& f) {
    const auto t0 = std::chrono::steady_clock::now();
    f();
    return std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now() - t0).count();
}
static void writeObj(const Mesh& m, const std::string& path) {
    const auto t = triangulate(m, 35);
    std::ofstream o(path);
    for (const auto& p : t.pos) o << "v " << p[0] << ' ' << p[1] << ' ' << p[2] << "\n";
    for (const auto& uv : t.uv) o << "vt " << uv[0] << ' ' << uv[1] << "\n";
    for (const auto& n : t.nrm) o << "vn " << n[0] << ' ' << n[1] << ' ' << n[2] << "\n";
    for (std::size_t i = 0; i < t.idx.size(); i += 3) {
        o << "f";
        for (std::size_t j = i; j < i + 3; ++j) {
            const auto v = t.idx[j] + 1;
            o << ' ' << v << '/' << v << '/' << v;
        }
        o << '\n';
    }
}
static void record(const std::string& name, const Mesh& m, double ms, const std::string& dir, bool expectClosed) {
    const auto s = stats(m);
    const auto tris = triangulate(m).idx.size() / 3;
    check(!expectClosed || s.closed, name + " closed");
    if (expectClosed) check(s.euler % 2 == 0, name + " euler even");
    writeObj(m, dir + "/" + name + ".obj");
    report << (firstCase ? "" : ",\n") << "  {\"case\":\"" << name << "\",\"ms\":" << ms << ",\"verts\":" << s.verts
           << ",\"faces\":" << s.faces << ",\"tris\":" << tris << ",\"closed\":" << (s.closed ? "true" : "false")
           << ",\"euler\":" << s.euler << ",\"volume_m3\":" << s.volume << "}";
    firstCase = false;
    std::printf("%-22s %8.3f ms  v=%-6zu f=%-6zu tris=%-6zu closed=%d euler=%ld vol=%.5f\n", name.c_str(), ms, s.verts,
                s.faces, tris, int(s.closed), s.euler, s.volume);
}
// Find an edge parallel to `axis` spanning coordinate c; returns (a,b) with a on the lower side.
static std::pair<std::uint32_t, std::uint32_t> edgeAcross(const Mesh& m, int axis, double c) {
    for (const auto& f : m.faces)
        for (std::size_t i = 0; i < f.v.size(); ++i) {
            auto a = f.v[i], b = f.v[(i + 1) % f.v.size()];
            const auto d = m.verts[b] - m.verts[a];
            if (std::abs(std::abs(normalized(d)[axis]) - 1) > 1e-9) continue;
            if (m.verts[a][axis] > m.verts[b][axis]) std::swap(a, b);
            if (m.verts[a][axis] < c - 1e-9 && m.verts[b][axis] > c + 1e-9) return {a, b};
        }
    throw std::invalid_argument("TEST_EDGE_NOT_FOUND");
}
static void cutAt(Mesh& m, int axis, double c) {
    const auto [a, b] = edgeAcross(m, axis, c);
    loopCut(m, a, b, (c - m.verts[a][axis]) / (m.verts[b][axis] - m.verts[a][axis]));
}

static void checkBoxUv() {
    // Unequal sides and a non-origin center catch face-size normalization and recentering.
    Mesh m = box({2, 3, 5}, {7, -4, 9});
    cutAt(m, 0, 7);
    const auto t = triangulate(m), rerun = triangulate(m, 180);
    check(t.pos == rerun.pos && t.idx == rerun.idx && t.uv == rerun.uv,
          "box UV repeatable and independent of normal smoothing");
    check(t.uv.size() == t.pos.size(), "one UV per output vertex");
    if (t.uv.size() != t.pos.size()) return;
    constexpr double maxRelativeDistortion = 1e-12;
    for (std::size_t i = 0; i < t.idx.size(); i += 3) {
        for (std::size_t j = 0; j < 3; ++j) {
            const auto a = t.idx[i + j], b = t.idx[i + (j + 1) % 3];
            const double meters = length(t.pos[b] - t.pos[a]);
            const double uvLength = std::hypot(t.uv[b][0] - t.uv[a][0], t.uv[b][1] - t.uv[a][1]);
            check(std::abs(uvLength / meters - 1) <= maxRelativeDistortion, "axis-aligned UV distortion");
        }
        const auto a = t.idx[i], b = t.idx[i + 1], c = t.idx[i + 2];
        const double signedArea2 = (t.uv[b][0] - t.uv[a][0]) * (t.uv[c][1] - t.uv[a][1])
                                 - (t.uv[b][1] - t.uv[a][1]) * (t.uv[c][0] - t.uv[a][0]);
        check(signedArea2 > 0, "box UV preserves winding on all signed axes");
    }

    // Two +Z faces, with a coplanar sharp edge (1, 2). The chart coordinates
    // still match in meters, but each side owns separate UV indices at both ends.
    Mesh panel{{{3, 4, 0}, {4, 4, 0}, {4, 6, 0}, {3, 6, 0}, {5, 4, 0}, {5, 6, 0}},
               {{{0, 1, 2, 3}}, {{1, 4, 5, 2}}}, {edgeKey(1, 2)}};
    const auto seam = triangulate(panel);
    check(seam.uv == std::vector<Vec2>{{3, 4}, {4, 4}, {4, 6}, {3, 6},
                                       {4, 4}, {5, 4}, {5, 6}, {4, 6}}, "coplanar box UV in meters");
    check(seam.idx.size() == 12 && std::all_of(seam.idx.begin(), seam.idx.begin() + 6, [](auto v) { return v < 4; })
          && std::all_of(seam.idx.begin() + 6, seam.idx.end(), [](auto v) { return v >= 4 && v < 8; }),
          "sharp edge has independent UV indices on each side");
}

#ifdef SOLUM_ANVIL_HAS_MANIFOLD
static Modifier booleanModifier(BooleanOp op, Mesh operand) {
    Modifier md;
    md.kind = Modifier::Kind::Boolean;
    md.booleanOp = op;
    md.operand = std::move(operand);
    return md;
}
static bool sameMesh(const Mesh& a, const Mesh& b) {
    if (a.verts != b.verts || a.faces.size() != b.faces.size() || a.sharp != b.sharp) return false;
    for (std::size_t i = 0; i < a.faces.size(); ++i)
        if (a.faces[i].v != b.faces[i].v || a.faces[i].group != b.faces[i].group ||
            a.faces[i].uvAxis != b.faces[i].uvAxis) return false;
    return true;
}
static std::string firstLint(const LintReport& r) { return r.clean() ? "" : " (" + r.findings[0].code + ")"; }
// Closed, lint clean, Manifold accepts it again; every face keeps a known role and a UV chart axis that is
// its own dominant normal axis (ties allowed), so the cut walls are textured like their authored faces.
static void checkBooleanResult(const std::string& name, const Mesh& m, const std::set<std::uint32_t>& roles) {
    const auto r = lint(m);
    check(r.clean(), name + ": lint clean after Boolean" + firstLint(r));
    check(stats(m).closed && stats(m).volume > 0, name + ": closed solid");
    try {
        validateModifierMesh(m);
        std::vector<std::uint32_t> groups;
        check(booleanSolid(m, groups).Status() == manifold::Manifold::Error::NoError, name + ": Manifold re-accepts result");
    } catch (const std::exception& e) {
        check(false, name + ": result rejected " + e.what());
    }
    std::set<std::uint32_t> seen;
    for (const auto& f : m.faces) {
        seen.insert(f.group);
        const auto n = faceNormal(m, f);
        const bool axisOk = f.uvAxis >= 0 && f.uvAxis <= 2 &&
                            std::abs(n[f.uvAxis]) >= std::max({std::abs(n[0]), std::abs(n[1]), std::abs(n[2])}) - 1e-6;
        if (!axisOk) { check(false, name + ": cut face lost its UV chart axis"); break; }
    }
    check(seen == roles, name + ": face roles carried through the cut");
    const auto t = triangulate(m);
    check(t.uv.size() == t.pos.size() && t.group.size() * 3 == t.idx.size(), name + ": render mesh with UV and roles");
}
// Cylinder lying along +Z from z = 0 (cylinder() stands along +Y): proper rotation, winding kept.
static Mesh cylinderZ(double radius, double depth, unsigned segments, const Vec3& base) {
    Mesh c = cylinder(radius, depth, segments);
    for (auto& p : c.verts) p = base + Vec3{p[0], -p[2], p[1]};
    return c;
}
static void checkBooleans(const std::string& dir) {
    constexpr std::uint32_t Wall = 1, Reveal = 2, Glass = 3;
    // 18. Arch in a wall: the cutter is itself a union (jamb box + 32-gon crown), then cut out of the wall.
    {
        Mesh wall = box({4, 3, .5}, {0, 1.5, 0});
        for (auto& f : wall.faces) f.group = Wall;
        Mesh jambs = box({1.16, 1.8, 1}, {0, .7, 0});
        Mesh crown = cylinderZ(.6, 1, 32, {0, 1.6, -.5});
        for (auto& f : jambs.faces) f.group = Reveal;
        for (auto& f : crown.faces) f.group = Reveal;
        const Mesh wallBefore = wall, jambsBefore = jambs;
        Mesh cutter, arch;
        const double msUnion = timed([&] { cutter = evaluate(jambs, {booleanModifier(BooleanOp::Union, crown)}); });
        record("18a_arch_cutter_union", cutter, msUnion, dir, true);
        check(sameMesh(jambs, jambsBefore), "arch: union keeps its base mesh");
        checkBooleanResult("arch cutter", cutter, {Reveal});
        check(stats(cutter).volume > stats(jambs).volume && stats(cutter).volume < stats(jambs).volume + stats(crown).volume,
              "arch: union volume between parts and their sum");
        const double ms = timed([&] { arch = evaluate(wall, {booleanModifier(BooleanOp::Difference, cutter)}); });
        record("18_arch_in_wall", arch, ms, dir, true);
        check(sameMesh(wall, wallBefore), "arch: difference keeps the source wall");
        checkBooleanResult("arch in wall", arch, {Wall, Reveal});
        Mesh inside;
        const double msIntersect = timed([&] { inside = evaluate(wall, {booleanModifier(BooleanOp::Intersection, cutter)}); });
        record("18b_arch_intersect", inside, msIntersect, dir, true);
        checkBooleanResult("arch intersect", inside, {Wall, Reveal});
        check(std::abs(stats(arch).volume + stats(inside).volume - stats(wall).volume) < 1e-9,
              "arch: difference + intersection = wall volume");
        check(stats(arch).euler == 2, "arch: doorway down to the floor leaves one genus-0 solid (euler 2)");
        for (const auto& f : arch.faces) {  // reveal faces are the opening's walls: none faces the street
            if (f.group == Reveal && std::abs(faceNormal(arch, f)[2]) > 1e-9) {
                check(false, "arch: reveal role only on the opening walls");
                break;
            }
        }
    }
    // 19. Window in a cylinder: hollow tower (tube by difference), then a window box through its wall.
    {
        Mesh tower = cylinder(1.5, 4, 32);
        for (auto& f : tower.faces) f.group = Wall;
        Mesh bore = cylinder(1.2, 4.4, 32, {0, -.2, 0});
        for (auto& f : bore.faces) f.group = Reveal;
        Mesh window = box({.6, 1.2, 1}, {0, 2, 1.35});  // through the +Z wall, facing the preview camera
        for (auto& f : window.faces) f.group = Glass;
        const Mesh towerBefore = tower;
        Mesh m;
        const double ms = timed([&] {
            m = evaluate(tower, {booleanModifier(BooleanOp::Difference, bore), booleanModifier(BooleanOp::Difference, window)});
        });
        record("19_window_in_cylinder", m, ms, dir, true);
        check(sameMesh(tower, towerBefore), "window: source tower kept");
        checkBooleanResult("window in cylinder", m, {Wall, Reveal, Glass});
        check(stats(m).euler == -2, "window: tube with a window has genus 2 (euler -2)");
        const auto tube = evaluate(tower, {booleanModifier(BooleanOp::Difference, bore)});
        check(stats(tube).volume - stats(m).volume > 0 && stats(tube).volume - stats(m).volume < 1 * 1.2 * .6,
              "window: removed volume within the window box");
    }
    // 20. Empty intersection: stable code, base untouched, nothing published.
    {
        Mesh wall = box({4, 3, .5}, {0, 1.5, 0});
        const Mesh before = wall;
        std::string code;
        const double ms = timed([&] {
            try {
                evaluate(wall, {booleanModifier(BooleanOp::Intersection, box({1, 1, 1}, {10, 0, 0}))});
            } catch (const std::invalid_argument& e) {
                code = e.what();
            }
        });
        check(code == "EDITMESH_BOOLEAN_EMPTY", "empty intersection -> EDITMESH_BOOLEAN_EMPTY, got '" + code + "'");
        check(sameMesh(wall, before), "empty intersection keeps the source");
        report << (firstCase ? "" : ",\n") << "  {\"case\":\"20_empty_intersection\",\"ms\":" << ms
               << ",\"error\":\"" << code << "\"}";
        firstCase = false;
        std::printf("%-22s %8.3f ms  error=%s\n", "20_empty_intersection", ms, code.c_str());
    }
}
#endif

int main(int argc, char** argv) {
    const std::string dir = argc > 1 ? argv[1] : ".";
    try {
        checkBoxUv();
        // 1. Recessed wall panel: inset + negative extrude (the a08 wall detail as direct editing).
        {
            Mesh m;
            const double ms = timed([&] {
                m = box({1.2, 2.4, 0.08}, {0, 1.2, 0});
                std::uint32_t front = 0;
                for (std::uint32_t i = 0; i < m.faces.size(); ++i)
                    if (faceNormal(m, m.faces[i])[2] < -.9) front = i;
                insetFaces(m, {front}, 0.12);
                extrudeRegion(m, {front}, -0.025);
                insetFaces(m, {front}, 0.04);
                extrudeRegion(m, {front}, 0.012);
            });
            record("01_panel_recess", m, ms, dir, true);
            check(std::abs(stats(m).volume - (1.2 * .08 * 2.4 - .96 * 2.16 * .025 + .88 * 2.08 * .012)) < 1e-6,
                  "panel volume exact");
        }
        // 2. Table from one slab: loop cuts isolate corners, bottom corner faces extrude into legs.
        {
            Mesh m;
            const double ms = timed([&] {
                m = box({1.2, 0.05, 0.8}, {0, 0.75, 0});
                cutAt(m, 0, -0.52); cutAt(m, 0, 0.52); cutAt(m, 2, -0.32); cutAt(m, 2, 0.32);
                std::vector<std::uint32_t> legs;
                for (std::uint32_t i = 0; i < m.faces.size(); ++i) {
                    const auto c = faceCenter(m, m.faces[i]);
                    if (faceNormal(m, m.faces[i])[1] < -.9 && std::abs(c[0]) > .52 && std::abs(c[2]) > .32) legs.push_back(i);
                }
                check(legs.size() == 4, "table finds 4 leg faces");
                for (auto f : legs) extrudeRegion(m, {f}, 0.70);
            });
            record("02_table_from_slab", m, ms, dir, true);
            check(std::abs(stats(m).lo[1] - 0.025) < 1e-9, "table legs reach floor");
        }
        // 3. Soft hard-surface: cube + support loops + Catmull-Clark (bevel-like rounded edges).
        {
            Mesh m;
            const double ms = timed([&] {
                m = box({0.6, 0.6, 0.6}, {0, .3, 0});
                for (int ax = 0; ax < 3; ++ax) {
                    const double lo = ax == 1 ? 0 : -.3;
                    cutAt(m, ax, lo + .04);
                    cutAt(m, ax, lo + .56);
                }
                subdivide(m, 2);
            });
            record("03_rounded_cube", m, ms, dir, true);
        }
        // 4. Creased cube: all edges sharp -> subdivision must keep the exact cube volume.
        {
            Mesh m;
            const double ms = timed([&] {
                m = box({0.5, 0.5, 0.5});
                for (const auto& f : m.faces)
                    for (std::size_t i = 0; i < f.v.size(); ++i) m.sharp.insert(edgeKey(f.v[i], f.v[(i + 1) % f.v.size()]));
                subdivide(m, 2);
            });
            record("04_creased_cube", m, ms, dir, true);
            check(std::abs(stats(m).volume - .125) < 1e-9, "crease keeps cube volume");
        }
        // 5. Mirror modifier: half of an arched back, mirrored and welded into one closed body.
        {
            Mesh half;
            Mesh m;
            const double ms = timed([&] {
                half = box({0.3, 0.9, 0.06}, {0.15, 0.45, 0});
                cutAt(half, 1, 0.6);
                std::uint32_t outer = 0;
                for (std::uint32_t i = 0; i < half.faces.size(); ++i) {
                    const auto c = faceCenter(half, half.faces[i]);
                    if (faceNormal(half, half.faces[i])[0] > .9 && c[1] > .6) outer = i;
                }
                extrudeRegion(half, {outer}, 0.12);
                Modifier mir;
                mir.kind = Modifier::Kind::Mirror;
                mir.axis = 0;
                m = evaluate(half, {mir});
            });
            record("05_mirror_back", m, ms, dir, true);
            check(half.faces.size() < m.faces.size(), "stack leaves base untouched");
        }
        // 6. Array along a path: dentils along a semicircular cornice (a08 Ceiling_Trim gap).
        {
            Mesh m;
            const double ms = timed([&] {
                Mesh dentil = box({0.04, 0.06, 0.05});
                std::vector<Vec3> arc;
                for (int i = 0; i <= 48; ++i) {
                    const double a = kPi * i / 48;
                    arc.push_back({1.2 * std::cos(a), 0, 1.2 * std::sin(a)});
                }
                Modifier path;
                path.kind = Modifier::Kind::ArrayPath;
                path.path = arc;
                path.spacing = 0.09;
                m = evaluate(dentil, {path});
            });
            record("06_dentils_on_arc", m, ms, dir, true);
            check(m.faces.size() == 6 * 42, "dentil count by spacing");
        }
        // 7. Solidify: a waved open cloth panel gets real thickness and a closed rim.
        {
            Mesh m;
            const double ms = timed([&] {
                m = grid(1.0, 0.7, 24, 16, {0, 0.5, 0});
                for (auto& p : m.verts) p[1] += 0.05 * std::sin(p[0] * 9) * std::cos(p[2] * 7);
                solidify(m, 0.004);
            });
            record("07_cloth_solidify", m, ms, dir, true);
        }
        // 8. Stress timing: dense subdivided chair-sized mesh, the kind a phone edit must stay fast on.
        {
            Mesh m;
            const double ms = timed([&] {
                m = cylinder(0.25, 0.45, 24);
                subdivide(m, 3);
            });
            record("08_stress_subdiv3", m, ms, dir, true);
            double triMs = timed([&] { (void)triangulate(m); });
            std::printf("%-22s %8.3f ms  (triangulate + split normals)\n", "08_triangulate", triMs);
            report << ",\n  {\"case\":\"08_triangulate\",\"ms\":" << triMs << "}";
        }
        // 9. Errors are reported, never silently clamped.
        {
            Mesh m = box({1, 1, 1});
            bool threw = false;
            try { insetFaces(m, {0}, 0.6); } catch (const std::invalid_argument& e) { threw = std::string(e.what()).rfind("EDITMESH_INSET", 0) == 0; }
            check(threw, "too-large inset rejected with code");
        }
        // 10. Bevel, chamfer of every cube edge: 6 shrunk faces + 12 strips + 8 corner triangles, exact volume
        //     L^3 - 6 L w^2 + 16/3 w^3 (L = 1, w = 0.1).
        {
            Mesh m;
            const double ms = timed([&] {
                m = box({1, 1, 1});
                bevelEdges(m, edgesByAngle(m, 45), 0.1, 1);
            });
            record("10_bevel_chamfer_cube", m, ms, dir, true);
            const auto s = stats(m);
            check(s.faces == 26 && s.verts == 24 && s.euler == 2, "chamfer cube: 26 faces, 24 verts, euler 2");
            check(std::abs(s.volume - (1 - 6 * .01 + 16.0 / 3 * .001)) < 1e-9, "chamfer cube volume exact");
        }
        // 11. Rounded bevel, 3 segments: 6 + 12*3 + 8 faces, volume between the chamfered cube and the cube.
        {
            Mesh m;
            const double ms = timed([&] {
                m = box({1, 1, 1});
                bevelEdges(m, edgesByAngle(m, 45), 0.1, 3);
            });
            record("11_bevel_round_cube", m, ms, dir, true);
            const auto s = stats(m);
            check(s.faces == 6 + 12 * 3 + 8 && s.euler == 2, "round bevel cube: 50 faces, euler 2");
            check(s.volume > 1 - 6 * .01 + 16.0 / 3 * .001 + 1e-3 && s.volume < 1, "round bevel volume in range");
        }
        // 12. One edge only: its ends split onto the neighbour edges; closed 7-face solid, prism w^2/2 removed.
        {
            Mesh m;
            const double ms = timed([&] {
                m = box({1, 1, 1});
                bevelEdges(m, {{0, 1}}, 0.1, 1);
            });
            record("12_bevel_one_edge", m, ms, dir, true);
            const auto s = stats(m);
            check(s.faces == 7 && s.verts == 10, "one-edge bevel: 7 faces, 10 verts");
            check(std::abs(s.volume - (1 - .005)) < 1e-9, "one-edge bevel volume exact");
        }
        // 13. Bevel through a loop-cut vertex (straight edge split in two): arc shared, no cap there,
        //     same solid as the uncut 2-segment bevel.
        {
            Mesh plain = box({1, 1, 1});
            bevelEdges(plain, edgesByAngle(plain, 45), 0.1, 2);
            const double roundUncut = stats(plain).volume;
            Mesh m;
            const double ms = timed([&] {
                m = box({1, 1, 1});
                cutAt(m, 0, 0.0);
                bevelEdges(m, edgesByAngle(m, 45), 0.1, 2);
            });
            record("13_bevel_through_cut", m, ms, dir, true);
            const auto s = stats(m);
            check(s.faces == 10 + 16 * 2 + 8, "bevel through cut: 50 faces");
            check(std::abs(s.volume - roundUncut) < 1e-9, "bevel through cut keeps the uncut volume");
        }
        // 14. Bevel errors: stable codes, and the mesh is left untouched (no half-applied edit).
        {
            Mesh m = box({1, 1, 1});
            const auto sharpEdges = edgesByAngle(m, 45);
            check(sharpEdges.size() == 12, "cube has 12 hard edges");
            auto code = [&](const EdgeList& e, double w, unsigned seg) {
                try { bevelEdges(m, e, w, seg); } catch (const std::invalid_argument& ex) { return std::string(ex.what()); }
                return std::string("OK");
            };
            for (double w : {0.5, 0.8}) {
                const auto c = code(sharpEdges, w, 2);
                check(c == "EDITMESH_BEVEL_TOO_LARGE", "bevel width " + std::to_string(w) + " -> EDITMESH_BEVEL_TOO_LARGE, got " + c);
            }
            check(code(sharpEdges, 0, 1) == "EDITMESH_BEVEL_WIDTH", "zero width -> EDITMESH_BEVEL_WIDTH");
            check(code(sharpEdges, .1, 0) == "EDITMESH_BEVEL_SEGMENTS", "0 segments -> EDITMESH_BEVEL_SEGMENTS");
            check(code({{0, 7}}, .1, 1) == "EDITMESH_BEVEL_EDGE", "non-edge -> EDITMESH_BEVEL_EDGE");
            check(code({}, .1, 1) == "EDITMESH_SELECTION_EMPTY", "empty -> EDITMESH_SELECTION_EMPTY");
            check(m.faces.size() == 6 && m.verts.size() == 8 && stats(m).closed, "failed bevel leaves mesh untouched");
        }
        // 15. A two-face ridge may end at the rim, but the rim itself is not a selectable bevel edge.
        for (unsigned seg : {1u, 3u}) {
            Mesh m = grid(2, 1, 2, 1);
            for (auto& p : m.verts) p[1] = -std::abs(p[0]);
            m.sharp.insert(edgeKey(0, 1));
            const double ms = timed([&] { bevelEdges(m, {{1, 4}}, .1, seg); });
            record("15_open_ridge_" + std::to_string(seg), m, ms, dir, false);
            const auto s = stats(m);
            check(!s.closed && s.euler == 1 && s.boundaryEdges == 6 + 2 * seg && s.faces == 2 + seg,
                  "open ridge: strip ends follow the rim");
            const auto crease = m.sharp.empty() ? edgeKey(0, 1) : *m.sharp.begin();
            check(m.sharp.size() == 1 &&
                  std::abs(length(m.verts[crease >> 32] - m.verts[std::uint32_t(crease)]) - (std::sqrt(2.) - .1)) < 1e-9,
                  "open ridge: boundary crease follows the slid endpoint");
        }
        {
            Mesh m = grid(1, 1, 2, 2);
            auto expectError = [&](const EdgeList& edges, const std::string& expected) {
                std::string code = "OK";
                try { bevelEdges(m, edges, .1, 1); } catch (const std::invalid_argument& ex) { code = ex.what(); }
                check(code == expected, "open bevel: expected " + expected + ", got " + code);
            };
            expectError({{0, 1}}, "EDITMESH_BEVEL_EDGE");
            m.verts.insert(m.verts.end(), {{0, 1, 0}, {1, 1, 0}});
            m.faces.push_back({{1, 9, 10}});  // disconnected fan sharing the selected endpoint
            expectError({{1, 4}}, "EDITMESH_BEVEL_NONMANIFOLD");
            check(m.verts.size() == 11 && m.faces.size() == 5, "rejected open bevel leaves mesh untouched");
        }
        {
            Mesh m = grid(1, 1, 2, 1);
            m.faces[1].v = {1, 2, 5};
            m.faces.push_back({{1, 5, 4}});
            m.verts[5][1] = .25;
            bevelEdges(m, {{1, 4}, {1, 5}}, .05, 3);
            const auto s = stats(m);
            check(!s.closed && s.euler == 1 && s.faces == 9 && !triangulate(m).idx.empty(),
                  "open three-face fan with two bevels: no cap across the rim");
        }
        // 16. Single edge at flat valence-4 ends, including a mixed open/closed fan pair.
        for (unsigned seg : {1u, 2u, 3u, 16u}) {
            Mesh open = grid(1, 1, 2, 2);
            bevelEdges(open, {{4, 1}}, .1, seg);
            const auto os = stats(open);
            check(os.euler == 1 && !os.closed && os.boundaryEdges == 8 + seg && os.faces == 4 + seg &&
                  std::abs(os.area - 1) < 1e-9 && !triangulate(open).idx.empty(), "flat grid with one open endpoint");

            Mesh rimFan = grid(1, 1, 2, 2);
            rimFan.faces[1].v = {1, 2, 5};
            rimFan.faces.push_back({{1, 5, 4}});  // three faces at the boundary vertex 1
            bevelEdges(rimFan, {{1, 4}}, .1, seg);
            const auto rs = stats(rimFan);
            check(rs.euler == 1 && !rs.closed && rs.faces == 5 + seg &&
                  std::abs(rs.area - 1) < 1e-9 && !triangulate(rimFan).idx.empty(), "flat three-face boundary fan");

            Mesh closed = grid(1, 1, 3, 2);
            // Split a quad diagonally, so vertex 5 has valence 5 with an oblique wing.
            closed.faces[1].v = {1, 2, 5};
            closed.faces.push_back({{2, 6, 5}});
            solidify(closed, .2);
            const auto before = stats(closed);
            bevelEdges(closed, {{5, 6}}, .1, seg);
            const auto cs = stats(closed);
            check(cs.euler == 2 && cs.closed && cs.faces == before.faces + seg &&
                  std::abs(cs.area - before.area) < 1e-9 && std::abs(cs.volume - before.volume) < 1e-9 &&
                  !triangulate(closed).idx.empty(), "flat closed mesh: no cap, unchanged area and volume");
        }
        // 17. lint: a deliberately broken mesh shows all five defect kinds, each with its face index.
        {
            const auto faceOf = [](const LintReport& r, const std::string& code) {
                for (const auto& f : r.findings)
                    if (f.code == code) return long(f.face);
                return -1L;
            };
            check(lint(box({1, 1, 1})).clean(), "lint: clean box has no findings");
            check(lint(grid(1, 1, 3, 2)).count("EDITMESH_FLIPPED_NORMAL") == 0, "lint: open grid not flipped");

            Mesh m = box({1, 1, 1});
            std::reverse(m.faces[2].v.begin(), m.faces[2].v.end());  // 2: flipped
            const auto add = [&](std::initializer_list<Vec3> pts) {
                Face f;
                for (const auto& p : pts) {
                    f.v.push_back(std::uint32_t(m.verts.size()));
                    m.verts.push_back(p);
                }
                m.faces.push_back(f);
            };
            add({{3, 0, 0}, {4, 0, 0}, {3, 1, 0}});  // 6: lone triangle, 3 open edges
            const auto p = std::uint32_t(m.verts.size());  // 7..9: three fins on one edge
            m.verts.insert(m.verts.end(), {{6, 0, 0}, {7, 0, 0}, {6.5, 1, 0}, {6.5, -1, 0}, {6.5, 0, 1}});
            m.faces.push_back({{p, p + 1, p + 2}});
            m.faces.push_back({{p + 1, p, p + 3}});
            m.faces.push_back({{p, p + 1, p + 4}});
            add({{9, 0, 0}, {10, 0, 0}, {11, 0, 0}});           // 10: collinear -> degenerate
            add({{12, 0, 0}, {12.00005, 0, 0}, {12, .00005, 0}});  // 11: 0.05 mm -> below MinFeature
            const auto r = lint(m);
            for (const auto& f : r.findings) std::printf("lint %-28s face=%u\n", f.code.c_str(), f.face);
            check(r.count("EDITMESH_FLIPPED_NORMAL") == 1 && faceOf(r, "EDITMESH_FLIPPED_NORMAL") == 2, "lint: flipped face 2");
            check(r.count("EDITMESH_NON_MANIFOLD_EDGE") == 1 && faceOf(r, "EDITMESH_NON_MANIFOLD_EDGE") == 7,
                  "lint: non-manifold edge at face 7");
            check(r.count("EDITMESH_DEGENERATE_FACE") == 1 && faceOf(r, "EDITMESH_DEGENERATE_FACE") == 10,
                  "lint: degenerate face 10");
            check(r.count("EDITMESH_BELOW_MIN_FEATURE") == 1 && faceOf(r, "EDITMESH_BELOW_MIN_FEATURE") == 11,
                  "lint: below MinFeature face 11");
            check(r.count("EDITMESH_OPEN_EDGE") == 15 && faceOf(r, "EDITMESH_OPEN_EDGE") == 6, "lint: 15 open edges from face 6");
            check(r.count("EDITMESH_OPEN_EDGE") == r.stats.boundaryEdges &&
                  r.count("EDITMESH_NON_MANIFOLD_EDGE") == r.stats.nonManifoldEdges, "lint agrees with stats()");
            for (const auto& f : r.findings) check(f.face < m.faces.size(), "lint: finding has a face index");

            Mesh inside = box({1, 1, 1});
            for (auto& f : inside.faces) std::reverse(f.v.begin(), f.v.end());
            check(lint(inside).count("EDITMESH_FLIPPED_NORMAL") == 6, "lint: inside-out box -> 6 flipped faces");

            Mesh openFlip = grid(1, 1, 3, 1);
            std::reverse(openFlip.faces[0].v.begin(), openFlip.faces[0].v.end());
            const auto of = lint(openFlip);
            check(of.count("EDITMESH_FLIPPED_NORMAL") == 1 && faceOf(of, "EDITMESH_FLIPPED_NORMAL") == 0,
                  "lint: open grid minority face flipped");

            Mesh bad = box({1, 1, 1});
            bad.faces.push_back({{0, 1, 99}});
            const auto br = lint(bad);
            check(br.count("EDITMESH_FACE_INDEX") == 1 && faceOf(br, "EDITMESH_FACE_INDEX") == 6 &&
                  br.count("EDITMESH_FLIPPED_NORMAL") == 0, "lint: bad index reported, not crashed");
        }
#ifdef SOLUM_ANVIL_HAS_MANIFOLD
        checkBooleans(dir);
#else
        std::printf("Boolean cases skipped: build with -DSOLUM_ANVIL_HAS_MANIFOLD and libmanifold\n");
#endif
    } catch (const std::exception& e) {
        std::cerr << "EXCEPTION " << e.what() << "\n";
        ++failures;
    }
    std::ofstream(dir + "/report.json") << "{\"schema\":\"solum.anvil.editmesh_check/v1\",\"failures\":" << failures
                                        << ",\"cases\":[\n" << report.str() << "\n]}\n";
    std::printf("%s (%d failures)\n", failures ? "FAIL" : "PASS", failures);
    return failures ? 1 : 0;
}
