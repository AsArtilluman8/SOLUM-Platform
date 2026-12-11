package com.solum.engine.runtime;

import com.google.android.filament.Camera;
import com.google.android.filament.LightManager;
import com.solum.engine.render.SolumFilamentFrameViewer;
import com.solum.engine.coliseum.SolumColiseumController;
import com.solum.engine.coliseum.SolumColiseumFilamentPresenter;

import org.json.JSONObject;

import java.nio.ByteBuffer;

/**
 * Bounded visual review of the real Coliseum GLB on the production Filament/Vulkan path.
 * This is deliberately a QA camera, not a second map renderer or gameplay implementation.
 */
public final class SolumDeviceTwinColiseumVisualQaExperiment
        implements SolumDeviceTwinExperiment {
    private static final String STAGE_ASSET = "env/p63/p63_gameplay_lab_stage.glb";
    private static final String[] SUPPRESSED_SOURCE = {
        "SOLUM_Meadow_Landscape", "SOLUM_CharacterWater_Surface"
    };

    private SolumDeviceTwinExperimentContext context;
    private boolean prepared;
    private boolean resident;
    private int sourceSuppressed;
    private int captureCount;
    private boolean gizmoReview;
    private String gizmoLabel;
    private SolumColiseumController gizmoController;
    private SolumColiseumFilamentPresenter gizmoPresenter;
    private SolumColiseumController.Transform gizmoWorld;
    private float gizmoLength;

    @Override public void prepare(SolumDeviceTwinExperimentContext next) throws Exception {
        context = next;
        SolumFilamentFrameViewer viewer = context.getViewer();
        ByteBuffer stage = SolumSceneRuntimeCore.readAsset(context.getAssets(), STAGE_ASSET);
        viewer.loadGameplayLabOverlayGlb(stage);
        // The app releases vegetation when entering Coliseum.  The headless runner's legacy
        // summary still requires its owner to exist, so hide both real vegetation domains while
        // retaining only the empty owner object for its bounded counters.
        if (context.getVegetation() != null) {
            context.getVegetation().setDiagnosticVisibility(false, false);
        }
        sourceSuppressed = viewer.setSourceRenderablesVisibleByName(SUPPRESSED_SOURCE, false);
        context.getCore().getEnvironmentAdapter().setRuntimeActive(
            false, "coliseum_visual_qa_matches_app");
        LightManager lights = viewer.getEngine().getLightManager();
        lights.destroy(viewer.getLight());
        new LightManager.Builder(LightManager.Type.SUN)
            .castShadows(true)
            .shadowOptions(SolumSceneRuntimeCore.createGameplayLabShadowOptions())
            .color(.98f,.92f,.82f).intensity(25.0f).direction(0,-1,0)
            .build(viewer.getEngine(),viewer.getLight());
        viewer.getCamera().setExposure(.90f);
        gizmoReview = context.getConfig().optBoolean("gizmoReview", false);
        gizmoLabel = context.getConfig().optString("gizmoLabel", "GIZMO_REVIEW");
        if (gizmoReview) {
            gizmoController = SolumColiseumController.load(context.getAssets());
            gizmoPresenter = new SolumColiseumFilamentPresenter(context.getAssets(),
                viewer.getEngine(), viewer.getScene(), viewer.getGameplayLabOverlayAsset(),
                gizmoController);
            gizmoController.attach(gizmoPresenter, null);
            if (gizmoPresenter.bindAll() != gizmoController.fixtures().size()) {
                throw new IllegalStateException("GIZMO_QA_BIND_MISMATCH");
            }
            // Representative editable fixture selected through the actual canonical controller.
            if (!gizmoController.selectFixture("PHYSICS_DROP_STAND")) {
                throw new IllegalStateException("GIZMO_QA_SELECTION_REJECTED");
            }
            SolumColiseumController.Fixture selected = gizmoController.selectedFixture();
            gizmoWorld = gizmoController.worldTransform(selected);
            gizmoLength = Math.max(1.2f, Math.min(5.0f, Math.max(
                selected.module.halfX * gizmoWorld.scaleX, Math.max(
                selected.module.halfY * gizmoWorld.scaleY,
                selected.module.halfZ * gizmoWorld.scaleZ)) * 1.75f));
        }
        prepared = viewer.getGameplayLabOverlayEntityCount() > 0
            && sourceSuppressed == SUPPRESSED_SOURCE.length;
    }

    @Override public void beforeFrame(SolumDeviceTwinExperimentContext ignored, Phase phase,
            int frameIndex) {
        if (!prepared || phase != Phase.WARMUP) return;
        Camera camera = context.getViewer().getCamera();
        camera.setProjection(58.0, 1080.0 / 2352.0, .05, 1000.0, Camera.Fov.VERTICAL);
        if (gizmoReview) {
            camera.lookAt(gizmoWorld.x + gizmoLength*2.3, gizmoWorld.y + gizmoLength*1.8,
                gizmoWorld.z + gizmoLength*3.3, gizmoWorld.x, gizmoWorld.y+.4,
                gizmoWorld.z, 0, 1, 0);
            switch (frameIndex) {
                case 18:
                    gizmoController.setGizmoMode(SolumColiseumController.GizmoMode.MOVE);
                    capture(gizmoLabel + "_MOVE");
                    break;
                case 27:
                    gizmoController.setGizmoMode(SolumColiseumController.GizmoMode.ROTATE);
                    capture(gizmoLabel + "_ROTATE");
                    break;
                case 36:
                    gizmoController.setGizmoMode(SolumColiseumController.GizmoMode.SCALE);
                    capture(gizmoLabel + "_SCALE");
                    break;
                case 45:
                    gizmoController.clearSelection();
                    capture(gizmoLabel + "_CLEARED");
                    break;
                default: break;
            }
            return;
        }
        if (frameIndex >= 36) {
            // Interior QA overview only: horizontal framing makes the real podium pool visible
            // in a portrait export. This never changes the application's camera or input.
            camera.setProjection(70.0,1080.0/2352.0,.05,1000.0,Camera.Fov.HORIZONTAL);
        }
        switch (frameIndex) {
            case 18:
                camera.lookAt(150, 175, 165, 0, 0, 0, 0, 1, 0);
                capture("COLISEUM_OVERVIEW");
                break;
            case 27:
                camera.lookAt(0, 3.2, 34, 0, 2.6, -5, 0, 1, 0);
                capture("COLISEUM_HUB_USER");
                break;
            case 30:
                context.getViewer().getEngine().getLightManager().setShadowCaster(
                    context.getViewer().getEngine().getLightManager().getInstance(
                        context.getViewer().getLight()), false);
                capture("COLISEUM_HUB_NO_SHADOW_DIAG");
                break;
            case 33:
                context.getViewer().getEngine().getLightManager().setShadowCaster(
                    context.getViewer().getEngine().getLightManager().getInstance(
                        context.getViewer().getLight()), true);
                break;
            case 36:
                camera.lookAt(-26, 5.5, -8.5, -35, 2.0, -17, 0, 1, 0);
                capture("COLISEUM_PHYSICS");
                break;
            case 45:
                camera.lookAt(-8.5, 5, -33, -18, 2.0, -33, 0, 1, 0);
                capture("COLISEUM_VFX");
                break;
            case 54:
                camera.lookAt(0, 5.5, 46.5, 0, 2.5, 57, 0, 1, 0);
                capture("COLISEUM_PARKOUR");
                break;
            case 63:
                camera.lookAt(8.5, 5.0, -33, 18, 1.8, -33, 0, 1, 0);
                capture("COLISEUM_WATER_DRY");
                break;
            case 72:
                camera.lookAt(33, 4.0, 8.5, 33, 2.3, 16, 0, 1, 0);
                capture("COLISEUM_FUTURE_ROOM");
                break;
            default:
                break;
        }
    }

    @Override public void afterFrame(SolumDeviceTwinExperimentContext ignored, Phase phase,
            int frameIndex, SolumSceneRuntimeCore.FrameResult result) {
        resident = "RESIDENT_VISIBLE".equals(
            context.getViewer().getGameplayLabOverlayStatus());
    }

    private void capture(String label) {
        context.requestFrameCapture(label);
        captureCount++;
    }

    @Override public boolean isEffective() { return prepared; }

    @Override public JSONObject readback() throws Exception {
        boolean effective = prepared && resident && captureCount == (gizmoReview ? 4 : 8);
        return new JSONObject()
            .put("schema", "solum.coliseum.visual_qa/v1")
            .put("owner", "SolumDeviceTwinColiseumVisualQaExperiment")
            .put("requested", true)
            .put("actual", resident)
            .put("effective", effective)
            .put("healthy", effective)
            .put("fallback", !prepared)
            .put("fallbackReason", prepared ? "NONE" : "OVERLAY_OR_SUPPRESSION_FAILED")
            .put("actionTaken", "REAL_VULKAN_FRAMEBUFFER_VISUAL_REVIEW")
            .put("overlayStatus", context == null ? "NOT_PREPARED"
                : context.getViewer().getGameplayLabOverlayStatus())
            .put("overlayEntities", context == null ? 0
                : context.getViewer().getGameplayLabOverlayEntityCount())
            .put("sourceSuppressed", sourceSuppressed)
            .put("captures", captureCount)
            .put("gizmoReview", gizmoReview)
            .put("gizmoLabel", gizmoLabel)
            .put("gizmoOwner", gizmoPresenter == null ? "NOT_REQUESTED" : gizmoPresenter.status())
            .put("shadowProfile", "COLISEUM_V2_2048_C3_BIAS_0.12_NORMAL_2.5_FARHINT_160")
            .put("qaSunIntensity",25.0)
            .put("appLightingParity", "SHADOW_OPTIONS_SHARED_APP_USER_LIGHT_VALUES_NOT_REPLAYED")
            .put("duplicateExecution", 0);
    }

    @Override public void release(SolumDeviceTwinExperimentContext ignored) {
        if (gizmoPresenter != null) gizmoPresenter.close();
        gizmoPresenter = null;
        if (context != null) context.getViewer().destroyGameplayLabOverlay();
        prepared = false;
    }
}
