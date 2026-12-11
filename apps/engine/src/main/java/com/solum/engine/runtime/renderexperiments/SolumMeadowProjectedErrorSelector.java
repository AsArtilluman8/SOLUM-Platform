package com.solum.engine.runtime.renderexperiments;

import java.util.ArrayList;
import java.util.Collections;
import java.util.Comparator;
import java.util.List;
import java.util.Locale;

/**
 * Pure-Java projected-error selector for the bounded two-family Meadow proof.
 *
 * <p>Distance is never a tier threshold.  The selector projects the source plant radius and the
 * cooker-proven maximum source-to-representation error into pixels. Interaction promotes SOURCE
 * immediately. Camera motion suppresses unsafe representation churn, but never promotes the whole
 * world or disables current-matrix frustum truth. Hysteresis plus a stable dwell window controls
 * entry into MID_CLUSTER. Invalid input always fails closed to exact R22 SOURCE.</p>
 */
public final class SolumMeadowProjectedErrorSelector {
    public enum Mode {
        MEADOW_REP_BASELINE_R22,
        MEADOW_REP_PROJECTED_ERROR_V1
    }

    public enum Tier { SOURCE, MID_CLUSTER }

    /** Ordered identity only; selection always compares submitted cost, never enum order. */
    public enum Representation {
        CURRENT_MID_V1,
        MID_BALANCED_V1,
        MID_HQ_V1,
        MID_THIN_V2,
        MID_SILHOUETTE_V2
    }

    /** Immutable cooker truth for one source-derived representation. */
    public static final class Candidate {
        public final Representation representation;
        public final int trianglesPerInstance;
        public final float maximumErrorMeters;
        public final SolumSensusRenderRepresentation.Metadata metadata;
        private final float coverageCostRatio;
        private final float overlapCostRatio;
        private final boolean preparedCostAvailable;
        private final boolean preparedRuntimeEligible;

        public Candidate(
                Representation representation, int trianglesPerInstance,
                float maximumErrorMeters) {
            if (representation == null || trianglesPerInstance <= 0
                    || !positiveFinite(maximumErrorMeters)) {
                throw new IllegalArgumentException("projected_error_candidate_invalid");
            }
            this.representation = representation;
            this.trianglesPerInstance = trianglesPerInstance;
            this.maximumErrorMeters = maximumErrorMeters;
            this.metadata = null;
            this.coverageCostRatio = 1.0f;
            this.overlapCostRatio = 1.0f;
            this.preparedCostAvailable = false;
            this.preparedRuntimeEligible = true;
        }

        public Candidate(
                Representation representation,
                SolumSensusRenderRepresentation.Metadata metadata) {
            if (representation == null || metadata == null
                    || !representation.name().equals(metadata.id)
                    || metadata.trianglesPerInstance <= 0
                    || !positiveFinite(metadata.maximumVisualErrorMeters())) {
                throw new IllegalArgumentException("projected_error_candidate_metadata_invalid");
            }
            this.representation = representation;
            this.trianglesPerInstance = metadata.trianglesPerInstance;
            this.maximumErrorMeters = metadata.maximumVisualErrorMeters();
            this.metadata = metadata;
            this.coverageCostRatio = metadata.coverageCostRatio;
            this.overlapCostRatio = metadata.overlapCostRatio;
            this.preparedCostAvailable = true;
            this.preparedRuntimeEligible = metadata.supportsProductionSemantics();
        }

        /** Fixed Scenexus prepared truth; representation identity remains executor-owned. */
        public Candidate(
                Representation representation, int trianglesPerInstance,
                float maximumObjectErrorMeters, float maximumCoverageErrorMeters,
                float coverageCostRatio, float overlapCostRatio,
                boolean runtimeEligible) {
            if (representation == null || trianglesPerInstance <= 0
                    || !nonNegativeFinite(maximumObjectErrorMeters)
                    || !nonNegativeFinite(maximumCoverageErrorMeters)
                    || !positiveFinite(coverageCostRatio)
                    || !positiveFinite(overlapCostRatio)) {
                throw new IllegalArgumentException(
                    "projected_error_prepared_candidate_invalid");
            }
            this.representation = representation;
            this.trianglesPerInstance = trianglesPerInstance;
            this.maximumErrorMeters = Math.max(
                maximumObjectErrorMeters, maximumCoverageErrorMeters);
            this.metadata = null;
            this.coverageCostRatio = coverageCostRatio;
            this.overlapCostRatio = overlapCostRatio;
            this.preparedCostAvailable = true;
            this.preparedRuntimeEligible = runtimeEligible;
        }

        float conservativeNormalizedCost(int sourceTrianglesPerInstance) {
            float primitive = (float)trianglesPerInstance / sourceTrianglesPerInstance;
            if (!preparedCostAvailable) return primitive;
            float coverage = coverageCostRatio * overlapCostRatio;
            return Math.max(primitive, coverage);
        }

        boolean runtimeEligible() {
            return preparedRuntimeEligible;
        }
    }

    /** Exact current reason for a SOURCE selection. MID_CLUSTER is not counted as a source reason. */
    public enum SourceReason {
        FOOTPRINT,
        SCREEN_ERROR,
        INTERACTION,
        MOTION,
        MOTION_SAFE_HOLD,
        IMPORTANCE,
        SILHOUETTE,
        INVALID_METADATA,
        FAIL_CLOSED,
        STABILITY_DWELL,
        BASELINE,
        MID_CLUSTER
    }

    public static final class Policy {
        public final int minimumDwellPresentedFrames;
        public final long minimumDwellNanos;
        public final long motionPromotionHoldNanos;
        public final float angularMotionPromotionRadiansPerSecond;
        public final float linearMotionPromotionMetersPerSecond;

        public Policy(
                int minimumDwellPresentedFrames,
                long minimumDwellNanos,
                long motionPromotionHoldNanos,
                float angularMotionPromotionRadiansPerSecond,
                float linearMotionPromotionMetersPerSecond) {
            if (minimumDwellPresentedFrames < 1 || minimumDwellNanos < 0L
                    || motionPromotionHoldNanos < 0L
                    || !positiveFinite(angularMotionPromotionRadiansPerSecond)
                    || !positiveFinite(linearMotionPromotionMetersPerSecond)) {
                throw new IllegalArgumentException("projected_error_policy_invalid");
            }
            this.minimumDwellPresentedFrames = minimumDwellPresentedFrames;
            this.minimumDwellNanos = minimumDwellNanos;
            this.motionPromotionHoldNanos = motionPromotionHoldNanos;
            this.angularMotionPromotionRadiansPerSecond =
                angularMotionPromotionRadiansPerSecond;
            this.linearMotionPromotionMetersPerSecond =
                linearMotionPromotionMetersPerSecond;
        }
    }

    public static final class Group {
        public final String id;
        public final String family;
        public final boolean flower;
        public final int logicalInstances;
        public final int sourceTrianglesPerInstance;
        public final int clusterTrianglesPerInstance;
        public final float centerX;
        public final float centerY;
        public final float centerZ;
        public final float halfExtentX;
        public final float halfExtentY;
        public final float halfExtentZ;
        public final float sourceRadiusMeters;
        public final float maximumErrorMeters;
        public final float maximumUniformScale;
        public final float importanceScale;
        public final float enterErrorPixels;
        public final float exitErrorPixels;
        public final float enterFootprintPixels;
        public final float exitFootprintPixels;
        public final float interactionPromotionMeters;
        public final float localCenterX;
        public final float localCenterY;
        public final float localCenterZ;
        public final float localHalfExtentX;
        public final float localHalfExtentY;
        public final float localHalfExtentZ;
        public final Candidate[] candidates;

        public Group(
                String id, String family, boolean flower,
                int logicalInstances,
                int sourceTrianglesPerInstance, int clusterTrianglesPerInstance,
                float centerX, float centerY, float centerZ,
                float halfExtentX, float halfExtentY, float halfExtentZ,
                float sourceRadiusMeters, float maximumErrorMeters,
                float maximumUniformScale, float importanceScale,
                float enterErrorPixels, float exitErrorPixels,
                float enterFootprintPixels, float exitFootprintPixels,
                float interactionPromotionMeters) {
            this(
                id, family, flower, logicalInstances,
                sourceTrianglesPerInstance, clusterTrianglesPerInstance,
                centerX, centerY, centerZ, halfExtentX, halfExtentY, halfExtentZ,
                sourceRadiusMeters, maximumErrorMeters, maximumUniformScale,
                importanceScale, enterErrorPixels, exitErrorPixels,
                enterFootprintPixels, exitFootprintPixels,
                interactionPromotionMeters,
                0.0f, 0.0f, 0.0f,
                sourceRadiusMeters, sourceRadiusMeters, sourceRadiusMeters);
        }

        public Group(
                String id, String family, boolean flower,
                int logicalInstances,
                int sourceTrianglesPerInstance, int clusterTrianglesPerInstance,
                float centerX, float centerY, float centerZ,
                float halfExtentX, float halfExtentY, float halfExtentZ,
                float sourceRadiusMeters, float maximumErrorMeters,
                float maximumUniformScale, float importanceScale,
                float enterErrorPixels, float exitErrorPixels,
                float enterFootprintPixels, float exitFootprintPixels,
                float interactionPromotionMeters,
                float localCenterX, float localCenterY, float localCenterZ,
                float localHalfExtentX, float localHalfExtentY, float localHalfExtentZ) {
            this(
                id, family, flower, logicalInstances, sourceTrianglesPerInstance,
                new Candidate[] { new Candidate(
                    Representation.CURRENT_MID_V1,
                    clusterTrianglesPerInstance, maximumErrorMeters) },
                centerX, centerY, centerZ, halfExtentX, halfExtentY, halfExtentZ,
                sourceRadiusMeters, maximumUniformScale, importanceScale,
                enterErrorPixels, exitErrorPixels,
                enterFootprintPixels, exitFootprintPixels,
                interactionPromotionMeters,
                localCenterX, localCenterY, localCenterZ,
                localHalfExtentX, localHalfExtentY, localHalfExtentZ);
        }

