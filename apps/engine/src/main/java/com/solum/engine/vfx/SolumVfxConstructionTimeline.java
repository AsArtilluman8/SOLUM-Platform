package com.solum.engine.vfx;

import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import java.nio.DoubleBuffer;
import java.nio.Buffer;
import java.security.MessageDigest;

/** Thread-affine cold binding + direct transport, not a Java timeline evaluator.
 * Initial presentation contract is uniform single-particle WORLD meshes only.
 * Curves/sweeps/particle populations require their own native geometry/state
 * connection; a successful bind must never claim those are already covered. */
final class SolumVfxConstructionTimeline implements AutoCloseable {
    private static final class Library {
        static final int ABI;
        static {System.loadLibrary("solum-vfx-facing");ABI=nAbi();if(ABI!=4&&ABI!=5&&ABI!=6&&ABI!=7&&ABI!=8)throw new UnsatisfiedLinkError("construction_geometry_abi_4_5_6_7_or_8_required");}
        static void load() {}
    }
    private final Thread thread=Thread.currentThread();
    private final SolumVfxCompiledRecipe recipe;
    private final ByteBuffer output;
    private final DoubleBuffer values;
    final String sourceSha256,packetSha256;
    final long compileRevision;
    final int layers;
    private long handle;
    private final boolean[] geometry;
    private boolean adopted;
    private final float[] view=new float[6];
    private boolean viewAvailable;
    private int geometryCount;
    long evaluatedBatches;

