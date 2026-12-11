#include "SolumMatterCore.h"
#include "SolumMatterFluid.h"
#include <jni.h>
#include <utility>

namespace {
using namespace solum::matter;
std::string text(JNIEnv* env, jstring value) {
    require(value != nullptr, "TEXT_REQUIRED");
    const char* chars = env->GetStringUTFChars(value, nullptr);
    if (!chars) throw std::runtime_error("JNI_STRING_UNAVAILABLE");
    std::string result;
    try { result = chars; } catch (...) { env->ReleaseStringUTFChars(value, chars); throw; }
    env->ReleaseStringUTFChars(value, chars); return result;
}
Profile input(JNIEnv* env, jstring id, jlong revision, jdouble density,
        jfloat friction, jfloat restitution, jstring provenance) {
    require(id && env->GetStringLength(id) >= 1 && env->GetStringLength(id) <= 128, "ID_INVALID");
    require(provenance && env->GetStringLength(provenance) <= 1024, "PROVENANCE_REQUIRED");
    if (provenance) {
        const jchar* chars = env->GetStringChars(provenance, nullptr);
        if (!chars) throw std::runtime_error("JNI_STRING_UNAVAILABLE");
        bool nonblank = false;
        for (jsize i=0; i<env->GetStringLength(provenance); ++i) if(chars[i]>32) {nonblank=true;break;}
        env->ReleaseStringChars(provenance,chars);
        require(nonblank,"PROVENANCE_REQUIRED");
    }
    Profile p {text(env,id), revision, density, friction, restitution, text(env,provenance)};
    validate(p); return p;
}
void reject(JNIEnv* env, const std::exception& error, const char* exception_type="java/lang/IllegalArgumentException") {
    if (env->ExceptionCheck()) return;
    std::string receipt = std::string("OWNER=MatterNative;REASON_CODE=") + error.what()
        + ";INPUT_STATE=authored_data;EXPECTED=valid_SI_contract;ACTUAL=rejected;ACTION_TAKEN=KEEP_SOURCE";
    jclass type=env->FindClass(exception_type);
    if(type) {env->ThrowNew(type,receipt.c_str());env->DeleteLocalRef(type);}
}
}
#define JNI_METHOD(name) Java_com_solum_engine_matter_SolumMatterNative_##name
extern "C" JNIEXPORT jdoubleArray JNICALL JNI_METHOD(boxConstruction)(JNIEnv* e,jclass,
        jfloat hx,jfloat hy,jfloat hz,jdouble density,jfloat wall,jboolean full,jdouble contents) {
    try {
        auto c=box_construction(hx,hy,hz,density,wall,full,contents);
        double values[]={c.mass_kg,c.outer_volume_m3,c.material_volume_m3,c.cavity_volume_m3,
            c.inertia_kg_m2[0],c.inertia_kg_m2[1],c.inertia_kg_m2[2]};
        jdoubleArray result=e->NewDoubleArray(7);if(result)e->SetDoubleArrayRegion(result,0,7,values);
        return result;
    }catch(const std::exception& error){reject(e,error);return nullptr;}
}
extern "C" JNIEXPORT void JNICALL JNI_METHOD(validateFluidPlane)(JNIEnv* e,jclass,
        jdouble y,jdouble density,jfloat linear,jfloat angular) {
    try{validate(FluidPlane{y,density,linear,angular});}
    catch(const std::exception& error){reject(e,error);}
}
extern "C" JNIEXPORT void JNICALL JNI_METHOD(validateProfile)(JNIEnv* e,jclass,jstring id,jlong r,jdouble d,jfloat f,jfloat b,jstring p) {
    try {input(e,id,r,d,f,b,p);} catch(const std::exception& error){reject(e,error);}
}
extern "C" JNIEXPORT jlong JNICALL JNI_METHOD(nextRevision)(JNIEnv* e,jclass,jlong revision) {
    try{return next_revision(revision);}catch(const std::exception& error){reject(e,error);return 0;}
}
extern "C" JNIEXPORT jdouble JNICALL JNI_METHOD(bindMass)(JNIEnv* e,jclass,jstring id,jlong r,jdouble d,jfloat f,jfloat b,jstring p,jdouble value,jboolean solid,jboolean certified) {
    try {auto profile=input(e,id,r,d,f,b,p);return solid ? solid_mass(profile,value,certified).mass_kg : explicit_mass(profile,value).mass_kg;}
    catch(const std::exception& error){reject(e,error);return 0;}
}
extern "C" JNIEXPORT jdouble JNICALL JNI_METHOD(boxVolume)(JNIEnv* e,jclass,jfloat x,jfloat y,jfloat z) {
    try{return box_volume(x,y,z);}catch(const std::exception& error){reject(e,error);return 0;}
}
extern "C" JNIEXPORT void JNICALL JNI_METHOD(validateSolidMass)(JNIEnv* e,jclass,jstring id,jlong r,jdouble d,jfloat f,jfloat b,jstring p,jdouble volume,jdouble kg) {
    try{validate_solid_binding(input(e,id,r,d,f,b,p),volume,kg);}catch(const std::exception& error){reject(e,error);}
}
extern "C" JNIEXPORT void JNICALL JNI_METHOD(requireEditable)(JNIEnv* e,jclass,jboolean running) {
    try{require_editable(running);}catch(const std::exception& error){reject(e,error,"java/lang/IllegalStateException");}
}
extern "C" JNIEXPORT jint JNICALL JNI_METHOD(catalogueCount)(JNIEnv*,jclass) {return kPresets.size();}
extern "C" JNIEXPORT jobjectArray JNICALL JNI_METHOD(catalogueRow)(JNIEnv* e,jclass,jint index) {
    try {
        require(index>=0 && static_cast<size_t>(index)<kPresets.size(),"CATALOGUE_INDEX_INVALID");
        const auto& p=kPresets[index];
        const std::array<std::string,7> values {p.id,p.label,p.family,std::to_string(p.density),
            std::to_string(p.friction),std::to_string(p.restitution),kProvenance};
        jclass string=e->FindClass("java/lang/String");if(!string)return nullptr;
        jobjectArray result=e->NewObjectArray(values.size(),string,nullptr);e->DeleteLocalRef(string);
        if(!result)return nullptr;
        for(size_t i=0;i<values.size();++i){
            jstring value=e->NewStringUTF(values[i].c_str());if(!value)return nullptr;
            e->SetObjectArrayElement(result,i,value);e->DeleteLocalRef(value);
            if(e->ExceptionCheck())return nullptr;
        }
        return result;
    }catch(const std::exception& error){reject(e,error);return nullptr;}
}
