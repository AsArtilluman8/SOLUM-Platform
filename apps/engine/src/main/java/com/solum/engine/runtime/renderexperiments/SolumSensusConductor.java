package com.solum.engine.runtime.renderexperiments;

import com.solum.engine.render.field.SolumUnifiedTypedWorkV1;

import java.util.Locale;
import java.util.Arrays;
import java.util.concurrent.atomic.AtomicLong;
import java.util.concurrent.atomic.AtomicReference;

/**
 * Single app-side decision owner for public-Filament Sensus work.
 *
 * <p>The Conductor never renders and never invents an occlusion result. It admits selector and
 * scene-membership work, retains decisions only inside an exact validity envelope, budgets
 * optional representation transitions, and publishes non-overlapping work-removal truth.
 * Filament remains the execution owner.</p>
 */
public final class SolumSensusConductor {
    public enum Mode { SOURCE_BASELINE, CARDINAL }
    public enum Admission { REQUIRED_NOW, REFINABLE, DEFERABLE, DROP_SUPERSEDED }
    public enum SemanticTier { SOURCE, MID_HQ, MID, FAR }

    public static final class FrameInput {
        public long presentedFrame;
        public float cameraX;
        public float cameraY;
        public float cameraZ;
        public float forwardX;
        public float forwardY;
        public float forwardZ;
        public float projectionX;
        public float projectionY;
        public int viewportWidth;
        public int viewportHeight;
        public float characterX;
        public float characterY;
        public float characterZ;
        public boolean characterActive;
        public long geometryRevision;
        public long representationRevision;
        public long materialRevision;
        public long interactionRevision;
    }

    public static final class Readback {
        public final boolean requested;
        public final boolean actual;
        public final Mode mode;
        public final String disabledReason;
        public final long[] activeRepresentationCounts;
        public final int activeVisibilitySkip;
        public final long activeFarCount;
        public final long activeMaterialTierCount;
        public final boolean conductorActual;
        public final long selectorEvaluations;
        public final long decisionReuses;
        public final long conductorNanos;
        public final long lastConductorNanos;
        public final long conductorP50Nanos;
        public final long conductorP95Nanos;
        public final long conductorP99Nanos;
        public final long requiredTransitions;
        public final long optionalTransitions;
        public final long heldTransitions;
        public final long frustumWorkRemoved;
        public final long representationWorkRemoved;
        public final long finalSubmittedWork;
        public final String publicApiBlocker;
        public final long revision;
        public final SolumScenexusSensusAdapter.Result authority;
        public final long authoritySyncCount;
        public final SolumMaterionFormaV1.RuntimeReadback materionForma;

        Readback(
                boolean requested, boolean actual, Mode mode, String disabledReason,
                long[] activeRepresentationCounts, int activeVisibilitySkip,
                long activeFarCount, long activeMaterialTierCount, boolean conductorActual,
                long selectorEvaluations, long decisionReuses, long conductorNanos,
                long lastConductorNanos, long conductorP50Nanos,
                long conductorP95Nanos, long conductorP99Nanos,
                long requiredTransitions, long optionalTransitions,
                long heldTransitions, long frustumWorkRemoved,
                long representationWorkRemoved, long finalSubmittedWork,
                String publicApiBlocker, long revision,
                SolumScenexusSensusAdapter.Result authority,
                long authoritySyncCount,
                SolumMaterionFormaV1.RuntimeReadback materionForma) {
            this.requested = requested;
            this.actual = actual;
            this.mode = mode;
            this.disabledReason = disabledReason;
            this.activeRepresentationCounts = activeRepresentationCounts.clone();
            this.activeVisibilitySkip = activeVisibilitySkip;
            this.activeFarCount = activeFarCount;
            this.activeMaterialTierCount = activeMaterialTierCount;
            this.conductorActual = conductorActual;
            this.selectorEvaluations = selectorEvaluations;
            this.decisionReuses = decisionReuses;
            this.conductorNanos = conductorNanos;
            this.lastConductorNanos = lastConductorNanos;
            this.conductorP50Nanos = conductorP50Nanos;
            this.conductorP95Nanos = conductorP95Nanos;
            this.conductorP99Nanos = conductorP99Nanos;
            this.requiredTransitions = requiredTransitions;
            this.optionalTransitions = optionalTransitions;
            this.heldTransitions = heldTransitions;
            this.frustumWorkRemoved = frustumWorkRemoved;
            this.representationWorkRemoved = representationWorkRemoved;
            this.finalSubmittedWork = finalSubmittedWork;
            this.publicApiBlocker = publicApiBlocker;
            this.revision = revision;
            this.authority = authority;
            this.authoritySyncCount = authoritySyncCount;
            this.materionForma = materionForma;
        }

