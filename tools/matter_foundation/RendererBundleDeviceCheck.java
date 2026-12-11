package com.solum.engine.physics;

import android.content.res.AssetManager;
import android.graphics.Bitmap;
import android.os.Handler;
import android.os.HandlerThread;
import com.google.android.filament.*;
import com.google.android.filament.gltfio.*;
import java.io.*;
import java.nio.*;
import java.nio.file.*;
import java.util.concurrent.*;

/** Identical common-API SOURCE/TEST scene; no performance claims or VFX styling. */
public final class RendererBundleDeviceCheck {
    public static void main(String[] args)throws Exception{
        AssetManager assets=AssetManager.class.getDeclaredConstructor().newInstance();
        AssetManager.class.getMethod("addAssetPath",String.class).invoke(assets,args[0]);
        File out=new File(args[2]);out.mkdirs();
        Filament.init();Engine.Backend requested=Engine.Backend.valueOf(args[1]);Engine e=Engine.create(requested);
        if(e.getBackend()!=requested)throw new IllegalStateException("BACKEND_ACTUAL_MISMATCH");
        HandlerThread thread=new HandlerThread("bundle-readback");thread.start();Handler handler=new Handler(thread.getLooper());
        Scene scene=e.createScene();Renderer renderer=e.createRenderer();View view=e.createView();
        Gltfio.init();UbershaderProvider provider=new UbershaderProvider(e);
        AssetLoader loader=new AssetLoader(e,provider,EntityManager.get());ResourceLoader resources=new ResourceLoader(e);
        byte[] glb;
        try(InputStream input=assets.open("env/p63/p63_gameplay_lab_stage.glb");ByteArrayOutputStream data=new ByteArrayOutputStream()){
            byte[] chunk=new byte[8192];int count;while((count=input.read(chunk))!=-1){if(data.size()+count>2*1024*1024)throw new IllegalStateException("GLB_BUDGET");data.write(chunk,0,count);}glb=data.toByteArray();
        }
        ByteBuffer assetBytes=ByteBuffer.allocateDirect(glb.length);assetBytes.put(glb).flip();
        FilamentAsset imported=loader.createAsset(assetBytes);
        if(imported==null)throw new IllegalStateException("GLTFIO_IMPORT_FAILED");
        resources.loadResources(imported);scene.addEntities(imported.getEntities());
        System.out.println("GLTFIO_ASSET=PASS entities="+imported.getEntities().length);
        int cameraEntity=EntityManager.get().create();Camera camera=e.createCamera(cameraEntity);
        camera.setProjection(45,1,.1,100,Camera.Fov.VERTICAL);camera.lookAt(4,5,15,0,2.5,6,0,1,0);
        camera.setExposure(16,1.0f/125,100);
        int sunEntity=EntityManager.get().create();
        new LightManager.Builder(LightManager.Type.DIRECTIONAL).color(1,.96f,.90f)
            .intensity(100000).direction(-.5f,-1,-.5f).castShadows(false).build(e,sunEntity);
        scene.addEntity(sunEntity);
        float[] irradiance=new float[27];irradiance[0]=irradiance[1]=irradiance[2]=1;
        IndirectLight ambient=new IndirectLight.Builder().irradiance(3,irradiance).intensity(30000).build(e);
        scene.setIndirectLight(ambient);
        view.setScene(scene);view.setCamera(camera);view.setViewport(new Viewport(0,0,128,128));
        view.setPostProcessingEnabled(false);view.setSampleCount(1);view.setAntiAliasing(View.AntiAliasing.NONE);
        Renderer.ClearOptions clear=new Renderer.ClearOptions();clear.clear=true;clear.clearColor=new float[]{.02f,.03f,.04f,1};renderer.setClearOptions(clear);
        SwapChain swap=e.createSwapChain(128,128,SwapChainFlags.CONFIG_READABLE);
        SolumP3PhysicsLabFixtureGroup group=new SolumP3PhysicsLabFixtureGroup(assets,e,scene);
        try{
            if(!group.spawn(0).spawned)throw new IllegalStateException("LAB_SPAWN_FAILED_"+group.readback().reason);
            for(int frame=0;frame<8;frame++){
                boolean begun=false;for(int i=0;i<24&&!begun;i++){begun=renderer.beginFrame(swap,System.nanoTime());if(!begun)Thread.sleep(4);}
                if(!begun)throw new IllegalStateException("FRAME_NOT_ACCEPTED");
                renderer.render(view);
                if(frame==7){
                    ByteBuffer bytes=ByteBuffer.allocateDirect(128*128*4);CountDownLatch done=new CountDownLatch(1);
                    renderer.readPixels(0,0,128,128,new Texture.PixelBufferDescriptor(bytes,Texture.Format.RGBA,
                        Texture.Type.UBYTE,1,0,0,0,handler,done::countDown));
                    renderer.endFrame();e.flushAndWait();if(!done.await(10,TimeUnit.SECONDS))throw new IllegalStateException("READBACK_TIMEOUT");
                    bytes.rewind();byte[] raw=new byte[bytes.remaining()];bytes.get(raw);
                    Files.write(new File(out,"pixels.rgba").toPath(),raw);
                    int[] pixels=new int[128*128];
                    for(int p=0;p<pixels.length;p++)pixels[p]=((raw[p*4+3]&255)<<24)|((raw[p*4]&255)<<16)|((raw[p*4+1]&255)<<8)|(raw[p*4+2]&255);
                    Bitmap bitmap=Bitmap.createBitmap(pixels,128,128,Bitmap.Config.ARGB_8888);
                    try(FileOutputStream file=new FileOutputStream(new File(out,"frame.png"))){bitmap.compress(Bitmap.CompressFormat.PNG,100,file);}finally{bitmap.recycle();}
                }else{renderer.endFrame();e.flushAndWait();}
            }
            System.out.println("RENDER_BUNDLE_FRAME=PASS backend="+e.getBackend()+" resolution=128x128 accepted=8 presentedFPS=NOT_MEASURED");
        }finally{
            group.close();scene.removeEntities(imported.getEntities());loader.destroyAsset(imported);resources.destroy();loader.destroy();provider.destroyMaterials();provider.destroy();
            scene.removeEntity(sunEntity);e.destroyEntity(sunEntity);EntityManager.get().destroy(sunEntity);
            scene.setIndirectLight(null);e.destroyIndirectLight(ambient);
            e.flushAndWait();e.destroySwapChain(swap);e.destroyView(view);e.destroyRenderer(renderer);e.destroyScene(scene);
            e.destroyCameraComponent(cameraEntity);EntityManager.get().destroy(cameraEntity);e.destroy();thread.quitSafely();thread.join(3000);
        }
        System.exit(0);
    }
}
