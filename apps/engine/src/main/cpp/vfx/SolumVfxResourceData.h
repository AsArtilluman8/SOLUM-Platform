#pragma once
// Typed resource declarations and packed data shared by the cold compiler and
// native component arena. Not a second simulation/clock/renderer or particle VM.
#include <array>
#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstring>
#include <stdexcept>
#include <string>
#include <utility>
#include <vector>

namespace solum::vfx {
struct ResourceDeclaration {
    enum class Type : uint8_t { COUNTER=0, ARRAY=1 };
    enum class Kind : uint8_t { FLOAT=0, INT=1, BOOL=2, POSITION=3 };
    enum class Semantics : uint8_t { NATIVE=0, UE51_GPU=1, UE51_CPU=2 };
    enum class Sync : uint8_t { NONE=0, CPU_TO_GPU=1, GPU_TO_CPU=2, BOTH=3 };
    enum class Scope : uint8_t { SYSTEM=0, EMITTER=1 };
    std::string name;
    Type type=Type::COUNTER;
    Kind kind=Kind::INT;
    Semantics semantics=Semantics::NATIVE;
    Sync sync=Sync::NONE;
    Scope scope=Scope::SYSTEM;
    uint32_t owner=0; // Runtime-assigned emitter index+1;never an imported handle.
    uint8_t width=1,frameDomain=0;
    uint32_t capacity=1,maximumCapacity=1;
    std::array<double,3> origin{};
    std::array<uint32_t,4> defaultValue{};
    std::vector<uint32_t> initial;
    static constexpr uint32_t MAX_RESOURCES=64, MAX_PROGRAMME_RESOURCES=8;
    static constexpr uint32_t MAX_ELEMENTS=65536, MAX_WORDS=4*1024*1024;
    static constexpr uint32_t TAG=0x53560000u;
    static void need(bool ok,char const* reason) {if(!ok)throw std::invalid_argument(reason);}
    uint32_t tag() const {return TAG|(uint32_t(type)+1u)|(uint32_t(kind)<<4u)|(uint32_t(width)<<8u);}
    uint32_t count() const {return uint32_t(initial.size()/width);}
    void validate() const {
        need(!name.empty()&&name.size()<=96,"RESOURCE_DECLARATION_NAME_REQUIRED");
        auto alpha=[](char c){return(c>='A'&&c<='Z')||(c>='a'&&c<='z');};
        need(alpha(name[0]),"RESOURCE_DECLARATION_NAME_REQUIRED");
        for(char c:name)need(alpha(c)||(c>='0'&&c<='9')||c=='_'||c=='.',"RESOURCE_DECLARATION_NAME_INVALID");
        need(uint8_t(type)<=1&&uint8_t(kind)<=3&&uint8_t(semantics)<=2&&uint8_t(sync)<=3
            &&uint8_t(scope)<=1&&owner<=24&&(scope!=Scope::SYSTEM||owner==0),"RESOURCE_DECLARATION_ENUM_INVALID");
        need(width>=1&&width<=4&&((kind!=Kind::INT&&kind!=Kind::BOOL)||width==1)
            &&(kind!=Kind::POSITION||width==3),"RESOURCE_DECLARATION_TYPE_SHAPE");
        need(maximumCapacity<=MAX_ELEMENTS&&capacity<=maximumCapacity&&initial.size()%width==0
            &&initial.size()/width<=maximumCapacity,"RESOURCE_DECLARATION_CAPACITY_INVALID");
        if(type==Type::COUNTER)need(kind==Kind::INT&&width==1&&capacity==1&&maximumCapacity==1&&initial.size()==1,
            "RESOURCE_COUNTER_SCALAR_INITIAL_REQUIRED");
        need(frameDomain<=2&&(kind==Kind::POSITION?frameDomain!=0:frameDomain==0),"RESOURCE_POSITION_FRAME_REQUIRED");
        for(double value:origin)need(std::isfinite(value),"RESOURCE_FRAME_ORIGIN_NONFINITE");
        auto validWord=[&](uint32_t word) {
            if(kind==Kind::BOOL)return word<=1;
            if(kind==Kind::INT)return true; // Integer payloads are never float-finite checked.
            float value;std::memcpy(&value,&word,4);return std::isfinite(value);
        };
        for(uint32_t word:initial)need(validWord(word),"RESOURCE_INITIAL_VALUE_INVALID");
        for(unsigned i=0;i<4;++i)need(i<width?validWord(defaultValue[i]):defaultValue[i]==0,"RESOURCE_DEFAULT_VALUE_INVALID");
    }
    bool same(ResourceDeclaration const& b) const {
        return owner==b.owner&&scope==b.scope&&name==b.name&&type==b.type&&kind==b.kind&&width==b.width&&capacity==b.capacity
            &&maximumCapacity==b.maximumCapacity&&semantics==b.semantics&&sync==b.sync
            &&frameDomain==b.frameDomain&&origin==b.origin&&defaultValue==b.defaultValue&&initial==b.initial;
    }
    bool before(ResourceDeclaration const& b) const {return owner<b.owner||(owner==b.owner&&name<b.name);}
    // Cold cache carries declarations, never device handles or runtime emitter
    // identities. JNI revalidates this table before any resource allocation.
    static std::vector<uint8_t> encode(std::vector<ResourceDeclaration> const& specs) {
        need(!specs.empty()&&specs.size()<=MAX_PROGRAMME_RESOURCES,"RESOURCE_PROGRAMME_SLOT_BUDGET");
        std::vector<uint8_t> out{'S','V','X','R','E','S','0','1',uint8_t(specs.size())};
        auto put=[&](uint64_t word,unsigned bytes){for(unsigned i=0;i<bytes;++i)out.push_back(uint8_t(word>>(8*i)));};
        for(size_t index=0;index<specs.size();++index) {
            auto const& d=specs[index];d.validate();
            need(d.owner==0,"RESOURCE_CACHE_RUNTIME_OWNER_FORBIDDEN");
            need(index==0||specs[index-1].name<d.name,"RESOURCE_CACHE_NAME_ORDER");
            out.push_back(uint8_t(d.name.size()));out.insert(out.end(),d.name.begin(),d.name.end());
            for(uint8_t value:{uint8_t(d.type),uint8_t(d.kind),uint8_t(d.scope),uint8_t(d.semantics),
                    uint8_t(d.sync),d.width,d.frameDomain,uint8_t(0)})out.push_back(value);
            put(d.capacity,4);put(d.maximumCapacity,4);
            for(double value:d.origin){uint64_t word;std::memcpy(&word,&value,8);put(word,8);}
            for(uint32_t word:d.defaultValue)put(word,4);
            put(d.initial.size(),4);for(uint32_t word:d.initial)put(word,4);
            need(out.size()<=65536,"RESOURCE_CACHE_BYTE_BUDGET");
        }
        return out;
    }
    static std::vector<ResourceDeclaration> decode(uint8_t const* data,size_t size) {
        need(data&&size>=9&&size<=65536,"RESOURCE_CACHE_BYTE_BUDGET");
        need(std::memcmp(data,"SVXRES01",8)==0,"RESOURCE_CACHE_VERSION");size_t at=8;
        auto get=[&](unsigned bytes)->uint64_t {
            need(at<=size&&bytes<=size-at,"RESOURCE_CACHE_TRUNCATED");uint64_t word=0;
            for(unsigned i=0;i<bytes;++i)word|=uint64_t(data[at++])<<(8*i);return word;
        };
        size_t count=get(1);need(count>0&&count<=MAX_PROGRAMME_RESOURCES,"RESOURCE_PROGRAMME_SLOT_BUDGET");
        std::vector<ResourceDeclaration> specs;specs.reserve(count);
        for(size_t i=0;i<count;++i) {
            ResourceDeclaration d;size_t length=get(1);
            need(length>0&&length<=96&&length<=size-at,"RESOURCE_CACHE_NAME_LENGTH");
            d.name.assign(reinterpret_cast<char const*>(data+at),length);at+=length;
            d.type=Type(get(1));d.kind=Kind(get(1));d.scope=Scope(get(1));d.semantics=Semantics(get(1));
            d.sync=Sync(get(1));d.width=uint8_t(get(1));d.frameDomain=uint8_t(get(1));
            need(get(1)==0,"RESOURCE_CACHE_RESERVED");d.capacity=uint32_t(get(4));d.maximumCapacity=uint32_t(get(4));
            for(double& value:d.origin){uint64_t word=get(8);std::memcpy(&value,&word,8);}
            for(uint32_t& word:d.defaultValue)word=uint32_t(get(4));
            size_t n=get(4);need(d.width>=1&&d.width<=4&&n<=size/4&&n<=MAX_ELEMENTS*d.width&&n<=(size-at)/4,
                "RESOURCE_CACHE_INITIAL_BUDGET");
            d.initial.reserve(n);for(size_t j=0;j<n;++j)d.initial.push_back(uint32_t(get(4)));
            d.validate();need(i==0||specs.back().name<d.name,"RESOURCE_CACHE_NAME_ORDER");specs.push_back(std::move(d));
        }
        need(at==size,"RESOURCE_CACHE_TRAILING_BYTES");return specs;
    }
};

// A declaration is never a GPU handle. The component merges matching IDs and
// owns one arena;each programme gets a bounded immutable local->global mapping.
struct ResourceData {
    static constexpr uint32_t FORMAT=0x53565231u, HEADER_WORDS=8;
    enum Header : uint32_t { TYPE_TAG=0,LENGTH=1,CAPACITY=2,MAXIMUM=3,DATA=4,DEFAULT=5,FLAGS=6,RESERVED=7 };
    std::vector<ResourceDeclaration> declarations;
    std::vector<uint32_t> words;
    std::vector<uint32_t> headers;
    static std::vector<ResourceDeclaration> merge(std::vector<std::vector<ResourceDeclaration>> const& programmes,
            std::vector<uint32_t> const& owners) {
        using D=ResourceDeclaration;
        D::need(!programmes.empty()&&programmes.size()<=24&&owners.size()==programmes.size(),"RESOURCE_COMPONENT_PROGRAMME_COUNT");
        std::vector<D> all;
        for(size_t i=0;i<programmes.size();++i) {
            D::need(owners[i]>0&&owners[i]<=24,"RESOURCE_COMPONENT_EMITTER_OWNER");
            D::need(programmes[i].size()<=D::MAX_PROGRAMME_RESOURCES,"RESOURCE_PROGRAMME_SLOT_BUDGET");
            for(auto d:programmes[i]) {
                D::need(d.owner==0,"RESOURCE_CACHE_RUNTIME_OWNER_FORBIDDEN");
                if(d.scope==D::Scope::EMITTER)d.owner=owners[i];d.validate();
                auto found=std::find_if(all.begin(),all.end(),[&](auto const& old){return old.owner==d.owner&&old.name==d.name;});
                if(found!=all.end())D::need(found->same(d),"RESOURCE_COMPONENT_DECLARATION_CONFLICT");
                else {D::need(all.size()<D::MAX_RESOURCES,"RESOURCE_ARENA_DECLARATION_COUNT");all.push_back(std::move(d));}
            }
        }
        return all;
    }
    explicit ResourceData(std::vector<ResourceDeclaration> specs):declarations(std::move(specs)) {
        using D=ResourceDeclaration;
        D::need(!declarations.empty()&&declarations.size()<=D::MAX_RESOURCES,"RESOURCE_ARENA_DECLARATION_COUNT");
        std::sort(declarations.begin(),declarations.end(),[](auto const& a,auto const& b){return a.before(b);});
        uint64_t total=4;
        for(size_t i=0;i<declarations.size();++i) {
            auto const& d=declarations[i];
            d.validate(); // Before count/shape arithmetic or any arena allocation.
            D::need(d.scope!=D::Scope::EMITTER||d.owner>0,"RESOURCE_EMITTER_OWNER_REQUIRED");
            D::need(i==0||declarations[i-1].owner!=d.owner||declarations[i-1].name!=d.name,"RESOURCE_ARENA_DUPLICATE_ID");
            total+=HEADER_WORDS+4+uint64_t(d.maximumCapacity)*d.width;
            D::need(total<=D::MAX_WORDS,"RESOURCE_ARENA_BYTE_BUDGET");
        }
        words.reserve(size_t(total));
        words={0,uint32_t(declarations.size()),FORMAT,0};
        for(size_t i=0;i<declarations.size();++i) {
            auto const& d=declarations[i];
            uint64_t end=uint64_t(words.size())+HEADER_WORDS+4+uint64_t(d.maximumCapacity)*d.width;
            uint32_t at=uint32_t(words.size()),data=at+HEADER_WORDS+4;headers.push_back(at);
            words.resize(size_t(end));
            words[at+TYPE_TAG]=d.tag();words[at+LENGTH]=d.count();words[at+CAPACITY]=std::max(d.capacity,d.count());
            words[at+MAXIMUM]=d.maximumCapacity;words[at+DATA]=data;words[at+DEFAULT]=at+HEADER_WORDS;
            words[at+FLAGS]=uint32_t(d.semantics)|(uint32_t(d.sync)<<8u);words[at+RESERVED]=0;
            std::copy(d.defaultValue.begin(),d.defaultValue.end(),words.begin()+at+HEADER_WORDS);
            // Initialise spare storage as well. Never expose stale allocation
            // bytes,including source-undefined legacy Pop/read edge cases.
            for(uint32_t element=0;element<d.maximumCapacity;++element)
                for(unsigned lane=0;lane<d.width;++lane)words[data+element*d.width+lane]=d.defaultValue[lane];
            std::copy(d.initial.begin(),d.initial.end(),words.begin()+data);
        }
        words[0]=uint32_t(words.size());
    }
    std::array<uint32_t,32> mapping(std::vector<ResourceDeclaration> const& local) const {
        using D=ResourceDeclaration;D::need(local.size()<=D::MAX_PROGRAMME_RESOURCES,"RESOURCE_PROGRAMME_SLOT_BUDGET");
        std::array<uint32_t,32> out{};
        for(size_t i=0;i<local.size();++i) {
            auto found=std::lower_bound(declarations.begin(),declarations.end(),local[i],
                [](auto const& a,auto const& b){return a.before(b);});
            D::need(found!=declarations.end()&&found->same(local[i]),"RESOURCE_PROGRAMME_DECLARATION_MISMATCH");
            size_t index=size_t(found-declarations.begin());out[i*4]=headers[index];out[i*4+1]=found->tag();
            out[i*4+2]=found->maximumCapacity;out[i*4+3]=words[headers[index]+FLAGS];
        }
        return out;
    }
};
} // namespace solum::vfx
