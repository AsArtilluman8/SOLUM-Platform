package com.solum.engine.vfx;

import com.google.android.filament.*;
import java.util.ArrayList;

/** Bounded capture scenery. Borrows the P3 cube mesh and opaque lit material;
 * no replacement reflection renderer, additional texture, or live collider. */
final class PondReviewGeometry implements AutoCloseable {
    private final Engine engine;
    private final Scene scene;
    private final VertexBuffer vertices;
    private final IndexBuffer indices;
    private final Material material;
    private final ArrayList<MaterialInstance> palette=new ArrayList<>();
    private final ArrayList<Integer> entities=new ArrayList<>();

    PondReviewGeometry(Engine engine,Scene scene,Object p3) throws Exception {
        this.engine=engine;this.scene=scene;
        vertices=(VertexBuffer)SurfacePreview.field(p3,"cubeVertices");
        indices=(IndexBuffer)SurfacePreview.field(p3,"cubeIndices");
        material=(Material)SurfacePreview.field(p3,"material");
        try{
            MaterialInstance concrete=color(.47f,.45f,.39f,.82f);
            MaterialInstance timber=color(.18f,.072f,.035f,.74f);
            MaterialInstance dark=color(.029f,.038f,.037f,.59f);
            MaterialInstance foliage=color(.079f,.142f,.055f,.99f);
            MaterialInstance path=color(.26f,.28f,.25f,.88f);
            box(concrete,-2,3.68f,-9.6f,12,.26f,4.1f);
            box(dark,-2,6.55f,-9.6f,12.8f,.25f,4.8f);
            box(timber,-2,6.30f,-9.6f,12.35f,.24f,4.45f);
            box(timber,-2,4.95f,-11.54f,11.55f,2.48f,.14f);
            for(int i=0;i<5;i++){
                float x=-7.6f+i*2.8f;
                box(concrete,x,5.0f,-7.75f,.33f,2.5f,.37f);
                box(dark,x+.62f,5.1f,-11.43f,1.0f,1.25f,.10f);
            }
            box(concrete,-2,3.5f,-7.3f,11.7f,.15f,.67f);
            for(int i=0;i<9;i++){
                float z=-9+i*2.75f;
                box(path,11.25f+.38f*(float)Math.sin(i*.6),3.61f,z,2.35f,.13f,2.68f);
            }
            box(foliage,10.7f,4.08f,-8.75f,4.6f,1.03f,1.3f);
            box(foliage,-12.5f,4.03f,-5.9f,1.4f,.93f,8.0f);
        }catch(RuntimeException failure){close();throw failure;}
        System.out.println("WATER_POND_GEOMETRY=OPAQUE_PAVILION_AND_PATH ENTITIES="+entities.size());
    }

    private MaterialInstance color(float r,float g,float b,float roughness){
        MaterialInstance m=material.createInstance();palette.add(m);
        m.setParameter("labBaseColor",r,g,b,1f);m.setParameter("labRoughness",roughness);
        m.setParameter("labMetallic",0f);m.setParameter("labEmission",0f);return m;
    }

    private void box(MaterialInstance m,float x,float y,float z,float sx,float sy,float sz){
        int entity=EntityManager.get().create();entities.add(entity);
        TransformManager transforms=engine.getTransformManager();transforms.create(entity);
        transforms.setTransform(transforms.getInstance(entity),
            new float[]{sx,0,0,0, 0,sy,0,0, 0,0,sz,0, x,y,z,1});
        new RenderableManager.Builder(1).boundingBox(new Box(0,0,0,.5f,.5f,.5f))
            .material(0,m).geometry(0,RenderableManager.PrimitiveType.TRIANGLES,vertices,indices)
            .castShadows(true).receiveShadows(true).build(engine,entity);
        scene.addEntity(entity);
    }

    public void close(){
        for(int e:entities){scene.removeEntity(e);engine.destroyEntity(e);EntityManager.get().destroy(e);}
        for(MaterialInstance m:palette)engine.destroyMaterialInstance(m);
        entities.clear();palette.clear();
    }
}
