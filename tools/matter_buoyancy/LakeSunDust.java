package com.solum.engine.vfx;

import android.content.res.AssetManager;
import com.google.android.filament.*;
import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import java.util.Random;

/** One bounded environment mesh, lit by the existing UDS directional light. */
final class LakeSunDust implements AutoCloseable {
    private static final int COUNT=48,STRIDE=52,SUN_CHANNEL=1;
    private final Engine engine;
    private final Scene scene;
    private final int sunInstance;
    private final boolean sourceSunChannel;
    private VertexBuffer vb;
    private IndexBuffer ib;
    private Material material;
    private MaterialInstance instance;
    private int entity;

    LakeSunDust(AssetManager assets,Engine engine,Scene scene,OceanBenchmark bed,float level)throws Exception{
        this.engine=engine;this.scene=scene;
        LightManager lights=engine.getLightManager();sunInstance=lights.getInstance(bed.sun);
        if(sunInstance==0)throw new IllegalStateException("LAKE_DUST_UDS_SUN_MISSING");
        sourceSunChannel=lights.getLightChannel(sunInstance,SUN_CHANNEL);
        try{
            byte[] raw=OceanBenchmark.bytes(assets,"env/p63/lake_sun_dust.filamat");
            material=new Material.Builder().payload(ByteBuffer.wrap(raw),raw.length).build(engine);
            instance=material.createInstance();
            float[] sun=lights.getDirection(sunInstance,new float[3]);
            instance.setParameter("toSun",-sun[0],-sun[1],-sun[2]);
            lights.setLightChannel(sunInstance,SUN_CHANNEL,true);
            update(0,0,0);
            float[][] pockets={{16.1f,-4.15f},{18.15f,-7.5f},{20.4f,-11.6f}};
            float[][] corners={{0,0},{1,0},{1,1},{0,1}};
            int[] winding={0,1,2,0,2,3};
            Random rng=new Random(671092);
            ByteBuffer vertices=ByteBuffer.allocateDirect(COUNT*4*STRIDE).order(ByteOrder.nativeOrder());
            ByteBuffer indices=ByteBuffer.allocateDirect(COUNT*6*2).order(ByteOrder.nativeOrder());
            for(int n=0;n<COUNT;n++){
                float[] pocket=pockets[n/(COUNT/pockets.length)];
                float x=pocket[0],z=pocket[1],y=Math.max(level,bed.fixtureBedHeight(x,z))+1.25f;
                float a=rng.nextFloat(),b=rng.nextFloat(),c=rng.nextFloat(),size=.022f+.030f*rng.nextFloat();
                for(float[] corner:corners){
                    vertices.putFloat(x).putFloat(y).putFloat(z).putFloat(0).putFloat(0).putFloat(0).putFloat(1);
                    vertices.putFloat(corner[0]).putFloat(corner[1]).putFloat(a).putFloat(b).putFloat(c).putFloat(size);
                }
                for(int index:winding)indices.putShort((short)(4*n+index));
            }
            vertices.flip();indices.flip();
            vb=new VertexBuffer.Builder().bufferCount(1).vertexCount(COUNT*4)
                .attribute(VertexBuffer.VertexAttribute.POSITION,0,VertexBuffer.AttributeType.FLOAT3,0,STRIDE)
                .attribute(VertexBuffer.VertexAttribute.TANGENTS,0,VertexBuffer.AttributeType.FLOAT4,12,STRIDE)
                .attribute(VertexBuffer.VertexAttribute.UV0,0,VertexBuffer.AttributeType.FLOAT2,28,STRIDE)
                .attribute(VertexBuffer.VertexAttribute.CUSTOM0,0,VertexBuffer.AttributeType.FLOAT4,36,STRIDE).build(engine);
            vb.setBufferAt(engine,0,vertices);
            ib=new IndexBuffer.Builder().indexCount(COUNT*6).bufferType(IndexBuffer.Builder.IndexType.USHORT).build(engine);
            ib.setBuffer(engine,indices);
            entity=EntityManager.get().create();
            new RenderableManager.Builder(1).boundingBox(new Box(18.3f,level+1.5f,-7.8f,5,3,6))
                .culling(true).castShadows(false).receiveShadows(true).lightChannel(0,false).lightChannel(SUN_CHANNEL,true)
                .material(0,instance).geometry(0,RenderableManager.PrimitiveType.TRIANGLES,vb,ib).build(engine,entity);
            scene.addEntity(entity);
            System.out.println("WATER_LAKE_SUN_DUST ANCHORED_POCKETS=3 MOTES=48 PASS=SUN_SHADOWED_WORLD_SPACE EMISSIVE=false");
        }catch(Exception failure){close();throw failure;}
    }

    void update(float seconds,float x,float z){
        instance.setParameter("seconds",seconds);
        instance.setParameter("windXZ",x,z);
    }

    @Override public void close(){
        if(entity!=0){scene.removeEntity(entity);engine.destroyEntity(entity);EntityManager.get().destroy(entity);}
        if(vb!=null)engine.destroyVertexBuffer(vb);
        if(ib!=null)engine.destroyIndexBuffer(ib);
        if(instance!=null)engine.destroyMaterialInstance(instance);
        if(material!=null)engine.destroyMaterial(material);
        engine.getLightManager().setLightChannel(sunInstance,SUN_CHANNEL,sourceSunChannel);
    }
}
