package com.solum.engine.vfx;

import java.io.IOException;
import java.io.InputStream;
import java.nio.*;
import java.nio.charset.StandardCharsets;
import java.nio.file.*;
import java.util.*;

/** Cold immutable transport for an offline source/resource cook. Not a graph
 * evaluator, simulation, scheduler or second history owner. Explicit V1 path:
 * read plan -> activate verified old/new resource union -> candidate() ->
 * AuthoringApi.applyPreparedConstruction(expectedRevision,cancellation).
 * The existing C++ source owner still admits source/jobs/hash closure and the
 * existing C++ executor preflights the full candidate before publication.
 */
public final class SolumVfxConstructionCook {
    private SolumVfxConstructionCook() {}
    public static final class Plan {
        private final SolumVfxRecipe baseline;
        private final ResourceSet resourceSet;
        private final String source,producer,template;
        private final String[][] rows;
        private final double[][] phases;
        private final byte[][] packets;
        private final SolumVfxResourceCatalog.Resource[] meshes;
        private final float duration;
        private Plan(SolumVfxRecipe baseline,ResourceSet resourceSet,String source,String producer,String template,
                String[][] rows,double[][] phases,byte[][] packets,SolumVfxResourceCatalog.Resource[] meshes,float duration) {
            this.baseline=baseline.copyForAuthoring();this.resourceSet=resourceSet;this.source=source;this.producer=producer;this.template=template;
            this.rows=rows;this.phases=phases;this.packets=packets;this.meshes=meshes;this.duration=duration;
        }
        /** Descriptors are immutable; caller MUST use existing manifest/
         * activation verification, not overwrite the live catalog piecemeal. */
        public SolumVfxResourceCatalog.Resource[] resources(){return resourceSet.all.clone();}
        public SolumVfxRecipe candidate()throws IOException{return assemble(baseline,this,resourceSet.original);}
    }
    private static final class ResourceSet {
        final SolumVfxResourceCatalog.Resource[] original,all;
        ResourceSet(SolumVfxResourceCatalog.Resource[] original,SolumVfxResourceCatalog.Resource[] meshes) {
            this.original=original.clone();
            LinkedHashMap<String,SolumVfxResourceCatalog.Resource> union=new LinkedHashMap<>();
            for(SolumVfxResourceCatalog.Resource r:original){need(r!=null&&!union.containsKey(r.id),"RESOURCE_ID");union.put(r.id,r);}
            for(SolumVfxResourceCatalog.Resource r:meshes) {
                SolumVfxResourceCatalog.Resource old=union.get(r.id);
                need(old==null||(old.type==r.type&&old.sha256.equals(r.sha256)&&old.byteLength==r.byteLength
                    &&old.meshCoordinateBasis==r.meshCoordinateBasis),"RESOURCE_ID_COLLISION");
                if(old==null)union.put(r.id,r);
            }
            all=union.values().toArray(new SolumVfxResourceCatalog.Resource[0]);
            SolumVfxProjectResources.validateResourceBudget(all);
        }
    }
    private static void need(boolean ok,String code) {
        if(!ok)throw new IllegalArgumentException("OWNER=VFX_CONSTRUCTION_COOK REASON_CODE="+code
            +" INPUT_STATE=offline_cook_transport EXPECTED=bounded_complete_typed_plan ACTUAL=invalid_or_stale ACTION_TAKEN=no_document_publication");
    }
    private static String hash(byte[] data){return SolumVfxProjectResources.sha256(data);}
    private static String q(String s){return "\""+s.replace("\\","\\\\").replace("\"","\\\"").replace("\n","\\n").replace("\r","\\r").replace("\t","\\t")+"\"";}
    private static String text(Path root,String relative,int limit)throws IOException {
        String value=SolumVfxDocumentFile.read(SolumVfxProjectResources.resolve(root,relative));
        need(value.getBytes(StandardCharsets.UTF_8).length<=limit,"TEXT_BUDGET");return value;
    }
    private static byte[] bytes(Path root,String relative,int limit)throws IOException {
        Path file=SolumVfxProjectResources.resolve(root,relative);long length=Files.size(file);
        need(length>=1&&length<=limit,"BINARY_BUDGET");byte[] data=new byte[(int)length];
        try(InputStream input=Files.newInputStream(file)) {
            int offset=0;while(offset<data.length){int n=input.read(data,offset,data.length-offset);need(n>0,"BINARY_CHANGED_DURING_READ");offset+=n;}
            need(input.read()==-1,"BINARY_CHANGED_DURING_READ");
        }
        return data;
    }
    /** Private producer V1 layout is explicit in this API; no version guessing.
     * Data files carry no executable paths/code. Existing root resolution,
     * resource descriptors, programme framing and C++ admission own validation. */
    public static Plan readV1(Path root,String folder,SolumVfxRecipe baseline,
            SolumVfxResourceCatalog.Resource[] original)throws IOException {
        need(root!=null&&folder!=null&&folder.matches("[A-Za-z0-9_.-]{1,64}")&&!folder.equals(".")&&!folder.equals("..")&&baseline!=null&&baseline.system!=null
            &&original!=null,"INPUT");
        String source=text(root,folder+"/source.json",128*1024);
        String producer=text(root,"producer.sha256",128).trim();need(producer.matches("[0-9a-f]{64}"),"PRODUCER_HASH");
        String template=hash(bytes(root,"cook_template.json",1024*1024));
        float duration;
        try{duration=Float.parseFloat(text(root,folder+"/duration.txt",64).trim());}
        catch(NumberFormatException invalid){throw new IOException("VFX_COOK_DURATION");}
        need(Float.isFinite(duration)&&duration>0&&duration<=30,"DURATION");
        String[] lines=text(root,folder+"/layers.tsv",32768).split("\n");
        int n=lines.length;need(n>=1&&n<=24&&n==baseline.system.layers.length,"COMPLETE_LAYER_BUDGET");
        String[][] rows=new String[n][];double[][] phases=new double[n][];byte[][] packets=new byte[n][];
        SolumVfxResourceCatalog.Resource[] meshes=new SolumVfxResourceCatalog.Resource[n];
        ByteBuffer phase=ByteBuffer.wrap(bytes(root,folder+"/phase.bin",2048*8)).order(ByteOrder.LITTLE_ENDIAN);
        LinkedHashMap<String,SolumVfxResourceCatalog.Resource> byId=new LinkedHashMap<>();
        for(SolumVfxResourceCatalog.Resource r:original){need(r!=null&&!byId.containsKey(r.id),"RESOURCE_ID");byId.put(r.id,r);}
        long budget=0;
        for(int i=0;i<n;i++) {
            rows[i]=lines[i].split("\t",-1);String[] row=rows[i];
            need(row.length==8&&row[0].equals(baseline.system.layers[i].id)&&row[1].matches("[A-Za-z][A-Za-z0-9_]{0,63}")
                &&(row[2].equals("PATH_FUNCTIONS")||row[2].equals("PARTICLE_BIRTHS")),"LAYER_IDENTITY_OR_KIND");
            int start=phase.position();need(phase.remaining()>=16,"PHASE_TRUNCATED");phase.getDouble();phase.getDouble();
            for(int c=0;c<3;c++) {
                need(phase.remaining()>=8,"PHASE_TRUNCATED");double count=phase.getDouble();
                need(Double.isFinite(count)&&count>=0&&count<=32&&count==(int)count&&phase.remaining()>=16*count,"PHASE_COUNT");
                phase.position(phase.position()+16*(int)count);
            }
            int end=phase.position();ByteBuffer view=phase.duplicate().order(ByteOrder.LITTLE_ENDIAN);view.position(start);
            phases[i]=new double[(end-start)/8];view.asDoubleBuffer().get(phases[i]);
            need(budget<SolumVfxConstructionProgram.MAX_BYTES,"PROGRAM_BUDGET");
            packets[i]=bytes(root,row[6],(int)(SolumVfxConstructionProgram.MAX_BYTES-budget));budget+=packets[i].length;
            need(hash(packets[i]).equals(row[7]),"PACKET_HASH");
            SolumVfxConstructionProgram.validatePacket(packets[i]);
            need(row[2].equals("PATH_FUNCTIONS")==(packets[i][3]=='F'),"PACKET_KIND");
            int vertexCount,indexCount;
            try{vertexCount=Integer.parseInt(row[4]);indexCount=Integer.parseInt(row[5]);}
            catch(NumberFormatException invalid){throw new IOException("VFX_COOK_MESH_COUNTS");}
            ByteBuffer framing=ByteBuffer.wrap(packets[i]).order(ByteOrder.LITTLE_ENDIAN);
            need(framing.getInt(8)==vertexCount&&framing.getInt(12)==indexCount,"PACKET_MESH_COUNTS");
            SolumVfxResourceCatalog.Resource prior=byId.get(baseline.system.layers[i].meshResourceId);
            need(prior!=null&&prior.type==SolumVfxResourceCatalog.Type.MESH,"BASE_MESH");
            if(prior.packagedPath.equals("project:"+row[3])) {
                need(prior.vertexCount==vertexCount&&prior.indexCount==indexCount,"CACHED_MESH_COUNTS");meshes[i]=prior;
            }
            else {
                meshes[i]=SolumVfxProjectResources.mesh(root,row[3],"recook",vertexCount,indexCount,SolumVfxResourceCatalog.MeshCoordinateBasis.SOLUM_Y_UP);
            }
        }
        need(!phase.hasRemaining(),"PHASE_TRAILING");
        // Validate aggregate framing without creating/adopting any live state.
        String[] ids=new String[n];for(int i=0;i<n;i++)ids[i]=rows[i][0];
        new SolumVfxConstructionProgram(ids,phases,packets);
        return new Plan(baseline,new ResourceSet(original,meshes),source,producer,template,rows,phases,packets,meshes,duration);
    }
    /** Complete NEW cold programme, not recook of a retained project. All
     * material/mesh resources must already be in a verified activated scope.
     * V1 worker transport: source.json,producer.sha256,asset_id.txt,duration.txt,
     * phase.bin,layers.tsv. Rows: derived-id,semantic-id,material-id,mesh-id,
     * packet-relative-path,packet-sha256. Native source admission is authoritative.
     * Returns only an immutable candidate: existing API owns publication/history.
     */
    public static SolumVfxRecipe readFreshV1(Path root,String folder,
            SolumVfxResourceCatalog.Resource[] resources)throws IOException {
        need(root!=null&&folder!=null&&folder.matches("[A-Za-z0-9_.-]{1,64}")
            &&!folder.equals(".")&&!folder.equals("..")&&resources!=null,"FRESH_INPUT");
        String source=text(root,folder+"/source.json",128*1024);
        String producer=text(root,folder+"/producer.sha256",128).trim();
        need(producer.matches("[0-9a-f]{64}"),"PRODUCER_HASH");
        String assetId=text(root,folder+"/asset_id.txt",256).trim();
        need(assetId.matches("[A-Za-z][A-Za-z0-9_.-]{0,95}"),"FRESH_ASSET_ID");
        double sourceDuration;
        try{sourceDuration=Double.parseDouble(text(root,folder+"/duration.txt",64).trim());}
        catch(NumberFormatException invalid){throw new IOException("VFX_FRESH_DURATION");}
        need(Double.isFinite(sourceDuration)&&sourceDuration>=.01&&sourceDuration<=30,"FRESH_DURATION");
        // Recipe's legacy duration field is float; native phases remain exact
        // double seconds. Round the outer bound UP by at most one float ULP,
        // never truncate a valid fractional final phase (e.g.4.1seconds).
        float duration=(float)sourceDuration;
        if((double)duration<sourceDuration)duration=Math.nextUp(duration);
        SolumVfxProjectResources.validateResourceBudget(resources);
        LinkedHashMap<String,SolumVfxResourceCatalog.Resource> byId=new LinkedHashMap<>();
        for(SolumVfxResourceCatalog.Resource resource:resources)
            need(resource!=null&&byId.put(resource.id,resource)==null,"RESOURCE_ID");
        String[] lines=text(root,folder+"/layers.tsv",32768).split("\n");
        int n=lines.length;need(n>=1&&n<=16,"FRESH_COMPLETE_LAYER_BUDGET");
        SolumVfxSystem.Layer[] layers=new SolumVfxSystem.Layer[n];
        String[] ids=new String[n];double[][] phases=new double[n][];byte[][] packets=new byte[n][];
        ByteBuffer raw=ByteBuffer.wrap(bytes(root,folder+"/phase.bin",2048*8)).order(ByteOrder.LITTLE_ENDIAN);
        LinkedHashMap<String,SolumVfxResourceCatalog.Resource> outputs=new LinkedHashMap<>(),retained=new LinkedHashMap<>();
        HashSet<String> semanticIds=new HashSet<>();StringBuilder bindings=new StringBuilder();long budget=0;
        for(int i=0;i<n;i++) {
            String[] row=lines[i].split("\t",-1);
            need((row.length==6||row.length==10)&&row[0].matches("[A-Za-z][A-Za-z0-9_]{0,63}")
                &&row[1].matches("[A-Za-z][A-Za-z0-9_]{0,63}")&&semanticIds.add(row[1])
                &&row[5].matches("[0-9a-f]{64}"),"FRESH_LAYER_BINDING");ids[i]=row[0];
            int start=raw.position();need(raw.remaining()>=16,"PHASE_TRUNCATED");raw.getDouble();raw.getDouble();
            for(int c=0;c<3;c++) {
                need(raw.remaining()>=8,"PHASE_TRUNCATED");double count=raw.getDouble();
                need(Double.isFinite(count)&&count>=0&&count<=32&&count==(int)count&&raw.remaining()>=16*count,"PHASE_COUNT");
                raw.position(raw.position()+16*(int)count);
            }
            int end=raw.position();ByteBuffer view=raw.duplicate().order(ByteOrder.LITTLE_ENDIAN);view.position(start);
            phases[i]=new double[(end-start)/8];view.asDoubleBuffer().get(phases[i]);
            need(budget<SolumVfxConstructionProgram.MAX_BYTES,"PROGRAM_BUDGET");
            packets[i]=bytes(root,row[4],(int)(SolumVfxConstructionProgram.MAX_BYTES-budget));budget+=packets[i].length;
            need(hash(packets[i]).equals(row[5]),"PACKET_HASH");SolumVfxConstructionProgram.validatePacket(packets[i]);
            SolumVfxResourceCatalog.Resource mesh=byId.get(row[3]),material=byId.get(row[2]);
            need(mesh!=null&&mesh.type==SolumVfxResourceCatalog.Type.MESH,"FRESH_MESH_REQUIRED");
            ByteBuffer framing=ByteBuffer.wrap(packets[i]).order(ByteOrder.LITTLE_ENDIAN);
            need(mesh.vertexCount==framing.getInt(8)&&mesh.indexCount==framing.getInt(12),"PACKET_MESH_COUNTS");
            need(material!=null&&material.type==SolumVfxResourceCatalog.Type.MATERIAL
                &&material.materialPath==SolumVfxResourceCatalog.MaterialPath.AUTHORED_FUNCTION,"FRESH_MATERIAL_REQUIRED");
            SolumVfxMaterialProgram shader=SolumVfxMaterialProgram.decode(SolumVfxProjectResources.readVerified(material));
            need(phases[i][1]<=duration,"FRESH_PHASE_DURATION");
            layers[i]=freshLayer(row[0],mesh.id,material.id,shader,(float)(phases[i][1]-phases[i][0]));
            if(row.length==10) {
                float[] tint=new float[4];
                try {for(int c=0;c<4;c++)tint[c]=Float.parseFloat(row[6+c]);}
                catch(NumberFormatException invalid){throw new IOException("FRESH_INSTANCE_TINT");}
                for(int c=0;c<4;c++)need(Float.isFinite(tint[c])&&tint[c]>=0&&tint[c]<=(c==3?1:100),"FRESH_INSTANCE_TINT");
                layers[i]=layers[i].withMaterialDefinition(layers[i].material.withColorSource(
                    SolumVfxColorSource.constant(tint[0],tint[1],tint[2],tint[3])));
            }
            outputs.put(mesh.id,mesh);
            if(i>0)bindings.append(',');
            String kind=packets[i][3]=='F'?"PATH_FUNCTIONS":"PARTICLE_BIRTHS";
            bindings.append("{\"semantic_layer\":").append(q(row[1])).append(",\"derived_layer\":").append(q(row[0]))
                .append(",\"capability\":").append(q(kind)).append(",\"packet_sha256\":").append(q(row[5])).append('}');
        }
        need(!raw.hasRemaining(),"PHASE_TRAILING");
        SolumVfxConstructionProgram program=new SolumVfxConstructionProgram(ids,phases,packets);
        SolumVfxSystem system=new SolumVfxSystem(assetId+".system",1,layers,SolumVfxRecipeCompiler.CAPABILITY_ID);
        SolumVfxRecipe cooked=SolumVfxRecipe.authoredConstruction(assetId,duration,system).withConstructionProgram(program);
        program.validateFor(cooked);
        for(SolumVfxResourceCatalog.Resource resource:resources)if(!outputs.containsKey(resource.id))retained.put(resource.id,resource);
        String jobs="{\"id\":\"geometry.fresh\",\"kind\":\"GEOMETRY\",\"parameters\":{\"mode\":\"FRESH_NATIVE_PREPARE_V1\",\"source_sha256\":"
            +q(hash(source.getBytes(StandardCharsets.UTF_8)))+",\"bindings\":["+bindings+"]},\"inputs\":[],\"outputs\":["+refs(outputs.values())
            +"],\"producer_sha256\":"+q(producer)+"}"+cacheJobs(retained,outputs,producer);
        String capsule="{\"schema\":\"solum.vfx.authoring-source/v1\",\"revision\":0,\"derived_recipe_sha256\":"
            +q(SolumVfxDocumentCodec.derivedRecipeSha256(cooked))+",\"semantic_program\":"+source+",\"resource_jobs\":["+jobs
            +"],\"provenance\":{\"scope\":\"Fresh native coefficients and verified resource import; not visual approval or source attestation\"}}";
        return cooked.withConstructionProgram(program.withSource(capsule.getBytes(StandardCharsets.UTF_8),cooked));
    }

