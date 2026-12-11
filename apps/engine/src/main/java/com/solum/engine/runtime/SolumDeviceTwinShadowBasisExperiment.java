package com.solum.engine.runtime;

import com.google.android.filament.RenderableManager;
import com.google.android.filament.Scene;

import org.json.JSONObject;

/** R27 destructive oracle that splits shadow-map caster work from Main Color receiver work. */
public final class SolumDeviceTwinShadowBasisExperiment
        implements SolumDeviceTwinExperiment {
    private enum Mode { NO_CASTERS, NO_RECEIVERS }

    private Mode mode;
    private RenderableManager manager;
    private int[] entities = new int[0];
    private boolean[] originalCast = new boolean[0];
    private boolean[] originalReceive = new boolean[0];
    private int renderableCount;
    private int changedCount;
    private boolean requested;
    private boolean actual;
    private boolean effective;
    private String fallbackReason = "SOURCE_IDLE";
    private long prepareNanos;

    @Override public void prepare(SolumDeviceTwinExperimentContext context) throws Exception {
        requested = true;
        long started = System.nanoTime();
        try {
            mode = Mode.valueOf(context.getConfig().optString("mode", ""));
            manager = context.getViewer().getEngine().getRenderableManager();
            Scene scene = context.getViewer().getScene();
            int[] sceneEntities = scene.getEntities();
            entities = new int[sceneEntities.length];
            originalCast = new boolean[sceneEntities.length];
            originalReceive = new boolean[sceneEntities.length];
            for (int entity : sceneEntities) {
                if (!manager.hasComponent(entity)) continue;
                int instance = manager.getInstance(entity);
                if (instance == 0) continue;
                boolean cast = manager.isShadowCaster(instance);
                boolean receive = manager.isShadowReceiver(instance);
                entities[renderableCount] = entity;
                originalCast[renderableCount] = cast;
                originalReceive[renderableCount] = receive;
                if (mode == Mode.NO_CASTERS && cast) {
                    manager.setCastShadows(instance, false);
                    changedCount++;
                } else if (mode == Mode.NO_RECEIVERS && receive) {
                    manager.setReceiveShadows(instance, false);
                    changedCount++;
                }
                renderableCount++;
            }
            actual = renderableCount > 0 && changedCount > 0 && verifyApplied();
            effective = actual;
            fallbackReason = effective ? "NONE" : "R27_SHADOW_BASIS_READBACK_MISMATCH";
            if (!effective) restoreExact();
        } catch (Throwable error) {
            actual = false;
            effective = false;
            fallbackReason = "R27_SHADOW_BASIS_PREPARE_"
                + error.getClass().getSimpleName();
            restoreExact();
        } finally {
            prepareNanos = Math.max(0L, System.nanoTime() - started);
        }
    }

    @Override public boolean isEffective() { return effective; }

    @Override public JSONObject readback() throws Exception {
        JSONObject out = new JSONObject();
        out.put("schema", "solum.device_twin.r27_shadow_cost_basis/v1");
        out.put("diagnosticOnly", true);
        out.put("productionCandidate", false);
        out.put("mode", mode == null ? "UNKNOWN" : mode.name());
        out.put("requested", requested);
        out.put("actual", actual);
        out.put("effective", effective);
        out.put("healthy", effective);
        out.put("fallback", !effective);
        out.put("fallbackReason", fallbackReason);
        out.put("duplicateExecution", effective ? 0 : -1);
        out.put("renderableCount", renderableCount);
        out.put("changedCount", changedCount);
        out.put("sceneMembershipUnchanged", true);
        out.put("geometryUnchanged", true);
        out.put("materialsUnchanged", true);
        out.put("lightingUnchanged", true);
        out.put("prepareNanos", prepareNanos);
        out.put("selectionExact", effective && verifyApplied());
        out.put("isolatedOwner", mode == Mode.NO_CASTERS
            ? "SHADOW_MAP_CASTER_SUBMISSION_AND_RASTER"
            : "MAIN_COLOR_SHADOW_RECEIVER_VARIANT_AND_SAMPLING");
        return out;
    }

    @Override public void release(SolumDeviceTwinExperimentContext context) {
        restoreExact();
    }

    private boolean verifyApplied() {
        if (manager == null || mode == null) return false;
        for (int index = 0; index < renderableCount; index++) {
            int instance = manager.getInstance(entities[index]);
            if (instance == 0) return false;
            boolean cast = manager.isShadowCaster(instance);
            boolean receive = manager.isShadowReceiver(instance);
            if (mode == Mode.NO_CASTERS) {
                if (cast || receive != originalReceive[index]) return false;
            } else {
                if (receive || cast != originalCast[index]) return false;
            }
        }
        return true;
    }

    private void restoreExact() {
        if (manager == null) return;
        for (int index = 0; index < renderableCount; index++) {
            try {
                int instance = manager.getInstance(entities[index]);
                if (instance == 0) continue;
                manager.setCastShadows(instance, originalCast[index]);
                manager.setReceiveShadows(instance, originalReceive[index]);
            } catch (Throwable ignored) { }
        }
    }
}
