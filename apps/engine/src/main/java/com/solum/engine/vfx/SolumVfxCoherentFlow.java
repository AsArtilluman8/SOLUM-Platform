package com.solum.engine.vfx;

/**
 * Bounded spectral curl field, not a fluid solver. Donor: Godot ParticleProcessMaterial
 * curl_3d / get_noise_direction (MIT), Niagara Curl Noise Force semantics.
 * SOLUM uses a three-mode vector potential instead of 18 4D-noise evaluations on Java.
 * Each velocity component is independent of its own axis: divergence is exactly zero.
 * Frozen-position time integral is analytic; no frame-rate-dependent random walk.
 * This is a low-frequency displacement approximation, not exact streamline integration.
 */
public final class SolumVfxCoherentFlow {
    private SolumVfxCoherentFlow() {}

    public static void displace(float[] point, float seconds, float amplitude,
            float spatialFrequency, float temporalFrequency, int seed) {
        float phase = (seed & 65535) * (6.2831853f / 65536.0f);
        float x = point[0] * spatialFrequency + phase;
        float y = point[1] * spatialFrequency + phase * 1.37f;
        float z = point[2] * spatialFrequency + phase * 1.91f;
        float scale = amplitude * 0.5f;
        point[0] += scale * (integralSin(z, temporalFrequency, seconds)
            + integralCos(y, temporalFrequency, seconds));
        point[1] += scale * (integralSin(x, temporalFrequency, seconds)
            + integralCos(z, temporalFrequency, seconds));
        point[2] += scale * (integralSin(y, temporalFrequency, seconds)
            + integralCos(x, temporalFrequency, seconds));
    }

    private static float integralSin(float p, float w, float t) {
        return Math.abs(w) < 0.0001f ? (float)Math.sin(p) * t
            : (float)((Math.cos(p) - Math.cos(p + w * t)) / w);
    }
    private static float integralCos(float p, float w, float t) {
        return Math.abs(w) < 0.0001f ? (float)Math.cos(p) * t
            : (float)((Math.sin(p + w * t) - Math.sin(p)) / w);
    }
}