        public Group(
                String id, String family, boolean flower,
                int logicalInstances, int sourceTrianglesPerInstance,
                Candidate[] candidates,
                float centerX, float centerY, float centerZ,
                float halfExtentX, float halfExtentY, float halfExtentZ,
                float sourceRadiusMeters,
                float maximumUniformScale, float importanceScale,
                float enterErrorPixels, float exitErrorPixels,
                float enterFootprintPixels, float exitFootprintPixels,
                float interactionPromotionMeters,
                float localCenterX, float localCenterY, float localCenterZ,
                float localHalfExtentX, float localHalfExtentY, float localHalfExtentZ) {
            if (id == null || id.isEmpty() || family == null || family.isEmpty()
                    || logicalInstances <= 0 || sourceTrianglesPerInstance <= 0
                    || candidates == null || candidates.length == 0
                    || !finite(centerX, centerY, centerZ, halfExtentX, halfExtentY, halfExtentZ,
                        sourceRadiusMeters, maximumUniformScale,
                        importanceScale, enterErrorPixels, exitErrorPixels,
                        enterFootprintPixels, exitFootprintPixels,
                        interactionPromotionMeters,
                        localCenterX, localCenterY, localCenterZ,
                        localHalfExtentX, localHalfExtentY, localHalfExtentZ)
                    || halfExtentX < 0.0f || halfExtentY < 0.0f || halfExtentZ < 0.0f
                    || sourceRadiusMeters <= 0.0f
                    || maximumUniformScale <= 0.0f || importanceScale < 1.0f
                    || enterErrorPixels <= 0.0f || exitErrorPixels <= enterErrorPixels
                    || enterFootprintPixels <= 0.0f
                    || exitFootprintPixels <= enterFootprintPixels
                    || interactionPromotionMeters < 0.0f) {
                throw new IllegalArgumentException("projected_error_group_invalid_" + id);
            }
            boolean[] representationSeen = new boolean[Representation.values().length];
            Candidate current = null;
            for (Candidate candidate : candidates) {
                if (candidate == null
                        || candidate.trianglesPerInstance >= sourceTrianglesPerInstance
                        || representationSeen[candidate.representation.ordinal()]) {
                    throw new IllegalArgumentException(
                        "projected_error_candidate_set_invalid_" + id);
                }
                representationSeen[candidate.representation.ordinal()] = true;
                if (candidate.representation == Representation.CURRENT_MID_V1) {
                    current = candidate;
                }
            }
            if (current == null) {
                throw new IllegalArgumentException(
                    "projected_error_current_mid_missing_" + id);
            }
            this.id = id;
            this.family = family;
            this.flower = flower;
            this.logicalInstances = logicalInstances;
            this.sourceTrianglesPerInstance = sourceTrianglesPerInstance;
            this.clusterTrianglesPerInstance = current.trianglesPerInstance;
            this.centerX = centerX;
            this.centerY = centerY;
            this.centerZ = centerZ;
            this.halfExtentX = halfExtentX;
            this.halfExtentY = halfExtentY;
            this.halfExtentZ = halfExtentZ;
            this.sourceRadiusMeters = sourceRadiusMeters;
            this.maximumErrorMeters = current.maximumErrorMeters;
            this.maximumUniformScale = maximumUniformScale;
            this.importanceScale = importanceScale;
            this.enterErrorPixels = enterErrorPixels;
            this.exitErrorPixels = exitErrorPixels;
            this.enterFootprintPixels = enterFootprintPixels;
            this.exitFootprintPixels = exitFootprintPixels;
            this.interactionPromotionMeters = interactionPromotionMeters;
            this.localCenterX = localCenterX;
            this.localCenterY = localCenterY;
            this.localCenterZ = localCenterZ;
            this.localHalfExtentX = localHalfExtentX;
            this.localHalfExtentY = localHalfExtentY;
            this.localHalfExtentZ = localHalfExtentZ;
            this.candidates = candidates.clone();
        }
    }

    public static final class Input {
        public long presentedFrame;
        public long monotonicNanos;
        public float cameraX;
        public float cameraY;
        public float cameraZ;
        public float forwardX;
        public float forwardY;
        public float forwardZ;
        /** Perspective projection matrix element P[5], equal to cot(verticalFov / 2). */
        public float projectionYScale;
        public float projectionXScale;
        public int viewportWidthPixels;
        public int viewportHeightPixels;
        /** Actual shaded resolution. Selection deliberately remains in final display pixels. */
        public int internalRenderWidthPixels;
        public int internalRenderHeightPixels;
        public float actualRenderScaleX;
        public float actualRenderScaleY;
        /** Optional Filament column-major matrices used only for exported representative traces. */
        public float[] viewMatrix;
        public double[] projectionMatrix;
        public boolean characterActive;
        public float characterX;
        public float characterY;
        public float characterZ;
    }

    /** Read-only deterministic target used by the component-level interaction proof. */
    public static final class InteractionTarget {
        public final int groupIndex;
        public final String groupId;
        public final String family;
        public final float centerX;
        public final float centerY;
        public final float centerZ;
        public final float interactionRadiusMeters;
        public final Tier tier;
        public final Representation representation;

        InteractionTarget(int groupIndex, Group group, State state) {
            this.groupIndex = groupIndex;
            this.groupId = group.id;
            this.family = group.family;
            this.centerX = group.centerX;
            this.centerY = group.centerY;
            this.centerZ = group.centerZ;
            this.interactionRadiusMeters = group.interactionPromotionMeters;
            this.tier = state.tier;
            this.representation = state.selectedRepresentation;
        }
    }

    public static final class Snapshot {
        public final Mode requestedMode;
        public final Mode actualMode;
        public final String fallbackReason;
        public final int logicalPopulation;
        public final int proofFamilySourceInstances;
        public final int sourceGroupsSelected;
        public final int clusterGroupsSelected;
        public final int sourceInstancesRepresented;
        public final long sourceTrianglesWouldSubmitBaseline;
        public final long sourceTrianglesActuallySubmitted;
        public final long clusterTrianglesSubmitted;
        public final long sourceTrianglesNotSubmitted;
        public final long submittedTriangleWorkRemoved;
        public final float percentageSubmittedTriangleWorkRemoved;
        public final long[] footprintGroupHistogram;
        public final long[] footprintInstanceHistogram;
        public final long[] representationErrorGroupHistogram;
        public final long[] sourceReasonHistogram;
        public final long sourceToClusterTransitions;
        public final long clusterToSourceTransitions;
        public final long interactionPromotions;
        public final long motionPromotions;
        public final long failClosedFallbacks;
        public final long representationToRepresentationTransitions;
        public final int frustumRejectedGroups;
        public final int frustumRejectedInstances;
        public final int occlusionRejectedGroups;
        public final int uncertainRenderedGroups;
        public final long sceneMembershipTrianglesSkipped;
        /** SOURCE baseline work removed by the first FRUSTUM owner. */
        public final long frustumBaselineTrianglesSkipped;
        /** Additional representation work removed only from surviving visible groups. */
        public final long representationTrianglesRemovedAfterFrustum;
        /** Final visible submitted proxy after frustum and representation, without overlap. */
        public final long finalSceneTrianglesSubmitted;
        public final long visibilitySkipToRenderTransitions;
        public final long visibilityRenderToSkipTransitions;
        public final long[] representationGroupsSelected;
        public final long[] representationInstancesRepresented;
        public final long[] representationTrianglesSubmitted;
        public final boolean motionPromotionActive;
        public final long revision;

        Snapshot(
                Mode requestedMode, Mode actualMode, String fallbackReason,
                int logicalPopulation, int proofFamilySourceInstances,
                int sourceGroupsSelected, int clusterGroupsSelected,
                int sourceInstancesRepresented,
                long sourceTrianglesWouldSubmitBaseline,
                long sourceTrianglesActuallySubmitted,
                long clusterTrianglesSubmitted,
                long sourceTrianglesNotSubmitted,
                long submittedTriangleWorkRemoved,
                float percentageSubmittedTriangleWorkRemoved,
                long[] footprintGroupHistogram, long[] footprintInstanceHistogram,
                long[] representationErrorGroupHistogram,
                long[] sourceReasonHistogram,
                long sourceToClusterTransitions, long clusterToSourceTransitions,
                long interactionPromotions, long motionPromotions,
                long failClosedFallbacks,
                long representationToRepresentationTransitions,
                int frustumRejectedGroups, int frustumRejectedInstances,
                int occlusionRejectedGroups, int uncertainRenderedGroups,
                long sceneMembershipTrianglesSkipped,
                long frustumBaselineTrianglesSkipped,
                long representationTrianglesRemovedAfterFrustum,
                long finalSceneTrianglesSubmitted,
                long visibilitySkipToRenderTransitions,
                long visibilityRenderToSkipTransitions,
                long[] representationGroupsSelected,
                long[] representationInstancesRepresented,
                long[] representationTrianglesSubmitted,
                boolean motionPromotionActive, long revision) {
            this.requestedMode = requestedMode;
            this.actualMode = actualMode;
            this.fallbackReason = fallbackReason;
            this.logicalPopulation = logicalPopulation;
            this.proofFamilySourceInstances = proofFamilySourceInstances;
            this.sourceGroupsSelected = sourceGroupsSelected;
            this.clusterGroupsSelected = clusterGroupsSelected;
            this.sourceInstancesRepresented = sourceInstancesRepresented;
            this.sourceTrianglesWouldSubmitBaseline = sourceTrianglesWouldSubmitBaseline;
            this.sourceTrianglesActuallySubmitted = sourceTrianglesActuallySubmitted;
            this.clusterTrianglesSubmitted = clusterTrianglesSubmitted;
            this.sourceTrianglesNotSubmitted = sourceTrianglesNotSubmitted;
            this.submittedTriangleWorkRemoved = submittedTriangleWorkRemoved;
            this.percentageSubmittedTriangleWorkRemoved = percentageSubmittedTriangleWorkRemoved;
            this.footprintGroupHistogram = footprintGroupHistogram.clone();
            this.footprintInstanceHistogram = footprintInstanceHistogram.clone();
            this.representationErrorGroupHistogram =
                representationErrorGroupHistogram.clone();
            this.sourceReasonHistogram = sourceReasonHistogram.clone();
            this.sourceToClusterTransitions = sourceToClusterTransitions;
            this.clusterToSourceTransitions = clusterToSourceTransitions;
            this.interactionPromotions = interactionPromotions;
            this.motionPromotions = motionPromotions;
            this.failClosedFallbacks = failClosedFallbacks;
            this.representationToRepresentationTransitions =
                representationToRepresentationTransitions;
            this.frustumRejectedGroups = frustumRejectedGroups;
            this.frustumRejectedInstances = frustumRejectedInstances;
            this.occlusionRejectedGroups = occlusionRejectedGroups;
            this.uncertainRenderedGroups = uncertainRenderedGroups;
            this.sceneMembershipTrianglesSkipped = sceneMembershipTrianglesSkipped;
            this.frustumBaselineTrianglesSkipped = frustumBaselineTrianglesSkipped;
            this.representationTrianglesRemovedAfterFrustum =
                representationTrianglesRemovedAfterFrustum;
            this.finalSceneTrianglesSubmitted = finalSceneTrianglesSubmitted;
            this.visibilitySkipToRenderTransitions = visibilitySkipToRenderTransitions;
            this.visibilityRenderToSkipTransitions = visibilityRenderToSkipTransitions;
            this.representationGroupsSelected = representationGroupsSelected.clone();
            this.representationInstancesRepresented =
                representationInstancesRepresented.clone();
            this.representationTrianglesSubmitted =
                representationTrianglesSubmitted.clone();
            this.motionPromotionActive = motionPromotionActive;
            this.revision = revision;
        }
    }

    private static final class State {
        Tier tier = Tier.SOURCE;
        long clusterCandidateSinceFrame = -1L;
        long clusterCandidateSinceNanos = -1L;
        float footprintPixels = Float.POSITIVE_INFINITY;
        float baseErrorPixels = Float.POSITIVE_INFINITY;
        float errorPixels = Float.POSITIVE_INFINITY;
        float centerDepth = Float.NaN;
        float nearestDepth = Float.NaN;
        float distanceToBounds = Float.NaN;
        float projectedMinX = Float.NaN;
        float projectedMinY = Float.NaN;
        float projectedMaxX = Float.NaN;
        float projectedMaxY = Float.NaN;
        float clipSpaceW = Float.NaN;
        int projectedCornerCount;
        boolean frustumRejected;
        boolean previousFrustumRejected;
        Tier previousTier = Tier.SOURCE;
        SourceReason reason = SourceReason.BASELINE;
        Representation selectedRepresentation;
        Representation pendingRepresentation;
        final float[] candidateBaseErrorPixels;
        final float[] candidateErrorPixels;

        State(int candidateCount) {
            candidateBaseErrorPixels = new float[candidateCount];
            candidateErrorPixels = new float[candidateCount];
            for (int index = 0; index < candidateCount; index++) {
                candidateBaseErrorPixels[index] = Float.POSITIVE_INFINITY;
                candidateErrorPixels[index] = Float.POSITIVE_INFINITY;
            }
        }
    }

