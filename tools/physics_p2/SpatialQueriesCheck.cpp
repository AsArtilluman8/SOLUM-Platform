// Compile the production World/JNI translation unit; no mirrored solver or mock world.
#include "solum_jolt_physics_jni.cpp"
#include <iostream>
#include <stdexcept>

int main() {
    unsigned checks = 0;
    auto check = [&](bool condition, const char *reason) {
        if (!condition) throw std::runtime_error(reason);
        ++checks;
    };
    acquire_jolt();
    {
        World world;
        uint32_t first, second; uint64_t firstGeneration, secondGeneration;
        check(world.createBox(kStatic, 1, 1, 1, 0, .5f, 0, RVec3(5,0,0),
            Quat::sIdentity(), first, firstGeneration), "CREATE_STATIC");
        check(world.createBox(kDynamic, 1, 1, 1, 1, .5f, 0, RVec3(8,0,0),
            Quat::sIdentity(), second, secondGeneration), "CREATE_DYNAMIC");
        auto query = [&](unsigned kind, Vec3 origin, Vec3 delta, unsigned mask = 3,
                uint32_t excluded = 0xffffffffu) {
            return world.query(kind, origin, delta, Vec3::sReplicate(.5f),
                Quat::sIdentity(), mask, excluded);
        };
        auto ray = query(0, Vec3::sZero(), Vec3(10,0,0));
        check(ray.status == 0 && ray.count == 1 && ray.hits[0].body == first, "RAY_CLOSEST");
        check(std::abs(ray.hits[0].fraction - .4f) < 1e-5f
            && std::abs(ray.hits[0].point.GetX() - 4) < 1e-5f
            && ray.hits[0].normal.GetX() < -.99f, "RAY_WORLD_POINT_NORMAL_DISTANCE");
        check(query(0, Vec3::sZero(), Vec3(3,0,0)).count == 0, "FINITE_RAY_LENGTH");
        auto filtered = query(0, Vec3::sZero(), Vec3(10,0,0), 2);
        check(filtered.count == 1 && filtered.hits[0].body == second, "LAYER_FILTER_DYNAMIC");
        check(query(0, Vec3::sZero(), Vec3(10,0,0), 3, first).hits[0].body == second,
            "BODY_EXCLUSION");
        check(query(0, Vec3(5,0,0), Vec3(1,0,0)).hits[0].fraction == 0, "RAY_START_INSIDE");
        auto cast = query(1, Vec3::sZero(), Vec3(10,0,0));
        check(cast.status == 0 && cast.count == 1 && cast.hits[0].body == first
            && std::abs(cast.hits[0].fraction - .35f) < .001f, "BOX_CAST_ANALYTIC_TOI");
        check(cast.hits[0].normal.GetX() < -.99f, "BOX_CAST_NORMAL");
        check(query(1, Vec3(0,4,0), Vec3(10,0,0)).count == 0, "BOX_CAST_MISS");
        check(query(1, Vec3(5,0,0), Vec3(1,0,0)).hits[0].fraction == 0,
            "BOX_CAST_START_PENETRATING");
        auto overlap = query(2, Vec3(5,0,0), Vec3::sZero());
        check(overlap.status == 0 && overlap.count == 1 && overlap.hits[0].body == first
            && overlap.hits[0].penetration > 0, "BOX_OVERLAP");
        check(query(2, Vec3::sZero(), Vec3::sZero()).count == 0, "BOX_OVERLAP_MISS");
        for (unsigned kind : {0u, 1u})
            check(query(kind, Vec3::sZero(), Vec3::sZero()).status != 0, "ZERO_CAST_REJECTED");
        check(query(3, Vec3::sZero(), Vec3(1,0,0)).status != 0, "UNKNOWN_KIND_REJECTED");
        check(query(0, Vec3::sZero(), Vec3(1,0,0), 0).status != 0, "EMPTY_MASK_REJECTED");
        check(query(0, Vec3(NAN,0,0), Vec3(1,0,0)).status != 0, "NAN_REJECTED");
        check(world.query(2, Vec3::sZero(), Vec3::sZero(), Vec3(-1,1,1),
            Quat::sIdentity(), 3, 0xffffffffu).status != 0, "NEGATIVE_SHAPE_REJECTED");
        check(world.query(1, Vec3::sZero(), Vec3(1,0,0), Vec3::sReplicate(1),
            Quat(0,0,0,2), 3, 0xffffffffu).status != 0, "NONUNIT_ROTATION_REJECTED");
        check(query(0, Vec3::sZero(), Vec3(10,0,0), 3, 0x80000000u).status != 0,
            "RESERVED_BODY_ID_BIT_REJECTED");
        // At y=1.5 an X-long box misses until rotated90deg about Z. Tests query orientation,
        // not just translated AABBs or radius-inflated shapes.
        auto rotated = world.query(2, Vec3(5,1.5f,0), Vec3::sZero(), Vec3(1,.1f,.1f),
            Quat::sRotation(Vec3::sAxisZ(), JPH_PI / 2), 1, 0xffffffffu);
        auto unrotated = world.query(2, Vec3(5,1.5f,0), Vec3::sZero(), Vec3(1,.1f,.1f),
            Quat::sIdentity(), 1, 0xffffffffu);
        check(rotated.count == 1 && unrotated.count == 0, "ORIENTED_BOX_NOT_AABB_PROXY");
        check(world.tick == 0 && world.generation_for(first) == firstGeneration,
            "QUERIES_DO_NOT_STEP_OR_REIDENTIFY");
        check(world.destroy(first, firstGeneration), "DESTROY");
        check(query(0, Vec3::sZero(), Vec3(10,0,0)).hits[0].body == second,
            "REMOVED_BODY_NOT_RETURNED");
        for (unsigned i = 0; i < 20; ++i) {
            uint32_t raw; uint64_t generation;
            check(world.createBox(kStatic, .1f, .1f, .1f, 0, .5f, 0,
                RVec3(30 + i * .2f,0,0), Quat::sIdentity(), raw, generation), "OVERLAP_FIXTURE");
        }
        auto bounded = world.query(2, Vec3(32,0,0), Vec3::sZero(), Vec3(3,1,1),
            Quat::sIdentity(), 3, 0xffffffffu);
        check(bounded.status == 0 && bounded.count == 16 && bounded.truncated,
            "OVERLAP_TRUNCATION_EXPLICIT");
    }
    release_jolt();
    std::cout << "SPATIAL_QUERIES_CPP_PASS checks=" << checks << "\n";
}
