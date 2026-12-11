#pragma once
#include <cmath>
#include <cstddef>
#include <cstdint>

namespace solum::vfx {
struct RibbonIdentity { int32_t index; int32_t acquireTag; };
// No float conversion of IDs; source sort keys must be finite and unique per group.
// Equal keys are rejected: source's unspecified tie ordering cannot be fabricated.
inline bool sortRibbonParticles(const RibbonIdentity* ids, const float* keys,
        size_t count, uint32_t* indices, size_t capacity) {
    if(!ids || !keys || !indices || capacity<count || count>UINT32_MAX)return false;
    for(size_t i=0;i<count;i++) {
        if(!std::isfinite(keys[i]))return false;
        indices[i]=uint32_t(i);
    }
    auto before=[&](uint32_t a,uint32_t b) {
        if(ids[a].index!=ids[b].index)return ids[a].index<ids[b].index;
        if(ids[a].acquireTag!=ids[b].acquireTag)return ids[a].acquireTag<ids[b].acquireTag;
        return keys[a]<keys[b];
    };
    // Bounded insertion sort for capture-sized groups; no hidden allocator.
    for(size_t i=1;i<count;i++) {
        uint32_t p=indices[i];size_t j=i;
        while(j && before(p,indices[j-1])){indices[j]=indices[j-1];j--;}
        indices[j]=p;
    }
    for(size_t i=1;i<count;i++) {
        uint32_t a=indices[i-1],b=indices[i];
        if(ids[a].index==ids[b].index && ids[a].acquireTag==ids[b].acquireTag && keys[a]==keys[b])return false;
    }
    return true;
}
// One source-sorted RibbonID group. Caller owns all storage and grouping.
// UE5.1 NiagaraRendererRibbons.cpp GenerateVertexBufferForRibbonPart.
// Coordinates and minSegment use the same units (canonical meters: default .01).
struct RibbonPathPoint { uint32_t particle; float tangent[3]; double distance; };
// WORLD Plane/Screen slice of the source ribbon vertex factory. Caller supplies
// already interpolated position/direction/width/radian twist. C=(UE.Y,UE.Z,-UE.X)
// is reflected, so mapped source cross products have the opposite sign.
inline bool ribbonScreenSlice(const float* position,const float* direction,
        const float* camera,float width,float twist,float across,float* vertex) {
    if(!position || !direction || !camera || !vertex || !std::isfinite(width)
            || !std::isfinite(twist) || !std::isfinite(across))return false;
    float facing[3];double square=0;
    for(int k=0;k<3;k++) {
        if(!std::isfinite(position[k]) || !std::isfinite(direction[k]) || !std::isfinite(camera[k]))return false;
        facing[k]=camera[k]-position[k];square+=double(facing[k])*facing[k];
    }
    float scale=square>=1.e-8?1/float(std::sqrt(square)):0;
    for(float& x:facing)x*=scale;
    float right[3]={facing[2]*direction[1]-facing[1]*direction[2],
        facing[0]*direction[2]-facing[2]*direction[0],
        facing[1]*direction[0]-facing[0]*direction[1]};
    square=0;for(float x:right)square+=double(x)*x;
    scale=square>=1.e-8?1/float(std::sqrt(square)):0;
    const float c=std::cos(twist),s=std::sin(twist);
    for(int k=0;k<3;k++)vertex[k]=position[k]+(c*right[k]*scale+s*facing[k])*width*across;
    return true;
}
// Source cubic position with arc-distance-scaled endpoint tangents.
inline bool sampleRibbonSegment(const float* positions, const RibbonPathPoint& a,
        const RibbonPathPoint& b, float alpha, float* position, float* tangent) {
    if(!positions || !position || !tangent || !std::isfinite(alpha) || alpha<0 || alpha>1)return false;
    float length=float(b.distance-a.distance);
    if(!std::isfinite(length) || length<0)return false;
    float t2=alpha*alpha,t3=t2*alpha;
    float norm=0;
    for(int k=0;k<3;k++) {
        position[k]=(2*t3-3*t2+1)*positions[3*a.particle+k]
            +(t3-2*t2+alpha)*length*a.tangent[k]
            +(-2*t3+3*t2)*positions[3*b.particle+k]
            +(t3-t2)*length*b.tangent[k];
        tangent[k]=(1-alpha)*a.tangent[k]+alpha*b.tangent[k];
        norm+=tangent[k]*tangent[k];
    }
    float scale=norm>=1.e-8f?1/std::sqrt(norm):0;
    for(int k=0;k<3;k++)tangent[k]*=scale;
    return true;
}
inline int prepareRibbonPath(const float* positions, size_t particleCount,
        const uint32_t* order, size_t count, float minSegment, float tension,
        RibbonPathPoint* output, size_t capacity) {
    if (!positions || !order || !output || capacity < count ||
            !(minSegment > 0) || !std::isfinite(minSegment) ||
            !std::isfinite(tension) || tension < 0 || tension > 1) return -1;
    for (size_t i=0;i<count;i++) {
        if (order[i]>=particleCount) return -1;
        for(int a=0;a<3;a++) if(!std::isfinite(positions[3*order[i]+a])) return -1;
    }
    if(count<2)return 0;
    auto delta=[&](size_t a,size_t b,float* v) {
        double square=0;
        for(int k=0;k<3;k++) {v[k]=positions[3*order[b]+k]-positions[3*order[a]+k];square+=double(v[k])*v[k];}
        return float(std::sqrt(square));
    };
    float previous[3]; float length=0; size_t current=1;
    for(;current<count;current++) {
        length=delta(0,current,previous);
        if(length>minSegment)break;
    }
    if(current==count)return 0;
    for(float& x:previous)x/=length;
    int written=0; double distance=0;
    auto append=[&](size_t i,const float* tangent) {
        auto& p=output[written++];p.particle=order[i];p.distance=distance;
        for(int k=0;k<3;k++)p.tangent[k]=tangent[k];
    };
    append(0,previous);
    for(size_t next=current+1;next<count;next++) {
        float direction[3];float nextLength=delta(current,next,direction);
        if(nextLength<=minSegment && next!=count-1)continue;
        float divisor=nextLength>minSegment?nextLength:minSegment;
        float tangent[3];double square=0;
        for(int k=0;k<3;k++){direction[k]/=divisor;tangent[k]=previous[k]+direction[k];square+=double(tangent[k])*tangent[k];}
        // FVector::GetSafeNormal default squared tolerance SMALL_NUMBER.
        float scale=square>=1.e-8?(1-tension)/float(std::sqrt(square)):0;
        for(float& x:tangent)x*=scale;
        distance+=length;append(current,tangent);
        current=next;length=nextLength;
        for(int k=0;k<3;k++)previous[k]=direction[k];
    }
    if(length>0){distance+=length;append(current,previous);}
    if(written>2) {
        auto reflect=[](float* endpoint,const float* neighbor) {
            float dot=0;for(int k=0;k<3;k++)dot+=endpoint[k]*neighbor[k];
            for(int k=0;k<3;k++)endpoint[k]=2*dot*endpoint[k]-neighbor[k];
        };
        reflect(output[0].tangent,output[1].tangent);
        reflect(output[written-1].tangent,output[written-2].tangent);
    }
    return written;
}
}
