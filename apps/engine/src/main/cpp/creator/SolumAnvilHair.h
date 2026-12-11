#pragma once
#include "SolumCreatorContract.h"
#include <algorithm>
#include <array>
#include <cmath>
#include <cstdint>
#include <map>
#include <unordered_map>
#include <vector>

namespace solum::creator::anvil {
// Hair cards grown on a stored character base (docs/research/CHARACTER_AAA_PLAN.md, "волосы").
//
// Input: a base (solum.anvil.base v1 with `scalp` triangles and joints) and a hairstyle document (solum.anvil.hair v1).
// The style is data only: strand count, clump size, length, parting, stiffness, volume, wave, clumping, an optional
// half-up gather to a tie point at the back of the head, card size and colours. Nothing is placed by hand.
//
// 1. Roots: area-weighted deterministic samples on the scalp triangles (normal oriented away from the head centre).
// 2. Clump guides (one per `clump_size` roots) grow in `step` increments: initial direction = scalp tangent of
//    "away from the parting, down and back"; each step blends the direction toward gravity by (1 - stiffness);
//    gathered guides (root higher than the tie) steer to the tie first and hang from it. After every step the point is
//    pushed out of the body: nearest guide vertex (spatial hash), offset along its normal = scalp lift + layer, or the
//    clothing clearance below the neck. A wave (amplitude, wavelength, per-clump phase) is added after the hang start.
// 3. Members follow their clump guide offset by their own root, the offset shrinking toward the tip by `clump`; then
//    the same collision push. Length per strand = length * (1 +- jitter).
// 4. Each strand becomes one card (`segments` quads), facing away from the body axis, width tapering to the tip.
//    UV: u = one of 4 atlas strips, v = 0 at the root, 1 at the tip.
// 5. Fibre atlas (RGBA 256): per strip 12 fibres, width, wave, early-ending fibres for thin tips, per-fibre lightness,
//    root-to-tip colour; alpha = fibre coverage. Rendered as alpha MASK, double sided.
// Not yet: strand-level physics (spring bones), anisotropic hair shading, braids. Separate steps, not faked here.
class HairBuilder {
public:
    using P = std::array<double,3>;
    static P add(const P& a,const P& b){return{a[0]+b[0],a[1]+b[1],a[2]+b[2]};}
    static P sub(const P& a,const P& b){return{a[0]-b[0],a[1]-b[1],a[2]-b[2]};}
    static P mul(const P& a,double k){return{a[0]*k,a[1]*k,a[2]*k};}
    static double dot(const P& a,const P& b){return a[0]*b[0]+a[1]*b[1]+a[2]*b[2];}
    static P cross(const P& a,const P& b){return{a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]};}
    static double len(const P& a){return std::sqrt(dot(a,a));}
    static P unit(const P& a,const P& fallback={0,-1,0}){const auto l=len(a);return l>1e-12?mul(a,1/l):fallback;}

    struct Style {
        unsigned strands=0,clumpSize=1,segments=8,seed=1;
        double fallBack=0,length=0,jitter=0,parting=0,step=.01,stiffness=.8,volume=0,waveAmp=0,waveLen=.1,clump=0;
        bool gather=false;double tieHeight=.5,tieDepth=0;
        double cardWidth=.01,tipWidth=.5,roughness=.5,clearance=.02;
        std::array<double,3> root{},tip{};
    };

