package com.solum.engine.vfx;

import android.content.res.AssetManager;
import android.graphics.Bitmap;

import com.google.android.filament.Box;
import com.google.android.filament.Engine;
import com.google.android.filament.EntityManager;
import com.google.android.filament.Fence;
import com.google.android.filament.IndexBuffer;
import com.google.android.filament.LightManager;
import com.google.android.filament.Material;
import com.google.android.filament.MaterialInstance;
import com.google.android.filament.RenderableManager;
import com.google.android.filament.Scene;
import com.google.android.filament.Texture;
import com.google.android.filament.TextureSampler;
import com.google.android.filament.VertexBuffer;

import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import java.nio.FloatBuffer;
import java.nio.IntBuffer;
import java.nio.ShortBuffer;
import java.util.Arrays;

/**
 * One pooled Filament presenter owned exclusively by {@link SolumFilamentVfxBackend}.
 * Sprite, ribbon and mesh are physical geometry families in one coherent draw; Light is a real
 * Filament point light. Effekseer/Niagara concepts are donors, never runtime renderers.
 */
final class SolumFilamentHeroVfxPresenter {
    /** Backend lifetime owns immutable verified textures shared by components.
     * Material instances/samplers and current inputs remain component-local. */
    interface SharedTextureOwner {
        Texture find(SolumVfxResourceCatalog.Resource descriptor);
        void admit(SolumVfxResourceCatalog.Resource descriptor,Texture texture);
    }
    private SharedTextureOwner sharedTextureOwner;
    void setSharedTextureOwner(SharedTextureOwner owner) {
        if(resourceTextureCount!=0 || released)throw new IllegalStateException("vfx_texture_owner_late_binding");
        sharedTextureOwner=owner;
    }
    /** Local integration-proof seam. Same executor; caller owns program/texture lifetimes,
     * presenter owns returned instances. Null means the existing material path. */
    interface PreparedMaterialProvider {
        MaterialInstance create(SolumVfxSystem.Layer layer, SolumFilamentHeroVfxPresenter owner) throws Exception;
        /** Cold capacity declaration; normal providers retain their original slot budget. */
        default boolean usesSourceDistortionPass() {return false;}
        default boolean requiresSourceDistortion(SolumVfxSystem.Layer layer) {return false;}
        /** Same source kernel/resources as color; presenter owns returned instance. */
        default MaterialInstance createSourceDistortion(SolumVfxSystem.Layer layer,
                SolumFilamentHeroVfxPresenter owner) throws Exception {
            throw new IllegalStateException("vfx_source_distortion_provider_required");
        }
        /** Caller owns View/resolve lifetime; current publication must precede draws.
         * Native receipts after render remain independent execution truth. */
        default void publishSourceDistortionInputs(SolumVfxFrameContext frame) {
            throw new IllegalStateException("vfx_source_distortion_current_view_publication_required");
        }
        default boolean usesSourceIndexedMaterialStream() {return false;}
        default void publishSourceCurrentViewInputs(MaterialInstance material,SolumVfxFrameContext frame) {
            throw new IllegalStateException("vfx_source_current_view_provider_required");
        }
        /** Current affine axes are the actual admitted geometry producer, not
         * a second particle simulation. Singleton-only uniform consumers must
         * reject multi-particle layers rather than share the last particle. */
        default void publishSourceInstanceInputs(SolumVfxSystem.Layer layer,MaterialInstance material,
                float x,float y,float z,float ax,float ay,float az,float bx,float by,float bz,
                float cx,float cy,float cz,int particle) {
            throw new IllegalStateException("vfx_source_current_instance_provider_required");
        }
        /** Original renderer property, not an inferred particle/card direction. */
        default boolean sourceMeshCameraPlane(SolumVfxSystem.Layer layer) {return false;}
        default boolean sourceMeshVelocity(SolumVfxSystem.Layer layer) {return false;}
        default boolean sourceMeshCameraPosition(SolumVfxSystem.Layer layer) {return false;}
        default SolumVfxSpriteFacing.Profile sourceSpriteProfile(SolumVfxSystem.Layer layer) {return null;}
        default SolumVfxSourceRibbonProfile sourceRibbonProfile(SolumVfxSystem.Layer layer) {return null;}
        /** Source current proxy-bounds squared distance in cm, source current
         * View LODDistanceFactor, and the compiled program's uvFlipV (0/1).
         * Missing producer must fail, never substitute a guessed FOV/fixed16. */
        default void publishSourceRibbonViewInputs(SolumVfxSystem.Layer layer,SolumVfxFrameContext frame,float[] inputs) {
            throw new IllegalStateException("vfx_source_ribbon_current_view_producer_required");
        }
        /** Exact source renderer/dataset binding, not State.has inference. */
        default SolumVfxSourceRendererOrder.Profile sourceRendererOrder(SolumVfxSystem.Layer layer) {return null;}
        default boolean usesSourceSubImageContract(SolumVfxSystem.Layer layer){return false;}
        default boolean sourceSubImageBound(SolumVfxSystem.Layer layer){throw new IllegalStateException("vfx_source_subimage_binding_required");}
        default boolean sourceSubImageBlend(SolumVfxSystem.Layer layer){throw new IllegalStateException("vfx_source_subimage_blend_required");}
        /** Exact compiled renderer binding/defaults, not State.has-derived mask. */
        default SolumVfxBirthProgram.RendererMaterialBindings sourceMaterialBindings(SolumVfxSystem.Layer layer) {
            throw new IllegalStateException("vfx_source_material_renderer_binding_required");
        }
        default void publishSourceMaterialHostInputs(SolumVfxSystem.Layer layer,int component,long frameId,
                SourceMaterialHostInputs current) {
            throw new IllegalStateException("vfx_source_material_current_host_publication_required");
        }
    }
    /** Borrowed per-particle/current-component host publication, reused without
     * allocation. A callback must explicitly publish even an empty host store. */
    static final class SourceMaterialHostInputs {
        private long frame=-1;private int component,mask;private boolean randomBound;
        private float random;private final float[] banks=new float[16];
        void invalidate(){frame=-1;}
        boolean matches(int component,long frame){return frame>=0 && this.component==component && this.frame==frame;}
        void publish(int component,long frame,int mask,float[] values,boolean randomBound,float random) {
            if(component==0 || frame<0 || (mask & ~15)!=0
                    || (mask!=0 && (values==null || values.length!=16))
                    || (randomBound && !Float.isFinite(random)))
                throw new IllegalArgumentException("vfx_source_material_host_publication_invalid");
            for(int bank=0;bank<4;bank++)if((mask & (1<<bank))!=0)
                for(int channel=0;channel<4;channel++)if(!Float.isFinite(values[bank*4+channel]))
                    throw new IllegalArgumentException("vfx_source_material_host_bank_nonfinite");
            for(int bank=0;bank<4;bank++)if((mask & (1<<bank))!=0)
                System.arraycopy(values,bank*4,banks,bank*4,4);
            this.mask=mask;this.randomBound=randomBound;this.random=random;
            this.component=component;this.frame=frame;
        }
        void write(int component,long frame,SolumVfxBirthProgram.RendererMaterialBindings binding,
                SolumVfxBirthProgram.State particle,float[] output) {
            if(this.component!=component || this.frame!=frame || frame<0 || binding==null)
                throw new IllegalStateException("vfx_source_material_host_frame_or_owner_mismatch");
            binding.write(particle,mask,banks,randomBound,random,output);
        }
        void writeMesh(int component,long frame,SolumVfxBirthProgram.RendererMaterialBindings binding,
                SolumVfxBirthProgram.State particle,float[] output) {
            // Pinned UE5.1 NiagaraRendererMeshes host switch updates dynamic
            // banks but has no MaterialRandom case (unlike the sprite owner).
            if(randomBound)throw new IllegalStateException("vfx_source_mesh_host_random_not_consumed_by_ue51");
            write(component,frame,binding,particle,output);
        }
    }
    private final SourceMaterialHostInputs sourceMaterialHost=new SourceMaterialHostInputs();
    private final long[] sourceRendererOrderScratch=new long[MAX_CLOCK_SLOTS];
    private final float[] sourceGeometryModelScratch=new float[16];
    private int sourceMaterialHostLayer=-1;
    private final float[] sourceMaterialValues=new float[SolumVfxBirthProgram.RendererMaterialBindings.VALUES];
    private long currentGeometryFrame=-1;
    private final SolumVfxBirthProgram.RendererMaterialBindings[] sourceMaterialBindings=
        new SolumVfxBirthProgram.RendererMaterialBindings[SolumVfxEventExecution.MAX_LAYERS];
    private PreparedMaterialProvider preparedMaterialProvider;
    private SolumFilamentAuthoredMaterialPrograms authoredMaterialPrograms;
    private boolean sourceDistortionPairSlots;
    private final int[] materialTimeBindings = new int[MAX_MATERIAL_BINDINGS];

    void setPreparedMaterialProvider(PreparedMaterialProvider provider) {
        if (boundRecipe != null || released || renderable != 0) {
            throw new IllegalStateException("vfx_prepared_provider_requires_unbound_presenter");
        }
        preparedMaterialProvider = provider;
        sourceDistortionPairSlots=provider!=null && provider.usesSourceDistortionPass();
    }
    private static final int MAX_QUADS = SolumVfxRecipeCompiler.MAX_OUTPUT_QUADS;
    // Material spans are contiguous runs, not particles. Keep the old renderable primitive
    // count instead of doubling per-frame Filament overhead for a larger imported VFX budget.
    private static final int MAX_DRAW_SPANS = 128;
    private static final boolean CONTRACT_TRACE = "1".equals(System.getenv("SOLUM_VFX_LAYER_RECEIPTS"));
    private static final long[] GEOMETRY_TRACE_FRAMES = geometryTraceFrames();
    private static long[] geometryTraceFrames() {
        String value = System.getenv("SOLUM_VFX_GEOMETRY_TRACE_FRAMES");
        if (value == null || value.isEmpty()) return new long[0];
        String[] values = value.split(",", -1);
        if (values.length > 16) throw new IllegalArgumentException("vfx_geometry_trace_frame_budget");
        long[] result = new long[values.length];
        for (int i = 0; i < values.length; i++) {
            result[i] = Long.parseLong(values[i]);
            if (result[i] < 1 || result[i] > 10000)
                throw new IllegalArgumentException("vfx_geometry_trace_frame_range");
        }
        return result;
    }
    private boolean geometryTraceRequested() {
        for (long frame : GEOMETRY_TRACE_FRAMES) if (frame == currentGeometryFrame) return true;
        return false;
    }
    private final int[] executedLayerQuads = new int[SolumVfxEventExecution.MAX_LAYERS];
    private final int[] executedAtlasFrame = new int[SolumVfxEventExecution.MAX_LAYERS];
    private final float[] executedLayerLight = new float[SolumVfxEventExecution.MAX_LAYERS];
    private int executingLayer;
    private static final int VERTICES_PER_QUAD = 4;
    private static final int INDICES_PER_QUAD = 6;
    private static final int FLOATS_PER_VERTEX = 17;
    private static final int BYTES_PER_VERTEX = FLOATS_PER_VERTEX * 4;
    private static final int RING_SIZE = 3;
    private static final int MAX_STATEFUL_ELEMENTS = 256;
    private static final int MAX_SHARED_EVENTS = 16;
    private static final int MAX_CLOCK_SLOTS = SolumVfxEventExecution.MAX_LAYERS * 128;
    private final long[] particleClockEvents = new long[MAX_SHARED_EVENTS + 1];
    private final SolumVfxCompiledRecipe[] particleClockOwners =
        new SolumVfxCompiledRecipe[MAX_SHARED_EVENTS + 1];
    private final boolean[] particleClockInitialized;
    private final boolean[] particleClockAlive;
    private final float[] particleClockGeneration;
    private int particleClockEventSlot;
    private SolumVfxBirthProgram.ContextProvider birthContextProvider;
    private final SolumVfxBirthProgram.Context birthContext=new SolumVfxBirthProgram.Context();
    private final SolumVfxBirthProgram.Workspace birthWorkspace=new SolumVfxBirthProgram.Workspace();
    private final SolumVfxBirthProgram.State[] birthStates;
    private final SolumVfxBirthProgram.State[] initialBirthStates;
    private final long[] sourceUpdateFrames;
    private final SolumVfxRuntime.SourceParticleStep[] sourceParticles=
        new SolumVfxRuntime.SourceParticleStep[SolumVfxSystem.MAX_LAYERS];
    private final SolumVfxSourceRibbonBuffers[] sourceRibbons=
        new SolumVfxSourceRibbonBuffers[SolumVfxSystem.MAX_LAYERS];
    private final float[] sourceRibbonViewInputs=new float[3];
    private final SolumVfxRuntime.SourceParticleStep.Executor[] sourceParticleExecutors=
        new SolumVfxRuntime.SourceParticleStep.Executor[SolumVfxSystem.MAX_LAYERS];
    private long sourceDispatchFrame;
    private int sourceDispatchEntity;
    private SolumVfxBirthProgram.State selectedBirth;
    private long birthProgramsExecuted;
    private long sourceUpdateProgramsExecuted;
    private long sourceClockBirths;
    private SolumVfxRuntime.SourceEmitterStep sourceDispatchEmitter;
    private boolean sourceEmissionAllowed = true;
    private boolean sourceResetPending;
    long sourceClockBirthsForProof() { return sourceClockBirths; }
    void stopSourceEmission() { requireLive(); sourceEmissionAllowed = false; }
    void resetSourceSimulation() {
        requireLive(); sourceEmissionAllowed = true; sourceResetPending = true;
        sourceMaterialHost.invalidate();sourceMaterialHostLayer=-1;
        for(SolumVfxRuntime.SourceParticleStep particles:sourceParticles)if(particles!=null)particles.reset();
    }
    int sourceClockAliveForProof() {
        int count=0;
        for(int i=0;i<particleClockInitialized.length;i++)
            if(particleClockInitialized[i] && particleClockAlive[i])count++;
        return count;
    }

    void setBirthContextProvider(SolumVfxBirthProgram.ContextProvider provider) {
        // A source provider replacement invalidates its native population,
        // not an unrelated authored construction timeline's prepared children.
        if(constructionSourceTicks!=null)closeConstructionStages();
        sourceDispatchEntity=0;sourceWorldFrame=Long.MIN_VALUE;
        for(SolumVfxRuntime.SourceParticleStep particles:sourceParticles)if(particles!=null)particles.closeGpuExecutor();
        birthContextProvider=provider;
        sourceMaterialHost.invalidate();sourceMaterialHostLayer=-1;
        sourceDispatchEmitter=null;
        Arrays.fill(sourceParticles,null);Arrays.fill(sourceParticleExecutors,null);
        Arrays.fill(particleClockOwners,null); // new dispatch authority invalidates old births
    }

    /** Original SCS binding prepares the source consumer, before any frame.
     * Particle states are the existing prepared presenter states, not clones. */
    void bindSourceParticleDispatch(SolumVfxCompiledRecipe recipe,int entity) {
        requireLive();
        validateSourceParticleDispatch(recipe,entity,birthContextProvider);
        sourceMaterialHost.invalidate();sourceMaterialHostLayer=-1;
        SolumVfxRuntime.SourceParticleStep[] prepared=new SolumVfxRuntime.SourceParticleStep[sourceParticles.length];
        SolumVfxSourceRibbonBuffers[] preparedRibbons=new SolumVfxSourceRibbonBuffers[sourceParticles.length];
        int offset=0;
        try {for(int layerIndex=0;layerIndex<recipe.system.layers.length;layerIndex++) {
            final SolumVfxSystem.Layer layer=recipe.system.layers[layerIndex];final int index=layerIndex;
            if(recipe.sourceGpuProgramme(index)!=null){offset+=layer.budget;continue;}
            prepared[index]=new SolumVfxRuntime.SourceParticleStep(entity,birthStates,initialBirthStates,offset,layer.budget);
            SolumVfxSourceRibbonProfile ribbonProfile=preparedMaterialProvider==null?null:preparedMaterialProvider.sourceRibbonProfile(layer);
            if(ribbonProfile!=null) {
                if(layer.renderer!=SolumVfxSystem.RendererType.RIBBON || !sourceIndexedMaterialStream)
                    throw new IllegalStateException("vfx_source_ribbon_profile_renderer_or_stream_mismatch");
                preparedRibbons[index]=new SolumVfxSourceRibbonBuffers(ribbonProfile,layer.budget);
            }
            if(birthContextProvider.supportsRecordedSourcePlayback()) {
                prepared[index].bindRecordedSource(birthContextProvider.recordedEmitterForLayer(layer.id));
            } else if(layer.birthProgram.gpu) {
                String emitter=layer.birthProgram.sourceIdentity.substring(0,
                    layer.birthProgram.sourceIdentity.length()-".SpawnScript".length())+".EmitterUpdateScript";
                prepared[index].bindGpuExecutor(emitter,birthContextProvider.sourceGpuExecutor(
                    layer.birthProgram,layer.updateProgram,index,layer.budget));
            }
            offset+=layer.budget;
        }} catch(RuntimeException failure) {
            for(SolumVfxRuntime.SourceParticleStep particles:prepared)if(particles!=null)particles.closeGpuExecutor();
            throw failure;
        }
        for(int index=0;index<sourceParticles.length;index++) {
            if(sourceParticles[index]!=null)sourceParticles[index].closeGpuExecutor();
            sourceParticles[index]=prepared[index];
            sourceRibbons[index]=preparedRibbons[index];
            sourceParticleExecutors[index]=!birthContextProvider.supportsRecordedSourcePlayback()
                && index<recipe.system.layers.length && !recipe.system.layers[index].birthProgram.gpu
                ?sourceParticleExecutor(recipe.system.layers[index],index):null;
        }
        sourceDispatchEntity=entity;
    }

    void validateSourceParticleDispatch(SolumVfxCompiledRecipe recipe,int entity,
            SolumVfxBirthProgram.ContextProvider provider) {
        requireLive();
        if(sharedEventCapacity || entity==0 || recipe==null || recipe.source.sourceIdentity==null
                || provider==null || !(provider.supportsSourceParticleDispatch() || provider.supportsRecordedSourcePlayback()))
            throw new IllegalStateException("vfx_source_particle_dispatch_binding_required");
        if(provider.supportsRecordedSourcePlayback()
                && (!recipe.source.sourceIdentity.asset.equals(provider.recordedSourceAsset())
                    || !provider.recordedSourceDigest().equals(recipe.source.recordedStateSha256)))
            throw new IllegalStateException("vfx_recorded_source_asset_identity_mismatch");
        // Validate the complete bundle before assigning any consumer. GPU spawn
        // counters/clipping differ from CPU dispatch; never silently substitute.
        for(SolumVfxSystem.Layer layer:recipe.system.layers) {
            if(recipe.source.recordedStateSha256!=null) {
                if(!provider.supportsRecordedSourcePlayback())
                    throw new IllegalStateException("vfx_recorded_recipe_requires_recorded_provider");
                provider.recordedEmitterForLayer(layer.id);continue;
            }
            if(layer.birthProgram==null || layer.updateProgram==null)
                throw new IllegalStateException("vfx_source_complete_particle_bodies_required");
            if(layer.birthProgram.gpu!=layer.updateProgram.gpu)
                throw new IllegalStateException("vfx_source_particle_stage_backend_mismatch");
            int index=SolumVfxEventExecution.index(recipe.system,layer.id);
            if(!provider.supportsRecordedSourcePlayback() && layer.birthProgram.gpu
                    &&recipe.sourceGpuProgramme(index)==null&&!provider.supportsSourceGpuParticleDispatch())
                throw new IllegalStateException("vfx_source_gpu_particle_dispatch_required");
        }
    }

    private SolumVfxRuntime.SourceParticleStep.Executor sourceParticleExecutor(final SolumVfxSystem.Layer layer,final int index) {
            return new SolumVfxRuntime.SourceParticleStep.Executor() {
                public boolean supportsInterpolatedSpawn() {return birthContextProvider.supportsSourceInterpolatedDispatch();}
                public void spawnInterpolated(int slot,int execIndex,int count,long before,float interval,float start,int group,
                        float delta,float spawnTime,float updateTime,SolumVfxBirthProgram.State state,SolumVfxBirthProgram.State initial) {
                    clearSourceContext();
                    prepareSourceParticleInputs(state,true);
                    if(delta==0 || !Float.isFinite(spawnTime/delta))
                        throw new IllegalStateException("vfx_source_interpolation_alpha_unavailable");
                    sourceDispatchEmitter.publishInterpolatedParticleInputs(sourceDispatchEntity,sourceDispatchFrame,
                        spawnTime/delta,layer.birthProgram.interpolatedControllerFields,state);
                    birthContextProvider.prepareSourceInterpolatedBirth(layer.birthProgram,sourceDispatchFrame,index,slot,
                        execIndex,count,before,interval,start,group,delta,spawnTime,updateTime,birthContext);
                    if(birthContext.currentParticleState!=state)
                        throw new IllegalStateException("vfx_source_birth_controller_state_replaced");
                    layer.birthProgram.execute(birthContext,birthWorkspace,state);birthProgramsExecuted++;
                    initial.copyFrom(state);
                    update(slot,execIndex,count,updateTime,state,initial);
                }
                public void update(int slot,int execIndex,int originalCount,float delta,
                        SolumVfxBirthProgram.State state,SolumVfxBirthProgram.State initial) {
                    clearSourceContext();birthContext.currentParticleState=state;birthContext.initialParticleState=initial;
                    prepareSourceParticleInputs(state,false);
                    birthContextProvider.prepareSourceUpdate(layer.updateProgram,sourceDispatchFrame,index,slot,
                        execIndex,originalCount,delta,state,initial,birthContext);
                    if(birthContext.currentParticleState!=state || birthContext.initialParticleState!=initial
                            || birthContext.currentStepDeltaSeconds!=delta)
                        throw new IllegalStateException("vfx_source_update_batch_owner_or_delta_mismatch");
                    layer.updateProgram.execute(birthContext,birthWorkspace,state);sourceUpdateProgramsExecuted++;
                }
                public void spawn(int slot,int execIndex,int count,long before,float interval,float start,int group,
                        SolumVfxBirthProgram.State state,SolumVfxBirthProgram.State initial) {
                    clearSourceContext();
                    prepareSourceParticleInputs(state,true);
                    birthContextProvider.prepareSourceBirth(layer.birthProgram,sourceDispatchFrame,index,slot,
                        execIndex,count,before,interval,start,group,birthContext);
                    if(birthContext.currentParticleState!=state)
                        throw new IllegalStateException("vfx_source_birth_controller_state_replaced");
                    layer.birthProgram.execute(birthContext,birthWorkspace,state);birthProgramsExecuted++;
                }
            };
    }
    private void clearSourceContext() {
        birthContext.available=false;birthContext.currentComponentNativeEntity=sourceDispatchEntity;
        birthContext.ownerMatricesAvailable=false;birthContext.currentParticleState=null;birthContext.initialParticleState=null;
        birthContext.currentStepDeltaSeconds=Float.NaN;birthContext.currentCurveResolver=null;
    }
    private void prepareSourceParticleInputs(SolumVfxBirthProgram.State state,boolean birth) {
        if(sourceDispatchEmitter==null)throw new IllegalStateException("vfx_source_particle_controller_not_current");
        if(birth)state.beginSourceBirth();
        sourceDispatchEmitter.publishParticleInputs(sourceDispatchEntity,sourceDispatchFrame,state);
        birthContext.currentParticleState=state;
    }

    long birthProgramsExecuted() { return birthProgramsExecuted; }
    long sourceUpdateProgramsExecuted() { return sourceUpdateProgramsExecuted; }
    private static final int MAX_RESOURCE_TEXTURES = 32;
    private static final int MAX_MATERIAL_BINDINGS = 32;
    private static final int MAX_MESH_TEMPLATES = 8;
    // A mixed-source VFX frame may exceed 65535 rebased vertices even when each
    // source mesh uses uint16 local indices. Keep a bounded uint32 batch; overflow
    // still fails atomically instead of silently dropping an imported layer.
    private static final int MAX_INDEXED_VERTICES = 98304;
    private static final int MAX_INDEXED_INDICES = 98304;
    // Bounded cold recorded-source geometry. The source's full population must
    // not be clipped to legacy authored-effect budgets. Live limits stay intact.
    private static final int MAX_RECORDED_INDEXED_ELEMENTS = 393216;
    private final int quadCapacity,indexedVertexCapacity,indexedIndexCapacity;
    private final int uploadRingSize;
    private final int indexedFloatsPerVertex;
    private final boolean sourceIndexedMaterialStream;
    private final boolean sharedEventCapacity;
    /** Renderer allocation envelope, not source semantics or another executor. */
    static final class Capacity {
        final int quads,vertices,indices;
        final long uploadBytes;
        final int uploadRingSize;
        final boolean sourceIndexedMaterialStream;
        final boolean recordedCapacity;
        Capacity(int quads,int vertices,int indices) {
            this(quads,vertices,indices,false);
        }
        Capacity(int quads,int vertices,int indices,boolean sourceIndexedMaterialStream) {
            this(quads,vertices,indices,sourceIndexedMaterialStream,false);
        }
        Capacity(int quads,int vertices,int indices,boolean sourceIndexedMaterialStream,boolean recorded) {
            int vertexLimit=recorded&&sourceIndexedMaterialStream?MAX_RECORDED_INDEXED_ELEMENTS:MAX_INDEXED_VERTICES;
            int indexLimit=recorded&&sourceIndexedMaterialStream?MAX_RECORDED_INDEXED_ELEMENTS:MAX_INDEXED_INDICES;
            if(quads<1 || quads>MAX_QUADS || vertices<3 || vertices>vertexLimit
                    || indices<3 || indices>indexLimit)
                throw new IllegalArgumentException("vfx_component_geometry_capacity_unavailable");
            this.quads=quads;this.vertices=vertices;this.indices=indices;
            this.sourceIndexedMaterialStream=sourceIndexedMaterialStream;
            this.recordedCapacity=recorded&&sourceIndexedMaterialStream;
            // Finite recorded playback has one blocking readback per frame.
            // Two fence-protected slots suffice; live triple buffering stays
            // unchanged. This is memory policy, never population truncation.
            uploadRingSize=this.recordedCapacity?2:RING_SIZE;
            uploadBytes=uploadRingSize*((long)quads*VERTICES_PER_QUAD*BYTES_PER_VERTEX
                +(long)vertices*(sourceIndexedMaterialStream?SolumVfxIndexedMeshBatch.SOURCE_FLOATS_PER_VERTEX
                    :SolumVfxIndexedMeshBatch.FLOATS_PER_VERTEX)*4+(long)indices*4);
        }
        static Capacity forRecipe(SolumVfxCompiledRecipe recipe) {
            return forRecipe(recipe,false);
        }
        static Capacity forRecipe(SolumVfxCompiledRecipe recipe,boolean sourceMaterialStream) {
            if(recipe==null || recipe.system==null || !recipe.system.valid())
                throw new IllegalArgumentException("vfx_component_recipe_missing");
            long vertices=0,indices=0;
            for(SolumVfxSystem.Layer layer:recipe.system.layers) {
                if((sourceMaterialStream && layer.renderer==SolumVfxSystem.RendererType.SPRITE)
                        || SolumVfxMaterialProgram.needsIndexedQuad(layer)) {
                    if(layer.budget<1)throw new IllegalArgumentException("vfx_component_sprite_capacity_invalid");
                    int quadBudget=sourceMaterialStream?layer.budget:SolumVfxSystem.outputQuadBudget(layer);
                    vertices+=(long)4*quadBudget;indices+=(long)6*quadBudget;
                    continue;
                }
                if(layer.renderer!=SolumVfxSystem.RendererType.MESH)continue;
                SolumVfxResourceCatalog.Resource resource=SolumVfxResourceCatalog.find(layer.meshResourceId);
                if(resource==null)throw new IllegalArgumentException("vfx_component_source_mesh_missing");
                // Vertex count is not a topology/ABI discriminator: a genuine
                // imported indexed plane can have exactly four vertices. The
                // cold backend verifies the payload before source admission.
                if(resource.vertexCount<3)
                    throw new IllegalArgumentException("vfx_component_source_mesh_capacity_invalid");
                if(resource.indexCount<3 || layer.budget<1)
                    throw new IllegalArgumentException("vfx_component_source_mesh_capacity_invalid");
                vertices+=(long)resource.vertexCount*layer.budget;
                indices+=(long)resource.indexCount*layer.budget;
            }
            boolean recorded=recipe.source.recordedStateSha256!=null&&sourceMaterialStream;
            int limit=recorded?MAX_RECORDED_INDEXED_ELEMENTS:MAX_INDEXED_VERTICES;
            if(vertices>limit || indices>(recorded?MAX_RECORDED_INDEXED_ELEMENTS:MAX_INDEXED_INDICES))
                throw new IllegalArgumentException("vfx_component_indexed_geometry_capacity_unavailable");
            return new Capacity(Math.max(1,recipe.maximumQuads),(int)Math.max(3,vertices),(int)Math.max(3,indices),sourceMaterialStream,recorded);
        }
        static Capacity forRecordedRecipe(SolumVfxCompiledRecipe recipe,SolumVfxRecordedSource source) {
            return forRecordedRecipe(recipe,source,null);
        }
        static Capacity forRecordedRecipe(SolumVfxCompiledRecipe recipe,SolumVfxRecordedSource source,
                PreparedMaterialProvider provider) {
            if(recipe==null || source==null || recipe.source.recordedStateSha256==null
                    || !recipe.source.recordedStateSha256.equals(source.recordedSourceDigest())
                    || recipe.source.sourceIdentity==null || !recipe.source.sourceIdentity.asset.equals(source.system))
                throw new IllegalArgumentException("vfx_recorded_capacity_identity_mismatch");
            int[] vertexSizes=new int[recipe.system.layers.length],indexSizes=new int[vertexSizes.length];
            for(int layer=0;layer<vertexSizes.length;layer++) {
                SolumVfxSystem.Layer definition=recipe.system.layers[layer];
                if(definition.renderer==SolumVfxSystem.RendererType.SPRITE) {
                    vertexSizes[layer]=4;indexSizes[layer]=6;
                } else if(definition.renderer==SolumVfxSystem.RendererType.MESH) {
                    SolumVfxResourceCatalog.Resource resource=SolumVfxResourceCatalog.find(definition.meshResourceId);
                    if(resource==null || resource.vertexCount<3 || resource.indexCount<3)
                        throw new IllegalArgumentException("vfx_recorded_capacity_geometry_missing");
                    vertexSizes[layer]=resource.vertexCount;indexSizes[layer]=resource.indexCount;
                } else if(definition.renderer==SolumVfxSystem.RendererType.RIBBON) {
                    SolumVfxSourceRibbonProfile profile=provider==null?null:provider.sourceRibbonProfile(definition);
                    if(profile==null)throw new IllegalArgumentException("vfx_recorded_ribbon_source_profile_required");
                    // Upper bound only; groups remove connections and never add
                    // a second source owner or truncate a source population.
                    vertexSizes[layer]=4*profile.maximumFactor;indexSizes[layer]=6*profile.maximumFactor;
                } else throw new IllegalArgumentException("vfx_recorded_capacity_renderer_unsupported");
            }
            long peakVertices=3,peakIndices=3;
            for(int frame=0;frame<source.recordedFrameCount();frame++) {
                long vertices=0,indices=0;
                for(int layer=0;layer<vertexSizes.length;layer++) {
                    int count=source.recordedLayerCountAt(recipe.system.layers[layer].id,frame);
                    if(count>recipe.system.layers[layer].budget)
                        throw new IllegalArgumentException("vfx_recorded_capacity_particle_budget_mismatch");
                    vertices+=(long)count*vertexSizes[layer];indices+=(long)count*indexSizes[layer];
                }
                peakVertices=Math.max(peakVertices,vertices);peakIndices=Math.max(peakIndices,indices);
            }
            if(peakVertices>MAX_RECORDED_INDEXED_ELEMENTS || peakIndices>MAX_RECORDED_INDEXED_ELEMENTS)
                throw new IllegalArgumentException("vfx_recorded_capacity_geometry_limit");
            return new Capacity(Math.max(1,recipe.maximumQuads),(int)peakVertices,(int)peakIndices,true,true);
        }
    }
    private static final float TAU = (float)(Math.PI * 2.0);

    private final Engine engine;
    private final Scene scene;
    private final AssetManager assets;
    private final Box bounds = new Box(0, 0, 0, 16, 16, 16);
    private final ByteBuffer[] uploadBytes = new ByteBuffer[RING_SIZE];
    private final FloatBuffer[] uploadFloats = new FloatBuffer[RING_SIZE];
    private final ByteBuffer[] indexedUploadBytes = new ByteBuffer[RING_SIZE];
    private final FloatBuffer[] indexedUploadFloats = new FloatBuffer[RING_SIZE];
    private final ByteBuffer[] indexedIndexBytes = new ByteBuffer[RING_SIZE];
    private final IntBuffer[] indexedUploadIndices = new IntBuffer[RING_SIZE];
    private final SolumVfxIndexedMeshBatch[] indexedBatches =
        new SolumVfxIndexedMeshBatch[RING_SIZE];
    private final Fence[] fences = new Fence[RING_SIZE];
    private final boolean[] busy = new boolean[RING_SIZE];
    private final TextureSampler sampler = new TextureSampler(
        TextureSampler.MinFilter.LINEAR_MIPMAP_LINEAR,
        TextureSampler.MagFilter.LINEAR,
        TextureSampler.WrapMode.CLAMP_TO_EDGE);
    private final TextureSampler repeatSampler = new TextureSampler(
        TextureSampler.MinFilter.LINEAR_MIPMAP_LINEAR,
        TextureSampler.MagFilter.LINEAR,
        TextureSampler.WrapMode.REPEAT);
    private Material material;
    private MaterialInstance instance;
    private Texture atlas;
    private Material smokeMaterial;
    private Material litSmokeMaterial;
    private Material decalMaterial;
    private float tangentX, tangentY, tangentZ, tangentW = 1;
    private String decalStatus = "DECAL_NOT_REQUESTED";
    private final SolumVfxSceneHit decalHit = new SolumVfxSceneHit();
    private MaterialInstance smokeInstance;
    private Texture smokeAtlas;
    private final String[] textureIds = new String[MAX_RESOURCE_TEXTURES];
    private final Texture[] resourceTextures = new Texture[MAX_RESOURCE_TEXTURES];
    private int resourceTextureCount;
    private int materialFeatureMask;
    private int indexedMeshWorldBasisInstances;
    private int indexedMeshUeBasisInstances;
    private int indexedMeshAngularInstances;
    private int indexedMeshAxisScaleInstances;
    private int dynamicMaterialParticles;
    private int currentColorParticles;
    private float dynamic0MinW, dynamic0MaxW;
    private float dynamic0MinX;
    private float dynamic0MaxX;
    private float dynamic0MinZ;
    private float dynamic0MaxZ;
    private final String[] materialBindingKeys = new String[MAX_MATERIAL_BINDINGS];
    private final MaterialInstance[] materialBindings =
        new MaterialInstance[MAX_MATERIAL_BINDINGS];
    private final MaterialInstance[] sourceDistortionBindings =
        new MaterialInstance[MAX_MATERIAL_BINDINGS];
    private final int[] sourceDistortionTimeBindings=new int[MAX_MATERIAL_BINDINGS];
    private int materialBindingCount;
    private final String[] meshTemplateIds = new String[MAX_MESH_TEMPLATES];
    private final SolumVfxMeshTemplate[] meshTemplates =
        new SolumVfxMeshTemplate[MAX_MESH_TEMPLATES];
    private int meshTemplateCount;
    private final int[] compiledLayerBindings =
        new int[SolumVfxEventExecution.MAX_LAYERS];
    private SolumVfxCompiledRecipe boundRecipe;
    // At most one span per quad, allocated once. Adjacent compatible layers/events coalesce.
    private final int[] spanFirst = new int[MAX_DRAW_SPANS];
    private final int[] spanCount = new int[MAX_DRAW_SPANS];
    private final int[] spanMaterialBinding = new int[MAX_DRAW_SPANS];
    private int spans;
    private int submittedSpans;
    private final int[] indexedSpanFirst = new int[MAX_DRAW_SPANS];
    private final int[] indexedSpanCount = new int[MAX_DRAW_SPANS];
    private final int[] indexedSpanMaterialBinding = new int[MAX_DRAW_SPANS];
    private int indexedSpans;
    private int submittedIndexedSpans;
    private float layerUvPhase;
    private float layerFrameBlend;
    private float layerDissolve;
    private float layerEdgeSoftness;
    // Cold admission selects an explicit v2 authored ABI. Legacy/source
    // CUSTOM0.zw keep dissolve/softness. No new vertex bytes or particle clock.
    private final boolean[] authoredParticleClockLayers=new boolean[SolumVfxSystem.MAX_LAYERS];
    private final boolean[] authoredDynamicLayers=new boolean[SolumVfxSystem.MAX_LAYERS];
    private final SolumVfxSystem.Module[] authoredDynamicModules=new SolumVfxSystem.Module[SolumVfxSystem.MAX_LAYERS];
    private final float[] authoredDynamicValues=new float[4];
    private int authoredIndexedQuads;
    private boolean materialParticleClock;
    private float materialParticleAge,materialParticleNormalizedAge;
    // Reused scratch for camera-facing segment joins and deterministic shutter samples.
    private final float[] streakPrevious = new float[3];
    private final float[] beamSideA = new float[3];
    private final float[] beamSideB = new float[3];
    private final float[] tangentFrameScratch = new float[4];
    private VertexBuffer vertices;
    private IndexBuffer indices;
    private VertexBuffer indexedVertices;
    private IndexBuffer indexedIndices;
    private int entity;
    private int renderable;
    private int indexedEntity;
    private int indexedRenderable;
    private int lightEntity;
    private int lightInstance;
    private int nextRing;
    private long activeEvent = Long.MIN_VALUE;
    private float age;
    private float currentEventEnergy;
    private SolumVfxFrameContext parameterFrame;
    private float startX;
    private float startY;
    private float startZ;
    private float actorSpeedMetersPerSecond;
    private float actorEmissionStopSeconds = Float.POSITIVE_INFINITY;
    private float actorDestroySeconds = Float.POSITIVE_INFINITY;
    private SolumVfxSpacePose actorStartPose;
    private SolumVfxSpacePose actorCurrentPose;
    private float directionX;
    private float directionY;
    private float directionZ;
    private float impactX;
    private float impactY;
    private float impactZ;
    private float impactNormalX;
    private float impactNormalY = 1.0f;
    private float impactNormalZ;
    private SolumVfxImpactEvent actualImpact;
    private SolumVfxImpactOutcome.Source impactSource = SolumVfxImpactOutcome.Source.NONE;
    private String impactQueryCapabilityId = "NONE";
    private SolumVfxSpacePose worldStartPose =
        SolumVfxSpacePose.unavailable("world_event_unstarted", 0L);
    private SolumVfxSpacePose impactPose =
        SolumVfxSpacePose.unavailable("impact_unavailable", 0L);
    private SolumVfxRecipe.SurfaceSemantic impactSurface =
        SolumVfxRecipe.SurfaceSemantic.UNKNOWN;
    private String impactMatterId = "UNKNOWN";
    private SolumVfxSurfaceInteractionProfile surfaceProfile = SolumVfxSurfaceInteractionProfile.UNKNOWN;
    private final SolumVfxSceneHit sceneHit = new SolumVfxSceneHit();
    private final float[] pointScratch = new float[3];
    private final float[] directionScratch = new float[3];
    private final float[] meshPreviousScratch = new float[3];
    private final float[] meshVelocityScratch = new float[3];
    private final float[] sourceMeshOrientationScratch = new float[9];
    private final float[] spriteBasisScratch = new float[6];
    private final float[] colorScratch = new float[4];
    // One allocation-free birth-ordered particle chain for an opt-in linked tube layer.
    private final float[] tubeX = new float[128], tubeY = new float[128], tubeZ = new float[128];
    private final float[] tubeAge = new float[128], tubeRadius = new float[128];
    private final float[] tubeRed = new float[128], tubeGreen = new float[128];
    private final float[] tubeBlue = new float[128], tubeAlpha = new float[128];
    private final float[] tubeSideX = new float[128], tubeSideY = new float[128];
    private final float[] tubeSideZ = new float[128], tubeTangentX = new float[128];
    private final float[] tubeTangentY = new float[128], tubeTangentZ = new float[128];
    private final int[] tubeOrder = new int[128];
    private int tubeCount, activeTubeSides;
    private static final int MAX_BOLT_POINTS = 65;
    private final float[] boltX = new float[MAX_BOLT_POINTS];
    private final float[] boltY = new float[MAX_BOLT_POINTS];
    private final float[] boltZ = new float[MAX_BOLT_POINTS];
    private final float[] branchX = new float[MAX_BOLT_POINTS];
    private final float[] branchY = new float[MAX_BOLT_POINTS];
    private final float[] branchZ = new float[MAX_BOLT_POINTS];
    private final boolean[] statefulInitialized = new boolean[MAX_STATEFUL_ELEMENTS];
    private final boolean[] statefulActive = new boolean[MAX_STATEFUL_ELEMENTS];
    private final float[] statefulX = new float[MAX_STATEFUL_ELEMENTS];
    private final float[] statefulY = new float[MAX_STATEFUL_ELEMENTS];
    private final float[] statefulZ = new float[MAX_STATEFUL_ELEMENTS];
    private final float[] statefulVx = new float[MAX_STATEFUL_ELEMENTS];
    private final float[] statefulVy = new float[MAX_STATEFUL_ELEMENTS];
    private final float[] statefulVz = new float[MAX_STATEFUL_ELEMENTS];
    private final boolean[] sharedActive = new boolean[MAX_SHARED_EVENTS];
    private final long[] sharedEventId = new long[MAX_SHARED_EVENTS];
    private final long[] sharedRevision = new long[MAX_SHARED_EVENTS];
    private final float[] sharedAge = new float[MAX_SHARED_EVENTS];
    private final float[] sharedX = new float[MAX_SHARED_EVENTS];
    private final float[] sharedY = new float[MAX_SHARED_EVENTS];
    private final float[] sharedZ = new float[MAX_SHARED_EVENTS];
    private final float[] sharedNx = new float[MAX_SHARED_EVENTS];
    private final float[] sharedNy = new float[MAX_SHARED_EVENTS];
    private final float[] sharedNz = new float[MAX_SHARED_EVENTS];
    private final float[] sharedEnergy = new float[MAX_SHARED_EVENTS];
    private final String[] sharedSurface = new String[MAX_SHARED_EVENTS];
    private final String[] sharedMatter = new String[MAX_SHARED_EVENTS];
    private final SolumVfxCoverageCostModel costModel = new SolumVfxCoverageCostModel();
    private SolumVfxRecipe parameterRecipe;
    private final SolumVfxParameterSource.Resolver parameterResolver =
        new SolumVfxParameterSource.Resolver() {
            @Override
            public float resolve(String parameterId, float fallback) {
                return parameterRecipe == null
                    ? fallback : parameterRecipe.exposedParameter(parameterId, fallback);
            }
        };
    private SolumVfxCoverageCostModel.Estimate lastCostEstimate;
    private float simulationDeltaSeconds;
    private float materialTimeSeconds;
    private long materialClockFrame = Long.MIN_VALUE;
    private final float[] sourceMaterialWorldOrigin = new float[6];
    private int statelessElements;
    private int statefulElements;
    private int sharedEventsAccepted;
    private int sharedEventsActive;
    private long sharedEventsReplaced;
    private boolean sharedMode;
    private boolean lightRequested;
    private float lightX;
    private float lightY;
    private float lightZ;
    private float lightStrength;
    private String collisionStatus = "NOT_QUERIED";
    private final SolumVfxEventExecution eventExecution = new SolumVfxEventExecution();
    private final SolumVfxEventExecution[] sharedExecution = new SolumVfxEventExecution[MAX_SHARED_EVENTS];
    private final boolean[] sharedImpact = new boolean[MAX_SHARED_EVENTS];
    private SolumVfxEventExecution currentExecution = eventExecution;
    private final float[] layerLifetimes = new float[SolumVfxEventExecution.MAX_LAYERS];
    private float hitAge = Float.POSITIVE_INFINITY;
    /** Previous event-space trajectory age; anticipation time must never query ahead. */
    private float previousProbeAge;
    private int spacePoseRejects;
    private String lastSpacePoseStatus = "SPACE_POSE_NOT_EVALUATED";
    private int worldEffectBindingsFired;
    private boolean visible;
    private boolean released;
    private int spriteQuads;
    private int cutoutSpriteQuads;
    private int ribbonQuads;
    private int meshQuads;
    private int indexedMeshInstances;
    private String indexedSurfaceFallback="";
    private int cppSurfaceMeshInstances;
    private SolumVfxConstructionTimeline constructionTimeline;
    // Children of this component,not another time/simulation owner. Every
    // unaccepted component delta is retained individually;no time coalescing.
    private SolumVfxStageExecution.Instance[] constructionStages;
    /** Coarse diagnostic of real native instances only. Never certifies image
     * quality or each internal operation;no GPU wait or particle readback. */
    long[] stageExecutionForProof() {
        int layers=0,accepted=0;long minimum=Long.MAX_VALUE;
        if(constructionStages!=null)for(SolumVfxStageExecution.Instance stage:constructionStages)if(stage!=null) {
            layers++;long sequence=stage.acceptedSequenceForProof();
            if(sequence>0){accepted++;minimum=Math.min(minimum,sequence);}
        }
        return new long[]{layers,accepted,minimum==Long.MAX_VALUE?0:minimum};
    }
    private ConstructionStageSet constructionStageSet;
    private final float[] sourceWorldMatrix=new float[16];
    private long sourceWorldFrame=Long.MIN_VALUE;
    private SolumVfxCompiledRecipe constructionCompiled;
    private SolumVfxSourceGpuTick[][] constructionSourceTicks;
    private boolean constructionSourcesAdvanced;
    private static final class ConstructionStageSet implements AutoCloseable {
        final SolumVfxStageExecution.Instance[] stages;
        final SolumVfxStageExecution.SourcePopulation[] sources;
        ConstructionStageSet(int count){stages=new SolumVfxStageExecution.Instance[count];sources=new SolumVfxStageExecution.SourcePopulation[count];}
        public void close() {
            Throwable error=null;
            for(SolumVfxStageExecution.Instance child:stages)if(child!=null)try{child.close();}catch(RuntimeException|Error failure){if(error==null)error=failure;else error.addSuppressed(failure);}
            for(SolumVfxStageExecution.SourcePopulation source:sources)if(source!=null)try{source.close();}catch(RuntimeException|Error failure){if(error==null)error=failure;else error.addSuppressed(failure);}
            if(error instanceof Error)throw (Error)error;if(error!=null)throw (RuntimeException)error;
        }
    }
    private final float[] constructionPendingDeltas=new float[64];
    private final long[] constructionPendingFrames=new long[64];
    private final float[] constructionPendingOwners=new float[64*3];
    // Cold allocated only for layers declaring external frame bindings. Each
    // pending tick owns its snapshot;backpressure never re-reads a newer world.
    private float[][] constructionPendingInputs;
    private final long[] constructionPendingOwnerRevisions=new long[64];
    private String constructionOwnerId;
    private final SolumVfxFrameContext.OwnerValues constructionFrameValues=new SolumVfxFrameContext.OwnerValues();
    private final float[] constructionPreviousSamples=new float[64];
    private final float[] constructionMatrix=new float[16];
    private int constructionPendingHead,constructionPendingCount,constructionStageDraws;
    private long constructionSequence,constructionLastFrame=Long.MIN_VALUE;
    private boolean constructionStageFault;
    private boolean canonicalConstruction;
    private int cppTimelineLayers;
    private int cppFunctionMeshInstances;
    private float constructionScale=1,constructionAngle=0;
    private SolumVfxIndexedMeshBatch activeIndexedBatch;
    private String status = "HERO_NOT_INITIALIZED";

    SolumFilamentHeroVfxPresenter(AssetManager assets, Engine engine, Scene scene) {
        this(assets,engine,scene,new Capacity(MAX_QUADS,MAX_INDEXED_VERTICES,MAX_INDEXED_INDICES),true);
    }

    SolumFilamentHeroVfxPresenter(AssetManager assets, Engine engine, Scene scene,
            Capacity capacity,boolean allowSharedEvents) {
        if (assets == null || engine == null || scene == null) {
            throw new IllegalArgumentException("hero_presenter_dependencies_missing");
        }
        this.assets = assets;
        this.engine = engine;
        this.scene = scene;
        if(capacity==null)throw new IllegalArgumentException("vfx_presenter_capacity_missing");
        quadCapacity=capacity.quads;indexedVertexCapacity=capacity.vertices;indexedIndexCapacity=capacity.indices;
        uploadRingSize=capacity.uploadRingSize;
        sourceIndexedMaterialStream=capacity.sourceIndexedMaterialStream;
        indexedFloatsPerVertex=sourceIndexedMaterialStream?SolumVfxIndexedMeshBatch.SOURCE_FLOATS_PER_VERTEX
            :SolumVfxIndexedMeshBatch.FLOATS_PER_VERTEX;
        sharedEventCapacity=allowSharedEvents;
        int clockSlots=(sharedEventCapacity?MAX_SHARED_EVENTS+1:1)*MAX_CLOCK_SLOTS;
        particleClockInitialized=new boolean[clockSlots];
        particleClockAlive=new boolean[clockSlots];
        particleClockGeneration=new float[clockSlots];
        birthStates=new SolumVfxBirthProgram.State[clockSlots];
        initialBirthStates=new SolumVfxBirthProgram.State[clockSlots];
        sourceUpdateFrames=new long[clockSlots];Arrays.fill(sourceUpdateFrames,-1);
        if(sharedEventCapacity)for (int i = 0; i < MAX_SHARED_EVENTS; i++) sharedExecution[i] = new SolumVfxEventExecution();
        int floats = quadCapacity * VERTICES_PER_QUAD * FLOATS_PER_VERTEX;
        for (int index = 0; index < uploadRingSize; index++) {
            uploadBytes[index] = ByteBuffer.allocateDirect(floats * 4)
                .order(ByteOrder.nativeOrder());
            uploadFloats[index] = uploadBytes[index].asFloatBuffer();
            indexedUploadBytes[index] = ByteBuffer.allocateDirect(
                indexedVertexCapacity * indexedFloatsPerVertex * 4)
                .order(ByteOrder.nativeOrder());
            indexedUploadFloats[index] = indexedUploadBytes[index].asFloatBuffer();
            indexedIndexBytes[index] = ByteBuffer.allocateDirect(indexedIndexCapacity * 4)
                .order(ByteOrder.nativeOrder());
            indexedUploadIndices[index] = indexedIndexBytes[index].asIntBuffer();
            indexedBatches[index] = new SolumVfxIndexedMeshBatch(
                indexedUploadFloats[index], indexedUploadIndices[index],
                indexedVertexCapacity, indexedIndexCapacity,sourceIndexedMaterialStream,capacity.recordedCapacity);
        }
    }

    void verifyComponentNativeGeneration() {
        requireLive();
        // Filament packed manager Instances relocate when a sibling is destroyed.
        // Entity is the generational identity; a cached Instance is only a slot.
        int currentQuad=engine.getRenderableManager().getInstance(entity);
        int currentIndexed=engine.getRenderableManager().getInstance(indexedEntity);
        int currentLight=engine.getLightManager().getInstance(lightEntity);
        if (!EntityManager.get().isAlive(entity) || !EntityManager.get().isAlive(indexedEntity)
                || !EntityManager.get().isAlive(lightEntity)
                || currentQuad == 0 || currentIndexed == 0 || currentLight == 0)
            throw new IllegalStateException("vfx_component_native_generation_changed");
        renderable=currentQuad; indexedRenderable=currentIndexed; lightInstance=currentLight;
    }

    int componentNativeEntity() { verifyComponentNativeGeneration(); return entity; }
    float componentAge() { requireLive(); return age; }

    /** Explicit derived construction binding. Caller retains old source until
     * native prepare succeeds; this presenter adopts only a complete binding. */
    void bindConstructionTimeline(SolumVfxCompiledRecipe recipe,SolumVfxConstructionTimeline binding) {
        if(released || binding==null)throw new IllegalStateException("construction_component_binding_invalid");
        binding.requireRecipe(recipe);
        if(constructionTimeline==binding)return;
        binding.seal();
        closeConstructionStages();
        if(constructionTimeline!=null)constructionTimeline.close();
        constructionTimeline=binding;configureConstructionCulling();
    }
    private void closeConstructionStages() {
        if(constructionStageSet!=null)constructionStageSet.close();
        constructionStageSet=null;constructionCompiled=null;constructionSourceTicks=null;constructionSourcesAdvanced=false;
        constructionStages=null;constructionPendingInputs=null;constructionPendingHead=constructionPendingCount=constructionStageDraws=0;
        constructionSequence=0;constructionLastFrame=Long.MIN_VALUE;
        constructionStageFault=false;
        constructionOwnerId=null;
    }
    /** Native completed draw-domain receipt; never a Java particle mirror. */
    int sourceGpuPublishedParticles(int layer) {
        requireLive();
        if(constructionStageSet==null||layer<0||layer>=constructionStageSet.stages.length
                ||constructionStageSet.sources[layer]==null||constructionStageSet.stages[layer]==null)
            throw new IllegalStateException("vfx_source_published_domain_unavailable");
        return constructionStageSet.stages[layer].publishedSourceCount();
    }
    /** Same actual SCS owner already read by the backend for source kernels.
     * Request preview/entity poses must not replace this component's transform. */
    void publishSourceComponentTransform(int entity,long frame,float[] matrix) {
        requireLive();
        if(entity==0||entity!=sourceDispatchEntity||frame<0||matrix==null||matrix.length!=16)
            throw new IllegalStateException("vfx_source_native_owner_binding_mismatch");
        for(float value:matrix)if(!Float.isFinite(value))throw new IllegalStateException("vfx_source_native_owner_nonfinite");
        System.arraycopy(matrix,0,sourceWorldMatrix,0,16);sourceWorldFrame=frame;
    }
    private void requireSourceComponentTransform(long frame) {
        if(sourceDispatchEntity==0||sourceWorldFrame!=frame)throw constructionStageFailure("SOURCE_NATIVE_OWNER_CURRENT_FRAME_REQUIRED",frame);
    }
    void clearConstructionTimeline() {
        closeConstructionStages();
        if(constructionTimeline!=null)constructionTimeline.close();
        constructionTimeline=null;canonicalConstruction=false;cppTimelineLayers=0;constructionScale=1;constructionAngle=0;
        configureConstructionCulling();
    }
    private boolean constructionCullingSafe() {
        // Current actor bounds do not prove arbitrary procedural deformations.
        // Render conservatively until a current native-bound provider is added.
        return constructionTimeline==null||!constructionTimeline.hasAnyGeometry();
    }
    private void configureConstructionCulling() {
        RenderableManager manager=engine.getRenderableManager();boolean enabled=constructionCullingSafe();
        if(renderable!=0)manager.setCulling(renderable,enabled);
        if(indexedRenderable!=0)manager.setCulling(indexedRenderable,enabled);
    }

    boolean supports(SolumVfxCompiledRecipe recipe) throws Exception {
        requireLive();
        if (recipe == null
                || !SolumVfxRecipeCompiler.CAPABILITY_ID.equals(recipe.capabilityId)
                || recipe.system == null || !recipe.system.valid()
                || recipe.maximumQuads > quadCapacity) {
            return false;
        }
        if(!sharedEventCapacity) {
            boolean recorded=recipe.source.recordedStateSha256!=null
                && birthContextProvider instanceof SolumVfxRecordedSource;
            // Registration allocated the peak of complete recorded frames.
            // Summing each emitter's unrelated lifetime peak rejects a valid
            // shared-clock capacity. Immutable packet admission is cold only.
            if(!recorded || boundRecipe!=recipe) {
                Capacity required=recorded
                    ?Capacity.forRecordedRecipe(recipe,(SolumVfxRecordedSource)birthContextProvider,preparedMaterialProvider)
                    :Capacity.forRecipe(recipe,sourceIndexedMaterialStream);
                if(required.vertices>indexedVertexCapacity || required.indices>indexedIndexCapacity) {
                    status="COMPONENT_GEOMETRY_CAPACITY_REQUIRED_"+required.vertices+"_"+required.indices;
                    return false;
                }
            }
        }
        int birthOffset=0;
        for(SolumVfxSystem.Layer layer:recipe.system.layers) {
            if(recipe.sourceGpuProgramme(SolumVfxEventExecution.index(recipe.system,layer.id))!=null){birthOffset+=layer.budget;continue;}
            if(layer.birthProgram!=null || recipe.source.recordedStateSha256!=null) {
                if(birthContextProvider==null) {
                    status="BIRTH_LIVE_CONTEXT_PROVIDER_REQUIRED";
                    return false;
                }
                if(layer.updateProgram!=null && !birthContextProvider.supportsRecordedSourcePlayback()
                        && !birthContextProvider.supportsSourceUpdate()) {
                    status="SOURCE_UPDATE_CURRENT_DISPATCH_PROVIDER_REQUIRED";
                    return false;
                }
                // Allocate state during resource preparation, never in a birth/update loop.
                for(int event=0;event<=(sharedEventCapacity?MAX_SHARED_EVENTS:0);event++)
                    for(int p=0;p<layer.budget;p++) {
                        int at=event*MAX_CLOCK_SLOTS+birthOffset+p;
                        if(birthStates[at]==null) birthStates[at]=new SolumVfxBirthProgram.State();
                        if((layer.updateProgram!=null || recipe.source.recordedStateSha256!=null) && initialBirthStates[at]==null)
                            initialBirthStates[at]=new SolumVfxBirthProgram.State();
                    }
            }
            birthOffset+=layer.budget;
        }
        ensureResources();
        verifyComponentNativeGeneration();
        ensureRecipeResources(recipe);
        return renderable != 0 && indexedRenderable != 0 && lightInstance != 0;
    }

    boolean supportsSharedEvents(SolumVfxCompiledRecipe recipe) throws Exception {
        if(constructionTimeline!=null || recipe!=null&&(recipe.source.constructionProgram!=null||recipe.hasSourceGpuProgrammes()))
            return false; // No unproven multi-event clock aliasing, including before first bind.
        if(!sharedEventCapacity)return false;
        if (recipe != null && recipe.executionPlan != null)
            for (SolumVfxExecutionPlan.LayerPlan plan : recipe.executionPlan.layers)
                if (plan.particleClockPolicy != -1
                        && (plan.particleClockPolicy & SolumVfxParticleClock.KILL) == 0) {
                    status = "SHARED_INFINITE_PARTICLE_CLOCK_LIFETIME_UNVERIFIED";
                    return false; // A finite shared-record TTL is not source particle death.
                }
        return supports(recipe)
            && recipe.executionPlan != null
            && recipe.executionPlan.statefulLayers == 0
            && recipe.system != null
            && !"none".equals(recipe.system.eventChannelId);
    }

    SolumVfxDispatchResult dispatch(
            SolumVfxFrameContext frame, SolumVfxHeroRequest request) throws Exception {
        if(request!=null && request.recipe!=null && request.recipe.source.sourceIdentity!=null)
            throw new IllegalStateException("vfx_source_component_clock_dispatch_required");
        return dispatch(frame,request,frame==null?0:frame.deltaSeconds);
    }

    private ConstructionStageSet prepareConstructionStages(SolumVfxHeroRequest request,SolumVfxFrameContext frame) {
        // This binding extends the existing uniform WORLD construction profile.
        // Moving owner/stop/drain inputs belong to F02/F03,not inferred defaults.
        if(request.actorSpeedMetersPerSecond!=0||Float.isFinite(request.actorEmissionStopSeconds)
                ||Float.isFinite(request.actorDestroySeconds))
            throw new IllegalArgumentException("construction_stage_actor_lifecycle_not_bound");
        ConstructionStageSet result=new ConstructionStageSet(request.recipe.layerCount);
        boolean nativeSource=request.recipe.hasSourceGpuProgrammes();
        SolumVfxSpacePose pose=request.spaceBindings.entity;
        if(nativeSource)requireSourceComponentTransform(frame.frameId);
        else if(!pose.isLive())throw new IllegalArgumentException("construction_stage_initial_owner_unavailable");
        float[] owner=nativeSource?new float[]{sourceWorldMatrix[12],sourceWorldMatrix[13],sourceWorldMatrix[14]}
            :new float[]{pose.positionX,pose.positionY,pose.positionZ};
        if(nativeSource)constructionFrameValues.bind(frame,sourceWorldMatrix);else constructionFrameValues.bind(frame,pose);
        SolumVfxStageExecution.Prepared[] prepared=new SolumVfxStageExecution.Prepared[result.stages.length];
        int[] owners=new int[result.stages.length];
        try {
        for(int i=0;i<result.stages.length;i++) {
            owners[i]=i+1;
            if(request.recipe.stageMeshInput(i)!=null) {
                SolumVfxSourceGpuProgramme.Admitted source=request.recipe.sourceGpuProgramme(i);
                if(source==null)prepared[i]=SolumVfxStageExecution.prepare(request.recipe.stageMeshInput(i));
                else {
                    if(sourceDispatchEntity==0||birthContextProvider==null)
                        throw new IllegalStateException("vfx_source_gpu_component_binding_required");
                    result.sources[i]=SolumVfxStageExecution.sourcePopulation(engine,source);
                    prepared[i]=SolumVfxStageExecution.prepareLinked(request.recipe.stageMeshInput(i),result.sources[i],
                        source.verticesPerParticle(),source.indicesPerParticle());
                }
            }
        }
            // One native arena per component;SYSTEM IDs shared across layers,
            // EMITTER IDs separated by source layer owner. No per-frame work.
            try(SolumVfxStageExecution.ResourceSet resources=SolumVfxStageExecution.resources(engine,prepared,owners)) {
            for(int i=0;i<result.stages.length;i++)if(request.recipe.stageMeshInput(i)!=null) {
                SolumVfxSystem.Layer layer=request.recipe.system.layers[i];
                if(layer.surfaceFilter!=SolumVfxSystem.SurfaceFilter.ANY)
                    throw new IllegalArgumentException("construction_stage_surface_event_not_bound");
                int material=compiledLayerBindings[i];
                if(material<0||sourceDistortionBindings[material]!=null)
                    throw new IllegalArgumentException("construction_stage_material_pair_not_bound");
                result.stages[i]=prepared[i].instantiate(engine,scene,materialBindings[material],owner,constructionFrameValues,resources,i);
            }
            }
            return result;
        } catch(RuntimeException|Error failure) {
            try{result.close();}catch(RuntimeException|Error cleanup){failure.addSuppressed(cleanup);}
            throw failure;
        }
    }
    private IllegalStateException constructionStageFailure(String reason,long frame) {
        if(constructionStages!=null)for(SolumVfxStageExecution.Instance stage:constructionStages)if(stage!=null)stage.setVisible(false);
        constructionStageDraws=0;
        constructionStageFault=true;
        setVisible(false);
        if(lightInstance!=0)engine.getLightManager().setIntensity(lightInstance,0);
        return new IllegalStateException("OWNER=SolumFilamentHeroVfxPresenter REASON_CODE="+reason
            +" INPUT_STATE=FRAME_"+frame+"_EVENT_"+activeEvent+"_PENDING_"+constructionPendingCount
            +" EXPECTED=ORDERED_COMPLETE_COMPONENT_TICK ACTUAL=COMPONENT_QUARANTINED"
            +" ACTION_TAKEN=HIDE_STAGE_CHILDREN_PRESERVE_DIAGNOSTIC");
    }
    private void queueConstructionTick(SolumVfxFrameContext context,float delta,SolumVfxHeroRequest request) {
        long frame=context.frameId;
        if(constructionStageFault||constructionStages==null||frame<=constructionLastFrame)
            throw constructionStageFailure("STAGE_FRAME_IDENTITY_INVALID",frame);
        SolumVfxSpacePose owner=request.spaceBindings.entity;
        boolean nativeSource=request.recipe.hasSourceGpuProgrammes();
        if(nativeSource)requireSourceComponentTransform(frame);
        else if(!owner.isLive()||!owner.ownerId.equals(constructionOwnerId))
            throw constructionStageFailure("STAGE_CURRENT_OWNER_IDENTITY_UNAVAILABLE",frame);
        if(constructionPendingCount==constructionPendingDeltas.length)
            throw constructionStageFailure("STAGE_PENDING_TICK_CAPACITY",frame);
        if(constructionSourceTicks!=null&&constructionPendingCount>=8)
            throw constructionStageFailure("SOURCE_PENDING_TICK_CAPACITY",frame);
        int slot=(constructionPendingHead+constructionPendingCount)%constructionPendingDeltas.length;
        if(nativeSource)constructionFrameValues.bind(context,sourceWorldMatrix);else constructionFrameValues.bind(context,owner);
        try {
        for(int i=0;i<constructionStages.length;i++)if(constructionStages[i]!=null&&constructionPendingInputs[i]!=null)
            request.recipe.stageMeshInput(i).admitted.programme.resolveFrameInputs(constructionFrameValues,constructionPendingInputs[i],slot*64);
        if(constructionSourceTicks!=null)for(int i=0;i<constructionStages.length;i++)if(constructionSourceTicks[i]!=null)
            constructionSourceTicks[i][slot%8].capture(birthContextProvider,request.recipe.system.layers[i],i,sourceDispatchEntity,frame,delta);
        }catch(RuntimeException|Error failure) {
            IllegalStateException causal=constructionStageFailure("STAGE_CURRENT_SNAPSHOT_REJECTED",frame);
            causal.initCause(failure);throw causal;
        }
        constructionPendingDeltas[slot]=delta;constructionPendingFrames[slot]=frame;
        constructionPendingOwners[slot*3]=nativeSource?sourceWorldMatrix[12]:owner.positionX;
        constructionPendingOwners[slot*3+1]=nativeSource?sourceWorldMatrix[13]:owner.positionY;
        constructionPendingOwners[slot*3+2]=nativeSource?sourceWorldMatrix[14]:owner.positionZ;
        constructionPendingOwnerRevisions[slot]=nativeSource?sourceWorldFrame:owner.revision;
        constructionPendingCount++;constructionLastFrame=frame;
    }
    private boolean advanceConstructionTicks(SolumVfxHeroRequest request) {
        boolean advanced=false;
        for(int batch=0;constructionPendingCount>0&&batch<8;batch++) {
            long frame=constructionPendingFrames[constructionPendingHead];
            // All affected layers must be ready before any one advances. A
            // late asynchronous numeric fault quarantines the entire component;
            // this is not a claim of GPU rollback after a submitted dispatch.
            for(SolumVfxStageExecution.Instance stage:constructionStages)if(stage!=null) {
                int ready=stage.readiness();
                if(ready==2)throw constructionStageFailure("STAGE_NUMERIC_FAULT",frame);
                if(ready!=0)return advanced;
            }
            if(constructionStageSet!=null&&constructionSourceTicks!=null) {
                for(SolumVfxStageExecution.SourcePopulation source:constructionStageSet.sources)if(source!=null) {
                    int ready=source.readiness();if(ready==1)return advanced;
                    if(ready!=0)throw constructionStageFailure("SOURCE_GPU_POPULATION_FAULT",frame);
                }
                if(!constructionSourcesAdvanced) {
                    for(int i=0;i<constructionStageSet.sources.length;i++)if(constructionStageSet.sources[i]!=null) {
                        int accepted=constructionStageSet.sources[i].advance(constructionSequence+1,
                            constructionSourceTicks[i][constructionPendingHead%8]);
                        if(accepted!=0)throw constructionStageFailure("SOURCE_GPU_CONTROLLER_REJECTED_"+accepted,frame);
                    }
                    constructionSourcesAdvanced=true;
                    // Consumer waits for the SAME completed population. No
                    // CPU particle mirror,blocking GPU wait or tick replay.
                    return advanced;
                }
            }
            float next=age+constructionPendingDeltas[constructionPendingHead];
            if(!Float.isFinite(next)||next>3600||constructionSequence==0xffffffffL)
                throw constructionStageFailure("STAGE_TIME_OR_SEQUENCE_RANGE",frame);
            if(constructionTimeline!=null) {
                for(int i=0;i<constructionStages.length;i++)constructionPreviousSamples[i]=constructionTimeline.value(i,1);
                constructionTimeline.step(request.recipe,next);
            }
            long sequence=constructionSequence+1;
            for(int i=0;i<constructionStages.length;i++)if(constructionStages[i]!=null) {
                boolean linked=constructionSourceTicks!=null&&constructionSourceTicks[i]!=null;
                float delta=linked?constructionSourceTicks[i][constructionPendingHead%8].delta
                    :Math.max(0,constructionTimeline.value(i,1)-constructionPreviousSamples[i]);
                int accepted=constructionStages[i].step(sequence,delta,!linked&&(delta==0||!request.recipe.system.layers[i].enabled),
                    constructionPendingOwners[constructionPendingHead*3],constructionPendingOwners[constructionPendingHead*3+1],
                    constructionPendingOwners[constructionPendingHead*3+2],constructionPendingInputs[i],constructionPendingHead*64);
                if(accepted!=0)throw constructionStageFailure("STAGE_SHARED_TICK_COMMIT_REJECTED",frame);
            }
            age=next;constructionSequence=sequence;
            constructionPendingHead=(constructionPendingHead+1)%constructionPendingDeltas.length;
            constructionPendingCount--;constructionSourcesAdvanced=false;advanced=true;
        }
        return advanced;
    }
    private void renderConstructionStages(SolumVfxCompiledRecipe compiled,SolumVfxSpaceBindings bindings,long frame) {
        constructionStageDraws=0;
        if(constructionStages==null)return;
        for(int i=0;i<constructionStages.length;i++)if(constructionStages[i]!=null) {
            SolumVfxSystem.Layer layer=compiled.system.layers[i];
            if(compiled.sourceGpuProgramme(i)!=null) {
                // Projection outputs SOLUM metres in the declared source
                // WORLD/ENTITY space. WORLD receives no second translation.
                Arrays.fill(constructionMatrix,0);constructionMatrix[0]=constructionMatrix[5]=constructionMatrix[10]=constructionMatrix[15]=1;
                if(layer.space==SolumVfxSystem.Space.ENTITY) {
                    requireSourceComponentTransform(frame);System.arraycopy(sourceWorldMatrix,0,constructionMatrix,0,16);
                }
                constructionStages[i].setTransform(constructionMatrix);constructionStages[i].setVisible(layer.enabled);
                if(layer.enabled)constructionStageDraws++;
                continue;
            }
            float scale=layer.size.a*constructionTimeline.value(i,7);
            boolean show=layer.enabled&&constructionTimeline.value(i,0)>0&&constructionTimeline.value(i,6)!=0&&scale!=0;
            float angle=constructionTimeline.value(i,5),x=startX,y=startY,z=startZ;
            boolean offsetBound=false,rotationBound=false;
            for(SolumVfxSystem.Module module:layer.modules)if(module.enabled) {
                if(module.type==SolumVfxSystem.ModuleType.POSITION_OFFSET&&!offsetBound){x+=module.x.a;y+=module.y.a;z+=module.z.a;offsetBound=true;}
                if(module.type==SolumVfxSystem.ModuleType.MESH_INITIAL_ROTATION&&!rotationBound){angle+=module.value.a;rotationBound=true;}
            }
            // Canonical mesh ports are SOLUM_Y_UP;do not replay UE axis/UV
            // conversion or legacy sheet orientation on these vertices.
            float cs=(float)Math.cos(angle)*scale,sn=(float)Math.sin(angle)*scale;
            java.util.Arrays.fill(constructionMatrix,0);
            constructionMatrix[0]=cs;constructionMatrix[2]=sn;
            constructionMatrix[5]=scale;constructionMatrix[8]=-sn;constructionMatrix[10]=cs;
            constructionMatrix[12]=x;constructionMatrix[13]=y;constructionMatrix[14]=z;constructionMatrix[15]=1;
            constructionStages[i].setTransform(constructionMatrix);constructionStages[i].setVisible(show);
            if(show)constructionStageDraws++;
        }
    }

    /** Explicit compiled material-only transaction; retain native producer, queues,
     * consumer entities and their sequence. All cold checks precede uniform writes. */
    void updateAuthoredMaterialParameters(SolumVfxCompiledRecipe previous,SolumVfxCompiledRecipe next) throws Exception {
        if(released || constructionCompiled!=previous || constructionStages==null || authoredMaterialPrograms==null)
            throw new IllegalStateException("vfx_native_material_component_not_ready");
        previous.requireSameNativeMaterialSimulation(next);
        int binding=compiledLayerBindings[0];
        if(binding<0 || sourceDistortionBindings[binding]!=null)
            throw new IllegalArgumentException("vfx_native_material_binding_required");
        SolumVfxResourceCatalog.Resource before=SolumVfxResourceCatalog.authoredMaterial(previous.system.layers[0].material);
        SolumVfxResourceCatalog.Resource after=SolumVfxResourceCatalog.authoredMaterial(next.system.layers[0].material);
        if(before==null || after==null)throw new IllegalArgumentException("vfx_native_material_authored_required");
        SolumVfxMaterialProgram old=SolumVfxMaterialProgram.decode(SolumVfxProjectResources.readVerified(before));
        SolumVfxMaterialProgram value=SolumVfxMaterialProgram.decode(SolumVfxProjectResources.readVerified(after));
        SolumVfxStageMeshInput materialMesh=next.stageMeshInput(0);
        value.requireNativeMeshProfile(materialMesh==null?0:materialMesh.attributeMask);
        SolumVfxResourceCatalog.Resource[] textures=new SolumVfxResourceCatalog.Resource[value.textureIds.length];
        for(int i=0;i<textures.length;i++)textures[i]=SolumVfxResourceCatalog.find(value.textureIds[i]);
        value.validateTextures(textures);
        for(SolumVfxResourceCatalog.Resource texture:textures)SolumVfxProjectResources.readVerified(texture);
        if(!value.matchesMaterial(next.system.layers[0].material))
            throw new IllegalArgumentException("vfx_native_material_render_state_mismatch");
        authoredMaterialPrograms.updateParameters(materialBindings[binding],old,value);
        materialBindingKeys[binding]="prepared:"+next.system.layers[0].id+":"+next.system.layers[0].material.toCanonicalJson();
        constructionCompiled=next;
    }

    /** Existing source component owner supplies its effective source delta.
     * This is not a new simulation path: same layers, resources and geometry. */
    SolumVfxDispatchResult dispatch(SolumVfxFrameContext frame, SolumVfxHeroRequest request,
            float componentDeltaSeconds) throws Exception {
        long started = System.nanoTime();
        if (frame == null || request == null || request.isOff()
                || !supports(request.recipe)) {
            deactivate("OFF_OR_UNSUPPORTED");
            return SolumVfxDispatchResult.noVisibleOutput(status).withImpactOutcome(
                currentImpactOutcome());
        }
        if(!Float.isFinite(componentDeltaSeconds) || componentDeltaSeconds<0)
            throw new IllegalArgumentException("vfx_source_component_delta_invalid");
        boolean nativeSource=request.recipe.hasSourceGpuProgrammes();
        boolean staged=nativeSource||request.recipe.source.constructionProgram!=null
            &&request.recipe.source.constructionProgram.hasStageProgrammes();
        boolean constructionChanged=false;
        if(nativeSource) {
            if(constructionCompiled!=request.recipe||constructionStages==null||sourceResetPending||sharedMode||request.eventRevision!=activeEvent) {
                ConstructionStageSet candidate=prepareConstructionStages(request,frame);
                boolean adopted=false;
                try {
                    float[][] inputs=new float[candidate.stages.length][];
                    SolumVfxSourceGpuTick[][] ticks=new SolumVfxSourceGpuTick[candidate.stages.length][];
                    for(int i=0;i<candidate.stages.length;i++)if(candidate.stages[i]!=null) {
                        if(request.recipe.stageMeshInput(i).admitted.programme.hasFrameInputs())inputs[i]=new float[64*64];
                        if(candidate.sources[i]!=null) {
                            ticks[i]=new SolumVfxSourceGpuTick[8];for(int j=0;j<8;j++)ticks[i][j]=new SolumVfxSourceGpuTick();
                        }
                    }
                    clearConstructionTimeline();
                    constructionCompiled=request.recipe;constructionStageSet=candidate;constructionStages=candidate.stages;
                    constructionSourceTicks=ticks;constructionPendingInputs=inputs;constructionOwnerId=request.spaceBindings.entity.ownerId;
                    canonicalConstruction=true;adopted=true;
                }finally{if(!adopted)candidate.close();}
                constructionChanged=true;
            }
        } else if(request.recipe.source.constructionProgram!=null) {
            if(constructionTimeline==null||!constructionTimeline.matches(request.recipe)
                    ||staged&&(sourceResetPending||sharedMode||request.eventRevision!=activeEvent)) {
                // Prepare and verify the entire candidate before retiring the
                // previous binding. No allocation/file read in the steady path.
                SolumVfxConstructionTimeline candidate=staged
                    ?SolumVfxConstructionTimeline.prepareForGpuConsumer(request.recipe)
                    :SolumVfxConstructionTimeline.prepare(request.recipe);
                ConstructionStageSet candidates=null;
                boolean adopted=false;
                try {
                    if(staged)candidates=prepareConstructionStages(request,frame);
                    float[][] candidateInputs=null;
                    if(staged) {
                        candidateInputs=new float[candidates.stages.length][];
                        for(int i=0;i<candidates.stages.length;i++)if(candidates.stages[i]!=null&&request.recipe.stageMeshInput(i).admitted.programme.hasFrameInputs())
                            candidateInputs[i]=new float[64*64];
                    }
                    candidate.step(request.recipe,0);
                    bindConstructionTimeline(request.recipe,candidate);
                    constructionStageSet=candidates;constructionStages=candidates==null?null:candidates.stages;
                    constructionPendingInputs=candidateInputs;constructionOwnerId=staged?request.spaceBindings.entity.ownerId:null;
                    canonicalConstruction=true;adopted=true;
                } finally {if(!adopted){try{if(candidates!=null)candidates.close();}finally{candidate.close();}}}
                constructionChanged=true;
            }
        } else if(canonicalConstruction) {clearConstructionTimeline();constructionChanged=true;}
        boolean originalSource=request.recipe.source.sourceIdentity!=null;
        boolean wasShared = sharedMode;
        sharedMode = false;
        particleClockEventSlot = 0;
        if (wasShared || countSharedEvents() > 0) clearSharedEvents();
        if (sourceResetPending || wasShared || constructionChanged || request.eventRevision != activeEvent) {
            if (sourceResetPending) {
                // Reset the same instance without inventing a new event identity.
                Arrays.fill(particleClockOwners, null);
                sourceResetPending = false;
            }
            activeEvent = request.eventRevision;
            age = request.recipe.source.recordedStateSha256!=null ? componentDeltaSeconds : 0.0f;
            clearStatefulParticles();
            latchStart(frame, request);
        } else if(!staged) {
            float nextAge=age+componentDeltaSeconds;
            if(!Float.isFinite(nextAge))throw new IllegalStateException("vfx_component_clock_overflow");
            age = nextAge;
        }
        if(staged)queueConstructionTick(frame,constructionChanged&&!request.recipe.hasSourceGpuProgrammes()?0:componentDeltaSeconds,request);
        if(request.recipe.source.recordedStateSha256!=null)
            age=birthContextProvider.recordedPlaybackAge(frame.frameId);
        if (age >= actorDestroySeconds) {
            setVisible(false);
            if (lightInstance != 0) engine.getLightManager().setIntensity(lightInstance, 0.0f);
            status = "HERO_SOURCE_ACTOR_DESTROYED";
            return SolumVfxDispatchResult.noVisibleOutput(status);
        }
        SolumVfxRecipe recipe = request.recipe.source;
        if (Float.isFinite(actorEmissionStopSeconds)
                && request.recipe.executionPlan != null
                && request.recipe.executionPlan.statefulLayers != 0)
            throw new IllegalArgumentException("vfx_actor_lifecycle_stateful_unverified");
        parameterRecipe = recipe;
        // The component clock belongs to activation/event identity, not to a
        // visual recipe's nominal duration. Layers may have delayed births and
        // longer tails. An implicit preview loop here truncated those layers,
        // relatched attachment/collision inputs and silently respawned a burst.
        // Replays must use an explicit new event or resetSourceSimulation().
        // Imported emitter clocks and continuous emission keep their own rules.
        int ring = acquireRing();
        if (ring < 0) {
            status = visible
                ? "HERO_REUSE_LAST_DRAW_UPLOAD_BACKPRESSURE"
                : "HERO_UPLOAD_BACKPRESSURE_NO_DRAW";
            return visible
                ? result(status, spriteQuads + ribbonQuads + meshQuads + constructionStageDraws,
                    submittedSpans + submittedIndexedSpans + constructionStageDraws, 0L, started)
                : SolumVfxDispatchResult.simulatingNoVisibleOutput(status);
        }
        if(staged&&!advanceConstructionTicks(request)) {
            releaseRing(ring);status="HERO_STAGE_RETAIN_PENDING_GPU_TICKS";
            return result(status,spriteQuads+ribbonQuads+meshQuads+indexedMeshInstances+authoredIndexedQuads+constructionStageDraws,
                submittedSpans+submittedIndexedSpans+constructionStageDraws,0L,started);
        }
        FloatBuffer out = uploadFloats[ring];
        out.clear();
        spans = 0;
        indexedSpans = 0;
        activeIndexedBatch = indexedBatches[ring];
        activeIndexedBatch.reset();
        spriteQuads = 0;
        cutoutSpriteQuads = 0;
        ribbonQuads = 0;
        meshQuads = 0;
        indexedMeshInstances = 0;
        authoredIndexedQuads = 0;
        indexedMeshWorldBasisInstances = 0;
        indexedMeshUeBasisInstances = 0;
        resetImportedStreamReceipts();
        statelessElements = 0;
        statefulElements = 0;
        lightRequested = false;
        lightStrength = 0.0f;
        simulationDeltaSeconds = originalSource ? componentDeltaSeconds
            : Math.max(0.0f, Math.min(0.1f, frame.deltaSeconds));
        updateMaterialV3(frame);
        lastCostEstimate = costModel.estimate(
            request.recipe.system, frame, request.originX, request.originY, request.originZ);
        buildGeometry(frame, request, recipe, out);
        setLight(lightRequested, lightX, lightY, lightZ, lightStrength, recipe);
        int quadCount = out.position() / (VERTICES_PER_QUAD * FLOATS_PER_VERTEX);
        // Source sprites replace the old quad stream with indexed geometry.
        // A sprite-only frame must not depend on a sibling mesh being alive.
        int visibleElements = quadCount + indexedMeshInstances + authoredIndexedQuads
            + (sourceIndexedMaterialStream?spriteQuads:0)+constructionStageDraws;
        if (visibleElements <= 0) {
            activeIndexedBatch = null;
            releaseRing(ring);
            setVisible(false);
            setLight(false, 0, 0, 0, 0, recipe);
            status = "HERO_SIMULATING_NO_VISIBLE_OUTPUT";
            return SolumVfxDispatchResult.simulatingNoVisibleOutput(status).withImpactOutcome(
                currentImpactOutcome());
        }
        status = "VFX_V2_" + recipe.system.id
            + "_LAYERS_" + recipe.system.layers.length
            + "_SPRITE_" + spriteQuads
            + "_CUTOUT_" + cutoutSpriteQuads
            + "_RIBBON_" + ribbonQuads + "_MESH_" + meshQuads
            + "_INDEXED_MESH_V2_ACTUAL_" + indexedMeshInstances
            + "_INDEXED_MESH_WORLD_BASIS_ACTUAL_" + indexedMeshWorldBasisInstances
            + "_INDEXED_MESH_UE_BASIS_ACTUAL_" + indexedMeshUeBasisInstances
            + importedStreamReceipt() + "_CPP_FUNCTION_MESH_ACTUAL_" + cppFunctionMeshInstances
            + "_CPP_TIMELINE_LAYERS_ACTUAL_" + cppTimelineLayers
            + "_CPP_SURFACE_MESH_ACTUAL_" + cppSurfaceMeshInstances + indexedSurfaceFallback
            + "_INDEXED_VERTICES_" + activeIndexedBatch.vertexCount()
            + "_INDEXED_INDICES_" + activeIndexedBatch.indexCount()
            + "_LIGHT_" + (lightInstance != 0 ? 1 : 0)
            + "_STATELESS_" + statelessElements
            + "_STATEFUL_" + statefulElements
            + "_COVERAGE_" + format3(lastCostEstimate.projectedCoverage)
            + "_OVERLAP_" + format3(lastCostEstimate.transparentLayerEquivalent)
            + "_SURFACE_" + impactSurface.name()
            + "_COLLISION_" + collisionStatus
            + "_SPACE_" + lastSpacePoseStatus
            + "_SPACE_REJECTS_" + spacePoseRejects;
        SolumVfxDispatchResult submitted = submitGeometry(ring, out, quadCount, visibleElements,
            (startX + impactX) * 0.5f,
            (startY + impactY) * 0.5f,
            (startZ + impactZ) * 0.5f,
            12.0f, 12.0f, 12.0f, started);
        if (CONTRACT_TRACE) for (int i = 0; i < recipe.system.layers.length; i++) {
            System.out.println("VFX_LAYER_RECEIPT FRAME=" + frame.frameId + " EVENT=" + activeEvent
                + " LAYER=" + recipe.system.layers[i].id + " QUADS=" + executedLayerQuads[i]
                + " ATLAS_FRAME=" + executedAtlasFrame[i] + " LIGHT=" + executedLayerLight[i]
                + " SUBMITTED=" + submitted.hasVisibleDraw());
        }
        return submitted;
    }

    /** Many compatible records are simulated into one buffer and one Filament draw. */
    SolumVfxDispatchResult dispatchSharedEvents(
            SolumVfxFrameContext frame, SolumVfxCompiledRecipe compiled,
            SolumVfxEventChannel.Record[] events, int eventCount) throws Exception {
        long started = System.nanoTime();
        if (frame == null || !supportsSharedEvents(compiled)) {
            deactivate("SHARED_OFF_OR_UNSUPPORTED");
            return SolumVfxDispatchResult.noVisibleOutput(status);
        }
        parameterRecipe = compiled.source;
        sharedMode = true;
        // Shared records are cosmetic stream data. They cannot impersonate a direct hero query
        // outcome or trigger the Runtime's authoritative WorldEffect relay.
        actualImpact = null;
        impactSource = SolumVfxImpactOutcome.Source.NONE;
        impactQueryCapabilityId = "SHARED_NO_DIRECT_OUTCOME";
        worldEffectBindingsFired = 0;
        advanceSharedEvents(Math.max(0.0f, Math.min(0.1f, frame.deltaSeconds)),
            compiled.source.durationSeconds);
        ingestSharedEvents(events, eventCount);
        int activeCount = countSharedEvents();
        if (activeCount == 0) {
            setVisible(false);
            setLight(false, 0, 0, 0, 0, compiled.source);
            status = "VFX_V3_SHARED_IDLE_" + safe(compiled.system.eventChannelId);
            return SolumVfxDispatchResult.noVisibleOutput(status);
        }
        int ring = acquireRing();
        if (ring < 0) {
            status = visible
                ? "VFX_V3_SHARED_REUSE_LAST_DRAW_UPLOAD_BACKPRESSURE"
                : "VFX_V3_SHARED_UPLOAD_BACKPRESSURE_NO_DRAW";
            return visible
                ? result(status, spriteQuads + ribbonQuads + meshQuads,
                    submittedSpans + submittedIndexedSpans, 0L, started)
                : SolumVfxDispatchResult.simulatingNoVisibleOutput(status);
        }
        FloatBuffer out = uploadFloats[ring];
        out.clear();
        spriteQuads = ribbonQuads = meshQuads = 0;
        indexedMeshInstances = 0;
        authoredIndexedQuads = 0;
        indexedMeshWorldBasisInstances = 0;
        indexedMeshUeBasisInstances = 0;
        resetImportedStreamReceipts();
        spans = 0;
        indexedSpans = 0;
        activeIndexedBatch = indexedBatches[ring];
        activeIndexedBatch.reset();
        cutoutSpriteQuads = 0;
        statelessElements = statefulElements = 0;
        lightRequested = false;
        lightStrength = 0.0f;
        simulationDeltaSeconds = Math.max(0.0f, Math.min(0.1f, frame.deltaSeconds));
        updateMaterialV3(frame);
        float minX = Float.POSITIVE_INFINITY;
        float minY = Float.POSITIVE_INFINITY;
        float minZ = Float.POSITIVE_INFINITY;
        float maxX = Float.NEGATIVE_INFINITY;
        float maxY = Float.NEGATIVE_INFINITY;
        float maxZ = Float.NEGATIVE_INFINITY;
        float coverage = 0.0f;
        float overlap = 0.0f;
        float materialCost = 0.0f;
        int submitted = 0;
        int lights = 0;
        for (int index = 0; index < MAX_SHARED_EVENTS; index++) {
            if (!sharedActive[index]) continue;
            particleClockEventSlot = index + 1;
            activeEvent = sharedRevision[index] != 0L
                ? sharedRevision[index] : sharedEventId[index];
            age = sharedAge[index];
            startX = impactX = sharedX[index];
            startY = impactY = sharedY[index];
            startZ = impactZ = sharedZ[index];
            directionX = impactNormalX = sharedNx[index];
            directionY = impactNormalY = sharedNy[index];
            directionZ = impactNormalZ = sharedNz[index];
            impactSurface = parseSurface(sharedSurface[index]);
            impactMatterId = sharedMatter[index] == null ? "UNKNOWN" : sharedMatter[index];
            collisionStatus = "SHARED_EVENT_TRUTH";
            currentExecution = sharedExecution[index];
            hitAge = sharedImpact[index] ? 0 : Float.POSITIVE_INFINITY;
            buildLayeredSystem(frame, compiled, compiled.source, out,
                SolumVfxSpaceBindings.legacy("shared_" + sharedEventId[index],
                    sharedRevision[index], startX, startY, startZ),
                startX, startY, startZ, sharedEnergy[index]);
            SolumVfxCoverageCostModel.Estimate estimate = costModel.estimate(
                compiled.system, frame, startX, startY, startZ);
            coverage = Math.min(1.0f, coverage + estimate.projectedCoverage);
            overlap += estimate.transparentLayerEquivalent;
            materialCost += estimate.materialCostUnits;
            submitted += estimate.submittedElements;
            lights += estimate.lightLayers;
            minX = Math.min(minX, startX); minY = Math.min(minY, startY);
            minZ = Math.min(minZ, startZ); maxX = Math.max(maxX, startX);
            maxY = Math.max(maxY, startY); maxZ = Math.max(maxZ, startZ);
        }
        lastCostEstimate = new SolumVfxCoverageCostModel.Estimate(
            coverage, overlap, materialCost, submitted, lights,
            "SHARED_ESTIMATE_ONLY_PHYSICAL_GPU_REQUIRED");
        setLight(lightRequested, lightX, lightY, lightZ, lightStrength, compiled.source);
        int quadCount = out.position() / (VERTICES_PER_QUAD * FLOATS_PER_VERTEX);
        int visibleElements = quadCount + indexedMeshInstances + authoredIndexedQuads
            + (sourceIndexedMaterialStream?spriteQuads:0);
        if (visibleElements <= 0) {
            activeIndexedBatch = null;
            releaseRing(ring);
            setVisible(false);
            setLight(false, 0, 0, 0, 0, compiled.source);
            status = "VFX_V3_SHARED_SIMULATING_NO_VISIBLE_OUTPUT";
            return SolumVfxDispatchResult.simulatingNoVisibleOutput(status);
        }
        sharedEventsActive = activeCount;
        status = "VFX_V3_SHARED_" + safe(compiled.system.eventChannelId)
            + "_EVENTS_" + activeCount + "_ACCEPTED_" + sharedEventsAccepted
            + "_REPLACED_" + sharedEventsReplaced
            + "_MATERIAL_SPANS_" + spans + "_STATELESS_" + statelessElements
            + "_INDEXED_MESH_V2_ACTUAL_" + indexedMeshInstances
            + "_INDEXED_MESH_WORLD_BASIS_ACTUAL_" + indexedMeshWorldBasisInstances
            + "_INDEXED_MESH_UE_BASIS_ACTUAL_" + indexedMeshUeBasisInstances
            + importedStreamReceipt() + "_CPP_SURFACE_MESH_ACTUAL_" + cppSurfaceMeshInstances + indexedSurfaceFallback
            + "_INDEXED_VERTICES_" + activeIndexedBatch.vertexCount()
            + "_INDEXED_INDICES_" + activeIndexedBatch.indexCount()
            + "_CUTOUT_" + cutoutSpriteQuads
            + "_COVERAGE_" + format3(coverage)
            + "_OVERLAP_" + format3(overlap);
        float centerX = (minX + maxX) * 0.5f;
        float centerY = (minY + maxY) * 0.5f;
        float centerZ = (minZ + maxZ) * 0.5f;
        return submitGeometry(ring, out, quadCount, visibleElements, centerX, centerY, centerZ,
            Math.max(4.0f, (maxX - minX) * 0.5f + 3.0f),
            Math.max(4.0f, (maxY - minY) * 0.5f + 3.0f),
            Math.max(4.0f, (maxZ - minZ) * 0.5f + 3.0f), started);
    }

    private void latchStart(SolumVfxFrameContext frame, SolumVfxHeroRequest request) {
        particleClockOwners[0] = null;
        eventExecution.reset();
        currentExecution = eventExecution;
        hitAge = Float.POSITIVE_INFINITY;
        previousProbeAge = 0;
        startX = request.originX;
        startY = request.originY;
        startZ = request.originZ;
        actorSpeedMetersPerSecond = request.actorSpeedMetersPerSecond;
        actorEmissionStopSeconds = request.actorEmissionStopSeconds;
        actorDestroySeconds = request.actorDestroySeconds;
        actorStartPose = null;
        actorCurrentPose = null;
        if (actorSpeedMetersPerSecond > 0.0f) {
            actorStartPose = request.spaceBindings.resolve(SolumVfxSystem.Space.ENTITY);
            if (actorStartPose == null || !actorStartPose.isLive()
                    || Math.abs(actorStartPose.positionX - startX) > 0.001f
                    || Math.abs(actorStartPose.positionY - startY) > 0.001f
                    || Math.abs(actorStartPose.positionZ - startZ) > 0.001f) {
                throw new IllegalArgumentException("vfx_actor_start_pose_mismatch");
            }
        }
        directionX = request.directionX;
        directionY = request.directionY;
        directionZ = request.directionZ;
        worldStartPose = request.worldStartPose();
        applyAuthoredBeamDirection(request);
        actualImpact = null;
        impactSource = SolumVfxImpactOutcome.Source.NONE;
        impactQueryCapabilityId = "NONE";
        impactPose = SolumVfxSpacePose.unavailable("impact_unavailable", request.eventRevision);
        spacePoseRejects = 0;
        lastSpacePoseStatus = "SPACE_POSE_OK";
        worldEffectBindingsFired = 0;
        float travel = Math.min(
            request.recipe.source.speed * request.recipe.source.durationSeconds * 0.56f,
            8.0f);
        impactX = request.impact == null
            ? startX + directionX * travel : request.impact.positionX;
        impactY = request.impact == null
            ? startY + directionY * travel : request.impact.positionY;
        impactZ = request.impact == null
            ? startZ + directionZ * travel : request.impact.positionZ;
        impactNormalX = request.impact == null ? 0.0f : request.impact.normalX;
        impactNormalY = request.impact == null ? 1.0f : request.impact.normalY;
        impactNormalZ = request.impact == null ? 0.0f : request.impact.normalZ;
        impactSurface = request.impact == null
            ? request.recipe.source.previewSurface : request.impact.surface;
        impactMatterId = request.impact == null ? "UNKNOWN" : request.impact.matterId;
        surfaceProfile = SolumVfxSurfaceInteractionProfile.UNKNOWN;
        collisionStatus = request.impact == null ? "AWAITING_REAL_HIT" : "AUTHORITATIVE_EVENT_INPUT";
        if (request.impact != null) {
            acceptImpact(request.impact, SolumVfxImpactOutcome.Source.CALLER_AUTHORITATIVE,
                0.0f, "CALLER_AUTHORITATIVE", collisionStatus);
        }
    }

    /**
     * Resolve an explicitly authored beam direction once at event birth. The same normalized
     * vector then owns visual geometry and scene-query travel, avoiding a convincing bolt whose
     * collision path still follows an unrelated camera/character direction.
     */
    private void applyAuthoredBeamDirection(SolumVfxHeroRequest request) {
        SolumVfxSystem system = request.recipe == null ? null : request.recipe.system;
        if (system == null) return;
        for (SolumVfxSystem.Layer layer : system.layers) {
            for (SolumVfxSystem.Module module : layer.modules) {
                if (!module.enabled
                        || module.type != SolumVfxSystem.ModuleType.BEAM_DIRECTION) continue;
                float localX = module.x.sample(0.0f, request.recipe.source.intensity,
                    startY, 0.0f, layer.id.hashCode());
                float localY = module.y.sample(0.0f, request.recipe.source.intensity,
                    startY, 0.0f, layer.id.hashCode() ^ 1);
                float localZ = module.z.sample(0.0f, request.recipe.source.intensity,
                    startY, 0.0f, layer.id.hashCode() ^ 2);
                SolumVfxSpacePose pose = layer.space == SolumVfxSystem.Space.WORLD
                    ? worldStartPose
                    : request.spaceBindings == null ? null
                        : request.spaceBindings.resolve(layer.space);
                if (pose == null || !pose.isLive()) return;
                pose.transformVector(localX, localY, localZ, directionScratch);
                float length = (float)Math.sqrt(directionScratch[0] * directionScratch[0]
                    + directionScratch[1] * directionScratch[1]
                    + directionScratch[2] * directionScratch[2]);
                if (length < 0.0001f || !Float.isFinite(length)) return;
                directionX = directionScratch[0] / length;
                directionY = directionScratch[1] / length;
                directionZ = directionScratch[2] / length;
                return;
            }
        }
    }

    private void updateImpact(SolumVfxFrameContext frame, SolumVfxHeroRequest request) {
        if (Float.isFinite(hitAge)) return;
        if (request.impact != null) {
            acceptImpact(request.impact, SolumVfxImpactOutcome.Source.CALLER_AUTHORITATIVE,
                age, "CALLER_AUTHORITATIVE", "AUTHORITATIVE_EVENT_INPUT");
            return;
        }
        // A moving event may query only the segment actually travelled this frame.
        // Never manufacture a collision from an animation delay or a projected endpoint.
        float motionAge = currentExecution.motionAge(age);
        if (frame.sceneQuery != null && motionAge > previousProbeAge
                && systemNeedsCollision(request.recipe.system)) {
            float before = request.recipe.source.speed * previousProbeAge;
            float after = request.recipe.source.speed * motionAge;
            sceneHit.clear();
            boolean hit = frame.sceneQuery.traceSegment(startX + directionX * before,
                startY + directionY * before, startZ + directionZ * before,
                startX + directionX * after, startY + directionY * after,
                startZ + directionZ * after, sceneHit);
            if (hit && sceneHit.hit && Float.isFinite(sceneHit.fraction)
                    && sceneHit.fraction >= 0 && sceneHit.fraction <= 1
                    && Float.isFinite(sceneHit.positionX) && Float.isFinite(sceneHit.positionY)
                    && Float.isFinite(sceneHit.positionZ)) {
                SolumVfxRecipe.SurfaceSemantic semantic = parseSurface(sceneHit.surfaceSemanticId);
                surfaceProfile = sceneHit.interaction;
                float actualHitMotionAge = previousProbeAge
                    + (motionAge - previousProbeAge) * sceneHit.fraction;
                float actualHitAge = currentExecution.eventAgeForMotion(actualHitMotionAge);
                long timestamp = request.eventTimestampNanos <= 0L ? 0L
                    : request.eventTimestampNanos + (long)(actualHitAge * 1_000_000_000.0f);
                SolumVfxImpactEvent queryImpact = new SolumVfxImpactEvent(
                    sceneHit.positionX, sceneHit.positionY, sceneHit.positionZ,
                    sceneHit.normalX, sceneHit.normalY, sceneHit.normalZ,
                    directionX, directionY, directionZ,
                    directionX * request.recipe.source.speed,
                    directionY * request.recipe.source.speed,
                    directionZ * request.recipe.source.speed,
                    request.recipe.source.intensity, request.attachmentId, "SCENE_QUERY",
                    semantic, sceneHit.surfaceSemanticId, sceneHit.matterId,
                    timestamp, request.eventRevision);
                String capability = safe(frame.sceneQuery.getCapabilityId());
                acceptImpact(queryImpact, SolumVfxImpactOutcome.Source.SCENE_QUERY,
                    actualHitAge, capability, "QUERY_HIT_" + capability);
            } else {
                collisionStatus = "QUERY_MISS_NO_COLLISION_EVENT";
            }
        }
        previousProbeAge = motionAge;
    }

    private void acceptImpact(
            SolumVfxImpactEvent impact, SolumVfxImpactOutcome.Source source,
            float resolvedHitAge, String queryCapabilityId, String statusValue) {
        if (impact == null) return;
        actualImpact = impact;
        impactSource = source == null ? SolumVfxImpactOutcome.Source.NONE : source;
        impactQueryCapabilityId = safe(queryCapabilityId);
        impactX = impact.positionX; impactY = impact.positionY; impactZ = impact.positionZ;
        impactNormalX = impact.normalX; impactNormalY = impact.normalY; impactNormalZ = impact.normalZ;
        impactSurface = impact.surface;
        impactMatterId = impact.matterId;
        impactPose = SolumVfxSpacePose.fromImpact(impact);
        hitAge = Math.max(0.0f, resolvedHitAge);
        collisionStatus = statusValue;
    }

    private SolumVfxSpacePose resolveLayerPose(
            SolumVfxSystem.Layer layer, SolumVfxSpaceBindings bindings,
            float movingX, float movingY, float movingZ, boolean collisionLayer) {
        if (Float.isFinite(hitAge)
                && (collisionLayer || layer.space == SolumVfxSystem.Space.EVENT)) {
            return impactPose;
        }
        if (layer.space == SolumVfxSystem.Space.WORLD)
            return actorStartPose == null ? worldStartPose : actorStartPose;
        if (layer.space == SolumVfxSystem.Space.ENTITY && actorCurrentPose != null)
            return actorCurrentPose;
        if (layer.space == SolumVfxSystem.Space.EVENT) {
            return worldStartPose.translated(
                movingX - startX, movingY - startY, movingZ - startZ);
        }
        return bindings == null ? null : bindings.resolve(layer.space);
    }

    private void buildGeometry(
            SolumVfxFrameContext frame, SolumVfxHeroRequest request,
            SolumVfxRecipe recipe, FloatBuffer out) {
        if (actorSpeedMetersPerSecond != request.actorSpeedMetersPerSecond)
            throw new IllegalArgumentException("vfx_actor_speed_changed_within_event");
        if (actorEmissionStopSeconds != request.actorEmissionStopSeconds
                || actorDestroySeconds != request.actorDestroySeconds)
            throw new IllegalArgumentException("vfx_actor_lifecycle_changed_within_event");
        prepareEventExecution(frame, request.recipe, recipe, recipe.intensity);
        updateImpact(frame, request);
        float eventValue = actualImpact == null ? recipe.intensity : actualImpact.energy;
        buildLayeredSystem(frame, request.recipe, recipe, out, request.spaceBindings,
            request.originX, request.originY, request.originZ, eventValue);
    }

    /** Interprets the compiled layer/module data; archetype names are absent from this path. */
    private void buildLayeredSystem(
            SolumVfxFrameContext frame, SolumVfxCompiledRecipe compiled,
            SolumVfxRecipe recipe, FloatBuffer out,
            SolumVfxSpaceBindings spaceBindings,
            float requestOriginX, float requestOriginY, float requestOriginZ,
            float eventValue) {
        SolumVfxSystem system = compiled.system;
        actorCurrentPose = actorStartPose == null ? null : actorStartPose.translated(
            directionX * actorSpeedMetersPerSecond * age,
            directionY * actorSpeedMetersPerSecond * age,
            directionZ * actorSpeedMetersPerSecond * age);
        parameterFrame = frame;
        currentEventEnergy = eventValue;
        cppTimelineLayers=0;
        if(constructionTimeline!=null) {
            constructionTimeline.step(compiled,age);
            cppTimelineLayers=constructionTimeline.layers;
        }
        renderConstructionStages(compiled,spaceBindings,frame.frameId);
        if (sharedMode) surfaceProfile = SolumVfxSurfaceInteractionProfile.UNKNOWN;
        for (int i = 0; i < system.layers.length; i++)
            layerLifetimes[i] = layerLifetimeBound(system.layers[i], i, eventValue);
        // A direct request is itself the signal for a channel-authored system. Systems without
        // a channel retain strict ON_SIGNAL gating, so embedded child layers cannot start by
        // accident merely because the editor retriggered another effect.
        boolean directChannelSignal = !sharedMode
            && system.eventChannelId != null
            && !"none".equals(system.eventChannelId);
        if(constructionTimeline==null)currentExecution.advance(system, age, hitAge, sharedMode || directChannelSignal,
            recipe.speed * currentExecution.motionAge(age), layerLifetimes, eventValue);
        float motionAge = currentExecution.motionAge(age);
        float terminalMotionAge = Float.isFinite(hitAge)
            ? currentExecution.motionAge(hitAge) : motionAge;
        float travel = recipe.speed * Math.min(motionAge, terminalMotionAge);
        // A source-typed moving actor owns current EVENT/ribbon position. The normal
        // authored projectile motion remains unchanged when no actor is supplied.
        float actorTravel = actorStartPose == null ? travel
            : actorSpeedMetersPerSecond * age;
        float movingX = startX + directionX * actorTravel;
        float movingY = startY + directionY * actorTravel;
        float movingZ = startZ + directionZ * actorTravel;
        worldEffectBindingsFired = countFiredWorldEffectBindings(system);
        float horizontal = (float)Math.sqrt(
            frame.cameraForwardX * frame.cameraForwardX
                + frame.cameraForwardZ * frame.cameraForwardZ);
        float rightX = horizontal > 0.001f ? -frame.cameraForwardZ / horizontal : 1.0f;
        float rightY = 0.0f;
        float rightZ = horizontal > 0.001f ? frame.cameraForwardX / horizontal : 0.0f;
        float upX = -rightZ * frame.cameraForwardY;
        float upY = rightZ * frame.cameraForwardX - rightX * frame.cameraForwardZ;
        float upZ = rightX * frame.cameraForwardY;
        float upLength = (float)Math.sqrt(upX * upX + upY * upY + upZ * upZ);
        if (upLength < 0.001f) { upX = 0; upY = 1; upZ = 0; }
        else { upX /= upLength; upY /= upLength; upZ /= upLength; }
        int stateOffset = 0;
        int clockOffset = 0;
        int clockBase = particleClockEventSlot * MAX_CLOCK_SLOTS;
        if (particleClockOwners[particleClockEventSlot] != compiled
                || particleClockEvents[particleClockEventSlot] != activeEvent) {
            Arrays.fill(particleClockInitialized, clockBase, clockBase + MAX_CLOCK_SLOTS, false);
            particleClockOwners[particleClockEventSlot] = compiled;
            particleClockEvents[particleClockEventSlot] = activeEvent;
        }
        if (CONTRACT_TRACE) {
            Arrays.fill(executedLayerQuads, 0); Arrays.fill(executedAtlasFrame, -1);
            Arrays.fill(executedLayerLight, 0);
        }
        // Per-batch truth: a filtered/expired decal must not inherit last frame's receipt.
        decalStatus = "DECAL_NOT_REQUESTED";
        for (int layerIndex = 0; layerIndex < system.layers.length; layerIndex++) {
            SolumVfxSystem.Layer layer = system.layers[layerIndex];
            SolumVfxExecutionPlan.LayerPlan layerPlan = compiled.executionPlan == null
                ? null : compiled.executionPlan.layer(layerIndex);
            int clockPolicy = layerPlan == null ? -1 : layerPlan.particleClockPolicy;
            int layerClockOffset = clockOffset;
            SolumVfxRuntime.SourceParticleStep sourcePool=sourceParticles[layerIndex];
            clockOffset += layer.budget;
            executingLayer = layerIndex;
            int layerStateOffset = stateOffset;
            stateOffset = Math.min(MAX_STATEFUL_ELEMENTS, stateOffset + layer.budget);
            if(constructionStages!=null&&constructionStages[layerIndex]!=null)continue;
            if (!layer.enabled || !surfaceMatches(layer.surfaceFilter, impactSurface)) continue;
            boolean collisionLayer = layer.hasTrigger(SolumVfxSystem.EventTrigger.ON_COLLISION);
            constructionScale=1;constructionAngle=0;
            if(constructionTimeline!=null) {
                if(constructionTimeline.value(layerIndex,6)==0)continue;
                constructionScale=constructionTimeline.value(layerIndex,7);
                constructionAngle=constructionTimeline.value(layerIndex,5);
                if(constructionScale==0)continue;
                if(constructionTimeline.hasGeometry(layerIndex)) {
                    // The C++ function applies width, radius and source-axis
                    // angle internally. Do not apply a second uniform shrink.
                    constructionScale=1;constructionAngle=0;
                }
            }
            float startedAt = constructionTimeline==null?currentExecution.start(layerIndex):0;
            if (!Float.isFinite(startedAt) || startedAt > age) continue;
            float rawLayerAge = constructionTimeline==null?age-startedAt:constructionTimeline.value(layerIndex,0);
            float lifetime = clockPolicy == -1 ? layerLifetimes[layerIndex]
                : Math.max(0.00001f, layer.lifetime.kind
                    == SolumVfxParameterSource.Kind.RANDOM_RANGE
                        ? layer.lifetime.b : layer.lifetime.a);
            float layerDelay = sourcePool!=null || constructionTimeline!=null ? 0.0f : clamp(moduleScalar(layer,
                SolumVfxSystem.ModuleType.LAYER_DELAY, 0.0f,
                clamp(rawLayerAge / lifetime, 0.0f, 1.0f), eventValue,
                layerIndex ^ 0x247f), 0.0f, 5.0f);
            if (rawLayerAge < layerDelay) continue;
            float layerAge = rawLayerAge - layerDelay;
            // UE FNiagaraEmitterInstance::Tick (5.1.1): inactive emitters
            // update existing particles, but SpawnInfos contribute zero new
            // particles. A timestamp cutoff must not fabricate births from the
            // unexecuted interval between the previous frame and deactivation.
            boolean sourceInactive = clockPolicy != -1
                && (!sourceEmissionAllowed || age >= actorEmissionStopSeconds);
            // Source SpawnInfos are the sole birth authority; diagnostic layer
            // rate/burst/phase must not veto or reschedule their execution.
            boolean continuous = sourcePool==null && hasContinuousEmission(layer);
            boolean instantBurst = sourcePool==null && hasInstantBurst(layer);
            boolean combinedEmission = continuous && instantBurst;
            int burstSamples = combinedEmission ? instantBurstCount(layer) : 0;
            if (combinedEmission && (burstSamples <= 0 || burstSamples >= layer.budget))
                throw new IllegalArgumentException("vfx_combined_emission_budget_invalid");
            if (combinedEmission && !hasSingleFixedSpawnRate(layer))
                throw new IllegalArgumentException("vfx_combined_spawn_rate_unverified");
            // The source Niagara SpawnBurst_Instantaneous graph emits when the
            // first positive emitter-age interval crosses SpawnTime=0. At the
            // event's age-zero frame its SpawnInfo.Count is still zero. Only
            // the bounded imported instant-burst module uses this path; the
            // existing authored/phased effects keep their established timing.
            if (sourcePool==null && instantBurst && layerAge <= 0.0f) continue;
            float emissionPhase = clamp(moduleScalar(layer,
                SolumVfxSystem.ModuleType.EMISSION_PHASE, 0.0f,
                0.0f, eventValue, layerIndex ^ 0x629d), 0.0f, 0.95f);
            if (combinedEmission && emissionPhase != 0.0f)
                throw new IllegalArgumentException("vfx_combined_emission_phase_unverified");
            // A staggered burst remains alive until its last deterministic particle has
            // completed a full lifetime. This is still one bounded layer, not a child emitter.
            if (sourcePool==null && clockPolicy == -1 && layerAge > lifetime * (1.0f + emissionPhase)
                    && !continuous) continue;
            float t = constructionTimeline==null?clamp(layerAge/lifetime,0,1):constructionTimeline.value(layerIndex,2);
            float originX;
            float originY;
            float originZ;
            SolumVfxSpacePose pose = resolveLayerPose(layer, spaceBindings,
                movingX, movingY, movingZ, collisionLayer);
            if(birthContextProvider!=null && birthContextProvider.hasRecordedComponentPose()
                    && layer.space==SolumVfxSystem.Space.ENTITY)
                pose=birthContextProvider.recordedComponentPose(frame.frameId);
            if (pose == null || !pose.isLive()) {
                spacePoseRejects++;
                String availability = pose == null ? "MISSING" : pose.availability.name();
                String validation = pose == null ? "POSE_MISSING" : pose.validation.name();
                lastSpacePoseStatus = "SPACE_POSE_UNAVAILABLE_" + layer.space.name()
                    + "_" + availability + "_" + validation;
                continue; // Never alias an unavailable attachment to a different space.
            }
            originX = pose.positionX;
            originY = pose.positionY;
            originZ = pose.positionZ;
            int firstQuad = out.position() / (VERTICES_PER_QUAD * FLOATS_PER_VERTEX);
            int firstIndexed = activeIndexedBatch == null ? 0 : activeIndexedBatch.indexCount();
            int firstIndexedInstance = indexedMeshInstances;
            int firstSourceSprite = spriteQuads;
            int firstAuthoredIndexedQuad = authoredIndexedQuads;
            int firstSourceRibbon = ribbonQuads;
            activeTubeSides = linkedTubeSides(layer);
            if(sourceRibbons[layerIndex]!=null) {
                if(activeTubeSides!=0)throw new IllegalStateException("vfx_source_ribbon_diagnostic_tube_duplicate");
                sourceRibbons[layerIndex].beginFrame();
            }
            tubeCount = 0;
            boolean phasedBurst = !continuous && emissionPhase > 0.0001f;
            if (sourcePool==null && clockPolicy == -1 && instantBurst && !continuous && !phasedBurst
                    && layerAge >= lifetime) continue;
            int samples = sourcePool!=null || continuous || phasedBurst || instantBurst ? layer.budget : 1;
            float particlesPerSecond = spawnRate(layer);
            if (combinedEmission && samples < burstSamples
                    + (int)Math.ceil(particlesPerSecond * lifetime) + 1)
                throw new IllegalArgumentException("vfx_combined_emission_capacity_insufficient");
            if (continuous && Float.isFinite(actorEmissionStopSeconds)
                    && particlesPerSecond <= 0.0f)
                throw new IllegalArgumentException("vfx_actor_lifecycle_spawn_clock_unverified");
            if(sourcePool!=null) {
                sourceDispatchFrame=frame.frameId;
                if(birthContextProvider.supportsRecordedSourcePlayback()) {
                    // This replaces particle execution, not its downstream material/geometry consumers.
                    // Never run live Emitter/Spawn/Update bodies on this captured frame.
                    sourceDispatchEmitter=null;
                    sourcePool.stepRecorded(sourceDispatchEntity,frame.frameId,
                        birthContextProvider.recordedLayerFrame(layer.id,frame.frameId,age));
                } else {
                SolumVfxRuntime.SourceEmitterStep emission=birthContextProvider.currentSourceEmitter(layer.birthProgram,frame.frameId,layerIndex);
                String expected=layer.birthProgram.sourceIdentity.substring(0,
                    layer.birthProgram.sourceIdentity.length()-".SpawnScript".length())+".EmitterUpdateScript";
                if(emission==null || !expected.equals(emission.sourceIdentity()))
                    throw new IllegalStateException("vfx_source_particle_emitter_identity_mismatch");
                long before=sourcePool.totalSpawned();
                sourceDispatchEmitter=emission;
                if(layer.birthProgram.gpu)sourcePool.stepGpu(sourceDispatchEntity,frame.frameId,simulationDeltaSeconds,emission);
                else sourcePool.step(sourceDispatchEntity,frame.frameId,simulationDeltaSeconds,emission,
                    birthContextProvider.sourceInterpolatedSpawn(layer.birthProgram,layerIndex),sourceParticleExecutors[layerIndex]);
                sourceClockBirths+=(sourcePool.totalSpawned()-before)&0xffffffffL;
                }
                for(int p=0;p<layer.budget;p++) {
                    int at=clockBase+layerClockOffset+p;
                    particleClockInitialized[at]=sourcePool.alive(p);particleClockAlive[at]=sourcePool.alive(p);
                }
            } else if(layer.birthProgram!=null && compiled.source.sourceIdentity!=null) {
                throw new IllegalStateException("vfx_original_source_particle_consumer_not_bound");
            }
            SolumVfxSourceRendererOrder.Profile rendererOrder=sourcePool!=null && preparedMaterialProvider!=null
                ?preparedMaterialProvider.sourceRendererOrder(layer):null;
            boolean sourceTranslucent=layer.material.blendMode==SolumVfxSystem.BlendMode.ALPHA
                || layer.material.blendMode==SolumVfxSystem.BlendMode.ADDITIVE;
            if(rendererOrder!=null && rendererOrder.visibility==null
                    && !SolumVfxSourceRendererOrder.needsSort(rendererOrder,sourceTranslucent))rendererOrder=null;
            int orderedCount=rendererOrder==null?samples:SolumVfxSourceRendererOrder.prepare(rendererOrder,sourceTranslucent,
                birthStates,particleClockAlive,clockBase+layerClockOffset,samples,pose,sourceLocalSpace(layer),
                frame.cameraX,frame.cameraY,frame.cameraZ,frame.cameraForwardX,frame.cameraForwardY,frame.cameraForwardZ,
                sourceRendererOrderScratch);
            for (int ordinal = 0; ordinal < orderedCount; ordinal++) {
                int particle=rendererOrder==null?ordinal:SolumVfxSourceRendererOrder.particle(sourceRendererOrderScratch[ordinal]);
                int sourceClockIndex = clockBase + layerClockOffset + particle;
                if (sourceInactive && !particleClockInitialized[sourceClockIndex]) continue;
                selectedBirth=null;
                // A source pool has already selected one current particle.
                // Rendering the whole authored budget again duplicates every
                // recorded/live source row and breaks the admitted capacity.
                selectedParticle = sourcePool!=null || continuous || phasedBurst || instantBurst ? particle : -1;
                float particleAge = layerAge;
                float particleT = t;
                float particleGeneration = 0.0f;
                if(sourcePool!=null) {
                    if(!sourcePool.alive(particle))continue;
                    selectedBirth=birthStates[sourceClockIndex];
                    particleAge=selectedBirth.get(SolumVfxBirthProgram.Field.AGE,0);
                    particleT=selectedBirth.get(SolumVfxBirthProgram.Field.NORMALIZED_AGE,0);
                } else if (combinedEmission && particle < burstSamples) {
                    // The burst owns separate particle slots. Its first positive
                    // emitter-age interval is already enforced above.
                    particleAge = layerAge;
                } else if (continuous) {
                    if (particlesPerSecond > 0.0f) {
                        int rateParticle = combinedEmission ? particle - burstSamples : particle;
                        int rateSlots = combinedEmission ? samples - burstSamples : samples;
                        // The selected UE SpawnRate graph carries a remainder:
                        // its first particle needs one full 1/rate interval.
                        // Keep the old authored continuous path unchanged.
                        float firstSpawn = (combinedEmission || clockPolicy != -1 ? rateParticle + 1
                            : rateParticle) / particlesPerSecond;
                        if (layerAge < firstSpawn) continue;
                        float slotPeriod = rateSlots / particlesPerSecond;
                        if (sourceInactive) {
                            float generation = particleClockGeneration[sourceClockIndex];
                            particleGeneration = generation;
                            particleAge = layerAge - (firstSpawn + generation * slotPeriod);
                        } else if (Float.isFinite(actorEmissionStopSeconds)) {
                            float allowedLayerAge = Math.min(layerAge,
                                actorEmissionStopSeconds - startedAt - layerDelay - 0.00001f);
                            if (allowedLayerAge < firstSpawn) continue;
                            float generation = (float)Math.floor(
                                (allowedLayerAge - firstSpawn) / slotPeriod);
                            particleGeneration = generation;
                            float birthLayerAge = firstSpawn + generation * slotPeriod;
                            particleAge = layerAge - birthLayerAge;
                        } else if (combinedEmission || clockPolicy != -1) {
                            float generation = (float)Math.floor(
                                (layerAge - firstSpawn) / slotPeriod);
                            particleGeneration = generation;
                            float birthLayerAge = firstSpawn + generation * slotPeriod;
                            particleAge = layerAge - birthLayerAge;
                        } else {
                            // Preserve the established hot path for all non-imported effects.
                            particleAge = (layerAge - firstSpawn) % slotPeriod;
                        }
                        if (particleAge < 0.0f || (clockPolicy == -1 && particleAge > lifetime))
                            continue;
                        particleT = clamp(particleAge / lifetime, 0.0f, 1.0f);
                    } else {
                        if (Float.isFinite(actorEmissionStopSeconds)) continue;
                        particleT = fract(layerAge / lifetime + particle / (float)samples);
                        particleAge = particleT * lifetime;
                    }
                } else if (phasedBurst) {
                    int seed = (int)(activeEvent ^ (activeEvent >>> 32))
                        ^ layer.id.hashCode() ^ particle * 0x45d9f3b;
                    float order = (particle + 0.20f + 0.60f * hash01(seed)) / samples;
                    particleAge = layerAge - lifetime * emissionPhase * order;
                    if (particleAge < 0.0f || particleAge > lifetime) continue;
                    particleT = clamp(particleAge / lifetime, 0.0f, 1.0f);
                }
                float particleOriginX = originX;
                float particleOriginY = originY;
                float particleOriginZ = originZ;
                if (actorStartPose != null && layer.space == SolumVfxSystem.Space.WORLD
                        && !collisionLayer) {
                    float birthAge = Math.max(0.0f, age - particleAge);
                    particleOriginX += directionX * actorSpeedMetersPerSecond * birthAge;
                    particleOriginY += directionY * actorSpeedMetersPerSecond * birthAge;
                    particleOriginZ += directionZ * actorSpeedMetersPerSecond * birthAge;
                }
                if(sourcePool!=null && !sourceLocalSpace(layer)) {
                    particleOriginX=selectedBirth.get(SolumVfxBirthProgram.Field.POSITION,1)*.01f;
                    particleOriginY=selectedBirth.get(SolumVfxBirthProgram.Field.POSITION,2)*.01f;
                    particleOriginZ=-selectedBirth.get(SolumVfxBirthProgram.Field.POSITION,0)*.01f;
                }
                if (sourcePool==null && clockPolicy != -1) {
                    int birthSeed = (int)(activeEvent ^ (activeEvent >>> 32))
                        ^ layer.id.hashCode() ^ particle * 0x45d9f3b;
                    float particleLifetime = sampleParameter(
                        layer.lifetime, 0.0f, eventValue, impactY, 0.0f, birthSeed);
                    int clockIndex = clockBase + layerClockOffset + particle;
                    boolean newBirth=!particleClockInitialized[clockIndex]
                        || particleClockGeneration[clockIndex]!=particleGeneration;
                    if(layer.birthProgram!=null) {
                        selectedBirth=birthStates[clockIndex];
                        if(newBirth) {
                            birthContext.available=false;
                            birthContext.currentComponentNativeEntity=0;
                            birthContext.ownerMatricesAvailable=false;
                            birthContext.currentParticleState=null;birthContext.initialParticleState=null;
                            birthContext.currentStepDeltaSeconds=Float.NaN;birthContext.currentCurveResolver=null;
                            birthContextProvider.prepare(layer.birthProgram,frame.frameId,layerIndex,particle,particleGeneration,
                                Math.max(0.0f,age-particleAge),particleOriginX,particleOriginY,
                                particleOriginZ,birthContext);
                            layer.birthProgram.execute(birthContext,birthWorkspace,selectedBirth);
                            birthProgramsExecuted++;
                        }
                        if(layer.updateProgram!=null && (newBirth || sourceUpdateFrames[clockIndex]!=frame.frameId)) {
                            SolumVfxBirthProgram.State initial=initialBirthStates[clockIndex];
                            if(newBirth)initial.copyFrom(selectedBirth);
                            birthContext.available=false;birthContext.ownerMatricesAvailable=false;
                            birthContext.currentComponentNativeEntity=0;
                            birthContext.currentStepDeltaSeconds=Float.NaN;birthContext.currentCurveResolver=null;
                            birthContext.currentParticleState=selectedBirth;birthContext.initialParticleState=initial;
                            birthContextProvider.prepareUpdate(layer.updateProgram,frame.frameId,layerIndex,particle,
                                particleGeneration,newBirth,simulationDeltaSeconds,selectedBirth,initial,birthContext);
                            if(birthContext.currentParticleState!=selectedBirth || birthContext.initialParticleState!=initial)
                                throw new IllegalStateException("vfx_source_update_particle_owner_mismatch");
                            layer.updateProgram.execute(birthContext,birthWorkspace,selectedBirth);
                            sourceUpdateFrames[clockIndex]=frame.frameId;sourceUpdateProgramsExecuted++;
                        }
                        particleLifetime=selectedBirth.get(SolumVfxBirthProgram.Field.LIFETIME,0);
                        if(!layer.birthProgram.localSpace) {
                            particleOriginX=selectedBirth.get(SolumVfxBirthProgram.Field.POSITION,1)*.01f;
                            particleOriginY=selectedBirth.get(SolumVfxBirthProgram.Field.POSITION,2)*.01f;
                            particleOriginZ=-selectedBirth.get(SolumVfxBirthProgram.Field.POSITION,0)*.01f;
                        }
                    }
                    if (!particleClockInitialized[clockIndex]
                            || particleClockGeneration[clockIndex] != particleGeneration) {
                        particleClockInitialized[clockIndex] = true;
                        particleClockAlive[clockIndex] = true;
                        particleClockGeneration[clockIndex] = particleGeneration;
                        sourceClockBirths++;
                    }
                    if(layer.updateProgram!=null) {
                        particleClockAlive[clockIndex]=selectedBirth.get(SolumVfxBirthProgram.Field.ALIVE,0)!=0;
                        if(!particleClockAlive[clockIndex])continue;
                        particleAge=selectedBirth.get(SolumVfxBirthProgram.Field.AGE,0);
                        particleT=selectedBirth.get(SolumVfxBirthProgram.Field.NORMALIZED_AGE,0);
                    } else {
                    float delta = simulationDeltaSeconds;
                    float clockAge = SolumVfxParticleClock.advanceAge(
                        0.0f, particleAge, particleLifetime, clockPolicy, false);
                    particleClockAlive[clockIndex] = SolumVfxParticleClock.alive(
                        clockAge, particleLifetime, clockPolicy, false,
                        particleClockAlive[clockIndex], SolumVfxParticleClock.firstUpdate(
                            Math.max(0.0f, particleAge - delta), delta));
                    if (!particleClockAlive[clockIndex]) continue;
                    particleT = SolumVfxParticleClock.normalizedAge(
                        clockAge, particleLifetime, clockPolicy);
                    }
                    // Motion and world-space birth positions keep unwrapped particleAge.
                } else if (instantBurst) {
                    int birthSeed = (int)(activeEvent ^ (activeEvent >>> 32))
                        ^ layer.id.hashCode() ^ particle * 0x45d9f3b;
                    float particleLifetime = Math.max(0.000001f, sampleParameter(
                        layer.lifetime, 0.0f, eventValue, impactY, 0.0f, birthSeed));
                    if (particleAge >= particleLifetime) continue;
                    particleT = clamp(particleAge / particleLifetime, 0.0f, 1.0f);
                }
                if (age - particleAge >= actorEmissionStopSeconds - 0.00001f) continue;
                currentGeometryFrame=frame.frameId;
                int sourceQuadStart=out.position();
                renderLayer(out, layer, layerPlan, layerStateOffset, layerIndex,
                    particleT, particleAge, eventValue,
                    particleOriginX, particleOriginY, particleOriginZ,
                    movingX, movingY, movingZ,
                    rightX, rightY, rightZ, upX, upY, upZ, pose,
                    collisionLayer || layer.space == SolumVfxSystem.Space.EVENT, recipe);
                if(sourceIndexedMaterialStream && layer.renderer==SolumVfxSystem.RendererType.SPRITE
                        && out.position()!=sourceQuadStart) {
                    if(out.position()-sourceQuadStart!=4*FLOATS_PER_VERTEX || activeIndexedBatch==null)
                        throw new IllegalStateException("vfx_source_sprite_current_quad_shape_invalid");
                    prepareSourceMaterialValues(layer,false);
                    if(activeIndexedBatch.appendCurrentSourceQuad(out,sourceQuadStart,sourceMaterialValues)<0)
                        throw new IllegalStateException("vfx_source_sprite_indexed_capacity_exhausted");
                    out.position(sourceQuadStart); // No old quad upload/span or duplicate draw.
                }
            }
            if (activeTubeSides != 0) flushLinkedTube(out, activeTubeSides);
            if(sourceRibbons[layerIndex]!=null && sourceRibbons[layerIndex].count>1) {
                for(int i=0;i<3;i++)sourceRibbonViewInputs[i]=Float.NaN;
                preparedMaterialProvider.publishSourceRibbonViewInputs(layer,frame,sourceRibbonViewInputs);
                if(sourceRibbonViewInputs[2]!=0 && sourceRibbonViewInputs[2]!=1)
                    throw new IllegalStateException("vfx_source_ribbon_program_uv_flip_input_invalid");
                ribbonQuads+=sourceRibbons[layerIndex].emit(activeIndexedBatch,pose,sourceLocalSpace(layer),
                    frame.cameraX,frame.cameraY,frame.cameraZ,sourceRibbonViewInputs[0],sourceRibbonViewInputs[1],
                    sourceRibbonViewInputs[2]==1);
            }
            activeTubeSides = 0;
            selectedParticle = -1;
            int written = out.position() / (VERTICES_PER_QUAD * FLOATS_PER_VERTEX) - firstQuad;
            int indexedWritten = activeIndexedBatch == null
                ? 0 : activeIndexedBatch.indexCount() - firstIndexed;
            if (CONTRACT_TRACE) executedLayerQuads[layerIndex] = written
                + authoredIndexedQuads-firstAuthoredIndexedQuad
                + indexedMeshInstances - firstIndexedInstance
                + (sourceIndexedMaterialStream && layer.renderer==SolumVfxSystem.RendererType.SPRITE
                    ? spriteQuads-firstSourceSprite:0)
                + (sourceRibbons[layerIndex]!=null?ribbonQuads-firstSourceRibbon:0);
            if (written > 0) recordSpan(firstQuad, written,
                compiledLayerBindings[layerIndex]);
            if (indexedWritten > 0) recordIndexedSpan(firstIndexed, indexedWritten,
                compiledLayerBindings[layerIndex]);
        }
    }

    /**
     * Advance authored timeline markers before the collision query. The normal build advances
     * the same idempotent state again after a hit so ON_COLLISION children can start in the hit
     * frame. This keeps trajectory authority generic and event-driven.
     */
    private void prepareEventExecution(
            SolumVfxFrameContext frame, SolumVfxCompiledRecipe compiled,
            SolumVfxRecipe recipe, float eventValue) {
        SolumVfxSystem system = compiled.system;
        parameterFrame = frame;
        currentEventEnergy = eventValue;
        for (int i = 0; i < system.layers.length; i++)
            layerLifetimes[i] = layerLifetimeBound(system.layers[i], i, eventValue);
        boolean directChannelSignal = !sharedMode && system.eventChannelId != null
            && !"none".equals(system.eventChannelId);
        currentExecution.advance(system, age, hitAge, sharedMode || directChannelSignal,
            recipe.speed * currentExecution.motionAge(age), layerLifetimes, eventValue);
    }

    /** Selected element for continuous or phased authoring; -1 renders the whole layer. */
    private int selectedParticle = -1;

    private static boolean hasContinuousEmission(SolumVfxSystem.Layer layer) {
        for (SolumVfxSystem.Module module : layer.modules)
            if (module.enabled
                    && (module.type == SolumVfxSystem.ModuleType.CONTINUOUS_EMISSION
                        || module.type == SolumVfxSystem.ModuleType.SPAWN_RATE))
                return true;
        return false;
    }

    private static boolean hasInstantBurst(SolumVfxSystem.Layer layer) {
        for (SolumVfxSystem.Module module : layer.modules)
            if (module.enabled && module.type == SolumVfxSystem.ModuleType.INSTANT_BURST)
                return true;
        return false;
    }

    private static int instantBurstCount(SolumVfxSystem.Layer layer) {
        int count = 0;
        for (SolumVfxSystem.Module module : layer.modules) {
            if (!module.enabled || module.type != SolumVfxSystem.ModuleType.INSTANT_BURST)
                continue;
            float value = module.value.a;
            if (module.value.kind != SolumVfxParameterSource.Kind.CONSTANT
                    || !Float.isFinite(value) || value < 1.0f || value != Math.floor(value)
                    || value > 128.0f || count != 0)
                throw new IllegalArgumentException("vfx_instant_burst_count_invalid");
            count = (int)value;
        }
        return count;
    }

    private static boolean hasSingleFixedSpawnRate(SolumVfxSystem.Layer layer) {
        int count = 0;
        for (SolumVfxSystem.Module module : layer.modules) {
            if (!module.enabled) continue;
            if (module.type == SolumVfxSystem.ModuleType.CONTINUOUS_EMISSION) return false;
            if (module.type == SolumVfxSystem.ModuleType.SPAWN_RATE) {
                if (module.value.kind != SolumVfxParameterSource.Kind.CONSTANT
                        || !Float.isFinite(module.value.a) || module.value.a <= 0.0f)
                    return false;
                count++;
            }
        }
        return count == 1;
    }

    private float layerLifetimeBound(SolumVfxSystem.Layer layer, int index,
                                    float eventValue) {
        // Niagara's birth-time lifetime is particle-owned. The layer is only a
        // capacity bound; do not use one random layer sample to kill all draws.
        if (hasInstantBurst(layer) && layer.lifetime != null
                && layer.lifetime.kind == SolumVfxParameterSource.Kind.RANDOM_RANGE)
            return Math.max(0.05f, layer.lifetime.b);
        return Math.max(0.05f, sampleParameter(layer.lifetime,
            0, eventValue, impactY, 0, index * 193));
    }

    private static float spawnRate(SolumVfxSystem.Layer layer) {
        for (SolumVfxSystem.Module module : layer.modules) {
            if (module.enabled && module.type == SolumVfxSystem.ModuleType.SPAWN_RATE) {
                return module.value.a;
            }
        }
        return 0.0f;
    }

    private void renderLayer(
            FloatBuffer out, SolumVfxSystem.Layer layer,
            SolumVfxExecutionPlan.LayerPlan layerPlan, int stateOffset, int layerIndex,
            float t, float layerAge, float eventValue,
            float ox, float oy, float oz, float movingX, float movingY, float movingZ,
            float rx, float ry, float rz, float ux, float uy, float uz,
            SolumVfxSpacePose spacePose, boolean impactPlane, SolumVfxRecipe recipe) {
        tangentX = tangentY = tangentZ = 0; tangentW = 1;
        materialParticleClock=authoredParticleClockLayers[layerIndex];
        materialParticleAge=layerAge;materialParticleNormalizedAge=t;
        int seedBase = (int)(activeEvent ^ (activeEvent >>> 32)) ^ layer.id.hashCode();
        if (selectedParticle >= 0) seedBase ^= selectedParticle * 0x45d9f3b;
        layerUvPhase = layerAge * sampleParameter(layer.material.uvScroll,
            t, eventValue, impactY, age, seedBase);
        layerFrameBlend = 0;
        if(selectedBirth!=null && preparedMaterialProvider!=null
                && preparedMaterialProvider.usesSourceSubImageContract(layer)) {
            float sub=SolumVfxSpriteFacing.value(selectedBirth,SolumVfxBirthProgram.Field.SUB_IMAGE_INDEX,0,
                preparedMaterialProvider.sourceSubImageBound(layer),0);
            if(!Float.isFinite(sub) || sub<0 || sub>1048575)
                throw new IllegalStateException("vfx_source_material_subimage_domain_unsupported");
            layerUvPhase=(float)Math.floor(sub);
            layerFrameBlend=preparedMaterialProvider.sourceSubImageBlend(layer)?sub-layerUvPhase:0;
        }
        layerDissolve = clamp(sampleParameter(layer.material.dissolve,
            t, eventValue, impactY, age, seedBase), 0, 1);
        layerEdgeSoftness = clamp(sampleParameter(layer.material.edgeSoftness,
            t, eventValue, impactY, age, seedBase), 0.01f, 0.8f);
        float radius = Math.max(0.0f, sampleParameter(layer.spawnRadius,
            t, eventValue, impactY, age, seedBase));
        float baseSize = Math.max(0.002f, sampleParameter(layer.size,
            t, eventValue, impactY, age, seedBase ^ 0x5a5a));
        if(selectedBirth!=null) baseSize=1.0f; // source Scale, applied once below
        float scale = moduleScalar(layer, SolumVfxSystem.ModuleType.SCALE_OVER_LIFETIME,
            1.0f, t, eventValue, seedBase);
        float opacityScale = moduleScalar(layer,
            SolumVfxSystem.ModuleType.OPACITY_OVER_LIFETIME,
            1.0f, t, eventValue, seedBase ^ 31);
        layer.material.color.sample(t, eventValue, colorScratch);
        if(selectedBirth!=null) for(int c=0;c<4;c++)
            colorScratch[c]=selectedBirth.get(SolumVfxBirthProgram.Field.COLOR,c);
        for (SolumVfxSystem.Module module : layer.modules) {
            if (!module.enabled || module.type != SolumVfxSystem.ModuleType.COLOR_OVER_LIFETIME)
                continue;
            // Niagara Color assigns current particle RGBA, it does not multiply
            // the birth color. Independent opacity modules run after this write.
            colorScratch[0] = sampleParameter(module.x, t, eventValue, impactY, layerAge, seedBase);
            colorScratch[1] = sampleParameter(module.y, t, eventValue, impactY, layerAge, seedBase);
            colorScratch[2] = sampleParameter(module.z, t, eventValue, impactY, layerAge, seedBase);
            colorScratch[3] = sampleParameter(module.value, t, eventValue, impactY, layerAge, seedBase);
            currentColorParticles++;
            break;
        }
        float emissive = Math.max(0.0f, sampleParameter(layer.material.emissive,
            t, eventValue, impactY, age, seedBase));
        float opacity = Math.max(0.0f, sampleParameter(layer.material.opacity,
            t, eventValue, impactY, age, seedBase ^ 7)) * opacityScale;
        float red = colorScratch[0];
        float green = colorScratch[1];
        float blue = colorScratch[2];
        float alpha = colorScratch[3] * opacity * emissive;
        float size = baseSize * Math.max(0.01f, scale) * constructionScale;
        switch (layer.renderer) {
            case LIGHT:
                float strength = recipe.lightIntensity * Math.max(0.0f, emissive)
                    * Math.max(0.0f, opacity);
                if (strength > lightStrength) {
                    lightRequested = strength > 0.01f;
                    lightStrength = strength;
                    lightX = ox; lightY = oy + 0.12f; lightZ = oz;
                }
                if (CONTRACT_TRACE) executedLayerLight[executingLayer] = strength;
                return;
            case RIBBON:
                if(sourceRibbons[executingLayer]!=null) {
                    if(selectedBirth==null)throw new IllegalStateException("vfx_source_ribbon_current_particle_missing");
                    prepareSourceMaterialValues(layer,false);
                    sourceRibbons[executingLayer].append(selectedBirth,sourceMaterialValues);
                    return; // Source-only owner; no old tube/beam/legacy quad.
                }
                if (activeTubeSides != 0) {
                    if(selectedBirth!=null) {
                        float width=selectedBirth.get(SolumVfxBirthProgram.Field.RIBBON_WIDTH,0)*.01f;
                        if(!(width>0 && width<=1000))
                            throw new IllegalStateException("vfx_birth_ribbon_width_range");
                        size*=width;
                    }
                    collectLinkedTubeParticle(layer, layerPlan, stateOffset, seedBase,
                        t, layerAge, ox, oy, oz, spacePose,
                        size, red, green, blue, alpha);
                    return;
                }
                if (layer.spawnShape == SolumVfxSystem.SpawnShape.RING
                        || layer.spawnShape == SolumVfxSystem.SpawnShape.DISC) {
                    addRing(out, layer.budget, ox, oy + 0.025f, oz,
                        radius * Math.max(0.05f, scale), size, red, green, blue, alpha, false,
                        impactPlane ? impactNormalX : spacePose.upX,
                        impactPlane ? impactNormalY : spacePose.upY,
                        impactPlane ? impactNormalZ : spacePose.upZ);
                } else {
                    addRibbonLine(out, layer, startX, startY, startZ,
                        movingX, movingY, movingZ, rx, ry, rz, size,
                        red, green, blue, alpha, layerAge, layerIndex);
                }
                return;
            case BEAM_LINE:
                addBeamLayer(out, layer, layerPlan, stateOffset,
                    seedBase, t, layerAge, ox, oy, oz,
                    radius, size, rx, ry, rz, ux, uy, uz, spacePose, red, green, blue, alpha);
                return;
            case MESH:
                if ((layer.spawnShape == SolumVfxSystem.SpawnShape.RING
                        || layer.spawnShape == SolumVfxSystem.SpawnShape.DISC)
                        && "procedural.mesh.ring".equals(layer.meshResourceId)) {
                    addRing(out, layer.budget, ox, oy + 0.026f, oz,
                        radius * Math.max(0.05f, scale), size, red, green, blue, alpha, true,
                        impactPlane ? impactNormalX : spacePose.upX,
                        impactPlane ? impactNormalY : spacePose.upY,
                        impactPlane ? impactNormalZ : spacePose.upZ);
                } else {
                    addMeshLayer(out, layer, layerPlan, stateOffset,layerIndex,
                        seedBase, t, layerAge, ox, oy, oz,
                        radius, size, rx, ry, rz, ux, uy, uz, spacePose,
                        red, green, blue, alpha);
                }
                return;
            case FLIPBOOK:
            case SPRITE:
                addSpriteLayer(out, layer, layerPlan, stateOffset,
                    seedBase, t, layerAge, ox, oy, oz,
                    radius, size, rx, ry, rz, ux, uy, uz, spacePose,
                    red, green, blue, alpha);
                return;
            case DECAL_HOOK:
                layerUvPhase = layerAge; // Actual contact age, not global renderer time.
                addPlanarDecal(out, ox, oy, oz, size, red, green, blue, alpha);
                return;
            case VOLUME_HOOK:
            default:
                return;
        }
    }

    /** Bounded mesh-decal projection, only on a receiver-certified continuous static plane.
     * Unknown/curved/skinned receivers draw no decal; other effect layers remain active. */
    private void addPlanarDecal(FloatBuffer out, float x, float y, float z, float size,
            float red, float green, float blue, float alpha) {
        float nx = impactNormalX, ny = impactNormalY, nz = impactNormalZ;
        float norm = (float)Math.sqrt(nx*nx+ny*ny+nz*nz);
        if (!Float.isFinite(norm) || norm < 0.001f || parameterFrame.sceneQuery == null) {
            decalStatus = "DECAL_REJECT_MISSING_RECEIVER"; return;
        }
        nx /= norm; ny /= norm; nz /= norm;
        if (!parameterFrame.sceneQuery.traceSegment(x+nx*0.1f,y+ny*0.1f,z+nz*0.1f,
                x-nx*0.1f,y-ny*0.1f,z-nz*0.1f,decalHit)) {
            decalStatus = "DECAL_REJECT_NO_RECEIVER_HIT"; return;
        }
        x=decalHit.positionX; y=decalHit.positionY; z=decalHit.positionZ;
        if (!parameterFrame.sceneQuery.supportsDecalPlane(x,y,z,nx,ny,nz,size*1.415f)) {
            decalStatus = "DECAL_REJECT_UNCERTIFIED_FOOTPRINT"; return;
        }
        // Quaternion rotating local +Z to receiver normal; its XY axes own decal UVs.
        tangentX = -ny; tangentY = nx; tangentZ = 0; tangentW = 1+nz;
        float qn = (float)Math.sqrt(tangentX*tangentX+tangentY*tangentY+tangentW*tangentW);
        if (qn < 0.001f) { tangentX=1; tangentY=0; tangentW=0.00001f; }
        else { tangentX/=qn; tangentY/=qn; tangentW/=qn; }
        float rx=1-2*tangentY*tangentY, ry=2*tangentX*tangentY, rz=-2*tangentY*tangentW;
        float ux=2*tangentX*tangentY, uy=1-2*tangentX*tangentX, uz=2*tangentX*tangentW;
        addBillboard(out,x+nx*0.003f,y+ny*0.003f,z+nz*0.003f,
            rx,ry,rz,ux,uy,uz,size,0,0,1,1,red,green,blue,alpha);
        decalStatus = "DECAL_PLANAR_LIT_EXECUTED";
    }

    private void addSourceSprite(FloatBuffer out,SolumVfxSystem.Layer layer,
            SolumVfxSpriteFacing.Profile profile,float x,float y,float z,
            float rx,float ry,float rz,float ux,float uy,float uz,
            SolumVfxSpacePose spacePose,float red,float green,float blue,float alpha) {
        if(parameterFrame==null || parameterFrame.worldValues==null)
            throw new IllegalStateException("vfx_source_sprite_current_view_required");
        boolean local=sourceLocalSpace(layer);
        if(local) {
            if(spacePose==null||!spacePose.isLive())
                throw new IllegalStateException("vfx_source_sprite_local_pose_unavailable");
            // The layer origin already owns component translation. Apply source
            // position once using its scale+rotation, never mutate recorded State.
            pointScratch[0]=selectedBirth.get(SolumVfxBirthProgram.Field.POSITION,1)*.01f;
            pointScratch[1]=selectedBirth.get(SolumVfxBirthProgram.Field.POSITION,2)*.01f;
            pointScratch[2]=-selectedBirth.get(SolumVfxBirthProgram.Field.POSITION,0)*.01f;
            spacePose.transformSourceVector(pointScratch[0],pointScratch[1],pointScratch[2],pointScratch);
            x+=pointScratch[0];y+=pointScratch[1];z+=pointScratch[2];
        }
        // Actual rolled camera basis, not the legacy world-up approximation.
        ux=parameterFrame.worldValues.resolve("Engine.CameraUp.X",Float.NaN);
        uy=parameterFrame.worldValues.resolve("Engine.CameraUp.Y",Float.NaN);
        uz=parameterFrame.worldValues.resolve("Engine.CameraUp.Z",Float.NaN);
        float fx=parameterFrame.cameraForwardX,fy=parameterFrame.cameraForwardY,fz=parameterFrame.cameraForwardZ;
        rx=fy*uz-fz*uy;ry=fz*ux-fx*uz;rz=fx*uy-fy*ux;
        float length=(float)Math.sqrt(rx*rx+ry*ry+rz*rz);
        if(!Float.isFinite(length) || length<1e-6f)
            throw new IllegalStateException("vfx_source_sprite_current_camera_basis_required");
        rx/=length;ry/=length;rz/=length;
        float dx=parameterFrame.cameraX-x,dy=parameterFrame.cameraY-y,dz=parameterFrame.cameraZ-z;
        SolumVfxSpriteFacing.tangents(profile,selectedBirth,rx,ry,rz,ux,uy,uz,dx,dy,dz,
            local?spacePose:null,spriteBasisScratch);
        float width=selectedBirth.spriteHalfExtentMeters(0),height=selectedBirth.spriteHalfExtentMeters(1);
        if(profile.pixelCoverage) {
            float inverseWidth=parameterFrame.worldValues.resolve("Engine.View.InvWidth",Float.NaN);
            float tanHalfFov=parameterFrame.worldValues.resolve("Engine.View.TanHalfHorizontalFov",Float.NaN);
            if(!Float.isFinite(inverseWidth) || inverseWidth<=0 || !Float.isFinite(tanHalfFov) || tanHalfFov<=0)
                throw new IllegalStateException("vfx_source_sprite_current_view_pixel_coverage_inputs_required");
            float depth=-dx*fx-dy*fy-dz*fz,half=Math.max(width,height);
            if(half>0) {
                float pixel=Math.max(inverseWidth*tanHalfFov*depth*2,half);
                float ratio=pixel/half;
                float coverage=clamp(half*2/pixel,0,1);coverage*=coverage;
                width*=ratio;height*=ratio;
                red*=coverage;green*=coverage;blue*=coverage;
                if(layer.material.blendMode==SolumVfxSystem.BlendMode.ADDITIVE)alpha*=coverage;
            }
        }
        float offset=SolumVfxSpriteFacing.value(selectedBirth,SolumVfxBirthProgram.Field.CAMERA_OFFSET,
            0,profile.cameraOffsetBound,0)*.01f;
        length=(float)Math.sqrt(dx*dx+dy*dy+dz*dz);
        if(length>0){x+=dx/length*offset;y+=dy/length*offset;z+=dz/length*offset;}
        float sub=SolumVfxSpriteFacing.value(selectedBirth,SolumVfxBirthProgram.Field.SUB_IMAGE_INDEX,
            0,profile.subImageBound,0);
        if(sub<0 || sub>1048575 || !Float.isFinite(sub))
            throw new IllegalStateException("vfx_source_sprite_subimage_domain_unsupported");
        int index=(int)Math.floor(sub);
        layerUvPhase=index;
        layerFrameBlend=profile.blend?sub-index:0;
        float su=SolumVfxSpriteFacing.value(selectedBirth,SolumVfxBirthProgram.Field.UV_SCALE,0,profile.uvScaleBound,1);
        float sv=SolumVfxSpriteFacing.value(selectedBirth,SolumVfxBirthProgram.Field.UV_SCALE,1,profile.uvScaleBound,1);
        if(su==0 || sv==0)
            throw new IllegalStateException("vfx_source_sprite_zero_uvscale_tangent_basis_unsupported");
        float sizeX=selectedBirth.get(SolumVfxBirthProgram.Field.SPRITE_SIZE,0);
        float sizeY=selectedBirth.get(SolumVfxBirthProgram.Field.SPRITE_SIZE,1);
        float u0=SolumVfxSpriteFacing.textureCoordinate(0,index%profile.columns,profile.columns,su,sizeX);
        float u1=SolumVfxSpriteFacing.textureCoordinate(1,index%profile.columns,profile.columns,su,sizeX);
        float v0=SolumVfxSpriteFacing.textureCoordinate(0,index/profile.columns,profile.rows,sv,sizeY);
        float v1=SolumVfxSpriteFacing.textureCoordinate(1,index/profile.columns,profile.rows,sv,sizeY);
        if(CONTRACT_TRACE)executedAtlasFrame[executingLayer]=index;
        SolumVfxSpriteFacing.pivotShift(profile,width,height,spriteBasisScratch,pointScratch);
        x+=pointScratch[0];y+=pointScratch[1];z+=pointScratch[2];
        // addBillboard's own Up is -UE TangentUp: its V=1 lower corners
        // remain source V=1, its normal is C*UE cross, winding stays front-facing.
        // Prepared sprite shaders therefore use uvFlipV=0 (meshes retain 1).
        addBillboard(out,x,y,z,spriteBasisScratch[0],spriteBasisScratch[1],spriteBasisScratch[2],
            -spriteBasisScratch[3],-spriteBasisScratch[4],-spriteBasisScratch[5],
            width,height,u0,v0,u1,v1,red,green,blue,alpha,su<0?-1:1,sv<0?-1:1);
    }

    /** Sample at the actual geometry particle, including legacy grouped emitters.
     * Does not change their geometry seeds, lifetime, or selectedParticle owner. */
    private void sampleAuthoredDynamic(int layerIndex,float t,float particleAge,int seed) {
        SolumVfxSystem.Module module=authoredDynamicModules[layerIndex];
        authoredDynamicValues[0]=module==null?0:sampleParameter(module.x,t,currentEventEnergy,impactY,particleAge,seed);
        authoredDynamicValues[1]=module==null?0:sampleParameter(module.y,t,currentEventEnergy,impactY,particleAge,seed);
        authoredDynamicValues[2]=module==null?0:sampleParameter(module.z,t,currentEventEnergy,impactY,particleAge,seed);
        authoredDynamicValues[3]=module==null?0:sampleParameter(module.value,t,currentEventEnergy,impactY,particleAge,seed);
    }

    private void appendAuthoredSpriteParticle(FloatBuffer out,int first,float t,float particleAge,int seed) {
        if(!authoredDynamicLayers[executingLayer] || out.position()==first)return;
        int floats=out.position()-first,count=floats/(4*FLOATS_PER_VERTEX);
        if(count<1 || floats!=count*4*FLOATS_PER_VERTEX || activeIndexedBatch==null)
            throw new IllegalStateException("OWNER=SolumFilamentHeroVfxPresenter REASON_CODE=AUTHORED_DYNAMIC_QUAD_SHAPE INPUT_STATE=particle_staging EXPECTED=complete_quads ACTUAL=invalid ACTION_TAKEN=reject");
        sampleAuthoredDynamic(executingLayer,t,particleAge,seed);
        if(activeIndexedBatch.appendCurrentDynamicQuads(out,first,count,
                authoredDynamicValues[0],authoredDynamicValues[1],authoredDynamicValues[2],authoredDynamicValues[3])<0)
            throw new IllegalStateException("OWNER=SolumFilamentHeroVfxPresenter REASON_CODE=AUTHORED_DYNAMIC_CAPACITY INPUT_STATE=particle_staging EXPECTED=whole_particle_capacity ACTUAL=exhausted ACTION_TAKEN=reject_without_partial_append");
        authoredIndexedQuads+=count;
        out.position(first); // Exclusive indexed span; no duplicate old quad draw.
    }

    private void addSpriteLayer(
            FloatBuffer out, SolumVfxSystem.Layer layer,
            SolumVfxExecutionPlan.LayerPlan layerPlan, int stateOffset, int seedBase,
            float t, float layerAge, float ox, float oy, float oz,
            float radius, float size,
            float rx, float ry, float rz, float ux, float uy, float uz,
            SolumVfxSpacePose spacePose, float red, float green, float blue, float alpha) {
        if(selectedBirth!=null && preparedMaterialProvider!=null) {
            SolumVfxSpriteFacing.Profile profile=preparedMaterialProvider.sourceSpriteProfile(layer);
            if(profile!=null) {
                addSourceSprite(out,layer,profile,ox,oy,oz,rx,ry,rz,ux,uy,uz,spacePose,red,green,blue,alpha);
                return; // Exact source geometry replaces, never adds to legacy cards.
            }
        }
        int count = Math.max(1, layer.budget);
        int columns = Math.max(1, layer.material.flipbookColumns);
        for (SolumVfxSystem.Module module : layer.modules) {
            if (!module.enabled || module.type != SolumVfxSystem.ModuleType.ALIGN_TO_SURFACE) continue;
            float nl = (float)Math.sqrt(impactNormalX * impactNormalX
                + impactNormalY * impactNormalY + impactNormalZ * impactNormalZ);
            if (nl < 0.0001f) return; // Cannot prove a surface plane: no fake ground card.
            float nx = impactNormalX / nl, ny = impactNormalY / nl, nz = impactNormalZ / nl;
            rx = Math.abs(nx) < 0.9f ? 1 - nx * nx : -ny * nx;
            ry = Math.abs(nx) < 0.9f ? -nx * ny : 1 - ny * ny;
            rz = Math.abs(nx) < 0.9f ? -nx * nz : -ny * nz;
            float rl = (float)Math.sqrt(rx * rx + ry * ry + rz * rz);
            rx /= rl; ry /= rl; rz /= rl;
            ux = ry * nz - rz * ny; uy = rz * nx - rx * nz; uz = rx * ny - ry * nx;
            float surfaceOffset = moduleScalar(layer,
                SolumVfxSystem.ModuleType.SURFACE_OFFSET, 0.015f,
                t, currentEventEnergy, seedBase ^ 0x2a77);
            surfaceOffset = clamp(surfaceOffset, 0.002f, 0.25f);
            ox += nx * surfaceOffset; oy += ny * surfaceOffset; oz += nz * surfaceOffset;
        }
        int rows = Math.max(1, layer.material.flipbookRows);
        int frameCount = columns * rows;
        SolumVfxSystem.Module sourceSpriteSize = null;
        for (SolumVfxSystem.Module module : layer.modules) {
            if (module.enabled && (module.type == SolumVfxSystem.ModuleType.SPRITE_SIZE_RANGE
                    || module.type == SolumVfxSystem.ModuleType.SPRITE_SIZE_RECT_RANGE)) {
                if (sourceSpriteSize != null)
                    throw new IllegalStateException("vfx_sprite_size_range_ambiguous");
                sourceSpriteSize = module;
            }
        }
        float sourceMinHalfWidth = 0.0f, sourceMaxHalfWidth = 0.0f;
        float sourceMinHalfHeight = 0.0f, sourceMaxHalfHeight = 0.0f;
        if (sourceSpriteSize != null) {
            sourceMinHalfWidth = 0.5f * sampleParameter(sourceSpriteSize.x,
                t, currentEventEnergy, impactY, age, seedBase ^ 0x3341);
            sourceMaxHalfWidth = 0.5f * sampleParameter(sourceSpriteSize.y,
                t, currentEventEnergy, impactY, age, seedBase ^ 0x3342);
            if (sourceSpriteSize.type == SolumVfxSystem.ModuleType.SPRITE_SIZE_RECT_RANGE) {
                sourceMinHalfHeight = 0.5f * sampleParameter(sourceSpriteSize.z,
                    t, currentEventEnergy, impactY, age, seedBase ^ 0x3343);
                sourceMaxHalfHeight = 0.5f * sampleParameter(sourceSpriteSize.value,
                    t, currentEventEnergy, impactY, age, seedBase ^ 0x3344);
            } else {
                sourceMinHalfHeight = sourceMinHalfWidth;
                sourceMaxHalfHeight = sourceMaxHalfWidth;
            }
            if (!(Float.isFinite(sourceMinHalfWidth) && Float.isFinite(sourceMaxHalfWidth)
                    && Float.isFinite(sourceMinHalfHeight) && Float.isFinite(sourceMaxHalfHeight)
                    && sourceMinHalfWidth > 0.0f && sourceMinHalfHeight > 0.0f
                    && sourceMinHalfWidth <= sourceMaxHalfWidth && sourceMaxHalfWidth <= 500.0f
                    && sourceMinHalfHeight <= sourceMaxHalfHeight && sourceMaxHalfHeight <= 500.0f))
                throw new IllegalStateException("vfx_sprite_size_range_invalid");
        }
        float widthScale = 1.0f;
        float heightScale = 1.0f;
        for (SolumVfxSystem.Module module : layer.modules) {
            if (!module.enabled
                    || module.type != SolumVfxSystem.ModuleType.AXIS_SCALE_OVER_LIFETIME) continue;
            widthScale = Math.max(0.05f, sampleParameter(
                module.x, t, currentEventEnergy, impactY, age, seedBase ^ 0x18a7));
            heightScale = Math.max(0.05f, sampleParameter(
                module.y, t, currentEventEnergy, impactY, age, seedBase ^ 0x5ce1));
            break;
        }
        float animationCycles = moduleScalar(layer,
            SolumVfxSystem.ModuleType.UV_ANIMATION, 0.0f,
            t, currentEventEnergy, seedBase ^ 0x51f2);
        float pivot = moduleScalar(layer, SolumVfxSystem.ModuleType.SPRITE_PIVOT,
            0.0f, t, currentEventEnergy, seedBase);
        boolean crossPlaneVolume = moduleScalar(layer,
            SolumVfxSystem.ModuleType.CROSS_PLANE_VOLUME,
            0.0f, t, currentEventEnergy, seedBase ^ 0x3c6e) > 0.5f;
        float receiverLift = moduleScalar(layer,
            SolumVfxSystem.ModuleType.RECEIVER_HEMISPHERE,
            -1.0f, t, currentEventEnergy, seedBase ^ 0x6b53);
        boolean receiverHemisphere = receiverLift >= 0.0f;
        float receiverNx = 0, receiverNy = 1, receiverNz = 0;
        float receiverTx = 1, receiverTy = 0, receiverTz = 0;
        float receiverBx = 0, receiverBy = 0, receiverBz = 1;
        if (receiverHemisphere) {
            float nl = (float)Math.sqrt(impactNormalX*impactNormalX
                + impactNormalY*impactNormalY + impactNormalZ*impactNormalZ);
            if (nl < 0.0001f) return;
            receiverNx=impactNormalX/nl; receiverNy=impactNormalY/nl; receiverNz=impactNormalZ/nl;
            float ax=Math.abs(receiverNy)<0.92f?0.0f:1.0f;
            float ay=Math.abs(receiverNy)<0.92f?1.0f:0.0f;
            receiverTx=ay*receiverNz-receiverNy*0.0f;
            receiverTy=receiverNx*0.0f-ax*receiverNz;
            receiverTz=ax*receiverNy-ay*receiverNx;
            float tl=(float)Math.sqrt(receiverTx*receiverTx+receiverTy*receiverTy+receiverTz*receiverTz);
            receiverTx/=tl; receiverTy/=tl; receiverTz/=tl;
            receiverBx=receiverNy*receiverTz-receiverNz*receiverTy;
            receiverBy=receiverNz*receiverTx-receiverNx*receiverTz;
            receiverBz=receiverNx*receiverTy-receiverNy*receiverTx;
        }
        int firstParticle = selectedParticle >= 0 ? selectedParticle : 0;
        int endParticle = selectedParticle >= 0 ? selectedParticle + 1 : count;
        for (int index = firstParticle; index < endParticle; index++) {
            float particleT = t;
            if (layer.material.atlasPlayback == SolumVfxSystem.AtlasPlayback.ANIMATED
                    && Math.abs(animationCycles) > 0.0001f) {
                // Niagara/Effekseer-style per-particle flipbook phase. This is still an
                // analytic stateless source: no object allocation and no second runtime.
                // A burst atlas is not a seamless loop. Play once per particle, and
                // recycle only through its invisible lifetime boundary. Random phase
                // + fract previously jumped from dying wisps to a newborn blob mid-life.
                particleT = clamp(t * Math.abs(animationCycles), 0.0f, 1.0f);
            }
            float framePosition = layer.material.atlasPlayback == SolumVfxSystem.AtlasPlayback.ANIMATED
                ? particleT * Math.max(0, frameCount - 1) : 0;
            boolean sourceAtlas=selectedBirth!=null;
            if(sourceAtlas)framePosition=selectedBirth.spriteSubImageIndex();
            int frameIndex = sourceAtlas ? (int)Math.floor(framePosition)
                : Math.min(frameCount - 1, (int)framePosition);
            if (CONTRACT_TRACE) executedAtlasFrame[executingLayer] = frameIndex;
            layerFrameBlend = layer.material.atlasPlayback == SolumVfxSystem.AtlasPlayback.ANIMATED
                ? framePosition - frameIndex : 0;
            float u0 = (frameIndex % columns) / (float)columns;
            float v0 = (frameIndex / columns) / (float)rows;
            // Keep the last vertex inside the selected cell: shader floor(uv * grid)
            // otherwise classifies its exact upper boundary as the neighboring frame.
            float u1 = u0 + 0.999f / columns;
            float v1 = v0 + 0.999f / rows;
            // Smoke atlas cells are shape variants, not consecutive animation frames.
            // Keep identity for the particle lifetime; evolve its UV detail and authored roll.
            if (!sourceAtlas && layer.material.atlasPlayback == SolumVfxSystem.AtlasPlayback.VARIANT) {
                layerFrameBlend = 0;
                int variant = Math.min(frameCount - 1,
                    (int)(hash01(seedBase + index * 571) * frameCount));
                u0 = (variant % columns) / (float)columns;
                v0 = (variant / columns) / (float)rows;
                u1 = u0 + 0.999f / columns;
                v1 = v0 + 0.999f / rows;
            }
            if(selectedBirth!=null) {
                // Flip inside the selected atlas cell, never into its neighbour.
                if(selectedBirth.spriteFlip(0)) { float swap=u0;u0=u1;u1=swap; }
                if(selectedBirth.spriteFlip(1)) { float swap=v0;v0=v1;v1=swap; }
            }
            float planeRx = rx, planeRy = ry, planeRz = rz;
            float planeUx = ux, planeUy = uy, planeUz = uz;
            if (crossPlaneVolume) {
                // Stable canonical-space tri-planar cards. Additive/soft materials make a
                // compact volume while preserving one layer, one material and bounded work.
                switch (index % 3) {
                    case 0:
                        planeRx = spacePose.rightX; planeRy = spacePose.rightY;
                        planeRz = spacePose.rightZ;
                        planeUx = spacePose.upX; planeUy = spacePose.upY;
                        planeUz = spacePose.upZ;
                        break;
                    case 1:
                        planeRx = spacePose.forwardX; planeRy = spacePose.forwardY;
                        planeRz = spacePose.forwardZ;
                        planeUx = spacePose.upX; planeUy = spacePose.upY;
                        planeUz = spacePose.upZ;
                        break;
                    default:
                        planeRx = spacePose.rightX; planeRy = spacePose.rightY;
                        planeRz = spacePose.rightZ;
                        planeUx = spacePose.forwardX; planeUy = spacePose.forwardY;
                        planeUz = spacePose.forwardZ;
                        break;
                }
            }
            sampleShape(layer.spawnShape, index, count, radius, seedBase,
                directionX, directionY, directionZ, pointScratch);
            boolean velocityAlignedSprite = !crossPlaneVolume && moduleScalar(layer,
                SolumVfxSystem.ModuleType.ALIGN_TO_VELOCITY, 0.0f,
                t, 1.0f, seedBase + index) > 0.5f;
            boolean analyticSprite = layerPlan == null
                || layerPlan.mode == SolumVfxExecutionPlan.Mode.STATELESS_ANALYTIC;
            if (velocityAlignedSprite && analyticSprite) {
                sampleShape(layer.spawnShape, index, count, radius, seedBase,
                    directionX, directionY, directionZ, meshPreviousScratch);
                float lifetime = Math.max(.05f, sampleParameter(layer.lifetime,
                    t, 1.0f, impactY, age, seedBase ^ 0x419d));
                float delta = Math.min(layerAge,
                    Math.max(1.0f / 120.0f, simulationDeltaSeconds));
                float previousAge = Math.max(0.0f, layerAge - delta);
                float previousT = Math.max(0.0f, t - delta / lifetime);
                applyMotion(layer, index, seedBase, previousT, previousAge,
                    meshPreviousScratch);
            }
            if (!applyPlannedMotion(
                    layer, layerPlan, stateOffset + index,
                    index, seedBase, t, layerAge, pointScratch)) continue;
            if (receiverHemisphere) {
                float localX=pointScratch[0], localY=pointScratch[1], localZ=pointScratch[2];
                pointScratch[0]=receiverTx*localX+receiverNx*localY+receiverBx*localZ;
                pointScratch[1]=receiverTy*localX+receiverNy*localY+receiverBy*localZ;
                pointScratch[2]=receiverTz*localX+receiverNz*localY+receiverBz*localZ;
            } else {
                spacePose.transformVector(pointScratch[0], pointScratch[1], pointScratch[2], pointScratch);
            }
            if (velocityAlignedSprite) {
                float velocityX;
                float velocityY;
                float velocityZ;
                if (analyticSprite) {
                    spacePose.transformVector(meshPreviousScratch[0], meshPreviousScratch[1],
                        meshPreviousScratch[2], meshPreviousScratch);
                    velocityX = pointScratch[0] - meshPreviousScratch[0];
                    velocityY = pointScratch[1] - meshPreviousScratch[1];
                    velocityZ = pointScratch[2] - meshPreviousScratch[2];
                } else {
                    int stateIndex = stateOffset + index;
                    meshVelocityScratch[0] = stateIndex >= 0 && stateIndex < MAX_STATEFUL_ELEMENTS
                        ? statefulVx[stateIndex] : 0.0f;
                    meshVelocityScratch[1] = stateIndex >= 0 && stateIndex < MAX_STATEFUL_ELEMENTS
                        ? statefulVy[stateIndex] : 0.0f;
                    meshVelocityScratch[2] = stateIndex >= 0 && stateIndex < MAX_STATEFUL_ELEMENTS
                        ? statefulVz[stateIndex] : 0.0f;
                    spacePose.transformVector(meshVelocityScratch[0], meshVelocityScratch[1],
                        meshVelocityScratch[2], meshVelocityScratch);
                    velocityX = meshVelocityScratch[0];
                    velocityY = meshVelocityScratch[1];
                    velocityZ = meshVelocityScratch[2];
                }
                if (SolumVfxRibbonMath.velocityAlignedSpriteBasis(
                        velocityX, velocityY, velocityZ,
                        rx, ry, rz, ux, uy, uz, spriteBasisScratch)) {
                    planeRx = spriteBasisScratch[0]; planeRy = spriteBasisScratch[1];
                    planeRz = spriteBasisScratch[2]; planeUx = spriteBasisScratch[3];
                    planeUy = spriteBasisScratch[4]; planeUz = spriteBasisScratch[5];
                }
            }
            float roll = moduleScalar(layer, SolumVfxSystem.ModuleType.ANGULAR_VELOCITY,
                0.0f, t, 1.0f, seedBase + index) * layerAge;
            if(selectedBirth!=null) roll+=selectedBirth.spriteRotationRadians();
            float cr = (float)Math.cos(roll), sr = (float)Math.sin(roll);
            float prx = planeRx * cr + planeUx * sr;
            float pry = planeRy * cr + planeUy * sr;
            float prz = planeRz * cr + planeUz * sr;
            float pux = planeUx * cr - planeRx * sr;
            float puy = planeUy * cr - planeRy * sr;
            float puz = planeUz * cr - planeRz * sr;
            float particleHalfWidth = sourceSpriteSize == null
                ? size * (0.72f + hash01(seedBase + index * 43) * 0.56f)
                : size * (sourceMinHalfWidth
                    + hash01(seedBase + index * 43)
                        * (sourceMaxHalfWidth - sourceMinHalfWidth));
            float particleHalfHeight = sourceSpriteSize == null
                ? particleHalfWidth
                : size * (sourceMinHalfHeight
                    + hash01(seedBase + index * 71 + 17)
                        * (sourceMaxHalfHeight - sourceMinHalfHeight));
            float particleAlpha = sourceSpriteSize == null
                ? alpha * (0.62f + 0.38f * hash01(seedBase ^ index * 101))
                : alpha;
            if(selectedBirth!=null) {
                particleHalfWidth=size*selectedBirth.spriteHalfExtentMeters(0);
                particleHalfHeight=size*selectedBirth.spriteHalfExtentMeters(1);
                particleAlpha=alpha; // no legacy cosmetic random alpha/size
            }
            pointScratch[0] += pux * particleHalfHeight * heightScale * pivot;
            pointScratch[1] += puy * particleHalfHeight * heightScale * pivot;
            pointScratch[2] += puz * particleHalfHeight * heightScale * pivot;
            if (receiverHemisphere) {
                float lift = Math.max(particleHalfWidth, particleHalfHeight)
                    * clamp(receiverLift, 0.0f, 1.25f);
                if (crossPlaneVolume) {
                    // A receiver-front volume must not put half of its cards behind the
                    // opaque contact plane. Account for the actual transformed quad axes,
                    // including the authored width/height envelope, rather than assuming
                    // a camera-facing card or a particular wall/floor orientation.
                    float width = particleHalfWidth * widthScale;
                    float height = particleHalfHeight * heightScale;
                    float normalReach = Math.abs(receiverNx * prx + receiverNy * pry
                        + receiverNz * prz) * width
                        + Math.abs(receiverNx * pux + receiverNy * puy
                        + receiverNz * puz) * height;
                    float centreDepth = receiverNx * pointScratch[0]
                        + receiverNy * pointScratch[1] + receiverNz * pointScratch[2];
                    lift = Math.max(lift, normalReach - centreDepth + 0.006f);
                }
                pointScratch[0] += receiverNx * lift;
                pointScratch[1] += receiverNy * lift;
                pointScratch[2] += receiverNz * lift;
            }
            int authoredParticleStart=out.position();
            if (layer.coverageMode == SolumVfxSystem.CoverageMode.CUTOUT_DIAMOND) {
                addCutoutBillboard(out,
                    ox + pointScratch[0], oy + pointScratch[1], oz + pointScratch[2],
                    prx, pry, prz, pux, puy, puz,
                    particleHalfWidth * widthScale, particleHalfHeight * heightScale,
                    u0, v0, u1, v1, red, green, blue, particleAlpha);
            } else {
                // AUTO deliberately remains the exact V2 quad until a physical A/B certifies
                // an alternate representation for the concrete mask resource.
                addBillboard(out,
                    ox + pointScratch[0], oy + pointScratch[1], oz + pointScratch[2],
                    prx, pry, prz, pux, puy, puz,
                    particleHalfWidth * widthScale, particleHalfHeight * heightScale,
                    u0, v0, u1, v1, red, green, blue, particleAlpha);
            }
            appendAuthoredSpriteParticle(out,authoredParticleStart,t,layerAge,seedBase+index);
        }
    }

    private static float fract(float value) {
        return value - (float)Math.floor(value);
    }

    private void addMeshLayer(
            FloatBuffer out, SolumVfxSystem.Layer layer,
            SolumVfxExecutionPlan.LayerPlan layerPlan, int stateOffset, int layerIndex,int seedBase,
            float t, float layerAge, float ox, float oy, float oz,
            float radius, float size,
            float rx, float ry, float rz, float ux, float uy, float uz,
            SolumVfxSpacePose spacePose, float red, float green, float blue, float alpha) {
        int count = Math.max(1, layer.budget);
        int firstParticle = selectedParticle >= 0 ? selectedParticle : 0;
        int endParticle = selectedParticle >= 0 ? selectedParticle + 1 : count;
        for (int index = firstParticle; index < endParticle; index++) {
            sampleShape(layer.spawnShape, index, count, radius, seedBase,
                directionX, directionY, directionZ, pointScratch);
            boolean alignToVelocity = moduleScalar(layer,
                SolumVfxSystem.ModuleType.ALIGN_TO_VELOCITY, 0.0f,
                t, 1.0f, seedBase + index) > 0.5f;
            boolean analyticAlignment = alignToVelocity && (layerPlan == null
                || layerPlan.mode == SolumVfxExecutionPlan.Mode.STATELESS_ANALYTIC);
            if (analyticAlignment) {
                sampleShape(layer.spawnShape, index, count, radius, seedBase,
                    directionX, directionY, directionZ, meshPreviousScratch);
                float lifetime = Math.max(.05f, sampleParameter(layer.lifetime,
                    t, 1.0f, impactY, age, seedBase ^ 0x419d));
                float delta = Math.min(layerAge,
                    Math.max(1.0f / 120.0f, simulationDeltaSeconds));
                float previousAge = Math.max(0.0f, layerAge - delta);
                float previousT = Math.max(0.0f, t - delta / lifetime);
                applyMotion(layer, index, seedBase, previousT, previousAge,
                    meshPreviousScratch);
            }
            if (!applyPlannedMotion(
                    layer, layerPlan, stateOffset + index,
                    index, seedBase, t, layerAge, pointScratch)) continue;
            if(sourceRecordedOwnerScale(layer))
                spacePose.transformSourceVector(pointScratch[0], pointScratch[1], pointScratch[2], pointScratch);
            else spacePose.transformVector(pointScratch[0], pointScratch[1], pointScratch[2], pointScratch);
            float velocityX = 0, velocityY = 0, velocityZ = 0;
            if (analyticAlignment) {
                spacePose.transformVector(meshPreviousScratch[0], meshPreviousScratch[1],
                    meshPreviousScratch[2], meshPreviousScratch);
                velocityX = pointScratch[0] - meshPreviousScratch[0];
                velocityY = pointScratch[1] - meshPreviousScratch[1];
                velocityZ = pointScratch[2] - meshPreviousScratch[2];
            } else if (alignToVelocity && stateOffset + index >= 0
                    && stateOffset + index < MAX_STATEFUL_ELEMENTS) {
                int stateIndex = stateOffset + index;
                meshVelocityScratch[0] = statefulVx[stateIndex];
                meshVelocityScratch[1] = statefulVy[stateIndex];
                meshVelocityScratch[2] = statefulVz[stateIndex];
                spacePose.transformVector(meshVelocityScratch[0], meshVelocityScratch[1],
                    meshVelocityScratch[2], meshVelocityScratch);
                velocityX = meshVelocityScratch[0];
                velocityY = meshVelocityScratch[1];
                velocityZ = meshVelocityScratch[2];
            }
            float projectedRight = velocityX * rx + velocityY * ry + velocityZ * rz;
            float projectedUp = velocityX * ux + velocityY * uy + velocityZ * uz;
            float projectedLength = (float)Math.sqrt(
                projectedRight * projectedRight + projectedUp * projectedUp);
            SolumVfxSystem.Module velocityFrame = null;
            for (SolumVfxSystem.Module module : layer.modules) {
                if (module.enabled
                        && module.type == SolumVfxSystem.ModuleType.MESH_VELOCITY_FRAME) {
                    velocityFrame = module;
                    break;
                }
            }
            float ax, ay, az, bx, by, bz;
            float velocityLength = (float)Math.sqrt(
                velocityX * velocityX + velocityY * velocityY + velocityZ * velocityZ);
            if (velocityFrame != null && alignToVelocity && velocityLength > 0.00001f) {
                float forwardX = velocityX / velocityLength;
                float forwardY = velocityY / velocityLength;
                float forwardZ = velocityZ / velocityLength;
                int frameSeed = seedBase + index * 257;
                float referenceX = sampleParameter(
                    velocityFrame.x, t, 1.0f, impactY, age, frameSeed);
                float referenceY = sampleParameter(
                    velocityFrame.y, t, 1.0f, impactY, age, frameSeed ^ 1);
                float referenceZ = sampleParameter(
                    velocityFrame.z, t, 1.0f, impactY, age, frameSeed ^ 2);
                spacePose.transformVector(
                    referenceX, referenceY, referenceZ, meshVelocityScratch);
                referenceX = meshVelocityScratch[0];
                referenceY = meshVelocityScratch[1];
                referenceZ = meshVelocityScratch[2];
                float referenceLength = (float)Math.sqrt(referenceX * referenceX
                    + referenceY * referenceY + referenceZ * referenceZ);
                referenceX /= Math.max(0.0001f, referenceLength);
                referenceY /= Math.max(0.0001f, referenceLength);
                referenceZ /= Math.max(0.0001f, referenceLength);
                float sideX = referenceY * forwardZ - referenceZ * forwardY;
                float sideY = referenceZ * forwardX - referenceX * forwardZ;
                float sideZ = referenceX * forwardY - referenceY * forwardX;
                float sideLength = (float)Math.sqrt(
                    sideX * sideX + sideY * sideY + sideZ * sideZ);
                if (sideLength < 0.0001f) {
                    // A velocity parallel to the authored up axis still receives a stable
                    // world-space frame; it never falls back to camera-facing presentation.
                    referenceX = Math.abs(forwardY) < 0.92f ? 0.0f : 1.0f;
                    referenceY = Math.abs(forwardY) < 0.92f ? 1.0f : 0.0f;
                    referenceZ = 0.0f;
                    sideX = referenceY * forwardZ - referenceZ * forwardY;
                    sideY = referenceZ * forwardX - referenceX * forwardZ;
                    sideZ = referenceX * forwardY - referenceY * forwardX;
                    sideLength = (float)Math.sqrt(
                        sideX * sideX + sideY * sideY + sideZ * sideZ);
                }
                sideX /= Math.max(0.0001f, sideLength);
                sideY /= Math.max(0.0001f, sideLength);
                sideZ /= Math.max(0.0001f, sideLength);
                float normalX = forwardY * sideZ - forwardZ * sideY;
                float normalY = forwardZ * sideX - forwardX * sideZ;
                float normalZ = forwardX * sideY - forwardY * sideX;
                float rollSweep = sampleParameter(
                    velocityFrame.value, t, 1.0f, impactY, age, frameSeed ^ 3);
                float roll = count <= 1 ? 0.0f
                    : rollSweep * index / (float)count
                        + hash01(layer.id.hashCode()) * rollSweep;
                float rollCos = (float)Math.cos(roll);
                float rollSin = (float)Math.sin(roll);
                float rolledSideX = sideX * rollCos + normalX * rollSin;
                float rolledSideY = sideY * rollCos + normalY * rollSin;
                float rolledSideZ = sideZ * rollCos + normalZ * rollSin;
                ax = rolledSideX * size;
                ay = rolledSideY * size;
                az = rolledSideZ * size;
                bx = forwardX * size * 1.45f;
                by = forwardY * size * 1.45f;
                bz = forwardZ * size * 1.45f;
            } else if (alignToVelocity && projectedLength > 0.00001f) {
                float alongRight = projectedRight / projectedLength;
                float alongUp = projectedUp / projectedLength;
                // Imported quad local-Y is its long axis. Keep the sheet camera-facing while
                // following the current analytic/stateful velocity in the camera plane.
                bx = (rx * alongRight + ux * alongUp) * size * 1.45f;
                by = (ry * alongRight + uy * alongUp) * size * 1.45f;
                bz = (rz * alongRight + uz * alongUp) * size * 1.45f;
                ax = (rx * -alongUp + ux * alongRight) * size;
                ay = (ry * -alongUp + uy * alongRight) * size;
                az = (rz * -alongUp + uz * alongRight) * size;
            } else {
                float rotation = moduleScalar(layer,
                    SolumVfxSystem.ModuleType.ANGULAR_VELOCITY, 0.0f,
                    t, 1.0f, seedBase + index) * layerAge
                    + hash01(seedBase ^ index) * TAU;
                float cs = (float)Math.cos(rotation);
                float sn = (float)Math.sin(rotation);
                ax = (rx * cs + ux * sn) * size;
                ay = (ry * cs + uy * sn) * size;
                az = (rz * cs + uz * sn) * size;
                bx = (-rx * sn + ux * cs) * size * 1.45f;
                by = (-ry * sn + uy * cs) * size * 1.45f;
                bz = (-rz * sn + uz * cs) * size * 1.45f;
            }
            float x = ox + pointScratch[0];
            float y = oy + pointScratch[1];
            float z = oz + pointScratch[2];
            SolumVfxMeshTemplate imported = meshTemplateForId(layer.meshResourceId);
            if (imported != null && imported.indexed) {
                if (activeIndexedBatch == null) {
                    throw new IllegalStateException("vfx_indexed_mesh_batch_not_active");
                }
                // Imported mesh local X/Z own the sheet and local Y owns its normal. A mesh
                // renderer is world/attachment-oriented by default; camera right/up is only a
                // billboard contract and made real Niagara meshes turn into detached facing
                // rings. Velocity-frame authoring remains an explicit opt-in above.
                float meshAx = ax, meshAy = ay, meshAz = az;
                float meshBx = bx, meshBy = by, meshBz = bz;
                float normalX, normalY, normalZ;
                if (velocityFrame == null) {
                    boolean hasAngularVelocity = hasModule(
                        layer, SolumVfxSystem.ModuleType.ANGULAR_VELOCITY);
                    float spin = moduleScalar(layer,
                        SolumVfxSystem.ModuleType.MESH_INITIAL_ROTATION, 0.0f,
                        t, 1.0f, seedBase + index)
                        + moduleScalar(layer,
                        SolumVfxSystem.ModuleType.ANGULAR_VELOCITY, 0.0f,
                        t, 1.0f, seedBase + index) * layerAge + constructionAngle;
                    if (hasAngularVelocity) indexedMeshAngularInstances++;
                    float cs = (float)Math.cos(spin);
                    float sn = (float)Math.sin(spin);
                    meshAx = (spacePose.rightX * cs + spacePose.forwardX * sn) * size;
                    meshAy = (spacePose.rightY * cs + spacePose.forwardY * sn) * size;
                    meshAz = (spacePose.rightZ * cs + spacePose.forwardZ * sn) * size;
                    meshBx = (-spacePose.rightX * sn + spacePose.forwardX * cs) * size;
                    meshBy = (-spacePose.rightY * sn + spacePose.forwardY * cs) * size;
                    meshBz = (-spacePose.rightZ * sn + spacePose.forwardZ * cs) * size;
                    normalX = spacePose.upX * size;
                    normalY = spacePose.upY * size;
                    normalZ = spacePose.upZ * size;
                    indexedMeshWorldBasisInstances++;
                } else {
                    normalX = meshBy * meshAz - meshBz * meshAy;
                    normalY = meshBz * meshAx - meshBx * meshAz;
                    normalZ = meshBx * meshAy - meshBy * meshAx;
                    float normalLength = (float)Math.sqrt(
                        normalX * normalX + normalY * normalY + normalZ * normalZ);
                    if (normalLength < 0.00001f) {
                        throw new IllegalStateException("vfx_indexed_mesh_basis_degenerate");
                    }
                    float normalScale = size / normalLength;
                    normalX *= normalScale;
                    normalY *= normalScale;
                    normalZ *= normalScale;
                }
                float sourceAxisXx = meshAx, sourceAxisXy = meshAy, sourceAxisXz = meshAz;
                float sourceAxisYx = normalX, sourceAxisYy = normalY, sourceAxisYz = normalZ;
                float sourceAxisZx = meshBx, sourceAxisZy = meshBy, sourceAxisZz = meshBz;
                if (imported.coordinateBasis
                        == SolumVfxResourceCatalog.MeshCoordinateBasis.UE_Z_UP) {
                    // UE local (X,Y,Z) -> SOLUM local (Y,Z,-X).  Expressing that mapping
                    // through the current canonical basis keeps resource data immutable:
                    // UE X -> -forward, UE Y -> right, UE Z -> up.
                    sourceAxisXx = -meshBx; sourceAxisXy = -meshBy; sourceAxisXz = -meshBz;
                    sourceAxisYx = meshAx; sourceAxisYy = meshAy; sourceAxisYz = meshAz;
                    sourceAxisZx = normalX; sourceAxisZy = normalY; sourceAxisZz = normalZ;
                    indexedMeshUeBasisInstances++;
                }
                boolean sourceCameraPlane=selectedBirth!=null && preparedMaterialProvider!=null
                    && preparedMaterialProvider.sourceMeshCameraPlane(layer);
                boolean sourceVelocity=selectedBirth!=null && preparedMaterialProvider!=null
                    && preparedMaterialProvider.sourceMeshVelocity(layer);
                boolean sourceCameraPosition=selectedBirth!=null && preparedMaterialProvider!=null
                    && preparedMaterialProvider.sourceMeshCameraPosition(layer);
                if(selectedBirth!=null && (selectedBirth.has(SolumVfxBirthProgram.Field.MESH_ORIENTATION)
                        || sourceCameraPlane || sourceVelocity || sourceCameraPosition || sourceRecordedOwnerScale(layer))) {
                    if(velocityFrame!=null || hasModule(layer,SolumVfxSystem.ModuleType.ANGULAR_VELOCITY))
                        throw new IllegalStateException("vfx_source_mesh_orientation_facing_update_not_bound");
                    if(selectedBirth.has(SolumVfxBirthProgram.Field.MESH_ORIENTATION))
                        selectedBirth.writeMappedMeshOrientation(sourceMeshOrientationScratch);
                    else {
                        // UE5.1 NiagaraRendererMeshes::SetupMeshParticleVF defaults
                        // missing particle Rotation to quaternion(0,0,0,1).
                        // FacingMode remains current even when this reader is absent.
                        Arrays.fill(sourceMeshOrientationScratch,0);
                        sourceMeshOrientationScratch[0]=sourceMeshOrientationScratch[4]=sourceMeshOrientationScratch[8]=1;
                    }
                    if(sourceCameraPlane) {
                        float cx=parameterFrame.worldValues==null?Float.NaN:parameterFrame.worldValues.resolve("Engine.CameraUp.X",Float.NaN);
                        float cy=parameterFrame.worldValues==null?Float.NaN:parameterFrame.worldValues.resolve("Engine.CameraUp.Y",Float.NaN);
                        float cz=parameterFrame.worldValues==null?Float.NaN:parameterFrame.worldValues.resolve("Engine.CameraUp.Z",Float.NaN);
                        SolumVfxMeshFacing.cameraPlane(sourceMeshOrientationScratch,
                            parameterFrame.cameraForwardX,parameterFrame.cameraForwardY,parameterFrame.cameraForwardZ,
                            cx,cy,cz,spacePose,sourceLocalSpace(layer));
                    }
                    if(sourceVelocity) {
                        if(!selectedBirth.has(SolumVfxBirthProgram.Field.VELOCITY))
                            throw new IllegalStateException("vfx_source_mesh_velocity_profile_unbound");
                        SolumVfxMeshFacing.velocity(sourceMeshOrientationScratch,
                            selectedBirth.get(SolumVfxBirthProgram.Field.VELOCITY,1),
                            selectedBirth.get(SolumVfxBirthProgram.Field.VELOCITY,2),
                            -selectedBirth.get(SolumVfxBirthProgram.Field.VELOCITY,0),
                            spacePose,sourceLocalSpace(layer));
                    }
                    if(sourceCameraPosition) {
                        SolumVfxMeshFacing.cameraPosition(sourceMeshOrientationScratch,
                            parameterFrame.cameraX,parameterFrame.cameraY,parameterFrame.cameraZ,
                            x,y,z,spacePose,sourceLocalSpace(layer));
                    }
                    for(int axis=0;axis<3;axis++) {
                        int at=axis*3;
                        float qx=sourceMeshOrientationScratch[at],qy=sourceMeshOrientationScratch[at+1],qz=sourceMeshOrientationScratch[at+2];
                        if(sourceLocalSpace(layer)) {
                            if(sourceRecordedOwnerScale(layer)) {
                                qx*=spacePose.sourceRightScale;qy*=spacePose.sourceUpScale;qz*=spacePose.sourceForwardScale;
                            }
                            sourceMeshOrientationScratch[at]=(spacePose.rightX*qx+spacePose.upX*qy+spacePose.forwardX*qz)*size;
                            sourceMeshOrientationScratch[at+1]=(spacePose.rightY*qx+spacePose.upY*qy+spacePose.forwardY*qz)*size;
                            sourceMeshOrientationScratch[at+2]=(spacePose.rightZ*qx+spacePose.upZ*qy+spacePose.forwardZ*qz)*size;
                        } else {
                            sourceMeshOrientationScratch[at]*=size;sourceMeshOrientationScratch[at+1]*=size;sourceMeshOrientationScratch[at+2]*=size;
                        }
                    }
                    if(imported.coordinateBasis==SolumVfxResourceCatalog.MeshCoordinateBasis.UE_Z_UP) {
                        sourceAxisXx=-sourceMeshOrientationScratch[6];sourceAxisXy=-sourceMeshOrientationScratch[7];sourceAxisXz=-sourceMeshOrientationScratch[8];
                        sourceAxisYx=sourceMeshOrientationScratch[0];sourceAxisYy=sourceMeshOrientationScratch[1];sourceAxisYz=sourceMeshOrientationScratch[2];
                        sourceAxisZx=sourceMeshOrientationScratch[3];sourceAxisZy=sourceMeshOrientationScratch[4];sourceAxisZz=sourceMeshOrientationScratch[5];
                    } else {
                        sourceAxisXx=sourceMeshOrientationScratch[0];sourceAxisXy=sourceMeshOrientationScratch[1];sourceAxisXz=sourceMeshOrientationScratch[2];
                        sourceAxisYx=sourceMeshOrientationScratch[3];sourceAxisYy=sourceMeshOrientationScratch[4];sourceAxisYz=sourceMeshOrientationScratch[5];
                        sourceAxisZx=sourceMeshOrientationScratch[6];sourceAxisZy=sourceMeshOrientationScratch[7];sourceAxisZz=sourceMeshOrientationScratch[8];
                    }
                }
                boolean initialAxisApplied = false, currentAxisApplied = false;
                if(selectedBirth!=null) {
                    float sx=selectedBirth.get(SolumVfxBirthProgram.Field.SCALE,0);
                    float sy=selectedBirth.get(SolumVfxBirthProgram.Field.SCALE,1);
                    float sz=selectedBirth.get(SolumVfxBirthProgram.Field.SCALE,2);
                    if(Math.abs(sx)>1024 || Math.abs(sy)>1024 || Math.abs(sz)>1024)
                        throw new IllegalStateException("vfx_birth_mesh_scale_unbounded");
                    boolean mapped=imported.coordinateBasis==SolumVfxResourceCatalog.MeshCoordinateBasis.SOLUM_Y_UP;
                    float birthScaleX=mapped?sy:sx, birthScaleY=mapped?sz:sy, birthScaleZ=mapped?sx:sz;
                    sourceAxisXx*=birthScaleX;sourceAxisXy*=birthScaleX;sourceAxisXz*=birthScaleX;
                    sourceAxisYx*=birthScaleY;sourceAxisYy*=birthScaleY;sourceAxisYz*=birthScaleY;
                    sourceAxisZx*=birthScaleZ;sourceAxisZy*=birthScaleZ;sourceAxisZz*=birthScaleZ;
                    initialAxisApplied=true;
                    indexedMeshAxisScaleInstances++;
                }
                for (SolumVfxSystem.Module module : layer.modules) {
                    if (!module.enabled || module.type
                            != SolumVfxSystem.ModuleType.MESH_AXIS_SCALE_OVER_LIFETIME
                            && module.type != SolumVfxSystem.ModuleType.MESH_INITIAL_AXIS_SCALE) continue;
                    boolean initialAxis = module.type == SolumVfxSystem.ModuleType.MESH_INITIAL_AXIS_SCALE;
                    if (initialAxis ? initialAxisApplied : currentAxisApplied) continue;
                    float sx = sampleParameter(module.x, t, 1, impactY, layerAge, seedBase + index);
                    float sy = sampleParameter(module.y, t, 1, impactY, layerAge, seedBase + index);
                    float sz = sampleParameter(module.z, t, 1, impactY, layerAge, seedBase + index);
                    if (!Float.isFinite(sx) || !Float.isFinite(sy) || !Float.isFinite(sz)
                            || Math.abs(sx) > 1024 || Math.abs(sy) > 1024 || Math.abs(sz) > 1024) {
                        throw new IllegalStateException("vfx_mesh_axis_scale_unbounded");
                    }
                    // Exported SOLUM_Y_UP positions are (UE.Y, UE.Z, -UE.X).
                    // UE_Z_UP source data still uses the three original UE axes.
                    float localX = imported.coordinateBasis
                        == SolumVfxResourceCatalog.MeshCoordinateBasis.SOLUM_Y_UP ? sy : sx;
                    float localY = imported.coordinateBasis
                        == SolumVfxResourceCatalog.MeshCoordinateBasis.SOLUM_Y_UP ? sz : sy;
                    float localZ = imported.coordinateBasis
                        == SolumVfxResourceCatalog.MeshCoordinateBasis.SOLUM_Y_UP ? sx : sz;
                    sourceAxisXx *= localX; sourceAxisXy *= localX; sourceAxisXz *= localX;
                    sourceAxisYx *= localY; sourceAxisYy *= localY; sourceAxisYz *= localY;
                    sourceAxisZx *= localZ; sourceAxisZy *= localZ; sourceAxisZz *= localZ;
                    indexedMeshAxisScaleInstances++;
                    if (initialAxis) initialAxisApplied = true;
                    else currentAxisApplied = true;
                    // Rebuilt source axes, not previous-frame axes: UE ScaleMeshSize
                    // multiplies Particles.Initial.Scale, never compounds old scale.
                    if (initialAxisApplied && currentAxisApplied) break;
                }
                float dynamicX = 0.0f, dynamicY = 0.0f;
                float dynamicZ = 0.0f, dynamicW = 0.0f;
                boolean sourceDynamic=!sourceIndexedMaterialStream && selectedBirth!=null
                    && selectedBirth.has(SolumVfxBirthProgram.Field.DYNAMIC_MATERIAL);
                if(authoredDynamicLayers[layerIndex]) {
                    sampleAuthoredDynamic(layerIndex,t,layerAge,seedBase+index);
                    dynamicX=authoredDynamicValues[0];dynamicY=authoredDynamicValues[1];
                    dynamicZ=authoredDynamicValues[2];dynamicW=authoredDynamicValues[3];
                    sourceDynamic=authoredDynamicModules[layerIndex]!=null;
                } else if(sourceDynamic) {
                    dynamicX=selectedBirth.get(SolumVfxBirthProgram.Field.DYNAMIC_MATERIAL,0);
                    dynamicY=selectedBirth.get(SolumVfxBirthProgram.Field.DYNAMIC_MATERIAL,1);
                    dynamicZ=selectedBirth.get(SolumVfxBirthProgram.Field.DYNAMIC_MATERIAL,2);
                    dynamicW=selectedBirth.get(SolumVfxBirthProgram.Field.DYNAMIC_MATERIAL,3);
                }
                if(!sourceIndexedMaterialStream && !sourceDynamic)for (SolumVfxSystem.Module module : layer.modules) {
                    if (!module.enabled || module.type
                            != SolumVfxSystem.ModuleType.DYNAMIC_MATERIAL_0) continue;
                    dynamicX = sampleParameter(module.x, t, 1, impactY, layerAge, seedBase + index);
                    dynamicY = sampleParameter(module.y, t, 1, impactY, layerAge, seedBase + index);
                    dynamicZ = sampleParameter(module.z, t, 1, impactY, layerAge, seedBase + index);
                    dynamicW = sampleParameter(module.value, t, 1, impactY, layerAge, seedBase + index);
                    sourceDynamic=true;
                    break;
                }
                if(sourceDynamic) {
                    dynamicMaterialParticles++;
                    dynamic0MinX = Math.min(dynamic0MinX, dynamicX);
                    dynamic0MaxX = Math.max(dynamic0MaxX, dynamicX);
                    dynamic0MinZ = Math.min(dynamic0MinZ, dynamicZ);
                    dynamic0MaxZ = Math.max(dynamic0MaxZ, dynamicZ);
                    dynamic0MinW = Math.min(dynamic0MinW, dynamicW);
                    dynamic0MaxW = Math.max(dynamic0MaxW, dynamicW);
                }
                int firstIndex;
                int sourceVertexStart = activeIndexedBatch.vertexCount();
                if(sourceIndexedMaterialStream) {
                    prepareSourceMaterialValues(layer,true);
                    MaterialInstance sourceMaterial=materialBindings[compiledLayerBindings[layerIndex]];
                    if(sourceMaterial.getMaterial().hasParameter("sourceWorldToInstance")) {
                        if(preparedMaterialProvider==null)throw new IllegalStateException("vfx_source_instance_provider_missing");
                        preparedMaterialProvider.publishSourceInstanceInputs(layer,sourceMaterial,x,y,z,
                            sourceAxisXx,sourceAxisXy,sourceAxisXz,sourceAxisYx,sourceAxisYy,sourceAxisYz,
                            sourceAxisZx,sourceAxisZy,sourceAxisZz,selectedParticle);
                    }
                    firstIndex=activeIndexedBatch.appendIndexedSourceMaterial(
                        imported.vertexCount,imported.indexCount,imported.vertices,imported.indices,imported.sourceColors,x,y,z,
                        sourceAxisXx,sourceAxisXy,sourceAxisXz,sourceAxisYx,sourceAxisYy,sourceAxisYz,
                        sourceAxisZx,sourceAxisZy,sourceAxisZz,red,green,blue,alpha,
                        layerUvPhase,layerFrameBlend,layerDissolve,layerEdgeSoftness,
                        0,0,0,1,sourceMaterialValues,imported.sourceTangents);
                } else {
                    boolean functionMesh=constructionTimeline!=null&&constructionTimeline.hasGeometry(layerIndex);
                    if(functionMesh) {
                        constructionTimeline.setView(parameterFrame.cameraForwardX,parameterFrame.cameraForwardY,
                            parameterFrame.cameraForwardZ,
                            parameterFrame.cameraUpX,parameterFrame.cameraUpY,parameterFrame.cameraUpZ);
                        firstIndex=activeIndexedBatch.appendConstructionGeometry(constructionTimeline,layerIndex,
                            imported.vertexCount,imported.indexCount,
                            x,y,z,sourceAxisXx,sourceAxisXy,sourceAxisXz,sourceAxisYx,sourceAxisYy,sourceAxisYz,
                            sourceAxisZx,sourceAxisZy,sourceAxisZz,red,green,blue,alpha,
                            layerUvPhase,layerFrameBlend,
                            materialParticleClock?materialParticleNormalizedAge:layerDissolve,
                            materialParticleClock?materialParticleAge:layerEdgeSoftness,
                            dynamicX,dynamicY,dynamicZ,dynamicW);
                    } else if(layer.material.lightingMode==SolumVfxSystem.LightingMode.SCENE_LIT
                            && imported.surfaceResource!=null) {
                        firstIndex=activeIndexedBatch.appendIndexedLitDynamic(
                            imported.surfaceResource,
                            x,y,z,sourceAxisXx,sourceAxisXy,sourceAxisXz,sourceAxisYx,sourceAxisYy,sourceAxisYz,
                            sourceAxisZx,sourceAxisZy,sourceAxisZz,red,green,blue,alpha,
                            layerUvPhase,layerFrameBlend,
                            materialParticleClock?materialParticleNormalizedAge:layerDissolve,
                            materialParticleClock?materialParticleAge:layerEdgeSoftness,
                            dynamicX,dynamicY,dynamicZ,dynamicW);
                    } else firstIndex=-2;
                    if(firstIndex==-2) {
                        if(layer.material.lightingMode==SolumVfxSystem.LightingMode.SCENE_LIT
                                && indexedSurfaceFallback.isEmpty())indexedSurfaceFallback=imported.surfaceResource==null
                                    ? imported.unresolvedSurfaceReceipt : imported.singularSurfaceReceipt;
                        firstIndex = activeIndexedBatch.appendIndexedDynamic(
                        imported.vertexCount, imported.indexCount,
                        imported.vertices, imported.indices, imported.sourceColors, x, y, z,
                        sourceAxisXx, sourceAxisXy, sourceAxisXz,
                        sourceAxisYx, sourceAxisYy, sourceAxisYz,
                        sourceAxisZx, sourceAxisZy, sourceAxisZz,
                        red, green, blue, alpha,
                        layerUvPhase, layerFrameBlend,
                        materialParticleClock?materialParticleNormalizedAge:layerDissolve,
                        materialParticleClock?materialParticleAge:layerEdgeSoftness,
                        0.0f, 0.0f, 0.0f, 1.0f,
                        dynamicX, dynamicY, dynamicZ, dynamicW);
                    } else if(firstIndex>=0) {
                        cppSurfaceMeshInstances++;
                        if(functionMesh)cppFunctionMeshInstances++;
                    }
                }
                if(firstIndex==-4)continue; // Proven zero-width native function, not a fallback.
                if (firstIndex < 0) {
                    throw new IllegalStateException(
                        "vfx_indexed_mesh_batch_capacity_" + imported.resourceId);
                }
                if (sourceIndexedMaterialStream && geometryTraceRequested()) {
                    System.out.println("VFX_SOURCE_MESH_GEOMETRY FRAME=" + currentGeometryFrame
                        + " LAYER=" + layer.id + " PARTICLE=" + selectedParticle
                        + " FIRST_INDEX=" + firstIndex + " INDEX_COUNT=" + imported.indexCount
                        + " VERTEX_START=" + sourceVertexStart + " VERTEX_COUNT=" + imported.vertexCount
                        + " CENTER=" + x + "," + y + "," + z
                        + " AXES=" + sourceAxisXx + "," + sourceAxisXy + "," + sourceAxisXz
                        + "," + sourceAxisYx + "," + sourceAxisYy + "," + sourceAxisYz
                        + "," + sourceAxisZx + "," + sourceAxisZy + "," + sourceAxisZz
                        + activeIndexedBatch.diagnosticGeometry(sourceVertexStart, imported.vertexCount)
                        + " BOUNDARY=CPU_UPLOAD_PRE_WPO");
                }
                indexedMeshInstances++;
            } else if (imported != null) {
                addImportedMeshQuad(out, imported, x, y, z,
                    ax, ay, az, bx, by, bz, red, green, blue, alpha,
                    layer.material.flipbookColumns, layer.material.flipbookRows, t);
            } else {
                addQuad(out,
                    x - ax, y - ay, z - az,
                    x + ax, y + ay, z + az,
                    x + bx, y + by, z + bz,
                    x - bx, y - by, z - bz,
                    0, 0, 0.5f, 0.5f, red, green, blue, alpha);
            }
            meshQuads++;
        }
    }

    private void addImportedMeshQuad(
            FloatBuffer out, SolumVfxMeshTemplate template,
            float x, float y, float z,
            float ax, float ay, float az, float bx, float by, float bz,
            float red, float green, float blue, float alpha, int columns, int rows, float t) {
        if (out.remaining() < VERTICES_PER_QUAD * FLOATS_PER_VERTEX) return;
        int frame = Math.min(columns * rows - 1,
            Math.max(0, (int)(t * (columns * rows - 1))));
        float u0 = (frame % columns) / (float)columns;
        float v0 = (frame / columns) / (float)rows;
        layerFrameBlend = 0;
        for (int vertexIndex = 0; vertexIndex < VERTICES_PER_QUAD; vertexIndex++) {
            int offset = vertexIndex * SolumVfxMeshTemplate.COMPONENTS;
            float localX = template.vertices[offset];
            float localY = template.vertices[offset + 1];
            float localZ = template.vertices[offset + 2];
            // Resource xyz is transformed by the same current event basis as SOURCE. Normals are
            // validated and retained by the descriptor; the current unlit material does not claim
            // to consume a lit normal path that does not exist yet.
            vertex(out,
                x + ax * localX + bx * localY + directionX * localZ,
                y + ay * localX + by * localY + directionY * localZ,
                z + az * localX + bz * localY + directionZ * localZ,
                u0 + template.vertices[offset + 3] / columns,
                v0 + template.vertices[offset + 4] / rows,
                red, green, blue, alpha);
        }
    }

    private void addBeamLayer(
            FloatBuffer out, SolumVfxSystem.Layer layer,
            SolumVfxExecutionPlan.LayerPlan layerPlan, int stateOffset, int seedBase,
            float t, float layerAge, float ox, float oy, float oz,
            float radius, float width, float rx, float ry, float rz,
            float ux, float uy, float uz,
            SolumVfxSpacePose spacePose, float red, float green, float blue, float alpha) {
        int count = Math.max(1, layer.budget);
        if (layer.spawnShape == SolumVfxSystem.SpawnShape.BRANCHED_LINE) {
            // A composed core/glow shares one event-space path, not layer-name noise.
            int pathSeed = (int)(activeEvent ^ (activeEvent >>> 32));
            float authoredX = directionX;
            float authoredY = directionY;
            float authoredZ = directionZ;
            for (SolumVfxSystem.Module module : layer.modules) {
                if (!module.enabled
                        || module.type != SolumVfxSystem.ModuleType.BEAM_DIRECTION) continue;
                authoredX = sampleParameter(module.x, t, currentEventEnergy,
                    impactY, age, seedBase);
                authoredY = sampleParameter(module.y, t, currentEventEnergy,
                    impactY, age, seedBase ^ 1);
                authoredZ = sampleParameter(module.z, t, currentEventEnergy,
                    impactY, age, seedBase ^ 2);
                break;
            }
            spacePose.transformVector(authoredX, authoredY, authoredZ, directionScratch);
            float beamLength = radius;
            if (actualImpact != null) {
                // An authoritative or queried hit owns the physical endpoint. Extending the
                // visual line through the hit made the contact phase look detached from the bolt.
                float ex = impactX - ox;
                float ey = impactY - oy;
                float ez = impactZ - oz;
                float hitDistance = (float)Math.sqrt(ex * ex + ey * ey + ez * ez);
                if (hitDistance > 0.0001f && Float.isFinite(hitDistance)) {
                    directionScratch[0] = ex / hitDistance;
                    directionScratch[1] = ey / hitDistance;
                    directionScratch[2] = ez / hitDistance;
                    beamLength = hitDistance;
                }
            }
            addBranchedBeam(out, layer, t, layerAge, count, pathSeed, ox, oy, oz,
                beamLength, width,
                rx, ry, rz, directionScratch[0], directionScratch[1], directionScratch[2],
                red, green, blue, alpha);
            return;
        }
        boolean spray = layer.spawnShape == SolumVfxSystem.SpawnShape.CONE
            || layer.spawnShape == SolumVfxSystem.SpawnShape.HEMISPHERE
            || layer.spawnShape == SolumVfxSystem.SpawnShape.SPHERE;
        boolean velocityAligned = moduleScalar(layer,
            SolumVfxSystem.ModuleType.ALIGN_TO_VELOCITY, 0, t, 1, seedBase) > 0;
        int requestedStreakSegments = Math.max(1, Math.min(6, Math.round(moduleScalar(layer,
            SolumVfxSystem.ModuleType.STREAK_SEGMENTS, 1.0f,
            t, currentEventEnergy, seedBase ^ 0x139d))));
        int firstParticle = selectedParticle >= 0 ? selectedParticle : 0;
        int endParticle = selectedParticle >= 0 ? selectedParticle + 1 : count;
        for (int index = firstParticle; index < endParticle; index++) {
            float[] point = pointScratch;
            if (spray) {
                sampleShape(layer.spawnShape, index, count, radius, seedBase,
                    directionX, Math.max(0.25f, directionY), directionZ, point);
            } else {
                point[0] = 0; point[1] = radius; point[2] = 0;
            }
            float requestedShutter = moduleScalar(layer,
                SolumVfxSystem.ModuleType.STREAK_SHUTTER, 1.0f / 45.0f,
                t, currentEventEnergy, seedBase ^ 0x74b1);
            float shutter = Math.min(layerAge,
                clamp(requestedShutter, 1.0f / 240.0f, 0.5f));
            boolean analyticMotion = layerPlan == null
                || layerPlan.mode == SolumVfxExecutionPlan.Mode.STATELESS_ANALYTIC;
            if (spray && velocityAligned) {
                if (analyticMotion) {
                    streakPrevious[0] = point[0]; streakPrevious[1] = point[1];
                    streakPrevious[2] = point[2];
                    float priorAge = Math.max(0, layerAge - shutter);
                    float priorT = layerAge > 0 ? t * priorAge / layerAge : 0;
                    applyMotion(layer, index, seedBase, priorT, priorAge, streakPrevious);
                } else {
                    int si = stateOffset + index;
                    boolean ready = si >= 0 && si < MAX_STATEFUL_ELEMENTS && statefulInitialized[si];
                    streakPrevious[0] = ready ? statefulX[si] : point[0];
                    streakPrevious[1] = ready ? statefulY[si] : point[1];
                    streakPrevious[2] = ready ? statefulZ[si] : point[2];
                }
                spacePose.transformVector(streakPrevious[0], streakPrevious[1],
                    streakPrevious[2], streakPrevious);
            }
            if (!applyPlannedMotion(
                    layer, layerPlan, stateOffset + index,
                    index, seedBase, t, layerAge, point)) continue;
            spacePose.transformVector(point[0], point[1], point[2], point);
            if (spray) {
                // A spark is a compact radial streak at its current position, not a
                // beam connecting that particle back to its emitter. This is an
                // authored radial streak, not a claim of velocity motion blur.
                float distance = (float)Math.sqrt(point[0]*point[0]
                    + point[1]*point[1] + point[2]*point[2]);
                float tail = Math.min(distance, Math.max(width * 3.0f,
                    radius * (0.035f + hash01(seedBase + index * 131) * 0.14f)));
                float scale = distance > 0.0001f ? 1.0f - tail / distance : 1.0f;
                float tailX = point[0] * scale, tailY = point[1] * scale,
                    tailZ = point[2] * scale;
                if (velocityAligned) {
                    float dtScale = analyticMotion ? 1.0f
                        : Math.min(2.0f, shutter / Math.max(0.0001f, simulationDeltaSeconds));
                    tailX = point[0] - (point[0] - streakPrevious[0]) * dtScale;
                    tailY = point[1] - (point[1] - streakPrevious[1]) * dtScale;
                    tailZ = point[2] - (point[2] - streakPrevious[2]) * dtScale;
                }
                // Vary cross-section per particle without changing its trajectory.
                // Thick equal-width strips read as chips rather than incandescent dust.
                float particleWidth = width * (0.32f + hash01(seedBase ^ index * 3571) * 0.38f);
                float fadeStart = 0.30f + hash01(seedBase ^ index * 499) * 0.25f;
                float fadeEnd = 0.72f + hash01(seedBase ^ index * 1291) * 0.28f;
                float cooling = clamp((t - fadeStart) / (fadeEnd - fadeStart), 0, 1);
                float individualFade = 1 - cooling * cooling * (3 - 2 * cooling);
                if (velocityAligned && analyticMotion && requestedStreakSegments > 1) {
                    for (int segment = 0; segment < requestedStreakSegments; segment++) {
                        float ageA = Math.max(0.0f, layerAge - shutter
                            + shutter * segment / requestedStreakSegments);
                        float ageB = Math.max(0.0f, layerAge - shutter
                            + shutter * (segment + 1) / requestedStreakSegments);
                        float tA = layerAge > 0.0f ? t * ageA / layerAge : 0.0f;
                        float tB = layerAge > 0.0f ? t * ageB / layerAge : 0.0f;
                        sampleShape(layer.spawnShape, index, count, radius, seedBase,
                            directionX, Math.max(0.25f, directionY), directionZ,
                            streakPrevious);
                        applyMotion(layer, index, seedBase, tA, ageA, streakPrevious);
                        spacePose.transformVector(streakPrevious[0], streakPrevious[1],
                            streakPrevious[2], streakPrevious);
                        sampleShape(layer.spawnShape, index, count, radius, seedBase,
                            directionX, Math.max(0.25f, directionY), directionZ,
                            directionScratch);
                        applyMotion(layer, index, seedBase, tB, ageB, directionScratch);
                        spacePose.transformVector(directionScratch[0], directionScratch[1],
                            directionScratch[2], directionScratch);
                        addVelocityStreakSegment(out,
                            ox + streakPrevious[0], oy + streakPrevious[1],
                            oz + streakPrevious[2], ox + directionScratch[0],
                            oy + directionScratch[1], oz + directionScratch[2],
                            rx, ry, rz, ux, uy, uz,
                            particleWidth * (0.72f + 0.28f * (segment + 1)
                                / requestedStreakSegments),
                            red, green, blue,
                            alpha * individualFade * (0.42f + 0.58f * (segment + 1)
                                / requestedStreakSegments));
                        ribbonQuads++;
                    }
                    continue;
                }
                // Width perpendicular to projected travel, not fixed camera-right.
                float travelX = point[0] - tailX, travelY = point[1] - tailY,
                    travelZ = point[2] - tailZ;
                float alongRight = travelX*rx + travelY*ry + travelZ*rz;
                float alongUp = travelX*ux + travelY*uy + travelZ*uz;
                float projected = (float)Math.sqrt(alongRight*alongRight + alongUp*alongUp);
                float sx = rx, sy = ry, sz = rz;
                if (projected > 0.0001f) {
                    sx = (rx*alongUp - ux*alongRight) / projected;
                    sy = (ry*alongUp - uy*alongRight) / projected;
                    sz = (rz*alongUp - uz*alongRight) / projected;
                }
                addRoundedStreakQuad(out,
                    ox + tailX - sx*particleWidth,
                    oy + tailY - sy*particleWidth,
                    oz + tailZ - sz*particleWidth,
                    ox + tailX + sx*particleWidth,
                    oy + tailY + sy*particleWidth,
                    oz + tailZ + sz*particleWidth,
                    ox + point[0] + sx*particleWidth,
                    oy + point[1] + sy*particleWidth,
                    oz + point[2] + sz*particleWidth,
                    ox + point[0] - sx*particleWidth,
                    oy + point[1] - sy*particleWidth,
                    oz + point[2] - sz*particleWidth,
                    red, green, blue,
                    alpha * individualFade * (0.55f + hash01(seedBase + index) * 0.45f));
                ribbonQuads++;
                continue;
            }
            float fade = 1.0f - t;
            float x1 = ox + point[0] * 0.28f;
            float y1 = oy + point[1] * 0.28f;
            float z1 = oz + point[2] * 0.28f;
            float x2 = ox + point[0] * (0.65f + fade * 0.35f);
            float y2 = oy + point[1] * (0.65f + fade * 0.35f);
            float z2 = oz + point[2] * (0.65f + fade * 0.35f);
            addQuad(out,
                x1 - rx * width, y1 - ry * width, z1 - rz * width,
                x1 + rx * width, y1 + ry * width, z1 + rz * width,
                x2 + rx * width * 0.28f, y2 + ry * width * 0.28f,
                    z2 + rz * width * 0.28f,
                x2 - rx * width * 0.28f, y2 - ry * width * 0.28f,
                    z2 - rz * width * 0.28f,
                0.5f, 0, 1, 0.5f, red, green, blue,
                alpha * (0.55f + hash01(seedBase + index) * 0.45f));
            ribbonQuads++;
        }
    }

    private void addVelocityStreakSegment(
            FloatBuffer out, float tailX, float tailY, float tailZ,
            float headX, float headY, float headZ,
            float rx, float ry, float rz, float ux, float uy, float uz,
            float width, float red, float green, float blue, float alpha) {
        float travelX = headX - tailX, travelY = headY - tailY, travelZ = headZ - tailZ;
        float alongRight = travelX * rx + travelY * ry + travelZ * rz;
        float alongUp = travelX * ux + travelY * uy + travelZ * uz;
        float projected = (float)Math.sqrt(alongRight * alongRight + alongUp * alongUp);
        float sx = rx, sy = ry, sz = rz;
        if (projected > 0.0001f) {
            sx = (rx * alongUp - ux * alongRight) / projected;
            sy = (ry * alongUp - uy * alongRight) / projected;
            sz = (rz * alongUp - uz * alongRight) / projected;
        }
        addRoundedStreakQuad(out,
            tailX - sx * width, tailY - sy * width, tailZ - sz * width,
            tailX + sx * width, tailY + sy * width, tailZ + sz * width,
            headX + sx * width, headY + sy * width, headZ + sz * width,
            headX - sx * width, headY - sy * width, headZ - sz * width,
            red, green, blue, alpha);
    }

    /** Capability-based jagged line used by the UDS bolt and future authored electric beams. */
    private void addBranchedBeam(
            FloatBuffer out, SolumVfxSystem.Layer layer, float normalizedAge, float layerAge,
            int budget, int seed,
            float ox, float oy, float oz, float length, float width,
            float rx, float ry, float rz, float dx, float dy, float dz,
            float red, float green, float blue, float alpha) {
        float trunkRatio = 0.55f, lengthRatio = 0.23f, slope = 0.65f, roughness = 0.045f;
        for (SolumVfxSystem.Module module : layer.modules) {
            if (!module.enabled || module.type != SolumVfxSystem.ModuleType.BRANCH_SHAPE) continue;
            trunkRatio = clamp(sampleParameter(module.x, normalizedAge, currentEventEnergy, 0, layerAge, seed), 0.3f, 1.0f);
            lengthRatio = clamp(sampleParameter(module.y, normalizedAge, currentEventEnergy, 0, layerAge, seed), 0, 0.6f);
            slope = clamp(sampleParameter(module.z, normalizedAge, currentEventEnergy, 0, layerAge, seed), -1, 2);
            roughness = clamp(sampleParameter(module.value, normalizedAge, currentEventEnergy, 0, layerAge, seed), 0, 0.2f);
        }
        int requestedTrunk = Math.min(budget, Math.max(4, (int)(budget * trunkRatio)));
        int trunk = 1;
        while (trunk * 2 <= requestedTrunk && trunk * 2 < MAX_BOLT_POINTS) trunk *= 2;
        int branchSegments = 8;
        int branches = Math.max(0, (budget - trunk) / branchSegments);
        // The conductive path belongs to world/event space, not the observer.
        // Only the strip-facing vectors below follow the camera.
        if (Math.abs(dy) < 0.95f) { rx = dz; ry = 0; rz = -dx; }
        else { rx = dy; ry = -dx; rz = 0; }
        float basisLength = (float)Math.sqrt(rx*rx + ry*ry + rz*rz);
        rx /= Math.max(0.0001f,basisLength);
        ry /= Math.max(0.0001f,basisLength);
        rz /= Math.max(0.0001f,basisLength);
        float side2X = dy * rz - dz * ry;
        float side2Y = dz * rx - dx * rz;
        float side2Z = dx * ry - dy * rx;
        float side2Length = (float)Math.sqrt(
            side2X * side2X + side2Y * side2Y + side2Z * side2Z);
        if (side2Length < 0.001f) {
            side2X = 0.0f; side2Y = 0.0f; side2Z = 1.0f;
        } else {
            side2X /= side2Length; side2Y /= side2Length; side2Z /= side2Length;
        }
        // Donor: the common real-time midpoint-displacement construction used by cel-lab's
        // MIT lightning system. SOLUM lowers it to deterministic, allocation-free arrays so
        // core and glow share one conductive path for the lifetime of an event.
        fillMidpointPath(boltX, boltY, boltZ, trunk, seed,
            ox, oy, oz, ox + dx * length, oy + dy * length, oz + dz * length,
            rx, ry, rz, side2X, side2Y, side2Z, length * roughness);
        for (int index = 0; index < trunk; index++) {
            float a = index / (float)trunk;
            float b = (index + 1) / (float)trunk;
            float envelope = (float)Math.sin(Math.PI * (a + b) * 0.5f);
            float previousWidth = width * (0.92f - a * 0.48f);
            float segmentWidth = width * (0.92f - b * 0.48f);
            cameraFacingSide(boltX, boltY, boltZ, index, trunk, beamSideA);
            cameraFacingSide(boltX, boltY, boltZ, index + 1, trunk, beamSideB);
            addStripQuad(out,
                boltX[index] - beamSideA[0] * previousWidth, boltY[index] - beamSideA[1] * previousWidth,
                    boltZ[index] - beamSideA[2] * previousWidth,
                boltX[index] + beamSideA[0] * previousWidth, boltY[index] + beamSideA[1] * previousWidth,
                    boltZ[index] + beamSideA[2] * previousWidth,
                boltX[index + 1] + beamSideB[0] * segmentWidth,
                    boltY[index + 1] + beamSideB[1] * segmentWidth,
                    boltZ[index + 1] + beamSideB[2] * segmentWidth,
                boltX[index + 1] - beamSideB[0] * segmentWidth,
                    boltY[index + 1] - beamSideB[1] * segmentWidth,
                    boltZ[index + 1] - beamSideB[2] * segmentWidth,
                0.5f, 0.0f, 1.0f, 0.5f,
                red, green, blue, alpha * (0.82f + 0.18f * envelope));
            ribbonQuads++;
        }
        for (int index = 0; index < branches; index++) {
            // Stratify primary roots along the upper/middle trunk, rather than
            // allowing most of a short bounded branch budget to collect at the hit.
            float rootPhase = (index + 0.25f + hash01(seed + index*137)*0.5f)
                / Math.max(1, branches);
            int node = Math.max(1, Math.min(trunk - 1,
                (int)((0.10f + rootPhase * 0.66f) * trunk)));
            // Every third offshoot forks from the previous branch, not the trunk.
            // Reuse the preceding path before overwriting its scratch storage.
            boolean secondary = index % 3 == 2;
            int forkNode = 1 + (hash01(seed + index * 791) > 0.5f ? 1 : 0);
            float sx = secondary ? branchX[forkNode] : boltX[node];
            float sy = secondary ? branchY[forkNode] : boltY[node];
            float sz = secondary ? branchZ[forkNode] : boltZ[node];
            float sign = (index & 1) == 0 ? -1.0f : 1.0f;
            float azimuth = hash01(seed ^ index * 1193) * TAU;
            float ca = (float)Math.cos(azimuth);
            float sa = (float)Math.sin(azimuth);
            float lateralX = rx * ca + side2X * sa;
            float lateralY = ry * ca + side2Y * sa;
            float lateralZ = rz * ca + side2Z * sa;
            float branchLength = length * lengthRatio
                * (0.24f + hash01(seed + index * 733) * 0.76f)
                * (secondary ? 0.50f : 1.0f);
            float remaining = (ox + dx * length - sx) * dx
                + (oy + dy * length - sy) * dy + (oz + dz * length - sz) * dz;
            if (slope > 0.01f) branchLength = Math.min(branchLength,
                Math.max(0, remaining) * 0.9f / slope);
            float ex = sx + lateralX * branchLength * sign + dx * branchLength * slope;
            float ey = sy + lateralY * branchLength * sign + dy * branchLength * slope;
            float ez = sz + lateralZ * branchLength * sign + dz * branchLength * slope;
            // A camera-right offset collapses branches pointing camera-right into lines.
            // Use the perpendicular within the authored beam plane, as a ribbon join basis.
            float bx = lateralX * slope - dx * sign;
            float by = lateralY * slope - dy * sign;
            float bz = lateralZ * slope - dz * sign;
            float bn = (float)Math.sqrt(bx * bx + by * by + bz * bz);
            if (bn > 0.0001f) { bx /= bn; by /= bn; bz /= bn; }
            float branchWidth = width * (secondary ? 0.65f : 1.05f);
            fillMidpointPath(branchX, branchY, branchZ, branchSegments,
                seed ^ (index + 1) * 7919, sx, sy, sz, ex, ey, ez,
                bx, by, bz, side2X, side2Y, side2Z,
                branchLength * roughness * 0.95f);
            for (int segment = 0; segment < branchSegments; segment++) {
                cameraFacingSide(branchX, branchY, branchZ, segment, branchSegments, beamSideA);
                cameraFacingSide(branchX, branchY, branchZ, segment + 1, branchSegments, beamSideB);
                float wa = branchWidth * (1 - segment / (float)branchSegments * 0.40f);
                float wb = branchWidth
                    * (1 - (segment + 1) / (float)branchSegments * 0.40f);
                addStripQuad(out,
                    branchX[segment] - beamSideA[0] * wa, branchY[segment] - beamSideA[1] * wa,
                        branchZ[segment] - beamSideA[2] * wa,
                    branchX[segment] + beamSideA[0] * wa, branchY[segment] + beamSideA[1] * wa,
                        branchZ[segment] + beamSideA[2] * wa,
                    branchX[segment + 1] + beamSideB[0] * wb,
                        branchY[segment + 1] + beamSideB[1] * wb,
                        branchZ[segment + 1] + beamSideB[2] * wb,
                    branchX[segment + 1] - beamSideB[0] * wb,
                        branchY[segment + 1] - beamSideB[1] * wb,
                        branchZ[segment + 1] - beamSideB[2] * wb,
                    0.5f, 0.0f, 1.0f, 0.5f,
                    red, green, blue, alpha * 0.68f);
                // Continuous optical fade, not a triangle shrinking to a geometric tip.
                int first = out.position() - VERTICES_PER_QUAD * FLOATS_PER_VERTEX;
                for (int vertexIndex = 0; vertexIndex < VERTICES_PER_QUAD; vertexIndex++) {
                    float endT = (segment + (vertexIndex < 2 ? 0 : 1)) / (float)branchSegments;
                    int colorAlpha = first + vertexIndex * FLOATS_PER_VERTEX + 8;
                    out.put(colorAlpha, out.get(colorAlpha) * (float)Math.pow(1.0f - endT, 0.65));
                }
                ribbonQuads++;
            }
        }
    }

    private void cameraFacingSide(float[] xs, float[] ys, float[] zs,
            int node, int last, float[] result) {
        int a = Math.max(0, node - 1), b = Math.min(last, node + 1);
        float tx = xs[b] - xs[a], ty = ys[b] - ys[a], tz = zs[b] - zs[a];
        float fx = parameterFrame.cameraForwardX, fy = parameterFrame.cameraForwardY;
        float fz = parameterFrame.cameraForwardZ;
        float x = ty * fz - tz * fy, y = tz * fx - tx * fz, z = tx * fy - ty * fx;
        float norm = (float)Math.sqrt(x*x + y*y + z*z);
        if (norm < 0.00001f) { result[0] = 1; result[1] = 0; result[2] = 0; return; }
        result[0] = x / norm; result[1] = y / norm; result[2] = z / norm;
    }

    private void fillMidpointPath(
            float[] xs, float[] ys, float[] zs, int segments, int seed,
            float ax, float ay, float az, float bx, float by, float bz,
            float side1X, float side1Y, float side1Z,
            float side2X, float side2Y, float side2Z, float firstOffset) {
        xs[0] = ax; ys[0] = ay; zs[0] = az;
        xs[segments] = bx; ys[segments] = by; zs[segments] = bz;
        int step = segments;
        float offset = firstOffset;
        int level = 0;
        while (step > 1) {
            int half = step / 2;
            for (int left = 0; left < segments; left += step) {
                int middle = left + half;
                int right = left + step;
                float envelope = (float)Math.sin(Math.PI * middle / segments);
                float split = 0.35f + hash01(seed ^ middle * 313 ^ level * 109) * 0.30f;
                float jitter1 = beamNoise(seed ^ middle * 193 ^ level * 811, 0)
                    * offset * envelope;
                float jitter2 = beamNoise(seed ^ middle * 557 ^ level * 1291, 0)
                    * offset * 0.72f * envelope;
                xs[middle] = xs[left] + (xs[right] - xs[left]) * split
                    + side1X * jitter1 + side2X * jitter2;
                ys[middle] = ys[left] + (ys[right] - ys[left]) * split
                    + side1Y * jitter1 + side2Y * jitter2;
                zs[middle] = zs[left] + (zs[right] - zs[left]) * split
                    + side1Z * jitter1 + side2Z * jitter2;
            }
            step = half;
            offset *= 0.72f;
            level++;
        }
    }

    private static float beamNoise(int seed, float time) {
        // One event owns one coherent conductive path. A retrigger changes activeEvent/seed;
        // frames inside the same strike do not smoothly wander like a rope or a dancing beam.
        return hash01(seed) * 2.0f - 1.0f;
    }

    private static int linkedTubeSides(SolumVfxSystem.Layer layer) {
        for (SolumVfxSystem.Module module : layer.modules)
            if (module.enabled && module.type == SolumVfxSystem.ModuleType.LINKED_PARTICLE_TUBE)
                return (int)module.value.a(); // Compiler has admitted an integer in [3, 8].
        return 0;
    }

    private void collectLinkedTubeParticle(SolumVfxSystem.Layer layer,
            SolumVfxExecutionPlan.LayerPlan plan, int stateOffset, int seed,
            float t, float particleAge, float ox, float oy, float oz,
            SolumVfxSpacePose pose, float width,
            float red, float green, float blue, float alpha) {
        if (selectedParticle < 0 || tubeCount >= tubeX.length)
            throw new IllegalStateException("vfx_linked_tube_particle_capacity_or_clock_invalid");
        pointScratch[0] = pointScratch[1] = pointScratch[2] = 0.0f;
        if (!applyPlannedMotion(layer, plan, stateOffset + selectedParticle,
                selectedParticle, seed, t, particleAge, pointScratch)) return;
        pose.transformVector(pointScratch[0], pointScratch[1], pointScratch[2], pointScratch);
        int index = tubeCount++;
        tubeX[index] = ox + pointScratch[0];
        tubeY[index] = oy + pointScratch[1];
        tubeZ[index] = oz + pointScratch[2];
        tubeAge[index] = particleAge;
        tubeRadius[index] = width * 0.5f;
        tubeRed[index] = red;
        tubeGreen[index] = green;
        tubeBlue[index] = blue;
        tubeAlpha[index] = alpha;
    }

    /** Connected live particles, ordered by birth age; never a start-to-current fake beam. */
    private void flushLinkedTube(FloatBuffer out, int sides) {
        if (tubeCount < 2) return;
        for (int index = 0; index < tubeCount; index++) {
            int position = index;
            while (position > 0 && tubeAge[tubeOrder[position - 1]] < tubeAge[index]) {
                tubeOrder[position] = tubeOrder[position - 1];
                position--;
            }
            tubeOrder[position] = index;
        }
        // The basis must follow the *sorted ribbon path*, not raw ring-buffer
        // slots. Once slots wrap, a raw-slot basis folds the tube into spikes.
        for (int rank = 0; rank < tubeCount; rank++) {
            int a = tubeOrder[Math.max(0, rank - 1)];
            int b = tubeOrder[Math.min(tubeCount - 1, rank + 1)];
            float tx = tubeX[b] - tubeX[a];
            float ty = tubeY[b] - tubeY[a];
            float tz = tubeZ[b] - tubeZ[a];
            float length = (float)Math.sqrt(tx * tx + ty * ty + tz * tz);
            if (length < 0.00001f) {
                if (rank == 0) return;
                tx = tubeTangentX[rank - 1];
                ty = tubeTangentY[rank - 1];
                tz = tubeTangentZ[rank - 1];
            } else { tx /= length; ty /= length; tz /= length; }
            tubeTangentX[rank] = tx;
            tubeTangentY[rank] = ty;
            tubeTangentZ[rank] = tz;
            float sx, sy, sz;
            if (rank == 0) {
                float hx = Math.abs(ty) < 0.9f ? 0.0f : 1.0f;
                float hy = Math.abs(ty) < 0.9f ? 1.0f : 0.0f;
                sx = hy * tz; sy = -hx * tz; sz = hx * ty - hy * tx;
            } else {
                // Parallel transport the preceding side into the current tangent plane.
                float dot = tubeSideX[rank - 1] * tx + tubeSideY[rank - 1] * ty
                    + tubeSideZ[rank - 1] * tz;
                sx = tubeSideX[rank - 1] - dot * tx;
                sy = tubeSideY[rank - 1] - dot * ty;
                sz = tubeSideZ[rank - 1] - dot * tz;
            }
            float sl = (float)Math.sqrt(sx * sx + sy * sy + sz * sz);
            if (sl < 0.00001f) {
                if (Math.abs(ty) < 0.9f) { sx = tz; sy = 0; sz = -tx; }
                else { sx = 0; sy = -tz; sz = ty; }
                sl = (float)Math.sqrt(sx * sx + sy * sy + sz * sz);
            }
            tubeSideX[rank] = sx / sl;
            tubeSideY[rank] = sy / sl;
            tubeSideZ[rank] = sz / sl;
        }
        for (int segment = 0; segment + 1 < tubeCount; segment++) {
            int a = tubeOrder[segment], b = tubeOrder[segment + 1];
            float dx = tubeX[b] - tubeX[a], dy = tubeY[b] - tubeY[a],
                dz = tubeZ[b] - tubeZ[a];
            if (dx * dx + dy * dy + dz * dz < 0.00000001f) continue;
            float red = (tubeRed[a] + tubeRed[b]) * 0.5f;
            float green = (tubeGreen[a] + tubeGreen[b]) * 0.5f;
            float blue = (tubeBlue[a] + tubeBlue[b]) * 0.5f;
            float alpha = (tubeAlpha[a] + tubeAlpha[b]) * 0.5f;
            for (int face = 0; face < sides; face++) {
                if (out.remaining() < VERTICES_PER_QUAD * FLOATS_PER_VERTEX)
                    throw new IllegalStateException("vfx_linked_tube_quad_capacity_mismatch");
                float angle0 = TAU * face / sides, angle1 = TAU * (face + 1) / sides;
                float c0 = (float)Math.cos(angle0), s0 = (float)Math.sin(angle0);
                float c1 = (float)Math.cos(angle1), s1 = (float)Math.sin(angle1);
                float ax0 = tubeSideX[segment] * c0
                    + (tubeTangentY[segment] * tubeSideZ[segment]
                        - tubeTangentZ[segment] * tubeSideY[segment]) * s0;
                float ay0 = tubeSideY[segment] * c0
                    + (tubeTangentZ[segment] * tubeSideX[segment]
                        - tubeTangentX[segment] * tubeSideZ[segment]) * s0;
                float az0 = tubeSideZ[segment] * c0
                    + (tubeTangentX[segment] * tubeSideY[segment]
                        - tubeTangentY[segment] * tubeSideX[segment]) * s0;
                float ax1 = tubeSideX[segment] * c1
                    + (tubeTangentY[segment] * tubeSideZ[segment]
                        - tubeTangentZ[segment] * tubeSideY[segment]) * s1;
                float ay1 = tubeSideY[segment] * c1
                    + (tubeTangentZ[segment] * tubeSideX[segment]
                        - tubeTangentX[segment] * tubeSideZ[segment]) * s1;
                float az1 = tubeSideZ[segment] * c1
                    + (tubeTangentX[segment] * tubeSideY[segment]
                        - tubeTangentY[segment] * tubeSideX[segment]) * s1;
                float bx0 = tubeSideX[segment + 1] * c0
                    + (tubeTangentY[segment + 1] * tubeSideZ[segment + 1]
                        - tubeTangentZ[segment + 1] * tubeSideY[segment + 1]) * s0;
                float by0 = tubeSideY[segment + 1] * c0
                    + (tubeTangentZ[segment + 1] * tubeSideX[segment + 1]
                        - tubeTangentX[segment + 1] * tubeSideZ[segment + 1]) * s0;
                float bz0 = tubeSideZ[segment + 1] * c0
                    + (tubeTangentX[segment + 1] * tubeSideY[segment + 1]
                        - tubeTangentY[segment + 1] * tubeSideX[segment + 1]) * s0;
                float bx1 = tubeSideX[segment + 1] * c1
                    + (tubeTangentY[segment + 1] * tubeSideZ[segment + 1]
                        - tubeTangentZ[segment + 1] * tubeSideY[segment + 1]) * s1;
                float by1 = tubeSideY[segment + 1] * c1
                    + (tubeTangentZ[segment + 1] * tubeSideX[segment + 1]
                        - tubeTangentX[segment + 1] * tubeSideZ[segment + 1]) * s1;
                float bz1 = tubeSideZ[segment + 1] * c1
                    + (tubeTangentX[segment + 1] * tubeSideY[segment + 1]
                        - tubeTangentY[segment + 1] * tubeSideX[segment + 1]) * s1;
                float u0 = segment / (float)(tubeCount - 1);
                float u1 = (segment + 1) / (float)(tubeCount - 1);
                float v0 = face / (float)sides, v1 = (face + 1) / (float)sides;
                vertex(out, tubeX[a] + ax0 * tubeRadius[a], tubeY[a] + ay0 * tubeRadius[a],
                    tubeZ[a] + az0 * tubeRadius[a], u0, v0, red, green, blue, alpha);
                vertex(out, tubeX[a] + ax1 * tubeRadius[a], tubeY[a] + ay1 * tubeRadius[a],
                    tubeZ[a] + az1 * tubeRadius[a], u0, v1, red, green, blue, alpha);
                vertex(out, tubeX[b] + bx1 * tubeRadius[b], tubeY[b] + by1 * tubeRadius[b],
                    tubeZ[b] + bz1 * tubeRadius[b], u1, v1, red, green, blue, alpha);
                vertex(out, tubeX[b] + bx0 * tubeRadius[b], tubeY[b] + by0 * tubeRadius[b],
                    tubeZ[b] + bz0 * tubeRadius[b], u1, v0, red, green, blue, alpha);
                ribbonQuads++;
            }
        }
    }

    private void addRibbonLine(
            FloatBuffer out, SolumVfxSystem.Layer layer,
            float ax, float ay, float az, float bx, float by, float bz,
            float rx, float ry, float rz, float width,
            float red, float green, float blue, float alpha,
            float layerAge, int layerIndex) {
        float tx=bx-ax, ty=by-ay, tz=bz-az;
        float length=(float)Math.sqrt(tx*tx+ty*ty+tz*tz);
        if(length<0.0001f) return;
        float limit=moduleScalar(layer,SolumVfxSystem.ModuleType.RIBBON_LENGTH,0,
            0,currentEventEnergy,layerIndex);
        float keep=limit>0?Math.min(length,limit):length;
        if(limit>0 && Float.isFinite(hitAge)) keep=Math.max(0,keep-(age-hitAge)*parameterRecipe.speed);
        if(keep<0.0001f) return;
        ax=bx-tx/length*keep; ay=by-ty/length*keep; az=bz-tz/length*keep;
        if(!SolumVfxRibbonMath.facing(tx,ty,tz,
                parameterFrame.cameraX-(ax+bx)*.5f,parameterFrame.cameraY-(ay+by)*.5f,
                parameterFrame.cameraZ-(az+bz)*.5f,beamSideA)) return;
        rx=beamSideA[0]; ry=beamSideA[1]; rz=beamSideA[2];
        boolean flowing=moduleScalar(layer,SolumVfxSystem.ModuleType.RIBBON_FLOW,0,
            0,currentEventEnergy,layerIndex)>0;
        float noise=moduleScalar(layer,SolumVfxSystem.ModuleType.TURBULENCE,0,
            0,currentEventEnergy,layerIndex);
        SolumVfxSystem.Module pathProfile = null;
        SolumVfxSystem.Module coherentPath = null;
        for (SolumVfxSystem.Module module : layer.modules) {
            if (!module.enabled) continue;
            if (module.type == SolumVfxSystem.ModuleType.RIBBON_PROFILE) pathProfile = module;
            else if (module.type == SolumVfxSystem.ModuleType.COHERENT_ADVECTION)
                coherentPath = module;
        }
        float invLength=1.0f/length;
        float pathX=tx*invLength,pathY=ty*invLength,pathZ=tz*invLength;
        // A second stable path axis gives authored energy motion real volume instead of a
        // single screen-plane sine. Geometry remains camera-facing through rx/ry/rz.
        float nx=pathY*rz-pathZ*ry,ny=pathZ*rx-pathX*rz,nz=pathX*ry-pathY*rx;
        float nn=(float)Math.sqrt(nx*nx+ny*ny+nz*nz);
        if(nn>0.0001f){nx/=nn;ny/=nn;nz/=nn;} else {nx=0;ny=1;nz=0;}
        float advSide=0,advNormal=0,advFrequency=1,advSpeed=0;
        if(coherentPath!=null) {
            int pathSeed=layer.id.hashCode()^(int)(activeEvent^(activeEvent>>>32));
            advSide=sampleParameter(coherentPath.x,0,currentEventEnergy,0,age,pathSeed);
            advNormal=sampleParameter(coherentPath.y,0,currentEventEnergy,0,age,pathSeed^0x51f2);
            advFrequency=Math.max(.25f,Math.abs(sampleParameter(
                coherentPath.z,0,currentEventEnergy,0,age,pathSeed^0x18a7)));
            advSpeed=sampleParameter(coherentPath.value,0,currentEventEnergy,0,age,pathSeed^0x5ce1);
        }
        float phase=(hash01(layer.id.hashCode()^(int)activeEvent)-.5f)*(float)(Math.PI*2.0);
        int planes = Math.max(1, Math.min(3, Math.round(moduleScalar(layer,
            SolumVfxSystem.ModuleType.RIBBON_VOLUME, 1.0f,
            0, currentEventEnergy, layerIndex ^ 0x46d1))));
        int baseSegments = Math.max(1, layer.budget / planes);
        int segmentRemainder = Math.max(0, layer.budget - baseSegments * planes);
        for (int plane = 0; plane < planes; plane++) {
            int segments = baseSegments + (plane < segmentRemainder ? 1 : 0);
            float planeAngle = planes == 1 ? 0.0f
                : (float)Math.PI * plane / planes;
            float planeCos = (float)Math.cos(planeAngle);
            float planeSin = (float)Math.sin(planeAngle);
            float wrx = rx * planeCos + nx * planeSin;
            float wry = ry * planeCos + ny * planeSin;
            float wrz = rz * planeCos + nz * planeSin;
            for (int index = 0; index < segments; index++) {
            float a = index / (float)segments;
            float b = (index + 1) / (float)segments;
            int pathSeed=layer.id.hashCode()+index*193;
            float widthA=pathProfile==null?.18f+a*.82f:Math.max(.02f,sampleParameter(
                pathProfile.x,a,currentEventEnergy,0,age,pathSeed));
            float widthB=pathProfile==null?.18f+b*.82f:Math.max(.02f,sampleParameter(
                pathProfile.x,b,currentEventEnergy,0,age,pathSeed+1));
            float alphaA=pathProfile==null?.22f+a*.72f:clamp(sampleParameter(
                pathProfile.y,a,currentEventEnergy,0,age,pathSeed^0x2a77),0,1.5f);
            float alphaB=pathProfile==null?.22f+b*.72f:clamp(sampleParameter(
                pathProfile.y,b,currentEventEnergy,0,age,pathSeed^0x2a78),0,1.5f);
            float envA=pathProfile==null?(float)Math.sin(Math.PI*a):clamp(sampleParameter(
                pathProfile.z,a,currentEventEnergy,0,age,pathSeed^0x71c3),0,1.5f);
            float envB=pathProfile==null?(float)Math.sin(Math.PI*b):clamp(sampleParameter(
                pathProfile.z,b,currentEventEnergy,0,age,pathSeed^0x71c4),0,1.5f);
            float legacyA=(float)Math.sin(a*Math.PI*4.0f+layerAge*8.0f+layerIndex)*noise;
            float legacyB=(float)Math.sin(b*Math.PI*4.0f+layerAge*8.0f+layerIndex)*noise;
            float thetaA=(float)(Math.PI*2.0)*(advFrequency*a+advSpeed*layerAge)+phase;
            float thetaB=(float)(Math.PI*2.0)*(advFrequency*b+advSpeed*layerAge)+phase;
            float sideA=legacyA+envA*advSide*((float)Math.sin(thetaA)*.68f
                +(float)Math.sin(thetaA*2.17f+1.31f)*.32f);
            float sideB=legacyB+envB*advSide*((float)Math.sin(thetaB)*.68f
                +(float)Math.sin(thetaB*2.17f+1.31f)*.32f);
            float normalA=envA*advNormal*((float)Math.cos(thetaA*.73f+2.11f)*.72f
                +(float)Math.sin(thetaA*1.61f-.47f)*.28f);
            float normalB=envB*advNormal*((float)Math.cos(thetaB*.73f+2.11f)*.72f
                +(float)Math.sin(thetaB*1.61f-.47f)*.28f);
            float wa = width * widthA;
            float wb = width * widthB;
            float x0 = ax + (bx - ax) * a + rx * sideA + nx * normalA;
            float y0 = ay + (by - ay) * a + ry * sideA + ny * normalA;
            float z0 = az + (bz - az) * a + rz * sideA + nz * normalA;
            float x1 = ax + (bx - ax) * b + rx * sideB + nx * normalB;
            float y1 = ay + (by - ay) * b + ry * sideB + ny * normalB;
            float z1 = az + (bz - az) * b + rz * sideB + nz * normalB;
            addStripQuad(out,
                x0 - wrx * wa, y0 - wry * wa, z0 - wrz * wa,
                x0 + wrx * wa, y0 + wry * wa, z0 + wrz * wa,
                x1 + wrx * wb, y1 + wry * wb, z1 + wrz * wb,
                x1 - wrx * wb, y1 - wry * wb, z1 - wrz * wb,
                0.5f, 0, 1, 0.5f, red, green, blue, alpha * (alphaA+alphaB)*.5f);
            if(flowing) {
                // Continuous longitudinal coordinates; no atlas slice repeated per quad.
                int first=out.position()-VERTICES_PER_QUAD*FLOATS_PER_VERTEX;
                for(int v=0;v<4;v++) {
                    out.put(first+v*FLOATS_PER_VERTEX+3, v<2?a:b);
                    out.put(first+v*FLOATS_PER_VERTEX+12,-2.0f-Math.abs(layerEdgeSoftness));
                }
            }
            ribbonQuads++;
            }
        }
    }

    private void addRing(
            FloatBuffer out, int budget, float x, float y, float z,
            float radius, float width, float red, float green, float blue, float alpha,
            boolean mesh, float normalX, float normalY, float normalZ) {
        int segments = Math.max(3, budget);
        float inner = Math.max(0.01f, radius - width * 0.5f);
        float outer = Math.max(inner + 0.01f, radius + width * 0.5f);
        float rotation = age * 0.7f;
        float nl = (float)Math.sqrt(normalX * normalX + normalY * normalY + normalZ * normalZ);
        float nx = nl > 0.0001f ? normalX / nl : 0;
        float ny = nl > 0.0001f ? normalY / nl : 1;
        float nz = nl > 0.0001f ? normalZ / nl : 0;
        float tx = Math.abs(nx) < 0.9f ? 1 - nx * nx : -ny * nx;
        float ty = Math.abs(nx) < 0.9f ? -nx * ny : 1 - ny * ny;
        float tz = Math.abs(nx) < 0.9f ? -nx * nz : -ny * nz;
        float tl = (float)Math.sqrt(tx * tx + ty * ty + tz * tz);
        tx /= tl; ty /= tl; tz /= tl;
        float bx = ty * nz - tz * ny, by = tz * nx - tx * nz, bz = tx * ny - ty * nx;
        for (int index = 0; index < segments; index++) {
            float a = rotation + TAU * index / segments;
            float b = rotation + TAU * (index + 1) / segments;
            float ca = (float)Math.cos(a), sa = (float)Math.sin(a);
            float cb = (float)Math.cos(b), sb = (float)Math.sin(b);
            float ax = ca * tx + sa * bx, ay = ca * ty + sa * by, az = ca * tz + sa * bz;
            float cx = cb * tx + sb * bx, cy = cb * ty + sb * by, cz = cb * tz + sb * bz;
            addStripQuad(out,
                x + ax * inner, y + ay * inner, z + az * inner,
                x + ax * outer, y + ay * outer, z + az * outer,
                x + cx * outer, y + cy * outer, z + cz * outer,
                x + cx * inner, y + cy * inner, z + cz * inner,
                0, 0.5f, 0.5f, 1, red, green, blue, alpha);
            if (mesh) meshQuads++; else ribbonQuads++;
        }
    }

    private boolean applyPlannedMotion(
            SolumVfxSystem.Layer layer, SolumVfxExecutionPlan.LayerPlan plan,
            int stateIndex, int index, int seedBase,
            float t, float layerAge, float[] point) {
        if (plan == null || plan.mode == SolumVfxExecutionPlan.Mode.STATELESS_ANALYTIC) {
            statelessElements++;
            return applyMotion(layer, index, seedBase, t, layerAge, point);
        }
        statefulElements++;
        return applyStatefulMotion(
            layer, stateIndex, index, seedBase, t, layerAge, point);
    }

    /** Persistent feedback path used only when compiler capabilities require it. */
    private boolean applyStatefulMotion(
            SolumVfxSystem.Layer layer, int stateIndex, int index, int seedBase,
            float t, float layerAge, float[] point) {
        if (stateIndex < 0 || stateIndex >= MAX_STATEFUL_ELEMENTS) return false;
        int seed = seedBase + index * 257;
        if (!statefulInitialized[stateIndex]) {
            statefulInitialized[stateIndex] = true;
            statefulActive[stateIndex] = true;
            applyPositionOffset(layer, t, seed, point);
            statefulX[stateIndex] = point[0];
            statefulY[stateIndex] = point[1];
            statefulZ[stateIndex] = point[2];
            float vx = 0, vy = 0, vz = 0;
            for (SolumVfxSystem.Module module : layer.modules) {
                if (module.enabled && module.type == SolumVfxSystem.ModuleType.RADIAL_VELOCITY) {
                    float azimuth = TAU * (index * 0.618033989f + hash01(seedBase))
                        + sampleParameter(module.z,t,1,impactY,age,seed);
                    float speed = sampleParameter(module.x,t,1,impactY,age,seed);
                    float elevation = clamp(sampleParameter(module.y,t,1,impactY,age,seed ^ 0x59bf),-1,1);
                    float planar = (float)Math.sqrt(Math.max(0,1-elevation*elevation));
                    vx += (float)Math.cos(azimuth)*planar*speed;
                    vy += elevation*speed;
                    vz += (float)Math.sin(azimuth)*planar*speed;
                    continue;
                }
                if (!module.enabled
                        || module.type != SolumVfxSystem.ModuleType.INITIAL_VELOCITY) continue;
                float scalar = sampleParameter(module.value, t, 1, impactY, age, seed);
                float x = sampleParameter(module.x, t, 1, impactY, age, seed);
                float y = sampleParameter(module.y, t, 1, impactY, age, seed ^ 1);
                float z = sampleParameter(module.z, t, 1, impactY, age, seed ^ 2);
                if (Math.abs(x) + Math.abs(y) + Math.abs(z) < 0.0001f) {
                    vx += directionX * scalar;
                    vy += directionY * scalar;
                    vz += directionZ * scalar;
                } else {
                    vx += x; vy += y; vz += z;
                }
            }
            statefulVx[stateIndex] = vx;
            statefulVy[stateIndex] = vy;
            statefulVz[stateIndex] = vz;
        }
        if (!statefulActive[stateIndex]) return false;
        float ax = 0, ay = 0, az = 0, gravity = 0, drag = 0;
        SolumVfxSystem.CollisionResponse collision = null;
        for (SolumVfxSystem.Module module : layer.modules) {
            if (!module.enabled) continue;
            float value = sampleParameter(module.value, t, 1, impactY, age, seed);
            switch (module.type) {
                case ACCELERATION:
                    ax += sampleParameter(module.x, t, 1, impactY, age, seed);
                    ay += sampleParameter(module.y, t, 1, impactY, age, seed ^ 1);
                    az += sampleParameter(module.z, t, 1, impactY, age, seed ^ 2);
                    break;
                case GRAVITY: gravity += value; break;
                case DRAG: drag += Math.max(0, value); break;
                case TARGET_INFLUENCE:
                    ax += directionX * value; ay += directionY * value;
                    az += directionZ * value; break;
                case COLLISION: collision = module.collisionResponse; break;
                default: break;
            }
        }
        float dt = simulationDeltaSeconds;
        float damping = 1.0f / (1.0f + drag * dt);
        statefulVx[stateIndex] = (statefulVx[stateIndex] + ax * dt) * damping;
        statefulVy[stateIndex] = (statefulVy[stateIndex] + (ay - gravity) * dt) * damping;
        statefulVz[stateIndex] = (statefulVz[stateIndex] + az * dt) * damping;
        statefulX[stateIndex] += statefulVx[stateIndex] * dt;
        statefulY[stateIndex] += statefulVy[stateIndex] * dt;
        statefulZ[stateIndex] += statefulVz[stateIndex] * dt;
        if (collision != null && statefulY[stateIndex] < 0.0f) {
            switch (collision) {
                case KILL:
                    statefulActive[stateIndex] = false;
                    return false;
                case BOUNCE:
                    statefulY[stateIndex] = 0.01f;
                    statefulVy[stateIndex] = Math.abs(statefulVy[stateIndex]) * 0.55f;
                    break;
                case SLIDE:
                    statefulY[stateIndex] = 0.01f;
                    statefulVy[stateIndex] = 0.0f;
                    statefulVx[stateIndex] *= 0.88f;
                    statefulVz[stateIndex] *= 0.88f;
                    break;
                case STICK:
                case SPAWN_EVENT:
                    statefulY[stateIndex] = 0.015f;
                    statefulVx[stateIndex] = statefulVy[stateIndex] = statefulVz[stateIndex] = 0;
                    break;
                default: break;
            }
        }
        point[0] = statefulX[stateIndex];
        point[1] = statefulY[stateIndex];
        point[2] = statefulZ[stateIndex];
        for (SolumVfxSystem.Module module : layer.modules) {
            if (!module.enabled) continue;
            float value = sampleParameter(module.value, t, 1, impactY, age, seed);
            if (module.type == SolumVfxSystem.ModuleType.VORTEX) {
                rotateAroundAuthoredAxis(module, t, seed, value * layerAge, point);
            } else if (module.type == SolumVfxSystem.ModuleType.ORBIT) {
                rotateY(point, value * layerAge);
            } else if (module.type == SolumVfxSystem.ModuleType.TURBULENCE) {
                point[0] += sampleParameter(module.value, t, 1, impactY, age, seed ^ 17);
                point[1] += sampleParameter(module.value, t, 1, impactY, age, seed ^ 29) * 0.55f;
                point[2] += sampleParameter(module.value, t, 1, impactY, age, seed ^ 47);
            }
        }
        return true;
    }

    private boolean applyMotion(
            SolumVfxSystem.Layer layer, int index, int seedBase,
            float t, float layerAge, float[] point) {
        int seed = seedBase + index * 257;
        applyPositionOffset(layer, t, seed, point);
        float velocityX = 0, velocityY = 0, velocityZ = 0;
        float accelerationX = 0, accelerationY = 0, accelerationZ = 0;
        float drag = 0;
        float gravity = 0;
        SolumVfxSystem.CollisionResponse collisionResponse = null;
        for (SolumVfxSystem.Module module : layer.modules) {
            if (!module.enabled) continue;
            float value = sampleParameter(module.value, t, 1.0f, impactY, age, seed);
            switch (module.type) {
                case RADIAL_VELOCITY:
                    // Solid-angle strata around local +Y. X=speed, Y=cos(polar),
                    // Z=azimuth offset. Transform into the event basis once downstream.
                    float azimuth = TAU * (index * 0.618033989f + hash01(seedBase))
                        + sampleParameter(module.z,t,1,impactY,age,seed);
                    float speed = sampleParameter(module.x, t, 1, impactY, age, seed);
                    float elevation = clamp(sampleParameter(module.y, t, 1,
                        impactY, age, seed ^ 0x59bf), -1, 1);
                    float planar = (float)Math.sqrt(Math.max(0, 1-elevation*elevation));
                    velocityX += (float)Math.cos(azimuth) * planar * speed;
                    velocityY += elevation * speed;
                    velocityZ += (float)Math.sin(azimuth) * planar * speed;
                    break;
                case INITIAL_VELOCITY:
                    float vx = sampleParameter(module.x, t, 1.0f, impactY, age, seed);
                    float vy = sampleParameter(module.y, t, 1.0f, impactY, age, seed ^ 1);
                    float vz = sampleParameter(module.z, t, 1.0f, impactY, age, seed ^ 2);
                    if (Math.abs(vx) + Math.abs(vy) + Math.abs(vz) < 0.0001f) {
                        velocityX += directionX * value;
                        velocityY += directionY * value;
                        velocityZ += directionZ * value;
                    } else {
                        velocityX += vx; velocityY += vy; velocityZ += vz;
                    }
                    break;
                case ACCELERATION:
                    accelerationX += sampleParameter(module.x, t, 1, impactY, age, seed);
                    accelerationY += sampleParameter(module.y, t, 1, impactY, age, seed ^ 1);
                    accelerationZ += sampleParameter(module.z, t, 1, impactY, age, seed ^ 2);
                    break;
                case GRAVITY: gravity += value; break;
                case DRAG: drag += Math.max(0, value); break;
                case VORTEX:
                    rotateAroundAuthoredAxis(module, t, seed, value * layerAge, point);
                    break;
                case ORBIT:
                    rotateY(point, value * layerAge);
                    break;
                case ATTRACTOR:
                    point[0] *= Math.max(0, 1.0f - value * layerAge);
                    point[1] *= Math.max(0, 1.0f - value * layerAge);
                    point[2] *= Math.max(0, 1.0f - value * layerAge);
                    break;
                case REPULSOR:
                    point[0] *= 1.0f + Math.max(0, value) * layerAge;
                    point[1] *= 1.0f + Math.max(0, value) * layerAge;
                    point[2] *= 1.0f + Math.max(0, value) * layerAge;
                    break;
                case TURBULENCE:
                    point[0] += sampleParameter(module.value, t, 1, impactY, age, seed ^ 17);
                    point[1] += sampleParameter(module.value, t, 1, impactY, age, seed ^ 29) * 0.55f;
                    point[2] += sampleParameter(module.value, t, 1, impactY, age, seed ^ 47);
                    break;
                case TARGET_INFLUENCE:
                    point[0] += directionX * value * layerAge;
                    point[1] += directionY * value * layerAge;
                    point[2] += directionZ * value * layerAge;
                    break;
                case COHERENT_ADVECTION:
                    SolumVfxCoherentFlow.displace(point, layerAge, value,
                        sampleParameter(module.x, t, 1, impactY, age, seed),
                        sampleParameter(module.y, t, 1, impactY, age, seed), 0);
                    break;
                case COLLISION: collisionResponse = module.collisionResponse; break;
                default: break;
            }
        }
        float dragFactor = 1.0f / (1.0f + drag * layerAge);
        point[0] += velocityX * layerAge * dragFactor
            + accelerationX * layerAge * layerAge * 0.5f;
        point[1] += velocityY * layerAge * dragFactor
            + (accelerationY - gravity) * layerAge * layerAge * 0.5f;
        point[2] += velocityZ * layerAge * dragFactor
            + accelerationZ * layerAge * layerAge * 0.5f;
        float worldY = impactY + point[1];
        if (collisionResponse != null && worldY < impactY) {
            switch (collisionResponse) {
                case KILL: return false;
                case BOUNCE: point[1] = Math.abs(point[1]) * 0.55f; break;
                case SLIDE: point[1] = 0.01f; break;
                case STICK: point[1] = 0.015f; break;
                case SPAWN_EVENT: point[1] = 0.02f; break;
                default: break;
            }
        }
        return true;
    }

    private boolean sourceLocalSpace(SolumVfxSystem.Layer layer) {
        return birthContextProvider!=null && birthContextProvider.supportsRecordedSourcePlayback()
            ? layer.space!=SolumVfxSystem.Space.WORLD : layer.birthProgram.localSpace;
    }
    private boolean sourceRecordedOwnerScale(SolumVfxSystem.Layer layer) {
        return birthContextProvider!=null && birthContextProvider.hasRecordedComponentPose()
            && sourceLocalSpace(layer);
    }
    private void applyPositionOffset(
            SolumVfxSystem.Layer layer, float t, int seed, float[] point) {
        if(selectedBirth!=null && sourceLocalSpace(layer)) {
            point[0]+=selectedBirth.get(SolumVfxBirthProgram.Field.POSITION,1)*.01f;
            point[1]+=selectedBirth.get(SolumVfxBirthProgram.Field.POSITION,2)*.01f;
            point[2]-=selectedBirth.get(SolumVfxBirthProgram.Field.POSITION,0)*.01f;
        }
        for (SolumVfxSystem.Module module : layer.modules) {
            if (!module.enabled || module.type != SolumVfxSystem.ModuleType.POSITION_OFFSET)
                continue;
            point[0] += sampleParameter(module.x, t, 1, impactY, age, seed);
            point[1] += sampleParameter(module.y, t, 1, impactY, age, seed ^ 1);
            point[2] += sampleParameter(module.z, t, 1, impactY, age, seed ^ 2);
            return;
        }
    }

    private void clearStatefulParticles() {
        Arrays.fill(statefulInitialized, false);
        Arrays.fill(statefulActive, false);
        Arrays.fill(statefulVx, 0.0f);
        Arrays.fill(statefulVy, 0.0f);
        Arrays.fill(statefulVz, 0.0f);
    }

    private static void sampleShape(
            SolumVfxSystem.SpawnShape shape, int index, int count, float radius, int seed,
            float dx, float dy, float dz, float[] out) {
        float u = (index + 0.5f) / Math.max(1.0f, count);
        float h0 = hash01(seed + index * 73);
        float h1 = hash01(seed ^ index * 193 + 19);
        // Golden-angle strata cover the entire azimuth. Multiplying normalized u by
        // the golden fraction formerly placed every particle in only part of a turn.
        float angle = TAU * (index * 0.6180339f + hash01(seed) + h0 * 0.10f);
        float cs = (float)Math.cos(angle);
        float sn = (float)Math.sin(angle);
        out[0] = out[1] = out[2] = 0.0f;
        switch (shape) {
            case LINE:
                out[0] = dx * radius * u; out[1] = dy * radius * u; out[2] = dz * radius * u;
                break;
            case BOX:
                out[0] = (h0 * 2 - 1) * radius;
                out[1] = (h1 * 2 - 1) * radius;
                out[2] = (hash01(seed + index * 311) * 2 - 1) * radius;
                break;
            case SPHERE:
            case SHELL:
            case HEMISPHERE:
            case MESH_SURFACE:
            case MESH_VOLUME_SDF:
                float y = 1.0f - 2.0f * u;
                if (shape == SolumVfxSystem.SpawnShape.HEMISPHERE) y = Math.abs(y);
                float plane = (float)Math.sqrt(Math.max(0, 1.0f - y * y));
                float radial = shape == SolumVfxSystem.SpawnShape.SPHERE
                    || shape == SolumVfxSystem.SpawnShape.HEMISPHERE
                    || shape == SolumVfxSystem.SpawnShape.MESH_VOLUME_SDF
                    ? radius * (float)Math.cbrt(h1) : radius;
                out[0] = cs * plane * radial; out[1] = y * radial; out[2] = sn * plane * radial;
                break;
            case CONE:
                float spread = radius * (0.2f + u * 0.8f);
                out[0] = dx * radius * (0.35f + u) + cs * spread * 0.42f;
                out[1] = Math.abs(dy) * radius * (0.35f + u) + Math.abs(sn) * spread * 0.52f;
                out[2] = dz * radius * (0.35f + u) + sn * spread * 0.42f;
                break;
            case RING:
                out[0] = cs * radius; out[2] = sn * radius;
                break;
            case DISC:
                float disc = radius * (float)Math.sqrt(u);
                out[0] = cs * disc; out[2] = sn * disc;
                break;
            case POINT:
            default:
                break;
        }
    }

    private float moduleScalar(
            SolumVfxSystem.Layer layer, SolumVfxSystem.ModuleType type,
            float fallback, float t, float eventValue, int seed) {
        for (SolumVfxSystem.Module module : layer.modules) {
            if (module.enabled && module.type == type) {
                return sampleParameter(module.value, t, eventValue, 0, age, seed);
            }
        }
        return fallback;
    }

    private static boolean hasModule(
            SolumVfxSystem.Layer layer, SolumVfxSystem.ModuleType type) {
        for (SolumVfxSystem.Module module : layer.modules) {
            if (module.enabled && module.type == type) return true;
        }
        return false;
    }

    private void resetImportedStreamReceipts() {
        indexedSurfaceFallback="";
        cppSurfaceMeshInstances=0;
        cppFunctionMeshInstances=0;
        indexedMeshAngularInstances = 0;
        indexedMeshAxisScaleInstances = 0;
        dynamicMaterialParticles = 0;
        currentColorParticles = 0;
        dynamic0MinX = dynamic0MinZ = Float.POSITIVE_INFINITY;
        dynamic0MaxX = dynamic0MaxZ = Float.NEGATIVE_INFINITY;
        dynamic0MinW = Float.POSITIVE_INFINITY;
        dynamic0MaxW = Float.NEGATIVE_INFINITY;
    }

    private String importedStreamReceipt() {
        if (dynamicMaterialParticles == 0) {
            return "_ANGULAR_MESH_ACTUAL_" + indexedMeshAngularInstances
                + "_MESH_AXIS_SCALE_ACTUAL_" + indexedMeshAxisScaleInstances
                + "_DYNAMIC0_PARTICLES_0_COLOR_RGBA_ACTUAL_" + currentColorParticles;
        }
        return "_ANGULAR_MESH_ACTUAL_" + indexedMeshAngularInstances
            + "_MESH_AXIS_SCALE_ACTUAL_" + indexedMeshAxisScaleInstances
            + "_DYNAMIC0_PARTICLES_" + dynamicMaterialParticles
            + "_COLOR_RGBA_ACTUAL_" + currentColorParticles
            + "_DYNAMIC0_X_" + format3(dynamic0MinX) + "_" + format3(dynamic0MaxX)
            + "_DYNAMIC0_Z_" + format3(dynamic0MinZ) + "_" + format3(dynamic0MaxZ)
            + "_DYNAMIC0_W_" + format3(dynamic0MinW) + "_" + format3(dynamic0MaxW);
    }

    private float sampleParameter(
            SolumVfxParameterSource source, float normalizedAge, float eventValue,
            float worldValue, float timeSeconds, int seed) {
        if (source == null) return 0.0f;
        if (source.kind == SolumVfxParameterSource.Kind.EVENT_VALUE
                || source.kind == SolumVfxParameterSource.Kind.SIMPLE_FORMULA) {
            eventValue = currentEventEnergy;
        }
        if (source.kind == SolumVfxParameterSource.Kind.WORLD_VALUE) {
            if ("height".equals(source.inputId)) worldValue = impactY;
            else if ("surface.hardness".equals(source.inputId)) worldValue = surfaceProfile.hardnessHint;
            else if ("surface.wetness".equals(source.inputId)) worldValue = surfaceProfile.wetnessHint;
            else if ("surface.thermal".equals(source.inputId)) worldValue = surfaceProfile.thermalHint;
            else if ("ambient".equals(source.inputId) && parameterFrame != null)
                worldValue = (parameterFrame.ambientFogR + parameterFrame.ambientFogG
                    + parameterFrame.ambientFogB) / 3.0f;
            else worldValue = parameterFrame != null && parameterFrame.worldValues != null
                ? parameterFrame.worldValues.resolve(source.inputId, 0.0f) : 0.0f;
        }
        return source.sample(normalizedAge, eventValue, worldValue, timeSeconds, seed,
            parameterResolver);
    }

    private static boolean surfaceMatches(
            SolumVfxSystem.SurfaceFilter filter, SolumVfxRecipe.SurfaceSemantic surface) {
        if (filter == SolumVfxSystem.SurfaceFilter.ANY) return true;
        return filter.name().equals(surface == null ? "UNKNOWN" : surface.name());
    }

    private static boolean systemHasTrigger(
            SolumVfxSystem system, SolumVfxSystem.EventTrigger trigger) {
        for (SolumVfxSystem.Layer layer : system.layers) if (layer.hasTrigger(trigger)) return true;
        return false;
    }

    private static boolean systemNeedsCollision(SolumVfxSystem system) {
        if (system == null) return false;
        if (systemHasTrigger(system, SolumVfxSystem.EventTrigger.ON_COLLISION)) return true;
        for (SolumVfxSystem.Layer layer : system.layers) {
            for (SolumVfxSystem.Module module : layer.modules) {
                if (module.enabled && module.type == SolumVfxSystem.ModuleType.COLLISION
                        && module.collisionMode != SolumVfxSystem.CollisionMode.NONE) return true;
            }
        }
        return false;
    }

    private int countFiredWorldEffectBindings(SolumVfxSystem system) {
        if (system == null || !Float.isFinite(hitAge)) return 0;
        int count = 0;
        for (int layerIndex = 0; layerIndex < system.layers.length; layerIndex++) {
            SolumVfxSystem.Layer layer = system.layers[layerIndex];
            if (!layer.enabled || !surfaceMatches(layer.surfaceFilter, impactSurface)) continue;
            for (int bindingIndex = 0; bindingIndex < layer.events.length; bindingIndex++) {
                SolumVfxSystem.EventBinding binding = layer.events[bindingIndex];
                if (binding.trigger == SolumVfxSystem.EventTrigger.ON_COLLISION
                        && binding.action == SolumVfxSystem.EventActionType.WORLD_EFFECT_REQUEST
                        && binding.worldEffectType != SolumVfxWorldEffectRequest.Type.NONE
                        && currentExecution.fired(layerIndex, bindingIndex)) count++;
            }
        }
        return count;
    }

    private SolumVfxImpactOutcome currentImpactOutcome() {
        return new SolumVfxImpactOutcome(
            impactSource, actualImpact, hitAge, impactQueryCapabilityId, collisionStatus,
            (int)Math.min(Integer.MAX_VALUE, currentExecution.childCount),
            worldEffectBindingsFired);
    }

    private static SolumVfxRecipe.SurfaceSemantic parseSurface(String value) {
        if (value == null) return SolumVfxRecipe.SurfaceSemantic.UNKNOWN;
        try { return SolumVfxRecipe.SurfaceSemantic.valueOf(value); }
        catch (IllegalArgumentException ignored) { return SolumVfxRecipe.SurfaceSemantic.UNKNOWN; }
    }

    private static void rotateY(float[] point, float angle) {
        float cs = (float)Math.cos(angle);
        float sn = (float)Math.sin(angle);
        float x = point[0] * cs - point[2] * sn;
        point[2] = point[0] * sn + point[2] * cs;
        point[0] = x;
    }

    /** Axis-aware VORTEX contract. Legacy scalar modules remain exact +Y rotations. */
    private void rotateAroundAuthoredAxis(
            SolumVfxSystem.Module module, float t, int seed, float angle, float[] point) {
        float x = sampleParameter(module.x, t, 1, impactY, age, seed);
        float y = sampleParameter(module.y, t, 1, impactY, age, seed ^ 1);
        float z = sampleParameter(module.z, t, 1, impactY, age, seed ^ 2);
        float length = (float)Math.sqrt(x * x + y * y + z * z);
        if (!Float.isFinite(length) || length < 0.0001f) {
            rotateY(point, angle);
            return;
        }
        x /= length;
        y /= length;
        z /= length;
        float cs = (float)Math.cos(angle);
        float sn = (float)Math.sin(angle);
        float dot = x * point[0] + y * point[1] + z * point[2];
        float crossX = y * point[2] - z * point[1];
        float crossY = z * point[0] - x * point[2];
        float crossZ = x * point[1] - y * point[0];
        float keep = 1.0f - cs;
        float px = point[0] * cs + crossX * sn + x * dot * keep;
        float py = point[1] * cs + crossY * sn + y * dot * keep;
        float pz = point[2] * cs + crossZ * sn + z * dot * keep;
        point[0] = px;
        point[1] = py;
        point[2] = pz;
    }

    private static float hash01(int seed) {
        int value = seed;
        value ^= value >>> 16;
        value *= 0x7feb352d;
        value ^= value >>> 15;
        value *= 0x846ca68b;
        value ^= value >>> 16;
        return (value & 0x00ffffff) / 16777215.0f;
    }

    private void legacyBuildGeometry(
            SolumVfxFrameContext frame, SolumVfxHeroRequest request,
            SolumVfxRecipe recipe, FloatBuffer out) {
        float flight = recipe.durationSeconds * 0.52f;
        float impactAge = Math.max(0.0f, age - flight);
        float flightT = clamp(age / Math.max(0.01f, flight), 0.0f, 1.0f);
        float travel = Math.min(recipe.speed * flight, 8.0f);
        float ease = flightT * flightT * (3.0f - 2.0f * flightT);
        float px = startX + directionX * travel * ease;
        float py = startY + directionY * travel * ease + (float)Math.sin(flightT * Math.PI) * 0.18f;
        float pz = startZ + directionZ * travel * ease;
        float endX = request.impact == null
            ? startX + directionX * travel : request.impact.positionX;
        float endY = request.impact == null
            ? startY + directionY * travel : request.impact.positionY;
        float endZ = request.impact == null
            ? startZ + directionZ * travel : request.impact.positionZ;
        float horizontal = (float)Math.sqrt(
            frame.cameraForwardX * frame.cameraForwardX
                + frame.cameraForwardZ * frame.cameraForwardZ);
        float rightX = horizontal > 0.001f ? -frame.cameraForwardZ / horizontal : 1.0f;
        float rightY = 0.0f;
        float rightZ = horizontal > 0.001f ? frame.cameraForwardX / horizontal : 0.0f;
        float upX = -rightZ * frame.cameraForwardY;
        float upY = rightZ * frame.cameraForwardX - rightX * frame.cameraForwardZ;
        float upZ = rightX * frame.cameraForwardY;
        float upLength = (float)Math.sqrt(upX * upX + upY * upY + upZ * upZ);
        if (upLength < 0.001f) { upX = 0; upY = 1; upZ = 0; }
        else { upX /= upLength; upY /= upLength; upZ /= upLength; }
        if (age <= flight + 0.04f) {
            float pulse = 0.92f + 0.08f * (float)Math.sin(age * 31.0f);
            addBillboard(out, px, py, pz, rightX, rightY, rightZ, upX, upY, upZ,
                0.34f * recipe.size * pulse, 0.0f, 0.0f, 0.5f, 0.5f,
                recipe.primaryR, recipe.primaryG, recipe.primaryB, recipe.intensity);
            addBillboard(out, px, py, pz, rightX, rightY, rightZ, upX, upY, upZ,
                0.18f * recipe.size, 0.0f, 0.0f, 0.5f, 0.5f,
                1.0f, 0.92f, 0.72f, 0.92f * recipe.intensity);
            float orbit = age * 7.0f;
            for (int i = 0; i < 3; i++) {
                float a = orbit + i * TAU / 3.0f;
                float ox = ((float)Math.cos(a) * rightX + (float)Math.sin(a) * upX)
                    * 0.30f * recipe.size;
                float oy = ((float)Math.cos(a) * rightY + (float)Math.sin(a) * upY)
                    * 0.30f * recipe.size;
                float oz = ((float)Math.cos(a) * rightZ + (float)Math.sin(a) * upZ)
                    * 0.30f * recipe.size;
                addBillboard(out, px + ox, py + oy, pz + oz,
                    rightX, rightY, rightZ, upX, upY, upZ,
                    0.075f * recipe.size, 0.0f, 0.5f, 0.5f, 1.0f,
                    recipe.accentR, recipe.accentG, recipe.accentB, 0.78f);
            }
            buildRibbon(out, recipe, px, py, pz, rightX, rightY, rightZ);
            setLight(true, px, py, pz,
                recipe.lightIntensity * recipe.intensity * (0.78f + pulse * 0.22f), recipe);
        } else {
            float impactT = clamp(impactAge / Math.max(0.15f, recipe.durationSeconds - flight), 0, 1);
            float envelope = (1.0f - impactT) * (1.0f - impactT);
            buildImpact(out, recipe, endX, endY, endZ,
                rightX, rightY, rightZ, upX, upY, upZ, impactT, envelope);
            setLight(envelope > 0.02f, endX, endY + 0.16f, endZ,
                recipe.lightIntensity * recipe.intensity * envelope * 1.75f, recipe);
        }
    }

    private void buildRibbon(
            FloatBuffer out, SolumVfxRecipe recipe,
            float px, float py, float pz,
            float rx, float ry, float rz) {
        int segments = 14;
        float dx = px - startX;
        float dy = py - startY;
        float dz = pz - startZ;
        for (int i = 0; i < segments; i++) {
            float a = i / (float)segments;
            float b = (i + 1) / (float)segments;
            float ax = startX + dx * a;
            float ay = startY + dy * a + (float)Math.sin(a * Math.PI * 3.0f + age * 8.0f) * 0.035f;
            float az = startZ + dz * a;
            float bx = startX + dx * b;
            float by = startY + dy * b + (float)Math.sin(b * Math.PI * 3.0f + age * 8.0f) * 0.035f;
            float bz = startZ + dz * b;
            float wa = recipe.ribbonWidth * recipe.size * (0.18f + 0.82f * a);
            float wb = recipe.ribbonWidth * recipe.size * (0.18f + 0.82f * b);
            addQuad(out,
                ax - rx * wa, ay - ry * wa, az - rz * wa,
                ax + rx * wa, ay + ry * wa, az + rz * wa,
                bx + rx * wb, by + ry * wb, bz + rz * wb,
                bx - rx * wb, by - ry * wb, bz - rz * wb,
                0.5f, 0.0f, 1.0f, 0.5f,
                recipe.primaryR, recipe.primaryG, recipe.primaryB,
                recipe.intensity * (0.20f + a * 0.62f));
            ribbonQuads++;
        }
    }

    private void buildImpact(
            FloatBuffer out, SolumVfxRecipe recipe, float x, float y, float z,
            float rx, float ry, float rz, float ux, float uy, float uz,
            float t, float envelope) {
        SolumVfxRecipe.SurfaceSemantic surface = recipe.previewSurface;
        float surfaceR = recipe.primaryR;
        float surfaceG = recipe.primaryG;
        float surfaceB = recipe.primaryB;
        if (surface == SolumVfxRecipe.SurfaceSemantic.STONE) {
            surfaceR = 0.86f; surfaceG = 0.58f; surfaceB = 0.28f;
        } else if (surface == SolumVfxRecipe.SurfaceSemantic.METAL) {
            surfaceR = 1.0f; surfaceG = 0.78f; surfaceB = 0.32f;
        } else if (surface == SolumVfxRecipe.SurfaceSemantic.WATER) {
            surfaceR = 0.12f; surfaceG = 0.72f; surfaceB = 1.0f;
        }
        addBillboard(out, x, y + 0.08f, z, rx, ry, rz, ux, uy, uz,
            recipe.size * (0.34f + t * 1.45f), 0.0f, 0.0f, 0.5f, 0.5f,
            surfaceR, surfaceG, surfaceB, envelope * recipe.intensity);
        addBillboard(out, x, y + 0.14f, z, rx, ry, rz, ux, uy, uz,
            recipe.size * (0.22f + t * 0.72f), 0.5f, 0.5f, 1.0f, 1.0f,
            recipe.accentR, recipe.accentG, recipe.accentB, envelope * 0.72f);
        float inner = recipe.size * (0.20f + t * 1.6f);
        float outer = inner + recipe.size * 0.09f * (1.0f - t * 0.4f);
        int ringSegments = 18;
        for (int i = 0; i < ringSegments; i++) {
            float a = TAU * i / ringSegments;
            float b = TAU * (i + 1) / ringSegments;
            float ca = (float)Math.cos(a), sa = (float)Math.sin(a);
            float cb = (float)Math.cos(b), sb = (float)Math.sin(b);
            addQuad(out,
                x + ca * inner, y + 0.025f, z + sa * inner,
                x + ca * outer, y + 0.025f, z + sa * outer,
                x + cb * outer, y + 0.025f, z + sb * outer,
                x + cb * inner, y + 0.025f, z + sb * inner,
                0.0f, 0.5f, 0.5f, 1.0f,
                surfaceR, surfaceG, surfaceB, envelope * 0.94f);
            meshQuads++;
        }
        int sparks = Math.min(recipe.sparkBudget, 48);
        for (int i = 0; i < sparks; i++) {
            float seed = i * 2.3999632f;
            float radial = recipe.size * (0.15f + t * (0.7f + (i % 7) * 0.12f));
            float heightScale = surface == SolumVfxRecipe.SurfaceSemantic.WATER ? 1.55f : 0.85f;
            float sx = x + (float)Math.cos(seed) * radial;
            float sz = z + (float)Math.sin(seed) * radial;
            float sy = y + (float)Math.sin(Math.PI * t) * heightScale
                * recipe.size * (0.25f + (i % 5) * 0.09f);
            float size = recipe.size * (surface == SolumVfxRecipe.SurfaceSemantic.METAL
                ? 0.035f + (i % 3) * 0.012f : 0.055f + (i % 4) * 0.013f);
            addBillboard(out, sx, sy, sz, rx, ry, rz, ux, uy, uz,
                size, 0.0f, 0.5f, 0.5f, 1.0f,
                surfaceR, surfaceG, surfaceB, envelope * (0.55f + (i % 4) * 0.1f));
        }
        if (surface == SolumVfxRecipe.SurfaceSemantic.STONE) {
            // Angular chip mesh response plus a warm dust wisp.
            for (int i = 0; i < 8; i++) {
                float a = TAU * i / 8.0f + 0.3f;
                float r = recipe.size * (0.18f + t * 0.72f);
                float cx = x + (float)Math.cos(a) * r;
                float cz = z + (float)Math.sin(a) * r;
                float h = recipe.size * (0.04f + (float)Math.sin(Math.PI * t) * 0.42f);
                addBillboard(out, cx, y + h, cz, rx, ry, rz, ux, uy, uz,
                    recipe.size * 0.085f, 0.0f, 0.5f, 0.5f, 1.0f,
                    0.74f, 0.48f, 0.24f, envelope * 0.72f);
                meshQuads++;
            }
        }
    }

    private void addBillboard(
            FloatBuffer out, float x, float y, float z,
            float rx, float ry, float rz, float ux, float uy, float uz,
            float size, float u0, float v0, float u1, float v1,
            float red, float green, float blue, float alpha) {
        addBillboard(out, x, y, z, rx, ry, rz, ux, uy, uz,
            size, size, u0, v0, u1, v1, red, green, blue, alpha);
    }

    private void addBillboard(
            FloatBuffer out, float x, float y, float z,
            float rx, float ry, float rz, float ux, float uy, float uz,
            float width, float height, float u0, float v0, float u1, float v1,
            float red, float green, float blue, float alpha) {
        addBillboard(out,x,y,z,rx,ry,rz,ux,uy,uz,width,height,u0,v0,u1,v1,red,green,blue,alpha,1,1);
    }

    private void addBillboard(
            FloatBuffer out, float x, float y, float z,
            float rx, float ry, float rz, float ux, float uy, float uz,
            float width, float height, float u0, float v0, float u1, float v1,
            float red, float green, float blue, float alpha,float tangentUSign,float tangentVSign) {
        if (out.remaining() < VERTICES_PER_QUAD * FLOATS_PER_VERTEX) return;
        float nx = ry * uz - rz * uy;
        float ny = rz * ux - rx * uz;
        float nz = rx * uy - ry * ux;
        float nl = (float)Math.sqrt(nx * nx + ny * ny + nz * nz);
        if (nl > 0.00001f) {
            nx /= nl; ny /= nl; nz /= nl;
            SolumSnowParticlePool.packTangentFrame(
                rx*tangentUSign,ry*tangentUSign,rz*tangentUSign,
                ux*tangentVSign,uy*tangentVSign,uz*tangentVSign,
                nx,ny,nz,tangentFrameScratch);
            tangentX = tangentFrameScratch[0]; tangentY = tangentFrameScratch[1];
            tangentZ = tangentFrameScratch[2]; tangentW = tangentFrameScratch[3];
        }
        addQuad(out,
            x - rx * width - ux * height, y - ry * width - uy * height,
                z - rz * width - uz * height,
            x + rx * width - ux * height, y + ry * width - uy * height,
                z + rz * width - uz * height,
            x + rx * width + ux * height, y + ry * width + uy * height,
                z + rz * width + uz * height,
            x - rx * width + ux * height, y - ry * width + uy * height,
                z - rz * width + uz * height,
            u0, v0, u1, v1, red, green, blue, alpha);
        spriteQuads++;
    }

    /**
     * Physical four-vertex diamond coverage. It halves rasterized area while preserving the
     * authored atlas centre. This is opt-in only: the real Mali/image gate decides whether a
     * mask resource can use it; unsupported or uncertain layers remain QUAD.
     */
    private void addCutoutBillboard(
            FloatBuffer out, float x, float y, float z,
            float rx, float ry, float rz, float ux, float uy, float uz,
            float size, float u0, float v0, float u1, float v1,
            float red, float green, float blue, float alpha) {
        addCutoutBillboard(out, x, y, z, rx, ry, rz, ux, uy, uz,
            size, size, u0, v0, u1, v1, red, green, blue, alpha);
    }

    private void addCutoutBillboard(
            FloatBuffer out, float x, float y, float z,
            float rx, float ry, float rz, float ux, float uy, float uz,
            float width, float height, float u0, float v0, float u1, float v1,
            float red, float green, float blue, float alpha) {
        if (out.remaining() < VERTICES_PER_QUAD * FLOATS_PER_VERTEX) return;
        float um = (u0 + u1) * 0.5f;
        float vm = (v0 + v1) * 0.5f;
        vertex(out, x - ux * height, y - uy * height, z - uz * height,
            um, v1, red, green, blue, alpha);
        vertex(out, x + rx * width, y + ry * width, z + rz * width,
            u1, vm, red, green, blue, alpha);
        vertex(out, x + ux * height, y + uy * height, z + uz * height,
            um, v0, red, green, blue, alpha);
        vertex(out, x - rx * width, y - ry * width, z - rz * width,
            u0, vm, red, green, blue, alpha);
        spriteQuads++;
        cutoutSpriteQuads++;
    }

    private void addQuad(
            FloatBuffer out,
            float ax, float ay, float az, float bx, float by, float bz,
            float cx, float cy, float cz, float dx, float dy, float dz,
            float u0, float v0, float u1, float v1,
            float red, float green, float blue, float alpha) {
        if (out.remaining() < VERTICES_PER_QUAD * FLOATS_PER_VERTEX) return;
        vertex(out, ax, ay, az, u0, v1, red, green, blue, alpha);
        vertex(out, bx, by, bz, u1, v1, red, green, blue, alpha);
        vertex(out, cx, cy, cz, u1, v0, red, green, blue, alpha);
        vertex(out, dx, dy, dz, u0, v0, red, green, blue, alpha);
    }

    private void prepareSourceMaterialValues(SolumVfxSystem.Layer layer,boolean mesh) {
        if(sourceDispatchEntity==0 || sourceDispatchFrame!=currentGeometryFrame || preparedMaterialProvider==null)
            throw new IllegalStateException("vfx_source_material_particle_dispatch_not_current");
        if(sourceMaterialHostLayer!=executingLayer
                || !sourceMaterialHost.matches(sourceDispatchEntity,currentGeometryFrame)) {
            sourceMaterialHost.invalidate();
            preparedMaterialProvider.publishSourceMaterialHostInputs(layer,sourceDispatchEntity,
                currentGeometryFrame,sourceMaterialHost);
            sourceMaterialHostLayer=executingLayer;
        }
        if(mesh)sourceMaterialHost.writeMesh(sourceDispatchEntity,currentGeometryFrame,
            sourceMaterialBindings[executingLayer],selectedBirth,sourceMaterialValues);
        else sourceMaterialHost.write(sourceDispatchEntity,currentGeometryFrame,
            sourceMaterialBindings[executingLayer],selectedBirth,sourceMaterialValues);
    }

    private void vertex(
            FloatBuffer out, float x, float y, float z, float u, float v,
            float red, float green, float blue, float alpha) {
        out.put(x).put(y).put(z).put(u).put(v).put(red).put(green).put(blue).put(alpha)
            .put(layerUvPhase).put(layerFrameBlend)
            .put(materialParticleClock?materialParticleNormalizedAge:layerDissolve)
            .put(materialParticleClock?materialParticleAge:layerEdgeSoftness)
            .put(tangentX).put(tangentY).put(tangentZ).put(tangentW);
    }

    /** Effekseer-style connected strip: width maps across the streak, never its
     * faded endpoints. Constant longitudinal slice keeps internal joints luminous.
     * Geometry supplies branch/endpoint taper; no extra draw or full-screen pass. */
    private void addStripQuad(
            FloatBuffer out,
            float ax, float ay, float az, float bx, float by, float bz,
            float cx, float cy, float cz, float dx, float dy, float dz,
            float unusedU0, float unusedV0, float unusedU1, float unusedV1,
            float red, float green, float blue, float alpha) {
        if (out.remaining() < VERTICES_PER_QUAD * FLOATS_PER_VERTEX) return;
        vertex(out, ax, ay, az, 0.70f, 0.0f, red, green, blue, alpha);
        vertex(out, bx, by, bz, 0.70f, 1.0f, red, green, blue, alpha);
        vertex(out, cx, cy, cz, 0.70f, 1.0f, red, green, blue, alpha);
        vertex(out, dx, dy, dz, 0.70f, 0.0f, red, green, blue, alpha);
        // Signed softness is the typed connected-strip flag in this bounded vertex ABI.
        // The material evaluates a continuous cross-section instead of slicing a sprite atlas.
        for (int i = 0; i < VERTICES_PER_QUAD; i++) {
            int last = out.position() - i * FLOATS_PER_VERTEX - 5;
            out.put(last, -Math.abs(layerEdgeSoftness));
        }
    }

    /** Independent luminous particle: rectangular support, smooth ends in material.
     * w < -1 selects bounded streak, while -1 < w < 0 remains connected ribbon. */
    private void addRoundedStreakQuad(FloatBuffer out,
            float ax, float ay, float az, float bx, float by, float bz,
            float cx, float cy, float cz, float dx, float dy, float dz,
            float red, float green, float blue, float alpha) {
        if (out.remaining() < VERTICES_PER_QUAD * FLOATS_PER_VERTEX) return;
        vertex(out, ax, ay, az, 0, 0, red, green, blue, alpha);
        vertex(out, bx, by, bz, 0, 1, red, green, blue, alpha);
        vertex(out, cx, cy, cz, 1, 1, red, green, blue, alpha);
        vertex(out, dx, dy, dz, 1, 0, red, green, blue, alpha);
        for (int i = 0; i < VERTICES_PER_QUAD; i++) {
            out.put(out.position() - i * FLOATS_PER_VERTEX - 5,
                -1.0f - Math.abs(layerEdgeSoftness));
        }
    }

    private void ensureResources() throws Exception {
        if (renderable != 0) return;
        status = "HERO_RESOURCES_INITIALIZING";
        SolumVfxHeroResources resource = new SolumVfxHeroResources(assets);
        ByteBuffer payload = direct(resource.material);
        material = new Material.Builder().payload(payload, payload.remaining()).build(engine);
        ByteBuffer smokePayload = direct(resource.smokeMaterial);
        smokeMaterial = new Material.Builder()
            .payload(smokePayload, smokePayload.remaining()).build(engine);
        ByteBuffer litSmokePayload = direct(resource.litSmokeMaterial);
        litSmokeMaterial = new Material.Builder()
            .payload(litSmokePayload, litSmokePayload.remaining()).build(engine);
        if (resource.decalMaterial != null) {
            ByteBuffer decalPayload = direct(resource.decalMaterial);
            decalMaterial = new Material.Builder().payload(decalPayload, decalPayload.remaining()).build(engine);
        }
        int heroBinding = ensureMaterialBinding("hero_atlas", 2, 2);
        int smokeBinding = ensureMaterialBinding("smoke_atlas", 2, 2);
        instance = materialBindings[heroBinding];
        smokeInstance = materialBindings[smokeBinding];
        atlas = textureForId("hero_atlas");
        smokeAtlas = textureForId("smoke_atlas");
        vertices = new VertexBuffer.Builder()
            .vertexCount(quadCapacity * VERTICES_PER_QUAD)
            .bufferCount(1)
            .attribute(VertexBuffer.VertexAttribute.POSITION, 0,
                VertexBuffer.AttributeType.FLOAT3, 0, BYTES_PER_VERTEX)
            .attribute(VertexBuffer.VertexAttribute.UV0, 0,
                VertexBuffer.AttributeType.FLOAT2, 12, BYTES_PER_VERTEX)
            .attribute(VertexBuffer.VertexAttribute.COLOR, 0,
                VertexBuffer.AttributeType.FLOAT4, 20, BYTES_PER_VERTEX)
            .attribute(VertexBuffer.VertexAttribute.UV1, 0,
                VertexBuffer.AttributeType.FLOAT2, 36, BYTES_PER_VERTEX)
            .attribute(VertexBuffer.VertexAttribute.CUSTOM0, 0,
                VertexBuffer.AttributeType.FLOAT4, 36, BYTES_PER_VERTEX)
            .attribute(VertexBuffer.VertexAttribute.TANGENTS, 0,
                VertexBuffer.AttributeType.FLOAT4, 52, BYTES_PER_VERTEX)
            .build(engine);
        ShortBuffer indexData = ByteBuffer.allocateDirect(quadCapacity * INDICES_PER_QUAD * 2)
            .order(ByteOrder.nativeOrder()).asShortBuffer();
        for (int quad = 0; quad < quadCapacity; quad++) {
            int base = quad * VERTICES_PER_QUAD;
            indexData.put((short)base).put((short)(base + 1)).put((short)(base + 2));
            indexData.put((short)(base + 2)).put((short)(base + 3)).put((short)base);
        }
        indexData.flip();
        indices = new IndexBuffer.Builder()
            .indexCount(quadCapacity * INDICES_PER_QUAD)
            .bufferType(IndexBuffer.Builder.IndexType.USHORT).build(engine);
        indices.setBuffer(engine, indexData);
        entity = EntityManager.get().create();
        int physicalSpans=sourceDistortionPairSlots?MAX_DRAW_SPANS*2:MAX_DRAW_SPANS;
        RenderableManager.Builder builder = new RenderableManager.Builder(physicalSpans);
        for (int slot = 0; slot < physicalSpans; slot++) {
            builder.geometry(slot, RenderableManager.PrimitiveType.TRIANGLES,
                vertices, indices, 0, 0).material(slot, instance).blendOrder(slot, slot);
        }
        builder
            .geometry(0, RenderableManager.PrimitiveType.TRIANGLES, vertices, indices, 0, 0)
            .material(0, instance).boundingBox(bounds)
            .layerMask(0x00, 0x00).priority(7)
            .culling(constructionCullingSafe()).castShadows(false).receiveShadows(false).fog(true)
            .build(engine, entity);
        scene.addEntity(entity);
        renderable = engine.getRenderableManager().getInstance(entity);
        int indexedStride = indexedFloatsPerVertex * 4;
        VertexBuffer.Builder indexedBuilderVertices = new VertexBuffer.Builder()
            .vertexCount(indexedVertexCapacity)
            .bufferCount(1)
            .attribute(VertexBuffer.VertexAttribute.POSITION, 0,
                VertexBuffer.AttributeType.FLOAT3, 0, indexedStride)
            .attribute(VertexBuffer.VertexAttribute.UV0, 0,
                VertexBuffer.AttributeType.FLOAT2, 12, indexedStride)
            .attribute(VertexBuffer.VertexAttribute.COLOR, 0,
                VertexBuffer.AttributeType.FLOAT4, 20, indexedStride)
            .attribute(VertexBuffer.VertexAttribute.UV1, 0,
                VertexBuffer.AttributeType.FLOAT2, 36, indexedStride)
            .attribute(VertexBuffer.VertexAttribute.CUSTOM0, 0,
                VertexBuffer.AttributeType.FLOAT4, 36, indexedStride)
            .attribute(VertexBuffer.VertexAttribute.TANGENTS, 0,
                VertexBuffer.AttributeType.FLOAT4, 52, indexedStride)
            .attribute(VertexBuffer.VertexAttribute.CUSTOM1, 0,
                VertexBuffer.AttributeType.FLOAT4, 68, indexedStride)
            .attribute(VertexBuffer.VertexAttribute.CUSTOM2, 0,
                VertexBuffer.AttributeType.FLOAT4, 84, indexedStride);
        if(sourceIndexedMaterialStream)indexedBuilderVertices
            .attribute(VertexBuffer.VertexAttribute.CUSTOM3,0,VertexBuffer.AttributeType.FLOAT4,100,indexedStride)
            .attribute(VertexBuffer.VertexAttribute.CUSTOM4,0,VertexBuffer.AttributeType.FLOAT4,116,indexedStride)
            .attribute(VertexBuffer.VertexAttribute.CUSTOM5,0,VertexBuffer.AttributeType.FLOAT4,132,indexedStride)
            .attribute(VertexBuffer.VertexAttribute.CUSTOM6,0,VertexBuffer.AttributeType.FLOAT2,148,indexedStride)
            .attribute(VertexBuffer.VertexAttribute.CUSTOM7,0,VertexBuffer.AttributeType.FLOAT3,156,indexedStride);
        indexedVertices=indexedBuilderVertices.build(engine);
        indexedIndices = new IndexBuffer.Builder()
            .indexCount(indexedIndexCapacity)
            .bufferType(IndexBuffer.Builder.IndexType.UINT).build(engine);
        indexedEntity = EntityManager.get().create();
        RenderableManager.Builder indexedBuilder = new RenderableManager.Builder(physicalSpans);
        for (int slot = 0; slot < physicalSpans; slot++) {
            indexedBuilder.geometry(slot, RenderableManager.PrimitiveType.TRIANGLES,
                indexedVertices, indexedIndices, 0, 0)
                .material(slot, instance).blendOrder(slot, slot);
        }
        indexedBuilder
            .geometry(0, RenderableManager.PrimitiveType.TRIANGLES,
                indexedVertices, indexedIndices, 0, 0)
            .material(0, instance).boundingBox(bounds)
            .layerMask(0x00, 0x00).priority(7)
            .culling(constructionCullingSafe()).castShadows(false).receiveShadows(false).fog(true)
            .build(engine, indexedEntity);
        scene.addEntity(indexedEntity);
        indexedRenderable = engine.getRenderableManager().getInstance(indexedEntity);
        lightEntity = EntityManager.get().create();
        new LightManager.Builder(LightManager.Type.POINT)
            .position(0, 0, 0).color(0.20f, 0.72f, 1.0f)
            .intensity(0.0f).falloff(5.0f).castShadows(false)
            .build(engine, lightEntity);
        scene.addEntity(lightEntity);
        lightInstance = engine.getLightManager().getInstance(lightEntity);
        status = "HERO_RESOURCES_VERIFIED_" + resource.proof.substring(0, 12);
    }

    private void ensureRecipeResources(SolumVfxCompiledRecipe recipe) throws Exception {
        if (boundRecipe == recipe) return;
        sourceMaterialHost.invalidate();sourceMaterialHostLayer=-1;
        if (recipe == null || recipe.system == null
                || recipe.system.layers.length > compiledLayerBindings.length) {
            throw new IllegalArgumentException("vfx_recipe_resource_binding_invalid");
        }
        Arrays.fill(compiledLayerBindings, -1);
        Arrays.fill(authoredParticleClockLayers,false);
        Arrays.fill(authoredDynamicLayers,false);
        Arrays.fill(authoredDynamicModules,null);
        for (int index = 0; index < recipe.system.layers.length; index++) {
            SolumVfxSystem.Layer layer = recipe.system.layers[index];
            boolean authored=SolumVfxResourceCatalog.authoredMaterial(layer.material)!=null;
            PreparedMaterialProvider effectiveProvider=preparedMaterialProvider;
            if(authored) {
                if(sourceIndexedMaterialStream || recipe.source.sourceIdentity!=null
                        && (recipe.sourceGpuProgramme(index)==null || layer.renderer!=SolumVfxSystem.RendererType.MESH
                            &&layer.renderer!=SolumVfxSystem.RendererType.SPRITE))
                    throw new IllegalStateException("vfx_authored_material_source_stream_unsupported");
                if(recipe.sourceGpuProgramme(index)!=null)
                    SolumVfxMaterialProgram.decode(SolumVfxProjectResources.readVerified(
                        SolumVfxResourceCatalog.authoredMaterial(layer.material))).requireNativeMeshProfile(
                            recipe.stageMeshInput(index)==null?0:recipe.stageMeshInput(index).attributeMask);
                if(authoredMaterialPrograms==null)authoredMaterialPrograms=new SolumFilamentAuthoredMaterialPrograms(engine);
                effectiveProvider=authoredMaterialPrograms;
            }
            if(SolumVfxResourceCatalog.preparedSourceMaterial(layer.material)!=null && preparedMaterialProvider==null)
                throw new IllegalStateException("vfx_prepared_source_program_provider_missing:"+layer.id);
            if (effectiveProvider != null) {
                String preparedKey = "prepared:" + layer.id + ":" + layer.material.toCanonicalJson();
                int preparedIndex = -1;
                for (int slot = 0; slot < materialBindingCount; slot++) {
                    if (preparedKey.equals(materialBindingKeys[slot])) preparedIndex = slot;
                }
                if (preparedIndex < 0) {
                    if (materialBindingCount >= MAX_MATERIAL_BINDINGS) {
                        throw new IllegalStateException("vfx_prepared_material_capacity");
                    }
                    MaterialInstance prepared = effectiveProvider.create(layer, this);
                    if(prepared==null && SolumVfxResourceCatalog.preparedSourceMaterial(layer.material)!=null)
                        throw new IllegalStateException("vfx_prepared_source_program_provider_rejected:"+layer.id);
                    if (prepared != null) {
                        // Own the returned instance before any validation can throw.
                        preparedIndex = materialBindingCount++;
                        materialBindings[preparedIndex] = prepared;
                        materialBindingKeys[preparedIndex] = preparedKey;
                        Material candidateProgram=prepared.getMaterial();
                        if (candidateProgram.hasParameter("sourceWorldOriginTile")
                                != candidateProgram.hasParameter("sourceWorldOriginOffsetCm"))
                            throw new IllegalStateException("vfx_source_material_world_origin_contract_incomplete");
                        Material program = prepared.getMaterial();
                        materialTimeBindings[preparedIndex] = 8
                            | (authored ? 64 : 0)
                            | (program.hasParameter("gameTime") ? 1 : 0)
                            | (program.hasParameter("realTime") ? 2 : 0)
                            | (program.hasParameter("sourceCameraWorldOffsetCm") ? 32 : 0)
                            | (program.hasParameter("sourceWorldOriginTile") ? 16 : 0);
                        if(effectiveProvider.requiresSourceDistortion(layer)) {
                            if(!sourceDistortionPairSlots)
                                throw new IllegalStateException("vfx_source_distortion_pair_capacity_not_declared");
                            MaterialInstance auxiliary=effectiveProvider.createSourceDistortion(layer,this);
                            if(auxiliary==null || auxiliary==prepared)
                                throw new IllegalStateException("vfx_source_distortion_pair_instance_missing_or_shared");
                            // Record ownership before validation so a failed preparation
                            // releases it along with the ordinary owned instance.
                            sourceDistortionBindings[preparedIndex]=auxiliary;
                            if(!auxiliary.enableSolumSourceDistortionRole())
                                throw new IllegalStateException("vfx_source_distortion_auxiliary_role_rejected");
                            Material auxProgram=auxiliary.getMaterial();
                            if(auxProgram.hasParameter("sourceWorldOriginTile")
                                    !=auxProgram.hasParameter("sourceWorldOriginOffsetCm"))
                                throw new IllegalStateException("vfx_source_distortion_world_contract_incomplete");
                            sourceDistortionTimeBindings[preparedIndex]=8
                                |(auxProgram.hasParameter("gameTime")?1:0)
                                |(auxProgram.hasParameter("realTime")?2:0)
                                |(auxProgram.hasParameter("sourceWorldOriginTile")?16:0);
                        }
                    }
                }
                if (preparedIndex >= 0) {
                    ensureMeshTemplate(layer.meshResourceId);
                    SolumVfxMeshTemplate template=meshTemplateForId(layer.meshResourceId);
                    boolean indexed=(layer.renderer==SolumVfxSystem.RendererType.MESH
                        && template!=null && template.indexed)
                        || (sourceIndexedMaterialStream && layer.renderer==SolumVfxSystem.RendererType.SPRITE)
                        || (authored && materialBindings[preparedIndex].getMaterial().getRequiredAttributes()
                            .contains(VertexBuffer.VertexAttribute.CUSTOM2));
                    if(recipe.stageMeshInput(index)==null)requirePreparedVertexAttributes(materialBindings[preparedIndex]
                        .getMaterial().getRequiredAttributes(),indexed,layer.id,sourceIndexedMaterialStream);
                    if(sourceDistortionBindings[preparedIndex]!=null)
                        requirePreparedVertexAttributes(sourceDistortionBindings[preparedIndex]
                            .getMaterial().getRequiredAttributes(),indexed,layer.id,sourceIndexedMaterialStream);
                    if(sourceIndexedMaterialStream) {
                        if(layer.renderer==SolumVfxSystem.RendererType.SPRITE
                                && materialBindings[preparedIndex].getMaterial().getRequiredAttributes()
                                    .contains(VertexBuffer.VertexAttribute.CUSTOM1))
                            throw new IllegalStateException("vfx_source_sprite_mesh_color_consumer_unsupported");
                        if(!indexed || preparedMaterialProvider==null)
                            throw new IllegalStateException("vfx_source_material_indexed_consumer_required");
                        if(!materialBindings[preparedIndex].getMaterial().getRequiredAttributes()
                                .contains(VertexBuffer.VertexAttribute.CUSTOM6))
                            throw new IllegalStateException("vfx_source_material_metadata_shader_consumer_required");
                        sourceMaterialBindings[index]=preparedMaterialProvider.sourceMaterialBindings(layer);
                        if(sourceMaterialBindings[index]==null)
                            throw new IllegalStateException("vfx_source_material_renderer_binding_required");
                    }
                    compiledLayerBindings[index] = preparedIndex;
                    authoredParticleClockLayers[index]=authored && materialBindings[preparedIndex]
                        .getMaterial().getRequiredAttributes().contains(VertexBuffer.VertexAttribute.CUSTOM0);
                    authoredDynamicLayers[index]=authored && materialBindings[preparedIndex]
                        .getMaterial().getRequiredAttributes().contains(VertexBuffer.VertexAttribute.CUSTOM2);
                    if(authoredDynamicLayers[index]) {
                        authoredDynamicModules[index]=SolumVfxMaterialProgram.dynamicModule(layer);
                        // Module enable/disable changes validity even when the immutable material is cached.
                        materialBindings[preparedIndex].setParameter("dynamic0Bound",authoredDynamicModules[index]!=null);
                    }
                    continue; // Old material graph is NOT selected for this layer.
                }
            }
            if(recipe.source.sourceIdentity!=null)
                throw new IllegalStateException("vfx_original_source_material_binding_required:"+layer.id);
            SolumVfxSystem.MaterialDefinition definition = layer.material;
            compiledLayerBindings[index] = ensureMaterialBinding(
                definition.textureId, definition.flipbookColumns, definition.flipbookRows,
                layer.renderer == SolumVfxSystem.RendererType.DECAL_HOOK, definition);
            ensureMeshTemplate(layer.meshResourceId);
        }
        boundRecipe = recipe;
    }

    /** Native material requirements vs the stream actually emitted by this
     * presenter. Import/recipe intent does not certify a physical attribute.
     * Import-time only: no native queries or allocations in the particle loop. */
    static void requirePreparedVertexAttributes(
            java.util.Set<VertexBuffer.VertexAttribute> required,boolean indexed,String layer) {
        requirePreparedVertexAttributes(required,indexed,layer,false);
    }
    static void requirePreparedVertexAttributes(java.util.Set<VertexBuffer.VertexAttribute> required,
            boolean indexed,String layer,boolean sourceIndexedMaterialStream) {
        if(required==null)throw new IllegalStateException("vfx_prepared_attribute_contract_missing:"+layer);
        for(VertexBuffer.VertexAttribute attribute:required) {
            boolean supported=attribute==VertexBuffer.VertexAttribute.POSITION
                || attribute==VertexBuffer.VertexAttribute.TANGENTS
                || attribute==VertexBuffer.VertexAttribute.COLOR
                || attribute==VertexBuffer.VertexAttribute.UV0
                || attribute==VertexBuffer.VertexAttribute.UV1
                || attribute==VertexBuffer.VertexAttribute.CUSTOM0
                || (indexed && (attribute==VertexBuffer.VertexAttribute.CUSTOM1
                               || attribute==VertexBuffer.VertexAttribute.CUSTOM2
                               || (sourceIndexedMaterialStream && (attribute==VertexBuffer.VertexAttribute.CUSTOM3
                                   || attribute==VertexBuffer.VertexAttribute.CUSTOM4
                                   || attribute==VertexBuffer.VertexAttribute.CUSTOM5
                                   || attribute==VertexBuffer.VertexAttribute.CUSTOM6
                                   || attribute==VertexBuffer.VertexAttribute.CUSTOM7))));
            if(!supported)throw new IllegalStateException(
                "OWNER=SolumFilamentHeroVfxPresenter REASON_CODE=PREPARED_MATERIAL_STREAM_ATTRIBUTE_MISSING"
                +" INPUT_STATE="+(indexed?"INDEXED_MESH":"QUAD")+":"+layer
                +" EXPECTED="+attribute+" ACTUAL=NOT_EMITTED ACTION_TAKEN=REJECT_BEFORE_DRAW");
        }
    }

    private void ensureMeshTemplate(String resourceId) throws Exception {
        SolumVfxResourceCatalog.Resource descriptor = SolumVfxResourceCatalog.find(resourceId);
        if (descriptor == null || descriptor.type != SolumVfxResourceCatalog.Type.MESH
                || descriptor.packagedPath.startsWith("procedural:")
                || "none".equals(resourceId)) return;
        if (meshTemplateForId(resourceId) != null) return;
        if (meshTemplateCount >= MAX_MESH_TEMPLATES) {
            throw new IllegalStateException("vfx_mesh_template_capacity");
        }
        SolumVfxMeshTemplate template = SolumVfxMeshTemplate.load(assets, descriptor);
        meshTemplateIds[meshTemplateCount] = resourceId;
        meshTemplates[meshTemplateCount] = template;
        meshTemplateCount++;
    }

    private SolumVfxMeshTemplate meshTemplateForId(String resourceId) {
        if (resourceId == null) return null;
        for (int index = 0; index < meshTemplateCount; index++) {
            if (resourceId.equals(meshTemplateIds[index])) return meshTemplates[index];
        }
        return null;
    }

    private int ensureMaterialBinding(
            String textureId, int columns, int rows) throws Exception {
        return ensureMaterialBinding(textureId,columns,rows,false);
    }

    private int ensureMaterialBinding(
            String textureId, int columns, int rows, boolean decal) throws Exception {
        return ensureMaterialBinding(textureId, columns, rows, decal, null);
    }

    private int ensureMaterialBinding(String textureId, int columns, int rows, boolean decal,
            SolumVfxSystem.MaterialDefinition definition) throws Exception {
        SolumVfxResourceCatalog.Resource descriptor =
            SolumVfxResourceCatalog.texture(textureId);
        if (descriptor == null || !descriptor.executable
                || descriptor.materialPath == SolumVfxResourceCatalog.MaterialPath.NONE) {
            throw new IllegalArgumentException("vfx_texture_not_executable_" + safe(textureId));
        }
        int safeColumns = Math.max(1, Math.min(16, columns));
        int safeRows = Math.max(1, Math.min(16, rows));
        String key = descriptor.id + ":" + descriptor.revision + ":"
            + safeColumns + "x" + safeRows + ":" + descriptor.materialPath.name() + ":decal=" + decal
            + (definition == null ? "" : definition.toCanonicalJson());
        for (int index = 0; index < materialBindingCount; index++) {
            if (key.equals(materialBindingKeys[index])) return index;
        }
        if (materialBindingCount >= MAX_MATERIAL_BINDINGS) {
            throw new IllegalStateException("vfx_material_binding_capacity");
        }
        Texture texture = ensureTexture(descriptor);
        MaterialInstance created;
        String parameter;
        if (decal) {
            if (decalMaterial == null) throw new IllegalStateException("DECAL_MATERIAL_MISSING");
            created = decalMaterial.createInstance();
            created.setParameter("vfxTime", materialTimeSeconds);
            created.setParameter("decalAtlas", texture, sampler);
            bindMaterialFeatures(created, definition, texture);
            int result = materialBindingCount++;
            materialBindingKeys[result] = key;
            materialBindings[result] = created;
            return result;
        }
        boolean alphaOutput = definition == null
            ? descriptor.materialPath == SolumVfxResourceCatalog.MaterialPath.SOFT_DENSITY_ALPHA
            : definition.blendMode != SolumVfxSystem.BlendMode.ADDITIVE;
        if (alphaOutput) {
            boolean sceneLit = definition != null
                && definition.lightingMode == SolumVfxSystem.LightingMode.SCENE_LIT;
            Material selected = sceneLit ? litSmokeMaterial : smokeMaterial;
            if (selected == null) throw new IllegalStateException(sceneLit
                ? "vfx_lit_smoke_material_missing" : "vfx_smoke_material_missing");
            created = selected.createInstance();
            parameter = "smokeAtlas";
            if (sceneLit) created.setParameter("vfxLighting", definition.lightingEmission);
            boolean authoredAlpha = descriptor.alphaSemantic
                == SolumVfxResourceCatalog.AlphaSemantic.STRAIGHT_OPACITY;
            created.setParameter("vfxControls", 0.035f, 0.16f, 0.0f,
                authoredAlpha ? 0.42f : 0.88f);
            created.setParameter("vfxTextureSemantic", descriptor.materialPath
                == SolumVfxResourceCatalog.MaterialPath.EMISSIVE_ADDITIVE ? 3.0f
                : authoredAlpha ? 1.0f : 0.0f);
        } else {
            if (material == null) throw new IllegalStateException("vfx_energy_material_missing");
            created = material.createInstance();
            parameter = "heroAtlas";
            created.setParameter("vfxControls", 0.055f, 0.42f, 0.18f, 0.72f);
            created.setParameter("vfxTextureSemantic", descriptor.alphaSemantic
                == SolumVfxResourceCatalog.AlphaSemantic.STRAIGHT_OPACITY ? 1.0f
                : descriptor.alphaSemantic == SolumVfxResourceCatalog.AlphaSemantic.RED_OPACITY
                    ? 2.0f : 0.0f);
        }
        TextureSampler selectedSampler =
            descriptor.wrap == SolumVfxResourceCatalog.Wrap.REPEAT ? repeatSampler : sampler;
        created.setParameter(parameter, texture, selectedSampler);
        boolean erosion = definition != null && !"none".equals(definition.erosionMaskId);
        Texture maskTexture = erosion
            ? ensureTexture(SolumVfxResourceCatalog.find(definition.erosionMaskId)) : texture;
        created.setParameter("erosionMask", maskTexture, repeatSampler);
        created.setParameter("maskOptions", erosion ? 1.0f : 0.0f,
            erosion && definition.maskInvert ? 1.0f : 0.0f);
        created.setParameter("maskUv", erosion ? definition.maskScaleU : 1.0f,
            erosion ? definition.maskScaleV : 1.0f,
            erosion ? definition.maskScrollU : 0.0f,
            erosion ? definition.maskScrollV : 0.0f);
        created.setParameter("vfxTime", materialTimeSeconds);
        float padU = Math.min(0.24f, 0.5f * safeColumns / descriptor.width);
        float padV = Math.min(0.24f, 0.5f * safeRows / descriptor.height);
        created.setParameter("vfxAtlas", (float)safeColumns, (float)safeRows, padU, padV);
        bindMaterialFeatures(created, definition, texture);
        int result = materialBindingCount++;
        materialBindingKeys[result] = key;
        materialBindings[result] = created;
        return result;
    }

    private void bindMaterialFeatures(MaterialInstance target,
            SolumVfxSystem.MaterialDefinition definition, Texture fallback) throws Exception {
        SolumVfxSystem.MaterialFeatureSet features = definition == null
            ? SolumVfxSystem.MaterialFeatureSet.none() : definition.features;
        String[] ids = {
            features.opacityId, features.emissiveId, features.alphaRemapId,
            features.normalId, features.flowId
        };
        String[] parameters = {
            "opacityMap", "emissiveMap", "alphaRemapMap", "normalMap", "flowMap"
        };
        int mask = 0;
        for (int index = 0; index < ids.length; index++) {
            SolumVfxResourceCatalog.Resource resource = "none".equals(ids[index])
                ? null : SolumVfxResourceCatalog.find(ids[index]);
            Texture value = resource == null ? fallback : ensureTexture(resource);
            TextureSampler selected = resource != null
                    && resource.wrap == SolumVfxResourceCatalog.Wrap.REPEAT
                ? repeatSampler : sampler;
            target.setParameter(parameters[index], value, selected);
            if (resource != null) mask |= 1 << index;
        }
        target.setParameter("vfxChannelFlags",
            "none".equals(features.opacityId) ? 0.0f : 1.0f,
            "none".equals(features.emissiveId) ? 0.0f
                : features.emissionMode == SolumVfxSystem.EmissionRampMode.DENSITY_RGB ? 2.0f : 1.0f,
            "none".equals(features.alphaRemapId) ? 0.0f : 1.0f,
            "none".equals(features.normalId) ? 0.0f : 1.0f);
        target.setParameter("vfxChannelStrengths", features.opacityStrength,
            features.emissiveStrength, features.alphaRemapStrength, features.normalStrength);
        target.setParameter("vfxFlowControls",
            "none".equals(features.flowId) ? 0.0f : 1.0f,
            features.flowStrength, features.flowSpeedU, features.flowSpeedV);
        materialFeatureMask |= mask;
    }

    Texture ensureTexture(SolumVfxResourceCatalog.Resource descriptor) throws Exception {
        for (int index = 0; index < resourceTextureCount; index++) {
            SolumVfxResourceCatalog.Resource resident =
                SolumVfxResourceCatalog.find(textureIds[index]);
            if (descriptor.id.equals(textureIds[index]) || descriptor.samePayload(resident))
                return resourceTextures[index];
        }
        if (resourceTextureCount >= MAX_RESOURCE_TEXTURES) {
            throw new IllegalStateException("vfx_texture_capacity");
        }
        Texture texture=sharedTextureOwner==null?null:sharedTextureOwner.find(descriptor);
        if(texture==null) {
            byte[] encoded = SolumVfxHeroResources.readVerified(assets, descriptor);
            texture = uploadAtlas(encoded, descriptor);
            if(sharedTextureOwner!=null) {
                try {sharedTextureOwner.admit(descriptor,texture);}
                catch(RuntimeException | Error failure) {engine.destroyTexture(texture);throw failure;}
            }
        }
        int index = resourceTextureCount++;
        textureIds[index] = descriptor.id;
        resourceTextures[index] = texture;
        return texture;
    }

    private Texture textureForId(String id) {
        for (int index = 0; index < resourceTextureCount; index++) {
            if (id.equals(textureIds[index])) return resourceTextures[index];
        }
        return null;
    }

    private void updateMaterialV3(SolumVfxFrameContext frame) {
        if (materialBindingCount == 0) return;
        long selected=0;
        for(int index:compiledLayerBindings)if(index>=0)selected|=1L<<index;
        int required=0;
        boolean auxiliarySelected=false;
        for(long pending=selected;pending!=0;pending&=pending-1) {
            int index=Long.numberOfTrailingZeros(pending);
            // Authored programs consume the existing presentation clock, not a
            // fabricated UE world resolver. Source-import clock rules unchanged.
            if((materialTimeBindings[index]&64)==0)required|=materialTimeBindings[index];
            required|=sourceDistortionTimeBindings[index];
            auxiliarySelected|=sourceDistortionBindings[index]!=null;
        }
        // Validate every required source input BEFORE any material mutation.
        float game=(required&1)==0?0:frame.sourceWorldTime(false);
        float real=(required&2)==0?0:frame.sourceWorldTime(true);
        if ((required&16)!=0) frame.readSourceWorldOrigin(sourceMaterialWorldOrigin);
        if(frame.frameId<materialClockFrame)throw new IllegalStateException("vfx_material_world_frame_regressed");
        if((required&32)!=0 && preparedMaterialProvider==null)
            throw new IllegalStateException("vfx_source_current_view_provider_missing");
        if(auxiliarySelected) {
            if(preparedMaterialProvider==null || !sourceDistortionPairSlots)
                throw new IllegalStateException("vfx_source_distortion_current_provider_missing");
            preparedMaterialProvider.publishSourceDistortionInputs(frame);
        }
        if(frame.frameId!=materialClockFrame) {
            materialTimeSeconds += Math.max(0.0f, Math.min(0.1f, frame.deltaSeconds));
            if (materialTimeSeconds > 4096.0f) materialTimeSeconds -= 4096.0f;
            materialClockFrame=frame.frameId;
        }
        for (long pending=selected;pending!=0;pending&=pending-1) {
            int index=Long.numberOfTrailingZeros(pending);
            if((materialTimeBindings[index]&32)!=0)
                preparedMaterialProvider.publishSourceCurrentViewInputs(materialBindings[index],frame);
            publishCurrentMaterialClock(materialBindings[index],materialTimeBindings[index],
                (materialTimeBindings[index]&64)!=0?materialTimeSeconds:game,real);
            if(sourceDistortionBindings[index]!=null)
                publishCurrentMaterialClock(sourceDistortionBindings[index],sourceDistortionTimeBindings[index],game,real);
        }
    }

    private void publishCurrentMaterialClock(MaterialInstance material,int inputs,float game,float real) {
        if((inputs&8)==0)material.setParameter("vfxTime",materialTimeSeconds);
        if((inputs&1)!=0)material.setParameter("gameTime",game);
        if((inputs&2)!=0)material.setParameter("realTime",real);
        if((inputs&16)!=0) {
            material.setParameter("sourceWorldOriginTile",sourceMaterialWorldOrigin[0],
                sourceMaterialWorldOrigin[1],sourceMaterialWorldOrigin[2]);
            material.setParameter("sourceWorldOriginOffsetCm",sourceMaterialWorldOrigin[3],
                sourceMaterialWorldOrigin[4],sourceMaterialWorldOrigin[5]);
        }
    }

    private Texture uploadAtlas(
            byte[] encoded, SolumVfxResourceCatalog.Resource descriptor) {
        if (SolumVfxHalfFloatTexture.matches(encoded)) {
            if (descriptor.colorSpace != SolumVfxResourceCatalog.ColorSpace.LINEAR_DATA) {
                throw new IllegalArgumentException("vfx_half_texture_requires_linear_data_" + descriptor.id);
            }
            boolean redFloat=SolumVfxHalfFloatTexture.isFloat32Red(encoded);
            ByteBuffer pixels = redFloat?SolumVfxHalfFloatTexture.decodeFloat32Red(encoded,descriptor.width,descriptor.height)
                :SolumVfxHalfFloatTexture.decode(encoded, descriptor.width, descriptor.height);
            // Diagnostic group-profile control only. Explicit AVERAGE is also
            // admitted here; no inference from RGBA16F/R32F storage precision.
            boolean sourceMips=descriptor.mipRequest==SolumVfxResourceCatalog.MipRequest.AVERAGE
                || ("1".equals(System.getenv("SOLUM_VFX_REVIEW_FLOAT_MIPS"))
                    && descriptor.mipRequest==SolumVfxResourceCatalog.MipRequest.FROM_GROUP);
            Texture.InternalFormat format=redFloat?Texture.InternalFormat.R32F:Texture.InternalFormat.RGBA16F;
            int levels=1;
            if(sourceMips) {
                if(!Texture.isTextureFormatMipmappable(engine,format))
                    throw new IllegalArgumentException("vfx_source_mip_format_unavailable_"+descriptor.id);
                while((1<<levels)<=Math.max(descriptor.width,descriptor.height))levels++;
            }
            Texture.Builder builder = new Texture.Builder().width(descriptor.width).height(descriptor.height)
                .levels(levels).sampler(Texture.Sampler.SAMPLER_2D).format(format)
                .usage(Texture.Usage.SAMPLEABLE | Texture.Usage.UPLOADABLE
                    | (sourceMips?Texture.Usage.GEN_MIPMAPPABLE:0));
            if(descriptor.sampleChannels==SolumVfxResourceCatalog.SampleChannels.GRAY_RGB_ONE) {
                if(!redFloat || !Texture.isTextureSwizzleSupported(engine))
                    throw new IllegalArgumentException("vfx_source_gray_sample_channels_not_supported_"+descriptor.id);
                // UE5.1 TC_Default expands G16 source to (G,G,G,1) before DXT.
                // Preserve float precision/BW: no replicated CPU image allocation.
                builder.swizzle(Texture.Swizzle.CHANNEL_0,Texture.Swizzle.CHANNEL_0,
                    Texture.Swizzle.CHANNEL_0,Texture.Swizzle.SUBSTITUTE_ONE);
            }
            Texture texture = builder.build(engine);
            try {
                texture.setImage(engine, 0, new Texture.PixelBufferDescriptor(
                    pixels, redFloat?Texture.Format.R:Texture.Format.RGBA, redFloat?Texture.Type.FLOAT:Texture.Type.HALF, 1));
                if(sourceMips)texture.generateMipmaps(engine);
                traceTextureUpload(descriptor, texture, pixels.remaining(),
                    redFloat ? "FLOAT" : "HALF");
                return texture;
            } catch (RuntimeException failure) {
                engine.destroyTexture(texture);
                throw failure;
            }
        }
        Bitmap bitmap = SolumVfxHeroResources.decodeTextureBitmap(encoded, descriptor.id);
        if (bitmap == null || bitmap.getWidth() != descriptor.width
                || bitmap.getHeight() != descriptor.height) {
            if (bitmap != null) bitmap.recycle();
            throw new IllegalArgumentException("vfx_texture_dimensions_" + descriptor.id);
        }
        try {
            int pixelCount = descriptor.width * descriptor.height;
            int[] pixels = new int[pixelCount];
            bitmap.getPixels(pixels, 0, descriptor.width,
                0, 0, descriptor.width, descriptor.height);
            ByteBuffer rgba = ByteBuffer.allocateDirect(pixelCount * 4)
                .order(ByteOrder.nativeOrder());
            for (int argb : pixels) {
                rgba.put((byte)((argb >> 16) & 0xff));
                rgba.put((byte)((argb >> 8) & 0xff));
                rgba.put((byte)(argb & 0xff));
                rgba.put((byte)((argb >>> 24) & 0xff));
            }
            rgba.flip();
            int maximumDimension = Math.max(descriptor.width, descriptor.height);
            int levels = 1;
            while ((1 << levels) <= maximumDimension) levels++;
            Texture.InternalFormat internalFormat =
                descriptor.colorSpace == SolumVfxResourceCatalog.ColorSpace.SRGB_COLOR
                    ? Texture.InternalFormat.SRGB8_A8 : Texture.InternalFormat.RGBA8;
            Texture texture = new Texture.Builder()
                .width(descriptor.width).height(descriptor.height).levels(levels)
                .sampler(Texture.Sampler.SAMPLER_2D).format(internalFormat)
                .usage(Texture.Usage.SAMPLEABLE | Texture.Usage.UPLOADABLE
                    | Texture.Usage.GEN_MIPMAPPABLE).build(engine);
            texture.setImage(engine, 0, new Texture.PixelBufferDescriptor(
                rgba, Texture.Format.RGBA, Texture.Type.UBYTE, 1));
            texture.generateMipmaps(engine);
            traceTextureUpload(descriptor, texture, rgba.remaining(), "UBYTE");
            return texture;
        } finally {
            bitmap.recycle();
        }
    }

    private static void traceTextureUpload(SolumVfxResourceCatalog.Resource resource,
            Texture texture, int byteCount, String transport) {
        // Opt-in cold registration receipt. Native allocation format, not a
        // claim about shader sampling, and no frame-loop readback/logging.
        if ("1".equals(System.getenv("SOLUM_VFX_TEXTURE_DECODE_RECEIPTS"))) {
            System.out.println("VFX_TEXTURE_UPLOAD RESOURCE=" + resource.id
                + " NATIVE_FORMAT=" + texture.getFormat() + " TRANSPORT=" + transport
                + " BYTES=" + byteCount + " SAMPLE_CHANNELS=" + resource.sampleChannels
                + " LEVELS=" + texture.getLevels() + " SOURCE_MIP_REQUEST=" + resource.mipRequest
                + " GPU_TEXEL_FETCH=NOT_MEASURED");
        }
    }

    private SolumVfxDispatchResult submitGeometry(
            int ring, FloatBuffer out, int quadCount, int visibleElements,
            float centerX, float centerY, float centerZ,
            float extentX, float extentY, float extentZ, long started) {
        out.flip();
        SolumVfxIndexedMeshBatch indexedBatch = indexedBatches[ring];
        int indexedVertexCount = indexedBatch.vertexCount();
        int indexedIndexCount = indexedBatch.indexCount();
        long bytes = (long)out.remaining() * 4L
            + (long)indexedVertexCount * indexedFloatsPerVertex * 4L
            + (long)indexedIndexCount * 4L;
        RenderableManager manager = engine.getRenderableManager();
        for (int slot = 0; slot < Math.max(spans, submittedSpans); slot++) {
            int count = slot < spans ? spanCount[slot] : 0;
            int first = slot < spans ? spanFirst[slot] : 0;
            manager.setGeometryAt(renderable, slot, RenderableManager.PrimitiveType.TRIANGLES,
                vertices, indices, first * INDICES_PER_QUAD, count * INDICES_PER_QUAD);
            if (slot < spans) {
                int binding = spanMaterialBinding[slot];
                if (binding < 0 || binding >= materialBindingCount) {
                    throw new IllegalStateException("vfx_span_material_binding_invalid_" + binding);
                }
                manager.setMaterialInstanceAt(renderable, slot, materialBindings[binding]);
            }
            if(sourceDistortionPairSlots) {
                MaterialInstance auxiliary=slot<spans?sourceDistortionBindings[spanMaterialBinding[slot]]:null;
                manager.setGeometryAt(renderable,MAX_DRAW_SPANS+slot,RenderableManager.PrimitiveType.TRIANGLES,
                    vertices,indices,first*INDICES_PER_QUAD,auxiliary!=null?count*INDICES_PER_QUAD:0);
                if(auxiliary!=null)manager.setMaterialInstanceAt(renderable,MAX_DRAW_SPANS+slot,auxiliary);
            }
        }
        submittedSpans = spans;
        for (int slot = 0; slot < Math.max(indexedSpans, submittedIndexedSpans); slot++) {
            int count = slot < indexedSpans ? indexedSpanCount[slot] : 0;
            int first = slot < indexedSpans ? indexedSpanFirst[slot] : 0;
            manager.setGeometryAt(indexedRenderable, slot,
                RenderableManager.PrimitiveType.TRIANGLES,
                indexedVertices, indexedIndices, first, count);
            if (slot < indexedSpans) {
                int binding = indexedSpanMaterialBinding[slot];
                if (binding < 0 || binding >= materialBindingCount) {
                    throw new IllegalStateException(
                        "vfx_indexed_span_material_binding_invalid_" + binding);
                }
                manager.setMaterialInstanceAt(
                    indexedRenderable, slot, materialBindings[binding]);
                if (CONTRACT_TRACE && count > 0
                        && materialBindingKeys[binding] != null
                        && materialBindingKeys[binding].startsWith("prepared:")) {
                    String key = materialBindingKeys[binding];
                    int end = key.indexOf(':', "prepared:".length());
                    String layerId = end > 0 ? key.substring("prepared:".length(), end)
                        : "UNKNOWN";
                    System.out.println("VFX_FILAMENT_INDEXED_ADMISSION"
                        + " FRAME=" + parameterFrame.frameId
                        + " LAYER=" + layerId + " SLOT=" + slot
                        + " INDEX_COUNT=" + count + " PREPARED_COMMANDS=1"
                        + " MATCHING_SOURCE_COMMANDS=0 DUPLICATE=0"
                        + " OWNER=SolumFilamentHeroVfxPresenter.submitGeometry");
                    if (geometryTraceRequested()) {
                        com.google.android.filament.TransformManager transforms=engine.getTransformManager();
                        int transform=transforms.getInstance(indexedEntity);
                        if(transform==0) {
                            Arrays.fill(sourceGeometryModelScratch,0);
                            for(int d=0;d<4;d++)sourceGeometryModelScratch[d*5]=1;
                        } else transforms.getWorldTransform(transform,sourceGeometryModelScratch);
                        StringBuilder receipt=new StringBuilder("VFX_SOURCE_NATIVE_MODEL FRAME=")
                            .append(parameterFrame.frameId).append(" LAYER=").append(layerId)
                            .append(" ENTITY=").append(indexedEntity).append(" TRANSFORM_INSTANCE=").append(transform)
                            .append(" MATRIX=");
                        for(int c=0;c<16;c++) {
                            if(c!=0)receipt.append(',');
                            receipt.append(sourceGeometryModelScratch[c]);
                        }
                        System.out.println(receipt.append(" BOUNDARY=NATIVE_TRANSFORM_MANAGER"));
                    }
                }
            }
            if(sourceDistortionPairSlots) {
                MaterialInstance auxiliary=slot<indexedSpans?sourceDistortionBindings[indexedSpanMaterialBinding[slot]]:null;
                manager.setGeometryAt(indexedRenderable,MAX_DRAW_SPANS+slot,RenderableManager.PrimitiveType.TRIANGLES,
                    indexedVertices,indexedIndices,first,auxiliary!=null?count:0);
                if(auxiliary!=null)manager.setMaterialInstanceAt(indexedRenderable,MAX_DRAW_SPANS+slot,auxiliary);
            }
        }
        submittedIndexedSpans = indexedSpans;
        bounds.setCenter(centerX, centerY, centerZ);
        bounds.setHalfExtent(extentX, extentY, extentZ);
        manager.setAxisAlignedBoundingBox(renderable, bounds);
        manager.setAxisAlignedBoundingBox(indexedRenderable, bounds);
        if (quadCount > 0) {
            vertices.setBufferAt(engine, 0, out, 0, out.remaining());
        }
        if (indexedIndexCount > 0) {
            FloatBuffer indexedVertexData = indexedUploadFloats[ring];
            indexedVertexData.limit(
                indexedVertexCount * indexedFloatsPerVertex);
            indexedVertexData.position(0);
            IntBuffer indexedIndexData = indexedUploadIndices[ring];
            indexedIndexData.limit(indexedIndexCount);
            indexedIndexData.position(0);
            indexedVertices.setBufferAt(engine, 0, indexedVertexData, 0,
                indexedVertexData.remaining());
            indexedIndices.setBuffer(engine, indexedIndexData);
        }
        Fence fence = engine.createFence();
        if (fence == null) {
            releaseRing(ring);
            throw new IllegalStateException("hero_upload_fence_create_failed");
        }
        fences[ring] = fence;
        setVisible(true);
        activeIndexedBatch = null;
        return result(status + "_MATERIAL_DRAWS_" + spans
            + "_INDEXED_MATERIAL_DRAWS_" + indexedSpans,
            visibleElements, spans + indexedSpans + constructionStageDraws, bytes, started);
    }

    private void recordSpan(int first, int count, int materialBinding) {
        if (materialBinding < 0 || materialBinding >= materialBindingCount) {
            throw new IllegalArgumentException(
                "vfx_record_material_binding_invalid_" + materialBinding);
        }
        if (spans > 0 && spanMaterialBinding[spans - 1] == materialBinding
                && spanFirst[spans - 1] + spanCount[spans - 1] == first) {
            spanCount[spans - 1] += count;
        } else {
            if (spans == MAX_DRAW_SPANS) throw new IllegalStateException("VFX_MATERIAL_SPAN_OVERFLOW");
            spanFirst[spans] = first;
            spanCount[spans] = count;
            spanMaterialBinding[spans++] = materialBinding;
        }
    }

    private void recordIndexedSpan(int firstIndex, int indexCount, int materialBinding) {
        if (materialBinding < 0 || materialBinding >= materialBindingCount) {
            throw new IllegalArgumentException(
                "vfx_record_indexed_material_binding_invalid_" + materialBinding);
        }
        if (firstIndex < 0 || indexCount <= 0
                || firstIndex + indexCount > indexedIndexCapacity) {
            throw new IllegalArgumentException("vfx_record_indexed_span_bounds");
        }
        if (indexedSpans > 0
                && indexedSpanMaterialBinding[indexedSpans - 1] == materialBinding
                && indexedSpanFirst[indexedSpans - 1]
                    + indexedSpanCount[indexedSpans - 1] == firstIndex) {
            indexedSpanCount[indexedSpans - 1] += indexCount;
        } else {
            if (indexedSpans == MAX_DRAW_SPANS) {
                throw new IllegalStateException("VFX_INDEXED_MATERIAL_SPAN_OVERFLOW");
            }
            indexedSpanFirst[indexedSpans] = firstIndex;
            indexedSpanCount[indexedSpans] = indexCount;
            indexedSpanMaterialBinding[indexedSpans++] = materialBinding;
        }
    }

    private void advanceSharedEvents(float deltaSeconds, float maximumLifetime) {
        float limit = Math.max(0.05f, maximumLifetime);
        for (int index = 0; index < MAX_SHARED_EVENTS; index++) {
            if (!sharedActive[index]) continue;
            sharedAge[index] += deltaSeconds;
            if (sharedAge[index] > limit) sharedActive[index] = false;
        }
    }

    private void ingestSharedEvents(SolumVfxEventChannel.Record[] events, int eventCount) {
        int count = events == null ? 0 : Math.max(0, Math.min(eventCount, events.length));
        for (int input = 0; input < count; input++) {
            SolumVfxEventChannel.Record event = events[input];
            if (event == null) continue;
            int slot = findSharedEvent(event.eventId, event.revision);
            if (slot >= 0) continue; // Same event is not a new spawn on every delivery.
            if (slot < 0) slot = findFreeSharedEvent();
            if (slot < 0) {
                slot = oldestSharedEvent();
                sharedEventsReplaced++;
            }
            sharedActive[slot] = true;
            particleClockOwners[slot + 1] = null;
            sharedEventId[slot] = event.eventId;
            sharedRevision[slot] = event.revision;
            sharedAge[slot] = 0.0f;
            sharedExecution[slot].reset();
            sharedImpact[slot] = event.type == SolumVfxEventChannel.Type.IMPACT
                || event.type == SolumVfxEventChannel.Type.FOOTSTEP
                || event.type == SolumVfxEventChannel.Type.SPLASH;
            sharedX[slot] = finite(event.positionX);
            sharedY[slot] = finite(event.positionY);
            sharedZ[slot] = finite(event.positionZ);
            float length = (float)Math.sqrt(event.normalX * event.normalX
                + event.normalY * event.normalY + event.normalZ * event.normalZ);
            sharedNx[slot] = length > 0.00001f ? event.normalX / length : 0.0f;
            sharedNy[slot] = length > 0.00001f ? event.normalY / length : 1.0f;
            sharedNz[slot] = length > 0.00001f ? event.normalZ / length : 0.0f;
            sharedEnergy[slot] = Math.max(0.0f, finite(event.energy));
            sharedSurface[slot] = safe(event.surfaceSemanticId);
            sharedMatter[slot] = safe(event.matterId);
            sharedEventsAccepted++;
        }
    }

    private int findSharedEvent(long eventId, long revision) {
        for (int index = 0; index < MAX_SHARED_EVENTS; index++) {
            if (sharedActive[index] && sharedEventId[index] == eventId
                    && sharedRevision[index] == revision) return index;
        }
        return -1;
    }

    private int findFreeSharedEvent() {
        for (int index = 0; index < MAX_SHARED_EVENTS; index++) {
            if (!sharedActive[index]) return index;
        }
        return -1;
    }

    private int oldestSharedEvent() {
        int result = 0;
        for (int index = 1; index < MAX_SHARED_EVENTS; index++) {
            if (sharedAge[index] > sharedAge[result]) result = index;
        }
        return result;
    }

    private int countSharedEvents() {
        int count = 0;
        for (boolean active : sharedActive) if (active) count++;
        return count;
    }

    private void clearSharedEvents() {
        Arrays.fill(particleClockOwners, null);
        Arrays.fill(sharedActive, false);
        Arrays.fill(sharedAge, 0.0f);
        sharedEventsActive = 0;
    }

    private static float finite(float value) {
        return Float.isFinite(value) ? value : 0.0f;
    }

    private void setVisible(boolean next) {
        if (renderable == 0 || visible == next) return;
        engine.getRenderableManager().setLayerMask(renderable, 0xff, next ? 0x01 : 0x00);
        if (indexedRenderable != 0) {
            engine.getRenderableManager().setLayerMask(
                indexedRenderable, 0xff, next ? 0x01 : 0x00);
        }
        visible = next;
    }

    private void setLight(
            boolean active, float x, float y, float z, float intensity,
            SolumVfxRecipe recipe) {
        if (lightInstance == 0) return;
        LightManager manager = engine.getLightManager();
        manager.setPosition(lightInstance, x, y, z);
        manager.setColor(lightInstance,
            recipe.primaryR,
            recipe.primaryG,
            recipe.primaryB);
        manager.setFalloff(lightInstance, Math.max(2.5f, recipe.size * 5.0f));
        manager.setIntensity(lightInstance, active ? Math.max(0.0f, intensity) : 0.0f);
    }

    private int acquireRing() {
        refreshRings();
        for (int attempt = 0; attempt < uploadRingSize; attempt++) {
            int index = (nextRing + attempt) % uploadRingSize;
            if (!busy[index]) {
                busy[index] = true;
                nextRing = (index + 1) % uploadRingSize;
                return index;
            }
        }
        return -1;
    }

    private void refreshRings() {
        for (int index = 0; index < RING_SIZE; index++) {
            if (!busy[index] || fences[index] == null) continue;
            Fence.FenceStatus result = fences[index].wait(Fence.Mode.DONT_FLUSH, 0L);
            if (result == Fence.FenceStatus.ERROR) {
                throw new IllegalStateException("hero_upload_fence_error_" + index);
            }
            if (result != Fence.FenceStatus.CONDITION_SATISFIED) continue;
            engine.destroyFence(fences[index]);
            fences[index] = null;
            busy[index] = false;
        }
    }

    /** Independent native material-slot truth for the diagnostic runner only.
     * Never reports API state as GPU execution or source-owner parity. */
    int verifyActiveMaterialAssignments() {
        if(released)throw new IllegalStateException("vfx_material_receipt_presenter_released");
        if(!visible)return 0;
        RenderableManager manager=engine.getRenderableManager();
        int verified=0;
        for(int slot=0;slot<submittedSpans;slot++) {
            if(spanCount[slot]<=0)continue;
            int binding=spanMaterialBinding[slot];
            if(binding<0 || binding>=materialBindingCount)
                throw new IllegalStateException("vfx_native_material_receipt_binding_invalid");
            SolumFilamentVfxMaterialScalars.verifyRenderableAssignment(manager,renderable,slot,materialBindings[binding]);
            verified++;
        }
        for(int slot=0;slot<submittedIndexedSpans;slot++) {
            if(indexedSpanCount[slot]<=0)continue;
            int binding=indexedSpanMaterialBinding[slot];
            if(binding<0 || binding>=materialBindingCount)
                throw new IllegalStateException("vfx_native_material_receipt_indexed_binding_invalid");
            SolumFilamentVfxMaterialScalars.verifyRenderableAssignment(manager,indexedRenderable,slot,materialBindings[binding]);
            verified++;
        }
        return verified;
    }

    private void releaseRing(int index) {
        if (index >= 0 && index < uploadRingSize && fences[index] == null) busy[index] = false;
    }

    void deactivate(String reason) {
        // Stop/release must also survive sibling packed-slot relocation, and
        // must not write a missing native component through its former slot.
        renderable = entity == 0 ? 0 : engine.getRenderableManager().getInstance(entity);
        indexedRenderable = indexedEntity == 0 ? 0 : engine.getRenderableManager().getInstance(indexedEntity);
        lightInstance = lightEntity == 0 ? 0 : engine.getLightManager().getInstance(lightEntity);
        closeConstructionStages();
        sharedMode = false;
        clearSharedEvents();
        activeEvent = Long.MIN_VALUE;
        sourceEmissionAllowed = true;
        sourceResetPending = false;
        age = 0.0f;
        materialTimeSeconds = 0.0f;
        materialClockFrame = Long.MIN_VALUE;
        eventExecution.reset();
        currentExecution = eventExecution;
        hitAge = Float.POSITIVE_INFINITY;
        actualImpact = null;
        impactSource = SolumVfxImpactOutcome.Source.NONE;
        impactQueryCapabilityId = "NONE";
        impactPose = SolumVfxSpacePose.unavailable("impact_inactive", 0L);
        worldEffectBindingsFired = 0;
        spacePoseRejects = 0;
        lastSpacePoseStatus = "SPACE_POSE_INACTIVE";
        decalStatus = "DECAL_NOT_REQUESTED";
        clearStatefulParticles();
        setVisible(false);
        if (lightInstance != 0) engine.getLightManager().setIntensity(lightInstance, 0.0f);
        spriteQuads = ribbonQuads = meshQuads = indexedMeshInstances = 0;
        indexedMeshWorldBasisInstances = 0;
        activeIndexedBatch = null;
        status = "HERO_INACTIVE_" + safe(reason);
    }

    void release() {
        if (released) return;
        clearConstructionTimeline();
        for(SolumVfxRuntime.SourceParticleStep particles:sourceParticles)if(particles!=null)particles.closeGpuExecutor();
        released = true;
        deactivate("RELEASE");
        for (int index = 0; index < RING_SIZE; index++) {
            if (fences[index] != null) {
                try { engine.destroyFence(fences[index]); } catch (Throwable ignored) { }
                fences[index] = null;
            }
            busy[index] = false;
        }
        try { if (entity != 0) scene.removeEntity(entity); } catch (Throwable ignored) { }
        try { if (indexedEntity != 0) scene.removeEntity(indexedEntity); } catch (Throwable ignored) { }
        try { if (lightEntity != 0) scene.removeEntity(lightEntity); } catch (Throwable ignored) { }
        try { if (entity != 0) engine.getRenderableManager().destroy(entity); } catch (Throwable ignored) { }
        try { if (indexedEntity != 0) engine.getRenderableManager().destroy(indexedEntity); } catch (Throwable ignored) { }
        try { if (lightEntity != 0) engine.getLightManager().destroy(lightEntity); } catch (Throwable ignored) { }
        for (int index = 0; index < materialBindingCount; index++) {
            if(sourceDistortionBindings[index]!=null) {
                try {engine.destroyMaterialInstance(sourceDistortionBindings[index]);}catch(Throwable ignored) { }
                sourceDistortionBindings[index]=null;
                sourceDistortionTimeBindings[index]=0;
            }
            try { engine.destroyMaterialInstance(materialBindings[index]); } catch (Throwable ignored) { }
            materialBindings[index] = null;
            materialBindingKeys[index] = null;
        }
        materialBindingCount = 0;
        if(authoredMaterialPrograms!=null) {
            try {authoredMaterialPrograms.release();}catch(Throwable ignored) { }
            authoredMaterialPrograms=null;
        }
        materialFeatureMask = 0;
        instance = null;
        smokeInstance = null;
        try { if (material != null) engine.destroyMaterial(material); } catch (Throwable ignored) { }
        try { if (smokeMaterial != null) engine.destroyMaterial(smokeMaterial); } catch (Throwable ignored) { }
        try { if (litSmokeMaterial != null) engine.destroyMaterial(litSmokeMaterial); } catch (Throwable ignored) { }
        try { if (decalMaterial != null) engine.destroyMaterial(decalMaterial); } catch (Throwable ignored) { }
        try { if (vertices != null) engine.destroyVertexBuffer(vertices); } catch (Throwable ignored) { }
        try { if (indices != null) engine.destroyIndexBuffer(indices); } catch (Throwable ignored) { }
        try { if (indexedVertices != null) engine.destroyVertexBuffer(indexedVertices); } catch (Throwable ignored) { }
        try { if (indexedIndices != null) engine.destroyIndexBuffer(indexedIndices); } catch (Throwable ignored) { }
        // Closed components may remain referenced by editor history/diagnostics.
        // Do not retain their large CPU upload storage through that lifetime.
        // Native in-flight upload callbacks own their own strong buffer refs;
        // this drops Java ownership,never force-frees GPU-visible memory.
        Arrays.fill(uploadBytes,null);Arrays.fill(uploadFloats,null);
        Arrays.fill(indexedUploadBytes,null);Arrays.fill(indexedUploadFloats,null);
        Arrays.fill(indexedIndexBytes,null);Arrays.fill(indexedUploadIndices,null);
        Arrays.fill(indexedBatches,null);
        for (int index = 0; index < resourceTextureCount; index++) {
            if(sharedTextureOwner==null)
                try { engine.destroyTexture(resourceTextures[index]); } catch (Throwable ignored) { }
            resourceTextures[index] = null;
            textureIds[index] = null;
        }
        resourceTextureCount = 0;
        Arrays.fill(meshTemplateIds, null);
        Arrays.fill(meshTemplates, null);
        meshTemplateCount = 0;
        atlas = null;
        smokeAtlas = null;
        boundRecipe = null;
        if (entity != 0) try { EntityManager.get().destroy(entity); } catch (Throwable ignored) { }
        if (indexedEntity != 0) try { EntityManager.get().destroy(indexedEntity); } catch (Throwable ignored) { }
        if (lightEntity != 0) try { EntityManager.get().destroy(lightEntity); } catch (Throwable ignored) { }
        entity = renderable = indexedEntity = indexedRenderable = lightEntity = lightInstance = 0;
        status = "HERO_RELEASED";
    }

    String status() {
        return status + "_" + decalStatus + "_MATERIAL_FEATURE_MASK_" + materialFeatureMask;
    }

    private SolumVfxDispatchResult result(
            String value, int quads, int draws, long bytes, long started) {
        return new SolumVfxDispatchResult(
            value, quads, quads, 0, quads, quads, 0, 0,
            bytes, draws, System.nanoTime() - started, true).withImpactOutcome(
                currentImpactOutcome());
    }

    private void requireLive() {
        if (released) throw new IllegalStateException("hero_presenter_released");
    }

    private static ByteBuffer direct(byte[] bytes) {
        ByteBuffer value = ByteBuffer.allocateDirect(bytes.length).order(ByteOrder.nativeOrder());
        value.put(bytes).flip();
        return value;
    }

    private static float clamp(float value, float minimum, float maximum) {
        return Math.max(minimum, Math.min(maximum, value));
    }

    private static String safe(String value) {
        if (value == null || value.trim().isEmpty()) return "UNKNOWN";
        return value.trim().replaceAll("[^A-Za-z0-9_.-]", "_");
    }

    private static String format3(float value) {
        return String.format(java.util.Locale.US, "%.3f", value);
    }
}
