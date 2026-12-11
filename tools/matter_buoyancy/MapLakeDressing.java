package com.solum.engine.vfx;

import android.content.res.AssetManager;
import com.google.android.filament.*;
import com.google.android.filament.gltfio.*;
import com.solum.engine.physics.*;
import java.nio.ByteBuffer;
import java.util.ArrayList;
import java.util.Random;

/** Cold, fixed asset placements for the Water Preview map's lake zone. */
final class MapLakeDressing implements AutoCloseable {
    private final Engine engine;
    private final Scene scene;
    private final AssetManager assets;
    private final UbershaderProvider materials;
    private final AssetLoader loader;
    private final ResourceLoader resources;
    private final ArrayList<FilamentAsset> models=new ArrayList<>();
    private final ArrayList<WindPlant> plants=new ArrayList<>();
    private final ArrayList<Integer> shoreLights=new ArrayList<>(8);
    private MaterialInstance lanternGlass;
    private final float[] scratch=new float[16];
    private final boolean cinematic;
    private SolumJoltPhysicsBackend boatBackend;
    private SolumPhysicsSceneBridge boatBridge;
    private SolumPhysicsSceneBridge.FixtureBinding boatBinding;
    private LakeSunDust sunDust;
    private int boatPivot, boatTransform;

    MapLakeDressing(AssetManager mgr,Engine e,Scene s,OceanBenchmark bed,float waterY,boolean cinematic)throws Exception {
        assets=mgr;engine=e;scene=s;Gltfio.init();
        this.cinematic=cinematic;
        materials=new UbershaderProvider(e);
        loader=new AssetLoader(e,materials,EntityManager.get());
        resources=new ResourceLoader(e,true); // JPEG/PNG and KTX2 providers in pinned GLTFIO
        try {
            FilamentAsset pier=load("landing",null);
            FilamentAsset boat=load("speedboat",null);
            if(cinematic){
                // Tevy jetty's source Y=0 is its design waterline.
                place(pier.getRoot(),18.76f,waterY-.12f,-.42f,.90f,1.5708f,pier.getBoundingBox(),true);
                bindBoat(boat,waterY);
                cinematicGroves(bed,waterY);
                shoreLanterns(bed,waterY);
                sunDust=new LakeSunDust(assets,engine,scene,bed,waterY);
                System.out.println("WATER_MAP_DRESSING ZONE=lake_wake TREE_SPECIES=5 BOAT=JOLT_DYNAMICS SHADE=GRAVEL_GRASS_LOCAL_MASKS");
                return;
            }
            // Cold waterline placement only. No artificial V wake and no
            // claim of hull hydrodynamics or physical mooring in this still.
            place(boat.getRoot(),13.4f,waterY-.25f,-3.15f,.57f,1.66f,boat.getBoundingBox());
            grove(bed,"spruce",new float[][]{
                {-30,-26},{-25,-31},{-21,-30},{-15,-30},{-13,-26},
                {-6,-28},{0,-31},{5,-26},{9,-25},{13,-24},{16,-21},
                {22,-16},{24,-10},{25,2},{28,8},{-34,-19},{-35,-13},{-33,2}
            },.43f,.69f,702);
            Random rng=new Random(16619);
            float[][] flock=new float[60][2];
            for(int i=0;i<flock.length;i++){
                int col=i%15,row=i/15;
                flock[i][0]=-48+col*5.5f+(rng.nextFloat()-.5f)*4.1f;
                flock[i][1]=-32-row*6.3f+(rng.nextFloat()-.5f)*5.3f;
            }
            grove(bed,"pine",flock,.48f,.92f,57198);
            System.out.println("WATER_MAP_DRESSING ZONE=lake_wake TREE_COUNT=78 BOAT=STATIC_DOCKED GLTF_SOURCE_V1=true");
        }catch(Exception failure){close();throw failure;}
    }

