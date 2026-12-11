// Cold arena-layout controls, NOT GPU execution or a whole capability proof.
#include "SolumVfxResourceData.h"
#include <iostream>
#include <functional>

using namespace solum::vfx;
static unsigned checked=0;
static void need(bool value,char const* reason) {
    if(!value)throw std::runtime_error(reason);
    ++checked;
}
static void rejects(std::function<void()> const& action,char const* reason) {
    try {action();} catch(std::invalid_argument const& error) {
        need(std::string(error.what())==reason,"RESOURCE_TEST_WRONG_REJECT");return;
    }
    throw std::runtime_error("RESOURCE_TEST_MISSING_REJECT");
}
int main() {
    try {
        using D=ResourceDeclaration;
        D counter;counter.name="System.counter";counter.initial={0xffffffffu};
        D array;array.name="Emitter.values";array.type=D::Type::ARRAY;array.kind=D::Kind::FLOAT;
        array.width=3;array.capacity=2;array.maximumCapacity=4;array.scope=D::Scope::EMITTER;array.owner=1;
        array.defaultValue={0x3f800000u,0x40000000u,0x40400000u,0};
        array.initial={0x40800000u,0x40a00000u,0x40c00000u};
        ResourceData data({array,counter});
        need(data.declarations[0].same(counter),"RESOURCE_TEST_SCOPE_ORDER");
        need(data.words.size()==4+8+4+1+8+4+12,"RESOURCE_TEST_TOTAL_SIZE");
        need(data.words[0]==data.words.size()&&data.words[1]==2&&data.words[2]==ResourceData::FORMAT,
            "RESOURCE_TEST_ARENA_HEADER");
        auto mapping=data.mapping({array,counter});
        need(mapping[0]==data.headers[1]&&mapping[4]==data.headers[0],"RESOURCE_TEST_LOCAL_GLOBAL_MAPPING");
        need(mapping[1]==array.tag()&&mapping[2]==4&&mapping[5]==counter.tag(),"RESOURCE_TEST_MAPPING_TYPE_CAPACITY");
        for(unsigned i=8;i<mapping.size();++i)need(mapping[i]==0,"RESOURCE_TEST_UNUSED_MAPPING_ZERO");
        auto at=data.headers[1],offset=data.words[at+ResourceData::DATA];
        need(data.words[at+ResourceData::LENGTH]==1&&data.words[at+ResourceData::CAPACITY]==2,
            "RESOURCE_TEST_LOGICAL_LENGTH_CAPACITY");
        need(data.words[offset]==0x40800000u&&data.words[offset+2]==0x40c00000u,"RESOURCE_TEST_INITIAL_DATA");
        for(unsigned i=3;i<12;++i)need(data.words[offset+i]==array.defaultValue[i%3],"RESOURCE_TEST_SPARE_STORAGE_INITIALIZED");
        auto counterAt=data.headers[0];
        need(data.words[data.words[counterAt+ResourceData::DATA]]==0xffffffffu,"RESOURCE_TEST_INTEGER_PAYLOAD_NOT_FLOAT");
        rejects([&]{auto bad=array;bad.width=0;ResourceData value({bad});},"RESOURCE_DECLARATION_TYPE_SHAPE");
        rejects([&]{auto bad=array;bad.maximumCapacity=0;ResourceData value({bad});},"RESOURCE_DECLARATION_CAPACITY_INVALID");
        rejects([&]{auto bad=array;bad.initial.push_back(0);ResourceData value({bad});},"RESOURCE_DECLARATION_CAPACITY_INVALID");
        rejects([&]{auto bad=array;bad.initial[0]=0x7fc00000u;ResourceData value({bad});},"RESOURCE_INITIAL_VALUE_INVALID");
        rejects([&]{auto bad=array;bad.owner=0;ResourceData value({bad});},"RESOURCE_EMITTER_OWNER_REQUIRED");
        rejects([&]{ResourceData value({counter,counter});},"RESOURCE_ARENA_DUPLICATE_ID");
        rejects([&]{auto bad=array;bad.capacity=3;data.mapping({bad});},"RESOURCE_PROGRAMME_DECLARATION_MISMATCH");
        rejects([&]{data.mapping(std::vector<D>(9,counter));},"RESOURCE_PROGRAMME_SLOT_BUDGET");
        auto another=array;another.owner=2;ResourceData differentEmitters({array,another});
        need(differentEmitters.headers[0]!=differentEmitters.headers[1],"RESOURCE_TEST_EMITTER_ISOLATION");
        auto empty=array;empty.initial.clear();ResourceData emptyArena({empty});
        need(emptyArena.words[emptyArena.headers[0]+ResourceData::LENGTH]==0,"RESOURCE_TEST_EMPTY_ARRAY_LENGTH");
        auto coldArray=array;coldArray.owner=0;
        auto cache=D::encode({coldArray,counter});auto restored=D::decode(cache.data(),cache.size());
        need(restored.size()==2&&restored[0].same(coldArray)&&restored[1].same(counter),"RESOURCE_TEST_CACHE_ROUNDTRIP");
        rejects([&]{D::decode(cache.data(),cache.size()-1);},"RESOURCE_CACHE_INITIAL_BUDGET");
        auto trailing=cache;trailing.push_back(0);
        rejects([&]{D::decode(trailing.data(),trailing.size());},"RESOURCE_CACHE_TRAILING_BYTES");
        auto merged=ResourceData::merge({{counter,coldArray},{counter,coldArray}},{1,2});
        need(merged.size()==3,"RESOURCE_TEST_SYSTEM_SHARED_EMITTER_DISTINCT");
        auto conflict=counter;conflict.initial={123};
        rejects([&]{ResourceData::merge({{counter},{conflict}},{1,2});},"RESOURCE_COMPONENT_DECLARATION_CONFLICT");
        rejects([&]{D::encode({counter,coldArray});},"RESOURCE_CACHE_NAME_ORDER");
        std::cout<<"{\"status\":\"RESOURCE_DATA_COLD_PASS_NOT_GPU\",\"checks\":"<<checked
            <<",\"whole_group_credit\":0}\n";
        return 0;
    } catch(std::exception const& error) {
        std::cerr<<"OWNER=VFX_RESOURCE_DATA_TEST REASON_CODE="<<error.what()
            <<" INPUT_STATE=typed_cold_arena EXPECTED=validated_bounded_layout ACTUAL=rejected"
            <<" ACTION_TAKEN=NO_GPU_OR_GROUP_CREDIT\n";
        return 2;
    }
}
