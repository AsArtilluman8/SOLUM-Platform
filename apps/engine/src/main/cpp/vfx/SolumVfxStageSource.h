#pragma once
// Cold authored graph frontend. This is a compiler,not a particle interpreter,
// scheduler or renderer. The existing GpuProgramme remains execution owner.
// Imported UE residual semantics remain in their existing source lowerer.
#include <rapidjson/document.h>
#include <algorithm>
#include <array>
#include <cmath>
#include <cstdint>
#include <cstring>
#include <functional>
#include <iomanip>
#include <map>
#include <set>
#include <sstream>
#include <stdexcept>
#include <string>
#include <vector>
#include "SolumVfxStageStochastic.h"
#include "SolumVfxResourceData.h"

namespace solum::vfx {
class StageSource final {
    using Value=rapidjson::Value;
public:
    struct Shape {
        std::string kind;int width=0;
        bool operator==(Shape const& other)const{return kind==other.kind&&width==other.width;}
        bool operator!=(Shape const& other)const{return !(*this==other);}
        std::string glsl()const {
            if(kind=="matrix")return "mat4";
            if(kind=="position")return "vec3";
            if(width==1)return kind;
            return (kind=="float"?"vec":kind=="int"?"ivec":"bvec")+std::to_string(width);
        }
    };
    struct Field {std::string name;Shape shape;std::array<uint32_t,4> seed{};};
    struct Instruction {
        std::string op,field;Shape shape;std::vector<int> args;
        std::vector<uint32_t> literal;int component=-1;
        bool generated=false;
    };
    struct Stage {
        std::vector<Instruction> code;
        std::vector<std::pair<std::string,int>> outputs;
        std::vector<std::string> orderedStages;
        std::string shader;
    };
    struct Result {std::vector<Field> fields;std::array<Stage,2> stages;bool hasPorts=false;std::vector<uint8_t> portCache,frameCache,resourceCache,particleCache;
        uint32_t linkedParticleFields=0,linkedParticleCapacity=0;};
    static Result lower(std::string const& raw) {
        StageSource compiler(raw);compiler.validate();
        compiler.expand(0);compiler.expand(1);
        for(int i=0;i<2;++i)compiler.mResult.stages[i].shader=compiler.shader(i);
        return std::move(compiler.mResult);
    }
private:
    rapidjson::Document mDocument;
    Result mResult;
    std::map<std::string,int> mOffsets;
    std::map<std::string,Shape> mDeclaredShapes;
    std::map<std::string,std::vector<std::string>> mSlots;
    struct FrameInput {Shape shape;unsigned row;};
    std::map<std::string,FrameInput> mFrameInputs;
    struct LinkedField {Shape shape;uint32_t slot;};
    std::map<std::string,LinkedField> mLinkedFields;
    std::vector<ResourceDeclaration> mResourceDeclarations;
    std::map<std::string,int> mResourceSlots;
    // Cold immutable native LUT snapshots,not another live resource owner.
    // Current receiver/override selection happens before canonical publication.
    struct CurveLut {std::string receiver,sourceSha;unsigned channels,intervals;uint32_t minimum,inverse;std::vector<uint32_t> values;};
    std::vector<CurveLut> mCurves;
    std::map<std::string,int> mCurveSlots;
    unsigned mFrameRows=0;
    bool mHasPositionFrame=false;
    bool mFixedExecutionProfile=false,mVmNoiseProfile=false;
    std::array<double,3> mPositionOrigin{};
    static void need(bool ok,std::string const& reason) {
        if(!ok)throw std::runtime_error(reason);
    }
    static bool randomOp(std::string const& op) {
        return op=="Numeric::Rand"||op=="Numeric::Rand Float"||op=="Numeric::Rand Integer"||
            op=="Numeric::SeededRand"||op=="Numeric::SeededRand Float"||op=="Numeric::SeededRand Integer";
    }
    static uint32_t effectFlags(Value const& body) {
        if(!body.HasMember("effects"))return 0;
        auto const& values=body["effects"];need(values.IsArray()&&values.Size()<=4,"AUTHORED_FUNCTION_EFFECTS_SCHEMA");
        uint32_t bits=0;
        for(auto const& value:values.GetArray()) {
            auto name=string(value);uint32_t flag=name=="RANDOM_STREAM"?1u:name=="EXECUTION_STATE"?2u:name=="FRAME_INPUTS"?4u:name=="RESOURCE_ACCESS"?8u:0u;
            need(flag&&!(bits&flag),"AUTHORED_FUNCTION_EFFECTS_UNKNOWN_OR_DUPLICATE");bits|=flag;
        }
        return bits;
    }
    static std::vector<std::string> keys(Value const& object) {
        need(object.IsObject(),"AUTHORED_PROGRAM_FIELDS");std::vector<std::string> out;
        for(auto it=object.MemberBegin();it!=object.MemberEnd();++it)out.emplace_back(it->name.GetString(),it->name.GetStringLength());
        std::sort(out.begin(),out.end());return out;
    }
    static bool ident(std::string const& value) {
        auto alpha=[](unsigned char c){return(c>='a'&&c<='z')||(c>='A'&&c<='Z');};
        if(value.empty()||value.size()>96||!alpha(value[0]))return false;
        for(unsigned char c:value)if(!alpha(c)&&!(c>='0'&&c<='9')&&c!='_'&&c!='.')return false;
        return true;
    }
    static std::string string(Value const& v) {
        need(v.IsString(),"AUTHORED_PROGRAM_STRING_TYPE");return {v.GetString(),v.GetStringLength()};
    }
    static void fields(Value const& value,std::set<std::string> const& allowed,
            std::set<std::string> required={}) {
        if(required.empty())required=allowed;
        auto present=keys(value);std::set<std::string> unique(present.begin(),present.end());
        need(unique.size()==present.size(),"AUTHORED_PROGRAM_DUPLICATE_FIELD");
        for(auto const& key:required)need(unique.count(key),"AUTHORED_PROGRAM_FIELDS");
        for(auto const& key:unique)need(allowed.count(key),"AUTHORED_PROGRAM_FIELDS");
    }
    static Shape shape(Value const& value) {
        need(value.IsObject()&&value.HasMember("kind")&&value.HasMember("width"),"AUTHORED_PROGRAM_TYPE");
        Shape result{string(value["kind"]),value["width"].IsInt()?value["width"].GetInt():0};
        need(((result.kind=="float"||result.kind=="int"||result.kind=="bool")&&result.width>=1&&result.width<=4)
            ||(result.kind=="matrix"&&result.width==4)||(result.kind=="position"&&result.width==3),"GPU_REGISTER_TYPE_UNSUPPORTED");
        return result;
    }
    static std::vector<uint32_t> literal(Shape const& type,Value const& values) {
        need(values.IsArray()&&values.Size()==unsigned(type.kind=="matrix"?16:type.width),"AUTHORED_PROGRAM_LITERAL_WIDTH");
        std::vector<uint32_t> bits;
        for(auto const& value:values.GetArray()) {
            uint32_t encoded=0;
            if(type.kind=="bool") {
                need(value.IsBool(),"AUTHORED_PROGRAM_BOOL_LITERAL");encoded=value.GetBool()?0x3f800000u:0;
            } else if(type.kind=="int") {
                need(value.IsInt(),"AUTHORED_PROGRAM_INT_LITERAL");encoded=uint32_t(value.GetInt());
            } else {
                need(value.IsNumber()&&std::isfinite(value.GetDouble()),"GPU_LITERAL_NONFINITE_OR_UNTYPED");
                float single=float(value.GetDouble());need(std::isfinite(single),"GPU_LITERAL_FLOAT_RANGE");
                std::memcpy(&encoded,&single,4);
            }
            bits.push_back(encoded);
        }
        return bits;
    }
    explicit StageSource(std::string const& raw) {
        need(!raw.empty()&&raw.size()<=65536&&raw.find('\0')==std::string::npos,"AUTHORED_PROGRAM_BYTE_BUDGET");
        mDocument.Parse<rapidjson::kParseIterativeFlag|rapidjson::kParseValidateEncodingFlag|rapidjson::kParseFullPrecisionFlag>(raw.data(),raw.size());
        need(!mDocument.HasParseError(),"AUTHORED_PROGRAM_ENCODING");
        // Bounded tree/duplicate validation before recursive function expansion.
        size_t nodes=0;
        std::function<void(Value const&,int)> tree=[&](Value const& v,int depth) {
            need(depth<=24&&++nodes<=16384,"AUTHORED_PROGRAM_TREE_BUDGET");
            if(v.IsObject()) {
                auto names=keys(v);need(std::adjacent_find(names.begin(),names.end())==names.end(),"AUTHORED_PROGRAM_DUPLICATE_FIELD");
                for(auto it=v.MemberBegin();it!=v.MemberEnd();++it)tree(it->value,depth+1);
            } else if(v.IsArray())for(auto const& item:v.GetArray())tree(item,depth+1);
            else if(v.IsDouble())need(std::isfinite(v.GetDouble()),"AUTHORED_PROGRAM_ENCODING");
        };
        tree(mDocument,0);
    }
    void validate() {
        auto const& d=mDocument;
        fields(d,{"schema","id","units","attributes","functions","stages","ports","position_frame","execution_profile","noise_profile","frame_inputs","resources","native_curves","particle_input"},
            {"schema","id","units","attributes","functions","stages"});
        if(d.HasMember("particle_input")) {
            auto const& input=d["particle_input"];fields(input,{"stride_fields","capacity","fields"});
            need(input["stride_fields"].IsUint()&&input["capacity"].IsUint(),"AUTHORED_LINKED_PARTICLE_LAYOUT");
            auto stride=input["stride_fields"].GetUint(),capacity=input["capacity"].GetUint();
            need(stride>0&&stride<=256&&capacity>0&&capacity<=4096,"AUTHORED_LINKED_PARTICLE_LAYOUT");
            auto const& bindings=input["fields"];
            need(bindings.IsObject()&&bindings.MemberCount()>0&&bindings.MemberCount()<=stride,"AUTHORED_LINKED_PARTICLE_FIELDS");
            std::set<uint32_t> occupied;
            for(auto const& name:keys(bindings)) {
                need(ident(name),"AUTHORED_LINKED_PARTICLE_FIELD_NAME");auto const& entry=bindings[name.c_str()];
                fields(entry,{"kind","width","slot"});auto s=shape(entry);
                need(s.kind!="matrix"&&entry["slot"].IsUint(),"AUTHORED_LINKED_PARTICLE_FIELD_TYPE");
                auto slot=entry["slot"].GetUint();
                need(slot<stride&&occupied.insert(slot).second,"AUTHORED_LINKED_PARTICLE_FIELD_SLOT");
                mLinkedFields.emplace(name,LinkedField{s,slot});
            }
            mResult.linkedParticleFields=stride;mResult.linkedParticleCapacity=capacity;
            auto& cache=mResult.particleCache;
            for(char c:std::string("SVXPIN01"))cache.push_back(uint8_t(c));
            auto word=[&](uint32_t value){for(int i=0;i<4;++i)cache.push_back(uint8_t(value>>(8*i)));};
            word(stride);word(capacity);word(uint32_t(mLinkedFields.size()));
            for(auto const& binding:mLinkedFields) {
                auto const& field=binding.second;cache.push_back(uint8_t(binding.first.size()));
                for(char c:binding.first)cache.push_back(uint8_t(c));
                cache.push_back(field.shape.kind=="float"?0:field.shape.kind=="int"?1:field.shape.kind=="bool"?2:3);
                cache.push_back(uint8_t(field.shape.width));
                cache.push_back(uint8_t(field.slot)); // stride<=256;slot<=255
            }
        }
        need(string(d["schema"])=="solum.vfx.stage-programme/v1"&&ident(string(d["id"])),"AUTHORED_PROGRAM_SCHEMA_ID");
        need(string(d["units"])=="SOLUM_Y_UP_METRES_SECONDS","AUTHORED_PROGRAM_UNITS");
        if(d.HasMember("native_curves")) {
            auto const& curves=d["native_curves"];
            need(curves.IsObject()&&curves.MemberCount()>0&&curves.MemberCount()<=16,"AUTHORED_CURVE_COUNT");
            size_t words=0;
            for(auto const& receiver:keys(curves)) {
                need(!receiver.empty()&&receiver.size()<=512,"AUTHORED_CURVE_RECEIVER");
                for(unsigned char c:receiver)need(c>=32&&c!=127,"AUTHORED_CURVE_RECEIVER");
                auto const& raw=curves[receiver.c_str()];
                fields(raw,{"channels","source_sha256","minimum","inverse","intervals","values"});
                CurveLut curve;curve.receiver=receiver;curve.sourceSha=string(raw["source_sha256"]);
                need(curve.sourceSha.size()==64,"AUTHORED_CURVE_SOURCE_HASH");
                for(char c:curve.sourceSha)need((c>='0'&&c<='9')||(c>='a'&&c<='f'),"AUTHORED_CURVE_SOURCE_HASH");
                need(raw["channels"].IsUint()&&raw["channels"].GetUint()>=1&&raw["channels"].GetUint()<=4,
                    "AUTHORED_CURVE_CHANNELS");curve.channels=raw["channels"].GetUint();
                need(raw["intervals"].IsUint()&&raw["intervals"].GetUint()<=4096,"AUTHORED_CURVE_INTERVALS");
                curve.intervals=raw["intervals"].GetUint();
                auto scalar=[&](Value const& value) {
                    need(value.IsNumber()&&std::isfinite(value.GetDouble()),"AUTHORED_CURVE_VALUE_NONFINITE");
                    float single=float(value.GetDouble());need(std::isfinite(single),"AUTHORED_CURVE_VALUE_FLOAT_RANGE");
                    uint32_t bits;std::memcpy(&bits,&single,4);return bits;
                };
                curve.minimum=scalar(raw["minimum"]);curve.inverse=scalar(raw["inverse"]);
                auto const& values=raw["values"];
                need(values.IsArray()&&values.Size()==curve.channels*(curve.intervals+1),"AUTHORED_CURVE_LAYOUT");
                words+=values.Size();need(words<=16384,"AUTHORED_CURVE_WORD_BUDGET");
                for(auto const& value:values.GetArray())curve.values.push_back(scalar(value));
                mCurveSlots.emplace(receiver,int(mCurves.size()));mCurves.push_back(std::move(curve));
            }
        }
        if(d.HasMember("position_frame")) {
            auto const& frame=d["position_frame"];
            fields(frame,{"domain","system_world_origin"});
            auto domain=string(frame["domain"]);
            need(domain=="UE_NIAGARA_SIMULATION_CM_ZUP"||domain=="SOLUM_SIMULATION_METRES_YUP","AUTHORED_POSITION_FRAME_DOMAIN");
            auto const& origin=frame["system_world_origin"];
            need(origin.IsArray()&&origin.Size()==3,"AUTHORED_POSITION_ORIGIN_SHAPE");
            for(int i=0;i<3;++i) {
                need(origin[i].IsNumber()&&std::isfinite(origin[i].GetDouble()),"AUTHORED_POSITION_ORIGIN_FINITE");
                mPositionOrigin[i]=origin[i].GetDouble();
            }
            mHasPositionFrame=true;
        }
        if(d.HasMember("resources")) {
            using D=ResourceDeclaration;auto const& resources=d["resources"];
            need(resources.IsObject()&&resources.MemberCount()>0&&resources.MemberCount()<=D::MAX_PROGRAMME_RESOURCES,"AUTHORED_RESOURCE_COUNT");
            for(auto const& name:keys(resources)) {
                auto const& entry=resources[name.c_str()];
                fields(entry,{"type","kind","width","scope","semantics","sync","capacity","maximum_capacity","initial","default"});
                auto s=shape(entry);need(s.kind!="matrix"&&(s.kind=="float"||s.width==1||s.kind=="position"),"AUTHORED_RESOURCE_SHAPE");
                D r;r.name=name;r.width=uint8_t(s.width);
                auto type=string(entry["type"]),scope=string(entry["scope"]),semantics=string(entry["semantics"]),sync=string(entry["sync"]);
                need(type=="COUNTER"||type=="ARRAY","AUTHORED_RESOURCE_TYPE");r.type=type=="COUNTER"?D::Type::COUNTER:D::Type::ARRAY;
                r.kind=s.kind=="float"?D::Kind::FLOAT:s.kind=="int"?D::Kind::INT:s.kind=="bool"?D::Kind::BOOL:D::Kind::POSITION;
                need(scope=="SYSTEM"||scope=="EMITTER","AUTHORED_RESOURCE_SCOPE");r.scope=scope=="SYSTEM"?D::Scope::SYSTEM:D::Scope::EMITTER;
                need(semantics=="NATIVE"||semantics=="UE51_GPU"||semantics=="UE51_CPU","AUTHORED_RESOURCE_SEMANTICS");
                r.semantics=semantics=="NATIVE"?D::Semantics::NATIVE:semantics=="UE51_GPU"?D::Semantics::UE51_GPU:D::Semantics::UE51_CPU;
                need(sync=="NONE"||sync=="CPU_TO_GPU"||sync=="GPU_TO_CPU"||sync=="BOTH","AUTHORED_RESOURCE_SYNC");
                r.sync=sync=="NONE"?D::Sync::NONE:sync=="CPU_TO_GPU"?D::Sync::CPU_TO_GPU:sync=="GPU_TO_CPU"?D::Sync::GPU_TO_CPU:D::Sync::BOTH;
                need(entry["capacity"].IsUint()&&entry["maximum_capacity"].IsUint(),"AUTHORED_RESOURCE_CAPACITY");
                r.capacity=entry["capacity"].GetUint();r.maximumCapacity=entry["maximum_capacity"].GetUint();
                auto def=literal(s,entry["default"]);for(size_t i=0;i<def.size();++i)r.defaultValue[i]=s.kind=="bool"?uint32_t(def[i]!=0):def[i];
                auto const& initial=entry["initial"];need(initial.IsArray()&&initial.Size()<=D::MAX_ELEMENTS,"AUTHORED_RESOURCE_INITIAL_COUNT");
                for(auto const& element:initial.GetArray())for(uint32_t word:literal(s,element))r.initial.push_back(s.kind=="bool"?uint32_t(word!=0):word);
                if(s.kind=="position") {
                    need(mHasPositionFrame,"AUTHORED_POSITION_FRAME_REQUIRED");r.origin=mPositionOrigin;
                    r.frameDomain=string(d["position_frame"]["domain"])=="UE_NIAGARA_SIMULATION_CM_ZUP"?1:2;
                }
                r.validate();mResourceSlots.emplace(name,int(mResourceDeclarations.size()));mResourceDeclarations.push_back(std::move(r));
            }
            mResult.resourceCache=D::encode(mResourceDeclarations);
        }
        if(d.HasMember("frame_inputs")) {
            auto const& inputs=d["frame_inputs"];
            need(inputs.IsObject()&&inputs.MemberCount()>0&&inputs.MemberCount()<=16,"AUTHORED_FRAME_INPUT_COUNT");
            // ABI03 remains byte-identical for existing float/matrix inputs.
            // ABI04 carries explicit scalar kinds;Int32 uses two exact16-bit
            // finite float lanes,never a lossy float cast or rawNaN payload.
            bool typed=false;
            for(auto const& name:keys(inputs)) {
                auto s=shape(inputs[name.c_str()]);
                typed|=s.kind=="int"||s.kind=="bool"||s.kind=="position";
            }
            auto& cache=mResult.frameCache;cache.push_back(uint8_t(inputs.MemberCount()|(typed?0x80:0)));
            if(typed)for(double value:mPositionOrigin) {
                uint64_t bits;std::memcpy(&bits,&value,8);
                for(int i=0;i<8;i++)cache.push_back(uint8_t(bits>>(i*8)));
            }
            for(auto const& name:keys(inputs)) {
                need(ident(name),"AUTHORED_FRAME_INPUT_NAME");auto const& entry=inputs[name.c_str()];
                fields(entry,{"kind","width","keys","units"});auto s=shape(entry);
                need(s.kind=="float"||s.kind=="matrix"||s.kind=="position"||
                    ((s.kind=="int"||s.kind=="bool")&&s.width==1),"AUTHORED_FRAME_INPUT_TYPE_REQUIRED");
                auto units=string(entry["units"]);
                need(s.kind=="matrix"?(units=="COLUMN_MAJOR_SOLUM"||units=="UE_ROW_VECTOR_CM_Z_UP"):
                    s.kind=="position"?(units=="UE_SIMULATION_CM_Z_UP"&&mHasPositionFrame&&
                        string(d["position_frame"]["domain"])=="UE_NIAGARA_SIMULATION_CM_ZUP"):
                    s.kind=="int"?units=="INTEGER":s.kind=="bool"?units=="BOOLEAN":
                    units=="SCALAR"||units=="SECONDS"||units=="RADIANS"||units=="METRES_Y_UP"||units=="LINEAR_COLOR",
                    "AUTHORED_FRAME_INPUT_UNITS");
                auto const& providerKeys=entry["keys"];unsigned count=s.kind=="matrix"?16:s.width;
                need(providerKeys.IsArray()&&providerKeys.Size()==count,"AUTHORED_FRAME_INPUT_KEY_COUNT");
                unsigned rows=s.kind=="matrix"?4:1;
                need(mFrameRows+rows<=16,"AUTHORED_FRAME_INPUT_ROW_BUDGET");
                mFrameInputs.emplace(name,FrameInput{s,mFrameRows});
                cache.push_back(uint8_t(mFrameRows));cache.push_back(uint8_t(count));
                if(typed)cache.push_back(s.kind=="float"?0:s.kind=="int"?1:s.kind=="bool"?2:s.kind=="position"?3:4);
                for(auto const& key:providerKeys.GetArray()) {
                    auto k=string(key);need(ident(k),"AUTHORED_FRAME_INPUT_PROVIDER_KEY");
                    cache.push_back(uint8_t(k.size()));cache.insert(cache.end(),k.begin(),k.end());
                }
                mFrameRows+=rows;
            }
        }
        if(d.HasMember("execution_profile")) {
            need(string(d["execution_profile"])=="FIXED_POPULATION_ACCEPTED_SEQUENCE_V1","AUTHORED_EXECUTION_PROFILE_UNSUPPORTED");
            mFixedExecutionProfile=true;
        }
        if(d.HasMember("noise_profile")) {
            need(string(d["noise_profile"])=="UE51_VECTOR_VM_NOISE","AUTHORED_NOISE_PROFILE_UNSUPPORTED");
            mVmNoiseProfile=true;
        }
        auto const& attrs=d["attributes"];
        need(attrs.IsObject()&&attrs.MemberCount()>=1&&attrs.MemberCount()<=256,"AUTHORED_PROGRAM_ATTRIBUTES");
        for(auto const& name:keys(attrs)) {
            need(ident(name),"AUTHORED_PROGRAM_ATTRIBUTE_NAME");auto const& entry=attrs[name.c_str()];
            auto s=shape(entry);std::vector<uint32_t> seed;
            if(s.kind=="position") {
                need(mHasPositionFrame,"AUTHORED_POSITION_FRAME_REQUIRED");
                fields(entry,{"kind","width","initial","initial_world"},{"kind","width"});
                need(entry.HasMember("initial")!=entry.HasMember("initial_world"),"AUTHORED_POSITION_INITIAL_ONE_DOMAIN_REQUIRED");
                if(entry.HasMember("initial_world")) {
                    auto const& world=entry["initial_world"];
                    need(world.IsArray()&&world.Size()==3,"AUTHORED_POSITION_WORLD_SHAPE");
                    for(int i=0;i<3;++i) {
                        need(world[i].IsNumber()&&std::isfinite(world[i].GetDouble()),"AUTHORED_POSITION_WORLD_FINITE");
                        // UE5.1.1 NiagaraTypes.cpp125-148:subtract system
                        // world origin in double BEFORE float simulation cast.
                        float relative=float(world[i].GetDouble()-mPositionOrigin[i]);
                        need(std::isfinite(relative),"AUTHORED_POSITION_RELATIVE_FLOAT_RANGE");
                        uint32_t bits;std::memcpy(&bits,&relative,4);seed.push_back(bits);
                    }
                } else seed=literal(s,entry["initial"]);
            } else {fields(entry,{"kind","width","initial"});seed=literal(s,entry["initial"]);}
            mDeclaredShapes[name]=s;
            if(s.kind=="matrix") {
                // Source matrices are logical row-major float4x4. Physical
                // transport stays the SAME sorted float4 lane ABI,not a new
                // GPU storage/codec. Alias collisions and budgets fail cold.
                for(int row=0;row<4;++row) {
                    auto slot=name+".row"+std::to_string(row);
                    need(ident(slot),"AUTHORED_PROGRAM_MATRIX_SLOT_NAME_BUDGET");
                    Field field{slot,{"float",4},{}};
                    std::copy(seed.begin()+row*4,seed.begin()+row*4+4,field.seed.begin());
                    mResult.fields.push_back(std::move(field));mSlots[name].push_back(slot);
                }
            } else {
                Field field{name,s.kind=="position"?Shape{"float",3}:s,{}};std::copy(seed.begin(),seed.end(),field.seed.begin());
                mResult.fields.push_back(std::move(field));mSlots[name]={name};
            }
        }
        need(mResult.fields.size()<=256,"GPU_FIELD_LAYOUT_BUDGET");
        std::sort(mResult.fields.begin(),mResult.fields.end(),[](auto const& a,auto const& b){return a.name<b.name;});
        for(size_t i=0;i<mResult.fields.size();++i) {
            auto const& name=mResult.fields[i].name;
            need(!mOffsets.count(name),"AUTHORED_PROGRAM_MATRIX_SLOT_COLLISION");mOffsets[name]=int(i);
        }
        // Declared high-level matrix names are not physical lane names. Their
        // rows need not be consecutive when other declared names interleave.
        for(auto const& item:mDeclaredShapes)if(item.second.kind=="matrix")mOffsets[item.first]=mOffsets.at(mSlots.at(item.first)[0]);
        auto const& functions=d["functions"];
        need(functions.IsObject()&&functions.MemberCount()<=32,"AUTHORED_PROGRAM_FUNCTION_BUDGET");
        for(auto const& name:keys(functions)) {
            need(ident(name),"AUTHORED_PROGRAM_FUNCTION_NAME");auto const& body=functions[name.c_str()];
            fields(body,{"parameters","instructions","result","effects"},{"parameters","instructions","result"});
            effectFlags(body);
            need(body["parameters"].IsArray()&&body["parameters"].Size()<=16,"AUTHORED_PROGRAM_FUNCTION_PARAMETERS");
            for(auto const& parameter:body["parameters"].GetArray()) {
                fields(parameter,{"kind","width"});auto type=shape(parameter);
                need(type.kind!="position"||mHasPositionFrame,"AUTHORED_POSITION_FRAME_REQUIRED");
            }
            need(body["instructions"].IsArray()&&body["instructions"].Size()>=1&&body["instructions"].Size()<=512,"AUTHORED_PROGRAM_FUNCTION_INSTRUCTIONS");
        }
        auto const& stages=d["stages"];need(stages.IsObject()&&stages.MemberCount()>0,"AUTHORED_PROGRAM_STAGES");
        for(auto const& name:keys(stages))need(name=="SPAWN"||name=="INITIALIZE"||name=="UPDATE"||name=="EVENT"||name=="OUTPUT","AUTHORED_PROGRAM_STAGES");
        // Port validation/serialization remains the existing StageProgramme
        // boundary;this cold frontend must also refuse unsupported bindings.
        if(d.HasMember("ports"))validatePorts(d["ports"]);
    }
    Shape attribute(std::string const& name)const {
        auto it=mDeclaredShapes.find(name);need(it!=mDeclaredShapes.end(),"AUTHORED_PROGRAM_ATTRIBUTE_READ_TYPE");
        return it->second;
    }
    void validatePorts(Value const& ports) {
        fields(ports,{"domain","space","inputs","outputs"});
        need(string(ports["domain"])=="MESH_VERTICES"&&string(ports["space"])=="LOCAL","AUTHORED_PROGRAM_PORT_DOMAIN_SPACE");
        auto const& inputs=ports["inputs"];auto const& outputs=ports["outputs"];
        need(inputs.IsObject()&&inputs.MemberCount()<=256,"AUTHORED_PROGRAM_PORT_INPUTS");
        std::map<std::string,int> widths{{"POSITION",3},{"UV0",2},{"NORMAL",3},{"SOURCE_COLOR",4},{"SOURCE_TANGENT",4}};
        for(auto const& name:keys(inputs)) {
            auto s=attribute(name);std::string semantic=string(inputs[name.c_str()]);
            need(widths.count(semantic)&&s==Shape{"float",widths.at(semantic)},"AUTHORED_PROGRAM_PORT_INPUT_TYPE");
        }
        need(outputs.IsObject()&&outputs.MemberCount()>=1&&outputs.MemberCount()<=13&&outputs.HasMember("POSITION"),"AUTHORED_PROGRAM_PORT_OUTPUTS");
        widths={{"POSITION",3},{"UV0",2},{"UV1",2},{"COLOR",4},{"TANGENTS",4}};
        for(int i=0;i<8;++i)widths["CUSTOM"+std::to_string(i)]=0;
        for(auto const& semantic:keys(outputs)) {
            auto s=attribute(string(outputs[semantic.c_str()]));
            need(widths.count(semantic)&&s.kind=="float"&&(!widths.at(semantic)||widths.at(semantic)==s.width),"AUTHORED_PROGRAM_PORT_OUTPUT_TYPE");
        }
        mResult.hasPorts=true;auto& out=mResult.portCache;
        auto u16=[&](unsigned value){out.push_back(uint8_t(value));out.push_back(uint8_t(value>>8));};
        out.push_back(1);out.push_back(1);u16(inputs.MemberCount());
        std::vector<std::string> in{"POSITION","UV0","NORMAL","SOURCE_COLOR","SOURCE_TANGENT"};
        std::vector<std::string> target{"POSITION","UV0","UV1","COLOR","TANGENTS"};
        for(int i=0;i<8;++i)target.push_back("CUSTOM"+std::to_string(i));
        for(auto const& name:keys(inputs)) {
            auto value=string(inputs[name.c_str()]);u16(unsigned(mOffsets.at(name)));
            out.push_back(uint8_t(std::find(in.begin(),in.end(),value)-in.begin()));out.push_back(0);
        }
        u16(outputs.MemberCount());u16(0);
        for(size_t i=0;i<target.size();++i)if(outputs.HasMember(target[i].c_str())) {
            auto name=string(outputs[target[i].c_str()]);out.push_back(uint8_t(i));
            out.push_back(uint8_t(attribute(name).width));u16(unsigned(mOffsets.at(name)));
        }
    }
    static int published(Stage const& stage,std::string const& name) {
        for(auto const& item:stage.outputs)if(item.first==name)return item.second;
        return -1;
    }
    static void publish(Stage& stage,std::string const& name,int value) {
        for(auto& item:stage.outputs)if(item.first==name){item.second=value;return;}
        stage.outputs.emplace_back(name,value);
    }
    std::vector<int> emit(Stage& stage,Value const& instructions,std::vector<int> const& parameters,
            std::vector<std::string> const& stack,bool pure,int group,uint32_t effects=0) {
        need(instructions.IsArray()&&instructions.Size()<=512,"AUTHORED_PROGRAM_INSTRUCTION_BUDGET");
        std::vector<int> remap;
        for(auto const& raw:instructions.GetArray()) {
            auto s=shape(raw);need(raw.HasMember("op")&&raw.HasMember("args"),"AUTHORED_PROGRAM_INSTRUCTION");
            need(s.kind!="position"||mHasPositionFrame,"AUTHORED_POSITION_FRAME_REQUIRED");
            auto op=string(raw["op"]);auto const& args=raw["args"];need(args.IsArray(),"AUTHORED_PROGRAM_OPERAND_ORDER");
            std::vector<int> actual;
            for(auto const& arg:args.GetArray()) {
                need(arg.IsInt()&&arg.GetInt()>=0&&size_t(arg.GetInt())<remap.size(),"AUTHORED_PROGRAM_OPERAND_ORDER");actual.push_back(remap[arg.GetInt()]);
            }
            std::set<std::string> allowed{"op","kind","width","args"};
            if(op=="ARG") {
                allowed.insert("parameter");fields(raw,allowed);auto const& p=raw["parameter"];
                need(pure&&actual.empty()&&p.IsInt()&&p.GetInt()>=0&&size_t(p.GetInt())<parameters.size(),"AUTHORED_PROGRAM_ARGUMENT");
                int r=parameters[p.GetInt()];need(stage.code[r].shape==s,"AUTHORED_PROGRAM_ARGUMENT_TYPE");remap.push_back(r);continue;
            }
            if(op=="CALL") {
                allowed.insert("function");fields(raw,allowed);auto target=string(raw["function"]);
                auto const& functions=mDocument["functions"];
                need(ident(target)&&functions.HasMember(target.c_str())&&std::find(stack.begin(),stack.end(),target)==stack.end()&&stack.size()<8,"AUTHORED_PROGRAM_FUNCTION_CYCLE_OR_MISSING");
                auto const& body=functions[target.c_str()];need(actual.size()==body["parameters"].Size(),"AUTHORED_PROGRAM_CALL_ARITY");
                for(size_t i=0;i<actual.size();++i)need(stage.code[actual[i]].shape==shape(body["parameters"][unsigned(i)]),"AUTHORED_PROGRAM_CALL_TYPE");
                auto childEffects=effectFlags(body);
                need(!pure||!(childEffects&~effects),"AUTHORED_FUNCTION_EFFECTS_CALLER_UNDECLARED");
                auto nested=stack;nested.push_back(target);auto inner=emit(stage,body["instructions"],actual,nested,true,group,childEffects);
                auto const& output=body["result"];need(output.IsInt()&&output.GetInt()>=0&&size_t(output.GetInt())<inner.size(),"AUTHORED_PROGRAM_FUNCTION_RESULT");
                int r=inner[output.GetInt()];need(stage.code[r].shape==s,"AUTHORED_PROGRAM_FUNCTION_RESULT_TYPE");remap.push_back(r);continue;
            }
            bool leaf=op=="CURRENT_PARTICLE_FIELD"||op=="INITIAL_PARTICLE_FIELD";
            need(!pure||!(leaf||op=="LINKED_PARTICLE_FIELD"||op=="OWNER_POSITION"||op=="CURRENT_STEP_DELTA"),"AUTHORED_PROGRAM_FUNCTION_NOT_PURE");
            bool resource=op.compare(0,10,"Resource::")==0&&op!="Resource::OperationValid";
            uint32_t requiredEffects=randomOp(op)?1u:op=="Util::ExecIndex"?2u:op=="FRAME_INPUT"?4u:resource?8u:0u;
            need(!pure||!requiredEffects||(effects&requiredEffects),"AUTHORED_FUNCTION_EFFECTS_REQUIRED");
            if((requiredEffects&3u)||op=="Util::SpawnInterpolation")
                need(mFixedExecutionProfile,"AUTHORED_EXECUTION_PROFILE_REQUIRED");
            if(op=="Numeric::Noise")need(mVmNoiseProfile,"AUTHORED_NOISE_PROFILE_REQUIRED");
            if(op=="CONST")allowed.insert("values");
            if(leaf)allowed.insert("source_field");
            if(op=="FRAME_INPUT")allowed.insert("source_field");
            if(op=="LINKED_PARTICLE_FIELD")allowed.insert("source_field");
            if(resource)allowed.insert("resource");
            if(op=="NATIVE_CURVE")for(auto name:{"curve_receiver","curve_source_sha256","values"})allowed.insert(name);
            if(op=="COMPONENT")allowed.insert("component");
            fields(raw,allowed);Instruction node;node.op=op;node.shape=s;node.args=actual;
            if(op=="CONST")node.literal=literal(s,raw["values"]);
            if(op=="NATIVE_CURVE") {
                node.field=string(raw["curve_receiver"]);auto found=mCurveSlots.find(node.field);
                need(found!=mCurveSlots.end(),"AUTHORED_CURVE_RECEIVER_UNBOUND");node.component=found->second;
                auto const& curve=mCurves[node.component];
                need(s==Shape{"float",int(curve.channels)}&&string(raw["curve_source_sha256"])==curve.sourceSha,
                    "AUTHORED_CURVE_RECEIVER_IDENTITY_OR_SHAPE");
                auto meta=literal({"float",3},raw["values"]);
                float intervals=float(curve.intervals);uint32_t bits;std::memcpy(&bits,&intervals,4);
                need(meta==std::vector<uint32_t>{curve.minimum,curve.inverse,bits},"AUTHORED_CURVE_BINDING_LAYOUT");
                need(actual.size()==1&&stage.code[actual[0]].shape==Shape{"float",1},"AUTHORED_CURVE_TIME_SCALAR_FLOAT");
            }
            if(resource) {
                node.field=string(raw["resource"]);auto found=mResourceSlots.find(node.field);
                need(found!=mResourceSlots.end(),"AUTHORED_RESOURCE_BINDING_MISSING");node.component=found->second;
                auto const& declaration=mResourceDeclarations[node.component];
                need(declaration.semantics!=ResourceDeclaration::Semantics::UE51_CPU,"RESOURCE_CPU_EXECUTION_NOT_BOUND");
                need(declaration.sync==ResourceDeclaration::Sync::NONE,"RESOURCE_CPU_GPU_SYNC_NOT_BOUND");
            }
            if(op=="FRAME_INPUT") {
                node.field=string(raw["source_field"]);auto found=mFrameInputs.find(node.field);
                need(actual.empty()&&found!=mFrameInputs.end()&&found->second.shape==s,"AUTHORED_FRAME_INPUT_BINDING_TYPE");
                node.component=int(found->second.row);
            }
            if(op=="LINKED_PARTICLE_FIELD") {
                node.field=string(raw["source_field"]);auto found=mLinkedFields.find(node.field);
                need(actual.size()==1&&stage.code[actual[0]].shape==Shape{"int",1}
                    &&found!=mLinkedFields.end()&&found->second.shape==s,"AUTHORED_LINKED_PARTICLE_BINDING_TYPE");
                node.component=int(found->second.slot);
            }
            if(op=="COMPONENT") {
                need(raw["component"].IsInt(),"GPU_COMPONENT_SHAPE_INVALID");node.component=raw["component"].GetInt();
            }
            if(leaf) {
                node.field=string(raw["source_field"]);
                need(ident(node.field)&&attribute(node.field)==s,"AUTHORED_PROGRAM_ATTRIBUTE_READ_TYPE");
                need(actual.empty(),"AUTHORED_PROGRAM_ATTRIBUTE_READ_ARITY");
                need(op!="INITIAL_PARTICLE_FIELD"||group==1,"AUTHORED_PROGRAM_INITIAL_READ_BEFORE_INITIALIZE");
                int r=published(stage,node.field);
                if(op=="CURRENT_PARTICLE_FIELD"&&r>=0){remap.push_back(r);continue;}
            }
            if(op.compare(0,4,"CMP_")==0) {
                need(actual.size()==2&&stage.code[actual[0]].shape==stage.code[actual[1]].shape,"AUTHORED_PROGRAM_COMPARISON_TYPE");
                need(stage.code[actual[0]].shape.kind!="bool"||op=="CMP_EQ"||op=="CMP_NE","AUTHORED_PROGRAM_BOOL_ORDER");
            }
            // Pinned UE5.1.1 FNiagaraOpInfo::CreateHlslForAddedInputs69-87
            // folds left in input order. Expand once,cold,into the SAME binary
            // SSA instructions;there is no variadic runtime evaluator.
            static std::set<std::string> const addedInputs{
                "Integer::BitAnd","Integer::BitOr","Integer::BitXOr","Integer::BitLShift","Integer::BitRShift",
                "Boolean::LogicAnd","Boolean::LogicOr","Numeric::Min","Numeric::Max",
                "Numeric::Add","Numeric::Subtract","Numeric::Mul","Matrix::MatrixMultiply","Numeric::Hash Integer","Numeric::Hash Float"};
            if(op=="Numeric::Hash Integer"||op=="Numeric::Hash Float") {
                need(actual.size()>=2&&s==Shape{op=="Numeric::Hash Float"?"float":"int",1},"GPU_SOURCE_HASH_RESULT_SHAPE");
                for(int a:actual)need(stage.code[a].shape==Shape{"int",1},"GPU_SOURCE_HASH_SCALAR_INT_INPUTS");
            }
            if(op=="Numeric::Min"||op=="Numeric::Max") {
                int positions=0;for(int a:actual)positions+=stage.code[a].shape.kind=="position";
                // Preserve UE's exact pair validation before binary folding;
                // mixed extra numeric pins require a separate typed contract.
                need(!positions||(positions==2&&actual.size()==2),"GPU_POSITION_RANGE_PAIR_REQUIRED");
            }
            if(actual.size()>2&&addedInputs.count(op)) {
                int left=actual[0];
                bool arithmetic=op=="Numeric::Add"||op=="Numeric::Subtract"||op=="Numeric::Mul";
                bool numericFold=arithmetic||op=="Numeric::Min"||op=="Numeric::Max";
                if(arithmetic) {
                    int positions=0;
                    for(int a:actual) {
                        auto const& k=stage.code[a].shape.kind;
                        need(k=="int"||k=="float"||k=="position","GPU_ARITHMETIC_TYPE_UNPROVEN");
                        positions+=k=="position";
                    }
                    need(!positions||(mHasPositionFrame&&positions<=(op=="Numeric::Add"?1:2)
                        &&op!="Numeric::Mul"),"GPU_POSITION_ARITHMETIC_OPERATION_REQUIRED");
                    if(positions) {
                        // The custom source output is3wide. HLSL truncates
                        // wider numeric operands;their fourth components
                        // cannot influence these componentwise expressions.
                        // Narrow cold SSA once,not the live particle fields.
                        for(int& a:actual) {
                            auto shape=stage.code[a].shape;
                            need(shape.width==1||shape.width==3||shape.width==4,"GPU_POSITION_ARITHMETIC_VECTOR_REQUIRED");
                            if(shape.width!=4)continue;
                            need(stage.code.size()+4<512,"AUTHORED_PROGRAM_EXPANDED_INSTRUCTION_BUDGET");
                            std::vector<int> lanes;
                            for(int lane=0;lane<3;++lane) {
                                Instruction component;component.op="COMPONENT";component.shape={shape.kind,1};component.args={a};component.component=lane;
                                lanes.push_back(int(stage.code.size()));stage.code.push_back(std::move(component));
                            }
                            Instruction packed;packed.op="PACK";packed.shape={shape.kind,3};packed.args=std::move(lanes);
                            a=int(stage.code.size());stage.code.push_back(std::move(packed));
                        }
                        left=actual[0];
                    }
                }
                for(size_t i=1;i<actual.size();++i) {
                    need(stage.code.size()<512,"AUTHORED_PROGRAM_EXPANDED_INSTRUCTION_BUDGET");
                    Instruction folded=node;folded.args={left,actual[i]};folded.generated=true;
                    if(numericFold) {
                        auto const& a=stage.code[left].shape;auto const& b=stage.code[actual[i]].shape;
                        int positions=(a.kind=="position")+(b.kind=="position");
                        // UE emits one parenthesized left fold. Preserve the
                        // type of EACH subexpression,including Int32 wrap
                        // before a later float pin;do not promote it early.
                        folded.shape=positions?Shape{positions==2?"float":"position",3}:
                            Shape{a.kind=="float"||b.kind=="float"?"float":"int",std::max(a.width,b.width)};
                    }
                    left=int(stage.code.size());stage.code.push_back(std::move(folded));
                }
                need(stage.code[left].shape==s,"GPU_ADDED_INPUT_OUTPUT_SHAPE_REQUIRED");
                remap.push_back(left);continue;
            }
            need(stage.code.size()<512,"AUTHORED_PROGRAM_EXPANDED_INSTRUCTION_BUDGET");
            remap.push_back(int(stage.code.size()));stage.code.push_back(std::move(node));
        }
        return remap;
    }
    void expand(int group) {
        auto& stage=mResult.stages[group];auto const& stages=mDocument["stages"];
        std::vector<std::string> names=group==0?std::vector<std::string>{"SPAWN","INITIALIZE"}:std::vector<std::string>{"UPDATE","EVENT","OUTPUT"};
        for(auto const& name:names) {
            if(!stages.HasMember(name.c_str()))continue;auto const& body=stages[name.c_str()];fields(body,{"instructions","fields"});
            need(body["fields"].IsObject()&&body["fields"].MemberCount()<=256,"AUTHORED_PROGRAM_OUTPUTS");
            auto remap=emit(stage,body["instructions"],{},{},false,group);
            for(auto const& field:keys(body["fields"])) {
                auto const& index=body["fields"][field.c_str()];
                need(mOffsets.count(field)&&index.IsInt()&&index.GetInt()>=0&&size_t(index.GetInt())<remap.size(),"AUTHORED_PROGRAM_OUTPUT_ATTRIBUTE");
                int r=remap[index.GetInt()];need(stage.code[r].shape==attribute(field),"AUTHORED_PROGRAM_OUTPUT_TYPE");publish(stage,field,r);
            }
            stage.orderedStages.push_back(name);
        }
        if(stage.outputs.empty()) {
            auto const& field=*mDeclaredShapes.begin();Instruction identity;identity.op="CURRENT_PARTICLE_FIELD";identity.field=field.first;identity.shape=field.second;
            stage.code.push_back(std::move(identity));publish(stage,field.first,int(stage.code.size())-1);
        }
    }
    static std::string number(int value){return std::to_string(value);}
    static std::string floatBits(uint32_t bits) {
        std::ostringstream stream;stream<<"uintBitsToFloat(0x"<<std::hex<<std::setw(8)<<std::setfill('0')<<bits<<"u)";return stream.str();
    }
    struct FloatIntrinsic {int arity;unsigned scalarInputs;bool scalarOutput;std::string expression;};
    static std::map<std::string,FloatIntrinsic>const& floatIntrinsics() {
        // Pinned UE5.1.1 NiagaraEditorCommon.cpp406-429,479-830,1006-1018.
        // Cold source lowering only. Period-aware ops are NOT radians aliases;
        // source scalar pins stay scalar,while Numeric pins admit float1..4.
        static std::map<std::string,FloatIntrinsic>const table{
            {"Numeric::Exp",{1,0,false,"exp({0})"}},
            {"Numeric::Exp2",{1,0,false,"exp2({0})"}},
            {"Numeric::Log",{1,0,false,"log({0})"}},
            {"Numeric::Log2",{1,0,false,"log2({0})"}},
            {"Numeric::Sqrt",{1,0,false,"sqrt({0})"}},
            {"Numeric::RSqrt",{1,0,false,"inversesqrt({0})"}},
            {"Numeric::Rcp",{1,0,false,"({one}/{0})"}},
            {"Numeric::RcpFast",{1,0,false,"({one}/{0})"}},
            {"Numeric::Pow",{2,0,false,"pow(max({0},{zero}),{1})"}},
            {"Numeric::Ceil",{1,0,false,"ceil({0})"}},
            {"Numeric::Floor",{1,0,false,"floor({0})"}},
            {"Numeric::Round",{1,0,false,"roundEven({0})"}},
            {"Numeric::Trunc",{1,0,false,"trunc({0})"}},
            {"Numeric::Frac",{1,0,false,"fract({0})"}},
            {"Numeric::Sine",{2,3,true,"sin({0}*({tau}/{1}))"}},
            {"Numeric::Sine(Radians)",{1,0,false,"sin({0})"}},
            {"Numeric::Sine(Degrees)",{1,0,false,"sin(({pi}/180.0)*{0})"}},
            {"Numeric::Cosine",{2,3,true,"cos({0}*({tau}/{1}))"}},
            {"Numeric::Cosine(Radians)",{1,0,false,"cos({0})"}},
            {"Numeric::Cosine(Degrees)",{1,0,false,"cos(({pi}/180.0)*{0})"}},
            {"Numeric::Tangent",{2,3,true,"tan({0}*({tau}/{1}))"}},
            {"Numeric::Tangent(Radians)",{1,0,false,"tan({0})"}},
            {"Numeric::Tangent(Degrees)",{1,0,false,"tan(({pi}/180.0)*{0})"}},
            {"Numeric::ArcSine",{2,2,false,"asin({0})*({1}/{tau})"}},
            {"Numeric::ArcSine(Radians)",{1,0,false,"asin({0})"}},
            {"Numeric::ArcSine(Degrees)",{1,0,false,"(180.0/{pi})*asin({0})"}},
            {"Numeric::ArcCosine",{2,2,false,"acos({0})*({1}/{tau})"}},
            {"Numeric::ArcCosine(Radians)",{1,0,false,"acos({0})"}},
            {"Numeric::ArcCosine(Degrees)",{1,0,false,"(180.0/{pi})*acos({0})"}},
            {"Numeric::ArcTangent",{2,2,false,"atan({0})*({1}/{tau})"}},
            {"Numeric::ArcTangent(Radians)",{1,0,false,"atan({0})"}},
            {"Numeric::ArcTangent(Degrees)",{1,0,false,"(180.0/{pi})*atan({0})"}},
            {"Numeric::ArcTangent2",{3,4,false,"atan({0},{1})*({2}/{tau})"}},
            {"Numeric::ArcTangent2(Radians)",{2,0,false,"atan({0},{1})"}},
            {"Numeric::ArcTangent2(Degrees)",{2,0,false,"atan({0},{1})*(180.0/{pi})"}},
            {"Numeric::DegreesToRadians",{1,1,true,"({pi}/180.0)*{0}"}},
            {"Numeric::RadiansToDegrees",{1,1,true,"(180.0/{pi})*{0}"}},
            {"Numeric::PI",{0,0,true,"{pi}"}},
            {"Numeric::TWO_PI",{0,0,true,"{tau}"}}
        };
        return table;
    }
public:
    // Cold introspection uses the exact admission switch used by shader().
    // Arity support is NOT semantic/type/resource/runtime readiness.
    static int operationArity(std::string const& op) {
            if(op=="Resource::CounterGet"||op=="Resource::ArrayLength"||op=="Resource::ArrayLastIndex")return 0;
            if(op=="Resource::CounterIncrement"||op=="Resource::CounterDecrement"||op=="Resource::ArrayGet"
                    ||op=="Resource::ArrayIsValidIndex"||op=="Resource::ArrayPop"||op=="Resource::OperationValid")return 1;
            if(op=="Resource::CounterAdd"||op=="Resource::CounterExchange"||op=="Resource::ArrayAdd")return 2;
            if(op=="Resource::ArraySet"||op=="Resource::ArrayAtomicAdd"||op=="Resource::ArrayAtomicMin"||op=="Resource::ArrayAtomicMax")return 3;
            if(randomOp(op))return op.compare(0,19,"Numeric::SeededRand")==0?4:1;
            if(op=="Numeric::Hash Integer"||op=="Numeric::Hash Float")return 2;
            if(op=="Numeric::Noise")return 1;
            if(op=="Util::ExecIndex"||op=="Util::SpawnInterpolation")return 0;
            auto intrinsic=floatIntrinsics().find(op);
            if(intrinsic!=floatIntrinsics().end())return intrinsic->second.arity;
            if(op=="CONST"||op=="CURRENT_PARTICLE_FIELD"||op=="INITIAL_PARTICLE_FIELD"||op=="OWNER_POSITION"||op=="CURRENT_STEP_DELTA"||op=="FRAME_INPUT")return 0;
            if(op=="LINKED_PARTICLE_FIELD")return 1;
            if(op=="SELECT"||op=="Numeric::Clamp"||op=="Numeric::Madd"||op=="Numeric::Lerp")return 3;
            if(op=="Matrix::Transpose"||op=="Matrix::Row0"||op=="Matrix::Row1"||op=="Matrix::Row2"||op=="Matrix::Row3")return 1;
            if(op=="Matrix::MatrixMultiply"||op=="Matrix::MatrixVectorMultiply"||op=="Matrix::TransformPosition"||op=="Matrix::TransformVector")return 2;
            static std::set<std::string> const unary{"COMPONENT","SQRT","RSQRT","RCP","SIN","COS","NORMALIZE","ACOS","ABS","FLOOR","NEGATE",
                "Integer::BitNot","Boolean::LogicNot","Numeric::Sign","Numeric::Step","Numeric::Ceil","Numeric::Trunc","Numeric::Frac",
                "Numeric::Length","Numeric::Normalize","Numeric::Abs","Numeric::Negate","Numeric::OneMinus","CAST","BITCAST_FLOAT_TO_INT","BITCAST_INT_TO_FLOAT","FLOAT_TO_UINT_BITS","UINT_BITS_TO_FLOAT","Position::ToSimulationVector","Position::FromSimulationVector","NATIVE_CURVE"};
            if(unary.count(op))return 1;
            static std::set<std::string> const binary{"Numeric::Add","Numeric::Subtract","Numeric::Mul","Numeric::Div","POW",
                "CMP_GT","CMP_LT","CMP_LE","CMP_GE","CMP_EQ","CMP_NE","Integer::BitAnd","Integer::BitOr","Integer::BitXOr","Integer::BitLShift","Integer::BitRShift","UINT_BITS_RSHIFT",
                "Boolean::LogicAnd","Boolean::LogicOr","Boolean::LogicEq","Boolean::LogicNEq","Numeric::Min","Numeric::Max",
                "Numeric::Dot","Numeric::DistancePos","Vector3::Cross","Numeric::CmpLT","Numeric::CmpLE","Numeric::CmpGT",
                "Numeric::CmpGE","Numeric::CmpEQ","Numeric::CmpNEQ","Numeric::FMod","Numeric::FModFast","FIND_QUAT_BETWEEN"};
            if(binary.count(op))return 2;
            return -1;
    }
private:
    std::string shader(int group) const {
        auto const& stage=mResult.stages[group];auto const& code=stage.code;
        std::vector<std::string> lines={"#version 450","layout(local_size_x=64) in;",
            "layout(set=0,binding=0,std430) readonly buffer Current {vec4 currentData[];};",
            std::string("layout(set=0,binding=1,std430) ")+(group==0?"":"readonly ")+"buffer Initial {vec4 initialData[];};",
            "layout(set=0,binding=2,std430) writeonly buffer Output {vec4 outputData[];};",
            "layout(set=0,binding=3,std140) uniform Invocation {",
            "uvec4 dispatch; vec4 positionDelta; vec4 ownerRows[16];"+
                std::string(mResourceDeclarations.empty()&&!mResult.linkedParticleFields?"":"uvec4 resourceSlots[8];")+
                std::string(mResult.linkedParticleFields?"uvec4 linkedPadding[3];uvec4 particleLink;":"")+"} inputData;",
            "vec4 sourceRand4(uint thread,uint tick,uint counter) {",
            "uvec4 v=uvec4(counter,thread,tick,thread)*1664525u+1013904223u;",
            "v.x+=v.y*v.w;v.y+=v.z*v.x;v.z+=v.x*v.y;v.w+=v.y*v.z;",
            "v.x+=v.y*v.w;v.y+=v.z*v.x;v.z+=v.x*v.y;v.w+=v.y*v.z;",
            "return vec4(v>>8u)/16777216.0;}",
            "layout(set=0,binding=4,std430) buffer Health {uint faultMask;} health;",
            "void main(){uint particle=gl_GlobalInvocationID.x;",
            "if(particle>=inputData.dispatch.x)return;",
            "uint base=particle*"+number(int(mResult.fields.size()))+"u;",
            "uint randomCounter=0xffffffffu;",
            "for(uint i=0u;i<"+number(int(mResult.fields.size()))+"u;i++)outputData[base+i]=currentData[base+i];"};
        if(mResult.linkedParticleFields) {
            auto main=std::find_if(lines.begin(),lines.end(),[](auto const& line){return line.compare(0,11,"void main()")==0;});
            lines.insert(main,"layout(set=0,binding="+std::string(mResourceDeclarations.empty()?"5":"6")+
                ",std430) readonly buffer LinkedParticles {vec4 linkedParticles[];};");
        }
        if(!mResourceDeclarations.empty()) {
            // Cold schema fixes these slots. Validate range/tag/flags before
            // loading user-addressed storage; resource faults quarantine the
            // whole existing programme, not an unbounded shader OOB read.
            std::string helpers=
                "layout(set=0,binding=5,std430) buffer Resources {int words[];} resources;\n"
                "bool resourceHeader(uint slot,uint tag,out uint h) {\n"
                "uint n=uint(resources.words.length());uvec4 m=inputData.resourceSlots[slot];h=m.x;\n"
                "if(n<4u||h<4u||h>n-4u||n-h<12u)return false;\n"
                "if(uint(resources.words[0])!=n||uint(resources.words[2])!=0x53565231u||m.y!=tag)return false;\n"
                "if(uint(resources.words[h])!=tag||uint(resources.words[h+3u])!=m.z||uint(resources.words[h+6u])!=m.w)return false;\n"
                "uint width=(tag>>8u)&15u;uint data=uint(resources.words[h+4u]);\n"
                "if(width==0u||width>4u||m.z>65536u||data!=h+12u||uint(resources.words[h+5u])!=h+8u)return false;\n"
                "return data<=n&&m.z<=(n-data)/width&&uint(resources.words[h+2u])<=m.z;}\n";
            auto main=std::find_if(lines.begin(),lines.end(),[](auto const& line){return line.compare(0,11,"void main()")==0;});
            lines.insert(main,helpers);
        }
        std::set<int> curvesUsed;
        for(auto const& node:code)if(node.op=="NATIVE_CURVE")curvesUsed.insert(node.component);
        for(int slot:curvesUsed) {
            auto const& curve=mCurves.at(size_t(slot));auto suffix=number(slot);
            std::string type=curve.channels==1?"float":"vec"+number(int(curve.channels));
            std::string values;
            for(uint32_t word:curve.values){if(!values.empty())values+=",";values+=std::to_string(word)+"u";}
            std::string helper="const uint nativeLut"+suffix+"["+number(int(curve.values.size()))+"]=uint[]("+values+");\n";
            helper+=type+" sampleNativeLut"+suffix+"(float time){\n";
            // Pinned NiagaraDataInterfaceCurveTemplate.ush10-56,shared with
            // the retained imported GPU path. Do not resample rich curves,
            // normalize the table values,or change the interpolation order.
            helper+="float p=clamp((time-"+floatBits(curve.minimum)+")*"+floatBits(curve.inverse)
                    +",0.0,1.0)*"+number(int(curve.intervals))+".0;\n";
            // Undefined source numerics may not become an OOB LUT address.
            // Same sticky programme quarantine as all other native operators.
            helper+="if(isnan(p)||isinf(p)){atomicOr(health.faultMask,8u);return "+type+"(0.0);}\n";
            helper+="uint a=uint(floor(p)),b=min(a+1u,"+number(int(curve.intervals))+"u);float f=fract(p);\nreturn ";
            if(curve.channels>1)helper+=type+"(";
            for(unsigned lane=0;lane<curve.channels;++lane) {
                if(lane)helper+=",";
                auto read=[&](char index){return "uintBitsToFloat(nativeLut"+suffix+"["+std::string(1,index)+"*"
                    +number(int(curve.channels))+"u+"+number(int(lane))+"u])";};
                auto a=read('a'),b=read('b');helper+="("+a+"+f*("+b+"-"+a+"))";
            }
            helper+=(curve.channels>1?");\n}\n":";\n}\n");
            auto main=std::find_if(lines.begin(),lines.end(),[](auto const& line){return line.compare(0,11,"void main()")==0;});
            lines.insert(main,helper);
        }
        bool stochastic=false,noise=false;
        for(auto const& n:code){stochastic|=randomOp(n.op)||n.op=="Numeric::Hash Integer"||n.op=="Numeric::Hash Float";noise|=n.op=="Numeric::Noise";}
        if(stochastic){lines.insert(lines.begin()+1,STAGE_STOCHASTIC_GLSL);lines.push_back("uint seededRandomCounter=0u;");}
        if(noise)lines.insert(lines.begin()+1,STAGE_VM_NOISE_GLSL);
        for(size_t index=0;index<code.size();++index) {
            auto const& n=code[index];auto const& op=n.op;auto const& kind=n.shape.kind;
            need(kind!="position"||mHasPositionFrame,"AUTHORED_POSITION_FRAME_REQUIRED");
            int width=n.shape.width;std::string type=n.shape.glsl(),expression;
            int count=op=="PACK"?width:operationArity(op);
            need(count>=0,"AUTHORED_PROGRAM_OPERATION_UNAVAILABLE:"+op);
            need(n.args.size()==size_t(count),"GPU_OPERAND_ARITY_INVALID:"+op);
            auto input=[&](int argument)->Instruction const& {return code[n.args.at(size_t(argument))];};
            auto arg=[&](int argument,int expected=0,bool truncate=false) {
                auto const& s=input(argument).shape;
                need(!expected||s.width==1||s.width==expected||(truncate&&s.width>expected),"GPU_OPERAND_WIDTH_MISMATCH");
                return "r"+number(n.args[size_t(argument)]);
            };
            auto sameKind=[&]{for(int a:n.args)if(code[a].shape.kind!=kind)return false;return true;};
            auto scalar=[&](std::string const& expected){if(kind!=expected||width!=1)return false;
                for(int a:n.args)if(code[a].shape!=Shape{expected,1})return false;return true;};
            auto join=[](std::vector<std::string>const& values,std::string const& delimiter) {
                std::string out;for(auto const& s:values){if(!out.empty())out+=delimiter;out+=s;}return out;};
            if(op=="NATIVE_CURVE") {
                need(n.component>=0&&size_t(n.component)<mCurves.size(),"AUTHORED_CURVE_RECEIVER_UNBOUND");
                expression="sampleNativeLut"+number(n.component)+"("+arg(0)+")";
            } else if(op=="Resource::OperationValid") {
                need(n.shape==Shape{"bool",1}&&input(0).op=="Resource::ArrayPop","RESOURCE_OPERATION_STATUS_TYPE");
                expression="resourceValid"+number(n.args[0]);
            } else if(op.compare(0,10,"Resource::")==0) {
                using D=ResourceDeclaration;
                need(n.component>=0&&size_t(n.component)<mResourceDeclarations.size(),"AUTHORED_RESOURCE_BINDING_MISSING");
                auto const& d=mResourceDeclarations[n.component];std::string suffix=number(int(index));
                std::string h="resourceHeader"+suffix,base="resourceBase"+suffix;
                lines.push_back("uint "+h+";if(!resourceHeader("+number(n.component)+"u,"+std::to_string(d.tag())+"u,"+h+")){atomicOr(health.faultMask,8u);return;}");
                lines.push_back("uint "+base+"=uint(resources.words["+h+"+4u]);");
                auto counter=d.type==D::Type::COUNTER;
                need(counter==(op.compare(0,17,"Resource::Counter")==0),"RESOURCE_OPERATION_KIND_MISMATCH");
                auto checkArg=[&](int at,Shape s){need(input(at).shape==s,"RESOURCE_OPERATION_ARGUMENT_TYPE");};
                auto set=[&](std::string const& address,std::string const& value) {
                    for(unsigned i=0;i<d.width;++i) {
                        auto v=value+(d.width==1?"":"["+number(int(i))+"]");
                        std::string word=d.kind==D::Kind::INT?v:d.kind==D::Kind::BOOL?"("+v+"?1:0)":"floatBitsToInt("+v+")";
                        lines.push_back("resources.words["+address+"+"+number(int(i))+"u]="+word+";");
                    }
                };
                Shape valueShape{d.kind==D::Kind::INT?"int":d.kind==D::Kind::BOOL?"bool":d.kind==D::Kind::POSITION?"position":"float",int(d.width)};
                auto load=[&](std::string const& address) {
                    std::vector<std::string> values;
                    for(unsigned i=0;i<d.width;++i) {
                        auto word="resources.words["+address+"+"+number(int(i))+"u]";
                        values.push_back(d.kind==D::Kind::INT?word:d.kind==D::Kind::BOOL?"("+word+"!=0)":"intBitsToFloat("+word+")");
                    }
                    return d.width==1?values[0]:valueShape.glsl()+"("+join(values,",")+")";
                };
                if(counter) {
                    auto address="resources.words["+base+"]";
                    if(op=="Resource::CounterGet") {need(n.shape==Shape{"int",1},"RESOURCE_COUNTER_RESULT_TYPE");expression="atomicAdd("+address+",0)";}
                    else {
                        checkArg(0,{"bool",1});bool exchange=op=="Resource::CounterExchange";
                        need(n.shape==Shape{"int",exchange?1:2},"RESOURCE_COUNTER_RESULT_TYPE");
                        std::string amount=op=="Resource::CounterIncrement"?"1":op=="Resource::CounterDecrement"?"-1":arg(1);
                        if(count==2)checkArg(1,{"int",1});
                        auto old="resourcePrevious"+suffix;
                        lines.push_back("int "+old+"="+arg(0)+"?"+(exchange?"atomicExchange":"atomicAdd")+"("+address+","+amount+"):atomicAdd("+address+",0);");
                        expression=exchange?old:"ivec2("+old+","+arg(0)+"?int(uint("+old+")+uint("+amount+")):"+old+")";
                    }
                } else {
                    auto length="resourceLength"+suffix,valid="resourceValid"+suffix,location="resourceLocation"+suffix;
                    lines.push_back("int "+length+"=atomicAdd(resources.words["+h+"+1u],0);");
                    // Length can be transiently negative/over capacity during
                    // source atomics. Never reinterpret it as a memory address.
                    auto inRange=[&](std::string const& i){return "("+i+">=0&&"+i+"<"+length+"&&uint("+i+")<uint(resources.words["+h+"+2u]))";};
                    if(op=="Resource::ArrayLength"||op=="Resource::ArrayLastIndex") {
                        need(n.shape==Shape{"int",1},"RESOURCE_ARRAY_INDEX_RESULT_TYPE");expression=op=="Resource::ArrayLength"?length:"int(uint("+length+")-1u)";
                    } else if(op=="Resource::ArrayIsValidIndex") {
                        checkArg(0,{"int",1});need(n.shape==Shape{"bool",1},"RESOURCE_ARRAY_INDEX_RESULT_TYPE");
                        expression="("+arg(0)+">=0&&"+arg(0)+"<"+length+")";
                    } else if(op=="Resource::ArrayGet") {
                        checkArg(0,{"int",1});need(n.shape==valueShape,"RESOURCE_ARRAY_VALUE_TYPE");
                        lines.push_back("if("+length+">int(resources.words["+h+"+2u])){atomicOr(health.faultMask,8u);return;}");
                        lines.push_back("uint "+location+"="+length+">0?"+base+"+uint(clamp("+arg(0)+",0,"+length+"-1))*"+number(d.width)+"u:"+h+"+8u;");expression=load(location);
                    } else if(op=="Resource::ArraySet") {
                        checkArg(0,{"bool",1});checkArg(1,{"int",1});checkArg(2,valueShape);
                        need(n.shape==Shape{"bool",1},"RESOURCE_ARRAY_WRITE_RESULT_TYPE");
                        lines.push_back("bool "+valid+"=!"+arg(0)+"&&"+inRange(arg(1))+";if("+valid+"){");
                        set(base+"+uint("+arg(1)+")*"+number(d.width)+"u",arg(2));lines.push_back("}");expression=valid;
                    } else if(op=="Resource::ArrayAdd") {
                        checkArg(0,{"bool",1});checkArg(1,valueShape);need(n.shape==Shape{"bool",1},"RESOURCE_ARRAY_WRITE_RESULT_TYPE");
                        lines.push_back("bool "+valid+"=false;if(!"+arg(0)+"){int "+location+"=atomicAdd(resources.words["+h+"+1u],1);");
                        lines.push_back(valid+"="+location+">=0&&uint("+location+")<uint(resources.words["+h+"+2u]);if("+valid+"){");
                        set(base+"+uint("+location+")*"+number(d.width)+"u",arg(1));
                        lines.push_back("}else{atomicAdd(resources.words["+h+"+1u],-1);}}");expression=valid;
                    } else if(op=="Resource::ArrayPop") {
                        checkArg(0,{"bool",1});need(n.shape==valueShape,"RESOURCE_ARRAY_VALUE_TYPE");
                        need(d.semantics==D::Semantics::NATIVE,"RESOURCE_UE51_GPU_POP_UNDEFINED_SLOT_UNAVAILABLE");
                        lines.push_back("bool "+valid+"=false;uint "+location+"="+h+"+8u;if(!"+arg(0)+"){int old=atomicAdd(resources.words["+h+"+1u],-1);");
                        lines.push_back(valid+"=old>0&&uint(old)<=uint(resources.words["+h+"+2u]);if("+valid+"){ "+location+"="+base+"+uint(old-1)*"+number(d.width)+"u;}else{atomicAdd(resources.words["+h+"+1u],1);}}");expression=load(location);
                    } else {
                        need(op=="Resource::ArrayAtomicAdd"||op=="Resource::ArrayAtomicMin"||op=="Resource::ArrayAtomicMax","RESOURCE_OPERATION_UNAVAILABLE");
                        need(valueShape==Shape{"int",1}&&n.shape==Shape{"int",2},"RESOURCE_ARRAY_ATOMIC_INT_ONLY");
                        checkArg(0,{"bool",1});checkArg(1,{"int",1});checkArg(2,{"int",1});
                        auto old="resourcePrevious"+suffix,current="resourceCurrent"+suffix;
                        auto fn=op=="Resource::ArrayAtomicAdd"?"atomicAdd":op=="Resource::ArrayAtomicMin"?"atomicMin":"atomicMax";
                        lines.push_back("int "+old+"=0,"+current+"=0;if(!"+arg(0)+"&&"+inRange(arg(1))+"){ "+old+"="+fn+"(resources.words["+base+"+uint("+arg(1)+")],"+arg(2)+");");
                        auto after=d.semantics!=D::Semantics::NATIVE||op=="Resource::ArrayAtomicAdd"?
                            "int(uint("+old+")+uint("+arg(2)+"))":std::string(op=="Resource::ArrayAtomicMin"?"min":"max")+"("+old+","+arg(2)+")";
                        lines.push_back(current+"="+after+";}");expression="ivec2("+old+","+current+")";
                    }
                }
            } else if(op=="CONST") {
                std::vector<std::string> values;
                for(uint32_t bits:n.literal) {
                    if(kind=="bool")values.push_back(bits?"true":"false");
                    else if(kind=="int"){int32_t v;std::memcpy(&v,&bits,4);values.push_back(std::to_string(v));}
                    else values.push_back(floatBits(bits));
                }
                expression=width==1?values[0]:type+"("+join(values,",")+")";
            } else if(op=="Util::ExecIndex"||op=="Util::SpawnInterpolation") {
                need(mFixedExecutionProfile,"GPU_EXECUTION_PROFILE_REQUIRED");
                need(n.shape==Shape{op=="Util::ExecIndex"?"int":"float",1},"GPU_EXECUTION_QUERY_RESULT_SHAPE");
                // v1 population is seeded as one group and has no interpolated
                // births. No particleID/UEspawn-group identity is invented.
                expression=op=="Util::ExecIndex"?"int(particle)":"1.0";
            } else if(op=="Numeric::Hash Integer"||op=="Numeric::Hash Float") {
                need(input(1).shape==Shape{"int",1}&&n.shape==Shape{op=="Numeric::Hash Integer"?"int":"float",1},"GPU_SOURCE_HASH_RESULT_SHAPE");
                bool chained=op=="Numeric::Hash Float"&&n.generated&&input(0).shape==Shape{"float",1};
                need(chained||input(0).shape==Shape{"int",1},"GPU_SOURCE_HASH_SCALAR_INT_INPUTS");
                expression=std::string(op=="Numeric::Hash Integer"?"sourceHash(":"sourceHashFloat(")+arg(0)+","+arg(1)+")";
            } else if(randomOp(op)) {
                need(mFixedExecutionProfile,"GPU_RANDOM_EXECUTION_PROFILE_REQUIRED");
                bool seeded=op.compare(0,19,"Numeric::SeededRand")==0;
                bool explicitInt=op=="Numeric::Rand Integer"||op=="Numeric::SeededRand Integer";
                bool explicitFloat=op=="Numeric::Rand Float"||op=="Numeric::SeededRand Float";
                need((kind=="float"||(kind=="int"&&width==1))&&input(0).shape==n.shape,"GPU_RANDOM_NUMERIC_RANGE_SHAPE");
                need((!explicitInt||kind=="int")&&(!explicitFloat||kind=="float"),"GPU_RANDOM_SOURCE_KIND_POLICY");
                if(seeded)for(int seed=1;seed<4;++seed)need(input(seed).shape==Shape{"int",1},"GPU_RANDOM_SEED_SCALAR_INT_REQUIRED");
                auto draw=[&](int lane) {
                    auto name="rng"+number(int(index))+"x"+number(lane);
                    if(seeded) {
                        lines.push_back("++seededRandomCounter;");
                        std::string seeds="uint("+arg(1)+"),uint("+arg(2)+"),uint("+arg(3)+"),seededRandomCounter";
                        lines.push_back(std::string(width==4?"vec4 ":"vec3 ")+name+"="+(width==4?"sourceSeed4(":"sourceSeed3(")+seeds+");");
                    } else {
                        lines.push_back("--randomCounter;");
                        lines.push_back("vec4 "+name+"=sourceRand4(particle+inputData.dispatch.z,inputData.dispatch.y,randomCounter);");
                    }
                    return name;
                };
                if(kind=="int") {
                    auto value="rngInt"+number(int(index));auto random=draw(0);
                    auto maximum=explicitInt?"float("+arg(0)+")":"float(int(uint("+arg(0)+")+1u))";
                    lines.push_back("float "+value+"="+random+".x*"+maximum+";");
                    lines.push_back("if(isnan("+value+")||isinf("+value+")||"+value+"<-2147483648.0||"+value+">=2147483648.0){atomicOr(health.faultMask,2u);return;}");
                    expression="int("+value+")";
                } else if(explicitFloat&&!seeded&&width>1) {
                    // Source explicit unseeded floatN consumes N calls,not
                    // one vecN draw. Sequence them in statements,never rely
                    // on function-argument evaluation order.
                    std::vector<std::string> values;
                    for(int lane=0;lane<width;++lane)values.push_back(draw(lane)+".x*"+arg(0)+"["+number(lane)+"]");
                    expression=type+"("+join(values,",")+")";
                } else {
                    auto random=draw(0);std::string swizzle=width==1?".x":width==2?".xy":width==3?".xyz":"";
                    expression="("+random+swizzle+"*"+arg(0)+")";
                }
            } else if(op=="Numeric::Noise") {
                auto const& in=input(0).shape;
                need(mVmNoiseProfile&&n.shape==Shape{"float",1}&&((in.kind=="float"&&in.width<=3)||in==Shape{"position",3}),"GPU_VM_NOISE_SOURCE_PROFILE_SHAPE");
                if(in.width<3)expression="0.0"; // Exact UE5.1 VM1D/2D TODO,not invented Perlin.
                else {
                    for(int lane=0;lane<3;++lane) {
                        auto value=arg(0)+"["+number(lane)+"]";
                        lines.push_back("if(isnan("+value+")||isinf("+value+")||"+value+"<-2147483648.0||"+value+">=2147483648.0){atomicOr(health.faultMask,2u);return;}");
                    }
                    expression="sourceVmNoise("+arg(0)+")";
                }
            } else if(op=="Position::FromSimulationVector") {
                // Legacy source map assignment only:same simulation float3,
                // NOT an absolute-world position or unit/axis conversion.
                need(mHasPositionFrame&&n.shape==Shape{"position",3}&&input(0).shape==Shape{"float",3},
                    "GPU_SIMULATION_VECTOR_POSITION_ASSIGNMENT_SHAPE");
                expression=arg(0);
            } else if(op=="Position::ToSimulationVector") {
                // Deliberate simulation-coordinate assignment,not an implicit
                // Position alias or another world-origin/axis conversion.
                need(mHasPositionFrame&&n.shape==Shape{"float",3}&&input(0).shape==Shape{"position",3},
                    "GPU_POSITION_SIMULATION_VECTOR_ASSIGNMENT_SHAPE");
                expression=arg(0);
            } else if(op=="BITCAST_FLOAT_TO_INT"||op=="BITCAST_INT_TO_FLOAT") {
                // Typed SSA preserves payload bits; this is NOT a numerical
                // CAST. Nonfinite float results retain the normal quarantine
                // policy below, rather than escaping as particle attributes.
                bool toInt=op=="BITCAST_FLOAT_TO_INT";
                need(n.shape==Shape{toInt?"int":"float",width}&&
                    input(0).shape==Shape{toInt?"float":"int",width},"GPU_BITCAST_TYPED_SHAPE_REQUIRED");
                expression=std::string(toInt?"floatBitsToInt(":"intBitsToFloat(")+arg(0)+")";
            } else if(op=="FLOAT_TO_UINT_BITS") {
                need(n.shape==Shape{"int",width}&&input(0).shape==Shape{"float",width},"GPU_FLOAT_UINT_TYPED_SHAPE_REQUIRED");
                for(int lane=0;lane<width;++lane) {
                    auto v=width==1?arg(0):arg(0)+"["+number(lane)+"]";
                    lines.push_back("if(isnan("+v+")||isinf("+v+")||"+v+"<0.0||"+v+">=4294967296.0){atomicOr(health.faultMask,2u);return;}");
                }
                expression=type+"("+(width==1?std::string("uint"):"uvec"+number(width))+"("+arg(0)+"))";
            } else if(op=="UINT_BITS_TO_FLOAT") {
                need(n.shape==Shape{"float",width}&&input(0).shape==Shape{"int",width},"GPU_UINT_FLOAT_TYPED_SHAPE_REQUIRED");
                // HLSL uint->float uses unsigned numerical conversion. A
                // signed float cast plus2^32 introduces double-rounding.
                expression=type+"("+(width==1?std::string("uint"):"uvec"+number(width))+"("+arg(0)+"))";
            } else if(op=="UINT_BITS_RSHIFT") {
                need(n.shape==Shape{"int",1}&&input(0).shape==n.shape&&input(1).shape==n.shape,
                    "GPU_UINT_SHIFT_SCALAR_WORD_REQUIRED");
                lines.push_back("if("+arg(1)+"<0||"+arg(1)+">=32){atomicOr(health.faultMask,2u);return;}");
                expression="int(uint("+arg(0)+")>>uint("+arg(1)+"))";
            } else if(op=="CAST") {
                auto const& from=input(0).shape;
                need(from.width==width&&(kind=="float"||kind=="int"||kind=="bool")&&
                    (from.kind=="float"||from.kind=="int"||from.kind=="bool"),"GPU_CAST_NUMERIC_SHAPE_REQUIRED");
                // UE GenerateAssignment is a typed HLSL assignment. Float to
                // Int32 outside the finite conversion domain is not portable;
                // quarantine rather than publishing an invented/clamped value.
                if(kind=="int"&&from.kind=="float")for(int lane=0;lane<width;++lane) {
                    auto v=width==1?arg(0):arg(0)+"["+number(lane)+"]";
                    lines.push_back("if(isnan("+v+")||isinf("+v+")||"+v+"<-2147483648.0||"+v+">=2147483648.0){atomicOr(health.faultMask,2u);return;}");
                }
                expression=type+"("+arg(0)+")";
            } else if(op=="Numeric::Abs"||op=="Numeric::Negate"||op=="Numeric::OneMinus") {
                need((kind=="float"||kind=="int")&&sameKind()&&input(0).shape==n.shape,
                    "GPU_SOURCE_UNARY_NUMERIC_SHAPE_REQUIRED");
                auto value=arg(0);
                // Dynamic GPU HLSL emits SAbs/OpSNegate without
                // NoSignedWrap. Preserve those operations,including INT_MIN
                // wrap,rather than quarantining a source-supported bit pattern.
                // Cold StaticType C++ overflow checks are a separate contract.
                if(op=="Numeric::Abs")expression="abs("+value+")";
                else if(op=="Numeric::Negate")expression="(-("+value+"))";
                else expression=kind=="int"?"int(1u-uint("+value+"))":"("+type+"(1.0)-"+value+")";
            } else if(floatIntrinsics().count(op)) {
                auto const& intrinsic=floatIntrinsics().at(op);
                bool numericSource=op=="Numeric::Exp"||op=="Numeric::Exp2"||op=="Numeric::Log"||op=="Numeric::Log2"||
                    op=="Numeric::Pow"||op=="Numeric::Sqrt"||op=="Numeric::RSqrt"||op=="Numeric::Rcp"||op=="Numeric::RcpFast"||
                    op=="Numeric::Ceil"||op=="Numeric::Floor"||op=="Numeric::Round"||op=="Numeric::Trunc"||op=="Numeric::Frac";
                // UE5.1.1 NiagaraModule.cpp854-861/1241-1297:generic
                // numeric output selects largest;scalar Int32 precedes float.
                // HLSL transcendentals/Reciprocal compute float,then convert
                // to the resolved output pin. No integer-vector source type.
                int numericWidth=1;bool hasFloat=false,hasPosition=false;
                for(int a:n.args)hasPosition|=code[a].shape.kind=="position";
                if(hasPosition) {
                    bool rounding=op=="Numeric::Ceil"||op=="Numeric::Floor"||op=="Numeric::Round"||op=="Numeric::Trunc"||op=="Numeric::Frac";
                    need(rounding&&mHasPositionFrame&&count==1&&n.shape==Shape{"position",3}&&input(0).shape==n.shape,
                        "GPU_POSITION_INTRINSIC_TYPE_REQUIRED");
                } else if(numericSource) {
                    for(int a:n.args) {
                        auto const& shape=code[a].shape;
                        need(shape.kind=="float"||(shape.kind=="int"&&shape.width==1),"GPU_SOURCE_NUMERIC_INPUT_TYPE");
                        numericWidth=std::max(numericWidth,shape.width);hasFloat|=shape.kind=="float";
                    }
                    need(n.shape==Shape{hasFloat?"float":"int",numericWidth},"GPU_SOURCE_LARGEST_NUMERIC_OUTPUT_REQUIRED");
                } else need(kind=="float"&&sameKind()&&(!intrinsic.scalarOutput||width==1),"GPU_FLOAT_SOURCE_INTRINSIC_TYPE_REQUIRED");
                auto substitute=[](std::string& text,std::string const& key,std::string const& value) {
                    size_t start=0;
                    while((start=text.find(key,start))!=std::string::npos){text.replace(start,key.size(),value);start+=value.size();}
                };
                expression=intrinsic.expression;
                auto computeType=numericSource?Shape{"float",width}.glsl():type;
                for(int i=0;i<count;++i) {
                    need(!(intrinsic.scalarInputs&(1u<<i))||input(i).shape.width==1,"GPU_SOURCE_SCALAR_PIN_REQUIRED");
                    substitute(expression,"{"+number(i)+"}",computeType+"("+arg(i,width)+")");
                }
                substitute(expression,"{pi}","3.14159265358979323846");
                substitute(expression,"{tau}","6.28318530717958647692");
                substitute(expression,"{zero}",computeType+"(0.0)");
                substitute(expression,"{one}",computeType+"(1.0)");
                if(numericSource&&kind=="int") {
                    auto temporary="sourceFloat"+number(index);
                    lines.push_back("float "+temporary+"="+expression+";");
                    // Outside finite Int32 conversion range source HLSL is
                    // target dependent. Fail closed instead of publishing an
                    // invented/clamped integer. No CPU readback/new runtime.
                    lines.push_back("if(isnan("+temporary+")||isinf("+temporary+")||"+temporary+"<-2147483648.0||"+
                        temporary+">=2147483648.0){atomicOr(health.faultMask,2u);return;}");
                    expression="int("+temporary+")";
                }
            } else if(op.compare(0,8,"Matrix::")==0) {
                // GLSL mat4 columns CARRY source rows. Thus read/store/Row
                // need no transpose;source mul(A,B) becomes Bcarrier*Acarrier.
                // UE5.1.1 MatrixVectorMultiply(M,V) is mul(V,M),NOT mul(M,V).
                need(input(0).shape==Shape{"matrix",4},"GPU_MATRIX_INPUT_TYPE_REQUIRED");
                if(op=="Matrix::Transpose") {
                    need(n.shape==Shape{"matrix",4},"GPU_MATRIX_OUTPUT_TYPE_REQUIRED");expression="transpose("+arg(0)+")";
                } else if(op=="Matrix::MatrixMultiply") {
                    need(n.shape==Shape{"matrix",4}&&input(1).shape==Shape{"matrix",4},"GPU_MATRIX_PRODUCT_TYPE_REQUIRED");
                    expression="("+arg(1)+"*"+arg(0)+")";
                } else if(op.compare(0,11,"Matrix::Row")==0) {
                    need(n.shape==Shape{"float",4},"GPU_MATRIX_ROW_TYPE_REQUIRED");
                    expression=arg(0)+"["+std::string(1,op.back())+"]";
                } else {
                    int vectorWidth=op=="Matrix::MatrixVectorMultiply"?4:3;
                    // UE5.1.1 NiagaraEditorCommon.cpp1721-1726 declares
                    // TransformPosition with nominal Position input/output.
                    // Keep the old float3 authored profile too,but never cast
                    // between Position and Vector implicitly. Vectors use w0.
                    bool nominalPoint=op=="Matrix::TransformPosition"&&n.shape==Shape{"position",3};
                    need((n.shape==Shape{"float",vectorWidth}||nominalPoint)&&input(1).shape==n.shape,
                        "GPU_MATRIX_VECTOR_TYPE_REQUIRED");
                    auto vector=arg(1);
                    if(vectorWidth==3)vector="vec4("+vector+(op=="Matrix::TransformPosition"?",1.0)":",0.0)");
                    expression="("+arg(0)+"*"+vector+")"+(vectorWidth==3?".xyz":"");
                }
            } else if(op=="Numeric::Madd"||op=="Numeric::Lerp") {
                int positions=0,largest=1;bool hasFloat=false;
                for(int a:n.args) {
                    auto const& s=code[a].shape;positions+=s.kind=="position";largest=std::max(largest,s.width);hasFloat|=s.kind=="float";
                    need(s.kind=="float"||s.kind=="int"||s.kind=="position","GPU_INTERPOLATION_NUMERIC_TYPE_REQUIRED");
                }
                if(positions) {
                    bool valid=op=="Numeric::Madd"?
                        positions==1&&input(2).shape==Shape{"position",3}:
                        positions==2&&input(0).shape==Shape{"position",3}&&input(1).shape==Shape{"position",3};
                    need(mHasPositionFrame&&valid&&n.shape==Shape{"position",3},"GPU_INTERPOLATION_POSITION_INPUT_REQUIRED");
                } else need(n.shape==Shape{hasFloat?"float":"int",largest},"GPU_SOURCE_LARGEST_INTERPOLATION_OUTPUT_REQUIRED");
                // lerp is a floating HLSL intrinsic even with integer pins;
                // a resolved integer output converts only AFTER evaluation.
                auto common=op=="Numeric::Lerp"?Shape{"float",width}.glsl():type;
                auto a=common+"("+arg(0,width,positions>0)+")",b=common+"("+arg(1,width,positions>0)+")",c=common+"("+arg(2,width,positions>0)+")";
                if(op=="Numeric::Lerp") {
                    expression="mix("+a+","+b+","+c+")";
                    if(kind=="int") {
                        auto value="lerpValue"+number(int(index));
                        lines.push_back(common+" "+value+"="+expression+";");
                        for(int lane=0;lane<width;++lane) {
                            auto v=width==1?value:value+"["+number(lane)+"]";
                            lines.push_back("if(isnan("+v+")||isinf("+v+")||"+v+"<-2147483648.0||"+v+">=2147483648.0){atomicOr(health.faultMask,2u);return;}");
                        }
                        expression=type+"("+value+")";
                    }
                }
                else if(kind=="int") {
                    auto u=width==1?std::string("uint"):"uvec"+number(width);
                    expression=type+"("+u+"("+a+")*"+u+"("+b+")+"+u+"("+c+"))";
                } else {
                    auto const& as=input(0).shape;auto const& bs=input(1).shape;
                    auto productWidth=as.width==1||bs.width==1?std::max(as.width,bs.width):std::min(as.width,bs.width);
                    auto productShape=Shape{as.kind=="int"&&bs.kind=="int"?"int":"float",productWidth};
                    auto productType=productShape.glsl();
                    auto pa=productType+"("+arg(0,productShape.width,positions>0)+")",pb=productType+"("+arg(1,productShape.width,positions>0)+")";
                    std::string product;
                    if(productShape.kind=="int") {
                        auto u=productShape.width==1?std::string("uint"):"uvec"+number(productShape.width);
                        product=productType+"("+u+"("+pa+")*"+u+"("+pb+"))";
                    } else product="("+pa+"*"+pb+")";
                    expression="("+type+"("+product+")+"+c+")";
                }
            } else if(op.compare(0,12,"Numeric::Cmp")==0) {
                auto const& a=input(0).shape;auto const& b=input(1).shape;
                bool positions=a.kind=="position"||b.kind=="position";
                need(n.shape==Shape{"bool",1}&&(positions?
                    (mHasPositionFrame&&a==Shape{"position",3}&&b==a):
                    ((a.kind=="float"||a.kind=="int")&&(b.kind=="float"||b.kind=="int"))),
                    "GPU_SOURCE_COMPARISON_NUMERIC_TYPE_REQUIRED");
                int commonWidth=std::max(a.width,b.width);
                need((a.width==1||a.width==commonWidth)&&(b.width==1||b.width==commonWidth),"GPU_SOURCE_COMPARISON_WIDTH");
                auto common=Shape{positions||a.kind=="float"||b.kind=="float"?"float":"int",commonWidth}.glsl();
                auto left=common+"("+arg(0)+")",right=common+"("+arg(1)+")";
                if(commonWidth==1) {
                    auto token=op=="Numeric::CmpLT"?"<":op=="Numeric::CmpLE"?"<=":op=="Numeric::CmpGT"?">":
                        op=="Numeric::CmpGE"?">=":op=="Numeric::CmpEQ"?"==":"!=";
                    expression="("+left+token+right+")";
                } else {
                    auto fn=op=="Numeric::CmpLT"?"lessThan":op=="Numeric::CmpLE"?"lessThanEqual":
                        op=="Numeric::CmpGT"?"greaterThan":op=="Numeric::CmpGE"?"greaterThanEqual":
                        op=="Numeric::CmpEQ"?"equal":"notEqual";
                    // NiagaraAll(A != B) requires EVERY lane to differ.
                    expression="all("+std::string(fn)+"("+left+","+right+"))";
                }
            } else if(op=="FIND_QUAT_BETWEEN") {
                need(n.shape==Shape{"float",4}&&input(0).shape==Shape{"float",3}&&input(1).shape==Shape{"float",3},
                    "GPU_FIND_QUAT_VECTOR_SIGNATURE_REQUIRED");
                // Exact shipped FindQuatBetween CustomHlsl,source-certified
                // by the cold frontend(hash07bcc75d...). Preserve BOTH zero
                // length identity and anti-parallel fallback branches.
                auto a=arg(0),b=arg(1),tag=number(int(index));
                auto norm="quatNorm"+tag,w="quatW"+tag,q="quatValue"+tag;
                lines.push_back("float "+norm+"=sqrt(dot("+a+","+a+")*dot("+b+","+b+"));");
                lines.push_back("float "+w+"="+norm+"+dot("+a+","+b+");");
                lines.push_back("vec4 "+q+"=abs("+a+".x)>abs("+a+".y)?vec4(-"+a+".z,0.0,"+a+".x,0.0):vec4(0.0,-"+a+".z,"+a+".y,0.0);");
                lines.push_back("if("+w+">=1e-6*"+norm+")"+q+"=vec4(cross("+a+","+b+"),"+w+");");
                lines.push_back("if("+norm+"<1e-6)"+q+"=vec4(0.0,0.0,0.0,1.0);else "+q+"=normalize("+q+");");
                expression=q;
            } else if(op=="Numeric::Dot"||op=="Numeric::Length"||op=="Numeric::Normalize"||
                    op=="Numeric::DistancePos"||op=="Vector3::Cross") {
                bool positionDistance=op=="Numeric::DistancePos"&&mHasPositionFrame&&
                    input(0).shape==Shape{"position",3}&&input(1).shape==Shape{"position",3};
                need(kind=="float"&&(sameKind()||positionDistance),"GPU_SOURCE_VECTOR_FLOAT_REQUIRED");
                auto const& a=input(0).shape;
                if(op=="Numeric::Normalize") {
                    need(n.shape==a,"GPU_SOURCE_NORMALIZE_SHAPE");expression="normalize("+arg(0)+")";
                } else if(op=="Vector3::Cross") {
                    need(n.shape==Shape{"float",3}&&a==n.shape&&input(1).shape==n.shape,"GPU_SOURCE_CROSS_VEC3_REQUIRED");
                    expression="cross("+arg(0)+","+arg(1)+")";
                } else {
                    need(width==1,"GPU_SOURCE_REDUCTION_SCALAR_RESULT_REQUIRED");
                    if(op=="Numeric::Length")expression="length("+arg(0)+")";
                    else if(op=="Numeric::DistancePos") {
                        need((a==Shape{"float",3}||positionDistance)&&input(1).shape==a,"GPU_SOURCE_DISTANCE_POSITION_VEC3_REQUIRED");
                        expression="length("+arg(0)+"-"+arg(1)+")";
                    } else {
                        auto const& b=input(1).shape;int commonWidth=std::max(a.width,b.width);
                        need((a.width==1||a.width==commonWidth)&&(b.width==1||b.width==commonWidth),"GPU_SOURCE_DOT_WIDTH");
                        auto common=Shape{"float",commonWidth}.glsl();
                        expression="dot("+common+"("+arg(0)+"),"+common+"("+arg(1)+"))";
                    }
                }
            } else if(op=="Numeric::Add"||op=="Numeric::Subtract"||op=="Numeric::Mul"||op=="Numeric::Div") {
                bool integer=kind=="int";int positions=0,largest=1;bool hasFloat=false;
                for(int a:n.args) {
                    auto const& s=code[a].shape;positions+=s.kind=="position";largest=std::max(largest,s.width);hasFloat|=s.kind=="float";
                    need(s.kind=="float"||s.kind=="int"||s.kind=="position","GPU_ARITHMETIC_TYPE_UNPROVEN");
                }
                if(positions) {
                    need(mHasPositionFrame&&count==2&&(op=="Numeric::Add"||op=="Numeric::Subtract")&&
                        (op!="Numeric::Add"||positions==1),"GPU_POSITION_ARITHMETIC_OPERATION_REQUIRED");
                    for(int a:n.args) {
                        auto const& s=code[a].shape;
                        need(s==Shape{"position",3}||((s.kind=="float"||s.kind=="int")&&(s.width==1||s.width==3||s.width==4)),"GPU_POSITION_ARITHMETIC_VECTOR_REQUIRED");
                    }
                    need(n.shape==Shape{op=="Numeric::Subtract"&&positions==2?"float":"position",3},"GPU_POSITION_ARITHMETIC_OUTPUT_REQUIRED");
                } else need(n.shape==Shape{hasFloat?"float":"int",largest},"GPU_SOURCE_LARGEST_NUMERIC_OUTPUT_REQUIRED");
                auto operation=op=="Numeric::Add"?"+":op=="Numeric::Subtract"?"-":op=="Numeric::Mul"?"*":"/";
                if(integer) {
                    if(op=="Numeric::Div") {
                        lines.push_back("if("+arg(1)+"==0||("+arg(0)+"==(-2147483647-1)&&"+arg(1)+"==-1)){atomicOr(health.faultMask,2u);return;}");
                        expression="("+arg(0)+"/"+arg(1)+")";
                    } else {
                        auto unsignedType=width==1?std::string("uint"):"uvec"+number(width);
                        expression=type+"("+unsignedType+"("+arg(0,width)+")"+operation+unsignedType+"("+arg(1,width)+"))";
                    }
                } else expression="("+type+"("+arg(0,width,positions>0)+")"+operation+type+"("+arg(1,width,positions>0)+"))";
            } else if(op.compare(0,9,"Integer::")==0) {
                need(scalar("int"),"GPU_BITWISE_SCALAR_INT32_REQUIRED");
                if(op=="Integer::BitNot")expression="(~"+arg(0)+")";
                else if(op=="Integer::BitLShift"||op=="Integer::BitRShift") {
                    lines.push_back("if("+arg(1)+"<0||"+arg(1)+">=32){atomicOr(health.faultMask,2u);return;}");
                    expression=op=="Integer::BitLShift"?"int(uint("+arg(0)+")<<uint("+arg(1)+"))":"("+arg(0)+">>"+arg(1)+")";
                } else {
                    auto operation=op=="Integer::BitAnd"?"&":op=="Integer::BitOr"?"|":"^";
                    expression="("+arg(0)+operation+arg(1)+")";
                }
            } else if(op.compare(0,9,"Boolean::")==0) {
                need(scalar("bool"),"GPU_LOGIC_SCALAR_BOOL_REQUIRED");
                if(op=="Boolean::LogicNot")expression="(!"+arg(0)+")";
                else {
                    auto operation=op=="Boolean::LogicAnd"?"&&":op=="Boolean::LogicOr"?"||":op=="Boolean::LogicEq"?"==":"!=";
                    expression="("+arg(0)+operation+arg(1)+")";
                }
            } else if(op=="Numeric::FMod"||op=="Numeric::FModFast") {
                // UE5.1 NiagaraEmitterInstanceShader.usf29-34: signed
                // remainder truncates toward zero, unlike GLSL mod/floor.
                auto const& a=input(0).shape;auto const& b=input(1).shape;
                need((a.kind=="float"||(a.kind=="int"&&a.width==1))&&
                    (b.kind=="float"||(b.kind=="int"&&b.width==1)),"GPU_MODULO_NUMERIC_INPUT_TYPE");
                int commonWidth=std::max(a.width,b.width);
                need(n.shape==Shape{a.kind=="float"||b.kind=="float"?"float":"int",commonWidth},
                    "GPU_SOURCE_LARGEST_NUMERIC_OUTPUT_REQUIRED");
                auto left=type+"("+arg(0,width)+")",right=type+"("+arg(1,width)+")";
                auto zero=width==1?"("+right+"==0)":"any(equal("+right+","+type+"(0)))";
                if(kind=="int")zero="("+zero+"||("+left+"==(-2147483647-1)&&"+right+"==-1))";
                lines.push_back("if("+zero+"){atomicOr(health.faultMask,2u);return;}");
                if(kind=="int")expression="int(uint("+left+")-uint("+right+")*uint("+left+"/"+right+"))";
                else expression="("+left+"-"+right+"*trunc("+left+"/"+right+"))";
            } else if(op=="Numeric::Min"||op=="Numeric::Max"||op=="Numeric::Clamp"||op=="Numeric::Sign") {
                int largest=1;bool hasFloat=false,hasPosition=false;
                for(int a:n.args)hasPosition|=code[a].shape.kind=="position";
                for(int a:n.args) {
                    auto const& s=code[a].shape;
                    need(hasPosition?(mHasPositionFrame&&s==Shape{"position",3}):(s.kind=="float"||s.kind=="int"),"GPU_RANGE_NUMERIC_TYPE_REQUIRED");
                    largest=std::max(largest,s.width);hasFloat|=s.kind=="float";
                }
                need(!hasPosition||op!="Numeric::Sign","GPU_POSITION_RANGE_OPERATION_REQUIRED");
                need(n.shape==Shape{hasPosition?"position":hasFloat?"float":"int",largest},"GPU_SOURCE_LARGEST_NUMERIC_OUTPUT_REQUIRED");
                std::vector<std::string> args;for(int i=0;i<count;++i)args.push_back(type+"("+arg(i,width)+")");
                if(op=="Numeric::Clamp") {
                    auto invalid=width==1?"("+args[1]+">"+args[2]+")":"any(greaterThan("+args[1]+","+args[2]+"))";
                    lines.push_back("if("+invalid+"){atomicOr(health.faultMask,4u);return;}");
                }
                auto fn=op=="Numeric::Min"?"min":op=="Numeric::Max"?"max":op=="Numeric::Clamp"?"clamp":"sign";
                expression=std::string(fn)+"("+join(args,",")+")";
            } else if(op=="Numeric::Step") {
                // UE5.1.1 NiagaraEditorCommon.cpp1030-1038:generic numeric
                // step(0,A),NoPosition;one input resolves its own output type.
                // Int32 sign is exact;there is no need to round-trip via float.
                need(n.shape==input(0).shape&&(kind=="float"||(kind=="int"&&width==1)),
                    "GPU_SOURCE_STEP_TYPE_REQUIRED");
                auto first=arg(0,width);
                expression=kind=="int"?"("+first+">=0?1:0)":"step("+type+"(0.0),"+type+"("+first+"))";
            } else if(op=="Numeric::Ceil"||op=="Numeric::Trunc"||op=="Numeric::Frac") {
                need(kind=="float"&&sameKind(),"GPU_FLOAT_INTRINSIC_TYPE_REQUIRED");
                auto first=type+"("+arg(0,width)+")";
                expression=std::string(op=="Numeric::Ceil"?"ceil":op=="Numeric::Trunc"?"trunc":"fract")+"("+first+")";
            } else if(op=="COMPONENT") {
                auto const& s=input(0).shape;
                need(n.component>=0&&n.component<s.width&&
                    (s.kind=="matrix"?n.shape==Shape{"float",4}:width==1&&kind==s.kind),"GPU_COMPONENT_SHAPE_INVALID");
                expression=arg(0)+(s.width>1?"["+number(n.component)+"]":"");
            } else if(op=="PACK") {
                std::vector<std::string> args;
                for(int i=0;i<count;++i){need(input(i).shape==(kind=="matrix"?Shape{"float",4}:Shape{kind,1}),"GPU_PACK_SHAPE_INVALID");args.push_back(arg(i));}
                expression=type+"("+join(args,",")+")";
            } else if(op.compare(0,4,"CMP_")==0) {
                need(kind=="bool"&&width==1&&input(0).shape.width==1&&input(1).shape.width==1,"GPU_COMPARISON_SHAPE_UNPROVEN");
                auto operation=op=="CMP_GT"?">":op=="CMP_LT"?"<":op=="CMP_LE"?"<=":op=="CMP_GE"?">=":op=="CMP_EQ"?"==":"!=";
                expression="("+arg(0)+operation+arg(1)+")";
            } else if(op=="SELECT") {
                need(input(0).shape==Shape{"bool",1}&&input(1).shape==n.shape&&input(2).shape==n.shape,"GPU_SELECT_SHAPE_UNPROVEN");
                expression="("+arg(0)+"?"+arg(1)+":"+arg(2)+")";
            } else if(op=="CURRENT_PARTICLE_FIELD"||op=="INITIAL_PARTICLE_FIELD") {
                auto data=op=="INITIAL_PARTICLE_FIELD"?std::string("initialData"):"currentData";
                if(kind=="matrix") {
                    std::vector<std::string> rows;
                    for(auto const& slot:mSlots.at(n.field))rows.push_back(data+"[base+"+number(mOffsets.at(slot))+"u]");
                    expression="mat4("+join(rows,",")+")";
                } else {
                    expression=data+"[base+"+number(mOffsets.at(n.field))+"u]";
                    expression+=width==1?".x":width==2?".xy":width==3?".xyz":"";
                    expression=kind=="int"?"floatBitsToInt("+expression+")":type+"("+expression+")";
                }
            } else if(op=="LINKED_PARTICLE_FIELD") {
                lines.push_back("if(inputData.particleLink.w!=1u||inputData.particleLink.y!="+
                    number(int(mResult.linkedParticleFields))+"u||inputData.particleLink.z!="+
                    number(int(mResult.linkedParticleCapacity))+"u||"+arg(0)+"<0||uint("+arg(0)+")>=inputData.particleLink.x"
                    "){atomicOr(health.faultMask,128u);return;}");
                expression="linkedParticles[uint("+arg(0)+")*"+number(int(mResult.linkedParticleFields))+"u+"+number(n.component)+"u]";
                expression+=width==1?".x":width==2?".xy":width==3?".xyz":"";
                expression=kind=="int"?"floatBitsToInt("+expression+")":type+"("+expression+")";
            } else if(op=="FRAME_INPUT") {
                unsigned rows=n.shape.kind=="matrix"?4:1;
                unsigned mask=((1u<<rows)-1u)<<unsigned(n.component);
                lines.push_back("if((inputData.dispatch.w&"+std::to_string(mask)+"u)!="+std::to_string(mask)+"u){atomicOr(health.faultMask,2u);return;}");
                std::string row="inputData.ownerRows["+std::to_string(n.component)+"]";
                if(rows==4) {
                    expression="mat4("+row;
                    for(int i=1;i<4;++i)expression+=",inputData.ownerRows["+std::to_string(n.component+i)+"]";
                    expression+=")";
                } else if(n.shape.kind=="int") {
                    expression="int((uint("+row+".y)<<16u)|uint("+row+".x))";
                } else if(n.shape.kind=="bool")expression="("+row+".x!=0.0)";
                else expression=row+std::string(".")+std::string("xyzw",size_t(n.shape.width));
            } else if(op=="OWNER_POSITION") {
                need(n.shape==Shape{"float",3},"GPU_OWNER_POSITION_SHAPE");expression="inputData.positionDelta.xyz";
            } else if(op=="CURRENT_STEP_DELTA") {
                need(n.shape==Shape{"float",1},"GPU_DELTA_SHAPE");expression="inputData.positionDelta.w";
            } else {
                need(kind=="float"&&sameKind(),"GPU_INTRINSIC_TYPE_UNPROVEN");auto first=arg(0,width);
                if(op=="POW")expression="pow(max("+type+"("+first+"),"+type+"(0.0)),"+type+"("+arg(1,width)+"))";
                else if(op=="RCP")expression="("+type+"(1.0)/"+first+")";
                else if(op=="NEGATE")expression="(-("+first+"))";
                else {
                    std::map<std::string,std::string> const functions{{"SQRT","sqrt"},{"RSQRT","inversesqrt"},{"SIN","sin"},{"COS","cos"},
                        {"NORMALIZE","normalize"},{"ACOS","acos"},{"ABS","abs"},{"FLOOR","floor"}};
                    need(functions.count(op),"AUTHORED_PROGRAM_OPERATION_UNAVAILABLE:"+op);expression=functions.at(op)+"("+first+")";
                }
            }
            lines.push_back(type+" r"+number(int(index))+"="+expression+";");
        }
        std::vector<std::string> checks;
        for(auto const& item:stage.outputs) {
            auto type=attribute(item.first);if(type.kind!="float"&&type.kind!="matrix"&&type.kind!="position")continue;
            auto value="r"+number(item.second);
            if(type.kind=="matrix") {
                for(int row=0;row<4;++row) {
                    auto v=value+"["+number(row)+"]";
                    checks.push_back("(any(isnan("+v+"))||any(isinf("+v+")))");
                }
                continue;
            }
            checks.push_back(type.width==1?"(isnan("+value+")||isinf("+value+"))":"(any(isnan("+value+"))||any(isinf("+value+")))");
        }
        if(!checks.empty()) {
            std::string condition;for(auto const& c:checks){if(!condition.empty())condition+="||";condition+=c;}
            lines.push_back("if("+condition+"){atomicOr(health.faultMask,1u);return;}");
        }
        if(group==0)lines.push_back("for(uint i=0u;i<"+number(int(mResult.fields.size()))+"u;i++)initialData[base+i]=currentData[base+i];");
        for(auto const& item:stage.outputs) {
            auto type=attribute(item.first);std::string value="r"+number(item.second);
            if(type.kind=="matrix") {
                for(int row=0;row<4;++row) {
                    auto const& slot=mSlots.at(item.first)[row];
                    auto address="base+"+number(mOffsets.at(slot))+"u]="+value+"["+number(row)+"];";
                    lines.push_back("outputData["+address);if(group==0)lines.push_back("initialData["+address);
                }
                continue;
            }
            if(type.kind=="bool")value=type.width==1?"("+value+"?1.0:0.0)":"vec"+number(type.width)+"("+value+")";
            else if(type.kind=="int")value="intBitsToFloat("+value+")";
            value="vec4("+value;for(int i=type.width;i<4;++i)value+=",0.0";value+=")";
            auto address="base+"+number(mOffsets.at(item.first))+"u]="+value+";";
            lines.push_back("outputData["+address);if(group==0)lines.push_back("initialData["+address);
        }
        lines.push_back("}");std::string result;for(auto const& line:lines)result+=line+'\n';return result;
    }
};
} // namespace solum::vfx
