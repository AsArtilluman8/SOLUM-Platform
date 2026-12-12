// SOLUM physics world on Box3D (Erin Catto, MIT): the same backend contract as the Jolt P2
// adapter (SolumPhysicsSceneBridge.Backend). Only solum_box3d_world.cpp touches the Box3D API,
// so the Jolt/Box3D bench (o-phys-3) and the JNI bridge both build on this class.
#pragma once
#include <cstddef>
#include <cstdint>
#include <memory>
#include <vector>

namespace solum::box3d {

enum class BodyKind : int { Static = 0, Dynamic = 1, Kinematic = 2 };  // Jolt JNI wire values

struct RayHit {
    uint32_t bodyId = 0;
    uint64_t bodyGeneration = 0;
    float fraction = 0, point[3] = {}, normal[3] = {};
};

class World {
public:
    static std::unique_ptr<World> create();
    ~World();
    World(const World&) = delete;
    World& operator=(const World&) = delete;

    bool ready() const;
    // matrix: rigid column-major 4x4. Returns false (no body) on invalid input.
    bool createBox(BodyKind kind, float hx, float hy, float hz, double massKg, float friction,
                   float restitution, const float matrix[16], uint32_t& id, uint64_t& generation);
    bool destroy(uint32_t id, uint64_t generation);
    bool step(float dt);
    std::vector<double> drainContactsPacked();
    uint64_t tick() const { return tick_; }
    bool readPose(uint32_t id, uint64_t generation, float out[16]) const;
    // [mass kg, friction, restitution] as stored by Box3D, never the requested values.
    bool readProperties(uint32_t id, uint64_t generation, double out[3]) const;
    bool setKinematicTarget(uint32_t id, uint64_t generation, const float matrix[16]);
    bool setStaticTransform(uint32_t id, uint64_t generation, const float matrix[16]);
    // Closest hit along origin + displacement: 1 hit, 0 miss, -1 invalid input.
    int raycastClosest(const float origin[3], const float displacement[3], RayHit& hit) const;
    size_t liveBodies() const;

    struct Impl;
private:
    World() = default;
    std::unique_ptr<Impl> impl_;
    uint64_t tick_ = 0;
};

// Rigid column-major matrix <-> position + quaternion (x,y,z,w). False on scale/shear/NaN.
bool rigidToPose(const float m[16], float pos[3], float quat[4]);
void poseToRigid(const float pos[3], const float quat[4], float m[16]);

}  // namespace solum::box3d
