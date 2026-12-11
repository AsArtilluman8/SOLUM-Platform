package com.solum.engine.vfx;

/**
 * Immutable, engine-neutral attachment pose supplied by the scene owner.
 *
 * <p>The VFX runtime never guesses an attachment transform. A non-live pose is an explicit
 * fail-closed input for ENTITY, SOCKET and PARENT space; WORLD and EVENT have their own latched
 * truth inside the presenter.</p>
 */
public final class SolumVfxSpacePose {
    public enum Availability { LIVE, DETACHED, DESTROYED, UNKNOWN }
    public enum Validation {
        VALID,
        OWNER_UNAVAILABLE,
        MATRIX_MISSING,
        NONFINITE_POSITION,
        NONFINITE_AXIS,
        ZERO_AXIS,
        COLLINEAR_AXES,
        SHEARED_BASIS,
        REFLECTED_BASIS
    }

    public final String ownerId;
    public final long revision;
    public final Availability availability;
    public final Validation validation;
    /** Positive uniform/non-uniform source scale is intentionally removed from VFX orientation. */
    public final boolean scaleRemoved;
    /** Original positive column lengths, opt-in for source TRS consumers only.
     * Legacy transformVector/Point deliberately retain their unit-axis contract. */
    public final float sourceRightScale,sourceUpScale,sourceForwardScale;
    public final float positionX;
    public final float positionY;
    public final float positionZ;
    public final float rightX;
    public final float rightY;
    public final float rightZ;
    public final float upX;
    public final float upY;
    public final float upZ;
    public final float forwardX;
    public final float forwardY;
    public final float forwardZ;

    public SolumVfxSpacePose(
            String ownerId, long revision, Availability availability,
            float positionX, float positionY, float positionZ,
            float rightX, float rightY, float rightZ,
            float upX, float upY, float upZ,
            float forwardX, float forwardY, float forwardZ) {
        this(ownerId, revision, availability,
            positionX, positionY, positionZ,
            rightX, rightY, rightZ, upX, upY, upZ,
            forwardX, forwardY, forwardZ, null);
    }

    private SolumVfxSpacePose(
            String ownerId, long revision, Availability availability,
            float positionX, float positionY, float positionZ,
            float rightX, float rightY, float rightZ,
            float upX, float upY, float upZ,
            float forwardX, float forwardY, float forwardZ,
            Validation forcedValidation) {
        this.ownerId = safe(ownerId);
        this.revision = Math.max(0L, revision);
        Availability requested = availability == null ? Availability.UNKNOWN : availability;
        Validation result = forcedValidation;
        if (result == null && requested != Availability.LIVE) {
            result = Validation.OWNER_UNAVAILABLE;
        }
        if (result == null && (!Float.isFinite(positionX) || !Float.isFinite(positionY)
                || !Float.isFinite(positionZ))) {
            result = Validation.NONFINITE_POSITION;
        }
        if (result == null && (!finiteAxis(rightX, rightY, rightZ)
                || !finiteAxis(upX, upY, upZ)
                || !finiteAxis(forwardX, forwardY, forwardZ))) {
            result = Validation.NONFINITE_AXIS;
        }
        float rightLength = length(rightX, rightY, rightZ);
        float upLength = length(upX, upY, upZ);
        float forwardLength = length(forwardX, forwardY, forwardZ);
        if (result == null && (rightLength < 1.0e-5f || upLength < 1.0e-5f
                || forwardLength < 1.0e-5f)) {
            result = Validation.ZERO_AXIS;
        }

        float[] right = result == null
            ? normalized(rightX, rightY, rightZ, rightLength) : new float[] {1, 0, 0};
        float[] up = result == null
            ? normalized(upX, upY, upZ, upLength) : new float[] {0, 1, 0};
        float[] forward = result == null
            ? normalized(forwardX, forwardY, forwardZ, forwardLength) : new float[] {0, 0, 1};
        if (result == null) {
            float rightUp = Math.abs(dot(right[0], right[1], right[2], up[0], up[1], up[2]));
            float rightForward = Math.abs(dot(
                right[0], right[1], right[2], forward[0], forward[1], forward[2]));
            float upForward = Math.abs(dot(
                up[0], up[1], up[2], forward[0], forward[1], forward[2]));
            if (rightUp > 0.999f || rightForward > 0.999f || upForward > 0.999f) {
                result = Validation.COLLINEAR_AXES;
            } else if (rightUp > 0.02f || rightForward > 0.02f || upForward > 0.02f) {
                result = Validation.SHEARED_BASIS;
            } else {
                float[] crossRightUp = cross(
                    right[0], right[1], right[2], up[0], up[1], up[2]);
                float handedness = dot(crossRightUp[0], crossRightUp[1], crossRightUp[2],
                    forward[0], forward[1], forward[2]);
                if (handedness < 0.0f) {
                    result = Validation.REFLECTED_BASIS;
                } else if (handedness < 0.98f) {
                    result = Validation.SHEARED_BASIS;
                }
            }
        }
        if (result == null) {
            // Use all three supplied axes. Positive scale is removed, while shear/reflection was
            // rejected above instead of being silently converted into a different attachment pose.
            float projection = dot(up[0], up[1], up[2], right[0], right[1], right[2]);
            up = normalized(
                up[0] - right[0] * projection,
                up[1] - right[1] * projection,
                up[2] - right[2] * projection,
                length(up[0] - right[0] * projection,
                    up[1] - right[1] * projection,
                    up[2] - right[2] * projection));
            forward = cross(right[0], right[1], right[2], up[0], up[1], up[2]);
            forward = normalized(forward[0], forward[1], forward[2],
                length(forward[0], forward[1], forward[2]));
            up = cross(forward[0], forward[1], forward[2], right[0], right[1], right[2]);
            result = Validation.VALID;
        } else {
            right = new float[] {1, 0, 0};
            up = new float[] {0, 1, 0};
            forward = new float[] {0, 0, 1};
        }
        this.availability = result == Validation.VALID ? Availability.LIVE
            : requested == Availability.LIVE ? Availability.UNKNOWN : requested;
        this.validation = result;
        this.scaleRemoved = result == Validation.VALID
            && (Math.abs(rightLength - 1.0f) > 1.0e-3f
                || Math.abs(upLength - 1.0f) > 1.0e-3f
                || Math.abs(forwardLength - 1.0f) > 1.0e-3f);
        this.sourceRightScale=result==Validation.VALID?rightLength:1;
        this.sourceUpScale=result==Validation.VALID?upLength:1;
        this.sourceForwardScale=result==Validation.VALID?forwardLength:1;
        this.positionX = Float.isFinite(positionX) ? positionX : 0.0f;
        this.positionY = Float.isFinite(positionY) ? positionY : 0.0f;
        this.positionZ = Float.isFinite(positionZ) ? positionZ : 0.0f;
        this.rightX = right[0]; this.rightY = right[1]; this.rightZ = right[2];
        this.upX = up[0]; this.upY = up[1]; this.upZ = up[2];
        this.forwardX = forward[0]; this.forwardY = forward[1]; this.forwardZ = forward[2];
    }

