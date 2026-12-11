#pragma once
#include "SolumCreatorContract.h"
#include <algorithm>
#include <array>
#include <cmath>
#include <string>
#include <vector>

namespace solum::creator::anvil {
// Body editing on a stored character base (solum.anvil.base v1): a smooth space warp applied identically to the guide
// surface, every render mesh and the joints, so outfit modules and hair (built from the shaped base) refit by
// construction. Document solum.anvil.base_shape v1, every slider in [-1, 1], 0 = the base as stored:
//   bust, glute      forward / backward volume at landmarks found on the base itself (see below)
//   waist, hips      radial (x, z) scale of the trunk around the vertical trunk axis, Gaussian in height
//   height           uniform vertical scale about the floor (+-8 %)
// Landmarks (no hand-placed points): bust apex per side = the most forward torso-region guide vertex with
// 0.035 < |x - axis| < 0.6 x chest radius, between (spine-2 - 6 cm) and (neck - 5 cm); glute apex per side = the
// most backward vertex with 0.02 < |x| < 0.16 between (upper-leg - 25 % of the thigh) and the pelvis joint. Radii of influence come from
// the measured trunk radius at that height (convex extent), so they scale with the body. Falloff: smoothstep.
// Units: displacement amplitudes are fractions of the influence radius (bust 0.45, glute 0.35); radial scales 18 %.
class BaseShape {
public:
    using P = std::array<double,3>;
    double bust=0,glute=0,waist=0,hips=0,height=0;
    // optional dynamic state (from JiggleSim): soft-tissue offsets at the landmarks (both sides) and a root offset
    P dynBust{0,0,0},dynGlute{0,0,0},root{0,0,0};
    std::uint64_t revision=1;

    static BaseShape decode(const Json& v){
        require(v.IsObject(),"OBJECT_REQUIRED");
        if(v.HasMember("dynamic"))fields(v,{"schema","version","revision","bust","glute","waist","hips","height","dynamic"});
        else fields(v,{"schema","version","revision","bust","glute","waist","hips","height"});
        require(string(v["schema"],1,64)=="solum.anvil.base_shape"&&v["version"].IsUint()&&v["version"].GetUint()==1,
                "ANVIL_BASE_SHAPE_VERSION");
        require(v["revision"].IsUint64(),"SCENE_REVISION_INVALID");
        const auto n=[&](const char* k){require(v[k].IsNumber()&&std::isfinite(v[k].GetDouble())&&
            std::abs(v[k].GetDouble())<=1,"ANVIL_BASE_SHAPE_RANGE");return v[k].GetDouble();};
        BaseShape s;s.revision=v["revision"].GetUint64();
        s.bust=n("bust");s.glute=n("glute");s.waist=n("waist");s.hips=n("hips");s.height=n("height");
        if(v.HasMember("dynamic")){
            const auto& d=v["dynamic"];fields(d,{"bust_m","glute_m","root_m"});
            const auto p3=[&](const Json& a){require(a.IsArray()&&a.Size()==3,"ANVIL_BASE_SHAPE_DYNAMIC");P q;
                for(unsigned i=0;i<3;++i){require(a[i].IsNumber()&&std::abs(a[i].GetDouble())<=.5,"ANVIL_BASE_SHAPE_DYNAMIC");q[i]=a[i].GetDouble();}return q;};
            s.dynBust=p3(d["bust_m"]);s.dynGlute=p3(d["glute_m"]);s.root=p3(d["root_m"]);
        }
        return s;
    }

    struct Landmarks { P bust[2],glute[2],axis; double bustR=0,gluteR=0,waistY=0,hipY=0,sigma=0,floor=0,trunkR=0; };

    static P vec(const Json& v){P p;for(unsigned i=0;i<3;++i)p[i]=v[i].GetDouble();return p;}

