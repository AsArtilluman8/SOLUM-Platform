// Diagnostic only: dispatch the supplied source-derived SPIR-V through the
// existing Filament driver. Not a second device/renderer or production pool.
#include "details/Engine.h"
#include <backend/Program.h>
#include <backend/BufferDescriptor.h>
#include <jni.h>
#include <vector>
#include <cstring>
#include <cstdint>
#include <memory>
#include "vfx/SolumVfxSourceGpuResources.h"
#include "vfx/SolumVfxGpuProgramme.h"
#include "vfx/SolumVfxGpuVertexPort.h"
#include <filament/IndexBuffer.h>
#include <filament/RenderableManager.h>
#include <filament/MaterialInstance.h>
#include <utils/EntityManager.h>

using namespace filament;
using namespace filament::backend;

struct ResidentSourceBody {
    Engine* engine;
    bool initialSeeded = false;
    bool currentReady = false;
    bool failed = false;
    bool authored = false;
    bool population = false; // one dispatch writer per diagnostic handle
    std::array<uint8_t,solum::vfx::SourceGpuBodyResources::INVOCATION_BYTES> lastInvocation{};
    std::vector<uint32_t> compactionSpirv;
    solum::vfx::SourceGpuBodyResources resources;
    ResidentSourceBody(Engine* owner, void const* spawn, size_t spawnBytes,
            void const* update, size_t updateBytes, uint32_t count, uint32_t fields, bool isAuthored = false)
            : engine(owner), authored(isAuthored), resources(downcast(*owner).getDriverApi(),spawn,spawnBytes,
                    update,updateBytes,count,fields,isAuthored ?
                    solum::vfx::SourceGpuBodyResources::Profile::AUTHORED_HEALTH_V1 :
                    solum::vfx::SourceGpuBodyResources::Profile::SOURCE) {}
};

extern "C" JNIEXPORT jlong JNICALL
Java_com_google_android_filament_SolumVfxComputeProbe_prepareSpawnInfo(JNIEnv* env,jclass,
        jintArray counts,jfloatArray timing,jintArray groups,jint state,jint maximum) {
    if(!counts||!timing||!groups||maximum<=0||state<0||state>4) {
        env->ThrowNew(env->FindClass("java/lang/IllegalArgumentException"),"SOURCE_GPU_SPAWN_PACKET_INVALID");return 0;
    }
    jsize const size=env->GetArrayLength(counts);
    if(size>64||env->GetArrayLength(timing)!=size*2||env->GetArrayLength(groups)!=size) {
        env->ThrowNew(env->FindClass("java/lang/IllegalArgumentException"),"SOURCE_GPU_SPAWN_PACKET_SIZE");return 0;
    }
    std::vector<jint> c(size),g(size);std::vector<jfloat> t(size*2);
    env->GetIntArrayRegion(counts,0,size,c.data());env->GetIntArrayRegion(groups,0,size,g.data());
    env->GetFloatArrayRegion(timing,0,size*2,t.data());if(env->ExceptionCheck())return 0;
    std::vector<solum::vfx::SourceGpuSpawnInfo> source(size);
    for(int i=0;i<size;i++) {
        if(state==0&&(c[i]<0||(c[i]>0&&(!std::isfinite(t[i*2])||!std::isfinite(t[i*2+1]))))) {
            env->ThrowNew(env->FindClass("java/lang/IllegalArgumentException"),"SOURCE_GPU_SPAWN_PACKET_DOMAIN");return 0;
        }
        source[i]={c[i],t[i*2],t[i*2+1],g[i]};
    }
    solum::vfx::SourceGpuSpawnParameters packet;
    packet.prepare(source.data(),source.size(),state,maximum);
    // Diagnostic native result for assertions, not a per-frame heap API.
    auto* copy=new solum::vfx::SourceGpuSpawnParameters(packet);
    return reinterpret_cast<jlong>(copy);
}

