package com.solum.engine.physics;

import com.solum.engine.matter.*;
import java.util.Arrays;

/** Isolated ART -> actual JNI -> existing Jolt World, no APK installation or renderer. */
public final class SpatialQueriesDeviceCheck {
    private static int checks;
    private static void check(boolean ok, String reason) {
        if (!ok) throw new AssertionError(reason);
        checks++; System.out.println("PASS " + reason);
    }
    private static SolumPhysicsSceneBridge.RigidTransform pose(float x) {
        return new SolumPhysicsSceneBridge.RigidTransform(new float[]{
            1,0,0,0,0,1,0,0,0,0,1,0,x,0,0,1});
    }
    public static void main(String[] args) {
        try { run(); System.exit(0); }
        catch (Throwable error) { error.printStackTrace(); System.exit(2); }
    }
    private static void run() {
        float[] origin = {0,0,0}, delta = {10,0,0}, half = {.5f,.5f,.5f}, rotation = {0,0,0,1};
        SolumMatterProfile stone = SolumMatterCatalog.require("solum.stone").profile;
        try (SolumJoltPhysicsBackend backend = new SolumJoltPhysicsBackend()) {
            check(backend.isReady(), "native_ready");
            SolumPhysicsSceneBridge.BodyRef body = backend.createFixture(
                SolumPhysicsSceneBridge.FixtureSpec.solidBox("query.box", "query.visual",
                    SolumPhysicsSceneBridge.BodyKind.STATIC, pose(5),
                    new SolumPhysicsSceneBridge.BoxCollider(1,1,1), stone));
            SolumJoltPhysicsBackend.SpatialQueryResult ray = backend.querySpatial(
                SolumJoltPhysicsBackend.SpatialQueryKind.RAYCAST, origin, delta, null, null, 3, -1);
            check(ray.hits.size() == 1 && ray.hits.get(0).bodyId == body.bodyId
                && ray.hits.get(0).registeredBodyGeneration == body.bodyGeneration,
                "actual_registered_identity_not_entity_id");
            check(ray.tick == 0 && ray.worldGeneration == 1 && !ray.truncated,
                "integer_tick_world_generation_packet");
            check(Math.abs(ray.hits.get(0).fraction - .4f) < 1e-5f
                && Math.abs(ray.hits.get(0).x - 4) < 1e-5f
                && ray.hits.get(0).normalX < -.99f, "ray_metric_packet");
            try { ray.hits.clear(); throw new AssertionError("mutable_hits"); }
            catch (UnsupportedOperationException expected) { check(true, "immutable_hits"); }
            SolumJoltPhysicsBackend.SpatialQueryResult cast = backend.querySpatial(
                SolumJoltPhysicsBackend.SpatialQueryKind.BOX_CAST, origin, delta, half, rotation, 3, -1);
            check(cast.hits.size() == 1 && Math.abs(cast.hits.get(0).fraction - .35f) < .001f,
                "shape_cast_native_path");
            check(backend.querySpatial(SolumJoltPhysicsBackend.SpatialQueryKind.BOX_OVERLAP,
                new float[]{5,0,0}, new float[]{0,0,0}, half, rotation, 3, -1).hits.size() == 1,
                "overlap_native_path");
            check(backend.querySpatial(SolumJoltPhysicsBackend.SpatialQueryKind.RAYCAST,
                origin, delta, null, null, 3, body.bodyId).hits.isEmpty(), "excluded_body");
            boolean badId = false;
            try { backend.querySpatial(SolumJoltPhysicsBackend.SpatialQueryKind.RAYCAST,
                origin, delta, null, null, 3, 0x80000000L); }
            catch (IllegalArgumentException error) { badId = error.getMessage().contains("NATIVE_BOUNDARY_REJECTED"); }
            check(badId, "reserved_body_id_rejected");
            for (float[] bad : new float[][]{{0,0,0}, {Float.NaN,0,0}, {Float.POSITIVE_INFINITY,0,0}}) {
                boolean rejected = false;
                try { backend.querySpatial(SolumJoltPhysicsBackend.SpatialQueryKind.RAYCAST,
                    origin, bad, null, null, 3, -1); }
                catch (IllegalArgumentException error) {
                    rejected = error.getMessage().contains("REASON_CODE=INPUT_VALUE_INVALID");
                }
                check(rejected, "invalid_not_fake_empty_" + Arrays.toString(bad));
            }
            check(backend.readCommittedSnapshot(body).tick == 0, "query_did_not_step_world");
            backend.destroyBody(body);
            check(backend.querySpatial(SolumJoltPhysicsBackend.SpatialQueryKind.RAYCAST,
                origin, delta, null, null, 3, -1).hits.isEmpty(), "destroyed_not_returned");
            // Fracture source exists in the same world but is not a registered BodyRef.
            SolumJoltPhysicsBackend.FractureRef slab = backend.createFractureSlab(
                SolumFractureSlabSpec.example(0,0,0,0,42));
            SolumJoltPhysicsBackend.SpatialQueryResult geometry = backend.querySpatial(
                SolumJoltPhysicsBackend.SpatialQueryKind.RAYCAST, new float[]{0,0,2},
                new float[]{0,0,-4}, null, null, 3, -1);
            check(geometry.hits.size() == 1 && geometry.hits.get(0).registeredBodyGeneration == 0,
                "fracture_geometry_not_forged_body_ref");
            backend.destroyFractureSlab(slab);
        }
        SolumJoltPhysicsBackend closed = new SolumJoltPhysicsBackend(); closed.close();
        boolean rejected = false;
        try { closed.querySpatial(SolumJoltPhysicsBackend.SpatialQueryKind.RAYCAST,
            origin, delta, null, null, 3, -1); }
        catch (IllegalStateException expected) { rejected = true; }
        check(rejected, "closed_world_unavailable");
        System.out.println("SPATIAL_QUERIES_ART_PASS checks=" + checks);
    }
}
