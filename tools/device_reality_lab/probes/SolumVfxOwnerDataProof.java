package com.solum.engine.vfx;

import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Paths;
import java.util.HashMap;
import org.json.JSONArray;
import org.json.JSONObject;

/** Bounded Android data-adapter proof, not a rendered effect or a world pose
 * capture. Uses the admitted saved routes; current root coordinates below are
 * explicit controlled inputs. No actor launch, native resource or GPU work.
 */
public final class SolumVfxOwnerDataProof {
    /** Diagnostic glue around the EXISTING typed executor and particle owner.
     * Static native pose and controlled RNG inputs, not a second simulation or
     * a substitute for the source GPU dispatch / original Actor lifecycle. */
    private static final class ControlledCpuParticles implements SolumVfxRuntime.SourceParticleStep.Executor {
        final SolumVfxBirthProgram birth,update;
        final SolumVfxRuntime.SourceParticleStep pool;
        final SolumVfxBirthProgram.Context context=new SolumVfxBirthProgram.Context();
        final SolumVfxBirthProgram.Workspace workspace=new SolumVfxBirthProgram.Workspace();
        final SolumFilamentVfxComponentTree.SourceComponent component;
        final SolumVfxBirthProgram.NativeCurveResolver curves;
        final float[] world=new float[16];
        SolumVfxRuntime.SourceEmitterStep emitter;
        long frame,updates,interpolatedBirths;
        ControlledCpuParticles(SolumVfxBirthProgram birth,SolumVfxBirthProgram update,
                SolumFilamentVfxComponentTree.SourceComponent component,SolumVfxBirthProgram.NativeCurveResolver curves) {
            if(birth.gpu || update.gpu)throw new IllegalArgumentException("source_cpu_fixture_gpu_forbidden");
            this.birth=birth;this.update=update;this.component=component;this.curves=curves;
            SolumVfxBirthProgram.State[] states=new SolumVfxBirthProgram.State[128],initial=new SolumVfxBirthProgram.State[128];
            for(int i=0;i<states.length;i++){states[i]=new SolumVfxBirthProgram.State();initial[i]=new SolumVfxBirthProgram.State();}
            pool=new SolumVfxRuntime.SourceParticleStep(component.nativeEntity(),states,initial,0,states.length);
        }
        void inputs(SolumVfxBirthProgram.State state,SolumVfxBirthProgram.State initial,
                int execIndex,float delta,boolean spawn) {
            if(spawn)state.beginSourceBirth();
            emitter.publishParticleInputs(component.nativeEntity(),frame,state);
            component.readCurrentWorldTransform(world);context.setCurrentOwnerFilamentTransform(world);
            context.available=true;context.gpu=false;context.currentComponentNativeEntity=component.nativeEntity();
            context.currentParticleState=state;context.initialParticleState=initial;context.currentStepDeltaSeconds=delta;
            context.currentCurveResolver=curves;context.threadId=execIndex;context.tickCounter=(int)frame;
            context.cpuSeed=823;context.cpuLane=execIndex&3;
            context.deterministicCounter=0;context.nondeterministicCounter=0;
        }
        public boolean supportsInterpolatedSpawn(){return true;}
        public void update(int slot,int execIndex,int count,float delta,
                SolumVfxBirthProgram.State state,SolumVfxBirthProgram.State initial) {
            inputs(state,initial,execIndex,delta,false);update.execute(context,workspace,state);updates++;
        }
        public void spawn(int slot,int execIndex,int count,long before,float interval,float start,int group,
                SolumVfxBirthProgram.State state,SolumVfxBirthProgram.State initial) {
            inputs(state,null,execIndex,Float.NaN,true);birth.execute(context,workspace,state);
        }
        public void spawnInterpolated(int slot,int execIndex,int count,long before,float interval,float start,int group,
                float delta,float spawnTime,float updateTime,SolumVfxBirthProgram.State state,SolumVfxBirthProgram.State initial) {
            inputs(state,null,execIndex,delta,true);
            if(delta==0 || !Float.isFinite(spawnTime/delta))throw new IllegalStateException("source_cpu_fixture_interpolation_unavailable");
            emitter.publishInterpolatedParticleInputs(component.nativeEntity(),frame,spawnTime/delta,birth.interpolatedControllerFields,state);
            birth.execute(context,workspace,state);initial.copyFrom(state);
            update(slot,execIndex,count,updateTime,state,initial);interpolatedBirths++;
        }
    }
    private static HashMap<String,com.solum.engine.runtime.authoring.SolumCurveAssetV1.NativeLookup>
            sourceCurveLookups(JSONObject nativeCurves) throws Exception {
        HashMap<String,com.solum.engine.runtime.authoring.SolumCurveAssetV1.NativeLookup> lookups=new HashMap<>();
        JSONArray bindings=nativeCurves.getJSONArray("bindings");JSONObject resources=nativeCurves.getJSONObject("lookup_resources");
        for(int i=0;i<bindings.length();i++) {
            JSONObject binding=bindings.getJSONObject(i);String receiver=binding.getString("receiver");
            com.solum.engine.runtime.authoring.SolumCurveAssetV1.NativeLookup lookup=
                SolumVfxImportedSemanticAdapter.nativeCurveLookup(resources.getJSONObject(binding.getString("lookup_ref")));
            if(lookups.containsKey(receiver) && !lookups.get(receiver).sourceSha256.equals(lookup.sourceSha256))
                throw new IllegalArgumentException("source_stage_batch_curve_receiver_conflict");
            lookups.put(receiver,lookup);
        }
        return lookups;
    }
    private static SolumVfxSourceGpuDiagnostic gpuExecutor(com.google.android.filament.Engine engine,String path,
            SolumVfxBirthProgram birth,SolumFilamentVfxComponentTree.SourceComponent component) throws Exception {
        JSONObject manifest=new JSONObject(new String(Files.readAllBytes(Paths.get(path,"manifest.json")),StandardCharsets.UTF_8));
        JSONObject compaction=new JSONObject(new String(Files.readAllBytes(Paths.get(path,"compaction_manifest.json")),StandardCharsets.UTF_8));
        JSONObject spawn=null,update=null,compact=null;
        String identity=birth.sourceIdentity.substring(0,birth.sourceIdentity.length()-".SpawnScript".length());
        JSONArray programs=manifest.getJSONArray("programs");
        for(int i=0;i<programs.length();i++) {
            JSONObject row=programs.getJSONObject(i);if(!identity.equals(row.getString("source_program")))continue;
            if(!birth.sourceSha256.equals(row.getString("source_sha256")))throw new IllegalArgumentException("source_gpu_controller_source_hash_mismatch");
            if(row.getString("source_identity").endsWith(".SpawnScript"))spawn=row;
            else if(row.getString("source_identity").endsWith(".UpdateScript"))update=row;
        }
        programs=compaction.getJSONArray("programs");
        for(int i=0;i<programs.length();i++)if(identity.equals(programs.getJSONObject(i).getString("source_program")))compact=programs.getJSONObject(i);
        if(spawn==null || update==null || compact==null)throw new IllegalArgumentException("source_gpu_controller_shader_pair_missing");
        float[] world=new float[16];
        return new SolumVfxSourceGpuDiagnostic(engine,Paths.get(path),spawn,update,compact,128,(entity,frame,ctx)->{
            if(entity!=component.nativeEntity())throw new IllegalStateException("source_gpu_controller_foreign_owner");
            component.readCurrentWorldTransform(world);ctx.setCurrentOwnerFilamentTransform(world);
            ctx.tickCounter=(int)frame;ctx.available=true;
        });
    }
    private static void sourceControllerNative(String packetPath,String sourcePath,String actorPath,String nativePath,String gpuPath) throws Exception {
        JSONObject packet=new JSONObject(new String(Files.readAllBytes(Paths.get(packetPath)),StandardCharsets.UTF_8));
        JSONObject source=new JSONObject(new String(Files.readAllBytes(Paths.get(sourcePath)),StandardCharsets.UTF_8));
        JSONObject actor=new JSONObject(new String(Files.readAllBytes(Paths.get(actorPath)),StandardCharsets.UTF_8));
        if(nativePath==null || !sha256(nativePath).equals(packet.getJSONObject("particle_stage_preflight").getString("native_curve_sha256")))
            throw new IllegalArgumentException("source_control_native_curve_identity_missing");
        HashMap<String,com.solum.engine.runtime.authoring.SolumCurveAssetV1.NativeLookup> nativeLookups=
            sourceCurveLookups(new JSONObject(new String(Files.readAllBytes(Paths.get(nativePath)),StandardCharsets.UTF_8)));
        SolumVfxBirthProgram.NativeCurveResolver curves=receiver->nativeLookups.get(receiver);
        SolumVfxImportedSemanticAdapter.SourceControllerBundle bundle=
            SolumVfxImportedSemanticAdapter.sourceControllerBundle(packet,source);
        com.google.android.filament.Filament.init();
        com.google.android.filament.Engine engine=com.google.android.filament.Engine.create(
            com.google.android.filament.Engine.Backend.VULKAN);
        com.google.android.filament.Scene scene=engine.createScene();
        SolumFilamentVfxComponentTree tree=null;
        try {
            tree=new SolumFilamentVfxComponentTree(engine,scene,actor.getJSONObject("source").getString("package"),
                actor,new float[]{1,0,0,0,0,1,0,0,0,0,1,0,0,0,0,1});
            String asset=source.getJSONArray("systems").getJSONObject(0).getString("object");
            SolumFilamentVfxComponentTree.SourceComponent selected=null;
            JSONArray components=actor.getJSONArray("components");
            for(int i=0;i<components.length();i++) {
                JSONObject c=components.getJSONObject(i),properties=c.optJSONObject("properties");
                JSONObject a=properties==null?null:properties.optJSONObject("Asset");
                if(a==null || !asset.equals(a.optString("object")))continue;
                if(selected!=null)throw new IllegalArgumentException("source_control_native_component_not_unique");
                selected=tree.member(c.getString("member_guid"),c.getString("member_name"),c.getString("native_class"));
            }
            if(selected==null)throw new IllegalArgumentException("source_control_native_component_not_found");
            SolumVfxRuntime.SourceEmitterStep.CurrentInputs unavailable=(entity,frame,delta,state,context)->{
                throw new AssertionError("source_control_binding_must_not_publish_world_inputs");};
            SolumVfxRuntime.SourceEmitterStep.CurrentInputs[] inputs=
                new SolumVfxRuntime.SourceEmitterStep.CurrentInputs[bundle.emitterCount()];
            java.util.Arrays.fill(inputs,unavailable);inputs[inputs.length-1]=null;
            int rejected=0;
            try {bundle.bindTo(selected,unavailable,inputs);throw new AssertionError("source_control_native_missing_input_accepted");}
            catch(IllegalArgumentException expected){rejected++;}
            if(selected.hasBoundSourceLifecycleController())throw new AssertionError("source_control_partial_bundle_published");
            inputs[inputs.length-1]=unavailable;bundle.bindTo(selected,unavailable,inputs);
            if(!selected.hasBoundSourceLifecycleController())throw new AssertionError("source_control_native_not_bound");
            try {bundle.bindTo(selected,unavailable,inputs);throw new AssertionError("source_control_native_duplicate_bind_accepted");}
            catch(IllegalStateException expected) {
                if(!"vfx_scs_source_controller_bundle_already_bound".equals(expected.getMessage()))throw expected;
                rejected++;
            }
            // The atomicity fixture above deliberately has unavailable inputs.
            // A separate native instance runs the real source controller bodies
            // under explicit diagnostic policy, not claimed game-world parity.
            SolumFilamentVfxComponentTree simulation=new SolumFilamentVfxComponentTree(engine,scene,
                actor.getJSONObject("source").getString("package"),actor,
                new float[]{1,0,0,0,0,1,0,0,0,0,1,0,0,0,0,1});
            JSONArray emissionReceipts=new JSONArray();
            SolumVfxRuntime.SourceParticleStep[] gpuPools=new SolumVfxRuntime.SourceParticleStep[bundle.emitterCount()];
            SolumVfxSourceGpuDiagnostic[] gpuExecutors=new SolumVfxSourceGpuDiagnostic[bundle.emitterCount()];
            try {
                SolumFilamentVfxComponentTree.SourceComponent current=null;
                for(int i=0;i<components.length();i++) {
                    JSONObject c=components.getJSONObject(i),p=c.optJSONObject("properties");
                    JSONObject a=p==null?null:p.optJSONObject("Asset");
                    if(a!=null && asset.equals(a.optString("object")))
                        current=simulation.member(c.getString("member_guid"),c.getString("member_name"),c.getString("native_class"));
                }
                SolumVfxRuntime.SourceEmitterStep.CurrentInputs systemInputs=(entity,frame,delta,state,context)->{
                    context.available=true;context.cpuSeed=823;context.cpuLane=0;context.tickCounter=(int)frame;
                    state.publishExternalScalar(SolumVfxBirthProgram.Field.TRANSIENT_SYSTEM_STATE,0);
                };
                ControlledCpuParticles[] particles=new ControlledCpuParticles[bundle.emitterCount()];
                for(int i=0;i<inputs.length;i++) { final int emitterIndex=i;
                inputs[i]=(entity,frame,delta,state,context)->{
                    context.available=true;context.cpuSeed=823;context.cpuLane=0;context.tickCounter=(int)frame;
                    context.currentCurveResolver=curves;
                    state.publishExternalScalar(SolumVfxBirthProgram.Field.ENGINE_EMITTER_PARTICLE_COUNT,
                        gpuPools[emitterIndex]!=null?gpuPools[emitterIndex].aliveCount():
                        particles[emitterIndex]==null?0:particles[emitterIndex].pool.aliveCount());
                    state.publishExternalScalar(SolumVfxBirthProgram.Field.ENGINE_EMITTER_SPAWN_SCALE,1);
                    state.publishExternalScalar(SolumVfxBirthProgram.Field.ENGINE_OWNER_LOD_FRACTION,0);
                    state.publishExternalVector(SolumVfxBirthProgram.Field.ENGINE_OWNER_VELOCITY,0,0,0);
                };}
                bundle.bindTo(current,systemInputs,inputs);
                current.bindSourceSpawnUpdatePolicy(true);current.requestSourceExecutionState(true);
                final String clock=current.sourceDeltaInputId();
                SolumVfxBirthProgram[] births=new SolumVfxBirthProgram[bundle.emitterCount()];
                JSONArray rows=packet.getJSONObject("particle_stage_preflight").getJSONArray("rows");
                for(int i=0;i<births.length;i++) {
                    JSONObject row=rows.getJSONObject(i);String identity=row.getString("emitter");
                    births[i]=SolumVfxImportedSemanticAdapter.sourceSpawnResidual(row.getJSONObject("spawn"),source,identity);
                    if(!births[i].gpu) {
                        JSONObject original=null;JSONArray emitters=source.getJSONArray("emitters");
                        for(int j=0;j<emitters.length();j++)if(identity.equals(emitters.getJSONObject(j).getString("object")))
                            original=emitters.getJSONObject(j);
                        if(original==null || !original.getBoolean("interpolated_spawning"))
                            throw new IllegalArgumentException("source_cpu_fixture_original_interpolated_policy_required");
                        particles[i]=new ControlledCpuParticles(births[i],SolumVfxImportedSemanticAdapter.sourceUpdateResidual(
                            row.getJSONObject("update"),source,identity),current,curves);
                    } else if(gpuPath!=null) {
                        gpuExecutors[i]=gpuExecutor(engine,gpuPath,births[i],current);
                        SolumVfxBirthProgram.State[] states=new SolumVfxBirthProgram.State[128],initial=new SolumVfxBirthProgram.State[128];
                        for(int s=0;s<states.length;s++){states[s]=new SolumVfxBirthProgram.State();initial[s]=new SolumVfxBirthProgram.State();}
                        gpuPools[i]=new SolumVfxRuntime.SourceParticleStep(current.nativeEntity(),states,initial,0,states.length);
                        gpuPools[i].bindGpuExecutor(identity+".EmitterUpdateScript",gpuExecutors[i]);
                    }
                }
                long[] counts=new long[births.length],activeRequests=new long[births.length];
                for(int frame=0;frame<160;frame++) {
                    if(frame==140)current.requestSourceExecutionState(false);
                    SolumVfxFrameContext f=new SolumVfxFrameContext(frame,.05f,true,null,0,0,0,0,0,-1,0,0,0,
                        (id,fallback)->clock.equals(id)?.05f:fallback);
                    current.stepSourceControllers(f);
                    for(int i=0;i<births.length;i++) {
                        SolumVfxRuntime.SourceEmitterStep step=current.currentSourceEmitter(births[i],frame);
                        for(int s=0;s<step.stageCount();s++)if(step.hasSpawnInfo(s)) {
                            int requested=step.readSpawnInfoInt(current.nativeEntity(),frame,s,
                                SolumVfxRuntime.SourceEmitterStep.SpawnInfoField.COUNT);
                            counts[i]+=requested;
                            if(step.executionState(current.nativeEntity(),frame)==0)activeRequests[i]+=requested;
                        }
                        if(particles[i]!=null) {
                            particles[i].frame=frame;particles[i].emitter=step;
                            particles[i].pool.step(current.nativeEntity(),frame,current.sourceEffectiveDelta(f),step,true,particles[i]);
                        } else if(gpuPools[i]!=null)gpuPools[i].stepGpu(current.nativeEntity(),frame,current.sourceEffectiveDelta(f),step);
                    }
                }
                for(int i=0;i<births.length;i++) {
                    JSONObject row=new JSONObject().put("source_particle_stage",births[i].sourceIdentity)
                        .put("requested_births",counts[i]).put("active_requested_births",activeRequests[i]);
                    if(particles[i]!=null) {
                        if(particles[i].pool.totalSpawned()!=activeRequests[i])throw new AssertionError(
                            "source_cpu_fixture_requested_birth_lost:"+births[i].sourceIdentity+":expected="+activeRequests[i]
                            +":actual="+particles[i].pool.totalSpawned()+":all_requested="+counts[i]);
                        row.put("execution","CPU_TYPED_SOURCE_POOL").put("actual_births",particles[i].pool.totalSpawned())
                            .put("alive_at_end",particles[i].pool.aliveCount()).put("updates",particles[i].updates)
                            .put("interpolated_births",particles[i].interpolatedBirths);
                    } else if(gpuPools[i]!=null) {
                        if(gpuPools[i].totalSpawned()!=activeRequests[i])throw new AssertionError("source_gpu_controller_requested_birth_lost:"+births[i].sourceIdentity);
                        row.put("execution","NATIVE_GPU_SOURCE_POOL_RENDERER_MIRROR").put("actual_births",gpuPools[i].totalSpawned())
                            .put("alive_at_end",gpuPools[i].aliveCount()).put("body_dispatches",gpuExecutors[i].bodyDispatches)
                            .put("compaction_dispatches",gpuExecutors[i].compactionDispatches).put("cpu_body_execution",0);
                    } else row.put("execution","GPU_NOT_EXECUTED");
                    emissionReceipts.put(row);
                }
            } finally {for(SolumVfxRuntime.SourceParticleStep pool:gpuPools)if(pool!=null)pool.closeGpuExecutor();simulation.close();}
            JSONObject receipt=new JSONObject().put("gate","SOURCE_CONTROLLER_NATIVE_ATOMIC_BIND").put("status","PASS")
                .put("packet_sha256",sha256(packetPath)).put("source_sha256",sha256(sourcePath)).put("actor_sha256",sha256(actorPath))
                .put("emitter_controllers_bound",bundle.emitterCount()).put("negative_rejects",rejected)
                .put("partial_bind_rejected",true).put("bind_world_publish_callbacks",0).put("native_component",selected.nativeEntity())
                .put("native_curves_sha256",sha256(nativePath)).put("controller_publish_callbacks",2080)
                .put("backend","VULKAN").put("controller_steps",160).put("active_frames",140).put("emission_receipts",emissionReceipts)
                .put("scheduler",gpuPath==null?"CONTROLLED_SOURCE_CONTROLLERS_AND_CPU_POOL":"SOURCE_CONTROLLERS_CPU_AND_NATIVE_GPU_MIRROR")
                .put("current_inputs",gpuPath==null?"STATIC_NATIVE_POSE_SCALE1_LOD0_CPU_POOL_COUNTS_CONTROLLED_RNG_GPU_COUNT0":
                    "STATIC_NATIVE_POSE_SCALE1_LOD0_CPU_GPU_LIVE_COUNTS_CONTROLLED_RNG")
                .put("rendered_frames",0).put("UE_parity",false);
            long actualBirths=0;int cpuExecuted=0,gpuExecuted=0;
            for(int i=0;i<emissionReceipts.length();i++) {
                JSONObject row=emissionReceipts.getJSONObject(i);actualBirths+=row.optLong("actual_births",0);
                if("CPU_TYPED_SOURCE_POOL".equals(row.getString("execution")))cpuExecuted++;
                if("NATIVE_GPU_SOURCE_POOL_RENDERER_MIRROR".equals(row.getString("execution")))gpuExecuted++;
            }
            receipt.put("actual_particle_births",actualBirths).put("cpu_emitters_executed",cpuExecuted).put("gpu_emitters_executed",gpuExecuted);
            String classpath=System.getenv("CLASSPATH");
            if(classpath!=null && classpath.contains(":"))receipt.put("overlay_sha256",sha256(classpath.split(":",2)[0]));
            java.nio.file.Path parent=Paths.get(packetPath).toAbsolutePath().getParent();
            java.nio.file.Path temporary=Files.createTempFile(parent,"source-control-receipt-",".tmp");
            try {Files.write(temporary,(receipt.toString(2)+"\n").getBytes(StandardCharsets.UTF_8));
                Files.move(temporary,parent.resolve(gpuPath==null?"source_controller_native_proof.json":"source_controller_gpu_native_proof.json"),
                    java.nio.file.StandardCopyOption.REPLACE_EXISTING,java.nio.file.StandardCopyOption.ATOMIC_MOVE);
            } finally {Files.deleteIfExists(temporary);}
            System.out.println(receipt.toString());
        } finally {if(tree!=null)tree.close();engine.destroyScene(scene);engine.destroy();}
    }
    private static void controlledInputs(JSONObject inputs,SolumVfxBirthProgram program,
            SolumVfxBirthProgram.Context context,SolumVfxBirthProgram.Workspace workspace,
            SolumVfxBirthProgram.State state) throws Exception {
        if(inputs.length()<1 || inputs.length()>32)throw new IllegalArgumentException("controlled_source_input_budget");
        SolumVfxBirthProgram.Instruction[] code=new SolumVfxBirthProgram.Instruction[inputs.length()];
        SolumVfxBirthProgram.Field[] fields=new SolumVfxBirthProgram.Field[code.length];int[] registers=new int[code.length];
        java.util.Iterator<String> keys=inputs.keys();int i=0;
        while(keys.hasNext()) {String name=keys.next();fields[i]=SolumVfxBirthProgram.Field.source(name);
            JSONArray values=inputs.getJSONArray(name);if(values.length()!=fields[i].width)
                throw new IllegalArgumentException("controlled_source_input_shape");
            double[] literal=new double[values.length()];for(int k=0;k<literal.length;k++)literal[k]=values.getDouble(k);
            code[i]=new SolumVfxBirthProgram.Instruction(SolumVfxBirthProgram.Op.CONST,fields[i].kind,
                fields[i].width,new int[0],literal,0);registers[i]=i;i++;}
        new SolumVfxBirthProgram(program.gpu,program.localSpace,program.sourceSha256,null,code,fields,registers,true)
            .execute(context,workspace,state);
    }
    private static JSONObject sourceBursts(JSONObject packet,JSONObject source) throws Exception {
        JSONArray programs=packet.getJSONArray("source_burst_programs");
        if(programs.length()<1 || programs.length()>16)throw new IllegalArgumentException("source_burst_proof_budget");
        JSONObject graph=packet.getJSONObject("source_burst_module_graph");int rejects=0;
        JSONArray receipts=new JSONArray();
        for(int i=0;i<programs.length();i++) {
            JSONObject p=programs.getJSONObject(i);String identity=p.getString("source_identity");
            String suffix=".EmitterUpdateScript";
            if(!identity.endsWith(suffix))throw new IllegalArgumentException("source_burst_stage_identity");
            String emitter=identity.substring(0,identity.length()-suffix.length());
            SolumVfxBirthProgram program=SolumVfxImportedSemanticAdapter.sourceEmissionResidual(p,source,graph,emitter);
            SolumVfxBirthProgram.Context c=new SolumVfxBirthProgram.Context();c.available=true;c.gpu=false;
            SolumVfxBirthProgram.Workspace w=new SolumVfxBirthProgram.Workspace();
            SolumVfxBirthProgram.State state=new SolumVfxBirthProgram.State();c.currentParticleState=state;
            c.currentStepDeltaSeconds=.1f;
            JSONArray counts=new JSONArray();
            for(int frame=0;frame<2;frame++) {
                JSONObject inputs=new JSONObject().put("Emitter.LoopedAge",new JSONArray().put(frame==0?.1:.2))
                    .put("Emitter.LoopCount",new JSONArray().put(0))
                    .put("Engine.Emitter.SpawnCountScale",new JSONArray().put(1));
                controlledInputs(inputs,program,c,w,state);program.execute(c,w,state);
                float count=state.get(SolumVfxBirthProgram.Field.EMITTER_BURST_COUNT,0);
                if(count!=(frame==0?1:0))throw new AssertionError("source_burst_current_clock");
                counts.put(count);
            }
            c.currentStepDeltaSeconds=Float.NaN;
            try{program.execute(c,w,state);throw new AssertionError("source_burst_missing_delta_accepted");}
            catch(IllegalArgumentException expected){rejects++;}
            if(state.get(SolumVfxBirthProgram.Field.EMITTER_BURST_COUNT,0)!=0)
                throw new AssertionError("source_burst_failed_partial_publish");
            try{SolumVfxImportedSemanticAdapter.sourceEmissionResidual(p,source,graph,emitter+"_wrong");
                throw new AssertionError("source_burst_wrong_owner_accepted");}
            catch(IllegalArgumentException expected){rejects++;}
            final int component=41+i;
            SolumVfxRuntime.SourceEmitterStep transaction=new SolumVfxRuntime.SourceEmitterStep(component,
                new SolumVfxBirthProgram[]{program},(entity,frame,delta,destination,current)->{
                    current.available=true;
                    try {
                        JSONObject inputs=new JSONObject().put("Emitter.LoopedAge",new JSONArray().put(frame==0?.1:.2))
                            .put("Emitter.LoopCount",new JSONArray().put(0))
                            .put("Engine.Emitter.SpawnCountScale",new JSONArray().put(1));
                        controlledInputs(inputs,program,current,w,destination);
                    } catch(Exception failure) {throw new IllegalStateException("controlled_burst_publisher",failure);}
                });
            JSONArray snapshots=new JSONArray();
            for(int frame=0;frame<2;frame++) {
                transaction.step(component,frame,.1f);
                float count=transaction.readSpawnInfo(component,frame,0,
                    SolumVfxRuntime.SourceEmitterStep.SpawnInfoField.COUNT);
                if(count!=(frame==0?1:0))throw new AssertionError("source_burst_snapshot_count");
                snapshots.put(new JSONObject().put("frame",frame).put("count",count)
                    .put("intervalDt",transaction.readSpawnInfo(component,frame,0,
                        SolumVfxRuntime.SourceEmitterStep.SpawnInfoField.INTERVAL_DT))
                    .put("interpStartDt",transaction.readSpawnInfo(component,frame,0,
                        SolumVfxRuntime.SourceEmitterStep.SpawnInfoField.INTERP_START_DT))
                    .put("spawnGroup",transaction.readSpawnInfo(component,frame,0,
                        SolumVfxRuntime.SourceEmitterStep.SpawnInfoField.SPAWN_GROUP)));
            }
            try{transaction.readSpawnInfo(component+100,1,0,SolumVfxRuntime.SourceEmitterStep.SpawnInfoField.COUNT);
                throw new AssertionError("source_burst_foreign_snapshot_accepted");}
            catch(IllegalStateException expected){rejects++;}
            try{transaction.readSpawnInfo(component,0,0,SolumVfxRuntime.SourceEmitterStep.SpawnInfoField.COUNT);
                throw new AssertionError("source_burst_stale_snapshot_accepted");}
            catch(IllegalStateException expected){rejects++;}
            receipts.put(new JSONObject().put("source_identity",identity).put("counts",counts)
                .put("per_call_snapshots",snapshots).put("component_entity",component)
                .put("snapshot_transport","PASS_CONTROLLED_NOT_NATIVE_ADMISSION")
                .put("instructions",p.getJSONArray("instructions").length()));
        }
        return new JSONObject().put("status","PASS").put("bodies",receipts).put("negative_rejects",rejects)
            .put("current_inputs","CONTROLLED_NOT_UE_CAPTURE").put("scheduler","NOT_RUN");
    }

