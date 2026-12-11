package com.solum.engine.runtime.locomotion;

/**
 * Shared transition policy between physical locomotion state and Filament's
 * single full-body Animator owner.
 *
 * This class deliberately does not choose animations or retime authored root
 * trajectories. It owns the rules that must stay identical across Crouch,
 * Jump/Landing and Traversal: explicit admission, pose retention and the
 * source-proven Hermite blend shape.
 */
public final class SolumLocomotionTransitionCoordinator {
    public enum Action { CROUCH_TOGGLE, JUMP, TRAVERSAL }

    public enum State { GROUNDED, CROUCHED, AIRBORNE, LANDING, TRAVERSAL }

    private SolumLocomotionTransitionCoordinator() {}

    public static boolean canBegin(
            Action action,
            boolean explicitRequest,
            boolean physicallyGrounded,
            boolean crouched,
            boolean traversalActive,
            boolean traversalTargetAvailable) {
        if (action == null || !explicitRequest || !physicallyGrounded
                || traversalActive) {
            return false;
        }
        switch (action) {
            case CROUCH_TOGGLE:
                return true;
            case JUMP:
                return !crouched;
            case TRAVERSAL:
                return !crouched && traversalTargetAvailable;
            default:
                return false;
        }
    }

    /** Jump-only admission after the physics owner has applied its bounded coyote policy. */
    public static boolean canBeginJump(
            boolean explicitRequest,
            boolean physicalOrCoyoteGroundAdmission,
            boolean crouched,
            boolean traversalActive) {
        return explicitRequest
            && physicalOrCoyoteGroundAdmission
            && !crouched
            && !traversalActive;
    }

    /**
     * Fail-closed admission for an authored grounded traversal.
     *
     * <p>The Android action callback can observe a cached locomotion state between physics
     * updates. Therefore the cached state alone is never sufficient: the caller must also prove
     * current capsule/floor contact and current forward movement intent. A rejected traversal is
     * not a rejected Jump; the caller remains responsible for falling through to normal Jump.</p>
     */
    public static boolean canBeginTraversal(
            boolean explicitRequest,
            boolean locomotionGrounded,
            boolean physicalGroundContact,
            boolean forwardIntent,
            boolean crouched,
            boolean traversalActive,
            boolean traversalTargetAvailable) {
        return explicitRequest
            && locomotionGrounded
            && physicalGroundContact
            && forwardIntent
            && !crouched
            && !traversalActive
            && traversalTargetAvailable;
    }

    /**
     * An in-place transition pose cannot visually own a moving capsule.
     * Moving transitions must use the matching moving base pose instead.
     */
    public static boolean useStationaryTransitionPose(
            boolean sourceRootTranslationExactlyZero,
            boolean physicalMotionActive) {
        return !sourceRootTranslationExactlyZero || !physicalMotionActive;
    }

    /**
     * Physical ground contact cannot retain an airborne full-body pose because
     * the current Filament adapter has no additive landing layer. Other state
     * changes preserve the old pose for the normal cross-fade.
     */
    public static boolean retainPreviousPose(State from, State to) {
        if (from == null || to == null) {
            throw new IllegalArgumentException("locomotion_transition_state_missing");
        }
        return from != State.AIRBORNE || to != State.LANDING;
    }

    /** UE FAlphaBlend HermiteCubic: SmoothStep(0, 1, normalized time). */
    public static float hermiteBlendAlpha(
            float elapsedSeconds, float weightSpeedPerSecond) {
        if (!Float.isFinite(elapsedSeconds)
                || !Float.isFinite(weightSpeedPerSecond)
                || elapsedSeconds < 0.0f || weightSpeedPerSecond <= 0.0f) {
            throw new IllegalArgumentException("locomotion_blend_input_invalid");
        }
        float normalized = clamp01(elapsedSeconds * weightSpeedPerSecond);
        return normalized * normalized * (3.0f - 2.0f * normalized);
    }

    private static float clamp01(float value) {
        return Math.max(0.0f, Math.min(1.0f, value));
    }
}
