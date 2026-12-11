// Product JNI lifecycle adapter,not another simulator/clock/renderer. Compiles
// with the SAME opted-in Filament JNI backend that creates the borrowed Engine.
#include "SolumVfxGpuVertexPort.h"
#include "SolumVfxParticleMeshDomain.h"
#include <filament/IndexBuffer.h>
#include <filament/RenderableManager.h>
#include <filament/MaterialInstance.h>
#include <filament/Material.h>
#include "details/Material.h"
#include <utils/EntityManager.h>
#include <jni.h>
#include <memory>
#include <stdexcept>
#include <cstring>

namespace {
#if defined(SOLUM_VFX_OPT_IN_VERTEX_BACKEND) && SOLUM_VFX_OPT_IN_VERTEX_BACKEND == 1
constexpr bool PAIRED_VERTEX_BACKEND=true;
#else
constexpr bool PAIRED_VERTEX_BACKEND=false;
#endif
using namespace filament;
using namespace filament::backend;
void need(bool ok,char const* reason){if(!ok)throw std::invalid_argument(reason);}
void report(JNIEnv* env,std::exception const& error) {
    if(!env->ExceptionCheck())env->ThrowNew(env->FindClass("java/lang/IllegalArgumentException"),error.what());
}
constexpr VertexAttribute SEMANTICS[]={VertexAttribute::POSITION,VertexAttribute::UV0,VertexAttribute::UV1,
    VertexAttribute::COLOR,VertexAttribute::TANGENTS,VertexAttribute::CUSTOM0,VertexAttribute::CUSTOM1,
    VertexAttribute::CUSTOM2,VertexAttribute::CUSTOM3,VertexAttribute::CUSTOM4,VertexAttribute::CUSTOM5,
    VertexAttribute::CUSTOM6,VertexAttribute::CUSTOM7};
struct SourcePopulation {
    Engine& engine;
    std::thread::id thread=std::this_thread::get_id();
    solum::vfx::SourceGpuBodyResources resources;
    SourcePopulation(Engine& owner,std::vector<uint32_t> const& spawn,std::vector<uint32_t> const& update,
            std::vector<uint32_t> const& compact,std::vector<uint32_t> const& seed,uint32_t capacity,uint32_t fields)
            :engine(owner),resources(downcast(owner).getDriverApi(),spawn.data(),spawn.size()*4,
                update.data(),update.size()*4,capacity,fields) {
        try {
            resources.installCompaction(compact.data(),compact.size()*4);
            resources.seedPopulation(seed.data(),seed.size()*4);
            drain();
            need(resources.populationReadiness()==solum::vfx::SourceGpuBodyResources::PopulationStep::ACCEPTED,
                "STAGE_SOURCE_INITIALIZE_REJECTED");
        }catch(...){drain();throw;}
    }
    void requireThread() const {need(thread==std::this_thread::get_id(),"STAGE_SOURCE_NATIVE_OWNER_THREAD");}
    void drain(){downcast(engine).getDriverApi().finish();engine.flushAndWait();engine.pumpMessageQueues();}
    ~SourcePopulation(){requireThread();drain();} // pending callbacks must finish BEFORE resources destruction
};
struct SourceHandle {std::shared_ptr<SourcePopulation> source;};
SourceHandle& sourceHandle(jlong handle) {
    need(handle!=0,"STAGE_SOURCE_NATIVE_HANDLE");auto& owner=*reinterpret_cast<SourceHandle*>(handle);
    owner.source->requireThread();return owner;
}
struct Component {
    Engine& engine;
    std::thread::id thread=std::this_thread::get_id();
    std::vector<uint16_t> indices;
    // Declared before consumer: reverse destruction closes port/programme before producer.
    std::shared_ptr<SourcePopulation> source;
    std::unique_ptr<solum::vfx::ParticleMeshDomain> particleDomain;
    uint32_t publishedAlive=UINT32_MAX;
    std::unique_ptr<solum::vfx::GpuProgramme> programme;
    std::unique_ptr<solum::vfx::GpuVertexPositionPort> port;
    IndexBuffer* indexBuffer=nullptr;
    utils::Entity entity;
    Component(Engine& e,MaterialInstance& material,std::vector<uint32_t> const& init,
            std::vector<uint32_t> const& update,std::vector<uint32_t> const& seed,
            uint32_t capacity,uint32_t fields,std::vector<uint16_t> elements,
            std::vector<solum::vfx::GpuVertexPositionPort::AttributeBinding> const& attributes,
            float const* bounds,float const* initialOwner,bool castShadows,bool receiveShadows,float const* initialInputs,
            std::shared_ptr<solum::vfx::GpuResourceArena> arena={},uint32_t const* resourceSlots=nullptr,
            std::shared_ptr<SourcePopulation> linked={},uint32_t verticesPerParticle=0,uint32_t indicesPerParticle=0)
            :engine(e),indices(std::move(elements)),source(std::move(linked)) {
        try {
            if(source) {
                need(&source->engine==&e,"STAGE_SOURCE_FOREIGN_ENGINE");source->requireThread();
                particleDomain=std::make_unique<solum::vfx::ParticleMeshDomain>(source->resources.capacity(),
                    verticesPerParticle,indicesPerParticle,capacity,uint32_t(indices.size()),indices.data());
            }
            programme=std::make_unique<solum::vfx::GpuProgramme>(e,init.data(),init.size()*4,
                update.data(),update.size()*4,capacity,fields,seed.data(),seed.size()*4,true,
                initialOwner[0],initialOwner[1],initialOwner[2],initialInputs,std::move(arena),resourceSlots,
                source?&source->resources:nullptr);
            need(programme->healthy(),"STAGE_RUNTIME_INITIALIZE_NUMERIC_FAULT");
            port=std::make_unique<solum::vfx::GpuVertexPositionPort>(*programme,fields,attributes);
            indexBuffer=IndexBuffer::Builder().indexCount(uint32_t(indices.size())).bufferType(IndexBuffer::IndexType::USHORT).build(e);
            indexBuffer->setBuffer(e,BufferDescriptor(indices.data(),indices.size()*2));
            entity=utils::EntityManager::get().create();
            auto result=RenderableManager::Builder(1).geometry(0,RenderableManager::PrimitiveType::TRIANGLES,
                port->vertices(),indexBuffer).material(0,&material)
                .boundingBox({{bounds[0],bounds[1],bounds[2]},{bounds[3],bounds[4],bounds[5]}})
                .culling(false).castShadows(castShadows).receiveShadows(receiveShadows).build(e,entity);
            need(result==RenderableManager::Builder::Success,"STAGE_RUNTIME_RENDERABLE_REJECTED");
            if(source)publishPopulation(0); // no seed/stale triangles visible before a completed consumer step
        }catch(...){releaseRenderable();throw;}
    }
    void requireThread() const {need(std::this_thread::get_id()==thread,"STAGE_RUNTIME_NATIVE_OWNER_THREAD");}
    void publishPopulation(uint32_t alive) {
        if(!particleDomain||publishedAlive==alive)return;
        auto& manager=engine.getRenderableManager();
        auto instance=manager.getInstance(entity);
        need(bool(instance),"STAGE_LINKED_RENDERABLE_MISSING");
        manager.setGeometryAt(instance,0,RenderableManager::PrimitiveType::TRIANGLES,
            port->vertices(),indexBuffer,0,particleDomain->indexCount(alive));
        publishedAlive=alive;
    }
    solum::vfx::GpuProgramme::Step step(uint64_t sequence,float delta,bool paused,float x,float y,float z,float const* inputs=nullptr) {
        uint32_t alive=0,count=paused?0:programme->capacity();
        if(source&&!paused) {
            engine.pumpMessageQueues();
            auto ready=source->resources.populationReadiness();
            if(ready==solum::vfx::SourceGpuBodyResources::PopulationStep::BACKPRESSURE)return solum::vfx::GpuProgramme::Step::UPLOAD_BACKPRESSURE;
            if(ready!=solum::vfx::SourceGpuBodyResources::PopulationStep::ACCEPTED)return solum::vfx::GpuProgramme::Step::NUMERIC_FAULT;
            alive=source->resources.populationView().count;count=particleDomain->vertexCount(alive);
        }
        auto result=programme->advance(sequence,count,delta,x,y,z,inputs);
        if(result==solum::vfx::GpuProgramme::Step::ACCEPTED) {
            port->bindCurrent();if(source&&!paused)publishPopulation(alive);
        }
        return result;
    }
    void releaseRenderable(){if(entity){engine.destroy(entity);utils::EntityManager::get().destroy(entity);entity={};}
        if(indexBuffer){engine.destroy(indexBuffer);indexBuffer=nullptr;}}
    ~Component(){releaseRenderable();} // port -> programme(drain) -> indices;Engine remains alive
};
Component& get(jlong handle){need(handle!=0,"STAGE_RUNTIME_NATIVE_HANDLE");
    auto& c=*reinterpret_cast<Component*>(handle);c.requireThread();return c;}
struct Resources {
    Engine& engine;
    std::thread::id thread=std::this_thread::get_id();
    std::vector<std::vector<solum::vfx::ResourceDeclaration>> programmes;
    std::vector<uint32_t> owners;
    std::shared_ptr<solum::vfx::GpuResourceArena> arena;
    explicit Resources(Engine& e):engine(e){}
    void requireThread() const {need(thread==std::this_thread::get_id(),"STAGE_RESOURCE_NATIVE_OWNER_THREAD");}
};
Resources& resources(jlong handle) {
    need(handle!=0,"STAGE_RESOURCE_NATIVE_HANDLE");auto& r=*reinterpret_cast<Resources*>(handle);r.requireThread();return r;
}
std::vector<uint32_t> words(JNIEnv* env,jbyteArray input,size_t minimum,size_t maximum) {
    need(input,"STAGE_RUNTIME_NATIVE_BYTES_REQUIRED");auto size=env->GetArrayLength(input);
    need(size>=0&&size_t(size)>=minimum&&size_t(size)<=maximum&&size%4==0,"STAGE_RUNTIME_NATIVE_BYTE_BUDGET");
    std::vector<uint32_t> out(size_t(size)/4);env->GetByteArrayRegion(input,0,size,reinterpret_cast<jbyte*>(out.data()));
    need(!env->ExceptionCheck(),"STAGE_RUNTIME_NATIVE_BYTE_READ");return out;
}
}
extern "C" JNIEXPORT jint JNICALL
Java_com_solum_engine_vfx_SolumVfxStageExecution_nApi(JNIEnv*,jclass){return PAIRED_VERTEX_BACKEND?2:0;}
extern "C" JNIEXPORT jint JNICALL
Java_com_solum_engine_vfx_SolumVfxStageExecution_nProjectionApi(JNIEnv*,jclass){return PAIRED_VERTEX_BACKEND?1:0;}
extern "C" JNIEXPORT jint JNICALL
Java_com_solum_engine_vfx_SolumVfxStageExecution_nFrameInputsApi(JNIEnv*,jclass){return PAIRED_VERTEX_BACKEND?1:0;}
extern "C" JNIEXPORT jint JNICALL
Java_com_solum_engine_vfx_SolumVfxStageExecution_nResourcesApi(JNIEnv*,jclass){return PAIRED_VERTEX_BACKEND?1:0;}
extern "C" JNIEXPORT jlong JNICALL
Java_com_solum_engine_vfx_SolumVfxStageExecution_nCreateResources(JNIEnv* env,jclass,jlong engine,jobjectArray tables,jintArray owners) {
    try {
        need(PAIRED_VERTEX_BACKEND&&engine&&tables&&owners,"STAGE_RESOURCE_NATIVE_INPUT");
        auto n=env->GetArrayLength(tables);need(n>0&&n<=24&&env->GetArrayLength(owners)==n,"STAGE_RESOURCE_NATIVE_LAYER_COUNT");
        auto r=std::make_unique<Resources>(*reinterpret_cast<Engine*>(engine));std::vector<jint> indices(n);
        env->GetIntArrayRegion(owners,0,n,indices.data());need(!env->ExceptionCheck(),"STAGE_RESOURCE_NATIVE_OWNER_READ");
        for(int i=0;i<n;++i) {
            need(indices[i]>0&&indices[i]<=24,"STAGE_RESOURCE_NATIVE_OWNER_INDEX");r->owners.push_back(uint32_t(indices[i]));
            auto input=static_cast<jbyteArray>(env->GetObjectArrayElement(tables,i));
            need(input&&!env->ExceptionCheck(),"STAGE_RESOURCE_NATIVE_TABLE_REQUIRED");auto size=env->GetArrayLength(input);
            need(size>=0&&size<=65536,"STAGE_RESOURCE_NATIVE_CACHE_BUDGET");
            std::vector<uint8_t> bytes(size);if(size)env->GetByteArrayRegion(input,0,size,reinterpret_cast<jbyte*>(bytes.data()));
            env->DeleteLocalRef(input);need(!env->ExceptionCheck(),"STAGE_RESOURCE_NATIVE_TABLE_READ");
            r->programmes.push_back(size?solum::vfx::ResourceDeclaration::decode(bytes.data(),bytes.size())
                :std::vector<solum::vfx::ResourceDeclaration>{});
        }
        r->arena=std::make_shared<solum::vfx::GpuResourceArena>(r->engine,r->programmes,r->owners);
        return reinterpret_cast<jlong>(r.release());
    }catch(std::exception const& error){report(env,error);return 0;}
}
extern "C" JNIEXPORT void JNICALL
Java_com_solum_engine_vfx_SolumVfxStageExecution_nCloseResources(JNIEnv* env,jclass,jlong handle) {
    try {auto& r=resources(handle);delete &r;}catch(std::exception const& error){report(env,error);}
}
static void readFrameInputs(JNIEnv* env,jfloatArray inputs,jint offset,float* values) {
    need(inputs&&offset>=0&&offset<=env->GetArrayLength(inputs)-64,"STAGE_RUNTIME_NATIVE_FRAME_INPUT_LAYOUT");
    env->GetFloatArrayRegion(inputs,offset,64,values);need(!env->ExceptionCheck(),"STAGE_RUNTIME_NATIVE_FRAME_INPUT_READ");
    for(unsigned i=0;i<64;++i)need(std::isfinite(values[i]),"STAGE_RUNTIME_NATIVE_FRAME_INPUT_NONFINITE");
}
static jlong createComponent(JNIEnv* env,jlong engine,jlong material,
        jbyteArray initialize,jbyteArray update,jbyteArray seed,jint capacity,jint fields,
        jshortArray indices,jintArray attributes,jfloatArray bounds,jfloatArray initialOwner,jboolean castShadows,jboolean receiveShadows,jfloatArray frameInputs,
        jlong resourceHandle=0,jint resourceIndex=-1,jlong linkedHandle=0,jint verticesPerParticle=0,jint indicesPerParticle=0) {
    try {
        need(PAIRED_VERTEX_BACKEND,"STAGE_RUNTIME_NATIVE_BACKEND_NOT_PAIRED");
        need(engine&&material&&indices&&attributes&&bounds&&initialOwner,"STAGE_RUNTIME_NATIVE_INPUT");
        need(capacity>=3&&capacity<=4096&&fields>0&&fields<=256,"STAGE_RUNTIME_NATIVE_LAYOUT");
        auto& owner=*reinterpret_cast<Engine*>(engine);auto& instance=*reinterpret_cast<MaterialInstance*>(material);
        need(owner.getBackend()==Backend::VULKAN,"STAGE_RUNTIME_NATIVE_VULKAN_REQUIRED");
        need(&downcast(instance.getMaterial())->getEngine()==&downcast(owner),"STAGE_RUNTIME_FOREIGN_MATERIAL");
        auto a=words(env,initialize,20,256*1024),b=words(env,update,20,256*1024);
        auto values=words(env,seed,size_t(capacity)*fields*16,size_t(capacity)*fields*16);
        need(a[0]==0x07230203u&&b[0]==0x07230203u,"STAGE_RUNTIME_NATIVE_SPIRV_HEADER");
        auto count=env->GetArrayLength(indices),bindings=env->GetArrayLength(attributes);
        need(count>=3&&count<=49152&&count%3==0&&bindings>=3&&bindings<=39&&bindings%3==0
            &&env->GetArrayLength(bounds)==6&&env->GetArrayLength(initialOwner)==3,"STAGE_RUNTIME_NATIVE_RENDER_LAYOUT");
        std::vector<uint16_t> elements(count);std::vector<jint> raw(bindings);float box[6],origin[3];
        env->GetShortArrayRegion(indices,0,count,reinterpret_cast<jshort*>(elements.data()));
        env->GetIntArrayRegion(attributes,0,bindings,raw.data());env->GetFloatArrayRegion(bounds,0,6,box);
        env->GetFloatArrayRegion(initialOwner,0,3,origin);
        need(!env->ExceptionCheck(),"STAGE_RUNTIME_NATIVE_RENDER_READ");
        for(auto index:elements)need(index<uint32_t(capacity),"STAGE_RUNTIME_NATIVE_INDEX_RANGE");
        for(int i=0;i<6;i++)need(std::isfinite(box[i])&&(i<3||box[i]>0),"STAGE_RUNTIME_NATIVE_BOUNDS");
        for(float value:origin)need(std::isfinite(value),"STAGE_RUNTIME_NATIVE_INITIAL_OWNER");
        float frameValues[64];if(frameInputs)readFrameInputs(env,frameInputs,0,frameValues);
        std::vector<solum::vfx::GpuVertexPositionPort::AttributeBinding> ports;uint32_t mask=0;
        for(int i=0;i<bindings;i+=3) {
            int semantic=raw[i],field=raw[i+1],width=raw[i+2];
            need(semantic>=0&&semantic<13&&field>=0&&field<fields&&width>0&&width<=4
                &&!(mask&(1u<<semantic)),"STAGE_RUNTIME_NATIVE_ATTRIBUTE");
            need(semantic==0?width==3:semantic<=2?width==2:semantic<=4?width==4:true,"STAGE_RUNTIME_NATIVE_ATTRIBUTE_WIDTH");
            mask|=1u<<semantic;ports.push_back({SEMANTICS[semantic],uint32_t(field),uint8_t(width)});
        }
        need(mask&1,"STAGE_RUNTIME_NATIVE_POSITION_REQUIRED");
        auto required=instance.getMaterial()->getRequiredAttributes();
        for(int i=0;i<13;i++)if(mask&(1u<<i))required.unset(SEMANTICS[i]);
        need(required.none(),"STAGE_RUNTIME_NATIVE_MATERIAL_ATTRIBUTE_UNBOUND");
        std::shared_ptr<solum::vfx::GpuResourceArena> arena;std::array<uint32_t,32> slots{};
        if(resourceHandle) {
            auto& r=resources(resourceHandle);need(&r.engine==&owner&&resourceIndex>=0&&size_t(resourceIndex)<r.programmes.size(),
                "STAGE_RESOURCE_NATIVE_COMPONENT_BINDING");
            need(!r.programmes[resourceIndex].empty(),"STAGE_RESOURCE_NATIVE_PROGRAMME_EMPTY");
            arena=r.arena;slots=arena->mapping(r.programmes[resourceIndex],r.owners[resourceIndex]);
        }else need(resourceIndex==-1,"STAGE_RESOURCE_NATIVE_HANDLE_REQUIRED");
        std::shared_ptr<SourcePopulation> source;
        if(linkedHandle){source=sourceHandle(linkedHandle).source;need(&source->engine==&owner,"STAGE_SOURCE_FOREIGN_ENGINE");}
        else need(verticesPerParticle==0&&indicesPerParticle==0,"STAGE_SOURCE_LINK_REQUIRED");
        return reinterpret_cast<jlong>(new Component(owner,instance,a,b,values,uint32_t(capacity),uint32_t(fields),
            std::move(elements),ports,box,origin,castShadows,receiveShadows,frameInputs?frameValues:nullptr,arena,arena?slots.data():nullptr,
            std::move(source),uint32_t(verticesPerParticle),uint32_t(indicesPerParticle)));
    }catch(std::exception const& error){report(env,error);return 0;}
}
extern "C" JNIEXPORT jlong JNICALL
Java_com_solum_engine_vfx_SolumVfxStageExecution_nCreate(JNIEnv* env,jclass,jlong engine,jlong material,
        jbyteArray initialize,jbyteArray update,jbyteArray seed,jint capacity,jint fields,
        jshortArray indices,jintArray attributes,jfloatArray bounds,jfloatArray initialOwner,jboolean castShadows,jboolean receiveShadows) {
    return createComponent(env,engine,material,initialize,update,seed,capacity,fields,indices,attributes,bounds,initialOwner,castShadows,receiveShadows,nullptr);
}
extern "C" JNIEXPORT jlong JNICALL
Java_com_solum_engine_vfx_SolumVfxStageExecution_nCreateWithInputs(JNIEnv* env,jclass,jlong engine,jlong material,
        jbyteArray initialize,jbyteArray update,jbyteArray seed,jint capacity,jint fields,
        jshortArray indices,jintArray attributes,jfloatArray bounds,jfloatArray initialOwner,jboolean castShadows,jboolean receiveShadows,jfloatArray inputs) {
    if(!inputs){std::invalid_argument error("STAGE_RUNTIME_NATIVE_FRAME_INPUT_REQUIRED");report(env,error);return 0;}
    return createComponent(env,engine,material,initialize,update,seed,capacity,fields,indices,attributes,bounds,initialOwner,castShadows,receiveShadows,inputs);
}
extern "C" JNIEXPORT jlong JNICALL
Java_com_solum_engine_vfx_SolumVfxStageExecution_nCreateWithResources(JNIEnv* env,jclass,jlong engine,jlong material,
        jbyteArray initialize,jbyteArray update,jbyteArray seed,jint capacity,jint fields,
        jshortArray indices,jintArray attributes,jfloatArray bounds,jfloatArray initialOwner,jboolean castShadows,jboolean receiveShadows,
        jfloatArray inputs,jlong resourceHandle,jint resourceIndex) {
    if(!resourceHandle){std::invalid_argument error("STAGE_RESOURCE_NATIVE_HANDLE_REQUIRED");report(env,error);return 0;}
    return createComponent(env,engine,material,initialize,update,seed,capacity,fields,indices,attributes,bounds,initialOwner,
        castShadows,receiveShadows,inputs,resourceHandle,resourceIndex);
}
extern "C" JNIEXPORT jint JNICALL
Java_com_solum_engine_vfx_SolumVfxStageExecution_nEntity(JNIEnv* env,jclass,jlong handle) {
    try{return utils::Entity::smuggle(get(handle).entity);}catch(std::exception const& error){report(env,error);return 0;}
}
extern "C" JNIEXPORT jint JNICALL
Java_com_solum_engine_vfx_SolumVfxStageExecution_nReady(JNIEnv* env,jclass,jlong handle) {
    try{return int(get(handle).programme->readiness());}catch(std::exception const& error){report(env,error);return -1;}
}
extern "C" JNIEXPORT jint JNICALL
Java_com_solum_engine_vfx_SolumVfxStageExecution_nStep(JNIEnv* env,jclass,jlong handle,jlong sequence,
        jfloat delta,jboolean paused,jfloat x,jfloat y,jfloat z) {
    try {auto& c=get(handle);
        need(sequence>0&&uint64_t(sequence)<=UINT32_MAX&&uint64_t(sequence)>c.programme->lastAcceptedSequence()
            &&std::isfinite(delta)&&delta>=0&&std::isfinite(x)&&std::isfinite(y)&&std::isfinite(z),"STAGE_RUNTIME_NATIVE_TICK");
        auto status=c.step(uint64_t(sequence),delta,paused,x,y,z);
        return int(status);
    }catch(std::exception const& error){report(env,error);return -1;}
}
extern "C" JNIEXPORT void JNICALL
Java_com_solum_engine_vfx_SolumVfxStageExecution_nClose(JNIEnv* env,jclass,jlong handle) {
    try {if(handle){auto& c=get(handle);auto& e=c.engine;delete &c;e.flushAndWait();e.pumpMessageQueues();}}
    catch(std::exception const& error){report(env,error);}
}
extern "C" JNIEXPORT jint JNICALL
Java_com_solum_engine_vfx_SolumVfxStageExecution_nStepWithInputs(JNIEnv* env,jclass,jlong handle,jlong sequence,
        jfloat delta,jboolean paused,jfloat x,jfloat y,jfloat z,jfloatArray inputs,jint offset) {
    try {auto& c=get(handle);float values[64];readFrameInputs(env,inputs,offset,values);
        need(sequence>0&&uint64_t(sequence)<=UINT32_MAX&&uint64_t(sequence)>c.programme->lastAcceptedSequence()
            &&std::isfinite(delta)&&delta>=0&&std::isfinite(x)&&std::isfinite(y)&&std::isfinite(z),"STAGE_RUNTIME_NATIVE_TICK");
        auto status=c.step(uint64_t(sequence),delta,paused,x,y,z,values);
        return int(status);
    }catch(std::exception const& error){report(env,error);return -1;}
}
extern "C" JNIEXPORT jint JNICALL
Java_com_solum_engine_vfx_SolumVfxStageExecution_nLinkedParticleApi(JNIEnv*,jclass){return PAIRED_VERTEX_BACKEND?1:0;}
extern "C" JNIEXPORT jlong JNICALL
Java_com_solum_engine_vfx_SolumVfxStageExecution_nCreateLinked(JNIEnv* env,jclass,jlong engine,jlong material,
        jbyteArray initialize,jbyteArray update,jbyteArray seed,jint capacity,jint fields,
        jshortArray indices,jintArray attributes,jfloatArray bounds,jfloatArray initialOwner,jfloatArray inputs,
        jlong resourceHandle,jint resourceIndex,jlong source,jint verticesPerParticle,jint indicesPerParticle) {
    if(!source){std::invalid_argument error("STAGE_SOURCE_LINK_REQUIRED");report(env,error);return 0;}
    return createComponent(env,engine,material,initialize,update,seed,capacity,fields,indices,attributes,bounds,initialOwner,
        false,false,inputs,resourceHandle,resourceIndex,source,verticesPerParticle,indicesPerParticle);
}
extern "C" JNIEXPORT jlong JNICALL
Java_com_solum_engine_vfx_SolumVfxStageExecution_nCreateSource(JNIEnv* env,jclass,jlong engine,
        jbyteArray spawn,jbyteArray update,jbyteArray compact,jbyteArray seed,jint capacity,jint fields) {
    try {
        need(PAIRED_VERTEX_BACKEND&&engine&&capacity>0&&capacity<=4096&&fields>0&&fields<=256,"STAGE_SOURCE_LAYOUT");
        auto& owner=*reinterpret_cast<Engine*>(engine);need(owner.getBackend()==Backend::VULKAN,"STAGE_SOURCE_VULKAN_REQUIRED");
        auto a=words(env,spawn,20,256*1024),b=words(env,update,20,256*1024),c=words(env,compact,20,256*1024);
        auto values=words(env,seed,size_t(capacity)*fields*16,size_t(capacity)*fields*16);
        need(a[0]==0x07230203u&&b[0]==0x07230203u&&c[0]==0x07230203u,"STAGE_SOURCE_SPIRV_HEADER");
        auto handle=std::make_unique<SourceHandle>();
        handle->source=std::make_shared<SourcePopulation>(owner,a,b,c,values,uint32_t(capacity),uint32_t(fields));
        return reinterpret_cast<jlong>(handle.release());
    }catch(std::exception const& error){report(env,error);return 0;}
}
extern "C" JNIEXPORT jint JNICALL
Java_com_solum_engine_vfx_SolumVfxStageExecution_nAdvanceSource(JNIEnv* env,jclass,jlong handle,jlong sequence,jint tick,
        jint state,jbyteArray spawn,jbyteArray frame,jfloatArray previous) {
    try {
        auto& source=*sourceHandle(handle).source;
        need(sequence>0&&uint64_t(sequence)<=UINT32_MAX&&spawn&&frame&&previous
            &&env->GetArrayLength(spawn)==sizeof(solum::vfx::SourceGpuSpawnParameters)
            &&env->GetArrayLength(frame)==288&&env->GetArrayLength(previous)==3,"STAGE_SOURCE_STEP_LAYOUT");
        solum::vfx::SourceGpuSpawnParameters groups;std::array<uint32_t,72> inputs;float origin[3];
        env->GetByteArrayRegion(spawn,0,sizeof(groups),reinterpret_cast<jbyte*>(&groups));
        env->GetByteArrayRegion(frame,0,288,reinterpret_cast<jbyte*>(inputs.data()));env->GetFloatArrayRegion(previous,0,3,origin);
        need(!env->ExceptionCheck(),"STAGE_SOURCE_STEP_READ");source.engine.pumpMessageQueues();
        auto result=source.resources.advancePopulation(uint64_t(sequence),uint32_t(tick),state,groups,inputs.data(),288,origin);
        // Submit without waiting: a caller may poll population before its next
        // render frame. pumpMessageQueues alone cannot start queued DriverApi work.
        if(result==solum::vfx::SourceGpuBodyResources::PopulationStep::ACCEPTED)source.engine.flush();
        return int(result);
    }catch(std::exception const& error){report(env,error);return -1;}
}
extern "C" JNIEXPORT jint JNICALL
Java_com_solum_engine_vfx_SolumVfxStageExecution_nSourceControllerApi(JNIEnv*,jclass){return PAIRED_VERTEX_BACKEND?2:0;}
extern "C" JNIEXPORT jint JNICALL
Java_com_solum_engine_vfx_SolumVfxStageExecution_nPublishedSourceCount(JNIEnv* env,jclass,jlong handle) {
    try {auto& component=get(handle);
        need(bool(component.source)&&component.publishedAlive<=component.source->resources.capacity(),"STAGE_SOURCE_PUBLISHED_DOMAIN_UNAVAILABLE");
        return jint(component.publishedAlive);
    }catch(std::exception const& error){report(env,error);return -1;}
}
extern "C" JNIEXPORT jint JNICALL
Java_com_solum_engine_vfx_SolumVfxStageExecution_nAdvanceSourceController(JNIEnv* env,jclass,jlong handle,jlong sequence,jint tick,
        jint state,jintArray counts,jfloatArray timings,jintArray groups,jint count,jint capacity,jbyteArray frame,jfloatArray previous) {
    try {
        auto& source=*sourceHandle(handle).source;
        need(sequence>0&&uint64_t(sequence)<=UINT32_MAX&&state>=0&&state<=4&&count>=0&&count<=128
            &&capacity>0&&uint32_t(capacity)==source.resources.capacity()&&counts&&timings&&groups&&frame&&previous
            &&env->GetArrayLength(counts)>=count&&env->GetArrayLength(groups)>=count
            &&env->GetArrayLength(timings)>=count*2&&env->GetArrayLength(frame)==288
            &&env->GetArrayLength(previous)==3,"STAGE_SOURCE_CONTROLLER_LAYOUT");
        // Fixed bounded coarse-controller snapshots, never particle arrays.
        std::array<jint,128> n{},g{};std::array<jfloat,256> t{};
        std::array<solum::vfx::SourceGpuSpawnInfo,128> info{};
        env->GetIntArrayRegion(counts,0,count,n.data());env->GetIntArrayRegion(groups,0,count,g.data());
        env->GetFloatArrayRegion(timings,0,count*2,t.data());
        for(int i=0;i<count;i++) {
            need(n[i]>=0&&(state!=0||!n[i]||(std::isfinite(t[i*2])&&std::isfinite(t[i*2+1]))),"STAGE_SOURCE_CONTROLLER_SPAWN_INFO");
            info[i]={n[i],t[i*2],t[i*2+1],g[i]};
        }
        solum::vfx::SourceGpuSpawnParameters spawn;spawn.prepare(info.data(),size_t(count),state,uint32_t(capacity));
        std::array<uint32_t,72> inputs;float origin[3];
        env->GetByteArrayRegion(frame,0,288,reinterpret_cast<jbyte*>(inputs.data()));env->GetFloatArrayRegion(previous,0,3,origin);
        need(!env->ExceptionCheck(),"STAGE_SOURCE_CONTROLLER_READ");source.engine.pumpMessageQueues();
        auto result=source.resources.advancePopulation(uint64_t(sequence),uint32_t(tick),state,spawn,inputs.data(),288,origin);
        if(result==solum::vfx::SourceGpuBodyResources::PopulationStep::ACCEPTED)source.engine.flush();
        return int(result);
    }catch(std::exception const& error){report(env,error);return -1;}
}
extern "C" JNIEXPORT jint JNICALL
Java_com_solum_engine_vfx_SolumVfxStageExecution_nSourceReady(JNIEnv* env,jclass,jlong handle) {
    try {auto& source=*sourceHandle(handle).source;source.engine.pumpMessageQueues();return int(source.resources.populationReadiness());}
    catch(std::exception const& error){report(env,error);return -1;}
}
extern "C" JNIEXPORT void JNICALL
Java_com_solum_engine_vfx_SolumVfxStageExecution_nCloseSource(JNIEnv* env,jclass,jlong handle) {
    try {if(handle){auto& owner=sourceHandle(handle);delete &owner;}}
    catch(std::exception const& error){report(env,error);}
}
