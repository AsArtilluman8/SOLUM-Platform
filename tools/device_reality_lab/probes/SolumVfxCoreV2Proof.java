package com.solum.engine.vfx;

import android.content.res.AssetManager;
import android.graphics.Bitmap;
import android.os.Handler;
import android.os.HandlerThread;

import com.google.android.filament.Camera;
import com.google.android.filament.ColorGrading;
import com.google.android.filament.SolumSourceViewColorGrading;
import com.google.android.filament.Engine;
import com.google.android.filament.EntityManager;
import com.google.android.filament.Filament;
import com.google.android.filament.LightManager;
import com.google.android.filament.IndirectLight;
import com.google.android.filament.Renderer;
import com.google.android.filament.Scene;
import com.google.android.filament.SwapChain;
import com.google.android.filament.SwapChainFlags;
import com.google.android.filament.Texture;
import com.google.android.filament.View;
import com.google.android.filament.Viewport;
import com.google.android.filament.Box;
import com.google.android.filament.Material;
import com.google.android.filament.MaterialInstance;
import com.google.android.filament.VertexBuffer;
import com.google.android.filament.IndexBuffer;
import com.google.android.filament.RenderableManager;

import java.io.FileOutputStream;
import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import java.nio.FloatBuffer;
import java.nio.ShortBuffer;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.Paths;
import org.json.JSONObject;
import java.util.Arrays;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.TimeUnit;

/** Physical Vulkan/Mali proof of the one production VFX Core V2 Filament presenter. */
public final class SolumVfxCoreV2Proof {
    private static final int WIDTH = controlDimension("SOLUM_VFX_CONTROL_WIDTH");
    private static final int HEIGHT = controlDimension("SOLUM_VFX_CONTROL_HEIGHT");
    private static int controlDimension(String name) {
        String review=System.getenv(name.endsWith("WIDTH")?"SOLUM_VFX_REVIEW_WIDTH":"SOLUM_VFX_REVIEW_HEIGHT");
        if(review!=null) {
            if(System.getenv("SOLUM_VFX_STUDIO_PROJECTS")==null)throw new IllegalArgumentException("REVIEW_VIEWPORT_CONTEXT");
            int size=Integer.parseInt(review);
            if(size<384||size>1280)throw new IllegalArgumentException("REVIEW_VIEWPORT_RANGE");
            return size;
        }
        if(!"1".equals(System.getenv("SOLUM_VFX_STUDIO_CONTROL")))return 384;
        String raw=System.getenv(name);int size=raw==null?384:Integer.parseInt(raw);
        if(size<384||size>1280)throw new IllegalArgumentException("CONTROL_VIEWPORT_RANGE");
        return size;
    }
    private static final int CLEAR_R = 3;
    private static final int CLEAR_G = 5;
    private static final int CLEAR_B = 9;

    private static final class Capture {
        String name;
        int[] argb;
        int changed;
        int maximum;
        long hash;
        double p50;
        double p95;
        double cpuP50;
        String status;
    }

    private static final class FixedSurfaceQuery implements SolumVfxSceneQuery {
        SolumVfxRecipe.SurfaceSemantic surface = SolumVfxRecipe.SurfaceSemantic.STONE;
        boolean certifiedPlane;

        @Override public boolean supportsDecalPlane(float x,float y,float z,
                float nx,float ny,float nz,float radius) {
            return certifiedPlane && Float.isFinite(radius) && radius>0
                && Math.abs(y-.03f)<.001f && Math.abs(nx)<.001f && ny>.999f && Math.abs(nz)<.001f
                && Math.abs(x)+radius<=6 && z-radius>=-8 && z+radius<=3;
        }

        @Override public String getCapabilityId() { return "V2_PROOF_GROUND_RAY"; }

        @Override public boolean traceSegment(
                float sx, float sy, float sz, float ex, float ey, float ez,
                SolumVfxSceneHit hit) {
            hit.clear();
            if(certifiedPlane) {
                float dy=ey-sy;
                if(!Float.isFinite(dy)||Math.abs(dy)<1e-7f)return false;
                float t=(.03f-sy)/dy;
                if(!(t>=0&&t<=1))return false;
                float x=sx+(ex-sx)*t,z=sz+(ez-sz)*t;
                if(!(Math.abs(x)<=6&&z>=-8&&z<=3))return false;
                hit.set(t,x,.03f,z,0,1,0);
                hit.setSemanticIds(surface.name(),"PROOF_"+surface.name());
                return true;
            }
            hit.set(0.72f, ex, 0.03f, ez, 0, 1, 0);
            hit.setSemanticIds(surface.name(), "PROOF_" + surface.name());
            return true;
        }
    }

    /** The query certificate and these two triangles share identical finite bounds. */
    private static final class ReceiverPlane implements AutoCloseable {
        final Engine engine; final Scene scene; final int entity;
        final Material material; final MaterialInstance instance;
        final VertexBuffer vertices; final IndexBuffer indices;
        ReceiverPlane(Engine engine,Scene scene,Path payload)throws Exception {
            this.engine=engine;this.scene=scene;
            byte[] bytes=Files.readAllBytes(payload);
            ByteBuffer buffer=ByteBuffer.allocateDirect(bytes.length).order(ByteOrder.nativeOrder());
            buffer.put(bytes).flip();
            material=new Material.Builder().payload(buffer,bytes.length).build(engine);
            instance=material.createInstance();
            boolean lit=material.getRequiredAttributes().contains(VertexBuffer.VertexAttribute.TANGENTS);
            int stride=lit?28:12;
            VertexBuffer.Builder builder=new VertexBuffer.Builder().vertexCount(4).bufferCount(1)
                .attribute(VertexBuffer.VertexAttribute.POSITION,0,VertexBuffer.AttributeType.FLOAT3,0,stride);
            if(lit)builder.attribute(VertexBuffer.VertexAttribute.TANGENTS,0,VertexBuffer.AttributeType.FLOAT4,12,stride);
            vertices=builder.build(engine);
            FloatBuffer data=ByteBuffer.allocateDirect(4*stride).order(ByteOrder.nativeOrder()).asFloatBuffer();
            float[] positions={-6,.03f,-8,6,.03f,-8,6,.03f,3,-6,.03f,3};
            for(int v=0;v<4;v++) {
                data.put(positions,v*3,3);
                // Unit quaternion Rx(-pi/2): local +Z normal -> world +Y.
                if(lit)data.put(new float[]{-.70710677f,0,0,.70710677f});
            }
            data.flip();
            vertices.setBufferAt(engine,0,data);
            indices=new IndexBuffer.Builder().indexCount(6).bufferType(IndexBuffer.Builder.IndexType.USHORT).build(engine);
            ShortBuffer ids=ByteBuffer.allocateDirect(12).order(ByteOrder.nativeOrder()).asShortBuffer();
            ids.put(new short[]{0,2,1,0,3,2}).flip();indices.setBuffer(engine,ids);
            entity=EntityManager.get().create();
            new RenderableManager.Builder(1).geometry(0,RenderableManager.PrimitiveType.TRIANGLES,vertices,indices)
                .material(0,instance).boundingBox(new Box(0,.03f,-2.5f,6,.01f,5.5f))
                .culling(false).castShadows(false).receiveShadows(false).build(engine,entity);
            scene.addEntity(entity);
        }
        public void close() {
            scene.removeEntity(entity);engine.destroyEntity(entity);EntityManager.get().destroy(entity);
            engine.destroyVertexBuffer(vertices);engine.destroyIndexBuffer(indices);
            engine.destroyMaterialInstance(instance);engine.destroyMaterial(material);
        }
    }

    public static void main(String[] args) throws Exception {
        Thread.setDefaultUncaughtExceptionHandler((thread,error)->{
            error.printStackTrace(System.err);
            System.err.flush();
            System.exit(1);
        });
        if(args.length==2&&"--project-admission".equals(args[0])) {
            validateProjectAdmission(Paths.get(args[1]));
            return;
        }
        if (args.length < 2) throw new IllegalArgumentException("APK_AND_OUTPUT_REQUIRED");
        AssetManager assets = AssetManager.class.getDeclaredConstructor().newInstance();
        Object apkCookie=AssetManager.class.getMethod("addAssetPath", String.class).invoke(assets, args[0]);
        Object overlayCookie=args.length>2?AssetManager.class.getMethod("addAssetPath",String.class).invoke(assets,args[2]):null;
        String expectedEnergy=System.getenv("SOLUM_VFX_EXPECTED_ENERGY_SHA");
        if(expectedEnergy!=null) {
            java.security.MessageDigest hash=java.security.MessageDigest.getInstance("SHA-256");
            try(java.io.InputStream input=assets.open("env/p63/vfx/hero/solum_vfx_hero_energy_v1.filamat")) {
                byte[] buffer=new byte[8192];int count;
                while((count=input.read(buffer))!=-1)hash.update(buffer,0,count);
            }
            StringBuilder actual=new StringBuilder();for(byte value:hash.digest())actual.append(String.format(java.util.Locale.US,"%02x",value&255));
            System.out.println("PROJECT_MATERIAL_ADMISSION APK_COOKIE="+apkCookie+" OVERLAY_COOKIE="+overlayCookie
                +" EXPECTED="+expectedEnergy+" ACTUAL="+actual);
            require(expectedEnergy.equals(actual.toString()),"PROJECT_ACTUAL_MATERIAL_HASH_MISMATCH");
        }
        Filament.init();
        Engine engine = Engine.create(Engine.Backend.VULKAN);
        if (engine == null) throw new IllegalStateException("VULKAN_ENGINE_CREATE_FAILED");
        Scene scene = engine.createScene();
        int sunEntity = EntityManager.get().create();
        new LightManager.Builder(LightManager.Type.SUN)
            .color(1.0f, 0.97f, 0.92f)
            .intensity(100_000.0f)
            .direction(0.0f, -1.0f, -0.25f)
            .castShadows(false)
            .build(engine, sunEntity);
        scene.addEntity(sunEntity);
        Renderer renderer = engine.createRenderer();
        Renderer.ClearOptions clear = new Renderer.ClearOptions();
        clear.clear = true;
        clear.clearColor = new float[] {
            CLEAR_R / 255.0f, CLEAR_G / 255.0f, CLEAR_B / 255.0f, 1.0f};
        renderer.setClearOptions(clear);
        int cameraEntity = EntityManager.get().create();
        Camera camera = engine.createCamera(cameraEntity);
        camera.setProjection(48, (double)WIDTH/HEIGHT, 0.1, 100, Camera.Fov.VERTICAL);
        camera.lookAt(0, 2.3, 7.5, 0, 0.75, -0.8, 0, 1, 0);
        explicitControlCamera(camera);
        camera.setExposure(16, 1.0f / 125, 100);
        View view = engine.createView();
        view.setScene(scene);
        view.setCamera(camera);
        view.setViewport(new Viewport(0, 0, WIDTH, HEIGHT));
        if("1".equals(System.getenv("SOLUM_VFX_STUDIO_BLOOM"))) {
            require(System.getenv("SOLUM_VFX_STUDIO_PROJECTS")!=null,"STUDIO_BLOOM_CONTEXT");
            View.BloomOptions bloom=view.getBloomOptions();bloom.enabled=true;view.setBloomOptions(bloom);
        }
        // Explicit still-only comparison through the existing public ToneMapper bridge.
        // The default branch and all production view settings remain unchanged.
        ColorGrading diagnosticGrading=null;
        String diagnosticProfile=System.getenv("SOLUM_VFX_STUDIO_VIEW_PROFILE");
        if(diagnosticProfile!=null && !"FILAMENT_DEFAULT".equals(diagnosticProfile)) {
            require("UE51_CONSTRUCTOR".equals(diagnosticProfile)
                && System.getenv("SOLUM_VFX_STUDIO_PROJECTS")!=null
                && !"1".equals(System.getenv("SOLUM_VFX_STUDIO_RECORD"))
                && !"1".equals(System.getenv("SOLUM_VFX_STUDIO_CONTROL"))
                && !"1".equals(System.getenv("SOLUM_VFX_STUDIO_WARM")),"STUDIO_VIEW_PROFILE_SCOPE");
            diagnosticGrading=SolumSourceViewColorGrading.ue51ConstructorProfile(engine);
            view.setColorGrading(diagnosticGrading);
        }
        System.out.println("STUDIO_VIEW_PROFILE="+(diagnosticProfile==null?"FILAMENT_DEFAULT":diagnosticProfile)
            +" AUTHOR_VIEW_PARITY=UNAVAILABLE");
        // Cold mechanics comparison only: remove temporal display dithering in
        // BOTH reference and candidate, never alter production view settings.
        if("1".equals(System.getenv("SOLUM_VFX_STUDIO_WARM"))||"1".equals(System.getenv("SOLUM_VFX_STUDIO_CONTROL"))
                ||"1".equals(System.getenv("SOLUM_VFX_STUDIO_DYNAMIC_DEFAULTS")))view.setDithering(View.Dithering.NONE);
        SwapChain swap = engine.createSwapChain(WIDTH, HEIGHT, SwapChainFlags.CONFIG_READABLE);
        SolumFilamentHeroVfxPresenter.Capacity referenceCapacity=studioReferenceCapacity();
        SolumFilamentHeroVfxPresenter presenter = referenceCapacity==null
            ? new SolumFilamentHeroVfxPresenter(assets, engine, scene)
            : new SolumFilamentHeroVfxPresenter(assets,engine,scene,referenceCapacity,false);
        HandlerThread readbackThread = new HandlerThread("SolumVfxV2Readback");
        readbackThread.start();
        Handler readback = new Handler(readbackThread.getLooper());
        FixedSurfaceQuery query = new FixedSurfaceQuery();
        String projectRoot=System.getenv("SOLUM_VFX_AUTHORING_PROJECT");
        if(projectRoot!=null) {
            try {
                runProjectResources(engine,renderer,view,swap,presenter,readback,args[1],query,Paths.get(projectRoot),assets);
            } finally {
                presenter.release();
                readbackThread.quitSafely();
                if(diagnosticGrading!=null) {
                    view.setColorGrading(null);
                    engine.destroyColorGrading(diagnosticGrading);
                }
                engine.destroyCameraComponent(cameraEntity);
                EntityManager.get().destroy(cameraEntity);
                engine.destroyEntity(sunEntity);
                EntityManager.get().destroy(sunEntity);
                engine.destroy();
            }
            System.exit(0);
            return;
        }
        long event = 100;

        Capture off = run(engine, renderer, view, swap, presenter, readback,
            args[1], "00_OFF", null, query, event++, 8, false, null);
        Capture projectile = run(engine, renderer, view, swap, presenter, readback,
            args[1], "01_PROJECTILE", SolumVfxRecipe.heroProjectile(), query,
            event++, 19, false, off.argb);
        Capture summon = run(engine, renderer, view, swap, presenter, readback,
            args[1], "02_GROUND_SUMMON_WORLD_LATCH", SolumVfxRecipe.groundSummon(), query,
            event++, 23, true, off.argb);
        query.surface = SolumVfxRecipe.SurfaceSemantic.STONE;
        Capture stone = run(engine, renderer, view, swap, presenter, readback,
            args[1], "03_REACTIVE_STONE", SolumVfxRecipe.reactiveImpact()
                .withSurface(SolumVfxRecipe.SurfaceSemantic.STONE), query,
            event++, 13, false, off.argb);
        query.surface = SolumVfxRecipe.SurfaceSemantic.METAL;
        Capture metal = run(engine, renderer, view, swap, presenter, readback,
            args[1], "04_REACTIVE_METAL", SolumVfxRecipe.reactiveImpact()
                .withSurface(SolumVfxRecipe.SurfaceSemantic.METAL), query,
            event++, 13, false, off.argb);
        query.surface = SolumVfxRecipe.SurfaceSemantic.WATER;
        Capture water = run(engine, renderer, view, swap, presenter, readback,
            args[1], "05_REACTIVE_WATER", SolumVfxRecipe.reactiveImpact()
                .withSurface(SolumVfxRecipe.SurfaceSemantic.WATER), query,
            event++, 13, false, off.argb);
        Capture restore = run(engine, renderer, view, swap, presenter, readback,
            args[1], "06_SOURCE_RESTORE", null, query, event++, 8, false, off.argb);

        long stateModelEvent = event++;
        Capture statelessModel = run(engine, renderer, view, swap, presenter, readback,
            args[1], "06A_V3_STATELESS_MODEL", stateModelRecipe(false), query,
            stateModelEvent, 18, false, off.argb);
        Capture statefulModel = run(engine, renderer, view, swap, presenter, readback,
            args[1], "06B_V3_STATEFUL_MODEL", stateModelRecipe(true), query,
            stateModelEvent, 18, false, off.argb);
        double stateModelSsim = globalSsim(statelessModel.argb, statefulModel.argb);
        require(statelessModel.status.contains("_STATELESS_12_STATEFUL_0_"),
            "V3_STATELESS_RECEIPT_INVALID_" + statelessModel.status);
        require(statefulModel.status.contains("_STATELESS_0_STATEFUL_12_"),
            "V3_STATEFUL_RECEIPT_INVALID_" + statefulModel.status);
        require(stateModelSsim >= 0.990,
            "V3_STATE_MODEL_VISUAL_PARITY_" + stateModelSsim);
        System.out.println("V3_STATE_MODEL=PASS SSIM=" + stateModelSsim
            + " STATELESS_CPU_P50_MS=" + statelessModel.cpuP50
            + " STATEFUL_CPU_P50_MS=" + statefulModel.cpuP50
            + " STATELESS_GPU_P50_MS=" + statelessModel.p50
            + " STATEFUL_GPU_P50_MS=" + statefulModel.p50);
        presenter.deactivate("STATE_MODEL_COMPLETE");

        int stoneMetalDiff = pixelDifference(stone.argb, metal.argb);
        int stoneWaterDiff = pixelDifference(stone.argb, water.argb);
        int metalWaterDiff = pixelDifference(metal.argb, water.argb);
        require(off.changed == 0, "OFF_NOT_EMPTY_" + off.changed);
        require(restore.changed == 0, "RESTORE_STALE_" + restore.changed);
        require(projectile.changed >= 40, "PROJECTILE_NOT_VISIBLE_" + projectile.changed);
        require(summon.changed >= 80, "SUMMON_NOT_VISIBLE_" + summon.changed);
        require(stone.changed >= 25 && metal.changed >= 25 && water.changed >= 25,
            "REACTIVE_VARIANT_NOT_VISIBLE");
        require(stoneMetalDiff >= 30 && stoneWaterDiff >= 30 && metalWaterDiff >= 30,
            "SURFACE_VARIANTS_NOT_STRUCTURALLY_DISTINCT_"
                + stoneMetalDiff + "_" + stoneWaterDiff + "_" + metalWaterDiff);
        System.out.println("V2_SURFACE_PIXEL_DIFF_STONE_METAL=" + stoneMetalDiff);
        System.out.println("V2_SURFACE_PIXEL_DIFF_STONE_WATER=" + stoneWaterDiff);
        System.out.println("V2_SURFACE_PIXEL_DIFF_METAL_WATER=" + metalWaterDiff);
        System.out.println("V2_INCREMENTAL_GPU_MS_PROJECTILE=" + delta(projectile.p50, off.p50));
        System.out.println("V2_INCREMENTAL_GPU_MS_SUMMON=" + delta(summon.p50, off.p50));
        System.out.println("V2_INCREMENTAL_GPU_MS_REACTIVE_MAX="
            + delta(Math.max(stone.p50, Math.max(metal.p50, water.p50)), off.p50));

        SolumVfxContract weatherContract = SolumVfxContractLoader.load(assets);
        SolumFilamentVfxBackend weatherBackend =
            new SolumFilamentVfxBackend(assets, engine, scene);
        Capture weatherOff = runWeather(
            engine, renderer, view, swap, weatherBackend, weatherContract, readback,
            args[1], "07_WEATHER_OFF", null, query, event++, 7, null);
        Capture rain = runWeather(
            engine, renderer, view, swap, weatherBackend, weatherContract, readback,
            args[1], "08_RAIN_REGRESSION", "Rain", query, event++, 12, weatherOff.argb);
        Capture snow = runWeather(
            engine, renderer, view, swap, weatherBackend, weatherContract, readback,
            args[1], "09_SNOW_REGRESSION", "Snow", query, event++, 12, weatherOff.argb);
        Capture dust = runWeather(
            engine, renderer, view, swap, weatherBackend, weatherContract, readback,
            args[1], "10_DUST_REGRESSION", "Dust", query, event++, 12, weatherOff.argb);
        Capture weatherRestore = runWeather(
            engine, renderer, view, swap, weatherBackend, weatherContract, readback,
            args[1], "11_WEATHER_RESTORE", null, query, event++, 7, weatherOff.argb);
        require(weatherRestore.changed == 0,
            "WEATHER_RESTORE_STALE_" + weatherRestore.changed);
        require(rain.changed >= 40 && snow.changed >= 40 && dust.changed >= 40,
            "WEATHER_REGRESSION_NOT_VISIBLE_"
                + rain.changed + "_" + snow.changed + "_" + dust.changed);
        require(pixelDifference(rain.argb, snow.argb) >= 40
                && pixelDifference(rain.argb, dust.argb) >= 40
                && pixelDifference(snow.argb, dust.argb) >= 40,
            "WEATHER_SYSTEMS_NOT_DISTINCT");
        System.out.println("V2_WEATHER_INCREMENTAL_GPU_MS_RAIN="
            + delta(rain.p50, weatherOff.p50));
        System.out.println("V2_WEATHER_INCREMENTAL_GPU_MS_SNOW="
            + delta(snow.p50, weatherOff.p50));
        System.out.println("V2_WEATHER_INCREMENTAL_GPU_MS_DUST="
            + delta(dust.p50, weatherOff.p50));
        System.out.println("VFX_RAIN_SNOW_DUST_REGRESSION=PASS");

        SolumVfxRecipe sharedQuadRecipe = withSpriteCoverage(
            SolumVfxRecipe.reactiveEnvironmental(), SolumVfxSystem.CoverageMode.QUAD);
        SolumVfxRecipe sharedCutoutRecipe = withSpriteCoverage(
            SolumVfxRecipe.reactiveEnvironmental(),
            SolumVfxSystem.CoverageMode.CUTOUT_DIAMOND);
        Capture independent = runIndependent(
            engine, renderer, view, scene, swap, weatherBackend, assets, readback,
            args[1], "12_V3_INDEPENDENT_EVENTS", sharedQuadRecipe, query,
            event, 8, 20, weatherOff.argb);
        Capture sharedQuad = runShared(
            engine, renderer, view, swap, weatherBackend, readback,
            args[1], "13_V3_SHARED_QUAD", sharedQuadRecipe, query,
            event, 8, 20, weatherOff.argb);
        event += 32;
        Capture sharedCutout = runShared(
            engine, renderer, view, swap, weatherBackend, readback,
            args[1], "14_V3_SHARED_CUTOUT", sharedCutoutRecipe, query,
            event, 8, 20, weatherOff.argb);
        double cutoutMae = meanAbsoluteError(sharedQuad.argb, sharedCutout.argb);
        double cutoutSsim = globalSsim(sharedQuad.argb, sharedCutout.argb);
        double cutoutGpuDelta = delta(sharedCutout.p50, sharedQuad.p50);
        require(sharedQuad.changed >= 120,
            "V3_SHARED_EVENTS_NOT_VISIBLE_" + sharedQuad.changed);
        require(sharedQuad.status.contains("_EVENTS_8_")
                && sharedQuad.status.contains("_ONE_DRAW_1_")
                && sharedQuad.status.contains("_STATELESS_")
                && !sharedQuad.status.contains("_STATELESS_0_"),
            "V3_SHARED_EXECUTION_RECEIPT_INVALID_" + sharedQuad.status);
        System.out.println("V3_SHARED_EVENT_POOL=PASS EVENTS=8 DRAW_CALLS=1 STATUS="
            + sharedQuad.status);
        double sharedParity = globalSsim(independent.argb, sharedQuad.argb);
        require(sharedParity >= 0.990,
            "V3_SHARED_INDEPENDENT_VISUAL_PARITY_" + sharedParity);
        System.out.println("V3_SHARED_VS_INDEPENDENT=PASS SSIM=" + sharedParity
            + " DRAWS=8->1 CPU_P50_MS=" + independent.cpuP50 + "->" + sharedQuad.cpuP50
            + " GPU_P50_MS=" + independent.p50 + "->" + sharedQuad.p50);
        System.out.println("V3_COVERAGE_QUAD_P50_MS=" + sharedQuad.p50
            + " CUTOUT_P50_MS=" + sharedCutout.p50
            + " DELTA_MS=" + cutoutGpuDelta
            + " SSIM=" + cutoutSsim + " MAE=" + cutoutMae);
        boolean cutoutQualityPass = cutoutSsim >= 0.990 && cutoutMae <= 1.5;
        boolean cutoutPerformancePass = cutoutGpuDelta < -0.15;
        System.out.println("V3_CUTOUT_PHYSICAL_VERDICT="
            + (cutoutQualityPass && cutoutPerformancePass ? "KEEP" : "KILL_OR_DEFER")
            + " QUALITY=" + (cutoutQualityPass ? "PASS" : "FAIL")
            + " PERFORMANCE=" + (cutoutPerformancePass ? "PASS" : "FAIL"));
        Capture v3Restore = runWeather(
            engine, renderer, view, swap, weatherBackend, weatherContract, readback,
            args[1], "15_V3_SOURCE_RESTORE", null, query, event++, 7, weatherOff.argb);
        require(v3Restore.changed == 0, "V3_RESTORE_STALE_" + v3Restore.changed);
        System.out.println("VFX_CORE_V3_PHYSICAL_SHARED_PROOF=PASS");
        weatherBackend.release();
        System.out.println("VFX_CORE_V2_PHYSICAL_PROOF=PASS");

        presenter.release();
        readbackThread.quitSafely();
        if(diagnosticGrading!=null) {
            view.setColorGrading(null);
            engine.destroyColorGrading(diagnosticGrading);
        }
        engine.destroyCameraComponent(cameraEntity);
        EntityManager.get().destroy(cameraEntity);
        engine.destroyEntity(sunEntity);
        EntityManager.get().destroy(sunEntity);
        engine.destroy();
        System.exit(0);
    }

