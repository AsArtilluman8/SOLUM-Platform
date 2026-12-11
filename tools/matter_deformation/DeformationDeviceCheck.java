package com.solum.engine.physics;
import com.solum.engine.matter.*;
import java.io.*;
import java.nio.*;
import java.nio.file.*;

/** Actual collisions, fixed-step solver and C++ constitutive state, not visual inference. */
public final class DeformationDeviceCheck {
    static int checks;
    static void check(boolean ok,String name){if(!ok)throw new AssertionError(name);checks++;System.out.println("PASS "+name);}
    static SolumPhysicsSceneBridge.RigidTransform pose(float x,float y,float z){
        return new SolumPhysicsSceneBridge.RigidTransform(new float[]{1,0,0,0,0,1,0,0,0,0,1,0,x,y,z,1});
    }
    public static void main(String[] args){try{run(args);System.exit(0);}catch(Throwable e){e.printStackTrace();System.exit(2);}}
    static void run(String[] args)throws Exception{
        boolean calibration=args.length>1&&args[1].equals("--calibrate");
        SolumMatterProfile contact=SolumMatterCatalog.require("solum.stone").profile;
        try(SolumJoltPhysicsBackend b=new SolumJoltPhysicsBackend()){
            b.createFixture(SolumPhysicsSceneBridge.FixtureSpec.solidBox("floor","floor.visual",
                SolumPhysicsSceneBridge.BodyKind.STATIC,pose(0,0,0),new SolumPhysicsSceneBridge.BoxCollider(6,.1f,4),contact));
            SolumPhysicsSceneBridge.BodyRef[] panels=new SolumPhysicsSceneBridge.BodyRef[3],shots=new SolumPhysicsSceneBridge.BodyRef[3];
            int[] cells=new int[3];
            for(int i=0;i<3;i++){
                float x=(i-1)*2.2f;SolumDeformablePanelSpec spec=SolumDeformablePanelSpec.example(i,x,2.4f,0);
                if(calibration&&i==2){double[] p=spec.nativeProfile();p[4]=10;p[5]=20;
                    spec=new SolumDeformablePanelSpec(p,spec.cells,spec.width,spec.x,spec.y,spec.z);}
                panels[i]=b.createPanel(spec);
                cells[i]=spec.cells;
                shots[i]=b.createFixture(new SolumPhysicsSceneBridge.FixtureSpec("shot"+i,"shot.visual"+i,SolumPhysicsSceneBridge.BodyKind.DYNAMIC,
                    pose(x,.3f,2),new SolumPhysicsSceneBridge.BoxCollider(.18f,.18f,.18f),contact,SolumBodyMatterBinding.explicit(contact,4)));
                b.scheduleLaunch(shots[i],pose(x,2.4f,.20f),0,0,-.5f,30);
                b.scheduleLaunch(shots[i],pose(x,2.4f,.20f),0,0,-36,270);
                ByteArrayOutputStream data=new ByteArrayOutputStream();spec.write(new DataOutputStream(data));
                SolumDeformablePanelSpec clone=SolumDeformablePanelSpec.read(new DataInputStream(new ByteArrayInputStream(data.toByteArray())));
                check(clone.cells==spec.cells&&clone.width==spec.width&&clone.separable==spec.separable,"panel_recipe_roundtrip_"+i);
            }
            double[] weakPeak=new double[3],strongPeak=new double[3];double[][] weak=new double[3][],end=new double[3][];
            double weakStrain=0,strongStrain=0;
            StringBuilder csv=new StringBuilder("tick,panel,max_z,plastic_angle,broken,pin_error,max_speed,mass,kinetic,plastic_work,bending_strain,weld_residual\n");
            for(int tick=1;tick<=720;tick++){
                b.step(1f/60);b.drainCommittedContacts();
                if(calibration){double strain=b.readPanelStatistics(panels[2])[8];
                    if(tick<270)weakStrain=Math.max(weakStrain,strain);else strongStrain=Math.max(strongStrain,strain);}
                if(tick%6==0){
                    for(int i=0;i<3;i++){
                        double[] s=b.readPanelStatistics(panels[i]);
                        for(double value:s)if(!Double.isFinite(value))throw new AssertionError("nonfinite");
                        if(tick<270)weakPeak[i]=Math.max(weakPeak[i],s[0]);else strongPeak[i]=Math.max(strongPeak[i],s[0]);
                        csv.append(tick).append(',').append(i);for(double value:s)csv.append(',').append(value);csv.append('\n');
                        if(tick==264)weak[i]=s;if(tick==720)end[i]=s;
                    }
                }
                if(tick==24)for(int i=0;i<3;i++)check(b.readPanelStatistics(panels[i])[0]<1e-4,"no_load_planar_"+i);
            }
            Files.write(Paths.get(args[0],"trajectories.csv"),csv.toString().getBytes(java.nio.charset.StandardCharsets.UTF_8));
            for(int i=0;i<3;i++)System.out.println("RESULT "+i+" weakPeak="+weakPeak[i]+" weak="+java.util.Arrays.toString(weak[i])+" strongPeak="+strongPeak[i]+" end="+java.util.Arrays.toString(end[i]));
            if(calibration){System.out.println("CALIBRATION_BENDING_STRAIN weak="+weakStrain+" strong="+strongStrain);return;}
            for(int i=0;i<3;i++){
                check(end[i][3]<1e-5,"clamps_fixed_"+i);
                check(end[i][6]<10000&&strongPeak[i]<5,"energy_and_displacement_bounded_"+i);
                ByteBuffer vertices=ByteBuffer.allocateDirect(cells[i]*cells[i]*18*4).order(ByteOrder.nativeOrder());b.writePanelVertices(panels[i],vertices);
                FloatBuffer f=vertices.asFloatBuffer();while(f.hasRemaining())if(!Float.isFinite(f.get()))throw new AssertionError("mesh_nonfinite");
                check(true,"native_mesh_finite_"+i);
                ByteBuffer shaded=ByteBuffer.allocateDirect(cells[i]*cells[i]*42*4).order(ByteOrder.nativeOrder());
                b.writePanelVertices(panels[i],shaded);FloatBuffer vf=shaded.asFloatBuffer();boolean normals=true;
                if(i==1){byte[] raw=new byte[shaded.capacity()];shaded.get(raw);shaded.rewind();
                    Files.write(Paths.get(args[0],"metal_position_tangents.bin"),raw);}
                while(vf.hasRemaining()){
                    float x=vf.get(),y=vf.get(),z=vf.get(),qx=vf.get(),qy=vf.get(),qz=vf.get(),qw=vf.get();
                    double norm=qx*qx+qy*qy+qz*qz+qw*qw;
                    normals&=Float.isFinite(x)&&Float.isFinite(y)&&Float.isFinite(z)&&Math.abs(norm-1)<1e-4&&qw>0;
                }
                check(normals,"native_shading_frames_unit_finite_"+i);
            }
            check(weakPeak[0]>.003&&end[0][0]<.025&&end[0][2]==0,"elastic_recovers");
            check(weak[2][2]==0,"weak_brittle_survives");
            check(weak[1][0]<.002&&weak[1][1]<.001,"weak_metal_no_significant_permanent_dent");
            check(end[1][1]>.005&&end[1][0]>weak[1][0]+.01&&end[1][2]==0,"strong_permanent_dent");
            check(end[2][2]>0&&end[2][10]>0,"strong_brittle_detaches_material");
            b.destroyBody(panels[0]);boolean stale=false;try{b.readPanelStatistics(panels[0]);}catch(IllegalStateException expected){stale=true;}
            check(stale,"stale_panel_ref_rejected");
        }
        System.out.println("DEFORMATION_DEVICE_PASS checks="+checks);
    }
}
