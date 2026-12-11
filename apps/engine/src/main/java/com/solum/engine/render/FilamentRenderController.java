package com.solum.engine.render;

import com.google.android.filament.Engine;
import com.google.android.filament.View;
import com.google.android.filament.View.AmbientOcclusion;
import com.google.android.filament.View.AntiAliasing;
import com.google.android.filament.View.Dithering;
import com.google.android.filament.View.QualityLevel;
import com.google.android.filament.View.ShadowType;

import java.io.File;
import java.io.FileOutputStream;
import java.util.ArrayList;
import java.util.Collections;
import java.util.List;
import java.util.Locale;

public class FilamentRenderController implements RenderControlApi {
    public static final float TAA_FEEDBACK_CURRENT = 0.08f;
    public static final float TAA_FEEDBACK_NO_HISTORY = 1.00f;

    private View view;
    private Engine engine;
    private final RenderSettings settings = new RenderSettings();
    private final RenderActualState actualState = new RenderActualState();
    private final RenderDiagnostics diagnostics = new RenderDiagnostics();
    private final RenderOwnershipMap ownershipMap = new RenderOwnershipMap();
    private final List<RenderFeatureDescriptor> featureDescriptors = buildFeatureDescriptors();
    private SolumFilamentTaaUpscalingBridge singleTaauBridge;
    private boolean singleTaauRequested;
    private SolumFilamentTaaUpscalingBridge.Result singleTaauResult =
        SolumFilamentTaaUpscalingBridge.Result.failed(
            SolumFilamentTaaUpscalingBridge.BASELINE_FACTOR,
            "not_probed");
    private boolean singleTaauNativeTouched;
    private SolumFilamentAdaptiveTaaBridge adaptiveTaaBridge;
    private SolumFilamentAdaptiveTaaBridge.Mode taaHistoryRequestedMode =
        SolumFilamentAdaptiveTaaBridge.Mode.LEGACY_008;
    private SolumFilamentAdaptiveTaaBridge.Mode taaHistoryActualMode =
        SolumFilamentAdaptiveTaaBridge.Mode.LEGACY_008;
    private boolean taaFeedbackDiscriminatorActive;
    private float taaFeedbackDiscriminatorRequested = TAA_FEEDBACK_CURRENT;
    private float taaFeedbackDiscriminatorActual = TAA_FEEDBACK_CURRENT;
    private long taaFeedbackHistoryClearCount;
    private String taaFeedbackDiscriminatorStatus = "current_profile_0_08";
    private View.DynamicResolutionOptions v123BaselineDynamic;
    private View.TemporalAntiAliasingOptions v123BaselineTaa;
    private View.ScreenSpaceReflectionsOptions v123BaselineSsr;
    private AntiAliasing v123BaselineAntiAliasing;
    private Dithering v123BaselineDithering;
    private int v123BaselineSampleCount;
    private boolean v123BaselineRefraction;
    private boolean v123TestOverridesActive;
    private String v123TestOverrideStatus = "not_started";
    private boolean externalBloomOwner;

    /** Exact session-only truth for the V2 camera-motion TAA discriminator. */
    public static final class TaaFeedbackDiscriminatorResult {
        public final boolean success;
        public final float requestedFeedback;
        public final float actualFeedback;
        public final SolumFilamentAdaptiveTaaBridge.Mode requestedMode;
        public final SolumFilamentAdaptiveTaaBridge.Mode actualMode;
        public final long historyClearCount;
        public final String reason;

        private TaaFeedbackDiscriminatorResult(boolean success,
                float requestedFeedback, float actualFeedback,
                SolumFilamentAdaptiveTaaBridge.Mode requestedMode,
                SolumFilamentAdaptiveTaaBridge.Mode actualMode,
                long historyClearCount, String reason) {
            this.success = success;
            this.requestedFeedback = requestedFeedback;
            this.actualFeedback = actualFeedback;
            this.requestedMode = requestedMode;
            this.actualMode = actualMode;
            this.historyClearCount = historyClearCount;
            this.reason = reason == null ? "unknown" : reason;
        }
    }

    public FilamentRenderController(View view) {
        this.view = view;
    }

    public FilamentRenderController(View view, Engine engine) {
        this.view = view;
        this.engine = engine;
    }

    public void setView(View view) {
        if (v123TestOverridesActive) {
            try { restoreV123TestOverrides(); } catch (Throwable ignored) { }
        }
        this.view = view;
        this.engine = null;
        singleTaauRequested = false;
        singleTaauNativeTouched = false;
        singleTaauResult = SolumFilamentTaaUpscalingBridge.Result.failed(
            SolumFilamentTaaUpscalingBridge.BASELINE_FACTOR,
            "view_replaced_baseline_required");
        taaFeedbackDiscriminatorActive = false;
        taaHistoryRequestedMode = SolumFilamentAdaptiveTaaBridge.Mode.LEGACY_008;
        taaHistoryActualMode = SolumFilamentAdaptiveTaaBridge.Mode.LEGACY_008;
        taaFeedbackDiscriminatorRequested = TAA_FEEDBACK_CURRENT;
        taaFeedbackDiscriminatorActual = TAA_FEEDBACK_CURRENT;
        taaFeedbackHistoryClearCount = 0L;
        taaFeedbackDiscriminatorStatus = "view_replaced_current_profile_0_08";
        v123TestOverridesActive = false;
        v123BaselineDynamic = null;
        v123TestOverrideStatus = "view_replaced_baseline_required";
    }

    public void setView(View view, Engine engine) {
        setView(view);
        this.engine = engine;
    }

    public synchronized boolean isBoundTo(View expectedView, Engine expectedEngine) {
        return view == expectedView && engine == expectedEngine;
    }

    /**
     * Selects the sole Bloom writer for the next apply. P63 owns the same native
     * BloomOptions because it also maps the verified celestial lens-flare fields.
     */
    public synchronized void setExternalBloomOwner(boolean enabled) {
        externalBloomOwner = enabled;
    }

    private SolumFilamentTaaUpscalingBridge singleTaauBridge() {
        if (singleTaauBridge == null) {
            singleTaauBridge = new SolumFilamentTaaUpscalingBridge();
        }
        return singleTaauBridge;
    }

    private SolumFilamentAdaptiveTaaBridge adaptiveTaaBridge() {
        if (adaptiveTaaBridge == null) {
            adaptiveTaaBridge = new SolumFilamentAdaptiveTaaBridge();
        }
        return adaptiveTaaBridge;
    }

    /** One owner for comparable V1/V2/V3 session overrides; saved project settings are untouched. */
    public synchronized boolean beginV123TestOverrides(float fixedScale) {
        boolean supportedFixedScale = Math.abs(fixedScale - 0.5f) <= 0.0001f
            || Math.abs(fixedScale - 0.95f) <= 0.0001f;
        return beginFixedTestOverrides(fixedScale, supportedFixedScale,
            "v123_reference_scale", false);
    }

    /**
     * Sensus freezes the already-active device scale for matched A0/B/A1. It must not silently
     * jump from the live 0.58 scale to a historical V123 0.50/0.95 reference scale.
     */
    public synchronized boolean beginSensusFoliageTestOverrides(float fixedScale) {
        boolean supportedCurrentScale = Float.isFinite(fixedScale)
            && fixedScale >= 0.5f && fixedScale <= 1.0f;
        return beginFixedTestOverrides(fixedScale, supportedCurrentScale,
            "sensus_current_scale", false);
    }

