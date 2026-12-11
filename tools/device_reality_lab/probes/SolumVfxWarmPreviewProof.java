package com.solum.engine.vfx;

import android.content.res.AssetManager;
import android.graphics.Bitmap;
import android.os.Handler;
import com.google.android.filament.*;
import java.io.FileOutputStream;
import java.lang.reflect.Field;
import java.nio.ByteBuffer;
import java.nio.file.*;
import java.security.MessageDigest;
import java.util.*;
import java.util.concurrent.*;
import org.json.*;

/** Bounded proof of existing backend component replacement, NOT live Graph UI.
 * The backend owns shared textures; closing a component owns its material/buffer
 * retirement. No production allocation policy or renderer is reimplemented here.
 */
final class SolumVfxWarmPreviewProof {
    static final int SIDE=384,STEPS=5,SOAK=64;

    static JSONObject run(AssetManager assets,Engine engine,Renderer renderer,View view,SwapChain swap,
            Handler readback,SolumVfxSceneQuery query,Path project,Path output,int[] sourcePixels,int[] emptyPixels,
            int steps,float[] origin)throws Exception {
        require(steps>=2&&steps<=120,"WARM_SAMPLE_STEPS");
        SolumVfxAuthoringApi api=new SolumVfxAuthoringApi();
        require(api.loadFromFile(project.resolve("effect.svfx"),api.documentRevision()),api.status());
        SolumFilamentVfxBackend backend=new SolumFilamentVfxBackend(assets,engine,view.getScene());
        SolumFilamentVfxBackend.HeroComponentResources current=null;
        JSONObject result=new JSONObject().put("scope","WARM_NATIVE_MECHANICS_NOT_LIVE_EDITOR")
            .put("status","IN_PROGRESS")
            .put("policy","RESTART_ON_ACCEPTED_EDIT_REPLACE_COMPONENT_KEEP_ENGINE_AND_BACKEND")
            .put("steps_per_snapshot",steps).put("step_seconds",.035).put("soak_iterations",SOAK)
            .put("request_origin",new JSONArray(origin==null?new float[]{0,1.05f,0}:origin))
            .put("backend_owner","EXISTING_SolumFilamentVfxBackend").put("new_engine_per_edit",false)
            .put("new_process_or_javac_per_edit",false).put("performance_verdict","NOT_FPS_BENCHMARK");
        result.put("display_dithering_control","NONE_BOTH_REFERENCE_AND_CANDIDATE_DIAGNOSTIC_ONLY");
        JSONArray updates=new JSONArray();long[] frame={0};double[] timings=new double[4+SOAK];
        int[] red=null,acceptedPixels=null;int textures=-1,maxComponents=0;long maxUpload=0;
        String redDocument=null,greenDocument=null;String layer=api.recipe().system.layers[0].id;
        long nativeBefore=android.os.Debug.getNativeHeapAllocatedSize();
        try {
            for(int update=0;update<4+SOAK;update++) {
                long editStart=System.nanoTime();
                if(update==1) {
                    setColor(api,layer,1,.12f,.03f);redDocument=api.exportDocument();
                } else if(update==2){setColor(api,layer,.08f,1,.2f);greenDocument=api.exportDocument();}
                else if(update==3) {
                    require(api.undo(),api.status());require(redDocument.equals(api.exportDocument()),"WARM_UNDO_DOCUMENT_MISMATCH");
                    require(api.redo()&&greenDocument.equals(api.exportDocument()),"WARM_REDO_DOCUMENT_MISMATCH");
                    require(api.undo()&&redDocument.equals(api.exportDocument()),"WARM_FINAL_UNDO_DOCUMENT_MISMATCH");
                } else if(update>=4)setColor(api,layer,.15f+(update%13)*.05f,.25f,(update%7)*.1f);
                double editMs=(System.nanoTime()-editStart)/1e6;
                SolumVfxCompiledRecipe compiled=api.compiled();
                long started=System.nanoTime();
                // Validate/create candidate before retiring the previously accepted owner.
                SolumFilamentVfxBackend.HeroComponentResources candidate=backend.createHeroComponent(compiled);
                maxComponents=Math.max(maxComponents,collectionSize(backend,"heroComponents"));
                maxUpload=Math.max(maxUpload,longField(backend,"componentUploadBytes"));
                SolumFilamentVfxBackend.HeroComponentResources retired=current;
                if(retired!=null)retired.close();
                current=candidate;
                if(retired!=null) {
                    Field retiredOwner=retired.getClass().getDeclaredField("presenter");retiredOwner.setAccessible(true);
                    require(retainedUploadBytes((SolumFilamentHeroVfxPresenter)retiredOwner.get(retired))==0,"WARM_RETIRED_CPU_BUFFERS_RETAINED");
                    try {retired.supports(compiled);throw new IllegalStateException("WARM_STALE_COMPONENT_ACCEPTED");}
                    catch(IllegalStateException expected) {require(expected.getMessage().contains("vfx_component_released"),"WARM_STALE_COMPONENT_WRONG_REJECT");}
                }
                int[] pixels=render(engine,renderer,view,swap,readback,backend,current,compiled,query,frame,
                    update<4?output.resolve(String.format(Locale.US,"WARM_%02d.png",update)):
                        update==3+SOAK?output.resolve("WARM_ACCEPTED.png"):null,steps,origin);
                if(update==3+SOAK)acceptedPixels=pixels;
                timings[update]=(System.nanoTime()-started)/1e6;
                int count=collectionSize(backend,"sharedTextures");
                if(textures<0)textures=count;require(textures==count,"WARM_TEXTURE_CACHE_GROWTH_FIXED_INPUTS");
                require(collectionSize(backend,"heroComponents")==1,"WARM_COMPONENT_OWNER_LEAK");
                JSONObject row=new JSONObject().put("update",update).put("document_sha256",sha(api.exportDocument()))
                    .put("edit_compile_ms",editMs).put("replace_and_render_ms",timings[update])
                    .put("textures",count).put("components",1).put("upload_bytes",current.uploadBytesForProof())
                    .put("actual_age_seconds",current.ageForProof());
                updates.put(row);
                require(Math.abs(current.ageForProof()-(steps-1)*.035f)<.0001,"WARM_PHASE_CLOCK_MISMATCH");
                if(update==0) {
                    Field owner=current.getClass().getDeclaredField("presenter");owner.setAccessible(true);
                    result.put("component_state",presenterState((SolumFilamentHeroVfxPresenter)owner.get(current)));
                    int parity=difference(sourcePixels,pixels);result.put("source_component_parity_pixels_gt8",parity);
                    require(parity==0,"WARM_BACKEND_COMPONENT_SOURCE_PARITY_FAILED");
                }
                if(update==1)red=pixels;
                if(update==2) {
                    int delta=difference(red,pixels);result.put("color_edit_pixels_gt8",delta);
                    require(delta>40,"WARM_COLOR_EDIT_NOT_RENDERED");
                }
                if(update==3) {
                    int delta=difference(red,pixels);result.put("undo_pixels_gt8",delta);
                    require(delta==0,"WARM_UNDO_RENDER_MISMATCH");
                }
                if(update%8==0)Files.write(output.resolve("warm_progress.json"),new JSONObject()
                    .put("status","IN_PROGRESS").put("update",update).put("total",4+SOAK).toString(2).getBytes("UTF-8"));
            }
            String accepted=api.exportDocument();long revision=api.documentRevision();
            Path saved=output.resolve("warm_accepted.svfx");
            require(api.saveToFile(saved,revision),api.status());
            SolumVfxAuthoringApi reopened=new SolumVfxAuthoringApi();
            require(reopened.loadFromFile(saved,reopened.documentRevision()),reopened.status());
            require(accepted.equals(reopened.exportDocument()),"WARM_REOPEN_DOCUMENT_MISMATCH");
            SolumFilamentVfxBackend.HeroComponentResources restored=backend.createHeroComponent(reopened.compiled());
            current.close();current=restored;
            int[] reopenedPixels=render(engine,renderer,view,swap,readback,backend,current,reopened.compiled(),query,frame,
                output.resolve("WARM_REOPEN.png"),steps,origin);
            int reopenDelta=difference(acceptedPixels,reopenedPixels);
            require(reopenDelta==0,"WARM_REOPEN_RENDER_MISMATCH");
            result.put("reopen_pixels_gt8",reopenDelta).put("saved_document_sha256",sha(accepted))
                .put("redo_undo_document_roundtrip",true);
            require(!api.setLayerMaterial(layer,api.recipe().system.layers[0].material.withMaterialFeatures(
                api.recipe().system.layers[0].material.features.withEmissionMode(null))),"WARM_BAD_CANDIDATE_ACCEPTED");
            require(accepted.equals(api.exportDocument())&&revision==api.documentRevision(),"WARM_REJECT_CHANGED_DOCUMENT");
            result.put("invalid_candidate_kept_document",true);
            current.close();current=null;engine.flushAndWait();
            require(collectionSize(backend,"heroComponents")==0&&longField(backend,"componentUploadBytes")==0,"WARM_COMPONENT_RELEASE_FAILED");
            result.put("updates",updates).put("retired_upload_references_cleared",true).put("texture_count",textures).put("max_concurrent_components",maxComponents)
                .put("max_component_upload_bytes",maxUpload).put("components_after_close",0)
                .put("native_heap_before",nativeBefore).put("native_heap_after",android.os.Debug.getNativeHeapAllocatedSize())
                .put("memory_scope","OWNER_COUNTS_FIXED_RESOURCES_NOT_GENERAL_GPU_LEAK_PROOF");
            double first=timings[0];double[] warm=Arrays.copyOfRange(timings,1,timings.length);Arrays.sort(warm);
            result.put("first_replace_render_ms",first).put("warm_replace_render_p50_ms",warm[warm.length/2])
                .put("warm_replace_render_p95_ms",warm[(int)Math.ceil(warm.length*.95)-1])
                .put("timing_scope","COMPONENT_REPLACEMENT_PLUS_EXPLICIT_SYNC_RENDER_STEPS_CAPTURED_CASES_INCLUDE_READBACK_NOT_FPS");
        } catch(Throwable error) {
            result.put("status","FAIL").put("OWNER","WARM_NATIVE_COMPONENT_PROOF").put("REASON_CODE",String.valueOf(error))
                .put("INPUT_STATE","CANONICAL_SLASH_FIXED_PHASE").put("EXPECTED","PARITY_UNDO_BOUNDED_OWNERS")
                .put("ACTUAL","NOT_PROVEN").put("ACTION_TAKEN","RELEASE_PRESERVE_PARTIAL_DIAGNOSTICS");throw error;
        } finally {
            try {backend.release();}
            finally {Files.write(output.resolve("warm_update_receipt.json"),result.toString(2).getBytes("UTF-8"));}
        }
        require(collectionSize(backend,"sharedTextures")==0,"WARM_TEXTURE_OWNER_NOT_RELEASED");
        int[] restored=render(engine,renderer,view,swap,readback,null,null,null,query,frame,output.resolve("WARM_RESTORE.png"),steps,origin);
        int restore=difference(emptyPixels,restored);require(restore==0,"WARM_SCENE_RESTORE_FAILED");
        result.put("scene_restore_pixels_gt8",restore);
        result.put("textures_after_backend_release",0).put("status","WARM_COMPONENT_REPLACEMENT_PROVEN");
        Files.write(output.resolve("warm_update_receipt.json"),result.toString(2).getBytes("UTF-8"));return result;
    }

