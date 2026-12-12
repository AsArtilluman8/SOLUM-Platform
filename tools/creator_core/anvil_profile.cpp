#include "../../apps/engine/src/main/cpp/creator/SolumAnvilProfile.h"
#include "../../apps/engine/src/main/cpp/creator/SolumAnvilCharacter.h"
#include "../../apps/engine/src/main/cpp/creator/SolumAnvilOutfit.h"
#include "../../apps/engine/src/main/cpp/creator/SolumAnvilHair.h"
#include "../../apps/engine/src/main/cpp/creator/SolumAnvilBaseShape.h"
#include "../../apps/engine/src/main/cpp/creator/SolumAnvilSkin.h"
#include "../../apps/engine/src/main/cpp/creator/SolumAnvilMaterial.h"
#include "../../apps/engine/src/main/cpp/creator/SolumAnvilMeasure.h"
#include "../../apps/engine/src/main/cpp/creator/SolumAnvilEditRecipe.h"
#include <iostream>

using namespace solum::creator;

static SceneDocument document(const Json& value){
    require(value.IsObject(),"ANVIL_DOCUMENT_TYPE");
    rapidjson::StringBuffer buf;
    JsonWriter writer(buf);
    require(value.Accept(writer),"ANVIL_DOCUMENT_ENCODING");
    auto doc=SceneDocument::decode({buf.GetString(),buf.GetSize()});
    require(doc.mapProfile=="blockout","ANVIL_PROFILE_UNSUPPORTED");
    return doc;
}

// stored character base file pinned by the MCP host (argv[1]); its id must match the request
static rapidjson::Document loadBase(int argc,char** argv,const Json& request){
    require(argc==2,"ANVIL_BASE_UNAVAILABLE");
    std::ifstream file(argv[1]);std::stringstream text;text<<file.rdbuf();
    require(file.good()||file.eof(),"ANVIL_BASE_UNAVAILABLE");
    rapidjson::Document base;base.Parse(text.str().c_str());
    require(!base.HasParseError(),"ANVIL_BASE_JSON");
    require(base.HasMember("id")&&string(base["id"],1,64)==string(request["base"],1,64),"ANVIL_BASE_ID_MISMATCH");
    return base;
}