    private static final int LOGICAL_MEADOW_POPULATION = 26_719;
    private final Policy policy;
    private final List<Group> groups = new ArrayList<>();
    private final List<State> states = new ArrayList<>();
    private final List<Integer> cosmoforgeEntityIds = new ArrayList<>();
    private final SolumCosmoforgeVisibilityV1 cosmoforgeVisibility =
        new SolumCosmoforgeVisibilityV1();
    private boolean cosmoforgeVisibilityRequested = true;
    private long cosmoforgeWorldRevision = 1L;
    private Mode requestedMode = Mode.MEADOW_REP_BASELINE_R22;
    private Mode actualMode = Mode.MEADOW_REP_BASELINE_R22;
    private String fallbackReason = "none";
    private long revision;
    private long sourceToClusterTransitions;
    private long clusterToSourceTransitions;
    private long interactionPromotions;
    private long motionPromotions;
    private long failClosedFallbacks;
    private long representationToRepresentationTransitions;
    private long visibilitySkipToRenderTransitions;
    private long visibilityRenderToSkipTransitions;
    private long snapshotBuildCalls;
    private long snapshotBuildNanos;
    private long lastSnapshotBuildNanos;
    private long motionPromotionUntilNanos;
    private long lastInputNanos = -1L;
    private float lastCameraX = Float.NaN;
    private float lastCameraY = Float.NaN;
    private float lastCameraZ = Float.NaN;
    private float lastForwardX = Float.NaN;
    private float lastForwardY = Float.NaN;
    private float lastForwardZ = Float.NaN;
    private int lastViewportWidth;
    private int lastViewportHeight;
    private int lastInternalRenderWidth;
    private int lastInternalRenderHeight;
    private float lastActualRenderScaleX = Float.NaN;
    private float lastActualRenderScaleY = Float.NaN;
    private float lastProjectionXScale = Float.NaN;
    private float lastProjectionYScale = Float.NaN;
    private float[] lastViewMatrix;
    private double[] lastProjectionMatrix;
    private Snapshot snapshot;
    private String interactionReceiptJson = "{\"status\":\"NOT_EVALUATED\"}";

    public SolumMeadowProjectedErrorSelector(Policy policy) {
        if (policy == null) throw new IllegalArgumentException("projected_error_policy_missing");
        this.policy = policy;
        snapshot = buildSnapshot(false);
    }

    public int addGroup(Group group) {
        return addGroup(group, groups.size() + 1);
    }

    public int addGroup(Group group, int sourceEntity) {
        if (group == null) throw new IllegalArgumentException("projected_error_group_missing");
        if (sourceEntity <= 0) throw new IllegalArgumentException(
            "cosmoforge_source_entity_invalid");
        groups.add(group);
        states.add(new State(group.candidates.length));
        cosmoforgeEntityIds.add(sourceEntity);
        cosmoforgeWorldRevision = saturatedAdd(cosmoforgeWorldRevision, 1L);
        rebuildCosmoforgeAuthority();
        snapshot = buildSnapshot(false);
        return groups.size() - 1;
    }

    /** Binds the stable source entity without changing cluster identity or visibility policy. */
    public void bindCosmoforgeEntity(int groupIndex, int sourceEntity) {
        if (groupIndex < 0 || groupIndex >= groups.size() || sourceEntity <= 0) {
            throw new IllegalArgumentException("cosmoforge_entity_binding_invalid");
        }
        cosmoforgeEntityIds.set(groupIndex, sourceEntity);
        cosmoforgeWorldRevision = saturatedAdd(cosmoforgeWorldRevision, 1L);
        rebuildCosmoforgeAuthority();
    }

    /**
     * Installs the one-time Scenexus prepared input before normal selection begins.
     * Policy, state transitions and executor identities remain owned by this selector.
     */
    public void replacePreparedGroups(List<Group> authoritative) {
        if (authoritative == null || authoritative.size() != groups.size()
                || requestedMode != Mode.MEADOW_REP_BASELINE_R22) {
            throw new IllegalArgumentException("scenexus_group_authority_invalid");
        }
        for (int index = 0; index < groups.size(); index++) {
            Group previous = groups.get(index);
            Group replacement = authoritative.get(index);
            if (replacement == null || !previous.id.equals(replacement.id)
                    || previous.candidates.length != replacement.candidates.length) {
                throw new IllegalArgumentException(
                    "scenexus_group_identity_mismatch_" + index);
            }
            groups.set(index, replacement);
            states.set(index, new State(replacement.candidates.length));
        }
        cosmoforgeWorldRevision = saturatedAdd(cosmoforgeWorldRevision, 1L);
        rebuildCosmoforgeAuthority();
        fallbackReason = "none";
        revision++;
        snapshot = buildSnapshot(false);
    }

    public List<Group> groups() { return Collections.unmodifiableList(groups); }

    public void requestCosmoforgeVisibility(boolean enabled) {
        cosmoforgeVisibilityRequested = enabled;
        revision++;
    }

    public boolean cosmoforgeVisibilityRequested() {
        return cosmoforgeVisibilityRequested;
    }

    public String cosmoforgeVisibilityJson() {
        return cosmoforgeVisibility.readback().toJson();
    }

    public Tier tier(int index) { return states.get(index).tier; }

    public Representation selectedRepresentation(int index) {
        return states.get(index).selectedRepresentation;
    }

    public SourceReason sourceReason(int index) { return states.get(index).reason; }

    /** Returns the first stable manifest-order target currently using the requested tier. */
    public InteractionTarget firstInteractionTarget(Tier requiredTier) {
        if (requiredTier == null) return null;
        for (int index = 0; index < groups.size(); index++) {
            State state = states.get(index);
            if (state.tier == requiredTier) {
                return new InteractionTarget(index, groups.get(index), state);
            }
        }
        return null;
    }

    /** Conservative app-side scene membership. Uncertain depth/coverage always renders. */
    public boolean renderVisible(int index) { return !states.get(index).frustumRejected; }

    public float footprintPixels(int index) { return states.get(index).footprintPixels; }

    public float errorPixels(int index) { return states.get(index).errorPixels; }

    public Mode requestedMode() { return requestedMode; }

    public Mode actualMode() { return actualMode; }

    public void requestMode(Mode mode) {
        if (mode == null) {
            failClosed("requested_mode_missing");
            return;
        }
        requestedMode = mode;
        fallbackReason = "none";
        if (mode == Mode.MEADOW_REP_BASELINE_R22) {
            forceAllSource("baseline_requested", false, SourceReason.BASELINE);
            actualMode = Mode.MEADOW_REP_BASELINE_R22;
        }
        revision++;
        snapshot = buildSnapshot(false);
    }

