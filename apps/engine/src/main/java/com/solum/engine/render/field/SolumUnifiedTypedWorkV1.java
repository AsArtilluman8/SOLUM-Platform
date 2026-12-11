package com.solum.engine.render.field;

import java.util.Arrays;
import java.util.HashSet;

/**
 * Immutable semantic messages for one canonical WorkUnit decision snapshot.
 *
 * <p>This is deliberately not a registry and owns no renderer objects. Every row carries the
 * stable id of the canonical SolumCanonicalWorkUnitV1; Sensus, Field and Tessera may only produce
 * evaluator messages for one input generation. The existing SolumSensusConductor is the sole
 * owner allowed to turn those messages into a published {@link DecisionGeneration}.</p>
 */
public final class SolumUnifiedTypedWorkV1 {
    public static final String SCHEMA = "solum.unified_typed_work/v1";

    private SolumUnifiedTypedWorkV1() { }

    public enum RevisionDomain {
        WORLD_REV,
        GEOMETRY_REV,
        MATERIAL_REV,
        TRANSFORM_REV,
        DEFORMATION_REV,
        LIGHT_REV,
        SHADOW_REV,
        ENVIRONMENT_REV,
        WEATHER_REV,
        CLOUD_DENSITY_REV,
        CLOUD_LIGHT_REV,
        CAMERA_REV,
        RESOURCE_REV
    }

    public enum SensusState { NEED, PROVEN_SKIP, UNCERTAIN }
    public enum FieldState { SOURCE, AVAILABLE_EQUIVALENT, UNSUPPORTED_SOURCE, INVALID_SOURCE }
    public enum TesseraState { VALID_REUSE, CURRENT }
    public enum Admission { ADMIT, PROVEN_SKIP }
    public enum Representation { SOURCE, FIELD, NONE }
    public enum Reuse { CURRENT, REUSE }
    public enum UpdateMode {
        RENDER_RATE, REVISION_DRIVEN, EVENT_DRIVEN, DEADLINE_DRIVEN, ADAPTIVE_RATE
    }
    public enum RequestedMode { BASELINE_SOURCE, UNIFIED_TYPED }
    /** A Main visibility proof never authorizes removal from Shadow. */
    public enum Consumer { MAIN_VIEW, SHADOW }

    public enum ReasonCode {
        NONE,
        BASELINE_SOURCE,
        PROVEN_IRRELEVANT,
        UNCERTAIN_FAIL_CLOSED_RENDER,
        WORKUNIT_NOT_FOUND,
        SOURCE_HANDLE_INVALID,
        FIELD_REP_UNAVAILABLE,
        FIELD_REP_REVISION_STALE,
        CAPABILITY_UNSUPPORTED,
        MASKED_COVERAGE_UNSAFE,
        SHADOW_REP_UNCERTIFIED,
        DEFORMATION_CURRENT_REQUIRED,
        CAMERA_CURRENT_REQUIRED,
        LIGHT_CURRENT_REQUIRED,
        CLOUD_CURRENT_REQUIRED,
        DEPENDENCY_REVISION_MISMATCH,
        RESOURCE_LIFETIME_INVALID,
        DECISION_GENERATION_INCOMPLETE,
        PRESENTED_GENERATION_NOT_CONVERGED,
        BASELINE_MODE_MISMATCH,
        UNEXPECTED_DUAL_PATH,
        COST_UNKNOWN_SOURCE,
        SOURCE_CHEAPEST,
        REUSE_EXECUTOR_UNAVAILABLE,
        VISIBILITY_PROOF_STALE
    }

