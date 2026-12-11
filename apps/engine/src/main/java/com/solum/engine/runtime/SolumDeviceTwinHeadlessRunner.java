package com.solum.engine.runtime;

import android.content.res.AssetManager;
import android.graphics.Bitmap;
import android.os.Debug;
import android.os.Handler;
import android.os.HandlerThread;

import com.google.android.filament.Camera;
import com.google.android.filament.Engine;
import com.google.android.filament.Fence;
import com.google.android.filament.Filament;
import com.google.android.filament.Renderer;
import com.google.android.filament.Texture;
import com.google.android.filament.View;
import com.google.android.filament.Viewport;
import com.google.android.filament.gltfio.Gltfio;
import com.google.android.filament.utils.Utils;
import com.solum.engine.environment.p63.SolumEffectiveEnvironmentState;
import com.solum.engine.environment.p63.SolumAnalyticSkyState;
import com.solum.engine.environment.p63.SolumEnvironmentController;
import com.solum.engine.environment.p63.SolumEnvironmentPackageLoader;
import com.solum.engine.environment.p63.SolumFilamentEnvironmentAdapter;
import com.solum.engine.environment.p63.SolumProjectScenePolicy;
import com.solum.engine.render.SolumFilamentFrameViewer;
import com.solum.engine.render.SolumFilamentGpuProfilerBridge;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.InputStream;
import java.lang.reflect.Method;
import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.util.Locale;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.TimeUnit;

/** App-less entry point for the full shared runtime on the physical Android GPU. */
public final class SolumDeviceTwinHeadlessRunner {
    private static final int DEFAULT_WIDTH = 1080;
    private static final int DEFAULT_HEIGHT = 2352;
    private static final float DEFAULT_SCALE = 0.58f;
    private static final int DEFAULT_WARMUP_FRAMES = 80;
    private static final int DEFAULT_MEASURED_FRAMES = 60;

    private SolumDeviceTwinHeadlessRunner() { }

