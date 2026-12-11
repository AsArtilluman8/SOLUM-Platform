package com.solum.engine.environment.p63;

import android.content.res.AssetManager;
import android.os.Trace;

import com.google.android.filament.Engine;
import com.google.android.filament.EntityManager;
import com.google.android.filament.IndexBuffer;
import com.google.android.filament.Material;
import com.google.android.filament.MaterialInstance;
import com.google.android.filament.Camera;
import com.google.android.filament.Renderer;
import com.google.android.filament.RenderTarget;
import com.google.android.filament.RenderableManager;
import com.google.android.filament.Scene;
import com.google.android.filament.Texture;
import com.google.android.filament.TextureSampler;
import com.google.android.filament.VertexBuffer;
import com.google.android.filament.View;
import com.google.android.filament.Viewport;
import com.solum.engine.runtime.tessera.TesseraFrequencyDirtyGovernor;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.InputStream;
import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import java.nio.FloatBuffer;
import java.nio.ShortBuffer;
import java.util.Locale;
import java.util.concurrent.atomic.AtomicBoolean;
import java.util.concurrent.atomic.AtomicInteger;

/** Persistent opaque sky plus versioned density, spatial lighting and reconstruction paths. */
public final class SolumAnalyticSkyRenderer {
    /** One-shot QA sink for the already requested Cloud FLOAT readback; never used per frame. */
    public interface CloudReadbackSink {
        void accept(String stage, ByteBuffer pixels, int width, int height) throws Exception;
    }
    private static final int CLOUD_PRIMARY_SEARCH_SAMPLE_CAP = 192;
    private static final int CLOUD_LIGHTING_INTEGRATION_SAMPLE_CAP = 25;
    private static final TesseraFrequencyDirtyGovernor.Policy CLOUD_FREQUENCY_POLICY =
        new TesseraFrequencyDirtyGovernor.Policy(
            "cloud_density_lighting_reconstruct",
            50_000_000L,
            75_000_000L,
            1,
            true);
    private static final float[] LEGACY_RAYLEIGH_COEFFICIENTS = {
        0.0058f, 0.0135f, 0.0331f
    };
    private static final float[] LEGACY_ABSORPTION_COEFFICIENTS = {
        0.0032f, 0.0075f, 0.0013f
    };

    private final Engine engine;
    private final Scene scene;
    private final AssetManager assets;
    private Material material;
    private MaterialInstance instance;
    private Material cloudPassMaterial;
    private MaterialInstance cloudPassInstance;
    private Material cloudDensityMaterial;
    private final SolumOrreryCloudDome orreryDome = new SolumOrreryCloudDome();
    private boolean orreryDomeRequested = com.solum.engine.BuildConfig.SOLUM_ORRERY_DOME_DEFAULT;
    private boolean orreryDomeActive;
    private MaterialInstance cloudDensityInstance;
    private Material cloudReconstructMaterial;
    private MaterialInstance cloudReconstructInstance;
    private VertexBuffer vertexBuffer;
    private IndexBuffer indexBuffer;
    private SolumAnalyticSkyResources resources;
    private int entity;
    private int cloudPassEntity;
    private int cloudDensityEntity;
    private int cloudReconstructEntity;
    private int renderableInstance;
    private Scene cloudPassScene;
    private View cloudPassView;
    private Scene cloudDensityScene;
    private View cloudDensityView;
    private Scene cloudReconstructScene;
    private View cloudReconstructView;
    // cloudCompositeTexture is the current quarter-resolution spatial-light trace. The public
    // Cloud composite is the completed half-resolution ping-pong result below.
    private Texture cloudCompositeTexture;
    private RenderTarget cloudCompositeTarget;
    // Two atomic A/B/C tuples provide real previous colour/depth history. Density metadata stays
    // quarter resolution and resolved radiance stays half resolution; this adds one bounded tuple
    // instead of a full-resolution history or a per-frame capture pipeline.
    private final Texture[] cloudDensityTextures = new Texture[2];
    private final RenderTarget[] cloudDensityTargets = new RenderTarget[2];
    private final Texture[] cloudResolvedTextures = new Texture[2];
    private final RenderTarget[] cloudResolvedTargets = new RenderTarget[2];
    private final TextureSampler cloudCompositeSampler = new TextureSampler(
        TextureSampler.MinFilter.LINEAR,
        TextureSampler.MagFilter.LINEAR,
        TextureSampler.WrapMode.CLAMP_TO_EDGE);
    // The resolve shader explicitly reconstructs current quarter-resolution samples.
    private final TextureSampler cloudCurrentReconstructionSampler = new TextureSampler(
        TextureSampler.MinFilter.NEAREST,
        TextureSampler.MagFilter.NEAREST,
        TextureSampler.WrapMode.CLAMP_TO_EDGE);
    private final TextureSampler atmosphereLutSampler = new TextureSampler(
        TextureSampler.MinFilter.LINEAR,
        TextureSampler.MagFilter.LINEAR,
        TextureSampler.WrapMode.CLAMP_TO_EDGE);
    private Texture atmosphereAerialLutTexture;
    private final float[] atmosphereAerialLutScratch = new float[
        SolumUdsAerialTransmittanceLut.WIDTH
            * SolumUdsAerialTransmittanceLut.HEIGHT * 4];
    private long atmosphereAerialLutSignature = Long.MIN_VALUE;
    private long atmosphereAerialLutRevision;
    private long atmosphereAerialLutUpdateCount;
    private String atmosphereAerialLutStatus = "not_initialized";
    private int cloudCompositeWidth;
    private int cloudCompositeHeight;
    private int cloudTraceWidth;
    private int cloudTraceHeight;
    private int cloudDensityWidth;
    private int cloudDensityHeight;
    private long cloudDensityVersion;
    private boolean cloudCompositeReady;
    private long cloudCompositeVersion;
    private boolean performanceMarkersEnabled;
    private long cloudDensitySubmitCalls;
    private long cloudDensitySubmitNanos;
    private long cloudLightingSubmitCalls;
    private long cloudLightingSubmitNanos;
    private long cloudReconstructSubmitCalls;
    private long cloudReconstructSubmitNanos;
    private int cloudTemporalWriteIndex = -1;
    private int cloudTemporalValidFrames;
    private boolean cloudTemporalHistoryUsed;
    private boolean cloudTemporalHistoryEnabled = true;
    /** Sensus-owned world/state dirty reuse; OFF forces exact current accepted-frame work. */
    private boolean sensusWorldOptimizationEnabled;
    private float cloudTemporalSamplePhase;
    private String cloudTemporalHistoryStatus = "not_started";
    private boolean cloudCompositeReadbackPending;
    private String cloudCompositeReadbackStatus = "not_requested";
    private long cloudCompositeReadbackVersion;
    private float cloudCompositeAlphaMin;
    private float cloudCompositeAlphaMean;
    private float cloudCompositeAlphaMax;
    private float cloudCompositeOccupiedFraction;
    private float cloudCompositeRgbMean;
    private float cloudCompositeRgbMax;
    private SolumCloudPassMetrics.Result cloudDensityReadback;
    private SolumCloudPassMetrics.Result cloudLightingReadback;
    private SolumCloudPassMetrics.Result cloudTemporalReadback;
    private String cloudPassReadbackVerdict =
        "BLOCKED_MISSING_PASS_LEVEL_FLOAT_TRUTH";
    private long cloudTemporalResetCount;
    private long cloudPrepassReuseCount;
    private int cloudPrepassConsecutiveReuseFrames;
    private String cloudPrepassReuseStatus = "not_started";
    private final TesseraFrequencyDirtyGovernor cloudFrequencyGovernor =
        new TesseraFrequencyDirtyGovernor(CLOUD_FREQUENCY_POLICY);
    private final SolumCaelionCloudWorldStateV1 caelionCloudWorldState =
        new SolumCaelionCloudWorldStateV1();
    private boolean cloudPresentationSnapshotValid;
    private long cloudStateSignature = Long.MIN_VALUE;
    private boolean cloudHistoryCameraValid;
    private final float[] cloudHistoryView = new float[16];
    private final double[] cloudHistoryProjection = new double[16];
    private final float[] cloudCurrentView = new float[16];
    private final double[] cloudCurrentProjection = new double[16];
    private final float[] cloudHistoryCameraPosition = new float[3];
    private final float[] cloudCurrentCameraPosition = new float[3];
    private final float[] cloudHistoryCameraForward = new float[3];
    private final float[] cloudCurrentCameraForward = new float[3];
    private final float[] cloudObservedView = new float[16];
    private final double[] cloudObservedProjection = new double[16];
    private final float[] cloudObservedCameraPosition = new float[3];
    private final float[] cloudObservedCameraForward = new float[3];
    private boolean cloudObservedCameraValid;
    private long cloudCurrentCameraRevision;
    private long cloudFrameCameraRevision = -1L;
    private long cloudCurrentFrameId;
    private long cloudFrameGenerationFrameId = -1L;
    private long cloudFrameGenerationNanos;
    private long cloudStaleCameraFrameCount;
    private float cloudHistoryWeightActual;
    private boolean cloudReprojectionActual;
    private String cloudReuseDecision = "NOT_EVALUATED";
    private String cloudReuseReason = "none";
    private boolean cloudUpdateSuccess;
    private long cloudSchedulingKeyTelemetry;
    private boolean cloudCameraStableGate;
    private String cloudCameraStableFailureReason = "NOT_EVALUATED";
    private static final int CLOUD_FRESHNESS_CAPACITY = 4096;
    private final long[] cloudFreshCurrentCameraRevision =
        new long[CLOUD_FRESHNESS_CAPACITY];
    private final long[] cloudFreshFrameCameraRevision =
        new long[CLOUD_FRESHNESS_CAPACITY];
    private final long[] cloudFreshCurrentFrameId =
        new long[CLOUD_FRESHNESS_CAPACITY];
    private final long[] cloudFreshGenerationFrameId =
        new long[CLOUD_FRESHNESS_CAPACITY];
    private final long[] cloudFreshGenerationNanos =
        new long[CLOUD_FRESHNESS_CAPACITY];
    private final long[] cloudFreshAgeFrames = new long[CLOUD_FRESHNESS_CAPACITY];
    private final long[] cloudFreshAgeMs = new long[CLOUD_FRESHNESS_CAPACITY];
    private final float[] cloudFreshHistoryWeight =
        new float[CLOUD_FRESHNESS_CAPACITY];
    private final boolean[] cloudFreshHistoryRequested =
        new boolean[CLOUD_FRESHNESS_CAPACITY];
    private final boolean[] cloudFreshHistoryValid =
        new boolean[CLOUD_FRESHNESS_CAPACITY];
    private final boolean[] cloudFreshReprojection =
        new boolean[CLOUD_FRESHNESS_CAPACITY];
    private final boolean[] cloudFreshStale = new boolean[CLOUD_FRESHNESS_CAPACITY];
    private final int[] cloudFreshCurrentResolvedId =
        new int[CLOUD_FRESHNESS_CAPACITY];
    private final int[] cloudFreshPreviousResolvedId =
        new int[CLOUD_FRESHNESS_CAPACITY];
    private final int[] cloudFreshCurrentMetadataId =
        new int[CLOUD_FRESHNESS_CAPACITY];
    private final int[] cloudFreshPreviousMetadataId =
        new int[CLOUD_FRESHNESS_CAPACITY];
    private final String[] cloudFreshPhase = new String[CLOUD_FRESHNESS_CAPACITY];
    private final String[] cloudFreshReuseDecision =
        new String[CLOUD_FRESHNESS_CAPACITY];
    private final String[] cloudFreshReuseReason =
        new String[CLOUD_FRESHNESS_CAPACITY];
    private final long[] cloudFreshSchedulingKey =
        new long[CLOUD_FRESHNESS_CAPACITY];
    private final boolean[] cloudFreshCameraStableGate =
        new boolean[CLOUD_FRESHNESS_CAPACITY];
    private final boolean[] cloudFreshUpdateSuccess =
        new boolean[CLOUD_FRESHNESS_CAPACITY];
    private final String[] cloudFreshCameraStableReason =
        new String[CLOUD_FRESHNESS_CAPACITY];
    private boolean cloudFreshnessRecording;
    private int cloudFreshnessCount;
    private long cloudFreshnessOverflow;
    private long cloudFreshnessLastRecordedFrameId = -1L;
    private String cloudFreshnessPhase = "NOT_STARTED";
    private long cloudLastStaleCountedFrameId = -1L;
    private final float[] cloudPreviousViewProjection = new float[16];
    private final float[] cloudHistoryPositionKm = new float[3];
    private final float[] cloudCurrentPositionKm = new float[3];
    private float cloudHistoryFormationTime;
    private final float[] mappedCloudPositionScratch = new float[3];
    private final float[] cloudSunTransmittanceScratch = new float[3];
    private SolumAnalyticSkyState lastState;
    private boolean active;
    private boolean activeLayerInitialized;
    private boolean available;
    private String lastError = "none";
    private int materialBuildCount;
    private int materialRebuildCount;
    private long uniformUpdateCount;
    private long cloudUniformInstanceUpdateCount;
    private long cloudUniformInstanceSkipCount;
    private SolumEnvironmentIsolationMode isolationMode =
        SolumEnvironmentIsolationMode.ACCEPTED_COMBINED;

    public SolumAnalyticSkyRenderer(AssetManager assets, Engine engine, Scene scene) {
        if (assets == null || engine == null || scene == null) {
            throw new IllegalArgumentException("analytic_sky_renderer_dependency_missing");
        }
        this.assets = assets;
        this.engine = engine;
        this.scene = scene;
        initialize();
    }

    public boolean update(SolumAnalyticSkyState state) {
        if (state == null) return false;
        state.isolationRequested = isolationMode.id;
        state.isolationActual = available ? isolationMode.id : "renderer_unavailable";
        state.activePassSet = available ? isolationMode.actualPassSet() : "none";
        state.materialBuildCount = materialBuildCount;
        state.materialRebuildCount = materialRebuildCount;
        state.uniformUpdateCount = uniformUpdateCount;
        state.lastSkyError = lastError;
        state.moonSource = resources == null ? "UNAVAILABLE" : resources.moonSource;
        state.starSource = resources == null ? "UNAVAILABLE" : resources.starSource;
        state.cloudSource = resources == null ? "DISABLED_MISSING_EXACT_UDS_CLOUD_PAYLOAD" : resources.cloudSource;
        state.auroraSource = resources == null ? "UNAVAILABLE" : resources.auroraSource;
        state.resourceProvenance = (resources == null ? "UNAVAILABLE" : resources.moonSource)
            + ";" + (resources == null ? "UNAVAILABLE" : resources.starSource)
            + ";" + (resources == null ? "DISABLED_MISSING_EXACT_UDS_CLOUD_PAYLOAD" : resources.cloudSource)
            + ";" + (resources == null ? "UNAVAILABLE" : resources.auroraSource)
            + ";FILAMENT_ADAPTED;SOLUM_NATIVE";
        state.materialVariant = variantName(state.cloudQuality);

        if (!available || !state.analyticSky || !isolationMode.sky) {
            setActive(false);
            if (available && !isolationMode.sky) {
                disableCloudComposite("intentional_stage_baseline");
                state.activeRenderer = "R1_ISOLATED_STAGE_BASELINE";
                state.cloudCompositeStatus = "R1_ISOLATED_OFF_REQUESTED_ACTUAL";
                state.sharedCloudTransmittance = false;
            } else {
                state.activeRenderer = available
                    ? "analytic_disabled" : "safe_color_fallback_material_unavailable";
            }
            state.skyDrawCalls = 0;
            return false;
        }
        try {
            boolean cloudSubsystemRequested = state.analyticClouds
                && state.usingVolumetricClouds;
            boolean cloudCompositeVisible = cloudSubsystemRequested
                && isolationMode.clouds;
            lastState = state;
            setActive(true);
            state.activeRenderer = (cloudCompositeVisible
                ? "SOLUM_ANALYTIC_SKY_CLOUD_FRAME_COMPOSITE"
                : "SOLUM_ANALYTIC_SKY_NO_VISIBLE_VOLUMETRIC_CLOUD")
                + "_R1_" + isolationMode.id.toUpperCase(Locale.US);
            state.skyDrawCalls = isolationMode.cloudDensityProbe ? 2 : 1;
            updateCloudCompositeState(state);
            state.uniformUpdateCount = uniformUpdateCount;
            state.cloudUniformInstanceUpdateCount =
                cloudUniformInstanceUpdateCount;
            state.cloudUniformInstanceSkipCount = cloudUniformInstanceSkipCount;
            state.lastSkyError = "none";
            return true;
        } catch (Throwable error) {
            lastError = "uniform_update_failed_" + safe(error);
            available = false;
            setActive(false);
            state.lastSkyError = lastError;
            state.activeRenderer = "safe_color_fallback_uniform_error";
            state.skyDrawCalls = 0;
            return false;
        }
    }

    public boolean isAvailable() { return available; }
    public boolean isActive() { return active; }
    public int getEntity() { return entity; }
    public void setOrreryDomeRequested(boolean requested) {
        orreryDomeRequested = requested;
        if (!requested) {
            orreryDomeActive = false;
            resetCloudHistory();
        }
    }
    public boolean isOrreryDomeRequested() { return orreryDomeRequested; }
    public boolean isOrreryDomeActive() { return orreryDomeActive; }
    public float orrerySunTransmittance() {
        return orreryDomeActive && lastState != null
            ? orreryDome.transmittance(lastState.sunDirection) : 1f;
    }

