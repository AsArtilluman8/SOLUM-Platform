package com.solum.engine.vfx;

import android.content.res.AssetManager;
import android.graphics.Bitmap;
import android.os.Handler;
import android.os.HandlerThread;
import com.google.android.filament.*;
import java.io.FileOutputStream;
import java.nio.ByteBuffer;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.TimeUnit;

/** Bounded physical check of the production Hero presenter. No performance claims. */
public final class SolumHeroVisibilityProof {
    public static void main(String[] args) throws Exception {
        AssetManager assets = AssetManager.class.getDeclaredConstructor().newInstance();
        AssetManager.class.getMethod("addAssetPath", String.class).invoke(assets, args[0]);
        Filament.init();
        Engine engine = Engine.create(Engine.Backend.VULKAN);
        Scene scene = engine.createScene();
        Object adapter = null, environmentState = null;
        boolean adapterProof = args.length > 2 && "adapter".equals(args[2]);
        if (adapterProof) {
            Class.forName("com.google.android.filament.utils.Utils").getMethod("init").invoke(null);
            Class.forName("com.google.android.filament.gltfio.Gltfio").getMethod("init").invoke(null);
            Class<?> viewerType = Class.forName("com.solum.engine.render.SolumFilamentFrameViewer");
            Object viewer = viewerType.getConstructor(Engine.class, int.class, int.class).newInstance(engine, 256, 256);
            scene = (Scene)viewerType.getMethod("getScene").invoke(viewer);
            Object pkg = Class.forName("com.solum.engine.environment.p63.SolumEnvironmentPackageLoader")
                .getMethod("load", AssetManager.class).invoke(null, assets);
            Class<?> controllerType = Class.forName("com.solum.engine.environment.p63.SolumEnvironmentController");
            Object controller = controllerType.getConstructors()[0].newInstance(pkg);
            environmentState = controllerType.getMethod("getState").invoke(controller);
            Class<?> adapterType = Class.forName("com.solum.engine.environment.p63.SolumFilamentEnvironmentAdapter");
            adapter = adapterType.getConstructors()[0].newInstance(assets, viewer, controller, null, null);
            adapterType.getMethod("setRuntimeActive", boolean.class, String.class).invoke(adapter, false, "GAMEPLAY_LAB_PROOF");
            Camera ownerCamera = (Camera)viewerType.getMethod("getCamera").invoke(viewer);
            ownerCamera.lookAt(0, 1, 6, 0, 1, 0, 0, 1, 0);
        }
        Renderer renderer = engine.createRenderer();
        Renderer.ClearOptions clear = new Renderer.ClearOptions();
        clear.clear = true;
        clear.clearColor = new float[] {0, 0, 0, 1};
        renderer.setClearOptions(clear);
        int cameraEntity = EntityManager.get().create();
        Camera camera = engine.createCamera(cameraEntity);
        camera.setProjection(45, 1, 0.1, 100, Camera.Fov.VERTICAL);
        camera.lookAt(0, 1, 6, 0, 1, 0, 0, 1, 0);
        camera.setExposure(16, 1.0f / 125, 100);
        View view = engine.createView();
        view.setScene(scene);
        view.setCamera(camera);
        view.setViewport(new Viewport(0, 0, 256, 256));
        SwapChain swap = engine.createSwapChain(256, 256, SwapChainFlags.CONFIG_READABLE);
        SolumFilamentHeroVfxPresenter presenter = new SolumFilamentHeroVfxPresenter(assets, engine, scene);
        SolumVfxCompiledRecipe recipe = new SolumVfxRecipeCompiler().compile(SolumVfxRecipe.heroProjectile()).compiled;
        if (!adapterProof) System.out.println("HERO_SUPPORTS=" + presenter.supports(recipe));
        if (adapterProof) setHero(adapter, recipe, true);
        SolumVfxHeroRequest request = new SolumVfxHeroRequest(recipe, true, 1, "PROOF_WORLD", 0, 1, 0, 0, 0, -1, null);
        HandlerThread thread = new HandlerThread("HeroReadback");
        thread.start();
        for (int arm = adapterProof ? -1 : 0; arm < 2; arm++) {
            ByteBuffer pixels = ByteBuffer.allocateDirect(256 * 256 * 4);
            CountDownLatch done = new CountDownLatch(1);
            for (int frame = 0; frame < 5; frame++) {
                if (adapterProof) {
                    if (arm == 1) setHero(adapter, recipe, false);
                    // -1 reproduces the shipped bug: request accepted, no scheduled VFX tick.
                    if (arm >= 0) adapter.getClass().getMethod("updateVfxAfterPresentedFrame", environmentState.getClass(), float.class)
                        .invoke(adapter, environmentState, 0.016f);
                } else if (arm == 0) {
                    presenter.dispatch(new SolumVfxFrameContext(frame, 0.016f, true, null, 0, 1, 6, 0, 0, -1), request);
                } else presenter.deactivate("SOURCE_RESTORE");
                if (!renderer.beginFrame(swap, System.nanoTime())) throw new IllegalStateException("FRAME_REJECTED");
                renderer.render(view);
                if (frame == 4) renderer.readPixels(0, 0, 256, 256,
                    new Texture.PixelBufferDescriptor(pixels, Texture.Format.RGBA, Texture.Type.UBYTE,
                        1, 0, 0, 0, new Handler(thread.getLooper()), done::countDown));
                renderer.endFrame();
                engine.flushAndWait();
            }
            if (!done.await(10, TimeUnit.SECONDS)) throw new IllegalStateException("READBACK_TIMEOUT");
            pixels.rewind();
            int[] argb = new int[256 * 256];
            int nonBlack = 0, max = 0;
            for (int i = 0; i < argb.length; i++) {
                int r = pixels.get() & 255, g = pixels.get() & 255, b = pixels.get() & 255, a = pixels.get() & 255;
                int value = Math.max(r, Math.max(g, b));
                if (value > 8) nonBlack++;
                max = Math.max(max, value);
                argb[i] = a << 24 | r << 16 | g << 8 | b;
            }
            String label = arm < 0 ? "UNSCHEDULED" : arm == 0 ? "HERO" : "RESTORE";
            Bitmap bitmap = Bitmap.createBitmap(argb, 256, 256, Bitmap.Config.ARGB_8888);
            try (FileOutputStream out = new FileOutputStream(args[1] + "/" + label + ".png")) {
                bitmap.compress(Bitmap.CompressFormat.PNG, 100, out);
            }
            bitmap.recycle();
            Object status = adapterProof ? adapter.getClass().getMethod("getHeroVfxStatus").invoke(adapter) : presenter.status();
            System.out.println(label + "_NONBLACK=" + nonBlack + " MAX=" + max + " STATUS=" + status);
            if (adapterProof) {
                long ticks = ((Number)adapter.getClass().getMethod("getVfxPresentedFrameUpdates").invoke(adapter)).longValue();
                if (ticks != (arm < 0 ? 0 : 5)) throw new IllegalStateException("VFX_TICK_COUNT_" + ticks);
            }
            if (arm == 0 && nonBlack < 20) throw new IllegalStateException("HERO_NO_PHYSICAL_PIXELS");
            if (arm != 0 && nonBlack != 0) throw new IllegalStateException("HERO_STALE_OR_UNREQUESTED_DRAW_" + label);
        }
        if (adapterProof) adapter.getClass().getMethod("release").invoke(adapter);
        presenter.release();
        thread.quitSafely();
        engine.destroy();
        System.out.println("HERO_VISIBILITY_PROOF=PASS");
        System.exit(0);
    }

    private static void setHero(Object adapter, SolumVfxCompiledRecipe recipe, boolean active) throws Exception {
        adapter.getClass().getMethod("setHeroVfxState", SolumVfxCompiledRecipe.class, boolean.class,
            long.class, String.class, float.class, float.class, float.class, float.class, float.class, float.class)
            .invoke(adapter, recipe, active, 1L, "PROOF_WORLD", 0f, 1f, 0f, 0f, 0f, -1f);
    }
}
