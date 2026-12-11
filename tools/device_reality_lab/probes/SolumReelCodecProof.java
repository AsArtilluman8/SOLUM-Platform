package com.solum.engine.vfx;

import com.google.android.filament.*;
import java.io.File;

/** Six tiny frames only: actual Vulkan -> hardware codec -> muxer boundary control. */
public final class SolumReelCodecProof {
    public static void main(String[] args) throws Exception {
        Thread.setDefaultUncaughtExceptionHandler((thread,failure)->{
            System.err.println("OWNER=ReelCodecProof REASON_CODE=DEVICE_CONTROL_FAILURE"
                +" EXPECTED=6_ENCODED_FRAMES ACTUAL="+failure+" ACTION_TAKEN=STOP_PROBE");
            failure.printStackTrace(System.err);System.err.flush();System.exit(1);
        });
        System.out.println("REEL_STAGE=JAVA_ENTERED");System.out.flush();
        Filament.init();
        System.out.println("REEL_STAGE=FILAMENT_INIT");System.out.flush();
        Engine engine=Engine.create(Engine.Backend.VULKAN);
        System.out.println("REEL_STAGE=ENGINE_CREATED");System.out.flush();
        Renderer renderer=engine.createRenderer();
        Scene scene=engine.createScene();View view=engine.createView();
        int entity=EntityManager.get().create();Camera camera=engine.createCamera(entity);
        view.setCamera(camera);view.setScene(scene);view.setViewport(new Viewport(0,0,320,240));
        view.setPostProcessingEnabled(false);
        SolumReelEncoder encoder=null;SwapChain swap=null;
        long start=System.nanoTime();
        try {
            encoder=new SolumReelEncoder(new File(args[0]),320,240);
            swap=engine.createSwapChain(encoder.surface());
            for(int frame=0;frame<6;frame++) {
                Renderer.ClearOptions clear=new Renderer.ClearOptions();clear.clear=true;
                clear.clearColor=new float[]{frame%3==0?1:0,frame%3==1?1:0,frame%3==2?1:0,1};
                renderer.setClearOptions(clear);
                boolean accepted=false;
                for(int retry=0;retry<8 && !accepted;retry++) {
                    accepted=renderer.beginFrame(swap,System.nanoTime());
                    if(!accepted)Thread.sleep(4);
                }
                if(!accepted)throw new IllegalStateException("REEL_FRAME_REJECTED:"+frame);
                renderer.setPresentationTime(frame*1_000_000_000L/60);
                renderer.render(view);renderer.endFrame();engine.flushAndWait();
                encoder.drain(false);Thread.sleep(100);
            }
            encoder.finish(6);
            System.out.println("REEL_CONTROL=COMPLETE CODEC="+encoder.codecName+" FRAMES="+encoder.packets()
                +" WALL_MS="+(System.nanoTime()-start)/1_000_000L);
        } finally {
            if(swap!=null)engine.destroySwapChain(swap);
            engine.flushAndWait();if(encoder!=null)encoder.close();
            engine.destroyView(view);engine.destroyScene(scene);engine.destroyRenderer(renderer);
            engine.destroyCameraComponent(entity);EntityManager.get().destroy(entity);engine.destroy();
        }
        System.exit(0);
    }
}