    /**
     * Freezes only the already-presented scale for a destructive ceiling oracle. Unlike the
     * historical V123 harness, this must not alter AA, TAA, SSR, dithering, samples or refraction.
     */
    public synchronized boolean beginCeilingOracleTestOverrides(float fixedScale) {
        boolean supportedCurrentScale = Float.isFinite(fixedScale)
            && fixedScale >= 0.5f && fixedScale <= 1.0f;
        return beginFixedTestOverrides(fixedScale, supportedCurrentScale,
            "ceiling_oracle_current_effective_scale", true);
    }

    private boolean beginFixedTestOverrides(
            float fixedScale, boolean supportedFixedScale, String owner,
            boolean preserveCurrentPipeline) {
        if (view == null || v123TestOverridesActive || !supportedFixedScale) {
            v123TestOverrideStatus = "invalid_begin_state_" + owner
                + "_scale_" + fixedScale;
            return false;
        }
        try {
            v123BaselineDynamic = copyDynamic(view.getDynamicResolutionOptions());
            // Filament View keeps these mutable option objects by reference.
            // Preserve independent Basic copies before the test changes them.
            v123BaselineTaa = copyTaa(view.getTemporalAntiAliasingOptions());
            v123BaselineSsr = copySsr(view.getScreenSpaceReflectionsOptions());
            v123BaselineAntiAliasing = view.getAntiAliasing();
            v123BaselineDithering = view.getDithering();
            v123BaselineSampleCount = view.getSampleCount();
            // Filament 1.71.4 exposes only the setter publicly. The controller is the
            // authoritative requested owner, so preserve that value without private ABI.
            v123BaselineRefraction = settings.isRefraction();

            View.DynamicResolutionOptions fixed = copyDynamic(v123BaselineDynamic);
            fixed.enabled = true;
            fixed.minScale = fixedScale;
            fixed.maxScale = fixedScale;
            view.setDynamicResolutionOptions(fixed);
            if (!preserveCurrentPipeline) {
                view.setSampleCount(2);
                view.setAntiAliasing(AntiAliasing.FXAA);
                view.setDithering(Dithering.NONE);
                View.TemporalAntiAliasingOptions testTaa =
                    copyTaa(view.getTemporalAntiAliasingOptions());
                testTaa.enabled = false;
                view.setTemporalAntiAliasingOptions(testTaa);
                View.ScreenSpaceReflectionsOptions testSsr =
                    copySsr(view.getScreenSpaceReflectionsOptions());
                testSsr.enabled = false;
                view.setScreenSpaceReflectionsOptions(testSsr);
                view.setScreenSpaceRefractionEnabled(false);
            }
            String mismatch = preserveCurrentPipeline
                ? ceilingOracleFixedMismatch(fixedScale)
                : v123FixedMismatch(fixedScale);
            v123TestOverridesActive = "none".equals(mismatch);
            v123TestOverrideStatus = v123TestOverridesActive
                ? "fixed_v123_test_overrides_applied"
                : "fixed_v123_test_readback_mismatch_" + mismatch;
            if (!v123TestOverridesActive) restoreV123BaselineInternal();
            return v123TestOverridesActive;
        } catch (Throwable error) {
            v123TestOverrideStatus = "fixed_v123_test_apply_failed_"
                + error.getClass().getSimpleName();
            try { restoreV123BaselineInternal(); } catch (Throwable ignored) { }
            v123TestOverridesActive = false;
            return false;
        }
    }

    public synchronized boolean restoreV123TestOverrides() {
        if (!v123TestOverridesActive) return true;
        try {
            restoreV123BaselineInternal();
            boolean restored = matchesV123Baseline();
            v123TestOverridesActive = false;
            v123TestOverrideStatus = restored
                ? "basic_view_settings_restored"
                : "basic_view_settings_restore_mismatch";
            return restored;
        } catch (Throwable error) {
            v123TestOverridesActive = false;
            v123TestOverrideStatus = "basic_view_settings_restore_failed_"
                + error.getClass().getSimpleName();
            return false;
        }
    }

    public synchronized boolean isV123TestOverridesActive() {
        return v123TestOverridesActive;
    }

    public synchronized String getV123TestOverrideStatus() {
        return v123TestOverrideStatus;
    }

    private void restoreV123BaselineInternal() {
        if (view == null || v123BaselineDynamic == null) return;
        view.setDynamicResolutionOptions(copyDynamic(v123BaselineDynamic));
        view.setSampleCount(v123BaselineSampleCount);
        view.setAntiAliasing(v123BaselineAntiAliasing);
        view.setDithering(v123BaselineDithering);
        view.setTemporalAntiAliasingOptions(copyTaa(v123BaselineTaa));
        view.setScreenSpaceReflectionsOptions(copySsr(v123BaselineSsr));
        view.setScreenSpaceRefractionEnabled(v123BaselineRefraction);
    }

    private String v123FixedMismatch(float fixedScale) {
        View.DynamicResolutionOptions dynamic = view.getDynamicResolutionOptions();
        if (dynamic == null) return "dynamic_null";
        if (!dynamic.enabled) return "dynamic_disabled";
        if (Math.abs(dynamic.minScale - fixedScale) > 0.0001f) {
            return "dynamic_min_" + dynamic.minScale;
        }
        if (Math.abs(dynamic.maxScale - fixedScale) > 0.0001f) {
            return "dynamic_max_" + dynamic.maxScale;
        }
        int sampleCount = view.getSampleCount();
        if (sampleCount != 2) return "sample_count_" + sampleCount;
        AntiAliasing antiAliasing = view.getAntiAliasing();
        if (antiAliasing != AntiAliasing.FXAA) {
            return "anti_aliasing_" + antiAliasing.name();
        }
        Dithering dithering = view.getDithering();
        if (dithering != Dithering.NONE) return "dithering_" + dithering.name();
        if (view.getTemporalAntiAliasingOptions().enabled) return "taa_enabled";
        if (view.getScreenSpaceReflectionsOptions().enabled) return "ssr_enabled";
        return "none";
    }

    private String ceilingOracleFixedMismatch(float fixedScale) {
        View.DynamicResolutionOptions dynamic = view.getDynamicResolutionOptions();
        if (dynamic == null) return "dynamic_null";
        if (!dynamic.enabled) return "dynamic_disabled";
        if (Math.abs(dynamic.minScale - fixedScale) > 0.0001f) {
            return "dynamic_min_" + dynamic.minScale;
        }
        if (Math.abs(dynamic.maxScale - fixedScale) > 0.0001f) {
            return "dynamic_max_" + dynamic.maxScale;
        }
        if (view.getSampleCount() != v123BaselineSampleCount) {
            return "sample_count_changed_" + view.getSampleCount();
        }
        if (view.getAntiAliasing() != v123BaselineAntiAliasing) {
            return "anti_aliasing_changed_" + view.getAntiAliasing().name();
        }
        if (view.getDithering() != v123BaselineDithering) {
            return "dithering_changed_" + view.getDithering().name();
        }
        if (view.getTemporalAntiAliasingOptions().enabled != v123BaselineTaa.enabled) {
            return "taa_changed";
        }
        if (view.getScreenSpaceReflectionsOptions().enabled != v123BaselineSsr.enabled) {
            return "ssr_changed";
        }
        return "none";
    }