    private static JSONObject sourceSystem(JSONObject packet,JSONObject source) throws Exception {
        JSONObject p=packet.getJSONObject("source_system_program"),g=packet.getJSONObject("source_system_module_graph");
        SolumVfxBirthProgram step=SolumVfxImportedSemanticAdapter.sourceSystemStateResidual(p,source,g);
        SolumVfxBirthProgram.State state=new SolumVfxBirthProgram.State();
        SolumVfxBirthProgram.Context c=new SolumVfxBirthProgram.Context();c.available=true;c.gpu=false;
        c.currentParticleState=state;SolumVfxBirthProgram.Workspace w=new SolumVfxBirthProgram.Workspace();
        controlledInputs(packet.getJSONObject("source_system_controlled_inputs"),step,c,w,state);
        c.currentStepDeltaSeconds=.1f;step.execute(c,w,state);
        if(Math.abs(state.get(SolumVfxBirthProgram.Field.SYSTEM_AGE,0)-.3f)>1e-6
                || Math.abs(state.get(SolumVfxBirthProgram.Field.SYSTEM_NORMALIZED_LOOP_AGE,0)-.075f)>1e-6)
            throw new AssertionError("original system history transport");
        state.publishExternalScalar(SolumVfxBirthProgram.Field.ENGINE_OWNER_EXECUTION_STATE,1);
        step.execute(c,w,state);
        if(state.get(SolumVfxBirthProgram.Field.SYSTEM_EXECUTION_STATE,0)!=1
                || state.get(SolumVfxBirthProgram.Field.SYSTEM_EXECUTION_SOURCE,0)!=2)
            throw new AssertionError("original system owner precedence");
        JSONObject wrong=new JSONObject(p.toString()).put("source_module_sha256",new String(new char[64]).replace('\0','0'));
        try{SolumVfxImportedSemanticAdapter.sourceSystemStateResidual(wrong,source,g);
            throw new AssertionError("stale system module accepted");}catch(IllegalArgumentException expected){}
        try{SolumVfxImportedSemanticAdapter.sourceEmissionResidual(p,source,g,source.getJSONObject("source").getString("package"));
            throw new AssertionError("system accepted as emitter");}catch(IllegalArgumentException expected){}
        float age=state.get(SolumVfxBirthProgram.Field.SYSTEM_AGE,0);c.currentStepDeltaSeconds=Float.NaN;
        try{step.execute(c,w,state);throw new AssertionError("missing system delta");}catch(IllegalArgumentException expected){}
        if(state.get(SolumVfxBirthProgram.Field.SYSTEM_AGE,0)!=age)throw new AssertionError("system commit after failure");
        return new JSONObject().put("status","PASS").put("instructions",p.getJSONArray("instructions").length())
            .put("owner_state",1).put("owner_priority",2).put("negative_rejects",3)
            .put("current_inputs","CONTROLLED_NOT_SOURCE_CONTROLLER").put("system_scheduler","NOT_RUN");
    }
    private static JSONObject sourceEmission(JSONObject packet,JSONObject source,String emitter) throws Exception {
        JSONObject p=packet.getJSONObject("source_rate_program"),g=packet.getJSONObject("source_rate_module_graph");
        SolumVfxBirthProgram rate=SolumVfxImportedSemanticAdapter.sourceEmissionResidual(p,source,g,emitter);
        SolumVfxBirthProgram.Context c=new SolumVfxBirthProgram.Context();c.available=true;c.gpu=false;
        SolumVfxBirthProgram.State state=new SolumVfxBirthProgram.State();c.currentParticleState=state;
        SolumVfxBirthProgram.Workspace w=new SolumVfxBirthProgram.Workspace();
        float[] dt={.03f,.04f,.031f};int[] expected={0,0,1};float age=0;JSONArray counts=new JSONArray();
        for(int i=0;i<dt.length;i++) {
            age+=dt[i];SolumVfxBirthProgram.Field[] inputs=i==0?new SolumVfxBirthProgram.Field[]{
                SolumVfxBirthProgram.Field.EMITTER_LOOPED_AGE,SolumVfxBirthProgram.Field.EMITTER_SPAWN_REMAINDER,
                SolumVfxBirthProgram.Field.ENGINE_EMITTER_SPAWN_SCALE}:new SolumVfxBirthProgram.Field[]{
                SolumVfxBirthProgram.Field.EMITTER_LOOPED_AGE};
            double[] values={age,0,1};SolumVfxBirthProgram.Instruction[] code=new SolumVfxBirthProgram.Instruction[inputs.length];
            int[] registers=new int[inputs.length];for(int j=0;j<code.length;j++) {
                code[j]=new SolumVfxBirthProgram.Instruction(SolumVfxBirthProgram.Op.CONST,
                    SolumVfxBirthProgram.Kind.FLOAT,1,new int[0],new double[]{values[j]},0);registers[j]=j;
            }
            // Explicit unit current-input publication; not source world/controller state.
            new SolumVfxBirthProgram(false,false,rate.sourceSha256,null,code,inputs,registers,true)
                .execute(c,w,state);
            c.currentStepDeltaSeconds=dt[i];rate.execute(c,w,state);
            float count=state.get(SolumVfxBirthProgram.Field.EMITTER_SPAWN_COUNT,0);
            if(count!=expected[i])throw new AssertionError("source emitter count="+i+":"+count);
            counts.put(count);
        }
        float remainder=state.get(SolumVfxBirthProgram.Field.EMITTER_SPAWN_REMAINDER,0);
        if(Math.abs(remainder-.01f)>1e-5)throw new AssertionError("source emitter remainder");
        JSONObject wrong=new JSONObject(p.toString());wrong.put("source_module_sha256",new String(new char[64]).replace('\0','0'));
        try{SolumVfxImportedSemanticAdapter.sourceEmissionResidual(wrong,source,g,emitter);
            throw new AssertionError("stale emission module accepted");}catch(IllegalArgumentException expectedFailure){}
        c.currentStepDeltaSeconds=Float.NaN;
        try{rate.execute(c,w,state);throw new AssertionError("missing emission delta accepted");}
        catch(IllegalArgumentException expectedFailure){}
        if(state.get(SolumVfxBirthProgram.Field.EMITTER_SPAWN_REMAINDER,0)!=remainder)
            throw new AssertionError("failed emission mutated remainder");
        JSONObject stateReceipt=null;
        if(packet.has("source_state_program")) {
            SolumVfxBirthProgram sourceState=SolumVfxImportedSemanticAdapter.sourceEmissionResidual(
                packet.getJSONObject("source_state_program"),source,packet.getJSONObject("source_state_module_graph"),emitter);
            SolumVfxBirthProgram.State emitterState=new SolumVfxBirthProgram.State();c.currentParticleState=emitterState;
            controlledInputs(packet.getJSONObject("source_state_controlled_inputs"),sourceState,c,w,emitterState);
            c.currentStepDeltaSeconds=.1f;sourceState.execute(c,w,emitterState);
            if(Math.abs(emitterState.get(SolumVfxBirthProgram.Field.EMITTER_AGE,0)-.2)>1e-6
                    || emitterState.get(SolumVfxBirthProgram.Field.EMITTER_EXECUTION_STATE,0)!=0)
                throw new AssertionError("source emitter current state");
            JSONObject complete=new JSONObject().put("System.ExecutionState",new JSONArray().put(3))
                .put("System.ExecutionStateSource",new JSONArray().put(2));
            controlledInputs(complete,sourceState,c,w,emitterState);sourceState.execute(c,w,emitterState);
            if(emitterState.get(SolumVfxBirthProgram.Field.EMITTER_EXECUTION_STATE,0)!=3)
                throw new AssertionError("source emitter system completion");
            stateReceipt=new JSONObject().put("status","PASS").put("system_complete_state",3)
                .put("instructions",packet.getJSONObject("source_state_program").getJSONArray("instructions").length())
                .put("current_inputs","CONTROLLED_NOT_SOURCE_CONTROLLER");
            JSONObject initialInputs=new JSONObject(packet.getJSONObject("source_state_controlled_inputs").toString())
                .put("Emitter.Module.SpawnRemainder",new JSONArray().put(0))
                .put("Engine.Emitter.SpawnCountScale",new JSONArray().put(1));
            final boolean[] fail={false};
            SolumVfxRuntime.SourceEmitterStep.CurrentInputs publisher=(entity,frame,delta,destination,context)->{
                context.available=true;
                if(frame==0)try{controlledInputs(initialInputs,sourceState,context,w,destination);}
                    catch(Exception failure){throw new IllegalStateException("controlled_emitter_inputs",failure);}
                if(fail[0])context.currentStepDeltaSeconds=Float.NaN;
            };
            SolumVfxRuntime.SourceEmitterStep x=new SolumVfxRuntime.SourceEmitterStep(17,
                new SolumVfxBirthProgram[]{sourceState,rate},publisher);
            SolumVfxRuntime.SourceEmitterStep y=new SolumVfxRuntime.SourceEmitterStep(18,
                new SolumVfxBirthProgram[]{sourceState,rate},publisher);
            x.step(17,0,.03f);y.step(18,0,.07f);
            if(Math.abs(x.read(SolumVfxBirthProgram.Field.EMITTER_AGE,0)-.13f)>1e-6
                    || Math.abs(y.read(SolumVfxBirthProgram.Field.EMITTER_AGE,0)-.17f)>1e-6)
                throw new AssertionError("component emitter state alias");
            try{x.step(18,1,.04f);throw new AssertionError("foreign emitter component");}
                catch(IllegalStateException expectedFailure){}
            try{x.step(17,0,.04f);throw new AssertionError("duplicate emitter frame");}
                catch(IllegalStateException expectedFailure){}
            float committedAge=x.read(SolumVfxBirthProgram.Field.EMITTER_AGE,0);fail[0]=true;
            try{x.step(17,1,.04f);throw new AssertionError("invalid emitter current input");}
                catch(IllegalStateException expectedFailure){}
            if(x.committedFrame()!=0 || x.read(SolumVfxBirthProgram.Field.EMITTER_AGE,0)!=committedAge)
                throw new AssertionError("failed emitter stage committed");
            fail[0]=false;x.step(17,1,.04f);x.step(17,2,.031f);
            if(x.read(SolumVfxBirthProgram.Field.EMITTER_SPAWN_COUNT,0)!=1 || y.committedFrame()!=0)
                throw new AssertionError("source emitter ordered count");
            stateReceipt.put("component_transaction","PASS_TWO_CONTROLLED_COMPONENTS")
                .put("world_current_publisher","NOT_BOUND");
        }
        return new JSONObject().put("status","PASS").put("counts",counts).put("remainder",remainder)
            .put("instructions",p.getJSONArray("instructions").length()).put("current_inputs","CONTROLLED")
            .put("source_emitter_state",stateReceipt==null?JSONObject.NULL:stateReceipt)
            .put("component_scheduler","NOT_RUN");
    }
    private static String sha256(String path) throws Exception {
        return sha256(Files.readAllBytes(Paths.get(path)));
    }
    private static String sha256(byte[] bytes) throws Exception {
        byte[] digest=java.security.MessageDigest.getInstance("SHA-256").digest(bytes);
        StringBuilder text=new StringBuilder(64);for(byte value:digest)text.append(String.format(java.util.Locale.ROOT,"%02x",value&255));
        return text.toString();
    }
    /** All active caller bodies through the real Android JSON adapter. Explicit
     * unit inputs; not component scheduling, rendering or original RNG parity. */
    private static void sourceStageBatch(String packetPath,String sourcePath,String nativePath) throws Exception {
        byte[] packetBytes=Files.readAllBytes(Paths.get(packetPath)),sourceBytes=Files.readAllBytes(Paths.get(sourcePath)),
            nativeBytes=Files.readAllBytes(Paths.get(nativePath));
        String packetHash=sha256(packetBytes),sourceHash=sha256(sourceBytes),nativeHash=sha256(nativeBytes);
        JSONObject packet=new JSONObject(new String(packetBytes,StandardCharsets.UTF_8));
        JSONObject source=new JSONObject(new String(sourceBytes,StandardCharsets.UTF_8));
        JSONObject nativeCurves=new JSONObject(new String(nativeBytes,StandardCharsets.UTF_8));
        JSONObject stages=packet.getJSONObject("particle_stage_preflight");JSONArray rows=stages.getJSONArray("rows");
        JSONArray order=packet.getJSONArray("emitter_binding_order");
        String rootHash=source.getJSONObject("source").getString("sha256");
        if(rows.length()<1 || rows.length()>32 || rows.length()!=order.length()
                || rows.length()!=stages.getInt("required_enabled_emitters")
                || !rootHash.equals(packet.getJSONObject("source").getString("sha256"))
                || !rootHash.equals(stages.getString("source_root_sha256"))
                || !nativeHash.equals(stages.getString("native_curve_sha256")))
            throw new IllegalArgumentException("source_stage_batch_identity_or_coverage_mismatch");
        JSONArray calls=packet.getJSONObject("source_system_dispatch").getJSONArray("calls");int enabled=0;
        for(int i=0;i<calls.length();i++) {JSONObject call=calls.getJSONObject(i);
            if("EMITTER".equals(call.getString("kind")) && call.getBoolean("enabled")) {
                if(enabled>=order.length() || !call.getString("emitter").equals(order.getString(enabled++)))
                    throw new IllegalArgumentException("source_stage_batch_source_order_mismatch");
            }}
        if(enabled!=rows.length())throw new IllegalArgumentException("source_stage_batch_enabled_count_mismatch");
        // Constructor validation only: do not invoke unpublished world inputs.
        SolumVfxRuntime.SourceEmitterStep.CurrentInputs unavailable=(entity,frame,delta,state,context)->{
            throw new IllegalStateException("source_control_world_inputs_not_published_in_body_proof");};
        SolumVfxImportedSemanticAdapter.SourceControllerBundle control=
            SolumVfxImportedSemanticAdapter.sourceControllerBundle(packet,source);
        SolumVfxRuntime.SourceEmitterStep.CurrentInputs[] publishers=
            new SolumVfxRuntime.SourceEmitterStep.CurrentInputs[order.length()];
        java.util.Arrays.fill(publishers,unavailable);
        control.validateCurrentBindings(unavailable,publishers);
        int controlRejects=0;
        String first=order.getString(0),second=order.getString(1);
        order.put(0,second);
        try {SolumVfxImportedSemanticAdapter.sourceControllerBundle(packet,source);
            throw new AssertionError("source_control_duplicate_accepted");
        } catch(IllegalArgumentException expected) {
            if(!"imported_source_control_bundle_duplicate".equals(expected.getMessage()))throw expected;
            controlRejects++;
        } finally {order.put(0,first);}
        order.put(0,second);order.put(1,first);
        try {SolumVfxImportedSemanticAdapter.sourceControllerBundle(packet,source);
            throw new AssertionError("source_control_wrong_order_accepted");
        } catch(IllegalArgumentException expected) {
            if(!"imported_source_control_bundle_order".equals(expected.getMessage()))throw expected;
            controlRejects++;
        } finally {order.put(0,first);order.put(1,second);}
        publishers[publishers.length-1]=null;
        try {control.validateCurrentBindings(unavailable,publishers);
            throw new AssertionError("source_control_missing_publisher_accepted");
        } catch(IllegalArgumentException expected) {controlRejects++;}
        HashMap<String,com.solum.engine.runtime.authoring.SolumCurveAssetV1.NativeLookup> lookups=sourceCurveLookups(nativeCurves);
        JSONArray receipts=new JSONArray();int rejects=0;
        for(int i=0;i<rows.length();i++) {
            JSONObject row=rows.getJSONObject(i);String emitter=order.getString(i);
            if(!emitter.equals(row.getString("emitter")) || !"STAGES_LOWERED".equals(row.getString("status")))
                throw new IllegalArgumentException("source_stage_batch_body_not_complete");
            JSONObject spawn=row.getJSONObject("spawn"),update=row.getJSONObject("update");
            SolumVfxBirthProgram birth=SolumVfxImportedSemanticAdapter.sourceSpawnResidual(spawn,source,emitter);
            SolumVfxBirthProgram step=SolumVfxImportedSemanticAdapter.sourceUpdateResidual(update,source,emitter);
            SolumVfxBirthProgram.Context c=new SolumVfxBirthProgram.Context();c.available=true;c.gpu=birth.gpu;
            c.threadId=7;c.tickCounter=13;c.cpuSeed=823;c.cpuLane=0;
            c.setCurrentOwnerFilamentTransform(new float[]{1,0,0,0,0,1,0,0,0,0,1,0,0,0,0,1});
            c.currentCurveResolver=lookups::get;
            SolumVfxBirthProgram.Workspace w=new SolumVfxBirthProgram.Workspace();
            SolumVfxBirthProgram.State state=new SolumVfxBirthProgram.State(),initial=new SolumVfxBirthProgram.State();
            birth.execute(c,w,state);initial.copyFrom(state);c.currentParticleState=state;c.initialParticleState=initial;
            c.currentStepDeltaSeconds=.05f;
            for(int frame=0;frame<40;frame++){step.execute(c,w,state);c.tickCounter++;}
            JSONObject outputs=new JSONObject(),fields=update.getJSONObject("fields");java.util.Iterator<String> names=fields.keys();
            while(names.hasNext()){String name=names.next();SolumVfxBirthProgram.Field field=SolumVfxBirthProgram.Field.source(name);
                JSONArray values=new JSONArray();for(int channel=0;channel<field.width;channel++) {
                    float value=state.get(field,channel);if(!Float.isFinite(value))throw new AssertionError("nonfinite stage output "+name);
                    values.put(value);
                }outputs.put(name,values);
            }
            JSONObject stale=new JSONObject(spawn.toString()).put("source_sha256",new String(new char[64]).replace('\0','0'));
            try{SolumVfxImportedSemanticAdapter.sourceSpawnResidual(stale,source,emitter);throw new AssertionError("stale source admitted");}
            catch(IllegalArgumentException expected){rejects++;}
            receipts.put(new JSONObject().put("emitter",emitter).put("spawn_instructions",spawn.getJSONArray("instructions").length())
                .put("update_instructions",update.getJSONArray("instructions").length()).put("update_steps",40).put("outputs",outputs));
        }
        if(!packetHash.equals(sha256(packetPath)) || !sourceHash.equals(sha256(sourcePath)) || !nativeHash.equals(sha256(nativePath)))
            throw new IllegalArgumentException("source_stage_batch_input_mutated_during_proof");
        JSONObject receipt=new JSONObject().put("gate","ALL_ENABLED_SOURCE_PARTICLE_BODIES_ANDROID_ADAPTER")
            .put("status","PASS").put("packet_sha256",packetHash).put("source_document_sha256",sourceHash)
            .put("native_curves_sha256",nativeHash).put("enabled_emitters",enabled).put("negative_rejects",rejects)
            .put("bodies",receipts).put("current_inputs","CONTROLLED_IDENTITY_OWNER_SEED823_LANE0")
            .put("system_controller_validated",1).put("emitter_controllers_validated",enabled)
            .put("production_controller_bundle_adapter",true).put("controller_negative_rejects",controlRejects)
            .put("scheduler","NOT_RUN").put("Filament","NOT_RUN").put("Vulkan","NOT_RUN").put("Mali_GPU","NOT_RUN")
            .put("full_effect_admitted",false).put("UE_parity",false);
        String classpath=System.getenv("CLASSPATH");
        if(classpath!=null && classpath.contains(":"))receipt.put("overlay_sha256",sha256(classpath.split(":",2)[0]));
        java.nio.file.Path parent=Paths.get(packetPath).toAbsolutePath().getParent();
        java.nio.file.Path temporary=Files.createTempFile(parent,"source-body-receipt-",".tmp");
        try {
            Files.write(temporary,(receipt.toString(2)+"\n").getBytes(StandardCharsets.UTF_8));
            try {Files.move(temporary,parent.resolve("source_particle_body_android_proof.json"),
                    java.nio.file.StandardCopyOption.ATOMIC_MOVE,java.nio.file.StandardCopyOption.REPLACE_EXISTING);}
            catch(java.nio.file.AtomicMoveNotSupportedException atomicMoveUnavailable) {Files.move(temporary,
                    parent.resolve("source_particle_body_android_proof.json"),java.nio.file.StandardCopyOption.REPLACE_EXISTING);}
        } finally {Files.deleteIfExists(temporary);}
        // Full outputs remain in bounded durable evidence; stdout stays compact.
        JSONObject compact=new JSONObject(receipt.toString());compact.remove("bodies");
        System.out.println(compact);
    }
    private static void sourceUpdate(String packetPath,String sourcePath,String emitter) throws Exception {
        JSONObject packet=new JSONObject(new String(Files.readAllBytes(Paths.get(packetPath)),StandardCharsets.UTF_8));
        if(!"solum.source-update-controlled-proof/v1".equals(packet.getString("schema")))
            throw new IllegalArgumentException("source_update_controlled_packet_schema");
        JSONObject p=packet.getJSONObject("program"),source=new JSONObject(new String(
            Files.readAllBytes(Paths.get(sourcePath)),StandardCharsets.UTF_8));
        SolumVfxBirthProgram program=SolumVfxImportedSemanticAdapter.sourceUpdateResidual(p,source,emitter);
        JSONObject inputs=packet.getJSONObject("controlled_initial_fields");
        if(inputs.length()>32)throw new IllegalArgumentException("controlled_input_budget");
        SolumVfxBirthProgram.Instruction[] code=new SolumVfxBirthProgram.Instruction[inputs.length()];
        SolumVfxBirthProgram.Field[] fields=new SolumVfxBirthProgram.Field[code.length];
        int[] registers=new int[code.length];java.util.Iterator<String> names=inputs.keys();int index=0;
        while(names.hasNext()) {
            String name=names.next();SolumVfxBirthProgram.Field field=SolumVfxBirthProgram.Field.source(name);
            JSONArray values=inputs.getJSONArray(name);if(values.length()!=field.width)throw new IllegalArgumentException("controlled_input_shape");
            double[] literal=new double[field.width];for(int k=0;k<literal.length;k++)literal[k]=values.getDouble(k);
            code[index]=new SolumVfxBirthProgram.Instruction(SolumVfxBirthProgram.Op.CONST,field.kind,field.width,new int[0],literal,0);
            fields[index]=field;registers[index]=index;index++;
        }
        // Explicit unit input publisher; not source emitter birth or admission.
        SolumVfxBirthProgram seed=new SolumVfxBirthProgram(program.gpu,program.localSpace,
            program.sourceSha256,null,code,fields,registers);
        boolean originalBirth=packet.has("original_birth_program");
        if(originalBirth) {
            seed=SolumVfxImportedSemanticAdapter.sourceSpawnResidual(
                packet.getJSONObject("original_birth_program"),source,emitter);
            if(seed.gpu!=program.gpu || seed.localSpace!=program.localSpace
                    || !seed.sourceSha256.equals(program.sourceSha256))
                throw new IllegalArgumentException("source_birth_update_pair_mismatch");
        }
        SolumVfxBirthProgram.Context context=new SolumVfxBirthProgram.Context();context.available=true;context.gpu=program.gpu;
        context.threadId=7;context.tickCounter=13;context.cpuSeed=823;
        context.setCurrentOwnerFilamentTransform(new float[]{1,0,0,0,0,1,0,0,0,0,1,0,0,0,0,1});
        SolumVfxBirthProgram.State state=new SolumVfxBirthProgram.State(),initial=new SolumVfxBirthProgram.State();
        SolumVfxBirthProgram.Workspace workspace=new SolumVfxBirthProgram.Workspace();seed.execute(context,workspace,state);initial.copyFrom(state);
        HashMap<String,com.solum.engine.runtime.authoring.SolumCurveAssetV1.NativeLookup> lookups=new HashMap<>();
        JSONObject resources=packet.getJSONObject("lookup_resources");if(resources.length()>16)throw new IllegalArgumentException("controlled_lookup_budget");
        names=resources.keys();while(names.hasNext()){String receiver=names.next();lookups.put(receiver,
            SolumVfxImportedSemanticAdapter.nativeCurveLookup(resources.getJSONObject(receiver)));}
        context.currentCurveResolver=lookups::get;context.currentParticleState=state;context.initialParticleState=initial;
        context.currentStepDeltaSeconds=.1f;program.execute(context,workspace,state);
        context.currentStepDeltaSeconds=.05f;program.execute(context,workspace,state);
        JSONObject outputs=new JSONObject();names=p.getJSONObject("fields").keys();int count=0;
        while(names.hasNext()) {String name=names.next();SolumVfxBirthProgram.Field field=SolumVfxBirthProgram.Field.source(name);
            JSONArray values=new JSONArray();for(int k=0;k<field.width;k++){float value=state.get(field,k);
                if(!Float.isFinite(value))throw new AssertionError("nonfinite source update:"+name);values.put(value);}
            outputs.put(name,values);count++;}
        int rejects=0;JSONObject stale=new JSONObject(p.toString());stale.put("source_sha256",new String(new char[64]).replace('\0','0'));
        try{SolumVfxImportedSemanticAdapter.sourceUpdateResidual(stale,source,emitter);throw new AssertionError("stale source accepted");}
        catch(IllegalArgumentException expected){rejects++;}
        try{SolumVfxImportedSemanticAdapter.sourceUpdateResidual(p,source,emitter+"_wrong");throw new AssertionError("wrong emitter accepted");}
        catch(IllegalArgumentException expected){rejects++;}
        try{SolumVfxImportedSemanticAdapter.sourceSpawnResidual(p,source,emitter);throw new AssertionError("Update accepted as Spawn");}
        catch(IllegalArgumentException expected){rejects++;}
        float age=state.get(SolumVfxBirthProgram.Field.AGE,0);context.currentCurveResolver=null;
        try{program.execute(context,workspace,state);throw new AssertionError("missing current receiver accepted");}
        catch(IllegalArgumentException expected){if(!expected.getMessage().contains("CURRENT_NATIVE_CURVE_RECEIVER_UNAVAILABLE"))throw expected;rejects++;}
        if(state.get(SolumVfxBirthProgram.Field.AGE,0)!=age)throw new AssertionError("source update failure not atomic");
        JSONObject emission=packet.has("source_rate_program")?sourceEmission(packet,source,emitter):null;
        JSONObject system=packet.has("source_system_program")?sourceSystem(packet,source):null;
        JSONObject bursts=packet.has("source_burst_programs")?sourceBursts(packet,source):null;
        System.out.println(new JSONObject().put("gate","ORIGINAL_SOURCE_UPDATE_ANDROID_ADAPTER").put("status","PASS")
            .put("source_identity",program.sourceIdentity).put("source_sha256",program.sourceSha256)
            .put("instructions",p.getJSONArray("instructions").length()).put("steps",2).put("fields",count)
            .put("negative_rejects",rejects).put("outputs",outputs).put("current_inputs","CONTROLLED_NOT_UE_CAPTURE")
            .put("source_birth",originalBirth?"ORIGINAL_SOURCE_BODY":"NOT_RUN")
            .put("source_emission_body",emission==null?JSONObject.NULL:emission)
            .put("source_system_body",system==null?JSONObject.NULL:system)
            .put("source_burst_bodies",bursts==null?JSONObject.NULL:bursts)
            .put("scheduler","NOT_RUN").put("Mali","NOT_RUN").put("full_effect_admitted",false));
    }
    /** Real Android JSON/import/executor boundary, controlled current inputs.
     * No renderer/GPU/original scheduler or full-effect admission claim. */
    private static void sourceSpawn(String programPath,String sourcePath,String emitter) throws Exception {
        JSONObject p=new JSONObject(new String(Files.readAllBytes(Paths.get(programPath)),StandardCharsets.UTF_8));
        JSONObject source=new JSONObject(new String(Files.readAllBytes(Paths.get(sourcePath)),StandardCharsets.UTF_8));
        SolumVfxBirthProgram program=SolumVfxImportedSemanticAdapter.sourceSpawnResidual(p,source,emitter);
        SolumVfxBirthProgram.Context context=new SolumVfxBirthProgram.Context();
        context.available=true;context.gpu=program.gpu;context.threadId=7;context.tickCounter=13;context.cpuSeed=823;
        context.setCurrentOwnerFilamentTransform(new float[]{1,0,0,0,0,1,0,0,0,0,1,0,1,2,3,1});
        SolumVfxBirthProgram.State state=new SolumVfxBirthProgram.State();
        SolumVfxBirthProgram.Workspace workspace=new SolumVfxBirthProgram.Workspace();
        program.execute(context,workspace,state);
        JSONObject outputs=new JSONObject();java.util.Iterator<String> fields=p.getJSONObject("fields").keys();int count=0;
        while(fields.hasNext()) {
            String name=fields.next();SolumVfxBirthProgram.Field field=SolumVfxBirthProgram.Field.source(name);
            JSONArray values=new JSONArray();
            for(int i=0;i<field.width;i++) {
                float value=state.get(field,i);if(!Float.isFinite(value))throw new AssertionError("nonfinite source field:"+name);
                values.put(value);
            }
            outputs.put(name,values);count++;
        }
        int rejects=0;
        JSONObject stale=new JSONObject(p.toString());stale.put("source_sha256",new String(new char[64]).replace('\0','0'));
        try{SolumVfxImportedSemanticAdapter.sourceSpawnResidual(stale,source,emitter);throw new AssertionError("stale source admitted");}
        catch(IllegalArgumentException expected){rejects++;}
        try{SolumVfxImportedSemanticAdapter.sourceSpawnResidual(p,source,emitter+"_wrong");throw new AssertionError("wrong emitter admitted");}
        catch(IllegalArgumentException expected){rejects++;}
        float old=state.get(SolumVfxBirthProgram.Field.POSITION,0);context.ownerMatricesAvailable=false;
        try{program.execute(context,workspace,state);throw new AssertionError("missing current matrices admitted");}
        catch(IllegalArgumentException expected){rejects++;}
        if(state.get(SolumVfxBirthProgram.Field.POSITION,0)!=old)throw new AssertionError("atomic failure violated");
        JSONObject receipt=new JSONObject().put("gate","ORIGINAL_SOURCE_SPAWN_ANDROID_ADAPTER")
            .put("status","PASS").put("source_identity",p.getString("source_identity"))
            .put("source_sha256",p.getString("source_sha256")).put("fields",count)
            .put("negative_rejects",rejects).put("outputs",outputs)
            .put("current_inputs","CONTROLLED_NOT_UE_CAPTURE").put("update","NOT_RUN")
            .put("Mali","NOT_RUN").put("full_effect_admitted",false);
        System.out.println(receipt.toString());
    }

