package com.solum.engine.physics;
import com.google.android.filament.*;
import java.nio.*;
import java.util.concurrent.Executor;
import java.util.concurrent.atomic.AtomicBoolean;

/** Render-only consumer of committed native world vertices; no deformation or material laws here. */
public final class SolumFilamentDeformablePanel implements AutoCloseable {
    private interface TriangleWriter{void write(ByteBuffer target);}
    private final Engine engine;private final Scene scene;private final TriangleWriter writer;
    private VertexBuffer vertices;
    private IndexBuffer indices;private MaterialInstance instance;private int entity;
    private final ByteBuffer[] buffers=new ByteBuffer[3];private final AtomicBoolean[] free=new AtomicBoolean[3];
    private final Runnable[] release=new Runnable[3];private static final Executor DIRECT=Runnable::run;
    public long uploads,unavailableSlots;private boolean closed;
    public SolumFilamentDeformablePanel(Engine e,Scene s,SolumJoltPhysicsBackend backend,
            SolumPhysicsSceneBridge.BodyRef body,SolumDeformablePanelSpec spec,Material material,int variant){
        this(e,s,buffer->backend.writePanelVertices(body,buffer),spec.cells*spec.cells*6,spec.x,spec.y,spec.z,material,
            new float[][]{{.10f,.64f,.80f},{.62f,.65f,.70f},{.64f,.68f,.84f}}[Math.floorMod(variant,3)]);
    }
    /** Reuses the same bounded native triangle upload owner; no second render manager. */
    public static SolumFilamentDeformablePanel fracture(Engine e,Scene s,SolumJoltPhysicsBackend backend,
            SolumJoltPhysicsBackend.FractureRef ref,SolumFractureSlabSpec spec,Material material,float[] color){
        return new SolumFilamentDeformablePanel(e,s,buffer->backend.writeFractureVertices(ref,buffer),
            SolumJoltPhysicsBackend.fractureVertexBudget(),spec.x,spec.y,spec.z,material,color);
    }
    public static SolumFilamentDeformablePanel rigidBox(Engine e,Scene s,SolumJoltPhysicsBackend backend,
            SolumPhysicsSceneBridge.BodyRef ref,Material material,float[] color){
        return new SolumFilamentDeformablePanel(e,s,buffer->backend.writeBoxVertices(ref,buffer),36,0,3,6,material,color);
    }
    private SolumFilamentDeformablePanel(Engine e,Scene s,TriangleWriter writer,int count,float x,float y,float z,Material material,float[] color){
        engine=e;scene=s;this.writer=writer;
        try{
        vertices=new VertexBuffer.Builder().vertexCount(count).bufferCount(1)
            .attribute(VertexBuffer.VertexAttribute.POSITION,0,VertexBuffer.AttributeType.FLOAT3,0,28)
            .attribute(VertexBuffer.VertexAttribute.TANGENTS,0,VertexBuffer.AttributeType.FLOAT4,12,28).build(e);
        indices=new IndexBuffer.Builder().indexCount(count).bufferType(IndexBuffer.Builder.IndexType.USHORT).build(e);
        ShortBuffer order=ByteBuffer.allocateDirect(count*2).order(ByteOrder.nativeOrder()).asShortBuffer();
        for(int i=0;i<count;i++)order.put((short)i);order.flip();indices.setBuffer(e,order);
        instance=material.createInstance();
        instance.setParameter("panelColor",color[0],color[1],color[2]);
        // Inspection uses a matte dielectric coating on the metallic substrate.
        // Constitutive metal properties are unchanged; bare polished metal hid the dent.
        instance.setParameter("panelMetallic",0f);
        entity=EntityManager.get().create();
        // World-space mesh still needs an explicit identity transform component
        // so Filament derives a valid normal matrix, like other lab renderables.
        engine.getTransformManager().create(entity);
        new RenderableManager.Builder(1).boundingBox(new Box(x,y,z,20,20,20))
            .geometry(0,RenderableManager.PrimitiveType.TRIANGLES,vertices,indices).material(0,instance)
            .culling(false).castShadows(true).receiveShadows(true).build(e,entity);
        for(int i=0;i<3;i++){
            buffers[i]=ByteBuffer.allocateDirect(count*28).order(ByteOrder.nativeOrder());free[i]=new AtomicBoolean(true);
            final int slot=i;release[i]=()->free[slot].set(true);
        }
        update();scene.addEntity(entity);
        }catch(RuntimeException|Error error){close();throw error;}
    }
    /** Upload buffers are not reused until Filament releases them; no allocation/JNI readback from GPU. */
    public boolean update(){
        if(closed)return false;
        for(int i=0;i<3;i++)if(free[i].compareAndSet(true,false)){
            try{
                ByteBuffer buffer=buffers[i];buffer.clear();writer.write(buffer);
                vertices.setBufferAt(engine,0,buffer,0,buffer.capacity(),DIRECT,release[i]);uploads++;return true;
            }catch(RuntimeException|Error error){free[i].set(true);throw error;}
        }
        unavailableSlots++;return false; // keep the last committed geometry, never overwrite in-flight data.
    }
    /** Inspection isolation changes only scene membership, never physics or mesh state. */
    public void setVisible(boolean visible){if(!closed&&entity!=0){if(visible)scene.addEntity(entity);else scene.removeEntity(entity);}}
    @Override public void close(){
        if(closed)return;closed=true;
        if(entity!=0){scene.removeEntity(entity);engine.destroyEntity(entity);EntityManager.get().destroy(entity);entity=0;}
        if(vertices!=null){engine.destroyVertexBuffer(vertices);vertices=null;}
        if(indices!=null){engine.destroyIndexBuffer(indices);indices=null;}
        if(instance!=null){engine.destroyMaterialInstance(instance);instance=null;}
    }
}
