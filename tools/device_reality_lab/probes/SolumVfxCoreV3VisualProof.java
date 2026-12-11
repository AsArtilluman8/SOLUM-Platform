package com.solum.engine.vfx;

import android.content.res.AssetManager;
import android.graphics.Bitmap;
import android.os.Handler;
import android.os.HandlerThread;

import com.google.android.filament.Camera;
import com.google.android.filament.ColorGrading;
import com.google.android.filament.SolumSourceViewColorGrading;
import com.google.android.filament.Engine;
import com.google.android.filament.IndirectLight;
import com.google.android.filament.EntityManager;
import com.google.android.filament.Filament;
import com.google.android.filament.Renderer;
import com.google.android.filament.Scene;
import com.google.android.filament.SwapChain;
import com.google.android.filament.SwapChainFlags;
import com.google.android.filament.Texture;
import com.google.android.filament.View;
import com.google.android.filament.Viewport;
import com.google.android.filament.Material;
import com.google.android.filament.MaterialInstance;
import com.google.android.filament.VertexBuffer;
import com.google.android.filament.IndexBuffer;
import com.google.android.filament.RenderableManager;
import com.google.android.filament.TransformManager;
import com.google.android.filament.LightManager;
import com.google.android.filament.Box;
import com.solum.engine.runtime.authoring.SolumCurveAssetV1;
import com.solum.engine.render.SolumFilamentFrameViewer;
import com.solum.engine.runtime.SolumSceneRuntimeCore;
import com.solum.engine.environment.p63.SolumEnvironmentController;
import com.solum.engine.environment.p63.SolumEnvironmentPackageLoader;
import com.solum.engine.environment.p63.SolumProjectScenePolicy;
import java.nio.ByteOrder;
import java.nio.FloatBuffer;
import java.nio.ShortBuffer;

import java.io.File;
import java.io.FileOutputStream;
import java.nio.ByteBuffer;
import java.nio.file.Files;
import java.nio.charset.StandardCharsets;
import org.json.JSONArray;
import org.json.JSONObject;
import java.util.Arrays;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.TimeUnit;

/** Bounded real-Filament visual capture for the V3 smoke and UDS lightning capabilities. */
public final class SolumVfxCoreV3VisualProof {
    // Diagnostic presentation only. It replaces the empty-scene owner; never
    // creates a second render output or changes the imported VFX state.
    private static SolumFilamentFrameViewer meadowViewer;
    private static SolumSceneRuntimeCore meadowCore;
    private static long meadowCaptureFrames;

    private static void openMeadow(Engine engine, AssetManager assets) throws Exception {
        String requested=System.getenv("SOLUM_VFX_MEADOW_TIME");
        require(RECORDED_REVIEW && ("DAY".equals(requested) || "NIGHT".equals(requested)),
            "MEADOW_CAPTURE_SCOPE_INVALID");
        com.google.android.filament.utils.Utils.init();
        com.google.android.filament.gltfio.Gltfio.init();
        meadowViewer=new SolumFilamentFrameViewer(engine,WIDTH,HEIGHT);
        // Match ordinary APK initialization: bit0=stage, bit1=UDS sky/FX.
        // The headless viewer defaults to bit0 only. A successfully produced
        // CloudFrame does not make the excluded analytic sky drawable.
        meadowViewer.getView().setVisibleLayers(0xff,0x03);
        SolumEnvironmentController controller=new SolumEnvironmentController(
            SolumEnvironmentPackageLoader.load(assets));
        // This is a newly created headless controller, not the running app's
        // saved controls. Apply the actual APK first-launch project profile,
        // not the generic control object's Low/06:00-18:00 constructor values.
        controller.getCelestialControls().applyPremiumProjectFirstRunDefaults();
        // Ordinary APK's subsequent canonical initialization admits dynamic
        // sky irradiance through fixtureRequested. Keep that existing output
        // owner explicitly, without importing the fixture's time/weather.
        controller.getCelestialControls().p63IblEnabled=true;
        // User-authorized clear-sky delivery; atmosphere/Sun/Moon/Aurora remain.
        controller.getCelestialControls().cloudsEnabled=false;
        controller.getCelestialControls().analyticClouds=false;
        SolumProjectScenePolicy.applyProjectEnvironment(controller);
        String clockOverride=System.getenv("SOLUM_VFX_MEADOW_CLOCK");
        float clock=clockOverride==null?("DAY".equals(requested)?1200.0f:0.0f)
            :Float.parseFloat(clockOverride);
        require(Float.isFinite(clock) && clock>=0 && clock<=2400,
            "MEADOW_UDS_CLOCK_OUT_OF_RANGE");
        controller.setTime(clock);
        controller.setTimePaused(true);
        boolean citySet="1".equals(System.getenv("SOLUM_VFX_REVIEW_CITY_SET"));
        meadowCore=new SolumSceneRuntimeCore(assets,meadowViewer,controller,null,null);
        String environmentStage=citySet?"env/p63/p63_gameplay_lab_stage.glb":SolumProjectScenePolicy.PROJECT_STAGE_ASSET;
        meadowCore.initializeSourceClean(SolumSceneRuntimeCore.readAsset(assets,
            environmentStage),null,null);
        if(citySet)meadowCore.releaseVegetation();
        System.out.println("CANONICAL_ENVIRONMENT_STAGE="+environmentStage+" CITY_SET="+citySet);
        int sourceSun=meadowViewer.getLight();
        boolean sunInSceneBefore=meadowViewer.getScene().hasEntity(sourceSun);
        require(engine.getLightManager().hasComponent(sourceSun),"MEADOW_SOURCE_SUN_COMPONENT_MISSING");
        require(sunInSceneBefore,"MEADOW_SOURCE_SUN_NOT_IN_SCENE");
        System.out.println("MEADOW_SOURCE_SUN_ADMISSION BEFORE="+sunInSceneBefore
            +" AFTER="+meadowViewer.getScene().hasEntity(sourceSun)
            +" OWNER=SolumSceneRuntimeCore SOURCE_INTENSITY_UNCHANGED=true");
        // Resource admission stays with the real viewer. Suppression remains
        // active even if popRenderables completes during later frames.
        meadowViewer.setProbeAssetGeometryVisible(false);
        for(int f=0;f<48;f++) {
            meadowCore.renderFrame(System.nanoTime(),0.0f,WIDTH,HEIGHT,null);
            engine.flushAndWait();
            if(f>=15 && meadowViewer.getProgress()>=.9999f)break;
        }
        require(meadowViewer.getProgress()>=.9999f,"MEADOW_RESOURCE_LOAD_INCOMPLETE");
        int landscape=citySet?0:meadowViewer.getAsset().getFirstEntityByName("SOLUM_Meadow_Landscape");
        require(citySet || (landscape!=0 && engine.getRenderableManager().hasComponent(landscape)),
            "MEADOW_LANDSCAPE_RENDERABLE_MISSING");
        if(!citySet)meadowViewer.getScene().addEntity(landscape);
        int admitted=0;
        for(int entity:meadowViewer.getAsset().getRenderableEntities()) {
            if(meadowViewer.getScene().hasEntity(entity)) {
                require(entity==landscape,"MEADOW_NON_LANDSCAPE_ADMITTED");
                admitted++;
            }
        }
        require(admitted==(citySet?0:1),"MEADOW_ONLY_RENDERABLE_COUNT:"+admitted);
        if(citySet) {
            // Explicit city GLTF owns the road/sidewalk. Keep the SAME core's
            // UDS/lighting, not meadow terrain through the authored pavement.
            System.out.println("CITY_SET_GROUND_OWNER=EXPLICIT_GLTF MEADOW_LANDSCAPE_SUPPRESSED=1");
        }
        // Keep world/background time fixed for source-removal controls. This
        // does not pause the independently replayed source particle clock.
        // Preserve the ordinary renderer's cloud reconstruction. Disabling
        // history made the low-resolution source traces visible as blocks.
        meadowCore.getEnvironmentAdapter().setCloudTemporalHistoryEnabled(true);
        // Use the existing dirty-key Cloud snapshot owner for the deliberately
        // frozen camera/weather fixture. Without it, SOURCE forces another
        // temporal resolve every capture and ping-pong quantization can differ
        // even after convergence. The owner still forces CURRENT on any dirty
        // input or unconverged history; no capture-side texture cache is added.
        meadowCore.getEnvironmentAdapter().setSensusWorldOptimizationEnabled(true);
        meadowCore.getEnvironmentAdapter().resetCloudFreshnessTelemetry("VFX_MEADOW_CAPTURE");
        meadowCore.updateEnvironment(0.0f);
        System.out.println("MEADOW_LIGHTING_CAUSAL OWNER=SolumFilamentEnvironmentAdapter"
            +" DIFFUSE_ACTUAL="+meadowCore.getController().getState().effective.diffuseIndirectActual
            +" FALLBACK_REASON="+meadowCore.getController().getState().effective.fallbackReason
            +" SUN_LUX="+meadowCore.getController().getState().lighting.sunLux
            +" AMBIENT_INTENSITY="+meadowCore.getController().getState().lighting.ambientIntensity
            +" CLOUD_REQUEST="+controller.getCelestialControls().cloudsEnabled);
        System.out.println("MEADOW_PRESENTATION TIME="+requested+" UDS_TIME="
            +controller.getState().timeOfDay+" STAGE_RENDERABLES="+admitted
            +" GRASS_INSTANCES="+(meadowCore.getVegetation()==null?0:meadowCore.getVegetation().getInstanceCount())
            +" FLOWER_INSTANCES="+(meadowCore.getVegetation()==null?0:meadowCore.getVegetation().getFlowerInstanceCount())
            +" CHARACTER_VEHICLE_DEER_PROPS=EXCLUDED OWNER=SolumSceneRuntimeCore"
            +" PARTICLE_STATE_MODIFIED=NO ENVIRONMENT_TIME=FROZEN_FOR_RESTORE");
    }

    private static void refreshMeadowCaptureView(Camera camera) throws Exception {
        if(meadowCore==null)return;
        // Same first-run exposure relationship as the ordinary APK writer.
        // Saved user preferences are not read or replaced by a headless capture.
        com.solum.engine.environment.p63.SolumCelestialControlState controls=
            meadowCore.getController().getCelestialControls();
        controls.sanitize();
        float exposure=controls.exposureCompensationEnabled
            ?(float)Math.pow(2.0,controls.exposureCompensation):1.0f;
        exposure=Math.max(.10f,Math.min(5.0f,exposure));
        camera.setExposure(exposure);
        // The last source-camera setup precedes this call. Sky/fog/cloud inputs
        // must use that same current view, not the warm-up camera.
        meadowCore.updateEnvironment(0.0f);
        meadowCore.getController().getState().effective.exposureActual=
            "APK_DEFAULT_EXPOSURE_CURRENT_"+exposure;
        System.out.println("MEADOW_VIEW_POLICY=CANONICAL_CORE_APK_FIRST_RUN"
            +" EXPOSURE="+exposure+" COLOR_OWNER=SolumSceneRuntimeCore"
            +" UDS_OWNER=SolumEnvironmentController SAVED_USER_PREFS=NOT_IMPORTED"
            +" OUTPUT="+meadowCore.getEnvironmentOutputStatus());
    }
    /** Proof-only character stand-in; this sphere is not part of the imported VFX. */
    private static final class ReviewOriginSphere {
        final Engine engine;
        final Material material;
        final MaterialInstance instance;
        final VertexBuffer vertices;
        final IndexBuffer indices;
        final int entity;

        ReviewOriginSphere(Engine engine, Scene scene, AssetManager assets,
                float x, float y, float z) throws Exception {
            this.engine = engine;
            byte[] payload;
            try (java.io.InputStream input = assets.open(
                    "env/p63/vfx/hero/vfx_review_origin_sphere.filamat");
                 java.io.ByteArrayOutputStream output = new java.io.ByteArrayOutputStream()) {
                byte[] chunk = new byte[8192]; int count;
                while ((count = input.read(chunk)) > 0) output.write(chunk, 0, count);
                payload = output.toByteArray();
            }
            material = new Material.Builder().payload(ByteBuffer.wrap(payload), payload.length)
                .build(engine);
            instance = material.createInstance();
            final int latitude = 12, longitude = 24;
            final float radius = 0.58f;
            vertices = new VertexBuffer.Builder()
                .vertexCount((latitude + 1) * (longitude + 1)).bufferCount(1)
                .attribute(VertexBuffer.VertexAttribute.POSITION, 0,
                    VertexBuffer.AttributeType.FLOAT3, 0, 12).build(engine);
            FloatBuffer points = ByteBuffer.allocateDirect(
                (latitude + 1) * (longitude + 1) * 12)
                .order(ByteOrder.nativeOrder()).asFloatBuffer();
            for (int row = 0; row <= latitude; row++) {
                double theta = Math.PI * row / latitude;
                for (int column = 0; column <= longitude; column++) {
                    double phi = 2.0 * Math.PI * column / longitude;
                    points.put(x + radius * (float)(Math.sin(theta) * Math.cos(phi)))
                        .put(y + radius * (float)Math.cos(theta))
                        .put(z + radius * (float)(Math.sin(theta) * Math.sin(phi)));
                }
            }
            points.flip(); vertices.setBufferAt(engine, 0, points);
            indices = new IndexBuffer.Builder().indexCount(latitude * longitude * 6)
                .bufferType(IndexBuffer.Builder.IndexType.USHORT).build(engine);
            ShortBuffer triangles = ByteBuffer.allocateDirect(latitude * longitude * 12)
                .order(ByteOrder.nativeOrder()).asShortBuffer();
            for (int row = 0; row < latitude; row++) for (int column = 0;
                    column < longitude; column++) {
                short a = (short)(row * (longitude + 1) + column);
                short b = (short)(a + longitude + 1);
                triangles.put(a).put(b).put((short)(a + 1));
                triangles.put((short)(a + 1)).put(b).put((short)(b + 1));
            }
            triangles.flip(); indices.setBuffer(engine, triangles);
            entity = EntityManager.get().create();
            new RenderableManager.Builder(1)
                .geometry(0, RenderableManager.PrimitiveType.TRIANGLES, vertices, indices)
                .material(0, instance).boundingBox(new Box(x, y, z,
                    radius, radius, radius)).castShadows(false).receiveShadows(false)
                .build(engine, entity);
            scene.addEntity(entity);
            System.out.println("IMPORTED_REVIEW_ORIGIN_SPHERE=CHARACTER_STAND_IN"
                + " VFX_LAYER=NO RADIUS_M=" + radius);
        }

        void close() {
            engine.destroyEntity(entity);
            EntityManager.get().destroy(entity);
            engine.destroyVertexBuffer(vertices);
            engine.destroyIndexBuffer(indices);
            engine.destroyMaterialInstance(instance);
            engine.destroyMaterial(material);
        }
    }

    private static final class ReviewReceiver extends SolumVfxReviewStage {
        ReviewReceiver(Engine engine,Scene scene,AssetManager assets)throws Exception{super(engine,scene,assets);}
    }
    /** Proof-only visible rod. The VFX socket is read back from this rendered entity's
     * current Filament transform, not generated independently from the animation phase. */
    private static final class ReviewStick {
        private static final float TIP_LOCAL_Y = 1.15f;
        final Engine engine;
        final VertexBuffer vertices;
        final IndexBuffer indices;
        final int entity;
        final TransformManager transforms;
        final int transform;
        final float[] world = new float[16];
        ReviewStick(Engine engine, Scene scene, MaterialInstance material) {
            this.engine = engine;
            vertices = new VertexBuffer.Builder().vertexCount(4).bufferCount(1)
                .attribute(VertexBuffer.VertexAttribute.POSITION, 0,
                    VertexBuffer.AttributeType.FLOAT3, 0, 36)
                .attribute(VertexBuffer.VertexAttribute.TANGENTS, 0,
                    VertexBuffer.AttributeType.FLOAT4, 12, 36)
                .attribute(VertexBuffer.VertexAttribute.UV0, 0,
                    VertexBuffer.AttributeType.FLOAT2, 28, 36)
                .build(engine);
            FloatBuffer data = ByteBuffer.allocateDirect(4 * 36)
                .order(ByteOrder.nativeOrder()).asFloatBuffer();
            for (int i = 0; i < 4; i++) {
                float y = i < 2 ? 0.0f : TIP_LOCAL_Y;
                float z = (i == 0 || i == 3) ? -0.055f : 0.055f;
                data.put(0.0f).put(y).put(z).put(0).put(0).put(0).put(1)
                    .put(i == 0 || i == 3 ? 0 : 1).put(i < 2 ? 0 : 1);
            }
            data.flip();
            vertices.setBufferAt(engine, 0, data);
            indices = new IndexBuffer.Builder().indexCount(6)
                .bufferType(IndexBuffer.Builder.IndexType.USHORT).build(engine);
            ShortBuffer ids = ByteBuffer.allocateDirect(12)
                .order(ByteOrder.nativeOrder()).asShortBuffer();
            ids.put(new short[] {0, 1, 2, 2, 3, 0}).flip();
            indices.setBuffer(engine, ids);
            entity = EntityManager.get().create();
            transforms = engine.getTransformManager();
            transform = transforms.create(entity);
            new RenderableManager.Builder(1)
                .geometry(0, RenderableManager.PrimitiveType.TRIANGLES, vertices, indices)
                .material(0, material)
                .boundingBox(new Box(0, TIP_LOCAL_Y * .5f, 0,
                    .03f, TIP_LOCAL_Y * .5f, .07f))
                .culling(false).castShadows(false).receiveShadows(false)
                .build(engine, entity);
            scene.addEntity(entity);
        }
        SolumVfxSpacePose updateAndReadTip(int frame) {
            float angle = .68f * (float) Math.sin(frame * .085f);
            float c = (float) Math.cos(angle), s = (float) Math.sin(angle);
            float[] pose = {1,0,0,0, 0,c,s,0, 0,-s,c,0, 0,.38f,0,1};
            transforms.setTransform(transform, pose);
            transforms.getWorldTransform(transform, world);
            return SolumVfxSpacePose.fromColumnMajorAtLocalPoint(
                "review_stick.tip", frame + 1L, SolumVfxSpacePose.Availability.LIVE,
                world, 0, TIP_LOCAL_Y, 0);
        }
        SolumVfxSpacePose basePose(int frame) {
            return SolumVfxSpacePose.fromColumnMajor(
                "review_stick", frame + 1L, SolumVfxSpacePose.Availability.LIVE, world);
        }
        void close() {
            engine.destroyEntity(entity);
            EntityManager.get().destroy(entity);
            engine.destroyVertexBuffer(vertices);
            engine.destroyIndexBuffer(indices);
        }
    }
    private static final boolean HD_REVIEW =
        "1".equals(System.getenv("SOLUM_VFX_REVIEW_HD"));
    private static final boolean RECORDED_REVIEW =
        System.getenv("SOLUM_VFX_RECORDED_ASSETS") != null;
    // Match the retained 512x512 reference projection instead of squeezing
    // a source horizontal FOV into the legacy 4:3 diagnostic viewport.
    private static int recordedCaptureSize() {
        String value=System.getenv("SOLUM_VFX_RECORDED_CAPTURE_SIZE");
        if(value==null)return 512;
        if(!RECORDED_REVIEW || !("512".equals(value)||"768".equals(value)||"1024".equals(value)
                || ("1280".equals(value)&&"1".equals(System.getenv("SOLUM_VFX_CAPTURE_PORTRAIT")))))
            throw new IllegalArgumentException("RECORDED_CAPTURE_SIZE_EXPECTED_512_768_1024");
        return Integer.parseInt(value);
    }
    // Higher raster retains the square source projection. It is explicitly a
    // presentation view, not a pixel-parity claim against the 512px UE capture.
    private static final boolean PORTRAIT_CAPTURE=RECORDED_REVIEW
        && "1".equals(System.getenv("SOLUM_VFX_CAPTURE_PORTRAIT"));
    private static final int WIDTH = RECORDED_REVIEW ? (PORTRAIT_CAPTURE?recordedCaptureSize()*9/16:recordedCaptureSize()) : HD_REVIEW ? 960 : 512;
    private static final int HEIGHT = RECORDED_REVIEW ? recordedCaptureSize() : HD_REVIEW ? 540 : 384;
    private static final ByteBuffer READBACK_PIXELS = ByteBuffer.allocateDirect(WIDTH * HEIGHT * 4);
    private static final int[] READBACK_ARGB = new int[WIDTH * HEIGHT];
    private static SolumReelRawRecorder reelRaw;
    private static File reelRawDirectory;

    private enum T02TransformMode { REFERENCE, STATIONARY_REPEAT, TRANSLATION_ONLY, ROTATION_ONLY }

    private static final class GroundQuery implements SolumVfxSceneQuery {
        @Override public String getCapabilityId() { return "V3_VISUAL_GROUND"; }
        @Override public boolean supportsDecalPlane(float x,float y,float z,
                float nx,float ny,float nz,float radius) {
            return Float.isFinite(radius) && radius > 0 && radius <= 8
                && Math.abs(y-0.02f)<0.001f && ny>0.9999f;
        }

        @Override public boolean traceSegment(
                float sx, float sy, float sz, float ex, float ey, float ez,
                SolumVfxSceneHit hit) {
            hit.clear();
            if (!(sy > 0.02f && ey <= 0.02f)) return false;
            float fraction = (sy - 0.02f) / (sy - ey);
            hit.set(fraction, sx + (ex - sx) * fraction, 0.02f,
                sz + (ez - sz) * fraction, 0.0f, 1.0f, 0.0f);
            hit.setSemanticIds("STONE", "V3_VISUAL_GROUND");
            return true;
        }
    }

    /** Deterministic proof receiver only; production still queries the authoritative scene. */
    private static final class ProjectileWallQuery implements SolumVfxSceneQuery {
        private boolean reportedDecalFailure;
        private boolean reportedDecalFirst;
        int acceptedDecals;
        int rejectedDecals;
        @Override public String getCapabilityId() { return "VFX_PROJECTILE_REVIEW_WALL"; }
        @Override public boolean supportsDecalPlane(float x,float y,float z,float nx,float ny,float nz,float r) {
            boolean certified = Float.isFinite(r) && r>0 && Math.abs(z+2.2f)<.001f && nz>.999f
                && x-r>=-.1f && x+r<=2.45f && y-r>=.18f && y+r<=2.72f;
            if (!reportedDecalFirst) {
                reportedDecalFirst = true;
                System.out.println("PROJECTILE_DECAL_FIRST x=" + x + " y=" + y
                    + " z=" + z + " radius=" + r + " certified=" + certified);
            }
            if (certified) acceptedDecals++; else rejectedDecals++;
            if (!certified && !reportedDecalFailure) {
                reportedDecalFailure = true;
                System.out.println("PROJECTILE_DECAL_FOOTPRINT_REJECT"
                    + " x=" + x + " y=" + y + " z=" + z
                    + " nx=" + nx + " ny=" + ny + " nz=" + nz + " radius=" + r
                    + " boundsX=[-0.1,2.45] boundsY=[0.18,2.72]");
            }
            return certified;
        }
        @Override public boolean traceSegment(
                float sx,float sy,float sz,float ex,float ey,float ez,SolumVfxSceneHit hit) {
            hit.clear();
            float plane=-2.2f;
            if (!(sz>plane && ez<=plane) || Math.abs(ez-sz)<0.00001f) return false;
            float f=(plane-sz)/(ez-sz);
            float x=sx+(ex-sx)*f, y=sy+(ey-sy)*f;
            if (x<-.1f || x>2.45f || y<.18f || y>2.72f) return false;
            hit.set(f,x,y,plane,0,0,1);
            hit.setSemanticIds("STONE","VFX_REVIEW_TARGET");
            return true;
        }
    }

