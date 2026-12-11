package com.solum.engine.vfx;

import com.solum.engine.runtime.authoring.SolumCurveAssetV1;

/**
 * Engine-neutral VFX scheduler and single runtime owner.
 *
 * <p>Decoded Niagara contracts and optional Effekseer imports are data sources. Only a
 * hash-gated SOLUM backend may execute them. Unsupported and inactive paths perform no steady
 * backend work.</p>
 */
public final class SolumVfxRuntime {
    /** Component-owned storage for an original emitter stage, not a second
     * scheduler. The caller supplies source-ordered module bodies and current
     * world/controller inputs. No defaults or emission are inferred here. */
    public static final class SourceEmitterStep {
        public enum SpawnInfoField { COUNT, INTERVAL_DT, INTERP_START_DT, SPAWN_GROUP }
        private static final SolumVfxBirthProgram.Field[] RATE_INFO={
            SolumVfxBirthProgram.Field.EMITTER_SPAWN_COUNT,SolumVfxBirthProgram.Field.EMITTER_SPAWN_INTERVAL,
            SolumVfxBirthProgram.Field.EMITTER_SPAWN_INTERP_START,SolumVfxBirthProgram.Field.EMITTER_SPAWN_GROUP};
        private static final SolumVfxBirthProgram.Field[] BURST_INFO={
            SolumVfxBirthProgram.Field.EMITTER_BURST_COUNT,SolumVfxBirthProgram.Field.EMITTER_BURST_INTERVAL,
            SolumVfxBirthProgram.Field.EMITTER_BURST_INTERP_START,SolumVfxBirthProgram.Field.EMITTER_BURST_GROUP};
        public interface CurrentInputs {
            void publish(int componentEntity,long frameId,float delta,
                    SolumVfxBirthProgram.State destination,SolumVfxBirthProgram.Context context);
        }
        private final int componentEntity;
        private final SolumVfxBirthProgram[] stages;
        private SolumVfxBirthProgram[] initialStages;
        private final CurrentInputs inputs;
        private final byte[] emissionKinds;
        private final double[] emissionInfo,pendingEmissionInfo;
        private final Thread thread=Thread.currentThread();
        private final SolumVfxBirthProgram.State state=new SolumVfxBirthProgram.State();
        private final SolumVfxBirthProgram.State previous=new SolumVfxBirthProgram.State();
        private final SolumVfxBirthProgram.State pending=new SolumVfxBirthProgram.State();
        private final SolumVfxBirthProgram.Context context=new SolumVfxBirthProgram.Context();
        private final SolumVfxBirthProgram.Workspace workspace=new SolumVfxBirthProgram.Workspace();
        private long lastFrame=-1;
        private long highestCommittedFrame=-1;
        public SourceEmitterStep(int componentEntity,SolumVfxBirthProgram[] stages,CurrentInputs inputs) {
            this(componentEntity,stages,inputs,false);
        }
        public SourceEmitterStep(int componentEntity,SolumVfxBirthProgram[] stages,
                SolumVfxBirthProgram[] initialStages,CurrentInputs inputs) {
            this(componentEntity,stages,inputs,false);bindInitialStages(initialStages);
        }
        private void bindInitialStages(SolumVfxBirthProgram[] first) {
            if(first==null || first.length!=stages.length || lastFrame!=-1)
                throw new IllegalArgumentException("vfx_source_initial_stage_bundle_invalid");
            for(int i=0;i<first.length;i++) {
                SolumVfxBirthProgram a=first[i],b=stages[i];
                if(a==null || !a.updateProgram || a.gpu || !b.sourceIdentity.equals(a.sourceIdentity)
                        || !b.sourceSha256.equals(a.sourceSha256))
                    throw new IllegalArgumentException("vfx_source_initial_stage_owner_mismatch");
                for(SolumVfxBirthProgram.Field f:RATE_INFO)
                    if(a.has(f)!=b.has(f))throw new IllegalArgumentException("vfx_source_initial_spawn_info_mismatch");
                for(SolumVfxBirthProgram.Field f:BURST_INFO)
                    if(a.has(f)!=b.has(f))throw new IllegalArgumentException("vfx_source_initial_spawn_info_mismatch");
            }
            initialStages=first.clone();
        }
        private SourceEmitterStep(int componentEntity,SolumVfxBirthProgram[] stages,CurrentInputs inputs,boolean system) {
            if(componentEntity==0 || stages==null || stages.length==0 || stages.length>32 || inputs==null)
                throw new IllegalArgumentException("vfx_source_emitter_binding_missing");
            this.componentEntity=componentEntity;this.stages=stages.clone();this.inputs=inputs;
            emissionKinds=new byte[stages.length];
            emissionInfo=new double[stages.length*4];pendingEmissionInfo=new double[emissionInfo.length];
            String identity=null,sha=null;
            boolean rateHistoryBound=false;
            for(int i=0;i<this.stages.length;i++) {
                SolumVfxBirthProgram stage=this.stages[i];
                if(stage==null || !stage.updateProgram || stage.gpu || stage.sourceIdentity==null
                        || !stage.sourceIdentity.endsWith(system?".SystemUpdateScript":".EmitterUpdateScript"))
                    throw new IllegalArgumentException("vfx_source_emitter_stage_invalid");
                if(identity!=null && (!identity.equals(stage.sourceIdentity) || !sha.equals(stage.sourceSha256)))
                    throw new IllegalArgumentException("vfx_source_emitter_stage_owner_mismatch");
                identity=stage.sourceIdentity;sha=stage.sourceSha256;
                boolean rate=stage.has(SolumVfxBirthProgram.Field.EMITTER_SPAWN_COUNT);
                boolean burst=stage.has(SolumVfxBirthProgram.Field.EMITTER_BURST_COUNT);
                if(rate && burst)throw new IllegalArgumentException("vfx_source_emitter_multi_info_body_unmapped");
                // Current residual uses one canonical SpawnRemainder field.
                // Two source SpawnRate calls need separate original module
                // namespaces/history; per-call output snapshots alone cannot
                // prove that join. Reject instead of cross-feeding remainders.
                if(rate && rateHistoryBound)
                    throw new IllegalArgumentException("vfx_source_emitter_rate_history_namespace_unmapped");
                if(rate)rateHistoryBound=true;
                if(rate || burst) {
                    SolumVfxBirthProgram.Field[] fields=rate?RATE_INFO:BURST_INFO;
                    for(SolumVfxBirthProgram.Field field:fields)if(!stage.has(field))
                        throw new IllegalArgumentException("vfx_source_emitter_spawn_info_incomplete");
                    emissionKinds[i]=(byte)(rate?1:2);
                }
            }
        }
        public void step(int currentComponentEntity,long frameId,float delta) {
            if(Thread.currentThread()!=thread || currentComponentEntity!=componentEntity
                    || frameId<0 || frameId<=highestCommittedFrame || !Float.isFinite(delta) || delta<0)
                throw new IllegalStateException("vfx_source_emitter_current_frame_invalid");
            pending.copyFrom(state);
            context.available=false;context.gpu=false;
            context.currentComponentNativeEntity=componentEntity;
            context.currentParticleState=pending;context.initialParticleState=null;
            context.currentStepDeltaSeconds=delta;context.currentCurveResolver=null;
            context.ownerMatricesAvailable=false;
            inputs.publish(componentEntity,frameId,delta,pending,context);
            if(!context.available || context.gpu || context.currentComponentNativeEntity!=componentEntity
                    || context.currentParticleState!=pending || context.currentStepDeltaSeconds!=delta)
                throw new IllegalStateException("vfx_source_emitter_current_publisher_mismatch");
            for(int i=0;i<stages.length;i++) {
                try {
                    (lastFrame<0 && initialStages!=null ? initialStages[i] : stages[i]).execute(context,workspace,pending);
                } catch(IllegalArgumentException failure) {
                    throw new IllegalArgumentException("vfx_source_controller_stage_failed:owner="+sourceIdentity()
                        +":frame="+frameId+":stage="+i+":reason="+failure.getMessage(),failure);
                }
                if(emissionKinds[i]!=0) {
                    SolumVfxBirthProgram.Field[] fields=emissionKinds[i]==1?RATE_INFO:BURST_INFO;
                    for(int k=0;k<4;k++)pendingEmissionInfo[i*4+k]=fields[k].kind==SolumVfxBirthProgram.Kind.INT
                        ?pending.getInt(fields[k]):pending.get(fields[k],0);
                }
            }
            // Commit state and frame together only after every original body succeeds.
            if(lastFrame>=0)previous.copyFrom(state);
            state.copyFrom(pending);
            // UE5.1 EmitterInstance1178-1186 primes PREV to CURRENT on
            // TickCount==0; do not fabricate a zero first-frame history.
            if(lastFrame<0)previous.copyFrom(state);
            System.arraycopy(pendingEmissionInfo,0,emissionInfo,0,emissionInfo.length);
            lastFrame=frameId;
            highestCommittedFrame=frameId;
        }
        /** Source reset starts new initial history without permitting stale
         * world-frame publication. Current publisher owns the new VM random
         * stream/owner inputs; old results are unavailable immediately. */
        public void reset(int currentComponentEntity) {
            if(Thread.currentThread()!=thread || currentComponentEntity!=componentEntity)
                throw new IllegalStateException("vfx_source_controller_reset_owner_mismatch");
            state.beginSourceBirth();pending.beginSourceBirth();previous.beginSourceBirth();
            java.util.Arrays.fill(emissionInfo,0);java.util.Arrays.fill(pendingEmissionInfo,0);
            context.available=false;context.currentParticleState=null;context.initialParticleState=null;
            context.currentCurveResolver=null;context.ownerMatricesAvailable=false;
            lastFrame=-1;
        }
        /** Prepared per-call data only, NOT particle/native admission. Preserve
         * source order and each module's snapshot before another call writes
         * its namespace. The consumer must apply current execution state and
         * source spawning rules; reading this gives no execution credit. */
        public float readSpawnInfo(int currentComponentEntity,long frameId,int sourceStageIndex,SpawnInfoField field) {
            requireSpawnInfo(currentComponentEntity,frameId,sourceStageIndex,field);
            return (float)emissionInfo[sourceStageIndex*4+field.ordinal()];
        }
        /** Exact typed execution-boundary read. Count and group are source
         * int32 values, not approximate renderer floats. */
        public int readSpawnInfoInt(int currentComponentEntity,long frameId,int sourceStageIndex,SpawnInfoField field) {
            requireSpawnInfo(currentComponentEntity,frameId,sourceStageIndex,field);
            if(field!=SpawnInfoField.COUNT && field!=SpawnInfoField.SPAWN_GROUP)
                throw new IllegalArgumentException("vfx_source_emitter_spawn_info_integer_type");
            return (int)emissionInfo[sourceStageIndex*4+field.ordinal()];
        }
        private void requireSpawnInfo(int currentComponentEntity,long frameId,int sourceStageIndex,SpawnInfoField field) {
            if(Thread.currentThread()!=thread || currentComponentEntity!=componentEntity || frameId!=lastFrame
                    || lastFrame<0 || field==null || sourceStageIndex<0 || sourceStageIndex>=stages.length
                    || emissionKinds[sourceStageIndex]==0)
                throw new IllegalStateException("vfx_source_emitter_spawn_info_receipt_unavailable");
        }
        public long committedFrame() { return lastFrame; }
        public void publishParticleInputs(int currentComponentEntity,long frameId,
                SolumVfxBirthProgram.State destination) {
            if(Thread.currentThread()!=thread || currentComponentEntity!=componentEntity
                    || frameId<0 || frameId!=lastFrame || destination==null || destination==state || destination==pending)
                throw new IllegalStateException("vfx_source_particle_controller_receipt_unavailable");
            destination.publishControllerInputsFrom(state);
        }
        public void publishInterpolatedParticleInputs(int currentComponentEntity,long frameId,float alpha,
                SolumVfxBirthProgram.Field[] sourceSelectedFields,SolumVfxBirthProgram.State destination) {
            if(Thread.currentThread()!=thread || currentComponentEntity!=componentEntity
                    || frameId<0 || frameId!=lastFrame || destination==null
                    || destination==state || destination==previous || destination==pending)
                throw new IllegalStateException("vfx_source_particle_controller_history_unavailable");
            destination.interpolateControllerInputsFrom(previous,state,alpha,sourceSelectedFields);
        }
        public int stageCount() {return stages.length;}
        public boolean hasSpawnInfo(int stage) {
            if(stage<0 || stage>=stages.length)throw new IllegalArgumentException("vfx_source_emission_stage_range");
            return emissionKinds[stage]!=0;
        }
        public String sourceIdentity() {return stages[0].sourceIdentity;}
        public int executionState(int entity,long frame) {
            if(entity!=componentEntity || frame!=lastFrame || Thread.currentThread()!=thread || lastFrame<0)
                throw new IllegalStateException("vfx_source_emitter_state_receipt_unavailable");
            return state.getInt(SolumVfxBirthProgram.Field.EMITTER_EXECUTION_STATE);
        }
        public float read(SolumVfxBirthProgram.Field field,int component) {
            if(Thread.currentThread()!=thread || lastFrame<0)
                throw new IllegalStateException("vfx_source_emitter_result_unavailable");
            return state.get(field,component);
        }
    }
    /** Source SpawnInfo consumer within the existing runtime. Borrows the
     * presenter's prepared particle storage; no parallel renderer or analytic
     * birth clock. CPU regular-spawn subset only, no interpolation/events.
     * Reference parity of VM compaction/RNG remains a separate gate. */
    public static final class SourceParticleStep {
        /** Original captured UE state, NOT a live GPU execution receipt.
         * Frame row order is local to this sample; it is never temporal identity.
         * Prepared once on import, then borrowed read-only by the renderer. */
        public static final class RecordedFrame {
            public final String emitter;
            public final long captureStep;
            public final int count,stride;
            private final SolumVfxBirthProgram.Field[] fields;
            private final int[] offsets;
            private final java.nio.ByteBuffer particles;
            private final boolean hasIdentity;
            public RecordedFrame(String emitter,long captureStep,SolumVfxBirthProgram.Field[] fields,
                    int[] offsets,int stride,java.nio.ByteBuffer particles,int count) {
                if(emitter==null || !emitter.endsWith(".EmitterUpdateScript") || captureStep<0
                        || fields==null || offsets==null || (fields.length==0 && count!=0) || fields.length>256
                        || fields.length!=offsets.length || stride<(fields.length==0?0:16) || stride>4096 || stride%16!=0
                        || particles==null || !particles.isReadOnly() || particles.position()!=0
                        || particles.order()!=java.nio.ByteOrder.LITTLE_ENDIAN || count<0 || count>4096
                        || (long)count*stride!=particles.limit())
                    throw new IllegalArgumentException("vfx_recorded_particle_layout_invalid");
                boolean id=false;
                for(int i=0;i<fields.length;i++) {
                    if(fields[i]==null || !(fields[i].sourceName.startsWith("Particles.")
                            || fields[i]==SolumVfxBirthProgram.Field.ALIVE) || offsets[i]<0
                            || (long)offsets[i]*16+fields[i].width*4>stride)
                        throw new IllegalArgumentException("vfx_recorded_particle_field_invalid");
                    for(int j=0;j<i;j++)if(fields[j]==fields[i] || offsets[j]==offsets[i])
                        throw new IllegalArgumentException("vfx_recorded_particle_duplicate_field");
                    if(fields[i]==SolumVfxBirthProgram.Field.UNIQUE_ID)id=true;
                }
                this.emitter=emitter;this.captureStep=captureStep;this.count=count;this.stride=stride;
                this.fields=fields.clone();this.offsets=offsets.clone();this.hasIdentity=id;
                // Import-time freeze: asReadOnlyBuffer alone still aliases a mutable producer.
                java.nio.ByteBuffer frozen=java.nio.ByteBuffer.allocate(particles.limit()).order(java.nio.ByteOrder.LITTLE_ENDIAN);
                frozen.put(particles.duplicate());frozen.flip();
                this.particles=frozen.asReadOnlyBuffer().order(java.nio.ByteOrder.LITTLE_ENDIAN);
            }
        }
        /** One borrowed native execution owner, prepared once for this pool.
         * GPU particles remain authoritative there; the State array below is
         * only a downstream renderer mirror. CPU body execution is forbidden.
         * Diagnostic readback is not a zero-copy/performance claim. */
        public interface GpuExecutor {
            GpuFrame step(int entity,long frame,float delta,SourceEmitterStep emission,
                    int capacity,int previousAlive,long previousTotalSpawned);
            void reset();
            void close();
        }
        public static final class GpuFrame {
            public final int entity,count,bodyDispatches,stride;
            public final long frame,totalSpawned;
            public final String emitter;
            private final SolumVfxBirthProgram.Field[] fields;
            private final int[] offsets;
            private final java.nio.ByteBuffer particles;
            public GpuFrame(int entity,long frame,String emitter,SolumVfxBirthProgram.Field[] fields,
                    int[] offsets,int stride,java.nio.ByteBuffer particles,int count,long totalSpawned,int bodyDispatches) {
                if(entity==0 || frame<0 || emitter==null || fields==null || offsets==null
                        || fields.length==0 || fields.length!=offsets.length || fields.length>256
                        || stride<16 || stride>4096 || stride%16!=0 || particles==null
                        || !particles.isReadOnly() || particles.order()!=java.nio.ByteOrder.LITTLE_ENDIAN
                        || particles.position()!=0
                        || count<0 || totalSpawned<0 || totalSpawned>0xffffffffL || bodyDispatches<0
                        || (count>0 && bodyDispatches==0) || (long)count*stride>particles.limit())
                    throw new IllegalArgumentException("vfx_source_gpu_receipt_shape_invalid");
                boolean alive=false,id=false;
                for(int i=0;i<fields.length;i++) {
                    if(fields[i]==null || offsets[i]<0 || (long)offsets[i]*16+fields[i].width*4>stride)
                        throw new IllegalArgumentException("vfx_source_gpu_receipt_layout_invalid");
                    if(fields[i]==SolumVfxBirthProgram.Field.ALIVE)alive=true;
                    if(fields[i]==SolumVfxBirthProgram.Field.UNIQUE_ID)id=true;
                }
                if(!alive || !id)throw new IllegalArgumentException("vfx_source_gpu_receipt_identity_or_alive_missing");
                this.entity=entity;this.frame=frame;this.emitter=emitter;this.stride=stride;
                this.fields=fields.clone();this.offsets=offsets.clone();
                this.particles=particles.slice().asReadOnlyBuffer().order(java.nio.ByteOrder.LITTLE_ENDIAN);
                this.count=count;this.totalSpawned=totalSpawned;this.bodyDispatches=bodyDispatches;
            }
        }
        public interface Executor {
            default boolean supportsInterpolatedSpawn() {return false;}
            void update(int slot,int execIndex,int originalCount,float delta,
                    SolumVfxBirthProgram.State current,SolumVfxBirthProgram.State initial);
            default void spawnInterpolated(int slot,int execIndex,int batchCount,long totalBeforeBatch,
                    float interval,float interpolationStart,int group,float frameDelta,float spawnTime,float updateTime,
                    SolumVfxBirthProgram.State current,SolumVfxBirthProgram.State initial) {
                throw new IllegalStateException("vfx_source_interpolated_birth_executor_required");
            }
            void spawn(int slot,int execIndex,int batchCount,long totalBeforeBatch,
                    float interval,float interpolationStart,int group,
                    SolumVfxBirthProgram.State current,SolumVfxBirthProgram.State initial);
        }
        private final int entity,offset,capacity;
        private final SolumVfxBirthProgram.State[] current,initial;
        private final boolean[] occupied;
        private final long[] uniqueIds;
        private final Thread thread=Thread.currentThread();
        private long lastFrame=-1,totalSpawned;
        private boolean failed;
        private String emitterIdentity;
        private GpuExecutor gpuExecutor;
        private boolean gpuBound,recordedBound,recordedIdentityAvailable;
        private long lastRecordedStep=-1;
        public SourceParticleStep(int entity,SolumVfxBirthProgram.State[] current,
                SolumVfxBirthProgram.State[] initial,int offset,int capacity) {
            if(entity==0 || current==null || initial==null || current==initial || offset<0 || capacity<1
                    || capacity>4096 || offset>current.length-capacity || offset>initial.length-capacity)
                throw new IllegalArgumentException("vfx_source_particle_storage_invalid");
            for(int i=offset;i<offset+capacity;i++)
                if(current[i]==null || initial[i]==null || current[i]==initial[i])
                    throw new IllegalArgumentException("vfx_source_particle_storage_alias_or_missing");
            this.entity=entity;this.current=current;this.initial=initial;this.offset=offset;this.capacity=capacity;
            occupied=new boolean[capacity];uniqueIds=new long[capacity];
        }
        public void step(int currentEntity,long frame,float delta,SourceEmitterStep emission,
                boolean interpolatedSpawn,Executor executor) {
            if(gpuBound || recordedBound || Thread.currentThread()!=thread || failed || currentEntity!=entity || frame<0 || frame<=lastFrame
                    || !Float.isFinite(delta) || delta<0 || emission==null || executor==null)
                throw new IllegalStateException("vfx_source_particle_current_dispatch_invalid");
            if(interpolatedSpawn && !executor.supportsInterpolatedSpawn())
                throw new IllegalStateException("vfx_source_interpolated_spawn_dispatch_required");
            if(emitterIdentity!=null && !emitterIdentity.equals(emission.sourceIdentity()))
                throw new IllegalStateException("vfx_source_particle_emitter_owner_mismatch");
            int execution=emission.executionState(entity,frame);
            if(execution<0 || execution>4)throw new IllegalStateException("vfx_source_particle_execution_state_unknown");
            // Validate every independent source call before mutating particles.
            for(int stage=0;stage<emission.stageCount();stage++)if(emission.hasSpawnInfo(stage)) {
                int count=emission.readSpawnInfoInt(entity,frame,stage,SourceEmitterStep.SpawnInfoField.COUNT);
                if(count==0)continue; // Source ignores unused IEEE timing of empty infos.
                float interval=emission.readSpawnInfo(entity,frame,stage,SourceEmitterStep.SpawnInfoField.INTERVAL_DT);
                float start=emission.readSpawnInfo(entity,frame,stage,SourceEmitterStep.SpawnInfoField.INTERP_START_DT);
                if(count<0 || !Float.isFinite(interval) || interval<0 || !Float.isFinite(start))
                    throw new IllegalStateException("vfx_source_particle_spawn_info_domain_unverified");
                if(interpolatedSpawn && count>0) {
                    float end=start+interval*(count-1);
                    if(!Float.isFinite(end) || !Float.isFinite(delta-start) || delta-end<0 || delta-start<0)
                        throw new IllegalStateException("vfx_source_interpolated_step_domain_unverified");
                }
            }
            emitterIdentity=emission.sourceIdentity();
            if(execution>=2) {java.util.Arrays.fill(occupied,false);lastFrame=frame;return;}
            int originalCount=aliveCount(),execIndex=0;
            try {
                // NiagaraEmitterInstance.cpp1655-1795: existing Update precedes
                // regular spawning; allocation allowance uses ORIGINAL count.
                for(int slot=0;slot<capacity;slot++)if(occupied[slot]) {
                    executor.update(slot,execIndex++,originalCount,delta,current[offset+slot],initial[offset+slot]);
                    occupied[slot]=current[offset+slot].get(SolumVfxBirthProgram.Field.ALIVE,0)!=0;
                }
                int remaining=capacity-originalCount;
                if(execution==0)for(int stage=0;stage<emission.stageCount();stage++)if(emission.hasSpawnInfo(stage)) {
                    int count=Math.min(remaining,emission.readSpawnInfoInt(entity,frame,stage,SourceEmitterStep.SpawnInfoField.COUNT));
                    if(count==0)continue;
                    float interval=emission.readSpawnInfo(entity,frame,stage,SourceEmitterStep.SpawnInfoField.INTERVAL_DT);
                    float start=emission.readSpawnInfo(entity,frame,stage,SourceEmitterStep.SpawnInfoField.INTERP_START_DT);
                    int group=emission.readSpawnInfoInt(entity,frame,stage,SourceEmitterStep.SpawnInfoField.SPAWN_GROUP);
                    long before=totalSpawned;int slot=0;
                    for(int index=0;index<count;index++) {
                        while(slot<capacity && occupied[slot])slot++;
                        if(slot==capacity)throw new IllegalStateException("vfx_source_particle_capacity_accounting_broken");
                        if(interpolatedSpawn) {
                            // Pinned NiagaraHlslTranslator2596-2601: no clamp,
                            // and initial snapshot is captured BEFORE residual
                            // update by the interpolated executor.
                            float spawnTime=start+interval*index;
                            executor.spawnInterpolated(slot,index,count,before,interval,start,group,delta,
                                spawnTime,delta-spawnTime,current[offset+slot],initial[offset+slot]);
                        } else {
                            executor.spawn(slot,index,count,before,interval,start,group,current[offset+slot],initial[offset+slot]);
                            initial[offset+slot].copyFrom(current[offset+slot]);
                        }
                        occupied[slot]=current[offset+slot].get(SolumVfxBirthProgram.Field.ALIVE,0)!=0;
                        uniqueIds[slot]=(before+index)&0xffffffffL;slot++;
                    }
                    totalSpawned=(totalSpawned+count)&0xffffffffL;remaining-=count;
                }
                lastFrame=frame;
            } catch(RuntimeException failure) {
                // Source/native callbacks are not rollbackable. Quarantine,
                // never continue a partly executed frame as a healthy effect.
                failed=true;throw failure;
            }
        }
        public void bindGpuExecutor(String sourceEmitter,GpuExecutor executor) {
            if(Thread.currentThread()!=thread || failed || lastFrame!=-1 || gpuBound || recordedBound
                    || executor==null || sourceEmitter==null || !sourceEmitter.endsWith(".EmitterUpdateScript"))
                throw new IllegalStateException("vfx_source_gpu_executor_binding_invalid");
            gpuExecutor=executor;gpuBound=true;emitterIdentity=sourceEmitter;
        }
        public void bindRecordedSource(String sourceEmitter) {
            if(Thread.currentThread()!=thread || failed || lastFrame!=-1 || gpuBound || recordedBound
                    || sourceEmitter==null || !sourceEmitter.endsWith(".EmitterUpdateScript"))
                throw new IllegalStateException("vfx_recorded_source_binding_invalid");
            recordedBound=true;emitterIdentity=sourceEmitter;
        }
        public void stepRecorded(int currentEntity,long frame,RecordedFrame sample) {
            if(Thread.currentThread()!=thread || failed || !recordedBound || gpuBound
                    || currentEntity!=entity || frame<0 || frame<=lastFrame || sample==null
                    || !emitterIdentity.equals(sample.emitter) || sample.count>capacity
                    || sample.captureStep<lastRecordedStep)
                throw new IllegalStateException("vfx_recorded_source_owner_frame_or_capacity_mismatch");
            try {
                java.util.Arrays.fill(occupied,false);
                for(int i=0;i<sample.count;i++) {
                    SolumVfxBirthProgram.State state=current[offset+i];
                    state.publishNativeParticleSnapshot(sample.fields,sample.offsets,sample.particles,i*sample.stride);
                    if(state.has(SolumVfxBirthProgram.Field.ALIVE)
                            && state.get(SolumVfxBirthProgram.Field.ALIVE,0)!=1)
                        throw new IllegalArgumentException("vfx_recorded_compacted_dead_particle");
                    // Cache rows prove current existence, not birth history or persistent IDs.
                    initial[offset+i].beginSourceBirth();
                    if(sample.hasIdentity)uniqueIds[i]=Integer.toUnsignedLong(state.getInt(SolumVfxBirthProgram.Field.UNIQUE_ID));
                    occupied[i]=true;
                }
                recordedIdentityAvailable=sample.hasIdentity;
                lastRecordedStep=sample.captureStep;lastFrame=frame;
            } catch(RuntimeException failure) {
                java.util.Arrays.fill(occupied,false);failed=true;throw failure;
            }
        }
        public void stepGpu(int currentEntity,long frame,float delta,SourceEmitterStep emission) {
            if(Thread.currentThread()!=thread || failed || recordedBound || gpuExecutor==null || currentEntity!=entity
                    || frame<0 || frame<=lastFrame || !Float.isFinite(delta) || delta<0 || emission==null
                    || !emitterIdentity.equals(emission.sourceIdentity()))
                throw new IllegalStateException("vfx_source_gpu_current_dispatch_invalid");
            emission.executionState(entity,frame); // independent current controller freshness gate
            try {
                GpuFrame receipt=gpuExecutor.step(entity,frame,delta,emission,capacity,aliveCount(),totalSpawned);
                if(receipt==null || receipt.entity!=entity || receipt.frame!=frame
                        || !emitterIdentity.equals(receipt.emitter) || receipt.count>capacity)
                    throw new IllegalStateException("vfx_source_gpu_receipt_owner_frame_or_capacity_mismatch");
                for(int i=0;i<receipt.count;i++) {
                    SolumVfxBirthProgram.State state=current[offset+i];
                    state.publishNativeParticleSnapshot(receipt.fields,receipt.offsets,receipt.particles,i*receipt.stride);
                    if(state.get(SolumVfxBirthProgram.Field.ALIVE,0)!=1)
                        throw new IllegalStateException("vfx_source_gpu_compacted_dead_particle_received");
                    uniqueIds[i]=Integer.toUnsignedLong(state.getInt(SolumVfxBirthProgram.Field.UNIQUE_ID));
                    occupied[i]=true;
                }
                java.util.Arrays.fill(occupied,receipt.count,capacity,false);
                totalSpawned=receipt.totalSpawned;lastFrame=frame;
            } catch(RuntimeException failure) {
                failed=true;throw failure; // no partial or stale frame may render
            }
        }
        public void closeGpuExecutor() {
            if(Thread.currentThread()!=thread)throw new IllegalStateException("vfx_source_particle_wrong_thread");
            if(gpuExecutor!=null) {GpuExecutor owner=gpuExecutor;gpuExecutor=null;failed=true;owner.close();}
        }
        public boolean alive(int slot) {requireSlot(slot);return !failed && occupied[slot];}
        public long uniqueId(int slot) {requireSlot(slot);if(!occupied[slot] || failed || (recordedBound && !recordedIdentityAvailable))
            throw new IllegalStateException("vfx_source_particle_id_unavailable");return uniqueIds[slot];}
        public int aliveCount() {int count=0;for(boolean value:occupied)if(value)count++;return count;}
        public long totalSpawned() {return totalSpawned;}
        public void reset() {if(Thread.currentThread()!=thread)throw new IllegalStateException("vfx_source_particle_wrong_thread");
            if(gpuBound && gpuExecutor==null)throw new IllegalStateException("vfx_source_gpu_owner_disposed");
            if(gpuExecutor!=null)gpuExecutor.reset();
            java.util.Arrays.fill(occupied,false);lastFrame=-1;lastRecordedStep=-1;totalSpawned=0;failed=false;
            if(gpuExecutor==null && !recordedBound)emitterIdentity=null;}
        private void requireSlot(int slot) {if(Thread.currentThread()!=thread || slot<0 || slot>=capacity)
            throw new IllegalStateException("vfx_source_particle_slot_invalid");}
    }
    /** Same component-owned typed transaction for original System bodies.
     * This storage neither calls emitters nor manufactures owner/scalability
     * inputs. The original source caller owns handle order and namespace joins. */
    public static final class SourceSystemStep {
        private final SourceEmitterStep transaction;
        // Unknown until the actual component receives a lifecycle action.
        // UE5.1 NiagaraSystemInstance640-661/1948 publishes the requested state
        // as Engine.Owner.ExecutionState; source SystemState owns the response.
        private int requestedExecutionState=-1;
        private SourceEmitterStep.CurrentInputs lifecycleInputs(SourceEmitterStep.CurrentInputs inputs) {
            if(inputs==null)throw new IllegalArgumentException("vfx_source_system_inputs_missing");
            return (entity,frame,delta,state,context)->{
                inputs.publish(entity,frame,delta,state,context);
                if(requestedExecutionState>=0)
                    state.publishExternalScalar(SolumVfxBirthProgram.Field.ENGINE_OWNER_EXECUTION_STATE,requestedExecutionState);
            };
        }
        public SourceSystemStep(int componentEntity,SolumVfxBirthProgram[] orderedStages,
                SourceEmitterStep.CurrentInputs inputs) {
            transaction=new SourceEmitterStep(componentEntity,orderedStages,lifecycleInputs(inputs),true);
        }
        public SourceSystemStep(int componentEntity,SolumVfxBirthProgram[] orderedStages,
                SolumVfxBirthProgram[] initialStages,SourceEmitterStep.CurrentInputs inputs) {
            transaction=new SourceEmitterStep(componentEntity,orderedStages,lifecycleInputs(inputs),true);
            transaction.bindInitialStages(initialStages);
        }
        public void requestLifecycleExecutionState(int currentComponentEntity,boolean active) {
            if(Thread.currentThread()!=transaction.thread || currentComponentEntity!=transaction.componentEntity)
                throw new IllegalStateException("vfx_source_system_lifecycle_owner_mismatch");
            // Exact ENiagaraExecutionState enum: Active=0,Inactive=1.
            // Never directly overwrite System/Emitter outputs or clear particles.
            requestedExecutionState=active?0:1;
        }
        public void step(int currentComponentEntity,long frameId,float delta) {
            transaction.step(currentComponentEntity,frameId,delta);
        }
        public long committedFrame() {return transaction.committedFrame();}
        public void reset(int currentComponentEntity) {
            transaction.reset(currentComponentEntity);requestedExecutionState=-1;
        }
        public float read(SolumVfxBirthProgram.Field field,int component) {
            return transaction.read(field,component);
        }
        /** Called by current emitter input publication AFTER this component's
         * source System stage. Never broadcast another instance or last frame. */
        public void publishSystemInputs(int currentComponentEntity,long frameId,
                SolumVfxBirthProgram.State emitterInputs) {
            requireCurrentSystemPublication(currentComponentEntity,frameId,emitterInputs);
            emitterInputs.publishSystemInputsFrom(transaction.state);
            if(transaction.state.has(SolumVfxBirthProgram.Field.ENGINE_OWNER_EXECUTION_STATE))
                emitterInputs.publishExternalScalar(SolumVfxBirthProgram.Field.ENGINE_OWNER_EXECUTION_STATE,
                    transaction.state.getInt(SolumVfxBirthProgram.Field.ENGINE_OWNER_EXECUTION_STATE));
        }
        /** Bind once, not each frame. External owner supplies emitter-specific
         * engine/DI inputs; this component's committed System map wins over any
         * stale caller snapshot. Invalid joins never invoke that publisher. */
        public SourceEmitterStep.CurrentInputs currentEmitterInputs(SourceEmitterStep.CurrentInputs external) {
            if(external==null)throw new IllegalArgumentException("vfx_source_emitter_external_inputs_missing");
            return (entity,frame,delta,state,context)->{
                requireCurrentSystemPublication(entity,frame,state);
                external.publish(entity,frame,delta,state,context);
                publishSystemInputs(entity,frame,state);
            };
        }
        private void requireCurrentSystemPublication(int currentComponentEntity,long frameId,
                SolumVfxBirthProgram.State emitterInputs) {
            if(Thread.currentThread()!=transaction.thread
                    || currentComponentEntity!=transaction.componentEntity
                    || frameId<0 || frameId!=transaction.lastFrame || emitterInputs==null)
                throw new IllegalStateException("vfx_source_system_current_publication_mismatch");
        }
    }
    /** Typed data at the original owner-call boundary. Resource/object identity
     * is supplied by the current instance, never guessed from an asset name.
     * Vector values remain UE doubles/centimetres until their actual consumer.
     */
    public enum OwnerDataKind { FLOAT, DOUBLE, BOOL, NAME, OBJECT, VECTOR3 }
    public enum OwnerDataOp { LITERAL, LINK, CURRENT, ADD_DOUBLE, MAKE_VECTOR }
    public static final class OwnerDataCell {
        public final OwnerDataKind kind;
        private final double[] numbers=new double[3];
        private Object reference;
        private boolean valid;
        private OwnerDataCell(OwnerDataKind kind) { this.kind=kind; }
        public void scalar(double value) {
            if((kind!=OwnerDataKind.FLOAT && kind!=OwnerDataKind.DOUBLE) || !Double.isFinite(value))
                throw new IllegalArgumentException("vfx_owner_data_scalar_type_or_value_invalid");
            if(kind==OwnerDataKind.FLOAT) {
                value=(float)value;
                if(!Double.isFinite(value))throw new IllegalArgumentException("vfx_owner_data_float_overflow");
            }
            numbers[0]=value;valid=true;
        }
        public void bool(boolean value) {
            if(kind!=OwnerDataKind.BOOL)throw new IllegalArgumentException("vfx_owner_data_bool_type_invalid");
            numbers[0]=value?1:0;valid=true;
        }
        public void vector(double x,double y,double z) {
            if(kind!=OwnerDataKind.VECTOR3 || !Double.isFinite(x) || !Double.isFinite(y) || !Double.isFinite(z))
                throw new IllegalArgumentException("vfx_owner_data_vector_type_or_value_invalid");
            numbers[0]=x;numbers[1]=y;numbers[2]=z;valid=true;
        }
        public void reference(Object value) {
            if((kind!=OwnerDataKind.OBJECT && kind!=OwnerDataKind.NAME)
                    || (kind==OwnerDataKind.NAME && !(value instanceof String)))
                throw new IllegalArgumentException("vfx_owner_data_reference_type_invalid");
            // An explicitly supplied null UObject is a valid native-call input.
            // Native null guards belong to the actual call, not this data layer.
            reference=value;valid=true;
        }
        public double number(int component) {
            requireValid();
            if(component<0 || component>=(kind==OwnerDataKind.VECTOR3?3:1)
                    || kind==OwnerDataKind.OBJECT || kind==OwnerDataKind.NAME)
                throw new IllegalArgumentException("vfx_owner_data_numeric_component_invalid");
            return numbers[component];
        }
        public Object reference() {
            requireValid();
            if(kind!=OwnerDataKind.OBJECT && kind!=OwnerDataKind.NAME)
                throw new IllegalArgumentException("vfx_owner_data_not_reference");
            return reference;
        }
        private void requireValid() {
            if(!valid)throw new IllegalStateException("vfx_owner_data_current_value_not_written");
        }
        private void clear() { valid=false;reference=null; }
        private void copy(OwnerDataCell source) {
            source.requireValid();
            if(kind==source.kind) {
                System.arraycopy(source.numbers,0,numbers,0,3);reference=source.reference;valid=true;
            } else if((kind==OwnerDataKind.FLOAT || kind==OwnerDataKind.DOUBLE)
                    && (source.kind==OwnerDataKind.FLOAT || source.kind==OwnerDataKind.DOUBLE)) scalar(source.number(0));
            else throw new IllegalArgumentException("vfx_owner_data_link_type_mismatch");
        }
    }
    /** Instance-local current property, pure-native or previous impure-output
     * authority. accepts declares a producer capability, not an already present
     * value. read must reject unavailable outputs and write on every invocation;
     * stale cell reuse is rejected.
     */
    public interface OwnerCurrentDataSource {
        boolean accepts(String originalPin,OwnerDataKind kind);
        void read(String originalPin,OwnerDataCell destination);
    }
    /** Current fields/native outputs of ONE admitted actor instance. This is
     * storage, not an actor registry, resource factory, scheduler or destructor.
     * The source binder provides exact declaration/output identities and aliases;
     * no asset-name lookup, implicit values or cross-instance shared fields.
     */
    public static final class OwnerInstanceData implements OwnerCurrentDataSource,AutoCloseable {
        public static final class Declaration {
            private final String identity;
            private final OwnerDataKind kind;
            private final String[] readPins;
            public Declaration(String identity,OwnerDataKind kind,String[] readPins) {
                if(identity==null || identity.isEmpty() || kind==null || readPins==null || readPins.length>1024)
                    throw new IllegalArgumentException("vfx_owner_instance_declaration_invalid");
                this.identity=identity;this.kind=kind;this.readPins=readPins.clone();
            }
        }
        private final Declaration[] declarations;
        private final OwnerDataCell[] fields;
        private final Thread thread=Thread.currentThread();
        private boolean active=true;
        public OwnerInstanceData(Declaration[] declarations) {
            if(declarations==null || declarations.length>1024)
                throw new IllegalArgumentException("vfx_owner_instance_storage_unbound");
            this.declarations=declarations.clone();fields=new OwnerDataCell[declarations.length];
            int count=0;
            for(int i=0;i<declarations.length;i++) {
                Declaration d=this.declarations[i];
                if(d==null)throw new IllegalArgumentException("vfx_owner_instance_declaration_null");
                for(int j=0;j<i;j++)if(d.identity.equals(this.declarations[j].identity))
                    throw new IllegalArgumentException("vfx_owner_instance_identity_duplicate");
                fields[i]=new OwnerDataCell(d.kind);
                for(int p=0;p<d.readPins.length;p++) {
                    String pin=d.readPins[p];
                    if(pin==null || pin.isEmpty() || ++count>1024)
                        throw new IllegalArgumentException("vfx_owner_instance_pin_invalid_or_budget");
                    for(int j=0;j<=i;j++) {
                        String[] previous=this.declarations[j].readPins;
                        int limit=j==i?p:previous.length;
                        for(int k=0;k<limit;k++)if(pin.equals(previous[k]))
                            throw new IllegalArgumentException("vfx_owner_instance_read_pin_duplicate");
                    }
                }
            }
        }
        private void requireCurrent() {
            if(!active || Thread.currentThread()!=thread)
                throw new IllegalStateException("vfx_owner_instance_wrong_thread_or_released");
        }
        private int identitySlot(String identity) {
            for(int i=0;i<declarations.length;i++)if(declarations[i].identity.equals(identity))return i;
            throw new IllegalArgumentException("vfx_owner_instance_identity_unbound:"+identity);
        }
        private int pinSlot(String pin) {
            for(int i=0;i<declarations.length;i++)for(String current:declarations[i].readPins)
                if(current.equals(pin))return i;
            return -1;
        }
        public boolean accepts(String originalPin,OwnerDataKind kind) {
            requireCurrent();int i=pinSlot(originalPin);return i>=0 && fields[i].kind==kind;
        }
        public void read(String originalPin,OwnerDataCell destination) {
            requireCurrent();int i=pinSlot(originalPin);
            if(i<0 || destination==null)throw new IllegalArgumentException("vfx_owner_instance_read_unbound");
            destination.copy(fields[i]);
        }
        /** Publish a native object output only after its actual factory succeeded. */
        public void publishReference(String identity,Object current) {
            requireCurrent();fields[identitySlot(identity)].reference(current);
        }
        /** Source VariableSet copies a resolved current cell; does not retain the
         * resolver's scratch cell, which is cleared at the next invocation. */
        public void assign(String identity,OwnerDataCell current) {
            requireCurrent();if(current==null)throw new IllegalArgumentException("vfx_owner_instance_value_missing");
            fields[identitySlot(identity)].copy(current);
        }
        public void close() {
            if(Thread.currentThread()!=thread)throw new IllegalStateException("vfx_owner_instance_close_wrong_thread");
            if(!active)return;active=false;for(OwnerDataCell cell:fields)cell.clear();
        }
    }
    public static final class OwnerDataInstruction {
        private final String pin;
        private final OwnerDataKind kind;
        private final OwnerDataOp op;
        private final String[] arguments;
        private final double[] literal;
        private final Object reference;
        public OwnerDataInstruction(String pin,OwnerDataKind kind,OwnerDataOp op,
                String[] arguments,double[] literal,Object reference) {
            if(pin==null || pin.isEmpty() || kind==null || op==null || arguments==null)
                throw new IllegalArgumentException("vfx_owner_data_instruction_unbound");
            this.pin=pin;this.kind=kind;this.op=op;this.arguments=arguments.clone();
            this.literal=literal==null?new double[0]:literal.clone();this.reference=reference;
        }
    }
    /** One admitted owner's data resolver, not another world/Blueprint manager.
     * Immutable indexed graph and scratch are prepared once; no frame-loop
     * maps/copies/allocations. Each call resolves current inputs anew. Pure
     * inputs share one value only within that invocation, not across frames.
     */
    public static final class BoundOwnerData implements OwnerFloatInputs,AutoCloseable {
        private final OwnerDataInstruction[] code;
        private final OwnerDataCell[] values;
        private final int[][] arguments;
        private final byte[] states;
        private final OwnerCurrentDataSource current;
        private final Thread thread=Thread.currentThread();
        private boolean active=true;
        private int depth;
        public BoundOwnerData(OwnerDataInstruction[] code,OwnerCurrentDataSource current) {
            if(code==null || code.length>1024 || current==null)
                throw new IllegalArgumentException("vfx_owner_data_program_unbound_or_over_budget");
            this.code=code.clone();this.current=current;
            values=new OwnerDataCell[code.length];arguments=new int[code.length][];states=new byte[code.length];
            for(int i=0;i<code.length;i++) {
                OwnerDataInstruction row=this.code[i];
                if(row==null)throw new IllegalArgumentException("vfx_owner_data_instruction_null");
                for(int j=0;j<i;j++)if(row.pin.equals(this.code[j].pin))
                    throw new IllegalArgumentException("vfx_owner_data_pin_duplicate");
                values[i]=new OwnerDataCell(row.kind);
            }
            for(int i=0;i<code.length;i++) {
                OwnerDataInstruction row=this.code[i];int count=row.arguments.length;
                if(count!=(row.op==OwnerDataOp.LINK?1:row.op==OwnerDataOp.ADD_DOUBLE?2:
                        row.op==OwnerDataOp.MAKE_VECTOR?3:0))
                    throw new IllegalArgumentException("vfx_owner_data_instruction_arity_invalid");
                if((row.op==OwnerDataOp.ADD_DOUBLE && row.kind!=OwnerDataKind.DOUBLE)
                        || (row.op==OwnerDataOp.MAKE_VECTOR && row.kind!=OwnerDataKind.VECTOR3))
                    throw new IllegalArgumentException("vfx_owner_data_intrinsic_result_type_invalid");
                if(row.op==OwnerDataOp.CURRENT && !current.accepts(row.pin,row.kind))
                    throw new IllegalArgumentException("vfx_owner_data_current_producer_unbound:"+row.pin);
                arguments[i]=new int[count];
                for(int j=0;j<count;j++) {
                    int slot=slot(row.arguments[j]);arguments[i][j]=slot;
                    OwnerDataKind source=this.code[slot].kind;
                    if(row.op==OwnerDataOp.LINK) {
                        if(source!=row.kind && !numeric(source,row.kind))
                            throw new IllegalArgumentException("vfx_owner_data_link_type_mismatch");
                    } else if(source!=OwnerDataKind.DOUBLE)
                        throw new IllegalArgumentException("vfx_owner_data_intrinsic_input_type_invalid");
                }
                if(row.op==OwnerDataOp.LITERAL)assignLiteral(row,values[i]);
                else if(row.literal.length!=0 || row.reference!=null)
                    throw new IllegalArgumentException("vfx_owner_data_nonliteral_has_default");
            }
            // Detect even an unvisited cycle before any current world action.
            for(int i=0;i<code.length;i++)visit(i);
            java.util.Arrays.fill(states,(byte)0);
        }
        private static boolean numeric(OwnerDataKind a,OwnerDataKind b) {
            return (a==OwnerDataKind.DOUBLE || a==OwnerDataKind.FLOAT)
                && (b==OwnerDataKind.DOUBLE || b==OwnerDataKind.FLOAT);
        }
        private static void assignLiteral(OwnerDataInstruction row,OwnerDataCell value) {
            int width=row.kind==OwnerDataKind.VECTOR3?3:
                row.kind==OwnerDataKind.OBJECT || row.kind==OwnerDataKind.NAME?0:1;
            if(row.literal.length!=width || (width>0 && row.reference!=null))
                throw new IllegalArgumentException("vfx_owner_data_literal_shape_invalid");
            if(row.kind==OwnerDataKind.VECTOR3)value.vector(row.literal[0],row.literal[1],row.literal[2]);
            else if(row.kind==OwnerDataKind.OBJECT || row.kind==OwnerDataKind.NAME)value.reference(row.reference);
            else if(row.kind==OwnerDataKind.BOOL) {
                if(row.literal[0]!=0 && row.literal[0]!=1)
                    throw new IllegalArgumentException("vfx_owner_data_literal_bool_invalid");
                value.bool(row.literal[0]==1);
            } else value.scalar(row.literal[0]);
        }
        private void visit(int at) {
            if(states[at]==1)throw new IllegalArgumentException("vfx_owner_data_cycle");
            if(states[at]==2)return;
            if(depth>=64)throw new IllegalArgumentException("vfx_owner_data_dependency_depth_budget");
            depth++;states[at]=1;
            for(int a:arguments[at])visit(a);
            states[at]=2;depth--;
        }
        private int slot(String pin) {
            for(int i=0;i<code.length;i++)if(code[i].pin.equals(pin))return i;
            throw new IllegalArgumentException("vfx_owner_data_dependency_unbound:"+pin);
        }
        private void requireCurrent() {
            if(Thread.currentThread()!=thread || !active)
                throw new IllegalStateException("vfx_owner_data_wrong_thread_or_released");
        }
        private OwnerDataCell resolve(int at) {
            requireCurrent();
            if(states[at]==2)return values[at];
            OwnerDataInstruction row=code[at];OwnerDataCell value=values[at];
            if(row.op!=OwnerDataOp.LITERAL)value.clear();
            for(int a:arguments[at])resolve(a);
            switch(row.op) {
                case CURRENT:current.read(row.pin,value);requireCurrent();value.requireValid();break;
                case LINK:value.copy(values[arguments[at][0]]);break;
                case ADD_DOUBLE:value.scalar(values[arguments[at][0]].number(0)+values[arguments[at][1]].number(0));break;
                case MAKE_VECTOR:value.vector(values[arguments[at][0]].number(0),
                    values[arguments[at][1]].number(0),values[arguments[at][2]].number(0));break;
                case LITERAL:break;
                default:throw new IllegalArgumentException("vfx_owner_data_operation_unimplemented");
            }
            states[at]=2;return value;
        }
        /** Call once immediately before resolving a native call's input set.
         * Returned cells are scratch owned here; do not retain across calls.
         */
        public void beginInvocation() { requireCurrent();java.util.Arrays.fill(states,(byte)0); }
        public OwnerDataCell read(String originalPin) { requireCurrent();return resolve(slot(originalPin)); }
        public boolean hasPin(String pin) {
            requireCurrent();for(OwnerDataInstruction row:code)if(row.pin.equals(pin))return true;return false;
        }
        public boolean hasFloat(String output) {
            requireCurrent();
            for(OwnerDataInstruction row:code)if(row.pin.equals(output))
                return row.kind==OwnerDataKind.FLOAT || row.kind==OwnerDataKind.DOUBLE;
            return false;
        }
        public float readFloat(String output) {
            beginInvocation();OwnerDataCell value=read(output);
            if(!hasFloat(output))throw new IllegalArgumentException("vfx_owner_data_not_scalar");
            float result=(float)value.number(0);
            if(!Float.isFinite(result))throw new IllegalArgumentException("vfx_owner_data_float_overflow");
            return result;
        }
        public void close() {
            if(Thread.currentThread()!=thread)throw new IllegalStateException("vfx_owner_data_close_wrong_thread");
            active=false;for(OwnerDataCell value:values)value.clear();
        }
    }
    /** Actual native action authority. This receives typed current data, not
     * Editor defaults or a Java "executed" receipt. Native null guards, resource
     * creation/output publication, world acceptance and original then-resume
     * stay in the concrete action. No automatic continuation is fabricated.
     */
    public interface OwnerTypedNativePort {
        boolean accepts(String node,String operation,String input);
        void execute(String node,String operation,String input,BoundOwnerData data,BoundOwnerExecution owner);
        default void bindOwner(BoundOwnerExecution owner) { }
        default void invalidated() { }
    }
    /** A current source component's actual controller boundary. Implementations
     * must check instance/resource ownership and native readiness here. This is
     * not a replacement controller: Deactivate must stop emission gracefully,
     * not call HeroComponent.deactivate (which hides the renderable immediately).
     */
    public interface OwnerComponentLifecycleTarget {
        void requireCurrent(BoundOwnerExecution owner);
        void activate(boolean reset);
        void deactivate();
    }
    public static final class OwnerLifecycleCall {
        private final String node,operation,input,receiver,reset,then;
        public OwnerLifecycleCall(String node,String operation,String input,String receiver,String reset,String then) {
            if(node==null || node.isEmpty() || input==null || input.isEmpty()
                    || receiver==null || receiver.isEmpty() || then==null || then.isEmpty()
                    || !("Activate".equals(operation) && reset!=null && !reset.isEmpty()
                        || "Deactivate".equals(operation) && reset==null))
                throw new IllegalArgumentException("vfx_owner_lifecycle_call_unbound");
            this.node=node;this.operation=operation;this.input=input;
            this.receiver=receiver;this.reset=reset;this.then=then;
        }
    }
    /** Native action consumer behind canonical OwnerNativeDataActions. Source
     * pins are resolved each invocation; no import-time receiver or Reset guess.
     * A missing actual controller rejects before any side effect/then callback.
     */
    public static final class OwnerLifecycleActions implements OwnerTypedNativePort {
        private final OwnerLifecycleCall[] calls;
        private BoundOwnerExecution owner;
        public OwnerLifecycleActions(OwnerLifecycleCall[] calls) {
            if(calls==null || calls.length>64)throw new IllegalArgumentException("vfx_owner_lifecycle_budget");
            this.calls=calls.clone();
            for(int i=0;i<this.calls.length;i++) {
                if(this.calls[i]==null)throw new IllegalArgumentException("vfx_owner_lifecycle_call_missing");
                for(int j=0;j<i;j++)if(this.calls[i].input.equals(this.calls[j].input))
                    throw new IllegalArgumentException("vfx_owner_lifecycle_call_duplicate");
            }
        }
        private OwnerLifecycleCall find(String node,String operation,String input) {
            for(OwnerLifecycleCall call:calls)if(call.node.equals(node) && call.operation.equals(operation)
                    && call.input.equals(input))return call;
            return null;
        }
        public boolean accepts(String node,String operation,String input){return find(node,operation,input)!=null;}
        public void bindOwner(BoundOwnerExecution current) {
            if(current==null || owner!=null)throw new IllegalArgumentException("vfx_owner_lifecycle_owner_invalid");
            current.requireCurrent();for(OwnerLifecycleCall call:calls)current.routeSlot(call.then);
            owner=current;
        }
        public void execute(String node,String operation,String input,BoundOwnerData data,BoundOwnerExecution current) {
            if(current==null || current!=owner)throw new IllegalStateException("vfx_owner_lifecycle_foreign_owner");
            current.requireCurrent();OwnerLifecycleCall call=find(node,operation,input);
            if(call==null)throw new IllegalArgumentException("vfx_owner_lifecycle_call_unknown");
            OwnerDataCell receiver=data.read(call.receiver);
            if(receiver.kind!=OwnerDataKind.OBJECT || !(receiver.reference() instanceof OwnerComponentLifecycleTarget))
                throw new IllegalStateException("vfx_owner_lifecycle_current_controller_unavailable");
            OwnerComponentLifecycleTarget target=(OwnerComponentLifecycleTarget)receiver.reference();
            boolean reset=false;
            if(call.reset!=null) {
                OwnerDataCell value=data.read(call.reset);
                if(value.kind!=OwnerDataKind.BOOL)throw new IllegalStateException("vfx_owner_lifecycle_reset_type");
                reset=value.number(0)!=0;
            }
            target.requireCurrent(current);
            if(call.reset!=null)target.activate(reset);else target.deactivate();
            current.resume(call.then);
        }
        public void invalidated(){owner=null;}
    }
    public static final class OwnerNativeDataCall {
        private final String node,operation,input;
        private final String[] dataPins;
        public OwnerNativeDataCall(String node,String operation,String input,String[] dataPins) {
            if(node==null || node.isEmpty() || operation==null || operation.isEmpty()
                    || input==null || input.isEmpty() || dataPins==null || dataPins.length>64)
                throw new IllegalArgumentException("vfx_owner_native_data_call_unbound");
            this.node=node;this.operation=operation;this.input=input;this.dataPins=dataPins.clone();
            for(int i=0;i<dataPins.length;i++) {
                if(this.dataPins[i]==null || this.dataPins[i].isEmpty())
                    throw new IllegalArgumentException("vfx_owner_native_data_pin_unbound");
                for(int j=0;j<i;j++)if(this.dataPins[i].equals(this.dataPins[j]))
                    throw new IllegalArgumentException("vfx_owner_native_data_pin_duplicate");
            }
        }
    }
    /** Prepared once per source owner. Validate all demanded current call inputs
     * before any native side effect; admission of one operation is not admission
     * of unknown siblings. The existing owner exec dispatcher invalidates the
     * graph on action/data failure and prevents stale latent continuations.
     */
    public static final class OwnerNativeDataActions implements OwnerExecutionPort {
        private final OwnerNativeDataCall[] calls;
        private final BoundOwnerData data;
        private final OwnerTypedNativePort nativePort;
        private BoundOwnerExecution owner;
        public OwnerNativeDataActions(OwnerNativeDataCall[] calls,BoundOwnerData data,OwnerTypedNativePort nativePort) {
            if(calls==null || calls.length>512 || data==null || nativePort==null)
                throw new IllegalArgumentException("vfx_owner_native_data_actions_unbound");
            this.calls=calls.clone();this.data=data;this.nativePort=nativePort;
            for(int i=0;i<calls.length;i++) {
                OwnerNativeDataCall call=this.calls[i];
                if(call==null || !nativePort.accepts(call.node,call.operation,call.input))
                    throw new IllegalArgumentException("vfx_owner_native_data_current_action_missing");
                for(int j=0;j<i;j++)if(call.input.equals(this.calls[j].input))
                    throw new IllegalArgumentException("vfx_owner_native_data_call_duplicate");
                for(String pin:call.dataPins)if(!data.hasPin(pin))
                    throw new IllegalArgumentException("vfx_owner_native_data_input_missing:"+pin);
            }
        }
        private OwnerNativeDataCall call(String node,String operation,String input) {
            for(OwnerNativeDataCall row:calls)
                if(row.node.equals(node) && row.operation.equals(operation) && row.input.equals(input))return row;
            return null;
        }
        public boolean accepts(String node,String operation,String input) { return call(node,operation,input)!=null; }
        public void bindOwner(BoundOwnerExecution owner) {
            if(owner==null || this.owner!=null)throw new IllegalArgumentException("vfx_owner_native_data_cross_instance_binding");
            this.owner=owner;nativePort.bindOwner(owner);
        }
        public void execute(String node,String operation,String input,BoundOwnerExecution owner) {
            if(this.owner!=owner || owner==null)throw new IllegalArgumentException("vfx_owner_native_data_foreign_owner");
            owner.requireCurrent();OwnerNativeDataCall call=call(node,operation,input);
            if(call==null)throw new IllegalArgumentException("vfx_owner_native_data_call_unknown");
            data.beginInvocation();
            for(String pin:call.dataPins)data.read(pin);
            nativePort.execute(node,operation,input,data,owner);
        }
        public void invalidated() {
            // Both resources must invalidate even if a concrete native cleanup fails.
            try { nativePort.invalidated(); } finally { data.close();owner=null; }
        }
    }
    /** Current owner handlers resolve admitted typed source data and native guards.
     * A latent handler schedules its actual world action and resumes the original
     * output later; execute returning does NOT imply then/completed execution.
     */
    public interface OwnerExecutionPort {
        boolean accepts(String node, String operation, String input);
        void execute(String node, String operation, String input, BoundOwnerExecution execution);
        /** Once, after all graph/handler admission. Never starts source events. */
        default void bindOwner(BoundOwnerExecution execution) { }
        /** Cancel pending instance callbacks before current owner resources are released. */
        default void invalidated() { }
    }
    public static final class OwnerVariableSetBinding {
        private final String node,input,member,value,then;
        public OwnerVariableSetBinding(String node,String input,String member,String value,String then) {
            if(node==null || node.isEmpty() || input==null || input.isEmpty() || member==null || member.isEmpty()
                    || value==null || value.isEmpty() || then==null || then.isEmpty())
                throw new IllegalArgumentException("vfx_owner_variable_set_binding_invalid");
            this.node=node;this.input=input;this.member=member;this.value=value;this.then=then;
        }
    }
    /** Exact self-member assignments in the existing owner dispatcher. Other
     * native actions remain mandatory; a setter never admits an unknown sibling.
     * Source binder must reject external/linked target contexts for this port.
     */
    public static final class OwnerVariableSetActions implements OwnerExecutionPort {
        private final OwnerVariableSetBinding[] bindings;
        private final OwnerInstanceData fields;
        private final BoundOwnerData values;
        private final OwnerExecutionPort nativeActions;
        private BoundOwnerExecution owner;
        public OwnerVariableSetActions(OwnerVariableSetBinding[] bindings,OwnerInstanceData fields,
                BoundOwnerData values,OwnerExecutionPort nativeActions) {
            if(bindings==null || bindings.length>512 || fields==null || values==null || nativeActions==null)
                throw new IllegalArgumentException("vfx_owner_variable_set_unbound");
            this.bindings=bindings.clone();this.fields=fields;this.values=values;this.nativeActions=nativeActions;
            for(int i=0;i<bindings.length;i++) {
                OwnerVariableSetBinding b=this.bindings[i];
                if(b==null || !values.hasPin(b.value))throw new IllegalArgumentException("vfx_owner_variable_set_value_unbound");
                fields.requireCurrent();fields.identitySlot(b.member);
                for(int j=0;j<i;j++)if(b.input.equals(this.bindings[j].input))
                    throw new IllegalArgumentException("vfx_owner_variable_set_call_duplicate");
            }
        }
        private OwnerVariableSetBinding find(String node,String operation,String input) {
            if(!"K2Node_VariableSet".equals(operation))return null;
            for(OwnerVariableSetBinding b:bindings)if(b.node.equals(node) && b.input.equals(input))return b;
            return null;
        }
        public boolean accepts(String node,String operation,String input) {
            return find(node,operation,input)!=null || nativeActions.accepts(node,operation,input);
        }
        public void bindOwner(BoundOwnerExecution current) {
            if(current==null || owner!=null)throw new IllegalArgumentException("vfx_owner_variable_set_owner_invalid");
            for(OwnerVariableSetBinding b:bindings)current.routeSlot(b.then);
            nativeActions.bindOwner(current);owner=current;
        }
        public void execute(String node,String operation,String input,BoundOwnerExecution current) {
            if(owner!=current || current==null)throw new IllegalStateException("vfx_owner_variable_set_foreign_owner");
            current.requireCurrent();OwnerVariableSetBinding b=find(node,operation,input);
            if(b==null) {nativeActions.execute(node,operation,input,current);return;}
            values.beginInvocation();fields.assign(b.member,values.read(b.value));current.resume(b.then);
        }
        public void invalidated() {
            try {nativeActions.invalidated();}finally {values.close();owner=null;}
        }
    }
    /** Admitted original data-output producers, not serialized sink pin defaults. */
    public interface OwnerFloatInputs {
        boolean hasFloat(String output);
        float readFloat(String output);
    }
    /** One bound import instance, not a world registry or clock. Actor lifecycle
     * supplies source exec outputs and world/component phases separately.
     */
    public static final class BoundOwnerProgram implements AutoCloseable {
        private final BoundOwnerExecution execution;
        private final OwnerTimelineActions timelines;
        private final OwnerDelayActions delays;
        public BoundOwnerProgram(BoundOwnerExecution execution,OwnerTimelineActions timelines,
                OwnerDelayActions delays) {
            if(execution==null || timelines==null || delays==null
                    || timelines.owner!=execution || delays.owner!=execution)
                throw new IllegalArgumentException("vfx_owner_program_cross_instance_binding");
            execution.requireCurrent();
            this.execution=execution;this.timelines=timelines;this.delays=delays;
        }
        public void resumeSourceOutput(String originalOutput) { execution.resume(originalOutput); }
        public void stepTimeline(String originalNode,long worldFrame,float componentElapsed) {
            timelines.step(originalNode,worldFrame,componentElapsed);
        }
        public void stepLatents(long worldFrame,float worldElapsed) { delays.step(worldFrame,worldElapsed); }
        public long delaysScheduled() { return delays.scheduled(); }
        public long delayContinuations() { return delays.completed(); }
        public void close() { execution.close(); }
    }
    /** The current instance's authoritative properties; owns revision/lifetime truth.
     * Source declaration GUID/name/type must all match. No name-only or sibling
     * actor lookup, import-time captured values or fallback editor defaults.
     */
    public interface OwnerRealMemberSource {
        boolean hasReal(String memberGuid,String memberName,boolean sourceDouble);
        double readReal(String memberGuid,String memberName,boolean sourceDouble);
    }
    public static final class OwnerRealMemberBinding {
        private final String output,guid,name;
        private final boolean sourceDouble;
        public OwnerRealMemberBinding(String output,String guid,String name,boolean sourceDouble) {
            if(output==null || output.isEmpty() || guid==null || !guid.matches("[0-9A-Fa-f]{32}")
                    || guid.equals("00000000000000000000000000000000") || name==null || name.isEmpty())
                throw new IllegalArgumentException("vfx_owner_real_member_source_identity_invalid");
            this.output=output;this.guid=guid;this.name=name;this.sourceDouble=sourceDouble;
        }
    }
    /** Current scalar data inputs from source member producers into native float
     * call parameters. Source Blueprint doubles narrow only at the call boundary;
     * values are read on each invocation, never cached as a sink pin default.
     */
    public static final class OwnerFloatMemberInputs implements OwnerFloatInputs {
        private final OwnerRealMemberBinding[] bindings;
        private final OwnerRealMemberSource source;
        private final Thread ownerThread=Thread.currentThread();
        public OwnerFloatMemberInputs(OwnerRealMemberBinding[] bindings,OwnerRealMemberSource source) {
            if(bindings==null || bindings.length>64 || source==null)
                throw new IllegalArgumentException("vfx_owner_real_member_provider_missing");
            this.bindings=bindings.clone();this.source=source;
            for(int i=0;i<bindings.length;i++) {
                OwnerRealMemberBinding row=this.bindings[i];
                if(row==null || !source.hasReal(row.guid,row.name,row.sourceDouble))
                    throw new IllegalArgumentException("vfx_owner_real_member_current_property_unbound");
                for(int j=0;j<i;j++)if(row.output.equals(this.bindings[j].output))
                    throw new IllegalArgumentException("vfx_owner_real_member_output_duplicate");
            }
        }
        private OwnerRealMemberBinding binding(String output) {
            if(Thread.currentThread()!=ownerThread)
                throw new IllegalStateException("vfx_owner_real_member_wrong_thread");
            for(OwnerRealMemberBinding row:bindings)if(row.output.equals(output))return row;
            return null;
        }
        public boolean hasFloat(String output) {
            OwnerRealMemberBinding row=binding(output);
            return row!=null && source.hasReal(row.guid,row.name,row.sourceDouble);
        }
        public float readFloat(String output) {
            OwnerRealMemberBinding row=binding(output);
            if(row==null || !source.hasReal(row.guid,row.name,row.sourceDouble))
                throw new IllegalStateException("vfx_owner_real_member_unknown_or_stale");
            double value=source.readReal(row.guid,row.name,row.sourceDouble);
            float result=(float)value;
            if(!Double.isFinite(value) || !Float.isFinite(result))
                throw new IllegalArgumentException("vfx_owner_real_member_float_boundary_nonfinite");
            return result;
        }
    }
    /** Construction-time join of source Timeline component to this current owner. */
    public interface OwnerTimelineFactory {
        boolean supports(String originalNode);
        BoundOwnerTimeline bind(String originalNode,BoundOwnerExecution owner);
    }
    public static final class OwnerTimelineControlAction {
        private final String node,input;
        private final OwnerTimelineControl control;
        public OwnerTimelineControlAction(String node,String input,OwnerTimelineControl control) {
            if(node==null || node.isEmpty() || input==null || input.isEmpty() || control==null)
                throw new IllegalArgumentException("vfx_owner_timeline_control_unbound");
            this.node=node;this.input=input;this.control=control;
        }
    }
    /** Native Timeline control dispatch into the existing canonical track executor.
     * The same Timeline component may have several control pins; it is constructed
     * once per source node/current owner, not once per control or per frame.
     * Current component ticks remain supplied by the world in source tick group.
     */
    public static final class OwnerTimelineActions implements OwnerExecutionPort {
        private final OwnerTimelineControlAction[] actions;
        private final String[] nodes;
        private final int[] componentSlots;
        private final BoundOwnerTimeline[] timelines;
        private final long[] frames;
        private final OwnerTimelineFactory factory;
        private final OwnerExecutionPort nativeActions;
        private BoundOwnerExecution owner;
        private int count;
        public OwnerTimelineActions(OwnerTimelineControlAction[] actions,OwnerTimelineFactory factory,
                OwnerExecutionPort nativeActions) {
            if(actions==null || actions.length>64 || factory==null || nativeActions==null)
                throw new IllegalArgumentException("vfx_owner_timeline_control_handlers_missing");
            this.actions=actions.clone();this.factory=factory;this.nativeActions=nativeActions;
            nodes=new String[actions.length];timelines=new BoundOwnerTimeline[actions.length];
            componentSlots=new int[actions.length];frames=new long[actions.length];
            for(int i=0;i<actions.length;i++) {
                OwnerTimelineControlAction a=this.actions[i];
                if(a==null || !factory.supports(a.node))
                    throw new IllegalArgumentException("vfx_owner_timeline_component_unbound");
                for(int j=0;j<i;j++)if(a.input.equals(this.actions[j].input))
                    throw new IllegalArgumentException("vfx_owner_timeline_control_duplicate");
                int slot=-1;
                for(int j=0;j<count;j++)if(nodes[j].equals(a.node))slot=j;
                if(slot<0) { slot=count++;nodes[slot]=a.node;frames[slot]=Long.MIN_VALUE; }
                componentSlots[i]=slot;
            }
        }
        private int controlSlot(String node,String input) {
            for(int i=0;i<actions.length;i++)if(actions[i].node.equals(node)
                    && actions[i].input.equals(input))return i;
            return -1;
        }
        public boolean accepts(String node,String operation,String input) {
            return "K2Node_Timeline".equals(operation)?controlSlot(node,input)>=0
                :nativeActions.accepts(node,operation,input);
        }
        public void bindOwner(BoundOwnerExecution current) {
            if(owner!=null || current==null)throw new IllegalStateException("vfx_owner_timeline_owner_already_bound");
            for(OwnerTimelineControlAction a:actions) {
                boolean found=false;
                for(OwnerExecutionInput in:current.inputs)if(in.input.equals(a.input)
                        && in.node.equals(a.node) && in.operation.equals("K2Node_Timeline"))found=true;
                if(!found)throw new IllegalArgumentException("vfx_owner_timeline_callsite_not_in_owner");
            }
            for(int i=0;i<count;i++) {
                timelines[i]=factory.bind(nodes[i],current);
                if(timelines[i]==null)throw new IllegalArgumentException("vfx_owner_timeline_factory_no_component");
            }
            nativeActions.bindOwner(current);owner=current;
        }
        public void execute(String node,String operation,String input,BoundOwnerExecution current) {
            if(owner==null || current!=owner)throw new IllegalStateException("vfx_owner_timeline_wrong_owner");
            owner.requireCurrent();
            if(!"K2Node_Timeline".equals(operation)) {
                nativeActions.execute(node,operation,input,current);return;
            }
            int i=controlSlot(node,input);
            if(i<0)throw new IllegalArgumentException("vfx_owner_timeline_control_unknown");
            timelines[componentSlots[i]].control(actions[i].control);
        }
        public void step(String originalNode,long currentWorldFrame,float sourceComponentElapsed) {
            if(owner==null)throw new IllegalStateException("vfx_owner_timeline_current_owner_missing");
            owner.requireCurrent();
            int slot=-1;
            for(int i=0;i<count;i++)if(nodes[i].equals(originalNode))slot=i;
            if(slot<0 || currentWorldFrame<0 || currentWorldFrame<frames[slot]
                    || !Float.isFinite(sourceComponentElapsed) || sourceComponentElapsed<0)
                throw new IllegalArgumentException("vfx_owner_timeline_current_component_tick_invalid");
            if(currentWorldFrame==frames[slot])return;
            frames[slot]=currentWorldFrame;
            try { timelines[slot].step(sourceComponentElapsed); }
            catch(RuntimeException failure) { owner.invalidatePreserving(failure);throw failure; }
        }
        public void invalidated() {
            for(int i=0;i<count;i++)timelines[i]=null;
            nativeActions.invalidated();
        }
    }
    public static final class OwnerDelayAction {
        private final String node, guid, input, completed, durationOutput;
        private final float duration;
        private OwnerDelayAction(String node,String guid,String input,String completed,
                float duration,String durationOutput) {
            if(node==null || node.isEmpty() || guid==null || !guid.matches("[0-9A-Fa-f]{32}")
                    || guid.equals("00000000000000000000000000000000")
                    || input==null || input.isEmpty() || completed==null || completed.isEmpty()
                    || !Float.isFinite(duration) || (durationOutput!=null && durationOutput.isEmpty()))
                throw new IllegalArgumentException("vfx_owner_delay_source_binding_invalid");
            this.node=node;this.guid=guid;this.input=input;this.completed=completed;
            this.duration=duration;this.durationOutput=durationOutput;
        }
        public static OwnerDelayAction literal(String node,String guid,String input,
                String completed,float duration) {
            return new OwnerDelayAction(node,guid,input,completed,duration,null);
        }
        public static OwnerDelayAction currentOutput(String node,String guid,String input,
                String completed,String durationOutput) {
            if(durationOutput==null)throw new IllegalArgumentException("vfx_owner_delay_producer_missing");
            return new OwnerDelayAction(node,guid,input,completed,0,durationOutput);
        }
    }
    /** Instance-local source Delay execution, not another world clock/manager.
     * Matching UE5.1 DelayAction.h / KismetSystemLibrary.cpp: repeat while pending
     * is ignored, Duration is captured at invocation, completion is deferred to
     * the actual world's latent update (including zero/negative Duration).
     * LatentActionManager.cpp removes ALL completed actions before invoking links.
     * Original source NodeGuid keys are compiled SOLUM call-site identities, scoped
     * to this one callback owner; the Editor LatentInfo.UUID=-1 is NOT executed.
     * Current world caller MUST provide its once-per-frame latent phase and delta,
     * not the presenter's clamped delta. Cross-action same-frame UE native-map
     * iteration order needs a separate compiled-UUID parity proof.
     */
    public static final class OwnerDelayActions implements OwnerExecutionPort {
        private final OwnerDelayAction[] actions;
        private final OwnerFloatInputs values;
        private final OwnerExecutionPort nativeActions;
        private final float[] remaining;
        private final boolean[] pending;
        private final int[] finishedSlots;
        private BoundOwnerExecution owner;
        private long worldFrame=Long.MIN_VALUE,scheduled,completed;
        private boolean updating;
        public OwnerDelayActions(OwnerDelayAction[] actions,OwnerFloatInputs values,
                OwnerExecutionPort nativeActions) {
            if(actions==null || actions.length>64 || nativeActions==null)
                throw new IllegalArgumentException("vfx_owner_delay_handlers_missing");
            this.actions=actions.clone();this.values=values;this.nativeActions=nativeActions;
            remaining=new float[actions.length];pending=new boolean[actions.length];
            finishedSlots=new int[actions.length];
            for(int i=0;i<actions.length;i++) {
                OwnerDelayAction a=this.actions[i];
                if(a==null || (a.durationOutput!=null
                        && (values==null || !values.hasFloat(a.durationOutput))))
                    throw new IllegalArgumentException("vfx_owner_delay_current_duration_unbound");
                for(int j=0;j<i;j++)if(a.guid.equalsIgnoreCase(this.actions[j].guid)
                        || a.input.equals(this.actions[j].input) || a.node.equals(this.actions[j].node))
                    throw new IllegalArgumentException("vfx_owner_delay_callsite_duplicate");
            }
        }
        private int slot(String node,String input) {
            for(int i=0;i<actions.length;i++)if(actions[i].node.equals(node)
                    && actions[i].input.equals(input))return i;
            return -1;
        }
        public boolean accepts(String node,String operation,String input) {
            return "Delay".equals(operation)?slot(node,input)>=0:nativeActions.accepts(node,operation,input);
        }
        public void bindOwner(BoundOwnerExecution current) {
            if(owner!=null || current==null)throw new IllegalStateException("vfx_owner_delay_owner_already_bound");
            for(OwnerDelayAction a:actions) {
                current.routeSlot(a.completed);
                boolean found=false;
                for(OwnerExecutionInput in:current.inputs)if(in.input.equals(a.input)
                        && in.node.equals(a.node) && in.operation.equals("Delay"))found=true;
                if(!found)throw new IllegalArgumentException("vfx_owner_delay_callsite_not_in_owner");
            }
            nativeActions.bindOwner(current);owner=current;
        }
        public void execute(String node,String operation,String input,BoundOwnerExecution current) {
            if(current!=owner || owner==null)throw new IllegalStateException("vfx_owner_delay_wrong_callback_owner");
            owner.requireCurrent();
            if(!"Delay".equals(operation)) { nativeActions.execute(node,operation,input,current);return; }
            int i=slot(node,input);
            if(i<0)throw new IllegalArgumentException("vfx_owner_delay_callsite_unknown");
            OwnerDelayAction a=actions[i];
            float duration=a.durationOutput==null?a.duration:values.readFloat(a.durationOutput);
            if(!Float.isFinite(duration))throw new IllegalArgumentException("vfx_owner_delay_duration_nonfinite");
            if(!pending[i]) { remaining[i]=duration;pending[i]=true;scheduled++; }
        }
        /** The actual world's latent phase calls this once for this owner.
         * No timer thread, wall-clock inference, actor launch or per-frame allocation.
         */
        public void step(long currentWorldFrame,float sourceWorldElapsed) {
            if(owner==null)throw new IllegalStateException("vfx_owner_delay_current_owner_missing");
            owner.requireCurrent();
            if(currentWorldFrame<0 || currentWorldFrame<worldFrame || updating
                    || !Float.isFinite(sourceWorldElapsed) || sourceWorldElapsed<0)
                throw new IllegalArgumentException("vfx_owner_delay_world_update_invalid");
            if(currentWorldFrame==worldFrame)return;
            worldFrame=currentWorldFrame;updating=true;
            try {
                int count=0;
                for(int i=0;i<actions.length;i++)if(pending[i]) {
                    remaining[i]-=sourceWorldElapsed;
                    if(remaining[i]<=0) { pending[i]=false;finishedSlots[count++]=i; }
                }
                for(int j=0;j<count && owner.active;j++) {
                    completed++;
                    owner.resume(actions[finishedSlots[j]].completed);
                }
            } finally { updating=false; }
        }
        public long scheduled() { return scheduled; }
        public long completed() { return completed; }
        public void invalidated() {
            for(int i=0;i<pending.length;i++)pending[i]=false;
            nativeActions.invalidated();
        }
    }
    public static final class OwnerExecutionInput {
        private final String input, node, operation;
        private final String[] sequenceOutputs;
        /** Non-null outputs means a source Sequence, in original saved pin order. */
        public OwnerExecutionInput(String input, String node, String operation, String[] outputs) {
            if (input==null || input.isEmpty() || node==null || node.isEmpty()
                    || operation==null || operation.isEmpty() || (outputs!=null && outputs.length>64))
                throw new IllegalArgumentException("vfx_owner_exec_input_invalid");
            if("K2Node_ExecutionSequence".equals(operation)!=(outputs!=null))
                throw new IllegalArgumentException("vfx_owner_exec_control_operation_mismatch");
            this.input=input;this.node=node;this.operation=operation;
            sequenceOutputs=outputs==null?null:outputs.clone();
        }
    }
    public static final class OwnerExecutionRoute {
        private final String output;
        private final String[] targets;
        public OwnerExecutionRoute(String output, String[] targets) {
            if (output==null || output.isEmpty() || targets==null || targets.length>64)
                throw new IllegalArgumentException("vfx_owner_exec_route_invalid");
            this.output=output;this.targets=targets.clone();
        }
    }
    /** Exact exec-edge mechanism inside the canonical Runtime, not a Blueprint
     * data VM, actor registry or latent world manager. Full current handlers must
     * be admitted before launch. No implicit native completion, guessed timer,
     * synthetic BeginPlay, per-call allocation or asset-name routing.
     * UE5.1 Sequence uses saved Node->Pins order (K2Node_ExecutionSequence.cpp).
     */
    public static final class BoundOwnerExecution implements AutoCloseable {
        private final OwnerExecutionInput[] inputs;
        private final OwnerExecutionRoute[] routes;
        private final int[][] targetSlots, sequenceSlots;
        private final OwnerExecutionPort port;
        private final Thread ownerThread=Thread.currentThread();
        private boolean active=true;
        private int depth, steps;
        public BoundOwnerExecution(OwnerExecutionInput[] inputs, OwnerExecutionRoute[] routes,
                OwnerExecutionPort port) {
            if(inputs==null || routes==null || port==null || inputs.length>512 || routes.length>512)
                throw new IllegalArgumentException("vfx_owner_exec_unbound");
            this.inputs=inputs.clone();this.routes=routes.clone();this.port=port;
            targetSlots=new int[routes.length][];sequenceSlots=new int[inputs.length][];
            for(int i=0;i<inputs.length;i++) {
                OwnerExecutionInput row=this.inputs[i];
                if(row==null)throw new IllegalArgumentException("vfx_owner_exec_input_null");
                for(int j=0;j<i;j++) if(row.input.equals(this.inputs[j].input))
                    throw new IllegalArgumentException("vfx_owner_exec_input_duplicate");
                if(row.sequenceOutputs==null && !port.accepts(row.node,row.operation,row.input))
                    throw new IllegalArgumentException("vfx_owner_exec_current_handler_missing:"+row.operation);
            }
            for(int i=0;i<routes.length;i++) {
                OwnerExecutionRoute row=this.routes[i];
                if(row==null)throw new IllegalArgumentException("vfx_owner_exec_route_null");
                for(int j=0;j<i;j++) if(row.output.equals(this.routes[j].output))
                    throw new IllegalArgumentException("vfx_owner_exec_output_duplicate");
                targetSlots[i]=new int[row.targets.length];
                for(int j=0;j<row.targets.length;j++) {
                    int slot=-1;
                    for(int k=0;k<inputs.length;k++) if(this.inputs[k].input.equals(row.targets[j]))slot=k;
                    if(slot<0)throw new IllegalArgumentException("vfx_owner_exec_target_unbound");
                    targetSlots[i][j]=slot;
                }
            }
            for(int i=0;i<inputs.length;i++) {
                String[] outputs=this.inputs[i].sequenceOutputs;
                if(outputs==null)continue;
                sequenceSlots[i]=new int[outputs.length];
                for(int j=0;j<outputs.length;j++)sequenceSlots[i][j]=routeSlot(outputs[j]);
            }
            try { port.bindOwner(this); }
            catch(RuntimeException failure) { invalidatePreserving(failure);throw failure; }
        }
        private int routeSlot(String output) {
            for(int i=0;i<routes.length;i++)if(routes[i].output.equals(output))return i;
            throw new IllegalArgumentException("vfx_owner_exec_output_unknown");
        }
        private void requireCurrent() {
            if(Thread.currentThread()!=ownerThread || !active)
                throw new IllegalStateException("vfx_owner_exec_wrong_thread_or_released");
        }
        /** Read-only lifetime guard for existing native consumers bound to this owner. */
        public void verifyCurrent() { requireCurrent(); }
        public void resume(String originalOutputPin) {
            requireCurrent();
            int slot=routeSlot(originalOutputPin);
            if(depth==0)steps=0;
            dispatch(slot);
        }
        /** Couple existing Timeline/MID execution to these exact saved exec
         * continuations. Member storage/native MID ownership stays with the
         * current actor; do not also run its old un-routed Update edge.
         * Allocate once when admitting the owner, never in a frame loop.
         */
        public OwnerTimelineInstancePort bindTimelineInstance(final OwnerTimelineInstancePort members) {
            requireCurrent();
            if(members==null)throw new IllegalArgumentException("vfx_owner_exec_members_missing");
            return new OwnerTimelineInstancePort() {
                public void writeFloat(String property,String output,float value) {
                    requireCurrent();members.writeFloat(property,output,value);
                }
                public void writeDirection(String property,boolean reverse) {
                    requireCurrent();members.writeDirection(property,reverse);
                }
                public void setMaterialScalar(String guid,String member,String parameter,float value) {
                    requireCurrent();members.setMaterialScalar(guid,member,parameter,value);
                }
                public void resume(String output) { BoundOwnerExecution.this.resume(output); }
            };
        }
        private void dispatch(int route) {
            requireCurrent();
            if(depth>=64 || ++steps>4096) {
                throw new IllegalStateException("vfx_owner_exec_budget_exceeded");
            }
            depth++;
            try {
                for(int slot:targetSlots[route]) {
                    requireCurrent();
                    OwnerExecutionInput input=inputs[slot];
                    if(sequenceSlots[slot]!=null) {
                        for(int output:sequenceSlots[slot])dispatch(output);
                    } else port.execute(input.node,input.operation,input.input,this);
                }
            } catch(RuntimeException failure) {
                // A partial failed owner chain cannot resume a stale callback.
                invalidatePreserving(failure);throw failure;
            } finally { depth--; }
        }
        /** Current actor must invalidate callbacks before native/world release. */
        public void close() {
            if(Thread.currentThread()!=ownerThread)
                throw new IllegalStateException("vfx_owner_exec_close_wrong_thread");
            invalidate();
        }
        private void invalidate() {
            if(!active)return;
            active=false;
            port.invalidated();
        }
        private void invalidatePreserving(RuntimeException cause) {
            try { invalidate(); }
            catch(RuntimeException cleanup) { if(cleanup!=cause)cause.addSuppressed(cleanup); }
        }
    }
    /** Original owner-instance property store and exec-pin dispatcher, not a renderer. */
    public interface OwnerTimelinePort {
        void writeFloat(String property, String outputPin, float value);
        void writeDirection(String property, boolean reverse);
        void resume(String outputPin);
    }
    /** Current actor-instance bridge. Resolves authored member identity to its
     * actual material instance; null-object/native call guards belong to that
     * owner. It must never silently resolve another actor's similarly named MID.
     */
    public interface OwnerTimelineInstancePort extends OwnerTimelinePort {
        void setMaterialScalar(String memberGuid, String memberName, String parameter, float value);
    }
    public static final class OwnerTimelineScalarAction {
        private final String memberGuid, memberName, parameter, valueOutput, continuation;
        public OwnerTimelineScalarAction(String memberGuid, String memberName, String parameter,
                String valueOutput, String continuation) {
            if (memberGuid==null || !memberGuid.matches("[0-9A-Fa-f]{32}")
                    || memberName==null || memberName.isEmpty() || parameter==null || parameter.isEmpty()
                    || valueOutput==null || valueOutput.isEmpty() || continuation==null || continuation.isEmpty())
                throw new IllegalArgumentException("vfx_owner_scalar_action_unbound");
            this.memberGuid=memberGuid; this.memberName=memberName; this.parameter=parameter;
            this.valueOutput=valueOutput; this.continuation=continuation;
        }
    }
    /** Executes the translated immediate MID Update calls once, then resumes
     * their original then-edges. Other callbacks remain with the owner dispatcher.
     * This is instance-local binding, not a Blueprint VM or another world manager.
     */
    public static final class OwnerTimelineScalarDispatcher implements OwnerTimelinePort {
        private final String update;
        private final String[] outputs;
        private final float[] values;
        private final boolean[] available;
        private final OwnerTimelineScalarAction[] actions;
        private final int[] valueSlots;
        private final OwnerTimelineInstancePort instance;
        public OwnerTimelineScalarDispatcher(String update, String[] outputs,
                OwnerTimelineScalarAction[] actions, OwnerTimelineInstancePort instance) {
            if (update==null || update.isEmpty() || outputs==null || outputs.length<1
                    || outputs.length>64 || actions==null || actions.length>64 || instance==null)
                throw new IllegalArgumentException("vfx_owner_scalar_dispatch_unbound");
            this.update=update; this.instance=instance;
            this.outputs=outputs.clone(); this.actions=actions.clone();
            values=new float[outputs.length]; available=new boolean[outputs.length];
            valueSlots=new int[actions.length];
            for(int i=0;i<this.outputs.length;i++) {
                if(this.outputs[i]==null || this.outputs[i].isEmpty())
                    throw new IllegalArgumentException("vfx_owner_scalar_output_unbound");
                for(int j=0;j<i;j++) if(this.outputs[i].equals(this.outputs[j]))
                    throw new IllegalArgumentException("vfx_owner_scalar_output_duplicate");
            }
            for(int i=0;i<this.actions.length;i++) {
                OwnerTimelineScalarAction action=this.actions[i]; int slot=-1;
                if(action==null)throw new IllegalArgumentException("vfx_owner_scalar_action_null");
                for(int j=0;j<this.outputs.length;j++) if(this.outputs[j].equals(action.valueOutput))slot=j;
                if(slot<0)throw new IllegalArgumentException("vfx_owner_scalar_value_unbound");
                valueSlots[i]=slot;
            }
        }
        public void writeFloat(String property, String outputPin, float value) {
            if(!Float.isFinite(value))throw new IllegalArgumentException("vfx_owner_scalar_value_nonfinite");
            int slot=-1;
            for(int i=0;i<outputs.length;i++) if(outputs[i].equals(outputPin))slot=i;
            if(slot<0)throw new IllegalArgumentException("vfx_owner_scalar_track_unknown");
            values[slot]=value; available[slot]=true;
            instance.writeFloat(property,outputPin,value);
        }
        public void writeDirection(String property, boolean reverse) { instance.writeDirection(property,reverse); }
        public void resume(String outputPin) {
            if(!update.equals(outputPin)) { instance.resume(outputPin); return; }
            // Validate all inputs before any call; do not substitute editor pin defaults.
            for(int slot:valueSlots) if(!available[slot])
                throw new IllegalStateException("vfx_owner_scalar_current_value_missing");
            for(int i=0;i<actions.length;i++) {
                OwnerTimelineScalarAction action=actions[i];
                instance.setMaterialScalar(action.memberGuid,action.memberName,action.parameter,values[valueSlots[i]]);
                instance.resume(action.continuation);
            }
        }
    }
    public static final class OwnerTimelineTrack {
        private final String property, output;
        private final SolumCurveAssetV1 curve;
        public OwnerTimelineTrack(String property, String output, SolumCurveAssetV1 curve) {
            if (property == null || property.isEmpty() || output == null || output.isEmpty()
                    || curve == null)
                throw new IllegalArgumentException("vfx_owner_timeline_track_binding_missing");
            this.property=property; this.output=output; this.curve=curve;
        }
    }
    /** Instance-local binding of accepted saved tracks to canonical timeline execution.
     * No normalized particle age, inferred material receiver, synthetic activation
     * or per-frame allocation. Owner ports must resolve the original saved pins.
     */
    public static final class BoundOwnerTimeline implements OwnerTimelineSink {
        private final OwnerTimelineState state;
        private final OwnerTimelineTrack[] tracks;
        private final OwnerTimelinePort port;
        private final String direction, update, finished;
        public BoundOwnerTimeline(float length, boolean autoplay, String direction,
                String update, String finished, OwnerTimelineTrack[] tracks, OwnerTimelinePort port) {
            if (tracks == null || tracks.length == 0 || tracks.length > 64 || port == null
                    || direction == null || direction.isEmpty() || update == null || update.isEmpty()
                    || finished == null || finished.isEmpty())
                throw new IllegalArgumentException("vfx_owner_timeline_ports_unbound");
            this.tracks=tracks.clone();
            for (OwnerTimelineTrack track : this.tracks) if (track == null)
                throw new IllegalArgumentException("vfx_owner_timeline_track_null");
            this.port=port; this.direction=direction; this.update=update; this.finished=finished;
            state=new OwnerTimelineState(length,0,1,false,autoplay);
        }
        public void control(OwnerTimelineControl operation) { state.control(operation,this); }
        /** Source component delta already includes the owning world's dilation. */
        public void step(float sourceComponentDelta) { state.step(sourceComponentDelta,this); }
        public void writeTracks(float position, boolean reverse) {
            for (OwnerTimelineTrack track : tracks)
                port.writeFloat(track.property,track.output,track.curve.sample(position));
            port.writeDirection(direction,reverse);
        }
        public void update() { port.resume(update); }
        public void finished() { port.resume(finished); }
    }
    /** UE5.1.1 FTimeline finite non-loop owner subset, not a particle clock.
     * Exact source: Timeline.cpp, bd14f12b6ec2153ef168a4ae958be8f68d3cd68b.
     * Track/resource bindings and caller activation still belong to the imported
     * owner program. Availability of this primitive does not admit that program.
     */
    public enum OwnerTimelineControl { PLAY, PLAY_FROM_START, REVERSE, REVERSE_FROM_END, STOP }
    public interface OwnerTimelineSink {
        /** Source vector/float/color track values and property writes, in source order. */
        void writeTracks(float position, boolean reverse);
        void update();
        void finished();
    }
    public static final class OwnerTimelineState {
        private final float length;
        private float position, playRate;
        private boolean reverse, playing;
        public OwnerTimelineState(float length, float position, float playRate,
                boolean reverse, boolean playing) {
            if (!Float.isFinite(length) || length < 0 || !Float.isFinite(position)
                    || !Float.isFinite(playRate))
                throw new IllegalArgumentException("vfx_owner_timeline_current_inputs_invalid");
            this.length=length; this.position=position; this.playRate=playRate;
            this.reverse=reverse; this.playing=playing;
        }
        public float position() { return position; }
        public boolean playing() { return playing; }
        public boolean reverse() { return reverse; }
        public void control(OwnerTimelineControl operation, OwnerTimelineSink sink) {
            if (operation == null || sink == null)
                throw new IllegalArgumentException("vfx_owner_timeline_control_binding_missing");
            switch (operation) {
                case PLAY: reverse=false; playing=true; break;
                case PLAY_FROM_START:
                    // SetPlaybackPosition(0,false) still writes tracks + Update,
                    // BEFORE Play changes direction/playing. No timeline events.
                    position=0; sink.writeTracks(position,reverse); sink.update();
                    reverse=false; playing=true; break;
                case REVERSE: reverse=true; playing=true; break;
                case REVERSE_FROM_END:
                    position=length; sink.writeTracks(position,reverse); sink.update();
                    reverse=true; playing=true; break;
                case STOP: playing=false; break;
            }
        }
        public void step(float sourceDeltaSeconds, OwnerTimelineSink sink) {
            if (!Float.isFinite(sourceDeltaSeconds) || sink == null)
                throw new IllegalArgumentException("vfx_owner_timeline_tick_binding_invalid");
            if (!playing) return;
            float effective=sourceDeltaSeconds*(reverse ? -playRate : playRate);
            float next=position+effective;
            if (!Float.isFinite(effective) || !Float.isFinite(next))
                throw new IllegalArgumentException("vfx_owner_timeline_tick_overflow");
            boolean ended=false;
            if (effective>0) {
                if (next>length) { next=length; ended=true; }
            } else if (next<0) { next=0; ended=true; }
            if (ended) playing=false; // Stop BEFORE the terminal Update callback.
            position=next;
            sink.writeTracks(position,reverse);
            sink.update();
            if (ended) sink.finished(); // Equality is NOT Finished; no extra frame clamp.
        }
    }
    private static final int SHARED_EVENT_BATCH = 16;
    private static final int WORLD_EFFECT_DEDUP_CAPACITY = 32;
    private enum Phase { IDLE, FRAME_OPEN, RELEASED }

