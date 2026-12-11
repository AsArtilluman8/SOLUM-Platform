package com.solum.engine.runtime;

import com.solum.engine.render.SolumFilamentFrameViewer;
import com.solum.engine.render.SolumFilamentGpuProfilerBridge;

import org.json.JSONArray;
import org.json.JSONObject;

import java.util.LinkedHashMap;
import java.util.Map;

/**
 * Destructive diagnostic oracle that attributes Quinn and equipment render cost.
 *
 * <p>This is deliberately asset-name scoped and therefore cannot become production admission
 * policy.  It keeps all resources resident and changes only Scene membership.  A balanced-enough
 * same-process tournament gives each component its own GPU window between two SOURCE anchors;
 * quality is intentionally not judged from hidden-owner frames.</p>
 */
public final class SolumDeviceTwinCharacterCostExperiment
        implements SolumDeviceTwinExperiment {
    private static final String QUINN = "SOLUM_QUINN_SKINNED";
    private static final String SWORD = "SOLUM_SWORD_ROOT";
    private static final String AXE_HANDLE = "SOLUM_AXE_HANDLE";
    private static final String AXE_BLADE = "SOLUM_AXE_BLADE";
    private static final String RIFLE = "SOLUM_RIFLE_SKINNED";

    private static final String[] ALL = {
        QUINN, SWORD, AXE_HANDLE, AXE_BLADE, RIFLE
    };
    private static final String[] NO_NAMES = new String[0];

    private static final String[] SEGMENTS = {
        "SOURCE_A0",
        "KEEP_SWORD",
        "SOURCE_A1",
        "KEEP_AXE",
        "SOURCE_A2",
        "KEEP_RIFLE",
        "SOURCE_A3",
        "HIDE_QUINN",
        "SOURCE_A4"
    };
    private static final int SEGMENT_FRAMES = 24;
    private static final int CAPTURE_OFFSET = 4;
    private static final int PROFILE_START_OFFSET = 8;
    private static final int PROFILE_SAMPLE_FRAMES = 16;
    private static final int TOURNAMENT_END_FRAME = SEGMENTS.length * SEGMENT_FRAMES;

    private final JSONObject sameProcessProof = new JSONObject();
    private final Map<String, Integer> changedCounts = new LinkedHashMap<>();
    private final Map<String, Integer> entityIds = new LinkedHashMap<>();
    private SolumFilamentFrameViewer viewer;
    private String finalMode = "KEEP_SWORD";
    private String activeProfilerSegment = "NONE";
    private String currentMode = "UNPREPARED";
    private String status = "NOT_PREPARED";
    private String fallbackReason = "SOURCE_IDLE";
    private boolean requested;
    private boolean actual;
    private boolean effective;
    private boolean restorePreflightPassed;
    private boolean tournamentComplete;
    private int finalChangedCount;
    private long prepareNanos;

    @Override public void prepare(SolumDeviceTwinExperimentContext context) throws Exception {
        requested = true;
        long started = System.nanoTime();
        viewer = context.getViewer();
        try {
            finalMode = normalizedMode(
                context.getConfig().optString("finalMode", "KEEP_SWORD"));
            for (String name : ALL) {
                int entity = viewer.getAsset().getFirstEntityByName(name);
                require(entity != 0, "SOURCE_ENTITY_MISSING_" + name);
                entityIds.put(name, entity);
            }
            int hidden = applyMode("HIDE_ALL_CHARACTER");
            require(hidden == ALL.length, "PREFLIGHT_HIDE_COUNT_" + hidden);
            int restored = applyMode("SOURCE");
            require(restored == 0, "PREFLIGHT_SOURCE_HIDDEN_COUNT_" + restored);
            restorePreflightPassed = true;
            actual = true;
            effective = true;
            status = "SOURCE_READY_FOR_TOURNAMENT";
            fallbackReason = "NONE";
        } catch (Throwable error) {
            actual = false;
            effective = false;
            fallbackReason = "CHARACTER_COST_PREPARE_"
                + error.getClass().getSimpleName() + "_" + safe(error.getMessage());
            restoreSource();
        } finally {
            prepareNanos = Math.max(0L, System.nanoTime() - started);
        }
    }

    @Override public void beforeFrame(
            SolumDeviceTwinExperimentContext context, Phase phase, int frameIndex)
            throws Exception {
        if (!effective || phase != Phase.WARMUP) return;
        if (frameIndex < TOURNAMENT_END_FRAME) {
            int segmentIndex = frameIndex / SEGMENT_FRAMES;
            int segmentFrame = frameIndex % SEGMENT_FRAMES;
            String segment = SEGMENTS[segmentIndex];
            if (segmentFrame == 0) {
                if (!"NONE".equals(activeProfilerSegment)) {
                    stopProfiler(activeProfilerSegment);
                }
                applyMode(segment);
                status = "SETTLING_" + segment;
            } else if (segmentFrame == CAPTURE_OFFSET) {
                context.requestFrameCapture(segment);
            } else if (segmentFrame == PROFILE_START_OFFSET) {
                startProfiler(segment);
            }
            return;
        }
        if (frameIndex == TOURNAMENT_END_FRAME) {
            if (!"NONE".equals(activeProfilerSegment)) {
                stopProfiler(activeProfilerSegment);
            }
            finalChangedCount = applyMode(finalMode);
            require(finalChangedCount == expectedChangedCount(finalMode),
                "FINAL_MODE_COUNT_" + finalMode + "_" + finalChangedCount);
            tournamentComplete = true;
            status = "TOURNAMENT_COMPLETE_FINAL_" + finalMode;
        } else if (frameIndex == TOURNAMENT_END_FRAME + CAPTURE_OFFSET) {
            context.requestFrameCapture("FINAL_" + finalMode);
        }
    }

    @Override public boolean isEffective() { return effective; }

    @Override public JSONObject readback() throws Exception {
        JSONObject counts = new JSONObject();
        for (Map.Entry<String, Integer> entry : changedCounts.entrySet()) {
            counts.put(entry.getKey(), entry.getValue());
        }
        JSONObject out = new JSONObject();
        out.put("schema", "solum.device_twin.character_cost/v1");
        out.put("oracleOnly", true);
        out.put("productionAcceptable", false);
        out.put("assetNamesUsedForSelection", true);
        out.put("requested", requested);
        out.put("actual", actual);
        out.put("effective", effective && tournamentComplete);
        out.put("healthy", effective && tournamentComplete);
        out.put("fallback", !effective);
        out.put("fallbackReason", fallbackReason);
        out.put("duplicateExecution", effective ? 0 : -1);
        out.put("status", status);
        out.put("finalMode", finalMode);
        out.put("currentMode", currentMode);
        out.put("finalChangedCount", finalChangedCount);
        out.put("restorePreflightPassed", restorePreflightPassed);
        out.put("tournamentComplete", tournamentComplete);
        out.put("profileSampleFrames", PROFILE_SAMPLE_FRAMES);
        out.put("segments", new JSONArray(SEGMENTS));
        out.put("changedCounts", counts);
        out.put("sameProcessProof", new JSONObject(sameProcessProof.toString()));
        out.put("sceneEntityDelta", -finalChangedCount);
        out.put("sceneRenderableDelta", -finalChangedCount);
        out.put("resourcesResident", true);
        out.put("geometryUnchanged", true);
        out.put("materialsUnchanged", true);
        out.put("renderScaleUnchanged", true);
        out.put("prepareNanos", prepareNanos);
        out.put("OWNER", "QUINN_AND_EQUIPMENT_RENDER_SUBMISSION");
        out.put("REASON_CODE", "DESTRUCTIVE_COMPONENT_COST_ATTRIBUTION");
        out.put("INPUT_STATE", "SOURCE_RESOURCES_RESIDENT_CLOSE_CAMERA");
        out.put("EXPECTED", "ONE_COMPONENT_CLASS_REMOVED_PER_GPU_WINDOW");
        out.put("ACTUAL", status);
        out.put("ACTION_TAKEN", "MEASURE_ONLY_NO_PRODUCTION_POLICY_CHANGE");
        return out;
    }

    @Override public void release(SolumDeviceTwinExperimentContext context) {
        restoreSource();
    }

    private void startProfiler(String segment) {
        require("NONE".equals(activeProfilerSegment), "PROFILER_ALREADY_ACTIVE");
        String profilerStatus = viewer.startFilamentGpuProfiler(PROFILE_SAMPLE_FRAMES, 1);
        require(profilerStatus != null && profilerStatus.startsWith("CAPTURING_"),
            "PROFILER_START_" + safe(profilerStatus));
        activeProfilerSegment = segment;
        status = "CAPTURING_" + segment;
    }

    private void stopProfiler(String segment) throws Exception {
        require(segment.equals(activeProfilerSegment), "PROFILER_SEGMENT_MISMATCH");
        SolumFilamentGpuProfilerBridge.Snapshot snapshot =
            viewer.stopFilamentGpuProfiler();
        require(snapshot.json != null && !snapshot.json.isEmpty(),
            "PROFILER_SNAPSHOT_" + safe(snapshot.status));
        sameProcessProof.put(segment, new JSONObject(snapshot.json));
        activeProfilerSegment = "NONE";
        status = "CAPTURED_" + segment;
    }

    private int applyMode(String rawMode) {
        String mode = normalizedMode(rawMode);
        for (int entity : entityIds.values()) viewer.getScene().addEntity(entity);
        String[] hidden = hiddenNames(mode);
        for (String name : hidden) {
            Integer entity = entityIds.get(name);
            require(entity != null && entity != 0, "HIDE_ENTITY_MISSING_" + name);
            viewer.getScene().removeEntity(entity);
        }
        int changed = hidden.length;
        currentMode = mode;
        changedCounts.put(mode, changed);
        return changed;
    }

    private void restoreSource() {
        try {
            if (viewer != null) {
                for (int entity : entityIds.values()) viewer.getScene().addEntity(entity);
            }
            currentMode = "SOURCE";
        } catch (Throwable ignored) {
            // Diagnostics must never become the failure owner.
        }
    }

    private static String[] hiddenNames(String mode) {
        switch (normalizedMode(mode)) {
            case "SOURCE":
            case "SOURCE_A0":
            case "SOURCE_A1":
            case "SOURCE_A2":
            case "SOURCE_A3":
            case "SOURCE_A4": return NO_NAMES;
            case "HIDE_SWORD": return new String[] {SWORD};
            case "HIDE_AXE": return new String[] {AXE_HANDLE, AXE_BLADE};
            case "HIDE_RIFLE": return new String[] {RIFLE};
            case "HIDE_ALL_WEAPONS":
                return new String[] {SWORD, AXE_HANDLE, AXE_BLADE, RIFLE};
            case "KEEP_SWORD": return new String[] {AXE_HANDLE, AXE_BLADE, RIFLE};
            case "KEEP_AXE": return new String[] {SWORD, RIFLE};
            case "KEEP_RIFLE": return new String[] {SWORD, AXE_HANDLE, AXE_BLADE};
            case "HIDE_QUINN": return new String[] {QUINN};
            case "HIDE_ALL_CHARACTER": return ALL;
            default: throw new IllegalArgumentException("unsupported_character_cost_mode_" + mode);
        }
    }

    private static int expectedChangedCount(String mode) {
        return hiddenNames(mode).length;
    }

    private static String normalizedMode(String mode) {
        String value = mode == null ? "" : mode.trim().toUpperCase(java.util.Locale.US);
        return value.isEmpty() ? "SOURCE" : value;
    }

    private static void require(boolean condition, String reason) {
        if (!condition) throw new IllegalStateException(reason);
    }

    private static String safe(String value) {
        if (value == null || value.trim().isEmpty()) return "NONE";
        return value.trim().replaceAll("[^A-Za-z0-9_.-]+", "_");
    }
}
