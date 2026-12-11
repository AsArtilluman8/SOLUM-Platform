#pragma once
#include "SolumCreatorContract.h"
#include <algorithm>
#include <array>
#include <cmath>
#include <cstdint>
#include <map>
#include <vector>
#ifdef SOLUM_ANVIL_HAS_POLY2TRI
#include <poly2tri/poly2tri.h>
#endif

namespace solum::creator {
// Bounded editable source, not a general Boolean or arbitrary imported mesh.
// The simple CCW polygon is the actual cross-section. Its concavity defines
// openings (e.g. an arcade) without negative-volume tricks or dummy colliders.
struct BlockoutPrism {
    using Point = std::array<double,2>;
    using Position = std::array<double,3>;
    struct Corner { std::uint32_t id; Point point; };
    struct Triangle {
        std::array<std::uint32_t,3> vertices;
        std::uint32_t face;
        unsigned band=0; // derived station interval in loft, 0 disables it
    };
    struct Mesh {
        std::vector<Position> points;
        std::vector<Triangle> tris;
        std::vector<Point> uv0Corners; // optional cold payload; no seam vertices in topology
    };
    static constexpr std::uint32_t BackFace=1, FrontFace=2;
    static constexpr std::size_t MaxCorners=64;
    static constexpr std::size_t MaxCookedPoints=2048;
    static constexpr double Eps=1.e-8;
    static constexpr double ToRadians=0.017453292519943295;
    std::string id;
    // Optional authoring role (selection / instancing key); empty = none. Not a material or class.
    std::string role;
    Position origin{};
    double depth=1, yawDegrees=0;
    std::vector<Corner> ring;
    bool fineProfile=false; // internal: cap pass of a sweep keeps the 2 mm profile floor (never serialized)
    struct PolarPattern {
        unsigned count=0;
        Point pivot{};
        double phase=0;
        bool operator==(const PolarPattern& v)const{
            return count==v.count&&pivot==v.pivot&&phase==v.phase;
        }
    } polar;
    struct ProfileFinish {
        enum class Mode { Straight, RoundCaps, ArcVertical, ArcHorizontal, Loft, Hollow, Warp, Pierced, Spine, Sweep, SweepLoop, Revolve };
        using Station=std::array<double,5>; // t, x-scale, y-scale, x-offset, y-offset
        using Stamp=std::array<double,5>; // centre XY, radius XY, signed height in metres
        Mode mode=Mode::Straight;
        double amount=0; // metres for RoundCaps, signed degrees for arc
        unsigned steps=0;
        std::vector<Station> stations;
        std::vector<Stamp> stamps;
        std::vector<std::vector<Corner>> holes;
        using Knot=std::array<double,6>; // local XYZ, width scale, height scale, roll degrees
        std::vector<Knot> knots;
        Position guide{};
        using AnnularStation=std::array<double,3>; // normalized t, inner scale, outer scale
        std::vector<AnnularStation> annular;
        struct Radial {
            unsigned samples=0;
            Point pivot{};
            std::vector<std::vector<double>> weights;
            bool operator==(const Radial& v)const{
                return samples==v.samples&&pivot==v.pivot&&weights==v.weights;
            }
        } radial;
        bool operator==(const ProfileFinish& v) const {
            return mode==v.mode&&amount==v.amount&&steps==v.steps&&stations==v.stations&&
                stamps==v.stamps&&annular==v.annular&&radial==v.radial&&equalHoles(holes,v.holes)&&
                knots==v.knots&&guide==v.guide;
        }
    private:
        static bool equalHoles(const std::vector<std::vector<Corner>>& a,
                               const std::vector<std::vector<Corner>>& b){
            if(a.size()!=b.size())return false;
            for(std::size_t i=0;i<a.size();++i){
                if(a[i].size()!=b[i].size())return false;
                for(std::size_t j=0;j<a[i].size();++j)
                    if(a[i][j].id!=b[i][j].id||a[i][j].point!=b[i][j].point)return false;
            }
            return true;
        }
    } finish;

