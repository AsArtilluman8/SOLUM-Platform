package com.solum.engine.environment.p63;

import org.json.JSONArray;
import org.json.JSONObject;

import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;

/** Data-only owner for the Universal FIELD / Sensus / Tessera causal device ladder. */
public final class SolumPerformanceProbePackV1 {
    public static final String SCHEMA =
        "solum.universal_field_sensus_tessera.integration_proof/v1";
    public static final long WARMUP_NANOS = 4_000_000_000L;
    // R25 produces exact Main Color samples at a bounded cadence. On the target's 4-5 FPS
    // path, 12 seconds yielded only 5-7 samples; 42 seconds has deterministic margin above 20.
    public static final long MEASUREMENT_NANOS = 42_000_000_000L;
    public static final int SETTLE_PRESENTED_FRAMES = 8;
    public static final int MIN_GPU_FRAME_SAMPLES = 30;
    public static final int MIN_MAIN_COLOR_SAMPLES = 20;
    public static final double MAX_SOURCE_DRIFT_PERCENT = 10.0;
    public static final double PREFERRED_PREWARM_DRIFT_PERCENT = 5.0;

    public static final class Stage {
        public final String id;
        public final boolean source;
        public final boolean candidate;
        public final boolean aether;
        public final boolean compactResolve;
        public final boolean sensusRequested;
        public final boolean tesseraRequested;
        public final boolean grassVisible;
        public final boolean flowersVisible;
        public final boolean cloudEnabled;
        public final boolean shadowsEnabled;
        public final boolean optionalOwnersEnabled;
        public final boolean assetGeometryVisible;
        public final boolean cumulative;
        public final boolean screenshot;

        Stage(String id, boolean source, boolean field,
                boolean sensusRequested, boolean tesseraRequested,
                boolean grassVisible, boolean flowersVisible,
                boolean cloudEnabled, boolean shadowsEnabled,
                boolean optionalOwnersEnabled, boolean assetGeometryVisible,
                boolean cumulative, boolean screenshot) {
            this.id = id;
            this.source = source;
            candidate = field;
            aether = field;
            compactResolve = field;
            this.sensusRequested = sensusRequested;
            this.tesseraRequested = tesseraRequested;
            this.grassVisible = grassVisible;
            this.flowersVisible = flowersVisible;
            this.cloudEnabled = cloudEnabled;
            this.shadowsEnabled = shadowsEnabled;
            this.optionalOwnersEnabled = optionalOwnersEnabled;
            this.assetGeometryVisible = assetGeometryVisible;
            this.cumulative = cumulative;
            this.screenshot = screenshot;
        }

        public boolean source() { return source; }
        public boolean destructive() { return !source; }
        public String kind() {
            if (source) return "SOURCE_EXACT";
            if (tesseraRequested) return "UNIVERSAL_FIELD_SENSUS_TESSERA";
            if (sensusRequested) return "UNIVERSAL_FIELD_SENSUS";
            return "UNIVERSAL_FIELD";
        }
    }

    private static final Stage[] PLAN = {
        new Stage("SOURCE_A0", true, false, false, false,
            true, true, true, true, true, true, false, true),
        new Stage("FIELD", false, true, false, false,
            true, true, true, true, true, true, false, true),
        new Stage("FIELD_OCCLUSION_SENSUS", false, true, true, false,
            true, true, true, true, true, true, false, true),
        new Stage("FIELD_OCCLUSION_SENSUS_MAIN_COLOR_TESSERA", false, true, true, true,
            true, true, true, true, true, true, false, true),
        new Stage("SOURCE_A1", true, false, false, false,
            true, true, true, true, true, true, false, true),
    };

    /** Gate 1 C1B isolates REAL FIELD from Sensus and Tessera. */
    private static final Stage[] FIELD_SANITY_PLAN = {
        PLAN[0], PLAN[1], PLAN[4]
    };

    private static final class Capture {
        Stage stage;
        JSONObject payload;
        JSONObject truth;
        String screenshotEntry;
        String screenshotStatus;
    }

    private final List<Capture> captures = new ArrayList<>();
    private final Map<String, String> rawByStage = new LinkedHashMap<>();
    private boolean active;
    private int stageIndex;
    private String sessionId = "NOT_STARTED";
    private String status = "NOT_STARTED";
    private String restoreStatus = "NOT_ATTEMPTED";
    private String exportStatus = "NOT_ATTEMPTED";
    private Stage[] sessionPlan = PLAN;
    private String sessionPlanName = "FULL_FIELD_STACK";

    public void start(String session) {
        start(session, PLAN, "FULL_FIELD_STACK", "RUNNING_UNIVERSAL_FIELD_STACK_V1");
    }

    public void startFieldSanity(String session) {
        start(session, FIELD_SANITY_PLAN, "C1B_SOURCE_REAL_FIELD",
            "RUNNING_C1B_SOURCE_REAL_FIELD");
    }

    private void start(String session, Stage[] plan, String planName,
            String runningStatus) {
        captures.clear();
        rawByStage.clear();
        sessionPlan = plan;
        sessionPlanName = planName;
        active = true;
        stageIndex = 0;
        sessionId = safe(session);
        status = runningStatus;
        restoreStatus = "PENDING";
        exportStatus = "PENDING";
    }

    public void cancel(String reason) {
        active = false;
        status = "CANCELLED_" + safe(reason);
    }

    public boolean isActive() { return active; }
    public String status() { return status; }
    public String sessionId() { return sessionId; }
    public String sessionPlanName() { return sessionPlanName; }
    public boolean isFieldSanityPlan() {
        return "C1B_SOURCE_REAL_FIELD".equals(sessionPlanName);
    }
    public int completedStages() { return captures.size(); }
    public int totalStages() { return sessionPlan.length; }

    public String[] stageIds() {
        String[] ids = new String[sessionPlan.length];
        for (int index = 0; index < sessionPlan.length; index++) {
            ids[index] = sessionPlan[index].id;
        }
        return ids;
    }

    public Stage currentStage() {
        return active && stageIndex >= 0 && stageIndex < sessionPlan.length
            ? sessionPlan[stageIndex] : null;
    }

