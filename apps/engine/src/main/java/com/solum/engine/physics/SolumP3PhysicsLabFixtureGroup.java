package com.solum.engine.physics;

import android.content.res.AssetManager;

import com.google.android.filament.Box;
import com.google.android.filament.Engine;
import com.google.android.filament.EntityManager;
import com.google.android.filament.IndexBuffer;
import com.google.android.filament.Material;
import com.google.android.filament.MaterialInstance;
import com.google.android.filament.RenderableManager;
import com.google.android.filament.Scene;
import com.google.android.filament.SurfaceOrientation;
import com.google.android.filament.TransformManager;
import com.google.android.filament.VertexBuffer;
import com.solum.engine.matter.SolumBodyMatterBinding;
import com.solum.engine.matter.SolumMatterProfile;
import com.solum.engine.matter.SolumMatterCatalog;
import com.solum.engine.matter.SolumMatterNative;

import java.io.ByteArrayOutputStream;
import java.io.InputStream;
import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import java.nio.FloatBuffer;
import java.nio.ShortBuffer;
import java.util.ArrayList;
import java.util.List;
import java.util.LinkedHashMap;
import java.util.Arrays;

/**
 * Visible, explicitly-owned P3 Physics Lab built on the accepted P2 Jolt scene bridge.
 *
 * <p>The group never acquires an imported-world or character entity. Jolt writes only its
 * owned rigid parent transforms; renderable children contain visual scale. Matter is
 * construction truth and remains independent from the visual Filament material.</p>
 */