extern "C" JNIEXPORT jbyteArray JNICALL
Java_com_google_android_filament_SolumVfxComputeProbe_takeSpawnInfo(JNIEnv* env,jclass,jlong handle) {
    auto* packet=reinterpret_cast<solum::vfx::SourceGpuSpawnParameters*>(handle);
    if(!packet)return nullptr;
    static_assert(sizeof(solum::vfx::SourceGpuSpawnParameters)==168);
    jbyteArray result=env->NewByteArray(sizeof(*packet));
    if(result)env->SetByteArrayRegion(result,0,sizeof(*packet),reinterpret_cast<jbyte const*>(packet));
    delete packet;return result;
}

static jlong openBody(JNIEnv* env,jlong nativeEngine,jbyteArray spawn,jbyteArray update,
        jint count,jint fields,bool authored) {
    if (!nativeEngine || !spawn || !update || count <= 0 || count > 4096 || fields <= 0 || fields > 256) {
        env->ThrowNew(env->FindClass("java/lang/IllegalArgumentException"),"SOURCE_GPU_RESIDENT_INPUT_INVALID");return 0;
    }
    jsize const a=env->GetArrayLength(spawn),b=env->GetArrayLength(update);
    if (a<20 || b<20 || a%4 || b%4) {
        env->ThrowNew(env->FindClass("java/lang/IllegalArgumentException"),"SOURCE_GPU_RESIDENT_SPIRV_SIZE");return 0;
    }
    std::vector<uint32_t> first(a/4),second(b/4);
    env->GetByteArrayRegion(spawn,0,a,reinterpret_cast<jbyte*>(first.data()));
    env->GetByteArrayRegion(update,0,b,reinterpret_cast<jbyte*>(second.data()));
    if (env->ExceptionCheck())return 0;
    if (first[0]!=0x07230203u || second[0]!=0x07230203u) {
        env->ThrowNew(env->FindClass("java/lang/IllegalArgumentException"),"SOURCE_GPU_RESIDENT_SPIRV_MAGIC");return 0;
    }
    auto* owner=reinterpret_cast<Engine*>(nativeEngine);
    if(owner->getBackend()!=Backend::VULKAN) {
        env->ThrowNew(env->FindClass("java/lang/IllegalArgumentException"),"SOURCE_GPU_RESIDENT_BACKEND");return 0;
    }
    return reinterpret_cast<jlong>(new ResidentSourceBody(owner,first.data(),a,second.data(),b,count,fields,authored));
}

extern "C" JNIEXPORT jlong JNICALL
Java_com_google_android_filament_SolumVfxComputeProbe_open(JNIEnv* env,jclass,
        jlong nativeEngine,jbyteArray spawn,jbyteArray update,jint count,jint fields) {
    return openBody(env,nativeEngine,spawn,update,count,fields,false);
}

// Explicit diagnostic entry,not product admission of arbitrary compiled code.
extern "C" JNIEXPORT jlong JNICALL
Java_com_google_android_filament_SolumVfxComputeProbe_openAuthored(JNIEnv* env,jclass,
        jlong nativeEngine,jbyteArray spawn,jbyteArray update,jint count,jint fields) {
    return openBody(env,nativeEngine,spawn,update,count,fields,true);
}

