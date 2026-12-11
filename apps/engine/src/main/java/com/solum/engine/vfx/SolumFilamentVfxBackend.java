package com.solum.engine.vfx;

import android.content.res.AssetManager;
import android.graphics.Bitmap;

import com.google.android.filament.Box;
import com.google.android.filament.Engine;
import com.google.android.filament.EntityManager;
import com.google.android.filament.Fence;
import com.google.android.filament.IndexBuffer;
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
import java.nio.ShortBuffer;

/** One-owner pooled Filament presenter for verified SOLUM Rain, Snow and Dust packages. */
public final class SolumFilamentVfxBackend implements SolumVfxBackend {
    private enum TextureSemantic {
        SRGB_COLOR,
        LINEAR_MASK
    }

    public static final String BACKEND_ID = "SOLUM_FILAMENT_VFX_V1";

    // Explicit diagnostic process only. Native reads allocate wrappers and are
    // not permitted in candidate timing captures. Normal render path stays off.
    private final boolean nativeMaterialReceipts = "1".equals(
        System.getenv("SOLUM_VFX_NATIVE_MATERIAL_RECEIPTS"));
    private int nativeMaterialReceiptRecords;

    private static final int UPLOAD_RING_SIZE = 3;
    private static final int MAX_PARTICLES = Math.max(
        Math.max(SolumRainParticlePool.CAPACITY, SolumSnowParticlePool.CAPACITY),
        SolumDustParticlePool.CAPACITY);
    private static final int MAX_VERTICES = MAX_PARTICLES * 4;
    private static final int MAX_INDICES = MAX_PARTICLES * 6;

    private static final class Presenter {
        final String systemId;
        final Box bounds;
        Material material;
        MaterialInstance instance;
        Texture atlas;
        Texture secondaryAtlas;
        VertexBuffer vertices;
        IndexBuffer indices;
        int entity;
        int renderable;
        int visibleParticles;
        boolean visible;
        boolean ambientFogCached;
        int ambientFogRBits;
        int ambientFogGBits;
        int ambientFogBBits;
        boolean geometryRangeCached;
        int geometryIndexCount;
        boolean boundsCenterCached;
        int boundsCenterXBits;
        int boundsCenterYBits;
        int boundsCenterZBits;
        String proof = "";

        Presenter(String systemId, float extent) {
            this.systemId = systemId;
            bounds = new Box(0.0f, 0.0f, 0.0f, extent, extent, extent);
        }
    }

    private final Engine engine;
    private final Scene scene;
    private final AssetManager assets;
    private final Thread resourceThread = Thread.currentThread();
    private static final long COMPONENT_UPLOAD_BUDGET = 32L * 1024 * 1024;
    private static final long RECORDED_COMPONENT_UPLOAD_BUDGET = 128L * 1024 * 1024;
    private long componentUploadBytes;
    private final java.util.ArrayList<HeroComponentResources> heroComponents = new java.util.ArrayList<>();
    private SolumFilamentHeroVfxPresenter.PreparedMaterialProvider preparedProvider;
    private SolumVfxBirthProgram.ContextProvider birthProvider;
    private SolumFilamentHeroVfxPresenter hero;
    private final java.util.ArrayList<SolumVfxResourceCatalog.Resource> sharedTextureDescriptors=new java.util.ArrayList<>();
    private final java.util.ArrayList<Texture> sharedTextures=new java.util.ArrayList<>();
    private final SolumFilamentHeroVfxPresenter.SharedTextureOwner sharedTextureOwner=
        new SolumFilamentHeroVfxPresenter.SharedTextureOwner() {
            public Texture find(SolumVfxResourceCatalog.Resource descriptor) {
                requireResourceThread();requireLive();
                for(int i=0;i<sharedTextureDescriptors.size();i++)
                    if(descriptor.samePayload(sharedTextureDescriptors.get(i))
                            && descriptor.colorSpace==sharedTextureDescriptors.get(i).colorSpace
                            && descriptor.byteLength==sharedTextureDescriptors.get(i).byteLength)
                        return sharedTextures.get(i);
                return null;
            }
            public void admit(SolumVfxResourceCatalog.Resource descriptor,Texture texture) {
                requireResourceThread();requireLive();
                if(texture==null || sharedTextures.size()>=256 || find(descriptor)!=null)
                    throw new IllegalStateException("vfx_shared_texture_admission_invalid");
                sharedTextureDescriptors.add(descriptor);sharedTextures.add(texture);
            }
        };

    /** Cold legacy registration only. Component-only users must not allocate
     * an unused maximum shared-event upload ring alongside their own ring. */
    private SolumFilamentHeroVfxPresenter legacyHero() {
        requireResourceThread(); requireLive();
        if(hero==null) {
            hero=new SolumFilamentHeroVfxPresenter(assets,engine,scene);
            hero.setSharedTextureOwner(sharedTextureOwner);
            hero.setPreparedMaterialProvider(preparedProvider);
            hero.setBirthContextProvider(birthProvider);
        }
        return hero;
    }

    void setPreparedMaterialProvider(SolumFilamentHeroVfxPresenter.PreparedMaterialProvider provider) {
        if (!heroComponents.isEmpty()) throw new IllegalStateException("vfx_component_provider_already_registered");
        if(hero!=null)hero.setPreparedMaterialProvider(provider);
        preparedProvider = provider;
    }

    void setBirthContextProvider(SolumVfxBirthProgram.ContextProvider provider) {
        if (!heroComponents.isEmpty()) throw new IllegalStateException("vfx_component_provider_already_registered");
        if(hero!=null)hero.setBirthContextProvider(provider);
        birthProvider = provider;
    }

    /** Allocate on registration, never clone the legacy maximum buffers per component.
     * Caller must separately certify source identity/lifecycle/current inputs. */
    public HeroComponentResources createHeroComponent(SolumVfxCompiledRecipe recipe) throws Exception {
        return createHeroComponent(recipe, preparedProvider, birthProvider);
    }

    /** Cold instance-scoped providers: repeated source assets may have different
     * recorded states/materials on the same world clock. Never mutate the
     * shared legacy provider to register the next source component. */
    HeroComponentResources createHeroComponent(SolumVfxCompiledRecipe recipe,
            SolumFilamentHeroVfxPresenter.PreparedMaterialProvider preparedProvider,
            SolumVfxBirthProgram.ContextProvider birthProvider) throws Exception {
        requireResourceThread(); requireLive();
        if(recipe.source.recordedStateSha256!=null
                && (preparedProvider==null || !preparedProvider.usesSourceIndexedMaterialStream()))
            throw new IllegalStateException("vfx_recorded_source_renderer_bundle_required");
        if(preparedProvider!=null && preparedProvider.usesSourceIndexedMaterialStream()) {
            for(SolumVfxSystem.Layer layer:recipe.system.layers) {
                SolumVfxResourceCatalog.Resource mesh=SolumVfxResourceCatalog.find(layer.meshResourceId);
                if(recipe.source.sourceIdentity==null || (layer.renderer!=SolumVfxSystem.RendererType.SPRITE
                        && (layer.renderer!=SolumVfxSystem.RendererType.MESH || mesh==null
                            || !SolumVfxMeshTemplate.load(assets,mesh).indexed)))
                    throw new IllegalStateException("vfx_source_material_extended_stream_scope_unsupported");
            }
        }
        SolumFilamentHeroVfxPresenter.Capacity capacity=recipe.source.recordedStateSha256!=null
                && birthProvider instanceof SolumVfxRecordedSource
            ? SolumFilamentHeroVfxPresenter.Capacity.forRecordedRecipe(recipe,(SolumVfxRecordedSource)birthProvider,preparedProvider)
            : SolumFilamentHeroVfxPresenter.Capacity.forRecipe(
                recipe,preparedProvider!=null && preparedProvider.usesSourceIndexedMaterialStream());
        long admissionBudget=recipe.source.recordedStateSha256!=null
            ? RECORDED_COMPONENT_UPLOAD_BUDGET:COMPONENT_UPLOAD_BUDGET;
        if (heroComponents.size() >= 32 || capacity.uploadBytes > admissionBudget - componentUploadBytes)
            throw new IllegalStateException("vfx_component_upload_budget_exceeded");
        SolumFilamentHeroVfxPresenter presenter = new SolumFilamentHeroVfxPresenter(assets, engine, scene, capacity, false);
        try {
            presenter.setSharedTextureOwner(sharedTextureOwner);
            presenter.setPreparedMaterialProvider(preparedProvider);
            presenter.setBirthContextProvider(birthProvider);
            if (!presenter.supports(recipe)) throw new IllegalStateException("vfx_component_recipe_unsupported:"+presenter.status());
            HeroComponentResources component = new HeroComponentResources(recipe, presenter, capacity.uploadBytes, birthProvider);
            heroComponents.add(component); componentUploadBytes += capacity.uploadBytes;
            return component;
        } catch (Exception | Error failure) {
            try { presenter.release(); } catch (Throwable cleanup) { failure.addSuppressed(cleanup); }
            throw failure;
        }
    }

