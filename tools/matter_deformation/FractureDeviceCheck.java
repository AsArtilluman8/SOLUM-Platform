package com.solum.engine.physics;
import com.solum.engine.matter.*;
import java.nio.*;
import java.nio.file.*;
import java.util.*;

/** Source contact -> procedural solid volumes -> actual Jolt bodies. No visual-only proof. */
public final class FractureDeviceCheck {
    static int checks;
    static void check(boolean ok,String label){if(!ok)throw new AssertionError(label);checks++;System.out.println("PASS "+label);}
    static SolumPhysicsSceneBridge.RigidTransform pose(float x,float y,float z){return new SolumPhysicsSceneBridge.RigidTransform(
        new float[]{1,0,0,0,0,1,0,0,0,0,1,0,x,y,z,1});}
    public static void main(String[]args){try{run(args);System.exit(0);}catch(Throwable t){t.printStackTrace();System.exit(2);}}
    static void run(String[]args)throws Exception{
        boolean failed=false;StringBuilder csv=new StringBuilder("profile,tick,stats\n");
        SolumMatterProfile contact=SolumMatterCatalog.require("solum.stone").profile;
        for(int kind=0;kind<3;kind++)try(SolumJoltPhysicsBackend backend=new SolumJoltPhysicsBackend()){
            double[] profile=SolumJoltPhysicsBackend.fractureExample(kind);
            SolumFractureSlabSpec spec=SolumFractureSlabSpec.example(kind,0,2.2f,0,42);
            SolumJoltPhysicsBackend.FractureRef ref=backend.createFractureSlab(spec);
            backend.createFixture(SolumPhysicsSceneBridge.FixtureSpec.solidBox("floor","floor.visual",SolumPhysicsSceneBridge.BodyKind.STATIC,
                pose(0,0,0),new SolumPhysicsSceneBridge.BoxCollider(4,.1f,4),contact));
            SolumPhysicsSceneBridge.BodyRef shot=backend.createFixture(new SolumPhysicsSceneBridge.FixtureSpec("shot","shot.visual",SolumPhysicsSceneBridge.BodyKind.DYNAMIC,
                pose(0,.3f,3),new SolumPhysicsSceneBridge.BoxCollider(.18f,.18f,.18f),contact,SolumBodyMatterBinding.explicit(contact,4)));
            backend.scheduleLaunch(shot,pose(0,2.2f,(float)(.20+profile[1]/2)),0,0,-.5f,30);
            backend.scheduleLaunch(shot,pose(0,2.2f,.60f),0,0,-36,120);
            for(int tick=1;tick<=360;tick++){
                backend.step(1f/60);backend.drainCommittedContacts();double[] stats=backend.readFractureStatistics(ref);
                if(tick%6==0)csv.append(kind).append(',').append(tick).append(',').append(Arrays.toString(stats)).append('\n');
                if(tick==24)check(stats[0]==0&&stats[1]==0&&stats[10]==36,"no_pregenerated_fragments_"+kind);
                if(tick==114)check(stats[0]==0&&stats[1]==0&&stats[5]>0&&stats[5]<profile[2],"weak_actual_contact_keeps_source_"+kind);
            }
            double[] result=backend.readFractureStatistics(ref);System.out.println("FRACTURE_RESULT "+kind+" "+Arrays.toString(result));
            check(result[0]==1&&result[8]==1&&result[4]>=120&&result[4]<135,"strong_actual_contact_commits_"+kind);
            check(result[1]>=4&&result[1]<=24&&result[2]>0,"irregular_convex_bodies_"+kind);
            check(Math.abs(result[3]-1.6*1.6*profile[0]*profile[1])<.001,"all_fragment_mass_preserved_"+kind);
            check(result[7]<1.6&&result[6]<25,"fragments_really_fall_bounded_"+kind);
            check(result[14]>0&&result[14]<=result[16]+1e-5&&result[15]<=result[17]+1e-5,"release_bounded_by_measured_loss_"+kind);
            ByteBuffer mesh=ByteBuffer.allocateDirect(SolumJoltPhysicsBackend.fractureVertexBudget()*28).order(ByteOrder.nativeOrder());
            backend.writeFractureVertices(ref,mesh);FloatBuffer floats=mesh.asFloatBuffer();while(floats.hasRemaining())if(!Float.isFinite(floats.get()))throw new AssertionError("nonfinite_mesh");
            check(result[10]>36&&result[10]<=SolumJoltPhysicsBackend.fractureVertexBudget(),"closed_native_render_mesh_"+kind);
            double volume=0;
            for(int vertex=0;vertex<(int)result[10];vertex+=3){int a=vertex*7,b=a+7,c=b+7;
                double ax=floats.get(a),ay=floats.get(a+1),az=floats.get(a+2);
                double bx=floats.get(b),by=floats.get(b+1),bz=floats.get(b+2);
                double cx=floats.get(c),cy=floats.get(c+1),cz=floats.get(c+2);
                volume+=(ax*(by*cz-bz*cy)+ay*(bz*cx-bx*cz)+az*(bx*cy-by*cx))/6;
            }
            double expectedVolume=1.6*1.6*profile[1];
            check(Math.abs(volume-expectedVolume)<expectedVolume*.001,"render_solid_volume_matches_mass_"+kind);
            try(SolumJoltPhysicsBackend other=new SolumJoltPhysicsBackend()){
                boolean rejected=false;try{other.readFractureStatistics(ref);}catch(IllegalStateException expected){rejected=true;}
                check(rejected,"cross_world_ref_rejected_"+kind);
            }
            backend.destroyFractureSlab(ref);boolean stale=false;try{backend.readFractureStatistics(ref);}catch(IllegalStateException expected){stale=true;}
            check(stale,"stale_fracture_ref_rejected_"+kind);
        }catch(Throwable error){failed=true;System.out.println("PROFILE_FAILURE "+kind);error.printStackTrace();}
        Files.write(Paths.get(args[0],"trajectories.csv"),csv.toString().getBytes(java.nio.charset.StandardCharsets.UTF_8));
        try(SolumJoltPhysicsBackend backend=new SolumJoltPhysicsBackend()){
            SolumJoltPhysicsBackend.FractureRef ref=backend.createFractureSlab(SolumFractureSlabSpec.example(0,0,2.2f,0,42));
            for(int i=0;i<61;i++)backend.createFixture(SolumPhysicsSceneBridge.FixtureSpec.solidBox("budget"+i,"budget.visual"+i,
                SolumPhysicsSceneBridge.BodyKind.STATIC,pose(10+i*.3f,0,0),new SolumPhysicsSceneBridge.BoxCollider(.1f,.1f,.1f),contact));
            SolumPhysicsSceneBridge.BodyRef shot=backend.createFixture(new SolumPhysicsSceneBridge.FixtureSpec("budgetshot","budgetshot.visual",SolumPhysicsSceneBridge.BodyKind.DYNAMIC,
                pose(0,2.2f,.6f),new SolumPhysicsSceneBridge.BoxCollider(.18f,.18f,.18f),contact,SolumBodyMatterBinding.explicit(contact,4)));
            backend.scheduleLaunch(shot,pose(0,2.2f,.6f),0,0,-36,1);
            for(int tick=1;tick<=12;tick++)backend.step(1f/60);
            double[] state=backend.readFractureStatistics(ref);
            check(state[0]==0&&state[1]==0&&state[8]==12&&state[10]==36,"body_budget_keeps_original_source");
            check(backend.status().contains("ROLLBACK_NEW_BODIES_KEEP_SOURCE"),"fallback_has_causal_owner_receipt");
            backend.createFixture(SolumPhysicsSceneBridge.FixtureSpec.solidBox("afterrollback","afterrollback.visual",SolumPhysicsSceneBridge.BodyKind.STATIC,
                pose(35,0,0),new SolumPhysicsSceneBridge.BoxCollider(.1f,.1f,.1f),contact));
            check(true,"partial_prepared_body_was_released");
        }catch(Throwable error){failed=true;error.printStackTrace();}
        if(failed)throw new AssertionError("INDEPENDENT_FRACTURE_FAILURES_COLLECTED");
        System.out.println("FRACTURE_DEVICE_PASS checks="+checks);
    }
}
