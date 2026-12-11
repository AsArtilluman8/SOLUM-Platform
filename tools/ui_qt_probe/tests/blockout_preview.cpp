#include "../../../apps/engine/src/main/cpp/creator/SolumSceneDocument.h"
#include <fstream>
#include <iomanip>
#include <iostream>
#include <sstream>

using namespace solum::creator;

static void emit(const SceneDocument& doc) {
    rapidjson::StringBuffer buffer;
    JsonWriter out(buffer);
    out.StartObject();
    out.Key("documentId"); out.String(doc.id.c_str());
    out.Key("revision"); out.Uint64(doc.revision);
    out.Key("objects"); out.StartArray();
    for (const auto& prism : doc.prisms) {
        const auto mesh = prism.cook();
        out.StartObject();
        out.Key("id"); out.String(prism.id.c_str());
        out.Key("points"); out.StartArray();
        for (const auto& p : mesh.points) {
            out.StartArray(); for (double x : p) out.Double(x); out.EndArray();
        }
        out.EndArray();
        out.Key("triangles"); out.StartArray();
        for (const auto& tri : mesh.tris) {
            out.StartArray(); for (auto v : tri.vertices) out.Uint(v);
            out.Uint(tri.face); out.EndArray();
        }
        out.EndArray();
        out.EndObject();
    }
    out.EndArray();
    out.EndObject();
    std::cout << buffer.GetString() << '\n';
}

// Scope: an LD1 review fixture, not a second scene format or production preset.
static SceneDocument courtyard(const BlockoutPrism& sample) {
    SceneDocument doc{"scene:4d341000-3cb2-4d16-a51c-000000000001", 1, "blockout"};
    auto add = [&](BlockoutPrism p) {
        std::ostringstream id;
        id << "entity:4d341000-3cb2-4d16-a51c-" << std::hex
           << std::setfill('0') << std::setw(12) << doc.revision;
        p.id = id.str();
        doc.insertPrism(std::move(p), doc.revision);
    };
    auto slab = [&](double x, double y, double z, double w, double h, double depth) {
        BlockoutPrism p;
        p.origin = {x,y,z}; p.depth = depth;
        p.ring = {{3,{-w/2,0}},{4,{w/2,0}},{5,{w/2,h}},{6,{-w/2,h}}};
        add(p);
    };
    slab(0,-.55,-14,36,.55,35);
    slab(0,0,-11,24,.4,6);
    for (int i=-2;i<=2;++i) {
        auto arch = sample;
        for (auto& c : arch.ring) {
            c.point[0] *= i==0?1.45:.82;
            c.point[1] *= i==0?1.55:1.03;
        }
        const std::array<double,5> x{-11.73,-6.81,0,6.81,11.73};
        arch.origin = {x[i+2],.4,-9}; arch.depth = 2.1;
        add(arch);
    }
    for (double x : {-14.9, 14.9}) {
        slab(x,0,-10.6,3.4,6.8,4.9);
        slab(x,6.8,-10.85,3.85,.45,5.4);
        slab(x,7.25,-10.2,2.2,1.2,4.1);
    }
    // Rectangular plinth for this fixture. No physics or collision proof here.
    slab(0,0,2,7.4,.36,5);
    slab(0,.36,2.45,6.5,.36,4.1);
    slab(0,.72,2.9,5.6,.36,3.2);
    slab(0,1.08,3.35,4.7,.32,2.3);
    for (int s=0;s<4;++s) slab(0, 0, -5+.48*s, 5.8, .4-.1*s, .48);
    for (double x : {-15.8, 15.8}) {
        slab(x,0,-4.8,1.3,1.15,17.0);
        slab(x,1.15,-5.0,1.65,.22,17.4);
    }
    return doc;
}

int main(int argc, char** argv) {
    try {
        require(argc==3,"BLOCKOUT_PREVIEW_USAGE");
        std::ifstream input(argv[1], std::ios::binary);
        require(input.good(),"BLOCKOUT_PREVIEW_INPUT");
        std::string bytes(SceneDocument::MaxBlockoutBytes+1, '\0');
        input.read(bytes.data(),bytes.size());
        bytes.resize(static_cast<std::size_t>(input.gcount()));
        require(!input.bad()&&bytes.size()<=SceneDocument::MaxBlockoutBytes,"BLOCKOUT_PREVIEW_INPUT_BUDGET");
        const auto doc=SceneDocument::decode(bytes);
        require(doc.mapProfile=="blockout"&&!doc.prisms.empty(),"BLOCKOUT_PREVIEW_PROFILE");
        const std::string mode=argv[2];
        if(mode=="geometry") emit(doc);
        else if(mode=="courtyard") {
            require(doc.prisms.size()==1,"BLOCKOUT_PREVIEW_SAMPLE");
            std::cout << courtyard(doc.prisms.front()).encode() << '\n';
        } else require(false,"BLOCKOUT_PREVIEW_USAGE");
        return 0;
    } catch(const ContractError& e) {
        std::cerr << "BLOCKOUT_PREVIEW: " << e.code << '\n';
        return 1;
    }
}