    public Snapshot update(Input input) {
        if (!valid(input)) {
            cosmoforgeVisibility.requestMode(
                SolumCosmoforgeVisibilityV1.Mode.SOURCE_CURRENT);
            if (requestedMode == Mode.MEADOW_REP_BASELINE_R22) {
                actualMode = Mode.MEADOW_REP_BASELINE_R22;
                fallbackReason = "baseline_live_camera_projection_waiting";
                for (State state : states) state.reason = SourceReason.BASELINE;
                snapshot = buildSnapshot(false);
                return snapshot;
            }
            failClosed("invalid_projection_or_camera_input");
            return snapshot;
        }
        float forwardLength = (float)Math.sqrt(
            input.forwardX * input.forwardX + input.forwardY * input.forwardY
                + input.forwardZ * input.forwardZ);
        float fx = input.forwardX / forwardLength;
        float fy = input.forwardY / forwardLength;
        float fz = input.forwardZ / forwardLength;
        if (requestedMode == Mode.MEADOW_REP_BASELINE_R22) {
            cacheInputTelemetry(input, fx, fy, fz);
            evaluateCosmoforge(input, false);
            actualMode = Mode.MEADOW_REP_BASELINE_R22;
            fallbackReason = "none";
            for (State state : states) {
                state.reason = SourceReason.BASELINE;
                state.previousFrustumRejected = state.frustumRejected;
                state.frustumRejected = false;
            }
            snapshot = buildSnapshot(false);
            return snapshot;
        }
        boolean fastMotion = detectFastMotion(input, fx, fy, fz);
        if (fastMotion) {
            motionPromotionUntilNanos = Math.max(
                motionPromotionUntilNanos,
                saturatedAdd(input.monotonicNanos, policy.motionPromotionHoldNanos));
        }
        boolean motionPromotion = input.monotonicNanos <= motionPromotionUntilNanos;
        float focalPixels = 0.5f * input.viewportHeightPixels * input.projectionYScale;
        lastViewportWidth = input.viewportWidthPixels;
        lastViewportHeight = input.viewportHeightPixels;
        lastInternalRenderWidth = input.internalRenderWidthPixels;
        lastInternalRenderHeight = input.internalRenderHeightPixels;
        lastActualRenderScaleX = input.actualRenderScaleX;
        lastActualRenderScaleY = input.actualRenderScaleY;
        lastProjectionXScale = input.projectionXScale;
        lastProjectionYScale = input.projectionYScale;
        lastViewMatrix = copy16(input.viewMatrix);
        lastProjectionMatrix = copy16(input.projectionMatrix);
        evaluateCosmoforge(input, cosmoforgeVisibilityRequested);
        boolean changed = false;
        for (int index = 0; index < groups.size(); index++) {
            Group group = groups.get(index);
            State state = states.get(index);
            state.previousTier = state.tier;
            float dx = group.centerX - input.cameraX;
            float dy = group.centerY - input.cameraY;
            float dz = group.centerZ - input.cameraZ;
            float centerDepth = dx * fx + dy * fy + dz * fz;
            float extentDepth = Math.abs(fx) * group.halfExtentX
                + Math.abs(fy) * group.halfExtentY
                + Math.abs(fz) * group.halfExtentZ;
            float nearestDepth = centerDepth - extentDepth;
            state.centerDepth = centerDepth;
            state.nearestDepth = nearestDepth;
            state.distanceToBounds = (float)Math.sqrt(distanceToBoxSquared(
                group, input.cameraX, input.cameraY, input.cameraZ));
            projectBoundsForDiagnostics(group, input, state);
            state.previousFrustumRejected = state.frustumRejected;
            // Cosmoforge is the single current-view visibility owner. Only a conservative plane
            // proof may skip; unsupported depth/HZB and every uncertain case remain rendered.
            state.frustumRejected = !cosmoforgeVisibility.render(index);
            if (state.previousFrustumRejected != state.frustumRejected) {
                if (state.frustumRejected) visibilityRenderToSkipTransitions++;
                else visibilitySkipToRenderTransitions++;
                changed = true;
            }
            if (!(nearestDepth > 0.05f) || !Float.isFinite(nearestDepth)) {
                state.footprintPixels = Float.POSITIVE_INFINITY;
                state.baseErrorPixels = Float.POSITIVE_INFINITY;
                state.errorPixels = Float.POSITIVE_INFINITY;
                for (int candidateIndex = 0;
                        candidateIndex < group.candidates.length; candidateIndex++) {
                    state.candidateBaseErrorPixels[candidateIndex] =
                        Float.POSITIVE_INFINITY;
                    state.candidateErrorPixels[candidateIndex] =
                        Float.POSITIVE_INFINITY;
                }
            } else {
                state.footprintPixels = 2.0f * focalPixels
                    * group.sourceRadiusMeters * group.maximumUniformScale / nearestDepth;
                state.baseErrorPixels = Float.POSITIVE_INFINITY;
                state.errorPixels = Float.POSITIVE_INFINITY;
                for (int candidateIndex = 0;
                        candidateIndex < group.candidates.length; candidateIndex++) {
                    Candidate candidate = group.candidates[candidateIndex];
                    float baseError = focalPixels * candidate.maximumErrorMeters
                        * group.maximumUniformScale / nearestDepth;
                    float error = baseError * group.importanceScale;
                    state.candidateBaseErrorPixels[candidateIndex] = baseError;
                    state.candidateErrorPixels[candidateIndex] = error;
                    if (error < state.errorPixels) {
                        state.baseErrorPixels = baseError;
                        state.errorPixels = error;
                    }
                }
            }
            boolean interaction = input.characterActive
                && distanceToBoxSquared(group, input.characterX, input.characterY,
                    input.characterZ)
                    <= group.interactionPromotionMeters * group.interactionPromotionMeters;
            boolean wasCluster = state.tier == Tier.MID_CLUSTER;
            int selectedIndex = candidateIndex(
                group, state.selectedRepresentation);
            float selectedError = selectedIndex < 0 ? Float.POSITIVE_INFINITY
                : state.candidateErrorPixels[selectedIndex];
            int desiredIndex = cheapestValidCandidate(
                group, state, group.enterErrorPixels);
            // V1 used whole-source-object footprint as a second mandatory threshold. That is not
            // representation error: a large object may have a sub-pixel SOURCE→MID difference.
            // Footprint stays authoritative telemetry, while the cooker-bound conservative error
            // (including importance) is the selection metric. No threshold was widened.
            boolean metadataValid = Float.isFinite(state.errorPixels)
                && Float.isFinite(state.footprintPixels);
            // Motion is a transition policy, not a global quality tier. Projected error already
            // protects near/silhouette-critical chunks, while interaction remains immediate.
            boolean forceSource = interaction || !metadataValid;
            if (forceSource) {
                if (interaction) {
                    state.reason = SourceReason.INTERACTION;
                } else if (!metadataValid) {
                    state.reason = SourceReason.INVALID_METADATA;
                } else {
                    state.reason = SourceReason.INVALID_METADATA;
                }
                clearPending(state);
                if (wasCluster) {
                    state.tier = Tier.SOURCE;
                    state.selectedRepresentation = null;
                    clusterToSourceTransitions++;
                    if (interaction) interactionPromotions++;
                    changed = true;
                }
                continue;
            }

            if (wasCluster && selectedIndex >= 0
                    && selectedError <= group.exitErrorPixels) {
                // Hysteresis retains the current candidate. A cheaper newly-valid candidate
                // still needs the same dwell window to avoid representation thrash.
                if (desiredIndex < 0
                        || group.candidates[desiredIndex].conservativeNormalizedCost(
                                group.sourceTrianglesPerInstance)
                            >= group.candidates[selectedIndex].conservativeNormalizedCost(
                                group.sourceTrianglesPerInstance)) {
                    state.baseErrorPixels =
                        state.candidateBaseErrorPixels[selectedIndex];
                    state.errorPixels = selectedError;
                    state.reason = motionPromotion
                        ? SourceReason.MOTION_SAFE_HOLD : SourceReason.MID_CLUSTER;
                    clearPending(state);
                    continue;
                }
            } else if (wasCluster) {
                // Current representation exceeded its exit error. Promote quality immediately
                // to a valid candidate; if none exists, fail visibly safe to SOURCE.
                if (desiredIndex >= 0) {
                    Representation next =
                        group.candidates[desiredIndex].representation;
                    if (next != state.selectedRepresentation) {
                        state.selectedRepresentation = next;
                        representationToRepresentationTransitions++;
                        changed = true;
                    }
                    state.baseErrorPixels =
                        state.candidateBaseErrorPixels[desiredIndex];
                    state.errorPixels = state.candidateErrorPixels[desiredIndex];
                    state.reason = SourceReason.MID_CLUSTER;
                    clearPending(state);
                    continue;
                }
                state.tier = Tier.SOURCE;
                state.selectedRepresentation = null;
                state.reason = sourceErrorReason(group, state);
                clearPending(state);
                clusterToSourceTransitions++;
                changed = true;
                continue;
            }

            if (desiredIndex < 0) {
                state.reason = sourceErrorReason(group, state);
                clearPending(state);
                continue;
            }
            Representation desired = group.candidates[desiredIndex].representation;
            state.baseErrorPixels = state.candidateBaseErrorPixels[desiredIndex];
            state.errorPixels = state.candidateErrorPixels[desiredIndex];
            if (state.clusterCandidateSinceFrame < 0L
                    || state.pendingRepresentation != desired) {
                state.clusterCandidateSinceFrame = input.presentedFrame;
                state.clusterCandidateSinceNanos = input.monotonicNanos;
                state.pendingRepresentation = desired;
                state.reason = SourceReason.STABILITY_DWELL;
                continue;
            }
            boolean frameDwell = input.presentedFrame - state.clusterCandidateSinceFrame
                >= policy.minimumDwellPresentedFrames;
            boolean timeDwell = input.monotonicNanos - state.clusterCandidateSinceNanos
                >= policy.minimumDwellNanos;
            if (frameDwell && timeDwell) {
                if (wasCluster) {
                    if (state.selectedRepresentation != desired) {
                        state.selectedRepresentation = desired;
                        representationToRepresentationTransitions++;
                    }
                } else {
                    state.tier = Tier.MID_CLUSTER;
                    state.selectedRepresentation = desired;
                    sourceToClusterTransitions++;
                }
                state.reason = SourceReason.MID_CLUSTER;
                clearPending(state);
                changed = true;
            } else {
                state.reason = SourceReason.STABILITY_DWELL;
            }
        }
        lastInputNanos = input.monotonicNanos;
        lastCameraX = input.cameraX;
        lastCameraY = input.cameraY;
        lastCameraZ = input.cameraZ;
        lastForwardX = fx;
        lastForwardY = fy;
        lastForwardZ = fz;
        actualMode = Mode.MEADOW_REP_PROJECTED_ERROR_V1;
        fallbackReason = "none";
        if (changed) revision++;
        snapshot = buildSnapshot(motionPromotion);
        return snapshot;
    }

    /**
     * Re-evaluates only current-view visibility while representation tiers remain frozen.
     * Used by the Patch 5 A0/B/A1 bracket so visibility is the sole intentional delta.
     */
    public Snapshot updateCosmoforgeVisibilityOnly(Input input) {
        if (!valid(input)) {
            cosmoforgeVisibility.requestMode(
                SolumCosmoforgeVisibilityV1.Mode.SOURCE_CURRENT);
            boolean changed = false;
            for (State state : states) {
                state.previousFrustumRejected = state.frustumRejected;
                state.frustumRejected = false;
                changed |= state.previousFrustumRejected;
            }
            if (changed) revision++;
            snapshot = buildSnapshot(false);
            return snapshot;
        }
        float forwardLength = (float)Math.sqrt(
            input.forwardX * input.forwardX + input.forwardY * input.forwardY
                + input.forwardZ * input.forwardZ);
        cacheInputTelemetry(input, input.forwardX / forwardLength,
            input.forwardY / forwardLength, input.forwardZ / forwardLength);
        evaluateCosmoforge(input, cosmoforgeVisibilityRequested
            && actualMode == Mode.MEADOW_REP_PROJECTED_ERROR_V1);
        boolean changed = false;
        for (int index = 0; index < states.size(); index++) {
            State state = states.get(index);
            state.previousFrustumRejected = state.frustumRejected;
            state.frustumRejected = !cosmoforgeVisibility.render(index);
            if (state.previousFrustumRejected != state.frustumRejected) {
                if (state.frustumRejected) visibilityRenderToSkipTransitions++;
                else visibilitySkipToRenderTransitions++;
                changed = true;
            }
        }
        if (changed) revision++;
        snapshot = buildSnapshot(false);
        return snapshot;
    }

    private void cacheInputTelemetry(Input input, float fx, float fy, float fz) {
        lastInputNanos = input.monotonicNanos;
        lastCameraX = input.cameraX;
        lastCameraY = input.cameraY;
        lastCameraZ = input.cameraZ;
        lastForwardX = fx;
        lastForwardY = fy;
        lastForwardZ = fz;
        lastViewportWidth = input.viewportWidthPixels;
        lastViewportHeight = input.viewportHeightPixels;
        lastInternalRenderWidth = input.internalRenderWidthPixels;
        lastInternalRenderHeight = input.internalRenderHeightPixels;
        lastActualRenderScaleX = input.actualRenderScaleX;
        lastActualRenderScaleY = input.actualRenderScaleY;
        lastProjectionXScale = input.projectionXScale;
        lastProjectionYScale = input.projectionYScale;
        lastViewMatrix = copy16(input.viewMatrix);
        lastProjectionMatrix = copy16(input.projectionMatrix);
    }

    public Snapshot failClosed(String reason) {
        actualMode = Mode.MEADOW_REP_BASELINE_R22;
        fallbackReason = reason == null || reason.isEmpty() ? "unknown" : reason;
        failClosedFallbacks++;
        forceAllSource(fallbackReason, true, SourceReason.FAIL_CLOSED);
        revision++;
        snapshot = buildSnapshot(false);
        return snapshot;
    }

    /**
     * True while a normal SOURCE-to-representation decision is waiting for its unchanged
     * frame/time dwell contract. The Conductor must not cache past this deadline: a static camera
     * is precisely the case in which the dwell can mature without another validity-envelope
     * change.
     */
    public boolean hasPendingStabilityDwell() {
        for (State state : states) {
            if (state.pendingRepresentation != null
                    && state.clusterCandidateSinceFrame >= 0L
                    && state.clusterCandidateSinceNanos >= 0L) {
                return true;
            }
        }
        return false;
    }

    public int pendingStabilityDwellCount() {
        int count = 0;
        for (State state : states) {
            if (state.pendingRepresentation != null
                    && state.clusterCandidateSinceFrame >= 0L
                    && state.clusterCandidateSinceNanos >= 0L) {
                count++;
            }
        }
        return count;
    }

