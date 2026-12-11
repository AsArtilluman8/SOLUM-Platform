package com.solum.engine.runtime.renderexperiments;

/**
 * Renderer-independent contract for one source-derived Sensus representation.
 *
 * <p>The contract deliberately describes more than a mesh. Geometry, coverage, thin-surface,
 * material and validity semantics travel together so future consumers are not forced into a
 * foliage-specific triangle-only selector. SOURCE is represented by the logical object owner and
 * remains the mandatory fail-visible fallback.</p>
 */
public final class SolumSensusRenderRepresentation {
    public enum GeometryStrategy {
        SOURCE,
        SOURCE_COMPONENT_SUBSET,
        SOURCE_COMPONENT_SILHOUETTE,
        ALPHA_TO_GEOMETRY,
        COVERAGE_PROXY
    }

    public enum CoverageStrategy {
        OPAQUE_SOLID,
        THIN_CUTOUT,
        TRUE_TRANSLUCENT,
        VOLUME_OR_COVERAGE
    }

    public enum ThinSurfacePolicy {
        SOURCE_TWO_SIDED,
        ORIENTATION_SAFE_GEOMETRY,
        NOT_APPLICABLE
    }

    public enum MaterialStrategy {
        SOURCE_SEMANTIC,
        SOURCE_SEMANTIC_REDUCED_OVERLAP,
        PREFILTERED_COVERAGE
    }

    public enum Support {
        EXACT,
        ADAPTED,
        UNSUPPORTED
    }

    public static final class Metadata {
        public final String id;
        public final String geometrySha256;
        public final String sourceGeometrySha256;
        public final GeometryStrategy geometryStrategy;
        public final CoverageStrategy coverageStrategy;
        public final ThinSurfacePolicy thinSurfacePolicy;
        public final MaterialStrategy materialStrategy;
        public final Support lightingSupport;
        public final Support shadowSupport;
        public final Support windSupport;
        public final Support interactionSupport;
        public final int trianglesPerInstance;
        public final int verticesPerInstance;
        public final long logicalGeometryBytes;
        /** Offline normalized proxy. It is never reported as measured GPU pixels. */
        public final float coverageCostRatio;
        /** Offline normalized proxy. It is never reported as measured GPU overdraw. */
        public final float overlapCostRatio;
        public final int materialTextureSamples;
        public final float maximumObjectSpaceErrorMeters;
        public final float maximumCoverageErrorMeters;
        public final boolean runtimeEligible;
        public final boolean sourceTransformsPreserved;
        public final boolean logicalPopulationPreserved;

        public Metadata(
                String id, String geometrySha256, String sourceGeometrySha256,
                GeometryStrategy geometryStrategy, CoverageStrategy coverageStrategy,
                ThinSurfacePolicy thinSurfacePolicy, MaterialStrategy materialStrategy,
                Support lightingSupport, Support shadowSupport, Support windSupport,
                Support interactionSupport, int trianglesPerInstance, int verticesPerInstance,
                long logicalGeometryBytes, float coverageCostRatio, float overlapCostRatio,
                int materialTextureSamples, float maximumObjectSpaceErrorMeters,
                float maximumCoverageErrorMeters, boolean runtimeEligible,
                boolean sourceTransformsPreserved, boolean logicalPopulationPreserved) {
            if (empty(id) || empty(geometrySha256) || empty(sourceGeometrySha256)
                    || geometryStrategy == null || coverageStrategy == null
                    || thinSurfacePolicy == null || materialStrategy == null
                    || lightingSupport == null || shadowSupport == null || windSupport == null
                    || interactionSupport == null || trianglesPerInstance <= 0
                    || verticesPerInstance <= 0 || logicalGeometryBytes <= 0L
                    || !positiveFinite(coverageCostRatio) || !positiveFinite(overlapCostRatio)
                    || materialTextureSamples < 0
                    || !nonNegativeFinite(maximumObjectSpaceErrorMeters)
                    || !nonNegativeFinite(maximumCoverageErrorMeters)
                    || !sourceTransformsPreserved || !logicalPopulationPreserved) {
                throw new IllegalArgumentException("sensus_representation_metadata_invalid");
            }
            this.id = id;
            this.geometrySha256 = geometrySha256;
            this.sourceGeometrySha256 = sourceGeometrySha256;
            this.geometryStrategy = geometryStrategy;
            this.coverageStrategy = coverageStrategy;
            this.thinSurfacePolicy = thinSurfacePolicy;
            this.materialStrategy = materialStrategy;
            this.lightingSupport = lightingSupport;
            this.shadowSupport = shadowSupport;
            this.windSupport = windSupport;
            this.interactionSupport = interactionSupport;
            this.trianglesPerInstance = trianglesPerInstance;
            this.verticesPerInstance = verticesPerInstance;
            this.logicalGeometryBytes = logicalGeometryBytes;
            this.coverageCostRatio = coverageCostRatio;
            this.overlapCostRatio = overlapCostRatio;
            this.materialTextureSamples = materialTextureSamples;
            this.maximumObjectSpaceErrorMeters = maximumObjectSpaceErrorMeters;
            this.maximumCoverageErrorMeters = maximumCoverageErrorMeters;
            this.runtimeEligible = runtimeEligible;
            this.sourceTransformsPreserved = sourceTransformsPreserved;
            this.logicalPopulationPreserved = logicalPopulationPreserved;
        }

        /** Conservative visual error consumed by the current projected-error selector. */
        public float maximumVisualErrorMeters() {
            return Math.max(maximumObjectSpaceErrorMeters, maximumCoverageErrorMeters);
        }

        public boolean supportsProductionSemantics() {
            return runtimeEligible
                && lightingSupport != Support.UNSUPPORTED
                && shadowSupport != Support.UNSUPPORTED
                && windSupport != Support.UNSUPPORTED
                && interactionSupport != Support.UNSUPPORTED;
        }
    }

    private SolumSensusRenderRepresentation() { }

    private static boolean empty(String value) {
        return value == null || value.isEmpty();
    }

    private static boolean positiveFinite(float value) {
        return Float.isFinite(value) && value > 0.0f;
    }

    private static boolean nonNegativeFinite(float value) {
        return Float.isFinite(value) && value >= 0.0f;
    }
}
