#pragma once
// Authored construction particle populations, not an emulation of Niagara RNG.
// Cold seeded birth records -> absolute-time analytic state -> existing mesh
// stream. No frame recordings, renderer, camera owner or per-particle JNI.
#include "SolumVfxConstructionGeometry.h"
#include "SolumVfxSurfaceFrames.h"

namespace solum::vfx::construction {
struct ParticleBirth {
    // Canonical SOLUM Y-up metres/seconds; immutable particle identity is the
    // index assigned by the authored seeded producer, not UE readback ordering.
    double birth,life,size,drag;
    double position[3],velocity[3],gravity[3];
    double rotation=0,angularVelocity=0; // radians,radians/second about sprite normal
};
struct ParticleColorKey {double time,r,g,b,intensity;};
struct ParticleFade {
    // Seconds and explicit tangent angles, NOT guessed serialized defaults.
    double inSeconds=0,inStartAngle=0,inEndAngle=0;
    double outSeconds=0,outStartAngle=0,outEndAngle=0;
};

class ParticleGeometry final:public Geometry {
    struct State {double p[3],size,rgba[4],cs=1,sn=0;};
    std::vector<ParticleBirth> births;
    std::vector<uint32_t> owners;
    std::vector<uint16_t> elements;
    std::vector<float> local,mesh,candidate,frames,tints,candidateTints;
    std::vector<float> localFrames,axes;
    bool spinning=false;
    static void rotate(const float* v,const float* n,double cs,double sn,double* out) {
        double dot=v[0]*n[0]+v[1]*n[1]+v[2]*n[2];
        for(int d=0;d<3;d++)out[d]=v[d]*cs+(n[(d+1)%3]*v[(d+2)%3]-n[(d+2)%3]*v[(d+1)%3])*sn+n[d]*dot*(1-cs);
    }
    std::vector<State> states;
    std::vector<ParticleColorKey> colors;
    std::vector<Key> alphas;
    Timeline sizes;
    bool sprite=false;
    size_t activeCount=0;
    double fadeIn[4]={},fadeOut[4]={}; // duration,a,b,c; prepared only once

    // Effekseer pin82b37081: MathUtl.Easing + easing_float_without_random +
    // GetFadeAlpha WITHIN_LIFETIME. AFTER_REMOVED needs a separate lifecycle
    // input and is deliberately not represented by this packet.
    static bool prepareFade(double seconds,double start,double end,double* out) {
        if(!std::isfinite(seconds)||seconds<0||seconds>60||(seconds>0&&seconds<.001)
                ||!std::isfinite(start)||std::abs(start)>40||!std::isfinite(end)||std::abs(end)>40)return false;
        const double radians=3.14159265358979323846/180.;
        double g1=std::tan((start+45)*radians),g2=std::tan((end+45)*radians);
        out[0]=seconds;out[3]=g1;out[1]=g2-g1-2*(1-g1);out[2]=(g2-g1-3*out[1])/2;
        return true;
    }
    static double ease(const double* c,double t) {return ((c[1]*t+c[2])*t+c[3])*t;}
    double fadeAlpha(double age,double lifetime)const {
        double alpha=1;
        if(fadeIn[0]>0&&age<fadeIn[0])alpha*=ease(fadeIn,age/fadeIn[0]);
        if(fadeOut[0]>0&&age+fadeOut[0]>lifetime)
            alpha*=1-ease(fadeOut,(age+fadeOut[0]-lifetime)/fadeOut[0]);
        // Overlapping factors multiply BEFORE the single final source clamp.
        return std::clamp(alpha,0.,1.);
    }

