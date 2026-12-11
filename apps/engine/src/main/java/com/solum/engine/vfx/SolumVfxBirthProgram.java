package com.solum.engine.vfx;

/** Bounded Initialize residual in the canonical VFX runtime, not a Niagara VM.
 * Resources are immutable; Workspace/Context/State belong to one executor.
 * UE compiled random call ordering and emitter scheduling are NOT certified.
 */
public final class SolumVfxBirthProgram {
    public enum Field {
        LIFETIME("Particles.Lifetime",1), COLOR("Particles.Color",4),
        POSITION("Particles.Position",3), SCALE("Particles.Scale",3),
        SPRITE_SIZE("Particles.SpriteSize",2), SPRITE_ROTATION("Particles.SpriteRotation",1),
        UV_SCALE("Particles.UVScale",2), MASS("Particles.Mass",1),
        MATERIAL_RANDOM("Particles.MaterialRandom",1), RIBBON_WIDTH("Particles.RibbonWidth",1),
        INITIAL_ROTATION("Particles.InitialRotation",4), MESH_ORIENTATION("Particles.MeshOrientation",4),
        VELOCITY("Particles.Velocity",3), ROTATIONAL_VELOCITY("Particles.RotationalVelocity",3),
        AGE("Particles.Age",1), NORMALIZED_AGE("Particles.NormalizedAge",1),
        ALIVE("DataInstance.Alive",1,Kind.BOOL),
        DYNAMIC_MATERIAL("Particles.DynamicMaterialParameter",4),
        DYNAMIC_MATERIAL1("Particles.DynamicMaterialParameter1",4),
        DYNAMIC_MATERIAL2("Particles.DynamicMaterialParameter2",4),
        DYNAMIC_MATERIAL3("Particles.DynamicMaterialParameter3",4),
        DISTANCE_TRAVELED("Particles.DistanceTraveled",1),
        PREVIOUS_POSITION("Particles.Previous.Position",3),
        EMITTER_LOOPED_AGE("Emitter.LoopedAge",1),
        EMITTER_SPAWN_REMAINDER("Emitter.Module.SpawnRemainder",1),
        EMITTER_SPAWN_COUNT("Emitter.Module.SpawnOutputInfo.Count",1,Kind.INT),
        EMITTER_SPAWN_INTERP_START("Emitter.Module.SpawnOutputInfo.InterpStartDt",1),
        EMITTER_SPAWN_INTERVAL("Emitter.Module.SpawnOutputInfo.IntervalDt",1),
        EMITTER_SPAWN_GROUP("Emitter.Module.SpawnOutputInfo.SpawnGroup",1,Kind.INT),
        EMITTER_BURST_COUNT("Emitter.Module.SpawnBurst.Count",1,Kind.INT),
        EMITTER_BURST_INTERP_START("Emitter.Module.SpawnBurst.InterpStartDt",1),
        EMITTER_BURST_INTERVAL("Emitter.Module.SpawnBurst.IntervalDt",1),
        EMITTER_BURST_GROUP("Emitter.Module.SpawnBurst.SpawnGroup",1,Kind.INT),
        EMITTER_BURST_SPAWNED("Output.Module.HasSpawnedThisFrame",1,Kind.BOOL),
        ENGINE_EMITTER_SPAWN_SCALE("Engine.Emitter.SpawnCountScale",1),
        EMITTER_AGE("Emitter.Age",1), EMITTER_LOOP_DURATION("Emitter.CurrentLoopDuration",1),
        EMITTER_DISTANCE("Emitter.DistanceTraveled",1), EMITTER_LOOP_COUNT("Emitter.LoopCount",1),
        EMITTER_EXECUTION_STATE("Emitter.ExecutionState",1,Kind.INT),
        EMITTER_EXECUTION_SOURCE("Emitter.ExecutionStateSource",1,Kind.INT),
        EMITTER_NORMALIZED_LOOP_AGE("Emitter.NormalizedLoopAge",1),
        EMITTER_DISTANCE_FRACTION("Emitter.Scalability.DistanceFraction",1),
        SYSTEM_EXECUTION_STATE("System.ExecutionState",1,Kind.INT),
        SYSTEM_EXECUTION_SOURCE("System.ExecutionStateSource",1,Kind.INT),
        SYSTEM_AGE("System.Age",1), SYSTEM_LOOPED_AGE("System.LoopedAge",1),
        SYSTEM_LOOP_DURATION("System.CurrentLoopDuration",1),
        SYSTEM_LOOP_DELAY("System.CurrentLoopDelay",1), SYSTEM_LOOP_COUNT("System.LoopCount",1),
        SYSTEM_NORMALIZED_LOOP_AGE("System.NormalizedLoopAge",1),
        SYSTEM_COMPLETE_ON_INACTIVE("System.bCompleteOnInactive",1,Kind.BOOL),
        ENGINE_OWNER_EXECUTION_STATE("Engine.Owner.ExecutionState",1,Kind.INT),
        ENGINE_SYSTEM_EMITTERS_ALIVE("Engine.System.NumEmittersAlive",1,Kind.INT),
        TRANSIENT_SYSTEM_STATE("Transient.ScalabilityExecutionState",1,Kind.INT),
        ENGINE_EMITTER_PARTICLE_COUNT("Engine.Emitter.NumParticles",1,Kind.INT),
        ENGINE_OWNER_LOD_FRACTION("Engine.Owner.LODDistanceFraction",1),
        ENGINE_OWNER_VELOCITY("Engine.Owner.Velocity",3),
        TRANSIENT_FIRST_FRAME("Transient.FirstFrame",1,Kind.BOOL),
        TRANSIENT_EMITTER_STATE("Transient.ScalabilityEmitterExecutionState",1,Kind.INT),
        PRESOLVE_POSITION("Particles.Presolve.Position",3), PRESOLVE_VELOCITY("Particles.Presolve.Velocity",3),
        PRESOLVE_FORCE("Particles.Presolve.PhysicsForce",3),
        SUB_IMAGE_INDEX("Particles.SubImageIndex",1),
        EMITTER_LOOP_DELAY("Emitter.CurrentLoopDelay",1),
        INITIAL_SCALE("Particles.Initial.Scale",3),
        PREVIOUS_MESH_ORIENTATION("Particles.Previous.MeshOrientation",4),
        PREVIOUS_SCALE("Particles.Previous.Scale",3), PREVIOUS_VELOCITY("Particles.Previous.Velocity",3),
        UNIQUE_ID("Particles.UniqueID",1,Kind.INT),
        // Current per-instance engine inputs. No asset-seed fallback or RNG
        // owner here: the existing current publisher must provide these ints.
        ENGINE_EMITTER_INSTANCE_SEED("Engine.Emitter.InstanceSeed",1,Kind.INT),
        ENGINE_EMITTER_RANDOM_SEED("Engine.Emitter.RandomSeed",1,Kind.INT),
        ENGINE_SYSTEM_RANDOM_SEED("Engine.System.RandomSeed",1,Kind.INT),
        ENGINE_SYSTEM_TICK_COUNT("Engine.System.TickCount",1,Kind.INT),
        // Exact kinds/widths from the retained selected UE5.1 Spawn/Update
        // programs. Append only: existing stream/field ordinals stay stable.
        // Storage does not certify renderer-facing or camera-offset consumers.
        ROTATIONAL_VELOCITY_ENABLED("Particles.RotationalVelocityEnabled",1,Kind.BOOL),
        ROTATIONAL_INERTIA("Particles.RotationalInertia",1),
        SPRITE_ALIGNMENT("Particles.SpriteAlignment",3),
        SPRITE_FACING("Particles.SpriteFacing",3),
        CAMERA_OFFSET("Particles.CameraOffset",1),
        // Append-only renderer dataset storage. Admission/consumer proofs are
        // separate; field presence does not fabricate a source binding.
        CUSTOM_SORTING("Particles.CustomSorting",1),
        VISIBILITY_TAG("Particles.VisibilityTag",1,Kind.INT),
        RIBBON_ID("Particles.RibbonID",2,Kind.INT),
        RIBBON_TWIST("Particles.RibbonTwist",1),
        RIBBON_FACING("Particles.RibbonFacing",3),
        RIBBON_LINK_ORDER("Particles.RibbonLinkOrder",1),
        RIBBON_UV_DISTANCE("Particles.RibbonUVDistance",1),
        LIGHT_ENABLED("Particles.LightEnabled",1,Kind.BOOL);
        public final String sourceName;
        public final int width;
        public final Kind kind;
        Field(String name, int width) { this(name,width,Kind.FLOAT); }
        Field(String name,int width,Kind kind) { sourceName=name;this.width=width;this.kind=kind; }
        public static Field source(String name) {
            for (Field field : values()) if (field.sourceName.equals(name)) return field;
            throw invalid("OUTPUT_UNSUPPORTED:" + name);
        }
    }
    private static final Field[] FIELD_TABLE=Field.values();
    private static final int FIELD_MASK_WORDS=(FIELD_TABLE.length+63)/64;
    private static boolean marked(long[] mask,Field field) {
        return (mask[field.ordinal()>>>6]&(1L<<(field.ordinal()&63)))!=0;
    }
    private static void mark(long[] mask,Field field) {
        mask[field.ordinal()>>>6]|=1L<<(field.ordinal()&63);
    }
    private static void unmark(long[] mask,Field field) {
        mask[field.ordinal()>>>6]&=~(1L<<(field.ordinal()&63));
    }
    private static final Field[] CONTROLLER_INPUT_FIELDS=controllerInputFields();
    private static Field[] controllerInputFields() {
        int count=0;
        for(Field field:FIELD_TABLE)if(isControllerField(field))count++;
        Field[] fields=new Field[count];int index=0;
        for(Field field:FIELD_TABLE)if(isControllerField(field))fields[index++]=field;
        return fields;
    }
    private static boolean isControllerField(Field field) {
        String name=field.sourceName;
        return name.startsWith("Emitter.") || name.startsWith("System.") || name.startsWith("Engine.");
    }
    private static final Field[] SYSTEM_INPUT_FIELDS={Field.SYSTEM_EXECUTION_STATE,Field.SYSTEM_EXECUTION_SOURCE,
        Field.SYSTEM_AGE,Field.SYSTEM_LOOPED_AGE,Field.SYSTEM_LOOP_DURATION,Field.SYSTEM_LOOP_DELAY,
        Field.SYSTEM_LOOP_COUNT,Field.SYSTEM_NORMALIZED_LOOP_AGE,Field.SYSTEM_COMPLETE_ON_INACTIVE};
    static {
        if(FIELD_TABLE.length>256)throw new IllegalStateException("vfx_typed_state_mask_capacity_exceeded");
    }
    public enum Op { CONST, OWNER_POSITION, OWNER_LOCAL_TO_WORLD_ROW, OWNER_WORLD_TO_LOCAL_ROW,
        OWNER_LOCAL_TO_WORLD_NO_SCALE_ROW, OWNER_WORLD_TO_LOCAL_NO_SCALE_ROW, ADD, SUBTRACT, MUL, DIV,
        RAND, RAND_FLOAT, RAND_INT, SEEDED_RAND, SEEDED_RAND_FLOAT, SEEDED_RAND_INT,
        PACK, COMPONENT, CAST, SELECT, SQRT, RSQRT, RCP, NORMALIZE, SIN, COS, FLOOR, NEGATE, MATRIX_TO_QUAT, FIND_QUAT_BETWEEN,
        CMP_LT, CMP_LE, CMP_GT, CMP_GE, CMP_EQ, CMP_NE, FMOD, CURRENT_PARTICLE_FIELD, CURRENT_STEP_DELTA,
        NATIVE_CURVE, INITIAL_PARTICLE_FIELD, POW, ACOS, ABS }
    public enum Kind { FLOAT, INT, BOOL }
    public static final class Instruction {
        final Op op;
        final Kind kind;
        final int width, component;
        final int[] args;
        final double[] values;
        final String curveReceiver, curveSourceSha256;
        public Instruction(Op op, Kind kind, int width, int[] args, double[] values, int component) {
            this(op,kind,width,args,values,component,null,null);
        }
        public Instruction(Op op, Kind kind, int width, int[] args, double[] values, int component,
                String curveReceiver, String curveSourceSha256) {
            if (op == null || kind == null || args == null || width < 1 || width > 4)
                throw invalid("INSTRUCTION_INVALID");
            this.op=op; this.kind=kind; this.width=width;
            this.args=args.clone(); this.values=values==null?new double[0]:values.clone();
            this.component=component;
            this.curveReceiver=curveReceiver;this.curveSourceSha256=curveSourceSha256;
        }
    }
    public interface NativeCurveResolver {
        /** Exact current receiver, including any override. Null means unavailable;
         * callers must not substitute another slot or an authored approximation. */
        com.solum.engine.runtime.authoring.SolumCurveAssetV1.NativeLookup resolve(String receiver);
    }
    /** Explicit caller-owned dispatch input. No hash fallback or inferred UE seed. */
    public static final class Context {
        /** Actual current native component identity. Zero is unavailable, never
         * inferred from the shared recipe/emitter name. Source SCS wrapper owns it. */
        public int currentComponentNativeEntity;
        public boolean available, gpu;
        /** Explicit borrowed current particle snapshot. No owner-position or
         * zero substitution for missing particle state. Publication is atomic,
         * so executing into this same State reads the previous complete state. */
        public State currentParticleState;
        public State initialParticleState;
        /** Source simulation-step delta, not wall-clock time or assumed 60Hz.
         * Unpublished is explicitly unavailable; zero is a legitimate step. */
        public float currentStepDeltaSeconds=Float.NaN;
        public NativeCurveResolver currentCurveResolver;
        public double ownerX, ownerY, ownerZ; // UE world centimetres
        // Exact source UE row-vector matrices. Provider must publish both for
        // the current component; absent input is never an identity fallback.
        public boolean ownerMatricesAvailable;
        public final double[] ownerLocalToWorld = new double[16];
        public final double[] ownerWorldToLocal = new double[16];
        public final double[] ownerLocalToWorldNoScale = new double[16];
        public final double[] ownerWorldToLocalNoScale = new double[16];
        public int threadId, tickCounter, deterministicCounter, nondeterministicCounter;
        public int cpuSeed, cpuLane;
        /** Current Filament column-vector metres -> Niagara row-vector centimetres.
         * Source importer basis: UE (X,Y,Z) -> SOLUM (Y,Z,-X).
         * Keep scale, including nonuniform scale; a singular pose rejects.
         */
        public void setCurrentOwnerFilamentTransform(float[] matrix) {
            ownerMatricesAvailable=false;
            if(matrix==null || matrix.length<16) throw invalid("OWNER_MATRIX_INPUT_MISSING");
            for(int i=0;i<16;i++) if(!Float.isFinite(matrix[i])) throw invalid("OWNER_MATRIX_NONFINITE");
            if(matrix[3]!=0 || matrix[7]!=0 || matrix[11]!=0 || matrix[15]!=1)
                throw invalid("OWNER_MATRIX_NOT_AFFINE");
            double[] m=ownerLocalToWorld, inv=ownerWorldToLocal;
            for(int i=0;i<3;i++) for(int j=0;j<3;j++) {
                int a=i==0?2:i-1,b=j==0?2:j-1;
                m[i*4+j]=matrix[b+4*a]*(i==0?-1:1)*(j==0?-1:1);
            }
            m[3]=m[7]=m[11]=0;m[15]=1;
            m[12]=-matrix[14]*100.0;m[13]=matrix[12]*100.0;m[14]=matrix[13]*100.0;
            double a=m[0],b=m[1],c=m[2],d=m[4],e=m[5],f=m[6],g=m[8],h=m[9],i=m[10];
            double det=a*(e*i-f*h)-b*(d*i-f*g)+c*(d*h-e*g);
            if(!Double.isFinite(det) || det<=0) throw invalid("OWNER_MATRIX_SINGULAR_OR_REFLECTED");
            inv[0]=(e*i-f*h)/det;inv[1]=(c*h-b*i)/det;inv[2]=(b*f-c*e)/det;
            inv[4]=(f*g-d*i)/det;inv[5]=(a*i-c*g)/det;inv[6]=(c*d-a*f)/det;
            inv[8]=(d*h-e*g)/det;inv[9]=(b*g-a*h)/det;inv[10]=(a*e-b*d)/det;
            inv[3]=inv[7]=inv[11]=0;inv[15]=1;
            for(int j=0;j<3;j++) inv[12+j]=-(m[12]*inv[j]+m[13]*inv[4+j]+m[14]*inv[8+j]);
            for(int j=0;j<16;j++) if(!Double.isFinite(inv[j])) throw invalid("OWNER_MATRIX_INVERSE_NONFINITE");
            // Admitted SCS profile has positive scale and no shear. Only in
            // this scope does row normalization preserve FTransform rotation.
            double[] ns=ownerLocalToWorldNoScale, ni=ownerWorldToLocalNoScale;
            for(int row=0;row<3;row++) {
                double length=Math.sqrt(m[row*4]*m[row*4]+m[row*4+1]*m[row*4+1]+m[row*4+2]*m[row*4+2]);
                if(!Double.isFinite(length) || length==0) throw invalid("OWNER_MATRIX_ZERO_SCALE");
                for(int col=0;col<3;col++) ns[row*4+col]=m[row*4+col]/length;
            }
            for(int row=0;row<3;row++) for(int other=0;other<row;other++) {
                double dot=0;for(int col=0;col<3;col++)dot+=ns[row*4+col]*ns[other*4+col];
                if(Math.abs(dot)>1e-5) throw invalid("OWNER_MATRIX_SHEAR_UNSUPPORTED");
            }
            ns[3]=ns[7]=ns[11]=0;ns[15]=1;
            ns[12]=m[12];ns[13]=m[13];ns[14]=m[14];
            for(int row=0;row<3;row++)for(int col=0;col<3;col++)ni[row*4+col]=ns[col*4+row];
            ni[3]=ni[7]=ni[11]=0;ni[15]=1;
            for(int col=0;col<3;col++)ni[12+col]=-(ns[12]*ni[col]+ns[13]*ni[4+col]+ns[14]*ni[8+col]);
            ownerX=m[12];ownerY=m[13];ownerZ=m[14];ownerMatricesAvailable=true;
        }
    }
    public interface ContextProvider {
        /** Explicit source-dispatch capability; a legacy diagnostic birth
         * provider must never activate source emission implicitly. */
        default boolean supportsSourceParticleDispatch() {return false;}
        /** Mutually exclusive with live CPU/GPU bodies. Recorded UE states are
         * a finite source playback, not an editable Niagara implementation. */
        default boolean supportsRecordedSourcePlayback() {return false;}
        /** Optional source-owner recording, unavailable for old isolated fixtures. */
        default boolean hasRecordedComponentPose(){return false;}
        default SolumVfxSpacePose recordedComponentPose(long frameId){throw invalid("RECORDED_COMPONENT_POSE_REQUIRED");}
        default String recordedSourceAsset() {throw invalid("RECORDED_SOURCE_ASSET_REQUIRED");}
        default String recordedSourceDigest() {throw invalid("RECORDED_SOURCE_DIGEST_REQUIRED");}
        /** Finite recording owner publishes an exact capture-frame selection.
         * Never reconstruct this clock by accumulating renderer deltas. */
        default float recordedPlaybackAge(long frameId) {throw invalid("RECORDED_FRAME_SELECTION_REQUIRED");}
        default String recordedEmitterForLayer(String layerId) {throw invalid("RECORDED_LAYER_IDENTITY_REQUIRED");}
        default SolumVfxRuntime.SourceParticleStep.RecordedFrame recordedLayerFrame(
                String layerId,long frameId,float ageSeconds) {throw invalid("RECORDED_LAYER_FRAME_REQUIRED");}
        default SolumVfxRuntime.SourceParticleStep.RecordedFrame recordedSourceFrame(
                SolumVfxBirthProgram birth,long frameId,int layer,float ageSeconds) {
            throw invalid("RECORDED_SOURCE_FRAME_REQUIRED");
        }
        default boolean supportsSourceInterpolatedDispatch() {return false;}
        default boolean supportsSourceGpuParticleDispatch() {return false;}
        /** Coarse SOURCE invocation only, not a per-particle callback. Publish
         * exact source RNG tick/thread base, delta, owner matrices and previous
         * owner in UE centimetres. No render-frame-derived seed or fallback. */
        default void prepareSourceGpuInputs(SolumVfxBirthProgram spawn,SolumVfxBirthProgram update,
                long frameId,int layer,float delta,Context output,float[] previousOwner) {
            throw invalid("SOURCE_GPU_CURRENT_INPUTS_REQUIRED");
        }
        /** Prepare a real native owner, not a CPU executor with a GPU label.
         * Presenter borrows it until provider replacement/release. */
        default SolumVfxRuntime.SourceParticleStep.GpuExecutor sourceGpuExecutor(
                SolumVfxBirthProgram birth,SolumVfxBirthProgram update,int layer,int capacity) {
            throw invalid("SOURCE_GPU_PARTICLE_EXECUTOR_REQUIRED");
        }
        /** Must publish source-selected previous/current float parameters and
         * exact interpolation, not reuse a current-only birth context. Matrices
         * are explicitly NOT interpolated by UE5.1 ShouldInterpolateParameter. */
        default void prepareSourceInterpolatedBirth(SolumVfxBirthProgram program,long frameId,int layer,int slot,
                int execIndex,int count,long before,float interval,float start,int group,float frameDelta,
                float spawnTime,float updateTime,Context output) {
            throw invalid("SOURCE_INTERPOLATED_CURRENT_PARAMETERS_REQUIRED");
        }
        default SolumVfxRuntime.SourceEmitterStep currentSourceEmitter(SolumVfxBirthProgram birth,
                long frameId,int layer) {
            throw invalid("SOURCE_EMITTER_CURRENT_DISPATCH_REQUIRED");
        }
        default boolean sourceInterpolatedSpawn(SolumVfxBirthProgram birth,int layer) {
            throw invalid("SOURCE_INTERPOLATED_SPAWN_SETTING_REQUIRED");
        }
        default void prepareSourceBirth(SolumVfxBirthProgram program,long frameId,int layer,int slot,
                int execIndex,int batchCount,long totalBeforeBatch,float interval,float interpolationStart,
                int group,Context output) {
            throw invalid("SOURCE_BIRTH_BATCH_DISPATCH_REQUIRED");
        }
        default void prepareSourceUpdate(SolumVfxBirthProgram program,long frameId,int layer,int slot,
                int execIndex,int originalCount,float delta,State current,State initial,Context output) {
            throw invalid("SOURCE_UPDATE_BATCH_DISPATCH_REQUIRED");
        }
        /** Called once per new particle generation, on the presenter's thread.
         * Must supply actual chosen execution context, not a sampled output table.
         * Diagnostic SOLUM dispatch must not be labelled UE dispatch parity.
         */
        void prepare(SolumVfxBirthProgram program, long frameId, int layer, int slot, float generation, float birthAge,
                     float worldX, float worldY, float worldZ, Context output);
        default boolean supportsSourceUpdate() { return false; }
        /** Publisher owns source dispatch/initial dataset/current DI and step
         * delta. Birth inputs or an assumed 60Hz step are not substitutes. */
        default void prepareUpdate(SolumVfxBirthProgram program,long frameId,int layer,int slot,
                float generation,boolean newBirth,float currentWorldDeltaSeconds,
                State current,State initial,Context output) {
            throw invalid("SOURCE_UPDATE_CURRENT_DISPATCH_PROVIDER_REQUIRED");
        }
    }
    /** Source renderer binding result, separate from particle storage. The
     * translator supplies compiled dataset bindings and source VF defaults;
     * current host overrides are supplied by the component parameter owner.
     * State.has never establishes validity. No renderer or RNG is owned here. */
    public static final class RendererMaterialBindings {
        public static final int VALUES=18; // four banks, source random, valid mask
        public static final int RANDOM_OFFSET=16, VALID_MASK_OFFSET=17;
        private final int compiledMask;
        private final Field[] bankFields;
        private final Field randomField;
        private final float[] defaults;
        public RendererMaterialBindings(int compiledMask,Field[] bankFields,
                Field randomField,float[] sourceDefaults) {
            if((compiledMask & ~15)!=0 || bankFields==null || bankFields.length!=4
                    || sourceDefaults==null || sourceDefaults.length!=17)
                throw invalid("RENDERER_MATERIAL_BINDING_SHAPE");
            this.compiledMask=compiledMask;this.bankFields=bankFields.clone();
            this.randomField=randomField;defaults=sourceDefaults.clone();
            for(int bank=0;bank<4;bank++) {
                Field field=this.bankFields[bank];
                if((compiledMask & (1<<bank))!=0) {
                    if(field==null || field.kind!=Kind.FLOAT || field.width!=4)
                        throw invalid("RENDERER_MATERIAL_DATASET_BANK_TYPE");
                } else if(field!=null)throw invalid("RENDERER_MATERIAL_UNBOUND_DATASET_FIELD");
            }
            if(randomField!=null && (randomField.kind!=Kind.FLOAT || randomField.width!=1))
                throw invalid("RENDERER_MATERIAL_RANDOM_DATASET_TYPE");
            for(float value:defaults)if(!Float.isFinite(value))
                throw invalid("RENDERER_MATERIAL_SOURCE_DEFAULT_NONFINITE");
        }
        /** Atomic allocation-free selection. Dataset values take precedence
         * over host defaults, as VF SafeGet does; a host binding still sets
         * its validity bit. Invalid banks carry VF defaults, not material-node
         * defaults: the shader chooses each node's own fallback using mask.
         * Caller owns component/frame freshness and output storage. */
        public void write(State particle,int hostMask,float[] currentHostBanks,
                boolean hostRandomBound,float currentHostRandom,float[] output) {
            if((hostMask & ~15)!=0 || output==null || output.length<VALUES
                    || (hostMask!=0 && (currentHostBanks==null || currentHostBanks.length!=16)))
                throw invalid("RENDERER_MATERIAL_CURRENT_INPUT_SHAPE");
            // Validate every selected source before publishing any channel.
            for(int bank=0;bank<4;bank++)for(int channel=0;channel<4;channel++) {
                float value=bankValue(particle,hostMask,currentHostBanks,bank,channel);
                if(!Float.isFinite(value))throw invalid("RENDERER_MATERIAL_CURRENT_BANK_NONFINITE");
            }
            float random=randomField!=null?required(particle,randomField,0)
                :hostRandomBound?currentHostRandom:defaults[RANDOM_OFFSET];
            if(!Float.isFinite(random))throw invalid("RENDERER_MATERIAL_CURRENT_RANDOM_NONFINITE");
            for(int bank=0;bank<4;bank++)for(int channel=0;channel<4;channel++)
                output[bank*4+channel]=bankValue(particle,hostMask,currentHostBanks,bank,channel);
            output[RANDOM_OFFSET]=random;output[VALID_MASK_OFFSET]=compiledMask|hostMask;
        }
        private float bankValue(State particle,int hostMask,float[] host,int bank,int channel) {
            if((compiledMask & (1<<bank))!=0)return required(particle,bankFields[bank],channel);
            return (hostMask & (1<<bank))!=0?host[bank*4+channel]:defaults[bank*4+channel];
        }
        private static float required(State particle,Field field,int channel) {
            if(particle==null || !particle.has(field))
                throw invalid("RENDERER_MATERIAL_BOUND_DATASET_VALUE_UNAVAILABLE:"+field.sourceName);
            return particle.get(field,channel);
        }
    }
    public static final class Workspace {
        final double[] registers = new double[512*4];
        final boolean[] ieeeDomain = new boolean[512];
        final float[] random = new float[4];
        com.solum.engine.runtime.authoring.SolumCurveAssetV1.NativeLookup curve;
        int deterministic, nondeterministic, cpuSeed;
    }
    public static final class State {
        private final double[] data = new double[FIELD_TABLE.length*4];
        private final long[] mask=new long[FIELD_MASK_WORDS];
        public boolean has(Field field) { return marked(mask,field); }
        /** Renderer mirror of a completed native particle receipt, never a CPU
         * simulation producer. Caller validates source/layout/frame identity.
         * Validate the entire record before publication; absent fields stay
         * absent, and int lanes preserve bits rather than round through float.
         */
        void publishNativeParticleSnapshot(Field[] fields,int[] offsets,java.nio.ByteBuffer receipt,int base) {
            if(fields==null || offsets==null || fields.length==0 || fields.length>256
                    || fields.length!=offsets.length || receipt==null || !receipt.isReadOnly()
                    || receipt.order()!=java.nio.ByteOrder.LITTLE_ENDIAN || base<0)
                throw invalid("NATIVE_PARTICLE_RECEIPT_LAYOUT_OR_OWNERSHIP_INVALID");
            for(int i=0;i<fields.length;i++) {
                Field field=fields[i];
                if(field==null || !(field.sourceName.startsWith("Particles.") || field==Field.ALIVE)
                        || offsets[i]<0 || offsets[i]>=256
                        || (long)base+offsets[i]*16L+field.width*4L>receipt.limit())
                    throw invalid("NATIVE_PARTICLE_RECEIPT_FIELD_OR_RANGE_INVALID");
                for(int j=0;j<i;j++)if(fields[j]==field || offsets[j]==offsets[i])
                    throw invalid("NATIVE_PARTICLE_RECEIPT_DUPLICATE_FIELD");
                for(int k=0;k<field.width;k++) {
                    int at=base+offsets[i]*16+k*4;
                    double value=nativeSnapshotNumber(field,receipt,at);
                    externalNumber(field,value);
                }
            }
            for(Field field:FIELD_TABLE)if(field.sourceName.startsWith("Particles.") || field==Field.ALIVE)unmark(mask,field);
            for(int i=0;i<fields.length;i++) {
                Field field=fields[i];
                for(int k=0;k<field.width;k++) {
                    int at=base+offsets[i]*16+k*4;
                    data[field.ordinal()*4+k]=nativeSnapshotNumber(field,receipt,at);
                }
                mark(mask,field);
            }
        }
        private static double nativeSnapshotNumber(Field field,java.nio.ByteBuffer receipt,int at) {
            if(field.kind==Kind.INT)return receipt.getInt(at);
            if(field.kind==Kind.BOOL) {
                int bits=receipt.getInt(at);
                // Source dataset masks (-1/0), canonical int true (1), and the
                // existing native float-bool transport (1.f/0.f). No arbitrary
                // nonzero/NaN coercion; malformed input fails before publication.
                if(bits==0)return 0;
                if(bits==-1 || bits==1 || bits==Float.floatToRawIntBits(1.f))return 1;
                throw invalid("NATIVE_PARTICLE_BOOL_ENCODING_INVALID");
            }
            return receipt.getFloat(at);
        }
        /** Existing particle owner starts a new generation without inheriting
         * fields from a previously dead particle in this prepared slot. */
        void beginSourceBirth() {java.util.Arrays.fill(mask,0);}
        /** Source controller publication is read-only with respect to particle
         * outputs. Absent fields stay absent, never become zero defaults. */
        void publishControllerInputsFrom(State source) {
            if(source==null || source==this)throw invalid("CONTROLLER_INPUT_SOURCE_ALIAS_OR_MISSING");
            for(Field field:CONTROLLER_INPUT_FIELDS) {
                unmark(mask,field);
                if(!source.has(field))continue;
                System.arraycopy(source.data,field.ordinal()*4,data,field.ordinal()*4,field.width);mark(mask,field);
            }
        }
        void interpolateControllerInputsFrom(State previous,State current,float alpha,Field[] fields) {
            if(previous==null || current==null || previous==this || current==this
                    || !Float.isFinite(alpha) || fields==null)
                throw invalid("CONTROLLER_INTERPOLATION_INPUT_INVALID");
            // Validate the entire bounded selection before touching the map.
            for(Field field:fields) {
                if(field==null || !isControllerField(field) || field.kind!=Kind.FLOAT
                        || field==Field.ENGINE_EMITTER_SPAWN_SCALE)
                    throw invalid("CONTROLLER_INTERPOLATION_FIELD_UNSUPPORTED");
                if(!previous.has(field) || !current.has(field))
                    throw invalid("CONTROLLER_INTERPOLATION_HISTORY_MISSING:"+field.sourceName);
                for(int k=0;k<field.width;k++) {
                    float a=previous.get(field,k),b=current.get(field,k);
                    if(!Float.isFinite(a+(b-a)*alpha))throw invalid("CONTROLLER_INTERPOLATION_NONFINITE");
                }
            }
            publishControllerInputsFrom(current);
            for(Field field:fields)for(int k=0;k<field.width;k++) {
                float a=previous.get(field,k),b=current.get(field,k);
                data[field.ordinal()*4+k]=a+(b-a)*alpha;
            }
        }
        /** Atomic copy of current source System outputs into an emitter's own
         * map. Never aliases state or copies Module/Transient/particle fields.
         * Frame/component freshness is enforced by the source System owner. */
        void publishSystemInputsFrom(State source) {
            if(source==null || source==this)throw invalid("SYSTEM_INPUT_SOURCE_ALIAS_OR_MISSING");
            for(Field field:SYSTEM_INPUT_FIELDS) {
                if(!source.has(field))throw invalid("SYSTEM_INPUT_SOURCE_FIELD_MISSING:"+field.sourceName);
                externalNumber(field,source.data[field.ordinal()*4]);
            }
            for(Field field:SYSTEM_INPUT_FIELDS) {
                data[field.ordinal()*4]=source.data[field.ordinal()*4];mark(mask,field);
            }
        }
        /** Publish authoritative external System/Engine inputs without building
         * a new constant program each frame. Emitter and particle outputs stay
         * source-program-owned. The exact SystemState scalability policy read
         * is external too; other Transient outputs are not. Caller retains
         * instance/thread ownership and must supply actual current policy. */
        public void publishExternalScalar(Field field,double value) {
            requireExternal(field,1);double typed=externalNumber(field,value);
            data[field.ordinal()*4]=typed;mark(mask,field);
        }
        public void publishExternalVector(Field field,double x,double y,double z) {
            requireExternal(field,3);
            double tx=externalNumber(field,x),ty=externalNumber(field,y),tz=externalNumber(field,z);
            int offset=field.ordinal()*4;
            data[offset]=tx;data[offset+1]=ty;data[offset+2]=tz;mark(mask,field);
        }
        private static void requireExternal(Field field,int width) {
            if(field==null || field.width!=width || !(field.sourceName.startsWith("Engine.")
                    || field.sourceName.startsWith("System.") || field==Field.TRANSIENT_SYSTEM_STATE))
                throw invalid("EXTERNAL_CURRENT_FIELD_OWNER_OR_SHAPE");
        }
        private static double externalNumber(Field field,double value) {
            if(!Double.isFinite(value))throw invalid("EXTERNAL_CURRENT_NONFINITE");
            if(field.kind==Kind.FLOAT) {
                float converted=(float)value;
                if(!Float.isFinite(converted))throw invalid("EXTERNAL_CURRENT_FLOAT_RANGE");
                return converted;
            }
            if(field.kind==Kind.INT && (value< Integer.MIN_VALUE || value>Integer.MAX_VALUE
                    || value!=Math.rint(value)))throw invalid("EXTERNAL_CURRENT_INT_RANGE");
            if(field.kind==Kind.BOOL && value!=0 && value!=1)throw invalid("EXTERNAL_CURRENT_BOOL_RANGE");
            return value;
        }
        /** Preserve one immutable-by-owner birth snapshot separately from
         * current updates; caller owns both states and must not alias them. */
        public void copyFrom(State source) {
            if(source==null)throw invalid("STATE_COPY_SOURCE_MISSING");
            System.arraycopy(source.data,0,data,0,data.length);
            System.arraycopy(source.mask,0,mask,0,mask.length);
        }
        public float get(Field field, int component) {
            if (!has(field) || component < 0 || component >= field.width)
                throw invalid("STATE_FIELD_MISSING:" + field.sourceName);
            return (float)data[field.ordinal()*4+component];
        }
        /** Integer transport must not round a source SpawnGroup/count through
         * float (which cannot represent every int32). Rendering floats keep
         * using get(); integer execution boundaries use this typed read. */
        public int getInt(Field field) {
            if(field==null || field.width!=1)
                throw invalid("STATE_INTEGER_FIELD_MISSING_OR_TYPE");
            return getInt(field,0);
        }
        public int getInt(Field field,int component) {
            if(field==null || field.kind!=Kind.INT || !has(field)
                    || component<0 || component>=field.width)
                throw invalid("STATE_INTEGER_FIELD_MISSING_OR_TYPE");
            double value=data[field.ordinal()*4+component];
            if(!Double.isFinite(value) || value<Integer.MIN_VALUE || value>Integer.MAX_VALUE
                    || value!=Math.rint(value))throw invalid("STATE_INTEGER_FIELD_RANGE");
            return (int)value;
        }
        public float spriteHalfExtentMeters(int axis) {
            // NiagaraSpriteVertexFactory uses abs(SizeRotSubImage.xy) for
            // geometry. Keep original signed state intact: UV/tangent sign
            // belongs to its own binding, not to geometry extent.
            float value=Math.abs(get(Field.SPRITE_SIZE,axis))*.005f;
            if(!(value>=0 && value<=500)) throw invalid("SPRITE_SIZE_RANGE");
            return value;
        }
        public float spriteRotationRadians() {
            // Compiled dataset is already radians. UE5.1 VF consumes raw
            // ParticleRotation with RotationScale=1 (0 for VelocityAligned).
            // UI module degrees must be lowered before writing this field.
            return has(Field.SPRITE_ROTATION)?get(Field.SPRITE_ROTATION,0):0;
        }
        /** Current source attribute, or Niagara's missing-reader fallback zero.
         * This bounded consumer supports nonnegative indices with exact float
         * integer addresses; negative/large-index shader contracts remain open.
         * No atlas-wide clamp or age-derived replacement is performed.
         */
        public float spriteSubImageIndex() {
            float value=has(Field.SUB_IMAGE_INDEX)?get(Field.SUB_IMAGE_INDEX,0):0;
            if(!Float.isFinite(value) || value<0 || value>1048575)
                throw invalid("SPRITE_SUBIMAGE_INDEX_DOMAIN_UNSUPPORTED");
            return value;
        }
        /** Source quaternion rotation, expressed in canonical SOLUM coordinates.
         * UE(X,Y,Z)->SOLUM(Y,Z,-X); normalization matches Niagara mesh SRT.
         * Mesh-local authored rotation/facing remain separate renderer inputs.
         */
        public void writeMappedMeshOrientation(float[] out) {
            if(out==null || out.length<9)throw invalid("MESH_ORIENTATION_DESTINATION");
            double x=get(Field.MESH_ORIENTATION,0),y=get(Field.MESH_ORIENTATION,1),
                z=get(Field.MESH_ORIENTATION,2),w=get(Field.MESH_ORIENTATION,3);
            double length=Math.sqrt(x*x+y*y+z*z+w*w);
            if(!(length>0) || !Double.isFinite(length))throw invalid("MESH_ORIENTATION_DOMAIN");
            x/=length;y/=length;z/=length;w/=length;
            double xx=x*x,yy=y*y,zz=z*z,xy=x*y,xz=x*z,yz=y*z,wx=w*x,wy=w*y,wz=w*z;
            out[0]=(float)(1-2*(xx+zz));out[1]=(float)(2*(yz+wx));out[2]=(float)(-2*(xy-wz));
            out[3]=(float)(2*(yz-wx));out[4]=(float)(1-2*(xx+yy));out[5]=(float)(-2*(xz+wy));
            out[6]=(float)(-2*(xy+wz));out[7]=(float)(-2*(xz-wy));out[8]=(float)(1-2*(yy+zz));
        }
        public boolean spriteFlip(int axis) {
            if(!has(Field.UV_SCALE)) return false;
            float value=get(Field.UV_SCALE,axis);
            if(value!=1 && value!=-1) throw invalid("SPRITE_UV_SCALE_NOT_FLIP_PROFILE");
            return value<0;
        }
    }
    private final Instruction[] code;
    final Field[] interpolatedControllerFields;
    private final Field[] fields;
    private final int[] outputs;
    public final boolean gpu, localSpace;
    public final String sourceSha256, sourceVersion, sourceIdentity;
    public final float maximumLifetime;
    public final boolean updateProgram;
    public SolumVfxBirthProgram(boolean gpu, boolean localSpace, String sourceSha256,
            String sourceVersion, Instruction[] code, Field[] fields, int[] outputs) {
        this(gpu,localSpace,sourceSha256,sourceVersion,code,fields,outputs,false);
    }
    public SolumVfxBirthProgram(boolean gpu, boolean localSpace, String sourceSha256,
            String sourceVersion, Instruction[] code, Field[] fields, int[] outputs, boolean updateProgram) {
        this(gpu,localSpace,sourceSha256,sourceVersion,code,fields,outputs,updateProgram,null);
    }
    public SolumVfxBirthProgram(boolean gpu,boolean localSpace,String sourceSha256,String sourceVersion,
            Instruction[] code,Field[] fields,int[] outputs,boolean updateProgram,String sourceIdentity) {
        if (sourceSha256 == null || !sourceSha256.matches("[0-9a-f]{64}")
                || (sourceVersion != null && !sourceVersion.matches("[0-9a-fA-F-]{32,36}"))
                || code == null || code.length < 1 || code.length > 512
                || fields == null || outputs == null || fields.length != outputs.length)
            throw invalid("PROGRAM_INVALID");
        if(sourceIdentity!=null && (sourceIdentity.length()==0 || sourceIdentity.length()>2048
                || !sourceIdentity.matches("[/A-Za-z0-9_.:@|\\-]+")))throw invalid("PROGRAM_SOURCE_IDENTITY_INVALID");
        this.gpu=gpu; this.localSpace=localSpace;
        this.updateProgram=updateProgram;
        this.sourceSha256=sourceSha256; this.sourceVersion=sourceVersion;
        this.sourceIdentity=sourceIdentity;
        this.code=code.clone(); this.fields=fields.clone(); this.outputs=outputs.clone();
        for (int i=0; i<code.length; i++) validateInstruction(i);
        long[] controllerReads=new long[FIELD_MASK_WORDS];
        for(Instruction instruction:code)if(instruction.op==Op.CURRENT_PARTICLE_FIELD) {
            Field field=FIELD_TABLE[instruction.component];
            if(isControllerField(field) && field.kind==Kind.FLOAT && field!=Field.ENGINE_EMITTER_SPAWN_SCALE)
                mark(controllerReads,field);
        }
        int count=0;for(long word:controllerReads)count+=Long.bitCount(word);
        interpolatedControllerFields=new Field[count];int inputIndex=0;
        for(Field field:CONTROLLER_INPUT_FIELDS)if(marked(controllerReads,field))
            interpolatedControllerFields[inputIndex++]=field;
        long[] mask=new long[FIELD_MASK_WORDS];
        for (int i=0; i<fields.length; i++) {
            Field f=fields[i]; int r=outputs[i];
            if (f==null || r<0 || r>=code.length || code[r].width!=f.width
                    || (f.kind==Kind.BOOL?code[r].kind!=Kind.BOOL:code[r].kind==Kind.BOOL)
                    || marked(mask,f))
                throw invalid("OUTPUT_CONTRACT_INVALID");
            mark(mask,f);
        }
        if(fields.length==0)throw invalid("REQUIRED_OUTPUT_MISSING");
        if(!updateProgram)for (Field f : new Field[]{Field.LIFETIME, Field.COLOR, Field.POSITION})
            if (!marked(mask,f)) throw invalid("REQUIRED_OUTPUT_MISSING");
        float life=0;
        for(int i=0;i<fields.length;i++) if(!updateProgram && fields[i]==Field.LIFETIME) {
            double lo=bound(outputs[i],false), hi=bound(outputs[i],true);
            if(!(lo>0 && hi>=lo && hi<=30)) throw invalid("LIFETIME_BOUND_UNVERIFIED");
            life=(float)hi;
        }
        maximumLifetime=life;
    }
    // Constructor-only interval analysis of the actual lifetime expression,
    // not a sampled maximum. Unsupported dependencies fail closed.
    private double bound(int reg,boolean high) {
        Instruction c=code[reg];
        if(c.width!=1) throw invalid("LIFETIME_BOUND_SHAPE");
        switch(c.op) {
            case CONST: return c.values[0];
            case RAND: case RAND_FLOAT: case RAND_INT:
            case SEEDED_RAND: case SEEDED_RAND_FLOAT: case SEEDED_RAND_INT:
                return high?Math.max(0,bound(c.args[0],true)):Math.min(0,bound(c.args[0],false));
            case ADD: return bound(c.args[0],high)+bound(c.args[1],high);
            case SUBTRACT: return bound(c.args[0],high)-bound(c.args[1],!high);
            case PACK: case CAST: return bound(c.args[0],high);
            case SELECT: return high?Math.max(bound(c.args[1],true),bound(c.args[2],true))
                :Math.min(bound(c.args[1],false),bound(c.args[2],false));
            default: throw invalid("LIFETIME_BOUND_UNLOWERED:"+c.op);
        }
    }
    public boolean has(Field field) {
        for(Field f:fields) if(f==field) return true;
        return false;
    }
    /** Includes bound constants/ops so changed user inputs change recipe identity. */
    String canonicalJson() {
        StringBuilder b=new StringBuilder("{\"source\":\"").append(sourceSha256)
            .append("\",\"version\":").append(sourceVersion==null?"null":"\""+sourceVersion+"\"")
            .append(",\"gpu\":").append(gpu).append(",\"local\":").append(localSpace)
            .append(",\"update\":").append(updateProgram)
            .append(",\"sourceIdentity\":").append(sourceIdentity==null?"null":"\""+sourceIdentity+"\"")
            .append(",\"code\":[");
        for(int i=0;i<code.length;i++) {
            if(i>0)b.append(','); Instruction c=code[i];
            b.append("[\"").append(c.op).append("\",\"").append(c.kind).append("\",")
                .append(c.width).append(',').append(c.component).append(",[");
            for(int j=0;j<c.args.length;j++){if(j>0)b.append(',');b.append(c.args[j]);}
            b.append("],[");
            for(int j=0;j<c.values.length;j++){if(j>0)b.append(',');b.append(c.values[j]);}
            b.append(']');
            if(c.op==Op.NATIVE_CURVE)b.append(",\"").append(c.curveReceiver)
                .append("\",\"").append(c.curveSourceSha256).append('"');
            b.append(']');
        }
        b.append("],\"fields\":[");
        for(int i=0;i<fields.length;i++){if(i>0)b.append(',');
            b.append("[\"").append(fields[i]).append("\",").append(outputs[i]).append(']');}
        return b.append("]}").toString();
    }
    private void validateInstruction(int index) {
        Instruction c=code[index];
        if (c==null) throw invalid("INSTRUCTION_NULL");
        for (int a:c.args) if (a<0 || a>=index) throw invalid("REGISTER_ORDER_INVALID");
        int n=c.args.length;
        switch(c.op) {
            case CONST:
                if(n!=0 || c.values.length!=c.width) throw invalid("CONST_ARITY");
                for(double v:c.values) validateNumber(v,c.kind);
                break;
            case OWNER_POSITION:
                if(n!=0 || c.width!=3 || c.kind!=Kind.FLOAT) throw invalid("POSITION_TYPE");
                break;
            case CURRENT_PARTICLE_FIELD: case INITIAL_PARTICLE_FIELD:
                if(n!=0 || c.component<0 || c.component>=FIELD_TABLE.length
                        || c.width!=FIELD_TABLE[c.component].width || c.kind!=FIELD_TABLE[c.component].kind)
                    throw invalid("CURRENT_PARTICLE_FIELD_TYPE");
                break;
            case CURRENT_STEP_DELTA:
                if(n!=0 || c.kind!=Kind.FLOAT || c.width!=1)throw invalid("CURRENT_STEP_DELTA_TYPE");
                break;
            case NATIVE_CURVE:
                if(n!=1 || c.kind!=Kind.FLOAT || c.width<1 || c.width>4
                        || code[c.args[0]].kind!=Kind.FLOAT || code[c.args[0]].width!=1
                        || c.curveReceiver==null || !c.curveReceiver.matches("[/A-Za-z0-9_.:@|\\-]{1,2048}")
                        || c.curveSourceSha256==null || !c.curveSourceSha256.matches("[0-9a-f]{64}")
                        || c.values.length!=3 || !Double.isFinite(c.values[0]) || !Double.isFinite(c.values[1])
                        || !Float.isFinite((float)c.values[0]) || !Float.isFinite((float)c.values[1])
                        || c.values[2]!=Math.rint(c.values[2]) || c.values[2]<0 || c.values[2]>4096)
                    throw invalid("NATIVE_CURVE_RECEIVER_OR_INDEX_TYPE");
                break;
            case OWNER_LOCAL_TO_WORLD_ROW: case OWNER_WORLD_TO_LOCAL_ROW:
            case OWNER_LOCAL_TO_WORLD_NO_SCALE_ROW: case OWNER_WORLD_TO_LOCAL_NO_SCALE_ROW:
                if(n!=0 || c.width!=4 || c.kind!=Kind.FLOAT || c.component<0 || c.component>3)
                    throw invalid("OWNER_MATRIX_ROW_TYPE");
                break;
            case SQRT: case RSQRT: case RCP: case NORMALIZE: case SIN: case COS: case FLOOR: case NEGATE: case ACOS: case ABS:
                if(n!=1 || c.kind!=Kind.FLOAT || code[c.args[0]].kind!=Kind.FLOAT
                        || code[c.args[0]].width!=c.width) throw invalid("UNARY_TYPE");
                break;
            case CMP_LT: case CMP_LE: case CMP_GT: case CMP_GE: case CMP_EQ: case CMP_NE:
                if(n!=2 || c.width!=1 || c.kind!=Kind.BOOL)throw invalid("COMPARE_TYPE");
                for(int a:c.args)if(code[a].width!=1 || code[a].kind==Kind.BOOL)throw invalid("COMPARE_TYPE");
                break;
            case FIND_QUAT_BETWEEN:
                if(n!=2 || c.width!=4 || c.kind!=Kind.FLOAT)throw invalid("FIND_QUAT_TYPE");
                for(int a:c.args)if(code[a].width!=3 || code[a].kind!=Kind.FLOAT)throw invalid("FIND_QUAT_TYPE");
                break;
            case MATRIX_TO_QUAT:
                if(n!=4 || c.width!=4 || c.kind!=Kind.FLOAT) throw invalid("MATRIX_QUAT_TYPE");
                for(int a:c.args)if(code[a].width!=4 || code[a].kind!=Kind.FLOAT)throw invalid("MATRIX_QUAT_TYPE");
                break;
            case POW:
                if(n!=2 || c.kind!=Kind.FLOAT)throw invalid("POW_TYPE");
                for(int a:c.args)if(code[a].kind!=Kind.FLOAT || (code[a].width!=1 && code[a].width!=c.width))
                    throw invalid("POW_TYPE");
                break;
            case FMOD:
                if(n!=2 || c.kind!=Kind.FLOAT)throw invalid("FMOD_TYPE");
                for(int a:c.args)if(code[a].kind!=Kind.FLOAT || (code[a].width!=1 && code[a].width!=c.width))
                    throw invalid("FMOD_TYPE");
                break;
            case ADD: case SUBTRACT: case MUL: case DIV:
                if(n!=2 && !(n==3 && c.op==Op.MUL) || c.kind==Kind.BOOL)
                    throw invalid("ARITHMETIC_ARITY");
                for(int a:c.args) if(code[a].kind==Kind.BOOL
                        || (code[a].width!=1 && code[a].width!=c.width)
                        || (c.kind==Kind.INT && code[a].kind!=Kind.INT)) throw invalid("ARITHMETIC_TYPE");
                break;
            case RAND: case RAND_FLOAT: case RAND_INT:
            case SEEDED_RAND: case SEEDED_RAND_FLOAT: case SEEDED_RAND_INT:
                boolean seeded=seeded(c.op), integer=integerRandom(c.op);
                if(n!=(seeded?4:1) || code[c.args[0]].width!=c.width
                        || c.kind!=(integer?Kind.INT:Kind.FLOAT)
                        || code[c.args[0]].kind==Kind.BOOL
                        || (integer && (c.width!=1 || code[c.args[0]].kind!=Kind.INT))
                        || ((c.op==Op.RAND || c.op==Op.SEEDED_RAND) && code[c.args[0]].kind!=Kind.FLOAT)
                        || (!gpu && ((c.op!=Op.RAND_FLOAT && c.op!=Op.RAND_INT && c.op!=Op.SEEDED_RAND_FLOAT) || c.width!=1))) throw invalid("RANDOM_TYPE");
                for(int j=1;j<n;j++) if(code[c.args[j]].kind!=Kind.INT || code[c.args[j]].width!=1)
                    throw invalid("RANDOM_SEED_TYPE");
                break;
            case COMPONENT:
                if(n!=1 || c.width!=1 || c.component<0 || c.component>=code[c.args[0]].width
                        || c.kind!=code[c.args[0]].kind) throw invalid("COMPONENT_TYPE");
                break;
            case CAST:
                if(n!=1 || c.width!=1 || code[c.args[0]].width!=1) throw invalid("CAST_TYPE");
                break;
            case PACK:
                if(n!=c.width) throw invalid("PACK_ARITY");
                for(int a:c.args) if(code[a].width!=1 || code[a].kind!=c.kind) throw invalid("PACK_TYPE");
                break;
            case SELECT:
                if(n!=3 || code[c.args[0]].kind!=Kind.BOOL || code[c.args[0]].width!=1
                        || code[c.args[1]].width!=c.width || code[c.args[2]].width!=c.width
                        || code[c.args[1]].kind!=c.kind || code[c.args[2]].kind!=c.kind)
                    throw invalid("SELECT_TYPE");
                break;
            default: throw invalid("OP_UNSUPPORTED");
        }
    }
    /** No per-step allocations/JNI; optional current-receiver lookup is once per
     * curve instruction. Commits state and RNG only on full success. */
    public void execute(Context context, Workspace w, State output) {
        if(context==null || !context.available || context.gpu!=gpu || w==null || output==null)
            throw invalid("LIVE_CONTEXT_MISSING_OR_BACKEND_MISMATCH");
        if(!Double.isFinite(context.ownerX) || !Double.isFinite(context.ownerY)
                || !Double.isFinite(context.ownerZ) || (!gpu && (context.cpuLane<0 || context.cpuLane>3)))
            throw invalid("LIVE_CONTEXT_INVALID");
        if(updateProgram && context.currentParticleState==null)throw invalid("CURRENT_PARTICLE_STATE_UNAVAILABLE");
        if(context.initialParticleState!=null && (context.initialParticleState==output
                || context.initialParticleState==context.currentParticleState))
            throw invalid("INITIAL_PARTICLE_STATE_ALIASED");
        w.deterministic=context.deterministicCounter;
        w.nondeterministic=context.nondeterministicCounter; w.cpuSeed=context.cpuSeed;
        double[] r=w.registers;
        for(int i=0;i<code.length;i++) {
            Instruction c=code[i]; int base=i*4;
            if(c.op==Op.NATIVE_CURVE) {
                w.curve=context.currentCurveResolver==null?null:context.currentCurveResolver.resolve(c.curveReceiver);
                if(w.curve==null)throw invalid("CURRENT_NATIVE_CURVE_RECEIVER_UNAVAILABLE:"+c.curveReceiver);
                if(!c.curveSourceSha256.equals(w.curve.sourceSha256))
                    throw invalid("CURRENT_NATIVE_CURVE_RECEIVER_REVISION_MISMATCH:"+c.curveReceiver);
                if(!w.curve.matchesLayout(c.width,(float)c.values[0],(float)c.values[1],(int)c.values[2]))
                    throw invalid("CURRENT_NATIVE_CURVE_RECEIVER_LAYOUT_MISMATCH:"+c.curveReceiver);
            }
            boolean ieee=c.op==Op.RSQRT || c.op==Op.RCP || c.op==Op.FMOD;
            if(c.op==Op.SELECT)ieee=w.ieeeDomain[c.args[r[c.args[0]*4]!=0?1:2]];
            else for(int arg:c.args)ieee|=w.ieeeDomain[arg];
            w.ieeeDomain[i]=false;
            for(int k=0;k<c.width;k++) {
                double value;
                switch(c.op) {
                    case CONST: value=c.values[k]; break;
                    // UE5.1 NiagaraEmitterInstanceShader Modulo -> fmod,
                    // not GLSL's floor-based mod (negative x keeps its sign).
                    case FMOD:
                        value=r[c.args[0]*4+(code[c.args[0]].width==1?0:k)]
                            % r[c.args[1]*4+(code[c.args[1]].width==1?0:k)];
                        break;
                    case OWNER_POSITION: value=k==0?context.ownerX:k==1?context.ownerY:context.ownerZ; break;
                    case CURRENT_PARTICLE_FIELD: case INITIAL_PARTICLE_FIELD:
                        State inputState=c.op==Op.CURRENT_PARTICLE_FIELD?context.currentParticleState:context.initialParticleState;
                        if(inputState==null)
                            throw invalid(c.op==Op.CURRENT_PARTICLE_FIELD?"CURRENT_PARTICLE_STATE_UNAVAILABLE":"INITIAL_PARTICLE_STATE_UNAVAILABLE");
                        Field inputField=FIELD_TABLE[c.component];
                        if(!inputState.has(inputField))
                            throw invalid("CURRENT_PARTICLE_FIELD_UNAVAILABLE:"+inputField.sourceName);
                        value=inputState.data[c.component*4+k];
                        break;
                    case CURRENT_STEP_DELTA:
                        if(!Float.isFinite(context.currentStepDeltaSeconds) || context.currentStepDeltaSeconds<0)
                            throw invalid("CURRENT_STEP_DELTA_UNAVAILABLE_OR_INVALID");
                        value=context.currentStepDeltaSeconds;
                        break;
                    case NATIVE_CURVE:
                        value=w.curve.sample((float)r[c.args[0]*4],k,gpu);
                        break;
                    case OWNER_LOCAL_TO_WORLD_ROW: case OWNER_WORLD_TO_LOCAL_ROW:
                    case OWNER_LOCAL_TO_WORLD_NO_SCALE_ROW: case OWNER_WORLD_TO_LOCAL_NO_SCALE_ROW:
                        if(!context.ownerMatricesAvailable) throw invalid("LIVE_OWNER_MATRIX_UNAVAILABLE");
                        value=(c.op==Op.OWNER_LOCAL_TO_WORLD_ROW?context.ownerLocalToWorld:
                            c.op==Op.OWNER_WORLD_TO_LOCAL_ROW?context.ownerWorldToLocal:
                            c.op==Op.OWNER_LOCAL_TO_WORLD_NO_SCALE_ROW?context.ownerLocalToWorldNoScale:
                            context.ownerWorldToLocalNoScale)[c.component*4+k];
                        break;
                    case SQRT: case RSQRT: case RCP: case SIN: case COS: case NORMALIZE: case FLOOR: case NEGATE: case ACOS: case ABS:
                        value=r[c.args[0]*4+k];
                        if(c.op==Op.SQRT) {
                            if(value<0) throw invalid("SQRT_DOMAIN");value=Math.sqrt(value);
                        } else if(c.op==Op.RSQRT)value=1.0/Math.sqrt(value);
                        else if(c.op==Op.RCP)value=1.0/value;
                        else if(c.op==Op.SIN) value=Math.sin(value);
                        else if(c.op==Op.COS) value=Math.cos(value);
                        else if(c.op==Op.ABS) value=Math.abs(value);
                        else if(c.op==Op.ACOS) {
                            // UE5.1 ArcCosine(Radians) is acos(A), not clamped acos.
                            if(value < -1.0 || value > 1.0) throw invalid("ACOS_DOMAIN");
                            value=Math.acos(value);
                        }
                        else if(c.op==Op.FLOOR) value=Math.floor(value);
                        else if(c.op==Op.NEGATE) value=-value;
                        else {
                            double length=0;for(int axis=0;axis<c.width;axis++) {
                                double v=r[c.args[0]*4+axis];length+=v*v;
                            }
                            if(length<=0 || !Double.isFinite(length)) throw invalid("NORMALIZE_DOMAIN");
                            value/=Math.sqrt(length);
                        }
                        break;
                    case PACK: value=r[c.args[k]*4]; break;
                    case CMP_LT: case CMP_LE: case CMP_GT: case CMP_GE: case CMP_EQ: case CMP_NE: {
                        double left=r[c.args[0]*4],right=r[c.args[1]*4];
                        value=(c.op==Op.CMP_LT?left<right:c.op==Op.CMP_LE?left<=right:
                            c.op==Op.CMP_GT?left>right:c.op==Op.CMP_GE?left>=right:
                            c.op==Op.CMP_EQ?left==right:left!=right)?1:0;
                        break;
                    }
                    case FIND_QUAT_BETWEEN: {
                        int from=c.args[0]*4,to=c.args[1]*4;
                        double x=r[from],y=r[from+1],z=r[from+2],u=r[to],v=r[to+1],t=r[to+2];
                        double norm=Math.sqrt((x*x+y*y+z*z)*(u*u+v*v+t*t));
                        if(norm<1e-6){value=k==3?1:0;break;}
                        double qw=norm+x*u+y*v+z*t,qx,qy,qz;
                        if(qw>=1e-6*norm){qx=y*t-z*v;qy=z*u-x*t;qz=x*v-y*u;}
                        else if(Math.abs(x)>Math.abs(y)){qx=-z;qy=0;qz=x;qw=0;}
                        else{qx=0;qy=-z;qz=y;qw=0;}
                        double length=Math.sqrt(qx*qx+qy*qy+qz*qz+qw*qw);
                        if(!(length>0))throw invalid("FIND_QUAT_DOMAIN");
                        value=(k==0?qx:k==1?qy:k==2?qz:qw)/length;
                        break;
                    }
                    case MATRIX_TO_QUAT: {
                        int a=c.args[0]*4,b=c.args[1]*4,d=c.args[2]*4;
                        double trace=r[a]+r[b+1]+r[d+2];
                        if(trace>0) {
                            double s=.5/Math.sqrt(trace+1);
                            value=k==0?(r[b+2]-r[d+1])*s:k==1?(r[d]-r[a+2])*s:
                                k==2?(r[a+1]-r[b])*s:.25/s;
                        } else {
                            // UE5.1 FastPathLibrary CPU keeps the first axis
                            // on equal diagonals; GPU HLSL uses strict branch
                            // tests and can choose a different quaternion sign.
                            int axis;
                            if(gpu)axis=r[a]>r[b+1] && r[a]>r[d+2]?0:r[b+1]>r[d+2]?1:2;
                            else {
                                axis=r[b+1]>r[a]?1:0;
                                if(r[d+2]>r[c.args[axis]*4+axis])axis=2;
                            }
                            int next=(axis+1)%3,last=(axis+2)%3;
                            double rad=r[c.args[axis]*4+axis]-r[c.args[next]*4+next]-r[c.args[last]*4+last]+1;
                            if(rad<=0)throw invalid("MATRIX_QUAT_DOMAIN");
                            double s=.5/Math.sqrt(rad);
                            value=k==axis?.25/s:k==next?(r[c.args[axis]*4+next]+r[c.args[next]*4+axis])*s:
                                k==last?(r[c.args[axis]*4+last]+r[c.args[last]*4+axis])*s:
                                (r[c.args[next]*4+last]-r[c.args[last]*4+next])*s;
                        }
                        break;
                    }
                    case COMPONENT: value=r[c.args[0]*4+c.component]; break;
                    case CAST:
                        value=r[c.args[0]*4];
                        if(c.kind==Kind.BOOL) value=value==0?0:1;
                        else if(c.kind==Kind.INT && code[c.args[0]].kind==Kind.FLOAT)
                            value=value<0?Math.ceil(value):Math.floor(value);
                        break;
                    case SELECT: value=r[c.args[r[c.args[0]*4]!=0?1:2]*4+k]; break;
                    case POW:
                        double powBase=operand(r,c.args[0],k),powExponent=operand(r,c.args[1],k);
                        // UE5.1.1 NiagaraOpInfo HLSL: pow(max(0,A),B).
                        // Legacy VectorVM FVectorKernelPowSafe instead tests
                        // A>GlobalVectorConstants::SmallNumber (1.e-8f).
                        // Selected backend metadata is already validated above;
                        // this is numerical policy, not GPU dispatch evidence.
                        value=gpu?Math.pow(Math.max(0.0,powBase),powExponent)
                            :(powBase>(double)1.e-8f?Math.pow(powBase,powExponent):0.0);
                        break;
                    case ADD: case SUBTRACT: case MUL: case DIV:
                        value=operand(r,c.args[0],k);
                        for(int a=1;a<c.args.length;a++) {
                            double v=operand(r,c.args[a],k);
                            if(c.op==Op.ADD) value+=v;
                            else if(c.op==Op.SUBTRACT) value-=v;
                            else if(c.op==Op.MUL) value*=v;
                            else { if(v==0) throw invalid("DIV_ZERO"); value/=v;
                                if(c.kind==Kind.INT) value=value<0?Math.ceil(value):Math.floor(value); }
                            if(!(ieee && c.kind==Kind.FLOAT && !Double.isFinite(value)))validateNumber(value,c.kind);
                        }
                        break;
                    default:
                        value=random(c,k,r,context,w);
                }
                // Source reciprocal branches may contain IEEE intermediates
                // discarded by Select. Published particle fields stay finite.
                // Niagara dataset/VM/HLSL numeric operands are float32. A
                // double register container must not accumulate extra precision:
                // SpawnRate floor at a birth boundary otherwise misses a spawn.
                if(c.kind==Kind.FLOAT)value=(float)value;
                if(ieee && c.kind==Kind.FLOAT && !Double.isFinite(value))w.ieeeDomain[i]=true;
                else validateNumber(value,c.kind);
                r[base+k]=value;
            }
        }
        // Validate output bounds before publishing any of its fields/counters.
        for(int i=0;i<fields.length;i++) for(int k=0;k<fields[i].width;k++) {
            double v=r[outputs[i]*4+k];
            if(!Float.isFinite((float)v) && !discardedSpawnTiming(fields[i],r)) throw invalid("OUTPUT_NONFINITE:"+fields[i].sourceName
                +":"+k+":"+v+":source="+sourceIdentity);
            if(fields[i]==Field.LIFETIME && !(v>0 && v<=30)) throw invalid("LIFETIME_RANGE");
        }
        if(updateProgram) { if(output!=context.currentParticleState)output.copyFrom(context.currentParticleState); }
        else java.util.Arrays.fill(output.mask,0);
        for(int i=0;i<fields.length;i++) {
            Field f=fields[i];
            System.arraycopy(r,outputs[i]*4,output.data,f.ordinal()*4,f.width);
            mark(output.mask,f);
        }
        context.deterministicCounter=w.deterministic;
        context.nondeterministicCounter=w.nondeterministic; context.cpuSeed=w.cpuSeed;
    }
    private double operand(double[] r,int reg,int component) {
        return r[reg*4+(code[reg].width==1?0:component)];
    }
    private double random(Instruction c,int component,double[] r,Context ctx,Workspace w) {
        double maximum=r[c.args[0]*4+component];
        if(integerRandom(c.op) && !(maximum>=0 && maximum<=16777216 && maximum==Math.floor(maximum)))
            throw invalid("RANDOM_INTEGER_RANGE");
        float unit;
        if(!gpu && !seeded(c.op)) {
            unit=0;
            // UE5.1 VectorVM FScalarIntKernelRandom consumes ONE stream
            // fraction; FVectorKernelRandom consumes a four-lane register.
            int draws=integerRandom(c.op)?1:4;
            for(int j=0;j<draws;j++) {
                w.cpuSeed=w.cpuSeed*196314165+907633515;
                if(draws==1 || j==ctx.cpuLane) unit=Float.intBitsToFloat(0x3f800000 | (w.cpuSeed>>>9))-1.0f;
            }
        } else {
            boolean seeded=seeded(c.op);
            boolean scalarDraw=!seeded && c.op!=Op.RAND;
            if(component==0 || scalarDraw) {
                int count=seeded?++w.deterministic:--w.nondeterministic;
                int s1=seeded?(int)r[c.args[1]*4]:ctx.threadId;
                int s2=seeded?(int)r[c.args[2]*4]:ctx.tickCounter;
                int s3=seeded?(int)r[c.args[3]*4]:ctx.threadId;
                int width=scalarDraw?1:c.width;
                boolean three=seeded && width<4;
                if(three) SolumNiagaraRandom.rand3(s1,s2,s3,count,w.random);
                else SolumNiagaraRandom.rand4(count,s1,s2,s3,w.random);
            }
            unit=w.random[scalarDraw?0:component];
        }
        float value=unit*(float)maximum;
        if(!Float.isFinite(value)) throw invalid("RANDOM_NONFINITE");
        return integerRandom(c.op)?(int)value:value;
    }
    /** UE5.1 EmitterInstance1473/1759 consumes timing only for Count>0.
     * A zero-rate module may publish IEEE reciprocal timing in an empty
     * SpawnInfo. Preserve that source data; never relax active timing or
     * particle/material fields and never replace infinity with a fake zero. */
    private boolean discardedSpawnTiming(Field field,double[] registers) {
        Field count;
        if(field==Field.EMITTER_SPAWN_INTERVAL || field==Field.EMITTER_SPAWN_INTERP_START)
            count=Field.EMITTER_SPAWN_COUNT;
        else if(field==Field.EMITTER_BURST_INTERVAL || field==Field.EMITTER_BURST_INTERP_START)
            count=Field.EMITTER_BURST_COUNT;
        else return false;
        if(!updateProgram)return false;
        for(int i=0;i<fields.length;i++)if(fields[i]==count)
            return registers[outputs[i]*4]==0;
        return false;
    }
    private static boolean seeded(Op op) {
        return op==Op.SEEDED_RAND || op==Op.SEEDED_RAND_FLOAT || op==Op.SEEDED_RAND_INT;
    }
    private static boolean integerRandom(Op op) { return op==Op.RAND_INT || op==Op.SEEDED_RAND_INT; }
    private static void validateNumber(double value,Kind kind) {
        if(!Double.isFinite(value)) throw invalid("NONFINITE");
        if(kind==Kind.INT && (value!=Math.rint(value) || value<Integer.MIN_VALUE || value>Integer.MAX_VALUE))
            throw invalid("INT32_RANGE");
        if(kind==Kind.BOOL && value!=0 && value!=1) throw invalid("BOOL_RANGE");
    }
    private static IllegalArgumentException invalid(String reason) {
        return new IllegalArgumentException("vfx_birth_"+reason);
    }
}
