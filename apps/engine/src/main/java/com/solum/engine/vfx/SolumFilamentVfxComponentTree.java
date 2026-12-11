package com.solum.engine.vfx;

import com.google.android.filament.Engine;
import com.google.android.filament.EntityManager;
import com.google.android.filament.Scene;
import com.google.android.filament.TransformManager;
import com.google.android.filament.VertexBuffer;
import com.google.android.filament.IndexBuffer;
import com.google.android.filament.MaterialInstance;
import com.google.android.filament.RenderableManager;
import com.google.android.filament.Box;
import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import java.nio.FloatBuffer;
import java.nio.ShortBuffer;
import org.json.JSONArray;
import org.json.JSONObject;

/** One imported Actor's source SCS transform resources, owned by the existing
 * Filament backend. This is NOT a particle executor or an Actor/event VM.
 * Source spawn/event/world owner supplies the current root transform. Render
 * owners must use these component entities/poses, not fabricate parallel poses.
 * Only the matrix-equivalent, no-socket/no-absolute/no-inherited-parent scope
 * is admitted. Nonuniform parent composition requires UE FTransform handling.
 */
public final class SolumFilamentVfxComponentTree implements AutoCloseable {
    private final Engine engine;
    private final Scene scene;
    private final TransformManager transforms;
    private final Thread thread=Thread.currentThread();
    private final String owner;
    private final String sourceOwner;
    private final String[] nodes,names,guids;
    private final SourceComponent[] components;
    private final int[] entities,instances,parents;
    private final float[][] locals;
    private boolean closed;

    public SolumFilamentVfxComponentTree(Engine engine,Scene scene,String owner,
            JSONObject plan,float[] currentSpawnTransform) throws Exception {
        if(engine==null || scene==null || owner==null || owner.isEmpty())
            throw new IllegalArgumentException("vfx_scs_current_owner_missing");
        this.engine=engine;this.scene=scene;this.owner=owner;transforms=engine.getTransformManager();
        JSONObject source=plan.getJSONObject("source"),construction=plan.getJSONObject("construction");
        sourceOwner=source.getString("package");
        if(!"solum.vfx-blueprint-actor-plan/v1".equals(plan.getString("schema"))
                || !"BINDING_IR_ONLY".equals(plan.getString("status"))
                || !source.getString("engine").startsWith("5.1.1-23901901")
                || !source.getString("sha256").matches("[0-9a-f]{64}")
                || !"VERIFIED_TOPOLOGY_ONLY".equals(construction.getString("status"))
                || construction.getJSONArray("roots").length()!=1)
            throw new IllegalArgumentException("vfx_scs_source_scope_not_admitted");
        JSONArray order=construction.getJSONArray("registration_order"),components=plan.getJSONArray("components");
        int count=order.length();
        if(count==0 || count>64 || components.length()!=count)
            throw new IllegalArgumentException("vfx_scs_component_budget_or_closure_invalid");
        nodes=new String[count];names=new String[count];guids=new String[count];
        this.components=new SourceComponent[count];
        entities=new int[count];instances=new int[count];parents=new int[count];locals=new float[count][];
        java.util.HashMap<String,JSONObject> rows=new java.util.HashMap<>();
        for(int i=0;i<count;i++) {
            JSONObject row=components.getJSONObject(i);
            if(rows.put(row.getString("node"),row)!=null)throw new IllegalArgumentException("vfx_scs_node_duplicate");
        }
        for(int i=0;i<count;i++) {
            nodes[i]=order.getString(i);JSONObject row=rows.get(nodes[i]);
            if(row==null)throw new IllegalArgumentException("vfx_scs_original_node_unbound");
            names[i]=row.getString("member_name");guids[i]=row.getString("member_guid").replace("-","");
            if(names[i].isEmpty() || !guids[i].matches("[0-9a-fA-F]{32}")
                    || guids[i].matches("0{32}"))
                throw new IllegalArgumentException("vfx_scs_source_member_identity_invalid");
            for(int j=0;j<i;j++)if(nodes[j].equals(nodes[i]) || names[j].equals(names[i]) || guids[j].equalsIgnoreCase(guids[i]))
                throw new IllegalArgumentException("vfx_scs_source_identity_duplicate");
            JSONObject pose=row.getJSONObject("relative_pose");
            String nativeClass=row.getString("native_class");
            if(!nativeClass.endsWith("."+row.getString("class")))throw new IllegalArgumentException("vfx_scs_source_class_mismatch");
            JSONObject properties=row.optJSONObject("properties");
            JSONObject asset=properties==null?null:properties.optJSONObject("Asset");
            this.components[i]=new SourceComponent(i,nativeClass,row.optJSONObject("decal_volume"),
                asset==null?"":asset.optString("object",""));
            if(!"VERIFIED_SOURCE_RELATIVE_ONLY".equals(pose.getString("status"))
                    || !"bd14f12b6ec2153ef168a4ae958be8f68d3cd68b".equals(pose.getString("source_revision")))
                throw new IllegalArgumentException("vfx_scs_source_pose_unverified");
            JSONArray matrix=pose.getJSONArray("renderer_column_major");
            if(matrix.length()!=16)throw new IllegalArgumentException("vfx_scs_source_matrix_missing");
            locals[i]=new float[16];for(int k=0;k<16;k++)locals[i][k]=(float)matrix.getDouble(k);
            validateMatrix(locals[i],false);
            parents[i]=-1;
            String parent=row.isNull("parent_node")?null:row.getString("parent_node");
            if(parent!=null) {
                for(int j=0;j<i;j++)if(parent.equals(nodes[j]))parents[i]=j;
                if(parents[i]<0)throw new IllegalArgumentException("vfx_scs_parent_not_registered_before_child");
                validateMatrix(locals[parents[i]],true);
            } else if(i!=0 || !nodes[i].equals(construction.getJSONArray("roots").getString(0)))
                throw new IllegalArgumentException("vfx_scs_root_identity_mismatch");
            String socket=row.isNull("attach_socket")?"":row.getString("attach_socket");
            if(!socket.isEmpty() && !"None".equals(socket))throw new IllegalArgumentException("vfx_scs_socket_current_binding_missing");
        }
        validateMatrix(currentSpawnTransform,true);
        // UE SCS root uses actual spawn RootTransform, not the template's relative pose.
        locals[0]=currentSpawnTransform.clone();
        try {
            for(int i=0;i<count;i++) {
                entities[i]=EntityManager.get().create();
                this.components[i].sourceDeltaInput="Niagara.Component."+owner+"."+guids[i]+"."+entities[i]+".DeltaTime";
                instances[i]=transforms.create(entities[i],parents[i]<0?0:instances[parents[i]],locals[i]);
                if(instances[i]==0)throw new IllegalStateException("vfx_scs_native_transform_not_created");
                scene.addEntity(entities[i]);
            }
        } catch(Throwable failure) {
            try {close();}catch(Throwable cleanup){failure.addSuppressed(cleanup);}
            throw failure;
        }
    }