    @Override public boolean ownsHeroComponent(SolumVfxBackend.HeroComponent component) {
        requireResourceThread(); requireLive();
        for (HeroComponentResources owned : heroComponents) if (owned == component) return true;
        return false;
    }

    public final class HeroComponentResources implements SolumVfxBackend.HeroComponent,
            SolumVfxRuntime.OwnerComponentLifecycleTarget {
        private SolumVfxCompiledRecipe recipe;
        private final SolumFilamentHeroVfxPresenter presenter;
        private final long uploadBytes;
        /** Captured at registration; independent of the backend's legacy defaults. */
        private final SolumVfxBirthProgram.ContextProvider birthProvider;
        private long lastFrame = -1;
        private boolean closed;
        private SolumVfxRuntime.BoundOwnerExecution lifecycleOwner;
        private SolumFilamentVfxComponentTree.SourceComponent sourceComponent;
        private final float[] sourceWorldMatrix=new float[16];
        private final SolumVfxBirthProgram.Context sourceOwnerContext=new SolumVfxBirthProgram.Context();
        private boolean sourceControlStarted;
        private boolean sourceControlEmitting;
        private boolean recordedSourceBound;
        private HeroComponentResources(SolumVfxCompiledRecipe recipe, SolumFilamentHeroVfxPresenter presenter,
                long bytes, SolumVfxBirthProgram.ContextProvider birthProvider) {
            this.recipe=recipe; this.presenter=presenter; this.uploadBytes=bytes;this.birthProvider=birthProvider;
        }
        private void current() {
            requireResourceThread(); requireLive();
            if (closed) throw new IllegalStateException("vfx_component_released");
            if (sourceComponent!=null) sourceComponent.nativeEntity();
            presenter.verifyComponentNativeGeneration();
        }
        int nativeEntityForProof() { current(); return presenter.componentNativeEntity(); }
        float ageForProof() { current(); return presenter.componentAge(); }
        long[] stageExecutionForProof() {current();return presenter.stageExecutionForProof();}
        long uploadBytesForProof() { current(); return uploadBytes; }
        long sourceClockBirthsForProof() { current(); return presenter.sourceClockBirthsForProof(); }
        /** Same component owns a finite recording, without inventing a particle/controller VM. */
        public void bindRecordedPlayback() {
            current();
            if(recordedSourceBound || sourceComponent!=null || lastFrame!=-1
                    || recipe.source.recordedStateSha256==null || birthProvider==null
                    || !birthProvider.supportsRecordedSourcePlayback())
                throw new IllegalStateException("vfx_recorded_component_binding_invalid");
            presenter.bindSourceParticleDispatch(recipe,presenter.componentNativeEntity());recordedSourceBound=true;
        }
        int sourceClockAliveForProof() { current(); return presenter.sourceClockAliveForProof(); }
        /** Exact provenance join only. Does not certify all source stages,
         * materials, overrides or current world inputs. */
        void requireSourceAsset(String asset) {
            requireSourceClockControl();
            if (recipe.source.sourceIdentity == null
                    || !recipe.source.sourceIdentity.asset.equals(asset))
                throw new IllegalArgumentException("vfx_component_original_source_recipe_required");
        }
        void bindSourceComponent(SolumFilamentVfxComponentTree.SourceComponent source,
                SolumVfxRuntime.BoundOwnerExecution owner) {
            current();
            if(source==null || sourceComponent!=null)
                throw new IllegalArgumentException("vfx_component_source_binding_invalid");
            requireSourceAsset(source.sourceParticleAsset());
            presenter.validateSourceParticleDispatch(recipe,source.nativeEntity(),birthProvider);
            bindSourceClockLifecycle(owner);
            sourceComponent=source;
            presenter.setBirthContextProvider(new SolumVfxBirthProgram.ContextProvider() {
                public boolean supportsSourceParticleDispatch() {
                    return birthProvider!=null && birthProvider.supportsSourceParticleDispatch();
                }
                public boolean supportsRecordedSourcePlayback() {
                    return birthProvider!=null && birthProvider.supportsRecordedSourcePlayback();
                }
                public String recordedSourceAsset() {current();return birthProvider.recordedSourceAsset();}
                public String recordedSourceDigest() {current();return birthProvider.recordedSourceDigest();}
                public float recordedPlaybackAge(long frameId) {
                    requireFrame(frameId);return birthProvider.recordedPlaybackAge(frameId);
                }
                public String recordedEmitterForLayer(String layerId) {current();return birthProvider.recordedEmitterForLayer(layerId);}
                public SolumVfxRuntime.SourceParticleStep.RecordedFrame recordedLayerFrame(String layerId,long frameId,float age) {
                    requireFrame(frameId);return birthProvider.recordedLayerFrame(layerId,frameId,age);
                }
                public SolumVfxRuntime.SourceParticleStep.RecordedFrame recordedSourceFrame(
                        SolumVfxBirthProgram birth,long frameId,int layer,float ageSeconds) {
                    requireFrame(frameId);
                    return birthProvider.recordedSourceFrame(birth,frameId,layer,ageSeconds);
                }
                public boolean supportsSourceInterpolatedDispatch() {
                    return birthProvider!=null && birthProvider.supportsSourceInterpolatedDispatch();
                }
                public boolean supportsSourceGpuParticleDispatch() {
                    return birthProvider!=null && birthProvider.supportsSourceGpuParticleDispatch();
                }
                public SolumVfxRuntime.SourceParticleStep.GpuExecutor sourceGpuExecutor(
                        SolumVfxBirthProgram birth,SolumVfxBirthProgram update,int layer,int capacity) {
                    current();return birthProvider.sourceGpuExecutor(birth,update,layer,capacity);
                }
                public void prepareSourceGpuInputs(SolumVfxBirthProgram birth,SolumVfxBirthProgram update,
                        long frameId,int layer,float delta,SolumVfxBirthProgram.Context out,float[] previousOwner) {
                    requireFrame(frameId);
                    birthProvider.prepareSourceGpuInputs(birth,update,frameId,layer,delta,out,previousOwner);
                    if(out.currentComponentNativeEntity!=sourceComponent.nativeEntity())
                        throw new IllegalStateException("vfx_source_gpu_component_owner_mismatch");
                    copyOwner(out);
                }
                public void prepareSourceInterpolatedBirth(SolumVfxBirthProgram program,long frameId,int layer,int slot,
                        int execIndex,int count,long before,float interval,float start,int group,float delta,
                        float spawnTime,float updateTime,SolumVfxBirthProgram.Context out) {
                    requireFrame(frameId);int entity=sourceComponent.nativeEntity();out.currentComponentNativeEntity=entity;
                    birthProvider.prepareSourceInterpolatedBirth(program,frameId,layer,slot,execIndex,count,before,
                        interval,start,group,delta,spawnTime,updateTime,out);
                    if(out.currentComponentNativeEntity!=entity)throw new IllegalStateException("vfx_source_birth_component_owner_mismatch");
                    // Source matrices are current-only; keep provider's actual
                    // interpolated Engine.Owner.Position, not matrix origin.
                    double x=out.ownerX,y=out.ownerY,z=out.ownerZ;
                    copyOwner(out);out.ownerX=x;out.ownerY=y;out.ownerZ=z;
                }
                public SolumVfxRuntime.SourceEmitterStep currentSourceEmitter(SolumVfxBirthProgram birth,long frameId,int layer) {
                    requireFrame(frameId);return sourceComponent.currentSourceEmitter(birth,frameId);
                }
                public boolean sourceInterpolatedSpawn(SolumVfxBirthProgram birth,int layer) {
                    current();return birthProvider.sourceInterpolatedSpawn(birth,layer);
                }
                public void prepareSourceBirth(SolumVfxBirthProgram program,long frameId,int layer,int slot,
                        int execIndex,int count,long before,float interval,float start,int group,SolumVfxBirthProgram.Context out) {
                    requireFrame(frameId);int entity=sourceComponent.nativeEntity();out.currentComponentNativeEntity=entity;
                    birthProvider.prepareSourceBirth(program,frameId,layer,slot,execIndex,count,before,interval,start,group,out);
                    if(out.currentComponentNativeEntity!=entity)throw new IllegalStateException("vfx_source_birth_component_owner_mismatch");
                    copyOwner(out);
                }
                public void prepareSourceUpdate(SolumVfxBirthProgram program,long frameId,int layer,int slot,
                        int execIndex,int originalCount,float delta,SolumVfxBirthProgram.State state,
                        SolumVfxBirthProgram.State initial,SolumVfxBirthProgram.Context out) {
                    requireFrame(frameId);int entity=sourceComponent.nativeEntity();out.currentComponentNativeEntity=entity;
                    birthProvider.prepareSourceUpdate(program,frameId,layer,slot,execIndex,originalCount,delta,state,initial,out);
                    if(out.currentComponentNativeEntity!=entity)throw new IllegalStateException("vfx_source_update_component_owner_mismatch");
                    copyOwner(out);
                }
                private void requireFrame(long frameId) {
                    current();
                    if(birthProvider==null || frameId!=lastFrame || !sourceOwnerContext.ownerMatricesAvailable)
                        throw new IllegalStateException("vfx_source_particle_current_context_unavailable");
                }
                private void copyOwner(SolumVfxBirthProgram.Context out) {
                    System.arraycopy(sourceOwnerContext.ownerLocalToWorld,0,out.ownerLocalToWorld,0,16);
                    System.arraycopy(sourceOwnerContext.ownerWorldToLocal,0,out.ownerWorldToLocal,0,16);
                    System.arraycopy(sourceOwnerContext.ownerLocalToWorldNoScale,0,out.ownerLocalToWorldNoScale,0,16);
                    System.arraycopy(sourceOwnerContext.ownerWorldToLocalNoScale,0,out.ownerWorldToLocalNoScale,0,16);
                    out.ownerX=sourceOwnerContext.ownerX;out.ownerY=sourceOwnerContext.ownerY;
                    out.ownerZ=sourceOwnerContext.ownerZ;out.ownerMatricesAvailable=true;
                }
                public void prepare(SolumVfxBirthProgram program,long frameId,int layer,int slot,
                        float generation,float birthAge,float x,float y,float z,SolumVfxBirthProgram.Context out) {
                    requireFrame(frameId);
                    // Dispatch/RNG remains source provider-owned, not slot/frame seeds.
                    int entity=sourceComponent.nativeEntity();out.currentComponentNativeEntity=entity;
                    birthProvider.prepare(program,frameId,layer,slot,generation,birthAge,x,y,z,out);
                    if(out.currentComponentNativeEntity!=entity)
                        throw new IllegalStateException("vfx_source_birth_component_owner_mismatch");
                    copyOwner(out);
                }
                public boolean supportsSourceUpdate() {
                    return birthProvider!=null && birthProvider.supportsSourceUpdate();
                }
                public void prepareUpdate(SolumVfxBirthProgram program,long frameId,int layer,int slot,
                        float generation,boolean newBirth,float worldDelta,SolumVfxBirthProgram.State state,
                        SolumVfxBirthProgram.State initial,SolumVfxBirthProgram.Context out) {
                    requireFrame(frameId);
                    int entity=sourceComponent.nativeEntity();out.currentComponentNativeEntity=entity;
                    birthProvider.prepareUpdate(program,frameId,layer,slot,generation,newBirth,worldDelta,state,initial,out);
                    if(out.currentComponentNativeEntity!=entity)
                        throw new IllegalStateException("vfx_source_update_component_owner_mismatch");
                    copyOwner(out);
                }
            });
            presenter.bindSourceParticleDispatch(recipe,source.nativeEntity());
        }
        private void requireSourceClockControl() {
            current();
            if (recipe.executionPlan == null || recipe.executionPlan.statefulLayers != 0
                    || recipe.executionPlan.layers.length == 0)
                throw new IllegalStateException("vfx_component_source_clock_control_unverified");
            for (SolumVfxExecutionPlan.LayerPlan layer : recipe.executionPlan.layers)
                if (layer.particleClockPolicy == -1
                        || (layer.particleClockPolicy & SolumVfxParticleClock.KILL) == 0)
                    throw new IllegalStateException("vfx_component_source_clock_control_unverified");
        }
        /** Graceful source-clock stop: existing particles continue updating.
         * This is not actor/asset admission or a complete Niagara controller. */
        public void stopSourceEmission() {
            requireSourceClockControl();
            if (lifecycleOwner != null) deactivate(); else presenter.stopSourceEmission();
        }
        /** Explicit reset of the same instance; no synthetic event revision. */
        public void resetSourceSimulation() {
            requireSourceClockControl();
            if (lifecycleOwner != null) activate(true); else presenter.resetSourceSimulation();
        }
        /** Scoped finite-Kill controller admission. Does not certify source asset
         * provenance, full Actor registration, resume or scalability semantics. */
        public void bindSourceClockLifecycle(SolumVfxRuntime.BoundOwnerExecution owner) {
            requireSourceClockControl();
            if (owner == null || lifecycleOwner != null || lastFrame != -1)
                throw new IllegalStateException("vfx_component_lifecycle_binding_invalid");
            owner.verifyCurrent();
            presenter.stopSourceEmission();
            lifecycleOwner = owner;
        }
        @Override public void requireCurrent(SolumVfxRuntime.BoundOwnerExecution owner) {
            current();
            if (owner == null || owner != lifecycleOwner)
                throw new IllegalStateException("vfx_component_lifecycle_foreign_owner");
            owner.verifyCurrent();
        }
        @Override public void activate(boolean reset) {
            requireCurrent(lifecycleOwner);
            if (sourceControlStarted && !reset) {
                if (!sourceControlEmitting)
                    throw new IllegalStateException("vfx_source_controller_resume_without_reset_unverified");
                return; // Already-active Activate(false) must not restart this instance.
            }
            presenter.resetSourceSimulation();
            if(sourceComponent!=null && !birthProvider.supportsRecordedSourcePlayback()) {
                sourceComponent.resetSourceControllers();
                if(sourceComponent.hasBoundSourceLifecycleController())
                    sourceComponent.requestSourceExecutionState(true);
            }
            sourceControlStarted = true; sourceControlEmitting = true;
        }
        @Override public void deactivate() {
            requireCurrent(lifecycleOwner);
            // Preserve the existing admitted finite source-clock subset. A
            // missing original-stage binding is not evidence of full Niagara
            // support, but must not turn that older valid subset invisible.
            if(sourceComponent!=null && !birthProvider.supportsRecordedSourcePlayback()
                    && sourceComponent.hasBoundSourceLifecycleController())
                sourceComponent.requestSourceExecutionState(false);
            presenter.stopSourceEmission(); sourceControlEmitting = false;
        }
        @Override public boolean supports(SolumVfxCompiledRecipe value) {
            current(); return value == recipe;
        }
        /** Last native consumer-published domain,not an in-flight particle
         * snapshot or a rendering-performance metric. */
        public int sourceGpuPublishedParticles(int layer) {current();return presenter.sourceGpuPublishedParticles(layer);}
        /** Cold compiled-authoring edit. No activation/reset/new simulator. */
        public void updateAuthoredMaterialParameters(SolumVfxCompiledRecipe next) throws Exception {
            current();
            if(sourceComponent==null)throw new IllegalStateException("vfx_native_material_source_component_required");
            presenter.updateAuthoredMaterialParameters(recipe,next);
            recipe=next;
        }
        @Override public SolumVfxDispatchResult dispatch(SolumVfxHeroRequest request) throws Exception {
            current();
            if (request == null || request.recipe != recipe || frame == null)
                throw new IllegalStateException("vfx_component_recipe_or_frame_mismatch");
            if (lastFrame == frame.frameId) throw new IllegalStateException("vfx_component_duplicate_frame_dispatch");
            if (lifecycleOwner != null) {
                lifecycleOwner.verifyCurrent();
                if (!sourceControlStarted) {
                    lastFrame = frame.frameId;
                    return SolumVfxDispatchResult.noVisibleOutput("SOURCE_COMPONENT_NOT_ACTIVATED");
                }
            }
            float currentDelta=frame.deltaSeconds;
            if(recipe.source.recordedStateSha256!=null) {
                if(!recordedSourceBound)throw new IllegalStateException("vfx_recorded_component_not_bound");
            } else if(recipe.source.sourceIdentity!=null) {
                if(sourceComponent==null)
                    throw new IllegalStateException("vfx_component_original_source_scs_binding_required");
                boolean recorded=birthProvider!=null && birthProvider.supportsRecordedSourcePlayback();
                if(!recorded)currentDelta=sourceComponent.sourceEffectiveDelta(frame);
                sourceComponent.readCurrentWorldTransform(sourceWorldMatrix);
                sourceOwnerContext.setCurrentOwnerFilamentTransform(sourceWorldMatrix);
                if(!recorded)sourceComponent.stepSourceControllers(frame);
            }
            lastFrame = frame.frameId;
            if(recipe.hasSourceGpuProgrammes()) {
                if(sourceComponent==null)throw new IllegalStateException("vfx_native_source_scs_binding_required");
                presenter.publishSourceComponentTransform(sourceComponent.nativeEntity(),frame.frameId,sourceWorldMatrix);
            }
            SolumVfxDispatchResult result = presenter.dispatch(frame, request,currentDelta);
            recordNativeMaterialAssignments(presenter,result);
            status = presenter.status(); return result;
        }
        @Override public void deactivate(String reason) {
            current(); presenter.deactivate(reason);
            sourceControlStarted = false; sourceControlEmitting = false;
        }
        @Override public void close() {
            requireResourceThread(); if (closed) return;
            presenter.release(); closed=true;
            lifecycleOwner = null;
            sourceComponent = null;
            heroComponents.remove(this); componentUploadBytes -= uploadBytes;
        }
    }