    private void cinematicGroves(OceanBenchmark bed,float waterY)throws Exception {
        grove(bed,"spruce",new float[][]{
            {-29,-26},{-25,-32},{-19,-26},{-15,-30},{-8,-27},{5,-30},{9,-27},{14,-23},
            {20,-17},{25,0},{27,9},{-34,-19}
        },.36f,.68f,197);
        Random random=new Random(16619);
        float[][] distant=new float[44][2];
        for(int i=0;i<distant.length;i++){
            int col=i%11,row=i/11;
            distant[i][0]=-41+col*7.2f+(random.nextFloat()-.5f)*6.3f;
            distant[i][1]=-36-row*6.6f+(random.nextFloat()-.5f)*6.1f;
        }
        grove(bed,"pine",distant,.41f,.86f,794);
        grove(bed,"birch",new float[][]{
            {-25,-26},{-22,-28},{-17,-30},{-32,-8},{6,-24},{7.9f,-28},{10.3f,-29},{20,-18},{26,-3},{28,-6}
        },.32f,.60f,511);
        grove(bed,"beech",new float[][]{
            {-32,-24},{-22,-33},{-6,-31},{-1,-36},{12,-33},{21,-27},{27,-14},{31,4}
        },.36f,.57f,516);
        grove(bed,"alder",new float[][]{
            {-28,-22},{-19,-26},{-9,-28},{1,-26},{12,-22},{20,-13},{21,-8},{25,3}
        },.40f,.75f,527);
        grove(bed,"stone",new float[][]{
            {16.4f,1.88f},{17.9f,-5.4f},{19.4f,-9.0f},{16.9f,4.8f},{15.5f,5.8f},
            {18.1f,1.6f},{20.0f,3.7f},{18.3f,6.68f},{14.95f,7.2f},{18.8f,6.4f},
            {20.5f,-4.7f},{22.6f,-10.7f},{14.3f,9.55f},{18.57f,7.6f},{-.9f,-26.15f}
        },.60f,1.90f,431);
        grove(bed,"lupine",new float[][]{
            {19.8f,4.9f},{20.05f,5.25f},{20.4f,4.76f},{18.2f,7.65f},{18.54f,7.9f},
            {22.1f,-5.1f},{22.26f,-5.34f},{24.4f,-3.72f},{24.65f,-3.83f},{20.6f,10.69f}
        },.52f,1.05f,754);
        grove(bed,"hazel",new float[][]{{20.9f,-5.7f},{21.9f,-6.5f},{23.1f,-9.4f},
            {21.1f,4.6f},{20.9f,6.8f},{24.7f,7.9f}},.23f,.37f,32721);
        ArrayList<float[]> tufts=new ArrayList<>();
        for(float[] spot:new float[][]{{19.6f,3.5f},{19,6.5f},{17.7f,8.3f},{21.4f,-5.4f},{23.3f,-3.8f},{22.0f,-10},{22.2f,8.2f},{24.8f,-4.1f},{26.4f,5.2f},{20.1f,13.5f}}){
            for(int i=0;i<14;i++){
                float x=spot[0]+(random.nextFloat()-.5f)*2.8f,z=spot[1]+(random.nextFloat()-.5f)*2.4f;
                double path=23.7+1.35*Math.sin((z+1)*.125)+.039*z;
                if(bed.fixtureBedHeight(x,z)>waterY+.095f&&Math.abs(x-path)>1.1)tufts.add(new float[]{x,z});
            }
        }
        for(float[] spot:new float[][]{{21.6f,-1.75f},{21.9f,.94f},{20.8f,1.97f},{22.5f,3.3f}}){
            for(int i=0;i<7;i++){
                float x=spot[0]+(random.nextFloat()-.5f)*.64f,z=spot[1]+(random.nextFloat()-.5f)*.93f;
                if(bed.fixtureBedHeight(x,z)>waterY+.14f)tufts.add(new float[]{x,z});
            }
        }
        grove(bed,"grass",tufts.toArray(new float[0][]),.58f,1.64f,81);
    }