    public static void main(String[] args) throws Exception {
        if(RECORDED_REVIEW || "surface_function".equals(System.getenv("SOLUM_VFX_PROOF_PHASE"))) {
            // app_process on this device applies its framework growth limit
            // after command-line VM flags. Proof-only; never change app policy.
            Class<?> vm=Class.forName("dalvik.system.VMRuntime");
            Object runtime=vm.getMethod("getRuntime").invoke(null);
            vm.getMethod("clearGrowthLimit").invoke(runtime);
            System.out.println("RECORDED_PROOF_ACTUAL_MAX_HEAP_BYTES="+Runtime.getRuntime().maxMemory()
                +" POLICY=DIAGNOSTIC_ONLY_CLEAR_FRAMEWORK_GROWTH_LIMIT");
        }
        // Android's default handler logs to logcat then kills app_process, which hides
        // the original Java exception behind shell exit137. Preserve cause in runner log.
        Thread.setDefaultUncaughtExceptionHandler((thread, failure) -> {
            System.err.println("VFX_PROOF_FATAL OWNER=" + thread.getName()
                + " REASON=" + failure.getClass().getName());
            failure.printStackTrace(System.err);
            System.err.flush();
            System.exit(1);
        });
        if (args.length < 2) throw new IllegalArgumentException("APK_AND_OUTPUT_REQUIRED");
        File output = new File(args[1]);
        File smokeFrames = new File(output, "smoke_frames");
        File fireFrames = new File(output, "fire_frames");
        File sparksFrames = new File(output, "sparks_frames");
        File lightningFrames = new File(output, "lightning_frames");
        File whirlwindFrames = new File(output, "whirlwind_frames");
        File impactFrames = new File(output, "impact_frames");
        File projectileFrames = new File(output, "projectile_frames");
        // Each readback creates only its actual output directory. A one-frame
        // source diagnosis must not leave six unrelated showcase folders.
        if (!output.mkdirs() && !output.isDirectory()) {
            throw new IllegalStateException("PROOF_OUTPUT_CREATE_FAILED");
        }

        AssetManager assets = AssetManager.class.getDeclaredConstructor().newInstance();
        AssetManager.class.getMethod("addAssetPath", String.class).invoke(assets, args[0]);
        if (args.length > 2) {
            AssetManager.class.getMethod("addAssetPath", String.class).invoke(assets, args[2]);
        }
        Filament.init();
        if("1".equals(System.getenv("SOLUM_VFX_DIAGNOSTIC_PANIC")))
            com.google.android.filament.SolumVfxDiagnosticPanic.install(
                new File(output,"native_panic.json").getAbsolutePath());
        Engine engine = Engine.create(Engine.Backend.VULKAN);
        if (engine == null) throw new IllegalStateException("VULKAN_ENGINE_CREATE_FAILED");
        if(System.getenv("SOLUM_VFX_MEADOW_TIME")!=null)openMeadow(engine,assets);
        Scene scene = meadowViewer==null?engine.createScene():meadowViewer.getScene();
        Renderer renderer = meadowViewer==null?engine.createRenderer():meadowViewer.getRenderer();
        Renderer.ClearOptions clear = new Renderer.ClearOptions();
        clear.clear = true;
        clear.clearColor = System.getenv("SOLUM_VFX_RECORDED_ASSETS")!=null
            ? new float[] {0,0,0,1} // retained UE capture is an empty black scene
            : new float[] {0.022f,0.028f,0.040f,1};
        // Meadow's canonical output already owns the atmospheric clear and
        // discard policy. The empty UE fixture's black clear is VOID-only.
        if(meadowCore==null)renderer.setClearOptions(clear);
        int cameraEntity = meadowViewer==null?EntityManager.get().create():0;
        Camera camera = meadowViewer==null?engine.createCamera(cameraEntity):meadowViewer.getCamera();
        camera.setProjection(48, WIDTH / (double)HEIGHT, 0.1, 100, Camera.Fov.VERTICAL);
        reviewCamera(camera, 0, 2.4, 8.2, 0, 1.75, -0.8);
        if(meadowCore==null)camera.setExposure(16, 1.0f / 125, 100);
        String exposureDiagnostic=System.getenv("SOLUM_VFX_RECORDED_EXPOSURE");
        if(exposureDiagnostic!=null && meadowCore==null) {
            require(RECORDED_REVIEW && "NEUTRAL_DIAGNOSTIC".equals(exposureDiagnostic),
                "RECORDED_EXPOSURE_DIAGNOSTIC_SCOPE_INVALID");
            // One common unit exposure tests geometry/material visibility.
            // Not inferred UE view exposure, not a per-emitter gain or app default.
            camera.setExposure(1.0f);
            System.out.println("RECORDED_EXPOSURE_POLICY=NEUTRAL_DIAGNOSTIC_NOT_UE_PARITY");
        }
        View view = meadowViewer==null?engine.createView():meadowViewer.getView();
        view.setScene(scene);
        view.setCamera(camera);
        view.setViewport(new Viewport(0, 0, WIDTH, HEIGHT));
        ColorGrading sourceViewGrading=null;
        String sourceViewProfile=System.getenv("SOLUM_VFX_RECORDED_VIEW_PROFILE");
        if(sourceViewProfile!=null && meadowCore==null) {
            require(RECORDED_REVIEW && "UE51_CONSTRUCTOR".equals(sourceViewProfile),
                "SOURCE_VIEW_PROFILE_SCOPE_UNKNOWN");
            sourceViewGrading=SolumSourceViewColorGrading.ue51ConstructorProfile(engine);
            view.setColorGrading(sourceViewGrading);
            System.out.println("SOURCE_VIEW_COLOR_GRADING=UE51_CONSTRUCTOR"
                + " OWNER=FILAMENT_COLOR_GRADING PUBLIC_TONE_MAPPER=1 EXTRA_GPU_PASSES=0"
                + " AUTHOR_CAMERA_EXPOSURE=UNAVAILABLE NOT_FULL_IMAGE_PARITY=1");
        }
        if (RECORDED_REVIEW || "1".equals(System.getenv("SOLUM_VFX_RECORDED_LAYER_AUDIT"))) {
            // Every finite recorded proof compares against a restored background,
            // not just layer-isolation proofs. Temporal display noise must not be
            // misclassified as residual particle work (V36 receiver control).
            // Diagnostic runner only; production View policy is unchanged.
            view.setDithering(View.Dithering.NONE);
            System.out.println("RECORDED_VIEW_DITHERING=NONE DIAGNOSTIC_ONLY");
        }
        String bloomReview = System.getenv("SOLUM_VFX_REVIEW_BLOOM");
        if (meadowCore==null && ("ON".equals(bloomReview) || "OFF".equals(bloomReview))) {
            View.BloomOptions bloom = view.getBloomOptions();
            bloom.enabled = "ON".equals(bloomReview);
            view.setBloomOptions(bloom);
        }
        System.out.println("VFX_REVIEW_BLOOM_ACTUAL=" + view.getBloomOptions().enabled);
        SwapChain swap = meadowViewer==null
            ?engine.createSwapChain(WIDTH, HEIGHT, SwapChainFlags.CONFIG_READABLE):meadowViewer.getSwapChain();
        HandlerThread readbackThread = new HandlerThread("SolumVfxV3VisualReadback");
        readbackThread.start();
        Handler readback = new Handler(readbackThread.getLooper());
        SolumFilamentVfxBackend backend = new SolumFilamentVfxBackend(assets, engine, scene);
        SolumVfxImportedMaterialProof importedProof = "1".equals(System.getenv("SOLUM_VFX_IMPORTED_WIP"))
            ? new SolumVfxImportedMaterialProof(engine, assets) : null;
        SolumVfxImportedLayerProof[] importedOwner =
            "1".equals(System.getenv("SOLUM_VFX_IMPORTED_LAYER"))
                ? SolumVfxImportedLayerProof.openOwner(engine, assets) : null;
        SolumVfxImportedLayerProof importedLayer=importedOwner==null?null:importedOwner[0];
        boolean importedNeedsDepth=false;
        if(importedOwner!=null)for(SolumVfxImportedLayerProof provider:importedOwner)
            importedNeedsDepth|=provider.needsSceneDepth();
        if (importedNeedsDepth) {
            if (!"1".equals(System.getenv("SOLUM_VFX_IMPORTED_DEPTH_SUBUV")))
                throw new IllegalStateException("imported_scene_depth_profile_not_enabled");
            try {
                java.lang.reflect.Method setter = view.getClass().getMethod(
                    "setSolumVfxSceneDepthEnabled", boolean.class);
                java.lang.reflect.Method getter = view.getClass().getMethod(
                    "isSolumVfxSceneDepthEnabled");
                setter.invoke(view, true);
                if (!Boolean.TRUE.equals(getter.invoke(view)))
                    throw new IllegalStateException("imported_scene_depth_not_effective");
                view.setPostProcessingEnabled(true);
                view.setSampleCount(1);
                System.out.println("IMPORTED_CURRENT_SCENE_DEPTH=EFFECTIVE"
                    + " OWNER=Filament.View");
            } catch (ReflectiveOperationException error) {
                throw new IllegalStateException("imported_scene_depth_view_api_missing", error);
            }
        }
        if (importedProof != null) backend.setPreparedMaterialProvider(importedProof);
        if (importedLayer != null) backend.setPreparedMaterialProvider(importedLayer);
        if(importedLayer!=null && importedLayer.recordedSource!=null) {
            for(SolumVfxImportedLayerProof provider:importedOwner)
                provider.configureCurrentView(view,camera,WIDTH,HEIGHT);
            backend.setBirthContextProvider(importedLayer.recordedSource);
        }
        if(importedLayer!=null && "1".equals(System.getenv("SOLUM_VFX_SOURCE_BIRTH_BODY"))) {
            backend.setBirthContextProvider((program,frameId,layer,slot,generation,birthAge,x,y,z,ctx)->{
                // Explicit diagnostic dispatch, never a claim of UE compiled scheduling.
                ctx.gpu=program.gpu;ctx.ownerX=-z*100.0;ctx.ownerY=x*100.0;ctx.ownerZ=y*100.0;
                ctx.threadId=slot;ctx.tickCounter=(int)frameId;
                ctx.deterministicCounter=0;ctx.nondeterministicCounter=-1;
                ctx.cpuSeed=slot;ctx.cpuLane=0; // explicit SOLUM diagnostic VM, not UE VM state
                ctx.available=true;
            });
            System.out.println("BIRTH_DISPATCH_AUTHORITY=SOLUM_EXPLICIT_DIAGNOSTIC_NOT_UE_SCHEDULER"
                + " BACKEND=SOURCE_SIM_TARGET GPU_THREAD=SLOT GPU_TICK=FRAME_ID CPU_SEED=SLOT CPU_LANE=0");
        }
        GroundQuery query = new GroundQuery();
        ReviewReceiver reviewReceiver = ("1".equals(System.getenv("SOLUM_VFX_DECAL_REVIEW"))
            || "1".equals(System.getenv("SOLUM_VFX_STAGE"))
            || "1".equals(System.getenv("SOLUM_VFX_WEAPON_SOCKET_REVIEW")))
            ? new ReviewReceiver(engine,scene,assets) : null;
        ReviewOriginSphere originSphere = (importedLayer != null
            && "1".equals(System.getenv("SOLUM_VFX_REVIEW_ORIGIN_SPHERE")))
            ? new ReviewOriginSphere(engine, scene, assets, 0.0f, 0.08f, -1.0f) : null;
        String sceneFixture=System.getenv("SOLUM_VFX_REVIEW_GLTF_FIXTURE");
        SolumVfxReviewGltfFixture reviewFixture=sceneFixture==null?null:
            new SolumVfxReviewGltfFixture(engine,scene,new File(sceneFixture));
        int importedReviewSun = 0;
        if ((importedLayer != null || "smoke".equals(System.getenv("SOLUM_VFX_PROOF_PHASE")))
                && "1".equals(System.getenv("SOLUM_VFX_REVIEW_SCENE_LIGHT"))) {
            float diagnosticLux=SolumVfxDiagnosticLight.intensity(
                System.getenv("SOLUM_VFX_REVIEW_SCENE_LIGHT_LUX"));
            // Isolated material diagnostic: an external scene light, never a donor emitter.
            importedReviewSun = EntityManager.get().create();
            new LightManager.Builder(LightManager.Type.DIRECTIONAL)
                .direction(-.5f, -1, -.3f).color(1, .95f, .88f)
                .intensity(diagnosticLux).castShadows(false).build(engine, importedReviewSun);
            scene.addEntity(importedReviewSun);
            System.out.println((importedLayer!=null?"IMPORTED":"PRESET")+"_REVIEW_SCENE_LIGHT=EXTERNAL_ENVIRONMENT_ONLY"
                + " INTENSITY_LUX="+diagnosticLux+" DONOR_EMITTER_ADDED=NO"
                + " EFFECTIVE_AUTHOR_LIGHT_PROFILE=NOT_REPRODUCED");
        }
        try {
            String phase = System.getenv("SOLUM_VFX_PROOF_PHASE");
            if ("surface_function".equals(phase)) {
                SolumVfxSurfaceFunctionProof.run(engine,scene,renderer,view,swap,readback,output,camera);
            } else if ("imported_layer".equals(phase)) {
                require(importedLayer != null, "IMPORTED_LAYER_PROVIDER_MISSING");
                float[] bounds = importedLayer.reviewBounds();
                double centerY = 0.08 + 0.5 * (bounds[1] + bounds[4]);
                double centerZ = -1.0 + 0.5 * (bounds[2] + bounds[5]);
                double radius = 0.5 * Math.sqrt(
                    Math.pow(bounds[3] - bounds[0], 2)
                    + Math.pow(bounds[4] - bounds[1], 2)
                    + Math.pow(bounds[5] - bounds[2], 2));
                double distance = Math.max(5.5, radius * 3.0 + 2.0);
                float actorSpeed = importedLayer.actorSpeedMetersPerSecond();
                boolean sourceForward = importedLayer.actorSourceForward();
                require(!sourceForward || !"X".equals(System.getenv("SOLUM_VFX_IMPORTED_LAUNCH_AXIS")),
                    "SOURCE_SPAWN_DIRECTION_OVERRIDE_REJECTED");
                boolean actorLaunchX = actorSpeed > 0.0f
                    && "X".equals(System.getenv("SOLUM_VFX_IMPORTED_LAUNCH_AXIS"));
                if (actorLaunchX) {
                    // Diagnostic-only view spans the typed 1-second actor trajectory.
                    // The launch axis itself remains an explicit, unresolved spawn input.
                    double midpointX = actorSpeed * (29.0 / 60.0);
                    distance = Math.max(distance, actorSpeed * 1.55);
                    reviewCamera(camera, midpointX, centerY + 0.2 * distance,
                        centerZ + distance, midpointX, centerY, centerZ);
                } else if (actorSpeed > 0.0f
                        && (sourceForward || "1".equals(
                            System.getenv("SOLUM_VFX_IMPORTED_DIRECTION_POSE")))) {
                    // Static three-quarter review view spans the launch trajectory without
                    // looking down its axis and collapsing the donor slash to a thin line.
                    double midpointZ = centerZ - actorSpeed * (29.0 / 60.0);
                    distance = Math.max(distance, actorSpeed * 1.55);
                    reviewCamera(camera, distance * 0.70, centerY + distance * 0.40,
                        midpointZ + distance * 0.85, 0, centerY, midpointZ);
                } else {
                    reviewCamera(camera, 0, centerY + 0.2 * distance,
                        centerZ + distance, 0, centerY, centerZ);
                }
                // Imported source bounds can exceed the fixed 100 m review far plane.
                // Without this, draw receipts pass while every fragment is clipped away.
                double reviewFar = Math.max(100.0, distance * 2.0 + radius * 2.0);
                require(Double.isFinite(reviewFar) && reviewFar <= 10000.0,
                    "IMPORTED_REVIEW_FAR_RANGE_INVALID");
                camera.setProjection(48, WIDTH / (double)HEIGHT, 0.1,
                    reviewFar, Camera.Fov.VERTICAL);
                System.out.println("IMPORTED_REVIEW_SOURCE_BOUNDS_CAMERA=YES RADIUS=" + radius
                    + " DISTANCE=" + distance + " FAR=" + reviewFar
                    + " EFFECT_SCALE_UNCHANGED=YES"
                    + " ACTOR_PATH_FRAMING=" + (actorLaunchX ? "DIAGNOSTIC_X"
                        : actorSpeed > 0.0f ? sourceForward ? "SOURCE_FORWARD_OBLIQUE"
                            : "DIAGNOSTIC_FORWARD_OBLIQUE" : "NONE"));
                if(importedLayer.recordedSource!=null) {
                    importedLayer.configureSourceCamera(camera,WIDTH,HEIGHT);
                    refreshMeadowCaptureView(camera);
                    runRecordedSource(engine,renderer,view,swap,backend,readback,projectileFrames,query,camera,importedOwner,importedReviewSun,reviewReceiver,assets,reviewFixture);
                } else runLoopedPreset(engine, renderer, view, swap, backend, readback,
                    projectileFrames, query, diagnosticImportedLayer(importedLayer),
                    "IMPORTED_LAYER_DIAGNOSTIC",
                    importedProofFrameCount(importedLayer.actorDestroySeconds()),
                    0, 13_000L, null, actorSpeed, sourceForward,
                    importedLayer.actorEmissionStopSeconds(),
                    importedLayer.actorDestroySeconds());
                backend.deactivate("IMPORTED_LAYER_PROOF_COMPLETE");
                System.out.println("SOURCE_BIRTH_PROGRAM_EXECUTIONS="+backend.birthProgramsExecuted());
                System.out.println(importedLayer.recordedSource!=null
                    ? "IMPORTED_LAYER_CAPTURE=RECORDED_SOURCE_RENDER EDITABLE_NIAGARA_PARITY=NO VISUAL=USER_GATE_PENDING"
                    : "IMPORTED_LAYER_CAPTURE=DIAGNOSTIC_ONLY FULL_EFFECT=NO MOTION_PARITY=NO");
            } else if ("material_contract".equals(phase)) {
                runMaterialContract(engine, renderer, view, swap, backend, readback, output, query, camera);
            } else if ("material_features".equals(phase)) {
                runMaterialFeatureProof(engine, renderer, view, swap, backend, readback,
                    output, query, camera);
            } else if ("projectile".equals(phase)) {
                runProjectile(engine,renderer,view,swap,backend,readback,projectileFrames,
                    new ProjectileWallQuery(),camera);
            } else if ("component_resources".equals(phase)) {
                runComponentResources(engine, renderer, view, swap, backend, readback, output, query);
            } else if ("source_deactivation".equals(phase)) {
                runSourceDeactivation(engine, renderer, view, swap, backend, readback, output, query);
            } else if ("t03".equals(phase)) {
                runT03(engine, renderer, view, swap, backend, readback, output, assets, scene);
            } else if ("t02_runtime".equals(phase)) {
                runT02Runtime(engine, renderer, view, swap, backend, readback, output, query);
            } else if ("t02".equals(phase)) {
                runT02(engine, renderer, view, swap, backend, readback, output, query);
            } else if ("spaces".equals(phase)) {
                runSpacePairs(engine, renderer, view, swap, backend, readback, output, query);
            } else if ("smoke".equals(phase)) {
                runSmoke(engine, renderer, view, swap, backend, readback, smokeFrames, query, camera);
            } else if ("whirlwind".equals(phase)) {
                if (reviewReceiver != null) {
                    scene.remove(reviewReceiver.targetEntity);
                    System.out.println("WHIRLWIND_REVIEW_STAGE=FLOOR_ONLY");
                }
                // UE Y is the mesh-sheet normal and maps to SOLUM +X.  Review from that
                // authored front instead of looking edge-on along SOLUM -Z.
                reviewCamera(camera, 4.25, 2.10, 0.0, 0.0, 1.12, 0.0);
                System.out.println("WHIRLWIND_REVIEW_CAMERA=4.25,2.10,0 TARGET=0,1.12,0"
                    + " BASIS=UE_Z_UP_TO_SOLUM_Y_UP");
                SolumVfxRecipe whirlwindRecipe = indexedReferenceWhirlwind();
                if (importedProof != null) {
                    whirlwindRecipe = importedProof.applyRuntimeInputs(whirlwindRecipe);
                }
                boolean singleMeshWip = importedProof != null && importedProof.isSingleMeshPreview();
                if (singleMeshWip) {
                    reviewCamera(camera, 2.0, 1.10, -1.0, 0.0, 0.20, -1.0);
                    System.out.println("SINGLE_MESH_WIP_CAMERA=2,1.10,-1 TARGET=0,.20,-1"
                        + " REVIEW_ONLY_EFFECT_SCALE_UNCHANGED=YES");
                }
                ReviewStick stick = "1".equals(System.getenv("SOLUM_VFX_WEAPON_SOCKET_REVIEW"))
                    ? new ReviewStick(engine, scene, reviewReceiver.instance) : null;
                try {
                    runLoopedPreset(engine, renderer, view, swap, backend, readback,
                        whirlwindFrames, query, whirlwindRecipe,
                        singleMeshWip ? "SINGLE_SOURCE_MESH_WIP" : "WHIRLWIND",
                        120, 0, 12_000L, stick);
                } finally {
                    if (stick != null) stick.close();
                }
                backend.deactivate("WHIRLWIND_VISUAL_COMPLETE");
            } else if ("lightning_impact".equals(phase)) {
                runLightning(engine, renderer, view, swap, backend, readback, lightningFrames, query, camera);
                backend.deactivate("LIGHTNING_VISUAL_COMPLETE");
                runImpact(engine, renderer, view, swap, backend, readback, impactFrames, query, camera);
                backend.deactivate("IMPACT_VISUAL_COMPLETE");
            } else if ("impact".equals(phase)) {
                runImpact(engine, renderer, view, swap, backend, readback, impactFrames, query, camera);
                backend.deactivate("IMPACT_VISUAL_COMPLETE");
            } else {
            if (!"summon".equals(phase)) {
            runSmoke(engine, renderer, view, swap, backend, readback, smokeFrames, query, camera);
            backend.deactivate("SMOKE_VISUAL_COMPLETE");
            camera.lookAt(0, 1.8, 4.2, 0, 1.1, -1, 0, 1, 0);
            System.out.println("FIRE_SPARKS_REVIEW_CAMERA=0,1.8,4.2 TARGET=0,1.1,-1");
            runLoopedPreset(engine, renderer, view, swap, backend, readback, fireFrames, query,
                SolumVfxRecipe.firePlume(), "FIRE", 150, 0, 10_000L);
            backend.deactivate("FIRE_VISUAL_COMPLETE");
            runLoopedPreset(engine, renderer, view, swap, backend, readback, sparksFrames, query,
                SolumVfxRecipe.sparksBurst(), "SPARKS", 72, 0, 11_000L);
            backend.deactivate("SPARKS_VISUAL_COMPLETE");
            runLightning(engine, renderer, view, swap, backend, readback, lightningFrames, query, camera);
            backend.deactivate("LIGHTNING_VISUAL_COMPLETE");
            runImpact(engine, renderer, view, swap, backend, readback, impactFrames, query, camera);
            backend.deactivate("IMPACT_VISUAL_COMPLETE");
            }
            if (!"acceptance".equals(phase)) {
                File summonFrames = new File(output, "summon_frames");
                if (!summonFrames.mkdirs() && !summonFrames.isDirectory())
                    throw new IllegalStateException("SUMMON_OUTPUT_CREATE_FAILED");
                runSummon(engine, renderer, view, swap, backend, readback, summonFrames, query);
                backend.deactivate("SUMMON_VISUAL_COMPLETE");
            }
            }
            System.out.println("VFX_VISUAL_CAPTURE_COMPLETE=YES VISUAL_ACCEPTANCE=REQUIRES_REVIEW GPU_TIMING=NOT_MEASURED_READBACK_LOOP");
        } finally {
            System.out.println("VFX_CLEANUP_STAGE=BACKEND_RELEASE");
            backend.release();
            System.out.println("VFX_CLEANUP_STAGE=SOURCE_PROVIDERS_RELEASE");
            if (importedProof != null) importedProof.release();
            if(importedOwner!=null)for(int i=importedOwner.length-1;i>=0;i--)importedOwner[i].release();
            System.out.println("VFX_CLEANUP_STAGE=REVIEW_ENTITIES_RELEASE");
            if(reviewReceiver!=null) reviewReceiver.close();
            if(originSphere!=null) originSphere.close();
            if(reviewFixture!=null) reviewFixture.close();
            if (importedReviewSun != 0) {
                engine.destroyEntity(importedReviewSun);
                EntityManager.get().destroy(importedReviewSun);
            }
            readbackThread.quitSafely();
            System.out.println("VFX_CLEANUP_STAGE=FILAMENT_VIEW_RELEASE");
            if(meadowViewer!=null) {
                view.setColorGrading(null);
                if(sourceViewGrading!=null)engine.destroyColorGrading(sourceViewGrading);
                meadowCore.release();
                meadowViewer.destroy(); // Existing owner also destroys engine.
                meadowCore=null;meadowViewer=null;
            } else {
            engine.destroySwapChain(swap);
            engine.destroyView(view);
            if(sourceViewGrading!=null) engine.destroyColorGrading(sourceViewGrading);
            engine.destroyRenderer(renderer);
            engine.destroyCameraComponent(cameraEntity);
            EntityManager.get().destroy(cameraEntity);
            System.out.println("VFX_CLEANUP_STAGE=ENGINE_DESTROY");
            engine.destroy();
            }
            System.out.println("VFX_CLEANUP_STAGE=COMPLETE");
        }
        System.exit(0);
    }