        public String toJson() {
            long source = activeRepresentationCounts[SemanticTier.SOURCE.ordinal()];
            long midHq = activeRepresentationCounts[SemanticTier.MID_HQ.ordinal()];
            long mid = activeRepresentationCounts[SemanticTier.MID.ordinal()];
            long far = activeRepresentationCounts[SemanticTier.FAR.ordinal()];
            long optimized = midHq + mid + far + activeVisibilitySkip;
            long sourcePassthrough = authority == null ? source
                : authority.sourceOnlyRecords + source;
            boolean authorityActive = actual && mode == Mode.CARDINAL
                && authority != null && authority.activationReady();
            boolean healthy = authority != null && authority.healthy
                && (!requested || authorityActive);
            boolean effective = authorityActive && optimized > 0L
                && frustumWorkRemoved + representationWorkRemoved > 0L;
            String actualAuthorityMode = authorityActive
                ? "UNIVERSAL_AUTHORITY_V1"
                : authority != null && authority.providerReady
                    ? "MAPPED_READY_AUTHORITY_INACTIVE" : "BASELINE_FALLBACK";
            String scenexus = scenexusJson(authority, authorityActive, authoritySyncCount);
            String veritas = String.format(Locale.US,
                "{\"schema\":\"solum.veritas.sensus_authority/v1\","
                    + "\"requested\":%s,\"actual\":\"%s\","
                    + "\"actualActive\":%s,\"effective\":%s,\"healthy\":%s,"
                    + "\"authorityRecords\":%d,\"eligibleRecords\":%d,"
                    + "\"sourceOnlyRecords\":%d,"
                    + "\"effectiveOptimizedRecords\":%d,"
                    + "\"sourcePassthroughRecords\":%d,"
                    + "\"fallbackRecords\":%d,"
                    + "\"nonVegetationAuthorityRecords\":%d,"
                    + "\"nonVegetationOptimizedRecords\":%d,"
                    + "\"scopeNote\":\"CARDINAL_FULL_V1_IS_CURRENT_SUBSET_EXECUTION_NOT_FULL_RENDERER_WIDE_SENSUS\"}",
                requested, actualAuthorityMode, authorityActive, effective, healthy,
                authority == null ? 0 : authority.authorityRecords,
                authority == null ? 0 : authority.alternateEligibleRecords,
                authority == null ? 0 : authority.sourceOnlyRecords,
                optimized, sourcePassthrough,
                authority == null ? 0 : authority.localFallbackRecords,
                authority == null ? 0 : authority.nonVegetationAuthorityRecords,
                authority == null ? 0 : authority.nonVegetationOptimizedRecords);
            return String.format(Locale.US,
                "{\"schema\":\"solum.sensus_conductor/v1\","
                    + "\"requested\":%s,\"actual\":%s,\"mode\":\"%s\","
                    + "\"disabledReason\":\"%s\",\"conductorActual\":%s,"
                    + "\"activeRepresentationCounts\":{\"SOURCE\":%d,"
                    + "\"MID_HQ\":%d,\"MID\":%d,\"FAR\":%d},"
                    + "\"activeVisibilitySkip\":%d,\"activeFarCount\":%d,"
                    + "\"activeMaterialTierCount\":%d,"
                    + "\"selectorEvaluations\":%d,\"decisionReuses\":%d,"
                    + "\"conductorNanos\":%d,\"lastConductorNanos\":%d,"
                    + "\"conductorP50Nanos\":%d,\"conductorP95Nanos\":%d,"
                    + "\"conductorP99Nanos\":%d,"
                    + "\"transitionBudget\":{\"required\":%d,\"optional\":%d,"
                    + "\"held\":%d},\"workLedger\":{\"order\":"
                    + "\"FRUSTUM_THEN_REPRESENTATION_THEN_MATERIAL_THEN_REUSE\","
                    + "\"frustumRemoved\":%d,\"representationRemoved\":%d,"
                    + "\"finalSubmitted\":%d,\"doubleCounting\":false},"
                    + "\"publicApiBlocker\":\"%s\",\"revision\":%d,"
                    + "\"scenexus\":%s,\"veritas\":%s,\"materionForma\":%s}",
                requested, actual, mode.name(), escape(disabledReason), conductorActual,
                source, midHq, mid, far,
                activeVisibilitySkip, activeFarCount, activeMaterialTierCount,
                selectorEvaluations, decisionReuses, conductorNanos, lastConductorNanos,
                conductorP50Nanos, conductorP95Nanos, conductorP99Nanos,
                requiredTransitions, optionalTransitions, heldTransitions,
                frustumWorkRemoved, representationWorkRemoved, finalSubmittedWork,
                escape(publicApiBlocker), revision, scenexus, veritas,
                materionForma == null
                    ? SolumMaterionFormaV1.RuntimeReadback.idle().toJson()
                    : materionForma.toJson());
        }

        private static String scenexusJson(
                SolumScenexusSensusAdapter.Result value,
                boolean authorityActive, long authoritySyncCount) {
            if (value == null) {
                return "{\"loadState\":\"NOT_BOUND\",\"healthy\":false,"
                    + "\"authorityActive\":false,\"fallbackReason\":"
                    + "\"SCENEXUS_AUTHORITY_NOT_BOUND\"}";
            }
            return String.format(Locale.US,
                "{\"loadState\":\"%s\",\"loadDetail\":\"%s\","
                    + "\"schemaVersion\":\"%d.%d\",\"packageGeneration\":%d,"
                    + "\"packageBuildId\":\"%s\",\"packageRootSha256\":\"%s\","
                    + "\"inventoryFingerprint\":\"%s\",\"mappedPackageBytes\":%d,"
                    + "\"totalRecords\":%d,\"vegetationRecords\":%d,"
                    + "\"nonVegetationRecords\":%d,\"authorityRecords\":%d,"
                    + "\"alternateEligibleRecords\":%d,\"sourceOnlyRecords\":%d,"
                    + "\"nonVegetationAuthorityRecords\":%d,"
                    + "\"localFallbackRecords\":%d,"
                    + "\"runtimeInputParity\":\"%s\","
                    + "\"parityExpected\":%d,\"parityMatched\":%d,"
                    + "\"parityHash\":\"%s\",\"mismatchDetail\":\"%s\","
                    + "\"providerLoadCount\":%d,\"providerRemapCount\":0,"
                    + "\"authorityBuildCount\":%d,\"authoritySyncCount\":%d,"
                    + "\"authorityActive\":%s,\"healthy\":%s,"
                    + "\"fallbackReason\":\"%s\"}",
                escape(value.loadState), escape(value.loadDetail),
                value.schemaMajor, value.schemaMinor, value.packageGeneration,
                escape(value.packageBuildId), escape(value.packageRootSha256),
                escape(value.inventoryFingerprint), value.mappedPackageBytes,
                value.totalRecords, value.vegetationRecords,
                value.nonVegetationRecords, value.authorityRecords,
                value.alternateEligibleRecords, value.sourceOnlyRecords,
                value.nonVegetationAuthorityRecords, value.localFallbackRecords,
                value.parityStatus(), value.parityExpected, value.parityMatched,
                value.parityHashHex(), escape(value.mismatchDetail),
                value.providerLoadCount, value.authorityBuildCount,
                authoritySyncCount, authorityActive, value.healthy,
                value.localFallbackRecords == 0 ? "none" : "LOCAL_SOURCE_FALLBACK");
        }
    }

    private static final int OPTIONAL_TRANSITIONS_PER_PRESENTED_FRAME = 24;
    private static final String R22_OCCLUSION_BLOCKER =
        "BLOCKED_BY_PUBLIC_API_R22_NO_MAIN_DEPTH_CONSERVATIVE_QUERY";

