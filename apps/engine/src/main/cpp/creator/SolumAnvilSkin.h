#pragma once
#include "SolumCreatorContract.h"
#include <algorithm>
#include <array>
#include <cmath>
#include <cstdint>
#include <string>
#include <vector>

namespace solum::creator::anvil {
// Skin colouring on a stored character base (solum.anvil.base v1): per-vertex linear colour of the render body by
// anatomical zones, plus the scale that maps the body's authored UVs to a tileable pore map (anvil.material.bake
// pattern "pores"). Document solum.anvil.skin v1 (colours linear RGB 0..1, amounts 0..1):
//   tone            base skin colour
//   flush, flush_amount     redness of cheeks, nose, ears, knuckles, knees, elbows
//   lip                     lip colour
//   lid_amount              darker, cooler upper lids / eye sockets
//   mottling                low-frequency 3-D value noise (+-) on the tone
//   freckles                density of small darker spots on nose bridge, cheeks and shoulders
//   pore_tile_m             metres per repeat of the pore map
// Landmarks are measured on the base itself (no hand-placed points), scaled by the measured head width W:
//   nose tip = most forward head vertex with |x| < 0.08 W; lips = most forward vertex 0.09..0.26 W below the nose
//   tip, |x| < 0.1 W; cheeks = most forward vertex near (+-0.27 W, nose tip y + 0.03 W); eyes = centroids of the
//   eye_l / eye_r render objects; ears = head vertices with |x| > 0.42 W at eye..lip height.
// Zone weights use smooth falloffs with radii in W units (lips 0.16 x 0.07, nose 0.11, cheeks 0.2, lids 0.14).
class SkinBuilder {
public:
    using P = std::array<double,3>;
    struct Style { std::array<double,3> tone{},flush{},lip{},iris{},sclera{};double flushAmount=0,lidAmount=0,mottling=0,freckles=0,poreTile=.015,irisDeg=0,pupilDeg=0; };

    static Style decode(const Json& v){
        require(v.IsObject(),"OBJECT_REQUIRED");
        fields(v,{"schema","version","revision","tone","flush","flush_amount","lip","lid_amount","mottling","freckles","pore_tile_m","eye"});
        require(string(v["schema"],1,64)=="solum.anvil.skin"&&v["version"].IsUint()&&v["version"].GetUint()==1,"ANVIL_SKIN_VERSION");
        require(v["revision"].IsUint64(),"SCENE_REVISION_INVALID");
        const auto num=[](const Json& x,double lo,double hi){require(x.IsNumber()&&std::isfinite(x.GetDouble())&&x.GetDouble()>=lo&&x.GetDouble()<=hi,"ANVIL_SKIN_RANGE");return x.GetDouble();};
        const auto rgb=[&](const Json& a){require(a.IsArray()&&a.Size()==3,"ANVIL_SKIN_RANGE");return std::array<double,3>{num(a[0],0,1),num(a[1],0,1),num(a[2],0,1)};};
        Style s;s.tone=rgb(v["tone"]);s.flush=rgb(v["flush"]);s.lip=rgb(v["lip"]);
        s.flushAmount=num(v["flush_amount"],0,1);s.lidAmount=num(v["lid_amount"],0,1);s.mottling=num(v["mottling"],0,.5);
        s.freckles=num(v["freckles"],0,1);s.poreTile=num(v["pore_tile_m"],.003,.1);
        // eye: {iris rgb, sclera rgb, iris_deg, pupil_deg}: half-angles from the gaze axis (eyeball centre -> cornea)
        const auto& e=v["eye"];fields(e,{"iris","sclera","iris_deg","pupil_deg"});
        s.iris=rgb(e["iris"]);s.sclera=rgb(e["sclera"]);s.irisDeg=num(e["iris_deg"],5,60);s.pupilDeg=num(e["pupil_deg"],1,40);
        require(s.pupilDeg<s.irisDeg,"ANVIL_SKIN_RANGE");
        return s;
    }

