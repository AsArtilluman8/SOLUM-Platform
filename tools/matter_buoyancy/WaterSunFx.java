package com.solum.engine.vfx;

import android.content.res.AssetManager;
import com.google.android.filament.*;
import java.lang.reflect.Method;

/** Connects packaged UDS Sun FX to a static or correctly reprojected view.
 * No private material copies, manual flare pixels, or fake unoccluded input. */
final class WaterSunFx implements AutoCloseable {
    private final Object flare,visibility,sky,controls;
    private final Method cloudTexture,cloudSampler,cloudW,cloudH,cloudBind,update,render;
    private final Method project,edgeGate,visibilityRender,visibilityBind,shaftRender,shaftHide;
    private final Object shaft;
    private final OceanBenchmark ocean;
    private final Camera camera;
    private final boolean moving;
    private final Scene shaftOverlayScene;
    private final View shaftOverlay;
    private final MaterialInstance shaftComposite;
    // The packaged shaft renderer publishes its composite on bit 1.
    private static final int SHAFT_LAYER=0x02;
    private boolean currentVisible,shaftReady;
    private int visibleFrames,shaftFrames,shaftOverlayFrames;
    private final int width,height;
    private final float[] solarUv=new float[3];
    private final float[] viewMatrix=new float[16];
    private final double[] projectionMatrix=new double[16];
    private final float[] dir;
    private final float aspect,horizon,brightness;