    private final SolumVfxContract contract;
    private final SolumVfxRuntimeState state;
    private SolumVfxBackend backend;
    private SolumVfxFrameContext frameContext;
    private float frameCameraUpX=Float.NaN,frameCameraUpY=Float.NaN,frameCameraUpZ=Float.NaN;
    private Phase phase = Phase.IDLE;
    private boolean backendFrameOpen;
    private boolean backendActive;
    private boolean frameHadVisibleDraw;
    private boolean frameSimulationActive;
    private boolean frameBackendError;
    private boolean backendFaultLatched;
    private long frameId;
    private float frameDeltaSeconds;
    private boolean frameRuntimeActive;
    private SolumVfxSceneQuery frameSceneQuery;
    private float frameCameraX;
    private float frameCameraY;
    private float frameCameraZ;
    private float frameCameraForwardX;
    private float frameCameraForwardY;
    private float frameCameraForwardZ = -1.0f;
    private float frameAmbientFogR;
    private float frameAmbientFogG;
    private float frameAmbientFogB;
    private String firstRejection = "";
    private SolumVfxWorldEffectSink worldEffectSink;
    private long lastWorldEffectEventRevision = Long.MIN_VALUE;
    private String lastWorldEffectSystemId = "none";
    private final long[] worldEffectEventRevisions = new long[WORLD_EFFECT_DEDUP_CAPACITY];
    private final String[] worldEffectSystemIds = new String[WORLD_EFFECT_DEDUP_CAPACITY];
    private int worldEffectDedupCursor;
    private final SolumVfxEventChannel.Record[] sharedEventScratch = sharedEventScratch();