    public static void main(String[] args) {
        if (args.length < 3) {
            throw new IllegalArgumentException(
                "usage: <apk> <apk-frame-context-or-NONE> <output-dir> "
                    + "[runtime-config-or-NONE]");
        }
        String apkPath = args[0];
        String contextPath = args[1];
        File outputDir = new File(args[2]);
        String runtimeConfigPath = args.length >= 4 ? args[3] : "NONE";
        SolumFrameContext requestedContext = null;
        JSONObject runtimeConfig = new JSONObject();
        Engine engine = null;
        SolumFilamentFrameViewer viewer = null;
        SolumSceneRuntimeCore core = null;
        SolumDeviceTwinExperiment experiment = null;
        SolumDeviceTwinExperimentContext experimentContext = null;
        HandlerThread readbackThread = null;
        try {
            int warmupFrames = configuredFrameCount(
                "SOLUM_DEVICE_TWIN_WARMUP_FRAMES", DEFAULT_WARMUP_FRAMES, 16, 240);
            int measuredFrames = configuredFrameCount(
                "SOLUM_DEVICE_TWIN_MEASURED_FRAMES", DEFAULT_MEASURED_FRAMES, 40, 240);
            if (!outputDir.isDirectory() && !outputDir.mkdirs()) {
                throw new IllegalStateException("device_twin_output_dir_unavailable");
            }
            File contextFile = new File(contextPath);
            if (!"NONE".equals(contextPath) && contextFile.isFile()) {
                requestedContext = SolumFrameContext.fromJson(
                    new JSONObject(readText(contextFile)));
            }
            File runtimeConfigFile = new File(runtimeConfigPath);
            if (!"NONE".equals(runtimeConfigPath)) {
                if (!runtimeConfigFile.isFile()) {
                    throw new IllegalStateException(
                        "device_twin_runtime_config_missing_" + runtimeConfigPath);
                }
                runtimeConfig = new JSONObject(readText(runtimeConfigFile));
                if (!"solum.device_twin.runtime_config/v1".equals(
                        runtimeConfig.optString("schema"))) {
                    throw new IllegalStateException("device_twin_runtime_config_schema_invalid");
                }
            }
            int width = requestedContext == null
                ? DEFAULT_WIDTH : requestedContext.viewportWidth;
            int height = requestedContext == null
                ? DEFAULT_HEIGHT : requestedContext.viewportHeight;
            AssetManager assets = apkAssets(
                apkPath, runtimeConfig.optString("assetOverlayPath", ""));
            validateAssetProbes(assets, runtimeConfig.optJSONArray("assetProbes"));
            String runnerCodeId = readBuildId(assets);
            Filament.init();
            Utils.init();
            Gltfio.init();
            engine = Engine.create(Engine.Backend.VULKAN);
            if (engine == null || engine.getBackend() != Engine.Backend.VULKAN) {
                throw new IllegalStateException("device_twin_not_vulkan");
            }
            viewer = new SolumFilamentFrameViewer(engine, width, height);
            configureReferenceView(viewer.getView(), requestedContext);
            boolean vfxDepthProbeActive = applyCurrentVfxDepthProbe(viewer.getView());
            SolumEnvironmentController controller = new SolumEnvironmentController(
                SolumEnvironmentPackageLoader.load(assets));
            controller.applyCanonicalComparisonFixtureV1();
            if (requestedContext == null) configureReferenceCamera(
                viewer.getCamera(), width, height);
            core = new SolumSceneRuntimeCore(
                assets, viewer, controller, null, null);
            core.initializeSourceClean(
                SolumSceneRuntimeCore.readAsset(
                    assets, SolumProjectScenePolicy.PROJECT_STAGE_ASSET),
                expectedStageHash(runtimeConfig),
                requestedContext);
            if (!core.applyDeterministicCalibrationPose()) {
                throw new IllegalStateException(
                    "device_twin_calibration_pose_failed_"
                        + core.getCalibrationPoseStatus());
            }

            int resourceLoadFrames = 0;
            while (viewer.getProgress() < 0.9999f && resourceLoadFrames < 120) {
                core.renderFrame(System.nanoTime(), 0.0f, width, height, null);
                engine.flushAndWait();
                resourceLoadFrames++;
            }
            if (viewer.getProgress() < 0.9999f) {
                throw new IllegalStateException(
                    "device_twin_stage_resource_load_timeout_progress_"
                        + viewer.getProgress());
            }
            if (!core.applyDeterministicCalibrationPose()) {
                throw new IllegalStateException(
                    "device_twin_calibration_pose_after_load_failed_"
                        + core.getCalibrationPoseStatus());
            }

            String candidateId = runtimeConfig.optString("candidateId", "SOURCE");
            String stageId = runtimeConfig.optString("stageId", "SOURCE");
            JSONObject scenarioConfig = runtimeConfig.optJSONObject("scenario");
            String scenarioId = scenarioConfig == null
                ? "STATIC" : scenarioConfig.optString("id", "STATIC");
            String experimentClass = runtimeConfig.optString("experimentClass", "");
            JSONObject experimentConfig = runtimeConfig.optJSONObject("experimentConfig");
            experimentContext = new SolumDeviceTwinExperimentContext(
                assets, core, candidateId, stageId, scenarioId, experimentConfig);
            if (!experimentClass.isEmpty()) {
                experiment = loadExperiment(experimentClass);
                experiment.prepare(experimentContext);
                if (runtimeConfig.optBoolean("requireExperimentEffective", true)
                        && !experiment.isEffective()) {
                    emit("DEVICE_TWIN_EXPERIMENT_PRECHECK_READBACK",
                        experiment.readback().toString());
                    throw new IllegalStateException(
                        "device_twin_experiment_not_effective_" + experimentClass);
                }
            }

            int warmupPresented = 0;
            int sequenceFrame = 0;
            for (int index = 0; index < warmupFrames; index++) {
                SolumSceneRuntimeCore.FrameResult frame = renderExperimentFrame(
                    core, experiment, experimentContext, runtimeConfig,
                    SolumDeviceTwinExperiment.Phase.WARMUP,
                    index, sequenceFrame++, width, height, outputDir, null);
                if (frame.presented) warmupPresented++;
                engine.flushAndWait();
            }
            SolumFrameContext actualContext = core.captureFrameContext(
                runnerCodeId,
                requestedContext == null
                    ? "SOURCE_CLEAN_CANONICAL_HEADLESS_BOOTSTRAP"
                    : requestedContext.fixtureId,
                requestedContext == null ? DEFAULT_SCALE : requestedContext.renderScaleX,
                System.nanoTime());
            String requestedHash = requestedContext == null
                ? actualContext.contextHash() : requestedContext.contextHash();
            String actualHash = actualContext.contextHash();
            String roundTripHash = SolumFrameContext.fromJson(
                actualContext.toJson()).contextHash();
            if (!actualHash.equals(roundTripHash)) {
                throw new IllegalStateException(
                    "device_twin_frame_context_round_trip_mismatch");
            }
            boolean frameContextMatch = requestedHash.equals(actualHash);
            String frameContextMismatch = requestedContext == null
                ? "NONE_BOOTSTRAP_CONTEXT"
                : frameContextMatch ? "NONE"
                    : firstMismatch("$", requestedContext.parityInputs(),
                        actualContext.parityInputs());
            boolean lightingStateMatch = requestedContext == null
                || "NONE".equals(firstReadbackMismatch("$.lightingStateReadback",
                    requestedContext.lightingState, actualContext.lightingState));
            String lightingStateMismatch = requestedContext == null
                ? "NONE_BOOTSTRAP_CONTEXT"
                : firstReadbackMismatch("$.lightingStateReadback",
                    requestedContext.lightingState, actualContext.lightingState);
            writeText(new File(outputDir, "termux_frame_context_readback.json"),
                actualContext.toJson().toString(2) + "\n");

            String profilerStart = viewer.startFilamentGpuProfiler(measuredFrames, 1);
            long cpuStart = System.nanoTime();
            int measuredPresented = 0;
            for (int index = 0; index < measuredFrames; index++) {
                SolumSceneRuntimeCore.FrameResult frame = renderExperimentFrame(
                    core, experiment, experimentContext, runtimeConfig,
                    SolumDeviceTwinExperiment.Phase.MEASURED,
                    index, sequenceFrame++, width, height, outputDir, null);
                if (frame.presented) measuredPresented++;
                engine.flushAndWait();
            }
            long cpuEnd = System.nanoTime();
            SolumFilamentGpuProfilerBridge.Snapshot gpu =
                viewer.stopFilamentGpuProfiler();

            ByteBuffer pixels = ByteBuffer.allocateDirect(width * height * 4)
                .order(ByteOrder.nativeOrder());
            CountDownLatch readbackComplete = new CountDownLatch(1);
            readbackThread = new HandlerThread("SolumDeviceTwinReadback");
            readbackThread.start();
            Handler readbackHandler = new Handler(readbackThread.getLooper());
            Texture.PixelBufferDescriptor descriptor =
                new Texture.PixelBufferDescriptor(
                    pixels, Texture.Format.RGBA, Texture.Type.UBYTE,
                    1, 0, 0, 0,
                    readbackHandler,
                    readbackComplete::countDown);
            SolumSceneRuntimeCore.FrameResult readbackFrame = renderExperimentFrame(
                core, experiment, experimentContext, runtimeConfig,
                SolumDeviceTwinExperiment.Phase.READBACK,
                0, sequenceFrame++, width, height, outputDir,
                new SolumSceneRuntimeCore.FrameHooks() {
                    @Override public void afterMain(
                            Renderer renderer,
                            com.solum.engine.environment.p63.SolumEnvironmentState state) {
                        renderer.readPixels(0, 0, width, height, descriptor);
                    }
                });
            if (!readbackFrame.presented) {
                throw new IllegalStateException("device_twin_readback_frame_rejected");
            }
            Fence fence = engine.createFence();
            Fence.FenceStatus fenceStatus = Fence.waitAndDestroy(
                fence, Fence.Mode.FLUSH);
            if (!readbackComplete.await(30L, TimeUnit.SECONDS)) {
                throw new IllegalStateException("device_twin_readback_callback_timeout");
            }
            SolumFilamentEnvironmentAdapter environment = core.getEnvironmentAdapter();
            CountDownLatch cloudReadbackComplete = new CountDownLatch(1);
            boolean cloudReadbackRequested = environment.requestCloudCompositeReadback(
                readbackHandler, cloudReadbackComplete::countDown,
                (stage, cloudPixels, cloudWidth, cloudHeight) -> {
                    String stem = "cloud_" + stage + "_"
                        + cloudWidth + "x" + cloudHeight;
                    writeFloatRgba(cloudPixels, cloudWidth, cloudHeight,
                        new File(outputDir, stem + ".rgba32f"));
                    writeCloudPreviewPng(cloudPixels, cloudWidth, cloudHeight,
                        new File(outputDir, stem + ".png"));
                });
            boolean cloudReadbackCompleted = false;
            String cloudReadbackFence = "NOT_REQUESTED";
            if (cloudReadbackRequested) {
                Fence cloudFence = engine.createFence();
                cloudReadbackFence = Fence.waitAndDestroy(
                    cloudFence, Fence.Mode.FLUSH).name();
                cloudReadbackCompleted = cloudReadbackComplete.await(
                    30L, TimeUnit.SECONDS);
            }
            ReadbackStats readback = scanReadback(pixels, width, height);
            File png = new File(outputDir, "termux_full_scene_source.png");
            writePng(pixels, width, height, png);

            SolumAnalyticSkyState sky = core.getController().getState().analyticSky;
            JSONObject result = new JSONObject();
            result.put("schema", "solum.device_twin.termux_full_scene/v2");
            result.put("termuxRealMali", true);
            result.put("backend", engine.getBackend().name());
            result.put("vfxCurrentSceneDepthProbe", vfxDepthProbeActive);
            result.put("candidateId", runtimeConfig.optString("candidateId", "SOURCE"));
            result.put("stageId", runtimeConfig.optString("stageId", "SOURCE"));
            result.put("declaredVariable",
                runtimeConfig.optString("declaredVariable", "NONE"));
            result.put("overlayReceiptHash",
                runtimeConfig.optString("overlayReceiptHash", "NONE"));
            result.put("javaOverlayActive",
                runtimeConfig.optBoolean("javaOverlayActive", false));
            result.put("assetOverlayActive",
                runtimeConfig.optBoolean("assetOverlayActive", false));
            result.put("nativeOverlayActive",
                runtimeConfig.optBoolean("nativeOverlayActive", false));
            result.put("stageAssetExpectedSha256", expectedStageHash(runtimeConfig));
            JSONObject assetExperimentConfig = runtimeConfig.optJSONObject("experimentConfig");
            result.put("staticPreparedPoseAssetOracle", assetExperimentConfig != null
                && assetExperimentConfig.optBoolean("staticPreparedPoseAsset", false));
            result.put("exactVertexIndexReuseAssetOracle", assetExperimentConfig != null
                && assetExperimentConfig.optBoolean("exactVertexIndexReuseAsset", false));
            result.put("scenario", runtimeConfig.optJSONObject("scenario") == null
                ? new JSONObject().put("id", "STATIC")
                : runtimeConfig.optJSONObject("scenario"));
            result.put("experimentClass",
                runtimeConfig.optString("experimentClass", "NONE"));
            result.put("experimentEffective", experiment == null || experiment.isEffective());
            JSONObject experimentReadback = experiment == null
                ? new JSONObject()
                    .put("owner", "SOURCE")
                    .put("requested", false)
                    .put("actual", false)
                    .put("effective", false)
                    .put("fallback", false)
                    .put("fallbackReason", "NONE")
                    .put("actionTaken", "SOURCE_RENDER")
                : experiment.readback();
            result.put("experimentReadback", experimentReadback);
            result.put("sharedRuntimeId", SolumSceneRuntimeCore.RUNTIME_ID);
            result.put("sharedRuntimeStatus", core.getStatus());
            result.put("sharedOwnership", core.ownershipReadback());
            result.put("sharedLightingStatus", core.getLightingStatus());
            result.put("environmentOutputStatus", core.getEnvironmentOutputStatus());
            result.put("requestedFrameContextHash", requestedHash);
            result.put("termuxFrameContextHash", actualHash);
            result.put("frameContextRoundTrip", true);
            result.put("frameContextMatch", frameContextMatch);
            result.put("frameContextMismatch", frameContextMismatch);
            result.put("lightingStateMatch", lightingStateMatch);
            result.put("lightingStateMismatch", lightingStateMismatch);
            result.put("codeId", actualContext.codeId);
            result.put("requestedCodeId", requestedContext == null
                ? actualContext.codeId : requestedContext.codeId);
            result.put("sameCode", requestedContext == null
                || actualContext.codeId.equals(requestedContext.codeId));
            result.put("sameAssets", requestedContext == null
                || requestedContext.assetHashes.toString()
                    .equals(core.getAssetHashes().toString()));
            result.put("stageKind", environment.getStageKind());
            result.put("stageBound", environment.isStageBound());
            result.put("stageRenderables", environment.getStageRenderableCount());
            result.put("sceneEntities", viewer.getScene().getEntityCount());
            result.put("sceneRenderables", viewer.getScene().getRenderableCount());
            result.put("frustumCullingEnabled", viewer.getView().isFrustumCullingEnabled());
            result.put("vegetationInstances",
                core.getVegetation().getInstanceCount()
                    + core.getVegetation().getFlowerInstanceCount());
            result.put("vegetationGroups",
                core.getVegetation().getGrassRenderGroupCount()
                    + core.getVegetation().getFlowerRenderGroupCount());
            result.put("cloudDensitySubmitCalls", environment.getCloudDensitySubmitCalls());
            result.put("cloudLightingSubmitCalls", environment.getCloudLightingSubmitCalls());
            result.put("cloudReconstructSubmitCalls", environment.getCloudReconstructSubmitCalls());
            result.put("cloudReadbackRequested", cloudReadbackRequested);
            result.put("cloudReadbackCompleted", cloudReadbackCompleted);
            result.put("cloudReadbackFence", cloudReadbackFence);
            result.put("cloudActiveRenderer", sky.activeRenderer);
            result.put("cloudSource", sky.cloudSource);
            result.put("cloudProductionPath", sky.cloudProductionPath);
            result.put("cloudCompositeStatus", sky.cloudCompositeStatus);
            result.put("cloudPassReadbackVerdict", sky.cloudPassReadbackVerdict);
            result.put("cloudDensityReadbackMetrics", sky.cloudDensityReadbackMetrics);
            result.put("cloudLightingReadbackMetrics", sky.cloudLightingReadbackMetrics);
            result.put("cloudTemporalReadbackMetrics", sky.cloudTemporalReadbackMetrics);
            result.put("cloudCompositeAlphaMin", sky.cloudCompositeAlphaMin);
            result.put("cloudCompositeAlphaMean", sky.cloudCompositeAlphaMean);
            result.put("cloudCompositeAlphaMax", sky.cloudCompositeAlphaMax);
            result.put("cloudCompositeOccupiedFraction",
                sky.cloudCompositeOccupiedFraction);
            result.put("cloudCompositeRgbMean", sky.cloudCompositeRgbMean);
            result.put("cloudCompositeRgbMax", sky.cloudCompositeRgbMax);
            result.put("warmupPresentedFrames", warmupPresented);
            result.put("warmupRequestedFrames", warmupFrames);
            result.put("resourceLoadFrames", resourceLoadFrames);
            result.put("stageLoadProgress", viewer.getProgress());
            result.put("measuredPresentedFrames", measuredPresented);
            result.put("measuredRequestedFrames", measuredFrames);
            result.put("cpuSubmitTotalMs", (cpuEnd - cpuStart) / 1_000_000.0);
            result.put("fpsEquivalent", measuredPresented * 1.0e9
                / Math.max(1L, cpuEnd - cpuStart));
            result.put("pssKb", Debug.getPss());
            Runtime runtime = Runtime.getRuntime();
            result.put("javaHeapUsedBytes",
                Math.max(0L, runtime.totalMemory() - runtime.freeMemory()));
            result.put("nativeHeapBytes", Debug.getNativeHeapAllocatedSize());
            result.put("gpuProfilerStart", profilerStart);
            result.put("gpuStatus", gpu.status);
            JSONObject gpuProfile = gpu.json == null || gpu.json.isEmpty()
                ? null : new JSONObject(gpu.json);
            result.put("gpuProfile", gpuProfile == null ? JSONObject.NULL : gpuProfile);
            result.put("readbackFence", fenceStatus.name());
            result.put("readbackCallbackCompleted", true);
            result.put("readbackPixels", readback.pixelCount);
            result.put("readbackNonZeroRgbPixels", readback.nonZeroRgbPixels);
            result.put("readbackNonZeroAlphaPixels", readback.nonZeroAlphaPixels);
            result.put("readbackMaxRgb", readback.maxRgb);
            result.put("readbackMaxAlpha", readback.maxAlpha);
            result.put("pngPath", png.getAbsolutePath());
            result.put("pngBytes", png.length());
            boolean cloudDensityGpu = gpuProfileHasView(
                gpuProfile, "SOLUM_P63_10_CloudDensityTrace");
            boolean cloudCompositeGpu = gpuProfileHasView(
                gpuProfile, "SOLUM_P63_10_CloudComposite");
            boolean cloudReconstructGpu = gpuProfileHasView(
                gpuProfile, "SOLUM_P63_10_CloudMotionDepthReconstruct");
            result.put("cloudDensityGpuViewObserved", cloudDensityGpu);
            result.put("cloudCompositeGpuViewObserved", cloudCompositeGpu);
            result.put("cloudReconstructGpuViewObserved", cloudReconstructGpu);
            boolean sourceCloudExecutionObserved =
                cloudDensityGpu && cloudCompositeGpu && cloudReconstructGpu;
            boolean verifiedCompleteCloudSnapshotReuse =
                "solum.device_twin.r27_cloud_frequency_basis/v1".equals(
                    experimentReadback.optString("schema"))
                && experimentReadback.optBoolean("requested", false)
                && experimentReadback.optBoolean("actual", false)
                && experimentReadback.optBoolean("effective", false)
                && experimentReadback.optBoolean("healthy", false)
                && !experimentReadback.optBoolean("fallback", true)
                && experimentReadback.optInt("measuredFrames", 0) > 0
                && experimentReadback.optInt("reuseFrames", 0) > 0
                && experimentReadback.optInt("staleCameraFrames", -1) == 0;
            boolean cloudPresentationComplete = sourceCloudExecutionObserved
                || verifiedCompleteCloudSnapshotReuse;
            result.put("sourceCloudExecutionObserved", sourceCloudExecutionObserved);
            result.put("verifiedCompleteCloudSnapshotReuse",
                verifiedCompleteCloudSnapshotReuse);
            result.put("cloudPresentationComplete", cloudPresentationComplete);
            result.put("cloudPresentationCompletenessOwner",
                sourceCloudExecutionObserved
                    ? "CURRENT_GPU_VIEWS"
                    : verifiedCompleteCloudSnapshotReuse
                        ? "VERIFIED_COMPLETE_SNAPSHOT_REUSE"
                        : "NONE_FAIL_CLOSED");
            boolean cloudPresentationBindingActive =
                environment.hasSharedCloudTransmittance();
            boolean udsCloudPathActive = sky.analyticClouds
                && sky.usingVolumetricClouds
                && !sky.cloudSource.startsWith("DISABLED_")
                && sky.cloudCompositeStatus.startsWith("CLOUD_VOLUME_V3_")
                && cloudPresentationBindingActive;
            boolean cloudsPresent = sourceCloudExecutionObserved
                && cloudReadbackCompleted
                && sky.cloudPassReadbackVerdict.startsWith(
                    "STAGES_A_B_C_NONZERO_FINITE")
                && sky.cloudCompositeOccupiedFraction > 0.0f
                && sky.cloudCompositeAlphaMax > 0.0f
                && udsCloudPathActive;
            result.put("udsCloudPathActive", udsCloudPathActive);
            result.put("cloudPresentationBindingActive",
                cloudPresentationBindingActive);
            result.put("cloudsPresent", cloudsPresent);
            boolean fullScene = environment.isStageBound()
                && core.getVegetation().getInstanceCount() == 21_207
                && core.getVegetation().getFlowerInstanceCount() == 5_512
                && cloudPresentationComplete
                && cloudsPresent
                && readback.nonZeroRgbPixels > 0L;
            boolean sourceImageReferenceValid = fullScene
                && frameContextMatch && lightingStateMatch
                && png.isFile() && png.length() > 0L;
            result.put("fullSceneTermux", fullScene);
            result.put("sourceImageReferenceValid", sourceImageReferenceValid);
            result.put("status", fullScene
                ? "PASS_FULL_SOURCE_CLEAN_SHARED_RUNTIME"
                : "FAIL_FULL_SCENE_INCOMPLETE");
            writeText(new File(outputDir, "termux_full_scene_metrics.json"),
                result.toString(2) + "\n");
            emit("TERMUX_FRAME_CONTEXT_HASH", actualHash);
            emit("FRAME_CONTEXT_MATCH", frameContextMatch);
            emit("FRAME_CONTEXT_MISMATCH", frameContextMismatch);
            emit("FULL_SCENE_TERMUX", fullScene);
            emit("CLOUDS_PRESENT", cloudsPresent);
            emit("UDS_CLOUD_PATH_ACTIVE", udsCloudPathActive);
            emit("SOURCE_IMAGE_REFERENCE_VALID", sourceImageReferenceValid);
            emit("GPU_STATUS", gpu.status);
            emit("PNG", png.getAbsolutePath());
        } catch (Throwable error) {
            emit("DEVICE_TWIN_STATUS", "FAIL");
            emit("FAIL_CLASS", error.getClass().getName());
            emit("FAIL_MESSAGE", error.getMessage());
            error.printStackTrace(System.out);
            System.exit(73);
        } finally {
            try {
                if (readbackThread != null) {
                    readbackThread.quitSafely();
                    readbackThread.join(2000L);
                }
                if (experiment != null && experimentContext != null) {
                    experiment.release(experimentContext);
                }
                if (core != null) core.release();
                if (viewer != null) viewer.destroy();
            } catch (Throwable cleanup) {
                emit("CLEANUP_ERROR", cleanup.getClass().getSimpleName());
            }
        }
    }