    private static SolumVfxRecipe diagnosticImportedLayer(
            SolumVfxImportedLayerProof imported) throws Exception {
        SolumVfxRecipe base = SolumVfxRecipe.fireWhirlwind();
        SolumVfxSystem.Layer donor = null;
        for (SolumVfxSystem.Layer layer : base.system.layers) {
            if (layer.renderer == SolumVfxSystem.RendererType.MESH) { donor = layer; break; }
        }
        if (donor == null) throw new IllegalStateException("imported_proof_mesh_seed_missing");
        SolumVfxSystem.Layer[] layers = new SolumVfxSystem.Layer[imported.layerCount()];
        for (int index = 0; index < layers.length; index++) {
            SolumVfxImportedSemanticAdapter.ParticleSetup setup = imported.particleSetup(index);
            SolumVfxSystem.Module[] motion = imported.motionModules(index);
            boolean axisScale = setup.axisScaleUE != null;
            boolean sprite = imported.rendererType(index) == SolumVfxSystem.RendererType.SPRITE;
            boolean ribbon = imported.rendererType(index) == SolumVfxSystem.RendererType.RIBBON;
            if (sprite != ((setup.spriteSizeMeters != null)
                    || (setup.spriteSizeRectMeters != null))
                    || (setup.spriteSizeMeters != null && setup.spriteSizeRectMeters != null))
                throw new IllegalArgumentException("imported_sprite_size_profile_mismatch");
            int emissionModules = setup.spawnRate > 0.0f && setup.burstCount > 0 ? 2 : 1;
            SolumVfxSystem.Module[] modules = new SolumVfxSystem.Module[
                motion.length + emissionModules + (axisScale ? 1 : 0) + (sprite ? 1 : 0)
                    + (ribbon ? 1 : 0)];
            modules[0] = SolumVfxSystem.Module.scalar(
                setup.spawnRate > 0 ? "imported_spawn_rate" : "imported_instant_burst",
                setup.spawnRate > 0 ? SolumVfxSystem.ModuleType.SPAWN_RATE
                    : SolumVfxSystem.ModuleType.INSTANT_BURST,
                SolumVfxParameterSource.constant(
                    setup.spawnRate > 0 ? setup.spawnRate : setup.burstCount));
            if (emissionModules == 2)
                modules[1] = SolumVfxSystem.Module.scalar(
                    "imported_instant_burst", SolumVfxSystem.ModuleType.INSTANT_BURST,
                    SolumVfxParameterSource.constant(setup.burstCount));
            if (sprite) {
                if (setup.spriteSizeRectMeters != null) {
                    float[] rect = setup.spriteSizeRectMeters;
                    modules[emissionModules] = new SolumVfxSystem.Module(
                        "imported_source_sprite_rect_range",
                        SolumVfxSystem.ModuleType.SPRITE_SIZE_RECT_RANGE, true,
                        SolumVfxParameterSource.constant(rect[0]),
                        SolumVfxParameterSource.constant(rect[1]),
                        SolumVfxParameterSource.constant(rect[2]),
                        SolumVfxParameterSource.constant(rect[3]),
                        SolumVfxSystem.CollisionMode.NONE,
                        SolumVfxSystem.CollisionResponse.KILL);
                } else {
                    modules[emissionModules] = SolumVfxSystem.Module.vector(
                        "imported_source_sprite_size_range",
                        SolumVfxSystem.ModuleType.SPRITE_SIZE_RANGE,
                        SolumVfxParameterSource.constant(setup.spriteSizeMeters[0]),
                        SolumVfxParameterSource.constant(setup.spriteSizeMeters[1]),
                        SolumVfxParameterSource.constant(0));
                }
            }
            System.arraycopy(motion, 0, modules,
                emissionModules + (sprite ? 1 : 0) + (axisScale ? 1 : 0), motion.length);
            if (axisScale) {
                modules[emissionModules] = SolumVfxSystem.Module.vector(
                    "imported_initial_mesh_axis_scale",
                    SolumVfxSystem.ModuleType.MESH_INITIAL_AXIS_SCALE,
                    SolumVfxParameterSource.constant(setup.axisScaleUE[0]),
                    SolumVfxParameterSource.constant(setup.axisScaleUE[1]),
                    SolumVfxParameterSource.constant(setup.axisScaleUE[2]));
            }
            if (ribbon) {
                if (setup.ribbonWidthMeters <= 0 || setup.spriteSizeMeters != null
                        || setup.spriteSizeRectMeters != null)
                    throw new IllegalArgumentException("imported_ribbon_size_profile_mismatch");
                modules[modules.length - 1] = SolumVfxSystem.Module.scalar(
                    "imported_linked_tube", SolumVfxSystem.ModuleType.LINKED_PARTICLE_TUBE,
                    SolumVfxParameterSource.constant(imported.tubeFaces(index)));
            }
            SolumVfxSystem.MaterialDefinition material =
                donor.material.withColorSource(setup.color);
            if (sprite) {
                int[] grid = imported.subUvGrid(index);
                boolean animated = imported.subUvAnimated(index);
                // Keep raster UV selection and shader atlas grid on the same typed
                // source contract. A multi-cell donor without this used to show
                // the whole texture sheet as one giant sprite.
                material = material.withTextureResource(material.textureId, grid[0], grid[1])
                    .withAtlasPlayback(animated ? SolumVfxSystem.AtlasPlayback.ANIMATED
                        : SolumVfxSystem.AtlasPlayback.STATIC);
                System.out.println("IMPORTED_SUBUV_EXECUTION LAYER=" + imported.layerId(index)
                    + " GRID=" + grid[0] + "x" + grid[1]
                    + " MODE=" + (animated ? "BOUNDED_AGE_ANIMATION" : "SOURCE_STATIC"));
            }
            // Diagnostic only: unresolved UE enum, per-particle lifetime, RNG, solver,
            // stage and effect-level composition must not be presented as matched donor.
            layers[index] = new SolumVfxSystem.Layer(
                imported.layerId(index), 1L, true, imported.emitterSpace(index),
                SolumVfxSystem.SpawnShape.POINT, imported.rendererType(index),
                SolumVfxSystem.SurfaceFilter.ANY, setup.budget, setup.lifetime,
                SolumVfxParameterSource.constant(0.0f),
                setup.meshScale, material,
                modules, new SolumVfxSystem.EventBinding[0],
                imported.meshResourceId(index), donor.maskResourceId);
            SolumVfxBirthProgram birth=imported.birthProgram(index);
            if(birth!=null) {
                java.util.ArrayList<SolumVfxSystem.Module> retained=new java.util.ArrayList<>();
                for(SolumVfxSystem.Module m:modules) {
                    // These two old diagnostic adapters copied Initialize outputs.
                    // Remove them, not source Update operations, before replacing birth.
                    if(m.id.equals("imported_initial_mesh_axis_scale")
                            || m.id.equals("imported_initial_position")
                            || m.id.equals("imported_source_sprite_rect_range")
                            || m.id.equals("imported_source_sprite_size_range")) continue;
                    retained.add(m);
                }
                layers[index]=new SolumVfxSystem.Layer(imported.layerId(index),1L,true,
                    imported.emitterSpace(index),SolumVfxSystem.SpawnShape.POINT,
                    imported.rendererType(index),SolumVfxSystem.SurfaceFilter.ANY,
                    setup.budget,setup.lifetime,SolumVfxParameterSource.constant(0),
                    SolumVfxParameterSource.constant(1),material,
                    retained.toArray(new SolumVfxSystem.Module[0]),new SolumVfxSystem.EventBinding[0],
                    imported.meshResourceId(index),donor.maskResourceId).withBirthProgram(birth);
            }
        }
        return base.withDuration(1.5f).withSystem(
            base.system.withLayers(layers));
    }

    private static SolumVfxPresentationCamera presentationCamera() throws Exception {
        String path=System.getenv("SOLUM_VFX_PRESENTATION_CAMERA");
        if(path==null)return null;
        File source=new File(path);
        require(source.isFile()&&source.length()>0&&source.length()<=1048576,"PRESENTATION_CAMERA_FILE_BOUND");
        JSONObject plan=new JSONObject(new String(Files.readAllBytes(source.toPath()),StandardCharsets.UTF_8));
        boolean poses="solum.vfx-presentation-poses/v1".equals(plan.getString("schema"));
        require(poses||"solum.vfx-presentation-camera/v1".equals(plan.getString("schema")),"PRESENTATION_CAMERA_SCHEMA");
        JSONArray rows=plan.getJSONArray("keys");require(rows.length()>=2&&rows.length()<=(poses?2048:16),"PRESENTATION_CAMERA_KEY_BOUND");
        int width=poses?11:8;float[][] keys=new float[rows.length()][width];
        for(int i=0;i<keys.length;i++) {
            JSONArray row=rows.getJSONArray(i);require(row.length()==width,"PRESENTATION_CAMERA_KEY_WIDTH");
            for(int j=0;j<width;j++)keys[i][j]=(float)row.getDouble(j);
        }
        return new SolumVfxPresentationCamera(keys,poses);
    }
    private static void applyPresentationCamera(Camera camera,SolumVfxPresentationCamera plan,float time,float[] scratch) {
        plan.sample(time,scratch);
        if(plan.poses) {
            camera.lookAt(scratch[0],scratch[1],scratch[2],scratch[3],scratch[4],scratch[5],scratch[6],scratch[7],scratch[8]);
            camera.setProjection(scratch[9],WIDTH/(double)HEIGHT,.1,1000,Camera.Fov.VERTICAL);
            return;
        }
        double yaw=Math.toRadians(scratch[3]),pitch=Math.toRadians(scratch[4]),d=scratch[5];
        double x=scratch[0]+d*Math.cos(pitch)*Math.cos(yaw);
        double y=scratch[1]+d*Math.sin(pitch);
        double z=scratch[2]+d*Math.cos(pitch)*Math.sin(yaw);
        camera.lookAt(x,y,z,scratch[0],scratch[1],scratch[2],0,1,0);
        camera.setProjection(scratch[6],WIDTH/(double)HEIGHT,.1,1000,Camera.Fov.VERTICAL);
    }
    private static void runRecordedSource(Engine engine,Renderer renderer,View view,SwapChain swap,
            SolumFilamentVfxBackend backend,Handler readback,File output,GroundQuery query,
            Camera camera,SolumVfxImportedLayerProof[] providers,int diagnosticSun,ReviewReceiver diagnosticReceiver,AssetManager assets,SolumVfxReviewGltfFixture reviewFixture) throws Exception {
        require(providers!=null && providers.length>0,"RECORDED_OWNER_PROVIDERS_MISSING");
        String exposureDiagnostic=System.getenv("SOLUM_VFX_RECORDED_EXPOSURE");
        SolumVfxCompiledRecipe[] recipes=new SolumVfxCompiledRecipe[providers.length];
        SolumFilamentVfxBackend.HeroComponentResources[] components=
            new SolumFilamentVfxBackend.HeroComponentResources[providers.length];
        int[] lastPresentationSourceFrames=new int[providers.length];
        java.util.Arrays.fill(lastPresentationSourceFrames,-1);
        String sequencePath=System.getenv("SOLUM_VFX_PRESENTATION_SEQUENCE");
        SolumVfxPresentationSequence sequence=sequencePath==null?null:new SolumVfxPresentationSequence(sequencePath,providers.length);
        int sourceCount=providers[0].recordedSource.recordedFrameCount();
        int count=sequence==null?sourceCount:sequence.frames;long totalUploadBytes=0;
        String singleFrame=System.getenv("SOLUM_VFX_RECORDED_SINGLE_FRAME");
        java.util.HashSet<Integer> selectedFrames=null;JSONArray selectedFrameReceipt=null;
        int first=0,end=count;
        String resumeFrame=System.getenv("SOLUM_VFX_PRESENTATION_START_FRAME");
        if(resumeFrame!=null) {
            require(sequence!=null&&singleFrame==null&&resumeFrame.matches("[0-9]{1,4}"),"PRESENTATION_RESUME_MODE");
            first=Integer.parseInt(resumeFrame);require(first>=0&&first<count,"PRESENTATION_RESUME_RANGE");
        }
        if(singleFrame!=null) {
            require(singleFrame.matches("[0-9]+(,[0-9]+){0,15}"),"RECORDED_SELECTED_FRAMES_FORMAT_INVALID");
            selectedFrames=new java.util.HashSet<>();selectedFrameReceipt=new JSONArray();int previous=-1;
            for(String value:singleFrame.split(",")) {
                int frame=Integer.parseInt(value)-1;
                require(frame>=0 && frame<count && frame>previous,"RECORDED_SELECTED_FRAMES_ORDER_OR_RANGE_INVALID");
                selectedFrames.add(frame);selectedFrameReceipt.put(frame+1);previous=frame;
            }
            first=Integer.parseInt(singleFrame.split(",")[0])-1;end=previous+1;
        }
        String sourceWindowStart=System.getenv("SOLUM_VFX_SOURCE_WINDOW_START_FRAME");
        if(sourceWindowStart!=null) {
            require(sequence==null&&singleFrame==null&&sourceWindowStart.matches("[0-9]{1,4}"),"SOURCE_WINDOW_MODE_INVALID");
            first=Integer.parseInt(sourceWindowStart);
            require(first>=0&&first<count,"SOURCE_WINDOW_START_OUT_OF_RANGE");
            System.out.println("RECORDED_SOURCE_WINDOW_START_ZERO_BASED="+first+" SNAPSHOT_PLAYBACK_NOT_SIMULATION=YES");
        }
        require(first>=0 && first<count,"RECORDED_SINGLE_FRAME_OUT_OF_SOURCE_RANGE");
        String restValue=System.getenv("SOLUM_VFX_CAPTURE_REST_MS");
        require(restValue==null || restValue.matches("[0-9]{1,4}"),"RECORDED_CAPTURE_REST_FORMAT_INVALID");
        final int captureRestMs=restValue==null?0:Integer.parseInt(restValue);
        require(captureRestMs<=2000,"RECORDED_CAPTURE_REST_LIMIT");
        System.out.println("RECORDED_OFFLINE_CAPTURE=SOURCE_TIME WIDTH="+WIDTH+" HEIGHT="+HEIGHT
            +" WALL_REST_MS="+captureRestMs+" SOURCE_STEPS_DROPPED=0");
        // Certify ALL resource/clock/capacity dependencies before allocating a
        // single component. Failure cannot leave a half-admitted owner video.
        for(int i=0;i<providers.length;i++) {
            SolumVfxRecordedSource source=providers[i].recordedSource;
            require(source!=null,"RECORDED_SOURCE_MISSING");
            if(sequence==null) {
                require(source.recordedFrameCount()==count,"RECORDED_OWNER_CLOCK_COUNT_MISMATCH");
                for(int f=0;f<count;f++)require(source.recordedTimeAt(f)==providers[0].recordedSource.recordedTimeAt(f),"RECORDED_OWNER_SHARED_TIME_MISMATCH");
            }
            SolumVfxRecipeCompiler.Result compiled=new SolumVfxRecipeCompiler().compile(providers[i].recordedRecipe());
            require(compiled.accepted(),"RECORDED_RECIPE_REJECTED:"+compiled.reason);
            recipes[i]=compiled.compiled;
            totalUploadBytes+=SolumFilamentHeroVfxPresenter.Capacity.forRecordedRecipe(recipes[i],source).uploadBytes;
        }
        require(totalUploadBytes<=128L*1024*1024,"RECORDED_OWNER_TOTAL_UPLOAD_BUDGET:"+totalUploadBytes);
        SolumVfxPresentationCamera shot= presentationCamera();float[] shotScratch=shot==null?null:new float[shot.poses?10:7];
        require(sequence==null||(shot!=null&&reviewFixture!=null),"PRESENTATION_SEQUENCE_REQUIRES_SCENE_CAMERA");
        float presentationOffset=Float.parseFloat(System.getenv("SOLUM_VFX_PRESENTATION_TIME_OFFSET")==null?"0":System.getenv("SOLUM_VFX_PRESENTATION_TIME_OFFSET"));
        require(Float.isFinite(presentationOffset)&&presentationOffset>=0&&presentationOffset<=50,"PRESENTATION_TIME_OFFSET_BOUND");
        float[][] presentationSegments=null;
        String segmentPath=System.getenv("SOLUM_VFX_PRESENTATION_SEGMENTS");
        if(segmentPath!=null) {
            require(shot!=null&&reviewFixture!=null,"PRESENTATION_SEGMENTS_REQUIRE_SCENE_CAMERA");
            File file=new File(segmentPath);require(file.length()>0&&file.length()<8192,"PRESENTATION_SEGMENT_FILE_BOUND");
            JSONObject edit=new JSONObject(new String(Files.readAllBytes(file.toPath()),StandardCharsets.UTF_8));
            require("solum.presentation-excerpts/v1".equals(edit.getString("schema")),"PRESENTATION_SEGMENT_SCHEMA");
            JSONArray segments=edit.getJSONArray("segments");require(segments.length()>0&&segments.length()<=16,"PRESENTATION_SEGMENT_COUNT");
            presentationSegments=new float[segments.length()][2];
            for(int n=0;n<segments.length();n++) {
                JSONArray row=segments.getJSONArray(n);require(row.length()==2,"PRESENTATION_SEGMENT_LAYOUT");
                float start=(float)row.getDouble(0),finish=(float)row.getDouble(1);
                require(Float.isFinite(start)&&Float.isFinite(finish)&&start>=0&&finish>start&&finish<=50,"PRESENTATION_SEGMENT_RANGE");
                presentationSegments[n][0]=start;presentationSegments[n][1]=finish;
            }
            presentationOffset=presentationSegments[0][0];
        }
        if(reviewFixture!=null)reviewFixture.sample(presentationOffset);
        String presentationInterval=System.getenv("SOLUM_VFX_PRESENTATION_CAPTURE_SECONDS");
        if(presentationInterval!=null&&sequence==null) {
            require(shot!=null && singleFrame==null,"PRESENTATION_INTERVAL_REQUIRES_SEQUENTIAL_CAMERA");
            double seconds=Double.parseDouble(presentationInterval);
            require(Double.isFinite(seconds)&&seconds>0&&seconds<=10,"PRESENTATION_INTERVAL_BOUND");
            end=0;
            while(end<count && providers[0].recordedSource.recordedTimeAt(end)<seconds)end++;
            require(end>=2,"PRESENTATION_INTERVAL_TOO_SHORT");
        }
        // Isolated recording probe; same range for SOURCE and Reel, no scene edits.
        String reelFrameLimit=System.getenv("SOLUM_REEL_PROBE_FRAMES");
        if(reelFrameLimit!=null) {
            require(selectedFrames==null&&reelFrameLimit.matches("[0-9]{1,4}"),"REEL_RANGE_MODE");
            int limit=Integer.parseInt(reelFrameLimit);
            require(limit>=2&&limit<=3000,"REEL_RECORDING_FRAME_BOUND");
            end=Math.min(end,first+limit);
        }
        if(shot!=null)applyPresentationCamera(camera,shot,presentationOffset,shotScratch);
        System.out.println("RECORDED_OWNER_PREFLIGHT=PASS INSTANCES="+providers.length+" FRAMES="+count
            +" UPLOAD_RING_BYTES="+totalUploadBytes+" LIMIT_BYTES="+(128L*1024*1024));
        File controls=new File(output.getParentFile(),"recorded_controls");
        view.setSolumSourceDistortion(null,0);
        if(meadowCore!=null) {
            // Core warm-up used the stage camera. Complete accepted current
            // cloud/main submissions after the final review-camera change
            // before measuring background stability. No particles exist yet.
            for(int warm=0;warm<64;warm++)renderOnly(engine,renderer,view,swap,-64+warm);
            System.out.println("MEADOW_FINAL_CAMERA_WARMUP=64 PARTICLE_OWNERS=0"
                +" BACKGROUND_STABILITY_GATE=UNCHANGED_ZERO");
        }
        int[] baseline=renderAndCapture(engine,renderer,view,swap,readback,controls,0);
        // Reject a noisy background BEFORE allocating or replaying any particle
        // owner. Do not weaken the same threshold used by source restoration.
        int[] stableBackground=renderAndCapture(engine,renderer,view,swap,readback,controls,2);
        int backgroundChanged=changedPixels(baseline,stableBackground);
        // Temporal reconstruction can still cross a final 8-bit quantization
        // boundary after warm-up. Wait for an observed exact fixed point,
        // never accept a nonzero difference or weaken the restoration gate.
        int backgroundSettleFrames=0;
        while(meadowCore!=null && backgroundChanged!=0 && backgroundSettleFrames<8) {
            baseline=stableBackground;
            stableBackground=renderAndCapture(engine,renderer,view,swap,readback,controls,2);
            backgroundChanged=changedPixels(baseline,stableBackground);
            backgroundSettleFrames++;
            System.out.println("MEADOW_BACKGROUND_SETTLE_FRAME="+backgroundSettleFrames
                +" CHANGED_PIXELS="+backgroundChanged+" LIMIT=8 PARTICLE_OWNERS=0");
        }
        if(backgroundSettleFrames>0 && backgroundChanged==0)
            writeCapturePng(controls,0,baseline);
        System.out.println("RECORDED_BACKGROUND_STABILITY_CHANGED_PIXELS="+backgroundChanged
            +" OWNER=RecordedOwnerProof PARTICLE_OWNERS=0");
        require(backgroundChanged==0,"RECORDED_BACKGROUND_NOT_STABLE:"+backgroundChanged);
        // Source material ABI is fixed at component allocation. The legacy
        // shared-event hero has a different vertex stream and cannot admit
        // recorded source shaders merely because their recipe compiles.
        float[] forward=camera.getForwardVector(null),up=camera.getUpVector(null),position=camera.getPosition(null);
        double[] projection=camera.getProjectionMatrix(null);
        final float initialTanHalfHorizontalFov=(float)(1.0/projection[0]);
        require(Float.isFinite(initialTanHalfHorizontalFov)&&initialTanHalfHorizontalFov>0,"RECORDED_CAMERA_PROJECTION_INVALID");
        String placement=System.getenv("SOLUM_VFX_PRESENTATION_ORIGIN");float[] origin={0,0,0};
        if(placement!=null){String[] xyz=placement.split(",");require(xyz.length==3,"PRESENTATION_ORIGIN_LAYOUT");for(int j=0;j<3;j++){origin[j]=Float.parseFloat(xyz[j]);require(Float.isFinite(origin[j])&&Math.abs(origin[j])<=100,"PRESENTATION_ORIGIN_BOUND");}}
        SolumVfxSpacePose pose=SolumVfxSpacePose.identity("recorded_source_capture_origin",1,origin[0],origin[1],origin[2]);
        SolumVfxSpaceBindings bindings=new SolumVfxSpaceBindings(pose,pose,pose);
        int visible=0,peakChanged=0,peakFrame=0,lastChangedFrame=-1;JSONArray executions=new JSONArray();
        int[] componentVisible=new int[providers.length];
        // Recorded interval, not an invented emitter lifetime or loop/retrigger.
        float previousTime=0;
        SolumVfxRecordedComponentProof sourceComponents=null;
        JSONObject sourceComponentReceipt=null;
        int sourceComponentDeltaPixels=-1;
        JSONArray sourceComponentAudits=new JSONArray();
        SolumReelRecorder reel=null;
        final String rawPipe=System.getenv("SOLUM_REEL_RAW_PIPE");
        try {
        for(int i=0;i<providers.length;i++) {
            components[i]=backend.createHeroComponent(recipes[i],providers[i],providers[i].recordedSource);
            components[i].bindRecordedPlayback();
            if(placement!=null&&sequence==null) {
                for(SolumVfxSystem.Layer layer:recipes[i].system.layers)
                    require(layer.space==SolumVfxSystem.Space.ENTITY&&layer.renderer==SolumVfxSystem.RendererType.SPRITE,"PRESENTATION_PLACEMENT_REQUIRES_LOCAL_SPRITE_COMPONENT");
                require(!providers[i].recordedSource.hasRecordedComponentPose(),"PRESENTATION_CAPTURED_OWNER_REQUIRES_EXPLICIT_PARENT_COMPOSITION");
            }
            // Cold resource registration only: retire original atlas uploads
            // before allocating the next component, not a frame-loop sync.
            engine.flushAndWait();
        }
        sourceComponents=sequence==null?SolumVfxRecordedComponentProof.open(engine,view.getScene(),assets,backend,camera,providers[0],count,WIDTH):null;
        if(sourceComponents!=null)engine.flushAndWait(); // cold texture/volume preparation only
        if(rawPipe!=null) {
            require(reelFrameLimit!=null&&selectedFrames==null,
                "REEL_RAW_REQUIRES_BOUNDED_SEQUENTIAL_CAPTURE");
            require(meadowCore==null||"1".equals(System.getenv("SOLUM_REEL_CANONICAL_ENV")),
                "REEL_RAW_CANONICAL_ENV_REQUIRES_EXPLICIT_ADMISSION");
            require(!"1".equals(System.getenv("SOLUM_REEL_PROBE"))&&captureRestMs>=100,
                "REEL_RAW_EXCLUSIVE_TRANSPORT_AND_PACING");
            reelRaw=new SolumReelRawRecorder(new File(rawPipe),WIDTH,HEIGHT,first,end);
            reelRawDirectory=output;
        }
        if("1".equals(System.getenv("SOLUM_REEL_PROBE"))) {
            require(reelFrameLimit!=null&&selectedFrames==null&&meadowCore==null,
                "REEL_REQUIRES_BOUNDED_NON_MEADOW_SEQUENTIAL_PROBE");
            require(captureRestMs>=100,"REEL_INITIAL_PACING_MINIMUM_100MS");
            reel=new SolumReelRecorder(engine,output.getParentFile(),WIDTH,HEIGHT,first,end);
        }
        long recordingLoopStart=System.nanoTime();
        for(int index=first;index<end;index++) {
            if(selectedFrames!=null && !selectedFrames.contains(index))continue;
            final float timelineTime=sequence==null?(float)providers[0].recordedSource.recordedTimeAt(index):index/60f;
            float[] cue=sequence==null?null:sequence.cue(timelineTime);
            int activeSource=cue==null?-1:(int)cue[2];
            int activeSourceFrame=cue==null?0:SolumVfxPresentationSequence.sourceFrame(providers[activeSource].recordedSource,cue[3]+timelineTime-cue[0]);
            final float time=sequence==null?timelineTime:cue==null?0:(float)providers[activeSource].recordedSource.recordedTimeAt(activeSourceFrame);
            float presentationTime=timelineTime+presentationOffset;
            if(presentationSegments!=null) {
                float remaining=time;
                for(int n=0;n<presentationSegments.length;n++) {
                    float length=presentationSegments[n][1]-presentationSegments[n][0];
                    if(remaining<length||n==presentationSegments.length-1){presentationTime=presentationSegments[n][0]+Math.min(remaining,length);break;}
                    remaining-=length;
                }
            }
            if(reviewFixture!=null)reviewFixture.sample(presentationTime);
            if(shot!=null) {
                applyPresentationCamera(camera,shot,presentationTime,shotScratch);
                if(sequence!=null&&cue!=null&&cue[7]!=0) {
                    shotScratch[2]+=cue[7];shotScratch[5]+=cue[7];
                    camera.lookAt(shotScratch[0],shotScratch[1],shotScratch[2],shotScratch[3],shotScratch[4],shotScratch[5],shotScratch[6],shotScratch[7],shotScratch[8]);
                }
                camera.getForwardVector(forward);camera.getUpVector(up);camera.getPosition(position);
                camera.getProjectionMatrix(projection);
            }
            final float tanHalfHorizontalFov=shot==null?initialTanHalfHorizontalFov:(float)(1.0/projection[0]);
            for(int p=0;p<providers.length;p++)providers[p].recordedSource.selectRecordedFrame(index+1,sequence==null?index:p==activeSource?activeSourceFrame:0);
            if(sequence!=null&&activeSource>=0&&activeSourceFrame<lastPresentationSourceFrames[activeSource]) {
                // A replay cut is a NEW instance, never backwards evolution of
                // a live recorded particle owner. Keep runtime monotonic guards.
                components[activeSource].close();
                components[activeSource]=null;
                providers[activeSource].detachReleasedReplayOwner();
                components[activeSource]=backend.createHeroComponent(recipes[activeSource],providers[activeSource],providers[activeSource].recordedSource);
                components[activeSource].bindRecordedPlayback();
                System.out.println("PRESENTATION_REPLAY_NEW_INSTANCE FRAME="+index+" SOURCE="+activeSource+" OLD_STEP="+lastPresentationSourceFrames[activeSource]+" NEW_STEP="+activeSourceFrame);
            }
            SolumVfxParameterSource.Resolver world=(id,missing)->{
                if(SolumVfxFrameContext.SOURCE_GAME_TIME.equals(id)||SolumVfxFrameContext.SOURCE_REAL_TIME.equals(id))return time;
                if("Engine.CameraUp.X".equals(id))return up[0];
                if("Engine.CameraUp.Y".equals(id))return up[1];
                if("Engine.CameraUp.Z".equals(id))return up[2];
                if("Engine.View.InvWidth".equals(id))return 1f/WIDTH;
                if("Engine.View.TanHalfHorizontalFov".equals(id))return tanHalfHorizontalFov;
                if(id.startsWith("Engine.SourceWorldOrigin."))return 0;
                return missing;
            };
            backend.beginFrame(new SolumVfxFrameContext(index+1,Math.max(0,time-previousTime),true,query,
                position[0],position[1],position[2],forward[0],forward[1],forward[2],0,0,0,world));
            previousTime=time;
            JSONArray instanceRows=new JSONArray();boolean anyVisible=false;
            for(int i=0;i<components.length;i++) {
                boolean enabled=sequence==null?presentationSegments==null:i==activeSource;
                float px=cue==null?origin[0]:cue[4],py=cue==null?origin[1]:cue[5],pz=cue==null?origin[2]:cue[6];
                SolumVfxSpacePose placedPose=sequence==null?pose:SolumVfxSpacePose.identity("presentation_fixture",index+1,px,py,pz);
                SolumVfxSpaceBindings placedBindings=sequence==null?bindings:new SolumVfxSpaceBindings(placedPose,placedPose,placedPose);
                SolumVfxDispatchResult result=components[i].dispatch(new SolumVfxHeroRequest(recipes[i],
                    enabled,13000+i,"RECORDED_SOURCE",px,py,pz,0,1,0,null,0,placedBindings));
                if(sequence!=null&&enabled)lastPresentationSourceFrames[i]=activeSourceFrame;
                if(result.hasVisibleDraw()){componentVisible[i]++;anyVisible=true;}
                if(singleFrame!=null || index%30==0 || index==count-1)instanceRows.put(new JSONObject()
                    .put("instance_id",providers[i].recordedSource.componentInstance)
                    .put("source_asset",providers[i].recordedSource.system)
                    .put("status",result.status).put("draw_calls",result.drawCalls));
            }
            backend.endFrame();
            if(sourceComponents!=null)sourceComponents.select(index,providers[0].recordedSource.recordedTimeAt(index));
            if(anyVisible)visible++;
            int[] currentPixels;
            if(reel!=null&&!reel.sample(index)) {
                renderOnly(engine,renderer,view,reel.swap,index);
                currentPixels=new int[0]; // Not measured, never a fabricated pixel receipt.
            } else currentPixels=renderAndCapture(engine,renderer,view,reel==null?swap:reel.swap,readback,output,index);
            if(reel!=null)reel.submitted(index);
            if(sourceComponents!=null && singleFrame!=null) {
                File componentControls=new File(output.getParentFile(),"recorded_component_controls/"+(index+1));
                JSONArray individualDeltas=new JSONArray();
                try {
                    sourceComponents.setDiagnosticVisible(false);
                    int[] without=renderAndCapture(engine,renderer,view,swap,readback,
                        componentControls,0);
                    sourceComponentDeltaPixels=changedPixels(currentPixels,without);
                    for(int member=0;member<sourceComponents.componentCount();member++) {
                        sourceComponents.setDiagnosticMemberOnly(member);
                        int[] individual=renderAndCapture(engine,renderer,view,swap,readback,componentControls,member+2);
                        individualDeltas.put(changedPixels(without,individual));
                    }
                } finally {sourceComponents.setDiagnosticVisible(true);}
                int[] reenabled=renderAndCapture(engine,renderer,view,swap,readback,
                    componentControls,1);
                require(changedPixels(currentPixels,reenabled)==0,"RECORDED_COMPONENT_REENABLE_CHANGED_PIXELS");
                System.out.println("RECORDED_SOURCE_COMPONENT_AB_DELTA_PIXELS="+sourceComponentDeltaPixels
                    +" PARTICLE_STATE_UNCHANGED=YES RESTORE_COMPONENT_WRITES=PASS");
                sourceComponentAudits.put(new JSONObject().put("source_frame",index+1)
                    .put("all_delta_pixels",sourceComponentDeltaPixels).put("individual_delta_pixels",individualDeltas));
            }
            if ("1".equals(System.getenv("SOLUM_VFX_RECORDED_LAYER_AUDIT"))) {
                require(singleFrame!=null,"LAYER_AUDIT_REQUIRES_SINGLE_FRAME");
                String filters=System.getenv("SOLUM_VFX_RECORDED_LAYER_FILTERS");
                require(filters!=null && filters.length()<2048,"LAYER_AUDIT_FILTERS_REQUIRED");
                String[] selections=filters.split(";");
                require(selections.length>0 && selections.length<=6,"LAYER_AUDIT_CAPTURE_BUDGET");
                File isolated=new File(output.getParentFile(),"isolated_layers");
                boolean lightAudit="1".equals(System.getenv("SOLUM_VFX_SCENE_LIGHT_AUDIT"));
                boolean receiverAudit="1".equals(System.getenv("SOLUM_VFX_SCENE_RECEIVER_AUDIT"));
                require(!receiverAudit || diagnosticReceiver!=null,"SCENE_RECEIVER_AUDIT_REQUIRES_OWNED_RECEIVER");
                require(!lightAudit || diagnosticSun!=0,"SCENE_LIGHT_AUDIT_REQUIRES_OWNED_LIGHT");
                float auditLux=SolumVfxDiagnosticLight.intensity(System.getenv("SOLUM_VFX_REVIEW_SCENE_LIGHT_LUX"));
                try {
                    for(int selection=0;selection<selections.length;selection++) {
                        java.util.regex.Pattern pattern=java.util.regex.Pattern.compile(selections[selection]);
                        int writes=0;
                        for(SolumVfxImportedLayerProof provider:providers)
                            writes+=provider.diagnosticLayerWrites(pattern);
                        require(writes>0,"LAYER_AUDIT_PATTERN_NO_MATERIAL_MATCH:"+selections[selection]);
                        int[] isolatedPixels=renderAndCapture(engine,renderer,view,swap,readback,isolated,selection);
                        System.out.println("RECORDED_LAYER_WRITE_AUDIT FRAME="+index
                            +" FILTER="+selections[selection]+" ENABLED_MATERIAL_WRITES="+writes
                            +" CHANGED_PIXELS="+changedPixels(baseline,isolatedPixels)
                            +" COMMANDS=STILL_ADMITTED_NOT_OPTIMIZATION");
                        if(lightAudit) {
                            int lightInstance=engine.getLightManager().getInstance(diagnosticSun);
                            try {
                                engine.getLightManager().setIntensity(lightInstance,0);
                                int[] darkPixels=renderAndCapture(engine,renderer,view,swap,readback,
                                    new File(output.getParentFile(),"isolated_no_scene_light"),selection);
                                System.out.println("RECORDED_SCENE_LIGHT_AUDIT FRAME="+index
                                    +" FILTER="+selections[selection]+" LIGHT_ON_LUX="+auditLux
                                    +" OFF_PIXELS="+changedPixels(baseline,darkPixels)
                                    +" ON_PIXELS="+changedPixels(baseline,isolatedPixels)
                                    +" LIGHT_DELTA_PIXELS="+changedPixels(darkPixels,isolatedPixels)
                                    +" PARTICLES_AND_MATERIALS_UNCHANGED=YES");
                            } finally {
                                engine.getLightManager().setIntensity(lightInstance,auditLux);
                            }
                        }
                        if(receiverAudit) {
                            Scene diagnosticScene=view.getScene();
                            try {
                                diagnosticScene.remove(diagnosticReceiver.entity);
                                diagnosticScene.remove(diagnosticReceiver.targetEntity);
                                int[] noReceiver=renderAndCapture(engine,renderer,view,swap,readback,
                                    new File(output.getParentFile(),"isolated_no_receiver"),selection);
                                System.out.println("RECORDED_SCENE_RECEIVER_AUDIT FRAME="+index
                                    +" FILTER="+selections[selection]
                                    +" PIXEL_DELTA="+changedPixels(noReceiver,isolatedPixels)
                                    +" PARTICLES_MATERIALS_CAMERA_LIGHT_UNCHANGED=YES"
                                    +" RECEIVER_AND_BACKGROUND_CHANGED=YES NOT_AUTHOR_SCENE_PARITY");
                            } finally {
                                diagnosticScene.addEntity(diagnosticReceiver.entity);
                                diagnosticScene.addEntity(diagnosticReceiver.targetEntity);
                            }
                        }
                    }
                } finally {
                    for(SolumVfxImportedLayerProof provider:providers)provider.diagnosticLayerWrites(null);
                }
                int[] restoredWrites=renderAndCapture(engine,renderer,view,swap,readback,isolated,selections.length);
                int writeRestoreError=changedPixels(currentPixels,restoredWrites);
                require(writeRestoreError==0,"LAYER_AUDIT_WRITE_RESTORE_MISMATCH:"+writeRestoreError);
                System.out.println("RECORDED_LAYER_WRITE_RESTORE=PASS CHANGED_PIXELS="+writeRestoreError);
            }
            int changed=currentPixels.length==0?0:changedPixels(baseline,currentPixels);
            if(changed>0)lastChangedFrame=index;
            if(changed>peakChanged) {peakChanged=changed;peakFrame=index;}
            if(singleFrame!=null || index%30==0 || index==count-1) {
                JSONObject row=new JSONObject().put("frame",index).put("time",time).put("instances",instanceRows)
                    .put("distortion_receipt",new JSONArray(providers[0].distortionReceipt()))
                    .put("presentation_camera_position",new JSONArray(position));
                executions.put(row);System.out.println("RECORDED_SOURCE_FRAME="+row);
            }
            // Readback has completed; sleep cannot race the upload ring or
            // advance source time. Never use wall-clock elapsed as VFX delta.
            if(captureRestMs>0)Thread.sleep(captureRestMs);
        }
        if(sourceComponents!=null)sourceComponentReceipt=sourceComponents.receipt();
        require(visible>0,"RECORDED_SOURCE_NO_DRAW");
        if(reel!=null)reel.finish();
        if(reelRaw!=null)reelRaw.finish();
        System.out.println("RECORDING_LOOP_WALL_MS="+(System.nanoTime()-recordingLoopStart)/1_000_000L
            +" TRANSPORT="+(reelRaw!=null?"REEL_RAW_RGBA":reel==null?"SOURCE_PNG":"REEL_SURFACE")+" FRAMES="+(end-first));
        } catch (Exception | Error failure) {
            System.err.println("OWNER=RecordedOwnerProof REASON_CODE=OWNER_EXECUTION_FAILED INPUT_STATE=FULL_SOURCE_OWNER"
                +" EXPECTED=CAPTURE_AND_RESTORE ACTUAL="+failure+" ACTION_TAKEN=RELEASE_OWNED_COMPONENTS");
            failure.printStackTrace(System.err);System.err.flush();
            throw failure;
        } finally {
            if(reelRaw!=null) {
                try {reelRaw.close();} catch(Exception closeFailure) {
                    System.err.println("OWNER=ReelRawRecorder REASON_CODE=CLOSE_FAILURE ACTUAL="+closeFailure
                        +" ACTION_TAKEN=CONTINUE_RELEASE_OF_RENDER_OWNERS");
                }
                reelRaw=null;reelRawDirectory=null;
            }
            if(reel!=null)reel.close();
            if(sourceComponents!=null)sourceComponents.close();
            for(int i=components.length-1;i>=0;i--)if(components[i]!=null) {
                components[i].deactivate("RECORDED_SOURCE_FINITE_INTERVAL_COMPLETE");components[i].close();
            }
        }
        view.setSolumSourceDistortion(null,0);
        if(reviewFixture!=null)reviewFixture.sample(presentationOffset);
        if(shot!=null)applyPresentationCamera(camera,shot,presentationOffset,shotScratch);
        int[] restored=renderAndCapture(engine,renderer,view,swap,readback,controls,1);
        int restoreChanged=changedPixels(baseline,restored);
        require(peakChanged>0,"RECORDED_SOURCE_NO_CHANGED_PIXELS");
        require(restoreChanged==0,"RECORDED_SOURCE_RESTORE_CHANGED_PIXELS:"+restoreChanged);
        JSONObject receipt=new JSONObject().put("mode",sequence!=null?"NATIVE_SCENE_PRESENTATION_RECORDED_FIXTURES_NOT_SOURCE_CHOREOGRAPHY_PARITY":presentationSegments==null?"RECORDED_SOURCE_RENDER":"NATIVE_SCENE_EXCERPTS_SOURCE_PARTICLE_FIXTURE_NOT_CHOREOGRAPHY_PARITY")
            .put("presentation_sequence",sequencePath==null?JSONObject.NULL:sequencePath)
            .put("presentation_segments",segmentPath==null?JSONObject.NULL:segmentPath)
            .put("source_components",sourceComponentReceipt==null?JSONObject.NULL:sourceComponentReceipt)
            .put("source_component_ab_delta_pixels",sourceComponentDeltaPixels)
            .put("source_component_audits",sourceComponentAudits)
            .put("native_admission_trace_requested","1".equals(System.getenv("SOLUM_VFX_LAYER_RECEIPTS")))
            .put("native_material_trace_requested","1".equals(System.getenv("SOLUM_VFX_NATIVE_MATERIAL_RECEIPTS")))
            .put("owner_instances",providers.length).put("component_visible_frames",new JSONArray(componentVisible))
            .put("upload_ring_bytes",totalUploadBytes).put("rendered_frames",selectedFrames==null?end-first:selectedFrames.size()).put("visible_frames",visible)
            .put("source_recorded_steps",count)
            .put("source_interval_complete",sequence==null&&first==0&&end==count&&selectedFrames==null)
            .put("presentation_interval_seconds",presentationInterval==null?JSONObject.NULL:Double.parseDouble(presentationInterval))
            .put("capture_wall_rest_ms",captureRestMs)
            .put("recording_transport",rawPipe!=null?"REEL_RAW_RGBA":reel==null?"SOURCE_PNG":"REEL_PROBE_HARDWARE_SURFACE")
            .put("pixel_measurement_scope",rawPipe!=null||reel!=null?"FIRST_MIDDLE_LAST_ONLY":"ALL_RENDERED_FRAMES")
            .put("capture_width",WIDTH).put("capture_height",HEIGHT)
            .put("capture_raster_policy",WIDTH==512?"SOURCE_512":"HIGHER_RASTER_PRESENTATION_NOT_PIXEL_PARITY")
            .put("source_selected_frames",selectedFrameReceipt==null?JSONObject.NULL:selectedFrameReceipt)
            .put("frames",executions)
            .put("peak_changed_pixels",peakChanged).put("peak_frame",peakFrame)
            .put("pixel_difference_authority",shot==null?"STATIC_CAMERA_PARTICLE_DIFFERENCE":"MOVING_CAMERA_BACKGROUND_INCLUDED_NOT_PARTICLE_VISIBILITY_PROOF")
            .put("last_changed_pixel_frame",lastChangedFrame)
            .put("restore_changed_pixels",restoreChanged).put("restore_matches_source",restoreChanged==0)
            .put("receiver_floor_only","1".equals(System.getenv("SOLUM_VFX_REVIEW_FLOOR_ONLY")))
            .put("receiver_style","GRAPHITE".equals(System.getenv("SOLUM_VFX_REVIEW_FLOOR_STYLE"))?"GRAPHITE":"LEGACY")
            .put("camera_mode",shot!=null?"PRESENTATION_SCRIPT_NOT_SOURCE_MATCHED":"WIDE".equals(System.getenv("SOLUM_VFX_RECORDED_VIEW"))
                ?"WIDE_PRESENTATION_NOT_MATCHED":"SOURCE_MATCHED")
            .put("camera_position_solum_m",new JSONArray(position))
            .put("camera_exposure",new JSONObject()
                .put("aperture",camera.getAperture()).put("shutter_seconds",camera.getShutterSpeed())
                .put("iso",camera.getSensitivity())
                .put("policy",meadowCore!=null?"MEADOW_CANONICAL_APK_FIRST_RUN"
                    :exposureDiagnostic==null?"LEGACY_PHYSICAL_CAMERA_DEFAULT_UNMATCHED":"NEUTRAL_DIAGNOSTIC_NOT_UE_PARITY")
                .put("filament_factor",camera.getSensitivity()*camera.getShutterSpeed()
                    /(120.0*camera.getAperture()*camera.getAperture()))
                .put("ue_capture_absolute_exposure","NOT_CAPTURED_UNKNOWN"))
            .put("editable_niagara_parity",false).put("visual_verdict","USER_GATE_PENDING");
        if(meadowCore!=null)receipt.put("meadow_environment",new JSONObject()
            .put("time",System.getenv("SOLUM_VFX_MEADOW_TIME"))
            .put("accepted_capture_frames",meadowCaptureFrames)
            .put("cloud_before_main_owner","SolumFilamentEnvironmentAdapter")
            .put("adapter_status",meadowCore.getEnvironmentAdapter().getStatus())
            .put("output_status",meadowCore.getEnvironmentOutputStatus())
            .put("cloud_freshness",new JSONObject(meadowCore.getEnvironmentAdapter().finishCloudFreshnessTelemetry()))
            .put("frame_context",meadowCore.captureFrameContext("VFX_MEADOW_CAPTURE",
                "MEADOW_"+System.getenv("SOLUM_VFX_MEADOW_TIME"),1.0f,System.nanoTime()).toJson()));
        Files.write(new File(output.getParentFile(),"recorded_render_receipt.json").toPath(),receipt.toString(2).getBytes(StandardCharsets.UTF_8));
    }