    private boolean requested;
    private boolean actual;
    private Mode mode = Mode.SOURCE_BASELINE;
    private String disabledReason = "none";
    private FrameInput lastEvaluated;
    private long revision;
    private long selectorEvaluations;
    private long decisionReuses;
    private long conductorNanos;
    private long lastConductorNanos;
    private final long[] conductorSamples = new long[256];
    private int conductorSampleCount;
    private int conductorSampleCursor;
    private long transitionFrame = Long.MIN_VALUE;
    private int optionalTransitionsThisFrame;
    private long requiredTransitions;
    private long optionalTransitions;
    private long heldTransitions;
    private final long[] activeRepresentationCounts =
        new long[SemanticTier.values().length];
    private int activeVisibilitySkip;
    private long activeMaterialTierCount;
    private long frustumWorkRemoved;
    private long representationWorkRemoved;
    private long finalSubmittedWork;
    private SolumScenexusSensusAdapter.Result authority;
    private long authoritySyncCount;
    private SolumMaterionFormaV1.RuntimeReadback materionForma =
        SolumMaterionFormaV1.RuntimeReadback.idle();
    private final AtomicLong unifiedNextPublishedGeneration = new AtomicLong(0L);
    private final AtomicReference<SolumUnifiedTypedWorkV1.DecisionGeneration>
        unifiedPublishedDecision = new AtomicReference<>();
    private long unifiedRequestedGeneration;
    private long unifiedConsumedGeneration;
    private long unifiedPresentedGeneration;
    private SolumUnifiedTypedWorkV1.RequestedMode unifiedRequestedMode =
        SolumUnifiedTypedWorkV1.RequestedMode.BASELINE_SOURCE;
    private SolumUnifiedTypedWorkV1.RequestedMode unifiedPresentedMode =
        SolumUnifiedTypedWorkV1.RequestedMode.BASELINE_SOURCE;
    private SolumUnifiedTypedWorkV1.ReasonCode unifiedFallbackReason =
        SolumUnifiedTypedWorkV1.ReasonCode.NONE;
    private long unifiedPublishCount;
    private long unifiedMismatchFallbacks;
    private long unifiedSourceDecisions;
    private long unifiedFieldDecisions;
    private long unifiedSkipDecisions;
    private long unifiedReuseDecisions;
    private long unifiedCandidateWorkUnits;
    private long unifiedAdmittedWorkUnits;
    private long unifiedCurrentWorkUnits;
    private long unifiedFallbackWorkUnits;
    private long unifiedUpdateCandidates;
    private long unifiedUpdatesExecuted;
    private long unifiedUpdatesSkippedUnchanged;
    private long unifiedForcedCurrentUpdates;
    private String unifiedFailureOwner = "none";
    private String unifiedFailureInput = "none";
    private String unifiedFailureExpected = "none";
    private String unifiedFailureActual = "none";
    private String unifiedFailureAction = "none";
    // Bounded causal-debug timing. These counters are observational only and never enter policy.
    private long unifiedDecisionBuildNanos;
    private long unifiedSelectionNanos;
    private long unifiedGenerationBuildNanos;
    private long unifiedAtomicPublishNanos;
    private long unifiedDecisionBuildCalls;

    /** One-time prepared authority binding. It does not own selection policy or execution. */
    public void bindUniversalAuthority(SolumScenexusSensusAdapter.Result value) {
        if (value == null || !value.activationReady()) {
            throw new IllegalArgumentException("scenexus_authority_not_ready");
        }
        if (authority != null
                && authority.packageGeneration == value.packageGeneration
                && authority.inventoryFingerprint.equals(value.inventoryFingerprint)
                && authority.parityHash == value.parityHash) {
            return;
        }
        authority = value;
        authoritySyncCount++;
        lastEvaluated = null;
        revision++;
    }

    /** Prevalidates all resources before making CARDINAL actual. */
    public boolean requestEnabled(
            boolean enabled, boolean selectorReady, boolean candidatesPrewarmed) {
        requested = enabled;
        if (!enabled) {
            actual = false;
            mode = Mode.SOURCE_BASELINE;
            disabledReason = "none";
            lastEvaluated = null;
            clearActiveCounts();
            revision++;
            return true;
        }
        if (authority == null || !authority.activationReady()
                || !selectorReady || !candidatesPrewarmed) {
            actual = false;
            mode = Mode.SOURCE_BASELINE;
            disabledReason = authority == null || !authority.activationReady()
                ? "SCENEXUS_AUTHORITY_NOT_READY"
                : !selectorReady ? "SELECTOR_OR_METADATA_NOT_READY"
                    : "CANDIDATES_NOT_PREWARMED";
            lastEvaluated = null;
            clearActiveCounts();
            revision++;
            return false;
        }
        actual = true;
        mode = Mode.CARDINAL;
        disabledReason = "none";
        lastEvaluated = null;
        revision++;
        return true;
    }

    /**
     * Returns true only when a visibility/representation-affecting input changed.
     * Lighting and Cloud revisions intentionally do not invalidate foliage geometry decisions.
     */
    public boolean shouldEvaluate(FrameInput input) {
        return shouldEvaluate(input, false);
    }

    /**
     * A pending selector dwell is an expiring decision, not a reusable stable decision. Keep
     * evaluating it until the selector commits or cancels the transition; afterward the exact
     * validity-envelope cache resumes automatically.
     */
    public boolean shouldEvaluate(FrameInput input, boolean selectorTransitionPending) {
        long started = System.nanoTime();
        boolean evaluate = actual && valid(input)
            && (selectorTransitionPending || lastEvaluated == null
                || !sameValidityEnvelope(lastEvaluated, input));
        if (!actual || !valid(input)) evaluate = actual;
        if (evaluate) {
            selectorEvaluations++;
            lastEvaluated = copy(input);
        } else if (actual) {
            decisionReuses++;
        }
        lastConductorNanos = Math.max(0L, System.nanoTime() - started);
        conductorNanos += lastConductorNanos;
        conductorSamples[conductorSampleCursor] = lastConductorNanos;
        conductorSampleCursor = (conductorSampleCursor + 1) % conductorSamples.length;
        conductorSampleCount = Math.min(conductorSamples.length, conductorSampleCount + 1);
        return evaluate;
    }

