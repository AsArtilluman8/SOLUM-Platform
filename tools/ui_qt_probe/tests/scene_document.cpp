#include "../../../apps/engine/src/main/cpp/creator/SolumSceneDocument.h"
#include <iostream>
#include <functional>
#include <limits>
#include <map>
using solum::creator::SceneDocument;
using solum::creator::BlockoutPrism;
int main(){
    int checks=0;
    auto test=[&](bool value){++checks;if(!value)throw std::runtime_error("SCENE_DOCUMENT_TEST_FAILED");};
    auto reject=[&](const std::string& bytes){try{SceneDocument::decode(bytes);return false;}catch(const solum::creator::ContractError&){return true;}};
    SceneDocument empty{"scene:01234567-89ab-cdef-0123-456789abcdef",1};
    const auto encoded=empty.encode();const auto decoded=SceneDocument::decode(encoded);
    test(decoded.id==empty.id&&decoded.revision==1&&decoded.encode()==encoded);
    auto replace=[&](std::string before,std::string after){auto raw=encoded;raw.replace(raw.find(before),before.size(),after);return raw;};
    test(reject(replace("\"version\":1","\"version\":2")));
    test(reject(replace("\"revision\":1","\"revision\":0")));
    test(reject(replace("\"revision\":1","\"revision\":9007199254740992")));
    test(reject(replace("\"entities\":[]","\"entities\":[{}]")));
    test(reject(replace("\"entities\":[]","\"entities\":{}")));
    test(reject(replace("\"none\"","\"laboratory\"")));
    test(reject(replace("scene:01234567","stage:01234567")));
    test(reject(replace("01234567-89ab","01234567889ab")));
    test(reject(replace("01234567","0123456G")));
    test(reject(replace("\"version\":1","\"version\":1,\"version\":1")));
    test(reject(encoded.substr(0,encoded.size()-1)+",\"sourceAssetPath\":\"lab.glb\"}"));
    test(reject(std::string(4097,' ')));
    auto meadow=empty;meadow.mapProfile="meadow";
    test(SceneDocument::decode(meadow.encode()).encode()==meadow.encode());
    auto block=empty;block.mapProfile="blockout";
    BlockoutPrism arch;
    arch.id="entity:01234567-89ab-cdef-0123-456789abcdef";
    arch.depth=1.5;
    // Pointed entrance open to the bottom edge; not a box with an invisible
    // face, and not independent objects posing as a closed volume.
    arch.ring={{10,{-3,0}},{11,{-1.5,0}},{12,{-1.5,2}},
        {13,{-1.12,2.78}},{14,{0,3.5}},{15,{1.08,2.78}},
        {16,{1.5,2}},{17,{1.5,0}},{18,{3,0}},{19,{3,5}},{20,{-3,5}}};
    block.insertPrism(arch,1);
    test(block.revision==2&&block.prisms.size()==1);
    const auto keep=block.encode();
    auto failsUnchanged=[&](const auto& work,const char* reason){
        try{work();test(false);}catch(const solum::creator::ContractError& e){
            test(e.code==reason&&block.encode()==keep);
        }
    };
    failsUnchanged([&]{block.setPrismDepth(arch.id,0.01,2);},"BLOCKOUT_DEPTH");
    failsUnchanged([&]{block.setPrismDepth(arch.id,std::numeric_limits<double>::infinity(),2);},"BLOCKOUT_DEPTH");
    failsUnchanged([&]{block.setPrismDepth(arch.id,2,1);},"SCENE_REVISION_STALE");
    failsUnchanged([&]{block.insertPrism(arch,2);},"SCENE_ENTITY_ID_DUPLICATE");
    auto corrupt=arch;corrupt.id.back()='0';corrupt.ring[2].id=10;
    failsUnchanged([&]{block.insertPrism(corrupt,2);},"BLOCKOUT_FACE_ID");
    corrupt=arch;corrupt.id.back()='0';
    corrupt.ring[2].point={4,1};
    failsUnchanged([&]{block.insertPrism(corrupt,2);},"BLOCKOUT_SELF_INTERSECTION");
    auto reopened=SceneDocument::decode(keep);
    test(reopened.encode()==keep&&reopened.prisms[0].id==arch.id);
    reopened.setPrismDepth(arch.id,1.5,2);
    test(reopened.revision==2);
    reopened.setPrismDepth(arch.id,2.25,2);
    reopened=SceneDocument::decode(reopened.encode());
    test(reopened.revision==3&&reopened.prisms[0].depth==2.25&&reopened.prisms[0].ring[3].id==13);
    const auto mesh=reopened.prisms[0].cook();
    test(mesh.points.size()==2*arch.ring.size()&&mesh.tris.size()==4*arch.ring.size()-4);
    std::map<std::pair<unsigned,unsigned>,std::pair<int,int>> edges;
    for(const auto& t:mesh.tris){
        for(int i=0;i<3;++i){
            auto a=t.vertices[i],b=t.vertices[(i+1)%3];
            auto& stat=edges[{std::min(a,b),std::max(a,b)}];
            ++stat.first;stat.second+=(a<b?1:-1);
        }
    }
    test(std::all_of(edges.begin(),edges.end(),[](const auto& row){
        return row.second.first==2&&row.second.second==0;
    }));
    auto capCovers=[&](double x,double y){
        for(const auto& t:mesh.tris)if(t.face==BlockoutPrism::FrontFace){
            auto as2=[&](unsigned i){const auto& p=mesh.points[i];return BlockoutPrism::Point{p[0],p[1]};};
            const auto a=as2(t.vertices[0]),b=as2(t.vertices[1]),c=as2(t.vertices[2]);
            if(BlockoutPrism::area2(a,b,{x,y})>=0&&BlockoutPrism::area2(b,c,{x,y})>=0&&
                BlockoutPrism::area2(c,a,{x,y})>=0)return true;
        }
        return false;
    };
    test(!capCovers(0,1)&&!capCovers(0,3.2)&&capCovers(0,4.2)&&capCovers(-2,1));
    auto yaw=reopened.prisms[0];yaw.yawDegrees=90;yaw.origin={2,3,4};
    const auto rotated=yaw.cook();
    test(std::abs(rotated.points.front()[0]-2)<1.e-6&&rotated.points.front()[1]==3&&
         std::abs(rotated.points.front()[2]-7)<1.e-6);
    std::cout<<"SCENE_DOCUMENT_CHECKS="<<checks<<" PASS\n";
    std::cout<<"BLOCKOUT_ARCH_JSON="<<reopened.encode()<<'\n';
}