    private void shoreLanterns(OceanBenchmark bed,float waterY)throws Exception{
        // The CC0 pole/chain/lantern stays one authored donor. Place it on
        // the dry verge and derive each real light from the lantern node.
        float[][] positions={{22.18f,-2.65f},{21.0f,3.88f},{17.2f,-13.8f},
            {14.75f,-23.0f},{17.85f,-18.1f},{20.55f,-8.35f},{18.9f,8.25f},{18.1f,13.65f}};
        FilamentInstance[] posts=new FilamentInstance[positions.length];
        FilamentAsset asset=load("lantern",posts);
        Box box=asset.getBoundingBox();
        float height=2*box.getHalfExtent()[1];
        if(!Float.isFinite(height)||height<=0)throw new IllegalStateException("LAKE_LANTERN_INVALID_SOURCE_BOUNDS");
        TransformManager tm=engine.getTransformManager();
        for(int i=0;i<posts.length;i++){
            float x=positions[i][0],z=positions[i][1],y=bed.fixtureBedHeight(x,z);
            if(posts[i]==null||y<waterY+.11f)throw new IllegalStateException("LAKE_LANTERN_MISSING_DRY_VERGE:"+i);
            for(int j=0;j<i;j++)if(Math.hypot(x-positions[j][0],z-positions[j][1])<4f)
                throw new IllegalStateException("LAKE_LANTERN_SPACING_INVALID:"+i+":"+j);
            place(posts[i].getRoot(),x,y-.035f,z,2.12f/height,1.1f+.18f*i,box);
            boolean found=false;
            for(int id:posts[i].getEntities()){
                if(!"LanternPole_Lantern".equals(asset.getName(id)))continue;
                tm.getWorldTransform(tm.getInstance(id),scratch);
                RenderableManager rm=engine.getRenderableManager();
                int component=rm.getInstance(id);
                if(component==0||rm.getPrimitiveCount(component)!=1)
                    throw new IllegalStateException("LAKE_LANTERN_SOURCE_PRIMITIVE_MISMATCH:"+i);
                if(lanternGlass==null){
                    MaterialInstance source=rm.getMaterialInstanceAt(component,0);
                    if(source==null||!source.getMaterial().hasParameter("emissiveFactor"))
                        throw new IllegalStateException("LAKE_LANTERN_SOURCE_EMISSIVE_UNAVAILABLE");
                    lanternGlass=MaterialInstance.duplicate(source,"LakeLantern_MaskedWarmGlass");
                    // Donor's existing emissive texture limits this to the
                    // glass. Do not raise the pole's ambient or add a sprite.
                    lanternGlass.setParameter("emissiveFactor",4.4f,1.65f,.55f);
                }
                rm.setMaterialInstanceAt(component,0,lanternGlass);
                found=true;break;
            }
            if(!found||!Float.isFinite(scratch[13])||scratch[13]<y+.75f)
                throw new IllegalStateException("LAKE_LANTERN_BULB_ANCHOR_INVALID:"+i);
            float pathX=23.7f+1.35f*(float)Math.sin((z+1)*.125f)+.039f*z;
            float aimX=scratch[12]+Math.max(-1.0f,Math.min(1.0f,pathX-scratch[12]));
            float dx=aimX-scratch[12],dy=bed.fixtureBedHeight(aimX,scratch[14])-scratch[13];
            float length=(float)Math.hypot(dx,dy);
            if(!Float.isFinite(length)||dy>-.35f)throw new IllegalStateException("LAKE_LANTERN_SPOT_INVALID:"+i);
            int light=EntityManager.get().create();shoreLights.add(light);
            new LightManager.Builder(LightManager.Type.SPOT).position(scratch[12],scratch[13]-.14f,scratch[14])
                .direction(dx/length,dy/length,0f)
                .spotLightCone((float)Math.toRadians(23),(float)Math.toRadians(58))
                .color(1f,.36f,.15f).intensity(225f).falloff(5.2f).castShadows(false).build(engine,light);
            scene.addEntity(light);
        }
        System.out.println("WATER_LAKE_SHORE_ART DONOR=KHRONOS_LANTERN_CC0 SPOT_LIGHTS="+shoreLights.size()
            +" LIGHT_LUMENS=225 LIGHT_RANGE_METRES=5.2 CONE_DEGREES=23/58 EMISSIVE=DONOR_GLASS_MASK HAZEL_INSTANCES=6 GRASS_VERGE=true");
    }

    private void bindBoat(FilamentAsset boat,float waterY){
        boatBackend=new SolumJoltPhysicsBackend();
        if(!boatBackend.isReady())throw new IllegalStateException("LAKE_BOAT_NATIVE_UNAVAILABLE");
        boatBackend.setFluidPlane(new SolumFluidPlane(waterY,1000,
            LakeBoatFixture.LINEAR_DRAG,LakeBoatFixture.ANGULAR_DRAG));
        SolumFilamentPhysicsTransformSink transformSink=new SolumFilamentPhysicsTransformSink(engine);
        boatBridge=new SolumPhysicsSceneBridge(boatBackend,transformSink,(contacts,generation,revision)->{});
        TransformManager tm=engine.getTransformManager();
        SolumPhysicsSceneBridge.FixtureSpec spec=LakeBoatFixture.spec(waterY);
        boatPivot=EntityManager.get().create();boatTransform=tm.create(boatPivot);
        tm.setParent(tm.getInstance(boat.getRoot()),boatTransform);
        place(boat.getRoot(),0,-.345f,0,.55f,0,boat.getBoundingBox());
        tm.setTransform(boatTransform,spec.initialTransform.matrix);
        boatBinding=boatBridge.createFixture(spec);
        transformSink.registerOwnedFixture(boatBinding,boatPivot);
        System.out.println("WATER_MAP_HULL OWNER=JOLT_COMMITTED_RIGID_POSE MASS_KG="+spec.dynamicMatterBinding.massKg
            +" ANGULAR_DRAG="+LakeBoatFixture.ANGULAR_DRAG+" SEALED_BOX_PROXY=true");
    }

