package com.solum.engine.runtime.renderexperiments;

import com.solum.engine.runtime.scenexus.SolumScenexusSceneV1;

import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.util.ArrayList;
import java.util.Collections;
import java.util.HashSet;
import java.util.List;
import java.util.Locale;
import java.util.Set;

/** One-time Scenexus prepared-truth bridge into the existing Sensus selector input. */
public final class SolumScenexusSensusAdapter {
    private static final int SUPPORT_UNSUPPORTED = 3;

    public static final class Result {
        public final boolean providerReady;
        public final String loadState;
        public final String loadDetail;
        public final int schemaMajor;
        public final int schemaMinor;
        public final long packageGeneration;
        public final String packageBuildId;
        public final String packageRootSha256;
        public final String inventoryFingerprint;
        public final long mappedPackageBytes;
        public final int providerLoadCount;
        public final int authorityBuildCount;
        public final int totalRecords;
        public final int vegetationRecords;
        public final int nonVegetationRecords;
        public final int authorityRecords;
        public final int nonVegetationAuthorityRecords;
        public final int alternateEligibleRecords;
        public final int sourceOnlyRecords;
        public final int nonVegetationOptimizedRecords;
        public final int localFallbackRecords;
        public final int parityExpected;
        public final int parityMatched;
        public final long parityHash;
        public final String mismatchDetail;
        public final boolean healthy;
        public final List<SolumMeadowProjectedErrorSelector.Group> authoritativeGroups;

        Result(
                boolean providerReady, String loadState, String loadDetail,
                SolumScenexusSceneV1.Summary summary, String packageBuildId,
                String packageRootSha256, long mappedPackageBytes, int providerLoadCount,
                int authorityRecords, int nonVegetationAuthorityRecords,
                int nonVegetationOptimizedRecords, int localFallbackRecords,
                int parityExpected, int parityMatched, long parityHash,
                String mismatchDetail,
                List<SolumMeadowProjectedErrorSelector.Group> authoritativeGroups) {
            this.providerReady = providerReady;
            this.loadState = safe(loadState);
            this.loadDetail = safe(loadDetail);
            this.schemaMajor = summary == null ? 0 : summary.schemaMajor;
            this.schemaMinor = summary == null ? 0 : summary.schemaMinor;
            this.packageGeneration = summary == null ? 0L : summary.packageGeneration;
            this.packageBuildId = safe(packageBuildId);
            this.packageRootSha256 = safe(packageRootSha256);
            this.inventoryFingerprint = summary == null
                ? "UNKNOWN" : safe(summary.inventoryFingerprint);
            this.mappedPackageBytes = Math.max(0L, mappedPackageBytes);
            this.providerLoadCount = Math.max(0, providerLoadCount);
            this.authorityBuildCount = providerReady ? 1 : 0;
            this.totalRecords = summary == null ? 0 : summary.recordCount;
            this.vegetationRecords = summary == null
                ? 0 : summary.vegetationRecordCount;
            this.nonVegetationRecords = summary == null
                ? 0 : summary.nonVegetationRecordCount;
            this.authorityRecords = Math.max(0, authorityRecords);
            this.nonVegetationAuthorityRecords = Math.max(
                0, nonVegetationAuthorityRecords);
            this.alternateEligibleRecords = summary == null
                ? 0 : summary.alternateCapableCount;
            this.sourceOnlyRecords = summary == null ? 0 : summary.sourceOnlyCount;
            this.nonVegetationOptimizedRecords = Math.max(
                0, nonVegetationOptimizedRecords);
            this.localFallbackRecords = Math.max(0, localFallbackRecords);
            this.parityExpected = Math.max(0, parityExpected);
            this.parityMatched = Math.max(0, parityMatched);
            this.parityHash = parityHash;
            this.mismatchDetail = safe(mismatchDetail);
            this.authoritativeGroups = Collections.unmodifiableList(
                new ArrayList<>(authoritativeGroups));
            this.healthy = providerReady && summary != null && summary.healthy
                && authorityRecords == summary.recordCount
                && parityMatched == parityExpected && localFallbackRecords == 0;
        }

        public boolean activationReady() {
            return providerReady && totalRecords > 0
                && authorityRecords == totalRecords
                && authoritativeGroups.size() == parityExpected;
        }

        public String parityStatus() {
            return parityMatched == parityExpected ? "PASS" : "FAIL";
        }