    /** Reference-only resource substitution; canonical runtime and presenter stay data-driven. */
    private static SolumVfxRecipe indexedReferenceWhirlwind() {
        SolumVfxRecipe base = SolumVfxRecipe.fireWhirlwind();
        // Donor authority contains exactly three mesh emitters and one sprite emitter.  The
        // canonical SOLUM preset also owns an authored light, but inheriting it here falsified
        // the Niagara proof, so reference lowering deliberately excludes every LIGHT layer.
        SolumVfxSystem.Layer[] layers = new SolumVfxSystem.Layer[4];
        int outputIndex = 0;
        for (SolumVfxSystem.Layer source : base.system.layers) {
            if (source.renderer == SolumVfxSystem.RendererType.LIGHT) continue;
            boolean meshLayer = source.renderer == SolumVfxSystem.RendererType.MESH;
            boolean dark = "whirlwind_dark".equals(source.id);
            boolean fireB = "whirlwind_fire_b".equals(source.id);
            boolean sparks = "whirlwind_sparks".equals(source.id);
            String mesh = !meshLayer ? source.meshResourceId : dark
                ? "reference_only.donor.slash_plane_mesh_v2"
                : "1".equals(System.getenv("SOLUM_VFX_IMPORTED_WIP"))
                    ? "reference_only.donor.whirlwind_mesh_v3"
                    : "reference_only.donor.whirlwind_mesh_v2";
            SolumVfxSystem.MaterialDefinition material = source.material;
            SolumVfxSystem.SpawnShape spawnShape = source.spawnShape;
            SolumVfxSystem.RendererType renderer = source.renderer;
            int budget = source.budget;
            SolumVfxParameterSource lifetime = source.lifetime;
            SolumVfxParameterSource spawnRadius = source.spawnRadius;
            SolumVfxParameterSource size = source.size;
            SolumVfxSystem.Module[] modules = source.modules;
            String mask = source.maskResourceId;
            if (meshLayer && !dark) {
                // Decoded Niagara truth: both fire emitters spawn the complete curved mesh at
                // the system origin. The mesh itself owns the silhouette; no invented ring,
                // rise or vortex transform is applied around it.
                material = source.material
                    .withTextureResource("reference_only.donor.noise008", 1, 1)
                    .withSource("opacity", SolumVfxParameterSource.constant(1.0f))
                    .withSource("dissolve", SolumVfxParameterSource.constant(0.0f))
                    .withContract(SolumVfxSystem.AtlasPlayback.STATIC,
                        "reference_only.donor.noise001.mask",
                        1.0f, 2.0f, 0.0f, 0.0f, false)
                    .withMaterialFeatures(SolumVfxSystem.MaterialFeatureSet.of(
                        "none", "none", "none", "none",
                        "reference_only.donor.noise001",
                        0.0f, 0.0f, 0.0f, 0.0f, 0.30f, -1.0f, 0.10f));
                spawnShape = SolumVfxSystem.SpawnShape.POINT;
                lifetime = SolumVfxParameterSource.constant(0.8f);
                spawnRadius = SolumVfxParameterSource.constant(0.0f);
                float donorSize = source.size.a();
                size = SolumVfxParameterSource.randomRange(
                    donorSize * 0.72f, donorSize * 1.18f);
                modules = new SolumVfxSystem.Module[] {
                    SolumVfxSystem.Module.scalar("donor_spawn_rate",
                        SolumVfxSystem.ModuleType.SPAWN_RATE,
                        SolumVfxParameterSource.constant(3.0f)),
                    // UE [0,0,20] cm -> SOLUM (Y,Z,-X)*.01 = [0,.20,0] m.
                    SolumVfxSystem.Module.vector("donor_system_offset",
                        SolumVfxSystem.ModuleType.POSITION_OFFSET,
                        SolumVfxParameterSource.constant(0.0f),
                        SolumVfxParameterSource.constant(0.20f),
                        SolumVfxParameterSource.constant(0.0f)),
                    SolumVfxSystem.Module.scalar("donor_initial_orientation",
                        SolumVfxSystem.ModuleType.MESH_INITIAL_ROTATION,
                        SolumVfxParameterSource.constant(fireB ? (float)Math.PI : 0.0f)),
                    SolumVfxSystem.Module.scalar("donor_scale",
                        SolumVfxSystem.ModuleType.SCALE_OVER_LIFETIME,
                        SolumVfxParameterSource.curve(0.50f, 0.67f, 0.84f, 1.0f)),
                    SolumVfxSystem.Module.scalar("donor_alpha",
                        SolumVfxSystem.ModuleType.OPACITY_OVER_LIFETIME,
                        donorFireAlphaCurve())
                };
                mask = "reference_only.donor.noise008.mask";
            } else if (meshLayer) {
                // Dark slash is a different plane/material emitter. UE +X at 350 cm/s maps to
                // SOLUM/Filament (Y,Z,-X)*.01 = (0,0,-3.5) m/s; keep the source drag exact.
                material = source.material
                    .withTextureResource("reference_only.donor.slash002", 1, 1)
                    .withSource("opacity", SolumVfxParameterSource.constant(1.0f))
                    .withSource("dissolve", SolumVfxParameterSource.constant(0.0f))
                    .withContract(SolumVfxSystem.AtlasPlayback.STATIC,
                        "reference_only.donor.noise001.mask",
                        1.0f, 1.0f, 0.0f, 0.0f, false)
                    .withMaterialFeatures(SolumVfxSystem.MaterialFeatureSet.of(
                        "none", "none", "reference_only.donor.curve_dirt", "none",
                        "reference_only.donor.noise001",
                        0.0f, 0.0f, 0.62f, 0.0f, 0.16f, -0.35f, 0.10f));
                spawnShape = SolumVfxSystem.SpawnShape.POINT;
                lifetime = SolumVfxParameterSource.constant(0.6f);
                spawnRadius = SolumVfxParameterSource.constant(0.0f);
                size = SolumVfxParameterSource.randomRange(
                    source.size.a() * 0.91f, source.size.a() * 1.09f);
                modules = new SolumVfxSystem.Module[] {
                    SolumVfxSystem.Module.scalar("donor_spawn_rate",
                        SolumVfxSystem.ModuleType.SPAWN_RATE,
                        SolumVfxParameterSource.constant(2.5f)),
                    // UE [-25,0,5] cm -> SOLUM [0,.05,.25] m.
                    SolumVfxSystem.Module.vector("donor_system_offset",
                        SolumVfxSystem.ModuleType.POSITION_OFFSET,
                        SolumVfxParameterSource.constant(0.0f),
                        SolumVfxParameterSource.constant(0.05f),
                        SolumVfxParameterSource.constant(0.25f)),
                    SolumVfxSystem.Module.vector("donor_velocity",
                        SolumVfxSystem.ModuleType.INITIAL_VELOCITY,
                        SolumVfxParameterSource.constant(0.0f),
                        SolumVfxParameterSource.constant(0.0f),
                        SolumVfxParameterSource.constant(-3.5f)),
                    SolumVfxSystem.Module.scalar("donor_drag",
                        SolumVfxSystem.ModuleType.DRAG,
                        SolumVfxParameterSource.constant(8.0f)),
                    SolumVfxSystem.Module.scalar("donor_scale",
                        SolumVfxSystem.ModuleType.SCALE_OVER_LIFETIME,
                        SolumVfxParameterSource.curve(0.95f, 0.966f, 0.983f, 1.0f)),
                    SolumVfxSystem.Module.scalar("donor_alpha",
                        SolumVfxSystem.ModuleType.OPACITY_OVER_LIFETIME,
                        donorDarkAlphaCurve())
                };
                mask = "reference_only.donor.slash002.alpha";
            } else if (sparks) {
                // Exact renderer/resource truth: NiagaraSpriteRenderer, VelocityAligned and
                // MI_Dot_Soft_a / T_dot_soft.  Previous BEAM_LINE + fire atlas made the false
                // radial spokes seen in v12.  The fixed population is the closest current
                // bounded approximation to SpawnRate 20/s * mean lifetime .55s; SpawnRate,
                // VortexVelocity and CurlNoiseForce remain explicit runtime gaps.
                renderer = SolumVfxSystem.RendererType.SPRITE;
                // M_Unlit_FB is BLEND_Translucent.  Keep that contract instead of carrying
                // the approximate preset's additive blend into the soft-density material path.
                material = new SolumVfxSystem.MaterialDefinition(
                    "donor_dot_soft_translucent", 1L,
                    source.material.color,
                    source.material.emissive,
                    donorSparkAlphaCurve(),
                    SolumVfxSystem.BlendMode.ALPHA,
                    SolumVfxSystem.DepthBehavior.TEST_NO_WRITE,
                    "reference_only.donor.dot_soft", 1, 1,
                    SolumVfxParameterSource.constant(0.0f),
                    "reference_only.donor.dot_soft.mask",
                    false, false, false, false, false)
                    .withContract(SolumVfxSystem.AtlasPlayback.STATIC,
                        "reference_only.donor.dot_soft.mask",
                        1.0f, 1.0f, 0.0f, 0.0f, false);
                spawnShape = SolumVfxSystem.SpawnShape.SPHERE;
                budget = 12;
                lifetime = SolumVfxParameterSource.randomRange(0.50f, 0.60f);
                spawnRadius = SolumVfxParameterSource.constant(1.0f);
                // 8-10 cm scalar with [.75,1.4] axes produces the decoded 6-8 x 8-14 cm range.
                size = SolumVfxParameterSource.randomRange(0.08f, 0.10f);
                modules = new SolumVfxSystem.Module[] {
                    SolumVfxSystem.Module.scalar("donor_spawn_rate",
                        SolumVfxSystem.ModuleType.SPAWN_RATE,
                        SolumVfxParameterSource.constant(20.0f)),
                    SolumVfxSystem.Module.scalar("donor_velocity_alignment",
                        SolumVfxSystem.ModuleType.ALIGN_TO_VELOCITY,
                        SolumVfxParameterSource.constant(1.0f)),
                    // This radial seed makes velocity alignment physically observable without
                    // pretending that it implements Niagara's still-missing curl/vortex force.
                    SolumVfxSystem.Module.vector("donor_velocity_seed",
                        SolumVfxSystem.ModuleType.RADIAL_VELOCITY,
                        SolumVfxParameterSource.randomRange(0.55f, 1.0f),
                        SolumVfxParameterSource.randomRange(-0.20f, 0.45f),
                        SolumVfxParameterSource.constant(0.0f)),
                    new SolumVfxSystem.Module("donor_sprite_size",
                        SolumVfxSystem.ModuleType.AXIS_SCALE_OVER_LIFETIME, true,
                        SolumVfxParameterSource.constant(0.0f),
                        SolumVfxParameterSource.constant(0.75f),
                        SolumVfxParameterSource.constant(1.40f),
                        SolumVfxParameterSource.constant(0.0f),
                        SolumVfxSystem.CollisionMode.NONE,
                        SolumVfxSystem.CollisionResponse.KILL),
                    SolumVfxSystem.Module.scalar("donor_alpha",
                        SolumVfxSystem.ModuleType.OPACITY_OVER_LIFETIME,
                        donorSparkAlphaCurve())
                };
                mask = "reference_only.donor.dot_soft.mask";
            }
            if (outputIndex >= layers.length) {
                throw new IllegalStateException("DONOR_EMITTER_COUNT_EXCEEDED_4");
            }
            layers[outputIndex++] = new SolumVfxSystem.Layer(
                source.id, source.revision, source.enabled, source.space, spawnShape,
                renderer, source.surfaceFilter, budget, lifetime,
                spawnRadius, size, material, modules, source.events,
                mesh, mask, source.coverageMode);
        }
        if (outputIndex != layers.length) {
            throw new IllegalStateException("DONOR_EMITTER_COUNT_MISMATCH_" + outputIndex);
        }
        return base.withSystem(base.system.withLayers(layers));
    }

