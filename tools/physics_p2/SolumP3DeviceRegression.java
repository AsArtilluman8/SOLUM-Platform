package com.solum.engine.physics;

import android.content.res.AssetManager;
import com.google.android.filament.*;

/** Calls the production P3 group on ART + APK native libraries; no Activity/UI simulation. */
public final class SolumP3DeviceRegression {
    public static void main(String[] args) throws Exception {
        AssetManager assets = AssetManager.class.getDeclaredConstructor().newInstance();
        AssetManager.class.getMethod("addAssetPath", String.class).invoke(assets, args[0]);
        Filament.init();
        Engine engine = Engine.create("OPENGL".equals(System.getenv("SOLUM_P3_BACKEND"))
            ? Engine.Backend.OPENGL : Engine.Backend.VULKAN);
        Scene scene = engine.createScene();
        Renderer renderer = engine.createRenderer();
        View view = engine.createView();
        int entity = EntityManager.get().create();
        Camera camera = engine.createCamera(entity);
        camera.setProjection(45, 1, .1, 100, Camera.Fov.VERTICAL);
        camera.lookAt(0, 5, 15, 0, 2, 6, 0, 1, 0);
        view.setScene(scene); view.setCamera(camera);
        view.setViewport(new Viewport(0, 0, 128, 128));
        SwapChain swap = engine.createSwapChain(128, 128, SwapChainFlags.CONFIG_READABLE);
        SolumP3PhysicsLabFixtureGroup group = new SolumP3PhysicsLabFixtureGroup(assets, engine, scene);
        long now = 1_000_000_000L;
        try {
            for (int cycle = 0; cycle < 3; cycle++) {
                System.out.println("P3_STAGE=SPAWN cycle=" + cycle);
                SolumP3PhysicsLabFixtureGroup.Readback spawned = group.spawn(now);
                require(spawned.spawned, "SPAWN " + spawned.reason);
                require(spawned.renderLayerCommitted && spawned.visibleFixtureCount == 2,
                    "SPAWN_RENDER_LAYER_NOT_VISIBLE count=" + spawned.visibleFixtureCount
                        + " committed=" + spawned.renderLayerCommitted);
                if (cycle == 1) group.cycleProfile(now);
                group.toggleDebug();
                System.out.println("P3_STAGE=RUN");
                require(group.toggleRun(now).running, "RUN");
                int accepted = 0;
                for (int attempt = 0; accepted < 240 && attempt < 2000; attempt++) {
                    if (!renderer.beginFrame(swap, System.nanoTime())) {
                        Thread.sleep(2); continue;
                    }
                    now += 16_666_667L;
                    group.advanceInsideAcceptedFrame(now);
                    renderer.render(view); renderer.endFrame();
                    accepted++;
                    if (accepted % 60 == 0) System.out.println("P3_FRAME=" + accepted
                        + " ticks=" + group.readback().fixedTicks + " y=" + group.readback().dynamicY);
                }
                SolumP3PhysicsLabFixtureGroup.Readback state = group.readback();
                require(accepted == 240 && state.fixedTicks >= 239 && state.transformWrites > 0
                    && state.contacts > 0 && Float.isFinite(state.dynamicY), "STEP_CONTACT " + state.reason);
                require(!group.toggleRun(now).running, "PAUSE");
                long ticks = group.readback().fixedTicks;
                group.advanceInsideAcceptedFrame(now + 1_000_000_000L);
                require(group.readback().fixedTicks == ticks, "PAUSE_ADVANCED");
                require(group.reset(now).spawned, "RESET");
                group.close();
                System.out.println("P3_CYCLE=PASS cycle=" + cycle);
            }
            System.out.println("P3_DEVICE_REGRESSION=PASS backend=" + engine.getBackend()
                + " cycles=3 acceptedFrames=720 activityTouch=NOT_TESTED");
        } finally {
            group.close(); engine.flushAndWait();
            engine.destroySwapChain(swap); engine.destroyView(view);
            engine.destroyRenderer(renderer); engine.destroyScene(scene);
            engine.destroyCameraComponent(entity); EntityManager.get().destroy(entity);
            engine.destroy();
        }
        System.exit(0);
    }
    private static void require(boolean value, String reason) {
        if (!value) throw new IllegalStateException(reason);
    }
}
