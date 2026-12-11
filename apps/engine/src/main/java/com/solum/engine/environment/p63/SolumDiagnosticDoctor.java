package com.solum.engine.environment.p63;

import java.util.Locale;

/**
 * Data-only R1 diagnostic report.
 *
 * <p>This class does not diagnose pass cost from enabled settings. Until a matching repeated
 * single-owner A/B exists, it reports severity and runtime state while keeping cause attribution
 * UNKNOWN or LIKELY.</p>
 */
public final class SolumDiagnosticDoctor {
    public static final String SCHEMA = "solum_doctor_report/v1";
    public static final int R1_LEAN_STAGE_RENDERABLES = 17;
    public static final int PROJECT_MEADOW_STAGE_RENDERABLES = 2;
    /** Compatibility constant for the old R1 auto-profiler only. */
    public static final int TARGET_STAGE_RENDERABLES = R1_LEAN_STAGE_RENDERABLES;

    private static final class StageContract {
        final String family;
        final int target;
        final boolean exact;

        StageContract(String family, int target, boolean exact) {
            this.family = family;
            this.target = target;
            this.exact = exact;
        }
    }

    private SolumDiagnosticDoctor() { }

    public static final class Snapshot {
        public String timestamp;
        public String branch;
        public String commit;
        public String buildId;
        public String patch = "P63.10R1";
        public String deviceClass;
        public String stageAsset;
        public String stageHash;
        public String stageHashStatus;
        public String stageKind;
        public int stageRenderableCount;
        public int materialCount;
        public String cameraHash;
        public String settingsHash;
        public String qualityTier;
        public String isolationRequested;
        public String isolationActual;
        public String isolationOwner;
        public String actualPassSet;
        public boolean singleOwnerAttributionEligible;
        public float durationSec;
        public float warmupSec;
        public String thermalStart = "UNAVAILABLE";
        public String thermalEnd = "UNAVAILABLE";
        public String primarySource;
        public String measurementConfidence;
        public int acceptedFrames;
        public int rejectedFrames;
        public float frameMsP50;
        public float frameMsP95;
        public float frameMsWorst;
        public float presentedFps;
        public float jankPct;
        public float backpressure;
        public float cpuSubmitMs;
        public Float gpuMs;
        public float diagnosticsOverheadMs;
        public String cloudCompositeStatus;
        public boolean cloudRequested;
        public boolean cloudActual;
        public String iblStatus;
        public String lensFlareStatus;
        public boolean timingDisagreement;
    }