        public String parityHashHex() {
            return String.format(Locale.US, "%016x", parityHash);
        }
    }

    public static Result build(
            SolumScenexusSceneV1 scene,
            List<SolumMeadowProjectedErrorSelector.Group> existingGroups,
            String packageBuildId, String packageRootSha256,
            long mappedPackageBytes, int providerLoadCount,
            String loadState, String loadDetail) {
        if (scene == null || existingGroups == null) {
            return new Result(
                false, loadState, loadDetail, null, packageBuildId,
                packageRootSha256, mappedPackageBytes, providerLoadCount,
                0, 0, 0, 0, 0, 0, 0L, "SCENE_OR_GROUPS_MISSING",
                Collections.emptyList());
        }
        SolumScenexusSceneV1.Summary summary = scene.summary();
        long expectedGeneration = scene.generation() & 0xffffffffL;
        Set<Long> fallbackIds = new HashSet<>();
        int authorityRecords = 0;
        int nonVegetationAuthority = 0;
        for (int index = 0; index < scene.recordCount(); index++) {
            SolumScenexusSceneV1.RecordView record = scene.record(index);
            authorityRecords++;
            if ((record.flags() & SolumScenexusSceneV1.FLAG_NON_VEGETATION) != 0) {
                nonVegetationAuthority++;
            }
            if (record.validityGeneration() != expectedGeneration) {
                fallbackIds.add(record.stableId());
            }
        }

        List<SolumMeadowProjectedErrorSelector.Group> authoritative =
            new ArrayList<>(existingGroups.size());
        int matched = 0;
        long parityHash = 0xcbf29ce484222325L;
        StringBuilder mismatch = new StringBuilder();
        for (int index = 0; index < existingGroups.size(); index++) {
            SolumMeadowProjectedErrorSelector.Group existing = existingGroups.get(index);
            long stableId;
            SolumScenexusSceneV1.RecordView record = null;
            String failure = null;
            try {
                stableId = stableId(semanticKey(existing));
                record = scene.recordByStableId(stableId);
                if (record == null) failure = "MISSING_RECORD";
                else failure = parityFailure(record, existing, expectedGeneration);
            } catch (Throwable error) {
                stableId = 0L;
                failure = "ADAPTER_" + error.getClass().getSimpleName();
            }
            if (failure == null) {
                authoritative.add(fromRecord(record, existing));
                matched++;
            } else {
                authoritative.add(sourceFallback(existing));
                fallbackIds.add(stableId);
                if (mismatch.length() < 768) {
                    if (mismatch.length() > 0) mismatch.append(';');
                    mismatch.append(existing.id).append('=').append(failure);
                }
            }
            parityHash = mix(parityHash, stableId);
            parityHash = mix(parityHash, failure == null ? 1L : 0L);
        }
        return new Result(
            true, loadState, loadDetail, summary, packageBuildId,
            packageRootSha256, mappedPackageBytes, providerLoadCount,
            authorityRecords, nonVegetationAuthority, 0, fallbackIds.size(),
            existingGroups.size(), matched, parityHash,
            mismatch.length() == 0 ? "none" : mismatch.toString(), authoritative);
    }