extern "C" JNIEXPORT jbyteArray JNICALL
Java_com_google_android_filament_SolumVfxComputeProbe_executeResident(JNIEnv* env,jclass,
        jlong handle,jbyteArray current,jbyteArray initial,jbyteArray invocation,jint stage,jint count) {
    auto* body=reinterpret_cast<ResidentSourceBody*>(handle);
    if(!body || body->failed || body->population || !current || !initial || !invocation || stage<0 || stage>1 || count<=0 ||
            static_cast<uint32_t>(count)>body->resources.capacity() ||
            env->GetArrayLength(current)!=body->resources.bytes() ||
            env->GetArrayLength(initial)!=body->resources.bytes() ||
            (env->GetArrayLength(invocation)!=288 && env->GetArrayLength(invocation)!=480)) {
        env->ThrowNew(env->FindClass("java/lang/IllegalArgumentException"),"SOURCE_GPU_RESIDENT_BUFFER_CONTRACT");return nullptr;
    }
    if(stage==1&&!body->currentReady) {
        env->ThrowNew(env->FindClass("java/lang/IllegalArgumentException"),"SOURCE_GPU_UPDATE_BEFORE_SPAWN");return nullptr;
    }
    if(body->authored && stage==0 && body->currentReady) {
        env->ThrowNew(env->FindClass("java/lang/IllegalArgumentException"),"AUTHORED_GPU_REINITIALIZE_REQUIRES_NEW_OWNER");return nullptr;
    }
    uint32_t const bytes=body->resources.bytes();
    uint32_t const uniformBytes=env->GetArrayLength(invocation);
    bool const seedCurrent=stage==0&&!body->currentReady;
    std::vector<uint8_t> input(seedCurrent?bytes:0),snapshot(!body->initialSeeded?bytes:0),uniform(uniformBytes),output(bytes,0xcd);
    if(seedCurrent)env->GetByteArrayRegion(current,0,bytes,reinterpret_cast<jbyte*>(input.data()));
    if(!snapshot.empty())env->GetByteArrayRegion(initial,0,bytes,reinterpret_cast<jbyte*>(snapshot.data()));
    env->GetByteArrayRegion(invocation,0,uniformBytes,reinterpret_cast<jbyte*>(uniform.data()));
    if(env->ExceptionCheck())return nullptr;
    uint32_t declaredCount;memcpy(&declaredCount,uniform.data(),sizeof(declaredCount));
    if(declaredCount!=static_cast<uint32_t>(count)) {
        env->ThrowNew(env->FindClass("java/lang/IllegalArgumentException"),"SOURCE_GPU_INVOCATION_COUNT_MISMATCH");return nullptr;
    }
    auto& driver=downcast(*body->engine).getDriverApi();
    if(seedCurrent) {
        driver.updateBufferObject(body->resources.buffer(0),BufferDescriptor(input.data(),bytes),0);
        body->initialSeeded=false;
    }
    if(!snapshot.empty()) {
        // Initial snapshot CPU upload is confined to this diagnostic fixture.
        // Runtime birth capture/compaction is a separate unimplemented producer.
        driver.updateBufferObject(body->resources.buffer(1),BufferDescriptor(snapshot.data(),bytes),0);
        body->initialSeeded=stage==1;
    }
    driver.updateBufferObject(body->resources.buffer(3),BufferDescriptor(uniform.data(),uniformBytes),0);
    std::copy(uniform.begin(),uniform.end(),body->lastInvocation.begin());
    body->resources.dispatch(stage,count);
    driver.readBufferSubData(body->resources.buffer(2),0,bytes,BufferDescriptor(output.data(),bytes));
    uint32_t fault = 0;
    if(body->authored)driver.readBufferSubData(body->resources.buffer(4),0,sizeof(fault),BufferDescriptor(&fault,sizeof(fault)));
    driver.finish();body->engine->flushAndWait();body->engine->pumpMessageQueues();
    if(fault) {
        // Diagnostic all-or-nothing publication: no handle swap or frame result.
        // GPU initial lanes may be partly written;quarantine,never continue.
        body->failed=true;
        env->ThrowNew(env->FindClass("java/lang/IllegalStateException"),"AUTHORED_GPU_NONFINITE_OUTPUT_QUARANTINED");return nullptr;
    }
    body->resources.advanceOutputIntoCurrent();
    body->currentReady=true;
    if(body->authored && stage==0)body->initialSeeded=true; // GPU INITIALIZE owns snapshot,never overwrite from CPU.
    jbyteArray result=env->NewByteArray(bytes);
    if(result)env->SetByteArrayRegion(result,0,bytes,reinterpret_cast<jbyte const*>(output.data()));
    return result;
}