    static double number(const Json& v,double lo,double hi,const char* reason){
        require(v.IsNumber()&&std::isfinite(v.GetDouble())&&v.GetDouble()>=lo&&v.GetDouble()<=hi,reason);
        return v.GetDouble();
    }
    static Style decode(const Json& v){
        require(v.IsObject(),"OBJECT_REQUIRED");
        fields(v,{"schema","version","revision","strands","clump_size","length_m","length_jitter","parting_x_m","step_m",
                  "stiffness","volume_m","wave","clump","gather","fall_back","card","colour","roughness","clearance_m","seed"});
        require(string(v["schema"],1,64)=="solum.anvil.hair"&&v["version"].IsUint()&&v["version"].GetUint()==1,
                "ANVIL_HAIR_VERSION");
        require(v["revision"].IsUint64(),"SCENE_REVISION_INVALID");
        Style s;
        s.strands=unsigned(number(v["strands"],16,4000,"ANVIL_HAIR_STRANDS"));
        s.clumpSize=unsigned(number(v["clump_size"],1,40,"ANVIL_HAIR_CLUMP"));
        s.length=number(v["length_m"],.02,1.2,"ANVIL_HAIR_LENGTH");
        s.jitter=number(v["length_jitter"],0,.6,"ANVIL_HAIR_LENGTH");
        s.parting=number(v["parting_x_m"],-.08,.08,"ANVIL_HAIR_PARTING");
        s.step=number(v["step_m"],.004,.03,"ANVIL_HAIR_STEP");
        s.stiffness=number(v["stiffness"],0,.99,"ANVIL_HAIR_STIFFNESS");
        s.volume=number(v["volume_m"],0,.05,"ANVIL_HAIR_VOLUME");
        require(v["wave"].IsArray()&&v["wave"].Size()==2,"ANVIL_HAIR_WAVE");
        s.waveAmp=number(v["wave"][0],0,.05,"ANVIL_HAIR_WAVE");s.waveLen=number(v["wave"][1],.02,.5,"ANVIL_HAIR_WAVE");
        s.clump=number(v["clump"],0,1,"ANVIL_HAIR_CLUMP");
        s.fallBack=number(v["fall_back"],0,1,"ANVIL_HAIR_FALL_BACK");
        if(!v["gather"].IsNull()){
            require(v["gather"].IsArray()&&v["gather"].Size()==2,"ANVIL_HAIR_GATHER");
            s.gather=true;s.tieHeight=number(v["gather"][0],0,1,"ANVIL_HAIR_GATHER");
            s.tieDepth=number(v["gather"][1],-.02,.05,"ANVIL_HAIR_GATHER");
        }
        require(v["card"].IsArray()&&v["card"].Size()==3,"ANVIL_HAIR_CARD");
        s.cardWidth=number(v["card"][0],.002,.05,"ANVIL_HAIR_CARD");s.tipWidth=number(v["card"][1],.05,1,"ANVIL_HAIR_CARD");
        s.segments=unsigned(number(v["card"][2],2,48,"ANVIL_HAIR_CARD"));
        require(v["colour"].IsArray()&&v["colour"].Size()==2,"ANVIL_HAIR_COLOUR");
        for(unsigned k=0;k<2;++k){
            const auto& c=v["colour"][k];require(c.IsArray()&&c.Size()==3,"ANVIL_HAIR_COLOUR");
            for(unsigned i=0;i<3;++i)(k?s.tip:s.root)[i]=number(c[i],0,1,"ANVIL_HAIR_COLOUR");
        }
        s.roughness=number(v["roughness"],.05,1,"ANVIL_HAIR_ROUGHNESS");
        s.clearance=number(v["clearance_m"],0,.06,"ANVIL_HAIR_CLEARANCE");
        s.seed=unsigned(number(v["seed"],0,4294967295.,"ANVIL_HAIR_SEED"));
        require(std::uint64_t(s.strands)*s.segments*2<=120000,"ANVIL_HAIR_TRIANGLE_BUDGET");
        return s;
    }

    explicit HairBuilder(const Json& b){
        require(b.IsObject()&&b.HasMember("guide")&&b.HasMember("scalp")&&b.HasMember("joints"),"ANVIL_HAIR_BASE");
        const auto vec=[](const Json& v){
            require(v.IsArray()&&v.Size()==3,"ANVIL_BASE_POINT");P p;
            for(unsigned i=0;i<3;++i){require(v[i].IsNumber()&&std::isfinite(v[i].GetDouble()),"ANVIL_BASE_POINT");p[i]=v[i].GetDouble();}
            return p;};
        for(const auto& v:b["guide"]["points"].GetArray())pos.push_back(vec(v));
        for(const auto& t:b["guide"]["triangles"].GetArray()){
            require(t.IsArray()&&t.Size()==3,"ANVIL_BASE_TRIANGLE");std::array<unsigned,3> q;
            for(unsigned i=0;i<3;++i){require(t[i].IsUint()&&t[i].GetUint()<pos.size(),"ANVIL_BASE_TRIANGLE");q[i]=t[i].GetUint();}
            tris.push_back(q);
        }
        require(b["scalp"].IsObject()&&b["scalp"]["triangles"].IsArray()&&b["scalp"]["triangles"].Size()>=8,"ANVIL_HAIR_SCALP");
        for(const auto& t:b["scalp"]["triangles"].GetArray()){require(t.IsUint()&&t.GetUint()<tris.size(),"ANVIL_HAIR_SCALP");scalp.push_back(t.GetUint());}
        const auto joint=[&](const char* n){require(b["joints"].HasMember(n),"ANVIL_OUTFIT_MARKER_MISSING");return vec(b["joints"][n]);};
        head=joint("head");headTop=joint("head-2");neck=joint("neck");
        normal.assign(pos.size(),P{0,0,0});
        for(const auto& t:tris){const auto n=cross(sub(pos[t[1]],pos[t[0]]),sub(pos[t[2]],pos[t[0]]));for(auto i:t)normal[i]=add(normal[i],n);}
        for(auto& n:normal)n=unit(n,{0,1,0});
        for(std::size_t i=0;i<pos.size();++i)grid[key(pos[i])].push_back(unsigned(i));
        // head centre: mean of the scalp vertices' bounding box centre at the head-joint axis
        P lo{1e9,1e9,1e9},hi{-1e9,-1e9,-1e9};
        for(auto t:scalp)for(auto i:tris[t])for(int k=0;k<3;++k){lo[k]=std::min(lo[k],pos[i][k]);hi[k]=std::max(hi[k],pos[i][k]);}
        centre={(lo[0]+hi[0])/2,(head[1]+headTop[1])/2,(lo[2]+hi[2])/2};
    }

