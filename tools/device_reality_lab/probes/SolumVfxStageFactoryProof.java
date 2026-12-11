package com.solum.engine.vfx;

import com.google.android.filament.*;
import android.os.Handler;
import android.os.HandlerThread;
import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.Paths;
import java.nio.charset.StandardCharsets;
import java.util.Arrays;
import org.json.JSONObject;
import static com.google.android.filament.SolumVfxVertexPortProof.*;

/** Actual product factory through a small known-source test provider.
 * Not a registered general app compiler,history transaction or artistic proof. */
public final class SolumVfxStageFactoryProof {
    private static void check(boolean ok,String reason){if(!ok)throw new AssertionError(reason);}
    public static void main(String[] args)throws Exception {
        Path root=Paths.get(args[0]),output=Paths.get(args[1]);
        JSONObject manifest=new JSONObject(new String(Files.readAllBytes(root.resolve("manifest.json")),StandardCharsets.UTF_8));
        check("solum.vfx.stage-factory-fixture/v1".equals(manifest.getString("schema")),"FACTORY_FIXTURE_SCHEMA");
        JSONObject files=manifest.getJSONObject("files");
        org.json.JSONArray ownerValues=manifest.getJSONArray("initial_owner");check(ownerValues.length()==3,"INITIAL_OWNER_DECLARATION");
        float[] initialOwner={(float)ownerValues.getDouble(0),(float)ownerValues.getDouble(1),(float)ownerValues.getDouble(2)};
        byte[] packet=read(root,files,"programme.bin"),fresh=read(root,files,"fresh.bin"),meshBytes=read(root,files,"mesh.bin");
        SolumVfxStageProgramme source=SolumVfxStageProgramme.decode(packet),derived=SolumVfxStageProgramme.decode(fresh);
        SolumVfxStageProgramme.Admitted admitted=source.admit((json,capacity)->{
            check(json.equals(derived.sourceJson())&&capacity==derived.capacity,"KNOWN_SOURCE_TEST_PROVIDER_ONLY");return fresh;
        });
        SolumVfxIndexedMesh mesh=SolumVfxIndexedMesh.decode(meshBytes,3,3);
        SolumVfxStageExecution.Prepared prepared=SolumVfxStageExecution.prepare(admitted,mesh);
        // Explicitly reject legacy/UE UVs instead of guessing their convention.
        byte[] wrongUv=meshBytes.clone();ByteBuffer.wrap(wrongUv).order(ByteOrder.LITTLE_ENDIAN).putInt(24,2);
        boolean denied=false;
        try {SolumVfxStageExecution.prepare(admitted,SolumVfxIndexedMesh.decode(wrongUv,3,3));}
        catch(IllegalArgumentException expected){denied="STAGE_RUNTIME_CANONICAL_GLTF_UV_REQUIRED".equals(expected.getMessage());}
        check(denied,"FACTORY_UV_CONVENTION_NOT_DENIED");
        JSONObject receipt=new JSONObject().put("OWNER","F01_PRODUCT_STAGE_FACTORY")
            .put("status","RUNNING").put("gpu_executed",false).put("product_app_connected",false)
            .put("history_execution",false).put("AAA",false).put("compiler_provider","PINNED_KNOWN_SOURCE_TEST_PROVIDER")
            .put("source_sha256",source.sourceSha256).put("uv_negative_control",true);
        Engine engine=null;Scene scene=null;SolumVfxStageExecution.Instance active=null;
        HandlerThread thread=new HandlerThread("StageFactoryReadback");String action="CREATE_ENGINE";
        Files.write(output,receipt.toString(2).getBytes(StandardCharsets.UTF_8));
        try {
            Filament.init();SolumVfxDiagnosticPanic.install(output.resolveSibling("native_panic.json").toString());
            engine=Engine.create(Engine.Backend.VULKAN);scene=engine.createScene();
            Renderer renderer=engine.createRenderer();Renderer.ClearOptions clear=new Renderer.ClearOptions();
            clear.clear=true;clear.clearColor=new float[]{0,0,0,1};renderer.setClearOptions(clear);
            int cameraEntity=EntityManager.get().create();Camera camera=engine.createCamera(cameraEntity);
            camera.setProjection(Camera.Projection.ORTHO,-2,2,-2,2,.1,10);camera.lookAt(0,0,4,0,0,0,0,1,0);
            View view=engine.createView();view.setScene(scene);view.setCamera(camera);view.setViewport(new Viewport(0,0,128,128));
            view.setPostProcessingEnabled(false);view.setSampleCount(1);view.setDithering(View.Dithering.NONE);
            SwapChain swap=engine.createSwapChain(128,128,SwapChainFlags.CONFIG_READABLE);
            byte[] materialBytes=read(root,files,"factory.filamat");
            Material material=new Material.Builder().payload(ByteBuffer.wrap(materialBytes),materialBytes.length).build(engine);
            MaterialInstance materialInstance=material.createInstance();thread.start();Handler handler=new Handler(thread.getLooper());
            frame(engine,renderer,view,swap,handler);byte[] background=frame(engine,renderer,view,swap,handler);
            int earlierSibling=EntityManager.get().create();engine.getTransformManager().create(earlierSibling);
            action="ATTACH_PRODUCT_FACTORY";receipt.put("action",action);Files.write(output,receipt.toString(2).getBytes(StandardCharsets.UTF_8));
            active=prepared.instantiate(engine,scene,materialInstance,initialOwner);
            check(Arrays.equals(background,frame(engine,renderer,view,swap,handler)),"FACTORY_UNPUBLISHED_CANDIDATE_VISIBLE");
            check(active.readiness()==0,"FACTORY_INITIAL_READY");active.setVisible(true);
            frame(engine,renderer,view,swap,handler);byte[] initial=frame(engine,renderer,view,swap,handler);
            double[] a=centroid(initial,background);capture(output.resolveSibling("01_FACTORY_INITIAL.png"),initial);
            double expectedInitial=48+(manifest.getBoolean("owner_context_shader")?32*initialOwner[0]:0);
            check(Math.abs(a[0]-expectedInitial)<2,"FACTORY_MESH_SEED_OR_INITIAL_OWNER_PROJECTION");
            check(active.step(1,1,false,0,0,0)==0,"FACTORY_UPDATE_ADMISSION");
            byte[] updated=frame(engine,renderer,view,swap,handler);double[] b=centroid(updated,background);
            capture(output.resolveSibling("02_FACTORY_UPDATED.png"),updated);
            check(Math.abs(b[0]-a[0]-32)<1&&Math.abs(b[1]-a[1])<1&&Math.abs(b[2]-a[2])<3,"FACTORY_GPU_RENDER_TRANSLATION");
            check(active.step(2,1,true,0,0,0)==0,"FACTORY_PAUSE");
            check(Arrays.equals(updated,frame(engine,renderer,view,swap,handler)),"FACTORY_PAUSE_DRIFT");
            int oldTransformSlot=engine.getTransformManager().getInstance(active.entity);
            engine.destroyEntity(earlierSibling);EntityManager.get().destroy(earlierSibling);
            check(oldTransformSlot!=engine.getTransformManager().getInstance(active.entity),"FACTORY_RELOCATION_CONTROL_NOT_EXERCISED");
            float[] identity={1,0,0,0,0,1,0,0,0,0,1,0,0,0,0,1};float[] translated=identity.clone();translated[12]=.25f;
            active.setTransform(translated);double[] transformed=centroid(frame(engine,renderer,view,swap,handler),background);
            check(Math.abs(transformed[0]-b[0]-8)<1,"FACTORY_LOCAL_TO_WORLD_TRANSFORM");
            active.setTransform(identity);check(Arrays.equals(updated,frame(engine,renderer,view,swap,handler)),"FACTORY_TRANSFORM_RESTORE");
            active.close();active.close();active=null;
            check(Arrays.equals(background,frame(engine,renderer,view,swap,handler)),"FACTORY_SOURCE_RESTORE");
            active=prepared.attach(engine,scene,materialInstance,new float[]{0,0,0,2,2,1},initialOwner,false,false);
            check(Arrays.equals(initial,frame(engine,renderer,view,swap,handler)),"FACTORY_RECREATE_DRIFT");
            active.close();active=null;
            engine.destroyMaterialInstance(materialInstance);engine.destroyMaterial(material);engine.destroyView(view);
            engine.destroyRenderer(renderer);engine.destroyScene(scene);scene=null;engine.destroySwapChain(swap);
            engine.destroyCameraComponent(cameraEntity);EntityManager.get().destroy(cameraEntity);
            receipt.put("status","PASS").put("gpu_executed",true).put("factory_native_api",2)
                .put("initial_centroid_x",a[0]).put("updated_centroid_x",b[0]).put("expected_shift_pixels",32)
                .put("pause_exact",true).put("restore_exact",true).put("recreate_exact",true).put("rendered_frames",11)
                .put("initial_owner_bound",true).put("expected_initial_x",expectedInitial)
                .put("unpublished_invisible",true).put("local_transform_shift",8).put("transform_restore_exact",true)
                .put("sibling_transform_relocation",true)
                .put("scope","canonical packet admission->mesh-input seeding->product Java/JNI/C++ factory->Filament;not main preview/history or AAA");
        }catch(Throwable failure) {
            receipt.put("status","FAIL").put("INPUT_STATE",action).put("REASON_CODE",failure.getClass().getSimpleName())
                .put("EXPECTED","product factory renders canonical stage port without particle readback")
                .put("ACTUAL",String.valueOf(failure.getMessage())).put("ACTION_TAKEN","close own child;preserve active JNI and evidence");
            throw failure;
        }finally {
            if(active!=null)active.close();if(engine!=null)engine.destroy();thread.quitSafely();
            Files.write(output,receipt.toString(2).getBytes(StandardCharsets.UTF_8));
        }
    }
}
