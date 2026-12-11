#pragma once
#include "SolumSceneDocument.h"
#include "SolumAnvilHead.h"
#include <charconv>
#include <fstream>
#include <limits>
#include <map>
#include <sstream>
#include <string_view>

namespace solum::creator::anvil {
// One verified data adapter, not a general OBJ loader. The donor's vertex
// numbers are stable authoring IDs; render compaction must not redefine them.
struct Character {
    std::string id;
    std::uint64_t revision=1;
    double torso=0,height=1;
    double armsOut=0,headScale=1,headDepth=1;
    bool proportions=false;
    struct Figure {
        double bust=0,glute=0,arms=0,fingers=0,waist=0,spread=0,gluteRoundness=0;
        void validate()const{
            for(auto v:{bust,glute})
                require(std::isfinite(v)&&v>=0&&v<=1.5,"ANVIL_CHARACTER_FIGURE_RANGE");
            for(auto v:{arms,fingers,waist,spread,gluteRoundness})
                require(std::isfinite(v)&&v>=0&&v<=1,"ANVIL_CHARACTER_FIGURE_RANGE");
        }
        bool enabled()const{return bust!=0||glute!=0||arms!=0||fingers!=0||waist!=0||spread!=0||gluteRoundness!=0;}
        bool operator==(const Figure& other)const{
            return bust==other.bust&&glute==other.glute&&arms==other.arms&&fingers==other.fingers&&
                   waist==other.waist&&spread==other.spread&&gluteRoundness==other.gluteRoundness;
        }
        static Figure decode(const Json& v){
            require(v.IsObject(),"OBJECT_REQUIRED");
            constexpr std::array<const char*,7> keys{"bust","glute","arm_slender","finger_slender",
                "waist_fullness","volume_spread","glute_roundness"};
            std::array<double,keys.size()> values{};
            unsigned present=0;
            for(auto it=v.MemberBegin();it!=v.MemberEnd();++it){
                const auto name=string(it->name,1,128);
                const auto field=std::find(keys.begin(),keys.end(),name);
                require(field!=keys.end(),"FIELD_UNKNOWN");
                const auto slot=static_cast<unsigned>(field-keys.begin());
                const unsigned bit=1u<<slot;
                require(!(present&bit),"FIELD_DUPLICATE");
                require(it->value.IsNumber(),"BLOCKOUT_NUMBER_REQUIRED");
                values[slot]=it->value.GetDouble();present|=bit;
            }
            require((present&15u)==15u,"FIELD_MISSING");
            return{values[0],values[1],values[2],values[3],values[4],values[5],values[6]};
        }
        void encode(JsonWriter& out)const{
            out.StartObject();out.Key("bust");out.Double(bust);out.Key("glute");out.Double(glute);
            out.Key("arm_slender");out.Double(arms);out.Key("finger_slender");out.Double(fingers);
            if(waist!=0.){out.Key("waist_fullness");out.Double(waist);}
            if(spread!=0.){out.Key("volume_spread");out.Double(spread);}
            if(gluteRoundness!=0.){out.Key("glute_roundness");out.Double(gluteRoundness);}
            out.EndObject();
        }
    } figure{};
    struct Finish {
        double face=0,contour=0;
        bool enabled=false;
        bool operator==(const Finish& other)const{
            return face==other.face&&contour==other.contour&&enabled==other.enabled;
        }
    } finish{};
    HeadRecipe customHead{};
    static constexpr const char* Base="makehuman-hm08-a8bc2d54";
    void validate()const{
        require(id.size()==42&&id.compare(0,6,"model:")==0,"ANVIL_CHARACTER_ID");
        SceneDocument{"scene:"+id.substr(6),revision}.validate();
        require(std::isfinite(torso)&&torso>=0&&torso<=1,"ANVIL_CHARACTER_TORSO_WEIGHT");
        require(std::isfinite(height)&&height>=.9&&height<=1.1,"ANVIL_CHARACTER_HEIGHT_SCALE");
        require(std::isfinite(armsOut)&&armsOut>=0&&armsOut<=1,"ANVIL_CHARACTER_ARMS_OUT");
        require(std::isfinite(headScale)&&headScale>=.92&&headScale<=1.22,"ANVIL_CHARACTER_HEAD_SCALE");
        require(std::isfinite(headDepth)&&headDepth>=.88&&headDepth<=1.18,"ANVIL_CHARACTER_HEAD_DEPTH");
        figure.validate();
        for(auto v:{finish.face,finish.contour})
            require(std::isfinite(v)&&v>=0&&v<=1,"ANVIL_CHARACTER_FINISH_RANGE");
        customHead.validate();
    }
    static Character decode(const Json& value){
        require(value.IsObject()&&value.HasMember("version")&&value["version"].IsUint(),"ANVIL_CHARACTER_VERSION");
        const auto version=value["version"].GetUint();
        require(version>=1&&version<=4,"ANVIL_CHARACTER_VERSION");
        if(version==1)fields(value,{"schema","version","modelId","revision","base","torsoWidth","heightScale"});
        else if(version==2)fields(value,{"schema","version","modelId","revision","base","torsoWidth","heightScale",
                           "armsOut","headScale","headDepth","figure"});
        else if(version==3)fields(value,{"schema","version","modelId","revision","base","torsoWidth","heightScale",
                           "armsOut","headScale","headDepth","figure","finish"});
        else fields(value,{"schema","version","modelId","revision","base","torsoWidth","heightScale",
                           "armsOut","headScale","headDepth","figure","finish","head"});
        require(string(value["schema"])=="solum.anvil.character","ANVIL_CHARACTER_VERSION");
        require(string(value["base"])==Base,"ANVIL_CHARACTER_BASE_ID");
        require(value["revision"].IsUint64(),"SCENE_REVISION_INVALID");
        require(value["torsoWidth"].IsNumber()&&value["heightScale"].IsNumber(),"BLOCKOUT_NUMBER_REQUIRED");
        Character result{string(value["modelId"],42,42),value["revision"].GetUint64(),
            value["torsoWidth"].GetDouble(),value["heightScale"].GetDouble()};
        if(version>=2){
            require(value["armsOut"].IsNumber()&&value["headScale"].IsNumber()&&value["headDepth"].IsNumber(),
                    "BLOCKOUT_NUMBER_REQUIRED");
            result.armsOut=value["armsOut"].GetDouble();result.headScale=value["headScale"].GetDouble();
            result.headDepth=value["headDepth"].GetDouble();result.proportions=true;
            result.figure=Figure::decode(value["figure"]);
        }
        if(version>=3)result.finish=decodeFinish(value["finish"]);
        if(version==4)result.customHead=HeadRecipe::decode(value["head"]);
        result.validate();return result;
    }
    void encode(JsonWriter& out)const{
        validate();out.StartObject();
        out.Key("schema");out.String("solum.anvil.character");
        out.Key("version");out.Uint(customHead.enabled()?4:finish.enabled?3:proportions?2:1);
        out.Key("modelId");writeString(out,id);
        out.Key("revision");out.Uint64(revision);
        out.Key("base");out.String(Base);
        out.Key("torsoWidth");out.Double(torso);
        out.Key("heightScale");out.Double(height);
        if(proportions){
            out.Key("armsOut");out.Double(armsOut);
            out.Key("headScale");out.Double(headScale);
            out.Key("headDepth");out.Double(headDepth);
            out.Key("figure");figure.encode(out);
        }
        if(finish.enabled){
            out.Key("finish");out.StartObject();
            out.Key("face");out.Double(finish.face);
            out.Key("contour");out.Double(finish.contour);out.EndObject();
        }
        if(customHead.enabled()){out.Key("head");customHead.encode(out);}
        out.EndObject();
    }
    static Finish decodeFinish(const Json& f){
        fields(f,{"face","contour"});
        require(f["face"].IsNumber()&&f["contour"].IsNumber(),"BLOCKOUT_NUMBER_REQUIRED");
        return{f["face"].GetDouble(),f["contour"].GetDouble(),true};
    }
    void shape(std::uint64_t expected,double width,double scale,const Json* anatomy=nullptr,
               const Json* polish=nullptr,const Json* replacement=nullptr){
        require(expected==revision,"SCENE_REVISION_STALE");
        auto candidate=*this;
        candidate.torso=width;candidate.height=scale;
        if(anatomy){
            require(anatomy->IsObject(),"OBJECT_REQUIRED");
            if(anatomy->HasMember("figure"))fields(*anatomy,{"arms_out","head_scale","head_depth","figure"});
            else fields(*anatomy,{"arms_out","head_scale","head_depth"});
            require((*anatomy)["arms_out"].IsNumber()&&(*anatomy)["head_scale"].IsNumber()&&
                    (*anatomy)["head_depth"].IsNumber(),"BLOCKOUT_NUMBER_REQUIRED");
            candidate.armsOut=(*anatomy)["arms_out"].GetDouble();
            candidate.headScale=(*anatomy)["head_scale"].GetDouble();
            candidate.headDepth=(*anatomy)["head_depth"].GetDouble();
            candidate.proportions=true;
            if(anatomy->HasMember("figure"))candidate.figure=Figure::decode((*anatomy)["figure"]);
        }
        if(polish){candidate.finish=decodeFinish(*polish);candidate.proportions=true;}
        if(replacement){
            candidate.customHead=replacement->IsNull()?HeadRecipe{}:HeadRecipe::decode(*replacement);
            if(candidate.customHead.enabled()){candidate.proportions=true;candidate.finish.enabled=true;}
        }
        candidate.validate();
        if(torso==width&&height==scale&&proportions==candidate.proportions&&armsOut==candidate.armsOut&&
           headScale==candidate.headScale&&headDepth==candidate.headDepth&&figure==candidate.figure&&
           finish==candidate.finish&&customHead==candidate.customHead)return;
        require(revision<SceneDocument::MaxRevision,"SCENE_REVISION_EXHAUSTED");
        ++candidate.revision;
        *this=std::move(candidate);
    }
};

struct HumanBase {
    using Position=BlockoutPrism::Position;
    using Quad=std::array<std::uint32_t,4>;
    static constexpr unsigned VertexCount=19158;
    std::vector<Position> base,delta;
    std::array<std::vector<Quad>,3> surface; // body, garment shell, eyes
    std::map<std::string,std::set<unsigned>> markers;