    /** Only resource mechanics: same geometry/material, red vs green source texture, then indexed mesh. */
    private static void runProjectResources(Engine engine,Renderer renderer,View view,SwapChain swap,
            SolumFilamentHeroVfxPresenter presenter,Handler readback,String output,FixedSurfaceQuery query,
            Path root,AssetManager assets) throws Exception {
        if(System.getenv("SOLUM_VFX_STUDIO_PROJECTS")!=null) {
            runStudioReview(engine,renderer,view,swap,presenter,readback,output,query,root,
                Paths.get(System.getenv("SOLUM_VFX_STUDIO_PROJECTS")),assets);
            return;
        }
        if("1".equals(System.getenv("SOLUM_VFX_AUTHORING_EXAMPLES"))) {
            runProjectExamples(engine,renderer,view,swap,presenter,readback,output,query,root);
            return;
        }
        if("1".equals(System.getenv("SOLUM_VFX_AUTHORING_VIDEO"))) {
            runProjectVideo(engine,renderer,view,swap,presenter,readback,output,query,root);
            return;
        }
        if("1".equals(System.getenv("SOLUM_VFX_AUTHORING_CURVES"))) {
            runProjectCurves(engine,renderer,view,swap,presenter,readback,output,query,root);
            return;
        }
        Path receiptFile=Paths.get(output).resolve("project_gpu_receipt.json");
        boolean uvDebug="1".equals(System.getenv("SOLUM_VFX_AUTHORING_UV_DEBUG"));
        JSONObject receipt=new JSONObject().put("status","STARTED").put("owner","SolumVfxCoreV2Proof")
            .put("scope","PROJECT_RESOURCE_MECHANICS_ONLY").put("performance_verdict","NOT_MEASURED")
            .put("visual_quality_verdict","NOT_APPLICABLE_DIAGNOSTIC_PATTERN")
            .put("width",WIDTH).put("height",HEIGHT).put("frames_per_state",8).put("timestep",.035);
        Files.write(receiptFile,receipt.toString(2).getBytes("UTF-8"));
        try {
            SolumVfxResourceCatalog.Resource red=projectTexture(root,"red.png","proof.red");
            SolumVfxResourceCatalog.Resource green=projectTexture(root,"green.png","proof.green");
            SolumVfxResourceCatalog.Resource atlas=projectTexture(root,"atlas.png","proof.atlas");
            SolumVfxResourceCatalog.Resource erosion=SolumVfxProjectResources.texture(root,"erosion.png","proof.erosion",
                SolumVfxResourceCatalog.MaterialPath.NONE,SolumVfxResourceCatalog.ColorSpace.LINEAR_DATA,
                SolumVfxResourceCatalog.AlphaSemantic.DATA_MASK,SolumVfxResourceCatalog.Wrap.CLAMP);
            SolumVfxResourceCatalog.Resource mesh=SolumVfxProjectResources.mesh(root,"triangle.svxm","proof.triangle",3,3,
                SolumVfxResourceCatalog.MeshCoordinateBasis.SOLUM_Y_UP);
            Path manifest=root.resolve("resources.svfxpack");
            SolumVfxResourceManifest.save(root,manifest,new SolumVfxResourceCatalog.Resource[]{red,
                SolumVfxProjectResources.maskView(red),green,SolumVfxProjectResources.maskView(green),mesh,
                erosion,SolumVfxProjectResources.maskView(erosion),atlas,SolumVfxProjectResources.maskView(atlas)},
                "SOLUM original bounded RGB texture and indexed triangle controls; no AAA/parity/performance claim");
            SolumVfxResourceManifest.Pack pack=SolumVfxResourceManifest.load(root,manifest);
            try(AutoCloseable scope=pack.activate()) {
                try {
                receipt.put("stage","BASELINE");Files.write(receiptFile,receipt.toString(2).getBytes("UTF-8"));
                Capture baseline=run(engine,renderer,view,swap,presenter,readback,output,"00_BASELINE",null,query,900,8,false,null);
                receipt.put("gpu_executed",true);
                SolumVfxRecipe redRecipe=projectRecipe(red,null), greenRecipe=projectRecipe(green,null);
                // Save/reopen is in the actual path consumed by the renderer, not a detached host assertion.
                SolumVfxAuthoringApi api=new SolumVfxAuthoringApi();
                require(api.apply(redRecipe),api.status());
                Path document=root.resolve("effect.svfx");require(api.saveToFile(document,api.documentRevision()),api.status());
                SolumVfxAuthoringApi reopened=new SolumVfxAuthoringApi();
                require(reopened.loadFromFile(document,reopened.documentRevision()),reopened.status());
                receipt.put("stage","RED_TEXTURE");Files.write(receiptFile,receipt.toString(2).getBytes("UTF-8"));
                Capture redCapture=run(engine,renderer,view,swap,presenter,readback,output,"01_RED",reopened.recipe(),query,900,8,false,baseline.argb);
                int redAssignments=presenter.verifyActiveMaterialAssignments();require(redAssignments>0,"PROJECT_RED_NATIVE_ASSIGNMENT_MISSING");
                receipt.put("stage","GREEN_TEXTURE");Files.write(receiptFile,receipt.toString(2).getBytes("UTF-8"));
                Capture greenCapture=run(engine,renderer,view,swap,presenter,readback,output,"02_GREEN",greenRecipe,query,900,8,false,baseline.argb);
                int greenAssignments=presenter.verifyActiveMaterialAssignments();require(greenAssignments>0,"PROJECT_GREEN_NATIVE_ASSIGNMENT_MISSING");
                receipt.put("stage","INDEXED_MESH");Files.write(receiptFile,receipt.toString(2).getBytes("UTF-8"));
                Capture meshCapture=run(engine,renderer,view,swap,presenter,readback,output,"03_MESH",projectRecipe(red,mesh),query,900,8,false,baseline.argb);
                int meshAssignments=presenter.verifyActiveMaterialAssignments();require(meshAssignments>0,"PROJECT_MESH_NATIVE_ASSIGNMENT_MISSING");
                receipt.put("stage","EROSION_MASK");Files.write(receiptFile,receipt.toString(2).getBytes("UTF-8"));
                Capture eroded=run(engine,renderer,view,swap,presenter,readback,output,"04_EROSION",projectErosionRecipe(red,erosion),query,900,8,false,baseline.argb);
                int erosionAssignments=presenter.verifyActiveMaterialAssignments();require(erosionAssignments>0,"PROJECT_EROSION_ASSIGNMENT_MISSING");
                receipt.put("stage","ANIMATED_ATLAS");Files.write(receiptFile,receipt.toString(2).getBytes("UTF-8"));
                Capture atlasEarly=run(engine,renderer,view,swap,presenter,readback,output,"05_ATLAS_EARLY",projectAtlasRecipe(atlas),query,900,1,false,baseline.argb);
                float earlyAge=presenter.componentAge();
                JSONObject earlyGeometry=projectAtlasState(presenter);
                Capture atlasLate=run(engine,renderer,view,swap,presenter,readback,output,"06_ATLAS_LATE",projectAtlasRecipe(atlas),query,900,24,false,baseline.argb);
                float lateAge=presenter.componentAge();
                JSONObject lateGeometry=projectAtlasState(presenter);
                int atlasAssignments=presenter.verifyActiveMaterialAssignments();require(atlasAssignments>0,"PROJECT_ATLAS_ASSIGNMENT_MISSING");
                Capture restore=run(engine,renderer,view,swap,presenter,readback,output,"07_RESTORE",null,query,907,8,false,baseline.argb);
                int colorDifference=pixelDifference(redCapture.argb,greenCapture.argb);
                int atlasDifference=pixelDifference(atlasEarly.argb,atlasLate.argb);
                int earlyPixel=atlasEarly.argb[(HEIGHT/2)*WIDTH+WIDTH/2];
                int latePixel=atlasLate.argb[(HEIGHT/2)*WIDTH+WIDTH/2];
                receipt.put("atlas_early_geometry",earlyGeometry).put("atlas_late_geometry",lateGeometry)
                    .put("atlas_early_age",earlyAge).put("atlas_late_age",lateAge)
                    .put("atlas_early_center_argb",Integer.toHexString(earlyPixel))
                    .put("atlas_late_center_argb",Integer.toHexString(latePixel))
                    .put("atlas_early_late_difference",atlasDifference);
                Files.write(receiptFile,receipt.toString(2).getBytes("UTF-8"));
                if(!uvDebug) {
                require(redCapture.changed>40&&greenCapture.changed>40,"PROJECT_TEXTURE_NOT_DRAWN");
                require(colorDifference>40,"PROJECT_TEXTURE_CHANGE_NOT_CONSUMED");
                require(meshCapture.changed>25,"PROJECT_INDEXED_MESH_NOT_DRAWN");
                require(eroded.changed>25&&eroded.changed<redCapture.changed*.8,"PROJECT_EROSION_NOT_CONSUMED");
                require(atlasEarly.changed>40&&atlasLate.changed>40&&atlasDifference>40,"PROJECT_ATLAS_TIME_NOT_CONSUMED");
                require(((earlyPixel>>16)&255)>((earlyPixel>>8)&255)+32,"PROJECT_ATLAS_FIRST_FRAME_NOT_RED");
                require(((latePixel>>8)&255)>((latePixel>>16)&255)+32,"PROJECT_ATLAS_FINAL_FRAME_NOT_GREEN");
                }
                require(earlyAge==0&&Math.abs(lateAge-23*.035f)<.00001f,"PROJECT_COMPONENT_CLOCK_MISMATCH");
                require(restore.changed==0,"PROJECT_SOURCE_NOT_RESTORED");
                require(presenter.verifyActiveMaterialAssignments()==0,"PROJECT_NATIVE_VISIBILITY_NOT_RESTORED");
                receipt.put("red_texture_id",red.id).put("red_sha256",red.sha256)
                    .put("green_texture_id",green.id).put("green_sha256",green.sha256)
                    .put("mesh_id",mesh.id).put("mesh_sha256",mesh.sha256)
                    .put("red_native_assignments",redAssignments).put("green_native_assignments",greenAssignments)
                    .put("mesh_native_assignments",meshAssignments).put("red_changed_pixels",redCapture.changed)
                    .put("green_changed_pixels",greenCapture.changed).put("red_green_pixel_difference",colorDifference)
                    .put("mesh_changed_pixels",meshCapture.changed).put("restore_changed_pixels",restore.changed)
                    .put("erosion_texture_id",erosion.id).put("erosion_sha256",erosion.sha256)
                    .put("erosion_native_assignments",erosionAssignments).put("eroded_changed_pixels",eroded.changed)
                    .put("atlas_texture_id",atlas.id).put("atlas_sha256",atlas.sha256)
                    .put("atlas_native_assignments",atlasAssignments).put("atlas_early_late_difference",atlasDifference)
                    .put("atlas_grid","2x1").put("atlas_early_frame_count",1).put("atlas_late_frame_count",24)
                    .put("fixed_event_revision",900).put("atlas_early_age",earlyAge).put("atlas_late_age",lateAge)
                    .put("atlas_early_center_argb",Integer.toHexString(earlyPixel))
                    .put("atlas_late_center_argb",Integer.toHexString(latePixel));
                } finally {
                    // Also on failure, release consumers before their catalog scope.
                    presenter.release();
                }
            }
            require(SolumVfxResourceCatalog.find(red.id)==null,"PROJECT_RESOURCE_SCOPE_LEAK");
            receipt.put("status",uvDebug?"UV_ATTRIBUTE_CAPTURE_COMPLETE":"GPU_RESOURCE_MECHANICS_PASS").put("stage","COMPLETE")
                .put("gpu_executed",true).put("catalog_restored",true);
        } catch(Throwable error) {
            receipt.put("status","FAIL").put("OWNER","SolumVfxCoreV2Proof")
                .put("REASON_CODE",error.getClass().getName()).put("INPUT_STATE",receipt.optString("stage","PREPARE"))
                .put("EXPECTED","TEXTURE_MESH_DRAW_AND_RESTORE").put("ACTUAL",String.valueOf(error.getMessage()))
                .put("ACTION_TAKEN","STOP_PROJECT_RESOURCE_PROOF");
            throw error;
        } finally {Files.write(receiptFile,receipt.toString(2).getBytes("UTF-8"));}
    }

