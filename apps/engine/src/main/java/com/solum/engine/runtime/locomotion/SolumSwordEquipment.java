package com.solum.engine.runtime.locomotion;

/**
 * Single state and transform owner for the exact ULS sword sockets.
 *
 * <p>The source values come from the verified SK_Mannequin Skeleton socket contract. This owner
 * changes only attachment state; it does not invent an attack animation or gameplay damage.</p>
 */
public final class SolumSwordEquipment {
    public enum State { SHEATHED, EQUIPPED }

    public static final String ROOT_NODE = "SOLUM_SWORD_ROOT";
    public static final String SHEATH_BONE = "spine_05";
    public static final String HAND_BONE = "hand_r";

    private static final float[] SHEATH_TRANSLATION = {
        -0.16805262f, -0.16940452f, 0.59407197f
    };
    private static final float[] SHEATH_ROTATION = {
        -0.0f, -0.880034965f, -0.0f, 0.474908897f
    };
    private static final float[] HAND_TRANSLATION = {
        -0.04913575f, 0.44431656f, -0.09725416f
    };
    private static final float[] HAND_ROTATION = {
        -0.008348039f, 0.15565234f, 0.74602587f, 0.6474165f
    };

    private State state = State.SHEATHED;

    public State state() {
        return state;
    }

    public void reset() {
        state = State.SHEATHED;
    }

    /** State changes require one explicit request and a completely bound runtime attachment. */
    public boolean toggle(boolean explicitRequest, boolean attachmentBound) {
        if (!explicitRequest || !attachmentBound) return false;
        state = state == State.SHEATHED ? State.EQUIPPED : State.SHEATHED;
        return true;
    }

    public String parentBone() {
        return state == State.EQUIPPED ? HAND_BONE : SHEATH_BONE;
    }

    public float[] localTransform() {
        return matrix(
            state == State.EQUIPPED ? HAND_TRANSLATION : SHEATH_TRANSLATION,
            state == State.EQUIPPED ? HAND_ROTATION : SHEATH_ROTATION);
    }

    private static float[] matrix(float[] translation, float[] rotation) {
        float x = rotation[0];
        float y = rotation[1];
        float z = rotation[2];
        float w = rotation[3];
        float norm = (float)Math.sqrt(x * x + y * y + z * z + w * w);
        if (!Float.isFinite(norm) || norm <= 1.0e-6f) {
            throw new IllegalStateException("sword_socket_quaternion_invalid");
        }
        x /= norm;
        y /= norm;
        z /= norm;
        w /= norm;
        // Filament consumes a column-major 4x4 transform.
        return new float[] {
            1.0f - 2.0f * (y * y + z * z),
            2.0f * (x * y + z * w),
            2.0f * (x * z - y * w),
            0.0f,
            2.0f * (x * y - z * w),
            1.0f - 2.0f * (x * x + z * z),
            2.0f * (y * z + x * w),
            0.0f,
            2.0f * (x * z + y * w),
            2.0f * (y * z - x * w),
            1.0f - 2.0f * (x * x + y * y),
            0.0f,
            translation[0], translation[1], translation[2], 1.0f,
        };
    }
}
