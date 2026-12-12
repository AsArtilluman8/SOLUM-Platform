// The only SOLUM file that calls the Box3D API. Box3D follows the Box2D v3 C API style
// (ids by value, *Def structs with b3Default*Def()). Where the exact upstream spelling is not
// certain, CMakeLists.txt compile-probes the real headers and writes solum_b3_config.h; this file
// uses only confirmed spellings and stops with #error naming the missing piece otherwise.
#include "solum_box3d_world.h"

#include "solum_b3_config.h"

#include <cmath>
#include <cstring>

#if !SOLUM_B3_CORE
#error "Box3D core API differs (world/body/shape calls in SOLUM_B3_CORE probe)"
#endif
#if !(SOLUM_B3_QUAT_XYZW || SOLUM_B3_QUAT_VS)
#error "Box3D b3Quat layout unknown (neither x,y,z,w nor v,s)"
#endif
#if !(SOLUM_B3_BODYDEF_ROTATION || SOLUM_B3_BODYDEF_ORIENTATION)
#error "Box3D b3BodyDef has neither .rotation nor .orientation"
#endif
#if !(SOLUM_B3_MATERIAL_BASE || SOLUM_B3_MATERIAL_NESTED || SOLUM_B3_MATERIAL_FLAT)
#error "Box3D b3ShapeDef friction/restitution field unknown"
#endif
#if !(SOLUM_B3_BOX_MAKEBOX_F || SOLUM_B3_BOX_MAKEBOX_V || SOLUM_B3_BOX_BOXHULL_F || SOLUM_B3_BOX_BOXHULL_V)
#error "Box3D box shape API unknown (b3MakeBox/b3MakeBoxHull + b3CreateHullShape)"
#endif
#if !(SOLUM_B3_GET_ROTATION || SOLUM_B3_GET_TRANSFORM)
#error "Box3D body rotation getter unknown (b3Body_GetRotation / b3Body_GetTransform)"
#endif
#if !(SOLUM_B3_SET_TRANSFORM_PQ || SOLUM_B3_SET_TRANSFORM_XF)
#error "Box3D b3Body_SetTransform signature unknown"
#endif
#if !SOLUM_B3_RAY_CLOSEST
#error "Box3D b3World_CastRayClosest / b3RayResult differ"
#endif