    /**
     * Uploads the latest evaluated state only after Filament accepted this frame. This preserves
     * the exact state used by the visible frame while avoiding JNI/material writes for callbacks
     * rejected by {@code Renderer.beginFrame}.
     */
    public boolean prepareAcceptedFrame() {
        SolumAnalyticSkyState state = lastState;
        if (state == null || !state.analyticSky || !isolationMode.sky) {
            return true;
        }
        // A material/package contract failure is fatal for this owner. Returning true here made
        // the adapter continue into Cloud prepass, which replaced the exact first error with the
        // misleading `prepass_dependencies_not_ready` status seen in device QA.
        if (!available) return false;
        if (!active) return true;
        String uploadPhase = "main_sky";
        try {
            uploadPhase = "atmosphere_aerial_lut";
            ensureAtmosphereAerialLut(state);
            boolean previousDome = orreryDomeActive;
            orreryDomeActive = orreryDome.update(engine, state,
                orreryDomeRequested && state.analyticClouds && isolationMode.clouds
                    && isolationMode.cloudPrepass && !isolationMode.cloudDensityProbe);
            if (previousDome != orreryDomeActive) resetCloudHistory();
            uploadPhase = "main_sky";
            applyUniforms(instance, state);
            boolean cloudSubsystemRequested = state.analyticClouds
                && state.usingVolumetricClouds;
            boolean cloudPrepassRequested = !orreryDomeActive && cloudSubsystemRequested
                && isolationMode.cloudPrepass;
            boolean cloudDensityProbeRequested = cloudSubsystemRequested
                && isolationMode.cloudDensityProbe;
            if (cloudPassInstance != null && cloudPrepassRequested) {
                uploadPhase = "cloud_lighting";
                applyUniforms(cloudPassInstance, state);
                cloudPassInstance.setParameter("cloud0", state.cloudCoverage,
                    state.cloudDensity, state.cloudSoftness, 1.0f);
                cloudPassInstance.setParameter("cloudRender0",
                    0.0f, cloudDensityCertificateProbe ? 1.0f : 0.0f, 0.0f, 1.0f);
                cloudPassInstance.setParameter("caelion0",
                    caelionCloudWorldState.isEffective() ? 1.0f : 0.0f,
                    0.0f, 0.0f, 0.0f);
                cloudUniformInstanceUpdateCount++;
            } else if (cloudPassInstance != null) {
                cloudUniformInstanceSkipCount++;
            }
            if (cloudDensityInstance != null
                    && (cloudPrepassRequested || cloudDensityProbeRequested)) {
                uploadPhase = "cloud_density";
                applyUniforms(cloudDensityInstance, state);
                cloudDensityInstance.setParameter("cloud0", state.cloudCoverage,
                    state.cloudDensity, state.cloudSoftness,
                    state.analyticClouds ? 1.0f : 0.0f);
                cloudDensityInstance.setParameter("cloudRender0",
                    0.0f, cloudDensityCertificateProbe ? 1.0f : 0.0f, 1.0f, 0.0f);
                cloudDensityInstance.setParameter("caelion0",
                    caelionCloudWorldState.isEffective() ? 1.0f : 0.0f,
                    0.0f, 0.0f, 0.0f);
                cloudUniformInstanceUpdateCount++;
            } else if (cloudDensityInstance != null) {
                cloudUniformInstanceSkipCount++;
            }
            uploadPhase = "main_cloud_binding";
            applyMainCloudCompositeBinding();
            uniformUpdateCount++;
            state.uniformUpdateCount = uniformUpdateCount;
            state.cloudUniformInstanceUpdateCount =
                cloudUniformInstanceUpdateCount;
            state.cloudUniformInstanceSkipCount = cloudUniformInstanceSkipCount;
            return true;
        } catch (Throwable error) {
            lastError = "accepted_uniform_" + uploadPhase + "_failed_" + safe(error);
            available = false;
            setActive(false);
            state.lastSkyError = lastError;
            state.activeRenderer = "safe_color_fallback_uniform_error";
            state.skyDrawCalls = 0;
            return false;
        }
    }

    /**
     * Removes every analytic-sky presentation owner without releasing reusable resources.
     * The next verified Premium UDS update can reactivate the renderer without rebuilding it.
     */
    public void hide(String reason) {
        setActive(false);
        orreryDomeActive = false;
        orreryDome.update(engine, null, false);
        disableCloudComposite(reason == null || reason.isEmpty()
            ? "runtime_suspended" : reason);
        lastState = null;
    }

    public Texture getCloudCompositeTexture() {
        return isolationMode.cloudPrepass
            && cloudCompositeReady && cloudPresentationSnapshotValid
            && cloudTemporalWriteIndex >= 0
            ? cloudResolvedTextures[cloudTemporalWriteIndex] : null;
    }
    public TextureSampler getCloudCompositeSampler() { return cloudCompositeSampler; }
    public boolean hasCloudComposite() {
        return isolationMode.cloudPrepass
            && cloudCompositeReady && cloudPresentationSnapshotValid;
    }
    public boolean hasPresentationCloudComposite() {
        return isolationMode.clouds && hasCloudComposite();
    }
    public boolean isCloudCompositeRequested() {
        return isolationMode.sky && isolationMode.cloudPrepass && lastState != null
            && lastState.analyticClouds && lastState.usingVolumetricClouds;
    }
    public int getCloudCompositeWidth() { return cloudCompositeWidth; }
    public int getCloudCompositeHeight() { return cloudCompositeHeight; }
    public long getCloudCompositeVersion() { return cloudCompositeVersion; }

    public void setCloudPresentedFrameIdentity(long frameId) {
        cloudCurrentFrameId = Math.max(0L, frameId);
    }

    public void resetCloudFreshnessTelemetry(String phase) {
        cloudFreshnessRecording = true;
        cloudFreshnessCount = 0;
        cloudFreshnessOverflow = 0L;
        cloudFreshnessLastRecordedFrameId = -1L;
        cloudFreshnessPhase = safeReason(phase);
    }

    public void setCloudFreshnessTelemetryPhase(String phase) {
        cloudFreshnessPhase = safeReason(phase);
    }

    public String finishCloudFreshnessTelemetry() {
        cloudFreshnessRecording = false;
        JSONObject root = new JSONObject();
        JSONArray frames = new JSONArray();
        long stale = 0L;
        try {
            for (int index = 0; index < cloudFreshnessCount; index++) {
                JSONObject frame = new JSONObject();
                frame.put("phase", cloudFreshPhase[index]);
                frame.put("currentCameraRevision",
                    cloudFreshCurrentCameraRevision[index]);
                frame.put("cloudFrameCameraRevision",
                    cloudFreshFrameCameraRevision[index]);
                frame.put("currentFrameId", cloudFreshCurrentFrameId[index]);
                frame.put("cloudFrameGenerationFrameId",
                    cloudFreshGenerationFrameId[index]);
                frame.put("cloudFrameGenerationNanos",
                    cloudFreshGenerationNanos[index]);
                frame.put("agePresentedFrames", cloudFreshAgeFrames[index]);
                frame.put("ageMs", cloudFreshAgeMs[index]);
                frame.put("historyRequested",
                    cloudFreshHistoryRequested[index]);
                frame.put("historyWeightActual", cloudFreshHistoryWeight[index]);
                frame.put("historyValid", cloudFreshHistoryValid[index]);
                frame.put("reprojectionActual", cloudFreshReprojection[index]);
                frame.put("staleCameraFrame", cloudFreshStale[index]);
                frame.put("currentResolvedTextureId",
                    cloudFreshCurrentResolvedId[index]);
                frame.put("previousResolvedTextureId",
                    cloudFreshPreviousResolvedId[index]);
                frame.put("currentMetadataTextureId",
                    cloudFreshCurrentMetadataId[index]);
                frame.put("previousMetadataTextureId",
                    cloudFreshPreviousMetadataId[index]);
                frame.put("reuseDecision", cloudFreshReuseDecision[index]);
                frame.put("reuseReason", cloudFreshReuseReason[index]);
                frame.put("schedulingKey", cloudFreshSchedulingKey[index]);
                frame.put("cameraStableGate", cloudFreshCameraStableGate[index]);
                frame.put("cameraStableFailureReason",
                    cloudFreshCameraStableReason[index]);
                frame.put("updateSuccess", cloudFreshUpdateSuccess[index]);
                if (cloudFreshStale[index]) stale++;
                frames.put(frame);
            }
            root.put("schema", "SOLUM_CLOUDFRAME_FRESHNESS_V1");
            root.put("definition",
                "STALE_CAMERA_FRAME=CloudFrameCameraRevision!=currentCameraRevision");
            root.put("sampleCount", cloudFreshnessCount);
            root.put("overflowCount", cloudFreshnessOverflow);
            root.put("staleCameraFrameCount", stale);
            root.put("correctness", stale > 0L ? "FAIL" : "NO_STALE_FRAME_OBSERVED");
            root.put("historyRejectedFraction",
                "UNAVAILABLE_NO_SHADER_REJECTION_COUNTER_READBACK");
            root.put("frames", frames);
            return root.toString();
        } catch (Throwable error) {
            return "{\"schema\":\"SOLUM_CLOUDFRAME_FRESHNESS_V1\","
                + "\"correctness\":\"TELEMETRY_SERIALIZATION_FAILED\","
                + "\"error\":\"" + safe(error) + "\"}";
        }
    }
    public SolumEnvironmentIsolationMode getIsolationMode() { return isolationMode; }
    public void setPerformanceMarkersEnabled(boolean enabled) {
        performanceMarkersEnabled = enabled;
        if (enabled) {
            cloudDensitySubmitCalls = 0L;
            cloudDensitySubmitNanos = 0L;
            cloudLightingSubmitCalls = 0L;
            cloudLightingSubmitNanos = 0L;
            cloudReconstructSubmitCalls = 0L;
            cloudReconstructSubmitNanos = 0L;
        }
    }
    public long getCloudDensitySubmitCalls() { return cloudDensitySubmitCalls; }
    public long getCloudDensitySubmitNanos() { return cloudDensitySubmitNanos; }
    public long getCloudLightingSubmitCalls() { return cloudLightingSubmitCalls; }
    public long getCloudLightingSubmitNanos() { return cloudLightingSubmitNanos; }
    public long getCloudReconstructSubmitCalls() { return cloudReconstructSubmitCalls; }
    public long getCloudReconstructSubmitNanos() { return cloudReconstructSubmitNanos; }

    /**
     * Explicit QA-only FLOAT readback of Cloud stages A/B/C. This is never called from the frame
     * loop: Filament documents readPixels as a heavy debugging/testing operation.
     */
    public boolean requestCloudCompositeReadback(
            Renderer renderer, Object callbackHandler, Runnable completion) {
        return requestCloudCompositeReadback(
            renderer, callbackHandler, completion, null);
    }

    public boolean requestCloudCompositeReadback(
            Renderer renderer, Object callbackHandler, Runnable completion,
            CloudReadbackSink sink) {
        if (renderer == null || cloudCompositeReadbackPending
                || !cloudCompositeReady || !cloudPresentationSnapshotValid
                || cloudTemporalWriteIndex < 0
                || cloudDensityTargets[cloudTemporalWriteIndex] == null
                || cloudCompositeTarget == null
                || cloudResolvedTargets[cloudTemporalWriteIndex] == null
                || cloudDensityWidth <= 0 || cloudDensityHeight <= 0
                || cloudTraceWidth <= 0 || cloudTraceHeight <= 0
                || cloudCompositeWidth <= 0 || cloudCompositeHeight <= 0) {
            return false;
        }
        final long version = cloudCompositeVersion;
        final int targetIndex = cloudTemporalWriteIndex;
        final int densityWidth = cloudDensityWidth;
        final int densityHeight = cloudDensityHeight;
        final int lightingWidth = cloudTraceWidth;
        final int lightingHeight = cloudTraceHeight;
        final int temporalWidth = cloudCompositeWidth;
        final int temporalHeight = cloudCompositeHeight;
        final ByteBuffer densityPixels = ByteBuffer.allocateDirect(
            densityWidth * densityHeight * 4 * Float.BYTES)
            .order(ByteOrder.nativeOrder());
        final ByteBuffer lightingPixels = ByteBuffer.allocateDirect(
            lightingWidth * lightingHeight * 4 * Float.BYTES)
            .order(ByteOrder.nativeOrder());
        final ByteBuffer temporalPixels = ByteBuffer.allocateDirect(
            temporalWidth * temporalHeight * 4 * Float.BYTES)
            .order(ByteOrder.nativeOrder());
        final AtomicInteger remaining = new AtomicInteger(3);
        final AtomicBoolean failed = new AtomicBoolean(false);
        final AtomicBoolean completionSent = new AtomicBoolean(false);
        cloudCompositeReadbackPending = true;
        cloudCompositeReadbackStatus =
            "pending_explicit_qa_float_stages_A_density_B_lighting_C_motion_depth_temporal";
        cloudPassReadbackVerdict = "PENDING_FLOAT_READBACK";
        updateCloudCompositeState(lastState);
        Runnable completeOne = () -> {
            if (remaining.decrementAndGet() != 0
                    || !completionSent.compareAndSet(false, true)) {
                return;
            }
            cloudCompositeReadbackPending = false;
            cloudCompositeReadbackVersion = version;
            updateCloudPassVerdict(failed.get());
            updateCloudCompositeState(lastState);
            if (completion != null) completion.run();
        };
        int issued = 0;
        try {
            Texture.PixelBufferDescriptor densityDescriptor =
                floatReadbackDescriptor(densityPixels, callbackHandler, () -> {
                try {
                    cloudDensityReadback = SolumCloudPassMetrics.analyzeRgbaFloat(
                        densityPixels, densityWidth, densityHeight);
                    if (sink != null) {
                        sink.accept("A_density", densityPixels,
                            densityWidth, densityHeight);
                    }
                } catch (Throwable error) {
                    failed.set(true);
                    cloudCompositeReadbackStatus =
                        "failed_analyze_A_density_" + safe(error);
                } finally {
                    completeOne.run();
                }
            });
            renderer.readPixels(cloudDensityTargets[targetIndex],
                0, 0, densityWidth, densityHeight,
                densityDescriptor);
            issued++;

            Texture.PixelBufferDescriptor lightingDescriptor =
                floatReadbackDescriptor(lightingPixels, callbackHandler, () -> {
                try {
                    cloudLightingReadback = SolumCloudPassMetrics.analyzeRgbaFloat(
                        lightingPixels, lightingWidth, lightingHeight);
                    if (sink != null) {
                        sink.accept("B_lighting", lightingPixels,
                            lightingWidth, lightingHeight);
                    }
                } catch (Throwable error) {
                    failed.set(true);
                    cloudCompositeReadbackStatus =
                        "failed_analyze_B_lighting_" + safe(error);
                } finally {
                    completeOne.run();
                }
            });
            renderer.readPixels(cloudCompositeTarget,
                0, 0, lightingWidth, lightingHeight,
                lightingDescriptor);
            issued++;

            Texture.PixelBufferDescriptor temporalDescriptor =
                floatReadbackDescriptor(temporalPixels, callbackHandler, () -> {
                try {
                    cloudTemporalReadback = SolumCloudPassMetrics.analyzeRgbaFloat(
                        temporalPixels, temporalWidth, temporalHeight);
                    publishResolvedMetrics(cloudTemporalReadback);
                    if (sink != null) {
                        sink.accept("C_resolved", temporalPixels,
                            temporalWidth, temporalHeight);
                    }
                } catch (Throwable error) {
                    failed.set(true);
                    cloudCompositeReadbackStatus =
                        "failed_analyze_C_motion_depth_temporal_" + safe(error);
                } finally {
                    completeOne.run();
                }
            });
            renderer.readPixels(cloudResolvedTargets[targetIndex],
                0, 0, temporalWidth, temporalHeight,
                temporalDescriptor);
            issued++;
            return true;
        } catch (Throwable error) {
            failed.set(true);
            cloudCompositeReadbackStatus =
                "failed_request_after_" + issued + "_of_3_" + safe(error);
            for (int index = issued; index < 3; index++) {
                completeOne.run();
            }
            return issued > 0;
        }
    }

    public boolean setIsolationMode(SolumEnvironmentIsolationMode requested) {
        SolumEnvironmentIsolationMode sanitized = requested == null
            ? SolumEnvironmentIsolationMode.ACCEPTED_COMBINED : requested;
        if (isolationMode == sanitized) return available;
        isolationMode = sanitized;
        resetCloudHistory();
        if (!isolationMode.sky) setActive(false);
        return available;
    }

