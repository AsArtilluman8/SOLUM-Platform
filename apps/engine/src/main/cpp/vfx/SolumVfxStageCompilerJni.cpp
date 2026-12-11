// Cold source compiler transport only. No Engine or particle state ownership.
#include "SolumVfxStageShaderCompiler.h"
#include <jni.h>
namespace {
jbyteArray bytes(JNIEnv* env,std::vector<uint8_t> const& value) {
    auto out=env->NewByteArray(jsize(value.size()));
    if(out&&!value.empty())env->SetByteArrayRegion(out,0,jsize(value.size()),reinterpret_cast<jbyte const*>(value.data()));
    return out;
}
}
extern "C" JNIEXPORT jint JNICALL
Java_com_solum_engine_vfx_SolumVfxNativeStageCompiler_nApi(JNIEnv*,jclass){return 1;}
extern "C" JNIEXPORT jbyteArray JNICALL
Java_com_solum_engine_vfx_SolumVfxNativeStageCompiler_nCompile(JNIEnv* env,jclass type,jbyteArray input,jint capacity) {
    try {
        if(!input||capacity<1||capacity>4096)throw std::runtime_error("STAGE_NATIVE_SOURCE_OR_CAPACITY");
        auto size=env->GetArrayLength(input);
        if(size<1||size>65536)throw std::runtime_error("AUTHORED_PROGRAM_BYTE_BUDGET");
        std::string source(size,'\0');env->GetByteArrayRegion(input,0,size,reinterpret_cast<jbyte*>(source.data()));
        if(env->ExceptionCheck())return nullptr;
        auto result=solum::vfx::StageShaderCompilation::compile(source);
        auto stringType=env->FindClass("java/lang/String");if(!stringType)return nullptr;
        auto names=env->NewObjectArray(jsize(result.source.fields.size()),stringType,nullptr);if(!names)return nullptr;
        std::vector<uint8_t> meta,seed;
        for(size_t i=0;i<result.source.fields.size();++i) {
            auto const& field=result.source.fields[i];auto name=env->NewStringUTF(field.name.c_str());
            if(!name)return nullptr;env->SetObjectArrayElement(names,jsize(i),name);env->DeleteLocalRef(name);
            if(env->ExceptionCheck())return nullptr;
            meta.push_back(field.shape.kind=="float"?0:field.shape.kind=="int"?1:2);meta.push_back(uint8_t(field.shape.width));
            for(uint32_t word:field.seed)for(int byte=0;byte<4;++byte)seed.push_back(uint8_t(word>>(8*byte)));
        }
        auto m=bytes(env,meta),s=bytes(env,seed),ports=bytes(env,result.source.portCache),frames=bytes(env,result.source.frameCache);
        auto initialize=bytes(env,result.binaries[0]),update=bytes(env,result.binaries[1]);
        if(env->ExceptionCheck()||!m||!s||!ports||!frames||!initialize||!update)return nullptr;
        if(!result.source.particleCache.empty()) {
            auto resources=bytes(env,result.source.resourceCache),particles=bytes(env,result.source.particleCache);
            if(!resources||!particles||env->ExceptionCheck())return nullptr;
            auto package=env->GetStaticMethodID(type,"makePacketWithParticleInput","([BI[Ljava/lang/String;[B[B[B[B[B[B[B[B)[B");
            if(!package)return nullptr;
            return static_cast<jbyteArray>(env->CallStaticObjectMethod(type,package,input,capacity,names,m,s,ports,frames,resources,particles,initialize,update));
        }
        if(!result.source.resourceCache.empty()) {
            auto resources=bytes(env,result.source.resourceCache);if(!resources||env->ExceptionCheck())return nullptr;
            auto package=env->GetStaticMethodID(type,"makePacketWithResources","([BI[Ljava/lang/String;[B[B[B[B[B[B[B)[B");
            if(!package)return nullptr;
            return static_cast<jbyteArray>(env->CallStaticObjectMethod(type,package,input,capacity,names,m,s,ports,frames,resources,initialize,update));
        }
        auto package=env->GetStaticMethodID(type,"makePacket","([BI[Ljava/lang/String;[B[B[B[B[B[B)[B");
        if(!package)return nullptr;
        return static_cast<jbyteArray>(env->CallStaticObjectMethod(type,package,input,capacity,names,m,s,ports,frames,initialize,update));
    }catch(std::exception const& error) {
        if(!env->ExceptionCheck())env->ThrowNew(env->FindClass("java/lang/IllegalArgumentException"),error.what());
        return nullptr;
    }
}