    static long retainedUploadBytes(SolumFilamentHeroVfxPresenter presenter)throws Exception {
        long bytes=0;
        for(String name:new String[]{"uploadBytes","indexedUploadBytes","indexedIndexBytes"}) {
            Field field=presenter.getClass().getDeclaredField(name);field.setAccessible(true);
            for(ByteBuffer buffer:(ByteBuffer[])field.get(presenter))if(buffer!=null)bytes+=buffer.capacity();
        }
        return bytes;
    }
    static JSONObject presenterState(SolumFilamentHeroVfxPresenter presenter)throws Exception {
        Field clock=presenter.getClass().getDeclaredField("materialTimeSeconds");clock.setAccessible(true);
        // submitGeometry clears activeIndexedBatch after upload. Inspect the
        // last acquired ring after flushAndWait, not the transient append owner.
        Field nextField=presenter.getClass().getDeclaredField("nextRing");nextField.setAccessible(true);
        Field countField=presenter.getClass().getDeclaredField("uploadRingSize");countField.setAccessible(true);
        int ring=(nextField.getInt(presenter)+countField.getInt(presenter)-1)%countField.getInt(presenter);
        Field batchField=presenter.getClass().getDeclaredField("indexedBatches");batchField.setAccessible(true);
        SolumVfxIndexedMeshBatch batch=((SolumVfxIndexedMeshBatch[])batchField.get(presenter))[ring];
        Field vertices=batch.getClass().getDeclaredField("vertices");vertices.setAccessible(true);
        Field strideField=batch.getClass().getDeclaredField("stride");strideField.setAccessible(true);int stride=strideField.getInt(batch);
        java.nio.FloatBuffer data=((java.nio.FloatBuffer)vertices.get(batch)).duplicate();
        ByteBuffer bytes=ByteBuffer.allocate(batch.vertexCount()*stride*4);
        for(int i=0;i<batch.vertexCount()*stride;i++)bytes.putInt(Float.floatToRawIntBits(data.get(i)));
        byte[] hashed=MessageDigest.getInstance("SHA-256").digest(bytes.array());StringBuilder hash=new StringBuilder();
        for(byte b:hashed)hash.append(String.format(Locale.US,"%02x",b&255));
        JSONArray first=new JSONArray();for(int i=0;i<stride;i++)first.put(data.get(i));
        return new JSONObject().put("age",presenter.componentAge()).put("material_clock",clock.getFloat(presenter))
            .put("vertex_count",batch.vertexCount()).put("index_count",batch.indexCount()).put("stride",stride)
            .put("vertex_upload_sha256",hash.toString()).put("first_vertex",first);
    }

