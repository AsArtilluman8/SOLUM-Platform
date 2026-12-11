#pragma once
// Cold source/job capsule admission. Not a graph evaluator or a renderer.
// Source retention + derived/resource hash closure is only part of C04/R08.
// derived_recipe_sha256 hashes the canonical derived document without this
// capsule or *.revision counters; values/order/resource IDs/packet bytes remain
// included. History and executor revisions keep their separate stale guards.
#include <rapidjson/document.h>
#include <rapidjson/stringbuffer.h>
#include <rapidjson/writer.h>
#include <string>
#include <vector>
#include <unordered_set>
#include <unordered_map>
#include <cmath>
#include <algorithm>
#include "SolumVfxConstructionSemantic.h"

namespace solum::vfx::construction {
class SourceDocument {
    using Value=rapidjson::Value;
    static bool bounded(const Value& v,size_t depth,size_t& nodes) {
        if(depth>20||++nodes>8192)return false;
        if(v.IsString())return v.GetStringLength()<=4096&&std::string(v.GetString(),v.GetStringLength()).find('\0')==std::string::npos;
        if(v.IsNumber())return std::isfinite(v.GetDouble())&&std::abs(v.GetDouble())<=1e12;
        if(v.IsArray()) {
            if(v.Size()>4096)return false;
            for(const auto& x:v.GetArray())if(!bounded(x,depth+1,nodes))return false;
        } else if(v.IsObject()) {
            if(v.MemberCount()>64)return false;
            std::unordered_set<std::string> names;
            for(auto i=v.MemberBegin();i!=v.MemberEnd();++i) {
                if(!bounded(i->name,depth+1,nodes)||!names.insert(i->name.GetString()).second||!bounded(i->value,depth+1,nodes))return false;
            }
        }
        return true;
    }
    static bool fields(const Value& v,std::initializer_list<const char*> names) {
        if(!v.IsObject()||v.MemberCount()!=names.size())return false;
        for(auto key:names)if(!v.HasMember(key))return false;
        return true;
    }
    static bool hash(const Value& v) {
        if(!v.IsString()||v.GetStringLength()!=64)return false;
        for(unsigned char c:std::string(v.GetString()))if(!((c>='0'&&c<='9')||(c>='a'&&c<='f')))return false;
        return true;
    }
    static bool id(const Value& v) {
        if(!v.IsString()||v.GetStringLength()<1||v.GetStringLength()>256)return false;
        for(unsigned char c:std::string(v.GetString()))if(!((c>='a'&&c<='z')||(c>='A'&&c<='Z')||(c>='0'&&c<='9')||c=='.'||c=='_'||c=='-'))return false;
        return true;
    }
public:
    static constexpr size_t MAX_BYTES=128*1024;
    std::string canonical,derivedHash;
    std::vector<std::string> resourceIds,resourceHashes;
    // Offline and future native editor share the same cold lowerer. This is a
    // recipe proposal, not compiled geometry or a resource-execution receipt.
    static const char* lowerSemantic(const std::string& raw,std::string& output) {
        if(raw.empty()||raw.size()>MAX_BYTES||raw.find('\0')!=std::string::npos)return "SOURCE_BYTE_BUDGET_OR_NUL";
        rapidjson::Document doc;
        doc.Parse<rapidjson::kParseIterativeFlag|rapidjson::kParseValidateEncodingFlag|rapidjson::kParseFullPrecisionFlag>(raw.data(),raw.size());
        if(doc.HasParseError())return "SOURCE_JSON_INVALID";
        size_t nodes=0;if(!bounded(doc,0,nodes))return "SOURCE_TREE_BUDGET_DUPLICATE_OR_VALUE";
        SemanticProgram::Result lowered;
        if(auto error=SemanticProgram::lower(doc,lowered))return error;
        rapidjson::Document wrapper;wrapper.SetObject();auto& a=wrapper.GetAllocator();
        Value recipe,report;recipe.CopyFrom(lowered.recipe,a);report.CopyFrom(lowered.report,a);
        wrapper.AddMember("recipe",recipe,a);wrapper.AddMember("report",report,a);
        rapidjson::StringBuffer buffer;
        rapidjson::Writer<rapidjson::StringBuffer,rapidjson::UTF8<>,rapidjson::ASCII<>> writer(buffer);
        if(!wrapper.Accept(writer)||buffer.GetSize()>1024*1024)return "SOURCE_LOWERED_BYTE_BUDGET";
        output.assign(buffer.GetString(),buffer.GetSize());return nullptr;
    }
    static const char* editSemantic(const std::string& raw,std::string& output) {
        if(raw.empty()||raw.size()>MAX_BYTES||raw.find('\0')!=std::string::npos)return "SOURCE_BYTE_BUDGET_OR_NUL";
        rapidjson::Document request;
        request.Parse<rapidjson::kParseIterativeFlag|rapidjson::kParseValidateEncodingFlag|rapidjson::kParseFullPrecisionFlag>(raw.data(),raw.size());
        if(request.HasParseError())return "SOURCE_JSON_INVALID";
        size_t nodes=0;if(!bounded(request,0,nodes))return "SOURCE_TREE_BUDGET_DUPLICATE_OR_VALUE";
        if(!fields(request,{"schema","program","edit","expected_revision"})||!request["schema"].IsString()
                ||std::string(request["schema"].GetString())!="solum.vfx.construction-edit/v1"
                ||!request["expected_revision"].IsUint()||request["expected_revision"].GetUint()>100000)return "SEMANTIC_EDIT_ENVELOPE";
        rapidjson::Document candidate;
        if(auto reason=SemanticProgram::edit(request["program"],request["edit"],request["expected_revision"].GetUint(),candidate))return reason;
        // The returned source must itself fit the SAME future reopen boundary,
        // including provenance added by this edit, before a caller sees it.
        nodes=0;if(!bounded(candidate,0,nodes))return "SOURCE_EDITED_TREE_BUDGET";
        rapidjson::StringBuffer buffer;
        rapidjson::Writer<rapidjson::StringBuffer,rapidjson::UTF8<>,rapidjson::ASCII<>> writer(buffer);
        if(!candidate.Accept(writer)||buffer.GetSize()>MAX_BYTES)return "SOURCE_EDITED_BYTE_BUDGET";
        output.assign(buffer.GetString(),buffer.GetSize());return nullptr;
    }
    const char* prepare(const std::string& raw) {
        if(raw.empty()||raw.size()>MAX_BYTES||raw.find('\0')!=std::string::npos)return "SOURCE_BYTE_BUDGET_OR_NUL";
        rapidjson::Document doc;
        doc.Parse<rapidjson::kParseIterativeFlag|rapidjson::kParseValidateEncodingFlag|rapidjson::kParseFullPrecisionFlag>(raw.data(),raw.size());
        if(doc.HasParseError())return "SOURCE_JSON_INVALID";
        size_t nodes=0;if(!bounded(doc,0,nodes))return "SOURCE_TREE_BUDGET_DUPLICATE_OR_VALUE";
        if(!fields(doc,{"schema","revision","derived_recipe_sha256","semantic_program","resource_jobs","provenance"}))return "SOURCE_FIELDS";
        if(!doc["schema"].IsString()||std::string(doc["schema"].GetString())!="solum.vfx.authoring-source/v1")return "SOURCE_SCHEMA";
        if(!doc["revision"].IsUint()||doc["revision"].GetUint()>1000000000)return "SOURCE_REVISION";
        if(!hash(doc["derived_recipe_sha256"]))return "SOURCE_DERIVED_HASH";
        const auto& semantic=doc["semantic_program"];
        if(!semantic.IsObject()||!semantic.HasMember("schema")||!semantic["schema"].IsString())return "SOURCE_SEMANTIC_SCHEMA";
        const std::string schema=semantic["schema"].GetString();
        if(schema!="solum.vfx.construction/v1"&&schema!="solum.vfx.design/v1")return "SOURCE_SEMANTIC_CAPABILITY";
        if(schema=="solum.vfx.construction/v1") {
            SemanticProgram::Result lowered;
            if(auto error=SemanticProgram::lower(semantic,lowered))return error;
        }
        if(!doc["provenance"].IsObject())return "SOURCE_PROVENANCE";
        const auto& jobs=doc["resource_jobs"];
        if(!jobs.IsArray()||jobs.Size()>32)return "SOURCE_JOB_BUDGET";
        std::unordered_set<std::string> jobIds;
        std::unordered_map<std::string,std::string> refs;
        // Immutable resource identities have a single producer. Inputs without
        // a producer are external trusted-catalog dependencies, not job IDs.
        // This admits a DAG; it neither runs nor marks any job complete.
        std::unordered_map<std::string,size_t> producers;
        std::vector<std::vector<std::string>> inputs(jobs.Size());
        size_t jobIndex=0;
        for(const auto& job:jobs.GetArray()) {
            if(!fields(job,{"id","kind","parameters","inputs","outputs","producer_sha256"})||!id(job["id"])||!jobIds.insert(job["id"].GetString()).second)return "SOURCE_JOB_ID_OR_FIELDS";
            if(!job["kind"].IsString()||!job["parameters"].IsObject()||!hash(job["producer_sha256"]))return "SOURCE_JOB_TYPES";
            const std::string kind=job["kind"].GetString();
            if(kind!="MASK_STACK"&&kind!="TEXTURE_PREPARE"&&kind!="MATERIAL_FUNCTIONS"&&kind!="GEOMETRY"&&kind!="PARTICLES"&&kind!="GEN_IMAGE")return "SOURCE_JOB_CAPABILITY";
            for(const char* field:{"inputs","outputs"}) {
                const auto& list=job[field];if(!list.IsArray()||list.Size()>32)return "SOURCE_RESOURCE_REF_BUDGET";
                std::unordered_set<std::string> local;
                for(const auto& r:list.GetArray()) {
                    if(!fields(r,{"resource_id","sha256"})||!id(r["resource_id"])||!hash(r["sha256"]))return "SOURCE_RESOURCE_REF";
                    const std::string name=r["resource_id"].GetString(),digest=r["sha256"].GetString();
                    if(!local.insert(name).second)return "SOURCE_RESOURCE_DUPLICATE";
                    auto old=refs.find(name);if(old!=refs.end()&&old->second!=digest)return "SOURCE_RESOURCE_HASH_CONFLICT";
                    refs[name]=digest;
                    if(std::string(field)=="outputs") {
                        if(!producers.emplace(name,jobIndex).second)return "SOURCE_RESOURCE_MULTIPLE_PRODUCERS";
                    } else inputs[jobIndex].push_back(name);
                }
            }
            ++jobIndex;
        }
        if(refs.size()>128)return "SOURCE_RESOURCE_SET_BUDGET";
        // <=32 jobs/<=128 unique references: bounded cold Kahn validation.
        // Deduplicate edges when a consumer takes several outputs of one job.
        std::vector<std::unordered_set<size_t>> dependencies(jobs.Size());
        for(size_t consumer=0;consumer<inputs.size();consumer++)for(const auto& name:inputs[consumer]) {
            auto producer=producers.find(name);
            if(producer==producers.end())continue;
            if(producer->second==consumer)return "SOURCE_JOB_SELF_DEPENDENCY";
            dependencies[consumer].insert(producer->second);
        }
        std::vector<bool> visited(jobs.Size(),false);
        size_t resolved=0;
        while(resolved<jobs.Size()) {
            bool progress=false;
            for(size_t i=0;i<dependencies.size();i++)if(!visited[i]) {
                bool ready=true;for(size_t dep:dependencies[i])if(!visited[dep]){ready=false;break;}
                if(ready){visited[i]=true;++resolved;progress=true;}
            }
            if(!progress)return "SOURCE_JOB_DEPENDENCY_CYCLE";
        }
        // ASCII JSON avoids JNI modified-UTF8 ambiguities without discarding
        // Unicode. Strings are escaped, including proper surrogate pairs.
        rapidjson::StringBuffer buffer;
        rapidjson::Writer<rapidjson::StringBuffer,rapidjson::UTF8<>,rapidjson::ASCII<>> writer(buffer);
        if(!doc.Accept(writer))return "SOURCE_CANONICAL_ENCODING";
        SourceDocument next;next.canonical.assign(buffer.GetString(),buffer.GetSize());
        if(next.canonical.size()>MAX_BYTES)return "SOURCE_CANONICAL_BYTE_BUDGET";
        next.derivedHash=doc["derived_recipe_sha256"].GetString();
        for(const auto& r:refs)next.resourceIds.push_back(r.first);
        std::sort(next.resourceIds.begin(),next.resourceIds.end());
        for(const auto& name:next.resourceIds)next.resourceHashes.push_back(refs.at(name));
        *this=std::move(next);return nullptr;
    }
    // Cold presentation-only reducer. The caller has verified this source
    // against the OLD derived document/resources and proves the NEW document
    // differs only in this layer's constant color. Geometry/jobs stay immutable.
    // Never expose a generic hash rebind: semantic source is edited as well.
    const char* retint(const std::string& layer,const std::array<double,4>& rgba,
            const std::string& nextHash,std::string& output)const {
        if(nextHash.size()!=64||nextHash.find_first_not_of("0123456789abcdef")!=std::string::npos)return "SOURCE_DERIVED_HASH";
        rapidjson::Document doc;
        doc.Parse<rapidjson::kParseIterativeFlag|rapidjson::kParseValidateEncodingFlag|rapidjson::kParseFullPrecisionFlag>(canonical.data(),canonical.size());
        if(doc.HasParseError()||!doc["revision"].IsUint()||doc["revision"].GetUint()>=1000000000)return "SOURCE_EDIT_REVISION";
        auto& a=doc.GetAllocator();const auto& semantic=doc["semantic_program"];
        if(!semantic.HasMember("revision")||!semantic["revision"].IsUint())return "SEMANTIC_REVISION";
        Value command(rapidjson::kObjectType),color(rapidjson::kArrayType);
        command.AddMember("op","set_layer_tint",a);command.AddMember("id",Value(layer.c_str(),a),a);
        for(double value:rgba)color.PushBack(value,a);command.AddMember("rgba",color,a);
        rapidjson::Document edited;
        if(auto reason=SemanticProgram::edit(semantic,command,semantic["revision"].GetUint(),edited))return reason;
        doc["semantic_program"].CopyFrom(edited,a);
        doc["revision"].SetUint(doc["revision"].GetUint()+1);
        doc["derived_recipe_sha256"].SetString(nextHash.c_str(),rapidjson::SizeType(nextHash.size()),a);
        rapidjson::StringBuffer buffer;
        rapidjson::Writer<rapidjson::StringBuffer,rapidjson::UTF8<>,rapidjson::ASCII<>> writer(buffer);
        if(!doc.Accept(writer)||buffer.GetSize()>MAX_BYTES)return "SOURCE_EDITED_BYTE_BUDGET";
        std::string candidate(buffer.GetString(),buffer.GetSize());SourceDocument checked;
        if(auto reason=checked.prepare(candidate))return reason;
        output.swap(checked.canonical);return nullptr;
    }
    const char* check(const std::string& expected,const std::unordered_map<std::string,std::string>& resources)const {
        if(derivedHash!=expected)return "SOURCE_DERIVED_RECIPE_STALE";
        for(size_t i=0;i<resourceIds.size();i++) {
            auto found=resources.find(resourceIds[i]);
            if(found==resources.end()||found->second!=resourceHashes[i])return "SOURCE_RESOURCE_BINDING_STALE";
        }
        return nullptr;
    }
};
}