    public SolumVfxRuntime(SolumVfxContract contract, SolumVfxRuntimeState state) {
        this.contract = contract == null
            ? SolumVfxContract.unavailable("contract_null") : contract;
        if (state == null) throw new IllegalArgumentException("vfx_runtime_state_missing");
        this.state = state;
        state.contractStatus = this.contract.getStatus();
        state.manifestStatus = this.contract.getManifestStatus();
        state.sourceGateStatus = this.contract.getSourceGateStatus();
        state.contractSystems = this.contract.systemCount();
        state.contractFailure = this.contract.getFailureReason();
    }

    public void setBackend(SolumVfxBackend nextBackend) {
        requireIdle("vfx_backend_change_during_frame");
        if (phase == Phase.RELEASED) {
            throw new IllegalStateException("vfx_runtime_released");
        }
        if (backend == nextBackend) {
            if (backendFaultLatched) {
                throw new IllegalStateException("vfx_fault_requires_new_backend");
            }
            return;
        }
        String nextBackendId = nextBackend == null
            ? "UNBOUND" : canonicalBackendId(nextBackend.getName());
        releaseCurrentBackend("backend_replaced");
        backend = nextBackend;
        backendFaultLatched = false;
        state.backendFaultLatched = false;
        state.backend = nextBackendId;
        state.backendDiagnosticStatus = nextBackend == null
            ? "none" : safeBackendStatus(nextBackend.diagnosticStatus());
        syncBackendMetrics();
        state.backendLastErrorClass = "none";
        state.backendLastErrorMessage = "none";
    }