    void build(JsonWriter& out,const Style& s)const{
        std::uint64_t rng=0x9E3779B97F4A7C15ull^s.seed;
        const auto rnd=[&](){rng+=0x9E3779B97F4A7C15ull;auto z=rng;z=(z^(z>>30))*0xBF58476D1CE4E5B9ull;
            z=(z^(z>>27))*0x94D049BB133111EBull;return double((z^(z>>31))>>11)/double(1ull<<53);};
        // 1. roots
        std::vector<double> cdf;double area=0;
        for(auto t:scalp){const auto& q=tris[t];area+=len(cross(sub(pos[q[1]],pos[q[0]]),sub(pos[q[2]],pos[q[0]])))/2;cdf.push_back(area);}
        struct Root { P p,n; };
        std::vector<Root> roots;
        for(unsigned i=0;i<s.strands;++i){
            const auto r=rnd()*area;const auto k=std::size_t(std::lower_bound(cdf.begin(),cdf.end(),r)-cdf.begin());
            const auto& q=tris[scalp[std::min(k,scalp.size()-1)]];
            double a=rnd(),b=rnd();if(a+b>1){a=1-a;b=1-b;}
            const auto p=add(pos[q[0]],add(mul(sub(pos[q[1]],pos[q[0]]),a),mul(sub(pos[q[2]],pos[q[0]]),b)));
            auto n=unit(cross(sub(pos[q[1]],pos[q[0]]),sub(pos[q[2]],pos[q[0]])),{0,1,0});
            if(dot(n,sub(p,centre))<0)n=mul(n,-1);
            roots.push_back({p,n});
        }
        // tie point at the back of the head
        P tie{0,0,0};
        if(s.gather){
            const auto y=head[1]+s.tieHeight*(headTop[1]-head[1]);double back=1e9;
            for(std::size_t i=0;i<pos.size();++i)if(std::abs(pos[i][1]-y)<.01&&std::abs(pos[i][0]-centre[0])<.03&&pos[i][2]<centre[2])
                back=std::min(back,pos[i][2]);
            require(back<1e8,"ANVIL_HAIR_TIE_SURFACE");
            tie={centre[0],y,back-s.tieDepth-s.clearance*.25};
        }
        // 2. clump guides
        const unsigned K=std::max(1u,s.strands/s.clumpSize);
        const double maxLen=s.length*(1+s.jitter);
        unsigned pushes=0,gathered=0;
        struct Path { std::vector<P> p; std::vector<double> arc; bool gathered=false; double hangStart=0; };
        std::vector<Path> guide(K);std::vector<double> layer(K),phase(K);
        for(unsigned k=0;k<K;++k){
            layer[k]=s.volume*rnd();phase[k]=rnd()*2*3.14159265358979323846;
            const auto& r=roots[k];auto& g=guide[k];
            g.gathered=s.gather&&r.p[1]>tie[1]+.005;gathered+=g.gathered;
            const double side=r.p[0]>=centre[0]+s.parting?1:-1;
            P d=unit(sub(P{side*.6,-1,-.5},mul(r.n,dot(P{side*.6,-1,-.5},r.n))));
            P p=add(r.p,mul(r.n,.002+layer[k]));
            g.p.push_back(p);g.arc.push_back(0);
            bool hanging=!g.gathered;double arc=0;
            while(arc<maxLen){
                if(!hanging){
                    const auto to=sub(tie,p);
                    if(len(to)<.012){hanging=true;g.hangStart=arc;d={0,-1,0};}
                    else d=unit(add(mul(d,.3),mul(unit(to),.7)));
                }else{
                    d=unit(add(mul(d,s.stiffness),mul(P{0,-1,0},1-s.stiffness)));   // gravity
                    // fall_back: below the head joint, hair in front of the back plane is steered behind the shoulders
                    const double backZ=centre[2]-.05;
                    if(p[1]<head[1]+.04&&p[2]>backZ){
                        const P to{std::clamp(p[0]-centre[0],-.07,.07)+centre[0]-p[0],0,backZ-p[2]};
                        d=unit(add(d,mul(unit(to,{0,0,-1}),s.fallBack*.9)));
                    }
                }
                auto q=add(p,mul(d,s.step));
                pushes+=push(q,clear(q,s,layer[k]));
                d=unit(sub(q,p),d);arc+=len(sub(q,p));p=q;
                g.p.push_back(p);g.arc.push_back(arc);
                require(g.p.size()<4000,"ANVIL_HAIR_GROWTH_BUDGET");
            }
            // wave across the hang direction, after the hang start, ramped over 12 cm
            for(std::size_t i=1;i<g.p.size();++i){
                const auto t=g.arc[i]-g.hangStart;if(t<=0)continue;
                const auto o=outward(g.p[i]);const auto tg=unit(sub(g.p[i],g.p[i-1]));
                const auto sv=unit(cross(tg,o),{1,0,0});
                const auto ramp=std::min(1.,t/.12);
                const auto w=s.waveAmp*ramp*std::sin(2*3.14159265358979323846*g.arc[i]/s.waveLen+phase[k]);
                g.p[i]=add(g.p[i],add(mul(sv,w),mul(o,.15*w)));
            }
        }
        // 3+4. members and cards
        std::vector<P> pts;std::vector<std::array<unsigned,3>> tri;std::vector<std::array<double,2>> uv;
        double longest=0;
        std::vector<unsigned> clumpOf(s.strands);   // nearest guide root
        for(unsigned i=0;i<s.strands;++i){double best=1e30;
            for(unsigned k=0;k<K;++k){const auto d=dot(sub(roots[i].p,roots[k].p),sub(roots[i].p,roots[k].p));if(d<best){best=d;clumpOf[i]=k;}}}
        for(unsigned i=0;i<s.strands;++i){
            const unsigned k=clumpOf[i];const auto& g=guide[k];
            const auto L=std::min(g.arc.back(),s.length*(1+s.jitter*(2*rnd()-1)));longest=std::max(longest,L);
            const auto off=sub(roots[i].p,roots[k].p);
            const unsigned strip=unsigned(rnd()*4)%4;const double lift=s.volume*rnd()*.5;
            std::vector<P> c;
            for(unsigned j=0;j<=s.segments;++j){
                const auto a=L*j/s.segments;
                const auto it=std::lower_bound(g.arc.begin(),g.arc.end(),a);
                std::size_t h=std::size_t(it-g.arc.begin());if(h==0)h=1;if(h>=g.arc.size())h=g.arc.size()-1;
                const auto f=(a-g.arc[h-1])/std::max(1e-9,g.arc[h]-g.arc[h-1]);
                auto p=add(g.p[h-1],mul(sub(g.p[h],g.p[h-1]),std::clamp(f,0.,1.)));
                // gathered strands converge on the tie (their own root offset vanishes there), then keep 15 %
                const auto keep=g.gathered?(a<g.hangStart?1-.85*a/std::max(1e-6,g.hangStart):.15*(1-s.clump*std::min(1.,a/L)))
                                          :1-s.clump*std::min(1.,a/std::max(1e-6,L));
                p=add(p,mul(off,keep));
                if(j>0)pushes+=push(p,clear(p,s,layer[k]+lift));
                c.push_back(p);
            }
            const auto base=unsigned(pts.size());
            for(unsigned j=0;j<=s.segments;++j){
                const auto tg=unit(sub(c[std::min<std::size_t>(j+1,s.segments)],c[j>0?j-1:0]));
                const auto sv=unit(cross(tg,outward(c[j])),{1,0,0});
                // narrower over the first 4 cm (cards lying on the scalp read as shingles when full width)
                const auto w=s.cardWidth*(1-(1-s.tipWidth)*double(j)/s.segments)/2*(.45+.55*std::min(1.,L*j/s.segments/.04));
                pts.push_back(sub(c[j],mul(sv,w)));pts.push_back(add(c[j],mul(sv,w)));
            }
            const double u0=strip*.25+.01,u1=(strip+1)*.25-.01;
            for(unsigned j=0;j<s.segments;++j){
                const auto a=base+2*j;const double v0=double(j)/s.segments,v1=double(j+1)/s.segments;
                tri.push_back({a,a+2,a+1});uv.push_back({u0,v0});uv.push_back({u0,v1});uv.push_back({u1,v0});
                tri.push_back({a+1,a+2,a+3});uv.push_back({u1,v0});uv.push_back({u0,v1});uv.push_back({u1,v1});
            }
        }
        out.StartObject();
        out.Key("objects");out.StartArray();out.StartObject();
        out.Key("id");out.String("hair:cards");out.Key("kind");out.String("hair_cards");
        out.Key("points");out.StartArray();for(const auto& p:pts){out.StartArray();for(auto x:p)out.Double(x);out.EndArray();}out.EndArray();
        out.Key("triangles");out.StartArray();unsigned face=1;
        for(const auto& t:tri){out.StartArray();for(auto x:t)out.Uint(x);out.Uint(face++);out.EndArray();}out.EndArray();
        out.Key("uv0Basis");out.String("HAIR_CARD_STRIP_V1");
        out.Key("uv0Corners");out.StartArray();for(const auto& c:uv){out.StartArray();out.Double(c[0]);out.Double(c[1]);out.EndArray();}out.EndArray();
        out.EndObject();
        // scalp cap: the scalp triangles lifted 2.5 mm, opaque hair colour under the cards (no skin showing through)
        out.StartObject();out.Key("id");out.String("hair:cap");out.Key("kind");out.String("hair_cap");
        {std::map<unsigned,unsigned> remap;std::vector<P> cp;
         for(auto t:scalp)for(auto i:tris[t])if(!remap.count(i)){remap[i]=unsigned(cp.size());cp.push_back(add(pos[i],mul(normal[i],.0025)));}
         out.Key("points");out.StartArray();for(const auto& p:cp){out.StartArray();for(auto x:p)out.Double(x);out.EndArray();}out.EndArray();
         out.Key("triangles");out.StartArray();
         for(auto t:scalp){out.StartArray();for(auto i:tris[t])out.Uint(remap[i]);out.Uint(face++);out.EndArray();}out.EndArray();}
        out.EndObject();
        out.EndArray();
        out.Key("atlas");atlas(out,s);
        out.Key("witness");out.StartObject();
        out.Key("strands");out.Uint(s.strands);out.Key("clumps");out.Uint(K);out.Key("gatheredClumps");out.Uint(gathered);
        out.Key("triangles");out.Uint(unsigned(tri.size()));out.Key("collisionPushes");out.Uint(pushes);
        out.Key("longestM");out.Double(longest);
        out.Key("tie");out.StartArray();for(auto x:tie)out.Double(x);out.EndArray();
        out.Key("scalpAreaM2");out.Double(area);
        out.EndObject();
        out.EndObject();
    }

private:
    std::vector<P> pos,normal;std::vector<std::array<unsigned,3>> tris;std::vector<unsigned> scalp;
    P head{},headTop{},neck{},centre{};
    std::unordered_map<std::int64_t,std::vector<unsigned>> grid;
    static constexpr double kCell=.03;
    static std::int64_t cell(int x,int y,int z){return (std::int64_t(x+1024)<<42)|(std::int64_t(y+1024)<<21)|std::int64_t(z+1024);}
    static std::int64_t key(const P& p){return cell(int(std::floor(p[0]/kCell)),int(std::floor(p[1]/kCell)),int(std::floor(p[2]/kCell)));}

