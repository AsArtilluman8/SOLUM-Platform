package com.solum.engine.vfx;

import android.content.res.AssetManager;
import android.graphics.Bitmap;
import android.os.Handler;
import android.os.HandlerThread;
import com.google.android.filament.*;
import java.nio.*;
import java.nio.file.*;
import java.nio.charset.StandardCharsets;
import java.util.*;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.TimeUnit;
import org.json.*;

/** Authored three-component effect,ordinary production Scene/ComponentTree.
 * Reuses the earlier fixture's coarse controller publisher ONLY;particle math
 * remains the accepted native SOURCE kernels. This is not UE visual parity. */
public final class SolumVfxB3Benchmark {
    static final int SIZE=512;
    private static final ByteBuffer READBACK=ByteBuffer.allocateDirect(SIZE*SIZE*4);
    private static final int[] PNG_PIXELS=new int[SIZE*SIZE];
    static void need(boolean ok,String why){if(!ok)throw new AssertionError(why);}
    static byte[] read(Path root,JSONObject files,String name)throws Exception {
        byte[] b=Files.readAllBytes(root.resolve(name));need(SolumVfxProjectResources.sha256(b).equals(files.getString(name)),"FIXTURE_HASH:"+name);return b;
    }
    static byte[] frame(Engine e,Renderer r,View v,SwapChain s,Handler h)throws Exception {
        need(r.beginFrame(s,System.nanoTime()),"FRAME_NOT_ADMITTED");ByteBuffer b=READBACK;b.clear();CountDownLatch ready=new CountDownLatch(1);
        r.render(v);r.readPixels(0,0,SIZE,SIZE,new Texture.PixelBufferDescriptor(b,Texture.Format.RGBA,Texture.Type.UBYTE,1,0,0,0,h,ready::countDown));
        r.endFrame();e.flushAndWait();need(ready.await(10,TimeUnit.SECONDS),"READBACK_TIMEOUT");b.rewind();byte[] raw=new byte[b.remaining()];b.get(raw);return raw;
    }
    static void save(Path p,byte[] b)throws Exception {
        int[] rgb=PNG_PIXELS;for(int y=0;y<SIZE;y++)for(int x=0;x<SIZE;x++) {
            int at=(y*SIZE+x)*4;rgb[(SIZE-1-y)*SIZE+x]=0xff000000|((b[at]&255)<<16)|((b[at+1]&255)<<8)|(b[at+2]&255);
        }
        Bitmap bitmap=Bitmap.createBitmap(rgb,SIZE,SIZE,Bitmap.Config.ARGB_8888);
        try(java.io.OutputStream out=Files.newOutputStream(p)){need(bitmap.compress(Bitmap.CompressFormat.PNG,100,out),"PNG_ENCODE");}finally{bitmap.recycle();}
    }
    static int visible(byte[] a,byte[] b){int n=0;for(int i=0;i<a.length;i+=4){int d=0;for(int c=0;c<3;c++)d=Math.max(d,Math.abs((a[i+c]&255)-(b[i+c]&255)));if(d>16)n++;}return n;}
    public static void main(String[] args)throws Exception {
        Path root=Paths.get(args[0]),out=Paths.get(args[1]);Files.createDirectories(out);
        JSONObject m=new JSONObject(new String(Files.readAllBytes(root.resolve("manifest.json")),StandardCharsets.UTF_8)),files=m.getJSONObject("files");
        JSONObject receipt=new JSONObject().put("OWNER","SOLUM_B3_LAYERED_BENCHMARK").put("status","RUNNING").put("AAA",false).put("java_particle_mirror",false);
        Engine engine=null;SolumFilamentVfxBackend backend=null;AutoCloseable scope=null;HandlerThread thread=new HandlerThread("B3Readback");
        SolumVfxRuntime.BoundOwnerExecution[] execution=new SolumVfxRuntime.BoundOwnerExecution[3];
        try {
            // Explicit small fixture controller is reused,not another runtime.
            Class<?> inputType=Class.forName("com.solum.engine.vfx.SolumVfxB1AppProof$Inputs");
            java.lang.reflect.Constructor<?> inputConstructor=inputType.getDeclaredConstructor(int.class,String.class,String.class,SolumFilamentVfxComponentTree.SourceComponent.class);inputConstructor.setAccessible(true);
            java.lang.reflect.Method step=inputType.getDeclaredMethod("step",long.class,int.class,int.class,int.class,float.class);step.setAccessible(true);
            java.lang.reflect.Method plan=SolumVfxB1AppProof.class.getDeclaredMethod("componentPlan",String.class,String.class);plan.setAccessible(true);
            JSONArray layers=m.getJSONArray("layers");need(layers.length()==3,"THREE_LAYERS_REQUIRED");
            SolumVfxResourceCatalog.Resource[] meshes=new SolumVfxResourceCatalog.Resource[3],matA=new SolumVfxResourceCatalog.Resource[3],matB=new SolumVfxResourceCatalog.Resource[3];
            ArrayList<SolumVfxResourceCatalog.Resource> resources=new ArrayList<>();
            SolumVfxBirthProgram[] births=new SolumVfxBirthProgram[3],updates=new SolumVfxBirthProgram[3];
            SolumVfxSourceGpuProgramme.Artifact[] artifacts=new SolumVfxSourceGpuProgramme.Artifact[3];
            for(int i=0;i<3;i++) {
                JSONObject layer=layers.getJSONObject(i);String name=layer.getString("name");Path d=root.resolve(name);
                JSONObject selected=new JSONObject(new String(read(root,files,name+"/selected_source.json"),StandardCharsets.UTF_8)),row=selected.getJSONObject("row"),source=selected.getJSONObject("source");
                births[i]=SolumVfxImportedSemanticAdapter.sourceSpawnResidual(row.getJSONObject("spawn"),source,layer.getString("pair"));updates[i]=SolumVfxImportedSemanticAdapter.sourceUpdateResidual(row.getJSONObject("update"),source,layer.getString("pair"));
                SolumVfxStageProgramme projection=SolumVfxStageProgramme.decode(SolumVfxNativeStageCompiler.compile(new String(read(root,files,name+"/projection.json"),StandardCharsets.UTF_8),32));
                meshes[i]=SolumVfxProjectResources.mesh(d,"mesh.bin","b3.mesh."+i,32,48,SolumVfxResourceCatalog.MeshCoordinateBasis.SOLUM_Y_UP);resources.add(meshes[i]);
                SolumVfxResourceCatalog.Resource texture=SolumVfxProjectResources.texture(d,"texture.png","b3.texture",SolumVfxResourceCatalog.MaterialPath.EMISSIVE_ADDITIVE,SolumVfxResourceCatalog.ColorSpace.LINEAR_DATA,SolumVfxResourceCatalog.AlphaSemantic.STRAIGHT_OPACITY,SolumVfxResourceCatalog.Wrap.CLAMP);
                need(texture.id.equals(layer.getString("texture_id")),"TEXTURE_ID");resources.add(texture);
                matA[i]=SolumVfxMaterialProgram.prepare(d,"material_a/program.svfxmat","b3a"+i);matB[i]=SolumVfxMaterialProgram.prepare(d,"material_b/program.svfxmat","b3b"+i);resources.add(matA[i]);resources.add(matB[i]);
                JSONArray fields=layer.getJSONArray("field_layout");String[] names=new String[fields.length()];int[] kinds=new int[fields.length()],widths=new int[fields.length()];
                for(int f=0;f<fields.length();f++){JSONObject entry=fields.getJSONObject(f);int at=entry.getInt("offset_vec4");names[at]=entry.getString("name");widths[at]=entry.getInt("width");String k=entry.getString("kind");kinds[at]=k.equals("float")?0:k.equals("int")?1:2;}
                artifacts[i]=new SolumVfxSourceGpuProgramme.Artifact(layer.getString("source_revision"),births[i].sourceIdentity,updates[i].sourceIdentity,SolumVfxSourceGpuProgramme.bodySha256(births[i]),SolumVfxSourceGpuProgramme.bodySha256(updates[i]),read(root,files,name+"/spawn.spv"),read(root,files,name+"/update.spv"),read(root,files,name+"/compact.spv"),new byte[8*fields.length()*16],8,names,kinds,widths,4,6,projection,meshes[i],SolumVfxSystem.RendererType.SPRITE);
            }
            scope=SolumVfxProjectResources.activate(resources.toArray(new SolumVfxResourceCatalog.Resource[0]));
            AssetManager assets=AssetManager.class.getDeclaredConstructor().newInstance();AssetManager.class.getMethod("addAssetPath",String.class).invoke(assets,args[2]);
            Filament.init();com.google.android.filament.SolumVfxDiagnosticPanic.install(out.resolve("panic.json").toString());
            engine=Engine.create(Engine.Backend.VULKAN);receipt.put("backendActual",engine.getBackend().name());Scene scene=engine.createScene();Renderer renderer=engine.createRenderer();
            Renderer.ClearOptions clear=new Renderer.ClearOptions();clear.clear=true;clear.clearColor=new float[]{.002f,.003f,.006f,1};renderer.setClearOptions(clear);
            int cameraId=EntityManager.get().create();Camera camera=engine.createCamera(cameraId);camera.setProjection(Camera.Projection.ORTHO,-4,4,-4,4,.1,100);camera.lookAt(0,0,10,0,0,0,0,1,0);camera.setExposure(1f);
            View view=engine.createView();view.setScene(scene);view.setCamera(camera);view.setViewport(new Viewport(0,0,SIZE,SIZE));view.setDithering(View.Dithering.NONE);view.setSampleCount(1);view.setPostProcessingEnabled(true);
            View.BloomOptions bloom=new View.BloomOptions();bloom.enabled=true;bloom.strength=.16f;bloom.resolution=256;view.setBloomOptions(bloom);
            SwapChain swap=engine.createSwapChain(SIZE,SIZE,SwapChainFlags.CONFIG_READABLE);thread.start();Handler handler=new Handler(thread.getLooper());
            frame(engine,renderer,view,swap,handler);byte[] background=frame(engine,renderer,view,swap,handler);
            backend=new SolumFilamentVfxBackend(assets,engine,scene);
            SolumFilamentVfxBackend.HeroComponentResources[] components=new SolumFilamentVfxBackend.HeroComponentResources[3];
            SolumFilamentVfxComponentTree.SourceComponent[] sources=new SolumFilamentVfxComponentTree.SourceComponent[3];Object[] inputs=new Object[3];
            SolumVfxHeroRequest[] requests=new SolumVfxHeroRequest[3];SolumVfxRecipe[] recipes=new SolumVfxRecipe[3];SolumVfxRecipeCompiler[] compilers=new SolumVfxRecipeCompiler[3];
            SolumVfxSystem.Layer[] authored=new SolumVfxSystem.Layer[3];boolean[] spawned=new boolean[3];int[] peaks=new int[3];String[] deltaIds=new String[3];
            for(int i=0;i<3;i++) {
                String pair=layers.getJSONObject(i).getString("pair"),asset=pair.substring(0,pair.lastIndexOf('.')),id=asset.replaceAll("[^A-Za-z0-9_.-]","_");
                SolumVfxSystem.MaterialDefinition material=SolumVfxRecipe.heroProjectile().system.layers[0].material.withAuthoredProgram(matA[i].id,SolumVfxSystem.BlendMode.ADDITIVE);
                authored[i]=new SolumVfxSystem.Layer(id+"."+i,1,true,births[i].localSpace?SolumVfxSystem.Space.ENTITY:SolumVfxSystem.Space.WORLD,SolumVfxSystem.SpawnShape.POINT,SolumVfxSystem.RendererType.SPRITE,SolumVfxSystem.SurfaceFilter.ANY,8,SolumVfxParameterSource.constant(1),SolumVfxParameterSource.constant(0),SolumVfxParameterSource.constant(1),material,new SolumVfxSystem.Module[]{SolumVfxSystem.Module.scalar("burst",SolumVfxSystem.ModuleType.INSTANT_BURST,SolumVfxParameterSource.constant(1)),SolumVfxSystem.Module.scalar("clock",SolumVfxSystem.ModuleType.PARTICLE_STATE_CLOCK,SolumVfxParameterSource.constant(1))},new SolumVfxSystem.EventBinding[0],meshes[i].id,SolumVfxResourceCatalog.defaultMaskId(material.textureId)).withBirthProgram(births[i]).withSourceUpdateProgram(updates[i]);
                recipes[i]=SolumVfxRecipe.fromSourceSystem(asset,births[i].sourceSha256,"5.1.1-23901901 ++UE5+Release-5.1",1,new SolumVfxSystem(id,1,new SolumVfxSystem.Layer[]{authored[i]},"b3.authored.impact"));
                compilers[i]=new SolumVfxRecipeCompiler(SolumVfxNativeStageCompiler.compilerOrNull(),SolumVfxSourceGpuProgramme.cachedCompiler(artifacts[i]));
                SolumVfxRecipeCompiler.Result compiled=compilers[i].compile(recipes[i]);need(compiled.accepted(),"COMPILE:"+compiled.reason);
                float[] identity={1,0,0,0,0,1,0,0,0,0,1,0,0,0,0,1};SolumFilamentVfxComponentTree tree=backend.createImportedComponentTree("b3_"+i,(JSONObject)plan.invoke(null,asset,births[i].sourceSha256),identity);
                sources[i]=tree.member("11111111111111111111111111111111","Niagara","/Script/Niagara.NiagaraComponent");
                inputs[i]=inputConstructor.newInstance(sources[i].nativeEntity(),pair,births[i].sourceSha256,sources[i]);
                components[i]=backend.createHeroComponent(compiled.compiled,null,(SolumVfxBirthProgram.ContextProvider)inputs[i]);
                execution[i]=new SolumVfxRuntime.BoundOwnerExecution(new SolumVfxRuntime.OwnerExecutionInput[0],new SolumVfxRuntime.OwnerExecutionRoute[0],new SolumVfxRuntime.OwnerExecutionPort(){public boolean accepts(String a,String b,String c){return false;}public void execute(String a,String b,String c,SolumVfxRuntime.BoundOwnerExecution e){throw new AssertionError("UNREQUESTED_EXEC");}});
                sources[i].bindParticleController(backend,components[i],execution[i]);sources[i].activate(true);deltaIds[i]=sources[i].sourceDeltaInputId();
                requests[i]=new SolumVfxHeroRequest(compiled.compiled,true,1,"world",0,0,0,0,0,-1,null,0,SolumVfxSpaceBindings.legacy("b3.owner"+i,1,0,0,0));
            }
            JSONArray trace=new JSONArray();int maxPixels=0;boolean parameterEdit=false;
            for(int f=0;f<48;f++) {
                final float delta=1f/24;final long frameId=f+1;
                for(int i=0;i<3;i++) {JSONObject row=layers.getJSONObject(i);int count=!spawned[i]&&f>=Math.round(row.getDouble("delay")*24)?row.getInt("burst"):0;if(count>0)spawned[i]=true;step.invoke(inputs[i],frameId,100+f,count,0,delta);}
                SolumVfxFrameContext context=new SolumVfxFrameContext(frameId,delta,true,null,0,0,10,0,0,-1,0,1,0,0,0,0,(key,fallback)->key.equals(deltaIds[0])||key.equals(deltaIds[1])||key.equals(deltaIds[2])?delta:fallback);
                backend.beginFrame(context);try{for(int i=0;i<3;i++)components[i].dispatch(requests[i]);}finally{backend.endFrame();}
                byte[] image=frame(engine,renderer,view,swap,handler);save(out.resolve(String.format(java.util.Locale.ROOT,"frame_%03d.png",f)),image);maxPixels=Math.max(maxPixels,visible(image,background));
                JSONArray counts=new JSONArray();for(int i=0;i<3;i++){int count=components[i].sourceGpuPublishedParticles(0);peaks[i]=Math.max(peaks[i],count);counts.put(count);}trace.put(new JSONObject().put("frame",f).put("native_published",counts));
                receipt.put("phase","FRAME_"+f).put("trace",trace).put("native_layer_peaks",new JSONArray(peaks));
                Files.write(out.resolve("native.json"),receipt.toString(2).getBytes(StandardCharsets.UTF_8));
                if(f==5) {
                    // Independent layer image proof,without advancing/resetting
                    // any producer. Observer-only Scene visibility restoration.
                    SolumVfxStageExecution.Instance[] stages=new SolumVfxStageExecution.Instance[3];
                    for(int j=0;j<3;j++) {
                        java.lang.reflect.Field p=components[j].getClass().getDeclaredField("presenter");p.setAccessible(true);Object presenter=p.get(components[j]);
                        java.lang.reflect.Field st=presenter.getClass().getDeclaredField("constructionStages");st.setAccessible(true);stages[j]=((SolumVfxStageExecution.Instance[])st.get(presenter))[0];
                    }
                    JSONArray isolated=new JSONArray();
                    try {
                        for(int j=0;j<3;j++) {
                            for(int k=0;k<3;k++)stages[k].setVisible(j==k);
                            byte[] isolatedImage=frame(engine,renderer,view,swap,handler);int pixels=visible(isolatedImage,background);
                            save(out.resolve("layer_"+layers.getJSONObject(j).getString("name")+".png"),isolatedImage);
                            isolated.put(pixels);need(pixels>10,"LAYER_NOT_VISUALLY_PRESENT:"+j);
                        }
                    }finally{for(SolumVfxStageExecution.Instance st:stages)st.setVisible(true);}
                    receipt.put("isolated_layer_visible_pixels",isolated);
                    SolumVfxSystem.Layer candidate=authored[0].withMaterialDefinition(authored[0].material.withAuthoredProgram(matB[0].id,SolumVfxSystem.BlendMode.ADDITIVE));
                    SolumVfxRecipe r=SolumVfxRecipe.fromSourceSystem(recipes[0].sourceIdentity.asset,births[0].sourceSha256,recipes[0].sourceIdentity.engineVersion,1,new SolumVfxSystem(recipes[0].system.id,1,new SolumVfxSystem.Layer[]{candidate},recipes[0].system.capabilityId,recipes[0].system.eventChannelId));
                    SolumVfxRecipeCompiler.Result result=compilers[0].compile(r);need(result.accepted(),"PARAMETER_COMPILE");int count=components[0].sourceGpuPublishedParticles(0);
                    components[0].updateAuthoredMaterialParameters(result.compiled);byte[] b=frame(engine,renderer,view,swap,handler);
                    need(visible(b,image)>10,"BENCHMARK_PARAMETER_NO_CHANGE");components[0].updateAuthoredMaterialParameters(requests[0].recipe);
                    need(Arrays.equals(image,frame(engine,renderer,view,swap,handler)),"BENCHMARK_PARAMETER_RESTORE");need(count==components[0].sourceGpuPublishedParticles(0),"PARAMETER_RESET");parameterEdit=true;
                }
            }
            for(int i=0;i<3;i++)need(peaks[i]>0,"LAYER_NEVER_BORN:"+i);need(maxPixels>100,"LAYERED_EFFECT_NOT_VISIBLE");
            for(SolumFilamentVfxComponentTree.SourceComponent s:sources)s.deactivate();
            boolean empty=false;byte[] tail=null;
            for(int drain=0;drain<6&&!empty;drain++) {
                final long id=49+drain;final float dt=drain==0?100:0;
                for(int i=0;i<3;i++)step.invoke(inputs[i],id,200+drain,0,0,dt);
                SolumVfxFrameContext current=new SolumVfxFrameContext(id,dt,true,null,0,0,10,0,0,-1,0,1,0,0,0,0,(key,fallback)->key.equals(deltaIds[0])||key.equals(deltaIds[1])||key.equals(deltaIds[2])?dt:fallback);
                backend.beginFrame(current);try{for(int i=0;i<3;i++)components[i].dispatch(requests[i]);}finally{backend.endFrame();}
                tail=frame(engine,renderer,view,swap,handler);empty=true;for(int i=0;i<3;i++)empty&=components[i].sourceGpuPublishedParticles(0)==0;
            }
            need(empty&&Arrays.equals(tail,background),"INACTIVE_TAIL_OR_OLD_GEOMETRY_REMAINS");save(out.resolve("death.png"),tail);receipt.put("inactive_tail_native_zero",true);
            backend.release();backend=null;byte[] after=frame(engine,renderer,view,swap,handler);need(Arrays.equals(after,background),"RELEASE_LEFT_GEOMETRY");
            scope.close();scope=null;receipt.put("status","THREE_LAYER_BENCHMARK_RUNTIME_PASS_NOT_ARTISTIC_ACCEPTANCE").put("native_layer_peaks",new JSONArray(peaks)).put("trace",trace).put("peak_visible_pixels",maxPixels).put("material_parameter_edit_restore",parameterEdit).put("release_exact_background",true).put("bloom",true).put("frames",48).put("capture_fps",24).put("performance_claim",false).put("composition","three ordinary ComponentTree instances in same Filament Scene;new authored effect,not original Actor parity");
            engine.destroyView(view);engine.destroyRenderer(renderer);engine.destroyScene(scene);engine.destroySwapChain(swap);engine.destroyCameraComponent(cameraId);EntityManager.get().destroy(cameraId);
        }catch(Throwable e){receipt.put("status","INCOMPLETE").put("REASON_CODE",e.getClass().getSimpleName()).put("ACTUAL",String.valueOf(e.getMessage())).put("ACTION_TAKEN","preserve first failure;no visual acceptance");throw e;}
        finally{if(backend!=null)backend.release();for(SolumVfxRuntime.BoundOwnerExecution e:execution)if(e!=null)e.close();if(engine!=null)engine.destroy();if(scope!=null)scope.close();thread.quitSafely();Files.write(out.resolve("native.json"),receipt.toString(2).getBytes(StandardCharsets.UTF_8));}
    }
}
