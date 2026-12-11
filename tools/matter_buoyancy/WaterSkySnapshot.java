package com.solum.engine.vfx;

import com.google.android.filament.*;

/** Bounded sky-only radiance capture using the SAME Filament/UDS owners.
 * One cold snapshot,not per-frame dynamic reflections or another renderer. */
final class WaterSkySnapshot {
    static Texture capture(OceanBenchmark owner,Renderer renderer,Camera source,int width,int height,boolean prefilter)throws Exception {
        final int side=128;Engine e=owner.engine;
        Texture cube=null,depth=null,filtered=null;View view=null;Camera camera=null;
        int cameraEntity=0;RenderTarget[] targets=new RenderTarget[6];
        Renderer captureRenderer=e.createRenderer();
        SwapChain captureSwap=e.createSwapChain(side,side,SwapChainFlags.CONFIG_READABLE);
        Object context=null,filter=null;boolean returned=false;
        final boolean excludeSolarDisc=owner.lakeCinematic;
        try{
            if(!Texture.isTextureFormatMipmappable(e,Texture.InternalFormat.RGBA16F))
                throw new IllegalStateException("SKY_SNAPSHOT_FORMAT_UNAVAILABLE");
            cube=new Texture.Builder().width(side).height(side).levels(8).sampler(Texture.Sampler.SAMPLER_CUBEMAP)
                .format(Texture.InternalFormat.RGBA16F).usage(Texture.Usage.COLOR_ATTACHMENT|Texture.Usage.SAMPLEABLE|Texture.Usage.GEN_MIPMAPPABLE).build(e);
            depth=new Texture.Builder().width(side).height(side).levels(1).sampler(Texture.Sampler.SAMPLER_2D)
                .format(Texture.InternalFormat.DEPTH32F).usage(Texture.Usage.DEPTH_ATTACHMENT).build(e);
            view=e.createView();view.setScene(owner.scene);view.setViewport(new Viewport(0,0,side,side));
            view.setVisibleLayers(0xff,0x02); // Existing UDS sky bit,exclude all world geometry.
            view.setPostProcessingEnabled(false);view.setSampleCount(1);view.setAntiAliasing(View.AntiAliasing.NONE);view.setShadowingEnabled(false);
            cameraEntity=EntityManager.get().create();camera=e.createCamera(cameraEntity);
            camera.setExposure(1f);camera.setProjection(90,1,.1,5000,Camera.Fov.VERTICAL);view.setCamera(camera);
            float[] position=source.getPosition(null);
            double[][] directions={{1,0,0,0,-1,0},{-1,0,0,0,-1,0},{0,1,0,0,0,1},
                {0,-1,0,0,0,-1},{0,0,1,0,-1,0},{0,0,-1,0,-1,0}};
            Texture.CubemapFace[] faces=Texture.CubemapFace.values();
            for(int i=0;i<6;i++){
                double[] d=directions[i];camera.lookAt(position[0],position[1],position[2],
                    position[0]+d[0],position[1]+d[1],position[2]+d[2],d[3],d[4],d[5]);
                targets[i]=new RenderTarget.Builder().texture(RenderTarget.AttachmentPoint.COLOR,cube)
                    .face(RenderTarget.AttachmentPoint.COLOR,faces[i]).texture(RenderTarget.AttachmentPoint.DEPTH,depth).build(e);
                view.setRenderTarget(targets[i]);
                // The cloud owner calls Renderer.render(),not standalone.
                // It MUST execute inside an accepted beginFrame/endFrame.
                // Isolate setup frame state from the later video Renderer.
                begin(captureRenderer,captureSwap);
                try{
                    owner.advanceEnvironment(camera,0f);
                    owner.prepareCurrentAt(captureRenderer,camera,side,side,excludeSolarDisc);
                    captureRenderer.render(view);
                }
                finally{captureRenderer.endFrame();}
                e.flushAndWait();
            }
            e.flushAndWait();cube.generateMipmaps(e);
            if(prefilter){
                Class<?> contextType=Class.forName("com.google.android.filament.utils.IBLPrefilterContext");
                context=contextType.getConstructor(Engine.class).newInstance(e);
                Class<?> filterType=Class.forName("com.google.android.filament.utils.IBLPrefilterContext$SpecularFilter");
                filter=filterType.getConstructor(contextType).newInstance(context);
                filtered=(Texture)filterType.getMethod("run",Texture.class).invoke(filter,cube);e.flushAndWait();
            }else{
                // Diagnostic isolation of the prefilter boundary. Ordinary
                // mipmaps are NOT a GGX convolution or final rough-IBL parity.
                e.flushAndWait();filtered=cube;cube=null;
            }
            if(filtered==null)throw new IllegalStateException("SKY_SNAPSHOT_PREFILTER_FAILED");
            // UDS owns three auxiliary Views that retain the camera. Restore
            // them BEFORE destroying this temporary capture camera/targets.
            begin(captureRenderer,captureSwap);
            try{owner.prepareAt(captureRenderer,source,width,height,0f);}
            finally{captureRenderer.endFrame();}
            e.flushAndWait();
            System.out.println("WATER_SKY_SNAPSHOT OWNER=EXISTING_UDS_FILAMENT FACES=6 SIDE=128 COLOR=RGBA16F_LINEAR SKY_ONLY=true TIME_ADVANCE=0 CADENCE=ONCE_AT_SETUP DYNAMIC_SCENE_REFLECTION=false SOLAR_DISC_BAKED="+(!excludeSolarDisc)+" MAIN_SKY_RESTORED=true PREFILTER="+prefilter);
            returned=true;return filtered;
        }finally{
            if(filter!=null)OceanBenchmark.call(filter,"destroy");if(context!=null)OceanBenchmark.call(context,"destroy");
            if(view!=null){view.setRenderTarget(null);e.destroyView(view);}
            if(cameraEntity!=0){e.destroyCameraComponent(cameraEntity);EntityManager.get().destroy(cameraEntity);}
            for(RenderTarget target:targets)if(target!=null)e.destroyRenderTarget(target);
            if(depth!=null)e.destroyTexture(depth);if(cube!=null)e.destroyTexture(cube);
            if(filtered!=null&&!returned)e.destroyTexture(filtered);
            e.destroyRenderer(captureRenderer);e.destroySwapChain(captureSwap);
        }
    }
    private static void begin(Renderer renderer,SwapChain swap)throws Exception {
        long deadline=System.nanoTime()+3_000_000_000L;
        while(!renderer.beginFrame(swap,System.nanoTime())){
            if(System.nanoTime()>=deadline)throw new IllegalStateException("SKY_CAPTURE_FRAME_REFUSED_3S");
            Thread.sleep(4);
        }
    }
}
