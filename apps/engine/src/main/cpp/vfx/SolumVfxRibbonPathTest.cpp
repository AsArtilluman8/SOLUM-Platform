#include "SolumVfxRibbonPath.h"
#include "SolumVfxRibbonTessellation.h"
#include "SolumVfxRibbonUV.h"
#include "SolumVfxRibbonQuad.h"
#include <cassert>
#include <cstdio>
int main(){
    using namespace solum::vfx;
    RibbonUVMapping uv{};float u=0,v=0;
    float leading=0,trailing=0;
    assert(ribbonSmoothEdgeOffsets(true,true,.1f,.3f,.7f,.9f,leading,trailing));
    assert(std::abs(leading-.5f)<1.e-6f && std::abs(trailing-.5f)<1.e-6f);
    assert(ribbonSmoothEdgeOffsets(true,true,.3f,.1f,.9f,.7f,leading,trailing));
    assert(leading==0 && trailing==0);
    assert(prepareRibbonUV(RibbonUVDistribution::SegmentLength,2,100,25,25,0,0,100,1,1,0,0,uv));
    assert(sampleRibbonUV(uv,50,.5f,false,0,false,0,0,u,v));assert(u==.5f && v==.5f);
    assert(sampleRibbonUV(uv,50,.5f,true,.25f,true,.2f,.8f,u,v));assert(u==.25f && std::abs(v-1.3f)<1.e-6f);
    assert(prepareRibbonUV(RibbonUVDistribution::TiledLength,2,100,25,25,.5f,0,20,1,1,0,0,uv));
    assert(sampleRibbonUV(uv,50,1,false,0,false,0,0,u,v));assert(std::abs(u-1.875f)<1.e-6f);
    RibbonUVMapping previousUV=uv;
    assert(!prepareRibbonUV(RibbonUVDistribution::Uniform,1,100,25,25,1,0,100,1,1,0,0,uv));
    assert(uv.scaleU==previousUV.scaleU && uv.offsetU==previousUV.offsetU);
    RibbonTessellationHistory history;RibbonTessellationStats stats;
    assert(ribbonTessellationFactor(history,0,1)==1);
    stats.totalLength=100;stats.lengthWeighted=10000;stats.angleWeighted=25;
    assert(updateRibbonTessellation(history,stats,false));
    int nearFactor=ribbonTessellationFactor(history,0,1);
    int farFactor=ribbonTessellationFactor(history,1.e10f,1);
    assert(nearFactor>=farFactor && nearFactor>1);
    assert(ribbonTessellationFactor(history,0,1,16,.261799f,.002f,false,true,50.f)<=nearFactor);
    assert(ribbonTessellationFactor(history,0,1,16,.261799f,.002f,false,true,NAN)==-1);
    assert(ribbonTessellationFactor(history,0,1,16,.261799f,.002f,false,true,-1.f)==-1);
    assert(ribbonTessellationFactor(history,0,0)==-1);
    assert(ribbonTessellationFactor(history,0,1,16,.261799f,.002f,true)==16);
    assert(ribbonTessellationFactor(history,NAN,NAN,16,.261799f,.002f,true)==16);
    assert(ribbonTessellationFactor(history,0,1,1)==1);
    float previous=history.angle;stats.angleWeighted=0;
    assert(updateRibbonTessellation(history,stats,false));assert(history.angle==previous*.5f);
    stats.totalLength=0;assert(updateRibbonTessellation(history,stats,false));assert(history.angle==0);
    RibbonIdentity ids[]={{16777217,2},{16777216,2},{16777217,2},{16777217,1}};
    float keys[]={.8f,.2f,.1f,.9f};uint32_t sorted[4];
    assert(sortRibbonParticles(ids,keys,4,sorted,4));
    assert(sorted[0]==1 && sorted[1]==3 && sorted[2]==2 && sorted[3]==0);
    keys[0]=keys[2];assert(!sortRibbonParticles(ids,keys,4,sorted,4));
    keys[0]=NAN;assert(!sortRibbonParticles(ids,keys,4,sorted,4));
    const float positions[]={0,0,0, .005f,0,0, 1,0,0, 1,1,0};
    const uint32_t order[]={0,1,2,3};RibbonPathPoint out[4];
    int n=prepareRibbonPath(positions,4,order,4,.01f,0,out,4);
    assert(n==3 && out[0].particle==0 && out[1].particle==2 && out[2].particle==3);
    assert(out[0].distance==0 && out[1].distance==1 && out[2].distance==2);
    const float s=std::sqrt(.5f);
    assert(std::abs(out[1].tangent[0]-s)<1.e-6f);
    assert(std::abs(out[0].tangent[1]+s)<1.e-6f);
    assert(std::abs(out[2].tangent[0]+s)<1.e-6f);
    float p[3],t[3];
    assert(sampleRibbonSegment(positions,out[0],out[1],0,p,t));assert(p[0]==0 && p[1]==0);
    assert(sampleRibbonSegment(positions,out[0],out[1],1,p,t));assert(p[0]==1 && p[1]==0);
    assert(sampleRibbonSegment(positions,out[0],out[1],.5f,p,t));assert(p[1]<0);
    assert(!sampleRibbonSegment(positions,out[0],out[1],NAN,p,t));
    const float origin[]={0,0,0},direction[]={0,1,0},camera[]={0,0,10};
    assert(ribbonScreenSlice(origin,direction,camera,2,0,.5f,p));assert(p[0]==1 && p[2]==0);
    assert(ribbonScreenSlice(origin,direction,camera,2,1.57079632679f,.5f,p));
    assert(std::abs(p[0])<1.e-6f && std::abs(p[2]-1)<1.e-6f);
    assert(ribbonScreenSlice(origin,direction,origin,2,0,.5f,p));assert(p[0]==0 && p[2]==0);
    assert(ribbonScreenSlice(origin,direction,camera,-1,0,.5f,p));assert(p[0]==-.5f);
    assert(prepareRibbonPath(positions,4,order,4,.01f,0,out,2)==-1);
    const uint32_t bad[]={0,4};
    assert(prepareRibbonPath(positions,4,bad,2,.01f,0,out,4)==-1);
    const uint32_t shortPath[]={0,1};
    assert(prepareRibbonPath(positions,4,shortPath,2,.01f,0,out,4)==0);
    assert(prepareRibbonPath(positions,4,order,4,.01f,1,out,4)==3);
    assert(out[1].tangent[0]==0 && out[1].tangent[1]==0);
    const float pathPositions[]={0,0,0,0,100,0};const uint32_t lineOrder[]={0,1};
    RibbonPathPoint line[2];assert(prepareRibbonPath(pathPositions,2,lineOrder,2,1,0,line,2)==2);
    RibbonPose pose{{0,0,0},{1,0,0,0,1,0,0,0,1},{1,1,1}};
    const float view[]={0,0,1000},ca[]={1,0,0,1},cb[]={0,0,1,.5f};
    float ma[18]={},mb[18]={};ma[0]=2;mb[0]=6;
    float corners[68],banks[72];
    assert(prepareRibbonUV(RibbonUVDistribution::SegmentLength,1,100,100,0,0,0,100,1,1,0,0,uv));
    assert(emitRibbonQuad(pathPositions,line[0],line[1],0,1,pose,view,20,20,0,0,ca,cb,ma,mb,uv,RibbonUVDistribution::SegmentLength,0,false,true,corners,banks));
    assert(std::abs(corners[0]+.1f)<1.e-6f && corners[18]==1);
    assert(corners[3]==0 && corners[20]==1 && corners[4]==1 && corners[38]==0);
    assert(corners[5]==1 && corners[24]==1 && banks[0]==2 && banks[18]==6);
    float previousCorner=corners[0];
    assert(!emitRibbonQuad(pathPositions,line[0],line[1],0,1,pose,view,20,20,0,0,ca,cb,ma,mb,uv,RibbonUVDistribution::SegmentLength,0,true,true,corners,banks));
    assert(!emitRibbonQuad(pathPositions,line[0],line[1],0,1,pose,view,20,20,0,0,ca,cb,ma,mb,uv,RibbonUVDistribution::TiledFromStart,0,false,true,corners,banks));
    assert(corners[0]==previousCorner);
    assert(prepareRibbonUV(RibbonUVDistribution::Uniform,1,100,100,0,0,0,100,1,1,0,0,uv));
    assert(emitRibbonQuad(pathPositions,line[0],line[1],0,1,pose,view,20,20,0,0,ca,cb,ma,mb,uv,RibbonUVDistribution::Uniform,0,false,true,corners,banks));
    assert(corners[3]==0 && corners[20]==1); // NOT distance 100 * segment scaler.
    assert(prepareRibbonUV(RibbonUVDistribution::Uniform,1,100,100,0,1,1,100,1,1,0,0,uv));
    assert(uv.scaleU==-1 && uv.offsetU==1); // Finite source negative available span.
    const float bendPositions[]={0,0,0,100,0,0,100,100,0};
    const uint32_t bendOrder[]={0,1,2};RibbonPathPoint bend[3];
    assert(prepareRibbonPath(bendPositions,3,bendOrder,3,1,0,bend,3)==3);
    float attributes[72]={};attributes[24]=20;attributes[49]=.5f;
    RibbonTessellationStats measured;
    assert(accumulateRibbonStats(bendPositions,3,bend,3,attributes,true,1,measured));
    assert(measured.totalLength==100 && measured.lengthWeighted==10000
        && measured.widthWeighted==2000 && measured.twistWeighted==50);
    assert(std::abs(measured.angleWeighted-157.079632f)<.001);
    std::puts("RIBBON_PATH_NATIVE_NUMERIC=PASS;EXECUTOR_CONNECTED=NO");
}
