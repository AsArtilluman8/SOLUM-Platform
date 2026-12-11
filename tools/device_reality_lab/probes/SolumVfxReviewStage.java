package com.solum.engine.vfx;
import android.content.res.AssetManager;
import com.google.android.filament.*;
import java.nio.*;
/** Existing review floor extracted verbatim for shared capture use;not a new scene. */
class SolumVfxReviewStage implements AutoCloseable {
    private static void require(boolean ok,String reason){if(!ok)throw new IllegalArgumentException(reason);}
    final Engine engine;
    final Material material;
    final MaterialInstance instance;
    final VertexBuffer vertices, targetVertices;
    final IndexBuffer indices;
    final int entity, targetEntity, light;
    final Scene receiverScene;
    IndirectLight graphiteFill;
    SolumVfxReviewStage(Engine engine, Scene scene, AssetManager assets) throws Exception {
        this(engine,scene,assets,false);
    }
    /** Opt-in receiver; legacy diagnostic captures keep their original flags. */
    SolumVfxReviewStage(Engine engine, Scene scene, AssetManager assets, boolean shadows) throws Exception {
        this.engine=engine;
        receiverScene=scene;
        String floorStyle=System.getenv("SOLUM_VFX_REVIEW_FLOOR_STYLE");
        if(floorStyle!=null && !"LEGACY".equals(floorStyle) && !"GRAPHITE".equals(floorStyle))
            throw new IllegalArgumentException("REVIEW_FLOOR_STYLE_UNKNOWN");
        final boolean graphite="GRAPHITE".equals(floorStyle);
        if(graphite && scene.getIndirectLight()!=null)
            throw new IllegalStateException("GRAPHITE_FIXTURE_CANNOT_REPLACE_EXISTING_ENVIRONMENT");
        byte[] payload;
        try(java.io.InputStream in=assets.open("env/p63/vfx/hero/vfx_review_floor.filamat");
            java.io.ByteArrayOutputStream out=new java.io.ByteArrayOutputStream()) {
            byte[] chunk=new byte[8192]; int n;
            while((n=in.read(chunk))>0) out.write(chunk,0,n);
            payload=out.toByteArray();
        }
        ByteBuffer bytes=ByteBuffer.allocateDirect(payload.length).order(ByteOrder.nativeOrder());
        bytes.put(payload).flip();
        material=new Material.Builder().payload(bytes,bytes.remaining()).build(engine);
        instance=material.createInstance();
        if("GRAPHITE".equals(floorStyle)) {
            instance.setParameter("graphite",1f);
            System.out.println("VFX_REVIEW_FLOOR_STYLE=GRAPHITE PRESENTATION_ONLY SOURCE_VFX_UNCHANGED=YES");
        }
        final float floorExtent=graphite?1024f:8f;
        // Receiver layout only: a flat source-origin VFX is not lifted or
        // reshaped. Keep the demonstration surface2cm below deployment.
        String floorOverride=System.getenv("SOLUM_VFX_REVIEW_FLOOR_Y");
        final float floorY=floorOverride==null?(graphite?-.02f:.02f):Float.parseFloat(floorOverride);
        require(Float.isFinite(floorY)&&Math.abs(floorY)<=10,"REVIEW_FLOOR_Y_BOUND");
        vertices=new VertexBuffer.Builder().vertexCount(4).bufferCount(1)
            .attribute(VertexBuffer.VertexAttribute.POSITION,0,VertexBuffer.AttributeType.FLOAT3,0,36)
            .attribute(VertexBuffer.VertexAttribute.TANGENTS,0,VertexBuffer.AttributeType.FLOAT4,12,36)
            .attribute(VertexBuffer.VertexAttribute.UV0,0,VertexBuffer.AttributeType.FLOAT2,28,36)
            .build(engine);
        FloatBuffer data=ByteBuffer.allocateDirect(4*36).order(ByteOrder.nativeOrder()).asFloatBuffer();
        for(int i=0;i<4;i++) {
            float x=(i==0||i==3)?-floorExtent:floorExtent, z=i<2?floorExtent:-floorExtent;
            data.put(x).put(floorY).put(z).put(-.70710677f).put(0).put(0).put(.70710677f)
                .put((x+8)/16).put((z+8)/16);
        }
        data.flip(); vertices.setBufferAt(engine,0,data);
        targetVertices=new VertexBuffer.Builder().vertexCount(4).bufferCount(1)
            .attribute(VertexBuffer.VertexAttribute.POSITION,0,VertexBuffer.AttributeType.FLOAT3,0,36)
            .attribute(VertexBuffer.VertexAttribute.TANGENTS,0,VertexBuffer.AttributeType.FLOAT4,12,36)
            .attribute(VertexBuffer.VertexAttribute.UV0,0,VertexBuffer.AttributeType.FLOAT2,28,36)
            .build(engine);
        FloatBuffer targetData=ByteBuffer.allocateDirect(4*36)
            .order(ByteOrder.nativeOrder()).asFloatBuffer();
        float[] tx={-0.1f,2.45f,2.45f,-0.1f};
        float[] ty={0.18f,0.18f,2.72f,2.72f};
        for(int i=0;i<4;i++) targetData.put(tx[i]).put(ty[i]).put(-2.2f)
            .put(0).put(0).put(0).put(1).put(i==0||i==3?0:1).put(i<2?0:1);
        targetData.flip(); targetVertices.setBufferAt(engine,0,targetData);
        indices=new IndexBuffer.Builder().indexCount(6).bufferType(IndexBuffer.Builder.IndexType.USHORT).build(engine);
        ShortBuffer ids=ByteBuffer.allocateDirect(12).order(ByteOrder.nativeOrder()).asShortBuffer();
        ids.put(new short[]{0,1,2,2,3,0}).flip(); indices.setBuffer(engine,ids);
        entity=EntityManager.get().create();
        new RenderableManager.Builder(1).geometry(0,RenderableManager.PrimitiveType.TRIANGLES,vertices,indices)
            .material(0,instance).boundingBox(new Box(0,floorY,0,floorExtent,.01f,floorExtent)).castShadows(false)
            .receiveShadows(shadows).build(engine,entity);
        scene.addEntity(entity);
        targetEntity=EntityManager.get().create();
        new RenderableManager.Builder(1).geometry(0,RenderableManager.PrimitiveType.TRIANGLES,
            targetVertices,indices).material(0,instance)
            .boundingBox(new Box(1.175f,1.45f,-2.2f,1.275f,1.27f,.01f))
            .castShadows(false).receiveShadows(false).build(engine,targetEntity);
        boolean floorOnly="1".equals(System.getenv("SOLUM_VFX_REVIEW_FLOOR_ONLY"));
        if(!floorOnly)scene.addEntity(targetEntity);
        light=EntityManager.get().create();
        new LightManager.Builder(LightManager.Type.DIRECTIONAL).direction(-.5f,-1,-.3f)
            .color(graphite?.92f:1,graphite?.96f:.95f,graphite?1:.88f).intensity(SolumVfxDiagnosticLight.intensity(
                System.getenv("SOLUM_VFX_REVIEW_SCENE_LIGHT_LUX"))).castShadows(false).build(engine,light);
        scene.addEntity(light);
        if(graphite) {
            // Small constant diffuse fill through existing Filament IBL.
            // No texture, extra geometry or shadow pass; no fake VFX glow.
            graphiteFill=new IndirectLight.Builder().irradiance(1,new float[]{.16f,.18f,.22f})
                .intensity(1f).build(engine);
            scene.setIndirectLight(graphiteFill);
            System.out.println("GRAPHITE_STAGE_EXTENT_M=2048 FLOOR_Y_M="+floorY+" DIFFUSE_FILL=FILAMENT_SH1"
                +" LIGHT_LUX_UNCHANGED=YES SOURCE_VFX_UNCHANGED=YES");
        }
        System.out.println("VFX_REVIEW_STAGE="+(floorOnly?"FLOOR_ONLY":"FLOOR_PLUS_TARGET_WALL")+" LIGHT_LUX="
            +SolumVfxDiagnosticLight.intensity(System.getenv("SOLUM_VFX_REVIEW_SCENE_LIGHT_LUX"))
            +" CAMERA_EXPOSURE_UNCHANGED EFFECTIVE_AUTHOR_SCENE_PARITY=NOT_PROVEN");
    }
    public void close() {
        if(graphiteFill!=null) {
            receiverScene.setIndirectLight(null);engine.destroyIndirectLight(graphiteFill);graphiteFill=null;
        }
        engine.destroyEntity(entity); engine.destroyEntity(targetEntity); engine.destroyEntity(light);
        EntityManager.get().destroy(entity); EntityManager.get().destroy(targetEntity);
        EntityManager.get().destroy(light);
        engine.destroyVertexBuffer(vertices); engine.destroyVertexBuffer(targetVertices);
        engine.destroyIndexBuffer(indices);
        engine.destroyMaterialInstance(instance); engine.destroyMaterial(material);
    }
}