    public static String toJson(Snapshot s) {
        if (s == null) throw new IllegalArgumentException("doctor_snapshot_missing");
        boolean critical = isCritical(s);
        StageContract stage = stageContract(s);
        boolean stageExact = stage.exact;
        boolean requestedEqualsActual = safe(s.isolationRequested)
            .equals(safe(s.isolationActual));
        String health = critical ? "CRITICAL"
            : (s.acceptedFrames < 30 ? "UNKNOWN" : "PASS_BUDGET_CURRENT_SAMPLE");

        StringBuilder out = new StringBuilder(8192);
        out.append('{');
        field(out, "schema", SCHEMA).append(',');
        out.append("\"identity\":{");
        nullableField(out, "timestamp", s.timestamp).append(',');
        nullableField(out, "branch", s.branch).append(',');
        nullableField(out, "commit", s.commit).append(',');
        nullableField(out, "buildId", s.buildId).append(',');
        nullableField(out, "patch", s.patch).append(',');
        nullableField(out, "deviceClass", s.deviceClass);
        out.append("},\"testContext\":{");
        field(out, "stageAsset", s.stageAsset).append(',');
        field(out, "sceneHash", s.stageHash).append(',');
        field(out, "stageHashStatus", s.stageHashStatus).append(',');
        field(out, "stageKind", s.stageKind).append(',');
        field(out, "stageFamily", stage.family).append(',');
        out.append("\"stageRenderableCount\":").append(s.stageRenderableCount).append(',');
        out.append("\"stageRenderableTarget\":")
            .append(stage.target >= 0 ? String.valueOf(stage.target) : "null").append(',');
        field(out, "stageContractStatus",
            stageExact ? "VERIFIED_EXACT_RUNTIME_FAMILY"
                : stage.target < 0 ? "UNKNOWN_RUNTIME_FAMILY_FAIL_CLOSED"
                : "RUNTIME_FAMILY_COUNT_OR_HASH_MISMATCH").append(',');
        out.append("\"materialCount\":").append(s.materialCount).append(',');
        nullableField(out, "cameraHash", s.cameraHash).append(',');
        nullableField(out, "settingsHash", s.settingsHash).append(',');
        field(out, "qualityTier", s.qualityTier).append(',');
        numberField(out, "durationSec", s.durationSec).append(',');
        numberField(out, "warmupSec", s.warmupSec).append(',');
        field(out, "thermalStart", s.thermalStart).append(',');
        field(out, "thermalEnd", s.thermalEnd);
        out.append("},\"measurement\":{");
        field(out, "primarySource", s.primarySource).append(',');
        field(out, "measurementConfidence", s.measurementConfidence).append(',');
        out.append("\"acceptedFrames\":").append(Math.max(0, s.acceptedFrames)).append(',');
        out.append("\"rejectedFrames\":").append(Math.max(0, s.rejectedFrames)).append(',');
        numberField(out, "frameMsP50", s.frameMsP50).append(',');
        numberField(out, "frameMsP95", s.frameMsP95).append(',');
        numberField(out, "frameMsWorst", s.frameMsWorst).append(',');
        numberField(out, "presentedFps", s.presentedFps).append(',');
        numberField(out, "jankPct", s.jankPct).append(',');
        numberField(out, "backpressure", s.backpressure).append(',');
        numberField(out, "cpuSubmitMs", s.cpuSubmitMs).append(',');
        if (s.gpuMs == null) out.append("\"gpuMs\":null,");
        else numberField(out, "gpuMs", s.gpuMs).append(',');
        field(out, "gpuStatus", s.gpuMs == null ? "UNAVAILABLE" : "AVAILABLE").append(',');
        numberField(out, "diagnosticsOverheadMs", s.diagnosticsOverheadMs).append(',');
        out.append("\"timingDisagreement\":").append(s.timingDisagreement);
        out.append("},\"actualOwners\":[");
        owner(out, "StageAssetOwner",
            stage.target < 0 ? "unknown_fail_closed"
                : stage.family + "_" + stage.target,
            safe(s.stageKind) + "_" + s.stageRenderableCount,
            "PROVEN_RUNTIME_STATE").append(',');
        owner(out, "EnvironmentIsolationOwner", s.isolationRequested, s.isolationActual,
            requestedEqualsActual ? "PROVEN_RUNTIME_STATE" : "UNKNOWN").append(',');
        owner(out, "CloudLightingCompositeRenderer", String.valueOf(s.cloudRequested),
            String.valueOf(s.cloudActual), "PROVEN_RUNTIME_STATE").append(',');
        owner(out, "DynamicIblOwner", "scheduled_dynamic_ibl", s.iblStatus,
            "PROVEN_RUNTIME_STATE").append(',');
        owner(out, "SunLensFlareRenderer", "runtime_controlled", s.lensFlareStatus,
            "PROVEN_RUNTIME_STATE");
        out.append("],\"probes\":[{");
        field(out, "id", "r1_current_isolation_snapshot").append(',');
        field(out, "changedOwner", s.isolationOwner).append(',');
        field(out, "requested", s.isolationRequested).append(',');
        field(out, "actual", s.isolationActual).append(',');
        numberField(out, "frameMsP50", s.frameMsP50).append(',');
        numberField(out, "frameMsP95", s.frameMsP95).append(',');
        out.append("\"deltaMs\":null,\"deltaPct\":null,\"repeatCount\":1,");
        out.append("\"singleOwnerEligible\":")
            .append(s.singleOwnerAttributionEligible).append(',');
        out.append("\"validForAttribution\":false,");
        field(out, "evidenceClass", "PROVEN_RUNTIME_STATE").append(',');
        field(out, "invalidReason",
            "paired_matching_baseline_and_three_repeats_not_recorded");
        out.append("}],\"findings\":[");
        boolean needsComma = false;
        if (!stageExact) {
            finding(out, "STAGE-PERF-001", "StageAsset", "HIGH",
                "PROVEN_RUNTIME_STATE",
                "Stage identity/renderable target is not exact",
                "StageAssetOwner",
                stage.target < 0
                    ? "identify the runtime family before changing the asset"
                    : "restore the hash-pinned asset for the selected runtime family",
                stage.target < 0
                    ? "known stageKind plus verified family-specific hash/count"
                    : "verify asset hash and family-specific renderable count");
            needsComma = true;
        }
        if (critical) {
            if (needsComma) out.append(',');
            finding(out, "FRAME-BUDGET-001", "FramePipeline", "CRITICAL",
                "PROVEN_RUNTIME_STATE",
                "p95 or presented FPS misses the mobile budget",
                "FramePipeline",
                "run matching single-owner device A/B before treatment",
                "three repeats with matching scene/camera/settings/thermal");
            needsComma = true;
        }
        if (critical && s.cloudActual) {
            if (needsComma) out.append(',');
            finding(out, "CLOUD-PERF-001", "CloudLightingComposite", "CRITICAL",
                "LIKELY",
                "Cloud pipeline is active during a critical frame, but its exact cost is unknown",
                "CloudLightingCompositeRenderer",
                "compare accepted_combined against clouds_off; do not tune samples yet",
                "matching repeated controlled device A/B");
            needsComma = true;
        }
        if (needsComma) out.append(',');
        finding(out, "R1-ATTRIBUTION-OPEN", "Diagnostics", "MEDIUM",
            "UNKNOWN",
            "Current capture has runtime truth but no valid paired A/B delta",
            "DiagnosticDoctor",
            "capture accepted_combined and one single-owner isolation under matching context",
            "paired report with three repeats");
        out.append("],\"topDiagnosis\":{");
        field(out, "health", health).append(',');
        out.append("\"criticalFindingIds\":[");
        if (critical) out.append("\"FRAME-BUDGET-001\"");
        out.append("],");
        field(out, "nextProbe",
            critical && s.cloudActual
                ? "R1_DEVICE_AB_ACCEPTED_COMBINED_VS_CLOUDS_OFF"
                : "R1_DEVICE_REPEAT_CURRENT_MODE").append(',');
        field(out, "nextTreatment",
            critical ? "RUN_DISCRIMINATOR" : "MONITOR");
        out.append("},\"knownUnknowns\":[");
        stringValue(out, "per-pass GPU time is unavailable without a valid A/B or GPU timer");
        out.append(',');
        stringValue(out, "dynamic IBL cost and visual acceptance remain open");
        out.append(',');
        stringValue(out, "nonlinear pass deltas must not be summed");
        out.append(',');
        stringValue(out, "device thermal start/end are unavailable in R1 slice");
        out.append("]}");
        return out.toString();
    }