    public static SolumVfxSpacePose identity(String ownerId, long revision,
            float positionX, float positionY, float positionZ) {
        return new SolumVfxSpacePose(ownerId, revision, Availability.LIVE,
            positionX, positionY, positionZ,
            1.0f, 0.0f, 0.0f,
            0.0f, 1.0f, 0.0f,
            0.0f, 0.0f, 1.0f);
    }

    /** UE source cm / Z-up quaternion TRS -> current SOLUM meters / Y-up.
     * C=(UE Y, UE Z, -UE X); orientation is C*R*C^-1, not Euler guessing.
     * Source scale survives separately, without changing existing authoring axes. */
    public static SolumVfxSpacePose fromUeTrs(String owner,long revision,
            double x,double y,double z,double sx,double sy,double sz,
            double qx,double qy,double qz,double qw) {
        double norm=qx*qx+qy*qy+qz*qz+qw*qw;
        if(!Double.isFinite(x+y+z+sx+sy+sz+norm) || Math.abs(norm-1)>1e-4
                || sx<=0 || sy<=0 || sz<=0)
            throw new IllegalArgumentException("vfx_recorded_source_trs_invalid");
        double r00=1-2*(qy*qy+qz*qz),r01=2*(qx*qy-qz*qw),r02=2*(qx*qz+qy*qw);
        double r10=2*(qx*qy+qz*qw),r11=1-2*(qx*qx+qz*qz),r12=2*(qy*qz-qx*qw);
        double r20=2*(qx*qz-qy*qw),r21=2*(qy*qz+qx*qw),r22=1-2*(qx*qx+qy*qy);
        SolumVfxSpacePose pose=new SolumVfxSpacePose(owner,revision,Availability.LIVE,
            (float)(y*.01),(float)(z*.01),(float)(-x*.01),
            (float)(r11*sy),(float)(r21*sy),(float)(-r01*sy),
            (float)(r12*sz),(float)(r22*sz),(float)(-r02*sz),
            (float)(-r10*sx),(float)(-r20*sx),(float)(r00*sx));
        if(!pose.isLive())throw new IllegalArgumentException("vfx_recorded_source_trs_not_admitted:"+pose.validation);
        return pose;
    }

    public void transformSourceVector(float x,float y,float z,float[] out) {
        transformVector(x*sourceRightScale,y*sourceUpScale,z*sourceForwardScale,out);
    }

    /** Filament/Android column-major world matrix; scale is deliberately removed for VFX axes. */
    public static SolumVfxSpacePose fromColumnMajor(
            String ownerId, long revision, Availability availability, float[] matrix) {
        if (matrix == null || matrix.length < 16) {
            return invalid(ownerId, revision, availability, Validation.MATRIX_MISSING);
        }
        return new SolumVfxSpacePose(ownerId, revision, availability,
            matrix[12], matrix[13], matrix[14],
            matrix[0], matrix[1], matrix[2],
            matrix[4], matrix[5], matrix[6],
            matrix[8], matrix[9], matrix[10]);
    }