    private static SolumVfxResourceCatalog.Resource projectTexture(Path root,String file,String id) throws Exception {
        return SolumVfxProjectResources.texture(root,file,id,SolumVfxResourceCatalog.MaterialPath.EMISSIVE_ADDITIVE,
            (("red.png".equals(file)&&"1".equals(System.getenv("SOLUM_VFX_AUTHORING_IMAGE")))
                ||("atlas.png".equals(file)&&"1".equals(System.getenv("SOLUM_VFX_AUTHORING_VIDEO"))))
                ?SolumVfxResourceCatalog.ColorSpace.SRGB_COLOR:SolumVfxResourceCatalog.ColorSpace.LINEAR_DATA,
            SolumVfxResourceCatalog.AlphaSemantic.STRAIGHT_OPACITY,
            SolumVfxResourceCatalog.Wrap.CLAMP);
    }

    private static SolumVfxRecipe projectVideoRecipe(SolumVfxResourceCatalog.Resource texture,boolean repeat) {
        SolumVfxSystem.Layer layer=SolumVfxBakedClip.layer("baked",texture.id,2,1,2,.5f,.14f,repeat,.07f,.07f,1.2f);
        return projectRecipe(texture,null).withSystem(new SolumVfxSystem("baked.system",1,
            new SolumVfxSystem.Layer[]{layer},"native.authoring"));
    }

    /** Explicit placement belongs to the caller/test context, not particle data. */
    private static float[] studioOrigin(JSONObject entry)throws Exception {
        if(!entry.has("origin"))return null;
        org.json.JSONArray a=entry.getJSONArray("origin");require(a.length()==3,"STUDIO_PROJECT_ORIGIN_SIZE");
        float[] result=new float[3];
        for(int i=0;i<3;i++) {
            Object value=a.get(i);require(value instanceof Number,"STUDIO_PROJECT_ORIGIN_TYPE");
            double v=((Number)value).doubleValue();
            require(Double.isFinite(v)&&Math.abs(v)<=100,"STUDIO_PROJECT_ORIGIN_RANGE");result[i]=(float)v;
        }
        return result;
    }

    /** Three command-authored documents, same presenter; no recipe-name rendering. */
    private static SolumFilamentHeroVfxPresenter.Capacity studioReferenceCapacity()throws Exception {
        String input=System.getenv("SOLUM_VFX_STUDIO_PROJECTS");if(input==null)return null;
        boolean warm="1".equals(System.getenv("SOLUM_VFX_STUDIO_WARM"));
        boolean control="1".equals(System.getenv("SOLUM_VFX_STUDIO_CONTROL"));
        Path projects=Paths.get(input);
        org.json.JSONArray entries=new JSONObject(new String(Files.readAllBytes(projects.resolve("examples.json")),"UTF-8")).getJSONArray("examples");
        int quads=1,vertices=3,indices=3;java.util.HashSet<String> seen=new java.util.HashSet<>();
        for(int i=0;i<entries.length();i++) {
            JSONObject entry=entries.getJSONObject(i);String id=entry.getString("id");
            require((control?id.matches("[A-Za-z0-9_-]{1,64}"):("smoke".equals(id)||"fire".equals(id)||"slash".equals(id)))&&seen.add(id),"STUDIO_CAPACITY_ID");
            if(warm&&!"slash".equals(id))continue;
            Path project=projects.resolve(id);String packName=entry.optString("resource_pack",null);
            // Retain the established maximum-capacity fallback for legacy fixtures.
            if(packName==null)return null;
            require(!Paths.get(packName).isAbsolute()&&project.resolve(packName).normalize().startsWith(project),"STUDIO_CAPACITY_PACK_INPUT");
            try(AutoCloseable resources=SolumVfxResourceManifest.load(project,project.resolve(packName)).activate()) {
                SolumVfxAuthoringApi api=new SolumVfxAuthoringApi();
                require(api.loadFromFile(project.resolve("effect.svfx"),api.documentRevision()),api.status());
                if(api.recipe().constructionProgram==null)return null;
                SolumFilamentHeroVfxPresenter.Capacity capacity=SolumFilamentHeroVfxPresenter.Capacity.forRecipe(api.compiled());
                quads=Math.max(quads,capacity.quads);vertices=Math.max(vertices,capacity.vertices);indices=Math.max(indices,capacity.indices);
            }
        }
        require(control?seen.size()>=1&&seen.size()<=16:seen.size()==3,"STUDIO_CAPACITY_COLLECTION");
        // Clips execute sequentially; use component-wise maxima,not a sum or a
        // population clamp. Same existing capacity owner as candidate backend.
        return new SolumFilamentHeroVfxPresenter.Capacity(quads,vertices,indices);
    }
    private static boolean explicitControlCamera(Camera camera) {
        String encoded=System.getenv("SOLUM_VFX_CONTROL_CAMERA");if(encoded==null)return false;
        String[] parts=encoded.split(",",-1);require(parts.length==9,"CONTROL_CAMERA_SHAPE");double[] c=new double[9];
        for(int i=0;i<9;i++){c[i]=Double.parseDouble(parts[i]);require(Double.isFinite(c[i])&&Math.abs(c[i])<=10000,"CONTROL_CAMERA_VALUE");}
        double dx=c[3]-c[0],dy=c[4]-c[1],dz=c[5]-c[2];
        double cx=dy*c[8]-dz*c[7],cy=dz*c[6]-dx*c[8],cz=dx*c[7]-dy*c[6];
        require(cx*cx+cy*cy+cz*cz>1e-10,"CONTROL_CAMERA_DEGENERATE");
        camera.lookAt(c[0],c[1],c[2],c[3],c[4],c[5],c[6],c[7],c[8]);return true;
    }
    private static void reviewCamera(View view,int angle) {
        if(explicitControlCamera(view.getCamera()))return;
        double[][] positions={{0,2.3,7.5},{8.9,2.3,-1.4},{0,2.3,-10.3}};
        double[] p=positions[angle];view.getCamera().lookAt(p[0],p[1],p[2],0,1,-1.4,0,1,0);
    }

    private static void runStudioReview(Engine engine,Renderer renderer,View view,SwapChain swap,
            SolumFilamentHeroVfxPresenter presenter,Handler readback,String output,FixedSurfaceQuery query,
            Path fixture,Path projects,AssetManager assets)throws Exception {
        Path file=Paths.get(output).resolve("project_gpu_receipt.json");
        JSONObject result=new JSONObject().put("status","STARTED").put("scope","V2_SPATIAL_DIAGNOSIS_ONLY").put("width",WIDTH).put("height",HEIGHT)
            .put("visual_quality_verdict","UNASSESSED").put("performance_verdict","NOT_MEASURED");
        Files.write(file,result.toString(2).getBytes("UTF-8"));
        Scene scene=view.getScene();IndirectLight previous=scene.getIndirectLight(),ambient=null;
        try {
        String rawAmbient=System.getenv("SOLUM_VFX_STUDIO_AMBIENT_LUX");
        float ambientLux=rawAmbient==null?0:Float.parseFloat(rawAmbient);
        require(Float.isFinite(ambientLux)&&ambientLux>=0&&ambientLux<=100000,"STUDIO_AMBIENT_RANGE");
        if(ambientLux>0) {
            ambient=new IndirectLight.Builder().irradiance(1,new float[]{1,1,1}).intensity(ambientLux).build(engine);
            scene.setIndirectLight(ambient);
        }
        result.put("ambient_lux",ambientLux).put("ambient_installed",scene.getIndirectLight()!=null)
            .put("ambient_control_type","CONSTANT_1BAND_SH_NOT_PRODUCTION_SKY");
        try(ReceiverPlane floor=new ReceiverPlane(engine,view.getScene(),fixture.resolve("receiver.filamat"))) {
            result.put("receiver_scene_lit",floor.material.getRequiredAttributes().contains(VertexBuffer.VertexAttribute.TANGENTS));
            try {
                reviewCamera(view,0);
                Capture baseline=run(engine,renderer,view,swap,presenter,readback,output,"00_BASELINE",null,query,900,8,false,null,false);
                result.put("gpu_executed",true);
                boolean recording="1".equals(System.getenv("SOLUM_VFX_STUDIO_RECORD"));
                boolean warming="1".equals(System.getenv("SOLUM_VFX_STUDIO_WARM"));
                boolean controlling="1".equals(System.getenv("SOLUM_VFX_STUDIO_CONTROL"));
                if(controlling) {
                    presenter.release();result.put("stage","NATIVE_CONTROL_READY_WAIT");Files.write(file,result.toString(2).getBytes("UTF-8"));
                    result.put("control",SolumVfxStudioControlHost.run(assets,engine,renderer,view,swap,readback,query,projects,Paths.get(output),baseline.argb));
                } else if(warming) {
                    Path project=projects.resolve("slash");
                    // The source fixture already declares this package; same canonical
                    // loader/scope as the spatial/temporal probes, no copied textures.
                    JSONObject index=new JSONObject(new String(Files.readAllBytes(projects.resolve("examples.json")),"UTF-8"));
                    org.json.JSONArray entries=index.getJSONArray("examples");String packName=null;float[] warmOrigin=null;
                    for(int i=0;i<entries.length();i++)if("slash".equals(entries.getJSONObject(i).getString("id"))) {
                        JSONObject entry=entries.getJSONObject(i);
                        packName=entry.getString("resource_pack");warmOrigin=studioOrigin(entry);
                    }
                    String rawSteps=System.getenv("SOLUM_VFX_STUDIO_WARM_FRAMES");
                    int warmSteps=rawSteps==null?5:Integer.parseInt(rawSteps);
                    require(warmSteps>=2&&warmSteps<=120,"WARM_SAMPLE_STEPS");
                    require(packName!=null&&!Paths.get(packName).isAbsolute()&&project.resolve(packName).normalize().startsWith(project),"WARM_PACK_INPUT");
                    try(AutoCloseable resources=SolumVfxResourceManifest.load(project,project.resolve(packName)).activate()) {
                        SolumVfxAuthoringApi source=new SolumVfxAuthoringApi();require(source.loadFromFile(project.resolve("effect.svfx"),source.documentRevision()),source.status());
                        Capture reference=run(engine,renderer,view,swap,presenter,readback,output,"WARM_SOURCE",source.recipe(),query,900,warmSteps,false,null,false,warmOrigin,null,project);
                        JSONObject sourceState=SolumVfxWarmPreviewProof.presenterState(presenter);
                        Capture repeat=run(engine,renderer,view,swap,presenter,readback,output,"WARM_SOURCE_REPEAT",source.recipe(),query,900,warmSteps,false,null,false,warmOrigin,null,project);
                        JSONObject diagnostic=new JSONObject().put("source_state",sourceState)
                            .put("source_repeat_state",SolumVfxWarmPreviewProof.presenterState(presenter))
                            .put("source_repeat_pixels_sum_delta_gt24",pixelDifference(reference.argb,repeat.argb));
                        Files.write(Paths.get(output).resolve("warm_source_diagnostic.json"),diagnostic.toString(2).getBytes("UTF-8"));
                        presenter.release();
                        require(SolumVfxWarmPreviewProof.retainedUploadBytes(presenter)==0,"WARM_SOURCE_CPU_BUFFERS_RETAINED");
                        result.put("stage","WARM_NATIVE_UPDATES");Files.write(file,result.toString(2).getBytes("UTF-8"));
                        result.put("warm_update",SolumVfxWarmPreviewProof.run(assets,engine,renderer,view,swap,readback,query,
                            project,Paths.get(output),repeat.argb,baseline.argb,warmSteps,warmOrigin));
                    }
                } else if(recording) {
                    result.put("status","RECORDING_NOT_COMPLETE").put("stage","STUDIO_NATIVE_VIDEO_RECORDING");
                    Files.write(file,result.toString(2).getBytes("UTF-8"));
                    result.put("videos",recordStudioVideos(engine,renderer,view,presenter,projects,Paths.get(output),query));
                } else {
                org.json.JSONArray captures=new org.json.JSONArray(),samples;
                String rawSamples=System.getenv("SOLUM_VFX_STUDIO_SAMPLES");
                if(rawSamples==null) {
                    samples=new org.json.JSONArray();String[] names={"smoke","fire","slash"},angles={"FRONT","SIDE","BACK"};
                    for(int i=0;i<3;i++)for(int j=0;j<3;j++)samples.put(new JSONObject()
                        .put("id",String.format(java.util.Locale.US,"%02d_%s_%s",1+i*3+j,names[i].toUpperCase(java.util.Locale.ROOT),angles[j]))
                        .put("effect",names[i]).put("view",angles[j]).put("frames",i==2?12:40));
                } else {
                    require(rawSamples.length()<=8192,"STUDIO_SAMPLES_BYTE_BUDGET");samples=new org.json.JSONArray(rawSamples);
                }
                require(samples.length()>0&&samples.length()<=12,"STUDIO_SAMPLES_COUNT");
                // Bounded diagnostic read, once per capture, never a second clock.
                java.lang.reflect.Field materialClock=SolumFilamentHeroVfxPresenter.class.getDeclaredField("materialTimeSeconds");
                materialClock.setAccessible(true);
                java.util.HashSet<String> ids=new java.util.HashSet<>();int totalFrames=0;
                for(int s=0;s<samples.length();s++) {
                    JSONObject spec=samples.getJSONObject(s);String id=spec.getString("id"),name=spec.getString("effect"),angle=spec.getString("view");
                    require(spec.length()==(spec.has("construction_timeline")?5:4)
                        &&(!spec.has("construction_timeline")||spec.optJSONObject("construction_timeline")!=null)
                        &&id.matches("[A-Z0-9_]{1,48}")&&!"00_BASELINE".equals(id)&&!"10_RESTORE".equals(id)&&ids.add(id),"STUDIO_SAMPLES_ID_OR_SCHEMA");
                    require("smoke".equals(name)||"fire".equals(name)||"slash".equals(name),"STUDIO_SAMPLES_EFFECT");
                    require("FRONT".equals(angle)||"SIDE".equals(angle)||"BACK".equals(angle),"STUDIO_SAMPLES_VIEW");
                    require(spec.get("frames") instanceof Integer,"STUDIO_SAMPLES_FRAME_TYPE");int frames=spec.getInt("frames");
                    totalFrames+=frames;require(frames>0&&frames<=120&&totalFrames<=720,"STUDIO_SAMPLES_FRAME_BUDGET");
                    Path project=projects.resolve(name);
                    // Fixture manifests name their actual resource pack; do not assume
                    // only the third spatial example can have project-owned resources.
                    JSONObject manifest=new JSONObject(new String(Files.readAllBytes(projects.resolve("examples.json")),"UTF-8"));
                    org.json.JSONArray examples=manifest.getJSONArray("examples");
                    String packName=null;float[] requestOrigin=null;
                    for(int n=0;n<examples.length();n++) {
                        JSONObject example=examples.getJSONObject(n);
                        if(name.equals(example.getString("id"))) {
                            if(!example.isNull("resource_pack"))packName=example.getString("resource_pack");
                            requestOrigin=studioOrigin(example);
                        }
                    }
                    Path packFile=packName==null?null:project.resolve(packName).normalize();
                    require(packFile==null||packFile.startsWith(project)&&!Paths.get(packName).isAbsolute(),"STUDIO_PACK_PATH_ESCAPE");
                    try(AutoCloseable resources=packFile==null?null:SolumVfxResourceManifest.load(project,packFile).activate()) {
                    SolumVfxAuthoringApi api=new SolumVfxAuthoringApi();
                    require(api.loadFromFile(project.resolve("effect.svfx"),api.documentRevision()),api.status());
                    SolumVfxRecipe source=api.recipe();
                    {
                        reviewCamera(view,"FRONT".equals(angle)?0:"SIDE".equals(angle)?1:2);
                        result.put("stage",id);Files.write(file,result.toString(2).getBytes("UTF-8"));
                        Capture capture=run(engine,renderer,view,swap,presenter,readback,output,id,source,query,900,frames,false,null,false,requestOrigin,spec.optJSONObject("construction_timeline"),project);
                        org.json.JSONArray contracts=new org.json.JSONArray();
                        for(SolumVfxSystem.Layer layer:source.system.layers)contracts.put(new JSONObject()
                            .put("id",layer.id).put("renderer",layer.renderer.name()).put("surface_filter",layer.surfaceFilter.name()).put("enabled",layer.enabled));
                        captures.put(new JSONObject().put("id",name).put("capture_id",id).put("view",angle)
                            .put("fixed_event_seed",900).put("frame_count",frames).put("component_age_seconds",presenter.componentAge()).put("status",capture.status)
                            .put("material_clock_seconds",materialClock.getFloat(presenter))
                            .put("request_origin",new org.json.JSONArray(requestOrigin==null
                                ?new float[]{0,source.archetype==SolumVfxRecipe.Archetype.AREA?.06f:1.05f,0}:requestOrigin))
                            .put("native_assignments",presenter.verifyActiveMaterialAssignments()).put("layer_contracts",contracts));
                        long[] executedStages=presenter.stageExecutionForProof();
                        captures.getJSONObject(captures.length()-1).put("native_execution",new JSONObject()
                            .put("native_gpu_stages",executedStages[0]).put("native_gpu_accepted_stages",executedStages[1])
                            .put("minimum_accepted_sequence",executedStages[2])
                            .put("native_gpu_stage_executed",executedStages[0]>0&&executedStages[0]==executedStages[1]&&executedStages[2]>0));
                        JSONObject particleClocks=SolumVfxWarmPreviewProof.authoredParticleClocks(presenter);
                        if(particleClocks!=null)captures.getJSONObject(captures.length()-1).put("authored_particle_clocks",particleClocks);
                        JSONObject particleData=SolumVfxWarmPreviewProof.authoredDynamicParameters(presenter);
                        if(particleData!=null)captures.getJSONObject(captures.length()-1).put("authored_dynamic0",particleData);
                        java.lang.reflect.Field timelineField=SolumFilamentHeroVfxPresenter.class.getDeclaredField("constructionTimeline");
                        timelineField.setAccessible(true);
                        SolumVfxConstructionTimeline nativeTimeline=(SolumVfxConstructionTimeline)timelineField.get(presenter);
                        if(nativeTimeline!=null) {
                            org.json.JSONArray states=new org.json.JSONArray();
                            for(int i=0;i<nativeTimeline.layers;i++) {
                                org.json.JSONArray values=new org.json.JSONArray();
                                for(int j=0;j<8;j++)values.put(nativeTimeline.value(i,j));
                                states.put(values);
                            }
                            captures.getJSONObject(captures.length()-1).put("construction_timeline",new JSONObject()
                                .put("source_sha256",nativeTimeline.sourceSha256).put("packet_sha256",nativeTimeline.packetSha256)
                                .put("evaluated_batches",nativeTimeline.evaluatedBatches).put("layers",nativeTimeline.layers).put("states",states));
                        }
                        result.put("examples",captures);
                        if(captures.length()==1 && "1".equals(System.getenv("SOLUM_VFX_STUDIO_DYNAMIC_DEFAULTS")))
                            result.put("dynamic_defaults",runDynamicDefaults(assets,engine,renderer,view,swap,
                                presenter,readback,query,project,output,requestOrigin));
                    }
                    presenter.deactivate("STUDIO_RESOURCE_SCOPE_END");
                    }
                }
                }
                reviewCamera(view,0);
                if(controlling)result.put("restore_changed_pixels",result.getJSONObject("control").getInt("restore_pixels_gt8"));
                else if(warming)result.put("restore_changed_pixels",result.getJSONObject("warm_update").getInt("scene_restore_pixels_gt8"));
                else {
                    Capture restore=run(engine,renderer,view,swap,presenter,readback,output,"10_RESTORE",null,query,900,8,false,baseline.argb,false);
                    require(restore.changed==0,"STUDIO_RESTORE_MISMATCH");result.put("restore_changed_pixels",restore.changed);
                }
                result.put("status",controlling?"STUDIO_NATIVE_CONTROL_COMPLETE":warming?"STUDIO_WARM_PREVIEW_PROVEN":recording?"STUDIO_NATIVE_VIDEOS_CAPTURED"
                    :"1".equals(System.getenv("SOLUM_VFX_STUDIO_TEMPORAL"))?"STUDIO_TEMPORAL_REVIEW_CAPTURED":"STUDIO_SPATIAL_REVIEW_CAPTURED");
            } finally {presenter.release();}
        }
        } catch(Throwable error) {
            result.put("status","FAIL").put("OWNER","V2_SPATIAL_REVIEW").put("REASON_CODE",String.valueOf(error))
                .put("INPUT_STATE","THREE_SAVED_NATIVE_PROJECTS").put("EXPECTED","MULTIVIEW_CAPTURE_AND_RESTORE")
                .put("ACTUAL","CAPTURE_REJECTED").put("ACTION_TAKEN","RELEASE_PRESERVE_EVIDENCE");throw error;
        } finally {
            try {
                scene.setIndirectLight(previous);
                if(ambient!=null)engine.destroyIndirectLight(ambient);
                result.put("environment_restored",scene.getIndirectLight()==previous);
            } catch(Throwable cleanup) {
                result.put("status","FAIL").put("OWNER","V2_SPATIAL_REVIEW")
                    .put("REASON_CODE","STUDIO_ENVIRONMENT_RESTORE_FAILED")
                    .put("INPUT_STATE","CONTROL_ENVIRONMENT_INSTALLED").put("EXPECTED","PREVIOUS_SCENE_ENVIRONMENT")
                    .put("ACTUAL",String.valueOf(cleanup)).put("ACTION_TAKEN","STOP_PRESERVE_EVIDENCE");
                throw cleanup;
            } finally {Files.write(file,result.toString(2).getBytes("UTF-8"));}
        }
    }

