package com.solum.engine.vfx;

import android.content.res.AssetManager;
import android.os.Handler;
import android.util.Base64;
import com.google.android.filament.*;
import java.io.*;
import java.net.*;
import java.nio.charset.StandardCharsets;
import java.nio.file.*;
import java.security.MessageDigest;
import java.util.*;
import org.json.*;

/** Bounded cold control adapter. Existing backend owns all simulation/rendering.
 * On-demand actual native frames, explicitly NOT continuous playback or a second renderer.
 */
final class SolumVfxStudioControlHost {
    static final int REQUEST_LIMIT=1024*1024,MAX_REQUESTS=256;
    static JSONObject run(AssetManager assets,Engine engine,Renderer renderer,View view,SwapChain swap,
            Handler readback,SolumVfxSceneQuery query,Path projects,Path output,int[] baseline)throws Exception {
        String key=System.getenv("SOLUM_VFX_CONTROL_KEY");require(key!=null&&key.matches("[0-9a-f]{64}"),"CONTROL_CAPABILITY_REQUIRED");
        JSONObject result=new JSONObject().put("status","STARTED").put("scope","ON_DEMAND_NATIVE_FRAMES_NOT_CONTINUOUS_PLAYBACK")
            .put("new_engine_per_request",false).put("step_seconds",.035).put("performance_verdict","NOT_MEASURED");
        LinkedHashMap<String,SolumVfxResourceCatalog.Resource> resources=new LinkedHashMap<>();
        JSONArray entries=new JSONObject(new String(Files.readAllBytes(projects.resolve("examples.json")),"UTF-8")).getJSONArray("examples");
        for(int i=0;i<entries.length();i++) {
            JSONObject row=entries.getJSONObject(i);String id=row.getString("id");
            require(id.matches("[A-Za-z0-9_-]{1,64}"),"CONTROL_PROJECT_ID");Path project=projects.resolve(id);
            if(row.isNull("resource_pack"))continue;String name=row.getString("resource_pack");
            require(!Paths.get(name).isAbsolute()&&project.resolve(name).normalize().startsWith(project),"CONTROL_PACK_PATH");
            for(SolumVfxResourceCatalog.Resource resource:SolumVfxResourceManifest.load(project,project.resolve(name)).resources()) {
                SolumVfxResourceCatalog.Resource old=resources.get(resource.id);
                if(old!=null)require(old.samePayload(resource)&&old.type==resource.type&&old.alphaSemantic==resource.alphaSemantic
                    &&old.materialPath==resource.materialPath&&old.wrap==resource.wrap&&old.byteLength==resource.byteLength
                    &&old.vertexCount==resource.vertexCount&&old.indexCount==resource.indexCount
                    &&old.meshCoordinateBasis==resource.meshCoordinateBasis,"CONTROL_RESOURCE_ID_COLLISION");
                else resources.put(resource.id,resource);
            }
        }
        SolumFilamentVfxBackend backend=new SolumFilamentVfxBackend(assets,engine,view.getScene());
        SolumFilamentVfxBackend.HeroComponentResources current=null;
        SolumVfxCompiledRecipe compiled=null;String acceptedSha=null,activeSession=null;long revision=0;long[] frame={0};
        JSONArray events=new JSONArray();Path receipt=output.resolve("control_receipt.json");
        SolumVfxWarmPreviewProof.PreviewWorldClock previewClock=new SolumVfxWarmPreviewProof.PreviewWorldClock();
        result.put("clock_profile","ISOLATED_FIXED_035S_WORLD_RESET_ON_REPLACE_NOT_GAME_WORLD_TIME");
        SolumVfxNativeStudio nativeUi=null;
        Viewport originalViewport=view.getViewport();double[] originalProjection=view.getCamera().getProjectionMatrix(null);
        float originalNear=view.getCamera().getNear(),originalFar=view.getCamera().getCullingFar();
        if("1".equals(System.getenv("SOLUM_VFX_STUDIO_NATIVE_UI"))) {
            System.loadLibrary("solum-vfx-studio");nativeUi=new SolumVfxNativeStudio(engine);
            result.put("native_ui",true).put("ui_renderer","FILAGUI_SAME_ENGINE_AND_ACCEPTED_FRAME");
            if(System.getenv("SOLUM_VFX_CONTROL_WIDTH")!=null) {
                int w=Integer.parseInt(System.getenv("SOLUM_VFX_CONTROL_WIDTH")),h=Integer.parseInt(System.getenv("SOLUM_VFX_CONTROL_HEIGHT"));
                int bottom=(int)(h*.46),previewHeight=bottom-60;
                view.setViewport(new Viewport(0,h-bottom,w,previewHeight));
                view.getCamera().setProjection(48,(double)w/previewHeight,.1,100,Camera.Fov.VERTICAL);
                result.put("ui_preview_viewport",new JSONArray(new int[]{0,h-bottom,w,previewHeight}));
            }
        }
        try(AutoCloseable scope=resources.isEmpty()?()->{}:SolumVfxProjectResources.activate(
                resources.values().toArray(new SolumVfxResourceCatalog.Resource[0]));
            ServerSocket server=new ServerSocket(0,4,InetAddress.getByName("127.0.0.1"))) {
            server.setSoTimeout(1000);
            Files.write(output.resolve("control_ready.json"),new JSONObject().put("schema","solum.vfx.control-ready/v1")
                .put("port",server.getLocalPort()).put("backend","Filament").toString(2).getBytes("UTF-8"));
            long deadline=System.nanoTime()+240_000_000_000L;int requests=0;boolean stop=false;
            while(!stop&&requests<MAX_REQUESTS) {
                require(System.nanoTime()<deadline,"CONTROL_LIFETIME_240S_EXPIRED");
                Socket client;try{client=server.accept();}catch(SocketTimeoutException idle){continue;}
                try(Socket owned=client) {
                    owned.setSoTimeout(5000);JSONObject reply;boolean replacementStarted=false;
                    try {
                        JSONObject input=new JSONObject(readLine(new BufferedInputStream(owned.getInputStream(),32768)));requests++;
                        require(MessageDigest.isEqual(key.getBytes("UTF-8"),input.getString("key").getBytes("UTF-8")),"CONTROL_CAPABILITY_REJECTED");
                        String action=input.getString("command");
                        String session=input.getString("session");require(session.matches("[0-9a-f]{32}"),"CONTROL_SESSION_ID");
                        if(action.equals("stop")) {require(input.length()==3,"CONTROL_STOP_SCHEMA");stop=true;reply=new JSONObject().put("status","STOPPING");}
                        else if(action.equals("attach")) {
                            require(input.length()==3&&(activeSession==null||session.equals(activeSession)),"CONTROL_OWNER_BUSY_OR_ATTACH_SCHEMA");
                            activeSession=session;reply=new JSONObject().put("status","ATTACHED").put("session",session);
                        } else if(action.equals("detach")) {
                            require(input.length()==3&&session.equals(activeSession),"CONTROL_OWNER_MISMATCH");
                            if(current!=null)current.close();current=null;compiled=null;acceptedSha=null;revision=0;activeSession=null;
                            reply=new JSONObject().put("status","DETACHED");
                        }
                        else {
                            require(session.equals(activeSession),"CONTROL_OWNER_MISMATCH");
                            Object requestedValue=input.get("revision");require(requestedValue instanceof Integer||requestedValue instanceof Long,"CONTROL_REVISION_TYPE");
                            long requested=input.getLong("revision");String sha=input.getString("document_sha256");boolean changed=false;
                            require(requested>0&&requested<=9007199254740991L,"CONTROL_REVISION");
                            if(action.equals("set")) {
                                require(input.length()==6,"CONTROL_SET_SCHEMA");String document=input.getString("document");
                                require(document.getBytes("UTF-8").length<=REQUEST_LIMIT&&hash(document.getBytes("UTF-8")).equals(sha),"CONTROL_DOCUMENT_HASH");
                                require(requested>=revision&&(requested!=revision||sha.equals(acceptedSha)),"CONTROL_STALE_REVISION");
                                if(!sha.equals(acceptedSha)) {
                                    SolumVfxAuthoringApi api=new SolumVfxAuthoringApi();
                                    require(api.loadDocument(document,api.documentRevision()),api.status());
                                    require(api.exportDocument().equals(document),"CONTROL_NONCANONICAL_DOCUMENT");
                                    SolumVfxCompiledRecipe candidateRecipe=api.compiled();
                                    SolumFilamentVfxBackend.HeroComponentResources candidate=backend.createHeroComponent(candidateRecipe);
                                    replacementStarted=true;
                                    if(current!=null)current.close();current=candidate;compiled=candidateRecipe;
                                    acceptedSha=sha;changed=true;previewClock.reset();
                                }
                                revision=requested;
                            } else if(action.equals("ui_snapshot")||action.equals("ui_pointer")||action.equals("ui_status")) {
                                require(nativeUi!=null&&current!=null&&requested==revision&&sha.equals(acceptedSha),"CONTROL_UI_STALE_OR_UNAVAILABLE");
                                require(requested<=16777215,"CONTROL_UI_REVISION_FLOAT_BUDGET");
                                if(action.equals("ui_snapshot")) {
                                    require(input.length()==7||input.length()==8&&input.has("pins"),"CONTROL_UI_SNAPSHOT_SCHEMA");
                                    JSONArray nodes=input.getJSONArray("nodes"),links=input.getJSONArray("links");
                                    require(nodes.length()<=128&&links.length()<=512,"CONTROL_UI_DESCRIPTOR_BUDGET");
                                    String[] ids=new String[nodes.length()],labels=new String[nodes.length()];int[] types=new int[nodes.length()],edges=new int[links.length()];
                                    float[] values=new float[nodes.length()*5];
                                    for(int i=0;i<nodes.length();i++) {
                                        JSONObject n=nodes.getJSONObject(i);require(n.length()==8,"CONTROL_UI_NODE_SCHEMA");
                                        ids[i]=n.getString("id");labels[i]=n.getString("label");types[i]=n.getInt("type");
                                        String[] names={"x","y","value","min","max"};
                                        for(int j=0;j<5;j++)values[i*5+j]=(float)n.getDouble(names[j]);
                                    }
                                    for(int i=0;i<edges.length;i++)edges[i]=links.getInt(i);
                                    if(input.has("pins")) {
                                        JSONArray pins=input.getJSONArray("pins");require(pins.length()<=1024,"CONTROL_UI_PIN_BUDGET");
                                        String[] pinIds=new String[pins.length()],pinLabels=new String[pins.length()];int[] info=new int[pins.length()*4];
                                        for(int i=0;i<pins.length();i++) {
                                            JSONObject p=pins.getJSONObject(i);require(p.length()==6,"CONTROL_UI_PIN_SCHEMA");
                                            pinIds[i]=p.getString("id");pinLabels[i]=p.getString("label");
                                            String[] keys={"node","type","direction","row"};
                                            for(int j=0;j<4;j++)info[i*4+j]=p.getInt(keys[j]);
                                        }
                                        nativeUi.snapshot((int)requested,ids,labels,types,values,edges,pinIds,pinLabels,info);
                                    } else nativeUi.snapshot((int)requested,ids,labels,types,values,edges);
                                } else if(action.equals("ui_status")) {
                                    require(input.length()==7,"CONTROL_UI_STATUS_SCHEMA");
                                    nativeUi.status((int)requested,input.getString("message"),input.getBoolean("rejected"));
                                } else {
                                    require(input.length()==8,"CONTROL_UI_POINTER_SCHEMA");
                                    nativeUi.pointer((float)input.getDouble("x"),(float)input.getDouble("y"),input.getBoolean("down"));
                                }
                            } else {
                                require(input.length()==5&&current!=null&&requested==revision&&sha.equals(acceptedSha),"CONTROL_STALE_OR_MISSING_DOCUMENT");
                                require(action.equals("step")||action.equals("restart"),"CONTROL_ACTION_UNSUPPORTED");
                                if(action.equals("restart")) {
                                    SolumFilamentVfxBackend.HeroComponentResources candidate=backend.createHeroComponent(compiled);
                                    replacementStarted=true;current.close();current=candidate;changed=true;previewClock.reset();
                                }
                            }
                            require(current!=null,"CONTROL_NO_COMPONENT");
                            // A valid replacement is committed. A subsequent native failure
                            // stops this host, not a false promise of GPU-state rollback.
                            replacementStarted=true;
                            SolumVfxWarmPreviewProof.renderWithPreviewWorld(engine,renderer,view,swap,readback,backend,
                                action.equals("set")&&!changed?null:current,compiled,query,frame,
                                action.equals("set")&&changed?5:1,output.resolve("control_frame.png"),nativeUi,previewClock);
                            byte[] image=Files.readAllBytes(output.resolve("control_frame.png"));require(image.length<2*1024*1024,"CONTROL_IMAGE_BUDGET");
                            long[] stages=current.stageExecutionForProof();
                            reply=new JSONObject().put("status","NATIVE_FRAME").put("session",session).put("revision",revision).put("document_sha256",acceptedSha)
                                .put("backend_requested","VULKAN").put("backend_actual",engine.getBackend().name())
                                .put("compiled_artifact_sha256",System.getenv("SOLUM_VFX_CONTROL_BUILD_SHA"))
                                .put("native_library_sha256",System.getenv("SOLUM_VFX_CONTROL_NATIVE_SHA"))
                                .put("preview_profile_sha256",System.getenv("SOLUM_VFX_CONTROL_PROFILE_SHA"))
                                .put("frame",frame[0]-1).put("age_seconds",current.ageForProof()).put("image_sha256",hash(image))
                                .put("image_base64",Base64.encodeToString(image,Base64.NO_WRAP))
                                .put("native_gpu_stage_executed",stages[0]>0&&stages[0]==stages[1]&&stages[2]>0)
                                .put("native_gpu_stages",stages[0]).put("native_gpu_accepted_stages",stages[1])
                                .put("native_gpu_min_accepted_sequence",stages[2])
                                .put("preview_world_time_seconds",previewClock.lastTime)
                                .put("preview_clock_profile","ISOLATED_FIXED_035S_WORLD_RESET_ON_REPLACE_NOT_GAME_WORLD_TIME")
                                .put("native_gpu_evidence_scope","NATIVE_ACCEPTED_DISPATCH_AND_RESOURCE_READINESS_NOT_COMPLETION_FENCE_OR_PARITY");
                            if(nativeUi!=null) {
                                float[] intent=nativeUi.takeAction();JSONArray serialized=new JSONArray();
                                for(float value:intent)serialized.put(value);
                                reply.put("ui_intent",serialized);
                            }
                            JSONObject event=new JSONObject().put("action",action).put("revision",revision).put("document_sha256",acceptedSha)
                                .put("frame",frame[0]-1).put("age_seconds",current.ageForProof()).put("image_sha256",hash(image));
                            events.put(event);if(events.length()>32)events.remove(0);
                            result.put("events",events).put("requests",requests);Files.write(receipt,result.toString(2).getBytes("UTF-8"));
                        }
                    } catch(Exception error) {
                        if(replacementStarted)throw new IllegalStateException("CONTROL_NATIVE_RENDER_FAILURE_STOP_NO_ROLLBACK",error);
                        reply=new JSONObject().put("status","REJECTED").put("OWNER","VFX_STUDIO_NATIVE_CONTROL")
                            .put("REASON_CODE",safe(error)).put("INPUT_STATE","BOUNDED_CONTROL_REQUEST")
                            .put("EXPECTED","VALID_CANONICAL_DOCUMENT_AND_CURRENT_REVISION").put("ACTUAL","REQUEST_REJECTED")
                            .put("ACTION_TAKEN","PRESERVE_PREVIOUS_NATIVE_COMPONENT");
                    }
                    byte[] bytes=(reply.toString()+"\n").getBytes(StandardCharsets.UTF_8);require(bytes.length<=3*1024*1024,"CONTROL_RESPONSE_BUDGET");
                    owned.getOutputStream().write(bytes);owned.getOutputStream().flush();
                }
            }
            if(nativeUi!=null){nativeUi.close();nativeUi=null;}
            view.setViewport(originalViewport);view.getCamera().setCustomProjection(originalProjection,originalNear,originalFar);
            if(current!=null)current.close();backend.release();
            int[] restored=SolumVfxWarmPreviewProof.renderSteps(engine,renderer,view,swap,readback,null,null,null,query,frame,5,output.resolve("CONTROL_RESTORE.png"));
            int difference=SolumVfxWarmPreviewProof.difference(baseline,restored);require(difference==0,"CONTROL_SCENE_RESTORE_FAILED");
            result.put("status","NATIVE_CONTROL_COMPLETE").put("requests",requests).put("events",events).put("components_released",true).put("restore_pixels_gt8",difference);
            return result;
        } catch(Throwable error) {
            result.put("status","FAIL").put("OWNER","VFX_STUDIO_NATIVE_CONTROL").put("REASON_CODE",safe(error))
                .put("INPUT_STATE","ONE_NATIVE_ENGINE").put("EXPECTED","BOUNDED_NATIVE_COMMAND_EXECUTION")
                .put("ACTUAL","CONTROL_HOST_STOPPED").put("ACTION_TAKEN","RELEASE_PRESERVE_RECEIPT");throw error;
        } finally {try{if(nativeUi!=null)nativeUi.close();view.setViewport(originalViewport);
            view.getCamera().setCustomProjection(originalProjection,originalNear,originalFar);backend.release();}
            finally{Files.write(receipt,result.toString(2).getBytes("UTF-8"));}}
    }
    private static String readLine(InputStream stream)throws Exception {
        ByteArrayOutputStream bytes=new ByteArrayOutputStream();int next;
        while((next=stream.read())!=-1&&next!='\n'){require(bytes.size()<REQUEST_LIMIT,"CONTROL_REQUEST_BUDGET");bytes.write(next);}
        require(next=='\n',"CONTROL_INCOMPLETE_REQUEST");return new String(bytes.toByteArray(),StandardCharsets.UTF_8);
    }
    private static String hash(byte[] bytes)throws Exception {StringBuilder out=new StringBuilder();for(byte b:MessageDigest.getInstance("SHA-256").digest(bytes))out.append(String.format(Locale.US,"%02x",b&255));return out.toString();}
    private static void require(boolean ok,String reason){if(!ok)throw new IllegalStateException(reason);}
    private static String safe(Throwable error){String message=error instanceof IllegalStateException?error.getMessage():error.getClass().getSimpleName();return String.valueOf(message).replace('\n','_').replace('\r','_').substring(0,Math.min(192,String.valueOf(message).length()));}
}
