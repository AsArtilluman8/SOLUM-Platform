#pragma once
// Authored path/sweep function geometry. Cold coefficients, live C++ evaluation.
// Coordinates are declared external Z-up metres; output is SOLUM (x,z,-y).
// No effect names, frame recordings, renderer or material policy live here.
#include "SolumVfxConstructionTimeline.h"
#include <array>
#include <cstdint>
#include <vector>
#include <algorithm>
#include <cmath>

namespace solum::vfx::construction {
enum class GeometryError { OK, HIDDEN, STORAGE, INPUT, VALUES, DEGENERATE };
struct PathVertex {
    double center[3],offset[3];
    double u,v,phaseA,phaseB;
};
// A component owns one current geometry program per layer. Both paths and
// particle populations feed the SAME indexed stream, not another renderer.
class Geometry {
public:
    virtual ~Geometry()=default;
    virtual GeometryError evaluate(const PhaseState&,double)=0;
    // Per-view presentation input, separate from absolute-time simulation.
    // Legacy paths do not consume a camera and retain their exact evaluation.
    virtual bool requiresView()const{return false;}
    virtual GeometryError evaluateView(const PhaseState& phase,double time,const float*) {
        return evaluate(phase,time);
    }
    virtual const std::vector<float>& vertices()const=0;
    virtual const std::vector<float>& tangentFrames()const=0;
    virtual const std::vector<uint16_t>& indices()const=0;
    virtual const float* particleTints()const{return nullptr;}
    virtual size_t populationCount()const{return 1;}
};
class PathGeometry final:public Geometry {
    using V=std::array<double,3>;
    std::vector<PathVertex> functions;
    std::vector<uint16_t> elements;
    std::vector<uint32_t> neighbors,neighborOffsets;
    std::vector<float> mesh,candidate,frames,candidateFrames;
    std::vector<V> normals,tangents,bitangents;
    V pivot{};
    double noise=0,speed=0;
    size_t normalLimits=0,tangentLimits=0;
    static V plus(V a,V b){for(int k=0;k<3;k++)a[k]+=b[k];return a;}
    static V minus(V a,V b){for(int k=0;k<3;k++)a[k]-=b[k];return a;}
    static V times(V a,double s){for(double& x:a)x*=s;return a;}
    static double dot(V a,V b){return a[0]*b[0]+a[1]*b[1]+a[2]*b[2];}
    static V cross(V a,V b){return {a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]};}
    static bool unit(V& v){double n=dot(v,v);if(!std::isfinite(n)||n<1e-24)return false;v=times(v,1/std::sqrt(n));return true;}
    V position(size_t i)const {return {candidate[i*8],candidate[i*8+1],candidate[i*8+2]};}
    V adjacent(const std::vector<V>& data,size_t i)const {
        V out{};for(size_t at=neighborOffsets[i];at<neighborOffsets[i+1];at++)out=plus(out,data[neighbors[at]]);return out;
    }
public:
    // Transactional cold publication; callers prepare a replacement object
    // before adopting it. Every frame scratch/capacity is allocated here.
    GeometryError prepare(const PathVertex* source,size_t count,const uint16_t* indices,
            size_t indexCount,const double* origin,double roughnessNoise,double timeSpeed) {
        if(!source||!indices||!origin||count<3||count>65535||indexCount<3||indexCount>49152||indexCount%3)
            return GeometryError::STORAGE;
        if(!std::isfinite(roughnessNoise)||roughnessNoise<0||roughnessNoise>.8
                ||!std::isfinite(timeSpeed)||std::abs(timeSpeed)>20)return GeometryError::INPUT;
        for(int k=0;k<3;k++)if(!std::isfinite(origin[k])||std::abs(origin[k])>10000)return GeometryError::INPUT;
        for(size_t i=0;i<count;i++) {
            const auto& v=source[i];
            for(int k=0;k<3;k++)if(!std::isfinite(v.center[k])||!std::isfinite(v.offset[k])
                    ||std::abs(v.center[k])>10000||std::abs(v.offset[k])>10000)return GeometryError::INPUT;
            if(!std::isfinite(v.u)||!std::isfinite(v.v)||std::abs(v.u)>64||std::abs(v.v)>64
                    ||!std::isfinite(v.phaseA)||!std::isfinite(v.phaseB)
                    ||std::abs(v.phaseA)>1e6||std::abs(v.phaseB)>1e6)return GeometryError::INPUT;
        }
        for(size_t i=0;i<indexCount;i++)if(indices[i]>=count)return GeometryError::INPUT;
        try {
            PathGeometry next;
            next.functions.assign(source,source+count);next.elements.assign(indices,indices+indexCount);
            for(int k=0;k<3;k++)next.pivot[k]=origin[k];next.noise=roughnessNoise;next.speed=timeSpeed;
            next.mesh.resize(count*8);next.candidate.resize(count*8);
            next.frames.resize(count*4);next.candidateFrames.resize(count*4);
            next.normals.resize(count);next.tangents.resize(count);next.bitangents.resize(count);
            next.neighborOffsets.assign(count+1,0);
            for(size_t i=0;i<indexCount;i++)next.neighborOffsets[size_t(indices[i])+1]+=2;
            for(size_t i=1;i<=count;i++)next.neighborOffsets[i]+=next.neighborOffsets[i-1];
            next.neighbors.resize(indexCount*2);
            auto cursor=next.neighborOffsets;
            for(size_t i=0;i<indexCount;i+=3)for(int c=0;c<3;c++) {
                const uint16_t a=indices[i+size_t(c)];
                next.neighbors[cursor[a]++]=indices[i+size_t((c+1)%3)];
                next.neighbors[cursor[a]++]=indices[i+size_t((c+2)%3)];
            }
            *this=std::move(next);
        }catch(...) {return GeometryError::STORAGE;}
        return GeometryError::OK;
    }
    GeometryError evaluate(const PhaseState& phase,double seconds) {
        if(functions.empty())return GeometryError::STORAGE;
        if(!std::isfinite(seconds)||std::abs(seconds)>3600||!std::isfinite(phase.visibility)
                ||phase.visibility<0||phase.visibility>1||!std::isfinite(phase.radius)||phase.radius<0
                ||phase.radius>10000||!std::isfinite(phase.angle)||std::abs(phase.angle)>10000)return GeometryError::VALUES;
        // Exact zero cross-section is geometrically hidden for this declared
        // no-WPO authored geometry profile. Old valid buffers remain resident.
        if(!phase.active||phase.visibility<=1e-5||phase.radius==0)return GeometryError::HIDDEN;
        const double cs=std::cos(phase.angle),sn=std::sin(phase.angle);
        for(size_t i=0;i<functions.size();i++) {
            const auto& f=functions[i];
            const double modulation=1+noise*(.55*std::sin(f.phaseA+seconds*speed)
                +.3*std::sin(f.phaseB-seconds*speed*.7));
            V q;
            for(int k=0;k<3;k++)q[k]=(f.center[k]+f.offset[k]*modulation*phase.visibility-pivot[k])*phase.radius;
            const V p{q[0]*cs-q[2]*sn+pivot[0],q[1]+pivot[1],q[0]*sn+q[2]*cs+pivot[2]};
            for(double x:p)if(!std::isfinite(x)||std::abs(x)>65536)return GeometryError::VALUES;
            candidate[i*8]=float(p[0]);candidate[i*8+1]=float(p[2]);candidate[i*8+2]=float(-p[1]);
            candidate[i*8+3]=float(f.u);candidate[i*8+4]=float(f.v);
        }
        std::fill(normals.begin(),normals.end(),V{});std::fill(tangents.begin(),tangents.end(),V{});
        std::fill(bitangents.begin(),bitangents.end(),V{});
        for(size_t i=0;i<elements.size();i+=3) {
            const size_t a=elements[i],b=elements[i+1],c=elements[i+2];
            const V ab=minus(position(b),position(a)),ac=minus(position(c),position(a)),n=cross(ab,ac);
            for(size_t v:{a,b,c})normals[v]=plus(normals[v],n);
            const double du1=functions[b].u-functions[a].u,dv1=functions[b].v-functions[a].v;
            const double du2=functions[c].u-functions[a].u,dv2=functions[c].v-functions[a].v;
            const double det=du1*dv2-du2*dv1;
            if(std::abs(det)>1e-12) {
                const V t=times(minus(times(ab,dv2),times(ac,dv1)),1/det);
                const V bt=times(minus(times(ac,du1),times(ab,du2)),1/det);
                for(size_t v:{a,b,c}){tangents[v]=plus(tangents[v],t);bitangents[v]=plus(bitangents[v],bt);}
            }
        }
        size_t normalFallbacks=0,tangentFallbacks=0;
        for(size_t i=0;i<functions.size();i++) {
            V n=normals[i];
            if(!unit(n)){n=adjacent(normals,i);if(!unit(n))return GeometryError::DEGENERATE;normalFallbacks++;}
            V t=minus(tangents[i],times(n,dot(n,tangents[i])));
            if(!unit(t)) {
                V near=adjacent(tangents,i);t=minus(near,times(n,dot(n,near)));
                if(!unit(t)) {
                    // UV-parametric singularity at a collapsed cap. Normal is
                    // still area-derived; this limit frame is NOT MikkTSpace.
                    V axis=std::abs(n[0])<.8?V{1,0,0}:V{0,1,0};t=cross(n,axis);
                    if(!unit(t))return GeometryError::DEGENERATE;
                }
                tangentFallbacks++;
            }
            double side=dot(cross(n,t),bitangents[i]);
            if(std::abs(side)<1e-12){side=dot(cross(n,t),adjacent(bitangents,i));tangentFallbacks++;}
            for(int k=0;k<3;k++){candidate[i*8+5+size_t(k)]=float(n[k]);candidateFrames[i*4+size_t(k)]=float(t[k]);}
            candidateFrames[i*4+3]=side<0?-1.f:1.f;
        }
        mesh.swap(candidate);frames.swap(candidateFrames);normalLimits=normalFallbacks;tangentLimits=tangentFallbacks;
        return GeometryError::OK;
    }
    const std::vector<float>& vertices()const{return mesh;}
    const std::vector<float>& tangentFrames()const{return frames;}
    const std::vector<uint16_t>& indices()const{return elements;}
    size_t normalLimitCount()const{return normalLimits;}
    size_t tangentLimitCount()const{return tangentLimits;}
};
}
