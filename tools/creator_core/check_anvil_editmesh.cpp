// Host check for SolumAnvilEditMesh.h: builds models only through editing ops, checks topology/volume,
// times every op on this device (Termux host = the phone CPU), writes OBJ + JSON report.
//   clang++ -std=c++17 -O2 -Wall -Wextra -Werror tools/creator_core/check_anvil_editmesh.cpp -o /tmp/em && /tmp/em <outdir>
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
    for (const auto& n : t.nrm) o << "vn " << n[0] << ' ' << n[1] << ' ' << n[2] << "\n";
    for (std::size_t i = 0; i < t.idx.size(); i += 3)
        o << "f " << t.idx[i] + 1 << "//" << t.idx[i] + 1 << ' ' << t.idx[i + 1] + 1 << "//" << t.idx[i + 1] + 1 << ' '
          << t.idx[i + 2] + 1 << "//" << t.idx[i + 2] + 1 << "\n";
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

int main(int argc, char** argv) {
    const std::string dir = argc > 1 ? argv[1] : ".";
    try {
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
    } catch (const std::exception& e) {
        std::cerr << "EXCEPTION " << e.what() << "\n";
        ++failures;
    }
    std::ofstream(dir + "/report.json") << "{\"schema\":\"solum.anvil.editmesh_check/v1\",\"failures\":" << failures
                                        << ",\"cases\":[\n" << report.str() << "\n]}\n";
    std::printf("%s (%d failures)\n", failures ? "FAIL" : "PASS", failures);
    return failures ? 1 : 0;
}
