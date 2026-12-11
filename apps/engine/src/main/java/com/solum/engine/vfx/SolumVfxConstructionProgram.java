package com.solum.engine.vfx;

import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import java.util.Arrays;
import java.util.HashSet;
import java.util.Base64;

/** Immutable cold program data. No clock, particle evaluator or renderer.
 * Retains the existing native packet ABIs, not sampled animation frames.
 * History shares immutable bytes; public transport reads return copies. */
public final class SolumVfxConstructionProgram {
    public static final int MAX_BYTES=1024*1024;
    private final String[] ids;
    private final double[][] phases;
    private final byte[][] geometry;
    private final String sourceJson;
    private final SolumVfxStageProgramme[] stageProgrammes;

    public SolumVfxConstructionProgram(String[] layerIds,double[][] layerPhases,byte[][] packets) {
        sourceJson=null;
        if(layerIds==null||layerPhases==null||packets==null||layerIds.length<1
                ||layerIds.length>SolumVfxSystem.MAX_LAYERS
                ||layerPhases.length!=layerIds.length||packets.length!=layerIds.length)
            throw invalid("LAYER_BUDGET");
        ids=layerIds.clone();phases=new double[ids.length][];geometry=new byte[ids.length][];
        stageProgrammes=new SolumVfxStageProgramme[ids.length];
        HashSet<String> unique=new HashSet<>();long bytes=0;int numbers=0;
        for(int i=0;i<ids.length;i++) {
            if(ids[i]==null||!ids[i].matches("[A-Za-z0-9_.-]{1,96}")||!unique.add(ids[i]))
                throw invalid("LAYER_ID");
            double[] phase=layerPhases[i];byte[] packet=packets[i];
            if(phase==null||phase.length<5||phase.length>197||packet==null||packet.length<20)
                throw invalid("ENTRY_BUDGET");
            bytes+=packet.length;numbers+=phase.length;
            if(bytes>MAX_BYTES||numbers>2048)throw invalid("PROGRAM_BUDGET");
            for(double value:phase)if(!Double.isFinite(value))throw invalid("NONFINITE");
            int at=2;
            if(phase[0]<0||phase[1]<=phase[0])throw invalid("INTERVAL");
            for(int c=0;c<3;c++) {
                if(at>=phase.length)throw invalid("PHASE_TRUNCATED");
                double count=phase[at++];
                if(count<0||count>32||count!=(int)count||at+2*count>phase.length)
                    throw invalid("CURVE_COUNT");
                double previous=-1;
                for(int k=0;k<(int)count;k++) {
                    double time=phase[at++];at++;
                    if(time<0||time>1||time<=previous)throw invalid("CURVE_ORDER");
                    previous=time;
                }
            }
            if(at!=phase.length)throw invalid("PHASE_TRAILING");
            validatePacket(packet);
            phases[i]=phase.clone();geometry[i]=packet.clone();
        }
    }