    private static final class Current implements SolumVfxRuntime.OwnerCurrentDataSource {
        final HashMap<String,Integer> axes=new HashMap<>();
        double offset;
        boolean write=true;
        double coordinate(int axis) { return 100.1234567890123+axis*111.111111111111+offset; }
        public boolean accepts(String pin,SolumVfxRuntime.OwnerDataKind kind) {
            return axes.containsKey(pin) && kind==SolumVfxRuntime.OwnerDataKind.DOUBLE;
        }
        public void read(String pin,SolumVfxRuntime.OwnerDataCell target) {
            if(write)target.scalar(coordinate(axes.get(pin)));
        }
    }
    public static void main(String[] args) {
        try { execute(args); }
        catch(Throwable failure) {
            // app_process has no Activity context; RuntimeInit may itself fail
            // reporting the original exception through Binder. Preserve the
            // causal boundary before exiting instead of losing it as exit137.
            try {
                JSONObject receipt=new JSONObject().put("status","FAIL")
                    .put("OWNER","SolumVfxOwnerDataProof")
                    .put("REASON_CODE",failure.getClass().getSimpleName())
                    .put("INPUT_STATE",args.length==0?"NO_ARGUMENTS":args[0])
                    .put("EXPECTED","strict source import/execution")
                    .put("ACTUAL",String.valueOf(failure.getMessage()))
                    .put("ACTION_TAKEN","EXIT_WITHOUT_PARITY_CREDIT");
                System.err.println(receipt);
                if(args.length>1 && ("--source-controller-native".equals(args[0]) || "--source-controller-gpu-native".equals(args[0]) || "--source-stage-batch".equals(args[0]))) {
                    String classpath=System.getenv("CLASSPATH");
                    if(classpath!=null && classpath.contains(":"))receipt.put("overlay_sha256",sha256(classpath.split(":",2)[0]));
                    receipt.put("packet_sha256",sha256(args[1]));
                    java.nio.file.Path parent=Paths.get(args[1]).toAbsolutePath().getParent();
                    java.nio.file.Path temporary=Files.createTempFile(parent,"source-failure-",".tmp");
                    try {Files.write(temporary,(receipt.toString(2)+"\n").getBytes(StandardCharsets.UTF_8));
                        Files.move(temporary,parent.resolve("source_execution_last_failure.json"),
                            java.nio.file.StandardCopyOption.REPLACE_EXISTING,java.nio.file.StandardCopyOption.ATOMIC_MOVE);
                    } finally {Files.deleteIfExists(temporary);}
                }
            } catch(Throwable diagnosticFailure) {
                System.err.println("SolumVfxOwnerDataProof failure: "+failure.getClass().getName());
            }
            System.exit(1);
        }
    }
    private static void execute(String[] args) throws Exception {
        if(args.length==4 && "--source-stage-batch".equals(args[0])) {sourceStageBatch(args[1],args[2],args[3]);return;}
        if((args.length==4 || args.length==5) && "--source-controller-native".equals(args[0])) {
            sourceControllerNative(args[1],args[2],args[3],args.length==5?args[4]:null,null);
            if(args.length==5)sourceStageBatch(args[1],args[2],args[4]);
            return;
        }
        if(args.length==6 && "--source-controller-gpu-native".equals(args[0])) {
            sourceControllerNative(args[1],args[2],args[3],args[4],args[5]);return;
        }
        if(args.length==4 && "--source-update".equals(args[0])) {sourceUpdate(args[1],args[2],args[3]);return;}
        if(args.length==4 && "--source-spawn".equals(args[0])) {
            sourceSpawn(args[1],args[2],args[3]);
            return;
        }
        JSONObject packet=new JSONObject(new String(Files.readAllBytes(Paths.get(args[0])),StandardCharsets.UTF_8));
        if(args.length==2) {
            JSONObject scalars=new JSONObject(new String(Files.readAllBytes(Paths.get(args[1])),StandardCharsets.UTF_8));
            JSONArray owners=packet.getJSONArray("bindings");int creations=0,rejected=0;
            for(int i=0;i<owners.length();i++) {
                JSONObject source=owners.getJSONObject(i);
                SolumFilamentVfxMaterialScalars.NativeCreationCall[] calls=
                    SolumVfxImportedSemanticAdapter.ownerMaterialCreationCalls(source,scalars);
                creations+=calls.length;
                if(calls.length==0)continue;
                JSONObject changed=new JSONObject(source.toString());changed.put("source_program_sha256",new String(new char[64]).replace('\0','0'));
                try {SolumVfxImportedSemanticAdapter.ownerMaterialCreationCalls(changed,scalars);throw new AssertionError("accepted stale source revision");}
                catch(IllegalArgumentException expected){rejected++;}
                changed=new JSONObject(source.toString());JSONArray nodes=changed.getJSONArray("data_contracts");
                for(int n=0;n<nodes.length();n++)if(calls[0].node.equals(nodes.getJSONObject(n).getString("node"))) {
                    JSONArray pins=nodes.getJSONObject(n).getJSONArray("pins");
                    for(int p=0;p<pins.length();p++)if("CreationFlags".equals(pins.getJSONObject(p).getString("name")))
                        pins.getJSONObject(p).put("default_value","Transient");
                }
                try {SolumVfxImportedSemanticAdapter.ownerMaterialCreationCalls(changed,scalars);throw new AssertionError("accepted unsupported creation flags");}
                catch(IllegalArgumentException expected){rejected++;}
                changed=new JSONObject(source.toString());JSONArray routes=changed.getJSONArray("routes");
                for(int r=0;r<routes.length();r++)if(calls[0].then.equals(routes.getJSONObject(r).getString("output")))
                    routes.getJSONObject(r).put("targets",new JSONArray());
                try {SolumVfxImportedSemanticAdapter.ownerMaterialCreationCalls(changed,scalars);throw new AssertionError("accepted unlinked original assignment");}
                catch(IllegalArgumentException expected){rejected++;}
            }
            if(creations!=scalars.getJSONArray("bindings").length() || rejected!=creations*3)
                throw new AssertionError("source MID factory coverage mismatch");
            System.out.println("SOURCE_MID_ADAPTER_PASS ORIGINAL_CREATIONS="+creations+" NEGATIVE_REJECTS="+rejected);
        }
        JSONArray owners=packet.getJSONArray("bindings");int vectorCount=0,addCount=0;
        int memberOutputs=0,factoryOutputs=0,setterCalls=0;
        for(int b=0;b<owners.length();b++) {
            JSONObject binding=owners.getJSONObject(b);JSONArray nodes=binding.getJSONArray("data_contracts");
            try(SolumVfxRuntime.OwnerInstanceData instance=SolumVfxImportedSemanticAdapter.ownerInstanceData(binding)) {
                for(int n=0;n<nodes.length();n++) {
                    JSONObject node=nodes.getJSONObject(n);JSONObject member=node.optJSONObject("member_binding");
                    boolean authored=member!=null && "CURRENT_AUTHORED_MEMBER".equals(member.optString("kind"));
                    boolean factory="CreateDynamicMaterialInstance".equals(node.optString("operation"));
                    if(!authored && !factory)continue;
                    JSONArray data=node.getJSONArray("pins");
                    for(int p=0;p<data.length();p++) {
                        JSONObject pin=data.getJSONObject(p);
                        if(!"OUTPUT".equals(pin.getString("direction")))continue;
                        String category=pin.getJSONObject("type").getJSONObject("PinCategory").getString("value_ue_text");
                        if(!"object".equals(category))continue;
                        String id=pin.getString("identity");
                        if(!instance.accepts(id,SolumVfxRuntime.OwnerDataKind.OBJECT))throw new AssertionError("source current output not bound:"+id);
                        String identity=authored?member.getJSONObject("declaration").getString("VarGuid").toUpperCase(java.util.Locale.ROOT):id;
                        Object value=new Object();instance.publishReference(identity,value);
                        try(SolumVfxRuntime.BoundOwnerData reader=SolumVfxImportedSemanticAdapter.ownerData(binding,new String[]{id},instance)) {
                            reader.beginInvocation();if(reader.read(id).reference()!=value)throw new AssertionError("source member identity lost");
                        }
                        if(authored)memberOutputs++;else factoryOutputs++;
                    }
                }
                SolumVfxRuntime.OwnerVariableSetActions setters=SolumVfxImportedSemanticAdapter.ownerVariableSetActions(
                    binding,instance,instance,new SolumVfxRuntime.OwnerExecutionPort() {
                        public boolean accepts(String n,String o,String i) {return false;}
                        public void execute(String n,String o,String i,SolumVfxRuntime.BoundOwnerExecution e) {
                            throw new AssertionError("diagnostic did not admit other source operations");
                        }
                    });
                JSONArray inputs=binding.getJSONArray("inputs");
                for(int i=0;i<inputs.length();i++) {
                    JSONObject input=inputs.getJSONObject(i);
                    if("K2Node_VariableSet".equals(input.getString("operation")) && setters.accepts(
                            input.getString("node"),input.getString("operation"),input.getString("input"))) {
                        String nodeId=input.getString("node"),then=null,getter=null,valueInput=null;
                        for(int n=0;n<nodes.length();n++) {
                            JSONObject node=nodes.getJSONObject(n);
                            if(!nodeId.equals(node.getString("node")))continue;
                            String name=node.getJSONObject("member_binding").getJSONObject("declaration")
                                .getString("VarName").replace("\"","");
                            JSONArray data=node.getJSONArray("pins");
                            for(int p=0;p<data.length();p++) {
                                JSONObject pin=data.getJSONObject(p);
                                if("OUTPUT".equals(pin.getString("direction")))getter=pin.getString("identity");
                                if(name.equals(pin.getString("name")) && "INPUT".equals(pin.getString("direction")))valueInput=pin.getString("identity");
                            }
                        }
                        JSONArray routes=binding.getJSONArray("routes");
                        for(int r=0;r<routes.length();r++)if(routes.getJSONObject(r).getString("output").startsWith(nodeId+":"))
                            then=routes.getJSONObject(r).getString("output");
                        if(then==null || getter==null || valueInput==null)throw new AssertionError("source setter boundary missing");
                        // One isolated original setter. Native factory inputs are
                        // controlled objects above; full source graph NOT launched.
                        try(SolumVfxRuntime.BoundOwnerData reader=SolumVfxImportedSemanticAdapter.ownerData(binding,
                                new String[]{valueInput,getter},instance)) {
                            reader.beginInvocation();Object expected=reader.read(valueInput).reference();
                            try(SolumVfxRuntime.BoundOwnerExecution owner=new SolumVfxRuntime.BoundOwnerExecution(
                                    new SolumVfxRuntime.OwnerExecutionInput[]{new SolumVfxRuntime.OwnerExecutionInput(
                                        input.getString("input"),nodeId,"K2Node_VariableSet",null)},
                                    new SolumVfxRuntime.OwnerExecutionRoute[]{
                                        new SolumVfxRuntime.OwnerExecutionRoute("DiagnosticStart",new String[]{input.getString("input")}),
                                        new SolumVfxRuntime.OwnerExecutionRoute(then,new String[0])},setters)) {
                                owner.resume("DiagnosticStart");reader.beginInvocation();
                                if(reader.read(getter).reference()!=expected)throw new AssertionError("original setter did not update its original getter");
                            }
                        }
                        setterCalls++;
                    }
                }
                setters.invalidated();
            }
            HashMap<String,JSONObject> pins=new HashMap<>(),operations=new HashMap<>();Current current=new Current();
            java.util.ArrayList<String> roots=new java.util.ArrayList<>();
            for(int n=0;n<nodes.length();n++) {
                JSONObject node=nodes.getJSONObject(n);JSONArray data=node.getJSONArray("pins");
                String operation=node.optString("operation","");
                for(int p=0;p<data.length();p++) {
                    JSONObject pin=data.getJSONObject(p);String id=pin.getString("identity");
                    pins.put(id,pin);operations.put(id,node);
                    if("K2_GetActorLocation".equals(operation) && "OUTPUT".equals(pin.getString("direction"))) {
                        String name=pin.getString("name");
                        for(int axis=0;axis<3;axis++)if(name.equals("ReturnValue_"+"XYZ".charAt(axis)))current.axes.put(id,axis);
                    }
                    if(("MakeVector".equals(operation)||"Add_DoubleDouble".equals(operation))
                            && "ReturnValue".equals(pin.getString("name")))roots.add(id);
                }
            }
            if(roots.isEmpty())continue;
            try(SolumVfxRuntime.BoundOwnerData data=SolumVfxImportedSemanticAdapter.ownerData(
                    binding,roots.toArray(new String[0]),current)) {
                for(double offset:new double[]{0,800.0123456789}) {
                    current.offset=offset;data.beginInvocation();
                    for(String root:roots) {
                        JSONObject node=operations.get(root);boolean vector=node.getString("operation").equals("MakeVector");
                        // Independent source-pin expectation, not resolver instructions.
                        if(vector)for(int axis=0;axis<3;axis++) {
                            String id=input(node,"XYZ".substring(axis,axis+1));
                            near(data.read(root).number(axis),expectedInput(id,pins,operations,current));
                        } else near(data.read(root).number(0),
                            expectedInput(input(node,"A"),pins,operations,current)
                            +expectedInput(input(node,"B"),pins,operations,current));
                    }
                }
                current.write=false;data.beginInvocation();
                try {data.read(roots.get(0));throw new AssertionError("missing current input reused previous value");}
                catch(IllegalStateException expected) { }
            }
            for(String root:roots)if(operations.get(root).getString("operation").equals("MakeVector"))vectorCount++;else addCount++;
        }
        if(vectorCount!=3 || addCount!=2)throw new AssertionError("source intrinsic closure changed: "+vectorCount+"/"+addCount);
        if(memberOutputs==0 || factoryOutputs!=6 || setterCalls!=6)throw new AssertionError("source member/factory/setter closure changed:"+memberOutputs+"/"+factoryOutputs+"/"+setterCalls);
        System.out.println("OWNER_SOURCE_DATA_ADAPTER_PASS vectors="+vectorCount+" adds="+addCount
            +" memberOutputs="+memberOutputs+" factoryOutputs="+factoryOutputs+" authoredSetterCalls="+setterCalls
            +" currentTransitions=2 missingInputRejected=true DEVICE_GPU_EXECUTION=NOT_RUN");
    }
    private static void near(double a,double b) {
        if(Math.abs(a-b)>1e-10)throw new AssertionError(a+" != "+b);
    }
    private static String input(JSONObject operation,String name) throws Exception {
        JSONArray pins=operation.getJSONArray("pins");
        for(int i=0;i<pins.length();i++) {
            JSONObject pin=pins.getJSONObject(i);
            if(name.equals(pin.getString("name")) && "INPUT".equals(pin.getString("direction")))return pin.getString("identity");
        }
        throw new AssertionError("source input missing: "+name);
    }
    private static double expectedInput(String id,HashMap<String,JSONObject> pins,
            HashMap<String,JSONObject> operations,Current current) throws Exception {
        JSONObject pin=pins.get(id);JSONArray links=pin.getJSONArray("linked_owner_pin_guids");
        if(links.length()==0)return Double.parseDouble(pin.getString("default_value"));
        if(links.length()!=1)throw new AssertionError("ambiguous source input");
        String output=links.getString(0);Integer axis=current.axes.get(output);
        if(axis!=null)return current.coordinate(axis);
        JSONObject source=operations.get(output);
        if(!"Add_DoubleDouble".equals(source.getString("operation")))throw new AssertionError("unexpected source producer");
        return expectedInput(input(source,"A"),pins,operations,current)+expectedInput(input(source,"B"),pins,operations,current);
    }
}