    private boolean matchesV123Baseline() {
        return dynamicEqual(v123BaselineDynamic, view.getDynamicResolutionOptions())
            && view.getSampleCount() == v123BaselineSampleCount
            && view.getAntiAliasing() == v123BaselineAntiAliasing
            && view.getDithering() == v123BaselineDithering
            && view.getTemporalAntiAliasingOptions().enabled == v123BaselineTaa.enabled
            && view.getScreenSpaceReflectionsOptions().enabled == v123BaselineSsr.enabled;
    }

    private static View.DynamicResolutionOptions copyDynamic(
            View.DynamicResolutionOptions source) {
        View.DynamicResolutionOptions out = new View.DynamicResolutionOptions();
        if (source == null) return out;
        out.enabled = source.enabled;
        out.homogeneousScaling = source.homogeneousScaling;
        out.minScale = source.minScale;
        out.maxScale = source.maxScale;
        out.sharpness = source.sharpness;
        out.quality = source.quality;
        return out;
    }

    private static View.TemporalAntiAliasingOptions copyTaa(
            View.TemporalAntiAliasingOptions source) {
        View.TemporalAntiAliasingOptions out =
            new View.TemporalAntiAliasingOptions();
        if (source == null) return out;
        out.filterWidth = source.filterWidth;
        out.feedback = source.feedback;
        out.lodBias = source.lodBias;
        out.sharpness = source.sharpness;
        out.enabled = source.enabled;
        out.upscaling = source.upscaling;
        out.filterHistory = source.filterHistory;
        out.filterInput = source.filterInput;
        out.useYCoCg = source.useYCoCg;
        out.hdr = source.hdr;
        out.boxType = source.boxType;
        out.boxClipping = source.boxClipping;
        out.jitterPattern = source.jitterPattern;
        out.varianceGamma = source.varianceGamma;
        out.preventFlickering = source.preventFlickering;
        out.historyReprojection = source.historyReprojection;
        return out;
    }

    private static View.ScreenSpaceReflectionsOptions copySsr(
            View.ScreenSpaceReflectionsOptions source) {
        View.ScreenSpaceReflectionsOptions out =
            new View.ScreenSpaceReflectionsOptions();
        if (source == null) return out;
        out.thickness = source.thickness;
        out.bias = source.bias;
        out.maxDistance = source.maxDistance;
        out.stride = source.stride;
        out.enabled = source.enabled;
        return out;
    }

    private static boolean dynamicEqual(
            View.DynamicResolutionOptions a, View.DynamicResolutionOptions b) {
        return a != null && b != null
            && a.enabled == b.enabled
            && a.homogeneousScaling == b.homogeneousScaling
            && Math.abs(a.minScale - b.minScale) <= 0.0001f
            && Math.abs(a.maxScale - b.maxScale) <= 0.0001f
            && Math.abs(a.sharpness - b.sharpness) <= 0.0001f
            && a.quality == b.quality;
    }

    public synchronized SolumFilamentTaaUpscalingBridge.Result probeSingleTaau() {
        if (view == null) {
            return SolumFilamentTaaUpscalingBridge.Result.failed(
                SolumFilamentTaaUpscalingBridge.BASELINE_FACTOR,
                "filament_view_missing");
        }
        if (!settings.isTaa()) {
            return SolumFilamentTaaUpscalingBridge.Result.failed(
                SolumFilamentTaaUpscalingBridge.SINGLE_TAAU_FACTOR,
                "taa_not_enabled_by_current_render_owner");
        }
        if (engine == null) {
            return SolumFilamentTaaUpscalingBridge.Result.failed(
                SolumFilamentTaaUpscalingBridge.SINGLE_TAAU_FACTOR,
                "filament_engine_missing_for_history_clear");
        }
        return singleTaauBridge().probe(view);
    }

    /** Session-only P3 switch. It is intentionally absent from RenderSettings persistence. */
    public synchronized SolumFilamentTaaUpscalingBridge.Result setSingleTaauEnabled(
            boolean enabled) {
        if (enabled && !settings.isTaa()) {
            singleTaauRequested = false;
            singleTaauResult = SolumFilamentTaaUpscalingBridge.Result.failed(
                SolumFilamentTaaUpscalingBridge.SINGLE_TAAU_FACTOR,
                "taa_not_enabled_by_current_render_owner");
            return singleTaauResult;
        }
        boolean transition = singleTaauRequested != enabled;
        singleTaauRequested = enabled;
        applyTaa();
        SolumFilamentTaaUpscalingBridge.Result requestedResult = singleTaauResult;
        if (enabled && !requestedResult.success) {
            singleTaauRequested = false;
            applyTaa();
            singleTaauResult = requestedResult;
            return requestedResult;
        }
        if (requestedResult.success && transition) {
            try {
                if (engine == null || view == null) {
                    throw new IllegalStateException("filament_history_owner_missing");
                }
                view.clearFrameHistory(engine);
            } catch (Throwable error) {
                if (enabled) {
                    singleTaauRequested = false;
                    applyTaa();
                }
                singleTaauResult = SolumFilamentTaaUpscalingBridge.Result.failed(
                    enabled
                        ? SolumFilamentTaaUpscalingBridge.SINGLE_TAAU_FACTOR
                        : SolumFilamentTaaUpscalingBridge.BASELINE_FACTOR,
                    "frame_history_clear_failed_"
                        + error.getClass().getSimpleName());
                return singleTaauResult;
            }
        }
        return requestedResult;
    }

    public synchronized boolean isSingleTaauRequested() {
        return singleTaauRequested;
    }

    public synchronized SolumFilamentTaaUpscalingBridge.Result getSingleTaauResult() {
        return singleTaauResult;
    }