    /** Begins the bounded app-side scene-transition window. */
    public void beginPresentedFrame(long presentedFrame) {
        if (transitionFrame == presentedFrame) return;
        transitionFrame = presentedFrame;
        optionalTransitionsThisFrame = 0;
    }

    public boolean admitTransition(Admission admission) {
        if (admission == null || admission == Admission.DROP_SUPERSEDED) return false;
        if (admission == Admission.REQUIRED_NOW) {
            requiredTransitions++;
            return true;
        }
        if (admission == Admission.DEFERABLE) {
            heldTransitions++;
            return false;
        }
        if (optionalTransitionsThisFrame < OPTIONAL_TRANSITIONS_PER_PRESENTED_FRAME) {
            optionalTransitionsThisFrame++;
            optionalTransitions++;
            return true;
        }
        heldTransitions++;
        return false;
    }

    public void recordSelection(
            SolumMeadowProjectedErrorSelector selector,
            SolumMeadowProjectedErrorSelector.Snapshot snapshot) {
        clearActiveCounts();
        if (!actual || selector == null || snapshot == null) return;
        for (int index = 0; index < selector.groups().size(); index++) {
            if (!selector.renderVisible(index)) continue;
            if (selector.tier(index) == SolumMeadowProjectedErrorSelector.Tier.SOURCE) {
                activeRepresentationCounts[SemanticTier.SOURCE.ordinal()]++;
                continue;
            }
            SemanticTier tier = semanticTier(selector.selectedRepresentation(index));
            activeRepresentationCounts[tier.ordinal()]++;
        }
        activeVisibilitySkip = snapshot.frustumRejectedGroups;
        activeMaterialTierCount = activeRepresentationCounts[SemanticTier.MID.ordinal()]
            + activeRepresentationCounts[SemanticTier.FAR.ordinal()];
        frustumWorkRemoved = snapshot.frustumBaselineTrianglesSkipped;
        representationWorkRemoved = snapshot.representationTrianglesRemovedAfterFrustum;
        finalSubmittedWork = snapshot.finalSceneTrianglesSubmitted;
    }

    /**
     * Publishes work that is actually installed in the Filament Scene after transition
     * admission. Desired selector tiers are intentionally not accepted as execution proof.
     */
    public void recordActualSelection(
            long sourceCount, long midHqCount, long midCount, long farCount,
            int visibilitySkip, long materialTierCount,
            long frustumRemoved, long representationRemoved, long finalSubmitted) {
        clearActiveCounts();
        activeRepresentationCounts[SemanticTier.SOURCE.ordinal()] =
            Math.max(0L, sourceCount);
        activeRepresentationCounts[SemanticTier.MID_HQ.ordinal()] =
            Math.max(0L, midHqCount);
        activeRepresentationCounts[SemanticTier.MID.ordinal()] =
            Math.max(0L, midCount);
        activeRepresentationCounts[SemanticTier.FAR.ordinal()] =
            Math.max(0L, farCount);
        activeVisibilitySkip = Math.max(0, visibilitySkip);
        activeMaterialTierCount = Math.max(0L, materialTierCount);
        frustumWorkRemoved = Math.max(0L, frustumRemoved);
        representationWorkRemoved = Math.max(0L, representationRemoved);
        finalSubmittedWork = Math.max(0L, finalSubmitted);
    }

    /** Admits a material alternative only inside the already-active universal authority. */
    public SolumMaterionFormaV1.Admission admitForma(
            boolean requested, SolumMaterionFormaV1.Analysis analysis,
            String candidateId, int preparedRecords) {
        return SolumMaterionFormaV1.admit(
            requested, actual && mode == Mode.CARDINAL,
            analysis, candidateId, preparedRecords);
    }

    /** Records execution readback; this never changes representation or geometry policy. */
    public void recordFormaActual(SolumMaterionFormaV1.RuntimeReadback value) {
        SolumMaterionFormaV1.RuntimeReadback next = value == null
            ? SolumMaterionFormaV1.RuntimeReadback.idle() : value;
        if (materionForma.toJson().equals(next.toJson())) return;
        materionForma = next;
        revision++;
    }

