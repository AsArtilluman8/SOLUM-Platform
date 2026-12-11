#pragma once
#include "SolumAnvilCharacter.h"
#include <unordered_map>

namespace solum::creator::anvil {
// Modular outfit on the Anvil character base (docs/research/CHARACTER_AAA_PLAN.md).
//
// An outfit is a separate document (schema solum.anvil.outfit) of modules, one per slot. A module is data, not
// geometry: it names skeleton regions and the span along each region it covers, plus ease, cloth thickness and a
// material id. Geometry is rebuilt from the character's posed body every time, so the same module fits any body the
// character sliders produce (height, torso, figure, arms, head).
//
// Regions come from the donor's joint markers (MakeHuman HM08 joint-* helper groups), chained per region:
//   torso pelvis..spine-4..spine-1..neck | hips pelvis..upper-leg | neck neck..head | head head..head-2
//   shoulder clavicle..shoulder | upper_arm shoulder..elbow | forearm elbow..hand | hand hand..hand-2..finger-3-4
//   thigh upper-leg..knee | shin knee..ankle | foot ankle..foot-1..foot-2          (sided regions: both sides)
// Each body vertex joins the region whose chain is nearest relative to that region's own radius (3 passes), then a
// neighbour-majority smoothing removes speckles. `from`/`to` are fractions of the chain length (0 = first marker).
// An end at exactly 0 or 1 is open (continues into the neighbouring region). Any other value cuts the surface along the
// exact iso-line of the chain parameter (triangle clipping), so hems are clean lines, not mesh-edge zigzags.
//
// Kind "fitted" v1: offset shell of the covered body surface. Inner skin at `ease_m` along the body normal, outer
// skin at ease + thickness, rim quads along every cut. UVs per triangle corner in metres: u = angle around the
// region axis x region radius, v = distance along the chain (tileable fabric; region borders are panel seams).
// Not yet: free-hanging skirts and coat tails, collars, layering collision between modules, cloth simulation,
// skinning weights. Those are separate module kinds and steps, not silently approximated here.
struct OutfitModule {
    struct Cover { std::string region; double from=0,to=1; };
    std::string slot,kind,material;
    std::vector<Cover> cover;
    double ease=0,thickness=0;
    // fitted, optional: regions whose cross-sections are replaced by their convex envelope (boot last over the toes,
    // sleeves over the elbow hollow); each vertex moves out to the support of its own 1.2 cm cross-section slice
    std::vector<std::string> envelope;
    // kind "skirt": hangs from a ring at `top` (region chain, fraction). `hem` = [[angle deg, drop m],...] (0 = front,
    // 90 = character's left), interpolated periodically: cut-away coats are short in front and long at the back.
    // Widens by `flare` at the hem. `openings` = wedge gaps {centre deg, width at `from` deg, width at hem deg,
    // from = fraction of the drop where the gap opens (above it the panels meet in a seam)}; `lining` = inner face.
    struct Opening { double centre=0,widthTop=0,widthHem=0,from=0; };
    std::string topRegion,lining;
    double topT=0,flare=0;
    std::vector<std::array<double,2>> hem;
    std::vector<Opening> openings;
    // kind "strap" (belt, baldric): plane at `top` (region, t) tilted by `tilt` degrees; band width; optional buckle
    std::array<double,2> tilt{0,0};
    double width=0,buckleAngle=0,buckleSize=0;
    std::string buckleMaterial;
};

struct Outfit {
    std::uint64_t revision=1;
    std::vector<OutfitModule> modules;

