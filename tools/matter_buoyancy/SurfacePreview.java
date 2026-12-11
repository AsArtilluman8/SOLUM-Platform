package com.solum.engine.vfx;
import android.content.res.AssetManager;
import android.graphics.Bitmap;
import android.os.*;
import com.google.android.filament.*;
import com.solum.engine.physics.*;
import java.io.*;
import java.nio.*;
import java.nio.file.*;
import java.lang.reflect.Field;
import java.util.concurrent.*;

/** Water diagnostic using SAME P3/Jolt world and Filament/Reel. No new solver. */
public final class SurfacePreview {
    // Fixture-only positions (eye XYZ, target XYZ). Smooth transitions keep
    // temporal history continuous and leave held frames for pixel review.
    private static final double[][] WATER_SWEEP={
        {8.5,6.1,15.0, .4,3.25,5.8},
        {5.1,3.85,15.0, .5,3.25,5.9},
        {-14.0,6.0,17.0, -11.0,3.15,-12.0},
        {-11.2,5.1,17.4, -3.0,3.0,-15.0},
    };
    private static final String[] SWEEP_SHOTS={"IMPACT_TOP","OBJECT_GRAZING","SHALLOW_SHORE","FAR_HORIZON"};
    private static final int[] SWEEP_END_HOLD={42,105,173};
    private static final int[] SWEEP_NEXT_HOLD={78,145,209};
    private static int waterSweep(Camera camera,int frame){
        int shot=0;
        while(shot<SWEEP_NEXT_HOLD.length&&frame>=SWEEP_NEXT_HOLD[shot])shot++;
        double[] a=WATER_SWEEP[shot],b=shot+1<WATER_SWEEP.length?WATER_SWEEP[shot+1]:a;
        double t=shot<SWEEP_END_HOLD.length?Math.max(0.0,(double)(frame-SWEEP_END_HOLD[shot])/
            (SWEEP_NEXT_HOLD[shot]-SWEEP_END_HOLD[shot])):0.0;
        double w=t*t*t*(10+t*(-15+6*t));
        camera.lookAt(a[0]+(b[0]-a[0])*w,a[1]+(b[1]-a[1])*w,a[2]+(b[2]-a[2])*w,
            a[3]+(b[3]-a[3])*w,a[4]+(b[4]-a[4])*w,a[5]+(b[5]-a[5])*w,0,1,0);
        return shot;
    }
    static Object field(Object o,String name)throws Exception{Field f=o.getClass().getDeclaredField(name);f.setAccessible(true);return f.get(o);}
    static void checkpoint(Path output,String stage)throws Exception{
        Files.write(output.resolve("last_action.txt"),("OWNER=WaterSurfacePreview ACTION="+stage+" BACKEND=VULKAN\n").getBytes("UTF-8"));
        System.out.println("WATER_STAGE="+stage);
    }
    public static void main(String[] args){try{run(args);System.exit(0);}catch(Throwable e){e.printStackTrace();System.exit(2);}}
    static void run(String[] args)throws Exception{
        Path output=Paths.get(args[2]);Files.createDirectories(output);int frames=Integer.parseInt(args[3]);
        boolean source=args.length>4&&"SOURCE".equals(args[4]);
        boolean ssr=args.length>5&&"SSR_PROBE".equals(args[5]);
        boolean ocean=args.length>6&&"OCEAN".equals(args[6]);
        boolean movingCamera=args.length>8&&"MOVING_CAMERA".equals(args[8]);
        boolean spectralMicro=args.length>9&&"SPECTRAL_MICRO".equals(args[9]);
        boolean skySnapshot=args.length>10&&("CURRENT_SKY_SNAPSHOT".equals(args[10])||"CURRENT_SKY_RAW".equals(args[10]));
        boolean dryReference="DRY_REFERENCE".equals(args[4]);
        boolean noWaterShadows=args.length>12&&"NO_WATER_SHADOWS".equals(args[12]);
        boolean noTaa=args.length>13&&"NO_TAA".equals(args[13]);
        boolean noBodies="NO_BODIES_REFERENCE".equals(args[4]);
        boolean bedSource=args.length>14&&"BED_SOURCE".equals(args[14]);
        boolean openShelf=args.length>15&&"OPEN_OCEAN_SHELF".equals(args[15]);
        boolean crosscheck=args.length>16&&"OBJECT_CROSSCHECK".equals(args[16]);
        boolean reviewSweep=args.length>16&&"DEFECT_SWEEP_V1".equals(args[16]);
        boolean shoreCamera=args.length>16&&"SHORE_CAMERA_V1".equals(args[16]);
        boolean parkPond=args.length>16&&"PARK_POND_V1".equals(args[16]);
        boolean terrace=args.length>22&&"PENTHOUSE_TERRACE".equals(args[22]);
        boolean lakeCinematic=args.length>22&&"MAP_LAKE_REEL_V2".equals(args[22]);
        boolean lakeMini=args.length>23&&"LAKE_REFLECTION_STILLS".equals(args[23]);
        boolean lakeQuick=lakeMini||args.length>23&&"LAKE_REVIEW_WINDOWS".equals(args[23]);
        boolean lakeMainStill=lakeQuick&&args.length>24&&"LAKE_REVIEW_MAIN_STILL".equals(args[24]);
        boolean mapLake=lakeCinematic||args.length>22&&"MAP_LAKE_REEL_V1".equals(args[22]);
        int captureFps=terrace||mapLake?30:60;
        boolean cloudHistory=args.length<=17||!"NO_CLOUD_HISTORY".equals(args[17]);
        boolean shoreSurf=args.length>18&&"SHORE_SURF".equals(args[18]);
        boolean udsSunset=args.length>19&&"UDS_SUNSET".equals(args[19]);
        boolean sunsetReview=args.length>20&&"SUNSET_REVIEW".equals(args[20]);
        boolean udsSunFx=args.length>21&&"UDS_SUN_FX".equals(args[21]);
        double runupWidth=shoreSurf?OceanFixtureData.SURF_BLEND_METRES
            :args.length>18&&"SHORE_RUNUP".equals(args[18])?OceanFixtureData.RUNUP_BLEND_METRES:0;
        if(!Double.isFinite(runupWidth)||runupWidth<0||runupWidth>2
                ||(runupWidth>0&&!openShelf))throw new IllegalArgumentException("SHORE_RUNUP_PROFILE_INVALID");
        boolean aerial=args.length>11&&"ENVIRONMENT_AERIAL".equals(args[11]);
        if(frames<1||frames>360)throw new IllegalArgumentException("WATER_CAPTURE_BUDGET");
        if(reviewSweep&&(!ocean||(frames!=240&&frames!=48)||movingCamera||source||dryReference||noBodies))
            throw new IllegalArgumentException("WATER_DEFECT_SWEEP_REQUIRES_OCEAN_48_OR_240_FRAMES_WITH_BODIES");
        if(parkPond&&(!ocean||!movingCamera||source||dryReference||openShelf||shoreSurf))
            throw new IllegalArgumentException("PARK_POND_REQUIRES_BOUNDED_ENVIRONMENT_AND_MOVING_CAMERA");
        if(terrace&&(!parkPond||!skySnapshot||frames!=300||noBodies||noTaa))
            throw new IllegalArgumentException("TERRACE_REQUIRES_300_FRAMES_30FPS_AND_CURRENT_SKY");
        if(lakeQuick&&!lakeCinematic)
            throw new IllegalArgumentException("LAKE_REVIEW_REQUIRES_CINEMATIC_SOURCE");
        if(mapLake&&(!parkPond||!skySnapshot||!noBodies||noTaa||frames!=(lakeMini?3:lakeQuick?48:lakeCinematic?300:120)||!ssr||lakeCinematic&&!aerial))
            throw new IllegalArgumentException("MAP_LAKE_REQUIRES_BOUNDED_CURRENT_SKY_REEL");
        final int height=args.length>7?Integer.parseInt(args[7]):360,width=height*16/9;final float surfaceY=OceanFixtureData.MEAN_WATER_Y;
        if(height!=360&&height!=540&&height!=720)throw new IllegalArgumentException("WATER_RESOLUTION_BUDGET");
        AssetManager assets=AssetManager.class.getDeclaredConstructor().newInstance();
        AssetManager.class.getMethod("addAssetPath",String.class).invoke(assets,args[0]);
        AssetManager.class.getMethod("addAssetPath",String.class).invoke(assets,args[1]);
        Filament.init();Engine e=Engine.create(Engine.Backend.VULKAN);
        if(e.getBackend()!=Engine.Backend.VULKAN)throw new IllegalStateException("BACKEND_MISMATCH");
        Scene scene=e.createScene();Renderer r=e.createRenderer();View v=e.createView();
        int ce=EntityManager.get().create();Camera camera=e.createCamera(ce);
        camera.setProjection(43,(double)width/height,.1,100,Camera.Fov.VERTICAL);
        camera.lookAt(5.8,6.6,14.8,0,2.6,6,0,1,0);camera.setExposure(16,1f/125,100);
        if(ocean){camera.setProjection(43,(double)width/height,.1,5000,Camera.Fov.VERTICAL);
            camera.lookAt(-12,5.1,20,-3,3.0,-15,0,1,0);}
        if(crosscheck)camera.lookAt(8.5,5.4,17.5,0.4,3.0,5.5,0,1,0);
        if(reviewSweep)waterSweep(camera,0);
        if(shoreCamera)camera.lookAt(-14.0,4.8,18.0,-11.5,3.15,-12.0,0,1,0);
        if(parkPond){
            camera.setProjection(terrace?44:40,(double)width/height,.1,170,Camera.Fov.VERTICAL);
            if(mapLake)mapLakeCamera(camera,0,lakeCinematic);
            else if(terrace)terraceCamera(camera,0);else pondCamera(camera,0);
        }
        v.setScene(scene);v.setCamera(camera);v.setViewport(new Viewport(0,0,width,height));
        v.setPostProcessingEnabled(true);v.setSampleCount(1);v.setAntiAliasing(View.AntiAliasing.FXAA);
        v.setScreenSpaceRefractionEnabled(true);
        View.TemporalAntiAliasingOptions taa=v.getTemporalAntiAliasingOptions();
        taa.enabled=!noTaa;
        // Current water path copies opaque depth via a single-sample shader.
        // Keep that path and fix foliage input mips instead of enabling MSAA.
        if(lakeCinematic){
            taa.feedback=.085f;
            // Don't request an artificially sharper mip on subpixel alpha
            // masks. Let the original donor mip chains and TAA resolve leaves.
            taa.lodBias=-.25f;
            taa.useYCoCg=true;taa.preventFlickering=true;
        }
        v.setTemporalAntiAliasingOptions(taa);
        if(lakeCinematic)System.out.println("WATER_LAKE_FOLIAGE_AA MODE=DONOR_MASK_MIPS_PLUS_TAA TAA_FEEDBACK="+taa.feedback
            +" LOD_BIAS="+taa.lodBias+" PREVENT_FLICKERING="+taa.preventFlickering+" MSAA=1");
        ColorGrading terraceGrade=null;
        if(terrace||mapLake){
            ColorGrading.Builder grade=new ColorGrading.Builder().toneMapper(new ToneMapper.ACES())
                .contrast(mapLake?1.09f:1.07f).saturation(mapLake?.97f:1.04f).vibrance(1.04f);
            if(lakeCinematic)grade.quality(ColorGrading.QualityLevel.HIGH).whiteBalance(.018f,-.012f)
                .contrast(1.07f).saturation(1.035f).vibrance(1.13f).gamutMapping(true);
            terraceGrade=grade.build(e);
            v.setColorGrading(terraceGrade);
            View.AmbientOcclusionOptions ao=v.getAmbientOcclusionOptions();
            ao.enabled=true;ao.radius=mapLake?.68f:.34f;ao.intensity=.72f;ao.resolution=.5f;
            v.setAmbientOcclusionOptions(ao);
            if(lakeCinematic){
                View.BloomOptions bloom=v.getBloomOptions();
                bloom.enabled=true;bloom.strength=.095f;bloom.resolution=240;bloom.levels=5;
                bloom.threshold=true;bloom.lensFlare=false; // the UDS flare owns this effect
                v.setBloomOptions(bloom);
                System.out.println("WATER_LAKE_POST BLOOM="+v.getBloomOptions().enabled+" TAA="+
                    v.getTemporalAntiAliasingOptions().enabled+" LUT=FILAMENT_GENERATED_HIGH_ACES NO_EXTERNAL_LUT=true");
            }
            System.out.println("TERRACE_POST=ACES_GRADE_HALF_RES_AO TAA="+v.getTemporalAntiAliasingOptions().enabled+
                " SAMPLES="+v.getSampleCount()+" NO_EXTERNAL_LUT=true");
        }
        v.setSolumVfxSceneDepthEnabled(true);
        if(!v.isSolumVfxSceneDepthEnabled())throw new IllegalStateException("CURRENT_OPAQUE_DEPTH_NOT_ENABLED");
        // Isolated opt-in image/value experiment only. Existing app SSR stays
        // unchanged (Mali gameplay/performance acceptance is not established).
        if(ssr){View.ScreenSpaceReflectionsOptions opt=v.getScreenSpaceReflectionsOptions();
            opt.enabled=true;opt.thickness=lakeCinematic?.095f:parkPond?.16f:.08f;
            opt.bias=lakeCinematic?.022f:.01f;opt.maxDistance=lakeCinematic?36:parkPond?24:6;opt.stride=1;
            v.setScreenSpaceReflectionsOptions(opt);View.ScreenSpaceReflectionsOptions actual=v.getScreenSpaceReflectionsOptions();
            if(!actual.enabled)throw new IllegalStateException("SSR_PROBE_NOT_APPLIED");
            if(parkPond)System.out.println("WATER_POND_SSR_REQUESTED_AND_BOUND distance="+actual.maxDistance+" HIT_COVERAGE=NOT_MEASURED");}
        Renderer.ClearOptions clear=new Renderer.ClearOptions();clear.clear=true;clear.clearColor=new float[]{.12f,.17f,.23f,1};r.setClearOptions(clear);
        int sun=EntityManager.get().create();new LightManager.Builder(LightManager.Type.DIRECTIONAL)
            .color(1,.94f,.82f).intensity(80000).direction(-.5f,-.75f,-.4f).castShadows(true).build(e,sun);scene.addEntity(sun);
        // Existing accepted Filament cubemap-prefilter API,one64sq lighting
        // resource at setup; no six-face scene rendering per frame. Analytic
        // studio/daylight environment,NOT UDS or dynamic object reflections.
        int side=64;ByteBuffer data=ByteBuffer.allocateDirect(6*side*side*12).order(ByteOrder.nativeOrder());int[] offsets=new int[6];
        for(int face=0;face<6;face++){
            offsets[face]=data.position();
            for(int y=0;y<side;y++)for(int x=0;x<side;x++){
                float u=2*(x+.5f)/side-1,w=2*(y+.5f)/side-1;
                float l=face==2?1.5f:face==3?.10f:.55f-.28f*w;
                float band=(float)Math.exp(-Math.pow((w+.1+.2*Math.sin(u*5))/.18,2));
                l+=face==3?0:.6f*band;
                data.putFloat(l*.76f).putFloat(l*.9f).putFloat(l);
            }
        }
        data.flip();Texture cube=new Texture.Builder().width(side).height(side).levels(7).sampler(Texture.Sampler.SAMPLER_CUBEMAP).format(Texture.InternalFormat.R11F_G11F_B10F).build(e);
        Texture.PrefilterOptions filter=new Texture.PrefilterOptions();filter.sampleCount=32;filter.mirror=false;
        cube.generatePrefilterMipmap(e,new Texture.PixelBufferDescriptor(data,Texture.Format.RGB,Texture.Type.FLOAT),offsets,filter);
        float[] sh=new float[27];sh[0]=sh[1]=sh[2]=1;
        IndirectLight ibl=new IndirectLight.Builder().reflections(cube).irradiance(3,sh).intensity(18000).build(e);scene.setIndirectLight(ibl);
        checkpoint(output,"ENVIRONMENT_CREATE");
        if(sunsetReview&&(!ocean||!udsSunset||!shoreSurf||cloudHistory||height!=540))
            throw new IllegalArgumentException("SUNSET_REVIEW_REQUIRES_540P_FIXED_SUNSET_SURF_HISTORY_OFF");
        if(udsSunFx&&(!sunsetReview||!shoreCamera||!noBodies))
            throw new IllegalArgumentException("WATER_UDS_SUN_FX_REQUIRES_STATIC_SHORE_WITHOUT_BODY_VISUALS");
        OceanBenchmark oceanScene=ocean?new OceanBenchmark(e,scene,assets,v,sun,surfaceY,openShelf,cloudHistory,udsSunset,sunsetReview,udsSunFx,parkPond,terrace,mapLake,lakeCinematic):null;
        if(bedSource){if(oceanScene==null)throw new IllegalArgumentException("BED_SOURCE_REQUIRES_AUTHORED_BED");oceanScene.createBedSource(camera,width,height);}
        if(aerial){if(oceanScene==null)throw new IllegalArgumentException("AERIAL_REQUIRES_ENVIRONMENT");oceanScene.bindAerialPerspective(v);}
        if(skySnapshot){
            if(oceanScene==null)throw new IllegalArgumentException("SKY_SNAPSHOT_REQUIRES_UDS");
            checkpoint(output,"CURRENT_UDS_SKY_SNAPSHOT");
            Texture captured=WaterSkySnapshot.capture(oceanScene,r,camera,width,height,!"CURRENT_SKY_RAW".equals(args[10]));
            try{oceanScene.bindSkySnapshot(captured);}catch(Throwable failure){e.destroyTexture(captured);throw failure;}
        }
        SolumP3PhysicsLabFixtureGroup group=terrace||lakeCinematic?null:new SolumP3PhysicsLabFixtureGroup(assets,e,scene,0,1.25f,6,SolumP3PhysicsLabFixtureGroup.Scenario.WATER);
        checkpoint(output,"P3_SPAWN");
        PondTerraceScene terraceScene=terrace?new PondTerraceScene(assets,e,scene,surfaceY):null;
        MapLakeDressing lakeDressing=mapLake?new MapLakeDressing(assets,e,scene,oceanScene,surfaceY,lakeCinematic):null;
        if(group!=null&&!group.spawn(0).spawned)throw new IllegalStateException("P3_WATER_SPAWN_FAILED");
        PondReviewGeometry pondGeometry=parkPond&&!terrace&&!mapLake?new PondReviewGeometry(e,scene,group):null;
        int[] reviewObjects=new int[0];
        if(reviewSweep){
            java.util.List<?> extras=(java.util.List<?>)field(group,"extras");
            reviewObjects=new int[1+extras.size()];
            TransformManager transforms=e.getTransformManager();
            reviewObjects[0]=transforms.getInstance((Integer)field(group,"boxVisual"));
            for(int i=0;i<extras.size();i++)
                reviewObjects[i+1]=transforms.getInstance((Integer)field(extras.get(i),"visual"));
            if(reviewObjects.length!=4)throw new IllegalStateException("DEFECT_SWEEP_FIXTURE_COUNT_CHANGED");
            for(int instance:reviewObjects)if(instance==0)throw new IllegalStateException("DEFECT_SWEEP_TRANSFORM_MISSING");
        }
        if(noBodies&&group!=null){
            // Colour/depth isolation only:keep the same native physics bodies.
            scene.removeEntity((Integer)field(group,"boxVisual"));
            for(Object body:(java.util.List<?>)field(group,"extras"))scene.removeEntity((Integer)field(body,"visual"));
            System.out.println("WATER_BODY_ISOLATION=VISUALS_REMOVED_NATIVE_SIMULATION_UNCHANGED");
        }
        // Harness replaces ONLY diagnostic marker,not production world/physics.
        if(group!=null&&!source)scene.removeEntity((Integer)field(group,"waterVisual"));
        if(group!=null&&ocean)scene.removeEntity((Integer)field(group,"groundVisual"));
        SolumJoltPhysicsBackend physics=lakeCinematic?lakeDressing.boatBackend():terrace?terraceScene.backend:(SolumJoltPhysicsBackend)field(group,"backend");
        double[] bedBounds=ocean?oceanScene.bedBounds:new double[]{-5,5,1,11,2};
        if(runupWidth>0){
            bedBounds=java.util.Arrays.copyOf(bedBounds,6);
            bedBounds[5]=runupWidth;
        }
        double[] surface={-5,5,1,11,.075,2,2.5,1.1,.8,0,0};physics.setFluidSurface(surface);
        float[] sharedWind=lakeCinematic?new float[5]:null;
        if(ocean){surface=mapLake?OceanFixtureData.mapLakeProfile():terrace?OceanFixtureData.terraceProfile():
            parkPond?OceanFixtureData.pondProfile():OceanFixtureData.surfaceProfile();
            if(lakeCinematic){
                oceanScene.sampleWind(sharedWind);
                OceanFixtureData.applyLakeWind(surface,sharedWind[0],sharedWind[1],sharedWind[4]);
                System.out.println("WATER_MAP_WIND OWNER=UDS_VECTOR WATER_JOLT_SAME_DIRECTION_RAD="+surface[12]+
                    " AMPLITUDE="+surface[4]+" SPEED="+sharedWind[4]+" PLANTS=ROOTED_BEND WATER_GUST=BRDF_AND_SHARED_HEIGHT");
            }
            physics.setFluidSurface(surface);
            physics.setFluidBed(oceanScene.bedColumns,oceanScene.bedRows,bedBounds,oceanScene.bedSamples);
            if(shoreSurf)oceanScene.bindShoreSurf(surface,runupWidth,surfaceY);}
        System.out.println("WATER_SHORE_RUNUP_WIDTH_METRES="+runupWidth);
        System.out.println("WATER_SHORE_SURF="+shoreSurf);
        byte[] bytes;try(InputStream s=assets.open("env/p63/water_surface.filamat")){ByteArrayOutputStream b=new ByteArrayOutputStream();byte[] block=new byte[4096];for(int n;(n=s.read(block))>0;)b.write(block,0,n);bytes=b.toByteArray();}
        ByteBuffer materialData=ByteBuffer.allocateDirect(bytes.length).put(bytes);materialData.flip();
        checkpoint(output,"MATERIAL_CREATE");
        Material mat=new Material.Builder().payload(materialData,bytes.length).build(e);MaterialInstance mi=mat.createInstance();
        if(mapLake){
            // Exact, proven 105r material variants reused. No ring contact is
            // admitted in the lake still; keep these outside the domain.
            mi.setParameter("floatContactA",-1000f,-1000f,-1000f,0);
            mi.setParameter("floatContactB",-1000f,-1000f,-1000f,0);
        }
        mi.setParameter("simulationTime",0f);
        mi.setParameter("waveBounds",(float)surface[0],(float)surface[1],(float)surface[2],(float)surface[3]);
        mi.setParameter("waveShape",(float)surface[4],(float)surface[5],(float)surface[6],surfaceY);
        mi.setParameter("waveSpeed",(float)surface[7],(float)surface[8]);
        mi.setParameter("waveModel",surface.length>=12?(float)surface[11]:0f);
        mi.setParameter("waveWind",surface.length==13?(float)surface[12]:0f);
        int bc=ocean?oceanScene.bedColumns:2,br=ocean?oceanScene.bedRows:2;
        float[] bedData=ocean?oceanScene.bedSamples:new float[]{-1000,-1000,-1000,-1000};
        ByteBuffer bedPixels=ByteBuffer.allocateDirect(bc*br*4).order(ByteOrder.nativeOrder());
        for(float y:bedData)bedPixels.putFloat(y);bedPixels.flip();
        Texture bedTexture=new Texture.Builder().width(bc).height(br).levels(1)
            .sampler(Texture.Sampler.SAMPLER_2D).format(Texture.InternalFormat.R32F).build(e);
        bedTexture.setImage(e,0,new Texture.PixelBufferDescriptor(bedPixels,Texture.Format.R,Texture.Type.FLOAT));
        mi.setParameter("bedHeight",bedTexture,new TextureSampler(TextureSampler.MinFilter.LINEAR,TextureSampler.MagFilter.LINEAR,TextureSampler.WrapMode.CLAMP_TO_EDGE));
        mi.setParameter("bedBounds",(float)bedBounds[0],(float)bedBounds[1],(float)bedBounds[2],(float)bedBounds[3]);
        mi.setParameter("bedMaskDepth",(float)bedBounds[4]);mi.setParameter("bedEnabled",ocean?1f:0f);
        mi.setParameter("bedRunupWidth",(float)runupWidth);
        // Authored clear/shallow fixture: RGB transmittance over1m=.85/.95/.98.
        // Coefficients=-ln(T)/metre,not measured universal water constants.
        // Open-ocean fixture uses a longer segment: with weakest extinction
        // .085203/m its remaining bottom transmission at 64m is below 0.5%.
        // The short baseline fixture remains available for controlled A/B.
        float clearPond=lakeCinematic?.75f:parkPond&&!terrace?.92f:1f;
        mi.setParameter("absorption",clearPond*(mapLake?.55f:parkPond?.48f:.162519f),
            clearPond*(mapLake?.21f:parkPond?.155f:.051293f),clearPond*(mapLake?.18f:parkPond?.115f:.020203f));
        mi.setParameter("opticalThickness",openShelf?64f:parkPond?9f:20f);
        mi.setParameter("scattering",parkPond?.012f:.025f,parkPond?.026f:.055f,parkPond?.033f:.065f);
        Texture foamMap=OceanBenchmark.loadTexture(e,assets,"env/p63/foam_cells.png",false);
        mi.setParameter("bedBaseColor",ocean?oceanScene.textures[0]:foamMap,new TextureSampler(TextureSampler.MinFilter.LINEAR_MIPMAP_LINEAR,TextureSampler.MagFilter.LINEAR,TextureSampler.WrapMode.REPEAT));
        mi.setParameter("bedMaterialAvailable",ocean?1f:0f);
        mi.setParameter("bedSceneColor",bedSource?oceanScene.bedSourceColour:foamMap,new TextureSampler(TextureSampler.MinFilter.LINEAR,TextureSampler.MagFilter.LINEAR,TextureSampler.WrapMode.CLAMP_TO_EDGE));
        mi.setParameter("bedSceneAvailable",bedSource?1f:0f);
        if(mat.hasParameter("lakePlanar")){
            mi.setParameter("lakePlanar",foamMap,new TextureSampler(TextureSampler.MinFilter.LINEAR,
                TextureSampler.MagFilter.LINEAR,TextureSampler.WrapMode.CLAMP_TO_EDGE));
            mi.setParameter("lakePlanarReady",0f);
        }
        if(lakeCinematic){
            if(!bedSource||!mat.hasParameter("lakeBedSourceScale"))
                throw new IllegalStateException("LAKE_BED_OVERSCAN_MATERIAL_OR_SOURCE_UNAVAILABLE");
            mi.setParameter("lakeBedSourceScale",OceanBenchmark.LAKE_BED_CAPTURE_SCALE);
            System.out.println("WATER_LAKE_BED_EDGE OVERSCAN_SCALE="+OceanBenchmark.LAKE_BED_CAPTURE_SCALE
                +" SOURCE=SAME_WORLD_BED FADE_PIXELS=8 MAIN_CAMERA_UNCHANGED=true");
        }
        float bedTexScale=mapLake?1f/6:terrace?1f/2.1f:1f/30;
        mi.setParameter("bedUvTransform",bedTexScale,-bedTexScale,0f,0f);
        mi.setParameter("foamCells",foamMap,new TextureSampler(TextureSampler.MinFilter.LINEAR_MIPMAP_LINEAR,TextureSampler.MagFilter.LINEAR,TextureSampler.WrapMode.REPEAT));
        mi.setParameter("deepWaterColor",.008f,.032f,.028f);
        mi.setParameter("roughness",parkPond?.082f:.075f);mi.setParameter("foamStrength",lakeCinematic?.35f:parkPond?.10f:shoreSurf?.90f:.65f);
        Bitmap normalBitmap;try(InputStream stream=assets.open("env/p63/capillary_normal.png")){
            android.graphics.BitmapFactory.Options options=new android.graphics.BitmapFactory.Options();options.inPremultiplied=false;
            normalBitmap=android.graphics.BitmapFactory.decodeStream(stream,null,options);}
        if(normalBitmap==null)throw new IllegalStateException("CAPILLARY_NORMAL_DECODE_FAILED");
        int nw=normalBitmap.getWidth(),nh=normalBitmap.getHeight();int[] normalColors=new int[nw*nh];normalBitmap.getPixels(normalColors,0,nw,0,0,nw,nh);
        ByteBuffer normalPixels=ByteBuffer.allocateDirect(nw*nh*4);for(int color:normalColors)normalPixels.put((byte)(color>>16)).put((byte)(color>>8)).put((byte)color).put((byte)255);normalPixels.flip();normalBitmap.recycle();
        checkpoint(output,"NORMAL_TEXTURE_CREATE");
        Texture normalMap=new Texture.Builder().width(nw).height(nh).levels(9).sampler(Texture.Sampler.SAMPLER_2D).format(Texture.InternalFormat.RGBA8)
            .usage(Texture.Usage.DEFAULT|Texture.Usage.GEN_MIPMAPPABLE).build(e);
        checkpoint(output,"NORMAL_UPLOAD_AND_MIPS");
        normalMap.setImage(e,0,new Texture.PixelBufferDescriptor(normalPixels,Texture.Format.RGBA,Texture.Type.UBYTE));normalMap.generateMipmaps(e);
        TextureSampler normalSampler=new TextureSampler(TextureSampler.MinFilter.LINEAR_MIPMAP_LINEAR,TextureSampler.MagFilter.LINEAR,TextureSampler.WrapMode.REPEAT);
        mi.setParameter("capillaryNormal",normalMap,normalSampler);
        checkpoint(output,"MICRO_MOMENTS_CREATE");
        org.json.JSONObject microInfo=new org.json.JSONObject(new String(OceanBenchmark.bytes(assets,"env/p63/micro_wave_provenance.json"),"UTF-8"));
        int microSize=spectralMicro?microInfo.getInt("size"):1,microLayers=spectralMicro?microInfo.getInt("frames"):1;
        if(microSize!=1&&microSize!=128||microLayers!=1&&microLayers!=64)throw new IllegalStateException("MICRO_DATA_BUDGET_INVALID");
        byte[] microBytes=spectralMicro?OceanBenchmark.bytes(assets,"env/p63/micro_wave_moments.bin"):new byte[8];
        if(microBytes.length!=microSize*microSize*microLayers*8)throw new IllegalStateException("MICRO_DATA_SIZE_MISMATCH");
        if(!Texture.isTextureFormatMipmappable(e,Texture.InternalFormat.RGBA16F))throw new IllegalStateException("MICRO_MOMENT_MIPS_UNAVAILABLE");
        ByteBuffer microPixels=ByteBuffer.allocateDirect(microBytes.length).order(ByteOrder.nativeOrder());microPixels.put(microBytes).flip();
        Texture microMap=new Texture.Builder().width(microSize).height(microSize).depth(microLayers).levels(spectralMicro?8:1)
            .sampler(Texture.Sampler.SAMPLER_2D_ARRAY).format(Texture.InternalFormat.RGBA16F)
            .usage(Texture.Usage.DEFAULT|Texture.Usage.GEN_MIPMAPPABLE).build(e);
        microMap.setImage(e,0,0,0,0,microSize,microSize,microLayers,new Texture.PixelBufferDescriptor(microPixels,Texture.Format.RGBA,Texture.Type.HALF));
        if(spectralMicro)microMap.generateMipmaps(e);
        mi.setParameter("microWaveMoments",microMap,normalSampler);
        mi.setParameter("microWaveInfo",(float)microInfo.getDouble("tile_metres"),(float)microInfo.getInt("frames"),(float)microInfo.getDouble("period_seconds"),spectralMicro?1f:0f);
        System.out.println("WATER_MICRO_MODE="+(spectralMicro?"SPECTRAL_IMMUTABLE_MOMENTS":"SOURCE_STATIC_NORMAL")+" UPLOAD_BYTES="+microBytes.length+" PER_FRAME_UPLOADS=0");
        checkpoint(output,"NORMAL_BOUND");
        int segments=ocean?OceanFixtureData.OCEAN_SEGMENTS:64,count=(segments+1)*(segments+1);
        // Cold fixture setup only. Store the actual adjacent-cell footprint;
        // never evaluate sub-cell waves as coarse vertex displacement.
        float[] gridX=new float[segments+1],gridZ=new float[segments+1];
        OceanFixtureData.fillWaterGrid(gridX,gridZ,ocean);
        if(mapLake)for(int i=0;i<=segments;i++){
            gridX[i]=(float)(surface[0]+(surface[1]-surface[0])*i/segments);
            gridZ[i]=(float)(surface[2]+(surface[3]-surface[2])*i/segments);
        }else if(parkPond)for(int i=0;i<=segments;i++){
            gridX[i]=-14+28f*i/segments;gridZ[i]=-12+27f*i/segments;
        }
        ByteBuffer vertices=ByteBuffer.allocateDirect(count*44).order(ByteOrder.nativeOrder());
        for(int z=0;z<=segments;z++)for(int x=0;x<=segments;x++){
            vertices.putFloat(gridX[x]).putFloat(surfaceY).putFloat(gridZ[z]);
            vertices.putFloat(-.70710678f).putFloat(0).putFloat(0).putFloat(.70710678f);
            vertices.putFloat((float)x/segments).putFloat((float)z/segments);
            vertices.putFloat(Math.max(gridX[x]-gridX[Math.max(0,x-1)],gridX[Math.min(segments,x+1)]-gridX[x]));
            vertices.putFloat(Math.max(gridZ[z]-gridZ[Math.max(0,z-1)],gridZ[Math.min(segments,z+1)]-gridZ[z]));
        }
        vertices.flip();VertexBuffer vb=new VertexBuffer.Builder().vertexCount(count).bufferCount(1)
            .attribute(VertexBuffer.VertexAttribute.POSITION,0,VertexBuffer.AttributeType.FLOAT3,0,44)
            .attribute(VertexBuffer.VertexAttribute.TANGENTS,0,VertexBuffer.AttributeType.FLOAT4,12,44)
            .attribute(VertexBuffer.VertexAttribute.UV0,0,VertexBuffer.AttributeType.FLOAT2,28,44)
            .attribute(VertexBuffer.VertexAttribute.CUSTOM0,0,VertexBuffer.AttributeType.FLOAT2,36,44).build(e);vb.setBufferAt(e,0,vertices);
        ByteBuffer index=ByteBuffer.allocateDirect(segments*segments*12).order(ByteOrder.nativeOrder());
        for(int z=0;z<segments;z++)for(int x=0;x<segments;x++){int a=z*(segments+1)+x,b=a+segments+1;for(int k:new int[]{a,b,a+1,a+1,b,b+1})index.putShort((short)k);}
        index.flip();IndexBuffer ib=new IndexBuffer.Builder().indexCount(segments*segments*6).bufferType(IndexBuffer.Builder.IndexType.USHORT).build(e);ib.setBuffer(e,index);
        int entity=EntityManager.get().create();new RenderableManager.Builder(1).boundingBox(new Box(0,surfaceY,6,ocean?1500:5,1,ocean?1500:5)).material(0,mi)
            .geometry(0,RenderableManager.PrimitiveType.TRIANGLES,vb,ib).culling(false).castShadows(false).receiveShadows(!noWaterShadows).build(e,entity);if(!source&&!dryReference)scene.addEntity(entity);
        HandlerThread reader=new HandlerThread("water-readback");reader.start();Handler handler=new Handler(reader.getLooper());
        if(lakeCinematic)lakeDressing.startBoat();
        else if(terrace)terraceScene.bridge.resume(0);else group.toggleRun(0);
        long ticks=0;
        double lakeBaseAmplitude=lakeCinematic?surface[4]:0;
        double lakeMinAmplitude=Double.POSITIVE_INFINITY,lakeMaxAmplitude=0;
        StringBuilder trace=new StringBuilder("frame,fixed_ticks,time,backend\n");
        StringBuilder review=new StringBuilder("frame,shot,fixed_ticks,displayed_body_slot,mean_water_y,m0,m1,m2,m3,m4,m5,m6,m7,m8,m9,m10,m11,m12,m13,m14,m15\n");
        float[] reviewTransform=new float[16];
        checkpoint(output,mapLake?"MAP_LAKE_REEL_BEGIN":"REEL_BEGIN");
        SwapChain lakeCloudSwap=lakeCinematic?e.createSwapChain(16,16,0):null;
        try(LakePlanarReflection lakeReflection=lakeCinematic?new LakePlanarReflection(oceanScene,lakeDressing,width,height,surfaceY):null;
                WaterSunFx fx=lakeCinematic?new WaterSunFx(assets,oceanScene,r,camera,width,height,lakeDressing.visibilityBlockers(oceanScene.shore)):
                    udsSunFx?new WaterSunFx(assets,oceanScene,r,camera,width,height):null;
                SolumReelRecorder reel=new SolumReelRecorder(e,output.toFile(),width,height,0,frames,
                    lakeCinematic?1_200_000:mapLake?1_400_000:terrace?775_000:parkPond?900_000:8_000_000,
                    lakeQuick?16L*1024*1024:lakeCinematic?(height==720?72L:40L)*1024*1024:mapLake?8L*1024*1024:terrace?14L*1024*1024:parkPond?10L*1024*1024:Long.MAX_VALUE,captureFps)){
            if(lakeReflection!=null)lakeReflection.bind(mi);
            int encoded=0;
            if(lakeQuick)System.out.println("WATER_LAKE_REVIEW TIMELINE=300 GPU_WINDOWS=0-15,135-150,284-299 PREVIOUS_VIEW_HISTORY_RESET_AT_CUTS=true");
            for(int frame=0;frame<(lakeQuick?300:frames);frame++){
                int shot=reviewSweep?waterSweep(camera,frame):0;
                if(mapLake)mapLakeCamera(camera,frame,lakeCinematic);
                else if(terrace)terraceCamera(camera,frame);
                else if(parkPond)pondCamera(camera,frame);
                else if(movingCamera&&ocean){
                    double seconds=frame/60.0;
                    camera.lookAt(-12+1.2*Math.sin(seconds*.6),5.1+.10*Math.sin(seconds*.5),20-.65*seconds,-3,3,-15,0,1,0);
                }
                if(lakeCinematic){
                    // Current owner sample is published once, before the two
                    // fixed steps and before any draw/occluder pass. One
                    // reused 13-double array, no per-body JNI or new clock.
                    oceanScene.advanceEnvironment(camera,frame==0?0:1f/captureFps);
                    oceanScene.sampleWind(sharedWind);
                    surface[4]=OceanFixtureData.approachLakeGust(surface[4],
                        OceanFixtureData.lakeGustTarget(lakeBaseAmplitude,sharedWind[3]));
                    physics.setFluidSurface(surface);
                    ticks=lakeDressing.advanceBoat(frame);
                    lakeDressing.applyWind(sharedWind[0],sharedWind[1],sharedWind[2],ticks/60f);
                    mi.setParameter("waveShape",(float)surface[4],(float)surface[5],(float)surface[6],surfaceY);
                    lakeMinAmplitude=Math.min(lakeMinAmplitude,surface[4]);
                    lakeMaxAmplitude=Math.max(lakeMaxAmplitude,surface[4]);
                }
                // Preserve all fixed steps and wind phase, but only submit
                // three 16-frame windows. History must not bridge these cuts.
                if(lakeQuick){
                    if(lakeMini?frame!=0&&frame!=150&&frame!=299:(frame>=16&&frame<135)||(frame>=151&&frame<284))continue;
                    if(lakeMini?frame!=0:frame==135||frame==284)v.clearFrameHistory(e);
                }
                // Filament commits MaterialInstance uniforms on the first
                // render in an accepted frame. Publish validity before any
                // cloud/bed/planar submission, including at the cold start.
                boolean currentLakeReflection=lakeReflection!=null&&lakeReflection.prepare(camera);
                if(lakeReflection!=null)mi.setParameter("lakePlanarReady",currentLakeReflection?1f:0f);
                boolean separateCloud=lakeCinematic&&fx.hasCurrentSunConsumer();
                if(separateCloud){
                    if(frame==0)checkpoint(output,"LAKE_CLOUDS_SEPARATE_ACCEPTED_PREPASS");
                    if(!beginBounded(r,lakeCloudSwap))throw new IllegalStateException("LAKE_CLOUD_FRAME_REFUSED");
                    try{
                        oceanScene.prepareCurrentAt(r,camera,width,height);
                    }finally{r.endFrame();}
                    // Both canonical UDS passes require renderStandaloneView and
                    // must finish outside either swap chain's accepted frame.
                    if(frame==0)checkpoint(output,"LAKE_UDS_FX_STANDALONE_MASK_AND_SHAFT");
                    fx.beforeWater(r);
                }
                boolean accepted=beginBounded(r,reel.swap);
                if(!accepted){checkpoint(output,"FRAME_REFUSED_FRAME_"+frame);throw new IllegalStateException("FRAME_REFUSED_TIMEOUT_3S_FRAME_"+frame);}
                long frameNanos=terrace||mapLake?(frame*1_000_000_000L+captureFps-1)/captureFps:frame*16_666_667L;
                if(terrace){terraceScene.bridge.advance(frameNanos);ticks=terraceScene.bridge.readback().fixedTicks;}
                else if(!lakeCinematic){group.advanceInsideAcceptedFrame(frameNanos);ticks=group.readback().fixedTicks;}
                float time=ticks/60f;
                mi.setParameter("simulationTime",time);
                if(terrace)terraceScene.bindWaterContacts(mi);
                if(shoreSurf)oceanScene.setShoreSurfTime(time);
                if(oceanScene!=null)oceanScene.renderBedSource(r,camera);
                if(currentLakeReflection)lakeReflection.render(r);
                ByteBuffer reflectionPixels=lakeMini?ByteBuffer.allocateDirect(width*height*4).order(ByteOrder.nativeOrder()):null;
                CountDownLatch reflectionDone=lakeMini?new CountDownLatch(1):null;
                if(lakeMini){
                    if(!currentLakeReflection)throw new IllegalStateException("LAKE_REFLECTION_PROJECTION_UNAVAILABLE:"+frame);
                    lakeReflection.readSource(r,reflectionPixels,handler,reflectionDone::countDown);
                }
                if(frame==0)checkpoint(output,"FIRST_FRAME_CLOUD_PREPARE");
                if(oceanScene!=null&&!separateCloud){
                    if(lakeCinematic)oceanScene.prepareCurrentAt(r,camera,width,height);
                    else oceanScene.prepareAt(r,camera,width,height,1f/captureFps);
                }
                if(lakeCinematic){
                    // Keep GGX/SSR/Fresnel; widen the glint instead of clipping
                    // reflected radiance or lowering the whole scene exposure.
                    mi.setParameter("roughness",.108f+.023f*sharedWind[3]);
                }
                if(frame==0)checkpoint(output,"FIRST_FRAME_MAIN_RENDER");
                r.render(v);
                // Same accepted frame and TAA history, before the post-only
                // UDS effects. One extra readback for the hull comparison,
                // no second rendering or toggle that changes simulation.
                boolean comparePost=lakeMainStill&&frame==150;
                ByteBuffer beforePost=comparePost?ByteBuffer.allocateDirect(width*height*4):null;
                CountDownLatch beforePostDone=comparePost?new CountDownLatch(1):null;
                if(comparePost)r.readPixels(0,0,width,height,new Texture.PixelBufferDescriptor(beforePost,
                    Texture.Format.RGBA,Texture.Type.UBYTE,1,0,0,0,handler,beforePostDone::countDown));
                if(fx!=null)fx.afterWater(r);
                boolean evidenceFrame=lakeQuick?frame==0||frame==150||frame==299:reviewSweep
                    ?frame==0||frame==18||frame==42||frame==96||frame==163||frame==239
                    :frame==0||frame==frames/2||frame==frames-1;
                if(evidenceFrame){
                    if(terrace)terraceScene.trace(frame);
                    if(lakeCinematic)lakeDressing.traceBoat(frame);
                    if(reviewSweep){
                        long tick=group.readback().fixedTicks;
                        for(int i=0;i<reviewObjects.length;i++){
                            // The visual child only stores mesh scale. Jolt
                            // writes its parent; the displayed pose is WORLD.
                            e.getTransformManager().getWorldTransform(reviewObjects[i],reviewTransform);
                            review.append(frame).append(',').append(SWEEP_SHOTS[shot]).append(',')
                                .append(tick).append(',').append(i).append(',').append(surfaceY);
                            for(float value:reviewTransform)review.append(',').append(value);
                            review.append('\n');
                        }
                    }
                    ByteBuffer pixels=ByteBuffer.allocateDirect(width*height*4);CountDownLatch done=new CountDownLatch(1);
                    if(frame==0)checkpoint(output,"FIRST_FRAME_READBACK_SUBMIT");
                    r.readPixels(0,0,width,height,new Texture.PixelBufferDescriptor(pixels,Texture.Format.RGBA,Texture.Type.UBYTE,1,0,0,0,handler,done::countDown));
                    r.endFrame();if(frame==0)checkpoint(output,"FIRST_FRAME_GPU_WAIT");
                    e.flushAndWait();if(!done.await(10,TimeUnit.SECONDS))throw new IllegalStateException("READBACK_TIMEOUT");
                    if(frame==0)checkpoint(output,"FIRST_FRAME_COMPLETE");
                    writeStill(pixels,width,height,output.resolve("frame_"+frame+".png"));
                    if(lakeMini){
                        if(!reflectionDone.await(10,TimeUnit.SECONDS))throw new IllegalStateException("LAKE_REFLECTION_READBACK_TIMEOUT");
                        FloatBuffer src=reflectionPixels.asFloatBuffer();
                        ByteBuffer display=ByteBuffer.allocate(width*height);
                        int opaque=0;
                        while(src.remaining()>=4){
                            for(int channel=0;channel<3;channel++)
                                display.put((byte)(255*Math.sqrt(Math.max(0f,Math.min(1f,src.get())))));
                            float a=src.get();if(a>.5f)opaque++;
                            display.put((byte)(255*Math.max(0f,Math.min(1f,a))));
                        }
                        writeStill(display,width/2,height/2,output.resolve("planar_"+frame+".png"));
                        System.out.println("WATER_LAKE_PLANAR_STILL FRAME="+frame+" VALID_ALPHA_PIXELS="+opaque);
                    }
                    if(comparePost){
                        if(!beforePostDone.await(10,TimeUnit.SECONDS))throw new IllegalStateException("LAKE_MAIN_STILL_READBACK_TIMEOUT");
                        writeStill(beforePost,width,height,output.resolve("frame_150_main_only.png"));
                        System.out.println("WATER_LAKE_FX_BOUNDARY FRAME=150 SAME_ACCEPTED_FRAME=true MAIN_BEFORE_UDS_POST=true");
                    }
                }else r.endFrame();
                reel.submitted(encoded++);
                if(lakeCinematic&&!lakeQuick&&frame%30==0&&frame!=0&&frame!=frames/2)lakeDressing.traceBoat(frame);
                if(frame%30==0||mapLake&&frame==frames-1)trace.append(frame).append(',').append(ticks).append(',').append(time).append(",VULKAN\n");
            }
            // The last presented frame may not be a readback frame in a
            // short diagnostic. Flush it before giving codec end-of-stream.
            e.flushAndWait();
            reel.finish();
            Files.write(output.resolve("trace.csv"),trace.toString().getBytes("UTF-8"));
            if(fx!=null)fx.logProof();
            if(lakeReflection!=null)lakeReflection.logProof();
            if(lakeCinematic)System.out.println("WATER_LAKE_WIND_COUPLING SOURCE=UDS AMPLITUDE_MIN="+lakeMinAmplitude
                +" AMPLITUDE_MAX="+lakeMaxAmplitude+" TARGETS=JOLT_VERTEX_SHADING_PLANTS_DUST DIRECTION_PHASE_UNCHANGED=true");
            if(reviewSweep)Files.write(output.resolve("defect_sweep.csv"),review.toString().getBytes("UTF-8"));
            if(terrace){
                if(terraceScene.bridge.readback().backendFailures!=0||ticks<595||ticks>599)
                    throw new IllegalStateException("TERRACE_PHYSICS_CLOCK_OR_BACKEND");
                System.out.println("TERRACE_PAN=CLOSE_TO_WIDE capture_fps=30 physics_hz=60");
            }
            if(mapLake)System.out.println("WATER_MAP_LAKE_REEL backend="+e.getBackend()+
                " geometry=MAP_LAKE_V"+(lakeCinematic?2:1)+" frames="+frames+" ssr_requested="+ssr+
                " simulationTicks="+ticks+" boatDynamics="+(lakeCinematic?"JOLT_COMMITTED":"UNAVAILABLE"));
            System.out.println("WATER_SURFACE_CAPTURE_PASS frames="+frames+" fixed_ticks="+ticks+" native_jolt=true backend=VULKAN ssr_probe="+ssr+" visual="+(source?"SOURCE_MARKER":"PBR_SURFACE"));
        }finally{
            if(lakeCloudSwap!=null)e.destroySwapChain(lakeCloudSwap);
            if(lakeDressing!=null)lakeDressing.close();
            if(pondGeometry!=null)pondGeometry.close(); // borrows P3 mesh and Material
            if(group!=null)group.close();
            if(terraceScene!=null)terraceScene.close();
            scene.removeEntity(entity);e.destroyEntity(entity);EntityManager.get().destroy(entity);e.destroyVertexBuffer(vb);e.destroyIndexBuffer(ib);e.destroyMaterialInstance(mi);e.destroyMaterial(mat);
            if(oceanScene!=null)oceanScene.close(); // release borrowed bed colour AFTER water instance
            e.destroyTexture(normalMap);e.destroyTexture(microMap);e.destroyTexture(bedTexture);e.destroyTexture(foamMap);
            scene.removeEntity(sun);e.destroyEntity(sun);EntityManager.get().destroy(sun);scene.setIndirectLight(null);e.destroyIndirectLight(ibl);e.destroyTexture(cube);
            e.destroyView(v);if(terraceGrade!=null)e.destroyColorGrading(terraceGrade);
            e.destroyRenderer(r);e.destroyScene(scene);e.destroyCameraComponent(ce);EntityManager.get().destroy(ce);e.destroy();reader.quitSafely();reader.join(3000);
        }
    }
    private static boolean beginBounded(Renderer renderer,SwapChain swap)throws Exception{
        boolean accepted=false;long deadline=System.nanoTime()+3_000_000_000L;
        do{accepted=renderer.beginFrame(swap,System.nanoTime());if(!accepted)Thread.sleep(4);}
        while(!accepted&&System.nanoTime()<deadline);
        return accepted;
    }
    private static void writeStill(ByteBuffer pixels,int width,int height,Path output)throws IOException {
        pixels.rewind();int[] argb=new int[width*height];
        for(int i=0;i<argb.length;i++){
            int rr=pixels.get()&255,g=pixels.get()&255,b=pixels.get()&255,a=pixels.get()&255;
            argb[i]=(a<<24)|(rr<<16)|(g<<8)|b;
        }
        Bitmap bmp=Bitmap.createBitmap(argb,width,height,Bitmap.Config.ARGB_8888);
        try(OutputStream f=Files.newOutputStream(output)){bmp.compress(Bitmap.CompressFormat.PNG,100,f);}
        finally{bmp.recycle();}
    }
    private static void mapLakeCamera(Camera camera,int frame,boolean cinematic){
        if(cinematic){
            if(frame==0)camera.setProjection(42,16.0/9.0,.14,220,Camera.Fov.VERTICAL);
            double t=frame/299.0,arc=t*t*(3-2*t),rise=Math.pow(arc,1.50);
            double angle=.72+1.38*arc,radius=6.95+12.7*arc;
            camera.lookAt(13.42+radius*Math.cos(angle),4.74+9.6*rise,-3.05+radius*Math.sin(angle),
                10.1-7.0*rise,4.44-.45*rise,-6.2-3.6*rise,0,1,0);
            return;
        }
        double q=frame/119.0,s=q*q*(3-2*q);
        camera.lookAt(20.58-2.9*s,5.02-.58*s,10.2-3.3*s,
            6.3-2.0*s,4.03+.08*s,-12.4+1.3*s,0,1,0);
    }
    private static void pondCamera(Camera camera,int frame){
        double seconds=frame/60.0;
        camera.lookAt(10.4-.94*seconds,5.65-.27*seconds,13.8-.47*seconds,
            -.9-1.15*seconds,4.1,-5.2,-0.01,1,0);
    }
    private static void terraceCamera(Camera camera,int frame){
        double t=frame/299.0;
        double s=t*t*(3.0-2.0*t);
        camera.lookAt(2.85+9.15*s,4.74+4.41*s,6.75+7.05*s,
            -.62-.31*s,3.43+.58*s,-.15-3.55*s,0,1,0);
    }
}