    private static SolumVfxParameterSource donorFireAlphaCurve() {
        return SolumVfxParameterSource.curve(SolumCurveAssetV1.of(
            "donor.reference.fire_alpha", new SolumCurveAssetV1.Key(
                0.0, 0.0, 9.0724811554, 9.0724811554,
                SolumCurveAssetV1.Interpolation.CUBIC),
            new SolumCurveAssetV1.Key(
                0.140767321, 0.984660447, -2.524904966, -2.524904966,
                SolumCurveAssetV1.Interpolation.CUBIC),
            new SolumCurveAssetV1.Key(
                1.0, 0.0, -0.040518202, -0.040518202,
                SolumCurveAssetV1.Interpolation.CUBIC)));
    }

    private static SolumVfxParameterSource donorDarkAlphaCurve() {
        return SolumVfxParameterSource.curve(SolumCurveAssetV1.of(
            "donor.reference.dark_alpha", new SolumCurveAssetV1.Key(
                0.0, 0.0, 9.0724811554, 9.0724811554,
                SolumCurveAssetV1.Interpolation.CUBIC),
            new SolumCurveAssetV1.Key(
                0.140767321, 0.984660447, -0.108979397, -0.108979397,
                SolumCurveAssetV1.Interpolation.CUBIC),
            new SolumCurveAssetV1.Key(
                0.70, 0.95, 0.0, 0.0, SolumCurveAssetV1.Interpolation.LINEAR),
            new SolumCurveAssetV1.Key(
                1.0, 0.0, -0.040518202, -0.040518202,
                SolumCurveAssetV1.Interpolation.CUBIC)));
    }

    private static SolumVfxParameterSource donorSparkAlphaCurve() {
        return SolumVfxParameterSource.curve(0.0f, 1.0f, 0.72f, 0.0f);
    }

    private static int importedProofFrameCount(float destroySeconds) {
        String requested = System.getenv("SOLUM_VFX_IMPORTED_CAPTURE_FRAMES");
        int count = requested == null ? (Float.isFinite(destroySeconds) ? 100 : 30)
            : Integer.parseInt(requested);
        require(count >= 2 && count <= 240, "IMPORTED_CAPTURE_FRAME_COUNT_UNBOUNDED");
        return count;
    }

    private static void runT03(Engine engine, Renderer renderer, View view, SwapChain swap,
            SolumFilamentVfxBackend backend, Handler readback, File output, AssetManager assets,
            Scene scene)
            throws Exception {
        view.setDithering(View.Dithering.NONE);
        SolumVfxMeshTemplate mesh = SolumVfxMeshTemplate.load(assets,
            SolumVfxResourceCatalog.find("imported.mesh.shard_v1"));
        require(mesh.vertices.length == 32 && mesh.indices.length == 6,
            "T03_IMPORTED_PAYLOAD_MISMATCH");
        SolumVfxResourceCatalog.Resource source = SolumVfxResourceCatalog.texture("uds_rainsnow_external");
        SolumVfxResourceCatalog.Resource corrupt = new SolumVfxResourceCatalog.Resource(
            source.id, source.type, source.packagedPath, true, source.revision,
            source.materialPath, source.colorSpace, source.alphaSemantic, source.wrap,
            source.width, source.height, source.byteLength,
            "0000000000000000000000000000000000000000000000000000000000000000", 0, 0);
        boolean hashRejected = false;
        try { SolumVfxHeroResources.readVerified(assets, corrupt); }
        catch (Exception expected) {
            hashRejected = expected.getMessage().startsWith("vfx_resource_identity_mismatch_");
        }
        require(hashRejected, "T03_BAD_HASH_NOT_REJECTED");
        SolumVfxRecipe base = SolumVfxRecipe.heroProjectile();
        for (int shape = 0; shape < 2; shape++) {
            String texture = "uds_rainsnow_external";
            SolumVfxSystem.MaterialDefinition material = new SolumVfxSystem.MaterialDefinition(
                "t03_authored_rgba", 1, SolumVfxColorSource.constant(1, 1, 1, 1),
                SolumVfxParameterSource.constant(1), SolumVfxParameterSource.constant(1),
                SolumVfxSystem.BlendMode.ADDITIVE, SolumVfxSystem.DepthBehavior.TEST_NO_WRITE,
                texture, 2, 2, SolumVfxParameterSource.constant(0), "none",
                false, false, false, false, false);
            SolumVfxSystem.Layer layer = new SolumVfxSystem.Layer("t03_external", 1,
                true, SolumVfxSystem.Space.WORLD, SolumVfxSystem.SpawnShape.POINT,
                shape == 0 ? SolumVfxSystem.RendererType.SPRITE : SolumVfxSystem.RendererType.MESH,
                SolumVfxSystem.SurfaceFilter.ANY, 1, SolumVfxParameterSource.constant(3),
                SolumVfxParameterSource.constant(0), SolumVfxParameterSource.constant(1.6f),
                material, null, null, shape == 0 ? "none" : "imported.mesh.shard_v1",
                texture + ".alpha");
            SolumVfxRecipeCompiler.Result result = new SolumVfxRecipeCompiler().compile(
                base.withSystem(base.system.withLayers(new SolumVfxSystem.Layer[] {layer})));
            require(result.accepted(), "T03_RESOURCE_REJECTED_" + result.reason);
            backend.deactivate("T03_EMPTY_BASELINE");
            int[] empty = renderAndCapture(engine, renderer, view, swap, readback,
                new File(output, "t03_empty_" + shape), 0);
            int[] first = runT02SingleSource(engine, renderer, view, swap, backend, readback,
                new File(output, "t03_external_" + shape), result.compiled, 60001, false);
            require(!Arrays.equals(empty, first), "T03_NO_PHYSICAL_PIXELS_" + shape);
            backend.deactivate("T03_RESTORE");
            int[] cleared = renderAndCapture(engine, renderer, view, swap, readback,
                new File(output, "t03_cleared_" + shape), 0);
            require(Arrays.equals(empty, cleared), "T03_RESIDUAL_DRAW_" + shape);
            int[] again = runT02SingleSource(engine, renderer, view, swap, backend, readback,
                new File(output, "t03_recreated_" + shape), result.compiled, 60001, false);
            require(Arrays.equals(first, again), "T03_RECREATE_DIFFERENCE_" + shape);
            SolumFilamentVfxBackend other = new SolumFilamentVfxBackend(assets, engine, scene);
            try {
                int[] both = runT02SingleSource(engine, renderer, view, swap, other, readback,
                    new File(output, "t03_two_owners_" + shape), result.compiled, 60001, false);
                require(!Arrays.equals(again, both), "T03_SECOND_OWNER_NOT_VISIBLE");
            } finally { other.release(); }
            int[] retained = renderAndCapture(engine, renderer, view, swap, readback,
                new File(output, "t03_one_owner_released_" + shape), 0);
            require(Arrays.equals(again, retained), "T03_RELEASE_DAMAGED_OTHER_OWNER");
            System.out.println("T03_RESOURCE=" + texture + " GEOMETRY=" + (shape == 0
                ? "SPRITE" : "IMPORTED_QUAD") + " PAYLOAD_HASH_VERIFIED=true DRAW=true"
                + " DEACTIVATE_CLEAN=true RECREATE_IDENTICAL=true RELEASE_OTHER_OWNER_SAFE=true"
                + " BAD_HASH_REJECT=true NORMAL_LIGHTING=UNSUPPORTED");
        }
        System.out.println("T03_BOUNDED_RESOURCE_EXECUTION=PASS VISUAL_REVIEW_REQUIRED=true"
            + " RELOAD_SHARED_OWNER_GATES=NOT_YET_TESTED");
    }

    private static void runSmoke(
            Engine engine, Renderer renderer, View view, SwapChain swap,
            SolumFilamentVfxBackend backend, Handler readback, File output,
            GroundQuery query, Camera camera) throws Exception {
        SolumVfxRecipeCompiler.Result result =
            new SolumVfxRecipeCompiler().compile(SolumVfxRecipe.smokePlume());
        require(result.accepted(), "SMOKE_RECIPE_REJECTED_" + result.reason);
        require(backend.supportsSharedEvents(result.compiled), "SMOKE_SHARED_UNSUPPORTED");
        SolumVfxDispatchResult direct = null;
        for (int directFrame = 0; directFrame < 8; directFrame++) {
            backend.beginFrame(new SolumVfxFrameContext(
                900 + directFrame, 1.0f / 24.0f, true, query,
                0.0f, 1.8f, 4.2f, 0.0f, -0.1334f, -0.9911f,
                0.12f, 0.14f, 0.18f));
            direct = backend.dispatchHero(new SolumVfxHeroRequest(
                result.compiled, true, 3_999L, "DIRECT_SMOKE_EDITOR",
                0.0f, 0.08f, -1.0f, 0.0f, 1.0f, 0.0f, null));
            backend.endFrame();
            if (directFrame == 7) {
                renderAndCapture(engine, renderer, view, swap, readback,
                    new File(output.getParentFile(), "smoke_direct"), 0);
            } else {
                renderOnly(engine, renderer, view, swap, directFrame);
            }
        }
        require(direct != null && direct.hasVisibleDraw(),
            "SMOKE_DIRECT_SIGNAL_NO_PHYSICAL_DRAW");
        backend.deactivate("DIRECT_SMOKE_PROOF_COMPLETE");
        String fpsText=System.getenv("SOLUM_VFX_PRESET_CAPTURE_FPS");
        String framesText=System.getenv("SOLUM_VFX_PRESET_CAPTURE_FRAMES");
        int captureFps=fpsText==null?24:Integer.parseInt(fpsText);
        int captureFrames=framesText==null?72:Integer.parseInt(framesText);
        require((captureFps==24||captureFps==60)&&captureFrames>=2&&captureFrames<=240,"SMOKE_CAPTURE_CLOCK_BOUND");
        SolumVfxPresentationCamera smokeCamera=presentationCamera();
        float[] smokeScratch=smokeCamera==null?null:new float[smokeCamera.poses?10:7];
        float[] smokeEye=new float[3],smokeForward=new float[3];
        double[] gpu = new double[captureFrames];
        int emitted = 0;
        SolumVfxDispatchResult last = null;
        for (int frame = 0; frame < captureFrames; frame++) {
            SolumVfxEventChannel.Record[] records = null;
            int count = 0;
            if (frame % Math.max(1,Math.round(5*captureFps/24f)) == 0 && emitted < 12) {
                records = new SolumVfxEventChannel.Record[] {
                    smokeRecord(4_000L + emitted, emitted)
                };
                count = 1;
                emitted++;
            }
            if(smokeCamera!=null)applyPresentationCamera(camera,smokeCamera,frame/(float)captureFps,smokeScratch);
            if(smokeCamera!=null){camera.getPosition(smokeEye);camera.getForwardVector(smokeForward);}
            backend.beginFrame(new SolumVfxFrameContext(
                frame, 1.0f / captureFps, true, query,
                smokeCamera==null?0.0f:smokeEye[0], smokeCamera==null?2.4f:smokeEye[1], smokeCamera==null?8.2f:smokeEye[2],
                smokeCamera==null?0.0f:smokeForward[0], smokeCamera==null?-0.08f:smokeForward[1], smokeCamera==null?-1.0f:smokeForward[2],
                0.12f, 0.14f, 0.18f));
            last = backend.dispatchSharedEvents(result.compiled, records, count);
            backend.endFrame();
            renderer.resetUserTime();
            renderAndCapture(engine, renderer, view, swap, readback, output, frame);
            gpu[frame] = renderer.getUserTime() * 1000.0;
        }
        Arrays.sort(gpu);
        require(last != null && last.hasVisibleDraw(), "SMOKE_NO_VISIBLE_DRAW");
        System.out.println("V3_SMOKE=PASS DIRECT_EDITOR_DRAW=true EVENTS=" + emitted
            + " DRAWS=" + last.drawCalls
            + " GPU_TIMING=NOT_MEASURED_READBACK_LOOP"
            + " STATUS=" + backend.diagnosticStatus());
    }

    private static void runLightning(
            Engine engine, Renderer renderer, View view, SwapChain swap,
            SolumFilamentVfxBackend backend, Handler readback, File output,
            GroundQuery query, Camera camera) throws Exception {
        // Explicit review framing: include the entire 7m strike, formerly clipped.
        // Exposure, renderer and effect remain unchanged; this is not an A/B metric.
        camera.lookAt(0, 3.5, 10, 0, 3.5, -1, 0, 1, 0);
        System.out.println("LIGHTNING_REVIEW_CAMERA=0,3.5,10 TARGET=0,3.5,-1 EXPOSURE_UNCHANGED");
        SolumVfxRecipeCompiler.Result result =
            new SolumVfxRecipeCompiler().compile(SolumVfxRecipe.lightningBolt());
        require(result.accepted(), "LIGHTNING_RECIPE_REJECTED_" + result.reason);
        require(backend.supportsHero(result.compiled), "LIGHTNING_HERO_UNSUPPORTED");
        long event = 8_000L;
        SolumVfxImpactEvent impact = new SolumVfxImpactEvent(
            0.0f, 0.04f, -1.0f, 0, 1, 0, 0, -1, 0,
            1.0f, "UDS_LIGHTNING_VISUAL", SolumVfxRecipe.SurfaceSemantic.STONE,
            System.nanoTime(), event);
        double[] gpu = new double[26];
        SolumVfxDispatchResult last = null;
        int visibleFrames = 0;
        for (int frame = 0; frame < 26; frame++) {
            backend.beginFrame(new SolumVfxFrameContext(
                100 + frame, 1.0f / 30.0f, true, query,
                0.0f, 3.5f, 10.0f, 0.0f, 0.0f, -1.0f,
                0.08f, 0.10f, 0.15f));
            last = backend.dispatchHero(new SolumVfxHeroRequest(
                result.compiled, true, event, "UDS_STRIKE",
                0.0f, 7.0f, -1.0f, 0.0f, -1.0f, 0.0f, impact));
            if (last.hasVisibleDraw()) visibleFrames++;
            backend.endFrame();
            renderer.resetUserTime();
            renderAndCapture(engine, renderer, view, swap, readback, output, frame);
            gpu[frame] = renderer.getUserTime() * 1000.0;
        }
        Arrays.sort(gpu);
        require(last != null, "LIGHTNING_NO_DISPATCH_RECEIPT");
        require(visibleFrames > 0, "LIGHTNING_NO_VISIBLE_DRAW_IN_LIFETIME");
        System.out.println("V3_LIGHTNING=PASS VISIBLE_FRAMES=" + visibleFrames
            + " GPU_TIMING=NOT_MEASURED_READBACK_LOOP"
            + " FINAL_STATUS=" + backend.diagnosticStatus());
        camera.lookAt(0, 2.4, 8.2, 0, 1.75, -0.8, 0, 1, 0);
    }

    private static void runLoopedPreset(
            Engine engine, Renderer renderer, View view, SwapChain swap,
            SolumFilamentVfxBackend backend, Handler readback, File output,
            GroundQuery query, SolumVfxRecipe recipe, String label,
            int frameCount, int retriggerFrame, long firstEvent) throws Exception {
        runLoopedPreset(engine, renderer, view, swap, backend, readback, output,
            query, recipe, label, frameCount, retriggerFrame, firstEvent, null);
    }

    private static void runLoopedPreset(
            Engine engine, Renderer renderer, View view, SwapChain swap,
            SolumFilamentVfxBackend backend, Handler readback, File output,
            GroundQuery query, SolumVfxRecipe recipe, String label,
            int frameCount, int retriggerFrame, long firstEvent, ReviewStick stick) throws Exception {
        runLoopedPreset(engine, renderer, view, swap, backend, readback, output,
            query, recipe, label, frameCount, retriggerFrame, firstEvent, stick,
            0.0f, false, Float.POSITIVE_INFINITY, Float.POSITIVE_INFINITY);
    }

    private static void runLoopedPreset(
            Engine engine, Renderer renderer, View view, SwapChain swap,
            SolumFilamentVfxBackend backend, Handler readback, File output,
            GroundQuery query, SolumVfxRecipe recipe, String label,
            int frameCount, int retriggerFrame, long firstEvent, ReviewStick stick,
            float importedActorSpeed, boolean importedSourceForward,
            float actorEmissionStopSeconds, float actorDestroySeconds) throws Exception {
        SolumVfxRecipeCompiler.Result result = new SolumVfxRecipeCompiler().compile(recipe);
        require(result.accepted(), label + "_RECIPE_REJECTED_" + result.reason);
        require(backend.supportsHero(result.compiled), label + "_HERO_UNSUPPORTED");
        long event = firstEvent;
        int visibleFrames = 0;
        int postDestroyVisibleFrames = 0;
        int maxDraws = 0;
        float minTipZ = Float.POSITIVE_INFINITY, maxTipZ = Float.NEGATIVE_INFINITY;
        String finalStatus = "NO_DISPATCH";
        String indexedProofStatus = "NO_INDEXED_DRAW";
        SolumVfxSpaceBindings importedDirectionPose = null;
        if ("IMPORTED_LAYER_DIAGNOSTIC".equals(label)
                && (importedSourceForward
                    || "1".equals(System.getenv("SOLUM_VFX_IMPORTED_DIRECTION_POSE"))
                    || "X".equals(System.getenv("SOLUM_VFX_IMPORTED_LAUNCH_AXIS")))) {
            // UE forward +X maps to SOLUM -Z; only a verified constant-zero spawn
            // rotation is lowered automatically. Other cases need an explicit pose.
            boolean launchX = "X".equals(System.getenv("SOLUM_VFX_IMPORTED_LAUNCH_AXIS"));
            require(!importedSourceForward || !launchX,
                "SOURCE_SPAWN_DIRECTION_OVERRIDE_REJECTED");
            SolumVfxSpacePose pose = importedSourceForward
                // Imported vertex positions already encode UE (Y,Z,-X). A zero-rotation UE
                // Blueprint actor therefore has the identity SOLUM orientation; rotating its
                // local Niagara mesh again turned the projectile blade sideways/downward.
                ? SolumVfxSpacePose.identity("source_blueprint_zero_rotation", 1L,
                    0.0f, 0.08f, -1.0f)
                : launchX
                ? new SolumVfxSpacePose(
                    "diagnostic_x_launch", 1L, SolumVfxSpacePose.Availability.LIVE,
                    0.0f, 0.08f, -1.0f,
                    0.0f, 0.0f, 1.0f,
                    1.0f, 0.0f, 0.0f,
                    0.0f, 1.0f, 0.0f)
                : new SolumVfxSpacePose(
                    "diagnostic_forward_launch", 1L, SolumVfxSpacePose.Availability.LIVE,
                    0.0f, 0.08f, -1.0f,
                    1.0f, 0.0f, 0.0f,
                    0.0f, 0.0f, -1.0f,
                    0.0f, 1.0f, 0.0f);
            require(pose.isLive(), "IMPORTED_DIAGNOSTIC_POSE_INVALID");
            if (importedSourceForward) {
                float[] localForward = new float[3];
                pose.transformVector(0.0f, 0.0f, -1.0f, localForward);
                require(Math.abs(localForward[0]) < 0.00001f
                    && Math.abs(localForward[1]) < 0.00001f
                    && Math.abs(localForward[2] + 1.0f) < 0.00001f,
                    "SOURCE_ZERO_ROTATION_BASIS_MISMATCH");
            }
            importedDirectionPose = new SolumVfxSpaceBindings(pose, pose, pose);
            System.out.println("IMPORTED_DIRECTION_POSE="
                + (importedSourceForward ? "SOURCE_BLUEPRINT_DEFAULT" : "DIAGNOSTIC_ONLY")
                + " AXIS=" + (launchX ? "X" : "NEGATIVE_Z")
                + " SOURCE_BP_ORIENTATION_UNVERIFIED="
                + (importedSourceForward ? "NO" : "YES"));
        }
        if (importedActorSpeed > 0.0f && importedDirectionPose == null)
            throw new IllegalArgumentException("imported_actor_requires_explicit_diagnostic_pose");
        boolean expectsIndexedMesh = false;
        for (SolumVfxSystem.Layer layer : recipe.system.layers) {
            SolumVfxResourceCatalog.Resource resource =
                SolumVfxResourceCatalog.find(layer.meshResourceId);
            if (resource != null && resource.type == SolumVfxResourceCatalog.Type.MESH
                    && resource.vertexCount > 4) expectsIndexedMesh = true;
        }
        for (int frame = 0; frame < frameCount; frame++) {
            if (frame > 0 && retriggerFrame > 0 && frame % retriggerFrame == 0) event++;
            // Explicit controlled world clock; independent of presenter dispatch
            // count and retrigger age. Not a claim about donor gameplay launch.
            final float currentWorldSeconds=(frame+1)/30.0f;
            SolumVfxParameterSource.Resolver currentWorld=(id,missing)->
                SolumVfxFrameContext.SOURCE_GAME_TIME.equals(id)
                    || SolumVfxFrameContext.SOURCE_REAL_TIME.equals(id)?currentWorldSeconds:missing;
            backend.beginFrame(new SolumVfxFrameContext(
                400 + frame, 1.0f / 30.0f, true, query,
                0.0f, 2.4f, 8.2f, 0.0f, -0.08f, -1.0f,
                0.08f, 0.10f, 0.15f,currentWorld));
            SolumVfxHeroRequest request;
            if (stick != null) {
                SolumVfxSpacePose tip = stick.updateAndReadTip(frame);
                require(tip.isLive(), "REVIEW_STICK_SOCKET_POSE_INVALID_" + tip.validation);
                minTipZ = Math.min(minTipZ, tip.positionZ);
                maxTipZ = Math.max(maxTipZ, tip.positionZ);
                SolumVfxSpaceBindings bindings = new SolumVfxSpaceBindings(
                    tip, tip, stick.basePose(frame));
                request = new SolumVfxHeroRequest(result.compiled, true, event,
                    "SHOWCASE_" + label + "_STICK", tip.positionX, tip.positionY,
                    tip.positionZ, tip.upX, tip.upY, tip.upZ, null, 0L, bindings);
            } else {
                request = new SolumVfxHeroRequest(result.compiled, true, event,
                    "SHOWCASE_" + label, 0.0f, 0.08f, -1.0f,
                    "X".equals(System.getenv("SOLUM_VFX_IMPORTED_LAUNCH_AXIS")) ? 1.0f : 0.0f,
                    importedDirectionPose == null ? 1.0f : 0.0f,
                    importedDirectionPose == null ? 0.0f
                        : "X".equals(System.getenv("SOLUM_VFX_IMPORTED_LAUNCH_AXIS"))
                            ? 0.0f : -1.0f,
                    null, 0L, importedDirectionPose, importedActorSpeed,
                    actorEmissionStopSeconds, actorDestroySeconds);
            }
            SolumVfxDispatchResult resultFrame = backend.dispatchHero(request);
            if (resultFrame.hasVisibleDraw()) {
                visibleFrames++;
                if (resultFrame.status.contains("_INDEXED_MESH_V2_ACTUAL_")
                        && !resultFrame.status.contains("_INDEXED_MESH_V2_ACTUAL_0_"))
                    indexedProofStatus = resultFrame.status;
                if (frame / 30.0f >= actorDestroySeconds)
                    postDestroyVisibleFrames++;
            }
            maxDraws = Math.max(maxDraws, resultFrame.drawCalls);
            finalStatus = resultFrame.status;
            if ("IMPORTED_LAYER_DIAGNOSTIC".equals(label)
                    && (frame == 0 || frame == 7 || frame == 15 || frame == 22
                        || frame == 29 || frame == 30 || frame == 31
                        || frame == 45 || frame == 60 || frame == 89 || frame == 90
                        || frame == frameCount - 1)) {
                System.out.println("IMPORTED_LAYER_FRAME=" + frame
                    + " STATUS=" + resultFrame.status
                    + " ACTOR_SPEED_M_S=" + importedActorSpeed
                    + " ACTOR_TRANSLATION_M=" + (importedActorSpeed
                        * Math.min(frame / 30.0f, actorDestroySeconds))
                    + " ACTOR_AXIS=" + ("X".equals(System.getenv(
                        "SOLUM_VFX_IMPORTED_LAUNCH_AXIS")) ? "X" : "NEGATIVE_Z"));
            }
            backend.endFrame();
            int[] importedPixels = renderAndCapture(
                engine, renderer, view, swap, readback, output, frame);
            if ("IMPORTED_LAYER_DIAGNOSTIC".equals(label) && frame == 15
                    && "1".equals(System.getenv("SOLUM_VFX_IMPORTED_VISIBILITY_PROBE"))) {
                int rasterPixels = 0;
                for (int pixel : importedPixels) {
                    int blue = pixel & 255;
                    // The diagnostic shader writes blue=1. Its red/green channels
                    // deliberately visualize texture alpha/depth, so blue need not
                    // dominate either channel after tone mapping.
                    if (blue > 100)
                        rasterPixels++;
                }
                System.out.println("IMPORTED_VISIBILITY_PROBE_BLUE_PIXELS=" + rasterPixels);
                require(rasterPixels > 100,
                    "IMPORTED_SPRITE_PHYSICAL_RASTER_MISSING_BLUE_PIXELS_" + rasterPixels);
            }
        }
        require(visibleFrames > 0, label + "_NO_VISIBLE_DRAW");
        if (Float.isFinite(actorDestroySeconds)) {
            require(postDestroyVisibleFrames == 0,
                label + "_POST_DESTROY_DRAW_" + postDestroyVisibleFrames);
            require("HERO_SOURCE_ACTOR_DESTROYED".equals(finalStatus),
                label + "_SOURCE_DESTROY_NOT_REACHED_" + finalStatus);
            System.out.println("IMPORTED_ACTOR_LIFECYCLE=PASS EMISSION_STOP_S="
                + actorEmissionStopSeconds + " DESTROY_S=" + actorDestroySeconds
                + " POST_DESTROY_VFX_DRAWS=" + postDestroyVisibleFrames
                + " CHARACTER_STAND_IN_NOT_VFX=YES");
        }
        if (stick != null) {
            require(maxTipZ - minTipZ > 0.6f, "REVIEW_STICK_SOCKET_NOT_MOVING");
            require(visibleFrames == frameCount, "REVIEW_STICK_VFX_VISIBILITY_LOST");
            System.out.println("WEAPON_STICK_SOCKET_REVIEW=PASS"
                + " TIP_Z_MIN=" + minTipZ + " TIP_Z_MAX=" + maxTipZ
                + " VFX_VISIBLE_FRAMES=" + visibleFrames + "/" + frameCount
                + " OWNER=FILAMENT_STICK_WORLD_TRANSFORM"
                + " STATUS=ATTACHMENT_MECHANICS_ONLY_NOT_UE_PARITY");
        }
        if (expectsIndexedMesh) {
            require(indexedProofStatus.contains("_INDEXED_MESH_V2_ACTUAL_")
                    && !indexedProofStatus.contains("_INDEXED_MESH_V2_ACTUAL_0_"),
                label + "_INDEXED_MESH_NOT_ACTUAL_" + indexedProofStatus);
            require(indexedProofStatus.contains("_INDEXED_MESH_WORLD_BASIS_ACTUAL_")
                    && !indexedProofStatus.contains("_INDEXED_MESH_WORLD_BASIS_ACTUAL_0_"),
                label + "_INDEXED_MESH_WORLD_BASIS_NOT_ACTUAL_" + indexedProofStatus);
        }
        if ("WHIRLWIND".equals(label)
                && "1".equals(System.getenv("SOLUM_VFX_IMPORTED_WIP"))) {
            require(finalStatus.contains("_DYNAMIC0_PARTICLES_")
                    && !finalStatus.contains("_DYNAMIC0_PARTICLES_0"),
                "WHIRLWIND_DYNAMIC0_NOT_PHYSICAL_" + finalStatus);
            require(finalStatus.contains("_ANGULAR_MESH_ACTUAL_")
                    && !finalStatus.contains("_ANGULAR_MESH_ACTUAL_0_"),
                "WHIRLWIND_DONOR_ROTATION_NOT_PHYSICAL_" + finalStatus);
        }
        System.out.println("VFX_SHOWCASE_" + label + "=PASS VISIBLE_FRAMES="
            + visibleFrames + " MAX_DRAWS=" + maxDraws
            + " GPU_TIMING=NOT_MEASURED_READBACK_LOOP"
            + " FINAL_STATUS=" + finalStatus);
    }