    /**
     * Synchronous pre-render interaction safety gate.  The Activity calls this from the existing
     * Character upload owner, before the next main View submission, so a deforming plant is never
     * left in MID_CLUSTER for one extra presented frame.
     */
    public Snapshot promoteInteraction(float x, float y, float z, boolean active) {
        if (!active) {
            interactionReceiptJson = "{\"status\":\"INACTIVE\","
                + "\"interactionProtectedChunks\":0,"
                + "\"interactionPromotionRequired\":0,"
                + "\"interactionPromotionsPerformed\":0,"
                + "\"interactionPromotionFailures\":0,\"samples\":[]}";
            return snapshot;
        }
        if (requestedMode != Mode.MEADOW_REP_PROJECTED_ERROR_V1) {
            interactionReceiptJson = "{\"status\":\"BASELINE_SOURCE_MODE\","
                + "\"interactionProtectedChunks\":0,"
                + "\"interactionPromotionRequired\":0,"
                + "\"interactionPromotionsPerformed\":0,"
                + "\"interactionPromotionFailures\":0,\"samples\":[]}";
            return snapshot;
        }
        if (!finite(x, y, z)) {
            interactionReceiptJson = "{\"status\":\"INVALID_CHARACTER_POSITION\","
                + "\"interactionProtectedChunks\":0,"
                + "\"interactionPromotionRequired\":0,"
                + "\"interactionPromotionsPerformed\":0,"
                + "\"interactionPromotionFailures\":1,\"samples\":[]}";
            return failClosed("invalid_character_interaction_input");
        }
        boolean changed = false;
        int protectedChunks = 0;
        int promotionRequired = 0;
        int promotionsPerformed = 0;
        int promotionFailures = 0;
        int affectedChunks = 0;
        StringBuilder samples = new StringBuilder(1024).append('[');
        for (int index = 0; index < groups.size(); index++) {
            Group group = groups.get(index);
            State state = states.get(index);
            if (distanceToBoxSquared(group, x, y, z)
                    > group.interactionPromotionMeters * group.interactionPromotionMeters) {
                continue;
            }
            affectedChunks++;
            Tier previousTier = state.tier;
            Representation previousRepresentation = state.selectedRepresentation;
            SourceReason previousReason = state.reason;
            long transitionBefore = clusterToSourceTransitions;
            long promotionBefore = interactionPromotions;
            state.clusterCandidateSinceFrame = -1L;
            state.clusterCandidateSinceNanos = -1L;
            state.pendingRepresentation = null;
            if (state.tier == Tier.MID_CLUSTER) {
                promotionRequired++;
                state.tier = Tier.SOURCE;
                state.selectedRepresentation = null;
                clusterToSourceTransitions++;
                interactionPromotions++;
                promotionsPerformed++;
                changed = true;
            }
            state.reason = SourceReason.INTERACTION;
            boolean protectedNow = state.tier == Tier.SOURCE;
            if (protectedNow) protectedChunks++;
            else promotionFailures++;
            if (samples.length() > 1) samples.append(',');
            samples.append('{');
            textField(samples, "chunkId", group.id).append(',');
            textField(samples, "family", group.family).append(',');
            samples.append("\"characterWorld\":[");
            numberValue(samples, x).append(',');
            numberValue(samples, y).append(',');
            numberValue(samples, z).append("],");
            numberField(samples, "interactionRadiusMeters",
                group.interactionPromotionMeters).append(',');
            textField(samples, "previousRepresentation",
                previousTier == Tier.SOURCE ? "SOURCE"
                    : previousRepresentation == null ? "MID_CLUSTER_UNKNOWN"
                    : previousRepresentation.name()).append(',');
            textField(samples, "requestedRepresentation", "SOURCE").append(',');
            textField(samples, "actualRepresentation",
                state.tier == Tier.SOURCE ? "SOURCE"
                    : state.selectedRepresentation == null ? "MID_CLUSTER_UNKNOWN"
                    : state.selectedRepresentation.name()).append(',');
            textField(samples, "promotionReason", SourceReason.INTERACTION.name())
                .append(',');
            samples.append("\"transitionRequired\":")
                .append(previousTier == Tier.MID_CLUSTER).append(',');
            samples.append("\"interactionProtected\":")
                .append(protectedNow).append(',');
            samples.append("\"sourceReasonInteractionDelta\":")
                .append(previousReason == SourceReason.INTERACTION ? 0 : 1).append(',');
            samples.append("\"interactionPromotionsDelta\":")
                .append(interactionPromotions - promotionBefore).append(',');
            samples.append("\"clusterToSourceDelta\":")
                .append(clusterToSourceTransitions - transitionBefore).append('}');
        }
        samples.append(']');
        if (changed) revision++;
        snapshot = buildSnapshot(snapshot != null && snapshot.motionPromotionActive);
        interactionReceiptJson = new StringBuilder(1280)
            .append("{\"status\":\"ACTIVE_EVALUATED\",\"characterWorld\":[")
            .append(x).append(',').append(y).append(',').append(z).append("],")
            .append("\"affectedChunks\":").append(affectedChunks).append(',')
            .append("\"interactionProtectedChunks\":").append(protectedChunks).append(',')
            .append("\"interactionPromotionRequired\":").append(promotionRequired).append(',')
            .append("\"interactionPromotionsPerformed\":")
                .append(promotionsPerformed).append(',')
            .append("\"interactionPromotionFailures\":")
                .append(promotionFailures).append(',')
            .append("\"samples\":").append(samples).append('}')
            .toString();
        return snapshot;
    }

    public Snapshot snapshot() { return snapshot; }

    public long snapshotBuildCalls() { return snapshotBuildCalls; }

    public long snapshotBuildNanos() { return snapshotBuildNanos; }

    public long lastSnapshotBuildNanos() { return lastSnapshotBuildNanos; }
    public long sourceToClusterTransitions() { return sourceToClusterTransitions; }
    public long clusterToSourceTransitions() { return clusterToSourceTransitions; }
    public long visibilitySkipToRenderTransitions() {
        return visibilitySkipToRenderTransitions;
    }
    public long visibilityRenderToSkipTransitions() {
        return visibilityRenderToSkipTransitions;
    }

    public String interactionReceiptJson() { return interactionReceiptJson; }

    public String debugSummary() {
        Snapshot value = snapshot;
        return "Meadow Projected Error V1"
            + "\nrequested/actual=" + value.requestedMode + "/" + value.actualMode
            + "\nSOURCE=" + value.sourceGroupsSelected
            + " MID_CLUSTER=" + value.clusterGroupsSelected
            + " represented=" + value.sourceInstancesRepresented
            + "\nCURRENT/BALANCED/HQ/THIN/SILHOUETTE="
            + value.representationGroupsSelected[
                Representation.CURRENT_MID_V1.ordinal()] + "/"
            + value.representationGroupsSelected[
                Representation.MID_BALANCED_V1.ordinal()] + "/"
            + value.representationGroupsSelected[
                Representation.MID_HQ_V1.ordinal()] + "/"
            + value.representationGroupsSelected[
                Representation.MID_THIN_V2.ordinal()] + "/"
            + value.representationGroupsSelected[
                Representation.MID_SILHOUETTE_V2.ordinal()]
            + "\nsubmitted=" + value.sourceTrianglesActuallySubmitted
            + "+" + value.clusterTrianglesSubmitted
            + " baseline=" + value.sourceTrianglesWouldSubmitBaseline
            + " removed=" + String.format(Locale.US, "%.2f%%",
                value.percentageSubmittedTriangleWorkRemoved)
            + "\nfootprint groups <1/1-4/4-16/>16="
            + value.footprintGroupHistogram[0] + "/"
            + value.footprintGroupHistogram[1] + "/"
            + value.footprintGroupHistogram[2] + "/"
            + value.footprintGroupHistogram[3]
            + "\nerror groups <0.5/0.5-1/1-2/>2="
            + value.representationErrorGroupHistogram[0] + "/"
            + value.representationErrorGroupHistogram[1] + "/"
            + value.representationErrorGroupHistogram[2] + "/"
            + value.representationErrorGroupHistogram[3]
            + "\ntransitions S>C/C>S=" + value.sourceToClusterTransitions
            + "/" + value.clusterToSourceTransitions
            + " interaction/motion=" + value.interactionPromotions
            + "/" + value.motionPromotions
            + "\nvisibility frustum/occlusion/uncertain="
            + value.frustumRejectedGroups + "/" + value.occlusionRejectedGroups
            + "/" + value.uncertainRenderedGroups
            + "\nfallback=" + value.fallbackReason;
    }

    /** On-demand bounded trace; never called from the per-frame selector path. */
    public String representativeTracesJson() {
        List<Integer> indices = new ArrayList<>();
        for (int index = 0; index < groups.size(); index++) indices.add(index);
        StringBuilder out = new StringBuilder(32 * 1024).append('[');
        boolean[] first = { true };
        appendRanked(out, first, indices, "NEAREST", Comparator.comparingDouble(
            index -> finiteOr(states.get(index).distanceToBounds, Float.POSITIVE_INFINITY)));
        appendRanked(out, first, indices, "FARTHEST", (left, right) -> Float.compare(
            finiteOr(states.get(right).distanceToBounds, Float.NEGATIVE_INFINITY),
            finiteOr(states.get(left).distanceToBounds, Float.NEGATIVE_INFINITY)));
        appendRanked(out, first, indices, "SMALLEST_PROJECTED", Comparator.comparingDouble(
            index -> finiteOr(states.get(index).footprintPixels, Float.POSITIVE_INFINITY)));
        appendRanked(out, first, indices, "LARGEST_PROJECTED", (left, right) -> Float.compare(
            finiteOr(states.get(right).footprintPixels, Float.NEGATIVE_INFINITY),
            finiteOr(states.get(left).footprintPixels, Float.NEGATIVE_INFINITY)));
        return out.append(']').toString();
    }

    /** Exact family-level selector truth used by the bounded activation search. */
    public String familySummaryJson() {
        List<String> families = new ArrayList<>();
        for (Group group : groups) {
            if (!families.contains(group.family)) families.add(group.family);
        }
        StringBuilder out = new StringBuilder(4096).append('[');
        for (int familyIndex = 0; familyIndex < families.size(); familyIndex++) {
            String family = families.get(familyIndex);
            int sourceGroups = 0;
            int clusterGroups = 0;
            int logicalInstances = 0;
            long baselineTriangles = 0L;
            long sourceTriangles = 0L;
            long clusterTriangles = 0L;
            float minimumError = Float.POSITIVE_INFINITY;
            float maximumError = Float.NEGATIVE_INFINITY;
            float maximumErrorMeters = 0.0f;
            int sourceTrianglesPerInstance = 0;
            int clusterTrianglesPerInstance = 0;
            long[] representationGroups = new long[Representation.values().length];
            long[] representationTriangles = new long[Representation.values().length];
            for (int index = 0; index < groups.size(); index++) {
                Group group = groups.get(index);
                if (!family.equals(group.family)) continue;
                State state = states.get(index);
                logicalInstances += group.logicalInstances;
                long groupBaseline = (long)group.logicalInstances
                    * group.sourceTrianglesPerInstance;
                baselineTriangles += groupBaseline;
                if (state.tier == Tier.MID_CLUSTER) {
                    int candidateIndex = candidateIndex(
                        group, state.selectedRepresentation);
                    if (candidateIndex >= 0) {
                        Candidate candidate = group.candidates[candidateIndex];
                        clusterGroups++;
                        long submitted = (long)group.logicalInstances
                            * candidate.trianglesPerInstance;
                        clusterTriangles += submitted;
                        representationGroups[candidate.representation.ordinal()]++;
                        representationTriangles[candidate.representation.ordinal()] +=
                            submitted;
                        clusterTrianglesPerInstance = candidate.trianglesPerInstance;
                    } else {
                        sourceGroups++;
                        sourceTriangles += groupBaseline;
                    }
                } else {
                    sourceGroups++;
                    sourceTriangles += groupBaseline;
                }
                if (Float.isFinite(state.errorPixels)) {
                    minimumError = Math.min(minimumError, state.errorPixels);
                    maximumError = Math.max(maximumError, state.errorPixels);
                }
                for (Candidate candidate : group.candidates) {
                    maximumErrorMeters = Math.max(maximumErrorMeters,
                        candidate.maximumErrorMeters * group.maximumUniformScale);
                }
                sourceTrianglesPerInstance = group.sourceTrianglesPerInstance;
            }
            if (familyIndex > 0) out.append(',');
            out.append('{');
            textField(out, "family", family).append(',');
            out.append("\"sourceGroups\":").append(sourceGroups).append(',');
            out.append("\"midGroups\":").append(clusterGroups).append(',');
            out.append("\"logicalInstances\":").append(logicalInstances).append(',');
            out.append("\"baselineSourceTrianglesSubmitted\":")
                .append(baselineTriangles).append(',');
            out.append("\"actualSourceTrianglesSubmitted\":")
                .append(sourceTriangles).append(',');
            out.append("\"clusterTrianglesSubmitted\":")
                .append(clusterTriangles).append(',');
            out.append("\"sourceTrianglesNotSubmitted\":")
                .append(baselineTriangles - sourceTriangles).append(',');
            out.append("\"sourceTrianglesPerInstance\":")
                .append(sourceTrianglesPerInstance).append(',');
            out.append("\"clusterTrianglesPerInstance\":")
                .append(clusterTrianglesPerInstance).append(',');
            out.append("\"representationGroups\":{");
            for (int representation = 0;
                    representation < Representation.values().length; representation++) {
                if (representation > 0) out.append(',');
                out.append('"').append(Representation.values()[representation].name())
                    .append("\":").append(representationGroups[representation]);
            }
            out.append("},\"representationTrianglesSubmitted\":{");
            for (int representation = 0;
                    representation < Representation.values().length; representation++) {
                if (representation > 0) out.append(',');
                out.append('"').append(Representation.values()[representation].name())
                    .append("\":").append(representationTriangles[representation]);
            }
            out.append("},");
            numberField(out, "minimumRepresentationErrorPx",
                minimumError == Float.POSITIVE_INFINITY ? Float.NaN : minimumError)
                .append(',');
            numberField(out, "maximumRepresentationErrorPx",
                maximumError == Float.NEGATIVE_INFINITY ? Float.NaN : maximumError)
                .append(',');
            numberField(out, "maximumSourceToMidErrorMeters",
                maximumErrorMeters);
            out.append('}');
        }
        return out.append(']').toString();
    }

