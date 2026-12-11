package com.solum.engine.vfx;

import com.google.android.filament.Engine;
import com.google.android.filament.MaterialInstance;
import com.google.android.filament.Scene;
import com.google.android.filament.VertexBuffer;

/** Product cold factory over the existing native programme/attribute port.
 * No Java particle evaluator,clock,shader compiler or per-frame state mirror.
 * Direct mesh path remains unchanged. A separate linked mesh path requires an
 * owned native SOURCE population and explicit contiguous per-particle topology. */
final class SolumVfxStageExecution {
    private static final VertexBuffer.VertexAttribute[] ATTRIBUTES={
        VertexBuffer.VertexAttribute.POSITION,VertexBuffer.VertexAttribute.UV0,VertexBuffer.VertexAttribute.UV1,
        VertexBuffer.VertexAttribute.COLOR,VertexBuffer.VertexAttribute.TANGENTS,
        VertexBuffer.VertexAttribute.CUSTOM0,VertexBuffer.VertexAttribute.CUSTOM1,VertexBuffer.VertexAttribute.CUSTOM2,
        VertexBuffer.VertexAttribute.CUSTOM3,VertexBuffer.VertexAttribute.CUSTOM4,VertexBuffer.VertexAttribute.CUSTOM5,
        VertexBuffer.VertexAttribute.CUSTOM6,VertexBuffer.VertexAttribute.CUSTOM7};
    private static void need(boolean ok,String reason) {
        if(!ok)throw new IllegalArgumentException("STAGE_RUNTIME_"+reason);
    }
    private static final class Library {
        static {System.loadLibrary("filament-jni");
            if(nApi()!=2)throw new UnsatisfiedLinkError("STAGE_RUNTIME_NATIVE_API2_REQUIRED");}
        static void load(){}
    }
    static void requireAvailable(){Library.load();}
    static void requireSourceControllerAvailable(){
        try{Library.load();int actual=nSourceControllerApi();
            if(actual!=2)throw new IllegalStateException("OWNER=SolumVfxStageExecution REASON_CODE=SOURCE_CONTROLLER_ABI_UNSUPPORTED"
                +" INPUT_STATE=COLD_BINDING EXPECTED=API_2 ACTUAL=API_"+actual+" ACTION_TAKEN=NO_SOURCE_COMPONENT_CREATED");}
        catch(UnsatisfiedLinkError missing){throw new IllegalStateException(
            "OWNER=SolumVfxStageExecution REASON_CODE=SOURCE_CONTROLLER_MODULE_UNAVAILABLE INPUT_STATE=COLD_BINDING"
            +" EXPECTED=PAIRED_CURRENT_JNI ACTUAL=ABI_MISSING ACTION_TAKEN=NO_SOURCE_COMPONENT_CREATED",missing);}
    }
    /** Internal cold producer capsule. Shader/source provenance is the caller's
     * admitted compiler contract, not inferred from buffer sizes or effect name.
     * Contains no Java particle array after construction and no simulation clock. */
    static final class SourcePopulation implements AutoCloseable {
        final Engine engine;
        final Thread thread=Thread.currentThread();
        final int capacity;
        final String[] names;
        final int[] kinds,widths;
        private long handle;
        private int consumers;
        private SourcePopulation(Engine e,byte[] spawn,byte[] update,byte[] compact,byte[] seed,
                int capacity,String[] names,int[] kinds,int[] widths) {
            need(e!=null&&capacity>0&&capacity<=4096&&names!=null&&kinds!=null&&widths!=null
                &&names.length>0&&names.length<=256&&names.length==kinds.length&&names.length==widths.length,"SOURCE_LAYOUT");
            need(seed!=null&&seed.length==capacity*names.length*16,"SOURCE_SEED_LAYOUT");
            java.util.HashSet<String> seen=new java.util.HashSet<>();
            for(int i=0;i<names.length;i++)need(names[i]!=null&&names[i].matches("[A-Za-z][A-Za-z0-9_.]{0,95}")
                &&seen.add(names[i])&&kinds[i]>=0&&kinds[i]<=3&&widths[i]>=1&&widths[i]<=4
                &&(kinds[i]!=3||widths[i]==3),"SOURCE_FIELD_LAYOUT");
            engine=e;this.capacity=capacity;this.names=names.clone();this.kinds=kinds.clone();this.widths=widths.clone();
            Library.load();need(nLinkedParticleApi()==1,"LINKED_PARTICLE_MODULE_REQUIRED");
            handle=nCreateSource(e.getNativeObject(),spawn,update,compact,seed,capacity,names.length);
            need(handle!=0,"SOURCE_NATIVE_CREATE_REJECTED");
        }
        long owned(Engine owner){need(Thread.currentThread()==thread&&handle!=0&&owner==engine,"SOURCE_OWNER_OR_CLOSED");engine.getNativeObject();return handle;}
        // Results are SourceGpuBodyResources.PopulationStep: accepted/backpressure/
        // fault/input-rejected/capacity-rejected. Retry only the same unaccepted tick.
        int advance(long sequence,int sourceTick,int executionState,byte[] spawnParameters,byte[] frameInputs,float[] previousOwner) {
            return nAdvanceSource(owned(engine),sequence,sourceTick,executionState,spawnParameters,frameInputs,previousOwner);
        }
        int readiness(){return nSourceReady(owned(engine));}
        int advance(long sequence,SolumVfxSourceGpuTick tick) {
            return nAdvanceSourceController(owned(engine),sequence,tick.sourceTick,tick.executionState,
                tick.counts,tick.timings,tick.groups,tick.groupCount,capacity,tick.frame,tick.previousOwner);
        }
        @Override public void close(){if(handle==0)return;long h=owned(engine);need(consumers==0,"SOURCE_HAS_LIVE_CONSUMERS");handle=0;nCloseSource(h);}
    }
    static SourcePopulation sourcePopulation(Engine engine,byte[] spawn,byte[] update,byte[] compact,byte[] seed,
            int capacity,String[] names,int[] kinds,int[] widths) {
        return new SourcePopulation(engine,spawn,update,compact,seed,capacity,names,kinds,widths);
    }
    static SourcePopulation sourcePopulation(Engine engine,SolumVfxSourceGpuProgramme.Admitted source) {
        need(source!=null,"ADMITTED_SOURCE_REQUIRED");requireSourceControllerAvailable();
        SolumVfxSourceGpuProgramme.Artifact a=source.artifact;
        return sourcePopulation(engine,a.spawn,a.update,a.compact,a.seed,a.capacity,a.names,a.kinds,a.widths);
    }
    /** Cold component binding only. Native programmes retain shared allocation
     * leases after this preparation handle closes; no Java data mirror/tick. */
    static final class ResourceSet implements AutoCloseable {
        final Engine engine;
        final Thread thread=Thread.currentThread();
        private long handle;
        private ResourceSet(Engine engine,long handle){this.engine=engine;this.handle=handle;}
        long handle(Engine owner){need(Thread.currentThread()==thread&&handle!=0&&owner==engine,"RESOURCE_SET_OWNER_OR_CLOSED");return handle;}
        @Override public void close(){if(handle==0)return;long h=handle(engine);handle=0;nCloseResources(h);}
    }
    static ResourceSet resources(Engine engine,Prepared[] programmes,int[] owners) {
        need(engine!=null&&programmes!=null&&owners!=null&&programmes.length>0&&programmes.length<=24
            &&owners.length==programmes.length,"RESOURCE_COMPONENT_LAYOUT");
        boolean any=false;
        for(int i=0;i<programmes.length;i++) {
            need(owners[i]>0&&owners[i]<=24,"RESOURCE_EMITTER_OWNER");
            any|=programmes[i]!=null&&programmes[i].programme.hasResources();
        }
        if(!any)return null;
        try {Library.load();need(nResourcesApi()==1,"RESOURCE_MODULE_REQUIRED");}
        catch(UnsatisfiedLinkError missing){throw new IllegalStateException("STAGE_RESOURCE_MODULE_REQUIRED",missing);}
        byte[][] tables=new byte[programmes.length][];
        for(int i=0;i<tables.length;i++)tables[i]=programmes[i]==null?new byte[0]:programmes[i].programme.resourceDeclarations();
        long handle=nCreateResources(engine.getNativeObject(),tables,owners);need(handle!=0,"RESOURCE_CREATE_REJECTED");
        return new ResourceSet(engine,handle);
    }
    /** Shared portable cold preparation,not a second interpretation of JSON. */
    static Prepared prepare(SolumVfxStageProgramme.Admitted admitted,SolumVfxIndexedMesh mesh) {
        return prepare(SolumVfxStageMeshInput.prepare(admitted,mesh));
    }
    static Prepared prepare(SolumVfxStageMeshInput input) {
        need(input!=null,"COMPILED_MESH_PREPARATION_REQUIRED");
        // ABI06 is a typed read-only producer link,not an extra local vertex
        // attribute. Until the source-owning component factory is selected,
        // reject here rather than execute its shader with old descriptor ABI.
        need(!input.admitted.programme.hasParticleInput(),"LINKED_SOURCE_COMPONENT_REQUIRED");
        if(input.admitted.programme.hasFrameInputs()) {
            try {Library.load();need(nFrameInputsApi()==1,"FRAME_INPUTS_MODULE_REQUIRED");}
            catch(UnsatisfiedLinkError unavailable){throw new IllegalStateException("STAGE_RUNTIME_FRAME_INPUTS_MODULE_REQUIRED",unavailable);}
        }
        if(input.admitted.programme.fieldCount>15) {
            // Capability query is cold preflight,not a per-frame JNI call.
            // Older API2 libraries remain valid for direct views,but must not
            // silently accept wide state without the compact GPU consumer.
            try {Library.load();need(nProjectionApi()==1,"WIDE_VERTEX_PROJECTION_UNAVAILABLE");}
            catch(UnsatisfiedLinkError unavailable) {
                throw new IllegalStateException("STAGE_RUNTIME_WIDE_VERTEX_PROJECTION_MODULE_REQUIRED",unavailable);
            }
        }
        return new Prepared(input);
    }
    /** Linked path never weakens direct-path guard. Expanded mesh geometry must
     * contain one contiguous copy per capacity slot. Programme reads compact rows;
     * stable particle identity remains an explicit source attribute, not row index. */
    static Prepared prepareLinked(SolumVfxStageMeshInput input,SourcePopulation source,
            int verticesPerParticle,int indicesPerParticle) {
        need(input!=null&&source!=null,"LINKED_SOURCE_COMPONENT_REQUIRED");source.owned(source.engine);
        SolumVfxStageProgramme p=input.admitted.programme;
        need(p.hasParticleInput(),"LINKED_PARTICLE_DECLARATION_REQUIRED");
        p.particleInput().requireProducer(source.names,source.kinds,source.widths,source.capacity);
        need(verticesPerParticle>=3&&indicesPerParticle>=3&&indicesPerParticle%3==0
            &&(long)verticesPerParticle*source.capacity==p.capacity,"LINKED_MESH_CAPACITY");
        short[] indices=input.indices();need((long)indicesPerParticle*source.capacity==indices.length,"LINKED_INDEX_CAPACITY");
        for(int i=0;i<indices.length;i++){int row=i/indicesPerParticle,index=Short.toUnsignedInt(indices[i]);
            need(index>=row*verticesPerParticle&&index<(row+1)*verticesPerParticle,"LINKED_MESH_CROSS_PARTICLE_INDEX");}
        // New module implies the projection/frame/resource APIs used below.
        Library.load();need(nLinkedParticleApi()==1,"LINKED_PARTICLE_MODULE_REQUIRED");
        Prepared result=new Prepared(input);result.source=source;result.verticesPerParticle=verticesPerParticle;
        result.indicesPerParticle=indicesPerParticle;return result;
    }
    static final class Prepared {
        private final SolumVfxStageProgramme programme;
        private final byte[] seed;
        private final short[] indices;
        private final int[] bindings;
        private final int attributeMask;
        private final float[] baseBounds;
        private SourcePopulation source;
        private int verticesPerParticle,indicesPerParticle;
        private Prepared(SolumVfxStageMeshInput input) {
            this(input.admitted.programme,input.seed(),input.indices(),input.bindings(),input.attributeMask);
            System.arraycopy(input.bounds(),0,baseBounds,0,6);
        }
        private Prepared(SolumVfxStageProgramme p,byte[] s,short[] i,int[] b,int mask) {
            programme=p;seed=s;indices=i;bindings=b;attributeMask=mask;baseBounds=new float[6];
        }
        Instance attach(Engine engine,Scene scene,MaterialInstance material,float[] declaredBounds,
                float[] initialOwner,boolean castShadows,boolean receiveShadows) {
            Instance result=instantiate(engine,scene,material,declaredBounds,initialOwner,castShadows,receiveShadows);
            try {result.setVisible(true);return result;}catch(RuntimeException|Error failure){result.close();throw failure;}
        }
        Instance instantiate(Engine engine,Scene scene,MaterialInstance material,float[] initialOwner) {
            return instantiate(engine,scene,material,baseBounds,initialOwner,false,false);
        }
        Instance instantiate(Engine engine,Scene scene,MaterialInstance material,float[] initialOwner,
                SolumVfxParameterSource.Resolver resolver) {
            return instantiate(engine,scene,material,initialOwner,resolver,null,-1);
        }
        Instance instantiate(Engine engine,Scene scene,MaterialInstance material,float[] initialOwner,
                SolumVfxParameterSource.Resolver resolver,ResourceSet resources,int resourceIndex) {
            float[] initial=null;
            if(programme.hasFrameInputs()){initial=new float[64];programme.resolveFrameInputs(resolver,initial,0);}
            return instantiate(engine,scene,material,baseBounds,initialOwner,false,false,initial,resources,resourceIndex);
        }
        private Instance instantiate(Engine engine,Scene scene,MaterialInstance material,float[] declaredBounds,
                float[] initialOwner,boolean castShadows,boolean receiveShadows) {
            return instantiate(engine,scene,material,declaredBounds,initialOwner,castShadows,receiveShadows,null);
        }
        private Instance instantiate(Engine engine,Scene scene,MaterialInstance material,float[] declaredBounds,
                float[] initialOwner,boolean castShadows,boolean receiveShadows,float[] initialInputs) {
            return instantiate(engine,scene,material,declaredBounds,initialOwner,castShadows,receiveShadows,initialInputs,null,-1);
        }
        private Instance instantiate(Engine engine,Scene scene,MaterialInstance material,float[] declaredBounds,
                float[] initialOwner,boolean castShadows,boolean receiveShadows,float[] initialInputs,ResourceSet resources,int resourceIndex) {
            need(engine!=null&&scene!=null&&material!=null,"ENGINE_SCENE_MATERIAL_REQUIRED");
            need(declaredBounds!=null&&declaredBounds.length==6,"DECLARED_BOUNDS_REQUIRED");
            for(int i=0;i<6;i++)need(Float.isFinite(declaredBounds[i])&&(i<3||declaredBounds[i]>0),"DECLARED_BOUNDS_INVALID");
            need(initialOwner!=null&&initialOwner.length==3,"INITIAL_OWNER_REQUIRED");
            for(float value:initialOwner)need(Float.isFinite(value),"INITIAL_OWNER_INVALID");
            for(VertexBuffer.VertexAttribute attribute:material.getMaterial().getRequiredAttributes()) {
                boolean found=false;
                for(int i=0;i<ATTRIBUTES.length;i++)if(ATTRIBUTES[i]==attribute&&(attributeMask&(1<<i))!=0)found=true;
                need(found,"MATERIAL_ATTRIBUTE_UNBOUND");
            }
            need(!programme.hasFrameInputs()||initialInputs!=null,"INITIAL_FRAME_INPUTS_REQUIRED");
            Library.load();long handle;
            if(programme.hasResources()) {
                if(resources==null) {
                    try(ResourceSet local=resources(engine,new Prepared[]{this},new int[]{1})) {
                        return instantiate(engine,scene,material,declaredBounds,initialOwner,castShadows,receiveShadows,initialInputs,local,0);
                    }
                }
                if(source!=null)return instantiateLinked(engine,scene,material,declaredBounds,initialOwner,initialInputs,resources,resourceIndex);
                handle=nCreateWithResources(engine.getNativeObject(),material.getNativeObject(),programme.initializeSpirv(),programme.updateSpirv(),
                    seed,programme.capacity,programme.fieldCount,indices,bindings,declaredBounds,initialOwner,castShadows,receiveShadows,
                    initialInputs,resources.handle(engine),resourceIndex);
            } else if(source!=null)return instantiateLinked(engine,scene,material,declaredBounds,initialOwner,initialInputs,null,-1);
            else handle=programme.hasFrameInputs()?nCreateWithInputs(engine.getNativeObject(),material.getNativeObject(),
                programme.initializeSpirv(),programme.updateSpirv(),seed,programme.capacity,programme.fieldCount,indices,bindings,
                declaredBounds,initialOwner,castShadows,receiveShadows,initialInputs):nCreate(engine.getNativeObject(),material.getNativeObject(),
                programme.initializeSpirv(),programme.updateSpirv(),seed,programme.capacity,programme.fieldCount,indices,bindings,
                declaredBounds,initialOwner,castShadows,receiveShadows);
            need(handle!=0,"NATIVE_CREATE_REJECTED");
            try {return new Instance(engine,scene,material,handle,nEntity(handle),programme.hasFrameInputs());}
            catch(RuntimeException|Error error){nClose(handle);throw error;}
        }
        private Instance instantiateLinked(Engine engine,Scene scene,MaterialInstance material,float[] bounds,float[] owner,
                float[] inputs,ResourceSet resources,int resourceIndex) {
            long handle=nCreateLinked(engine.getNativeObject(),material.getNativeObject(),programme.initializeSpirv(),
                programme.updateSpirv(),seed,programme.capacity,programme.fieldCount,indices,bindings,bounds,owner,inputs,
                resources==null?0:resources.handle(engine),resourceIndex,source.owned(engine),verticesPerParticle,indicesPerParticle);
            need(handle!=0,"LINKED_NATIVE_CREATE_REJECTED");
            try {Instance child=new Instance(engine,scene,material,handle,nEntity(handle),programme.hasFrameInputs());
                child.source=source;source.consumers++;return child;}
            catch(RuntimeException|Error error){nClose(handle);throw error;}
        }
    }
    /** Engine/Scene/material are borrowed and must outlive this child. Existing
     * component controller owns sequence and delta;backpressure means retain
     * that unaccepted tick,not silently advance another clock. Close on owner
     * thread before Engine/material destruction. */
    static final class Instance implements AutoCloseable {
        private final Thread thread=Thread.currentThread();
        private final Engine engine;
        private final Scene scene;
        @SuppressWarnings("unused") private final MaterialInstance material;
        final int entity;
        private long handle;
        private boolean quarantined;
        private long lastExecutingSequence;
        private boolean visible;
        private final boolean frameInputs;
        private SourcePopulation source;
        private Instance(Engine e,Scene s,MaterialInstance m,long h,int id,boolean inputs){
            frameInputs=inputs;
            engine=e;scene=s;material=m;handle=h;entity=id;
            if(e.getTransformManager().getInstance(id)==0)e.getTransformManager().create(id);
        }
        private void owned(){
            if(Thread.currentThread()!=thread||handle==0)throw new IllegalStateException("STAGE_RUNTIME_THREAD_OR_CLOSED");
            engine.getNativeObject();
        }
        int step(long sequence,float delta,boolean paused,float ownerX,float ownerY,float ownerZ) {
            need(!frameInputs,"FRAME_INPUTS_REQUIRED");
            return step(sequence,delta,paused,ownerX,ownerY,ownerZ,null,0);
        }
        int step(long sequence,float delta,boolean paused,float ownerX,float ownerY,float ownerZ,float[] values,int offset) {
            owned();if(quarantined)throw new IllegalStateException("STAGE_RUNTIME_NUMERIC_QUARANTINE");
            need(sequence>0&&sequence<=0xffffffffL&&Float.isFinite(delta)&&delta>=0
                &&Float.isFinite(ownerX)&&Float.isFinite(ownerY)&&Float.isFinite(ownerZ),"FRAME_INPUT");
            need(!frameInputs||values!=null&&offset>=0&&offset<=values.length-64,"FRAME_INPUT_LAYOUT");
            int result=frameInputs?nStepWithInputs(handle,sequence,delta,paused,ownerX,ownerY,ownerZ,values,offset)
                :nStep(handle,sequence,delta,paused,ownerX,ownerY,ownerZ);
            if(result==2){setVisible(false);quarantined=true;}
            if(result==0&&!paused&&delta>0)lastExecutingSequence=sequence;
            return result; //0accepted,1retain tick,2numeric quarantine;no particle readback
        }
        /** Native acceptance plus resource readiness,not a completion fence.
         * Zero means no executing dispatch has yet been accepted. */
        long acceptedSequenceForProof(){owned();return lastExecutingSequence>0&&readiness()==0?lastExecutingSequence:0;}
        int readiness(){owned();if(quarantined)return 2;int result=nReady(handle);
            if(result==2){setVisible(false);quarantined=true;}return result;}
        /** Last completed population actually published to native geometry.
         * Coarse diagnostic only; not a current in-flight producer count/FPS. */
        int publishedSourceCount(){owned();need(source!=null,"LINKED_SOURCE_COMPONENT_REQUIRED");return nPublishedSourceCount(handle);}
        void setVisible(boolean next){owned();if(next&&quarantined)throw new IllegalStateException("STAGE_RUNTIME_NUMERIC_QUARANTINE");
            if(next==visible)return;if(next)scene.addEntity(entity);else scene.removeEntity(entity);visible=next;}
        void setTransform(float[] matrix){owned();need(matrix!=null&&matrix.length==16,"TRANSFORM_LAYOUT");
            for(float value:matrix)need(Float.isFinite(value),"TRANSFORM_NONFINITE");
            // Packed manager slots relocate when a sibling is destroyed. Only
            // the entity is a durable identity; reacquire its current slot.
            int transform=engine.getTransformManager().getInstance(entity);
            if(transform==0)throw new IllegalStateException("STAGE_RUNTIME_TRANSFORM_COMPONENT_MISSING");
            engine.getTransformManager().setTransform(transform,matrix);}
        @Override public void close(){
            if(handle==0)return;owned();long old=handle;handle=0;
            try {scene.removeEntity(entity);}finally {try{nClose(old);}finally{if(source!=null){source.consumers--;source=null;}}}
        }
    }
    private static native int nApi();
    private static native int nProjectionApi();
    private static native int nFrameInputsApi();
    private static native int nResourcesApi();
    private static native int nLinkedParticleApi();
    private static native int nSourceControllerApi();
    private static native int nPublishedSourceCount(long handle);
    private static native long nCreateSource(long engine,byte[] spawn,byte[] update,byte[] compact,byte[] seed,int capacity,int fields);
    private static native int nAdvanceSource(long handle,long sequence,int sourceTick,int executionState,byte[] spawn,byte[] frame,float[] previousOwner);
    private static native int nSourceReady(long handle);
    private static native int nAdvanceSourceController(long handle,long sequence,int tick,int state,
        int[] counts,float[] timings,int[] groups,int count,int capacity,byte[] frame,float[] previousOwner);
    private static native void nCloseSource(long handle);
    private static native long nCreateLinked(long engine,long material,byte[] initialize,byte[] update,byte[] seed,
        int capacity,int fields,short[] indices,int[] attributes,float[] bounds,float[] owner,float[] inputs,
        long resourceHandle,int resourceIndex,long source,int verticesPerParticle,int indicesPerParticle);
    private static native long nCreateResources(long engine,byte[][] tables,int[] owners);
    private static native void nCloseResources(long handle);
    private static native long nCreate(long engine,long material,byte[] initialize,byte[] update,byte[] seed,
        int capacity,int fields,short[] indices,int[] attributes,float[] bounds,float[] initialOwner,boolean castShadows,boolean receiveShadows);
    private static native long nCreateWithInputs(long engine,long material,byte[] initialize,byte[] update,byte[] seed,
        int capacity,int fields,short[] indices,int[] attributes,float[] bounds,float[] initialOwner,boolean castShadows,boolean receiveShadows,float[] inputs);
    private static native long nCreateWithResources(long engine,long material,byte[] initialize,byte[] update,byte[] seed,
        int capacity,int fields,short[] indices,int[] attributes,float[] bounds,float[] initialOwner,boolean castShadows,boolean receiveShadows,
        float[] inputs,long resourceHandle,int resourceIndex);
    private static native int nEntity(long handle);
    private static native int nReady(long handle);
    private static native int nStep(long handle,long sequence,float delta,boolean paused,float x,float y,float z);
    private static native int nStepWithInputs(long handle,long sequence,float delta,boolean paused,float x,float y,float z,float[] inputs,int offset);
    private static native void nClose(long handle);
}