    private static AssetManager apkAssets(String apkPath, String assetOverlayPath)
            throws Exception {
        AssetManager assets = AssetManager.class.getDeclaredConstructor().newInstance();
        Method addAssetPath = AssetManager.class.getMethod("addAssetPath", String.class);
        int cookie = (Integer)addAssetPath.invoke(assets, apkPath);
        if (cookie == 0) throw new IllegalStateException("device_twin_apk_asset_path_failed");
        if (assetOverlayPath != null && !assetOverlayPath.isEmpty()) {
            File overlay = new File(assetOverlayPath);
            if (!overlay.isFile()) {
                throw new IllegalStateException(
                    "device_twin_asset_overlay_missing_" + assetOverlayPath);
            }
            int overlayCookie = (Integer)addAssetPath.invoke(assets, overlay.getAbsolutePath());
            if (overlayCookie == 0) {
                throw new IllegalStateException("device_twin_asset_overlay_add_failed");
            }
        }
        return assets;
    }

    // Headless-only asset oracle. Production SOURCE hash validation remains unchanged.
    // A prepared snapshot is valid only at the explicitly calibrated animation0/time0.
    private static String expectedStageHash(JSONObject config) throws Exception {
        JSONObject experiment = config.optJSONObject("experimentConfig");
        if (experiment == null || !(experiment.optBoolean("staticPreparedPoseAsset", false)
                || experiment.optBoolean("exactVertexIndexReuseAsset", false))) {
            return SolumProjectScenePolicy.PROJECT_STAGE_SHA256;
        }
        JSONObject scenario = config.optJSONObject("scenario");
        if (!config.optBoolean("assetOverlayActive", false)
                || "SOURCE".equals(config.optString("candidateId", "SOURCE"))
                || scenario == null || !"STATIC".equals(scenario.optString("id"))
                || scenario.optDouble("deltaSeconds", Double.NaN) != 0.0
                || !SolumProjectScenePolicy.PROJECT_STAGE_SHA256.equals(
                    experiment.optString("sourceStageSha256"))) {
            throw new IllegalStateException("prepared_pose_oracle_requires_static_verified_source");
        }
        JSONArray probes = config.optJSONArray("assetProbes");
        String expected = "";
        if (probes != null) for (int i = 0; i < probes.length(); i++) {
            JSONObject probe = probes.getJSONObject(i);
            if (SolumProjectScenePolicy.PROJECT_STAGE_ASSET.equals(probe.optString("path"))) {
                if (!expected.isEmpty()) throw new IllegalStateException("prepared_pose_duplicate_stage");
                expected = probe.optString("sha256", "");
            }
        }
        if (!expected.matches("[0-9a-f]{64}")) {
            throw new IllegalStateException("prepared_pose_expected_asset_hash_missing");
        }
        // validateAssetProbes already verified these exact bytes; core validates again.
        return expected;
    }