    static void validatePacket(byte[] packet) {
        if(packet==null||packet.length<20)throw invalid("PACKET_TRUNCATED");
        ByteBuffer b=ByteBuffer.wrap(packet).order(ByteOrder.LITTLE_ENDIAN);
        byte[] magic=new byte[8];b.get(magic);
        int vertices=b.getInt(),indices=b.getInt();
        if(vertices<3||vertices>65535||indices<3||indices>49152||indices%3!=0)
            throw invalid("GEOMETRY_BUDGET");
        if(Arrays.equals(magic,new byte[]{'S','V','X','B','A','S','0','1'})) {
            if(packet.length!=48)throw invalid("STAGE_BASE_PACKET");
        } else if(Arrays.equals(magic,new byte[]{'S','V','X','F','U','N','C','1'})) {
            if(packet.length!=56L+vertices*80L+indices*2L)throw invalid("FUNCTION_PACKET");
        } else if(Arrays.equals(Arrays.copyOf(magic,7),new byte[]{'S','V','X','P','A','R','T'})
                &&(magic[7]=='1'||magic[7]=='2'||magic[7]=='3'||magic[7]=='4')) {
            int numbers=b.getInt();
            if(numbers<18||numbers>53400||packet.length!=20L+numbers*8L+vertices*4L+indices*2L)
                throw invalid("PARTICLE_PACKET");
            double[] counts=new double[5];for(int k=0;k<5;k++) {
                counts[k]=b.getDouble();
                if(!Double.isFinite(counts[k])||counts[k]<0||counts[k]!=(int)counts[k])
                    throw invalid("PARTICLE_COUNTS");
            }
            if((magic[7]=='4'?(counts[0]<1||counts[0]>2):magic[7]=='3'?counts[0]!=2:counts[0]>1)||counts[1]<1||counts[1]>4096||counts[2]>32||counts[3]>8||counts[4]>8
                    ||numbers!=5+(int)counts[1]*13+(int)counts[2]*2+(int)counts[3]*5+(int)counts[4]*2+(magic[7]=='1'?0:6)+(magic[7]=='4'?(int)counts[1]*2:0))
                throw invalid("PARTICLE_VERSION_FIELDS");
        } else throw invalid("GEOMETRY_ABI");
        // Native preparation still validates coefficients, indices, ownership,
        // base mesh and population limits. This only admits cold framing.
    }

