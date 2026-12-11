package com.solum.engine.vfx;
import java.nio.file.*;
import java.nio.charset.StandardCharsets;
import java.util.Arrays;
/** Cold v7/source/RGB/tint regression. Not runtime/history/renderer acceptance. */
public final class SolumVfxStageSourceCheck {
    static void need(boolean value,String reason){if(!value)throw new AssertionError(reason);}
    static void verify(SolumVfxRecipe recipe,byte[] packet,float red) {
        need(recipe.constructionProgram.hasSource()&&recipe.constructionProgram.hasStageProgrammes(),"source_or_stage_lost");
        need(Arrays.equals(recipe.constructionProgram.stageProgramme(0).encode(),packet),"stage_changed");
        SolumVfxSystem.MaterialDefinition material=recipe.system.layers[0].material;
        need(material.features.emissionMode==SolumVfxSystem.EmissionRampMode.DENSITY_RGB,"v7_rgb_lost");
        float[] rgba=new float[4];material.color.sample(0,0,rgba);
        need(Math.abs(rgba[0]-red)<1e-5&&Math.abs(rgba[3]-.8f)<1e-5,"tint_lost");
        recipe.constructionProgram.validateFor(recipe);
    }
    public static void main(String[] args)throws Exception {
        byte[] packet=Files.readAllBytes(Paths.get(args[1]));
        if(args[0].equals("create")) {
            SolumVfxRecipe base=SolumVfxStagePersistenceCheck.base();
            SolumVfxSystem.Layer layer=base.system.layers[0];
            SolumVfxSystem.MaterialFeatureSet features=SolumVfxSystem.MaterialFeatureSet.of(
                "none","fixture.emission","none","none","none",0,1,0,0,0,0,0)
                .withEmissionMode(SolumVfxSystem.EmissionRampMode.DENSITY_RGB);
            layer=layer.withMaterialDefinition(layer.material.withMaterialFeatures(features)
                .withColorSource(SolumVfxColorSource.constant(.2f,.3f,.4f,.8f)));
            SolumVfxRecipe recipe=base.withSystem(base.system.withLayers(new SolumVfxSystem.Layer[]{layer}));
            recipe=recipe.withConstructionProgram(recipe.constructionProgram.withStageProgramme("typed",SolumVfxStageProgramme.decode(packet)));
            String source=new String(Files.readAllBytes(Paths.get(args[2])),StandardCharsets.UTF_8);
            String capsule="{\"schema\":\"solum.vfx.authoring-source/v1\",\"revision\":0,\"derived_recipe_sha256\":\""
                +SolumVfxDocumentCodec.derivedRecipeSha256(recipe)+"\",\"semantic_program\":"+source
                +",\"resource_jobs\":[],\"provenance\":{\"scope\":\"cold framing source/tint fixture,not GPU semantics\"}}";
            recipe=recipe.withConstructionProgram(recipe.constructionProgram.withSource(capsule.getBytes(StandardCharsets.UTF_8),recipe));
            verify(recipe,packet,.2f);
            String original=SolumVfxDocumentCodec.encode(recipe);
            need(original.startsWith(SolumVfxDocumentCodec.STAGE_SOURCE_SCHEMA+"\n"),"v7_schema_missing");
            try{recipe.constructionProgram.withStageProgramme("typed",null);throw new AssertionError("implicit_source_drop");}
            catch(IllegalArgumentException expected){need(expected.getMessage().contains("STAGE_SOURCE_REBIND_REQUIRED"),"wrong_rebind_reason");}
            need(original.equals(SolumVfxDocumentCodec.encode(recipe)),"failed_rebind_mutated_original");
            float[] tint={.6f,.3f,.4f,.8f};
            SolumVfxSystem.Layer changed=layer.withMaterialDefinition(layer.material.withColorSource(
                SolumVfxColorSource.constant(tint[0],tint[1],tint[2],tint[3])));
            SolumVfxRecipe after=recipe.withSystem(recipe.system.withLayers(new SolumVfxSystem.Layer[]{changed}));
            after=after.withConstructionProgram(recipe.constructionProgram.withLayerTint(recipe,after,"typed",tint));
            verify(after,packet,.6f);verify(recipe,packet,.2f);
            need(after.constructionProgram.sourceJson().contains("instance_tint"),"source_tint_not_recorded");
            String wire=SolumVfxDocumentCodec.encode(after);
            need(wire.equals(SolumVfxDocumentCodec.encode(SolumVfxDocumentCodec.decode(wire))),"v7_roundtrip_not_exact");
            SolumVfxDocumentFile.writeAtomic(Paths.get(args[3]),wire);
        } else if(args[0].equals("reopen")) {
            String wire=SolumVfxDocumentFile.read(Paths.get(args[3]));
            verify(SolumVfxDocumentCodec.decode(wire),packet,.6f);
            SolumVfxAuthoringApi api=new SolumVfxAuthoringApi();String previous=api.exportDocument();long revision=api.documentRevision();
            need(!api.loadDocument(wire,revision),"unbound_stage_runtime_admitted");
            need(api.documentRevision()==revision&&previous.equals(api.exportDocument())&&!api.canUndo(),"unbound_load_mutated_history");
            System.out.println("LOAD_REJECTION="+api.status());
        } else throw new IllegalArgumentException("mode");
        System.out.println("STAGE_V7_SOURCE_RGB_TINT_"+args[0]+"_PASS;runtime_and_history_execution=NOT_CONNECTED");
    }
}
