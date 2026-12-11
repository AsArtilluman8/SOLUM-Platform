package com.solum.engine.vfx;

import com.google.android.filament.*;
import android.os.Handler;
import java.nio.ByteBuffer;

/** Lake-shot reflection source. Shares the authored scene entities, lights and IBL.
 * One half-linear-resolution Filament pass; no water recursion, sky disk, or post FX. */
final class LakePlanarReflection implements AutoCloseable {
    private final Engine engine;
    private final float level;
    private final int width,height;
    private final double[] model=new double[16],projection=new double[16],ordinary=new double[16],cull=new double[16];
    private Scene scene;
    private View view;
    private Camera camera;
    private int cameraEntity;
    private Texture colour,depth;
    private Skybox clear;
    private RenderTarget target;
    private int frames;

    LakePlanarReflection(OceanBenchmark ocean,MapLakeDressing dressing,
            int sourceWidth,int sourceHeight,float level) {
        this.engine=ocean.engine;this.level=level;width=sourceWidth/2;height=sourceHeight/2;
        try {
            scene=engine.createScene();
            scene.addEntities(dressing.reflectionScenery());
            scene.addEntities(dressing.reflectionLights(ocean.sun));
            scene.setIndirectLight(ocean.dayIbl);
            // Same zero-alpha skybox clear as the bed colour source. The
            // primary view supplies actual sky/cloud radiance when no land hits.
            clear=new Skybox.Builder().color(0,0,0,0).build(engine);scene.setSkybox(clear);
            colour=new Texture.Builder().width(width).height(height).levels(1)
                .sampler(Texture.Sampler.SAMPLER_2D).format(Texture.InternalFormat.RGBA16F)
                .usage(Texture.Usage.COLOR_ATTACHMENT|Texture.Usage.SAMPLEABLE|Texture.Usage.BLIT_SRC).build(engine);
            depth=new Texture.Builder().width(width).height(height).levels(1)
                .sampler(Texture.Sampler.SAMPLER_2D).format(Texture.InternalFormat.DEPTH32F)
                .usage(Texture.Usage.DEPTH_ATTACHMENT).build(engine);
            target=new RenderTarget.Builder().texture(RenderTarget.AttachmentPoint.COLOR,colour)
                .texture(RenderTarget.AttachmentPoint.DEPTH,depth).build(engine);
            cameraEntity=EntityManager.get().create();camera=engine.createCamera(cameraEntity);
            view=engine.createView();view.setName("SOLUM_Lake_PlanarReflection");
            view.setScene(scene);view.setCamera(camera);view.setRenderTarget(target);
            view.setVisibleLayers(0xff,1);
            view.setViewport(new Viewport(0,0,width,height));view.setSampleCount(1);
            view.setPostProcessingEnabled(false);view.setShadowingEnabled(false);
        }catch(RuntimeException failure){close();throw failure;}
    }

    void bind(MaterialInstance water){
        water.setParameter("lakePlanar",colour,new TextureSampler(TextureSampler.MinFilter.LINEAR,
            TextureSampler.MagFilter.LINEAR,TextureSampler.WrapMode.CLAMP_TO_EDGE));
    }

    boolean prepare(Camera source){
        source.getModelMatrix(model);source.getProjectionMatrix(ordinary);
        if(!prepareMirror(model,ordinary,projection,level))return false;
        camera.setModelMatrix(model);
        // OpenGL depth convention is the public Camera API. Keep ordinary
        // culling bounds (conservative) while the oblique near plane removes
        // submerged primitives in the rasterizer.
        source.getCullingProjectionMatrix(cull);
        camera.setCustomProjection(projection,cull,source.getNear(),source.getCullingFar());
        camera.setExposure(source.getAperture(),source.getShutterSpeed(),source.getSensitivity());
        return true;
    }

    void render(Renderer renderer){renderer.render(view);frames++;}

    /** Reflected view basis with Y of the reflected view image reversed.
     * Reflection across the water changes handedness; flip local up to
     * restore a proper camera basis. Projection uses an oblique near plane. */
    static boolean prepareMirror(double[] model,double[] ordinary,double[] out,double level){
        if(!(model[13]>level+.03&&ordinary[0]>0&&ordinary[5]>0&&ordinary[14]<0&&ordinary[11]==-1
                &&ordinary[8]==0&&ordinary[9]==0))return false;
        model[1]=-model[1];model[4]=-model[4];model[6]=-model[6];
        model[9]=-model[9];model[13]=2*level-model[13];
        double x=model[1],y=model[5],z=model[9],w=model[13]-level-.004;
        double d=x*Math.copySign(1.0,x)/ordinary[0]+y*Math.copySign(1.0,y)/ordinary[5]
            -z+w*(1.0+ordinary[10])/ordinary[14];
        if(!Double.isFinite(d)||d<=.001)return false;
        System.arraycopy(ordinary,0,out,0,16);
        double s=2.0/d;
        out[2]=x*s;out[6]=y*s;out[10]=z*s-ordinary[11];out[14]=w*s;
        return true;
    }

    void logProof(){
        System.out.println("WATER_LAKE_PLANAR_REFLECTION OWNER=FILAMENT_AUX_VIEW WIDTH="+width+" HEIGHT="+height
            +" FRAMES="+frames+" CURRENT_CAMERA=true RECEIVER=ABOVE_MEAN_WATER NO_WATER_RECURSION=true");
    }
    void readSource(Renderer renderer,ByteBuffer out,Handler handler,Runnable complete){
        renderer.readPixels(target,0,0,width,height,new Texture.PixelBufferDescriptor(
            out,Texture.Format.RGBA,Texture.Type.FLOAT,1,0,0,0,handler,complete));
    }

    @Override public void close(){
        if(view!=null){view.setRenderTarget(null);engine.destroyView(view);}
        if(target!=null)engine.destroyRenderTarget(target);
        if(depth!=null)engine.destroyTexture(depth);
        if(colour!=null)engine.destroyTexture(colour);
        if(cameraEntity!=0){engine.destroyCameraComponent(cameraEntity);EntityManager.get().destroy(cameraEntity);}
        if(scene!=null){scene.setSkybox(null);scene.setIndirectLight(null);engine.destroyScene(scene);}
        if(clear!=null)engine.destroySkybox(clear);
    }
}