    /**
     * Runs Cloud Volume V3 metadata, spatial-light trace and half-resolution reconstruction
     * between the accepted frame's beginFrame/endFrame pair and before the main scene View.
     */
    public boolean renderCloudInsideAcceptedFrame(
            Renderer renderer, Camera camera, int surfaceWidth, int surfaceHeight) {
        if (isolationMode.cloudDensityProbe) {
            return renderCloudDensityProbeInsideAcceptedFrame(
                renderer, camera, surfaceWidth, surfaceHeight);
        }
        if (!isolationMode.sky || !isolationMode.cloudPrepass
                || lastState == null || !lastState.analyticClouds) {
            disableCloudComposite("intentional_isolation_clouds_off");
            return false;
        }
        if (!available || !active || renderer == null || camera == null
                || surfaceWidth <= 0 || surfaceHeight <= 0 || lastState == null
                || cloudDensityInstance == null || cloudDensityView == null
                || cloudPassInstance == null || cloudPassView == null
                || cloudReconstructInstance == null || cloudReconstructView == null) {
            if (!available) {
                // Preserve the first fatal material/uniform error; it is the root cause. The
                // generic dependency status is only meaningful while this renderer is available.
                updateCloudCompositeState(lastState);
                return false;
            }
            failCloudComposite("prepass_dependencies_not_ready");
            return false;
        }
        try {
            ensureCloudComposite(surfaceWidth, surfaceHeight);
            boolean cameraCut = captureCloudCamera(camera);
            captureCurrentCloudPosition(lastState);
            long stateSignature = cloudStateSignature(lastState);
            if (cameraCut || stateSignature != cloudStateSignature) {
                resetCloudHistory();
                // A different camera/state cannot reuse the former frame as a visible fallback.
                // If the new standalone render fails, presentation must fail closed instead of
                // showing a spatially stale Cloud layer.
                cloudPresentationSnapshotValid = false;
                cloudStateSignature = stateSignature;
            }
            long schedulingKey = cloudSchedulingSignature(lastState);
            long worldKey = cloudWorldSemanticSignature(lastState);
            long weatherKey = cloudWeatherSignature(lastState);
            long lightKey = cloudLightSignature(lastState);
            boolean cameraStableForCloudHistory =
                cloudCameraStableForFrequencyReuse();
            cloudSchedulingKeyTelemetry = schedulingKey;
            cloudCameraStableGate = cameraStableForCloudHistory;
            boolean forceCurrent = caelionCloudWorldState.isEffective()
                || !sensusWorldOptimizationEnabled
                || !cameraStableForCloudHistory
                || lastState.lightningFlash > 0.001f
                // The quarter-resolution estimator must first converge into one complete
                // resolved CloudFrame. Only that verified atomic result may become a
                // dirty/revision snapshot; this preserves the accepted C12.3 motion bypass.
                || cloudTemporalValidFrames < 32;
            boolean reusableSnapshot = cloudCompositeReady
                && cloudPresentationSnapshotValid
                && cloudTemporalWriteIndex >= 0
                && cloudResolvedTextures[cloudTemporalWriteIndex] != null;
            long schedulingNowNanos = System.nanoTime();
            TesseraFrequencyDirtyGovernor.Decision frequencyDecision =
                cloudFrequencyGovernor.decide(
                    schedulingNowNanos,
                    schedulingKey,
                    reusableSnapshot,
                    forceCurrent);
            cloudReuseDecision = frequencyDecision.name();
            cloudReuseReason = frequencyDecision
                == TesseraFrequencyDirtyGovernor.Decision.REUSE
                ? "frequency_dirty_static_camera_converged_until_dirty"
                : !sensusWorldOptimizationEnabled ? "sensus_source_baseline_force_current"
                : forceCurrent ? "forced_current_camera_or_unconverged"
                : "dirty_or_periodic_update";
            cloudUpdateSuccess = false;
            if (frequencyDecision
                    == TesseraFrequencyDirtyGovernor.Decision.REUSE) {
                boolean reused = reuseCloudPrepass(
                    "frequency_dirty_static_camera_converged_until_dirty");
                cloudFrequencyGovernor.recordReuse(reused);
                if (reused) return true;
            }
            int previousIndex = cloudTemporalWriteIndex;
            // C12.3 device QA proved that the reactive tuple gate alone cannot make the
            // half-resolution volume history safe while the view is moving. Frequency reuse
            // was already forced current for camera motion, but the temporal resolve below
            // still blended the prior Cloud frame at up to the selected mode's history weight.
            // Fail closed to the current A/B tuple while the camera changes; once the camera is
            // stable, that current tuple becomes the seed for normal static accumulation.
            boolean cameraMotionHistoryBypass = previousIndex >= 0
                && !cameraStableForCloudHistory;
            if (cameraMotionHistoryBypass) cloudTemporalValidFrames = 0;
            boolean temporalHistoryValid = cloudTemporalHistoryEnabled
                && previousIndex >= 0
                && cameraStableForCloudHistory
                && cloudHistoryCameraValid
                && cloudResolvedTextures[previousIndex] != null
                && cloudDensityTextures[previousIndex] != null;
            int writeIndex = temporalHistoryValid
                ? (previousIndex + 1) % cloudResolvedTextures.length : 0;
            cloudDensityView.setCamera(camera);
            cloudPassView.setCamera(camera);
            cloudReconstructView.setCamera(camera);
            cloudDensityView.setRenderTarget(cloudDensityTargets[writeIndex]);
            cloudPassView.setRenderTarget(cloudCompositeTarget);
            cloudReconstructView.setRenderTarget(cloudResolvedTargets[writeIndex]);
            // Both current passes use one 2x2 temporal phase. Real history now resolves the
            // resulting sub-segment observations; the former current-only cycling path shimmered
            // because there was no prior colour/depth tuple to receive them.
            float samplePhase = cloudTemporalHistoryEnabled
                ? (cloudTemporalValidFrames & 3) * 0.25f : 0.0f;
            cloudTemporalHistoryUsed = temporalHistoryValid;
            cloudHistoryWeightActual = temporalHistoryValid
                ? mobileHistoryWeightForMode(
                    lastState.udsVolumetricCloudRenderingMode) : 0.0f;
            cloudReprojectionActual = temporalHistoryValid;
            cloudTemporalSamplePhase = samplePhase;
            cloudDensityInstance.setParameter("cloudSampling0",
                samplePhase, 0.0f, 0.0f, 0.0f);
            cloudPassInstance.setParameter("cloudSampling0",
                samplePhase, 0.0f, 0.0f, 0.0f);
            cloudPassInstance.setParameter("cloudDensityInput",
                cloudDensityTextures[writeIndex], cloudCompositeSampler);
            cloudReconstructInstance.setParameter("currentTrace",
                cloudCompositeTexture, cloudCurrentReconstructionSampler);
            cloudReconstructInstance.setParameter("currentMetadata",
                cloudDensityTextures[writeIndex], cloudCurrentReconstructionSampler);
            cloudReconstructInstance.setParameter("previousResolved",
                temporalHistoryValid
                    ? cloudResolvedTextures[previousIndex]
                    : resources.cloudDiverse2d,
                temporalHistoryValid
                    ? cloudCompositeSampler : resources.cloudSampler);
            cloudReconstructInstance.setParameter("previousMetadata",
                temporalHistoryValid
                    ? cloudDensityTextures[previousIndex]
                    : resources.cloudDiverse2d,
                temporalHistoryValid
                    ? cloudCurrentReconstructionSampler : resources.cloudSampler);
            cloudReconstructInstance.setParameter("currentTexelSize",
                1.0f / Math.max(1, cloudTraceWidth),
                1.0f / Math.max(1, cloudTraceHeight));
            if (temporalHistoryValid) {
                multiplyProjectionView(
                    cloudHistoryProjection, cloudHistoryView,
                    cloudPreviousViewProjection);
            } else {
                setIdentityMatrix(cloudPreviousViewProjection);
            }
            cloudReconstructInstance.setParameter("previousViewProjection",
                MaterialInstance.FloatElement.MAT4,
                cloudPreviousViewProjection, 0, 1);
            cloudReconstructInstance.setParameter("previousCameraPositionMeters",
                cloudHistoryCameraPosition[0], cloudHistoryCameraPosition[1],
                cloudHistoryCameraPosition[2]);
            cloudReconstructInstance.setParameter("historyCloudOffsetKm",
                cloudCurrentPositionKm[0] - cloudHistoryPositionKm[0],
                0.0f,
                cloudCurrentPositionKm[1] - cloudHistoryPositionKm[1]);
            float formationPhaseDelta = Math.abs(lastState.udsCloudsBTime
                - cloudHistoryFormationTime)
                * Math.max(0.0f, lastState.cloudEvolution) * 0.01f;
            float evolutionConfidence = (float)Math.exp(
                -formationPhaseDelta * 8.0f);
            cloudReconstructInstance.setParameter("temporalControl",
                temporalHistoryValid ? 1.0f : 0.0f,
                mobileHistoryWeightForMode(
                    lastState.udsVolumetricCloudRenderingMode),
                cloudTemporalValidFrames,
                evolutionConfidence);
            // Each opaque device-domain triangle overwrites its complete target. Swap-chain
            // clear options do not apply to custom RenderTargets in Filament 1.71.4.
            long densityStartNs = beginPerformanceMarker(
                "SOLUM.Cloud.DensityCpuSubmit");
            try {
                renderer.render(cloudDensityView);
            } finally {
                cloudDensitySubmitNanos += endPerformanceMarker(densityStartNs);
                if (densityStartNs > 0L) cloudDensitySubmitCalls++;
            }
            cloudDensityVersion++;
            long lightingStartNs = beginPerformanceMarker(
                "SOLUM.Cloud.LightingCpuSubmit");
            try {
                renderer.render(cloudPassView);
            } finally {
                cloudLightingSubmitNanos += endPerformanceMarker(lightingStartNs);
                if (lightingStartNs > 0L) cloudLightingSubmitCalls++;
            }
            long reconstructStartNs = beginPerformanceMarker(
                "SOLUM.Cloud.ReconstructCpuSubmit");
            try {
                renderer.render(cloudReconstructView);
            } finally {
                cloudReconstructSubmitNanos += endPerformanceMarker(reconstructStartNs);
                if (reconstructStartNs > 0L) cloudReconstructSubmitCalls++;
            }
            cloudCompositeReady = true;
            cloudPresentationSnapshotValid = true;
            cloudTemporalWriteIndex = writeIndex;
            cloudTemporalValidFrames = Math.min(32, cloudTemporalValidFrames + 1);
            cloudTemporalHistoryStatus = !cloudTemporalHistoryEnabled
                ? "OFF_EXPLICIT_CURRENT_FRAME_ONLY"
                : temporalHistoryValid
                ? "MOTION_DEPTH_REPROJECTED_REACTIVE_TUPLE_REJECTED_NEIGHBOURHOOD_CLAMPED"
                : cameraMotionHistoryBypass
                    ? "CURRENT_FRAME_CAMERA_MOTION_HISTORY_BYPASS"
                    : "CURRENT_FRAME_HISTORY_SEED";
            commitCloudCamera();
            cloudPrepassConsecutiveReuseFrames = 0;
            cloudPrepassReuseStatus = "updated_same_camera_cloud_frame";
            cloudCompositeVersion++;
            cloudFrameCameraRevision = cloudCurrentCameraRevision;
            cloudFrameGenerationFrameId = cloudCurrentFrameId;
            cloudFrameGenerationNanos = System.nanoTime();
            cloudUpdateSuccess = true;
            long caelionCpuStart = System.nanoTime();
            caelionCloudWorldState.observe(
                worldKey, weatherKey, lightKey, cloudCurrentCameraRevision,
                lastState.lightningFlash > 0.001f, true,
                System.nanoTime() - caelionCpuStart);
            cloudFrequencyGovernor.recordUpdate(
                schedulingNowNanos, schedulingKey, true);
            applyMainCloudCompositeBinding();
            updateCloudCompositeState(lastState);
            return true;
        } catch (Throwable error) {
            cloudUpdateSuccess = false;
            cloudReuseDecision = "UPDATE_FAILED";
            cloudReuseReason = "prepass_failed_" + safe(error);
            TesseraFrequencyDirtyGovernor.Snapshot frequency =
                cloudFrequencyGovernor.snapshot();
            cloudFrequencyGovernor.recordUpdate(
                Math.max(0L, System.nanoTime()), frequency.lastDirtyKey, false);
            failCloudComposite("prepass_failed_" + safe(error));
            return false;
        }
    }

    public String getStatus() {
        return (active ? "active" : (available ? "ready_hidden" : "unavailable"))
            + " variant=mobile_single_package builds=" + materialBuildCount
            + " rebuilds=" + materialRebuildCount + " uniforms=" + uniformUpdateCount
            + " cloudUniforms=" + cloudUniformInstanceUpdateCount
                + "_skipped" + cloudUniformInstanceSkipCount
            + " isolation=" + isolationMode.id
            + " cloudDensity=" + (cloudDensityVersion > 0
                ? cloudDensityWidth + "x" + cloudDensityHeight
                    + "_rgba16f_v" + cloudDensityVersion
                : "not_rendered")
            + " cloudComposite=" + (cloudCompositeReady
                ? cloudCompositeWidth + "x" + cloudCompositeHeight
                    + "_v" + cloudCompositeVersion
                    + "_spatial_light_then_motion_depth_temporal_reconstruct"
                : "failover")
            + " cloudReuse=" + cloudPrepassReuseStatus
                + "_total" + cloudPrepassReuseCount
            + " cloudTemporal="
                + (cloudTemporalHistoryEnabled ? "CURRENT" : "OFF")
                + "_" + cloudTemporalHistoryStatus
            + " error=" + lastError;
    }

    /** Diagnostic/production-safe switch: OFF keeps current-frame reconstruction and disables
     * only reuse of previous screen-space cloud colour/metadata. Static same-camera dirty-cache
     * reuse remains legal because it cannot create a camera trail. */
    public void setCloudTemporalHistoryEnabled(boolean enabled) {
        if (cloudTemporalHistoryEnabled == enabled) return;
        cloudTemporalHistoryEnabled = enabled;
        resetCloudHistory();
        cloudTemporalHistoryStatus = enabled
            ? "CURRENT_REQUESTED_HISTORY_RESET"
            : "OFF_EXPLICIT_CURRENT_FRAME_ONLY";
    }

    public boolean isCloudTemporalHistoryEnabled() {
        return cloudTemporalHistoryEnabled;
    }

    public void setSensusWorldOptimizationEnabled(boolean enabled) {
        if (sensusWorldOptimizationEnabled == enabled) return;
        sensusWorldOptimizationEnabled = enabled;
        cloudFrequencyGovernor.reset(enabled
            ? "sensus_cardinal_enabled" : "sensus_source_baseline");
        if (!enabled) {
            cloudReuseDecision = "UPDATE_REQUIRED";
            cloudReuseReason = "sensus_source_baseline_force_current";
        }
    }

    public boolean isSensusWorldOptimizationEnabled() {
        return sensusWorldOptimizationEnabled;
    }

    public void setCaelionCloudWorldStateEnabled(boolean enabled) {
        boolean available = resources != null
            && resources.cloudWorldOccupancyAvailable
            && resources.cloudWorldOccupancyR != null;
        long key = available ? textureIdentity(resources.cloudWorldOccupancyR) : -1L;
        caelionCloudWorldState.configure(enabled, available, key,
            resources == null ? 0L : resources.cloudWorldOccupancyBytes,
            available ? 28_760_832L : 0L);
        // Patch 6 measures a world pre-screen. Never let completed screen-space FrequencyDirty
        // reuse masquerade as its saving; the CURRENT_VIEW passes remain current in V1.
        cloudFrequencyGovernor.reset(enabled
            ? "caelion_current_view_required" : "caelion_source_restore");
        resetCloudHistory();
    }

    // Non-persistent PROBE bit; ordinary production packages ignore cloudRender0.y.
    // Only the explicit hot-overlay certificate material may consume this reserved control.
    private boolean cloudDensityCertificateProbe;
    public void setCloudDensityCertificateProbe(boolean enabled) {
        cloudDensityCertificateProbe = enabled;
        if (cloudPassInstance != null) cloudPassInstance.setParameter(
            "cloudRender0", 0.0f, enabled ? 1.0f : 0.0f, 0.0f, 1.0f);
        if (cloudDensityInstance != null) cloudDensityInstance.setParameter(
            "cloudRender0", 0.0f, enabled ? 1.0f : 0.0f, 1.0f, 0.0f);
        resetCloudHistory();
    }

    public String getCloudDensityCertificateProbeJson() {
        boolean ready = available && cloudPassInstance != null && cloudDensityInstance != null
            && resources != null && resources.cloudTextureAvailable > 0.5f;
        boolean on = cloudDensityCertificateProbe && ready;
        return "{\"schema\":\"solum.cloud_density_certificate_probe/v1\","
            + "\"requested\":" + cloudDensityCertificateProbe + ",\"actual\":" + on
            + ",\"effective\":" + on + ",\"healthy\":" + ready
            + ",\"worldBaseValid\":" + ready + ",\"fallbackReason\":\""
            + (on ? "NONE" : (ready ? "SOURCE_REQUESTED" : "CLOUD_MATERIAL_NOT_READY"))
            + "\",\"executionControl\":\"DENSITY_AND_LIGHTING_cloudRender0.y\"}";
    }

    public boolean isCaelionCloudWorldStateRequested() {
        return caelionCloudWorldState.isRequested();
    }

    public void resetCaelionCloudWorldStateTelemetry() {
        caelionCloudWorldState.resetTelemetry();
    }

    public String getCaelionCloudWorldStateReadbackJson() {
        JSONObject value = new JSONObject();
        try {
            value.put("schema", "solum.patch6.caelion_cloud_world_state/v1");
            value.put("requested", caelionCloudWorldState.isRequested());
            value.put("actual", caelionCloudWorldState.isActual());
            value.put("effective", caelionCloudWorldState.isEffective());
            value.put("healthy", caelionCloudWorldState.isHealthy());
            value.put("candidateId", caelionCloudWorldState.candidateId());
            value.put("worldStateRevision", caelionCloudWorldState.worldStateRevision());
            value.put("worldStateKey", Long.toUnsignedString(
                caelionCloudWorldState.worldStateKey(), 16));
            value.put("cameraRevision", caelionCloudWorldState.cameraRevision());
            value.put("currentViewRevision", caelionCloudWorldState.currentViewRevision());
            value.put("worldBaseGeneration", caelionCloudWorldState.worldBaseGeneration());
            value.put("worldBaseValid", caelionCloudWorldState.worldBaseValid());
            value.put("worldBaseAgeFrames", caelionCloudWorldState.worldBaseAgeFrames());
            value.put("worldBaseReuseFrames", caelionCloudWorldState.worldBaseReuseFrames());
            value.put("worldBaseCurrentFrames", caelionCloudWorldState.worldBaseCurrentFrames());
            value.put("dynamicDeltaGeneration", caelionCloudWorldState.dynamicDeltaGeneration());
            value.put("dynamicDeltaCurrentFrames", caelionCloudWorldState.dynamicDeltaCurrentFrames());
            value.put("currentViewGeneration", caelionCloudWorldState.currentViewGeneration());
            value.put("currentViewFrames", caelionCloudWorldState.currentViewFrames());
            value.put("worldInvalidationCount", caelionCloudWorldState.worldInvalidationCount());
            value.put("lastWorldInvalidationReason",
                caelionCloudWorldState.lastWorldInvalidationReason());
            value.put("cameraOnlyChangeCount", caelionCloudWorldState.cameraOnlyChangeCount());
            value.put("cameraOnlyWorldReuseCount",
                caelionCloudWorldState.cameraOnlyWorldReuseCount());
            value.put("staleCameraObservationCount",
                caelionCloudWorldState.staleCameraObservationCount());
            value.put("weatherInvalidationCount",
                caelionCloudWorldState.weatherInvalidationCount());
            value.put("lightInvalidationCount", caelionCloudWorldState.lightInvalidationCount());
            value.put("lightningDeadlineCount", caelionCloudWorldState.lightningDeadlineCount());
            value.put("optimizationCpuNanos", caelionCloudWorldState.optimizationCpuNanos());
            value.put("residentBytesAdded", caelionCloudWorldState.residentBytesAdded());
            value.put("residentBytesReused", caelionCloudWorldState.residentBytesReused());
            value.put("fallbackReason", caelionCloudWorldState.fallbackReason());
            value.put("worldBaseSource", resources == null ? "UNAVAILABLE"
                : resources.cloudWorldOccupancySource);
            value.put("worldBaseBuildNanos", resources == null ? 0L
                : resources.cloudWorldOccupancyBuildNanos);
            value.put("worldBaseFormat", "R8");
            value.put("worldBaseWidth", 256);
            value.put("worldBaseHeight", 256);
            value.put("worldBaseDepth", 128);
            value.put("worldBaseSamplerTarget", "SAMPLER_3D");
            value.put("worldBaseMipLevels", 6);
            value.put("worldBaseLogicalBytes", 9_586_944L);
            value.put("worldBaseUsage", "TEXTURE_BUILDER_DEFAULT");
            value.put("worldBaseUploadFormat", "R");
            value.put("worldBaseUploadType", "UBYTE");
            value.put("worldBaseUploadAlignment", 1);
            value.put("worldBaseFormatSupported", resources != null
                && resources.cloudWorldOccupancyFormatSupported);
            value.put("worldBaseFormatMipmappable", resources != null
                && resources.cloudWorldOccupancyFormatMipmappable);
            value.put("worldBaseDecodedBytes", resources == null ? 0
                : resources.cloudWorldOccupancyDecodedBytes);
            value.put("worldBaseFailureStage", resources == null ? "UNAVAILABLE"
                : resources.cloudWorldOccupancyFailureStage);
            value.put("worldBaseFailureApiCall", resources == null ? "UNAVAILABLE"
                : resources.cloudWorldOccupancyFailureApiCall);
            value.put("worldBaseFailureClass", resources == null ? "UNAVAILABLE"
                : resources.cloudWorldOccupancyFailureClass);
            value.put("worldBaseFailureMessage", resources == null ? "UNAVAILABLE"
                : resources.cloudWorldOccupancyFailureMessage);
            value.put("worldBaseFailureCauseChain", resources == null ? "UNAVAILABLE"
                : resources.cloudWorldOccupancyFailureCauseChain);
            value.put("worldBaseFailureAsset", resources == null ? "UNAVAILABLE"
                : resources.cloudWorldOccupancyFailureAsset);
            value.put("worldBaseFailureClassification", resources == null ? "UNAVAILABLE"
                : resources.cloudWorldOccupancyFailureClassification);
            value.put("currentViewContract",
                "DENSITY_LIGHTING_RECONSTRUCT_CURRENT_NO_FINAL_SNAPSHOT_REUSE");
        } catch (Throwable error) {
            try { value.put("serializationError", safe(error)); }
            catch (Throwable ignored) { }
        }
        return value.toString();
    }

