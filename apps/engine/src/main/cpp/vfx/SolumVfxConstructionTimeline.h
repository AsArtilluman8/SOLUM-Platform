#pragma once
// Authored constructor temporal owner candidate. Not Niagara VM semantics.
// Cold immutable preparation; one allocation-free batch evaluation per component.
#include <algorithm>
#include <cmath>
#include <cstddef>
#include <vector>

namespace solum::vfx::construction {
enum class TimelineError { OK, COUNT, PHASE, CURVE, STORAGE, TIME };
struct Key { double time,value; };
struct CurveView { const Key* keys=nullptr; size_t count=0; };
struct PhaseView {
    double start=0,end=0;
    CurveView visibility,radius,angle;
};
struct PhaseState {
    double rawAge=0,sampleAge=0,normalizedAge=0;
    double visibility=0,radius=1,angle=0;
    bool active=false;
};
class Timeline {
    struct Phase {
        double start,end;
        std::vector<Key> visibility,radius,angle;
    };
    std::vector<Phase> phases;
    static bool validCurve(CurveView view,bool required,bool visibility) {
        if(view.count==0)return !required && view.keys==nullptr;
        if(!view.keys || view.count<2 || view.count>32)return false;
        if(view.keys[0].time!=0 || view.keys[view.count-1].time!=1)return false;
        double previous=-1;
        for(size_t i=0;i<view.count;i++) {
            const Key& k=view.keys[i];
            if(!std::isfinite(k.time) || !std::isfinite(k.value) || k.time<=previous
                    || k.time<0 || k.time>1 || std::abs(k.value)>10000
                    || (visibility && (k.value<0 || k.value>1)))return false;
            previous=k.time;
        }
        return !visibility || (view.keys[0].value==0 && view.keys[view.count-1].value==0);
    }
    static std::vector<Key> copy(CurveView view) {
        return view.count?std::vector<Key>(view.keys,view.keys+view.count):std::vector<Key>();
    }
    static double sample(const std::vector<Key>& keys,double t,double fallback) {
        if(keys.empty())return fallback;
        if(t<=keys.front().time)return keys.front().value;
        for(size_t i=1;i<keys.size();i++) {
            if(t<=keys[i].time) {
                const Key& a=keys[i-1];const Key& b=keys[i];
                double q=(t-a.time)/(b.time-a.time);q=q*q*(3-2*q);
                return a.value+(b.value-a.value)*q;
            }
        }
        return keys.back().value;
    }
public:
    // A failed edit preserves the last complete immutable program. No partial
    // publication, external key lifetime or runtime dependence on source arrays.
    TimelineError prepare(const PhaseView* source,size_t count) {
        if(!source || count<1 || count>64)return TimelineError::COUNT;
        for(size_t i=0;i<count;i++) {
            const auto& p=source[i];
            if(!std::isfinite(p.start) || !std::isfinite(p.end) || p.start<0
                    || p.end>30 || p.end<=p.start || p.end-p.start<1e-9)return TimelineError::PHASE;
            if(!validCurve(p.visibility,false,true) || !validCurve(p.radius,false,false)
                    || !validCurve(p.angle,false,false))return TimelineError::CURVE;
        }
        try {
            std::vector<Phase> candidate;candidate.reserve(count);
            for(size_t i=0;i<count;i++) {
                const auto& p=source[i];
                candidate.push_back({p.start,p.end,copy(p.visibility),copy(p.radius),copy(p.angle)});
            }
            phases.swap(candidate);
        }catch(...) {return TimelineError::STORAGE;}
        return TimelineError::OK;
    }
    size_t size() const {return phases.size();}
    // Stateless absolute-time evaluation: backwards seek, pause and delayed
    // sample are identical to direct evaluation. No mutable frame clock/RNG.
    // Caller exclusively owns output storage and synchronizes prepare/evaluate.
    TimelineError evaluate(double seconds,PhaseState* output,size_t capacity) const {
        if(phases.empty() || !output || capacity<phases.size())return TimelineError::STORAGE;
        if(!std::isfinite(seconds) || std::abs(seconds)>3600)return TimelineError::TIME;
        for(size_t i=0;i<phases.size();i++) {
            const auto& p=phases[i];auto& out=output[i];
            out.rawAge=seconds-p.start;
            out.sampleAge=std::clamp(out.rawAge,0.,p.end-p.start);
            out.normalizedAge=out.sampleAge/(p.end-p.start);
            out.active=seconds>=p.start && seconds<p.end;
            out.visibility=out.active?sample(p.visibility,out.normalizedAge,1):0;
            out.radius=sample(p.radius,out.normalizedAge,1);
            out.angle=sample(p.angle,out.normalizedAge,0);
        }
        return TimelineError::OK;
    }
};
}