    /** Session-only adaptive history mode. No mode is persisted into stage/project settings. */
    public synchronized TaaFeedbackDiscriminatorResult setTaaHistoryMode(
            SolumFilamentAdaptiveTaaBridge.Mode requestedMode) {
        SolumFilamentAdaptiveTaaBridge.Mode requested = requestedMode == null
            ? SolumFilamentAdaptiveTaaBridge.Mode.LEGACY_008 : requestedMode;
        if (view == null || engine == null) {
            return taaFeedbackResult(false, requested.feedback,
                taaFeedbackDiscriminatorActual, requested, taaHistoryActualMode,
                "filament_view_or_engine_missing");
        }
        if (!settings.isTaa()) {
            return taaFeedbackResult(false, requested.feedback,
                taaFeedbackDiscriminatorActual, requested, taaHistoryActualMode,
                "taa_not_enabled_by_current_render_owner");
        }

        SolumFilamentAdaptiveTaaBridge.Mode priorMode = taaHistoryActualMode;
        SolumFilamentAdaptiveTaaBridge.Result snapshot = adaptiveTaaBridge().probe(view);
        if (snapshot.success && snapshot.actualMode != null) {
            priorMode = snapshot.actualMode;
        }
        SolumFilamentAdaptiveTaaBridge.Result applied =
            adaptiveTaaBridge().apply(view, requested);
        if (!applied.success) {
            taaFeedbackDiscriminatorStatus = applied.reason;
            return taaFeedbackResult(false, requested.feedback,
                taaFeedbackDiscriminatorActual, requested, taaHistoryActualMode,
                applied.reason);
        }
        try {
            view.clearFrameHistory(engine);
            taaFeedbackHistoryClearCount++;
        } catch (Throwable error) {
            SolumFilamentAdaptiveTaaBridge.Result rollback =
                adaptiveTaaBridge().apply(view, priorMode);
            if (rollback.success) {
                try {
                    view.clearFrameHistory(engine);
                    taaFeedbackHistoryClearCount++;
                } catch (Throwable ignored) {
                    // Readback still reports the restored mode; expose history-clear failure.
                }
            }
            taaFeedbackDiscriminatorStatus = "history_clear_failed_"
                + error.getClass().getSimpleName()
                + (rollback.success ? "_rollback_pass" : "_rollback_failed");
            return taaFeedbackResult(false, requested.feedback,
                rollback.actualFeedback, requested, rollback.actualMode,
                taaFeedbackDiscriminatorStatus);
        }

        taaFeedbackDiscriminatorActive = true;
        taaHistoryRequestedMode = requested;
        taaHistoryActualMode = applied.actualMode;
        taaFeedbackDiscriminatorRequested = requested.feedback;
        taaFeedbackDiscriminatorActual = applied.actualFeedback;
        taaFeedbackDiscriminatorStatus = applied.reason + "_history_cleared";
        return taaFeedbackResult(true, requested.feedback, applied.actualFeedback,
            requested, applied.actualMode, taaFeedbackDiscriminatorStatus);
    }

    /** Compatibility entry point retained for the proved 0.08/1.00 discriminator. */
    public synchronized TaaFeedbackDiscriminatorResult setTaaFeedbackDiscriminator(
            float requestedFeedback) {
        if (feedbackEqual(requestedFeedback, TAA_FEEDBACK_CURRENT)) {
            return setTaaHistoryMode(SolumFilamentAdaptiveTaaBridge.Mode.LEGACY_008);
        }
        if (feedbackEqual(requestedFeedback, TAA_FEEDBACK_NO_HISTORY)) {
            return setTaaHistoryMode(SolumFilamentAdaptiveTaaBridge.Mode.CURRENT_ONLY_100);
        }
        return taaFeedbackResult(false, requestedFeedback,
            taaFeedbackDiscriminatorActual, null, taaHistoryActualMode,
            "unsupported_feedback_value_use_bounded_history_mode");
    }

    public synchronized TaaFeedbackDiscriminatorResult getTaaFeedbackDiscriminatorResult() {
        float actual = taaFeedbackDiscriminatorActual;
        if (view != null && taaFeedbackDiscriminatorActive) {
            try {
                SolumFilamentAdaptiveTaaBridge.Result readback =
                    adaptiveTaaBridge().probe(view);
                if (readback.success) {
                    actual = readback.actualFeedback;
                    taaFeedbackDiscriminatorActual = actual;
                    taaHistoryActualMode = readback.actualMode;
                }
            } catch (Throwable ignored) {
                // Preserve the last verified readback and expose the existing status.
            }
        }
        return taaFeedbackResult(true, taaFeedbackDiscriminatorRequested,
            actual, taaHistoryRequestedMode, taaHistoryActualMode,
            taaFeedbackDiscriminatorStatus);
    }

    public synchronized boolean isTaaFeedbackDiscriminatorActive() {
        return taaFeedbackDiscriminatorActive;
    }

    public synchronized TaaFeedbackDiscriminatorResult restoreLegacyTaaHistoryMode() {
        TaaFeedbackDiscriminatorResult result = setTaaHistoryMode(
            SolumFilamentAdaptiveTaaBridge.Mode.LEGACY_008);
        if (result.success) {
            taaFeedbackDiscriminatorActive = false;
            taaFeedbackDiscriminatorStatus = "legacy_008_exact_rollback_history_cleared";
            return taaFeedbackResult(true, TAA_FEEDBACK_CURRENT,
                taaFeedbackDiscriminatorActual,
                SolumFilamentAdaptiveTaaBridge.Mode.LEGACY_008,
                SolumFilamentAdaptiveTaaBridge.Mode.LEGACY_008,
                taaFeedbackDiscriminatorStatus);
        }
        return result;
    }

    /** Explicit reset hook for application camera teleports/cuts (not normal gestures). */
    public synchronized boolean clearTaaHistoryForCameraCut(String reason) {
        if (view == null || engine == null || !settings.isTaa()) return false;
        try {
            view.clearFrameHistory(engine);
            taaFeedbackHistoryClearCount++;
            taaFeedbackDiscriminatorStatus = "camera_cut_history_cleared_"
                + (reason == null ? "unspecified" : reason);
            return true;
        } catch (Throwable error) {
            taaFeedbackDiscriminatorStatus = "camera_cut_history_clear_failed_"
                + error.getClass().getSimpleName();
            return false;
        }
    }

    private TaaFeedbackDiscriminatorResult taaFeedbackResult(boolean success,
            float requested, float actual,
            SolumFilamentAdaptiveTaaBridge.Mode requestedMode,
            SolumFilamentAdaptiveTaaBridge.Mode actualMode, String reason) {
        return new TaaFeedbackDiscriminatorResult(success, requested, actual,
            requestedMode, actualMode, taaFeedbackHistoryClearCount, reason);
    }

    private static boolean feedbackEqual(float left, float right) {
        return Float.isFinite(left) && Float.isFinite(right)
            && Math.abs(left - right) <= 0.000001f;
    }

    @Override
    public RenderSettings getSettings() { return settings; }

    @Override
    public RenderActualState getActualState() { return actualState; }

    @Override
    public RenderDiagnostics getDiagnostics() { return diagnostics; }

    @Override
    public List<RenderFeatureDescriptor> getFeatureDescriptors() {
        return Collections.unmodifiableList(featureDescriptors);
    }

    @Override
    public RenderOwnershipMap getOwnershipMap() {
        return ownershipMap;
    }

    @Override
    public String buildShortReport() {
        refreshDiagnosticsSummaries();
        return "SOLUM Render Short Report"
            + "\nprofile=" + settings.getQualityProfileName()
            + "\nrenderScale=" + settings.getRenderScale() + " dynamicResolution=" + settings.isDynamicResolution()
            + " policy=" + settings.getDynamicResolutionPolicy()
            + "\nmsaa=" + settings.getMsaaSampleCount() + " fxaa=" + settings.isFxaa() + " taa=" + settings.isTaa()
            + "\nexpensive=" + diagnostics.getEnabledExpensiveFeatures()
            + "\nownership=" + ownershipMap.shortSummary()
            + "\nnot_verified_or_not_exposed=" + ownershipMap.notVerifiedOrNotExposedSummary()
            + "\nrenderTruth=" + diagnostics.getRenderTruthText();
    }

