package com.solum.engine.coliseum;

import com.solum.engine.editor.SolumProjectSceneBridge;
import java.io.File;
import java.nio.file.Files;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.util.UUID;
import java.util.Arrays;
import org.json.JSONArray;
import org.json.JSONObject;

/** Real scene/Android IO; manifest publisher is an explicit native-shape fixture,
 * not the C++ coordinator or installed Activity. */
final class ProjectSceneBridgeDeviceCheck {
    interface Action{void run()throws Exception;}
    static void check(boolean ok,String name){DocumentDeviceCheck.check(ok,"project_bridge_"+name);}
    static void rejects(Action action,String code)throws Exception{
        try{action.run();}catch(IllegalArgumentException|IllegalStateException error){check(code.equals(error.getMessage()),code);return;}
        throw new AssertionError("EXPECTED_"+code);
    }
    static String hash(byte[] bytes)throws Exception{
        StringBuilder result=new StringBuilder();for(byte b:MessageDigest.getInstance("SHA-256").digest(bytes))result.append(String.format(java.util.Locale.ROOT,"%02x",b&255));return result.toString();
    }
    static JSONObject request(SolumColiseumController doc,String key)throws Exception{
        return new JSONObject().put("requestId",UUID.randomUUID().toString()).put("projectKey",key).put("ownerEpoch","view:scene")
            .put("documentId",doc.readback().documentId).put("revision",Long.toString(doc.readback().revision)).put("discardChanges",true);
    }
    static JSONObject manifest(String key,JSONObject capture)throws Exception{
        return new JSONObject().put("schema","solum.project").put("schemaVersion",2).put("projectId","project:"+key)
            .put("displayName","Bridge").put("createdAt","2026-11-16T00:00:00Z").put("createdBy","editor")
            .put("assetRoots",new JSONArray()).put("validationState","pending")
            .put("checkpoint",new JSONObject().put("commitId","commit:bridge").put("revision",1)
                .put("resources",new JSONArray().put(new JSONObject().put("id",capture.getString("resourceId"))
                    .put("role","scene").put("name","Scene").put("sha256",capture.getString("sha256")).put("bytes",capture.getInt("bytes")))));
    }
    static JSONObject ack(SolumColiseumController doc,String key,JSONObject capture,File file)throws Exception{
        return request(doc,key).put("token",capture.getString("token")).put("manifestSha256",hash(Files.readAllBytes(file.toPath())));
    }
    static void run(SolumColiseumController doc,DocumentDeviceCheck.Physics physics,SolumColiseumController foreign,File output)throws Exception{
        File root=new File(output,"projects");check(root.mkdirs()||root.isDirectory(),"root");
        long[] now={1000};SolumProjectSceneBridge bridge=new SolumProjectSceneBridge(root,()->now[0]);
        String key=UUID.randomUUID().toString();physics.edit(new byte[]{42});
        long savedRevision=doc.readback().saveRevision;
        JSONObject bad=request(doc,key).put("ownerEpoch","old");
        rejects(()->bridge.capture(doc,"view:scene",bad),"PROJECT_SCENE_EPOCH_STALE");
        JSONObject badRevision=request(doc,key).put("revision","-1");
        rejects(()->bridge.capture(doc,"view:scene",badRevision),"PROJECT_SCENE_REVISION_STALE");
        rejects(()->bridge.capture(doc,"view:scene",request(doc,"../escape")),"PROJECT_SCENE_KEY_INVALID");
        JSONObject capture=bridge.capture(doc,"view:scene",request(doc,key));
        check(doc.readback().dirty&&doc.readback().saveRevision==savedRevision,"capture_never_cleans_scene");
        File directory=new File(root,key),manifestFile=new File(directory,"project.json");
        File blob=new File(new File(directory,"blobs"),capture.getString("sha256")+".bin");
        byte[] original=Files.readAllBytes(blob.toPath());
        check(hash(original).equals(capture.getString("sha256"))&&original.length==capture.getInt("bytes"),"actual_owner_blob_exact");
        rejects(()->bridge.capture(doc,"view:scene",request(doc,key)),"PROJECT_SCENE_CAPTURE_BUSY");
        JSONObject noManifest=request(doc,key).put("token",capture.getString("token")).put("manifestSha256",new String(new char[64]).replace('\0','0'));
        rejects(()->bridge.acknowledge(doc,"view:scene",noManifest),"PROJECT_SCENE_FILE_UNAVAILABLE");
        check(doc.readback().dirty,"missing_manifest_preserves_dirty");
        Files.write(manifestFile.toPath(),manifest(key,capture).toString().getBytes(StandardCharsets.UTF_8));
        JSONObject goodAck=ack(doc,key,capture,manifestFile);
        JSONObject wrongToken=new JSONObject(goodAck.toString()).put("token","wrong");
        rejects(()->bridge.acknowledge(doc,"view:scene",wrongToken),"PROJECT_SCENE_TOKEN_MISMATCH");
        rejects(()->bridge.acknowledge(foreign,"view:scene",goodAck),"PROJECT_SCENE_OWNER_CHANGED");
        rejects(()->bridge.acknowledge(doc,"new:scene",goodAck),"PROJECT_SCENE_OWNER_CHANGED");
        JSONObject wrongHash=new JSONObject(goodAck.toString()).put("manifestSha256",new String(new char[64]).replace('\0','0'));
        rejects(()->bridge.acknowledge(doc,"view:scene",wrongHash),"PROJECT_SCENE_MANIFEST_CHANGED");
        JSONObject wrongBinding=manifest(key,capture);wrongBinding.getJSONObject("checkpoint").getJSONArray("resources").getJSONObject(0).put("id","other");
        Files.write(manifestFile.toPath(),wrongBinding.toString().getBytes(StandardCharsets.UTF_8));
        JSONObject wrongBindingAck=ack(doc,key,capture,manifestFile);
        rejects(()->bridge.acknowledge(doc,"view:scene",wrongBindingAck),"PROJECT_SCENE_MANIFEST_BINDING");
        Files.write(manifestFile.toPath(),manifest(key,capture).toString().getBytes(StandardCharsets.UTF_8));
        JSONObject finalAck=ack(doc,key,capture,manifestFile);
        byte[] corrupt=original.clone();corrupt[0]='X';Files.write(blob.toPath(),corrupt);
        rejects(()->bridge.acknowledge(doc,"view:scene",finalAck),"PROJECT_SCENE_ACK_REJECTED");
        check(doc.readback().dirty,"wrong_source_bytes_preserve_dirty");Files.write(blob.toPath(),original);
        JSONObject completed=bridge.acknowledge(doc,"view:scene",finalAck);
        check("ACKNOWLEDGED".equals(completed.getString("phase"))&&!doc.readback().dirty,"exact_published_checkpoint_ack");
        long saved=doc.readback().saveRevision;bridge.acknowledge(doc,"view:scene",finalAck);
        check(doc.readback().saveRevision==saved,"ack_idempotent");
        check(new JSONObject(bridge.snapshotJson()).getString("token").equals(capture.getString("token")),"reply_persists_independent_of_other_commands");
        physics.edit(new byte[]{43});JSONObject fresh=bridge.capture(doc,"view:scene",request(doc,key));
        JSONObject staleAck=ack(doc,key,fresh,manifestFile);physics.edit(new byte[]{44});
        Files.write(manifestFile.toPath(),manifest(key,fresh).toString().getBytes(StandardCharsets.UTF_8));
        staleAck.put("manifestSha256",hash(Files.readAllBytes(manifestFile.toPath())));
        rejects(()->bridge.acknowledge(doc,"view:scene",staleAck),"PROJECT_SCENE_ACK_REJECTED");
        check(doc.readback().dirty,"concurrent_owner_edit_not_marked_saved");
        bridge.cancel();JSONObject expired=bridge.capture(doc,"view:scene",request(doc,key));now[0]+=90001;
        JSONObject expiredAck=request(doc,key).put("token",expired.getString("token")).put("manifestSha256",hash(Files.readAllBytes(manifestFile.toPath())));
        rejects(()->bridge.acknowledge(doc,"view:scene",expiredAck),"PROJECT_SCENE_CAPTURE_EXPIRED");
        bridge.cancel();JSONObject toCancel=bridge.capture(doc,"view:scene",request(doc,key));
        rejects(()->bridge.cancelRequest("view:scene",request(doc,key).put("token","old-token")),"PROJECT_SCENE_TOKEN_MISMATCH");
        check(bridge.cancelRequest("view:scene",request(doc,key).put("token",toCancel.getString("token"))).getString("phase").equals("CANCELLED"),"matched_cancel");
        rejects(()->bridge.acknowledge(doc,"view:scene",finalAck),"PROJECT_SCENE_CAPTURE_MISSING");
        JSONObject oldScope=bridge.capture(doc,"view:scene",request(doc,key));
        JSONObject newScope=bridge.capture(doc,"view:new",request(doc,key).put("ownerEpoch","view:new"));
        check(!oldScope.getString("token").equals(newScope.getString("token")),"fresh_epoch_releases_old_scope_without_busy_wait");
        JSONObject oldScopeAck=request(doc,key).put("ownerEpoch","view:new").put("token",oldScope.getString("token"))
            .put("manifestSha256",hash(Files.readAllBytes(manifestFile.toPath())));
        rejects(()->bridge.acknowledge(doc,"view:new",oldScopeAck),"PROJECT_SCENE_TOKEN_MISMATCH");bridge.cancel();
        boolean[] threadRejected={false};Thread thread=new Thread(()->{try{bridge.snapshotJson();}catch(IllegalStateException error){threadRejected[0]="PROJECT_SCENE_WRONG_THREAD".equals(error.getMessage());}});
        thread.start();thread.join();check(threadRejected[0],"foreign_thread_fails_before_owner_access");
        String linkKey=UUID.randomUUID().toString();File outside=new File(output,"outside");outside.mkdirs();
        Files.createSymbolicLink(new File(root,linkKey).toPath(),outside.toPath());
        rejects(()->bridge.capture(doc,"view:scene",request(doc,linkKey)),"PROJECT_SCENE_PATH_LINK_REJECTED");
        // Existing project scene bytes are different from the resident dirty
        // physics payload; rollback must restore BOTH payload and editor truth.
        File publishedBlob=new File(directory,"blobs/"+fresh.getString("sha256")+".bin");
        check(publishedBlob.isFile(),"open_scene_fixture_exists");
        JSONObject savedScene=manifest(key,fresh);Files.write(manifestFile.toPath(),savedScene.toString().getBytes(StandardCharsets.UTF_8));
        JSONObject open=request(doc,key).put("manifestSha256",hash(Files.readAllBytes(manifestFile.toPath())))
            .put("sceneId",fresh.getString("resourceId")).put("sceneSha256",fresh.getString("sha256")).put("sceneBytes",fresh.getInt("bytes"));
        SolumColiseumController.Fixture moving=null;for(SolumColiseumController.Fixture item:doc.fixtures())if(item.editable){moving=item;break;}
        check(moving!=null&&doc.selectFixture(moving.id),"open_resident_selection");
        SolumColiseumController.Transform t=moving.localTransform();
        check(doc.applyTransformCommand(new SolumColiseumController.TransformCommand("open-history-1",moving.id,doc.readback().revision,
            new SolumColiseumController.Transform(t.x+.125f,t.y,t.z,t.rotationX,t.rotationY,t.rotationZ,t.scaleX,t.scaleY,t.scaleZ))).accepted
            &&doc.applyTransformCommand(new SolumColiseumController.TransformCommand("open-history-2",moving.id,doc.readback().revision,
            new SolumColiseumController.Transform(t.x+.25f,t.y,t.z,t.rotationX,t.rotationY,t.rotationZ,t.scaleX,t.scaleY,t.scaleZ))).accepted
            &&doc.undo()&&doc.readback().undoCount>0&&doc.readback().redoCount>0,"open_resident_nonempty_undo_and_redo");
        open.put("revision",Long.toString(doc.readback().revision));
        byte[] resident=physics.value.clone();SolumColiseumController.AutomationSandbox beforeOpen=doc.captureAutomationSandbox();
        long oldRevision=doc.readback().revision,oldSaveRevision=doc.readback().saveRevision;
        JSONObject noDiscard=new JSONObject(open.toString()).put("discardChanges",false);
        rejects(()->bridge.applyOpen(doc,"view:scene",noDiscard),"PROJECT_SCENE_OPEN_DIRTY");
        JSONObject badOpen=new JSONObject(open.toString()).put("sceneSha256","bad");
        rejects(()->bridge.applyOpen(doc,"view:scene",badOpen),"PROJECT_SCENE_MANIFEST_BINDING");
        check(Arrays.equals(resident,physics.value)&&doc.automationSandboxMatches(beforeOpen),"rejected_open_never_mutates_resident");
        JSONObject applied=bridge.applyOpen(doc,"view:scene",open);
        check(applied.getString("phase").equals("OPEN_APPLIED")&&Arrays.equals(physics.value,new byte[]{43})&&!doc.readback().dirty,"saved_scene_not_current_lab_is_applied");
        rejects(()->bridge.capture(doc,"view:scene",request(doc,key)),"PROJECT_SCENE_OPEN_BUSY");
        JSONObject finish=request(doc,key).put("token",applied.getString("token")).put("manifestSha256",open.getString("manifestSha256"));
        JSONObject wrongOpenToken=new JSONObject(finish.toString()).put("token","wrong");
        rejects(()->bridge.rollbackOpen(doc,"view:scene",wrongOpenToken),"PROJECT_SCENE_TOKEN_MISMATCH");
        rejects(()->bridge.rollbackOpen(foreign,"view:scene",finish),"PROJECT_SCENE_OWNER_CHANGED");
        JSONObject rolled=bridge.rollbackOpen(doc,"view:scene",finish);
        check(rolled.getString("phase").equals("OPEN_ROLLED_BACK")&&Arrays.equals(physics.value,resident)
            &&doc.automationSandboxMatches(beforeOpen)&&doc.readback().undoCount>0&&doc.readback().redoCount>0
            &&doc.readback().revision==oldRevision&&doc.readback().saveRevision==oldSaveRevision,
            "rollback_restores_physics_dirty_history_selection_and_revisions");
        applied=bridge.applyOpen(doc,"view:scene",request(doc,key).put("manifestSha256",open.getString("manifestSha256"))
            .put("sceneId",open.getString("sceneId")).put("sceneSha256",open.getString("sceneSha256")).put("sceneBytes",open.getInt("sceneBytes")));
        JSONObject confirm=request(doc,key).put("token",applied.getString("token")).put("manifestSha256",open.getString("manifestSha256"));
        JSONObject confirmed=bridge.confirmOpen(doc,"view:scene",confirm);
        check(confirmed.getString("phase").equals("OPEN_CONFIRMED")&&Arrays.equals(physics.value,new byte[]{43}),"confirmed_open_retains_saved_scene");
        long confirmedRevision=doc.readback().revision,confirmedSave=doc.readback().saveRevision;
        check(bridge.confirmOpen(doc,"view:scene",confirm).getString("phase").equals("OPEN_CONFIRMED")
            &&doc.readback().revision==confirmedRevision&&doc.readback().saveRevision==confirmedSave,"confirmation_retry_returns_receipt_without_reloading");
        rejects(()->bridge.rollbackOpen(doc,"view:scene",confirm),"PROJECT_SCENE_OPEN_MISSING");
        physics.edit(resident);beforeOpen=doc.captureAutomationSandbox();
        applied=bridge.applyOpen(doc,"view:scene",request(doc,key).put("manifestSha256",open.getString("manifestSha256"))
            .put("sceneId",open.getString("sceneId")).put("sceneSha256",open.getString("sceneSha256")).put("sceneBytes",open.getInt("sceneBytes")));
        bridge.cancel(doc,"view:scene");
        check(Arrays.equals(physics.value,resident)&&doc.automationSandboxMatches(beforeOpen),"lifecycle_cancel_restores_scene_and_physics");
        applied=bridge.applyOpen(doc,"view:scene",request(doc,key).put("manifestSha256",open.getString("manifestSha256"))
            .put("sceneId",open.getString("sceneId")).put("sceneSha256",open.getString("sceneSha256")).put("sceneBytes",open.getInt("sceneBytes")));
        JSONObject conflict=request(doc,key).put("token",applied.getString("token")).put("manifestSha256",open.getString("manifestSha256"));
        physics.edit(new byte[]{99});
        rejects(()->bridge.rollbackOpen(doc,"view:scene",conflict),"PROJECT_SCENE_OPEN_STATE_CHANGED");
        rejects(()->bridge.confirmOpen(doc,"view:scene",conflict),"PROJECT_SCENE_OPEN_STATE_CHANGED");
        bridge.cancel(doc,"view:scene");check(Arrays.equals(physics.value,new byte[]{99})&&bridge.diagnostic().contains("RECOVERY_REQUIRED"),"newer_edits_never_clobbered_by_lifecycle_cancel");
        bridge.cancel(foreign,"new:scene");
        check(Arrays.equals(physics.value,new byte[]{99})&&bridge.diagnostic().contains("ABANDONED_OWNER_CHANGED"),"changed_resident_owner_not_restored_through_stale_reference");
        // Fully bound bytes can still be incompatible with the real scene owner.
        // Exercise its actual source/version gate and the enclosing restoration.
        JSONObject incompatible=new JSONObject(new String(Files.readAllBytes(publishedBlob.toPath()),StandardCharsets.UTF_8));
        incompatible.put("sourceAssetSha256","not-the-resident-source");byte[] incompatibleBytes=incompatible.toString().getBytes(StandardCharsets.UTF_8);
        String incompatibleHash=hash(incompatibleBytes);Files.write(new File(directory,"blobs/"+incompatibleHash+".bin").toPath(),incompatibleBytes);
        JSONObject incompatibleManifest=manifest(key,fresh);JSONObject incompatibleResource=incompatibleManifest.getJSONObject("checkpoint").getJSONArray("resources").getJSONObject(0);
        incompatibleResource.put("sha256",incompatibleHash).put("bytes",incompatibleBytes.length);
        Files.write(manifestFile.toPath(),incompatibleManifest.toString().getBytes(StandardCharsets.UTF_8));
        JSONObject incompatibleRequest=request(doc,key).put("manifestSha256",hash(Files.readAllBytes(manifestFile.toPath())))
            .put("sceneId",fresh.getString("resourceId")).put("sceneSha256",incompatibleHash).put("sceneBytes",incompatibleBytes.length);
        SolumColiseumController.AutomationSandbox beforeReject=doc.captureAutomationSandbox();
        rejects(()->bridge.applyOpen(doc,"view:scene",incompatibleRequest),"PROJECT_SCENE_OPEN_REJECTED_RESTORED");
        check(Arrays.equals(physics.value,new byte[]{99})&&doc.automationSandboxMatches(beforeReject)
            &&bridge.diagnostic().contains("RELOAD_SOURCE_IDENTITY_MISMATCH"),"real_source_mismatch_restores_editor_and_physics_with_cause");
        Files.write(manifestFile.toPath(),savedScene.toString().getBytes(StandardCharsets.UTF_8));
        applied=bridge.applyOpen(doc,"view:scene",request(doc,key).put("manifestSha256",open.getString("manifestSha256"))
            .put("sceneId",open.getString("sceneId")).put("sceneSha256",open.getString("sceneSha256")).put("sceneBytes",open.getInt("sceneBytes")));
        JSONObject changedCheckpoint=request(doc,key).put("token",applied.getString("token")).put("manifestSha256",open.getString("manifestSha256"));
        byte[] exactPublished=Files.readAllBytes(publishedBlob.toPath());Files.write(publishedBlob.toPath(),new byte[]{1});
        rejects(()->bridge.confirmOpen(doc,"view:scene",changedCheckpoint),"PROJECT_SCENE_BLOB_CORRUPT");
        Files.write(publishedBlob.toPath(),exactPublished);
        Files.write(manifestFile.toPath(),incompatibleManifest.toString().getBytes(StandardCharsets.UTF_8));
        rejects(()->bridge.confirmOpen(doc,"view:scene",changedCheckpoint),"PROJECT_SCENE_MANIFEST_CHANGED");
        Files.write(manifestFile.toPath(),savedScene.toString().getBytes(StandardCharsets.UTF_8));
        check(bridge.rollbackOpen(doc,"view:scene",changedCheckpoint).getString("phase").equals("OPEN_ROLLED_BACK")
            &&Arrays.equals(physics.value,new byte[]{99}),"changed_checkpoint_never_forces_confirmation_or_loses_rollback");
        applied=bridge.applyOpen(doc,"view:scene",request(doc,key).put("manifestSha256",open.getString("manifestSha256"))
            .put("sceneId",open.getString("sceneId")).put("sceneSha256",open.getString("sceneSha256")).put("sceneBytes",open.getInt("sceneBytes")));
        JSONObject expiredOpen=request(doc,key).put("token",applied.getString("token")).put("manifestSha256",open.getString("manifestSha256"));now[0]+=90001;
        rejects(()->bridge.confirmOpen(doc,"view:scene",expiredOpen),"PROJECT_SCENE_OPEN_EXPIRED");
        check(bridge.rollbackOpen(doc,"view:scene",expiredOpen).getString("phase").equals("OPEN_ROLLED_BACK")
            &&Arrays.equals(physics.value,new byte[]{99}),"expired_open_still_allows_safe_rollback");
        applied=bridge.applyOpen(doc,"view:scene",request(doc,key).put("manifestSha256",open.getString("manifestSha256"))
            .put("sceneId",open.getString("sceneId")).put("sceneSha256",open.getString("sceneSha256")).put("sceneBytes",open.getInt("sceneBytes")));
        JSONObject editorConflict=request(doc,key).put("token",applied.getString("token")).put("manifestSha256",open.getString("manifestSha256"));
        long semanticRevision=doc.readback().revision;doc.clearSelection();
        check(doc.readback().revision==semanticRevision,"selection_change_has_no_semantic_revision");
        rejects(()->bridge.rollbackOpen(doc,"view:scene",editorConflict),"PROJECT_SCENE_OPEN_STATE_CHANGED");
        bridge.cancel(doc,"view:scene");
        check("NONE".equals(doc.readback().selectedFixtureId)&&bridge.diagnostic().contains("RECOVERY_REQUIRED"),"unversioned_editor_change_not_clobbered");
        bridge.cancel(foreign,"new:scene");
        String diagnostic=bridge.diagnostic();for(String field:new String[]{"OWNER=","REASON_CODE=","INPUT_STATE=","EXPECTED=","ACTUAL=","ACTION_TAKEN="})check(diagnostic.contains(field),"diagnostic_"+field);
        checkEmpty(root);
        checkMeadow(root);
        checkBootstrap(root,doc);
    }
    static void checkEmpty(File root)throws Exception{
        final SolumProjectSceneBridge bridge=new SolumProjectSceneBridge(root);
        final String project=UUID.randomUUID().toString(),scene="scene:"+UUID.randomUUID().toString();
        final byte[] bytes=new JSONObject().put("schema","solum.scene.authoring").put("version",1)
            .put("documentId",scene).put("revision",1).put("entities",new JSONArray()).put("environment","none").toString().getBytes(StandardCharsets.UTF_8);
        final String sha=hash(bytes);final File dir=new File(root,project),blobs=new File(dir,"blobs");check(blobs.mkdirs(),"empty_private_blobs");
        final File blob=new File(blobs,sha+".bin");Files.write(blob.toPath(),bytes);
        final JSONObject captured=new JSONObject().put("resourceId",scene).put("sha256",sha).put("bytes",bytes.length);
        final File manifestFile=new File(dir,"project.json");Files.write(manifestFile.toPath(),manifest(project,captured).toString().getBytes(StandardCharsets.UTF_8));
        final String metadataHash=hash(Files.readAllBytes(manifestFile.toPath()));
        final boolean[] resident={false};final int[] starts={0},restores={0};
        final SolumProjectSceneBridge.EmptyHost host=new SolumProjectSceneBridge.EmptyHost(){
            public boolean resident(){return resident[0];}
            public void activate(){resident[0]=true;++starts[0];}
            public void restore(boolean previous){resident[0]=previous;++restores[0];}
        };
        final JSONObject apply=new JSONObject().put("op","project.scene.open.apply").put("requestId","empty-apply").put("ownerEpoch","cold:1")
            .put("projectKey",project).put("manifestSha256",metadataHash).put("sceneId",scene).put("sceneSha256",sha).put("sceneBytes",bytes.length)
            .put("targetDocumentId",scene).put("targetRevision","1");
        JSONObject bad=new JSONObject(apply.toString()).put("sceneSha256",new String(new char[64]).replace('\0','0'));
        check("OPEN_REJECTED".equals(bridge.emptyOpen(host,"cold:1",bad).getString("phase"))&&!resident[0]&&starts[0]==0,"empty_bad_checkpoint_never_starts_renderer");
        JSONObject applied=bridge.emptyOpen(host,"cold:1",apply);
        check("OPEN_APPLIED".equals(applied.getString("phase"))&&resident[0]&&starts[0]==1&&scene.equals(bridge.emptyDocumentId()),"empty_render_admission_has_no_stage_loader");
        JSONObject confirmation=new JSONObject(apply.toString()).put("op","project.scene.open.confirm").put("requestId","empty-confirm").put("token",applied.getString("token"));
        Files.write(blob.toPath(),new byte[]{0});
        rejects(()->bridge.emptyOpen(host,"cold:1",confirmation),"PROJECT_SCENE_BLOB_CORRUPT");
        Files.write(blob.toPath(),bytes);
        final JSONObject rollback=new JSONObject(confirmation.toString()).put("op","project.scene.open.rollback").put("requestId","empty-rollback");
        check("OPEN_ROLLED_BACK".equals(bridge.emptyOpen(host,"cold:1",rollback).getString("phase"))&&!resident[0]&&!bridge.emptyResident()&&restores[0]==1,"empty_failed_open_restores_cold_renderer_state");
        applied=bridge.emptyOpen(host,"cold:1",apply);confirmation.put("token",applied.getString("token"));
        check("OPEN_CONFIRMED".equals(bridge.emptyOpen(host,"cold:1",confirmation).getString("phase"))&&bridge.emptyResident(),"empty_project_confirms_actual_bound_identity");
        final int beforeRetry=starts[0];confirmation.put("requestId","empty-confirm-retry");
        check("OPEN_CONFIRMED".equals(bridge.emptyOpen(host,"cold:1",confirmation).getString("phase"))&&starts[0]==beforeRetry,"empty_confirmation_retry_does_not_recreate_renderer");
        bridge.emptyOpen(host,"cold:1",apply);bridge.cancel(null,"cold:1");
        check(resident[0]&&scene.equals(bridge.emptyDocumentId())&&"OPEN_ROLLED_BACK".equals(new JSONObject(bridge.snapshotJson()).getString("phase")),"empty_lifecycle_restores_previous_empty_binding");
    }
    static void checkMeadow(File root)throws Exception{
        final String key=UUID.randomUUID().toString(),id="scene:"+UUID.randomUUID();
        final File dir=new File(root,key),blobs=new File(dir,"blobs");check(blobs.mkdirs(),"meadow_blob_root");
        final byte[] bytes=new JSONObject().put("schema","solum.scene.authoring").put("version",2).put("documentId",id).put("revision",1)
            .put("entities",new JSONArray()).put("environment","project").put("mapProfile","meadow").toString().getBytes(StandardCharsets.UTF_8);
        final String sha=hash(bytes);Files.write(new File(blobs,sha+".bin").toPath(),bytes);
        final File metadata=new File(dir,"project.json");Files.write(metadata.toPath(),manifest(key,new JSONObject().put("resourceId",id).put("sha256",sha).put("bytes",bytes.length)).put("mainMap",id).toString().getBytes(StandardCharsets.UTF_8));
        final String[] profile={"cold"};final int[] loads={0};
        final SolumProjectSceneBridge.EmptyHost host=new SolumProjectSceneBridge.EmptyHost(){
            public boolean resident(){return !"cold".equals(profile[0]);}public String activeProfile(){return profile[0];}
            public void activate(){profile[0]="empty";}public void activateProfile(String wanted){profile[0]=wanted;++loads[0];}
            public void restore(boolean old){profile[0]=old?"empty":"cold";}public void restoreProfile(boolean old,String wanted){profile[0]=old?wanted:"cold";}
        };
        SolumProjectSceneBridge bridge=new SolumProjectSceneBridge(root);
        JSONObject apply=new JSONObject().put("op","project.scene.open.apply").put("requestId","meadow-apply").put("ownerEpoch","cold:1")
            .put("projectKey",key).put("manifestSha256",hash(Files.readAllBytes(metadata.toPath()))).put("sceneId",id).put("sceneSha256",sha)
            .put("sceneBytes",bytes.length).put("targetDocumentId",id).put("targetRevision","1").put("sceneProfile","meadow");
        check("OPEN_REJECTED".equals(bridge.emptyOpen(host,"cold:1",new JSONObject(apply.toString()).put("sceneProfile","empty")).getString("phase"))&&loads[0]==0,"meadow_mismatched_profile_never_loads");
        JSONObject started=bridge.emptyOpen(host,"cold:1",apply);
        check("OPEN_APPLIED".equals(started.getString("phase"))&&"meadow".equals(profile[0])&&bridge.hasOpenTransaction(),"meadow_apply_actual_profile");
        JSONObject confirm=new JSONObject(apply.toString()).put("op","project.scene.open.confirm").put("token",started.getString("token"));
        profile[0]="occupied";rejects(()->bridge.emptyOpen(host,"cold:1",confirm),"PROJECT_MAP_BINDING_CHANGED");profile[0]="meadow";
        check("OPEN_CONFIRMED".equals(bridge.emptyOpen(host,"cold:1",confirm).getString("phase"))&&!bridge.hasOpenTransaction()&&"meadow".equals(bridge.nativeMapProfile()),"meadow_confirm_bound_identity");
        profile[0]="occupied";rejects(()->bridge.emptyOpen(host,"cold:1",confirm),"PROJECT_MAP_BINDING_CHANGED");profile[0]="meadow";
        check("OPEN_CONFIRMED".equals(bridge.emptyOpen(host,"cold:1",confirm).getString("phase")),"meadow_confirmation_retry_checks_actual_profile");
        started=bridge.emptyOpen(host,"cold:1",apply);
        JSONObject rollback=new JSONObject(apply.toString()).put("op","project.scene.open.rollback").put("token",started.getString("token"));
        check("OPEN_ROLLED_BACK".equals(bridge.emptyOpen(host,"cold:1",rollback).getString("phase"))&&"meadow".equals(profile[0])&&id.equals(bridge.emptyDocumentId()),"meadow_rollback_preserves_previous_map");
    }
    static void checkBootstrap(File root,SolumColiseumController source)throws Exception{
        final SolumProjectSceneBridge bridge=new SolumProjectSceneBridge(root);
        final SolumColiseumController.PreparedDocument prepared=source.prepareDocument();check(prepared!=null,"bootstrap_real_source_document");
        final String key=UUID.randomUUID().toString();final File dir=new File(root,key),blobs=new File(dir,"blobs");check(blobs.mkdirs(),"bootstrap_private_blobs");
        final byte[] bytes=prepared.copyBytes();final String sha=hash(bytes),scene="scene:"+hash(prepared.documentId.getBytes(StandardCharsets.UTF_8));
        Files.write(new File(blobs,sha+".bin").toPath(),bytes);
        final JSONObject resource=new JSONObject().put("resourceId",scene).put("sha256",sha).put("bytes",bytes.length);
        final File metadata=new File(dir,"project.json");Files.write(metadata.toPath(),manifest(key,resource).toString().getBytes(StandardCharsets.UTF_8));
        final JSONObject req=request(source,key).put("op","project.scene.open.bootstrap").put("manifestSha256",hash(Files.readAllBytes(metadata.toPath())))
            .put("sceneId",scene).put("sceneSha256",sha).put("sceneBytes",bytes.length);
        final long revision=source.readback().revision;
        check("BOOTSTRAP_ADMITTED".equals(bridge.admitBootstrap(source,"view:scene",req).getString("phase"))&&source.readback().revision==revision,"bootstrap_admission_verifies_source_without_scene_apply");
        final JSONObject ready=bridge.bootstrapReady(source,"new:scene",req);
        check("BOOTSTRAP_READY".equals(ready.getString("phase"))&&"view:scene".equals(ready.getString("previousOwnerEpoch"))
            &&"new:scene".equals(ready.getString("ownerEpoch"))&&source.readback().documentId.equals(ready.getString("documentId")),"bootstrap_ready_binds_actual_resident_owner_and_previous_scope");
        final JSONObject bad=new JSONObject(req.toString()).put("manifestSha256",new String(new char[64]).replace('\0','0'));
        check("OPEN_REJECTED".equals(bridge.admitBootstrap(source,"view:scene",bad).getString("phase")),"bootstrap_corrupt_checkpoint_is_explicit_no_load_reject");
        final JSONObject changed=new JSONObject(new String(bytes,StandardCharsets.UTF_8)).put("sourceAssetSha256",new String(new char[64]).replace('\0','0'));
        final byte[] changedBytes=changed.toString().getBytes(StandardCharsets.UTF_8);final String changedHash=hash(changedBytes);
        Files.write(new File(blobs,changedHash+".bin").toPath(),changedBytes);
        resource.put("sha256",changedHash).put("bytes",changedBytes.length);Files.write(metadata.toPath(),manifest(key,resource).toString().getBytes(StandardCharsets.UTF_8));
        bad.put("manifestSha256",hash(Files.readAllBytes(metadata.toPath()))).put("sceneSha256",changedHash).put("sceneBytes",changedBytes.length);
        JSONObject rejected=bridge.admitBootstrap(source,"view:scene",bad);
        check("OPEN_REJECTED".equals(rejected.getString("phase"))&&"PROJECT_BOOTSTRAP_SOURCE_MISMATCH".equals(rejected.getString("reasonCode"))&&source.readback().revision==revision,"bootstrap_foreign_source_never_loads_default_lab_as_substitute");
        bridge.rejectBootstrap(req,"PROJECT_BOOTSTRAP_PAUSED");
        check("OPEN_REJECTED".equals(new JSONObject(bridge.snapshotJson()).getString("phase"))&&source.readback().revision==revision,"bootstrap_pause_has_durable_no_apply_receipt");
    }
}
