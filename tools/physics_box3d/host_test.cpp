// Host test for the SOLUM Box3D world: the Jolt P2 scenarios (fall, stack, raycast, kinematic,
// static safe-boundary move, stale refs). Prints measured values; exit code 1 on any failure.
#include "solum_box3d_world.h"

#include <chrono>
#include <cmath>
#include <cstdio>

using namespace solum::box3d;

namespace {
int failures = 0;
void expect(bool ok, const char* what) {
    std::printf("%s %s\n", ok ? "PASS" : "FAIL", what);
    if (!ok) ++failures;
}
void at(float x, float y, float z, float m[16]) {
    const float p[3] = {x, y, z}, q[4] = {0, 0, 0, 1};
    poseToRigid(p, q, m);
}
constexpr float kDt = 1.0f / 60.0f;  // SolumPhysicsSceneBridge.FIXED_STEP_SECONDS
}  // namespace

int main() {
    auto world = World::create();
    expect(world && world->ready(), "world_created");
    if (!world) return 1;

    float m[16];
    uint32_t ground = 0, box = 0;
    uint64_t groundGen = 0, boxGen = 0;
    at(0, -0.5f, 0, m);
    expect(world->createBox(BodyKind::Static, 20, 0.5f, 20, 0, 0.6f, 0, m, ground, groundGen),
           "ground_static_box");
    at(0, 5, 0, m);
    expect(world->createBox(BodyKind::Dynamic, 0.5f, 0.5f, 0.5f, 10.0, 0.6f, 0.0f, m, box, boxGen),
           "dynamic_box_10kg");
    double props[3] = {};
    expect(world->readProperties(box, boxGen, props) && std::fabs(props[0] - 10.0) < 0.05,
           "mass_readback_matches_matter_mass");
    std::printf("props mass=%.4f friction=%.3f restitution=%.3f\n", props[0], props[1], props[2]);

    // 1. Fall: free fall 5 m -> rest on ground at y = 0.5.
    bool begin = false, stay = false, impact = false;
    for (int i = 0; i < 180; ++i) {
        world->step(kDt);
        auto packet = world->drainContactsPacked();
        if (packet.empty()) continue;
        if (packet.size() != 13) { expect(false, "contact_stride"); continue; }
        expect(packet[1] == world->tick() && packet[3] == groundGen && packet[5] == boxGen &&
               ((packet[2] == ground && packet[4] == box) || (packet[4] == ground && packet[2] == box)) &&
               std::fabs(packet[10]) > 0.9 && std::isfinite(packet[7]), "contact_fields");
        begin |= packet[0] == 0;
        stay |= begin && packet[0] == 1;
        impact |= packet[12] > 0;
    }
    expect(begin && stay && impact && world->drainContactsPacked().empty(), "contact_lifecycle");
    float pose[16];
    expect(world->readPose(box, boxGen, pose), "pose_readback");
    std::printf("fall rest_y=%.4f tick=%llu\n", pose[13], (unsigned long long)world->tick());
    expect(std::fabs(pose[13] - 0.5f) < 0.05f, "fall_rests_on_ground");

    // 2. Stack of 10 boxes (0.5 m cubes) next to it: stable after 5 s.
    uint32_t stack[10];
    uint64_t stackGen[10];
    bool created = true;
    for (int i = 0; i < 10; ++i) {
        at(4, 0.25f + 0.5f * i + 0.01f * i, 0, m);
        created &= world->createBox(BodyKind::Dynamic, 0.25f, 0.25f, 0.25f, 125.0 * 0.125, 0.6f, 0,
                                    m, stack[i], stackGen[i]);
    }
    expect(created, "stack_10_created");
    auto t0 = std::chrono::steady_clock::now();
    for (int i = 0; i < 300; ++i) world->step(kDt);
    double ms = std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now() - t0).count();
    world->readPose(stack[9], stackGen[9], pose);
    const float drift = std::hypot(pose[12] - 4.0f, pose[14]);
    std::printf("stack top_y=%.4f drift_xz=%.4f step_ms_avg=%.4f\n", pose[13], drift, ms / 300);
    expect(std::fabs(pose[13] - 4.75f) < 0.1f && drift < 0.05f, "stack_10_stable_5s");

    // 3. Raycast down onto the stack top.
    RayHit hit;
    const float origin[3] = {4, 10, 0}, down[3] = {0, -20, 0};
    int r = world->raycastClosest(origin, down, hit);
    std::printf("ray hit=%d body=%u y=%.4f normal_y=%.3f fraction=%.4f\n", r, hit.bodyId,
                hit.point[1], hit.normal[1], hit.fraction);
    expect(r == 1 && hit.bodyId == stack[9] && std::fabs(hit.point[1] - 5.0f) < 0.1f &&
               hit.normal[1] > 0.99f, "raycast_hits_stack_top");
    const float sky[3] = {50, 10, 50};
    expect(world->raycastClosest(sky, down, hit) == 0, "raycast_miss_is_empty_not_error");
    const float zero[3] = {0, 0, 0};
    expect(world->raycastClosest(origin, zero, hit) == -1, "raycast_zero_length_rejected");

    // 4. Kinematic platform reaches its target in one fixed step (Jolt MoveKinematic semantics).
    uint32_t kin = 0;
    uint64_t kinGen = 0;
    at(-4, 1, 0, m);
    expect(world->createBox(BodyKind::Kinematic, 1, 0.1f, 1, 0, 0.6f, 0, m, kin, kinGen), "kinematic_created");
    at(-4, 1.5f, 0, m);
    expect(world->setKinematicTarget(kin, kinGen, m), "kinematic_target_queued");
    world->step(kDt);
    world->readPose(kin, kinGen, pose);
    std::printf("kinematic y=%.4f\n", pose[13]);
    expect(std::fabs(pose[13] - 1.5f) < 0.01f, "kinematic_reaches_target_one_step");
    world->step(kDt);
    expect(world->readPose(kin, kinGen, pose) && std::fabs(pose[13] - 1.5f) < 0.01f,
           "kinematic_stops_without_new_target");
    expect(!world->setKinematicTarget(box, boxGen, m), "kinematic_target_rejected_for_dynamic");

    // 5. Static transform at a safe boundary; rejected for non-static.
    at(0, -0.6f, 0, m);
    expect(world->setStaticTransform(ground, groundGen, m), "static_transform_committed");
    expect(!world->setStaticTransform(box, boxGen, m), "static_transform_rejected_for_dynamic");

    // 6. Stale refs: destroyed body and reused slot keep the old generation rejected.
    expect(world->destroy(box, boxGen), "destroy_body");
    expect(!world->readPose(box, boxGen, pose), "stale_ref_after_destroy_rejected");
    uint32_t reused = 0;
    uint64_t reusedGen = 0;
    at(0, 3, 0, m);
    world->createBox(BodyKind::Dynamic, 0.5f, 0.5f, 0.5f, 10.0, 0.6f, 0, m, reused, reusedGen);
    expect(reused == box && reusedGen != boxGen && !world->readPose(box, boxGen, pose),
           "reused_slot_new_generation_aba_guard");

    world->drainContactsPacked();
    world->step(kDt);
    auto ended = world->drainContactsPacked();
    bool oldGeneration = false;
    for (size_t i = 0; i + 13 <= ended.size(); i += 13) {
        if (ended[i] != 2) continue;
        oldGeneration |= (ended[i+2] == box && ended[i+3] == boxGen) ||
                         (ended[i+4] == box && ended[i+5] == boxGen);
    }
    expect(oldGeneration, "end_preserves_destroyed_generation");

    // 7. Invalid inputs fail closed.
    float scaled[16];
    at(0, 0, 0, scaled);
    scaled[0] = 2;
    uint32_t bad = 0;
    uint64_t badGen = 0;
    expect(!world->createBox(BodyKind::Dynamic, 1, 1, 1, 1, 0.5f, 0, scaled, bad, badGen),
           "scaled_matrix_rejected");
    at(0, 0, 0, m);
    expect(!world->createBox(BodyKind::Static, 1, 1, 1, 5.0, 0.5f, 0, m, bad, badGen),
           "static_with_mass_rejected");
    expect(!world->step(0.0f), "zero_step_rejected");

    std::printf("BOX3D_HOST_TEST %s failures=%d live_bodies=%zu\n", failures ? "FAILED" : "OK",
                failures, world->liveBodies());
    return failures ? 1 : 0;
}
