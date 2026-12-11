// COPY of tools/matter_buoyancy/WaterLayoutStill.java with a 32 MiB GLB budget for full-body character reviews (non-indexed review GLBs). Otherwise unchanged.
package com.solum.engine.vfx;

import android.graphics.Bitmap;
import android.os.Handler;
import android.os.HandlerThread;
import com.google.android.filament.*;
import com.google.android.filament.gltfio.*;
import java.io.FileOutputStream;
import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import java.nio.file.Files;
import java.nio.file.Paths;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.TimeUnit;
import java.util.stream.Stream;

/** Single Android review frame of static layout geometry; no gameplay or simulation. */
public final class WaterLayoutStill {
    private static final int W = 1280, H = 720;

    private static Texture environment(Engine engine) {
        final int side = 32;
        ByteBuffer data = ByteBuffer.allocateDirect(6 * side * side * 12).order(ByteOrder.nativeOrder());
        int[] offsets = new int[6];
        for (int face = 0; face < 6; face++) {
            offsets[face] = data.position();
            for (int y = 0; y < side; y++) for (int x = 0; x < side; x++) {
                float v = 2 * (y + .5f) / side - 1;
                float u = 2 * (x + .5f) / side - 1;
                float streak = (float) Math.exp(-Math.pow((v+.19+.12*Math.sin(5*u+face))/.15, 2));
                float sky = face == 2 ? 1.3f : face == 3 ? .08f : .55f - .35f*v + .45f*streak;
                data.putFloat(sky*.64f).putFloat(sky*.84f).putFloat(sky);
            }
        }
        data.flip();
        Texture cube = new Texture.Builder().width(side).height(side).levels(6)
            .sampler(Texture.Sampler.SAMPLER_CUBEMAP).format(Texture.InternalFormat.R11F_G11F_B10F).build(engine);
        Texture.PrefilterOptions filter = new Texture.PrefilterOptions();
        filter.sampleCount = 24; filter.mirror = false;
        cube.generatePrefilterMipmap(engine,
            new Texture.PixelBufferDescriptor(data, Texture.Format.RGB, Texture.Type.FLOAT), offsets, filter);
        return cube;
    }