    public String getCloudTemporalHistoryStatus() {
        return cloudTemporalHistoryStatus;
    }

    /** Retains the last complete presentation tuple without scheduling new GPU work. */
    public boolean reuseCloudPrepassForBackpressure() {
        return reuseCloudPrepass("backpressure");
    }

    private boolean reuseCloudPrepass(String reason) {
        if (!cloudCompositeReady || !cloudPresentationSnapshotValid
                || cloudTemporalWriteIndex < 0
                || cloudResolvedTextures[cloudTemporalWriteIndex] == null) {
            cloudPrepassReuseStatus = safeReason(reason) + "_no_complete_result";
            cloudReuseDecision = "REUSE_REJECTED";
            cloudReuseReason = cloudPrepassReuseStatus;
            cloudUpdateSuccess = false;
            updateCloudCompositeState(lastState);
            return false;
        }
        cloudPrepassReuseCount++;
        cloudPrepassConsecutiveReuseFrames++;
        cloudPrepassReuseStatus =
            "last_presented_atomic_snapshot_retained_without_new_work_"
                + safeReason(reason);
        cloudReuseDecision = "REUSE";
        cloudReuseReason = safeReason(reason);
        cloudUpdateSuccess = true;
        applyMainCloudCompositeBinding();
        updateCloudCompositeState(lastState);
        return true;
    }

    public void release() {
        setActive(false);
        orreryDomeActive = false;
        releaseCloudComposite();
        try { if (entity != 0) scene.removeEntity(entity); } catch (Throwable ignored) { }
        try { if (entity != 0) engine.getRenderableManager().destroy(entity); } catch (Throwable ignored) { }
        if (instance != null) {
            try { engine.destroyMaterialInstance(instance); } catch (Throwable ignored) { }
            instance = null;
        }
        orreryDome.release(engine);
        if (material != null) {
            try { engine.destroyMaterial(material); } catch (Throwable ignored) { }
            material = null;
        }
        if (cloudPassMaterial != null) {
            try { engine.destroyMaterial(cloudPassMaterial); } catch (Throwable ignored) { }
            cloudPassMaterial = null;
        }
        if (cloudDensityMaterial != null) {
            try { engine.destroyMaterial(cloudDensityMaterial); } catch (Throwable ignored) { }
            cloudDensityMaterial = null;
        }
        if (vertexBuffer != null) {
            try { engine.destroyVertexBuffer(vertexBuffer); } catch (Throwable ignored) { }
            vertexBuffer = null;
        }
        if (indexBuffer != null) {
            try { engine.destroyIndexBuffer(indexBuffer); } catch (Throwable ignored) { }
            indexBuffer = null;
        }
        if (atmosphereAerialLutTexture != null) {
            try { engine.destroyTexture(atmosphereAerialLutTexture); }
            catch (Throwable ignored) { }
            atmosphereAerialLutTexture = null;
        }
        if (resources != null) {
            resources.release();
            resources = null;
        }
        if (entity != 0) {
            try { EntityManager.get().destroy(entity); } catch (Throwable ignored) { }
            entity = 0;
        }
        renderableInstance = 0;
        available = false;
    }

    private void initialize() {
        try {
            ByteBuffer packageBuffer = readAsset(SolumAnalyticSkyMaterial.ASSET_PATH);
            material = new Material.Builder().payload(packageBuffer, packageBuffer.remaining()).build(engine);
            instance = material.createInstance();
            ByteBuffer cloudPackageBuffer = readAsset(
                SolumAnalyticSkyMaterial.CLOUD_COMPOSITE_ASSET_PATH);
            cloudPassMaterial = new Material.Builder()
                .payload(cloudPackageBuffer, cloudPackageBuffer.remaining())
                .build(engine);
            cloudPassInstance = cloudPassMaterial.createInstance();
            ByteBuffer densityPackageBuffer = readAsset(
                SolumAnalyticSkyMaterial.CLOUD_DENSITY_TRACE_ASSET_PATH);
            cloudDensityMaterial = new Material.Builder()
                .payload(densityPackageBuffer, densityPackageBuffer.remaining())
                .build(engine);
            cloudDensityInstance = cloudDensityMaterial.createInstance();
            ByteBuffer reconstructPackageBuffer = readAsset(
                SolumAnalyticSkyMaterial.CLOUD_RECONSTRUCT_ASSET_PATH);
            cloudReconstructMaterial = new Material.Builder()
                .payload(reconstructPackageBuffer, reconstructPackageBuffer.remaining())
                .build(engine);
            cloudReconstructInstance = cloudReconstructMaterial.createInstance();
            materialBuildCount = 4;
            resources = new SolumAnalyticSkyResources(assets, engine);
            bindResources(instance);
            bindResources(cloudPassInstance);
            bindResources(cloudDensityInstance);
            instance.setParameter("atmosphereAerialLut",
                resources.cloudDiverse2d, resources.cloudSampler);
            instance.setParameter("atmosphereAerialLutControl",
                0.0f, SolumUdsAerialTransmittanceLut.MAX_DEPTH_KM,
                SolumUdsAerialTransmittanceLut.MIN_ELEVATION_SIN,
                SolumUdsAerialTransmittanceLut.MAX_ELEVATION_SIN);
            instance.setParameter("cloudRender0", 0.0f, 0.0f, 0.0f, 0.0f);
            instance.setParameter("cloudPresentationManaged", 1.0f);
            cloudPassInstance.setParameter("cloudComposite", resources.cloudDiverse2d,
                resources.cloudSampler);
            cloudPassInstance.setParameter("cloudDensityInput", resources.cloudDiverse2d,
                resources.cloudSampler);
            cloudPassInstance.setParameter("cloudRender0", 0.0f, 0.0f, 0.0f, 1.0f);
            cloudPassInstance.setParameter("cloudPresentationManaged", 1.0f);
            cloudDensityInstance.setParameter("cloudComposite", resources.cloudDiverse2d,
                resources.cloudSampler);
            cloudDensityInstance.setParameter("cloudDensityInput", resources.cloudDiverse2d,
                resources.cloudSampler);
            cloudDensityInstance.setParameter("cloudRender0", 0.0f, 0.0f, 1.0f, 0.0f);
            cloudDensityInstance.setParameter("cloudPresentationManaged", 1.0f);
            cloudReconstructInstance.setParameter("currentTrace",
                resources.cloudDiverse2d, resources.cloudSampler);
            cloudReconstructInstance.setParameter("currentMetadata",
                resources.cloudDiverse2d, resources.cloudSampler);
            cloudReconstructInstance.setParameter("previousResolved",
                resources.cloudDiverse2d, resources.cloudSampler);
            cloudReconstructInstance.setParameter("previousMetadata",
                resources.cloudDiverse2d, resources.cloudSampler);
            cloudReconstructInstance.setParameter("currentTexelSize", 1.0f, 1.0f);
            setIdentityMatrix(cloudPreviousViewProjection);
            cloudReconstructInstance.setParameter("previousViewProjection",
                MaterialInstance.FloatElement.MAT4,
                cloudPreviousViewProjection, 0, 1);
            cloudReconstructInstance.setParameter(
                "previousCameraPositionMeters", 0.0f, 0.0f, 0.0f);
            cloudReconstructInstance.setParameter(
                "historyCloudOffsetKm", 0.0f, 0.0f, 0.0f);
            cloudReconstructInstance.setParameter(
                "temporalControl", 0.0f, 0.0f, 0.0f, 0.0f);
            // Filament uses reverse-Z. The device-domain material converts OpenGL clip Z with
            // z = z * -0.5 + 0.5, therefore an input Z of 1.0 lands at the far plane (0.0).
            // The old FLOAT2 buffer supplied an implicit Z of 0.0, placing the sky at 0.5 and
            // depth-testing it in front of distant opaque stage geometry.
            FloatBuffer vertices = ByteBuffer.allocateDirect(9 * 4).order(ByteOrder.nativeOrder()).asFloatBuffer();
            vertices.put(-1.0f).put(-1.0f).put(1.0f)
                .put(3.0f).put(-1.0f).put(1.0f)
                .put(-1.0f).put(3.0f).put(1.0f).flip();
            ShortBuffer indices = ByteBuffer.allocateDirect(3 * 2).order(ByteOrder.nativeOrder()).asShortBuffer();
            indices.put((short)0).put((short)1).put((short)2).flip();
            vertexBuffer = new VertexBuffer.Builder().vertexCount(3).bufferCount(1)
                .attribute(VertexBuffer.VertexAttribute.POSITION, 0, VertexBuffer.AttributeType.FLOAT3, 0, 12)
                .build(engine);
            vertexBuffer.setBufferAt(engine, 0, vertices);
            indexBuffer = new IndexBuffer.Builder().indexCount(3)
                .bufferType(IndexBuffer.Builder.IndexType.USHORT).build(engine);
            indexBuffer.setBuffer(engine, indices);
            entity = EntityManager.get().create();
            new RenderableManager.Builder(1)
                .geometry(0, RenderableManager.PrimitiveType.TRIANGLES, vertexBuffer, indexBuffer)
                .material(0, instance)
                .culling(false)
                .castShadows(false)
                .receiveShadows(false)
                .priority(7)
                .build(engine, entity);
            scene.addEntity(entity);
            renderableInstance = engine.getRenderableManager().getInstance(entity);
            cloudPassScene = engine.createScene();
            cloudPassView = engine.createView();
            cloudPassView.setName("SOLUM_P63_10_CloudComposite");
            cloudPassView.setScene(cloudPassScene);
            cloudPassView.setPostProcessingEnabled(false);
            cloudPassView.setShadowingEnabled(false);
            cloudPassView.setFrustumCullingEnabled(false);
            // This standalone View stores a complete RGBA data field. Material alpha is Cloud
            // opacity for the later explicit composite, not a request to blend this pass into its
            // own target. Keeping both View and material opaque preserves the channels verbatim.
            cloudPassView.setBlendMode(View.BlendMode.OPAQUE);
            cloudPassEntity = EntityManager.get().create();
            new RenderableManager.Builder(1)
                .geometry(0, RenderableManager.PrimitiveType.TRIANGLES,
                    vertexBuffer, indexBuffer)
                .material(0, cloudPassInstance)
                .culling(false)
                .castShadows(false)
                .receiveShadows(false)
                .priority(7)
                .build(engine, cloudPassEntity);
            cloudPassScene.addEntity(cloudPassEntity);
            cloudDensityScene = engine.createScene();
            cloudDensityView = engine.createView();
            cloudDensityView.setName("SOLUM_P63_10_CloudDensityTrace");
            cloudDensityView.setScene(cloudDensityScene);
            cloudDensityView.setPostProcessingEnabled(false);
            cloudDensityView.setShadowingEnabled(false);
            cloudDensityView.setFrustumCullingEnabled(false);
            cloudDensityEntity = EntityManager.get().create();
            new RenderableManager.Builder(1)
                .geometry(0, RenderableManager.PrimitiveType.TRIANGLES,
                    vertexBuffer, indexBuffer)
                .material(0, cloudDensityInstance)
                .culling(false)
                .castShadows(false)
                .receiveShadows(false)
                .priority(7)
                .build(engine, cloudDensityEntity);
            cloudDensityScene.addEntity(cloudDensityEntity);
            cloudReconstructScene = engine.createScene();
            cloudReconstructView = engine.createView();
            cloudReconstructView.setName("SOLUM_P63_10_CloudMotionDepthReconstruct");
            cloudReconstructView.setScene(cloudReconstructScene);
            cloudReconstructView.setPostProcessingEnabled(false);
            cloudReconstructView.setShadowingEnabled(false);
            cloudReconstructView.setFrustumCullingEnabled(false);
            cloudReconstructEntity = EntityManager.get().create();
            new RenderableManager.Builder(1)
                .geometry(0, RenderableManager.PrimitiveType.TRIANGLES,
                    vertexBuffer, indexBuffer)
                .material(0, cloudReconstructInstance)
                .culling(false)
                .castShadows(false)
                .receiveShadows(false)
                .priority(7)
                .build(engine, cloudReconstructEntity);
            cloudReconstructScene.addEntity(cloudReconstructEntity);
            setActive(false);
            available = renderableInstance != 0;
            lastError = available ? "none" : "renderable_instance_missing";
        } catch (Throwable error) {
            lastError = "material_initialize_failed_" + safe(error);
            available = false;
            releasePartialAfterFailure();
        }
    }

    private void bindResources(MaterialInstance target) {
        target.setParameter("moonAlbedo", resources.moonAlbedo, resources.moonSampler);
        target.setParameter("moonNormal", resources.moonNormal, resources.moonSampler);
        target.setParameter("tilingStars", resources.tilingStars, resources.starSampler);
        target.setParameter("starsNoise", resources.starsNoise, resources.starSampler);
        if (target == instance) {
            // The visible sky owns only samplers it actually reads. Volume payloads belong to
            // the independent Cloud trace materials; binding their unused declarations here
            // exceeded Filament mobile's 12-sampler feature-level limit.
            target.setParameter("cloudDiverse", resources.cloudDiverse2d,
                resources.cloudSampler);
            target.setParameter("cloudComposite", resources.cloudDiverse2d,
                resources.cloudSampler);
            target.setParameter("cloudMetadata", resources.cloudDiverse2d,
                resources.cloudSampler);
            target.setParameter("auroraShape", resources.auroraShape,
                resources.cloudSampler);
            return;
        }
        target.setParameter("cloudFormationVolume", resources.cloudFormationVolume,
            resources.cloudVolumeSampler);
        target.setParameter("cloudErosionVolume", resources.cloudErosionVolume,
            resources.cloudVolumeSampler);
        target.setParameter("cloudProfile", resources.cloudProfile,
            resources.cloudProfileSampler);
        target.setParameter("cloudTurbulence", resources.cloudTurbulence2d,
            resources.cloudSampler);
        target.setParameter("cloudWorldOccupancyR", resources.cloudWorldOccupancyR,
            resources.cloudWorldOccupancySampler);
        target.setParameter("cloudDensityInput", resources.cloudDiverse2d,
            resources.cloudSampler);
        target.setParameter("cloudComposite", resources.cloudDiverse2d,
            resources.cloudSampler);
        target.setParameter("auroraShape", resources.auroraShape, resources.cloudSampler);
    }

    private void ensureAtmosphereAerialLut(SolumAnalyticSkyState state) {
        if (instance == null || resources == null || state == null
                || !state.udsAtmosphereControlValues) {
            atmosphereAerialLutStatus = "ANALYTIC_FOUR_SAMPLE_ROLLBACK";
            if (instance != null && resources != null) {
                instance.setParameter("atmosphereAerialLut",
                    resources.cloudDiverse2d, resources.cloudSampler);
                instance.setParameter("atmosphereAerialLutControl",
                    0.0f, SolumUdsAerialTransmittanceLut.MAX_DEPTH_KM,
                    SolumUdsAerialTransmittanceLut.MIN_ELEVATION_SIN,
                    SolumUdsAerialTransmittanceLut.MAX_ELEVATION_SIN);
            }
            publishAtmosphereAerialLutState(state);
            return;
        }
        long signature = atmosphereAerialLutSignature(state);
        try {
            if (atmosphereAerialLutTexture == null) {
                atmosphereAerialLutTexture = new Texture.Builder()
                    .width(SolumUdsAerialTransmittanceLut.WIDTH)
                    .height(SolumUdsAerialTransmittanceLut.HEIGHT)
                    .levels(1)
                    .sampler(Texture.Sampler.SAMPLER_2D)
                    .format(Texture.InternalFormat.RGBA16F)
                    .usage(Texture.Usage.SAMPLEABLE | Texture.Usage.UPLOADABLE)
                    .build(engine);
            }
            if (signature != atmosphereAerialLutSignature) {
                SolumUdsAerialTransmittanceLut.fill(
                    state, atmosphereAerialLutScratch);
                FloatBuffer pixels = ByteBuffer.allocateDirect(
                    atmosphereAerialLutScratch.length * Float.BYTES)
                    .order(ByteOrder.nativeOrder()).asFloatBuffer();
                pixels.put(atmosphereAerialLutScratch).flip();
                atmosphereAerialLutTexture.setImage(engine, 0,
                    new Texture.PixelBufferDescriptor(
                        pixels, Texture.Format.RGBA, Texture.Type.FLOAT, 1));
                atmosphereAerialLutSignature = signature;
                atmosphereAerialLutRevision++;
                atmosphereAerialLutUpdateCount++;
            }
            instance.setParameter("atmosphereAerialLut",
                atmosphereAerialLutTexture, atmosphereLutSampler);
            instance.setParameter("atmosphereAerialLutControl",
                1.0f, SolumUdsAerialTransmittanceLut.MAX_DEPTH_KM,
                SolumUdsAerialTransmittanceLut.MIN_ELEVATION_SIN,
                SolumUdsAerialTransmittanceLut.MAX_ELEVATION_SIN);
            atmosphereAerialLutStatus = SolumUdsAerialTransmittanceLut.STATUS;
        } catch (Throwable error) {
            atmosphereAerialLutStatus =
                "ANALYTIC_FOUR_SAMPLE_ROLLBACK_" + safe(error);
            instance.setParameter("atmosphereAerialLut",
                resources.cloudDiverse2d, resources.cloudSampler);
            instance.setParameter("atmosphereAerialLutControl",
                0.0f, SolumUdsAerialTransmittanceLut.MAX_DEPTH_KM,
                SolumUdsAerialTransmittanceLut.MIN_ELEVATION_SIN,
                SolumUdsAerialTransmittanceLut.MAX_ELEVATION_SIN);
        }
        publishAtmosphereAerialLutState(state);
    }