    static P vec(const Json& v){P p;for(unsigned i=0;i<3;++i){require(v[i].IsNumber(),"ANVIL_BASE_POINT");p[i]=v[i].GetDouble();}return p;}
    static double d2(const P& a,const P& b){return (a[0]-b[0])*(a[0]-b[0])+(a[1]-b[1])*(a[1]-b[1])+(a[2]-b[2])*(a[2]-b[2]);}
    static double fall(double t){t=std::clamp(t,0.,1.);return 1-t*t*(3-2*t);}
    static double hash(std::int64_t x,std::int64_t y,std::int64_t z){
        std::uint64_t h=std::uint64_t(x)*0x9E3779B97F4A7C15ull^std::uint64_t(y)*0xC2B2AE3D27D4EB4Full^std::uint64_t(z)*0x165667B19E3779F9ull;
        h^=h>>31;h*=0xBF58476D1CE4E5B9ull;h^=h>>29;return double(h>>11)/double(1ull<<53);}
    static double noise3(const P& p,double cell){   // trilinear value noise
        const double x=p[0]/cell,y=p[1]/cell,z=p[2]/cell;
        const auto X=std::int64_t(std::floor(x)),Y=std::int64_t(std::floor(y)),Z=std::int64_t(std::floor(z));
        const double fx=x-double(X),fy=y-double(Y),fz=z-double(Z);
        const auto s=[](double t){return t*t*(3-2*t);};
        double r=0;
        for(int k=0;k<8;++k){const int i=k&1,j=(k>>1)&1,l=(k>>2)&1;
            r+=hash(X+i,Y+j,Z+l)*(i?s(fx):1-s(fx))*(j?s(fy):1-s(fy))*(l?s(fz):1-s(fz));}
        return r;
    }