    public String progressText() {
        Stage stage = currentStage();
        return stage == null ? status
            : sessionPlanName + " " + (stageIndex + 1) + "/"
                + sessionPlan.length + " " + stage.id;
    }

    public boolean record(String rawJson, JSONObject executionTruth,
            String screenshotEntry, String screenshotStatus) {
        Stage stage = currentStage();
        if (stage == null) throw new IllegalStateException("field_stack_stage_missing");
        Capture capture = new Capture();
        capture.stage = stage;
        try {
            capture.payload = new JSONObject(rawJson == null ? "{}" : rawJson);
        } catch (Throwable error) {
            capture.payload = new JSONObject();
            put(capture.payload, "parseError", error.getClass().getSimpleName());
        }
        capture.truth = executionTruth == null ? new JSONObject() : executionTruth;
        capture.screenshotEntry = safePath(screenshotEntry);
        capture.screenshotStatus = safe(screenshotStatus);
        put(capture.truth, "validation", validate(capture));
        put(capture.truth, "screenshotEntry", capture.screenshotEntry);
        put(capture.truth, "screenshotStatus", capture.screenshotStatus);
        put(capture.payload, "universalFieldStack", capture.truth);
        captures.add(capture);
        rawByStage.put(stage.id, capture.payload.toString());
        stageIndex++;
        if (stageIndex >= sessionPlan.length) {
            active = false;
            status = captures.stream().allMatch(value ->
                    "PASS".equals(value.truth.optString("validation", "INVALID")))
                ? "COMPLETE_DEVICE_DATA" : "COMPLETE_WITH_INVALID_STAGE";
            return true;
        }
        return false;
    }

    public void markRestore(boolean restored, String detail) {
        restoreStatus = restored ? "SOURCE_RESTORED_YES" : "SOURCE_RESTORED_NO";
        if (detail != null && !detail.isEmpty()) restoreStatus += "_" + safe(detail);
        if (!restored) status = "INVALID_SOURCE_RESTORE_FAILED";
    }

    public void markExport(boolean exported, String detail) {
        exportStatus = exported ? "ZIP_EXPORTED" : "ZIP_EXPORT_FAILED";
        if (detail != null && !detail.isEmpty()) exportStatus += "_" + safe(detail);
    }

    public String rawFor(String stageId) {
        String value = rawByStage.get(stageId);
        return value == null ? "{}" : value;
    }