    public static void main(String[] args) throws Exception {
        if (args.length < 2 || args.length > 4 || Files.size(Paths.get(args[0])) > 32*1024*1024)
            throw new IllegalArgumentException("STATIC_LAYOUT_BUDGET");
        final String review = args.length >= 3 ? args[2] : "source";
        final String excludedCaster = args.length == 4 ? args[3] : "";
        if (review.equals("isolate-caster") != !excludedCaster.isEmpty())
            throw new IllegalArgumentException("STATIC_LAYOUT_CASTER_MODE");
        final boolean cast, occlusion;
        switch (review) {
            case "source": case "ao-depth": case "ao-full": case "ao-compact":
            case "compact-pcf-bias": case "compact-pcf-2048": case "compact-dpcf":
            case "compact-vsm": case "isolate-caster":
                cast = true; occlusion = true; break;
            case "shadows-off": cast = false; occlusion = true; break;
            case "ao-off": cast = true; occlusion = false; break;
            case "both-off": cast = false; occlusion = false; break;
            default: throw new IllegalArgumentException("STATIC_LAYOUT_REVIEW_MODE");
        }
        Filament.init();
        String expectedJni = System.getenv("SOLUM_ANVIL_EXPECTED_JNI_SUFFIX");
        if (expectedJni != null) {
            try (Stream<String> maps = Files.lines(Paths.get("/proc/self/maps"))) {
                if (maps.noneMatch(line -> line.endsWith(expectedJni)))
                    throw new IllegalStateException("STATIC_LAYOUT_JNI_CANDIDATE_NOT_MAPPED");
            }
            System.out.println("LAYOUT_JNI_CANDIDATE_MAPPED");
        }
        Engine engine = Engine.create(Engine.Backend.VULKAN);
        if (engine.getBackend() != Engine.Backend.VULKAN) throw new IllegalStateException("NOT_VULKAN");
        Gltfio.init();
        EntityManager em = EntityManager.get();
        Scene scene = engine.createScene();
        UbershaderProvider materials = new UbershaderProvider(engine);
        AssetLoader loader = new AssetLoader(engine, materials, em);
        ResourceLoader resources = new ResourceLoader(engine, true);
        byte[] bytes = Files.readAllBytes(Paths.get(args[0]));
        ByteBuffer data = ByteBuffer.allocateDirect(bytes.length);
        data.put(bytes).flip();
        FilamentAsset asset = loader.createAsset(data);
        if (asset == null) throw new IllegalStateException("STATIC_LAYOUT_LOAD");
        resources.loadResources(asset);
        asset.releaseSourceData();
        scene.addEntities(asset.getEntities());
        RenderableManager renderables = engine.getRenderableManager();
        int count = 0, casterExclusions = 0;
        for (int id : asset.getEntities()) {
            int instance = renderables.getInstance(id);
            if (instance == 0) continue;
            count++;
            boolean excluded = !excludedCaster.isEmpty() && excludedCaster.equals(asset.getName(id));
            if (excluded) casterExclusions++;
            renderables.setCastShadows(instance, !excluded);
            renderables.setReceiveShadows(instance, true);
        }
        if (count == 0) throw new IllegalStateException("STATIC_LAYOUT_EMPTY");
        if (!excludedCaster.isEmpty() && casterExclusions != 1)
            throw new IllegalStateException("STATIC_LAYOUT_CASTER_ID_MISMATCH");

        Texture cube = environment(engine);
        float[] sh = new float[27];
        sh[0] = .83f; sh[1] = .93f; sh[2] = 1;
        IndirectLight light = new IndirectLight.Builder().reflections(cube).irradiance(3, sh).intensity(24000).build(engine);
        scene.setIndirectLight(light);
        int sun = em.create();
        LightManager.ShadowOptions shadow = new LightManager.ShadowOptions();
        shadow.mapSize = 1024;
        shadow.shadowFar = 194;
        if (review.equals("compact-pcf-bias")) {
            shadow.normalBias = 2.5f;
            shadow.constantBias = .12f;
        }
        if (review.equals("compact-pcf-2048")) shadow.mapSize = 2048;
        new LightManager.Builder(LightManager.Type.DIRECTIONAL).shadowOptions(shadow)
            .direction(.63f, -.72f, -.33f).color(1,.86f,.68f).intensity(94000)
            .castShadows(true).build(engine, sun);
        scene.addEntity(sun);

        int cameraId = em.create();
        Camera camera = engine.createCamera(cameraId);
        camera.setProjection(40, (double)W/H, .5, 340, Camera.Fov.VERTICAL);
        camera.lookAt(52, 43, 84, -1, 1, 2, 0, 1, 0);
        camera.setExposure(13, 1/100f, 120);
        View view = engine.createView();
        view.setScene(scene); view.setCamera(camera); view.setViewport(new Viewport(0, 0, W, H));
        view.setAntiAliasing(View.AntiAliasing.FXAA);
        view.setShadowingEnabled(cast);
        // Compare the same public shadow mode the SOLUM render settings can select.
        View.ShadowType shadowFilter = View.ShadowType.PCF;
        if (review.equals("compact-dpcf")) shadowFilter = View.ShadowType.DPCF;
        if (review.equals("compact-vsm")) {
            shadowFilter = View.ShadowType.VSM;
            View.VsmShadowOptions vsm = new View.VsmShadowOptions();
            vsm.msaaSamples = 4;
            view.setVsmShadowOptions(vsm);
        }
        view.setShadowType(shadowFilter);
        ColorGrading grading = new ColorGrading.Builder().toneMapper(new ToneMapper.ACES()).build(engine);
        view.setColorGrading(grading);
        View.AmbientOcclusionOptions ao = view.getAmbientOcclusionOptions();
        ao.enabled = occlusion; ao.resolution = .5f; ao.radius = 2.5f; ao.intensity = .85f;
        if (review.equals("ao-depth")) ao.upsampling = View.QualityLevel.HIGH;
        if (review.equals("ao-full")) ao.resolution = 1.0f;
        if (review.equals("ao-compact") || review.startsWith("compact-") || casterExclusions > 0) ao.radius = .55f;
        view.setAmbientOcclusionOptions(ao);
        Renderer renderer = engine.createRenderer();
        Renderer.ClearOptions clear = new Renderer.ClearOptions();
        clear.clear = true; clear.clearColor = new float[]{.29f,.40f,.46f,1};
        renderer.setClearOptions(clear);
        SwapChain swap = engine.createSwapChain(W, H, SwapChainFlags.CONFIG_READABLE);
        HandlerThread thread = new HandlerThread("LayoutReadback");
        thread.start();
        try {
            Handler handler = new Handler(thread.getLooper());
            ByteBuffer rgba = ByteBuffer.allocateDirect(W*H*4);
            CountDownLatch done = new CountDownLatch(1);
            long deadline = System.nanoTime() + 3_000_000_000L;
            while (!renderer.beginFrame(swap, System.nanoTime())) {
                if (System.nanoTime() >= deadline) throw new IllegalStateException("FRAME_REFUSED");
                Thread.sleep(4);
            }
            System.out.println("LAYOUT_GPU_FRAME_BEGIN");
            renderer.render(view);
            renderer.readPixels(0, 0, W, H, new Texture.PixelBufferDescriptor(rgba, Texture.Format.RGBA,
                Texture.Type.UBYTE, 1, 0, 0, 0, handler, done::countDown));
            renderer.endFrame();
            engine.flushAndWait();
            if (!done.await(8, TimeUnit.SECONDS)) throw new IllegalStateException("READBACK_TIMEOUT");
            int[] argb = new int[W*H];
            rgba.rewind();
            for (int i = 0; i < argb.length; i++) {
                int r = rgba.get()&255, g = rgba.get()&255, b = rgba.get()&255;
                rgba.get();
                argb[i] = 0xff000000 | r<<16 | g<<8 | b;
            }
            Bitmap image = Bitmap.createBitmap(argb, W, H, Bitmap.Config.ARGB_8888);
            try (FileOutputStream out = new FileOutputStream(args[1])) {
                if (!image.compress(Bitmap.CompressFormat.PNG, 100, out)) throw new IllegalStateException("PNG_ENCODE");
            } finally {
                image.recycle();
            }
            System.out.println("LAYOUT_READBACK_PASS backend=" + engine.getBackend() + " renderables=" + count
                + " extent=" + W + "x" + H + " simulation=NOT_EXECUTED"
                + " review=" + review + " shadowing=" + cast + " ao=" + occlusion
                + " radius=" + ao.radius + " resolution=" + ao.resolution + " upsampling=" + ao.upsampling
                + " map=" + shadow.mapSize + " normalBias=" + shadow.normalBias + " constantBias=" + shadow.constantBias
                + " shadowFilter=" + shadowFilter + " casterExclusions=" + casterExclusions);
        } finally {
            thread.quitSafely();
            thread.join(2000);
            engine.destroyView(view);
            engine.destroyRenderer(renderer);
            engine.destroySwapChain(swap);
            scene.removeEntities(asset.getEntities());
            loader.destroyAsset(asset); loader.destroy(); resources.destroy();
            materials.destroyMaterials(); materials.destroy();
            scene.setIndirectLight(null);
            engine.destroyIndirectLight(light); engine.destroyTexture(cube); engine.destroyColorGrading(grading);
            engine.destroyEntity(sun); em.destroy(sun);
            engine.destroyCameraComponent(cameraId); em.destroy(cameraId);
            engine.destroyScene(scene);
            engine.destroy();
        }
    }
}