    static const std::vector<std::string>& regions(){
        static const std::vector<std::string> r{"torso","hips","neck","head","shoulder","upper_arm","forearm",
                                                "hand","thigh","shin","foot"};
        return r;
    }
    static double number(const Json& v,double lo,double hi,const char* reason){
        require(v.IsNumber()&&std::isfinite(v.GetDouble())&&v.GetDouble()>=lo&&v.GetDouble()<=hi,reason);
        return v.GetDouble();
    }
    static Outfit decode(const Json& v){
        require(v.IsObject(),"OBJECT_REQUIRED");
        fields(v,{"schema","version","revision","modules"});
        require(string(v["schema"],1,64)=="solum.anvil.outfit"&&v["version"].IsUint()&&v["version"].GetUint()==1,
                "ANVIL_OUTFIT_VERSION");
        require(v["revision"].IsUint64(),"SCENE_REVISION_INVALID");
        require(v["modules"].IsArray()&&v["modules"].Size()>=1&&v["modules"].Size()<=16,"ANVIL_OUTFIT_MODULE_BUDGET");
        Outfit o;o.revision=v["revision"].GetUint64();
        std::set<std::string> slots;
        for(const auto& m:v["modules"].GetArray()){
            require(m.IsObject(),"OBJECT_REQUIRED");
            require(m.HasMember("kind"),"ANVIL_OUTFIT_MODULE_KIND");
            OutfitModule mod;
            mod.kind=string(m["kind"],1,24);
            require(mod.kind=="fitted"||mod.kind=="skirt"||mod.kind=="strap","ANVIL_OUTFIT_MODULE_KIND");
            if(mod.kind=="strap"){
                fields(m,{"slot","kind","plane","tilt_deg","width_m","ease_m","thickness_m","material","buckle"});
                mod.slot=string(m["slot"],1,24);mod.material=string(m["material"],1,64);
                require(slots.insert(mod.slot).second,"ANVIL_OUTFIT_SLOT_DUPLICATE");
                require(m["plane"].IsArray()&&m["plane"].Size()==2,"ANVIL_OUTFIT_STRAP_PLANE");
                mod.topRegion=string(m["plane"][0],1,16);mod.topT=number(m["plane"][1],0,1,"ANVIL_OUTFIT_STRAP_PLANE");
                require(mod.topRegion=="torso"||mod.topRegion=="hips","ANVIL_OUTFIT_STRAP_PLANE");
                require(m["tilt_deg"].IsArray()&&m["tilt_deg"].Size()==2,"ANVIL_OUTFIT_STRAP_TILT");
                for(unsigned i=0;i<2;++i)mod.tilt[i]=number(m["tilt_deg"][i],-80,80,"ANVIL_OUTFIT_STRAP_TILT");
                mod.width=number(m["width_m"],.005,.12,"ANVIL_OUTFIT_STRAP_WIDTH");
                mod.ease=number(m["ease_m"],0,.08,"ANVIL_OUTFIT_EASE_RANGE");
                mod.thickness=number(m["thickness_m"],.0005,.02,"ANVIL_OUTFIT_THICKNESS_RANGE");
                if(!m["buckle"].IsNull()){
                    require(m["buckle"].IsArray()&&m["buckle"].Size()==3,"ANVIL_OUTFIT_STRAP_BUCKLE");
                    mod.buckleAngle=number(m["buckle"][0],-180,180,"ANVIL_OUTFIT_STRAP_BUCKLE");
                    mod.buckleSize=number(m["buckle"][1],.01,.12,"ANVIL_OUTFIT_STRAP_BUCKLE");
                    mod.buckleMaterial=string(m["buckle"][2],1,64);
                }
                o.modules.push_back(std::move(mod));
                continue;
            }
            if(mod.kind=="skirt"){
                fields(m,{"slot","kind","top","hem","flare_m","openings","ease_m","thickness_m","material","lining"});
                mod.slot=string(m["slot"],1,24);mod.material=string(m["material"],1,64);mod.lining=string(m["lining"],1,64);
                require(slots.insert(mod.slot).second,"ANVIL_OUTFIT_SLOT_DUPLICATE");
                require(m["top"].IsArray()&&m["top"].Size()==2,"ANVIL_OUTFIT_SKIRT_TOP");
                mod.topRegion=string(m["top"][0],1,16);mod.topT=number(m["top"][1],0,1,"ANVIL_OUTFIT_SKIRT_TOP");
                require(mod.topRegion=="torso"||mod.topRegion=="hips","ANVIL_OUTFIT_SKIRT_TOP");
                require(m["hem"].IsArray()&&m["hem"].Size()>=1&&m["hem"].Size()<=24,"ANVIL_OUTFIT_SKIRT_HEM");
                for(const auto& h:m["hem"].GetArray()){
                    require(h.IsArray()&&h.Size()==2,"ANVIL_OUTFIT_SKIRT_HEM");
                    mod.hem.push_back({number(h[0],-180,180,"ANVIL_OUTFIT_SKIRT_HEM"),number(h[1],.05,1.5,"ANVIL_OUTFIT_SKIRT_HEM")});
                }
                std::sort(mod.hem.begin(),mod.hem.end());
                for(std::size_t i=1;i<mod.hem.size();++i)require(mod.hem[i][0]>mod.hem[i-1][0],"ANVIL_OUTFIT_SKIRT_HEM");
                mod.flare=number(m["flare_m"],0,.5,"ANVIL_OUTFIT_SKIRT_FLARE");
                mod.ease=number(m["ease_m"],0,.08,"ANVIL_OUTFIT_EASE_RANGE");
                mod.thickness=number(m["thickness_m"],.0005,.02,"ANVIL_OUTFIT_THICKNESS_RANGE");
                require(m["openings"].IsArray()&&m["openings"].Size()<=6,"ANVIL_OUTFIT_SKIRT_OPENING");
                for(const auto& g:m["openings"].GetArray()){
                    require(g.IsArray()&&g.Size()==4,"ANVIL_OUTFIT_SKIRT_OPENING");
                    mod.openings.push_back({number(g[0],-180,180,"ANVIL_OUTFIT_SKIRT_OPENING"),
                        number(g[1],0,120,"ANVIL_OUTFIT_SKIRT_OPENING"),number(g[2],0,120,"ANVIL_OUTFIT_SKIRT_OPENING"),
                        number(g[3],0,.95,"ANVIL_OUTFIT_SKIRT_OPENING")});
                }
                o.modules.push_back(std::move(mod));
                continue;
            }
            if(m.HasMember("envelope")){
                fields(m,{"slot","kind","cover","ease_m","thickness_m","material","envelope"});
                require(m["envelope"].IsArray()&&m["envelope"].Size()>=1&&m["envelope"].Size()<=11,"ANVIL_OUTFIT_ENVELOPE");
                for(const auto& e:m["envelope"].GetArray()){
                    mod.envelope.push_back(string(e,1,16));
                    require(std::find(regions().begin(),regions().end(),mod.envelope.back())!=regions().end(),"ANVIL_OUTFIT_REGION");
                }
            }else fields(m,{"slot","kind","cover","ease_m","thickness_m","material"});
            mod.slot=string(m["slot"],1,24);mod.material=string(m["material"],1,64);
            require(slots.insert(mod.slot).second,"ANVIL_OUTFIT_SLOT_DUPLICATE");
            mod.ease=number(m["ease_m"],0,.05,"ANVIL_OUTFIT_EASE_RANGE");
            mod.thickness=number(m["thickness_m"],.0005,.02,"ANVIL_OUTFIT_THICKNESS_RANGE");
            require(m["cover"].IsArray()&&m["cover"].Size()>=1&&m["cover"].Size()<=11,"ANVIL_OUTFIT_COVER_BUDGET");
            std::set<std::string> seen;
            for(const auto& c:m["cover"].GetArray()){
                require(c.IsArray()&&c.Size()==3,"ANVIL_OUTFIT_COVER_FORMAT");
                OutfitModule::Cover cov{string(c[0],1,16),number(c[1],0,1,"ANVIL_OUTFIT_COVER_RANGE"),
                                        number(c[2],0,1,"ANVIL_OUTFIT_COVER_RANGE")};
                require(std::find(regions().begin(),regions().end(),cov.region)!=regions().end(),"ANVIL_OUTFIT_REGION");
                require(cov.from<cov.to&&seen.insert(cov.region).second,"ANVIL_OUTFIT_COVER_RANGE");
                mod.cover.push_back(cov);
            }
            o.modules.push_back(std::move(mod));
        }
        return o;
    }
};

struct OutfitBuilder {
    using P=HumanBase::Position;
    struct Chain { std::string region; std::vector<P> joints; double length=0,radius=1; };
    std::vector<Chain> chains;
    std::vector<P> pos,normal;
    std::vector<int> chainOf;           // per donor vertex, -1 = not on the body surface
    std::vector<double> along;          // metres from the chain start
    std::vector<std::array<unsigned,3>> tris;

    static P add(const P& a,const P& b){return HumanBase::add(a,b);}
    static P sub(const P& a,const P& b){return HumanBase::sub(a,b);}
    static P mul(const P& a,double k){return HumanBase::scale(a,k);}
    static double dot(const P& a,const P& b){return HumanBase::dot(a,b);}
    static P cross(const P& a,const P& b){return{a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]};}
    static double len(const P& a){return std::sqrt(dot(a,a));}
    static P unit(const P& a){const auto l=len(a);return l>1e-12?mul(a,1/l):P{0,1,0};}

    // distance from p to chain k, and the arclength (metres) of the closest point. `overshoot` = how far p projects
    // before the chain start or past its end (0 inside); classification adds it so a short chain (e.g. the neck)
    // is not lost to the clamped end point of a neighbouring chain.
    void project(int k,const P& p,double& dist,double& s,double* overshoot=nullptr)const{
        const auto& c=chains[std::size_t(k)];dist=1e30;s=0;double base=0;
        const auto n=c.joints.size();
        for(std::size_t i=0;i+1<n;++i){
            const auto ab=sub(c.joints[i+1],c.joints[i]);const auto l2=std::max(1e-12,dot(ab,ab));
            const auto raw=dot(sub(p,c.joints[i]),ab)/l2,t=std::clamp(raw,0.,1.);
            const auto d=len(sub(p,add(c.joints[i],mul(ab,t))));
            if(d<dist){
                dist=d;s=base+t*std::sqrt(l2);
                if(overshoot)*overshoot=(i==0&&raw<0?-raw:i+2==n&&raw>1?raw-1:0.)*std::sqrt(l2);
            }
            base+=std::sqrt(l2);
        }
    }