    private void requireResourceThread() {
        if (Thread.currentThread()!=resourceThread) throw new IllegalStateException("vfx_component_wrong_thread");
    }

    long birthProgramsExecuted() {
        long count=hero==null?0:hero.birthProgramsExecuted();
        for (HeroComponentResources component : heroComponents) count += component.presenter.birthProgramsExecuted();
        return count;
    }
    private final SolumRainPathBuffer rainPaths = new SolumRainPathBuffer();
    private final SolumRainPathBuffer snowPaths = new SolumRainPathBuffer();
    private final SolumDustPathBuffer dustPaths = new SolumDustPathBuffer();
    private final SolumRainParticlePool rainParticles = new SolumRainParticlePool();
    private final SolumSnowParticlePool snowParticles = new SolumSnowParticlePool();
    private final SolumDustParticlePool dustParticles = new SolumDustParticlePool();
    private final SolumWeatherCameraMotion cameraMotion = new SolumWeatherCameraMotion();
    private final Presenter rain = new Presenter("Rain", 21.0f);
    private final Presenter snow = new Presenter("Snow", 101.0f);
    private final Presenter dust = new Presenter("Dust", 61.0f);
    private final ByteBuffer[] uploadBytes = new ByteBuffer[UPLOAD_RING_SIZE];
    private final FloatBuffer[] uploadFloats = new FloatBuffer[UPLOAD_RING_SIZE];
    private final boolean[] uploadBusy = new boolean[UPLOAD_RING_SIZE];
    private final Fence[] uploadFences = new Fence[UPLOAD_RING_SIZE];
    private final TextureSampler sampler = new TextureSampler(
        TextureSampler.MinFilter.LINEAR_MIPMAP_LINEAR,
        TextureSampler.MagFilter.LINEAR,
        TextureSampler.WrapMode.CLAMP_TO_EDGE);