    WaterSunFx(AssetManager assets,OceanBenchmark ocean,Renderer renderer,Camera camera,
            int width,int height)throws Exception {
        this(assets,ocean,renderer,camera,width,height,null);
    }
    WaterSunFx(AssetManager assets,OceanBenchmark ocean,Renderer renderer,Camera camera,
            int width,int height,int[] blockers)throws Exception {
        this.width=width;this.height=height;aspect=(float)width/height;sky=ocean.sky;
        this.ocean=ocean;this.camera=camera;moving=blockers!=null;
        String pkg="com.solum.engine.environment.p63.";
        Class<?> f=Class.forName(pkg+"SolumUdsSunLensFlareRenderer");
        Class<?> v=Class.forName(pkg+"SolumCelestialVisibilityPass");
        Class<?> math=Class.forName(pkg+"SolumUdsSunLensFlare");
        controls=OceanBenchmark.call(ocean.controller,"getCelestialControls");
        Class<?> ctl=controls.getClass(),skyType=sky.getClass();
        ctl.getField("lensFlareEnabled").setBoolean(controls,true);
        if(moving){
            // Lake look uses the existing UDS star/bokeh/rainbow-ring assets.
            // Strength is local to this capture; the same current cloud and
            // scene occlusion remain authoritative, never draw fake discs.
            ctl.getField("lensFlareIntensity").setFloat(controls,.36f);
            ctl.getField("lensFlareScaleElements").setFloat(controls,1.10f);
        }
        cloudTexture=skyType.getMethod("getCloudCompositeTexture");
        cloudSampler=skyType.getMethod("getCloudCompositeSampler");
        cloudW=skyType.getMethod("getCloudCompositeWidth");cloudH=skyType.getMethod("getCloudCompositeHeight");
        cloudBind=f.getMethod("setCloudTransmittanceSource",Texture.class,TextureSampler.class,int.class,int.class);
        update=f.getMethod("update",ctl,float.class,float.class,float.class,float.class,float.class,
            float.class,boolean.class,boolean.class,int.class,int.class);
        render=f.getMethod("renderAfterMain",Renderer.class);
        Object lighting=ocean.environment.getClass().getField("lighting").get(ocean.environment);
        Object state=ocean.environment.getClass().getField("analyticSky").get(ocean.environment);
        dir=((float[])lighting.getClass().getField("sunVisualDirection").get(lighting)).clone();
        float[] sunRgb=(float[])lighting.getClass().getField("sunDiskColor").get(lighting);
        Class<?> st=state.getClass();
        float radius=st.getField("sunRadiusRadians").getFloat(state);
        project=math.getMethod("projectDirectionWithCameraMatrices",float[].class,float[].class,double[].class,float[].class);
        edgeGate=math.getMethod("edgeGate",float.class,float.class);
        boolean projected=(Boolean)project.invoke(null,dir,camera.getViewMatrix(viewMatrix),
            camera.getProjectionMatrix(projectionMatrix),solarUv);
        if(!projected&&!moving)throw new IllegalStateException("WATER_UDS_SUN_FX_OFFSCREEN");
        horizon=(Float)math.getMethod("discHorizonVisibility",float.class,float.class).invoke(null,dir[1],radius);
        float verticalFov=(float)Math.toDegrees(2.0*Math.atan(1.0/projectionMatrix[5]));
        if(!Float.isFinite(verticalFov)||verticalFov<=0||verticalFov>=180)
            throw new IllegalStateException("WATER_LENS_FOV_UNAVAILABLE");
        brightness=(Float)math.getMethod("clearSkyBrightnessFactor",float.class,float.class,float.class,float.class,
            float.class,float.class,float.class,float[].class,float.class).invoke(null,moving?.5f:solarUv[0],moving?.5f:solarUv[1],verticalFov,
            aspect,radius,st.getField("sunLimbDarkening").getFloat(state),
            st.getField("sunDiscVisibility").getFloat(state),sunRgb,ctl.getField("lensFlareBrightnessThreshold").getFloat(controls));
        flare=f.getConstructor(AssetManager.class,Engine.class,Camera.class).newInstance(assets,ocean.engine,camera);
        visibilityRender=v.getMethod("render",Renderer.class,Camera.class,int.class,int.class);
        visibilityBind=f.getMethod("setSceneVisibilitySource",Texture.class,TextureSampler.class,int.class,int.class,long.class);
        Object candidate=null,ray=null;
        Scene rayScene=null;
        View rayView=null;
        MaterialInstance rayComposite=null;
        Method rayRender=null,rayHide=null;
        try{
            if(!Boolean.TRUE.equals(OceanBenchmark.call(flare,"isAvailable")))
                throw new IllegalStateException("WATER_UDS_SUN_FX_ASSET_UNAVAILABLE:"+OceanBenchmark.call(flare,"getStatus"));
            candidate=v.getConstructor(AssetManager.class,Engine.class).newInstance(assets,ocean.engine);
            v.getMethod("bindBlockerEntities",int[].class,boolean.class).invoke(candidate,
                moving?blockers:new int[]{ocean.shore},!moving);
            if(moving){
                // In-scene HDR additive colour feeds Filament's *next* SSR
                // history. A camera-facing light shaft is not scene radiance
                // and must never be reflected in water. Keep the original
                // UDS trace/current masks and composite only after main.
                rayScene=ocean.engine.createScene();
                rayView=ocean.engine.createView();
                rayView.setName("SOLUM_Lake_UdsShaft_AfterMain");
                rayView.setScene(rayScene);
                rayView.setCamera(camera);
                rayView.setViewport(new Viewport(0,0,width,height));
                rayView.setPostProcessingEnabled(false);
                rayView.setBlendMode(View.BlendMode.TRANSLUCENT);
                rayView.setVisibleLayers(0xff,SHAFT_LAYER);
                rayView.setShadowingEnabled(false);
                rayView.setFrustumCullingEnabled(false);
                Class<?> rayType=Class.forName(pkg+"SolumUdsLightShaftRenderer");
                ray=rayType.getConstructor(AssetManager.class,Engine.class,Scene.class)
                    .newInstance(assets,ocean.engine,rayScene);
                int[] rayEntities=rayScene.getEntities();
                if(rayEntities.length!=1)throw new IllegalStateException("LAKE_SHAFT_COMPOSITE_ENTITY_UNAVAILABLE");
                RenderableManager rm=ocean.engine.getRenderableManager();
                int renderable=rm.getInstance(rayEntities[0]);
                if(renderable==0||rm.getPrimitiveCount(renderable)!=1)
                    throw new IllegalStateException("LAKE_SHAFT_COMPOSITE_RENDERABLE_INVALID");
                rayComposite=rm.getMaterialInstanceAt(renderable,0);
                if(!rayComposite.getMaterial().hasParameter("lakeOccluders"))
                    throw new IllegalStateException("LAKE_SHAFT_FOREGROUND_MASK_MATERIAL_MISSING");
                rayRender=rayType.getMethod("render",Renderer.class,Camera.class,int.class,int.class,ctl,st,
                    float.class,float.class,float.class,float.class,Texture.class,TextureSampler.class,long.class,
                    Texture.class,TextureSampler.class,long.class);
                rayHide=rayType.getMethod("hide",String.class);
            }else{
                if(!Boolean.TRUE.equals(visibilityRender.invoke(candidate,renderer,camera,width,height)))
                    throw new IllegalStateException("WATER_UDS_SUN_FX_VISIBILITY_UNAVAILABLE:"+OceanBenchmark.call(candidate,"getStatus"));
                bindVisibility(candidate);
            }
            visibility=candidate;
            shaft=ray;shaftRender=rayRender;shaftHide=rayHide;
            shaftOverlayScene=rayScene;shaftOverlay=rayView;
            shaftComposite=rayComposite;
        }catch(Exception failure){
            try{OceanBenchmark.call(flare,"release");}catch(Exception cleanup){failure.addSuppressed(cleanup);}
            if(candidate!=null)try{OceanBenchmark.call(candidate,"release");}catch(Exception cleanup){failure.addSuppressed(cleanup);}
            if(ray!=null)try{OceanBenchmark.call(ray,"release");}catch(Exception cleanup){failure.addSuppressed(cleanup);}
            if(rayView!=null)ocean.engine.destroyView(rayView);
            if(rayScene!=null)ocean.engine.destroyScene(rayScene);
            throw failure;
        }
    }

