package com.solum.engine.vfx;

/** Immutable, proof-only shot interpolation. No VFX simulation/renderer owner. */
final class SolumVfxPresentationCamera {
    // Row: time,targetXYZ,yawDegrees,elevationDegrees,distanceM,verticalFov.
    private final float[][] keys;
    final boolean poses;
    SolumVfxPresentationCamera(float[][] rows) {
        this(rows,false);
    }
    // Pose row: time,positionXYZ,lookAtXYZ,upXYZ,verticalFov.
    // CSV-derived interpolation is linear; never smooth through edit cuts.
    SolumVfxPresentationCamera(float[][] rows,boolean poseMode) {
        poses=poseMode;
        if(rows==null || rows.length<2 || rows.length>(poses?2048:16))
            throw new IllegalArgumentException("presentation_camera_key_count");
        keys=new float[rows.length][];
        for(int i=0;i<rows.length;i++) {
            if(rows[i]==null || rows[i].length!=(poses?11:8))
                throw new IllegalArgumentException("presentation_camera_key_width");
            keys[i]=rows[i].clone();
            for(float value:keys[i])if(!Float.isFinite(value))
                throw new IllegalArgumentException("presentation_camera_nonfinite");
            float[] k=keys[i];
            if(poses) {
                if(k[0]<0 || k[0]>60 || (i==0?k[0]!=0:k[0]<=keys[i-1][0])
                        || k[10]<1 || k[10]>120)
                    throw new IllegalArgumentException("presentation_pose_time_fov");
                for(int j=1;j<=6;j++)if(Math.abs(k[j])>1000)
                    throw new IllegalArgumentException("presentation_pose_position");
                float dx=k[4]-k[1],dy=k[5]-k[2],dz=k[6]-k[3];
                float up2=k[7]*k[7]+k[8]*k[8]+k[9]*k[9];
                float cx=dy*k[9]-dz*k[8],cy=dz*k[7]-dx*k[9],cz=dx*k[8]-dy*k[7];
                if(Math.abs(up2-1)>0.002f || cx*cx+cy*cy+cz*cz<1e-8f)
                    throw new IllegalArgumentException("presentation_pose_basis");
                continue;
            }
            if(k[0]<0 || k[0]>60 || (i==0?k[0]!=0:k[0]<=keys[i-1][0])
                    || Math.abs(k[1])>100 || Math.abs(k[2])>100 || Math.abs(k[3])>100
                    || Math.abs(k[4])>720 || k[5]<8 || k[5]>80
                    || k[6]<1 || k[6]>100 || k[7]<20 || k[7]>85)
                throw new IllegalArgumentException("presentation_camera_key_range_or_order");
        }
    }
    void sample(float time,float[] out) {
        if(!Float.isFinite(time) || time<0 || out==null || out.length<(poses?10:7))
            throw new IllegalArgumentException("presentation_camera_sample_invalid");
        int end=1;
        while(end<keys.length-1 && time>keys[end][0])end++;
        float[] a=keys[end-1],b=keys[end];
        float u=Math.max(0,Math.min(1,(time-a[0])/(b[0]-a[0])));
        if(!poses)u=u*u*(3-2*u);
        for(int i=1;i<(poses?11:8);i++) {
            float delta=b[i]-a[i];
            if(!poses && i==4)delta=(delta%360+540)%360-180;
            out[i-1]=a[i]+delta*u;
        }
        if(poses) {
            float length=(float)Math.sqrt(out[6]*out[6]+out[7]*out[7]+out[8]*out[8]);
            if(length<1e-6f)throw new IllegalArgumentException("presentation_pose_interpolated_up");
            for(int i=6;i<9;i++)out[i]/=length;
        }
    }
}