    void addChain(const std::string& region,std::vector<P> joints){
        Chain c{region,std::move(joints),0,1};
        for(std::size_t i=0;i+1<c.joints.size();++i)c.length+=len(sub(c.joints[i+1],c.joints[i]));
        require(c.length>1e-4,"ANVIL_OUTFIT_CHAIN_DEGENERATE");
        chains.push_back(std::move(c));
    }

    // Any character base: guide surface + named joints + region chains (schema solum.anvil.base v1, e.g. the
    // adventurer_v30 base made by tools/creator_core/make_adventurer_base.py)
    static OutfitBuilder fromBase(const Json& b){
        require(b.IsObject()&&b.HasMember("schema")&&string(b["schema"],1,64)=="solum.anvil.base"&&
                b.HasMember("version")&&b["version"].IsUint()&&b["version"].GetUint()==1,"ANVIL_BASE_VERSION");
        const auto vec=[](const Json& v){
            require(v.IsArray()&&v.Size()==3,"ANVIL_BASE_POINT");P p;
            for(unsigned i=0;i<3;++i){require(v[i].IsNumber()&&std::isfinite(v[i].GetDouble())&&std::abs(v[i].GetDouble())<10,
                "ANVIL_BASE_POINT");p[i]=v[i].GetDouble();}
            return p;
        };
        OutfitBuilder o;
        const auto& g=b["guide"];
        require(g.IsObject()&&g["points"].IsArray()&&g["triangles"].IsArray()&&g["points"].Size()>=4&&
                g["points"].Size()<=200000&&g["triangles"].Size()<=400000,"ANVIL_BASE_GUIDE_BUDGET");
        for(const auto& v:g["points"].GetArray())o.pos.push_back(vec(v));
        for(const auto& t:g["triangles"].GetArray()){
            require(t.IsArray()&&t.Size()==3,"ANVIL_BASE_TRIANGLE");std::array<unsigned,3> tri;
            for(unsigned i=0;i<3;++i){require(t[i].IsUint()&&t[i].GetUint()<o.pos.size(),"ANVIL_BASE_TRIANGLE");tri[i]=t[i].GetUint();}
            o.tris.push_back(tri);
        }
        std::map<std::string,P> joints;
        require(b["joints"].IsObject(),"ANVIL_BASE_JOINTS");
        for(auto it=b["joints"].MemberBegin();it!=b["joints"].MemberEnd();++it)joints[string(it->name,1,32)]=vec(it->value);
        require(b["chains"].IsObject(),"ANVIL_BASE_CHAINS");
        for(const auto& region:Outfit::regions()){
            require(b["chains"].HasMember(region.c_str()),"ANVIL_BASE_REGION_MISSING");
            for(const auto& c:b["chains"][region.c_str()].GetArray()){
                require(c.IsArray()&&c.Size()>=2&&c.Size()<=8,"ANVIL_BASE_CHAIN");
                std::vector<P> js;
                for(const auto& n:c.GetArray()){
                    const auto it=joints.find(string(n,1,32));require(it!=joints.end(),"ANVIL_OUTFIT_MARKER_MISSING");js.push_back(it->second);
                }
                o.addChain(region,std::move(js));
            }
        }
        o.prepare();
        return o;
    }

    OutfitBuilder()=default;
    OutfitBuilder(const HumanBase& body,const Character& model){
        std::map<std::string,P> unused;
        body.pose(model,pos,unused);
        const auto centre=[&](const std::string& name){
            const auto it=body.markers.find(name);
            require(it!=body.markers.end()&&!it->second.empty(),"ANVIL_OUTFIT_MARKER_MISSING");
            P c{0,0,0};for(auto i:it->second)c=add(c,pos[i]);return mul(c,1./double(it->second.size()));
        };
        const auto chain=[&](const std::string& region,std::vector<std::string> names){
            std::vector<P> js;for(const auto& n:names)js.push_back(centre(n));
            addChain(region,std::move(js));
        };
        chain("torso",{"pelvis","spine-4","spine-3","spine-2","spine-1","neck"});
        chain("neck",{"neck","head"});chain("head",{"head","head-2"});
        for(const std::string s:{"l-","r-"}){
            chain("hips",{"pelvis",s+"upper-leg"});
            chain("shoulder",{s+"clavicle",s+"shoulder"});
            chain("upper_arm",{s+"shoulder",s+"elbow"});
            chain("forearm",{s+"elbow",s+"hand"});
            chain("hand",{s+"hand",s+"hand-2",s+"finger-3-4"});
            chain("thigh",{s+"upper-leg",s+"knee"});
            chain("shin",{s+"knee",s+"ankle"});
            chain("foot",{s+"ankle",s+"foot-1",s+"foot-2"});
        }
        // body triangles (same fan split as HumanBase::geometry)
        for(const auto& q:body.surface[0]){
            const auto tri=[&](unsigned a,unsigned b,unsigned c){
                if(q[a]==q[b]||q[b]==q[c]||q[a]==q[c])return;
                tris.push_back({q[a],q[b],q[c]});
            };
            tri(0,1,2);tri(0,2,3);
        }
        prepare();
    }

    // normals, region classification and chain parameters for pos/tris/chains
    void prepare(){
        std::vector<bool> used(pos.size());
        normal.assign(pos.size(),P{0,0,0});
        for(const auto& t:tris){
            const auto n=cross(sub(pos[t[1]],pos[t[0]]),sub(pos[t[2]],pos[t[0]]));
            for(auto i:t){normal[i]=add(normal[i],n);used[i]=true;}
        }
        for(auto& n:normal)n=unit(n);
        // region classification: nearest chain relative to the chain's radius
        chainOf.assign(pos.size(),-1);along.assign(pos.size(),0);
        for(int pass=0;pass<3;++pass){
            std::vector<std::vector<double>> dists(chains.size());
            for(std::size_t i=0;i<pos.size();++i){
                if(!used[i])continue;
                double best=1e30;
                for(int k=0;k<int(chains.size());++k){
                    double d,s,over=0;project(k,pos[i],d,s,&over);
                    const auto score=(d+over)/chains[std::size_t(k)].radius;
                    if(score<best){best=score;chainOf[i]=k;}
                }
                double d,s;project(chainOf[i],pos[i],d,s);dists[std::size_t(chainOf[i])].push_back(d);
            }
            for(std::size_t k=0;k<chains.size();++k){
                auto& v=dists[k];
                if(v.empty())continue;
                std::nth_element(v.begin(),v.begin()+long(v.size()/2),v.end());
                chains[k].radius=std::max(.005,v[v.size()/2]);
            }
        }
        std::vector<std::vector<unsigned>> nb(pos.size());
        for(const auto& t:tris)for(int e=0;e<3;++e){nb[t[std::size_t(e)]].push_back(t[std::size_t((e+1)%3)]);}
        for(int pass=0;pass<4;++pass){
            auto next=chainOf;
            for(std::size_t i=0;i<pos.size();++i){
                if(chainOf[i]<0||nb[i].empty())continue;
                std::map<int,int> votes;for(auto j:nb[i])++votes[chainOf[j]];
                int best=chainOf[i],count=0;
                for(const auto& v:votes)if(v.second>count){best=v.first;count=v.second;}
                if(count*2>int(nb[i].size()))next[i]=best;
            }
            chainOf=std::move(next);
        }
        for(std::size_t i=0;i<pos.size();++i)if(chainOf[i]>=0){double d;project(chainOf[i],pos[i],d,along[i]);}
    }

