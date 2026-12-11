// Bounded bridge into the PUBLIC ColorGrading / ToneMapper integration.
// Does not alter Filament rendering, material programs or global defaults.
#include <jni.h>
#include <filament/Engine.h>
#include <filament/ColorGrading.h>
#include "SolumSourceFilmToneMapper.h"

extern "C" JNIEXPORT jlong JNICALL
Java_com_google_android_filament_SolumSourceViewColorGrading_nCreate(
        JNIEnv* env, jclass, jlong enginePointer, jfloatArray controls) {
    if(!enginePointer || !controls || env->GetArrayLength(controls)!=8) return 0;
    float v[8];env->GetFloatArrayRegion(controls,0,8,v);
    if(env->ExceptionCheck()) return 0;
    solum::SourceFilmParameters p;
    p.slope=v[0];p.toe=v[1];p.shoulder=v[2];p.blackClip=v[3];p.whiteClip=v[4];
    p.blueCorrection=v[5];p.expandGamut=v[6];p.toneAmount=v[7];
    if(!p.valid()) return 0;
    auto* engine=reinterpret_cast<filament::Engine*>(enginePointer);
    solum::SourceFilmToneMapper mapper(p);
    // build() finishes LUT generation before returning. Only the generated LUT
    // remains owned by Engine; the stack mapper is never a deferred callback.
    return reinterpret_cast<jlong>(filament::ColorGrading::Builder()
        .toneMapper(&mapper)
        .quality(filament::ColorGrading::QualityLevel::MEDIUM)
        .gamutMapping(false).luminanceScaling(false).build(*engine));
}
