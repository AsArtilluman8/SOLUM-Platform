// Bounded offline front end to the SAME C++ source lowerer used by JNI admission.
// No files/paths/jobs are executed from the input; final recipe/resource
// admission belongs to the existing preparation pipeline.
#include "SolumVfxConstructionSource.h"
#include "SolumVfxConstructionPrepare.h"
#include <iostream>
// Cold composition coordinator. Semantic lowering and particle preparation
// remain their existing owners. Paths are explicit unresolved work,never a
// silently omitted renderer; the caller must close them before publication.
static const char* prepareComposition(const std::string& raw,std::string& output) {
    using namespace solum::vfx::construction;
    std::string lowered;if(auto reason=SourceDocument::lowerSemantic(raw,lowered))return reason;
    rapidjson::Document full,source;
    full.Parse<rapidjson::kParseFullPrecisionFlag>(lowered.data(),lowered.size());
    source.Parse<rapidjson::kParseFullPrecisionFlag>(raw.data(),raw.size());
    if(full.HasParseError()||source.HasParseError())return "COMPOSITION_JSON";
    if(!full.IsObject()||!full.HasMember("recipe")||!full["recipe"].IsObject()
        ||!source.IsObject()||!source.HasMember("layers")||!source["layers"].IsArray()
        ||!source.HasMember("scene")||!source["scene"].IsObject()
        ||!source["scene"].HasMember("seed")||!source["scene"]["seed"].IsUint()
        ||!source.HasMember("provenance")||!source["provenance"].IsObject())return "COMPOSITION_SCHEMA";
    const auto& recipe=full["recipe"];
    if(!recipe.HasMember("lights")||!recipe["lights"].IsArray()
        ||!recipe.HasMember("nodes")||!recipe["nodes"].IsArray()
        ||!recipe.HasMember("seed")||!recipe["seed"].IsUint())return "COMPOSITION_SCHEMA";
    if(!recipe["lights"].Empty())return "COMPOSITION_LIGHT_ASSEMBLY_NOT_CONNECTED";
    const auto& nodes=recipe["nodes"];
    if(!nodes.IsArray()||nodes.Empty()||nodes.Size()>16||nodes.Size()!=source["layers"].Size())return "COMPOSITION_LAYER_BUDGET";
    if(!recipe["seed"].IsUint()||recipe["seed"].GetUint()>2147483647U)return "COMPOSITION_SEED_PROFILE";
    const auto& provenance=source["provenance"];
    if(!provenance.HasMember("particle_generator")||!provenance["particle_generator"].IsString())return "PREPARE_GENERATOR_VERSION_REQUIRED";
    std::string generator=provenance["particle_generator"].GetString();
    if(generator!="solum.pcg32-plane-sprite/v1"&&generator!="solum.pcg32-sprite/v2"&&generator!="solum.pcg32-emitter/v3"&&generator!="solum.pcg32-modifiers/v4")return "PREPARE_GENERATOR_VERSION_REQUIRED";
    auto& a=full.GetAllocator();rapidjson::Value batches(rapidjson::kArrayType),paths(rapidjson::kArrayType);size_t total=0;
    for(rapidjson::SizeType i=0;i<nodes.Size();i++) {
        if(!nodes[i].IsObject()||!nodes[i].HasMember("op")||!nodes[i]["op"].IsString()
            ||!nodes[i].HasMember("id")||!nodes[i]["id"].IsString())return "COMPOSITION_NODE";
        std::string op=nodes[i]["op"].GetString();
        if(op=="curves"||op=="sweep") {paths.PushBack(rapidjson::Value(nodes[i]["id"],a),a);continue;}
        if(op!="scatter")return "COMPOSITION_OPERATOR_UNSUPPORTED";
        rapidjson::Document one;one.CopyFrom(source,one.GetAllocator());
        one["layers"].Clear();one["layers"].PushBack(rapidjson::Value(source["layers"][i],one.GetAllocator()),one.GetAllocator());
        // Existing producer uses baseSeed+ordinal*1009 independently per layer.
        // Preserve that schedule even when path layers precede particles.
        one["scene"]["seed"].SetUint(recipe["seed"].GetUint()+i*1009U);
        rapidjson::StringBuffer input;rapidjson::Writer<rapidjson::StringBuffer> writer(input);one.Accept(writer);
        std::string prepared;if(auto reason=SourceParticlePrepare::prepare(std::string(input.GetString(),input.GetSize()),prepared))return reason;
        rapidjson::Document result;result.Parse(prepared.data(),prepared.size());
        if(result.HasParseError()||!result.IsObject()||!result.HasMember("prepared_batches")
            ||!result["prepared_batches"].IsArray()||result["prepared_batches"].Size()!=1)return "COMPOSITION_PARTICLE_CLOSURE";
        total+=result["prepared_batches"][0]["particles"].GetUint();if(total>128)return "PREPARE_TOTAL_POPULATION_BUDGET";
        batches.PushBack(rapidjson::Value(result["prepared_batches"][0],a),a);
    }
    full.AddMember("prepared_batches",batches,a);full.AddMember("unprepared_paths",paths,a);
    full.AddMember("generator",rapidjson::Value(generator.c_str(),a),a);
    rapidjson::StringBuffer buffer;rapidjson::Writer<rapidjson::StringBuffer> writer(buffer);
    if(!full.Accept(writer)||buffer.GetSize()>1024*1024)return "PREPARE_OUTPUT_BUDGET";
    output.assign(buffer.GetString(),buffer.GetSize());return nullptr;
}
int main(int argc,char** argv) {
    using solum::vfx::construction::SourceDocument;
    bool edit=argc==2&&std::string(argv[1])=="--edit";
    bool prepare=argc==2&&std::string(argv[1])=="--prepare-particles";
    bool composition=argc==2&&std::string(argv[1])=="--prepare-composition";
    const char* reason=(argc==1||edit||prepare||composition)?nullptr:"SOURCE_COMPILER_ARGUMENTS";
    try {
        std::string raw;raw.reserve(SourceDocument::MAX_BYTES);
        char buffer[4096];
        while(std::cin) {
            std::cin.read(buffer,sizeof(buffer));auto count=std::cin.gcount();
            if(raw.size()+size_t(count)>SourceDocument::MAX_BYTES){reason="SOURCE_BYTE_BUDGET";break;}
            raw.append(buffer,size_t(count));
        }
        std::string output;
        if(!reason)reason=composition?prepareComposition(raw,output):edit?SourceDocument::editSemantic(raw,output):prepare?
            solum::vfx::construction::SourceParticlePrepare::prepare(raw,output):SourceDocument::lowerSemantic(raw,output);
        if(!reason){std::cout<<output<<'\n';return 0;}
    }catch(...){reason="SOURCE_NATIVE_STORAGE_OR_IO";}
    std::cerr<<"OWNER=VFX_CPP_CONSTRUCTION REASON_CODE="<<reason
        <<" INPUT_STATE=bounded_semantic_source EXPECTED=valid_supported_programme"
          " ACTUAL=rejected ACTION_TAKEN=no_candidate_published\n";
    return 2;
}