    private SolumVfxFrameContext frame;
    private String status = "CREATED";
    private int nextUploadRing;
    private long uploadSubmissions;
    private long uploadFenceReleases;
    private long uploadFenceQueries;
    private long uploadBackpressureFrames;
    private long uploadFenceErrors;
    private long visibilityStateWrites;
    private long visibilityStateSkips;
    private long materialParameterWrites;
    private long materialParameterSkips;
    private long geometryRangeWrites;
    private long geometryRangeSkips;
    private long boundsWrites;
    private long boundsSkips;
    private boolean released;
    private final java.util.ArrayList<SolumFilamentVfxComponentTree> importedComponentTrees=new java.util.ArrayList<>();

    /** Source SCS resources share this backend's Engine/Scene and release owner.
     * Particle/component activation remains a separate canonical runtime gate. */
    public SolumFilamentVfxComponentTree createImportedComponentTree(String instanceId,
            org.json.JSONObject admittedPlan,float[] currentSpawnTransform) throws Exception {
        requireResourceThread();
        if(released || importedComponentTrees.size()>=64)throw new IllegalStateException("vfx_source_component_owner_unavailable_or_budget");
        SolumFilamentVfxComponentTree tree=new SolumFilamentVfxComponentTree(engine,scene,instanceId,admittedPlan,currentSpawnTransform);
        importedComponentTrees.add(tree);return tree;
    }

    boolean ownsImportedComponentTree(SolumFilamentVfxComponentTree tree) {
        requireResourceThread(); requireLive();
        for(SolumFilamentVfxComponentTree owned:importedComponentTrees) if(owned==tree)return true;
        return false;
    }

    public SolumFilamentVfxBackend(AssetManager assets, Engine engine, Scene scene) {
        if (assets == null || engine == null || scene == null) {
            throw new IllegalArgumentException("filament_vfx_backend_dependencies_missing");
        }
        this.engine = engine;
        this.scene = scene;
        this.assets = assets;
        int floatCapacity = MAX_VERTICES * Math.max(
            SolumRainParticlePool.FLOATS_PER_VERTEX,
            SolumSnowParticlePool.FLOATS_PER_VERTEX);
        for (int index = 0; index < UPLOAD_RING_SIZE; index++) {
            uploadBytes[index] = ByteBuffer.allocateDirect(floatCapacity * 4)
                .order(ByteOrder.nativeOrder());
            uploadFloats[index] = uploadBytes[index].asFloatBuffer();
        }
    }

    @Override
    public String getName() { return BACKEND_ID; }

    @Override
    public String diagnosticStatus() { return status; }

    @Override public int uploadRingCapacity() { return UPLOAD_RING_SIZE; }

    @Override
    public int uploadRingsBusy() {
        synchronized (uploadBusy) {
            int busy = 0;
            for (boolean value : uploadBusy) if (value) busy++;
            return busy;
        }
    }

    @Override public long uploadSubmissions() { return uploadSubmissions; }
    @Override public long uploadFenceReleases() { return uploadFenceReleases; }
    @Override public long uploadFenceQueries() { return uploadFenceQueries; }
    @Override public long uploadBackpressureFrames() { return uploadBackpressureFrames; }
    @Override public long uploadFenceErrors() { return uploadFenceErrors; }
    @Override public long visibilityStateWrites() { return visibilityStateWrites; }
    @Override public long visibilityStateSkips() { return visibilityStateSkips; }
    @Override public long materialParameterWrites() { return materialParameterWrites; }
    @Override public long materialParameterSkips() { return materialParameterSkips; }
    @Override public long geometryRangeWrites() { return geometryRangeWrites; }
    @Override public long geometryRangeSkips() { return geometryRangeSkips; }
    @Override public long boundsWrites() { return boundsWrites; }
    @Override public long boundsSkips() { return boundsSkips; }

