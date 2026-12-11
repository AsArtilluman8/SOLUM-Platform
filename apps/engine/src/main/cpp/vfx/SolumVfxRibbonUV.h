#pragma once
#include <cmath>
#include <cstddef>

namespace solum::vfx {
enum class RibbonUVDistribution { Uniform, SegmentLength, TiledLength, TiledFromStart };
struct RibbonUVMapping {float scaleU,scaleV,offsetU,offsetV,distribution;};
inline bool ribbonSmoothEdgeOffsets(bool leadingSmooth,bool trailingSmooth,
        float firstAge,float secondAge,float penultimateAge,float lastAge,
        float& leading,float& trailing) {
    if((leadingSmooth && (!std::isfinite(firstAge) || !std::isfinite(secondAge)))
            || (trailingSmooth && (!std::isfinite(penultimateAge) || !std::isfinite(lastAge))))return false;
    float nextLeading=0,nextTrailing=0;
    if(leadingSmooth) {
        float step=secondAge-firstAge,offset=firstAge<step?step-firstAge:0;
        nextLeading=step>0?offset/step:0;
    }
    if(trailingSmooth) {
        float step=lastAge-penultimateAge,offset=1-lastAge<step?step-(1-lastAge):0;
        nextTrailing=step>0?offset/step:0;
    }
    if(!std::isfinite(nextLeading) || !std::isfinite(nextTrailing))return false;
    leading=nextLeading;trailing=nextTrailing;return true;
}
// Exact post-load settings and source leading/trailing fractions are caller inputs.
// UE5.1 NiagaraRendererRibbons.cpp1300-1345. No implicit UV migration/defaults.
inline bool prepareRibbonUV(RibbonUVDistribution mode,size_t segments,float length,
        float secondDistance,float penultimateDistance,float leading,float trailing,
        float tilingLength,float scaleU,float scaleV,float offsetU,float offsetV,
        RibbonUVMapping& destination) {
    if(segments==0 || !std::isfinite(length) || length<=0
            || !std::isfinite(secondDistance) || secondDistance<0 || secondDistance>length
            || !std::isfinite(penultimateDistance) || penultimateDistance<0 || penultimateDistance>length
            || !std::isfinite(leading) || !std::isfinite(trailing)
            || !std::isfinite(scaleU) || !std::isfinite(scaleV)
            || !std::isfinite(offsetU) || !std::isfinite(offsetV))return false;
    float computedScale=0,computedOffset=0,distribution=0;
    if(mode==RibbonUVDistribution::Uniform) {
        float available=float(segments)-(leading+trailing);
        if(!std::isfinite(available) || available==0)return false;
        computedScale=float(segments)/available;
        computedOffset=-(leading/float(segments))*computedScale;
        distribution=1/float(segments);
    } else if(mode==RibbonUVDistribution::SegmentLength) {
        float firstOffset=secondDistance*leading;
        float available=length-firstOffset-(length-penultimateDistance)*trailing;
        if(!std::isfinite(available) || available==0)return false;
        computedScale=length/available;
        computedOffset=-(firstOffset/length)*computedScale;distribution=1/length;
    } else if(mode==RibbonUVDistribution::TiledLength || mode==RibbonUVDistribution::TiledFromStart) {
        if(!std::isfinite(tilingLength) || tilingLength<=0)return false;
        computedScale=length/tilingLength;
        computedOffset=mode==RibbonUVDistribution::TiledLength?-(secondDistance*leading/tilingLength):0;
        distribution=1/length;
    } else return false;
    RibbonUVMapping result{computedScale*scaleU,scaleV,computedOffset*scaleU+offsetU,offsetV,distribution};
    if(!std::isfinite(result.scaleU) || !std::isfinite(result.offsetU) || !std::isfinite(result.distribution))return false;
    destination=result;return true;
}
// rawU = segment index+alpha, current distance, or source distance-from-start,
// selected by the source distribution/binding. No guessing unavailable attrs.
inline bool sampleRibbonUV(const RibbonUVMapping& mapping,float rawU,float across,
        bool overrideU,float sourceU,bool overrideV,float rangeMin,float rangeMax,
        float& u,float& v) {
    if(!std::isfinite(rawU) || !std::isfinite(across)
            || (overrideU && !std::isfinite(sourceU))
            || (overrideV && (!std::isfinite(rangeMin) || !std::isfinite(rangeMax))))return false;
    float sourceV=overrideV?(1-across*rangeMin)+(across*rangeMax):across;
    float nextU=(overrideU?sourceU:rawU*mapping.distribution)*mapping.scaleU+mapping.offsetU;
    float nextV=sourceV*mapping.scaleV+mapping.offsetV;
    if(!std::isfinite(nextU) || !std::isfinite(nextV))return false;
    u=nextU;v=nextV;return true;
}
}
