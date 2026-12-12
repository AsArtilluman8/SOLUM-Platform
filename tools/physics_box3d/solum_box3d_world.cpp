#include "solum_box3d_world.h"
#include <box3d/box3d.h>
#include <array>
#include <cmath>
#include <map>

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
    r.v.x = q[0]; r.v.y = q[1]; r.v.z = q[2]; r.s = q[3];
    return r;
}
void fromB3Quat(b3Quat q, float out[4]) {
    out[0] = q.v.x; out[1] = q.v.y; out[2] = q.v.z; out[3] = q.s;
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
    def.rotation = toB3Quat(quat);
}

void bodyPose(b3BodyId body, float p[3], float q[4]) {
    fromB3(b3Body_GetPosition(body), p);
    fromB3Quat(b3Body_GetRotation(body), q);
}

void setBodyPose(b3BodyId body, const float p[3], const float q[4]) {
    b3Body_SetTransform(body, toB3(p), toB3Quat(q));
}

bool createBoxShape(b3BodyId body, float hx, float hy, float hz, float density, float friction,
                    float restitution) {
    b3ShapeDef def = b3DefaultShapeDef();
    def.density = density;
    def.enableContactEvents = true;
    // Box3D: one base surface material per shape (per-triangle materials are for meshes).
    def.baseMaterial.friction = friction;
    def.baseMaterial.restitution = restitution;
    b3BoxHull box = b3MakeBoxHull(hx, hy, hz);
    b3ShapeId shape = b3CreateHullShape(body, &def, &box.base);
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
    bool pending = false;
    b3WorldTransform target{};
};

bool finite3(const float v[3]) {
    return std::isfinite(v[0]) && std::isfinite(v[1]) && std::isfinite(v[2]);
}

}  // namespace

struct World::Impl {
    b3WorldId world{};
    bool valid = false;
    std::vector<Slot> slots;  // id = index + 1; generation bumps on reuse (ABA guard)

    struct Contact {
        b3ContactId id;
        std::array<double, 13> packet{};
    };
    std::map<std::pair<int32_t, uint32_t>, Contact> active;
    std::vector<double> packets;

    void collect(uint64_t tick) {
        const auto events = b3World_GetContactEvents(world);
        for (int i = 0; i < events.endCount; ++i) {
            auto id = events.endEvents[i].contactId;
            auto it = active.find({id.index1, id.generation});
            if (it == active.end()) continue;
            // End events can outlive either shape. Keep the last identities and geometry.
            auto& p = it->second.packet;
            p[0] = 2; p[1] = double(tick); p[12] = 0;
            packets.insert(packets.end(), p.begin(), p.end());
            active.erase(it);
        }
        for (int i = 0; i < events.beginCount; ++i) {
            auto id = events.beginEvents[i].contactId;
            active[{id.index1, id.generation}] = Contact{id};
        }
        for (auto& entry : active) {
            auto& c = entry.second;
            if (!b3Contact_IsValid(c.id)) continue;
            const auto data = b3Contact_GetData(c.id);
            if (!data.manifoldCount) continue;
            const auto& m = data.manifolds[0]; // one manifold per box pair
            if (!m.pointCount) continue;
            auto a = b3Shape_GetBody(data.shapeIdA), b = b3Shape_GetBody(data.shapeIdB);
            auto ia = reinterpret_cast<uintptr_t>(b3Body_GetUserData(a));
            auto ib = reinterpret_cast<uintptr_t>(b3Body_GetUserData(b));
            auto point = b3Body_GetPosition(a); // centered boxes: origin == COM
            double impulse = 0;
            for (int i = 0; i < m.pointCount; ++i) {
                auto r = m.points[i].anchorA;
                point.x += r.x / m.pointCount;
                point.y += r.y / m.pointCount;
                point.z += r.z / m.pointCount;
                impulse += m.points[i].totalNormalImpulse;
            }
            auto& p = c.packet;
            p = {p[1] ? 1.0 : 0.0, double(tick), double(ia), double(slots[ia-1].generation),
                 double(ib), double(slots[ib-1].generation), point.x, point.y, point.z,
                 m.normal.x, m.normal.y, m.normal.z, impulse};
            packets.insert(packets.end(), p.begin(), p.end());
        }
    }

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
    if (r00*(r11*r22-r12*r21) - r01*(r10*r22-r12*r20) + r02*(r10*r21-r11*r20) < 0) return false;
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
    slot.pending = false;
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
    for (auto& s : impl_->slots) if (s.live && s.pending)
        b3Body_SetTargetTransform(s.body, s.target, dt, true);
    b3World_Step(impl_->world, dt, kSubSteps);
    impl_->collect(++tick_);
    for (auto& s : impl_->slots) if (s.live && s.pending) {
        b3Body_SetLinearVelocity(s.body, b3Vec3{});
        b3Body_SetAngularVelocity(s.body, b3Vec3{});
        s.pending = false;
    }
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
    s->target.p = toB3(target);
    s->target.q = toB3Quat(qt);
    s->pending = true;
    return true;
}

std::vector<double> World::drainContactsPacked() {
    std::vector<double> result;
    result.swap(impl_->packets);
    return result;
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
