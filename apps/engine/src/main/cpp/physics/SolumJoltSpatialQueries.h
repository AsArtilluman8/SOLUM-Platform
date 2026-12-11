#pragma once

#include <Jolt/Jolt.h>
#include <Jolt/Physics/PhysicsSystem.h>
#include <Jolt/Physics/Collision/NarrowPhaseQuery.h>
#include <Jolt/Physics/Collision/RayCast.h>
#include <Jolt/Physics/Collision/CastResult.h>
#include <Jolt/Physics/Collision/ShapeCast.h>
#include <Jolt/Physics/Collision/CollisionCollectorImpl.h>
#include <Jolt/Physics/Collision/Shape/BoxShape.h>
#include <array>
#include <cmath>
#include <algorithm>

namespace solum::physics {
// Stateless operations on the existing world, not another physics owner. Call only at the
// world's serial safe boundary (not during Update or callbacks). Units: world-space meters.
struct SpatialHit {
    uint32_t body = 0, subShape = 0;
    float fraction = 0, penetration = 0;
    JPH::RVec3 point = JPH::RVec3::sZero();
    JPH::Vec3 normal = JPH::Vec3::sZero();
};
struct SpatialResult {
    static constexpr unsigned capacity = 16;
    // 0 success (including empty), 1 invalid input, 2 read failure, 3 unavailable world.
    // Failure is NOT an empty successful query.
    unsigned status = 0, count = 0;
    bool truncated = false;
    std::array<SpatialHit, capacity> hits{};
};

class SpatialLayerFilter final : public JPH::ObjectLayerFilter {
    unsigned mask;
public:
    explicit SpatialLayerFilter(unsigned value) : mask(value) {}
    bool ShouldCollide(JPH::ObjectLayer layer) const override {
        return layer < 2 && (mask & (1u << layer)) != 0;
    }
};

inline bool spatialFinite(JPH::Vec3Arg value) {
    return std::isfinite(value.GetX()) && std::isfinite(value.GetY())
        && std::isfinite(value.GetZ()) && std::isfinite(value.LengthSq());
}
inline SpatialHit spatialHit(const JPH::CollideShapeResult &hit) {
    return {hit.mBodyID2.GetIndexAndSequenceNumber(), hit.mSubShapeID2.GetValue(),
        0, hit.mPenetrationDepth, JPH::RVec3(hit.mContactPointOn2),
        -hit.mPenetrationAxis.NormalizedOr(JPH::Vec3::sZero())};
}

class SpatialOverlapCollector final : public JPH::CollideShapeCollector {
    SpatialResult &result;
public:
    explicit SpatialOverlapCollector(SpatialResult &value) : result(value) {}
    void AddHit(const JPH::CollideShapeResult &hit) override {
        if (result.count == SpatialResult::capacity) {
            result.truncated = true;
            ForceEarlyOut();
        } else result.hits[result.count++] = spatialHit(hit);
    }
};

// kind: 0 closest ray, 1 closest box sweep, 2 box overlap (bounded contacts, not body dedup).
// displacement is direction*distance, not a normalized direction. Orientation affects query box.
// Layer mask bits: static=1, dynamic/kinematic/soft=2. excluded is a Jolt BodyID or invalid.
inline SpatialResult spatialQuery(JPH::PhysicsSystem &world, unsigned kind,
        JPH::Vec3Arg origin, JPH::Vec3Arg displacement, JPH::Vec3Arg halfExtents,
        JPH::QuatArg rotation, unsigned layerMask, uint32_t excluded = 0xffffffffu) {
    using namespace JPH;
    SpatialResult result;
    if (kind > 2 || layerMask == 0 || layerMask > 3
            || (excluded != BodyID::cInvalidBodyID && (excluded & BodyID::cBroadPhaseBit) != 0)
            || !spatialFinite(origin)
            || !spatialFinite(displacement) || (kind != 2 && displacement.LengthSq() <= 0)
            || (kind != 0 && (!spatialFinite(halfExtents) || halfExtents.GetX() <= 0
                || halfExtents.GetY() <= 0 || halfExtents.GetZ() <= 0
                || !std::isfinite(rotation.LengthSq())
                || std::abs(rotation.LengthSq() - 1.0f) > 0.0001f))) {
        result.status = 1;
        return result;
    }
    SpatialLayerFilter layers(layerMask);
    IgnoreSingleBodyFilter bodies{BodyID(excluded)};
    const auto &query = world.GetNarrowPhaseQuery();
    if (kind == 0) {
        RRayCast ray{RVec3(origin), displacement};
        RayCastResult hit;
        if (query.CastRay(ray, hit, {}, layers, bodies)) {
            BodyLockRead lock(world.GetBodyLockInterface(), hit.mBodyID);
            if (!lock.Succeeded()) { result.status = 2; return result; }
            result.hits[0] = {hit.mBodyID.GetIndexAndSequenceNumber(), hit.mSubShapeID2.GetValue(),
                hit.mFraction, 0, ray.GetPointOnRay(hit.mFraction),
                lock.GetBody().GetWorldSpaceSurfaceNormal(hit.mSubShapeID2,
                    ray.GetPointOnRay(hit.mFraction))};
            result.count = 1;
        }
    } else {
        BoxShape box(halfExtents, 0); // exact authored box, no implicit convex-radius inflation
        RMat44 transform = RMat44::sRotationTranslation(rotation, RVec3(origin));
        if (kind == 1) {
            ClosestHitCollisionCollector<CastShapeCollector> collector;
            ShapeCastSettings settings;
            settings.mReturnDeepestPoint = true;
            query.CastShape(RShapeCast(&box, Vec3::sReplicate(1), transform, displacement),
                settings, RVec3::sZero(), collector, {}, layers, bodies);
            if (collector.HadHit()) {
                result.hits[0] = spatialHit(collector.mHit);
                result.hits[0].fraction = collector.mHit.mFraction;
                result.count = 1;
            }
        } else {
            SpatialOverlapCollector collector(result);
            query.CollideShape(&box, Vec3::sReplicate(1), transform, CollideShapeSettings{},
                RVec3::sZero(), collector, {}, layers, bodies);
            std::sort(result.hits.begin(), result.hits.begin() + result.count,
                [](const SpatialHit &a, const SpatialHit &b) {
                    return a.body < b.body || (a.body == b.body && a.subShape < b.subShape);
                });
        }
    }
    return result;
}
} // namespace solum::physics