    private static SolumVfxSystem.Layer freshLayer(String id,String mesh,String materialId,
            SolumVfxMaterialProgram shader,float lifetime) {
        SolumVfxSystem.BlendMode blend="opaque".equals(shader.blend)?SolumVfxSystem.BlendMode.OPAQUE:
            "add".equals(shader.blend)?SolumVfxSystem.BlendMode.ADDITIVE:SolumVfxSystem.BlendMode.ALPHA;
        SolumVfxSystem.MaterialDefinition material=new SolumVfxSystem.MaterialDefinition(
            materialId,1,SolumVfxColorSource.constant(1,1,1,1),SolumVfxParameterSource.constant(1),
            SolumVfxParameterSource.constant(1),blend,blend==SolumVfxSystem.BlendMode.OPAQUE?
            SolumVfxSystem.DepthBehavior.TEST_AND_WRITE:SolumVfxSystem.DepthBehavior.TEST_NO_WRITE,
            "none",1,1,SolumVfxParameterSource.constant(0),"none",false,false,false,false,false)
            .withAuthoredProgram(materialId,blend,shader.atlasColumns,shader.atlasRows,shader.atlas,
                shader.lit?SolumVfxSystem.LightingMode.SCENE_LIT:SolumVfxSystem.LightingMode.UNLIT);
        return new SolumVfxSystem.Layer(id,1,true,SolumVfxSystem.Space.WORLD,SolumVfxSystem.SpawnShape.POINT,
            SolumVfxSystem.RendererType.MESH,SolumVfxSystem.SurfaceFilter.ANY,1,
            SolumVfxParameterSource.constant(lifetime),SolumVfxParameterSource.constant(0),
            SolumVfxParameterSource.constant(1),material,
            new SolumVfxSystem.Module[]{SolumVfxSystem.Module.scalar("burst",SolumVfxSystem.ModuleType.INSTANT_BURST,
                SolumVfxParameterSource.constant(1))},
            new SolumVfxSystem.EventBinding[0],mesh,"none");
    }

