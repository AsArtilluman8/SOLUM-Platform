#pragma once

#include "SolumSceneDocument.h"

namespace solum::creator::anvil {
// Cold, stateless authoring transactions. Projects retain ownership of save
// and publish. A rejected operation cannot expose a partially applied candidate.
inline constexpr std::size_t MaxEdits=24;
inline constexpr std::size_t MaxRequestBytes=SceneDocument::MaxBlockoutBytes*2;

inline SceneDocument create(const std::string& id) {
    SceneDocument result{id,1,"blockout"};
    result.validate();
    return result;
}

inline void pressLoft(SceneDocument& doc,const Json& op){
    fields(op,{"op","entity","corners","center","span","amount"});
    auto entity=string(op["entity"],43,43);
    const auto it=std::find_if(doc.prisms.begin(),doc.prisms.end(),[&](const auto& p){return p.id==entity;});
    require(it!=doc.prisms.end(),"BLOCKOUT_TARGET_MISSING");
    require(it->finish.mode==BlockoutPrism::ProfileFinish::Mode::Loft&&it->finish.radial.samples,
        "ANVIL_PRESS_REQUIRES_RADIAL_LOFT");
    auto number=[&](const char* key){
        const auto& value=op[key];
        require(value.IsNumber()&&std::isfinite(value.GetDouble()),"BLOCKOUT_NUMBER_REQUIRED");
        return value.GetDouble();
    };
    const auto center=number("center"),span=number("span"),amount=number("amount");
    require(center>=0&&center<=1&&span>=.01&&span<=1&&std::abs(amount)<=.60,"ANVIL_PRESS_PARAMETERS");
    const auto& ids=op["corners"];
    require(ids.IsArray()&&!ids.Empty()&&ids.Size()<=it->ring.size(),"ANVIL_PRESS_SELECTION");
    auto candidate=*it;
    std::set<std::size_t> selection;
    for(const auto& id:ids.GetArray()){
        require(id.IsUint(),"ANVIL_PRESS_SELECTION");
        const auto found=std::find_if(candidate.ring.begin(),candidate.ring.end(),
            [&](const auto& c){return c.id==id.GetUint();});
        require(found!=candidate.ring.end()&&selection.insert(found-candidate.ring.begin()).second,
            "ANVIL_PRESS_SELECTION");
    }
    bool intersects=false;
    for(std::size_t i=0;i<candidate.finish.stations.size();++i){
        const auto u=std::abs(candidate.finish.stations[i][0]-center)/span;
        if(u>=1.)continue;
        intersects=true;
        const auto weight=1-u*u*(3-2*u);
        for(auto corner:selection)candidate.finish.radial.weights[i][corner]*=1+amount*weight;
    }
    require(intersects,"ANVIL_PRESS_NO_STATION_IN_SPAN");
    doc.replacePrism(std::move(candidate),doc.revision);
}

// Diagnostic only: which operation of the rejected batch failed (reason codes stay unchanged).
inline std::string& editLocation(){static std::string location;return location;}

inline SceneDocument edit(SceneDocument base,std::uint64_t expected,const Json& operations) {
    editLocation().clear();
    require(base.mapProfile=="blockout","ANVIL_PROFILE_UNSUPPORTED");
    require(base.revision==expected,"SCENE_REVISION_STALE");
    require(operations.IsArray()&&!operations.Empty()&&operations.Size()<=MaxEdits,"ANVIL_BATCH_SIZE");
    unsigned index=0;
    for(const auto& command:operations.GetArray()){
        editLocation()="operations["+std::to_string(index++)+"]";
        if(command.IsObject()){
            auto field=[&](const Json& owner,const char* key){
                if(owner.IsObject()&&owner.HasMember(key)&&owner[key].IsString()&&owner[key].GetStringLength()<=64)
                    editLocation()+=std::string(" ")+key+"="+owner[key].GetString();};
            field(command,"op");field(command,"entity");field(command,"id");field(command,"role");
            if(command.HasMember("prism"))field(command["prism"],"id");
            if(command.HasMember("instance"))field(command["instance"],"id");
        }
        require(command.IsObject()&&command.HasMember("op"),"ANVIL_OPERATION_REQUIRED");
        const auto op=string(command["op"],1,24);
        if(op=="insert"||op=="replace"){
            fields(command,{"op","prism"});
            auto prism=SceneDocument::decodePrism(command["prism"]);
            if(op=="insert")base.insertPrism(std::move(prism),base.revision);
            else base.replacePrism(std::move(prism),base.revision);
        }else if(op=="depth"){
            fields(command,{"op","entity","value"});
            require(command["value"].IsNumber(),"BLOCKOUT_NUMBER_REQUIRED");
            base.setPrismDepth(string(command["entity"],43,43),command["value"].GetDouble(),base.revision);
        }else if(op=="erase"){
            fields(command,{"op","entity"});
            base.erasePrism(string(command["entity"],43,43),base.revision);
        }else if(op=="press_loft")pressLoft(base,command);
        else if(op=="model_set"){
            fields(command,{"op","model"});
            if(command["model"].IsObject()&&command["model"].HasMember("id")){
                const auto& mid=command["model"]["id"];
                if(mid.IsString()&&mid.GetStringLength()<=64)editLocation()+=std::string(" model=")+mid.GetString();
            }
            base.setModel(SceneDocument::decodeModel(command["model"]),base.revision);
        }else if(op=="model_erase"){
            fields(command,{"op","entity"});
            base.eraseModel(string(command["entity"],43,43),base.revision);
        }
        else if(op=="instance"){
            fields(command,{"op","instance"});
            base.setInstance(SceneDocument::decodeInstance(command["instance"]),base.revision);
        }else if(op=="instance_erase"){
            fields(command,{"op","id"});
            base.eraseInstance(string(command["id"],1,32),base.revision);
        }else if(op=="role_move"){
            fields(command,{"op","role","offset"});
            const auto& o=command["offset"];
            require(o.IsArray()&&o.Size()==3,"BLOCKOUT_ORIGIN");
            std::array<double,3> offset{};
            for(unsigned i=0;i<3;++i){require(o[i].IsNumber(),"BLOCKOUT_NUMBER_REQUIRED");offset[i]=o[i].GetDouble();}
            base.moveRole(string(command["role"],1,32),offset,base.revision);
        }
        else require(false,"ANVIL_OPERATION_UNKNOWN");
    }
    editLocation()="batch";  // per-op checks passed; a later failure is a whole-document rule
    return base;
}

struct Placement {
    std::string id;
    BlockoutPrism::Position origin;
    double yaw;
};

// A layout stores references and transforms, never copied geometry or pinned
// triangle IDs. Resolve against the caller's explicit current model revision.
inline std::vector<Placement> placements(const Json& layout,const SceneDocument& doc){
    fields(layout,{"model_id","placements"});
    require(string(layout["model_id"],42,42)==doc.id,"ANVIL_LAYOUT_MODEL_MISMATCH");
    const auto& values=layout["placements"];
    require(values.IsArray()&&!values.Empty()&&values.Size()<=4&&
            values.Size()*doc.prisms.size()<=128,"ANVIL_LAYOUT_BUDGET");
    std::set<std::string> ids;
    std::vector<Placement> accepted;
    for(const auto& item:values.GetArray()){
        fields(item,{"id","origin","yaw_degrees"});
        Placement p{string(item["id"],1,32),{},0};
        require(std::all_of(p.id.begin(),p.id.end(),[](char c){
            return (c>='a'&&c<='z')||(c>='0'&&c<='9')||c=='-'||c=='_';
        })&&ids.insert(p.id).second,"ANVIL_PLACEMENT_ID");
        require(item["origin"].IsArray()&&item["origin"].Size()==3,"BLOCKOUT_ORIGIN");
        for(unsigned i=0;i<3;++i){
            const auto& value=item["origin"][i];
            require(value.IsNumber(),"BLOCKOUT_NUMBER_REQUIRED");
            p.origin[i]=value.GetDouble();
            BlockoutPrism::finite(p.origin[i],100000.,"BLOCKOUT_ORIGIN");
        }
        require(item["yaw_degrees"].IsNumber(),"BLOCKOUT_NUMBER_REQUIRED");
        p.yaw=item["yaw_degrees"].GetDouble();
        BlockoutPrism::finite(p.yaw,360.,"BLOCKOUT_YAW");
        accepted.push_back(std::move(p));
    }
    return accepted;
}

inline void geometry(JsonWriter& out,const SceneDocument& doc,const std::vector<Placement>& layout={},bool uv0=false){
    require(doc.mapProfile=="blockout","ANVIL_PROFILE_UNSUPPORTED");
    out.StartObject();
    out.Key("documentId");writeString(out,doc.id);
    out.Key("revision");out.Uint64(doc.revision);
    out.Key("objects");out.StartArray();
    std::size_t totalPoints=0,totalTriangles=0,chartCorners=0;
    auto emit=[&](const BlockoutPrism& prism,const BlockoutPrism::Mesh& mesh,const Placement* p){
        out.StartObject();out.Key("id");writeString(out,prism.id);
        const double radians=p?p->yaw*0.017453292519943295:0;
        const double c=std::cos(radians),s=std::sin(radians);
        if(p){out.Key("placementId");writeString(out,p->id);}
        out.Key("points");out.StartArray();
        for(const auto& pt:mesh.points){
            out.StartArray();
            if(p){
                out.Double(p->origin[0]+c*pt[0]+s*pt[2]);
                out.Double(p->origin[1]+pt[1]);
                out.Double(p->origin[2]-s*pt[0]+c*pt[2]);
            }else for(double x:pt)out.Double(x);
            out.EndArray();
        }
        out.EndArray();
        out.Key("triangles");out.StartArray();
        for(const auto& t:mesh.tris){
            out.StartArray();for(auto i:t.vertices)out.Uint(i);out.Uint(t.face);out.EndArray();
        }
        out.EndArray();
        if(prism.finish.mode==BlockoutPrism::ProfileFinish::Mode::Loft||
            prism.finish.mode==BlockoutPrism::ProfileFinish::Mode::Spine||prism.sweepMode()){
            out.Key("triangleBands");out.StartArray();
            for(const auto& t:mesh.tris)out.Uint(t.band);
            out.EndArray();
        }
        if(!mesh.uv0Corners.empty()){
            out.Key("uv0Basis");out.String("SPINE_ARCLENGTH_PERIODIC_V1");
            out.Key("uv0Corners");out.StartArray();
            for(const auto& source:mesh.uv0Corners){
                out.StartArray();out.Double(source[0]);out.Double(source[1]);out.EndArray();
            }
            out.EndArray();
        }
        out.EndObject();
    };
    for(const auto& prism:doc.prisms){
        const auto mesh=prism.cook(uv0);
        const auto instances=layout.empty()?1:layout.size();
        totalPoints+=mesh.points.size()*instances;
        totalTriangles+=mesh.tris.size()*instances;
        chartCorners+=mesh.uv0Corners.size()*instances;
        require(totalPoints<=16384&&totalTriangles<=32000,"ANVIL_GEOMETRY_REPLY_BUDGET");
        require(chartCorners<=20000,"ANVIL_SURFACE_CHART_REPLY_BUDGET");
        if(layout.empty())emit(prism,mesh,nullptr);
        else for(const auto& place:layout)emit(prism,mesh,&place);
        if(prism.role.empty())continue;
        for(const auto& inst:doc.instances){
            if(inst.role!=prism.role)continue;
            require(layout.empty(),"ANVIL_LAYOUT_WITH_INSTANCES_UNSUPPORTED");
            for(const auto& pl:inst.placements){
                totalPoints+=mesh.points.size();totalTriangles+=mesh.tris.size();chartCorners+=mesh.uv0Corners.size();
                require(totalPoints<=16384&&totalTriangles<=32000,"ANVIL_GEOMETRY_REPLY_BUDGET");
                require(chartCorners<=20000,"ANVIL_SURFACE_CHART_REPLY_BUDGET");
                const Placement place{inst.id+":"+pl.id,pl.origin,pl.yaw};
                emit(prism,mesh,&place);
            }
        }
    }
    // Direct-edit models: same object schema (id, points, triangles[a,b,c,face]); face = 3 + group slot.
    auto emitModel=[&](const SceneDocument::EditModel& model,const editmesh::TriMesh& t,const Placement& at){
        out.StartObject();out.Key("id");writeString(out,model.id);
        if(!at.id.empty()){out.Key("placementId");writeString(out,at.id);}
        const double r=at.yaw*0.017453292519943295,c=std::cos(r),s=std::sin(r);
        out.Key("points");out.StartArray();
        for(const auto& pt:t.pos){
            out.StartArray();
            out.Double(at.origin[0]+c*pt[0]+s*pt[2]);out.Double(at.origin[1]+pt[1]);out.Double(at.origin[2]-s*pt[0]+c*pt[2]);
            out.EndArray();
        }
        out.EndArray();
        out.Key("triangles");out.StartArray();
        for(std::size_t i=0;i<t.idx.size();i+=3){
            out.StartArray();out.Uint(t.idx[i]);out.Uint(t.idx[i+1]);out.Uint(t.idx[i+2]);out.Uint(3+t.group[i/3]);out.EndArray();
        }
        out.EndArray();
        out.EndObject();
    };
    for(const auto& model:doc.models){
        const auto raw=parse(model.recipe,SceneDocument::MaxBlockoutBytes);
        const auto t=editmesh::triangulate(evalRecipe(raw).evaluated);
        auto count=[&](){
            totalPoints+=t.pos.size();totalTriangles+=t.idx.size()/3;
            require(totalPoints<=16384&&totalTriangles<=32000,"ANVIL_GEOMETRY_REPLY_BUDGET");
        };
        if(layout.empty()){count();emitModel(model,t,Placement{"",model.origin,model.yaw});}
        else for(const auto& place:layout){  // layout transform composes with the model's own placement
            count();
            const double r=place.yaw*0.017453292519943295,c=std::cos(r),s=std::sin(r);
            const auto& o=model.origin;
            emitModel(model,t,Placement{place.id,{place.origin[0]+c*o[0]+s*o[2],place.origin[1]+o[1],
                place.origin[2]-s*o[0]+c*o[2]},place.yaw+model.yaw});
        }
        if(model.role.empty())continue;
        for(const auto& inst:doc.instances){
            if(inst.role!=model.role)continue;
            require(layout.empty(),"ANVIL_LAYOUT_WITH_INSTANCES_UNSUPPORTED");
            for(const auto& pl:inst.placements){
                count();
                const double r=pl.yaw*0.017453292519943295,c=std::cos(r),s=std::sin(r);
                const auto& o=model.origin;
                emitModel(model,t,Placement{inst.id+":"+pl.id,{pl.origin[0]+c*o[0]+s*o[2],pl.origin[1]+o[1],
                    pl.origin[2]-s*o[0]+c*o[2]},pl.yaw+model.yaw});
            }
        }
    }
    out.EndArray();out.EndObject();
}
} // namespace solum::creator::anvil
