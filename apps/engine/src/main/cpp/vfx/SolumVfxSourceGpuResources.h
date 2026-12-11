#pragma once
// Resource binding slice of the existing VFX runtime. No independent particle
// clock, spawn policy, RNG, world owner, device, renderer or count manager.
#include <backend/Program.h>
#include <backend/BufferDescriptor.h>
#include <private/backend/DriverApi.h>
#include <utils/Panic.h>
#include <thread>
#include <utility>
#include <array>
#include <cmath>
#include <limits>
#include <atomic>
#include <cstring>
#include <vector>

namespace solum::vfx {
// UE5.1.1 NiagaraCommon.h54, EmitterInstance1462-1525 and
// NiagaraEmitterInstanceShader.usf149-178. Typed coarse controller transport,
// not another simulation clock/count manager. Renderer capacity clamp is later.
struct SourceGpuSpawnInfo {
    int32_t count;
    float intervalDt, interpStartDt;
    int32_t group;
};
struct SourceGpuSpawnParameters {
    static constexpr uint32_t MAX_GROUPS = 8;
    struct Group {
        float intervalDt, interpStartDt;
        int32_t spawnGroup, startIndex; // Packed asint lanes, never float casts.
    };
    std::array<int32_t, MAX_GROUPS> endOffsets;
    std::array<Group, MAX_GROUPS> groups;
    uint32_t admittedSpawnCount = 0, admittedGroups = 0;

    bool valid() const noexcept {
        if(admittedGroups>MAX_GROUPS)return false;
        uint32_t start=0;
        for(uint32_t i=0;i<MAX_GROUPS;++i) {
            auto const& g=groups[i];
            if(i<admittedGroups) {
                if(g.startIndex<0||uint32_t(g.startIndex)!=start||endOffsets[i]<=g.startIndex
                        ||!std::isfinite(g.intervalDt)||!std::isfinite(g.interpStartDt))return false;
                start=uint32_t(endOffsets[i]);
            } else if(endOffsets[i]!=std::numeric_limits<int32_t>::max()||g.intervalDt!=0
                    ||g.interpStartDt!=0||g.spawnGroup!=0||g.startIndex!=int32_t(admittedSpawnCount))return false;
        }
        return start==admittedSpawnCount;
    }