    static Position add(const Position& a,const Position& b){return{a[0]+b[0],a[1]+b[1],a[2]+b[2]};}
    static Position sub(const Position& a,const Position& b){return{a[0]-b[0],a[1]-b[1],a[2]-b[2]};}
    static Position scale(const Position& a,double k){return{a[0]*k,a[1]*k,a[2]*k};}
    static double dot(const Position& a,const Position& b){return a[0]*b[0]+a[1]*b[1]+a[2]*b[2];}
    static Position cross(const Position& a,const Position& b){
        return{a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]};
    }
    static Position unit(const Position& a){
        const auto d=dot(a,a);require(d>1.e-10,"ANVIL_CHARACTER_MARKER_AXIS");return scale(a,1./std::sqrt(d));
    }
    static double smoothstep(double u){u=std::clamp(u,0.,1.);return u*u*(3.-2.*u);}
    static Position mix(const Position& a,const Position& b,double t){return add(a,scale(sub(b,a),t));}
    static Position swing(const Position& p,const Position& a,const Position& b){
        const auto k=cross(a,b);const auto c=dot(a,b);
        require(c>-.90,"ANVIL_CHARACTER_MARKER_ROTATION");
        return add(p,add(cross(k,p),scale(cross(k,cross(k,p)),1./(1.+c))));
    }
    Position marker(const std::vector<Position>& shape,const std::string& name)const{
        const auto i=markers.find(name);
        require(i!=markers.end()&&i->second.size()==8,"ANVIL_CHARACTER_JOINT_MARKER_MISSING");
        Position p{};for(auto id:i->second)p=add(p,shape[id]);return scale(p,.125);
    }
    static double radialPatch(double x,double y){
        const auto r=std::max(0.,1.-x*x-y*y);return r*r;
    }
    static Position sculptFace(Position p,const std::map<std::string,Position>& centers,double amount){
        if(amount<=0)return p;
        const auto& l=centers.at("l-eye");const auto& r=centers.at("r-eye");
        const auto& mouth=centers.at("mouth");
        if(p[1]<mouth[1]-.050||p[1]>l[1]+.053||p[2]<.093)return p;
        const auto& eye=p[0]>=0?l:r;
        const auto dx=p[0]-eye[0],dy=p[1]-eye[1];
        const auto expansion=radialPatch(dx/.035,dy/.028)*smoothstep((p[2]-.101)/.060);
        p[0]+=.64*amount*expansion*dx;
        p[1]+=.89*amount*expansion*dy;
        const auto lips=radialPatch(p[0]/.038,(p[1]-mouth[1])/.022)*smoothstep((p[2]-.122)/.045);
        p[1]+=.83*amount*lips*(p[1]-mouth[1]);
        p[2]+=.0069*amount*lips;
        const auto bridge=.5*(l[1]+mouth[1])+.002;
        const auto nose=radialPatch(p[0]/.024,(p[1]-bridge)/.028)*smoothstep((p[2]-.160)/.035);
        p[0]*=1.-.095*amount*nose;
        p[2]-=.0055*amount*nose;
        const auto jaw=radialPatch((std::abs(p[0])-.047)/.034,(p[1]-(mouth[1]-.035))/.026);
        p[0]*=1.-.075*amount*jaw;
        return p;
    }
    void relaxContour(std::vector<Position>& shape,const std::map<std::string,Position>& markersWorld,
                      double amount)const{
        if(amount<=0)return;
        std::vector<double> mask(shape.size());
        const auto& pelvis=markersWorld.at("pelvis");
        const auto& left=markersWorld.at("l-shoulder");const auto& right=markersWorld.at("r-shoulder");
        std::set<unsigned> body;
        for(const auto& q:surface[0])for(auto i:q)body.insert(i);
        for(auto i:body){
            auto& p=shape[i];
            // Suppress the small lateral pelvis ridge without narrowing the
            // entire hip or touching its posterior/authored glute volume.
            const auto dy=(p[1]-pelvis[1]-.036)/.059;
            const auto lateral=smoothstep((std::abs(p[0])-.143)/.055);
            const auto taper=std::max(0.,1.-dy*dy);
            p[0]-=(p[0]>=0.?1.:-1.)*.021*amount*lateral*taper*taper;
        }
        const auto ref=shape;
        for(const auto& q:surface[0])for(auto i:q){
            const auto p=ref[i];const auto joint=sub(p,p[0]>=0?left:right);
            const auto sh=smoothstep((.119-std::sqrt(dot(joint,joint)))/.066);
            const auto hip=radialPatch((std::abs(p[0])-.152)/.090,(p[1]-(pelvis[1]+.046))/.162);
            mask[i]=amount*std::max(sh,hip*.90);
        }
        std::vector<std::vector<unsigned>> links(shape.size());
        for(const auto& q:surface[0])for(unsigned k=0;k<4;++k){
            const auto n=q[k],m=q[(k+1)%4];
            if(n!=m&&mask[n]>0)links[n].push_back(m);
            if(n!=m&&mask[m]>0)links[m].push_back(n);
        }
        for(auto& v:links){std::sort(v.begin(),v.end());v.erase(std::unique(v.begin(),v.end()),v.end());}
        auto step=[&](double relaxation){
            const auto copy=shape;
            for(unsigned i=0;i<copy.size();++i){
                const auto& v=links[i];if(v.empty())continue;
                Position average{};for(auto j:v)average=add(average,copy[j]);
                shape[i]=mix(copy[i],scale(average,1./v.size()),mask[i]*relaxation);
                // Keep the mask local and the silhouette displacement bounded.
                const auto offset=sub(shape[i],ref[i]);const auto length=std::sqrt(dot(offset,offset));
                if(length>.010)shape[i]=add(ref[i],scale(offset,.010/length));
            }
        };
        for(unsigned i=0;i<5;++i){step(.55);step(-.17);}
    }