    public static String toRussianSummary(Snapshot s) {
        if (s == null) throw new IllegalArgumentException("doctor_snapshot_missing");
        boolean critical = isCritical(s);
        StageContract stage = stageContract(s);
        return "SOLUM DIAGNOSTIC DOCTOR\n\n"
            + "ОБЩЕЕ СОСТОЯНИЕ: "
            + (critical ? "CRITICAL" : (s.acceptedFrames < 30 ? "UNKNOWN" : "В БЮДЖЕТЕ"))
            + " — FPS " + one(s.presentedFps) + " / p95 " + one(s.frameMsP95) + " ms\n"
            + "СЦЕНА: " + safe(s.stageKind) + ", renderables "
            + s.stageRenderableCount + "/"
            + (stage.target >= 0 ? String.valueOf(stage.target) : "UNKNOWN")
            + ", hash " + safe(s.stageHashStatus) + "\n"
            + "РЕЖИМ: requested=" + safe(s.isolationRequested)
            + ", actual=" + safe(s.isolationActual)
            + ", owner=" + safe(s.isolationOwner) + "\n\n"
            + "ДОКАЗАНО:\n"
            + "- " + (stage.exact
                ? "stage family точный: " + stage.family + ", " + stage.target
                    + " GLB renderables и проверенный hash"
                : stage.target < 0
                    ? "stage family неизвестен и корректно закрыт fail-closed"
                    : "stage identity/состав не соответствует family-контракту") + ";\n"
            + "- фактический набор проходов: " + safe(s.actualPassSet) + ";\n"
            + "- источник FPS: " + safe(s.primarySource)
            + ", confidence=" + safe(s.measurementConfidence) + ".\n\n"
            + "НЕ ДОКАЗАНО:\n"
            + "- точная стоимость каждого pass;\n"
            + "- GPU time и dynamic IBL;\n"
            + "- причинность Cloud без matching A/B.\n\n"
            + "СЛЕДУЮЩИЙ ТЕСТ:\n"
            + (critical && s.cloudActual
                ? "accepted_combined против clouds_off, одинаковые camera/settings, 3 повтора."
                : "повторить текущий режим 3 раза с одинаковым fingerprint.")
            + "\n\nНЕ ДЕЛАТЬ:\n"
            + "- не считать Java callback primary FPS;\n"
            + "- не складывать нелинейные deltas;\n"
            + "- не лечить UNKNOWN случайным multiplier или отключением качества.\n";
    }

