// Bounded CLI transport for the reusable cold C++ authored graph frontend.
// Never accepts raw GLSL,paths,commands or executable cache from an asset.
#include "SolumVfxStageShaderCompiler.h"
#include <rapidjson/stringbuffer.h>
#include <rapidjson/writer.h>
#include <shaderc/shaderc.h>
#include <iostream>
#include <memory>

int main(int argc,char** argv) {
    using namespace solum::vfx;
    try {
        bool compile=argc==2&&std::string(argv[1])=="--spirv";
        bool query=argc==2&&std::string(argv[1])=="--capabilities";
        if(argc!=1&&!compile&&!query)throw std::runtime_error("STAGE_NATIVE_ARGUMENTS");
        std::string raw;char bytes[4096];
        while(std::cin) {
            std::cin.read(bytes,sizeof(bytes));auto count=std::cin.gcount();
            if(raw.size()+size_t(count)>65536)throw std::runtime_error("AUTHORED_PROGRAM_BYTE_BUDGET");
            raw.append(bytes,size_t(count));
        }
        if(query) {
            rapidjson::Document names;names.Parse<rapidjson::kParseValidateEncodingFlag>(raw.data(),raw.size());
            if(names.HasParseError()||!names.IsArray()||names.Size()>1024)
                throw std::runtime_error("STAGE_NATIVE_QUERY_ARRAY_BUDGET");
            rapidjson::StringBuffer text;rapidjson::Writer<rapidjson::StringBuffer> w(text);
            std::set<std::string> unique;w.StartObject();w.Key("schema");w.String("solum.vfx.native-admission-query/v1");
            w.Key("scope");w.String("ARITY_ADMISSION_ONLY_NOT_TYPE_OR_RUNTIME_PROOF");w.Key("operations");w.StartArray();
            for(auto const& name:names.GetArray()) {
                if(!name.IsString()||!name.GetStringLength()||name.GetStringLength()>256)
                    throw std::runtime_error("STAGE_NATIVE_QUERY_NAME_BUDGET");
                std::string op(name.GetString(),name.GetStringLength());
                if(op.find('\0')!=std::string::npos||!unique.insert(op).second)
                    throw std::runtime_error("STAGE_NATIVE_QUERY_DUPLICATE_OR_NUL");
                int arity=StageSource::operationArity(op);
                w.StartObject();w.Key("op");w.String(op.data(),unsigned(op.size()));w.Key("arity");w.Int(arity);
                w.Key("admitted_name");w.Bool(arity>=0);w.EndObject();
            }
            w.EndArray();w.EndObject();std::cout.write(text.GetString(),text.GetSize());std::cout<<'\n';return 0;
        }
        StageShaderCompilation cooked;
        if(compile)cooked=StageShaderCompilation::compile(raw);
        else cooked.source=StageSource::lower(raw);
        auto const& result=cooked.source;
        rapidjson::StringBuffer buffer;rapidjson::Writer<rapidjson::StringBuffer> writer(buffer);
        writer.StartObject();writer.Key("schema");writer.String("solum.vfx.stage-native-lowering/v1");
        if(result.linkedParticleFields) {
            writer.Key("particle_input");writer.StartObject();
            writer.Key("stride_fields");writer.Uint(result.linkedParticleFields);
            writer.Key("capacity");writer.Uint(result.linkedParticleCapacity);
            writer.Key("scope");writer.String("BORROWED_TYPED_GPU_STATE_NOT_ORDINARY_COMPONENT_ADMISSION");
            writer.EndObject();
        }
        writer.Key("field_layout");writer.StartArray();
        for(size_t i=0;i<result.fields.size();++i) {
            auto const& field=result.fields[i];writer.StartObject();
            writer.Key("name");writer.String(field.name.c_str());writer.Key("kind");writer.String(field.shape.kind.c_str());
            writer.Key("width");writer.Int(field.shape.width);writer.Key("offset_vec4");writer.Uint(unsigned(i));
            writer.Key("seed_bits");writer.StartArray();for(auto bit:field.seed)writer.Uint(bit);writer.EndArray();writer.EndObject();
        }
        writer.EndArray();writer.Key("stages");writer.StartObject();
        for(int group=0;group<2;++group) {
            char const* name=group==0?"INITIALIZE":"UPDATE";
            auto const& stage=result.stages[group];writer.Key(name);writer.StartObject();
            writer.Key("shader");writer.String(stage.shader.data(),unsigned(stage.shader.size()));
            writer.Key("ordered_stages");writer.StartArray();for(auto const& s:stage.orderedStages)writer.String(s.c_str());writer.EndArray();
            if(compile) {
                auto const& bytes=cooked.binaries[group];size_t length=bytes.size();
                writer.Key("spirv_words");writer.StartArray();auto data=bytes.data();
                for(size_t i=0;i<length;i+=4){uint32_t word;std::memcpy(&word,data+i,4);writer.Uint(word);}
                writer.EndArray();
            }
            writer.EndObject();
        }
        writer.EndObject();writer.EndObject();
        if(buffer.GetSize()>1024*1024)throw std::runtime_error("STAGE_NATIVE_OUTPUT_BUDGET");
        std::cout.write(buffer.GetString(),buffer.GetSize());std::cout<<'\n';return 0;
    }catch(std::exception const& error) {
        std::string reason=error.what();if(reason.size()>160)reason.resize(160);
        std::cerr<<"OWNER=VFX_NATIVE_STAGE_COMPILER REASON_CODE="<<reason
            <<" INPUT_STATE=bounded_authored_source EXPECTED=typed_source_derived_payload"
            <<" ACTUAL=rejected ACTION_TAKEN=no_runtime_publication\n";return 2;
    }
}