    private void publishAtmosphereAerialLutState(SolumAnalyticSkyState state) {
        state.atmosphereAerialLutStatus = atmosphereAerialLutStatus;
        state.atmosphereAerialLutRevision = atmosphereAerialLutRevision;
        state.atmosphereAerialLutUpdateCount = atmosphereAerialLutUpdateCount;
        state.atmosphereAerialLutBytes = atmosphereAerialLutTexture == null ? 0L
            : (long)SolumUdsAerialTransmittanceLut.WIDTH
                * SolumUdsAerialTransmittanceLut.HEIGHT * 8L;
    }

    private static long atmosphereAerialLutSignature(SolumAnalyticSkyState state) {
        long hash = 1469598103934665603L;
        for (int channel = 0; channel < 3; channel++) {
            hash = hashFloat(hash, state.udsAtmosphereRayleighCoefficients[channel]);
            hash = hashFloat(hash, state.udsAtmosphereMieCoefficients[channel]);
            hash = hashFloat(hash, state.udsAtmosphereAbsorptionColor[channel]);
        }
        return hashFloat(hash, state.udsAtmosphereAbsorptionIntensity);
    }

    private void applyUniforms(MaterialInstance instance, SolumAnalyticSkyState state) {
        instance.setParameter("sunDirection", state.sunDirection[0], state.sunDirection[1], state.sunDirection[2]);
        instance.setParameter("moonDirection", state.moonDirection[0], state.moonDirection[1], state.moonDirection[2]);
        instance.setParameter("moonToSunDirection", state.moonToSunDirection[0], state.moonToSunDirection[1], state.moonToSunDirection[2]);
        instance.setParameter("atmosphere0", state.turbidity, state.rayleigh, state.mie, state.mieG);
        instance.setParameter("atmosphere1", state.ozone, state.horizonHaze, state.nightFloor, state.horizonWarmth);
        instance.setParameter("atmosphereArt", state.sunsetSaturation, state.sunsetContrast, 0.0f, 0.0f);
        instance.setParameter("atmosphereUds0",
            state.udsNormalizedMieScatteringScale,
            state.udsCurrentMieAnisotropy,
            state.udsAtmosphereAbsorptionIntensity,
            state.udsAtmosphereControlValues ? 1.0f : 0.0f);
        instance.setParameter("atmosphereUds1",
            state.udsOvercastLuminanceBoost * state.udsDaylightRadianceScale,
            0.0f, 0.0f, 0.0f);
        instance.setParameter("atmosphereUdsRayleighCoefficients",
            state.udsAtmosphereRayleighCoefficients[0],
            state.udsAtmosphereRayleighCoefficients[1],
            state.udsAtmosphereRayleighCoefficients[2]);
        instance.setParameter("atmosphereUdsMieCoefficients",
            state.udsAtmosphereMieCoefficients[0],
            state.udsAtmosphereMieCoefficients[1],
            state.udsAtmosphereMieCoefficients[2]);
        instance.setParameter("atmosphereUdsAbsorptionColor",
            state.udsAtmosphereAbsorptionColor[0],
            state.udsAtmosphereAbsorptionColor[1],
            state.udsAtmosphereAbsorptionColor[2]);
        instance.setParameter("skyArtTint", state.skyArtTint[0], state.skyArtTint[1], state.skyArtTint[2]);
        if (instance == cloudPassInstance || instance == cloudDensityInstance) {
            // Reuse the same one-band dynamic diffuse owner that feeds Filament indirect light.
            // This is the bounded public-API replacement for UE's distant SkyLight contribution;
            // Rayleigh coefficients remain optical terms and are never used as incident radiance.
            instance.setParameter("cloudAtmosphereAmbient",
                state.cloudDistantSkyLight[0], state.cloudDistantSkyLight[1],
                state.cloudDistantSkyLight[2]);
            instance.setParameter("cloudSunIncidentRadiance",
                state.cloudSunIncidentRadiance[0],
                state.cloudSunIncidentRadiance[1],
                state.cloudSunIncidentRadiance[2]);
            instance.setParameter("cloudMoonIncidentRadiance",
                state.cloudMoonIncidentRadiance[0],
                state.cloudMoonIncidentRadiance[1],
                state.cloudMoonIncidentRadiance[2]);
            instance.setParameter("cloudAmbientIrradiance",
                state.cloudAmbientIrradiance[0],
                state.cloudAmbientIrradiance[1],
                state.cloudAmbientIrradiance[2]);
            instance.setParameter("cloudRadianceContract",
                SolumUdsCloudRadianceValues.CONTRACT_STATUS.equals(
                    state.cloudRadianceContractStatus) ? 1.0f : 0.0f);
            instance.setParameter("cloudSunScatteredLuminanceScale",
                state.cloudSunScatteredLuminanceScale[0],
                state.cloudSunScatteredLuminanceScale[1],
                state.cloudSunScatteredLuminanceScale[2]);
            instance.setParameter("cloudMoonScatteredLuminanceScale",
                state.cloudMoonScatteredLuminanceScale[0],
                state.cloudMoonScatteredLuminanceScale[1],
                state.cloudMoonScatteredLuminanceScale[2]);
            cloudSunTransmittance(state, cloudSunTransmittanceScratch);
            instance.setParameter("cloudSunTransmittance",
                cloudSunTransmittanceScratch[0],
                cloudSunTransmittanceScratch[1],
                cloudSunTransmittanceScratch[2]);
            instance.setParameter("cloudLayer2A",
                state.udsCloudTwoLayers ? 1.0f : 0.0f,
                state.udsCloudFirstLayerHeightKm,
                state.udsCloudTotalLayerHeightKm,
                state.udsCloudLayerScale);
            instance.setParameter("cloudLayer2B",
                state.udsCloudLayer2ScaleX,
                state.udsCloudLayer2ScaleY,
                state.udsCloudLayer2Density,
                state.udsCloudLayer2CoverageScale);
            instance.setParameter("cloudLayer2C",
                state.udsCloudLayer2MipOffset,
                state.udsCloudLayer2ExtinctionScale,
                state.udsCloudDistanceBetweenLayersKm,
                state.udsCloudLayer2ViewSampleScaleMultiplier);
            instance.setParameter("cloudViewSampling0",
                state.udsCloudCurrentViewSampleScale,
                state.udsCloudRequestedViewSampleCountMax,
                state.udsCloudDistanceToSampleMaxCountKm,
                state.udsCloudMobileSampleCountCap);
            instance.setParameter("cloudViewSampling1",
                state.udsCloudCurrentMaxTraceDistanceKm,
                state.udsCloudInsideOutsideLayer,
                0.0f, 0.0f);
        }

        float sunRadius = state.udsExactSunValues ? state.sunRadiusRadians
            : (float)Math.toRadians(state.sunAngularDiameterDegrees * 0.5f);
        instance.setParameter("sun0", sunRadius, state.sunDiscLuminanceNits, state.sunLimbDarkening,
            state.analyticSun && isolationMode.sun ? 1.0f : 0.0f);
        instance.setParameter("sun1", state.sunHaloSize, state.sunHaloFalloff,
            state.sunBloomContribution, state.sunExposureWeight);
        instance.setParameter("sunTint", state.sunTint[0], state.sunTint[1], state.sunTint[2]);
        instance.setParameter("sunLightTint",
            state.sunLightTint[0], state.sunLightTint[1], state.sunLightTint[2]);
        instance.setParameter("sunEmissiveGain", state.sunEmissiveGain);
        instance.setParameter("sunDiscVisibility", state.sunDiscVisibility);
        instance.setParameter("sunExactValues", state.udsExactSunValues ? 1.0f : 0.0f);

        float moonRadius = (float)Math.toRadians(state.moonAngularDiameterDegrees * 0.5f);
        instance.setParameter("moonXAxis",
            state.moonXAxis[0], state.moonXAxis[1], state.moonXAxis[2]);
        instance.setParameter("moonPhaseVector",
            state.moonPhaseVector[0], state.moonPhaseVector[1],
            state.moonPhaseVector[2]);
        instance.setParameter("moon0", moonRadius, state.moonVisualLuminanceNits, state.moonEarthshine,
            state.analyticMoon && isolationMode.moon ? 1.0f : 0.0f);
        instance.setParameter("moon1", state.moonNormalStrength, state.moonHalo,
            state.moonGlowScale, 0.0f);
        instance.setParameter("moonTint", state.moonTint[0], state.moonTint[1], state.moonTint[2]);
        instance.setParameter("moonLightTint",
            state.moonLightTint[0], state.moonLightTint[1], state.moonLightTint[2]);
        instance.setParameter("moonExact0", state.moonScaleRadiansUds,
            state.moonMaterialIntensity, state.moonTerminatorSharpness,
            state.moonDarkSideBrightness);
        instance.setParameter("moonExactValues",
            state.udsExactMoonValues ? 1.0f : 0.0f);

        instance.setParameter("stars0", state.starDensity, state.starBrightness,
            state.starLimitingMagnitude, state.starSize);
        instance.setParameter("stars1", state.starTwinkle, state.milkyWayIntensity,
            state.milkyWaySaturation,
            state.analyticStars && isolationMode.stars ? 1.0f : 0.0f);
        instance.setParameter("starTint", state.starTint[0], state.starTint[1], state.starTint[2]);
        instance.setParameter("siderealRotation", state.siderealRotationDegrees);
        instance.setParameter("starUds0", state.udsStarTiling, state.udsStarSpeed,
            state.udsStarPhase, state.udsStarSunAngleTurns);
        instance.setParameter("starUds1", state.udsStarIntensity,
            state.udsStarDaytimeIntensity, state.udsStarTwinkleAmount,
            state.udsStarTwinkleSpeed);
        instance.setParameter("starExactValues",
            state.udsExactStarValues ? 1.0f : 0.0f);
        instance.setParameter("udsNightFilter", state.udsAtmosphereNightFilter);
        instance.setParameter("udsNightFilteredBrightness",
            state.udsNightFilteredNightBrightness);
        instance.setParameter("starTextureAvailable", resources.starTextureAvailable);
        instance.setParameter("cloudTextureAvailable", resources.cloudTextureAvailable);

        instance.setParameter("cloud0", state.cloudCoverage, state.cloudDensity, state.cloudSoftness,
            state.analyticClouds && isolationMode.clouds ? 1.0f : 0.0f);
        instance.setParameter("cloud1", state.cloudHeightKm, state.cloudThicknessKm,
            state.cloudErosion, state.cloudWindSpeed);
        instance.setParameter("cloud2", state.cloudEvolution, state.cloudSilverLining,
            state.cloudBrightness, SolumAnalyticSkyMaterial.qualityIndex(state.cloudQuality));
        instance.setParameter("cloud3", state.cloudTypeIndex, state.cloudWindDirectionRadians,
            state.cloudShadowStrength, state.lightShaftStrength);
        instance.setParameter("cloudModeDerivatives",
            state.using2dDynamicClouds ? 1.0f : 0.0f,
            state.usingVolumetricClouds ? 1.0f : 0.0f);
        instance.setParameter("cloudPresentationManaged",
            state.usingVolumetricClouds && isolationMode.clouds ? 1.0f : 0.0f);
        instance.setParameter("cloudExact0", state.udsCloudCoverage,
            state.udsCloudBaseFormationScaleKm,
            state.udsCloudHighSubnoiseScaleXKm,
            state.udsCloudHighSubnoiseScaleZKm);
        instance.setParameter("cloudExact1", state.udsCloudErosionIntensity,
            state.udsCloudTransportExtinctionPerMeter, state.udsCloudHighFrequencyNoise,
            state.udsCloudMacroScale);
        instance.setParameter("cloudExact2", state.udsCloudMacroVariation,
            state.udsCloudMultiscatteringPhase1,
            state.udsCloudMultiscatteringPhase2,
            state.udsCloudMultiscatteringLightIntensity);
        instance.setParameter("cloudExact3",
            state.udsCloudMultiscatteringLightOcclusion,
            state.udsCloudPhaseBlend,
            state.udsExactCloudValues ? 1.0f : 0.0f,
            state.udsCloudMultiscatteringEccentricity);
        // cloudExact4.z carries the exact `2D Overcast Turbulence` amplitude; the payload
        // availability gate in .w keeps the term fail-closed when the exact texture is absent.
        instance.setParameter("cloudExact4", state.udsCloudFormationZShift,
            state.udsCloudHighFrequencyDistortion,
            state.udsCloudOvercastTurbulence,
            resources == null ? 0.0f : resources.cloudTurbulenceAvailable);
        instance.setParameter("cloudExact5", state.udsCloudInnerEmitLimit,
            state.udsCloudMipLevel, state.udsCloudCurrentMacroVariation, 0.0f);
        SolumUdsCloudValues.packUePositionKmForFilamentShader(
            state.udsCloudPositionXKm,
            state.udsCloudPositionYKm,
            state.udsCloudPositionZKm,
            mappedCloudPositionScratch);
        state.udsCloudPositionFilamentXKm = mappedCloudPositionScratch[0];
        state.udsCloudPositionFilamentZKm = mappedCloudPositionScratch[1];
        state.udsCloudPositionFilamentYKm = mappedCloudPositionScratch[2];
        state.udsCloudPositionMappingStatus =
            "VERIFIED_UE_XYZ_TO_FILAMENT_Y_Z_NEGATIVE_X"
                + "_PACKED_SHADER_XZ_VERTICAL_Y";
        instance.setParameter("cloudExact6",
            mappedCloudPositionScratch[0], mappedCloudPositionScratch[1],
            mappedCloudPositionScratch[2], state.udsCloudsBTime);
        instance.setParameter("cloudOptical0",
            state.udsCloudAlbedo[0], state.udsCloudAlbedo[1],
            state.udsCloudAlbedo[2],
            state.udsExactCloudOpticalValues ? 1.0f : 0.0f);
        instance.setParameter("cloudOptical1",
            state.udsCloudDirectionalLightDimming,
            state.udsCloudDirectionalInscattering,
            state.udsCloudSceneLightingBrightness,
            state.udsCloudScaledDirectionalBalance);
        instance.setParameter("cloudTransport0",
            state.udsCloudShadowTracingDistanceKm,
            (float)state.udsCloudShadowSampleCount,
            state.udsCloudStopTracingTransmittance,
            SolumUdsCloudTransportValues.CONTRACT_STATUS.equals(
                state.cloudTransportFormulaStatus) ? 1.0f : 0.0f);
        instance.setParameter("cloudSampling0", 0.0f, 0.0f, 0.0f, 0.0f);
        // Exact Sun_Highlight_Radius / Sun_Highlight_Intensity / Shine_Intensity stay evaluated
        // in state, but their verified owner is the missing Cloud_Layer lighting/composite pass.
        // Do not cross-bind them to the analytic atmosphere while that pass is incomplete.
        instance.setParameter("celestialLight", state.sunLightLux, state.moonLightLux,
            state.cloudShadowStrength, state.lightShaftStrength);
        instance.setParameter("weather0", state.weatherRain, state.weatherSnow,
            state.weatherDust, state.lightningFlash);
        instance.setParameter("cloudArtTint", state.cloudArtTint[0], state.cloudArtTint[1], state.cloudArtTint[2]);
        instance.setParameter("cloudEmissiveTop", state.cloudEmissiveTop[0],
            state.cloudEmissiveTop[1], state.cloudEmissiveTop[2]);
        instance.setParameter("cloudEmissiveBottom", state.cloudEmissiveBottom[0],
            state.cloudEmissiveBottom[1], state.cloudEmissiveBottom[2]);
        instance.setParameter("aurora0",
            state.udsAuroraEnabled && isolationMode.aurora ? 1.0f : 0.0f,
            state.udsAuroraCurrentIntensity, state.udsAuroraTextureScale,
            state.udsAuroraSpeed);
        instance.setParameter("aurora1", state.udsAuroraShapeChangeSpeed,
            state.udsAuroraPhase, state.udsAuroraMaskExponent,
            resources.auroraTextureAvailable);
        instance.setParameter("aurora2", state.udsAuroraMaxSamples,
            state.udsAuroraSampleStepSize,
            resources == null ? 0.0f : resources.cloudDiverseAvailable,
            0.0f);
        instance.setParameter("auroraColor1", state.udsAuroraColor1[0],
            state.udsAuroraColor1[1], state.udsAuroraColor1[2]);
        instance.setParameter("auroraColor2", state.udsAuroraColor2[0],
            state.udsAuroraColor2[1], state.udsAuroraColor2[2]);
        instance.setParameter("auroraColor3", state.udsAuroraColor3[0],
            state.udsAuroraColor3[1], state.udsAuroraColor3[2]);
        instance.setParameter("elapsedSeconds", state.elapsedSeconds);
    }