    public String summaryText() {
        JSONObject result = resultJson();
        JSONObject fieldRuntime = unifiedRuntime("FIELD");
        JSONObject sensusRuntime = unifiedRuntime("FIELD_OCCLUSION_SENSUS");
        JSONObject tesseraRuntime = unifiedRuntime(
            "FIELD_OCCLUSION_SENSUS_MAIN_COLOR_TESSERA");
        StringBuilder out = new StringBuilder(12_288);
        out.append("OWNER VIEW\n")
            .append("WHAT_WE_WANTED=FIELD_WHEN_SAFE>SENSUS_NEEDED_NOT_NEEDED>")
            .append("TESSERA_CURRENT_REUSE>CARDINAL>FILAMENT\n")
            .append("WHAT_NOW_REALLY_WORKS=ONE_CAPABILITY_DRIVEN_WORKUNIT_AND_NATIVE_CARDINAL_EXECUTOR\n")
            .append("WHAT_STILL_DOES_NOT_WORK=DEVICE_VALUE_VISUAL_AND_TESSERA_REUSE_ARE_UNPROVEN_UNTIL_THIS_CAPTURE\n")
            .append("TEST_TERMINAL=").append(result.optString("status", "PARTIAL"))
            .append('\n')
            .append("DEVICE_VISUAL_VERDICT=PENDING_USER\n")
            .append("FINAL FPS LADDER\n")
            .append("SOURCE_A0=").append(format(fps("SOURCE_A0"))).append('\n')
            .append("FIELD=").append(format(fps("FIELD"))).append('\n')
            .append("FIELD_OCCLUSION_SENSUS=")
            .append(format(fps("FIELD_OCCLUSION_SENSUS"))).append('\n')
            .append("FIELD_OCCLUSION_SENSUS_MAIN_COLOR_TESSERA=")
            .append(format(fps("FIELD_OCCLUSION_SENSUS_MAIN_COLOR_TESSERA")))
            .append('\n')
            .append("SOURCE_A1=").append(format(fps("SOURCE_A1"))).append('\n')
            .append("A0_A1_DRIFT_PERCENT=")
            .append(format(result.optDouble("a0A1DriftPercent", Double.NaN))).append('\n')
            .append("FIELD_GEOMETRY_MEMBERSHIP_PARITY=")
            .append(result.optBoolean("fieldParity", false) ? "PASS" : "FAIL")
            .append('\n')
            .append("FIELD_POLICY=PROPERTY_CAPABILITY_DRIVEN_SOURCE_FALLBACK\n")
            .append("FIELD_REPRESENTATION=EXACT_SHARED_GLTF_INSTANCE_BY_CAPABILITY\n")
            .append("FIELD_ELIGIBLE_PERCENT=UNKNOWN_CROSS_DOMAIN_DENOMINATOR\n")
            .append("VEGETATION=FIELD_26719_INSTANCES_224776_PRIMITIVES\n")
            .append("NON_FOLIAGE=GENERIC_STATIC_SKINNED_AND_PRIMITIVE_PARTITION\n")
            .append("SENSUS_VERDICT=")
            .append(result.optString("sensusVerdict", "INSUFFICIENT_EVIDENCE"))
            .append('\n')
            .append("SENSUS_FIELD_EFFECTIVE=SEE_PER_STAGE_RUNTIME_TRUTH\n")
            .append("TESSERA_VERDICT=")
            .append(result.optString("tesseraVerdict", "INSUFFICIENT_EVIDENCE"))
            .append('\n')
            .append("TESSERA_FIELD_EFFECTIVE=SEE_PER_STAGE_RUNTIME_TRUTH\n")
            .append("GHOST_FLICKER_STALE=PENDING_USER_MOTION_REVIEW\n")
            .append("DAY_SUNSET_NIGHT=PENDING_USER_REVIEW\n")
            .append("UNIVERSALITY_PASS=NO_UNTIL_USER_VISUAL_AND_INCREMENTAL_VALUE\n")
            .append("FINAL_ARCHITECTURE_VERDICT=INSUFFICIENT_EVIDENCE\n")
            .append("PRODUCTION_DEFAULT_CHANGED=NO\n")
            .append("SOURCE_RESTORED=")
            .append(restoreStatus.startsWith("SOURCE_RESTORED_YES") ? "YES" : "NO")
            .append('\n')
            .append("STATE | FPS | GPU_P50/P95/P99 | MAIN_COLOR_P50/P95/P99 | ")
            .append("STRUCTURE_P50 | SHADOW_P50\n");
        for (Stage stage : sessionPlan) {
            JSONObject gpu = passStats(stage.id, "GPU_FRAME");
            JSONObject main = passStats(stage.id, "MAIN_COLOR");
            out.append(stage.id).append(" | ").append(format(fps(stage.id))).append(" | ")
                .append(stats(gpu)).append(" | ").append(stats(main)).append(" | ")
                .append(metric(passStats(stage.id, "STRUCTURE"), "p50Ms")).append(" | ")
                .append(metric(passStats(stage.id, "SHADOW"), "p50Ms")).append('\n');
        }
        out.append("\nUNIVERSALITY\n")
            .append("STATIC_OPAQUE_FIELD_WORKUNITS=")
            .append(metric(fieldRuntime, "staticOpaqueField")).append('\n')
            .append("SKINNED_DEFORMED_FIELD_WORKUNITS=")
            .append(metric(fieldRuntime, "skinnedField")).append('\n')
            .append("PRIMITIVE_PARTITIONED_FIELD_WORKUNITS=")
            .append(metric(fieldRuntime, "primitivePartitionedField")).append('\n')
            .append("LOCAL_SOURCE_FALLBACK_WORKUNITS=")
            .append(metric(fieldRuntime, "sourceFallback")).append('\n')
            .append("UNSEEN_ASSET_CODE_CHANGE_REQUIRED=NO\n")
            .append("ASSET_NAME_BRANCHES=0\n")
            .append("\nFIELD X-RAY\n")
            .append("workUnitsTotal=").append(metric(fieldRuntime, "workUnitsTotal"))
            .append("; fieldEligible=").append(metric(fieldRuntime, "fieldEligible"))
            .append("; representationField=")
            .append(metric(fieldRuntime, "representationField"))
            .append("; selectorNanos=").append(metric(fieldRuntime, "selectorNanos"))
            .append('\n')
            .append("\nSENSUS X-RAY\n")
            .append("considered=").append(metric(sensusRuntime, "considered"))
            .append("; outsideFrustum=")
            .append(metric(sensusRuntime, "outsideFrustumTotal"))
            .append("; occludedInsideFrustum=")
            .append(metric(sensusRuntime, "occludedInsideFrustumTotal"))
            .append("; occlusionUncertain=")
            .append(metric(sensusRuntime, "occlusionUncertainTotal"))
            .append("; needed=").append(metric(sensusRuntime, "needed"))
            .append("; notNeeded=").append(metric(sensusRuntime, "notNeeded"))
            .append("; uncertain=").append(metric(sensusRuntime, "uncertain"))
            .append("; commandsRemoved=").append(metric(sensusRuntime, "commandsRemoved"))
            .append("; cardinalCommandsRemoved=")
            .append(metric(sensusRuntime, "cardinalCommandsRemoved"))
            .append("; classification=")
            .append(result.optString("sensusClassification", "UNKNOWN"))
            .append("; incrementalNativeCommands/Primitives=")
            .append(metric(result, "sensusIncrementalNativeCommandsRemoved"))
            .append('/')
            .append(metric(result, "sensusIncrementalNativePrimitivesRemoved"))
            .append("; occlusionDepth=")
            .append(metric(sensusRuntime, "occlusionDepthReason"))
            .append("; occlusionCpuNanos=")
            .append(metric(sensusRuntime, "occlusionCpuNanosTotal"))
            .append('\n')
            .append("\nTESSERA X-RAY\n")
            .append("admitted=").append(metric(tesseraRuntime, "tesseraAdmitted"))
            .append("; reuse=").append(metric(tesseraRuntime, "tesseraReuse"))
            .append("; current=").append(metric(tesseraRuntime, "tesseraCurrent"))
            .append("; staleRejected=")
            .append(metric(tesseraRuntime, "tesseraStaleRejected"))
            .append("; worldStableReuse=")
            .append(metric(tesseraRuntime, "tesseraWorldStableReuse"))
            .append("; dynamicDeltaCurrent=")
            .append(metric(tesseraRuntime, "tesseraDynamicDeltaCurrent"))
            .append("; structureReusedCommands=")
            .append(metric(tesseraRuntime, "tesseraStructureReusedCommandsTotal"))
            .append("; structureAvoidedPrimitives=")
            .append(metric(tesseraRuntime,
                "tesseraStructureAvoidedPrimitivesTotal"))
            .append("; invalidationReasons=")
            .append(metric(tesseraRuntime, "tesseraReasonHistogram"))
            .append("; mainColorClassification=")
            .append(metric(tesseraRuntime, "tesseraMainColorClassification"))
            .append("; mainColorReused=")
            .append(metric(tesseraRuntime, "tesseraMainColorReused"))
            .append("; mainColorCurrent=")
            .append(metric(tesseraRuntime, "tesseraMainColorCurrent"))
            .append('\n')
            .append("\nCONDUCTOR/CARDINAL X-RAY\n")
            .append("decisionHistogram=")
            .append(metric(sensusRuntime, "conductorDecisionHistogram"))
            .append("; executionParity=")
            .append(metric(sensusRuntime, "cardinalDecisionExecutionParity"))
            .append("; duplicateExecution=")
            .append(metric(sensusRuntime, "duplicateRepresentationExecutions"))
            .append("; javaSceneAdds/removes=")
            .append(metric(sensusRuntime, "cardinalJavaSceneAdds")).append('/')
            .append(metric(sensusRuntime, "cardinalJavaSceneRemoves")).append('\n')
            .append("\nGUARDIAN X-RAY\n")
            .append("fallbackReason=").append(metric(tesseraRuntime, "fallbackReason"))
            .append("; cardinalFallbackClusters=")
            .append(metric(tesseraRuntime, "cardinalFallbackClusters")).append('\n')
            .append("\nVISUAL MATRIX=PENDING_USER_STATIC_WALK_RUN_SLOW_FAST_DAY_SUNSET_NIGHT\n")
            .append("WHY_FINAL_FPS_IS_NOT_HIGHER=RANK_FROM_MATCHED_GPU_MAIN_COLOR_STRUCTURE_SHADOW_CLOUD_AND_OVERHEAD_ROWS;NO_PROXY_FPS_CLAIM\n");
        out.append("\nFIELD_INCREMENTAL_FPS=")
            .append(format(result.optDouble("fieldIncrementalFps", Double.NaN))).append('\n')
            .append("SENSUS_INCREMENTAL_FPS=")
            .append(format(result.optDouble("sensusIncrementalFps", Double.NaN))).append('\n')
            .append("TESSERA_INCREMENTAL_FPS=")
            .append(format(result.optDouble("tesseraIncrementalFps", Double.NaN))).append('\n')
            .append("SESSION_ID=").append(sessionId).append('\n')
            .append("RESTORE_STATUS=").append(restoreStatus).append('\n')
            .append("EXPORT_STATUS=").append(exportStatus).append('\n')
            .append("STATUS=WAITING_FOR_USER_DEVICE_TRUTH\n")
            .append("NEXT_EXACT_ACTION=USER_RUN_ONE_BUTTON_LADDER_AND_RETURN_CANONICAL_ZIP\n")
            .append("NEXT_EXACT_ACTION_EXECUTED=NO\n");
        return out.toString();
    }