    @Override
    public boolean supports(SolumVfxContract.SystemDefinition definition) throws Exception {
        requireLive();
        if (definition == null
                || !BACKEND_ID.equals(definition.backendId)
                || !definition.isDispatchable()) {
            return false;
        }
        Presenter presenter = presenter(definition.id);
        if (presenter == null) return false;
        ensureResources(definition, presenter);
        return presenter.renderable != 0;
    }

    @Override
    public void beginFrame(SolumVfxFrameContext context) {
        requireLive();
        if (frame != null) throw new IllegalStateException("filament_vfx_frame_already_open");
        if (context == null || !context.runtimeActive) {
            throw new IllegalArgumentException("filament_vfx_frame_invalid");
        }
        frame = context;
    }

    @Override
    public SolumVfxDispatchResult dispatchParticle(
            SolumVfxContract.SystemDefinition definition,
            SolumVfxParticleRequest request) throws Exception {
        if (frame == null) throw new IllegalStateException("filament_vfx_frame_missing");
        if (request == null || !supports(definition)
                || !definition.id.equals(request.systemId)) {
            return SolumVfxDispatchResult.noVisibleOutput("UNSUPPORTED");
        }
        boolean cameraCut = cameraMotion.advanceWithCameraCut(
            frame, "Dust".equals(request.systemId)
                ? SolumDustPathBuffer.MAX_PATH_EXTENT_M
                : SolumRainPathBuffer.SHARED_MAX_SPAWN_DISTANCE_M);
        if (cameraCut) {
            rainPaths.clear();
            snowPaths.clear();
            dustPaths.clear();
            rainParticles.clear();
            snowParticles.clear();
            dustParticles.clear();
            setVisible(rain, false);
            setVisible(snow, false);
            setVisible(dust, false);
        }
        if ("Rain".equals(request.systemId)) return dispatchRain(request);
        if ("Snow".equals(request.systemId)) return dispatchSnow(request);
        if ("Dust".equals(request.systemId)) return dispatchDust(request);
        return SolumVfxDispatchResult.noVisibleOutput("UNSUPPORTED");
    }

    @Override
    public boolean supportsHero(SolumVfxCompiledRecipe recipe) throws Exception {
        requireLive();
        return legacyHero().supports(recipe);
    }

    @Override
    public SolumVfxDispatchResult dispatchHero(SolumVfxHeroRequest request) throws Exception {
        if (frame == null) throw new IllegalStateException("filament_vfx_frame_missing");
        SolumVfxDispatchResult result = legacyHero().dispatch(frame, request);
        recordNativeMaterialAssignments(hero,result);
        status = hero.status();
        return result;
    }

    private void recordNativeMaterialAssignments(SolumFilamentHeroVfxPresenter presenter,
            SolumVfxDispatchResult result) {
        if(nativeMaterialReceipts && result.hasVisibleDraw()) {
            int assigned=presenter.verifyActiveMaterialAssignments();
            if(assigned<=0)throw new IllegalStateException("vfx_visible_output_native_material_receipt_empty");
            if(nativeMaterialReceiptRecords<32) {
                System.out.println("VFX_NATIVE_MATERIAL_RECEIPT FRAME="+frame.frameId
                    +" VERIFIED_ACTIVE_SLOTS="+assigned
                    +" TRUTH=RENDERABLE_MANAGER_NATIVE_READBACK GPU_EXECUTION=NOT_CERTIFIED");
                nativeMaterialReceiptRecords++;
            }
        }
    }

    @Override
    public boolean supportsSharedEvents(SolumVfxCompiledRecipe recipe) throws Exception {
        requireLive();
        return legacyHero().supportsSharedEvents(recipe);
    }

    @Override
    public SolumVfxDispatchResult dispatchSharedEvents(
            SolumVfxCompiledRecipe recipe, SolumVfxEventChannel.Record[] events,
            int eventCount) throws Exception {
        if (frame == null) throw new IllegalStateException("filament_vfx_frame_missing");
        SolumVfxDispatchResult result =
            legacyHero().dispatchSharedEvents(frame, recipe, events, eventCount);
        status = hero.status();
        return result;
    }

    @Override
    public void deactivateHero(String reason) {
        requireResourceThread();
        if(hero!=null)hero.deactivate(reason);
        for (HeroComponentResources component : heroComponents) component.presenter.deactivate(reason);
        status = hero==null?"HERO_COMPONENTS_INACTIVE":hero.status();
    }

    private SolumVfxDispatchResult dispatchRain(SolumVfxParticleRequest request) {
        long started = System.nanoTime();
        setVisible(snow, false);
        snowPaths.clear();
        snowParticles.clear();
        setVisible(dust, false);
        dustPaths.clear();
        dustParticles.clear();
        int ring = acquireUploadRing();
        if (ring < 0) {
            uploadBackpressureFrames++;
            if (rain.visible && rain.visibleParticles > 0) {
                status = "RAIN_REUSE_LAST_DRAW_UPLOAD_BACKPRESSURE";
                return result(status, 0, 0, 0,
                    rainParticles.getAliveCount(), rain.visibleParticles,
                    Math.max(0, rainParticles.getAliveCount() - rain.visibleParticles), 0,
                    0L, 1, started);
            }
            setVisible(rain, false);
            status = "RAIN_UPLOAD_BACKPRESSURE_NO_SUBMITTED_DRAW";
            return result(status, 0, 0, 0,
                rainParticles.getAliveCount(), 0, rainParticles.getAliveCount(),
                0, 0L, 0, started);
        }
        rainPaths.advance(frame, request);
        rainParticles.advance(frame, request, rainPaths, cameraMotion);
        FloatBuffer vertices = uploadFloats[ring];
        int visible = rainParticles.writeVertices(vertices);
        if (visible == 0) {
            releaseUploadRing(ring);
            setVisible(rain, false);
            status = rainParticles.getStatus() + "_NO_VISIBLE_DRAW";
            return result(status, rainParticles.getSourceAttemptedThisFrame(),
                rainParticles.getAcceptedLimit(), rainParticles.getSpawnedThisFrame(),
                rainParticles.getAliveCount(), 0, rainParticles.getCulledThisFrame(),
                rainParticles.getDroppedThisFrame(), 0L, 0, started);
        }
        setAmbientFogColor(
            rain, frame.ambientFogR, frame.ambientFogG, frame.ambientFogB);
        upload(rain, vertices, visible, ring);
        status = "RAIN_VISIBLE_ONE_POOLED_DRAW";
        return result(status, rainParticles.getSourceAttemptedThisFrame(),
            rainParticles.getAcceptedLimit(), rainParticles.getSpawnedThisFrame(),
            rainParticles.getAliveCount(), visible, rainParticles.getCulledThisFrame(),
            rainParticles.getDroppedThisFrame(), rainParticles.getUploadBytes(), 1, started);
    }