    @Override
    public File exportFullReport(File targetFile) throws Exception {
        if (targetFile == null) throw new IllegalArgumentException("targetFile_missing");
        File parent = targetFile.getParentFile();
        if (parent != null && !parent.isDirectory() && !parent.mkdirs()) {
            throw new IllegalStateException("report_dir_unavailable");
        }
        String json = "{"
            + "\"schema\":\"solum_render_report\","
            + "\"source\":\"RenderControlApi\","
            + "\"profile\":\"" + escape(settings.getQualityProfileName()) + "\","
            + "\"renderTruth\":\"" + escape(diagnostics.getRenderTruthText()) + "\","
            + "\"ownershipSummary\":\"" + escape(ownershipMap.shortSummary()) + "\","
            + "\"costCauseSummary\":\"" + escape(diagnostics.getCostCauseSummary()) + "\","
            + "\"note\":\"minimal_api_report_activity_exports_richer_report\""
            + "}";
        FileOutputStream out = new FileOutputStream(targetFile);
        try {
            out.write(json.getBytes("UTF-8"));
        } finally {
            out.close();
        }
        return targetFile;
    }

    @Override
    public void apply() {
        diagnostics.clearNotExposedOrNotVerifiedItems();
        refreshDiagnosticsSummaries();
        if (view == null) {
            diagnostics.setRenderTruthText("render_api_view_missing");
            diagnostics.addNotExposedOrNotVerifiedItem("filament_view_missing");
            return;
        }
        try {
            QualityLevel optionQuality = optionQuality();
            float minScale = dynamicMinScale();
            float maxScale = Math.max(minScale, settings.getRenderScale());

            view.setAntiAliasing(settings.isFxaa() ? AntiAliasing.FXAA : AntiAliasing.NONE);
            actualState.setFxaaApplyStatus(RenderActualState.APPLIED);

            view.setSampleCount(settings.getMsaaSampleCount());
            actualState.setActualMsaa(settings.getMsaaSampleCount());
            actualState.setMsaaApplyStatus("requested_" + settings.getMsaaSampleCount() + "x_actual_" + settings.getMsaaSampleCount() + "x_applied_live_not_runtime_verified");

            view.setAmbientOcclusion(aoEnabled() ? AmbientOcclusion.SSAO : AmbientOcclusion.NONE);
            applyAo(optionQuality);

            boolean shadowsEnabled = !isMode("OFF", settings.getShadowsMode());
            view.setShadowingEnabled(shadowsEnabled);
            applyShadows(shadowsEnabled);

            view.setScreenSpaceRefractionEnabled(settings.isRefraction());
            actualState.setRefractionApplyStatus(settings.isRefraction() ? RenderActualState.APPLIED : "off");

            view.setPostProcessingEnabled(true);
            if (externalBloomOwner) {
                actualState.setBloomApplyStatus(
                    "external_p63_celestial_owner_no_controller_write");
            } else {
                applyBloom(optionQuality);
            }
            applyDynamicResolution(optionQuality, minScale, maxScale);
            applyRenderQuality();
            view.setDithering(settings.isDithering() ? Dithering.TEMPORAL : Dithering.NONE);
            actualState.setDitheringApplyStatus(settings.isDithering() ? "TEMPORAL" : "NONE");
            applyTaa();
            applySsr();

            actualState.setColorApplyStatus("activity_local_applied_by_FilamentGlbPreviewActivity");
            actualState.setFogApplyStatus("activity_local_applied_by_FilamentGlbPreviewActivity");
            actualState.setLightingApplyStatus("activity_local_applied_by_FilamentGlbPreviewActivity");
            actualState.setIblApplyStatus("activity_local_applied_by_FilamentGlbPreviewActivity");
            actualState.setSkyboxApplyStatus("activity_local_applied_by_FilamentGlbPreviewActivity");
            actualState.setSunGlareApplyStatus("activity_local_overlay_not_renderer_core");
            actualState.setModelTransformApplyStatus("activity_local_scene_registry_partial");
            actualState.setCameraApplyStatus("activity_local_modelviewer_camera");
            updateFogTruth();
            diagnostics.addNotExposedOrNotVerifiedItem("color_grading_lifecycle_activity_local");
            diagnostics.addNotExposedOrNotVerifiedItem("fog_options_activity_local");
            diagnostics.addNotExposedOrNotVerifiedItem("lighting_activity_local");
            diagnostics.addNotExposedOrNotVerifiedItem("ibl_skybox_activity_local");
            diagnostics.addNotExposedOrNotVerifiedItem("model_camera_activity_local_scene_registry_partial");
            diagnostics.addNotExposedOrNotVerifiedItem("performance_timing_activity_local");
            diagnostics.setRenderTruthText("render_api_applied profile=" + settings.getQualityProfileName()
                + " msaa=" + actualState.getActualMsaa() + " taa=" + actualState.isActualTaa()
                + " ao=" + actualState.getActualAo() + " bloom=" + actualState.getActualBloom());
        } catch (Throwable t) {
            actualState.setMsaaApplyStatus(RenderActualState.FAILED + ": " + shortMessage(t));
            diagnostics.setRenderTruthText("render_api_apply_failed: " + shortMessage(t));
            diagnostics.addNotExposedOrNotVerifiedItem("render_api_apply_failed");
        }
    }

    @Override public void setQualityProfile(String profileName) { settings.setQualityProfileName(profileName); }
    @Override public void setRenderScale(float scale) { settings.setRenderScale(scale); }
    @Override public void setDynamicResolution(boolean enabled) { settings.setDynamicResolution(enabled); }
    @Override public void setDynamicResolutionPolicy(String policy) {
        settings.setDynamicResolutionPolicy(policy);
    }
    @Override public void setMsaa(int sampleCount) { settings.setMsaaSampleCount(sampleCount); }
    @Override public void setFxaa(boolean enabled) { settings.setFxaa(enabled); }
    @Override public void setTaa(boolean enabled) { settings.setTaa(enabled); }
    @Override public void setDithering(boolean enabled) { settings.setDithering(enabled); }
    @Override public void setSsr(boolean enabled) { settings.setSsr(enabled); }
    @Override public void setRefraction(boolean enabled) { settings.setRefraction(enabled); }
    @Override public void setAoMode(String mode) { settings.setAoMode(mode); }
    @Override public void setAoPipeline(String tier, float resolution) {
        settings.setAoPipelineTier(tier);
        settings.setAoResolution(resolution);
    }
    @Override public void setBloomMode(String mode) { settings.setBloomMode(mode); }
    @Override public void setBloomStrength(float strength) { settings.setBloomStrength(strength); }
    @Override public void setBloomHighlight(float highlight) { settings.setBloomHighlight(highlight); }
    @Override public void setShadowMode(String mode) { settings.setShadowsMode(mode); }
    @Override public void setFogMode(String mode) { settings.setFogMode(mode); }
    @Override public void setFogDensity(float density) { settings.setFogDensity(density); }
    @Override public void setFogHeight(float height) { settings.setFogHeight(height); }
    @Override public void setFogStart(float start) { settings.setFogStart(start); }
    @Override public void setFogEnd(float end) { settings.setFogEnd(end); }
    @Override public void setFogColorRgb(float red, float green, float blue) { settings.setFogColorRgb(red, green, blue); }
    @Override public void setColorExposure(float exposure) { settings.setColorExposure(exposure); }
    @Override public void setColorContrast(float contrast) { settings.setColorContrast(contrast); }
    @Override public void setColorSaturation(float saturation) { settings.setColorSaturation(saturation); }
    @Override public void setColorTemperature(float temperature) { settings.setColorTemperature(temperature); }
    @Override public void setColorTint(float tint) { settings.setColorTint(tint); }
    @Override public void setSunIntensity(float intensity) { settings.setSunIntensity(intensity); }
    @Override public void setAmbientIntensity(float intensity) { settings.setAmbientIntensity(intensity); }
    @Override public void setFillIntensity(float intensity) { settings.setFillIntensity(intensity); }
    @Override public void setBackgroundIntensity(float intensity) { settings.setBackgroundIntensity(intensity); }
    @Override public void setSunDirection(float x, float y, float z) { settings.setSunDirection(x, y, z); }
    @Override public void setLightingPreset(String preset) { settings.setLightingPreset(preset); }
    @Override public void setLightRig(String rig) { settings.setLightRig(rig); }
    @Override public void setIblIntensity(float intensity) { settings.setIblIntensity(intensity); }
    @Override public void setIblRotation(float degrees) { settings.setIblRotation(degrees); }
    @Override public void setSkyboxEnabled(boolean enabled) { settings.setSkyboxEnabled(enabled); }
    @Override public void setSunGlareEnabled(boolean enabled) { settings.setSunGlareEnabled(enabled); }
    @Override public void setSunGlareStrength(float strength) { settings.setSunGlareStrength(strength); }
    @Override public void setSunGlareSize(float size) { settings.setSunGlareSize(size); }
    @Override public void setModelScale(float scale) { settings.setModelScale(scale); }
    @Override public void setModelOffset(float x, float y, float z) { settings.setModelOffset(x, y, z); }
    @Override public void setModelRotation(float x, float y, float z) { settings.setModelRotation(x, y, z); }
    @Override public void setCameraPreset(String preset) { settings.setCameraPreset(preset); }

