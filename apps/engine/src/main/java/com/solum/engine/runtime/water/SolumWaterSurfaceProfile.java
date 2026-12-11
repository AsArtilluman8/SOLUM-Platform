package com.solum.engine.runtime.water;

/** Data-only contract shared by the WaterBody query and its Filament presentation. */
public final class SolumWaterSurfaceProfile {
    public final String id;
    public final float minX;
    public final float maxX;
    public final float minZ;
    public final float maxZ;
    public final float baseSurfaceY;
    public final float waveAmplitude;
    public final float waveCyclesX;
    public final float waveCyclesZ;
    public final float waveSpeedA;
    public final float waveSpeedB;
    public final int gridSegments;
    public final float[] shallowColor;
    public final float[] deepColor;
    public final float shallowOpacity;
    public final float deepOpacity;
    public final String alphaMode;
    public final boolean doubleSided;
    public final boolean depthWrite;
    public final boolean depthTest;
    public final String transparentSortPolicy;
    public final int morphTargetCount;
    public final float surfaceAdmissionMinimumDepthMeters;
    public final float diveAdmissionMinimumDepthMeters;

    public SolumWaterSurfaceProfile(
            String id,
            float minX, float maxX, float minZ, float maxZ,
            float baseSurfaceY,
            float waveAmplitude, float waveCyclesX, float waveCyclesZ,
            float waveSpeedA, float waveSpeedB,
            int gridSegments,
            float[] shallowColor, float[] deepColor,
            float shallowOpacity, float deepOpacity,
            String alphaMode, boolean doubleSided,
            boolean depthWrite, boolean depthTest,
            String transparentSortPolicy,
            int morphTargetCount,
            float surfaceAdmissionMinimumDepthMeters,
            float diveAdmissionMinimumDepthMeters) {
        if (id == null || id.isEmpty() || !(maxX > minX) || !(maxZ > minZ)
                || !finite(baseSurfaceY) || !(waveAmplitude >= 0.0f)
                || !(waveCyclesX > 0.0f) || !(waveCyclesZ > 0.0f)
                || !finite(waveSpeedA) || !finite(waveSpeedB)
                || gridSegments < 2 || gridSegments > 64
                || !color(shallowColor) || !color(deepColor)
                || !unit(shallowOpacity) || !unit(deepOpacity)
                || !"BLEND".equals(alphaMode) || doubleSided || depthWrite
                || !depthTest
                || !"TRANSPARENT_AFTER_OPAQUE".equals(transparentSortPolicy)
                || shallowOpacity > 0.48f || deepOpacity > 0.48f
                || morphTargetCount != 4
                || !(surfaceAdmissionMinimumDepthMeters > 0.0f)
                || !(diveAdmissionMinimumDepthMeters
                    > surfaceAdmissionMinimumDepthMeters)) {
            throw new IllegalArgumentException("water_surface_profile_invalid");
        }
        this.id = id;
        this.minX = minX; this.maxX = maxX;
        this.minZ = minZ; this.maxZ = maxZ;
        this.baseSurfaceY = baseSurfaceY;
        this.waveAmplitude = waveAmplitude;
        this.waveCyclesX = waveCyclesX;
        this.waveCyclesZ = waveCyclesZ;
        this.waveSpeedA = waveSpeedA;
        this.waveSpeedB = waveSpeedB;
        this.gridSegments = gridSegments;
        this.shallowColor = shallowColor.clone();
        this.deepColor = deepColor.clone();
        this.shallowOpacity = shallowOpacity;
        this.deepOpacity = deepOpacity;
        this.alphaMode = alphaMode;
        this.doubleSided = doubleSided;
        this.depthWrite = depthWrite;
        this.depthTest = depthTest;
        this.transparentSortPolicy = transparentSortPolicy;
        this.morphTargetCount = morphTargetCount;
        this.surfaceAdmissionMinimumDepthMeters =
            surfaceAdmissionMinimumDepthMeters;
        this.diveAdmissionMinimumDepthMeters = diveAdmissionMinimumDepthMeters;
    }

    public float width() { return maxX - minX; }
    public float length() { return maxZ - minZ; }

    public float normalizedX(float x) {
        return clamp((x - minX) / width(), 0.0f, 1.0f);
    }

    public float normalizedZ(float z) {
        return clamp((z - minZ) / length(), 0.0f, 1.0f);
    }

    /** Must stay algebraically identical to solum_character_water.mat. */
    public float waveHeight(float x, float z, float timeSeconds) {
        float u = normalizedX(x);
        float v = normalizedZ(z);
        double a = u * Math.PI * 2.0 * waveCyclesX + timeSeconds * waveSpeedA;
        double b = v * Math.PI * 2.0 * waveCyclesZ - timeSeconds * waveSpeedB;
        return waveAmplitude * (
            0.62f * (float)Math.sin(a) + 0.38f * (float)Math.sin(b));
    }

    public float surfaceHeight(float x, float z, float timeSeconds) {
        return baseSurfaceY + waveHeight(x, z, timeSeconds);
    }

    /** Analytic world-space normal of the same two-wave height function. */
    public float[] surfaceNormal(float x, float z, float timeSeconds) {
        float u = normalizedX(x);
        float v = normalizedZ(z);
        double a = u * Math.PI * 2.0 * waveCyclesX + timeSeconds * waveSpeedA;
        double b = v * Math.PI * 2.0 * waveCyclesZ - timeSeconds * waveSpeedB;
        float dx = waveAmplitude * 0.62f * (float)Math.cos(a)
            * (float)(Math.PI * 2.0) * waveCyclesX / width();
        float dz = waveAmplitude * 0.38f * (float)Math.cos(b)
            * (float)(Math.PI * 2.0) * waveCyclesZ / length();
        float inv = 1.0f / (float)Math.sqrt(dx * dx + 1.0f + dz * dz);
        return new float[] {-dx * inv, inv, -dz * inv};
    }

    private static boolean finite(float value) { return Float.isFinite(value); }
    private static boolean unit(float value) {
        return finite(value) && value >= 0.0f && value <= 1.0f;
    }
    private static boolean color(float[] value) {
        return value != null && value.length == 3
            && unit(value[0]) && unit(value[1]) && unit(value[2]);
    }
    private static float clamp(float value, float minimum, float maximum) {
        return Math.max(minimum, Math.min(maximum, value));
    }
}
