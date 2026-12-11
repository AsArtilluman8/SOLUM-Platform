package com.solum.engine.vfx;

import java.util.Arrays;

/** Immutable source binding policy + borrowed ordering scratch, not a particle
 * simulator. UE5.1 FNiagaraRenderer::SortIndices and renderer visibility rules.
 * Particle state is never reordered/mutated; geometry consumes these indices.
 */
final class SolumVfxSourceRendererOrder {
    enum Mode { NONE, VIEW_DEPTH, VIEW_DISTANCE, CUSTOM_ASCENDING, CUSTOM_DESCENDING }
    static final class Profile {
        final Mode mode;
        final boolean onlyTranslucent;
        final SolumVfxBirthProgram.Field custom,visibility;
        final int visibilityValue;
        Profile(Mode mode,boolean onlyTranslucent,SolumVfxBirthProgram.Field custom,
                SolumVfxBirthProgram.Field visibility,int visibilityValue) {
            if(mode==null || (custom!=null && (custom.width!=1 || custom.kind!=SolumVfxBirthProgram.Kind.FLOAT))
                    || (visibility!=null && (visibility.width!=1 || visibility.kind!=SolumVfxBirthProgram.Kind.INT)))
                throw new IllegalArgumentException("vfx_source_renderer_order_binding_invalid");
            this.mode=mode;this.onlyTranslucent=onlyTranslucent;this.custom=custom;
            this.visibility=visibility;this.visibilityValue=visibilityValue;
        }
    }
    static boolean needsSort(Profile profile,boolean translucent) {
        return profile.mode!=Mode.NONE && (!profile.onlyTranslucent || translucent)
            && (!(profile.mode==Mode.CUSTOM_ASCENDING || profile.mode==Mode.CUSTOM_DESCENDING) || profile.custom!=null);
    }
    /** Source keys use unsigned uint order; particle index breaks ties only
     * for determinism. UE does not promise stable ordering for equal keys.
     * The scratch is allocated once at the owning presenter's admission.
     */
    static int prepare(Profile profile,boolean translucent,SolumVfxBirthProgram.State[] states,
            boolean[] alive,int offset,int count,SolumVfxSpacePose pose,boolean local,
            float cameraX,float cameraY,float cameraZ,float forwardX,float forwardY,float forwardZ,
            long[] scratch) {
        if(profile==null || states==null || alive==null || scratch==null || count<0 || count>scratch.length
                || offset<0 || offset>states.length-count || offset>alive.length-count)
            throw new IllegalArgumentException("vfx_source_renderer_order_inputs_invalid");
        boolean sort=needsSort(profile,translucent);
        // UE transforms the current view into simulation-local space for
        // LOCAL particles, rather than measuring scaled world-space distance.
        float vx=cameraX,vy=cameraY,vz=cameraZ,fx=forwardX,fy=forwardY,fz=forwardZ;
        if(sort && local) {
            if(pose==null || !pose.isLive())throw new IllegalStateException("vfx_source_sort_current_pose_required");
            float dx=vx-pose.positionX,dy=vy-pose.positionY,dz=vz-pose.positionZ;
            vx=(dx*pose.rightX+dy*pose.rightY+dz*pose.rightZ)/pose.sourceRightScale;
            vy=(dx*pose.upX+dy*pose.upY+dz*pose.upZ)/pose.sourceUpScale;
            vz=(dx*pose.forwardX+dy*pose.forwardY+dz*pose.forwardZ)/pose.sourceForwardScale;
            fx=(forwardX*pose.rightX+forwardY*pose.rightY+forwardZ*pose.rightZ)*pose.sourceRightScale;
            fy=(forwardX*pose.upX+forwardY*pose.upY+forwardZ*pose.upZ)*pose.sourceUpScale;
            fz=(forwardX*pose.forwardX+forwardY*pose.forwardY+forwardZ*pose.forwardZ)*pose.sourceForwardScale;
        }
        int admitted=0;
        for(int particle=0;particle<count;particle++) {
            if(!alive[offset+particle])continue;
            SolumVfxBirthProgram.State state=states[offset+particle];
            if(state==null)throw new IllegalStateException("vfx_source_sort_alive_state_missing");
            if(profile.visibility!=null && state.get(profile.visibility,0)!=profile.visibilityValue)continue;
            if(!sort) {scratch[admitted++]=particle;continue;}
            float value;
            if(profile.mode==Mode.CUSTOM_ASCENDING || profile.mode==Mode.CUSTOM_DESCENDING)
                value=state.get(profile.custom,0);
            else {
                float dx=state.get(SolumVfxBirthProgram.Field.POSITION,1)*.01f-vx;
                float dy=state.get(SolumVfxBirthProgram.Field.POSITION,2)*.01f-vy;
                float dz=-state.get(SolumVfxBirthProgram.Field.POSITION,0)*.01f-vz;
                value=profile.mode==Mode.VIEW_DISTANCE?dx*dx+dy*dy+dz*dz:dx*fx+dy*fy+dz*fz;
            }
            if(!Float.isFinite(value))throw new IllegalStateException("vfx_source_sort_key_nonfinite");
            boolean positive=profile.mode==Mode.VIEW_DEPTH || profile.mode==Mode.VIEW_DISTANCE;
            int bits=Float.floatToRawIntBits(value);
            int key=(positive || value>=0)?bits|0x80000000:~bits;
            if(profile.mode!=Mode.CUSTOM_ASCENDING)key=~key;
            scratch[admitted++]=((long)(key^0x80000000)<<32)|(particle&0xffffffffL);
        }
        if(sort)Arrays.sort(scratch,0,admitted);
        return admitted;
    }
    static int particle(long packed){return (int)packed;}
}