    // landmarks from the stored (unshaped) guide; region = nearest joint chain is approximated by height bands of
    // the trunk joints (the outfit builder's finer classification is not needed for these extrema)
    static Landmarks measure(const Json& base){
        const auto& J=base["joints"];
        for(const char* k:{"pelvis","spine-2","neck","l-upper-leg","l-knee"})require(J.HasMember(k),"ANVIL_OUTFIT_MARKER_MISSING");
        const auto pelvis=vec(J["pelvis"]),chest=vec(J["spine-2"]),neck=vec(J["neck"]),hipJ=vec(J["l-upper-leg"]),knee=vec(J["l-knee"]);
        std::vector<P> g;for(const auto& p:base["guide"]["points"].GetArray())g.push_back(vec(p));
        Landmarks L;L.axis=pelvis;L.floor=1e9;for(const auto& p:g)L.floor=std::min(L.floor,p[1]);
        const auto trunkR=[&](double y){
            double r=0;
            for(const auto& p:g){if(std::abs(p[1]-y)<.01&&std::abs(p[0]-pelvis[0])<.2)r=std::max(r,std::hypot(p[0]-pelvis[0],p[2]-pelvis[2]));}
            return r;};
        const double rc=trunkR(chest[1]);require(rc>.05,"ANVIL_BASE_SHAPE_LANDMARK");
        for(int side=0;side<2;++side){
            const double sg=side?-1:1;double bz=-1e9,gz=1e9;
            for(const auto& p:g){
                const auto dx=(p[0]-pelvis[0])*sg;
                if(p[1]>chest[1]-.06&&p[1]<neck[1]-.05&&dx>.035&&dx<.6*rc&&p[2]>bz){bz=p[2];L.bust[side]=p;}
                if(p[1]<pelvis[1]&&p[1]>hipJ[1]-.25*(hipJ[1]-knee[1])&&dx>.02&&dx<.16&&p[2]<gz){gz=p[2];L.glute[side]=p;}
            }
            require(bz>-1e8&&gz<1e8,"ANVIL_BASE_SHAPE_LANDMARK");
        }
        L.bustR=.75*rc;L.gluteR=.8*trunkR(L.glute[0][1]);
        L.trunkR=trunkR(L.glute[0][1]);
        L.waistY=pelvis[1]+.32*(chest[1]-pelvis[1]);L.hipY=L.glute[0][1];L.sigma=.22*(chest[1]-pelvis[1]);
        return L;
    }

    static double smooth(double t){t=std::clamp(t,0.,1.);return 1-t*t*(3-2*t);}

    P warp(const P& p,const Landmarks& L)const{
        P q=p;
        for(int side=0;side<2;++side){
            const auto& a=L.bust[side];const double d=std::sqrt((p[0]-a[0])*(p[0]-a[0])+(p[1]-a[1])*(p[1]-a[1])+(p[2]-a[2])*(p[2]-a[2]));
            // only the front half-space of the chest moves (no change to the back through the body)
            if(p[2]>L.axis[2]){const auto f=smooth(d/L.bustR);const auto w=f*bust*.45*L.bustR;q[2]+=w;q[1]-=.25*std::abs(w)*(bust>0);
                for(int k=0;k<3;++k)q[std::size_t(k)]+=f*dynBust[std::size_t(k)];}
            const auto& b=L.glute[side];const double e=std::sqrt((p[0]-b[0])*(p[0]-b[0])+(p[1]-b[1])*(p[1]-b[1])+(p[2]-b[2])*(p[2]-b[2]));
            if(p[2]<L.axis[2]){const auto f=smooth(e/L.gluteR);const auto w=f*glute*.35*L.gluteR;q[2]-=w;q[1]-=.15*std::abs(w)*(glute>0);
                for(int k=0;k<3;++k)q[std::size_t(k)]+=f*dynGlute[std::size_t(k)];}
        }
        const auto band=[&](double y0){return std::exp(-.5*(p[1]-y0)*(p[1]-y0)/(L.sigma*L.sigma));};
        // radial scale limited to the trunk: weight falls from 1 at 1.1 x to 0 at 1.45 x the measured hip radius,
        // so hands hanging at hip height are not bent
        const double rh=std::hypot(p[0]-L.axis[0],p[2]-L.axis[2]);
        const double k=1+.18*(waist*band(L.waistY)+hips*band(L.hipY))*smooth((rh-1.1*L.trunkR)/(.35*L.trunkR));
        q[0]=L.axis[0]+(q[0]-L.axis[0])*k;q[2]=L.axis[2]+(q[2]-L.axis[2])*k;
        q[1]=L.floor+(q[1]-L.floor)*(1+.08*height);
        return {q[0]+root[0],q[1]+root[1],q[2]+root[2]};
    }