    public String testTruthText() {
        return "MODE=ENGINEERING\n"
            + "SCHEMA=" + SCHEMA + "\n"
            + "PLAN_NAME=" + sessionPlanName + "\n"
            + "PLAN=" + planText() + "\n"
            + "FIELD=FIELD_B_WHERE_PROPERTY_CERTIFIED_EXACT_SOURCE_ELSEWHERE\n"
            + "SENSUS=CANONICAL_WORK_UNIT_CURRENT_VIEW_NEEDED_OR_SKIP\n"
            + "TESSERA=CARDINAL_STRUCTURE_HISTORY_WORLD_STABLE_BASE_PLUS_DYNAMIC_DELTA_CURRENT_VIEW\n"
            + "TESSERA_FINAL_COLOR_HISTORY=NO\n"
            + "NO_RENDER_SCALE_POPULATION_TEXTURE_GEOMETRY_THRESHOLD_CUT=YES\n"
            + "FPS_LAW=measuredPresented/measurementSeconds\n"
            + "NESTED_GPU_SCOPES_SUMMED=NO\n"
            + "GPU_MIN_REQUIRED=" + MIN_GPU_FRAME_SAMPLES + "\n"
            + "MAIN_COLOR_MIN_REQUIRED=" + MIN_MAIN_COLOR_SAMPLES + "\n"
            + "FILAMENT_BUILD=NO\n"
            + "QUALITY=A_OR_B_REQUIRED_USER_VISUAL_REVIEW\n\n"
            + executionTruthText();
    }

    public String ceilingDecisionText() {
        JSONObject result = resultJson();
        return "SOURCE_REFERENCE_FPS="
            + format(result.optDouble("sourceReferenceFps", Double.NaN)) + "\n"
            + "FIELD_FPS=" + format(fps("FIELD")) + "\n"
            + "FIELD_OCCLUSION_SENSUS_FPS="
            + format(fps("FIELD_OCCLUSION_SENSUS")) + "\n"
            + "FIELD_OCCLUSION_SENSUS_MAIN_COLOR_TESSERA_FPS="
            + format(fps("FIELD_OCCLUSION_SENSUS_MAIN_COLOR_TESSERA")) + "\n"
            + "A0_A1_DRIFT_PERCENT="
            + format(result.optDouble("a0A1DriftPercent", Double.NaN)) + "\n"
            + "FIELD_PARITY=" + (result.optBoolean("fieldParity", false)
                ? "PASS" : "FAIL") + "\n"
            + "DEVICE_DECISION=WAITING_FOR_USER_DEVICE_TRUTH\n";
    }

    public String ownerClosureText() {
        return "FIELD_OWNER=SolumUnifiedFieldRuntimeV1\n"
            + "CANONICAL_WORK_UNIT=SolumCanonicalWorkUnitV1\n"
            + "FIELD_POLICY=SolumFieldRepresentationPolicyV1 property/capability decision\n"
            + "SENSUS_OWNER=Unified runtime conductor over one Cardinal resident universe\n"
            + "CARDINAL_EXECUTION=One shared native resident/decision generation\n"
            + "TESSERA_FIELD_OWNER=Existing native Cardinal Structure History; actual/effective reported separately\n"
            + "TESSERA_SPATIAL_SCALE_CHANGE=NO\n"
            + "CURRENT_CAMERA_RASTER=YES\nSCREEN_HISTORY=NONE\n"
            + "FILAMENT_RUNTIME_CHANGE=NONE\n";
    }

    public String integrationPathText() {
        return "SOURCE=EXACT_SOURCE_R25_ORDERING_OFF\n"
            + "F=FIELD_B_SAFE_WORK_PLUS_SOURCE_FALLBACK\n"
            + "FS=F_PLUS_CURRENT_VIEW_NEEDED_NOT_NEEDED_TO_CARDINAL\n"
            + "FST=FS_PLUS_NATIVE_STATIC_STRUCTURE_BASE_REUSE_AND_DYNAMIC_CURRENT_DELTA\n"
            + "CAMERA=single frozen benchmark hash; manual motion review after test\n"
            + "RESOLUTION=single fixed presented scale in every measured state\n"
            + "RESTORE=SOURCE_A1_then_exact_SOURCE_exit\n";
    }