    /** Optional authority boundary. A missing sink is an explicit rejection, never world mutation. */
    public void setWorldEffectSink(SolumVfxWorldEffectSink sink) {
        requireIdle("vfx_world_effect_sink_change_during_frame");
        worldEffectSink = sink;
    }

    public void beginFrame(float deltaSeconds) {
        beginFrame(state.frameCount + 1L, deltaSeconds, true);
    }

    public void beginFrame(SolumVfxFrameContext context) {
        beginFrame(
            context == null ? state.frameCount + 1L : context.frameId,
            context == null ? 0.0f : context.deltaSeconds,
            context != null && context.runtimeActive);
        frameContext = context;
    }

    /** Allocation-free Environment entry; typed context is created only for accepted work. */
    public void beginFrame(
            long requestedFrameId,
            float deltaSeconds,
            boolean runtimeActive,
            SolumVfxSceneQuery sceneQuery,
            float cameraX,
            float cameraY,
            float cameraZ,
            float cameraForwardX,
            float cameraForwardY,
            float cameraForwardZ) {
        beginFrame(
            requestedFrameId, deltaSeconds, runtimeActive, sceneQuery,
            cameraX, cameraY, cameraZ,
            cameraForwardX, cameraForwardY, cameraForwardZ,
            0.0f, 0.0f, 0.0f);
    }