    SolumJoltPhysicsBackend boatBackend(){return boatBackend;}
    void startBoat(){
        boatBridge.resume(0);
        for(int i=1;i<=LakeBoatFixture.PREROLL_FRAMES;i++)boatBridge.advance(lakeFrameNanos(i));
    }
    long advanceBoat(int frame){
        if(frame>0)boatBridge.advance(lakeFrameNanos(LakeBoatFixture.PREROLL_FRAMES+(long)frame));
        SolumPhysicsSceneBridge.Readback rb=boatBridge.readback();
        if(rb.backendFailures!=0)throw new IllegalStateException("LAKE_BOAT_FIXED_STEP_FAILED");
        return rb.fixedTicks;
    }
    private static long lakeFrameNanos(long frame){return (frame*1_000_000_000L+29)/30;}
    void traceBoat(int frame){
        engine.getTransformManager().getWorldTransform(boatTransform,scratch);
        double[] wet=boatBackend.readFluidState(boatBinding.body);
        System.out.println("WATER_MAP_BOAT frame="+frame+" y="+scratch[13]+" vx="+scratch[4]+
            " vz="+scratch[6]+" submerged="+wet[2]+" angular="+wet[9]+" tick="+(long)wet[10]);
    }
    int[] visibilityBlockers(int shore){
        return java.util.stream.IntStream.concat(java.util.stream.IntStream.of(shore),
            models.stream().flatMapToInt(a->java.util.Arrays.stream(a.getEntities()))).toArray();
    }
    int[] reflectionLights(int sun){
        return java.util.stream.IntStream.concat(java.util.stream.IntStream.of(sun),
            shoreLights.stream().mapToInt(Integer::intValue)).toArray();
    }
    int[] reflectionScenery(){
        // The dock and hull straddle the waterline. Their ordinary SSR
        // path owns those interactions; this source fills the missing bank.
        return models.stream().skip(2)
            .flatMapToInt(a->java.util.Arrays.stream(a.getEntities())).toArray();
    }

    private FilamentAsset load(String name,FilamentInstance[] instances)throws Exception {
        byte[] raw=OceanBenchmark.bytes(assets,"env/p63/map_lake/"+name+".glb");
        if(raw.length<28||raw.length>4*1024*1024)throw new IllegalArgumentException("LAKE_MODEL_BUDGET:"+name);
        ByteBuffer data=ByteBuffer.allocateDirect(raw.length);data.put(raw).flip();
        FilamentAsset asset=instances==null?loader.createAsset(data):loader.createInstancedAsset(data,instances);
        if(asset==null)throw new IllegalStateException("LAKE_GLTF_CREATE:"+name);
        models.add(asset);
        resources.loadResources(asset);
        asset.releaseSourceData();
        scene.addEntities(asset.getEntities());
        RenderableManager rm=engine.getRenderableManager();
        int count=0;
        for(int id:asset.getEntities()){
            int component=rm.getInstance(id);
            if(component==0)continue;
            count++;
            // Far crowns contribute to reflections but do not use the main
            // sun shadow budget. The nearer spruce cast normal scene shadows.
            rm.setCastShadows(component,!"pine".equals(name)&&!"grass".equals(name));
            rm.setReceiveShadows(component,true);
        }
        if(count==0 || instances!=null&&count<instances.length)
            throw new IllegalStateException("LAKE_GLTF_RENDERABLES:"+name+":"+count);
        return asset;
    }