    /** Measured total-cost envelope, not a triangle proxy or a second cost registry.
     * Component costs must be disjoint. Unknown is never represented by a free zero cost.
     * measurementKey binds device/quality/consumer/work class; evidenceId identifies capture.
     */
    public static final class PhysicalCost {
        public static final PhysicalCost UNKNOWN = new PhysicalCost(
            Double.NaN, Double.NaN, Double.NaN, Double.NaN, Double.NaN,
            Double.NaN, Double.NaN, Double.NaN, 0, 0, "", "");
        public final double prepareMs, readMs, updateMs, currentMs, bandwidthSyncMs;
        public final double orchestrationMs, transitionMs, marginMs;
        public final long lifetimeFrames, samples;
        public final String measurementKey, evidenceId;
        public PhysicalCost(double prepareMs, double readMs, double updateMs,
                double currentMs, double bandwidthSyncMs, double orchestrationMs,
                double transitionMs, double marginMs, long lifetimeFrames, long samples,
                String measurementKey, String evidenceId) {
            this.prepareMs=prepareMs; this.readMs=readMs; this.updateMs=updateMs;
            this.currentMs=currentMs; this.bandwidthSyncMs=bandwidthSyncMs;
            this.orchestrationMs=orchestrationMs; this.transitionMs=transitionMs;
            this.marginMs=marginMs; this.lifetimeFrames=lifetimeFrames; this.samples=samples;
            this.measurementKey=measurementKey == null ? "" : measurementKey;
            this.evidenceId=evidenceId == null ? "" : evidenceId;
        }
        public boolean known() {
            for (double value : new double[]{prepareMs,readMs,updateMs,currentMs,
                    bandwidthSyncMs,orchestrationMs,transitionMs,marginMs}) {
                if (!Double.isFinite(value) || value < 0) return false;
            }
            return lifetimeFrames > 0 && samples >= 40 && !measurementKey.isEmpty()
                && !evidenceId.isEmpty() && Double.isFinite(totalMs());
        }
        public double recurringMs() {
            return readMs+updateMs+currentMs+bandwidthSyncMs+orchestrationMs;
        }
        public double totalMs() {
            return lifetimeFrames > 0
                ? recurringMs()+(prepareMs+transitionMs)/lifetimeFrames : Double.NaN;
        }
        public boolean cheaperThan(PhysicalCost other) {
            return other != null && known() && other.known()
                && measurementKey.equals(other.measurementKey)
                && totalMs()+marginMs < other.totalMs()-other.marginMs;
        }
        public double breakEvenFrames(PhysicalCost source) {
            if (source == null || !known() || !source.known()
                    || !measurementKey.equals(source.measurementKey)
                    || source.recurringMs() <= recurringMs()) return Double.POSITIVE_INFINITY;
            return (prepareMs+transitionMs)/(source.recurringMs()-recurringMs());
        }
    }

    /** Immutable 13-slot revision vector. Zero means UNKNOWN and therefore never certifies reuse. */
    public static final class RevisionVector {
        private final long[] values;

        public RevisionVector(long... source) {
            if (source == null || source.length != RevisionDomain.values().length) {
                throw new IllegalArgumentException("typed_revision_slot_count_invalid");
            }
            values = source.clone();
            for (long value : values) {
                if (value < 0L) throw new IllegalArgumentException("typed_revision_negative");
            }
        }

        public long get(RevisionDomain domain) {
            if (domain == null) throw new IllegalArgumentException("revision_domain_missing");
            return values[domain.ordinal()];
        }

        public long[] copyValues() { return values.clone(); }

        public boolean known(DependencyMask mask) {
            if (mask == null || mask.bits == 0L) return false;
            for (RevisionDomain domain : RevisionDomain.values()) {
                if (mask.contains(domain) && get(domain) == 0L) return false;
            }
            return true;
        }

        public boolean matches(RevisionVector captured, DependencyMask mask) {
            if (captured == null || !known(mask) || !captured.known(mask)) return false;
            for (RevisionDomain domain : RevisionDomain.values()) {
                if (mask.contains(domain) && get(domain) != captured.get(domain)) return false;
            }
            return true;
        }

        @Override public boolean equals(Object other) {
            return other instanceof RevisionVector
                && Arrays.equals(values, ((RevisionVector) other).values);
        }

        @Override public int hashCode() { return Arrays.hashCode(values); }
    }

    /** Compact dependency bit set; no global scene revision is accepted as a substitute. */
    public static final class DependencyMask {
        private final long bits;

        private DependencyMask(long bits) { this.bits = bits; }

        public static DependencyMask of(RevisionDomain... domains) {
            long bits = 0L;
            if (domains != null) {
                for (RevisionDomain domain : domains) {
                    if (domain != null) bits |= 1L << domain.ordinal();
                }
            }
            return new DependencyMask(bits);
        }