    struct Arm {
        Position shoulder,elbow,wrist,upper,lower,raisedUpper,raisedLower,raisedElbow,blendAxis;
        double side;
        std::array<std::array<Position,4>,5> digits{};
        static Arm derive(Position s,Position e,Position w,double sign,double amount){
            const auto u=unit(sub(e,s)), f=unit(sub(w,e));
            const Position target{sign,0.,0.};
            const auto a=unit(mix(u,target,amount)), b=unit(mix(f,target,amount));
            return{s,e,w,u,f,a,b,add(s,swing(sub(e,s),u,a)),unit(add(u,f)),sign};
        }
        Position deform(Position p)const{
            // Two rigid pieces share the elbow. Blend their disagreement
            // only around that joint; fully influence the distal hand.
            if(side*p[0]<side*shoulder[0]-.18||p[1]<wrist[1]-1.8)return p;
            const auto amount=smoothstep((side*(p[0]-shoulder[0])+.18)/.74);
            const auto tr=smoothstep((dot(sub(p,elbow),blendAxis)+.46)/.92);
            const auto a=add(shoulder,swing(sub(p,shoulder),upper,raisedUpper));
            const auto b=add(raisedElbow,swing(sub(p,elbow),lower,raisedLower));
            return mix(p,mix(a,b,tr),amount);
        }
        Position shape(Position p,const Character::Figure& f)const{
            if(side*p[0]<side*shoulder[0]-.10||p[1]<wrist[1]-1.45)return p;
            const auto beforeHand=dot(sub(p,wrist),lower);
            if(f.fingers>0&&beforeHand>-.18){
                double best=std::numeric_limits<double>::infinity();
                Position axisPoint=p;
                for(const auto& chain:digits)for(unsigned j=0;j<3;++j){
                    const auto d=sub(chain[j+1],chain[j]);const auto denom=dot(d,d);
                    if(denom<1.e-8)continue;
                    const auto axis=add(chain[j],scale(d,std::clamp(dot(sub(p,chain[j]),d)/denom,0.,1.)));
                    const auto diff=sub(p,axis);const auto sq=dot(diff,diff);
                    if(sq<best){best=sq;axisPoint=axis;}
                }
                const auto weight=smoothstep((.23-std::sqrt(best))/.12)*smoothstep((beforeHand+.18)/.37);
                return mix(p,axisPoint,.15*f.fingers*weight);
            }
            if(f.arms<=0||beforeHand>.02)return p;
            auto a=std::clamp(dot(sub(p,shoulder),upper),0.,std::sqrt(dot(sub(elbow,shoulder),sub(elbow,shoulder))));
            auto b=std::clamp(dot(sub(p,elbow),lower),0.,std::sqrt(dot(sub(wrist,elbow),sub(wrist,elbow))));
            const auto x=add(shoulder,scale(upper,a)), y=add(elbow,scale(lower,b));
            const auto dx=sub(p,x),dy=sub(p,y);const auto xx=dot(dx,dx),yy=dot(dy,dy);
            const auto priority=smoothstep((dot(sub(p,elbow),blendAxis)+.44)/.88);
            const auto axisPoint=mix(x,y,priority);
            const auto weight=smoothstep((side*(p[0]-shoulder[0])+.10)/.67)*
                smoothstep((.79-std::sqrt(std::min(xx,yy)))/.36)*smoothstep((-beforeHand-.18)/.32);
            return mix(p,axisPoint,.16*f.arms*weight);
        }
    };