extern "C" JNIEXPORT void JNICALL
Java_com_google_android_filament_SolumVfxComputeProbe_compactResident(JNIEnv* env,jclass,
        jlong handle,jbyteArray shader,jint count,jbyteArray output) {
    auto* body=reinterpret_cast<ResidentSourceBody*>(handle);
    if(!body || body->failed || body->authored || body->population || !body->currentReady || !body->initialSeeded || !shader || !output || count<=0 ||
            static_cast<uint32_t>(count)>body->resources.capacity() ||
            env->GetArrayLength(output)!=static_cast<jsize>(8+2*body->resources.bytes())) {
        env->ThrowNew(env->FindClass("java/lang/IllegalArgumentException"),"SOURCE_GPU_COMPACTION_FIXTURE_INPUT_INVALID");return;
    }
    jsize const shaderBytes=env->GetArrayLength(shader);
    if(shaderBytes<20 || shaderBytes%4) {
        env->ThrowNew(env->FindClass("java/lang/IllegalArgumentException"),"SOURCE_GPU_COMPACTION_SPIRV_SIZE");return;
    }
    std::vector<uint32_t> spirv(shaderBytes/4);
    env->GetByteArrayRegion(shader,0,shaderBytes,reinterpret_cast<jbyte*>(spirv.data()));
    if(env->ExceptionCheck())return;
    if(spirv[0]!=0x07230203u) {
        env->ThrowNew(env->FindClass("java/lang/IllegalArgumentException"),"SOURCE_GPU_COMPACTION_SPIRV_MAGIC");return;
    }
    if(body->compactionSpirv.empty()) {
        body->resources.installCompaction(spirv.data(),shaderBytes);
        body->compactionSpirv=std::move(spirv);
    } else if(body->compactionSpirv!=spirv) {
        env->ThrowNew(env->FindClass("java/lang/IllegalArgumentException"),"SOURCE_GPU_COMPACTION_PROGRAM_CHANGED");return;
    }
    auto& driver=downcast(*body->engine).getDriverApi();
    // Separate physical pass, separate invocation meaning. Source body lane.w
    // is TotalSpawnedParticles; compaction lane.w is resource capacity. Never
    // borrow a large UID base as an accidental capacity guard.
    auto compactInvocation=body->lastInvocation;
    uint32_t const compactCount=uint32_t(count),capacity=body->resources.capacity();
    uint32_t lastCount;memcpy(&lastCount,compactInvocation.data(),sizeof(lastCount));
    if(lastCount!=compactCount) {
        env->ThrowNew(env->FindClass("java/lang/IllegalArgumentException"),"SOURCE_GPU_COMPACTION_BODY_COUNT_MISMATCH");return;
    }
    memcpy(compactInvocation.data()+12,&capacity,sizeof(capacity));
    driver.updateBufferObject(body->resources.buffer(3),BufferDescriptor(compactInvocation.data(),compactInvocation.size()),0);
    body->resources.compactCurrent(count);
    uint32_t const bytes=body->resources.bytes();std::vector<uint8_t> data(8+2*bytes,0xcd);
    driver.readBufferSubData(body->resources.countBuffer(),0,8,BufferDescriptor(data.data(),8));
    driver.readBufferSubData(body->resources.buffer(0),0,bytes,BufferDescriptor(data.data()+8,bytes));
    driver.readBufferSubData(body->resources.buffer(1),0,bytes,BufferDescriptor(data.data()+8+bytes,bytes));
    driver.finish();body->engine->flushAndWait();body->engine->pumpMessageQueues();
    env->SetByteArrayRegion(output,0,data.size(),reinterpret_cast<jbyte const*>(data.data()));
}

extern "C" JNIEXPORT void JNICALL
Java_com_google_android_filament_SolumVfxComputeProbe_close(JNIEnv*,jclass,jlong handle) {
    auto* body=reinterpret_cast<ResidentSourceBody*>(handle);
    if (!body)return;
    Engine* owner=body->engine;
    // Population upload/count callbacks borrow the resource owner,not Java
    // memory. Complete them BEFORE releasing it,also on a failed test path.
    downcast(*owner).getDriverApi().finish();owner->flushAndWait();owner->pumpMessageQueues();
    delete body;owner->flushAndWait();
}