    SolumVfxConstructionTimeline(SolumVfxCompiledRecipe compiled,String sourceSha,
            String[] layerIds,double[] packet) {
        if(compiled==null || compiled.source==null || compiled.system==null
                || compiled.source.sourceIdentity!=null || sourceSha==null
                || !sourceSha.matches("[0-9a-f]{64}") || layerIds==null || packet==null
                || layerIds.length!=compiled.layerCount || layerIds.length<1 || layerIds.length>64
                || packet.length<layerIds.length*5 || packet.length>12608)
            throw new IllegalArgumentException("construction_timeline_binding_invalid");
        int at=0;
        for(int i=0;i<layerIds.length;i++) {
            SolumVfxSystem.Layer layer=compiled.system.layers[i];
            if(!layer.id.equals(layerIds[i]) || layer.renderer!=SolumVfxSystem.RendererType.MESH
                    || layer.space!=SolumVfxSystem.Space.WORLD || layer.budget!=1
                    || layer.events.length>1 || layer.birthProgram!=null || layer.updateProgram!=null
                    || layer.spawnShape!=SolumVfxSystem.SpawnShape.POINT
                    || layer.size.kind!=SolumVfxParameterSource.Kind.CONSTANT
                    || layer.lifetime.kind!=SolumVfxParameterSource.Kind.CONSTANT)
                throw new IllegalArgumentException("construction_timeline_uniform_mesh_contract_required");
            // Canonical authoringLayer starts via this explicit zero-age event.
            // No delayed/collision/child/owner event semantics are inferred here.
            for(SolumVfxSystem.EventBinding event:layer.events)
                if(event.trigger!=SolumVfxSystem.EventTrigger.ON_SPAWN
                        || event.action!=SolumVfxSystem.EventActionType.ENABLE_LAYER
                        || !"self".equals(event.targetId)
                        || event.threshold.kind!=SolumVfxParameterSource.Kind.CONSTANT || event.threshold.a!=0
                        || event.worldEffectType!=SolumVfxWorldEffectRequest.Type.NONE)
                    throw new IllegalArgumentException("construction_timeline_event_start_not_bound");
            boolean burst=false;
            for(SolumVfxSystem.Module module:layer.modules)if(module.enabled) {
                if(module.type!=SolumVfxSystem.ModuleType.INSTANT_BURST
                        && module.type!=SolumVfxSystem.ModuleType.POSITION_OFFSET
                        && module.type!=SolumVfxSystem.ModuleType.MESH_INITIAL_ROTATION)
                    throw new IllegalArgumentException("construction_timeline_module_not_bound:"+module.type);
                if(module.x.kind!=SolumVfxParameterSource.Kind.CONSTANT || module.y.kind!=SolumVfxParameterSource.Kind.CONSTANT
                        || module.z.kind!=SolumVfxParameterSource.Kind.CONSTANT || module.value.kind!=SolumVfxParameterSource.Kind.CONSTANT)
                    throw new IllegalArgumentException("construction_timeline_module_clock_not_bound");
                if(module.type==SolumVfxSystem.ModuleType.INSTANT_BURST) {
                    if(burst || module.value.a!=1)throw new IllegalArgumentException("construction_timeline_single_burst_required");
                    burst=true;
                }
            }
            if(!burst)throw new IllegalArgumentException("construction_timeline_single_burst_required");
            if(at+2>packet.length || !Double.isFinite(packet[at]) || !Double.isFinite(packet[at+1])
                    || packet[at]<0 || packet[at+1]>compiled.source.durationSeconds
                    || Math.abs((packet[at+1]-packet[at])-layer.lifetime.a)>1e-5)
                throw new IllegalArgumentException("construction_timeline_lifetime_binding_mismatch");
            at+=2;
            for(int c=0;c<3;c++) {
                if(at>=packet.length)throw new IllegalArgumentException("construction_timeline_packet_truncated");
                double n=packet[at++];
                if(!Double.isFinite(n) || n<0 || n>32 || n!=(int)n || at+n*2>packet.length)
                    throw new IllegalArgumentException("construction_timeline_curve_count");
                at+=(int)n*2;
            }
        }
        if(at!=packet.length)throw new IllegalArgumentException("construction_timeline_packet_trailing");
        recipe=compiled;compileRevision=compiled.compileRevision;layers=layerIds.length;sourceSha256=sourceSha;
        geometry=new boolean[layers];
        output=ByteBuffer.allocateDirect(layers*8*8).order(ByteOrder.nativeOrder());values=output.asDoubleBuffer();
        try {
            ByteBuffer bytes=ByteBuffer.allocate(packet.length*8).order(ByteOrder.LITTLE_ENDIAN);
            bytes.asDoubleBuffer().put(packet);
            byte[] hash=MessageDigest.getInstance("SHA-256").digest(bytes.array());
            StringBuilder s=new StringBuilder(64);for(byte b:hash)s.append(String.format(java.util.Locale.ROOT,"%02x",b&255));
            packetSha256=s.toString();
        }catch(java.security.NoSuchAlgorithmException e){throw new IllegalStateException(e);}
        Library.load();handle=nCreate(packet,layers);
        if(handle==0)throw new IllegalArgumentException("construction_timeline_native_prepare_rejected");
    }
    private void owned() {
        if(Thread.currentThread()!=thread || handle==0)
            throw new IllegalStateException("construction_timeline_thread_or_closed");
    }
    void requireRecipe(SolumVfxCompiledRecipe current) {
        owned();if(current!=recipe || current.compileRevision!=compileRevision)
            throw new IllegalStateException("construction_timeline_stale_revision");
    }
    boolean matches(SolumVfxCompiledRecipe current) {owned();return recipe==current;}

