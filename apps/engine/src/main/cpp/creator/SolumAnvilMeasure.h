#pragma once
#include "SolumSceneDocument.h"
#include <limits>

namespace solum::creator::anvil {
using MeasurePoint=BlockoutPrism::Position;
inline constexpr double MeasureEps=1.e-7;

inline unsigned measureAxis(const Json& name){
    const auto key=string(name,1,1);
    require(key=="x"||key=="y"||key=="z","ANVIL_MEASURE_AXIS");
    return key=="x"?0:key=="y"?1:2;
}
inline double measureCoord(const Json& x){
    require(x.IsNumber(),"BLOCKOUT_NUMBER_REQUIRED");
    const auto number=x.GetDouble();
    BlockoutPrism::finite(number,200000,"ANVIL_MEASURE_COORDINATE");
    return number;
}
inline void measureVector(JsonWriter& out,const MeasurePoint& p){
    out.StartArray();for(auto x:p)out.Double(x);out.EndArray();
}
inline void measureSection(JsonWriter& out,const BlockoutPrism::Mesh& mesh,unsigned axis,double plane){
    std::vector<std::array<MeasurePoint,2>> segments;
    unsigned coplanar=0;
    const auto u=(axis+1)%3,v=(axis+2)%3;
    MeasurePoint lo{},hi{};
    bool any=false;
    auto addBounds=[&](auto p){
        if(!any){lo=hi=p;any=true;}
        for(auto i:{u,v}){lo[i]=std::min(lo[i],p[i]);hi[i]=std::max(hi[i],p[i]);}
    };
    for(const auto& tri:mesh.tris){
        std::array<MeasurePoint,3> points{};
        unsigned count=0;
        const auto at=[&](unsigned i){return mesh.points[tri.vertices[i]];};
        auto add=[&](auto p){
            p[axis]=plane;
            for(unsigned i=0;i<count;++i){
                const auto& q=points[i];
                if(std::abs(q[u]-p[u])<=MeasureEps&&std::abs(q[v]-p[v])<=MeasureEps)return;
            }
            if(count<points.size())points[count++]=p;
        };
        bool all=true;
        for(unsigned i=0;i<3;++i){
            const auto a=at(i),b=at((i+1)%3);
            const auto da=a[axis]-plane,db=b[axis]-plane;
            if(std::abs(da)<=MeasureEps)add(a);
            else all=false;
            if((da<-MeasureEps&&db>MeasureEps)||(da>MeasureEps&&db<-MeasureEps)){
                const auto f=da/(da-db);
                auto p=a;
                for(auto j:{u,v})p[j]+=f*(b[j]-a[j]);
                add(p);
            }
        }
        if(all){++coplanar;for(unsigned i=0;i<count;++i)addBounds(points[i]);}
        else if(count==2){
            require(segments.size()<4096,"ANVIL_SECTION_REPLY_BUDGET");
            addBounds(points[0]);addBounds(points[1]);segments.push_back({points[0],points[1]});
        }
    }
    out.Key("plane");out.Double(plane);
    out.Key("coplanarTriangles");out.Uint(coplanar);
    out.Key("bounds");if(any){out.StartArray();measureVector(out,lo);measureVector(out,hi);out.EndArray();}
    else out.Null();
    out.Key("segments");out.StartArray();
    for(const auto& seg:segments){out.StartArray();measureVector(out,seg[0]);measureVector(out,seg[1]);out.EndArray();}
    out.EndArray();
}
inline void measureRay(JsonWriter& out,const BlockoutPrism::Mesh& mesh,unsigned axis,double y,double z){
    struct Hit { double at; int facing; };
    std::vector<Hit> hits;
    const auto u=(axis+1)%3,v=(axis+2)%3;
    bool ambiguous=false;
    for(const auto& tri:mesh.tris){
        const auto a=mesh.points[tri.vertices[0]],b=mesh.points[tri.vertices[1]],c=mesh.points[tri.vertices[2]];
        const auto ux=b[u]-a[u],uy=b[v]-a[v],vx=c[u]-a[u],vy=c[v]-a[v];
        const auto x=y-a[u],p=z-a[v],det=ux*vy-uy*vx;
        if(std::abs(det)<=1.e-12){
            if(y>=std::min({a[u],b[u],c[u]})-MeasureEps&&y<=std::max({a[u],b[u],c[u]})+MeasureEps&&
                z>=std::min({a[v],b[v],c[v]})-MeasureEps&&z<=std::max({a[v],b[v],c[v]})+MeasureEps&&
                std::abs(ux*p-uy*x)<=MeasureEps&&std::abs(vx*p-vy*x)<=MeasureEps)ambiguous=true;
            continue;
        }
        const auto t=(x*vy-p*vx)/det,w=(ux*p-uy*x)/det;
        if(t>=-MeasureEps&&w>=-MeasureEps&&t+w<=1+MeasureEps)
            hits.push_back({a[axis]+t*(b[axis]-a[axis])+w*(c[axis]-a[axis]),det>0?1:-1});
    }
    std::sort(hits.begin(),hits.end(),[](const auto& a,const auto& b){return a.at<b.at;});
    std::vector<Hit> unique;
    for(const auto& h:hits){
        if(!unique.empty()&&std::abs(unique.back().at-h.at)<=MeasureEps)
            ambiguous=ambiguous||unique.back().facing!=h.facing;
        else unique.push_back(h);
    }
    if(unique.size()%2)ambiguous=true;
    for(std::size_t i=0;i<unique.size();++i)if(unique[i].facing!=(i%2?1:-1))ambiguous=true;
    out.Key("status");out.String(ambiguous?"AMBIGUOUS_SURFACE":unique.empty()?"MISS":"MEASURED");
    out.Key("spans");out.StartArray();
    if(!ambiguous)for(std::size_t i=0;i+1<unique.size();i+=2){
        out.StartArray();
        out.Double(unique[i].at);out.Double(unique[i+1].at);out.Double(unique[i+1].at-unique[i].at);
        out.EndArray();
    }
    out.EndArray();
}
inline void measure(JsonWriter& out,const SceneDocument& doc,const Json& id,const Json& queries){
    const auto name=string(id,43,43);
    require(queries.IsArray()&&!queries.Empty()&&queries.Size()<=12,"ANVIL_MEASURE_QUERY_BUDGET");
    const auto part=std::find_if(doc.prisms.begin(),doc.prisms.end(),[&](const auto& p){return p.id==name;});
    require(part!=doc.prisms.end(),"BLOCKOUT_TARGET_MISSING");
    const auto mesh=part->cook();
    auto lo=mesh.points.front(),hi=lo;
    for(const auto& p:mesh.points)for(unsigned i=0;i<3;++i){lo[i]=std::min(lo[i],p[i]);hi[i]=std::max(hi[i],p[i]);}
    out.StartObject();
    out.Key("documentId");writeString(out,doc.id);
    out.Key("revision");out.Uint64(doc.revision);
    out.Key("entity");writeString(out,name);
    out.Key("units");out.String("m");
    out.Key("triangles");out.Uint(mesh.tris.size());
    out.Key("bounds");out.StartArray();measureVector(out,lo);measureVector(out,hi);out.EndArray();
    out.Key("queries");out.StartArray();
    for(const auto& q:queries.GetArray()){
        require(q.IsObject()&&q.HasMember("op")&&q.HasMember("axis"),"ANVIL_MEASURE_QUERY");
        const auto op=string(q["op"],1,16);const auto axis=measureAxis(q["axis"]);
        out.StartObject();out.Key("op");writeString(out,op);
        out.Key("axis");out.String(axis==0?"x":axis==1?"y":"z");
        if(op=="section"){
            fields(q,{"op","axis","at"});measureSection(out,mesh,axis,measureCoord(q["at"]));
        }else {
            require(op=="ray","ANVIL_MEASURE_QUERY");
            fields(q,{"op","axis","at"});
            const auto& at=q["at"];
            require(at.IsArray()&&at.Size()==2,"ANVIL_MEASURE_QUERY");
            measureRay(out,mesh,axis,measureCoord(at[0]),measureCoord(at[1]));
        }
        out.EndObject();
    }
    out.EndArray();out.EndObject();
}

// Compare nominated visible landmarks only. Translation, orientation and scale
// come from the two selected anchors; this is not silhouette scoring or 3D
// recovery from a single image. Projections match the declared pinhole camera.
inline void compareView(JsonWriter& out,const SceneDocument& doc,const Json& camera,
        const Json& landmarks,const Json& anchors){
    fields(camera,{"yaw","elevation","distance","target","fov_y","width","height"});
    const auto yaw=measureCoord(camera["yaw"]),elev=measureCoord(camera["elevation"]);
    const auto dist=measureCoord(camera["distance"]),fov=measureCoord(camera["fov_y"]);
    const auto width=measureCoord(camera["width"]),height=measureCoord(camera["height"]);
    require(std::abs(yaw)<=360&&std::abs(elev)<=85&&dist>=.05&&dist<=5000&&fov>=10&&fov<=110&&
        width>=20&&height>=20&&width<=8192&&height<=8192,"ANVIL_COMPARE_CAMERA_RANGE");
    const auto& target=camera["target"];
    require(target.IsArray()&&target.Size()==3,"ANVIL_COMPARE_CAMERA_TARGET");
    const auto s=std::sin(yaw*BlockoutPrism::ToRadians),c=std::cos(yaw*BlockoutPrism::ToRadians);
    const auto si=std::sin(elev*BlockoutPrism::ToRadians),co=std::cos(elev*BlockoutPrism::ToRadians);
    const MeasurePoint eyeDir{s*co,si,c*co},right{c,0,-s},up{-s*si,co,-c*si};
    MeasurePoint eye{};
    for(unsigned i=0;i<3;++i)eye[i]=measureCoord(target[i])+dist*eyeDir[i];
    const auto focal=height/(2*std::tan(fov*.5*BlockoutPrism::ToRadians));
    auto project=[&](const MeasurePoint& p){
        double x=0,y=0,z=0;
        for(unsigned i=0;i<3;++i){
            const auto v=p[i]-eye[i];x+=v*right[i];y+=v*up[i];z-=v*eyeDir[i];
        }
        require(z>=.025,"ANVIL_COMPARE_LANDMARK_BEHIND_CAMERA");
        return BlockoutPrism::Point{width*.5+focal*x/z,height*.5-focal*y/z};
    };
    require(landmarks.IsArray()&&landmarks.Size()>=3&&landmarks.Size()<=12,"ANVIL_COMPARE_LANDMARK_BUDGET");
    using Pixel=BlockoutPrism::Point;
    struct Pair { std::string name;Pixel image,model; };
    std::vector<Pair> pairs;
    std::set<std::string> labels;
    for(const auto& l:landmarks.GetArray()){
        fields(l,{"id","entity","selector","pixel"});
        const auto label=string(l["id"],1,40),entity=string(l["entity"],43,43);
        require(labels.insert(label).second,"ANVIL_COMPARE_DUPLICATE_LANDMARK");
        const auto it=std::find_if(doc.prisms.begin(),doc.prisms.end(),[&](const auto& p){return p.id==entity;});
        require(it!=doc.prisms.end(),"BLOCKOUT_TARGET_MISSING");
        const auto sel=string(l["selector"],1,16);
        const auto mesh=it->cook();
        auto p=mesh.points.front();
        const bool imageExtreme=sel=="image_left"||sel=="image_right"||sel=="image_top"||sel=="image_bottom";
        Pixel projected{};
        if(imageExtreme){
            const unsigned axis=sel=="image_left"||sel=="image_right"?0:1;
            const bool positive=sel=="image_right"||sel=="image_bottom";
            projected=project(p);
            for(const auto& vertex:mesh.points){
                const auto q=project(vertex);
                if(positive?q[axis]>projected[axis]:q[axis]<projected[axis])projected=q;
            }
        }else if(sel=="center"){
            auto lo=p,hi=p;
            for(const auto& v:mesh.points)for(unsigned i=0;i<3;++i){
                lo[i]=std::min(lo[i],v[i]);hi[i]=std::max(hi[i],v[i]);
            }
            for(unsigned i=0;i<3;++i)p[i]=(lo[i]+hi[i])*.5;
        }else{
            require(sel.size()==5&&(sel[0]=='x'||sel[0]=='y'||sel[0]=='z')&&
                (sel.substr(1)=="_min"||sel.substr(1)=="_max"),"ANVIL_COMPARE_SELECTOR");
            const unsigned axis=sel[0]=='x'?0:sel[0]=='y'?1:2;
            const bool max=sel[2]=='m'&&sel[3]=='a';
            auto bound=p[axis];
            for(const auto& v:mesh.points)bound=max?std::max(bound,v[axis]):std::min(bound,v[axis]);
            p={};unsigned count=0;
            for(const auto& v:mesh.points)if(std::abs(v[axis]-bound)<=MeasureEps){
                for(unsigned i=0;i<3;++i)p[i]+=v[i];
                ++count;
            }
            for(auto& v:p)v/=count;
        }
        if(!imageExtreme)projected=project(p);
        const auto& px=l["pixel"];
        require(px.IsArray()&&px.Size()==2,"ANVIL_COMPARE_PIXEL");
        Pixel image{measureCoord(px[0]),measureCoord(px[1])};
        require(image[0]>=0&&image[1]>=0&&image[0]<=32768&&image[1]<=32768,"ANVIL_COMPARE_PIXEL");
        pairs.push_back({label,image,projected});
    }
    require(anchors.IsArray()&&anchors.Size()==2,"ANVIL_COMPARE_ALIGNMENT_ANCHORS");
    auto get=[&](unsigned i)->const Pair& {
        const auto label=string(anchors[i],1,40);
        const auto found=std::find_if(pairs.begin(),pairs.end(),[&](const auto& p){return p.name==label;});
        require(found!=pairs.end(),"ANVIL_COMPARE_ALIGNMENT_ANCHORS");return *found;
    };
    const auto& a=get(0);const auto& b=get(1);
    auto coordinates=[](const Pixel& point,const Pixel& base,const Pixel& end){
        const auto x=end[0]-base[0],y=end[1]-base[1],u=point[0]-base[0],v=point[1]-base[1];
        const auto len=x*x+y*y;
        require(len>=64,"ANVIL_COMPARE_ANCHOR_BASELINE_TOO_SMALL");
        return Pixel{(u*x+v*y)/len,(x*v-y*u)/len};
    };
    auto emitPixel=[&](const Pixel& p){out.StartArray();out.Double(p[0]);out.Double(p[1]);out.EndArray();};
    out.StartObject();out.Key("revision");out.Uint64(doc.revision);
    out.Key("status");out.String("ANNOTATED_LANDMARKS_ONLY");
    out.Key("units");out.String("anchor_separation");
    out.Key("landmarks");out.StartArray();
    for(const auto& pair:pairs){
        const auto im=coordinates(pair.image,a.image,b.image),m=coordinates(pair.model,a.model,b.model);
        out.StartObject();out.Key("id");writeString(out,pair.name);
        out.Key("modelPixel");emitPixel(pair.model);
        out.Key("imageAligned");emitPixel(im);
        out.Key("modelAligned");emitPixel(m);
        out.Key("modelMinusImage");emitPixel({m[0]-im[0],m[1]-im[1]});
        out.EndObject();
    }
    out.EndArray();out.EndObject();
}
} // namespace solum::creator::anvil