namespace solum::box3d {
namespace {

constexpr float kGravityY = -9.81f;
constexpr int kSubSteps = 4;
constexpr uint32_t kMaxBodies = 4096;

// ---- B3 adapter block: the exact Box3D API surface SOLUM depends on --------------------------
b3Vec3 toB3(const float v[3]) {
    b3Vec3 r{};
    r.x = v[0]; r.y = v[1]; r.z = v[2];
    return r;
}
void fromB3(b3Vec3 v, float out[3]) { out[0] = v.x; out[1] = v.y; out[2] = v.z; }

b3Quat toB3Quat(const float q[4]) {
    b3Quat r{};
#if SOLUM_B3_QUAT_XYZW
    r.x = q[0]; r.y = q[1]; r.z = q[2]; r.w = q[3];
#else
    r.v.x = q[0]; r.v.y = q[1]; r.v.z = q[2]; r.s = q[3];
#endif
    return r;
}
void fromB3Quat(b3Quat q, float out[4]) {
#if SOLUM_B3_QUAT_XYZW
    out[0] = q.x; out[1] = q.y; out[2] = q.z; out[3] = q.w;
#else
    out[0] = q.v.x; out[1] = q.v.y; out[2] = q.v.z; out[3] = q.s;
#endif
}

b3BodyType toB3Type(BodyKind kind) {
    switch (kind) {
        case BodyKind::Dynamic: return b3_dynamicBody;
        case BodyKind::Kinematic: return b3_kinematicBody;
        default: return b3_staticBody;
    }
}

void setBodyDefPose(b3BodyDef& def, const float pos[3], const float quat[4]) {
    def.position = toB3(pos);
#if SOLUM_B3_BODYDEF_ROTATION
    def.rotation = toB3Quat(quat);
#else
    def.orientation = toB3Quat(quat);
#endif
}

void bodyPose(b3BodyId body, float p[3], float q[4]) {
#if SOLUM_B3_GET_ROTATION
    fromB3(b3Body_GetPosition(body), p);
    fromB3Quat(b3Body_GetRotation(body), q);
#else
    b3Transform t = b3Body_GetTransform(body);
    fromB3(t.p, p);
    fromB3Quat(t.q, q);
#endif
}

void setBodyPose(b3BodyId body, const float p[3], const float q[4]) {
#if SOLUM_B3_SET_TRANSFORM_PQ
    b3Body_SetTransform(body, toB3(p), toB3Quat(q));
#else
    b3Transform t{};
    t.p = toB3(p);
    t.q = toB3Quat(q);
    b3Body_SetTransform(body, t);
#endif
}

bool createBoxShape(b3BodyId body, float hx, float hy, float hz, float density, float friction,
                    float restitution) {
    b3ShapeDef def = b3DefaultShapeDef();
    def.density = density;
#if SOLUM_B3_MATERIAL_BASE
    // Box3D: one base surface material per shape (per-triangle materials are for meshes).
    def.baseMaterial.friction = friction;
    def.baseMaterial.restitution = restitution;
#elif SOLUM_B3_MATERIAL_NESTED
    def.material.friction = friction;
    def.material.restitution = restitution;
#else
    def.friction = friction;
    def.restitution = restitution;
#endif
#if SOLUM_B3_BOX_MAKEBOX_F
    b3Hull box = b3MakeBox(hx, hy, hz);
    b3ShapeId shape = b3CreateHullShape(body, &def, &box);
#elif SOLUM_B3_BOX_MAKEBOX_V
    const float h[3] = {hx, hy, hz};
    b3Hull box = b3MakeBox(toB3(h));
    b3ShapeId shape = b3CreateHullShape(body, &def, &box);
#elif SOLUM_B3_BOX_BOXHULL_F
    b3BoxHull box = b3MakeBoxHull(hx, hy, hz);
    b3ShapeId shape = b3CreateHullShape(body, &def, &box.base);
#else
    const float h[3] = {hx, hy, hz};
    b3BoxHull box = b3MakeBoxHull(toB3(h));
    b3ShapeId shape = b3CreateHullShape(body, &def, &box.base);
#endif
    return b3Shape_IsValid(shape);
}

bool readShapeMaterial(b3BodyId body, float& friction, float& restitution) {
    b3ShapeId shapes[1];
    if (b3Body_GetShapes(body, shapes, 1) != 1) return false;
    friction = b3Shape_GetFriction(shapes[0]);
    restitution = b3Shape_GetRestitution(shapes[0]);
    return true;
}
// ---- end of B3 adapter block ------------------------------------------------------------------

struct Slot {
    b3BodyId body{};
    uint64_t generation = 0;
    BodyKind kind = BodyKind::Static;
    bool live = false;
};

bool finite3(const float v[3]) {
    return std::isfinite(v[0]) && std::isfinite(v[1]) && std::isfinite(v[2]);
}

void quatMul(const float a[4], const float b[4], float out[4]) {
    out[0] = a[3] * b[0] + a[0] * b[3] + a[1] * b[2] - a[2] * b[1];
    out[1] = a[3] * b[1] - a[0] * b[2] + a[1] * b[3] + a[2] * b[0];
    out[2] = a[3] * b[2] + a[0] * b[1] - a[1] * b[0] + a[2] * b[3];
    out[3] = a[3] * b[3] - a[0] * b[0] - a[1] * b[1] - a[2] * b[2];
}

}  // namespace

struct World::Impl {
    b3WorldId world{};
    bool valid = false;
    std::vector<Slot> slots;  // id = index + 1; generation bumps on reuse (ABA guard)