    private static void reviewCamera(Camera camera, double eyeX, double eyeY,
            double eyeZ, double targetX, double targetY, double targetZ) {
        String angle = System.getenv("SOLUM_VFX_REVIEW_ANGLE");
        boolean side = "SIDE".equals(angle);
        boolean high = "HIGH".equals(angle);
        if (side) {
            camera.lookAt(eyeX + 2.4, eyeY + 0.35, eyeZ + 0.7,
                targetX, targetY, targetZ, 0, 1, 0);
        } else if (high) {
            // Diagnostic-only: preserve the current azimuth/aim and approximate the
            // showcase's steep pitch before attributing a silhouette to VFX data.
            double horizontal = Math.hypot(eyeX - targetX, eyeZ - targetZ);
            camera.lookAt(eyeX, targetY + horizontal * 1.5, eyeZ,
                targetX, targetY, targetZ, 0, 1, 0);
        } else {
            camera.lookAt(eyeX, eyeY, eyeZ, targetX, targetY, targetZ, 0, 1, 0);
        }
        System.out.println("VFX_REVIEW_ANGLE=" + (side ? "SIDE" : high ? "HIGH" : "FRONT"));
    }

    private static void runProjectile(
            Engine engine, Renderer renderer, View view, SwapChain swap,
            SolumFilamentVfxBackend backend, Handler readback, File output,
            SolumVfxSceneQuery query, Camera camera) throws Exception {
        view.setDithering(View.Dithering.NONE);
        reviewCamera(camera,0.0,1.95,4.4,0.05,1.34,-1.05);
        SolumVfxRecipe recipe=SolumVfxRecipe.heroProjectile()
            .withPaletteColor(0.92f,0.08f,0.72f)
            .withAttachment(SolumVfxRecipe.Attachment.WORLD)
            .withDuration(3.2f).withSpeed(8.0f).withSize(1.42f).withIntensity(1.28f)
            .withRibbonWidth(0.22f).withSparkBudget(40).withLightIntensity(4000.0f);
        boolean suppressReceiverDecals = "1".equals(
            System.getenv("SOLUM_VFX_DIAGNOSTIC_SUPPRESS_DECAL"));
        if (suppressReceiverDecals) {
            SolumVfxSystem.Layer[] source = recipe.system.layers;
            SolumVfxSystem.Layer[] filtered = new SolumVfxSystem.Layer[source.length - 1];
            int count = 0;
            for (SolumVfxSystem.Layer layer : source) {
                if (layer.renderer == SolumVfxSystem.RendererType.DECAL_HOOK) continue;
                require(count < filtered.length, "DECAL_ABLATION_EXPECTED_ONE_DECAL");
                filtered[count++] = layer;
            }
            require(count == filtered.length, "DECAL_ABLATION_EXPECTED_ONE_DECAL");
            recipe = recipe.withSystem(recipe.system.withLayers(filtered));
            System.out.println("VFX_DIAGNOSTIC_ABLATION=RECEIVER_DECAL_OFF_NO_QUALITY_CLAIM");
        }
        SolumVfxRecipeCompiler.Result compiled=new SolumVfxRecipeCompiler().compile(recipe);
        require(compiled.accepted(),"PROJECTILE_RECIPE_REJECTED_"+compiled.reason);
        float dx=3.25f,dy=0.0f,dz=-2.2f;
        float dl=(float)Math.sqrt(dx*dx+dy*dy+dz*dz); dx/=dl; dy/=dl; dz/=dl;
        int visible=0,impactChildren=0,maxDraws=0;
        SolumVfxDispatchResult last=null;
        for(int frame=0;frame<96;frame++) {
            backend.beginFrame(new SolumVfxFrameContext(800+frame,1.0f/30.0f,true,query,
                0.0f,1.95f,4.4f,0.0f,-0.11f,-0.99f,.055f,.065f,.10f));
            last=backend.dispatchHero(new SolumVfxHeroRequest(compiled.compiled,true,91_000L,
                "PROJECTILE_AUTHORING_V2",-2.0f,1.36f,0.0f,dx,dy,dz,null));
            if(last.hasVisibleDraw()) visible++;
            impactChildren=Math.max(impactChildren,last.impactOutcome.childLayersStarted);
            maxDraws=Math.max(maxDraws,last.drawCalls);
            backend.endFrame();
            renderAndCapture(engine,renderer,view,swap,readback,output,frame);
        }
        require(last!=null && visible>40,"PROJECTILE_VISIBLE_LIFETIME_TOO_SHORT");
        require(impactChildren>=4,"PROJECTILE_IMPACT_PHASE_NOT_EXECUTED");
        require(last.impactOutcome.hasActualImpact(),"PROJECTILE_WALL_HIT_MISSING");
        if (query instanceof ProjectileWallQuery) {
            ProjectileWallQuery wall = (ProjectileWallQuery) query;
            System.out.println("PROJECTILE_DECAL_QUERY accepted=" + wall.acceptedDecals
                + " rejected=" + wall.rejectedDecals);
            if (!suppressReceiverDecals) {
                require(wall.acceptedDecals > 0 && wall.rejectedDecals == 0,
                    "PROJECTILE_DECAL_QUERY_UNSTABLE_ACCEPTED_" + wall.acceptedDecals
                        + "_REJECTED_" + wall.rejectedDecals);
            }
        }
        if (!suppressReceiverDecals) {
            require(backend.diagnosticStatus().contains("DECAL_PLANAR_LIT_EXECUTED"),
                "PROJECTILE_DAMAGE_DECAL_NOT_EXECUTED_"+backend.diagnosticStatus());
        }
        System.out.println("PROJECTILE_AUTHORING_V2=PASS VISIBLE_FRAMES="+visible
            +" IMPACT_CHILDREN="+impactChildren+" MAX_DRAWS="+maxDraws
            +" COLLISION="+last.impactOutcome.collisionStatus
            +" VISUAL_ACCEPTANCE=REQUIRES_REVIEW GPU_TIMING=NOT_MEASURED_READBACK_LOOP");
    }

    private static void runImpact(
            Engine engine, Renderer renderer, View view, SwapChain swap,
            SolumFilamentVfxBackend backend, Handler readback, File output,
            GroundQuery query, Camera camera) throws Exception {
        boolean decalReview = "1".equals(System.getenv("SOLUM_VFX_DECAL_REVIEW"));
        if(decalReview) {
            reviewCamera(camera,0,3.0,3.4,0,.02,-1);
            System.out.println("DECAL_REVIEW_CAMERA=0,3,3.4 TARGET=0,.02,-1");
        }
        SolumVfxRecipe recipe = SolumVfxRecipe.reactiveImpact()
            .withSize(2.45f).withDuration(2.25f).withIntensity(1.22f)
            .withLightIntensity(3600.0f)
            .withSurface("1".equals(System.getenv("SOLUM_VFX_DECAL_REVIEW"))
                ? SolumVfxRecipe.SurfaceSemantic.STONE : SolumVfxRecipe.SurfaceSemantic.METAL);
        String isolate = System.getenv("SOLUM_VFX_ISOLATE_LAYER");
        if (isolate != null && !isolate.isEmpty()) {
            SolumVfxSystem.Layer chosen = null;
            for (SolumVfxSystem.Layer layer : recipe.system.layers)
                if (layer.id.equals(isolate)) chosen = layer;
            require(chosen != null, "ISOLATE_LAYER_NOT_FOUND_" + isolate);
            recipe = recipe.withSystem(recipe.system.withLayers(new SolumVfxSystem.Layer[] {chosen}));
        }
        SolumVfxRecipeCompiler.Result compiled = new SolumVfxRecipeCompiler().compile(recipe);
        require(compiled.accepted(), "IMPACT_RECIPE_REJECTED_" + compiled.reason);
        long event = 12_000L;
        SolumVfxImpactEvent impact = new SolumVfxImpactEvent(
            0.0f, 0.04f, -1.0f, 0, 1, 0, 0, 1, 0,
            1.0f, "SHOWCASE_CONTACT", "1".equals(System.getenv("SOLUM_VFX_DECAL_REVIEW"))
                ? SolumVfxRecipe.SurfaceSemantic.STONE : SolumVfxRecipe.SurfaceSemantic.METAL,
            System.nanoTime(), event);
        int visibleFrames = 0;
        for (int frame = 0; frame < 36; frame++) {
            backend.beginFrame(new SolumVfxFrameContext(
                520 + frame, 1.0f / 30.0f, true, query,
                0.0f, decalReview ? 3.0f : 2.4f, decalReview ? 3.4f : 8.2f,
                0.0f, decalReview ? -0.56f : -0.08f, decalReview ? -0.83f : -1.0f,
                0.08f, 0.10f, 0.15f));
            SolumVfxDispatchResult resultFrame = backend.dispatchHero(new SolumVfxHeroRequest(
                compiled.compiled, true, event, "SHOWCASE_IMPACT",
                0.0f, 0.08f, -1.0f, 0.0f, 1.0f, 0.0f, impact));
            if (resultFrame.hasVisibleDraw()) visibleFrames++;
            backend.endFrame();
            renderAndCapture(engine, renderer, view, swap, readback, output, frame);
        }
        require(visibleFrames > 0, "IMPACT_NO_VISIBLE_DRAW");
        if ("1".equals(System.getenv("SOLUM_VFX_DECAL_REVIEW"))
                && (isolate == null || "impact_surface_decal".equals(isolate))) {
            require(backend.diagnosticStatus().contains("DECAL_PLANAR_LIT_EXECUTED"),
                "DECAL_PHYSICAL_EXECUTOR_NOT_REACHED_"+backend.diagnosticStatus());
        }
        System.out.println("VFX_SHOWCASE_IMPACT=PASS VISIBLE_FRAMES=" + visibleFrames
            + " DECAL_REVIEW=" + System.getenv("SOLUM_VFX_DECAL_REVIEW")
            + " STATUS=" + backend.diagnosticStatus() + " GPU_TIMING=NOT_MEASURED_READBACK_LOOP");
        if(decalReview) camera.lookAt(0,2.4,8.2,0,1.75,-.8,0,1,0);
    }

    private static SolumVfxEventChannel.Record smokeRecord(long id, int index) {
        SolumVfxEventChannel.Record record = new SolumVfxEventChannel.Record();
        record.eventId = id;
        record.revision = id;
        record.type = SolumVfxEventChannel.Type.CUSTOM;
        record.positionX = ((index * 17) % 7 - 3) * 0.085f;
        record.positionY = 0.08f;
        record.positionZ = -1.0f + ((index * 11) % 5 - 2) * 0.065f;
        record.normalX = 0.0f;
        record.normalY = 1.0f;
        record.normalZ = 0.0f;
        record.energy = 0.82f + (index % 4) * 0.055f;
        record.surfaceSemanticId = "STONE";
        record.matterId = "SMOKE_PLUME";
        record.timeNanos = System.nanoTime();
        return record;
    }

    private static void runSummon(
            Engine engine, Renderer renderer, View view, SwapChain swap,
            SolumFilamentVfxBackend backend, Handler readback, File output,
            GroundQuery query) throws Exception {
        // Author the mixed family using the public canonical operations, not a presenter branch.
        SolumVfxRecipe base = SolumVfxRecipe.groundSummon()
            .withSize(1.48f).withIntensity(1.35f).withLightIntensity(2600.0f);
        SolumVfxSystem.Layer[] layers = new SolumVfxSystem.Layer[base.system.layers.length + 1];
        SolumVfxSystem.Layer smoke = SolumVfxRecipe.smokePlume().system.layers[0];
        // An imported channel listener is not a spawn listener. Compose its activation
        // explicitly: the parent sigil emits an age event targeting the smoke layer.
        layers[0] = new SolumVfxSystem.Layer(smoke.id, smoke.revision, true, smoke.space,
            smoke.spawnShape, smoke.renderer, smoke.surfaceFilter, smoke.budget, smoke.lifetime,
            smoke.spawnRadius, smoke.size, smoke.material, smoke.modules,
            new SolumVfxSystem.EventBinding[0], smoke.meshResourceId, smoke.maskResourceId,
            smoke.coverageMode);
        System.arraycopy(base.system.layers, 0, layers, 1, base.system.layers.length);
        SolumVfxSystem.Layer parent = layers[1];
        SolumVfxSystem.EventBinding[] bindings = Arrays.copyOf(parent.events, parent.events.length + 1);
        bindings[bindings.length - 1] = new SolumVfxSystem.EventBinding("release_child",
            SolumVfxSystem.EventTrigger.ON_AGE, SolumVfxSystem.EventActionType.SPAWN_CHILD,
            smoke.id, SolumVfxParameterSource.constant(0.25f), SolumVfxWorldEffectRequest.Type.NONE);
        layers[1] = new SolumVfxSystem.Layer(parent.id, parent.revision, true, parent.space,
            parent.spawnShape, parent.renderer, parent.surfaceFilter, parent.budget, parent.lifetime,
            parent.spawnRadius, parent.size, parent.material, parent.modules, bindings,
            parent.meshResourceId, parent.maskResourceId, parent.coverageMode);
        SolumVfxRecipeCompiler.Result result = new SolumVfxRecipeCompiler().compile(
            base.withSystem(base.system.withLayers(layers)));
        require(result.accepted(), "MIXED_SUMMON_REJECTED_" + result.reason);
        long event = 9000;
        SolumVfxDispatchResult last = null;
        int parentDraws = -1;
        for (int frame = 0; frame < 48; frame++) {
            backend.beginFrame(new SolumVfxFrameContext(frame + 200, 1.0f / 24, true, query,
                0, 2.4f, 8.2f, 0, -0.08f, -1, 0.12f, 0.14f, 0.18f));
            // Move/rotate request after spawning: WORLD layers must stay at their birth pose.
            float changed = frame == 0 ? 0 : 2;
            last = backend.dispatchHero(new SolumVfxHeroRequest(result.compiled, true, event,
                "WORLD_SPACE_TEST", changed, 0.1f, -1, frame == 0 ? 0 : 1,
                frame == 0 ? 1 : 0, 0, null));
            if (frame == 0) parentDraws = last.drawCalls;
            if (frame < 6) require(last.drawCalls == parentDraws,
                "CHILD_RENDERED_BEFORE_AGE_EVENT_PARENT="+parentDraws+" ACTUAL="+last.drawCalls);
            if (frame > 8) require(last.drawCalls > parentDraws,
                "CHILD_MATERIAL_NOT_EXECUTED_AFTER_AGE_EVENT_PARENT="+parentDraws
                    +" ACTUAL="+last.drawCalls);
            backend.endFrame();
            renderAndCapture(engine, renderer, view, swap, readback, output, frame);
        }
        require(last != null && last.drawCalls > parentDraws,
            "MIXED_MATERIAL_CHILD_SPAN_NOT_PHYSICAL");
        System.out.println("V4_MIXED_SUMMON=PARENT_SPANS_"+parentDraws+" CHILD_SPANS_"
            +last.drawCalls+" WORLD_REQUEST_MOVED_AFTER_SPAWN VISUAL_REVIEW_REQUIRED");
    }

    private static void runSpacePairs(Engine engine, Renderer renderer, View view, SwapChain swap,
            SolumFilamentVfxBackend backend, Handler readback, File root, GroundQuery query) throws Exception {
        // Temporal dithering deliberately changes otherwise identical pixels each presented frame.
        // Disable it only in this deterministic proof, not in production rendering.
        view.setDithering(View.Dithering.NONE);
        for (SolumVfxSystem.Space space : new SolumVfxSystem.Space[] {
                SolumVfxSystem.Space.WORLD, SolumVfxSystem.Space.SOCKET}) {
            int[] reference = null;
            for (int moved = 0; moved < 3; moved++) {
                backend.deactivate("PAIRED_SPACE_RESET");
                SolumVfxRecipe base = SolumVfxRecipe.groundSummon();
                SolumVfxSystem.Layer s = base.system.layers[0];
                SolumVfxSystem.Layer layer = new SolumVfxSystem.Layer(s.id, s.revision, true,
                    space, s.spawnShape, s.renderer, s.surfaceFilter, s.budget, s.lifetime,
                    s.spawnRadius, s.size, s.material, s.modules, s.events, s.meshResourceId,
                    s.maskResourceId, s.coverageMode);
                SolumVfxRecipeCompiler.Result compiled = new SolumVfxRecipeCompiler().compile(
                    base.withSystem(base.system.withLayers(new SolumVfxSystem.Layer[] {layer})));
                require(compiled.accepted(), "PAIRED_SPACE_COMPILE");
                File output = new File(root, "space_" + space + "_" + moved);
                output.mkdirs();
                int[] last = null;
                for (int i = 0; i < 16; i++) {
                    backend.beginFrame(new SolumVfxFrameContext(i, 1.0f/24, true, query,
                        0, 2.4f, 8.2f, 0, -0.08f, -1));
                    float shift = i > 0 && moved == 2 ? 1.6f : 0;
                    backend.dispatchHero(new SolumVfxHeroRequest(compiled.compiled, true, 9400,
                        "PAIRED", shift, 0.1f, -1, 0, 1, 0, null));
                    backend.endFrame();
                    last = renderAndCapture(engine, renderer, view, swap, readback, output, i);
                }
                if (moved == 0) reference = last.clone();
                else {
                    boolean equal = Arrays.equals(reference, last);
                    require(moved == 1 || space == SolumVfxSystem.Space.WORLD ? equal : !equal,
                        "SPACE_TRANSLATION_MISMATCH_" + space);
                    System.out.println("V6_SPACE=" + space + " SOURCE_MOVED=" + (moved == 2) + " PIXELS_EQUAL=" + equal
                        + " TRANSLATION_PROOF=PASS ORIENTATION_PROOF=PENDING");
                }
            }
        }
    }

    private static void runT02(Engine engine, Renderer renderer, View view, SwapChain swap,
            SolumFilamentVfxBackend backend, Handler readback, File root, GroundQuery query)
            throws Exception {
        // Deterministic comparison only. Production dithering remains unchanged.
        view.setDithering(View.Dithering.NONE);
        assertT02PoseCoordinates();
        for (SolumVfxSystem.Space space : new SolumVfxSystem.Space[] {
                SolumVfxSystem.Space.WORLD, SolumVfxSystem.Space.ENTITY,
                SolumVfxSystem.Space.SOCKET, SolumVfxSystem.Space.PARENT }) {
            int[] reference = runT02Space(engine, renderer, view, swap, backend, readback,
                new File(root, "t02_" + space.name().toLowerCase() + "_reference"), query,
                space, T02TransformMode.REFERENCE);
            int[] stationary = runT02Space(engine, renderer, view, swap, backend, readback,
                new File(root, "t02_" + space.name().toLowerCase() + "_stationary"), query,
                space, T02TransformMode.STATIONARY_REPEAT);
            int[] translated = runT02Space(engine, renderer, view, swap, backend, readback,
                new File(root, "t02_" + space.name().toLowerCase() + "_translated"), query,
                space, T02TransformMode.TRANSLATION_ONLY);
            int[] rotated = runT02Space(engine, renderer, view, swap, backend, readback,
                new File(root, "t02_" + space.name().toLowerCase() + "_rotated"), query,
                space, T02TransformMode.ROTATION_ONLY);
            boolean stationaryEqual = Arrays.equals(reference, stationary);
            boolean translationEqual = Arrays.equals(reference, translated);
            boolean rotationEqual = Arrays.equals(reference, rotated);
            boolean world = space == SolumVfxSystem.Space.WORLD;
            require(stationaryEqual, "T02_SPACE_STATIONARY_DRIFT_" + space);
            require(world ? translationEqual : !translationEqual,
                "T02_SPACE_TRANSLATION_MISMATCH_" + space);
            require(world ? rotationEqual : !rotationEqual,
                "T02_SPACE_ROTATION_MISMATCH_" + space);
            System.out.println("T02_SPACE=" + space
                + " SAME_OWNER=true STATIONARY_EQUAL=" + stationaryEqual
                + " TRANSLATION_EQUAL=" + translationEqual
                + " ROTATION_EQUAL=" + rotationEqual
                + " MODE=" + (world ? "WORLD_LATCHED" : "LOCAL_FOLLOWS")
                + " COORDINATE_GATE=PASS IMAGE_GATE=PASS");
        }

        SolumVfxRecipeCompiler.Result projectile = new SolumVfxRecipeCompiler().compile(
            SolumVfxRecipe.heroProjectile());
        require(projectile.accepted(), "T02_PROJECTILE_REJECTED");
        backend.deactivate("T02_QUERY_HIT_RESET");
        SolumVfxDispatchResult hit = runT02Query(engine, renderer, view, swap, backend, readback,
            new File(root, "t02_query_hit"), query, projectile.compiled, 20_001L);
        require(hit.impactOutcome.source == SolumVfxImpactOutcome.Source.SCENE_QUERY
                && hit.impactOutcome.hasActualImpact()
                && hit.impactOutcome.childLayersStarted > 0,
            "T02_QUERY_HIT_CHILD_NOT_EXECUTED");
        System.out.println("T02_QUERY_HIT=PASS SOURCE=" + hit.impactOutcome.source
            + " HIT_AGE=" + hit.impactOutcome.hitAgeSeconds
            + " CHILD=" + hit.impactOutcome.childLayersStarted
            + " CAPABILITY=" + hit.impactOutcome.queryCapabilityId);

        backend.deactivate("T02_QUERY_MISS_RESET");
        SolumVfxDispatchResult miss = runT02Query(engine, renderer, view, swap, backend, readback,
            new File(root, "t02_query_miss"), new NoHitQuery(), projectile.compiled, 20_002L);
        require(!miss.impactOutcome.hasActualImpact()
                && miss.impactOutcome.childLayersStarted == 0,
            "T02_QUERY_MISS_EMITTED_CHILD");
        System.out.println("T02_QUERY_MISS=PASS STATUS=" + miss.impactOutcome.collisionStatus);

        backend.deactivate("T02_SOURCE_RESTORE_START");
        SolumVfxCompiledRecipe source = t02SpaceRecipe(SolumVfxSystem.Space.SOCKET);
        int[] baseline = runT02SingleSource(engine, renderer, view, swap, backend, readback,
            new File(root, "t02_source_before"), source, 30_001L, false);
        backend.deactivate("T02_SOURCE_RESTORE_OFF");
        int[] off = renderAndCapture(engine, renderer, view, swap, readback,
            new File(root, "t02_source_off"), 0);
        int[] restored = runT02SingleSource(engine, renderer, view, swap, backend, readback,
            new File(root, "t02_source_restored"), source, 30_001L, false);
        require(!Arrays.equals(baseline, off) && Arrays.equals(baseline, restored),
            "T02_SOURCE_RESTORE_MISMATCH");
        System.out.println("T02_SOURCE_RESTORE=PASS OFF_DIFFERENT=true RESTART_EQUAL=true");
        System.out.println("T02_VISUAL_PROOF=PASS GPU_TIMING=NOT_MEASURED_READBACK_LOOP");
    }