    /** Diagnostic fixture profiles, not an effect-name branch in the renderer.
     * One View/Engine/presenter, hardware Surface encoder; no video-frame readbacks.
     * Continuous emitters run3s; the short slash event is explicitly replayed3times.
     */
    private static org.json.JSONArray recordStudioVideos(Engine engine,Renderer renderer,View view,
            SolumFilamentHeroVfxPresenter presenter,Path projects,Path output,FixedSurfaceQuery query)throws Exception {
        String[] names={"smoke","fire","slash"};int[] repeatFrames={0,0,60};
        // Explicit shot data; smoke grows above the origin and needs more headroom.
        double[] orbitRadius={11.2,8.9,8.9},lookHeight={2.1,1,1},eyeHeight={3.6,2.3,2.3};
        String selection=System.getenv("SOLUM_VFX_STUDIO_RECORD_EFFECTS");
        java.util.HashSet<String> requested=new java.util.HashSet<>();
        for(String name:(selection==null?names:selection.split(","))) {
            require(("smoke".equals(name)||"fire".equals(name)||"slash".equals(name))&&requested.add(name),"STUDIO_RECORD_EFFECT_SELECTION");
        }
        require(!requested.isEmpty()&&requested.size()<=3,"STUDIO_RECORD_EFFECT_COUNT");
        final int side=384;
        Path movieRoot=output.resolve("native_recording");Files.createDirectory(movieRoot);
        JSONObject manifest=new JSONObject(new String(Files.readAllBytes(projects.resolve("examples.json")),"UTF-8"));
        org.json.JSONArray entries=manifest.getJSONArray("examples"),videos=new org.json.JSONArray();
        float[] position=new float[3],forward=new float[3],up=new float[3];
        view.setViewport(new Viewport(0,0,side,side));
        try {
            for(int clip=0;clip<names.length;clip++) {
                if(!requested.contains(names[clip]))continue;
                Path project=projects.resolve(names[clip]);String packName=null;float[] requestOrigin={0,1.05f,0};
                JSONObject construction=null;
                for(int n=0;n<entries.length();n++) {
                    JSONObject entry=entries.getJSONObject(n);
                    if(names[clip].equals(entry.getString("id"))) {
                        if(!entry.isNull("resource_pack"))packName=entry.getString("resource_pack");
                        float[] explicit=studioOrigin(entry);if(explicit!=null)requestOrigin=explicit;
                        if(entry.has("construction_binding")) {
                            JSONObject binding=entry.getJSONObject("construction_binding");
                            String relative=binding.getString("path");Path path=project.resolve(relative).normalize();
                            require(binding.length()==2&&!Paths.get(relative).isAbsolute()&&path.startsWith(project)
                                &&!Files.isSymbolicLink(path)&&Files.size(path)<=8192,"STUDIO_RECORD_CONSTRUCTION_SCOPE");
                            byte[] raw=Files.readAllBytes(path);
                            require(SolumVfxProjectResources.sha256(raw).equals(binding.getString("sha256")),"STUDIO_RECORD_CONSTRUCTION_HASH");
                            construction=new JSONObject(new String(raw,"UTF-8"));
                        }
                    }
                }
                Path pack=packName==null?null:project.resolve(packName).normalize();
                require(pack==null||pack.startsWith(project)&&!Paths.get(packName).isAbsolute(),"STUDIO_RECORD_PACK_PATH_ESCAPE");
                try(AutoCloseable resources=pack==null?null:SolumVfxResourceManifest.load(project,pack).activate()) {
                    SolumVfxAuthoringApi api=new SolumVfxAuthoringApi();
                    require(api.loadFromFile(project.resolve("effect.svfx"),api.documentRevision()),api.status());
                    Path directory=movieRoot.resolve(names[clip]);Files.createDirectory(directory);
                    boolean canonical=api.recipe().constructionProgram!=null;
                    boolean nativeConstruction=canonical||construction!=null;
                    double duration=api.recipe().durationSeconds;
                    require(!canonical||Double.isFinite(duration)&&duration>0&&duration<=10,"STUDIO_RECORD_CYCLE_BUDGET");
                    // Include the endpoint instead of silently cropping a
                    // canonical programme to the old three-second demo clock.
                    int total=canonical?(int)Math.ceil(duration*60)+1:180;
                    presenter.clearConstructionTimeline();presenter.deactivate("STUDIO_RECORD_CLIP_START");
                    if(construction!=null)require(construction.getString("source_sha256").equals(
                        SolumVfxProjectResources.sha256(Files.readAllBytes(project.resolve("effect.svfx")))),"STUDIO_RECORD_DOCUMENT_HASH");
                    bindConstruction(presenter,api.compiled(),construction,project);
                    org.json.JSONArray checked=new org.json.JSONArray();
                    SolumVfxWarmPreviewProof.PreviewWorldClock recordClock=new SolumVfxWarmPreviewProof.PreviewWorldClock();
                    try(SolumReelRecorder movie=new SolumReelRecorder(engine,directory.toFile(),side,side,0,total)) {
                        for(int frame=0;frame<total;frame++) {
                            int repeat=nativeConstruction?0:repeatFrames[clip];
                            if(repeat>0&&frame%repeat==0)presenter.deactivate("STUDIO_RECORD_EXPLICIT_REPEAT");
                            double angle=2.4*frame/(total-1.0);
                            if(nativeConstruction)reviewCamera(view,0);
                            else view.getCamera().lookAt(orbitRadius[clip]*Math.sin(angle),eyeHeight[clip],
                                -1.4+orbitRadius[clip]*Math.cos(angle),0,lookHeight[clip],-1.4,0,1,0);
                            view.getCamera().getPosition(position);view.getCamera().getForwardVector(forward);
                            view.getCamera().getUpVector(up);
                            recordClock.lastTime=frame/60f;
                            presenter.dispatch(new SolumVfxFrameContext(frame,1f/60,true,query,
                                position[0],position[1],position[2],forward[0],forward[1],forward[2],
                                up[0],up[1],up[2],0,0,0,recordClock),
                                new SolumVfxHeroRequest(api.compiled(),true,900+(repeat==0?0:frame/repeat),
                                    "STUDIO_NATIVE_VIDEO",requestOrigin[0],requestOrigin[1],requestOrigin[2],0,-.08f,-1,null));
                            if(frame==0||frame==6||frame==90||frame==126||frame==total-1)checked.put(new JSONObject()
                                .put("frame",frame).put("component_age_seconds",presenter.componentAge())
                                .put("camera_position",new org.json.JSONArray().put(position[0]).put(position[1]).put(position[2]))
                                .put("request_origin",new org.json.JSONArray(requestOrigin))
                                .put("native_assignments",presenter.verifyActiveMaterialAssignments()));
                            boolean accepted=false;
                            for(int retry=0;retry<10&&!accepted;retry++) {
                                accepted=renderer.beginFrame(movie.swap,System.nanoTime());if(!accepted)Thread.sleep(4);
                            }
                            require(accepted,"STUDIO_RECORD_FRAME_REJECTED_"+names[clip]+"_"+frame);
                            renderer.setPresentationTime(frame*1_000_000_000L/60);
                            renderer.render(view);renderer.endFrame();engine.flushAndWait();movie.submitted(frame);
                            if(frame%30==0)Files.write(movieRoot.resolve("video_progress.json"),new JSONObject()
                                .put("status","RECORDING_NOT_COMPLETE").put("effect",names[clip]).put("frame",frame)
                                .put("frames",total).put("camera_orbit_radians",nativeConstruction?0:angle).toString(2).getBytes("UTF-8"));
                        }
                        movie.finish();
                    } finally {presenter.clearConstructionTimeline();presenter.deactivate("STUDIO_RECORD_CLIP_END");}
                    videos.put(new JSONObject().put("id",names[clip]).put("system_id",api.recipe().system.id)
                        .put("path","native_recording/"+names[clip]+"/reel.mp4").put("frames",total)
                        .put("width",side).put("height",side).put("capture_clock_hz",60)
                        .put("declared_duration_seconds",duration)
                        .put("last_sample_seconds",(total-1)/60.0)
                        .put("cycle_policy",canonical?"DECLARED_DURATION_WITH_ENDPOINT":"LEGACY_THREE_SECONDS")
                        .put("construction_bound",nativeConstruction)
                        .put("binding_authority",canonical?"CANONICAL_DOCUMENT":construction!=null?"EXPLICIT_TEST_SIDECAR":"LEGACY_SOURCE")
                        .put("repeat_period_frames",nativeConstruction?0:repeatFrames[clip]).put("camera_orbit_radians",nativeConstruction?0:2.4)
                        .put("camera_radius_metres",nativeConstruction?JSONObject.NULL:orbitRadius[clip])
                        .put("camera_look_height_metres",nativeConstruction?1:lookHeight[clip])
                        .put("camera_eye_height_metres",nativeConstruction?2.3:eyeHeight[clip])
                        .put("camera_basis","ACTUAL_VIEW_CAMERA_EACH_FRAME").put("native_assignment_samples",checked)
                        .put("video_readbacks",0).put("realtime_fps","NOT_MEASURED").put("visual_verdict","UNASSESSED"));
                }
            }
            Files.write(movieRoot.resolve("video_progress.json"),new JSONObject().put("status","ENCODE_COMPLETE")
                .put("clips",videos.length()).put("host_decode_verification","PENDING").toString(2).getBytes("UTF-8"));
            return videos;
        } finally {presenter.clearConstructionTimeline();presenter.deactivate("STUDIO_RECORD_RESTORE");view.setViewport(new Viewport(0,0,WIDTH,HEIGHT));reviewCamera(view,0);}
    }