        public boolean contains(RevisionDomain domain) {
            return domain != null && (bits & (1L << domain.ordinal())) != 0L;
        }

        public long bits() { return bits; }
    }

    public static final DependencyMask STATIC_GEOMETRY_PREPARED = DependencyMask.of(
        RevisionDomain.WORLD_REV, RevisionDomain.GEOMETRY_REV,
        RevisionDomain.TRANSFORM_REV, RevisionDomain.RESOURCE_REV);
    public static final DependencyMask STABLE_SURFACE_MATERIAL_TRUTH = DependencyMask.of(
        RevisionDomain.GEOMETRY_REV, RevisionDomain.MATERIAL_REV,
        RevisionDomain.RESOURCE_REV);
    public static final DependencyMask VEGETATION_DYNAMIC_DELTA = DependencyMask.of(
        RevisionDomain.TRANSFORM_REV, RevisionDomain.DEFORMATION_REV);
    public static final DependencyMask SHADOW_WORLD_INTERMEDIATE = DependencyMask.of(
        RevisionDomain.GEOMETRY_REV, RevisionDomain.TRANSFORM_REV,
        RevisionDomain.DEFORMATION_REV, RevisionDomain.LIGHT_REV,
        RevisionDomain.SHADOW_REV, RevisionDomain.RESOURCE_REV);
    public static final DependencyMask CLOUD_DENSITY_WORLD = DependencyMask.of(
        RevisionDomain.WORLD_REV, RevisionDomain.WEATHER_REV,
        RevisionDomain.CLOUD_DENSITY_REV, RevisionDomain.RESOURCE_REV);
    public static final DependencyMask CLOUD_LIGHTING_STATE = DependencyMask.of(
        RevisionDomain.CLOUD_DENSITY_REV, RevisionDomain.CLOUD_LIGHT_REV,
        RevisionDomain.LIGHT_REV, RevisionDomain.WEATHER_REV,
        RevisionDomain.ENVIRONMENT_REV);
    public static final DependencyMask CLOUD_CURRENT_VIEW = DependencyMask.of(
        RevisionDomain.CAMERA_REV, RevisionDomain.CLOUD_DENSITY_REV,
        RevisionDomain.CLOUD_LIGHT_REV, RevisionDomain.LIGHT_REV,
        RevisionDomain.WEATHER_REV);
    public static final DependencyMask CURRENT_VIEW_RESOLVE = DependencyMask.of(
        RevisionDomain.CAMERA_REV, RevisionDomain.LIGHT_REV,
        RevisionDomain.SHADOW_REV, RevisionDomain.ENVIRONMENT_REV);

    /** Derived immutable view of one canonical WorkUnit; it is not a second identity owner. */
    public static final class WorkUnitInput {
        public final long canonicalWorkUnitId;
        public final Consumer consumer;
        public final PhysicalCost sourceCost;
        public final long worldId;
        public final long regionId;
        public final long cellId;
        public final long fieldBlockId;
        public final int sourceHandle;
        public final int fieldHandle;
        public final int sourcePrimitives;
        public final int fieldPrimitives;
        public final long capabilityMask;
        public final String coverageClass;
        public final boolean deformed;
        public final RevisionVector revisions;

        public WorkUnitInput(
                long canonicalWorkUnitId, long worldId, long regionId, long cellId,
                long fieldBlockId, int sourceHandle, int fieldHandle,
                int sourcePrimitives, int fieldPrimitives, long capabilityMask,
                String coverageClass, boolean deformed, RevisionVector revisions) {
            this(canonicalWorkUnitId, worldId, regionId, cellId, fieldBlockId, sourceHandle,
                fieldHandle, sourcePrimitives, fieldPrimitives, capabilityMask, coverageClass,
                deformed, revisions, Consumer.MAIN_VIEW, PhysicalCost.UNKNOWN);
        }
        public WorkUnitInput(long canonicalWorkUnitId, long worldId, long regionId, long cellId,
                long fieldBlockId, int sourceHandle, int fieldHandle, int sourcePrimitives,
                int fieldPrimitives, long capabilityMask, String coverageClass, boolean deformed,
                RevisionVector revisions, Consumer consumer, PhysicalCost sourceCost) {
            if (canonicalWorkUnitId == 0L) {
                throw new IllegalArgumentException("canonical_workunit_id_zero");
            }
            this.canonicalWorkUnitId = canonicalWorkUnitId;
            if (consumer == null || revisions == null) {
                throw new IllegalArgumentException("consumer_or_revisions_missing");
            }
            this.consumer = consumer;
            this.sourceCost = sourceCost == null ? PhysicalCost.UNKNOWN : sourceCost;
            this.worldId = worldId;
            this.regionId = regionId;
            this.cellId = cellId;
            this.fieldBlockId = fieldBlockId;
            this.sourceHandle = sourceHandle;
            this.fieldHandle = fieldHandle;
            this.sourcePrimitives = Math.max(0, sourcePrimitives);
            this.fieldPrimitives = Math.max(0, fieldPrimitives);
            this.capabilityMask = capabilityMask;
            this.coverageClass = coverageClass == null ? "UNKNOWN" : coverageClass;
            this.deformed = deformed;
            this.revisions = revisions;
        }
    }

