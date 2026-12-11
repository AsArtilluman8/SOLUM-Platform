package com.solum.engine.editor;

import android.os.SystemClock;
import com.solum.engine.coliseum.SolumColiseumController;
import java.io.File;
import java.io.FileInputStream;
import java.nio.file.Files;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.util.Arrays;
import java.util.UUID;
import java.util.function.LongSupplier;
import org.json.JSONArray;
import org.json.JSONObject;

/** Cold Android transport adapter for the existing scene owner. Native ProjectManifest
 * and UiProjectStore remain the project semantics/publication owners. No scene JSON
 * serializer, project manager, world mirror, callback-per-frame or raw client paths. */
public final class SolumProjectSceneBridge {
    private static final long TTL_MS = 90000;
    private final File root;
    private final Thread ownerThread = Thread.currentThread();
    private final LongSupplier clock;
    private Pending pending;
    private OpenPending opening;
    /** Renderer capability only. Scene bytes/semantics remain the native document's. */
    public interface EmptyHost {
        boolean resident();
        void activate() throws Exception;
        void restore(boolean previouslyResident) throws Exception;
        default String activeProfile(){return resident()?"empty":"cold";}
        default void activateProfile(String profile)throws Exception{
            if(!"empty".equals(profile))throw new IllegalArgumentException("PROJECT_MAP_HOST_UNSUPPORTED");activate();
        }
        default void restoreProfile(boolean previouslyResident,String profile)throws Exception{restore(previouslyResident);}
    }
    private EmptyPending emptyOpening;
    private String emptyId="",emptyRevision="";
    private String emptyProfile="";
    private static final class EmptyPending {
        final EmptyHost host;final boolean previousResident;final String previousId,previousRevision,key,epoch,hash,applyRequest;
        final String token=UUID.randomUUID().toString();final long deadline;
        final File blob;final String blobHash;
        final String previousHostProfile;
        EmptyPending(EmptyHost host,boolean previousResident,String previousId,String previousRevision,String key,String epoch,String hash,String applyRequest,long deadline,File blob,String blobHash){
            this.host=host;this.previousResident=previousResident;this.previousId=previousId;this.previousRevision=previousRevision;
            this.key=key;this.epoch=epoch;this.hash=hash;this.applyRequest=applyRequest;this.deadline=deadline;
            this.blob=blob;this.blobHash=blobHash;
            previousHostProfile=host.activeProfile();
        }
    }
    public boolean emptyResident(){checkThread();return !emptyId.isEmpty();}
    public String emptyDocumentId(){checkThread();return emptyId;}
    public String emptyRevision(){checkThread();return emptyRevision;}
    public String nativeMapProfile(){checkThread();return emptyProfile;}
    public boolean hasOpenTransaction(){checkThread();return opening!=null||emptyOpening!=null;}
    /** Admit the selected packaged source BEFORE the Activity starts its renderer.
     * This does not reload a scene or acknowledge a project checkpoint. */
    public JSONObject admitBootstrap(SolumColiseumController source,String epoch,JSONObject request)throws Exception{
        checkThread();final String project=key(request.getString("projectKey")),id=requestId(request.getString("requestId"));
        try{
            require(epoch.equals(request.optString("ownerEpoch")),"PROJECT_SCENE_EPOCH_STALE");
            require(opening==null&&emptyOpening==null&&emptyId.isEmpty(),"PROJECT_SCENE_OPEN_BUSY");
            final File dir=existingDirectory(root,project);final String hash=request.getString("manifestSha256");
            require(hash.matches("[0-9a-f]{64}"),"PROJECT_SCENE_MANIFEST_HASH_INVALID");
            final byte[] manifest=read(new File(dir,"project.json"),65536);
            require(digest(manifest).equals(hash),"PROJECT_SCENE_MANIFEST_CHANGED");
            final JSONObject metadata=new JSONObject(new String(manifest,StandardCharsets.UTF_8));
            require("solum.project".equals(metadata.optString("schema"))&&metadata.optInt("schemaVersion")==2
                &&("project:"+project).equals(metadata.optString("projectId")),"PROJECT_SCENE_MANIFEST_IDENTITY");
            final JSONArray resources=metadata.getJSONObject("checkpoint").getJSONArray("resources");require(resources.length()>0&&resources.length()<=128,"PROJECT_SCENE_MANIFEST_BINDING");
            JSONObject scene=null;int count=0;for(int i=0;i<resources.length();++i)if("scene".equals(resources.getJSONObject(i).optString("role"))){scene=resources.getJSONObject(i);++count;}
            require(count==1&&scene!=null&&scene.optString("id").equals(request.optString("sceneId"))&&scene.optString("sha256").equals(request.optString("sceneSha256"))
                &&scene.optLong("bytes",-1)==request.optLong("sceneBytes",-2),"PROJECT_SCENE_MANIFEST_BINDING");
            final String sha=scene.getString("sha256");require(sha.matches("[0-9a-f]{64}"),"PROJECT_SCENE_MANIFEST_BINDING");
            final byte[] bytes=read(new File(existingDirectory(dir,"blobs"),sha+".bin"),1048576);
            require(bytes.length==scene.getLong("bytes")&&digest(bytes).equals(sha),"PROJECT_SCENE_BLOB_CORRUPT");
            final JSONObject data=new JSONObject(new String(bytes,StandardCharsets.UTF_8));
            require(SolumColiseumController.DOCUMENT_SCHEMA.equals(data.optString("schema"))&&data.optInt("version")==SolumColiseumController.DOCUMENT_SCHEMA_VERSION,"PROJECT_BOOTSTRAP_SCENE_PROFILE_UNSUPPORTED");
            final SolumColiseumController.PreparedDocument expected=source==null?null:source.prepareDocument();
            require(expected!=null&&expected.sourceAssetPath.equals(data.optString("sourceAssetPath"))&&expected.sourceAssetSha256.equals(data.optString("sourceAssetSha256")),"PROJECT_BOOTSTRAP_SOURCE_MISMATCH");
            reply=new JSONObject().put("phase","BOOTSTRAP_ADMITTED").put("requestId",id).put("projectKey",project).put("ownerEpoch",epoch).put("manifestSha256",hash).toString();
        }catch(Exception error){reply=new JSONObject().put("phase","OPEN_REJECTED").put("requestId",id).put("projectKey",project)
            .put("ownerEpoch",epoch).put("reasonCode",safeCode(error.getMessage())).toString();}
        return new JSONObject(reply);
    }
    public JSONObject bootstrapReady(SolumColiseumController owner,String epoch,JSONObject request)throws Exception{
        checkThread();final String previous=request.getString("ownerEpoch");
        final JSONObject admitted=admitBootstrap(owner,previous,request);
        if(!"BOOTSTRAP_ADMITTED".equals(admitted.optString("phase")))return admitted;
        final SolumColiseumController.Readback state=owner.readback();
        admitted.put("phase","BOOTSTRAP_READY").put("previousOwnerEpoch",previous).put("ownerEpoch",epoch)
            .put("documentId",state.documentId).put("revision",Long.toString(state.revision));
        reply=admitted.toString();return admitted;
    }
    public void rejectBootstrap(JSONObject request,String code)throws Exception{
        checkThread();reply=new JSONObject().put("phase","OPEN_REJECTED").put("requestId",request.getString("requestId"))
            .put("projectKey",request.getString("projectKey")).put("ownerEpoch",request.getString("ownerEpoch"))
            .put("reasonCode",safeCode(code)).toString();
    }
    public JSONObject emptyOpen(EmptyHost host,String epoch,JSONObject request)throws Exception {
        checkThread();require(epoch.equals(request.optString("ownerEpoch")),"PROJECT_SCENE_EPOCH_STALE");
        final String project=key(request.getString("projectKey")),id=requestId(request.getString("requestId"));
        final String op=request.getString("op");
        if("project.scene.open.apply".equals(op)){
            require(opening==null&&emptyOpening==null&&(pending==null||pending.acknowledged),"PROJECT_SCENE_OPEN_BUSY");
            try{
                final String hash=request.getString("manifestSha256");require(hash.matches("[0-9a-f]{64}"),"PROJECT_SCENE_MANIFEST_HASH_INVALID");
                final File dir=existingDirectory(root,project);final byte[] manifest=read(new File(dir,"project.json"),65536);
                require(digest(manifest).equals(hash),"PROJECT_SCENE_MANIFEST_CHANGED");
                final JSONObject metadata=new JSONObject(new String(manifest,StandardCharsets.UTF_8));
                require("solum.project".equals(metadata.optString("schema"))&&metadata.optInt("schemaVersion")==2
                    &&("project:"+project).equals(metadata.optString("projectId")),"PROJECT_SCENE_MANIFEST_IDENTITY");
                final JSONArray resources=metadata.getJSONObject("checkpoint").getJSONArray("resources");
                require(resources.length()>0&&resources.length()<=128,"PROJECT_SCENE_MANIFEST_BINDING");
                JSONObject scene=null;int count=0;
                for(int i=0;i<resources.length();++i)if("scene".equals(resources.getJSONObject(i).optString("role"))){scene=resources.getJSONObject(i);++count;}
                require(count==1&&scene!=null&&scene.optString("id").equals(request.optString("sceneId"))
                    &&scene.optString("sha256").equals(request.optString("sceneSha256"))&&scene.optLong("bytes",-1)==request.optLong("sceneBytes",-2),"PROJECT_SCENE_MANIFEST_BINDING");
                final String sha=scene.getString("sha256");require(sha.matches("[0-9a-f]{64}"),"PROJECT_SCENE_MANIFEST_BINDING");
                final File source=new File(existingDirectory(dir,"blobs"),sha+".bin");final byte[] bytes=read(source,4096);
                require(bytes.length==scene.getLong("bytes")&&digest(bytes).equals(sha),"PROJECT_SCENE_BLOB_CORRUPT");
                final JSONObject data=new JSONObject(new String(bytes,StandardCharsets.UTF_8));
                // Render admission only; canonical schema validation occurs in C++.
                final String profile=data.optInt("version")==1?"empty":data.optString("mapProfile","");
                require("solum.scene.authoring".equals(data.optString("schema"))&&data.getJSONArray("entities").length()==0
                    &&((data.optInt("version")==1&&"none".equals(data.optString("environment")))
                       ||(data.optInt("version")==2&&"meadow".equals(profile)&&"project".equals(data.optString("environment")))),"PROJECT_EMPTY_RENDER_PROFILE_UNSUPPORTED");
                require(profile.equals(request.optString("sceneProfile","empty")),"PROJECT_MAP_PROFILE_MISMATCH");
                require(data.getString("documentId").equals(request.optString("targetDocumentId"))
                    &&Long.toString(data.getLong("revision")).equals(request.optString("targetRevision")),"PROJECT_EMPTY_IDENTITY_MISMATCH");
                final EmptyPending transaction=new EmptyPending(host,host.resident(),emptyId,emptyRevision,project,epoch,hash,id,clock.getAsLong()+TTL_MS,source,sha);
                emptyOpening=transaction;
                host.activateProfile(profile);
                require(host.resident()&&profile.equals(host.activeProfile()),"PROJECT_MAP_APPLY_NOT_RESIDENT");
                emptyId=data.getString("documentId");emptyRevision=Long.toString(data.getLong("revision"));emptyProfile=profile;
                reply=emptyData(transaction,"OPEN_APPLIED",id).toString();return new JSONObject(reply);
            }catch(Exception error){
                if(emptyOpening!=null){
                    final EmptyPending uncertain=emptyOpening;
                    try{restoreEmpty();}catch(Exception restoreError){reply=emptyData(uncertain,"OPEN_RECOVERY",id).toString();throw restoreError;}
                }
                reply=new JSONObject().put("phase","OPEN_REJECTED").put("requestId",id).put("projectKey",project)
                    .put("ownerEpoch",epoch).put("reasonCode",safeCode(error.getMessage())).toString();return new JSONObject(reply);
            }
        }
        if(emptyOpening==null&&"project.scene.open.confirm".equals(op)){
            final JSONObject last=new JSONObject(reply);
            if("OPEN_CONFIRMED".equals(last.optString("phase"))&&last.optString("token").equals(request.optString("token"))
                &&last.optString("projectKey").equals(project)&&last.optString("ownerEpoch").equals(epoch)
                &&last.optString("manifestSha256").equals(request.optString("manifestSha256"))&&emptyId.equals(last.optString("documentId"))&&host.resident()){
                require(emptyProfile.equals(host.activeProfile()),"PROJECT_MAP_BINDING_CHANGED");
                require(digest(read(new File(existingDirectory(root,project),"project.json"),65536)).equals(last.getString("manifestSha256")),"PROJECT_SCENE_MANIFEST_CHANGED");
                final String sha=last.getString("sceneSha256");require(sha.matches("[0-9a-f]{64}")&&digest(read(new File(existingDirectory(existingDirectory(root,project),"blobs"),sha+".bin"),4096)).equals(sha),"PROJECT_SCENE_BLOB_CORRUPT");
                last.put("requestId",id);reply=last.toString();return last;
            }
        }
        final EmptyPending value=emptyOpening;
        require(value!=null&&value.key.equals(project)&&value.epoch.equals(epoch)&&value.token.equals(request.optString("token")),"PROJECT_SCENE_TOKEN_MISMATCH");
        if("project.scene.open.rollback".equals(op)){
            restoreEmpty();reply=emptyData(value,"OPEN_ROLLED_BACK",id).toString();return new JSONObject(reply);
        }
        require("project.scene.open.confirm".equals(op),"PROJECT_SCENE_OPERATION_UNSUPPORTED");
        require(clock.getAsLong()<=value.deadline,"PROJECT_SCENE_CAPTURE_EXPIRED");
        require(value.hash.equals(request.optString("manifestSha256"))&&digest(read(new File(existingDirectory(root,project),"project.json"),65536)).equals(value.hash),"PROJECT_SCENE_MANIFEST_CHANGED");
        require(host.resident()&&emptyProfile.equals(host.activeProfile()),"PROJECT_MAP_BINDING_CHANGED");
        require(digest(read(value.blob,4096)).equals(value.blobHash),"PROJECT_SCENE_BLOB_CORRUPT");
        reply=emptyData(value,"OPEN_CONFIRMED",id).toString();emptyOpening=null;return new JSONObject(reply);
    }
    private JSONObject emptyData(EmptyPending value,String phase,String request)throws Exception{
        return new JSONObject().put("phase",phase).put("requestId",request).put("applyRequestId",value.applyRequest)
            .put("projectKey",value.key).put("ownerEpoch",value.epoch).put("manifestSha256",value.hash).put("token",value.token)
            .put("documentId",emptyId).put("revision",emptyRevision).put("sceneSha256",value.blobHash);
    }
    private void restoreEmpty()throws Exception {
        final EmptyPending value=emptyOpening;
        value.host.restoreProfile(value.previousResident,value.previousHostProfile);
        emptyId=value.previousId;emptyRevision=value.previousRevision;emptyProfile=value.previousId.isEmpty()?"":value.previousHostProfile;emptyOpening=null;
    }
    private String reply = "{}", reason = "PROJECT_SCENE_IDLE", openOwnerReason="NONE";
    private static final class Pending {
        final SolumColiseumController owner;
        final SolumColiseumController.PreparedDocument snapshot;
        final String key, token, epoch, requestId, resourceId;
        final File blob;
        final long deadline;
        boolean acknowledged;
        Pending(SolumColiseumController owner, SolumColiseumController.PreparedDocument snapshot,
                String key, String epoch, String requestId, File blob, long deadline) throws Exception {
            this.owner=owner; this.snapshot=snapshot; this.key=key; this.epoch=epoch;
            this.requestId=requestId; this.blob=blob; this.deadline=deadline;
            token=UUID.randomUUID().toString(); resourceId="scene:"+digest(snapshot.documentId.getBytes(StandardCharsets.UTF_8));
        }
    }
    private static final class OpenPending {
        final SolumColiseumController owner;
        final SolumColiseumController.AutomationSandbox editor;
        final SolumColiseumController.PreparedDocument previous;
        final String key,epoch,manifestHash,applyRequestId,token=UUID.randomUUID().toString();
        final File rollbackFile,sourceFile;
        final String sourceHash;
        final long deadline;
        SolumColiseumController.PreparedDocument applied;
        SolumColiseumController.AutomationSandbox appliedEditor;
        OpenPending(SolumColiseumController owner,SolumColiseumController.AutomationSandbox editor,
                SolumColiseumController.PreparedDocument previous,String key,String epoch,String manifestHash,File rollbackFile,File sourceFile,String sourceHash,String applyRequestId,long deadline){
            this.owner=owner;this.editor=editor;this.previous=previous;this.key=key;this.epoch=epoch;
            this.manifestHash=manifestHash;this.rollbackFile=rollbackFile;this.sourceFile=sourceFile;this.sourceHash=sourceHash;this.applyRequestId=applyRequestId;this.deadline=deadline;
        }
    }
    public SolumProjectSceneBridge(File trustedRoot) throws Exception {
        this(trustedRoot, SystemClock::uptimeMillis);
    }
    /** Clock injection is a trusted host/test dependency, not client input. */
    public SolumProjectSceneBridge(File trustedRoot, LongSupplier clock) throws Exception {
        if(trustedRoot==null||clock==null||!trustedRoot.isDirectory()||Files.isSymbolicLink(trustedRoot.toPath()))
            throw new IllegalArgumentException("PROJECT_SCENE_ROOT_UNAVAILABLE");
        root=trustedRoot.getCanonicalFile(); this.clock=clock;
    }
    public String snapshotJson() { checkThread(); return reply; }
    public String diagnostic() {
        checkThread();
        return "OWNER=SolumProjectSceneBridge REASON_CODE="+reason
            +" INPUT_STATE=PENDING:"+(pending!=null)+",OPEN:"+(opening!=null)+" EXPECTED=FRESH_SCENE_AND_PUBLISHED_CHECKPOINT"
            +" ACTUAL="+(opening!=null?"OPEN_AWAITING_CONFIRM_OR_ROLLBACK":pending==null?"NO_CAPTURE":pending.acknowledged?"ACKNOWLEDGED":"CAPTURE_UNACKNOWLEDGED")+",OWNER_REASON:"+openOwnerReason
            +" ACTION_TAKEN=KEEP_SCENE_OWNER_AND_LAST_GOOD_PROJECT";
    }
    public void cancel() { checkThread();require(opening==null&&emptyOpening==null,"PROJECT_SCENE_OPEN_CANCEL_CONTEXT_REQUIRED");pending=null;reply="{}";reason="PROJECT_SCENE_CANCELLED"; }
    /** Lifecycle cancellation must identify the CURRENT resident owner, not restore
     * an old scene through a captured detached owner after a scene-epoch switch. */
    public void cancel(SolumColiseumController current,String epoch){
        checkThread();pending=null;
        if(emptyOpening!=null){final EmptyPending value=emptyOpening;
            try{require(value.epoch.equals(epoch),"PROJECT_SCENE_EPOCH_STALE");restoreEmpty();reply=emptyData(value,"OPEN_ROLLED_BACK","lifecycle-cancel").toString();}
            catch(Exception error){reason="PROJECT_SCENE_OPEN_RECOVERY_REQUIRED";openOwnerReason=safeCode(error.getMessage());}return;}
        if(opening==null){reply="{}";reason="PROJECT_SCENE_CANCELLED";return;}
        if(opening.owner!=current||!opening.epoch.equals(epoch)){
            opening=null;reply="{}";reason="PROJECT_SCENE_OPEN_ABANDONED_OWNER_CHANGED";return;
        }
        try{rollbackOpen(current,epoch,new JSONObject().put("projectKey",opening.key).put("token",opening.token)
            .put("ownerEpoch",epoch).put("requestId","lifecycle-cancel"));}
        catch(Exception error){reason="PROJECT_SCENE_OPEN_RECOVERY_REQUIRED";openOwnerReason=safeCode(error.getMessage());}
    }
    public JSONObject cancelRequest(String epoch,JSONObject request)throws Exception{
        checkThread();require(epoch!=null&&epoch.equals(request.optString("ownerEpoch")),"PROJECT_SCENE_EPOCH_STALE");
        if(pending!=null)require(pending.key.equals(key(request.getString("projectKey")))&&pending.token.equals(request.optString("token")),"PROJECT_SCENE_TOKEN_MISMATCH");
        String id=requestId(request.getString("requestId"));cancel();return new JSONObject().put("phase","CANCELLED").put("requestId",id);
    }
    public JSONObject capture(SolumColiseumController owner,String epoch,JSONObject request) throws Exception {
        checkThread();
        require(opening==null,"PROJECT_SCENE_OPEN_BUSY");
        String key=key(request.getString("projectKey")),requestId=requestId(request.getString("requestId"));
        require(owner!=null,"PROJECT_SCENE_OWNER_UNAVAILABLE");
        require(epoch!=null&&epoch.equals(request.optString("ownerEpoch")),"PROJECT_SCENE_EPOCH_STALE");
        SolumColiseumController.Readback state=owner.readback();
        require(state.documentId.equals(request.optString("documentId"))
            &&Long.toString(state.revision).equals(request.optString("revision")),"PROJECT_SCENE_REVISION_STALE");
        // A fresh, validated scene/view scope supersedes the old owner's token;
        // an old-epoch cancel cannot acknowledge or block a new resident scene.
        if(pending!=null&&(pending.owner!=owner||!pending.epoch.equals(epoch)||clock.getAsLong()>pending.deadline))pending=null;
        if(pending!=null&&!pending.acknowledged&&clock.getAsLong()<=pending.deadline)
            require(false,"PROJECT_SCENE_CAPTURE_BUSY");
        SolumColiseumController.PreparedDocument prepared=owner.prepareDocument();
        require(prepared!=null,"PROJECT_SCENE_PREPARE_REJECTED");
        File directory=directory(root,key),blobs=directory(directory,"blobs");
        File blob=new File(blobs,prepared.sha256+".bin");
        require(!Files.isSymbolicLink(blob.toPath()),"PROJECT_SCENE_PATH_LINK_REJECTED");
        if(blob.exists()) require(Arrays.equals(read(blob,1048576),prepared.copyBytes()),"PROJECT_SCENE_BLOB_CORRUPT");
        else require(owner.writePreparedDocument(prepared,blob),"PROJECT_SCENE_WRITE_REJECTED");
        // A write is not a project save. Keep the exact same owner snapshot token
        // until native publication and a separately matched acknowledgement.
        pending=new Pending(owner,prepared,key,epoch,requestId,blob,clock.getAsLong()+TTL_MS);
        JSONObject data=data(pending,"CAPTURED",requestId);
        reason="PROJECT_SCENE_CAPTURED_PENDING_COMMIT";reply=data.toString();return data;
    }
    public JSONObject acknowledge(SolumColiseumController owner,String epoch,JSONObject request) throws Exception {
        checkThread();
        require(opening==null,"PROJECT_SCENE_OPEN_BUSY");
        Pending value=pending;
        require(value!=null,"PROJECT_SCENE_CAPTURE_MISSING");
        require(clock.getAsLong()<=value.deadline,"PROJECT_SCENE_CAPTURE_EXPIRED");
        require(owner==value.owner&&value.epoch.equals(epoch),"PROJECT_SCENE_OWNER_CHANGED");
        require(value.key.equals(key(request.getString("projectKey")))
            &&value.token.equals(request.getString("token")),"PROJECT_SCENE_TOKEN_MISMATCH");
        require(value.epoch.equals(request.optString("ownerEpoch")),"PROJECT_SCENE_EPOCH_STALE");
        String requestId=requestId(request.getString("requestId")),manifestHash=request.getString("manifestSha256");
        require(manifestHash.matches("[0-9a-f]{64}"),"PROJECT_SCENE_MANIFEST_HASH_INVALID");
        File directory=existingDirectory(root,value.key);
        require(existingDirectory(directory,"blobs").equals(value.blob.getParentFile()),"PROJECT_SCENE_ROOT_CHANGED");
        byte[] raw=read(new File(directory,"project.json"),65536);
        require(digest(raw).equals(manifestHash),"PROJECT_SCENE_MANIFEST_CHANGED");
        // Narrow receipt binding, NOT a second manifest validator. Only a fully
        // published native checkpoint may acknowledge this exact scene resource.
        JSONObject manifest=new JSONObject(new String(raw,StandardCharsets.UTF_8));
        require("solum.project".equals(manifest.optString("schema"))&&manifest.optInt("schemaVersion")==2
            &&("project:"+value.key).equals(manifest.optString("projectId")),"PROJECT_SCENE_MANIFEST_IDENTITY");
        JSONArray resources=manifest.getJSONObject("checkpoint").getJSONArray("resources");
        require(resources.length()>0&&resources.length()<=128,"PROJECT_SCENE_MANIFEST_BINDING");
        int scenes=0;boolean matched=false;
        for(int i=0;i<resources.length();++i){JSONObject resource=resources.getJSONObject(i);
            if("scene".equals(resource.optString("role"))){++scenes;matched=value.resourceId.equals(resource.optString("id"))
                &&value.snapshot.sha256.equals(resource.optString("sha256"))&&value.snapshot.sizeBytes()==resource.optLong("bytes",-1);}}
        require(scenes==1&&matched,"PROJECT_SCENE_MANIFEST_BINDING");
        require(owner.acknowledgePreparedDocument(value.snapshot,value.blob),"PROJECT_SCENE_ACK_REJECTED");
        value.acknowledged=true;emptyId="";emptyRevision="";emptyProfile="";
        JSONObject data=data(value,"ACKNOWLEDGED",requestId).put("manifestSha256",manifestHash);
        reason="PROJECT_SCENE_ACKNOWLEDGED";reply=data.toString();return data;
    }
    /** Native coordinator has already admitted the complete bundle/Qt candidates.
     * This adapter binds those exact checkpoint bytes and invokes the SAME scene
     * reload owner. No duplicated scene or native-manifest semantics here. */
    public JSONObject applyOpen(SolumColiseumController owner,String epoch,JSONObject request)throws Exception{
        checkThread();
        try{return applyOpenInternal(owner,epoch,request);}
        catch(Exception error){
            if(opening==null){
                // Explicit non-application evidence, not an inferred absence of
                // response. A client may safely keep its old Qt cohort active.
                JSONObject rejected=new JSONObject().put("phase","OPEN_REJECTED").put("requestId",request.optString("requestId"))
                    .put("projectKey",request.optString("projectKey")).put("ownerEpoch",epoch)
                    .put("reasonCode",safeCode(error.getMessage()));reply=rejected.toString();
            }
            throw error;
        }
    }
    private JSONObject applyOpenInternal(SolumColiseumController owner,String epoch,JSONObject request)throws Exception{
        checkThread();require(opening==null,"PROJECT_SCENE_OPEN_BUSY");
        openOwnerReason="NONE";
        require(pending==null||pending.acknowledged,"PROJECT_SCENE_CAPTURE_BUSY");
        String project=key(request.getString("projectKey")),id=requestId(request.getString("requestId"));
        require(owner!=null,"PROJECT_SCENE_OWNER_UNAVAILABLE");
        require(epoch!=null&&epoch.equals(request.optString("ownerEpoch")),"PROJECT_SCENE_EPOCH_STALE");
        SolumColiseumController.Readback state=owner.readback();
        require(state.documentId.equals(request.optString("documentId"))&&Long.toString(state.revision).equals(request.optString("revision")),"PROJECT_SCENE_REVISION_STALE");
        require(!state.dirty||request.optBoolean("discardChanges",false),"PROJECT_SCENE_OPEN_DIRTY");
        String manifestHash=request.getString("manifestSha256");
        require(manifestHash.matches("[0-9a-f]{64}"),"PROJECT_SCENE_MANIFEST_HASH_INVALID");
        File directory=existingDirectory(root,project),blobs=existingDirectory(directory,"blobs");
        byte[] manifestBytes=read(new File(directory,"project.json"),65536);
        require(digest(manifestBytes).equals(manifestHash),"PROJECT_SCENE_MANIFEST_CHANGED");
        JSONObject manifest=new JSONObject(new String(manifestBytes,StandardCharsets.UTF_8));
        require("solum.project".equals(manifest.optString("schema"))&&manifest.optInt("schemaVersion")==2
            &&("project:"+project).equals(manifest.optString("projectId")),"PROJECT_SCENE_MANIFEST_IDENTITY");
        JSONArray resources=manifest.getJSONObject("checkpoint").getJSONArray("resources");
        require(resources.length()>0&&resources.length()<=128,"PROJECT_SCENE_MANIFEST_BINDING");
        JSONObject scene=null;int count=0;
        for(int i=0;i<resources.length();++i){JSONObject row=resources.getJSONObject(i);if("scene".equals(row.optString("role"))){scene=row;++count;}}
        require(count==1&&scene!=null&&scene.optString("id").equals(request.optString("sceneId"))
            &&scene.optString("sha256").equals(request.optString("sceneSha256"))
            &&scene.optLong("bytes",-1)==request.optLong("sceneBytes",-2),"PROJECT_SCENE_MANIFEST_BINDING");
        String sha=scene.getString("sha256");require(sha.matches("[0-9a-f]{64}"),"PROJECT_SCENE_MANIFEST_BINDING");
        File target=new File(blobs,sha+".bin");byte[] targetBytes=read(target,1048576);
        require(targetBytes.length==scene.getLong("bytes")&&digest(targetBytes).equals(sha),"PROJECT_SCENE_BLOB_CORRUPT");
        // Sandbox alone has NO physics payload. Preserve the existing v3 bytes
        // as well, without calling Save/ack or changing the old dirty revision.
        SolumColiseumController.AutomationSandbox editor=owner.captureAutomationSandbox();
        require(editor!=null,"PROJECT_SCENE_OPEN_PREVIEW_ACTIVE");
        SolumColiseumController.PreparedDocument previous=owner.prepareDocument();require(previous!=null,"PROJECT_SCENE_PREPARE_REJECTED");
        File rollback=new File(blobs,previous.sha256+".bin");
        require(!Files.isSymbolicLink(rollback.toPath()),"PROJECT_SCENE_PATH_LINK_REJECTED");
        if(rollback.exists())require(Arrays.equals(read(rollback,1048576),previous.copyBytes()),"PROJECT_SCENE_BLOB_CORRUPT");
        else require(owner.writePreparedDocument(previous,rollback),"PROJECT_SCENE_WRITE_REJECTED");
        OpenPending value=new OpenPending(owner,editor,previous,project,epoch,manifestHash,rollback,target,sha,id,clock.getAsLong()+TTL_MS);
        opening=value;pending=null;
        if(!owner.reload(target)){
            openOwnerReason=safeCode(owner.readback().documentStatus);
            // reload itself owns its downstream failure rollback. Re-establish
            // old serialized physics + exact editor history after that attempt.
            if(owner.reload(rollback)&&owner.restoreAutomationSandbox(editor)){opening=null;require(false,"PROJECT_SCENE_OPEN_REJECTED_RESTORED");}
            require(false,"PROJECT_SCENE_OPEN_RECOVERY_REQUIRED");
        }
        value.applied=owner.prepareDocument();value.appliedEditor=owner.captureAutomationSandbox();
        require(value.applied!=null&&value.appliedEditor!=null,"PROJECT_SCENE_OPEN_RECOVERY_REQUIRED");
        JSONObject data=openData(value,"OPEN_APPLIED",id);reason="PROJECT_SCENE_OPEN_PENDING_CONFIRM";reply=data.toString();return data;
    }
    public JSONObject confirmOpen(SolumColiseumController owner,String epoch,JSONObject request)throws Exception{
        checkThread();
        // A lost transport observation is not an uncommitted scene. Repeating
        // this exact confirmation only returns the retained receipt, no reload.
        if(opening==null){JSONObject last=new JSONObject(reply);
            if("OPEN_CONFIRMED".equals(last.optString("phase"))&&last.optString("token").equals(request.optString("token"))
                &&last.optString("projectKey").equals(request.optString("projectKey"))&&last.optString("manifestSha256").equals(request.optString("manifestSha256"))
                &&last.optString("ownerEpoch").equals(epoch)&&last.optString("ownerEpoch").equals(request.optString("ownerEpoch"))
                &&owner!=null&&last.optString("documentId").equals(owner.readback().documentId)
                &&last.optString("ownerRevision").equals(Long.toString(owner.readback().revision))){
                last.put("requestId",requestId(request.getString("requestId")));reply=last.toString();return last;
            }
        }
        OpenPending value=matchedOpen(owner,epoch,request);
        require(clock.getAsLong()<=value.deadline,"PROJECT_SCENE_OPEN_EXPIRED");
        require(value.manifestHash.equals(request.optString("manifestSha256")),"PROJECT_SCENE_MANIFEST_CHANGED");
        require(digest(read(new File(existingDirectory(root,value.key),"project.json"),65536)).equals(value.manifestHash),"PROJECT_SCENE_MANIFEST_CHANGED");
        require(existingDirectory(existingDirectory(root,value.key),"blobs").equals(value.sourceFile.getParentFile())
            &&digest(read(value.sourceFile,1048576)).equals(value.sourceHash),"PROJECT_SCENE_BLOB_CORRUPT");
        require(openCurrent(value),"PROJECT_SCENE_OPEN_STATE_CHANGED");
        JSONObject data=openData(value,"OPEN_CONFIRMED",requestId(request.getString("requestId")));
        opening=null;reason="PROJECT_SCENE_OPEN_CONFIRMED";reply=data.toString();return data;
    }
    public JSONObject rollbackOpen(SolumColiseumController owner,String epoch,JSONObject request)throws Exception{
        checkThread();OpenPending value=matchedOpen(owner,epoch,request);
        require(openCurrent(value),"PROJECT_SCENE_OPEN_STATE_CHANGED");
        require(existingDirectory(existingDirectory(root,value.key),"blobs").equals(value.rollbackFile.getParentFile()),"PROJECT_SCENE_ROOT_CHANGED");
        require(Arrays.equals(read(value.rollbackFile,1048576),value.previous.copyBytes()),"PROJECT_SCENE_OPEN_ROLLBACK_CORRUPT");
        require(owner.reload(value.rollbackFile)&&owner.restoreAutomationSandbox(value.editor),"PROJECT_SCENE_OPEN_RECOVERY_REQUIRED");
        JSONObject data=openData(value,"OPEN_ROLLED_BACK",requestId(request.getString("requestId")));
        opening=null;reason="PROJECT_SCENE_OPEN_ROLLED_BACK";reply=data.toString();return data;
    }
    private OpenPending matchedOpen(SolumColiseumController owner,String epoch,JSONObject request){
        OpenPending value=opening;require(value!=null,"PROJECT_SCENE_OPEN_MISSING");
        require(value.owner==owner&&value.epoch.equals(epoch)&&value.epoch.equals(request.optString("ownerEpoch")),"PROJECT_SCENE_OWNER_CHANGED");
        require(value.key.equals(key(request.optString("projectKey")))&&value.token.equals(request.optString("token")),"PROJECT_SCENE_TOKEN_MISMATCH");return value;
    }
    private boolean openCurrent(OpenPending value){
        if(value.applied==null||value.appliedEditor==null||!value.owner.automationSandboxMatches(value.appliedEditor))return false;
        SolumColiseumController.PreparedDocument current=value.owner.prepareDocument();
        return current!=null&&current.ownerRevision==value.applied.ownerRevision&&current.documentRevision==value.applied.documentRevision
            &&current.documentId.equals(value.applied.documentId)&&current.sha256.equals(value.applied.sha256);
    }
    private JSONObject openData(OpenPending value,String phase,String request)throws Exception{
        return new JSONObject().put("phase",phase).put("requestId",request).put("projectKey",value.key).put("ownerEpoch",value.epoch)
            .put("applyRequestId",value.applyRequestId)
            .put("token",value.token).put("manifestSha256",value.manifestHash).put("documentId",value.owner.readback().documentId)
            .put("ownerRevision",Long.toString(value.owner.readback().revision));
    }
    private static String safeCode(String value){return value!=null&&value.matches("[A-Za-z0-9_]{1,160}")?value:"OWNER_REASON_UNAVAILABLE";}
    private JSONObject data(Pending value,String phase,String requestId) throws Exception {
        return new JSONObject().put("phase",phase).put("requestId",requestId).put("captureRequestId",value.requestId)
            .put("projectKey",value.key).put("token",value.token).put("ownerEpoch",value.epoch)
            .put("documentId",value.snapshot.documentId).put("resourceId",value.resourceId)
            .put("ownerRevision",Long.toString(value.snapshot.ownerRevision))
            .put("documentRevision",Long.toString(value.snapshot.documentRevision))
            .put("sha256",value.snapshot.sha256).put("bytes",value.snapshot.sizeBytes());
    }
    private void checkThread(){if(Thread.currentThread()!=ownerThread)throw new IllegalStateException("PROJECT_SCENE_WRONG_THREAD");}
    private void require(boolean ok,String code){if(!ok){reason=code;throw new IllegalArgumentException(code);}}
    private String key(String key){require(key.matches("[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}"),"PROJECT_SCENE_KEY_INVALID");return key;}
    private String requestId(String id){require(id.matches("[A-Za-z0-9_.:-]{1,96}"),"PROJECT_SCENE_REQUEST_INVALID");return id;}
    private File directory(File parent,String name)throws Exception{
        File result=new File(parent,name);
        require(!Files.isSymbolicLink(result.toPath()),"PROJECT_SCENE_PATH_LINK_REJECTED");
        if(!result.exists())require(result.mkdir(),"PROJECT_SCENE_DIRECTORY_CREATE_FAILED");
        return existingDirectory(parent,name);
    }
    private File existingDirectory(File parent,String name)throws Exception{
        require(root.isDirectory()&&!Files.isSymbolicLink(root.toPath())&&root.equals(root.getCanonicalFile()),"PROJECT_SCENE_ROOT_CHANGED");
        File result=new File(parent,name);
        require(result.isDirectory()&&!Files.isSymbolicLink(result.toPath())&&result.equals(result.getCanonicalFile()),"PROJECT_SCENE_PATH_LINK_REJECTED");
        return result;
    }
    private byte[] read(File file,int budget)throws Exception{
        long size=file.length();
        require(file.isFile()&&!Files.isSymbolicLink(file.toPath())&&size>0&&size<=budget,"PROJECT_SCENE_FILE_UNAVAILABLE");
        byte[] result=new byte[(int)size];
        try(FileInputStream input=new FileInputStream(file)){int offset=0;
            while(offset<result.length){int n=input.read(result,offset,result.length-offset);require(n>0,"PROJECT_SCENE_FILE_CHANGED");offset+=n;}
            require(input.read()==-1,"PROJECT_SCENE_FILE_CHANGED");}
        return result;
    }
    private static String digest(byte[] bytes)throws Exception{
        byte[] hash=MessageDigest.getInstance("SHA-256").digest(bytes);StringBuilder out=new StringBuilder(64);
        for(byte b:hash){out.append(Character.forDigit((b>>>4)&15,16));out.append(Character.forDigit(b&15,16));}return out.toString();
    }
}
