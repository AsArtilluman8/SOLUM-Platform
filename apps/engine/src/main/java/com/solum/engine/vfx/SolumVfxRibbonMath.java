package com.solum.engine.vfx;

/** Allocation-free camera-facing width basis. The path itself remains in world space. */
public final class SolumVfxRibbonMath {
    private SolumVfxRibbonMath() {}
    public static boolean facing(float tx,float ty,float tz,float vx,float vy,float vz,float[] out) {
        float tn=tx*tx+ty*ty+tz*tz;
        if (!Float.isFinite(tn) || tn<1e-10f) return false;
        float x=ty*vz-tz*vy, y=tz*vx-tx*vz, z=tx*vy-ty*vx;
        float n=x*x+y*y+z*z;
        if(n<1e-10f) {
            // Axial view is intrinsically foreshortened; choose a finite perpendicular.
            if(Math.abs(ty)<Math.abs(tx)+Math.abs(tz)) { x=-tz; y=0; z=tx; }
            else { x=ty; y=-tx; z=0; }
            n=x*x+y*y+z*z;
        }
        n=(float)Math.sqrt(n); out[0]=x/n; out[1]=y/n; out[2]=z/n;
        return true;
    }

    /**
     * Builds an in-view-plane sprite basis whose height follows projected velocity.
     * Output is right.xyz then up.xyz. This is the Niagara-style velocity-aligned sprite
     * contract; it does not turn the sprite into a beam connected to its emitter.
     */
    public static boolean velocityAlignedSpriteBasis(
            float vx, float vy, float vz,
            float rx, float ry, float rz,
            float ux, float uy, float uz,
            float[] out) {
        if (out == null || out.length < 6) return false;
        float alongRight = vx * rx + vy * ry + vz * rz;
        float alongUp = vx * ux + vy * uy + vz * uz;
        float length = (float)Math.sqrt(alongRight * alongRight + alongUp * alongUp);
        if (!Float.isFinite(length) || length < 0.00001f) return false;
        float velocityRight = alongRight / length;
        float velocityUp = alongUp / length;
        out[0] = rx * velocityUp - ux * velocityRight;
        out[1] = ry * velocityUp - uy * velocityRight;
        out[2] = rz * velocityUp - uz * velocityRight;
        out[3] = rx * velocityRight + ux * velocityUp;
        out[4] = ry * velocityRight + uy * velocityUp;
        out[5] = rz * velocityRight + uz * velocityUp;
        return true;
    }
}
