#include <jni.h>
#include "SolumVfxMeshFacing.h"
#include "SolumVfxRibbonPath.h"
#include "SolumVfxRibbonQuad.h"
#include "SolumVfxRibbonTessellation.h"
#include "SolumVfxSurfaceFrames.h"
#include "SolumVfxConstructionTimeline.h"
#include "SolumVfxConstructionGeometry.h"
#include "SolumVfxConstructionParticles.h"
#include "SolumVfxConstructionSource.h"
#include <array>
#include <atomic>
#include <memory>
#include <cstring>
namespace {
struct ConstructionSlot {
    uint64_t token=0;
    std::unique_ptr<solum::vfx::construction::Timeline> program;
    std::unique_ptr<solum::vfx::construction::SourceDocument> source;
    std::vector<std::unique_ptr<solum::vfx::construction::Geometry>> geometry;
    std::array<solum::vfx::construction::PhaseState,64> phaseStates;
    double seconds=0;
    bool evaluated=false;
};
// Java binding is thread-affine. Cold global token allocation prevents a handle
// from another thread accidentally selecting an equally numbered local slot.
thread_local std::array<ConstructionSlot,32> constructionSlots;
std::atomic<uint64_t> constructionToken{1};
ConstructionSlot* constructionSlot(jlong handle) {
    for(auto& s:constructionSlots)if(s.token==uint64_t(handle) && s.program)return &s;
    return nullptr;
}
void constructionFailure(JNIEnv* env,const char* reason) {
    env->ThrowNew(env->FindClass("java/lang/IllegalStateException"),reason);
}
// Cold trusted catalog lookup only. No file execution, graph evaluation, or
// second resource registry. Payload bytes remain verified by existing loaders.
std::unique_ptr<solum::vfx::construction::SourceDocument> constructionSource(
        JNIEnv* env,jbyteArray bytes,jstring expected) {
    using solum::vfx::construction::SourceDocument;
    auto fail=[&](const char* code) {
        std::string receipt=std::string("OWNER=VFX_CPP_CONSTRUCTION_SOURCE REASON_CODE=")+code
            +" INPUT_STATE=source_job_capsule EXPECTED=bounded_source_and_current_derived_resource_hashes"
             " ACTUAL=invalid_or_stale ACTION_TAKEN=retain_previous_document_and_native_binding";
        constructionFailure(env,receipt.c_str());
    };
    if(!bytes || !expected || env->GetArrayLength(bytes)<1
            || size_t(env->GetArrayLength(bytes))>SourceDocument::MAX_BYTES
            || env->GetStringUTFLength(expected)!=64){fail("SOURCE_TRANSPORT_BUDGET");return nullptr;}
    try {
        std::string raw(size_t(env->GetArrayLength(bytes)),'\0');
        env->GetByteArrayRegion(bytes,0,jsize(raw.size()),reinterpret_cast<jbyte*>(raw.data()));
        if(env->ExceptionCheck())return nullptr;
        auto source=std::make_unique<SourceDocument>();
        if(const char* error=source->prepare(raw)){fail(error);return nullptr;}
        const char* text=env->GetStringUTFChars(expected,nullptr);if(!text)return nullptr;
        std::string expectedHash(text);env->ReleaseStringUTFChars(expected,text);
        jclass catalog=env->FindClass("com/solum/engine/vfx/SolumVfxResourceCatalog");
        jclass resourceType=env->FindClass("com/solum/engine/vfx/SolumVfxResourceCatalog$Resource");
        if(!catalog||!resourceType)return nullptr;
        jmethodID find=env->GetStaticMethodID(catalog,"find","(Ljava/lang/String;)Lcom/solum/engine/vfx/SolumVfxResourceCatalog$Resource;");
        jfieldID sha=env->GetFieldID(resourceType,"sha256","Ljava/lang/String;");
        if(!find||!sha)return nullptr;
        std::unordered_map<std::string,std::string> actual;
        for(const auto& id:source->resourceIds) {
            jstring key=env->NewStringUTF(id.c_str());if(!key)return nullptr;
            jobject resource=env->CallStaticObjectMethod(catalog,find,key);env->DeleteLocalRef(key);
            if(env->ExceptionCheck())return nullptr;
            if(resource) {
                auto hash=static_cast<jstring>(env->GetObjectField(resource,sha));
                if(!hash){env->DeleteLocalRef(resource);fail("SOURCE_RESOURCE_HASH_MISSING");return nullptr;}
                const char* value=env->GetStringUTFChars(hash,nullptr);
                if(!value)return nullptr;
                actual.emplace(id,value);env->ReleaseStringUTFChars(hash,value);
                env->DeleteLocalRef(hash);env->DeleteLocalRef(resource);
            }
        }
        if(const char* error=source->check(expectedHash,actual)){fail(error);return nullptr;}
        return source;
    } catch(...) {fail("SOURCE_NATIVE_STORAGE");return nullptr;}
}
}
extern "C" JNIEXPORT jint JNICALL
Java_com_solum_engine_vfx_SolumVfxConstructionTimeline_nAbi(JNIEnv*,jclass) {return 8;}
extern "C" JNIEXPORT jstring JNICALL
Java_com_solum_engine_vfx_SolumVfxConstructionTimeline_nCanonicalSource(JNIEnv* env,jclass,
        jbyteArray bytes,jstring expected) {
    auto source=constructionSource(env,bytes,expected);
    return source?env->NewStringUTF(source->canonical.c_str()):nullptr;
}
extern "C" JNIEXPORT jstring JNICALL
Java_com_solum_engine_vfx_SolumVfxConstructionTimeline_nEditSourceTint(JNIEnv* env,jclass,
        jbyteArray bytes,jstring previousHash,jstring nextHash,jstring layer,jfloatArray rgba) {
    auto source=constructionSource(env,bytes,previousHash);if(!source)return nullptr;
    auto fail=[&](const char* code) {
        std::string text=std::string("OWNER=VFX_CPP_CONSTRUCTION_SOURCE REASON_CODE=")+code
            +" INPUT_STATE=constant_layer_tint EXPECTED=source_and_derived_transaction"
             " ACTUAL=edit_rejected ACTION_TAKEN=preserve_previous_source_and_document";
        constructionFailure(env,text.c_str());
    };
    if(!nextHash||!layer||!rgba||env->GetArrayLength(rgba)!=4
            ||env->GetStringUTFLength(nextHash)!=64||env->GetStringUTFLength(layer)>64){fail("SOURCE_TINT_TRANSPORT");return nullptr;}
    const char* h=env->GetStringUTFChars(nextHash,nullptr);if(!h)return nullptr;
    std::string expected(h);env->ReleaseStringUTFChars(nextHash,h);
    const char* id=env->GetStringUTFChars(layer,nullptr);if(!id)return nullptr;
    std::string identity(id);env->ReleaseStringUTFChars(layer,id);
    jfloat values[4];env->GetFloatArrayRegion(rgba,0,4,values);if(env->ExceptionCheck())return nullptr;
    try {
        std::array<double,4> color={values[0],values[1],values[2],values[3]};std::string result;
        if(auto reason=source->retint(identity,color,expected,result)){fail(reason);return nullptr;}
        return env->NewStringUTF(result.c_str());
    }catch(...){fail("SOURCE_NATIVE_STORAGE");return nullptr;}
}
extern "C" JNIEXPORT void JNICALL
Java_com_solum_engine_vfx_SolumVfxConstructionTimeline_nBindSource(JNIEnv* env,jclass,jlong handle,
        jbyteArray bytes,jstring expected) {
    auto* slot=constructionSlot(handle);
    if(!slot || slot->evaluated) {
        constructionFailure(env,"OWNER=VFX_CPP_CONSTRUCTION_SOURCE REASON_CODE=SOURCE_BIND_LIFETIME INPUT_STATE=bind_source EXPECTED=cold_live_thread_owned_program ACTUAL=missing_or_already_stepped ACTION_TAKEN=retain_previous_binding");return;
    }
    auto source=constructionSource(env,bytes,expected);
    if(source)slot->source=std::move(source);
}
extern "C" JNIEXPORT jstring JNICALL
Java_com_solum_engine_vfx_SolumVfxConstructionTimeline_nBoundSource(JNIEnv* env,jclass,jlong handle) {
    auto* slot=constructionSlot(handle);
    if(!slot){constructionFailure(env,"OWNER=VFX_CPP_CONSTRUCTION_SOURCE REASON_CODE=STALE_HANDLE INPUT_STATE=read_source EXPECTED=live_thread_owned_program ACTUAL=missing ACTION_TAKEN=no_mutation");return nullptr;}
    return env->NewStringUTF(slot->source?slot->source->canonical.c_str():"");
}
extern "C" JNIEXPORT jlong JNICALL
Java_com_solum_engine_vfx_SolumVfxConstructionTimeline_nCreate(JNIEnv* env,jclass,jdoubleArray source,jint count) {
    using namespace solum::vfx::construction;
    if(!source || count<1 || count>64)return 0;
    jsize n=env->GetArrayLength(source);
    if(n<5*count || n>12608)return 0;
    ConstructionSlot* free=nullptr;
    for(auto& slot:constructionSlots)if(!slot.program){free=&slot;break;}
    if(!free)return 0;
    try {
        std::vector<double> data(size_t(n),0);env->GetDoubleArrayRegion(source,0,n,data.data());
        if(env->ExceptionCheck())return 0;
        std::array<PhaseView,64> phases{};std::array<std::vector<Key>,192> keys;
        size_t at=0;
        for(int i=0;i<count;i++) {
            if(at+2>data.size())return 0;
            auto& p=phases[size_t(i)];p.start=data[at++];p.end=data[at++];
            CurveView* views[]={&p.visibility,&p.radius,&p.angle};
            for(int c=0;c<3;c++) {
                if(at>=data.size())return 0;
                double raw=data[at++];
                if(!std::isfinite(raw) || raw<0 || raw>32 || raw!=std::floor(raw))return 0;
                size_t size=size_t(raw);if(at+size*2>data.size())return 0;
                auto& list=keys[size_t(i)*3+size_t(c)];list.reserve(size);
                for(size_t k=0;k<size;k++){list.push_back({data[at],data[at+1]});at+=2;}
                *views[c]={size?list.data():nullptr,size};
            }
        }
        if(at!=data.size())return 0;
        auto candidate=std::make_unique<Timeline>();
        if(candidate->prepare(phases.data(),size_t(count))!=TimelineError::OK)return 0;
        uint64_t token=constructionToken.fetch_add(1,std::memory_order_relaxed);
        if(token==0 || token>uint64_t(INT64_MAX))return 0;
        free->geometry.clear();free->source.reset();free->geometry.resize(size_t(count));free->evaluated=false;
        free->program=std::move(candidate);free->token=token;return jlong(token);
    }catch(...) {return 0;}
}
extern "C" JNIEXPORT void JNICALL
Java_com_solum_engine_vfx_SolumVfxConstructionTimeline_nStep(JNIEnv* env,jclass,jlong handle,jdouble seconds,jobject destination) {
    using namespace solum::vfx::construction;
    auto* slot=constructionSlot(handle);
    void* buffer=destination?env->GetDirectBufferAddress(destination):nullptr;
    if(!slot || !buffer || uintptr_t(buffer)%alignof(double)
            || env->GetDirectBufferCapacity(destination)<jlong(slot->program->size()*8*sizeof(double))) {
        constructionFailure(env,"OWNER=VFX_CPP_TIMELINE REASON_CODE=HANDLE_OR_OUTPUT INPUT_STATE=component_batch EXPECTED=live_thread_owned_program_and_direct_storage ACTUAL=invalid ACTION_TAKEN=preserve_output");return;
    }
    std::array<PhaseState,64> states;
    if(slot->program->evaluate(seconds,states.data(),states.size())!=TimelineError::OK) {
        constructionFailure(env,"OWNER=VFX_CPP_TIMELINE REASON_CODE=TIME INPUT_STATE=component_batch EXPECTED=finite_bounded_seconds ACTUAL=invalid ACTION_TAKEN=preserve_output");return;
    }
    auto* out=static_cast<double*>(buffer);
    for(size_t i=0;i<slot->program->size();i++)slot->phaseStates[i]=states[i];
    slot->seconds=seconds;slot->evaluated=true;
    for(size_t i=0;i<slot->program->size();i++) {
        const auto& s=states[i];size_t p=i*8;
        out[p]=s.rawAge;out[p+1]=s.sampleAge;out[p+2]=s.normalizedAge;
        out[p+3]=s.visibility;out[p+4]=s.radius;out[p+5]=s.angle;
        out[p+6]=s.active?1:0;out[p+7]=s.visibility*s.radius;
    }
}
extern "C" JNIEXPORT void JNICALL
Java_com_solum_engine_vfx_SolumVfxConstructionTimeline_nClose(JNIEnv* env,jclass,jlong handle) {
    auto* slot=constructionSlot(handle);
    if(!slot){constructionFailure(env,"OWNER=VFX_CPP_TIMELINE REASON_CODE=STALE_HANDLE INPUT_STATE=close EXPECTED=live_thread_owned_program ACTUAL=missing ACTION_TAKEN=no_mutation");return;}
    slot->geometry.clear();slot->source.reset();slot->program.reset();slot->token=0;slot->evaluated=false;
}
extern "C" JNIEXPORT void JNICALL
Java_com_solum_engine_vfx_SolumVfxConstructionTimeline_nGeometry(JNIEnv* env,jclass,jlong handle,jint layer,
        jdoubleArray coefficients,jdoubleArray config,jfloatArray sourceMesh,jshortArray sourceIndices) {
    using namespace solum::vfx::construction;
    auto fail=[&](){constructionFailure(env,"OWNER=VFX_CPP_PATH_GEOMETRY REASON_CODE=COLD_BINDING INPUT_STATE=coefficients_and_mesh EXPECTED=bounded_matching_source_mesh ACTUAL=invalid_or_mismatch ACTION_TAKEN=retain_previous_binding");};
    auto* slot=constructionSlot(handle);
    if(!slot||layer<0||size_t(layer)>=slot->geometry.size()||!coefficients||!config||!sourceMesh||!sourceIndices
            ||env->GetArrayLength(config)!=5){fail();return;}
    jsize floats=env->GetArrayLength(sourceMesh),indices=env->GetArrayLength(sourceIndices);
    if(floats<24||floats%8||floats/8>65535||indices<3||indices%3||indices>49152
            ||env->GetArrayLength(coefficients)!=floats/8*10){fail();return;}
    try {
        const size_t count=size_t(floats/8);
        std::vector<double> data(count*10);std::vector<float> expected(size_t(floats),0);
        std::vector<uint16_t> elements(size_t(indices),0);double settings[5];
        env->GetDoubleArrayRegion(coefficients,0,jsize(data.size()),data.data());
        env->GetDoubleArrayRegion(config,0,5,settings);
        env->GetFloatArrayRegion(sourceMesh,0,floats,expected.data());
        env->GetShortArrayRegion(sourceIndices,0,indices,reinterpret_cast<jshort*>(elements.data()));
        if(env->ExceptionCheck())return;
        std::vector<PathVertex> functions(count);
        for(size_t i=0;i<count;i++) {
            auto& v=functions[i];for(int k=0;k<3;k++){v.center[k]=data[i*10+size_t(k)];v.offset[k]=data[i*10+3+size_t(k)];}
            v.u=data[i*10+6];v.v=data[i*10+7];v.phaseA=data[i*10+8];v.phaseB=data[i*10+9];
        }
        auto candidate=std::make_unique<PathGeometry>();
        PhaseState neutral;neutral.active=true;neutral.visibility=1;
        if(candidate->prepare(functions.data(),count,elements.data(),elements.size(),settings,settings[3],settings[4])!=GeometryError::OK
                ||candidate->evaluate(neutral,0)!=GeometryError::OK){fail();return;}
        const auto& mesh=candidate->vertices();
        for(size_t i=0;i<mesh.size();i++)if(!std::isfinite(expected[i])||std::abs(double(mesh[i])-expected[i])>1e-5*std::max(1.,std::abs(double(mesh[i])))){fail();return;}
        slot->geometry[size_t(layer)]=std::move(candidate);
    }catch(...){fail();}
}
static jint appendConstructionGeometry(JNIEnv* env,jlong handle,jint layer,
        jobject destination,jobject destinationIndices,jboolean wide,jint firstVertex,jint firstIndex,
        jint vertexCapacity,jint indexCapacity,jfloatArray uniform,jfloatArray view) {
    using namespace solum::vfx::construction;
    auto fail=[&](){constructionFailure(env,"OWNER=VFX_CPP_PATH_GEOMETRY REASON_CODE=FRAME_BINDING INPUT_STATE=component_append EXPECTED=current_native_phase_and_bounded_storage ACTUAL=invalid_or_unavailable ACTION_TAKEN=no_static_substitution");return jint(-3);};
    auto* slot=constructionSlot(handle);
    if(!slot||!slot->evaluated||layer<0||size_t(layer)>=slot->geometry.size()||!slot->geometry[size_t(layer)]
            ||!uniform||env->GetArrayLength(uniform)!=24||firstVertex<0||firstIndex<0
            ||vertexCapacity<3||vertexCapacity>262144||indexCapacity<3||indexCapacity>262144)return fail();
    auto* vertices=destination?static_cast<float*>(env->GetDirectBufferAddress(destination)):nullptr;
    void* indices=destinationIndices?env->GetDirectBufferAddress(destinationIndices):nullptr;
    if(!vertices||!indices||uintptr_t(vertices)%4||uintptr_t(indices)%(wide?4:2)
            ||env->GetDirectBufferCapacity(destination)<jlong(vertexCapacity)*25
            ||env->GetDirectBufferCapacity(destinationIndices)<indexCapacity)return fail();
    // Direct output streams must not overlap; all geometry inputs are private
    // native immutable/cached storage, not pointers supplied by a caller.
    uintptr_t a=uintptr_t(vertices),b=uintptr_t(indices);
    if(a<b+size_t(indexCapacity)*(wide?4:2)&&b<a+size_t(vertexCapacity)*100)return fail();
    auto& geometry=*slot->geometry[size_t(layer)];
    float parameters[24];env->GetFloatArrayRegion(uniform,0,24,parameters);if(env->ExceptionCheck())return -3;
    float localView[6];
    if(geometry.requiresView()) {
        if(!view||env->GetArrayLength(view)!=6)return fail();
        float world[6];env->GetFloatArrayRegion(view,0,6,world);if(env->ExceptionCheck())return -3;
        // Current camera profile supports proper similarity object transforms.
        // Shear/reflection/nonuniform scale require a separately declared policy,
        // never rotate particle centres by replacing the object transform.
        double scale2=0;
        for(int i=0;i<3;i++) {
            double l=0;for(int k=0;k<3;k++) {double x=parameters[3+i*3+k];if(!std::isfinite(x))return fail();l+=x*x;}
            if(i==0)scale2=l;
            if(scale2<1e-12||std::abs(l-scale2)>scale2*1e-4)return fail();
            for(int j=0;j<i;j++){double dot=0;for(int k=0;k<3;k++)dot+=double(parameters[3+i*3+k])*parameters[3+j*3+k];
                if(std::abs(dot)>scale2*1e-4)return fail();}
        }
        const float* a=parameters+3;const float* b=parameters+6;const float* c=parameters+9;
        double det=a[0]*(b[1]*c[2]-b[2]*c[1])-b[0]*(a[1]*c[2]-a[2]*c[1])+c[0]*(a[1]*b[2]-a[2]*b[1]);
        if(!(det>0))return fail();
        for(int v=0;v<2;v++)for(int i=0;i<3;i++) {
            double dot=0;for(int k=0;k<3;k++)dot+=double(parameters[3+i*3+k])*world[v*3+k];
            localView[v*3+i]=float(dot/std::sqrt(scale2));
        }
    }
    GeometryError evaluated=geometry.evaluateView(slot->phaseStates[size_t(layer)],slot->seconds,
        geometry.requiresView()?localView:nullptr);
    if(evaluated==GeometryError::HIDDEN)return -4;
    if(evaluated!=GeometryError::OK)return fail();
    const auto error=solum::vfx::appendLitSurface(geometry.vertices().data(),geometry.tangentFrames().data(),nullptr,
        geometry.vertices().size()/8,geometry.indices().data(),geometry.indices().size(),parameters,vertices,
        size_t(vertexCapacity),indices,size_t(indexCapacity),wide,firstVertex,firstIndex,geometry.particleTints());
    if(error==solum::vfx::SurfaceError::CAPACITY)return -1;
    if(error!=solum::vfx::SurfaceError::OK)return fail();
    return firstIndex;
}
extern "C" JNIEXPORT jint JNICALL
Java_com_solum_engine_vfx_SolumVfxConstructionTimeline_nAppendGeometry(JNIEnv* env,jclass,jlong h,jint layer,
        jobject vertices,jobject indices,jboolean wide,jint fv,jint fi,jint vc,jint ic,jfloatArray uniform) {
    return appendConstructionGeometry(env,h,layer,vertices,indices,wide,fv,fi,vc,ic,uniform,nullptr);
}
extern "C" JNIEXPORT jint JNICALL
Java_com_solum_engine_vfx_SolumVfxConstructionTimeline_nAppendGeometryView(JNIEnv* env,jclass,jlong h,jint layer,
        jobject vertices,jobject indices,jboolean wide,jint fv,jint fi,jint vc,jint ic,jfloatArray uniform,jfloatArray view) {
    return appendConstructionGeometry(env,h,layer,vertices,indices,wide,fv,fi,vc,ic,uniform,view);
}
extern "C" JNIEXPORT void JNICALL
Java_com_solum_engine_vfx_SolumVfxConstructionTimeline_nParticles(JNIEnv* env,jclass,jlong handle,jint layer,
        jdoubleArray definition,jfloatArray sourceMesh,jshortArray sourceIndices,jintArray vertexOwners) {
    using namespace solum::vfx::construction;
    auto fail=[&](){constructionFailure(env,"OWNER=VFX_CPP_CONSTRUCTION_PARTICLES REASON_CODE=COLD_BINDING INPUT_STATE=births_mesh_gradient EXPECTED=bounded_typed_particle_geometry ACTUAL=invalid ACTION_TAKEN=retain_previous_binding");};
    auto* slot=constructionSlot(handle);
    if(!slot||layer<0||size_t(layer)>=slot->geometry.size()||!definition||!sourceMesh||!sourceIndices||!vertexOwners){fail();return;}
    jsize n=env->GetArrayLength(definition),nf=env->GetArrayLength(sourceMesh),ni=env->GetArrayLength(sourceIndices);
    if(n<18||n>53400||nf<24||nf%8||nf/8>65535||ni<3||ni>49152||ni%3||env->GetArrayLength(vertexOwners)!=nf/8){fail();return;}
    try {
        std::vector<double> d(size_t(n),0);env->GetDoubleArrayRegion(definition,0,n,d.data());
        if(env->ExceptionCheck())return;
        for(size_t k=0;k<5;k++)if(!std::isfinite(d[k])||d[k]<0||d[k]!=std::floor(d[k])){fail();return;}
        if(d[0]>2||d[1]<1||d[1]>4096||d[2]>32||d[3]>8||d[4]>8){fail();return;}
        size_t count=size_t(d[1]),sizeKeys=size_t(d[2]),rgbKeys=size_t(d[3]),alphaKeys=size_t(d[4]);
        size_t base=5+count*13+sizeKeys*2+rgbKeys*5+alphaKeys*2;
        bool spin=d.size()==base+6+count*2;
        if((d.size()!=base&&d.size()!=base+6&&!spin)||(spin&&d[0]==0)){fail();return;}
        // One packed mesh is a draw group, NOT one simulated particle. Preserve
        // the existing mobile construction state envelope instead of allowing
        // packed populations to bypass the legacy256-state admission budget.
        size_t required=0;
        for(size_t i=0;i<slot->geometry.size();i++)
            required+=i==size_t(layer)?count:slot->geometry[i]?slot->geometry[i]->populationCount():1;
        if(required>256) {
            constructionFailure(env,"OWNER=VFX_CPP_CONSTRUCTION_PARTICLES REASON_CODE=NATIVE_STATE_BUDGET INPUT_STATE=packed_component_populations EXPECTED=at_most_256_states ACTUAL=would_exceed_capacity ACTION_TAKEN=retain_previous_binding");return;
        }
        std::vector<ParticleBirth> births(count);std::vector<Key> sizeCurve(sizeKeys),alpha(alphaKeys);
        std::vector<ParticleColorKey> rgb(rgbKeys);size_t at=5;
        for(auto& b:births) {
            b.birth=d[at++];b.life=d[at++];b.size=d[at++];b.drag=d[at++];
            for(double& x:b.position)x=d[at++];for(double& x:b.velocity)x=d[at++];for(double& x:b.gravity)x=d[at++];
        }
        for(auto& k:sizeCurve){k={d[at],d[at+1]};at+=2;}
        for(auto& c:rgb){c={d[at],d[at+1],d[at+2],d[at+3],d[at+4]};at+=5;}
        for(auto& k:alpha){k={d[at],d[at+1]};at+=2;}
        ParticleFade fade;
        if(d.size()>=base+6){fade={d[at],d[at+1],d[at+2],d[at+3],d[at+4],d[at+5]};at+=6;}
        if(spin)for(auto& b:births){b.rotation=d[at++];b.angularVelocity=d[at++];}
        std::vector<float> mesh(size_t(nf),0);std::vector<uint16_t> indices(size_t(ni),0);
        std::vector<uint32_t> owners(size_t(nf/8),0);
        env->GetFloatArrayRegion(sourceMesh,0,nf,mesh.data());
        env->GetShortArrayRegion(sourceIndices,0,ni,reinterpret_cast<jshort*>(indices.data()));
        env->GetIntArrayRegion(vertexOwners,0,nf/8,reinterpret_cast<jint*>(owners.data()));
        if(env->ExceptionCheck())return;
        auto candidate=std::make_unique<ParticleGeometry>();
        if(candidate->prepare(births.data(),count,mesh.data(),size_t(nf/8),indices.data(),size_t(ni),owners.data(),d[0]!=0,
                {sizeKeys?sizeCurve.data():nullptr,sizeKeys},rgb.data(),rgbKeys,alpha.data(),alphaKeys,fade,d[0]==2)!=GeometryError::OK){fail();return;}
        slot->geometry[size_t(layer)]=std::move(candidate);
    }catch(...){fail();}
}
static_assert(sizeof(solum::vfx::RibbonPathPoint)==24,"ribbon JNI layout changed");
static_assert(sizeof(solum::vfx::RibbonPose)==60,"ribbon pose JNI layout changed");
static_assert(sizeof(solum::vfx::RibbonUVMapping)==20,"ribbon UV JNI layout changed");
static_assert(sizeof(solum::vfx::RibbonTessellationStats)==40,"ribbon stats JNI layout changed");
static_assert(sizeof(solum::vfx::RibbonTessellationHistory)==24,"ribbon history JNI layout changed");
namespace {
void surfaceFailure(JNIEnv* env,const char* reason) {
    env->ThrowNew(env->FindClass("java/lang/IllegalArgumentException"),reason);
}
void* ribbonBuffer(JNIEnv* env,jobject buffer,size_t bytes,size_t alignment) {
    void* p=buffer?env->GetDirectBufferAddress(buffer):nullptr;
    return p && uintptr_t(p)%alignment==0 && env->GetDirectBufferCapacity(buffer)>=jlong(bytes)?p:nullptr;
}
bool overlaps(const void* a,size_t na,const void* b,size_t nb);
}
extern "C" JNIEXPORT jfloatArray JNICALL
Java_com_solum_engine_vfx_SolumVfxSurfaceNative_nDerive(JNIEnv* env,jclass,jfloatArray input,jshortArray inputIndices) {
    if(!input || !inputIndices)return nullptr;
    const jsize floats=env->GetArrayLength(input),indices=env->GetArrayLength(inputIndices);
    if(floats<24 || floats%8 || floats/8>65535 || indices<3 || indices>262144 || indices%3)return nullptr;
    float* mesh=env->GetFloatArrayElements(input,nullptr);
    jshort* elements=env->GetShortArrayElements(inputIndices,nullptr);
    if(!mesh || !elements) {
        if(mesh)env->ReleaseFloatArrayElements(input,mesh,JNI_ABORT);
        if(elements)env->ReleaseShortArrayElements(inputIndices,elements,JNI_ABORT);
        return nullptr;
    }
    std::vector<float> result;solum::vfx::SurfaceError error;
    try {error=solum::vfx::deriveSurfaceTangents(mesh,size_t(floats/8),
            reinterpret_cast<const uint16_t*>(elements),size_t(indices),result);}
    catch(...) {
        env->ReleaseFloatArrayElements(input,mesh,JNI_ABORT);
        env->ReleaseShortArrayElements(inputIndices,elements,JNI_ABORT);
        surfaceFailure(env,"OWNER=VFX_CPP_SURFACE REASON_CODE=COLD_STORAGE INPUT_STATE=mesh EXPECTED=bounded_frames ACTUAL=allocation_failed ACTION_TAKEN=reject_candidate");return nullptr;
    }
    env->ReleaseFloatArrayElements(input,mesh,JNI_ABORT);
    env->ReleaseShortArrayElements(inputIndices,elements,JNI_ABORT);
    if(error!=solum::vfx::SurfaceError::OK)return nullptr;
    auto output=env->NewFloatArray(jsize(result.size()));
    if(output)env->SetFloatArrayRegion(output,0,jsize(result.size()),result.data());
    return output;
}
extern "C" JNIEXPORT jint JNICALL
Java_com_solum_engine_vfx_SolumVfxSurfaceNative_nVersion(JNIEnv*,jclass) {return 1;}
extern "C" JNIEXPORT jint JNICALL
Java_com_solum_engine_vfx_SolumVfxSurfaceNative_nAppend(JNIEnv* env,jclass,
        jobject mesh,jobject frames,jobject colors,jobject sourceIndices,jint count,jint indexCount,
        jobject destination,jobject destinationIndices,jboolean wide,jint firstVertex,jint firstIndex,
        jint vertexCapacity,jint indexCapacity,jfloatArray uniform) {
    auto invalid=[&](){surfaceFailure(env,"OWNER=VFX_CPP_SURFACE REASON_CODE=DIRECT_STORAGE INPUT_STATE=indexed_batch EXPECTED=nonalias_bounded_native_buffers ACTUAL=invalid_capacity_or_storage ACTION_TAKEN=reject_without_append");return jint(-3);};
    if(count<3 || count>65535 || indexCount<3 || indexCount>262144 || indexCount%3
            || firstVertex<0 || firstIndex<0 || vertexCapacity<3 || vertexCapacity>262144
            || indexCapacity<3 || indexCapacity>262144 || !uniform || env->GetArrayLength(uniform)!=24)
        return invalid();
    const auto* vertices=static_cast<const float*>(ribbonBuffer(env,mesh,size_t(count)*32,4));
    const auto* tangents=static_cast<const float*>(ribbonBuffer(env,frames,size_t(count)*16,4));
    const auto* source=static_cast<const uint16_t*>(ribbonBuffer(env,sourceIndices,size_t(indexCount)*2,2));
    const auto* rgba=colors?static_cast<const float*>(ribbonBuffer(env,colors,size_t(count)*16,4)):nullptr;
    float* out=destination?static_cast<float*>(env->GetDirectBufferAddress(destination)):nullptr;
    void* indices=destinationIndices?env->GetDirectBufferAddress(destinationIndices):nullptr;
    if(!vertices || !tangents || !source || (colors && !rgba) || !out || !indices
            || uintptr_t(out)%4 || uintptr_t(indices)%(wide?4:2)
            || env->GetDirectBufferCapacity(destination)<jlong(vertexCapacity)*25
            || env->GetDirectBufferCapacity(destinationIndices)<indexCapacity)return invalid();
    const size_t outBytes=size_t(vertexCapacity)*100,indexBytes=size_t(indexCapacity)*(wide?4:2);
    const void* inputs[]={vertices,tangents,source,rgba};
    const size_t bytes[]={size_t(count)*32,size_t(count)*16,size_t(indexCount)*2,colors?size_t(count)*16:0};
    if(overlaps(out,outBytes,indices,indexBytes))return invalid();
    for(size_t i=0;i<4;i++)if(bytes[i] && (overlaps(out,outBytes,inputs[i],bytes[i])
                || overlaps(indices,indexBytes,inputs[i],bytes[i])))return invalid();
    float parameters[24];env->GetFloatArrayRegion(uniform,0,24,parameters);
    if(env->ExceptionCheck())return -3;
    const auto error=solum::vfx::appendLitSurface(vertices,tangents,rgba,size_t(count),source,size_t(indexCount),
        parameters,out,size_t(vertexCapacity),indices,size_t(indexCapacity),wide,firstVertex,firstIndex);
    if(error==solum::vfx::SurfaceError::CAPACITY)return -1;
    if(error==solum::vfx::SurfaceError::TRANSFORM)return -2;
    if(error!=solum::vfx::SurfaceError::OK) {
        surfaceFailure(env,"OWNER=VFX_CPP_SURFACE REASON_CODE=INPUT_VALUES INPUT_STATE=indexed_batch EXPECTED=finite_valid_mesh ACTUAL=invalid_values_or_indices ACTION_TAKEN=reject_without_append");return -3;
    }
    return firstIndex;
}
namespace {
bool overlaps(const void* a,size_t na,const void* b,size_t nb) {
    auto pa=uintptr_t(a),pb=uintptr_t(b);
    return pa<=pb?pb-pa<na:pa-pb<nb;
}
}
extern "C" JNIEXPORT void JNICALL
Java_com_solum_engine_vfx_SolumVfxMeshFacing_nRibbonUV(JNIEnv* env,jclass,
        jobject paths,jint total,jint first,jint points,jint distribution,jobject ages,jint particles,
        jboolean leadingSmooth,jboolean trailingSmooth,
        jfloat tiling,jfloat scaleU,jfloat scaleV,jfloat offsetU,jfloat offsetV,jobject destination) {
    auto fail=[&](const char* reason){env->ThrowNew(env->FindClass("java/lang/IllegalArgumentException"),reason);};
    if(total<2 || total>4096 || first<0 || points<2 || first>total-points){fail("vfx_ribbon_uv_group_range_invalid");return;}
    const auto* p=static_cast<const solum::vfx::RibbonPathPoint*>(ribbonBuffer(env,paths,size_t(total)*24,8));
    void* out=ribbonBuffer(env,destination,20,4);
    if(!p || !out || overlaps(out,20,p,size_t(total)*24)){fail("vfx_ribbon_uv_direct_storage_or_alias_invalid");return;}
    const auto* group=p+first;solum::vfx::RibbonUVMapping uv;
    float leading=0,trailing=0;
    if(leadingSmooth || trailingSmooth) {
        if(particles<1 || particles>4096){fail("vfx_ribbon_uv_age_population_invalid");return;}
        const float* normalized=static_cast<const float*>(ribbonBuffer(env,ages,size_t(particles)*4,4));
        if(!normalized || overlaps(out,20,normalized,size_t(particles)*4)) {fail("vfx_ribbon_uv_age_storage_invalid");return;}
        uint32_t indices[]={group[0].particle,group[1].particle,group[points-2].particle,group[points-1].particle};
        for(uint32_t index:indices)if(index>=uint32_t(particles)){fail("vfx_ribbon_uv_age_index_invalid");return;}
        if(!solum::vfx::ribbonSmoothEdgeOffsets(leadingSmooth,trailingSmooth,normalized[indices[0]],normalized[indices[1]],
                normalized[indices[2]],normalized[indices[3]],leading,trailing)){fail("vfx_ribbon_uv_age_values_invalid");return;}
    }
    if(!solum::vfx::prepareRibbonUV(static_cast<solum::vfx::RibbonUVDistribution>(distribution),size_t(points-1),
            float(group[points-1].distance),float(group[1].distance),float(group[points-2].distance),
            leading,trailing,tiling,scaleU,scaleV,offsetU,offsetV,uv)){fail("vfx_ribbon_uv_source_values_invalid");return;}
    std::memcpy(out,&uv,20);
}
extern "C" JNIEXPORT jint JNICALL
Java_com_solum_engine_vfx_SolumVfxMeshFacing_nRibbonPrepare(JNIEnv* env,jclass,
        jobject positions,jobject identity,jobject sortKeys,jobject attributes,jint particles,
        jfloat minimumSegment,jfloat tension,jboolean twist,jobject order,jobject paths,
        jobject groupInfo,jobject frameStats) {
    auto fail=[&](const char* reason){env->ThrowNew(env->FindClass("java/lang/IllegalArgumentException"),reason);};
    if(particles<0 || particles>4096){fail("vfx_ribbon_prepare_population_invalid");return -1;}
    size_t n=size_t(particles);
    const float* p=static_cast<const float*>(ribbonBuffer(env,positions,n*12,4));
    const auto* ids=static_cast<const solum::vfx::RibbonIdentity*>(ribbonBuffer(env,identity,n*8,4));
    const float* keys=static_cast<const float*>(ribbonBuffer(env,sortKeys,n*4,4));
    const float* attrs=static_cast<const float*>(ribbonBuffer(env,attributes,n*96,4));
    auto* sorted=static_cast<uint32_t*>(ribbonBuffer(env,order,n*4,4));
    auto* out=static_cast<solum::vfx::RibbonPathPoint*>(ribbonBuffer(env,paths,n*24,8));
    auto* groups=static_cast<uint32_t*>(ribbonBuffer(env,groupInfo,n*8,4));
    void* statsOut=ribbonBuffer(env,frameStats,40,8);
    if(!p || !ids || !keys || !attrs || !sorted || !out || !groups || !statsOut) {
        fail("vfx_ribbon_prepare_direct_storage_invalid");return -1;
    }
    const void* inputs[]={p,ids,keys,attrs};const size_t inBytes[]={n*12,n*8,n*4,n*96};
    const void* outputs[]={sorted,out,groups,statsOut};const size_t outBytes[]={n*4,n*24,n*8,40};
    for(int i=0;i<4;i++) {
        for(int j=0;j<4;j++)if(overlaps(outputs[i],outBytes[i],inputs[j],inBytes[j])) {
            fail("vfx_ribbon_prepare_input_output_alias");return -1;
        }
        for(int j=0;j<i;j++)if(overlaps(outputs[i],outBytes[i],outputs[j],outBytes[j])) {
            fail("vfx_ribbon_prepare_output_alias");return -1;
        }
    }
    if(!solum::vfx::sortRibbonParticles(ids,keys,n,sorted,n)) {fail("vfx_ribbon_prepare_source_sort_invalid");return -1;}
    solum::vfx::RibbonTessellationStats stats;size_t first=0,pointCount=0,groupCount=0;
    while(first<n) {
        size_t end=first+1;const auto id=ids[sorted[first]];
        while(end<n && ids[sorted[end]].index==id.index && ids[sorted[end]].acquireTag==id.acquireTag)end++;
        int points=solum::vfx::prepareRibbonPath(p,n,sorted+first,end-first,minimumSegment,tension,out+pointCount,n-pointCount);
        if(points<0 || !solum::vfx::accumulateRibbonStats(p,n,out+pointCount,size_t(points),attrs,twist,minimumSegment,stats)) {
            fail("vfx_ribbon_prepare_source_group_invalid");return -1;
        }
        groups[groupCount*2]=uint32_t(pointCount);groups[groupCount*2+1]=uint32_t(points);
        pointCount+=size_t(points);groupCount++;first=end;
    }
    std::memcpy(statsOut,&stats,40);return jint(groupCount);
}
extern "C" JNIEXPORT void JNICALL
Java_com_solum_engine_vfx_SolumVfxMeshFacing_nRibbonStats(JNIEnv* env,jclass,
        jobject positions,jint particles,jobject path,jint points,jobject attributes,
        jboolean twist,jfloat minimumSegmentCm,jobject destination) {
    auto fail=[&](const char* reason){env->ThrowNew(env->FindClass("java/lang/IllegalArgumentException"),reason);};
    if(particles<0 || particles>4096 || points<0 || points>particles){fail("vfx_ribbon_stats_count_invalid");return;}
    size_t pc=size_t(particles),n=size_t(points);
    auto* p=static_cast<const float*>(ribbonBuffer(env,positions,pc*12,4));
    auto* r=static_cast<const solum::vfx::RibbonPathPoint*>(ribbonBuffer(env,path,n*24,8));
    auto* a=static_cast<const float*>(ribbonBuffer(env,attributes,pc*96,4));
    void* out=ribbonBuffer(env,destination,40,8);
    if(!p || !r || !a || !out || overlaps(out,40,p,pc*12) || overlaps(out,40,r,n*24) || overlaps(out,40,a,pc*96)) {
        fail("vfx_ribbon_stats_direct_storage_or_alias_invalid");return;
    }
    solum::vfx::RibbonTessellationStats stats;std::memcpy(&stats,out,40);
    if(!solum::vfx::accumulateRibbonStats(p,pc,r,n,a,twist,minimumSegmentCm,stats)) {fail("vfx_ribbon_stats_source_values_invalid");return;}
    std::memcpy(out,&stats,40);
}
extern "C" JNIEXPORT jint JNICALL
Java_com_solum_engine_vfx_SolumVfxMeshFacing_nRibbonTessellation(JNIEnv* env,jclass,
        jobject input,jobject history,jboolean twist,jfloat distanceSquared,jfloat lodFactor,
        jint maximum,jfloat minAngle,jfloat screenPercentage,jboolean constant,jboolean enabled,jfloat minimumDisplacementError) {
    auto fail=[&](const char* reason){env->ThrowNew(env->FindClass("java/lang/IllegalArgumentException"),reason);};
    void* statsInput=ribbonBuffer(env,input,40,8);void* stateOutput=ribbonBuffer(env,history,24,8);
    if(!statsInput || !stateOutput || overlaps(statsInput,40,stateOutput,24)) {fail("vfx_ribbon_history_direct_storage_invalid");return -1;}
    solum::vfx::RibbonTessellationStats stats;solum::vfx::RibbonTessellationHistory state;
    std::memcpy(&stats,statsInput,40);std::memcpy(&state,stateOutput,24);
    if(!solum::vfx::updateRibbonTessellation(state,stats,twist)){fail("vfx_ribbon_history_source_stats_invalid");return -1;}
    int factor=solum::vfx::ribbonTessellationFactor(state,distanceSquared,lodFactor,maximum,minAngle,screenPercentage,constant,enabled,minimumDisplacementError);
    if(factor<1){fail("vfx_ribbon_tessellation_current_view_invalid");return -1;}
    std::memcpy(stateOutput,&state,24);return factor;
}
extern "C" JNIEXPORT void JNICALL
Java_com_solum_engine_vfx_SolumVfxMeshFacing_nRibbonOrder(JNIEnv* env,jclass,
        jobject identity,jobject sortKeys,jint particles,jobject destination) {
    auto fail=[&](const char* reason){env->ThrowNew(env->FindClass("java/lang/IllegalArgumentException"),reason);};
    if(particles<0 || particles>4096){fail("vfx_ribbon_order_population_invalid");return;}
    size_t count=size_t(particles);
    auto* ids=static_cast<const solum::vfx::RibbonIdentity*>(ribbonBuffer(env,identity,count*8,4));
    auto* keys=static_cast<const float*>(ribbonBuffer(env,sortKeys,count*4,4));
    auto* out=static_cast<uint32_t*>(ribbonBuffer(env,destination,count*4,4));
    if(!ids || !keys || !out || overlaps(out,count*4,ids,count*8) || overlaps(out,count*4,keys,count*4)) {
        fail("vfx_ribbon_order_direct_storage_or_alias_invalid");return;
    }
    if(!solum::vfx::sortRibbonParticles(ids,keys,count,out,count))fail("vfx_ribbon_order_source_keys_invalid");
}
extern "C" JNIEXPORT void JNICALL
Java_com_solum_engine_vfx_SolumVfxMeshFacing_nRibbonQuad(JNIEnv* env,jclass,
        jobject positions,jint particles,jobject path,jint points,jint segment,jint groupFirst,
        jfloat alpha0,jfloat alpha1,jobject owner,jobject camera,jobject attributes,
        jobject uv,jint distribution,jboolean sourceFrame,jboolean flipV,jobject corners,jobject banks) {
    auto fail=[&](const char* reason){env->ThrowNew(env->FindClass("java/lang/IllegalArgumentException"),reason);};
    if(particles<1 || particles>4096 || points<2 || points>particles || segment<0 || segment>=points-1
            || groupFirst<0 || groupFirst>segment) {
        fail("vfx_ribbon_quad_source_range_invalid");return;
    }
    const size_t positionBytes=size_t(particles)*12,pathBytes=size_t(points)*24,attributeBytes=size_t(particles)*96;
    auto* p=static_cast<const float*>(ribbonBuffer(env,positions,positionBytes,4));
    auto* r=static_cast<const solum::vfx::RibbonPathPoint*>(ribbonBuffer(env,path,pathBytes,8));
    void* poseInput=ribbonBuffer(env,owner,60,4);
    auto* view=static_cast<const float*>(ribbonBuffer(env,camera,12,4));
    auto* attrs=static_cast<const float*>(ribbonBuffer(env,attributes,attributeBytes,4));
    void* uvInput=ribbonBuffer(env,uv,20,4);
    auto* out=static_cast<float*>(ribbonBuffer(env,corners,272,4));
    auto* material=static_cast<float*>(ribbonBuffer(env,banks,288,4));
    if(!p || !r || !poseInput || !view || !attrs || !uvInput || !out || !material) {
        fail("vfx_ribbon_quad_direct_storage_invalid");return;
    }
    const void* inputs[]={p,r,poseInput,view,attrs,uvInput};
    const size_t sizes[]={positionBytes,pathBytes,60,12,attributeBytes,20};
    bool alias=overlaps(out,272,material,288);
    for(int i=0;i<6;i++)alias=alias || overlaps(out,272,inputs[i],sizes[i]) || overlaps(material,288,inputs[i],sizes[i]);
    if(alias){fail("vfx_ribbon_quad_storage_alias");return;}
    const auto& a=r[segment];const auto& b=r[segment+1];
    if(a.particle>=uint32_t(particles) || b.particle>=uint32_t(particles)) {
        fail("vfx_ribbon_quad_particle_index_invalid");return;
    }
    solum::vfx::RibbonPose pose;solum::vfx::RibbonUVMapping mapping;
    std::memcpy(&pose,poseInput,60);std::memcpy(&mapping,uvInput,20);
    const float* aa=attrs+a.particle*24;const float* bb=attrs+b.particle*24;
    if(!solum::vfx::emitRibbonQuad(p,a,b,alpha0,alpha1,pose,view,aa[0],bb[0],aa[1],bb[1],
            aa+2,bb+2,aa+6,bb+6,mapping,static_cast<solum::vfx::RibbonUVDistribution>(distribution),
            size_t(segment-groupFirst),sourceFrame,flipV,out,material))
        fail("vfx_ribbon_quad_source_profile_or_values_invalid");
}
extern "C" JNIEXPORT jint JNICALL
Java_com_solum_engine_vfx_SolumVfxMeshFacing_nRibbonPath(JNIEnv* env,jclass,
        jobject positions,jint particleCount,jobject order,jint count,
        jfloat minimumSegment,jfloat tension,jobject destination) {
    if(particleCount<0 || count<0 || count>particleCount) {
        env->ThrowNew(env->FindClass("java/lang/IllegalArgumentException"),"vfx_ribbon_path_count_invalid");return -1;
    }
    const auto pc=size_t(particleCount),n=size_t(count);
    auto* p=positions?static_cast<float*>(env->GetDirectBufferAddress(positions)):nullptr;
    auto* indices=order?static_cast<uint32_t*>(env->GetDirectBufferAddress(order)):nullptr;
    auto* out=destination?static_cast<solum::vfx::RibbonPathPoint*>(env->GetDirectBufferAddress(destination)):nullptr;
    // ByteBuffers only. Java transport fixes native order and zero-based storage.
    if(!p || !indices || !out || uintptr_t(p)%alignof(float)
            || uintptr_t(indices)%alignof(uint32_t) || uintptr_t(out)%alignof(solum::vfx::RibbonPathPoint)
            || env->GetDirectBufferCapacity(positions)<jlong(pc*3*sizeof(float))
            || env->GetDirectBufferCapacity(order)<jlong(n*sizeof(uint32_t))
            || env->GetDirectBufferCapacity(destination)<jlong(n*sizeof(solum::vfx::RibbonPathPoint))) {
        env->ThrowNew(env->FindClass("java/lang/IllegalArgumentException"),"vfx_ribbon_path_direct_storage_invalid");return -1;
    }
    int result=solum::vfx::prepareRibbonPath(p,pc,indices,n,minimumSegment,tension,out,n);
    if(result<0)env->ThrowNew(env->FindClass("java/lang/IllegalArgumentException"),"vfx_ribbon_path_source_input_invalid");
    return result;
}
extern "C" JNIEXPORT void JNICALL
Java_com_solum_engine_vfx_SolumVfxMeshFacing_nCameraPosition(JNIEnv* env,jclass,
        jfloatArray destination,jfloat cx,jfloat cy,jfloat cz,jfloat px,jfloat py,jfloat pz,
        jboolean local,jfloat rx,jfloat ry,jfloat rz,jfloat ux,jfloat uy,jfloat uz,
        jfloat fx,jfloat fy,jfloat fz) {
    if(!destination||env->GetArrayLength(destination)<9) {
        env->ThrowNew(env->FindClass("java/lang/IllegalArgumentException"),"vfx_mesh_camera_position_destination_invalid");return;
    }
    float rotation[9],owner[9]={rx,ry,rz,ux,uy,uz,fx,fy,fz};
    env->GetFloatArrayRegion(destination,0,9,rotation);
    if(env->ExceptionCheck())return;
    if(!solum::vfx::cameraPositionFacing(rotation,cx,cy,cz,px,py,pz,local?owner:nullptr)) {
        env->ThrowNew(env->FindClass("java/lang/IllegalStateException"),"vfx_mesh_camera_position_basis_invalid");return;
    }
    env->SetFloatArrayRegion(destination,0,9,rotation);
}