    private static void runProjectExamples(Engine engine,Renderer renderer,View view,SwapChain swap,
            SolumFilamentHeroVfxPresenter presenter,Handler readback,String output,FixedSurfaceQuery query,Path root)throws Exception {
        Path file=Paths.get(output).resolve("project_gpu_receipt.json");
        JSONObject result=new JSONObject().put("status","STARTED").put("scope","A08_NATIVE_AUTHORING_KEYFRAMES")
            .put("performance_verdict","NOT_MEASURED").put("user_visual_verdict","REQUIRED")
            .put("width",WIDTH).put("height",HEIGHT).put("timestep",.035);
        Files.write(file,result.toString(2).getBytes("UTF-8"));
        try {
            Capture baseline=run(engine,renderer,view,swap,presenter,readback,output,"00_BASELINE",null,query,900,8,false,null);
            result.put("gpu_executed",true);
            String[] names={"fire","trail","impact"};int[] frames={48,24,12};
            org.json.JSONArray cases=new org.json.JSONArray();
            for(int i=0;i<names.length;i++) {
                SolumVfxAuthoringApi api=new SolumVfxAuthoringApi();
                require(api.loadFromFile(root.resolve("examples").resolve(names[i]).resolve("effect.svfx"),api.documentRevision()),api.status());
                SolumVfxRecipe source=api.recipe();
                result.put("stage","RENDER_"+names[i]).put("system_id",source.system.id)
                    .put("backend","FILAMENT_VULKAN");Files.write(file,result.toString(2).getBytes("UTF-8"));
                Capture capture=run(engine,renderer,view,swap,presenter,readback,output,
                    "0"+(i+1)+"_"+names[i].toUpperCase(java.util.Locale.ROOT),source,query,900,frames[i],false,baseline.argb,i==2);
                int assignments=presenter.verifyActiveMaterialAssignments();
                org.json.JSONArray layerContracts=new org.json.JSONArray();
                for(SolumVfxSystem.Layer layer:source.system.layers)layerContracts.put(new JSONObject()
                    .put("id",layer.id).put("renderer",layer.renderer.name()).put("surface_filter",layer.surfaceFilter.name())
                    .put("enabled",layer.enabled));
                cases.put(new JSONObject().put("id",names[i]).put("layers",source.system.layers.length)
                    .put("changed_pixels",capture.changed).put("native_assignments",assignments).put("status",capture.status)
                    .put("document_reopened",true).put("frames",frames[i]).put("layer_contracts",layerContracts));
                result.put("examples",cases);Files.write(file,result.toString(2).getBytes("UTF-8"));
                require(capture.changed>40,"AUTHORING_EXAMPLE_NO_VISIBLE_OUTPUT_"+names[i]);
                require(assignments>0,"AUTHORING_EXAMPLE_NATIVE_ASSIGNMENT_MISSING_"+names[i]);
            }
            if("1".equals(System.getenv("SOLUM_VFX_AUTHORING_SURFACES")))
                result.put("surface_proof",runAuthoringSurfaces(engine,renderer,view,swap,presenter,readback,output,query,root));
            Capture restore=run(engine,renderer,view,swap,presenter,readback,output,"07_RESTORE",null,query,900,8,false,baseline.argb);
            require(restore.changed==0,"AUTHORING_EXAMPLE_NOT_RESTORED");
            require(presenter.verifyActiveMaterialAssignments()==0,"AUTHORING_EXAMPLE_ASSIGNMENTS_NOT_RELEASED");
            result.put("restore_changed_pixels",restore.changed).put("status","GPU_AUTHORING_EXAMPLES_MECHANICS_PASS");
            if("1".equals(System.getenv("SOLUM_VFX_AUTHORING_RECORD"))) {
                result.put("status","RECORDING_NOT_COMPLETE").put("stage","RECORD_NATIVE_SEQUENCE");Files.write(file,result.toString(2).getBytes("UTF-8"));
                result.put("video",recordProjectExamples(engine,renderer,view,presenter,root,Paths.get(output),query));
                result.put("status","GPU_AUTHORING_EXAMPLES_MECHANICS_PASS");
            }
        } catch(Throwable error) {
            result.put("status","FAIL").put("OWNER","A08_AUTHORING_EXAMPLES").put("REASON_CODE",String.valueOf(error))
                .put("INPUT_STATE","COMMAND_AUTHORED_DOCUMENTS").put("EXPECTED","NATIVE_RENDER_AND_RESTORE")
                .put("ACTUAL","KEYFRAME_GATE_REJECTED").put("ACTION_TAKEN","RELEASE_KEEP_EVIDENCE");throw error;
        } finally {presenter.release();Files.write(file,result.toString(2).getBytes("UTF-8"));}
    }

    private static JSONObject runAuthoringSurfaces(Engine engine,Renderer renderer,View view,SwapChain swap,
            SolumFilamentHeroVfxPresenter presenter,Handler readback,String output,FixedSurfaceQuery query,Path root)throws Exception {
        JSONObject receipt=new JSONObject();org.json.JSONArray cases=new org.json.JSONArray();
        SolumVfxAuthoringApi api=new SolumVfxAuthoringApi();
        require(api.loadFromFile(root.resolve("examples/impact/effect.svfx"),api.documentRevision()),api.status());
        try(ReceiverPlane floor=new ReceiverPlane(engine,view.getScene(),root.resolve("receiver.filamat"))) {
            query.certifiedPlane=true;
            Capture baseline=run(engine,renderer,view,swap,presenter,readback,output,"08_RECEIVER_BASELINE",null,query,900,8,false,null);
            for(SolumVfxRecipe.SurfaceSemantic surface:new SolumVfxRecipe.SurfaceSemantic[]{
                    SolumVfxRecipe.SurfaceSemantic.STONE,SolumVfxRecipe.SurfaceSemantic.METAL,SolumVfxRecipe.SurfaceSemantic.WATER}) {
                query.surface=surface;
                Capture capture=run(engine,renderer,view,swap,presenter,readback,output,"09_SURFACE_"+surface,
                    api.recipe().withSurface(surface),query,900,12,false,baseline.argb,true);
                require(capture.changed>40,"SURFACE_NO_IMAGE_RESPONSE_"+surface);
                if(surface!=SolumVfxRecipe.SurfaceSemantic.STONE)
                    require(!capture.status.contains("DECAL_PLANAR_LIT_EXECUTED"),"STALE_DECAL_RECEIPT_"+surface);
                cases.put(new JSONObject().put("surface",surface.name()).put("changed_pixels",capture.changed)
                    .put("status",capture.status).put("native_assignments",presenter.verifyActiveMaterialAssignments()));
            }
            require(api.retainLayers(new String[]{"impact_surface_decal"},api.documentRevision()),api.status());
            query.surface=SolumVfxRecipe.SurfaceSemantic.STONE;
            query.certifiedPlane=false;
            Capture rejected=run(engine,renderer,view,swap,presenter,readback,output,"10_DECAL_UNCERTIFIED",
                api.recipe(),query,900,12,false,baseline.argb,true);
            require(rejected.changed==0,"UNCERTIFIED_DECAL_DRAWN");
            require(rejected.status.contains("DECAL_REJECT_UNCERTIFIED_FOOTPRINT"),"DECAL_REJECT_REASON_MISSING");
            query.certifiedPlane=true;
            Capture decal=run(engine,renderer,view,swap,presenter,readback,output,"11_DECAL_CERTIFIED",
                api.recipe(),query,900,12,false,rejected.argb,true);
            require(decal.status.contains("DECAL_PLANAR_LIT_EXECUTED"),"CERTIFIED_DECAL_NOT_EMITTED");
            require(decal.changed>8,"CERTIFIED_DECAL_NO_IMAGE_RESPONSE");
            Capture restore=run(engine,renderer,view,swap,presenter,readback,output,"12_RECEIVER_RESTORE",null,query,900,8,false,baseline.argb);
            require(restore.changed==0,"RECEIVER_RESTORE_MISMATCH");
            receipt.put("cases",cases).put("decal_uncertified_pixels",rejected.changed)
                .put("decal_certified_pixels",decal.changed).put("restore_pixels",restore.changed)
                .put("status","SURFACE_DECAL_MECHANICS_PASS");
        } finally {presenter.deactivate("SURFACE_PROOF_END");query.certifiedPlane=false;query.surface=SolumVfxRecipe.SurfaceSemantic.STONE;}
        return receipt;
    }

    /** Existing hardware Reel transport; same Engine/View/compiled documents.
     * Fixed60Hz simulation/capture clock, NOT a realtime FPS benchmark. */
    private static JSONObject recordProjectExamples(Engine engine,Renderer renderer,View view,
            SolumFilamentHeroVfxPresenter presenter,Path root,Path output,FixedSurfaceQuery query)throws Exception {
        String[] names={"fire","trail","impact"};int[] lengths={180,96,117};
        SolumVfxCompiledRecipe[] recipes=new SolumVfxCompiledRecipe[3];
        for(int i=0;i<3;i++) {
            SolumVfxAuthoringApi api=new SolumVfxAuthoringApi();
            require(api.loadFromFile(root.resolve("examples").resolve(names[i]).resolve("effect.svfx"),api.documentRevision()),api.status());
            recipes[i]=api.compiled();
        }
        int side=512,total=393,index=0;
        Path movieRoot=output.resolve("native_recording");Files.createDirectory(movieRoot);
        view.setViewport(new Viewport(0,0,side,side));
        try(SolumReelRecorder movie=new SolumReelRecorder(engine,movieRoot.toFile(),side,side,0,total)) {
            for(int clip=0;clip<3;clip++) {
                presenter.deactivate("A08_SEQUENCE_CUT");
                SolumVfxImpactEvent impact=clip==2?new SolumVfxImpactEvent(0,.03f,-2.2f,0,1,0,0,-.1f,-1,
                    recipes[clip].source.intensity,"A08_VIDEO",recipes[clip].source.previewSurface,System.nanoTime(),902):null;
                for(int local=0;local<lengths[clip];local++,index++) {
                    if(local%30==0)Files.write(movieRoot.resolve("video_progress.json"),new JSONObject()
                        .put("status","RECORDING_NOT_COMPLETE").put("clip",names[clip]).put("global_frame",index)
                        .put("clip_frame",local).put("system_id",recipes[clip].source.system.id)
                        .put("backend","FILAMENT_VULKAN_REEL_SURFACE").put("step_seconds",1.0/60)
                        .toString(2).getBytes("UTF-8"));
                    presenter.dispatch(new SolumVfxFrameContext(index,1f/60,true,query,0,2.3f,7.5f,0,-.18f,-1),
                        new SolumVfxHeroRequest(recipes[clip],true,900+clip,"A08_VIDEO",
                            clip==1?-1.5f:0,clip==0?.05f:1.05f,0,0,-.08f,-1,impact));
                    boolean accepted=false;
                    for(int retry=0;retry<10&&!accepted;retry++) {
                        accepted=renderer.beginFrame(movie.swap,System.nanoTime());
                        if(!accepted)Thread.sleep(4);
                    }
                    require(accepted,"A08_VIDEO_FRAME_REJECTED_"+index);
                    renderer.setPresentationTime(index*1_000_000_000L/60);
                    renderer.render(view);renderer.endFrame();engine.flushAndWait();movie.submitted(index);
                }
            }
            movie.finish();
            Files.write(movieRoot.resolve("video_progress.json"),new JSONObject().put("status","ENCODE_COMPLETE")
                .put("submitted_frames",total).put("encoded_frames",total).put("host_decode_verification","PENDING")
                .toString(2).getBytes("UTF-8"));
        } finally {
            presenter.deactivate("A08_VIDEO_RESTORE");view.setViewport(new Viewport(0,0,WIDTH,HEIGHT));
        }
        return new JSONObject().put("path","native_recording/reel.mp4").put("frames",total)
            .put("width",side).put("height",side).put("capture_fps",60).put("duration_seconds",total/60.0)
            .put("sequence","fire3s/trail1.6s/impact1.95s").put("readbacks_in_video",0)
            .put("frame_parity","ENCODER_INPUT_OUTPUT_COUNT_CHECKED").put("realtime_fps","NOT_MEASURED");
    }

    /** Offline-cooked atlas, canonical authoring data, SAME physical presenter. */
    private static void runProjectVideo(Engine engine,Renderer renderer,View view,SwapChain swap,
            SolumFilamentHeroVfxPresenter presenter,Handler readback,String output,FixedSurfaceQuery query,Path root)throws Exception {
        Path file=Paths.get(output).resolve("project_gpu_receipt.json");
        JSONObject result=new JSONObject().put("status","STARTED").put("scope","A06_BAKED_CLIP_MECHANICS")
            .put("performance_verdict","NOT_MEASURED").put("representation","BAKED_2D_NOT_SIMULATION")
            .put("preview_retrigger_scope","WITHIN_ONE_EVENT_NO_GLOBAL_PREVIEW_RESTART").put("timestep",.035);
        Files.write(file,result.toString(2).getBytes("UTF-8"));
        SolumVfxResourceCatalog.Resource atlas=projectTexture(root,"atlas.png","proof.baked");
        try {
            SolumVfxResourceManifest.save(root,root.resolve("clip.svfxpack"),new SolumVfxResourceCatalog.Resource[]{atlas,
                SolumVfxProjectResources.maskView(atlas)},"Original two-frame offline video preparation diagnostic");
            try(AutoCloseable scope=SolumVfxResourceManifest.load(root,root.resolve("clip.svfxpack")).activate()) {
                try {
                    SolumVfxAuthoringApi api=new SolumVfxAuthoringApi();require(api.apply(projectVideoRecipe(atlas,true)),api.status());
                    require(api.saveToFile(root.resolve("clip.svfx"),api.documentRevision()),api.status());
                    SolumVfxAuthoringApi reopened=new SolumVfxAuthoringApi();
                    require(reopened.loadFromFile(root.resolve("clip.svfx"),reopened.documentRevision()),reopened.status());
                    SolumVfxRecipe loop=reopened.recipe();
                    Capture baseline=run(engine,renderer,view,swap,presenter,readback,output,"00_BASELINE",null,query,900,8,false,null);
                    result.put("gpu_executed",true);
                    Capture before=run(engine,renderer,view,swap,presenter,readback,output,"01_BEFORE_ONSET",loop,query,900,4,false,baseline.argb);
                    Capture early=run(engine,renderer,view,swap,presenter,readback,output,"02_EARLY",loop,query,900,7,false,baseline.argb);
                    Capture late=run(engine,renderer,view,swap,presenter,readback,output,"03_LATE",loop,query,900,18,false,baseline.argb);
                    int assignments=presenter.verifyActiveMaterialAssignments();
                    Capture repeat=run(engine,renderer,view,swap,presenter,readback,output,"04_REPEAT",loop,query,900,21,false,baseline.argb);
                    Capture ended=run(engine,renderer,view,swap,presenter,readback,output,"05_ONCE_END",projectVideoRecipe(atlas,false),query,900,25,false,baseline.argb);
                    Capture fade=run(engine,renderer,view,swap,presenter,readback,output,"06_FADE",loop,query,900,6,false,baseline.argb);
                    SolumVfxSystem.Layer fadingLayer=loop.system.layers[0];
                    SolumVfxRecipe unfadedRecipe=loop.withSystem(loop.system.withLayers(new SolumVfxSystem.Layer[]{
                        fadingLayer.withMaterialDefinition(fadingLayer.material.withSource("opacity",SolumVfxParameterSource.constant(1)))}));
                    Capture unfaded=run(engine,renderer,view,swap,presenter,readback,output,"08_NO_FADE_CONTROL",unfadedRecipe,query,900,6,false,baseline.argb);
                    Capture restore=run(engine,renderer,view,swap,presenter,readback,output,"07_RESTORE",null,query,900,8,false,baseline.argb);
                    int reds=dominantPixels(early,baseline,true), greens=dominantPixels(late,baseline,false),
                        repeatedReds=dominantPixels(repeat,baseline,true);
                    result.put("before_onset_changed",before.changed).put("early_changed",early.changed)
                        .put("late_changed",late.changed).put("repeat_changed",repeat.changed)
                        .put("once_end_changed",ended.changed).put("fade_changed",fade.changed)
                        .put("restore_changed",restore.changed).put("early_red_pixels",reds)
                        .put("late_green_pixels",greens).put("repeat_red_pixels",repeatedReds)
                        .put("native_assignments",assignments).put("atlas_texture_id",atlas.id);
                    long fadedEnergy=pixelEnergy(fade,baseline), unfadedEnergy=pixelEnergy(unfaded,baseline);
                    result.put("fade_same_age_energy",fadedEnergy).put("unfaded_same_age_energy",unfadedEnergy)
                        .put("fade_comparison_frames",6).put("fade_comparison_event_revision",900);
                    Files.write(file,result.toString(2).getBytes("UTF-8"));
                    require(before.changed==0,"BAKED_ONSET_NOT_EXECUTED");
                    require(reds>40&&greens>40&&repeatedReds>40,"BAKED_FRAME_OR_LOOP_NOT_EXECUTED");
                    require(ended.changed==0,"BAKED_ONCE_END_NOT_EXECUTED");
                    require(fade.changed>40&&fadedEnergy>0&&fadedEnergy<unfadedEnergy*.95,"BAKED_FADE_NOT_EXECUTED");
                    require(assignments>0&&restore.changed==0,"BAKED_ASSIGNMENT_OR_RESTORE_FAILED");
                } finally {presenter.release();}
            }
            require(SolumVfxResourceCatalog.find(atlas.id)==null,"BAKED_CATALOG_LEAK");
            result.put("status","GPU_BAKED_CLIP_MECHANICS_PASS").put("catalog_restored",true);
        } catch(Throwable error) {
            result.put("status","FAIL").put("OWNER","A06_BAKED_CLIP_PROOF").put("REASON_CODE",String.valueOf(error))
                .put("INPUT_STATE","COOKED_ATLAS_CANONICAL_REOPEN").put("EXPECTED","ONSET_FRAME_LOOP_FADE_RESTORE")
                .put("ACTUAL","GATE_REJECTED").put("ACTION_TAKEN","RELEASE_KEEP_EVIDENCE");
            throw error;
        } finally {Files.write(file,result.toString(2).getBytes("UTF-8"));}
    }

    private static int dominantPixels(Capture capture,Capture baseline,boolean red) {
        int count=0;
        for(int i=0;i<capture.argb.length;i++) {
            if(capture.argb[i]==baseline.argb[i])continue;
            int pixel=capture.argb[i],r=(pixel>>>16)&255,g=(pixel>>>8)&255;
            if(red?r>g+25:g>r+25)count++;
        }
        return count;
    }

    private static long pixelEnergy(Capture capture,Capture baseline) {
        long sum=0;
        for(int i=0;i<capture.argb.length;i++)for(int shift=0;shift<=16;shift+=8)
            sum+=Math.abs(((capture.argb[i]>>>shift)&255)-((baseline.argb[i]>>>shift)&255));
        return sum;
    }

