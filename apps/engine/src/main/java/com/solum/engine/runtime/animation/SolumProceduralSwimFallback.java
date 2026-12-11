package com.solum.engine.runtime.animation;

import com.solum.engine.runtime.locomotion.SolumSwimLocomotion;

/**
 * Data-owned, bounded swim pose deltas layered over the compatible MM_Swim_E_idle skeleton.
 *
 * <p>This is deliberately named as a SOLUM procedural fallback. It is not claimed to be an
 * extracted ULS clip. ULS remains the owner of movement speeds and the exact Surface base clip;
 * this class only closes missing directional/Dive presentation without selecting a static
 * two-frame pose.</p>
 */
public final class SolumProceduralSwimFallback {
    public static final String ID = "SOLUM_PROCEDURAL_SWIM_FALLBACK_V1";
    public static final float CYCLE_HERTZ = 0.72f;
    public static final float MAXIMUM_DELTA_DEGREES = 24.0f;

    public static final class BoneDelta {
        public final String bone;
        public final float pitchDegrees;
        public final float rollDegrees;

        BoneDelta(String bone, float pitchDegrees, float rollDegrees) {
            this.bone = bone;
            this.pitchDegrees = bounded(pitchDegrees);
            this.rollDegrees = bounded(rollDegrees);
        }
    }

    private static final String[] BONES = {
        "pelvis", "spine_01", "spine_03",
        "upperarm_l", "upperarm_r", "lowerarm_l", "lowerarm_r",
        "thigh_l", "thigh_r", "calf_l", "calf_r",
    };

    private SolumProceduralSwimFallback() {}

    public static String[] requiredBones() { return BONES.clone(); }

    public static BoneDelta[] sample(
            SolumSwimLocomotion.Mode mode,
            SolumSwimLocomotion.VerticalIntent verticalIntent,
            float normalizedHorizontalIntent,
            float timeSeconds) {
        if (mode == null || verticalIntent == null || !Float.isFinite(timeSeconds)
                || !Float.isFinite(normalizedHorizontalIntent)) {
            throw new IllegalArgumentException("procedural_swim_input_invalid");
        }
        float movement = clamp(normalizedHorizontalIntent, 0.0f, 1.0f);
        float phase = (float)Math.sin(timeSeconds * Math.PI * 2.0 * CYCLE_HERTZ);
        float opposite = -phase;
        float divePitch = 0.0f;
        if (mode == SolumSwimLocomotion.Mode.DIVING) {
            divePitch = verticalIntent == SolumSwimLocomotion.VerticalIntent.DESCEND
                ? -18.0f
                : verticalIntent == SolumSwimLocomotion.VerticalIntent.ASCEND
                    ? 18.0f : 0.0f;
        }
        float stroke = mode == SolumSwimLocomotion.Mode.DIVING
            ? 12.0f + 6.0f * movement : 7.0f * movement;
        float kick = mode == SolumSwimLocomotion.Mode.DIVING
            ? 8.0f + 4.0f * movement : 5.0f * movement;
        return new BoneDelta[] {
            new BoneDelta("pelvis", divePitch, 2.0f * phase * movement),
            new BoneDelta("spine_01", divePitch * 0.35f, 0.0f),
            new BoneDelta("spine_03", divePitch * 0.25f, 0.0f),
            new BoneDelta("upperarm_l", stroke * phase, 3.0f * movement),
            new BoneDelta("upperarm_r", stroke * opposite, -3.0f * movement),
            new BoneDelta("lowerarm_l", 0.55f * stroke * opposite, 0.0f),
            new BoneDelta("lowerarm_r", 0.55f * stroke * phase, 0.0f),
            new BoneDelta("thigh_l", kick * opposite, 0.0f),
            new BoneDelta("thigh_r", kick * phase, 0.0f),
            new BoneDelta("calf_l", 0.65f * kick * phase, 0.0f),
            new BoneDelta("calf_r", 0.65f * kick * opposite, 0.0f),
        };
    }

    public static boolean hasMeaningfulMotion(BoneDelta[] a, BoneDelta[] b) {
        if (a == null || b == null || a.length != b.length) return false;
        int moving = 0;
        for (int i = 0; i < a.length; i++) {
            if (!a[i].bone.equals(b[i].bone)) return false;
            float delta = Math.abs(a[i].pitchDegrees - b[i].pitchDegrees)
                + Math.abs(a[i].rollDegrees - b[i].rollDegrees);
            if (delta >= 1.0f) moving++;
        }
        return moving >= 4;
    }

    private static float bounded(float value) {
        if (!Float.isFinite(value)) {
            throw new IllegalArgumentException("procedural_swim_delta_invalid");
        }
        return clamp(value, -MAXIMUM_DELTA_DEGREES, MAXIMUM_DELTA_DEGREES);
    }

    private static float clamp(float value, float minimum, float maximum) {
        return Math.max(minimum, Math.min(maximum, value));
    }
}
