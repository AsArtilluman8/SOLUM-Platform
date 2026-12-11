package com.solum.engine.vfx;

import android.content.res.AssetManager;
import android.graphics.Bitmap;
import android.os.Handler;
import android.os.HandlerThread;
import com.google.android.filament.*;
import com.solum.engine.runtime.authoring.SolumCurveAssetV1;
import java.nio.*;
import java.nio.file.*;
import java.nio.charset.StandardCharsets;
import java.util.*;
import java.util.concurrent.*;
import org.json.*;

/** Generic source-recipe capture on existing canonical C++ GPU-stage consumer.
 * Java owns scene/capture and coarse inputs ONLY,never particle evaluation. */
public final class SolumVfxRecipeAbCapture {
    static final int W=320,H=180;
    static boolean flipY=true;
    static void need(boolean b,String s){if(!b)throw new IllegalStateException(s);}
    static byte[] read(Path root,JSONObject files,String name)throws Exception{
        byte[] b=Files.readAllBytes(root.resolve(name));need(SolumVfxProjectResources.sha256(b).equals(files.getString(name)),"FIXTURE_HASH:"+name);return b;
    }
    static void save(Path p,byte[] b)throws Exception{
        int[] pixels=new int[W*H];for(int y=0;y<H;y++)for(int x=0;x<W;x++){int i=(y*W+x)*4;pixels[(flipY?H-y-1:y)*W+x]=0xff000000|((b[i]&255)<<16)|((b[i+1]&255)<<8)|(b[i+2]&255);}
        Bitmap bitmap=Bitmap.createBitmap(pixels,W,H,Bitmap.Config.ARGB_8888);try(java.io.OutputStream o=Files.newOutputStream(p)){need(bitmap.compress(Bitmap.CompressFormat.PNG,100,o),"PNG");}finally{bitmap.recycle();}
    }
    static byte[] frame(Engine e,Renderer renderer,View view,SwapChain swap,Handler handler,ByteBuffer b)throws Exception{
        need(renderer.beginFrame(swap,System.nanoTime()),"BEGIN_FRAME");b.clear();CountDownLatch done=new CountDownLatch(1);renderer.render(view);
        renderer.readPixels(0,0,W,H,new Texture.PixelBufferDescriptor(b,Texture.Format.RGBA,Texture.Type.UBYTE,1,0,0,0,handler,done::countDown));renderer.endFrame();e.flushAndWait();need(done.await(10,TimeUnit.SECONDS),"READBACK");b.rewind();byte[] result=new byte[b.remaining()];b.get(result);return result;
    }
    static float[] linear(String c){float[] a=new float[3];for(int i=0;i<3;i++){double x=Integer.parseInt(c.substring(1+2*i,3+2*i),16)/255.;a[i]=(float)(x<=.04045?x/12.92:Math.pow((x+.055)/1.055,2.4));}return a;}
    static double[] mapped(JSONArray a)throws Exception{return new double[]{a.getDouble(0),a.getDouble(2),-a.getDouble(1)};}
    static SolumVfxStageExecution.Instance[] stages(Object component)throws Exception{
        java.lang.reflect.Field p=component.getClass().getDeclaredField("presenter");p.setAccessible(true);Object presenter=p.get(component);
        java.lang.reflect.Field s=presenter.getClass().getDeclaredField("constructionStages");s.setAccessible(true);return (SolumVfxStageExecution.Instance[])s.get(presenter);
    }
    public static void main(String[] args)throws Exception{
        Path root=Paths.get(args[0]),out=Paths.get(args[1]);Files.createDirectories(out);JSONObject m=new JSONObject(new String(Files.readAllBytes(root.resolve("manifest.json")),StandardCharsets.UTF_8)),files=m.getJSONObject("files"),source=m.getJSONObject("recipe");
        boolean grid="GRID".equals(System.getenv("SOLUM_R1_AB_SCENE"));JSONArray entries=m.getJSONArray("layers");
        JSONArray fixedOrder=null;float flashGain=args.length==7?Float.parseFloat(args[6]):1;need(Float.isFinite(flashGain)&&flashGain>=0&&flashGain<=64,"AUTHORED_FLASH_GAIN_BOUND");
        if(args.length>4){
            byte[] metadata=Files.readAllBytes(Paths.get(args[4]));need((args.length==6||args.length==7)&&SolumVfxProjectResources.sha256(metadata).equals(args[5]),"PRESENTATION_HASH");JSONObject order=new JSONObject(new String(metadata,StandardCharsets.UTF_8));
            need(order.getString("schema").equals("solum.vfx.fixed-camera-layer-order/v1")&&order.getString("source_manifest_sha256").equals(SolumVfxProjectResources.sha256(Files.readAllBytes(root.resolve("manifest.json"))))&&order.getInt("frames")==117&&order.getInt("fps")==24,"PRESENTATION_PROFILE");
            JSONArray samples=order.getJSONArray("order_far_to_near");need(samples.length()==117,"PRESENTATION_FRAME_COUNT");fixedOrder=samples.getJSONArray(0);
            for(int i=1;i<samples.length();i++)need(fixedOrder.toString().equals(samples.getJSONArray(i).toString()),"DYNAMIC_LAYER_ORDER_NOT_ADMITTED_BY_FIXED_PROFILE");
        }
        if(grid){JSONArray selected=new JSONArray();for(int i=0;i<entries.length();i++)if(!entries.getJSONObject(i).getBoolean("scenery"))selected.put(entries.getJSONObject(i));entries=selected;}
        int n=entries.length();float duration=(float)source.getDouble("duration");
        JSONObject receipt=new JSONObject().put("OWNER","SOLUM_SOURCE_RECIPE_GPU_CAPTURE").put("status","RUNNING").put("java_particle_mirror",false).put("source_layers",6).put("AAA",false);
        Engine e=null;SolumFilamentVfxBackend backend=null;SolumFilamentVfxBackend.HeroComponentResources component=null;AutoCloseable scope=null;SolumVfxReviewStage reviewStage=null;ToneMapper tone=null;ColorGrading grading=null;HandlerThread thread=new HandlerThread("RecipeReadback");
        try{
            ArrayList<SolumVfxResourceCatalog.Resource> resources=new ArrayList<>();HashSet<String> textureIds=new HashSet<>();SolumVfxResourceCatalog.Resource[] meshes=new SolumVfxResourceCatalog.Resource[n],materials=new SolumVfxResourceCatalog.Resource[n];SolumVfxStageProgramme[] stages=new SolumVfxStageProgramme[n];
            for(int i=0;i<n;i++){
                receipt.put("phase","COLD_LAYER_"+i);Files.write(out.resolve("native.json"),receipt.toString(2).getBytes(StandardCharsets.UTF_8));
                JSONObject row=entries.getJSONObject(i);String name=row.getString("id");Path d=Paths.get(row.optString("resource_dir",root.resolve(name).toString()));
                need(d.toAbsolutePath().normalize().startsWith(root.toAbsolutePath().getParent().normalize())&&d.getFileName().toString().equals(name),"SEALED_RESOURCE_SCOPE");
                meshes[i]=SolumVfxProjectResources.mesh(d,"mesh.bin","source.mesh."+i,row.getInt("vertices"),row.getInt("indices"),SolumVfxResourceCatalog.MeshCoordinateBasis.SOLUM_Y_UP);resources.add(meshes[i]);
                if(!row.isNull("texture_id")){
                    SolumVfxResourceCatalog.Resource texture=SolumVfxProjectResources.texture(d,"texture.png","r1.texture",SolumVfxResourceCatalog.MaterialPath.valueOf(row.getString("texture_path")),SolumVfxResourceCatalog.ColorSpace.SRGB_COLOR,SolumVfxResourceCatalog.AlphaSemantic.STRAIGHT_OPACITY,SolumVfxResourceCatalog.Wrap.CLAMP);
                    need(texture.id.equals(row.getString("texture_id")),"TEXTURE_ID");if(textureIds.add(texture.id))resources.add(texture);
                }
                materials[i]=SolumVfxMaterialProgram.prepare(d,"material/program.svfxmat","source.mat."+i);resources.add(materials[i]);
                stages[i]=SolumVfxStageProgramme.decode(SolumVfxNativeStageCompiler.compile(new String(read(root,files,name+"/stage.json"),StandardCharsets.UTF_8),row.getInt("vertices")));
            }
            scope=SolumVfxProjectResources.activate(resources.toArray(new SolumVfxResourceCatalog.Resource[0]));
            SolumVfxSystem.Layer[] layers=new SolumVfxSystem.Layer[n];String[] ids=new String[n];double[][] phases=new double[n][];byte[][] carriers=new byte[n][];
            for(int i=0;i<n;i++){
                JSONObject row=entries.getJSONObject(i);ids[i]=row.getString("id");SolumVfxSystem.Layer seed=SolumVfxSystem.authoringLayer(ids[i]);String blend=row.getString("blend");
                boolean lit=SolumVfxMaterialProgram.decode(SolumVfxProjectResources.readVerified(materials[i])).lit;
                SolumVfxSystem.MaterialDefinition material=seed.material.withAuthoredProgram(materials[i].id,blend.equals("add")?SolumVfxSystem.BlendMode.ADDITIVE:blend.equals("opaque")?SolumVfxSystem.BlendMode.OPAQUE:SolumVfxSystem.BlendMode.ALPHA,1,1,false,lit?SolumVfxSystem.LightingMode.SCENE_LIT:SolumVfxSystem.LightingMode.UNLIT);
                layers[i]=new SolumVfxSystem.Layer(ids[i],1,true,SolumVfxSystem.Space.WORLD,SolumVfxSystem.SpawnShape.POINT,SolumVfxSystem.RendererType.MESH,SolumVfxSystem.SurfaceFilter.ANY,1,SolumVfxParameterSource.constant(duration),SolumVfxParameterSource.constant(0),SolumVfxParameterSource.constant(1),material,new SolumVfxSystem.Module[]{SolumVfxSystem.Module.scalar("burst",SolumVfxSystem.ModuleType.INSTANT_BURST,SolumVfxParameterSource.constant(1))},new SolumVfxSystem.EventBinding[0],meshes[i].id,"hero_atlas");
                phases[i]=new double[]{0,duration,0,0,0};int vertices=row.getInt("vertices"),indices=row.getInt("indices");carriers[i]=new byte[56+vertices*80+indices*2];ByteBuffer.wrap(carriers[i]).order(ByteOrder.LITTLE_ENDIAN).put(new byte[]{'S','V','X','F','U','N','C','1'}).putInt(vertices).putInt(indices);
            }
            SolumVfxConstructionProgram programme=new SolumVfxConstructionProgram(ids,phases,carriers);for(int i=0;i<n;i++)programme=programme.withStageMeshProgramme(ids[i],stages[i],meshes[i]);
            SolumVfxRecipe recipe=SolumVfxRecipe.heroProjectile().withDuration(duration).withSystem(new SolumVfxSystem("source_recipe",1,layers,SolumVfxRecipeCompiler.CAPABILITY_ID,"none")).withConstructionProgram(programme);
            SolumVfxRecipeCompiler compiler=new SolumVfxRecipeCompiler(SolumVfxNativeStageCompiler.compilerOrNull());SolumVfxRecipeCompiler.Result compiled=compiler.compile(recipe);need(compiled.accepted(),"COMPILE:"+compiled.reason);
            SolumVfxAuthoringApi authoring=new SolumVfxAuthoringApi(SolumVfxNativeStageCompiler.compilerOrNull());need(authoring.apply(recipe),"AUTHORING:"+authoring.status());Files.write(out.resolve("source_document.svfx"),authoring.exportDocument().getBytes(StandardCharsets.UTF_8));
            AssetManager assets=AssetManager.class.getDeclaredConstructor().newInstance();AssetManager.class.getMethod("addAssetPath",String.class).invoke(assets,args[2]);Filament.init();SolumVfxDiagnosticPanic.install(out.resolve("panic.json").toString());e=Engine.create(Engine.Backend.VULKAN);Scene scene=e.createScene();Renderer renderer=e.createRenderer();
            Renderer.ClearOptions clear=new Renderer.ClearOptions();clear.clear=true;clear.clearColor=new float[]{0,0,0,1};renderer.setClearOptions(clear);
            Camera camera=e.createCamera(EntityManager.get().create());JSONObject cam=source.getJSONObject("camera");double[] eye=mapped(cam.getJSONArray("position")),target=mapped(cam.getJSONArray("target"));double fov=Math.toDegrees(2*Math.atan(36.0/(W/(double)H)/(2*cam.getDouble("lens"))));camera.setProjection(fov,W/(double)H,.1,1000,Camera.Fov.VERTICAL);camera.lookAt(eye[0],eye[1],eye[2],target[0],target[1],target[2],0,1,0);camera.setExposure(1f,(float)(1.2*Math.pow(2,source.optDouble("exposure",0))/683.0),100f);
            View view=e.createView();view.setCamera(camera);view.setScene(scene);view.setViewport(new Viewport(0,0,W,H));view.setSampleCount(4);view.setDithering(View.Dithering.NONE);view.setPostProcessingEnabled(true);View.BloomOptions bloom=new View.BloomOptions();bloom.enabled=false;view.setBloomOptions(bloom);
            String agxLook=System.getenv("SOLUM_VFX_REVIEW_AGX_LOOK");if(agxLook==null)agxLook="NONE";need(agxLook.equals("NONE")||agxLook.equals("PUNCHY"),"REVIEW_AGX_LOOK_UNKNOWN");
            tone=new ToneMapper.Agx(ToneMapper.Agx.AgxLook.valueOf(agxLook));grading=new ColorGrading.Builder().toneMapper(tone).quality(ColorGrading.QualityLevel.HIGH).build(e);view.setColorGrading(grading);
            receipt.put("review_directional_lux",SolumVfxDiagnosticLight.intensity(System.getenv("SOLUM_VFX_REVIEW_SCENE_LIGHT_LUX"))).put("review_agx_look",agxLook);
            if(grid){AssetManager.class.getMethod("addAssetPath",String.class).invoke(assets,args[3]);reviewStage=new SolumVfxReviewStage(e,scene,assets,true);camera.setExposure(16,1f/125,100);receipt.put("camera_exposure_profile","EXISTING_REVIEW_SCENE_F16_SHUTTER_1_125_ISO100_NOT_SOURCE_BLENDER_EXPOSURE");}
            // Source is radiometric;Filament lights are photometric.683lm/W is
            // paired with reciprocal camera exposure,not an artist's effect gain.
            // AREA light and exact Blender AgX remain separate open requirements.
            float[] world=linear(source.getString("world_color"));float strength=(float)source.getDouble("world_strength");float[] sh={world[0]*strength*683f*3.5449077f,world[1]*strength*683f*3.5449077f,world[2]*strength*683f*3.5449077f};IndirectLight ibl=new IndirectLight.Builder().irradiance(1,sh).intensity(1).build(e);scene.setIndirectLight(ibl);
            receipt.put("authored_flash_gain",flashGain).put("flash_gain_scope","OWNER_REQUESTED_ARTISTIC_SURFACE_LIGHT_NOT_SOURCE_PARITY_OR_35_PERCENT_CALIBRATION");
            ArrayList<Integer> lights=new ArrayList<>();ArrayList<SolumCurveAssetV1> envelopes=new ArrayList<>();JSONArray missing=new JSONArray();JSONArray ls=source.getJSONArray("lights");
            for(int i=0;i<ls.length();i++){
                JSONObject light=ls.getJSONObject(i);if(!light.getString("kind").equals("POINT")){missing.put(new JSONObject().put("requirement",light).put("reason","FILAMENT_PUBLIC_AREA_LIGHT_NOT_BOUND"));continue;}
                int entity=EntityManager.get().create();double[] p=mapped(light.getJSONArray("position"));float[] color=linear(light.getString("color"));LightManager.ShadowOptions shadow=new LightManager.ShadowOptions();shadow.mapSize=512;new LightManager.Builder(LightManager.Type.POINT).position((float)p[0],(float)p[1],(float)p[2]).color(color[0],color[1],color[2]).intensity((float)light.getDouble("power"),1f).falloff(100).castShadows(true).shadowOptions(shadow).build(e,entity);scene.addEntity(entity);lights.add(entity);
                ArrayList<SolumCurveAssetV1.Key> keys=new ArrayList<>();JSONArray envelope=light.getJSONArray("envelope");for(int k=0;k<envelope.length();k++){JSONArray key=envelope.getJSONArray(k);keys.add(new SolumCurveAssetV1.Key(key.getDouble(0),key.getDouble(1)*light.getDouble("power")*683*flashGain,0,0,SolumCurveAssetV1.Interpolation.LINEAR));}envelopes.add(new SolumCurveAssetV1("source_light"+i,1,keys));
            }
            SwapChain swap=e.createSwapChain(W,H,SwapChainFlags.CONFIG_READABLE);thread.start();Handler handler=new Handler(thread.getLooper());ByteBuffer pixels=ByteBuffer.allocateDirect(W*H*4);
            if(grid){
                // Reuse the existing review stage's target ONLY as a camera/
                // readback fiducial before the effect.No diagnostic wall in movie.
                // Keep the orientation fiducial measurable independently of an
                // artist's dark scene profile;restore scene lux before capture.
                int reviewLight=e.getLightManager().getInstance(reviewStage.light);e.getLightManager().setIntensity(reviewLight,70000);
                byte[] baseline=frame(e,renderer,view,swap,handler,pixels);TransformManager transforms=e.getTransformManager();int tr=transforms.getInstance(reviewStage.targetEntity);if(tr==0){transforms.create(reviewStage.targetEntity);tr=transforms.getInstance(reviewStage.targetEntity);}
                float[] matrix={1,0,0,0,0,1,0,0,0,0,1,0,0,1,0,1};transforms.setTransform(tr,matrix);scene.addEntity(reviewStage.targetEntity);byte[] marked=frame(e,renderer,view,swap,handler,pixels);
                int lo=H,hi=-1,count=0;for(int y=0;y<H;y++)for(int x=0;x<W;x++){int at=(y*W+x)*4,diff=0;for(int c=0;c<3;c++)diff=Math.max(diff,Math.abs((marked[at+c]&255)-(baseline[at+c]&255)));if(diff>2){lo=Math.min(lo,y);hi=Math.max(hi,y);count++;}}
                double fx=target[0]-eye[0],fy=target[1]-eye[1],fz=target[2]-eye[2],length=Math.sqrt(fx*fx+fy*fy+fz*fz);fx/=length;fy/=length;fz/=length;double rl=Math.sqrt(fx*fx+fz*fz),rx=-fz/rl,rz=fx/rl,ux=-fy*rz,uy=fx*rz-fz*rx,uz=fy*rx;
                double expectedLo=H-1,expectedHi=0;for(double x:new double[]{-.1,2.45})for(double y:new double[]{1.18,3.72}){double dx=x-eye[0],dy=y-eye[1],dz=-2.2-eye[2];double depth=dx*fx+dy*fy+dz*fz;double ndc=(dx*ux+dy*uy+dz*uz)/depth/Math.tan(Math.toRadians(fov)*.5);double py=Math.max(0,Math.min(H-1,(1-ndc)*H*.5));expectedLo=Math.min(expectedLo,py);expectedHi=Math.max(expectedHi,py);}
                double rawError=Math.abs(lo-expectedLo)+Math.abs(hi-expectedHi),flipError=Math.abs((H-1-hi)-expectedLo)+Math.abs((H-1-lo)-expectedHi);need(count>10&&Math.min(rawError,flipError)<12&&Math.abs(rawError-flipError)>16,"READBACK_ORIENTATION_UNPROVEN:"+lo+":"+hi+":"+expectedLo+":"+expectedHi);flipY=flipError<rawError;
                receipt.put("readback_projection_control",new JSONObject().put("visible_pixels",count).put("raw_min_y",lo).put("raw_max_y",hi).put("expected_top_min_y",expectedLo).put("expected_top_max_y",expectedHi).put("flip_y",flipY));save(out.resolve("projection_control.png"),marked);scene.removeEntity(reviewStage.targetEntity);e.getLightManager().setIntensity(reviewLight,SolumVfxDiagnosticLight.intensity(System.getenv("SOLUM_VFX_REVIEW_SCENE_LIGHT_LUX")));frame(e,renderer,view,swap,handler,pixels);
                // Separate shadow-path control using the EXISTING review target.
                // It never appears in the movie and never changes effect geometry.
                float[] control={.25f,0,0,0,0,.25f,0,0,0,0,.25f,0,-.15f,.05f,0,1};transforms.setTransform(tr,control);
                RenderableManager rm=e.getRenderableManager();int occluder=rm.getInstance(reviewStage.targetEntity);rm.setCastShadows(occluder,true);scene.addEntity(reviewStage.targetEntity);
                for(int i=0;i<lights.size();i++)e.getLightManager().setIntensity(e.getLightManager().getInstance(lights.get(i)),envelopes.get(i).sample(.08f));
                byte[] shadowOn=frame(e,renderer,view,swap,handler,pixels);rm.setCastShadows(occluder,false);byte[] shadowOff=frame(e,renderer,view,swap,handler,pixels);
                int changed=0,max=0;for(int at=0;at<shadowOn.length;at+=4){int d=0;for(int c=0;c<3;c++)d=Math.max(d,Math.abs((shadowOn[at+c]&255)-(shadowOff[at+c]&255)));if(d>1)changed++;max=Math.max(max,d);}
                save(out.resolve("receiver_shadow_control_on.png"),shadowOn);save(out.resolve("receiver_shadow_control_off.png"),shadowOff);
                receipt.put("receiver_shadow_control",new JSONObject().put("existing_review_target",true).put("pixels_above_1",changed).put("maximum_difference",max).put("verdict",changed>0?"VISIBLE_RECEIVER_SHADOW":"UNAVAILABLE_SHADOW_PATH_NOT_VISUALLY_PROVEN"));
                scene.removeEntity(reviewStage.targetEntity);for(int i=0;i<lights.size();i++)e.getLightManager().setIntensity(e.getLightManager().getInstance(lights.get(i)),envelopes.get(i).sample(0));frame(e,renderer,view,swap,handler,pixels);
            }
            backend=new SolumFilamentVfxBackend(assets,e,scene);component=backend.createHeroComponent(compiled.compiled);
            SolumVfxHeroRequest request=new SolumVfxHeroRequest(compiled.compiled,true,1,"source-recipe-owner",0,0,0,0,0,-1,null);
            JSONArray isolated=new JSONArray(),flashSamples=new JSONArray();byte[] floorBaseline=null;
            for(int f=0;f<117;f++){
                final float t=f/24f;float delta=f==0?.000001f:1f/24;SolumVfxFrameContext context=new SolumVfxFrameContext(f+1,delta,true,null,(float)eye[0],(float)eye[1],(float)eye[2],(float)(target[0]-eye[0]),(float)(target[1]-eye[1]),(float)(target[2]-eye[2]),0,1,0,0,0,0,(key,fallback)->key.equals("Engine.GameTime")||key.equals("Engine.RealTime")?t:key.startsWith("Engine.SourceWorldOrigin.")?0:fallback);
                for(int i=0;i<lights.size();i++)e.getLightManager().setIntensity(e.getLightManager().getInstance(lights.get(i)),envelopes.get(i).sample(t));
                backend.beginFrame(context);try{component.dispatch(request);}finally{backend.endFrame();}
                if(f==0){
                    SolumVfxStageExecution.Instance[] active=stages(component);JSONArray flags=new JSONArray();RenderableManager rm=e.getRenderableManager();
                    for(int i=0;i<active.length;i++){
                        // A billboard is not a volume: never cast its rectangle.
                        boolean mesh="opaque".equals(entries.getJSONObject(i).getString("blend"));int instance=rm.getInstance(active[i].entity);need(instance!=0,"SHADOW_RENDERABLE_MISSING");rm.setCastShadows(instance,mesh);rm.setReceiveShadows(instance,mesh);
                        flags.put(new JSONObject().put("layer",ids[i]).put("cast",rm.isShadowCaster(instance)).put("receive",rm.isShadowReceiver(instance)));
                    }
                    receipt.put("shadow_bindings",flags).put("point_shadow_map_size",512).put("billboard_volume","SOURCE_FLIPBOOK_NOT_VOLUMETRIC_SCATTERING");
                    if(fixedOrder!=null){
                        HashSet<String> ordered=new HashSet<>();int transparent=0;
                        for(int i=0;i<active.length;i++)if(!"opaque".equals(entries.getJSONObject(i).getString("blend")))transparent++;
                        need(fixedOrder.length()==transparent,"TRANSPARENT_ORDER_CLOSURE");
                        for(int rank=0;rank<fixedOrder.length();rank++){
                            String id=fixedOrder.getString(rank);need(ordered.add(id),"TRANSPARENT_ORDER_DUPLICATE");int index=-1;for(int i=0;i<ids.length;i++)if(ids[i].equals(id))index=i;
                            need(index>=0&&!"opaque".equals(entries.getJSONObject(index).getString("blend")),"TRANSPARENT_ORDER_UNKNOWN_LAYER");int instance=rm.getInstance(active[index].entity);rm.setGlobalBlendOrderEnabledAt(instance,0,true);rm.setBlendOrderAt(instance,0,rank);
                            need(rm.isGlobalBlendOrderEnabledAt(instance,0)&&rm.getBlendOrderAt(instance,0)==rank,"TRANSPARENT_ORDER_NOT_BOUND");
                        }
                        receipt.put("source_far_to_near_order",fixedOrder).put("sort_profile","COLD_PROVEN_FIXED_ORDER_FOR_117_SOURCE_CAMERA_SAMPLES_NO_PARTICLE_PLAYBACK");
                    }
                }
                byte[] image=frame(e,renderer,view,swap,handler,pixels);save(out.resolve(String.format(Locale.ROOT,"frame_%03d.png",f)),image);
                if(f==3||f==18||f==60){
                    SolumVfxStageExecution.Instance[] activeStages=stages(component);
                    try{
                        for(SolumVfxStageExecution.Instance stage:activeStages)stage.setVisible(false);
                        byte[] base=frame(e,renderer,view,swap,handler,pixels);if(f==60){floorBaseline=base;save(out.resolve("floor_only.png"),base);}
                        if(f==3||f==18){
                            for(int light:lights)e.getLightManager().setIntensity(e.getLightManager().getInstance(light),0);
                            byte[] unlitFloor=frame(e,renderer,view,swap,handler,pixels);int changed=0,max=0;
                            for(int at=0;at<base.length;at+=4){int d=0;for(int c=0;c<3;c++)d=Math.max(d,Math.abs((base[at+c]&255)-(unlitFloor[at+c]&255)));if(d>1)changed++;max=Math.max(max,d);}
                            save(out.resolve("flash_floor_on_"+f+".png"),base);save(out.resolve("flash_floor_off_"+f+".png"),unlitFloor);
                            JSONObject evidence=new JSONObject().put("time_seconds",t).put("pixels_above_1",changed).put("maximum_difference",max).put("verdict",changed>0?"VISIBLE_LIGHT_RESPONSE":"UNAVAILABLE_BELOW_DISPLAY_THRESHOLD");flashSamples.put(evidence);receipt.put("environment_flash_evidence",evidence).put("environment_flash_samples",flashSamples);
                            for(int i=0;i<lights.size();i++)e.getLightManager().setIntensity(e.getLightManager().getInstance(lights.get(i)),envelopes.get(i).sample(t));
                        }
                        for(int i=0;i<6;i++)if(f==18&&i<2||f==60&&i>=2){
                            activeStages[i].setVisible(true);byte[] layerImage=frame(e,renderer,view,swap,handler,pixels);int changed=0,max=0;for(int at=0;at<base.length;at+=4){int d=0;for(int c=0;c<3;c++)d=Math.max(d,Math.abs((layerImage[at+c]&255)-(base[at+c]&255)));max=Math.max(max,d);if(d>1)changed++;}
                            save(out.resolve("isolated_"+ids[i]+".png"),layerImage);isolated.put(new JSONObject().put("layer",ids[i]).put("time_seconds",t).put("pixels_above_1",changed).put("maximum_channel_difference",max).put("native_ready",activeStages[i].readiness()).put("verdict",changed>0?"VISIBLE_SIGNAL":"UNAVAILABLE_BELOW_DISPLAY_THRESHOLD"));activeStages[i].setVisible(false);
                        }
                    }finally{for(SolumVfxStageExecution.Instance stage:activeStages)stage.setVisible(true);}
                    if(f==18){
                        RenderableManager rm=e.getRenderableManager();
                        for(SolumVfxStageExecution.Instance stage:activeStages)rm.setCastShadows(rm.getInstance(stage.entity),false);
                        byte[] noShadows;
                        try{noShadows=frame(e,renderer,view,swap,handler,pixels);}finally{
                            for(int i=0;i<activeStages.length;i++)rm.setCastShadows(rm.getInstance(activeStages[i].entity),"opaque".equals(entries.getJSONObject(i).getString("blend")));
                        }
                        int changed=0,max=0;for(int at=0;at<image.length;at+=4){int d=0;for(int c=0;c<3;c++)d=Math.max(d,Math.abs((image[at+c]&255)-(noShadows[at+c]&255)));if(d>1)changed++;max=Math.max(max,d);}
                        save(out.resolve("shadow_off.png"),noShadows);receipt.put("shadow_image_evidence",new JSONObject().put("time_seconds",t).put("pixels_above_1",changed).put("maximum_difference",max).put("verdict",changed>0?"VISIBLE_SHADOW_RESPONSE":"UNAVAILABLE_BELOW_DISPLAY_THRESHOLD"));
                    }
                }
                receipt.put("frame",f).put("time_seconds",t).put("backendActual",e.getBackend().name()).put("source_layers_submitted",6).put("scene_meshes",grid?1:n-6).put("scene_profile",grid?"EXISTING_GRAPHITE_REVIEW_FLOOR_USER_REQUESTED":"BLENDER_BACKDROP").put("isolated_layers",isolated).put("missing",missing);Files.write(out.resolve("native.json"),receipt.toString(2).getBytes(StandardCharsets.UTF_8));
            }
            component.close();component=null;backend.release();backend=null;byte[] released=frame(e,renderer,view,swap,handler,pixels);save(out.resolve("after_release.png"),released);receipt.put("release_exact_floor",floorBaseline!=null&&Arrays.equals(floorBaseline,released));
            receipt.put("status","SOURCE_RECIPE_NATIVE_GPU_CAPTURE_PARTIAL_LIGHTING_PARITY").put("frames",117).put("authoring_published",true).put("release_completed",true).put("tone_mapping","FILAMENT_AGX_"+agxLook+"_BLENDER_LOOK_NOT_YET_CERTIFIED").put("light_units","SOURCE_WATTS_683_LUMENS_WITH_RECIPROCAL_CAMERA_AND_WORLD_SH_UNITS_SPECTRAL_MAPPING_UNASSESSED");Files.write(out.resolve("native.json"),receipt.toString(2).getBytes(StandardCharsets.UTF_8));
        }catch(Throwable failure){receipt.put("status","FAILED").put("reason",failure.toString());Files.write(out.resolve("native.json"),receipt.toString(2).getBytes(StandardCharsets.UTF_8));throw failure;}
        finally{if(component!=null)component.close();if(backend!=null)backend.release();if(reviewStage!=null)reviewStage.close();if(e!=null){if(grading!=null)e.destroyColorGrading(grading);tone=null;e.flushAndWait();e.destroy();}if(scope!=null)scope.close();thread.quitSafely();}
    }
}
