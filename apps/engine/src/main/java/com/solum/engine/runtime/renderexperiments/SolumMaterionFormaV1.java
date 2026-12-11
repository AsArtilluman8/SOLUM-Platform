package com.solum.engine.runtime.renderexperiments;

import java.util.ArrayList;
import java.util.Collections;
import java.util.Comparator;
import java.util.List;
import java.util.Locale;

/**
 * Minimal renderer-independent material truth and exact alternative contract.
 *
 * <p>Materion describes source capability and cost evidence. Forma describes one locally valid
 * way of presenting exactly the same material truth. It does not select geometry and it always
 * retains SOURCE as the fail-visible fallback.</p>
 */
public final class SolumMaterionFormaV1 {
    public static final String SCHEMA = "solum.materion_forma/v1";

    public enum CoverageClass {
        OPAQUE_SOLID,
        THIN_CUTOUT,
        TRUE_TRANSLUCENT,
        VOLUME_COVERAGE
    }

    public enum Confidence { EXACT, BOUNDED, UNKNOWN }
    public enum CandidateKind { EXACT, PERCEPTUAL }

    public static final class CostVector {
        public final long triangles;
        public final float projectedCoverageProxy;
        public final float overlapProxy;
        public final int sourceTextureSamples;
        public final int compiledImageSamples;
        public final int compiledInstructionCount;
        public final int materialInstanceCount;
        public final long residentBytes;
        public final Confidence residentBytesConfidence;

        public CostVector(
                long triangles, float projectedCoverageProxy, float overlapProxy,
                int sourceTextureSamples, int compiledImageSamples,
                int compiledInstructionCount, int materialInstanceCount,
                long residentBytes, Confidence residentBytesConfidence) {
            if (triangles < 0L || !nonNegativeFinite(projectedCoverageProxy)
                    || !nonNegativeFinite(overlapProxy) || sourceTextureSamples < 0
                    || compiledImageSamples < 0 || compiledInstructionCount < 0
                    || materialInstanceCount < 0 || residentBytes < 0L
                    || residentBytesConfidence == null) {
                throw new IllegalArgumentException("materion_cost_vector_invalid");
            }
            this.triangles = triangles;
            this.projectedCoverageProxy = projectedCoverageProxy;
            this.overlapProxy = overlapProxy;
            this.sourceTextureSamples = sourceTextureSamples;
            this.compiledImageSamples = compiledImageSamples;
            this.compiledInstructionCount = compiledInstructionCount;
            this.materialInstanceCount = materialInstanceCount;
            this.residentBytes = residentBytes;
            this.residentBytesConfidence = residentBytesConfidence;
        }
    }

    public static final class ErrorVector {
        public final float visual;
        public final float silhouette;
        public final float coverage;
        public final float motion;

        public ErrorVector(float visual, float silhouette, float coverage, float motion) {
            if (!nonNegativeFinite(visual) || !nonNegativeFinite(silhouette)
                    || !nonNegativeFinite(coverage) || !nonNegativeFinite(motion)) {
                throw new IllegalArgumentException("forma_error_vector_invalid");
            }
            this.visual = visual;
            this.silhouette = silhouette;
            this.coverage = coverage;
            this.motion = motion;
        }

        public boolean exact() {
            return bits(visual) == bits(0.0f) && bits(silhouette) == bits(0.0f)
                && bits(coverage) == bits(0.0f) && bits(motion) == bits(0.0f);
        }
    }

    public static final class MaterialTruth {
        public final String materialId;
        public final String sourceFamily;
        public final String shaderFamily;
        public final String materialPackage;
        public final long capabilityMask;
        public final CoverageClass coverageClass;
        public final boolean twoSidedRequired;
        public final String constantFingerprint;
        public final String textureSetFingerprint;
        public final CostVector cost;
        public final Confidence sourceConfidence;

        public MaterialTruth(
                String materialId, String sourceFamily, String shaderFamily,
                String materialPackage, long capabilityMask, CoverageClass coverageClass,
                boolean twoSidedRequired, String constantFingerprint,
                String textureSetFingerprint, CostVector cost,
                Confidence sourceConfidence) {
            if (empty(materialId) || empty(sourceFamily) || empty(shaderFamily)
                    || empty(materialPackage) || capabilityMask == 0L
                    || coverageClass == null || empty(constantFingerprint)
                    || empty(textureSetFingerprint) || cost == null
                    || sourceConfidence == null) {
                throw new IllegalArgumentException("materion_material_truth_invalid");
            }
            this.materialId = materialId;
            this.sourceFamily = sourceFamily;
            this.shaderFamily = shaderFamily;
            this.materialPackage = materialPackage;
            this.capabilityMask = capabilityMask;
            this.coverageClass = coverageClass;
            this.twoSidedRequired = twoSidedRequired;
            this.constantFingerprint = constantFingerprint;
            this.textureSetFingerprint = textureSetFingerprint;
            this.cost = cost;
            this.sourceConfidence = sourceConfidence;
        }
    }