    /** One immutable evaluator input generation. */
    public static final class InputSnapshot {
        public final long inputGeneration;
        private final WorkUnitInput[] workUnits;

        public InputSnapshot(long inputGeneration, WorkUnitInput[] workUnits) {
            if (inputGeneration <= 0L) throw new IllegalArgumentException("input_generation_zero");
            this.inputGeneration = inputGeneration;
            this.workUnits = workUnits == null ? new WorkUnitInput[0] : workUnits.clone();
            // O(rows), not quadratic identity validation on every render frame.
            HashSet<Long> mainIds = new HashSet<>(), shadowIds = new HashSet<>();
            for (int index = 0; index < this.workUnits.length; index++) {
                WorkUnitInput unit = this.workUnits[index];
                if (unit == null) {
                    throw new IllegalArgumentException("workunit_input_invalid_or_duplicate");
                }
                if (!(unit.consumer == Consumer.MAIN_VIEW ? mainIds : shadowIds)
                        .add(unit.canonicalWorkUnitId)) {
                    throw new IllegalArgumentException("workunit_input_invalid_or_duplicate");
                }
            }
        }

        public int size() { return workUnits.length; }
        public WorkUnitInput get(int index) { return workUnits[index]; }
        public WorkUnitInput[] copyWorkUnits() { return workUnits.clone(); }
    }

    public abstract static class EvaluatorResult {
        public final long inputGeneration;
        public final long canonicalWorkUnitId;
        public final ReasonCode reason;
        public final Consumer consumer;

        EvaluatorResult(long inputGeneration, long canonicalWorkUnitId, ReasonCode reason) {
            this(inputGeneration, canonicalWorkUnitId, reason, Consumer.MAIN_VIEW);
        }
        EvaluatorResult(long inputGeneration, long canonicalWorkUnitId, ReasonCode reason,
                Consumer consumer) {
            this.inputGeneration = inputGeneration;
            this.canonicalWorkUnitId = canonicalWorkUnitId;
            this.reason = reason == null ? ReasonCode.DECISION_GENERATION_INCOMPLETE : reason;
            this.consumer = consumer;
        }
    }

    public static final class SensusEvaluation extends EvaluatorResult {
        public final SensusState state;
        public final long spatialGeneration;
        public final long cameraGeneration;
        public final long proofLifetime;
        public final String proofType;

        public SensusEvaluation(long generation, long id, SensusState state,
                long spatialGeneration, long cameraGeneration, long proofLifetime,
                String proofType, ReasonCode reason) {
            this(generation,id,state,spatialGeneration,cameraGeneration,proofLifetime,
                proofType,reason,Consumer.MAIN_VIEW);
        }
        public SensusEvaluation(long generation,long id,SensusState state,long spatialGeneration,
                long cameraGeneration,long proofLifetime,String proofType,ReasonCode reason,
                Consumer consumer) {
            super(generation, id, reason, consumer);
            this.state = state == null ? SensusState.UNCERTAIN : state;
            this.spatialGeneration = spatialGeneration;
            this.cameraGeneration = cameraGeneration;
            this.proofLifetime = Math.max(0L, proofLifetime);
            this.proofType = proofType == null ? "UNKNOWN" : proofType;
        }
    }

