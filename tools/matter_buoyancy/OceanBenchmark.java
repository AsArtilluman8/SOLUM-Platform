package com.solum.engine.vfx;

import android.content.res.AssetManager;
import android.graphics.Bitmap;
import android.graphics.BitmapFactory;
import com.google.android.filament.*;
import java.io.*;
import java.nio.*;
import java.lang.reflect.*;

/** Cold scene fixture ONLY: packaged UDS owner + CC0 shore,not a new sky/physics owner. */
final class OceanBenchmark implements AutoCloseable {
    // At the 720p middle camera, the solved bed endpoints lie past y=750
    // on the old .90 projection. Cover the refracted receiver, not just
    // the visible water. No extra pass, texture pixels, or main-camera FOV.
    static final float LAKE_BED_CAPTURE_SCALE=.76f;
    final Engine engine; final Scene scene; final int sun;
    Object controller,sky; Method update,prepare,cloudRender,skyUpdate,release,presentedIdentity,cameraPosition;
    final float[] actualCamera=new float[3];
    long frames;
    final boolean sunsetReview;
    final boolean parkPond;
    final boolean lakeCinematic;
    private Field stateWind,windX,windZ,windPhase,windGust,windSpeed;
    private Object dreamProfile;
    private float[] dreamIrradiance;
    private float dreamFogDensity=1,dreamFogDistance=1;
    final Texture[] grounds=new Texture[4];
    boolean sunsetReviewLogged;
    Object environment; Material sand;MaterialInstance sandInstance;
    VertexBuffer vb;IndexBuffer ib;int shore;
    final Texture[] textures=new Texture[3];
    final int bedColumns=OceanFixtureData.BED_COLUMNS,bedRows=OceanFixtureData.BED_ROWS;
    final double[] bedBounds;
    final float[] bedSamples;
    float fixtureBedHeight(float px,float pz){
        double u=Math.max(0,Math.min(bedColumns-1,(px-bedBounds[0])/(bedBounds[1]-bedBounds[0])*(bedColumns-1)));
        double v=Math.max(0,Math.min(bedRows-1,(pz-bedBounds[2])/(bedBounds[3]-bedBounds[2])*(bedRows-1)));
        int ix=Math.min((int)u,bedColumns-2),iz=Math.min((int)v,bedRows-2);double a=u-ix,b=v-iz;
        return (float)((1-b)*((1-a)*bedSamples[iz*bedColumns+ix]+a*bedSamples[iz*bedColumns+ix+1])
            +b*((1-a)*bedSamples[(iz+1)*bedColumns+ix]+a*bedSamples[(iz+1)*bedColumns+ix+1]));
    }
    Texture dayRadiance;IndirectLight dayIbl;
    Scene bedSourceScene;View bedSourceView;RenderTarget bedSourceTarget;
    Texture bedSourceColour,bedSourceDepth;Skybox bedSourceBackground;Camera bedSourceCamera;
    int bedSourceCameraEntity;long bedSourceFrames;
    final float[] bedSourceModel=new float[16];final double[] bedSourceProjection=new double[16];
    static byte[] bytes(AssetManager assets,String path)throws Exception {
        try(InputStream s=assets.open(path);ByteArrayOutputStream b=new ByteArrayOutputStream()){
            byte[] chunk=new byte[8192];for(int n;(n=s.read(chunk))>0;)b.write(chunk,0,n);return b.toByteArray();
        }
    }
    static Object call(Object target,String name)throws Exception{return target.getClass().getMethod(name).invoke(target);}
    void bindShoreSurf(double[] wave,double runupWidth,float waterY){
        sandInstance.setParameter("waveBounds",(float)wave[0],(float)wave[1],(float)wave[2],(float)wave[3]);
        sandInstance.setParameter("waveShape",(float)wave[4],(float)wave[5],(float)wave[6],waterY);
        sandInstance.setParameter("waveSpeed",(float)wave[7],(float)wave[8]);
        sandInstance.setParameter("waveWind",(float)wave[12]);
        sandInstance.setParameter("bedMaskDepth",(float)bedBounds[4]);
        sandInstance.setParameter("bedRunupWidth",(float)runupWidth);
    }
    void setShoreSurfTime(float time){sandInstance.setParameter("simulationTime",time);}
    OceanBenchmark(Engine e,Scene sc,AssetManager assets,View view,int sun,float waterY,
            boolean openShelf,boolean cloudHistory,boolean sunset,boolean sunsetReview,boolean sunFx,
            boolean parkPond,boolean terrace,boolean mapLake,boolean lakeCinematic)throws Exception {
        bedBounds=mapLake?OceanFixtureData.mapLakeBounds():terrace?OceanFixtureData.terraceBounds():parkPond?OceanFixtureData.pondBounds():OceanFixtureData.bedBounds();
        bedSamples=mapLake?OceanFixtureData.authorMapLake(waterY,bedBounds):terrace?OceanFixtureData.authorPool(waterY,bedBounds):parkPond?OceanFixtureData.authorPond(waterY,bedBounds):
            OceanFixtureData.authorBed(waterY,openShelf,bedBounds);
        engine=e;scene=sc;this.sun=sun;this.sunsetReview=sunsetReview;this.parkPond=parkPond;
        this.lakeCinematic=lakeCinematic;
        try {
            String cloudPath="env/p63/cloud_temporal_resolve_mobile.filamat";
            byte[] digest=java.security.MessageDigest.getInstance("SHA-256").digest(bytes(assets,cloudPath));
            StringBuilder hex=new StringBuilder();for(byte value:digest)hex.append(String.format(java.util.Locale.ROOT,"%02x",value&255));
            System.out.println("WATER_UDS_RESOLVE_ASSET="+cloudPath+" SHA256="+hex);
            // Existing packaged HDR + accepted Filament prefilter,once at setup.
            // Prepared day IBL is NOT a dynamic capture of moving UDS clouds.
            Class.forName("com.google.android.filament.utils.Utils").getMethod("init").invoke(null);
            if(!terrace&&!mapLake){
            Class<?> hdrType=Class.forName("com.google.android.filament.utils.HDRLoader");
            Class<?> options=Class.forName("com.google.android.filament.utils.HDRLoader$Options");
            Texture hdr=(Texture)hdrType.getMethod("createTexture",Engine.class,Buffer.class,options)
                .invoke(hdrType.getField("INSTANCE").get(null),e,ByteBuffer.wrap(bytes(assets,"env/p63/beach/ocean_ibl.hdr")),options.getConstructor().newInstance());
            if(hdr==null)throw new IllegalStateException("PREPARED_DAY_HDR_DECODE_FAILED");
            Object context=null,equirect=null,filter=null;Texture cubemap=null;
            try{
                Class<?> contextType=Class.forName("com.google.android.filament.utils.IBLPrefilterContext");
                context=contextType.getConstructor(Engine.class).newInstance(e);
                Class<?> eq=Class.forName("com.google.android.filament.utils.IBLPrefilterContext$EquirectangularToCubemap");
                equirect=eq.getConstructor(contextType).newInstance(context);cubemap=(Texture)eq.getMethod("run",Texture.class).invoke(equirect,hdr);
                Class<?> spec=Class.forName("com.google.android.filament.utils.IBLPrefilterContext$SpecularFilter");
                filter=spec.getConstructor(contextType).newInstance(context);dayRadiance=(Texture)spec.getMethod("run",Texture.class).invoke(filter,cubemap);
            }finally{
                if(filter!=null)call(filter,"destroy");if(equirect!=null)call(equirect,"destroy");if(context!=null)call(context,"destroy");
                if(cubemap!=null)e.destroyTexture(cubemap);e.destroyTexture(hdr);
            }
            float[] sh=new float[27];sh[0]=sh[1]=sh[2]=1;
            // Same prepared HDR relationship as SceneRuntimeCore: intensity1,
            // camera exposure1(+user compensation),not the lab's EV15/18000lux.
            dayIbl=new IndirectLight.Builder().reflections(dayRadiance).irradiance(3,sh).intensity(1).build(e);sc.setIndirectLight(dayIbl);
            System.out.println("WATER_IBL_OWNER=EXISTING_FILAMENT_HDR_PREFILTER ASSET=CC0_Kloofendal_1k DYNAMIC_UDS_CAPTURE=false DIFFUSE_SH=UNIFORM_FIXTURE");
            }
            // Existing APK runtime is hash-pinned by the capture receipt. Cold
            // reflection avoids compiling/copying its unrelated environment tree.
            Class<?> loader=Class.forName("com.solum.engine.environment.p63.SolumEnvironmentPackageLoader");
            Object pack=loader.getMethod("load",AssetManager.class).invoke(null,assets);
            Class<?> owner=Class.forName("com.solum.engine.environment.p63.SolumEnvironmentController");
            controller=owner.getConstructor(pack.getClass()).newInstance(pack);
            Object controls=call(controller,"getCelestialControls");
            call(controls,"applyPremiumProjectFirstRunDefaults");
            if(sunFx||lakeCinematic){
                controls.getClass().getMethod("applyDeterministicQaCloudFormation",long.class).invoke(controls,57431L);
                System.out.println("WATER_REVIEW_UDS_CLOUD_LAYOUT_SEED=57431");
            }
            controls.getClass().getField("cloudsEnabled").setBoolean(controls,true);
            controls.getClass().getField("analyticClouds").setBoolean(controls,true);
            controls.getClass().getField("cloudCoverage").setFloat(controls,mapLake?.31f:.38f);
            controls.getClass().getField("cloudQuality").set(controls,"Medium");
            boolean compensated=controls.getClass().getField("exposureCompensationEnabled").getBoolean(controls);
            float ev=controls.getClass().getField("exposureCompensation").getFloat(controls);
            float exposure=compensated?(float)Math.pow(2,ev):1;
            float cameraExposure=Math.max(.1f,Math.min(5,exposure*(sunsetReview?.56f:1f)));
            if(sunFx||parkPond){
                // The packaged Camera.setExposure(x) computes ISO=100/x.
                // Use physical camera parameters so reduced exposure really
                // reduces light. The main and bed-source cameras stay separate.
                float sourceISO=100f/Math.max(.1f,Math.min(5f,exposure));
                float isoScale=lakeCinematic?.69f:parkPond?.73f:.48f;
                view.getCamera().setExposure(1f,1.2f,sourceISO*isoScale);
                cameraExposure=view.getCamera().getSensitivity()/100f;
                System.out.println((parkPond?"WATER_POND_CAMERA_ISO=":"WATER_REVIEW_CAMERA_ISO=")+
                    view.getCamera().getSensitivity()+" SOURCE_ISO="+sourceISO);
            }else view.getCamera().setExposure(cameraExposure);
            System.out.println("WATER_VIEW_EXPOSURE="+cameraExposure+" SOURCE="+exposure+" SHORE_REVIEW="+sunsetReview);
            owner.getMethod("setCelestialOnlyMode",boolean.class).invoke(controller,true);
            if(lakeCinematic){
                Method weather=owner.getMethod("setWeatherValue",String.class,float.class);
                weather.invoke(controller,"windDirectionDeg",32.7f);
                weather.invoke(controller,"windSpeed",.61f);
                weather.invoke(controller,"windGust",.58f);
                weather.invoke(controller,"windTurbulence",.31f);
                controls.getClass().getField("cloudCoverage").setFloat(controls,.36f);
                controls.getClass().getField("lensFlareEnabled").setBoolean(controls,true);
                controls.getClass().getField("lightShaftsEnabled").setBoolean(controls,true);
                controls.getClass().getField("lightShaftStrength").setFloat(controls,.30f);
                controls.getClass().getField("udsSunYawDegrees").setFloat(controls,47f);
            }
            cameraPosition=owner.getMethod("setCameraPosition",float.class,float.class,float.class);
            cameraPosition.invoke(controller,-12f,5.1f,20f);
            // Real UDS trajectory, not a colour grade. A fixture-only yaw puts
            // its low sun over water along this shore camera's viewing axis.
            float dusk=controls.getClass().getField("udsDuskTime").getFloat(controls);
            float clock=sunset?dusk-35f:lakeCinematic?dusk-38f:mapLake?1515f:1000f;
            if(sunset)controls.getClass().getField("udsSunYawDegrees").setFloat(controls,sunFx?116f:100f);
            owner.getMethod("setTime",float.class).invoke(controller,clock);
            owner.getMethod("setTimePaused",boolean.class).invoke(controller,true);
            update=owner.getMethod("update",float.class);environment=update.invoke(controller,0f);
            Object skyState=environment.getClass().getField("analyticSky").get(environment);
            Class<?> renderer=Class.forName("com.solum.engine.environment.p63.SolumAnalyticSkyRenderer");
            sky=renderer.getConstructor(AssetManager.class,Engine.class,Scene.class).newInstance(assets,e,sc);
            release=renderer.getMethod("release");
            skyUpdate=renderer.getMethod("update",skyState.getClass());
            if(!Boolean.TRUE.equals(skyUpdate.invoke(sky,skyState)))
                throw new IllegalStateException("UDS_RENDERER_UNAVAILABLE:"+call(sky,"getStatus"));
            prepare=renderer.getMethod("prepareAcceptedFrame");
            presentedIdentity=renderer.getMethod("setCloudPresentedFrameIdentity",long.class);
            cloudRender=renderer.getMethod("renderCloudInsideAcceptedFrame",Renderer.class,Camera.class,int.class,int.class);
            renderer.getMethod("setCloudTemporalHistoryEnabled",boolean.class).invoke(sky,cloudHistory);
            System.out.println("WATER_UDS_CLOUD_HISTORY_REQUESTED="+cloudHistory);
            Field samplerField=renderer.getDeclaredField("cloudCompositeSampler");samplerField.setAccessible(true);
            TextureSampler compositeSampler=(TextureSampler)samplerField.get(sky);
            System.out.println("WATER_UDS_COMPOSITE_FILTER MIN="+compositeSampler.getMinFilter()+" MAG="+compositeSampler.getMagFilter());
            view.setVisibleLayers(0xff,0x03);
            Object lighting=environment.getClass().getField("lighting").get(environment);
            float[] color=(float[])lighting.getClass().getField("sunColor").get(lighting);
            float[] direction=(float[])lighting.getClass().getField("sunDirection").get(lighting);
            float lux=lighting.getClass().getField("sunLux").getFloat(lighting);
            LightManager lights=e.getLightManager();int light=lights.getInstance(sun);
            lights.setColor(light,color[0],color[1],color[2]);lights.setDirection(light,direction[0],direction[1],direction[2]);lights.setIntensity(light,lux);
            if(lakeCinematic){
                stateWind=environment.getClass().getField("wind");
                Class<?> windType=stateWind.get(environment).getClass();
                windX=windType.getField("x");windZ=windType.getField("z");windPhase=windType.getField("phase");
                windGust=windType.getField("gust");windSpeed=windType.getField("speed");
                applyDreamDirect(lights,light,color,lux);
            }
            float actualClock=environment.getClass().getField("timeOfDay").getFloat(environment);
            float elevation=lighting.getClass().getField("sunElevation").getFloat(lighting);
            if(Math.abs(actualClock-clock)>.01f||!Float.isFinite(elevation)||(sunset&&(elevation<=0||elevation>.20f)))
                throw new IllegalStateException("WATER_UDS_CLOCK_OR_ELEVATION_MISMATCH:"+actualClock+"/"+elevation);
            System.out.println("WATER_UDS_ACTIVE OWNER=PACKAGED_SolumEnvironmentController/SolumAnalyticSkyRenderer CLOCK="+actualClock+
                " DUSK="+dusk+" CLOUDS=Medium SUN_ELEVATION="+elevation+" SUN_LUX="+lux+" STATUS="+call(sky,"getStatus"));
            byte[] payload=bytes(assets,"env/p63/water_beach.filamat");
            sand=new Material.Builder().payload(ByteBuffer.wrap(payload),payload.length).build(e);sandInstance=sand.createInstance();
            String[] roles={"diff","nor_gl","rough"};String[] params={"sandColor","sandNormal","sandRoughness"};
            for(int i=0;i<3;i++){
                textures[i]=loadTexture(e,assets,mapLake?"env/p63/map_lake/bed_"+roles[i]+".jpg":terrace?"env/p63/terrace/pool_"+roles[i]+".jpg":
                    "env/p63/beach/aerial_beach_01_"+roles[i]+"_1k.jpg",i==0);
                sandInstance.setParameter(params[i],textures[i],new TextureSampler(TextureSampler.MinFilter.LINEAR_MIPMAP_LINEAR,TextureSampler.MagFilter.LINEAR,TextureSampler.WrapMode.REPEAT));
            }
            sandInstance.setParameter("waterLevel",waterY);
            if(lakeCinematic){
                String[] files={"grass_diff.jpg","grass_nor_gl.jpg","gravel_diff.jpg","gravel_nor_gl.jpg"};
                String[] uniforms={"grassColor","grassNormal","gravelColor","gravelNormal"};
                TextureSampler sampler=new TextureSampler(TextureSampler.MinFilter.LINEAR_MIPMAP_LINEAR,
                    TextureSampler.MagFilter.LINEAR,TextureSampler.WrapMode.REPEAT);
                sampler.setAnisotropy(4);
                for(int i=0;i<grounds.length;i++){
                    grounds[i]=loadTexture(e,assets,"env/p63/map_lake/"+files[i],i%2==0);
                    sandInstance.setParameter(uniforms[i],grounds[i],sampler);
                }
                System.out.println("WATER_GROUND_LAYERS ACTUAL=PBR_MATERIAL_MASKS GRASS=Grass001 TRACK=Ground032 WET=SHARED_BED LOCAL_DREAM=ELEVATION_SLOPE_DAMPNESS NO_SCREEN_OVERLAY=true");
            }
            // Render the SAME uniform data grid consumed by native/optics.
            // The old64x64 curved mesh reinterpolated this grid differently
            // (up to18.7cm shore error),making valid bed samples fail visibility.
            int columns=bedColumns,rows=bedRows,count=columns*rows;
            ByteBuffer points=ByteBuffer.allocateDirect(count*36).order(ByteOrder.nativeOrder());
            float stepX=(float)((bedBounds[1]-bedBounds[0])/(columns-1));
            float stepZ=(float)((bedBounds[3]-bedBounds[2])/(rows-1));
            for(int z=0;z<rows;z++)for(int x=0;x<columns;x++){
                float px=(float)bedBounds[0]+x*stepX,pz=(float)bedBounds[2]+z*stepZ;
                float py=bedSamples[z*columns+x];
                int x0=Math.max(0,x-1),x1=Math.min(columns-1,x+1);
                int z0=Math.max(0,z-1),z1=Math.min(rows-1,z+1);
                float gx=(bedSamples[z*columns+x1]-bedSamples[z*columns+x0])/((x1-x0)*stepX);
                float gz=(bedSamples[z1*columns+x]-bedSamples[z0*columns+x])/((z1-z0)*stepZ);
                float length=(float)Math.sqrt(1+gx*gx+gz*gz),nx=-gx/length,ny=1/length,nz=-gz/length;
                // Shortest-arc quaternion:local+Z -> resolved bed normal.
                float qLength=(float)Math.sqrt(ny*ny+nx*nx+(1+nz)*(1+nz));
                points.putFloat(px).putFloat(py).putFloat(pz);
                points.putFloat(-ny/qLength).putFloat(nx/qLength).putFloat(0).putFloat((1+nz)/qLength);
                float textureScale=mapLake?6f:terrace?2.1f:30f;
                points.putFloat(px/textureScale).putFloat(-pz/textureScale);
            }
            points.flip();vb=new VertexBuffer.Builder().vertexCount(count).bufferCount(1)
                .attribute(VertexBuffer.VertexAttribute.POSITION,0,VertexBuffer.AttributeType.FLOAT3,0,36)
                .attribute(VertexBuffer.VertexAttribute.TANGENTS,0,VertexBuffer.AttributeType.FLOAT4,12,36)
                .attribute(VertexBuffer.VertexAttribute.UV0,0,VertexBuffer.AttributeType.FLOAT2,28,36).build(e);vb.setBufferAt(e,0,points);
            ByteBuffer indices=ByteBuffer.allocateDirect((columns-1)*(rows-1)*12).order(ByteOrder.nativeOrder());
            for(int z=0;z<rows-1;z++)for(int x=0;x<columns-1;x++){int a=z*columns+x,b=a+columns;for(int i:new int[]{a,b,a+1,a+1,b,b+1})indices.putShort((short)i);}
            indices.flip();ib=new IndexBuffer.Builder().indexCount((columns-1)*(rows-1)*6).bufferType(IndexBuffer.Builder.IndexType.USHORT).build(e);ib.setBuffer(e,indices);
            System.out.println("WATER_BED_RENDER SAME_NATIVE_GRID=true VERTICES="+count+" TRIANGLES="+(2*(columns-1)*(rows-1))+" SETUP_ONLY=true");
            float minY=waterY,maxY=waterY;
            for(float value:bedSamples){minY=Math.min(minY,value);maxY=Math.max(maxY,value);}
            shore=EntityManager.get().create();new RenderableManager.Builder(1)
                .boundingBox(new Box((float)(bedBounds[0]+bedBounds[1])*.5f,(minY+maxY)*.5f,
                    (float)(bedBounds[2]+bedBounds[3])*.5f,(float)(bedBounds[1]-bedBounds[0])*.5f,
                    (maxY-minY)*.5f+.01f,(float)(bedBounds[3]-bedBounds[2])*.5f)).material(0,sandInstance)
                .geometry(0,RenderableManager.PrimitiveType.TRIANGLES,vb,ib).culling(false).castShadows(true).receiveShadows(true).build(e,shore);scene.addEntity(shore);
        } catch(Exception failure){close();throw failure;}
    }
    static Texture loadTexture(Engine e,AssetManager assets,String path,boolean srgb)throws Exception {
        BitmapFactory.Options opt=new BitmapFactory.Options();opt.inPremultiplied=false;
        Bitmap bitmap;try(InputStream s=assets.open(path)){bitmap=BitmapFactory.decodeStream(s,null,opt);}
        if(bitmap==null)throw new IOException("BEACH_TEXTURE_DECODE:"+path);
        int w=bitmap.getWidth(),h=bitmap.getHeight();int[] pixels=new int[w*h];bitmap.getPixels(pixels,0,w,0,0,w,h);bitmap.recycle();
        ByteBuffer data=ByteBuffer.allocateDirect(w*h*4);for(int c:pixels)data.put((byte)(c>>16)).put((byte)(c>>8)).put((byte)c).put((byte)255);data.flip();
        int levels=32-Integer.numberOfLeadingZeros(Math.max(w,h));
        Texture t=new Texture.Builder().width(w).height(h).levels(levels).sampler(Texture.Sampler.SAMPLER_2D)
            .format(srgb?Texture.InternalFormat.SRGB8_A8:Texture.InternalFormat.RGBA8)
            .usage(Texture.Usage.DEFAULT|Texture.Usage.GEN_MIPMAPPABLE).build(e);
        t.setImage(e,0,new Texture.PixelBufferDescriptor(data,Texture.Format.RGBA,Texture.Type.UBYTE));t.generateMipmaps(e);return t;
    }
    void prepare(Renderer r,Camera c,int width,int height)throws Exception {
        prepareAt(r,c,width,height,1f/60);
    }
    void bindSkySnapshot(Texture captured){
        float[] sh=new float[27];sh[0]=sh[1]=sh[2]=1;
        IndirectLight replacement=new IndirectLight.Builder().reflections(captured)
            .irradiance(lakeCinematic?2:3,lakeCinematic?dreamIrradiance:sh).intensity(1).build(engine);
        scene.setIndirectLight(replacement);
        if(bedSourceScene!=null)bedSourceScene.setIndirectLight(replacement);
        if(dayIbl!=null)engine.destroyIndirectLight(dayIbl);
        if(dayRadiance!=null)engine.destroyTexture(dayRadiance);
        dayIbl=replacement;dayRadiance=captured;
        if(lakeCinematic)System.out.println("WATER_DREAM_DIFFUSE_APPLIED OWNER=SolumDynamicDiffuseIrradiance BANDS=2 REFLECTION=REAL_UDS_CUBEMAP");
    }
    private void applyDreamDirect(LightManager lights,int sunInstance,float[] rgb,float lux)throws Exception {
        String ns="com.solum.engine.environment.p63.SolumDynamicDiffuseIrradiance";
        Class<?> dream=Class.forName(ns),profileType=Class.forName(ns+"$DreamProfile");
        Class<?> stateType=environment.getClass();
        dreamProfile=dream.getMethod("selectDreamProfile",stateType).invoke(null,environment);
        dreamIrradiance=new float[12];float[] applied=new float[17],color=new float[3];
        dream.getMethod("writeDreamRealityFrom",stateType,profileType,float[].class).invoke(null,environment,dreamProfile,dreamIrradiance);
        dream.getMethod("writeAppliedParameterVector",stateType,boolean.class,profileType,float[].class)
            .invoke(null,environment,true,dreamProfile,applied);
        dream.getMethod("writeDreamSunColor",float[].class,profileType,float[].class).invoke(null,rgb,dreamProfile,color);
        lights.setColor(sunInstance,color[0],color[1],color[2]);lights.setIntensity(sunInstance,lux*applied[2]);
        dreamFogDensity=applied[3];dreamFogDistance=applied[4];
        System.out.println("WATER_DREAM_SUN_APPLIED PROFILE="+dreamProfile+" LUX="+lux*applied[2]);
    }
    void sampleWind(float[] values)throws Exception {
        Object state=stateWind.get(environment);
        values[0]=windX.getFloat(state);values[1]=windZ.getFloat(state);
        values[2]=windPhase.getFloat(state);values[3]=windGust.getFloat(state);values[4]=windSpeed.getFloat(state);
    }
    void createBedSource(Camera source,int width,int height){
        // Optional disocclusion SOURCE,not another semantic/physics owner.
        // Borrow the SAME bed entity/material/light/IBL. No copied scene objects.
        bedSourceColour=new Texture.Builder().width(width).height(height).levels(1)
            .sampler(Texture.Sampler.SAMPLER_2D).format(Texture.InternalFormat.RGBA16F)
            .usage(Texture.Usage.COLOR_ATTACHMENT|Texture.Usage.SAMPLEABLE).build(engine);
        bedSourceDepth=new Texture.Builder().width(width).height(height).levels(1)
            .sampler(Texture.Sampler.SAMPLER_2D).format(Texture.InternalFormat.DEPTH32F)
            .usage(Texture.Usage.DEPTH_ATTACHMENT).build(engine);
        bedSourceTarget=new RenderTarget.Builder().texture(RenderTarget.AttachmentPoint.COLOR,bedSourceColour)
            .texture(RenderTarget.AttachmentPoint.DEPTH,bedSourceDepth).build(engine);
        bedSourceScene=engine.createScene();bedSourceScene.addEntity(shore);
        // This receiver-only pass has no canopy/terrain shadow coverage. The
        // lake must not replace shaded opaque radiance with an unshadowed sun.
        if(!lakeCinematic)bedSourceScene.addEntity(sun);
        bedSourceScene.setIndirectLight(dayIbl);
        bedSourceBackground=new Skybox.Builder().color(0,0,0,0).build(engine);bedSourceScene.setSkybox(bedSourceBackground);
        bedSourceCameraEntity=EntityManager.get().create();bedSourceCamera=engine.createCamera(bedSourceCameraEntity);
        bedSourceCamera.setExposure(1f);
        bedSourceView=engine.createView();bedSourceView.setScene(bedSourceScene);bedSourceView.setCamera(bedSourceCamera);
        bedSourceView.setViewport(new Viewport(0,0,width,height));bedSourceView.setRenderTarget(bedSourceTarget);
        bedSourceView.setPostProcessingEnabled(false);bedSourceView.setShadowingEnabled(false);
        bedSourceView.setSampleCount(1);bedSourceView.setAntiAliasing(View.AntiAliasing.NONE);
        System.out.println("WATER_BED_COLOUR_SOURCE=EXISTING_FILAMENT_SAME_BED_ENTITY_MATERIAL_IBL SOURCE_EXPOSURE=1 SHADOWS=UNAVAILABLE_DYNAMIC_OCCLUDERS EXCLUDES_BODIES=true DIRECT_SUN="+(!lakeCinematic));
    }
    void renderBedSource(Renderer renderer,Camera source){
        if(bedSourceView==null)return;
        source.getModelMatrix(bedSourceModel);source.getProjectionMatrix(bedSourceProjection);
        // Overscan only the same bed source, not the main camera. Widen the
        // clip rows (including off-axis terms), never the depth encoding.
        if(lakeCinematic){
            for(int i=0;i<16;i+=4){
                bedSourceProjection[i]*=LAKE_BED_CAPTURE_SCALE;
                bedSourceProjection[i+1]*=LAKE_BED_CAPTURE_SCALE;
            }
        }
        bedSourceCamera.setModelMatrix(bedSourceModel);
        bedSourceCamera.setCustomProjection(bedSourceProjection,lakeCinematic?source.getNear():.1,
            lakeCinematic?source.getCullingFar():5000);
        // Called ONLY inside the caller's accepted beginFrame/endFrame.
        renderer.render(bedSourceView);bedSourceFrames++;
    }
    void bindAerialPerspective(View view)throws Exception {
        // Existing environment owns density/start/height/colour. This fixture
        // previously rendered UDS sky but omitted the world height-fog adapter.
        // No screen-space horizon stripe,water tint or additional full-size pass.
        Object state=environment.getClass().getField("fog").get(environment);
        Class<?> type=state.getClass();View.FogOptions fog=view.getFogOptions();
        fog.density=type.getField("density").getFloat(state);
        fog.distance=type.getField("distance").getFloat(state);
        fog.height=type.getField("height").getFloat(state);
        fog.heightFalloff=type.getField("heightFalloff").getFloat(state);
        fog.maximumOpacity=type.getField("maximumOpacity").getFloat(state);
        float[] colour=(float[])type.getField("color").get(state);
        System.arraycopy(colour,0,fog.color,0,3);
        fog.enabled=fog.density>0;fog.fogColorFromIbl=false;
        // The prepared photo IBL is not this UDS atmosphere. Use the resolved
        // environment fog colour until actual UDS radiance capture is proven.
        // cutOffDistance excludes distant geometry,not just the sky: do not
        // copy the older adapter's finite start+100m cutoff into a3km ocean.
        fog.cutOffDistance=Float.POSITIVE_INFINITY;
        if(lakeCinematic){
            fog.density*=dreamFogDensity;
            fog.distance=Math.min(24f,fog.distance*dreamFogDistance);
            System.out.println("WATER_DREAM_FOG_APPLIED PROFILE="+dreamProfile+" START="+fog.distance+" DENSITY="+fog.density);
        }
        view.setFogOptions(fog);
        System.out.println("WATER_AERIAL OWNER=EXISTING_ENVIRONMENT_FOG_FILAMENT ENABLED="+fog.enabled
            +" DENSITY="+fog.density+" START_METRES="+fog.distance+" HEIGHT="+fog.height
            +" FALLOFF="+fog.heightFalloff+" MAX_OPACITY="+fog.maximumOpacity
            +" COLOR="+java.util.Arrays.toString(fog.color)+" IBL_COLOR=false CUTOFF=INFINITY");
    }
    void prepareAt(Renderer r,Camera c,int width,int height,float dt)throws Exception {
        advanceEnvironment(c,dt);
        prepareCurrentAt(r,c,width,height);
    }
    void advanceEnvironment(Camera c,float dt)throws Exception {
        c.getPosition(actualCamera);cameraPosition.invoke(controller,actualCamera[0],actualCamera[1],actualCamera[2]);
        environment=update.invoke(controller,dt);
    }
    void prepareCurrentAt(Renderer r,Camera c,int width,int height)throws Exception {
        prepareCurrentAt(r,c,width,height,false);
    }
    void prepareCurrentAt(Renderer r,Camera c,int width,int height,boolean excludeSolarDisc)throws Exception {
        presentedIdentity.invoke(sky,++frames);
        Object state=environment.getClass().getField("analyticSky").get(environment);
        if(excludeSolarDisc){
            // Restrict this to the sky material in the cold IBL bake. Do
            // not disable the UDS sun, cloud lighting or the main light.
            Field disc=state.getClass().getField("sunDiscVisibility");
            float original=disc.getFloat(state);
            try{
                disc.setFloat(state,0f);
                uploadSkyState(state);
            }finally{disc.setFloat(state,original);}
        }else uploadSkyState(state);
        // Keep current-frame mode and Medium ray samples. Raise the internal
        // pixel grid on this one offline 540p review, not in the APK defaults.
        boolean denser=(sunsetReview||parkPond)&&width>=640;
        int cloudInputWidth=denser?width*3/2:width,cloudInputHeight=denser?height*3/2:height;
        if(!Boolean.TRUE.equals(cloudRender.invoke(sky,r,c,cloudInputWidth,cloudInputHeight)))
            throw new IllegalStateException("UDS_CLOUD_PREPASS_FAILED:"+call(sky,"getStatus"));
        if(denser&&!sunsetReviewLogged){
            Class<?> type=state.getClass();
            int traceW=type.getField("cloudDensityPassWidth").getInt(state),traceH=type.getField("cloudDensityPassHeight").getInt(state);
            int resolvedW=type.getField("cloudCompositeWidth").getInt(state),resolvedH=type.getField("cloudCompositeHeight").getInt(state);
            if(traceW!=(cloudInputWidth+3)/4||traceH!=(cloudInputHeight+3)/4
                    ||resolvedW!=(cloudInputWidth+1)/2||resolvedH!=(cloudInputHeight+1)/2)
                throw new IllegalStateException("SUNSET_REVIEW_CLOUD_GRID_NOT_APPLIED:"+traceW+"x"+traceH+"/"+resolvedW+"x"+resolvedH);
            System.out.println("WATER_REVIEW_CLOUD_GRID TRACE="+traceW+"x"+traceH+" RESOLVE="+resolvedW+"x"+resolvedH+
                " CAMERA="+width+"x"+height+" HISTORY=OFF");
            sunsetReviewLogged=true;
        }
    }
    private void uploadSkyState(Object state)throws Exception {
        if(!Boolean.TRUE.equals(skyUpdate.invoke(sky,state))||!Boolean.TRUE.equals(prepare.invoke(sky)))
            throw new IllegalStateException("UDS_ACCEPTED_FRAME_FAILED:"+call(sky,"getStatus"));
    }
    public void close(){
        if(bedSourceView!=null){bedSourceView.setRenderTarget(null);engine.destroyView(bedSourceView);}
        if(bedSourceTarget!=null)engine.destroyRenderTarget(bedSourceTarget);
        if(bedSourceScene!=null){bedSourceScene.setIndirectLight(null);bedSourceScene.setSkybox(null);
            bedSourceScene.removeEntity(shore);bedSourceScene.removeEntity(sun);engine.destroyScene(bedSourceScene);}
        if(bedSourceBackground!=null)engine.destroySkybox(bedSourceBackground);
        if(bedSourceColour!=null)engine.destroyTexture(bedSourceColour);
        if(bedSourceDepth!=null)engine.destroyTexture(bedSourceDepth);
        if(bedSourceCameraEntity!=0){engine.destroyCameraComponent(bedSourceCameraEntity);EntityManager.get().destroy(bedSourceCameraEntity);}
        if(bedSourceFrames>0)System.out.println("WATER_BED_SOURCE_SUBMITTED_FRAMES="+bedSourceFrames+" PERFORMANCE=NOT_MEASURED SHADOW_PARITY=NOT_CLAIMED");
        if(sky!=null&&release!=null)try{
            System.out.println("WATER_UDS_FINAL "+call(sky,"getStatus"));
            Object state=environment.getClass().getField("analyticSky").get(environment);
            for(String name:new String[]{"usingVolumetricClouds","cloudQuality","udsCloudRequestedViewSampleCountMax","udsCloudMobileSampleCountCap","cloudTraceSampleBudget","cloudResolvedSampleBudget"}){
                try{System.out.println("WATER_UDS_INPUT "+name+"="+state.getClass().getField(name).get(state));}
                catch(NoSuchFieldException missing){System.out.println("WATER_UDS_INPUT "+name+"=UNAVAILABLE_PACKAGED_VERSION");}
            }
            release.invoke(sky);
        }catch(Exception ignored){}sky=null;
        if(shore!=0){scene.removeEntity(shore);engine.destroyEntity(shore);EntityManager.get().destroy(shore);shore=0;}
        if(vb!=null)engine.destroyVertexBuffer(vb);if(ib!=null)engine.destroyIndexBuffer(ib);
        if(sandInstance!=null)engine.destroyMaterialInstance(sandInstance);if(sand!=null)engine.destroyMaterial(sand);
        for(Texture t:textures)if(t!=null)engine.destroyTexture(t);
        for(Texture t:grounds)if(t!=null)engine.destroyTexture(t);
        if(dayIbl!=null){scene.setIndirectLight(null);engine.destroyIndirectLight(dayIbl);dayIbl=null;}
        if(dayRadiance!=null){engine.destroyTexture(dayRadiance);dayRadiance=null;}
    }
}
