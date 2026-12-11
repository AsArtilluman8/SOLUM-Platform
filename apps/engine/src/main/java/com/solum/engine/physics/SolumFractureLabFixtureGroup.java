package com.solum.engine.physics;
import android.content.res.AssetManager;
import com.google.android.filament.*;
import com.solum.engine.matter.*;
import java.io.*;
import java.nio.*;
import java.util.*;

/** Bounded SOURCE/runtime consumer of the shared native fracture API; no simulation formulas in Java. */
public final class SolumFractureLabFixtureGroup implements AutoCloseable {
    private final Engine engine;
    private final Scene scene;
    private final SolumJoltPhysicsBackend backend=new SolumJoltPhysicsBackend();
    private final List<SolumFilamentDeformablePanel> views=new ArrayList<>();
    private final SolumMatterProfile contact=SolumMatterCatalog.require("solum.stone").profile;
    private Material material;
    private SolumJoltPhysicsBackend.FractureRef slab;
    private boolean closed;
    public SolumFractureLabFixtureGroup(AssetManager assets,Engine engine,Scene scene,int profile){
        this.engine=engine;this.scene=scene;
        try{
            ByteArrayOutputStream bytes=new ByteArrayOutputStream();
            try(InputStream in=assets.open("env/p63/solum_deformation_panel_v1.filamat")){
                byte[] scratch=new byte[16384];int count;
                while((count=in.read(scratch))!=-1){if(bytes.size()+count>1024*1024)throw new IllegalArgumentException("FRACTURE_MATERIAL_BUDGET");bytes.write(scratch,0,count);}
            }
            byte[] raw=bytes.toByteArray();ByteBuffer buffer=ByteBuffer.allocateDirect(raw.length);buffer.put(raw).flip();
            material=new Material.Builder().payload(buffer,buffer.remaining()).build(engine);
            SolumFractureSlabSpec spec=SolumFractureSlabSpec.example(profile,0,3.35f,6,42);
            slab=backend.createFractureSlab(spec);
            float[][] colors={{.40f,.61f,.68f},{.46f,.43f,.39f},{.43f,.23f,.10f}};
            views.add(SolumFilamentDeformablePanel.fracture(engine,scene,backend,slab,spec,material,colors[profile]));
            box("floor",false,0,1.25f,6,3,.1f,3,new float[]{.25f,.28f,.32f});
            for(int side=0;side<2;side++){
                float sign=side==0?-1:1;
                box("vertical"+side,false,sign*.84f,3.35f,5.94f,.025f,.85f,.04f,new float[]{.23f,.25f,.28f});
                box("horizontal"+side,false,0,3.35f+sign*.84f,5.94f,.86f,.025f,.04f,new float[]{.23f,.25f,.28f});
                box("leg"+side,false,sign*.84f,1.94f,5.94f,.025f,.59f,.04f,new float[]{.23f,.25f,.28f});
            }
            SolumPhysicsSceneBridge.BodyRef shot=box("shot",true,0,3.35f,7.4f,.18f,.18f,.18f,new float[]{.17f,.48f,.65f});
            backend.scheduleLaunch(shot,pose(0,3.35f,7.4f),0,0,-36,1);
        }catch(Exception|Error e){close();throw new IllegalStateException("OWNER=FractureLab;REASON_CODE=CREATE_REJECTED;INPUT_STATE=profile_"+profile+
            ";EXPECTED=owned_native_scene;ACTUAL="+e.getClass().getSimpleName()+";ACTION_TAKEN=RELEASE_NEW_SCENE",e);}
    }
    private static SolumPhysicsSceneBridge.RigidTransform pose(float x,float y,float z){return new SolumPhysicsSceneBridge.RigidTransform(
        new float[]{1,0,0,0,0,1,0,0,0,0,1,0,x,y,z,1});}
    private SolumPhysicsSceneBridge.BodyRef box(String id,boolean dynamic,float x,float y,float z,float hx,float hy,float hz,float[] color){
        SolumPhysicsSceneBridge.BodyRef body=backend.createFixture(new SolumPhysicsSceneBridge.FixtureSpec("fracture."+id,"fracture.visual."+id,
            dynamic?SolumPhysicsSceneBridge.BodyKind.DYNAMIC:SolumPhysicsSceneBridge.BodyKind.STATIC,pose(x,y,z),
            new SolumPhysicsSceneBridge.BoxCollider(hx,hy,hz),contact,dynamic?SolumBodyMatterBinding.explicit(contact,4):null));
        views.add(SolumFilamentDeformablePanel.rigidBox(engine,scene,backend,body,material,color));return body;
    }
    public void advance(int frame){
        if(frame>0){backend.step(1f/60);backend.drainCommittedContacts();}
        for(SolumFilamentDeformablePanel view:views)view.update();
    }
    public double[] statistics(){return backend.readFractureStatistics(slab);}
    public long unavailableSlots(){long n=0;for(SolumFilamentDeformablePanel v:views)n+=v.unavailableSlots;return n;}
    public long uploads(){long n=0;for(SolumFilamentDeformablePanel v:views)n+=v.uploads;return n;}
    @Override public void close(){if(closed)return;closed=true;
        for(SolumFilamentDeformablePanel view:views)view.close();views.clear();
        backend.close();if(material!=null){engine.destroyMaterial(material);material=null;}
    }
}
