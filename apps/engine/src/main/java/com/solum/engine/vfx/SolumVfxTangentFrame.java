package com.solum.engine.vfx;

/** Shared Filament tangent-frame packing; no simulation or resource ownership. */
final class SolumVfxTangentFrame {
    private SolumVfxTangentFrame() {}
    /** Cold adapter only; mathematical execution is owned by C++. */
    static float[] deriveUv(float[] mesh,short[] indices) {
        return SolumVfxSurfaceNative.deriveUv(mesh,indices);
    }
    /** Column-major local-to-world basis; inverse transpose for normals,
     * linear transform for tangents, reflection kept independently. */
    static void transformAuthored(float[] mesh,int vertex,float[] tangents,
            float ax,float ay,float az,float bx,float by,float bz,float cx,float cy,float cz,
            float[] output) {
        int m=vertex*8,t=vertex*4;
        float c0x=by*cz-bz*cy,c0y=bz*cx-bx*cz,c0z=bx*cy-by*cx;
        float det=ax*c0x+ay*c0y+az*c0z;
        if(!Float.isFinite(det) || Math.abs(det)<1e-12f)
            throw new IllegalArgumentException("vfx_authored_tangent_transform_singular");
        float nx=(c0x*mesh[m+5]+(cy*az-cz*ay)*mesh[m+6]+(ay*bz-az*by)*mesh[m+7])/det;
        float ny=(c0y*mesh[m+5]+(cz*ax-cx*az)*mesh[m+6]+(az*bx-ax*bz)*mesh[m+7])/det;
        float nz=(c0z*mesh[m+5]+(cx*ay-cy*ax)*mesh[m+6]+(ax*by-ay*bx)*mesh[m+7])/det;
        float nl=(float)Math.sqrt(nx*nx+ny*ny+nz*nz);
        if(!Float.isFinite(nl) || nl<1e-12f)
            throw new IllegalArgumentException("vfx_authored_tangent_normal_invalid");
        nx/=nl;ny/=nl;nz/=nl;
        float tx=ax*tangents[t]+bx*tangents[t+1]+cx*tangents[t+2];
        float ty=ay*tangents[t]+by*tangents[t+1]+cy*tangents[t+2];
        float tz=az*tangents[t]+bz*tangents[t+1]+cz*tangents[t+2];
        float dot=tx*nx+ty*ny+tz*nz;
        tx-=dot*nx;ty-=dot*ny;tz-=dot*nz;
        float tl=(float)Math.sqrt(tx*tx+ty*ty+tz*tz);
        float sign=tangents[t+3];
        if(!Float.isFinite(tl) || tl<1e-12f || !Float.isFinite(sign)
                || Math.abs(Math.abs(sign)-1)>0.00001f)
            throw new IllegalArgumentException("vfx_authored_tangent_direction_invalid");
        tx/=tl;ty/=tl;tz/=tl;
        sign*=det<0?-1:1;
        packTangentFrame(tx,ty,tz,(ny*tz-nz*ty)*sign,
            (nz*tx-nx*tz)*sign,(nx*ty-ny*tx)*sign,nx,ny,nz,output);
    }
    /** Filament mat3::packTangentFrame, float storage, with reflection in quaternion w sign. */
    static void packTangentFrame(
            float tx, float ty, float tz,
            float bx, float by, float bz,
            float nx, float ny, float nz,
            float[] output) {
        if (output == null || output.length < 4) {
            throw new IllegalArgumentException("vfx_tangent_quaternion_output_too_small");
        }
        // Filament first rebuilds B=cross(N,T), preserving the supplied B only as reflection sign.
        float rebuiltBx = ny * tz - nz * ty;
        float rebuiltBy = nz * tx - nx * tz;
        float rebuiltBz = nx * ty - ny * tx;
        float m00 = tx, m01 = rebuiltBx, m02 = nx;
        float m10 = ty, m11 = rebuiltBy, m12 = ny;
        float m20 = tz, m21 = rebuiltBz, m22 = nz;
        float qx, qy, qz, qw;
        float trace = m00 + m11 + m22;
        if (trace > 0.0f) {
            float s = (float)Math.sqrt(trace + 1.0f) * 2.0f;
            qw = 0.25f * s;
            qx = (m21 - m12) / s;
            qy = (m02 - m20) / s;
            qz = (m10 - m01) / s;
        } else if (m00 > m11 && m00 > m22) {
            float s = (float)Math.sqrt(1.0f + m00 - m11 - m22) * 2.0f;
            qw = (m21 - m12) / s;
            qx = 0.25f * s;
            qy = (m01 + m10) / s;
            qz = (m02 + m20) / s;
        } else if (m11 > m22) {
            float s = (float)Math.sqrt(1.0f + m11 - m00 - m22) * 2.0f;
            qw = (m02 - m20) / s;
            qx = (m01 + m10) / s;
            qy = 0.25f * s;
            qz = (m12 + m21) / s;
        } else {
            float s = (float)Math.sqrt(1.0f + m22 - m00 - m11) * 2.0f;
            qw = (m10 - m01) / s;
            qx = (m02 + m20) / s;
            qy = (m12 + m21) / s;
            qz = 0.25f * s;
        }
        float inverseLength = 1.0f / Math.max(0.000001f,
            (float)Math.sqrt(qx * qx + qy * qy + qz * qz + qw * qw));
        qx *= inverseLength; qy *= inverseLength; qz *= inverseLength; qw *= inverseLength;
        if (qw < 0.0f) { qx = -qx; qy = -qy; qz = -qz; qw = -qw; }
        float bias = 1.0f / 32767.0f;
        if (qw < bias) {
            qw = bias;
            float factor = (float)Math.sqrt(1.0f - bias * bias);
            qx *= factor; qy *= factor; qz *= factor;
        }
        float reflection = (ty * nz - tz * ny) * bx
            + (tz * nx - tx * nz) * by
            + (tx * ny - ty * nx) * bz;
        if (reflection < 0.0f) { qx = -qx; qy = -qy; qz = -qz; qw = -qw; }
        output[0] = qx; output[1] = qy; output[2] = qz; output[3] = qw;
    }

}