    private SolumVfxDispatchResult dispatchSnow(SolumVfxParticleRequest request) {
        long started = System.nanoTime();
        setVisible(rain, false);
        rainPaths.clear();
        rainParticles.clear();
        setVisible(dust, false);
        dustPaths.clear();
        dustParticles.clear();
        int ring = acquireUploadRing();
        if (ring < 0) {
            uploadBackpressureFrames++;
            if (snow.visible && snow.visibleParticles > 0) {
                status = "SNOW_REUSE_LAST_DRAW_UPLOAD_BACKPRESSURE";
                return result(status, 0, 0, 0,
                    snowParticles.getAliveCount(), snow.visibleParticles,
                    Math.max(0, snowParticles.getAliveCount() - snow.visibleParticles), 0,
                    0L, 1, started);
            }
            setVisible(snow, false);
            status = "SNOW_UPLOAD_BACKPRESSURE_NO_SUBMITTED_DRAW";
            return result(status, 0, 0, 0,
                snowParticles.getAliveCount(), 0, snowParticles.getAliveCount(),
                0, 0L, 0, started);
        }
        snowPaths.advance(frame, request);
        snowParticles.advance(frame, request, snowPaths, cameraMotion);
        FloatBuffer vertices = uploadFloats[ring];
        int visible = snowParticles.writeVertices(vertices, cameraMotion, request.windIntensity);
        if (visible == 0) {
            releaseUploadRing(ring);
            setVisible(snow, false);
            status = snowParticles.getStatus() + "_NO_VISIBLE_DRAW";
            return result(status, snowParticles.getSourceAttemptedThisFrame(),
                snowParticles.getAcceptedLimit(), snowParticles.getSpawnedThisFrame(),
                snowParticles.getAliveCount(), 0, snowParticles.getCulledThisFrame(),
                snowParticles.getDroppedThisFrame(), 0L, 0, started);
        }
        upload(snow, vertices, visible, ring);
        status = "SNOW_VISIBLE_ONE_POOLED_DRAW";
        return result(status, snowParticles.getSourceAttemptedThisFrame(),
            snowParticles.getAcceptedLimit(), snowParticles.getSpawnedThisFrame(),
            snowParticles.getAliveCount(), visible, snowParticles.getCulledThisFrame(),
            snowParticles.getDroppedThisFrame(), snowParticles.getUploadBytes(), 1, started);
    }

    private SolumVfxDispatchResult dispatchDust(SolumVfxParticleRequest request) {
        long started = System.nanoTime();
        setVisible(rain, false);
        setVisible(snow, false);
        rainPaths.clear();
        snowPaths.clear();
        rainParticles.clear();
        snowParticles.clear();
        int ring = acquireUploadRing();
        if (ring < 0) {
            uploadBackpressureFrames++;
            if (dust.visible && dust.visibleParticles > 0) {
                status = "DUST_REUSE_LAST_DRAW_UPLOAD_BACKPRESSURE";
                return result(status, 0, 0, 0,
                    dustParticles.getAliveCount(), dust.visibleParticles,
                    Math.max(0, dustParticles.getAliveCount() - dust.visibleParticles), 0,
                    0L, 1, started);
            }
            setVisible(dust, false);
            status = "DUST_UPLOAD_BACKPRESSURE_NO_SUBMITTED_DRAW";
            return result(status, 0, 0, 0,
                dustParticles.getAliveCount(), 0, dustParticles.getAliveCount(),
                0, 0L, 0, started);
        }
        dustPaths.advance(frame, request);
        dustParticles.advance(frame, request, dustPaths, cameraMotion);
        FloatBuffer vertices = uploadFloats[ring];
        int visible = dustParticles.writeVertices(vertices);
        if (visible == 0) {
            releaseUploadRing(ring);
            setVisible(dust, false);
            status = dustParticles.getStatus() + "_NO_VISIBLE_DRAW";
            return result(status, dustParticles.getSourceAttemptedThisFrame(),
                dustParticles.getAcceptedLimit(), dustParticles.getSpawnedThisFrame(),
                dustParticles.getAliveCount(), 0, dustParticles.getCulledThisFrame(),
                dustParticles.getDroppedThisFrame(), 0L, 0, started);
        }
        setAmbientFogColor(
            dust, frame.ambientFogR, frame.ambientFogG, frame.ambientFogB);
        upload(dust, vertices, visible, ring);
        status = "DUST_VISIBLE_ONE_POOLED_CARD_SPOT_DRAW";
        return result(status, dustParticles.getSourceAttemptedThisFrame(),
            dustParticles.getAcceptedLimit(), dustParticles.getSpawnedThisFrame(),
            dustParticles.getAliveCount(), visible, dustParticles.getCulledThisFrame(),
            dustParticles.getDroppedThisFrame(), dustParticles.getUploadBytes(), 1, started);
    }

    private SolumVfxDispatchResult result(
            String resultStatus, int attempted, int accepted, int spawned, int alive,
            int visible, int culled, int dropped, long bytes, int draws, long started) {
        return new SolumVfxDispatchResult(
            resultStatus, attempted, accepted, spawned, alive, visible, culled, dropped,
            bytes, draws, System.nanoTime() - started, alive > 0);
    }

    private void upload(Presenter presenter, FloatBuffer vertices, int visible, int ring) {
        RenderableManager manager = engine.getRenderableManager();
        setGeometryRange(manager, presenter, visible * 6);
        setBoundsCenter(
            manager, presenter, frame.cameraX, frame.cameraY, frame.cameraZ);
        presenter.visibleParticles = visible;
        boolean uploadSubmitted = false;
        try {
            presenter.vertices.setBufferAt(
                engine, 0, vertices, 0, vertices.remaining());
            uploadSubmitted = true;
            Fence fence = engine.createFence();
            if (fence == null) {
                throw new IllegalStateException("vfx_upload_fence_create_failed");
            }
            synchronized (uploadBusy) {
                uploadFences[ring] = fence;
                uploadSubmissions++;
            }
        } catch (Throwable error) {
            if (!uploadSubmitted) releaseUploadRing(ring);
            setVisible(presenter, false);
            throw error;
        }
        setVisible(presenter, true);
    }

    @Override
    public void endFrame() {
        if (frame == null) throw new IllegalStateException("filament_vfx_frame_missing");
        frame = null;
    }

    @Override
    public void abortFrame(String reason) {
        frame = null;
        setVisible(rain, false);
        setVisible(snow, false);
        setVisible(dust, false);
        if(hero!=null)hero.deactivate("ABORT_" + safe(reason));
        status = "ABORTED_" + safe(reason);
    }

    @Override
    public void deactivate(String reason) {
        requireResourceThread();
        frame = null;
        rainPaths.clear();
        snowPaths.clear();
        dustPaths.clear();
        rainParticles.clear();
        snowParticles.clear();
        dustParticles.clear();
        cameraMotion.clear();
        setVisible(rain, false);
        setVisible(snow, false);
        setVisible(dust, false);
        if(hero!=null)hero.deactivate(reason);
        for (HeroComponentResources component : heroComponents) component.presenter.deactivate(reason);
        status = "INACTIVE_" + safe(reason);
    }

    @Override
    public void release() {
        requireResourceThread();
        if (released) return;
        for (int i=heroComponents.size()-1;i>=0;i--) heroComponents.get(i).close();
        // Keep the resource handles retryable if a native close fails.
        for(int i=importedComponentTrees.size()-1;i>=0;i--)importedComponentTrees.get(i).close();
        importedComponentTrees.clear();
        released = true;
        deactivate("RELEASE");
        releaseUploadFences();
        releaseResources(rain);
        releaseResources(snow);
        releaseResources(dust);
        if(hero!=null)hero.release();
        for(int i=sharedTextures.size()-1;i>=0;i--)engine.destroyTexture(sharedTextures.get(i));
        sharedTextures.clear();sharedTextureDescriptors.clear();
        status = "RELEASED";
    }

    public String getStatus() { return status; }