    public String featureMatrixText() {
        StringBuilder out = new StringBuilder(2048);
        out.append("state,kind,fieldB,sensusRequested,tesseraRequested,grass,flowers,")
            .append("cloud,shadow,optionalEnvVfxPost,coreAssetGeometry,R25,PROBE_ONLY\n");
        for (Stage stage : sessionPlan) {
            out.append(stage.id).append(',').append(stage.kind()).append(',')
                .append(on(stage.aether)).append(',')
                .append(on(stage.sensusRequested)).append(',')
                .append(on(stage.tesseraRequested)).append(',')
                .append(on(stage.grassVisible)).append(',')
                .append(on(stage.flowersVisible)).append(',')
                .append(on(stage.cloudEnabled)).append(',')
                .append(on(stage.shadowsEnabled)).append(',')
                .append(on(stage.optionalOwnersEnabled)).append(',')
                .append(on(stage.assetGeometryVisible)).append(",OFF,")
                .append(stage.destructive() ? "YES" : "NO").append('\n');
        }
        return out.toString();
    }

    public String executionTruthText() {
        StringBuilder out = new StringBuilder(16_384);
        for (Capture capture : captures) {
            out.append("[STATE ").append(capture.stage.id).append("]\n")
                .append(capture.truth.toString()).append("\n\n");
        }
        return out.toString();
    }

    public String presentedFramesCsv() {
        StringBuilder out = new StringBuilder(65_536);
        out.append("state,index,presentedFrameId,startNs,endNs,intervalMs\n");
        for (Capture capture : captures) {
            JSONObject records = capture.payload.optJSONObject("captureLocalFrameRecords");
            JSONArray frames = records == null ? null : records.optJSONArray("frames");
            if (frames == null) continue;
            for (int i = 0; i < frames.length(); i++) {
                JSONObject row = frames.optJSONObject(i);
                if (row == null) continue;
                long start = row.optLong("startNs", -1L);
                long end = row.optLong("endNs", -1L);
                out.append(csv(capture.stage.id)).append(',').append(i).append(',')
                    .append(row.optLong("presentedFrameId", -1L)).append(',')
                    .append(start).append(',').append(end).append(',')
                    .append(start >= 0L && end >= start
                        ? (end - start) / 1_000_000.0 : "UNKNOWN").append('\n');
            }
        }
        return out.toString();
    }

    public String gpuPassesCsv() {
        StringBuilder out = new StringBuilder(65_536);
        out.append("state,frameId,kind,owner,view,pass,gpuNs\n");
        for (Capture capture : captures) {
            JSONObject profile = capture.payload.optJSONObject("filamentGpuProfile");
            JSONArray records = profile == null ? null : profile.optJSONArray("records");
            if (records == null) continue;
            for (int i = 0; i < records.length(); i++) {
                JSONObject row = records.optJSONObject(i);
                if (row == null) continue;
                out.append(csv(capture.stage.id)).append(',')
                    .append(row.optLong("frameId", -1L)).append(',')
                    .append(csv(row.optString("kind", "UNKNOWN"))).append(',')
                    .append(csv(row.optString("owner", "UNKNOWN"))).append(',')
                    .append(csv(row.optString("view", ""))).append(',')
                    .append(csv(row.optString("pass", ""))).append(',')
                    .append(row.optLong("gpuNs", -1L)).append('\n');
            }
        }
        return out.toString();
    }

    public String ownerMatrixCsv() {
        StringBuilder out = new StringBuilder(12_288);
        out.append("state,fieldRequested,fieldActual,fieldAppearanceActual,")
            .append("fieldGeometryFingerprint,fieldMembershipFingerprint,fieldPopulation,")
            .append("fieldPrimitives,sensusRequested,sensusActual,sensusFieldEffective,")
            .append("tesseraRequested,tesseraActual,tesseraFieldEffective,")
            .append("cardinalRequested,cardinalActual,commandsRemoved,primitivesRemoved,")
            .append("validation\n");
        for (Capture capture : captures) {
            JSONObject row = capture.truth;
            JSONObject field = row.optJSONObject("aether");
            JSONObject cardinal = row.optJSONObject("cardinalNative");
            out.append(csv(capture.stage.id)).append(',')
                .append(capture.stage.aether).append(',')
                .append(field != null && field.optBoolean("actual", false)).append(',')
                .append(csv(field == null ? "UNKNOWN" : field.optString(
                    "fieldAppearanceActual", "UNKNOWN"))).append(',')
                .append(csv(field == null ? "UNKNOWN" : field.optString(
                    "fieldGeometryFingerprint", "UNKNOWN"))).append(',')
                .append(csv(field == null ? "UNKNOWN" : field.optString(
                    "fieldMembershipFingerprint", "UNKNOWN"))).append(',')
                .append(field == null ? -1L : field.optLong("fieldActualPopulation", -1L))
                .append(',')
                .append(field == null ? -1L : field.optLong("fieldActualPrimitives", -1L))
                .append(',').append(capture.stage.sensusRequested).append(',')
                .append(row.optBoolean("sensusActual", false)).append(',')
                .append(row.optBoolean("sensusFieldEffective", false)).append(',')
                .append(capture.stage.tesseraRequested).append(',')
                .append(row.optBoolean("tesseraActual", false)).append(',')
                .append(row.optBoolean("tesseraFieldEffective", false)).append(',')
                .append(csv(cardinal == null ? "UNKNOWN" : cardinal.optString(
                    "requestedModeName", "UNKNOWN"))).append(',')
                .append(csv(cardinal == null ? "UNKNOWN" : cardinal.optString(
                    "actualModeName", "UNKNOWN"))).append(',')
                .append(cardinal == null ? -1L : cardinal.optLong("commandsRemoved", -1L))
                .append(',')
                .append(cardinal == null ? -1L : cardinal.optLong("primitivesRemoved", -1L))
                .append(',').append(csv(row.optString("validation", "UNKNOWN")))
                .append('\n');
        }
        return out.toString();
    }

