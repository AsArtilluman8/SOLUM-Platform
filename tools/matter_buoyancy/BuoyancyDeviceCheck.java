package com.solum.engine.physics;
import com.solum.engine.matter.*;
import java.nio.file.*;
import java.util.*;

/** Deterministic real Jolt execution, no visual/fps claims. */
public final class BuoyancyDeviceCheck {
    static int checks;
    static void check(boolean ok,String name){if(!ok)throw new AssertionError(name);++checks;System.out.println("PASS "+name);}
    static SolumPhysicsSceneBridge.RigidTransform pose(float x,float y,float angle){
        float s=(float)Math.sin(angle),c=(float)Math.cos(angle);
        return new SolumPhysicsSceneBridge.RigidTransform(new float[]{c,s,0,0,-s,c,0,0,0,0,1,0,x,y,0,1});
    }
    static SolumPhysicsSceneBridge.FixtureSpec spec(String id,float x,SolumMatterProfile p,float wall,boolean full,float angle){
        SolumPhysicsSceneBridge.BoxCollider shape=new SolumPhysicsSceneBridge.BoxCollider(.5f,.5f,.5f);
        SolumBuoyantBox buoy=new SolumBuoyantBox(wall,full,1000);
        double mass=buoy.properties(shape,p.densityKgM3)[0];
        return new SolumPhysicsSceneBridge.FixtureSpec(id,id+".renderer",SolumPhysicsSceneBridge.BodyKind.DYNAMIC,
            pose(x,0,angle),shape,p,SolumBodyMatterBinding.explicit(p,mass),buoy);
    }
    static void ticks(SolumJoltPhysicsBackend b,int n){for(int i=0;i<n;i++){b.step(1f/60);b.drainCommittedContacts();}}
    public static void main(String[] args){
        try{run(args);System.exit(0);}
        catch(Throwable failure){failure.printStackTrace(System.err);System.exit(2);}
    }
    static void run(String[] args)throws Exception{
        SolumMatterProfile oak=SolumMatterCatalog.require("solum.wood.oak.dry").profile;
        SolumMatterProfile steel=SolumMatterCatalog.require("solum.metal.steel").profile;
        SolumPhysicsSceneBridge.FixtureSpec[] specs={spec("wood",-4,oak,0,false,0),spec("steel",-1.4f,steel,0,false,0),
            spec("empty",1.4f,steel,.005f,false,0),spec("full",4,steel,.005f,true,0),spec("tilted",7,oak,0,false,.35f)};
        try(SolumJoltPhysicsBackend b=new SolumJoltPhysicsBackend()){
            check(b.isReady(),"native_world_ready");b.setFluidPlane(new SolumFluidPlane(0,1000,.5f,.05f));
            SolumPhysicsSceneBridge.FixtureSpec ground=SolumPhysicsSceneBridge.FixtureSpec.solidBox("floor","floor.renderer",
                SolumPhysicsSceneBridge.BodyKind.STATIC,pose(0,-3,0),new SolumPhysicsSceneBridge.BoxCollider(12,.1f,3),steel);
            b.createFixture(ground);
            SolumPhysicsSceneBridge.BodyRef[] bodies=new SolumPhysicsSceneBridge.BodyRef[specs.length];
            for(int i=0;i<specs.length;i++){
                byte[] encoded=SolumPhysicsFixtureCodec.encode(specs[i]);
                SolumPhysicsSceneBridge.FixtureSpec decoded=SolumPhysicsFixtureCodec.decode(encoded);
                check(Arrays.equals(encoded,SolumPhysicsFixtureCodec.encode(decoded)),"construction_codec_"+i);
                bodies[i]=b.createFixture(decoded);
                check(Math.abs(b.readActualBodyProperties(bodies[i])[0]-specs[i].dynamicMatterBinding.massKg)<.01,"actual_native_mass_"+i);
            }
            double[] initial=b.readFluidState(bodies[0]);
            check(Math.abs(initial[2]-.5)<1e-5&&Math.abs(initial[3]+4)<1e-5,"half_volume_and_world_cob");
            StringBuilder csv=new StringBuilder("tick,id,x,y,z,submerged,vy,angular_speed\n");
            double peakAngular=0;double[] lateVolume=new double[bodies.length];int lateSamples=0;
            for(int tick=1;tick<=1200;tick++){
                b.step(1f/60);b.drainCommittedContacts();
                if(tick%6==0){
                    for(int i=0;i<bodies.length;i++){
                        double[] s=b.readFluidState(bodies[i]);float[] m=b.readCommittedSnapshot(bodies[i]).transform.matrix;
                        csv.append(tick).append(',').append(i).append(',').append(m[12]).append(',').append(m[13]).append(',').append(m[14])
                            .append(',').append(s[2]).append(',').append(s[7]).append(',').append(s[9]).append('\n');
                        if(i==4)peakAngular=Math.max(peakAngular,s[9]);
                        if(tick>900)lateVolume[i]+=s[2];
                    }
                    if(tick>900)lateSamples++;
                }
            }
            Files.write(Paths.get(args[0],"trajectories.csv"),csv.toString().getBytes(java.nio.charset.StandardCharsets.UTF_8));
            double[] wood=b.readFluidState(bodies[0]),solid=b.readFluidState(bodies[1]),empty=b.readFluidState(bodies[2]),full=b.readFluidState(bodies[3]);
            // Quadratic drag permits decaying bobbing: compare mean displaced weight, not one phase.
            check(Math.abs(lateVolume[0]/lateSamples-.7)<.015&&Math.abs(wood[7])<.15,"wood_mean_equilibrium_70_percent");
            check(b.readCommittedSnapshot(bodies[1]).transform.matrix[13]<-2,"solid_steel_sank");
            check(Math.abs(lateVolume[2]/lateSamples-empty[0]/1000)<.015&&Math.abs(empty[7])<.15,"empty_sealed_steel_floats");
            check(b.readCommittedSnapshot(bodies[3]).transform.matrix[13]<-2,"full_sealed_steel_sank");
            check(solid[11]<1&&full[11]<1&&wood[11]>1&&empty[11]>1,"density_not_material_name_policy");
            check(peakAngular>.02&&b.readFluidState(bodies[4])[9]<.1,"buoyancy_torque_and_settling");
            b.setFluidPlane(null);ticks(b,300);
            check(b.readCommittedSnapshot(bodies[0]).transform.matrix[13]<-2,"disable_fluid_restores_dry_gravity");
            b.setFluidPlane(new SolumFluidPlane(0,1000,.5f,.05f));ticks(b,1200);
            check(b.readCommittedSnapshot(bodies[0]).transform.matrix[13]>-1,"reenable_wakes_submerged_body");
            b.destroyBody(bodies[0]);boolean rejected=false;
            try{b.readFluidState(bodies[0]);}catch(IllegalStateException expected){rejected=true;}
            check(rejected,"stale_body_generation_rejected");
            // Legacy SMB1 record remains readable: SMB2 non-buoyant adds exactly one false flag.
            byte[] legacy=SolumPhysicsFixtureCodec.encode(ground);legacy=Arrays.copyOf(legacy,legacy.length-1);legacy[7]=1;
            check(SolumPhysicsFixtureCodec.decode(legacy).buoyancy==null,"legacy_body_schema1_read");
            java.io.ByteArrayOutputStream oldBytes=new java.io.ByteArrayOutputStream();
            java.io.DataOutputStream old=new java.io.DataOutputStream(oldBytes);
            old.writeInt(0x534c5031);old.writeInt(1);old.writeUTF("DROP");old.writeUTF(steel.id);
            old.writeFloat(0);old.writeFloat(0);old.writeFloat(0);old.writeBoolean(true);old.writeBoolean(false);old.writeInt(2);
            SolumPhysicsSceneBridge.FixtureSpec dry=new SolumPhysicsSceneBridge.FixtureSpec("old_body","old_body.renderer",
                specs[1].bodyKind,specs[1].initialTransform,specs[1].collider,steel,specs[1].dynamicMatterBinding);
            for(SolumPhysicsSceneBridge.FixtureSpec body:new SolumPhysicsSceneBridge.FixtureSpec[]{ground,dry}){
                byte[] bytes=SolumPhysicsFixtureCodec.encode(body);bytes=Arrays.copyOf(bytes,bytes.length-1);bytes[7]=1;
                old.writeInt(bytes.length);old.write(bytes);
            }
            old.flush();SolumPhysicsLabAuthoring oldLab=SolumPhysicsLabAuthoring.decode(oldBytes.toByteArray());
            check(oldLab.fluid==null&&oldLab.bodies.size()==2&&oldLab.bodies.get(1).buoyancy==null,"legacy_lab_schema1_read");
        }
        System.out.println("BUOYANCY_DEVICE_PASS checks="+checks);
    }
}
