package com.solum.engine.environment.p63;
import java.util.Random;
/** Oracle for SolumUdsCloudMovement.advance: 300 random control setups x 200 frames, state printed after each run. */
public final class ParityCloudMovement {
    public static void main(String[] a) {
        SolumCelestialControlState d = new SolumCelestialControlState();
        System.out.println("DEFAULTS " + d.udsExactCloudValues + " " + Float.toHexString(d.udsCloudNoiseVerticalMovement) + " " + Float.toHexString(d.udsCloudDirectionDegrees)
            + " " + Float.toHexString(d.udsCloudSpeed) + " " + Float.toHexString(d.udsUdwWindValue) + " " + Float.toHexString(d.udsCloudFormationTextureScale)
            + " " + Float.toHexString(d.udsVolumetricCloudsScale) + " " + d.udsCloudsMoveWithTimeOfDay + " " + d.timePaused + " " + Float.toHexString(d.timeSpeed)
            + " " + Float.toHexString(d.udsCloudTimeOfDayMovementMultiplier));
        Random r = new Random(77);
        for (int i = 0; i < 300; i++) {
            SolumCelestialControlState c = new SolumCelestialControlState();
            c.udsExactCloudValues = r.nextDouble() < 0.9; c.udsCloudNoiseVerticalMovement = (float) (r.nextDouble() * 2 - 1);
            c.udsCloudDirectionDegrees = (float) (r.nextDouble() * 720 - 360); c.udsCloudSpeed = (float) (r.nextDouble() * 4);
            c.udsUdwWindValue = (float) (r.nextDouble() * 12 - 1); c.udsCloudFormationTextureScale = (float) (r.nextDouble() * 3);
            c.udsVolumetricCloudsScale = (float) (r.nextDouble() * 3); c.udsCloudsMoveWithTimeOfDay = r.nextBoolean();
            c.timePaused = r.nextBoolean(); c.timeSpeed = (float) (r.nextDouble() * 100); c.udsCloudTimeOfDayMovementMultiplier = (float) (r.nextDouble() * 3);
            StringBuilder s = new StringBuilder("RUN");
            for (float v : new float[]{c.udsExactCloudValues ? 1 : 0, c.udsCloudNoiseVerticalMovement, c.udsCloudDirectionDegrees, c.udsCloudSpeed, c.udsUdwWindValue,
                    c.udsCloudFormationTextureScale, c.udsVolumetricCloudsScale, c.udsCloudsMoveWithTimeOfDay ? 1 : 0, c.timePaused ? 1 : 0, c.timeSpeed, c.udsCloudTimeOfDayMovementMultiplier})
                s.append(' ').append(Float.toHexString(v));
            int moved = 0;
            for (int f = 0; f < 200; f++) {
                float dt = f % 37 == 0 ? (f % 74 == 0 ? Float.NaN : -0.01f) : (float) (1.0 / 30 + (f % 5) * 0.002);
                moved += SolumUdsCloudMovement.advance(c, dt) ? 1 : 0;
            }
            s.append(" | ").append(moved).append(' ').append(Float.toHexString(c.udsCloudPositionXCm)).append(' ').append(Float.toHexString(c.udsCloudPositionYCm))
             .append(' ').append(Float.toHexString(c.udsCloudPositionZCm)).append(' ').append(Float.toHexString(c.udsCloudsBTime));
            System.out.println(s);
        }
    }
}