    Slot* find(uint32_t id, uint64_t generation) {
        if (id == 0 || id > slots.size()) return nullptr;
        Slot& s = slots[id - 1];
        return s.live && s.generation == generation && b3Body_IsValid(s.body) ? &s : nullptr;
    }
    const Slot* find(uint32_t id, uint64_t generation) const {
        return const_cast<Impl*>(this)->find(id, generation);
    }
};

bool rigidToPose(const float m[16], float pos[3], float q[4]) {
    for (int i = 0; i < 16; ++i) if (!std::isfinite(m[i])) return false;
    if (std::fabs(m[3]) > 1e-4f || std::fabs(m[7]) > 1e-4f || std::fabs(m[11]) > 1e-4f ||
        std::fabs(m[15] - 1.0f) > 1e-4f) return false;
    auto dot = [&](int a, int b) { return m[a] * m[b] + m[a + 1] * m[b + 1] + m[a + 2] * m[b + 2]; };
    if (std::fabs(dot(0, 0) - 1) > 1e-3f || std::fabs(dot(4, 4) - 1) > 1e-3f ||
        std::fabs(dot(8, 8) - 1) > 1e-3f || std::fabs(dot(0, 4)) > 1e-3f ||
        std::fabs(dot(0, 8)) > 1e-3f || std::fabs(dot(4, 8)) > 1e-3f) return false;
    // Column-major: R(row r, col c) = m[c*4 + r].
    const float r00 = m[0], r10 = m[1], r20 = m[2], r01 = m[4], r11 = m[5], r21 = m[6];
    const float r02 = m[8], r12 = m[9], r22 = m[10];
    const float trace = r00 + r11 + r22;
    if (trace > 0) {
        float s = std::sqrt(trace + 1.0f) * 2;
        q[3] = 0.25f * s; q[0] = (r21 - r12) / s; q[1] = (r02 - r20) / s; q[2] = (r10 - r01) / s;
    } else if (r00 > r11 && r00 > r22) {
        float s = std::sqrt(1.0f + r00 - r11 - r22) * 2;
        q[3] = (r21 - r12) / s; q[0] = 0.25f * s; q[1] = (r01 + r10) / s; q[2] = (r02 + r20) / s;
    } else if (r11 > r22) {
        float s = std::sqrt(1.0f + r11 - r00 - r22) * 2;
        q[3] = (r02 - r20) / s; q[0] = (r01 + r10) / s; q[1] = 0.25f * s; q[2] = (r12 + r21) / s;
    } else {
        float s = std::sqrt(1.0f + r22 - r00 - r11) * 2;
        q[3] = (r10 - r01) / s; q[0] = (r02 + r20) / s; q[1] = (r12 + r21) / s; q[2] = 0.25f * s;
    }
    float n = std::sqrt(q[0] * q[0] + q[1] * q[1] + q[2] * q[2] + q[3] * q[3]);
    for (int i = 0; i < 4; ++i) q[i] /= n;
    pos[0] = m[12]; pos[1] = m[13]; pos[2] = m[14];
    return true;
}

void poseToRigid(const float p[3], const float q[4], float m[16]) {
    const float x = q[0], y = q[1], z = q[2], w = q[3];
    m[0] = 1 - 2 * (y * y + z * z); m[1] = 2 * (x * y + w * z);     m[2] = 2 * (x * z - w * y);     m[3] = 0;
    m[4] = 2 * (x * y - w * z);     m[5] = 1 - 2 * (x * x + z * z); m[6] = 2 * (y * z + w * x);     m[7] = 0;
    m[8] = 2 * (x * z + w * y);     m[9] = 2 * (y * z - w * x);     m[10] = 1 - 2 * (x * x + y * y); m[11] = 0;
    m[12] = p[0]; m[13] = p[1]; m[14] = p[2]; m[15] = 1;
}

std::unique_ptr<World> World::create() {
    std::unique_ptr<World> w(new World());
    w->impl_ = std::make_unique<Impl>();
    b3WorldDef def = b3DefaultWorldDef();
    const float g[3] = {0.0f, kGravityY, 0.0f};
    def.gravity = toB3(g);
    w->impl_->world = b3CreateWorld(&def);
    w->impl_->valid = b3World_IsValid(w->impl_->world);
    if (!w->impl_->valid) return nullptr;
    return w;
}

World::~World() {
    if (impl_ && impl_->valid) b3DestroyWorld(impl_->world);
}

bool World::ready() const { return impl_ && impl_->valid; }

bool World::createBox(BodyKind kind, float hx, float hy, float hz, double massKg, float friction,
                      float restitution, const float matrix[16], uint32_t& id,
                      uint64_t& generation) {
    if (!ready()) return false;
    const float h[3] = {hx, hy, hz};
    if (!finite3(h) || hx <= 0 || hy <= 0 || hz <= 0 || !std::isfinite(friction) ||
        friction < 0 || !std::isfinite(restitution) || restitution < 0 || restitution > 1)
        return false;
    if (kind == BodyKind::Dynamic ? !(std::isfinite(massKg) && massKg > 0) : massKg != 0.0)
        return false;
    float pos[3], quat[4];
    if (!rigidToPose(matrix, pos, quat)) return false;

    uint32_t index = 0;
    while (index < impl_->slots.size() && impl_->slots[index].live) ++index;
    if (index == impl_->slots.size()) {
        if (index >= kMaxBodies) return false;
        impl_->slots.push_back(Slot{});
    }
    Slot& slot = impl_->slots[index];

    b3BodyDef def = b3DefaultBodyDef();
    def.type = toB3Type(kind);
    setBodyDefPose(def, pos, quat);
    def.userData = reinterpret_cast<void*>(static_cast<uintptr_t>(index + 1));
    b3BodyId body = b3CreateBody(impl_->world, &def);
    if (!b3Body_IsValid(body)) return false;
    // Box3D derives mass from density; density = authored Matter mass / solid box volume.
    const double volume = 8.0 * hx * hy * hz;
    const float density = kind == BodyKind::Dynamic ? static_cast<float>(massKg / volume) : 0.0f;
    if (!createBoxShape(body, hx, hy, hz, density, friction, restitution)) {
        b3DestroyBody(body);
        return false;
    }
    slot.body = body;
    slot.kind = kind;
    slot.live = true;
    slot.generation += 1;
    id = index + 1;
    generation = slot.generation;
    return true;
}

bool World::destroy(uint32_t id, uint64_t generation) {
    if (!ready()) return false;
    Slot* s = impl_->find(id, generation);
    if (!s) return false;
    b3DestroyBody(s->body);
    s->live = false;
    return true;
}

bool World::step(float dt) {
    if (!ready() || !std::isfinite(dt) || dt <= 0 || dt > 0.1f) return false;
    b3World_Step(impl_->world, dt, kSubSteps);
    lastStep_ = dt;
    ++tick_;
    return true;
}

bool World::readPose(uint32_t id, uint64_t generation, float out[16]) const {
    if (!ready()) return false;
    const Slot* s = impl_->find(id, generation);
    if (!s) return false;
    float p[3], q[4];
    bodyPose(s->body, p, q);
    if (!finite3(p)) return false;
    poseToRigid(p, q, out);
    for (int i = 0; i < 16; ++i) if (!std::isfinite(out[i])) return false;
    return true;
}

bool World::readProperties(uint32_t id, uint64_t generation, double out[3]) const {
    if (!ready()) return false;
    const Slot* s = impl_->find(id, generation);
    float friction = 0, restitution = 0;
    if (!s || !readShapeMaterial(s->body, friction, restitution)) return false;
    out[0] = b3Body_GetMass(s->body);
    out[1] = friction;
    out[2] = restitution;
    return true;
}

bool World::setKinematicTarget(uint32_t id, uint64_t generation, const float matrix[16]) {
    if (!ready()) return false;
    Slot* s = impl_->find(id, generation);
    float target[3], qt[4];
    if (!s || s->kind != BodyKind::Kinematic || !rigidToPose(matrix, target, qt)) return false;
    // Same semantics as Jolt MoveKinematic: velocities that reach the target in one fixed step.
    float p[3], q[4];
    bodyPose(s->body, p, q);
    const float inv = 1.0f / lastStep_;
    float v[3] = {(target[0] - p[0]) * inv, (target[1] - p[1]) * inv, (target[2] - p[2]) * inv};
    const float qc[4] = {-q[0], -q[1], -q[2], q[3]};
    float dq[4];
    quatMul(qt, qc, dq);
    if (dq[3] < 0) for (float& c : dq) c = -c;
    float w[3] = {0, 0, 0};
    const float sinHalf = std::sqrt(dq[0] * dq[0] + dq[1] * dq[1] + dq[2] * dq[2]);
    if (sinHalf > 1e-6f) {
        const float angle = 2.0f * std::atan2(sinHalf, dq[3]);
        for (int i = 0; i < 3; ++i) w[i] = dq[i] / sinHalf * angle * inv;
    }
    if (!finite3(v) || !finite3(w)) return false;
    b3Body_SetLinearVelocity(s->body, toB3(v));
    b3Body_SetAngularVelocity(s->body, toB3(w));
    return true;
}

bool World::setStaticTransform(uint32_t id, uint64_t generation, const float matrix[16]) {
    if (!ready()) return false;
    Slot* s = impl_->find(id, generation);
    float p[3], q[4];
    if (!s || s->kind != BodyKind::Static || !rigidToPose(matrix, p, q)) return false;
    setBodyPose(s->body, p, q);
    return true;
}

int World::raycastClosest(const float origin[3], const float displacement[3], RayHit& hit) const {
    if (!ready() || !finite3(origin) || !finite3(displacement)) return -1;
    if (displacement[0] == 0 && displacement[1] == 0 && displacement[2] == 0) return -1;
    b3RayResult r = b3World_CastRayClosest(impl_->world, toB3(origin), toB3(displacement),
                                           b3DefaultQueryFilter());
    if (!r.hit) return 0;
    b3BodyId body = b3Shape_GetBody(r.shapeId);
    const uint32_t id = static_cast<uint32_t>(reinterpret_cast<uintptr_t>(b3Body_GetUserData(body)));
    if (id == 0 || id > impl_->slots.size() || !impl_->slots[id - 1].live) return -1;
    hit.bodyId = id;
    hit.bodyGeneration = impl_->slots[id - 1].generation;
    hit.fraction = r.fraction;
    fromB3(r.point, hit.point);
    fromB3(r.normal, hit.normal);
    return 1;
}

size_t World::liveBodies() const {
    size_t n = 0;
    if (impl_) for (const Slot& s : impl_->slots) n += s.live ? 1 : 0;
    return n;
}

}  // namespace solum::box3d