    public String diagnosticSelfCostCsv() {
        StringBuilder out = new StringBuilder(16_384);
        out.append("state,metric,samples,p50Ms,p95Ms,p99Ms,worstMs,status\n");
        String[] metrics = {"sensusSelectorEval", "sensusSnapshotBuild",
            "sensusMembershipApply", "sensusSceneAdd", "sensusSceneRemove", "androidTotal"};
        for (Capture capture : captures) {
            JSONObject timings = capture.payload.optJSONObject("timingsMs");
            for (String name : metrics) {
                JSONObject value = timings == null ? null : timings.optJSONObject(name);
                out.append(csv(capture.stage.id)).append(',').append(csv(name)).append(',');
                if (value == null || value.optInt("samples", 0) <= 0) {
                    out.append("0,UNKNOWN,UNKNOWN,UNKNOWN,UNKNOWN,UNAVAILABLE\n");
                } else {
                    out.append(value.optInt("samples", 0)).append(',')
                        .append(numberOrUnknown(value, "p50")).append(',')
                        .append(numberOrUnknown(value, "p95")).append(',')
                        .append(numberOrUnknown(value, "p99")).append(',')
                        .append(numberOrUnknown(value, "worst")).append(",BOUNDED\n");
                }
            }
            out.append(csv(capture.stage.id))
                .append(",diskIo,0,0,0,0,0,DISABLED_DURING_MEASUREMENT\n");
        }
        return out.toString();
    }

    public static JSONObject passStats(JSONObject root, String target) {
        ArrayList<Long> samples = new ArrayList<>();
        JSONObject profile = root == null ? null : root.optJSONObject("filamentGpuProfile");
        JSONArray records = profile == null ? null : profile.optJSONArray("records");
        if (records != null) {
            for (int i = 0; i < records.length(); i++) {
                JSONObject row = records.optJSONObject(i);
                if (row == null || !matches(row, target)) continue;
                long value = row.optLong("gpuNs", -1L);
                if (value >= 0L) samples.add(value);
            }
        }
        samples.sort(null);
        JSONObject out = new JSONObject();
        put(out, "target", target);
        put(out, "sampleCount", samples.size());
        put(out, "p50Ms", percentileMs(samples, 0.50));
        put(out, "p95Ms", percentileMs(samples, 0.95));
        put(out, "p99Ms", percentileMs(samples, 0.99));
        put(out, "worstMs", samples.isEmpty() ? JSONObject.NULL
            : samples.get(samples.size() - 1) / 1_000_000.0);
        return out;
    }

    private static boolean matches(JSONObject row, String target) {
        String kind = row.optString("kind", "");
        String owner = row.optString("owner", "");
        String view = row.optString("view", "");
        String pass = row.optString("pass", "");
        if ("GPU_FRAME".equals(target)) {
            return "frame".equals(kind) && "FILAMENT_FRAME".equals(owner);
        }
        if ("MAINSCENE_VIEW".equals(target)) {
            return "view".equals(kind) && "VIEW_TOTAL".equals(owner)
                && "SOLUM_MainScene".equals(view);
        }
        if ("MAIN_COLOR".equals(target)) {
            return exactPass(row, "OPAQUE_COLOR", "SOLUM_MainScene",
                "Color Pass (opaque)");
        }
        if ("STRUCTURE".equals(target)) {
            return exactPass(row, "DEPTH_STRUCTURE", "SOLUM_MainScene", "Structure Pass");
        }
        if ("STRUCTURE_MIPMAP".equals(target)) {
            return exactPass(row, "DEPTH_STRUCTURE", "SOLUM_MainScene", "mipmap");
        }
        if ("SHADOW".equals(target)) {
            return exactPass(row, "SHADOWS", "SOLUM_MainScene", "Shadow Pass");
        }
        if ("CLOUD_DENSITY_VIEW".equals(target)) {
            return exactView(row, "SOLUM_P63_10_CloudDensityTrace");
        }
        if ("CLOUD_COMPOSITE_VIEW".equals(target)) {
            return exactView(row, "SOLUM_P63_10_CloudComposite");
        }
        if ("CLOUD_RECONSTRUCT_VIEW".equals(target)) {
            return exactView(row, "SOLUM_P63_10_CloudMotionDepthReconstruct");
        }
        if ("UPSCALE".equals(target)) {
            return exactPass(row, "OTHER_OR_MERGED", "SOLUM_MainScene", "upscaling");
        }
        if ("COLOR_GRADING".equals(target)) {
            return exactPass(row, "OPAQUE_COLOR", "SOLUM_MainScene", "colorGrading");
        }
        if ("FXAA".equals(target)) {
            return exactPass(row, "ANTI_ALIASING", "SOLUM_MainScene", "fxaa");
        }
        return false;
    }

    private static boolean exactPass(JSONObject row, String owner, String view, String pass) {
        return "pass".equals(row.optString("kind", ""))
            && owner.equals(row.optString("owner", ""))
            && view.equals(row.optString("view", ""))
            && pass.equals(row.optString("pass", ""));
    }

    private static boolean exactView(JSONObject row, String view) {
        return "view".equals(row.optString("kind", ""))
            && "VIEW_TOTAL".equals(row.optString("owner", ""))
            && view.equals(row.optString("view", ""));
    }