    private static boolean isCritical(Snapshot s) {
        return (s.frameMsP95 > 33.3f)
            || (s.presentedFps > 0.0f && s.presentedFps < 30.0f);
    }

    private static StageContract stageContract(Snapshot s) {
        String kind = safe(s.stageKind);
        boolean hashVerified = "VERIFIED".equals(s.stageHashStatus);
        if ("PROJECT_MEADOW_EXACT".equals(kind)) {
            return new StageContract(
                "PROJECT_MEADOW_EXACT", PROJECT_MEADOW_STAGE_RENDERABLES,
                hashVerified
                    && s.stageRenderableCount == PROJECT_MEADOW_STAGE_RENDERABLES);
        }
        if ("R1_LEAN_17".equals(kind)) {
            return new StageContract(
                "R1_LEAN_17", R1_LEAN_STAGE_RENDERABLES,
                hashVerified && s.stageRenderableCount == R1_LEAN_STAGE_RENDERABLES);
        }
        return new StageContract("UNKNOWN", -1, false);
    }

    private static StringBuilder owner(
            StringBuilder out,
            String id,
            String requested,
            String actual,
            String evidenceClass) {
        out.append('{');
        field(out, "id", id).append(',');
        field(out, "requested", requested).append(',');
        field(out, "actual", actual).append(',');
        field(out, "evidenceClass", evidenceClass);
        return out.append('}');
    }

    private static void finding(
            StringBuilder out,
            String id,
            String subsystem,
            String severity,
            String causeConfidence,
            String symptom,
            String owner,
            String treatment,
            String verification) {
        out.append('{');
        field(out, "id", id).append(',');
        field(out, "subsystem", subsystem).append(',');
        field(out, "symptom", symptom).append(',');
        field(out, "severity", severity).append(',');
        field(out, "causeStatus",
            "UNKNOWN".equals(causeConfidence) || "LIKELY".equals(causeConfidence)
                ? "UNKNOWN" : "PROVEN").append(',');
        field(out, "causeConfidence", causeConfidence).append(',');
        field(out, "owner", owner).append(',');
        field(out, "treatment", treatment).append(',');
        field(out, "verification", verification).append(',');
        field(out, "status", "OPEN");
        out.append('}');
    }

    private static StringBuilder field(StringBuilder out, String name, String value) {
        stringValue(out, name);
        out.append(':');
        stringValue(out, safe(value));
        return out;
    }

    private static StringBuilder nullableField(StringBuilder out, String name, String value) {
        stringValue(out, name);
        out.append(':');
        if (value == null || value.isEmpty()) out.append("null");
        else stringValue(out, value);
        return out;
    }

    private static StringBuilder numberField(StringBuilder out, String name, float value) {
        stringValue(out, name);
        out.append(':');
        if (!Float.isFinite(value)) out.append("null");
        else out.append(String.format(Locale.US, "%.4f", value));
        return out;
    }

    private static StringBuilder stringValue(StringBuilder out, String value) {
        out.append('"');
        String text = safe(value);
        for (int i = 0; i < text.length(); i++) {
            char c = text.charAt(i);
            if (c == '"' || c == '\\') out.append('\\').append(c);
            else if (c == '\n') out.append("\\n");
            else if (c == '\r') out.append("\\r");
            else if (c == '\t') out.append("\\t");
            else if (c < 0x20) out.append(String.format(Locale.US, "\\u%04x", (int)c));
            else out.append(c);
        }
        return out.append('"');
    }

    private static String safe(String value) {
        return value == null ? "UNKNOWN" : value;
    }

    private static String one(float value) {
        return Float.isFinite(value) ? String.format(Locale.US, "%.1f", value) : "UNKNOWN";
    }
}
