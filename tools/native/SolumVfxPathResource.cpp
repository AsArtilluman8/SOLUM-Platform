// Cold base-mesh adapter for the SAME existing PathGeometry owner. No animation
// frames or new tessellator: coefficients are evaluated once at neutral state.
#include "SolumVfxConstructionGeometry.h"
#include <fstream>
#include <iostream>
#include <cstring>
#include <filesystem>
using namespace solum::vfx::construction;
static int reject(const char* reason) {
    std::cerr<<"OWNER=VFX_PATH_RESOURCE REASON_CODE="<<reason
        <<" INPUT_STATE=bounded_function_coefficients EXPECTED=valid_native_neutral_mesh"
          " ACTUAL=rejected ACTION_TAKEN=no_asset_publication\n";return 2;
}
int main(int argc,char** argv) {
    try {
        if(argc!=3)return reject("ARGUMENTS");
        if(std::filesystem::exists(argv[2])||std::filesystem::is_symlink(std::filesystem::symlink_status(argv[2])))return reject("OUTPUT_EXISTS");
        if(std::filesystem::is_symlink(std::filesystem::symlink_status(argv[1])))return reject("INPUT_SYMLINK");
        std::ifstream in(argv[1],std::ios::binary|std::ios::ate);if(!in)return reject("INPUT_UNAVAILABLE");
        auto bytes=in.tellg();if(bytes<56||bytes>8*1024*1024)return reject("BYTE_BUDGET");in.seekg(0);
        char magic[8];uint32_t count=0,nindices=0;double config[5];
        in.read(magic,8);in.read(reinterpret_cast<char*>(&count),4);in.read(reinterpret_cast<char*>(&nindices),4);
        in.read(reinterpret_cast<char*>(config),40);
        if(std::memcmp(magic,"SVXFUNC1",8)||count<3||count>65535||nindices<3||nindices>49152||nindices%3
            ||bytes!=std::streamoff(56+size_t(count)*80+size_t(nindices)*2))return reject("FRAMING");
        std::vector<double> raw(size_t(count)*10);std::vector<uint16_t> indices(nindices);std::vector<PathVertex> vertices(count);
        in.read(reinterpret_cast<char*>(raw.data()),std::streamsize(raw.size()*8));
        in.read(reinterpret_cast<char*>(indices.data()),std::streamsize(indices.size()*2));if(!in)return reject("INPUT_TRUNCATED");
        for(size_t i=0;i<count;i++) {
            auto& v=vertices[i];for(int k=0;k<3;k++){v.center[k]=raw[i*10+size_t(k)];v.offset[k]=raw[i*10+3+size_t(k)];}
            v.u=raw[i*10+6];v.v=raw[i*10+7];v.phaseA=raw[i*10+8];v.phaseB=raw[i*10+9];
        }
        PathGeometry geometry;
        if(geometry.prepare(vertices.data(),count,indices.data(),indices.size(),config,config[3],config[4])!=GeometryError::OK)return reject("NATIVE_PREPARE");
        PhaseState neutral;neutral.active=true;neutral.visibility=1;
        if(geometry.evaluate(neutral,0)!=GeometryError::OK)return reject("NATIVE_NEUTRAL_EVALUATION");
        std::ofstream out(argv[2],std::ios::binary);const uint32_t header[]={2,count,nindices,8};
        out.write("SVXMESH2",8);out.write(reinterpret_cast<const char*>(header),16);
        out.write(reinterpret_cast<const char*>(geometry.vertices().data()),std::streamsize(count*32));
        out.write(reinterpret_cast<const char*>(indices.data()),std::streamsize(nindices*2));
        if(!out)return reject("OUTPUT_IO");
        return 0;
    }catch(...){return reject("STORAGE_OR_IO");}
}
