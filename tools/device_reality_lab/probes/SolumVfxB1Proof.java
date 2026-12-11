package com.solum.engine.vfx;

import com.google.android.filament.*;
import android.os.Handler;
import android.os.HandlerThread;
import org.json.*;
import java.nio.*;
import java.nio.file.*;
import java.nio.charset.StandardCharsets;
import java.util.Arrays;
import static com.google.android.filament.SolumVfxVertexPortProof.*;

/** Small real GPU→Scene control, NOT ordinary app publication or donor artistic parity. */
public final class SolumVfxB1Proof {
    private static void check(boolean condition,String reason){if(!condition)throw new AssertionError(reason);}
    private static void awaitSource(SolumVfxStageExecution.SourcePopulation source)throws Exception {
        for(int i=0;i<200;i++){int result=source.readiness();if(result==0)return;check(result==1,"SOURCE_FAULT_"+result);Thread.sleep(3);}
        throw new AssertionError("SOURCE_WAIT_BUDGET");
    }
    private static void step(SolumVfxStageExecution.Instance child,long sequence)throws Exception {
        for(int i=0;i<200;i++){int result=child.step(sequence,.05f,false,0,0,0);if(result==0)return;check(result==1,"CONSUMER_FAULT_"+result);Thread.sleep(3);}
        throw new AssertionError("CONSUMER_WAIT_BUDGET");
    }
    private static int changed(byte[] image,byte[] background){int n=0;for(int i=0;i<image.length;i+=4){int d=0;for(int c=0;c<3;c++)d=Math.max(d,Math.abs((image[i+c]&255)-(background[i+c]&255)));if(d>16)n++;}return n;}
    public static void main(String[] args)throws Exception {
        Path root=Paths.get(args[0]),out=Paths.get(args[1]);
        JSONObject manifest=new JSONObject(new String(Files.readAllBytes(root.resolve("manifest.json")),StandardCharsets.UTF_8));
        JSONObject files=manifest.getJSONObject("files");
        JSONObject receipt=new JSONObject().put("OWNER","SOLUM_VFX_B1_SCENE_CONTROL").put("status","RUNNING")
            .put("gpu_executed",false).put("ordinary_app_connected",false).put("AAA",false).put("particle_readbacks",0)
            .put("backendRequested","VULKAN").put("backendActual","UNAVAILABLE");
        Engine engine=null;Scene scene=null;Renderer renderer=null;View view=null;SwapChain swap=null;
        Material material=null;MaterialInstance mi=null;int cameraId=0;
        SolumVfxStageExecution.SourcePopulation source=null;SolumVfxStageExecution.Instance child=null;
        HandlerThread frames=new HandlerThread("B1Pixels");String action="INIT";
        try {
            Filament.init();com.google.android.filament.SolumVfxDiagnosticPanic.install(out.resolveSibling("panic.json").toString());
            check(SolumVfxNativeStageCompiler.available(),"NATIVE_COLD_COMPILER_REQUIRED");
            String json=new String(read(root,files,"source.json"),StandardCharsets.UTF_8);
            byte[] packet=SolumVfxNativeStageCompiler.compile(json,24);
            SolumVfxStageProgramme.Admitted admitted=SolumVfxStageProgramme.decode(packet).admit(SolumVfxNativeStageCompiler.compilerOrNull());
            SolumVfxIndexedMesh mesh=SolumVfxIndexedMesh.decode(read(root,files,"mesh.bin"),24,24);
            SolumVfxStageMeshInput meshInput=SolumVfxStageMeshInput.prepare(admitted,mesh);
            boolean unlinkedRejected=false;try{SolumVfxStageExecution.prepare(meshInput);}catch(IllegalArgumentException expected){unlinkedRejected=expected.getMessage().contains("LINKED_SOURCE_COMPONENT_REQUIRED");}
            check(unlinkedRejected,"UNLINKED_GUARD_REMOVED");
            engine=Engine.create(Engine.Backend.VULKAN);receipt.put("backendActual",engine.getBackend().name());
            scene=engine.createScene();renderer=engine.createRenderer();
            Renderer.ClearOptions clear=new Renderer.ClearOptions();clear.clear=true;clear.clearColor=new float[]{0,0,0,1};renderer.setClearOptions(clear);
            cameraId=EntityManager.get().create();Camera camera=engine.createCamera(cameraId);
            camera.setProjection(Camera.Projection.ORTHO,-3,3,-3,3,.1,100);camera.lookAt(0,0,10,0,0,0,0,1,0);
            view=engine.createView();view.setScene(scene);view.setCamera(camera);view.setViewport(new Viewport(0,0,128,128));view.setPostProcessingEnabled(false);view.setDithering(View.Dithering.NONE);view.setSampleCount(1);
            swap=engine.createSwapChain(128,128,SwapChainFlags.CONFIG_READABLE);
            byte[] materialBytes=read(root,files,"control.filamat");material=new Material.Builder().payload(ByteBuffer.wrap(materialBytes),materialBytes.length).build(engine);
            mi=material.createInstance();frames.start();Handler handler=new Handler(frames.getLooper());
            frame(engine,renderer,view,swap,handler);byte[] background=frame(engine,renderer,view,swap,handler);
            JSONArray fields=manifest.getJSONArray("field_layout");String[] names=new String[fields.length()];int[] kinds=new int[fields.length()],widths=new int[fields.length()];
            for(int i=0;i<fields.length();i++){JSONObject field=fields.getJSONObject(i);int slot=field.getInt("offset_vec4");names[slot]=field.getString("name");widths[slot]=field.getInt("width");String kind=field.getString("kind");kinds[slot]=kind.equals("float")?0:kind.equals("int")?1:kind.equals("bool")?2:3;}
            action="CREATE_SOURCE_AND_LINKED_COMPONENT";
            source=SolumVfxStageExecution.sourcePopulation(engine,read(root,files,"spawn.spv"),read(root,files,"update.spv"),read(root,files,"compact.spv"),new byte[8*fields.length()*16],8,names,kinds,widths);
            SolumVfxStageExecution.Prepared prepared=SolumVfxStageExecution.prepareLinked(meshInput,source,3,3);
            child=prepared.instantiate(engine,scene,mi,new float[]{0,0,0});child.setVisible(true);
            check(Arrays.equals(background,frame(engine,renderer,view,swap,handler)),"ZERO_POPULATION_SEED_VISIBLE");
            boolean closeRejected=false;try{source.close();}catch(IllegalArgumentException expected){closeRejected=expected.getMessage().contains("SOURCE_HAS_LIVE_CONSUMERS");}
            check(closeRejected,"PRODUCER_CLOSED_BEFORE_CONSUMER");
            ByteBuffer invocation=ByteBuffer.allocate(288).order(ByteOrder.LITTLE_ENDIAN);
            invocation.putFloat(16,10).putFloat(20,20).putFloat(24,30).putFloat(28,.05f);
            for(int matrix=0;matrix<4;matrix++)for(int row=0;row<4;row++)invocation.putFloat(32+matrix*64+row*16+row*4,1);
            byte[] births=com.google.android.filament.SolumVfxComputeProbe.takeSpawnInfo(com.google.android.filament.SolumVfxComputeProbe.prepareSpawnInfo(new int[]{3},new float[]{.01f,.01f},new int[]{17},0,8));
            byte[] none=com.google.android.filament.SolumVfxComputeProbe.takeSpawnInfo(com.google.android.filament.SolumVfxComputeProbe.prepareSpawnInfo(new int[]{0},new float[]{0,0},new int[]{0},1,8));
            action="SPAWN_GPU_THEN_RENDER";check(source.advance(1,19,0,births,invocation.array(),new float[]{0,0,0})==0,"SOURCE_SPAWN");awaitSource(source);step(child,1);
            byte[] born=frame(engine,renderer,view,swap,handler);int pixels=changed(born,background);check(pixels>10,"SPAWN_NOT_VISIBLE_"+pixels);capture(out.resolveSibling("01_B1_SPAWN.png"),born);
            action="UPDATE_GPU_THEN_RENDER";invocation.putFloat(28,.2f);check(source.advance(2,20,1,none,invocation.array(),new float[]{10,20,30})==0,"SOURCE_UPDATE");awaitSource(source);step(child,2);
            byte[] updated=frame(engine,renderer,view,swap,handler);int updatedPixels=changed(updated,background),motionPixels=changed(updated,born);
            check(updatedPixels>10&&motionPixels>10,"SOURCE_UPDATE_NOT_VISIBLE:"+updatedPixels+":"+motionPixels);
            capture(out.resolveSibling("02_B1_UPDATE.png"),updated);
            action="DEATH_GPU_THEN_RENDER";invocation.putFloat(28,100);check(source.advance(3,21,1,none,invocation.array(),new float[]{10,20,30})==0,"SOURCE_DEATH");awaitSource(source);step(child,3);
            byte[] dead=frame(engine,renderer,view,swap,handler);check(Arrays.equals(background,dead),"DEAD_PARTICLE_GEOMETRY_STILL_DRAWN");capture(out.resolveSibling("03_B1_DEATH.png"),dead);
            child.close();child=null;source.close();source=null;
            receipt.put("status","PASS").put("gpu_executed",true).put("spawn_pixels",pixels).put("updated_pixels",updatedPixels).put("update_changed_pixels",motionPixels).put("death_exact_background",true).put("unlinked_guard_retained",true).put("producer_close_guard",true)
                .put("source_kernels","retained_original_SOURCE_pair").put("scope","isolated_actual_Android_Filament_Scene_not_ordinary_app_publication");
        }catch(Throwable failure){receipt.put("status","FAIL").put("INPUT_STATE",action).put("REASON_CODE",failure.getClass().getSimpleName()).put("EXPECTED","live_native_particles_in_Filament_Scene").put("ACTUAL",String.valueOf(failure.getMessage())).put("ACTION_TAKEN","close_owned_component_preserve_app_and_evidence");Files.write(out,receipt.toString(2).getBytes(StandardCharsets.UTF_8));throw failure;}
        finally {
            try {if(child!=null)child.close();if(source!=null)source.close();
                if(engine!=null){if(mi!=null)engine.destroyMaterialInstance(mi);if(material!=null)engine.destroyMaterial(material);
                    if(view!=null)engine.destroyView(view);if(renderer!=null)engine.destroyRenderer(renderer);if(scene!=null)engine.destroyScene(scene);if(swap!=null)engine.destroySwapChain(swap);
                    if(cameraId!=0){engine.destroyCameraComponent(cameraId);EntityManager.get().destroy(cameraId);}engine.destroy();}}
            finally {frames.quitSafely();Files.write(out,receipt.toString(2).getBytes(StandardCharsets.UTF_8));}
        }
    }
}
