package com.solum.engine.environment.p63;

import java.util.Locale;
import org.json.JSONArray;
import org.json.JSONObject;

/**
 * Pure result/accounting owner for the destructive same-build OpenGL/Vulkan oracle.
 * Engine lifetime and capture scheduling stay with the Activity; this class never mutates
 * renderer quality or interprets a requested backend as an actual backend.
 */
public final class SolumBackendOracleV1 {
    public static final String SCHEMA = "solum.backend_oracle/v1";
    public static final String[] STAGES = {
        "OPENGL_A0", "VULKAN", "OPENGL_A1"
    };
    public static final long WARMUP_NANOS = 10_000_000_000L;
    public static final long MEASUREMENT_NANOS = 20_000_000_000L;
    public static final String SUMMARY_FILE = "00_BACKEND_ORACLE_SUMMARY.txt";
    public static final String JSON_FILE = "backend_oracle.json";
    public static final String CSV_FILE = "backend_pass_comparison.csv";

    private static final String[] PASS_TARGETS = {
        "GPU_FRAME", "MAINSCENE_VIEW", "MAIN_COLOR", "STRUCTURE", "SHADOW",
        "CLOUD_DENSITY_VIEW", "CLOUD_RECONSTRUCT_VIEW", "CLOUD_COMPOSITE_VIEW",
        "UPSCALE", "COLOR_GRADING", "FXAA"
    };

    private SolumBackendOracleV1() { }

    public static String desiredBackend(int stageIndex) {
        return stageIndex == 1 ? "VULKAN" : "OPENGL";
    }

    public static JSONObject enrichCapture(
            String rawJson, String stage, String requested, String actual,
            boolean verified, String initResult, String failureStage,
            String failureDetail) throws Exception {
        JSONObject root = new JSONObject(rawJson);
        JSONObject truth = new JSONObject();
        truth.put("stage", stage);
        truth.put("requestedBackend", requested);
        truth.put("actualBackend", actual);
        truth.put("engineBackendVerified", verified);
        truth.put("initResult", safe(initResult));
        truth.put("failureStage", safe(failureStage));
        truth.put("failureDetail", safe(failureDetail));
        truth.put("oracleOnly", true);
        truth.put("productionAcceptable", false);
        root.put("backendOracleCapture", truth);
        return root;
    }

