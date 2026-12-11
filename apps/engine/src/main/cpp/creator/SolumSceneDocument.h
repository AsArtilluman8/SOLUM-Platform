#pragma once
#include "SolumCreatorContract.h"
#include "SolumBlockoutPrism.h"
#include "SolumAnvilEditRecipe.h"
#include <cstdint>

namespace solum::creator {
// Canonical generic scene authoring document. The first supported profile is an
// actually empty scene, not hidden Coliseum fixtures or a generated GLB template.
// Renderer/bootstrap adapters consume its validated identity; they never author it.
// v3 adds an opt-in native blockout scene, not arbitrary entity components.
struct SceneDocument {
    static constexpr std::size_t MaxPrisms=64, MaxBlockoutBytes=512*1024;
    static constexpr std::uint64_t MaxRevision=9007199254740991ULL;
    std::string id;
    std::uint64_t revision=1;
    // v1 remains byte-compatible empty authoring. v2 is a reference to the
    // engine's packaged Meadow map, not serialized editable Meadow entities.
    std::string mapProfile="empty";
    std::vector<BlockoutPrism> prisms{};
    // Saved instancing: every prism carrying `role` is re-emitted at each placement
    // (yaw about +Y, then translation), in addition to its own authored position.
    // Copies are references, never duplicated geometry; editing a source prism updates all.
    struct InstancePlacement { std::string id; std::array<double,3> origin{}; double yaw=0; };
    struct Instance { std::string id, role; std::vector<InstancePlacement> placements; };
    static constexpr std::size_t MaxInstances=16, MaxInstancePlacements=256;
    std::vector<Instance> instances{};
    // Direct-edit models: the replayable recipe is the saved source (never baked vertices).
    struct EditModel { std::string id, role; std::array<double,3> origin{}; double yaw=0; std::string recipe; };
    static constexpr std::size_t MaxModels=64;
    std::vector<EditModel> models{};
    static bool entityId(const std::string& id){
        if(id.size()!=43||id.compare(0,7,"entity:")!=0)return false;
        for(std::size_t i=7;i<id.size();++i){
            const auto c=id[i];const auto n=i-7;
            if(n==8||n==13||n==18||n==23?c!='-':!((c>='0'&&c<='9')||(c>='a'&&c<='f')))return false;
        }
        return true;
    }
    static void validateModel(const EditModel& m){
        require(entityId(m.id),"BLOCKOUT_ENTITY_ID");
        require(m.role.empty()||slug(m.role,1,32,true),"BLOCKOUT_ROLE");
        for(double v:m.origin)BlockoutPrism::finite(v,100000.,"BLOCKOUT_ORIGIN");
        BlockoutPrism::finite(m.yaw,360.,"BLOCKOUT_YAW");
        const auto raw=parse(m.recipe,MaxBlockoutBytes);
        anvil::evalRecipe(raw); // accept only recipes that really produce geometry
    }
    void validate() const {
        require(id.size()==42&&id.compare(0,6,"scene:")==0,"SCENE_ID_INVALID");
        for(std::size_t i=6;i<id.size();++i){
            const bool separator=i==14||i==19||i==24||i==29;
            require(separator?id[i]=='-':((id[i]>='0'&&id[i]<='9')||(id[i]>='a'&&id[i]<='f')),"SCENE_ID_INVALID");
        }
        require(revision>0&&revision<=MaxRevision,"SCENE_REVISION_INVALID");
        require(mapProfile=="empty"||mapProfile=="meadow"||mapProfile=="blockout","SCENE_MAP_PROFILE_UNSUPPORTED");
        require(mapProfile=="blockout"||prisms.empty(),"SCENE_ENTITY_PROFILE_UNSUPPORTED");
        require(prisms.size()<=MaxPrisms,"SCENE_BLOCKOUT_BUDGET");
        std::set<std::string> ids;
        for(const auto& prism:prisms){
            require(ids.insert(prism.id).second,"SCENE_ENTITY_ID_DUPLICATE");
            prism.cook(); // Accept only profiles that will also produce real geometry.
        }
        require(models.empty()||mapProfile=="blockout","SCENE_ENTITY_PROFILE_UNSUPPORTED");
        require(models.size()<=MaxModels,"SCENE_MODEL_BUDGET");
        for(const auto& m:models){
            require(ids.insert(m.id).second,"SCENE_ENTITY_ID_DUPLICATE");
            validateModel(m);
        }
        validateInstances();
    }
    static bool slug(const std::string& v,std::size_t lo,std::size_t hi,bool dot){
        return v.size()>=lo&&v.size()<=hi&&std::all_of(v.begin(),v.end(),[&](char c){
            return (c>='a'&&c<='z')||(c>='0'&&c<='9')||c=='-'||c=='_'||(dot&&c=='.');});
    }
    void validateInstances() const {
        require(instances.empty()||mapProfile=="blockout","SCENE_ENTITY_PROFILE_UNSUPPORTED");
        require(instances.size()<=MaxInstances,"SCENE_INSTANCE_BUDGET");
        std::set<std::string> names;std::size_t total=0;
        for(const auto& inst:instances){
            require(slug(inst.id,1,32,false)&&names.insert(inst.id).second,"SCENE_INSTANCE_ID");
            require(slug(inst.role,1,32,true),"BLOCKOUT_ROLE");
            require(std::any_of(prisms.begin(),prisms.end(),[&](const auto& p){return p.role==inst.role;})||
                std::any_of(models.begin(),models.end(),[&](const auto& m){return m.role==inst.role;}),
                "SCENE_INSTANCE_ROLE_EMPTY");
            require(!inst.placements.empty(),"SCENE_INSTANCE_PLACEMENTS");
            total+=inst.placements.size();
            std::set<std::string> local;
            for(const auto& pl:inst.placements){
                require(slug(pl.id,1,32,false)&&local.insert(pl.id).second,"ANVIL_PLACEMENT_ID");
                for(double v:pl.origin)BlockoutPrism::finite(v,100000.,"BLOCKOUT_ORIGIN");
                BlockoutPrism::finite(pl.yaw,360.,"BLOCKOUT_YAW");
                const bool identity=std::abs(pl.origin[0])<1e-9&&std::abs(pl.origin[1])<1e-9&&
                    std::abs(pl.origin[2])<1e-9&&std::abs(std::fmod(pl.yaw,360.))<1e-9;
                require(!identity,"SCENE_INSTANCE_DUPLICATES_SOURCE"); // would z-fight with the source
            }
        }
        require(total<=MaxInstancePlacements,"SCENE_INSTANCE_BUDGET");
    }
    void setInstance(Instance value,std::uint64_t expectedRevision){
        checkBlockoutMutation(expectedRevision);
        require(revision<MaxRevision,"SCENE_REVISION_EXHAUSTED");
        auto candidate=*this;
        auto it=std::find_if(candidate.instances.begin(),candidate.instances.end(),[&](const auto& i){return i.id==value.id;});
        if(it==candidate.instances.end())candidate.instances.push_back(std::move(value));else *it=std::move(value);
        candidate.validateInstances();
        instances=std::move(candidate.instances);++revision;
    }
    void eraseInstance(const std::string& name,std::uint64_t expectedRevision){
        checkBlockoutMutation(expectedRevision);
        const auto it=std::find_if(instances.begin(),instances.end(),[&](const auto& i){return i.id==name;});
        require(it!=instances.end(),"SCENE_INSTANCE_MISSING");
        require(revision<MaxRevision,"SCENE_REVISION_EXHAUSTED");
        instances.erase(it);++revision;
    }
    // Select by role and translate every matching source prism (copies follow).
    std::size_t moveRole(const std::string& role,const std::array<double,3>& offset,std::uint64_t expectedRevision){
        checkBlockoutMutation(expectedRevision);
        require(slug(role,1,32,true),"BLOCKOUT_ROLE");
        for(double v:offset)BlockoutPrism::finite(v,1000.,"BLOCKOUT_ORIGIN");
        auto candidate=prisms;std::size_t moved=0;
        for(auto& p:candidate)if(p.role==role){for(int i=0;i<3;++i)p.origin[i]+=offset[i];p.cook();++moved;}
        auto movedModels=models;
        for(auto& m:movedModels)if(m.role==role){
            for(int i=0;i<3;++i){m.origin[i]+=offset[i];BlockoutPrism::finite(m.origin[i],100000.,"BLOCKOUT_ORIGIN");}
            ++moved;}
        require(moved>0,"ANVIL_ROLE_SELECTION_EMPTY");
        require(revision<MaxRevision,"SCENE_REVISION_EXHAUSTED");
        prisms=std::move(candidate);models=std::move(movedModels);++revision;return moved;
    }
    // Insert or replace a direct-edit model by entity id.
    void setModel(EditModel value,std::uint64_t expectedRevision){
        checkBlockoutMutation(expectedRevision);
        validateModel(value);
        require(std::none_of(prisms.begin(),prisms.end(),[&](const auto& p){return p.id==value.id;}),
            "SCENE_ENTITY_ID_DUPLICATE");
        auto it=std::find_if(models.begin(),models.end(),[&](const auto& m){return m.id==value.id;});
        if(it!=models.end()&&it->role==value.role&&it->origin==value.origin&&it->yaw==value.yaw&&it->recipe==value.recipe)return;
        require(it!=models.end()||models.size()<MaxModels,"SCENE_MODEL_BUDGET");
        require(revision<MaxRevision,"SCENE_REVISION_EXHAUSTED");
        auto candidate=models;
        auto ct=std::find_if(candidate.begin(),candidate.end(),[&](const auto& m){return m.id==value.id;});
        if(ct==candidate.end())candidate.push_back(std::move(value));else *ct=std::move(value);
        std::swap(models,candidate);
        try{validateInstances();}catch(...){std::swap(models,candidate);throw;}
        ++revision;
    }
    void eraseModel(const std::string& object,std::uint64_t expectedRevision){
        checkBlockoutMutation(expectedRevision);
        const auto it=std::find_if(models.begin(),models.end(),[&](const auto& m){return m.id==object;});
        require(it!=models.end(),"BLOCKOUT_TARGET_MISSING");
        require(revision<MaxRevision,"SCENE_REVISION_EXHAUSTED");
        models.erase(it);++revision;
        validateInstances();
    }
    static Instance decodeInstance(const Json& item){
        fields(item,{"id","role","placements"});
        Instance inst{string(item["id"],1,32),string(item["role"],1,32),{}};
        const auto& all=item["placements"];
        require(all.IsArray()&&!all.Empty()&&all.Size()<=MaxInstancePlacements,"SCENE_INSTANCE_PLACEMENTS");
        for(const auto& row:all.GetArray()){
            fields(row,{"id","origin","yaw_degrees"});
            InstancePlacement pl{string(row["id"],1,32),{},0};
            require(row["origin"].IsArray()&&row["origin"].Size()==3,"BLOCKOUT_ORIGIN");
            for(unsigned i=0;i<3;++i)pl.origin[i]=coordinate(row["origin"][i]);
            pl.yaw=coordinate(row["yaw_degrees"]);
            inst.placements.push_back(std::move(pl));
        }
        return inst;
    }
    void insertPrism(BlockoutPrism prism,std::uint64_t expectedRevision){
        checkBlockoutMutation(expectedRevision);
        require(revision<MaxRevision,"SCENE_REVISION_EXHAUSTED");
        require(prisms.size()<MaxPrisms,"SCENE_BLOCKOUT_BUDGET");
        require(std::none_of(prisms.begin(),prisms.end(),[&](const auto& v){return v.id==prism.id;}),
            "SCENE_ENTITY_ID_DUPLICATE");
        prism.cook();
        prisms.push_back(std::move(prism));++revision;
    }
    // Move the front cap along its normal; the back cap and the existing
    // semantic side handles remain anchored. No mutation on invalid/stale input.
    void setPrismDepth(const std::string& object,double value,std::uint64_t expectedRevision){
        checkBlockoutMutation(expectedRevision);
        auto prism=std::find_if(prisms.begin(),prisms.end(),[&](const auto& p){return p.id==object;});
        require(prism!=prisms.end(),"BLOCKOUT_TARGET_MISSING");
        BlockoutPrism::finite(value,1000.,"BLOCKOUT_DEPTH");
        require(value>=.02,"BLOCKOUT_DEPTH");
        if(value==prism->depth)return;
        if(prism->finish.mode!=BlockoutPrism::ProfileFinish::Mode::Straight){
            auto candidate=*prism;
            candidate.depth=value;
            replacePrism(std::move(candidate),expectedRevision);
            return;
        }
        require(revision<MaxRevision,"SCENE_REVISION_EXHAUSTED");
        prism->depth=value;++revision;
    }
    void replacePrism(BlockoutPrism value,std::uint64_t expectedRevision){
        checkBlockoutMutation(expectedRevision);
        auto existing=std::find_if(prisms.begin(),prisms.end(),[&](const auto& p){return p.id==value.id;});
        require(existing!=prisms.end(),"BLOCKOUT_TARGET_MISSING");
        value.cook();
        if(existing->role==value.role&&existing->origin==value.origin&&existing->depth==value.depth&&
            existing->yawDegrees==value.yawDegrees&&existing->finish==value.finish&&existing->polar==value.polar&&
            existing->ring.size()==value.ring.size()&&
            std::equal(existing->ring.begin(),existing->ring.end(),value.ring.begin(),
                [](const auto& a,const auto& b){return a.id==b.id&&a.point==b.point;}))return;
        require(revision<MaxRevision,"SCENE_REVISION_EXHAUSTED");
        *existing=std::move(value);++revision;
        validateInstances();
    }
    void erasePrism(const std::string& object,std::uint64_t expectedRevision){
        checkBlockoutMutation(expectedRevision);
        const auto prism=std::find_if(prisms.begin(),prisms.end(),[&](const auto& p){return p.id==object;});
        require(prism!=prisms.end(),"BLOCKOUT_TARGET_MISSING");
        require(revision<MaxRevision,"SCENE_REVISION_EXHAUSTED");
        prisms.erase(prism);++revision;
        validateInstances(); // callers mutate a transaction copy; an orphaned instance rejects it
    }
    std::string encode() const {
        validate();rapidjson::StringBuffer buffer;JsonWriter writer(buffer);
        writer.StartObject();writer.Key("schema");writer.String("solum.scene.authoring");
        writer.Key("version");writer.Uint(mapProfile=="empty"?1:mapProfile=="meadow"?2:3);writer.Key("documentId");writeString(writer,id);
        writer.Key("revision");writer.Uint64(revision);
        writer.Key("entities");writer.StartArray();
        for(const auto& p:prisms){
            writer.StartObject();
            writer.Key("id");writeString(writer,p.id);
            writer.Key("kind");writer.String("blockout.prism");
            if(!p.role.empty()){writer.Key("role");writeString(writer,p.role);}
            writer.Key("origin");writer.StartArray();for(double a:p.origin)writer.Double(a);writer.EndArray();
            writer.Key("depth");writer.Double(p.depth);
            writer.Key("yawDegrees");writer.Double(p.yawDegrees);
            writer.Key("ring");writer.StartArray();
            for(const auto& c:p.ring){
                writer.StartArray();writer.Uint(c.id);writer.Double(c.point[0]);writer.Double(c.point[1]);writer.EndArray();
            }
            writer.EndArray();
            if(p.polar.count){
                writer.Key("polar");writer.StartObject();writer.Key("count");writer.Uint(p.polar.count);
                writer.Key("phase");writer.Double(p.polar.phase);
                writer.Key("pivot");writer.StartArray();for(auto a:p.polar.pivot)writer.Double(a);
                writer.EndArray();writer.EndObject();
            }
            if(p.finish.mode!=BlockoutPrism::ProfileFinish::Mode::Straight){
                writer.Key("finish");writer.StartObject();
                writer.Key("mode");writer.String(finishName(p.finish.mode));
                if(p.finish.mode!=BlockoutPrism::ProfileFinish::Mode::Loft&&
                    p.finish.mode!=BlockoutPrism::ProfileFinish::Mode::Warp&&
                    p.finish.mode!=BlockoutPrism::ProfileFinish::Mode::Pierced&&
                    p.finish.mode!=BlockoutPrism::ProfileFinish::Mode::Spine&&!p.sweepMode()&&
                    p.finish.mode!=BlockoutPrism::ProfileFinish::Mode::Revolve){
                    writer.Key("amount");writer.Double(p.finish.amount);
                }
                writer.Key("steps");writer.Uint(p.finish.steps);
                if(p.finish.mode==BlockoutPrism::ProfileFinish::Mode::Loft){
                    writer.Key("stations");writer.StartArray();
                    for(const auto& k:p.finish.stations){
                        writer.StartArray();for(double component:k)writer.Double(component);writer.EndArray();
                    }
                    writer.EndArray();
                    if(!p.finish.stamps.empty()){
                        writer.Key("frontStamps");writer.StartArray();
                        for(const auto& stamp:p.finish.stamps){
                            writer.StartArray();for(double v:stamp)writer.Double(v);writer.EndArray();
                        }
                        writer.EndArray();
                    }
                    if(p.finish.radial.samples){
                        const auto& r=p.finish.radial;
                        writer.Key("radial");writer.StartObject();
                        writer.Key("samples");writer.Uint(r.samples);
                        writer.Key("pivot");writer.StartArray();
                        for(auto v:r.pivot)writer.Double(v);
                        writer.EndArray();
                        writer.Key("weights");writer.StartArray();
                        for(const auto& row:r.weights){
                            writer.StartArray();for(auto v:row)writer.Double(v);writer.EndArray();
                        }
                        writer.EndArray();writer.EndObject();
                    }
                }else if(p.finish.mode==BlockoutPrism::ProfileFinish::Mode::Warp||
                         p.finish.mode==BlockoutPrism::ProfileFinish::Mode::Pierced){
                    writer.Key("stamps");writer.StartArray();
                    for(const auto& stamp:p.finish.stamps){
                        writer.StartArray();for(double component:stamp)writer.Double(component);writer.EndArray();
                    }
                    writer.EndArray();
                    if(p.finish.mode==BlockoutPrism::ProfileFinish::Mode::Pierced){
                        writer.Key("holes");writer.StartArray();
                        for(const auto& hole:p.finish.holes){
                            writer.StartArray();
                            for(const auto& c:hole){
                                writer.StartArray();writer.Uint(c.id);writer.Double(c.point[0]);
                                writer.Double(c.point[1]);writer.EndArray();
                            }
                            writer.EndArray();
                        }
                        writer.EndArray();
                    }
                }else if(p.finish.mode==BlockoutPrism::ProfileFinish::Mode::Spine||p.finish.mode==BlockoutPrism::ProfileFinish::Mode::Sweep||
                         p.finish.mode==BlockoutPrism::ProfileFinish::Mode::SweepLoop){
                    writer.Key("guide");writer.StartArray();
                    for(auto x:p.finish.guide)writer.Double(x);
                    writer.EndArray();writer.Key("knots");writer.StartArray();
                    for(const auto& row:p.finish.knots){
                        writer.StartArray();for(auto x:row)writer.Double(x);writer.EndArray();
                    }
                    writer.EndArray();
                }else if(p.finish.mode==BlockoutPrism::ProfileFinish::Mode::Hollow&&!p.finish.annular.empty()){
                    writer.Key("rings");writer.StartArray();
                    for(const auto& r:p.finish.annular){
                        writer.StartArray();for(double v:r)writer.Double(v);writer.EndArray();
                    }
                    writer.EndArray();
                }
                writer.EndObject();
            }
            writer.EndObject();
        }
        writer.EndArray();
        if(!instances.empty()){
            writer.Key("instances");writer.StartArray();
            for(const auto& inst:instances){
                writer.StartObject();writer.Key("id");writeString(writer,inst.id);
                writer.Key("role");writeString(writer,inst.role);
                writer.Key("placements");writer.StartArray();
                for(const auto& pl:inst.placements){
                    writer.StartObject();writer.Key("id");writeString(writer,pl.id);
                    writer.Key("origin");writer.StartArray();for(double a:pl.origin)writer.Double(a);writer.EndArray();
                    writer.Key("yaw_degrees");writer.Double(pl.yaw);writer.EndObject();
                }
                writer.EndArray();writer.EndObject();
            }
            writer.EndArray();
        }
        if(!models.empty()){
            writer.Key("models");writer.StartArray();
            for(const auto& m:models){
                writer.StartObject();writer.Key("id");writeString(writer,m.id);
                if(!m.role.empty()){writer.Key("role");writeString(writer,m.role);}
                writer.Key("origin");writer.StartArray();for(double a:m.origin)writer.Double(a);writer.EndArray();
                writer.Key("yaw_degrees");writer.Double(m.yaw);
                writer.Key("recipe");writer.RawValue(m.recipe.data(),m.recipe.size(),rapidjson::kObjectType);
                writer.EndObject();
            }
            writer.EndArray();
        }
        writer.Key("environment");writer.String(mapProfile=="meadow"?"project":"none");
        if(mapProfile!="empty"){writer.Key("mapProfile");writeString(writer,mapProfile);}
        writer.EndObject();
        require(buffer.GetSize()<=(mapProfile=="blockout"?MaxBlockoutBytes:4096),
            "DOCUMENT_BYTE_BUDGET");
        return buffer.GetString();
    }
    static SceneDocument decode(const std::string& bytes){
        const auto raw=parse(bytes,MaxBlockoutBytes);
        require(raw.HasMember("version")&&raw["version"].IsUint(),"SCENE_VERSION_UNSUPPORTED");
        const auto version=raw["version"].GetUint();
        require(version>=1&&version<=3,"SCENE_VERSION_UNSUPPORTED");
        require(version==3||bytes.size()<=4096,"DOCUMENT_BYTE_BUDGET");
        if(version==1)fields(raw,{"schema","version","documentId","revision","entities","environment"});
        else if(version==3&&raw.HasMember("instances")&&raw.HasMember("models"))
            fields(raw,{"schema","version","documentId","revision","entities","environment","mapProfile","instances","models"});
        else if(version==3&&raw.HasMember("instances"))
            fields(raw,{"schema","version","documentId","revision","entities","environment","mapProfile","instances"});
        else if(version==3&&raw.HasMember("models"))
            fields(raw,{"schema","version","documentId","revision","entities","environment","mapProfile","models"});
        else fields(raw,{"schema","version","documentId","revision","entities","environment","mapProfile"});
        require(string(raw["schema"])=="solum.scene.authoring","SCENE_SCHEMA_UNSUPPORTED");
        require(raw["revision"].IsUint64(),"SCENE_REVISION_INVALID");
        require(raw["entities"].IsArray()&&(version==3||raw["entities"].Empty()),"SCENE_ENTITY_PROFILE_UNSUPPORTED");
        require(string(raw["environment"])==(version==2?"project":"none"),"SCENE_ENVIRONMENT_PROFILE_UNSUPPORTED");
        SceneDocument result{string(raw["documentId"],42,42),raw["revision"].GetUint64()};
        if(version==2){result.mapProfile=string(raw["mapProfile"]);require(result.mapProfile=="meadow","SCENE_MAP_PROFILE_UNSUPPORTED");}
        if(version==3){
            result.mapProfile=string(raw["mapProfile"]);require(result.mapProfile=="blockout","SCENE_MAP_PROFILE_UNSUPPORTED");
            require(raw["entities"].Size()<=MaxPrisms,"SCENE_BLOCKOUT_BUDGET");
            for(const auto& item:raw["entities"].GetArray())result.prisms.push_back(decodePrism(item));
            if(raw.HasMember("instances")){
                const auto& all=raw["instances"];
                require(all.IsArray()&&!all.Empty()&&all.Size()<=MaxInstances,"SCENE_INSTANCE_BUDGET");
                for(const auto& item:all.GetArray())result.instances.push_back(decodeInstance(item));
            }
            if(raw.HasMember("models")){
                const auto& all=raw["models"];
                require(all.IsArray()&&!all.Empty()&&all.Size()<=MaxModels,"SCENE_MODEL_BUDGET");
                for(const auto& item:all.GetArray())result.models.push_back(decodeModel(item));
            }
        }
        result.validate();return result;
    }
    static EditModel decodeModel(const Json& item){
        require(item.IsObject(),"SCENE_MODEL_INVALID");
        if(item.HasMember("role"))fields(item,{"id","role","origin","yaw_degrees","recipe"});
        else fields(item,{"id","origin","yaw_degrees","recipe"});
        EditModel m;
        m.id=string(item["id"],43,43);
        if(item.HasMember("role"))m.role=string(item["role"],1,32);
        const auto& o=item["origin"];
        require(o.IsArray()&&o.Size()==3,"BLOCKOUT_ORIGIN");
        for(unsigned i=0;i<3;++i){require(o[i].IsNumber(),"BLOCKOUT_NUMBER_REQUIRED");m.origin[i]=o[i].GetDouble();}
        require(item["yaw_degrees"].IsNumber(),"BLOCKOUT_NUMBER_REQUIRED");
        m.yaw=item["yaw_degrees"].GetDouble();
        require(item["recipe"].IsObject(),"RECIPE_TYPE");
        rapidjson::StringBuffer buf;JsonWriter w(buf);
        require(item["recipe"].Accept(w),"RECIPE_TYPE");
        m.recipe.assign(buf.GetString(),buf.GetSize());
        validateModel(m);
        return m;
    }
    static BlockoutPrism decodePrism(const Json& item){
        const bool finish=item.IsObject()&&item.HasMember("finish");
        const bool polar=item.IsObject()&&item.HasMember("polar");
        const bool role=item.IsObject()&&item.HasMember("role");
        if(role&&finish&&polar)fields(item,{"id","kind","role","origin","depth","yawDegrees","ring","finish","polar"});
        else if(role&&finish)fields(item,{"id","kind","role","origin","depth","yawDegrees","ring","finish"});
        else if(role&&polar)fields(item,{"id","kind","role","origin","depth","yawDegrees","ring","polar"});
        else if(role)fields(item,{"id","kind","role","origin","depth","yawDegrees","ring"});
        else if(finish&&polar)fields(item,{"id","kind","origin","depth","yawDegrees","ring","finish","polar"});
        else if(finish)fields(item,{"id","kind","origin","depth","yawDegrees","ring","finish"});
        else if(polar)fields(item,{"id","kind","origin","depth","yawDegrees","ring","polar"});
        else fields(item,{"id","kind","origin","depth","yawDegrees","ring"});
        require(string(item["kind"])=="blockout.prism","SCENE_ENTITY_KIND_UNSUPPORTED");
        BlockoutPrism p;p.id=string(item["id"],43,43);
        if(role)p.role=string(item["role"],1,32);
        require(item["origin"].IsArray()&&item["origin"].Size()==3,"BLOCKOUT_ORIGIN");
        for(unsigned i=0;i<3;++i)p.origin[i]=coordinate(item["origin"][i]);
        p.depth=coordinate(item["depth"]);p.yawDegrees=coordinate(item["yawDegrees"]);
        require(item["ring"].IsArray()&&item["ring"].Size()<=BlockoutPrism::MaxCorners,"BLOCKOUT_RING_BUDGET");
        for(const auto& corner:item["ring"].GetArray()){
            require(corner.IsArray()&&corner.Size()==3&&corner[0].IsUint(),"BLOCKOUT_CORNER_FORMAT");
            p.ring.push_back({corner[0].GetUint(),{coordinate(corner[1]),coordinate(corner[2])}});
        }
        if(polar){
            const auto& r=item["polar"];
            fields(r,{"count","pivot","phase"});
            require(r["count"].IsUint()&&r["count"].GetUint()>=2,"ANVIL_POLAR_BUDGET");
            require(r["pivot"].IsArray()&&r["pivot"].Size()==2,"ANVIL_POLAR_PIVOT");
            p.polar.count=r["count"].GetUint();
            p.polar.pivot={coordinate(r["pivot"][0]),coordinate(r["pivot"][1])};
            p.polar.phase=coordinate(r["phase"]);
        }
        if(finish){
            const auto& value=item["finish"];
            using Mode=BlockoutPrism::ProfileFinish::Mode;
            require(value.IsObject()&&value.HasMember("mode"),"ANVIL_FINISH_MODE");
            const auto name=string(value["mode"],1,24);
            const bool loft=name=="loft";
            const bool warp=name=="warp";
            const bool pierced=name=="pierced";
            const bool spine=name=="spine"||name=="sweep"||name=="sweep_loop";
            const bool revolve=name=="revolve";
            if(loft&&value.HasMember("frontStamps"))fields(value,{"mode","steps","stations","frontStamps"});
            else if(loft&&value.HasMember("radial"))fields(value,{"mode","steps","stations","radial"});
            else if(loft)fields(value,{"mode","steps","stations"});
            else if(warp)fields(value,{"mode","steps","stamps"});
            else if(pierced)fields(value,{"mode","steps","stamps","holes"});
            else if(spine)fields(value,{"mode","steps","guide","knots"});
            else if(name=="hollow"&&value.HasMember("rings"))fields(value,{"mode","steps","amount","rings"});
            else if(revolve)fields(value,{"mode","steps"});
            else fields(value,{"mode","amount","steps"});
            require(loft||warp||pierced||spine||revolve||name=="hollow"||name=="round_caps"||name=="arc_vertical"||name=="arc_horizontal","ANVIL_FINISH_MODE");
            p.finish.mode=revolve?Mode::Revolve:loft?Mode::Loft:warp?Mode::Warp:pierced?Mode::Pierced:name=="sweep"?Mode::Sweep:name=="sweep_loop"?Mode::SweepLoop:spine?Mode::Spine:name=="hollow"?Mode::Hollow:name=="round_caps"?Mode::RoundCaps:
                name=="arc_vertical"?Mode::ArcVertical:Mode::ArcHorizontal;
            require(value["steps"].IsUint(),"ANVIL_FINISH_STEPS");
            p.finish.steps=value["steps"].GetUint();
            if(loft){
                const auto& stations=value["stations"];
                require(stations.IsArray()&&stations.Size()>=2&&stations.Size()<=16,"ANVIL_LOFT_STATIONS");
                for(const auto& row:stations.GetArray()){
                    require(row.IsArray()&&row.Size()==5,"ANVIL_LOFT_STATION_FORMAT");
                    BlockoutPrism::ProfileFinish::Station station;
                    for(unsigned i=0;i<station.size();++i)station[i]=coordinate(row[i]);
                    p.finish.stations.push_back(station);
                }
                if(value.HasMember("frontStamps")){
                    const auto& stamps=value["frontStamps"];
                    require(stamps.IsArray()&&!stamps.Empty()&&stamps.Size()<=8,"ANVIL_WARP_BUDGET");
                    for(const auto& row:stamps.GetArray()){
                        require(row.IsArray()&&row.Size()==5,"ANVIL_WARP_STAMP");
                        BlockoutPrism::ProfileFinish::Stamp stamp;
                        for(unsigned i=0;i<stamp.size();++i)stamp[i]=coordinate(row[i]);
                        p.finish.stamps.push_back(stamp);
                    }
                }
                if(value.HasMember("radial")){
                    const auto& r=value["radial"];
                    fields(r,{"samples","pivot","weights"});
                    require(r["samples"].IsUint()&&r["samples"].GetUint()>=1&&
                            r["samples"].GetUint()<=6,"ANVIL_RADIAL_SAMPLES");
                    require(r["pivot"].IsArray()&&r["pivot"].Size()==2,"ANVIL_RADIAL_PIVOT");
                    p.finish.radial.samples=r["samples"].GetUint();
                    p.finish.radial.pivot={coordinate(r["pivot"][0]),coordinate(r["pivot"][1])};
                    require(r["weights"].IsArray()&&r["weights"].Size()==stations.Size(),"ANVIL_RADIAL_SHAPE");
                    for(const auto& row:r["weights"].GetArray()){
                        require(row.IsArray()&&row.Size()==p.ring.size(),"ANVIL_RADIAL_SHAPE");
                        std::vector<double> weights;weights.reserve(row.Size());
                        for(const auto& w:row.GetArray())weights.push_back(coordinate(w));
                        p.finish.radial.weights.push_back(std::move(weights));
                    }
                }
            }else if(warp||pierced){
                const auto& stamps=value["stamps"];
                require(stamps.IsArray()&&(pierced||!stamps.Empty())&&stamps.Size()<=8,"ANVIL_WARP_BUDGET");
                for(const auto& row:stamps.GetArray()){
                    require(row.IsArray()&&row.Size()==5,"ANVIL_WARP_STAMP");
                    BlockoutPrism::ProfileFinish::Stamp stamp;
                    for(unsigned i=0;i<stamp.size();++i)stamp[i]=coordinate(row[i]);
                    p.finish.stamps.push_back(stamp);
                }
                if(pierced){
                    const auto& all=value["holes"];
                    require(all.IsArray()&&!all.Empty()&&all.Size()<=8,"ANVIL_PIERCE_BUDGET");
                    for(const auto& h:all.GetArray()){
                        require(h.IsArray()&&h.Size()>=3&&h.Size()<=BlockoutPrism::MaxCorners,"ANVIL_PIERCE_BUDGET");
                        std::vector<BlockoutPrism::Corner> hole;
                        for(const auto& row:h.GetArray()){
                            require(row.IsArray()&&row.Size()==3&&row[0].IsUint(),"BLOCKOUT_CORNER_FORMAT");
                            hole.push_back({row[0].GetUint(),{coordinate(row[1]),coordinate(row[2])}});
                        }
                        p.finish.holes.push_back(std::move(hole));
                    }
                }
            }else if(spine){
                const auto& guide=value["guide"];
                require(guide.IsArray()&&guide.Size()==3,"ANVIL_SPINE_GUIDE");
                for(unsigned i=0;i<3;++i)p.finish.guide[i]=coordinate(guide[i]);
                const auto& knots=value["knots"];
                require(knots.IsArray()&&knots.Size()>=2&&knots.Size()<=16,"ANVIL_SPINE_BUDGET");
                for(const auto& row:knots.GetArray()){
                    BlockoutPrism::ProfileFinish::Knot knot;
                    require(row.IsArray()&&row.Size()==knot.size(),"ANVIL_SPINE_KNOT_FORMAT");
                    for(unsigned i=0;i<knot.size();++i)knot[i]=coordinate(row[i]);
                    p.finish.knots.push_back(knot);
                }
            }else if(revolve){
            }else {
                p.finish.amount=coordinate(value["amount"]);
                if(value.HasMember("rings")){
                    const auto& rings=value["rings"];
                    require(rings.IsArray()&&rings.Size()>=2&&rings.Size()<=12,"ANVIL_ANNULAR_STATIONS");
                    for(const auto& row:rings.GetArray()){
                        require(row.IsArray()&&row.Size()==3,"ANVIL_ANNULAR_STATION_RANGE");
                        p.finish.annular.push_back({coordinate(row[0]),coordinate(row[1]),coordinate(row[2])});
                    }
                }
            }
        }
        return p; // insert, replace and document admission validate geometry.
    }
private:
    static const char* finishName(BlockoutPrism::ProfileFinish::Mode mode){
        using Mode=BlockoutPrism::ProfileFinish::Mode;
        if(mode==Mode::RoundCaps)return "round_caps";
        if(mode==Mode::ArcVertical)return "arc_vertical";
        if(mode==Mode::ArcHorizontal)return "arc_horizontal";
        if(mode==Mode::Loft)return "loft";
        if(mode==Mode::Hollow)return "hollow";
        if(mode==Mode::Warp)return "warp";
        if(mode==Mode::Pierced)return "pierced";
        if(mode==Mode::Spine)return "spine";
        if(mode==Mode::Sweep)return "sweep";
        if(mode==Mode::SweepLoop)return "sweep_loop";
        if(mode==Mode::Revolve)return "revolve";
        throw ContractError("ANVIL_FINISH_MODE");
    }
    static double coordinate(const Json& value){
        require(value.IsNumber(),"BLOCKOUT_NUMBER_REQUIRED");
        return value.GetDouble();
    }
    void checkBlockoutMutation(std::uint64_t expectedRevision)const{
        require(mapProfile=="blockout","SCENE_MAP_PROFILE_UNSUPPORTED");
        require(revision==expectedRevision,"SCENE_REVISION_STALE");
    }
};
} // namespace solum::creator
