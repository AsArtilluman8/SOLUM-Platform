package com.solum.engine.runtime.equipment;

/**
 * Exact attachment transforms for ULS equipment whose combat runtime is not translated yet.
 *
 * <p>Axe transforms are the verified {@code axe_active}/{@code axe_inactive} skeleton sockets.
 * Rifle storage is the verified {@code rifle_inactive} socket. Its active parent is the ULS
 * {@code weapon_r} rig bone. After SnapToTarget, exact SKA_Item Kismet applies the serialized
 * component FRotator (Pitch=0, Yaw=-90, Roll=2); this is source behavior, not visual tuning.</p>
 */
public final class SolumSocketEquipment {
    public enum Kind { AXE, RIFLE }

    public static final String AXE_ROOT = "SOLUM_AXE_ROOT";
    public static final String AXE_HANDLE_RENDERABLE = "SOLUM_AXE_HANDLE";
    public static final String AXE_BLADE_RENDERABLE = "SOLUM_AXE_BLADE";
    public static final String RIFLE_ROOT = "SOLUM_RIFLE_ROOT";
    public static final String RIFLE_RENDERABLE = "SOLUM_RIFLE_SKINNED";
    public static final String HAND_BONE = "hand_r";
    public static final String WEAPON_R_BONE = "weapon_r";
    public static final String STORAGE_BONE = "spine_05";

    private static final float[] AXE_ACTIVE_TRANSLATION = {
        0.0061226781f, -0.1172040735f, 0.0776553184f
    };
    private static final float[] AXE_ACTIVE_ROTATION = {
        0.3390546936f, -0.0619081510f, 0.9332534918f, 0.1012285312f
    };
    private static final float[] AXE_INACTIVE_TRANSLATION = {
        -0.12430171f, -0.02735171f, 0.00751079f
    };
    private static final float[] AXE_INACTIVE_ROTATION = {
        -0.4781691742f, 0.3646791040f, -0.7195346982f, 0.3473229191f
    };
    private static final float[] RIFLE_INACTIVE_TRANSLATION = {
        -0.1281505447f, 0.0f, -0.0596342167f
    };
    private static final float[] RIFLE_INACTIVE_ROTATION = {
        0.0f, -0.7747256425f, 0.0f, 0.6322975398f
    };
    private static final float[] RIFLE_ACTIVE_TRANSLATION = { 0.0f, 0.0f, 0.0f };
    private static final float[] RIFLE_ACTIVE_ROTATION = {
        -0.0123407149f, 0.7069990854f, -0.0123407149f, 0.7069990854f
    };

    public final Kind kind;
    public final String rootNode;

    private SolumSocketEquipment(Kind kind, String rootNode) {
        this.kind = kind;
        this.rootNode = rootNode;
    }

    public static SolumSocketEquipment axe() {
        return new SolumSocketEquipment(Kind.AXE, AXE_ROOT);
    }

    public static SolumSocketEquipment rifle() {
        return new SolumSocketEquipment(Kind.RIFLE, RIFLE_ROOT);
    }

    public String parentBone(boolean active) {
        if (!active) return STORAGE_BONE;
        return kind == Kind.AXE ? HAND_BONE : WEAPON_R_BONE;
    }

    public float[] localTransform(boolean active) {
        if (kind == Kind.AXE) {
            return matrix(
                active ? AXE_ACTIVE_TRANSLATION : AXE_INACTIVE_TRANSLATION,
                active ? AXE_ACTIVE_ROTATION : AXE_INACTIVE_ROTATION);
        }
        if (active) return matrix(RIFLE_ACTIVE_TRANSLATION, RIFLE_ACTIVE_ROTATION);
        return matrix(RIFLE_INACTIVE_TRANSLATION, RIFLE_INACTIVE_ROTATION);
    }

    /** Content can be equipped and posed, but attacks must not silently reuse Sword logic. */
    public boolean hasTranslatedCombatRuntime() {
        return kind == Kind.RIFLE;
    }

    public boolean requiresSecondaryHand() { return kind == Kind.RIFLE; }

    public String finalBindContract() {
        return "Wcharacter*WanimatedBone*Wsocket*Wgrip*WassetRoot";
    }

    private static float[] identity() {
        return new float[] {
            1, 0, 0, 0,
            0, 1, 0, 0,
            0, 0, 1, 0,
            0, 0, 0, 1,
        };
    }

    private static float[] matrix(float[] t, float[] q) {
        float x = q[0], y = q[1], z = q[2], w = q[3];
        float norm = (float)Math.sqrt(x * x + y * y + z * z + w * w);
        if (!Float.isFinite(norm) || norm <= 1.0e-6f) {
            throw new IllegalStateException("equipment_socket_quaternion_invalid");
        }
        x /= norm; y /= norm; z /= norm; w /= norm;
        return new float[] {
            1.0f - 2.0f * (y * y + z * z),
            2.0f * (x * y + z * w),
            2.0f * (x * z - y * w), 0.0f,
            2.0f * (x * y - z * w),
            1.0f - 2.0f * (x * x + z * z),
            2.0f * (y * z + x * w), 0.0f,
            2.0f * (x * z + y * w),
            2.0f * (y * z - x * w),
            1.0f - 2.0f * (x * x + y * y), 0.0f,
            t[0], t[1], t[2], 1.0f,
        };
    }
}
