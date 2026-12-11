#pragma once
#include <cmath>
#include <algorithm>
#include "SolumVfxRibbonPath.h"

namespace solum::vfx {
// Source UE5.1 NiagaraRendererRibbons.cpp1670-1758. All lengths in cm.
// State belongs to one renderer instance, never shared between components.
struct RibbonTessellationHistory {
    float angle=0,curvature=0,twistAngle=0,twistCurvature=0;
    double totalLength=0;
    void reset(){*this=RibbonTessellationHistory{};}
};
struct RibbonTessellationStats {
    double totalLength=0,lengthWeighted=0,angleWeighted=0,twistWeighted=0,widthWeighted=0;
};
inline bool updateRibbonTessellation(RibbonTessellationHistory& state,
        const RibbonTessellationStats& stats,bool hasTwist) {
    if(!std::isfinite(stats.totalLength) || stats.totalLength<0
            || !std::isfinite(stats.lengthWeighted) || stats.lengthWeighted<0
            || !std::isfinite(stats.angleWeighted) || stats.angleWeighted<0
            || !std::isfinite(stats.twistWeighted) || stats.twistWeighted<0
            || !std::isfinite(stats.widthWeighted))return false;
    if(stats.totalLength==0){state.reset();return true;}
    const float inverse=1.f/float(std::max(1.,stats.totalLength));
    const float averaging=float(state.totalLength/(stats.totalLength+state.totalLength));
    const float angle=float(stats.angleWeighted)*inverse;
    const float length=float(stats.lengthWeighted)*inverse;
    const float curvature=length/std::max(1.e-8f,std::abs(std::sin(angle)));
    auto smooth=[&](float previous,float current){return current+(std::max(previous,current)-current)*averaging;};
    RibbonTessellationHistory next=state;
    next.angle=smooth(state.angle,angle);next.curvature=smooth(state.curvature,curvature);
    if(hasTwist) {
        next.twistAngle=smooth(state.twistAngle,float(stats.twistWeighted)*inverse);
        next.twistCurvature=smooth(state.twistCurvature,float(stats.widthWeighted)*inverse);
    }
    next.totalLength=stats.totalLength;
    if(!std::isfinite(next.curvature) || !std::isfinite(next.angle)
            || !std::isfinite(next.twistAngle) || !std::isfinite(next.twistCurvature))return false;
    state=next;return true;
}
inline float ribbonAcosFast(float value) {
    const float x=std::abs(value);
    float r=(-.156583f*x+1.5707963267948966f)*std::sqrt(std::max(0.f,1-x));
    return value>=0?r:3.1415926535897932f-r;
}
// Aggregate after source path pruning but before endpoint tangent reflection
// has any significance to statistics: UE uses adjacent direction vectors,
// not the reflected endpoint tangents. Renderer aggregates all RibbonID groups.
inline bool accumulateRibbonStats(const float* positions,size_t particles,
        const RibbonPathPoint* path,size_t points,const float* attributes,bool hasTwist,float minimumSegmentCm,
        RibbonTessellationStats& destination) {
    if(!positions || !path || !attributes || points>particles
            || !std::isfinite(minimumSegmentCm) || minimumSegmentCm<=0)return false;
    for(size_t i=0;i<points;i++) {
        if(path[i].particle>=particles)return false;
        for(int k=0;k<3;k++)if(!std::isfinite(positions[3*path[i].particle+k]))return false;
        if(hasTwist && (!std::isfinite(attributes[path[i].particle*24])
                || !std::isfinite(attributes[path[i].particle*24+1])))return false;
    }
    RibbonTessellationStats next=destination;
    for(size_t i=1;i+1<points;i++) {
        const uint32_t a=path[i-1].particle,b=path[i].particle,c=path[i+1].particle;
        float previous[3],following[3];double previousSquare=0,followingSquare=0;
        for(int k=0;k<3;k++) {
            previous[k]=positions[3*b+k]-positions[3*a+k];following[k]=positions[3*c+k]-positions[3*b+k];
            previousSquare+=double(previous[k])*previous[k];followingSquare+=double(following[k])*following[k];
        }
        float previousLength=float(std::sqrt(previousSquare)),length=float(std::sqrt(followingSquare));
        if(!std::isfinite(previousLength) || !std::isfinite(length) || previousLength<=0)return false;
        float dot=0;
        for(int k=0;k<3;k++)dot+=(previous[k]/previousLength)*(following[k]/std::max(minimumSegmentCm,length));
        next.totalLength+=length;next.lengthWeighted+=double(length)*length;
        next.angleWeighted+=length*ribbonAcosFast(dot);
        if(hasTwist) {
            next.twistWeighted+=length*std::abs(attributes[c*24+1]-attributes[b*24+1]);
            next.widthWeighted+=length*attributes[b*24];
        }
    }
    if(!std::isfinite(next.totalLength) || !std::isfinite(next.lengthWeighted)
            || !std::isfinite(next.angleWeighted) || !std::isfinite(next.twistWeighted)
            || !std::isfinite(next.widthWeighted))return false;
    destination=next;return true;
}
// Explicit current-view inputs, not distance to one particle or an inferred FOV.
// Source default max16/minAngle15deg/error .5cm/screen .002.
inline int ribbonTessellationFactor(const RibbonTessellationHistory& state,
        float viewBoundsDistanceSquared,float lodDistanceFactor,int maximum=16,
        float minimumAngle=.2617993877991494f,float screenPercentage=.002f,
        bool constant=false,bool enabled=true,float minimumDisplacementError=.5f) {
    if(maximum<1 || maximum>16 || !std::isfinite(minimumAngle) || minimumAngle<0
            || !std::isfinite(screenPercentage) || screenPercentage<0
            || !std::isfinite(minimumDisplacementError) || minimumDisplacementError<0
            || !std::isfinite(state.curvature) || !std::isfinite(state.angle)
            || !std::isfinite(state.twistCurvature) || !std::isfinite(state.twistAngle))return -1;
    if(constant)return maximum;
    if(!enabled || maximum==1 || state.curvature<=1.e-8f)return 1;
    if(!std::isfinite(viewBoundsDistanceSquared) || viewBoundsDistanceSquared<0
            || !std::isfinite(lodDistanceFactor) || lodDistanceFactor<=0)return -1;
    const float minFactor=minimumAngle==0?float(maximum):std::max(1.f,
        std::max(state.twistAngle,state.angle)/std::max(1.e-8f,minimumAngle));
    const float error=std::max(minimumDisplacementError,screenPercentage*std::sqrt(viewBoundsDistanceSquared)/lodDistanceFactor);
    auto factor=[&](float angle,float curvature){return angle/std::max(.002f,ribbonAcosFast(curvature/(curvature+error)));};
    float tess=factor(state.angle,state.curvature);
    if(state.twistAngle>0 && state.twistCurvature>0)tess=std::max(tess,factor(state.twistAngle,state.twistCurvature));
    if(!std::isfinite(tess) || minFactor>=2147483520.f || tess>=2147483520.f)return -1;
    // Source RoundToInt then Clamp<int32> (including a min above platform max).
    const int low=int(std::floor(minFactor+.5f)),value=int(std::floor(tess+.5f));
    return value<low?low:(value<maximum?value:maximum);
}
}