    // apply in place to guide, render meshes and joints; records the shape and landmarks in base["shape"]
    void apply(rapidjson::Document& base)const{
        const auto L=measure(base);
        const auto move=[&](Json& arr){for(auto& v:arr.GetArray()){const auto q=warp(vec(v),L);for(unsigned i=0;i<3;++i)v[i].SetDouble(q[i]);}};
        move(base["guide"]["points"]);
        for(auto& o:base["render"].GetArray())move(o["points"]);
        for(auto it=base["joints"].MemberBegin();it!=base["joints"].MemberEnd();++it){
            const auto q=warp(vec(it->value),L);for(unsigned i=0;i<3;++i)it->value[i].SetDouble(q[i]);}
        last=L;
    }
    void witness(JsonWriter& out)const{
        out.StartObject();
        out.Key("bustApex");out.StartArray();for(int s=0;s<2;++s){out.StartArray();for(auto x:last.bust[s])out.Double(x);out.EndArray();}out.EndArray();
        out.Key("gluteApex");out.StartArray();for(int s=0;s<2;++s){out.StartArray();for(auto x:last.glute[s])out.Double(x);out.EndArray();}out.EndArray();
        out.Key("bustRadiusM");out.Double(last.bustR);out.Key("gluteRadiusM");out.Double(last.gluteR);
        out.Key("waistY");out.Double(last.waistY);out.Key("hipY");out.Double(last.hipY);
        out.EndObject();
    }
    const Landmarks& landmarks()const{return last;}
private:
    mutable Landmarks last{};
};

// Soft-tissue jiggle: one damped spring per landmark group (vertical, the dominant axis in a hop), driven by the
// root acceleration of a motion: x'' = -w^2 x - 2 z w x' - gain * a_root, semi-implicit Euler at 1/240 s,
// |x| clamped to half the landmark's influence radius. Document solum.anvil.jiggle v1:
//   bust / glute: [natural frequency Hz, damping ratio, gain]   (tissue data: no defaults in code)
//   motion: {kind "hop", height_m, period_s, cycles, samples}   root y(t) = height * |sin(pi t / period)|
// Output: samples over the last cycle (after the transient): time, root y, bust y offset, glute y offset.
struct JiggleSim {
    std::array<double,3> bust{},glute{};double height=0,period=1;unsigned cycles=3,samples=8;
    static JiggleSim decode(const Json& v){
        require(v.IsObject(),"OBJECT_REQUIRED");fields(v,{"schema","version","revision","bust","glute","motion"});
        require(string(v["schema"],1,64)=="solum.anvil.jiggle"&&v["version"].IsUint()&&v["version"].GetUint()==1,"ANVIL_JIGGLE_VERSION");
        const auto num=[](const Json& x,double lo,double hi){require(x.IsNumber()&&std::isfinite(x.GetDouble())&&x.GetDouble()>=lo&&x.GetDouble()<=hi,"ANVIL_JIGGLE_RANGE");return x.GetDouble();};
        JiggleSim j;
        for(int g=0;g<2;++g){const auto& a=v[g?"glute":"bust"];require(a.IsArray()&&a.Size()==3,"ANVIL_JIGGLE_RANGE");
            auto& t=g?j.glute:j.bust;t={num(a[0],.3,12),num(a[1],0,2),num(a[2],0,3)};}
        const auto& m=v["motion"];fields(m,{"kind","height_m","period_s","cycles","samples"});
        require(string(m["kind"],1,16)=="hop","ANVIL_JIGGLE_MOTION");
        j.height=num(m["height_m"],0,.5);j.period=num(m["period_s"],.2,4);
        j.cycles=unsigned(num(m["cycles"],2,10));j.samples=unsigned(num(m["samples"],2,24));
        return j;
    }
    void run(JsonWriter& out,double bustR,double gluteR)const{
        const double dt=1./240,PI=3.14159265358979323846;
        const auto rootY=[&](double t){return height*std::abs(std::sin(PI*t/period));};
        const auto acc=[&](double t){return (rootY(t+dt)-2*rootY(t)+rootY(t-dt))/(dt*dt);};
        double x[2]={0,0},v[2]={0,0};const std::array<double,3>* prm[2]={&bust,&glute};const double lim[2]={.5*bustR,.5*gluteR};
        const double total=cycles*period,start=(cycles-1)*period;unsigned next=0,clamped=0;
        out.StartArray();
        for(double t=0;t<=total+1e-9&&next<samples;t+=dt){
            if(t>=start+period*next/samples-1e-9){
                out.StartObject();out.Key("t");out.Double(t-start);out.Key("rootY");out.Double(rootY(t));
                out.Key("bustY");out.Double(x[0]);out.Key("gluteY");out.Double(x[1]);out.EndObject();++next;}
            const auto a=acc(t);
            for(int g=0;g<2;++g){const auto w=2*PI*(*prm[g])[0],z=(*prm[g])[1],k=(*prm[g])[2];
                v[g]+=dt*(-w*w*x[g]-2*z*w*v[g]-k*a);x[g]+=dt*v[g];
                if(std::abs(x[g])>lim[g]){x[g]=std::copysign(lim[g],x[g]);v[g]=0;++clamped;}}
        }
        out.EndArray();
        last_clamped=clamped;
    }
    mutable unsigned last_clamped=0;
};
} // namespace solum::creator::anvil
