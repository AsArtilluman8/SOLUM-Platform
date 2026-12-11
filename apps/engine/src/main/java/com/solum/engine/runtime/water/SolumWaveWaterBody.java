package com.solum.engine.runtime.water;

/** Visible, bounded WaterBody whose collision surface matches the water shader wave equation. */
public final class SolumWaveWaterBody implements SolumWaterBody {
    public interface FloorHeightQuery {
        float height(float worldX, float worldZ);
    }

    private final SolumWaterSurfaceProfile profile;
    private final FloorHeightQuery floor;
    private final boolean visibleSurfaceOwner;

    public SolumWaveWaterBody(
            SolumWaterSurfaceProfile profile,
            FloorHeightQuery floor,
            boolean visibleSurfaceOwner) {
        if (profile == null || floor == null) {
            throw new IllegalArgumentException("wave_water_body_owner_missing");
        }
        this.profile = profile;
        this.floor = floor;
        this.visibleSurfaceOwner = visibleSurfaceOwner;
    }

    @Override public String id() { return profile.id; }

    @Override public Sample sample(float x, float y, float z) {
        return sample(x, y, z, 0.0f);
    }

    @Override public Sample sample(float x, float y, float z, float timeSeconds) {
        if (!Float.isFinite(x) || !Float.isFinite(y) || !Float.isFinite(z)
                || !Float.isFinite(timeSeconds)) {
            throw new IllegalArgumentException("water_sample_non_finite");
        }
        boolean inside = x >= profile.minX && x <= profile.maxX
            && z >= profile.minZ && z <= profile.maxZ;
        float surface = profile.surfaceHeight(x, z, timeSeconds);
        float floorHeight = inside ? floor.height(x, z) : surface;
        if (!Float.isFinite(floorHeight)) {
            throw new IllegalStateException("water_floor_query_non_finite");
        }
        float depth = inside ? Math.max(0.0f, surface - floorHeight) : 0.0f;
        float immersion = inside ? Math.max(0.0f, surface - y) : 0.0f;
        float[] normal = profile.surfaceNormal(x, z, timeSeconds);
        String reason = !inside ? "outside_bounds"
            : !visibleSurfaceOwner ? "visible_surface_owner_missing"
            : depth <= 0.0f ? "water_floor_above_surface"
            : "inside_visible_wave_water_body";
        return new Sample(
            inside, surface, floorHeight, depth, immersion,
            normal[0], normal[1], normal[2],
            0.0f, 0.0f, 0.0f,
            visibleSurfaceOwner, reason);
    }

    @Override public boolean hasVisibleSurfaceOwner() { return visibleSurfaceOwner; }
}