    private JSONObject resultJson() {
        JSONObject result = new JSONObject();
        double a0 = fps("SOURCE_A0");
        double a1 = fps("SOURCE_A1");
        double source = finite(a0) && finite(a1) ? (a0 + a1) * 0.5 : Double.NaN;
        double drift = a0 > 0.0 && finite(a1)
            ? Math.abs(a1 - a0) * 100.0 / a0 : Double.NaN;
        boolean complete = captures.size() == sessionPlan.length;
        boolean stagesValid = complete && captures.stream().allMatch(value ->
            "PASS".equals(value.truth.optString("validation", "INVALID")));
        String parityKey = captureParityKey(capture("SOURCE_A0"));
        boolean contextParity = !"INVALID".equals(parityKey);
        for (Capture value : captures) {
            contextParity &= parityKey.equals(captureParityKey(value));
        }
        boolean fieldParity = fieldParity();
        double field = fps("FIELD");
        double sensus = fps("FIELD_OCCLUSION_SENSUS");
        double tessera = fps("FIELD_OCCLUSION_SENSUS_MAIN_COLOR_TESSERA");
        put(result, "status", !complete ? "PARTIAL"
            : !restoreStatus.startsWith("SOURCE_RESTORED_YES") ? "BLOCKED_RESTORE"
            : !stagesValid || !contextParity || !fieldParity ? "BLOCKED_INVALID_EVIDENCE"
            : drift > MAX_SOURCE_DRIFT_PERCENT ? "PERFORMANCE_RESULT_UNSTABLE"
            : "WAITING_FOR_USER_DEVICE_TRUTH");
        put(result, "sourceReferenceFps", finiteObject(source));
        put(result, "universalFieldFps", finiteObject(field));
        put(result, "fieldSensusFps", finiteObject(sensus));
        put(result, "fieldSensusTesseraFps", finiteObject(tessera));
        put(result, "fieldIncrementalFps", finiteObject(subtract(field, source)));
        put(result, "sensusIncrementalFps", finiteObject(subtract(sensus, field)));
        put(result, "tesseraIncrementalFps", finiteObject(subtract(tessera, sensus)));
        put(result, "a0A1DriftPercent", finiteObject(drift));
        put(result, "fieldParity", fieldParity);
        put(result, "crossStateContextParity", contextParity);
        Capture sensusCapture = capture("FIELD_OCCLUSION_SENSUS");
        JSONObject sensusTruth = sensusCapture == null
            ? null : sensusCapture.truth;
        JSONObject fieldRuntime = unifiedRuntime("FIELD");
        JSONObject sensusRuntime = unifiedRuntime("FIELD_OCCLUSION_SENSUS");
        long fieldNativeCommandsRemoved = fieldRuntime.optLong(
            "cardinalCommandsRemoved", -1L);
        long sensusNativeCommandsRemoved = sensusRuntime.optLong(
            "cardinalCommandsRemoved", -1L);
        long fieldNativePrimitivesRemoved = fieldRuntime.optLong(
            "cardinalPrimitivesRemoved", -1L);
        long sensusNativePrimitivesRemoved = sensusRuntime.optLong(
            "cardinalPrimitivesRemoved", -1L);
        long incrementalCommands = fieldNativeCommandsRemoved < 0L
                || sensusNativeCommandsRemoved < 0L ? -1L
            : sensusNativeCommandsRemoved - fieldNativeCommandsRemoved;
        long incrementalPrimitives = fieldNativePrimitivesRemoved < 0L
                || sensusNativePrimitivesRemoved < 0L ? -1L
            : sensusNativePrimitivesRemoved - fieldNativePrimitivesRemoved;
        boolean realOcclusion = sensusRuntime.optLong(
            "occludedInsideFrustumTotal", 0L) > 0L;
        boolean appSkipRequested = sensusRuntime.optLong("notNeeded", 0L) > 0L;
        String sensusClassification = realOcclusion
                && incrementalCommands > 0L && incrementalPrimitives > 0L
            ? "SENSUS_REAL_OCCLUDED_INSIDE_FRUSTUM_EARLY_REMOVAL"
            : appSkipRequested && incrementalCommands <= 0L && incrementalPrimitives <= 0L
            ? "SENSUS_DUPLICATES_BASE_FRUSTUM"
            : incrementalCommands > 0L || incrementalPrimitives > 0L
                ? "SENSUS_REAL_INCREMENTAL_EARLY_REMOVAL"
                : "SENSUS_NO_INCREMENTAL_REMOVAL_PROVEN";
        String sensusVerdict = sensusTruth == null
            ? "INSUFFICIENT_EVIDENCE_NO_DEVICE_CAPTURE"
            : !sensusTruth.optBoolean("sensusActual", false)
                ? "SENSUS_REQUESTED_BUT_NOT_ACTUAL"
                : sensusClassification;
        Capture tesseraCapture = capture(
            "FIELD_OCCLUSION_SENSUS_MAIN_COLOR_TESSERA");
        JSONObject tesseraTruth = tesseraCapture == null
            ? null : tesseraCapture.truth;
        String tesseraVerdict = tesseraTruth == null
            ? "INSUFFICIENT_EVIDENCE_NO_DEVICE_CAPTURE"
            : !tesseraTruth.optBoolean("tesseraActual", false)
                ? "TESSERA_REQUESTED_BUT_NOT_ACTUAL"
                : tesseraTruth.optBoolean("tesseraEffective", false)
                    ? "TESSERA_ACTUAL_EFFECTIVE_REUSE"
                    : "TESSERA_ACTUAL_NO_VALID_REUSE_OBSERVED";
        put(result, "sensusVerdict", sensusVerdict);
        put(result, "sensusClassification", sensusClassification);
        put(result, "sensusIncrementalNativeCommandsRemoved", incrementalCommands);
        put(result, "sensusIncrementalNativePrimitivesRemoved", incrementalPrimitives);
        put(result, "tesseraVerdict", tesseraVerdict);
        return result;
    }

    private boolean fieldParity() {
        Capture field = capture("FIELD");
        Capture sensus = capture("FIELD_OCCLUSION_SENSUS");
        Capture tessera = capture("FIELD_OCCLUSION_SENSUS_MAIN_COLOR_TESSERA");
        if (field == null) return false;
        List<JSONObject> values = new ArrayList<>();
        JSONObject fieldValue = field.truth.optJSONObject("aether");
        if (fieldValue == null) return false;
        values.add(fieldValue);
        if (sensus != null) {
            JSONObject value = sensus.truth.optJSONObject("aether");
            if (value == null) return false;
            values.add(value);
        }
        if (tessera != null) {
            JSONObject value = tessera.truth.optJSONObject("aether");
            if (value == null) return false;
            values.add(value);
        }
        String geometry = values.get(0).optString(
            "fieldGeometryFingerprint", "INVALID");
        String membership = values.get(0).optString(
            "fieldMembershipFingerprint", "INVALID");
        for (JSONObject value : values) {
            if (value.optLong("fieldActualPopulation", -1L) != 26_719L
                    || value.optLong("fieldActualPrimitives", -1L) != 224_776L
                    || !geometry.equals(value.optString("fieldGeometryFingerprint", ""))
                    || !membership.equals(value.optString(
                        "fieldMembershipFingerprint", ""))) return false;
        }
        return !"INVALID".equals(geometry) && !"INVALID".equals(membership);
    }