    // corner UV of point p in chain k's cylindrical frame
    P chart(int k,const P& p)const{
        double d,s;project(k,p,d,s);
        const auto& c=chains[std::size_t(k)];
        // the segment that contains s
        std::size_t seg=0;double base=0;
        for(;seg+2<c.joints.size();++seg){
            const auto l=len(sub(c.joints[seg+1],c.joints[seg]));
            if(s<=base+l)break;
            base+=l;
        }
        const auto axis=unit(sub(c.joints[seg+1],c.joints[seg]));
        const P ref=std::abs(axis[2])>.9?P{0,1,0}:P{0,0,1};
        const auto e1=unit(sub(ref,mul(axis,dot(ref,axis)))),e2=cross(axis,e1);
        const auto q=sub(p,c.joints[seg]);
        // v = unclamped distance along the segment axis: points past the chain ends (caps such as the hip or the
        // heel) keep distinct coordinates instead of collapsing onto the end joint
        return{std::atan2(dot(q,e2),dot(q,e1)),base+dot(q,axis),0};
    }

    void module(JsonWriter& out,const OutfitModule& m,unsigned& face)const{
        std::vector<double> value(pos.size(),-1);
        for(std::size_t i=0;i<pos.size();++i){
            if(chainOf[i]<0)continue;
            const auto& c=chains[std::size_t(chainOf[i])];
            double v=-.03;
            for(const auto& cov:m.cover){
                if(cov.region!=c.region)continue;
                const auto lo=cov.from<=0?.03:along[i]-cov.from*c.length;
                const auto hi=cov.to>=1?.03:cov.to*c.length-along[i];
                v=std::max(v,std::min(.03,std::min(lo,hi)));
            }
            value[i]=v;
        }
        // optional convex cross-section envelope
        std::vector<P> ep=pos,en=normal;unsigned enveloped=0;
        if(!m.envelope.empty()){
            struct S { std::size_t i; double s; P q; };   // vertex, arclength, perpendicular offset from the axis
            std::map<int,std::vector<S>> byChain;
            for(std::size_t i=0;i<pos.size();++i){
                if(chainOf[i]<0||value[i]<-.029)continue;
                const auto& c=chains[std::size_t(chainOf[i])];
                if(std::find(m.envelope.begin(),m.envelope.end(),c.region)==m.envelope.end())continue;
                // nearest segment, perpendicular offset
                double best=1e30;P q{0,0,0};
                for(std::size_t g=0;g+1<c.joints.size();++g){
                    const auto ab=sub(c.joints[g+1],c.joints[g]);const auto l2=std::max(1e-12,dot(ab,ab));
                    const auto t=std::clamp(dot(sub(pos[i],c.joints[g]),ab)/l2,0.,1.);
                    const auto foot=add(c.joints[g],mul(ab,t));const auto d=len(sub(pos[i],foot));
                    if(d<best){best=d;const auto ax=unit(ab);const auto r=sub(pos[i],c.joints[g]);q=sub(r,mul(ax,dot(r,ax)));}
                }
                byChain[chainOf[i]].push_back({i,along[i],q});
            }
            for(const auto& kv:byChain){
                const auto& v=kv.second;
                for(const auto& a:v){
                    const auto u=len(a.q)>1e-9?unit(a.q):P{0,0,1};double r=len(a.q);
                    for(const auto& b:v)if(std::abs(b.s-a.s)<.012)r=std::max(r,dot(b.q,u));
                    ep[a.i]=add(pos[a.i],mul(u,r-len(a.q)));++enveloped;
                }
            }
            en.assign(pos.size(),P{0,0,0});
            for(const auto& t:tris){const auto n=cross(sub(ep[t[1]],ep[t[0]]),sub(ep[t[2]],ep[t[0]]));for(auto i:t)en[i]=add(en[i],n);}
            for(std::size_t i=0;i<pos.size();++i)en[i]=dot(en[i],en[i])>1e-20?unit(en[i]):normal[i];
        }
        // clip every body triangle at value >= 0; cut vertices are shared per edge
        struct V { P p,n; int chain; };
        std::vector<V> verts;std::unordered_map<unsigned,unsigned> kept;
        std::unordered_map<std::uint64_t,unsigned> cuts;
        const auto keep=[&](unsigned i){
            auto it=kept.find(i);if(it!=kept.end())return it->second;
            verts.push_back({ep[i],en[i],chainOf[i]});return kept[i]=unsigned(verts.size()-1);
        };
        const auto cut=[&](unsigned a,unsigned b){
            const auto key=(std::uint64_t(std::min(a,b))<<32)|std::max(a,b);
            auto it=cuts.find(key);if(it!=cuts.end())return it->second;
            const auto t=value[a]/(value[a]-value[b]);
            verts.push_back({add(ep[a],mul(sub(ep[b],ep[a]),t)),unit(add(en[a],mul(sub(en[b],en[a]),t))),
                             value[a]>=0?chainOf[a]:chainOf[b]});
            return cuts[key]=unsigned(verts.size()-1);
        };
        std::vector<std::array<unsigned,3>> out3;std::vector<int> triChain;unsigned slivers=0;
        for(const auto& t:tris){
            int in=0;for(auto i:t)if(value[i]>=0)++in;
            if(in==0)continue;
            std::vector<unsigned> poly;int owner=-1;
            for(int e=0;e<3;++e){
                const auto a=t[std::size_t(e)],b=t[std::size_t((e+1)%3)];
                if(value[a]>=0){poly.push_back(keep(a));if(owner<0)owner=chainOf[a];}
                if((value[a]>=0)!=(value[b]>=0))poly.push_back(cut(a,b));
            }
            for(std::size_t i=1;i+1<poly.size();++i){
                if(poly[0]==poly[i]||poly[i]==poly[i+1]||poly[0]==poly[i+1])continue;
                // a cut that passes within float noise of a vertex leaves a zero-area sliver: drop it (counted)
                if(len(cross(sub(verts[poly[i]].p,verts[poly[0]].p),sub(verts[poly[i+1]].p,verts[poly[0]].p)))<=1e-9){
                    ++slivers;continue;}
                out3.push_back({poly[0],poly[i],poly[i+1]});triChain.push_back(owner);
            }
        }
        require(!out3.empty(),"ANVIL_OUTFIT_MODULE_EMPTY");
        require(out3.size()<=60000,"ANVIL_OUTFIT_TRIANGLE_BUDGET");
        // boundary = directed edges without their reverse
        std::set<std::pair<unsigned,unsigned>> directed;
        for(const auto& t:out3)for(int e=0;e<3;++e)directed.insert({t[std::size_t(e)],t[std::size_t((e+1)%3)]});
        const auto N=unsigned(verts.size());
        const auto outer=[&](const V& v){return add(v.p,mul(v.n,m.ease+m.thickness));};
        const auto inner=[&](const V& v){return add(v.p,mul(v.n,m.ease));};
        out.StartObject();
        out.Key("id");writeString(out,"module:"+m.slot);
        out.Key("slot");writeString(out,m.slot);out.Key("kind");writeString(out,m.kind);
        out.Key("material");writeString(out,m.material);
        out.Key("points");out.StartArray();
        for(const auto& v:verts){out.StartArray();for(auto x:outer(v))out.Double(x);out.EndArray();}
        for(const auto& v:verts){out.StartArray();for(auto x:inner(v))out.Double(x);out.EndArray();}
        out.EndArray();
        std::vector<std::array<double,2>> uv;
        unsigned rims=0;
        out.Key("triangles");out.StartArray();
        const auto emit=[&](unsigned a,unsigned b,unsigned c){
            out.StartArray();out.Uint(a);out.Uint(b);out.Uint(c);out.Uint(face);out.EndArray();
        };
        for(std::size_t i=0;i<out3.size();++i){
            const auto& t=out3[i];
            std::array<P,3> c;
            for(int j=0;j<3;++j)c[std::size_t(j)]=chart(triChain[i],verts[t[std::size_t(j)]].p);
            for(int j=1;j<3;++j){   // unwrap the angle around the first corner
                while(c[std::size_t(j)][0]-c[0][0]>kPiOutfit)c[std::size_t(j)][0]-=2*kPiOutfit;
                while(c[std::size_t(j)][0]-c[0][0]<-kPiOutfit)c[std::size_t(j)][0]+=2*kPiOutfit;
            }
            const auto r=chains[std::size_t(triChain[i])].radius;
            emit(t[0],t[1],t[2]);
            for(int j=0;j<3;++j)uv.push_back({c[std::size_t(j)][0]*r,c[std::size_t(j)][1]});
            emit(t[2]+N,t[1]+N,t[0]+N);
            for(int j=2;j>=0;--j)uv.push_back({c[std::size_t(j)][0]*r,c[std::size_t(j)][1]});
            ++face;
        }
        for(std::size_t i=0;i<out3.size();++i){
            const auto& t=out3[i];
            for(int e=0;e<3;++e){
                const auto a=t[std::size_t(e)],b=t[std::size_t((e+1)%3)],c=t[std::size_t((e+2)%3)];
                if(directed.count({b,a}))continue;
                // rim quad a,b (outer) - b,a (inner); orient it away from the triangle's interior
                const auto A=outer(verts[a]),B=outer(verts[b]),Ai=inner(verts[a]);
                const auto away=sub(mul(add(verts[a].p,verts[b].p),.5),verts[c].p);
                const bool flip=dot(cross(sub(Ai,A),sub(B,A)),away)<0;
                const auto l=len(sub(verts[b].p,verts[a].p)),h=m.thickness;
                if(!flip){emit(a,a+N,b);emit(b,a+N,b+N);
                    uv.push_back({0,0});uv.push_back({0,h});uv.push_back({l,0});
                    uv.push_back({l,0});uv.push_back({0,h});uv.push_back({l,h});}
                else{emit(a,b,a+N);emit(b,b+N,a+N);
                    uv.push_back({0,0});uv.push_back({l,0});uv.push_back({0,h});
                    uv.push_back({l,0});uv.push_back({l,h});uv.push_back({0,h});}
                ++face;++rims;
            }
        }
        out.EndArray();
        out.Key("uv0Basis");out.String("OUTFIT_REGION_CYLINDER_METRES_V1");
        out.Key("uv0Corners");out.StartArray();
        for(const auto& c:uv){out.StartArray();out.Double(c[0]);out.Double(c[1]);out.EndArray();}
        out.EndArray();
        out.Key("witness");out.StartObject();
        out.Key("surfaceTriangles");out.Uint(unsigned(out3.size()));
        out.Key("rimEdges");out.Uint(rims);
        out.Key("droppedSlivers");out.Uint(slivers);
        out.Key("envelopedVertices");out.Uint(enveloped);
        out.Key("easeM");out.Double(m.ease);out.Key("thicknessM");out.Double(m.thickness);
        out.EndObject();
        out.EndObject();
    }
    static constexpr double kPiOutfit=3.14159265358979323846;