    /** Same presenter, resources and readback; changes only authored curve inputs. */
    private static void runProjectCurves(Engine engine,Renderer renderer,View view,SwapChain swap,
            SolumFilamentHeroVfxPresenter presenter,Handler readback,String output,FixedSurfaceQuery query,Path root) throws Exception {
        Path file=Paths.get(output).resolve("project_gpu_receipt.json");
        JSONObject result=new JSONObject().put("status","STARTED").put("scope","A04_CURVE_MECHANICS")
            .put("performance_verdict","NOT_MEASURED").put("visual_quality_verdict","DIAGNOSTIC_ONLY");
        Files.write(file,result.toString(2).getBytes("UTF-8"));
        SolumVfxResourceCatalog.Resource red=projectTexture(root,"red.png","proof.red");
        try(AutoCloseable scope=SolumVfxProjectResources.activate(new SolumVfxResourceCatalog.Resource[]{red,SolumVfxProjectResources.maskView(red)})) {
            try {
                rawScalarRegression(presenter);
                Capture baseline=run(engine,renderer,view,swap,presenter,readback,output,"00_BASELINE",null,query,900,8,false,null);
                SolumVfxAuthoringApi api=new SolumVfxAuthoringApi();require(api.apply(projectRecipe(red,null)),api.status());
                SolumVfxGestureCurve.Mapping unit=SolumVfxGestureCurve.Mapping.normalized(.4,1.2);
                require(api.setLayerGesture("project.layer",SolumVfxAuthoringApi.CurveTarget.SIZE,"proof.size",
                    new double[]{0,.4,1},new double[]{0,1,1},unit,0,0,api.documentRevision()),api.status());
                Path saved=root.resolve("curve.svfx");require(api.saveToFile(saved,api.documentRevision()),api.status());
                SolumVfxAuthoringApi loaded=new SolumVfxAuthoringApi();require(loaded.loadFromFile(saved,loaded.documentRevision()),loaded.status());
                Capture small=run(engine,renderer,view,swap,presenter,readback,output,"01_SIZE_EARLY",loaded.recipe(),query,900,1,false,baseline.argb);
                Capture large=run(engine,renderer,view,swap,presenter,readback,output,"02_SIZE_LATE",loaded.recipe(),query,900,24,false,baseline.argb);
                require(api.apply(projectRecipe(red,null)),api.status());
                require(api.setLayerGesture("project.layer",SolumVfxAuthoringApi.CurveTarget.OPACITY,"proof.opacity",
                    new double[]{0,.4,1},new double[]{0,1,1},SolumVfxGestureCurve.Mapping.normalized(.05,1),0,0,api.documentRevision()),api.status());
                Capture low=run(engine,renderer,view,swap,presenter,readback,output,"03_OPACITY_EARLY",api.recipe(),query,900,1,false,baseline.argb);
                Capture high=run(engine,renderer,view,swap,presenter,readback,output,"04_OPACITY_LATE",api.recipe(),query,900,24,false,baseline.argb);
                require(api.apply(projectRibbonRecipe(red)),api.status());
                require(api.setLayerGesture("project.layer",SolumVfxAuthoringApi.CurveTarget.RIBBON_WIDTH,"proof.path",
                    new double[]{0,.5,1},new double[]{0,0,0},SolumVfxGestureCurve.Mapping.normalized(.1,1),0,0,api.documentRevision()),api.status());
                Capture narrow=run(engine,renderer,view,swap,presenter,readback,output,"05_PATH_NARROW",api.recipe(),query,900,16,false,baseline.argb,false);
                require(api.setLayerGesture("project.layer",SolumVfxAuthoringApi.CurveTarget.RIBBON_WIDTH,"proof.path",
                    new double[]{0,.5,1},new double[]{0,1,0},SolumVfxGestureCurve.Mapping.normalized(.1,1),0,0,api.documentRevision()),api.status());
                Capture wide=run(engine,renderer,view,swap,presenter,readback,output,"06_PATH_WIDE",api.recipe(),query,900,16,false,baseline.argb,false);
                int assigned=presenter.verifyActiveMaterialAssignments();
                Capture restore=run(engine,renderer,view,swap,presenter,readback,output,"07_RESTORE",null,query,900,8,false,baseline.argb);
                result.put("size_early_pixels",small.changed).put("size_late_pixels",large.changed)
                    .put("opacity_difference",pixelDifference(low.argb,high.argb))
                    .put("path_narrow_pixels",narrow.changed).put("path_wide_pixels",wide.changed)
                    .put("restore_pixels",restore.changed).put("raw_scalar_transport","PASS")
                    .put("native_assignments",assigned).put("red_texture_id",red.id);
                Files.write(file,result.toString(2).getBytes("UTF-8"));
                require(small.changed>20&&large.changed>small.changed*2,"CURVE_SIZE_NOT_EXECUTED");
                require(pixelDifference(low.argb,high.argb)>40,"CURVE_OPACITY_NOT_EXECUTED");
                require(narrow.changed>10&&wide.changed>narrow.changed*1.3,"CURVE_PATH_NOT_EXECUTED");
                require(assigned>0&&restore.changed==0,"CURVE_ASSIGNMENT_OR_RESTORE_FAILED");
                result.put("status","GPU_CURVE_MECHANICS_PASS");
            } finally {presenter.deactivate("A04_RESTORE");}
        } catch(Throwable error) {
            result.put("status","FAIL").put("OWNER","CoreV2_CURVES").put("REASON_CODE",error.toString())
                .put("INPUT_STATE","A04_CANONICAL_GESTURES").put("EXPECTED","TIME_PATH_CHANGE_AND_RESTORE")
                .put("ACTUAL","NOT_PROVEN").put("ACTION_TAKEN","STOP_PRESERVE_EVIDENCE");
            throw error;
        } finally {Files.write(file,result.toString(2).getBytes("UTF-8"));}
        require(SolumVfxResourceCatalog.find(red.id)==null,"CURVE_RESOURCE_SCOPE_LEAK");
    }

    /** Raw controls belong to CUSTOM0, never the UV1 field Filament flips. */
    private static void rawScalarRegression(SolumFilamentHeroVfxPresenter presenter) throws Exception {
        java.lang.reflect.Field field=SolumFilamentHeroVfxPresenter.class.getDeclaredField("layerFrameBlend");field.setAccessible(true);
        float saved=field.getFloat(presenter);
        java.lang.reflect.Method method=SolumFilamentHeroVfxPresenter.class.getDeclaredMethod("vertex",java.nio.FloatBuffer.class,
            float.class,float.class,float.class,float.class,float.class,float.class,float.class,float.class,float.class);
        method.setAccessible(true);
        java.nio.FloatBuffer buffer=java.nio.FloatBuffer.allocate(17);
        try {for(float value:new float[]{0,.125f,.75f,1}) {
            field.setFloat(presenter,value);buffer.clear();
            method.invoke(presenter,buffer,0f,0f,0f,0f,0f,1f,1f,1f,1f);
            require(Float.floatToIntBits(buffer.get(10))==Float.floatToIntBits(value),"RAW_CUSTOM_CONTROL_CHANGED");
        }} finally {field.setFloat(presenter,saved);}
    }

    private static SolumVfxRecipe projectRibbonRecipe(SolumVfxResourceCatalog.Resource texture) {
        SolumVfxRecipe base=projectRecipe(texture,null);SolumVfxSystem.Layer s=base.system.layers[0];
        SolumVfxSystem.Layer l=new SolumVfxSystem.Layer(s.id,s.revision,true,s.space,SolumVfxSystem.SpawnShape.LINE,
            SolumVfxSystem.RendererType.RIBBON,s.surfaceFilter,32,s.lifetime,s.spawnRadius,
            SolumVfxParameterSource.constant(.15f),s.material,new SolumVfxSystem.Module[]{
                SolumVfxSystem.Module.vector("path_direction",SolumVfxSystem.ModuleType.BEAM_DIRECTION,
                    SolumVfxParameterSource.constant(1),SolumVfxParameterSource.constant(0),SolumVfxParameterSource.constant(0))},s.events,
            s.meshResourceId,s.maskResourceId,s.coverageMode);
        return base.withSystem(base.system.withLayers(new SolumVfxSystem.Layer[]{l}));
    }

    /** Targeted read of already emitted CPU attributes, not a reconstructed Conductor decision. */
    private static JSONObject projectAtlasState(SolumFilamentHeroVfxPresenter presenter) throws Exception {
        java.lang.reflect.Field blend=SolumFilamentHeroVfxPresenter.class.getDeclaredField("layerFrameBlend");
        blend.setAccessible(true);
        java.lang.reflect.Field frames=SolumFilamentHeroVfxPresenter.class.getDeclaredField("executedAtlasFrame");
        frames.setAccessible(true);
        java.lang.reflect.Field buffers=SolumFilamentHeroVfxPresenter.class.getDeclaredField("uploadFloats");
        buffers.setAccessible(true);
        java.lang.reflect.Field bindings=SolumFilamentHeroVfxPresenter.class.getDeclaredField("compiledLayerBindings");
        bindings.setAccessible(true);
        java.lang.reflect.Field spans=SolumFilamentHeroVfxPresenter.class.getDeclaredField("spanMaterialBinding");
        spans.setAccessible(true);
        java.lang.reflect.Field keys=SolumFilamentHeroVfxPresenter.class.getDeclaredField("materialBindingKeys");
        keys.setAccessible(true);
        int requested=((int[])bindings.get(presenter))[0], actual=((int[])spans.get(presenter))[0];
        org.json.JSONArray emitted=new org.json.JSONArray();
        for(java.nio.FloatBuffer buffer:(java.nio.FloatBuffer[])buffers.get(presenter)) {
            if(buffer==null || buffer.limit()<68)continue;
            emitted.put(new JSONObject().put("u0",buffer.get(3)).put("u1",buffer.get(20))
                .put("uv1_blend",buffer.get(10)));
        }
        return new JSONObject().put("computed_blend",blend.getFloat(presenter))
            .put("executed_frame",((int[])frames.get(presenter))[0]).put("emitted_ring_attributes",emitted)
            .put("compiled_material_index",requested).put("submitted_material_index",actual)
            .put("submitted_material_key",((String[])keys.get(presenter))[actual]);
    }

    /** Host/cold preflight of the exact same fixture factory, before any GPU setup. */
    private static void validateProjectAdmission(Path root) throws Exception {
        FixedSurfaceQuery receiver=new FixedSurfaceQuery();SolumVfxSceneHit hit=new SolumVfxSceneHit();
        require(!receiver.supportsDecalPlane(0,.03f,-2.2f,0,1,0,1),"UNCERTIFIED_QUERY_ACCEPTED");
        receiver.certifiedPlane=true;
        require(receiver.supportsDecalPlane(0,.03f,-2.2f,0,1,0,1),"FINITE_PLANE_NOT_CERTIFIED");
        require(!receiver.supportsDecalPlane(5.5f,.03f,0,0,1,0,1),"PLANE_FOOTPRINT_ESCAPED");
        require(!receiver.supportsDecalPlane(0,.03f,0,0,1,0,Float.NaN),"NONFINITE_PLANE_RADIUS");
        require(!receiver.supportsDecalPlane(0,.03f,0,0,-1,0,1),"WRONG_PLANE_NORMAL");
        require(receiver.traceSegment(0,1,-2.2f,0,-1,-2.2f,hit)&&Math.abs(hit.fraction-.485f)<.00001f,
            "PLANE_SEGMENT_INTERSECTION_WRONG");
        require(!receiver.traceSegment(7,1,0,7,-1,0,hit),"PLANE_OUTSIDE_BOUNDS_HIT");
        require(!receiver.traceSegment(0,1,0,1,1,0,hit),"PARALLEL_PLANE_HIT");
        SolumVfxResourceCatalog.Resource red=projectTexture(root,"red.png","proof.red");
        SolumVfxResourceCatalog.Resource green=projectTexture(root,"green.png","proof.green");
        SolumVfxResourceCatalog.Resource atlas=projectTexture(root,"atlas.png","proof.atlas");
        SolumVfxResourceCatalog.Resource erosion=SolumVfxProjectResources.texture(root,"erosion.png","proof.erosion",
            SolumVfxResourceCatalog.MaterialPath.NONE,SolumVfxResourceCatalog.ColorSpace.LINEAR_DATA,
            SolumVfxResourceCatalog.AlphaSemantic.DATA_MASK,SolumVfxResourceCatalog.Wrap.CLAMP);
        SolumVfxResourceCatalog.Resource mesh=SolumVfxProjectResources.mesh(root,"triangle.svxm","proof.triangle",3,3,
            SolumVfxResourceCatalog.MeshCoordinateBasis.SOLUM_Y_UP);
        try(AutoCloseable scope=SolumVfxProjectResources.activate(new SolumVfxResourceCatalog.Resource[]{red,
                SolumVfxProjectResources.maskView(red),green,SolumVfxProjectResources.maskView(green),mesh,
                erosion,SolumVfxProjectResources.maskView(erosion),atlas,SolumVfxProjectResources.maskView(atlas)})) {
            for(SolumVfxRecipe recipe:new SolumVfxRecipe[]{projectRecipe(red,null),projectRecipe(green,null),projectRecipe(red,mesh),
                    projectErosionRecipe(red,erosion),projectAtlasRecipe(atlas),projectRibbonRecipe(red),
                    projectVideoRecipe(atlas,true),projectVideoRecipe(atlas,false)}) {
                SolumVfxRecipeCompiler.Result result=new SolumVfxRecipeCompiler().compile(recipe);
                require(result.accepted(),result.reason);
            }
        }
        System.out.println("PROJECT_RESOURCE_ADMISSION=PASS CASES=8 GPU=NOT_STARTED");
    }

    private static SolumVfxRecipe projectErosionRecipe(SolumVfxResourceCatalog.Resource red,
            SolumVfxResourceCatalog.Resource erosion) {
        SolumVfxRecipe base=projectRecipe(red,null);
        SolumVfxSystem.Layer layer=base.system.layers[0];
        SolumVfxSystem.MaterialDefinition material=layer.material.withContract(SolumVfxSystem.AtlasPlayback.STATIC,
            erosion.id+".mask",1,1,0,0,false).withSurfaceSources(
                SolumVfxParameterSource.constant(.5f),SolumVfxParameterSource.constant(.01f));
        return base.withSystem(base.system.withLayers(new SolumVfxSystem.Layer[]{layer.withMaterialDefinition(material)}));
    }

    private static SolumVfxRecipe projectAtlasRecipe(SolumVfxResourceCatalog.Resource atlas) {
        SolumVfxRecipe base=projectRecipe(atlas,null);
        SolumVfxSystem.Layer layer=base.system.layers[0];
        SolumVfxSystem.MaterialDefinition material=layer.material.withTextureResource(atlas.id,2,1)
            .withAtlasPlayback(SolumVfxSystem.AtlasPlayback.ANIMATED);
        SolumVfxSystem.Layer animated=new SolumVfxSystem.Layer(layer.id,1,true,layer.space,layer.spawnShape,
            SolumVfxSystem.RendererType.FLIPBOOK,layer.surfaceFilter,layer.budget,layer.lifetime,
            layer.spawnRadius,layer.size,material,new SolumVfxSystem.Module[]{SolumVfxSystem.Module.scalar(
                "atlas_clock",SolumVfxSystem.ModuleType.UV_ANIMATION,SolumVfxParameterSource.constant(4))},
            layer.events,"none",layer.maskResourceId,layer.coverageMode);
        return base.withSystem(base.system.withLayers(new SolumVfxSystem.Layer[]{animated}));
    }

    private static SolumVfxRecipe projectRecipe(SolumVfxResourceCatalog.Resource texture,
            SolumVfxResourceCatalog.Resource mesh) {
        SolumVfxSystem.MaterialDefinition material=new SolumVfxSystem.MaterialDefinition("project.material",1,
            SolumVfxColorSource.constant(1,1,1,1),SolumVfxParameterSource.constant(4),SolumVfxParameterSource.constant(1),
            SolumVfxSystem.BlendMode.ADDITIVE,SolumVfxSystem.DepthBehavior.TEST_NO_WRITE,texture.id,1,1,
            SolumVfxParameterSource.constant(0),"none",false,false,false,false,false);
        SolumVfxSystem.Layer layer=new SolumVfxSystem.Layer("project.layer",1,true,SolumVfxSystem.Space.WORLD,
            SolumVfxSystem.SpawnShape.POINT,mesh==null?SolumVfxSystem.RendererType.SPRITE:SolumVfxSystem.RendererType.MESH,
            SolumVfxSystem.SurfaceFilter.ANY,1,SolumVfxParameterSource.constant(2),SolumVfxParameterSource.constant(0),
            SolumVfxParameterSource.constant(1.2f),material,new SolumVfxSystem.Module[0],new SolumVfxSystem.EventBinding[0],
            mesh==null?"none":mesh.id,SolumVfxResourceCatalog.defaultMaskId(texture.id),SolumVfxSystem.CoverageMode.QUAD);
        SolumVfxSystem system=new SolumVfxSystem("project.system",1,new SolumVfxSystem.Layer[]{layer},"native.authoring");
        return new SolumVfxRecipe("project.resource",1,SolumVfxRecipe.Archetype.AURA,SolumVfxRecipe.Attachment.WORLD,
            SolumVfxRecipe.SurfaceSemantic.STONE,SolumVfxRecipe.ColorTheme.CUSTOM,1,1,1,1,1,1,
            true,false,mesh!=null,false,1,1,2,2,.1f,8,0,system,null,null);
    }

    private static SolumVfxRecipe withSpriteCoverage(
            SolumVfxRecipe source, SolumVfxSystem.CoverageMode mode) {
        SolumVfxAuthoringApi api = new SolumVfxAuthoringApi();
        require(api.apply(source), "V3_COVERAGE_SOURCE_REJECTED");
        String[] layerIds = new String[source.system.layers.length];
        int count = 0;
        for (SolumVfxSystem.Layer layer : source.system.layers) {
            if (layer.renderer == SolumVfxSystem.RendererType.SPRITE
                    || layer.renderer == SolumVfxSystem.RendererType.FLIPBOOK) {
                layerIds[count++] = layer.id;
            }
        }
        for (int index = 0; index < count; index++) {
            require(api.setLayerCoverage(layerIds[index], mode),
                "V3_COVERAGE_EDIT_REJECTED_" + layerIds[index]);
        }
        return api.recipe();
    }

    private static SolumVfxRecipe stateModelRecipe(boolean stateful) {
        SolumVfxSystem.Layer seed = SolumVfxSystem.authoringLayer("state_model");
        SolumVfxSystem.Module[] modules = stateful
            ? new SolumVfxSystem.Module[] { SolumVfxSystem.Module.collision(
                "state_feedback", SolumVfxSystem.CollisionMode.GROUND,
                SolumVfxSystem.CollisionResponse.STICK) }
            : new SolumVfxSystem.Module[0];
        SolumVfxSystem.Layer layer = new SolumVfxSystem.Layer(
            "state_model", 1L, true, SolumVfxSystem.Space.WORLD,
            SolumVfxSystem.SpawnShape.POINT, SolumVfxSystem.RendererType.FLIPBOOK,
            SolumVfxSystem.SurfaceFilter.ANY, 12,
            SolumVfxParameterSource.constant(2.0f),
            SolumVfxParameterSource.constant(0.0f),
            SolumVfxParameterSource.constant(0.11f), seed.material,
            modules, seed.events, "none", "hero_atlas.alpha",
            SolumVfxSystem.CoverageMode.QUAD);
        SolumVfxSystem system = new SolumVfxSystem(
            stateful ? "state_model_stateful" : "state_model_stateless",
            1L, new SolumVfxSystem.Layer[] {layer},
            "FILAMENT_VFX_LAYERED_V3");
        return SolumVfxRecipe.heroProjectile().withSystem(system);
    }