    private void ensureResources(
            SolumVfxContract.SystemDefinition definition,
            Presenter presenter) throws Exception {
        String proof = definition.artifactProofSha256();
        if (presenter.renderable != 0 && proof.equals(presenter.proof)) return;
        status = presenter.systemId.toUpperCase() + "_RESOURCES_INITIALIZING";
        releaseResources(presenter);
        byte[] materialBytes = definition.copySingleVerifiedArtifactByRole(
            SolumVfxPackagedArtifactResolver.FILAMENT_MATERIAL);
        byte[] atlasBytes = presenter == dust
            ? definition.copyVerifiedArtifact("env/p63/vfx/dust/Dust_Alpha.png")
            : definition.copySingleVerifiedArtifactByRole(
                SolumVfxPackagedArtifactResolver.TEXTURE_ATLAS);
        byte[] secondaryAtlasBytes = presenter == dust
            ? definition.copyVerifiedArtifact("env/p63/vfx/dust/RainSnow_Sheet.png")
            : null;
        if (materialBytes == null || atlasBytes == null
                || (presenter == dust && secondaryAtlasBytes == null)) {
            throw new IllegalArgumentException(
                presenter.systemId.toLowerCase() + "_verified_resources_missing");
        }
        try {
            ByteBuffer payload = direct(materialBytes);
            status = presenter.systemId.toUpperCase() + "_MATERIAL_BUILD";
            presenter.material = new Material.Builder()
                .payload(payload, payload.remaining()).build(engine);
            status = presenter.systemId.toUpperCase() + "_MATERIAL_INSTANCE";
            presenter.instance = presenter.material.createInstance();
            status = presenter.systemId.toUpperCase() + "_ATLAS_UPLOAD";
            presenter.atlas = uploadAtlas(
                atlasBytes,
                presenter.systemId,
                presenter == dust ? 512 : 64,
                presenter == dust ? 512 : 128,
                TextureSemantic.LINEAR_MASK);
            status = presenter.systemId.toUpperCase() + "_MATERIAL_BIND";
            if (presenter == dust) {
                presenter.secondaryAtlas = uploadAtlas(
                    secondaryAtlasBytes,
                    "DustSpot",
                    64,
                    128,
                    TextureSemantic.LINEAR_MASK);
                presenter.instance.setParameter("dustCardSheet", presenter.atlas, sampler);
                presenter.instance.setParameter(
                    "dustSpotSheet", presenter.secondaryAtlas, sampler);
            } else {
                presenter.instance.setParameter("rainSnowAtlas", presenter.atlas, sampler);
            }
            if (presenter == rain) {
                presenter.instance.setParameter("rainColor", 1.0f, 1.0f, 1.0f);
                presenter.instance.setParameter("rainAmbientLightIntensity", 0.0f);
                presenter.instance.setParameter("ambientFogColor", 0.0f, 0.0f, 0.0f);
                cacheAmbientFogColor(presenter, 0.0f, 0.0f, 0.0f);
            } else if (presenter == snow) {
                presenter.instance.setParameter("snowColor", 0.9f, 0.9f, 0.9f);
            } else {
                presenter.instance.setParameter("ambientFogColor", 0.0f, 0.0f, 0.0f);
                cacheAmbientFogColor(presenter, 0.0f, 0.0f, 0.0f);
            }
            status = presenter.systemId.toUpperCase() + "_GEOMETRY_BUILD";
            createGeometry(presenter);
            presenter.proof = proof;
            status = presenter.systemId.toUpperCase() + "_RESOURCES_VERIFIED_READY";
        } catch (Throwable error) {
            String failedAt = status;
            releaseResources(presenter);
            throw new IllegalStateException(
                presenter.systemId.toLowerCase() + "_resource_init_failed_at_"
                    + safe(failedAt) + "_" + error.getClass().getSimpleName()
                    + "_" + safe(error.getMessage()),
                error);
        }
    }

    private void createGeometry(Presenter presenter) {
        presenter.bounds.setCenter(0.0f, 0.0f, 0.0f);
        int stride = presenter == snow
            ? SolumSnowParticlePool.BYTES_PER_VERTEX
            : presenter == dust
                ? SolumDustParticlePool.BYTES_PER_VERTEX
                : SolumRainParticlePool.BYTES_PER_VERTEX;
        VertexBuffer.Builder vertexBuilder = new VertexBuffer.Builder()
            .vertexCount(MAX_VERTICES)
            .bufferCount(1)
            .attribute(VertexBuffer.VertexAttribute.POSITION, 0,
                VertexBuffer.AttributeType.FLOAT3, 0, stride)
            .attribute(VertexBuffer.VertexAttribute.UV0, 0,
                VertexBuffer.AttributeType.FLOAT2, 12, stride);
        if (presenter == dust) {
            vertexBuilder.attribute(VertexBuffer.VertexAttribute.COLOR, 0,
                VertexBuffer.AttributeType.FLOAT4, 20, stride);
        } else {
            vertexBuilder.attribute(VertexBuffer.VertexAttribute.UV1, 0,
                VertexBuffer.AttributeType.FLOAT2, 20, stride);
        }
        if (presenter == snow) {
            vertexBuilder.attribute(VertexBuffer.VertexAttribute.TANGENTS, 0,
                VertexBuffer.AttributeType.FLOAT4, 28, stride);
        }
        presenter.vertices = vertexBuilder.build(engine);
        ShortBuffer indices = ByteBuffer.allocateDirect(MAX_INDICES * 2)
            .order(ByteOrder.nativeOrder()).asShortBuffer();
        for (int particle = 0; particle < MAX_PARTICLES; particle++) {
            int base = particle * 4;
            indices.put((short)base).put((short)(base + 1)).put((short)(base + 2));
            indices.put((short)(base + 2)).put((short)(base + 3)).put((short)base);
        }
        indices.flip();
        presenter.indices = new IndexBuffer.Builder()
            .indexCount(MAX_INDICES)
            .bufferType(IndexBuffer.Builder.IndexType.USHORT)
            .build(engine);
        presenter.indices.setBuffer(engine, indices);
        presenter.entity = EntityManager.get().create();
        new RenderableManager.Builder(1)
            .geometry(0, RenderableManager.PrimitiveType.TRIANGLES,
                presenter.vertices, presenter.indices, 0, 0)
            .material(0, presenter.instance)
            .boundingBox(presenter.bounds)
            .layerMask(0x00, 0x00)
            .priority(6)
            .blendOrder(0, 6)
            .culling(true)
            .castShadows(false)
            .receiveShadows(false)
            .fog(false)
            .build(engine, presenter.entity);
        scene.addEntity(presenter.entity);
        presenter.renderable = engine.getRenderableManager().getInstance(presenter.entity);
        if (presenter.renderable == 0) {
            throw new IllegalStateException(
                presenter.systemId.toLowerCase() + "_renderable_instance_missing");
        }
        presenter.geometryRangeCached = true;
        presenter.geometryIndexCount = 0;
        presenter.boundsCenterCached = true;
        presenter.boundsCenterXBits = Float.floatToIntBits(0.0f);
        presenter.boundsCenterYBits = Float.floatToIntBits(0.0f);
        presenter.boundsCenterZBits = Float.floatToIntBits(0.0f);
    }

    private Texture uploadAtlas(
            byte[] encoded,
            String systemId,
            int expectedWidth,
            int expectedHeight,
            TextureSemantic semantic) {
        Bitmap bitmap = SolumVfxHeroResources.decodeTextureBitmap(encoded, systemId);
        if (bitmap == null) {
            throw new IllegalArgumentException(systemId.toLowerCase() + "_atlas_decode_failed");
        }
        try {
            if (bitmap.getWidth() != expectedWidth || bitmap.getHeight() != expectedHeight) {
                throw new IllegalArgumentException(
                    systemId.toLowerCase() + "_atlas_dimensions_mismatch");
            }
            int[] pixels = new int[expectedWidth * expectedHeight];
            bitmap.getPixels(
                pixels, 0, expectedWidth, 0, 0, expectedWidth, expectedHeight);
            ByteBuffer rgba = ByteBuffer.allocateDirect(expectedWidth * expectedHeight * 4)
                .order(ByteOrder.nativeOrder());
            for (int argb : pixels) {
                rgba.put((byte)((argb >> 16) & 0xff));
                rgba.put((byte)((argb >> 8) & 0xff));
                rgba.put((byte)(argb & 0xff));
                rgba.put((byte)((argb >>> 24) & 0xff));
            }
            rgba.flip();
            Texture.InternalFormat format = semantic == TextureSemantic.SRGB_COLOR
                ? Texture.InternalFormat.SRGB8_A8
                : Texture.InternalFormat.RGBA8;
            boolean mipmapped = Texture.isTextureFormatMipmappable(engine, format);
            int levels = mipmapped
                ? 1 + (int)Math.floor(Math.log(Math.max(expectedWidth, expectedHeight))
                    / Math.log(2.0))
                : 1;
            Texture.Builder builder = new Texture.Builder()
                .width(expectedWidth).height(expectedHeight).levels(levels)
                .sampler(Texture.Sampler.SAMPLER_2D).format(format);
            if (mipmapped) {
                builder.usage(Texture.Usage.SAMPLEABLE | Texture.Usage.UPLOADABLE
                    | Texture.Usage.GEN_MIPMAPPABLE);
            }
            Texture texture = builder.build(engine);
            texture.setImage(engine, 0, new Texture.PixelBufferDescriptor(
                rgba, Texture.Format.RGBA, Texture.Type.UBYTE, 1));
            if (mipmapped) texture.generateMipmaps(engine);
            return texture;
        } finally {
            bitmap.recycle();
        }
    }