    static double area2(const Point& a,const Point& b,const Point& c) {
        return (b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0]);
    }
    static bool onEdge(const Point& a,const Point& b,const Point& p) {
        return std::abs(area2(a,b,p))<=Eps &&
            p[0]>=std::min(a[0],b[0])-Eps && p[0]<=std::max(a[0],b[0])+Eps &&
            p[1]>=std::min(a[1],b[1])-Eps && p[1]<=std::max(a[1],b[1])+Eps;
    }
    static int sign(double x){return x>Eps?1:x<-Eps?-1:0;}
    static bool crossing(const Point& a,const Point& b,const Point& c,const Point& d) {
        return (sign(area2(a,b,c))*sign(area2(a,b,d))<0 &&
                sign(area2(c,d,a))*sign(area2(c,d,b))<0) ||
            onEdge(a,b,c)||onEdge(a,b,d)||onEdge(c,d,a)||onEdge(c,d,b);
    }
    static void finite(double n,double limit,const char* code) {
        require(std::isfinite(n)&&std::abs(n)<=limit,code);
    }
    void validate() const {
        require(id.size()==43&&id.compare(0,7,"entity:")==0,"BLOCKOUT_ENTITY_ID");
        require(role.size()<=32&&std::all_of(role.begin(),role.end(),[](char c){
            return (c>='a'&&c<='z')||(c>='0'&&c<='9')||c=='-'||c=='_'||c=='.';}),"BLOCKOUT_ROLE");
        for(std::size_t i=7;i<id.size();++i){
            const auto c=id[i];const auto n=i-7;
            require(n==8||n==13||n==18||n==23?c=='-':
                ((c>='0'&&c<='9')||(c>='a'&&c<='f')),"BLOCKOUT_ENTITY_ID");
        }
        for(double x:origin)finite(x,100000.,"BLOCKOUT_ORIGIN");
        finite(depth,1000.,"BLOCKOUT_DEPTH");require(depth>=.02,"BLOCKOUT_DEPTH");
        finite(yawDegrees,360.,"BLOCKOUT_YAW");
        require(ring.size()>=3&&ring.size()<=MaxCorners,"BLOCKOUT_RING_BUDGET");
        const auto n=ring.size();
        std::set<std::uint32_t> ids;
        double sum=0;
        for(std::size_t i=0;i<n;++i){
            const auto& a=ring[i].point;const auto& b=ring[(i+1)%n].point;
            for(double x:a)finite(x,1000.,"BLOCKOUT_CORNER_RANGE");
            require(ring[i].id>=3&&ids.insert(ring[i].id).second,"BLOCKOUT_FACE_ID");
            // Moulding profiles (sweep) need millimetre detail; other modes keep the 1 cm blockout floor.
            require(std::hypot(b[0]-a[0],b[1]-a[1])>=((sweepMode()||fineProfile||finish.mode==ProfileFinish::Mode::Revolve||finish.mode==ProfileFinish::Mode::Spine)?.002:.01),"BLOCKOUT_EDGE_TOO_SHORT");
            require(std::abs(area2(ring[(i+n-1)%n].point,a,b))>Eps,"BLOCKOUT_COLLINEAR_CORNER");
            sum+=a[0]*b[1]-b[0]*a[1];
        }
        for(std::size_t i=0;i<n;++i)for(std::size_t j=i+2;j<n;++j){
            if(i==0&&j+1==n)continue;
            require(!crossing(ring[i].point,ring[(i+1)%n].point,
                ring[j].point,ring[(j+1)%n].point),"BLOCKOUT_SELF_INTERSECTION");
        }
        require(sum>Eps,"BLOCKOUT_CCW_REQUIRED");
    }
    std::vector<Point> insetRing(double amount) const {
        std::vector<Point> result;result.reserve(ring.size());
        auto left=[](const auto& a,const auto& b){
            const auto x=b[0]-a[0],y=b[1]-a[1],l=std::hypot(x,y);
            return Point{-y/l,x/l};
        };
        const auto n=ring.size();
        for(std::size_t i=0;i<n;++i){
            const auto& a=ring[(i+n-1)%n].point;
            const auto& b=ring[i].point;
            const auto& c=ring[(i+1)%n].point;
            require(area2(a,b,c)>Eps,"ANVIL_ROUND_CONVEX_PROFILE_REQUIRED");
            const auto u=left(a,b),v=left(b,c);
            const auto d=1+u[0]*v[0]+u[1]*v[1];
            require(d>.001,"ANVIL_ROUND_CORNER_TOO_SHARP");
            result.push_back({b[0]+amount*(u[0]+v[0])/d,b[1]+amount*(u[1]+v[1])/d});
        }
        // A miter for a short face may travel past a non-adjacent edge.
        // Reject the collapsed shape instead of connecting a flipped strip.
        for(std::size_t i=0;i<n;++i){
            const auto j=(i+1)%n;
            const auto& a=ring[i].point;const auto& b=ring[j].point;
            const auto dx=b[0]-a[0],dy=b[1]-a[1],l=std::hypot(dx,dy);
            require(((result[j][0]-result[i][0])*dx+(result[j][1]-result[i][1])*dy)/l>=.01,
                "ANVIL_ROUND_INSET_COLLAPSED");
            for(const auto& p:result)
                require(area2(a,b,p)/l>=amount-Eps,"ANVIL_ROUND_INSET_COLLAPSED");
        }
        return result;
    }
    std::vector<ProfileFinish::Station> loftLayers()const{
        const auto& keys=finish.stations;
        require(finish.steps>=1&&finish.steps<=8&&keys.size()>=2&&keys.size()<=16&&
            keys.front()[0]==0&&keys.back()[0]==1,"ANVIL_LOFT_STATIONS");
        for(std::size_t i=0;i<keys.size();++i){
            const auto& k=keys[i];
            require(std::isfinite(k[0])&&k[0]>=0&&k[0]<=1&&
                (!i||(k[0]-keys[i-1][0])*depth/finish.steps>=.0005),"ANVIL_LOFT_STATION_T");
            for(unsigned j=1;j<3;++j){
                finite(k[j],10,"ANVIL_LOFT_SCALE");require(k[j]>=.05,"ANVIL_LOFT_SCALE");
            }
            for(unsigned j=3;j<5;++j)finite(k[j],1000,"ANVIL_LOFT_OFFSET");
        }
        if(!finish.radial.samples)for(std::size_t i=0;i<ring.size();++i)
            require(area2(ring[i].point,ring[(i+1)%ring.size()].point,
                ring[(i+2)%ring.size()].point)>Eps,"ANVIL_LOFT_CONVEX_PROFILE_REQUIRED");
        auto slope=[&](std::size_t a,unsigned component){
            auto delta=[&](std::size_t i){
                return (keys[i+1][component]-keys[i][component])/(keys[i+1][0]-keys[i][0]);
            };
            if(a==0)return delta(0);
            if(a+1==keys.size())return delta(a-1);
            const auto before=delta(a-1),after=delta(a);
            if(before*after<=0)return 0.;
            const auto lhs=keys[a][0]-keys[a-1][0],rhs=keys[a+1][0]-keys[a][0];
            return (3*(lhs+rhs))/((2*rhs+lhs)/before+(rhs+2*lhs)/after);
        };
        std::vector<ProfileFinish::Station> result;
        result.reserve((keys.size()-1)*finish.steps+1);
        for(std::size_t i=0;i+1<keys.size();++i){
            const auto& a=keys[i];const auto& b=keys[i+1];const auto h=b[0]-a[0];
            for(unsigned s=0;s<finish.steps;++s){
                const double t=static_cast<double>(s)/finish.steps,t2=t*t,t3=t2*t;
                ProfileFinish::Station point{}; point[0]=a[0]+h*t;
                for(unsigned j=1;j<point.size();++j){
                    const double y=(2*t3-3*t2+1)*a[j]+(t3-2*t2+t)*h*slope(i,j)+
                        (-2*t3+3*t2)*b[j]+(t3-t2)*h*slope(i+1,j);
                    point[j]=std::clamp(y,std::min(a[j],b[j]),std::max(a[j],b[j]));
                }
                result.push_back(point);
            }
        }
        result.push_back(keys.back());return result;
    }

