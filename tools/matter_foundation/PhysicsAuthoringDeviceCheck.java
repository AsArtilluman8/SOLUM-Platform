package com.solum.engine.physics;

import android.content.res.AssetManager;
import com.google.android.filament.*;
import java.util.Arrays;
import java.io.ByteArrayOutputStream;
import java.io.DataOutputStream;

/** Bounded real Filament/Jolt authoring roundtrip; no screenshot/UI/FPS claim. */
public final class PhysicsAuthoringDeviceCheck {
    static int checks;
    static void check(boolean ok,String name){if(!ok)throw new AssertionError(name);checks++;System.out.println("PASS "+name);}
    // Historical v3 fixture producer: no new semantics,only the documented old wire.
    static byte[] legacyV3(SolumPhysicsLabAuthoring r)throws Exception{
        ByteArrayOutputStream bytes=new ByteArrayOutputStream();DataOutputStream out=new DataOutputStream(bytes);
        out.writeInt(0x534c5031);out.writeInt(3);out.writeUTF(r.scenario);out.writeUTF(r.profileId);
        out.writeFloat(r.x);out.writeFloat(r.groundY);out.writeFloat(r.z);out.writeBoolean(r.spawned);out.writeBoolean(r.debug);
        out.writeBoolean(r.fluid!=null);if(r.fluid!=null){out.writeDouble(r.fluid.surfaceY);out.writeDouble(r.fluid.densityKgM3);out.writeFloat(r.fluid.linearDrag);out.writeFloat(r.fluid.angularDrag);}
        out.writeInt(r.panels.size());for(SolumDeformablePanelSpec panel:r.panels)panel.write(out);
        out.writeInt(r.bodies.size());for(SolumPhysicsSceneBridge.FixtureSpec body:r.bodies){byte[] raw=SolumPhysicsFixtureCodec.encode(body);out.writeInt(raw.length);out.write(raw);}
        out.flush();return bytes.toByteArray();
    }
    public static void main(String[] args){try{run(args);System.exit(0);}catch(Throwable error){error.printStackTrace();System.exit(2);}}
    static void run(String[] args)throws Exception{
        AssetManager assets=AssetManager.class.getDeclaredConstructor().newInstance();
        AssetManager.class.getMethod("addAssetPath",String.class).invoke(assets,args[0]);
        if(args.length>1)AssetManager.class.getMethod("addAssetPath",String.class).invoke(assets,args[1]);
        Filament.init();Engine engine=Engine.create(Engine.Backend.VULKAN);Scene scene=engine.createScene();
        System.out.println("BACKEND_REQUESTED=VULKAN BACKEND_ACTUAL="+engine.getBackend());
        try{
            for(SolumP3PhysicsLabFixtureGroup.Scenario scenario:SolumP3PhysicsLabFixtureGroup.Scenario.values()){
                SolumP3PhysicsLabFixtureGroup source=new SolumP3PhysicsLabFixtureGroup(assets,engine,scene,0,1.25f,6,scenario);
                SolumP3PhysicsLabFixtureGroup restored=null;
                try{
                    SolumP3PhysicsLabFixtureGroup.Readback spawn=source.spawn(0);
                    check(spawn.spawned,"source_spawn_"+scenario+" reason="+spawn.reason);
                    if(scenario!=SolumP3PhysicsLabFixtureGroup.Scenario.WATER){
                        source.cycleProfile(0);source.cycleProfile(0); // oak, native catalogue
                    }
                    SolumPhysicsLabAuthoring original=source.captureAuthoring();
                    check(original.profileId.equals("solum.wood.oak.dry")&&original.bodies.size()>=2,"capture_bodies_matter_"+scenario);
                    byte[] bytes=original.encode();
                    SolumPhysicsLabAuthoring decoded=SolumPhysicsLabAuthoring.decode(bytes);
                    check(Arrays.equals(bytes,decoded.encode()),"binary_recipe_roundtrip_"+scenario);
                    if(original.fractures.isEmpty())
                        check(Arrays.equals(bytes,SolumPhysicsLabAuthoring.decode(legacyV3(original)).encode()),"legacy_v3_recipe_preserved_"+scenario);
                    boolean malformed=false;
                    try{SolumPhysicsLabAuthoring.decode(Arrays.copyOf(bytes,bytes.length-1));}catch(java.io.IOException expected){malformed=true;}
                    check(malformed&&source.readback().spawned,"truncated_document_keeps_source_"+scenario);
                    restored=SolumP3PhysicsLabFixtureGroup.prepareAuthoring(assets,engine,scene,decoded,0);
                    SolumP3PhysicsLabFixtureGroup.Readback state=restored.readback();
                    check(state.spawned&&!state.running&&state.renderLayerCommitted
                        &&state.visibleFixtureCount==source.readback().visibleFixtureCount
                        &&Math.abs(state.actualMassKg-state.requestedMassKg)<.01
                        &&Math.abs(state.actualFriction-.55)<.0001,"restored_real_jolt_filament_"+scenario);
                    check(source.readback().spawned,"old_group_retained_while_candidate_prepared_"+scenario);
                    source.toggleRun(0);
                    boolean rejected=false;try{source.captureAuthoring();}catch(IllegalStateException expected){rejected=true;}
                    check(rejected,"running_save_rejected_"+scenario);source.toggleRun(0);
                    // Resume only the candidate for a small deterministic run; no full scene rendering.
                    restored.toggleRun(0);for(int tick=1;tick<=120;tick++)restored.advanceInsideAcceptedFrame(tick*16_666_667L);
                    check(restored.readback().fixedTicks>=119&&restored.readback().transformWrites>0,"restored_physics_executes_"+scenario);
                    if(scenario==SolumP3PhysicsLabFixtureGroup.Scenario.FRACTURE){
                        check(original.fractures.size()==1&&decoded.fractures.size()==1,"fracture_recipe_preserved");
                        double[] stats=restored.fractureStatistics();
                        check(stats[0]==1&&restored.panelUploads()>0,"same_world_contact_breaks_and_uploads_fragments");
                    }
                    restored.toggleRun(2_000_000_000L);
                    long pausedTicks=restored.readback().fixedTicks;
                    restored.advanceInsideAcceptedFrame(2_100_000_000L);
                    check(restored.readback().fixedTicks==pausedTicks,"paused_no_solver_step_"+scenario);
                    check(restored.reset(0).spawned&&!restored.readback().running,"reset_recreates_paused_"+scenario);
                    if(scenario==SolumP3PhysicsLabFixtureGroup.Scenario.FRACTURE)
                        check(restored.fractureStatistics()[0]==0,"reset_discards_old_fragments");
                }finally{if(restored!=null)restored.close();source.close();}
            }
        }finally{engine.flushAndWait();engine.destroyScene(scene);engine.destroy();}
        System.out.println("PHYSICS_AUTHORING_ANDROID=PASS checks="+checks+" renderer=Filament backend=VULKAN UI=NOT_RUN image=NOT_CAPTURED");
        System.exit(0);
    }
}
