package com.solum.engine.vfx;

/**
 * One typed particle request after Environment quality selection.
 *
 * <p>The requested count remains separate from the backend-accepted count reported by
 * {@link SolumVfxDispatchResult}; a backend cannot silently claim the requested budget as
 * rendered output.</p>
 */
public final class SolumVfxParticleRequest {
    public static final String CONTINUOUS = "CONTINUOUS";
    public static final String ONE_SHOT = "ONE_SHOT";

    public final String systemId;
    public final String emitterKey;
    public final String lifecycleMode;
    public final float intensity;
    public final int requestedParticles;
    public final long eventId;
    public final float windX;
    public final float windZ;
    public final boolean exactWeatherInputs;
    public final float windIntensity;
    public final float windDirectionX;
    public final float windDirectionZ;

    public SolumVfxParticleRequest(
            String systemId,
            float intensity,
            int requestedParticles,
            long eventId,
            float windX,
            float windZ) {
        this(
            systemId,
            systemId,
            eventId >= 0L ? ONE_SHOT : CONTINUOUS,
            intensity,
            requestedParticles,
            eventId,
            windX,
            windZ,
            false,
            0.0f,
            0.0f,
            0.0f);
    }

    public SolumVfxParticleRequest(
            String systemId,
            String emitterKey,
            String lifecycleMode,
            float intensity,
            int requestedParticles,
            long eventId,
            float windX,
            float windZ) {
        this(
            systemId, emitterKey, lifecycleMode, intensity, requestedParticles,
            eventId, windX, windZ, false, 0.0f, 0.0f, 0.0f);
    }

    public SolumVfxParticleRequest(
            String systemId,
            String emitterKey,
            String lifecycleMode,
            float intensity,
            int requestedParticles,
            long eventId,
            float windX,
            float windZ,
            boolean exactWeatherInputs,
            float windIntensity,
            float windDirectionX,
            float windDirectionZ) {
        this.systemId = systemId == null ? "" : systemId.trim();
        this.emitterKey = emitterKey == null ? "" : emitterKey.trim();
        this.lifecycleMode = validLifecycle(lifecycleMode);
        this.intensity = finiteUnit(intensity);
        this.requestedParticles = Math.max(0, requestedParticles);
        this.eventId = eventId;
        this.windX = finite(windX);
        this.windZ = finite(windZ);
        this.exactWeatherInputs = exactWeatherInputs;
        this.windIntensity = exactWeatherInputs
            ? finiteRange(windIntensity, 0.0f, 8.0f) : 0.0f;
        if (exactWeatherInputs) {
            float length = (float)Math.sqrt(
                windDirectionX * windDirectionX + windDirectionZ * windDirectionZ);
            if (!Float.isFinite(length) || length <= 1.0e-6f) {
                this.windDirectionX = 0.0f;
                this.windDirectionZ = 1.0f;
            } else {
                this.windDirectionX = windDirectionX / length;
                this.windDirectionZ = windDirectionZ / length;
            }
        } else {
            this.windDirectionX = 0.0f;
            this.windDirectionZ = 0.0f;
        }
    }

    public boolean isOff() {
        return intensity <= 0.0001f || requestedParticles == 0;
    }

    private static float finiteUnit(float value) {
        if (!Float.isFinite(value)) return 0.0f;
        return Math.max(0.0f, Math.min(1.0f, value));
    }

    private static float finite(float value) {
        return Float.isFinite(value) ? value : 0.0f;
    }

    private static float finiteRange(float value, float minimum, float maximum) {
        if (!Float.isFinite(value)) return minimum;
        return Math.max(minimum, Math.min(maximum, value));
    }

    private static String validLifecycle(String value) {
        if (CONTINUOUS.equals(value)) return CONTINUOUS;
        if (ONE_SHOT.equals(value)) return ONE_SHOT;
        throw new IllegalArgumentException("vfx_request_lifecycle_invalid");
    }
}
