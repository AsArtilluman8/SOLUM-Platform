// JNI boundary of the Orrery light layer (cold DTO, one call per frame, no allocation on the C++ side).
// Java: com.solum.engine.environment.p63.SolumOrreryNative.
#include <jni.h>
#include "SolumOrreryFrame.h"
#include "SolumOrreryMobileDome.h"

extern "C" JNIEXPORT jboolean JNICALL
Java_com_solum_engine_environment_p63_SolumOrreryNative_renderCloudDome(
        JNIEnv* env, jclass, jfloatArray input, jobject rgba, jobject depth) {
    using namespace solum::orrery::mobile;
    if (!input || env->GetArrayLength(input) != inputCount || !rgba || !depth
            || env->GetDirectBufferCapacity(rgba) != jlong(texels*4*sizeof(float))
            || env->GetDirectBufferCapacity(depth) != jlong(texels*sizeof(float))) return JNI_FALSE;
    auto* out = static_cast<float*>(env->GetDirectBufferAddress(rgba));
    auto* distances = static_cast<float*>(env->GetDirectBufferAddress(depth));
    if (!out || !distances || out == distances) return JNI_FALSE;
    float data[inputCount];
    env->GetFloatArrayRegion(input, 0, inputCount, data);
    if (env->ExceptionCheck()) return JNI_FALSE;
    try { return render(data,out,distances) ? JNI_TRUE : JNI_FALSE; }
    catch (...) { return JNI_FALSE; }
}

extern "C" JNIEXPORT jboolean JNICALL
Java_com_solum_engine_environment_p63_SolumOrreryNative_evaluateLight(JNIEnv* env, jclass, jfloatArray in, jfloatArray out) {
    using namespace solum::orrery;
    if (!in || !out || env->GetArrayLength(in) < kLightInputCount || env->GetArrayLength(out) < kLightOutputCount) return JNI_FALSE;
    float i[kLightInputCount], o[kLightOutputCount];
    env->GetFloatArrayRegion(in, 0, kLightInputCount, i);
    OrreryLightOptions opt;
    opt.applyAtmosphere = i[25] != 0.0f;
    packLightOutput(evaluateLight(unpackLightInputs(i), opt), o);
    env->SetFloatArrayRegion(out, 0, kLightOutputCount, o);
    return JNI_TRUE;
}

extern "C" JNIEXPORT jint JNICALL
Java_com_solum_engine_environment_p63_SolumOrreryNative_abiVersion(JNIEnv*, jclass) {
    return solum::orrery::kLightInputCount * 1000 + solum::orrery::kLightOutputCount;
}