    // Kind "skirt": hanging panels between the openings. Per grid vertex (angle theta, drop fraction f of the hem
    // length at theta) the radius is the support function (convex extent) in direction theta of the trunk and legs
    // (torso, hips, thigh, shin, foot vertices; arms and head excluded) in a +-1.5 cm height band, kept as a running
    // maximum downwards (cloth falls past a bulge, it does not tuck back in), smoothed, plus ease and a linear flare.
    // Each panel has its own columns, so opening and vent edges are exact lines. Outer face (material) + rims, lining
    // object (inner face, lining material). Static drape: folds and motion belong to the cloth step, not faked here.
    void skirt(JsonWriter& out,const OutfitModule& m,unsigned& face)const{
        const double PI=kPiOutfit,D=PI/180;
        const Chain* top=nullptr;for(const auto& c:chains)if(c.region==m.topRegion){top=&c;break;}
        require(top!=nullptr,"ANVIL_OUTFIT_SKIRT_TOP");
        P c0=top->joints[0];{double want=m.topT*top->length,acc=0;
            for(std::size_t i=0;i+1<top->joints.size();++i){
                const auto l=len(sub(top->joints[i+1],top->joints[i]));
                if(acc+l>=want){c0=add(top->joints[i],mul(sub(top->joints[i+1],top->joints[i]),(want-acc)/std::max(l,1e-9)));break;}
                acc+=l;c0=top->joints[i+1];
            }}
        const auto hemAt=[&](double th){   // th radians; periodic linear interpolation of the hem profile (degrees)
            const auto& h=m.hem;if(h.size()==1)return h[0][1];
            double a=th/D;while(a<h[0][0])a+=360;while(a>=h[0][0]+360)a-=360;
            for(std::size_t i=0;i<h.size();++i){
                const auto& p=h[i];const auto q=i+1<h.size()?h[i+1]:std::array<double,2>{h[0][0]+360,h[0][1]};
                if(a>=p[0]&&a<=q[0])return p[1]+(q[1]-p[1])*(a-p[0])/std::max(1e-9,q[0]-p[0]);
            }
            return h.back()[1];};
        double floor=1e30;for(const auto& p:pos)floor=std::min(floor,p[1]);
        double longest=0;for(int a=0;a<360;++a)longest=std::max(longest,hemAt(a*D));
        require(c0[1]-longest>floor+.01,"ANVIL_OUTFIT_SKIRT_BELOW_FLOOR");
        auto openings=m.openings;if(openings.empty())openings.push_back({180,0,0,0});   // closed skirt: back seam
        std::sort(openings.begin(),openings.end(),[](const auto& a,const auto& b){return a.centre<b.centre;});
        const auto half=[&](const OutfitModule::Opening& o,double f){
            if(f<o.from)return 0.;return D*.5*(o.widthTop+(o.widthHem-o.widthTop)*(f-o.from)/std::max(1e-9,1-o.from));};
        std::vector<double> frac;{
            double drop=0;for(int a=0;a<360;++a)drop=std::max(drop,hemAt(a*D));
            const int rows=std::max(2,int(std::ceil(drop/.015)));
            for(int i=0;i<=rows;++i)frac.push_back(double(i)/rows);
            for(const auto& g:openings)if(g.from>0)frac.push_back(g.from);
            std::sort(frac.begin(),frac.end());
            frac.erase(std::unique(frac.begin(),frac.end(),[](double a,double b){return b-a<1e-6;}),frac.end());}
        const auto Rn=frac.size();
        // trunk vertices sorted by height for band queries
        std::vector<std::array<double,3>> trunk;
        for(std::size_t i=0;i<pos.size();++i)if(chainOf[i]>=0){
            const auto& r=chains[std::size_t(chainOf[i])].region;
            if(r=="torso"||r=="hips"||r=="thigh"||r=="shin"||r=="foot")trunk.push_back({pos[i][1],pos[i][0]-c0[0],pos[i][2]-c0[2]});}
        std::sort(trunk.begin(),trunk.end());
        const auto support=[&](double th,double y,bool& any){
            double r=0;any=false;
            auto it=std::lower_bound(trunk.begin(),trunk.end(),std::array<double,3>{y-.015,-1e30,-1e30});
            for(;it!=trunk.end()&&(*it)[0]<=y+.015;++it){any=true;r=std::max(r,(*it)[1]*std::sin(th)+(*it)[2]*std::cos(th));}
            return r;};
        struct Panel { std::size_t a,b; unsigned cols,offset; };
        std::vector<Panel> panels;unsigned N=0;
        for(std::size_t k=0;k<openings.size();++k){
            const auto b=(k+1)%openings.size();
            const auto span=(openings[b].centre+(b<=k?360:0)-openings[k].centre)*D;
            const unsigned cols=std::max(4u,unsigned(std::ceil(span/(2*PI)*120)));
            panels.push_back({k,b,cols,N});N+=unsigned(Rn*(cols+1));
        }
        std::vector<double> theta(N),y(N),rad(N);unsigned emptyCells=0;
        const auto at=[&](const Panel& p,std::size_t i,unsigned j){return p.offset+unsigned(i*(p.cols+1)+j);};
        for(const auto& p:panels){
            const auto& A=openings[p.a];const auto& B=openings[p.b];
            for(std::size_t i=0;i<Rn;++i){
                const auto a0=A.centre*D+half(A,frac[i]),a1=B.centre*D+(p.b<=p.a?2*PI:0)-half(B,frac[i]);
                require(a1-a0>2*D,"ANVIL_OUTFIT_SKIRT_OPENINGS_OVERLAP");
                for(unsigned j=0;j<=p.cols;++j){
                    const auto v=at(p,i,j);theta[v]=a0+(a1-a0)*j/p.cols;y[v]=c0[1]-frac[i]*hemAt(theta[v]);
                    bool any;rad[v]=support(theta[v],y[v],any);
                    if(!any){require(i>0,"ANVIL_OUTFIT_SKIRT_TOP_EMPTY");++emptyCells;}
                    if(i>0)rad[v]=std::max(rad[v],rad[at(p,i-1,j)]);
                }
            }
            for(int pass=0;pass<3;++pass)for(std::size_t i=0;i<Rn;++i){   // envelope smoothing across the panel
                std::vector<double> r(p.cols+1);for(unsigned j=0;j<=p.cols;++j)r[j]=rad[at(p,i,j)];
                for(unsigned j=1;j<p.cols;++j)rad[at(p,i,j)]=std::max(r[j],(r[j-1]+2*r[j]+r[j+1])/4);}
            for(int pass=0;pass<4;++pass)for(unsigned j=0;j<=p.cols;++j){  // down the panel, then monotone again
                std::vector<double> r(Rn);for(std::size_t i=0;i<Rn;++i)r[i]=rad[at(p,i,j)];
                for(std::size_t i=1;i+1<Rn;++i)rad[at(p,i,j)]=(r[i-1]+2*r[i]+r[i+1])/4;
                for(std::size_t i=1;i<Rn;++i)rad[at(p,i,j)]=std::max(rad[at(p,i,j)],rad[at(p,i-1,j)]);}
        }
        std::vector<double> fOf(N);for(const auto& p:panels)for(std::size_t i=0;i<Rn;++i)for(unsigned j=0;j<=p.cols;++j)fOf[at(p,i,j)]=frac[i];
        const auto place=[&](unsigned v,double extra){
            const auto r=rad[v]+m.ease+m.flare*fOf[v]+extra;
            return P{c0[0]+r*std::sin(theta[v]),y[v],c0[2]+r*std::cos(theta[v])};};
        double ravg=0;for(int a=0;a<360;++a){bool any;ravg+=support(a*D,c0[1]-hemAt(a*D),any);}ravg=ravg/360+m.ease+m.flare;
        std::vector<std::array<unsigned,3>> tri;
        for(const auto& p:panels)for(std::size_t i=0;i+1<Rn;++i)for(unsigned j=0;j<p.cols;++j){
            tri.push_back({at(p,i,j),at(p,i+1,j),at(p,i+1,j+1)});tri.push_back({at(p,i,j),at(p,i+1,j+1),at(p,i,j+1)});}
        {const auto& t=tri[0];const auto a=place(t[0],0),b=place(t[1],0),c=place(t[2],0);   // orientation: outward
         const auto n=cross(sub(b,a),sub(c,a));const P mid{(a[0]+b[0]+c[0])/3-c0[0],0,(a[2]+b[2]+c[2])/3-c0[2]};
         if(dot(n,mid)<0)for(auto& q:tri)std::swap(q[1],q[2]);}
        const auto uvOf=[&](unsigned v){return std::array<double,2>{theta[v]*ravg,c0[1]-y[v]};};
        std::set<std::pair<unsigned,unsigned>> directed;
        for(const auto& t:tri)for(int e=0;e<3;++e)directed.insert({t[std::size_t(e)],t[std::size_t((e+1)%3)]});
        const auto emit=[&](unsigned a,unsigned b,unsigned c){out.StartArray();out.Uint(a);out.Uint(b);out.Uint(c);out.Uint(face);out.EndArray();};
        const auto uvs=[&](const std::vector<std::array<double,2>>& uv){
            out.Key("uv0Basis");out.String("OUTFIT_SKIRT_ARC_METRES_V1");
            out.Key("uv0Corners");out.StartArray();for(const auto& c:uv){out.StartArray();out.Double(c[0]);out.Double(c[1]);out.EndArray();}out.EndArray();};
        unsigned rims=0;std::vector<std::array<double,2>> uv;
        out.StartObject();out.Key("id");writeString(out,"module:"+m.slot);
        out.Key("slot");writeString(out,m.slot);out.Key("kind");writeString(out,m.kind);
        out.Key("material");writeString(out,m.material);
        out.Key("points");out.StartArray();
        for(unsigned v=0;v<N;++v){out.StartArray();for(auto x:place(v,m.thickness))out.Double(x);out.EndArray();}
        for(unsigned v=0;v<N;++v){out.StartArray();for(auto x:place(v,0))out.Double(x);out.EndArray();}
        out.EndArray();
        out.Key("triangles");out.StartArray();
        for(const auto& t:tri){emit(t[0],t[1],t[2]);++face;for(auto v:t)uv.push_back(uvOf(v));}
        for(const auto& t:tri)for(int e=0;e<3;++e){
            const auto a=t[std::size_t(e)],b=t[std::size_t((e+1)%3)];
            if(directed.count({b,a}))continue;
            emit(a,b+N,b);emit(a,a+N,b+N);   // rim faces outward across the boundary (see fitted rims)
            const auto l=len(sub(place(b,0),place(a,0))),h=m.thickness;
            uv.push_back({0,0});uv.push_back({l,h});uv.push_back({l,0});
            uv.push_back({0,0});uv.push_back({0,h});uv.push_back({l,h});
            ++face;++rims;}
        out.EndArray();uvs(uv);
        out.Key("witness");out.StartObject();
        out.Key("rows");out.Uint(unsigned(Rn));out.Key("panels");out.Uint(unsigned(panels.size()));
        out.Key("surfaceTriangles");out.Uint(unsigned(tri.size()));out.Key("rimEdges");out.Uint(rims);
        out.Key("cellsBelowBody");out.Uint(emptyCells);
        out.Key("topCentre");out.StartArray();for(auto x:c0)out.Double(x);out.EndArray();
        out.Key("easeM");out.Double(m.ease);out.Key("thicknessM");out.Double(m.thickness);out.Key("flareM");out.Double(m.flare);
        out.EndObject();out.EndObject();
        uv.clear();
        out.StartObject();out.Key("id");writeString(out,"module:"+m.slot+":lining");
        out.Key("slot");writeString(out,m.slot);out.Key("kind");writeString(out,"skirt_lining");
        out.Key("material");writeString(out,m.lining);
        out.Key("points");out.StartArray();
        for(unsigned v=0;v<N;++v){out.StartArray();for(auto x:place(v,0))out.Double(x);out.EndArray();}
        out.EndArray();
        out.Key("triangles");out.StartArray();
        for(const auto& t:tri){emit(t[2],t[1],t[0]);++face;for(int c=2;c>=0;--c)uv.push_back(uvOf(t[std::size_t(c)]));}
        out.EndArray();uvs(uv);
        out.Key("witness");out.StartObject();out.Key("surfaceTriangles");out.Uint(unsigned(tri.size()));out.EndObject();
        out.EndObject();
    }