    /** Bounded capture-time inspection of bytes sent to Filament, not a second
     * simulation or stable particle-ID trace. Empty for legacy material paths. */
    static JSONObject authoredParticleClocks(SolumFilamentHeroVfxPresenter presenter)throws Exception {
        Field flags=presenter.getClass().getDeclaredField("authoredParticleClockLayers");flags.setAccessible(true);
        boolean present=false;for(boolean value:(boolean[])flags.get(presenter))present|=value;
        if(!present)return null;
        Field bindings=presenter.getClass().getDeclaredField("compiledLayerBindings");bindings.setAccessible(true);
        int[] admitted=(int[])bindings.get(presenter);boolean[] clocks=(boolean[])flags.get(presenter);
        for(int i=0;i<admitted.length;i++)if(admitted[i]>=0 && !clocks[i])
            // A composition mixes legacy dissolve/softness with clock.zw.
            // Without draw-span ownership these bytes cannot be called ages.
            return new JSONObject().put("scope","MIXED_MATERIAL_STREAM_REQUIRES_SPAN_OWNERSHIP")
                .put("clock_pairs","UNAVAILABLE");
        Field next=presenter.getClass().getDeclaredField("nextRing");next.setAccessible(true);
        Field size=presenter.getClass().getDeclaredField("uploadRingSize");size.setAccessible(true);
        int ring=(next.getInt(presenter)+size.getInt(presenter)-1)%size.getInt(presenter);
        Field upload=presenter.getClass().getDeclaredField("uploadFloats");upload.setAccessible(true);
        java.nio.FloatBuffer quads=((java.nio.FloatBuffer[])upload.get(presenter))[ring].duplicate();
        int count=0;
        for(String name:new String[]{"spriteQuads","ribbonQuads","meshQuads"}) {
            Field f=presenter.getClass().getDeclaredField(name);f.setAccessible(true);count+=f.getInt(presenter);
        }
        Field batches=presenter.getClass().getDeclaredField("indexedBatches");batches.setAccessible(true);
        SolumVfxIndexedMeshBatch mesh=((SolumVfxIndexedMeshBatch[])batches.get(presenter))[ring];
        JSONObject result=new JSONObject().put("scope","UPLOADED_VERTEX_CLOCK_NOT_PARTICLE_ID_OR_GPU_READBACK")
            // meshQuads is also a coverage diagnostic for indexed geometry;
            // it is not proof those vertices exist in the ordinary quad buffer.
            .put("quad",clockPairs(quads,Math.min(Math.min(count*4,64),quads.limit()/17),17));
        if(mesh!=null) {
            Field data=mesh.getClass().getDeclaredField("vertices");data.setAccessible(true);
            Field stride=mesh.getClass().getDeclaredField("stride");stride.setAccessible(true);
            result.put("mesh",clockPairs(((java.nio.FloatBuffer)data.get(mesh)).duplicate(),
                mesh.vertexCount(),stride.getInt(mesh)));
        }
        return result;
    }
    /** Capture-only inspection of actual indexed upload spans. Not stable IDs or GPU readback. */
    static JSONObject authoredDynamicParameters(SolumFilamentHeroVfxPresenter presenter)throws Exception {
        Class<?> type=presenter.getClass();
        Field flags=type.getDeclaredField("authoredDynamicLayers");flags.setAccessible(true);
        boolean[] dynamic=(boolean[])flags.get(presenter);boolean present=false;
        for(boolean value:dynamic)present|=value;
        if(!present)return null;
        Field visible=type.getDeclaredField("visible");visible.setAccessible(true);
        JSONObject result=new JSONObject().put("scope","INDEXED_UPLOAD_DYNAMIC0_NOT_PARTICLE_IDS_OR_GPU_READBACK");
        if(!visible.getBoolean(presenter))return result.put("vectors","UNAVAILABLE_NO_VISIBLE_SUBMISSION");
        Field bindings=type.getDeclaredField("compiledLayerBindings");bindings.setAccessible(true);
        int[] admitted=(int[])bindings.get(presenter);
        Field spanSize=type.getDeclaredField("submittedIndexedSpans");spanSize.setAccessible(true);
        Field spanFirst=type.getDeclaredField("indexedSpanFirst");spanFirst.setAccessible(true);
        Field spanCount=type.getDeclaredField("indexedSpanCount");spanCount.setAccessible(true);
        Field spanBinding=type.getDeclaredField("indexedSpanMaterialBinding");spanBinding.setAccessible(true);
        int[] first=(int[])spanFirst.get(presenter),counts=(int[])spanCount.get(presenter),materials=(int[])spanBinding.get(presenter);
        Field next=type.getDeclaredField("nextRing");next.setAccessible(true);
        Field size=type.getDeclaredField("uploadRingSize");size.setAccessible(true);
        int ring=(next.getInt(presenter)+size.getInt(presenter)-1)%size.getInt(presenter);
        Field batches=type.getDeclaredField("indexedBatches");batches.setAccessible(true);
        SolumVfxIndexedMeshBatch mesh=((SolumVfxIndexedMeshBatch[])batches.get(presenter))[ring];
        Field dataField=mesh.getClass().getDeclaredField("vertices");dataField.setAccessible(true);
        Field indicesField=mesh.getClass().getDeclaredField("intIndices");indicesField.setAccessible(true);
        Field strideField=mesh.getClass().getDeclaredField("stride");strideField.setAccessible(true);
        int stride=strideField.getInt(mesh);
        require(stride==25,"AUTHORED_DYNAMIC_CAPTURE_LAYOUT");
        java.nio.FloatBuffer data=((java.nio.FloatBuffer)dataField.get(mesh)).duplicate();
        java.nio.IntBuffer indices=((java.nio.IntBuffer)indicesField.get(mesh)).duplicate();
        JSONArray spans=new JSONArray();
        for(int span=0;span<spanSize.getInt(presenter);span++) {
            boolean selected=false;
            for(int i=0;i<admitted.length;i++)selected|=dynamic[i] && admitted[i]==materials[span];
            if(!selected || counts[span]<=0)continue;
            JSONArray vectors=new JSONArray();java.util.HashSet<String> seen=new java.util.HashSet<>();
            int samples=Math.min(64,counts[span]);
            for(int i=0;i<samples;i++) {
                int offset=first[span]+(samples==1?0:(int)((long)i*(counts[span]-1)/(samples-1)));
                require(offset>=0 && offset<mesh.indexCount(),"AUTHORED_DYNAMIC_CAPTURE_INDEX");
                int vertex=indices.get(offset);require(vertex>=0 && vertex<mesh.vertexCount(),"AUTHORED_DYNAMIC_CAPTURE_VERTEX");
                JSONArray row=new JSONArray();String key="";
                for(int channel=0;channel<4;channel++) {
                    float value=data.get(vertex*stride+21+channel);
                    require(Float.isFinite(value),"AUTHORED_DYNAMIC_CAPTURE_FINITE");
                    row.put(value);key+=Float.floatToRawIntBits(value)+":";
                }
                if(seen.add(key))vectors.put(row);
            }
            spans.put(new JSONObject().put("draw_binding",materials[span]).put("vectors",vectors));
        }
        return result.put("spans",spans);
    }