    private void refreshDiagnosticsSummaries() {
        diagnostics.setOwnershipSummary(ownershipMap.shortSummary());
        diagnostics.setCostDiagnostics(RenderCostDiagnostics.fromSettings(settings));
        updateFogTruth();
    }

    private void updateFogTruth() {
        boolean fogRequested = !isMode("OFF", settings.getFogMode()) && settings.getFogDensity() > 0.0f;
        String confidence;
        String warning;
        if (!fogRequested) {
            confidence = "off";
            warning = "fog_off";
        } else if (settings.isSkyboxEnabled() || settings.getColorExposure() > 1.0f || settings.getBackgroundIntensity() > 0.45f) {
            confidence = "may_be_hidden_by_skybox_or_exposure";
            warning = "fog_requested_but_visibility_depends_on_skybox_exposure_background";
        } else {
            confidence = "visible_likely";
            warning = "visibility_not_runtime_verified";
        }
        actualState.setFogVisibilityConfidence(confidence);
        actualState.setFogWarning(warning);
        diagnostics.setFogDiagnostics(fogRequested ? settings.getFogMode() : "off", actualState.getFogApplyStatus(), confidence, warning);
    }

    private void applyAo(QualityLevel quality) {
        try {
            View.AmbientOcclusionOptions ao = view.getAmbientOcclusionOptions();
            ao.enabled = aoEnabled();
            boolean mobileBalancedLinear = isMode(
                "MOBILE_BALANCED_LINEAR",
                settings.getAoPipelineTier())
                && (isMode("LOW", settings.getQualityProfileName())
                    || isMode("MEDIUM", settings.getQualityProfileName()));
            boolean mobileDepthAware = isMode("MOBILE_DEPTH_AWARE", settings.getAoPipelineTier())
                && (isMode("LOW", settings.getQualityProfileName())
                    || isMode("MEDIUM", settings.getQualityProfileName()));
            boolean mobilePipeline = mobileBalancedLinear || mobileDepthAware;
            QualityLevel requestedQuality = mobilePipeline ? QualityLevel.LOW : quality;
            QualityLevel requestedLowPass = mobilePipeline ? QualityLevel.LOW : quality;
            QualityLevel requestedUpsampling = mobileDepthAware
                ? QualityLevel.HIGH
                : (mobileBalancedLinear ? QualityLevel.MEDIUM : quality);
            float requestedResolution = settings.getAoResolution();
            actualState.setActualAoPipelineTier(settings.getAoPipelineTier());
            actualState.setRequestedAoResolution(requestedResolution);
            actualState.setRequestedAoQuality(requestedQuality.name());
            actualState.setRequestedAoLowPass(requestedLowPass.name());
            actualState.setRequestedAoUpsampling(requestedUpsampling.name());
            ao.quality = requestedQuality;
            ao.lowPassFilter = requestedLowPass;
            ao.upsampling = requestedUpsampling;
            ao.resolution = requestedResolution;
            ao.bias = 0.0005f;
            ao.bilateralThreshold = 0.05f;
            if (isMode("OFF", settings.getAoMode())) {
                ao.radius = 0.0f;
                ao.intensity = 0.0f;
                ao.power = 0.0f;
            } else if (isMode("SOFT", settings.getAoMode())) {
                ao.radius = 0.35f;
                ao.intensity = 0.35f;
                ao.power = 0.8f;
            } else if (isMode("MEDIUM", settings.getAoMode())) {
                ao.radius = 0.55f;
                ao.intensity = 0.8f;
                ao.power = 1.2f;
            } else if (isMode("STRONG", settings.getAoMode())) {
                ao.radius = 0.8f;
                ao.intensity = 1.4f;
                ao.power = 1.8f;
            } else {
                ao.radius = 1.2f;
                ao.intensity = 3.0f;
                ao.power = 3.0f;
            }
            view.setAmbientOcclusionOptions(ao);
            actualState.setActualAo(settings.getAoMode());
            actualState.setActualAoResolution(ao.resolution);
            actualState.setActualAoQuality(ao.quality.name());
            actualState.setActualAoLowPass(ao.lowPassFilter.name());
            actualState.setActualAoUpsampling(ao.upsampling.name());
            actualState.setAoResolutionApplyStatus(
                "CONTROLLER_SETTER_APPLIED_NATIVE_PASS_GRAPH_PENDING");
            actualState.setAoPipelineApplyStatus(
                "SINGLE_OWNER_CONTROLLER_APPLIED_NATIVE_PASS_GRAPH_PENDING");
            actualState.setAoApplyStatus(ao.enabled
                ? RenderActualState.APPLIED + "_single_owner_native_pass_graph_pending"
                : "off_single_owner");
        } catch (Throwable t) {
            actualState.setAoApplyStatus(RenderActualState.FAILED + ": " + shortMessage(t));
            actualState.setAoResolutionApplyStatus(RenderActualState.FAILED + ": " + shortMessage(t));
            actualState.setAoPipelineApplyStatus(RenderActualState.FAILED + ": " + shortMessage(t));
            diagnostics.addNotExposedOrNotVerifiedItem("ao_apply_failed");
        }
    }

