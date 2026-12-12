// JNI bridge for com.solum.engine.physics.SolumBox3DPhysicsBackend (libsolum_box3d_physics.so).
// Same wire format as the Jolt P2 bridge: world handle = jlong pointer, body = {id, generation}.
#include <jni.h>

#include <cmath>

#include "solum_box3d_world.h"

using solum::box3d::BodyKind;
using solum::box3d::World;

namespace {
World* from_handle(jlong handle) { return reinterpret_cast<World*>(handle); }

bool copy_matrix(JNIEnv* e, jfloatArray array, float out[16]) {
    if (!array || e->GetArrayLength(array) != 16) return false;
    e->GetFloatArrayRegion(array, 0, 16, out);
    return !e->ExceptionCheck();
}

bool valid_ref(jlong id, jlong generation) {
    return id > 0 && id <= 0xffffffffLL && generation > 0;
}
}  // namespace

#define B3_JNI(ret, name) \
    extern "C" JNIEXPORT ret JNICALL Java_com_solum_engine_physics_SolumBox3DPhysicsBackend_##name

B3_JNI(jlong, nativeCreateWorld)(JNIEnv*, jclass) {
    try {
        return reinterpret_cast<jlong>(World::create().release());
    } catch (...) {
        return 0;
    }
}

B3_JNI(void, nativeDestroyWorld)(JNIEnv*, jclass, jlong handle) { delete from_handle(handle); }

B3_JNI(jboolean, nativeIsReady)(JNIEnv*, jclass, jlong handle) {
    World* w = from_handle(handle);
    return w && w->ready() ? JNI_TRUE : JNI_FALSE;
}

B3_JNI(jlongArray, nativeCreateBoxBody)(JNIEnv* e, jclass, jlong handle, jint kind, jfloat hx,
                                        jfloat hy, jfloat hz, jdouble mass, jfloat friction,
                                        jfloat restitution, jfloatArray matrix) {
    World* w = from_handle(handle);
    float m[16];
    if (!w || kind < 0 || kind > 2 || !copy_matrix(e, matrix, m)) return nullptr;
    uint32_t id = 0;
    uint64_t generation = 0;
    if (!w->createBox(static_cast<BodyKind>(kind), hx, hy, hz, mass, friction, restitution, m, id,
                      generation))
        return nullptr;
    jlong data[] = {jlong(id), jlong(generation)};
    jlongArray result = e->NewLongArray(2);
    if (result) e->SetLongArrayRegion(result, 0, 2, data);
    else w->destroy(id, generation);
    return result;
}

B3_JNI(jboolean, nativeDestroyBody)(JNIEnv*, jclass, jlong handle, jlong id, jlong generation) {
    World* w = from_handle(handle);
    return w && valid_ref(id, generation) && w->destroy(uint32_t(id), uint64_t(generation))
               ? JNI_TRUE : JNI_FALSE;
}

B3_JNI(jboolean, nativeStep)(JNIEnv*, jclass, jlong handle, jfloat dt) {
    World* w = from_handle(handle);
    return w && w->step(dt) ? JNI_TRUE : JNI_FALSE;
}

B3_JNI(jlong, nativeCurrentTick)(JNIEnv*, jclass, jlong handle) {
    World* w = from_handle(handle);
    return w ? jlong(w->tick()) : 0;
}

B3_JNI(jfloatArray, nativeReadRigidSnapshot)(JNIEnv* e, jclass, jlong handle, jlong id,
                                             jlong generation) {
    World* w = from_handle(handle);
    float m[16];
    if (!w || !valid_ref(id, generation) || !w->readPose(uint32_t(id), uint64_t(generation), m))
        return nullptr;
    jfloatArray result = e->NewFloatArray(16);
    if (result) e->SetFloatArrayRegion(result, 0, 16, m);
    return result;
}

B3_JNI(jdoubleArray, nativeReadBodyProperties)(JNIEnv* e, jclass, jlong handle, jlong id,
                                               jlong generation) {
    World* w = from_handle(handle);
    double v[3];
    if (!w || !valid_ref(id, generation) ||
        !w->readProperties(uint32_t(id), uint64_t(generation), v))
        return nullptr;
    jdoubleArray result = e->NewDoubleArray(3);
    if (result) e->SetDoubleArrayRegion(result, 0, 3, v);
    return result;
}

B3_JNI(jboolean, nativeSetKinematicTarget)(JNIEnv* e, jclass, jlong handle, jlong id,
                                           jlong generation, jfloatArray matrix) {
    World* w = from_handle(handle);
    float m[16];
    return w && valid_ref(id, generation) && copy_matrix(e, matrix, m) &&
                   w->setKinematicTarget(uint32_t(id), uint64_t(generation), m)
               ? JNI_TRUE : JNI_FALSE;
}

B3_JNI(jboolean, nativeSetStaticTransformAtSafeBoundary)(JNIEnv* e, jclass, jlong handle,
                                                         jlong id, jlong generation,
                                                         jfloatArray matrix) {
    World* w = from_handle(handle);
    float m[16];
    return w && valid_ref(id, generation) && copy_matrix(e, matrix, m) &&
                   w->setStaticTransform(uint32_t(id), uint64_t(generation), m)
               ? JNI_TRUE : JNI_FALSE;
}

// input: origin xyz, displacement xyz. Output {hit(0/1), id, generation, fraction, point xyz,
// normal xyz}; null = rejected input (never a fake empty result).
B3_JNI(jdoubleArray, nativeRaycast)(JNIEnv* e, jclass, jlong handle, jfloatArray input) {
    World* w = from_handle(handle);
    if (!w || !input || e->GetArrayLength(input) != 6) return nullptr;
    float in[6];
    e->GetFloatArrayRegion(input, 0, 6, in);
    solum::box3d::RayHit hit;
    const int r = w->raycastClosest(in, in + 3, hit);
    if (r < 0) return nullptr;
    double out[10] = {double(r), double(hit.bodyId), double(hit.bodyGeneration), hit.fraction,
                      hit.point[0], hit.point[1], hit.point[2],
                      hit.normal[0], hit.normal[1], hit.normal[2]};
    jdoubleArray result = e->NewDoubleArray(10);
    if (result) e->SetDoubleArrayRegion(result, 0, 10, out);
    return result;
}

B3_JNI(jdoubleArray, nativeDrainContactsPacked)(JNIEnv* e, jclass, jlong handle) {
    World* w = from_handle(handle);
    if (!w) return nullptr;
    auto data = w->drainContactsPacked();
    auto result = e->NewDoubleArray(data.size());
    if (result && !data.empty()) e->SetDoubleArrayRegion(result, 0, data.size(), data.data());
    return result;
}