    /**
     * The only API that may build and publish a final unified typed decision generation.
     *
     * <p>Evaluators are immutable messages and have no reference to the atomic publication
     * owner. Any incomplete/mixed generation publishes an all-SOURCE/all-CURRENT fail-closed
     * generation for the same canonical input rows.</p>
     */
    public synchronized SolumUnifiedTypedWorkV1.DecisionGeneration
            buildAndPublishUnifiedDecision(
                    SolumUnifiedTypedWorkV1.InputSnapshot input,
                    SolumUnifiedTypedWorkV1.EvaluationBundle evaluators,
                    SolumUnifiedTypedWorkV1.RequestedMode requestedMode) {
        long diagnosticBuildStarted = System.nanoTime();
        unifiedDecisionBuildCalls++;
        SolumUnifiedTypedWorkV1.RequestedMode requested = requestedMode == null
            ? SolumUnifiedTypedWorkV1.RequestedMode.BASELINE_SOURCE : requestedMode;
        unifiedRequestedMode = requested;
        unifiedRequestedGeneration = input == null ? 0L : input.inputGeneration;

        SolumUnifiedTypedWorkV1.DecisionGeneration prior = unifiedPublishedDecision.get();
        boolean complete = input != null
            && (prior == null || input.inputGeneration > prior.requestedGeneration) && (requested
            == SolumUnifiedTypedWorkV1.RequestedMode.BASELINE_SOURCE
                || evaluators != null && evaluators.matches(input));
        SolumUnifiedTypedWorkV1.ReasonCode fallback = complete
            ? SolumUnifiedTypedWorkV1.ReasonCode.NONE
            : SolumUnifiedTypedWorkV1.ReasonCode.DECISION_GENERATION_INCOMPLETE;
        SolumUnifiedTypedWorkV1.RequestedMode actual = complete ? requested
            : SolumUnifiedTypedWorkV1.RequestedMode.BASELINE_SOURCE;
        int count = input == null ? 0 : input.size();
        SolumUnifiedTypedWorkV1.WorkUnitDecision[] decisions =
            new SolumUnifiedTypedWorkV1.WorkUnitDecision[count];

        long source = 0L;
        long field = 0L;
        long skipped = 0L;
        long reused = 0L;
        long fallbackUnits = 0L;
        long diagnosticSelectionStarted = System.nanoTime();
        for (int index = 0; index < count; index++) {
            SolumUnifiedTypedWorkV1.WorkUnitInput unit = input.get(index);
            SolumUnifiedTypedWorkV1.WorkUnitDecision decision;
            if (actual == SolumUnifiedTypedWorkV1.RequestedMode.BASELINE_SOURCE) {
                SolumUnifiedTypedWorkV1.ReasonCode reason = fallback
                    != SolumUnifiedTypedWorkV1.ReasonCode.NONE ? fallback
                    : unit.sourceHandle == 0
                        ? SolumUnifiedTypedWorkV1.ReasonCode.SOURCE_HANDLE_INVALID
                        : SolumUnifiedTypedWorkV1.ReasonCode.BASELINE_SOURCE;
                decision = sourceCurrentDecision(unit, reason);
            } else {
                decision = buildUnifiedDecision(unit, evaluators.sensus(index),
                    evaluators.field(index), evaluators.tessera(index));
            }
            decisions[index] = decision;
            if (decision.admission == SolumUnifiedTypedWorkV1.Admission.PROVEN_SKIP) skipped++;
            else if (decision.representation
                    == SolumUnifiedTypedWorkV1.Representation.FIELD) field++;
            else source++;
            if (decision.reuse == SolumUnifiedTypedWorkV1.Reuse.REUSE) reused++;
            if (decision.reason != SolumUnifiedTypedWorkV1.ReasonCode.NONE
                    && decision.reason != SolumUnifiedTypedWorkV1.ReasonCode.BASELINE_SOURCE
                    && decision.reason != SolumUnifiedTypedWorkV1.ReasonCode.PROVEN_IRRELEVANT) {
                fallbackUnits++;
            }
        }
        unifiedSelectionNanos += Math.max(0L,
            System.nanoTime() - diagnosticSelectionStarted);

        long diagnosticGenerationStarted = System.nanoTime();
        long next = nextUnifiedGeneration(unifiedRequestedGeneration);
        boolean healthy = complete && fallback == SolumUnifiedTypedWorkV1.ReasonCode.NONE;
        SolumUnifiedTypedWorkV1.DecisionGeneration generation =
            new SolumUnifiedTypedWorkV1.DecisionGeneration(
                unifiedRequestedGeneration, next, requested, actual, healthy,
                fallback, decisions);
        unifiedGenerationBuildNanos += Math.max(0L,
            System.nanoTime() - diagnosticGenerationStarted);
        // This is the single release-publication boundary. Readers see the old or new complete
        // immutable generation, never a half-filled decision array.
        long diagnosticPublishStarted = System.nanoTime();
        unifiedPublishedDecision.set(generation);
        unifiedAtomicPublishNanos += Math.max(0L,
            System.nanoTime() - diagnosticPublishStarted);
        unifiedPublishCount++;
        if (!complete) unifiedMismatchFallbacks++;
        unifiedSourceDecisions = source;
        unifiedFieldDecisions = field;
        unifiedSkipDecisions = skipped;
        unifiedReuseDecisions = reused;
        unifiedCandidateWorkUnits = count;
        unifiedAdmittedWorkUnits = source + field;
        unifiedCurrentWorkUnits = source + field - reused;
        unifiedFallbackWorkUnits = fallbackUnits;
        unifiedUpdateCandidates += count;
        unifiedUpdatesExecuted += source + field - reused;
        unifiedUpdatesSkippedUnchanged += reused;
        if (!complete) {
            unifiedForcedCurrentUpdates += source + field;
            setUnifiedFailure("SolumSensusConductor.buildAndPublishUnifiedDecision",
                fallback, "inputGeneration=" + unifiedRequestedGeneration,
                "all evaluators match one immutable input generation",
                evaluators == null ? "evaluators=null" : "bundleGeneration="
                    + evaluators.inputGeneration,
                "publish SOURCE+CURRENT+RENDER for every canonical WorkUnit");
        } else {
            clearUnifiedFailure();
        }
        unifiedFallbackReason = fallback;
        unifiedDecisionBuildNanos += Math.max(0L,
            System.nanoTime() - diagnosticBuildStarted);
        return generation;
    }

    public synchronized long unifiedDecisionBuildNanos() {
        return unifiedDecisionBuildNanos;
    }
    public synchronized long unifiedSelectionNanos() { return unifiedSelectionNanos; }
    public synchronized long unifiedGenerationBuildNanos() {
        return unifiedGenerationBuildNanos;
    }
    public synchronized long unifiedAtomicPublishNanos() { return unifiedAtomicPublishNanos; }
    public synchronized long unifiedDecisionBuildCalls() { return unifiedDecisionBuildCalls; }

    /** Render/Cardinal-side acquire of one complete immutable generation. */
    public synchronized boolean releaseUnifiedDecision(long expectedPublishedGeneration) {
        SolumUnifiedTypedWorkV1.DecisionGeneration current = unifiedPublishedDecision.get();
        if (current == null || current.publishedGeneration != expectedPublishedGeneration) return false;
        unifiedPublishedDecision.set(null);
        // Release only this publisher's state; keep the monotonic generation allocator and
        // lifetime diagnostic counters. A later activation must not revive an old generation.
        unifiedRequestedGeneration = unifiedConsumedGeneration = unifiedPresentedGeneration = 0L;
        unifiedRequestedMode = unifiedPresentedMode =
            SolumUnifiedTypedWorkV1.RequestedMode.BASELINE_SOURCE;
        unifiedSourceDecisions = unifiedFieldDecisions = unifiedSkipDecisions = unifiedReuseDecisions = 0L;
        unifiedCandidateWorkUnits = unifiedAdmittedWorkUnits = unifiedCurrentWorkUnits = unifiedFallbackWorkUnits = 0L;
        unifiedFallbackReason = SolumUnifiedTypedWorkV1.ReasonCode.NONE;
        clearUnifiedFailure();
        return true;
    }

