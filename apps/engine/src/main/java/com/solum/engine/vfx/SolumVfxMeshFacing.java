package com.solum.engine.vfx;

/** Source mesh-facing composition, not a simulation or renderer owner.
 * UE5.1 NiagaraMeshParticleUtils::NiagaraGetMeshFacingMatrix / mesh SRT.
 * Columns are in canonical (UE.Y, UE.Z, -UE.X) coordinates. */
final class SolumVfxMeshFacing {
    static void ribbonUV(java.nio.ByteBuffer paths,int total,int first,int points,int distribution,
            java.nio.ByteBuffer ages,int particles,boolean leadingSmooth,boolean trailingSmooth,
            float tiling,float scaleU,float scaleV,float offsetU,float offsetV,java.nio.ByteBuffer result) {
        requireRibbonStorage(paths);requireRibbonStorage(ages);requireRibbonStorage(result);NativeFacing.ensureLoaded();
        nRibbonUV(paths,total,first,points,distribution,ages,particles,leadingSmooth,trailingSmooth,tiling,scaleU,scaleV,offsetU,offsetV,result);
    }
    private static native void nRibbonUV(java.nio.ByteBuffer paths,int total,int first,int points,int distribution,
        java.nio.ByteBuffer ages,int particles,boolean leadingSmooth,boolean trailingSmooth,
        float tiling,float scaleU,float scaleV,float offsetU,float offsetV,java.nio.ByteBuffer result);
    static int ribbonPrepare(java.nio.ByteBuffer positions,java.nio.ByteBuffer ids,java.nio.ByteBuffer keys,
            java.nio.ByteBuffer attributes,int count,float minimumSegmentCm,float tension,boolean hasTwist,
            java.nio.ByteBuffer order,java.nio.ByteBuffer paths,java.nio.ByteBuffer groups,java.nio.ByteBuffer stats) {
        requireRibbonStorage(positions);requireRibbonStorage(ids);requireRibbonStorage(keys);requireRibbonStorage(attributes);
        requireRibbonStorage(order);requireRibbonStorage(paths);requireRibbonStorage(groups);requireRibbonStorage(stats);
        NativeFacing.ensureLoaded();
        return nRibbonPrepare(positions,ids,keys,attributes,count,minimumSegmentCm,tension,hasTwist,order,paths,groups,stats);
    }
    private static native int nRibbonPrepare(java.nio.ByteBuffer positions,java.nio.ByteBuffer ids,java.nio.ByteBuffer keys,
        java.nio.ByteBuffer attributes,int count,float minimumSegmentCm,float tension,boolean hasTwist,
        java.nio.ByteBuffer order,java.nio.ByteBuffer paths,java.nio.ByteBuffer groups,java.nio.ByteBuffer stats);
    static void ribbonStats(java.nio.ByteBuffer positions,int particles,java.nio.ByteBuffer path,int points,
            java.nio.ByteBuffer attributes,boolean hasTwist,float minimumSegmentCm,java.nio.ByteBuffer stats) {
        requireRibbonStorage(positions);requireRibbonStorage(path);requireRibbonStorage(attributes);requireRibbonStorage(stats);
        NativeFacing.ensureLoaded();nRibbonStats(positions,particles,path,points,attributes,hasTwist,minimumSegmentCm,stats);
    }
    private static native void nRibbonStats(java.nio.ByteBuffer positions,int particles,java.nio.ByteBuffer path,int points,
        java.nio.ByteBuffer attributes,boolean hasTwist,float minimumSegmentCm,java.nio.ByteBuffer stats);
    static int ribbonTessellation(java.nio.ByteBuffer stats,java.nio.ByteBuffer history,boolean hasTwist,
            float distanceSquaredCm,float lodFactor,int maximum,float minAngle,float screenPercentage,
            boolean constant,boolean enabled,float minimumDisplacementErrorCm) {
        requireRibbonStorage(stats);requireRibbonStorage(history);NativeFacing.ensureLoaded();
        return nRibbonTessellation(stats,history,hasTwist,distanceSquaredCm,lodFactor,maximum,minAngle,screenPercentage,constant,enabled,minimumDisplacementErrorCm);
    }
    private static native int nRibbonTessellation(java.nio.ByteBuffer stats,java.nio.ByteBuffer history,boolean hasTwist,
        float distanceSquaredCm,float lodFactor,int maximum,float minAngle,float screenPercentage,
        boolean constant,boolean enabled,float minimumDisplacementErrorCm);
    static void ribbonOrder(java.nio.ByteBuffer ids,java.nio.ByteBuffer keys,int count,java.nio.ByteBuffer order) {
        requireRibbonStorage(ids);requireRibbonStorage(keys);requireRibbonStorage(order);
        NativeFacing.ensureLoaded();nRibbonOrder(ids,keys,count,order);
    }
    private static native void nRibbonOrder(java.nio.ByteBuffer ids,java.nio.ByteBuffer keys,int count,java.nio.ByteBuffer order);
    // All transport buffers are bounded, caller-owned, native-endian ByteBuffers.
    // attributes per particle: width cm, twist radians, color4, material18.
    static void ribbonQuad(java.nio.ByteBuffer positions,int particles,java.nio.ByteBuffer path,
            int points,int segment,int groupFirst,float alpha0,float alpha1,java.nio.ByteBuffer owner,
            java.nio.ByteBuffer camera,java.nio.ByteBuffer attributes,java.nio.ByteBuffer uv,
            int distribution,boolean needsSourceFrame,boolean flipV,java.nio.ByteBuffer corners,java.nio.ByteBuffer banks) {
        requireRibbonStorage(positions);requireRibbonStorage(path);requireRibbonStorage(owner);
        requireRibbonStorage(camera);requireRibbonStorage(attributes);requireRibbonStorage(uv);
        requireRibbonStorage(corners);requireRibbonStorage(banks);NativeFacing.ensureLoaded();
        nRibbonQuad(positions,particles,path,points,segment,groupFirst,alpha0,alpha1,owner,camera,
            attributes,uv,distribution,needsSourceFrame,flipV,corners,banks);
    }
    private static native void nRibbonQuad(java.nio.ByteBuffer positions,int particles,java.nio.ByteBuffer path,
        int points,int segment,int groupFirst,float alpha0,float alpha1,java.nio.ByteBuffer owner,
        java.nio.ByteBuffer camera,java.nio.ByteBuffer attributes,java.nio.ByteBuffer uv,
        int distribution,boolean needsSourceFrame,boolean flipV,java.nio.ByteBuffer corners,java.nio.ByteBuffer banks);
    // Existing primitive JNI transport; no Java simulation or geometry algorithm.
    // Native RibbonPathPoint layout: particle u32, tangent float3, distance double.
    static int ribbonPath(java.nio.ByteBuffer positions,int particleCount,
            java.nio.ByteBuffer order,int count,float minimumSegment,float tension,
            java.nio.ByteBuffer destination) {
        requireRibbonStorage(positions);requireRibbonStorage(order);requireRibbonStorage(destination);
        NativeFacing.ensureLoaded();
        return nRibbonPath(positions,particleCount,order,count,minimumSegment,tension,destination);
    }
    private static void requireRibbonStorage(java.nio.ByteBuffer buffer) {
        if(buffer==null || !buffer.isDirect() || buffer.isReadOnly()
                || buffer.order()!=java.nio.ByteOrder.nativeOrder() || buffer.position()!=0
                || buffer.limit()!=buffer.capacity())
            throw new IllegalArgumentException("vfx_ribbon_path_native_storage_required");
    }
    private static native int nRibbonPath(java.nio.ByteBuffer positions,int particleCount,
        java.nio.ByteBuffer order,int count,float minimumSegment,float tension,
        java.nio.ByteBuffer destination);
    private static final class NativeFacing {
        static { System.loadLibrary("solum-vfx-facing"); }
        static void ensureLoaded() {}
    }
    static void cameraPosition(float[] rotation,float cx,float cy,float cz,
            float px,float py,float pz,SolumVfxSpacePose pose,boolean local) {
        if(local&&(pose==null||pose.validation!=SolumVfxSpacePose.Validation.VALID))
            throw new IllegalStateException("vfx_mesh_camera_position_owner_pose_unavailable");
        NativeFacing.ensureLoaded();
        nCameraPosition(rotation,cx,cy,cz,px,py,pz,local,
            local?pose.rightX:1,local?pose.rightY:0,local?pose.rightZ:0,
            local?pose.upX:0,local?pose.upY:1,local?pose.upZ:0,
            local?pose.forwardX:0,local?pose.forwardY:0,local?pose.forwardZ:1);
    }
    private static native void nCameraPosition(float[] rotation,float cx,float cy,float cz,
        float px,float py,float pz,boolean local,float rx,float ry,float rz,
        float ux,float uy,float uz,float fx,float fy,float fz);
    /** UE5.1 NiagaraGetMeshFacingMatrix, unlocked WORLD Velocity profile.
     * Input velocity is already mapped C=(Y,Z,-X); magnitude is not geometry.
     * Local/locked-axis profiles require their own source contract, not a guess. */
    static void velocityWorld(float[] rotation,float vx,float vy,float vz) {
        velocity(rotation,vx,vy,vz,null,false);
    }
    /** Velocity is in simulation space. UE5.1 MeshParticleUtils.ush218-322:
     * keep nonzero local velocity local, inverse-rotate the WORLD reference
     * vector (without owner scale), then apply owner TRS after facing/SRT.
     * Zero velocity uses world Z converted into simulation space.
     */
    static void velocity(float[] rotation,float vx,float vy,float vz,
            SolumVfxSpacePose pose,boolean local) {
        if(rotation==null || rotation.length<9 || !Float.isFinite(vx)
                || !Float.isFinite(vy) || !Float.isFinite(vz))
            throw new IllegalArgumentException("vfx_mesh_velocity_facing_input_invalid");
        if(local && (pose==null || pose.validation!=SolumVfxSpacePose.Validation.VALID))
            throw new IllegalStateException("vfx_mesh_velocity_owner_pose_unavailable");
        float length=(float)Math.sqrt(vx*vx+vy*vy+vz*vz);
        float fx=0,fy=1,fz=0;
        if(length>0) {fx=vx/length;fy=vy/length;fz=vz/length;}
        else if(local) {
            fx=pose.rightY;fy=pose.upY;fz=pose.forwardY;
        }
        float ux=0,uy=1,uz=0;
        if(Math.abs(fy)>.99f){uy=0;uz=Math.signum(fy);}
        if(local) {
            float x=ux,y=uy,z=uz;
            ux=x*pose.rightX+y*pose.rightY+z*pose.rightZ;
            uy=x*pose.upX+y*pose.upY+z*pose.upZ;
            uz=x*pose.forwardX+y*pose.forwardY+z*pose.forwardZ;
        }
        float yx=uz*fy-uy*fz,yy=ux*fz-uz*fx,yz=uy*fx-ux*fy;
        length=(float)Math.sqrt(yx*yx+yy*yy+yz*yz);
        if(!Float.isFinite(length) || length<1e-6f)
            throw new IllegalStateException("vfx_mesh_velocity_facing_basis_invalid");
        yx/=length;yy/=length;yz/=length;
        float zx=fz*yy-fy*yz,zy=fx*yz-fz*yx,zz=fy*yx-fx*yy;
        compose(rotation,fx,fy,fz,yx,yy,yz,zx,zy,zz);
    }
    static void cameraPlane(float[] rotation, float fx,float fy,float fz,
            float ux,float uy,float uz, SolumVfxSpacePose pose,boolean local) {
        if(rotation==null || rotation.length<9)
            throw new IllegalArgumentException("vfx_mesh_facing_destination_invalid");
        if(local) {
            if(pose==null || pose.validation!=SolumVfxSpacePose.Validation.VALID)
                throw new IllegalStateException("vfx_mesh_facing_owner_pose_unavailable");
            float x=fx,y=fy,z=fz;
            fx=x*pose.rightX+y*pose.rightY+z*pose.rightZ;
            fy=x*pose.upX+y*pose.upY+z*pose.upZ;
            fz=x*pose.forwardX+y*pose.forwardY+z*pose.forwardZ;
            x=ux;y=uy;z=uz;
            ux=x*pose.rightX+y*pose.rightY+z*pose.rightZ;
            uy=x*pose.upX+y*pose.upY+z*pose.upZ;
            uz=x*pose.forwardX+y*pose.forwardY+z*pose.forwardZ;
        }
        float length=(float)Math.sqrt(fx*fx+fy*fy+fz*fz);
        if(!Float.isFinite(length) || length<1e-6f)
            throw new IllegalStateException("vfx_mesh_facing_camera_forward_invalid");
        fx=-fx/length;fy=-fy/length;fz=-fz/length;
        // The UE -> SOLUM basis is reflected: mapped cross(a,b)=-cross(mapped a,mapped b).
        float yx=uz*fy-uy*fz,yy=ux*fz-uz*fx,yz=uy*fx-ux*fy;
        length=(float)Math.sqrt(yx*yx+yy*yy+yz*yz);
        if(!Float.isFinite(length) || length<1e-6f)
            throw new IllegalStateException("vfx_mesh_facing_camera_up_invalid");
        yx/=length;yy/=length;yz/=length;
        float zx=fz*yy-fy*yz,zy=fx*yz-fz*yx,zz=fy*yx-fx*yy;
        compose(rotation,fx,fy,fz,yx,yy,yz,zx,zy,zz);
    }
    private static void compose(float[] rotation,float fx,float fy,float fz,
            float yx,float yy,float yz,float zx,float zy,float zz) {
        // Row-vector UE Rotation*FacingMat becomes Facing(Rotation(v)) here.
        // Canonical columns of Facing: mapped UE.Y, mapped UE.Z, -mapped UE.X.
        for(int axis=0;axis<3;axis++) {
            int at=axis*3;float x=rotation[at],y=rotation[at+1],z=rotation[at+2];
            if(!Float.isFinite(x)||!Float.isFinite(y)||!Float.isFinite(z))
                throw new IllegalStateException("vfx_mesh_facing_rotation_invalid");
            rotation[at]=yx*x+zx*y-fx*z;
            rotation[at+1]=yy*x+zy*y-fy*z;
            rotation[at+2]=yz*x+zz*y-fz*z;
        }
    }
}