    private static String parityFailure(
            SolumScenexusSceneV1.RecordView record,
            SolumMeadowProjectedErrorSelector.Group group,
            long expectedGeneration) {
        if (!record.alternateCapable()
                || (record.flags() & SolumScenexusSceneV1.FLAG_VEGETATION) == 0) {
            return "NOT_ALTERNATE_VEGETATION";
        }
        if (record.validityGeneration() != expectedGeneration) return "STALE_RECORD";
        if (record.sourceInstanceCount() != group.logicalInstances
                || record.sourcePrimitivesPerInstance()
                    != group.sourceTrianglesPerInstance
                || record.sourcePrimitiveCount()
                    != (long)group.logicalInstances * group.sourceTrianglesPerInstance) {
            return "SOURCE_COST";
        }
        if (!near(record.centerX(), group.centerX)
                || !near(record.centerY(), group.centerY)
                || !near(record.centerZ(), group.centerZ)
                || !near(record.extentX(), group.halfExtentX)
                || !near(record.extentY(), group.halfExtentY)
                || !near(record.extentZ(), group.halfExtentZ)) {
            return "WORLD_BOUNDS_NOT_EQUIVALENT";
        }
        // Local mesh bounds are diagnostic/source-pivot metadata, not selector inputs.  The
        // cooker rounds a double midpoint directly to f32 while the old Java path can perform
        // one intermediate f32 rounding.  Accept only sub-micro-metre ULP equivalence here.
        if (!near(record.localCenterX(), group.localCenterX)
                || !near(record.localCenterY(), group.localCenterY)
                || !near(record.localCenterZ(), group.localCenterZ)
                || !near(record.localExtentX(), group.localHalfExtentX)
                || !near(record.localExtentY(), group.localHalfExtentY)
                || !near(record.localExtentZ(), group.localHalfExtentZ)) {
            return "LOCAL_BOUNDS_NOT_EQUIVALENT";
        }
        if (!same(record.sourceBoundingRadiusMeters(), group.sourceRadiusMeters)
                || !same(record.maximumUniformScale(), group.maximumUniformScale)
                || !same(record.importanceScale(), group.importanceScale)
                || !same(record.enterErrorPixels(), group.enterErrorPixels)
                || !same(record.exitErrorPixels(), group.exitErrorPixels)
                || !same(record.enterFootprintPixels(), group.enterFootprintPixels)
                || !same(record.exitFootprintPixels(), group.exitFootprintPixels)
                || !same(record.interactionPromotionRadiusMeters(),
                    group.interactionPromotionMeters)) {
            return "POLICY_INPUT";
        }
        if (record.representationCount() != group.candidates.length + 1) {
            return "REPRESENTATION_COUNT";
        }
        for (int index = 0; index < group.candidates.length; index++) {
            SolumScenexusSceneV1.RepresentationView prepared =
                record.representation(index + 1);
            SolumMeadowProjectedErrorSelector.Candidate current = group.candidates[index];
            if (prepared.validityGeneration() != expectedGeneration
                    || prepared.trianglesPerInstance() != current.trianglesPerInstance
                    || current.metadata != null
                        && (!same(prepared.maximumObjectSpaceErrorMeters(),
                                current.metadata.maximumObjectSpaceErrorMeters)
                            || !same(prepared.maximumCoverageErrorMeters(),
                                current.metadata.maximumCoverageErrorMeters)
                            || !same(prepared.coverageCostRatio(),
                                current.metadata.coverageCostRatio)
                            || !same(prepared.overlapCostRatio(),
                                current.metadata.overlapCostRatio))) {
                return "REPRESENTATION_" + index;
            }
        }
        return null;
    }

    private static SolumMeadowProjectedErrorSelector.Group fromRecord(
            SolumScenexusSceneV1.RecordView record,
            SolumMeadowProjectedErrorSelector.Group identity) {
        SolumMeadowProjectedErrorSelector.Candidate[] candidates =
            new SolumMeadowProjectedErrorSelector.Candidate[identity.candidates.length];
        for (int index = 0; index < candidates.length; index++) {
            SolumScenexusSceneV1.RepresentationView prepared =
                record.representation(index + 1);
            boolean eligible = (prepared.flags()
                    & SolumScenexusSceneV1.REP_FLAG_RUNTIME_ELIGIBLE) != 0
                && prepared.lightingSupport() != SUPPORT_UNSUPPORTED
                && prepared.shadowSupport() != SUPPORT_UNSUPPORTED
                && prepared.windSupport() != SUPPORT_UNSUPPORTED
                && prepared.interactionSupport() != SUPPORT_UNSUPPORTED;
            candidates[index] = new SolumMeadowProjectedErrorSelector.Candidate(
                identity.candidates[index].representation,
                exactInt(prepared.trianglesPerInstance()),
                prepared.maximumObjectSpaceErrorMeters(),
                prepared.maximumCoverageErrorMeters(),
                prepared.coverageCostRatio(), prepared.overlapCostRatio(), eligible);
        }
        return groupFrom(record, identity, candidates);
    }

