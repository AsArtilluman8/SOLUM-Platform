package com.solum.engine.environment.p63;

import java.util.Arrays;

/** Source-only boundary for an optional private trajectory provider. */
public final class SolumUdsMoonTrajectory {
    public static final String CONTRACT_STATUS = "VERIFIED_UDS_DEFAULT_MANUAL_MOON_TRAJECTORY";
    private static final String UNAVAILABLE = "SOLUM_PUBLIC_EXACT_MOON_UNAVAILABLE";

    public static final class Inputs {
        public double timeCycleDegrees, extendDawnDuskZ, moonPitchDegrees, moonYawDegrees;
        public double moonVerticalOffset, moonOrbitOffset, moonTextureRotationDegrees, actorYawDegrees;
        public boolean simulateRealMoon, manuallyPositionMoonTarget;
    }

    public static final class Output {
        public final float[] ueCachedMoonVector = new float[3];
        public final float[] ueMoonAlignment = new float[3];
        public final float[] filamentLightDirection = new float[3];
        public final float[] filamentVisualDirection = new float[3];
        public float cycleDegrees;
        public String status = UNAVAILABLE;
    }

    private SolumUdsMoonTrajectory() {}

    public static void evaluate(Inputs in, Output out) {
        Arrays.fill(out.ueCachedMoonVector, 0);
        Arrays.fill(out.ueMoonAlignment, 0);
        Arrays.fill(out.filamentLightDirection, 0);
        Arrays.fill(out.filamentVisualDirection, 0);
        out.cycleDegrees = 0;
        // TODO: native authored orbit. Never mark this unavailable adapter as a verified trajectory.
        out.status = UNAVAILABLE;
    }
}
