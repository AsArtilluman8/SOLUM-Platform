package com.solum.engine.vfx;

import android.content.res.AssetManager;
import android.os.Handler;
import android.os.HandlerThread;
import com.google.android.filament.*;
import org.json.*;
import java.nio.*;
import java.nio.file.*;
import java.nio.charset.StandardCharsets;
import java.util.Arrays;
import static com.google.android.filament.SolumVfxVertexPortProof.*;

/** Exercises the production compiled-recipe/presenter path, not raw shader
 * creation. Original SOURCE particle bodies; synthetic explicit coarse inputs.
 * Does NOT certify donor appearance or full ComponentTree lifecycle wiring. */
public final class SolumVfxB1AppProof {
    private static void need(boolean yes,String reason){if(!yes)throw new AssertionError(reason);}
    private interface Checked {void run()throws Exception;}
    private static void rejected(Checked check,String expected)throws Exception {
        boolean rejected=false;
        try{check.run();}catch(IllegalArgumentException|IllegalStateException error){
            need(String.valueOf(error.getMessage()).contains(expected),"WRONG_REJECT:"+error.getMessage());rejected=true;
        }
        need(rejected,"EXPECTED_REJECT:"+expected);
    }
    private static byte[] read(Path root,JSONObject files,String name)throws Exception {
        byte[] bytes=Files.readAllBytes(root.resolve(name));
        need(SolumVfxProjectResources.sha256(bytes).equals(files.getString(name)),"FIXTURE_HASH_"+name);return bytes;
    }
    private static SolumVfxBirthProgram.Instruction literal(double value,SolumVfxBirthProgram.Kind kind) {
        return new SolumVfxBirthProgram.Instruction(SolumVfxBirthProgram.Op.CONST,kind,1,new int[0],new double[]{value},0);
    }
    private static SolumVfxBirthProgram.Instruction current(SolumVfxBirthProgram.Field field) {
        return new SolumVfxBirthProgram.Instruction(SolumVfxBirthProgram.Op.CURRENT_PARTICLE_FIELD,field.kind,field.width,new int[0],null,field.ordinal());
    }
    private static final class Inputs implements SolumVfxBirthProgram.ContextProvider {
        final int entity;
        final SolumVfxRuntime.SourceEmitterStep emitter;
        final boolean componentMode;
        final SolumFilamentVfxComponentTree.SourceComponent component;
        final float[] world=new float[16],previousNativeOwner=new float[3];
        boolean primeOwner;
        int count,state,tick;long frame;float delta;
        Inputs(int entity,String identity,String sha) {
            this(entity,identity,sha,null);
        }
        Inputs(int entity,String identity,String sha,SolumFilamentVfxComponentTree.SourceComponent component) {
            this.entity=entity;
            this.component=component;
            componentMode=component!=null;
            SolumVfxBirthProgram body=new SolumVfxBirthProgram(false,false,sha,null,
                new SolumVfxBirthProgram.Instruction[]{current(SolumVfxBirthProgram.Field.ENGINE_OWNER_EXECUTION_STATE),
                    current(SolumVfxBirthProgram.Field.ENGINE_EMITTER_PARTICLE_COUNT),literal(.01,SolumVfxBirthProgram.Kind.FLOAT),literal(17,SolumVfxBirthProgram.Kind.INT)},
                new SolumVfxBirthProgram.Field[]{SolumVfxBirthProgram.Field.EMITTER_EXECUTION_STATE,
                    SolumVfxBirthProgram.Field.EMITTER_BURST_COUNT,SolumVfxBirthProgram.Field.EMITTER_BURST_INTERVAL,
                    SolumVfxBirthProgram.Field.EMITTER_BURST_INTERP_START,SolumVfxBirthProgram.Field.EMITTER_BURST_GROUP},
                new int[]{0,1,2,2,3},true,identity+".EmitterUpdateScript");
            SolumVfxRuntime.SourceEmitterStep.CurrentInputs publisher=(owner,f,dt,dst,ctx)->{
                dst.publishExternalScalar(SolumVfxBirthProgram.Field.ENGINE_OWNER_EXECUTION_STATE,state);
                dst.publishExternalScalar(SolumVfxBirthProgram.Field.ENGINE_EMITTER_PARTICLE_COUNT,count);
                ctx.available=true;
            };
            if(component==null)emitter=new SolumVfxRuntime.SourceEmitterStep(entity,new SolumVfxBirthProgram[]{body},publisher);
            else {
                String asset=identity.substring(0,identity.lastIndexOf('.'));
                SolumVfxBirthProgram system=new SolumVfxBirthProgram(false,false,sha,null,
                    new SolumVfxBirthProgram.Instruction[]{current(SolumVfxBirthProgram.Field.ENGINE_OWNER_EXECUTION_STATE),
                        literal(0,SolumVfxBirthProgram.Kind.INT),literal(0,SolumVfxBirthProgram.Kind.FLOAT),
                        literal(1,SolumVfxBirthProgram.Kind.FLOAT),literal(0,SolumVfxBirthProgram.Kind.BOOL)},
                    new SolumVfxBirthProgram.Field[]{SolumVfxBirthProgram.Field.SYSTEM_EXECUTION_STATE,SolumVfxBirthProgram.Field.SYSTEM_EXECUTION_SOURCE,
                        SolumVfxBirthProgram.Field.SYSTEM_AGE,SolumVfxBirthProgram.Field.SYSTEM_LOOPED_AGE,
                        SolumVfxBirthProgram.Field.SYSTEM_LOOP_DURATION,SolumVfxBirthProgram.Field.SYSTEM_LOOP_DELAY,
                        SolumVfxBirthProgram.Field.SYSTEM_LOOP_COUNT,SolumVfxBirthProgram.Field.SYSTEM_NORMALIZED_LOOP_AGE,
                        SolumVfxBirthProgram.Field.SYSTEM_COMPLETE_ON_INACTIVE},new int[]{0,1,2,2,3,2,1,2,4},true,asset+".SystemUpdateScript");
                component.bindSourceSpawnUpdatePolicy(true);
                component.bindSourceSystemStage(new SolumVfxBirthProgram[]{system},(owner,f,dt,dst,ctx)->{
                    dst.publishExternalScalar(SolumVfxBirthProgram.Field.ENGINE_OWNER_EXECUTION_STATE,state);ctx.available=true;
                });
                emitter=component.bindSourceEmitterStage(new SolumVfxBirthProgram[]{body},publisher);
            }
        }
        void step(long frame,int tick,int count,int state,float delta) {
            this.frame=frame;this.tick=tick;this.count=count;this.state=state;this.delta=delta;
            primeOwner=emitter.committedFrame()<0;
            if(!componentMode)emitter.step(entity,frame,delta);
        }
        public boolean supportsSourceParticleDispatch(){return true;}
        public SolumVfxRuntime.SourceEmitterStep currentSourceEmitter(SolumVfxBirthProgram birth,long frame,int layer){need(frame==this.frame,"CONTROLLER_STALE");return emitter;}
        public void prepareSourceGpuInputs(SolumVfxBirthProgram birth,SolumVfxBirthProgram update,long frame,int layer,
                float delta,SolumVfxBirthProgram.Context out,float[] previous) {
            need(frame==this.frame&&delta==this.delta,"SOURCE_INPUT_STALE");
            out.available=true;out.gpu=true;out.currentComponentNativeEntity=entity;out.currentStepDeltaSeconds=delta;
            out.tickCounter=tick;out.threadId=0;out.ownerX=10;out.ownerY=20;out.ownerZ=30;
            for(double[] matrix:new double[][]{out.ownerLocalToWorld,out.ownerWorldToLocal,out.ownerLocalToWorldNoScale,out.ownerWorldToLocalNoScale}) {
                Arrays.fill(matrix,0);for(int i=0;i<4;i++)matrix[i*5]=1;
            }
            out.ownerMatricesAvailable=true;Arrays.fill(previous,0);if(!componentMode&&tick!=19){previous[0]=10;previous[1]=20;previous[2]=30;}
            if(component!=null) {
                component.readCurrentWorldTransform(world);out.setCurrentOwnerFilamentTransform(world);
                previous[0]=primeOwner?(float)out.ownerX:previousNativeOwner[0];
                previous[1]=primeOwner?(float)out.ownerY:previousNativeOwner[1];
                previous[2]=primeOwner?(float)out.ownerZ:previousNativeOwner[2];
                previousNativeOwner[0]=(float)out.ownerX;previousNativeOwner[1]=(float)out.ownerY;previousNativeOwner[2]=(float)out.ownerZ;
            }
        }
        public void prepare(SolumVfxBirthProgram program,long frame,int layer,int slot,float generation,float birthAge,
                float x,float y,float z,SolumVfxBirthProgram.Context out){throw new AssertionError("JAVA_PARTICLE_PATH_USED");}
    }
    private static JSONObject componentPlan(String asset,String sha)throws Exception {
        // Explicit synthetic topology fixture for wiring, NOT a fabricated UE
        // Actor extraction receipt. Actual imported particle asset remains fixed.
        JSONArray matrix=new JSONArray();for(int i=0;i<16;i++)matrix.put(i%5==0?1:0);
        JSONObject row=new JSONObject().put("node","root").put("member_name","Niagara")
            .put("member_guid","11111111111111111111111111111111").put("native_class","/Script/Niagara.NiagaraComponent")
            .put("class","NiagaraComponent").put("parent_node",JSONObject.NULL).put("attach_socket",JSONObject.NULL)
            .put("relative_pose",new JSONObject().put("status","VERIFIED_SOURCE_RELATIVE_ONLY")
                .put("source_revision",SolumVfxSourceGpuProgramme.SOURCE_REVISION).put("renderer_column_major",matrix))
            .put("properties",new JSONObject().put("Asset",new JSONObject().put("object",asset)));
        return new JSONObject().put("schema","solum.vfx-blueprint-actor-plan/v1").put("status","BINDING_IR_ONLY")
            .put("source",new JSONObject().put("package","/SOLUM/B1/ExplicitMechanicalFixture")
                .put("engine","5.1.1-23901901 ++UE5+Release-5.1").put("sha256",sha))
            .put("construction",new JSONObject().put("status","VERIFIED_TOPOLOGY_ONLY")
                .put("roots",new JSONArray().put("root")).put("registration_order",new JSONArray().put("root")))
            .put("components",new JSONArray().put(row));
    }
    private static void dispatch(SolumFilamentHeroVfxPresenter presenter,SolumFilamentVfxBackend backend,
            SolumFilamentVfxBackend.HeroComponentResources component,SolumFilamentVfxComponentTree.SourceComponent source,
            SolumVfxHeroRequest request,long frame,float delta)throws Exception {
        if(component==null){
            presenter.publishSourceComponentTransform(sourceEntityForTest,frame,identityForTest);
            presenter.dispatch(new SolumVfxFrameContext(frame,delta,true),request,delta);return;
        }
        String deltaId=source.sourceDeltaInputId();
        SolumVfxFrameContext context=new SolumVfxFrameContext(frame,delta,true,null,viewX,0,viewZ,viewForwardX,0,viewForwardZ,0,1,0,0,0,0,
            (key,fallback)->key.equals(deltaId)?delta:fallback);
        backend.beginFrame(context);try{component.dispatch(request);}finally{backend.endFrame();}
    }
    private static int changed(byte[] image,byte[] base){int n=0;for(int i=0;i<image.length;i+=4){int d=0;for(int c=0;c<3;c++)d=Math.max(d,Math.abs((image[i+c]&255)-(base[i+c]&255)));if(d>16)n++;}return n;}
    private static double[] texturedCentroid(byte[] image,byte[] background) {
        // Same16/255 visibility threshold and >10 visible samples required
        // throughout this textured profile. The opaque port test's100-pixel
        // area assumption is not a bound on a sparse authored texture.
        double x=0,y=0;int count=0;
        for(int i=0;i<image.length;i+=4) {
            int delta=0;for(int c=0;c<3;c++)delta=Math.max(delta,Math.abs((image[i+c]&255)-(background[i+c]&255)));
            if(delta>16){x+=(i/4)%128;y+=(i/4)/128;count++;}
        }
        need(count>10,"TEXTURED_TRANSFORM_INSUFFICIENT_VISIBLE_SAMPLES:"+count);
        return new double[]{x/count,y/count};
    }
    private static int distinctParticles(byte[] image,byte[] background) {
        boolean[] visible=new boolean[128*128],seen=new boolean[128*128];int[] queue=new int[visible.length];
        for(int i=0;i<visible.length;i++)for(int c=0;c<3;c++)if(Math.abs((image[i*4+c]&255)-(background[i*4+c]&255))>16)visible[i]=true;
        int components=0;
        for(int start=0;start<visible.length;start++)if(visible[start]&&!seen[start]) {
            int head=0,tail=1;queue[0]=start;seen[start]=true;
            while(head<tail) {
                int pixel=queue[head++],x=pixel%128,y=pixel/128;
                for(int dy=-1;dy<=1;dy++)for(int dx=-1;dx<=1;dx++) {
                    int xx=x+dx,yy=y+dy;if(xx<0||xx>=128||yy<0||yy>=128)continue;int next=yy*128+xx;
                    if(visible[next]&&!seen[next]){seen[next]=true;queue[tail++]=next;}
                }
            }
            if(tail>20)components++;
        }
        return components;
    }
    private static int sourceEntityForTest;
    private static float viewX=0,viewZ=10,viewForwardX=0,viewForwardZ=-1;
    private static Object privateMember(Object owner,String name)throws Exception {
        java.lang.reflect.Field field=owner.getClass().getDeclaredField(name);field.setAccessible(true);return field.get(owner);
    }
    private static final float[] identityForTest={1,0,0,0,0,1,0,0,0,0,1,0,0,0,0,1};
    public static void main(String[] args)throws Exception {
        Thread.setDefaultUncaughtExceptionHandler((t,failure)->{failure.printStackTrace(System.err);System.err.flush();System.exit(1);});
        Path root=Paths.get(args[0]),out=Paths.get(args[1]);
        JSONObject manifest=new JSONObject(new String(Files.readAllBytes(root.resolve("manifest.json")),StandardCharsets.UTF_8)),files=manifest.getJSONObject("files");
        JSONObject receipt=new JSONObject().put("OWNER","SOLUM_VFX_B1_APP_PRESENTER").put("status","RUNNING")
            .put("gpu_executed",false).put("component_tree_proven",false).put("AAA",false).put("full_particle_java_readback",false)
            .put("backendRequested","VULKAN").put("java_particle_callback","FAIL_FAST_FORBIDDEN");
        Engine engine=null;Scene scene=null;Renderer renderer=null;View view=null;SwapChain swap=null;Material controlMaterial=null;int cameraId=0,sourceEntity=0;
        SolumFilamentHeroVfxPresenter presenter=null;AutoCloseable resources=null;
        boolean componentMode=args.length>3&&args[3].equals("component");
        boolean materialMode=manifest.optBoolean("authored_material_profile");
        boolean spriteMode=manifest.optBoolean("native_sprite_profile");
        SolumVfxSystem.RendererType primitive=spriteMode?SolumVfxSystem.RendererType.SPRITE:SolumVfxSystem.RendererType.MESH;
        need(!materialMode||componentMode,"MATERIAL_REQUIRES_COMPONENT_TREE");
        SolumVfxResourceCatalog.Resource textureResource=null,materialA=null,materialB=null;
        SolumFilamentVfxBackend backend=null;SolumFilamentVfxBackend.HeroComponentResources component=null;
        SolumFilamentVfxComponentTree.SourceComponent sourceComponent=null;SolumVfxRuntime.BoundOwnerExecution execution=null;
        SolumFilamentVfxComponentTree componentTree=null;
        HandlerThread thread=new HandlerThread("B1AppReadback");String action="COLD_ADMISSION";
        try {
            JSONObject selected=new JSONObject(new String(read(root,files,"selected_source.json"),StandardCharsets.UTF_8));
            String identity=manifest.getString("source_pair");JSONObject row=selected.getJSONObject("row"),source=selected.getJSONObject("source");
            SolumVfxBirthProgram birth=SolumVfxImportedSemanticAdapter.sourceSpawnResidual(row.getJSONObject("spawn"),source,identity);
            SolumVfxBirthProgram update=SolumVfxImportedSemanticAdapter.sourceUpdateResidual(row.getJSONObject("update"),source,identity);
            String json=new String(read(root,files,"projection.json"),StandardCharsets.UTF_8);
            need(SolumVfxNativeStageCompiler.available(),"CURRENT_COLD_COMPILER_REQUIRED");
            int vertices=manifest.optInt("vertices",24),indices=manifest.optInt("indices",24);
            SolumVfxStageProgramme projection=SolumVfxStageProgramme.decode(SolumVfxNativeStageCompiler.compile(json,vertices));
            SolumVfxResourceCatalog.Resource mesh=SolumVfxProjectResources.mesh(root,"mesh.bin","b1.app.mesh",vertices,indices,SolumVfxResourceCatalog.MeshCoordinateBasis.SOLUM_Y_UP);
            if(materialMode) {
                textureResource=SolumVfxProjectResources.texture(root,"texture.png","b2.texture",
                    SolumVfxResourceCatalog.MaterialPath.SOFT_DENSITY_ALPHA,SolumVfxResourceCatalog.ColorSpace.SRGB_COLOR,
                    SolumVfxResourceCatalog.AlphaSemantic.STRAIGHT_OPACITY,SolumVfxResourceCatalog.Wrap.CLAMP);
                need(textureResource.id.equals(manifest.getString("texture_id")),"TEXTURE_IDENTITY_NOT_MATCHED");
                materialA=SolumVfxMaterialProgram.prepare(root,"material_a/program.svfxmat","b2a");
                materialB=SolumVfxMaterialProgram.prepare(root,"material_b/program.svfxmat","b2b");
                byte[] descriptor=SolumVfxProjectResources.readVerified(materialA);
                SolumVfxMaterialProgram surface=SolumVfxMaterialProgram.decode(descriptor);
                rejected(()->surface.validateTextures(new SolumVfxResourceCatalog.Resource[0]),"TEXTURE_MISSING_OR_INTERPRETATION");
                String text=new String(descriptor,StandardCharsets.UTF_8);
                String wrongBinding=text.replace("texture.0.uniform\ttex0","texture.0.uniform\ttex7");
                need(!wrongBinding.equals(text),"TEXTURE_BINDING_CONTROL_NOT_MUTATED");
                rejected(()->SolumVfxMaterialProgram.decode(wrongBinding.getBytes(StandardCharsets.UTF_8)),"TEXTURE_UNIFORM");
                String unsupported=text.startsWith(SolumVfxMaterialProgram.SCHEMA+"\n")
                    ?text.replace(SolumVfxMaterialProgram.SCHEMA+"\n",SolumVfxMaterialProgram.PARTICLE_SCHEMA+"\n")
                        +"particle.clock\tNORMALIZED_AGE_SECONDS_CUSTOM0_ZW\n"
                    :text.replace("particle.clock\tNONE","particle.clock\tNORMALIZED_AGE_SECONDS_CUSTOM0_ZW");
                need(!unsupported.equals(text),"PARTICLE_PROFILE_CONTROL_NOT_MUTATED");
                rejected(()->SolumVfxMaterialProgram.decode(unsupported.getBytes(StandardCharsets.UTF_8)).requireNativeMeshProfile(),"NATIVE_MESH_PROFILE_UNSUPPORTED");
                boolean unavailable=false;
                try {SolumVfxProjectResources.texture(root,"missing.png","missing",SolumVfxResourceCatalog.MaterialPath.SOFT_DENSITY_ALPHA,
                    SolumVfxResourceCatalog.ColorSpace.SRGB_COLOR,SolumVfxResourceCatalog.AlphaSemantic.STRAIGHT_OPACITY,SolumVfxResourceCatalog.Wrap.CLAMP);}
                catch(java.io.IOException expected){unavailable=true;}
                need(unavailable,"MISSING_PROJECT_TEXTURE_NOT_REJECTED");
                java.util.ArrayList<SolumVfxResourceCatalog.Resource> resourceSet=new java.util.ArrayList<>();
                resourceSet.add(mesh);resourceSet.add(textureResource);resourceSet.add(materialA);resourceSet.add(materialB);
                if(args.length>4)for(String name:new String[]{"source_rgb","source_alpha","texture_rgb","texture_alpha"})
                    resourceSet.add(SolumVfxMaterialProgram.prepare(Paths.get(args[4]),name+"/program.svfxmat","diag."+name));
                resources=SolumVfxProjectResources.activate(resourceSet.toArray(new SolumVfxResourceCatalog.Resource[0]));
                receipt.put("material_negative_controls",4).put("texture_sha256",textureResource.sha256)
                    .put("texture_id",textureResource.id).put("material_program_sha256",surface.programSha);
            } else resources=SolumVfxProjectResources.activate(new SolumVfxResourceCatalog.Resource[]{mesh});
            JSONArray fields=manifest.getJSONArray("field_layout");String[] names=new String[fields.length()];int[] kinds=new int[fields.length()],widths=new int[fields.length()];
            for(int i=0;i<fields.length();i++){JSONObject f=fields.getJSONObject(i);int slot=f.getInt("offset_vec4");names[slot]=f.getString("name");widths[slot]=f.getInt("width");String k=f.getString("kind");kinds[slot]=k.equals("float")?0:k.equals("int")?1:2;}
            // This import control uses pinned retained kernels, not shaders
            // invented for the runtime or passed directly to SourcePopulation.
            SolumVfxSourceGpuProgramme.Artifact artifact=new SolumVfxSourceGpuProgramme.Artifact(manifest.getString("source_revision"),birth.sourceIdentity,update.sourceIdentity,
                SolumVfxSourceGpuProgramme.bodySha256(birth),SolumVfxSourceGpuProgramme.bodySha256(update),
                read(root,files,"spawn.spv"),read(root,files,"update.spv"),read(root,files,"compact.spv"),new byte[8*names.length*16],8,names,kinds,widths,manifest.optInt("vertices_per_particle",3),manifest.optInt("indices_per_particle",3),projection,mesh,primitive);
            String asset=source.getJSONObject("source").getString("package");asset+="."+asset.substring(asset.lastIndexOf('/')+1);
            String systemId=asset.replaceAll("[^A-Za-z0-9_.-]","_");
            SolumVfxSystem.MaterialDefinition material=SolumVfxRecipe.heroProjectile().system.layers[0].material;
            if(materialMode)material=material.withAuthoredProgram(materialA.id,SolumVfxSystem.BlendMode.ALPHA);
            SolumVfxSystem.Layer layer=new SolumVfxSystem.Layer(systemId+".control",1,true,birth.localSpace?SolumVfxSystem.Space.ENTITY:SolumVfxSystem.Space.WORLD,SolumVfxSystem.SpawnShape.POINT,
                primitive,SolumVfxSystem.SurfaceFilter.ANY,8,SolumVfxParameterSource.constant(1),SolumVfxParameterSource.constant(0),SolumVfxParameterSource.constant(1),material,
                new SolumVfxSystem.Module[]{SolumVfxSystem.Module.scalar("burst",SolumVfxSystem.ModuleType.INSTANT_BURST,SolumVfxParameterSource.constant(1)),
                    SolumVfxSystem.Module.scalar("clock",SolumVfxSystem.ModuleType.PARTICLE_STATE_CLOCK,SolumVfxParameterSource.constant(1))},
                new SolumVfxSystem.EventBinding[0],mesh.id,SolumVfxResourceCatalog.defaultMaskId(material.textureId)).withBirthProgram(birth).withSourceUpdateProgram(update);
            SolumVfxRecipe recipe=SolumVfxRecipe.fromSourceSystem(asset,birth.sourceSha256,"5.1.1-23901901 ++UE5+Release-5.1",1,
                new SolumVfxSystem(systemId,1,new SolumVfxSystem.Layer[]{layer},"b1.app.control"));
            SolumVfxSourceGpuProgramme.Compiler sourceCompiler=SolumVfxSourceGpuProgramme.cachedCompiler(artifact);
            rejected(()->SolumVfxSourceGpuProgramme.cachedCompiler(artifact,artifact),"CACHE_AMBIGUOUS_BODY");
            rejected(()->sourceCompiler.compile(birth,update,7),"CACHE_BOUND_BODY_NOT_FOUND");
            SolumVfxBirthProgram altered=new SolumVfxBirthProgram(true,birth.localSpace,birth.sourceSha256,birth.sourceVersion,
                new SolumVfxBirthProgram.Instruction[]{literal(2,SolumVfxBirthProgram.Kind.FLOAT),
                    new SolumVfxBirthProgram.Instruction(SolumVfxBirthProgram.Op.CONST,SolumVfxBirthProgram.Kind.FLOAT,4,new int[0],new double[]{1,1,1,1},0),
                    new SolumVfxBirthProgram.Instruction(SolumVfxBirthProgram.Op.CONST,SolumVfxBirthProgram.Kind.FLOAT,3,new int[0],new double[]{0,0,0},0)},
                new SolumVfxBirthProgram.Field[]{SolumVfxBirthProgram.Field.LIFETIME,SolumVfxBirthProgram.Field.COLOR,SolumVfxBirthProgram.Field.POSITION},new int[]{0,1,2},false,birth.sourceIdentity);
            rejected(()->sourceCompiler.compile(altered,update,8),"CACHE_BOUND_BODY_NOT_FOUND");
            SolumVfxSourceGpuProgramme.Artifact[] mutableCache={artifact};
            SolumVfxSourceGpuProgramme.Compiler frozen=SolumVfxSourceGpuProgramme.cachedCompiler(mutableCache);mutableCache[0]=null;
            need(frozen.compile(birth,update,8)==artifact,"CACHE_ARRAY_NOT_FROZEN");
            SolumVfxRecipeCompiler compiler=new SolumVfxRecipeCompiler(SolumVfxNativeStageCompiler.compilerOrNull(),sourceCompiler);
            SolumVfxAuthoringApi authoring=new SolumVfxAuthoringApi(SolumVfxNativeStageCompiler.compilerOrNull(),sourceCompiler);
            if(materialMode)need(authoring.applyIfRevision(authoring.documentRevision(),recipe),"AUTHORING_SOURCE_APPLY:"+authoring.status());
            SolumVfxRecipeCompiler.Result compiled=compiler.compile(recipe);need(compiled.accepted(),"COMPILED_RECIPE:"+compiled.reason);
            need(compiled.compiled.sourceGpuProgramme(0)!=null,"SOURCE_NOT_IN_COMPILED_RECIPE");
            rejected(()->SolumVfxStageExecution.prepare(compiled.compiled.stageMeshInput(0)),"LINKED_SOURCE_COMPONENT_REQUIRED");
            receipt.put("admission_checks",5);
            AssetManager assets=AssetManager.class.getDeclaredConstructor().newInstance();
            AssetManager.class.getMethod("addAssetPath",String.class).invoke(assets,args[2]);
            Filament.init();com.google.android.filament.SolumVfxDiagnosticPanic.install(out.resolveSibling("panic.json").toString());
            engine=Engine.create(Engine.Backend.VULKAN);receipt.put("backendActual",engine.getBackend().name());
            scene=engine.createScene();renderer=engine.createRenderer();Renderer.ClearOptions clear=new Renderer.ClearOptions();clear.clear=true;clear.clearColor=new float[]{0,0,0,1};renderer.setClearOptions(clear);
            cameraId=EntityManager.get().create();Camera camera=engine.createCamera(cameraId);camera.setProjection(Camera.Projection.ORTHO,-3,3,-3,manifest.optBoolean("typed_position_proof")?5:3,.1,100);camera.lookAt(0,0,10,0,0,0,0,1,0);
            view=engine.createView();view.setScene(scene);view.setCamera(camera);view.setViewport(new Viewport(0,0,128,128));view.setPostProcessingEnabled(false);view.setDithering(View.Dithering.NONE);view.setSampleCount(1);
            swap=engine.createSwapChain(128,128,SwapChainFlags.CONFIG_READABLE);thread.start();Handler handler=new Handler(thread.getLooper());
            frame(engine,renderer,view,swap,handler);byte[] background=frame(engine,renderer,view,swap,handler);
            if(componentMode) {
                backend=new SolumFilamentVfxBackend(assets,engine,scene);
                float[] rootPose={1,0,0,0,0,1,0,0,0,0,1,0,0,0,0,1};
                SolumFilamentVfxComponentTree tree=backend.createImportedComponentTree("b1",componentPlan(asset,birth.sourceSha256),rootPose);
                componentTree=tree;
                sourceComponent=tree.member("11111111111111111111111111111111","Niagara","/Script/Niagara.NiagaraComponent");
            }
            sourceEntity=componentMode?sourceComponent.nativeEntity():EntityManager.get().create();
            sourceEntityForTest=sourceEntity;
            Inputs input=new Inputs(sourceEntity,identity,birth.sourceSha256,sourceComponent);
            Path old=root.getParent().getParent().resolve("vfx_b1_20261108/fixture");
            JSONObject oldFiles=new JSONObject(new String(Files.readAllBytes(old.resolve("manifest.json")),StandardCharsets.UTF_8)).getJSONObject("files");
            byte[] control=read(old,oldFiles,"control.filamat");
            controlMaterial=new Material.Builder().payload(ByteBuffer.wrap(control),control.length).build(engine);
            final Material preparedControl=controlMaterial;
            // Existing prepared-material seam. Explicit mechanical material,
            // not a claim that a default atlas is the donor's original graph.
            if(componentMode) {
                component=backend.createHeroComponent(compiled.compiled,materialMode?null:(selectedLayer,owner)->preparedControl.createInstance(),input);
                execution=new SolumVfxRuntime.BoundOwnerExecution(new SolumVfxRuntime.OwnerExecutionInput[0],new SolumVfxRuntime.OwnerExecutionRoute[0],new SolumVfxRuntime.OwnerExecutionPort(){
                    public boolean accepts(String n,String o,String i){return false;}
                    public void execute(String n,String o,String i,SolumVfxRuntime.BoundOwnerExecution e){throw new AssertionError("UNREQUESTED_OWNER_EXEC");}
                });
                sourceComponent.bindParticleController(backend,component,execution);sourceComponent.activate(true);
            } else {
                presenter=new SolumFilamentHeroVfxPresenter(assets,engine,scene,new SolumFilamentHeroVfxPresenter.Capacity(64,256,256),false);
                presenter.setPreparedMaterialProvider((selectedLayer,owner)->preparedControl.createInstance());
                presenter.setBirthContextProvider(input);need(presenter.supports(compiled.compiled),"PRESENTER_UNSUPPORTED");presenter.bindSourceParticleDispatch(compiled.compiled,sourceEntity);
            }
            SolumVfxHeroRequest request=new SolumVfxHeroRequest(compiled.compiled,true,1,"world",0,0,0,0,0,-1,null,0,
                SolumVfxSpaceBindings.legacy("b1.owner",1,componentMode?50:0,componentMode?50:0,componentMode?50:0));
            long frameId=1;int checks=0;byte[] born=null,updated=null;
            for(int phase=0;phase<3;phase++) {
                action="ORDINARY_PRESENTER_PHASE_"+phase;
                receipt.put("INPUT_STATE",action);Files.write(out,receipt.toString(2).getBytes(StandardCharsets.UTF_8));
                float delta=phase==0?.05f:phase==1?.2f:100f;
                input.step(frameId,19+phase,phase==0?3:0,phase==0?0:1,delta);
                dispatch(presenter,backend,component,sourceComponent,request,frameId,delta);
                // A normal following component frame drains the submitted
                // producer and publishes its consumer without replaying births.
                Thread.sleep(10);frame(engine,renderer,view,swap,handler);
                // The retained SOURCE opacity curve starts at zero. An opaque
                // B1 control hid that fact; a textured alpha material must be
                // observed after a real positive simulation step,not alpha=0.
                // Retained lifetime=.6s and symmetric SOURCE opacity peak at
                // normalizedAge=.5. Initial .05 + following .25 observes that
                // authored visible phase,not early-fade brightness below the
                // unchanged16/255 framebuffer threshold. No shader/curve edit.
                float followDelta=materialMode&&phase==0?.25f:0;
                input.step(++frameId,22+phase,0,1,followDelta);
                dispatch(presenter,backend,component,sourceComponent,request,frameId,followDelta);
                if(materialMode&&phase==0)receipt.put("material_observation_follow_delta",followDelta)
                    .put("source_opacity_at_birth","ZERO_BY_RETAINED_SOURCE_CURVE");
                byte[] image=frame(engine,renderer,view,swap,handler);
                if(materialMode&&phase==0) {
                    // Submission is not publication. Wait for the queued
                    // positive SOURCE step's projection,not a guessed one-frame
                    // delay or a nonzero population (birth already has3).
                    Object owner=privateMember(component,"presenter");
                    long target=((Number)privateMember(owner,"constructionSequence")).longValue()
                        +((Number)privateMember(owner,"constructionPendingCount")).intValue();
                    int drains=0;
                    while(((Number)privateMember(owner,"constructionSequence")).longValue()<target&&drains<6) {
                        input.step(++frameId,23+drains,0,1,0);
                        dispatch(presenter,backend,component,sourceComponent,request,frameId,0);
                        image=frame(engine,renderer,view,swap,handler);drains++;
                    }
                    long completed=((Number)privateMember(owner,"constructionSequence")).longValue();
                    receipt.put("material_observation_consumer_drain_frames",drains)
                        .put("material_observation_target_projection_sequence",target)
                        .put("material_observation_published_projection_sequence",completed);
                    need(completed>=target,"MATERIAL_POSITIVE_STEP_NOT_PUBLISHED");
                }
                if(phase==0){born=image;capture(out.resolveSibling("01_APP_SPAWN.png"),image);
                    receipt.put("spawn_changed_pixels",changed(image,background));
                    if(componentMode)receipt.put("spawn_native_published",component.sourceGpuPublishedParticles(0));
                    if(materialMode&&changed(image,background)<=10) {
                        // Bounded failure-only control: the SAME native mesh,
                        // no particle step/reset or replacement simulation.
                        Object owner=privateMember(component,"presenter");
                        SolumVfxStageExecution.Instance stage=((SolumVfxStageExecution.Instance[])privateMember(owner,"constructionStages"))[0];
                        RenderableManager manager=engine.getRenderableManager();int instance=manager.getInstance(stage.entity);
                        MaterialInstance original=manager.getMaterialInstanceAt(instance,0),opaque=controlMaterial.createInstance();
                        try {
                            manager.setMaterialInstanceAt(instance,0,opaque);
                            byte[] geometry=frame(engine,renderer,view,swap,handler);
                            capture(out.resolveSibling("B2_FAILURE_SAME_GEOMETRY_OPAQUE.png"),geometry);
                            receipt.put("failure_same_geometry_opaque_pixels",changed(geometry,background))
                                .put("failure_control_no_particle_step",true);
                        } finally {
                            manager.setMaterialInstanceAt(instance,0,original);engine.destroyMaterialInstance(opaque);
                        }
                        if(args.length>4) {
                            JSONObject controls=new JSONObject();Path diagnosticRoot=Paths.get(args[4]);
                            SolumFilamentAuthoredMaterialPrograms programs=new SolumFilamentAuthoredMaterialPrograms(engine);
                            try {
                                for(String name:new String[]{"source_rgb","source_alpha","texture_rgb","texture_alpha"}) {
                                    SolumVfxResourceCatalog.Resource descriptor=SolumVfxMaterialProgram.prepare(diagnosticRoot,name+"/program.svfxmat","diag."+name);
                                    {
                                        SolumVfxSystem.Layer diagnostic=layer.withMaterialDefinition(layer.material.withAuthoredProgram(descriptor.id,SolumVfxSystem.BlendMode.ALPHA));
                                        MaterialInstance value=programs.create(diagnostic,(SolumFilamentHeroVfxPresenter)owner);
                                        try {
                                            manager.setMaterialInstanceAt(instance,0,value);
                                            byte[] pixels=frame(engine,renderer,view,swap,handler);
                                            capture(out.resolveSibling("B2_FAILURE_"+name+".png"),pixels);
                                            controls.put(name,new JSONObject().put("changed_pixels",changed(pixels,background)).put("descriptor_sha256",descriptor.sha256));
                                        } finally {manager.setMaterialInstanceAt(instance,0,original);engine.destroyMaterialInstance(value);}
                                    }
                                }
                            } finally {programs.release();}
                            receipt.put("failure_orthogonal_material_controls",controls);
                        }
                    }
                    Files.write(out,receipt.toString(2).getBytes(StandardCharsets.UTF_8));
                    need(changed(image,background)>10,"APP_SPAWN_NOT_VISIBLE");}
                if(phase==0&&manifest.optBoolean("typed_position_proof")) {
                    int distinct=distinctParticles(image,background);need(distinct==3,"INT_UNIQUE_ID_LINK_DID_NOT_SEPARATE_3_PARTICLES:"+distinct);
                    receipt.put("native_int_unique_id_visual_components",distinct).put("coordinate_contract",manifest.getString("coordinate_contract"));
                }
                if(phase==1){updated=image;need(changed(image,born)>10,"APP_UPDATE_NOT_VISIBLE");capture(out.resolveSibling("02_APP_UPDATE.png"),image);}
                if(phase==2){need(Arrays.equals(image,background),"APP_DEATH_STILL_VISIBLE");capture(out.resolveSibling("03_APP_DEATH.png"),image);}
                if(materialMode && phase==0) {
                    capture(out.resolveSibling("B2_TEXTURE.png"),image);
                    Object presenterOwner=privateMember(component,"presenter");
                    Object nativeSet=privateMember(presenterOwner,"constructionStageSet");
                    SolumVfxSystem.Layer current=recipe.system.layers[0];
                    SolumVfxSystem.Layer badLayer=current.withMaterialDefinition(current.material.withSource("opacity",SolumVfxParameterSource.constant(.1234f)));
                    SolumVfxRecipe bad=SolumVfxRecipe.fromSourceSystem(asset,birth.sourceSha256,recipe.sourceIdentity.engineVersion,1,
                        new SolumVfxSystem(systemId,1,new SolumVfxSystem.Layer[]{badLayer},recipe.system.capabilityId,recipe.system.eventChannelId));
                    SolumVfxRecipeCompiler.Result badCompiled=compiler.compile(bad);need(badCompiled.accepted(),"NEGATIVE_MATERIAL_RECIPE_NOT_COMPILED");
                    final SolumFilamentVfxBackend.HeroComponentResources liveComponent=component;
                    rejected(()->liveComponent.updateAuthoredMaterialParameters(badCompiled.compiled),"vfx_native_material_simulation_changed");
                    need(Arrays.equals(image,frame(engine,renderer,view,swap,handler)),"REJECTED_EDIT_MUTATED_GPU_MATERIAL");
                    receipt.put("non_scalar_material_edit_rejected_before_mutation",true);
                    SolumVfxSystem.Layer nextLayer=current.withMaterialDefinition(current.material.withAuthoredProgram(materialB.id,SolumVfxSystem.BlendMode.ALPHA));
                    SolumVfxRecipe next=SolumVfxRecipe.fromSourceSystem(asset,birth.sourceSha256,recipe.sourceIdentity.engineVersion,1,
                        new SolumVfxSystem(systemId,1,new SolumVfxSystem.Layer[]{nextLayer},recipe.system.capabilityId,recipe.system.eventChannelId));
                    need(authoring.applyIfRevision(authoring.documentRevision(),next),"AUTHORING_MATERIAL_APPLY:"+authoring.status());
                    component.updateAuthoredMaterialParameters(authoring.compiled());
                    byte[] changedMaterial=frame(engine,renderer,view,swap,handler);
                    need(changed(image,changedMaterial)>10,"AUTHORED_PARAMETER_IMAGE_NOT_CHANGED");
                    capture(out.resolveSibling("B2_PARAMETER_CHANGED.png"),changedMaterial);
                    need(nativeSet==privateMember(presenterOwner,"constructionStageSet")&&component.sourceGpuPublishedParticles(0)==3,"MATERIAL_EDIT_RECREATED_SOURCE");
                    component.updateAuthoredMaterialParameters(compiled.compiled);
                    need(Arrays.equals(image,frame(engine,renderer,view,swap,handler)),"PARAMETER_SOURCE_RESTORE_NOT_IDENTICAL");
                    component.updateAuthoredMaterialParameters(authoring.compiled());
                    request=new SolumVfxHeroRequest(authoring.compiled(),true,1,"world",0,0,0,0,0,-1,null,0,request.spaceBindings);
                    receipt.put("authored_material_parameter_update_proven",true).put("native_simulator_retained",true)
                        .put("parameter_changed_pixels",changed(image,changedMaterial)).put("parameter_source_restore_identical",true)
                        .put("material_instance_update","DECLARED_SCALARS_ONLY_NO_REBUILD_OR_PARTICLE_READBACK");
                }
                if(materialMode && phase==2)capture(out.resolveSibling("B2_DEATH.png"),image);
                if(componentMode)need(component.sourceGpuPublishedParticles(0)==(phase==2?0:3),"NATIVE_PUBLISHED_COUNT_PHASE_"+phase);
                checks++;frameId++;
                receipt.put("checks",checks).put("gpu_executed",true).put("component_tree_proven",componentMode);
                Files.write(out,receipt.toString(2).getBytes(StandardCharsets.UTF_8));
            }
            if(componentMode) {
                JSONArray lifecycle=new JSONArray();
                receipt.put("lifecycle_checks",lifecycle);
                final SolumFilamentVfxBackend currentBackend=backend;
                final SolumFilamentVfxBackend.HeroComponentResources currentComponent=component;
                final SolumFilamentVfxComponentTree.SourceComponent currentSource=sourceComponent;
                final long duplicateFrame=frameId-1;
                final SolumVfxHeroRequest duplicateRequest=request;
                rejected(()->dispatch(null,currentBackend,currentComponent,currentSource,duplicateRequest,duplicateFrame,0),"duplicate_frame_dispatch");
                lifecycle.put("DUPLICATE_COMPONENT_FRAME_REJECTED");
                sourceComponent.activate(true);
                input.step(frameId,19,3,0,.05f);dispatch(null,backend,component,sourceComponent,request,frameId++,.05f);
                need(component.sourceGpuPublishedParticles(0)==0,"RESET_PUBLISHED_STALE_DOMAIN");
                need(Arrays.equals(frame(engine,renderer,view,swap,handler),background),"RESET_SEED_VISIBLE_BEFORE_CONSUMER");
                lifecycle.put("RESET_EMPTY_BEFORE_NEW_CONSUMER");
                float rebirthDelta=materialMode?.25f:0;
                input.step(frameId,20,0,0,rebirthDelta);dispatch(null,backend,component,sourceComponent,request,frameId++,rebirthDelta);
                if(materialMode) {
                    frame(engine,renderer,view,swap,handler);
                    Object owner=privateMember(component,"presenter");
                    long target=((Number)privateMember(owner,"constructionSequence")).longValue()
                        +((Number)privateMember(owner,"constructionPendingCount")).intValue();
                    int drains=0;
                    while(((Number)privateMember(owner,"constructionSequence")).longValue()<target&&drains<6) {
                        input.step(frameId,21+drains,0,0,0);dispatch(null,backend,component,sourceComponent,request,frameId++,0);
                        frame(engine,renderer,view,swap,handler);drains++;
                    }
                    need(((Number)privateMember(owner,"constructionSequence")).longValue()>=target,"REBIRTH_POSITIVE_STEP_NOT_PUBLISHED");
                }
                byte[] reborn=frame(engine,renderer,view,swap,handler);
                need(component.sourceGpuPublishedParticles(0)==3&&changed(reborn,background)>10,"REBIRTH_FAILED");
                lifecycle.put("REACTIVATION_WITH_RESET_REBIRTH_3");capture(out.resolveSibling("04_COMPONENT_REBIRTH.png"),reborn);
                sourceComponent.activate(false); // already-active call must not reset
                input.step(frameId,21,0,0,0);dispatch(null,backend,component,sourceComponent,request,frameId++,0);
                byte[] paused=frame(engine,renderer,view,swap,handler);
                need(component.sourceGpuPublishedParticles(0)==3&&Arrays.equals(paused,reborn),"ZERO_DELTA_OR_ACTIVE_CALL_CHANGED_POPULATION");
                lifecycle.put("ZERO_DELTA_PAUSE_AND_ACTIVE_NO_RESET_PRESERVE");
                float[] shiftedOwner=identityForTest.clone();shiftedOwner[12]=1;
                componentTree.setSpawnTransform(shiftedOwner);
                input.step(frameId,21,0,0,0);dispatch(null,backend,component,sourceComponent,request,frameId++,0);
                byte[] shifted=frame(engine,renderer,view,swap,handler);
                double[] before=materialMode?texturedCentroid(reborn,background):centroid(reborn,background);
                double[] after=materialMode?texturedCentroid(shifted,background):centroid(shifted,background);
                need(Math.abs((after[0]-before[0])-128.0/6.0)<1.5&&Math.abs(after[1]-before[1])<1.5,"ACTUAL_COMPONENT_TRANSFORM_NOT_FOLLOWED");
                lifecycle.put("ACTUAL_SCS_TRANSLATION_NOT_PREVIEW_POSE");capture(out.resolveSibling("05_COMPONENT_TRANSLATED.png"),shifted);
                if(spriteMode) {
                    camera.lookAt(10,0,0,0,0,0,0,1,0);viewX=10;viewZ=0;viewForwardX=-1;viewForwardZ=0;
                    Object owner=privateMember(component,"presenter");
                    input.step(frameId,30,0,0,0);dispatch(null,backend,component,sourceComponent,request,frameId++,0);
                    long target=((Number)privateMember(owner,"constructionSequence")).longValue()
                        +((Number)privateMember(owner,"constructionPendingCount")).intValue();
                    int drains=0;
                    while(((Number)privateMember(owner,"constructionSequence")).longValue()<target&&drains<6) {
                        frame(engine,renderer,view,swap,handler);
                        input.step(frameId,31+drains,0,0,0);dispatch(null,backend,component,sourceComponent,request,frameId++,0);drains++;
                    }
                    need(((Number)privateMember(owner,"constructionSequence")).longValue()>=target,"SPRITE_CAMERA_STEP_NOT_PUBLISHED");
                    byte[] side=frame(engine,renderer,view,swap,handler);int visible=changed(side,background);
                    need(visible>10,"SPRITE_SIDE_VIEW_EDGE_ON_OR_INVISIBLE");capture(out.resolveSibling("B3_SPRITE_SIDE_VIEW.png"),side);
                    receipt.put("native_sprite_camera_90deg_proven",true).put("side_view_visible_pixels",visible);
                }
                sourceComponent.deactivate();
                input.step(frameId,22,5,0,0);dispatch(null,backend,component,sourceComponent,request,frameId++,0);
                frame(engine,renderer,view,swap,handler);
                input.step(frameId,23,5,0,0);dispatch(null,backend,component,sourceComponent,request,frameId++,0);
                frame(engine,renderer,view,swap,handler);
                need(component.sourceGpuPublishedParticles(0)==3,"INACTIVE_SOURCE_SPAWNED_REQUESTED_5");
                lifecycle.put("DEACTIVATE_STOPS_BIRTHS_PRESERVES_3");
                // Existing SOURCE finite-Kill profile does not claim UE resume
                // without reset. Preserve the explicit reject, not a new policy.
                rejected(()->currentSource.activate(false),"resume_without_reset_unverified");
                lifecycle.put("UNPROVEN_RESUME_WITHOUT_RESET_REJECTED");
                input.step(frameId,24,0,0,100);dispatch(null,backend,component,sourceComponent,request,frameId++,100);
                frame(engine,renderer,view,swap,handler);
                input.step(frameId,25,0,0,0);dispatch(null,backend,component,sourceComponent,request,frameId++,0);
                need(component.sourceGpuPublishedParticles(0)==0&&Arrays.equals(frame(engine,renderer,view,swap,handler),background),"INACTIVE_TAIL_DID_NOT_DRAIN");
                lifecycle.put("INACTIVE_UPDATE_DRAINS_TO_ZERO");
                sourceComponent.activate(true);
                input.step(frameId,19,3,0,.05f);dispatch(null,backend,component,sourceComponent,request,frameId++,.05f);
                // Release with a producer transaction pending, before rendering.
                component.close();
                need(Arrays.equals(frame(engine,renderer,view,swap,handler),background),"TEARDOWN_LEFT_RENDERABLE");
                rejected(()->currentComponent.sourceGpuPublishedParticles(0),"component_released");
                lifecycle.put("PENDING_GPU_TEARDOWN_AND_RELEASED_HANDLE_REJECT");
                backend.release();
                rejected(()->currentComponent.sourceGpuPublishedParticles(0),"filament_vfx_backend_released");
                lifecycle.put("RELEASED_BACKEND_REJECT");
                backend.release(); // idempotent; tree and children already closed
                lifecycle.put("BACKEND_RELEASE_IDEMPOTENT");
                receipt.put("lifecycle_checks",lifecycle).put("lifecycle_check_count",lifecycle.length());
            }
            if(materialMode) {
                resources.close();resources=null;
                need(SolumVfxResourceCatalog.find(textureResource.id)==null&&SolumVfxResourceCatalog.find(materialA.id)==null
                    &&SolumVfxResourceCatalog.find(materialB.id)==null,"PROJECT_RESOURCE_SCOPE_NOT_RESTORED");
                receipt.put("resource_scope_restored",true);
            }
            receipt.put("status",componentMode?"COMPONENT_TREE_MECHANICS_PASS":"PRESENTER_PASS_NOT_COMPONENT_TREE_ACCEPTANCE")
                .put("component_tree_proven",componentMode).put("synthetic_topology_and_controller_inputs",true)
                .put("gpu_executed",true).put("checks",checks).put("spawn_pixels",changed(born,background)).put("updated_pixels",changed(updated,background));
        }catch(Throwable failure){receipt.put("status","FAIL").put("INPUT_STATE",action).put("REASON_CODE",failure.getClass().getSimpleName()).put("EXPECTED","ordinary_compiled_SOURCE_presenter_chain").put("ACTUAL",String.valueOf(failure.getMessage())).put("ACTION_TAKEN","release_owned_resources_keep_first_failure");Files.write(out,receipt.toString(2).getBytes(StandardCharsets.UTF_8));throw failure;}
        finally {
            try {if(backend!=null)backend.release();if(execution!=null)execution.close();if(presenter!=null)presenter.release();if(engine!=null){if(controlMaterial!=null)engine.destroyMaterial(controlMaterial);if(view!=null)engine.destroyView(view);if(renderer!=null)engine.destroyRenderer(renderer);if(scene!=null)engine.destroyScene(scene);if(swap!=null)engine.destroySwapChain(swap);if(cameraId!=0){engine.destroyCameraComponent(cameraId);EntityManager.get().destroy(cameraId);}if(sourceEntity!=0&&!componentMode)EntityManager.get().destroy(sourceEntity);engine.destroy();}if(resources!=null)resources.close();}
            finally{thread.quitSafely();Files.write(out,receipt.toString(2).getBytes(StandardCharsets.UTF_8));}
        }
    }
}