    static String refs(Collection<SolumVfxResourceCatalog.Resource> resources) {
        StringBuilder out=new StringBuilder();
        for(SolumVfxResourceCatalog.Resource r:resources) {
            if(out.length()>0)out.append(',');
            out.append("{\"resource_id\":").append(q(r.id)).append(",\"sha256\":").append(q(r.sha256)).append('}');
        }
        return out.toString();
    }
    private static SolumVfxRecipe assemble(SolumVfxRecipe baseline,Plan v,SolumVfxResourceCatalog.Resource[] original)throws java.io.IOException {
        SolumVfxSystem.Layer[] layers=baseline.system.layers.clone();String[] ids=new String[layers.length];
        LinkedHashMap<String,SolumVfxResourceCatalog.Resource> outputs=new LinkedHashMap<>(),retained=new LinkedHashMap<>();
        StringBuilder bindings=new StringBuilder();
        for(int i=0;i<layers.length;i++) {
            SolumVfxSystem.Layer l=layers[i];need(l.birthProgram==null&&l.updateProgram==null,"source_vm_not_in_cook_contract");ids[i]=l.id;
            layers[i]=new SolumVfxSystem.Layer(l.id,l.revision+1,l.enabled,l.space,l.spawnShape,l.renderer,l.surfaceFilter,l.budget,
                SolumVfxParameterSource.constant((float)(v.phases[i][1]-v.phases[i][0])),l.spawnRadius,l.size,l.material,l.modules,l.events,
                v.meshes[i].id,l.maskResourceId,l.coverageMode);
            outputs.put(v.meshes[i].id,v.meshes[i]);
            if(i>0)bindings.append(',');
            bindings.append("{\"semantic_layer\":").append(q(v.rows[i][1])).append(",\"derived_layer\":").append(q(l.id))
                .append(",\"capability\":").append(q(v.rows[i][2])).append(",\"packet_sha256\":").append(q(hash(v.packets[i]))).append('}');
        }
        for(SolumVfxResourceCatalog.Resource r:original)if(!outputs.containsKey(r.id))retained.put(r.id,r);
        SolumVfxConstructionProgram program=new SolumVfxConstructionProgram(ids,v.phases,v.packets);
        SolumVfxRecipe cooked=baseline.withDuration(v.duration).withSystem(baseline.system.withLayers(layers)).withConstructionProgram(program);
        String digest=SolumVfxDocumentCodec.derivedRecipeSha256(cooked);
        String jobs="{\"id\":\"geometry.recook\",\"kind\":\"GEOMETRY\",\"parameters\":{\"mode\":\"INCREMENTAL_PROVEN_TRANSLATION_DELAY_ONLY\",\"template_sha256\":"+q(v.template)
            +",\"source_sha256\":"+q(hash(v.source.getBytes(StandardCharsets.UTF_8)))+",\"bindings\":["+bindings+"]},\"inputs\":[],\"outputs\":["+refs(outputs.values())+"],\"producer_sha256\":"+q(v.producer)+"}";
        jobs+=cacheJobs(retained,outputs,v.producer);
        String source="{\"schema\":\"solum.vfx.authoring-source/v1\",\"revision\":1,\"derived_recipe_sha256\":"+q(digest)
            +",\"semantic_program\":"+v.source+",\"resource_jobs\":["+jobs+"],\"provenance\":{\"scope\":\"Actual incremental geometry resource cook; native validation; not general compiler or visual proof\"}}";
        return cooked.withConstructionProgram(program.withSource(source.getBytes(StandardCharsets.UTF_8),cooked));
    }