    static unsigned vertex(std::string_view field){
        const auto slash=field.find('/');
        if(slash!=std::string_view::npos)field=field.substr(0,slash);
        unsigned result=0;
        auto converted=std::from_chars(field.data(),field.data()+field.size(),result);
        require(converted.ec==std::errc{}&&converted.ptr==field.data()+field.size()&&
            result>=1&&result<=VertexCount,"ANVIL_CHARACTER_OBJ_INDEX");
        return result-1;
    }
    static HumanBase load(std::istream& mesh,std::istream& offsets){
        require(mesh.good()&&offsets.good(),"ANVIL_CHARACTER_DONOR_UNAVAILABLE");
        HumanBase result;
        result.base.reserve(VertexCount);
        std::string line,word,joint;
        int group=-1;
        std::size_t lines=0,quads=0;
        while(std::getline(mesh,line)){
            require(++lines<=80000&&line.size()<=1024,"ANVIL_CHARACTER_OBJ_BUDGET");
            if(line.size()<2||line[0]=='#')continue;
            if(line.compare(0,2,"v ")==0){
                std::istringstream row(line.substr(2));Position p;
                require(result.base.size()<VertexCount&&bool(row>>p[0]>>p[1]>>p[2]),"ANVIL_CHARACTER_OBJ_VERTEX");
                for(auto x:p)BlockoutPrism::finite(x,25.,"ANVIL_CHARACTER_OBJ_BOUNDS");
                result.base.push_back(p);
            }else if(line.compare(0,2,"g ")==0){
                std::istringstream row(line.substr(2));
                row>>word;
                group=word=="body"?0:word=="helper-tights"?1:
                      word=="helper-l-eye"||word=="helper-r-eye"?2:-1;
                joint=word.compare(0,6,"joint-")==0?word.substr(6):"";
            }else if((group>=0||!joint.empty())&&line.compare(0,2,"f ")==0){
                require(++quads<=18000,"ANVIL_CHARACTER_FACE_BUDGET");
                std::istringstream row(line.substr(2));Quad face;
                for(auto& i:face){
                    require(bool(row>>word),"ANVIL_CHARACTER_EXPECTED_QUAD");
                    i=vertex(word);
                }
                require(!(row>>word),"ANVIL_CHARACTER_EXPECTED_QUAD");
                if(group>=0)result.surface[group].push_back(face);
                else{
                    require(joint.size()<=24&&result.markers.size()<=128,"ANVIL_CHARACTER_JOINT_MARKER_BUDGET");
                    for(auto i:face)result.markers[joint].insert(i);
                    require(result.markers[joint].size()<=8,"ANVIL_CHARACTER_JOINT_MARKER_BUDGET");
                }
            }
        }
        require(result.base.size()==VertexCount&&!mesh.bad()&&
                result.surface[0].size()==13378&&result.surface[1].size()==2650&&
                result.surface[2].size()==140,"ANVIL_CHARACTER_DONOR_TOPOLOGY");
        result.delta.resize(VertexCount);
        std::vector<bool> seen(VertexCount);
        lines=0;
        while(std::getline(offsets,line)){
            require(++lines<=VertexCount+128&&line.size()<=1024,"ANVIL_CHARACTER_TARGET_BUDGET");
            auto first=line.find_first_not_of(" \t\r");
            if(first==std::string::npos||line[first]=='#')continue;
            std::istringstream row(line);
            unsigned i;Position p;
            require(bool(row>>i>>p[0]>>p[1]>>p[2])&&i<VertexCount&&!seen[i],"ANVIL_CHARACTER_TARGET_ROW");
            for(auto x:p)BlockoutPrism::finite(x,5.,"ANVIL_CHARACTER_TARGET_BOUNDS");
            seen[i]=true;result.delta[i]=p;
        }
        require(!offsets.bad()&&std::count(seen.begin(),seen.end(),true)>500,"ANVIL_CHARACTER_TARGET_EMPTY");
        return result;
    }