    private void applyBloom(QualityLevel quality) {
        try {
            View.BloomOptions bloom = view.getBloomOptions();
            boolean enabled = !isMode("OFF", settings.getBloomMode());
            bloom.enabled = enabled;
            bloom.quality = quality;
            bloom.threshold = true;
            bloom.levels = 6;
            bloom.resolution = 360;
            // Generic rendering must clear every P63-only flare field so stage
            // transitions cannot retain a stale celestial effect.
            bloom.lensFlare = false;
            bloom.starburst = false;
            bloom.chromaticAberration = 0.0f;
            bloom.ghostCount = 0;
            bloom.ghostSpacing = 0.0f;
            bloom.ghostThreshold = 8.0f;
            bloom.haloThickness = 0.0f;
            bloom.haloRadius = 0.0f;
            bloom.haloThreshold = 8.0f;
            if (!enabled) {
                bloom.strength = 0.0f;
                bloom.highlight = 1000.0f;
            } else if (isMode("SOFT", settings.getBloomMode())) {
                bloom.strength = clamp(settings.getBloomStrength(), 0.0f, 0.08f);
                bloom.highlight = clamp(settings.getBloomHighlight(), 500.0f, 1200.0f);
            } else if (isMode("MEDIUM", settings.getBloomMode())) {
                bloom.strength = clamp(settings.getBloomStrength(), 0.0f, 0.14f);
                bloom.highlight = clamp(settings.getBloomHighlight(), 250.0f, 1200.0f);
            } else {
                bloom.strength = clamp(settings.getBloomStrength(), 0.0f, 0.25f);
                bloom.highlight = clamp(settings.getBloomHighlight(), 100.0f, 1200.0f);
            }
            view.setBloomOptions(bloom);
            actualState.setActualBloom(settings.getBloomMode());
            actualState.setActualBloomStrength(bloom.strength);
            actualState.setActualBloomHighlight(bloom.highlight);
            actualState.setBloomApplyStatus(enabled ? RenderActualState.APPLIED + "_not_visual_verified" : "off");
        } catch (Throwable t) {
            actualState.setBloomApplyStatus(RenderActualState.FAILED + ": " + shortMessage(t));
            diagnostics.addNotExposedOrNotVerifiedItem("bloom_apply_failed");
        }
    }

    private void applyDynamicResolution(QualityLevel quality, float minScale, float maxScale) {
        try {
            View.DynamicResolutionOptions dynamic = view.getDynamicResolutionOptions();
            boolean homogeneous = isMode(
                "HOMOGENEOUS_PIXEL_BUDGET",
                settings.getDynamicResolutionPolicy())
                && isMode("MEDIUM", settings.getQualityProfileName());
            dynamic.enabled = settings.isDynamicResolution();
            dynamic.minScale = minScale;
            dynamic.maxScale = maxScale;
            dynamic.quality = quality;
            dynamic.homogeneousScaling = homogeneous;
            view.setDynamicResolutionOptions(dynamic);
            actualState.setActualDynamicResolution(dynamic.enabled);
            actualState.setRequestedDynamicResolutionPolicy(
                settings.getDynamicResolutionPolicy());
            actualState.setActualDynamicResolutionHomogeneous(
                dynamic.homogeneousScaling);
            actualState.setActualDynamicResolutionPolicy(
                dynamic.homogeneousScaling
                    ? "HOMOGENEOUS_PIXEL_BUDGET"
                    : "FILAMENT_MAJOR_AXIS_FIRST");
            actualState.setDynamicMinScale(minScale);
            actualState.setDynamicMaxScale(maxScale);
            actualState.setDynamicResolutionApplyStatus(
                settings.isDynamicResolution() == dynamic.enabled
                    ? RenderActualState.APPLIED
                        + "_single_owner_controller_policy_"
                        + actualState.getActualDynamicResolutionPolicy()
                    : RenderActualState.NOT_VERIFIED);
            actualState.setRenderScaleApplyStatus(RenderActualState.APPLIED);
        } catch (Throwable t) {
            actualState.setDynamicResolutionApplyStatus(RenderActualState.FAILED + ": " + shortMessage(t));
            diagnostics.addNotExposedOrNotVerifiedItem("dynamic_resolution_apply_failed");
        }
    }

    private void applyRenderQuality() {
        View.RenderQuality renderQuality = view.getRenderQuality();
        renderQuality.hdrColorBuffer = isMode("LOW", settings.getQualityProfileName()) ? QualityLevel.LOW
            : (isMode("MEDIUM", settings.getQualityProfileName()) ? QualityLevel.MEDIUM : QualityLevel.HIGH);
        view.setRenderQuality(renderQuality);
    }

    private void applyTaa() {
        try {
            View.TemporalAntiAliasingOptions taa = view.getTemporalAntiAliasingOptions();
            taa.enabled = settings.isTaa();
            taa.filterWidth = 1.0f;
            float profileFeedback = isMode(
                "ULTRA_PREVIEW", settings.getQualityProfileName())
                    ? 0.10f : TAA_FEEDBACK_CURRENT;
            if (!taaFeedbackDiscriminatorActive) {
                taaFeedbackDiscriminatorRequested = profileFeedback;
            }
            taa.feedback = taaFeedbackDiscriminatorActive
                ? taaHistoryRequestedMode.feedback : profileFeedback;
            // Pinned R6 Java/JNI forwards only enabled, feedback and filterWidth. The remaining
            // public Java fields are not reported as applied until the production R7 bridge.
            view.setTemporalAntiAliasingOptions(taa);
            View.TemporalAntiAliasingOptions taaReadback =
                view.getTemporalAntiAliasingOptions();
            taaFeedbackDiscriminatorActual = taaReadback.feedback;
            if (taa.enabled && taaFeedbackDiscriminatorActive) {
                // The standard Java setter owns the common fields and clears fork-only flags.
                // Reapply the explicit session-only discriminator after it.
                SolumFilamentAdaptiveTaaBridge.Result adaptiveReadback =
                    adaptiveTaaBridge().apply(view, taaHistoryRequestedMode);
                if (adaptiveReadback.success) {
                    taaHistoryActualMode = adaptiveReadback.actualMode;
                    taaFeedbackDiscriminatorActual = adaptiveReadback.actualFeedback;
                    taaFeedbackDiscriminatorStatus = adaptiveReadback.reason;
                } else {
                    // setTemporalAntiAliasingOptions above already restored stock/legacy flags.
                    // Keep rendering instead of leaving an unverified partially applied mode.
                    taaHistoryActualMode =
                        SolumFilamentAdaptiveTaaBridge.Mode.LEGACY_008;
                    taaFeedbackDiscriminatorActual = taaReadback.feedback;
                    taaFeedbackDiscriminatorStatus =
                        "session_history_unavailable_legacy_fallback_"
                        + adaptiveReadback.reason;
                }
            } else if (!taaFeedbackDiscriminatorActive) {
                taaHistoryActualMode =
                    SolumFilamentAdaptiveTaaBridge.Mode.LEGACY_008;
                taaFeedbackDiscriminatorStatus = taa.enabled
                    ? "profile_legacy_history"
                    : "taa_disabled_legacy_history_flags";
            }
            if (singleTaauRequested) {
                singleTaauNativeTouched = true;
                singleTaauResult = singleTaauBridge().apply(
                    view, SolumFilamentTaaUpscalingBridge.SINGLE_TAAU_FACTOR);
            } else if (singleTaauNativeTouched) {
                singleTaauResult = singleTaauBridge().apply(
                    view, SolumFilamentTaaUpscalingBridge.BASELINE_FACTOR);
                if (singleTaauResult.success) singleTaauNativeTouched = false;
            }
            actualState.setActualTaa(taa.enabled);
            actualState.setTaaApplyStatus(settings.isTaa() == taa.enabled
                ? RenderActualState.APPLIED
                    + "_r6_native_forwarded_enabled_feedback_filterWidth_only_single_taau="
                    + singleTaauResult.reason
                    + "_taa_feedback_requested=" + taa.feedback
                    + "_actual=" + taaReadback.feedback
                    + "_discriminator=" + taaFeedbackDiscriminatorActive
                    + "_history_mode=" + taaHistoryActualMode
                    + "_history_clears=" + taaFeedbackHistoryClearCount
                : RenderActualState.NOT_VERIFIED);
        } catch (Throwable t) {
            singleTaauResult = SolumFilamentTaaUpscalingBridge.Result.failed(
                singleTaauRequested
                    ? SolumFilamentTaaUpscalingBridge.SINGLE_TAAU_FACTOR
                    : SolumFilamentTaaUpscalingBridge.BASELINE_FACTOR,
                "taa_apply_exception_" + t.getClass().getSimpleName());
            actualState.setActualTaa(false);
            actualState.setTaaApplyStatus(RenderActualState.FAILED + ": " + shortMessage(t));
            diagnostics.addNotExposedOrNotVerifiedItem("taa_apply_failed");
        }
    }

