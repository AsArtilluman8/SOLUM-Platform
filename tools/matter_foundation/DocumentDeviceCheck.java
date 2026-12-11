package com.solum.engine.coliseum;

import android.content.res.AssetManager;
import com.solum.engine.physics.SolumPhysicsDocumentOwner;
import org.json.JSONObject;
import java.io.*;
import java.nio.charset.StandardCharsets;
import java.nio.file.*;
import java.util.Arrays;

/** Real Android AtomicFile/org.json owner test. Fault-injection participant is NOT a solver. */
public final class DocumentDeviceCheck {
    static int checks;
    static void check(boolean ok,String name){if(!ok)throw new AssertionError(name);checks++;System.out.println("PASS "+name);}
    static final class Sink implements SolumColiseumController.TransformSink {
        boolean reject;
        public boolean apply(String id,int entity,SolumColiseumController.Transform local,SolumColiseumController.Transform world){
            if(reject){reject=false;return false;}return true;
        }
        public void selectionChanged(SolumColiseumController.Fixture fixture){}
    }
    static final class Physics implements SolumPhysicsDocumentOwner {
        byte[] value={1,2,3}; Runnable changed; boolean rejectPrepare,rejectCommit,changeDuringCapture;int rollbacks,finishes;
        public void setAuthoringChangedListener(Runnable listener){changed=listener;}
        void edit(byte[] bytes){value=bytes.clone();if(changed!=null)changed.run();}
        public byte[] captureAuthoring(){if(rejectPrepare)throw new IllegalStateException("CAPTURE_REJECT");if(changeDuringCapture&&changed!=null)changed.run();return value.clone();}
        public PreparedRestore prepareRestore(byte[] payload){
            if(rejectPrepare)throw new IllegalStateException("PREPARE_REJECT");
            byte[] old=value.clone(),next=payload.clone();
            return new PreparedRestore(){
                public void commit(){value=next;if(rejectCommit)throw new IllegalStateException("COMMIT_REJECT");}
                public void rollback(){value=old;rollbacks++;}
                public void finish(){finishes++;}
            };
        }
    }
    static void write(File file,JSONObject json)throws Exception{Files.write(file.toPath(),json.toString().getBytes(StandardCharsets.UTF_8));}
    public static void main(String[] args)throws Exception{
        // Android's default uncaught handler can terminate with SIGKILL and hide the
        // assertion in logcat. Keep this bounded harness failure visible to its caller.
        Thread.setDefaultUncaughtExceptionHandler((thread,error)->{error.printStackTrace(System.err);System.err.flush();System.out.flush();System.exit(2);});
        AssetManager assets=AssetManager.class.getDeclaredConstructor().newInstance();
        AssetManager.class.getMethod("addAssetPath",String.class).invoke(assets,args[0]);
        SolumColiseumController doc=SolumColiseumController.load(assets);
        Sink sink=new Sink();doc.attach(sink,null);
        int entity=1;for(SolumColiseumController.Fixture fixture:doc.fixtures())doc.bindEntity(fixture.id,entity++);
        Physics physics=new Physics();doc.attachPhysicsDocumentOwner(physics);
        File file=new File(args[1],"document_v3.json");file.getParentFile().mkdirs();
        check(doc.save(file),"atomic_save_v3");
        byte[] good=Files.readAllBytes(file.toPath());
        JSONObject root=new JSONObject(new String(good,StandardCharsets.UTF_8));
        check(root.getInt("version")==3&&root.has("physicsAuthoring"),"physics_inside_same_document");
        physics.edit(new byte[]{9});check(doc.readback().dirty,"physics_edit_marks_document_dirty");
        check(doc.reload(file)&&Arrays.equals(physics.value,new byte[]{1,2,3})&&!doc.readback().dirty&&physics.finishes==1,"actual_atomicfile_reload_commit");
        physics.edit(new byte[]{7});physics.rejectPrepare=true;
        check(!doc.save(file)&&Arrays.equals(good,Files.readAllBytes(file.toPath())),"capture_failure_preserves_file");
        check(!doc.reload(file)&&Arrays.equals(physics.value,new byte[]{7}),"prepare_failure_preserves_resident");
        physics.rejectPrepare=false;physics.rejectCommit=true;
        check(!doc.save(file)&&Arrays.equals(good,Files.readAllBytes(file.toPath())),"unrestored_physics_blocks_overwrite");
        long revision=doc.readback().documentRevision;
        check(!doc.reload(file)&&Arrays.equals(physics.value,new byte[]{7})&&physics.rollbacks==1
            &&doc.readback().documentRevision==revision,"commit_failure_rolls_back_both_owners");
        physics.rejectCommit=false;
        sink.reject=true;
        check(!doc.reload(file)&&physics.rollbacks==2&&Arrays.equals(physics.value,new byte[]{7}),"transform_failure_discards_physics_candidate");
        JSONObject bad=new JSONObject(new String(good,StandardCharsets.UTF_8));
        bad.getJSONObject("physicsAuthoring").put("sha256","bad");write(file,bad);
        check(!doc.reload(file)&&Arrays.equals(physics.value,new byte[]{7}),"hash_corruption_no_mutation");
        bad=new JSONObject(new String(good,StandardCharsets.UTF_8));bad.getJSONObject("physicsAuthoring").put("schema","future");write(file,bad);
        check(!doc.reload(file)&&Arrays.equals(physics.value,new byte[]{7}),"future_physics_schema_no_mutation");
        JSONObject v2=new JSONObject(new String(good,StandardCharsets.UTF_8));v2.remove("physicsAuthoring");
        v2.put("schema","solum.coliseum.document/v2");v2.put("version",2);write(file,v2);
        check(doc.reload(file)&&Arrays.equals(physics.value,new byte[]{7}),"legacy_v2_retains_unspecified_physics");
        Files.write(file.toPath(),good);doc.attachPhysicsDocumentOwner(null);
        check(!doc.reload(file),"missing_physics_owner_rejects_not_drops_payload");
        doc.attachPhysicsDocumentOwner(physics);
        check(doc.reload(file)&&Arrays.equals(physics.value,new byte[]{1,2,3}),"last_good_recovery_after_rejects");
        Files.write(file.toPath(),new byte[1024*1024+1]);
        check(!doc.reload(file)&&Arrays.equals(physics.value,new byte[]{1,2,3}),"document_budget_no_mutation");
        Files.write(file.toPath(),good);
        // Project coordinator prerequisite: actual source IO, not a second serializer.
        physics.edit(new byte[]{20});
        long savedBefore=doc.readback().savedDocumentRevision,saveCount=doc.readback().saveRevision;
        SolumColiseumController.PreparedDocument prepared=doc.prepareDocument();
        check(prepared!=null&&doc.readback().dirty&&doc.readback().savedDocumentRevision==savedBefore
            &&doc.readback().saveRevision==saveCount,"prepare_retains_dirty_and_saved_revisions");
        byte[] exposed=prepared.copyBytes();exposed[0]^=1;
        check(prepared.copyBytes()[0]!=exposed[0]&&new JSONObject(new String(prepared.copyBytes(),StandardCharsets.UTF_8)).getInt("version")==3,"prepared_payload_immutable_and_same_schema");
        File staged=new File(args[1],"prepared_scene.json");
        check(doc.writePreparedDocument(prepared,staged)&&doc.readback().dirty&&doc.readback().saveRevision==saveCount,"actual_atomic_snapshot_write_does_not_acknowledge");
        File manifestDirectory=new File(args[1],"manifest_failure_target");manifestDirectory.mkdirs();boolean committed=true;
        try(FileOutputStream stream=new FileOutputStream(manifestDirectory)){stream.write(1);}catch(IOException expected){committed=false;}
        check(!committed&&doc.readback().dirty&&doc.readback().savedDocumentRevision==savedBefore
            &&Arrays.equals(good,Files.readAllBytes(file.toPath())),"enclosing_manifest_write_failure_leaves_scene_dirty_last_good");
        byte[] corrupt=prepared.copyBytes();corrupt[0]^=1;Files.write(staged.toPath(),corrupt);
        check(!doc.acknowledgePreparedDocument(prepared,staged)&&doc.readback().dirty&&doc.readback().saveRevision==saveCount,"ack_rejects_mismatched_durable_source_bytes");
        String diagnostic=doc.documentSaveDiagnostic();
        check(diagnostic.contains("OWNER=")&&diagnostic.contains("REASON_CODE=")&&diagnostic.contains("INPUT_STATE=")&&diagnostic.contains("EXPECTED=")&&diagnostic.contains("ACTUAL=")&&diagnostic.contains("ACTION_TAKEN="),"save_failure_has_bounded_causal_diagnostic");
        check(doc.writePreparedDocument(prepared,staged)&&doc.acknowledgePreparedDocument(prepared,staged)
            &&!doc.readback().dirty&&doc.readback().saveRevision==saveCount+1,"explicit_ack_commits_only_captured_saved_revision");
        check(doc.acknowledgePreparedDocument(prepared,staged)&&doc.readback().saveRevision==saveCount+1,"same_snapshot_ack_idempotent");
        physics.edit(new byte[]{21});SolumColiseumController.PreparedDocument stale=doc.prepareDocument();
        physics.edit(new byte[]{22});byte[] priorStaged=Files.readAllBytes(staged.toPath());
        check(!doc.writePreparedDocument(stale,staged)&&!doc.acknowledgePreparedDocument(stale,staged)
            &&doc.readback().dirty&&Arrays.equals(priorStaged,Files.readAllBytes(staged.toPath())),"stale_snapshot_never_overwrites_or_cleans_newer_state");
        SolumColiseumController.PreparedDocument current=doc.prepareDocument();
        check(doc.writePreparedDocument(current,staged)&&doc.acknowledgePreparedDocument(current,staged),"new_snapshot_succeeds_after_stale_rejection");
        check(!doc.acknowledgePreparedDocument(stale,staged)&&doc.documentSaveDiagnostic().contains("SAVE_SNAPSHOT_SUPERSEDED"),"superseded_snapshot_cannot_replay_ack");
        SolumColiseumController foreign=SolumColiseumController.load(assets);
        check(!doc.writePreparedDocument(foreign.prepareDocument(),staged)&&!doc.acknowledgePreparedDocument(null,staged),"foreign_and_missing_snapshot_rejected");
        SolumColiseumController.PreparedDocument beforeOwnerSwap=doc.prepareDocument();
        doc.attachPhysicsDocumentOwner(new Physics());
        check(!doc.writePreparedDocument(beforeOwnerSwap,staged),"physics_owner_identity_change_invalidates_snapshot");doc.attachPhysicsDocumentOwner(physics);
        physics.changeDuringCapture=true;check(doc.prepareDocument()==null&&doc.documentSaveDiagnostic().contains("SAVE_PREPARE_STALE"),"mutation_during_capture_rejects_torn_document");physics.changeDuringCapture=false;
        File parentFile=new File(args[1],"not_a_directory");Files.write(parentFile.toPath(),new byte[]{1});
        SolumColiseumController.PreparedDocument forFailure=doc.prepareDocument();saveCount=doc.readback().saveRevision;
        check(!doc.writePreparedDocument(forFailure,new File(parentFile,"scene.json"))&&doc.readback().dirty&&doc.readback().saveRevision==saveCount,"atomic_write_failure_cannot_ack_scene");
        SolumColiseumController.Fixture editable=null;for(SolumColiseumController.Fixture fixture:doc.fixtures())if(fixture.editable){editable=fixture;break;}
        check(editable!=null&&doc.selectFixture(editable.id),"select_fixture_for_prepared_save_preview_guard");
        SolumColiseumController.PreparedDocument beforeDrag=doc.prepareDocument();
        check(doc.beginDrag()&&doc.prepareDocument()==null&&!doc.writePreparedDocument(beforeDrag,staged),"active_drag_fences_both_prepare_and_write");doc.cancelDrag();
        saveCount=doc.readback().saveRevision;
        check(doc.save(staged)&&doc.save(staged)&&doc.readback().saveRevision==saveCount+2&&!doc.readback().dirty,"legacy_save_preserves_success_and_per_write_save_revision");
        String priorDiagnostic=doc.documentSaveDiagnostic();SolumColiseumController.AutomationSandbox sandbox=doc.captureAutomationSandbox();
        check(!doc.acknowledgePreparedDocument(null,staged)&&!doc.documentSaveDiagnostic().equals(priorDiagnostic),"sandbox_probe_has_its_own_failure_diagnostic");
        check(doc.restoreAutomationSandbox(sandbox)&&doc.documentSaveDiagnostic().equals(priorDiagnostic)&&doc.automationSandboxMatches(sandbox),"sandbox_restores_document_save_diagnostics_exactly");
        SolumColiseumController.Fixture readonly=null;for(SolumColiseumController.Fixture fixture:doc.fixtures())if(!fixture.editable){readonly=fixture;break;}
        check(readonly!=null&&!doc.selectFixture(readonly.id)&&!doc.applyTransformCommand(new SolumColiseumController.TransformCommand("readonly-guard",readonly.id,doc.readback().revision,new SolumColiseumController.Transform(readonly.authoredTransform.x+.25f,readonly.authoredTransform.y,readonly.authoredTransform.z,readonly.authoredTransform.rotationX,readonly.authoredTransform.rotationY,readonly.authoredTransform.rotationZ,readonly.authoredTransform.scaleX,readonly.authoredTransform.scaleY,readonly.authoredTransform.scaleZ))).accepted,"user_cannot_mutate_readonly_fixture_after_internal_restore");
        ProjectSceneBridgeDeviceCheck.run(doc,physics,SolumColiseumController.load(assets),new File(args[1],"project_bridge"));
        System.out.println("DOCUMENT_ANDROID_CHECK=PASS checks="+checks+" solver=FAULT_INJECTION_ONLY UI=NOT_RUN");
        System.exit(0);
    }
}
