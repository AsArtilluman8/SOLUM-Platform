package com.solum.engine.runtime.water;

/** World query contract. Swim admission must use a real registered implementation. */
public interface SolumWaterBody {
    final class Sample {
        public final boolean insideHorizontalBounds;
        public final float surfaceHeight;
        public final float floorHeight;
        public final float depth;
        public final float immersion;
        public final float normalX;
        public final float normalY;
        public final float normalZ;
        public final float flowX;
        public final float flowY;
        public final float flowZ;
        public final boolean visibleSurfaceOwner;
        public final String reason;

        public Sample(
                boolean insideHorizontalBounds,
                float surfaceHeight,
                float floorHeight,
                float depth,
                float immersion,
                boolean visibleSurfaceOwner,
                String reason) {
            this(insideHorizontalBounds, surfaceHeight, floorHeight, depth, immersion,
                0.0f, 1.0f, 0.0f, 0.0f, 0.0f, 0.0f,
                visibleSurfaceOwner, reason);
        }

        public Sample(
                boolean insideHorizontalBounds,
                float surfaceHeight, float floorHeight, float depth, float immersion,
                float normalX, float normalY, float normalZ,
                float flowX, float flowY, float flowZ,
                boolean visibleSurfaceOwner, String reason) {
            this.insideHorizontalBounds = insideHorizontalBounds;
            this.surfaceHeight = surfaceHeight;
            this.floorHeight = floorHeight;
            this.depth = depth;
            this.immersion = immersion;
            this.normalX = normalX; this.normalY = normalY; this.normalZ = normalZ;
            this.flowX = flowX; this.flowY = flowY; this.flowZ = flowZ;
            this.visibleSurfaceOwner = visibleSurfaceOwner;
            this.reason = reason;
        }

        public boolean supportsSurfaceSwim(float minimumDepth) {
            // ULS owns water contact through its registered WaterBody/Buoyancy pontoon query.
            // ShouldEnterSurfaceSwim then compares the pontoon center with the sampled surface;
            // it does not require the Character actor origin to be below that surface. Requiring
            // immersion > 0 here inverted that ownership and could skip the valid boundary band
            // before the grounded capsule reached the deeper part of the basin.
            return visibleSurfaceOwner && insideHorizontalBounds
                && depth >= minimumDepth;
        }
    }

    String id();
    Sample sample(float worldX, float worldY, float worldZ);
    default Sample sample(float worldX, float worldY, float worldZ, float timeSeconds) {
        if (!Float.isFinite(timeSeconds)) {
            throw new IllegalArgumentException("water_sample_time_non_finite");
        }
        return sample(worldX, worldY, worldZ);
    }
    boolean hasVisibleSurfaceOwner();
}