    public void beginFrame(
            long requestedFrameId,
            float deltaSeconds,
            boolean runtimeActive,
            SolumVfxSceneQuery sceneQuery,
            float cameraX,
            float cameraY,
            float cameraZ,
            float cameraForwardX,
            float cameraForwardY,
            float cameraForwardZ,
            float ambientFogR,
            float ambientFogG,
            float ambientFogB) {
        beginFrame(requestedFrameId, deltaSeconds, runtimeActive);
        frameSceneQuery = sceneQuery;
        frameCameraX = finite(cameraX);
        frameCameraY = finite(cameraY);
        frameCameraZ = finite(cameraZ);
        frameCameraForwardX = finite(cameraForwardX);
        frameCameraForwardY = finite(cameraForwardY);
        frameCameraForwardZ = finite(cameraForwardZ);
        frameAmbientFogR = finiteNonNegative(ambientFogR);
        frameAmbientFogG = finiteNonNegative(ambientFogG);
        frameAmbientFogB = finiteNonNegative(ambientFogB);
    }

    /** Current camera snapshot,including roll;legacy overloads keep up unavailable. */
    public void beginFrame(long requestedFrameId,float deltaSeconds,boolean runtimeActive,
            SolumVfxSceneQuery sceneQuery,float cameraX,float cameraY,float cameraZ,
            float cameraForwardX,float cameraForwardY,float cameraForwardZ,
            float cameraUpX,float cameraUpY,float cameraUpZ,
            float ambientFogR,float ambientFogG,float ambientFogB) {
        beginFrame(requestedFrameId,deltaSeconds,runtimeActive,sceneQuery,cameraX,cameraY,cameraZ,
            cameraForwardX,cameraForwardY,cameraForwardZ,ambientFogR,ambientFogG,ambientFogB);
        frameCameraUpX=cameraUpX;frameCameraUpY=cameraUpY;frameCameraUpZ=cameraUpZ;
    }

