package com.solum.engine.vfx;

import android.graphics.Bitmap;
import android.os.Handler;
import android.os.HandlerThread;
import com.google.android.filament.*;
import java.io.File;
import java.io.FileOutputStream;
import java.nio.*;
import java.nio.file.Files;
import java.nio.charset.StandardCharsets;
import java.util.Arrays;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.TimeUnit;
import org.json.JSONObject;

/** Pipeline controls only. No whole-effect, source material or FPS claim. */
public final class SolumVfxDistortionPhysicalProof {
    static final int SIZE=256;
    static Material load(Engine e,String path)throws Exception {
        byte[] bytes=Files.readAllBytes(new File(path).toPath());
        return new Material.Builder().payload(ByteBuffer.wrap(bytes),bytes.length).build(e);
    }
    static final class Quad {
        final int entity;final VertexBuffer vb;final IndexBuffer ib;
        Quad(Engine e,Scene scene,MaterialInstance material,float z) {
            entity=EntityManager.get().create();
            vb=new VertexBuffer.Builder().vertexCount(4).bufferCount(1)
                .attribute(VertexBuffer.VertexAttribute.POSITION,0,VertexBuffer.AttributeType.FLOAT3,0,36)
                .attribute(VertexBuffer.VertexAttribute.TANGENTS,0,VertexBuffer.AttributeType.FLOAT4,12,36)
                .attribute(VertexBuffer.VertexAttribute.UV0,0,VertexBuffer.AttributeType.FLOAT2,28,36).build(e);
            FloatBuffer b=ByteBuffer.allocateDirect(144).order(ByteOrder.nativeOrder()).asFloatBuffer();
            for(int i=0;i<4;i++) {
                boolean left=i==0||i==3;float x=left?-1.15f:1.15f,y=i<2?-0.9f:0.9f;
                b.put(x).put(y).put(z).put(0).put(0).put(0).put(1).put(left?0:1).put(i<2?0:1);
            }
            b.flip();vb.setBufferAt(e,0,b);
            ib=new IndexBuffer.Builder().indexCount(6).bufferType(IndexBuffer.Builder.IndexType.USHORT).build(e);
            ShortBuffer ids=ByteBuffer.allocateDirect(12).order(ByteOrder.nativeOrder()).asShortBuffer();
            ids.put(new short[]{0,1,2,2,3,0}).flip();ib.setBuffer(e,ids);
            new RenderableManager.Builder(1).geometry(0,RenderableManager.PrimitiveType.TRIANGLES,vb,ib)
                .material(0,material).boundingBox(new Box(0,0,z,1.16f,.91f,.01f))
                .culling(false).castShadows(false).receiveShadows(false).build(e,entity);
            scene.addEntity(entity);
        }
        void close(Engine e,Scene s){s.removeEntity(entity);e.destroyEntity(entity);EntityManager.get().destroy(entity);
            e.destroyVertexBuffer(vb);e.destroyIndexBuffer(ib);}
    }
    static byte[] frame(Engine e,Renderer renderer,View view,SwapChain swap,Handler handler,File image)throws Exception {
        boolean began=false;
        for(int i=0;i<8&&!began;i++){began=renderer.beginFrame(swap,System.nanoTime());if(!began)Thread.sleep(4);}
        if(!began)throw new IllegalStateException("FRAME_ADMISSION_FAILED");
        renderer.render(view);
        ByteBuffer bytes=ByteBuffer.allocateDirect(SIZE*SIZE*4);CountDownLatch done=new CountDownLatch(1);
        renderer.readPixels(0,0,SIZE,SIZE,new Texture.PixelBufferDescriptor(bytes,Texture.Format.RGBA,
            Texture.Type.UBYTE,1,0,0,0,handler,done::countDown));
        renderer.endFrame();e.flushAndWait();
        if(!done.await(10,TimeUnit.SECONDS))throw new IllegalStateException("GPU_READBACK_TIMEOUT");
        bytes.rewind();byte[] raw=new byte[bytes.remaining()];bytes.get(raw);
        if(image!=null) {
            int[] pixels=new int[SIZE*SIZE];
            for(int i=0;i<pixels.length;i++)pixels[i]=((raw[i*4+3]&255)<<24)|((raw[i*4]&255)<<16)
                |((raw[i*4+1]&255)<<8)|(raw[i*4+2]&255);
            Bitmap bitmap=Bitmap.createBitmap(pixels,SIZE,SIZE,Bitmap.Config.ARGB_8888);
            try(FileOutputStream stream=new FileOutputStream(image)){if(!bitmap.compress(Bitmap.CompressFormat.PNG,100,stream))
                throw new IllegalStateException("CAPTURE_WRITE_FAILED");}finally{bitmap.recycle();}
        }
        return raw;
    }
    static void require(boolean ok,String reason){if(!ok)throw new IllegalStateException(reason);}
    static void action(JSONObject truth,File output,String action)throws Exception {
        truth.put("last_action",action);
        Files.write(new File(output,"truth.json").toPath(),truth.toString(2).getBytes(StandardCharsets.UTF_8));
    }
    public static void main(String[] args)throws Exception {
        File output=new File(args[3]);output.mkdirs();
        JSONObject truth=new JSONObject().put("schema","solum.source-distortion-control/v1")
            .put("status","STARTED_NOT_PASS").put("whole_effect_parity",false)
            .put("source_material_parity",false).put("performance","NOT_MEASURED")
            .put("fixture","DIAGNOSTIC_PIPELINE_CONTROL_NOT_ULTIMATE");
        Files.write(new File(output,"truth.json").toPath(),truth.toString(2).getBytes(StandardCharsets.UTF_8));
        try {
            action(truth,output,"CREATE_VULKAN_ENGINE");
            Filament.init();
            boolean production=args.length>4&&"--production".equals(args[4]);
            truth.put("diagnostic_panic_installed",!production);
            if(!production)SolumVfxDiagnosticPanic.install(new File(output,"native_panic.json").getAbsolutePath());
            Engine e=Engine.create(Engine.Backend.VULKAN);
            Scene scene=e.createScene();Renderer renderer=e.createRenderer();
            Renderer.ClearOptions clear=new Renderer.ClearOptions();clear.clear=true;
            clear.clearColor=new float[]{.02f,.03f,.04f,1};renderer.setClearOptions(clear);
            int cameraEntity=EntityManager.get().create();Camera camera=e.createCamera(cameraEntity);
            camera.setProjection(50,1,.1,100,Camera.Fov.VERTICAL);camera.lookAt(0,0,5,0,0,0,0,1,0);
            View view=e.createView();view.setScene(scene);view.setCamera(camera);view.setViewport(new Viewport(0,0,SIZE,SIZE));
            view.setSampleCount(1);view.setSolumVfxSceneDepthEnabled(true);
            view.setDithering(View.Dithering.NONE);
            View.AmbientOcclusionOptions ao=view.getAmbientOcclusionOptions();ao.enabled=false;view.setAmbientOcclusionOptions(ao);
            SwapChain swap=e.createSwapChain(SIZE,SIZE,SwapChainFlags.CONFIG_READABLE);
            action(truth,output,"LOAD_CONTROL_MATERIALS");
            Material background=load(e,args[0]),accumulation=load(e,args[1]),resolve=load(e,args[2]);
            MaterialInstance bg=background.createInstance(),aux=accumulation.createInstance(),ri=resolve.createInstance();
            action(truth,output,"REJECT_UNRELATED_MATERIAL_ROLE");
            require(!bg.enableSolumSourceDistortionRole(),"UNRELATED_MATERIAL_ROLE_ACCEPTED");
            action(truth,output,"ACCEPT_SOURCE_AUXILIARY_ROLE");
            require(aux.enableSolumSourceDistortionRole(),"SOURCE_AUXILIARY_ROLE_REJECTED");
            Quad back=new Quad(e,scene,bg,0);
            HandlerThread thread=new HandlerThread("SourceDistortionReadback");thread.start();Handler handler=new Handler(thread.getLooper());
            action(truth,output,"SOURCE_A0");
            frame(e,renderer,view,swap,handler,null);
            byte[] a0=frame(e,renderer,view,swap,handler,new File(output,"01_SOURCE.png"));
            Quad control=new Quad(e,scene,aux,1);
            action(truth,output,"ROLE_DISABLED_CONTROL");
            byte[] disabled=frame(e,renderer,view,swap,handler,new File(output,"02_ROLE_DISABLED.png"));
            truth.put("disabled_matches_source",Arrays.equals(a0,disabled));
            // The revision is this fixture's actual publication sequence, not a fabricated asset revision.
            long publication=System.nanoTime();view.setSolumSourceDistortion(ri,publication);
            action(truth,output,"ALTERNATE_EXECUTION");
            byte[] b=frame(e,renderer,view,swap,handler,new File(output,"03_EXECUTED.png"));
            long[] receipt=view.getSolumSourceDistortionReceipt();
            truth.put("native_receipt",new org.json.JSONArray(receipt));
            int changed=0;for(int i=0;i<SIZE*SIZE;i++)for(int c=0;c<3;c++)
                if(Math.abs((b[i*4+c]&255)-(a0[i*4+c]&255))>3){changed++;break;}
            truth.put("changed_pixels",changed).put("publication_revision",publication);
            // Canonical engine destruction must clear the borrowed per-view resolve owner.
            action(truth,output,"DESTROY_RESOLVE_AND_RESTORE_SOURCE");
            e.destroyMaterialInstance(ri);
            byte[] a1=frame(e,renderer,view,swap,handler,new File(output,"04_SOURCE_RESTORE.png"));
            truth.put("restore_matches_source",Arrays.equals(a0,a1))
                 .put("restored_receipt",new org.json.JSONArray(view.getSolumSourceDistortionReceipt()));
            Files.write(new File(output,"truth.json").toPath(),truth.toString(2).getBytes(StandardCharsets.UTF_8));
            require(Arrays.equals(a0,disabled),"SOURCE_AUXILIARY_LEAKED_INTO_ORDINARY_RENDER");
            require(receipt[0]==publication&&receipt[1]>0&&receipt[2]>0&&receipt[3]>0&&receipt[4]==6,
                "ALTERNATE_DOWNSTREAM_RECEIPT_FAILED");
            require(changed>100,"ALTERNATE_COMMANDS_WITHOUT_OBSERVABLE_OUTPUT");
            require(Arrays.equals(a0,a1),"SOURCE_RESTORE_FAILED");
            control.close(e,scene);back.close(e,scene);thread.quitSafely();
            e.destroyMaterialInstance(aux);e.destroyMaterialInstance(bg);
            e.destroyMaterial(resolve);e.destroyMaterial(accumulation);e.destroyMaterial(background);
            e.destroyView(view);e.destroyRenderer(renderer);e.destroyScene(scene);e.destroySwapChain(swap);
            e.destroyCameraComponent(cameraEntity);EntityManager.get().destroy(cameraEntity);e.destroy();
            truth.put("status","PIPELINE_CONTROL_PASS");
        } catch(Throwable failure) {
            truth.put("status","FAIL").put("OWNER","SourceDistortionPhysicalControl")
                .put("REASON_CODE",failure.getClass().getSimpleName()).put("INPUT_STATE","isolated JNI/current-view controls")
                .put("EXPECTED","auxiliary admission/submission/image change plus SOURCE restore")
                .put("ACTUAL",String.valueOf(failure)).put("ACTION_TAKEN","PRESERVE_RECEIPT_NO_ACTIVE_REPLACEMENT");
            Files.write(new File(output,"truth.json").toPath(),truth.toString(2).getBytes(StandardCharsets.UTF_8));
            failure.printStackTrace();System.exit(1);
        }
        Files.write(new File(output,"truth.json").toPath(),truth.toString(2).getBytes(StandardCharsets.UTF_8));
        System.out.println(truth.toString());
    }
}