    /** Cold canonical document -> SAME native owner used by the proven probes. */
    static SolumVfxConstructionTimeline prepare(SolumVfxCompiledRecipe compiled)throws java.io.IOException {
        return prepare(compiled,false);
    }
    /** Only the real GPU consumer may omit CPU geometry for admitted stage
     * layers. Ordinary preparation retains the unbound-executor guard. */
    static SolumVfxConstructionTimeline prepareForGpuConsumer(SolumVfxCompiledRecipe compiled)throws java.io.IOException {
        SolumVfxStageExecution.requireAvailable();
        return prepare(compiled,true);
    }
    private static SolumVfxConstructionTimeline prepare(SolumVfxCompiledRecipe compiled,boolean gpuConsumer)throws java.io.IOException {
        SolumVfxConstructionProgram program=compiled.source.constructionProgram;
        if(program==null)throw new IllegalArgumentException("construction_program_missing");
        if(program.hasStageProgrammes()&&!gpuConsumer)throw new IllegalArgumentException("construction_stage_programme_executor_not_bound");
        program.validateFor(compiled.source);
        String[] ids=new String[compiled.layerCount];int numbers=0;
        for(int i=0;i<ids.length;i++) {ids[i]=compiled.system.layers[i].id;numbers+=program.phase(program.indexOf(ids[i])).length;}
        double[] packet=new double[numbers];int cursor=0;
        for(String id:ids) {
            double[] phase=program.phase(program.indexOf(id));
            System.arraycopy(phase,0,packet,cursor,phase.length);cursor+=phase.length;
        }
        String digest=SolumVfxProjectResources.sha256(SolumVfxDocumentCodec.encode(compiled.source)
            .getBytes(java.nio.charset.StandardCharsets.UTF_8));
        SolumVfxConstructionTimeline result=new SolumVfxConstructionTimeline(compiled,digest,ids,packet);
        try {
            for(int i=0;i<ids.length;i++) {
                if(program.stageProgramme(program.indexOf(ids[i]))!=null) {
                    if(compiled.stageMeshInput(i)==null)throw new IllegalArgumentException("construction_stage_prepared_input_missing");
                } else result.bindGeometryPacket(i,program.geometryForBinding(program.indexOf(ids[i])));
            }
            if(program.hasSource())result.bindSource(program.sourceJson(),SolumVfxDocumentCodec.derivedRecipeSha256(compiled.source));
            return result;
        } catch(java.io.IOException|RuntimeException|Error failure) {result.close();throw failure;}
    }
    void step(SolumVfxCompiledRecipe current,double seconds) {
        requireRecipe(current);viewAvailable=false;nStep(handle,seconds,output);evaluatedBatches++;
    }
    float value(int layer,int field) {
        owned();if(layer<0 || layer>=layers || field<0 || field>=8)throw new IllegalArgumentException("construction_timeline_output_index");
        return (float)values.get(layer*8+field);
    }
    /** Cold immutable function data is admitted against the exact persisted base
     * mesh. Runtime execution never imports/rebuilds project resources per frame. */
    void bindGeometry(int layer,double[] coefficients,double[] config) throws java.io.IOException {
        bindGeometry(layer,coefficients,config,null);
    }
    private void bindGeometry(int layer,double[] coefficients,double[] config,short[] expectedIndices) throws java.io.IOException {
        owned();if(adopted)throw new IllegalStateException("construction_geometry_mutation_after_adoption");
        if(layer<0||layer>=layers||coefficients==null||config==null||config.length!=5)
            throw new IllegalArgumentException("construction_geometry_cold_input");
        SolumVfxResourceCatalog.Resource descriptor=SolumVfxResourceCatalog.find(recipe.system.layers[layer].meshResourceId);
        if(descriptor==null||descriptor.type!=SolumVfxResourceCatalog.Type.MESH||descriptor.projectFile==null)
            throw new IllegalArgumentException("construction_geometry_project_mesh_required");
        SolumVfxIndexedMesh mesh=SolumVfxIndexedMesh.decode(SolumVfxProjectResources.readVerified(descriptor),descriptor.vertexCount,descriptor.indexCount);
        if(mesh.sourceColors!=null||mesh.sourceTangents!=null||coefficients.length!=mesh.vertexCount*10)
            throw new IllegalArgumentException("construction_geometry_authored_attributes_not_reinterpreted");
        if(expectedIndices!=null&&!java.util.Arrays.equals(expectedIndices,mesh.indices))
            throw new IllegalArgumentException("construction_geometry_topology_binding_mismatch");
        nGeometry(handle,layer,coefficients,config,mesh.vertices,mesh.indices);
        if(!geometry[layer])geometryCount++;geometry[layer]=true;
    }
    void bindGeometryPacket(int layer,byte[] packet) throws java.io.IOException {
        owned();
        if(packet!=null&&packet.length>=8&&packet[0]=='S'&&packet[1]=='V'&&packet[2]=='X'
                &&packet[3]=='P'&&packet[4]=='A'&&packet[5]=='R'&&packet[6]=='T'&&(packet[7]=='1'||packet[7]=='2'||packet[7]=='3'||packet[7]=='4')) {
            bindParticlePacket(layer,packet);return;
        }
        if(packet==null||packet.length<56||packet.length>8*1024*1024)
            throw new IllegalArgumentException("construction_geometry_packet_budget");
        ByteBuffer b=ByteBuffer.wrap(packet).order(ByteOrder.LITTLE_ENDIAN);
        byte[] magic=new byte[8];b.get(magic);
        int vertices=b.getInt(),indices=b.getInt();
        if(!java.util.Arrays.equals(magic,new byte[]{'S','V','X','F','U','N','C','1'})
                ||vertices<3||vertices>65535||indices<3||indices>49152||indices%3!=0
                ||packet.length!=56L+vertices*80L+indices*2L)
            throw new IllegalArgumentException("construction_geometry_packet_schema");
        double[] config=new double[5],coefficients=new double[vertices*10];short[] elements=new short[indices];
        for(int i=0;i<config.length;i++)config[i]=b.getDouble();
        for(int i=0;i<coefficients.length;i++)coefficients[i]=b.getDouble();
        for(int i=0;i<elements.length;i++)elements[i]=b.getShort();
        bindGeometry(layer,coefficients,config,elements);
    }
    private void bindParticlePacket(int layer,byte[] packet) throws java.io.IOException {
        owned();if(adopted)throw new IllegalStateException("construction_geometry_mutation_after_adoption");
        SolumVfxConstructionProgram.validatePacket(packet);
        if(packet[7]=='4'&&Library.ABI<7)
            throw SolumVfxConstructionProgram.invalid("SPRITE_MODIFIER_ABI7_REQUIRED");
        if(packet[7]=='3'&&Library.ABI<6)
            throw SolumVfxConstructionProgram.invalid("CAMERA_PARTICLE_ABI6_REQUIRED");
        if(layer<0||layer>=layers||packet.length<20||packet.length>8*1024*1024)
            throw new IllegalArgumentException("construction_particle_packet_budget");
        ByteBuffer b=ByteBuffer.wrap(packet).order(ByteOrder.LITTLE_ENDIAN);b.position(8);
        int vertices=b.getInt(),indices=b.getInt(),numbers=b.getInt();
        if(vertices<3||vertices>65535||indices<3||indices>49152||indices%3!=0||numbers<18||numbers>53400
                ||packet.length!=20L+numbers*8L+vertices*4L+indices*2L)
            throw new IllegalArgumentException("construction_particle_packet_schema");
        double[] definition=new double[numbers];int[] owners=new int[vertices];short[] elements=new short[indices];
        for(int i=0;i<numbers;i++)definition[i]=b.getDouble();
        for(int i=0;i<vertices;i++)owners[i]=b.getInt();
        for(int i=0;i<indices;i++)elements[i]=b.getShort();
        SolumVfxResourceCatalog.Resource resource=SolumVfxResourceCatalog.find(recipe.system.layers[layer].meshResourceId);
        if(resource==null||resource.type!=SolumVfxResourceCatalog.Type.MESH||resource.projectFile==null)
            throw new IllegalArgumentException("construction_particle_mesh_required");
        SolumVfxIndexedMesh mesh=SolumVfxIndexedMesh.decode(SolumVfxProjectResources.readVerified(resource),resource.vertexCount,resource.indexCount);
        if(mesh.vertexCount!=vertices||!java.util.Arrays.equals(elements,mesh.indices)||mesh.sourceColors!=null||mesh.sourceTangents!=null)
            throw new IllegalArgumentException("construction_particle_mesh_binding_mismatch");
        nParticles(handle,layer,definition,mesh.vertices,mesh.indices,owners);
        if(!geometry[layer])geometryCount++;geometry[layer]=true;
    }
    boolean hasGeometry(int layer) {owned();return layer>=0&&layer<layers&&geometry[layer];}
    boolean hasAnyGeometry() {owned();return geometryCount!=0;}
    static String canonicalSource(byte[] utf8,String expected) {
        if(utf8==null || utf8.length==0 || utf8.length>128*1024)
            throw SolumVfxConstructionProgram.invalid("SOURCE_BYTE_BUDGET");
        try {
            Library.load();if(Library.ABI<5)throw SolumVfxConstructionProgram.invalid("SOURCE_ABI5_REQUIRED");
            String result=nCanonicalSource(utf8,expected);
            if(result==null)throw SolumVfxConstructionProgram.invalid("SOURCE_NATIVE_RESULT_MISSING");
            return result;
        } catch(LinkageError unavailable) {
            throw SolumVfxConstructionProgram.invalid("SOURCE_NATIVE_LIBRARY_UNAVAILABLE");
        } catch(IllegalStateException invalidSource) {
            throw new IllegalArgumentException(invalidSource.getMessage(),invalidSource);
        }
    }
    private void bindSource(String source,String expected) {
        owned();if(adopted || Library.ABI<5)throw SolumVfxConstructionProgram.invalid("SOURCE_COLD_ABI5_REQUIRED");
        nBindSource(handle,source.getBytes(java.nio.charset.StandardCharsets.UTF_8),expected);
    }
    String boundSource() {owned();return Library.ABI<5?"":nBoundSource(handle);}
    void seal() {owned();adopted=true;}
    void setView(float fx,float fy,float fz,float ux,float uy,float uz) {
        owned();view[0]=fx;view[1]=fy;view[2]=fz;view[3]=ux;view[4]=uy;view[5]=uz;
        viewAvailable=true;
    }
    int appendGeometry(int layer,java.nio.FloatBuffer vertices,Buffer indices,boolean wide,
            int firstVertex,int firstIndex,int vertexCapacity,int indexCapacity,float[] parameters) {
        owned();if(!hasGeometry(layer))throw new IllegalStateException("construction_geometry_not_prepared");
        return Library.ABI>=6&&viewAvailable
            ?nAppendGeometryView(handle,layer,vertices,indices,wide,firstVertex,firstIndex,vertexCapacity,indexCapacity,parameters,view)
            :nAppendGeometry(handle,layer,vertices,indices,wide,firstVertex,firstIndex,vertexCapacity,indexCapacity,parameters);
    }
    public void close() {if(handle==0)return;owned();nClose(handle);handle=0;}
    private static native int nAbi();
    static String editSourceTint(byte[] utf8,String previousHash,String nextHash,String layer,float[] rgba) {
        Library.load();
        if(Library.ABI<8)throw new IllegalStateException("SOURCE_TINT_ABI8_REQUIRED");
        String result=nEditSourceTint(utf8,previousHash,nextHash,layer,rgba);
        if(result==null)throw new IllegalStateException("SOURCE_TINT_EMPTY_NATIVE_RESULT");
        return result;
    }
    private static native String nEditSourceTint(byte[] utf8,String previousHash,String nextHash,String layer,float[] rgba);
    private static native String nCanonicalSource(byte[] utf8,String expectedDerivedHash);
    private static native void nBindSource(long handle,byte[] utf8,String expectedDerivedHash);
    private static native String nBoundSource(long handle);
    private static native long nCreate(double[] packet,int layers);
    private static native void nStep(long handle,double seconds,ByteBuffer output);
    private static native void nClose(long handle);
    private static native void nGeometry(long handle,int layer,double[] coefficients,double[] config,float[] sourceMesh,short[] indices);
    private static native void nParticles(long handle,int layer,double[] definition,float[] sourceMesh,short[] indices,int[] owners);
    private static native int nAppendGeometry(long handle,int layer,java.nio.FloatBuffer vertices,Buffer indices,
        boolean wide,int firstVertex,int firstIndex,int vertexCapacity,int indexCapacity,float[] parameters);
    private static native int nAppendGeometryView(long handle,int layer,java.nio.FloatBuffer vertices,Buffer indices,
        boolean wide,int firstVertex,int firstIndex,int vertexCapacity,int indexCapacity,float[] parameters,float[] view);
}
