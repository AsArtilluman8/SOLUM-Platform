package com.solum.engine.physics;

import java.util.ArrayList;
import java.util.Collections;
import java.util.List;

/**
 * Narrow Android JNI adapter for the pinned Jolt P2 bridge. It is not loaded as a fallback
 * solver: absent/unusable native code reports unavailable and the scene bridge preserves its
 * last valid display state. This adapter owns no Filament object and no Scene entity.
 */
public final class SolumJoltPhysicsBackend
        implements SolumPhysicsSceneBridge.Backend, AutoCloseable {
    public static final String BACKEND_ID = "SOLUM_JOLT_PHYSICS_P2_V1";
    public static final String JOLT_PIN = "0373ec0dd762e4bc2f6acdb08371ee84fa23c6db";
    private static final int CONTACT_STRIDE = 13;
    // JNI wire values are deliberately not BodyKind.ordinal(): the public enum is ordered by
    // gameplay semantics while the native adapter reserves 0 for static broadphase bodies.
    private static final int NATIVE_STATIC = 0;
    private static final int NATIVE_DYNAMIC = 1;
    private static final int NATIVE_KINEMATIC = 2;

    private static final boolean LIBRARY_LOADED;
    private static final String LOAD_STATUS;
    static {
        boolean loaded = false;
        String status = "NOT_ATTEMPTED";
        try {
            System.loadLibrary("solum_jolt_physics");
            loaded = true;
            status = "LOADED";
        } catch (Throwable error) {
            status = "LOAD_FAILED_" + error.getClass().getSimpleName();
        }
        LIBRARY_LOADED = loaded;
        LOAD_STATUS = status;
    }

    private long nativeWorld;
    private String status = LOAD_STATUS;
    private long worldGeneration = 1L;

    public SolumJoltPhysicsBackend() {
        if (!LIBRARY_LOADED) return;
        nativeWorld = nativeCreateWorld();
        status = nativeWorld == 0L ? "OWNER=Jolt;REASON=WORLD_CREATE_FAILED;ACTION=UNAVAILABLE"
            : "JOLT_WORLD_READY";
    }

    @Override public boolean isReady() {
        return nativeWorld != 0L && nativeIsReady(nativeWorld);
    }

    @Override public SolumPhysicsSceneBridge.BodyRef createFixture(
            SolumPhysicsSceneBridge.FixtureSpec spec) {
        requireReady();
        if (spec == null || spec.collider == null || spec.matterProfile == null) {
            throw new IllegalArgumentException("jolt_fixture_spec_missing");
        }
        double mass = spec.bodyKind == SolumPhysicsSceneBridge.BodyKind.DYNAMIC
            ? spec.dynamicMatterBinding.massKg : 0.0;
        long[] raw = nativeCreateBoxBody(nativeWorld, nativeBodyKind(spec.bodyKind),
            spec.collider.halfExtentX, spec.collider.halfExtentY, spec.collider.halfExtentZ,
            mass, spec.matterProfile.friction, spec.matterProfile.restitution,
            spec.initialTransform.matrix);
        if (raw == null || raw.length != 2 || raw[0] <= 0L || raw[1] <= 0L) {
            status = "OWNER=Jolt;REASON=BODY_CREATE_FAILED;ACTION=NO_FIXTURE";
            throw new IllegalStateException("jolt_body_create_failed");
        }
        if(spec.buoyancy!=null&&!nativeAttachBuoyantBox(nativeWorld,raw[0],raw[1],
                spec.matterProfile.densityKgM3,spec.buoyancy.wallM,spec.buoyancy.full,
                spec.buoyancy.contentsDensityKgM3)){
            nativeDestroyBody(nativeWorld,raw[0],raw[1]);
            throw fluidFailure("ATTACH_REJECTED",spec.stableId);
        }
        status = "JOLT_BODY_CREATED";
        return new SolumPhysicsSceneBridge.BodyRef(raw[0], raw[1]);
    }

    @Override public void destroyBody(SolumPhysicsSceneBridge.BodyRef body) {
        if (body == null || nativeWorld == 0L) return;
        if (!nativeDestroyBody(nativeWorld, body.bodyId, body.bodyGeneration)) {
            status = "OWNER=Jolt;REASON=BODY_DESTROY_REJECTED;ACTION=STALE_SAFE";
            return;
        }
        status = "JOLT_BODY_DESTROYED";
    }

    @Override public void step(float fixedStepSeconds) {
        requireReady();
        if (Float.floatToIntBits(fixedStepSeconds)
                != Float.floatToIntBits(SolumPhysicsSceneBridge.FIXED_STEP_SECONDS)) {
            throw new IllegalArgumentException("jolt_fixed_step_contract_violation");
        }
        if (!nativeStep(nativeWorld, fixedStepSeconds)) {
            status = "OWNER=Jolt;REASON=UPDATE_FAILED;ACTION=LAST_VALID";
            throw new IllegalStateException("jolt_step_failed");
        }
        status = "JOLT_FIXED_STEP_COMMITTED";
    }

    @Override public SolumPhysicsSceneBridge.Snapshot readCommittedSnapshot(
            SolumPhysicsSceneBridge.BodyRef body) {
        requireReady();
        if (body == null) return null;
        float[] matrix = nativeReadRigidSnapshot(
            nativeWorld, body.bodyId, body.bodyGeneration);
        if (matrix == null || matrix.length != 16) return null;
        return new SolumPhysicsSceneBridge.Snapshot(worldGeneration, body.bodyId,
            body.bodyGeneration, nativeCurrentTick(nativeWorld),
            new SolumPhysicsSceneBridge.RigidTransform(matrix));
    }

    @Override public List<SolumPhysicsSceneBridge.Contact> drainCommittedContacts() {
        requireReady();
        double[] packed = nativeDrainContactsPacked(nativeWorld);
        if (packed == null || packed.length == 0) return Collections.emptyList();
        if (packed.length % CONTACT_STRIDE != 0) {
            status = "OWNER=Jolt;REASON=CONTACT_PACKET_INVALID;ACTION=CONTACTS_REJECTED";
            return Collections.emptyList();
        }
        List<SolumPhysicsSceneBridge.Contact> contacts = new ArrayList<>(
            packed.length / CONTACT_STRIDE);
        for (int offset = 0; offset < packed.length; offset += CONTACT_STRIDE) {
            int phaseOrdinal = (int) packed[offset];
            if (phaseOrdinal < 0
                    || phaseOrdinal >= SolumPhysicsSceneBridge.ContactPhase.values().length) {
                status = "OWNER=Jolt;REASON=CONTACT_PHASE_INVALID;ACTION=CONTACT_REJECTED";
                continue;
            }
            try {
                contacts.add(new SolumPhysicsSceneBridge.Contact(
                    SolumPhysicsSceneBridge.ContactPhase.values()[phaseOrdinal],
                    worldGeneration, (long) packed[offset + 1],
                    (long) packed[offset + 2], (long) packed[offset + 3],
                    (long) packed[offset + 4], (long) packed[offset + 5],
                    new float[] {(float) packed[offset + 6], (float) packed[offset + 7],
                        (float) packed[offset + 8]},
                    new float[] {(float) packed[offset + 9], (float) packed[offset + 10],
                        (float) packed[offset + 11]},
                    (float) packed[offset + 12]));
            } catch (IllegalArgumentException rejected) {
                status = "OWNER=Jolt;REASON=CONTACT_DECODE_INVALID;ACTION=CONTACT_REJECTED";
            }
        }
        return Collections.unmodifiableList(contacts);
    }

    @Override public void queueKinematicTarget(SolumPhysicsSceneBridge.BodyRef body,
            SolumPhysicsSceneBridge.RigidTransform target) {
        requireReady();
        if (body == null || target == null || !nativeSetKinematicTarget(nativeWorld,
                body.bodyId, body.bodyGeneration, target.matrix)) {
            status = "OWNER=Jolt;REASON=KINEMATIC_TARGET_REJECTED;ACTION=LAST_VALID";
            throw new IllegalStateException("jolt_kinematic_target_rejected");
        }
        status = "JOLT_KINEMATIC_TARGET_QUEUED";
    }

    @Override public void queueStaticRebuild(SolumPhysicsSceneBridge.BodyRef body,
            SolumPhysicsSceneBridge.RigidTransform target) {
        requireReady();
        if (body == null || target == null || !nativeSetStaticTransformAtSafeBoundary(
                nativeWorld, body.bodyId, body.bodyGeneration, target.matrix)) {
            status = "OWNER=Jolt;REASON=STATIC_SAFE_BOUNDARY_REJECTED;ACTION=LAST_VALID";
            throw new IllegalStateException("jolt_static_safe_boundary_rejected");
        }
        status = "JOLT_STATIC_TRANSFORM_COMMITTED_SAFE_BOUNDARY";
    }

    public String status() { return status; }
    static void validatePanel(double[] profile,int cells,float width){
        if(!LIBRARY_LOADED)throw new IllegalStateException("PANEL_NATIVE_UNAVAILABLE");
        nativeValidatePanel(profile,cells,width);
    }
    static double[] panelExample(int index){
        if(!LIBRARY_LOADED)throw new IllegalStateException("PANEL_NATIVE_UNAVAILABLE");
        return nativePanelExample(index);
    }
    public SolumPhysicsSceneBridge.BodyRef createPanel(SolumDeformablePanelSpec spec){
        requireReady();if(spec==null)throw new IllegalArgumentException("PANEL_REQUIRED");
        long[] ref=nativeCreatePanelV2(nativeWorld,spec.nativeProfile(),spec.cells,spec.width,spec.x,spec.y,spec.z,spec.separable);
        if(ref==null||ref.length!=2)throw panelFailure("PANEL_CREATE_FAILED","panel_recipe");
        return new SolumPhysicsSceneBridge.BodyRef(ref[0],ref[1]);
    }
    /** Exact 6 vertices/tile: XYZ (12 bytes) or XYZ+tangent quaternion (28 bytes), native world geometry. */
    public void writePanelVertices(SolumPhysicsSceneBridge.BodyRef body,java.nio.ByteBuffer buffer){
        requireReady();if(body==null||buffer==null||!buffer.isDirect()||buffer.isReadOnly()
                ||!nativePanelBuffer(nativeWorld,body.bodyId,body.bodyGeneration,buffer))
            throw panelFailure("PANEL_BUFFER_REJECTED","owned_direct_buffer");
    }
    public double[] readPanelStatistics(SolumPhysicsSceneBridge.BodyRef body){
        requireReady();double[] r=body==null?null:nativePanelStats(nativeWorld,body.bodyId,body.bodyGeneration);
        if(r==null)throw panelFailure("PANEL_STATS_REJECTED","body_ref");
        for(double value:r)if(!Double.isFinite(value))throw panelFailure("PANEL_STATS_NONFINITE","body_ref");return r;
    }
    /** Explicit experiment launch: reset a dynamic projectile at the supplied rigid pose, J=m*v. */
    public void scheduleLaunch(SolumPhysicsSceneBridge.BodyRef body,SolumPhysicsSceneBridge.RigidTransform pose,
            float impulseX,float impulseY,float impulseZ,long atTick){
        requireReady();if(body==null||pose==null||!nativeQueueLaunch(nativeWorld,body.bodyId,body.bodyGeneration,
                pose.matrix,impulseX,impulseY,impulseZ,atTick))throw panelFailure("LAUNCH_REJECTED","body_tick_impulse");
    }
    private IllegalStateException panelFailure(String code,String input){
        status="OWNER=JoltDeformation;REASON_CODE="+code+";INPUT_STATE="+input
            +";EXPECTED=valid_owned_panel_state;ACTUAL=rejected;ACTION_TAKEN=KEEP_SOURCE";
        return new IllegalStateException(status);
    }
    private static native double[] nativePanelExample(int index);
    private static native void nativeValidatePanel(double[] profile,int cells,float width);
    private static native long[] nativeCreatePanel(long world,double[] profile,int cells,float width,float x,float y,float z);
    private static native long[] nativeCreatePanelV2(long world,double[] profile,int cells,float width,float x,float y,float z,boolean separable);
    private static native boolean nativePanelBuffer(long world,long id,long generation,java.nio.ByteBuffer buffer);
    private static native double[] nativePanelStats(long world,long id,long generation);
    private static native boolean nativeQueueLaunch(long world,long id,long generation,float[] matrix,float x,float y,float z,long tick);
    public static final class FractureRef {
        private final SolumJoltPhysicsBackend owner;private final long id;
        private FractureRef(SolumJoltPhysicsBackend owner,long id){this.owner=owner;this.id=id;}
    }
    public static double[] fractureExample(int index){
        if(!LIBRARY_LOADED)throw new IllegalStateException("FRACTURE_NATIVE_UNAVAILABLE");
        return nativeFractureExample(index);
    }
    public static int fractureVertexBudget(){return nativeFractureVertexBudget();}
    public void writeBoxVertices(SolumPhysicsSceneBridge.BodyRef ref,java.nio.ByteBuffer buffer){
        requireReady();if(ref==null||buffer==null||!buffer.isDirect()||buffer.isReadOnly()||
            !nativeBoxBuffer(nativeWorld,ref.bodyId,ref.bodyGeneration,buffer))throw fractureFailure("BOX_RENDER_BUFFER_OR_REF");
    }
    public FractureRef createFractureSlab(SolumFractureSlabSpec spec){
        requireReady();if(spec==null)throw fractureFailure("SPEC_REQUIRED");
        long id=nativeCreateFracture(nativeWorld,spec.nativeProfile(),spec.width,spec.height,spec.x,spec.y,spec.z,spec.seed);
        if(id<=0)throw fractureFailure("SLAB_CREATE_OR_PARENT_BUDGET");return new FractureRef(this,id);
    }
    private void requireFracture(FractureRef ref){requireReady();if(ref==null||ref.owner!=this)throw fractureFailure("CROSS_WORLD_OR_NULL_REF");}
    public void writeFractureVertices(FractureRef ref,java.nio.ByteBuffer buffer){
        requireFracture(ref);if(buffer==null||!buffer.isDirect()||buffer.isReadOnly()||!nativeFractureBuffer(nativeWorld,ref.id,buffer))
            throw fractureFailure("MESH_BUFFER_OR_STALE_REF");
    }
    public double[] readFractureStatistics(FractureRef ref){
        requireFracture(ref);double[] v=nativeFractureStats(nativeWorld,ref.id);
        if(v==null||v.length!=18)throw fractureFailure("STATS_OR_STALE_REF");
        for(double n:v)if(!Double.isFinite(n))throw fractureFailure("NONFINITE_STATS");
        if(v[8]>=10){String reason=v[8]==11?"CONVEX_HULL_REJECTED":v[8]==12?"BODY_BUDGET_EXHAUSTED":"GEOMETRY_PREPARATION_REJECTED";
            status="OWNER=JoltFracture;REASON_CODE="+reason+";INPUT_STATE=mounted_slab_broken_"+(int)v[0]
                +";EXPECTED=all_fragments_prepared_atomically;ACTUAL=preparation_rejected;ACTION_TAKEN=ROLLBACK_NEW_BODIES_KEEP_SOURCE";}
        return v;
    }
    public void destroyFractureSlab(FractureRef ref){requireFracture(ref);if(!nativeDestroyFracture(nativeWorld,ref.id))throw fractureFailure("DESTROY_STALE_REF");}
    private IllegalStateException fractureFailure(String reason){return new IllegalStateException(
        "OWNER=JoltFracture;REASON_CODE="+reason+";INPUT_STATE=slab_api;EXPECTED=owned_bounded_state;ACTUAL=rejected;ACTION_TAKEN=KEEP_SOURCE");}
    private static native double[] nativeFractureExample(int index);
    private static native int nativeFractureVertexBudget();
    private static native long nativeCreateFracture(long world,double[] profile,float width,float height,float x,float y,float z,int seed);
    private static native boolean nativeFractureBuffer(long world,long id,java.nio.ByteBuffer buffer);
    private static native double[] nativeFractureStats(long world,long id);
    private static native boolean nativeDestroyFracture(long world,long id);
    private static native boolean nativeBoxBuffer(long world,long id,long generation,java.nio.ByteBuffer buffer);
    /** Cold authoring configuration; native fixed-step owner applies fluid to all opted-in bodies. */
    public void setFluidPlane(SolumFluidPlane plane){
        requireReady();
        if(!nativeSetFluidPlane(nativeWorld,plane!=null,plane==null?0:plane.surfaceY,
                plane==null?1000:plane.densityKgM3,plane==null?.5f:plane.linearDrag,
                plane==null?.05f:plane.angularDrag))throw fluidFailure("PLANE_REJECTED","fluid_config");
    }
    /** Configure the existing Matter fluid after setFluidPlane: min/max X,Z,
     * amplitude metres,cycles X/Z,angular speeds A/B,flow X/Z m/s (11 values).
     * Optional12th value selects0 legacy,1 vertical spectrum,2 bounded choppy
     * Gerstner with inverse world queries and optional authored bed attenuation.
     * Optional13th is wind rotation radians (model2 only). The
     * geometric-mean cycles set its base wavelength, speeds scale dispersion.
     * Native C++ owns validation/evaluation; cold JNI call,not a per-body tick.
     * Body centre selects bounds,local tangent plane approximates waves; not
     * clipped shoreline volume. setFluidPlane resets this optional surface. */
    public void setFluidSurface(double[] parameters){
        requireReady();
        if(parameters==null||(parameters.length!=11&&parameters.length!=12&&parameters.length!=13)||!nativeSetFluidSurface(nativeWorld,parameters))
            throw fluidFailure("SURFACE_REJECTED","bounded_wave_profile");
    }
    /** Cold authored bed grid:row-major world Y in metres;bounds min/max X,Z,
     * wave-mask depth, optional run-up blend width (default zero).
     * Complete C++ validation precedes atomic replacement.
     * No Java semantic sampler or per-body JNI;setFluidPlane clears the grid. */
    public void setFluidBed(int columns,int rows,double[] bounds,float[] heights){
        requireReady();
        if(!nativeSetFluidBed(nativeWorld,columns,rows,bounds,heights))
            throw fluidFailure("BED_REJECTED","authored_height_grid");
    }
    /** Cold diagnostic:mass,envelope,submerged,world CoB xyz,velocity xyz,angular speed,tick,factor. */
    public double[] readFluidState(SolumPhysicsSceneBridge.BodyRef body){
        requireReady();if(body==null)throw fluidFailure("BODY_REQUIRED","null");
        double[] values=nativeFluidReadback(nativeWorld,body.bodyId,body.bodyGeneration);
        if(values==null||values.length!=12)throw fluidFailure("READBACK_REJECTED","body_ref");
        for(double value:values)if(!Double.isFinite(value))throw fluidFailure("READBACK_NONFINITE","body_ref");
        return values;
    }
    private IllegalStateException fluidFailure(String code,String input){
        status="OWNER=JoltFluid;REASON_CODE="+code+";INPUT_STATE="+input
            +";EXPECTED=valid_fluid_body_contract;ACTUAL=rejected;ACTION_TAKEN=KEEP_SOURCE";
        return new IllegalStateException(status);
    }
    private static native boolean nativeSetFluidPlane(long world,boolean enabled,double y,double density,float linear,float angular);
    private static native boolean nativeSetFluidSurface(long world,double[] parameters);
    private static native boolean nativeSetFluidBed(long world,int columns,int rows,double[] bounds,float[] heights);
    private static native boolean nativeAttachBuoyantBox(long world,long raw,long generation,double density,float wall,boolean full,double contentsDensity);
    private static native double[] nativeFluidReadback(long world,long raw,long generation);
    public String loadStatus() { return LOAD_STATUS; }
    public static boolean isLibraryLoaded() { return LIBRARY_LOADED; }

    /** Actual native Jolt values after accepted body creation; never inferred from UI state. */
    public double[] readActualBodyProperties(SolumPhysicsSceneBridge.BodyRef body) {
        requireReady();
        if (body == null) throw new IllegalArgumentException("jolt_body_ref_missing");
        double[] values = nativeReadBodyProperties(
            nativeWorld, body.bodyId, body.bodyGeneration);
        if (values == null || values.length != 3
                || !Double.isFinite(values[0]) || !Double.isFinite(values[1])
                || !Double.isFinite(values[2])) {
            status = "OWNER=Jolt;REASON=BODY_PROPERTY_READBACK_FAILED;ACTION=NO_APPLIED_CLAIM";
            throw new IllegalStateException("jolt_body_property_readback_failed");
        }
        return values;
    }

    public enum SpatialQueryKind { RAYCAST, BOX_CAST, BOX_OVERLAP }

    /** Geometry identity at a captured tick, not an AssetID or automatically a mutable BodyRef. */
    public static final class SpatialHit {
        public final long bodyId, subShapeId, registeredBodyGeneration;
        public final float fraction, penetration, x, y, z, normalX, normalY, normalZ;
        private SpatialHit(java.nio.ByteBuffer packet) {
            bodyId = Integer.toUnsignedLong(packet.getInt());
            subShapeId = Integer.toUnsignedLong(packet.getInt());
            fraction = packet.getFloat(); penetration = packet.getFloat();
            x = packet.getFloat(); y = packet.getFloat(); z = packet.getFloat();
            normalX = packet.getFloat(); normalY = packet.getFloat(); normalZ = packet.getFloat();
            registeredBodyGeneration = packet.getLong();
        }
    }

    public static final class SpatialQueryResult {
        public final long worldGeneration, tick;
        public final boolean truncated;
        public final List<SpatialHit> hits;
        private SpatialQueryResult(long worldGeneration, long tick, boolean truncated,
                List<SpatialHit> hits) {
            this.worldGeneration = worldGeneration; this.tick = tick; this.truncated = truncated;
            this.hits = Collections.unmodifiableList(hits);
        }
    }

    /**
     * Call on this world's owning serial thread, between steps, never from contact callbacks.
     * All vectors are world-space meters. displacement includes cast length. Mask1 static,
     * mask2 moving/soft, mask3 both; excludedBodyId=-1 means none. Ray ignores half/rotation.
     * Box rotation is normalized quaternion XYZW. Empty success differs from rejected input.
     */
    public SpatialQueryResult querySpatial(SpatialQueryKind kind, float[] origin,
            float[] displacement, float[] halfExtents, float[] rotation,
            int layerMask, long excludedBodyId) {
        requireReady();
        if (kind == null || origin == null || origin.length != 3
                || displacement == null || displacement.length != 3
                || (kind != SpatialQueryKind.RAYCAST && (halfExtents == null
                    || halfExtents.length != 3 || rotation == null || rotation.length != 4)))
            throw spatialFailure("INPUT_LAYOUT_INVALID");
        float[] input = new float[13];
        System.arraycopy(origin, 0, input, 0, 3);
        System.arraycopy(displacement, 0, input, 3, 3);
        input[12] = 1;
        if (kind != SpatialQueryKind.RAYCAST) {
            System.arraycopy(halfExtents, 0, input, 6, 3);
            System.arraycopy(rotation, 0, input, 9, 4);
        }
        int nativeKind = kind == SpatialQueryKind.RAYCAST ? 0
            : kind == SpatialQueryKind.BOX_CAST ? 1 : 2;
        java.nio.ByteBuffer packet = java.nio.ByteBuffer.allocateDirect(24 + 16 * 48)
            .order(java.nio.ByteOrder.nativeOrder());
        if (!nativeSpatialQuery(nativeWorld, nativeKind, input, layerMask, excludedBodyId, packet))
            throw spatialFailure("NATIVE_BOUNDARY_REJECTED");
        int code = packet.getInt(), count = packet.getInt(), truncated = packet.getInt();
        packet.getInt(); long tick = packet.getLong();
        if (code != 0 || count < 0 || count > 16 || truncated < 0 || truncated > 1)
            throw spatialFailure(code == 1 ? "INPUT_VALUE_INVALID" : code == 2
                ? "BODY_READ_FAILED" : code == 3 ? "WORLD_UNAVAILABLE" : "RESULT_PACKET_INVALID");
        List<SpatialHit> hits = new ArrayList<>(count);
        for (int index = 0; index < count; index++) hits.add(new SpatialHit(packet));
        return new SpatialQueryResult(worldGeneration, tick, truncated == 1, hits);
    }

    private static IllegalArgumentException spatialFailure(String reason) {
        return new IllegalArgumentException("OWNER=JoltSpatialQueries;REASON_CODE=" + reason
            + ";INPUT_STATE=query_request;EXPECTED=valid_query_at_world_safe_boundary"
            + ";ACTUAL=rejected;ACTION_TAKEN=NO_WORLD_MUTATION_NO_FAKE_EMPTY_RESULT");
    }
    private static native boolean nativeSpatialQuery(long world, int kind, float[] input,
        int layerMask, long excludedBodyId, java.nio.ByteBuffer output);

    @Override public void close() {
        if (nativeWorld != 0L) nativeDestroyWorld(nativeWorld);
        nativeWorld = 0L;
        worldGeneration++;
        status = "JOLT_WORLD_RELEASED";
    }

    private void requireReady() {
        if (!isReady()) {
            status = "OWNER=Jolt;REASON=BACKEND_UNAVAILABLE;ACTION=SOURCE_LAST_VALID";
            throw new IllegalStateException("jolt_backend_unavailable_" + LOAD_STATUS);
        }
    }

    private static int nativeBodyKind(SolumPhysicsSceneBridge.BodyKind bodyKind) {
        if (bodyKind == SolumPhysicsSceneBridge.BodyKind.STATIC) return NATIVE_STATIC;
        if (bodyKind == SolumPhysicsSceneBridge.BodyKind.DYNAMIC) return NATIVE_DYNAMIC;
        if (bodyKind == SolumPhysicsSceneBridge.BodyKind.KINEMATIC) return NATIVE_KINEMATIC;
        throw new IllegalArgumentException("jolt_body_kind_unknown");
    }

    private static native long nativeCreateWorld();
    private static native void nativeDestroyWorld(long world);
    private static native boolean nativeIsReady(long world);
    private static native long[] nativeCreateBoxBody(long world, int bodyKind,
        float halfExtentX, float halfExtentY, float halfExtentZ, double massKg,
        float friction, float restitution, float[] initialRigidMatrix);
    private static native boolean nativeDestroyBody(long world, long bodyId, long bodyGeneration);
    private static native boolean nativeStep(long world, float fixedStepSeconds);
    private static native long nativeCurrentTick(long world);
    private static native float[] nativeReadRigidSnapshot(long world, long bodyId,
        long bodyGeneration);
    private static native double[] nativeReadBodyProperties(long world, long bodyId,
        long bodyGeneration);
    private static native double[] nativeDrainContactsPacked(long world);
    private static native boolean nativeSetKinematicTarget(long world, long bodyId,
        long bodyGeneration, float[] targetRigidMatrix);
    private static native boolean nativeSetStaticTransformAtSafeBoundary(long world,
        long bodyId, long bodyGeneration, float[] targetRigidMatrix);
}