    public SolumUnifiedTypedWorkV1.DecisionGeneration consumeUnifiedDecision() {
        SolumUnifiedTypedWorkV1.DecisionGeneration value = unifiedPublishedDecision.get();
        if (value != null) unifiedConsumedGeneration = value.publishedGeneration;
        return value;
    }

    /** Presented readback never edits semantics; mismatch is reported and fails health only. */
    public synchronized boolean recordUnifiedPresented(
            long presentedGeneration, SolumUnifiedTypedWorkV1.RequestedMode actualMode) {
        SolumUnifiedTypedWorkV1.DecisionGeneration current = unifiedPublishedDecision.get();
        if (current == null || presentedGeneration != current.publishedGeneration
                || presentedGeneration != unifiedConsumedGeneration
                || actualMode != current.actualMode) {
            unifiedFallbackReason =
                SolumUnifiedTypedWorkV1.ReasonCode.PRESENTED_GENERATION_NOT_CONVERGED;
            setUnifiedFailure("SolumSensusConductor.recordUnifiedPresented",
                unifiedFallbackReason, "presentedGeneration=" + presentedGeneration,
                "presented==consumed==published and actual mode matches",
                "consumed=" + unifiedConsumedGeneration + ",published="
                    + (current == null ? 0L : current.publishedGeneration)
                    + ",actualMode=" + (actualMode == null ? "null" : actualMode.name()),
                "keep last complete generation; report unhealthy; renderer must SOURCE fallback");
            return false;
        }
        unifiedPresentedGeneration = presentedGeneration;
        unifiedPresentedMode = actualMode;
        clearUnifiedFailure();
        return true;
    }

    public String unifiedReadbackJson() {
        SolumUnifiedTypedWorkV1.DecisionGeneration current = unifiedPublishedDecision.get();
        long published = current == null ? 0L : current.publishedGeneration;
        boolean actual = current != null && current.actualMode == unifiedRequestedMode;
        boolean effective = current != null && (unifiedSkipDecisions > 0L
            || unifiedFieldDecisions > 0L || unifiedReuseDecisions > 0L);
        boolean healthy = current != null && current.healthy
            && unifiedFallbackReason == SolumUnifiedTypedWorkV1.ReasonCode.NONE
            && (unifiedPresentedGeneration == 0L
                || unifiedPresentedGeneration == published);
        return String.format(Locale.US,
            "{\"schema\":\"solum.unified_typed_readback/v1\","
                + "\"requestedGeneration\":%d,\"publishedGeneration\":%d,"
                + "\"consumedGeneration\":%d,\"presentedGeneration\":%d,"
                + "\"requestedMode\":\"%s\",\"actualMode\":\"%s\","
                + "\"presentedMode\":\"%s\",\"actual\":%s,"
                + "\"effective\":%s,\"healthy\":%s,"
                + "\"fallbackReason\":\"%s\",\"publishCount\":%d,"
                + "\"generationMismatchFallbacks\":%d,"
                + "\"candidateWorkUnits\":%d,\"admittedWorkUnits\":%d,"
                + "\"sourceWorkUnits\":%d,\"fieldWorkUnits\":%d,"
                + "\"provenSkippedWorkUnits\":%d,\"reusedWorkUnits\":%d,"
                + "\"currentWorkUnits\":%d,\"fallbackWorkUnits\":%d,"
                + "\"updateCandidates\":%d,\"updatesExecuted\":%d,"
                + "\"updatesSkippedUnchanged\":%d,\"forcedCurrentUpdates\":%d,"
                + "\"diagnostic\":{\"OWNER\":\"%s\","
                + "\"REASON_CODE\":\"%s\",\"INPUT_STATE\":\"%s\","
                + "\"EXPECTED\":\"%s\",\"ACTUAL\":\"%s\","
                + "\"ACTION_TAKEN\":\"%s\"}}",
            unifiedRequestedGeneration, published, unifiedConsumedGeneration,
            unifiedPresentedGeneration, unifiedRequestedMode.name(),
            current == null ? SolumUnifiedTypedWorkV1.RequestedMode.BASELINE_SOURCE.name()
                : current.actualMode.name(), unifiedPresentedMode.name(), actual,
            effective, healthy, unifiedFallbackReason.name(), unifiedPublishCount,
            unifiedMismatchFallbacks, unifiedCandidateWorkUnits,
            unifiedAdmittedWorkUnits, unifiedSourceDecisions, unifiedFieldDecisions,
            unifiedSkipDecisions, unifiedReuseDecisions, unifiedCurrentWorkUnits,
            unifiedFallbackWorkUnits, unifiedUpdateCandidates, unifiedUpdatesExecuted,
            unifiedUpdatesSkippedUnchanged, unifiedForcedCurrentUpdates,
            escape(unifiedFailureOwner), unifiedFallbackReason.name(),
            escape(unifiedFailureInput), escape(unifiedFailureExpected),
            escape(unifiedFailureActual), escape(unifiedFailureAction));
    }