    private boolean renderCloudDensityProbeInsideAcceptedFrame(
            Renderer renderer, Camera camera, int surfaceWidth, int surfaceHeight) {
        if (!isolationMode.sky || !isolationMode.cloudDensityProbe
                || lastState == null || !lastState.analyticClouds) {
            updateCloudDensityState(lastState, "CLOUD_V3_METADATA_PROBE_NOT_REQUESTED");
            return false;
        }
        if (!available || !active || cloudDensityInstance == null
                || cloudDensityView == null || renderer == null || camera == null
                || surfaceWidth <= 0 || surfaceHeight <= 0) {
            updateCloudDensityState(lastState,
                "CLOUD_V3_METADATA_PROBE_DEPENDENCIES_NOT_READY");
            return false;
        }
        try {
            ensureCloudDensityTarget(surfaceWidth, surfaceHeight);
            cloudDensityView.setCamera(camera);
            long densityStartNs = beginPerformanceMarker(
                "SOLUM.Cloud.DensityProbeCpuSubmit");
            try {
                renderer.render(cloudDensityView);
            } finally {
                cloudDensitySubmitNanos += endPerformanceMarker(densityStartNs);
                if (densityStartNs > 0L) cloudDensitySubmitCalls++;
            }
            cloudDensityVersion++;
            lastError = "none";
            updateCloudDensityState(lastState,
                "CLOUD_V3_FRONT_MEAN_DEPTH_OPACITY_RGBA16F_DEVICE_PENDING");
            return true;
        } catch (Throwable error) {
            lastError = "density_prepass_failed_" + safe(error);
            updateCloudDensityState(lastState, lastError);
            return false;
        }
    }

    private void ensureCloudDensityTarget(int surfaceWidth, int surfaceHeight) {
        int width = Math.max(1, (surfaceWidth + 3) / 4);
        int height = Math.max(1, (surfaceHeight + 3) / 4);
        if (cloudDensityTargets[0] != null && cloudDensityTextures[0] != null
                && cloudDensityTargets[1] != null && cloudDensityTextures[1] != null
                && cloudDensityWidth == width && cloudDensityHeight == height) {
            return;
        }
        destroyCloudDensityTarget();
        for (int index = 0; index < cloudDensityTextures.length; index++) {
            cloudDensityTextures[index] = new Texture.Builder()
                .width(width)
                .height(height)
                .levels(1)
                .sampler(Texture.Sampler.SAMPLER_2D)
                .format(Texture.InternalFormat.RGBA16F)
                .usage(Texture.Usage.COLOR_ATTACHMENT | Texture.Usage.SAMPLEABLE
                    | Texture.Usage.BLIT_SRC)
                .build(engine);
            cloudDensityTargets[index] = new RenderTarget.Builder()
                .texture(RenderTarget.AttachmentPoint.COLOR,
                    cloudDensityTextures[index])
                .build(engine);
        }
        cloudDensityView.setRenderTarget(cloudDensityTargets[0]);
        cloudDensityView.setViewport(new Viewport(0, 0, width, height));
        cloudDensityWidth = width;
        cloudDensityHeight = height;
    }

    private void updateCloudDensityState(
            SolumAnalyticSkyState state, String status) {
        if (state == null) return;
        state.cloudDensityPassStatus = status;
        state.cloudDensityPassWidth = cloudDensityWidth;
        state.cloudDensityPassHeight = cloudDensityHeight;
        state.cloudDensityPassVersion = cloudDensityVersion;
        if (isolationMode.cloudDensityProbe && cloudDensityVersion > 0) {
            state.cloudCompositeStatus =
                "CLOUD_V3_METADATA_ONLY_NO_LIGHTING_OR_COMPOSITE_BY_DESIGN";
            state.cloudTraceMaterialVariant =
                "cloud_density_compile_time_prepass_no_atmosphere_or_celestial";
            state.sharedCloudTransmittance = false;
            state.activeRenderer = "SOLUM_ANALYTIC_SKY_CLOUD_V3_METADATA_ONLY";
            state.skyDrawCalls = 2;
        }
    }

    private void ensureCloudComposite(int surfaceWidth, int surfaceHeight) {
        int traceWidth = Math.max(1, (surfaceWidth + 3) / 4);
        int traceHeight = Math.max(1, (surfaceHeight + 3) / 4);
        int resolvedWidth = Math.max(1, (surfaceWidth + 1) / 2);
        int resolvedHeight = Math.max(1, (surfaceHeight + 1) / 2);
        if (cloudCompositeTarget != null && cloudCompositeTexture != null
                && cloudDensityTargets[0] != null && cloudDensityTextures[0] != null
                && cloudDensityTargets[1] != null && cloudDensityTextures[1] != null
                && cloudResolvedTargets[0] != null && cloudResolvedTextures[0] != null
                && cloudResolvedTargets[1] != null && cloudResolvedTextures[1] != null
                && cloudTraceWidth == traceWidth && cloudTraceHeight == traceHeight
                && cloudCompositeWidth == resolvedWidth
                && cloudCompositeHeight == resolvedHeight) {
            return;
        }
        destroyCloudCompositeTarget();
        ensureCloudDensityTarget(surfaceWidth, surfaceHeight);
        cloudCompositeTexture = new Texture.Builder()
            .width(traceWidth)
            .height(traceHeight)
            .levels(1)
            .sampler(Texture.Sampler.SAMPLER_2D)
            .format(Texture.InternalFormat.RGBA16F)
            .usage(Texture.Usage.COLOR_ATTACHMENT | Texture.Usage.SAMPLEABLE
                | Texture.Usage.BLIT_SRC)
            .build(engine);
        cloudCompositeTarget = new RenderTarget.Builder()
            .texture(RenderTarget.AttachmentPoint.COLOR, cloudCompositeTexture)
            .build(engine);
        cloudPassView.setRenderTarget(cloudCompositeTarget);
        cloudPassView.setViewport(new Viewport(0, 0, traceWidth, traceHeight));
        for (int index = 0; index < cloudResolvedTextures.length; index++) {
            cloudResolvedTextures[index] = new Texture.Builder()
                .width(resolvedWidth)
                .height(resolvedHeight)
                .levels(1)
                .sampler(Texture.Sampler.SAMPLER_2D)
                .format(Texture.InternalFormat.RGBA16F)
                .usage(Texture.Usage.COLOR_ATTACHMENT | Texture.Usage.SAMPLEABLE
                    | Texture.Usage.BLIT_SRC)
                .build(engine);
            cloudResolvedTargets[index] = new RenderTarget.Builder()
                .texture(RenderTarget.AttachmentPoint.COLOR,
                    cloudResolvedTextures[index])
                .build(engine);
        }
        cloudReconstructView.setRenderTarget(cloudResolvedTargets[0]);
        cloudReconstructView.setViewport(
            new Viewport(0, 0, resolvedWidth, resolvedHeight));
        cloudTraceWidth = traceWidth;
        cloudTraceHeight = traceHeight;
        cloudCompositeWidth = resolvedWidth;
        cloudCompositeHeight = resolvedHeight;
        resetCloudHistory();
    }

    private boolean captureCloudCamera(Camera camera) {
        camera.getViewMatrix(cloudCurrentView);
        camera.getProjectionMatrix(cloudCurrentProjection);
        camera.getPosition(cloudCurrentCameraPosition);
        camera.getForwardVector(cloudCurrentCameraForward);
        updateCloudObservedCameraRevision();
        boolean cut = !cloudHistoryCameraValid;
        if (!cut) {
            float dx = cloudCurrentCameraPosition[0] - cloudHistoryCameraPosition[0];
            float dy = cloudCurrentCameraPosition[1] - cloudHistoryCameraPosition[1];
            float dz = cloudCurrentCameraPosition[2] - cloudHistoryCameraPosition[2];
            float translationMeters = (float)Math.sqrt(dx * dx + dy * dy + dz * dz);
            float facing = cloudCurrentCameraForward[0] * cloudHistoryCameraForward[0]
                + cloudCurrentCameraForward[1] * cloudHistoryCameraForward[1]
                + cloudCurrentCameraForward[2] * cloudHistoryCameraForward[2];
            if (!Float.isFinite(translationMeters) || translationMeters > 50.0f
                    || !Float.isFinite(facing) || facing < 0.80f) {
                cut = true;
            }
        }
        if (!cut) {
            for (int index = 0; index < 16; index++) {
                if (!Float.isFinite(cloudCurrentView[index])
                        || !Double.isFinite(cloudCurrentProjection[index])
                        || Math.abs(cloudCurrentProjection[index]
                            - cloudHistoryProjection[index]) > 0.02) {
                    cut = true;
                    break;
                }
            }
        }
        return cut;
    }

    private void updateCloudObservedCameraRevision() {
        boolean changed = !cloudObservedCameraValid;
        if (!changed) {
            for (int index = 0; index < 16; index++) {
                if (Float.floatToIntBits(cloudCurrentView[index])
                            != Float.floatToIntBits(cloudObservedView[index])
                        || Double.doubleToLongBits(cloudCurrentProjection[index])
                            != Double.doubleToLongBits(cloudObservedProjection[index])) {
                    changed = true;
                    break;
                }
            }
        }
        if (!changed) {
            for (int index = 0; index < 3; index++) {
                if (Float.floatToIntBits(cloudCurrentCameraPosition[index])
                            != Float.floatToIntBits(cloudObservedCameraPosition[index])
                        || Float.floatToIntBits(cloudCurrentCameraForward[index])
                            != Float.floatToIntBits(cloudObservedCameraForward[index])) {
                    changed = true;
                    break;
                }
            }
        }
        if (changed) cloudCurrentCameraRevision++;
        System.arraycopy(cloudCurrentView, 0, cloudObservedView, 0, 16);
        System.arraycopy(cloudCurrentProjection, 0, cloudObservedProjection, 0, 16);
        System.arraycopy(cloudCurrentCameraPosition, 0,
            cloudObservedCameraPosition, 0, 3);
        System.arraycopy(cloudCurrentCameraForward, 0,
            cloudObservedCameraForward, 0, 3);
        cloudObservedCameraValid = true;
    }

    private void captureCurrentCloudPosition(SolumAnalyticSkyState state) {
        if (state == null) {
            cloudCurrentPositionKm[0] = 0.0f;
            cloudCurrentPositionKm[1] = 0.0f;
            cloudCurrentPositionKm[2] = 0.0f;
            return;
        }
        SolumUdsCloudValues.packUePositionKmForFilamentShader(
            state.udsCloudPositionXKm,
            state.udsCloudPositionYKm,
            state.udsCloudPositionZKm,
            cloudCurrentPositionKm);
    }

    private void commitCloudCamera() {
        System.arraycopy(cloudCurrentView, 0, cloudHistoryView, 0, 16);
        System.arraycopy(cloudCurrentProjection, 0, cloudHistoryProjection, 0, 16);
        System.arraycopy(cloudCurrentCameraPosition, 0,
            cloudHistoryCameraPosition, 0, 3);
        System.arraycopy(cloudCurrentCameraForward, 0,
            cloudHistoryCameraForward, 0, 3);
        System.arraycopy(cloudCurrentPositionKm, 0,
            cloudHistoryPositionKm, 0, 3);
        cloudHistoryFormationTime = lastState == null
            ? 0.0f : lastState.udsCloudsBTime;
        cloudHistoryCameraValid = true;
    }

    /** Column-major previous clip matrix matching Filament/Android camera conventions. */
    static void multiplyProjectionView(
            double[] projection, float[] view, float[] output) {
        if (projection == null || projection.length < 16
                || view == null || view.length < 16
                || output == null || output.length < 16) {
            throw new IllegalArgumentException("cloud_history_matrix_bounds");
        }
        for (int column = 0; column < 4; column++) {
            for (int row = 0; row < 4; row++) {
                double value = 0.0;
                for (int index = 0; index < 4; index++) {
                    value += projection[index * 4 + row]
                        * view[column * 4 + index];
                }
                output[column * 4 + row] = Double.isFinite(value)
                    ? (float)value : 0.0f;
            }
        }
    }

    private static void setIdentityMatrix(float[] matrix) {
        if (matrix == null || matrix.length < 16) {
            throw new IllegalArgumentException("cloud_history_identity_bounds");
        }
        for (int index = 0; index < 16; index++) matrix[index] = 0.0f;
        matrix[0] = 1.0f;
        matrix[5] = 1.0f;
        matrix[10] = 1.0f;
        matrix[15] = 1.0f;
    }

    /** Source mode semantics select an honest mobile history response, not UE numeric parity. */
    static float mobileHistoryWeightForMode(int renderingMode) {
        switch (SolumUdsCloudViewSamplingValues.clampRenderingMode(renderingMode)) {
            case 1: return 0.55f;
            case 2: return 0.72f;
            case 3: return 0.92f;
            default: return 0.88f;
        }
    }

    private void resetCloudHistory() {
        cloudTemporalWriteIndex = -1;
        cloudTemporalValidFrames = 0;
        cloudCompositeReady = false;
        cloudPresentationSnapshotValid = false;
        cloudTemporalHistoryUsed = false;
        cloudTemporalSamplePhase = 0.0f;
        cloudTemporalHistoryStatus = "RESET_CAMERA_STATE_OR_TARGET";
        cloudTemporalResetCount++;
        cloudHistoryCameraValid = false;
        cloudFrequencyGovernor.reset("cloud_history");
    }

    private boolean cloudCameraStableForFrequencyReuse() {
        if (!cloudHistoryCameraValid) {
            cloudCameraStableFailureReason = "HISTORY_CAMERA_INVALID";
            return false;
        }
        float dx = cloudCurrentCameraPosition[0] - cloudHistoryCameraPosition[0];
        float dy = cloudCurrentCameraPosition[1] - cloudHistoryCameraPosition[1];
        float dz = cloudCurrentCameraPosition[2] - cloudHistoryCameraPosition[2];
        float translationSquared = dx * dx + dy * dy + dz * dz;
        if (!Float.isFinite(translationSquared) || translationSquared > 0.000004f) {
            cloudCameraStableFailureReason = "CAMERA_TRANSLATION_CHANGED";
            return false;
        }
        float facing = cloudCurrentCameraForward[0] * cloudHistoryCameraForward[0]
            + cloudCurrentCameraForward[1] * cloudHistoryCameraForward[1]
            + cloudCurrentCameraForward[2] * cloudHistoryCameraForward[2];
        if (!Float.isFinite(facing) || facing < 0.999999f) {
            cloudCameraStableFailureReason = "CAMERA_FACING_CHANGED";
            return false;
        }
        for (int index = 0; index < 16; index++) {
            if (!Float.isFinite(cloudCurrentView[index])
                    || Math.abs(cloudCurrentView[index]
                        - cloudHistoryView[index]) > 0.0001f
                    || !Double.isFinite(cloudCurrentProjection[index])
                    || Math.abs(cloudCurrentProjection[index]
                        - cloudHistoryProjection[index]) > 0.000001) {
                cloudCameraStableFailureReason =
                    "VIEW_OR_PROJECTION_MATRIX_CHANGED";
                return false;
            }
        }
        cloudCameraStableFailureReason = "PASS_EXACT_CAMERA_STABLE";
        return true;
    }

    private static long cloudSchedulingSignature(SolumAnalyticSkyState state) {
        long hash = cloudStateSignature(state);
        for (int channel = 0; channel < 3; channel++) {
            hash = hashQuantized(hash, state.sunDirection[channel], 0.001f);
            hash = hashQuantized(hash, state.moonDirection[channel], 0.001f);
            hash = hashQuantized(hash, state.cloudEmissiveTop[channel], 0.002f);
            hash = hashQuantized(hash, state.cloudEmissiveBottom[channel], 0.002f);
            hash = hashQuantized(hash, state.cloudDistantSkyLight[channel], 0.002f);
        }
        hash = hashQuantized(hash, state.udsCloudPositionXKm, 0.01f);
        hash = hashQuantized(hash, state.udsCloudPositionYKm, 0.01f);
        hash = hashQuantized(hash, state.udsCloudPositionZKm, 0.01f);
        hash = hashQuantized(hash, state.udsCloudsBTime, 0.01f);
        hash = hashLogQuantized(hash, state.sunLightLux);
        hash = hashLogQuantized(hash, state.moonLightLux);
        hash = hashQuantized(hash, state.weatherRain, 0.01f);
        hash = hashQuantized(hash, state.weatherSnow, 0.01f);
        hash = hashQuantized(hash, state.weatherDust, 0.01f);
        return hash;
    }

    /** Camera-independent semantic truth. CURRENT_VIEW matrices are intentionally absent. */
    private static long cloudWorldSemanticSignature(SolumAnalyticSkyState state) {
        long hash = cloudWeatherSignature(state);
        hash ^= cloudLightSignature(state);
        hash *= 1099511628211L;
        hash = hashQuantized(hash, state.lightningFlash, 0.001f);
        return hash;
    }

    private static long cloudWeatherSignature(SolumAnalyticSkyState state) {
        long hash = cloudStateSignature(state);
        hash = hashQuantized(hash, state.udsCloudPositionXKm, 0.001f);
        hash = hashQuantized(hash, state.udsCloudPositionYKm, 0.001f);
        hash = hashQuantized(hash, state.udsCloudPositionZKm, 0.001f);
        hash = hashQuantized(hash, state.udsCloudsBTime, 0.001f);
        hash = hashQuantized(hash, state.weatherRain, 0.001f);
        hash = hashQuantized(hash, state.weatherSnow, 0.001f);
        hash = hashQuantized(hash, state.weatherDust, 0.001f);
        return hash;
    }

    private static long cloudLightSignature(SolumAnalyticSkyState state) {
        long hash = 1469598103934665603L;
        for (int channel = 0; channel < 3; channel++) {
            hash = hashQuantized(hash, state.sunDirection[channel], 0.0001f);
            hash = hashQuantized(hash, state.moonDirection[channel], 0.0001f);
            hash = hashQuantized(hash, state.cloudSunIncidentRadiance[channel], 0.001f);
            hash = hashQuantized(hash, state.cloudMoonIncidentRadiance[channel], 0.001f);
            hash = hashQuantized(hash, state.cloudAmbientIrradiance[channel], 0.001f);
        }
        hash = hashLogQuantized(hash, state.sunLightLux);
        hash = hashLogQuantized(hash, state.moonLightLux);
        return hash;
    }

    private static long hashQuantized(long hash, float value, float step) {
        int quantized = Float.isFinite(value)
            ? Math.round(value / step) : Integer.MIN_VALUE;
        return (hash ^ quantized) * 1099511628211L;
    }

    private static long hashLogQuantized(long hash, float value) {
        float finite = Float.isFinite(value) ? Math.max(0.0f, value) : 0.0f;
        int quantized = Math.round((float)Math.log1p(finite) * 128.0f);
        return (hash ^ quantized) * 1099511628211L;
    }