    public static JSONObject buildResult(
            JSONObject[] captures, String buildId, String apkSha,
            String filamentVersion, String initResult, String failureStage,
            String failureDetail, String previousProcessExit) throws Exception {
        JSONObject root = new JSONObject();
        root.put("schema", SCHEMA);
        root.put("buildId", safe(buildId));
        root.put("apkSha256", safe(apkSha));
        root.put("filamentVersion", safe(filamentVersion));
        root.put("filamentBuilt", false);
        root.put("oracleOnly", true);
        root.put("productionAcceptable", false);
        root.put("vulkanInitResult", safe(initResult));
        root.put("vulkanFailureStage", safe(failureStage));
        root.put("vulkanFailureDetail", safe(failureDetail));
        root.put("previousProcessExit", safe(previousProcessExit));

        JSONArray rows = new JSONArray();
        boolean complete = captures != null && captures.length == STAGES.length;
        boolean backendVerified = true;
        for (int i = 0; i < STAGES.length; i++) {
            JSONObject capture = captures == null || i >= captures.length
                ? null : captures[i];
            if (capture == null) {
                complete = false;
                backendVerified = false;
                rows.put(JSONObject.NULL);
                continue;
            }
            JSONObject truth = capture.optJSONObject("backendOracleCapture");
            String desired = desiredBackend(i);
            boolean exact = truth != null
                && desired.equals(truth.optString("requestedBackend"))
                && desired.equals(truth.optString("actualBackend"))
                && truth.optBoolean("engineBackendVerified", false);
            backendVerified &= exact;
            rows.put(capture);
        }
        root.put("captures", rows);

        JSONObject parity = parity(captures);
        root.put("parity", parity);
        boolean contextParity = parity.optBoolean("pass", false);
        root.put("complete", complete);
        root.put("backendVerified", backendVerified);
        root.put("visualParity", "USER_REVIEW_REQUIRED");
        root.put("crashFree", failureStage == null || failureStage.isEmpty()
            || "NONE".equals(failureStage));

        JSONObject metrics = new JSONObject();
        for (int i = 0; i < STAGES.length; i++) {
            JSONObject capture = captures == null || i >= captures.length
                ? null : captures[i];
            metrics.put(STAGES[i], capture == null ? JSONObject.NULL : metrics(capture));
        }
        root.put("metrics", metrics);

        double a0Fps = metric(metrics, "OPENGL_A0", "presentedFps");
        double vkFps = metric(metrics, "VULKAN", "presentedFps");
        double a1Fps = metric(metrics, "OPENGL_A1", "presentedFps");
        double glFps = medianPair(a0Fps, a1Fps);
        double a0Gpu = nestedMetric(metrics, "OPENGL_A0", "GPU_FRAME", "p50Ms");
        double vkGpu = nestedMetric(metrics, "VULKAN", "GPU_FRAME", "p50Ms");
        double a1Gpu = nestedMetric(metrics, "OPENGL_A1", "GPU_FRAME", "p50Ms");
        double glGpu = medianPair(a0Gpu, a1Gpu);
        double fpsDelta = percentDelta(vkFps, glFps);
        double gpuSaving = glGpu > 0.0 && vkGpu >= 0.0
            ? (glGpu - vkGpu) * 100.0 / glGpu : Double.NaN;
        root.put("openGlBracketPresentedFps", finite(glFps));
        root.put("fpsDeltaPercent", finite(fpsDelta));
        root.put("gpuSavingPercent", finite(gpuSaving));

        String verdict;
        if (!complete) verdict = "INVALID_CAPTURE_INCOMPLETE";
        else if (!backendVerified) verdict = "VULKAN_NOT_ACTUALLY_RUNNING";
        else if (!contextParity) verdict = "INVALID_SOURCE_PARITY_MISMATCH";
        else if (!root.optBoolean("crashFree", false)) verdict = "VULKAN_STABILITY_FAIL";
        else if ((!Double.isNaN(fpsDelta) && Math.abs(fpsDelta) <= 5.0)
                && (!Double.isNaN(gpuSaving) && Math.abs(gpuSaving) <= 5.0)) {
            verdict = "BACKEND_NOT_CARDINAL_OWNER_PENDING_VISUAL_REVIEW";
        } else {
            verdict = "VISUAL_REVIEW_REQUIRED";
        }
        root.put("verdict", verdict);
        return root;
    }