int main(int argc,char** argv){
    try{
        std::string bytes(anvil::MaxRequestBytes+1,'\0');
        std::cin.read(bytes.data(),bytes.size());
        bytes.resize(static_cast<std::size_t>(std::cin.gcount()));
        require(!std::cin.bad(),"ANVIL_INPUT_READ");
        const auto request=parse(bytes,anvil::MaxRequestBytes);
        require(request.HasMember("action"),"ANVIL_ACTION_MISSING");
        const auto action=string(request["action"],1,16);
        rapidjson::StringBuffer buf;JsonWriter out(buf);
        out.StartObject();out.Key("accepted");out.Bool(true);
        if(action=="compare_view"){
            fields(request,{"action","document","camera","landmarks","anchors"});
            const auto doc=document(request["document"]);
            out.Key("comparison");
            anvil::compareView(out,doc,request["camera"],request["landmarks"],request["anchors"]);
        }else if(action=="measure"){
            fields(request,{"action","document","entity","queries"});
            const auto doc=document(request["document"]);
            out.Key("measure");anvil::measure(out,doc,request["entity"],request["queries"]);
        }else if(action=="mesh_eval"){
            fields(request,{"action","recipe","with_mesh"});
            require(request["with_mesh"].IsBool(),"RECIPE_WITH_MESH");
            const auto result=anvil::evalRecipe(request["recipe"]);
            out.Key("mesh_result");anvil::writeRecipeResult(out,result,request["with_mesh"].GetBool());
        }else if(action=="mesh_surface"){
            fields(request,{"action","recipe","group","uv","material"});
            const auto group=anvil::uint(request["group"],0,63,"RECIPE_GROUP");
            const auto& uv=request["uv"];
            fields(uv,{"scale","offset"});
            const auto& scale=uv["scale"];
            const auto& offset=uv["offset"];
            require(scale.IsArray() && scale.Size()==2 && offset.IsArray() && offset.Size()==2,"ANVIL_UV_PAIR");
            double factor[2], shift[2];
            for(unsigned k=0;k<2;++k){
                factor[k]=anvil::num(scale[k],1e-4,1e4,"ANVIL_UV_SCALE");
                shift[k]=anvil::num(offset[k],-1e5,1e5,"ANVIL_UV_OFFSET");
            }
            const auto material=anvil::MaterialRecipe::decode(request["material"]);
            const auto t=anvil::em::triangulate(anvil::evalRecipe(request["recipe"]).evaluated);
            out.Key("triangles");out.StartArray();
            bool matched=false;
            for(std::size_t i=0;i<t.group.size();++i){
                if(t.group[i]!=group) continue;
                matched=true;
                out.StartArray();out.Uint64(i);
                for(unsigned j=0;j<3;++j){
                    const auto& point=t.uv[t.idx[3*i+j]];
                    for(unsigned k=0;k<2;++k) out.Double(point[k]*factor[k]+shift[k]);
                }
                out.EndArray();
            }
            out.EndArray();
            require(matched,"ANVIL_GROUP_EMPTY");
            out.Key("maps");material.bake(out);
        }else if(action=="mesh_edit"){
            fields(request,{"action","recipe","actions"});
            std::uint64_t revision=0;
            const auto candidate=anvil::editRecipe(request["recipe"],request["actions"],&revision);
            out.Key("recipe");out.RawValue(candidate.data(),candidate.size(),rapidjson::kObjectType);
            out.Key("revision");out.Uint64(revision);
        }else if(action=="material_bake"){
            fields(request,{"action","recipe"});
            const auto recipe=anvil::MaterialRecipe::decode(request["recipe"]);
            out.Key("maps");recipe.bake(out);
        }else if(action=="base_body"){
            // the base's render meshes after body editing (solum.anvil.base_shape)
            fields(request,{"action","base","shape"});
            auto base=loadBase(argc,argv,request);
            const auto shape=anvil::BaseShape::decode(request["shape"]);shape.apply(base);
            out.Key("body");out.StartObject();out.Key("objects");out.StartArray();
            for(const auto& o:base["render"].GetArray()){
                out.StartObject();out.Key("id");out.String(o["id"].GetString());
                for(const char* k:{"points","triangles","uv0Corners"}){out.Key(k);o[k].Accept(out);}
                out.EndObject();}
            out.EndArray();out.Key("landmarks");shape.witness(out);out.EndObject();
        }else if(action=="base_skin"){
            // zone colours per render-body vertex + pore-map UV scale, from landmarks measured on the base
            fields(request,{"action","base","skin"});
            const auto base=loadBase(argc,argv,request);
            const auto style=anvil::SkinBuilder::decode(request["skin"]);
            out.Key("skin");anvil::SkinBuilder{}.build(out,base,style);
        }else if(action=="base_jiggle"){
            // soft-tissue jiggle samples for a motion, on the (shaped) base's own landmarks
            fields(request,{"action","base","shape","jiggle"});
            auto base=loadBase(argc,argv,request);
            const auto shape=anvil::BaseShape::decode(request["shape"]);shape.apply(base);
            const auto sim=anvil::JiggleSim::decode(request["jiggle"]);
            out.Key("jiggle");out.StartObject();out.Key("samples");
            sim.run(out,shape.landmarks().bustR,shape.landmarks().gluteR);
            out.Key("clampedSteps");out.Uint(sim.last_clamped);out.EndObject();
        }else if(action=="base_hair"){
            // hair cards grown on a stored character base (solum.anvil.base file pinned by the MCP host)
            if(request.HasMember("shape"))fields(request,{"action","base","hair","shape"});else fields(request,{"action","base","hair"});
            auto base=loadBase(argc,argv,request);
            if(request.HasMember("shape"))anvil::BaseShape::decode(request["shape"]).apply(base);
            const auto style=anvil::HairBuilder::decode(request["hair"]);
            const anvil::HairBuilder builder(base);
            out.Key("hair");builder.build(out,style);
        }else if(action=="base_outfit"){
            // modular outfit on a stored character base (solum.anvil.base file pinned by the MCP host)
            if(request.HasMember("shape"))fields(request,{"action","base","outfit","shape"});else fields(request,{"action","base","outfit"});
            auto base=loadBase(argc,argv,request);
            if(request.HasMember("shape"))anvil::BaseShape::decode(request["shape"]).apply(base);
            const auto outfit=anvil::Outfit::decode(request["outfit"]);
            const auto builder=anvil::OutfitBuilder::fromBase(base);
            out.Key("outfit");builder.build(out,outfit);
        }else if(action=="char_outfit"){
            // modular outfit on the posed character body (SolumAnvilOutfit.h)
            fields(request,{"action","character","outfit"});
            require(argc==3,"ANVIL_CHARACTER_DONOR_UNAVAILABLE");
            const auto model=anvil::Character::decode(request["character"]);
            const auto outfit=anvil::Outfit::decode(request["outfit"]);
            std::ifstream obj(argv[1]),target(argv[2]);
            const auto data=anvil::HumanBase::load(obj,target);
            const anvil::OutfitBuilder builder(data,model);
            out.Key("outfit");builder.build(out,outfit);
        }else if(action=="char_create"||action=="char_shape"||action=="char_inspect"){
            if(action=="char_create"){
                fields(request,{"action","model_id"});
                const anvil::Character model{string(request["model_id"],42,42)};
                out.Key("character");model.encode(out);
            }else if(action=="char_shape"){
                const auto anatomy=request.HasMember("anatomy")?&request["anatomy"]:nullptr;
                const auto polish=request.HasMember("finish")?&request["finish"]:nullptr;
                const auto head=request.HasMember("head")?&request["head"]:nullptr;
                if(head&&anatomy&&polish)fields(request,{"action","character","expected_revision","torso_width","height_scale","anatomy","finish","head"});
                else if(head&&anatomy)fields(request,{"action","character","expected_revision","torso_width","height_scale","anatomy","head"});
                else if(head&&polish)fields(request,{"action","character","expected_revision","torso_width","height_scale","finish","head"});
                else if(head)fields(request,{"action","character","expected_revision","torso_width","height_scale","head"});
                else if(anatomy&&polish)fields(request,{"action","character","expected_revision","torso_width","height_scale","anatomy","finish"});
                else if(anatomy)fields(request,{"action","character","expected_revision","torso_width","height_scale","anatomy"});
                else if(polish)fields(request,{"action","character","expected_revision","torso_width","height_scale","finish"});
                else fields(request,{"action","character","expected_revision","torso_width","height_scale"});
                auto model=anvil::Character::decode(request["character"]);
                require(request["expected_revision"].IsUint64(),"SCENE_REVISION_INVALID");
                require(request["torso_width"].IsNumber()&&request["height_scale"].IsNumber(),"BLOCKOUT_NUMBER_REQUIRED");
                model.shape(request["expected_revision"].GetUint64(),request["torso_width"].GetDouble(),
                            request["height_scale"].GetDouble(),anatomy,polish,head);
                out.Key("character");model.encode(out);
            }else {
                fields(request,{"action","character"});
                require(argc==3,"ANVIL_CHARACTER_DONOR_UNAVAILABLE");
                const auto model=anvil::Character::decode(request["character"]);
                std::ifstream obj(argv[1]),target(argv[2]);
                const auto data=anvil::HumanBase::load(obj,target);
                out.Key("geometry");data.geometry(out,model);
            }
        }else if(action=="inspect"||action=="layout"){
            const bool chart=action=="inspect"&&request.HasMember("uv0");
            if(chart){
                fields(request,{"action","document","uv0"});
                require(request["uv0"].IsBool(),"ANVIL_SURFACE_CHART_OPTION");
            }else if(action=="inspect")fields(request,{"action","document"});
            else fields(request,{"action","document","expected_revision","layout"});
            const auto doc=document(request["document"]);
            out.Key("geometry");
            if(action=="inspect")anvil::geometry(out,doc,{},chart&&request["uv0"].GetBool());
            else {
                require(request["expected_revision"].IsUint64(),"SCENE_REVISION_INVALID");
                require(doc.revision==request["expected_revision"].GetUint64(),"SCENE_REVISION_STALE");
                anvil::geometry(out,doc,anvil::placements(request["layout"],doc));
            }
        }else{
            const auto doc=[&](){
                if(action=="create"){
                    fields(request,{"action","document_id"});
                    return anvil::create(string(request["document_id"],42,42));
                }
                require(action=="apply","ANVIL_ACTION_UNKNOWN");
                fields(request,{"action","document","expected_revision","operations"});
                require(request["expected_revision"].IsUint64(),"SCENE_REVISION_INVALID");
                return anvil::edit(document(request["document"]),request["expected_revision"].GetUint64(),
                    request["operations"]);
            }();
            const auto encoded=doc.encode();
            out.Key("document");out.RawValue(encoded.data(),encoded.size(),rapidjson::kObjectType);
        }
        out.EndObject();
        std::cout<<buf.GetString()<<'\n';
        return 0;
    }catch(const ContractError& error){
        rapidjson::StringBuffer buf;JsonWriter out(buf);
        out.StartObject();out.Key("accepted");out.Bool(false);
        out.Key("reason");writeString(out,error.code);
        if(!solum::creator::anvil::editLocation().empty()){out.Key("at");writeString(out,solum::creator::anvil::editLocation());}
        out.EndObject();
        std::cout<<buf.GetString()<<'\n';
        return 2;
    }
}
