#pragma once
// Per-component authored-programme lifetime over the EXISTING typed GPU resource
// owner. No particle evaluator,renderer,world,spawn policy or simulation clock.
// Filament Engine must outlive this object;construct/advance/destroy on its owner
// thread. The cold producer owns source/hash/type admission before construction.
#include "SolumVfxSourceGpuResources.h"
#include "SolumVfxGpuResourceArena.h"
#include "details/Engine.h"
#include <atomic>
#include <cstring>
#include <memory>

namespace solum::vfx {
class GpuProgramme final {
public:
    enum class Step : uint8_t { ACCEPTED, UPLOAD_BACKPRESSURE, NUMERIC_FAULT };
    GpuProgramme(filament::Engine& engine,void const* initialize,size_t initializeBytes,
            void const* update,size_t updateBytes,uint32_t capacity,uint32_t fields,
            void const* explicitSeed,size_t seedBytes,bool vertexOutput=false,
            float initialOwnerX=0,float initialOwnerY=0,float initialOwnerZ=0,float const* initialInputs=nullptr,
            std::shared_ptr<GpuResourceArena> arena={},uint32_t const* resourceSlots=nullptr,
            SourceGpuBodyResources* linkedParticles=nullptr)
            : mEngine(engine),mThread(std::this_thread::get_id()),mVertexOutput(vertexOutput),
              mArena(std::move(arena)),mLinkedParticles(linkedParticles),
              mResources(checkedDriver(engine,vertexOutput),initialize,initializeBytes,
                    update,updateBytes,capacity,fields,vertexOutput
                    ?SourceGpuBodyResources::Profile::AUTHORED_HEALTH_VERTEX_V1
                    :SourceGpuBodyResources::Profile::AUTHORED_HEALTH_V1,
                    mArena?mArena->buffer(engine):SourceGpuBodyResources::Buffer{},mArena?mArena->bytes():0,
                    linkedBuffer(engine,linkedParticles),linkedParticles?linkedParticles->bytes():0) {
        FILAMENT_CHECK_PRECONDITION(bool(mArena)==bool(resourceSlots))
                <<"AUTHORED_GPU_EXTERNAL_RESOURCE_MAP_REQUIRED";
        if(mArena) {
            // The existing invocation allocation is480bytes;frame inputs use
            // bytes0..287. These immutable eight uint4 mappings fit its spare
            // tail and are copied ONCE into each existing async slot.
            static_assert(288+8*16<=SourceGpuBodyResources::INVOCATION_BYTES);
            for(auto& slot:mUploads)std::memcpy(slot.bytes.data()+288,resourceSlots,8*16);
        }
        FILAMENT_CHECK_PRECONDITION(explicitSeed && seedBytes==mResources.bytes())
                << "AUTHORED_GPU_SEED_LAYOUT_INVALID";
        FILAMENT_CHECK_PRECONDITION(std::isfinite(initialOwnerX)&&std::isfinite(initialOwnerY)&&std::isfinite(initialOwnerZ))
                << "AUTHORED_GPU_INITIAL_OWNER_INVALID";
        auto& d=driver();
        // Cold one-time synchronization permits caller-owned seed memory. No
        // borrowed temporary data survives construction. All initial lanes are
        // explicitly seeded before INITIALIZE,including its failure fallback.
        d.updateBufferObject(mResources.buffer(0),filament::backend::BufferDescriptor(explicitSeed,seedBytes),0);
        d.updateBufferObject(mResources.buffer(1),filament::backend::BufferDescriptor(explicitSeed,seedBytes),0);
        SourceGpuBodyResources::PopulationView linked{};
        if(mLinkedParticles)linked=mLinkedParticles->populationView();
        auto& first=mUploads[0];prepare(first,0,capacity,0,initialOwnerX,initialOwnerY,initialOwnerZ,initialInputs,
            mLinkedParticles?&linked:nullptr);
        upload(first);mResources.dispatch(0,capacity);
        d.readBufferSubData(mResources.buffer(4),0,sizeof(first.health),
                filament::backend::BufferDescriptor(&first.health,sizeof(first.health),healthDone,&first));
        drain();
        mFault=first.health;
        if(!mFault)mResources.advanceOutputIntoCurrent();
    }
    ~GpuProgramme() {requireThread();drain();}
    GpuProgramme(GpuProgramme const&)=delete;
    GpuProgramme& operator=(GpuProgramme const&)=delete;
    bool healthy() const {requireThread();return !mFault;}
    uint32_t faultMask() const {requireThread();return mFault;}
    uint64_t lastAcceptedSequence() const {requireThread();return mLastSequence;}
    Step readiness() {
        requireThread();mEngine.pumpMessageQueues();
        for(auto& slot:mUploads)if(!(slot.pending.load(std::memory_order_acquire)&2u))mFault|=slot.health;
        if(mFault)return Step::NUMERIC_FAULT;
        if(mLinkedParticles) {
            auto ready=mLinkedParticles->populationReadiness();
            if(ready==SourceGpuBodyResources::PopulationStep::BACKPRESSURE)return Step::UPLOAD_BACKPRESSURE;
            if(ready!=SourceGpuBodyResources::PopulationStep::ACCEPTED)return Step::NUMERIC_FAULT;
        }
        for(auto& slot:mUploads)if(slot.pending.load(std::memory_order_acquire)==0)return Step::ACCEPTED;
        return Step::UPLOAD_BACKPRESSURE;
    }
    Step advance(uint64_t sequence,uint32_t count,float delta,float x,float y,float z,float const* inputs=nullptr) {
        requireThread();
        FILAMENT_CHECK_PRECONDITION(sequence>mLastSequence && sequence<=UINT32_MAX
                && (count==0 || count==mResources.capacity() || (mLinkedParticles&&count<=mResources.capacity()))
                && std::isfinite(delta)&&delta>=0 && std::isfinite(x)&&std::isfinite(y)&&std::isfinite(z))
                << "AUTHORED_GPU_CURRENT_INPUT_INVALID";
        // Delivers already completed callbacks;no GPU wait or particle copy.
        auto ready=readiness();if(ready!=Step::ACCEPTED)return ready;
        Upload* available=nullptr;
        for(auto& slot:mUploads)if(slot.pending.load(std::memory_order_acquire)==0){available=&slot;break;}
        if(!available)return Step::UPLOAD_BACKPRESSURE; // caller retains frame/source,not silent clock advancement
        if(count==0){mLastSequence=sequence;return Step::ACCEPTED;}
        SourceGpuBodyResources::PopulationView linked{};
        if(mLinkedParticles) {
            linked=mLinkedParticles->populationView();
            mResources.bindLinkedParticles(linked.current,mLinkedParticles->bytes());
        }
        prepare(*available,uint32_t(sequence),count,delta,x,y,z,inputs,mLinkedParticles?&linked:nullptr);upload(*available);
        mResources.dispatch(1,count);
        driver().readBufferSubData(mResources.buffer(4),0,sizeof(available->health),
                filament::backend::BufferDescriptor(&available->health,sizeof(available->health),healthDone,available));
        mResources.advanceOutputIntoCurrent();mLastSequence=sequence;
        return Step::ACCEPTED;
    }
    // Native consumer borrows this GPU allocation only until next accepted
    // step/destruction;it must honor field layout and compute-to-consumer barriers.
    // Not a Java pointer/CPU state mirror or a successful visual receipt.
    SourceGpuBodyResources::Buffer currentBuffer() const {
        requireThread();FILAMENT_CHECK_PRECONDITION(!mFault)<<"AUTHORED_GPU_FAULTED_PORT";
        return mResources.buffer(0);
    }
    uint32_t bytes() const noexcept {return mResources.bytes();}
    uint32_t capacity() const noexcept {return mResources.capacity();}
    bool hasVertexOutput() const noexcept {return mVertexOutput;}
    filament::Engine& engine() const {requireThread();return mEngine;}
    // Cold diagnostics/lifecycle only. Steady-state advance never calls drain.
    void drain() {
        requireThread();driver().finish();mEngine.flushAndWait();mEngine.pumpMessageQueues();
        for(auto& slot:mUploads) {
            FILAMENT_CHECK_POSTCONDITION(slot.pending.load(std::memory_order_acquire)==0)
                    <<"AUTHORED_GPU_UPLOAD_CALLBACK_NOT_DRAINED";
            mFault|=slot.health;
        }
    }
private:
    static SourceGpuBodyResources::Buffer linkedBuffer(filament::Engine& engine,SourceGpuBodyResources* source) {
        if(!source)return {};
        FILAMENT_CHECK_PRECONDITION(source->usesDriver(filament::downcast(engine).getDriverApi()))
            <<"AUTHORED_GPU_LINKED_PARTICLE_FOREIGN_ENGINE";
        return source->populationView().current;
    }
    static SourceGpuBodyResources::Driver& checkedDriver(filament::Engine& engine,bool vertexOutput) {
        FILAMENT_CHECK_PRECONDITION(!vertexOutput||engine.getBackend()==filament::backend::Backend::VULKAN)
                <<"AUTHORED_VERTEX_PORT_BACKEND_UNSUPPORTED";
        return filament::downcast(engine).getDriverApi();
    }
    struct Upload {
        alignas(16) std::array<uint8_t,SourceGpuBodyResources::INVOCATION_BYTES> bytes{};
        std::atomic<uint8_t> pending{0};
        uint32_t health=0;
    };
    static void uploadDone(void*,size_t,void* user) {
        static_cast<Upload*>(user)->pending.fetch_and(uint8_t(~1u),std::memory_order_release);
    }
    static void healthDone(void*,size_t,void* user) {
        static_cast<Upload*>(user)->pending.fetch_and(uint8_t(~2u),std::memory_order_release);
    }
    static void prepare(Upload& slot,uint32_t sequence,uint32_t count,float delta,float x,float y,float z,float const* inputs,
            SourceGpuBodyResources::PopulationView const* linked=nullptr) {
        if(inputs)for(unsigned i=0;i<64;++i)FILAMENT_CHECK_PRECONDITION(std::isfinite(inputs[i]))
            <<"AUTHORED_GPU_FRAME_INPUT_NONFINITE";
        uint32_t header[4]={count,sequence,0,inputs?0xffffu:0u};float ownerDelta[4]={x,y,z,delta};
        std::memcpy(slot.bytes.data(),header,sizeof(header));
        std::memcpy(slot.bytes.data()+sizeof(header),ownerDelta,sizeof(ownerDelta));
        if(inputs)std::memcpy(slot.bytes.data()+32,inputs,64*sizeof(float));
        else std::memset(slot.bytes.data()+32,0,64*sizeof(float));
        // Tail does not overlap frame rows0..287 or resource mappings288..415.
        // Only coherent coarse metadata crosses CPU;all particle lanes stayGPU.
        uint32_t link[4]={linked?linked->count:0,linked?linked->strideBytes/16:0,linked?linked->capacity:0,linked?1u:0u};
        static_assert(464+sizeof(link)==SourceGpuBodyResources::INVOCATION_BYTES);
        std::memcpy(slot.bytes.data()+464,link,sizeof(link));
        slot.health=0;slot.pending.store(3,std::memory_order_release);
        // Snapshot belongs to this existing async upload slot until callback.
        // Missing input has zero validity,never an authoritative zero value.
    }
    void upload(Upload& slot) {
        driver().updateBufferObject(mResources.buffer(3),filament::backend::BufferDescriptor(
            slot.bytes.data(),slot.bytes.size(),uploadDone,&slot),0);
    }
    SourceGpuBodyResources::Driver& driver() {return filament::downcast(mEngine).getDriverApi();}
    void requireThread() const {
        FILAMENT_CHECK_PRECONDITION(std::this_thread::get_id()==mThread)<<"AUTHORED_GPU_OWNER_THREAD_MISMATCH";
    }
    filament::Engine& mEngine;
    std::thread::id const mThread;
    bool const mVertexOutput;
    // Declared before mResources: every stage descriptor and pending dispatch
    // is destroyed/drained before its lease can release the shared allocation.
    std::shared_ptr<GpuResourceArena> mArena;
    SourceGpuBodyResources* const mLinkedParticles; // borrowed;component destroys consumer before producer
    SourceGpuBodyResources mResources;
    std::array<Upload,3> mUploads;
    uint64_t mLastSequence=0;
    uint32_t mFault=0;
};
} // namespace solum::vfx