    P outward(const P& p)const{   // away from the body axis (vertical through the head centre), radial above it
        const P a{centre[0],std::min(p[1],centre[1]),centre[2]};return unit(sub(p,a),{0,0,-1});}
    double clear(const P& p,const Style& s,double layer)const{
        return (p[1]<neck[1]+.04?s.clearance:.002)+layer;}
    // push p out of the body surface to `offset` along the nearest guide vertex normal; returns 1 if moved
    unsigned push(P& p,double offset)const{
        unsigned moved=0;
        for(int it=0;it<2;++it){
            const int cx=int(std::floor(p[0]/kCell)),cy=int(std::floor(p[1]/kCell)),cz=int(std::floor(p[2]/kCell));
            double best=1e30;int bi=-1;
            for(int dx=-1;dx<=1;++dx)for(int dy=-1;dy<=1;++dy)for(int dz=-1;dz<=1;++dz){
                const auto it2=grid.find(cell(cx+dx,cy+dy,cz+dz));if(it2==grid.end())continue;
                for(auto i:it2->second){const auto d=dot(sub(p,pos[i]),sub(p,pos[i]));if(d<best){best=d;bi=int(i);}}
            }
            if(bi<0)return moved;
            const auto h=dot(sub(p,pos[std::size_t(bi)]),normal[std::size_t(bi)]);
            if(h>=offset)return moved;
            p=add(p,mul(normal[std::size_t(bi)],offset-h));moved=1;
        }
        return moved;
    }
    static int srgb8(double linear){
        const auto c=std::clamp(linear,0.,1.);
        return int(std::lround(255*(c<=.0031308?12.92*c:1.055*std::pow(c,1/2.4)-.055)));}
    void atlas(JsonWriter& out,const Style& s)const{
        constexpr int N=256,F=44;
        std::uint64_t rng=0xD1B54A32D192ED03ull^(std::uint64_t(s.seed)*31+7);
        const auto rnd=[&](){rng+=0x9E3779B97F4A7C15ull;auto z=rng;z=(z^(z>>30))*0xBF58476D1CE4E5B9ull;
            z=(z^(z>>27))*0x94D049BB133111EBull;return double((z^(z>>31))>>11)/double(1ull<<53);};
        struct Fib { double x,w,end,light,ph,amp; };
        std::vector<std::array<double,4>> px(std::size_t(N*N),{0,0,0,0});
        for(int strip=0;strip<4;++strip){
            std::vector<Fib> fib;
            // fibres denser in the card centre (sum of two uniforms), sparse toward its edges: soft silhouette and an
            // average coverage that survives mip filtering under the alpha cut-off
            for(int f=0;f<F;++f)fib.push_back({strip*64+6+(rnd()+rnd())*26,.9+rnd()*1.1,1-std::pow(rnd(),3)*.5,.75+rnd()*.5,rnd()*6.283,.6+rnd()*1.4});
            for(int y=0;y<N;++y){const double v=(y+.5)/N;
                for(int x=strip*64;x<strip*64+64;++x){
                    double keep=1,cr=0,cg=0,cb=0,wsum=0;
                    for(const auto& f:fib){
                        if(v>f.end)continue;
                        const auto xc=f.x+f.amp*std::sin(6.283*v*3+f.ph);
                        const auto taper=v>f.end-.08?(f.end-v)/.08:1.;
                        const auto c=std::clamp(1-std::abs(x+.5-xc)/(f.w*taper+1e-6),0.,1.);
                        if(c<=0)continue;keep*=1-c;
                        for(int k=0;k<3;++k){const auto col=(s.root[std::size_t(k)]+(s.tip[std::size_t(k)]-s.root[std::size_t(k)])*v)*f.light;
                            (k==0?cr:k==1?cg:cb)+=c*col;}
                        wsum+=c;
                    }
                    auto& q=px[std::size_t(y*N+x)];
                    if(wsum>0)q={cr/wsum,cg/wsum,cb/wsum,1-keep};
                    else q={s.root[0],s.root[1],s.root[2],0};
                }}
        }
        static const char* hex="0123456789abcdef";std::string h;h.reserve(std::size_t(N*N*8));
        for(const auto& q:px){
            for(int k=0;k<3;++k){const auto b=srgb8(q[std::size_t(k)]);h.push_back(hex[b>>4]);h.push_back(hex[b&15]);}
            const auto a=int(std::lround(255*std::clamp(q[3],0.,1.)));h.push_back(hex[a>>4]);h.push_back(hex[a&15]);
        }
        out.StartObject();out.Key("size");out.Int(N);out.Key("baseColorSrgbAlpha");out.String(h.c_str(),rapidjson::SizeType(h.size()));
        out.Key("roughness");out.Double(s.roughness);out.Key("alphaCutoff");out.Double(.35);out.EndObject();
    }
};
} // namespace solum::creator::anvil
