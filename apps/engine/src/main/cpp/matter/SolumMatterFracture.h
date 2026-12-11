#pragma once
#include "SolumMatterCore.h"
#include <vector>
#include <algorithm>
#include <cstdint>

namespace solum::matter::fracture {
constexpr unsigned kMaxPieces=24,kMaxCorners=32;
constexpr unsigned kMaxRenderVertices=kMaxPieces*(4*kMaxCorners-4)*3;
struct Point{double x=0,y=0;};
using Polygon=std::vector<Point>;
enum class Pattern:unsigned{Radial=0,Granular=1,Fibrous=2};
enum class Support:unsigned{Perimeter=0,Base=1};
struct Profile{
    double density,thickness,threshold_j,grain_y_metric;
    Pattern pattern;Support support;
};
inline constexpr Profile examples[3]={
    {2500,.008,15,1,Pattern::Radial,Support::Perimeter},
    {2400,.080,90,1,Pattern::Granular,Support::Perimeter},
    {650,.024,45,.035,Pattern::Fibrous,Support::Base}
}; // Authored gameplay approximations, NOT measured certified substances.
struct Piece{Polygon polygon;Point centroid;double area=0,mass=0;bool supported=false;};
inline void validate(const Profile&p,double width,double height){
    require(std::isfinite(p.density)&&p.density>0&&p.density<=1e5&&std::isfinite(p.thickness)&&p.thickness>=.002&&p.thickness<=.3,
        "FRACTURE_MASS_PARAMETERS");
    require(std::isfinite(p.threshold_j)&&p.threshold_j>0&&std::isfinite(p.grain_y_metric)&&p.grain_y_metric>=.01&&p.grain_y_metric<=1,
        "FRACTURE_FAILURE_PARAMETERS");
    require(unsigned(p.pattern)<=2&&unsigned(p.support)<=1&&std::isfinite(width)&&std::isfinite(height)
        &&width>=.25&&width<=4&&height>=.25&&height<=4,"FRACTURE_SLAB_SCOPE");
}
inline Polygon clip(const Polygon& input,double nx,double ny,double offset){
    Polygon out;out.reserve(input.size()+1);
    for(size_t i=0;i<input.size();i++){
        Point a=input[i],b=input[(i+1)%input.size()];
        double da=nx*a.x+ny*a.y-offset,db=nx*b.x+ny*b.y-offset;
        if(da<=0)out.push_back(a);
        if((da<0&&db>0)||(da>0&&db<0)){
            double t=da/(da-db);out.push_back({a.x+t*(b.x-a.x),a.y+t*(b.y-a.y)});
        }
    }
    // Remove numerically duplicate corners, without changing boundaries/coverage.
    Polygon clean;for(auto q:out)if(clean.empty()||std::hypot(q.x-clean.back().x,q.y-clean.back().y)>1e-9)clean.push_back(q);
    if(clean.size()>1&&std::hypot(clean.front().x-clean.back().x,clean.front().y-clean.back().y)<1e-9)clean.pop_back();
    return clean;
}
inline Piece describe(Polygon polygon,const Profile&p,double width,double height){
    Piece piece;piece.polygon=std::move(polygon);double twice=0,cx=0,cy=0;
    for(size_t i=0;i<piece.polygon.size();i++){
        Point a=piece.polygon[i],b=piece.polygon[(i+1)%piece.polygon.size()];double cross=a.x*b.y-b.x*a.y;
        twice+=cross;cx+=(a.x+b.x)*cross;cy+=(a.y+b.y)*cross;
        bool base=std::abs(a.y+height*.5)<1e-7;
        piece.supported|=base||(p.support==Support::Perimeter&&
            (std::abs(a.y-height*.5)<1e-7||std::abs(std::abs(a.x)-width*.5)<1e-7));
    }
    require(piece.polygon.size()>=3&&piece.polygon.size()<=kMaxCorners&&twice>1e-10,"FRACTURE_CELL_DEGENERATE");
    piece.area=twice*.5;piece.centroid={cx/(3*twice),cy/(3*twice)};
    piece.mass=piece.area*p.thickness*p.density;return piece;
}
struct Random{
    uint32_t state;
    explicit Random(uint32_t seed):state(seed?seed:1){}
    double unit(){state^=state<<13;state^=state>>17;state^=state<<5;return (state+.5)/4294967296.;}
};
inline std::vector<Piece> generate(const Profile&p,double width,double height,Point hit,uint32_t seed){
    validate(p,width,height);
    require(std::isfinite(hit.x)&&std::isfinite(hit.y)&&std::abs(hit.x)<=width*.5+1e-4&&std::abs(hit.y)<=height*.5+1e-4,"FRACTURE_HIT_OUTSIDE");
    Random random(seed);std::vector<Point> sites;sites.reserve(kMaxPieces);
    hit.x=std::clamp(hit.x,-width*.48,width*.48);hit.y=std::clamp(hit.y,-height*.48,height*.48);
    sites.push_back(hit);
    if(p.pattern==Pattern::Radial){
        double phase=random.unit()*6.283185307179586;
        for(unsigned ring=0;ring<3;ring++)for(unsigned i=0;i<(ring==0?5u:8u);i++){
            unsigned count=ring==0?5:8;
            double angle=phase+6.283185307179586*(i+.20*(random.unit()-.5))/count;
            double radius=std::min(width,height)*(ring==0?.14:ring==1?.34:.67)*( .9+.2*random.unit());
            Point q{std::clamp(hit.x+radius*std::cos(angle),-width*.495,width*.495),
                    std::clamp(hit.y+radius*std::sin(angle),-height*.495,height*.495)};
            bool distinct=true;for(auto s:sites)distinct&=std::hypot(q.x-s.x,q.y-s.y)>.015*std::min(width,height);
            if(distinct)sites.push_back(q);
        }
    }else{
        for(unsigned attempt=0;sites.size()<kMaxPieces&&attempt<512;attempt++){
            Point q{(random.unit()-.5)*width,(random.unit()-.5)*height};
            if(p.pattern==Pattern::Granular&&sites.size()<9){q.x=hit.x+(q.x-hit.x)*.4;q.y=hit.y+(q.y-hit.y)*.4;}
            bool distinct=true;for(auto s:sites)distinct&=std::hypot(q.x-s.x,q.y-s.y)>.045*std::min(width,height);
            if(distinct)sites.push_back(q);
        }
    }
    std::vector<Piece> pieces;double area=0;
    for(size_t i=0;i<sites.size();i++){
        Polygon poly{{-width*.5,-height*.5},{width*.5,-height*.5},{width*.5,height*.5},{-width*.5,height*.5}};
        for(size_t j=0;j<sites.size()&&!poly.empty();j++)if(i!=j){
            double metric=p.pattern==Pattern::Fibrous?p.grain_y_metric:1;
            double nx=2*(sites[j].x-sites[i].x),ny=2*metric*(sites[j].y-sites[i].y);
            double d=sites[j].x*sites[j].x-sites[i].x*sites[i].x+metric*(sites[j].y*sites[j].y-sites[i].y*sites[i].y);
            poly=clip(poly,nx,ny,d);
        }
        if(poly.size()>=3){auto piece=describe(std::move(poly),p,width,height);area+=piece.area;pieces.push_back(std::move(piece));}
    }
    require(pieces.size()>=4&&pieces.size()<=kMaxPieces&&std::abs(area-width*height)<width*height*1e-7,"FRACTURE_PARTITION_COVERAGE");
    return pieces;
}
inline bool contains(const Polygon&p,Point q){
    for(size_t i=0;i<p.size();i++){auto a=p[i],b=p[(i+1)%p.size()];
        if((b.x-a.x)*(q.y-a.y)-(b.y-a.y)*(q.x-a.x)<-1e-8)return false;}
    return true;
}
} // namespace solum::matter::fracture