    private String planText() {
        StringBuilder out = new StringBuilder(128);
        for (Stage stage : sessionPlan) {
            if (out.length() > 0) out.append('>');
            out.append(stage.id);
        }
        return out.toString();
    }

    private String validate(Capture capture) {
        if (!"YES".equals(capture.truth.optString("ORACLE_VALID", "NO"))) {
            return "INVALID_" + capture.truth.optString("REASON_CODE", "UNKNOWN");
        }
        if (!(capture.payload.optDouble("presentedFps", 0.0) > 0.0)) {
            return "INVALID_NO_EXACT_PRESENTED_FPS";
        }
        JSONObject profile = capture.payload.optJSONObject("filamentGpuProfile");
        int gpuFrames = profile == null ? 0
            : profile.optInt("filamentFrameSampleCount", 0);
        if (gpuFrames < MIN_GPU_FRAME_SAMPLES) {
            return "INVALID_GPU_FRAME_SAMPLES_" + gpuFrames;
        }
        int mainSamples = passStats(capture.payload, "MAIN_COLOR")
            .optInt("sampleCount", 0);
        if (mainSamples < MIN_MAIN_COLOR_SAMPLES) {
            return "INVALID_EXACT_MAIN_COLOR_SAMPLES_" + mainSamples;
        }
        if (capture.stage.screenshot
                && !"PNG_CAPTURED".equals(capture.screenshotStatus)) {
            return "INVALID_SCREENSHOT_" + capture.screenshotStatus;
        }
        return "PASS";
    }

    private JSONObject passStats(String stageId, String target) {
        Capture value = capture(stageId);
        return value == null ? new JSONObject() : passStats(value.payload, target);
    }

    private Capture capture(String stageId) {
        for (Capture value : captures) if (stageId.equals(value.stage.id)) return value;
        return null;
    }

    private JSONObject unifiedRuntime(String stageId) {
        Capture value = capture(stageId);
        if (value == null || value.truth == null) return new JSONObject();
        JSONObject runtime = value.truth.optJSONObject("unifiedRuntime");
        return runtime == null ? new JSONObject() : runtime;
    }

    private double fps(String stageId) {
        Capture value = capture(stageId);
        return value == null ? Double.NaN
            : value.payload.optDouble("presentedFps", Double.NaN);
    }

    private static String captureParityKey(Capture capture) {
        if (capture == null) return "INVALID";
        JSONObject context = capture.payload.optJSONObject("startContext");
        JSONObject resolution = capture.payload.optJSONObject("renderResolution");
        if (context == null || resolution == null) return "INVALID";
        return context.optString("buildId", "UNKNOWN") + '|'
            + context.optString("stageHash", "UNKNOWN") + '|'
            + context.optString("cameraHash", "UNKNOWN") + '|'
            + context.optDouble("timeOfDay", Double.NaN) + '|'
            + statP50(resolution, "actualScaleX") + '|'
            + statP50(resolution, "actualScaleY") + '|'
            + statP50(resolution, "viewportWidth") + 'x'
            + statP50(resolution, "viewportHeight") + '|'
            + statP50(resolution, "internalWidth") + 'x'
            + statP50(resolution, "internalHeight");
    }

    private static String statP50(JSONObject root, String field) {
        JSONObject value = root.optJSONObject(field);
        Object p50 = value == null ? null : value.opt("p50");
        return p50 == null || p50 == JSONObject.NULL ? "UNKNOWN" : String.valueOf(p50);
    }
    private static Object percentileMs(List<Long> samples, double quantile) {
        if (samples.isEmpty()) return JSONObject.NULL;
        int index = Math.max(0, Math.min(samples.size() - 1,
            (int)Math.ceil(samples.size() * quantile) - 1));
        return samples.get(index) / 1_000_000.0;
    }
    private static double subtract(double left, double right) {
        return finite(left) && finite(right) ? left - right : Double.NaN;
    }
    private static boolean finite(double value) { return Double.isFinite(value); }
    private static Object finiteObject(double value) {
        return finite(value) ? value : JSONObject.NULL;
    }
    private static String stats(JSONObject value) {
        return metric(value, "p50Ms") + "/" + metric(value, "p95Ms") + "/"
            + metric(value, "p99Ms") + " n=" + metric(value, "sampleCount");
    }
    private static String metric(JSONObject value, String field) {
        Object item = value == null ? null : value.opt(field);
        return item == null || item == JSONObject.NULL ? "UNKNOWN" : String.valueOf(item);
    }
    private static String numberOrUnknown(JSONObject value, String field) {
        Object item = value.opt(field);
        return item == null || item == JSONObject.NULL ? "UNKNOWN" : String.valueOf(item);
    }
    private static String format(double value) {
        return finite(value) ? String.format(Locale.US, "%.3f", value) : "UNKNOWN";
    }
    private static String csv(String value) {
        String text = value == null ? "" : value.replace("\"", "\"\"");
        return '"' + text + '"';
    }
    private static String on(boolean value) { return value ? "ON" : "OFF"; }
    private static String safe(String value) {
        return value == null || value.isEmpty() ? "UNKNOWN"
            : value.replaceAll("[^A-Za-z0-9_.-]", "_");
    }
    private static String safePath(String value) {
        return value == null || value.isEmpty() ? "NONE"
            : value.replace('\\', '/').replace("..", "_");
    }
    private static void put(JSONObject out, String key, Object value) {
        try { out.put(key, value); } catch (Throwable ignored) { }
    }
}