    /**
     * Cheap pose-local lab scan. It does not change selection or render membership and is never
     * performance evidence; it answers which individual candidates satisfy the unchanged error
     * contract before an expensive A0/B/A1 bracket is scheduled.
     */
    public String candidateScanSummaryJson() {
        StringBuilder out = new StringBuilder(8 * 1024).append('[');
        boolean first = true;
        List<String> families = new ArrayList<>();
        for (Group group : groups) {
            if (!families.contains(group.family)) families.add(group.family);
        }
        for (String family : families) {
            for (Representation representation : Representation.values()) {
                int supportedGroups = 0;
                int eligibleGroups = 0;
                int eligibleInstances = 0;
                long sourceWorkNotSubmitted = 0L;
                long candidateWorkSubmitted = 0L;
                float minimumError = Float.POSITIVE_INFINITY;
                float maximumError = Float.NEGATIVE_INFINITY;
                int candidateTrianglesPerInstance = 0;
                int sourceTrianglesPerInstance = 0;
                Candidate representativeCandidate = null;
                for (int groupIndex = 0; groupIndex < groups.size(); groupIndex++) {
                    Group group = groups.get(groupIndex);
                    if (!family.equals(group.family)) continue;
                    State state = states.get(groupIndex);
                    int candidateIndex = candidateIndex(group, representation);
                    if (candidateIndex < 0) continue;
                    Candidate candidate = group.candidates[candidateIndex];
                    representativeCandidate = candidate;
                    supportedGroups++;
                    candidateTrianglesPerInstance = candidate.trianglesPerInstance;
                    sourceTrianglesPerInstance = group.sourceTrianglesPerInstance;
                    float error = state.candidateErrorPixels[candidateIndex];
                    if (Float.isFinite(error)) {
                        minimumError = Math.min(minimumError, error);
                        maximumError = Math.max(maximumError, error);
                    }
                    if (!Float.isFinite(error) || error > group.enterErrorPixels) continue;
                    eligibleGroups++;
                    eligibleInstances += group.logicalInstances;
                    sourceWorkNotSubmitted += (long)group.logicalInstances
                        * group.sourceTrianglesPerInstance;
                    candidateWorkSubmitted += (long)group.logicalInstances
                        * candidate.trianglesPerInstance;
                }
                if (supportedGroups == 0) continue;
                if (!first) out.append(',');
                first = false;
                out.append('{');
                textField(out, "family", family).append(',');
                textField(out, "representation", representation.name()).append(',');
                textField(out, "runtimeEligible",
                    representativeCandidate != null && representativeCandidate.runtimeEligible()
                        ? "YES" : "NO").append(',');
                textField(out, "coverageStrategy",
                    representativeCandidate == null || representativeCandidate.metadata == null
                        ? "LEGACY_TRIANGLE_ONLY_METADATA"
                        : representativeCandidate.metadata.coverageStrategy.name()).append(',');
                textField(out, "thinSurfacePolicy",
                    representativeCandidate == null || representativeCandidate.metadata == null
                        ? "LEGACY_UNSPECIFIED"
                        : representativeCandidate.metadata.thinSurfacePolicy.name()).append(',');
                out.append("\"sourceTrianglesPerInstance\":")
                        .append(sourceTrianglesPerInstance).append(',')
                    .append("\"candidateTrianglesPerInstance\":")
                        .append(candidateTrianglesPerInstance).append(',')
                    .append("\"supportedGroups\":").append(supportedGroups).append(',')
                    .append("\"eligibleGroups\":").append(eligibleGroups).append(',')
                    .append("\"eligibleInstances\":").append(eligibleInstances).append(',')
                    .append("\"sourceWorkNotSubmitted\":")
                        .append(sourceWorkNotSubmitted).append(',')
                    .append("\"candidateWorkSubmitted\":")
                        .append(candidateWorkSubmitted).append(',')
                    .append("\"netWorkRemoved\":")
                        .append(sourceWorkNotSubmitted - candidateWorkSubmitted).append(',');
                numberField(out, "conservativeNormalizedCostProxy",
                    representativeCandidate == null ? Float.NaN
                        : representativeCandidate.conservativeNormalizedCost(
                            Math.max(1, sourceTrianglesPerInstance))).append(',');
                numberField(out, "minimumProjectedErrorPx",
                    minimumError == Float.POSITIVE_INFINITY ? Float.NaN : minimumError)
                    .append(',');
                numberField(out, "maximumProjectedErrorPx",
                    maximumError == Float.NEGATIVE_INFINITY ? Float.NaN : maximumError);
                out.append('}');
            }
        }
        return out.append(']').toString();
    }

    public String pixelSpaceJson() {
        boolean cameraReady = finite(lastCameraX, lastCameraY, lastCameraZ,
            lastForwardX, lastForwardY, lastForwardZ);
        boolean displayReady = lastViewportWidth > 0 && lastViewportHeight > 0
            && lastInternalRenderWidth > 0 && lastInternalRenderHeight > 0;
        boolean projectionReady = Float.isFinite(lastProjectionXScale)
            && Float.isFinite(lastProjectionYScale)
            && Math.abs(lastProjectionXScale) > 0.0001f
            && Math.abs(lastProjectionYScale) > 0.0001f;
        StringBuilder out = new StringBuilder(768).append('{')
            .append("\"errorPixelSpace\":\"FINAL_DISPLAY_PIXELS\",")
            .append("\"cameraState\":\"")
                .append(cameraReady ? "READY" : "WAITING").append("\",")
            .append("\"displayState\":\"")
                .append(displayReady ? "READY" : "WAITING").append("\",")
            .append("\"projectionState\":\"")
                .append(projectionReady ? "READY" : "WAITING").append("\",")
            .append("\"displayWidth\":").append(lastViewportWidth).append(',')
            .append("\"displayHeight\":").append(lastViewportHeight).append(',')
            .append("\"actualInternalRenderWidth\":")
                .append(lastInternalRenderWidth).append(',')
            .append("\"actualInternalRenderHeight\":")
                .append(lastInternalRenderHeight).append(',')
            .append("\"actualRenderScaleX\":")
                .append(Float.isFinite(lastActualRenderScaleX)
                    ? lastActualRenderScaleX : 0.0f).append(',')
            .append("\"actualRenderScaleY\":")
            .append(Float.isFinite(lastActualRenderScaleY)
                    ? lastActualRenderScaleY : 0.0f).append(',')
            .append("\"renderScaleUsedByErrorMetric\":1.0,")
            .append("\"contract\":\"CONSERVATIVE_PERCEPTUAL_FINAL_DISPLAY_ERROR\",");
        vec3Field(out, "cameraWorld", lastCameraX, lastCameraY, lastCameraZ)
            .append(',');
        vec3Field(out, "cameraForward", lastForwardX, lastForwardY, lastForwardZ)
            .append(',');
        numberField(out, "projectionXScale", lastProjectionXScale).append(',');
        numberField(out, "projectionYScale", lastProjectionYScale).append(',');
        numberField(out, "verticalFovDegrees", projectionReady
            ? (float)Math.toDegrees(2.0 * Math.atan(1.0 / lastProjectionYScale))
            : Float.NaN).append(',');
        numberField(out, "aspect", lastViewportHeight > 0
            ? (float)lastViewportWidth / lastViewportHeight : Float.NaN);
        return out.append('}').toString();
    }

    /**
     * Controlled pure-math receipt over the real registered chunks. It proves monotonic projection
     * and that the current error thresholds admit MID at a sufficiently small screen error; it is
     * deliberately not a device visual/performance verdict.
     */
    public String selfCheckJson() {
        final float focalPixels = 0.5f * 720.0f * 1.7f;
        boolean monotonic = !groups.isEmpty();
        int farClusterGroups = 0;
        long farSourceTrianglesNotSubmitted = 0L;
        StringBuilder samples = new StringBuilder(8 * 1024).append('[');
        for (int index = 0; index < groups.size(); index++) {
            Group group = groups.get(index);
            float criticalNearest = focalPixels * group.maximumErrorMeters
                * group.maximumUniformScale * group.importanceScale
                / group.enterErrorPixels;
            float distanceX = Math.max(1.0f, criticalNearest * 1.05f)
                + group.halfExtentZ;
            float previous = Float.POSITIVE_INFINITY;
            float[] footprints = new float[3];
            float[] errors = new float[3];
            for (int sample = 0; sample < 3; sample++) {
                float distance = distanceX * (1 << sample);
                float nearest = distance - group.halfExtentZ;
                footprints[sample] = 2.0f * focalPixels * group.sourceRadiusMeters
                    * group.maximumUniformScale / nearest;
                errors[sample] = focalPixels * group.maximumErrorMeters
                    * group.maximumUniformScale * group.importanceScale / nearest;
                monotonic &= footprints[sample] < previous;
                previous = footprints[sample];
            }
            if (errors[2] <= group.enterErrorPixels) {
                farClusterGroups++;
                farSourceTrianglesNotSubmitted += (long)group.logicalInstances
                    * group.sourceTrianglesPerInstance;
            }
            if (index < 4) {
                if (index > 0) samples.append(',');
                samples.append('{');
                textField(samples, "groupId", group.id).append(',');
                numberField(samples, "distanceX", distanceX).append(',');
                arrayField(samples, "footprintAtX2X4X", footprints).append(',');
                arrayField(samples, "errorAtX2X4X", errors);
                samples.append('}');
            }
        }
        samples.append(']');
        return new StringBuilder(10 * 1024).append('{')
            .append("\"schema\":\"solum.meadow.projected_error_self_check/v1\",")
            .append("\"coordinateSpace\":\"WORLD_EXACT_PER_NATIVE_CHUNK_AABB\",")
            .append("\"selectionMetric\":\"PROJECTED_REPRESENTATION_ERROR\",")
            .append("\"footprintSelectionGate\":false,")
            .append("\"projectionMonotonicX2X4X\":").append(monotonic).append(',')
            .append("\"farClusterGroupsExpected\":").append(farClusterGroups).append(',')
            .append("\"farSourceTrianglesNotSubmittedExpected\":")
                .append(farSourceTrianglesNotSubmitted).append(',')
            .append("\"samples\":").append(samples).append('}')
            .toString();
    }

