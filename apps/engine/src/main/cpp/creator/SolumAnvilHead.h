#pragma once

#include "SolumCreatorContract.h"
#include <algorithm>
#include <array>
#include <limits>
#include <map>
#include <set>
#include <type_traits>
#include <vector>

namespace solum::creator::anvil {

// Distances are scene metres. Station height and region height are normalized
// along the authored neck-to-crown span. No donor skull vertices are inputs.
struct HeadRecipe {
    using Station=std::array<double,4>; // t, half-width, front Z, back Z relative to neck centre
    using Relief=std::array<double,5>; // local X, t, radius X, radius t, signed front displacement
    double neckOffset=0,height=0;
    std::vector<Station> stations;
    std::vector<Relief> reliefs;
    double earScale=0;
    bool enabled()const{return !stations.empty();}
    bool operator==(const HeadRecipe& b)const{
        return neckOffset==b.neckOffset&&height==b.height&&stations==b.stations&&
               reliefs==b.reliefs&&earScale==b.earScale;
    }
    void validate()const{
        if(!enabled())return;
        const auto in=[](double x,double low,double high){return std::isfinite(x)&&x>=low&&x<=high;};
        require(in(neckOffset,.004,.026)&&in(height,.20,.34)&&in(earScale,0,1),"ANVIL_HEAD_DIMENSIONS");
        require(stations.size()>=5&&stations.size()<=16&&reliefs.size()<=32,"ANVIL_HEAD_RECIPE_BUDGET");
        require(in(stations.front()[0],.020,.075)&&in(stations.back()[0],.95,.985),
                "ANVIL_HEAD_STATION_ENDPOINTS");
        for(std::size_t i=0;i<stations.size();++i){
            const auto& s=stations[i];
            require(in(s[0],0.,1.)&&in(s[1],.010,.145)&&in(s[2],.012,.205)&&in(s[3],-.17,0.),
                    "ANVIL_HEAD_STATION_RANGE");
            if(i){
                const auto dt=s[0]-stations[i-1][0];
                require(dt>=.015&&dt<=.27,"ANVIL_HEAD_STATION_ORDER");
                for(unsigned j=1;j<4;++j)
                    require(std::abs(s[j]-stations[i-1][j])<4.5*height*dt,"ANVIL_HEAD_SLOPE");
            }
        }
        for(const auto& r:reliefs)
            require(in(r[0],-.100,.100)&&in(r[1],.13,.84)&&in(r[2],.003,.10)&&in(r[3],.020,.28)&&
                    in(r[4],-.031,.041),"ANVIL_HEAD_RELIEF_RANGE");
    }
    static HeadRecipe decode(const Json& value){
        fields(value,{"neck_offset_m","height_m","stations","front_reliefs","ear_scale"});
        const auto scalar=[](const Json& x){
            require(x.IsNumber(),"ANVIL_HEAD_NUMBER_REQUIRED");return x.GetDouble();
        };
        HeadRecipe p;
        p.neckOffset=scalar(value["neck_offset_m"]);p.height=scalar(value["height_m"]);
        p.earScale=scalar(value["ear_scale"]);
        const auto fill=[&](const Json& a,auto& v,unsigned max){
            require(a.IsArray()&&a.Size()<=max,"ANVIL_HEAD_RECIPE_BUDGET");
            for(const auto& row:a.GetArray()){
                typename std::decay_t<decltype(v)>::value_type r{};
                require(row.IsArray()&&row.Size()==r.size(),"ANVIL_HEAD_RECIPE_ROW");
                for(unsigned n=0;n<r.size();++n)r[n]=scalar(row[n]);
                v.push_back(r);
            }
        };
        fill(value["stations"],p.stations,16);fill(value["front_reliefs"],p.reliefs,32);
        require(p.enabled(),"ANVIL_HEAD_RECIPE_EMPTY");
        p.validate();return p;
    }
    void encode(JsonWriter& out)const{
        out.StartObject();
        out.Key("neck_offset_m");out.Double(neckOffset);
        out.Key("height_m");out.Double(height);out.Key("ear_scale");out.Double(earScale);
        const auto write=[&](const char* k,const auto& v){
            out.Key(k);out.StartArray();
            for(const auto& r:v){out.StartArray();for(auto x:r)out.Double(x);out.EndArray();}
            out.EndArray();
        };
        write("stations",stations);write("front_reliefs",reliefs);
        out.EndObject();
    }
};

struct HeadWeld {
    using P=std::array<double,3>;
    using Tri=std::array<unsigned,4>;
    using Edge=std::pair<unsigned,unsigned>;
    static constexpr unsigned CutId=100000,HeadId=200000;
    static constexpr double Pi=3.14159265358979323846;
    std::vector<P> points;
    std::vector<unsigned> source;
    std::vector<Tri> triangles;
    std::vector<unsigned> seam; // Final compact indices, ordered looking into the neck.
    P centre{};
    unsigned retained=0,authored=0;