    private int acquireUploadRing() {
        synchronized (uploadBusy) {
            refreshCompletedUploadRingsLocked();
            for (int attempt = 0; attempt < UPLOAD_RING_SIZE; attempt++) {
                int index = (nextUploadRing + attempt) % UPLOAD_RING_SIZE;
                if (!uploadBusy[index]) {
                    uploadBusy[index] = true;
                    nextUploadRing = (index + 1) % UPLOAD_RING_SIZE;
                    return index;
                }
            }
        }
        return -1;
    }

    private void releaseUploadRing(int index) {
        if (index < 0 || index >= UPLOAD_RING_SIZE) return;
        synchronized (uploadBusy) {
            if (uploadFences[index] != null) return;
            uploadBusy[index] = false;
        }
    }

    private void refreshCompletedUploadRingsLocked() {
        for (int index = 0; index < UPLOAD_RING_SIZE; index++) {
            Fence fence = uploadFences[index];
            if (!uploadBusy[index] || fence == null) continue;
            uploadFenceQueries++;
            Fence.FenceStatus fenceStatus;
            try {
                // timeout=0 is the pinned Filament non-blocking fence-state query. The previous
                // accepted render has already flushed work, so this path never stalls the UI.
                fenceStatus = fence.wait(Fence.Mode.DONT_FLUSH, 0L);
            } catch (Throwable error) {
                uploadFenceErrors++;
                throw new IllegalStateException(
                    "vfx_upload_fence_query_failed_ring_" + index, error);
            }
            if (fenceStatus == Fence.FenceStatus.ERROR) {
                uploadFenceErrors++;
                throw new IllegalStateException(
                    "vfx_upload_fence_error_ring_" + index);
            }
            if (fenceStatus != Fence.FenceStatus.CONDITION_SATISFIED) continue;
            engine.destroyFence(fence);
            uploadFences[index] = null;
            uploadBusy[index] = false;
            uploadFenceReleases++;
        }
    }

    private void releaseUploadFences() {
        synchronized (uploadBusy) {
            for (int index = 0; index < UPLOAD_RING_SIZE; index++) {
                Fence fence = uploadFences[index];
                if (fence != null) {
                    try { engine.destroyFence(fence); } catch (Throwable ignored) { }
                    uploadFences[index] = null;
                }
                uploadBusy[index] = false;
            }
        }
    }

    private Presenter presenter(String systemId) {
        if ("Rain".equals(systemId)) return rain;
        if ("Snow".equals(systemId)) return snow;
        if ("Dust".equals(systemId)) return dust;
        return null;
    }

    private void setVisible(Presenter presenter, boolean visible) {
        if (presenter.renderable == 0) return;
        if (presenter.visible == visible) {
            visibilityStateSkips++;
            if (!visible) presenter.visibleParticles = 0;
            return;
        }
        engine.getRenderableManager().setLayerMask(
            presenter.renderable, 0xff, visible ? 0x01 : 0x00);
        visibilityStateWrites++;
        presenter.visible = visible;
        if (!visible) presenter.visibleParticles = 0;
    }

    private void setAmbientFogColor(
            Presenter presenter, float red, float green, float blue) {
        int redBits = Float.floatToIntBits(red);
        int greenBits = Float.floatToIntBits(green);
        int blueBits = Float.floatToIntBits(blue);
        if (presenter.ambientFogCached
                && presenter.ambientFogRBits == redBits
                && presenter.ambientFogGBits == greenBits
                && presenter.ambientFogBBits == blueBits) {
            materialParameterSkips++;
            return;
        }
        presenter.instance.setParameter("ambientFogColor", red, green, blue);
        materialParameterWrites++;
        cacheAmbientFogColor(presenter, red, green, blue);
    }

    private static void cacheAmbientFogColor(
            Presenter presenter, float red, float green, float blue) {
        presenter.ambientFogCached = true;
        presenter.ambientFogRBits = Float.floatToIntBits(red);
        presenter.ambientFogGBits = Float.floatToIntBits(green);
        presenter.ambientFogBBits = Float.floatToIntBits(blue);
    }

    private void setGeometryRange(
            RenderableManager manager, Presenter presenter, int indexCount) {
        if (presenter.geometryRangeCached
                && presenter.geometryIndexCount == indexCount) {
            geometryRangeSkips++;
            return;
        }
        manager.setGeometryAt(
            presenter.renderable, 0, RenderableManager.PrimitiveType.TRIANGLES,
            presenter.vertices, presenter.indices, 0, indexCount);
        geometryRangeWrites++;
        presenter.geometryRangeCached = true;
        presenter.geometryIndexCount = indexCount;
    }

    private void setBoundsCenter(
            RenderableManager manager, Presenter presenter,
            float centerX, float centerY, float centerZ) {
        int centerXBits = Float.floatToIntBits(centerX);
        int centerYBits = Float.floatToIntBits(centerY);
        int centerZBits = Float.floatToIntBits(centerZ);
        if (presenter.boundsCenterCached
                && presenter.boundsCenterXBits == centerXBits
                && presenter.boundsCenterYBits == centerYBits
                && presenter.boundsCenterZBits == centerZBits) {
            boundsSkips++;
            return;
        }
        presenter.bounds.setCenter(centerX, centerY, centerZ);
        manager.setAxisAlignedBoundingBox(presenter.renderable, presenter.bounds);
        boundsWrites++;
        presenter.boundsCenterCached = true;
        presenter.boundsCenterXBits = centerXBits;
        presenter.boundsCenterYBits = centerYBits;
        presenter.boundsCenterZBits = centerZBits;
    }

    private void releaseResources(Presenter presenter) {
        try { if (presenter.entity != 0) scene.removeEntity(presenter.entity); }
        catch (Throwable ignored) { }
        try {
            if (presenter.entity != 0) engine.getRenderableManager().destroy(presenter.entity);
        } catch (Throwable ignored) { }
        if (presenter.instance != null) {
            try { engine.destroyMaterialInstance(presenter.instance); } catch (Throwable ignored) { }
            presenter.instance = null;
        }
        if (presenter.material != null) {
            try { engine.destroyMaterial(presenter.material); } catch (Throwable ignored) { }
            presenter.material = null;
        }
        if (presenter.vertices != null) {
            try { engine.destroyVertexBuffer(presenter.vertices); } catch (Throwable ignored) { }
            presenter.vertices = null;
        }
        if (presenter.indices != null) {
            try { engine.destroyIndexBuffer(presenter.indices); } catch (Throwable ignored) { }
            presenter.indices = null;
        }
        if (presenter.atlas != null) {
            try { engine.destroyTexture(presenter.atlas); } catch (Throwable ignored) { }
            presenter.atlas = null;
        }
        if (presenter.secondaryAtlas != null) {
            try { engine.destroyTexture(presenter.secondaryAtlas); } catch (Throwable ignored) { }
            presenter.secondaryAtlas = null;
        }
        if (presenter.entity != 0) {
            try { EntityManager.get().destroy(presenter.entity); } catch (Throwable ignored) { }
            presenter.entity = 0;
        }
        presenter.renderable = 0;
        presenter.visible = false;
        presenter.visibleParticles = 0;
        presenter.ambientFogCached = false;
        presenter.geometryRangeCached = false;
        presenter.boundsCenterCached = false;
        presenter.proof = "";
    }

    private void requireLive() {
        if (released) throw new IllegalStateException("filament_vfx_backend_released");
    }

    private static ByteBuffer direct(byte[] bytes) {
        ByteBuffer result = ByteBuffer.allocateDirect(bytes.length)
            .order(ByteOrder.nativeOrder());
        result.put(bytes).flip();
        return result;
    }

    private static String safe(String value) {
        if (value == null || value.trim().isEmpty()) return "UNKNOWN";
        return value.trim().replace(' ', '_');
    }
}
