package com.solum.engine.vfx;

import android.content.res.AssetManager;
import com.google.android.filament.*;
import com.google.android.filament.gltfio.*;
import com.solum.engine.matter.*;
import com.solum.engine.physics.*;
import java.nio.ByteBuffer;
import java.util.ArrayList;

/** Review-set owner; borrows existing Filament glTF and C++ Matter/Jolt. */
final class PondTerraceScene implements AutoCloseable {
    private final Engine engine;
    private final Scene scene;
    private final UbershaderProvider provider;
    private final AssetLoader loader;
    private final ResourceLoader resources;
    private final SolumFilamentPhysicsTransformSink sink;
    final SolumJoltPhysicsBackend backend;
    final SolumPhysicsSceneBridge bridge;
    private final ArrayList<FilamentAsset> models=new ArrayList<>();
    private final ArrayList<SolumPhysicsSceneBridge.FixtureBinding> rings=new ArrayList<>();
    private final float[] model=new float[16];
    private final int[] ringInstances=new int[2];
    private final float[] lastY={Float.NaN,Float.NaN};

    PondTerraceScene(AssetManager mgr,Engine e,Scene sc,float level) throws Exception {
        engine=e;scene=sc;Gltfio.init();
        provider=new UbershaderProvider(e);
        loader=new AssetLoader(e,provider,EntityManager.get());
        resources=new ResourceLoader(e,true);
        backend=new SolumJoltPhysicsBackend();
        sink=new SolumFilamentPhysicsTransformSink(e);
        bridge=new SolumPhysicsSceneBridge(backend,sink,(contacts,generation,revision)->{});
        try {
            if(!backend.isReady())throw new IllegalStateException("TERRACE_JOLT_UNAVAILABLE");
            // Native Jolt angular drag is weighted by the submerged fraction;
            // a mostly-air ring needs higher drag than the former wet cube.
            backend.setFluidPlane(new SolumFluidPlane(level,1000,1.16f,4.5f));
            load(mgr,"terrace.glb");
            FilamentAsset chair=load(mgr,"chair.glb");
            Box chairBounds=chair.getBoundingBox();
            float[] b=chairBounds.getCenter(),r=chairBounds.getHalfExtent();
            float s=.94f/(2*r[1]);
            if(!Float.isFinite(s)||s<=0||s>10)throw new IllegalStateException("TERRACE_CHAIR_HEIGHT");
            TransformManager tm=e.getTransformManager();
            tm.setTransform(tm.getInstance(chair.getRoot()),
                new float[]{s,0,0,0, 0,s,0,0, 0,0,s,0, 5.5f-s*b[0],3.59f-s*(b[1]-r[1]),-7.95f-s*b[2],1});
            SolumMatterProfile pvc=new SolumMatterProfile("terrace.inflatable.pvc",1,1240,.53f,.11f,"authored review proxy");
            for(int i=0;i<2;i++){
                FilamentAsset ring=load(mgr,"ring"+i+".glb");
                // This support proxy has a hollow volume close to the tube's
                // volume; contacts are still box-envelope, not exact torus.
                SolumPhysicsSceneBridge.BoxCollider collider=new SolumPhysicsSceneBridge.BoxCollider(.64f,.099f,.64f);
                SolumBuoyantBox shell=new SolumBuoyantBox(.0010f,false,1000);
                double mass=shell.properties(collider,pvc.densityKgM3)[0];
                SolumBodyMatterBinding massBinding=SolumBodyMatterBinding.explicit(pvc,mass);
                float x=i==0?-1.35f:1.94f,z=i==0?1.75f:-1.30f;
                float y=level+.151f+i*.012f;
                float sin=i==0?.015f:-.012f,cos=(float)Math.sqrt(1-sin*sin);
                float[] pose={cos,sin,0,0,-sin,cos,0,0,0,0,1,0,x,y,z,1};
                SolumPhysicsSceneBridge.RigidTransform rigid=new SolumPhysicsSceneBridge.RigidTransform(pose);
                String id="terrace.ring."+i;
                SolumPhysicsSceneBridge.FixtureBinding binding=bridge.createFixture(
                    new SolumPhysicsSceneBridge.FixtureSpec(id,id,SolumPhysicsSceneBridge.BodyKind.DYNAMIC,rigid,collider,pvc,massBinding,shell));
                rings.add(binding);
                sink.registerOwnedFixture(binding,ring.getRoot());
                ringInstances[i]=tm.getInstance(ring.getRoot());
                tm.setTransform(ringInstances[i],pose);
            }
            System.out.println("TERRACE_SCENE=TEXTURED_GLTF RINGS=2 NATIVE_BODY_SHAPE=HOLLOW_BOX_PROXY POLYHAVEN=false");
        } catch(Exception failure){close();throw failure;}
    }

    void bindWaterContacts(MaterialInstance water){
        TransformManager tm=engine.getTransformManager();
        for(int i=0;i<rings.size();i++){
            tm.getWorldTransform(ringInstances[i],model);
            float y=model[13];
            // No secondary solver or scripted rotation: use the pose already
            // committed by Matter. Two small uniforms and one reused matrix.
            float motion=Float.isNaN(lastY[i])?0:Math.min(1,Math.abs(y-lastY[i])*32);
            lastY[i]=y;
            water.setParameter(i==0?"floatContactA":"floatContactB",model[12],model[14],y,motion);
        }
    }

    private FilamentAsset load(AssetManager mgr,String name)throws Exception {
        byte[] bytes=OceanBenchmark.bytes(mgr,"env/p63/terrace/"+name);
        if(bytes.length<=24||bytes.length>8*1024*1024)throw new IllegalStateException("TERRACE_GLB_BUDGET:"+name);
        ByteBuffer data=ByteBuffer.allocateDirect(bytes.length);data.put(bytes).flip();
        FilamentAsset asset=loader.createAsset(data);
        if(asset==null)throw new IllegalStateException("TERRACE_GLB_REJECT:"+name);
        models.add(asset);
        resources.loadResources(asset);asset.releaseSourceData();
        scene.addEntities(asset.getEntities());
        return asset;
    }

    void trace(int frame){
        TransformManager tm=engine.getTransformManager();
        for(int i=0;i<rings.size();i++){
            double[] wet=backend.readFluidState(rings.get(i).body);
            tm.getWorldTransform(ringInstances[i],model);
            System.out.println("TERRACE_FLOAT frame="+frame+" slot="+i+" mass_kg="+wet[0]+
                " displaced_m3="+wet[2]+" world_y="+model[13]+" tick="+(long)wet[10]+
                " angular_rad_s="+wet[9]+" yaw_deg="+Math.toDegrees(Math.atan2(-model[2],model[0])));
        }
    }

    @Override public void close(){
        for(SolumPhysicsSceneBridge.FixtureBinding ring:rings)bridge.removeFixture(ring.stableId);
        backend.close();
        for(FilamentAsset a:models){scene.removeEntities(a.getEntities());loader.destroyAsset(a);}
        resources.destroy();loader.destroy();provider.destroyMaterials();provider.destroy();
    }
}