    /** Allocation-free frame open until an accepted request actually reaches a backend. */
    public void beginFrame(long requestedFrameId, float deltaSeconds, boolean runtimeActive) {
        if (phase == Phase.RELEASED) {
            throw new IllegalStateException("vfx_runtime_released");
        }
        requireIdle("vfx_frame_already_open");
        frameId = Math.max(0L, requestedFrameId);
        frameDeltaSeconds = finiteDelta(deltaSeconds);
        frameRuntimeActive = runtimeActive;
        frameContext = null;
        frameCameraUpX=frameCameraUpY=frameCameraUpZ=Float.NaN;
        frameSceneQuery = null;
        frameCameraX = 0.0f;
        frameCameraY = 0.0f;
        frameCameraZ = 0.0f;
        frameCameraForwardX = 0.0f;
        frameCameraForwardY = 0.0f;
        frameCameraForwardZ = -1.0f;
        frameAmbientFogR = 0.0f;
        frameAmbientFogG = 0.0f;
        frameAmbientFogB = 0.0f;
        phase = Phase.FRAME_OPEN;
        state.lifecycle = "FRAME_OPEN";
        state.frameCount++;
        state.requestedSystem = "none";
        state.requestedIntensity = 0.0f;
        state.requestedParticles = 0;
        state.requestedSystems = 0;
        state.sourceAttemptedParticles = 0;
        state.acceptedParticles = 0;
        state.spawnedParticles = 0;
        state.aliveParticles = 0;
        state.visibleParticles = 0;
        state.culledParticles = 0;
        state.droppedParticles = 0;
        state.uploadBytes = 0L;
        state.drawCalls = 0;
        state.backendCpuNanos = 0L;
        state.actualSystem = "none";
        state.actualParticles = 0;
        state.actualSystems = 0;
        state.executionStatus = frameRuntimeActive
            ? "OFF_ZERO_BACKEND_WORK" : "OFF_RUNTIME_DISABLED";
        state.lastDispatchStatus = "none";
        state.sharedEventsThisFrame = 0;
        firstRejection = "";
        state.lastRejection = "none";
        backendFrameOpen = false;
        frameHadVisibleDraw = false;
        frameSimulationActive = false;
        frameBackendError = false;
    }

