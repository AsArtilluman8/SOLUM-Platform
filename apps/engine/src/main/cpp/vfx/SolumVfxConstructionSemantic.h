#pragma once
// Cold authoring-source lowering, not a simulation, renderer, graph UI or ML
// inference. Migrates the established construction/v1 anchor/phase contract.
// Resource preparation and the final recipe/capability admission remain owned
// by their existing consumers; success here never asserts visual acceptance.
#include <rapidjson/document.h>
#include <array>
#include <functional>
#include <string>
#include <unordered_map>
#include <unordered_set>
#include <cmath>

namespace solum::vfx::construction {
class SemanticProgram {
    using V=rapidjson::Value;
    using A=rapidjson::Document::AllocatorType;
    static void need(bool condition,const char* reason){if(!condition)throw reason;}
    static bool number(const V& v,double lo,double hi){return v.IsNumber()&&std::isfinite(v.GetDouble())&&v.GetDouble()>=lo&&v.GetDouble()<=hi;}
    static bool text(const V& v){return v.IsString();}
    static std::string str(const V& v){need(text(v),"SEMANTIC_STRING");return {v.GetString(),v.GetStringLength()};}
    static bool identifier(const V& v) {
        if(!text(v)||v.GetStringLength()<1||v.GetStringLength()>64)return false;
        auto s=str(v);if(!((s[0]>='a'&&s[0]<='z')||(s[0]>='A'&&s[0]<='Z')))return false;
        for(char c:s)if(!((c>='a'&&c<='z')||(c>='A'&&c<='Z')||(c>='0'&&c<='9')||c=='_'))return false;
        return true;
    }
    static void fields(const V& v,std::initializer_list<const char*> allowed,std::initializer_list<const char*> required) {
        need(v.IsObject(),"SEMANTIC_OBJECT");
        for(auto key:required)need(v.HasMember(key),"SEMANTIC_REQUIRED_FIELD");
        for(auto i=v.MemberBegin();i!=v.MemberEnd();++i) {
            bool found=false;for(auto key:allowed)if(i->name==key){found=true;break;}
            need(found,"SEMANTIC_UNKNOWN_FIELD");
        }
    }
    static std::array<double,3> vector(const V& v) {
        need(v.IsArray()&&v.Size()==3,"SEMANTIC_VECTOR");std::array<double,3> out{};
        for(int i=0;i<3;i++){need(number(v[i],-10000,10000),"SEMANTIC_VECTOR");out[i]=v[i].GetDouble();}return out;
    }
    static V copy(const V& value,A& a){V out;out.CopyFrom(value,a);return out;}
    static void tint(const V& value) {
        need(value.IsArray()&&value.Size()==4,"SEMANTIC_INSTANCE_TINT");
        for(unsigned i=0;i<4;i++)need(number(value[i],0,i==3?1:100),"SEMANTIC_INSTANCE_TINT");
    }
    static V vec(const std::array<double,3>& values,A& a){V out(rapidjson::kArrayType);for(double v:values)out.PushBack(v,a);return out;}
    static V plus(const std::array<double,3>& left,const V* right,A& a) {
        auto out=left;auto r=right?vector(*right):std::array<double,3>{};
        for(int i=0;i<3;i++){need(std::isfinite(left[i])&&std::abs(left[i])<=10000,"SEMANTIC_VECTOR");out[i]+=r[i];}
        return vec(out,a);
    }
    static void put(V& object,const char* key,V value,A& a) {
        if(object.HasMember(key))object[key]=std::move(value);
        else object.AddMember(V(key,a).Move(),value.Move(),a);
    }
    static double remap(double normalized,double start,double span) {
        // The established cold contract performs two IEEE double operations.
        // ARM FMA contraction rounds once instead and changes saved key times.
        // This bounded cold store prevents contraction WITHOUT changing flags
        // or arithmetic of the existing per-frame geometry/particle executor.
        volatile double product=normalized*span;
        return start+product;
    }
    static V curve(const V& values,double start,double span,A& a) {
        need(values.IsArray()&&values.Size()>=1&&values.Size()<=32,"SEMANTIC_KEY_BUDGET");
        V out(rapidjson::kArrayType);double last=-1;
        for(const auto& row:values.GetArray()) {
            need(row.IsArray()&&row.Size()==2&&number(row[0],0,1)&&number(row[1],-10000,10000),"SEMANTIC_KEY_VALUE");
            double t=row[0].GetDouble();need(t>last,"SEMANTIC_KEY_ORDER");last=t;
            V point(rapidjson::kArrayType);point.PushBack(remap(t,start,span),a);point.PushBack(row[1].GetDouble(),a);out.PushBack(point,a);
        }
        return out;
    }
    static V animation(const V& value,double start,double span,A& a) {
        fields(value,{"visibility","radius","angle"},{});V result(rapidjson::kObjectType);
        for(auto it=value.MemberBegin();it!=value.MemberEnd();++it)result.AddMember(copy(it->name,a),curve(it->value,start,span,a),a);
        return result;
    }
    static double normalizedMax(const V& v,bool positive) {
        if(!v.IsArray()){need(number(v,positive?.00001:0,1),"SEMANTIC_NORMALIZED_TIME");return v.GetDouble();}
        need(v.Size()==1||v.Size()==2,"SEMANTIC_NORMALIZED_TIME");double last=-1;
        for(const auto& x:v.GetArray()){need(number(x,positive?.00001:0,1)&&x.GetDouble()>=last,"SEMANTIC_NORMALIZED_TIME");last=x.GetDouble();}return last;
    }
    static V time(const V& v,double start,double span,A& a) {
        if(!v.IsArray())return V(remap(v.GetDouble(),start,span));
        V out(rapidjson::kArrayType);for(const auto& x:v.GetArray())out.PushBack(remap(x.GetDouble(),start,span),a);return out;
    }
public:
    struct Result {rapidjson::Document recipe,report;};
    // The two migrated reducer operations have a single native owner. Return a
    // new proposal; never mutate an existing source or bypass final admission.
    static const char* edit(const V& source,const V& command,unsigned expected,rapidjson::Document& output) {
        try {
            need(source.IsObject()&&source.HasMember("revision")&&source["revision"].IsUint(),"SEMANTIC_REVISION");
            need(source["revision"].GetUint()==expected,"SEMANTIC_STALE_REVISION");
            Result original;if(auto reason=lower(source,original))return reason;
            need(command.IsObject()&&command.HasMember("op"),"SEMANTIC_EDIT_OBJECT");
            auto op=str(command["op"]);
            rapidjson::Document candidate;candidate.CopyFrom(source,candidate.GetAllocator());auto& a=candidate.GetAllocator();
            if(op=="move_anchor") {
                fields(command,{"op","id","delta"},{"op","id","delta"});
                auto target=str(command["id"]);auto delta=vector(command["delta"]);V* match=nullptr;
                for(auto& anchor:candidate["anchors"].GetArray())if(str(anchor["id"])==target)match=&anchor;
                need(match,"SEMANTIC_EDIT_ANCHOR_ID");
                (*match)["position"]=plus(vector((*match)["position"]),&command["delta"],a);
                (void)delta; // vector admission explicit before target lookup
            } else if(op=="delay_all") {
                fields(command,{"op","seconds"},{"op","seconds"});
                need(number(command["seconds"],0,10),"SEMANTIC_EDIT_DELAY");double seconds=command["seconds"].GetDouble();
                for(auto& phase:candidate["phases"].GetArray()) {
                    phase["start"].SetDouble(phase["start"].GetDouble()+seconds);
                    phase["end"].SetDouble(phase["end"].GetDouble()+seconds);
                }
                auto& duration=candidate["scene"]["duration"];duration.SetDouble(duration.GetDouble()+seconds);
            } else if(op=="set_layer_tint") {
                fields(command,{"op","id","rgba"},{"op","id","rgba"});
                tint(command["rgba"]);auto target=str(command["id"]);V* match=nullptr;
                for(auto& layer:candidate["layers"].GetArray())if(str(layer["id"])==target)match=&layer;
                need(match,"SEMANTIC_EDIT_LAYER_ID");
                need(str((*match)["node"]["op"])!="light","SEMANTIC_INSTANCE_TINT_RENDERER");
                put(*match,"instance_tint",copy(command["rgba"],a),a);
            } else return "SEMANTIC_EDIT_CAPABILITY";
            need(candidate["provenance"].IsObject(),"SEMANTIC_EDIT_PROVENANCE");
            put(candidate["provenance"],"last_edit",copy(command,a),a);
            candidate["revision"].SetUint(expected+1);
            Result checked;if(auto reason=lower(candidate,checked))return reason;
            output=std::move(candidate);return nullptr;
        }catch(const char* reason){return reason;}
    }
    // Caller must already apply bounded duplicate-key/UTF8/tree admission.
    // Failures leave the previous result intact. No source mutation.
    static const char* lower(const V& source,Result& output) {
        try {
            fields(source,{"schema","revision","scene","anchors","phases","layers","provenance"},
                {"schema","revision","scene","anchors","phases","layers","provenance"});
            need(str(source["schema"])=="solum.vfx.construction/v1","SEMANTIC_SCHEMA");
            need(source["revision"].IsUint()&&source["revision"].GetUint()<=100000,"SEMANTIC_REVISION");
            const auto& scene=source["scene"];
            need(scene.IsObject()&&!scene.HasMember("nodes"),"SEMANTIC_SCENE_SECOND_NODE_TRUTH");
            need(scene.HasMember("duration")&&number(scene["duration"],.01,30),"SEMANTIC_DURATION");
            const double duration=scene["duration"].GetDouble();
            const auto& anchors=source["anchors"];const auto& phases=source["phases"];const auto& layers=source["layers"];
            for(const V* list:{&anchors,&phases,&layers})need(list->IsArray()&&list->Size()>=1&&list->Size()<=64,"SEMANTIC_GRAPH_BUDGET");
            std::unordered_map<std::string,const V*> raw;
            std::unordered_map<std::string,std::array<double,3>> positions;
            std::unordered_set<std::string> visiting;
            for(const auto& anchor:anchors.GetArray()) {
                fields(anchor,{"id","position","parent"},{"id","position"});
                need(identifier(anchor["id"])&&raw.emplace(str(anchor["id"]),&anchor).second,"SEMANTIC_ANCHOR_ID");
                vector(anchor["position"]);
            }
            std::function<std::array<double,3>(const std::string&)> resolve=[&](const std::string& key) {
                need(raw.count(key),"SEMANTIC_UNRESOLVED_ANCHOR");need(!visiting.count(key),"SEMANTIC_ANCHOR_CYCLE");
                if(!positions.count(key)) {
                    visiting.insert(key);const auto& anchor=*raw.at(key);auto position=vector(anchor["position"]);
                    if(anchor.HasMember("parent")) {
                        auto parent=resolve(str(anchor["parent"]));
                        for(int i=0;i<3;i++){need(std::abs(parent[i])<=10000,"SEMANTIC_VECTOR");position[i]+=parent[i];}
                    }
                    positions.emplace(key,position);visiting.erase(key);
                }
                return positions.at(key);
            };
            for(const auto& item:raw)resolve(item.first);
            std::unordered_map<std::string,std::array<double,2>> intervals;
            for(const auto& phase:phases.GetArray()) {
                fields(phase,{"id","start","end","provenance"},{"id","start","end","provenance"});
                need(identifier(phase["id"])&&!intervals.count(str(phase["id"])),"SEMANTIC_PHASE_ID");
                need(number(phase["start"],0,duration)&&number(phase["end"],0,duration)&&phase["start"].GetDouble()<phase["end"].GetDouble(),"SEMANTIC_PHASE_RANGE");
                need(text(phase["provenance"])&&phase["provenance"].GetStringLength()<=256,"SEMANTIC_PHASE_PROVENANCE");
                intervals.emplace(str(phase["id"]),std::array<double,2>{phase["start"].GetDouble(),phase["end"].GetDouble()-phase["start"].GetDouble()});
            }
            Result next;next.recipe.CopyFrom(scene,next.recipe.GetAllocator());auto& a=next.recipe.GetAllocator();auto& result=next.recipe;
            result.AddMember("nodes",V(rapidjson::kArrayType),a);
            if(!result.HasMember("lights"))result.AddMember("lights",V(rapidjson::kArrayType),a);
            need(result["lights"].IsArray(),"SEMANTIC_LIGHTS_TYPE");
            std::unordered_set<std::string> ids{"camera","ground","cyclorama","effect_origin"};
            for(const auto& light:result["lights"].GetArray()) {
                need(light.IsObject()&&light.HasMember("id")&&!light.HasMember("envelope"),"SEMANTIC_STATIC_LIGHT");
                need(ids.insert(str(light["id"])).second,"SEMANTIC_LAYER_LIGHT_ID_COLLISION");
            }
            V bindings(rapidjson::kArrayType);
            for(const auto& layer:layers.GetArray()) {
                fields(layer,{"id","role","anchor","phase","node","provenance","instance_tint"},{"id","role","anchor","phase","node","provenance"});
                need(identifier(layer["id"])&&ids.insert(str(layer["id"])).second,"SEMANTIC_LAYER_ID");
                need(text(layer["role"])&&layer["role"].GetStringLength()>=1&&layer["role"].GetStringLength()<=128,"SEMANTIC_ROLE");
                need(text(layer["provenance"])&&layer["provenance"].GetStringLength()<=256,"SEMANTIC_LAYER_PROVENANCE");
                std::string phase=str(layer["phase"]);need(intervals.count(phase),"SEMANTIC_UNRESOLVED_PHASE");
                auto anchor=resolve(str(layer["anchor"]));auto interval=intervals.at(phase);double start=interval[0],span=interval[1];
                V node=copy(layer["node"],a);
                need(node.IsObject()&&!node.HasMember("id")&&node.HasMember("op"),"SEMANTIC_NODE_ID_OR_OP");
                need(!node.HasMember("instance_tint"),"SEMANTIC_INSTANCE_TINT_OWNER");
                std::string op=str(node["op"]);node.AddMember("id",copy(layer["id"],a),a);
                if(layer.HasMember("instance_tint")) {
                    need(op!="light","SEMANTIC_INSTANCE_TINT_RENDERER");tint(layer["instance_tint"]);
                    node.AddMember("instance_tint",copy(layer["instance_tint"],a),a);
                }
                if(op=="light") {
                    node.RemoveMember("op");put(node,"position",plus(anchor,node.HasMember("position")?&node["position"]:nullptr,a),a);
                    need((node.HasMember("kind")&&str(node["kind"])!="AREA")||node.HasMember("target"),"SEMANTIC_AREA_TARGET_REQUIRED");
                    if(node.HasMember("target"))node["target"]=plus(anchor,&node["target"],a);
                    need(node.HasMember("envelope"),"SEMANTIC_LIGHT_PHASE_ENVELOPE");node["envelope"]=curve(node["envelope"],start,span,a);
                    const auto& keys=node["envelope"];
                    for(const auto& key:keys.GetArray())need(number(key[1],0,1),"SEMANTIC_LIGHT_ENVELOPE_RANGE");
                    need(keys[0][0].GetDouble()==start&&keys[0][1].GetDouble()==0&&keys[keys.Size()-1][0].GetDouble()==start+span&&keys[keys.Size()-1][1].GetDouble()==0,"SEMANTIC_LIGHT_FINITE_PHASE");
                    result["lights"].PushBack(node,a);
                } else if(op=="curves"||op=="sweep") {
                    need(node.HasMember("path")&&node["path"].IsObject()&&node["path"].HasMember("kind"),"SEMANTIC_GEOMETRY_PATH");
                    auto kind=str(node["path"]["kind"]);need(kind=="polar"||kind=="polyline","SEMANTIC_GEOMETRY_PATH_SUBSET");
                    const V* pivot=node.HasMember("center")?&node["center"]:node["path"].HasMember("center")?&node["path"]["center"]:nullptr;
                    V center=plus(anchor,pivot,a);put(node,"center",std::move(center),a);
                    auto& path=node["path"]; // put can reallocate object's members
                    if(kind=="polar")put(path,"center",plus(anchor,path.HasMember("center")?&path["center"]:nullptr,a),a);
                    else {
                        need(path.HasMember("points")&&path["points"].IsArray()&&path["points"].Size()>=2&&path["points"].Size()<=512,"SEMANTIC_GEOMETRY_POINTS");
                        for(auto& point:path["points"].GetArray())point=plus(anchor,&point,a);
                    }
                    need(node.HasMember("animation")&&node["animation"].IsObject()&&node["animation"].HasMember("visibility"),"SEMANTIC_GEOMETRY_VISIBILITY");
                    node["animation"]=animation(node["animation"],start,span,a);const auto& keys=node["animation"]["visibility"];
                    need(keys.Size()>=2&&keys[0][0].GetDouble()==start&&keys[0][1].GetDouble()==0&&keys[keys.Size()-1][0].GetDouble()==start+span&&keys[keys.Size()-1][1].GetDouble()==0,"SEMANTIC_GEOMETRY_FINITE_PHASE");
                    result["nodes"].PushBack(node,a);
                } else {
                    need(op=="scatter"&&node.HasMember("distribution")&&(str(node["distribution"])=="box"||str(node["distribution"])=="sphere"),"SEMANTIC_PARTICLE_SCATTER_SUBSET");
                    need(node.HasMember("motion")&&node["motion"].IsObject()&&node["motion"].HasMember("birth")&&node["motion"].HasMember("life"),"SEMANTIC_PARTICLE_PHASE_CLOCK");
                    auto& motion=node["motion"];
                    need(normalizedMax(motion["birth"],false)+normalizedMax(motion["life"],true)<=1+1e-9,"SEMANTIC_PARTICLE_EXCEEDS_PHASE");
                    motion["birth"]=time(motion["birth"],start,span,a);motion["life"]=time(motion["life"],0,span,a);
                    if(motion.HasMember("origin"))motion["origin"]=plus(anchor,&motion["origin"],a);
                    put(node,"center",plus(anchor,node.HasMember("center")?&node["center"]:nullptr,a),a);
                    if(node.HasMember("animation"))node["animation"]=animation(node["animation"],start,span,a);
                    result["nodes"].PushBack(node,a);
                }
                V binding(rapidjson::kObjectType);
                binding.AddMember("layer",copy(layer["id"],a),a);binding.AddMember("role",copy(layer["role"],a),a);
                binding.AddMember("anchor",copy(layer["anchor"],a),a);binding.AddMember("phase",copy(layer["phase"],a),a);
                if(layer.HasMember("instance_tint"))binding.AddMember("instance_tint",copy(layer["instance_tint"],a),a);
                binding.AddMember("world_position",vec(anchor,a),a);binding.AddMember("start",start,a);binding.AddMember("span",span,a);bindings.PushBack(binding,a);
            }
            if(!result.HasMember("provenance"))result.AddMember("provenance",V(rapidjson::kObjectType),a);
            need(result["provenance"].IsObject(),"SEMANTIC_PROVENANCE_TYPE");
            V provenance(rapidjson::kObjectType);
            provenance.AddMember("kind","AGENT_OR_USER_LAYER_PROPOSAL_NOT_LOCAL_LEARNED_TOPOLOGY",a);
            provenance.AddMember("revision",copy(source["revision"],a),a);provenance.AddMember("phase_units","seconds",a);provenance.AddMember("position_units","meters",a);
            provenance.AddMember("input_provenance",copy(source["provenance"],a),a);put(result["provenance"],"construction",std::move(provenance),a);
            next.report.SetObject();auto& ra=next.report.GetAllocator();
            next.report.AddMember("status","LOWERED_REQUIRES_RECIPE_RESOURCE_ADMISSION_NOT_VISUAL_ACCEPTANCE",ra);
            next.report.AddMember("revision",copy(source["revision"],ra),ra);next.report.AddMember("bindings",copy(bindings,ra),ra);
            next.report.AddMember("layers",layers.Size(),ra);next.report.AddMember("source_image_used_as_texture","UNASSESSED_BY_COMPILER",ra);
            output=std::move(next);return nullptr;
        }catch(const char* reason){return reason;}
    }
};
}
