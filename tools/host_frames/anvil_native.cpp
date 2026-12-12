#include "SolumAnvilProfile.h"
#include <fstream>
#include <iostream>
#include <iterator>
#include <map>
#include <time.h>

namespace sc = solum::creator;
namespace em = sc::editmesh;
struct Sample {
    std::vector<std::uint64_t> ns;
    std::size_t triangles, payload;
};
static std::map<std::string, Sample> samples;
static unsigned modifierIndex;
static bool sampleSteps;

std::uint64_t em::benchmarkClock() {
    timespec t{};
    if (clock_gettime(CLOCK_THREAD_CPUTIME_ID, &t)) throw std::runtime_error("benchmark clock failed");
    return std::uint64_t(t.tv_sec) * 1000000000 + t.tv_nsec;
}

static void record(const std::string& name, std::uint64_t ns, std::size_t triangles, std::size_t bytes) {
    auto& s = samples[name];
    s.ns.push_back(ns);
    s.triangles = triangles;
    s.payload = bytes;
}

void em::benchmarkStep(const char* type, const std::string& name, std::uint64_t start, const Mesh& mesh) {
    if (!sampleSteps) return;
    const auto ns = benchmarkClock() - start;
    std::size_t triangles = 0, bytes = mesh.verts.size() * sizeof(Vec3) + mesh.sharp.size() * sizeof(std::uint64_t);
    for (const auto& face : mesh.faces) {
        triangles += face.v.size() - 2;
        bytes += (face.v.size() + 1) * sizeof(std::uint32_t);
    }
    std::string label = name;
    if (std::string(type) == "modifier") {
        static const char* names[] = {"mirror", "array", "array_path", "solidify", "subdivide", "weld", "boolean"};
        label = std::to_string(modifierIndex++) + ":" + names[std::stoi(name)];
    }
    record(std::string(type) + "/" + label, ns, triangles, bytes);
}

int main(int argc, char** argv) try {
    if (argc != 6) throw std::runtime_error("usage: native scene|recipe input samples stats.json geometry.json");
    std::ifstream in(argv[2]);
    if (!in) throw std::runtime_error("missing input");
    const std::string input((std::istreambuf_iterator<char>(in)), {});
    const unsigned count = std::stoul(argv[3]);
    rapidjson::StringBuffer frame;
    if (std::string(argv[1]) == "scene") {
        const auto doc = sc::SceneDocument::decode(input);
        for (unsigned i = 0; i < count + 3; ++i) {
            for (const auto& prism : doc.prisms) {
                const auto t = em::benchmarkClock();
                const auto mesh = prism.cook();
                const auto ns = em::benchmarkClock() - t;
                if (i >= 3) record(std::string("profile/") + prism.id, ns, mesh.tris.size(),
                    mesh.points.size() * sizeof(sc::BlockoutPrism::Position) + mesh.tris.size() * sizeof(sc::BlockoutPrism::Triangle));
            }
            frame.Clear();
            sc::JsonWriter writer(frame);
            const auto t = em::benchmarkClock();
            sc::anvil::geometry(writer, doc);
            const auto ns = em::benchmarkClock() - t;
            if (i >= 3) record("scene/export", ns, 0, 0);
        }
        const auto geometry = sc::parse({frame.GetString(), frame.GetSize()}, 4 * 1024 * 1024);
        auto& exported = samples.at("scene/export");
        for (const auto& object : geometry["objects"].GetArray()) {
            exported.triangles += object["triangles"].Size();
            exported.payload += object["points"].Size() * sizeof(sc::BlockoutPrism::Position)
                + object["triangles"].Size() * 4 * sizeof(std::uint32_t);
        }
    } else {
        const auto recipe = sc::parse(input, 1024 * 1024);
        em::TriMesh mesh;
        for (unsigned i = 0; i < count + 3; ++i) {
            modifierIndex = 0;
            sampleSteps = false;
            const auto t = em::benchmarkClock();
            const auto result = sc::anvil::evalRecipe(recipe);
            const auto elapsed = em::benchmarkClock() - t;
            const auto start = em::benchmarkClock();
            mesh = em::triangulate(result.evaluated);
            const auto ns = em::benchmarkClock() - start;
            const auto bytes = (mesh.pos.size() + mesh.nrm.size()) * sizeof(em::Vec3) +
                (mesh.idx.size() + mesh.group.size()) * sizeof(std::uint32_t) + mesh.uv.size() * sizeof(em::Vec2);
            if (i >= 3) {
                record("recipe/evaluate", elapsed, mesh.idx.size()/3, bytes);
                record("recipe/triangulate", ns, mesh.idx.size()/3, bytes);
                sampleSteps = true;
                sc::anvil::evalRecipe(recipe);
            }
        }
        sc::JsonWriter writer(frame);
        writer.StartObject(); writer.Key("objects"); writer.StartArray(); writer.StartObject();
        writer.Key("points"); writer.StartArray();
        for (const auto& p : mesh.pos) {
            writer.StartArray(); for (const auto x : p) writer.Double(x); writer.EndArray();
        }
        writer.EndArray(); writer.Key("triangles"); writer.StartArray();
        for (std::size_t i = 0; i < mesh.idx.size(); i += 3) {
            writer.StartArray();
            for (std::size_t j = 0; j < 3; ++j) writer.Uint(mesh.idx[i+j]);
            writer.Uint(mesh.group[i/3]); writer.EndArray();
        }
        writer.EndArray(); writer.EndObject(); writer.EndArray(); writer.EndObject();
    }
    std::ofstream metrics(argv[4]);
    rapidjson::StringBuffer result;
    sc::JsonWriter w(result);
    w.StartObject();
    for (auto& [name, s] : samples) {
        std::sort(s.ns.begin(), s.ns.end());
        w.Key(name.c_str()); w.StartObject();
        w.Key("cpu_ns"); w.Uint64(s.ns.at(s.ns.size()/2));
        w.Key("triangles"); w.Uint64(s.triangles);
        w.Key("payload_bytes"); w.Uint64(s.payload);
        w.EndObject();
    }
    w.EndObject();
    metrics << result.GetString() << '\n';
    std::ofstream geometry(argv[5]);
    geometry << frame.GetString();
    if (!metrics || !geometry) throw std::runtime_error("output write failed");
    return 0;
} catch (const std::exception& e) {
    std::cerr << e.what() << '\n';
    return 1;
}