    private static SolumMeadowProjectedErrorSelector.Group sourceFallback(
            SolumMeadowProjectedErrorSelector.Group source) {
        SolumMeadowProjectedErrorSelector.Candidate[] candidates =
            new SolumMeadowProjectedErrorSelector.Candidate[source.candidates.length];
        for (int index = 0; index < candidates.length; index++) {
            SolumMeadowProjectedErrorSelector.Candidate current = source.candidates[index];
            float objectError = current.metadata == null
                ? current.maximumErrorMeters : current.metadata.maximumObjectSpaceErrorMeters;
            float coverageError = current.metadata == null
                ? current.maximumErrorMeters : current.metadata.maximumCoverageErrorMeters;
            float coverageCost = current.metadata == null
                ? 1.0f : current.metadata.coverageCostRatio;
            float overlapCost = current.metadata == null
                ? 1.0f : current.metadata.overlapCostRatio;
            candidates[index] = new SolumMeadowProjectedErrorSelector.Candidate(
                current.representation, current.trianglesPerInstance,
                objectError, coverageError, coverageCost, overlapCost, false);
        }
        return new SolumMeadowProjectedErrorSelector.Group(
            source.id, source.family, source.flower, source.logicalInstances,
            source.sourceTrianglesPerInstance, candidates,
            source.centerX, source.centerY, source.centerZ,
            source.halfExtentX, source.halfExtentY, source.halfExtentZ,
            source.sourceRadiusMeters, source.maximumUniformScale,
            source.importanceScale, source.enterErrorPixels, source.exitErrorPixels,
            source.enterFootprintPixels, source.exitFootprintPixels,
            source.interactionPromotionMeters,
            source.localCenterX, source.localCenterY, source.localCenterZ,
            source.localHalfExtentX, source.localHalfExtentY, source.localHalfExtentZ);
    }

    private static SolumMeadowProjectedErrorSelector.Group groupFrom(
            SolumScenexusSceneV1.RecordView record,
            SolumMeadowProjectedErrorSelector.Group identity,
            SolumMeadowProjectedErrorSelector.Candidate[] candidates) {
        return new SolumMeadowProjectedErrorSelector.Group(
            identity.id, identity.family, identity.flower,
            exactInt(record.sourceInstanceCount()),
            exactInt(record.sourcePrimitivesPerInstance()), candidates,
            record.centerX(), record.centerY(), record.centerZ(),
            record.extentX(), record.extentY(), record.extentZ(),
            record.sourceBoundingRadiusMeters(), record.maximumUniformScale(),
            record.importanceScale(), record.enterErrorPixels(),
            record.exitErrorPixels(), record.enterFootprintPixels(),
            record.exitFootprintPixels(), record.interactionPromotionRadiusMeters(),
            record.localCenterX(), record.localCenterY(), record.localCenterZ(),
            record.localExtentX(), record.localExtentY(), record.localExtentZ());
    }

    private static String semanticKey(SolumMeadowProjectedErrorSelector.Group group) {
        String prefix = group.family + "_";
        if (!group.id.startsWith(prefix)) {
            throw new IllegalArgumentException("group_key_prefix_" + group.id);
        }
        String suffix = group.id.substring(prefix.length());
        int split = suffix.lastIndexOf('_');
        if (split <= 0 || split >= suffix.length() - 1) {
            throw new IllegalArgumentException("group_key_suffix_" + group.id);
        }
        return "solum:scenexus:v1:vegetation:"
            + (group.flower ? "flower:" : "grass:") + group.family + ":"
            + suffix.substring(0, split) + ":" + suffix.substring(split + 1);
    }

    private static long stableId(String semanticKey) throws Exception {
        byte[] digest = MessageDigest.getInstance("SHA-256").digest(
            semanticKey.getBytes(StandardCharsets.UTF_8));
        long value = 0L;
        for (int index = 0; index < 8; index++) {
            value |= (long)(digest[index] & 0xff) << (index * 8);
        }
        return value == 0L ? 1L : value;
    }

    private static int exactInt(long value) {
        if (value <= 0L || value > Integer.MAX_VALUE) {
            throw new IllegalArgumentException("prepared_integer_range_" + value);
        }
        return (int)value;
    }

    private static boolean same(float left, float right) {
        return Float.floatToIntBits(left) == Float.floatToIntBits(right);
    }

    private static boolean near(float left, float right) {
        return Float.isFinite(left) && Float.isFinite(right)
            && Math.abs(left - right) <= 1.0e-6f;
    }

    private static long mix(long hash, long value) {
        hash ^= value;
        return hash * 0x100000001b3L;
    }

    private static String safe(String value) {
        if (value == null || value.isEmpty()) return "UNKNOWN";
        return value.replace("\\", "/").replace("\"", "'");
    }

    private SolumScenexusSensusAdapter() { }
}
