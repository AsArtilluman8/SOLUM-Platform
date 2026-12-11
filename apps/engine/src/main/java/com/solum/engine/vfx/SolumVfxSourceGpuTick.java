package com.solum.engine.vfx;

import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import java.util.Arrays;

/** Bounded immutable-until-consumed snapshot of an existing SOURCE controller
 * transaction. No particle rows, spawn policy, random generator or clock. */
final class SolumVfxSourceGpuTick {
    static final int MAX_CONTROLLER_STAGES=32;
    final int[] counts=new int[MAX_CONTROLLER_STAGES],groups=new int[MAX_CONTROLLER_STAGES];
    final float[] timings=new float[MAX_CONTROLLER_STAGES*2],previousOwner=new float[3];
    final byte[] frame=new byte[288];
    private final ByteBuffer bytes=ByteBuffer.wrap(frame).order(ByteOrder.LITTLE_ENDIAN);
    private final SolumVfxBirthProgram.Context context=new SolumVfxBirthProgram.Context();
    int groupCount,executionState,sourceTick;
    float delta;
    void capture(SolumVfxBirthProgram.ContextProvider provider,SolumVfxSystem.Layer layer,
            int index,int entity,long frameId,float delta) {
        need(provider!=null&&Float.isFinite(delta)&&delta>=0,"PROVIDER_OR_DELTA");
        context.available=false;context.gpu=false;context.ownerMatricesAvailable=false;
        context.currentComponentNativeEntity=0;context.currentStepDeltaSeconds=Float.NaN;
        Arrays.fill(previousOwner,Float.NaN);
        provider.prepareSourceGpuInputs(layer.birthProgram,layer.updateProgram,frameId,index,delta,context,previousOwner);
        need(context.available&&context.gpu&&context.ownerMatricesAvailable
            &&context.currentComponentNativeEntity==entity&&context.currentStepDeltaSeconds==delta,"CURRENT_INPUTS");
        SolumVfxRuntime.SourceEmitterStep emitter=provider.currentSourceEmitter(layer.birthProgram,frameId,index);
        need(emitter!=null&&emitter.stageCount()<=MAX_CONTROLLER_STAGES,"CONTROLLER_STAGE_BUDGET");
        String identity=layer.birthProgram.sourceIdentity;
        need((identity.substring(0,identity.length()-12)+".EmitterUpdateScript").equals(emitter.sourceIdentity()),"CONTROLLER_IDENTITY");
        executionState=emitter.executionState(entity,frameId);
        need(executionState>=0&&executionState<=4,"EXECUTION_STATE");
        sourceTick=context.tickCounter;this.delta=delta;groupCount=0;
        for(int i=0;i<emitter.stageCount();i++)if(emitter.hasSpawnInfo(i)) {
            counts[groupCount]=emitter.readSpawnInfoInt(entity,frameId,i,SolumVfxRuntime.SourceEmitterStep.SpawnInfoField.COUNT);
            groups[groupCount]=emitter.readSpawnInfoInt(entity,frameId,i,SolumVfxRuntime.SourceEmitterStep.SpawnInfoField.SPAWN_GROUP);
            timings[groupCount*2]=emitter.readSpawnInfo(entity,frameId,i,SolumVfxRuntime.SourceEmitterStep.SpawnInfoField.INTERVAL_DT);
            timings[groupCount*2+1]=emitter.readSpawnInfo(entity,frameId,i,SolumVfxRuntime.SourceEmitterStep.SpawnInfoField.INTERP_START_DT);
            need(counts[groupCount]>=0,"NEGATIVE_SPAWN_COUNT");
            // Source ignores timing lanes of inactive groups; do not reject
            // unpublished inactive lanes or approximate exact int32 group IDs.
            need(counts[groupCount]==0||executionState!=0||Float.isFinite(timings[groupCount*2])
                &&Float.isFinite(timings[groupCount*2+1]),"SPAWN_TIMING");
            groupCount++;
        }
        bytes.putInt(0,0).putInt(4,sourceTick).putInt(8,context.threadId).putInt(12,0);
        put(16,context.ownerX);put(20,context.ownerY);put(24,context.ownerZ);put(28,delta);
        matrix(32,context.ownerLocalToWorld);matrix(96,context.ownerWorldToLocal);
        matrix(160,context.ownerLocalToWorldNoScale);matrix(224,context.ownerWorldToLocalNoScale);
        for(float value:previousOwner)need(Float.isFinite(value),"PREVIOUS_OWNER_UNAVAILABLE");
    }
    private void matrix(int offset,double[] source){for(int i=0;i<16;i++)put(offset+i*4,source[i]);}
    private void put(int offset,double value) {
        float narrowed=(float)value;need(Double.isFinite(value)&&Float.isFinite(narrowed),"SOURCE_FRAME_NONFINITE");bytes.putFloat(offset,narrowed);
    }
    private static void need(boolean ok,String reason) {
        if(!ok)throw new IllegalStateException("OWNER=SolumVfxSourceGpuTick REASON_CODE="+reason
            +" INPUT_STATE=CURRENT_CONTROLLER EXPECTED=COMPLETE_SOURCE_SNAPSHOT ACTUAL=UNAVAILABLE ACTION_TAKEN=REJECT_TICK");
    }
}