// Bounded transport exercises the product population transaction. Particle
// readbacks below are diagnostic only;the transaction itself reads eight count
// bytes asynchronously and never uploads a particle after the cold seed.
extern "C" JNIEXPORT void JNICALL
Java_com_google_android_filament_SolumVfxComputeProbe_startPopulation(JNIEnv* env,jclass,
        jlong handle,jbyteArray shader,jbyteArray seed) {
    auto* body=reinterpret_cast<ResidentSourceBody*>(handle);
    if(!body||body->authored||body->currentReady||body->population||!shader||!seed||env->GetArrayLength(seed)!=body->resources.bytes()) {
        env->ThrowNew(env->FindClass("java/lang/IllegalArgumentException"),"SOURCE_POPULATION_START_INPUT");return;
    }
    auto n=env->GetArrayLength(shader);
    if(n<20||n%4){env->ThrowNew(env->FindClass("java/lang/IllegalArgumentException"),"SOURCE_POPULATION_COMPACTION_SIZE");return;}
    std::vector<uint32_t> spirv(n/4);std::vector<uint8_t> bytes(body->resources.bytes());
    env->GetByteArrayRegion(shader,0,n,reinterpret_cast<jbyte*>(spirv.data()));
    env->GetByteArrayRegion(seed,0,bytes.size(),reinterpret_cast<jbyte*>(bytes.data()));
    if(env->ExceptionCheck())return;
    if(spirv[0]!=0x07230203u){env->ThrowNew(env->FindClass("java/lang/IllegalArgumentException"),"SOURCE_POPULATION_COMPACTION_MAGIC");return;}
    body->resources.installCompaction(spirv.data(),n);
    body->resources.seedPopulation(bytes.data(),bytes.size());
    body->population=true;
    auto& driver=downcast(*body->engine).getDriverApi();
    driver.finish();body->engine->flushAndWait();body->engine->pumpMessageQueues();
    body->resources.populationReadiness(); // cold seed storage may now release
}
extern "C" JNIEXPORT jint JNICALL
Java_com_google_android_filament_SolumVfxComputeProbe_advancePopulation(JNIEnv* env,jclass,
        jlong handle,jlong sequence,jint tick,jint state,jbyteArray spawn,jbyteArray frame,jfloatArray previous) {
    auto* body=reinterpret_cast<ResidentSourceBody*>(handle);
    if(!body||body->authored||!body->population||sequence<=0||!spawn||!frame||!previous
            ||env->GetArrayLength(spawn)!=sizeof(solum::vfx::SourceGpuSpawnParameters)
            ||env->GetArrayLength(frame)!=288||env->GetArrayLength(previous)!=3) {
        env->ThrowNew(env->FindClass("java/lang/IllegalArgumentException"),"SOURCE_POPULATION_STEP_INPUT");return -1;
    }
    solum::vfx::SourceGpuSpawnParameters packet;std::array<uint8_t,288> inputs;float owner[3];
    env->GetByteArrayRegion(spawn,0,sizeof(packet),reinterpret_cast<jbyte*>(&packet));
    env->GetByteArrayRegion(frame,0,inputs.size(),reinterpret_cast<jbyte*>(inputs.data()));
    env->GetFloatArrayRegion(previous,0,3,owner);if(env->ExceptionCheck())return -1;
    body->engine->pumpMessageQueues();
    using R=solum::vfx::SourceGpuBodyResources;
    bool hadView=body->resources.populationReadiness()==R::PopulationStep::ACCEPTED;
    R::PopulationView before{};if(hadView)before=body->resources.populationView();
    auto result=body->resources.advancePopulation(uint64_t(sequence),uint32_t(tick),state,
            packet,inputs.data(),inputs.size(),owner);
    if(hadView&&result==R::PopulationStep::ACCEPTED&&body->resources.populationViewCurrent(before)) {
        env->ThrowNew(env->FindClass("java/lang/IllegalStateException"),"SOURCE_POPULATION_STALE_RENDER_VIEW_ACCEPTED");return -1;
    }
    return jint(result);
}
extern "C" JNIEXPORT jbyteArray JNICALL
Java_com_google_android_filament_SolumVfxComputeProbe_snapshotPopulation(JNIEnv* env,jclass,jlong handle) {
    auto* body=reinterpret_cast<ResidentSourceBody*>(handle);
    if(!body||body->authored||!body->population){env->ThrowNew(env->FindClass("java/lang/IllegalArgumentException"),"SOURCE_POPULATION_SNAPSHOT_INPUT");return nullptr;}
    auto& driver=downcast(*body->engine).getDriverApi();
    driver.finish();body->engine->flushAndWait();body->engine->pumpMessageQueues();
    using Step=solum::vfx::SourceGpuBodyResources::PopulationStep;
    if(body->resources.populationReadiness()!=Step::ACCEPTED) {
        env->ThrowNew(env->FindClass("java/lang/IllegalStateException"),"SOURCE_POPULATION_COUNT_OR_OVERFLOW_FAULT");return nullptr;
    }
    auto view=body->resources.populationView();
    uint32_t const size=view.capacity*view.strideBytes;std::vector<uint8_t> data(16+2*size);
    uint32_t header[4]={view.count,view.totalSpawned,uint32_t(view.sequence),0};
    std::array<uint32_t,2> gpuCounts{};
    driver.readBufferSubData(body->resources.countBuffer(),0,sizeof(gpuCounts),BufferDescriptor(gpuCounts.data(),sizeof(gpuCounts)));
    driver.readBufferSubData(view.current,0,size,BufferDescriptor(data.data()+16,size));
    driver.readBufferSubData(view.initial,0,size,BufferDescriptor(data.data()+16+size,size));
    driver.finish();body->engine->flushAndWait();body->engine->pumpMessageQueues();
    if(gpuCounts[0]!=view.count||gpuCounts[1]||!body->resources.populationViewCurrent(view)) {
        env->ThrowNew(env->FindClass("java/lang/IllegalStateException"),"SOURCE_POPULATION_RENDER_VIEW_COUNT_MISMATCH");return nullptr;
    }
    header[3]=gpuCounts[0];std::memcpy(data.data(),header,sizeof(header));
    auto out=env->NewByteArray(data.size());if(out)env->SetByteArrayRegion(out,0,data.size(),reinterpret_cast<jbyte*>(data.data()));
    return out;
}
extern "C" JNIEXPORT jstring JNICALL
Java_com_google_android_filament_SolumVfxComputeProbe_populationReason(JNIEnv* env,jclass,jlong handle) {
    auto* body=reinterpret_cast<ResidentSourceBody*>(handle);
    if(!body||!body->population)return env->NewStringUTF("SOURCE_POPULATION_HANDLE_UNAVAILABLE");
    return env->NewStringUTF(body->resources.populationReason());
}

