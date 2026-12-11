package com.solum.engine.vfx;

import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import java.nio.file.Files;
import java.nio.file.Paths;
import java.util.Arrays;

/** Cold document/data proof only. No history/runtime/renderer acceptance. */
public final class SolumVfxStagePersistenceCheck {
    private static void check(boolean value,String reason){if(!value)throw new AssertionError(reason);}
    static SolumVfxRecipe base() {
        SolumVfxSystem.Layer seed=SolumVfxSystem.authoringLayer("typed");
        SolumVfxSystem.Layer layer=new SolumVfxSystem.Layer("typed",1,true,
            SolumVfxSystem.Space.WORLD,SolumVfxSystem.SpawnShape.POINT,SolumVfxSystem.RendererType.MESH,
            SolumVfxSystem.SurfaceFilter.ANY,1,SolumVfxParameterSource.constant(1),
            SolumVfxParameterSource.constant(0),SolumVfxParameterSource.constant(1),seed.material,
            new SolumVfxSystem.Module[0],new SolumVfxSystem.EventBinding[0],"procedural.mesh.core","hero_atlas");
        byte[] geometry=new byte[56+3*80+3*2];ByteBuffer b=ByteBuffer.wrap(geometry).order(ByteOrder.LITTLE_ENDIAN);
        b.put(new byte[]{'S','V','X','F','U','N','C','1'}).putInt(3).putInt(3);
        // Deliberately framing-only triangle packet;not a rendered effect.
        SolumVfxConstructionProgram p=new SolumVfxConstructionProgram(new String[]{"typed"},new double[][]{{0,1,0,0,0}},new byte[][]{geometry});
        SolumVfxSystem system=new SolumVfxSystem("typed",1,new SolumVfxSystem.Layer[]{layer},SolumVfxRecipeCompiler.CAPABILITY_ID,"none");
        return SolumVfxRecipe.heroProjectile().withSystem(system).withConstructionProgram(p);
    }
    private static void verify(SolumVfxRecipe r,byte[] original) {
        SolumVfxStageProgramme p=r.constructionProgram.stageProgramme(0);
        check(p!=null&&p.capacity==3&&p.fieldCount==5,"stage metadata");
        check(Arrays.equals(p.encode(),original),"stage bytes differ");
        check(p.sourceJson().contains("stage-programme/v1"),"source lost");
        check(r.constructionProgram.hasStageProgrammes(),"stage presence lost");
        r.constructionProgram.validateFor(r);
        byte[] changed=p.encode();changed[0]=0;
        check(Arrays.equals(p.encode(),original),"borrowed mutable packet");
        byte[] shader=p.updateSpirv();shader[0]=0;
        check(p.updateSpirv()[0]!=0,"borrowed mutable shader");
        SolumVfxRecipe copy=r.copyForAuthoring();check(Arrays.equals(copy.constructionProgram.stageProgramme(0).encode(),original),"copy drops stage");
    }
    public static void main(String[] args)throws Exception {
        byte[] packet=Files.readAllBytes(Paths.get(args[1]));
        if("carrier".equals(args[0])) {
            java.nio.file.Path root=Paths.get(args[2]);Files.createDirectories(root);
            ByteBuffer bytes=ByteBuffer.allocate(28+3*32+6).order(ByteOrder.LITTLE_ENDIAN);
            bytes.put(new byte[]{'S','V','X','M','E','S','H','3'}).putInt(3).putInt(3).putInt(3).putInt(8).putInt(1);
            for(float[] point:new float[][]{{-.8f,-.6f,0},{-.2f,-.6f,0},{-.5f,.3f,0}})
                bytes.putFloat(point[0]).putFloat(point[1]).putFloat(point[2]).putFloat(0).putFloat(0).putFloat(0).putFloat(0).putFloat(1);
            bytes.putShort((short)0).putShort((short)1).putShort((short)2);Files.write(root.resolve("mesh.bin"),bytes.array());
            SolumVfxResourceCatalog.Resource mesh=SolumVfxProjectResources.mesh(root,"mesh.bin","typed_base",3,3,
                SolumVfxResourceCatalog.MeshCoordinateBasis.SOLUM_Y_UP);
            try(AutoCloseable scope=SolumVfxProjectResources.activate(new SolumVfxResourceCatalog.Resource[]{mesh})) {
                SolumVfxRecipe plain=base();SolumVfxSystem.Layer old=plain.system.layers[0];
                SolumVfxSystem.Layer layer=new SolumVfxSystem.Layer(old.id,old.revision,old.enabled,old.space,old.spawnShape,
                    old.renderer,old.surfaceFilter,old.budget,old.lifetime,old.spawnRadius,old.size,old.material,old.modules,old.events,mesh.id,old.maskResourceId);
                SolumVfxConstructionProgram programme=plain.constructionProgram.withStageMeshProgramme("typed",SolumVfxStageProgramme.decode(packet),mesh);
                SolumVfxRecipe candidate=plain.withSystem(new SolumVfxSystem(plain.system.id,plain.system.revision,
                    new SolumVfxSystem.Layer[]{layer},plain.system.capabilityId,plain.system.eventChannelId)).withConstructionProgram(programme);
                check(programme.stageBaseMesh(0,mesh.id)==mesh,"base mesh hash binding");
                String wire=SolumVfxDocumentCodec.encode(candidate);SolumVfxRecipe decoded=SolumVfxDocumentCodec.decode(wire);
                check(wire.equals(SolumVfxDocumentCodec.encode(decoded)),"base carrier wire roundtrip");
                check(decoded.constructionProgram.stageBaseMesh(0,mesh.id)==mesh,"reopened base binding");
                SolumVfxRecipeCompiler.Result missing=new SolumVfxRecipeCompiler().compile(candidate);
                check(!missing.accepted()&&missing.reason.contains("TRUSTED_COMPILER_REQUIRED"),"missing compiler:"+missing.reason);
                SolumVfxRecipeCompiler.Result accepted=new SolumVfxRecipeCompiler((source,capacity)->packet).compile(candidate);
                check(accepted.accepted(),"configured source compiler:"+accepted.reason);
                check(accepted.compiled.stageProgramme(0)!=null,"compiled admission token lost");
                check(accepted.compiled.stageProgramme(0).sourceSha256().equals(programme.stageProgramme(0).sourceSha256),"compiled source identity");
                check(accepted.compiled.stageMeshInput(0)!=null,"portable mesh input lost");
                byte[] seedCopy=accepted.compiled.stageMeshInput(0).seed();seedCopy[0]^=1;
                check(!Arrays.equals(seedCopy,accepted.compiled.stageMeshInput(0).seed()),"borrowed prepared seed");
                // Hash-correct but source-wrong input binding:both position
                // and velocity are float3,so framing alone cannot detect it.
                byte[] forged=packet.clone();ByteBuffer body=ByteBuffer.wrap(forged).order(ByteOrder.LITTLE_ENDIAN);
                check(forged[7]=='2',"typed port ABI2 missing");
                body.position(12+body.getInt(8)+32);body.getInt();int fields=body.getInt();
                for(int f=0;f<fields;f++){int name=Short.toUnsignedInt(body.getShort());body.position(body.position()+name+2);}
                body.position(body.position()+fields*16+4);body.putShort((short)1);
                byte[] hash=java.security.MessageDigest.getInstance("SHA-256").digest(Arrays.copyOf(forged,forged.length-32));
                System.arraycopy(hash,0,forged,forged.length-32,32);
                SolumVfxStageProgramme changed=SolumVfxStageProgramme.decode(forged);boolean denied=false;
                try{changed.admit((source,capacity)->packet);}catch(IllegalArgumentException expected){denied=expected.getMessage().contains("SOURCE_CACHE_MISMATCH");}
                check(denied,"source-wrong typed ports admitted by valid hash");
                boolean wrong=false;try{programme.stageBaseMesh(0,"procedural.mesh.core");}catch(IllegalArgumentException expected){wrong=true;}
                check(wrong,"different base accepted");
            }
        } else if("create".equals(args[0])) {
            SolumVfxStageProgramme stage=SolumVfxStageProgramme.decode(packet);byte[] cloned=packet.clone();
            SolumVfxRecipe plain=base();String legacy=SolumVfxDocumentCodec.encode(plain);
            check(legacy.startsWith(SolumVfxDocumentCodec.CONSTRUCTION_SCHEMA+"\n"),"legacy version changed");
            SolumVfxRecipe r=plain.withConstructionProgram(plain.constructionProgram.withStageProgramme("typed",stage));
            verify(r,cloned);String wire=SolumVfxDocumentCodec.encode(r);
            check(wire.startsWith(SolumVfxDocumentCodec.STAGE_SCHEMA+"\n"),"explicit stage schema missing");
            check(!SolumVfxDocumentCodec.derivedRecipeSha256(plain).equals(SolumVfxDocumentCodec.derivedRecipeSha256(r)),"derived hash ignores stage");
            verify(SolumVfxDocumentCodec.decode(wire),cloned);
            SolumVfxRecipe removed=r.withConstructionProgram(r.constructionProgram.withStageProgramme("typed",null));
            check(legacy.equals(SolumVfxDocumentCodec.encode(removed)),"legacy wire not restored");
            for(int offset:new int[]{0,20,packet.length/2,packet.length-1}) {
                byte[] damaged=packet.clone();damaged[offset]^=1;boolean rejected=false;
                try {SolumVfxStageProgramme.decode(damaged);}catch(IllegalArgumentException expected){rejected=true;}
                check(rejected,"corrupted packet accepted");
            }
            SolumVfxDocumentFile.writeAtomic(Paths.get(args[2]),wire);
        } else if("reopen".equals(args[0])) {
            String wire=SolumVfxDocumentFile.read(Paths.get(args[2]));SolumVfxRecipe r=SolumVfxDocumentCodec.decode(wire);
            verify(r,packet);check(wire.equals(SolumVfxDocumentCodec.encode(r)),"reopen normalization");
            SolumVfxAuthoringApi api=new SolumVfxAuthoringApi();long revision=api.documentRevision();String old=api.exportDocument();
            // Product executor binding not yet admitted:do not fake undo/redo
            // acceptance by bypassing the existing native-preparation gate.
            check(!api.loadDocument(wire,revision),"unbound stage unexpectedly activated");
            check(api.documentRevision()==revision&&old.equals(api.exportDocument())&&!api.canUndo(),"rejected load changed history");
        } else throw new IllegalArgumentException("mode");
        System.out.println("STAGE_COLD_DOCUMENT_"+args[0]+"_PASS;runtime_and_history_acceptance=NOT_CONNECTED");
    }
}
