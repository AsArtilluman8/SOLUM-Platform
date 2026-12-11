package com.solum.engine.render.field;

import com.google.android.filament.Box;

/**
 * Canonical identity shared by Field, Sensus, Tessera, Conductor and Cardinal.
 *
 * <p>A WorkUnit owns semantic identity and representation handles, never a second policy.
 * Unsupported data remains a local SOURCE handle. Mutable frame evidence is kept on the same
 * record so execution counters cannot be joined through asset names or parallel registries.</p>
 */
public final class SolumCanonicalWorkUnitV1 {
    public static final String SCHEMA = "solum.canonical_work_unit/v1";
    public static final String TYPED_REVISION_SCHEMA = "solum.workunit_typed_revisions/v1";

    public enum Domain {
        VEGETATION,
        STATIC_OPAQUE,
        SKINNED_DEFORMED,
        MIXED_PRIMITIVE_FIELD,
        MIXED_PRIMITIVE_SOURCE,
        SOURCE_ONLY
    }

    public enum Necessity { NEEDED, NOT_NEEDED, UNCERTAIN }
    public enum Representation { SOURCE, FIELD, NONE }
    public enum TesseraResult { CURRENT, REUSE }

    /**
     * Existing runtime owner for the three immutable-representation dependency domains.
     * Implementations must return their live monotonic revisions; zero deliberately remains
     * UNKNOWN and therefore cannot certify a Field candidate.
     */
    public interface RevisionAuthority {
        long geometryRevision();
        long materialRevision();
        long resourceRevision();
    }

    public final long stableId;
    public final Domain domain;
    public final int sourceEntity;
    public final int fieldEntity;
    public final int sourcePrimitiveCount;
    public final int fieldPrimitiveCount;
    public final boolean skinnedOrDeformed;
    public final boolean primitivePartitioned;
    public final String coverageClass;
    public final String capabilityReason;
    public final long packageGeneration;

    // Optional hierarchy truth. Zero is UNKNOWN and therefore cannot certify parent skip/reuse.
    public long worldId;
    public long regionId;
    public long cellId;
    public long fieldBlockId;
    public long capabilityMask;

    private final float[] center = new float[3];
    private final float[] extent = new float[3];

    public Necessity necessity = Necessity.UNCERTAIN;
    public Representation representation = Representation.SOURCE;
    public TesseraResult tesseraResult = TesseraResult.CURRENT;
    public String decisionReason = "not_evaluated";
    public long transformRevision;
    public long poseRevision;
    public long materialRevision;
    public long resourceRevision;
    public long worldRevision;
    public long geometryRevision;
    public long lightRevision;
    public long shadowRevision;
    public long environmentRevision;
    public long weatherRevision;
    public long cloudDensityRevision;
    public long cloudLightRevision;
    public long cameraRevision;
    private long worldTransformFingerprint = Long.MIN_VALUE;
    private RevisionAuthority revisionAuthority;

    public SolumCanonicalWorkUnitV1(
            long stableId,
            Domain domain,
            int sourceEntity,
            int fieldEntity,
            int sourcePrimitiveCount,
            int fieldPrimitiveCount,
            boolean skinnedOrDeformed,
            boolean primitivePartitioned,
            String coverageClass,
            String capabilityReason,
            long packageGeneration,
            Box worldBounds) {
        if (stableId == 0L) throw new IllegalArgumentException("work_unit_id_zero");
        this.stableId = stableId;
        this.domain = domain == null ? Domain.SOURCE_ONLY : domain;
        this.sourceEntity = sourceEntity;
        this.fieldEntity = fieldEntity;
        this.sourcePrimitiveCount = Math.max(0, sourcePrimitiveCount);
        this.fieldPrimitiveCount = Math.max(0, fieldPrimitiveCount);
        this.skinnedOrDeformed = skinnedOrDeformed;
        this.primitivePartitioned = primitivePartitioned;
        this.coverageClass = safe(coverageClass);
        this.capabilityReason = safe(capabilityReason);
        this.packageGeneration = packageGeneration;
        updateWorldBounds(worldBounds);
    }

    public void updateWorldBounds(Box bounds) {
        if (bounds == null) {
            center[0] = center[1] = center[2] = Float.NaN;
            extent[0] = extent[1] = extent[2] = Float.NaN;
            return;
        }
        float[] c = bounds.getCenter();
        float[] e = bounds.getHalfExtent();
        for (int axis = 0; axis < 3; axis++) {
            center[axis] = c[axis];
            extent[axis] = Math.max(0.0f, e[axis]);
        }
    }

    /** Updates current world bounds only when their authoritative transform changed. */
    public void updateWorldBounds(Box bounds, long transformFingerprint) {
        if (transformFingerprint != worldTransformFingerprint) {
            worldTransformFingerprint = transformFingerprint;
            transformRevision++;
        }
        updateWorldBounds(bounds);
    }