    private static Capture run(
            Engine engine, Renderer renderer, View view, SwapChain swap,
            SolumFilamentHeroVfxPresenter presenter, Handler readback,
            String outputDirectory, String name, SolumVfxRecipe source,
            FixedSurfaceQuery query, long eventRevision, int frames,
            boolean moveParentAfterSpawn, int[] referenceArgb) throws Exception {
        return run(engine,renderer,view,swap,presenter,readback,outputDirectory,name,source,
            query,eventRevision,frames,moveParentAfterSpawn,referenceArgb,true);
    }

    private static Capture run(
            Engine engine, Renderer renderer, View view, SwapChain swap,
            SolumFilamentHeroVfxPresenter presenter, Handler readback,
            String outputDirectory, String name, SolumVfxRecipe source,
            FixedSurfaceQuery query, long eventRevision, int frames,
            boolean moveParentAfterSpawn, int[] referenceArgb, boolean impactAtBirth) throws Exception {
        return run(engine,renderer,view,swap,presenter,readback,outputDirectory,name,source,
            query,eventRevision,frames,moveParentAfterSpawn,referenceArgb,impactAtBirth,null);
    }

    private static Capture run(
            Engine engine, Renderer renderer, View view, SwapChain swap,
            SolumFilamentHeroVfxPresenter presenter, Handler readback,
            String outputDirectory, String name, SolumVfxRecipe source,
            FixedSurfaceQuery query, long eventRevision, int frames,
            boolean moveParentAfterSpawn, int[] referenceArgb, boolean impactAtBirth,
            float[] explicitOrigin) throws Exception {
        return run(engine,renderer,view,swap,presenter,readback,outputDirectory,name,source,query,eventRevision,
            frames,moveParentAfterSpawn,referenceArgb,impactAtBirth,explicitOrigin,null);
    }
    private static Capture run(
            Engine engine, Renderer renderer, View view, SwapChain swap,
            SolumFilamentHeroVfxPresenter presenter, Handler readback,
            String outputDirectory, String name, SolumVfxRecipe source,
            FixedSurfaceQuery query, long eventRevision, int frames,
            boolean moveParentAfterSpawn, int[] referenceArgb, boolean impactAtBirth,
            float[] explicitOrigin,JSONObject constructionSpec) throws Exception {
        return run(engine,renderer,view,swap,presenter,readback,outputDirectory,name,source,query,eventRevision,
            frames,moveParentAfterSpawn,referenceArgb,impactAtBirth,explicitOrigin,constructionSpec,null);
    }
    private static Capture run(
            Engine engine, Renderer renderer, View view, SwapChain swap,
            SolumFilamentHeroVfxPresenter presenter, Handler readback,
            String outputDirectory, String name, SolumVfxRecipe source,
            FixedSurfaceQuery query, long eventRevision, int frames,
            boolean moveParentAfterSpawn, int[] referenceArgb, boolean impactAtBirth,
            float[] explicitOrigin,JSONObject constructionSpec,Path constructionRoot) throws Exception {
        presenter.clearConstructionTimeline();
        presenter.deactivate("SCENARIO_SWITCH");
        // Use the same trusted native stage provider as SolumVfxAuthoringApi.
        // A default compiler cannot admit canonical authored construction stages.
        SolumVfxRecipeCompiler.Result admission = source == null ? null
            : new SolumVfxRecipeCompiler(SolumVfxNativeStageCompiler.compilerOrNull()).compile(source);
        SolumVfxCompiledRecipe compiled = admission == null ? null : admission.compiled;
        if (source != null && compiled == null) {
            throw new IllegalStateException("COMPILE_REJECTED_" + name + ":" + admission.reason);
        }
        bindConstruction(presenter,compiled,constructionSpec,constructionRoot);
        return runBoundConstruction(engine,renderer,view,swap,presenter,readback,outputDirectory,name,source,query,eventRevision,frames,
            moveParentAfterSpawn,referenceArgb,impactAtBirth,explicitOrigin,compiled);
    }

    /** One cold, hash-checked native binding path shared by stills and REEL. */
    private static void bindConstruction(SolumFilamentHeroVfxPresenter presenter,SolumVfxCompiledRecipe compiled,
            JSONObject constructionSpec,Path constructionRoot)throws Exception {
        if(constructionSpec!=null) {
            require(constructionSpec.length()==(constructionSpec.has("geometry_files")?4:3),"CONSTRUCTION_SPEC_SCHEMA");
            org.json.JSONArray ids=constructionSpec.getJSONArray("layer_ids"),packet=constructionSpec.getJSONArray("packet");
            require(ids.length()>0&&ids.length()<=24&&packet.length()<=2048,"CONSTRUCTION_PACKET_BUDGET");
            String[] layerIds=new String[ids.length()];double[] data=new double[packet.length()];
            for(int i=0;i<layerIds.length;i++)layerIds[i]=ids.getString(i);
            for(int i=0;i<data.length;i++)data[i]=packet.getDouble(i);
            SolumVfxConstructionTimeline binding=new SolumVfxConstructionTimeline(compiled,
                constructionSpec.getString("source_sha256"),layerIds,data);
            boolean adopted=false;
            try {
                org.json.JSONArray functions=constructionSpec.optJSONArray("geometry_files");
                if(functions!=null) {
                    require(constructionRoot!=null&&functions.length()<=layerIds.length,"CONSTRUCTION_GEOMETRY_ROOT");
                    java.util.HashSet<Integer> used=new java.util.HashSet<>();
                    for(int i=0;i<functions.length();i++) {
                        JSONObject f=functions.getJSONObject(i);int layer=f.getInt("layer");String relative=f.getString("path");
                        require(f.length()==3&&layer>=0&&layer<layerIds.length&&used.add(layer)
                            &&relative.matches("[A-Za-z0-9_-]+\\.svxf"),"CONSTRUCTION_GEOMETRY_FILE_SCHEMA");
                        Path path=constructionRoot.resolve(relative).normalize();
                        require(path.startsWith(constructionRoot)&&Files.size(path)<=8*1024*1024,"CONSTRUCTION_GEOMETRY_FILE_SCOPE");
                        byte[] bytes=Files.readAllBytes(path);
                        require(SolumVfxProjectResources.sha256(bytes).equals(f.getString("sha256")),"CONSTRUCTION_GEOMETRY_FILE_HASH");
                        binding.bindGeometryPacket(layer,bytes);
                    }
                }
                presenter.bindConstructionTimeline(compiled,binding);adopted=true;
            }finally {if(!adopted)binding.close();}
        }
    }

    private static Capture runBoundConstruction(Engine engine,Renderer renderer,View view,SwapChain swap,
            SolumFilamentHeroVfxPresenter presenter,Handler readback,String outputDirectory,String name,
            SolumVfxRecipe source,FixedSurfaceQuery query,long eventRevision,int frames,boolean moveParentAfterSpawn,
            int[] referenceArgb,boolean impactAtBirth,float[] explicitOrigin,SolumVfxCompiledRecipe compiled)throws Exception {
        double[] gpu = new double[Math.max(1, frames - 4)];
        double[] cpu = new double[Math.max(1, frames - 4)];
        int gpuCount = 0;
        ByteBuffer pixels = ByteBuffer.allocateDirect(WIDTH * HEIGHT * 4);
        CountDownLatch done = new CountDownLatch(1);
        float[] actualCamera={0,2.3f,7.5f},actualForward={0,-.18f,-1},actualUp=new float[3];
        view.getCamera().getUpVector(actualUp);
        if(System.getenv("SOLUM_VFX_STUDIO_PROJECTS")!=null) {
            view.getCamera().getPosition(actualCamera);view.getCamera().getForwardVector(actualForward);
        }
        SolumVfxWarmPreviewProof.PreviewWorldClock sampleClock=new SolumVfxWarmPreviewProof.PreviewWorldClock();
        for (int frameIndex = 0; frameIndex < frames; frameIndex++) {
            float originX = moveParentAfterSpawn && frameIndex > 0 ? 2.8f : 0.0f;
            float originY = source != null
                    && source.archetype == SolumVfxRecipe.Archetype.AREA ? 0.06f : 1.05f;
            float originZ=0;
            if(explicitOrigin!=null) {
                originX=explicitOrigin[0]+(moveParentAfterSpawn&&frameIndex>0?2.8f:0);
                originY=explicitOrigin[1];originZ=explicitOrigin[2];
            }
            if (compiled != null) {
                long cpuStarted = System.nanoTime();
                SolumVfxImpactEvent impact = !impactAtBirth ? null : new SolumVfxImpactEvent(
                    0, 0.03f, -2.2f, 0, 1, 0, 0, -0.1f, -1,
                    source.intensity, "V2_PROOF", source.previewSurface,
                    System.nanoTime(), eventRevision);
                sampleClock.lastTime=frameIndex*.035f;
                presenter.dispatch(new SolumVfxFrameContext(
                    frameIndex, 0.035f, true, query,
                    actualCamera[0],actualCamera[1],actualCamera[2],actualForward[0],actualForward[1],actualForward[2],
                    actualUp[0],actualUp[1],actualUp[2],0,0,0,sampleClock),
                    new SolumVfxHeroRequest(compiled, true, eventRevision,
                        "PROOF_WORLD", originX, originY, originZ, 0, -0.08f, -1, impact));
                if (frameIndex >= 4) {
                    cpu[Math.min(cpu.length - 1, frameIndex - 4)] =
                        (System.nanoTime() - cpuStarted) / 1_000_000.0;
                }
            }
            renderer.resetUserTime();
            if (!renderer.beginFrame(swap, System.nanoTime())) {
                throw new IllegalStateException("FRAME_REJECTED_" + name + "_" + frameIndex);
            }
            renderer.render(view);
            if (frameIndex == frames - 1) {
                renderer.readPixels(0, 0, WIDTH, HEIGHT,
                    new Texture.PixelBufferDescriptor(pixels,
                        Texture.Format.RGBA, Texture.Type.UBYTE,
                        1, 0, 0, 0, readback, done::countDown));
            }
            renderer.endFrame();
            engine.flushAndWait();
            double userTime = renderer.getUserTime();
            if (frameIndex >= 4 && Double.isFinite(userTime) && userTime >= 0) {
                // Filament user time is seconds.
                gpu[gpuCount++] = userTime * 1000.0;
            }
        }
        if (!done.await(10, TimeUnit.SECONDS)) {
            throw new IllegalStateException("READBACK_TIMEOUT_" + name);
        }
        Capture capture = analyze(
            name, pixels, gpu, gpuCount, presenter.status(), referenceArgb);
        if (compiled != null) {
            Arrays.sort(cpu);
            capture.cpuP50 = percentile(cpu, cpu.length, 0.50);
        }
        Bitmap bitmap = Bitmap.createBitmap(capture.argb, WIDTH, HEIGHT, Bitmap.Config.ARGB_8888);
        try (FileOutputStream stream =
                new FileOutputStream(outputDirectory + "/" + name + ".png")) {
            bitmap.compress(Bitmap.CompressFormat.PNG, 100, stream);
        }
        bitmap.recycle();
        if(System.getenv("SOLUM_VFX_AUTHORING_PROJECT")!=null) {
            System.out.println("PROJECT_RESOURCE_CAPTURE="+name+" CHANGED="+capture.changed
                +" HASH="+capture.hash+" TIMING=NOT_MEASURED STATUS="+capture.status);
        } else System.out.println("V2_CAPTURE=" + name
            + " CHANGED=" + capture.changed + " MAX=" + capture.maximum
            + " HASH=" + capture.hash + " GPU_P50_MS=" + capture.p50
            + " GPU_P95_MS=" + capture.p95 + " CPU_P50_MS=" + capture.cpuP50
            + " STATUS=" + capture.status);
        return capture;
    }

    private static Capture runWeather(
            Engine engine, Renderer renderer, View view, SwapChain swap,
            SolumFilamentVfxBackend backend, SolumVfxContract contract, Handler readback,
            String outputDirectory, String name, String systemId,
            FixedSurfaceQuery query, long frameBase, int frames,
            int[] referenceArgb) throws Exception {
        backend.deactivate("WEATHER_SCENARIO_SWITCH");
        SolumVfxContract.SystemDefinition definition = systemId == null
            ? null : contract.findParticleSystem(systemId);
        if (systemId != null && (definition == null || !definition.isDispatchable())) {
            throw new IllegalStateException("WEATHER_CONTRACT_UNAVAILABLE_" + systemId);
        }
        double[] gpu = new double[Math.max(1, frames - 4)];
        int gpuCount = 0;
        SolumVfxDispatchResult last = null;
        ByteBuffer pixels = ByteBuffer.allocateDirect(WIDTH * HEIGHT * 4);
        CountDownLatch done = new CountDownLatch(1);
        for (int frameIndex = 0; frameIndex < frames; frameIndex++) {
            if (definition != null) {
                backend.beginFrame(new SolumVfxFrameContext(
                    frameBase + frameIndex, 0.035f, true, query,
                    0.0f, 2.3f, 7.5f, 0.0f, -0.18f, -1.0f,
                    0.04f, 0.05f, 0.08f));
                last = backend.dispatchParticle(
                    definition,
                    new SolumVfxParticleRequest(
                        systemId, systemId, SolumVfxParticleRequest.CONTINUOUS,
                        1.0f, 600, -1L, 0.08f, -0.04f,
                        true, 0.35f, 0.35f, -0.94f));
                backend.endFrame();
            }
            renderer.resetUserTime();
            if (!renderer.beginFrame(swap, System.nanoTime())) {
                throw new IllegalStateException("FRAME_REJECTED_" + name + "_" + frameIndex);
            }
            renderer.render(view);
            if (frameIndex == frames - 1) {
                renderer.readPixels(0, 0, WIDTH, HEIGHT,
                    new Texture.PixelBufferDescriptor(pixels,
                        Texture.Format.RGBA, Texture.Type.UBYTE,
                        1, 0, 0, 0, readback, done::countDown));
            }
            renderer.endFrame();
            engine.flushAndWait();
            double userTime = renderer.getUserTime();
            if (frameIndex >= 4 && Double.isFinite(userTime) && userTime >= 0) {
                gpu[gpuCount++] = userTime * 1000.0;
            }
        }
        if (!done.await(10, TimeUnit.SECONDS)) {
            throw new IllegalStateException("READBACK_TIMEOUT_" + name);
        }
        String status = backend.getStatus();
        if (last != null) {
            require(last.hasVisibleDraw(),
                "WEATHER_NO_PHYSICAL_DRAW_" + systemId + "_" + last.status);
            status += "_VISIBLE_" + last.visibleParticles
                + "_DRAW_" + last.drawCalls;
        }
        Capture capture = analyze(
            name, pixels, gpu, gpuCount, status, referenceArgb);
        Bitmap bitmap = Bitmap.createBitmap(
            capture.argb, WIDTH, HEIGHT, Bitmap.Config.ARGB_8888);
        try (FileOutputStream stream =
                new FileOutputStream(outputDirectory + "/" + name + ".png")) {
            bitmap.compress(Bitmap.CompressFormat.PNG, 100, stream);
        }
        bitmap.recycle();
        System.out.println("V2_CAPTURE=" + name
            + " CHANGED=" + capture.changed + " MAX=" + capture.maximum
            + " HASH=" + capture.hash + " GPU_P50_MS=" + capture.p50
            + " GPU_P95_MS=" + capture.p95 + " STATUS=" + capture.status);
        return capture;
    }

