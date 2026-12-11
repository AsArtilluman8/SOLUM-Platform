// SOLUM source-view adapter. Mathematical response of the pinned UE5.1
// Film / gamut controls, expressed through Filament's public ToneMapper API.
// No Unreal source files are compiled into SOLUM. ACES colour-space primitives
// and the glow/red-modifier equations follow Apache-2.0 Filament ToneMapper.cpp.
#pragma once
#include <filament/ToneMapper.h>
#include <math/vec3.h>
#include "ColorSpaceUtils.h"
#include <cmath>

namespace solum {
struct SourceFilmParameters {
    // UE5.1 FPostProcessSettings constructor values. They are NOT proof of a
    // particular gameplay camera's effective overrides or exposure.
    float slope=.88f, toe=.55f, shoulder=.26f, blackClip=0, whiteClip=.04f;
    float blueCorrection=.6f, expandGamut=1, toneAmount=1;
    bool valid() const noexcept {
        float values[]={slope,toe,shoulder,blackClip,whiteClip,blueCorrection,expandGamut,toneAmount};
        for(float v:values) if(!std::isfinite(v)) return false;
        return slope>0 && slope<=1 && toe>=0 && toe<=1 && shoulder>=0 && shoulder<=1
            && blackClip>=0 && blackClip<=1 && whiteClip>=0 && whiteClip<=1
            && 1+blackClip-toe>0 && 1+whiteClip-shoulder>0
            && blueCorrection>=0 && blueCorrection<=1 && expandGamut>=0
            && toneAmount>=0 && toneAmount<=1;
    }
};

class SourceFilmToneMapper final : public filament::ToneMapper {
    using V=filament::math::float3;
    using M=filament::math::mat3f;
    SourceFilmParameters p;
    static float sat(float v) noexcept {return std::fmin(1.f,std::fmax(0.f,v));}
    static float luminance(V v) noexcept {
        return v.x*filament::LUMINANCE_AP1.x+v.y*filament::LUMINANCE_AP1.y
            +v.z*filament::LUMINANCE_AP1.z;
    }
    static V nonnegative(V v) noexcept {
        return V(std::fmax(0.f,v.x),std::fmax(0.f,v.y),std::fmax(0.f,v.z));
    }
    float curve(float value) const noexcept {
        if(value<=0) return 0;
        float toeRange=1+p.blackClip-p.toe, shoulderRange=1+p.whiteClip-p.shoulder;
        float toeJoin;
        if(p.toe>.8f) toeJoin=(1-p.toe-.18f)/p.slope+std::log10(.18f);
        else {
            float b=(.18f+p.blackClip)/toeRange-1;
            toeJoin=std::log10(.18f)-.5f*std::log((1+b)/(1-b))*toeRange/p.slope;
        }
        float lineOffset=(1-p.toe)/p.slope-toeJoin;
        float shoulderJoin=p.shoulder/p.slope-lineOffset;
        float logValue=std::log10(value), linear=p.slope*(logValue+lineOffset);
        float low=logValue<toeJoin
            ? -p.blackClip+2*toeRange/(1+std::exp(-2*p.slope/toeRange*(logValue-toeJoin)))
            : linear;
        float high=logValue>shoulderJoin
            ? 1+p.whiteClip-2*shoulderRange/(1+std::exp(2*p.slope/shoulderRange*(logValue-shoulderJoin)))
            : linear;
        float mixWeight=sat((logValue-toeJoin)/(shoulderJoin-toeJoin));
        if(shoulderJoin<toeJoin) mixWeight=1-mixWeight;
        mixWeight=mixWeight*mixWeight*(3-2*mixWeight);
        return low+(high-low)*mixWeight;
    }
    V film(V ap1) const noexcept {
        using namespace filament;
        using namespace filament::math;
        V ap0=AP1_to_AP0*ap1;
        float lo=std::fmin(ap0.x,std::fmin(ap0.y,ap0.z));
        float hi=std::fmax(ap0.x,std::fmax(ap0.y,ap0.z));
        float saturation=(std::fmax(hi,1e-5f)-std::fmax(lo,1e-5f))/std::fmax(hi,.01f);
        float chroma=std::sqrt(std::fmax(0.f,ap0.z*(ap0.z-ap0.y)
            +ap0.y*(ap0.y-ap0.x)+ap0.x*(ap0.x-ap0.z)));
        float yc=(ap0.x+ap0.y+ap0.z+1.75f*chroma)/3;
        float x=(saturation-.4f)/.2f, t=std::fmax(1-std::abs(x/2),0.f);
        float shape=(1+(x>0?1.f:x<0?-1.f:0.f)*(1-t*t))*.5f;
        float glow=yc<=2*.08f/3 ? .05f*shape
            : yc>=2*.08f ? 0 : .05f*shape*(.08f/yc-.5f);
        ap0*=1+glow;
        float hue=0;
        if(ap0.x!=ap0.y || ap0.y!=ap0.z)
            hue=180.f/3.14159265358979323846f*std::atan2(
                std::sqrt(3.f)*(ap0.y-ap0.z),2*ap0.x-ap0.y-ap0.z);
        float weight=sat(1-std::abs(2*hue/135.f));
        weight=weight*weight*(3-2*weight);weight*=weight;
        ap0.x+=weight*saturation*(.03f-ap0.x)*.18f;
        V work=nonnegative(AP0_to_AP1*ap0);
        work=mix(V(luminance(work)),work,.96f);
        V toned(curve(work.x),curve(work.y),curve(work.z));
        return nonnegative(mix(V(luminance(toned)),toned,.93f));
    }
public:
    explicit SourceFilmToneMapper(SourceFilmParameters parameters={}) noexcept:p(parameters) {}
    V operator()(V rec2020) const noexcept override {
        using namespace filament;
        using namespace filament::math;
        // Filament's LUT contract is linear Rec.2020 on BOTH sides. The source
        // view's working gamut is linear Rec.709; never interpret Rec.2020 as it.
        V ap1=sRGB_to_AP1*(Rec2020_to_sRGB*rec2020);
        float luma=luminance(ap1);
        if(luma<=0) return V(0);
        V chroma=ap1/luma-V(1);
        float expansion=(1-std::exp2(-4*dot(chroma,chroma)))
            *(1-std::exp2(-4*p.expandGamut*luma*luma));
        // Standard primary chromaticities of the source's wide-gamut expansion.
        M wideToXYZ=transpose(M{
            .5441691f,.2395926f,.1666943f,
            .2394656f,.7021530f,.0583814f,
            -.0023439f,.0361834f,1.0552183f});
        ap1=mix(ap1,XYZ_to_AP1*wideToXYZ*AP1_to_sRGB*ap1,expansion);
        M blue=transpose(M{
            .9404372683f,-.0183068787f,.0778696104f,
            .0083786969f,.8286599939f,.1629613092f,
            .0005471261f,-.0008833746f,1.0003362486f});
        M blueInverse=transpose(M{
            1.06318f,.0233956f,-.0865726f,
            -.0106337f,1.20632f,-.19569f,
            -.000590887f,.00105248f,.999538f});
        ap1=mix(ap1,AP0_to_AP1*blue*AP1_to_AP0*ap1,p.blueCorrection);
        ap1=mix(ap1,film(ap1),p.toneAmount);
        ap1=mix(ap1,AP0_to_AP1*blueInverse*AP1_to_AP0*ap1,p.blueCorrection);
        return sRGB_to_Rec2020*nonnegative(AP1_to_sRGB*ap1);
    }
};
} // namespace solum