    public static final class FieldCandidate {
        public final FieldState state;
        public final int representationHandle;
        public final int primitiveCost;
        public final DependencyMask dependencies;
        public final RevisionVector capturedRevisions;
        public final ReasonCode reason;
        public final PhysicalCost cost;

        public FieldCandidate(FieldState state, int representationHandle, int primitiveCost,
                DependencyMask dependencies, RevisionVector capturedRevisions,
                ReasonCode reason) {
            this(state,representationHandle,primitiveCost,dependencies,capturedRevisions,
                reason,PhysicalCost.UNKNOWN);
        }
        public FieldCandidate(FieldState state,int representationHandle,int primitiveCost,
                DependencyMask dependencies,RevisionVector capturedRevisions,ReasonCode reason,
                PhysicalCost cost) {
            this.state = state == null ? FieldState.INVALID_SOURCE : state;
            this.representationHandle = representationHandle;
            this.primitiveCost = Math.max(0, primitiveCost);
            this.dependencies = dependencies;
            this.capturedRevisions = capturedRevisions;
            this.reason = reason == null ? ReasonCode.FIELD_REP_UNAVAILABLE : reason;
            this.cost = cost == null ? PhysicalCost.UNKNOWN : cost;
        }
    }

    public static final class FieldEvaluation extends EvaluatorResult {
        private final FieldCandidate[] candidates;

        public FieldEvaluation(long generation, long id, FieldCandidate[] candidates,
                ReasonCode reason) {
            this(generation,id,candidates,reason,Consumer.MAIN_VIEW);
        }
        public FieldEvaluation(long generation,long id,FieldCandidate[] candidates,
                ReasonCode reason,Consumer consumer) {
            super(generation, id, reason, consumer);
            this.candidates = candidates == null ? new FieldCandidate[0] : candidates.clone();
        }

        public FieldCandidate[] copyCandidates() { return candidates.clone(); }
    }

    public static final class TesseraEvaluation extends EvaluatorResult {
        public final TesseraState state;
        public final DependencyMask dependencies;
        public final RevisionVector capturedRevisions;
        public final long resultHandle;
        public final long bytesRead;
        public final long bytesWritten;
        public final PhysicalCost cost;
        public final boolean executorAvailable;
        public final int representedHandle;

        public TesseraEvaluation(long generation, long id, TesseraState state,
                DependencyMask dependencies, RevisionVector capturedRevisions,
                long resultHandle, long bytesRead, long bytesWritten, ReasonCode reason) {
            this(generation,id,state,dependencies,capturedRevisions,resultHandle,bytesRead,
                bytesWritten,reason,Consumer.MAIN_VIEW,PhysicalCost.UNKNOWN,false,0);
        }
        public TesseraEvaluation(long generation,long id,TesseraState state,
                DependencyMask dependencies,RevisionVector capturedRevisions,long resultHandle,
                long bytesRead,long bytesWritten,ReasonCode reason,Consumer consumer,
                PhysicalCost cost,boolean executorAvailable,int representedHandle) {
            super(generation, id, reason, consumer);
            this.state = state == null ? TesseraState.CURRENT : state;
            this.dependencies = dependencies;
            this.capturedRevisions = capturedRevisions;
            this.resultHandle = resultHandle;
            this.bytesRead = Math.max(0L, bytesRead);
            this.bytesWritten = Math.max(0L, bytesWritten);
            this.cost = cost == null ? PhysicalCost.UNKNOWN : cost;
            this.executorAvailable = executorAvailable;
            this.representedHandle = representedHandle;
        }
    }

    /** Evaluator arrays are positional derived views over the same canonical input snapshot. */
    public static final class EvaluationBundle {
        public final long inputGeneration;
        private final SensusEvaluation[] sensus;
        private final FieldEvaluation[] field;
        private final TesseraEvaluation[] tessera;

        public EvaluationBundle(long inputGeneration, SensusEvaluation[] sensus,
                FieldEvaluation[] field, TesseraEvaluation[] tessera) {
            this.inputGeneration = inputGeneration;
            this.sensus = sensus == null ? new SensusEvaluation[0] : sensus.clone();
            this.field = field == null ? new FieldEvaluation[0] : field.clone();
            this.tessera = tessera == null ? new TesseraEvaluation[0] : tessera.clone();
        }