    private static void validateAssetProbes(AssetManager assets, JSONArray probes)
            throws Exception {
        if (probes == null) return;
        for (int index = 0; index < probes.length(); index++) {
            JSONObject probe = probes.optJSONObject(index);
            if (probe == null) {
                throw new IllegalStateException(
                    "device_twin_asset_probe_invalid_" + index);
            }
            String path = probe.optString("path", "");
            String expected = probe.optString("sha256", "");
            if (path.isEmpty() || expected.isEmpty()) {
                throw new IllegalStateException(
                    "device_twin_asset_probe_contract_missing_" + index);
            }
            // Asset validation must stay bounded even for large source scene packages.
            MessageDigest digest = MessageDigest.getInstance("SHA-256");
            try (InputStream input = assets.open(path)) {
                byte[] buffer = new byte[8192];
                int count;
                while ((count = input.read(buffer)) >= 0) digest.update(buffer, 0, count);
            }
            StringBuilder encoded = new StringBuilder(64);
            for (byte item : digest.digest()) {
                encoded.append(String.format(Locale.US, "%02x", item & 0xff));
            }
            String actual = encoded.toString();
            if (!expected.equals(actual)) {
                throw new IllegalStateException(
                    "device_twin_asset_probe_mismatch_" + path
                        + "_expected_" + expected + "_actual_" + actual);
            }
        }
    }