    public static String summary(JSONObject result) {
        JSONObject metrics = result == null ? null : result.optJSONObject("metrics");
        StringBuilder out = new StringBuilder(4096);
        line(out, "BUILD_ID", result == null ? "UNKNOWN" : result.optString("buildId", "UNKNOWN"));
        line(out, "APK_SHA", result == null ? "UNKNOWN" : result.optString("apkSha256", "UNKNOWN"));
        line(out, "FILAMENT_BUILD", "NO");
        captureTruth(out, result, 0, "OPENGL");
        captureTruth(out, result, 1, "VULKAN");
        line(out, "OPENGL_A0_FPS", value(metrics, "OPENGL_A0", "presentedFps"));
        line(out, "VULKAN_FPS", value(metrics, "VULKAN", "presentedFps"));
        line(out, "OPENGL_A1_FPS", value(metrics, "OPENGL_A1", "presentedFps"));
        line(out, "OPENGL_GPU_P50", passValue(metrics, "OPENGL_A0", "GPU_FRAME", "p50Ms"));
        line(out, "VULKAN_GPU_P50", passValue(metrics, "VULKAN", "GPU_FRAME", "p50Ms"));
        line(out, "OPENGL_A1_GPU_P50", passValue(metrics, "OPENGL_A1", "GPU_FRAME", "p50Ms"));
        line(out, "FPS_DELTA_PERCENT", result == null ? "UNKNOWN" : jsonValue(result, "fpsDeltaPercent"));
        line(out, "GPU_DELTA_PERCENT", result == null ? "UNKNOWN" : jsonValue(result, "gpuSavingPercent"));
        summaryPass(out, metrics, "MAIN_COLOR", "MAIN_COLOR");
        summaryPass(out, metrics, "STRUCTURE", "STRUCTURE");
        line(out, "OPENGL_CLOUD", cloud(metrics, "OPENGL_A0"));
        line(out, "VULKAN_CLOUD", cloud(metrics, "VULKAN"));
        line(out, "OPENGL_POST", post(metrics, "OPENGL_A0"));
        line(out, "VULKAN_POST", post(metrics, "VULKAN"));
        line(out, "OPENGL_CPU", timing(metrics, "OPENGL_A0", "callback"));
        line(out, "VULKAN_CPU", timing(metrics, "VULKAN", "callback"));
        line(out, "OPENGL_PSS", system(metrics, "OPENGL_A0", "processPssKb"));
        line(out, "VULKAN_PSS", system(metrics, "VULKAN", "processPssKb"));
        line(out, "VISUAL_PARITY", result == null ? "UNKNOWN" : result.optString("visualParity", "UNKNOWN"));
        line(out, "CRASH_FREE", result != null && result.optBoolean("crashFree", false) ? "YES" : "NO");
        line(out, "SOURCE_PARITY", result != null
            && result.optJSONObject("parity") != null
            && result.optJSONObject("parity").optBoolean("pass", false) ? "PASS" : "FAIL");
        line(out, "VERDICT", result == null ? "INVALID_CAPTURE_INCOMPLETE"
            : result.optString("verdict", "INVALID_CAPTURE_INCOMPLETE"));
        out.append("VISUAL_CHECKLIST=grass,flowers,landscape,cubes,car,character,deer/mannequin,clouds,shadows,IBL/reflections,transparent/masked,fog; static/slow/fast/PLAY\n");
        return out.toString();
    }

    public static String comparisonCsv(JSONObject result) {
        StringBuilder out = new StringBuilder(8192);
        out.append("stage,requested,actual,verified,presentedFps,metric,samples,p50Ms,p95Ms,p99Ms,worstMs\n");
        JSONObject metrics = result == null ? null : result.optJSONObject("metrics");
        JSONArray captures = result == null ? null : result.optJSONArray("captures");
        for (int i = 0; i < STAGES.length; i++) {
            JSONObject capture = captures == null ? null : captures.optJSONObject(i);
            JSONObject truth = capture == null ? null : capture.optJSONObject("backendOracleCapture");
            JSONObject stageMetrics = metrics == null ? null : metrics.optJSONObject(STAGES[i]);
            String requested = truth == null ? "UNKNOWN" : truth.optString("requestedBackend", "UNKNOWN");
            String actual = truth == null ? "UNKNOWN" : truth.optString("actualBackend", "UNKNOWN");
            String verified = truth != null && truth.optBoolean("engineBackendVerified", false) ? "YES" : "NO";
            String fps = stageMetrics == null ? "UNKNOWN" : jsonValue(stageMetrics, "presentedFps");
            for (String target : PASS_TARGETS) {
                JSONObject pass = stageMetrics == null ? null : stageMetrics.optJSONObject(target);
                out.append(csv(STAGES[i])).append(',').append(csv(requested)).append(',')
                    .append(csv(actual)).append(',').append(verified).append(',')
                    .append(fps).append(',').append(csv(target)).append(',')
                    .append(pass == null ? 0 : pass.optInt("sampleCount", 0)).append(',')
                    .append(pass == null ? "UNKNOWN" : jsonValue(pass, "p50Ms")).append(',')
                    .append(pass == null ? "UNKNOWN" : jsonValue(pass, "p95Ms")).append(',')
                    .append(pass == null ? "UNKNOWN" : jsonValue(pass, "p99Ms")).append(',')
                    .append(pass == null ? "UNKNOWN" : jsonValue(pass, "worstMs")).append('\n');
            }
        }
        return out.toString();
    }

