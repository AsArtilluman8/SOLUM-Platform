package com.solum.engine.runtime.tessera;

/**
 * Frame-indexed motion used only by the Tessera device proof.
 *
 * <p>The route advances from accepted Filament frames, never wall time. Matched control and
 * candidate captures therefore receive the same ordered poses even when one profile presents
 * fewer frames per second.</p>
 */
public final class TesseraDeterministicRoute {
    public static final int MEASUREMENT_SAMPLE_COUNT = 180;
    public static final String CONTRACT =
        "accepted_frame_projection_fitted_ground_ellipse_and_camera_orbit_v4_180";

    public static final class Sample {
        public final int index;
        public final float playerX;
        public final float playerZ;
        public final float playerYawDegrees;
        public final float cameraX;
        public final float cameraZ;

        private Sample(int index, float playerX, float playerZ,
                float playerYawDegrees, float cameraX, float cameraZ) {
            this.index = index;
            this.playerX = playerX;
            this.playerZ = playerZ;
            this.playerYawDegrees = playerYawDegrees;
            this.cameraX = cameraX;
            this.cameraZ = cameraZ;
        }
    }

    private TesseraDeterministicRoute() { }

    public static Sample sample(int acceptedFrameIndex) {
        int index = Math.floorMod(acceptedFrameIndex, MEASUREMENT_SAMPLE_COUNT);
        double phase = (Math.PI * 2.0 * index) / MEASUREMENT_SAMPLE_COUNT;
        float cosine = (float)StrictMath.cos(phase);
        float sine = (float)StrictMath.sin(phase);
        // Tangent of x=cos(t), z=sin(t), expressed in SOLUM's yaw convention.
        float yaw = (float)Math.toDegrees(StrictMath.atan2(-sine, -cosine));
        return new Sample(index, cosine, sine, yaw, cosine, sine);
    }
}