public final class SolumP3PhysicsLabFixtureGroup
        implements SolumPhysicsSceneBridge.ContactSink, AutoCloseable {
    public static final String OWNER = "SolumP3PhysicsLabFixtureGroup";
    public static final String MATERIAL_ASSET = "env/p63/solum_physics_lab_v1.filamat";
    private static final String GROUND_ID = "p3.physics_lab.static_ground";
    private static final String BOX_ID = "p3.physics_lab.dynamic_box";
    private static final float BOX_HALF = 0.45f;
    private static final float GROUND_HALF_XZ = 2.5f;
    private static final float GROUND_HALF_Y = 0.20f;
    // Raised, dedicated fixture island: it cannot z-fight the existing Meadow ground.
    private static final float DEFAULT_LAB_X = 0.0f;
    private static final float DEFAULT_LAB_Z = 6.0f;
    private static final float DEFAULT_LAB_GROUND_Y = 1.25f;

    public enum Profile {
        STONE("solum.stone"),
        RUBBER("solum.rubber"),
        OAK("solum.wood.oak.dry"),
        PINE("solum.wood.pine.dry"),
        STEEL("solum.metal.steel"),
        ALUMINIUM("solum.metal.aluminium"),
        GLASS("solum.glass"),
        CORK("solum.cork");

        public final String label;
        public final double densityKgM3;
        public final float friction;
        public final float restitution;
        public final SolumMatterProfile matter;

        Profile(String id) {
            SolumMatterCatalog.Entry entry = SolumMatterCatalog.require(id);
            matter = entry.profile;
            this.label = entry.label;
            this.densityKgM3 = matter.densityKgM3;
            this.friction = matter.friction;
            this.restitution = matter.restitution;
        }

        Profile next() { Profile[] all = values(); return all[(ordinal() + 1) % all.length]; }
    }

    /** Bounded lab scenarios share this owner/backend; deformable panels use actual Jolt soft bodies. */
    public enum Scenario { DROP, SLOPE, DOMINO, WATER, DEFORMATION, FRACTURE }

    private static final class ExtraFixture {
        final String id;
        final SolumPhysicsSceneBridge.BodyKind kind;
        final SolumPhysicsSceneBridge.RigidTransform initial;
        final float halfX, halfY, halfZ;
        int parent, visual;
        SolumMatterProfile matter;
        SolumBuoyantBox buoyancy;
        MaterialInstance ownMaterial;

        ExtraFixture(String id, SolumPhysicsSceneBridge.BodyKind kind,
                SolumPhysicsSceneBridge.RigidTransform initial,
                float halfX, float halfY, float halfZ) {
            this.id = id;
            this.kind = kind;
            this.initial = initial;
            this.halfX = halfX; this.halfY = halfY; this.halfZ = halfZ;
        }
    }

    public static final class Readback {
        public final String status;
        public final String reason;
        public final boolean backendReady;
        public final boolean spawned;
        public final boolean running;
        public final boolean debugVisible;
        public final String profile;
        public final String scenario;
        public final double requestedDensityKgM3;
        public final double requestedMassKg;
        public final float requestedFriction;
        public final float requestedRestitution;
        public final double actualMassKg;
        public final double actualFriction;
        public final double actualRestitution;
        public final long fixedTicks;
        public final long transformWrites;
        public final int contacts;
        public final float dynamicY;
        public final int visibleFixtureCount;
        public final boolean renderLayerCommitted;

        private Readback(String status, String reason, boolean backendReady, boolean spawned,
                boolean running, boolean debugVisible, Profile profile, Scenario scenario,
                double requestedMassKg,
                double actualMassKg, double actualFriction, double actualRestitution,
                long fixedTicks, long transformWrites, int contacts, float dynamicY,
                int visibleFixtureCount, boolean renderLayerCommitted) {
            this.status = status;
            this.reason = reason;
            this.backendReady = backendReady;
            this.spawned = spawned;
            this.running = running;
            this.debugVisible = debugVisible;
            this.profile = profile.label;
            this.scenario = scenario.name();
            this.requestedDensityKgM3 = profile.densityKgM3;
            this.requestedMassKg = requestedMassKg;
            this.requestedFriction = profile.friction;
            this.requestedRestitution = profile.restitution;
            this.actualMassKg = actualMassKg;
            this.actualFriction = actualFriction;
            this.actualRestitution = actualRestitution;
            this.fixedTicks = fixedTicks;
            this.transformWrites = transformWrites;
            this.contacts = contacts;
            this.dynamicY = dynamicY;
            this.visibleFixtureCount = visibleFixtureCount;
            this.renderLayerCommitted = renderLayerCommitted;
        }
    }

    private final AssetManager assets;
    private final Engine engine;
    private final Scene scene;
    private final float labX;
    private final float labZ;
    private final float labGroundY;
    private final float labBoxStartY;
    private SolumJoltPhysicsBackend backend;
    private SolumPhysicsSceneBridge bridge;
    private SolumFilamentPhysicsTransformSink transformSink;
    private SolumPhysicsSceneBridge.FixtureBinding dynamicBinding;
    private Profile profile = Profile.STONE;
    private final LinkedHashMap<String, SolumPhysicsSceneBridge.FixtureSpec> authoredBodies = new LinkedHashMap<>();
    private LinkedHashMap<String, SolumPhysicsSceneBridge.FixtureSpec> restoreBodies;
    private final Scenario scenario;
    private final List<ExtraFixture> extras = new ArrayList<>();
    private boolean running;
    private boolean debugVisible;
    private int contacts;
    private float[] lastContactPoint;
    private String status = "P3_LAB_NOT_SPAWNED";
    private String reason = "OWNER=P3;REASON=NOT_SPAWNED;ACTION=SOURCE_UNCHANGED";
    private double requestedMassKg = Double.NaN;
    private double actualMassKg = Double.NaN;
    private double actualFriction = Double.NaN;
    private double actualRestitution = Double.NaN;

    private Material material;
    private MaterialInstance groundMaterial;
    private MaterialInstance boxMaterial;
    private MaterialInstance debugMaterial;
    private MaterialInstance contactMaterial;
    private VertexBuffer cubeVertices;
    private IndexBuffer cubeIndices;
    private IndexBuffer lineIndices;
    private int groundParent;
    private int boxParent;
    private int groundVisual;
    private int boxVisual;
    private int groundDebug;
    private int boxDebug;
    private int contactVisual;
    private boolean renderLayerCommitted;
    private SolumFluidPlane fluid;
    private int waterVisual;
    private Material waterMaterial;
    private MaterialInstance waterInstance;
    private final List<SolumDeformablePanelSpec> panelRecipes=new ArrayList<>();
    private final List<SolumPhysicsSceneBridge.BodyRef> panelBodies=new ArrayList<>();
    private final List<SolumFilamentDeformablePanel> panelViews=new ArrayList<>();
    private Material panelMaterial;
    private final List<SolumFractureSlabSpec> fractureRecipes=new ArrayList<>();
    private final List<SolumJoltPhysicsBackend.FractureRef> fractureBodies=new ArrayList<>();

    public SolumP3PhysicsLabFixtureGroup(AssetManager assets, Engine engine, Scene scene) {
        this(assets, engine, scene,
            DEFAULT_LAB_X, DEFAULT_LAB_GROUND_Y, DEFAULT_LAB_Z, Scenario.DROP);
    }

    /** Allows one canonical Physics Lab implementation to be mounted on any Coliseum stand. */
    public SolumP3PhysicsLabFixtureGroup(AssetManager assets, Engine engine, Scene scene,
            float labX, float labGroundY, float labZ) {
        this(assets, engine, scene, labX, labGroundY, labZ, Scenario.DROP);
    }

    public SolumP3PhysicsLabFixtureGroup(AssetManager assets, Engine engine, Scene scene,
            float labX, float labGroundY, float labZ, Scenario scenario) {
        if (assets == null || engine == null || scene == null) {
            throw new IllegalArgumentException("p3_physics_lab_dependencies_missing");
        }
        if (!Float.isFinite(labX) || !Float.isFinite(labGroundY)
                || !Float.isFinite(labZ)) {
            throw new IllegalArgumentException("p3_physics_lab_anchor_invalid");
        }
        this.assets = assets;
        this.engine = engine;
        this.scene = scene;
        this.labX = labX;
        this.labGroundY = labGroundY;
        this.labZ = labZ;
        this.labBoxStartY = labGroundY + 2.75f;
        if (scenario == null) throw new IllegalArgumentException("p3_scenario_missing");
        this.scenario = scenario;
        if(scenario==Scenario.WATER){
            profile=Profile.OAK;
            fluid=new SolumFluidPlane(labGroundY+2,1000,.5f,.05f);
        }
        if(scenario==Scenario.DEFORMATION)for(int i=0;i<3;i++)
            panelRecipes.add(SolumDeformablePanelSpec.example(i,labX+(i-1)*2.2f,labGroundY+2.1f,labZ));
        if(scenario==Scenario.FRACTURE)
            fractureRecipes.add(SolumFractureSlabSpec.example(0,labX,labGroundY+2.1f,labZ,42));
    }

    /** Prepare, validate and only then publish visible entities into the Scene. */
    public Readback spawn(long frameTimeNanos) {
        if (bridge != null) return readback();
        // The packaged SolumPhysicsLabV1 filamat contains both OpenGL and Vulkan payloads.
        // Keep a fail-closed preflight for any future backend that the package does not certify:
        // Filament can treat a backend/package mismatch as a native PostconditionPanic before
        // Java can recover it with catch(Throwable).
        Engine.Backend renderBackend = engine.getBackend();
        if (renderBackend != Engine.Backend.VULKAN
                && renderBackend != Engine.Backend.OPENGL) {
            status = "P3_RENDER_BACKEND_UNSUPPORTED";
            reason = "OWNER=P3Material;REASON=FILAMAT_BACKEND_UNSUPPORTED_"
                + renderBackend.name()
                + ";EXPECTED=VULKAN_OR_OPENGL;ACTUAL=" + renderBackend.name()
                + ";ACTION=NO_MATERIAL_BUILD_SOURCE_UNCHANGED";
            return readback();
        }
        backend = new SolumJoltPhysicsBackend();
        if (!backend.isReady()) {
            status = "P3_BACKEND_UNAVAILABLE";
            reason = "OWNER=Jolt;REASON=" + backend.status()
                + ";ACTION=PHYSICS_LAB_DISABLED_SOURCE_UNCHANGED";
            return readback();
        }
        try {
            if(fluid!=null)backend.setFluidPlane(fluid);
            prepareRenderableResources();
            transformSink = new SolumFilamentPhysicsTransformSink(engine);
            bridge = new SolumPhysicsSceneBridge(backend, transformSink, this);
            SolumMatterProfile matter = matterProfile(profile);
            double volume = SolumMatterNative.boxVolume(BOX_HALF, BOX_HALF, BOX_HALF);
            SolumBodyMatterBinding dynamicMatter = SolumBodyMatterBinding.solid(
                matter, volume, true);
            if(scenario==Scenario.DEFORMATION||scenario==Scenario.FRACTURE)dynamicMatter=SolumBodyMatterBinding.explicit(matter,4);
            requestedMassKg = dynamicMatter.massKg;
            SolumPhysicsSceneBridge.FixtureBinding groundBinding = bridge.createFixture(
                fixture(GROUND_ID, SolumPhysicsSceneBridge.BodyKind.STATIC,
                    rigidAt(labX, labGroundY, labZ),
                    groundHalf(), GROUND_HALF_Y, groundHalf(), matter, null));
            dynamicBinding = bridge.createFixture(
                fixture(BOX_ID, SolumPhysicsSceneBridge.BodyKind.DYNAMIC,
                    boxInitial(),
                    boxHalf(), boxHalf(), boxHalf(), matter, dynamicMatter,
                    fluid==null?null:new SolumBuoyantBox(0,false,1000)));
            transformSink.registerOwnedFixture(groundBinding, groundParent);
            transformSink.registerOwnedFixture(dynamicBinding, boxParent);
            List<SolumPhysicsSceneBridge.BodyRef> projectiles=new ArrayList<>();projectiles.add(dynamicBinding.body);
            for (ExtraFixture extra : extras) {
                SolumMatterProfile extraProfile=extra.matter==null?matter:extra.matter;
                SolumBodyMatterBinding extraMatter = extra.kind ==
                    SolumPhysicsSceneBridge.BodyKind.DYNAMIC
                    ? (extra.buoyancy==null?SolumBodyMatterBinding.solid(extraProfile,
                        SolumMatterNative.boxVolume(extra.halfX, extra.halfY, extra.halfZ), true)
                        :SolumBodyMatterBinding.explicit(extraProfile,extra.buoyancy.properties(
                            new SolumPhysicsSceneBridge.BoxCollider(extra.halfX,extra.halfY,extra.halfZ),extraProfile.densityKgM3)[0])):null;
                if(scenario==Scenario.DEFORMATION&&extra.kind==SolumPhysicsSceneBridge.BodyKind.DYNAMIC)
                    extraMatter=SolumBodyMatterBinding.explicit(extraProfile,4);
                SolumPhysicsSceneBridge.FixtureBinding binding = bridge.createFixture(
                    fixture(extra.id, extra.kind, extra.initial,
                        extra.halfX, extra.halfY, extra.halfZ, extraProfile, extraMatter,extra.buoyancy));
                transformSink.registerOwnedFixture(binding, extra.parent);
                if(extra.kind==SolumPhysicsSceneBridge.BodyKind.DYNAMIC)projectiles.add(binding.body);
            }
            if(scenario==Scenario.DEFORMATION||scenario==Scenario.FRACTURE){
                // Standard lit mobile Vulkan/OpenGL package is ~715KiB; bounded cold load.
                ByteBuffer p=readAsset("env/p63/solum_deformation_panel_v1.filamat",1024*1024);
                panelMaterial=new Material.Builder().payload(p,p.remaining()).build(engine);
                for(int i=0;i<panelRecipes.size();i++){
                    SolumDeformablePanelSpec spec=panelRecipes.get(i);
                    SolumPhysicsSceneBridge.BodyRef body=backend.createPanel(spec);panelBodies.add(body);
                    panelViews.add(new SolumFilamentDeformablePanel(engine,scene,backend,body,spec,panelMaterial,i));
                    SolumPhysicsSceneBridge.RigidTransform launch=rigidAt(spec.x,spec.y,spec.z+.20f);
                    backend.scheduleLaunch(projectiles.get(i),launch,0,0,-.5f,30);
                    backend.scheduleLaunch(projectiles.get(i),launch,0,0,-36,270);
                }
                // Same backend/world/fixed-step bridge as rigid bodies. Native
                // C++ owns contact-triggered splitting, fragment mass and motion.
                for(SolumFractureSlabSpec spec:fractureRecipes){
                    SolumJoltPhysicsBackend.FractureRef body=backend.createFractureSlab(spec);fractureBodies.add(body);
                    panelViews.add(SolumFilamentDeformablePanel.fracture(engine,scene,backend,body,spec,panelMaterial,new float[]{.40f,.61f,.68f}));
                    backend.scheduleLaunch(dynamicBinding.body,rigidAt(spec.x,spec.y,spec.z+1.4f),0,0,-36,30);
                }
            }
            double[] actual = backend.readActualBodyProperties(dynamicBinding.body);
            actualMassKg = actual[0];
            actualFriction = actual[1];
            actualRestitution = actual[2];
            publishSceneEntities();
            renderLayerCommitted = true;
            applyDebugVisibility();
            running = false;
            bridge.pause();
            status = "P3_LAB_" + scenario.name() + "_SPAWNED_PAUSED";
            reason = "OWNER=P3;REASON=ATOMIC_CREATE_VALIDATED;INPUT=scenario_"
                + scenario.name() + ";ACTION=VISIBLE_FIXTURES_COMMITTED";
        } catch (Throwable error) {
            status = "P3_LAB_SPAWN_FAILED";
            reason = "OWNER=P3;REASON=" + error.getClass().getSimpleName() + "_"
                + safe(error.getMessage()) + ";ACTION=RELEASE_PARTIAL_SOURCE_UNCHANGED";
            releaseInternal(false);
        }
        return readback();
    }

    public Readback toggleRun(long frameTimeNanos) {
        if (bridge == null) return unavailable("RUN_REQUIRES_SPAWN");
        if (running) {
            bridge.pause();
            running = false;
            status = "P3_LAB_PAUSED";
            reason = "OWNER=P3;REASON=USER_PAUSE;ACTION=ACCUMULATOR_RESET";
        } else {
            bridge.resume(Math.max(0L, frameTimeNanos));
            running = true;
            status = "P3_LAB_RUNNING";
            reason = "OWNER=P3;REASON=USER_RUN;ACTION=FIXED_60HZ_JOLT";
        }
        return readback();
    }

    /** Reset is a safe paused destroy/recreate boundary, never a live body mutation. */
    public Readback reset(long frameTimeNanos) {
        boolean resumeAfter = running;
        Profile selected = profile;
        boolean debug = debugVisible;
        releaseInternal(false);
        profile = selected;
        debugVisible = debug;
        Readback result = spawn(frameTimeNanos);
        if (result.spawned && resumeAfter) result = toggleRun(frameTimeNanos);
        status = result.spawned ? "P3_LAB_RESET" : status;
        return readback();
    }

    /** Matter edits require paused recreate; a running lab rejects rather than mutating mass. */
    public Readback cycleProfile(long frameTimeNanos) {
        if (running) return unavailable("MATTER_EDIT_REQUIRES_PAUSED_BOUNDARY");
        profile = profile.next();
        if (bridge == null) {
            status = "P3_PROFILE_SELECTED_NOT_SPAWNED";
            reason = "OWNER=Matter;REASON=PROFILE_SELECTED;ACTION=APPLY_ON_NEXT_SPAWN";
            return readback();
        }
        return reset(frameTimeNanos);
    }

    public Readback toggleDebug() {
        debugVisible = !debugVisible;
        applyDebugVisibility();
        status = debugVisible ? "P3_DEBUG_COLLIDERS_CONTACTS_ON" : "P3_DEBUG_OFF";
        reason = "OWNER=P3;REASON=USER_DEBUG_TOGGLE;ACTION=RENDER_ONLY_NO_SOLVER_MUTATION";
        return readback();
    }

    /** Apply the retained UI/debug state to the current renderable generation. */
    private void applyDebugVisibility() {
        setVisible(groundDebug, debugVisible);
        setVisible(boxDebug, debugVisible);
        setVisible(contactVisual, debugVisible && lastContactPoint != null);
    }

    /** Called only within an already accepted shared render frame. */
    public void advanceInsideAcceptedFrame(long frameTimeNanos) {
        if (bridge == null) return;
        bridge.advance(Math.max(0L, frameTimeNanos));
        for(SolumFilamentDeformablePanel view:panelViews)view.update();
        if (lastContactPoint != null && contactVisual != 0) {
            TransformManager transforms = engine.getTransformManager();
            int instance = transforms.getInstance(contactVisual);
            if (instance != 0) transforms.setTransform(instance,
                scaleTranslate(0.09f, 0.09f, 0.09f,
                    lastContactPoint[0], lastContactPoint[1], lastContactPoint[2]));
            setVisible(contactVisual, debugVisible);
        }
        SolumPhysicsSceneBridge.Readback current = bridge.readback();
        if (current.backendFailures != 0) {
            running = false;
            status = "P3_LAB_BACKEND_FAILURE";
            reason = current.reason;
        }
    }

    @Override public void onCommittedContacts(List<SolumPhysicsSceneBridge.Contact> committed,
            long worldGeneration, long snapshotRevision) {
        if (committed == null) return;
        contacts += committed.size();
        for (SolumPhysicsSceneBridge.Contact contact : committed) {
            if (contact.phase != SolumPhysicsSceneBridge.ContactPhase.END) {
                lastContactPoint = contact.point.clone();
            }
        }
    }

    public Readback readback() {
        SolumPhysicsSceneBridge.Readback bridgeReadback = bridge == null ? null : bridge.readback();
        float dynamicY = Float.NaN;
        if (boxParent != 0) {
            int instance = engine.getTransformManager().getInstance(boxParent);
            if (instance != 0) dynamicY = engine.getTransformManager()
                .getTransform(instance, new float[16])[13];
        }
        return new Readback(status, reason,
            backend != null && backend.isReady(), bridge != null, running, debugVisible, profile,
            scenario,
            requestedMassKg, actualMassKg, actualFriction, actualRestitution,
            bridgeReadback == null ? 0L : bridgeReadback.fixedTicks,
            transformSink == null ? 0L : transformSink.writes(), contacts, dynamicY,
            renderLayerCommitted ? 2 + extras.size()+panelBodies.size()+fractureBodies.size() : 0, renderLayerCommitted);
    }

    @Override public void close() { releaseInternal(true); }

    private Readback unavailable(String reasonCode) {
        status = "P3_ACTION_REJECTED";
        reason = "OWNER=P3;REASON=" + reasonCode + ";ACTION=LAST_VALID_STATE";
        return readback();
    }

    private void prepareRenderableResources() throws Exception {
        ByteBuffer payload = readAsset(MATERIAL_ASSET, 2 * 1024 * 1024);
        material = new Material.Builder().payload(payload, payload.remaining()).build(engine);
        groundMaterial = material.createInstance();
        boxMaterial = material.createInstance();
        debugMaterial = material.createInstance();
        contactMaterial = material.createInstance();
        setMaterial(groundMaterial, 0.19f, 0.22f, 0.25f, 0.90f, 0.0f, 0.0f);
        setMaterial(boxMaterial, 0.13f, 0.48f, 0.95f, 0.32f, 0.18f, 0.0f);
        setMaterial(debugMaterial, 0.12f, 1.0f, 0.32f, 0.45f, 0.0f, 1.6f);
        setMaterial(contactMaterial, 1.0f, 0.24f, 0.05f, 0.40f, 0.0f, 2.2f);
        createCubeGeometry();

        TransformManager transforms = engine.getTransformManager();
        groundParent = createTransformEntity(rigidAt(labX, labGroundY, labZ).matrix);
        boxParent = createTransformEntity(boxInitial().matrix);
        groundVisual = createRenderable(groundMaterial, cubeIndices,
            RenderableManager.PrimitiveType.TRIANGLES, true);
        boxVisual = createRenderable(boxMaterial, cubeIndices,
            RenderableManager.PrimitiveType.TRIANGLES, true);
        groundDebug = createRenderable(debugMaterial, lineIndices,
            RenderableManager.PrimitiveType.LINES, false);
        boxDebug = createRenderable(debugMaterial, lineIndices,
            RenderableManager.PrimitiveType.LINES, false);
        contactVisual = createRenderable(contactMaterial, cubeIndices,
            RenderableManager.PrimitiveType.TRIANGLES, false);
        setLocalTransform(groundVisual,
            scaleTranslate(groundHalf() * 2.0f, GROUND_HALF_Y * 2.0f,
                groundHalf() * 2.0f, 0, 0, 0));
        setLocalTransform(boxVisual,
            scaleTranslate(boxHalf() * 2.0f, boxHalf() * 2.0f, boxHalf() * 2.0f, 0, 0, 0));
        setLocalTransform(groundDebug,
            scaleTranslate(groundHalf() * 2.04f, GROUND_HALF_Y * 2.10f,
                groundHalf() * 2.04f, 0, 0, 0));
        setLocalTransform(boxDebug,
            scaleTranslate(boxHalf() * 2.08f, boxHalf() * 2.08f,
                boxHalf() * 2.08f, 0, 0, 0));
        setLocalTransform(contactVisual, scaleTranslate(0.09f, 0.09f, 0.09f, 0, 0, 0));
        setParent(groundVisual, groundParent);
        setParent(groundDebug, groundParent);
        setParent(boxVisual, boxParent);
        setParent(boxDebug, boxParent);
        // Renderables are intentionally built hidden so partially prepared resources can never
        // leak into Scene. The two actual fixtures must be promoted to the visible layer before
        // the atomic publish; previously only debug geometry was toggled, leaving a successful
        // Jolt spawn permanently invisible.
        setVisible(groundVisual, true);
        setVisible(boxVisual, true);
        setVisible(groundDebug, false);
        setVisible(boxDebug, false);
        setVisible(contactVisual, false);
        if(scenario==Scenario.DEFORMATION)for(int i=1;i<3;i++)
            addExtra(new ExtraFixture("p3.physics_lab.striker."+i,SolumPhysicsSceneBridge.BodyKind.DYNAMIC,
                rigidAt(labX+(i-1)*2.2f,labGroundY+.4f,labZ+2),.18f,.18f,.18f));
        if(scenario==Scenario.DEFORMATION)for(int i=0;i<panelRecipes.size();i++){
            SolumDeformablePanelSpec p=panelRecipes.get(i);float h=p.width*.5f;
            for(int side=0;side<2;side++){
                float sign=side==0?-1:1;
                addExtra(new ExtraFixture("p3.physics_lab.frame."+i+".vertical."+side,SolumPhysicsSceneBridge.BodyKind.STATIC,
                    rigidAt(p.x+sign*(h+.03f),p.y,p.z-.04f),.025f,h+.055f,.035f));
                addExtra(new ExtraFixture("p3.physics_lab.frame."+i+".horizontal."+side,SolumPhysicsSceneBridge.BodyKind.STATIC,
                    rigidAt(p.x,p.y+sign*(h+.03f),p.z-.04f),h+.055f,.025f,.035f));
                float bottom=labGroundY+GROUND_HALF_Y,top=p.y-h-.03f;
                if(top>bottom)addExtra(new ExtraFixture("p3.physics_lab.frame."+i+".leg."+side,SolumPhysicsSceneBridge.BodyKind.STATIC,
                    rigidAt(p.x+sign*(h+.03f),(top+bottom)*.5f,p.z-.04f),.025f,(top-bottom)*.5f,.035f));
            }
        }
        if(scenario==Scenario.WATER){
            setMaterial(boxMaterial,.55f,.27f,.10f,.65f,0,0);
            for(int i=0;i<3;i++){
                ExtraFixture extra=new ExtraFixture("p3.physics_lab.water."+i,
                    SolumPhysicsSceneBridge.BodyKind.DYNAMIC,
                    rigidRotZ(labX-.6f+i*1.2f,(float)fluid.surfaceY+.25f,labZ,15),BOX_HALF,BOX_HALF,BOX_HALF);
                extra.matter=Profile.STEEL.matter;
                extra.buoyancy=new SolumBuoyantBox(i==0?0:.005f,i==2,1000);
                addExtra(extra);
                extra.ownMaterial=material.createInstance();
                setMaterial(extra.ownMaterial,i==0?.35f:.65f,i==1?.7f:.35f,i==2?.75f:.4f,.25f,.6f,0);
                engine.getRenderableManager().setMaterialInstanceAt(
                    engine.getRenderableManager().getInstance(extra.visual),0,extra.ownMaterial);
            }
            ByteBuffer water=readAsset("env/p63/solum_physics_water_v1.filamat",512*1024);
            waterMaterial=new Material.Builder().payload(water,water.remaining()).build(engine);
            waterInstance=waterMaterial.createInstance();
            waterVisual=createRenderable(waterInstance,cubeIndices,RenderableManager.PrimitiveType.TRIANGLES,false);
            setLocalTransform(waterVisual,scaleTranslate(5,.012f,5,labX,(float)fluid.surfaceY,labZ));
            setVisible(waterVisual,true);
        }
        if (scenario == Scenario.SLOPE) {
            // Current box/depth/contact are always Jolt-current; the sloped static box uses
            // the exact same rigid transform for physics and visible geometry.
            addExtra(new ExtraFixture("p3.physics_lab.slope", SolumPhysicsSceneBridge.BodyKind.STATIC,
                rigidRotZ(labX, labGroundY + 1.55f, labZ, -40.0f),
                1.9f, .16f, .9f));
        } else if (scenario == Scenario.DOMINO) {
            for (int i = 0; i < 5; i++) {
                float x = labX - 1.15f + i * .55f;
                addExtra(new ExtraFixture("p3.physics_lab.domino." + i,
                    SolumPhysicsSceneBridge.BodyKind.DYNAMIC,
                    rigidAt(x, labGroundY + GROUND_HALF_Y + .85f, labZ),
                    .13f, .85f, .35f));
            }
        }
    }

    private SolumPhysicsSceneBridge.RigidTransform boxInitial() {
        if(scenario==Scenario.DEFORMATION)return rigidAt(labX-2.2f,labGroundY+.4f,labZ+2);
        if(scenario==Scenario.WATER)return rigidRotZ(labX-1.8f,(float)fluid.surfaceY+.25f,labZ,20);
        if (scenario == Scenario.DOMINO) {
            return rigidAt(labX-1.5f, labGroundY+2.45f, labZ);
        }
        if (scenario == Scenario.SLOPE) {
            return rigidAt(labX-1.15f, labGroundY+3.6f, labZ);
        }
        return rigidAt(labX, labBoxStartY, labZ);
    }

    private void addExtra(ExtraFixture extra) {
        extras.add(extra); // owns partial render resources too if a later prepare step throws.
        extra.parent = createTransformEntity(extra.initial.matrix);
        extra.visual = createRenderable(extra.kind == SolumPhysicsSceneBridge.BodyKind.STATIC
                ? groundMaterial : boxMaterial, cubeIndices,
            RenderableManager.PrimitiveType.TRIANGLES, true);
        setLocalTransform(extra.visual,
            scaleTranslate(extra.halfX*2, extra.halfY*2, extra.halfZ*2, 0, 0, 0));
        setParent(extra.visual, extra.parent);
        setVisible(extra.visual, true);
    }

    private void publishSceneEntities() {
        scene.addEntity(groundVisual);
        scene.addEntity(boxVisual);
        scene.addEntity(groundDebug);
        scene.addEntity(boxDebug);
        scene.addEntity(contactVisual);
        for (ExtraFixture extra : extras) scene.addEntity(extra.visual);
        if(waterVisual!=0)scene.addEntity(waterVisual);
    }

    private void createCubeGeometry() {
        final float[] positions = {
            -.5f,-.5f,.5f, .5f,-.5f,.5f, .5f,.5f,.5f, -.5f,.5f,.5f,
            .5f,-.5f,-.5f, -.5f,-.5f,-.5f, -.5f,.5f,-.5f, .5f,.5f,-.5f,
            .5f,-.5f,.5f, .5f,-.5f,-.5f, .5f,.5f,-.5f, .5f,.5f,.5f,
            -.5f,-.5f,-.5f, -.5f,-.5f,.5f, -.5f,.5f,.5f, -.5f,.5f,-.5f,
            -.5f,.5f,.5f, .5f,.5f,.5f, .5f,.5f,-.5f, -.5f,.5f,-.5f,
            -.5f,-.5f,-.5f, .5f,-.5f,-.5f, .5f,-.5f,.5f, -.5f,-.5f,.5f
        };
        final float[] faceNormals = {0,0,1, 0,0,-1, 1,0,0, -1,0,0, 0,1,0, 0,-1,0};
        final short[] triangles = new short[36];
        final short[] lines = new short[48];
        int triangleAt = 0;
        int lineAt = 0;
        for (short face = 0; face < 6; face++) {
            short base = (short)(face * 4);
            short[] faceTriangles = {base, (short)(base + 1), (short)(base + 2),
                (short)(base + 2), (short)(base + 3), base};
            for (short value : faceTriangles) triangles[triangleAt++] = value;
            short[] faceLines = {base, (short)(base + 1), (short)(base + 1),
                (short)(base + 2), (short)(base + 2), (short)(base + 3),
                (short)(base + 3), base};
            for (short value : faceLines) lines[lineAt++] = value;
        }
        FloatBuffer positionBuffer = directFloat(positions.length);
        positionBuffer.put(positions).flip();
        FloatBuffer orientationPositions = directFloat(positions.length);
        orientationPositions.put(positions).flip();
        FloatBuffer normals = directFloat(positions.length);
        FloatBuffer uvs = directFloat(24 * 2);
        for (int face = 0; face < 6; face++) {
            for (int vertex = 0; vertex < 4; vertex++) {
                normals.put(faceNormals, face * 3, 3);
                uvs.put((vertex == 1 || vertex == 2) ? 1.0f : 0.0f);
                uvs.put(vertex >= 2 ? 1.0f : 0.0f);
            }
        }
        normals.flip();
        uvs.flip();
        ShortBuffer orientationIndices = directShort(triangles.length);
        orientationIndices.put(triangles).flip();
        FloatBuffer tangents = directFloat(24 * 4);
        SurfaceOrientation orientation = new SurfaceOrientation.Builder()
            .vertexCount(24).positions(orientationPositions).normals(normals).uvs(uvs)
            .triangleCount(12).triangles_uint16(orientationIndices).build();
        try {
            orientation.getQuatsAsFloat(tangents);
            tangents.position(0);
        } finally {
            orientation.destroy();
        }
        cubeVertices = new VertexBuffer.Builder().vertexCount(24).bufferCount(2)
            .attribute(VertexBuffer.VertexAttribute.POSITION, 0,
                VertexBuffer.AttributeType.FLOAT3, 0, 12)
            .attribute(VertexBuffer.VertexAttribute.TANGENTS, 1,
                VertexBuffer.AttributeType.FLOAT4, 0, 16).build(engine);
        cubeVertices.setBufferAt(engine, 0, positionBuffer);
        cubeVertices.setBufferAt(engine, 1, tangents);
        ShortBuffer triangleBuffer = directShort(triangles.length);
        triangleBuffer.put(triangles).flip();
        cubeIndices = new IndexBuffer.Builder().indexCount(triangles.length)
            .bufferType(IndexBuffer.Builder.IndexType.USHORT).build(engine);
        cubeIndices.setBuffer(engine, triangleBuffer);
        ShortBuffer lineBuffer = directShort(lines.length);
        lineBuffer.put(lines).flip();
        lineIndices = new IndexBuffer.Builder().indexCount(lines.length)
            .bufferType(IndexBuffer.Builder.IndexType.USHORT).build(engine);
        lineIndices.setBuffer(engine, lineBuffer);
    }

    private int createRenderable(MaterialInstance instance, IndexBuffer indices,
            RenderableManager.PrimitiveType primitive, boolean shadows) {
        int entity = EntityManager.get().create();
        engine.getTransformManager().create(entity);
        new RenderableManager.Builder(1)
            .geometry(0, primitive, cubeVertices, indices, 0, indices.getIndexCount())
            .material(0, instance).boundingBox(new Box(0, 0, 0, .5f, .5f, .5f))
            .layerMask(0x00, 0x00).culling(true)
            .castShadows(shadows).receiveShadows(shadows).fog(true)
            .build(engine, entity);
        return entity;
    }

    private int createTransformEntity(float[] transform) {
        int entity = EntityManager.get().create();
        TransformManager manager = engine.getTransformManager();
        manager.create(entity);
        manager.setTransform(manager.getInstance(entity), transform);
        return entity;
    }

    private void setParent(int child, int parent) {
        TransformManager manager = engine.getTransformManager();
        manager.setParent(manager.getInstance(child), manager.getInstance(parent));
    }

    private void setLocalTransform(int entity, float[] transform) {
        TransformManager manager = engine.getTransformManager();
        manager.setTransform(manager.getInstance(entity), transform);
    }

    private void setVisible(int entity, boolean visible) {
        if (entity == 0) return;
        int instance = engine.getRenderableManager().getInstance(entity);
        if (instance != 0) engine.getRenderableManager().setLayerMask(
            instance, 0xff, visible ? 0x01 : 0x00);
    }

    private void releaseInternal(boolean finalRelease) {
        authoredBodies.clear();
        running = false;
        for(SolumFilamentDeformablePanel view:panelViews)try{view.close();}catch(Throwable ignored){}
        panelViews.clear();
        for(SolumJoltPhysicsBackend.FractureRef body:fractureBodies)if(backend!=null)try{backend.destroyFractureSlab(body);}catch(Throwable ignored){}
        fractureBodies.clear();
        for(SolumPhysicsSceneBridge.BodyRef body:panelBodies)if(backend!=null)try{backend.destroyBody(body);}catch(Throwable ignored){}
        panelBodies.clear();
        if(panelMaterial!=null)try{engine.destroyMaterial(panelMaterial);}catch(Throwable ignored){}
        panelMaterial=null;
        if (bridge != null) {
            try { bridge.pause(); } catch (Throwable ignored) { }
            for (ExtraFixture extra : extras) {
                try { bridge.removeFixture(extra.id); } catch (Throwable ignored) { }
            }
            try { bridge.removeFixture(BOX_ID); } catch (Throwable ignored) { }
            try { bridge.removeFixture(GROUND_ID); } catch (Throwable ignored) { }
            bridge = null;
        }
        dynamicBinding = null;
        for (ExtraFixture extra : extras) {
            removeEntity(extra.visual);
            destroyTransformEntity(extra.parent);
            destroyMaterialInstance(extra.ownMaterial);
        }
        extras.clear();
        removeEntity(waterVisual);waterVisual=0;
        destroyMaterialInstance(waterInstance);waterInstance=null;
        if(waterMaterial!=null)try{engine.destroyMaterial(waterMaterial);}catch(Throwable ignored){}
        waterMaterial=null;
        removeEntity(contactVisual);
        removeEntity(boxDebug);
        removeEntity(groundDebug);
        removeEntity(boxVisual);
        removeEntity(groundVisual);
        contactVisual = boxDebug = groundDebug = boxVisual = groundVisual = 0;
        renderLayerCommitted = false;
        destroyTransformEntity(boxParent);
        destroyTransformEntity(groundParent);
        boxParent = groundParent = 0;
        if (cubeIndices != null) try { engine.destroyIndexBuffer(cubeIndices); } catch (Throwable ignored) { }
        if (lineIndices != null) try { engine.destroyIndexBuffer(lineIndices); } catch (Throwable ignored) { }
        if (cubeVertices != null) try { engine.destroyVertexBuffer(cubeVertices); } catch (Throwable ignored) { }
        cubeIndices = lineIndices = null;
        cubeVertices = null;
        destroyMaterialInstance(contactMaterial);
        destroyMaterialInstance(debugMaterial);
        destroyMaterialInstance(boxMaterial);
        destroyMaterialInstance(groundMaterial);
        contactMaterial = debugMaterial = boxMaterial = groundMaterial = null;
        if (material != null) try { engine.destroyMaterial(material); } catch (Throwable ignored) { }
        material = null;
        if (backend != null) try { backend.close(); } catch (Throwable ignored) { }
        backend = null;
        transformSink = null;
        contacts = 0;
        lastContactPoint = null;
        requestedMassKg = actualMassKg = actualFriction = actualRestitution = Double.NaN;
        if (finalRelease) {
            status = "P3_LAB_REMOVED";
            reason = "OWNER=P3;REASON=EXPLICIT_REMOVE;ACTION=OWNED_FIXTURES_RELEASED";
        }
    }

    private void removeEntity(int entity) {
        if (entity == 0) return;
        try { scene.removeEntity(entity); } catch (Throwable ignored) { }
        try { engine.getRenderableManager().destroy(entity); } catch (Throwable ignored) { }
        try { engine.getTransformManager().destroy(entity); } catch (Throwable ignored) { }
        try { EntityManager.get().destroy(entity); } catch (Throwable ignored) { }
    }

    private void destroyTransformEntity(int entity) {
        if (entity == 0) return;
        try { engine.getTransformManager().destroy(entity); } catch (Throwable ignored) { }
        try { EntityManager.get().destroy(entity); } catch (Throwable ignored) { }
    }

    private void destroyMaterialInstance(MaterialInstance instance) {
        if (instance != null) try { engine.destroyMaterialInstance(instance); } catch (Throwable ignored) { }
    }

    private static SolumMatterProfile matterProfile(Profile profile) {
        return profile.matter;
    }
    private float groundHalf(){return scenario==Scenario.DEFORMATION?3.8f:GROUND_HALF_XZ;}
    private float boxHalf(){return scenario==Scenario.DEFORMATION||scenario==Scenario.FRACTURE?.18f:BOX_HALF;}
    public double[] panelStatistics(int index){
        if(index<0||index>=panelBodies.size()||backend==null)throw new IllegalArgumentException("PANEL_INDEX_UNAVAILABLE");
        return backend.readPanelStatistics(panelBodies.get(index));
    }
    public long panelUploads(){long n=0;for(SolumFilamentDeformablePanel v:panelViews)n+=v.uploads;return n;}
    public long panelUnavailableSlots(){long n=0;for(SolumFilamentDeformablePanel v:panelViews)n+=v.unavailableSlots;return n;}
    public double[] fractureStatistics(){
        if(backend==null||fractureBodies.size()!=1)throw new IllegalStateException("FRACTURE_UNAVAILABLE");
        return backend.readFractureStatistics(fractureBodies.get(0));
    }
    /** Lab render isolation. All bodies keep simulating with unchanged inputs. -1 restores all. */
    public void isolatePanel(int index){
        if(index< -1||index>=panelViews.size())throw new IllegalArgumentException("PANEL_INSPECTION_INDEX");
        for(int i=0;i<panelViews.size();i++)panelViews.get(i).setVisible(index<0||index==i);
        setVisible(boxVisual,index<0||index==0);
        for(ExtraFixture extra:extras){
            boolean visible=index<0||extra.id.startsWith("p3.physics_lab.frame."+index+".")
                ||extra.id.equals("p3.physics_lab.striker."+index);
            setVisible(extra.visual,visible);
        }
    }

    private SolumPhysicsSceneBridge.FixtureSpec fixture(String id,
            SolumPhysicsSceneBridge.BodyKind kind, SolumPhysicsSceneBridge.RigidTransform initial,
            float halfX, float halfY, float halfZ, SolumMatterProfile profile,
            SolumBodyMatterBinding binding) {
        return fixture(id,kind,initial,halfX,halfY,halfZ,profile,binding,null);
    }
    private SolumPhysicsSceneBridge.FixtureSpec fixture(String id,
            SolumPhysicsSceneBridge.BodyKind kind,SolumPhysicsSceneBridge.RigidTransform initial,
            float halfX,float halfY,float halfZ,SolumMatterProfile profile,
            SolumBodyMatterBinding binding,SolumBuoyantBox buoyancy){
        SolumPhysicsSceneBridge.FixtureSpec spec = new SolumPhysicsSceneBridge.FixtureSpec(id, id + ".transform", kind, initial,
            new SolumPhysicsSceneBridge.BoxCollider(halfX, halfY, halfZ), profile, binding,buoyancy);
        if (restoreBodies != null) {
            SolumPhysicsSceneBridge.FixtureSpec saved = restoreBodies.get(id);
            try {
                if (saved == null || !Arrays.equals(SolumPhysicsFixtureCodec.encode(spec),
                        SolumPhysicsFixtureCodec.encode(saved)))
                    throw new IllegalArgumentException("PHYSICS_LAB_RECIPE_BODY_MISMATCH_" + id);
            } catch (java.io.IOException error) { throw new IllegalArgumentException("PHYSICS_LAB_BODY_DECODE", error); }
            spec = saved;
        }
        authoredBodies.put(id, spec);
        return spec;
    }

    public SolumPhysicsLabAuthoring captureAuthoring() {
        if (running) throw new IllegalStateException("PHYSICS_SAVE_REQUIRES_PAUSE");
        return new SolumPhysicsLabAuthoring(scenario.name(), profile.matter.id, labX, labGroundY,
            labZ, bridge != null, debugVisible, new ArrayList<>(authoredBodies.values()),fluid,panelRecipes,fractureRecipes);
    }

    /** Stage a fully validated, paused candidate without destroying the resident group. */
    public static SolumP3PhysicsLabFixtureGroup prepareAuthoring(AssetManager assets, Engine engine,
            Scene scene, SolumPhysicsLabAuthoring record, long now) {
        Profile selected = null;
        for (Profile p : Profile.values()) if (p.matter.id.equals(record.profileId)) selected = p;
        if (selected == null) throw new IllegalArgumentException("PHYSICS_LAB_PROFILE_UNSUPPORTED");
        SolumP3PhysicsLabFixtureGroup candidate = new SolumP3PhysicsLabFixtureGroup(assets, engine, scene,
            record.x, record.groundY, record.z, Scenario.valueOf(record.scenario));
        candidate.profile = selected; candidate.debugVisible = record.debug;
        candidate.fluid=record.fluid;
        candidate.panelRecipes.clear();candidate.panelRecipes.addAll(record.panels);
        candidate.fractureRecipes.clear();candidate.fractureRecipes.addAll(record.fractures);
        if (!record.spawned) return candidate;
        candidate.restoreBodies = new LinkedHashMap<>();
        for (SolumPhysicsSceneBridge.FixtureSpec body : record.bodies) candidate.restoreBodies.put(body.stableId, body);
        try {
            Readback result = candidate.spawn(now);
            if (!result.spawned || candidate.authoredBodies.size() != record.bodies.size())
                throw new IllegalStateException("PHYSICS_LAB_RESTORE_FAILED_" + result.reason);
            candidate.restoreBodies = null;
            return candidate;
        } catch (Throwable error) { candidate.close(); throw error; }
    }

    private static SolumPhysicsSceneBridge.RigidTransform rigidAt(float x, float y, float z) {
        return new SolumPhysicsSceneBridge.RigidTransform(new float[] {
            1,0,0,0, 0,1,0,0, 0,0,1,0, x,y,z,1
        });
    }

    private static SolumPhysicsSceneBridge.RigidTransform rigidRotZ(
            float x, float y, float z, float degrees) {
        float angle = (float)Math.toRadians(degrees);
        float c = (float)Math.cos(angle), s = (float)Math.sin(angle);
        return new SolumPhysicsSceneBridge.RigidTransform(new float[] {
            c,s,0,0, -s,c,0,0, 0,0,1,0, x,y,z,1
        });
    }

    private static float[] scaleTranslate(float sx, float sy, float sz,
            float x, float y, float z) {
        return new float[] {sx,0,0,0, 0,sy,0,0, 0,0,sz,0, x,y,z,1};
    }

    private static void setMaterial(MaterialInstance instance, float red, float green,
            float blue, float roughness, float metallic, float emission) {
        instance.setParameter("labBaseColor", red, green, blue, 1.0f);
        instance.setParameter("labRoughness", roughness);
        instance.setParameter("labMetallic", metallic);
        instance.setParameter("labEmission", emission);
    }

    private static FloatBuffer directFloat(int count) {
        return ByteBuffer.allocateDirect(count * 4).order(ByteOrder.nativeOrder()).asFloatBuffer();
    }

    private static ShortBuffer directShort(int count) {
        return ByteBuffer.allocateDirect(count * 2).order(ByteOrder.nativeOrder()).asShortBuffer();
    }

    private ByteBuffer readAsset(String path, int maximumBytes) throws Exception {
        try (InputStream input = assets.open(path, AssetManager.ACCESS_STREAMING);
                ByteArrayOutputStream output = new ByteArrayOutputStream()) {
            byte[] buffer = new byte[16 * 1024];
            int total = 0;
            int read;
            while ((read = input.read(buffer)) != -1) {
                total += read;
                if (total > maximumBytes) throw new IllegalArgumentException("p3_asset_too_large");
                output.write(buffer, 0, read);
            }
            byte[] bytes = output.toByteArray();
            ByteBuffer direct = ByteBuffer.allocateDirect(bytes.length).order(ByteOrder.nativeOrder());
            direct.put(bytes).flip();
            return direct;
        }
    }

    private static String safe(String value) {
        if (value == null || value.isEmpty()) return "NO_MESSAGE";
        return value.replaceAll("[^A-Za-z0-9_.-]", "_");
    }
}