    private static String cacheJobs(LinkedHashMap<String,SolumVfxResourceCatalog.Resource> retained,
            LinkedHashMap<String,SolumVfxResourceCatalog.Resource> outputs,String producer)throws IOException {
        StringBuilder jobs=new StringBuilder();
        for(SolumVfxResourceCatalog.Type type:SolumVfxResourceCatalog.Type.values()) {
            List<SolumVfxResourceCatalog.Resource> values=new ArrayList<>();
            LinkedHashMap<String,SolumVfxResourceCatalog.Resource> inputs=new LinkedHashMap<>();
            for(SolumVfxResourceCatalog.Resource r:retained.values())if(r.type==type) {
                values.add(r);
                if(type==SolumVfxResourceCatalog.Type.MATERIAL&&r.materialPath==SolumVfxResourceCatalog.MaterialPath.AUTHORED_FUNCTION) {
                    SolumVfxMaterialProgram material=SolumVfxMaterialProgram.decode(SolumVfxProjectResources.readVerified(r));
                    for(String id:material.textureIds) {
                        SolumVfxResourceCatalog.Resource texture=retained.get(id);if(texture==null)texture=outputs.get(id);
                        need(texture!=null,"CACHE_MATERIAL_INPUT_MISSING");inputs.put(id,texture);
                    }
                }
            }
            if(values.isEmpty())continue;
            String kind=type==SolumVfxResourceCatalog.Type.MESH?"GEOMETRY":type==SolumVfxResourceCatalog.Type.MATERIAL?"MATERIAL_FUNCTIONS":"TEXTURE_PREPARE";
            need(values.size()<=32&&inputs.size()<=32,"CACHE_JOB_BUDGET");
            jobs.append(",{\"id\":").append(q("cache.reuse."+type)).append(",\"kind\":").append(q(kind))
                .append(",\"parameters\":{\"mode\":\"VERIFIED_IMMUTABLE_CACHE_REUSE_NOT_GENERATION\"},\"inputs\":[")
                .append(refs(inputs.values())).append("],\"outputs\":[").append(refs(values)).append("],\"producer_sha256\":")
                .append(q(producer)).append("}");
        }
        return jobs.toString();
    }
}