    void prepare(SourceGpuSpawnInfo const* source, size_t sourceGroups,
            int32_t executionState, uint32_t maximumSpawnPerFrame) {
        FILAMENT_CHECK_PRECONDITION((source || !sourceGroups) && maximumSpawnPerFrame &&
                maximumSpawnPerFrame <= uint32_t(std::numeric_limits<int32_t>::max()) &&
                executionState >= 0 && executionState <= 4)
                << "SOURCE_GPU_SPAWN_INFO_INPUT_INVALID";
        admittedSpawnCount = admittedGroups = 0;
        uint64_t requested = 0;
        if (executionState == 0) { // Source Active; Inactive may update but cannot spawn.
            for (size_t i = 0; i < sourceGroups; ++i) {
                auto const& info = source[i];
                FILAMENT_CHECK_PRECONDITION(info.count >= 0) << "SOURCE_GPU_SPAWN_COUNT_NEGATIVE";
                if (!info.count) continue; // Source does not consume inactive interval fields.
                if (admittedGroups == MAX_GROUPS) break;
                requested += uint32_t(info.count);
                if (requested > maximumSpawnPerFrame) break; // UE drops whole overflowing group, not clamps it.
                FILAMENT_CHECK_PRECONDITION(std::isfinite(info.intervalDt) && std::isfinite(info.interpStartDt))
                        << "SOURCE_GPU_SPAWN_TIMING_NONFINITE";
                groups[admittedGroups] = {info.intervalDt, info.interpStartDt, info.group, int32_t(admittedSpawnCount)};
                admittedSpawnCount += uint32_t(info.count);
                endOffsets[admittedGroups++] = int32_t(admittedSpawnCount);
            }
        }
        for (uint32_t i = admittedGroups; i < MAX_GROUPS; ++i) {
            endOffsets[i] = std::numeric_limits<int32_t>::max();
            groups[i] = {0, 0, 0, int32_t(admittedSpawnCount)};
        }
    }
};
static_assert(sizeof(SourceGpuSpawnParameters::Group) == 16);

class SourceGpuBodyResources final {
public:
    using Driver = filament::backend::DriverApi;
    using Buffer = filament::backend::BufferObjectHandle;
    static constexpr uint32_t INVOCATION_BYTES = 480;
    // Compile-time admission metadata selects this profile, never an inferred
    // descriptor count. SOURCE keeps its existing four-binding ABI unchanged.
    enum class Profile : uint8_t { SOURCE = 0, AUTHORED_HEALTH_V1 = 1, AUTHORED_HEALTH_VERTEX_V1 = 2 };
    SourceGpuBodyResources(Driver& driver, void const* spawn, size_t spawnBytes,
            void const* update, size_t updateBytes, uint32_t capacity, uint32_t fieldCount,
            Profile profile = Profile::SOURCE, Buffer externalResources = {}, uint32_t externalBytes = 0,
            Buffer linkedParticles = {}, uint32_t linkedBytes = 0)
            : mDriver(driver), mThread(std::this_thread::get_id()), mCapacity(capacity),
              mExternalBytes(externalBytes),mLinkedBytes(linkedBytes),
              mLinkedBinding(linkedParticles?uint8_t(externalResources?6:5):0),
              mBindingCount(uint8_t((profile == Profile::SOURCE ? 4 : 5) + (externalResources ? 1 : 0) + (linkedParticles?1:0))) {
        using namespace filament::backend;
        FILAMENT_CHECK_PRECONDITION(profile == Profile::SOURCE || profile == Profile::AUTHORED_HEALTH_V1
                || profile == Profile::AUTHORED_HEALTH_VERTEX_V1)
                << "SOURCE_GPU_RESOURCE_PROFILE_INVALID";
        FILAMENT_CHECK_PRECONDITION(externalResources
                ? profile != Profile::SOURCE && externalBytes >= 16 && externalBytes <= 16u*1024u*1024u
                : externalBytes == 0) << "SOURCE_GPU_EXTERNAL_RESOURCE_PROFILE_INVALID";
        FILAMENT_CHECK_PRECONDITION(linkedParticles
                ? profile!=Profile::SOURCE&&linkedBytes>=16&&linkedBytes<=4096u*256u*16u&&linkedBytes%16==0
                : linkedBytes==0)<<"AUTHORED_GPU_LINKED_PARTICLE_PROFILE_INVALID";
        mLinkedBases[0]=linkedParticles;
        FILAMENT_CHECK_PRECONDITION(capacity && capacity <= 4096 && fieldCount && fieldCount <= 256 &&
                spawn && update && spawnBytes >= 20 && updateBytes >= 20 &&
                spawnBytes % 4 == 0 && updateBytes % 4 == 0) << "SOURCE_GPU_RESOURCE_CONTRACT_INVALID";
        mBytes = capacity * fieldCount * 16;
        DescriptorSetLayout layout;
        layout.descriptors = utils::FixedCapacityVector<DescriptorSetLayoutDescriptor>::with_capacity(mBindingCount);
        for (uint8_t i = 0; i < mBindingCount; ++i) layout.descriptors.push_back({
            .type = i == 3 ? DescriptorType::UNIFORM_BUFFER : DescriptorType::SHADER_STORAGE_BUFFER,
            .stageFlags = ShaderStageFlags::COMPUTE, .binding = i,
            .flags = DescriptorFlags::NONE, .count = 1 });
        mLayout = mDriver.createDescriptorSetLayout(std::move(layout));
        // Optional arena is borrowed from the existing component owner,not
        // allocated/destroyed per layer. Its owner must outlive every stage.
        for (uint8_t i = 0; i < mBindingCount; ++i) {
            if(mLinkedBinding&&i==mLinkedBinding){mBuffers[i]=linkedParticles;continue;}
            if(i==5){mBuffers[i]=externalResources;continue;}
            mBuffers[i] = mDriver.createBufferObject(
                bindingBytes(i),
                i == 3 ? BufferObjectBinding::UNIFORM :
                    (profile == Profile::AUTHORED_HEALTH_VERTEX_V1 && (i == 0 || i == 2))
                    ? BufferObjectBinding::SHADER_STORAGE_VERTEX : BufferObjectBinding::SHADER_STORAGE,
                BufferUsage::DYNAMIC);
        }
        mParticleBases[0]=mBuffers[0];mParticleBases[1]=mBuffers[2];
        mInitialBases[0]=mBuffers[1];
        for (uint8_t stage = 0; stage < 2; ++stage) {
            Program program;
            program.shaderLanguage(ShaderLanguage::SPIRV).shader(ShaderStage::COMPUTE,
                    stage == 0 ? spawn : update, stage == 0 ? spawnBytes : updateBytes);
            mPrograms[stage] = mDriver.createProgram(std::move(program));
            for(uint8_t parity=0;parity<2;++parity)createStageSet(stage,parity,0);
        }
        if (hasHealth()) resetHealth();
    }
    SourceGpuBodyResources(SourceGpuBodyResources const&) = delete;
    SourceGpuBodyResources& operator=(SourceGpuBodyResources const&) = delete;
    ~SourceGpuBodyResources() {
        requireThread();
        FILAMENT_CHECK_PRECONDITION(mPopulationPending.load(std::memory_order_acquire)==0)
                << "SOURCE_GPU_POPULATION_DESTROY_BEFORE_DRAIN";
        if (mCompactionInstalled) {
            for(auto set:mCompactSets)mDriver.destroyDescriptorSet(set);
            mDriver.destroyProgram(mCompactProgram);
            mDriver.destroyDescriptorSetLayout(mCompactLayout);
            mDriver.destroyBufferObject(mCounts);
            mDriver.destroyBufferObject(mInitialOutput);
        }
        for (uint8_t stage = 0; stage < 2; ++stage) {
            for(auto set:mSets[stage])if(set)mDriver.destroyDescriptorSet(set);
            mDriver.destroyProgram(mPrograms[stage]);
        }
        for (uint8_t i = 0; i < mBindingCount; ++i)if(i!=5&&!(mLinkedBinding&&i==mLinkedBinding))mDriver.destroyBufferObject(mBuffers[i]);
        mDriver.destroyDescriptorSetLayout(mLayout);
    }
    Buffer buffer(uint8_t binding) const {
        requireThread();FILAMENT_CHECK_PRECONDITION(binding < mBindingCount) << "SOURCE_GPU_BUFFER_BINDING_INVALID";
        return mBuffers[binding];
    }
    bool hasHealth() const noexcept { return mBindingCount >= 5; }
    // Sticky until explicit reset/recovery, not erased by each dispatch. Static
    // upload storage outlives asynchronous DriverApi consumption. A caller may
    // read this four-byte buffer for diagnostics; no particle readback required.
    void resetHealth() {
        requireThread();
        FILAMENT_CHECK_PRECONDITION(hasHealth()) << "SOURCE_GPU_HEALTH_PROFILE_REQUIRED";
        static uint32_t const zero = 0;
        mDriver.updateBufferObject(mBuffers[4], filament::backend::BufferDescriptor(&zero, sizeof(zero)), 0);
    }
    uint32_t bytes() const noexcept { return mBytes; }
    uint32_t capacity() const noexcept { return mCapacity; }
    bool usesDriver(Driver& driver) const {requireThread();return &driver==&mDriver;}
    // Borrow the producer's ping-pong allocation; never copy particle rows or
    // mutate a descriptor referenced by queued GPU commands. Producer and this
    // consumer must share an Engine/owner thread and producer must outlive us.
    // The normal component owner,not this binding primitive,admits field types.
    void bindLinkedParticles(Buffer buffer,uint32_t bytes) {
        requireThread();
        FILAMENT_CHECK_PRECONDITION(mLinkedBinding&&buffer&&bytes==mLinkedBytes)
                <<"AUTHORED_GPU_LINKED_PARTICLE_BINDING_INVALID";
        uint8_t parity=0;
        while(parity<2&&mLinkedBases[parity]&&mLinkedBases[parity]!=buffer)++parity;
        FILAMENT_CHECK_PRECONDITION(parity<2)<<"AUTHORED_GPU_LINKED_PARTICLE_ALLOCATION_CHANGED";
        if(!mLinkedBases[parity]) {
            mLinkedBases[parity]=buffer;
            for(uint8_t stage=0;stage<2;++stage)for(uint8_t current=0;current<2;++current)
                createStageSet(stage,current,0,parity);
        }
        mLinkedParity=parity;
    }
    // Opt-in SOURCE population transaction. Uses the existing spawn/update/
    // compaction programmes and allocations,not a second VM or emitter clock.
    // Producer MUST admit matching SOURCE layouts and the birth-capture shader
    // contract. Renderer consumes the completed current buffer/count together.
    enum class PopulationStep : uint8_t { ACCEPTED, BACKPRESSURE, FAULT, INPUT_REJECTED, CAPACITY_REJECTED };
    void seedPopulation(void const* explicitSeed,size_t seedBytes) {
        requireThread();
        FILAMENT_CHECK_PRECONDITION(mBindingCount==4&&mCompactionInstalled&&!mPopulationSeeded
                &&explicitSeed&&seedBytes==mBytes)<<"SOURCE_GPU_POPULATION_SEED_CONTRACT";
        // Cold only. Keep caller-independent storage for asynchronous uploads;
        // no allocation or particle transfer in advancePopulation(). No zero
        // values become authoritative merely because an allocation exists.
        mPopulationSeed.resize(seedBytes);
        std::memcpy(mPopulationSeed.data(),explicitSeed,seedBytes);
        mPopulationPending.store(24,std::memory_order_release);
        mDriver.updateBufferObject(mBuffers[0],filament::backend::BufferDescriptor(
                mPopulationSeed.data(),seedBytes,populationSeedCurrentDone,this),0);
        mDriver.updateBufferObject(mBuffers[1],filament::backend::BufferDescriptor(
                mPopulationSeed.data(),seedBytes,populationSeedInitialDone,this),0);
        static uint32_t const emptyCounts[2]={0,0};
        mDriver.updateBufferObject(mCounts,filament::backend::BufferDescriptor(emptyCounts,sizeof(emptyCounts)),0);
        mPopulationSeeded=true;
    }
    PopulationStep populationReadiness() {
        requireThread();
        if(!mPopulationSeeded){mPopulationReason="SOURCE_GPU_POPULATION_NOT_SEEDED";return PopulationStep::INPUT_REJECTED;}
        if(mPopulationPending.load(std::memory_order_acquire)) {
            mPopulationReason="SOURCE_GPU_POPULATION_ASYNC_PENDING";return PopulationStep::BACKPRESSURE;
        }
        // Both cold upload callbacks have released this storage. Free it once,
        // not one full particle allocation retained for every live component.
        if(!mPopulationSeed.empty())std::vector<uint8_t>().swap(mPopulationSeed);
        if(mPopulationAwaitingCount) {
            mPopulationAwaitingCount=false;
            if(mPopulationCounts[1]||mPopulationCounts[0]>mPopulationDispatched) {
                mPopulationFault=true;
                mPopulationReason=mPopulationCounts[1]?"SOURCE_GPU_POPULATION_COUNT_OVERFLOW":"SOURCE_GPU_POPULATION_COUNT_OUT_OF_RANGE";
            }
            else mPopulationAlive=mPopulationCounts[0];
        }
        if(!mPopulationFault)mPopulationReason="SOURCE_GPU_POPULATION_READY";
        return mPopulationFault?PopulationStep::FAULT:PopulationStep::ACCEPTED;
    }
    PopulationStep advancePopulation(uint64_t sequence,uint32_t sourceTick,int32_t executionState,
            SourceGpuSpawnParameters const& spawn,void const* frameInputs,size_t inputBytes,
            float const* previousOwner) {
        requireThread();
        auto ready=populationReadiness();if(ready!=PopulationStep::ACCEPTED)return ready;
        if(!(sequence>mPopulationSequence&&sequence<=UINT32_MAX
                &&executionState>=0&&executionState<=4&&frameInputs&&inputBytes==288&&previousOwner
                &&spawn.valid()
                &&(executionState==0||spawn.admittedSpawnCount==0))) {
            mPopulationReason="SOURCE_GPU_POPULATION_CURRENT_INPUT_INVALID";return PopulationStep::INPUT_REJECTED;
        }
        auto* bytes=static_cast<uint8_t const*>(frameInputs);
        float frame[68];std::memcpy(frame,bytes+16,sizeof(frame));
        for(float value:frame)if(!std::isfinite(value)) {
            mPopulationReason="SOURCE_GPU_POPULATION_FRAME_NONFINITE";return PopulationStep::INPUT_REJECTED;
        }
        if(frame[3]<0||(spawn.admittedSpawnCount&&frame[3]==0)) {
            mPopulationReason="SOURCE_GPU_POPULATION_SPAWN_DELTA_INVALID";return PopulationStep::INPUT_REJECTED;
        }
        for(unsigned i=0;i<3;++i)if(!std::isfinite(previousOwner[i])) {
            mPopulationReason="SOURCE_GPU_POPULATION_PREVIOUS_OWNER_NONFINITE";return PopulationStep::INPUT_REJECTED;
        }
        // Clear/Complete/Disabled publish an empty population. Inactive(1)
        // retains Update,with no birth. Reset/reactivation is the component
        // owner's lifecycle,not an inferred modulo-time reset here.
        if(executionState>=2) {
            // Native renderer/count consumers must see the SAME empty domain,
            // not stale GPU counts from the last compaction. Particle buffers
            // need no clear:zero admitted count makes every old row invisible.
            static uint32_t const empty[2]={0,0};
            mDriver.updateBufferObject(mCounts,filament::backend::BufferDescriptor(empty,sizeof(empty)),0);
            mPopulationAlive=0;mPopulationCounts={0,0};mPopulationSequence=sequence;
            return PopulationStep::ACCEPTED;
        }
        if(spawn.admittedSpawnCount>mCapacity-mPopulationAlive) {
            mPopulationReason="SOURCE_GPU_POPULATION_CAPACITY_UNAVAILABLE";return PopulationStep::CAPACITY_REJECTED;
        }
        uint32_t const total=mPopulationAlive+spawn.admittedSpawnCount;
        if(!total){mPopulationSequence=sequence;return PopulationStep::ACCEPTED;}
        // Immutable body and compaction snapshots have different dispatch.w
        // meanings. Never mutate bytes still borrowed by the DriverApi.
        auto& body=mPopulationUploads[0];auto& compact=mPopulationUploads[1];
        std::memcpy(body.data(),frameInputs,288);
        uint32_t header[4]={total,sourceTick,0,mPopulationTotalSpawned};
        // Preserve explicitly supplied source random thread base,not a seed
        // derived from component/asset names or render-frame identity.
        std::memcpy(header+2,bytes+8,4);std::memcpy(body.data(),header,sizeof(header));
        uint32_t groups[4]={mPopulationAlive,spawn.admittedSpawnCount,spawn.admittedGroups,0};
        std::memcpy(body.data()+288,groups,16);
        std::memcpy(body.data()+304,spawn.endOffsets.data(),32);
        std::memcpy(body.data()+336,spawn.groups.data(),128);
        std::memcpy(body.data()+464,previousOwner,12);std::memset(body.data()+476,0,4);
        compact=body;std::memcpy(compact.data()+12,&mCapacity,4);
        mPopulationCounts={0,0};mPopulationPending.store(7,std::memory_order_release);
        mDriver.updateBufferObject(mBuffers[3],filament::backend::BufferDescriptor(
                body.data(),body.size(),populationBodyDone,this),0);
        dispatch(0,total);advanceOutputIntoCurrent();
        dispatch(1,total);advanceOutputIntoCurrent();
        mDriver.updateBufferObject(mBuffers[3],filament::backend::BufferDescriptor(
                compact.data(),compact.size(),populationCompactDone,this),0);
        compactCurrent(total);
        mDriver.readBufferSubData(mCounts,0,sizeof(mPopulationCounts),filament::backend::BufferDescriptor(
                mPopulationCounts.data(),sizeof(mPopulationCounts),populationCountDone,this));
        mPopulationDispatched=total;mPopulationAwaitingCount=true;mPopulationSequence=sequence;
        mPopulationTotalSpawned+=spawn.admittedSpawnCount; // source uint32 wrap
        return PopulationStep::ACCEPTED;
    }
    uint32_t populationCount() {
        FILAMENT_CHECK_PRECONDITION(populationReadiness()==PopulationStep::ACCEPTED)
                <<"SOURCE_GPU_POPULATION_RESULT_UNAVAILABLE";
        return mPopulationAlive;
    }
    struct PopulationView {
        Buffer current,initial;
        uint32_t count,capacity,strideBytes,totalSpawned;
        uint64_t sequence;
    };
    // One coherent completed-domain view for sprite/mesh/ribbon adapters.
    // Borrow only until the NEXT accepted transaction/destruction. A dataset
    // row is NOT a stable particle ID;bindings/type/space remain caller-admitted.
    PopulationView populationView() {
        auto count=populationCount();
        return {mBuffers[0],mBuffers[1],count,mCapacity,mBytes/mCapacity,mPopulationTotalSpawned,mPopulationSequence};
    }
    bool populationViewCurrent(PopulationView const& view) {
        return populationReadiness()==PopulationStep::ACCEPTED&&view.sequence==mPopulationSequence
                &&view.current==mBuffers[0]&&view.initial==mBuffers[1]&&view.count==mPopulationAlive
                &&view.capacity==mCapacity&&view.strideBytes==mBytes/mCapacity
                &&view.totalSpawned==mPopulationTotalSpawned;
    }
    uint32_t populationTotalSpawned() const {requireThread();return mPopulationTotalSpawned;}
    uint64_t populationSequence() const {requireThread();return mPopulationSequence;}
    char const* populationReason() const {requireThread();return mPopulationReason;}
    void installCompaction(void const* shader, size_t shaderBytes) {
        requireThread();
        using namespace filament::backend;
        FILAMENT_CHECK_PRECONDITION(!mCompactionInstalled && shader && shaderBytes >= 20 && shaderBytes % 4 == 0)
                << "SOURCE_GPU_COMPACTION_INSTALL_INVALID";
        DescriptorSetLayout layout;
        layout.descriptors = utils::FixedCapacityVector<DescriptorSetLayoutDescriptor>::with_capacity(6);
        for (uint8_t i = 0; i < 6; ++i) layout.descriptors.push_back({
            .type = i == 3 ? DescriptorType::UNIFORM_BUFFER : DescriptorType::SHADER_STORAGE_BUFFER,
            .stageFlags = ShaderStageFlags::COMPUTE, .binding = i,
            .flags = DescriptorFlags::NONE, .count = 1 });
        mCompactLayout = mDriver.createDescriptorSetLayout(std::move(layout));
        mCounts = mDriver.createBufferObject(8, BufferObjectBinding::SHADER_STORAGE, BufferUsage::DYNAMIC);
        mInitialOutput = mDriver.createBufferObject(mBytes, BufferObjectBinding::SHADER_STORAGE, BufferUsage::DYNAMIC);
        mInitialBases[1]=mInitialOutput;
        Program program;
        program.shaderLanguage(ShaderLanguage::SPIRV).shader(ShaderStage::COMPUTE, shader, shaderBytes);
        mCompactProgram = mDriver.createProgram(std::move(program));
        // All descriptor bindings are immutable once created. Updating a set
        // referenced by pending Vulkan command buffers is not a buffer barrier:
        // it can retroactively change the source/output of accepted steps.
        // The two independent ping-pong pairs have exactly four combinations.
        for(uint8_t initial=0;initial<2;++initial)for(uint8_t current=0;current<2;++current) {
            uint8_t const index=current+2*initial;
            auto set=mDriver.createDescriptorSet(mCompactLayout);mCompactSets[index]=set;
            for(uint8_t i=0;i<6;++i) {
                Buffer buffer=i==0?mParticleBases[current]:i==1?mInitialBases[initial]:
                        i==2?mParticleBases[current^1u]:i==3?mBuffers[3]:
                        i==4?mCounts:mInitialBases[initial^1u];
                mDriver.updateDescriptorSetBuffer(set,i,buffer,0,i==3?INVOCATION_BYTES:i==4?8:mBytes);
            }
            if(initial)for(uint8_t stage=0;stage<2;++stage)createStageSet(stage,current,initial);
        }
        mCompactionInstalled = true;
    }
    void compactCurrent(uint32_t sourceCount) {
        requireThread();
        FILAMENT_CHECK_PRECONDITION(mCompactionInstalled && sourceCount <= mCapacity)
                << "SOURCE_GPU_COMPACTION_COUNT_INVALID";
        // Source invocation UBO must publish count and capacity. One tiny count
        // reset, no particle upload/readback, no program/buffer allocation.
        static uint32_t const zeroCounts[2] = {0, 0};
        mDriver.updateBufferObject(mCounts, filament::backend::BufferDescriptor(
                zeroCounts, sizeof(zeroCounts)), 0);
        if (sourceCount) {
            mDriver.bindDescriptorSet(mCompactSets[mCurrentParity+2*mInitialParity], 0, filament::backend::DescriptorSetOffsetArray{});
            mDriver.dispatchCompute(mCompactProgram, filament::math::uint3{(sourceCount + 63) / 64, 1, 1});
        }
        advanceOutputIntoCurrent();
        std::swap(mBuffers[1], mInitialOutput);
        mInitialParity^=1u;
    }
    Buffer countBuffer() const {
        requireThread();
        FILAMENT_CHECK_PRECONDITION(mCompactionInstalled) << "SOURCE_GPU_COMPACTION_NOT_INSTALLED";
        return mCounts;
    }
    void advanceOutputIntoCurrent() {
        requireThread();
        // Caller decides when source output becomes the next current state.
        // Swap handles, not particle bytes. Initial birth records remain intact.
        std::swap(mBuffers[0], mBuffers[2]);
        mCurrentParity^=1u;
    }
    void dispatch(uint8_t stage, uint32_t sourceCount) {
        requireThread();
        FILAMENT_CHECK_PRECONDITION(stage < 2 && sourceCount <= mCapacity)
                << "SOURCE_GPU_STAGE_OR_COUNT_INVALID";
        if (!sourceCount) return;
        // Caller owns source admission, field validity, invocation data and
        // lifecycle. This binding layer never invents defaults or alive counts.
        mDriver.bindDescriptorSet(mSets[stage][mCurrentParity+2*mInitialParity+4*mLinkedParity], 0, filament::backend::DescriptorSetOffsetArray{});
        mDriver.dispatchCompute(mPrograms[stage], filament::math::uint3{(sourceCount + 63) / 64, 1, 1});
    }
private:
    static void populationSeedCurrentDone(void*,size_t,void* user) {
        static_cast<SourceGpuBodyResources*>(user)->mPopulationPending.fetch_and(uint8_t(~8u),std::memory_order_release);
    }
    static void populationSeedInitialDone(void*,size_t,void* user) {
        static_cast<SourceGpuBodyResources*>(user)->mPopulationPending.fetch_and(uint8_t(~16u),std::memory_order_release);
    }
    static void populationBodyDone(void*,size_t,void* user) {
        static_cast<SourceGpuBodyResources*>(user)->mPopulationPending.fetch_and(uint8_t(~1u),std::memory_order_release);
    }
    static void populationCompactDone(void*,size_t,void* user) {
        static_cast<SourceGpuBodyResources*>(user)->mPopulationPending.fetch_and(uint8_t(~2u),std::memory_order_release);
    }
    static void populationCountDone(void*,size_t,void* user) {
        static_cast<SourceGpuBodyResources*>(user)->mPopulationPending.fetch_and(uint8_t(~4u),std::memory_order_release);
    }
    void createStageSet(uint8_t stage,uint8_t current,uint8_t initial,uint8_t linked=0) {
        auto set=mDriver.createDescriptorSet(mLayout);mSets[stage][current+2*initial+4*linked]=set;
        for(uint8_t i=0;i<mBindingCount;++i) {
            Buffer buffer=i==0?mParticleBases[current]:i==1?mInitialBases[initial]:
                    i==2?mParticleBases[current^1u]:mLinkedBinding&&i==mLinkedBinding?mLinkedBases[linked]:mBuffers[i];
            mDriver.updateDescriptorSetBuffer(set,i,buffer,0,bindingBytes(i));
        }
    }
    uint32_t bindingBytes(uint8_t binding) const noexcept {
        return binding == 3 ? INVOCATION_BYTES : binding == 4 ? sizeof(uint32_t) :
            mLinkedBinding&&binding==mLinkedBinding?mLinkedBytes:binding == 5 ? mExternalBytes : mBytes;
    }
    void requireThread() const {
        FILAMENT_CHECK_PRECONDITION(std::this_thread::get_id() == mThread)
                << "SOURCE_GPU_RESOURCE_THREAD_MISMATCH";
    }
    Driver& mDriver; // Existing Engine driver must outlive its SourceComponent resources.
    std::thread::id const mThread;
    uint32_t mCapacity, mBytes, mExternalBytes,mLinkedBytes;
    uint8_t const mLinkedBinding;
    uint8_t const mBindingCount;
    filament::backend::DescriptorSetLayoutHandle mLayout;
    filament::backend::DescriptorSetHandle mSets[2][8]{};
    Buffer mParticleBases[2],mInitialBases[2];
    Buffer mLinkedBases[2];
    uint8_t mCurrentParity=0,mInitialParity=0,mLinkedParity=0;
    filament::backend::ProgramHandle mPrograms[2];
    Buffer mBuffers[7]{};
    bool mCompactionInstalled = false;
    filament::backend::DescriptorSetLayoutHandle mCompactLayout;
    filament::backend::DescriptorSetHandle mCompactSets[4]{};
    filament::backend::ProgramHandle mCompactProgram;
    Buffer mCounts, mInitialOutput;
    std::vector<uint8_t> mPopulationSeed; // cold explicit source input only
    std::array<std::array<uint8_t,INVOCATION_BYTES>,2> mPopulationUploads{};
    std::array<uint32_t,2> mPopulationCounts{};
    std::atomic<uint8_t> mPopulationPending{0};
    uint64_t mPopulationSequence=0;
    uint32_t mPopulationAlive=0,mPopulationDispatched=0,mPopulationTotalSpawned=0;
    bool mPopulationSeeded=false,mPopulationAwaitingCount=false,mPopulationFault=false;
    char const* mPopulationReason="SOURCE_GPU_POPULATION_NOT_SEEDED";
};
} // namespace solum::vfx
