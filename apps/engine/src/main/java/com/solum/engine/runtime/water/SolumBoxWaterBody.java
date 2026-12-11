package com.solum.engine.runtime.water;

/** Bounded query implementation for an imported/rendered water volume. */
public final class SolumBoxWaterBody implements SolumWaterBody {
    private final String id;
    private final float minX;
    private final float maxX;
    private final float minZ;
    private final float maxZ;
    private final float surfaceY;
    private final float floorY;
    private final boolean visibleSurfaceOwner;

    public SolumBoxWaterBody(
            String id,
            float minX, float maxX,
            float minZ, float maxZ,
            float surfaceY, float floorY,
            boolean visibleSurfaceOwner) {
        if (id == null || id.isEmpty() || !(maxX > minX) || !(maxZ > minZ)
                || !(surfaceY > floorY)) {
            throw new IllegalArgumentException("water_body_invalid");
        }
        this.id = id;
        this.minX = minX; this.maxX = maxX;
        this.minZ = minZ; this.maxZ = maxZ;
        this.surfaceY = surfaceY; this.floorY = floorY;
        this.visibleSurfaceOwner = visibleSurfaceOwner;
    }

    @Override public String id() { return id; }

    @Override public Sample sample(float x, float y, float z) {
        if (!Float.isFinite(x) || !Float.isFinite(y) || !Float.isFinite(z)) {
            throw new IllegalArgumentException("water_sample_non_finite");
        }
        boolean inside = x >= minX && x <= maxX && z >= minZ && z <= maxZ;
        float depth = surfaceY - floorY;
        float immersion = inside ? Math.max(0.0f, surfaceY - y) : 0.0f;
        String reason = !inside ? "outside_bounds"
            : !visibleSurfaceOwner ? "visible_surface_owner_missing" : "inside_water_body";
        return new Sample(
            inside, surfaceY, floorY, depth, immersion, visibleSurfaceOwner, reason);
    }

    @Override public boolean hasVisibleSurfaceOwner() { return visibleSurfaceOwner; }
}