    private SolumUnifiedTypedWorkV1.WorkUnitDecision buildUnifiedDecision(
            SolumUnifiedTypedWorkV1.WorkUnitInput unit,
            SolumUnifiedTypedWorkV1.SensusEvaluation sensus,
            SolumUnifiedTypedWorkV1.FieldEvaluation field,
            SolumUnifiedTypedWorkV1.TesseraEvaluation tessera) {
        if (unit.sourceHandle == 0) {
            return sourceCurrentDecision(unit,
                SolumUnifiedTypedWorkV1.ReasonCode.SOURCE_HANDLE_INVALID);
        }
        // Consumer v1 has no certified alternate shadow representation/reuse executor.
        // Main camera necessity must never flow into this independent consumer.
        if (unit.consumer == SolumUnifiedTypedWorkV1.Consumer.SHADOW) {
            return sourceCurrentDecision(unit, SolumUnifiedTypedWorkV1.ReasonCode.BASELINE_SOURCE);
        }
        if (sensus.state == SolumUnifiedTypedWorkV1.SensusState.PROVEN_SKIP) {
            if (unit.deformed || sensus.proofLifetime != 1L
                    || sensus.cameraGeneration <= 0L || sensus.spatialGeneration <= 0L
                    || sensus.cameraGeneration != unit.revisions.get(
                        SolumUnifiedTypedWorkV1.RevisionDomain.CAMERA_REV)
                    || sensus.spatialGeneration != unit.revisions.get(
                        SolumUnifiedTypedWorkV1.RevisionDomain.TRANSFORM_REV)) {
                return sourceCurrentDecision(unit,
                    SolumUnifiedTypedWorkV1.ReasonCode.VISIBILITY_PROOF_STALE);
            }
            return new SolumUnifiedTypedWorkV1.WorkUnitDecision(
                unit.canonicalWorkUnitId, SolumUnifiedTypedWorkV1.Admission.PROVEN_SKIP,
                SolumUnifiedTypedWorkV1.Representation.NONE,
                SolumUnifiedTypedWorkV1.Reuse.CURRENT,
                SolumUnifiedTypedWorkV1.UpdateMode.EVENT_DRIVEN, 0,
                unit.sourcePrimitives, 0,
                SolumUnifiedTypedWorkV1.ReasonCode.PROVEN_IRRELEVANT, unit.consumer, 0L);
        }
        if (sensus.state == SolumUnifiedTypedWorkV1.SensusState.UNCERTAIN) {
            return sourceCurrentDecision(unit,
                SolumUnifiedTypedWorkV1.ReasonCode.UNCERTAIN_FAIL_CLOSED_RENDER);
        }

        SolumUnifiedTypedWorkV1.FieldCandidate selected = null;
        SolumUnifiedTypedWorkV1.PhysicalCost selectedCost = unit.sourceCost;
        boolean reusableRepresentationCertified = tessera.representedHandle == unit.sourceHandle;
        for (SolumUnifiedTypedWorkV1.FieldCandidate candidate : field.copyCandidates()) {
            if (candidate == null
                    || candidate.state
                        != SolumUnifiedTypedWorkV1.FieldState.AVAILABLE_EQUIVALENT
                    || candidate.representationHandle == 0
                    || candidate.representationHandle != unit.fieldHandle
                    || !unit.revisions.matches(candidate.capturedRevisions,
                        candidate.dependencies)) continue;
            if (candidate.representationHandle == tessera.representedHandle) {
                reusableRepresentationCertified = true;
            }
            if (candidate.cost.cheaperThan(selectedCost)) {
                selected = candidate;
                selectedCost = candidate.cost;
            }
        }
        SolumUnifiedTypedWorkV1.Representation representation = selected == null
            ? SolumUnifiedTypedWorkV1.Representation.SOURCE
            : SolumUnifiedTypedWorkV1.Representation.FIELD;
        int selectedHandle = selected == null ? unit.sourceHandle : selected.representationHandle;
        int selectedPrimitives = selected == null ? unit.sourcePrimitives : selected.primitiveCost;

        boolean validReuse = tessera.executorAvailable
            && reusableRepresentationCertified
            && tessera.state == SolumUnifiedTypedWorkV1.TesseraState.VALID_REUSE
            && tessera.resultHandle != 0L
            && unit.revisions.matches(tessera.capturedRevisions, tessera.dependencies)
            && tessera.cost.cheaperThan(selectedCost)
            && tessera.cost.lifetimeFrames > tessera.cost.breakEvenFrames(selectedCost);
        if (validReuse) {
            selectedHandle = tessera.representedHandle;
            representation = selectedHandle == unit.sourceHandle
                ? SolumUnifiedTypedWorkV1.Representation.SOURCE
                : SolumUnifiedTypedWorkV1.Representation.FIELD;
            selectedPrimitives = representation == SolumUnifiedTypedWorkV1.Representation.SOURCE
                ? unit.sourcePrimitives : unit.fieldPrimitives;
        }
        SolumUnifiedTypedWorkV1.Reuse reuse = validReuse
            ? SolumUnifiedTypedWorkV1.Reuse.REUSE : SolumUnifiedTypedWorkV1.Reuse.CURRENT;
        SolumUnifiedTypedWorkV1.ReasonCode reason = selected == null && !validReuse
            ? unit.sourceCost.known() ? SolumUnifiedTypedWorkV1.ReasonCode.SOURCE_CHEAPEST
                : SolumUnifiedTypedWorkV1.ReasonCode.COST_UNKNOWN_SOURCE
            : SolumUnifiedTypedWorkV1.ReasonCode.NONE;
        if (tessera.state == SolumUnifiedTypedWorkV1.TesseraState.VALID_REUSE && !validReuse) {
            if (!tessera.executorAvailable) reason =
                SolumUnifiedTypedWorkV1.ReasonCode.REUSE_EXECUTOR_UNAVAILABLE;
            else if (!unit.revisions.matches(tessera.capturedRevisions,tessera.dependencies)) {
                reason = SolumUnifiedTypedWorkV1.ReasonCode.DEPENDENCY_REVISION_MISMATCH;
            }
        }
        return new SolumUnifiedTypedWorkV1.WorkUnitDecision(
            unit.canonicalWorkUnitId, SolumUnifiedTypedWorkV1.Admission.ADMIT,
            representation, reuse, validReuse
                ? SolumUnifiedTypedWorkV1.UpdateMode.REVISION_DRIVEN
                : SolumUnifiedTypedWorkV1.UpdateMode.RENDER_RATE,
            selectedHandle, unit.sourcePrimitives, selectedPrimitives, reason,
            unit.consumer, validReuse ? tessera.resultHandle : 0L);
    }

    private static SolumUnifiedTypedWorkV1.WorkUnitDecision sourceCurrentDecision(
            SolumUnifiedTypedWorkV1.WorkUnitInput unit,
            SolumUnifiedTypedWorkV1.ReasonCode reason) {
        return new SolumUnifiedTypedWorkV1.WorkUnitDecision(
            unit.canonicalWorkUnitId, SolumUnifiedTypedWorkV1.Admission.ADMIT,
            SolumUnifiedTypedWorkV1.Representation.SOURCE,
            SolumUnifiedTypedWorkV1.Reuse.CURRENT,
            SolumUnifiedTypedWorkV1.UpdateMode.RENDER_RATE, unit.sourceHandle,
            unit.sourcePrimitives, unit.sourcePrimitives, reason, unit.consumer, 0L);
    }