    private static SolumDeviceTwinExperiment loadExperiment(String className)
            throws Exception {
        Class<?> type = Class.forName(className);
        Object candidate = type.getDeclaredConstructor().newInstance();
        if (!(candidate instanceof SolumDeviceTwinExperiment)) {
            throw new IllegalStateException(
                "device_twin_experiment_contract_invalid_" + className);
        }
        return (SolumDeviceTwinExperiment)candidate;
    }

    private static SolumSceneRuntimeCore.FrameResult renderExperimentFrame(
            SolumSceneRuntimeCore core,
            SolumDeviceTwinExperiment experiment,
            SolumDeviceTwinExperimentContext experimentContext,
            JSONObject runtimeConfig,
            SolumDeviceTwinExperiment.Phase phase,
            int phaseFrameIndex,
            int sequenceFrameIndex,
            int width,
            int height,
            File outputDir,
            SolumSceneRuntimeCore.FrameHooks hooks) throws Exception {
        experimentContext.setFrameState(phase, phaseFrameIndex, sequenceFrameIndex);
        applyScenario(core, runtimeConfig.optJSONObject("scenario"), sequenceFrameIndex);
        if (experiment != null) {
            experiment.beforeFrame(experimentContext, phase, phaseFrameIndex);
        }
        String captureLabel = experimentContext.consumeFrameCaptureRequest();
        if (captureLabel != null && hooks != null) {
            throw new IllegalStateException("device_twin_capture_hook_collision");
        }
        StageFrameCapture capture = captureLabel == null ? null
            : new StageFrameCapture(width, height);
        SolumSceneRuntimeCore.FrameHooks effectiveHooks = hooks;
        if (capture != null) {
            effectiveHooks = new SolumSceneRuntimeCore.FrameHooks() {
                @Override public void afterMain(
                        Renderer renderer,
                        com.solum.engine.environment.p63.SolumEnvironmentState state) {
                    capture.request(renderer);
                }
            };
        }
        JSONObject scenario = runtimeConfig.optJSONObject("scenario");
        float deltaSeconds = scenario == null ? 0.0f
            : finiteFloat(scenario.optDouble("deltaSeconds", 0.0), 0.0f);
        SolumSceneRuntimeCore.FrameResult result = core.renderFrame(
            System.nanoTime(), deltaSeconds, width, height, effectiveHooks);
        if (capture != null) {
            capture.finish(core.getViewer().getEngine(), result.presented,
                new File(outputDir, "stage_" + captureLabel + ".png"));
        }
        if (experiment != null) {
            experiment.afterFrame(experimentContext, phase, phaseFrameIndex, result);
        }
        return result;
    }