    // Kind "strap": a leather band where a plane cuts the trunk (belt: level plane; baldric: tilted plane). The plane
    // passes through the point at fraction `t` of the region chain; its normal is +y rotated by tilt[0] degrees about
    // the front axis (z) then tilt[1] about the side axis (x). In the plane, the band follows the support function
    // (convex extent) of the trunk vertices within 1.2 cm of the plane (torso, hips, shoulder, neck regions), smoothed,
    // plus `ease` (clearance over the layers below) - straps bridge hollows the way real straps do. Width along the
    // plane normal, thickness outward. Optional buckle: a square frame of four bars at an angle on the band.
    void strap(JsonWriter& out,const OutfitModule& m,unsigned& face)const{
        const double PI=kPiOutfit,D=PI/180;
        const Chain* ch=nullptr;for(const auto& c:chains)if(c.region==m.topRegion){ch=&c;break;}
        require(ch!=nullptr,"ANVIL_OUTFIT_STRAP_PLANE");
        P c0=ch->joints[0];{double want=m.topT*ch->length,acc=0;
            for(std::size_t i=0;i+1<ch->joints.size();++i){
                const auto l=len(sub(ch->joints[i+1],ch->joints[i]));
                if(acc+l>=want){c0=add(ch->joints[i],mul(sub(ch->joints[i+1],ch->joints[i]),(want-acc)/std::max(l,1e-9)));break;}
                acc+=l;c0=ch->joints[i+1];
            }}
        const double a=m.tilt[0]*D,b=m.tilt[1]*D;
        P n{-std::sin(a),std::cos(a),0};                       // about z
        n={n[0],n[1]*std::cos(b)-n[2]*std::sin(b),n[1]*std::sin(b)+n[2]*std::cos(b)};   // about x
        const auto ef=unit(sub(P{0,0,1},mul(n,dot(P{0,0,1},n)))),es=cross(n,ef);
        const auto dir=[&](double th){return add(mul(ef,std::cos(th)),mul(es,std::sin(th)));};
        std::vector<P> near;
        for(std::size_t i=0;i<pos.size();++i)if(chainOf[i]>=0){
            const auto& r=chains[std::size_t(chainOf[i])].region;
            if((r=="torso"||r=="hips"||r=="shoulder"||r=="neck")&&std::abs(dot(sub(pos[i],c0),n))<.012)near.push_back(sub(pos[i],c0));}
        require(near.size()>=8,"ANVIL_OUTFIT_STRAP_EMPTY");
        const unsigned C=120;std::vector<double> r(C);
        for(unsigned j=0;j<C;++j){const auto d=dir(2*PI*j/C);double best=-1e9;for(const auto& q:near)best=std::max(best,dot(q,d));r[j]=best;}
        for(int pass=0;pass<4;++pass){auto t=r;for(unsigned j=0;j<C;++j)r[j]=std::max(t[j],(t[(j+C-1)%C]+2*t[j]+t[(j+1)%C])/4);}
        const auto ring=[&](unsigned j,double extra,double h){return add(add(c0,mul(dir(2*PI*j/C),r[j]+m.ease+extra)),mul(n,h));};
        const double w=m.width/2;
        std::vector<P> pts;std::vector<std::array<double,2>> uvp;
        double arc=0;std::vector<double> s(C+1,0);
        for(unsigned j=0;j<C;++j){arc+=len(sub(ring((j+1)%C,0,0),ring(j,0,0)));s[j+1]=arc;}
        // 4 rings, seam duplicated at j = C for continuous u
        for(int k=0;k<4;++k)for(unsigned j=0;j<=C;++j){
            const double ex=k<2?m.thickness:0,h=(k%2==0)?w:-w;pts.push_back(ring(j%C,ex,h));}
        const auto id=[&](int k,unsigned j){return unsigned(k*(C+1)+j);};
        std::vector<std::array<unsigned,3>> tri;std::vector<std::array<std::array<double,2>,3>> tuv;
        const auto quad=[&](unsigned p0,unsigned p1,unsigned p2,unsigned p3,P expect,std::array<std::array<double,2>,4> u){
            std::array<unsigned,3> t1{p0,p1,p2},t2{p0,p2,p3};std::array<std::array<double,2>,3> u1{u[0],u[1],u[2]},u2{u[0],u[2],u[3]};
            if(dot(cross(sub(pts[p1],pts[p0]),sub(pts[p2],pts[p0])),expect)<0){std::swap(t1[1],t1[2]);std::swap(u1[1],u1[2]);std::swap(t2[1],t2[2]);std::swap(u2[1],u2[2]);}
            tri.push_back(t1);tuv.push_back(u1);tri.push_back(t2);tuv.push_back(u2);};
        for(unsigned j=0;j<C;++j){
            const auto out_=dir(2*PI*(j+.5)/C);const double u0=s[j],u1=s[j+1],W=m.width,T=m.thickness;
            quad(id(0,j),id(1,j),id(1,j+1),id(0,j+1),out_,{{{u0,0},{u0,W},{u1,W},{u1,0}}});              // outer
            quad(id(2,j),id(3,j),id(3,j+1),id(2,j+1),mul(out_,-1),{{{u0,0},{u0,W},{u1,W},{u1,0}}});      // inner
            quad(id(0,j),id(2,j),id(2,j+1),id(0,j+1),n,{{{u0,0},{u0,T},{u1,T},{u1,0}}});                 // top edge
            quad(id(1,j),id(3,j),id(3,j+1),id(1,j+1),mul(n,-1),{{{u0,0},{u0,T},{u1,T},{u1,0}}});         // bottom edge
        }
        const auto emitObj=[&](const std::string& oid,const std::string& kind,const std::string& mat,
                               const std::vector<P>& P_,const std::vector<std::array<unsigned,3>>& T_,
                               const std::vector<std::array<std::array<double,2>,3>>& U_){
            out.StartObject();out.Key("id");writeString(out,oid);out.Key("slot");writeString(out,m.slot);
            out.Key("kind");writeString(out,kind);out.Key("material");writeString(out,mat);
            out.Key("points");out.StartArray();for(const auto& p:P_){out.StartArray();for(auto x:p)out.Double(x);out.EndArray();}out.EndArray();
            out.Key("triangles");out.StartArray();for(const auto& t:T_){out.StartArray();for(auto x:t)out.Uint(x);out.Uint(face++);out.EndArray();}out.EndArray();
            out.Key("uv0Basis");out.String("OUTFIT_STRAP_METRES_V1");
            out.Key("uv0Corners");out.StartArray();for(const auto& t:U_)for(const auto& c:t){out.StartArray();out.Double(c[0]);out.Double(c[1]);out.EndArray();}out.EndArray();
            out.Key("witness");out.StartObject();out.Key("triangles");out.Uint(unsigned(T_.size()));
            out.Key("planePoint");out.StartArray();for(auto x:c0)out.Double(x);out.EndArray();
            out.Key("planeNormal");out.StartArray();for(auto x:n)out.Double(x);out.EndArray();
            out.Key("lengthM");out.Double(arc);out.Key("planeVertices");out.Uint(unsigned(near.size()));
            out.EndObject();out.EndObject();};
        emitObj("module:"+m.slot,m.kind,m.material,pts,tri,tuv);
        if(m.buckleSize>0){
            // square frame, four bars (box each), lying on the band's outer face at the buckle angle
            const double th=m.buckleAngle*D;unsigned j0=unsigned(std::lround(th/(2*PI)*C+C))%C;
            const auto o=dir(2*PI*j0/C),tg=unit(sub(ring((j0+1)%C,0,0),ring((j0+C-1)%C,0,0)));
            const auto base=add(add(c0,mul(o,r[j0]+m.ease+m.thickness)),P{0,0,0});
            const double S=m.buckleSize,bar=S*.17,H=.004;
            std::vector<P> bp;std::vector<std::array<unsigned,3>> bt;std::vector<std::array<std::array<double,2>,3>> bu;
            const auto box=[&](P centre,double hu,double hv){   // half sizes along tg and n; height H outward
                const auto b0=unsigned(bp.size());
                for(int z=0;z<2;++z)for(int y=0;y<2;++y)for(int x=0;x<2;++x)
                    bp.push_back(add(centre,add(mul(tg,(x?hu:-hu)),add(mul(n,(y?hv:-hv)),mul(o,z?H:0.)))));
                const int f[6][4]={{0,1,3,2},{4,6,7,5},{0,4,5,1},{2,3,7,6},{0,2,6,4},{1,5,7,3}};
                P mid{0,0,0};for(unsigned i=b0;i<b0+8;++i)mid=add(mid,mul(bp[i],1./8));
                for(const auto& q:f){std::array<unsigned,4> v{b0+unsigned(q[0]),b0+unsigned(q[1]),b0+unsigned(q[2]),b0+unsigned(q[3])};
                    P fc{0,0,0};for(auto i:v)fc=add(fc,mul(bp[i],.25));const auto ex=sub(fc,mid);
                    for(int t=0;t<2;++t){std::array<unsigned,3> tt{v[0],v[std::size_t(1+t)],v[std::size_t(2+t)]};
                        if(dot(cross(sub(bp[tt[1]],bp[tt[0]]),sub(bp[tt[2]],bp[tt[0]])),ex)<0)std::swap(tt[1],tt[2]);
                        bt.push_back(tt);bu.push_back({{{0,0},{S,0},{S,S}}});}}};
            box(add(base,mul(n,S/2-bar/2)),S/2,bar/2);box(add(base,mul(n,-(S/2-bar/2))),S/2,bar/2);
            box(add(base,mul(tg,S/2-bar/2)),bar/2,S/2);box(add(base,mul(tg,-(S/2-bar/2))),bar/2,S/2);
            emitObj("module:"+m.slot+":buckle","buckle",m.buckleMaterial,bp,bt,bu);
        }
    }

    void build(JsonWriter& out,const Outfit& outfit)const{
        out.StartObject();
        out.Key("revision");out.Uint64(outfit.revision);
        out.Key("skeleton");out.StartArray();
        for(const auto& c:chains){
            out.StartObject();out.Key("region");writeString(out,c.region);
            out.Key("lengthM");out.Double(c.length);out.Key("radiusM");out.Double(c.radius);
            int n=0;for(std::size_t i=0;i<chainOf.size();++i)if(chainOf[i]>=0&&chains[std::size_t(chainOf[i])].region==c.region&&
                &chains[std::size_t(chainOf[i])]==&c)++n;
            out.Key("vertices");out.Int(n);out.EndObject();
        }
        out.EndArray();
        unsigned face=1;
        out.Key("objects");out.StartArray();
        for(const auto& m:outfit.modules){if(m.kind=="skirt")skirt(out,m,face);else if(m.kind=="strap")strap(out,m,face);else module(out,m,face);}
        out.EndArray();
        out.EndObject();
    }
};
} // namespace solum::creator::anvil