    // Final posed donor positions (metres, floor at y=0) and anatomy marker centres (filled only when
    // model.proportions, as before). Shared by geometry() and the outfit modules (SolumAnvilOutfit.h).
    void pose(const Character& model,std::vector<Position>& shape,std::map<std::string,Position>& centers)const{
        model.validate();
        shape=base;
        double floor=std::numeric_limits<double>::infinity();
        for(const auto& q:surface[0])for(auto id:q)floor=std::min(floor,base[id][1]);
        for(std::size_t i=0;i<shape.size();++i)shape[i]=add(base[i],scale(delta[i],model.torso));
        const auto neck=marker(shape,"neck"), head=marker(shape,"head"), pelvis=marker(shape,"pelvis");
        double minZ=std::numeric_limits<double>::infinity(),maxZ=-minZ;
        for(const auto& q:surface[0])for(auto id:q)if(shape[id][1]>=head[1]){
            minZ=std::min(minZ,shape[id][2]);maxZ=std::max(maxZ,shape[id][2]);
        }
        const auto buildArm=[&](const std::string& side,double sign){
            auto arm=Arm::derive(marker(shape,side+"-shoulder"),marker(shape,side+"-elbow"),
                marker(shape,side+"-hand"),sign,model.armsOut);
            if(model.figure.fingers>0){
                for(unsigned d=1;d<=5;++d)for(unsigned j=1;j<=4;++j)
                    arm.digits[d-1][j-1]=marker(shape,side+"-finger-"+std::to_string(d)+"-"+std::to_string(j));
            }
            return arm;
        };
        const auto left=buildArm("l",1.),right=buildArm("r",-1.);
        const auto transform=[&](Position p){
            if(model.figure.enabled()){
                // Regional front/rear volume on the same indexed torso.
                // These fields do not scale limbs or force a body silhouette.
                const auto absX=std::abs(p[0]);
                const auto patch=[](double x,double y){
                    const auto v=std::max(0.,1.-x*x-y*y);return v*v;
                };
                const auto chest=patch((absX-.77)/.82,(p[1]-(left.shoulder[1]-1.40))/.98)*
                    smoothstep((p[2]-.42)/.76);
                const auto rear=patch((absX-.84)/.95,(p[1]-(pelvis[1]-.20))/1.17)*
                    smoothstep((.40-p[2])/1.15);
                double front=.25*model.figure.bust*chest,back=.30*model.figure.glute*rear;
                if(model.figure.spread!=0.){
                    // Support the added volume over a larger area rather than
                    // stretching the peak of a small local lobe.
                    const auto chestRound=patch((absX-.76)/.91,(p[1]-(left.shoulder[1]-1.48))/1.24)*
                        smoothstep((p[2]-.39)/.65);
                    const auto rearRound=patch((absX-.82)/1.12,(p[1]-(pelvis[1]-.34))/1.47)*
                        smoothstep((.24-p[2])/1.05);
                    const auto cap=1.-smoothstep((absX-1.57)/.37);
                    const auto broadFront=(.27*model.figure.bust+.30*std::max(0.,model.figure.bust-1.))*chestRound*cap;
                    const auto broadBack=(.28*model.figure.glute+.32*std::max(0.,model.figure.glute-1.))*rearRound*cap;
                    front+=(broadFront-front)*model.figure.spread;
                    back+=(broadBack-back)*model.figure.spread;
                }
                if(model.figure.gluteRoundness!=0.){
                    // Broad upper- and lower-glute support independent of
                    // apex gain. Zero preserves the previous shape exactly.
                    const auto h=p[1]-pelvis[1];
                    const auto vertical=smoothstep((h+1.52)/.82)*(1.-smoothstep((h-.12)/1.12));
                    const auto lateral=(.64+.36*smoothstep(absX/.79))*(1.-smoothstep((absX-1.10)/.94));
                    const auto posterior=smoothstep((pelvis[2]+.20-p[2])/.83);
                    const auto rounded=.225*model.figure.glute*vertical*lateral*posterior;
                    back+=(rounded-back)*model.figure.gluteRoundness;
                }
                p[2]+=front-back;
                if(model.figure.waist!=0.){
                    // Local width just above the iliac crest. Exclude nearby arms in a relaxed pose.
                    const auto mid=pelvis[1]+1.40;
                    const auto dy=(p[1]-mid)/.88;
                    const auto w=patch(0.,dy)*(1.-smoothstep((absX-1.70)/.42));
                    p[0]+=p[0]*.075*model.figure.waist*w;
                }
                p=p[0]>=0.?left.shape(p,model.figure):right.shape(p,model.figure);
            }
            if(model.armsOut>0.)p=p[0]>=0.?left.deform(p):right.deform(p);
            if(model.proportions){
                const auto w=smoothstep((p[1]-neck[1]+.08)/(head[1]-neck[1]+.60));
                const Position anchor{head[0],neck[1],(minZ+maxZ)*.5};
                for(unsigned j=0;j<3;++j){
                    const auto factor=j==2?model.headScale*model.headDepth:model.headScale;
                    p[j]+=w*(factor-1.)*(p[j]-anchor[j]);
                }
            }
            p=scale(p,.1);p[1]=(p[1]-floor*.1)*model.height;return p;
        };
        centers.clear();
        if(model.proportions){
            for(const auto& entry:markers){
                if(entry.second.size()!=8)continue;
                centers.emplace(entry.first,transform(marker(shape,entry.first)));
            }
        }
        for(std::size_t i=0;i<shape.size();++i){
            shape[i]=transform(shape[i]);
        }
        if(model.finish.enabled){
            for(auto& p:shape)p=sculptFace(p,centers,model.finish.face);
            const auto sourceCenters=centers;
            for(auto& entry:centers)entry.second=sculptFace(entry.second,sourceCenters,model.finish.face);
            relaxContour(shape,centers,model.finish.contour);
        }
    }