    /** Attach a VFX component to a point on a current owner world transform, e.g. a weapon tip.
     * The point follows scale/rotation/translation; VFX orientation still strips source scale.
     */
    public static SolumVfxSpacePose fromColumnMajorAtLocalPoint(
            String ownerId, long revision, Availability availability, float[] matrix,
            float localX, float localY, float localZ) {
        if (matrix == null || matrix.length < 16) {
            return invalid(ownerId, revision, availability, Validation.MATRIX_MISSING);
        }
        return new SolumVfxSpacePose(ownerId, revision, availability,
            matrix[12] + matrix[0] * localX + matrix[4] * localY + matrix[8] * localZ,
            matrix[13] + matrix[1] * localX + matrix[5] * localY + matrix[9] * localZ,
            matrix[14] + matrix[2] * localX + matrix[6] * localY + matrix[10] * localZ,
            matrix[0], matrix[1], matrix[2],
            matrix[4], matrix[5], matrix[6],
            matrix[8], matrix[9], matrix[10]);
    }

    public static SolumVfxSpacePose unavailable(String ownerId, long revision) {
        return invalid(ownerId, revision, Availability.UNKNOWN, Validation.OWNER_UNAVAILABLE);
    }

    private static SolumVfxSpacePose invalid(
            String ownerId, long revision, Availability availability, Validation validation) {
        return new SolumVfxSpacePose(ownerId, revision, availability,
            0.0f, 0.0f, 0.0f,
            1.0f, 0.0f, 0.0f,
            0.0f, 1.0f, 0.0f,
            0.0f, 0.0f, 1.0f, validation);
    }

    public boolean isLive() { return availability == Availability.LIVE; }

    public void transformVector(float x, float y, float z, float[] out) {
        if (out == null || out.length < 3) throw new IllegalArgumentException("vfx_space_vector_out_missing");
        out[0] = rightX * x + upX * y + forwardX * z;
        out[1] = rightY * x + upY * y + forwardY * z;
        out[2] = rightZ * x + upZ * y + forwardZ * z;
    }

    public void transformPoint(float x, float y, float z, float[] out) {
        transformVector(x, y, z, out);
        out[0] += positionX;
        out[1] += positionY;
        out[2] += positionZ;
    }

    public SolumVfxSpacePose translated(float x, float y, float z) {
        return new SolumVfxSpacePose(ownerId, revision, availability,
            positionX + finite(x), positionY + finite(y), positionZ + finite(z),
            rightX, rightY, rightZ, upX, upY, upZ, forwardX, forwardY, forwardZ);
    }

    /** Contact/event basis: up is the verified surface normal; forward follows the event direction. */
    public static SolumVfxSpacePose fromImpact(SolumVfxImpactEvent impact) {
        if (impact == null) return unavailable("event_impact_missing", 0L);
        float[] normal = normalize(impact.normalX, impact.normalY, impact.normalZ, 0, 1, 0);
        float[] forward = normalize(impact.directionX, impact.directionY, impact.directionZ, 0, 0, -1);
        float projection = dot(forward[0], forward[1], forward[2], normal[0], normal[1], normal[2]);
        forward = normalize(
            forward[0] - normal[0] * projection,
            forward[1] - normal[1] * projection,
            forward[2] - normal[2] * projection,
            0, 0, -1);
        float[] right = cross(normal[0], normal[1], normal[2], forward[0], forward[1], forward[2]);
        right = normalize(right[0], right[1], right[2], 1, 0, 0);
        return new SolumVfxSpacePose("impact_" + impact.sourceId, impact.revision,
            Availability.LIVE, impact.positionX, impact.positionY, impact.positionZ,
            right[0], right[1], right[2], normal[0], normal[1], normal[2],
            forward[0], forward[1], forward[2]);
    }

    private static String safe(String value) {
        if (value == null || value.trim().isEmpty()) return "UNKNOWN";
        return value.trim().replaceAll("[^A-Za-z0-9_.-]", "_");
    }

    private static float finite(float value) { return Float.isFinite(value) ? value : 0.0f; }

    private static boolean finiteAxis(float x, float y, float z) {
        return Float.isFinite(x) && Float.isFinite(y) && Float.isFinite(z);
    }

    private static float length(float x, float y, float z) {
        return (float)Math.sqrt(x * x + y * y + z * z);
    }

    private static float[] normalized(float x, float y, float z, float length) {
        return new float[] {x / length, y / length, z / length};
    }

    private static float dot(float ax, float ay, float az, float bx, float by, float bz) {
        return ax * bx + ay * by + az * bz;
    }

    private static float[] cross(float ax, float ay, float az, float bx, float by, float bz) {
        return new float[] {ay * bz - az * by, az * bx - ax * bz, ax * by - ay * bx};
    }

    private static float[] normalize(float x, float y, float z, float fx, float fy, float fz) {
        float length = (float)Math.sqrt(x * x + y * y + z * z);
        if (!Float.isFinite(length) || length < 1.0e-5f) {
            x = fx; y = fy; z = fz;
            length = (float)Math.sqrt(x * x + y * y + z * z);
        }
        return new float[] {x / length, y / length, z / length};
    }
}
