package com.google.android.filament;

import android.os.Handler;
import android.os.HandlerThread;
import android.graphics.Bitmap;
import java.io.FileOutputStream;
import java.nio.ByteBuffer;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.Paths;
import java.security.MessageDigest;
import java.util.Arrays;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.TimeUnit;
import org.json.JSONObject;

/** Mechanical consumer proof only;never a premium effect/UE parity claim. */
public final class SolumVfxVertexPortProof {
    private static final int SIZE=128;
    public static byte[] read(Path root,JSONObject files,String name)throws Exception {
        byte[] raw=Files.readAllBytes(root.resolve(name));StringBuilder hash=new StringBuilder();
        for(byte b:MessageDigest.getInstance("SHA-256").digest(raw))hash.append(String.format("%02x",b&255));
        if(!hash.toString().equals(files.getString(name)))throw new AssertionError("FIXTURE_HASH:"+name);
        return raw;
    }
    public static byte[] frame(Engine engine,Renderer renderer,View view,SwapChain swap,Handler handler)throws Exception {
        boolean begun=false;
        for(int i=0;i<8&&!begun;i++){begun=renderer.beginFrame(swap,System.nanoTime());if(!begun)Thread.sleep(4);}
        if(!begun)throw new AssertionError("VERTEX_FRAME_ADMISSION");
        ByteBuffer pixels=ByteBuffer.allocateDirect(SIZE*SIZE*4);CountDownLatch done=new CountDownLatch(1);
        renderer.render(view);
        renderer.readPixels(0,0,SIZE,SIZE,new Texture.PixelBufferDescriptor(pixels,Texture.Format.RGBA,
            Texture.Type.UBYTE,1,0,0,0,handler,done::countDown));
        renderer.endFrame();engine.flushAndWait();
        if(!done.await(10,TimeUnit.SECONDS))throw new AssertionError("VERTEX_FRAME_READ_TIMEOUT");
        pixels.rewind();byte[] raw=new byte[pixels.remaining()];pixels.get(raw);return raw;
    }
    public static double[] centroid(byte[] image,byte[] background) {
        double x=0,y=0,count=0;
        for(int i=0;i<SIZE*SIZE;i++) {
            int delta=0;
            for(int c=0;c<3;c++)delta=Math.max(delta,Math.abs((image[i*4+c]&255)-(background[i*4+c]&255)));
            if(delta>16){x+=i%SIZE+.5;y+=i/SIZE+.5;count++;}
        }
        if(count<100)throw new AssertionError("VERTEX_DRAW_NOT_VISIBLE:"+count);
        return new double[]{x/count,y/count,count};
    }
    public static void capture(Path path,byte[] raw)throws Exception {
        int[] colors=new int[SIZE*SIZE];
        for(int y=0;y<SIZE;y++)for(int x=0;x<SIZE;x++) {
            int at=(y*SIZE+x)*4;
            colors[(SIZE-1-y)*SIZE+x]=((raw[at+3]&255)<<24)|((raw[at]&255)<<16)
                |((raw[at+1]&255)<<8)|(raw[at+2]&255);
        }
        Bitmap bitmap=Bitmap.createBitmap(colors,SIZE,SIZE,Bitmap.Config.ARGB_8888);
        try(FileOutputStream stream=new FileOutputStream(path.toFile())) {
            if(!bitmap.compress(Bitmap.CompressFormat.PNG,100,stream))throw new AssertionError("VERTEX_CAPTURE_FAILED");
        } finally {bitmap.recycle();}
    }
    public static void main(String[] args)throws Exception {
        Path root=Paths.get(args[0]),output=Paths.get(args[1]);
        JSONObject manifest=new JSONObject(new String(Files.readAllBytes(root.resolve("manifest.json")),StandardCharsets.UTF_8));
        if(!"solum.vfx.vertex-port-fixture/v1".equals(manifest.getString("schema"))
            ||manifest.getInt("count")!=3||manifest.getInt("fields")!=1||manifest.getInt("position_field")!=0)
            throw new AssertionError("VERTEX_TYPED_FIXTURE");
        JSONObject receipt=new JSONObject().put("OWNER","F01_GPU_TO_FILAMENT_VERTEX_CONSUMER")
            .put("status","RUNNING").put("product_app_connected",false).put("gpu_executed",false)
            .put("AAA",false).put("UE_parity",false).put("steady_particle_readbacks",0)
            .put("steady_particle_uploads",0).put("performance","NOT_MEASURED");
        Engine engine=null;HandlerThread thread=new HandlerThread("VertexPortFrameReadback");
        long owner=0;Scene scene=null;int entity=0;String action="CREATE_ENGINE";
        Files.write(output,receipt.toString(2).getBytes(StandardCharsets.UTF_8));
        try {
            Filament.init();SolumVfxDiagnosticPanic.install(output.resolveSibling("native_panic.json").toString());
            engine=Engine.create(Engine.Backend.VULKAN);scene=engine.createScene();
            Renderer renderer=engine.createRenderer();Renderer.ClearOptions clear=new Renderer.ClearOptions();
            clear.clear=true;clear.clearColor=new float[]{0,0,0,1};renderer.setClearOptions(clear);
            int cameraEntity=EntityManager.get().create();Camera camera=engine.createCamera(cameraEntity);
            camera.setProjection(Camera.Projection.ORTHO,-2,2,-2,2,.1,10);camera.lookAt(0,0,4,0,0,0,0,1,0);
            View view=engine.createView();view.setScene(scene);view.setCamera(camera);
            view.setViewport(new Viewport(0,0,SIZE,SIZE));view.setPostProcessingEnabled(false);
            view.setSampleCount(1);view.setDithering(View.Dithering.NONE);
            SwapChain swap=engine.createSwapChain(SIZE,SIZE,SwapChainFlags.CONFIG_READABLE);
            JSONObject files=manifest.getJSONObject("files");byte[] materialBytes=read(root,files,"control.filamat");
            Material material=new Material.Builder().payload(ByteBuffer.wrap(materialBytes),materialBytes.length).build(engine);
            MaterialInstance instance=material.createInstance();thread.start();Handler handler=new Handler(thread.getLooper());
            frame(engine,renderer,view,swap,handler);byte[] source=frame(engine,renderer,view,swap,handler);
            byte[] initialize=read(root,files,"INITIALIZE.spv"),update=read(root,files,"UPDATE.spv"),seed=read(root,files,"seed.bin");
            action="OPEN_NATIVE_VERTEX_OWNER";receipt.put("action",action);Files.write(output,receipt.toString(2).getBytes(StandardCharsets.UTF_8));
            owner=SolumVfxComputeProbe.openVertexProgramme(engine.getNativeObject(),initialize,update,seed,3,1,0);
            entity=SolumVfxComputeProbe.attachProgrammeTriangle(owner,instance.getNativeObject());scene.addEntity(entity);
            frame(engine,renderer,view,swap,handler);byte[] first=frame(engine,renderer,view,swap,handler);
            double[] a=centroid(first,source);
            capture(output.resolveSibling("01_GPU_INITIAL.png"),first);
            if(Math.abs(a[0]-48)>2||Math.abs(a[1]-54.4)>2&&Math.abs(a[1]-73.6)>2)
                throw new AssertionError("VERTEX_INITIAL_WORLD_PROJECTION:"+Arrays.toString(a));
            action="ADVANCE_GPU_THEN_RENDER";receipt.put("action",action);Files.write(output,receipt.toString(2).getBytes(StandardCharsets.UTF_8));
            if(SolumVfxComputeProbe.advanceProgramme(owner,1,3,1)!=0)throw new AssertionError("VERTEX_UPDATE_NOT_ACCEPTED");
            byte[] moved=frame(engine,renderer,view,swap,handler);double[] b=centroid(moved,source);
            capture(output.resolveSibling("02_GPU_TRANSLATED.png"),moved);
            if(Math.abs((b[0]-a[0])-32)>1||Math.abs(b[1]-a[1])>1||Math.abs(b[2]-a[2])>3)
                throw new AssertionError("VERTEX_COMPUTE_RENDER_TRANSLATION:"+Arrays.toString(a)+":"+Arrays.toString(b));
            if(SolumVfxComputeProbe.advanceProgramme(owner,2,0,1)!=0)throw new AssertionError("VERTEX_PAUSE_NOT_ACCEPTED");
            if(!Arrays.equals(moved,frame(engine,renderer,view,swap,handler)))throw new AssertionError("VERTEX_PAUSE_DRIFT");
            scene.removeEntity(entity);entity=0;SolumVfxComputeProbe.closeProgramme(owner);owner=0;
            if(!Arrays.equals(source,frame(engine,renderer,view,swap,handler)))throw new AssertionError("VERTEX_SOURCE_RESTORE_DRIFT");
            action="RECREATE_NATIVE_OWNER";receipt.put("action",action);Files.write(output,receipt.toString(2).getBytes(StandardCharsets.UTF_8));
            owner=SolumVfxComputeProbe.openVertexProgramme(engine.getNativeObject(),initialize,update,seed,3,1,0);
            entity=SolumVfxComputeProbe.attachProgrammeTriangle(owner,instance.getNativeObject());scene.addEntity(entity);
            if(!Arrays.equals(first,frame(engine,renderer,view,swap,handler)))throw new AssertionError("VERTEX_RECREATE_DRIFT");
            scene.removeEntity(entity);entity=0;SolumVfxComputeProbe.closeProgramme(owner);owner=0;
            engine.destroyMaterialInstance(instance);engine.destroyMaterial(material);
            engine.destroyView(view);engine.destroyRenderer(renderer);engine.destroyScene(scene);scene=null;
            engine.destroySwapChain(swap);engine.destroyCameraComponent(cameraEntity);EntityManager.get().destroy(cameraEntity);
            receipt.put("status","PASS").put("gpu_executed",true).put("backend","VULKAN")
                .put("initial_centroid_x",a[0]).put("updated_centroid_x",b[0]).put("expected_shift_pixels",32)
                .put("pause_exact",true).put("restore_exact",true).put("recreate_exact",true)
                .put("rendered_frames",8).put("scope","mechanical position port;not product factory/history or premium VFX");
        } catch(Throwable failure) {
            receipt.put("status","FAIL").put("REASON_CODE",failure.getClass().getSimpleName())
                .put("INPUT_STATE",action).put("EXPECTED","direct GPU update visible in existing Filament renderer")
                .put("ACTUAL",String.valueOf(failure.getMessage())).put("ACTION_TAKEN","close own resources,preserve evidence,no product publication");
            Files.write(output,receipt.toString(2).getBytes(StandardCharsets.UTF_8));
            throw failure;
        } finally {
            // Engine owns remaining Filament objects on exceptional teardown.
            if(scene!=null&&entity!=0)scene.removeEntity(entity);
            if(owner!=0)SolumVfxComputeProbe.closeProgramme(owner);
            if(engine!=null)engine.destroy();thread.quitSafely();
            Files.write(output,receipt.toString(2).getBytes(StandardCharsets.UTF_8));
        }
    }
}