    private SolumVfxConstructionProgram(SolumVfxConstructionProgram data,String source) {
        this(data,source,data.stageProgrammes);
    }
    private SolumVfxConstructionProgram(SolumVfxConstructionProgram data,String source,SolumVfxStageProgramme[] stages) {
        ids=data.ids;phases=data.phases;geometry=data.geometry;sourceJson=source;stageProgrammes=stages;
    }
    public boolean hasStageProgrammes(){for(SolumVfxStageProgramme p:stageProgrammes)if(p!=null)return true;return false;}
    public SolumVfxStageProgramme stageProgramme(int index){return stageProgrammes[index];}
    /** Cold immutable binding. Source-aware edits must rebind the authoring
     * capsule to the new derived hash;never silently retain a stale receipt. */
    public SolumVfxConstructionProgram withStageProgramme(String layer,SolumVfxStageProgramme programme) {
        int index=indexOf(layer);if(index<0)throw invalid("STAGE_LAYER_MISSING");
        if(sourceJson!=null)throw invalid("STAGE_SOURCE_REBIND_REQUIRED");
        SolumVfxStageProgramme[] next=stageProgrammes.clone();next[index]=programme;
        long bytes=0;for(SolumVfxStageProgramme p:next)if(p!=null)bytes+=p.byteSize();
        if(bytes>MAX_BYTES)throw invalid("STAGE_TOTAL_BYTES");
        return new SolumVfxConstructionProgram(this,null,next);
    }
    /** Explicit geometry ownership change:the programme consumes the hash-bound
     * canonical base mesh,NOT a second CPU path-deformation evaluator. Existing
     * old path+stage archives remain readable but are not silently reinterpreted. */
    public SolumVfxConstructionProgram withStageMeshProgramme(String layer,SolumVfxStageProgramme programme,
            SolumVfxResourceCatalog.Resource mesh) {
        int index=indexOf(layer);if(index<0||programme==null)throw invalid("STAGE_LAYER_OR_PROGRAMME");
        if(sourceJson!=null)throw invalid("STAGE_SOURCE_REBIND_REQUIRED");
        if(mesh==null||mesh.type!=SolumVfxResourceCatalog.Type.MESH||!mesh.executable
                ||mesh.vertexCount!=programme.capacity||mesh.indexCount<3||mesh.indexCount>49152
                ||mesh.indexCount%3!=0||mesh.sha256==null||!mesh.sha256.matches("[0-9a-f]{64}")
                ||mesh.meshCoordinateBasis!=SolumVfxResourceCatalog.MeshCoordinateBasis.SOLUM_Y_UP)
            throw invalid("STAGE_CANONICAL_BASE_MESH_REQUIRED");
        byte[] carrier=new byte[48];ByteBuffer b=ByteBuffer.wrap(carrier).order(ByteOrder.LITTLE_ENDIAN);
        b.put(new byte[]{'S','V','X','B','A','S','0','1'}).putInt(mesh.vertexCount).putInt(mesh.indexCount);
        for(int i=0;i<32;i++)b.put((byte)Integer.parseInt(mesh.sha256.substring(i*2,i*2+2),16));
        byte[][] nextGeometry=geometry.clone();nextGeometry[index]=carrier;
        SolumVfxConstructionProgram rebuilt=new SolumVfxConstructionProgram(ids,phases,nextGeometry);
        return new SolumVfxConstructionProgram(rebuilt,null,stageProgrammes).withStageProgramme(layer,programme);
    }
    /** Atomic all-layer cold authoring entry. Source/cache and mesh identity are
     * admitted by the existing compiler/API before publication;no CPU evaluator. */
    public static SolumVfxConstructionProgram fromStageMeshes(SolumVfxSystem.Layer[] layers,
            SolumVfxStageProgramme[] programmes,SolumVfxResourceCatalog.Resource[] meshes) {
        if(layers==null||programmes==null||meshes==null||layers.length<1
                ||layers.length>SolumVfxSystem.MAX_LAYERS||programmes.length!=layers.length
                ||meshes.length!=layers.length)
            throw invalid("STAGE_BATCH_LAYOUT");
        String[] layerIds=new String[layers.length];
        double[][] times=new double[layerIds.length][];byte[][] carriers=new byte[layerIds.length][];
        for(int i=0;i<layerIds.length;i++) {
            if(layers[i]==null||layers[i].lifetime.kind!=SolumVfxParameterSource.Kind.CONSTANT)
                throw invalid("STAGE_BATCH_CONSTANT_LIFETIME_REQUIRED");
            layerIds[i]=layers[i].id;
            times[i]=new double[]{0,layers[i].lifetime.a,0,0,0};
            // A carrier is only framing until withStageMeshProgramme validates
            // and replaces it with the exact canonical base mesh hash.
            carriers[i]=ByteBuffer.allocate(48).order(ByteOrder.LITTLE_ENDIAN)
                .put(new byte[]{'S','V','X','B','A','S','0','1'}).putInt(3).putInt(3).array();
        }
        SolumVfxConstructionProgram result=new SolumVfxConstructionProgram(layerIds,times,carriers);
        for(int i=0;i<layerIds.length;i++)result=result.withStageMeshProgramme(layerIds[i],programmes[i],meshes[i]);
        return result;
    }
    SolumVfxResourceCatalog.Resource stageBaseMesh(int index,String resourceId) {
        byte[] bytes=geometry[index];
        if(bytes.length!=48||!Arrays.equals(Arrays.copyOf(bytes,8),new byte[]{'S','V','X','B','A','S','0','1'}))
            throw invalid("STAGE_EXPLICIT_BASE_MESH_CARRIER_REQUIRED");
        SolumVfxResourceCatalog.Resource mesh=SolumVfxResourceCatalog.find(resourceId);
        ByteBuffer b=ByteBuffer.wrap(bytes).order(ByteOrder.LITTLE_ENDIAN);b.position(8);
        int vertices=b.getInt(),indices=b.getInt();StringBuilder hash=new StringBuilder(64);
        while(b.hasRemaining())hash.append(String.format(java.util.Locale.ROOT,"%02x",b.get()&255));
        if(mesh==null||mesh.type!=SolumVfxResourceCatalog.Type.MESH||!mesh.executable
                ||mesh.vertexCount!=vertices||mesh.indexCount!=indices||!hash.toString().equals(mesh.sha256)
                ||mesh.meshCoordinateBasis!=SolumVfxResourceCatalog.MeshCoordinateBasis.SOLUM_Y_UP
                ||stageProgrammes[index]==null||stageProgrammes[index].capacity!=vertices)
            throw invalid("STAGE_BASE_MESH_BINDING_MISMATCH");
        return mesh;
    }
    /** Cold retained source, not an executable graph/reducer or job completion receipt. */
    public boolean hasSource(){return sourceJson!=null;}
    public String sourceJson(){return sourceJson;}
    public SolumVfxConstructionProgram withSource(byte[] utf8,SolumVfxRecipe recipe) {
        if(recipe==null || recipe.constructionProgram!=this)throw invalid("SOURCE_RECIPE_BINDING");
        String expected=SolumVfxDocumentCodec.derivedRecipeSha256(recipe);
        return new SolumVfxConstructionProgram(this,SolumVfxConstructionTimeline.canonicalSource(utf8,expected));
    }