    /** Rebinds an externally prepared unit to this runtime lifecycle without reusing stale IDs. */
    public SolumCanonicalWorkUnitV1 copyForGeneration(long nextGeneration) {
        SolumCanonicalWorkUnitV1 copy = new SolumCanonicalWorkUnitV1(
            stableId, domain, sourceEntity, fieldEntity,
            sourcePrimitiveCount, fieldPrimitiveCount,
            skinnedOrDeformed, primitivePartitioned,
            coverageClass, capabilityReason, nextGeneration,
            boundsValid() ? new Box(
                center[0], center[1], center[2],
                extent[0], extent[1], extent[2]) : null);
        copy.poseRevision = poseRevision;
        copy.materialRevision = materialRevision;
        copy.resourceRevision = resourceRevision;
        copy.worldId = worldId;
        copy.regionId = regionId;
        copy.cellId = cellId;
        copy.fieldBlockId = fieldBlockId;
        copy.capabilityMask = capabilityMask;
        copy.worldRevision = worldRevision;
        copy.geometryRevision = geometryRevision;
        copy.lightRevision = lightRevision;
        copy.shadowRevision = shadowRevision;
        copy.environmentRevision = environmentRevision;
        copy.weatherRevision = weatherRevision;
        copy.cloudDensityRevision = cloudDensityRevision;
        copy.cloudLightRevision = cloudLightRevision;
        copy.cameraRevision = cameraRevision;
        copy.revisionAuthority = revisionAuthority;
        copy.refreshAuthoritativeRevisions();
        return copy;
    }

    /** Binds the canonical record to the owner that actually mutates its GPU representation. */
    public void bindRevisionAuthority(RevisionAuthority authority) {
        revisionAuthority = authority;
        refreshAuthoritativeRevisions();
    }

    private void refreshAuthoritativeRevisions() {
        if (revisionAuthority == null) return;
        geometryRevision = checkedRevision(
            revisionAuthority.geometryRevision(), "geometry");
        materialRevision = checkedRevision(
            revisionAuthority.materialRevision(), "material");
        resourceRevision = checkedRevision(
            revisionAuthority.resourceRevision(), "resource");
    }

    private static long checkedRevision(long value, String domain) {
        if (value < 0L) {
            throw new IllegalStateException(domain + "_revision_negative");
        }
        return value;
    }

    /** Captures all independent revision owners without folding them into a global scene hash. */
    public SolumUnifiedTypedWorkV1.RevisionVector typedRevisions() {
        refreshAuthoritativeRevisions();
        return new SolumUnifiedTypedWorkV1.RevisionVector(
            worldRevision,
            geometryRevision,
            materialRevision,
            transformRevision,
            poseRevision,
            lightRevision,
            shadowRevision,
            environmentRevision,
            weatherRevision,
            cloudDensityRevision,
            cloudLightRevision,
            cameraRevision,
            resourceRevision);
    }

    /** Allocation-free selector invalidation key over the same typed revision truth. */
    public long typedRevisionFingerprint() {
        refreshAuthoritativeRevisions();
        long hash = 0xcbf29ce484222325L;
        hash = mix(hash, worldRevision);
        hash = mix(hash, geometryRevision);
        hash = mix(hash, materialRevision);
        hash = mix(hash, transformRevision);
        hash = mix(hash, poseRevision);
        hash = mix(hash, lightRevision);
        hash = mix(hash, shadowRevision);
        hash = mix(hash, environmentRevision);
        hash = mix(hash, weatherRevision);
        hash = mix(hash, cloudDensityRevision);
        hash = mix(hash, cloudLightRevision);
        hash = mix(hash, cameraRevision);
        return mix(hash, resourceRevision);
    }

    /** Derived evaluator row; the stable id remains owned only by this canonical record. */
    public SolumUnifiedTypedWorkV1.WorkUnitInput typedInput() {
        return new SolumUnifiedTypedWorkV1.WorkUnitInput(
            stableId, worldId, regionId, cellId, fieldBlockId,
            sourceEntity, fieldEntity, sourcePrimitiveCount, fieldPrimitiveCount,
            capabilityMask, coverageClass, skinnedOrDeformed, typedRevisions());
    }

    /**
     * Revisions never silently wrap. The lifecycle/input generation must be replaced before a
     * wrapped value can alias an older reusable result.
     */
    public static long nextTypedRevision(long current) {
        if (current < 0L || current == Long.MAX_VALUE) {
            throw new IllegalStateException("revision_wrap_requires_new_input_generation");
        }
        return current + 1L;
    }

    public float center(int axis) { return center[axis]; }
    public float extent(int axis) { return extent[axis]; }

    public boolean boundsValid() {
        for (int axis = 0; axis < 3; axis++) {
            if (!Float.isFinite(center[axis]) || !Float.isFinite(extent[axis])
                    || extent[axis] < 0.0f) return false;
        }
        return true;
    }

    private static long mix(long hash, long value) {
        return (hash ^ value) * 0x100000001b3L;
    }

    public boolean fieldAvailable() { return fieldEntity != 0; }
    public boolean sourceAvailable() { return sourceEntity != 0; }

    private static String safe(String value) {
        return value == null || value.isEmpty() ? "UNKNOWN" : value;
    }
}