    private static JSONArray clockPairs(java.nio.FloatBuffer data,int count,int stride)throws Exception {
        JSONArray result=new JSONArray();java.util.HashSet<Long> seen=new java.util.HashSet<>();
        int samples=Math.min(count,64);
        for(int i=0;i<samples;i++) {
            // Spread bounded samples across instances, not only the first
            // mesh's vertices (one arc alone has98vertices).
            int vertex=samples==1?0:(int)((long)i*(count-1)/(samples-1));
            float normalized=data.get(vertex*stride+11),seconds=data.get(vertex*stride+12);
            long key=((long)Float.floatToRawIntBits(normalized)<<32) | (Float.floatToRawIntBits(seconds)&0xffffffffL);
            if(seen.add(key))result.put(new JSONArray().put(normalized).put(seconds));
        }
        return result;
    }

    private static void setColor(SolumVfxAuthoringApi api,String id,float r,float g,float b) {
        SolumVfxSystem.Layer layer=api.recipe().system.layers[0];
        require(api.setLayerMaterial(id,layer.material.withColorSource(SolumVfxColorSource.constant(r,g,b,.9f))),api.status());
    }
    private static int collectionSize(Object owner,String name)throws Exception {
        Field field=owner.getClass().getDeclaredField(name);field.setAccessible(true);return ((Collection<?>)field.get(owner)).size();
    }
    private static long longField(Object owner,String name)throws Exception {
        Field field=owner.getClass().getDeclaredField(name);field.setAccessible(true);return field.getLong(owner);
    }
    private static String sha(String text)throws Exception {
        byte[] bytes=MessageDigest.getInstance("SHA-256").digest(text.getBytes("UTF-8"));StringBuilder result=new StringBuilder();
        for(byte b:bytes)result.append(String.format(Locale.US,"%02x",b&255));return result.toString();
    }
    static int difference(int[] a,int[] b) {
        require(a!=null&&b!=null&&a.length==b.length,"WARM_PIXEL_INPUT");int changed=0;
        for(int i=0;i<a.length;i++)if(Math.abs(((a[i]>>16)&255)-((b[i]>>16)&255))>8
            ||Math.abs(((a[i]>>8)&255)-((b[i]>>8)&255))>8||Math.abs((a[i]&255)-(b[i]&255))>8)changed++;
        return changed;
    }
    private static void require(boolean ok,String reason) {if(!ok)throw new IllegalStateException(reason);}