    /** Compatibility wrapper while Environment converts to typed requests. */
    public void request(
            String systemId,
            float intensity,
            int particleBudget,
            long eventId,
            float windX,
            float windZ,
            float ignoredDeltaSeconds) {
        requestParticle(new SolumVfxParticleRequest(
            systemId, intensity, particleBudget, eventId, windX, windZ));
    }

    /** Avoids constructing typed requests for the common zero-weather frame. */
    public void requestParticle(
            String systemId,
            float intensity,
            int requestedParticles,
            long eventId,
            float windX,
            float windZ) {
        requireFrameOpen();
        if (!Float.isFinite(intensity) || intensity <= 0.0001f
                || requestedParticles <= 0) {
            return;
        }
        requestParticle(new SolumVfxParticleRequest(
            systemId, intensity, requestedParticles, eventId, windX, windZ));
    }

    /** Exact UDW weather inputs; allocation is deferred until the request is active. */
    public void requestParticle(
            String systemId,
            float intensity,
            int requestedParticles,
            long eventId,
            float windX,
            float windZ,
            float windIntensity,
            float windDirectionX,
            float windDirectionZ) {
        requireFrameOpen();
        if (!Float.isFinite(intensity) || intensity <= 0.0001f
                || requestedParticles <= 0) {
            return;
        }
        requestParticle(new SolumVfxParticleRequest(
            systemId,
            systemId,
            eventId >= 0L
                ? SolumVfxParticleRequest.ONE_SHOT
                : SolumVfxParticleRequest.CONTINUOUS,
            intensity,
            requestedParticles,
            eventId,
            windX,
            windZ,
            true,
            windIntensity,
            windDirectionX,
            windDirectionZ));
    }

    public void requestParticle(SolumVfxParticleRequest request) {
        requireFrameOpen();
        if (request == null || request.isOff()) return;

        if (!containsSystem(state.requestedSystem, request.systemId)) {
            state.requestedSystems++;
            state.requestedSystem = appendSystem(state.requestedSystem, request.systemId);
        }
        state.requestedIntensity = Math.max(state.requestedIntensity, request.intensity);
        state.requestedParticles =
            saturatedAdd(state.requestedParticles, request.requestedParticles);

        if (!frameRuntimeActive) {
            reject("OFF_RUNTIME_DISABLED");
            return;
        }
        SolumVfxContract.SystemDefinition untypedDefinition =
            contract.find(request.systemId);
        SolumVfxContract.SystemDefinition definition =
            contract.findParticleSystem(request.systemId);
        if (definition == null) {
            reject(untypedDefinition == null
                ? "REJECTED_CONTRACT_SYSTEM_MISSING_" + safeId(request.systemId)
                : "REJECTED_PARTICLE_ROUTE_INVALID_" + safeId(request.systemId));
            return;
        }
        if (!definition.isDispatchable()) {
            reject("FAIL_CLOSED_" + definition.id + "_" + definition.runtimeStatus);
            return;
        }
        if (backend == null) {
            reject("BLOCKED_BACKEND_UNBOUND_" + definition.id);
            return;
        }
        if (backendFaultLatched) {
            reject("BLOCKED_BACKEND_FAULT_LATCHED_" + definition.id);
            return;
        }
        try {
            if (!definition.backendId.equals(canonicalBackendId(backend.getName()))) {
                reject("BLOCKED_BACKEND_IDENTITY_MISMATCH_" + definition.id);
                return;
            }
            if (!backend.supports(definition)) {
                reject("BLOCKED_BACKEND_UNSUPPORTED_" + definition.id);
                return;
            }
            if (!backendFrameOpen) {
                if (frameContext == null) {
                    frameContext = new SolumVfxFrameContext(
                        frameId,
                        frameDeltaSeconds,
                        frameRuntimeActive,
                        frameSceneQuery,
                        frameCameraX,
                        frameCameraY,
                        frameCameraZ,
                        frameCameraForwardX,
                        frameCameraForwardY,
                        frameCameraForwardZ,
                        frameCameraUpX,frameCameraUpY,frameCameraUpZ,
                        frameAmbientFogR,
                        frameAmbientFogG,
                        frameAmbientFogB,null);
                }
                backend.beginFrame(frameContext);
                backendFrameOpen = true;
                state.backendFrames++;
            }
            SolumVfxDispatchResult result =
                backend.dispatchParticle(definition, request);
            state.backendDispatches++;
            state.backendDiagnosticStatus = safeBackendStatus(
                backend.diagnosticStatus());
            syncBackendMetrics();
            consumeResult(definition, result);
        } catch (Exception exception) {
            failBackend(exception);
        }
    }

    /** Canonical Hero path. It shares this runtime/backend/frame owner with weather VFX. */
    public void requestHero(SolumVfxHeroRequest request) {
        requestHero(request, null);
    }

    /** Same admission, frame, impact and fault path; only renderer resources differ. */
    public void requestHero(SolumVfxHeroRequest request, SolumVfxBackend.HeroComponent component) {
        requireFrameOpen();
        if (request == null || request.isOff()) return;
        final String systemId = request.recipe.system == null
            ? "VfxSystemMissing" : request.recipe.system.id;
        if (!containsSystem(state.requestedSystem, systemId)) {
            state.requestedSystems++;
            state.requestedSystem = appendSystem(state.requestedSystem, systemId);
        }
        state.requestedIntensity = Math.max(
            state.requestedIntensity, request.recipe.source.intensity);
        state.requestedParticles = saturatedAdd(
            state.requestedParticles, request.recipe.maximumQuads);
        if (!frameRuntimeActive) {
            reject("OFF_RUNTIME_DISABLED_HERO");
            return;
        }
        if (backend == null) {
            reject("BLOCKED_BACKEND_UNBOUND_HERO");
            return;
        }
        if (backendFaultLatched) {
            reject("BLOCKED_BACKEND_FAULT_LATCHED_HERO");
            return;
        }
        try {
            if (component != null && !backend.ownsHeroComponent(component)) {
                reject("FAIL_CLOSED_FOREIGN_HERO_COMPONENT");
                return;
            }
            if (!(component == null ? backend.supportsHero(request.recipe) : component.supports(request.recipe))) {
                reject("FAIL_CLOSED_BACKEND_UNSUPPORTED_HERO");
                return;
            }
            ensureBackendFrameOpen();
            SolumVfxDispatchResult result = component == null
                ? backend.dispatchHero(request) : component.dispatch(request);
            state.backendDispatches++;
            SolumVfxImpactOutcome actualImpact = validatedImpactOutcome(request, result.impactOutcome);
            consumeImpactOutcome(request, actualImpact);
            emitWorldEffectIfRequested(request, actualImpact);
            state.backendDiagnosticStatus = safeBackendStatus(backend.diagnosticStatus());
            syncBackendMetrics();
            consumeResult(systemId, result);
        } catch (Exception exception) {
            failBackend(exception);
        }
    }

    /** Shared cosmetic events still execute through this runtime and the one Filament backend. */
    public void requestSharedEvents(
            SolumVfxCompiledRecipe recipe, SolumVfxEventChannel channel) {
        requireFrameOpen();
        if (recipe == null || recipe.system == null || channel == null) return;
        final String systemId = recipe.system.id;
        if (!containsSystem(state.requestedSystem, systemId)) {
            state.requestedSystems++;
            state.requestedSystem = appendSystem(state.requestedSystem, systemId);
        }
        state.sharedEventChannel = recipe.system.eventChannelId;
        state.sharedEventsPublished = channel.published();
        state.sharedEventsOverflowDropped = channel.overflowDropped();
        if (!frameRuntimeActive) {
            reject("OFF_RUNTIME_DISABLED_SHARED_EVENTS");
            return;
        }
        if (backend == null) {
            reject("BLOCKED_BACKEND_UNBOUND_SHARED_EVENTS");
            return;
        }
        if (backendFaultLatched) {
            reject("BLOCKED_BACKEND_FAULT_LATCHED_SHARED_EVENTS");
            return;
        }
        try {
            if (!backend.supportsSharedEvents(recipe)) {
                reject("FAIL_CLOSED_BACKEND_UNSUPPORTED_SHARED_EVENTS");
                return;
            }
            int count = channel.drain(sharedEventScratch, SHARED_EVENT_BATCH);
            state.sharedEventsThisFrame = count;
            state.sharedEventsConsumed = channel.consumed();
            state.requestedParticles = saturatedAdd(
                state.requestedParticles, count * Math.max(1, recipe.maximumQuads));
            ensureBackendFrameOpen();
            SolumVfxDispatchResult result =
                backend.dispatchSharedEvents(recipe, sharedEventScratch, count);
            state.backendDispatches++;
            state.backendDiagnosticStatus = safeBackendStatus(backend.diagnosticStatus());
            syncBackendMetrics();
            consumeResult(systemId, result);
        } catch (Exception exception) {
            failBackend(exception);
        }
    }

    private void consumeImpactOutcome(
            SolumVfxHeroRequest request, SolumVfxImpactOutcome outcome) {
        SolumVfxImpactOutcome actual = outcome == null ? SolumVfxImpactOutcome.NONE : outcome;
        state.lastImpactOutcome = actual.source.name() + "_" + actual.collisionStatus;
        state.lastImpactQueryCapability = actual.queryCapabilityId;
        state.lastImpactChildLayers = actual.childLayersStarted;
        state.lastImpactWorldBindings = actual.worldEffectBindingsFired;
        if (!actual.hasActualImpact()) return;
        state.v2ActualImpactOutcomes++;
        if (actual.source == SolumVfxImpactOutcome.Source.SCENE_QUERY) state.v2QueryImpactOutcomes++;
        if (actual.source == SolumVfxImpactOutcome.Source.CALLER_AUTHORITATIVE)
            state.v2AuthoritativeImpactOutcomes++;
    }

    private SolumVfxImpactOutcome validatedImpactOutcome(
            SolumVfxHeroRequest request, SolumVfxImpactOutcome outcome) {
        SolumVfxImpactOutcome actual = outcome == null ? SolumVfxImpactOutcome.NONE : outcome;
        if (!actual.hasActualImpact()) return actual;
        if (actual.impact.revision == request.eventRevision) return actual;
        state.lastImpactOutcome = "REJECTED_STALE_IMPACT_REVISION";
        state.lastImpactQueryCapability = actual.queryCapabilityId;
        state.lastImpactChildLayers = 0;
        state.lastImpactWorldBindings = 0;
        return new SolumVfxImpactOutcome(
            SolumVfxImpactOutcome.Source.NONE, null, Float.POSITIVE_INFINITY,
            actual.queryCapabilityId, "STALE_IMPACT_REVISION_EXPECTED_"
                + request.eventRevision + "_ACTUAL_" + actual.impact.revision, 0, 0);
    }