    // Source-derived Effekseer SampleGradient subset: separate RGB/alpha keys,
    // intensity multiplied BEFORE linear interpolation; HDR is not clamped1.
    // MIT, Effekseer Project; third_party/notices/effekseer_gradient_MIT.txt.
    void color(double t,double* rgba)const {
        rgba[0]=rgba[1]=rgba[2]=rgba[3]=1;
        if(!colors.empty()) {
            size_t b=0;while(b+1<colors.size()&&colors[b].time<t)b++;
            size_t a=b?b-1:b;const auto& x=colors[a];const auto& y=colors[b];
            double q=a==b?0:std::clamp((t-x.time)/(y.time-x.time),0.,1.);
            const double first[]={x.r*x.intensity,x.g*x.intensity,x.b*x.intensity};
            const double last[]={y.r*y.intensity,y.g*y.intensity,y.b*y.intensity};
            for(int k=0;k<3;k++)rgba[k]=first[k]+(last[k]-first[k])*q;
        }
        if(!alphas.empty()) {
            size_t b=0;while(b+1<alphas.size()&&alphas[b].time<t)b++;
            size_t a=b?b-1:b;const auto& x=alphas[a];const auto& y=alphas[b];
            double q=a==b?0:std::clamp((t-x.time)/(y.time-x.time),0.,1.);
            rgba[3]=x.value+(y.value-x.value)*q;
        }
    }
public:
    bool cameraAligned=false;
    GeometryError prepare(const ParticleBirth* source,size_t count,const float* sourceVertices,
            size_t vertexCount,const uint16_t* indices,size_t indexCount,const uint32_t* particleOwners,
            bool isSprite,CurveView sizeCurve,const ParticleColorKey* colorKeys,size_t colorCount,
            const Key* alphaKeys,size_t alphaCount,const ParticleFade& fade={},bool camera=false) {
        if(!source||!sourceVertices||!indices||!particleOwners||count<1||count>4096
                ||vertexCount<3||vertexCount>65535||indexCount<3||indexCount>49152||indexCount%3
                ||colorCount>8||alphaCount>8||(colorCount&&!colorKeys)||(alphaCount&&!alphaKeys))return GeometryError::STORAGE;
        for(size_t i=0;i<count;i++) {
            const auto& p=source[i];
            if(!std::isfinite(p.rotation)||std::abs(p.rotation)>10000
                    ||!std::isfinite(p.angularVelocity)||std::abs(p.angularVelocity)>10000
                    ||(!isSprite&&(p.rotation!=0||p.angularVelocity!=0)))return GeometryError::INPUT;
            if(!std::isfinite(p.birth)||p.birth<0||p.birth>30||!std::isfinite(p.life)||p.life<=0||p.life>30
                    ||!std::isfinite(p.size)||p.size<0||p.size>1000||!std::isfinite(p.drag)||p.drag<0||p.drag>100)
                return GeometryError::INPUT;
            for(int k=0;k<3;k++)if(!std::isfinite(p.position[k])||std::abs(p.position[k])>10000
                    ||!std::isfinite(p.velocity[k])||std::abs(p.velocity[k])>10000
                    ||!std::isfinite(p.gravity[k])||std::abs(p.gravity[k])>10000)return GeometryError::INPUT;
        }
        for(size_t v=0;v<vertexCount;v++) {
            if(particleOwners[v]>=count)return GeometryError::INPUT;
            for(int k=0;k<8;k++)if(!std::isfinite(sourceVertices[v*8+size_t(k)]))return GeometryError::INPUT;
            // Camera packet v3 declares canonical local XY offsets and +Z
            // normal; arbitrary authored mesh orientation is NOT reinterpreted.
            if(camera&&(!isSprite||std::abs(sourceVertices[v*8+2])>1e-6
                    ||std::abs(sourceVertices[v*8+5])>1e-6||std::abs(sourceVertices[v*8+6])>1e-6
                    ||std::abs(sourceVertices[v*8+7]-1)>1e-6))return GeometryError::INPUT;
        }
        if(sizeCurve.count&&sizeCurve.keys)
            for(size_t i=0;i<sizeCurve.count;i++)if(sizeCurve.keys[i].value<0)return GeometryError::INPUT;
        for(size_t i=0;i<indexCount;i+=3) {
            if(indices[i]>=vertexCount||indices[i+1]>=vertexCount||indices[i+2]>=vertexCount)return GeometryError::INPUT;
            if(particleOwners[indices[i]]!=particleOwners[indices[i+1]]
                    ||particleOwners[indices[i]]!=particleOwners[indices[i+2]])return GeometryError::INPUT;
        }
        double last=-1;
        for(size_t i=0;i<colorCount;i++) {
            const auto& c=colorKeys[i];
            if(!std::isfinite(c.time)||c.time<=last||c.time<0||c.time>1||!std::isfinite(c.intensity)
                    ||c.intensity<0||c.intensity>100)return GeometryError::INPUT;
            for(double x:{c.r,c.g,c.b})if(!std::isfinite(x)||x<0||x>1)return GeometryError::INPUT;
            last=c.time;
        }
        last=-1;
        for(size_t i=0;i<alphaCount;i++) {
            const auto& c=alphaKeys[i];
            if(!std::isfinite(c.time)||c.time<=last||c.time<0||c.time>1
                    ||!std::isfinite(c.value)||c.value<0||c.value>1)return GeometryError::INPUT;
            last=c.time;
        }
        try {
            ParticleGeometry next;
            if(!prepareFade(fade.inSeconds,fade.inStartAngle,fade.inEndAngle,next.fadeIn)
                    ||!prepareFade(fade.outSeconds,fade.outStartAngle,fade.outEndAngle,next.fadeOut))
                return GeometryError::INPUT;
            PhaseView phase;phase.start=0;phase.end=1;phase.radius=sizeCurve;
            if(next.sizes.prepare(&phase,1)!=TimelineError::OK)return GeometryError::INPUT;
            next.births.assign(source,source+count);next.owners.assign(particleOwners,particleOwners+vertexCount);
            next.local.assign(sourceVertices,sourceVertices+vertexCount*8);next.mesh=next.local;next.candidate=next.local;
            next.elements.assign(indices,indices+indexCount);next.states.resize(count);
            next.tints.resize(vertexCount*4,1);next.candidateTints=next.tints;next.sprite=isSprite;next.cameraAligned=camera;
            if(colorCount)next.colors.assign(colorKeys,colorKeys+colorCount);
            if(alphaCount)next.alphas.assign(alphaKeys,alphaKeys+alphaCount);
            if(solum::vfx::deriveSurfaceTangents(sourceVertices,vertexCount,indices,indexCount,next.frames)!=solum::vfx::SurfaceError::OK)
                return GeometryError::DEGENERATE;
            for(const auto& b:next.births)next.spinning|=b.rotation!=0||b.angularVelocity!=0;
            if(next.spinning) {
                next.localFrames=next.frames;next.axes.resize(vertexCount*3);
                std::vector<std::array<float,3>> normalByOwner(count);
                std::vector<bool> hasNormal(count,false);
                for(size_t v=0;v<vertexCount;v++) {
                    const float* n=sourceVertices+v*8+5;
                    double length=std::sqrt(double(n[0])*n[0]+double(n[1])*n[1]+double(n[2])*n[2]);
                    if(!std::isfinite(length)||length<1e-6)return GeometryError::INPUT;
                    double distance=0;
                    for(int d=0;d<3;d++){next.axes[v*3+d]=float(n[d]/length);distance+=sourceVertices[v*8+d]*n[d]/length;}
                    if(std::abs(distance)>1e-5)return GeometryError::INPUT; // sprite offsets lie in its normal plane
                    size_t owner=particleOwners[v];
                    for(int d=0;d<3;d++) {
                        if(hasNormal[owner]&&std::abs(normalByOwner[owner][d]-next.axes[v*3+d])>1e-5)return GeometryError::INPUT;
                        normalByOwner[owner][d]=next.axes[v*3+d];
                    }
                    hasNormal[owner]=true;
                }
            }
            *this=std::move(next);
        }catch(...){return GeometryError::STORAGE;}
        return GeometryError::OK;
    }
    GeometryError evaluate(const PhaseState& phase,double seconds)override {
        return evaluateView(phase,seconds,nullptr);
    }
    bool requiresView()const override{return cameraAligned;}
    GeometryError evaluateView(const PhaseState& phase,double seconds,const float* view)override {
        double basis[9]={1,0,0,0,1,0,0,0,1};
        if(cameraAligned) {
            if(!view)return GeometryError::INPUT;
            for(int i=0;i<6;i++)if(!std::isfinite(view[i]))return GeometryError::VALUES;
            double n[3]={-view[0],-view[1],-view[2]},up[3]={view[3],view[4],view[5]};
            auto unit=[](double* v){double l=std::sqrt(v[0]*v[0]+v[1]*v[1]+v[2]*v[2]);
                if(!std::isfinite(l)||l<1e-6)return false;for(int i=0;i<3;i++)v[i]/=l;return true;};
            if(!unit(n))return GeometryError::VALUES;
            double right[3]={up[1]*n[2]-up[2]*n[1],up[2]*n[0]-up[0]*n[2],up[0]*n[1]-up[1]*n[0]};
            if(!unit(right))return GeometryError::VALUES;
            double corrected[3]={n[1]*right[2]-n[2]*right[1],n[2]*right[0]-n[0]*right[2],n[0]*right[1]-n[1]*right[0]};
            for(int i=0;i<3;i++){basis[i]=right[i];basis[3+i]=corrected[i];basis[6+i]=n[i];}
        }
        if(births.empty())return GeometryError::STORAGE;
        if(!std::isfinite(seconds)||std::abs(seconds)>3600||!std::isfinite(phase.visibility)
                ||phase.visibility<0||phase.visibility>1||phase.radius!=1||phase.angle!=0)return GeometryError::VALUES;
        if(!phase.active||phase.visibility<=1e-5){activeCount=0;return GeometryError::HIDDEN;}
        size_t alive=0;
        for(size_t i=0;i<births.size();i++) {
            const auto& p=births[i];auto& out=states[i];double raw=seconds-p.birth;
            bool live=raw>=0&&raw<p.life;double age=std::clamp(raw,0.,p.life),t=age/p.life;
            if(spinning) {double angle=std::remainder(p.rotation+p.angularVelocity*age,6.2831853071795864769);
                out.cs=std::cos(angle);out.sn=std::sin(angle);}
            PhaseState sizeState;if(sizes.evaluate(t,&sizeState,1)!=TimelineError::OK)return GeometryError::VALUES;
            // Same drag/gravity closed form as the proven authored source.
            // expm1 and a short series preserve the zero-drag limit, avoiding
            // cancellation for small drag*age. No frame-history integration.
            double k=age,g=.5*age*age;
            if(p.drag>0) {
                double x=p.drag*age;
                k=-std::expm1(-x)/p.drag;
                g=std::abs(x)<1e-4?age*age*(.5-x/6+x*x/24-x*x*x/120):(age-k)/p.drag;
            }
            for(int d=0;d<3;d++) {
                out.p[d]=p.position[d]+p.velocity[d]*k+p.gravity[d]*g;
                if(!std::isfinite(out.p[d])||std::abs(out.p[d])>65536)return GeometryError::VALUES;
            }
            double envelope=sprite?1:std::max(0.,std::min({1.,age/.1,(p.life-age)/.25}));
            out.size=live?p.size*phase.visibility*sizeState.radius*envelope:0;
            if(!std::isfinite(out.size)||out.size<0||out.size>10000)return GeometryError::VALUES;
            color(t,out.rgba);out.rgba[3]*=fadeAlpha(age,p.life);
            if(!live&&sprite)out.rgba[3]=0;
            // Alpha alone is not a visibility proof: an opaque/custom material
            // may ignore it. Keep geometry unless lifecycle/size hides it.
            if(out.size>1e-5)alive++;
        }
        if(!alive){activeCount=0;return GeometryError::HIDDEN;}
        for(size_t v=0;v<owners.size();v++) {
            const auto& p=states[owners[v]];
            double rotated[3];if(spinning)rotate(local.data()+v*8,axes.data()+v*3,p.cs,p.sn,rotated);
            for(int d=0;d<3;d++) {
                double offset=spinning?rotated[d]:local[v*8+size_t(d)];
                if(cameraAligned)offset=basis[d]*(spinning?rotated[0]:local[v*8])+basis[3+d]*(spinning?rotated[1]:local[v*8+1]);
                double x=p.p[d]+offset*p.size;
                if(!std::isfinite(x)||std::abs(x)>65536)return GeometryError::VALUES;
                candidate[v*8+size_t(d)]=float(x);
                if(cameraAligned)candidate[v*8+5+size_t(d)]=float(basis[6+d]);
            }
            for(size_t k=0;k<4;k++)candidateTints[v*4+k]=float(p.rgba[k]);
        }
        // Publish the frame only after all candidate positions are valid.
        // Same orthonormal frame,zero per-frame allocation/tangent derivation.
        if(cameraAligned||spinning)for(size_t v=0;v<owners.size();v++) {
            double tangent[3]={1,0,0};
            if(spinning)rotate(localFrames.data()+v*4,axes.data()+v*3,states[owners[v]].cs,states[owners[v]].sn,tangent);
            for(int d=0;d<3;d++)frames[v*4+size_t(d)]=float(cameraAligned
                ?(spinning?basis[d]*tangent[0]+basis[3+d]*tangent[1]:basis[d]):tangent[d]);
        }
        mesh.swap(candidate);tints.swap(candidateTints);activeCount=alive;return GeometryError::OK;
    }
    const std::vector<float>& vertices()const override{return mesh;}
    const std::vector<float>& tangentFrames()const override{return frames;}
    const std::vector<uint16_t>& indices()const override{return elements;}
    const float* particleTints()const override{return tints.data();}
    size_t liveParticles()const{return activeCount;}
    size_t populationCount()const override{return births.size();}
};
}