    void build(JsonWriter& out,const Json& base,const Style& s)const{
        require(base.HasMember("render")&&base["render"].IsArray()&&base.HasMember("joints"),"ANVIL_SKIN_BASE");
        const Json* body=nullptr;std::vector<P> eyes;
        for(const auto& o:base["render"].GetArray()){
            const std::string id=o["id"].GetString();
            if(id=="body")body=&o;
            if(id=="eye_l"||id=="eye_r"){P c{0,0,0};double n=0;for(const auto& p:o["points"].GetArray()){const auto q=vec(p);for(int k=0;k<3;++k)c[std::size_t(k)]+=q[std::size_t(k)];n+=1;}
                eyes.push_back({c[0]/n,c[1]/n,c[2]/n});}
        }
        require(body!=nullptr&&eyes.size()==2,"ANVIL_SKIN_BASE");
        // cornea centroids give the gaze axis of each eye
        std::vector<std::pair<std::string,P>> corneas;
        for(const auto& o:base["render"].GetArray()){const std::string id=o["id"].GetString();
            if(id=="cornea_l"||id=="cornea_r"){P c{0,0,0};double n=0;for(const auto& p:o["points"].GetArray()){const auto q=vec(p);for(int k=0;k<3;++k)c[std::size_t(k)]+=q[std::size_t(k)];n+=1;}
                corneas.push_back({id,{c[0]/n,c[1]/n,c[2]/n}});}}
        require(corneas.size()==2,"ANVIL_SKIN_BASE");
        std::vector<P> pts;for(const auto& p:(*body)["points"].GetArray())pts.push_back(vec(p));
        const auto neck=vec(base["joints"]["neck"]);
        // head width W (x extent of vertices above the eyes' height - 2 cm, i.e. the cranium, excluding ears' tips)
        const double eyeY=(eyes[0][1]+eyes[1][1])/2,cx=(eyes[0][0]+eyes[1][0])/2;
        double xmin=1e9,xmax=-1e9;for(const auto& p:pts)if(p[1]>eyeY+.02){xmin=std::min(xmin,p[0]);xmax=std::max(xmax,p[0]);}
        const double W=xmax-xmin;require(W>.08&&W<.3,"ANVIL_SKIN_LANDMARK");
        const auto forward=[&](auto ok){double z=-1e9;P best{0,0,0};for(const auto& p:pts)if(p[1]>neck[1]&&ok(p)&&p[2]>z){z=p[2];best=p;}
            require(z>-1e8,"ANVIL_SKIN_LANDMARK");return best;};
        const P nose=forward([&](const P& p){return std::abs(p[0]-cx)<.08*W&&p[1]<eyeY;});
        const P lips=forward([&](const P& p){return std::abs(p[0]-cx)<.1*W&&p[1]<nose[1]-.09*W&&p[1]>nose[1]-.26*W;});
        P cheek[2];
        for(int k=0;k<2;++k){const double sx=k?-1:1;
            cheek[k]=forward([&](const P& p){return std::abs(p[0]-(cx+sx*.27*W))<.04*W&&std::abs(p[1]-(nose[1]+.03*W))<.04*W;});}
        // pore UV scale: median metres per UV unit over body triangles
        const auto& T=(*body)["triangles"];const auto& U=(*body)["uv0Corners"];
        require(U.Size()==3*T.Size(),"ANVIL_SKIN_UV");
        std::vector<double> ratio;
        for(rapidjson::SizeType t=0;t<T.Size();t+=7){
            const auto a=pts[T[t][0].GetUint()],b=pts[T[t][1].GetUint()];
            const double ua=U[3*t][0].GetDouble(),va=U[3*t][1].GetDouble(),ub=U[3*t+1][0].GetDouble(),vb=U[3*t+1][1].GetDouble();
            const double uvl=std::hypot(ub-ua,vb-va);if(uvl>1e-6)ratio.push_back(std::sqrt(d2(a,b))/uvl);
        }
        require(!ratio.empty(),"ANVIL_SKIN_UV");
        std::nth_element(ratio.begin(),ratio.begin()+std::ptrdiff_t(ratio.size()/2),ratio.end());
        const double mPerUv=ratio[ratio.size()/2];
        out.StartObject();
        out.Key("vertexColors");out.StartArray();
        unsigned freckled=0;
        for(const auto& p:pts){
            std::array<double,3> c=s.tone;
            const double mott=1+s.mottling*(2*noise3(p,.035)-1)+.5*s.mottling*(2*noise3(p,.011)-1);
            for(auto& x:c)x*=mott;
            double flush=0,lip=0,lid=0;
            if(p[1]>neck[1]&&p[2]>nose[2]-.6*W){   // face front
                lip=fall(std::hypot((p[0]-lips[0])/(.16*W),(p[1]-lips[1])/(.07*W)));
                flush=std::max(flush,fall(std::sqrt(d2(p,nose))/(.11*W)));
                for(const auto& ch:cheek)flush=std::max(flush,.8*fall(std::sqrt(d2(p,ch))/(.2*W)));
                for(const auto& e:eyes)lid=std::max(lid,fall(std::sqrt(d2(p,e))/(.14*W))*(p[1]>e[1]-.01*W?1:.5));
            }
            if(p[1]>lips[1]&&p[1]<eyeY+.05*W&&std::abs(p[0]-cx)>.42*W&&p[1]>neck[1])flush=std::max(flush,.7);  // ears
            if(std::abs(p[0]-cx)>.36&&p[1]<neck[1])flush=std::max(flush,.45*noise3(p,.02)+.25);                   // hands
            for(int k=0;k<3;++k){
                auto& x=c[std::size_t(k)];
                x=x+(s.flush[std::size_t(k)]-x)*s.flushAmount*flush;
                x=x*(1-s.lidAmount*lid*(k==2?.55:1));
                x=x+(s.lip[std::size_t(k)]-x)*lip;
            }
            // freckles: sparse spots (3-D hash cells of 4 mm) on the upper face and shoulders
            if(s.freckles>0&&((p[1]>lips[1]&&p[1]<eyeY+.05*W&&p[2]>nose[2]-.5*W)||(p[1]<neck[1]&&p[1]>neck[1]-.15))){
                const double cell=.004;const auto X=std::int64_t(std::floor(p[0]/cell)),Y=std::int64_t(std::floor(p[1]/cell)),Z=std::int64_t(std::floor(p[2]/cell));
                if(hash(X,Y,Z)<.06*s.freckles){for(auto& x:c)x*=.78;++freckled;}
            }
            out.StartArray();for(auto x:c)out.Double(std::clamp(x,0.,1.));out.EndArray();
        }
        out.EndArray();
        out.Key("uvScale");out.Double(mPerUv/s.poreTile);
        // eye colours: per eye vertex by angle from the gaze axis (iris ring with a darker limbal edge, pupil)
        out.Key("eyeColors");out.StartObject();
        unsigned irisVerts=0;
        for(const auto& o:base["render"].GetArray()){
            const std::string id=o["id"].GetString();if(id!="eye_l"&&id!="eye_r")continue;
            P c{0,0,0};double n=0;for(const auto& p:o["points"].GetArray()){const auto q=vec(p);for(int k=0;k<3;++k)c[std::size_t(k)]+=q[std::size_t(k)];n+=1;}
            c={c[0]/n,c[1]/n,c[2]/n};
            P cor=corneas[0].second;if(d2(corneas[1].second,c)<d2(cor,c))cor=corneas[1].second;
            P ax{cor[0]-c[0],cor[1]-c[1],cor[2]-c[2]};const double al=std::sqrt(d2(cor,c));require(al>1e-4,"ANVIL_SKIN_LANDMARK");
            for(auto& x:ax)x/=al;
            out.Key(id.c_str());out.StartArray();
            for(const auto& pj:o["points"].GetArray()){
                const auto q=vec(pj);P d{q[0]-c[0],q[1]-c[1],q[2]-c[2]};const double dl=std::sqrt(d2(q,c));
                const double ang=std::acos(std::clamp((d[0]*ax[0]+d[1]*ax[1]+d[2]*ax[2])/std::max(dl,1e-9),-1.,1.))*180/3.14159265358979323846;
                std::array<double,3> col=s.sclera;
                if(ang<s.irisDeg){++irisVerts;
                    const double t=(ang-s.pupilDeg)/(s.irisDeg-s.pupilDeg);   // 0 at pupil edge, 1 at limbus
                    const double fib=.85+.3*noise3(q,.0012);
                    for(int k=0;k<3;++k)col[std::size_t(k)]=s.iris[std::size_t(k)]*fib*(1-.55*std::pow(std::clamp(t,0.,1.),4));
                    if(ang<s.pupilDeg)col={.012,.010,.010};
                }else{const double vein=.08*fall((90-ang)/60)*noise3(q,.002);col[0]=col[0]*(1+vein*.5);col[1]*=1-vein;col[2]*=1-vein;}
                out.StartArray();for(auto x:col)out.Double(std::clamp(x,0.,1.));out.EndArray();
            }
            out.EndArray();
        }
        out.EndObject();
        out.Key("witness");out.StartObject();
        out.Key("headWidthM");out.Double(W);out.Key("irisVertices");out.Uint(irisVerts);out.Key("metresPerUv");out.Double(mPerUv);out.Key("freckledVertices");out.Uint(freckled);
        const auto pt=[&](const char* k,const P& p){out.Key(k);out.StartArray();for(auto x:p)out.Double(x);out.EndArray();};
        pt("noseTip",nose);pt("lips",lips);pt("cheekL",cheek[0]);pt("cheekR",cheek[1]);pt("eyeL",eyes[0]);pt("eyeR",eyes[1]);
        out.EndObject();
        out.EndObject();
    }
};
} // namespace solum::creator::anvil
