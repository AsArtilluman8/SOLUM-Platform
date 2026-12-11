package com.solum.engine.vfx;

import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.util.HashSet;

/** Cold SOURCE compiler boundary. Imported bytes cannot select the compiler.
 * Admission binds both original, fully bound bodies to one immutable native
 * dataset ABI. This class never evaluates particles or advances a clock. */
public final class SolumVfxSourceGpuProgramme {
    public static final String SOURCE_REVISION="bd14f12b6ec2153ef168a4ae958be8f68d3cd68b";
    /** Application-owned source compiler/import-cache authority. Implementations
     * must verify their source/kernel manifest, not trust imported hash claims. */
    public interface Compiler {
        Artifact compile(SolumVfxBirthProgram spawn,SolumVfxBirthProgram update,int capacity);
    }
    /** Cold application-owned cache of VERIFIED offline compiler output.
     * This is not a file loader or an assertion that hash claims from an
     * imported manifest are trusted. The importer must verify those first.
     * Exact bound-body identity selects a packet; an asset-name match does not.
     * No cache mutation, shader compilation or lookup occurs in the tick path. */
    public static Compiler cachedCompiler(Artifact... verified) {
        need(verified!=null&&verified.length>0&&verified.length<=SolumVfxSystem.MAX_LAYERS,"CACHE_BUDGET");
        final Artifact[] entries=verified.clone();
        for(int i=0;i<entries.length;i++) {
            Artifact a=entries[i];need(a!=null&&SOURCE_REVISION.equals(a.revision)
                &&a.spawnIdentity!=null&&a.updateIdentity!=null&&a.spawnBodySha256!=null&&a.updateBodySha256!=null,"CACHE_IDENTITY");
            for(int j=0;j<i;j++) {
                Artifact b=entries[j];
                need(!(a.capacity==b.capacity&&a.spawnIdentity.equals(b.spawnIdentity)&&a.updateIdentity.equals(b.updateIdentity)
                    &&a.spawnBodySha256.equals(b.spawnBodySha256)&&a.updateBodySha256.equals(b.updateBodySha256)),"CACHE_AMBIGUOUS_BODY");
            }
        }
        return (spawn,update,capacity)->{
            need(spawn!=null&&update!=null,"CACHE_SOURCE_PAIR");
            String s=bodySha256(spawn),u=bodySha256(update);
            for(Artifact a:entries)if(a.capacity==capacity&&a.spawnIdentity.equals(spawn.sourceIdentity)
                &&a.updateIdentity.equals(update.sourceIdentity)&&a.spawnBodySha256.equals(s)&&a.updateBodySha256.equals(u))return a;
            throw new IllegalArgumentException("OWNER=SolumVfxSourceGpuProgramme REASON_CODE=CACHE_BOUND_BODY_NOT_FOUND"
                +" INPUT_STATE=COLD_COMPILE EXPECTED=EXACT_VERIFIED_SOURCE_OUTPUT ACTUAL=UNAVAILABLE ACTION_TAKEN=NO_GPU_CREATION");
        };
    }
    public static final class Artifact {
        final String revision,spawnIdentity,updateIdentity;
        final String spawnBodySha256,updateBodySha256;
        final byte[] spawn,update,compact,seed;
        final String[] names;
        final int[] kinds,widths;
        final int capacity,verticesPerParticle,indicesPerParticle;
        final SolumVfxSystem.RendererType renderer;
        private final SolumVfxStageProgramme projection;
        private final SolumVfxResourceCatalog.Resource mesh;
        /** Compiler output only, NOT execution permission. Defensive copies and
         * budgets apply before any clone of externally supplied data. */
        public Artifact(String revision,String spawnIdentity,String updateIdentity,
                String spawnBodySha256,String updateBodySha256,byte[] spawn,byte[] update,byte[] compact,
                byte[] seed,int capacity,String[] names,int[] kinds,int[] widths,
                int verticesPerParticle,int indicesPerParticle,SolumVfxStageProgramme projection,
                SolumVfxResourceCatalog.Resource mesh) {
            this(revision,spawnIdentity,updateIdentity,spawnBodySha256,updateBodySha256,spawn,update,compact,
                seed,capacity,names,kinds,widths,verticesPerParticle,indicesPerParticle,projection,mesh,SolumVfxSystem.RendererType.MESH);
        }
        /** Explicit native primitive contract;the simulation/kernel owner is unchanged. */
        public Artifact(String revision,String spawnIdentity,String updateIdentity,
                String spawnBodySha256,String updateBodySha256,byte[] spawn,byte[] update,byte[] compact,
                byte[] seed,int capacity,String[] names,int[] kinds,int[] widths,
                int verticesPerParticle,int indicesPerParticle,SolumVfxStageProgramme projection,
                SolumVfxResourceCatalog.Resource mesh,SolumVfxSystem.RendererType renderer) {
            need(renderer==SolumVfxSystem.RendererType.MESH||renderer==SolumVfxSystem.RendererType.SPRITE,"NATIVE_PRIMITIVE_PROFILE");
            need(renderer!=SolumVfxSystem.RendererType.SPRITE||verticesPerParticle==4&&indicesPerParticle==6,"SPRITE_QUAD_TOPOLOGY");
            this.renderer=renderer;
            need(capacity>=1&&capacity<=4096&&names!=null&&names.length>=1&&names.length<=256
                &&kinds!=null&&widths!=null&&kinds.length==names.length&&widths.length==names.length,"LAYOUT");
            need(seed!=null&&seed.length==(long)capacity*names.length*16,"SEED_SIZE");
            kernel(spawn);kernel(update);kernel(compact);
            need(verticesPerParticle>=3&&indicesPerParticle>=3&&indicesPerParticle%3==0
                &&(long)verticesPerParticle*capacity<=4096&&(long)indicesPerParticle*capacity<=49152,"TOPOLOGY_BUDGET");
            this.revision=revision;this.spawnIdentity=spawnIdentity;this.updateIdentity=updateIdentity;
            this.spawnBodySha256=spawnBodySha256;this.updateBodySha256=updateBodySha256;
            this.spawn=spawn.clone();this.update=update.clone();this.compact=compact.clone();this.seed=seed.clone();
            this.capacity=capacity;this.names=names.clone();this.kinds=kinds.clone();this.widths=widths.clone();
            this.verticesPerParticle=verticesPerParticle;this.indicesPerParticle=indicesPerParticle;
            need(projection!=null&&projection.hasParticleInput()&&mesh!=null
                &&mesh.projectFile!=null&&mesh.type==SolumVfxResourceCatalog.Type.MESH
                &&mesh.meshCoordinateBasis==SolumVfxResourceCatalog.MeshCoordinateBasis.SOLUM_Y_UP,"PROJECTION_AND_PROJECT_MESH");
            this.projection=projection;this.mesh=mesh;
            HashSet<String> seen=new HashSet<>();
            ByteBuffer values=ByteBuffer.wrap(this.seed).order(ByteOrder.LITTLE_ENDIAN);
            for(int field=0;field<names.length;field++) {
                need(names[field]!=null&&names[field].matches("[A-Za-z][A-Za-z0-9_.]{0,95}")
                    &&seen.add(names[field])&&kinds[field]>=0&&kinds[field]<=2
                    &&widths[field]>=1&&widths[field]<=4,"FIELD_LAYOUT");
                for(int row=0;row<capacity;row++)for(int lane=0;lane<4;lane++) {
                    int bits=values.getInt((row*names.length+field)*16+lane*4);
                    need(lane>=widths[field]?bits==0:kinds[field]==0?Float.isFinite(Float.intBitsToFloat(bits))
                        :kinds[field]!=2||bits==0||bits==Float.floatToRawIntBits(1f),"SEED_VALUE");
                }
            }
            need(seen.contains("DataInstance.Alive"),"ALIVE_FIELD_REQUIRED");
            for(int i=0;i<names.length;i++)if(names[i].equals("DataInstance.Alive"))
                need(kinds[i]==2&&widths[i]==1,"ALIVE_FIELD_TYPE");
        }
    }
    static final class Admitted {
        final Artifact artifact;
        private Admitted(Artifact artifact){this.artifact=artifact;}
        int verticesPerParticle(){return artifact.verticesPerParticle;}
        int indicesPerParticle(){return artifact.indicesPerParticle;}
        int capacity(){return artifact.capacity;}
        SolumVfxStageMeshInput prepareMesh(SolumVfxStageProgramme.Compiler compiler)throws java.io.IOException {
            SolumVfxStageMeshInput input=SolumVfxStageMeshInput.prepare(artifact.projection.admit(compiler),
                SolumVfxIndexedMesh.decode(SolumVfxProjectResources.readVerified(artifact.mesh),artifact.mesh.vertexCount,artifact.mesh.indexCount));
            requireMesh(input);return input;
        }
        void requireMesh(SolumVfxStageMeshInput input) {
            need(input!=null&&input.admitted.programme.hasParticleInput(),"LINKED_PROJECTION_REQUIRED");
            input.admitted.programme.particleInput().requireProducer(artifact.names,artifact.kinds,artifact.widths,artifact.capacity);
            need(input.admitted.programme.capacity==(long)artifact.capacity*artifact.verticesPerParticle,"MESH_CAPACITY");
            short[] indices=input.indices();need(indices.length==(long)artifact.capacity*artifact.indicesPerParticle,"INDEX_CAPACITY");
            for(int i=0;i<indices.length;i++) {
                int row=i/artifact.indicesPerParticle,index=Short.toUnsignedInt(indices[i]);
                need(index>=row*artifact.verticesPerParticle&&index<(row+1)*artifact.verticesPerParticle,"CROSS_PARTICLE_INDEX");
            }
        }
    }
    static Admitted admit(SolumVfxSystem.Layer layer,Compiler compiler) {
        need(compiler!=null,"COMPILER_REQUIRED");
        SolumVfxBirthProgram spawn=layer.birthProgram,update=layer.updateProgram;
        need(spawn!=null&&update!=null&&spawn.gpu&&update.gpu&&!spawn.updateProgram&&update.updateProgram
            &&spawn.localSpace==update.localSpace&&spawn.sourceSha256.equals(update.sourceSha256)
            &&spawn.sourceIdentity!=null&&spawn.sourceIdentity.endsWith(".SpawnScript")
            &&(spawn.sourceIdentity.substring(0,spawn.sourceIdentity.length()-12)+".UpdateScript").equals(update.sourceIdentity),"SOURCE_PAIR");
        need(layer.space==(spawn.localSpace?SolumVfxSystem.Space.ENTITY:SolumVfxSystem.Space.WORLD)
            &&(layer.renderer==SolumVfxSystem.RendererType.MESH||layer.renderer==SolumVfxSystem.RendererType.SPRITE)&&layer.surfaceFilter==SolumVfxSystem.SurfaceFilter.ANY
            &&layer.events.length==0,"SOURCE_MESH_PROJECTION_PROFILE_REQUIRED");
        Artifact output=compiler.compile(spawn,update,layer.budget);
        need(output!=null&&SOURCE_REVISION.equals(output.revision)&&output.capacity==layer.budget
            &&spawn.sourceIdentity.equals(output.spawnIdentity)&&update.sourceIdentity.equals(output.updateIdentity)
            &&bodySha256(spawn).equals(output.spawnBodySha256)&&bodySha256(update).equals(output.updateBodySha256),"COMPILER_SOURCE_IDENTITY");
        need(output.renderer==layer.renderer,"NATIVE_PRIMITIVE_BINDING_MISMATCH");
        if(layer.renderer==SolumVfxSystem.RendererType.SPRITE) {
            String space=spawn.localSpace?"Local":"World";
            for(String axis:new String[]{"Right","Up"})for(String component:new String[]{"X","Y","Z"})
                need(output.projection.hasFrameKey("SOLUM.View."+axis+space+"."+component),"SPRITE_CURRENT_VIEW_BINDING_REQUIRED");
        }
        return new Admitted(output);
    }
    /** Fingerprint includes bound constants, not only original asset hash. */
    public static String bodySha256(SolumVfxBirthProgram body) {
        try {
            byte[] bytes=MessageDigest.getInstance("SHA-256").digest(body.canonicalJson().getBytes(StandardCharsets.UTF_8));
            StringBuilder out=new StringBuilder(64);for(byte b:bytes)out.append(String.format(java.util.Locale.ROOT,"%02x",b&255));
            return out.toString();
        }catch(java.security.NoSuchAlgorithmException failure){throw new IllegalStateException(failure);}
    }
    private static void kernel(byte[] bytes) {
        need(bytes!=null&&bytes.length>=20&&bytes.length<=256*1024&&bytes.length%4==0
            &&ByteBuffer.wrap(bytes).order(ByteOrder.LITTLE_ENDIAN).getInt()==0x07230203,"KERNEL_FRAME");
    }
    private static void need(boolean ok,String reason) {
        if(!ok)throw new IllegalArgumentException("OWNER=SolumVfxSourceGpuProgramme REASON_CODE="+reason
            +" INPUT_STATE=COLD_COMPILATION EXPECTED=EXACT_BOUND_SOURCE_AND_DATASET ACTUAL=REJECTED ACTION_TAKEN=NO_GPU_CREATION");
    }
    private SolumVfxSourceGpuProgramme(){}
}