    private static JSONObject metrics(JSONObject capture) throws Exception {
        JSONObject out = new JSONObject();
        out.put("presentedFps", capture.opt("presentedFps"));
        out.put("measuredPresented", capture.optInt("measuredPresented", 0));
        out.put("measuredSkipped", capture.optInt("measuredSkipped", 0));
        for (String target : PASS_TARGETS) {
            out.put(target, SolumPerformanceProbePackV1.passStats(capture, target));
        }
        out.put("timingsMs", capture.optJSONObject("timingsMs"));
        out.put("system", capture.optJSONObject("system"));
        out.put("counterDeltas", capture.optJSONObject("counterDeltas"));
        out.put("renderResolution", capture.optJSONObject("renderResolution"));
        return out;
    }

    private static JSONObject parity(JSONObject[] captures) throws Exception {
        JSONObject out = new JSONObject();
        JSONArray mismatches = new JSONArray();
        if (captures == null || captures.length != STAGES.length
                || captures[0] == null || captures[1] == null || captures[2] == null) {
            out.put("pass", false);
            out.put("mismatches", new JSONArray().put("CAPTURE_INCOMPLETE"));
            return out;
        }
        String[] contextKeys = {
            "buildId", "installedApkSha256", "stagePath", "stageHash",
            "settingsHash", "cameraHash", "quality", "weather", "timeOfDay",
            "timePaused", "sceneEntityCount", "sceneRenderableCount", "primitiveCount",
            "renderableInstanceCount", "grassInstanceCount", "flowerInstanceCount",
            "logicalContentFingerprint"
        };
        JSONObject baseline = captures[0].optJSONObject("startContext");
        for (int i = 1; i < captures.length; i++) {
            JSONObject current = captures[i].optJSONObject("startContext");
            for (String key : contextKeys) {
                String a = baseline == null ? "<missing>" : String.valueOf(baseline.opt(key));
                String b = current == null ? "<missing>" : String.valueOf(current.opt(key));
                if (!a.equals(b)) mismatches.put(STAGES[i] + ":CONTEXT:" + key + ":" + a + "!=" + b);
            }
            compareResolution(captures[0], captures[i], STAGES[i], mismatches);
        }
        for (int i = 0; i < captures.length; i++) {
            if (!captures[i].optBoolean("contextMatches", false)) {
                mismatches.put(STAGES[i] + ":INTRA_CAPTURE_CONTEXT_MISMATCH");
            }
        }
        out.put("pass", mismatches.length() == 0);
        out.put("mismatches", mismatches);
        return out;
    }

    private static void compareResolution(
            JSONObject a, JSONObject b, String stage, JSONArray mismatches) {
        JSONObject ar = a.optJSONObject("renderResolution");
        JSONObject br = b.optJSONObject("renderResolution");
        String[] keys = {"actualScaleX", "actualScaleY", "viewportWidth", "viewportHeight",
            "internalWidth", "internalHeight", "internalPixels"};
        for (String key : keys) {
            JSONObject av = ar == null ? null : ar.optJSONObject(key);
            JSONObject bv = br == null ? null : br.optJSONObject(key);
            String x = av == null ? "<missing>" : String.valueOf(av.opt("p50"));
            String y = bv == null ? "<missing>" : String.valueOf(bv.opt("p50"));
            if (!x.equals(y)) mismatches.put(stage + ":RESOLUTION:" + key + ":" + x + "!=" + y);
        }
    }

    private static void captureTruth(StringBuilder out, JSONObject result, int index, String prefix) {
        JSONArray captures = result == null ? null : result.optJSONArray("captures");
        JSONObject capture = captures == null ? null : captures.optJSONObject(index);
        JSONObject truth = capture == null ? null : capture.optJSONObject("backendOracleCapture");
        line(out, prefix + "_REQUESTED", truth == null ? "UNKNOWN" : truth.optString("requestedBackend", "UNKNOWN"));
        line(out, prefix + "_ACTUAL", truth == null ? "UNKNOWN" : truth.optString("actualBackend", "UNKNOWN"));
    }