    /** One bounded diagnostic capture; never participates in rendering policy or timing. */
    private static final class StageFrameCapture {
        private final int width;
        private final int height;
        private final ByteBuffer pixels;
        private final CountDownLatch complete = new CountDownLatch(1);
        private final HandlerThread thread = new HandlerThread("SolumDeviceTwinStageCapture");
        private boolean requested;

        StageFrameCapture(int width, int height) {
            this.width = width;
            this.height = height;
            pixels = ByteBuffer.allocateDirect(width * height * 4).order(ByteOrder.nativeOrder());
            thread.start();
        }

        void request(Renderer renderer) {
            if (requested) throw new IllegalStateException("device_twin_capture_duplicate_readback");
            requested = true;
            Handler handler = new Handler(thread.getLooper());
            Texture.PixelBufferDescriptor descriptor = new Texture.PixelBufferDescriptor(
                pixels, Texture.Format.RGBA, Texture.Type.UBYTE,
                1, 0, 0, 0, handler, complete::countDown);
            renderer.readPixels(0, 0, width, height, descriptor);
        }

        void finish(Engine engine, boolean presented, File output) throws Exception {
            try {
                if (!presented || !requested) {
                    throw new IllegalStateException("device_twin_capture_frame_not_presented");
                }
                Fence fence = engine.createFence();
                Fence.waitAndDestroy(fence, Fence.Mode.FLUSH);
                if (!complete.await(30L, TimeUnit.SECONDS)) {
                    throw new IllegalStateException("device_twin_stage_capture_timeout");
                }
                writePng(pixels, width, height, output);
            } finally {
                thread.quitSafely();
            }
        }
    }

    private static void applyScenario(
            SolumSceneRuntimeCore core, JSONObject scenario, int sequenceFrameIndex) {
        String id = scenario == null ? "STATIC" : scenario.optString("id", "STATIC");
        if ("STATIC".equals(id) || "EXPERIMENT".equals(id)) return;
        if (!"CAMERA_ORBIT".equals(id)) {
            throw new IllegalStateException("device_twin_scenario_unsupported_" + id);
        }
        double centerX = finiteDouble(scenario.optDouble("centerX", 0.0), 0.0);
        double centerY = finiteDouble(scenario.optDouble("centerY", 1.2), 1.2);
        double centerZ = finiteDouble(scenario.optDouble("centerZ", -2.0), -2.0);
        double eyeY = finiteDouble(scenario.optDouble("eyeY", 6.5), 6.5);
        double radius = Math.max(0.1,
            finiteDouble(scenario.optDouble("radius", 40.0), 40.0));
        double startDegrees = finiteDouble(
            scenario.optDouble("startDegrees", 0.0), 0.0);
        double degreesPerFrame = finiteDouble(
            scenario.optDouble("degreesPerFrame", 0.35), 0.35);
        double radians = Math.toRadians(
            startDegrees + degreesPerFrame * Math.max(0, sequenceFrameIndex));
        double eyeX = centerX + Math.sin(radians) * radius;
        double eyeZ = centerZ + Math.cos(radians) * radius;
        core.getViewer().getCamera().lookAt(
            eyeX, eyeY, eyeZ, centerX, centerY, centerZ, 0.0, 1.0, 0.0);
    }

    private static byte[] readAssetBytes(AssetManager assets, String path) throws Exception {
        try (InputStream input = assets.open(path);
             ByteArrayOutputStream output = new ByteArrayOutputStream()) {
            byte[] buffer = new byte[8192];
            int count;
            while ((count = input.read(buffer)) >= 0) output.write(buffer, 0, count);
            return output.toByteArray();
        }
    }

    private static String sha256(byte[] value) throws Exception {
        byte[] digest = MessageDigest.getInstance("SHA-256").digest(value);
        StringBuilder out = new StringBuilder(64);
        for (byte item : digest) {
            out.append(String.format(Locale.US, "%02x", item & 0xff));
        }
        return out.toString();
    }

    private static float finiteFloat(double value, float fallback) {
        return Double.isFinite(value) ? (float)value : fallback;
    }

    private static double finiteDouble(double value, double fallback) {
        return Double.isFinite(value) ? value : fallback;
    }

    private static void configureReferenceView(View view, SolumFrameContext context) {
        if (context != null) return;
        view.setViewport(new Viewport(0, 0, DEFAULT_WIDTH, DEFAULT_HEIGHT));
        View.DynamicResolutionOptions dynamic = view.getDynamicResolutionOptions();
        dynamic.enabled = true;
        dynamic.minScale = DEFAULT_SCALE;
        dynamic.maxScale = DEFAULT_SCALE;
        dynamic.homogeneousScaling = true;
        view.setDynamicResolutionOptions(dynamic);
        // A readable headless swap chain is single-sampled. Requesting MSAA here makes
        // Filament schedule a 1x -> 1x resolve and fail its native precondition before the
        // first useful frame. The last authoritative SOURCE_CLEAN APK FrameContext also reads
        // back sampleCount=1 / antiAliasing=NONE; an exported FrameContext still overrides
        // these bootstrap values through SolumFrameContext.apply().
        view.setSampleCount(1);
        view.setAntiAliasing(View.AntiAliasing.NONE);
        view.setPostProcessingEnabled(true);
    }