    private void grove(OceanBenchmark ground,String name,float[][] points,float lo,float hi,long seed)throws Exception {
        FilamentInstance[] trees=new FilamentInstance[points.length];
        FilamentAsset asset=load(name,trees);
        Box box=asset.getBoundingBox();Random random=new Random(seed);
        for(int i=0;i<trees.length;i++){
            if(trees[i]==null)throw new IllegalStateException("LAKE_TREE_INSTANCE:"+i);
            float x=points[i][0],z=points[i][1],scale=lo+(hi-lo)*random.nextFloat();
            float y=ground.fixtureBedHeight(x,z)-(name.equals("grass")||name.equals("lupine")?.016f:.09f);
            float yaw=random.nextFloat()*6.2831855f;
            place(trees[i].getRoot(),x,y,z,scale,yaw,box);
            if(cinematic&&!"pine".equals(name)&&!"stone".equals(name)&&x>-20&&z>-29
                    &&(!"grass".equals(name)||i%3==0)){
                float response="grass".equals(name)||"lupine".equals(name)?.12f:
                    "hazel".equals(name)?.063f:"alder".equals(name)?.036f:.022f;
                plants.add(new WindPlant(trees[i].getRoot(),x,y,z,scale,yaw,box,response));
            }
        }
    }

    private void place(int root,float x,float y,float z,float scale,float yaw,Box bounds){
        place(root,x,y,z,scale,yaw,bounds,false);
    }

    private void place(int root,float x,float y,float z,float scale,float yaw,Box bounds,boolean sourceWaterline){
        TransformManager tm=engine.getTransformManager();
        float[] c=bounds.getCenter(),r=bounds.getHalfExtent();
        float a=(float)Math.cos(yaw)*scale,b=(float)Math.sin(yaw)*scale;
        tm.setTransform(tm.getInstance(root),new float[]{a,0,-b,0,0,scale,0,0,b,0,a,0,
            x-a*c[0]-b*c[2],sourceWaterline?y:y-scale*(c[1]-r[1]),z+b*c[0]-a*c[2],1});
    }

    void applyWind(float windX,float windZ,float phase,float seconds){
        if(sunDust!=null)sunDust.update(seconds,windX,windZ);
        TransformManager tm=engine.getTransformManager();
        for(WindPlant p:plants){
            float gust=p.response*(.83f+.17f*(float)Math.sin(phase+.19*p.x+.14*p.z));
            float dx=windX*gust,dz=windZ*gust; // small-angle rooted bend, no drift
            float a=p.cos,b=p.sin;
            float uy=-p.cy,ux=-p.cx,uz=-p.cz;
            float bx=a*ux+b*uz,bz=-b*ux+a*uz,by=p.scale*uy;
            scratch[0]=a;scratch[1]=-dx*a+dz*b;scratch[2]=-b;scratch[3]=0;
            scratch[4]=dx*p.scale;scratch[5]=p.scale;scratch[6]=dz*p.scale;scratch[7]=0;
            scratch[8]=b;scratch[9]=-dx*b-dz*a;scratch[10]=a;scratch[11]=0;
            scratch[12]=p.x+bx+dx*by;scratch[13]=p.y+by-dx*bx-dz*bz;
            scratch[14]=p.z+bz+dz*by;scratch[15]=1;
            tm.setTransform(p.transform,scratch);
        }
    }

    private final class WindPlant {
        final int transform;
        final float x,y,z,cx,cy,cz,scale,cos,sin,response;
        WindPlant(int root,float x,float y,float z,float scale,float yaw,Box b,float response){
            transform=engine.getTransformManager().getInstance(root);this.x=x;this.y=y;this.z=z;
            float[] center=b.getCenter();
            cx=center[0];cy=center[1]-b.getHalfExtent()[1];cz=center[2];this.scale=scale;this.response=response;
            cos=(float)Math.cos(yaw)*scale;sin=(float)Math.sin(yaw)*scale;
        }
    }

    @Override public void close(){
        if(boatBinding!=null)boatBridge.removeFixture(boatBinding.stableId);
        if(boatBackend!=null)boatBackend.close();
        if(sunDust!=null)sunDust.close();
        for(int light:shoreLights){scene.removeEntity(light);engine.destroyEntity(light);EntityManager.get().destroy(light);}
        for(FilamentAsset asset:models){scene.removeEntities(asset.getEntities());loader.destroyAsset(asset);}
        if(lanternGlass!=null)engine.destroyMaterialInstance(lanternGlass);
        if(boatPivot!=0){engine.destroyEntity(boatPivot);EntityManager.get().destroy(boatPivot);}
        resources.destroy();loader.destroy();materials.destroyMaterials();materials.destroy();
    }
}
