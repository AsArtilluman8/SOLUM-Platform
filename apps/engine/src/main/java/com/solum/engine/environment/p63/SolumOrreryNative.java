package com.solum.engine.environment.p63;

import java.nio.ByteBuffer;

/**
 * Cold JNI boundary of the Orrery light layer (C++: apps/engine/src/main/cpp/orrery/SolumOrreryFrame.h).
 *
 * <p>P63 runs the UDS Sky-Atmosphere branch, which in Unreal relies on the SkyAtmosphere component to attenuate
 * and redden the directional lights. Filament has no such step; Orrery supplies it (sun, moon, light shafts).
 * If the native library is unavailable the caller keeps the P63 values and the reason is reported, never hidden.</p>
 */
public final class SolumOrreryNative {
    public static final int INPUT_COUNT = 26;
    public static final int OUTPUT_COUNT = 20;
    private static final boolean LOADED;
    private static final String LOAD_REASON;
    static {
        boolean loaded = false; String reason = "LOADED";
        try {
            System.loadLibrary("solum_orrery");
            loaded = abiVersion() == INPUT_COUNT * 1000 + OUTPUT_COUNT;
            if (!loaded) reason = "ABI_MISMATCH";
        } catch (UnsatisfiedLinkError | SecurityException error) { reason = error.getClass().getSimpleName(); }
        LOADED = loaded; LOAD_REASON = reason;
    }
    private SolumOrreryNative() { }

    public static boolean isReady() { return LOADED; }
    public static String loadReason() { return LOAD_REASON; }

    /** Packs the finished frame into the flat input layout (see packLightOutput/unpackLightInputs in C++). */
    public static void packInputs(SolumEnvironmentState state, SolumCelestialControlState controls,
                                  float cameraY, boolean applyAtmosphere, float[] in) {
        if (in == null || in.length < INPUT_COUNT) throw new IllegalArgumentException("orrery_light_inputs_missing");
        SolumEnvironmentLightingState l = state.lighting;
        SolumAnalyticSkyState a = state.analyticSky;
        in[0] = -l.sunDirection[1]; in[1] = -l.moonDirection[1];
        in[2] = l.sunLux; in[3] = l.moonLux;
        for (int i = 0; i < 3; i++) {
            in[4 + i] = l.sunColor[i]; in[7 + i] = l.moonColor[i];
            in[10 + i] = a.udsAtmosphereRayleighCoefficients[i];
            in[13 + i] = a.udsAtmosphereMieCoefficients[i];
            in[16 + i] = a.udsAtmosphereAbsorptionColor[i];
            in[21 + i] = controls.lightShaftTint[i];
        }
        in[19] = a.udsAtmosphereAbsorptionIntensity;
        in[20] = cameraY;
        in[24] = controls.lightShaftStrength;
        in[25] = applyAtmosphere ? 1.0f : 0.0f;
    }

    /**
     * out: [0] sun lux, [1..3] sun colour, [4] moon lux, [5..7] moon colour, [8..10] shaft colour, [11] shaft
     * intensity, [12..14] sun transmittance, [15..17] moon transmittance, [18] sun sin(elev), [19] moon sin(elev).
     */
    public static boolean evaluate(float[] in, float[] out) {
        if (!LOADED) return false;
        if (out == null || out.length < OUTPUT_COUNT) throw new IllegalArgumentException("orrery_light_outputs_missing");
        return evaluateLight(in, out);
    }

    private static native boolean evaluateLight(float[] in, float[] out);
    static native boolean renderCloudDome(float[] in, ByteBuffer rgba, ByteBuffer depth);
    private static native int abiVersion();
}