    public static final class Candidate {
        public final String candidateId;
        public final String sourceMaterialId;
        public final CandidateKind kind;
        public final long requiredCapabilityMask;
        public final CoverageClass coverageClass;
        public final boolean twoSidedRequired;
        public final String constantFingerprint;
        public final String textureSetFingerprint;
        public final String validityDomain;
        public final ErrorVector error;
        public final CostVector cost;
        public final String fallback;

        public Candidate(
                String candidateId, String sourceMaterialId, CandidateKind kind,
                long requiredCapabilityMask, CoverageClass coverageClass,
                boolean twoSidedRequired, String constantFingerprint,
                String textureSetFingerprint, String validityDomain,
                ErrorVector error, CostVector cost) {
            if (empty(candidateId) || empty(sourceMaterialId) || kind == null
                    || requiredCapabilityMask == 0L || coverageClass == null
                    || empty(constantFingerprint) || empty(textureSetFingerprint)
                    || empty(validityDomain) || error == null || cost == null) {
                throw new IllegalArgumentException("forma_candidate_invalid");
            }
            if (kind == CandidateKind.EXACT && !error.exact()) {
                throw new IllegalArgumentException("forma_exact_candidate_has_error");
            }
            this.candidateId = candidateId;
            this.sourceMaterialId = sourceMaterialId;
            this.kind = kind;
            this.requiredCapabilityMask = requiredCapabilityMask;
            this.coverageClass = coverageClass;
            this.twoSidedRequired = twoSidedRequired;
            this.constantFingerprint = constantFingerprint;
            this.textureSetFingerprint = textureSetFingerprint;
            this.validityDomain = validityDomain;
            this.error = error;
            this.cost = cost;
            this.fallback = "SOURCE";
        }

        public String validityFailure(MaterialTruth source) {
            if (source == null) return "SOURCE_TRUTH_MISSING";
            if (!sourceMaterialId.equals(source.materialId)) return "SOURCE_MATERIAL_ID";
            if ((source.capabilityMask & requiredCapabilityMask) != requiredCapabilityMask) {
                return "CAPABILITY_MASK";
            }
            if (coverageClass != source.coverageClass) return "COVERAGE_CLASS";
            if (twoSidedRequired != source.twoSidedRequired) return "TWO_SIDED";
            if (!constantFingerprint.equals(source.constantFingerprint)) {
                return "CONSTANT_FINGERPRINT";
            }
            if (!textureSetFingerprint.equals(source.textureSetFingerprint)) {
                return "TEXTURE_SET_FINGERPRINT";
            }
            return "NONE";
        }
    }

    public static final class Analysis {
        public final List<MaterialTruth> materials;
        public final List<Candidate> candidates;
        public final String targetMaterialId;
        public final boolean healthy;
        public final String failureReason;
        public final long deterministicHash;

        private Analysis(
                List<MaterialTruth> materials, List<Candidate> candidates,
                String targetMaterialId, boolean healthy, String failureReason,
                long deterministicHash) {
            this.materials = Collections.unmodifiableList(materials);
            this.candidates = Collections.unmodifiableList(candidates);
            this.targetMaterialId = targetMaterialId;
            this.healthy = healthy;
            this.failureReason = failureReason;
            this.deterministicHash = deterministicHash;
        }

        public MaterialTruth target() {
            for (MaterialTruth material : materials) {
                if (material.materialId.equals(targetMaterialId)) return material;
            }
            return null;
        }

        public Candidate candidate(String id) {
            for (Candidate candidate : candidates) {
                if (candidate.candidateId.equals(id)) return candidate;
            }
            return null;
        }
    }

    public static final class Admission {
        public final boolean requested;
        public final boolean admitted;
        public final String candidateId;
        public final String reason;

        private Admission(boolean requested, boolean admitted, String candidateId,
                String reason) {
            this.requested = requested;
            this.admitted = admitted;
            this.candidateId = safe(candidateId);
            this.reason = safe(reason);
        }
    }

    public static final class RuntimeReadback {
        public final boolean requested;
        public final boolean actual;
        public final boolean effective;
        public final boolean healthy;
        public final String candidateId;
        public final String targetMaterialId;
        public final int analyzedMaterials;
        public final int candidateCount;
        public final int preparedRecords;
        public final int effectiveRecords;
        public final int fallbackRecords;
        public final int sourceMaterialInstances;
        public final int candidateMaterialInstances;
        public final String fallbackReason;
        public final long analysisHash;

        public RuntimeReadback(
                boolean requested, boolean actual, boolean effective, boolean healthy,
                String candidateId, String targetMaterialId, int analyzedMaterials,
                int candidateCount, int preparedRecords, int effectiveRecords,
                int fallbackRecords, int sourceMaterialInstances,
                int candidateMaterialInstances, String fallbackReason,
                long analysisHash) {
            this.requested = requested;
            this.actual = actual;
            this.effective = effective;
            this.healthy = healthy;
            this.candidateId = safe(candidateId);
            this.targetMaterialId = safe(targetMaterialId);
            this.analyzedMaterials = Math.max(0, analyzedMaterials);
            this.candidateCount = Math.max(0, candidateCount);
            this.preparedRecords = Math.max(0, preparedRecords);
            this.effectiveRecords = Math.max(0, effectiveRecords);
            this.fallbackRecords = Math.max(0, fallbackRecords);
            this.sourceMaterialInstances = Math.max(0, sourceMaterialInstances);
            this.candidateMaterialInstances = Math.max(0, candidateMaterialInstances);
            this.fallbackReason = safe(fallbackReason);
            this.analysisHash = analysisHash;
        }

