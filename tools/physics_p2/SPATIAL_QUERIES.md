# Existing Jolt World: spatial queries

Runtime owner: `World` in `solum_jolt_physics_jni.cpp`. Stateless C++ implementation:
`apps/engine/src/main/cpp/physics/SolumJoltSpatialQueries.h`. No second world, solver,
registry, renderer dependency or per-frame polling. Upstream authority: pinned Jolt5.3.0
`NarrowPhaseQuery.h`, `RayCast.h`, `ShapeCast.h`, `CollideShape.h` at
`0373ec0dd762e4bc2f6acdb08371ee84fa23c6db`, reused through existing static archive.

`SolumJoltPhysicsBackend.querySpatial(...)` is thin Android/JNI input/result glue. It calls
the SAME world as createFixture/step/fracture. Run serially on that world's owning thread,
between steps; never concurrently with close/Update or inside contact callbacks. This is the
existing backend calling contract, not a new concurrent-query guarantee.

## Supported contract

- RAYCAST: closest narrow-phase hit along `origin + displacement * fraction`, fraction0..1.
  Displacement includes the length, not just direction. Starting inside solid convex bodies
  yields fraction0; the reported surface normal at an interior point is Jolt's convention,
  not proof of an actual boundary crossing at that point.
- BOX_CAST: closest sweep of an oriented box, explicit half-extents and normalized XYZW
  quaternion. Returns contact on the target, opposing penetration-axis normal and fraction.
  Initial penetration requests Jolt's deepest-point calculation. Fractions/geometry are not
  a custom AABB approximation. Other query shapes are not exposed yet.
- BOX_OVERLAP: oriented box narrow-phase contacts. Up to16 records sorted by Jolt BodyID
  and SubShapeID. Contacts are not deduplicated bodies. `truncated=true` means more existed;
  it is NOT a complete set. A truncated subset has no cross-run selection guarantee.
- World-space meters, query orientation only (not renderer-local coordinates).
- Mask1 includes Jolt static layer0; mask2 moving/kinematic/soft layer1; mask3 both.
  These are the existing two Jolt object layers, NOT arbitrary gameplay collision channels.
  `excludedBodyId=-1` excludes none; otherwise skips that exact current Jolt BodyID.
- Invalid kinds/masks/vectors/box dimensions/non-unit rotations and zero-length casts
  reject. A rejected query is not silently converted into a successful empty result.
- Empty hit list is a valid miss. Queries do not step, drain contacts, move or identify bodies.

## Identity, lifetime and storage

Hits carry raw Jolt BodyID/SubShapeID plus registeredBodyGeneration when available; zero
generation means geometry NOT present in existing World's registered body map (e.g. fracture
source/fragments). Never construct a mutable BodyRef using a fabricated generation. No
AssetID, scene entityID or persistent cross-world identity is implied. IDs are meaningful
only for this backend instance and captured tick; deletion/replacement invalidates them.
worldGeneration is instance-scoped; equal numbers across backend instances do not identify
the same world. Closest equal-distance tie choice follows Jolt and is not further specified.

Result list and hits are immutable. JNI uses one native-order direct packet, header24bytes
(status,count,truncated,reserved,tick64) and16*48byte hit records (uint32 body/subshape,
8float metrics, uint64 registered generation). Integer IDs/tick do not pass through floats.
C++ collectors use fixed-capacity storage. Java allocates one small request array/direct
packet and result objects per call; this is not allocation-free and no performance claim.

## Reproducible checks

`python tools/physics_p2/check_spatial_queries.py`

Serial, pinned-source verification, 45°C guard, bounded compile/runtime timeouts/heaps;
reuses Jolt archive without rebuilding Jolt/Filament/APK. Outputs logs/source and binary
hashes/causal receipt to `_work/physics_spatial_20261112/receipt.json`.

Production C++ World checks: analytic ray/sweep, miss/inside, filters/exclusion, invalid
inputs, no step, deletion and explicit overlap overflow. ART checks actual Java→JNI→World
and packet/identity/closed-world behavior, including fracture geometry without fake BodyRef.
Existing36-case fracture device regression runs against the NEW library in an isolated
source overlay. Installed APK is unchanged; ordinary Activity acceptance stays deferred.
No sphere/capsule/general-convex query API, renderer proof or device performance acceptance
is implied by these checks. Negative determinant input matrices/mesh query authoring are
not supported by this quaternion+box API.
