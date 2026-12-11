// Isolated conformance check. Reads a cooked native Anvil component, never
// writes a document or makes Manifold another authoring owner.
#include <cmath>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <stdexcept>
#include <string>
#include "manifold/manifold.h"
#include "rapidjson/document.h"
#include "rapidjson/istreamwrapper.h"

static void need(bool ok,const char* reason) {
    if(!ok) throw std::runtime_error(reason);
}

int main(int argc,char** argv) {
    using manifold::Manifold;
    try {
        need(argc==3,"REQUIRES_COOKED_GEOMETRY_AND_ENTITY_ID");
        std::ifstream f(argv[1]);
        need(bool(f),"COOKED_INPUT_UNAVAILABLE");
        rapidjson::IStreamWrapper stream(f);
        rapidjson::Document source;
        source.ParseStream(stream);
        need(!source.HasParseError()&&source.IsObject()&&source.HasMember("objects")
            &&source["objects"].IsArray(),"COOKED_INPUT_INVALID");
        const rapidjson::Value* mesh=nullptr;
        for(const auto& o:source["objects"].GetArray())
            if(o.IsObject()&&o.HasMember("id")&&o["id"].IsString()&&std::string(o["id"].GetString())==argv[2])
                mesh=&o;
        need(mesh&&mesh->HasMember("points")&&mesh->HasMember("triangles"),"COOKED_ENTITY_NOT_FOUND");
        const auto& points=(*mesh)["points"];
        const auto& faces=(*mesh)["triangles"];
        need(points.IsArray()&&faces.IsArray()&&points.Size()>3&&points.Size()<=2048
            &&faces.Size()>3&&faces.Size()<=4096,"COOKED_ENTITY_BUDGET");
        manifold::MeshGL64 data;
        for(const auto& point:points.GetArray()) {
            need(point.IsArray()&&point.Size()==3,"COOKED_POINT_SHAPE");
            for(const auto& v:point.GetArray()) {
                need(v.IsNumber()&&std::isfinite(v.GetDouble()),"COOKED_POINT_NONFINITE");
                data.vertProperties.push_back(v.GetDouble());
            }
        }
        for(const auto& face:faces.GetArray()) {
            need(face.IsArray()&&face.Size()==4,"COOKED_FACE_SHAPE");
            for(rapidjson::SizeType k=0;k<3;++k) {
                need(face[k].IsUint()&&face[k].GetUint()<points.Size(),"COOKED_INDEX_OUT_OF_RANGE");
                data.triVerts.push_back(face[k].GetUint());
            }
            need(face[3].IsUint(),"COOKED_FACE_ROLE_INVALID");
            data.faceID.push_back(face[3].GetUint());
        }
        const Manifold baseline(data);
        need(baseline.Status()==Manifold::Error::NoError&&baseline.Volume()>0,"ANVIL_NON_SOLID_REJECT");
        const auto hole=Manifold::Cylinder(.36,.023,.023,48,true);
        const auto holes=hole.Translate({0,.99,-.045})+hole.Translate({0,1.52,-.045});
        const auto cut=baseline-holes;
        const auto removed=baseline.Volume()-cut.Volume();
        need(cut.Status()==Manifold::Error::NoError&&!cut.IsEmpty()&&removed>.00031&&removed<.00048,
             "BOOLEAN_FASTENER_VOLUME_MISMATCH");
        const auto closed=Manifold(cut.GetMeshGL64());
        need(closed.Status()==Manifold::Error::NoError&&std::abs(closed.Volume()-cut.Volume())<1.e-9,
             "BOOLEAN_ROUNDTRIP_NOT_CLOSED");
        data.triVerts.resize(data.triVerts.size()-3);
        data.faceID.pop_back();
        need(Manifold(data).Status()!=Manifold::Error::NoError,"OPEN_INPUT_MUST_REJECT");
        std::cout<<std::setprecision(12)
            <<"{\"owner\":\"ANVIL_MANIFOLD_HOST_PROBE\",\"status\":\"PASS\",\"sourceTriangles\":"
            <<baseline.NumTri()<<",\"cutTriangles\":"<<cut.NumTri()<<",\"removedCubicMetres\":"
            <<removed<<",\"closedRenderMesh\":true,\"openInputRejected\":true,\"sourceWritten\":false}\n";
        return 0;
    } catch(const std::exception& e) {
        std::cerr<<"ANVIL_MANIFOLD_HOST_PROBE "<<e.what()<<" KEEP_INPUT\n";
        return 1;
    }
}
