#pragma once
#include "SolumVfxRibbonPath.h"
#include "SolumVfxRibbonUV.h"

namespace solum::vfx {
struct RibbonPose {float origin[3];float axes[9];float scales[3];};
// Source segment → existing 17-float corner ABI +18 material inputs per corner.
// Pure renderer geometry, not particle simulation. Source positions/widths and
// pose origin are canonical C=(UE.Y,UE.Z,-UE.X), in cm; output positions in m.
// Restricted by material capability, never effect name. Raw source normal/TBN
// consumers require their actual producer and cannot use the unused flat frame.
inline bool emitRibbonQuad(const float* positions,const RibbonPathPoint& a,
        const RibbonPathPoint& b,float alpha0,float alpha1,const RibbonPose& pose,
        const float* camera,float widthA,float widthB,float twistA,float twistB,
        const float* colorA,const float* colorB,const float* materialA,const float* materialB,
        const RibbonUVMapping& uv,RibbonUVDistribution distribution,size_t groupSegment,bool needsSourceFrame,bool flipV,
        float* corners,float* materials) {
    if(!corners || !materials || !colorA || !colorB || !materialA || !materialB
            || needsSourceFrame || (distribution!=RibbonUVDistribution::Uniform && distribution!=RibbonUVDistribution::SegmentLength && distribution!=RibbonUVDistribution::TiledLength)
            || alpha0>alpha1 || !std::isfinite(widthA)
            || !std::isfinite(widthB) || !std::isfinite(twistA) || !std::isfinite(twistB))return false;
    for(int k=0;k<4;k++)if(!std::isfinite(colorA[k]) || !std::isfinite(colorB[k]))return false;
    for(int k=0;k<18;k++)if(!std::isfinite(materialA[k]) || !std::isfinite(materialB[k]))return false;
    // Mask is a renderer binding bitset, not a continuously interpolated value.
    if(materialA[17]!=materialB[17] || materialA[17]<0 || materialA[17]>15
            || materialA[17]!=int(materialA[17]))return false;
    for(int k=0;k<3;k++)if(!std::isfinite(pose.origin[k]) || !std::isfinite(pose.scales[k]) || pose.scales[k]<=0)return false;
    for(float x:pose.axes)if(!std::isfinite(x))return false;
    float vertices[68],banks[72];
    // Existing indexed topology 0,1,2 / 2,3,0. Each endpoint has two slices.
    const float alpha[4]={alpha0,alpha1,alpha1,alpha0};
    const float slice[4]={0,0,1,1};
    for(int v=0;v<4;v++) {
        float local[3],direction[3],world[3],worldDirection[3],point[3];
        if(!sampleRibbonSegment(positions,a,b,alpha[v],local,direction))return false;
        for(int k=0;k<3;k++) {
            world[k]=pose.origin[k];worldDirection[k]=0;
            for(int axis=0;axis<3;axis++) {
                world[k]+=pose.axes[axis*3+k]*pose.scales[axis]*local[axis];
                // Source TransformVector(LocalToWorld,InvScale,...).
                worldDirection[k]+=pose.axes[axis*3+k]*direction[axis];
            }
        }
        float width=widthA+(widthB-widthA)*alpha[v],twist=twistA+(twistB-twistA)*alpha[v];
        if(!ribbonScreenSlice(world,worldDirection,camera,width,twist,slice[v]-.5f,point))return false;
        float u,tv;float distance=float(a.distance+(b.distance-a.distance)*alpha[v]);
        float rawU=distribution==RibbonUVDistribution::Uniform?float(groupSegment)+alpha[v]:distance;
        if(!sampleRibbonUV(uv,rawU,slice[v],false,0,false,0,0,u,tv))return false;
        float* output=vertices+v*17;
        for(int k=0;k<3;k++)output[k]=point[k]*.01f;
        output[3]=u;output[4]=flipV?1-tv:tv;
        for(int k=0;k<4;k++)output[5+k]=colorA[k]+(colorB[k]-colorA[k])*alpha[v];
        for(int k=9;k<16;k++)output[k]=0;
        output[16]=1;
        for(int k=0;k<18;k++)banks[v*18+k]=materialA[k]+(materialB[k]-materialA[k])*alpha[v];
        for(int k=0;k<17;k++)if(!std::isfinite(output[k]))return false;
        for(int k=0;k<18;k++)if(!std::isfinite(banks[v*18+k]))return false;
    }
    // Full validation before publishing caller's current-frame geometry.
    for(int k=0;k<68;k++)corners[k]=vertices[k];
    for(int k=0;k<72;k++)materials[k]=banks[k];
    return true;
}
}