    private static long cloudStateSignature(SolumAnalyticSkyState state) {
        // Invalidate only density/shape topology that motion/depth reconstruction cannot
        // reconcile. UDS advances Sun/Moon lighting, atmosphere, emissive curves, weather and
        // Cloud position continuously. Hashing those live values reset history on practically
        // every device frame (QA resetCount ~= compositeVersion), left validFrames at 1 and
        // exposed the quarter-resolution estimator as shimmer. Pass B still evaluates current
        // lighting every frame and the resolve neighbourhood-clamps retained radiance.
        long hash = 1469598103934665603L;
        hash = hashFloat(hash, state.cloudCoverage);
        hash = hashFloat(hash, state.cloudDensity);
        hash = hashFloat(hash, state.cloudSoftness);
        hash = hashFloat(hash, state.cloudHeightKm);
        hash = hashFloat(hash, state.cloudThicknessKm);
        hash = hashFloat(hash, state.cloudErosion);
        hash = hashFloat(hash, state.cloudWindSpeed);
        hash = hashFloat(hash, state.cloudEvolution);
        hash = hashFloat(hash, state.cloudBrightness);
        hash = hashFloat(hash, state.cloudTypeIndex);
        hash = hashFloat(hash, state.cloudWindDirectionRadians);
        hash = hashFloat(hash, state.udsCloudCoverage);
        hash = hashFloat(hash, state.udsCloudBaseFormationScaleKm);
        hash = hashFloat(hash, state.udsCloudHighSubnoiseScaleXKm);
        hash = hashFloat(hash, state.udsCloudHighSubnoiseScaleZKm);
        hash = hashFloat(hash, state.udsCloudErosionIntensity);
        hash = hashFloat(hash, state.udsCloudExtinctionScale);
        hash = hashFloat(hash, state.udsCloudHighFrequencyNoise);
        hash = hashFloat(hash, state.udsCloudMacroScale);
        hash = hashFloat(hash, state.udsCloudMacroVariation);
        hash = hashFloat(hash, state.udsCloudFormationZShift);
        hash = hashFloat(hash, state.udsCloudHighFrequencyDistortion);
        hash = hashFloat(hash, state.udsCloudOvercastTurbulence);
        hash = hashFloat(hash, state.udsCloudMipLevel);
        hash = hashFloat(hash, state.udsCloudInnerEmitLimit);
        hash = hashFloat(hash, state.udsCloudDistanceBetweenLayersKm);
        hash = hashFloat(hash, state.udsCloudLayerScale);
        hash = hashFloat(hash, state.udsCloudLayer2ScaleX);
        hash = hashFloat(hash, state.udsCloudLayer2ScaleY);
        hash = hashFloat(hash, state.udsCloudLayer2Density);
        hash = hashFloat(hash, state.udsCloudLayer2MipOffset);
        hash = hashFloat(hash, state.udsCloudLayer2ExtinctionScale);
        hash = hashFloat(hash, state.udsCloudCurrentViewSampleScale);
        hash = hashFloat(hash, state.udsCloudCurrentMaxTraceDistanceKm);
        hash = hashFloat(hash, state.udsCloudMobileSampleCountCap);
        hash = hashFloat(hash, state.cloudArtTint[0]);
        hash = hashFloat(hash, state.cloudArtTint[1]);
        hash = hashFloat(hash, state.cloudArtTint[2]);
        hash = hash * 1099511628211L + (state.analyticClouds ? 1 : 0);
        hash = hash * 1099511628211L + (state.udsExactCloudValues ? 1 : 0);
        hash = hash * 1099511628211L + (state.udsCloudTwoLayers ? 1 : 0);
        hash = hash * 1099511628211L + state.cloudQuality.hashCode();
        return hash;
    }

    private static long hashFloat(long hash, float value) {
        return (hash ^ Float.floatToIntBits(value)) * 1099511628211L;
    }

    private static Texture.PixelBufferDescriptor floatReadbackDescriptor(
            ByteBuffer pixels, Object callbackHandler, Runnable callback) {
        Texture.PixelBufferDescriptor descriptor =
            new Texture.PixelBufferDescriptor(
                pixels, Texture.Format.RGBA, Texture.Type.FLOAT, 1);
        descriptor.setCallback(callbackHandler, callback);
        return descriptor;
    }

    private void publishResolvedMetrics(SolumCloudPassMetrics.Result result) {
        cloudCompositeAlphaMin = result.minimum[3];
        cloudCompositeAlphaMean = result.mean[3];
        cloudCompositeAlphaMax = result.maximum[3];
        cloudCompositeOccupiedFraction = result.occupiedFraction;
        cloudCompositeRgbMean =
            (result.mean[0] + result.mean[1] + result.mean[2]) / 3.0f;
        cloudCompositeRgbMax = Math.max(
            result.maximum[0],
            Math.max(result.maximum[1], result.maximum[2]));
    }

    private void updateCloudPassVerdict(boolean failed) {
        if (failed || cloudDensityReadback == null
                || cloudLightingReadback == null
                || cloudTemporalReadback == null) {
            cloudCompositeReadbackStatus =
                "PARTIAL_OR_FAILED_FLOAT_READBACK_A_B_C";
            cloudPassReadbackVerdict =
                "BLOCKED_INCOMPLETE_PASS_LEVEL_FLOAT_TRUTH";
            return;
        }
        cloudCompositeReadbackStatus =
            "complete_rgba_float_from_rgba16f_stages_A_density_B_lighting_C_motion_depth_temporal";
        if (cloudDensityReadback.hasNonFinite()) {
            cloudPassReadbackVerdict =
                "CAPTURE_CONDITIONAL_EARLIEST_STAGE_A_DENSITY_NONFINITE";
        } else if (cloudDensityReadback.occupiedFraction <= 0.0f) {
            cloudPassReadbackVerdict =
                "CAPTURE_CONDITIONAL_EARLIEST_STAGE_A_DENSITY_ZERO";
        } else if (cloudLightingReadback.hasNonFinite()) {
            cloudPassReadbackVerdict =
                "CAPTURE_CONDITIONAL_EARLIEST_STAGE_B_LIGHTING_NONFINITE";
        } else if (cloudLightingReadback.occupiedFraction <= 0.0f) {
            cloudPassReadbackVerdict =
                "CAPTURE_CONDITIONAL_EARLIEST_STAGE_B_LIGHTING_ZERO";
        } else if (cloudTemporalReadback.hasNonFinite()) {
            cloudPassReadbackVerdict =
                "CAPTURE_CONDITIONAL_EARLIEST_STAGE_C_TEMPORAL_NONFINITE";
        } else if (cloudTemporalReadback.occupiedFraction <= 0.0f) {
            cloudPassReadbackVerdict =
                "CAPTURE_CONDITIONAL_EARLIEST_STAGE_C_TEMPORAL_ZERO";
        } else {
            cloudPassReadbackVerdict =
                "STAGES_A_B_C_NONZERO_FINITE_CHECK_STAGE_D_INDEPENDENT_PRESENT";
        }
    }

    private static String passMetrics(
            SolumCloudPassMetrics.Result result) {
        return result == null ? "not_captured" : result.compact();
    }

    private void applyMainCloudCompositeBinding() {
        if (instance == null || resources == null) return;
        if (orreryDomeActive) {
            boolean hasTexture=orreryDome.hasTexture();
            instance.setParameter("cloudPresentationManaged", 1f);
            instance.setParameter("cloudComposite", hasTexture?orreryDome.color:resources.cloudDiverse2d,
                hasTexture?orreryDome.sampler:resources.cloudSampler);
            instance.setParameter("cloudMetadata", hasTexture?orreryDome.depth:resources.cloudDiverse2d,
                hasTexture?orreryDome.sampler:resources.cloudSampler);
            instance.setParameter("cloudRender0", 1f, hasTexture?1f:0f, 0f, 0f);
            if (lastState != null) {
                lastState.cloudSource = "SOLUM_ORRERY_PROCEDURAL_SHAPE_DETAIL_WEATHER";
                lastState.cloudCompositeStatus = orreryDome.status();
                lastState.cloudCompositeWidth = hasTexture?SolumOrreryCloudDome.WIDTH:0;
                lastState.cloudCompositeHeight = hasTexture?SolumOrreryCloudDome.HEIGHT:0;
                lastState.cloudCompositeVersion = orreryDome.version();
                lastState.cloudTemporalValidFrames = 0;
                lastState.cloudTemporalHistoryActual = false;
                lastState.cloudTemporalHistoryUsed = false;
                lastState.cloudTemporalHistoryStatus = "OFF_WORLD_DOME_NO_SCREEN_HISTORY";
            }
            return;
        }
        boolean cloudCompositeVisible = lastState != null
            && lastState.analyticClouds
            && lastState.usingVolumetricClouds && isolationMode.clouds;
        boolean completeCloudFrame = cloudCompositeVisible
            && isolationMode.cloudPrepass
            && cloudCompositeReady && cloudPresentationSnapshotValid
            && cloudTemporalWriteIndex >= 0
            && cloudResolvedTextures[cloudTemporalWriteIndex] != null;
        instance.setParameter("cloudPresentationManaged",
            cloudCompositeVisible ? 1.0f : 0.0f);
        instance.setParameter("cloudComposite", completeCloudFrame
                ? cloudResolvedTextures[cloudTemporalWriteIndex]
                : resources.cloudDiverse2d,
            completeCloudFrame ? cloudCompositeSampler : resources.cloudSampler);
        instance.setParameter("cloudMetadata", completeCloudFrame
                ? cloudDensityTextures[cloudTemporalWriteIndex]
                : resources.cloudDiverse2d,
            completeCloudFrame ? cloudCompositeSampler : resources.cloudSampler);
        instance.setParameter("cloudRender0",
            0.0f, completeCloudFrame ? 1.0f : 0.0f, 0.0f, 0.0f);
        // The opaque analytic sky is the only runtime Cloud presentation owner.
        if (orreryDomeRequested && lastState != null
                && !"OFF_SOURCE".equals(orreryDome.status())) {
            lastState.cloudSource += ";ORRERY_" + orreryDome.status();
        }
    }

    private void failCloudComposite(String reason) {
        boolean retainedSnapshot = cloudCompositeReady
            && cloudPresentationSnapshotValid && cloudTemporalWriteIndex >= 0
            && cloudResolvedTextures[cloudTemporalWriteIndex] != null;
        if (!retainedSnapshot) {
            cloudCompositeReady = false;
            cloudPresentationSnapshotValid = false;
        } else {
            cloudPrepassReuseStatus =
                "render_failure_last_presented_snapshot_retained_" + reason;
        }
        lastError = reason;
        applyMainCloudCompositeBinding();
        updateCloudCompositeState(lastState);
    }

    private void disableCloudComposite(String reason) {
        cloudCompositeReady = false;
        cloudPresentationSnapshotValid = false;
        cloudTemporalValidFrames = 0;
        cloudTemporalWriteIndex = -1;
        lastError = reason;
        applyMainCloudCompositeBinding();
        updateCloudCompositeState(lastState);
    }

    private void updateCloudCompositeState(SolumAnalyticSkyState state) {
        if (state == null) return;
        boolean cloudVisible =
            state.analyticClouds
                && state.usingVolumetricClouds && isolationMode.clouds;
        boolean sharedCloudFrame =
            isolationMode.cloudPrepass
                && cloudCompositeReady && cloudPresentationSnapshotValid;
        boolean visibleCloudFrame = cloudVisible && sharedCloudFrame;
        state.cloudCompositeStatus = isolationMode.cloudDensityProbe
            ? "CLOUD_V3_METADATA_ONLY_NO_LIGHTING_OR_COMPOSITE_BY_DESIGN"
            : !isolationMode.cloudPrepass
            ? "R1_ISOLATED_OFF_REQUESTED_ACTUAL"
            : !isolationMode.clouds && sharedCloudFrame
            ? "HIDDEN_CLOUD_FRAME_SHARED_TRANSMITTANCE_READY"
            : visibleCloudFrame
            ? "CLOUD_VOLUME_V3_EXACT_METRE_OPTICAL_LIGHT_RGBA16F_QUARTER"
                + "_MOTION_DEPTH_TEMPORAL_RECONSTRUCT_RGBA16F_HALF"
                + "_SAME_CAMERA_OPAQUE_SKY_COMPOSITE"
            : "CLOUD_VOLUME_V3_WAITING_FAIL_CLOSED_NO_DUPLICATE_OWNER_"
                + lastError;
        state.cloudTraceMaterialVariant = isolationMode.cloudDensityProbe
            ? "cloud_density_compile_time_prepass_no_atmosphere_or_celestial"
            : "cloud_v3_exact_metre_primary_plus_ue_x2_secondary_optical_transport";
        state.cloudCompositeWidth = cloudCompositeWidth;
        state.cloudCompositeHeight = cloudCompositeHeight;
        state.cloudCompositeVersion = cloudCompositeVersion;
        state.cloudTemporalValidFrames = cloudTemporalValidFrames;
        state.cloudTemporalHistoryRequested = cloudTemporalHistoryEnabled;
        state.cloudTemporalHistoryActual = cloudTemporalHistoryEnabled;
        state.cloudTemporalHistoryUsed = cloudTemporalHistoryUsed;
        state.cloudTemporalSamplePhase = cloudTemporalSamplePhase;
        state.cloudTemporalHistoryStatus = cloudTemporalHistoryStatus;
        state.cloudTemporalHistoryBytes = 2L * 8L * (
            (long)cloudDensityWidth * cloudDensityHeight
                + (long)cloudCompositeWidth * cloudCompositeHeight);
        int primarySampleBudget = Math.round(Math.min(
            CLOUD_PRIMARY_SEARCH_SAMPLE_CAP,
            Math.min(state.udsCloudMobileSampleCountCap,
                Math.max(SolumUdsCloudViewSamplingValues.UE_MIN_SAMPLE_COUNT,
                    state.udsCloudRequestedViewSampleCountMax * Math.min(1.0f,
                        state.udsCloudCurrentMaxTraceDistanceKm
                            / Math.max(state.udsCloudDistanceToSampleMaxCountKm,
                                0.0001f))))));
        state.cloudTraceSampleBudget = primarySampleBudget;
        state.cloudResolvedSampleBudget = sharedCloudFrame ? primarySampleBudget : 0;
        state.cloudCompositeReadbackStatus = cloudCompositeReadbackStatus;
        state.cloudCompositeReadbackVersion = cloudCompositeReadbackVersion;
        state.cloudPassReadbackVerdict = cloudPassReadbackVerdict;
        state.cloudDensityReadbackMetrics = passMetrics(cloudDensityReadback);
        state.cloudLightingReadbackMetrics = passMetrics(cloudLightingReadback);
        state.cloudTemporalReadbackMetrics = passMetrics(cloudTemporalReadback);
        state.cloudCompositeAlphaMin = cloudCompositeAlphaMin;
        state.cloudCompositeAlphaMean = cloudCompositeAlphaMean;
        state.cloudCompositeAlphaMax = cloudCompositeAlphaMax;
        state.cloudCompositeOccupiedFraction = cloudCompositeOccupiedFraction;
        state.cloudCompositeRgbMean = cloudCompositeRgbMean;
        state.cloudCompositeRgbMax = cloudCompositeRgbMax;
        state.cloudTemporalResetCount = cloudTemporalResetCount;
        state.cloudPrepassReuseCount = cloudPrepassReuseCount;
        state.cloudPrepassConsecutiveReuseFrames =
            cloudPrepassConsecutiveReuseFrames;
        state.cloudPrepassReuseStatus = cloudPrepassReuseStatus;
        long ageFrames = cloudFrameGenerationFrameId < 0L
            ? -1L : Math.max(0L, cloudCurrentFrameId - cloudFrameGenerationFrameId);
        long ageMs = cloudFrameGenerationNanos <= 0L
            ? -1L : Math.max(0L,
                (System.nanoTime() - cloudFrameGenerationNanos) / 1_000_000L);
        boolean staleCameraFrame = sharedCloudFrame
            && cloudFrameCameraRevision != cloudCurrentCameraRevision;
        if (staleCameraFrame
                && cloudLastStaleCountedFrameId != cloudCurrentFrameId) {
            cloudStaleCameraFrameCount++;
            cloudLastStaleCountedFrameId = cloudCurrentFrameId;
        }
        int currentIndex = sharedCloudFrame ? cloudTemporalWriteIndex : -1;
        int previousIndex = cloudTemporalHistoryUsed && currentIndex >= 0
            ? (currentIndex + cloudResolvedTextures.length - 1)
                % cloudResolvedTextures.length : -1;
        state.cloudCurrentCameraRevision = cloudCurrentCameraRevision;
        state.cloudFrameCameraRevision = cloudFrameCameraRevision;
        state.cloudCurrentFrameId = cloudCurrentFrameId;
        state.cloudFrameGenerationFrameId = cloudFrameGenerationFrameId;
        state.cloudFrameGenerationNanos = cloudFrameGenerationNanos;
        state.cloudFrameAgePresentedFrames = ageFrames;
        state.cloudFrameAgeMs = ageMs;
        state.cloudStaleCameraFrame = staleCameraFrame;
        state.cloudStaleCameraFrameCount = cloudStaleCameraFrameCount;
        state.cloudHistoryWeightActual = cloudHistoryWeightActual;
        state.cloudReprojectionActual = cloudReprojectionActual;
        state.cloudCurrentResolvedTextureId = textureIdentity(
            currentIndex < 0 ? null : cloudResolvedTextures[currentIndex]);
        state.cloudPreviousResolvedTextureId = textureIdentity(
            previousIndex < 0 ? null : cloudResolvedTextures[previousIndex]);
        state.cloudCurrentMetadataTextureId = textureIdentity(
            currentIndex < 0 ? null : cloudDensityTextures[currentIndex]);
        state.cloudPreviousMetadataTextureId = textureIdentity(
            previousIndex < 0 ? null : cloudDensityTextures[previousIndex]);
        state.cloudReuseDecision = cloudReuseDecision;
        state.cloudReuseReason = cloudReuseReason;
        state.cloudUpdateSuccess = cloudUpdateSuccess;
        state.cloudSchedulingKey = cloudSchedulingKeyTelemetry;
        state.cloudCameraStableGate = cloudCameraStableGate;
        state.cloudCameraStableFailureReason = cloudCameraStableFailureReason;
        recordCloudFreshness(state);
        TesseraFrequencyDirtyGovernor.Snapshot frequency =
            cloudFrequencyGovernor.snapshot();
        state.cloudFrequencyUpdateCount = frequency.updateCount;
        state.cloudFrequencyReuseCount = frequency.reuseCount;
        state.cloudFrequencyForcedUpdateCount = frequency.forcedUpdateCount;
        state.cloudFrequencyFailedUpdateCount = frequency.failedUpdateCount;
        state.cloudFrequencyStatus = frequency.status;
        state.sharedCloudTransmittance = sharedCloudFrame;
        updateCloudDensityState(state, isolationMode.cloudDensityProbe
            ? (cloudDensityVersion > 0
                ? "CLOUD_V3_FRONT_MEAN_DEPTH_OPACITY_RGBA16F_DEVICE_PENDING"
                : "CLOUD_V3_METADATA_PROBE_WAITING_FOR_FIRST_FRAME")
            : sharedCloudFrame
                ? "CLOUD_V3_METADATA_PRODUCTION_INPUT_DEVICE_PENDING"
                : "CLOUD_V3_METADATA_PRODUCTION_WAITING");
        state.cloudLightingPassStatus = sharedCloudFrame
            ? "CLOUD_V3_EXACT_ALBEDO_METRE_EXTINCTION_UE_X2_SUN_MOON"
                + "_EXACT_COMPONENT_SCATTERED_SCALE_ONE_BAND_SKYLIGHT_DEVICE_PENDING"
            : "CLOUD_V3_SPATIAL_LIGHTING_WAITING_OR_FAILOVER";
        state.cloudLightingPassInput =
            "RGBA16F_FRONT_DEPTH_MEAN_DEPTH_OPACITY_OPTICAL_DEPTH"
                + "+TYPED_UDS_OPTICAL_TRANSPORT";
        int activeDirectionalLights = (state.sunLightLux > 0.0f ? 1 : 0)
            + (state.moonLightLux > 0.0f ? 1 : 0);
        state.cloudLightingProbeBudget = sharedCloudFrame
            ? Math.min(CLOUD_LIGHTING_INTEGRATION_SAMPLE_CAP, primarySampleBudget)
                * state.udsCloudShadowSampleCount
                * activeDirectionalLights : 0;
        state.cloudLightingPassVersion = cloudCompositeVersion;
        state.cloudProductionPath = visibleCloudFrame
            ? "CLOUD_VOLUME_V3_WORLD_SPACE_DENSITY"
                + "_EXACT_OPTICAL_LIGHT_TRANSPORT"
                + "_MOTION_DEPTH_TEMPORAL_RECONSTRUCT_SAME_CAMERA_SKY_COMPOSITE"
                + "_NO_DIRECT_NO_PROXY"
            : sharedCloudFrame
            ? "CLOUD_VOLUME_V3_HIDDEN_SHARED_TRANSMITTANCE_DEPENDENCY"
            : "CLOUD_VOLUME_V3_PRE_MAIN_WAITING_FAIL_CLOSED";
        if (sharedCloudFrame) {
            state.activeRenderer =
                visibleCloudFrame
                    ? "SOLUM_CLOUD_VOLUME_V3_SKY_COMPOSITE"
                    : "SOLUM_CLOUD_VOLUME_V3_HIDDEN_DEPENDENCY";
            state.skyDrawCalls = 4;
            state.lastSkyError = "none";
            lastError = "none";
        } else {
            state.activeRenderer =
                "SOLUM_ANALYTIC_SKY_CLOUD_VOLUME_V3_WAITING_FAIL_CLOSED";
            state.skyDrawCalls = 1;
        }
    }

