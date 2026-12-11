package com.solum.engine.vfx;
import android.content.res.AssetManager;
import android.graphics.Bitmap;
import android.os.*;
import com.google.android.filament.*;
import com.solum.engine.physics.*;
import java.io.*;
import java.nio.*;
import java.nio.file.*;
import java.util.concurrent.*;

/** Same existing P3 owner/Jolt fixed steps, existing bounded hardware Reel encoder. */
public final class WaterPreview {
    public static void main(String[] args){try{run(args);System.exit(0);}catch(Throwable e){e.printStackTrace(System.err);System.exit(2);}}
    static void run(String[] args)throws Exception{
        File out=new File(args[2]);out.mkdirs();int frames=Integer.parseInt(args[3]);
        boolean fractureMode=args.length>4&&args[4].equals("FRACTURE");
        boolean appFracture=args.length>4&&args[4].equals("APP_FRACTURE");
        SolumP3PhysicsLabFixtureGroup.Scenario scenario=fractureMode?SolumP3PhysicsLabFixtureGroup.Scenario.DEFORMATION:
            (appFracture?SolumP3PhysicsLabFixtureGroup.Scenario.FRACTURE:(args.length>4?SolumP3PhysicsLabFixtureGroup.Scenario.valueOf(args[4]):SolumP3PhysicsLabFixtureGroup.Scenario.WATER));
        boolean deform=scenario==SolumP3PhysicsLabFixtureGroup.Scenario.DEFORMATION||appFracture;
        int focus=args.length>5?Integer.parseInt(args[5]):1;
        if(focus<0||focus>2)throw new IllegalArgumentException("PANEL_FOCUS_BUDGET");
        int width=deform?960:640,height=deform?540:360;
        if(frames<1||frames>720)throw new IllegalArgumentException("CAPTURE_BUDGET");
        AssetManager a=AssetManager.class.getDeclaredConstructor().newInstance();
        AssetManager.class.getMethod("addAssetPath",String.class).invoke(a,args[0]);
        if(!args[1].isEmpty())AssetManager.class.getMethod("addAssetPath",String.class).invoke(a,args[1]);
        Filament.init();Engine e=Engine.create(Engine.Backend.VULKAN);
        if(e.getBackend()!=Engine.Backend.VULKAN)throw new IllegalStateException("BACKEND_MISMATCH");
        HandlerThread thread=new HandlerThread("water-readback");thread.start();Handler handler=new Handler(thread.getLooper());
        Scene scene=e.createScene();Renderer renderer=e.createRenderer();View view=e.createView();
        int ce=EntityManager.get().create();Camera camera=e.createCamera(ce);
        camera.setProjection(45,(double)width/height,.1,100,Camera.Fov.VERTICAL);
        if(deform){camera.setProjection(32,(double)width/height,.1,100,Camera.Fov.VERTICAL);
            double focusX=fractureMode||appFracture?0:(focus-1)*2.2;
            camera.lookAt(focusX+2.45,4.15,9.2,focusX,3.35,6,0,1,0);
            if(fractureMode||appFracture){camera.setProjection(36,(double)width/height,.1,100,Camera.Fov.VERTICAL);
                camera.lookAt(2.5,4.35,10.7,0,2.65,6,0,1,0);}
        }else camera.lookAt(0,5.7,15,0,2.5,6,0,1,0);
        camera.setExposure(16,1f/125,100);view.setScene(scene);view.setCamera(camera);view.setViewport(new Viewport(0,0,width,height));
        view.setPostProcessingEnabled(true);view.setSampleCount(1);view.setAntiAliasing(View.AntiAliasing.FXAA);
        Renderer.ClearOptions clear=new Renderer.ClearOptions();clear.clear=true;clear.clearColor=new float[]{.04f,.055f,.075f,1};renderer.setClearOptions(clear);
        int sun=EntityManager.get().create();new LightManager.Builder(LightManager.Type.DIRECTIONAL)
            .color(1,.96f,.9f).intensity(100000).direction(-.5f,-1,-.5f).castShadows(deform).build(e,sun);scene.addEntity(sun);
        float[] sh=new float[27];sh[0]=sh[1]=sh[2]=1;
        Texture studio=null;ByteBuffer studioPixels=null;
        if(deform){
            // Small actual lighting cubemap, not a painted dent/normal map.
            int size=32;studioPixels=ByteBuffer.allocateDirect(6*size*size*3*4).order(ByteOrder.nativeOrder());
            int[] offsets=new int[6];
            for(int face=0;face<6;face++){
                offsets[face]=studioPixels.position();
                for(int y=0;y<size;y++)for(int x=0;x<size;x++){
                    float u=2f*(x+.5f)/size-1,v=2f*(y+.5f)/size-1;
                    float value=face==2?1.8f:face==3?.12f:.45f;
                    if(face==4&&((u>-.85f&&u<-.35f)||(u>.45f&&u<.65f)))value=4f;
                    value*=1-.12f*v;
                    studioPixels.putFloat(value*.94f).putFloat(value*.97f).putFloat(value);
                }
            }
            studioPixels.flip();studio=new Texture.Builder().width(size).height(size).levels(6)
                .sampler(Texture.Sampler.SAMPLER_CUBEMAP).format(Texture.InternalFormat.R11F_G11F_B10F).build(e);
            Texture.PrefilterOptions options=new Texture.PrefilterOptions();options.sampleCount=32;options.mirror=false;
            studio.generatePrefilterMipmap(e,new Texture.PixelBufferDescriptor(studioPixels,Texture.Format.RGB,Texture.Type.FLOAT),offsets,options);
        }
        // Raking key light must dominate the inspection, otherwise uniform SH
        // fill washes out the curvature contrast. Water presentation is unchanged.
        IndirectLight.Builder ibl=new IndirectLight.Builder().irradiance(3,sh).intensity(deform?1000:30000);
        if(studio!=null)ibl.reflections(studio);
        IndirectLight ambient=ibl.build(e);scene.setIndirectLight(ambient);
        SolumP3PhysicsLabFixtureGroup group=fractureMode?null:new SolumP3PhysicsLabFixtureGroup(a,e,scene,0,1.25f,6,scenario);
        SolumFractureLabFixtureGroup fracture=fractureMode?new SolumFractureLabFixtureGroup(a,e,scene,focus):null;
        StringBuilder trace=new StringBuilder("frame,panel,statistics\n");
        try(SolumReelRecorder reel=new SolumReelRecorder(e,out,width,height,0,frames)){
            if(!fractureMode){
                SolumP3PhysicsLabFixtureGroup.Readback state=group.spawn(0);
                if(!state.spawned)throw new IllegalStateException("WATER_SPAWN_FAILED:"+state.reason);
                if(deform&&!appFracture)group.isolatePanel(focus);
                group.toggleRun(0);
            }
            for(int frame=0;frame<frames;frame++){
                boolean begun=false;for(int retry=0;retry<60&&!begun;retry++){begun=renderer.beginFrame(reel.swap,System.nanoTime());if(!begun)Thread.sleep(4);}
                if(!begun)throw new IllegalStateException("FRAME_REFUSED");
                if(fractureMode)fracture.advance(frame);else group.advanceInsideAcceptedFrame(frame*16_666_667L);
                renderer.render(view);
                if(fractureMode&&frame%6==0)trace.append(frame).append(',').append(focus).append(',').append(java.util.Arrays.toString(fracture.statistics())).append('\n');
                else if(appFracture&&frame%6==0)trace.append(frame).append(",0,").append(java.util.Arrays.toString(group.fractureStatistics())).append('\n');
                else if(deform&&frame%6==0)for(int i=0;i<3;i++)trace.append(frame).append(',').append(i).append(',').append(java.util.Arrays.toString(group.panelStatistics(i))).append('\n');
                if(reel.sample(frame)||(fractureMode&&(frame==6||frame==18||frame==45||frame==90))||(deform&&(frame==90||frame==285||frame==330||frame==420))){
                    ByteBuffer pixels=ByteBuffer.allocateDirect(width*height*4);CountDownLatch latch=new CountDownLatch(1);
                    renderer.readPixels(0,0,width,height,new Texture.PixelBufferDescriptor(pixels,Texture.Format.RGBA,Texture.Type.UBYTE,1,0,0,0,handler,latch::countDown));
                    renderer.endFrame();e.flushAndWait();if(!latch.await(10,TimeUnit.SECONDS))throw new IllegalStateException("READBACK_TIMEOUT");
                    pixels.rewind();byte[] raw=new byte[pixels.remaining()];pixels.get(raw);int[] argb=new int[width*height];
                    // Validated Vulkan readback agrees with hardware Reel orientation (top-left).
                    for(int y=0;y<height;y++)for(int x=0;x<width;x++){
                        int src=(y*width+x)*4;argb[y*width+x]=((raw[src+3]&255)<<24)|((raw[src]&255)<<16)|((raw[src+1]&255)<<8)|(raw[src+2]&255);
                    }
                    Bitmap bmp=Bitmap.createBitmap(argb,width,height,Bitmap.Config.ARGB_8888);
                    try(FileOutputStream f=new FileOutputStream(new File(out,"frame_"+frame+".png"))){bmp.compress(Bitmap.CompressFormat.PNG,100,f);}finally{bmp.recycle();}
                }else renderer.endFrame();
                reel.submitted(frame);
            }
            reel.finish();
            if(!fractureMode){group.toggleRun(frames*16_666_667L);Files.write(new File(out,"authoring.bin").toPath(),group.captureAuthoring().encode());}
            if(deform){
                Files.write(new File(out,"trace.csv").toPath(),trace.toString().getBytes(java.nio.charset.StandardCharsets.UTF_8));
                long stale=fractureMode?fracture.unavailableSlots():group.panelUnavailableSlots();
                if(stale!=0)throw new IllegalStateException("PANEL_UPLOAD_STALE_FRAMES_"+stale);
                System.out.println("PANEL_UPLOADS="+(fractureMode?fracture.uploads():group.panelUploads())+" STALE_SLOTS="+stale);
                if(fractureMode){double[] stats=fracture.statistics();
                    if(stats[0]!=1||stats[8]!=1)throw new IllegalStateException("FRACTURE_CONTACT_OR_COMMIT_NOT_PROVEN_"+java.util.Arrays.toString(stats));
                    System.out.println("FRACTURE_FINAL="+java.util.Arrays.toString(stats));}
                if(appFracture){double[] stats=group.fractureStatistics();
                    if(stats[0]!=1||stats[8]!=1)throw new IllegalStateException("P3_FRACTURE_CONTACT_NOT_PROVEN");
                    System.out.println("P3_FRACTURE_FINAL="+java.util.Arrays.toString(stats));}
            }
            System.out.println("WATER_CAPTURE_NATIVE_JOLT_VULKAN_PASS frames="+frames+" ticks="+(fractureMode?frames-1:group.readback().fixedTicks));
        }finally{
            if(group!=null)group.close();if(fracture!=null)fracture.close();scene.removeEntity(sun);e.destroyEntity(sun);EntityManager.get().destroy(sun);
            scene.setIndirectLight(null);e.destroyIndirectLight(ambient);if(studio!=null)e.destroyTexture(studio);
            e.destroyView(view);e.destroyRenderer(renderer);e.destroyScene(scene);
            e.destroyCameraComponent(ce);EntityManager.get().destroy(ce);e.destroy();thread.quitSafely();thread.join(3000);
        }
    }
}