    void geometry(JsonWriter& out,const Character& model)const{
        std::vector<Position> shape;std::map<std::string,Position> centers;
        pose(model,shape,centers);
        HeadWeld replacement;
        if(model.customHead.enabled()){
            replacement=HeadWeld::build(shape,surface[0],centers.at("neck")[1],model.customHead);
            replacement.verifyClosed();
        }
        out.StartObject();out.Key("documentId");writeString(out,model.id);
        out.Key("revision");out.Uint64(model.revision);
        if(model.customHead.enabled()){
            out.Key("headWeld");replacement.encodeWitness(out);
        }
        if(model.proportions){
            out.Key("anatomyMarkers");out.StartObject();
            for(const auto& entry:centers){
                if(model.customHead.enabled()&&(entry.second[1]>replacement.centre[1]||
                   entry.first=="jaw"||entry.first=="head"||entry.first=="head-2"))continue;
                writeString(out,entry.first);out.StartArray();
                for(auto v:entry.second)out.Double(v);
                out.EndArray();
            }
            out.EndObject();
        }
        out.Key("objects");out.StartArray();
        constexpr std::array<const char*,3> labels{"body","garment","eyes"};
        for(unsigned group=0;group<surface.size();++group){
            if(model.customHead.enabled()&&group==0){replacement.encodeBody(out);continue;}
            if(model.customHead.enabled()&&group==2)continue; // Never leak donor eyes as authoring geometry.
            std::vector<int> compact(VertexCount,-1);
            std::vector<unsigned> source;
            source.reserve(VertexCount);
            for(const auto& q:surface[group])for(auto i:q)if(compact[i]<0){
                compact[i]=static_cast<int>(source.size());source.push_back(i);
            }
            out.StartObject();out.Key("id");out.String(labels[group]);
            out.Key("sourceVertices");out.StartArray();for(auto i:source)out.Uint(i);out.EndArray();
            out.Key("points");out.StartArray();
            for(auto i:source){
                out.StartArray();for(auto p:shape[i])out.Double(p);out.EndArray();
            }
            out.EndArray();
            out.Key("triangles");out.StartArray();
            unsigned face=1;
            for(const auto& q:surface[group]){
                auto tri=[&](unsigned a,unsigned b,unsigned c){
                    if(q[a]==q[b]||q[b]==q[c]||q[a]==q[c])return;
                    out.StartArray();out.Int(compact[q[a]]);out.Int(compact[q[b]]);
                    out.Int(compact[q[c]]);out.Uint(face);out.EndArray();
                };
                tri(0,1,2);tri(0,2,3);++face;
            }
            out.EndArray();out.EndObject();
        }
        out.EndArray();out.EndObject();
    }
};
} // namespace solum::creator::anvil