    private static void validateMatrix(float[] m,boolean uniform) {
        if(m==null || m.length!=16)throw new IllegalArgumentException("vfx_scs_matrix_missing");
        for(float x:m)if(!Float.isFinite(x))throw new IllegalArgumentException("vfx_scs_matrix_nonfinite");
        if(m[3]!=0 || m[7]!=0 || m[11]!=0 || m[15]!=1)
            throw new IllegalArgumentException("vfx_scs_matrix_not_affine");
        float[] lengths=new float[3];
        for(int a=0;a<3;a++) {
            int i=a*4;lengths[a]=(float)Math.sqrt(m[i]*m[i]+m[i+1]*m[i+1]+m[i+2]*m[i+2]);
            if(lengths[a]<1e-6f)throw new IllegalArgumentException("vfx_scs_zero_scale");
            for(int b=0;b<a;b++) {
                int j=b*4;float dot=m[i]*m[j]+m[i+1]*m[j+1]+m[i+2]*m[j+2];
                if(Math.abs(dot)>1e-5f*lengths[a]*lengths[b])throw new IllegalArgumentException("vfx_scs_sheared_basis");
            }
        }
        float determinant=m[0]*(m[5]*m[10]-m[6]*m[9])-m[4]*(m[1]*m[10]-m[2]*m[9])+m[8]*(m[1]*m[6]-m[2]*m[5]);
        if(determinant<=0)throw new IllegalArgumentException("vfx_scs_reflected_source_requires_ftransform_binding");
        if(uniform && (Math.abs(lengths[0]-lengths[1])>1e-5f || Math.abs(lengths[0]-lengths[2])>1e-5f))
            throw new IllegalArgumentException("vfx_scs_nonuniform_parent_requires_ftransform_binding");
    }
    private void requireCurrent() {
        if(Thread.currentThread()!=thread || closed)throw new IllegalStateException("vfx_scs_released_or_wrong_thread");
    }
    private void requireNative(int index) {
        // Instance is a packed manager slot, not a lifetime identity. Removing
        // another Actor can relocate this live component into its vacated slot.
        int current=transforms.getInstance(entities[index]);
        if(!EntityManager.get().isAlive(entities[index]) || current==0)
            throw new IllegalStateException("vfx_scs_native_generation_changed");
        instances[index]=current;
    }
    public int memberEntity(String guid,String name) {
        requireCurrent();String normalized=guid==null?"":guid.replace("-","");
        for(int i=0;i<entities.length;i++)if(guids[i].equalsIgnoreCase(normalized) && names[i].equals(name)) {
            requireNative(i);return entities[i];
        }
        throw new IllegalArgumentException("vfx_scs_foreign_or_unknown_source_member");
    }
    public String sourceOwner() {requireCurrent();return sourceOwner;}
    public SourceComponent member(String guid,String name,String nativeClass) {
        int entity=memberEntity(guid,name);
        for(int i=0;i<entities.length;i++)if(entities[i]==entity) {
            if(!components[i].nativeClass.equals(nativeClass))throw new IllegalArgumentException("vfx_scs_member_class_mismatch");
            return components[i];
        }
        throw new IllegalStateException("vfx_scs_member_generation_lost");
    }
    /** Stable current instance component reference. It is not a selected-path
     * marker: all reads validate its actual native transform/entity lifetime. */
    public final class SourceComponent implements SolumFilamentVfxMaterialScalars.CurrentDecalComponent,
            SolumVfxRuntime.OwnerComponentLifecycleTarget {
        private final int index;
        private final String nativeClass;
        private final String sourceAsset;
        private SolumFilamentVfxMaterialScalars.CurrentDecalSlot decalSlot;
        private final JSONObject volume;
        private VertexBuffer volumeVertices;
        private IndexBuffer volumeIndices;
        private SolumFilamentVfxBackend.HeroComponentResources particleController;
        private SolumVfxRuntime.SourceSystemStep sourceSystem;
        private final SolumVfxRuntime.SourceEmitterStep[] sourceEmitters=new SolumVfxRuntime.SourceEmitterStep[32];
        private int sourceEmitterCount;
        private boolean sourceSpawnUpdatePolicyBound;
        private boolean sourceUpdateOnSpawn;
        private long sourceControllerFrame=-1;
        private float sourceControllerDelta=Float.NaN;
        private String sourceDeltaInput;
        private SourceComponent(int index,String nativeClass,JSONObject volume,String sourceAsset){
            this.index=index;this.nativeClass=nativeClass;this.volume=volume;this.sourceAsset=sourceAsset;
        }
        /** Original saved Niagara asset identity; no diagnostic recipe/name substitution.
         * Returning this identity does NOT claim that its particle stages can execute. */
        public String sourceParticleAsset() {
            nativeEntity();
            if(!"/Script/Niagara.NiagaraComponent".equals(nativeClass)
                    || !sourceAsset.startsWith("/") || sourceAsset.indexOf('.')<1)
                throw new IllegalStateException("vfx_scs_particle_source_asset_missing_or_wrong_class");
            return sourceAsset;
        }
        /** Current getter keeps returning the original SCS component. Its
         * lifecycle delegates to the existing backend resource, never to a
         * diagnostic replacement receiver. No auto-activation occurs here.
         * Controller ownership transfers on success; this tree releases it. */
        public void bindParticleController(SolumFilamentVfxBackend backend,
                SolumFilamentVfxBackend.HeroComponentResources controller,
                SolumVfxRuntime.BoundOwnerExecution currentOwner) {
            String asset=sourceParticleAsset();
            if (particleController!=null || backend==null || controller==null
                    || !backend.ownsImportedComponentTree(SolumFilamentVfxComponentTree.this)
                    || !backend.ownsHeroComponent(controller))
                throw new IllegalArgumentException("vfx_scs_particle_controller_binding_invalid");
            controller.requireSourceAsset(asset);
            controller.bindSourceComponent(this,currentOwner);
            particleController=controller;
        }
        @Override public void requireCurrent(SolumVfxRuntime.BoundOwnerExecution currentOwner) {
            sourceParticleAsset();
            if(particleController==null)
                throw new IllegalStateException("vfx_owner_lifecycle_current_controller_unavailable");
            particleController.requireCurrent(currentOwner);
        }
        @Override public void activate(boolean reset) {
            sourceParticleAsset();
            if(particleController==null)
                throw new IllegalStateException("vfx_owner_lifecycle_current_controller_unavailable");
            particleController.activate(reset);
        }
        @Override public void deactivate() {
            sourceParticleAsset();
            if(particleController==null)
                throw new IllegalStateException("vfx_owner_lifecycle_current_controller_unavailable");
            particleController.deactivate();
        }
        public void readCurrentWorldTransform(float[] destination) {
            if(destination==null || destination.length<16)
                throw new IllegalArgumentException("vfx_scs_world_matrix_destination");
            nativeEntity();transforms.getWorldTransform(instances[index],destination);
        }
        public String sourceDeltaInputId() {sourceParticleAsset();return sourceDeltaInput;}
        /** Original SystemState transaction belongs to this Niagara component,
         * not to the shared recipe or a global System clock. Does not bind the
         * source scheduler/current input publisher by itself. */
        public SolumVfxRuntime.SourceSystemStep bindSourceSystemStage(
                SolumVfxBirthProgram[] orderedStages,SolumVfxRuntime.SourceEmitterStep.CurrentInputs inputs) {
            return bindSourceSystemStage(orderedStages,null,inputs);
        }
        public SolumVfxRuntime.SourceSystemStep bindSourceSystemStage(
                SolumVfxBirthProgram[] orderedStages,SolumVfxBirthProgram[] initialStages,
                SolumVfxRuntime.SourceEmitterStep.CurrentInputs inputs) {
            if(sourceSystem!=null)
                throw new IllegalStateException("vfx_scs_system_controller_already_bound");
            sourceSystem=createSourceSystemStage(orderedStages,initialStages,inputs);
            return sourceSystem;
        }
        private SolumVfxRuntime.SourceSystemStep createSourceSystemStage(
                SolumVfxBirthProgram[] orderedStages,SolumVfxBirthProgram[] initialStages,
                SolumVfxRuntime.SourceEmitterStep.CurrentInputs inputs) {
            String asset=sourceParticleAsset();int entity=nativeEntity();
            if(orderedStages==null || inputs==null)
                throw new IllegalArgumentException("vfx_scs_system_current_binding_missing");
            for(SolumVfxBirthProgram stage:orderedStages)
                if(stage==null || !((asset+".SystemUpdateScript").equals(stage.sourceIdentity)))
                    throw new IllegalArgumentException("vfx_scs_system_source_asset_mismatch");
            final float[] currentWorld=new float[16];
            SolumVfxRuntime.SourceEmitterStep.CurrentInputs currentInputs=(currentEntity,frameId,delta,state,context)->{
                if(nativeEntity()!=currentEntity)
                    throw new IllegalStateException("vfx_scs_system_component_generation_mismatch");
                inputs.publish(currentEntity,frameId,delta,state,context);
                readCurrentWorldTransform(currentWorld);
                context.setCurrentOwnerFilamentTransform(currentWorld);
            };
            return initialStages==null ? new SolumVfxRuntime.SourceSystemStep(entity,orderedStages,currentInputs)
                : new SolumVfxRuntime.SourceSystemStep(entity,orderedStages,initialStages,currentInputs);
        }
        public void stepSourceSystemStage(SolumVfxRuntime.SourceSystemStep stage,SolumVfxFrameContext frame) {
            if(stage==null || frame==null)
                throw new IllegalArgumentException("vfx_scs_system_frame_missing");
            if(stage!=sourceSystem || !sourceSpawnUpdatePolicyBound)
                throw new IllegalStateException("vfx_scs_source_system_spawn_update_policy_required");
            boolean first=stage.committedFrame()<0;
            // UE5.1 SystemSimulation1959-2001: regular Update only OrigNum;
            // newly spawned rows get the separate 0.0001 Update if enabled.
            // Particle simulation still receives current component delta.
            if(first && !sourceUpdateOnSpawn)
                throw new IllegalStateException("vfx_scs_source_spawn_only_dataset_initializer_unmapped");
            float currentDelta=sourceEffectiveDelta(frame);
            float delta=first ? .0001f : currentDelta;
            stage.step(nativeEntity(),frame.frameId,delta);
            sourceControllerFrame=frame.frameId;sourceControllerDelta=delta;
        }
        /** Explicit current runtime policy, not a guessed captured UE cvar.
         * Pinned UE default is enabled; disabled requires Spawn-only dataset
         * initialization, which this bounded source residual does not admit. */
        public void bindSourceSpawnUpdatePolicy(boolean currentUpdateOnSpawn) {
            sourceParticleAsset();
            if(sourceSpawnUpdatePolicyBound || sourceControllerFrame!=-1)
                throw new IllegalStateException("vfx_scs_source_spawn_update_policy_already_bound");
            sourceUpdateOnSpawn=currentUpdateOnSpawn;sourceSpawnUpdatePolicyBound=true;
        }
        /** Bind original source emitter bodies to this actual SCS instance.
         * External publisher still owns System/Engine/scalability/current DI
         * inputs; this binding never manufactures missing controller values. */
        public SolumVfxRuntime.SourceEmitterStep bindSourceEmitterStage(
                SolumVfxBirthProgram[] orderedStages,SolumVfxRuntime.SourceEmitterStep.CurrentInputs inputs) {
            return bindSourceEmitterStage(orderedStages,null,inputs);
        }
        public SolumVfxRuntime.SourceEmitterStep bindSourceEmitterStage(
                SolumVfxBirthProgram[] orderedStages,SolumVfxBirthProgram[] initialStages,
                SolumVfxRuntime.SourceEmitterStep.CurrentInputs inputs) {
            if(sourceSystem==null)
                throw new IllegalStateException("vfx_scs_emitter_source_system_binding_required");
            if(sourceEmitterCount>=sourceEmitters.length)
                throw new IllegalStateException("vfx_scs_emitter_controller_budget_or_empty");
            SolumVfxRuntime.SourceEmitterStep result=createSourceEmitterStage(sourceSystem,orderedStages,initialStages,inputs);
            for(int i=0;i<sourceEmitterCount;i++)
                if(sourceEmitters[i].sourceIdentity().equals(result.sourceIdentity()))
                    throw new IllegalStateException("vfx_scs_emitter_controller_already_bound");
            sourceEmitters[sourceEmitterCount++]=result;
            return result;
        }
        private SolumVfxRuntime.SourceEmitterStep createSourceEmitterStage(
                SolumVfxRuntime.SourceSystemStep system,SolumVfxBirthProgram[] orderedStages,
                SolumVfxBirthProgram[] initialStages,SolumVfxRuntime.SourceEmitterStep.CurrentInputs inputs) {
            String asset=sourceParticleAsset();int entity=nativeEntity();
            if(orderedStages==null || inputs==null)
                throw new IllegalArgumentException("vfx_scs_emitter_current_binding_missing");
            if(system==null)
                throw new IllegalStateException("vfx_scs_emitter_source_system_binding_required");
            if(orderedStages.length==0)
                throw new IllegalStateException("vfx_scs_emitter_controller_budget_or_empty");
            for(SolumVfxBirthProgram stage:orderedStages)
                if(stage==null || stage.sourceIdentity==null || !stage.sourceIdentity.startsWith(asset+"."))
                    throw new IllegalArgumentException("vfx_scs_emitter_source_asset_mismatch");
            final SolumVfxRuntime.SourceEmitterStep.CurrentInputs sourceInputs=system.currentEmitterInputs(inputs);
            final float[] currentWorld=new float[16];
            SolumVfxRuntime.SourceEmitterStep.CurrentInputs currentInputs=(currentEntity,frameId,delta,state,context)->{
                if(nativeEntity()!=currentEntity)
                    throw new IllegalStateException("vfx_scs_emitter_component_generation_mismatch");
                sourceInputs.publish(currentEntity,frameId,delta,state,context);
                readCurrentWorldTransform(currentWorld);
                context.setCurrentOwnerFilamentTransform(currentWorld);
            };
            return initialStages==null ? new SolumVfxRuntime.SourceEmitterStep(entity,orderedStages,currentInputs)
                : new SolumVfxRuntime.SourceEmitterStep(entity,orderedStages,initialStages,currentInputs);
        }
        /** Install one prepared control chain atomically in verified source
         * handle order. This is control binding, not particle/renderer admission.
         * The importer owns hash/version/disabled-handle proof of sourceOrder;
         * current publishers remain instance-owned, not recipe defaults. */
        public void bindSourceControllerBundle(String[] sourceOrder,
                SolumVfxBirthProgram[] systemStages,SolumVfxBirthProgram[] initialSystemStages,
                SolumVfxRuntime.SourceEmitterStep.CurrentInputs systemInputs,
                SolumVfxBirthProgram[][] emitterStages,SolumVfxBirthProgram[][] initialEmitterStages,
                SolumVfxRuntime.SourceEmitterStep.CurrentInputs[] emitterInputs) {
            if(sourceSystem!=null || sourceEmitterCount!=0)
                throw new IllegalStateException("vfx_scs_source_controller_bundle_already_bound");
            if(sourceOrder==null || sourceOrder.length<1 || sourceOrder.length>sourceEmitters.length
                    || initialSystemStages==null
                    || emitterStages==null || initialEmitterStages==null || emitterInputs==null
                    || emitterStages.length!=sourceOrder.length || initialEmitterStages.length!=sourceOrder.length
                    || emitterInputs.length!=sourceOrder.length)
                throw new IllegalArgumentException("vfx_scs_source_controller_bundle_shape_invalid");
            SolumVfxRuntime.SourceSystemStep system=createSourceSystemStage(systemStages,initialSystemStages,systemInputs);
            SolumVfxRuntime.SourceEmitterStep[] prepared=new SolumVfxRuntime.SourceEmitterStep[sourceOrder.length];
            for(int i=0;i<prepared.length;i++) {
                if(initialEmitterStages[i]==null)
                    throw new IllegalArgumentException("vfx_scs_source_controller_bundle_initial_history_missing");
                prepared[i]=createSourceEmitterStage(system,emitterStages[i],initialEmitterStages[i],emitterInputs[i]);
                if(sourceOrder[i]==null || !prepared[i].sourceIdentity().equals(sourceOrder[i]+".EmitterUpdateScript"))
                    throw new IllegalArgumentException("vfx_scs_source_controller_bundle_order_mismatch");
                for(int j=0;j<i;j++)if(sourceOrder[j].equals(sourceOrder[i]))
                    throw new IllegalArgumentException("vfx_scs_source_controller_bundle_duplicate");
                for(SolumVfxBirthProgram stage:emitterStages[i])
                    if(!systemStages[0].sourceSha256.equals(stage.sourceSha256))
                        throw new IllegalArgumentException("vfx_scs_source_controller_bundle_revision_mismatch");
            }
            // No current callback or state publication happened above. A failed
            // sibling leaves this component entirely unbound, safe to retry.
            sourceSystem=system;
            System.arraycopy(prepared,0,sourceEmitters,0,prepared.length);
            sourceEmitterCount=prepared.length;
        }
        /** Same source component owns simulation history and particle lifetime.
         * Does not reseed the caller's VM stream or fabricate world/scalability inputs. */
        void resetSourceControllers() {
            resetSourceControllerHistory(nativeEntity());
        }
        void requireSourceLifecycleController() {
            sourceParticleAsset();
            if(sourceSystem==null)
                throw new IllegalStateException("vfx_scs_lifecycle_source_system_not_bound");
        }
        boolean hasBoundSourceLifecycleController() {
            sourceParticleAsset();return sourceSystem!=null;
        }
        void requestSourceExecutionState(boolean active) {
            requireSourceLifecycleController();
            sourceSystem.requestLifecycleExecutionState(nativeEntity(),active);
        }
        private void resetSourceControllerHistory(int entity) {
            if(sourceSystem!=null)sourceSystem.reset(entity);
            for(int i=0;i<sourceEmitterCount;i++)sourceEmitters[i].reset(entity);
            sourceControllerFrame=-1;sourceControllerDelta=Float.NaN;
        }
        /** Use the same exact component-local effective delta as its renderer,
         * not the clipped global renderer delta or another component's clock. */
        public void stepSourceEmitterStage(SolumVfxRuntime.SourceEmitterStep stage,SolumVfxFrameContext frame) {
            if(stage==null || frame==null)
                throw new IllegalArgumentException("vfx_scs_emitter_current_stage_missing");
            boolean owned=false;
            for(int i=0;i<sourceEmitterCount;i++)if(sourceEmitters[i]==stage)owned=true;
            if(!owned || sourceSystem==null || sourceControllerFrame!=frame.frameId
                    || sourceSystem.committedFrame()!=frame.frameId || !Float.isFinite(sourceControllerDelta))
                throw new IllegalStateException("vfx_scs_source_emitter_system_publication_required");
            stage.step(nativeEntity(),frame.frameId,sourceControllerDelta);
        }
        /** One component-owned controller chain before particle execution.
         * Binding order must come from the verified System emitter-handle chain.
         * Inputs/DI remain caller-owned current publishers, never asset defaults. */
        void stepSourceControllers(SolumVfxFrameContext frame) {
            sourceParticleAsset();
            if(sourceSystem==null || sourceEmitterCount==0)
                throw new IllegalStateException("vfx_scs_source_controller_chain_not_bound");
            stepSourceSystemStage(sourceSystem,frame);
            for(int i=0;i<sourceEmitterCount;i++)stepSourceEmitterStage(sourceEmitters[i],frame);
        }
        SolumVfxRuntime.SourceEmitterStep currentSourceEmitter(SolumVfxBirthProgram birth,long frame) {
            sourceParticleAsset();
            if(birth==null || birth.updateProgram || birth.sourceIdentity==null
                    || sourceControllerFrame!=frame)
                throw new IllegalStateException("vfx_scs_source_particle_controller_not_current");
            int suffix=birth.sourceIdentity.lastIndexOf('.');
            if(suffix<0)throw new IllegalStateException("vfx_scs_source_particle_stage_owner_missing");
            String identity=birth.sourceIdentity.substring(0,suffix)+".EmitterUpdateScript";
            for(int i=0;i<sourceEmitterCount;i++) {
                SolumVfxRuntime.SourceEmitterStep stage=sourceEmitters[i];
                if(identity.equals(stage.sourceIdentity()) && stage.committedFrame()==frame)return stage;
            }
            throw new IllegalStateException("vfx_scs_source_particle_emitter_binding_missing");
        }
        float sourceEffectiveDelta(SolumVfxFrameContext frame) {
            sourceParticleAsset();
            if(frame==null)throw new IllegalArgumentException("vfx_source_component_frame_missing");
            return frame.sourceComponentDelta(sourceDeltaInput);
        }
        /** Attach original component's source box, not a separate entity or plane.
         * Material must use CURRENT_SOURCE_COMPONENT_VOLUME; its current scalar
         * state can legitimately be shared with other source components. */
        public void attachSourceDecalVolume(MaterialInstance currentMaterial) throws Exception {
            int entity=nativeEntity();
            if(!"/Script/Engine.DecalComponent".equals(nativeClass) || currentMaterial==null
                    || volume==null || !"VERIFIED_SOURCE_VOLUME_ONLY".equals(volume.optString("status"))
                    || !"bd14f12b6ec2153ef168a4ae958be8f68d3cd68b".equals(volume.optString("source_revision")))
                throw new IllegalArgumentException("vfx_source_decal_volume_contract_missing");
            if(engine.getRenderableManager().getInstance(entity)!=0 || volumeVertices!=null)
                throw new IllegalStateException("vfx_source_decal_renderable_already_registered");
            if(!currentMaterial.getMaterial().hasParameter("decalLifetimeOpacity")
                    || currentMaterial.getMaterial().hasParameter("decalFromWorld0")
                    || !currentMaterial.getMaterial().getRequiredAttributes().contains(VertexBuffer.VertexAttribute.CUSTOM0))
                throw new IllegalArgumentException("vfx_source_decal_per_primitive_material_required");
            JSONArray sizes=volume.getJSONArray("renderer_local_half_extent_m");
            if(sizes.length()!=3)throw new IllegalArgumentException("vfx_source_decal_volume_size_missing");
            float[] e=new float[3];for(int k=0;k<3;k++){
                e[k]=(float)sizes.getDouble(k);
                if(!Float.isFinite(e[k])||e[k]<=0)throw new IllegalArgumentException("vfx_source_decal_volume_size_invalid");
            }
            FloatBuffer data=ByteBuffer.allocateDirect(8*28).order(ByteOrder.nativeOrder()).asFloatBuffer();
            for(int v=0;v<8;v++)data.put((v&1)==0?-e[0]:e[0]).put((v&2)==0?-e[1]:e[1])
                .put((v&4)==0?-e[2]:e[2]).put(e[0]).put(e[1]).put(e[2]).put(1f);
            data.flip();
            short[] faces={0,2,3,0,3,1,4,5,7,4,7,6,0,1,5,0,5,4,
                2,6,7,2,7,3,0,4,6,0,6,2,1,3,7,1,7,5};
            ShortBuffer indices=ByteBuffer.allocateDirect(faces.length*2).order(ByteOrder.nativeOrder()).asShortBuffer();
            indices.put(faces).flip();
            try {
                volumeVertices=new VertexBuffer.Builder().vertexCount(8).bufferCount(1)
                    .attribute(VertexBuffer.VertexAttribute.POSITION,0,VertexBuffer.AttributeType.FLOAT3,0,28)
                    .attribute(VertexBuffer.VertexAttribute.CUSTOM0,0,VertexBuffer.AttributeType.FLOAT4,12,28).build(engine);
                volumeVertices.setBufferAt(engine,0,data);
                volumeIndices=new IndexBuffer.Builder().indexCount(faces.length).bufferType(IndexBuffer.Builder.IndexType.USHORT).build(engine);
                volumeIndices.setBuffer(engine,indices);
                new RenderableManager.Builder(1).geometry(0,RenderableManager.PrimitiveType.TRIANGLES,volumeVertices,volumeIndices)
                    .material(0,currentMaterial).boundingBox(new Box(0,0,0,e[0],e[1],e[2]))
                    .castShadows(false).receiveShadows(false).culling(true).build(engine,entity);
            } catch(Throwable failure) {
                engine.getRenderableManager().destroy(entity);releaseVolume();throw failure;
            }
        }
        private void releaseVolume() {
            if(volumeIndices!=null){engine.destroyIndexBuffer(volumeIndices);volumeIndices=null;}
            if(volumeVertices!=null){engine.destroyVertexBuffer(volumeVertices);volumeVertices=null;}
        }
        public int nativeEntity(){SolumFilamentVfxComponentTree.this.requireCurrent();requireNative(index);return entities[index];}
        @Override public SolumFilamentVfxMaterialScalars.CurrentDecalSlot currentDecalSlot() {
            int entity=nativeEntity();
            if(!"/Script/Engine.DecalComponent".equals(nativeClass))throw new IllegalArgumentException("vfx_scs_not_decal_component");
            // Never turn a transform-only component into a pretend render slot.
            // The existing geometry/presenter owner must register its renderable first.
            if(decalSlot==null)decalSlot=new SolumFilamentVfxMaterialScalars.CurrentDecalSlot(engine,owner,entity,0);
            return decalSlot;
        }
    }
    public void setSpawnTransform(float[] current) {
        requireCurrent();requireNative(0);validateMatrix(current,true);transforms.setTransform(instances[0],current);
        System.arraycopy(current,0,locals[0],0,16);
    }
    public void readWorldTransform(String guid,String name,float[] destination) {
        if(destination==null || destination.length<16)throw new IllegalArgumentException("vfx_scs_world_matrix_destination");
        transforms.getWorldTransform(transforms.getInstance(memberEntity(guid,name)),destination);
    }
    /** Current Actor root, not template-relative/CDO position. Source FVector is
     * UE centimetres; C maps UE (X,Y,Z) to SOLUM (Y,Z,-X) metres.
     * Caller owns scratch to avoid allocation in native current-data reads. */
    public void readSourceActorLocation(SolumVfxRuntime.OwnerDataCell destination,
            int component,float[] scratch) {
        requireCurrent();requireNative(0);
        if(destination==null || scratch==null || scratch.length<16 || component< -1 || component>2
                || (component<0?destination.kind!=SolumVfxRuntime.OwnerDataKind.VECTOR3:
                    destination.kind!=SolumVfxRuntime.OwnerDataKind.DOUBLE))
            throw new IllegalArgumentException("vfx_actor_location_destination_invalid");
        transforms.getWorldTransform(instances[0],scratch);
        double x=-(double)scratch[14]*100.0,y=(double)scratch[12]*100.0,z=(double)scratch[13]*100.0;
        if(component<0)destination.vector(x,y,z);
        else destination.scalar(component==0?x:component==1?y:z);
    }
    /** Diagnostic-only native readback; not a render command or pixel receipt. */
    public JSONObject verifyNativeState() throws Exception {
        requireCurrent();JSONArray rows=new JSONArray();float[] local=new float[16],world=new float[16];double sum=0;
        for(int i=0;i<entities.length;i++) {
            requireNative(i);
            int actualParent=transforms.getParent(instances[i]),expectedParent=parents[i]<0?0:entities[parents[i]];
            if(actualParent!=expectedParent)throw new IllegalStateException("vfx_scs_native_parent_mismatch");
            transforms.getTransform(instances[i],local);transforms.getWorldTransform(instances[i],world);
            JSONArray pose=new JSONArray();for(int k=0;k<16;k++) {
                if(Math.abs(local[k]-locals[i][k])>1e-5f || !Float.isFinite(world[k]))throw new IllegalStateException("vfx_scs_native_transform_mismatch");
                pose.put(world[k]);
            }
            sum+=world[12];rows.put(new JSONObject().put("node",nodes[i]).put("member_guid",guids[i])
                .put("member_name",names[i]).put("entity",entities[i]).put("native_parent",actualParent).put("native_world",pose));
        }
        return new JSONObject().put("owner",owner).put("native_component_count",entities.length)
            .put("world_translation_sum_x",sum).put("components",rows).put("particle_executor_executed",false);
    }
    @Override public void close() {
        if(Thread.currentThread()!=thread)throw new IllegalStateException("vfx_scs_close_wrong_thread");
        if(closed)return;
        for(int i=entities.length-1;i>=0;i--)if(entities[i]!=0) {
            components[i].resetSourceControllerHistory(entities[i]);
            if(components[i].particleController!=null) {
                components[i].particleController.close();
                components[i].particleController=null;
            }
            if(components[i].decalSlot!=null)components[i].decalSlot.close();
            scene.removeEntity(entities[i]);engine.destroyEntity(entities[i]);EntityManager.get().destroy(entities[i]);entities[i]=0;
            components[i].releaseVolume();
        }
        closed=true;
    }
}
