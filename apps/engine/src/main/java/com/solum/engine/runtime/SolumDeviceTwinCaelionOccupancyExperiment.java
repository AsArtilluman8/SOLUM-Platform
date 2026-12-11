package com.solum.engine.runtime;

import com.solum.engine.environment.p63.SolumFilamentEnvironmentAdapter;
import com.google.android.filament.Fence;
import android.os.Handler;
import android.os.HandlerThread;

import org.json.JSONObject;
import java.io.File;
import java.nio.ByteBuffer;
import java.util.ArrayList;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.TimeUnit;

/**
 * Exact Cloud empty-space proof using the existing Caelion Formation-R owner.
 *
 * <p>This probe changes only whether the byte-equivalent R8 occupancy value is checked before
 * SOURCE performs its wider Formation/Profile/Erosion/HF work. A failed or unavailable owner is
 * not silently benchmarked as the candidate.</p>
 */
public final class SolumDeviceTwinCaelionOccupancyExperiment
        implements SolumDeviceTwinExperiment {
    private SolumFilamentEnvironmentAdapter environment;
    private boolean requested;
    private boolean actual;
    private boolean effective;
    private String fallbackReason = "SOURCE_IDLE";
    private SolumDeviceTwinExperimentContext context;
    private boolean sameProcess;
    private boolean densityCertificateProof;
    private int settleFrames;
    private int initialSettleFrames;
    private int sampleFrames;
    private String segment = "NONE";
    private String proofStatus = "NOT_REQUESTED";
    private final JSONObject proof = new JSONObject();
    private final ArrayList<CloudImage> images = new ArrayList<>();
    private HandlerThread cloudThread;
    private File proofDir;
    private int acceptedFrames;
    private long densityStart, lightingStart, reconstructStart;
    private JSONObject segmentInputs;
    private JSONObject segmentOwner;
    private long segmentStartNanos;
    private JSONObject measuredReceipt = new JSONObject();
    private boolean imagesWritten;

    private static final class CloudImage {
        final String segment, stage;
        final ByteBuffer pixels;
        final int width, height;
        CloudImage(String segment, String stage, ByteBuffer pixels, int width, int height) {
            this.segment = segment; this.stage = stage; this.pixels = pixels;
            this.width = width; this.height = height;
        }
    }

    @Override public void prepare(SolumDeviceTwinExperimentContext context) {
        this.context = context;
        requested = true;
        try {
            JSONObject config = context.getConfig();
            densityCertificateProof = config.optBoolean("densityCertificateProof", false);
            sameProcess = config.optBoolean("sameProcessOwnerProof", false);
            settleFrames = config.optInt("proofSettleFrames", 32);
            initialSettleFrames = config.optInt("proofInitialSettleFrames", settleFrames);
            sampleFrames = config.optInt("proofSampleFrames", 24);
            if (sameProcess) {
                require("STATIC".equals(context.getScenarioId()), "PROOF_REQUIRES_STATIC");
                require(settleFrames >= 32 && initialSettleFrames >= settleFrames
                    && sampleFrames >= 24
                    && initialSettleFrames + 2 * settleFrames + 3 * sampleFrames < 240,
                    "PROOF_FRAME_BUDGET");
                String path = config.optString("proofOutputDir", "");
                require(!path.isEmpty(), "PROOF_OUTPUT_MISSING");
                proofDir = new File(path);
                cloudThread = new HandlerThread("CaelionProofReadback");
                cloudThread.start();
            }
            environment = context.getCore().getEnvironmentAdapter();
            if (environment == null) {
                throw new IllegalStateException("environment_owner_missing");
            }
            environment.resetCaelionCloudWorldStateTelemetry();
            if (densityCertificateProof) {
                environment.setCaelionCloudWorldStateEnabled(false);
                environment.setCloudDensityCertificateProbe(true);
            } else environment.setCaelionCloudWorldStateEnabled(true);
            JSONObject truth = owner();
            actual = truth.optBoolean("requested", false);
            effective = actual
                && truth.optBoolean("actual", false)
                && truth.optBoolean("effective", false)
                && truth.optBoolean("healthy", false)
                && truth.optBoolean("worldBaseValid", false);
            fallbackReason = effective ? "NONE"
                : truth.optString("fallbackReason", "CAELION_OWNER_NOT_EFFECTIVE");
            // Marker counters count real renderer.render calls. Enable for every bracket state.
            environment.setPerformanceMarkersEnabled(true);
            if (sameProcess && effective) {
                apply(false); // The same loaded R8 resource/native binary stays resident in A/B/A.
                proofStatus = "A0_SETTLE";
            }
        } catch (Throwable error) {
            actual = false;
            effective = false;
            fallbackReason = "CAELION_PREPARE_" + error.getClass().getSimpleName();
            try {
                if (environment != null) {
                    environment.setCloudDensityCertificateProbe(false);
                    environment.setCaelionCloudWorldStateEnabled(false);
                }
            } catch (Throwable ignored) { }
        }
    }

    @Override public boolean isEffective() { return effective; }

    @Override public void beforeFrame(SolumDeviceTwinExperimentContext ignored,
            Phase phase, int frameIndex) throws Exception {
        if (phase == Phase.MEASURED && frameIndex == 0) {
            if (sameProcess) require("COMPLETE".equals(proofStatus), "PROOF_WARMUP_TOO_SHORT");
            beginCounters();
        }
        if (phase == Phase.READBACK) measuredReceipt = receipt();
        if (!sameProcess || phase != Phase.WARMUP) return;
        int span = settleFrames + sampleFrames;
        int a0End = initialSettleFrames + sampleFrames;
        if (frameIndex == initialSettleFrames) startSegment("A0_SOURCE");
        else if (frameIndex == a0End) {
            stopSegment("A0_SOURCE"); apply(true); proofStatus = "B_SETTLE";
        } else if (frameIndex == a0End + settleFrames) startSegment("B_CAELION_P1");
        else if (frameIndex == a0End + span) {
            stopSegment("B_CAELION_P1"); apply(false); proofStatus = "A1_SETTLE";
        } else if (frameIndex == a0End + span + settleFrames) startSegment("A1_SOURCE");
        else if (frameIndex == a0End + 2 * span) {
            stopSegment("A1_SOURCE");
            proofStatus = "COMPLETE";
            apply(true); // Retain the runner's ordinary B capture; A1 restoration is recorded.
        }
    }

    @Override public void afterFrame(SolumDeviceTwinExperimentContext ignored,
            Phase phase, int frameIndex, SolumSceneRuntimeCore.FrameResult frame) {
        if (!"NONE".equals(segment) || phase == Phase.MEASURED) {
            require(frame.presented && frame.cloudComplete, "FRAME_OR_CLOUD_NOT_PRESENTED");
            acceptedFrames++;
        }
    }

    private void apply(boolean enabled) throws Exception {
        if (densityCertificateProof) environment.setCloudDensityCertificateProbe(enabled);
        else environment.setCaelionCloudWorldStateEnabled(enabled);
        JSONObject value = owner();
        for (String key : new String[]{"requested", "actual", "effective"}) {
            require(value.getBoolean(key) == enabled, "MODE_READBACK_" + key);
        }
        if (enabled) require(value.getBoolean("healthy") && value.getBoolean("worldBaseValid"),
            "P1_RESOURCE_NOT_HEALTHY");
    }

    private JSONObject owner() throws Exception {
        return new JSONObject(densityCertificateProof
            ? environment.getCloudDensityCertificateProbeJson()
            : environment.getCaelionCloudWorldStateReadbackJson());
    }

    private JSONObject inputs() throws Exception {
        SolumFrameContext frame = context.getCore().captureFrameContext(
            "SAME_PROCESS", "CAELION_P1", 0.58f, System.nanoTime());
        return new JSONObject().put("parity", frame.parityInputs())
            .put("sceneEntities", context.getViewer().getScene().getEntityCount())
            .put("sceneRenderables", context.getViewer().getScene().getRenderableCount())
            .put("processId", android.os.Process.myPid())
            .put("engineIdentity", System.identityHashCode(context.getViewer().getEngine()));
    }

    private void beginCounters() {
        acceptedFrames = 0;
        densityStart = environment.getCloudDensitySubmitCalls();
        lightingStart = environment.getCloudLightingSubmitCalls();
        reconstructStart = environment.getCloudReconstructSubmitCalls();
    }

    private JSONObject receipt() throws Exception {
        long density = environment.getCloudDensitySubmitCalls() - densityStart;
        long lighting = environment.getCloudLightingSubmitCalls() - lightingStart;
        long reconstruct = environment.getCloudReconstructSubmitCalls() - reconstructStart;
        boolean exact = acceptedFrames > 0 && density == acceptedFrames
            && lighting == acceptedFrames && reconstruct == acceptedFrames;
        return new JSONObject().put("owner", "CLOUD_RENDER_SUBMISSION_COUNTERS")
            .put("acceptedFrames", acceptedFrames).put("densityCalls", density)
            .put("lightingCalls", lighting).put("reconstructCalls", reconstruct)
            .put("duplicateExecution", exact ? 0 : -1)
            .put("reason", exact ? "ONE_CURRENT_A_B_C_PER_ACCEPTED_FRAME"
                : "CLOUD_SUBMISSION_COUNT_MISMATCH");
    }

    private void startSegment(String id) throws Exception {
        require("NONE".equals(segment), "PROFILER_ALREADY_ACTIVE");
        segmentOwner = owner();
        segmentInputs = inputs();
        beginCounters();
        segmentStartNanos = System.nanoTime();
        String status = context.getViewer().startFilamentGpuProfiler(sampleFrames, 1);
        require(status != null && status.startsWith("CAPTURING_"), "PROFILER_START_" + status);
        segment = id;
        proofStatus = "CAPTURING_" + id;
    }

    private void stopSegment(String id) throws Exception {
        require(id.equals(segment), "PROFILER_SEGMENT_MISMATCH");
        // Called before the next frame: the runner has flushed the last accepted frame already.
        long segmentEndNanos = System.nanoTime();
        JSONObject gpu = new JSONObject(context.getViewer().stopFilamentGpuProfiler().json);
        JSONObject execution = receipt();
        require(acceptedFrames == sampleFrames, "PROOF_SAMPLE_COUNT");
        require(execution.getInt("duplicateExecution") == 0, execution.getString("reason"));
        JSONObject value = new JSONObject().put("gpuProfile", gpu)
            .put("startNanos", segmentStartNanos).put("endNanos", segmentEndNanos)
            .put("inputsBefore", segmentInputs).put("inputsAfter", inputs())
            .put("ownerBefore", segmentOwner).put("ownerAfter", owner())
            .put("executionReceipt", execution);
        proof.put(id, value);
        segment = "NONE";
        // Direct GPU Cloud buffers, outside profiler windows. Retain buffers in RAM and defer
        // PNG/file encoding until all three windows end, avoiding asymmetric I/O in the bracket.
        CountDownLatch done = new CountDownLatch(1);
        boolean issued = environment.requestCloudCompositeReadback(
            new Handler(cloudThread.getLooper()), done::countDown,
            (stage, pixels, width, height) -> images.add(
                new CloudImage(id, stage, pixels, width, height)));
        require(issued, "CLOUD_READBACK_NOT_ISSUED");
        Fence.waitAndDestroy(context.getViewer().getEngine().createFence(), Fence.Mode.FLUSH);
        require(done.await(30L, TimeUnit.SECONDS), "CLOUD_READBACK_TIMEOUT");
        require(images.size() == proof.length() * 3, "CLOUD_READBACK_STAGE_MISSING");
        value.put("cloudReadbackComplete", true);
        System.out.println("CAELION_SAME_PROCESS_STAGE=" + id + " COMPLETE frames=" + acceptedFrames);
    }

    @Override public JSONObject readback() throws Exception {
        JSONObject owner = environment == null ? new JSONObject() : owner();
        boolean measuredEffective = effective
            && owner.optBoolean("actual", false)
            && owner.optBoolean("effective", false)
            && owner.optBoolean("healthy", false)
            && owner.optBoolean("worldBaseValid", false);
        JSONObject out = new JSONObject();
        out.put("schema", "solum.device_twin.caelion_exact_occupancy/v1");
        out.put("diagnosticOnly", true);
        out.put("mechanism", densityCertificateProof
            ? "EXACT_DENSITY_CERTIFIED_ZERO" : "CAELION_P1_EXACT_OCCUPANCY");
        out.put("productionCandidate", false);
        out.put("requested", requested);
        out.put("actual", actual && owner.optBoolean("actual", false));
        out.put("effective", measuredEffective);
        out.put("healthy", measuredEffective);
        out.put("fallback", !measuredEffective);
        out.put("fallbackReason", measuredEffective ? "NONE" : fallbackReason);
        out.put("worldBaseValid", owner.optBoolean("worldBaseValid", false));
        out.put("worldBaseGeneration", owner.optLong("worldBaseGeneration", 0L));
        // Never manufacture zero when no execution evidence was collected.
        out.put("duplicateExecution", measuredReceipt.optInt("duplicateExecution", -1));
        out.put("executionReceipt", measuredReceipt);
        out.put("sameProcessProofStatus", proofStatus);
        out.put("sameProcessProof", proof);
        if (sameProcess && "COMPLETE".equals(proofStatus) && !imagesWritten) {
            for (CloudImage image : images) {
                File directory = new File(proofDir, image.segment);
                require(directory.isDirectory() || directory.mkdirs(), "PROOF_DIR_UNAVAILABLE");
                String stem = "cloud_" + image.stage + "_" + image.width + "x" + image.height;
                SolumDeviceTwinHeadlessRunner.writeFloatRgba(image.pixels,
                    image.width, image.height, new File(directory, stem + ".rgba32f"));
                SolumDeviceTwinHeadlessRunner.writeCloudPreviewPng(image.pixels,
                    image.width, image.height, new File(directory, stem + ".png"));
            }
            imagesWritten = true;
            images.clear();
        }
        out.put("owner", owner);
        return out;
    }

    @Override public void release(SolumDeviceTwinExperimentContext context) {
        try {
            if (environment != null) {
                environment.setCloudDensityCertificateProbe(false);
                environment.setCaelionCloudWorldStateEnabled(false);
            }
        } catch (Throwable ignored) { }
        if (cloudThread != null) cloudThread.quitSafely();
        images.clear();
    }

    private static void require(boolean valid, String reason) {
        if (!valid) throw new IllegalStateException("CAELION_PROOF_" + reason);
    }
}
