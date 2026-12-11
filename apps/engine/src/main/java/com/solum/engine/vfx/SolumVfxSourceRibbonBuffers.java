package com.solum.engine.vfx;

import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import java.nio.FloatBuffer;
import com.solum.engine.vfx.SolumVfxBirthProgram.Field;
import com.solum.engine.vfx.SolumVfxBirthProgram.State;

/** Caller-owned cold storage for one renderer's current source rows.
 * Copies typed source data only. Native owners implement order/path/geometry.
 * Never shared across components or reallocated in the frame loop. */
final class SolumVfxSourceRibbonBuffers {
    final SolumVfxSourceRibbonProfile profile;
    final int capacity;
    final ByteBuffer positions,identities,sortKeys,normalizedAges,attributes,order,groupOrder,paths,groupInfo;
    final ByteBuffer stats,history,pose,camera,uv,corners,banks;
    final int[] groupStarts,groupLengths;
    final float[] materialCorners=new float[72];
    final FloatBuffer cornerView;
    int count,groups,pathCount;

    SolumVfxSourceRibbonBuffers(SolumVfxSourceRibbonProfile profile,int capacity) {
        if(profile==null || capacity<1 || capacity>4096)
            throw new IllegalArgumentException("vfx_source_ribbon_storage_capacity_invalid");
        this.profile=profile;this.capacity=capacity;
        positions=buffer(capacity*12);identities=buffer(capacity*8);sortKeys=buffer(capacity*4);
        normalizedAges=buffer(capacity*4);
        attributes=buffer(capacity*96);order=buffer(capacity*4);groupOrder=buffer(capacity*4);
        paths=buffer(capacity*24);groupInfo=buffer(capacity*8);stats=buffer(40);history=buffer(24);
        pose=buffer(60);camera=buffer(12);uv=buffer(20);corners=buffer(272);banks=buffer(288);
        cornerView=corners.asFloatBuffer();
        groupStarts=new int[capacity];groupLengths=new int[capacity];
    }
    private static ByteBuffer buffer(int bytes) {
        return ByteBuffer.allocateDirect(bytes).order(ByteOrder.nativeOrder());
    }
    void beginFrame() {
        count=groups=pathCount=0;
        for(int i=0;i<40;i+=8)stats.putDouble(i,0);
        // History intentionally survives frames in this SAME renderer instance.
    }
    void resetHistory() {for(int i=0;i<24;i+=8)history.putLong(i,0);}
    void preparePaths() {
        groups=SolumVfxMeshFacing.ribbonPrepare(positions,identities,sortKeys,attributes,count,
            profile.minimumSegmentCm,profile.curveTension,profile.hasTwist,order,paths,groupInfo,stats);
        pathCount=0;
        for(int i=0;i<groups;i++) {
            groupStarts[i]=groupInfo.getInt(i*8);groupLengths[i]=groupInfo.getInt(i*8+4);
            pathCount+=groupLengths[i];
        }
    }
    /** Source Plane/Screen, Uniform/length UV0 with actual smooth/locked edges
     * and no raw-frame material consumer.
     * Current view inputs are REQUIRED from the presenter/provider. No guessed
     * camera FOV/bounds, fixed16, or alternative shadow/lighting simulation. */
    int emit(SolumVfxIndexedMeshBatch target,SolumVfxSpacePose currentPose,boolean local,
            float cx,float cy,float cz,float distanceSquaredCm,float lodFactor,boolean flipV) {
        if(target==null || !Float.isFinite(cx) || !Float.isFinite(cy) || !Float.isFinite(cz)
                || (local && (currentPose==null || !currentPose.isLive())))
            throw new IllegalStateException("vfx_source_ribbon_current_pose_camera_or_target_missing");
        preparePaths();
        // Source GenerateDynamicData has no ribbon data for <=1 particles.
        if(count<=1)return 0;
        int factor=SolumVfxMeshFacing.ribbonTessellation(stats,history,profile.hasTwist,distanceSquaredCm,
            lodFactor,profile.maximumFactor,profile.minimumAngle,profile.screenPercentage,
            profile.constantFactor,profile.enabled,profile.minimumDisplacementErrorCm);
        if(factor>profile.maximumFactor)
            throw new IllegalStateException("vfx_source_ribbon_source_factor_exceeds_admitted_capacity");
        for(int i=0;i<15;i++)pose.putFloat(i*4,0);
        if(local) {
            pose.putFloat(0,currentPose.positionX*100);pose.putFloat(4,currentPose.positionY*100);pose.putFloat(8,currentPose.positionZ*100);
            pose.putFloat(12,currentPose.rightX);pose.putFloat(16,currentPose.rightY);pose.putFloat(20,currentPose.rightZ);
            pose.putFloat(24,currentPose.upX);pose.putFloat(28,currentPose.upY);pose.putFloat(32,currentPose.upZ);
            pose.putFloat(36,currentPose.forwardX);pose.putFloat(40,currentPose.forwardY);pose.putFloat(44,currentPose.forwardZ);
            pose.putFloat(48,currentPose.sourceRightScale);pose.putFloat(52,currentPose.sourceUpScale);pose.putFloat(56,currentPose.sourceForwardScale);
        } else {
            pose.putFloat(12,1);pose.putFloat(28,1);pose.putFloat(44,1);
            pose.putFloat(48,1);pose.putFloat(52,1);pose.putFloat(56,1);
        }
        camera.putFloat(0,cx*100);camera.putFloat(4,cy*100);camera.putFloat(8,cz*100);
        int emitted=0;
        for(int group=0;group<groups;group++) {
            int first=groupStarts[group],length=groupLengths[group];if(length<2)continue;
            SolumVfxMeshFacing.ribbonUV(paths,pathCount,first,length,profile.uvDistribution,
                normalizedAges,count,profile.leadingSmooth,profile.trailingSmooth,
                profile.tilingLengthCm,profile.scaleU,profile.scaleV,profile.offsetU,profile.offsetV,uv);
            for(int segment=first;segment<first+length-1;segment++)for(int piece=0;piece<factor;piece++) {
                SolumVfxMeshFacing.ribbonQuad(positions,count,paths,pathCount,segment,first,piece/(float)factor,
                    (piece+1)/(float)factor,pose,camera,attributes,uv,profile.uvDistribution,
                    profile.needsSourceFrame,flipV,corners,banks);
                for(int k=0;k<72;k++)materialCorners[k]=banks.getFloat(k*4);
                cornerView.position(68);
                if(target.appendCurrentSourceRibbonQuad(cornerView,0,materialCorners)<0)
                    throw new IllegalStateException("vfx_source_ribbon_indexed_capacity_exhausted");
                emitted++;
            }
        }
        return emitted;
    }
    void append(State source,float[] material) {
        if(source==null || count>=capacity || material==null || material.length!=18
                || !source.has(Field.POSITION) || !source.has(Field.RIBBON_ID)
                || !source.has(profile.sortKey) || !source.has(Field.RIBBON_WIDTH)
                || !source.has(Field.COLOR) || (profile.hasTwist && !source.has(Field.RIBBON_TWIST))
                || ((profile.leadingSmooth || profile.trailingSmooth) && !source.has(Field.NORMALIZED_AGE)))
            throw new IllegalStateException("vfx_source_ribbon_current_fields_or_capacity_missing");
        // Validate before publication/count increment. Two int lanes are never
        // converted to float or inferred from row indices.
        int index=source.getInt(Field.RIBBON_ID,0),tag=source.getInt(Field.RIBBON_ID,1);
        float key=source.get(profile.sortKey,0),width=source.get(Field.RIBBON_WIDTH,0);
        float twist=profile.hasTwist?source.get(Field.RIBBON_TWIST,0):0;
        if(!Float.isFinite(key) || !Float.isFinite(width) || !Float.isFinite(twist))
            throw new IllegalStateException("vfx_source_ribbon_current_scalar_nonfinite");
        float normalized=source.has(Field.NORMALIZED_AGE)?source.get(Field.NORMALIZED_AGE,0):0;
        if(!Float.isFinite(normalized))throw new IllegalStateException("vfx_source_ribbon_current_age_nonfinite");
        for(int k=0;k<3;k++)if(!Float.isFinite(source.get(Field.POSITION,k)))
            throw new IllegalStateException("vfx_source_ribbon_current_position_nonfinite");
        for(int k=0;k<4;k++)if(!Float.isFinite(source.get(Field.COLOR,k)))
            throw new IllegalStateException("vfx_source_ribbon_current_color_nonfinite");
        for(float value:material)if(!Float.isFinite(value))
            throw new IllegalStateException("vfx_source_ribbon_current_material_nonfinite");
        float mask=material[17];
        if(mask<0 || mask>15 || mask!=(int)mask)
            throw new IllegalStateException("vfx_source_ribbon_current_material_mask_invalid");
        positions.putFloat(count*12,source.get(Field.POSITION,1));
        positions.putFloat(count*12+4,source.get(Field.POSITION,2));
        positions.putFloat(count*12+8,-source.get(Field.POSITION,0));
        identities.putInt(count*8,index);identities.putInt(count*8+4,tag);
        sortKeys.putFloat(count*4,key);
        normalizedAges.putFloat(count*4,normalized);
        attributes.putFloat(count*96,width);attributes.putFloat(count*96+4,twist);
        for(int k=0;k<4;k++)attributes.putFloat(count*96+8+k*4,source.get(Field.COLOR,k));
        for(int k=0;k<18;k++)attributes.putFloat(count*96+24+k*4,material[k]);
        count++;
    }
}