    /** Bounded hardware gate for the imported material's typed FULL_RES_CURRENT_STRUCTURE need.
     * This proof knob is deliberately absent in normal Activity startup and fails if the
     * matching opt-in View API is not actually resident in the Java/native overlay. */
    private static boolean applyCurrentVfxDepthProbe(View view) {
        String requested = System.getenv("SOLUM_VFX_SCENE_DEPTH_PROBE");
        if (requested == null || "0".equals(requested)) return false;
        if (!"1".equals(requested)) {
            throw new IllegalArgumentException("vfx_depth_probe_request_invalid_" + requested);
        }
        try {
            Method setter = view.getClass().getMethod("setSolumVfxSceneDepthEnabled", boolean.class);
            Method getter = view.getClass().getMethod("isSolumVfxSceneDepthEnabled");
            setter.invoke(view, true);
            if (!Boolean.TRUE.equals(getter.invoke(view))) {
                throw new IllegalStateException("vfx_current_scene_depth_not_effective");
            }
            return true;
        } catch (ReflectiveOperationException error) {
            throw new IllegalStateException("vfx_current_scene_depth_view_api_missing", error);
        }
    }

    private static void configureReferenceCamera(Camera camera, int width, int height) {
        camera.setProjection(45.0, (double)width / Math.max(1, height),
            0.05, 1000.0, Camera.Fov.VERTICAL);
        camera.lookAt(0.0, 6.5, 38.0, 0.0, 1.2, -2.0, 0.0, 1.0, 0.0);
        camera.setExposure(1.0f);
    }

    private static String readBuildId(AssetManager assets) {
        try {
            return new JSONObject(readAssetText(assets, "solum_build_identity.json"))
                .optString("buildId", "UNKNOWN");
        } catch (Throwable ignored) {
            return "UNKNOWN";
        }
    }

    private static String readAssetText(AssetManager assets, String path) throws Exception {
        try (InputStream input = assets.open(path);
             ByteArrayOutputStream output = new ByteArrayOutputStream()) {
            byte[] buffer = new byte[8192];
            int count;
            while ((count = input.read(buffer)) >= 0) output.write(buffer, 0, count);
            return new String(output.toByteArray(), StandardCharsets.UTF_8);
        }
    }

    private static String readText(File file) throws Exception {
        try (InputStream input = new FileInputStream(file);
             ByteArrayOutputStream output = new ByteArrayOutputStream()) {
            byte[] buffer = new byte[8192];
            int count;
            while ((count = input.read(buffer)) >= 0) output.write(buffer, 0, count);
            return new String(output.toByteArray(), StandardCharsets.UTF_8);
        }
    }

    private static void writeText(File file, String value) throws Exception {
        try (FileOutputStream output = new FileOutputStream(file, false)) {
            output.write(value.getBytes(StandardCharsets.UTF_8));
        }
    }

    private static void writePng(
            ByteBuffer rgba, int width, int height, File output) throws Exception {
        rgba.rewind();
        int[] argb = new int[width * height];
        // Android readable headless swapchains already return rows in the same top-left order
        // used by Bitmap and by the production debug capture. Flipping here inverted only the
        // Termux oracle image while its camera matrices were otherwise identical.
        for (int sourceY = 0; sourceY < height; sourceY++) {
            int targetY = sourceY;
            for (int x = 0; x < width; x++) {
                int red = rgba.get() & 0xff;
                int green = rgba.get() & 0xff;
                int blue = rgba.get() & 0xff;
                int alpha = rgba.get() & 0xff;
                argb[targetY * width + x] = alpha << 24 | red << 16 | green << 8 | blue;
            }
        }
        Bitmap bitmap = Bitmap.createBitmap(argb, width, height, Bitmap.Config.ARGB_8888);
        try (FileOutputStream stream = new FileOutputStream(output, false)) {
            if (!bitmap.compress(Bitmap.CompressFormat.PNG, 100, stream)) {
                throw new IllegalStateException("device_twin_png_write_failed");
            }
        }
        bitmap.recycle();
    }

    static void writeFloatRgba(
            ByteBuffer rgba, int width, int height, File output) throws Exception {
        int byteCount = Math.multiplyExact(
            Math.multiplyExact(width, height), 4 * Float.BYTES);
        ByteBuffer source = rgba.asReadOnlyBuffer().order(ByteOrder.nativeOrder());
        source.position(0);
        source.limit(byteCount);
        try (FileOutputStream stream = new FileOutputStream(output, false)) {
            while (source.hasRemaining()) stream.getChannel().write(source);
        }
    }

    /**
     * QA-only visualization of premultiplied linear Cloud RGBA over a fixed neutral sky.
     * SOURCE and candidate use the identical transform; production composition is untouched.
     */
    static void writeCloudPreviewPng(
            ByteBuffer rgba, int width, int height, File output) throws Exception {
        ByteBuffer source = rgba.asReadOnlyBuffer().order(ByteOrder.nativeOrder());
        int[] argb = new int[Math.multiplyExact(width, height)];
        final float backgroundR = 0.08f;
        final float backgroundG = 0.18f;
        final float backgroundB = 0.36f;
        for (int pixel = 0; pixel < argb.length; pixel++) {
            int base = pixel * 4 * Float.BYTES;
            float alpha = clamp01(source.getFloat(base + 3 * Float.BYTES));
            float red = Math.max(0.0f, source.getFloat(base))
                + backgroundR * (1.0f - alpha);
            float green = Math.max(0.0f, source.getFloat(base + Float.BYTES))
                + backgroundG * (1.0f - alpha);
            float blue = Math.max(0.0f, source.getFloat(base + 2 * Float.BYTES))
                + backgroundB * (1.0f - alpha);
            int r = Math.round(255.0f * linearToSrgb(red));
            int g = Math.round(255.0f * linearToSrgb(green));
            int b = Math.round(255.0f * linearToSrgb(blue));
            argb[pixel] = 0xff000000 | r << 16 | g << 8 | b;
        }
        Bitmap bitmap = Bitmap.createBitmap(argb, width, height, Bitmap.Config.ARGB_8888);
        try (FileOutputStream stream = new FileOutputStream(output, false)) {
            if (!bitmap.compress(Bitmap.CompressFormat.PNG, 100, stream)) {
                throw new IllegalStateException("device_twin_cloud_png_write_failed");
            }
        }
        bitmap.recycle();
    }