    private void emitWorldEffectIfRequested(
            SolumVfxHeroRequest request, SolumVfxImpactOutcome outcome) {
        SolumVfxImpactOutcome actual = outcome == null ? SolumVfxImpactOutcome.NONE : outcome;
        SolumVfxImpactEvent impact = actual.impact;
        SolumVfxSystem system = request.recipe.system;
        if (actual.hasActualImpact()
                && impact.authority != SolumVfxImpactEvent.Authority.GAMEPLAY) {
            state.lastWorldEffect = "SUPPRESSED_" + impact.authority.name();
            return;
        }
        if (!actual.hasActualImpact() || actual.worldEffectBindingsFired <= 0 || system == null
                || worldEffectSeen(request.eventRevision, system.id)) {
            if (actual.hasActualImpact() && system != null
                    && worldEffectSeen(request.eventRevision, system.id)) {
                state.worldEffectDuplicatesSuppressed++;
            }
            return;
        }
        for (SolumVfxSystem.Layer layer : system.layers) {
            if (!layer.enabled || !surfaceMatches(layer.surfaceFilter, impact.surface)) continue;
            for (SolumVfxSystem.EventBinding binding : layer.events) {
                state.v2EventEvaluations++;
                if (binding.trigger != SolumVfxSystem.EventTrigger.ON_COLLISION
                        || binding.action
                            != SolumVfxSystem.EventActionType.WORLD_EFFECT_REQUEST
                        || binding.worldEffectType == SolumVfxWorldEffectRequest.Type.NONE) {
                    continue;
                }
                rememberWorldEffect(request.eventRevision, system.id);
                state.v2CollisionEvents++;
                SolumVfxWorldEffectRequest worldRequest = new SolumVfxWorldEffectRequest(
                    binding.worldEffectType, system.id, request.eventRevision,
                    impact.positionX, impact.positionY, impact.positionZ,
                    impact.normalX, impact.normalY, impact.normalZ, impact.energy,
                    impact.surfaceSemanticId, impact.matterId);
                state.worldEffectRequests++;
                SolumVfxWorldEffectSink.Result result;
                try {
                    result = worldEffectSink == null
                        ? SolumVfxWorldEffectSink.Result.UNSUPPORTED
                        : worldEffectSink.request(worldRequest);
                } catch (RuntimeException sinkError) {
                    state.worldEffectRejected++;
                    state.worldEffectErrors++;
                    state.lastWorldEffect = binding.worldEffectType.name() + "_SINK_ERROR_"
                        + safeId(sinkError.getClass().getSimpleName());
                    return;
                }
                if (result == SolumVfxWorldEffectSink.Result.ACCEPTED) {
                    state.worldEffectAccepted++;
                } else {
                    state.worldEffectRejected++;
                }
                state.lastWorldEffect = binding.worldEffectType.name() + "_" + result.name();
                return; // Cosmetic duplicate bindings are coalesced per authoritative event.
            }
        }
    }

    private boolean worldEffectSeen(long eventRevision, String systemId) {
        if (systemId == null) return false;
        for (int index = 0; index < worldEffectSystemIds.length; index++) {
            if (worldEffectSystemIds[index] != null
                    && worldEffectEventRevisions[index] == eventRevision
                    && systemId.equals(worldEffectSystemIds[index])) return true;
        }
        return false;
    }

    private void rememberWorldEffect(long eventRevision, String systemId) {
        worldEffectEventRevisions[worldEffectDedupCursor] = eventRevision;
        worldEffectSystemIds[worldEffectDedupCursor] = systemId;
        worldEffectDedupCursor = (worldEffectDedupCursor + 1) % WORLD_EFFECT_DEDUP_CAPACITY;
        lastWorldEffectEventRevision = eventRevision;
        lastWorldEffectSystemId = systemId;
    }

    private static boolean surfaceMatches(
            SolumVfxSystem.SurfaceFilter filter, SolumVfxRecipe.SurfaceSemantic surface) {
        return filter == SolumVfxSystem.SurfaceFilter.ANY
            || filter.name().equals(surface == null ? "UNKNOWN" : surface.name());
    }

    public void stopHero(String reason) {
        requireIdle("vfx_hero_stop_during_frame");
        if (phase == Phase.RELEASED || backend == null) return;
        try {
            backend.deactivateHero(reason);
            state.backendDiagnosticStatus = safeBackendStatus(backend.diagnosticStatus());
        } catch (Exception exception) {
            state.backendErrors++;
            state.backendLastErrorClass = safeExceptionClass(exception);
            state.backendLastErrorMessage = safeExceptionMessage(exception);
        }
    }

    private void ensureBackendFrameOpen() throws Exception {
        if (backendFrameOpen) return;
        if (frameContext == null) {
            frameContext = new SolumVfxFrameContext(
                frameId,
                frameDeltaSeconds,
                frameRuntimeActive,
                frameSceneQuery,
                frameCameraX,
                frameCameraY,
                frameCameraZ,
                frameCameraForwardX,
                frameCameraForwardY,
                frameCameraForwardZ,
                frameCameraUpX,frameCameraUpY,frameCameraUpZ,
                frameAmbientFogR,
                frameAmbientFogG,
                frameAmbientFogB,null);
        }
        backend.beginFrame(frameContext);
        backendFrameOpen = true;
        state.backendFrames++;
    }

    public void endFrame() {
        requireFrameOpen();
        boolean frameUsedBackend = backendFrameOpen;
        if (backendFrameOpen) {
            try {
                backend.endFrame();
            } catch (Exception exception) {
                failBackend(exception);
            } finally {
                backendFrameOpen = false;
            }
        }
        if (!frameBackendError) {
            if (frameHadVisibleDraw) {
                backendActive = true;
                state.executionStatus = "ACTIVE_" + state.backend;
            } else if (frameSimulationActive) {
                backendActive = true;
                state.executionStatus = "SIMULATING_NO_VISIBLE_OUTPUT_" + state.backend;
            } else {
                if (backendActive || frameUsedBackend) {
                    deactivateBackend("frame_no_visible_output");
                }
                if (!firstRejection.isEmpty()) {
                    state.executionStatus = firstRejection;
                } else if (frameUsedBackend) {
                    state.executionStatus = "BACKEND_DISPATCH_NO_VISIBLE_OUTPUT";
                }
            }
        }
        phase = Phase.IDLE;
        state.lifecycle = "IDLE";
        frameContext = null;
    }


    private static float finiteDelta(float value) {
        if (!Float.isFinite(value)) return 0.0f;
        return Math.max(0.0f, Math.min(0.1f, value));
    }

    private static float finite(float value) {
        return Float.isFinite(value) ? value : 0.0f;
    }

    private static float finiteNonNegative(float value) {
        return Float.isFinite(value) ? Math.max(0.0f, value) : 0.0f;
    }

    private static SolumVfxEventChannel.Record[] sharedEventScratch() {
        SolumVfxEventChannel.Record[] records =
            new SolumVfxEventChannel.Record[SHARED_EVENT_BATCH];
        for (int index = 0; index < records.length; index++) {
            records[index] = new SolumVfxEventChannel.Record();
        }
        return records;
    }

    public void release() {
        if (phase == Phase.RELEASED) return;
        requireIdle("vfx_release_during_frame");
        releaseCurrentBackend("runtime_release");
        worldEffectSink = null;
        java.util.Arrays.fill(worldEffectEventRevisions, 0L);
        java.util.Arrays.fill(worldEffectSystemIds, null);
        worldEffectDedupCursor = 0;
        lastWorldEffectEventRevision = Long.MIN_VALUE;
        lastWorldEffectSystemId = "none";
        phase = Phase.RELEASED;
        state.lifecycle = "RELEASED";
        state.backend = "RELEASED";
        state.executionStatus = "RELEASED";
    }

    public void suspend(String reason) {
        if (phase == Phase.RELEASED) return;
        requireIdle("vfx_suspend_during_frame");
        if (backendActive) deactivateBackend("runtime_suspended");
        state.requestedSystem = "none";
        state.requestedIntensity = 0.0f;
        state.requestedParticles = 0;
        state.requestedSystems = 0;
        state.actualSystem = "none";
        state.actualParticles = 0;
        state.actualSystems = 0;
        state.lifecycle = "SUSPENDED";
        state.executionStatus =
            "OFF_SUSPENDED_" + safeId(reason);
    }

    private void consumeResult(
            SolumVfxContract.SystemDefinition definition,
            SolumVfxDispatchResult result) {
        consumeResult(definition == null ? "UNKNOWN" : definition.id, result);
    }

    private void consumeResult(String systemId, SolumVfxDispatchResult result) {
        SolumVfxDispatchResult safe = result == null
            ? SolumVfxDispatchResult.noVisibleOutput("NULL_RESULT") : result;
        state.lastDispatchStatus = safe.status;
        frameSimulationActive |= safe.simulationActive;
        state.sourceAttemptedParticles =
            saturatedAdd(state.sourceAttemptedParticles, safe.sourceAttemptedParticles);
        state.acceptedParticles =
            saturatedAdd(state.acceptedParticles, safe.acceptedParticles);
        state.spawnedParticles =
            saturatedAdd(state.spawnedParticles, safe.spawnedParticles);
        state.aliveParticles =
            saturatedAdd(state.aliveParticles, safe.aliveParticles);
        state.visibleParticles =
            saturatedAdd(state.visibleParticles, safe.visibleParticles);
        state.culledParticles =
            saturatedAdd(state.culledParticles, safe.culledParticles);
        state.droppedParticles =
            saturatedAdd(state.droppedParticles, safe.droppedParticles);
        state.uploadBytes = saturatedAdd(state.uploadBytes, safe.uploadBytes);
        state.drawCalls = saturatedAdd(state.drawCalls, safe.drawCalls);
        state.backendCpuNanos =
            saturatedAdd(state.backendCpuNanos, safe.backendCpuNanos);
        if (safe.hasVisibleDraw()) {
            frameHadVisibleDraw = true;
            if (!containsSystem(state.actualSystem, systemId)) {
                state.actualSystems++;
                state.actualSystem = appendSystem(state.actualSystem, systemId);
            }
            state.actualParticles =
                saturatedAdd(state.actualParticles, safe.visibleParticles);
            state.executionStatus = "ACTIVE_" + state.backend;
        } else {
            state.executionStatus = "BACKEND_DISPATCH_NO_VISIBLE_OUTPUT_" + safeId(safe.status);
        }
    }

    private void reject(String reason) {
        state.rejectedRequests++;
        if (firstRejection.isEmpty()) firstRejection = reason;
        state.lastRejection = reason;
    }

    private void failBackend(Exception exception) {
        state.backendErrors++;
        frameBackendError = true;
        backendFaultLatched = true;
        state.backendFaultLatched = true;
        state.backendDiagnosticStatus = backend == null
            ? "none" : safeBackendStatus(backend.diagnosticStatus());
        syncBackendMetrics();
        state.backendLastErrorClass = safeExceptionClass(exception);
        state.backendLastErrorMessage = safeExceptionMessage(exception);
        state.executionStatus =
            "BACKEND_ERROR_" + safeExceptionClass(exception);
        if (backendFrameOpen && backend != null) {
            try {
                backend.abortFrame("backend_error");
                state.backendAborts++;
            } catch (Exception abortException) {
                state.backendErrors++;
            }
        }
        backendFrameOpen = false;
        deactivateBackend("backend_error");
    }

    private void deactivateBackend(String reason) {
        if (backend == null) {
            backendActive = false;
            return;
        }
        try {
            backend.deactivate(reason);
            state.backendDeactivations++;
        } catch (Exception exception) {
            state.backendErrors++;
            state.executionStatus =
                "BACKEND_ERROR_" + safeExceptionClass(exception);
        } finally {
            backendActive = false;
        }
    }

    private void releaseCurrentBackend(String reason) {
        if (backend == null) return;
        if (backendActive) deactivateBackend(reason);
        try {
            backend.release();
            state.backendReleases++;
        } catch (Exception exception) {
            state.backendErrors++;
            state.executionStatus =
                "BACKEND_ERROR_" + safeExceptionClass(exception);
        } finally {
            backend = null;
            backendFaultLatched = false;
            state.backendFaultLatched = false;
        }
    }

    private void syncBackendMetrics() {
        if (backend == null) {
            state.uploadRingCapacity = 0;
            state.uploadRingsBusy = 0;
            state.uploadSubmissions = 0L;
            state.uploadFenceReleases = 0L;
            state.uploadFenceQueries = 0L;
            state.uploadBackpressureFrames = 0L;
            state.uploadFenceErrors = 0L;
            state.visibilityStateWrites = 0L;
            state.visibilityStateSkips = 0L;
            state.materialParameterWrites = 0L;
            state.materialParameterSkips = 0L;
            state.geometryRangeWrites = 0L;
            state.geometryRangeSkips = 0L;
            state.boundsWrites = 0L;
            state.boundsSkips = 0L;
            return;
        }
        state.uploadRingCapacity = Math.max(0, backend.uploadRingCapacity());
        state.uploadRingsBusy = Math.max(0, backend.uploadRingsBusy());
        state.uploadSubmissions = Math.max(0L, backend.uploadSubmissions());
        state.uploadFenceReleases = Math.max(0L, backend.uploadFenceReleases());
        state.uploadFenceQueries = Math.max(0L, backend.uploadFenceQueries());
        state.uploadBackpressureFrames = Math.max(0L, backend.uploadBackpressureFrames());
        state.uploadFenceErrors = Math.max(0L, backend.uploadFenceErrors());
        state.visibilityStateWrites = Math.max(0L, backend.visibilityStateWrites());
        state.visibilityStateSkips = Math.max(0L, backend.visibilityStateSkips());
        state.materialParameterWrites = Math.max(0L, backend.materialParameterWrites());
        state.materialParameterSkips = Math.max(0L, backend.materialParameterSkips());
        state.geometryRangeWrites = Math.max(0L, backend.geometryRangeWrites());
        state.geometryRangeSkips = Math.max(0L, backend.geometryRangeSkips());
        state.boundsWrites = Math.max(0L, backend.boundsWrites());
        state.boundsSkips = Math.max(0L, backend.boundsSkips());
    }

    private void requireIdle(String error) {
        if (phase == Phase.FRAME_OPEN) throw new IllegalStateException(error);
    }

    private void requireFrameOpen() {
        if (phase != Phase.FRAME_OPEN) {
            throw new IllegalStateException("vfx_frame_not_open");
        }
    }

    private static String appendSystem(String current, String next) {
        String safe = safeId(next);
        return "none".equals(current) ? safe : current + "+" + safe;
    }

    private static String safeId(String value) {
        if (value == null || value.trim().isEmpty()) return "unknown";
        return value.trim().replaceAll("[^A-Za-z0-9_.-]", "_");
    }

    private static String canonicalBackendId(String value) {
        if (value == null || value.isEmpty() || !value.equals(value.trim())) {
            throw new IllegalArgumentException("vfx_backend_id_invalid");
        }
        for (int index = 0; index < value.length(); index++) {
            char c = value.charAt(index);
            if (!((c >= 'A' && c <= 'Z')
                    || (c >= 'a' && c <= 'z')
                    || (c >= '0' && c <= '9')
                    || c == '.' || c == '_' || c == '-')) {
                throw new IllegalArgumentException("vfx_backend_id_invalid");
            }
        }
        return value;
    }

    private static boolean containsSystem(String current, String candidate) {
        if (current == null || "none".equals(current) || candidate == null) return false;
        int start = 0;
        while (start <= current.length()) {
            int end = current.indexOf('+', start);
            if (end < 0) end = current.length();
            if (current.regionMatches(start, candidate, 0, candidate.length())
                    && end - start == candidate.length()) {
                return true;
            }
            if (end == current.length()) return false;
            start = end + 1;
        }
        return false;
    }

    private static String safeExceptionClass(Exception exception) {
        String name = exception == null
            ? "UnknownException" : exception.getClass().getSimpleName();
        if (name == null || name.trim().isEmpty()) return "UnknownException";
        return name.trim().replaceAll("[^A-Za-z0-9_]", "_");
    }

    private static String safeExceptionMessage(Exception exception) {
        if (exception == null || exception.getMessage() == null
                || exception.getMessage().trim().isEmpty()) {
            return "no_message";
        }
        String message = exception.getMessage().trim()
            .replaceAll("[^A-Za-z0-9_./:+\\-]", "_");
        return message.length() <= 192 ? message : message.substring(0, 192);
    }

    private static String safeBackendStatus(String value) {
        if (value == null || value.trim().isEmpty()) return "none";
        String status = value.trim().replaceAll("[^A-Za-z0-9_./:+\\-]", "_");
        return status.length() <= 192 ? status : status.substring(0, 192);
    }

    private static int saturatedAdd(int left, int right) {
        long total = (long)Math.max(0, left) + Math.max(0, right);
        return total > Integer.MAX_VALUE ? Integer.MAX_VALUE : (int)total;
    }

    private static long saturatedAdd(long left, long right) {
        long safeLeft = Math.max(0L, left);
        long safeRight = Math.max(0L, right);
        if (Long.MAX_VALUE - safeLeft < safeRight) return Long.MAX_VALUE;
        return safeLeft + safeRight;
    }
}
