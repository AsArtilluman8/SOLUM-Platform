package com.solum.engine.vfx;

import android.content.res.AssetManager;
import android.os.Handler;
import android.os.HandlerThread;
import com.google.android.filament.*;
import java.nio.ByteBuffer;
import java.nio.file.*;
import java.nio.charset.StandardCharsets;
import java.util.Arrays;
import org.json.JSONObject;
import static com.google.android.filament.SolumVfxVertexPortProof.*;

/** Actual main component/presenter consumer,not a second particle evaluator.
 * The compiler uses the generic local constructor CLI on actual source. The
 * material is a diagnostic fixture;not APK compiler packaging or artistic proof. */
public final class SolumVfxStagePresenterProof {
    private static boolean frameInputFixture;
    private static void check(boolean ok,String reason){if(!ok)throw new AssertionError(reason);}
    private static long counter(SolumFilamentHeroVfxPresenter presenter,String name)throws Exception {
        java.lang.reflect.Field field=presenter.getClass().getDeclaredField(name);field.setAccessible(true);
        return ((Number)field.get(presenter)).longValue();
    }
    private static SolumVfxHeroRequest request(SolumVfxCompiledRecipe recipe,long event) {
        return new SolumVfxHeroRequest(recipe,true,event,"stage-owner",.25f,0,0,0,0,-1,null);
    }
    private static SolumVfxDispatchResult tick(SolumFilamentVfxBackend backend,
            SolumFilamentVfxBackend.HeroComponentResources component,SolumVfxCompiledRecipe recipe,
            long frame,float delta,long event)throws Exception {
        SolumVfxParameterSource.Resolver values=frameInputFixture?new SolumVfxParameterSource.Resolver(){
            public float resolve(String key,float fallback) {
                if(key.startsWith("Engine.SourceWorldOrigin."))return 0; // explicit fixture world origin
                if(!key.startsWith("Test.Value"))return fallback;
                try{return Float.parseFloat(key.substring(10));}catch(NumberFormatException invalid){return fallback;}
            }
            public int resolveInteger(String key) {
                if(key.equals("Test.Int.Min"))return Integer.MIN_VALUE;
                if(key.equals("Test.Int.Max"))return Integer.MAX_VALUE;
                if(key.equals("Test.Int.Payload"))return 0x7fc01234;
                throw new IllegalArgumentException("FIXTURE_INTEGER_KEY");
            }
            public boolean resolveBoolean(String key) {
                if(key.equals("Test.Bool.True"))return true;
                if(key.equals("Test.Bool.False"))return false;
                throw new IllegalArgumentException("FIXTURE_BOOLEAN_KEY");
            }
        }:null;
        backend.beginFrame(new SolumVfxFrameContext(frame,delta,true,null,0,0,0,0,0,-1,0,0,0,values));
        try{return component.dispatch(request(recipe,event));}finally{backend.endFrame();}
    }
    public static void main(String[] args)throws Exception {
        Path root=Paths.get(args[0]),output=Paths.get(args[1]);
        JSONObject manifest=new JSONObject(new String(Files.readAllBytes(root.resolve("manifest.json")),StandardCharsets.UTF_8));
        frameInputFixture=manifest.optBoolean("native_frame_inputs",false);
        JSONObject files=manifest.getJSONObject("files");
        byte[] packet=read(root,files,"programme.bin");
        SolumVfxStageProgramme stage=SolumVfxStageProgramme.decode(packet);
        boolean nativeCompiler="NATIVE_IN_PROCESS".equals(args[4]);
        Path compilerJobs=output.resolveSibling("compiler_jobs");Files.createDirectories(compilerJobs);int[] compileCalls={0};
        SolumVfxStageProgramme.Compiler compiler=(json,count)->{
            check(compileCalls[0]<32,"COMPILER_CALL_BUDGET");
            if(nativeCompiler){compileCalls[0]++;return SolumVfxNativeStageCompiler.compile(json,count);}
            Path job=compilerJobs.resolve("call"+(compileCalls[0]++));Files.createDirectory(job);
            Path binary=job.resolve("programme.bin"),errors=job.resolve("error.txt");
            ProcessBuilder command=new ProcessBuilder(args[5],"-B",args[4],"--capacity",Integer.toString(count));
            // Trusted launch configuration belongs to this CLI proof,not an
            // imported asset. Never inherit the GPU process's library overlay.
            command.environment().remove("CLASSPATH");
            command.environment().put("LD_LIBRARY_PATH","/data/data/com.termux/files/usr/lib");
            command.redirectOutput(binary.toFile());command.redirectError(errors.toFile());Process child=command.start();
            try {
                try(java.io.OutputStream input=child.getOutputStream()){input.write(json.getBytes(StandardCharsets.UTF_8));}
                if(!child.waitFor(35,java.util.concurrent.TimeUnit.SECONDS))throw new IllegalStateException("SOURCE_COMPILER_TIMEOUT");
                check(child.exitValue()==0,"SOURCE_COMPILER_EXIT_"+child.exitValue());
                check(Files.size(binary)>=20&&Files.size(binary)<=1024*1024,"SOURCE_COMPILER_OUTPUT_BUDGET");
                return Files.readAllBytes(binary);
            } finally {if(child.isAlive())child.destroyForcibly();}
        };
        SolumVfxResourceCatalog.Resource mesh=SolumVfxProjectResources.mesh(root,"mesh.bin","stage_test_mesh",3,3,
            SolumVfxResourceCatalog.MeshCoordinateBasis.SOLUM_Y_UP);
        JSONObject receipt=new JSONObject().put("OWNER","F01_MAIN_PRESENTER_CONSUMER").put("status","RUNNING")
            .put("AAA",false).put("general_app_compiler",false).put("history_execution",false);
        Engine engine=null;SolumFilamentVfxBackend backend=null;
        HandlerThread thread=new HandlerThread("StagePresenterReadback");
        Files.write(output,receipt.toString(2).getBytes(StandardCharsets.UTF_8));
        try(AutoCloseable scope=SolumVfxProjectResources.activate(new SolumVfxResourceCatalog.Resource[]{mesh})) {
            SolumVfxSystem.Layer[] layers=new SolumVfxSystem.Layer[2];
            for(int i=0;i<2;i++) {
                SolumVfxSystem.Layer seed=SolumVfxSystem.authoringLayer("stage"+i);
                layers[i]=new SolumVfxSystem.Layer(seed.id,1,true,SolumVfxSystem.Space.WORLD,
                    SolumVfxSystem.SpawnShape.POINT,SolumVfxSystem.RendererType.MESH,SolumVfxSystem.SurfaceFilter.ANY,1,
                    SolumVfxParameterSource.constant(1),SolumVfxParameterSource.constant(0),SolumVfxParameterSource.constant(1),seed.material,
                    new SolumVfxSystem.Module[]{SolumVfxSystem.Module.scalar("burst",SolumVfxSystem.ModuleType.INSTANT_BURST,SolumVfxParameterSource.constant(1)),
                        SolumVfxSystem.Module.vector("offset",SolumVfxSystem.ModuleType.POSITION_OFFSET,
                            SolumVfxParameterSource.constant(0),SolumVfxParameterSource.constant(i==0?-.45f:.45f),SolumVfxParameterSource.constant(0))},
                    new SolumVfxSystem.EventBinding[0],mesh.id,"hero_atlas");
            }
            byte[] placeholder=new byte[56+3*80+6];ByteBuffer.wrap(placeholder).order(java.nio.ByteOrder.LITTLE_ENDIAN)
                .put(new byte[]{'S','V','X','F','U','N','C','1'}).putInt(3).putInt(3);
            SolumVfxConstructionProgram program=new SolumVfxConstructionProgram(new String[]{layers[0].id,layers[1].id},
                new double[][]{{0,1,0,0,0},{0,1,0,0,0}},new byte[][]{placeholder,placeholder});
            for(SolumVfxSystem.Layer layer:layers)program=program.withStageMeshProgramme(layer.id,stage,mesh);
            SolumVfxRecipe recipe=SolumVfxRecipe.heroProjectile().withDuration(1).withSystem(new SolumVfxSystem("stage_component",1,
                layers,SolumVfxRecipeCompiler.CAPABILITY_ID,"none")).withConstructionProgram(program);
            SolumVfxRecipeCompiler.Result cooked=new SolumVfxRecipeCompiler(compiler).compile(recipe);
            check(cooked.accepted(),"COMPILE:"+cooked.reason);
            Filament.init();SolumVfxDiagnosticPanic.install(output.resolveSibling("native_panic.json").toString());
            engine=Engine.create(Engine.Backend.VULKAN);Scene scene=engine.createScene();
            // The existing command owner publishes and restores the same
            // staged document. No per-effect history or diagnostic-only API.
            SolumVfxAuthoringApi authoring=new SolumVfxAuthoringApi(compiler);
            check(authoring.apply(recipe),"AUTHORING_STAGE_PUBLICATION:"+authoring.status());
            String document=authoring.exportDocument();long revision=authoring.documentRevision();
            check(!authoring.applyIfRevision(revision-1,recipe)&&authoring.documentRevision()==revision
                &&document.equals(authoring.exportDocument()),"STALE_PUBLICATION_MUTATED_DOCUMENT");
            check(authoring.undo()&&authoring.redo()&&document.equals(authoring.exportDocument()),"COMMON_RESTORE_STAGE_DOCUMENT");
            Path saved=output.resolveSibling("restored_document.svfx");
            check(authoring.saveToFile(saved,authoring.documentRevision()),"SAVE_STAGE_DOCUMENT");
            SolumVfxAuthoringApi reopened=new SolumVfxAuthoringApi(compiler);
            check(reopened.loadFromFile(saved,reopened.documentRevision())&&document.equals(reopened.exportDocument()),
                "REOPEN_STAGE_DOCUMENT:"+reopened.status());
            if(nativeCompiler) {
                SolumVfxAuthoringApi ordinary=new SolumVfxAuthoringApi();
                check(ordinary.loadFromFile(saved,ordinary.documentRevision())&&document.equals(ordinary.exportDocument()),
                    "DEFAULT_NATIVE_COMPILER_PROVIDER:"+ordinary.status());
                reopened=ordinary;
                receipt.put("default_native_provider_connected",true);
            }
            cooked=new SolumVfxRecipeCompiler.Result(reopened.compiled(),"ACCEPTED");
            Renderer renderer=engine.createRenderer();Renderer.ClearOptions clear=new Renderer.ClearOptions();
            clear.clear=true;clear.clearColor=new float[]{0,0,0,1};renderer.setClearOptions(clear);
            int cameraEntity=EntityManager.get().create();Camera camera=engine.createCamera(cameraEntity);
            camera.setProjection(Camera.Projection.ORTHO,-2,2,-2,2,.1,10);camera.lookAt(0,0,4,0,0,0,0,1,0);
            View view=engine.createView();view.setScene(scene);view.setCamera(camera);view.setViewport(new Viewport(0,0,128,128));
            view.setPostProcessingEnabled(false);view.setSampleCount(1);view.setDithering(View.Dithering.NONE);
            SwapChain swap=engine.createSwapChain(128,128,SwapChainFlags.CONFIG_READABLE);
            byte[] materialBytes=read(root,files,"factory.filamat");
            Material material=new Material.Builder().payload(ByteBuffer.wrap(materialBytes),materialBytes.length).build(engine);
            AssetManager assets=AssetManager.class.getDeclaredConstructor().newInstance();
            AssetManager.class.getMethod("addAssetPath",String.class).invoke(assets,args[2]);
            AssetManager.class.getMethod("addAssetPath",String.class).invoke(assets,args[3]);
            backend=new SolumFilamentVfxBackend(assets,engine,scene);
            backend.setPreparedMaterialProvider((layer,textures)->material.createInstance());
            SolumFilamentVfxBackend.HeroComponentResources component=backend.createHeroComponent(cooked.compiled);
            java.lang.reflect.Field presenterField=component.getClass().getDeclaredField("presenter");presenterField.setAccessible(true);
            SolumFilamentHeroVfxPresenter presenter=(SolumFilamentHeroVfxPresenter)presenterField.get(component);
            thread.start();Handler handler=new Handler(thread.getLooper());
            byte[] background=frame(engine,renderer,view,swap,handler);
            tick(backend,component,cooked.compiled,1,0,1);
            check(Arrays.equals(background,frame(engine,renderer,view,swap,handler)),"ACTIVATION_ZERO_AGE_VISIBLE");
            // Existing FrameContext contract caps presentation delta at0.1s.
            // Test that contract,not the unaccepted raw caller value0.25s.
            SolumVfxDispatchResult result=tick(backend,component,cooked.compiled,2,.1f,1);
            byte[] moved=frame(engine,renderer,view,swap,handler);
            // Preserve failed-frame evidence before visibility/position asserts.
            capture(output.resolveSibling("01_MAIN_COMPONENT.png"),moved);
            receipt.put("diagnostic_channels",manifest.optBoolean("diagnostic_channels",false));
            int[] maxima=new int[3];
            for(int pixel=0;pixel<moved.length;pixel+=4)for(int c=0;c<3;c++)maxima[c]=Math.max(maxima[c],moved[pixel+c]&255);
            receipt.put("frame_rgb_max",new org.json.JSONArray(maxima));
            double[] position=centroid(moved,background);
            check(result.drawCalls==2&&Math.abs(position[0]-67.2)<2,"MAIN_STAGE_DRAW_OR_WORLD_POSITION:"+position[0]+":"+result.status);
            tick(backend,component,cooked.compiled,3,0,1);
            check(Arrays.equals(moved,frame(engine,renderer,view,swap,handler)),"PAUSED_MAIN_COMPONENT_DRIFT");
            // Submit distinct ticks without rendering;then drain using zero
            // deltas. Compare accepted component age,not a fabricated counter.
            for(int f=4;f<16;f++)tick(backend,component,cooked.compiled,f,.01f,1);
            boolean backpressure=counter(presenter,"constructionPendingCount")>0;
            check(backpressure,"PENDING_PRESSURE_CONTROL_NOT_EXERCISED");
            int submitted=15;
            for(int f=16;f<48&&counter(presenter,"constructionPendingCount")>0;f++) {
                frame(engine,renderer,view,swap,handler);tick(backend,component,cooked.compiled,f,0,1);
                submitted++;
            }
            check(counter(presenter,"constructionPendingCount")==0&&counter(presenter,"constructionSequence")==submitted,
                "PENDING_TICKS_LOST_OR_COALESCED");
            check(Math.abs(presenter.componentAge()-.22f)<1e-5,"PENDING_TIME_LOST:"+presenter.componentAge());
            double[] after=centroid(frame(engine,renderer,view,swap,handler),background);
            check(Math.abs(after[0]-(64+.22*32))<2,"PENDING_GPU_STATE_DIVERGED");
            component.deactivate("PROOF_STOP");
            check(Arrays.equals(background,frame(engine,renderer,view,swap,handler)),"MAIN_STOP_RESTORATION");
            tick(backend,component,cooked.compiled,100,0,2);tick(backend,component,cooked.compiled,101,.1f,2);
            check(Arrays.equals(moved,frame(engine,renderer,view,swap,handler)),"MAIN_REACTIVATION_NOT_RESET");
            component.close();backend.release();backend=null;
            check(Arrays.equals(background,frame(engine,renderer,view,swap,handler)),"MAIN_RELEASE_RESTORATION");
            engine.destroyMaterial(material);engine.destroyView(view);engine.destroyRenderer(renderer);engine.destroyScene(scene);
            engine.destroySwapChain(swap);engine.destroyCameraComponent(cameraEntity);EntityManager.get().destroy(cameraEntity);assets.close();
            receipt.put("status","PASS").put("gpu_executed",true).put("main_component_connected",true)
                .put("stage_layers",2).put("initial_and_updated_centroid",position[0]).put("pause_exact",true)
                .put("pending_age",.22).put("pending_ticks_preserved",true).put("backpressure_observed",backpressure)
                .put("submitted_and_committed_ticks",submitted).put("reactivation_exact",true).put("restore_exact",true)
                .put("history_execution",true).put("canonical_publication_restore",true)
                .put("generic_local_source_compiler",true).put("source_compile_calls",compileCalls[0])
                .put("compiler_backend",nativeCompiler?"NATIVE_IN_PROCESS":"LOCAL_CLI")
                .put("restored_document_gpu_executed",true).put("history_scope","existing command data restore->saved document->new main component;not active-scene rollback or general compiler");
        } catch(Throwable failure) {
            receipt.put("status","FAIL").put("REASON_CODE",failure.getClass().getSimpleName())
                .put("ACTUAL",String.valueOf(failure.getMessage())).put("ACTION_TAKEN","PRESERVE_RECEIPT_NO_ACTIVE_REPLACEMENT");throw failure;
        } finally {
            if(backend!=null)backend.release();if(engine!=null)engine.destroy();thread.quitSafely();
            Files.write(output,receipt.toString(2).getBytes(StandardCharsets.UTF_8));
        }
    }
}