        public static RuntimeReadback idle() {
            return new RuntimeReadback(false, false, false, true,
                "SOURCE", "NONE", 0, 0, 0, 0, 0, 0, 0, "NONE", 0L);
        }

        public String toJson() {
            return String.format(Locale.US,
                "{\"schema\":\"%s\",\"requested\":%s,\"actual\":%s,"
                    + "\"effective\":%s,\"healthy\":%s,\"candidateId\":\"%s\","
                    + "\"targetMaterialId\":\"%s\",\"analyzedMaterials\":%d,"
                    + "\"candidateCount\":%d,\"preparedRecords\":%d,"
                    + "\"effectiveRecords\":%d,\"fallbackRecords\":%d,"
                    + "\"sourceMaterialInstances\":%d,"
                    + "\"candidateMaterialInstances\":%d,"
                    + "\"fallbackReason\":\"%s\",\"analysisHash\":\"%016x\","
                    + "\"sourceFallbackAvailable\":true}",
                SCHEMA, requested, actual, effective, healthy, escape(candidateId),
                escape(targetMaterialId), analyzedMaterials, candidateCount,
                preparedRecords, effectiveRecords, fallbackRecords,
                sourceMaterialInstances, candidateMaterialInstances,
                escape(fallbackReason), analysisHash);
        }
    }

    public static Analysis analyze(
            List<MaterialTruth> inputMaterials, List<Candidate> inputCandidates,
            String targetMaterialId) {
        List<MaterialTruth> materials = inputMaterials == null
            ? new ArrayList<>() : new ArrayList<>(inputMaterials);
        List<Candidate> candidates = inputCandidates == null
            ? new ArrayList<>() : new ArrayList<>(inputCandidates);
        materials.sort(Comparator.comparing(value -> value.materialId));
        candidates.sort(Comparator.comparing(value -> value.candidateId));
        long hash = 0xcbf29ce484222325L;
        for (MaterialTruth value : materials) {
            hash = mix(hash, value.materialId);
            hash = mix(hash, value.materialPackage);
            hash = mix(hash, value.constantFingerprint);
            hash = mix(hash, value.textureSetFingerprint);
        }
        String failure = "NONE";
        MaterialTruth target = null;
        for (MaterialTruth value : materials) {
            if (value.materialId.equals(targetMaterialId)) target = value;
        }
        if (target == null) failure = "TARGET_MATERIAL_MISSING";
        for (Candidate candidate : candidates) {
            hash = mix(hash, candidate.candidateId);
            String validity = candidate.validityFailure(target);
            if (!"NONE".equals(validity)) failure = "CANDIDATE_" + validity;
        }
        return new Analysis(materials, candidates, safe(targetMaterialId),
            "NONE".equals(failure), failure, hash);
    }

    public static Admission admit(
            boolean requested, boolean conductorActual, Analysis analysis,
            String candidateId, int preparedRecords) {
        if (!requested) return new Admission(false, false, "SOURCE", "NONE");
        if (!conductorActual) {
            return new Admission(true, false, candidateId, "CONDUCTOR_NOT_ACTUAL");
        }
        if (analysis == null || !analysis.healthy) {
            return new Admission(true, false, candidateId,
                analysis == null ? "ANALYSIS_MISSING" : analysis.failureReason);
        }
        Candidate candidate = analysis.candidate(candidateId);
        if (candidate == null) {
            return new Admission(true, false, candidateId, "CANDIDATE_MISSING");
        }
        String validity = candidate.validityFailure(analysis.target());
        if (!"NONE".equals(validity)) {
            return new Admission(true, false, candidateId, validity);
        }
        if (preparedRecords <= 0) {
            return new Admission(true, false, candidateId, "NO_PREPARED_RECORDS");
        }
        return new Admission(true, true, candidateId, "NONE");
    }

    private SolumMaterionFormaV1() { }

    private static long mix(long hash, String value) {
        if (value == null) return (hash ^ 0xffL) * 0x100000001b3L;
        for (int i = 0; i < value.length(); i++) {
            hash = (hash ^ value.charAt(i)) * 0x100000001b3L;
        }
        return hash;
    }

    private static int bits(float value) { return Float.floatToIntBits(value); }
    private static boolean empty(String value) { return value == null || value.isEmpty(); }
    private static boolean nonNegativeFinite(float value) {
        return Float.isFinite(value) && value >= 0.0f;
    }
    private static String safe(String value) {
        return value == null || value.isEmpty() ? "UNKNOWN" : value;
    }
    private static String escape(String value) {
        return safe(value).replace("\\", "\\\\").replace("\"", "\\\"");
    }
}