    private void bindVisibility(Object source)throws Exception{
        visibilityBind.invoke(flare,OceanBenchmark.call(source,"getColorTexture"),OceanBenchmark.call(source,"getColorSampler"),
            OceanBenchmark.call(source,"getWidth"),OceanBenchmark.call(source,"getHeight"),OceanBenchmark.call(source,"getVersion"));
    }

    boolean hasCurrentSunConsumer()throws Exception{
        if(!moving)return false;
        shaftReady=false;
        currentVisible=Boolean.TRUE.equals(project.invoke(null,dir,camera.getViewMatrix(viewMatrix),
            camera.getProjectionMatrix(projectionMatrix),solarUv))&&horizon>0&&
            (Float)edgeGate.invoke(null,solarUv[0],solarUv[1])>0;
        if(!currentVisible){
            shaftHide.invoke(shaft,"sun_offscreen_current_camera");
        }
        return currentVisible;
    }

    /** Outside beginFrame/endFrame; all inputs must be from the same shot sample. */
    void beforeWater(Renderer renderer)throws Exception{
        if(!moving||!currentVisible)return;
        // 240x135 at 540p, capped at 256px by the existing owner. Reuse the
        // same pass for both effects; the hull boundary no longer uses 1/8 res.
        currentVisible=Boolean.TRUE.equals(visibilityRender.invoke(visibility,renderer,camera,width*2,height*2));
        if(!currentVisible){
            shaftHide.invoke(shaft,"current_visibility_unavailable");
            return;
        }
        visibleFrames++;
        bindVisibility(visibility);
        Object state=ocean.environment.getClass().getField("analyticSky").get(ocean.environment);
        Texture mask=(Texture)OceanBenchmark.call(visibility,"getColorTexture");
        TextureSampler sampler=(TextureSampler)OceanBenchmark.call(visibility,"getColorSampler");
        shaftComposite.setParameter("lakeOccluders",mask,sampler);
        shaftReady=Boolean.TRUE.equals(shaftRender.invoke(shaft,renderer,camera,width,height,controls,state,
                solarUv[0],solarUv[1],horizon,solarUv[2],cloudTexture.invoke(sky),cloudSampler.invoke(sky),
                OceanBenchmark.call(sky,"getCloudCompositeVersion"),mask,sampler,OceanBenchmark.call(visibility,"getVersion")));
        if(shaftReady)shaftFrames++;
    }

    void afterWater(Renderer renderer)throws Exception {
        if(moving&&!currentVisible)return;
        if(shaftReady){
            renderer.render(shaftOverlay);
            shaftOverlayFrames++;
        }
        cloudBind.invoke(flare,cloudTexture.invoke(sky),cloudSampler.invoke(sky),cloudW.invoke(sky),cloudH.invoke(sky));
        boolean masks=Boolean.TRUE.equals(OceanBenchmark.call(flare,"hasCloudTransmittanceSource"))
            &&Boolean.TRUE.equals(OceanBenchmark.call(flare,"hasSceneVisibilitySource"));
        if(!masks)throw new IllegalStateException("WATER_UDS_SUN_FX_MASKS_UNAVAILABLE");
        boolean eligible=Boolean.TRUE.equals(update.invoke(flare,controls,solarUv[0],solarUv[1],aspect,
                horizon,brightness,solarUv[2],false,masks,width,height));
        if(eligible&&!Boolean.TRUE.equals(render.invoke(flare,renderer)))
            throw new IllegalStateException("WATER_UDS_SUN_FX_POSTPASS_FAILED:"+OceanBenchmark.call(flare,"getStatus"));
    }

    void logProof()throws Exception {
        System.out.println("WATER_SUN_FX_RENDERED="+OceanBenchmark.call(flare,"getPostTonemapRenderCount")
            +" ELEMENTS="+OceanBenchmark.call(flare,"getLastElementCount")+" SUN_U="+solarUv[0]+" SUN_V="+solarUv[1]
            +" CLEAR_BRIGHTNESS="+brightness
            +" "+OceanBenchmark.call(flare,"getStatus"));
        if(moving)System.out.println("WATER_MAP_UDS_FX VISIBILITY_FRAMES="+visibleFrames+" LIGHT_SHAFT_FRAMES="+shaftFrames
            +" SHAFT_OVERLAY_FRAMES="+shaftOverlayFrames+" SHAFT_COMPOSITE=AFTER_MAIN_EXCLUDED_FROM_SSR_HISTORY"
            +" "+OceanBenchmark.call(shaft,"getStatus")+" MASKS=CURRENT_CAMERA_ONLY FOREGROUND_GUARD=SHAFT_AND_FLARE");
    }

    @Override public void close()throws Exception {
        try{OceanBenchmark.call(flare,"release");}finally{
            try{if(shaft!=null)OceanBenchmark.call(shaft,"release");}finally{
                try{OceanBenchmark.call(visibility,"release");}finally{
                    if(shaftOverlay!=null)ocean.engine.destroyView(shaftOverlay);
                    if(shaftOverlayScene!=null)ocean.engine.destroyScene(shaftOverlayScene);
                }
            }
        }
    }
}
