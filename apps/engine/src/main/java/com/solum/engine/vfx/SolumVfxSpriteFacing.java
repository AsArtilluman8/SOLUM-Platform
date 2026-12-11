package com.solum.engine.vfx;

/** UE5.1 NiagaraSpriteVertexFactory::GetTangents, non-HMD quad profiles.
 * A math/immutable binding contract, not another simulation or renderer owner.
 * C=(UE.Y,UE.Z,-UE.X) is reflected: mapped cross is negative SOLUM cross.
 */
final class SolumVfxSpriteFacing {
    /** VF585-623 then855 then934: size flip, centre UV scale, atlas cell.
     * Do not clamp to the cell: the original source sampler owns out-of-range UV.
     */
    static float textureCoordinate(float corner,int cell,int grid,float scale,float signedSize) {
        if((corner!=0 && corner!=1) || cell<0 || grid<1 || !Float.isFinite(scale) || !Float.isFinite(signedSize))
            throw new IllegalArgumentException("vfx_source_sprite_uv_input_invalid");
        float uv=signedSize<0?1-corner:corner;
        return (cell+.5f+(uv-.5f)*scale)/grid;
    }
    enum Alignment { UNALIGNED, VELOCITY, CUSTOM }
    static final class Profile {
        final Alignment alignment;
        final boolean customFacing, facingBound, alignmentBound, velocityBound,
            rotationBound, cameraOffsetBound, uvScaleBound, subImageBound, blend, pixelCoverage;
        final int columns,rows;
        final float pivotU,pivotV;
        Profile(Alignment alignment,boolean customFacing,boolean facingBound,
                boolean alignmentBound,boolean velocityBound,boolean rotationBound,
                boolean cameraOffsetBound,boolean uvScaleBound,boolean subImageBound,
                int columns,int rows,boolean blend,boolean pixelCoverage) {
            this(alignment,customFacing,facingBound,alignmentBound,velocityBound,rotationBound,
                cameraOffsetBound,uvScaleBound,subImageBound,columns,rows,blend,pixelCoverage,.5f,.5f);
        }
        Profile(Alignment alignment,boolean customFacing,boolean facingBound,
                boolean alignmentBound,boolean velocityBound,boolean rotationBound,
                boolean cameraOffsetBound,boolean uvScaleBound,boolean subImageBound,
                int columns,int rows,boolean blend,boolean pixelCoverage,float pivotU,float pivotV) {
            if(alignment==null || columns<1 || rows<1 || columns>16 || rows>16)
                throw new IllegalArgumentException("vfx_source_sprite_profile_invalid");
            if(!Float.isFinite(pivotU)||!Float.isFinite(pivotV))
                throw new IllegalArgumentException("vfx_source_sprite_pivot_nonfinite");
            this.pivotU=pivotU;this.pivotV=pivotV;
            this.alignment=alignment;this.customFacing=customFacing;
            this.facingBound=facingBound;this.alignmentBound=alignmentBound;
            this.velocityBound=velocityBound;this.rotationBound=rotationBound;
            this.cameraOffsetBound=cameraOffsetBound;this.uvScaleBound=uvScaleBound;
            this.subImageBound=subImageBound;this.columns=columns;this.rows=rows;this.blend=blend;
            this.pixelCoverage=pixelCoverage;
        }
    }
    /** UE5.1 pinned VF: Size*(UVForPosition-PivotOffset). The caller's
     * billboard is centered at UV=.5; shift by that exact residual in mapped
     * source Right/Up, after pixel-coverage size adjustment. No allocation. */
    static void pivotShift(Profile p,float halfWidth,float halfHeight,float[] tangents,float[] out) {
        if(p==null||tangents==null||tangents.length<6||out==null||out.length<3
                ||!Float.isFinite(halfWidth)||!Float.isFinite(halfHeight))
            throw new IllegalArgumentException("vfx_source_sprite_pivot_inputs_invalid");
        float right=2*halfWidth*(.5f-p.pivotU),up=2*halfHeight*(.5f-p.pivotV);
        for(int i=0;i<3;i++)out[i]=right*tangents[i]+up*tangents[i+3];
    }
    /** Six output lanes: mapped UE Right, mapped UE Up (which points down).
     * UE SafeNormalize returns zero on a zero vector; velocity alone falls back
     * to UE +Z. No projected-camera or arbitrary orthogonal fallback is used.
     */
    static void tangents(Profile p,SolumVfxBirthProgram.State state,
            float rx,float ry,float rz,float ux,float uy,float uz,
            float cameraDx,float cameraDy,float cameraDz,float[] out) {
        tangents(p,state,rx,ry,rz,ux,uy,uz,cameraDx,cameraDy,cameraDz,null,out);
    }
    /** A live local pose rotates simulation vectors but does NOT scale them.
     * Pinned VF LocalToWorldVec removes InvNonUniformScale before GetTangents.
     * Position uses full source TRS separately; sprite size stays in world units. */
    static void tangents(Profile p,SolumVfxBirthProgram.State state,
            float rx,float ry,float rz,float ux,float uy,float uz,
            float cameraDx,float cameraDy,float cameraDz,SolumVfxSpacePose localPose,float[] out) {
        if(p==null || state==null || out==null || out.length<6)
            throw new IllegalArgumentException("vfx_source_sprite_basis_input_invalid");
        if(localPose!=null&&!localPose.isLive())
            throw new IllegalStateException("vfx_source_sprite_local_pose_unavailable");
        float fx=cameraDx,fy=cameraDy,fz=cameraDz;
        if(p.customFacing) {
            fx=value(state,SolumVfxBirthProgram.Field.SPRITE_FACING,1,p.facingBound,0);
            fy=value(state,SolumVfxBirthProgram.Field.SPRITE_FACING,2,p.facingBound,0);
            fz=-value(state,SolumVfxBirthProgram.Field.SPRITE_FACING,0,p.facingBound,1);
            if(localPose!=null){localPose.transformVector(fx,fy,fz,out);fx=out[0];fy=out[1];fz=out[2];}
        }
        float l=(float)Math.sqrt(fx*fx+fy*fy+fz*fz);
        if(l>0){fx/=l;fy/=l;fz/=l;}
        float rightX=rx,rightY=ry,rightZ=rz,upX=-ux,upY=-uy,upZ=-uz;
        if(p.alignment!=Alignment.UNALIGNED || p.customFacing) {
            float dx=ux,dy=uy,dz=uz;
            if(p.alignment!=Alignment.UNALIGNED) {
                boolean custom=p.alignment==Alignment.CUSTOM;
                SolumVfxBirthProgram.Field field=custom?SolumVfxBirthProgram.Field.SPRITE_ALIGNMENT:
                    SolumVfxBirthProgram.Field.VELOCITY;
                boolean bound=custom?p.alignmentBound:p.velocityBound;
                dx=value(state,field,1,bound,0);dy=value(state,field,2,bound,0);
                dz=-value(state,field,0,bound,custom?1:0);
                if(localPose!=null){localPose.transformVector(dx,dy,dz,out);dx=out[0];dy=out[1];dz=out[2];}
                l=(float)Math.sqrt(dx*dx+dy*dy+dz*dz);
                if(l>0){dx/=l;dy/=l;dz/=l;}
                else if(!custom){dx=0;dy=1;dz=0;}
            }
            rightX=fz*dy-fy*dz;rightY=fx*dz-fz*dx;rightZ=fy*dx-fx*dy;
            l=(float)Math.sqrt(rightX*rightX+rightY*rightY+rightZ*rightZ);
            if(l>0){rightX/=l;rightY/=l;rightZ/=l;}
            if(p.customFacing) {
                upX=fz*rightY-fy*rightZ;upY=fx*rightZ-fz*rightX;upZ=fy*rightX-fx*rightY;
            } else {upX=-dx;upY=-dy;upZ=-dz;}
        }
        // GetNiagaraParticleRotation converts the raw dataset degrees to radians
        // BEFORE GetTangents applies RotationScale=1. VelocityAligned disables it.
        float angle=p.alignment==Alignment.VELOCITY?0:
            value(state,SolumVfxBirthProgram.Field.SPRITE_ROTATION,0,p.rotationBound,0)*(float)(Math.PI/180.0);
        float sin=(float)Math.sin(angle),cos=(float)Math.cos(angle);
        out[0]=upX*sin+rightX*cos;out[1]=upY*sin+rightY*cos;out[2]=upZ*sin+rightZ*cos;
        out[3]=upX*cos-rightX*sin;out[4]=upY*cos-rightY*sin;out[5]=upZ*cos-rightZ*sin;
        for(int i=0;i<6;i++)if(!Float.isFinite(out[i]))
            throw new IllegalStateException("vfx_source_sprite_basis_nonfinite");
    }
    static float value(SolumVfxBirthProgram.State state,SolumVfxBirthProgram.Field field,
            int lane,boolean bound,float sourceDefault) {
        // Missing a source-bound channel is an error. Unbound readers use the
        // pinned VF default, irrespective of unrelated state storage contents.
        if(!bound)return sourceDefault;
        return state.get(field,lane);
    }
}