    private void applySsr() {
        try {
            View.ScreenSpaceReflectionsOptions ssr = view.getScreenSpaceReflectionsOptions();
            ssr.enabled = settings.isSsr();
            ssr.thickness = 0.08f;
            ssr.bias = 0.01f;
            ssr.maxDistance = isMode("ULTRA_PREVIEW", settings.getQualityProfileName()) ? 4.0f : 2.0f;
            ssr.stride = isMode("ULTRA_PREVIEW", settings.getQualityProfileName()) ? 1.0f : 2.0f;
            view.setScreenSpaceReflectionsOptions(ssr);
            actualState.setSsrApplyStatus(settings.isSsr() ? RenderActualState.APPLIED + "_manual_heavy_not_gpu_verified" : "off");
        } catch (Throwable t) {
            actualState.setSsrApplyStatus(RenderActualState.FAILED + ": " + shortMessage(t));
            diagnostics.addNotExposedOrNotVerifiedItem("ssr_apply_failed");
        }
    }

    private void applyShadows(boolean enabled) {
        try {
            if (!enabled) {
                actualState.setActualShadows("OFF");
                actualState.setShadowsApplyStatus("off");
                return;
            }
            if (isMode("MEDIUM", settings.getShadowsMode())) {
                view.setShadowType(ShadowType.DPCF);
            } else {
                view.setShadowType(ShadowType.PCF);
            }
            actualState.setActualShadows(settings.getShadowsMode());
            actualState.setShadowsApplyStatus(RenderActualState.APPLIED + "_filament_default_map_not_visual_verified");
        } catch (Throwable t) {
            actualState.setShadowsApplyStatus(RenderActualState.FAILED + ": " + shortMessage(t));
            diagnostics.addNotExposedOrNotVerifiedItem("shadow_type_apply_failed");
        }
    }

    private static List<RenderFeatureDescriptor> buildFeatureDescriptors() {
        List<RenderFeatureDescriptor> out = new ArrayList<>();
        out.add(feature("quality_profile", "Quality profile", "quality", "free", "low_safe", "controller_owned", ""));
        out.add(feature("render_scale", "Render scale", "quality", "high", "medium_safe", "controller_owned", "1.0 can be expensive on high-res phones"));
        out.add(feature("dynamic_resolution", "Dynamic resolution", "quality", "free", "low_safe", "controller_owned", "keep enabled for phone preview"));
        out.add(feature("msaa", "MSAA", "quality", "high", "medium_safe", "controller_owned", "4x is high estimated cost"));
        out.add(feature("fxaa", "FXAA", "quality", "low", "low_safe", "controller_owned", ""));
        out.add(feature("taa", "TAA", "quality", "medium", "experimental", "partial", "not free; visual/runtime confidence pending"));
        out.add(feature("dithering", "Dithering", "postfx", "low", "low_safe", "controller_owned", ""));
        out.add(feature("ssr", "SSR", "postfx", "extreme", "screenshot_only", "partial", "gameplay unsafe on Mali until proven"));
        out.add(feature("refraction", "Refraction", "postfx", "medium", "experimental", "partial", "screen-space only; material transmission is separate"));
        out.add(feature("ao", "AO", "postfx", "medium", "medium_safe", "partial", "strong/debug modes can be expensive"));
        out.add(feature("bloom", "Bloom", "postfx", "medium", "medium_safe", "partial", "high mode can be expensive"));
        out.add(feature("shadows", "Shadows", "lighting", "medium", "medium_safe", "partial", "Filament default shadow settings not fully exposed"));
        out.add(feature("fog", "Fog", "scene", "low", "medium_safe", "activity_local", "visibility can be hidden by skybox/exposure/background"));
        out.add(feature("color_grading", "Color grading", "postfx", "low", "low_safe", "activity_local", ""));
        out.add(feature("lighting_core", "Lighting core", "lighting", "low", "low_safe", "activity_local", ""));
        out.add(feature("ibl", "IBL", "lighting", "medium", "medium_safe", "activity_local", "large/high intensity IBL needs future probe"));
        out.add(feature("skybox", "Skybox", "scene", "medium", "medium_safe", "activity_local", ""));
        out.add(feature("sun_glare", "Sun glare", "postfx", "low", "experimental", "activity_local", "overlay, not renderer core"));
        out.add(feature("camera_model_transform", "Camera/model transform", "scene", "free", "low_safe", "partial", "SceneRegistry owns summary only"));
        out.add(feature("fps_timing", "FPS timing", "debug", "low", "low_safe", "partial", "FrameMetrics only; GPU timing may be unavailable"));
        return out;
    }

    private static RenderFeatureDescriptor feature(String id, String label, String category, String mobileCost,
            String mobileSafe, String status, String warning) {
        return new RenderFeatureDescriptor(id, label, category, mobileCost, mobileSafe, status, warning);
    }

    private boolean aoEnabled() {
        return !isMode("OFF", settings.getAoMode());
    }

    private QualityLevel optionQuality() {
        return isMode("LOW", settings.getQualityProfileName()) ? QualityLevel.LOW : QualityLevel.MEDIUM;
    }

    private float dynamicMinScale() {
        if (!settings.isDynamicResolution()) return settings.getRenderScale();
        if (isMode("LOW", settings.getQualityProfileName())) return 0.58f;
        if (isMode("MEDIUM", settings.getQualityProfileName())) return 0.72f;
        return 0.86f;
    }

    private static boolean isMode(String expected, String actual) {
        return expected.equalsIgnoreCase(actual == null ? "" : actual.trim());
    }

    private static float clamp(float value, float min, float max) {
        return Math.max(min, Math.min(max, value));
    }

    private static String shortMessage(Throwable t) {
        String msg = t == null ? "unknown" : t.getMessage();
        if (msg == null || msg.trim().isEmpty()) msg = t == null ? "unknown" : t.getClass().getSimpleName();
        return msg.replace('\n', ' ').replace('\r', ' ').toLowerCase(Locale.US);
    }

    private static String escape(String value) {
        if (value == null) return "";
        return value.replace("\\", "\\\\").replace("\"", "\\\"");
    }
}