    private static Capture runIndependent(
            Engine engine, Renderer renderer, View view, Scene scene, SwapChain swap,
            SolumFilamentVfxBackend backend, AssetManager assets, Handler readback,
            String outputDirectory, String name, SolumVfxRecipe source,
            FixedSurfaceQuery query, long eventBase, int eventCount, int frames,
            int[] referenceArgb) throws Exception {
        backend.deactivate("V3_INDEPENDENT_SCENARIO_SWITCH");
        SolumVfxRecipeCompiler.Result compiledResult =
            new SolumVfxRecipeCompiler().compile(source);
        require(compiledResult.accepted(), "V3_INDEPENDENT_COMPILE_REJECTED_" + name);
        SolumVfxCompiledRecipe compiled = compiledResult.compiled;
        SolumVfxEventChannel.Record[] events = makeEvents(eventBase, eventCount);
        SolumFilamentHeroVfxPresenter[] presenters =
            new SolumFilamentHeroVfxPresenter[eventCount];
        for (int index = 0; index < eventCount; index++) {
            presenters[index] = new SolumFilamentHeroVfxPresenter(assets, engine, scene);
        }
        double[] gpu = new double[Math.max(1, frames - 4)];
        double[] cpu = new double[Math.max(1, frames - 4)];
        int gpuCount = 0;
        ByteBuffer pixels = ByteBuffer.allocateDirect(WIDTH * HEIGHT * 4);
        CountDownLatch done = new CountDownLatch(1);
        try {
            for (int frameIndex = 0; frameIndex < frames; frameIndex++) {
                long cpuStarted = System.nanoTime();
                for (int index = 0; index < eventCount; index++) {
                    SolumVfxEventChannel.Record record = events[index];
                    SolumVfxImpactEvent impact = new SolumVfxImpactEvent(
                        record.positionX, record.positionY, record.positionZ,
                        record.normalX, record.normalY, record.normalZ,
                        record.normalX, record.normalY, record.normalZ,
                        record.energy, "V3_INDEPENDENT",
                        parseSurface(record.surfaceSemanticId),
                        record.timeNanos, record.revision);
                    presenters[index].dispatch(new SolumVfxFrameContext(
                            eventBase + frameIndex, 0.035f, true, query,
                            0.0f, 2.3f, 7.5f, 0.0f, -0.18f, -1.0f,
                            0.04f, 0.05f, 0.08f),
                        new SolumVfxHeroRequest(compiled, true, record.revision,
                            "V3_INDEPENDENT", record.positionX, record.positionY,
                            record.positionZ, record.normalX, record.normalY, record.normalZ,
                            impact));
                }
                if (frameIndex >= 4) {
                    cpu[Math.min(cpu.length - 1, frameIndex - 4)] =
                        (System.nanoTime() - cpuStarted) / 1_000_000.0;
                }
                renderer.resetUserTime();
                if (!renderer.beginFrame(swap, System.nanoTime())) {
                    throw new IllegalStateException(
                        "FRAME_REJECTED_" + name + "_" + frameIndex);
                }
                renderer.render(view);
                if (frameIndex == frames - 1) {
                    renderer.readPixels(0, 0, WIDTH, HEIGHT,
                        new Texture.PixelBufferDescriptor(pixels,
                            Texture.Format.RGBA, Texture.Type.UBYTE,
                            1, 0, 0, 0, readback, done::countDown));
                }
                renderer.endFrame();
                engine.flushAndWait();
                double userTime = renderer.getUserTime();
                if (frameIndex >= 4 && Double.isFinite(userTime) && userTime >= 0) {
                    gpu[gpuCount++] = userTime * 1000.0;
                }
            }
            if (!done.await(10, TimeUnit.SECONDS)) {
                throw new IllegalStateException("READBACK_TIMEOUT_" + name);
            }
            Capture capture = analyze(name, pixels, gpu, gpuCount,
                "VFX_V3_INDEPENDENT_EVENTS_" + eventCount + "_DRAWS_" + eventCount,
                referenceArgb);
            Arrays.sort(cpu);
            capture.cpuP50 = percentile(cpu, cpu.length, 0.50);
            Bitmap bitmap = Bitmap.createBitmap(
                capture.argb, WIDTH, HEIGHT, Bitmap.Config.ARGB_8888);
            try (FileOutputStream stream =
                    new FileOutputStream(outputDirectory + "/" + name + ".png")) {
                bitmap.compress(Bitmap.CompressFormat.PNG, 100, stream);
            }
            bitmap.recycle();
            System.out.println("V3_CAPTURE=" + name
                + " CHANGED=" + capture.changed + " MAX=" + capture.maximum
                + " HASH=" + capture.hash + " GPU_P50_MS=" + capture.p50
                + " GPU_P95_MS=" + capture.p95 + " CPU_P50_MS=" + capture.cpuP50
                + " STATUS=" + capture.status);
            return capture;
        } finally {
            for (SolumFilamentHeroVfxPresenter item : presenters) {
                if (item != null) item.release();
            }
        }
    }

    private static Capture runShared(
            Engine engine, Renderer renderer, View view, SwapChain swap,
            SolumFilamentVfxBackend backend, Handler readback,
            String outputDirectory, String name, SolumVfxRecipe source,
            FixedSurfaceQuery query, long eventBase, int eventCount, int frames,
            int[] referenceArgb) throws Exception {
        backend.deactivate("V3_SHARED_SCENARIO_SWITCH");
        SolumVfxRecipeCompiler.Result compiledResult =
            new SolumVfxRecipeCompiler().compile(source);
        require(compiledResult.accepted(), "V3_SHARED_COMPILE_REJECTED_" + name);
        SolumVfxCompiledRecipe compiled = compiledResult.compiled;
        require(backend.supportsSharedEvents(compiled),
            "V3_SHARED_BACKEND_UNSUPPORTED_" + name);
        SolumVfxEventChannel.Record[] events = makeEvents(eventBase, eventCount);
        double[] gpu = new double[Math.max(1, frames - 4)];
        int gpuCount = 0;
        SolumVfxDispatchResult last = null;
        ByteBuffer pixels = ByteBuffer.allocateDirect(WIDTH * HEIGHT * 4);
        CountDownLatch done = new CountDownLatch(1);
        for (int frameIndex = 0; frameIndex < frames; frameIndex++) {
            backend.beginFrame(new SolumVfxFrameContext(
                eventBase + frameIndex, 0.035f, true, query,
                0.0f, 2.3f, 7.5f, 0.0f, -0.18f, -1.0f,
                0.04f, 0.05f, 0.08f));
            last = backend.dispatchSharedEvents(
                compiled, events, frameIndex == 0 ? eventCount : 0);
            backend.endFrame();
            renderer.resetUserTime();
            if (!renderer.beginFrame(swap, System.nanoTime())) {
                throw new IllegalStateException("FRAME_REJECTED_" + name + "_" + frameIndex);
            }
            renderer.render(view);
            if (frameIndex == frames - 1) {
                renderer.readPixels(0, 0, WIDTH, HEIGHT,
                    new Texture.PixelBufferDescriptor(pixels,
                        Texture.Format.RGBA, Texture.Type.UBYTE,
                        1, 0, 0, 0, readback, done::countDown));
            }
            renderer.endFrame();
            engine.flushAndWait();
            double userTime = renderer.getUserTime();
            if (frameIndex >= 4 && Double.isFinite(userTime) && userTime >= 0) {
                gpu[gpuCount++] = userTime * 1000.0;
            }
        }
        if (!done.await(10, TimeUnit.SECONDS)) {
            throw new IllegalStateException("READBACK_TIMEOUT_" + name);
        }
        require(last != null && last.hasVisibleDraw() && last.drawCalls == 1,
            "V3_SHARED_NO_SINGLE_PHYSICAL_DRAW_" + name);
        Capture capture = analyze(
            name, pixels, gpu, gpuCount, backend.diagnosticStatus(), referenceArgb);
        Bitmap bitmap = Bitmap.createBitmap(
            capture.argb, WIDTH, HEIGHT, Bitmap.Config.ARGB_8888);
        try (FileOutputStream stream =
                new FileOutputStream(outputDirectory + "/" + name + ".png")) {
            bitmap.compress(Bitmap.CompressFormat.PNG, 100, stream);
        }
        bitmap.recycle();
        System.out.println("V3_CAPTURE=" + name
            + " CHANGED=" + capture.changed + " MAX=" + capture.maximum
            + " HASH=" + capture.hash + " GPU_P50_MS=" + capture.p50
            + " GPU_P95_MS=" + capture.p95 + " STATUS=" + capture.status);
        return capture;
    }

    private static SolumVfxEventChannel.Record[] makeEvents(long eventBase, int eventCount) {
        SolumVfxEventChannel.Record[] events = new SolumVfxEventChannel.Record[eventCount];
        for (int index = 0; index < eventCount; index++) {
            SolumVfxEventChannel.Record record = new SolumVfxEventChannel.Record();
            record.eventId = eventBase + index;
            record.revision = eventBase + index;
            record.type = index % 2 == 0
                ? SolumVfxEventChannel.Type.IMPACT : SolumVfxEventChannel.Type.FOOTSTEP;
            record.positionX = -2.1f + (index % 4) * 1.35f;
            record.positionY = 0.08f + (index / 4) * 0.35f;
            record.positionZ = -1.1f - (index / 4) * 1.25f;
            record.normalX = 0.0f; record.normalY = 1.0f; record.normalZ = 0.0f;
            record.energy = 0.72f + (index % 3) * 0.14f;
            record.surfaceSemanticId = index % 3 == 0 ? "STONE"
                : index % 3 == 1 ? "METAL" : "WATER";
            record.matterId = "V3_SHARED_PROOF";
            record.timeNanos = System.nanoTime();
            events[index] = record;
        }
        return events;
    }

    private static SolumVfxRecipe.SurfaceSemantic parseSurface(String value) {
        if (value == null) return SolumVfxRecipe.SurfaceSemantic.UNKNOWN;
        try { return SolumVfxRecipe.SurfaceSemantic.valueOf(value); }
        catch (IllegalArgumentException ignored) {
            return SolumVfxRecipe.SurfaceSemantic.UNKNOWN;
        }
    }

    private static Capture analyze(
            String name, ByteBuffer pixels, double[] gpu, int gpuCount, String status,
            int[] referenceArgb) {
        Capture capture = new Capture();
        capture.name = name;
        capture.argb = new int[WIDTH * HEIGHT];
        capture.status = status;
        pixels.rewind();
        long hash = 1469598103934665603L;
        for (int index = 0; index < capture.argb.length; index++) {
            int r = pixels.get() & 255;
            int g = pixels.get() & 255;
            int b = pixels.get() & 255;
            int a = pixels.get() & 255;
            capture.maximum = Math.max(capture.maximum, Math.max(r, Math.max(g, b)));
            capture.argb[index] = a << 24 | r << 16 | g << 8 | b;
            hash ^= capture.argb[index];
            hash *= 1099511628211L;
        }
        if (referenceArgb != null) {
            // Compare with a physically captured OFF frame. Filament's readable
            // swap-chain applies its output transform, so requested clear RGB is
            // not a valid readback-space baseline.
            capture.changed = pixelDifference(referenceArgb, capture.argb);
        }
        capture.hash = hash;
        if (gpuCount > 0) {
            Arrays.sort(gpu, 0, gpuCount);
            capture.p50 = percentile(gpu, gpuCount, 0.50);
            capture.p95 = percentile(gpu, gpuCount, 0.95);
        } else {
            capture.p50 = Double.NaN;
            capture.p95 = Double.NaN;
        }
        return capture;
    }

    /** Bounded canonical edit history on the SAME presenter/material cache, not
     * just a fresh component for every state. The fixture owns one RGBA input. */
    private static JSONObject runDynamicDefaults(AssetManager assets,Engine engine,Renderer renderer,
            View view,SwapChain swap,SolumFilamentHeroVfxPresenter presenter,Handler readback,
            FixedSurfaceQuery query,Path project,String output,float[] origin)throws Exception {
        SolumVfxAuthoringApi api=new SolumVfxAuthoringApi();
        require(api.loadFromFile(project.resolve("effect.svfx"),api.documentRevision()),api.status());
        SolumVfxSystem.Layer target=null;SolumVfxSystem.Module module=null;
        for(SolumVfxSystem.Layer layer:api.recipe().system.layers) {
            if(layer.renderer!=SolumVfxSystem.RendererType.FLIPBOOK)continue;
            SolumVfxSystem.Module candidate=SolumVfxMaterialProgram.dynamicModule(layer);
            if(candidate!=null){target=layer;module=candidate;break;}
        }
        require(target!=null,"DYNAMIC_DEFAULT_FIXTURE_REQUIRES_RGBA_FLIPBOOK");
        for(SolumVfxSystem.Layer layer:api.recipe().system.layers)
            if(!layer.id.equals(target.id))require(api.setLayerEnabled(layer.id,false),api.status());
        String baseDocument=api.exportDocument();
        Capture empty=run(engine,renderer,view,swap,presenter,readback,output,"DYNAMIC_EMPTY",null,query,900,5,false,null,false,origin);
        Capture base=run(engine,renderer,view,swap,presenter,readback,output,"DYNAMIC_BASE",api.recipe(),query,900,5,false,null,false,origin);
        Capture repeat=run(engine,renderer,view,swap,presenter,readback,output,"DYNAMIC_BASE_REPEAT",api.recipe(),query,900,5,false,null,false,origin);
        SolumVfxParameterSource zero=SolumVfxParameterSource.constant(0);
        require(api.setModule(target.id,module.id,new SolumVfxSystem.Module(module.id,module.stage,module.type,true,
            zero,zero,zero,zero,module.collisionMode,module.collisionResponse)),api.status());
        String zeroDocument=api.exportDocument();
        Capture boundZero=run(engine,renderer,view,swap,presenter,readback,output,"DYNAMIC_ZERO",api.recipe(),query,900,5,false,null,false,origin);
        require(api.setModuleEnabled(target.id,module.id,false),api.status());
        Capture disabled=run(engine,renderer,view,swap,presenter,readback,output,"DYNAMIC_DISABLED",api.recipe(),query,900,5,false,null,false,origin);
        require(api.undo()&&zeroDocument.equals(api.exportDocument()),"DYNAMIC_ZERO_UNDO_DOCUMENT");
        Capture undoZero=run(engine,renderer,view,swap,presenter,readback,output,"DYNAMIC_ZERO_UNDO",api.recipe(),query,900,5,false,null,false,origin);
        require(api.undo()&&baseDocument.equals(api.exportDocument()),"DYNAMIC_BASE_UNDO_DOCUMENT");
        Capture undoBase=run(engine,renderer,view,swap,presenter,readback,output,"DYNAMIC_BASE_UNDO",api.recipe(),query,900,5,false,null,false,origin);
        require(api.removeModule(target.id,module.id),api.status());
        Capture absent=run(engine,renderer,view,swap,presenter,readback,output,"DYNAMIC_ABSENT",api.recipe(),query,900,5,false,null,false,origin);
        require(api.undo()&&baseDocument.equals(api.exportDocument()),"DYNAMIC_ABSENT_UNDO_DOCUMENT");
        Path saved=Paths.get(output).resolve("dynamic_reopened.svfx");require(api.saveToFile(saved,api.documentRevision()),api.status());
        SolumVfxAuthoringApi reopened=new SolumVfxAuthoringApi();
        require(reopened.loadFromFile(saved,reopened.documentRevision())&&baseDocument.equals(reopened.exportDocument()),"DYNAMIC_REOPEN_DOCUMENT");
        Capture loaded=run(engine,renderer,view,swap,presenter,readback,output,"DYNAMIC_REOPENED",reopened.recipe(),query,900,5,false,null,false,origin);
        JSONObject result=new JSONObject().put("scope","FIXTURE_RGBA_DYNAMIC0_SAME_PRESENTER_NOT_AAA_OR_GPU_READBACK")
            .put("dithering_control","NONE_ALL_STATES_DIAGNOSTIC_ONLY")
            .put("source_repeat_pixels",pixelDifference(base.argb,repeat.argb))
            .put("same_presenter",true).put("zero_to_empty_pixels",pixelDifference(boundZero.argb,empty.argb))
            .put("disabled_to_zero_pixels",pixelDifference(disabled.argb,boundZero.argb))
            .put("zero_undo_pixels",pixelDifference(boundZero.argb,undoZero.argb))
            .put("base_undo_pixels",pixelDifference(base.argb,undoBase.argb))
            .put("absent_to_disabled_pixels",pixelDifference(absent.argb,disabled.argb))
            .put("reopen_to_base_pixels",pixelDifference(base.argb,loaded.argb));
        Files.write(Paths.get(output).resolve("dynamic_defaults_receipt.json"),result.toString(2).getBytes("UTF-8"));
        require(result.getInt("source_repeat_pixels")==0 && result.getInt("zero_to_empty_pixels")==0 && result.getInt("disabled_to_zero_pixels")>40
            && result.getInt("zero_undo_pixels")==0 && result.getInt("base_undo_pixels")==0
            && result.getInt("absent_to_disabled_pixels")==0 && result.getInt("reopen_to_base_pixels")==0,"DYNAMIC_DEFAULT_ZERO_NATIVE_PIXEL_CONTRACT");
        result.put("status","DYNAMIC_DEFAULT_ZERO_NATIVE_PROVEN");
        Files.write(Paths.get(output).resolve("dynamic_defaults_receipt.json"),result.toString(2).getBytes("UTF-8"));
        return result;
    }

    private static int pixelDifference(int[] left, int[] right) {
        int count = 0;
        for (int index = 0; index < Math.min(left.length, right.length); index++) {
            int a = left[index], b = right[index];
            int delta = Math.abs((a >> 16 & 255) - (b >> 16 & 255))
                + Math.abs((a >> 8 & 255) - (b >> 8 & 255))
                + Math.abs((a & 255) - (b & 255));
            if (delta > 24) count++;
        }
        return count;
    }

    private static double meanAbsoluteError(int[] left, int[] right) {
        long total = 0;
        int pixels = Math.min(left.length, right.length);
        for (int index = 0; index < pixels; index++) {
            int a = left[index], b = right[index];
            total += Math.abs((a >> 16 & 255) - (b >> 16 & 255));
            total += Math.abs((a >> 8 & 255) - (b >> 8 & 255));
            total += Math.abs((a & 255) - (b & 255));
        }
        return pixels == 0 ? Double.NaN : total / (pixels * 3.0);
    }

    private static double globalSsim(int[] left, int[] right) {
        int count = Math.min(left.length, right.length);
        if (count == 0) return Double.NaN;
        double meanA = 0, meanB = 0;
        for (int index = 0; index < count; index++) {
            meanA += luminance(left[index]);
            meanB += luminance(right[index]);
        }
        meanA /= count; meanB /= count;
        double varianceA = 0, varianceB = 0, covariance = 0;
        for (int index = 0; index < count; index++) {
            double a = luminance(left[index]) - meanA;
            double b = luminance(right[index]) - meanB;
            varianceA += a * a; varianceB += b * b; covariance += a * b;
        }
        double divisor = Math.max(1, count - 1);
        varianceA /= divisor; varianceB /= divisor; covariance /= divisor;
        double c1 = 6.5025;
        double c2 = 58.5225;
        return ((2 * meanA * meanB + c1) * (2 * covariance + c2))
            / ((meanA * meanA + meanB * meanB + c1)
                * (varianceA + varianceB + c2));
    }

    private static double luminance(int argb) {
        return 0.2126 * (argb >> 16 & 255)
            + 0.7152 * (argb >> 8 & 255) + 0.0722 * (argb & 255);
    }

    private static double percentile(double[] values, int count, double fraction) {
        if (count <= 0) return Double.NaN;
        int index = Math.max(0, Math.min(count - 1, (int)Math.ceil(count * fraction) - 1));
        return values[index];
    }

    private static double delta(double candidate, double source) {
        return Double.isFinite(candidate) && Double.isFinite(source)
            ? candidate - source : Double.NaN;
    }

    private static void require(boolean value, String reason) {
        if (!value) throw new IllegalStateException(reason);
    }
}