    private void appendRanked(
            StringBuilder out, boolean[] first, List<Integer> source,
            String category, Comparator<Integer> comparator) {
        List<Integer> sorted = new ArrayList<>(source);
        Collections.sort(sorted, comparator);
        int count = Math.min(10, sorted.size());
        for (int rank = 0; rank < count; rank++) {
            int index = sorted.get(rank);
            Group group = groups.get(index);
            State state = states.get(index);
            if (!first[0]) out.append(',');
            first[0] = false;
            out.append('{');
            textField(out, "category", category).append(',');
            out.append("\"rank\":").append(rank + 1).append(',');
            textField(out, "family", group.family).append(',');
            textField(out, "groupId", group.id).append(',');
            textField(out, "chunkId", group.id).append(',');
            textField(out, "boundsCoordinateSpace", "WORLD").append(',');
            vec3Field(out, "localCenter", group.localCenterX, group.localCenterY,
                group.localCenterZ).append(',');
            vec3Field(out, "localExtents", group.localHalfExtentX,
                group.localHalfExtentY, group.localHalfExtentZ).append(',');
            vec3Field(out, "worldCenter", group.centerX, group.centerY,
                group.centerZ).append(',');
            vec3Field(out, "worldExtents", group.halfExtentX, group.halfExtentY,
                group.halfExtentZ).append(',');
            numberField(out, "worldRadius", (float)Math.sqrt(
                group.halfExtentX * group.halfExtentX
                    + group.halfExtentY * group.halfExtentY
                    + group.halfExtentZ * group.halfExtentZ)).append(',');
            vec3Field(out, "cameraWorld", lastCameraX, lastCameraY, lastCameraZ).append(',');
            vec3Field(out, "cameraForward", lastForwardX, lastForwardY,
                lastForwardZ).append(',');
            numberField(out, "verticalFovDegrees", (float)Math.toDegrees(
                2.0 * Math.atan(1.0 / lastProjectionYScale))).append(',');
            numberField(out, "aspect", lastViewportHeight <= 0 ? Float.NaN
                : (float)lastViewportWidth / lastViewportHeight).append(',');
            textField(out, "errorPixelSpace", "FINAL_DISPLAY_PIXELS").append(',');
            out.append("\"displayWidth\":").append(lastViewportWidth).append(',');
            out.append("\"displayHeight\":").append(lastViewportHeight).append(',');
            out.append("\"actualInternalRenderWidth\":")
                .append(lastInternalRenderWidth).append(',');
            out.append("\"actualInternalRenderHeight\":")
                .append(lastInternalRenderHeight).append(',');
            numberField(out, "renderScaleUsedByErrorMetric", 1.0f).append(',');
            numberField(out, "distanceToBounds", state.distanceToBounds).append(',');
            numberField(out, "centerDepth", state.centerDepth).append(',');
            numberField(out, "nearestDepth", state.nearestDepth).append(',');
            numberField(out, "clipSpaceW", state.clipSpaceW).append(',');
            numberField(out, "projectedMinX", state.projectedMinX).append(',');
            numberField(out, "projectedMinY", state.projectedMinY).append(',');
            numberField(out, "projectedMaxX", state.projectedMaxX).append(',');
            numberField(out, "projectedMaxY", state.projectedMaxY).append(',');
            numberField(out, "projectedChunkWidthPx",
                state.projectedMaxX - state.projectedMinX).append(',');
            numberField(out, "projectedChunkHeightPx",
                state.projectedMaxY - state.projectedMinY).append(',');
            numberField(out, "projectedSourceObjectFootprintPx",
                state.footprintPixels).append(',');
            numberField(out, "projectedRepresentationErrorPx", state.errorPixels)
                .append(',');
            out.append("\"candidateProjectedErrorsPx\":{");
            for (int candidateIndex = 0;
                    candidateIndex < group.candidates.length; candidateIndex++) {
                if (candidateIndex > 0) out.append(',');
                out.append('"')
                    .append(group.candidates[candidateIndex].representation.name())
                    .append("\":");
                numberValue(out, state.candidateErrorPixels[candidateIndex]);
            }
            out.append("},");
            numberField(out, "enterClusterThreshold", group.enterErrorPixels).append(',');
            numberField(out, "exitClusterThreshold", group.exitErrorPixels).append(',');
            textField(out, "previousTier", state.previousTier.name()).append(',');
            textField(out, "selectedTier", state.tier.name()).append(',');
            textField(out, "selectedRepresentation",
                state.selectedRepresentation == null
                    ? "SOURCE" : state.selectedRepresentation.name()).append(',');
            textField(out, "exactReason", state.reason.name());
            out.append('}');
        }
    }

    private boolean detectFastMotion(Input input, float fx, float fy, float fz) {
        if (lastInputNanos < 0L || input.monotonicNanos <= lastInputNanos
                || !finite(lastCameraX, lastCameraY, lastCameraZ,
                    lastForwardX, lastForwardY, lastForwardZ)) {
            return true;
        }
        float seconds = (input.monotonicNanos - lastInputNanos) * 1.0e-9f;
        if (!(seconds > 0.0f) || !Float.isFinite(seconds)) return true;
        float dx = input.cameraX - lastCameraX;
        float dy = input.cameraY - lastCameraY;
        float dz = input.cameraZ - lastCameraZ;
        float linearSpeed = (float)Math.sqrt(dx * dx + dy * dy + dz * dz) / seconds;
        float dot = clamp(fx * lastForwardX + fy * lastForwardY + fz * lastForwardZ, -1.0f, 1.0f);
        float angularSpeed = (float)Math.acos(dot) / seconds;
        return linearSpeed >= policy.linearMotionPromotionMetersPerSecond
            || angularSpeed >= policy.angularMotionPromotionRadiansPerSecond;
    }

    private static int candidateIndex(Group group, Representation representation) {
        if (representation == null) return -1;
        for (int index = 0; index < group.candidates.length; index++) {
            if (group.candidates[index].representation == representation) return index;
        }
        return -1;
    }

    private static int cheapestValidCandidate(
            Group group, State state, float thresholdPixels) {
        int selected = -1;
        for (int index = 0; index < group.candidates.length; index++) {
            Candidate candidate = group.candidates[index];
            float error = state.candidateErrorPixels[index];
            if (!candidate.runtimeEligible()
                    || !Float.isFinite(error) || error > thresholdPixels) continue;
            float cost = candidate.conservativeNormalizedCost(
                group.sourceTrianglesPerInstance);
            float selectedCost = selected < 0 ? Float.POSITIVE_INFINITY
                : group.candidates[selected].conservativeNormalizedCost(
                    group.sourceTrianglesPerInstance);
            if (selected < 0
                    || cost < selectedCost
                    || Float.floatToIntBits(cost) == Float.floatToIntBits(selectedCost)
                        && candidate.maximumErrorMeters
                            < group.candidates[selected].maximumErrorMeters) {
                selected = index;
            }
        }
        return selected;
    }

    private static SourceReason sourceErrorReason(Group group, State state) {
        float bestBase = Float.POSITIVE_INFINITY;
        float bestWeighted = Float.POSITIVE_INFINITY;
        for (int index = 0; index < group.candidates.length; index++) {
            bestBase = Math.min(bestBase, state.candidateBaseErrorPixels[index]);
            bestWeighted = Math.min(bestWeighted, state.candidateErrorPixels[index]);
        }
        if (!Float.isFinite(bestWeighted)) return SourceReason.INVALID_METADATA;
        return bestBase <= group.enterErrorPixels
                && bestWeighted > group.enterErrorPixels
            ? SourceReason.IMPORTANCE : SourceReason.SCREEN_ERROR;
    }

    private static void clearPending(State state) {
        state.clusterCandidateSinceFrame = -1L;
        state.clusterCandidateSinceNanos = -1L;
        state.pendingRepresentation = null;
    }

    private void forceAllSource(
            String reason, boolean countTransitions, SourceReason sourceReason) {
        for (State state : states) {
            if (state.tier == Tier.MID_CLUSTER) {
                if (countTransitions) clusterToSourceTransitions++;
                state.tier = Tier.SOURCE;
            }
            state.selectedRepresentation = null;
            state.frustumRejected = false;
            state.previousFrustumRejected = false;
            clearPending(state);
            state.reason = sourceReason;
        }
    }

    private Snapshot buildSnapshot(boolean motionPromotionActive) {
        long buildStartedNs = System.nanoTime();
        int proofInstances = 0;
        int sourceGroups = 0;
        int clusterGroups = 0;
        int represented = 0;
        long baseline = 0L;
        long sourceSubmitted = 0L;
        long clusterSubmitted = 0L;
        long[] groupHistogram = new long[4];
        long[] instanceHistogram = new long[4];
        long[] errorHistogram = new long[4];
        long[] reasonHistogram = new long[SourceReason.values().length];
        long[] representationGroups = new long[Representation.values().length];
        long[] representationInstances = new long[Representation.values().length];
        long[] representationTriangles = new long[Representation.values().length];
        int frustumRejectedGroups = 0;
        int frustumRejectedInstances = 0;
        int uncertainRenderedGroups = 0;
        long sceneMembershipTrianglesSkipped = 0L;
        long frustumBaselineTrianglesSkipped = 0L;
        long representationTrianglesRemovedAfterFrustum = 0L;
        long finalSceneTrianglesSubmitted = 0L;
        for (int index = 0; index < groups.size(); index++) {
            Group group = groups.get(index);
            State state = states.get(index);
            proofInstances += group.logicalInstances;
            long sourceTriangles = (long)group.logicalInstances
                * group.sourceTrianglesPerInstance;
            baseline += sourceTriangles;
            if (state.tier == Tier.MID_CLUSTER) {
                int candidateIndex = candidateIndex(
                    group, state.selectedRepresentation);
                if (candidateIndex < 0) {
                    sourceGroups++;
                    sourceSubmitted += sourceTriangles;
                    reasonHistogram[SourceReason.FAIL_CLOSED.ordinal()]++;
                } else {
                    Candidate candidate = group.candidates[candidateIndex];
                    clusterGroups++;
                    represented += group.logicalInstances;
                    long submitted = (long)group.logicalInstances
                        * candidate.trianglesPerInstance;
                    clusterSubmitted += submitted;
                    int representation = candidate.representation.ordinal();
                    representationGroups[representation]++;
                    representationInstances[representation] += group.logicalInstances;
                    representationTriangles[representation] += submitted;
                    if (state.frustumRejected) {
                        sceneMembershipTrianglesSkipped += submitted;
                    } else {
                        representationTrianglesRemovedAfterFrustum +=
                            sourceTriangles - submitted;
                        finalSceneTrianglesSubmitted += submitted;
                    }
                }
            } else {
                sourceGroups++;
                sourceSubmitted += sourceTriangles;
                if (state.frustumRejected) {
                    sceneMembershipTrianglesSkipped += sourceTriangles;
                } else {
                    finalSceneTrianglesSubmitted += sourceTriangles;
                }
            }
            if (state.frustumRejected) {
                frustumRejectedGroups++;
                frustumRejectedInstances += group.logicalInstances;
                frustumBaselineTrianglesSkipped += sourceTriangles;
            } else {
                // R22 public Java APIs expose no safe per-chunk depth-occlusion query. Under the
                // required policy UNCERTAIN -> RENDER, all non-frustum groups stay rendered.
                uncertainRenderedGroups++;
            }
            int bin = !Float.isFinite(state.footprintPixels) || state.footprintPixels > 16.0f
                ? 3 : state.footprintPixels < 1.0f ? 0
                : state.footprintPixels < 4.0f ? 1 : 2;
            groupHistogram[bin]++;
            instanceHistogram[bin] += group.logicalInstances;
            int errorBin = !Float.isFinite(state.errorPixels) || state.errorPixels > 2.0f
                ? 3 : state.errorPixels < 0.5f ? 0
                : state.errorPixels < 1.0f ? 1 : 2;
            errorHistogram[errorBin]++;
            reasonHistogram[state.reason.ordinal()]++;
        }
        long notSubmitted = baseline - sourceSubmitted;
        long actualSubmitted = sourceSubmitted + clusterSubmitted;
        long workRemoved = baseline - actualSubmitted;
        float percentage = baseline <= 0L ? 0.0f : 100.0f * workRemoved / baseline;
        Snapshot result = new Snapshot(
            requestedMode, actualMode, fallbackReason,
            LOGICAL_MEADOW_POPULATION, proofInstances, sourceGroups, clusterGroups,
            represented, baseline, sourceSubmitted, clusterSubmitted, notSubmitted,
            workRemoved, percentage, groupHistogram, instanceHistogram,
            errorHistogram, reasonHistogram,
            sourceToClusterTransitions, clusterToSourceTransitions,
            interactionPromotions, motionPromotions, failClosedFallbacks,
            representationToRepresentationTransitions,
            frustumRejectedGroups, frustumRejectedInstances,
            0, uncertainRenderedGroups, sceneMembershipTrianglesSkipped,
            frustumBaselineTrianglesSkipped,
            representationTrianglesRemovedAfterFrustum,
            finalSceneTrianglesSubmitted,
            visibilitySkipToRenderTransitions, visibilityRenderToSkipTransitions,
            representationGroups, representationInstances, representationTriangles,
            motionPromotionActive, revision);
        lastSnapshotBuildNanos = Math.max(0L, System.nanoTime() - buildStartedNs);
        snapshotBuildCalls++;
        snapshotBuildNanos += lastSnapshotBuildNanos;
        return result;
    }