        public int size() { return sensus.length; }
        public SensusEvaluation sensus(int index) { return sensus[index]; }
        public FieldEvaluation field(int index) { return field[index]; }
        public TesseraEvaluation tessera(int index) { return tessera[index]; }

        public boolean matches(InputSnapshot input) {
            if (input == null || inputGeneration != input.inputGeneration
                    || sensus.length != input.size() || field.length != input.size()
                    || tessera.length != input.size()) return false;
            for (int index = 0; index < input.size(); index++) {
                long id = input.get(index).canonicalWorkUnitId;
                if (sensus[index] == null || field[index] == null || tessera[index] == null
                        || sensus[index].inputGeneration != inputGeneration
                        || field[index].inputGeneration != inputGeneration
                        || tessera[index].inputGeneration != inputGeneration
                        || sensus[index].consumer != input.get(index).consumer
                        || field[index].consumer != input.get(index).consumer
                        || tessera[index].consumer != input.get(index).consumer
                        || sensus[index].canonicalWorkUnitId != id
                        || field[index].canonicalWorkUnitId != id
                        || tessera[index].canonicalWorkUnitId != id) return false;
            }
            return true;
        }
    }

    /** Complete immutable decision for one canonical id. */
    public static final class WorkUnitDecision {
        public final long canonicalWorkUnitId;
        public final Consumer consumer;
        public final long resultHandle;
        public final Admission admission;
        public final Representation representation;
        public final Reuse reuse;
        public final UpdateMode updateMode;
        public final int selectedHandle;
        public final int sourcePrimitives;
        public final int selectedPrimitives;
        public final ReasonCode reason;

        public WorkUnitDecision(long id, Admission admission, Representation representation,
                Reuse reuse, UpdateMode updateMode, int selectedHandle,
                int sourcePrimitives, int selectedPrimitives, ReasonCode reason) {
            this(id,admission,representation,reuse,updateMode,selectedHandle,sourcePrimitives,
                selectedPrimitives,reason,Consumer.MAIN_VIEW,0);
        }
        public WorkUnitDecision(long id,Admission admission,Representation representation,
                Reuse reuse,UpdateMode updateMode,int selectedHandle,int sourcePrimitives,
                int selectedPrimitives,ReasonCode reason,Consumer consumer,long resultHandle) {
            this.canonicalWorkUnitId = id;
            this.consumer = consumer;
            this.resultHandle = resultHandle;
            this.admission = admission;
            this.representation = representation;
            this.reuse = reuse;
            this.updateMode = updateMode;
            this.selectedHandle = selectedHandle;
            this.sourcePrimitives = Math.max(0, sourcePrimitives);
            this.selectedPrimitives = Math.max(0, selectedPrimitives);
            this.reason = reason == null ? ReasonCode.DECISION_GENERATION_INCOMPLETE : reason;
        }

        public boolean dualPath() {
            return representation == Representation.FIELD && selectedHandle == 0;
        }
    }

    /** Created and atomically published only by SolumSensusConductor. */
    public static final class DecisionGeneration {
        public final long requestedGeneration;
        public final long publishedGeneration;
        public final RequestedMode requestedMode;
        public final RequestedMode actualMode;
        public final boolean healthy;
        public final ReasonCode fallbackReason;
        private final WorkUnitDecision[] decisions;

        public DecisionGeneration(long requestedGeneration, long publishedGeneration,
                RequestedMode requestedMode, RequestedMode actualMode, boolean healthy,
                ReasonCode fallbackReason, WorkUnitDecision[] decisions) {
            this.requestedGeneration = requestedGeneration;
            this.publishedGeneration = publishedGeneration;
            this.requestedMode = requestedMode;
            this.actualMode = actualMode;
            this.healthy = healthy;
            this.fallbackReason = fallbackReason == null ? ReasonCode.NONE : fallbackReason;
            this.decisions = decisions == null ? new WorkUnitDecision[0] : decisions.clone();
        }

        public int size() { return decisions.length; }
        public WorkUnitDecision get(int index) { return decisions[index]; }
        public WorkUnitDecision[] copyDecisions() { return decisions.clone(); }
    }
}