    private static final class NoHitQuery implements SolumVfxSceneQuery {
        @Override public String getCapabilityId() { return "T02_NO_HIT"; }
        @Override public boolean traceSegment(
                float sx, float sy, float sz, float ex, float ey, float ez,
                SolumVfxSceneHit hit) {
            hit.clear();
            return false;
        }
    }

    private static void runMaterialContract(Engine engine, Renderer renderer, View view,
            SwapChain swap, SolumFilamentVfxBackend backend, Handler readback, File root,
            GroundQuery query, Camera camera) throws Exception {
        camera.lookAt(0,1.8,3,0,1.2,-1,0,1,0);
        view.setDithering(View.Dithering.NONE);
        SolumVfxRuntimeState state=new SolumVfxRuntimeState();
        SolumVfxRuntime runtime=new SolumVfxRuntime(SolumVfxContract.unavailable("MATERIAL_CONTRACT_HERO"),state);
        runtime.setBackend(backend);
        String[] atlases={"solum.ignition_rgba","effekseer_cc0.fire_sparks"};
        for(int a=0;a<atlases.length;a++) {
            SolumVfxRecipe recipe=SolumVfxMaterialContractFixture.recipe(atlases[a]);
            SolumVfxRecipeCompiler.Result compiled=new SolumVfxRecipeCompiler().compile(recipe);
            require(compiled.accepted(),"CONTRACT_COMPILE_"+compiled.reason);
            File frames=new File(root,"atlas_"+a);
            for(int f=0;f<66;f++) {
                contractDispatch(runtime,compiled.compiled,query,60000+a,10000+a*100+f);
                renderAndCapture(engine,renderer,view,swap,readback,frames,f);
            }
            require(state.backendErrors==0,"CONTRACT_BACKEND_ERROR");
            runtime.stopHero("CONTRACT_ATLAS_COMPLETE");
        }
        // Erosion isolation: same recipe/seed/frame/camera/opacity, threshold alone differs.
        int[][] pixels=new int[3][];
        pixels[0]=renderAndCapture(engine,renderer,view,swap,readback,new File(root,"mask_control"),0);
        for(int variant=0;variant<2;variant++) {
            SolumVfxSystem.MaterialDefinition m=SolumVfxMaterialContractFixture.material(atlases[0],
                SolumVfxSystem.BlendMode.ALPHA,SolumVfxSystem.AtlasPlayback.ANIMATED,true)
                .withSource("dissolve",SolumVfxParameterSource.constant(variant==0?0:.45f));
            SolumVfxSystem.Layer l=new SolumVfxSystem.Layer("mask_isolation",1,true,
                SolumVfxSystem.Space.WORLD,SolumVfxSystem.SpawnShape.POINT,
                SolumVfxSystem.RendererType.FLIPBOOK,SolumVfxSystem.SurfaceFilter.ANY,1,
                SolumVfxParameterSource.constant(1),SolumVfxParameterSource.constant(0),
                SolumVfxParameterSource.constant(1.4f),m,new SolumVfxSystem.Module[0],
                new SolumVfxSystem.EventBinding[0],"none",SolumVfxResourceCatalog.defaultMaskId(m.textureId),
                SolumVfxSystem.CoverageMode.QUAD);
            SolumVfxRecipe r=SolumVfxRecipe.heroProjectile().withDuration(2.5f)
                .withSystem(new SolumVfxSystem("mask_isolation",1,new SolumVfxSystem.Layer[]{l},"FILAMENT_VFX_LAYERED_V3"));
            SolumVfxCompiledRecipe compiled=new SolumVfxRecipeCompiler().compile(r).compiled;
            require(compiled!=null,"MASK_ISOLATION_COMPILE");
            for(int f=0;f<=12;f++) {
                contractDispatch(runtime,compiled,query,70000,20000+variant*100+f);
                if(f==12) pixels[variant+1]=renderAndCapture(engine,renderer,view,swap,readback,
                    new File(root,"mask_control"),variant+1);
                else renderOnly(engine,renderer,view,swap,f);
            }
            runtime.stopHero("MASK_CONTROL_RESET");
        }
        int full=0,eroded=0,removed=0;
        for(int i=0;i<pixels[0].length;i++) {
            boolean before=rgbDistance(pixels[0][i],pixels[1][i])>24;
            boolean after=rgbDistance(pixels[0][i],pixels[2][i])>24;
            if(before) full++; if(after) eroded++; if(before&&!after) removed++;
        }
        System.out.println("EROSION_PIXEL_PROOF FULL="+full+" ERODED="+eroded+" REMOVED="+removed
            +" SAME_OPACITY=1 SAME_FRAME=1 SAME_SEED=1");
        require(full>100 && removed>full/10 && eroded<full*.9,"EROSION_COVERAGE_NOT_PROVEN");
        require(state.backendErrors==0,"MATERIAL_CONTRACT_BACKEND_ERRORS");
        System.out.println("MATERIAL_CONTRACT_DEVICE=PASS ATLASES=2 RUNTIME_PATH=YES GPU_TIMING=NOT_MEASURED");
    }

    private static int rgbDistance(int a,int b) {
        return Math.abs(((a>>16)&255)-((b>>16)&255))+Math.abs(((a>>8)&255)-((b>>8)&255))
            +Math.abs((a&255)-(b&255));
    }

    private static void runMaterialFeatureProof(Engine engine, Renderer renderer, View view,
            SwapChain swap, SolumFilamentVfxBackend backend, Handler readback, File root,
            GroundQuery query, Camera camera) throws Exception {
        camera.lookAt(0,1.7,3.2,0,1.2,-1,0,1,0);
        view.setDithering(View.Dithering.NONE);
        String[] names={"full","without_opacity","without_emissive","without_alpha_remap",
            "without_normal","without_flow"};
        int[][] pixels=new int[names.length][];
        for(int variant=0;variant<names.length;variant++) {
            SolumVfxSystem.MaterialFeatureSet features=materialFeatureSet(variant-1);
            SolumVfxSystem.MaterialDefinition material=new SolumVfxSystem.MaterialDefinition(
                "feature_proof",1,SolumVfxColorSource.constant(.32f,.58f,1.0f,.92f),
                SolumVfxParameterSource.constant(1),SolumVfxParameterSource.constant(1),
                SolumVfxSystem.BlendMode.ALPHA,SolumVfxSystem.DepthBehavior.TEST_NO_WRITE,
                "effekseer_cc0.smoke01",1,1,SolumVfxParameterSource.constant(0),
                "effekseer_cc0.smoke01.alpha",false,false,false,false,false)
                .withLighting(SolumVfxSystem.LightingMode.SCENE_LIT,.62f)
                .withMaterialFeatures(features);
            SolumVfxSystem.Layer layer=new SolumVfxSystem.Layer("feature_proof",1,true,
                SolumVfxSystem.Space.WORLD,SolumVfxSystem.SpawnShape.POINT,
                SolumVfxSystem.RendererType.SPRITE,SolumVfxSystem.SurfaceFilter.ANY,3,
                SolumVfxParameterSource.constant(2.0f),SolumVfxParameterSource.constant(.02f),
                SolumVfxParameterSource.constant(.72f),material,new SolumVfxSystem.Module[]{
                    SolumVfxSystem.Module.scalar("volume",SolumVfxSystem.ModuleType.CROSS_PLANE_VOLUME,
                        SolumVfxParameterSource.constant(1)),
                    SolumVfxSystem.Module.scalar("roll",SolumVfxSystem.ModuleType.ANGULAR_VELOCITY,
                        SolumVfxParameterSource.constant(.12f))
                },new SolumVfxSystem.EventBinding[0],"none","effekseer_cc0.smoke01.alpha",
                SolumVfxSystem.CoverageMode.QUAD);
            SolumVfxRecipe recipe=SolumVfxRecipe.heroProjectile().withDuration(2.5f)
                .withSystem(new SolumVfxSystem("feature_proof_"+variant,1,
                    new SolumVfxSystem.Layer[]{layer},"FILAMENT_VFX_LAYERED_V3"));
            SolumVfxRecipeCompiler.Result compiled=new SolumVfxRecipeCompiler().compile(recipe);
            require(compiled.accepted(),"FEATURE_PROOF_COMPILE_"+variant+"_"+compiled.reason);
            backend.deactivate("FEATURE_VARIANT_RESET_"+variant);
            for(int frame=0;frame<=10;frame++) {
                backend.beginFrame(new SolumVfxFrameContext(30_000+variant*100+frame,1f/30,true,
                    query,0,1.7f,3.2f,0,-.15f,-1,.08f,.10f,.14f));
                SolumVfxDispatchResult receipt=backend.dispatchHero(new SolumVfxHeroRequest(
                    compiled.compiled,true,80_000L+variant,"MATERIAL_FEATURE_PROOF",
                    0,1.2f,-1,0,1,0,null));
                require(receipt.hasVisibleDraw(),"FEATURE_PROOF_NO_DRAW_"+variant);
                backend.endFrame();
                if(frame==10) pixels[variant]=renderAndCapture(engine,renderer,view,swap,readback,
                    new File(root,"material_feature_channels/"+names[variant]),frame);
                else renderOnly(engine,renderer,view,swap,frame);
            }
        }
        StringBuilder receipt=new StringBuilder();
        for(int variant=1;variant<names.length;variant++) {
            int changed=0;
            for(int pixel=0;pixel<pixels[0].length;pixel++)
                if(rgbDistance(pixels[0][pixel],pixels[variant][pixel])>3) changed++;
            require(changed>20,"FEATURE_CHANNEL_NO_PIXEL_EFFECT_"+names[variant]+"_"+changed);
            if(receipt.length()>0) receipt.append(',');
            receipt.append(names[variant]).append(':').append(changed);
        }
        require(backend.diagnosticStatus().contains("MATERIAL_FEATURE_MASK_31"),
            "FEATURE_BINDINGS_NOT_ALL_PHYSICAL_"+backend.diagnosticStatus());
        System.out.println("VFX_MATERIAL_FEATURE_SET_V2=PASS PHYSICAL_PIXEL_DELTAS="+receipt
            +" BOUND_MASK=31 REAL_FILAMENT_OUTPUT=YES GPU_TIMING=NOT_MEASURED_READBACK_LOOP");
    }

    /** omitted: -1 full, 0 opacity, 1 emissive, 2 remap, 3 normal, 4 flow. */
    private static SolumVfxSystem.MaterialFeatureSet materialFeatureSet(int omitted) {
        return SolumVfxSystem.MaterialFeatureSet.of(
            omitted==0?"none":"effekseer_cc0.trail03.alpha",
            omitted==1?"none":"effekseer_cc0.gradient01",
            omitted==2?"none":"effekseer_cc0.alpha_remap01",
            omitted==3?"none":"effekseer_cc0.normal03",
            omitted==4?"none":"effekseer_cc0.flow03",
            omitted==0?0:.88f,omitted==1?0:1.4f,omitted==2?0:.46f,
            omitted==3?0:.82f,omitted==4?0:.10f,0,0);
    }

    private static void contractDispatch(SolumVfxRuntime runtime,SolumVfxCompiledRecipe recipe,
            GroundQuery query,long event,long frame) {
        runtime.beginFrame(new SolumVfxFrameContext(frame,1f/30,true,query,0,1.8f,3,0,-.15f,-1));
        runtime.requestHero(new SolumVfxHeroRequest(recipe,true,event,"MATERIAL_CONTRACT",0,1,-1,
            0,1,0,null,100L,SolumVfxSpaceBindings.legacy("contract",event,0,1,-1)));
        runtime.endFrame();
    }

    private static final class RecordingWorldEffectSink implements SolumVfxWorldEffectSink {
        int requests;
        SolumVfxWorldEffectRequest last;

        @Override public Result request(SolumVfxWorldEffectRequest request) {
            require(request != null, "T02_RUNTIME_WORLD_REQUEST_NULL");
            require(request.type == SolumVfxWorldEffectRequest.Type.SURFACE_REACTION,
                "T02_RUNTIME_WORLD_REQUEST_TYPE_MISMATCH");
            requests++;
            last = request;
            return Result.ACCEPTED;
        }
    }

    private static void runT02Runtime(
            Engine engine, Renderer renderer, View view, SwapChain swap,
            SolumFilamentVfxBackend backend, Handler readback, File root, GroundQuery query)
            throws Exception {
        view.setDithering(View.Dithering.NONE);
        SolumVfxRecipeCompiler.Result result = new SolumVfxRecipeCompiler().compile(
            SolumVfxRecipe.reactiveImpact());
        require(result.accepted(), "T02_RUNTIME_REACTIVE_RECIPE_REJECTED");
        SolumVfxRuntimeState state = new SolumVfxRuntimeState();
        SolumVfxRuntime runtime = new SolumVfxRuntime(
            SolumVfxContract.unavailable("T02_HERO_ONLY_PROOF"), state);
        RecordingWorldEffectSink sink = new RecordingWorldEffectSink();
        runtime.setBackend(backend);
        runtime.setWorldEffectSink(sink);

        runT02RuntimeEvent(engine, renderer, view, swap, runtime, readback,
            new File(root, "t02_runtime_hit_a"), query, result.compiled, 40_001L);
        System.err.println("T02_RUNTIME_FIRST_RECEIPT SINK=" + sink.requests
            + " REQUESTS=" + state.worldEffectRequests
            + " ACCEPTED=" + state.worldEffectAccepted
            + " QUERY_OUTCOMES=" + state.v2QueryImpactOutcomes
            + " LAST_IMPACT=" + state.lastImpactOutcome
            + " LAST_WORLD=" + state.lastWorldEffect
            + " BACKEND_ERRORS=" + state.backendErrors);
        System.err.flush();
        require(sink.requests == 1 && state.worldEffectRequests == 1
                && state.worldEffectAccepted == 1
                && state.v2QueryImpactOutcomes > 0,
            "T02_RUNTIME_FIRST_HIT_NOT_RELAYED_ONCE");
        require(sink.last != null && sink.last.sourceRevision == 40_001L
                && close(sink.last.positionY, 0.02f)
                && close(sink.last.normalX, 0) && close(sink.last.normalY, 1)
                && close(sink.last.normalZ, 0)
                && "STONE".equals(sink.last.surfaceSemanticId),
            "T02_RUNTIME_FIRST_HIT_PAYLOAD_MISMATCH");

        runtime.stopHero("T02_RUNTIME_DUPLICATE_RESET");
        runT02RuntimeEvent(engine, renderer, view, swap, runtime, readback,
            new File(root, "t02_runtime_duplicate_a"), query, result.compiled, 40_001L);
        require(sink.requests == 1 && state.worldEffectDuplicatesSuppressed > 0,
            "T02_RUNTIME_DUPLICATE_EVENT_RELAYED");

        runtime.stopHero("T02_RUNTIME_MISS_RESET");
        runT02RuntimeEvent(engine, renderer, view, swap, runtime, readback,
            new File(root, "t02_runtime_miss"), new NoHitQuery(), result.compiled, 40_002L);
        require(sink.requests == 1 && state.worldEffectRequests == 1
                && state.lastImpactOutcome.contains("QUERY_MISS_NO_COLLISION_EVENT"),
            "T02_RUNTIME_MISS_RELAYED_WORLD_EVENT");

        runtime.stopHero("T02_RUNTIME_NEW_EVENT_RESET");
        runT02RuntimeEvent(engine, renderer, view, swap, runtime, readback,
            new File(root, "t02_runtime_hit_b"), query, result.compiled, 40_003L);
        require(sink.requests == 2 && state.worldEffectRequests == 2
                && sink.last.sourceRevision == 40_003L,
            "T02_RUNTIME_NEW_EVENT_NOT_RELAYED");

        runtime.stopHero("T02_RUNTIME_ABA_RESET");
        runT02RuntimeEvent(engine, renderer, view, swap, runtime, readback,
            new File(root, "t02_runtime_replay_a"), query, result.compiled, 40_001L);
        require(sink.requests == 2 && state.worldEffectDuplicatesSuppressed >= 2,
            "T02_RUNTIME_A_B_A_DUPLICATE_RELAYED");
        require(state.backendErrors == 0 && !state.backendFaultLatched,
            "T02_RUNTIME_BACKEND_FAULT");
        System.out.println("T02_RUNTIME_INTEGRATION=PASS QUERY_HIT=true QUERY_MISS=true"
            + " WORLD_REQUESTS=" + state.worldEffectRequests
            + " ACCEPTED=" + state.worldEffectAccepted
            + " DUPLICATES_SUPPRESSED=" + state.worldEffectDuplicatesSuppressed
            + " A_B_A=PASS PAYLOAD=PASS");
    }

    private static void runT02RuntimeEvent(
            Engine engine, Renderer renderer, View view, SwapChain swap,
            SolumVfxRuntime runtime, Handler readback, File output,
            SolumVfxSceneQuery query, SolumVfxCompiledRecipe compiled, long eventRevision)
            throws Exception {
        for (int frame = 0; frame < 7; frame++) {
            runtime.beginFrame(new SolumVfxFrameContext(
                eventRevision * 10 + frame, 1.0f / 24.0f, true, query,
                0, 2.4f, 8.2f, 0, -0.08f, -1));
            runtime.requestHero(new SolumVfxHeroRequest(
                compiled, true, eventRevision, "T02_RUNTIME",
                0, 1.2f, -1, 0, -1, 0, null, 100L,
                SolumVfxSpaceBindings.legacy(
                    "t02_runtime_owner", eventRevision, 0, 1.2f, -1)));
            runtime.endFrame();
            if (frame == 6) {
                renderAndCapture(engine, renderer, view, swap, readback, output, frame);
            } else {
                renderOnly(engine, renderer, view, swap, frame);
            }
        }
    }

    private static int[] runT02Space(Engine engine, Renderer renderer, View view, SwapChain swap,
            SolumFilamentVfxBackend backend, Handler readback, File output, GroundQuery query,
            SolumVfxSystem.Space space, T02TransformMode mode) throws Exception {
        backend.deactivate("T02_SPACE_RESET_" + space);
        SolumVfxCompiledRecipe compiled = t02SpaceRecipe(space);
        int[] result = null;
        for (int frame = 0; frame < 5; frame++) {
            T02TransformMode applied = frame == 0 ? T02TransformMode.REFERENCE : mode;
            SolumVfxSpaceBindings bindings = t02Bindings(
                space, applied, 10_000L + space.ordinal());
            SolumVfxSpacePose emitter = bindings.entity;
            backend.beginFrame(new SolumVfxFrameContext(frame, 1.0f / 24.0f, true, query,
                0, 2.4f, 8.2f, 0, -0.08f, -1));
            SolumVfxDispatchResult receipt = backend.dispatchHero(new SolumVfxHeroRequest(
                compiled, true, 10_000L + space.ordinal(), "T02_" + space,
                emitter.positionX, emitter.positionY, emitter.positionZ,
                0, 0, -1, null, 100L, bindings));
            backend.endFrame();
            require(receipt.hasVisibleDraw(), "T02_SPACE_NO_DRAW_" + space);
            if (frame == 4) result = renderAndCapture(engine, renderer, view, swap, readback, output, frame);
            else renderOnly(engine, renderer, view, swap, frame);
        }
        require(result != null, "T02_SPACE_NO_CAPTURE_" + space);
        return result;
    }

    /** Controlled renderer isolation proof; NOT original Actor/Niagara admission. */
    private static void runComponentResources(Engine engine, Renderer renderer, View view,
            SwapChain swap, SolumFilamentVfxBackend backend, Handler readback, File output,
            GroundQuery query) throws Exception {
        SolumVfxCompiledRecipe recipe = t02SpaceRecipe(SolumVfxSystem.Space.WORLD);
        SolumFilamentVfxBackend.HeroComponentResources a=backend.createHeroComponent(recipe);
        SolumFilamentVfxBackend.HeroComponentResources b=backend.createHeroComponent(recipe);
        require(a.nativeEntityForProof()!=b.nativeEntityForProof(),"COMPONENT_NATIVE_ENTITY_SHARED");
        SolumFilamentHeroVfxPresenter.Capacity capacity=SolumFilamentHeroVfxPresenter.Capacity.forRecipe(recipe);
        require(a.uploadBytesForProof()==capacity.uploadBytes && b.uploadBytesForProof()==capacity.uploadBytes,
            "COMPONENT_CAPACITY_ENVELOPE_MISMATCH");
        require(capacity.vertices==3 && capacity.indices==3,"QUAD_COMPONENT_CLONED_MAXIMUM_INDEXED_BUFFERS");
        boolean capacityDenied=false;
        try {new SolumFilamentHeroVfxPresenter.Capacity(0,3,3);}catch(IllegalArgumentException expected){capacityDenied=true;}
        require(capacityDenied,"ZERO_COMPONENT_CAPACITY_ADMITTED");
        final boolean[] wrongThread={false};
        Thread foreign=new Thread(()->{try {a.supports(recipe);}catch(IllegalStateException expected){wrongThread[0]=true;}});
        foreign.start();foreign.join();require(wrongThread[0],"COMPONENT_FOREIGN_THREAD_ACCEPTED");
        boolean providerFrozen=false;
        try {backend.setPreparedMaterialProvider(null);}catch(IllegalStateException expected){providerFrozen=true;}
        require(providerFrozen,"LIVE_COMPONENT_PROVIDER_REBOUND");
        SolumVfxRuntimeState state=new SolumVfxRuntimeState();
        SolumVfxRuntime runtime=new SolumVfxRuntime(SolumVfxContract.unavailable("COMPONENT_RESOURCE_DIAGNOSTIC"),state);
        runtime.setBackend(backend);
        require(backend.supportsHero(recipe),"LEGACY_RESOURCE_PREPARATION_FAILED");
        require(!a.supports(t02SpaceRecipe(SolumVfxSystem.Space.WORLD)), "COMPONENT_RECIPE_REBIND_ALLOWED");
        int[] empty=renderAndCapture(engine,renderer,view,swap,readback,new File(output,"component_resources"),0);
        int[] both=null;
        for(int f=1;f<=8;f++) {
            runtime.beginFrame(new SolumVfxFrameContext(90000+f,1f/24,true,query,0,2.4f,8.2f,0,-.08f,-1));
            long eventA=f<5?81001:81003;
            runtime.requestHero(componentResourceRequest(recipe,eventA,-1.5f),a);
            runtime.requestHero(componentResourceRequest(recipe,81002,1.5f),b);
            if(f==5)require(b.ageForProof()>a.ageForProof()+.1f,"COMPONENT_RESTART_RESET_OTHER_CLOCK");
            if(f==8) {
                float age=b.ageForProof();boolean duplicate=false;
                try {b.dispatch(componentResourceRequest(recipe,81002,1.5f));}
                catch(IllegalStateException expected){duplicate=true;}
                require(duplicate && age==b.ageForProof(),"COMPONENT_DUPLICATE_MUTATED_CLOCK");
                long dispatched=state.backendDispatches;
                runtime.requestHero(componentResourceRequest(recipe,81002,1.5f),new SolumVfxBackend.HeroComponent() {
                    @Override public boolean equals(Object ignored){return true;}
                    @Override public int hashCode(){return 0;}
                    public boolean supports(SolumVfxCompiledRecipe value){throw new AssertionError("FOREIGN_COMPONENT_SUPPORT_CALLED");}
                    public SolumVfxDispatchResult dispatch(SolumVfxHeroRequest value){throw new AssertionError("FOREIGN_COMPONENT_EXECUTED");}
                    public void deactivate(String reason){} public void close(){}
                });
                require(state.backendDispatches==dispatched,"FOREIGN_COMPONENT_COUNTED_AS_EXECUTED");
            }
            runtime.endFrame();
            require(state.backendErrors==0,"COMPONENT_RESOURCE_RUNTIME_FAILURE_"+state.backendDiagnosticStatus);
            if(f==8)both=renderAndCapture(engine,renderer,view,swap,readback,new File(output,"component_resources"),1);
            else renderOnly(engine,renderer,view,swap,f);
        }
        require(both!=null && changedPixels(empty,both)>20,"COMPONENT_RESOURCES_NO_VISIBLE_RESULT");
        a.close(); require(!backend.ownsHeroComponent(a) && backend.ownsHeroComponent(b),"COMPONENT_RELEASE_CROSSED_OWNER");
        boolean stale=false;
        try {a.supports(recipe);}catch(IllegalStateException expected){stale=true;}
        require(stale,"COMPONENT_RELEASED_HANDLE_ACCEPTED");
        runtime.beginFrame(new SolumVfxFrameContext(90009,1f/24,true,query,0,2.4f,8.2f,0,-.08f,-1));
        runtime.requestHero(componentResourceRequest(recipe,81002,1.5f),b);
        runtime.endFrame(); require(state.backendErrors==0,"SURVIVOR_COMPONENT_FAILURE_"+state.backendLastErrorMessage);
        int[] survivor=renderAndCapture(engine,renderer,view,swap,readback,new File(output,"component_resources"),2);
        require(changedPixels(empty,survivor)>20,"SURVIVOR_COMPONENT_DISAPPEARED");
        runtime.stopHero("COMPONENT_RESOURCE_RESTORE");
        int[] restored=renderAndCapture(engine,renderer,view,swap,readback,new File(output,"component_resources"),3);
        require(changedPixels(empty,restored)==0,"COMPONENT_RESOURCES_RESTORE_FAILED");
        b.close(); b.close();
        SolumFilamentVfxBackend.HeroComponentResources staleNative=backend.createHeroComponent(recipe);
        engine.getRenderableManager().destroy(staleNative.nativeEntityForProof());
        boolean nativeRejected=false;
        try {staleNative.supports(recipe);}catch(IllegalStateException expected){nativeRejected=true;}
        require(nativeRejected,"COMPONENT_STALE_NATIVE_GENERATION_ACCEPTED");staleNative.close();
        int[] legacy=null;
        // Match the already-proven survivor's location and eight-frame buildup,
        // not its mature output against an invisible first spawn frame at origin.
        for(int f=0;f<8;f++) {
            runtime.beginFrame(new SolumVfxFrameContext(90010+f,1f/24,true,query,0,2.4f,8.2f,0,-.08f,-1));
            runtime.requestHero(componentResourceRequest(recipe,81004,1.5f));runtime.endFrame();
            require(state.backendErrors==0,"LEGACY_AFTER_COMPONENT_RELEASE_FAILED_"+state.backendLastErrorMessage);
            if(f==7)legacy=renderAndCapture(engine,renderer,view,swap,readback,new File(output,"component_resources"),4);
            else renderOnly(engine,renderer,view,swap,f);
        }
        require(changedPixels(empty,legacy)>20,"LEGACY_AFTER_COMPONENT_RELEASE_INVISIBLE");
        runtime.stopHero("LEGACY_RESOURCE_RESTORE");
        int[] legacyRestore=renderAndCapture(engine,renderer,view,swap,readback,new File(output,"component_resources"),5);
        require(changedPixels(empty,legacyRestore)==0,"LEGACY_RESOURCE_RESTORE_FAILED");
        System.out.println("COMPONENT_RESOURCES_DEVICE=PASS COMPONENTS=2 CANONICAL_RUNTIME=YES INDEPENDENT_NATIVE_ENTITIES=YES CLOCK_RESTART_ISOLATED=YES DUPLICATE_REJECTED=YES WRONG_THREAD_REJECTED=YES STALE_NATIVE_REJECTED=YES CAPACITY=RECIPE_BOUNDED RELEASE_SURVIVOR=YES RESTORE=YES SOURCE_ACTOR_PARITY=NOT_TESTED");
    }