    private static int[] render(Engine engine,Renderer renderer,View view,SwapChain swap,Handler readback,
            SolumFilamentVfxBackend backend,SolumFilamentVfxBackend.HeroComponentResources component,
            SolumVfxCompiledRecipe recipe,SolumVfxSceneQuery query,long[] frame,Path image,int steps,float[] origin)throws Exception {
        return renderContext(engine,renderer,view,swap,readback,backend,component,recipe,query,frame,steps,image,null,origin);
    }
    static int[] renderSteps(Engine engine,Renderer renderer,View view,SwapChain swap,Handler readback,
            SolumFilamentVfxBackend backend,SolumFilamentVfxBackend.HeroComponentResources component,
            SolumVfxCompiledRecipe recipe,SolumVfxSceneQuery query,long[] frame,int steps,Path image)throws Exception {
        return renderSteps(engine,renderer,view,swap,readback,backend,component,recipe,query,frame,steps,image,null);
    }
    static int[] renderSteps(Engine engine,Renderer renderer,View view,SwapChain swap,Handler readback,
            SolumFilamentVfxBackend backend,SolumFilamentVfxBackend.HeroComponentResources component,
            SolumVfxCompiledRecipe recipe,SolumVfxSceneQuery query,long[] frame,int steps,Path image,
            SolumVfxNativeStudio ui)throws Exception {
        return renderContext(engine,renderer,view,swap,readback,backend,component,recipe,query,frame,steps,image,ui,null);
    }
    private static int[] renderContext(Engine engine,Renderer renderer,View view,SwapChain swap,Handler readback,
            SolumFilamentVfxBackend backend,SolumFilamentVfxBackend.HeroComponentResources component,
            SolumVfxCompiledRecipe recipe,SolumVfxSceneQuery query,long[] frame,int steps,Path image,
            SolumVfxNativeStudio ui,float[] origin)throws Exception {
        return renderContext(engine,renderer,view,swap,readback,backend,component,recipe,query,frame,steps,image,ui,origin,null);
    }
    /** Explicit isolated preview-world clock;not inferred from particle age or
     * installed as a production world's fallback. Other providers stay absent. */
    static final class PreviewWorldClock implements SolumVfxParameterSource.Resolver {
        long tick;float lastTime;
        // One control-host readback allocation,not one native buffer per PNG.
        // The caller waits for the readback callback before the next request.
        private ByteBuffer readbackPixels;
        ByteBuffer readback(int bytes) {
            if(readbackPixels==null||readbackPixels.capacity()!=bytes)readbackPixels=ByteBuffer.allocateDirect(bytes);
            readbackPixels.clear();return readbackPixels;
        }
        void reset(){tick=0;lastTime=0;}
        void advance(){lastTime=tick++*.035f;}
        @Override public float resolve(String key,float fallback) {
            if(SolumVfxFrameContext.SOURCE_GAME_TIME.equals(key)||SolumVfxFrameContext.SOURCE_REAL_TIME.equals(key))return lastTime;
            return fallback;
        }
    }
    static int[] renderWithPreviewWorld(Engine engine,Renderer renderer,View view,SwapChain swap,Handler readback,
            SolumFilamentVfxBackend backend,SolumFilamentVfxBackend.HeroComponentResources component,
            SolumVfxCompiledRecipe recipe,SolumVfxSceneQuery query,long[] frame,int steps,Path image,
            SolumVfxNativeStudio ui,PreviewWorldClock clock)throws Exception {
        float[] origin=null;String encoded=System.getenv("SOLUM_VFX_CONTROL_ORIGIN");
        if(encoded!=null) {
            String[] values=encoded.split(",",-1);require(values.length==3,"CONTROL_ORIGIN_SHAPE");origin=new float[3];
            for(int i=0;i<3;i++){origin[i]=Float.parseFloat(values[i]);require(Float.isFinite(origin[i])&&Math.abs(origin[i])<=10000,"CONTROL_ORIGIN_VALUE");}
        }
        return renderContext(engine,renderer,view,swap,readback,backend,component,recipe,query,frame,steps,image,ui,origin,clock);
    }
    private static int[] renderContext(Engine engine,Renderer renderer,View view,SwapChain swap,Handler readback,
            SolumFilamentVfxBackend backend,SolumFilamentVfxBackend.HeroComponentResources component,
            SolumVfxCompiledRecipe recipe,SolumVfxSceneQuery query,long[] frame,int steps,Path image,
            SolumVfxNativeStudio ui,float[] origin,PreviewWorldClock clock)throws Exception {
        require(steps>=1&&steps<=120,"CONTROL_STEP_BUDGET");
        String rw=System.getenv("SOLUM_VFX_CONTROL_WIDTH"),rh=System.getenv("SOLUM_VFX_CONTROL_HEIGHT");
        int width=rw==null?SIDE:Integer.parseInt(rw),height=rh==null?SIDE:Integer.parseInt(rh);
        require(width>=384&&height>=384&&width<=1280&&height<=1280&&(long)width*height<=1024*1024,"CONTROL_VIEWPORT_BUDGET");
        ByteBuffer pixels=image==null?null:clock==null?ByteBuffer.allocateDirect(width*height*4):clock.readback(width*height*4);
        CountDownLatch done=new CountDownLatch(1);
        float[] position=new float[3],forward=new float[3],up=new float[3];
        view.getCamera().getPosition(position);view.getCamera().getForwardVector(forward);view.getCamera().getUpVector(up);
        float x=origin==null?0:origin[0],y=origin==null?1.05f:origin[1],z=origin==null?0:origin[2];
        for(int step=0;step<steps;step++) {
            if(component!=null) {
                if(clock!=null)clock.advance();
                backend.beginFrame(new SolumVfxFrameContext(frame[0]++,.035f,true,query,
                    position[0],position[1],position[2],forward[0],forward[1],forward[2],
                    up[0],up[1],up[2],0,0,0,clock));
                try {component.dispatch(new SolumVfxHeroRequest(recipe,true,900,"WARM_NATIVE_PROOF",x,y,z,0,-.08f,-1,null));}
                finally {backend.endFrame();}
            }
            require(renderer.beginFrame(swap,System.nanoTime()),"WARM_FRAME_REJECTED");
            try {
                renderer.render(view);
                if(ui!=null)ui.render(renderer,width,height,.035f);
                if(pixels!=null&&step==steps-1)renderer.readPixels(0,0,width,height,new Texture.PixelBufferDescriptor(
                    pixels,Texture.Format.RGBA,Texture.Type.UBYTE,1,0,0,0,readback,done::countDown));
            } finally {renderer.endFrame();}
            engine.flushAndWait();
        }
        if(pixels==null)return null;
        require(done.await(10,TimeUnit.SECONDS),"WARM_READBACK_TIMEOUT");pixels.rewind();int[] argb=new int[width*height];
        for(int i=0;i<argb.length;i++){int r=pixels.get()&255,g=pixels.get()&255,b=pixels.get()&255,a=pixels.get()&255;argb[i]=a<<24|r<<16|g<<8|b;}
        Bitmap bitmap=Bitmap.createBitmap(argb,width,height,Bitmap.Config.ARGB_8888);
        try(FileOutputStream stream=new FileOutputStream(image.toFile())){require(bitmap.compress(Bitmap.CompressFormat.PNG,100,stream),"WARM_PNG_WRITE");}
        finally {bitmap.recycle();}return argb;
    }
}