    private static float clamp01(float value) {
        if (!Float.isFinite(value)) return 0.0f;
        return Math.max(0.0f, Math.min(1.0f, value));
    }

    private static float linearToSrgb(float value) {
        float mapped = clamp01(value / (1.0f + value));
        return mapped <= 0.0031308f
            ? mapped * 12.92f
            : 1.055f * (float)Math.pow(mapped, 1.0f / 2.4f) - 0.055f;
    }

    private static ReadbackStats scanReadback(ByteBuffer rgba, int width, int height) {
        ByteBuffer source = rgba.asReadOnlyBuffer();
        source.rewind();
        long nonZeroRgb = 0L;
        long nonZeroAlpha = 0L;
        int maxRgb = 0;
        int maxAlpha = 0;
        int count = Math.max(0, width) * Math.max(0, height);
        for (int index = 0; index < count && source.remaining() >= 4; index++) {
            int red = source.get() & 0xff;
            int green = source.get() & 0xff;
            int blue = source.get() & 0xff;
            int alpha = source.get() & 0xff;
            if ((red | green | blue) != 0) nonZeroRgb++;
            if (alpha != 0) nonZeroAlpha++;
            maxRgb = Math.max(maxRgb, Math.max(red, Math.max(green, blue)));
            maxAlpha = Math.max(maxAlpha, alpha);
        }
        return new ReadbackStats(count, nonZeroRgb, nonZeroAlpha, maxRgb, maxAlpha);
    }

    private static boolean gpuProfileHasView(JSONObject profile, String viewName) {
        if (profile == null || viewName == null) return false;
        org.json.JSONArray records = profile.optJSONArray("records");
        if (records == null) return false;
        for (int index = 0; index < records.length(); index++) {
            JSONObject record = records.optJSONObject(index);
            if (record != null && "view".equals(record.optString("kind"))
                    && viewName.equals(record.optString("view"))
                    && record.optLong("gpuNs", 0L) > 0L) {
                return true;
            }
        }
        return false;
    }

    private static int configuredFrameCount(
            String environmentName, int fallback, int minimum, int maximum) {
        String raw = System.getenv(environmentName);
        if (raw == null || raw.trim().isEmpty()) return fallback;
        try {
            int value = Integer.parseInt(raw.trim());
            if (value < minimum || value > maximum) {
                throw new IllegalArgumentException(
                    environmentName + "_out_of_range_" + value
                        + "_expected_" + minimum + "_to_" + maximum);
            }
            return value;
        } catch (NumberFormatException error) {
            throw new IllegalArgumentException(
                environmentName + "_not_an_integer_" + raw, error);
        }
    }

    private static final class ReadbackStats {
        final long pixelCount;
        final long nonZeroRgbPixels;
        final long nonZeroAlphaPixels;
        final int maxRgb;
        final int maxAlpha;

        ReadbackStats(long pixelCount, long nonZeroRgbPixels,
                long nonZeroAlphaPixels, int maxRgb, int maxAlpha) {
            this.pixelCount = pixelCount;
            this.nonZeroRgbPixels = nonZeroRgbPixels;
            this.nonZeroAlphaPixels = nonZeroAlphaPixels;
            this.maxRgb = maxRgb;
            this.maxAlpha = maxAlpha;
        }
    }

    private static void emit(String key, Object value) {
        System.out.println(key + "=" + String.valueOf(value));
    }

    private static String firstMismatch(String path, Object expected, Object actual) {
        return firstMismatch(path, expected, actual, false);
    }

    private static String firstReadbackMismatch(
            String path, Object expected, Object actual) {
        return firstMismatch(path, expected, actual, true);
    }

    private static String firstMismatch(
            String path, Object expected, Object actual, boolean tolerateFloatRoundTrip) {
        if (expected == JSONObject.NULL) expected = null;
        if (actual == JSONObject.NULL) actual = null;
        if (expected == null || actual == null) {
            return expected == actual ? "NONE" : path + " expected=" + expected
                + " actual=" + actual;
        }
        if (expected instanceof JSONObject && actual instanceof JSONObject) {
            java.util.TreeSet<String> keys = new java.util.TreeSet<>();
            java.util.Iterator<String> leftKeys = ((JSONObject)expected).keys();
            java.util.Iterator<String> rightKeys = ((JSONObject)actual).keys();
            while (leftKeys.hasNext()) keys.add(leftKeys.next());
            while (rightKeys.hasNext()) keys.add(rightKeys.next());
            for (String key : keys) {
                JSONObject left = (JSONObject)expected;
                JSONObject right = (JSONObject)actual;
                if (!left.has(key) || !right.has(key)) {
                    return path + "." + key + " expected=" + left.opt(key)
                        + " actual=" + right.opt(key);
                }
                String mismatch = firstMismatch(
                    path + "." + key, left.opt(key), right.opt(key),
                    tolerateFloatRoundTrip);
                if (!"NONE".equals(mismatch)) return mismatch;
            }
            return "NONE";
        }
        if (expected instanceof org.json.JSONArray
                && actual instanceof org.json.JSONArray) {
            org.json.JSONArray left = (org.json.JSONArray)expected;
            org.json.JSONArray right = (org.json.JSONArray)actual;
            if (left.length() != right.length()) {
                return path + ".length expected=" + left.length()
                    + " actual=" + right.length();
            }
            for (int index = 0; index < left.length(); index++) {
                String mismatch = firstMismatch(
                    path + "[" + index + "]", left.opt(index), right.opt(index),
                    tolerateFloatRoundTrip);
                if (!"NONE".equals(mismatch)) return mismatch;
            }
            return "NONE";
        }
        if (expected instanceof Number && actual instanceof Number) {
            double left = ((Number)expected).doubleValue();
            double right = ((Number)actual).doubleValue();
            if (tolerateFloatRoundTrip) {
                double tolerance = 1.0e-6 * Math.max(
                    1.0, Math.max(Math.abs(left), Math.abs(right)));
                return Math.abs(left - right) <= tolerance
                    ? "NONE" : path + " expected=" + expected + " actual=" + actual;
            }
            return Double.doubleToLongBits(left) == Double.doubleToLongBits(right)
                ? "NONE" : path + " expected=" + expected + " actual=" + actual;
        }
        return expected.equals(actual)
            ? "NONE" : path + " expected=" + expected + " actual=" + actual;
    }
}