    private long nextUnifiedGeneration(long inputGeneration) {
        long current = unifiedNextPublishedGeneration.get();
        if (current == Long.MAX_VALUE) {
            throw new IllegalStateException("decision_generation_wrap_requires_lifecycle_reset");
        }
        long next = Math.max(current + 1L, inputGeneration);
        unifiedNextPublishedGeneration.set(next);
        return next;
    }

    private void setUnifiedFailure(String owner,
            SolumUnifiedTypedWorkV1.ReasonCode reason, String input,
            String expected, String actual, String action) {
        unifiedFailureOwner = owner;
        unifiedFallbackReason = reason;
        unifiedFailureInput = input;
        unifiedFailureExpected = expected;
        unifiedFailureActual = actual;
        unifiedFailureAction = action;
    }

    private void clearUnifiedFailure() {
        unifiedFallbackReason = SolumUnifiedTypedWorkV1.ReasonCode.NONE;
        unifiedFailureOwner = "none";
        unifiedFailureInput = "none";
        unifiedFailureExpected = "none";
        unifiedFailureActual = "none";
        unifiedFailureAction = "none";
    }

    public Readback snapshot() {
        long[] percentiles = conductorPercentiles();
        return new Readback(
            requested, actual, mode, disabledReason, activeRepresentationCounts,
            activeVisibilitySkip,
            activeRepresentationCounts[SemanticTier.FAR.ordinal()],
            activeMaterialTierCount, actual && mode == Mode.CARDINAL,
            selectorEvaluations, decisionReuses, conductorNanos, lastConductorNanos,
            percentiles[0], percentiles[1], percentiles[2],
            requiredTransitions, optionalTransitions, heldTransitions,
            frustumWorkRemoved, representationWorkRemoved, finalSubmittedWork,
            R22_OCCLUSION_BLOCKER, revision, authority, authoritySyncCount,
            materionForma);
    }

    private long[] conductorPercentiles() {
        if (conductorSampleCount <= 0) return new long[] {0L, 0L, 0L};
        long[] values = Arrays.copyOf(conductorSamples, conductorSampleCount);
        Arrays.sort(values);
        return new long[] {
            values[(values.length - 1) * 50 / 100],
            values[(values.length - 1) * 95 / 100],
            values[(values.length - 1) * 99 / 100]
        };
    }

    public boolean requested() { return requested; }
    public boolean actual() { return actual; }
    public Mode mode() { return mode; }

    public SolumScenexusSensusAdapter.Result authority() { return authority; }

    public static SemanticTier semanticTier(
            SolumMeadowProjectedErrorSelector.Representation representation) {
        if (representation == null) return SemanticTier.SOURCE;
        switch (representation) {
            case MID_SILHOUETTE_V2:
            case MID_HQ_V1:
                return SemanticTier.MID_HQ;
            case MID_THIN_V2:
            case MID_BALANCED_V1:
                return SemanticTier.MID;
            case CURRENT_MID_V1:
            default:
                return SemanticTier.FAR;
        }
    }

    private void clearActiveCounts() {
        for (int index = 0; index < activeRepresentationCounts.length; index++) {
            activeRepresentationCounts[index] = 0L;
        }
        activeVisibilitySkip = 0;
        activeMaterialTierCount = 0L;
        frustumWorkRemoved = 0L;
        representationWorkRemoved = 0L;
        finalSubmittedWork = 0L;
    }

    private static boolean sameValidityEnvelope(FrameInput a, FrameInput b) {
        return same(a.cameraX, b.cameraX) && same(a.cameraY, b.cameraY)
            && same(a.cameraZ, b.cameraZ) && same(a.forwardX, b.forwardX)
            && same(a.forwardY, b.forwardY) && same(a.forwardZ, b.forwardZ)
            && same(a.projectionX, b.projectionX) && same(a.projectionY, b.projectionY)
            && a.viewportWidth == b.viewportWidth && a.viewportHeight == b.viewportHeight
            && a.characterActive == b.characterActive
            && (!a.characterActive || same(a.characterX, b.characterX)
                && same(a.characterY, b.characterY) && same(a.characterZ, b.characterZ))
            && a.geometryRevision == b.geometryRevision
            && a.representationRevision == b.representationRevision
            && a.materialRevision == b.materialRevision
            && a.interactionRevision == b.interactionRevision;
    }

    private static FrameInput copy(FrameInput source) {
        FrameInput out = new FrameInput();
        out.presentedFrame = source.presentedFrame;
        out.cameraX = source.cameraX; out.cameraY = source.cameraY; out.cameraZ = source.cameraZ;
        out.forwardX = source.forwardX; out.forwardY = source.forwardY;
        out.forwardZ = source.forwardZ;
        out.projectionX = source.projectionX; out.projectionY = source.projectionY;
        out.viewportWidth = source.viewportWidth; out.viewportHeight = source.viewportHeight;
        out.characterX = source.characterX; out.characterY = source.characterY;
        out.characterZ = source.characterZ; out.characterActive = source.characterActive;
        out.geometryRevision = source.geometryRevision;
        out.representationRevision = source.representationRevision;
        out.materialRevision = source.materialRevision;
        out.interactionRevision = source.interactionRevision;
        return out;
    }

    private static boolean valid(FrameInput value) {
        return value != null && finite(value.cameraX, value.cameraY, value.cameraZ,
                value.forwardX, value.forwardY, value.forwardZ,
                value.projectionX, value.projectionY)
            && value.viewportWidth > 0 && value.viewportHeight > 0;
    }

    private static boolean finite(float... values) {
        if (values == null) return false;
        for (float value : values) if (!Float.isFinite(value)) return false;
        return true;
    }

    private static boolean same(float left, float right) {
        return Float.floatToIntBits(left) == Float.floatToIntBits(right);
    }

    private static String escape(String value) {
        if (value == null) return "unknown";
        return value.replace("\\", "\\\\").replace("\"", "\\\"");
    }
}