    public int size(){return ids.length;}
    /** Cold source-aware material instance edit; native reducer owns semantic
     * source,caller proves exact derived delta before requesting this update. */
    SolumVfxConstructionProgram withLayerTint(SolumVfxRecipe before,SolumVfxRecipe after,String layer,float[] rgba) {
        if(!hasSource()||before.constructionProgram!=this||after.constructionProgram!=this)
            throw invalid("SOURCE_TINT_BINDING");
        String result=SolumVfxConstructionTimeline.editSourceTint(
            sourceJson.getBytes(java.nio.charset.StandardCharsets.UTF_8),
            SolumVfxDocumentCodec.derivedRecipeSha256(before),SolumVfxDocumentCodec.derivedRecipeSha256(after),layer,rgba);
        return new SolumVfxConstructionProgram(this,result);
    }
    public String layerId(int index){return ids[index];}
    public double[] phase(int index){return phases[index].clone();}
    public byte[] geometry(int index){return geometry[index].clone();}
    String geometryBase64(int index){return Base64.getEncoder().encodeToString(geometry[index]);}
    byte[] geometryForBinding(int index){return geometry[index];} // trusted cold JNI reader only
    public void validateFor(SolumVfxRecipe recipe) {
        if(recipe.sourceIdentity!=null||recipe.recordedStateSha256!=null
                ||recipe.system==null||recipe.system.layers.length!=ids.length)
            throw invalid("RECIPE_LAYER_CLOSURE");
        for(int i=0;i<ids.length;i++) {
            SolumVfxSystem.Layer layer=null;
            for(SolumVfxSystem.Layer candidate:recipe.system.layers)if(ids[i].equals(candidate.id))layer=candidate;
            if(layer==null||layer.renderer!=SolumVfxSystem.RendererType.MESH
                    ||layer.space!=SolumVfxSystem.Space.WORLD||layer.budget!=1
                    ||layer.spawnShape!=SolumVfxSystem.SpawnShape.POINT
                    ||layer.lifetime.kind!=SolumVfxParameterSource.Kind.CONSTANT
                    ||layer.size.kind!=SolumVfxParameterSource.Kind.CONSTANT
                    ||phases[i][1]>recipe.durationSeconds
                    ||Math.abs(phases[i][1]-phases[i][0]-layer.lifetime.a)>1e-5)
                throw invalid("LAYER_CONTRACT:"+ids[i]);
        }
        if(sourceJson!=null && !sourceJson.equals(SolumVfxConstructionTimeline.canonicalSource(
                sourceJson.getBytes(java.nio.charset.StandardCharsets.UTF_8),SolumVfxDocumentCodec.derivedRecipeSha256(recipe))))
            throw invalid("SOURCE_NOT_CANONICAL");
    }
    int indexOf(String id){for(int i=0;i<ids.length;i++)if(ids[i].equals(id))return i;return -1;}
    static IllegalArgumentException invalid(String reason) {
        return new IllegalArgumentException("CONSTRUCTION_PROGRAM_"+reason);
    }
}