    static double monotoneTangent(double left,double right,double h0,double h1){
        if(left*right<=0)return 0.;
        return (3*(h0+h1))/((2*h1+h0)/left+(h1+2*h0)/right);
    }
    static double boundedHermite(double a,double b,double ma,double mb,double span,double t){
        const auto t2=t*t,t3=t2*t;
        const auto y=(2*t3-3*t2+1)*a+(t3-2*t2+t)*span*ma+
            (-2*t3+3*t2)*b+(t3-t2)*span*mb;
        return std::clamp(y,std::min(a,b),std::max(a,b));
    }
    Mesh radialLoft(const std::vector<ProfileFinish::Station>& frames)const{
        const auto& radial=finish.radial;
        const auto& stations=finish.stations;
        const auto count=ring.size();
        require(radial.samples<=6&&radial.weights.size()==stations.size(),"ANVIL_RADIAL_SHAPE");
        const auto columns=static_cast<std::uint32_t>(radial.samples*count);
        require(columns*frames.size()+2<=MaxCookedPoints,"ANVIL_COOKED_POINT_BUDGET");
        for(auto x:radial.pivot)finite(x,1000.,"ANVIL_RADIAL_PIVOT");
        const double aspect=stations.front()[1]/stations.front()[2];
        for(std::size_t i=0;i<stations.size();++i){
            // Fixed transformed ray directions keep every cut between layers
            // ordered even where one side of a quad uses a diagonal.
            require(std::abs(stations[i][1]/stations[i][2]-aspect)<1.e-7,"ANVIL_RADIAL_ASPECT_DRIFT");
            require(radial.weights[i].size()==count,"ANVIL_RADIAL_SHAPE");
            for(auto w:radial.weights[i])
                require(std::isfinite(w)&&w>=.16&&w<=3.,"ANVIL_RADIAL_WEIGHT");
        }
        std::vector<double> angle(count+1),radius(count);
        const auto& pivot=radial.pivot;
        angle[0]=std::atan2(ring.front().point[1]-pivot[1],ring.front().point[0]-pivot[0]);
        for(std::size_t i=0;i<count;++i){
            const auto& a=ring[i].point;const auto& b=ring[(i+1)%count].point;
            const auto cross=area2(pivot,a,b);
            require(cross>Eps,"ANVIL_RADIAL_PIVOT_NOT_IN_KERNEL");
            const auto dot=(a[0]-pivot[0])*(b[0]-pivot[0])+(a[1]-pivot[1])*(b[1]-pivot[1]);
            const auto span=std::atan2(cross,dot);
            require(span>=.0001&&span<=3.12,"ANVIL_RADIAL_RAY_SPACING");
            angle[i+1]=angle[i]+span;radius[i]=std::hypot(a[0]-pivot[0],a[1]-pivot[1]);
        }
        require(std::abs(angle.back()-angle.front()-360*ToRadians)<1.e-7,"ANVIL_RADIAL_RAY_ORDER");
        auto slope=[&](std::size_t k,std::size_t i){
            auto d=[&](std::size_t at){
                return (radial.weights[at+1][i]-radial.weights[at][i])/(stations[at+1][0]-stations[at][0]);
            };
            if(k==0)return d(0);
            if(k+1==stations.size())return d(k-1);
            return monotoneTangent(d(k-1),d(k),stations[k][0]-stations[k-1][0],stations[k+1][0]-stations[k][0]);
        };
        Mesh mesh;mesh.points.reserve(frames.size()*columns+2);
        mesh.tris.reserve(2*frames.size()*columns);
        const auto c=std::cos(yawDegrees*ToRadians),s=std::sin(yawDegrees*ToRadians);
        auto point=[&](const auto& f,double px,double py){
            const auto x=f[1]*px+f[3],y=f[2]*py+f[4],z=f[0]*depth;
            return Position{origin[0]+c*x+s*z,origin[1]+y,origin[2]-s*x+c*z};
        };
        std::vector<double> length(count),tangent(count);
        for(std::size_t layer=0;layer<frames.size();++layer){
            const auto band=std::min(layer/finish.steps,stations.size()-2);
            const auto h=stations[band+1][0]-stations[band][0];
            const auto t=(frames[layer][0]-stations[band][0])/h;
            for(std::size_t i=0;i<count;++i)
                length[i]=radius[i]*boundedHermite(radial.weights[band][i],radial.weights[band+1][i],
                    slope(band,i),slope(band+1,i),h,t);
            for(std::size_t i=0;i<count;++i){
                const auto prev=(i+count-1)%count,next=(i+1)%count;
                const auto h0=angle[prev+1]-angle[prev],h1=angle[i+1]-angle[i];
                tangent[i]=monotoneTangent((length[i]-length[prev])/h0,
                    (length[next]-length[i])/h1,h0,h1);
            }
            for(std::size_t i=0;i<count;++i){
                const auto next=(i+1)%count;
                const auto h1=angle[i+1]-angle[i];
                for(unsigned sub=0;sub<radial.samples;++sub){
                    const auto u=static_cast<double>(sub)/radial.samples;
                    const auto a=angle[i]+u*h1;
                    const auto d=boundedHermite(length[i],length[next],tangent[i],tangent[next],h1,u);
                    mesh.points.push_back(point(frames[layer],pivot[0]+d*std::cos(a),pivot[1]+d*std::sin(a)));
                }
            }
        }
        const auto back=static_cast<std::uint32_t>(mesh.points.size()),front=back+1;
        const auto last=back-columns;
        mesh.points.push_back(point(frames.front(),pivot[0],pivot[1]));
        mesh.points.push_back(point(frames.back(),pivot[0],pivot[1]));
        for(std::uint32_t i=0;i<columns;++i){
            const auto j=(i+1)%columns;
            mesh.tris.push_back({{back,j,i},BackFace});
            mesh.tris.push_back({{front,last+i,last+j},FrontFace});
            for(std::uint32_t layer=0;layer+1<frames.size();++layer){
                const auto a=layer*columns+i,b=layer*columns+j;
                const auto id=ring[i/radial.samples].id,band=layer/finish.steps+1;
                mesh.tris.push_back({{a,b,b+columns},id,band});
                mesh.tris.push_back({{a,b+columns,a+columns},id,band});
            }
        }
        return mesh;
    }
    Mesh cook(bool uv0=false) const {
        auto prototype=cookSingle(uv0);
        if(!polar.count)return prototype;
        require(polar.count>=2&&polar.count<=24&&prototype.points.size()*polar.count<=MaxCookedPoints,
            "ANVIL_POLAR_BUDGET");
        for(auto x:polar.pivot)finite(x,1000.,"ANVIL_POLAR_PIVOT");
        finite(polar.phase,360.,"ANVIL_POLAR_PHASE");
        Mesh mesh;mesh.points.reserve(prototype.points.size()*polar.count);
        mesh.tris.reserve(prototype.tris.size()*polar.count);
        mesh.uv0Corners.reserve(prototype.uv0Corners.size()*polar.count);
        const auto c=std::cos(yawDegrees*ToRadians),s=std::sin(yawDegrees*ToRadians);
        const auto stride=static_cast<std::uint32_t>(prototype.points.size());
        for(unsigned k=0;k<polar.count;++k){
            const auto theta=(polar.phase+360.*k/polar.count)*ToRadians;
            const auto ct=std::cos(theta),st=std::sin(theta);
            for(const auto& p:prototype.points){
                const auto dx=p[0]-origin[0],dz=p[2]-origin[2];
                const auto u=c*dx-s*dz-polar.pivot[0],v=p[1]-origin[1]-polar.pivot[1];
                const auto z=s*dx+c*dz,x=ct*u-st*v+polar.pivot[0],y=st*u+ct*v+polar.pivot[1];
                mesh.points.push_back({origin[0]+c*x+s*z,origin[1]+y,origin[2]-s*x+c*z});
            }
            for(auto t:prototype.tris){
                for(auto& v:t.vertices)v+=k*stride;
                mesh.tris.push_back(t);
            }
            mesh.uv0Corners.insert(mesh.uv0Corners.end(),prototype.uv0Corners.begin(),prototype.uv0Corners.end());
        }
        return mesh;
    }
    Mesh cookSingle(bool uv0=false) const {
        validate();
        auto n=static_cast<std::uint32_t>(ring.size());
        using Mode=ProfileFinish::Mode;
        require(finish.mode==Mode::Loft||!finish.radial.samples,"ANVIL_RADIAL_REQUIRES_LOFT");
        require(finish.mode==Mode::Warp||finish.mode==Mode::Pierced||finish.mode==Mode::Loft||
                finish.stamps.empty(),"ANVIL_WARP_UNEXPECTED_STAMP");
        require(finish.mode==Mode::Pierced||finish.holes.empty(),"ANVIL_PIERCE_UNEXPECTED_HOLE");
        require(finish.mode==Mode::Loft||finish.stations.empty(),"ANVIL_UNEXPECTED_LOFT_STATIONS");
        require(finish.mode==Mode::Hollow||finish.annular.empty(),"ANVIL_UNEXPECTED_ANNULAR_STATIONS");
        require(finish.mode==Mode::Spine||sweepMode()||(finish.knots.empty()&&finish.guide==Position{}),"ANVIL_UNEXPECTED_SPINE");
        if(finish.mode==Mode::Spine)return spine(uv0);
        if(sweepMode())return sweep();
        if(finish.mode==Mode::Revolve)return revolve();
        if(finish.mode==Mode::Warp)return warped();
        if(finish.mode==Mode::Pierced)return pierced();
        if(finish.mode==Mode::Hollow)return hollow();
        const bool round=finish.mode==Mode::RoundCaps;
        const bool arc=finish.mode==Mode::ArcVertical||finish.mode==Mode::ArcHorizontal;
        const bool vertical=finish.mode==Mode::ArcVertical;
        const bool loft=finish.mode==Mode::Loft;
        std::vector<Point> contact;
        std::vector<ProfileFinish::Station> frames;
        unsigned layers=2;
        if(round){
            finite(finish.amount,1000.,"ANVIL_ROUND_RADIUS");
            require(finish.amount>=.005&&2*finish.amount+.01<=depth,"ANVIL_ROUND_RADIUS");
            require(finish.steps>=1&&finish.steps<=8,"ANVIL_ROUND_STEPS");
            layers=2*(finish.steps+1);
            contact=insetRing(finish.amount);
        }else if(arc){
            finite(finish.amount,180.,"ANVIL_ARC_ANGLE");
            require(std::abs(finish.amount)>=5&&finish.steps>=2&&finish.steps<=32&&
                std::abs(finish.amount)/finish.steps<=15,"ANVIL_ARC_ANGLE_OR_STEPS");
            layers=finish.steps+1;
        }else if(loft){
            require(finish.amount==0,"ANVIL_LOFT_UNEXPECTED_AMOUNT");
            frames=loftLayers();layers=static_cast<unsigned>(frames.size());
            if(finish.radial.samples){
                require(finish.stamps.empty(),"ANVIL_LOFT_FRONT_RADIAL_UNSUPPORTED");
                return radialLoft(frames);
            }
        }else require(finish.mode==Mode::Straight&&finish.amount==0&&finish.steps==0,"ANVIL_FINISH_INVALID");
        require(std::size_t(layers)*n<=MaxCookedPoints,"ANVIL_COOKED_POINT_BUDGET");
        Mesh mesh;mesh.points.reserve(layers*n);mesh.tris.reserve(2*(layers-1)*n+2*(n-2));
        std::vector<std::uint32_t> cap;cap.reserve(n);
        const double r=yawDegrees*ToRadians,c=std::cos(r),s=std::sin(r);
        const double turn=arc?std::abs(finish.amount)*ToRadians:0;
        const double sign=finish.amount<0?-1.:1.;
        const double curveRadius=arc?depth/turn:0;
        for(unsigned layer=0;layer<layers;++layer){
            const double t=static_cast<double>(layer)/(layers-1);
            const double ac=arc?std::cos(t*turn):1,as=arc?std::sin(t*turn):0;
            double distance=loft?frames[layer][0]*depth:t*depth,insetFactor=0;
            if(round){
                const bool back=layer<=finish.steps;
                const unsigned step=back?layer:layers-1-layer;
                const auto phase=90.*ToRadians*step/finish.steps;
                distance=finish.amount*(1-std::cos(phase));
                if(!back)distance=depth-distance;
                insetFactor=1-std::sin(phase);
            }
            for(std::uint32_t i=0;i<n;++i){
                const auto& p=ring[i].point;
                double x=p[0], y=p[1],z=distance;
                if(round){
                    x+=(contact[i][0]-x)*insetFactor;
                    y+=(contact[i][1]-y)*insetFactor;
                }else if(arc){
                    double& axis=vertical?y:x;
                    const double inner=curveRadius-sign*axis;
                    require(inner>=.02,"ANVIL_ARC_PROFILE_CROSSES_AXIS");
                    axis=sign*(curveRadius-ac*inner);
                    z=as*inner;
                }else if(loft){
                    x=frames[layer][1]*x+frames[layer][3];
                    y=frames[layer][2]*y+frames[layer][4];
                }
                mesh.points.push_back({origin[0]+c*x+s*z,origin[1]+y,origin[2]-s*x+c*z});
                if(!layer)cap.push_back(i);
            }
        }
        auto triangle=[&](std::uint32_t a,std::uint32_t b,std::uint32_t c,std::uint32_t face,unsigned band=0){
            mesh.tris.push_back({{a,b,c},face,band});
        };
        auto pair=[&](std::uint32_t a,std::uint32_t b,std::uint32_t c){
            const auto far=(layers-1)*n;
            triangle(c,b,a,BackFace);triangle(a+far,b+far,c+far,FrontFace);
        };
        // Ear clipping with deterministic input order. No convex fan across a
        // recess/open arch. Complexity is bounded by the small contour cap.
        while(cap.size()>3){
            bool found=false;const auto k=cap.size();
            for(std::size_t i=0;i<k;++i){
                const auto ia=cap[(i+k-1)%k],ib=cap[i],ic=cap[(i+1)%k];
                const auto& a=ring[ia].point;const auto& b=ring[ib].point;const auto& c=ring[ic].point;
                if(area2(a,b,c)<=Eps)continue;
                bool inside=false;
                for(auto j:cap)if(j!=ia&&j!=ib&&j!=ic){
                    const auto& p=ring[j].point;
                    if(area2(a,b,p)>=-Eps&&area2(b,c,p)>=-Eps&&area2(c,a,p)>=-Eps){inside=true;break;}
                }
                if(inside)continue;
                pair(ia,ib,ic);cap.erase(cap.begin()+i);found=true;break;
            }
            require(found,"BLOCKOUT_TRIANGULATION");
        }
        require(area2(ring[cap[0]].point,ring[cap[1]].point,ring[cap[2]].point)>Eps,"BLOCKOUT_TRIANGULATION");
        pair(cap[0],cap[1],cap[2]);
        for(unsigned i=0;i+1<layers;++i)for(std::uint32_t a=0;a<n;++a){
            const auto b=(a+1)%n;const auto f=ring[a].id;
            const auto base=i*n;
            const auto band=loft?i/finish.steps+1:0;
            triangle(base+a,base+b,base+b+n,f,band);triangle(base+a,base+b+n,base+a+n,f,band);
        }
        if(loft&&!finish.stamps.empty())return warpMesh(std::move(mesh),1,true);
        return mesh;
    }
    bool sweepMode()const{return finish.mode==ProfileFinish::Mode::Sweep||finish.mode==ProfileFinish::Mode::SweepLoop;}
    // Profile swept along a polyline with mitred joints (open: perpendicular capped ends; loop: closed frame, no caps).
    // knots rows reuse the spine format [x,y,z,widthScale,heightScale,rollDegrees] (scales/roll constant per segment
    // are not supported: they must be 1,1,0). guide = profile +Y direction, constant for the whole path.
    Mesh sweep()const{
        const auto& keys=finish.knots;const bool loop=finish.mode==ProfileFinish::Mode::SweepLoop;
        const auto n=static_cast<unsigned>(ring.size()),m=static_cast<unsigned>(keys.size());
        require(m>=(loop?3u:2u)&&m<=16&&finish.steps==1&&finish.amount==0,"ANVIL_SWEEP_BUDGET");
        require(m*n<=MaxCookedPoints,"ANVIL_COOKED_POINT_BUDGET");
        auto plus=[](Position a,const Position& b){for(unsigned j=0;j<3;++j)a[j]+=b[j];return a;};
        auto mul=[](Position a,double w){for(auto& x:a)x*=w;return a;};
        auto sub=[&](const Position& a,const Position& b){return plus(a,mul(b,-1));};
        auto dot=[](const Position& a,const Position& b){return a[0]*b[0]+a[1]*b[1]+a[2]*b[2];};
        auto cross=[](const Position& a,const Position& b){return Position{
            a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]};};
        auto unit=[&](const Position& a,const char* reason){const auto d=dot(a,a);
            require(d>1.e-12&&std::isfinite(d),reason);return mul(a,1./std::sqrt(d));};
        std::vector<Position> p;
        for(const auto& k:keys){
            for(unsigned j=0;j<3;++j)finite(k[j],100.,"ANVIL_SPINE_POINT");
            require(k[3]==1&&k[4]==1&&k[5]==0,"ANVIL_SWEEP_KNOT_SCALE_ROLL_UNSUPPORTED");
            p.push_back(mul({k[0],k[1],k[2]},depth));
        }
        for(auto x:finish.guide)finite(x,1.,"ANVIL_SPINE_GUIDE");
        const auto up=unit(finish.guide,"ANVIL_SPINE_GUIDE");
        const unsigned segs=loop?m:m-1;std::vector<Position> d(segs);
        for(unsigned i=0;i<segs;++i){const auto e=sub(p[(i+1)%m],p[i]);
            require(std::sqrt(dot(e,e))>=.005,"ANVIL_SPINE_SEGMENT_SHORT");d[i]=unit(e,"ANVIL_SPINE_SEGMENT_SHORT");
            require(std::abs(dot(d[i],up))<.999,"ANVIL_SPINE_GUIDE_PARALLEL");}
        const auto co=std::cos(yawDegrees*ToRadians),si=std::sin(yawDegrees*ToRadians);
        Mesh mesh;mesh.points.reserve(m*n);
        for(unsigned l=0;l<m;++l){
            const bool end=!loop&&(l==0||l+1==m);
            const auto in=loop?d[(l+segs-1)%segs]:d[l?l-1:0],out=loop?d[l%segs]:d[std::min(l,segs-1)];
            // incoming segment frame; profile point placed on the mitre plane (normal = in+out bisector)
            const auto x=unit(cross(up,in),"ANVIL_SPINE_GUIDE_PARALLEL"),y=cross(in,x);
            const auto t=end?(l==0?out:in):unit(plus(in,out),"ANVIL_SWEEP_REVERSAL");
            const auto c=dot(in,t);require(c>.25,"ANVIL_SWEEP_MITRE_TOO_SHARP");   // mitre stretch <= 4x
            for(const auto& q:ring){
                auto v=plus(mul(x,q.point[0]),mul(y,q.point[1]));
                if(!end)v=sub(v,mul(in,dot(v,t)/c));
                v=plus(p[l],v);
                mesh.points.push_back({origin[0]+co*v[0]+si*v[2],origin[1]+v[1],origin[2]-si*v[0]+co*v[2]});
            }
        }
        if(!loop){
            auto flat=*this;flat.finish={};flat.fineProfile=true;
            for(auto tri:flat.cookSingle().tris){
                if(tri.face==FrontFace)for(auto& v:tri.vertices)v+=n*(m-2);
                if(tri.face==BackFace||tri.face==FrontFace)mesh.tris.push_back(tri);
            }
        }
        for(unsigned l=0;l<segs;++l)for(unsigned j=0;j<n;++j){
            const auto a=l*n+j,b=l*n+(j+1)%n,a2=((l+1)%m)*n+j,b2=((l+1)%m)*n+(j+1)%n,id=ring[j].id;
            mesh.tris.push_back({{a,b,b2},id,l+1});mesh.tris.push_back({{a,b2,a2},id,l+1});
        }
        for(const auto& tri:mesh.tris){
            const auto& a=mesh.points[tri.vertices[0]];
            const auto v=cross(sub(mesh.points[tri.vertices[1]],a),sub(mesh.points[tri.vertices[2]],a));
            require(dot(v,v)>1.e-18,"ANVIL_SPINE_DEGENERATE_TRIANGLE");
        }
        return mesh;
    }
    // Lathe: closed CCW profile in the local (radius, height) half-plane revolved 360 deg about local +Y through origin.
    // steps = angular segments (8..64). Profile radius must be >= 1 mm (no axis singularity); depth unused (must be 1).
    Mesh revolve()const{
        const auto n=static_cast<unsigned>(ring.size()),seg=finish.steps;
        require(seg>=8&&seg<=64&&finish.amount==0&&depth==1,"ANVIL_REVOLVE_BUDGET");
        require(n*seg<=MaxCookedPoints,"ANVIL_COOKED_POINT_BUDGET");
        for(const auto& q:ring)require(q.point[0]>=.001,"ANVIL_REVOLVE_AXIS");
        const auto co=std::cos(yawDegrees*ToRadians),si=std::sin(yawDegrees*ToRadians);
        Mesh mesh;mesh.points.reserve(n*seg);mesh.tris.reserve(2*n*seg);
        for(unsigned k=0;k<seg;++k){
            const double th=2*3.141592653589793*k/seg,c=std::cos(th),s=std::sin(th);
            for(const auto& q:ring){const double x=q.point[0]*c,z=-q.point[0]*s,y=q.point[1];
                mesh.points.push_back({origin[0]+co*x+si*z,origin[1]+y,origin[2]-si*x+co*z});}
        }
        for(unsigned k=0;k<seg;++k)for(unsigned j=0;j<n;++j){
            const auto a=k*n+j,b=k*n+(j+1)%n,a2=((k+1)%seg)*n+j,b2=((k+1)%seg)*n+(j+1)%n;
            mesh.tris.push_back({{a,a2,b2},ring[j].id,0});mesh.tris.push_back({{a,b2,b},ring[j].id,0});
        }
        return mesh;
    }
    Mesh spine(bool uv0=false)const{
        const auto& keys=finish.knots;
        const auto n=static_cast<unsigned>(ring.size()),steps=finish.steps;
        require(keys.size()>=2&&keys.size()<=16&&steps>=2&&steps<=8&&finish.amount==0,
                "ANVIL_SPINE_BUDGET");
        const auto layers=static_cast<unsigned>((keys.size()-1)*steps+1);
        require(layers*n<=MaxCookedPoints,"ANVIL_COOKED_POINT_BUDGET");
        auto plus=[](Position a,const Position& b){for(unsigned j=0;j<3;++j)a[j]+=b[j];return a;};
        auto mul=[](Position a,double w){for(auto& x:a)x*=w;return a;};
        auto sub=[&](const Position& a,const Position& b){return plus(a,mul(b,-1));};
        auto dot=[](const Position& a,const Position& b){return a[0]*b[0]+a[1]*b[1]+a[2]*b[2];};
        auto cross=[](const Position& a,const Position& b){return Position{
            a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]};};
        auto unit=[&](const Position& a,const char* reason){const auto d=dot(a,a);
            require(d>1.e-12&&std::isfinite(d),reason);return mul(a,1./std::sqrt(d));};
        std::vector<Position> p,segment,tangent;
        std::vector<double> lengths;
        for(const auto& k:keys){
            for(unsigned j=0;j<3;++j)finite(k[j],100.,"ANVIL_SPINE_POINT");
            for(unsigned j=3;j<5;++j)require(std::isfinite(k[j])&&k[j]>=.025&&k[j]<=8.,"ANVIL_SPINE_SCALE");
            finite(k[5],360.,"ANVIL_SPINE_ROLL");
            p.push_back(mul({k[0],k[1],k[2]},depth));
            if(p.size()>1){const auto d=sub(p.back(),p[p.size()-2]);const auto length=std::sqrt(dot(d,d));
                require(length>=.005,"ANVIL_SPINE_SEGMENT_SHORT");
                lengths.push_back(length);segment.push_back(mul(d,1./length));}
        }
        for(auto x:finish.guide)finite(x,1.,"ANVIL_SPINE_GUIDE");
        const auto up=unit(finish.guide,"ANVIL_SPINE_GUIDE");
        tangent.push_back(segment.front());
        for(unsigned j=1;j<segment.size();++j){
            require(dot(segment[j-1],segment[j])>-.70,"ANVIL_SPINE_REVERSAL");
            tangent.push_back(unit(plus(segment[j-1],segment[j]),"ANVIL_SPINE_REVERSAL"));
        }
        tangent.push_back(segment.back());
        Position frameX{},lastT{};
        const auto co=std::cos(yawDegrees*ToRadians),si=std::sin(yawDegrees*ToRadians);
        Mesh mesh;mesh.points.reserve(layers*n);mesh.tris.reserve(2*(layers-1)*n+2*(n-2));
        std::vector<double> arclength(uv0?layers:0,0.);
        Position previousCentre{};
        for(unsigned l=0;l<layers;++l){
            const auto i=std::min<unsigned>(l/steps,static_cast<unsigned>(keys.size()-2));
            const double t=double(l-i*steps)/steps,t2=t*t,t3=t2*t;
            const auto delta=sub(p[i+1],p[i]);
            const auto v0=mul(tangent[i],lengths[i]),v1=mul(tangent[i+1],lengths[i]);
            const auto center=plus(p[i],plus(mul(delta,3*t2-2*t3),
                plus(mul(v0,t3-2*t2+t),mul(v1,t3-t2))));
            if(uv0){
                if(l){
                    const auto d=sub(center,previousCentre);
                    arclength[l]=arclength[l-1]+std::sqrt(dot(d,d));
                }
                previousCentre=center;
            }
            const auto deriv=plus(mul(delta,6*t-6*t2),plus(mul(v0,3*t2-4*t+1),mul(v1,3*t2-2*t)));
            const auto z=unit(deriv,"ANVIL_SPINE_TANGENT");
            if(!l)frameX=unit(cross(up,z),"ANVIL_SPINE_GUIDE_PARALLEL");
            else {
                const auto d=dot(lastT,z);
                require(d>-.90,"ANVIL_SPINE_FRAME_REVERSAL");
                const auto axis=cross(lastT,z),first=cross(axis,frameX);
                frameX=unit(plus(frameX,plus(first,mul(cross(axis,first),1./(1+d)))),"ANVIL_SPINE_FRAME");
            }
            lastT=z;
            const auto y=cross(z,frameX);
            auto mix=[&](unsigned j){return keys[i][j]+t*(keys[i+1][j]-keys[i][j]);};
            const auto roll=mix(5)*ToRadians,wr=mix(3),hr=mix(4);
            const auto U=plus(mul(frameX,std::cos(roll)),mul(y,std::sin(roll)));
            const auto V=plus(mul(y,std::cos(roll)),mul(frameX,-std::sin(roll)));
            for(const auto& q:ring){const auto v=plus(center,plus(mul(U,q.point[0]*wr),mul(V,q.point[1]*hr)));
                mesh.points.push_back({origin[0]+co*v[0]+si*v[2],origin[1]+v[1],origin[2]-si*v[0]+co*v[2]});}
        }
        auto flat=*this;flat.finish={};flat.fineProfile=true;
        for(auto tri:flat.cookSingle().tris){
            if(tri.face==FrontFace)for(auto& v:tri.vertices)v+=n*(layers-2);
            if(tri.face==BackFace||tri.face==FrontFace)mesh.tris.push_back(tri);
        }
        for(unsigned l=0;l+1<layers;++l)for(unsigned j=0;j<n;++j){
            const auto a=l*n+j,b=l*n+(j+1)%n,id=ring[j].id,band=l/steps+1;
            mesh.tris.push_back({{a,b,b+n},id,band});mesh.tris.push_back({{a,b+n,a+n},id,band});
        }
        for(const auto& tri:mesh.tris){
            const auto& a=mesh.points[tri.vertices[0]];
            const auto v=cross(sub(mesh.points[tri.vertices[1]],a),sub(mesh.points[tri.vertices[2]],a));
            require(dot(v,v)>1.e-18,"ANVIL_SPINE_DEGENERATE_TRIANGLE");
        }
        if(uv0){
            std::vector<double> perimeter(n+1,0.);
            auto lo=ring.front().point,hi=lo;
            for(unsigned i=0;i<n;++i){
                const auto& a=ring[i].point;const auto& b=ring[(i+1)%n].point;
                perimeter[i+1]=perimeter[i]+std::hypot(b[0]-a[0],b[1]-a[1]);
                for(unsigned j=0;j<2;++j){lo[j]=std::min(lo[j],a[j]);hi[j]=std::max(hi[j],a[j]);}
            }
            require(perimeter.back()>Eps&&arclength.back()>Eps&&hi[0]-lo[0]>Eps&&hi[1]-lo[1]>Eps,
                "ANVIL_SPINE_CHART_EMPTY");
            mesh.uv0Corners.reserve(3*mesh.tris.size());
            for(const auto& tri:mesh.tris)
                for(auto idx:tri.vertices){
                    const auto col=idx%n;
                    if(tri.face==BackFace||tri.face==FrontFace){
                        const auto& a=ring[col].point;
                        auto u=(a[0]-lo[0])/(hi[0]-lo[0]);
                        if(tri.face==BackFace)u=1.-u;
                        mesh.uv0Corners.push_back({u,(a[1]-lo[1])/(hi[1]-lo[1])});
                    }else{
                        const unsigned seamCol=col==0&&tri.face==ring.back().id?n:col;
                        mesh.uv0Corners.push_back({perimeter[seamCol]/perimeter.back(),
                                                   arclength[idx/n]/arclength.back()});
                    }
                }
        }
        return mesh;
    }
    Mesh warped()const{
        require(finish.steps>=1&&finish.steps<=3&&finish.amount==0&&
            !finish.stamps.empty()&&finish.stamps.size()<=8,"ANVIL_WARP_BUDGET");
        auto base=*this;base.finish={};
        return warpMesh(base.cookSingle(),finish.steps);
    }
    Mesh warpMesh(Mesh mesh,unsigned subdivisions,bool frontOnly=false)const{
        double peak=0;
        for(const auto& f:finish.stamps){
            for(unsigned i=0;i<4;++i)finite(f[i],1000.,"ANVIL_WARP_STAMP");
            require(f[2]>=.03&&f[3]>=.03,"ANVIL_WARP_RADIUS");
            finite(f[4],.50,"ANVIL_WARP_STAMP");peak+=std::abs(f[4]);
        }
        require(peak<=(frontOnly?.28*depth:.65),"ANVIL_WARP_HEIGHT_BUDGET");
        for(unsigned pass=0;pass<subdivisions;++pass){
            // Shared edges use the same sample on both incident triangles.
            // Materials and authoring face IDs do not depend on subdivision.
            std::map<std::pair<std::uint32_t,std::uint32_t>,std::uint32_t> mids;
            std::vector<Triangle> refined;
            refined.reserve(mesh.tris.size()*4);
            auto mid=[&](auto a,auto b){
                auto key=std::make_pair(std::min(a,b),std::max(a,b));
                const auto v=mids.find(key);
                if(v!=mids.end())return v->second;
                require(mesh.points.size()<MaxCookedPoints,"ANVIL_COOKED_POINT_BUDGET");
                const auto i=static_cast<std::uint32_t>(mesh.points.size());
                const auto& p=mesh.points[a];const auto& q=mesh.points[b];
                const Position centre{(p[0]+q[0])*.5,(p[1]+q[1])*.5,(p[2]+q[2])*.5};
                mesh.points.push_back(centre);
                mids.emplace(key,i);
                return i;
            };
            for(const auto& t:mesh.tris){
                const auto a=t.vertices[0],b=t.vertices[1],c=t.vertices[2];
                const auto x=mid(a,b),y=mid(b,c),z=mid(c,a);
                refined.push_back({{a,x,z},t.face});refined.push_back({{x,b,y},t.face});
                refined.push_back({{z,y,c},t.face});refined.push_back({{x,y,z},t.face});
            }
            mesh.tris=std::move(refined);
        }
        const auto c=std::cos(yawDegrees*ToRadians),s=std::sin(yawDegrees*ToRadians);
        for(auto& p:mesh.points){
            const auto x=c*(p[0]-origin[0])-s*(p[2]-origin[2]),y=p[1]-origin[1];
            double rise=0;
            for(const auto& f:finish.stamps){
                const auto dx=(x-f[0])/f[2],dy=(y-f[1])/f[3];
                const auto strength=std::max(0.,1-dx*dx-dy*dy);
                rise+=f[4]*strength*strength;
            }
            if(frontOnly){
                // Keep the back and silhouette plane unchanged. The .28*depth
                // bound and maximum smoothstep slope preserve depth order.
                const auto localZ=s*(p[0]-origin[0])+c*(p[2]-origin[2]);
                const auto t=std::clamp((localZ/depth-.55)/.45,0.,1.);
                rise*=t*t*(3.-2.*t);
            }
            // The projection of the profile and existing wheel cutouts stays put.
            p[0]+=s*rise;p[2]+=c*rise;
        }
        return mesh;
    }
    Mesh pierced()const{
#ifndef SOLUM_ANVIL_HAS_POLY2TRI
        require(false,"ANVIL_PIERCE_BACKEND_UNAVAILABLE");
        return {};
#else
        require(!finish.holes.empty()&&finish.holes.size()<=8&&finish.steps<=2&&
                finish.stamps.size()<=8&&finish.amount==0,"ANVIL_PIERCE_BUDGET");
        auto inside=[](const Point& p,const std::vector<Corner>& loop){
            bool hit=false;
            for(std::size_t i=0,j=loop.size()-1;i<loop.size();j=i++){
                const auto& a=loop[j].point;const auto& b=loop[i].point;
                if(onEdge(a,b,p))return false;
                if((a[1]>p[1])!=(b[1]>p[1])&&
                   p[0]<(b[0]-a[0])*(p[1]-a[1])/(b[1]-a[1])+a[0])hit=!hit;
            }
            return hit;
        };
        auto checkEdges=[](const auto& a,const auto& b){
            for(std::size_t i=0;i<a.size();++i)for(std::size_t j=0;j<b.size();++j)
                require(!crossing(a[i].point,a[(i+1)%a.size()].point,
                                  b[j].point,b[(j+1)%b.size()].point),"ANVIL_PIERCE_LOOP_COLLISION");
        };
        std::set<std::uint32_t> ids;
        for(const auto& c:ring)ids.insert(c.id);
        std::size_t total=ring.size();
        for(std::size_t i=0;i<finish.holes.size();++i){
            const auto& h=finish.holes[i];
            BlockoutPrism cut;cut.id=id;cut.ring=h;cut.validate();
            total+=h.size();
            require(total<=120,"ANVIL_PIERCE_BUDGET");
            for(const auto& c:h){
                require(ids.insert(c.id).second,"ANVIL_PIERCE_FACE_ID_COLLISION");
                require(inside(c.point,ring),"ANVIL_PIERCE_OUTSIDE");
            }
            checkEdges(ring,h);
            for(std::size_t j=0;j<i;++j){
                const auto& other=finish.holes[j];checkEdges(other,h);
                require(!inside(h.front().point,other)&&!inside(other.front().point,h),
                        "ANVIL_PIERCE_NESTED_HOLE");
            }
        }
        std::vector<p2t::Point> points;points.reserve(total);
        std::vector<Corner> corners;corners.reserve(total);
        std::vector<std::vector<p2t::Point*>> loops;
        double expectedArea=0;
        auto append=[&](const auto& loop,bool hole){
            std::vector<p2t::Point*> ptrs;
            for(std::size_t i=0;i<loop.size();++i){
                const auto& a=loop[i];const auto& b=loop[(i+1)%loop.size()];
                expectedArea+=(hole?-1:1)*(a.point[0]*b.point[1]-a.point[1]*b.point[0]);
                corners.push_back(a);points.emplace_back(a.point[0],a.point[1]);ptrs.push_back(&points.back());
            }
            loops.push_back(std::move(ptrs));
        };
        append(ring,false);for(const auto& h:finish.holes)append(h,true);
        Mesh mesh;
        const auto n=static_cast<std::uint32_t>(total);
        const auto c=std::cos(yawDegrees*ToRadians),s=std::sin(yawDegrees*ToRadians);
        for(auto z:{0.,depth})for(const auto& p:corners)
            mesh.points.push_back({origin[0]+c*p.point[0]+s*z,origin[1]+p.point[1],origin[2]-s*p.point[0]+c*z});
        std::map<const p2t::Point*,std::uint32_t> index;
        for(std::uint32_t i=0;i<n;++i)index.emplace(&points[i],i);
        auto tri=[&](auto a,auto b,auto c,auto id){mesh.tris.push_back({{a,b,c},id});};
        double area=0;
        try{
            p2t::CDT t(loops.front());
            for(std::size_t i=1;i<loops.size();++i)t.AddHole(loops[i]);
            t.Triangulate();
            const auto result=t.GetTriangles();
            require(result.size()==total+2*finish.holes.size()-2,"ANVIL_PIERCE_TRIANGLE_COUNT");
            for(auto* face:result){
                auto a=index.at(face->GetPoint(0)),b=index.at(face->GetPoint(1)),c=index.at(face->GetPoint(2));
                const auto d=area2(corners[a].point,corners[b].point,corners[c].point);
                require(std::abs(d)>Eps,"ANVIL_PIERCE_DEGENERATE_CAP");
                if(d<0)std::swap(b,c);
                area+=std::abs(d);
                tri(c,b,a,BackFace);tri(a+n,b+n,c+n,FrontFace);
            }
        }catch(const ContractError&){throw;}
        catch(const std::exception&){throw ContractError("ANVIL_PIERCE_TRIANGULATION");}
        require(expectedArea>Eps&&std::abs(area-expectedArea)<=Eps*std::max(1.,expectedArea),
                "ANVIL_PIERCE_CAP_AREA");
        std::uint32_t base=0;
        for(std::size_t j=0;j<loops.size();++j){
            const auto len=static_cast<std::uint32_t>(loops[j].size());
            for(std::uint32_t i=0;i<len;++i){
                const auto a=base+i,b=base+(i+1)%len,id=corners[a].id;
                if(j==0){tri(a,b,b+n,id);tri(a,b+n,a+n,id);}
                else {tri(b,a,a+n,id);tri(b,a+n,b+n,id);}
            }
            base+=len;
        }
        std::map<std::pair<std::uint32_t,std::uint32_t>,std::pair<unsigned,int>> edges;
        for(const auto& t:mesh.tris)for(unsigned j=0;j<3;++j){
            const auto a=t.vertices[j],b=t.vertices[(j+1)%3];
            auto& edge=edges[{std::min(a,b),std::max(a,b)}];
            ++edge.first;edge.second+=a<b?1:-1;
        }
        for(const auto& e:edges)
            require(e.second.first==2&&e.second.second==0,"ANVIL_PIERCE_OPEN_MESH");
        return warpMesh(std::move(mesh),finish.steps);
#endif
    }
    Mesh hollow()const{
        constexpr std::uint32_t InnerGroup=1u<<31;
        require(finish.steps==1&&finish.stations.empty()&&std::isfinite(finish.amount)&&
            finish.amount>=.1&&finish.amount<=.94,"ANVIL_HOLLOW_RATIO");
        const auto n=static_cast<std::uint32_t>(ring.size());
        const auto r=yawDegrees*ToRadians,c=std::cos(r),s=std::sin(r);
        const auto& custom=finish.annular;
        const std::vector<ProfileFinish::AnnularStation> fallback{{0.,finish.amount,1.},{1.,finish.amount,1.}};
        const auto& layers=custom.empty()?fallback:custom;
        require(layers.size()>=2&&layers.size()<=12&&layers.front()[0]==0.&&layers.back()[0]==1.&&
            2*n*layers.size()<=MaxCookedPoints,"ANVIL_ANNULAR_STATIONS");
        for(std::size_t i=0;i<layers.size();++i){
            const auto& r=layers[i];
            require(std::isfinite(r[0])&&std::isfinite(r[1])&&std::isfinite(r[2])&&
                    r[1]>=.06&&r[2]<=2.&&r[2]-r[1]>=.025&&
                    (!i||(r[0]-layers[i-1][0])*depth>=.0005),"ANVIL_ANNULAR_STATION_RANGE");
        }
        Mesh mesh;mesh.points.reserve(2*n*layers.size());mesh.tris.reserve(4*n*layers.size());
        for(std::uint32_t i=0;i<n;++i){
            require(ring[i].id<InnerGroup,"ANVIL_HOLLOW_FACE_ID_RANGE");
            require(area2(ring[i].point,ring[(i+1)%n].point,ring[(i+2)%n].point)>Eps&&
                area2(ring[i].point,ring[(i+1)%n].point,{0,0})>Eps,"ANVIL_HOLLOW_CONVEX_AROUND_ORIGIN");
        }
        for(const auto& station:layers)for(auto scale:{station[2],station[1]})for(const auto& k:ring){
            const auto z=station[0]*depth,x=k.point[0]*scale,y=k.point[1]*scale;
            mesh.points.push_back({origin[0]+c*x+s*z,origin[1]+y,origin[2]-s*x+c*z});
        }
        auto quad=[&](std::uint32_t a,std::uint32_t b,std::uint32_t c,std::uint32_t d,std::uint32_t f){
            mesh.tris.push_back({{a,b,c},f});mesh.tris.push_back({{a,c,d},f});
        };
        for(std::uint32_t a=0;a<n;++a){
            const auto b=(a+1)%n,f=ring[a].id;
            const auto last=static_cast<std::uint32_t>((layers.size()-1)*2*n);
            quad(a,a+n,b+n,b,BackFace);
            quad(last+a,last+b,last+b+n,last+a+n,FrontFace);
            for(std::uint32_t layer=0;layer+1<layers.size();++layer){
                const auto base=layer*2*n;
                quad(base+a,base+b,base+b+2*n,base+a+2*n,f);
                quad(base+a+n,base+a+3*n,base+b+3*n,base+b+n,InnerGroup|f);
            }
        }
        return mesh;
    }
};
} // namespace solum::creator