    unsigned point(P p,unsigned id){
        require(points.size()<20000,"ANVIL_HEAD_VERTEX_BUDGET");
        const auto n=static_cast<unsigned>(points.size());points.push_back(p);source.push_back(id);return n;
    }
    void tri(unsigned a,unsigned b,unsigned c,unsigned face){
        require(a!=b&&a!=c&&b!=c,"ANVIL_HEAD_DEGENERATE_TRIANGLE");
        const auto& p=points[a];const auto& q=points[b];const auto& r=points[c];
        const P u{q[0]-p[0],q[1]-p[1],q[2]-p[2]},v{r[0]-p[0],r[1]-p[1],r[2]-p[2]};
        const P n{u[1]*v[2]-u[2]*v[1],u[2]*v[0]-u[0]*v[2],u[0]*v[1]-u[1]*v[0]};
        require(n[0]*n[0]+n[1]*n[1]+n[2]*n[2]>1.e-22,"ANVIL_HEAD_DEGENERATE_TRIANGLE");
        triangles.push_back({a,b,c,face});
    }
    double angle(unsigned i)const{return std::atan2(points[i][0]-centre[0],points[i][2]-centre[2]);}
    static double forwardAngle(double a){
        if(a<0.)a+=2.*Pi;
        return a;
    }
    static double bump(double x,double y){
        auto q=std::max(0.,1.-x*x-y*y);return q*q*q;
    }
    static HeadRecipe::Station at(const HeadRecipe& recipe,double t){
        // Shape-preserving cubic (zero slope at local extrema). Unlike a
        // piecewise linear loft this does not crease at the authoring stations.
        const auto& s=recipe.stations;
        if(t<=s.front()[0])return s.front();
        if(t>=s.back()[0])return s.back();
        std::size_t i=0;while(t>s[i+1][0])++i;
        const auto dt=s[i+1][0]-s[i][0],u=(t-s[i][0])/dt;
        const auto slope=[&](std::size_t k,unsigned j){
            if(k==0)return (s[1][j]-s[0][j])/(s[1][0]-s[0][0]);
            if(k+1==s.size())return (s[k][j]-s[k-1][j])/(s[k][0]-s[k-1][0]);
            const auto a=(s[k][j]-s[k-1][j])/(s[k][0]-s[k-1][0]);
            const auto b=(s[k+1][j]-s[k][j])/(s[k+1][0]-s[k][0]);
            return a*b>0.?2.*a*b/(a+b):0.;
        };
        HeadRecipe::Station row{t,0.,0.,0.};
        for(unsigned j=1;j<4;++j)
            row[j]=(2*u*u*u-3*u*u+1)*s[i][j]+(u*u*u-2*u*u+u)*dt*slope(i,j)+
                   (-2*u*u*u+3*u*u)*s[i+1][j]+(u*u*u-u*u)*dt*slope(i+1,j);
        return row;
    }
    // Find the real directed cut boundary, using the exact shared edge
    // intersection once for each original edge. Not a proximity weld.
    template<class Quad>
    static HeadWeld build(const std::vector<P>& p,const std::vector<Quad>& quads,
                          double neckY,const HeadRecipe& recipe){
        HeadWeld out;
        const double y=neckY+recipe.neckOffset;
        std::vector<int> remap(p.size(),-1);
        std::map<Edge,unsigned> cut;
        std::map<unsigned,unsigned> loop;
        std::map<unsigned,P> cutNormal;
        const auto original=[&](unsigned i){
            auto& n=remap[i];
            if(n<0){n=static_cast<int>(out.point(p[i],i));++out.retained;}
            return static_cast<unsigned>(n);
        };
        const auto split=[&](unsigned a,unsigned b){
            const Edge e=std::minmax(a,b);
            if(const auto i=cut.find(e);i!=cut.end())return i->second;
            require(cut.size()<256,"ANVIL_HEAD_NECK_LOOP_BUDGET");
            const auto& A=p[e.first];const auto& B=p[e.second];
            const auto t=(y-A[1])/(B[1]-A[1]);
            const auto n=out.point({A[0]+t*(B[0]-A[0]),y,A[2]+t*(B[2]-A[2])},
                                   CutId+static_cast<unsigned>(cut.size()));
            cut.emplace(e,n);return n;
        };
        const auto clip=[&](std::array<unsigned,3> t,unsigned face){
            if(t[0]==t[1]||t[1]==t[2]||t[0]==t[2])return;
            std::vector<unsigned> q;
            for(unsigned i=0;i<3;++i){
                const auto a=t[i],b=t[(i+1)%3];
                require(std::abs(p[a][1]-y)>1.e-8,"ANVIL_HEAD_CUT_COINCIDENT");
                bool in=p[a][1]<y,next=p[b][1]<y;
                if(in)q.push_back(original(a));
                if(in!=next)q.push_back(split(a,b));
            }
            for(unsigned i=1;i+1<q.size();++i)out.tri(q[0],q[i],q[i+1],face);
            for(unsigned i=0;i<q.size();++i){
                const auto a=q[i],b=q[(i+1)%q.size()];
                if(out.source[a]<CutId||out.source[b]<CutId)continue;
                require(loop.emplace(b,a).second,"ANVIL_HEAD_CUT_BRANCH"); // reverse body boundary
                const auto& x=p[t[0]];const auto& w=p[t[1]];const auto& z=p[t[2]];
                const P u{w[0]-x[0],w[1]-x[1],w[2]-x[2]},v{z[0]-x[0],z[1]-x[1],z[2]-x[2]};
                cutNormal.emplace(b,P{u[1]*v[2]-u[2]*v[1],u[2]*v[0]-u[0]*v[2],u[0]*v[1]-u[1]*v[0]});
            }
        };
        unsigned face=1;
        for(const auto& q:quads){clip({q[0],q[1],q[2]},face);clip({q[0],q[2],q[3]},face);++face;}
        require(cut.size()>=12&&loop.size()==cut.size(),"ANVIL_HEAD_CUT_NOT_ONE_LOOP");
        out.centre[1]=y;
        for(const auto& entry:loop){out.centre[0]+=out.points[entry.first][0];out.centre[2]+=out.points[entry.first][2];}
        out.centre[0]/=loop.size();out.centre[2]/=loop.size();
        auto i=std::min_element(loop.begin(),loop.end(),[&](const auto& a,const auto& b){
            return out.angle(a.first)<out.angle(b.first);
        })->first;
        const auto first=i;
        std::vector<double> phase;
        std::vector<P> normals;
        do{
            require(out.seam.size()<loop.size()&&loop.count(i),"ANVIL_HEAD_CUT_NOT_ONE_LOOP");
            out.seam.push_back(i);phase.push_back(forwardAngle(out.angle(i)-out.angle(first)));
            normals.push_back(cutNormal.at(i));i=loop.at(i);
        }while(i!=first);
        require(out.seam.size()==loop.size()&&std::is_sorted(phase.begin(),phase.end()),"ANVIL_HEAD_CUT_NON_RADIAL");
        double minR=.2,maxR=0.;
        for(auto id:out.seam){
            const auto& q=out.points[id];const auto r=std::hypot(q[0]-out.centre[0],q[2]-out.centre[2]);
            minR=std::min(minR,r);maxR=std::max(maxR,r);
        }
        require(minR>.026&&maxR<.077,"ANVIL_HEAD_CUT_NOT_NECK");
        out.loft(recipe,phase,normals,out.angle(first));
        return out;
    }
    void loft(const HeadRecipe& r,const std::vector<double>& phase,const std::vector<P>& normals,double start){
        constexpr unsigned N=88,Bands=58;
        const auto make=[&](double t,double theta){
            const auto s=at(r,t);
            const auto f=std::cos(theta),lat=std::sin(theta);
            double x=s[1]*lat;
            const auto zMid=.5*(s[2]+s[3]),zHalf=.5*(s[2]-s[3]);
            double z=zMid+zHalf*(f>=0.?std::pow(f,.80):-std::pow(-f,.94));
            if(f>0.)
                for(const auto& p:r.reliefs)z+=p[4]*bump((x-p[0])/p[2],(t-p[1])/p[3])*
                    std::min(1.,3.*f);
            const auto angle=std::abs(std::remainder(theta,2.*Pi));
            // Continuous pinna: rim, concha, tragus and lobe. The tilt varies
            // with height instead of presenting a circular bump in front view.
            const auto earT=(t-.535)/.113;
            const auto earA=(angle-1.51-.13*earT)/.39;
            const auto shell=bump(earA,earT);
            const auto concha=bump((earA+.14)/.58,(earT-.04)/.63);
            const auto tragus=bump((earA+.59)/.24,(earT+.14)/.41);
            const auto lobe=bump((earA-.09)/.54,(earT+.70)/.37);
            x+=std::copysign(r.earScale*(.027*shell-.021*concha+.008*tragus+.009*lobe),lat);
            if(t<.155){
                const auto a=forwardAngle(theta-start);
                auto i=std::upper_bound(phase.begin(),phase.end(),a)-phase.begin();
                if(i)i--;
                const auto j=(i+1)%phase.size();
                const auto& p=points[seam[i]];const auto& q=points[seam[j]];
                const auto ax=p[0]-centre[0],az=p[2]-centre[2];
                const auto ex=q[0]-p[0],ez=q[2]-p[2];
                const auto denom=ex*f-ez*lat;
                require(std::abs(denom)>1.e-10,"ANVIL_HEAD_CUT_RADIAL_EDGE");
                const auto u=std::clamp(-(ax*f-az*lat)/denom,0.,1.);
                const auto radius=(ax+u*ex)*lat+(az+u*ez)*f;
                const auto& n=normals[i];
                const auto facing=n[0]*lat+n[2]*f;
                require(facing>1.e-11,"ANVIL_HEAD_CUT_RADIAL_NORMAL");
                const auto slope=std::clamp(-n[1]/facing,-.85,.85);
                const auto tangent=radius+slope*t*r.height;
                const auto v=std::clamp((t-r.stations.front()[0])/(.155-r.stations.front()[0]),0.,1.);
                const auto blend=v*v*(3.-2.*v);
                x=tangent*lat+(x-tangent*lat)*blend;
                z=tangent*f+(z-tangent*f)*blend;
            }
            return P{centre[0]+x,centre[1]+t*r.height,centre[2]+z};
        };
        const auto startR=r.stations.front()[0],endR=r.stations.back()[0];
        auto band=[&](double t,unsigned level){
            std::array<unsigned,N> ids;
            for(unsigned k=0;k<N;++k)ids[k]=point(make(t,start+2.*Pi*k/N),HeadId+level*N+k);
            authored+=N;return ids;
        };
        auto prev=band(startR,0);
        unsigned a=0,b=0;
        // Monotone angular zipper: keeps the original cut loop IDs and
        // allows a different regular head resolution without T-junctions.
        while(a<seam.size()||b<N){
            const auto n=a+1<phase.size()?phase[a+1]:2.*Pi;
            const auto m=2.*Pi*(b+1)/N;
            const auto sa=seam[a%seam.size()],ub=prev[b%N];
            if(a<seam.size()&&(b==N||n<=m)){tri(sa,seam[(a+1)%seam.size()],ub,HeadId);++a;}
            else{tri(sa,prev[(b+1)%N],ub,HeadId);++b;}
        }
        for(unsigned j=1;j<=Bands;++j){
            const auto s=startR+(endR-startR)*j/Bands;
            auto row=band(s,j);
            for(unsigned k=0;k<N;++k){
                const auto q=(k+1)%N;
                tri(prev[k],prev[q],row[q],HeadId+j);
                tri(prev[k],row[q],row[k],HeadId+j);
            }
            prev=row;
        }
        const auto& last=r.stations.back();
        const auto apex=point({centre[0],centre[1]+r.height,centre[2]+.5*(last[2]+last[3])},
                              HeadId+(Bands+1)*N);++authored;
        for(unsigned k=0;k<N;++k)tri(prev[k],prev[(k+1)%N],apex,HeadId+Bands+1);
    }
    void verifyClosed()const{
        std::map<Edge,std::pair<unsigned,int>> count;
        for(const auto& t:triangles)for(unsigned j=0;j<3;++j){
            const auto a=t[j],b=t[(j+1)%3];
            auto& slot=count[std::minmax(a,b)];++slot.first;slot.second+=(a<b?1:-1);
        }
        for(const auto& x:count)
            require(x.second.first==2&&x.second.second==0,"ANVIL_HEAD_WELD_NOT_MANIFOLD");
    }
    void encodeBody(JsonWriter& out)const{
        out.StartObject();out.Key("id");out.String("body");
        out.Key("sourceVertices");out.StartArray();for(auto id:source)out.Uint(id);out.EndArray();
        out.Key("points");out.StartArray();
        for(const auto& p:points){out.StartArray();for(auto v:p)out.Double(v);out.EndArray();}
        out.EndArray();
        out.Key("triangles");out.StartArray();
        for(const auto& f:triangles){out.StartArray();for(auto v:f)out.Uint(v);out.EndArray();}
        out.EndArray();out.EndObject();
    }
    void encodeWitness(JsonWriter& out)const{
        out.StartObject();out.Key("origin");out.StartArray();
        for(auto v:centre)out.Double(v);
        out.EndArray();out.Key("seamVertices");out.StartArray();
        for(auto v:seam)out.Uint(v);
        out.EndArray();
        out.Key("retainedDonorVertices");out.Uint(retained);
        out.Key("authoredHeadVertices");out.Uint(authored);out.EndObject();
    }
};
}