    private void rebuildCosmoforgeAuthority() {
        List<SolumCosmoforgeVisibilityV1.Cluster> authority = new ArrayList<>();
        for (int index = 0; index < groups.size(); index++) {
            Group group = groups.get(index);
            int entityId = index < cosmoforgeEntityIds.size()
                ? cosmoforgeEntityIds.get(index) : index + 1;
            long clusterId = SolumCosmoforgeVisibilityV1.deterministicClusterId(
                "MEADOW_CELL_0", entityId, group.id, group.family);
            authority.add(new SolumCosmoforgeVisibilityV1.Cluster(
                clusterId, "MEADOW_CELL_0", entityId, group.family,
                "SCENEXUS_CARDINAL_REPRESENTATION",
                new SolumCosmoforgeVisibilityV1.Bounds(
                    group.centerX, group.centerY, group.centerZ,
                    group.halfExtentX, group.halfExtentY, group.halfExtentZ),
                SolumCosmoforgeVisibilityV1.VisibilityCapability.FRUSTUM_ONLY,
                // Current Meadow materials are masked/two-sided. They are targets, but are not
                // certified opaque occluders for any future depth/HZB proof.
                SolumCosmoforgeVisibilityV1.OccluderCertification.THIN_CUTOUT,
                1L, (long)group.logicalInstances * group.sourceTrianglesPerInstance));
        }
        cosmoforgeVisibility.replaceClusters(authority, cosmoforgeWorldRevision);
    }

    private void evaluateCosmoforge(Input input, boolean requested) {
        cosmoforgeVisibility.requestMode(requested
            ? SolumCosmoforgeVisibilityV1.Mode.COSMOFORGE_VISIBILITY_V1
            : SolumCosmoforgeVisibilityV1.Mode.SOURCE_CURRENT);
        cosmoforgeVisibility.evaluate(new SolumCosmoforgeVisibilityV1.ViewState(
            input.viewMatrix, input.projectionMatrix,
            input.viewportWidthPixels, input.viewportHeightPixels,
            cosmoforgeViewRevision(input), cosmoforgeWorldRevision, null));
    }

    private static long cosmoforgeViewRevision(Input input) {
        long hash = 0xcbf29ce484222325L;
        for (int index = 0; index < 16; index++) {
            hash = (hash ^ Float.floatToIntBits(input.viewMatrix[index]))
                * 0x100000001b3L;
            long projection = Double.doubleToLongBits(input.projectionMatrix[index]);
            hash = (hash ^ projection) * 0x100000001b3L;
        }
        hash = (hash ^ input.viewportWidthPixels) * 0x100000001b3L;
        hash = (hash ^ input.viewportHeightPixels) * 0x100000001b3L;
        return hash == 0L ? 1L : hash;
    }

    private static float distanceToBoxSquared(Group group, float x, float y, float z) {
        float dx = Math.max(Math.abs(x - group.centerX) - group.halfExtentX, 0.0f);
        float dy = Math.max(Math.abs(y - group.centerY) - group.halfExtentY, 0.0f);
        float dz = Math.max(Math.abs(z - group.centerZ) - group.halfExtentZ, 0.0f);
        return dx * dx + dy * dy + dz * dz;
    }

    private static void projectBoundsForDiagnostics(
            Group group, Input input, State state) {
        state.projectedMinX = Float.NaN;
        state.projectedMinY = Float.NaN;
        state.projectedMaxX = Float.NaN;
        state.projectedMaxY = Float.NaN;
        state.clipSpaceW = Float.NaN;
        state.projectedCornerCount = 0;
        if (input.viewMatrix == null || input.viewMatrix.length != 16
                || input.projectionMatrix == null || input.projectionMatrix.length != 16
                || input.viewportWidthPixels <= 0 || input.viewportHeightPixels <= 0) {
            return;
        }
        float minimumX = Float.POSITIVE_INFINITY;
        float minimumY = Float.POSITIVE_INFINITY;
        float maximumX = Float.NEGATIVE_INFINITY;
        float maximumY = Float.NEGATIVE_INFINITY;
        int projected = 0;
        for (int corner = 0; corner < 8; corner++) {
            float x = group.centerX
                + ((corner & 1) == 0 ? -group.halfExtentX : group.halfExtentX);
            float y = group.centerY
                + ((corner & 2) == 0 ? -group.halfExtentY : group.halfExtentY);
            float z = group.centerZ
                + ((corner & 4) == 0 ? -group.halfExtentZ : group.halfExtentZ);
            double[] clip = project(input.viewMatrix, input.projectionMatrix, x, y, z);
            if (!(clip[3] > 1.0e-6) || !Double.isFinite(clip[0])
                    || !Double.isFinite(clip[1]) || !Double.isFinite(clip[3])) {
                continue;
            }
            float pixelX = (float)((clip[0] / clip[3] * 0.5 + 0.5)
                * input.viewportWidthPixels);
            float pixelY = (float)((clip[1] / clip[3] * 0.5 + 0.5)
                * input.viewportHeightPixels);
            minimumX = Math.min(minimumX, pixelX);
            minimumY = Math.min(minimumY, pixelY);
            maximumX = Math.max(maximumX, pixelX);
            maximumY = Math.max(maximumY, pixelY);
            projected++;
        }
        double[] center = project(input.viewMatrix, input.projectionMatrix,
            group.centerX, group.centerY, group.centerZ);
        state.clipSpaceW = Double.isFinite(center[3]) ? (float)center[3] : Float.NaN;
        if (projected > 0) {
            state.projectedMinX = minimumX;
            state.projectedMinY = minimumY;
            state.projectedMaxX = maximumX;
            state.projectedMaxY = maximumY;
        }
        state.projectedCornerCount = projected;
    }

    private static boolean conservativeFrustumReject(
            State state, int viewportWidth, int viewportHeight) {
        if (state.projectedCornerCount != 8 || viewportWidth <= 0 || viewportHeight <= 0) {
            return false;
        }
        float guardPixels = 2.0f;
        return state.projectedMaxX < -guardPixels
            || state.projectedMinX > viewportWidth + guardPixels
            || state.projectedMaxY < -guardPixels
            || state.projectedMinY > viewportHeight + guardPixels;
    }

    private static double[] project(
            float[] view, double[] projection, float x, float y, float z) {
        double vx = view[0] * x + view[4] * y + view[8] * z + view[12];
        double vy = view[1] * x + view[5] * y + view[9] * z + view[13];
        double vz = view[2] * x + view[6] * y + view[10] * z + view[14];
        double vw = view[3] * x + view[7] * y + view[11] * z + view[15];
        return new double[] {
            projection[0] * vx + projection[4] * vy
                + projection[8] * vz + projection[12] * vw,
            projection[1] * vx + projection[5] * vy
                + projection[9] * vz + projection[13] * vw,
            projection[2] * vx + projection[6] * vy
                + projection[10] * vz + projection[14] * vw,
            projection[3] * vx + projection[7] * vy
                + projection[11] * vz + projection[15] * vw,
        };
    }

    private static float[] copy16(float[] value) {
        if (value == null || value.length != 16) return null;
        return value.clone();
    }

    private static double[] copy16(double[] value) {
        if (value == null || value.length != 16) return null;
        return value.clone();
    }

    private static float finiteOr(float value, float fallback) {
        return Float.isFinite(value) ? value : fallback;
    }

    private static StringBuilder textField(
            StringBuilder out, String name, String value) {
        return out.append('"').append(name).append("\":\"")
            .append(jsonEscape(value)).append('"');
    }

    private static StringBuilder numberField(
            StringBuilder out, String name, float value) {
        out.append('"').append(name).append("\":");
        return Float.isFinite(value) ? out.append(value) : out.append("null");
    }

    private static StringBuilder vec3Field(
            StringBuilder out, String name, float x, float y, float z) {
        out.append('"').append(name).append("\":[");
        numberValue(out, x).append(',');
        numberValue(out, y).append(',');
        return numberValue(out, z).append(']');
    }

    private static StringBuilder arrayField(
            StringBuilder out, String name, float[] values) {
        out.append('"').append(name).append("\":[");
        for (int index = 0; index < values.length; index++) {
            if (index > 0) out.append(',');
            numberValue(out, values[index]);
        }
        return out.append(']');
    }

    private static StringBuilder numberValue(StringBuilder out, float value) {
        return Float.isFinite(value) ? out.append(value) : out.append("null");
    }

    private static String jsonEscape(String value) {
        if (value == null) return "UNKNOWN";
        return value.replace("\\", "\\\\").replace("\"", "\\\"")
            .replace("\n", "_").replace("\r", "_");
    }

    private static boolean valid(Input input) {
        if (input == null || input.presentedFrame < 0L || input.monotonicNanos < 0L
                || input.viewportWidthPixels <= 0 || input.viewportHeightPixels <= 0
                || input.internalRenderWidthPixels <= 0
                || input.internalRenderHeightPixels <= 0
                || !positiveFinite(input.actualRenderScaleX)
                || !positiveFinite(input.actualRenderScaleY)
                || !positiveFinite(input.projectionXScale)
                || !positiveFinite(input.projectionYScale)
                || !matrix16Finite(input.viewMatrix)
                || !matrix16Finite(input.projectionMatrix)
                || !finite(input.cameraX, input.cameraY, input.cameraZ,
                    input.forwardX, input.forwardY, input.forwardZ)) {
            return false;
        }
        float forwardLengthSquared = input.forwardX * input.forwardX
            + input.forwardY * input.forwardY + input.forwardZ * input.forwardZ;
        if (!(forwardLengthSquared > 1.0e-8f) || !Float.isFinite(forwardLengthSquared)) {
            return false;
        }
        return !input.characterActive || finite(
            input.characterX, input.characterY, input.characterZ);
    }

    private static long saturatedAdd(long left, long right) {
        if (right > 0L && left > Long.MAX_VALUE - right) return Long.MAX_VALUE;
        return left + right;
    }

    private static float clamp(float value, float minimum, float maximum) {
        return Math.max(minimum, Math.min(maximum, value));
    }

    private static boolean positiveFinite(float value) {
        return Float.isFinite(value) && value > 0.0f;
    }

    private static boolean nonNegativeFinite(float value) {
        return Float.isFinite(value) && value >= 0.0f;
    }

    private static boolean finite(float... values) {
        for (float value : values) if (!Float.isFinite(value)) return false;
        return true;
    }

    private static boolean matrix16Finite(float[] values) {
        if (values == null || values.length < 16) return false;
        for (int index = 0; index < 16; index++) {
            if (!Float.isFinite(values[index])) return false;
        }
        return true;
    }

    private static boolean matrix16Finite(double[] values) {
        if (values == null || values.length < 16) return false;
        for (int index = 0; index < 16; index++) {
            if (!Double.isFinite(values[index])) return false;
        }
        return true;
    }
}