    private static void summaryPass(StringBuilder out, JSONObject metrics, String target, String label) {
        line(out, "OPENGL_" + label, passValue(metrics, "OPENGL_A0", target, "p50Ms"));
        line(out, "VULKAN_" + label, passValue(metrics, "VULKAN", target, "p50Ms"));
    }

    private static String cloud(JSONObject metrics, String stage) {
        return "density=" + passValue(metrics, stage, "CLOUD_DENSITY_VIEW", "p50Ms")
            + ";reconstruct=" + passValue(metrics, stage, "CLOUD_RECONSTRUCT_VIEW", "p50Ms")
            + ";composite=" + passValue(metrics, stage, "CLOUD_COMPOSITE_VIEW", "p50Ms");
    }

    private static String post(JSONObject metrics, String stage) {
        return "upscale=" + passValue(metrics, stage, "UPSCALE", "p50Ms")
            + ";color=" + passValue(metrics, stage, "COLOR_GRADING", "p50Ms")
            + ";fxaa=" + passValue(metrics, stage, "FXAA", "p50Ms");
    }

    private static String timing(JSONObject metrics, String stage, String name) {
        JSONObject m = metrics == null ? null : metrics.optJSONObject(stage);
        JSONObject all = m == null ? null : m.optJSONObject("timingsMs");
        JSONObject value = all == null ? null : all.optJSONObject(name);
        return value == null ? "UNKNOWN" : "p50=" + jsonValue(value, "p50")
            + ";p95=" + jsonValue(value, "p95") + ";p99=" + jsonValue(value, "p99");
    }

    private static String system(JSONObject metrics, String stage, String name) {
        JSONObject m = metrics == null ? null : metrics.optJSONObject(stage);
        JSONObject all = m == null ? null : m.optJSONObject("system");
        JSONObject end = all == null ? null : all.optJSONObject("end");
        return end == null ? "UNKNOWN" : jsonValue(end, name);
    }

    private static String value(JSONObject metrics, String stage, String key) {
        JSONObject m = metrics == null ? null : metrics.optJSONObject(stage);
        return m == null ? "UNKNOWN" : jsonValue(m, key);
    }

    private static String passValue(JSONObject metrics, String stage, String pass, String key) {
        JSONObject m = metrics == null ? null : metrics.optJSONObject(stage);
        JSONObject p = m == null ? null : m.optJSONObject(pass);
        return p == null ? "UNKNOWN" : jsonValue(p, key);
    }

    private static double metric(JSONObject metrics, String stage, String key) {
        JSONObject m = metrics == null ? null : metrics.optJSONObject(stage);
        return m == null ? Double.NaN : m.optDouble(key, Double.NaN);
    }

    private static double nestedMetric(JSONObject metrics, String stage, String object, String key) {
        JSONObject m = metrics == null ? null : metrics.optJSONObject(stage);
        JSONObject p = m == null ? null : m.optJSONObject(object);
        return p == null ? Double.NaN : p.optDouble(key, Double.NaN);
    }

    private static double medianPair(double a, double b) {
        if (Double.isNaN(a)) return b;
        if (Double.isNaN(b)) return a;
        return (a + b) * 0.5;
    }

    private static double percentDelta(double candidate, double baseline) {
        return baseline > 0.0 && !Double.isNaN(candidate)
            ? (candidate - baseline) * 100.0 / baseline : Double.NaN;
    }

    private static Object finite(double value) {
        return Double.isNaN(value) || Double.isInfinite(value) ? JSONObject.NULL : value;
    }

    private static String jsonValue(JSONObject object, String key) {
        if (object == null || !object.has(key) || object.isNull(key)) return "UNKNOWN";
        return String.valueOf(object.opt(key));
    }

    private static void line(StringBuilder out, String name, String value) {
        out.append(name).append('=').append(safe(value)).append('\n');
    }

    private static String csv(String value) {
        String safe = value == null ? "" : value;
        return '"' + safe.replace("\"", "\"\"") + '"';
    }

    private static String safe(String value) {
        return value == null || value.isEmpty() ? "NONE" : value;
    }
}