    private static int textureIdentity(Texture texture) {
        return texture == null ? 0 : System.identityHashCode(texture);
    }

    private void recordCloudFreshness(SolumAnalyticSkyState state) {
        if (!cloudFreshnessRecording || state == null
                || cloudCurrentFrameId == cloudFreshnessLastRecordedFrameId) return;
        cloudFreshnessLastRecordedFrameId = cloudCurrentFrameId;
        if (cloudFreshnessCount >= CLOUD_FRESHNESS_CAPACITY) {
            cloudFreshnessOverflow++;
            return;
        }
        int index = cloudFreshnessCount++;
        cloudFreshPhase[index] = cloudFreshnessPhase;
        cloudFreshCurrentCameraRevision[index] = state.cloudCurrentCameraRevision;
        cloudFreshFrameCameraRevision[index] = state.cloudFrameCameraRevision;
        cloudFreshCurrentFrameId[index] = state.cloudCurrentFrameId;
        cloudFreshGenerationFrameId[index] = state.cloudFrameGenerationFrameId;
        cloudFreshGenerationNanos[index] = state.cloudFrameGenerationNanos;
        cloudFreshAgeFrames[index] = state.cloudFrameAgePresentedFrames;
        cloudFreshAgeMs[index] = state.cloudFrameAgeMs;
        cloudFreshHistoryRequested[index] = state.cloudTemporalHistoryRequested;
        cloudFreshHistoryWeight[index] = state.cloudHistoryWeightActual;
        cloudFreshHistoryValid[index] = state.cloudTemporalHistoryUsed;
        cloudFreshReprojection[index] = state.cloudReprojectionActual;
        cloudFreshStale[index] = state.cloudStaleCameraFrame;
        cloudFreshCurrentResolvedId[index] = state.cloudCurrentResolvedTextureId;
        cloudFreshPreviousResolvedId[index] = state.cloudPreviousResolvedTextureId;
        cloudFreshCurrentMetadataId[index] = state.cloudCurrentMetadataTextureId;
        cloudFreshPreviousMetadataId[index] = state.cloudPreviousMetadataTextureId;
        cloudFreshReuseDecision[index] = state.cloudReuseDecision;
        cloudFreshReuseReason[index] = state.cloudReuseReason;
        cloudFreshSchedulingKey[index] = state.cloudSchedulingKey;
        cloudFreshCameraStableGate[index] = state.cloudCameraStableGate;
        cloudFreshCameraStableReason[index] =
            state.cloudCameraStableFailureReason;
        cloudFreshUpdateSuccess[index] = state.cloudUpdateSuccess;
    }

    private void destroyCloudCompositeTarget() {
        cloudCompositeReady = false;
        cloudPresentationSnapshotValid = false;
        if (cloudPassView != null) {
            try { cloudPassView.setRenderTarget(null); } catch (Throwable ignored) { }
        }
        if (cloudCompositeTarget != null) {
            try { engine.destroyRenderTarget(cloudCompositeTarget); } catch (Throwable ignored) { }
            cloudCompositeTarget = null;
        }
        if (cloudCompositeTexture != null) {
            try { engine.destroyTexture(cloudCompositeTexture); } catch (Throwable ignored) { }
            cloudCompositeTexture = null;
        }
        if (cloudReconstructView != null) {
            try { cloudReconstructView.setRenderTarget(null); } catch (Throwable ignored) { }
        }
        for (int index = 0; index < cloudResolvedTextures.length; index++) {
            if (cloudResolvedTargets[index] != null) {
                try { engine.destroyRenderTarget(cloudResolvedTargets[index]); }
                catch (Throwable ignored) { }
                cloudResolvedTargets[index] = null;
            }
            if (cloudResolvedTextures[index] != null) {
                try { engine.destroyTexture(cloudResolvedTextures[index]); }
                catch (Throwable ignored) { }
                cloudResolvedTextures[index] = null;
            }
        }
        cloudTraceWidth = 0;
        cloudTraceHeight = 0;
        cloudCompositeWidth = 0;
        cloudCompositeHeight = 0;
        cloudTemporalWriteIndex = -1;
        cloudTemporalValidFrames = 0;
        cloudStateSignature = Long.MIN_VALUE;
        cloudHistoryCameraValid = false;
    }

    private void destroyCloudDensityTarget() {
        if (cloudDensityView != null) {
            try { cloudDensityView.setRenderTarget(null); } catch (Throwable ignored) { }
        }
        for (int index = 0; index < cloudDensityTextures.length; index++) {
            if (cloudDensityTargets[index] != null) {
                try { engine.destroyRenderTarget(cloudDensityTargets[index]); }
                catch (Throwable ignored) { }
                cloudDensityTargets[index] = null;
            }
            if (cloudDensityTextures[index] != null) {
                try { engine.destroyTexture(cloudDensityTextures[index]); }
                catch (Throwable ignored) { }
                cloudDensityTextures[index] = null;
            }
        }
        cloudDensityWidth = 0;
        cloudDensityHeight = 0;
    }

    private void releaseCloudComposite() {
        cloudCompositeReady = false;
        cloudPresentationSnapshotValid = false;
        applyMainCloudCompositeBinding();
        destroyCloudCompositeTarget();
        destroyCloudDensityTarget();
        if (cloudPassScene != null && cloudPassEntity != 0) {
            try { cloudPassScene.removeEntity(cloudPassEntity); } catch (Throwable ignored) { }
        }
        if (cloudPassEntity != 0) {
            try { engine.getRenderableManager().destroy(cloudPassEntity); } catch (Throwable ignored) { }
            try { EntityManager.get().destroy(cloudPassEntity); } catch (Throwable ignored) { }
            cloudPassEntity = 0;
        }
        if (cloudDensityScene != null && cloudDensityEntity != 0) {
            try { cloudDensityScene.removeEntity(cloudDensityEntity); }
            catch (Throwable ignored) { }
        }
        if (cloudDensityEntity != 0) {
            try { engine.getRenderableManager().destroy(cloudDensityEntity); }
            catch (Throwable ignored) { }
            try { EntityManager.get().destroy(cloudDensityEntity); }
            catch (Throwable ignored) { }
            cloudDensityEntity = 0;
        }
        if (cloudReconstructScene != null && cloudReconstructEntity != 0) {
            try { cloudReconstructScene.removeEntity(cloudReconstructEntity); }
            catch (Throwable ignored) { }
        }
        if (cloudReconstructEntity != 0) {
            try { engine.getRenderableManager().destroy(cloudReconstructEntity); }
            catch (Throwable ignored) { }
            try { EntityManager.get().destroy(cloudReconstructEntity); }
            catch (Throwable ignored) { }
            cloudReconstructEntity = 0;
        }
        if (cloudPassView != null) {
            try { engine.destroyView(cloudPassView); } catch (Throwable ignored) { }
            cloudPassView = null;
        }
        if (cloudPassScene != null) {
            try { engine.destroyScene(cloudPassScene); } catch (Throwable ignored) { }
            cloudPassScene = null;
        }
        if (cloudDensityView != null) {
            try { engine.destroyView(cloudDensityView); }
            catch (Throwable ignored) { }
            cloudDensityView = null;
        }
        if (cloudDensityScene != null) {
            try { engine.destroyScene(cloudDensityScene); }
            catch (Throwable ignored) { }
            cloudDensityScene = null;
        }
        if (cloudReconstructView != null) {
            try { engine.destroyView(cloudReconstructView); }
            catch (Throwable ignored) { }
            cloudReconstructView = null;
        }
        if (cloudReconstructScene != null) {
            try { engine.destroyScene(cloudReconstructScene); }
            catch (Throwable ignored) { }
            cloudReconstructScene = null;
        }
        if (cloudPassInstance != null) {
            try { engine.destroyMaterialInstance(cloudPassInstance); } catch (Throwable ignored) { }
            cloudPassInstance = null;
        }
        if (cloudPassMaterial != null) {
            try { engine.destroyMaterial(cloudPassMaterial); } catch (Throwable ignored) { }
            cloudPassMaterial = null;
        }
        if (cloudDensityInstance != null) {
            try { engine.destroyMaterialInstance(cloudDensityInstance); }
            catch (Throwable ignored) { }
            cloudDensityInstance = null;
        }
        if (cloudDensityMaterial != null) {
            try { engine.destroyMaterial(cloudDensityMaterial); }
            catch (Throwable ignored) { }
            cloudDensityMaterial = null;
        }
        if (cloudReconstructInstance != null) {
            try { engine.destroyMaterialInstance(cloudReconstructInstance); }
            catch (Throwable ignored) { }
            cloudReconstructInstance = null;
        }
        if (cloudReconstructMaterial != null) {
            try { engine.destroyMaterial(cloudReconstructMaterial); }
            catch (Throwable ignored) { }
            cloudReconstructMaterial = null;
        }
        lastState = null;
    }

    private void setActive(boolean enabled) {
        boolean requested = enabled && available;
        if (activeLayerInitialized && active == requested) return;
        active = requested;
        try {
            if (renderableInstance != 0) {
                engine.getRenderableManager().setLayerMask(
                    renderableInstance, 0xff, active ? 0x02 : 0x00);
            }
            activeLayerInitialized = true;
        }
        catch (Throwable ignored) {
            active = false;
            activeLayerInitialized = false;
        }
    }

    private ByteBuffer readAsset(String path) throws Exception {
        try (InputStream input = assets.open(path, AssetManager.ACCESS_STREAMING);
             ByteArrayOutputStream output = new ByteArrayOutputStream(192 * 1024)) {
            byte[] block = new byte[16 * 1024];
            int read;
            while ((read = input.read(block)) >= 0) {
                if (read > 0) output.write(block, 0, read);
                if (output.size() > 4 * 1024 * 1024) throw new IllegalArgumentException("analytic_sky_material_too_large");
            }
            byte[] bytes = output.toByteArray();
            if (bytes.length == 0) throw new IllegalArgumentException("analytic_sky_material_empty");
            ByteBuffer buffer = ByteBuffer.allocateDirect(bytes.length).order(ByteOrder.nativeOrder());
            buffer.put(bytes).flip();
            return buffer;
        }
    }

    private void releasePartialAfterFailure() {
        releaseCloudComposite();
        try { if (entity != 0) scene.removeEntity(entity); } catch (Throwable ignored) { }
        try { if (entity != 0) engine.getRenderableManager().destroy(entity); } catch (Throwable ignored) { }
        if (resources != null) { resources.release(); resources = null; }
        if (instance != null) { try { engine.destroyMaterialInstance(instance); } catch (Throwable ignored) { } instance = null; }
        if (material != null) { try { engine.destroyMaterial(material); } catch (Throwable ignored) { } material = null; }
        if (cloudPassMaterial != null) { try { engine.destroyMaterial(cloudPassMaterial); } catch (Throwable ignored) { } cloudPassMaterial = null; }
        if (vertexBuffer != null) { try { engine.destroyVertexBuffer(vertexBuffer); } catch (Throwable ignored) { } vertexBuffer = null; }
        if (indexBuffer != null) { try { engine.destroyIndexBuffer(indexBuffer); } catch (Throwable ignored) { } indexBuffer = null; }
        if (entity != 0) { try { EntityManager.get().destroy(entity); } catch (Throwable ignored) { } entity = 0; }
        renderableInstance = 0;
    }

    private static String variantName(String quality) {
        if ("High Experimental".equals(quality)) return "analytic_sky_mobile_high_experimental";
        if ("Medium".equals(quality)) return "analytic_sky_mobile_medium";
        return "analytic_sky_mobile_low";
    }

    /**
     * Evaluates only direction-independent Atmosphere transport needed by Cloud lighting.
     *
     * <p>The visible sky remains the sole per-pixel Atmosphere owner. Keeping this value on the
     * CPU prevents the Cloud pass from evaluating the view/Sun Mie phase and therefore prevents
     * cloud energy from changing merely because the camera turns toward the Sun.</p>
     */
    private static void cloudSunTransmittance(
            SolumAnalyticSkyState state, float[] result) {
        float sunY = state.sunDirection[1];
        float elevation = Math.max(0.001f, sunY + 0.018f);
        float zenithDegrees = (float)Math.toDegrees(Math.acos(clampUnit(elevation)));
        float denominator = elevation
            + 0.15f * (float)Math.pow(
                Math.max(1.0e-6f, 93.885f - zenithDegrees), -1.253f);
        float airMass = Math.min(38.0f, 1.0f / Math.max(1.0e-6f, denominator));
        float horizonVisibility = smoothStep(-0.075f, 0.012f, sunY);
        for (int channel = 0; channel < 3; channel++) {
            float rayleigh;
            float mie;
            float absorption;
            if (state.udsAtmosphereControlValues) {
                rayleigh = Math.max(
                    0.0f, state.udsAtmosphereRayleighCoefficients[channel]);
                mie = Math.max(
                    0.0f, state.udsAtmosphereMieCoefficients[channel]);
                absorption = Math.max(
                    0.0f, state.udsAtmosphereAbsorptionColor[channel])
                    * Math.max(0.0f, state.udsAtmosphereAbsorptionIntensity);
            } else {
                rayleigh = LEGACY_RAYLEIGH_COEFFICIENTS[channel] * state.rayleigh;
                mie = 0.0085f * state.mie
                    * (0.45f + state.turbidity * 0.22f);
                absorption = LEGACY_ABSORPTION_COEFFICIENTS[channel] * state.ozone;
            }
            float extinction = Math.max(
                1.0e-5f, rayleigh + mie + absorption);
            result[channel] = (float)Math.exp(-extinction * airMass)
                * horizonVisibility;
        }
    }

    private static float clampUnit(float value) {
        return Math.max(0.001f, Math.min(1.0f, value));
    }

    private static float smoothStep(float edge0, float edge1, float value) {
        float t = Math.max(0.0f, Math.min(1.0f,
            (value - edge0) / Math.max(1.0e-6f, edge1 - edge0)));
        return t * t * (3.0f - 2.0f * t);
    }

    private static String safe(Throwable error) {
        String message = error == null ? "unknown" : String.valueOf(error.getMessage());
        return (error == null ? "Throwable" : error.getClass().getSimpleName()) + "_"
            + message.replace(' ', '_').toLowerCase(Locale.US);
    }

    private static String safeReason(String reason) {
        return reason == null || reason.isEmpty()
            ? "unknown"
            : reason.replace(' ', '_').toLowerCase(Locale.US);
    }

    private long beginPerformanceMarker(String name) {
        if (!performanceMarkersEnabled) return 0L;
        Trace.beginSection(name);
        return System.nanoTime();
    }

    private long endPerformanceMarker(long startedNs) {
        if (startedNs <= 0L) return 0L;
        long elapsed = Math.max(0L, System.nanoTime() - startedNs);
        Trace.endSection();
        return elapsed;
    }
}