    private static void runSourceDeactivation(Engine engine, Renderer renderer, View view,
            SwapChain swap, SolumFilamentVfxBackend backend, Handler readback, File output,
            GroundQuery query) throws Exception {
        SolumVfxRecipe base=SolumVfxRecipe.heroProjectile();
        SolumVfxSystem.Layer seed=null;
        for(SolumVfxSystem.Layer layer:base.system.layers)
            if(layer.renderer==SolumVfxSystem.RendererType.SPRITE){seed=layer;break;}
        require(seed!=null,"SOURCE_DEACTIVATION_FIXTURE_SPRITE_MISSING");
        SolumVfxSystem.Layer layer=new SolumVfxSystem.Layer("source_deactivation_control",1,true,
            SolumVfxSystem.Space.WORLD,SolumVfxSystem.SpawnShape.POINT,
            SolumVfxSystem.RendererType.SPRITE,SolumVfxSystem.SurfaceFilter.ANY,14,
            SolumVfxParameterSource.constant(.5f),SolumVfxParameterSource.constant(0),
            SolumVfxParameterSource.constant(.2f),seed.material,new SolumVfxSystem.Module[]{
                SolumVfxSystem.Module.scalar("source_rate",SolumVfxSystem.ModuleType.SPAWN_RATE,
                    SolumVfxParameterSource.constant(25)),
                SolumVfxSystem.Module.scalar("source_clock",SolumVfxSystem.ModuleType.PARTICLE_STATE_CLOCK,
                    SolumVfxParameterSource.constant(SolumVfxParticleClock.KILL))},
            new SolumVfxSystem.EventBinding[0],seed.meshResourceId,seed.maskResourceId);
        SolumVfxRecipeCompiler.Result compiled=new SolumVfxRecipeCompiler().compile(
            base.withSystem(base.system.withLayers(new SolumVfxSystem.Layer[]{layer})));
        require(compiled.accepted(),"SOURCE_DEACTIVATION_RECIPE_REJECTED:"+compiled.reason);
        SolumFilamentVfxBackend.HeroComponentResources component=backend.createHeroComponent(compiled.compiled);
        final boolean[] resetControl={false};
        SolumVfxRuntime.OwnerCurrentDataSource currentLifecycle=new SolumVfxRuntime.OwnerCurrentDataSource() {
            public boolean accepts(String pin,SolumVfxRuntime.OwnerDataKind kind) {
                return "component".equals(pin)&&kind==SolumVfxRuntime.OwnerDataKind.OBJECT
                    ||"reset".equals(pin)&&kind==SolumVfxRuntime.OwnerDataKind.BOOL;
            }
            public void read(String pin,SolumVfxRuntime.OwnerDataCell value) {
                if("component".equals(pin))value.reference(component);else value.bool(resetControl[0]);
            }
        };
        SolumVfxRuntime.BoundOwnerData lifecycleData=new SolumVfxRuntime.BoundOwnerData(
            new SolumVfxRuntime.OwnerDataInstruction[]{
                new SolumVfxRuntime.OwnerDataInstruction("component",SolumVfxRuntime.OwnerDataKind.OBJECT,
                    SolumVfxRuntime.OwnerDataOp.CURRENT,new String[0],null,null),
                new SolumVfxRuntime.OwnerDataInstruction("reset",SolumVfxRuntime.OwnerDataKind.BOOL,
                    SolumVfxRuntime.OwnerDataOp.CURRENT,new String[0],null,null)},currentLifecycle);
        SolumVfxRuntime.OwnerLifecycleActions lifecycleNative=new SolumVfxRuntime.OwnerLifecycleActions(
            new SolumVfxRuntime.OwnerLifecycleCall[]{
                new SolumVfxRuntime.OwnerLifecycleCall("activate","Activate","a.in","component","reset","a.then"),
                new SolumVfxRuntime.OwnerLifecycleCall("deactivate","Deactivate","d.in","component",null,"d.then")});
        SolumVfxRuntime.OwnerNativeDataActions lifecycleActions=new SolumVfxRuntime.OwnerNativeDataActions(
            new SolumVfxRuntime.OwnerNativeDataCall[]{
                new SolumVfxRuntime.OwnerNativeDataCall("activate","Activate","a.in",new String[]{"component","reset"}),
                new SolumVfxRuntime.OwnerNativeDataCall("deactivate","Deactivate","d.in",new String[]{"component"})},
            lifecycleData,lifecycleNative);
        SolumVfxRuntime.BoundOwnerExecution lifecycleOwner=new SolumVfxRuntime.BoundOwnerExecution(
            new SolumVfxRuntime.OwnerExecutionInput[]{
                new SolumVfxRuntime.OwnerExecutionInput("a.in","activate","Activate",null),
                new SolumVfxRuntime.OwnerExecutionInput("d.in","deactivate","Deactivate",null)},
            new SolumVfxRuntime.OwnerExecutionRoute[]{
                new SolumVfxRuntime.OwnerExecutionRoute("activate",new String[]{"a.in"}),
                new SolumVfxRuntime.OwnerExecutionRoute("deactivate",new String[]{"d.in"}),
                new SolumVfxRuntime.OwnerExecutionRoute("a.then",new String[0]),
                new SolumVfxRuntime.OwnerExecutionRoute("d.then",new String[0])},lifecycleActions);
        component.bindSourceClockLifecycle(lifecycleOwner);
        SolumVfxRuntime runtime=new SolumVfxRuntime(SolumVfxContract.unavailable("SOURCE_DEACTIVATION_CONTROL"),new SolumVfxRuntimeState());
        runtime.setBackend(backend);
        File frames=new File(output,"source_deactivation");
        int[] empty=renderAndCapture(engine,renderer,view,swap,readback,frames,0);
        int[] alive=null,stopped=null,expired=null;
        JSONArray history=new JSONArray();
        try {
            runtime.beginFrame(new SolumVfxFrameContext(90999,.1f,true,query,0,2.4f,8.2f,0,-.08f,-1));
            runtime.requestHero(componentResourceRequest(compiled.compiled,771,0),component);
            runtime.endFrame();
            require(component.sourceClockBirthsForProof()==0 && component.sourceClockAliveForProof()==0,
                "BOUND_CONTROLLER_AUTO_ACTIVATED");
            lifecycleOwner.resume("activate");
            for(int f=0;f<=7;f++) {
                // Live component input, not a stop timestamp embedded in the request.
                if(f==2) lifecycleOwner.resume("deactivate");
                runtime.beginFrame(new SolumVfxFrameContext(91000+f,.1f,true,query,0,2.4f,8.2f,0,-.08f,-1));
                runtime.requestHero(new SolumVfxHeroRequest(compiled.compiled,true,771,"SOURCE_DEACTIVATION_CONTROL",
                    0,.1f,-1,0,0,-1,null,100L,
                    SolumVfxSpaceBindings.legacy("SOURCE_DEACTIVATION_CONTROL",771,0,.1f,-1)),component);
                runtime.endFrame();
                history.put(new JSONObject().put("frame",f).put("age",component.ageForProof())
                    .put("births",component.sourceClockBirthsForProof()).put("alive",component.sourceClockAliveForProof()));
                if(f==1) {alive=renderAndCapture(engine,renderer,view,swap,readback,frames,1);
                    require(component.sourceClockBirthsForProof()==2,"SOURCE_ACTIVE_SPAWN_COUNT_WRONG");
                    lifecycleOwner.resume("activate"); // Already active + reset=false is idempotent.
                }
                if(f==2) {stopped=renderAndCapture(engine,renderer,view,swap,readback,frames,2);
                    require(component.sourceClockBirthsForProof()==2 && component.sourceClockAliveForProof()==2,
                        "INACTIVE_FABRICATED_NEW_BIRTH_OR_KILLED_SURVIVOR");}
                if(f==7)expired=renderAndCapture(engine,renderer,view,swap,readback,frames,3);
                require(component.sourceClockBirthsForProof()<=2,"SPAWN_AFTER_SOURCE_DEACTIVATION");
                if(f!=1 && f!=2 && f!=7)renderOnly(engine,renderer,view,swap,f);
            }
            require(changedPixels(empty,alive)>0 && changedPixels(empty,stopped)>0,"SOURCE_DEACTIVATION_VISIBLE_CONTROL_MISSING");
            require(component.sourceClockAliveForProof()==0 && changedPixels(empty,expired)==0,"SOURCE_PARTICLES_FAILED_TO_EXPIRE");
            resetControl[0]=true;
            lifecycleOwner.resume("activate");
            for(int f=8;f<=9;f++) {
                runtime.beginFrame(new SolumVfxFrameContext(91000+f,.1f,true,query,0,2.4f,8.2f,0,-.08f,-1));
                runtime.requestHero(new SolumVfxHeroRequest(compiled.compiled,true,771,"SOURCE_DEACTIVATION_CONTROL",
                    0,.1f,-1,0,0,-1,null,100L,
                    SolumVfxSpaceBindings.legacy("SOURCE_DEACTIVATION_CONTROL",771,0,.1f,-1)),component);
                runtime.endFrame();
                history.put(new JSONObject().put("frame",f).put("age",component.ageForProof())
                    .put("births",component.sourceClockBirthsForProof()).put("alive",component.sourceClockAliveForProof()));
                renderOnly(engine,renderer,view,swap,f);
            }
            require(component.ageForProof()==.1f && component.sourceClockBirthsForProof()==4
                && component.sourceClockAliveForProof()==2,"LIVE_SOURCE_RESET_FAILED");
            boolean foreignRejected=false;
            try {component.requireCurrent(null);}catch(IllegalStateException expected) {
                foreignRejected="vfx_component_lifecycle_foreign_owner".equals(expected.getMessage());}
            require(foreignRejected,"SOURCE_CONTROLLER_FOREIGN_OWNER_ACCEPTED");
            lifecycleOwner.resume("deactivate");resetControl[0]=false;
            boolean resumeRejected=false;
            try {lifecycleOwner.resume("activate");}catch(IllegalStateException expected) {
                resumeRejected="vfx_source_controller_resume_without_reset_unverified".equals(expected.getMessage());}
            require(resumeRejected && component.sourceClockBirthsForProof()==4
                && component.sourceClockAliveForProof()==2,"UNKNOWN_RESUME_EXECUTED_OR_KILLED_PARTICLES");
        } finally {lifecycleOwner.close();component.close();runtime.stopHero("SOURCE_DEACTIVATION_RESTORE");}
        int[] restored=renderAndCapture(engine,renderer,view,swap,readback,frames,4);
        require(changedPixels(empty,restored)==0,"SOURCE_DEACTIVATION_RESTORE_FAILED");
        Files.write(new File(output,"truth.json").toPath(),new JSONObject()
            .put("status","LIVE_SOURCE_EMISSION_STOP_RESET_SCOPED_PASS").put("history",history)
            .put("live_component_stop_and_reset",true)
            .put("canonical_typed_lifecycle_to_real_component",true)
            .put("autoactivation",false).put("already_active_reset_false_idempotent",true)
            .put("foreign_owner_rejected",true).put("unknown_resume_rejected_before_effects",true)
            .put("survivors_after_deactivation",2).put("new_births_after_deactivation",0)
            .put("expiration_and_restore",true).put("scope","Controlled finite Kill/fixed-rate source-clock profile;not original Actor/controller or full Niagara scheduler/Warrior parity")
            .toString(2).getBytes(StandardCharsets.UTF_8));
    }

    private static SolumVfxHeroRequest componentResourceRequest(SolumVfxCompiledRecipe recipe,long revision,float x) {
        return new SolumVfxHeroRequest(recipe,true,revision,"COMPONENT_DIAGNOSTIC",x,.1f,-1,
            0,0,-1,null,100L,SolumVfxSpaceBindings.legacy("COMPONENT_DIAGNOSTIC",revision,x,.1f,-1));
    }

    private static int changedPixels(int[] a,int[] b) {
        require(a.length==b.length,"COMPONENT_CAPTURE_SIZE_CHANGED");
        int n=0;for(int i=0;i<a.length;i++)if(rgbDistance(a[i],b[i])>12)n++;return n;
    }

    private static SolumVfxCompiledRecipe t02SpaceRecipe(SolumVfxSystem.Space space) {
        SolumVfxRecipe base = SolumVfxRecipe.groundSummon();
        SolumVfxSystem.Layer source = base.system.layers[2];
        SolumVfxSystem.Layer layer = new SolumVfxSystem.Layer(source.id, source.revision,
            true, space, SolumVfxSystem.SpawnShape.BRANCHED_LINE, source.renderer,
            source.surfaceFilter, source.budget, source.lifetime, source.spawnRadius,
            source.size, source.material, source.modules, source.events,
            source.meshResourceId, source.maskResourceId, source.coverageMode);
        SolumVfxRecipeCompiler.Result result = new SolumVfxRecipeCompiler().compile(
            base.withSystem(base.system.withLayers(new SolumVfxSystem.Layer[] {layer})));
        require(result.accepted(), "T02_SPACE_RECIPE_REJECTED_" + space);
        return result.compiled;
    }

    private static SolumVfxSpaceBindings t02Bindings(
            SolumVfxSystem.Space changedSpace, T02TransformMode mode, long revision) {
        final String owner = "t02_same_owner";
        SolumVfxSpacePose base = SolumVfxSpacePose.identity(owner, revision, 0, 0.1f, -1);
        SolumVfxSpacePose changed = base;
        if (mode == T02TransformMode.TRANSLATION_ONLY) {
            changed = SolumVfxSpacePose.identity(owner, revision + 1, 1.6f, 0.1f, -1);
        } else if (mode == T02TransformMode.ROTATION_ONLY) {
            changed = new SolumVfxSpacePose(owner, revision + 1,
                SolumVfxSpacePose.Availability.LIVE, 0, 0.1f, -1,
                0, 0, -1, 0, 1, 0, 1, 0, 0);
        }
        boolean changedNow = mode == T02TransformMode.TRANSLATION_ONLY
            || mode == T02TransformMode.ROTATION_ONLY;
        SolumVfxSpacePose entity = changedNow && (changedSpace == SolumVfxSystem.Space.WORLD
                || changedSpace == SolumVfxSystem.Space.ENTITY) ? changed : base;
        SolumVfxSpacePose socket = changedNow && changedSpace == SolumVfxSystem.Space.SOCKET
            ? changed : base;
        SolumVfxSpacePose parent = changedNow && changedSpace == SolumVfxSystem.Space.PARENT
            ? changed : base;
        return new SolumVfxSpaceBindings(entity, socket, parent);
    }

    private static void assertT02PoseCoordinates() {
        float[] point = new float[3];
        SolumVfxSpacePose base = SolumVfxSpacePose.identity(
            "t02_same_owner", 1, 0, 0.1f, -1);
        base.transformPoint(0, 0, 1, point);
        require(close(point[0], 0) && close(point[1], 0.1f) && close(point[2], 0),
            "T02_BASE_COORDINATE_MISMATCH");
        SolumVfxSpacePose translated = SolumVfxSpacePose.identity(
            "t02_same_owner", 2, 1.6f, 0.1f, -1);
        translated.transformPoint(0, 0, 1, point);
        require(close(point[0], 1.6f) && close(point[1], 0.1f) && close(point[2], 0),
            "T02_TRANSLATION_COORDINATE_MISMATCH");
        SolumVfxSpacePose rotated = new SolumVfxSpacePose("t02_same_owner", 2,
            SolumVfxSpacePose.Availability.LIVE, 0, 0.1f, -1,
            0, 0, -1, 0, 1, 0, 1, 0, 0);
        rotated.transformPoint(0, 0, 1, point);
        require(close(point[0], 1) && close(point[1], 0.1f) && close(point[2], -1),
            "T02_ROTATION_COORDINATE_MISMATCH");
        require(base.ownerId.equals(translated.ownerId) && base.ownerId.equals(rotated.ownerId)
                && base.revision + 1 == translated.revision
                && base.revision + 1 == rotated.revision,
            "T02_OWNER_OR_REVISION_MISMATCH");
        System.out.println("T02_POSE_COORDINATES=PASS SAME_OWNER=true REVISION_ON_CHANGE=true");
    }

    private static SolumVfxDispatchResult runT02Query(
            Engine engine, Renderer renderer, View view, SwapChain swap,
            SolumFilamentVfxBackend backend, Handler readback, File output,
            SolumVfxSceneQuery query, SolumVfxCompiledRecipe compiled, long event) throws Exception {
        SolumVfxDispatchResult last = null;
        for (int frame = 0; frame < 7; frame++) {
            backend.beginFrame(new SolumVfxFrameContext(frame, 1.0f / 24.0f, true, query,
                0, 2.4f, 8.2f, 0, -0.08f, -1));
            last = backend.dispatchHero(new SolumVfxHeroRequest(compiled, true, event, "T02_QUERY",
                0, 1.2f, -1, 0, -1, 0, null, 100L,
                SolumVfxSpaceBindings.legacy("t02_query", event, 0, 1.2f, -1)));
            backend.endFrame();
            if (frame == 6) renderAndCapture(engine, renderer, view, swap, readback, output, frame);
            else renderOnly(engine, renderer, view, swap, frame);
        }
        require(last != null, "T02_QUERY_NO_RECEIPT");
        return last;
    }

    private static int[] runT02SingleSource(Engine engine, Renderer renderer, View view,
            SwapChain swap, SolumFilamentVfxBackend backend, Handler readback, File output,
            SolumVfxCompiledRecipe compiled, long event, boolean moved) throws Exception {
        SolumVfxSpaceBindings bindings = t02Bindings(SolumVfxSystem.Space.SOCKET,
            moved ? T02TransformMode.TRANSLATION_ONLY : T02TransformMode.REFERENCE, event);
        backend.beginFrame(new SolumVfxFrameContext(1, 1.0f / 24.0f, true, new NoHitQuery(),
            0, 2.4f, 8.2f, 0, -0.08f, -1));
        SolumVfxDispatchResult receipt = backend.dispatchHero(new SolumVfxHeroRequest(
            compiled, true, event, "T02_RESTORE", bindings.entity.positionX,
            bindings.entity.positionY, bindings.entity.positionZ, 0, 0, -1, null, 100L, bindings));
        backend.endFrame();
        require(receipt.hasVisibleDraw(), "T02_SOURCE_NO_DRAW");
        return renderAndCapture(engine, renderer, view, swap, readback, output, 0);
    }

    private static void beginAcceptedCaptureFrame(Renderer renderer,SwapChain swap,int frame)
            throws Exception {
        beginFrameForProof(renderer, swap, frame);
        if(meadowCore!=null) {
            meadowCore.getEnvironmentAdapter().setCloudPresentedFrameIdentity(
                meadowCore.getPresentedFrames()+(++meadowCaptureFrames));
            require(meadowCore.getEnvironmentAdapter().renderEnvironmentInsideAcceptedFrame(WIDTH,HEIGHT),
                "MEADOW_CLOUD_FRAME_INCOMPLETE");
        }
    }

    private static void renderOnly(Engine engine, Renderer renderer, View view, SwapChain swap, int frame)
            throws Exception {
        beginAcceptedCaptureFrame(renderer,swap,frame);
        renderer.render(view);
        renderer.endFrame();
        // Unlike an Activity frame loop, this headless proof has no display compositor to drain
        // the previous submission. Retire it before advancing deterministic VFX time.
        engine.flushAndWait();
    }

    static int[] renderAndCapture(
            Engine engine, Renderer renderer, View view, SwapChain swap,
            Handler readback, File output, int frame) throws Exception {
        // Sparse acceptance keeps the same simulation and camera, only avoiding unused PNGs.
        // Paired runtime/space tests still retain their full immutable readbacks.
        if ("1".equals(System.getenv("SOLUM_VFX_PROOF_STILLS"))
                && ("acceptance".equals(System.getenv("SOLUM_VFX_PROOF_PHASE"))
                    || "smoke".equals(System.getenv("SOLUM_VFX_PROOF_PHASE"))
                    || "lightning_impact".equals(System.getenv("SOLUM_VFX_PROOF_PHASE")))) {
            String family = output.getName();
            int chosen = family.equals("lightning_frames") ? 1
                : family.equals("smoke_frames") ? 35
                : family.equals("fire_frames") ? 22
                : family.equals("smoke_direct") ? 0 : 8;
            if (frame != chosen) {
                renderOnly(engine, renderer, view, swap, frame);
                return new int[0];
            }
        }
        if (!output.isDirectory() && !output.mkdirs()) {
            throw new IllegalStateException("CAPTURE_DIRECTORY_UNAVAILABLE_" + output);
        }
        ByteBuffer pixels = READBACK_PIXELS;
        pixels.clear();
        CountDownLatch done = new CountDownLatch(1);
        beginAcceptedCaptureFrame(renderer,swap,frame);
        renderer.render(view);
        renderer.readPixels(0, 0, WIDTH, HEIGHT,
            new Texture.PixelBufferDescriptor(pixels,
                Texture.Format.RGBA, Texture.Type.UBYTE,
                1, 0, 0, 0, readback, done::countDown));
        renderer.endFrame();
        engine.flushAndWait();
        if (!done.await(10, TimeUnit.SECONDS)) {
            throw new IllegalStateException("READBACK_TIMEOUT_" + frame);
        }
        pixels.rewind();
        if(reelRaw!=null&&output.equals(reelRawDirectory)) {
            reelRaw.write(frame,pixels);pixels.rewind();
            if(!reelRaw.sample(frame))return new int[0];
        }
        int[] argb = READBACK_ARGB;
        for (int index = 0; index < argb.length; index++) {
            int r = pixels.get() & 255;
            int g = pixels.get() & 255;
            int b = pixels.get() & 255;
            int a = pixels.get() & 255;
            argb[index] = a << 24 | r << 16 | g << 8 | b;
        }
        writeCapturePng(output,frame,argb);
        // READBACK_ARGB is reused by the next capture. Paired proof images need independent
        // immutable snapshots, otherwise the comparison can trivially compare the same array.
        return argb.clone();
    }

    private static void writeCapturePng(File output,int frame,int[] argb) throws Exception {
        Bitmap bitmap = Bitmap.createBitmap(argb, WIDTH, HEIGHT, Bitmap.Config.ARGB_8888);
        File target = new File(output, String.format("frame_%03d.png", frame));
        try (FileOutputStream stream = new FileOutputStream(target)) {
            bitmap.compress(Bitmap.CompressFormat.PNG, 100, stream);
        } finally {
            bitmap.recycle();
        }
    }

    /**
     * Headless swap chains can reject immediately consecutive frames while the prior Vulkan
     * present retires. Proof-only bounded pacing avoids classifying that presentation back
     * pressure as an event/space failure; it does not alter VFX state or simulated time.
     */
    private static void beginFrameForProof(Renderer renderer, SwapChain swap, int frame)
            throws Exception {
        for (int attempt = 0; attempt < 8; attempt++) {
            if (renderer.beginFrame(swap, System.nanoTime())) return;
            Thread.sleep(4L);
        }
        throw new IllegalStateException("FRAME_REJECTED_AFTER_RETRY_" + frame);
    }

    private static double percentile(double[] values, double fraction) {
        int index = Math.max(0, Math.min(values.length - 1,
            (int)Math.ceil(values.length * fraction) - 1));
        return values[index];
    }

    private static boolean close(float actual, float expected) {
        return Math.abs(actual - expected) <= 1.0e-4f;
    }

    private static void require(boolean value, String reason) {
        if (!value) throw new IllegalStateException(reason);
    }
}