// Diagnostic transport only;all steady-state resource/upload/lifetime logic
// below is the product C++ GpuProgramme owner,not this fixture bridge.
struct ProgrammeFixture {
    Engine* engine;
    uint32_t capacity;
    std::array<uint16_t,3> indices{0,1,2};
    solum::vfx::GpuProgramme programme;
    std::unique_ptr<solum::vfx::GpuVertexPositionPort> vertexPort;
    IndexBuffer* indexBuffer=nullptr;
    utils::Entity entity;
    ProgrammeFixture(Engine& owner,void const* init,size_t a,void const* update,size_t b,
            uint32_t count,uint32_t fields,void const* seed,size_t bytes,int positionField=-1,
            solum::vfx::SourceGpuBodyResources* linked=nullptr)
            :engine(&owner),capacity(count),programme(owner,init,a,update,b,count,fields,seed,bytes,
                positionField>=0,0,0,0,nullptr,{},nullptr,linked) {
        if(positionField>=0)vertexPort=std::make_unique<solum::vfx::GpuVertexPositionPort>(programme,fields,uint32_t(positionField));
    }
    ~ProgrammeFixture() {
        if(entity) {engine->destroy(entity);utils::EntityManager::get().destroy(entity);}
        if(indexBuffer)engine->destroy(indexBuffer);
        // vertexPort destroyed before programme;programme drains while indices
        // and seed-independent upload slots are still alive. Scene removed by caller.
    }
};
static jlong openProgrammeFixture(JNIEnv* env,jlong nativeEngine,jbyteArray initialize,
        jbyteArray update,jbyteArray seed,jint count,jint fields,int positionField,
        solum::vfx::SourceGpuBodyResources* linked=nullptr) {
    if(!nativeEngine||!initialize||!update||!seed||count<1||count>4096||fields<1||fields>256
            ||env->GetArrayLength(seed)!=count*fields*16
            ||(positionField>=0&&positionField>=fields)) {
        env->ThrowNew(env->FindClass("java/lang/IllegalArgumentException"),"PROGRAMME_FIXTURE_INPUT");return 0;
    }
    auto a=env->GetArrayLength(initialize),b=env->GetArrayLength(update);
    if(a<20||b<20||a%4||b%4) {
        env->ThrowNew(env->FindClass("java/lang/IllegalArgumentException"),"PROGRAMME_FIXTURE_SPIRV_SIZE");return 0;
    }
    std::vector<uint32_t> first(a/4),second(b/4),values(count*fields*4);
    env->GetByteArrayRegion(initialize,0,a,reinterpret_cast<jbyte*>(first.data()));
    env->GetByteArrayRegion(update,0,b,reinterpret_cast<jbyte*>(second.data()));
    env->GetByteArrayRegion(seed,0,count*fields*16,reinterpret_cast<jbyte*>(values.data()));
    if(env->ExceptionCheck())return 0;
    auto* owner=reinterpret_cast<Engine*>(nativeEngine);
    if(owner->getBackend()!=Backend::VULKAN||first[0]!=0x07230203u||second[0]!=0x07230203u) {
        env->ThrowNew(env->FindClass("java/lang/IllegalArgumentException"),"PROGRAMME_FIXTURE_BACKEND_OR_MAGIC");return 0;
    }
    return reinterpret_cast<jlong>(new ProgrammeFixture(*owner,first.data(),a,second.data(),b,count,fields,values.data(),values.size()*4,positionField,linked));
}
extern "C" JNIEXPORT jlong JNICALL
Java_com_google_android_filament_SolumVfxComputeProbe_openLinkedProgramme(JNIEnv* env,jclass,
        jlong sourceHandle,jbyteArray initialize,jbyteArray update,jbyteArray seed,jint count,jint fields,jint positionField) {
    auto* source=reinterpret_cast<ResidentSourceBody*>(sourceHandle);
    if(!source||!source->population||source->failed||
            source->resources.populationReadiness()!=solum::vfx::SourceGpuBodyResources::PopulationStep::ACCEPTED) {
        env->ThrowNew(env->FindClass("java/lang/IllegalStateException"),"PROGRAMME_LINKED_SOURCE_NOT_READY");return 0;
    }
    // Fixture caller closes consumer BEFORE producer. The factory is not
    // ordinary component/source-cache admission or sprite/ribbon construction.
    return openProgrammeFixture(env,reinterpret_cast<jlong>(source->engine),initialize,update,seed,
        count,fields,positionField,&source->resources);
}
extern "C" JNIEXPORT jlong JNICALL
Java_com_google_android_filament_SolumVfxComputeProbe_openProgramme(JNIEnv* env,jclass,
        jlong nativeEngine,jbyteArray initialize,jbyteArray update,jbyteArray seed,jint count,jint fields) {
    return openProgrammeFixture(env,nativeEngine,initialize,update,seed,count,fields,-1);
}
// Explicit diagnostic typed position fixture,not product permission to execute
// arbitrary supplied shaders. Product source/compiler admission stays mandatory.
extern "C" JNIEXPORT jlong JNICALL
Java_com_google_android_filament_SolumVfxComputeProbe_openVertexProgramme(JNIEnv* env,jclass,
        jlong nativeEngine,jbyteArray initialize,jbyteArray update,jbyteArray seed,jint count,jint fields,jint positionField) {
    if(positionField<0) {
        env->ThrowNew(env->FindClass("java/lang/IllegalArgumentException"),"PROGRAMME_POSITION_FIELD_INVALID");return 0;
    }
    return openProgrammeFixture(env,nativeEngine,initialize,update,seed,count,fields,positionField);
}
extern "C" JNIEXPORT jint JNICALL
Java_com_google_android_filament_SolumVfxComputeProbe_attachProgrammeTriangle(JNIEnv* env,jclass,jlong handle,jlong material) {
    auto* body=reinterpret_cast<ProgrammeFixture*>(handle);
    if(!body||!body->vertexPort||!material||body->capacity!=3||body->entity) {
        env->ThrowNew(env->FindClass("java/lang/IllegalArgumentException"),"PROGRAMME_RENDER_FIXTURE_INPUT");return 0;
    }
    body->vertexPort->bindCurrent();
    body->indexBuffer=IndexBuffer::Builder().indexCount(3).bufferType(IndexBuffer::IndexType::USHORT).build(*body->engine);
    body->indexBuffer->setBuffer(*body->engine,BufferDescriptor(body->indices.data(),sizeof(body->indices)));
    body->entity=utils::EntityManager::get().create();
    RenderableManager::Builder(1).geometry(0,RenderableManager::PrimitiveType::TRIANGLES,
            body->vertexPort->vertices(),body->indexBuffer)
        .material(0,reinterpret_cast<MaterialInstance*>(material))
        .boundingBox({{0,0,0},{10,10,10}}).culling(false).castShadows(false).receiveShadows(false)
        .build(*body->engine,body->entity);
    return utils::Entity::smuggle(body->entity);
}
extern "C" JNIEXPORT jint JNICALL
Java_com_google_android_filament_SolumVfxComputeProbe_advanceProgramme(JNIEnv* env,jclass,
        jlong handle,jlong sequence,jint count,jfloat delta) {
    auto* body=reinterpret_cast<ProgrammeFixture*>(handle);
    if(!body||sequence<=0||sequence>UINT32_MAX||uint64_t(sequence)<=body->programme.lastAcceptedSequence()
            ||(count!=0&&uint32_t(count)!=body->capacity)||!std::isfinite(delta)||delta<0) {
        env->ThrowNew(env->FindClass("java/lang/IllegalArgumentException"),"PROGRAMME_FIXTURE_STEP_INPUT");return -1;
    }
    auto const status=body->programme.advance(sequence,count,delta,0,0,0);
    if(status==solum::vfx::GpuProgramme::Step::ACCEPTED&&body->vertexPort)body->vertexPort->bindCurrent();
    return int(status);
}
extern "C" JNIEXPORT jbyteArray JNICALL
Java_com_google_android_filament_SolumVfxComputeProbe_snapshotProgramme(JNIEnv* env,jclass,jlong handle) {
    auto* body=reinterpret_cast<ProgrammeFixture*>(handle);
    if(!body)return nullptr;
    body->programme.drain();
    if(!body->programme.healthy()) {
        env->ThrowNew(env->FindClass("java/lang/IllegalStateException"),"PROGRAMME_NUMERIC_FAULT_QUARANTINED");return nullptr;
    }
    std::vector<uint8_t> output(body->programme.bytes());auto& driver=downcast(*body->engine).getDriverApi();
    driver.readBufferSubData(body->programme.currentBuffer(),0,output.size(),BufferDescriptor(output.data(),output.size()));
    driver.finish();body->engine->flushAndWait();body->engine->pumpMessageQueues();
    jbyteArray result=env->NewByteArray(output.size());
    if(result)env->SetByteArrayRegion(result,0,output.size(),reinterpret_cast<jbyte const*>(output.data()));
    return result;
}
extern "C" JNIEXPORT void JNICALL
Java_com_google_android_filament_SolumVfxComputeProbe_closeProgramme(JNIEnv*,jclass,jlong handle) {
    auto* body=reinterpret_cast<ProgrammeFixture*>(handle);if(!body)return;
    auto* engine=body->engine;delete body;engine->flushAndWait();engine->pumpMessageQueues();
}
