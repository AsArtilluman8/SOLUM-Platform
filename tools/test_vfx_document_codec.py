"""Exact field-level persistence proof; intentionally not device/visual proof."""
import pathlib
import os
import subprocess
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
HARNESS = r'''
package com.solum.engine.vfx;
import com.solum.engine.runtime.authoring.SolumCurveAssetV1;
import com.solum.engine.vfx.SolumVfxSystem.*;
import com.solum.engine.vfx.SolumVfxSystem.Module;
import java.lang.reflect.*;
import java.nio.file.*;
import java.util.*;

public final class DocumentCodecProof {
    static int comparisons;
    static void check(boolean ok,String reason) { if(!ok)throw new AssertionError(reason); }
    static void same(Object a,Object b,String path) throws Exception {
        comparisons++;
        if(a==null||b==null) { check(a==b,"null "+path); return; }
        check(a.getClass()==b.getClass() || a instanceof List && b instanceof List,"type "+path);
        if(a instanceof List) {
            List<?> aa=(List<?>)a, bb=(List<?>)b;
            check(aa.size()==bb.size(),"list size "+path);
            for(int i=0;i<aa.size();i++)same(aa.get(i),bb.get(i),path+"["+i+"]");
        } else if(a.getClass().isArray()) {
            check(Array.getLength(a)==Array.getLength(b),"array size "+path);
            for(int i=0;i<Array.getLength(a);i++)same(Array.get(a,i),Array.get(b,i),path+"["+i+"]");
        } else if(a instanceof Number || a instanceof Boolean || a instanceof String || a instanceof Enum) {
            check(a.equals(b),"value "+path+" expected="+a+" actual="+b);
        } else {
            check(a.getClass().getName().startsWith("com.solum."),"unexpected reflection "+path);
            for(Field f:a.getClass().getDeclaredFields()) if(!Modifier.isStatic(f.getModifiers())) {
                f.setAccessible(true);
                same(f.get(a),f.get(b),path+"."+f.getName());
            }
        }
    }
    interface Action { void run() throws Exception; }
    static void fields(Class<?> type,String expected) {
        Set<String> names=new TreeSet<>();
        for(Field field:type.getDeclaredFields())if(!Modifier.isStatic(field.getModifiers()))names.add(field.getName());
        check(names.equals(new TreeSet<>(Arrays.asList(expected.split(" ")))),
            "Document schema field coverage changed for "+type.getSimpleName()+": "+names);
    }
    static void reject(Action action,String reason) throws Exception {
        try { action.run(); throw new AssertionError("accepted "+reason); }
        catch(IllegalArgumentException expected) {
            check(expected.getMessage().contains(reason),"wrong rejection "+expected.getMessage());
        }
    }
    static SolumVfxRecipe wrap(SolumVfxSystem system) {
        return new SolumVfxRecipe("native.test",37,SolumVfxRecipe.Archetype.FIRE,
            SolumVfxRecipe.Attachment.WEAPON,SolumVfxRecipe.SurfaceSemantic.WATER,
            SolumVfxRecipe.ColorTheme.CUSTOM,.12345679f,.9876543f,.3f,.4f,.5f,.6f,
            true,true,true,true,1.1234567f,2.9876543f,-0.0f,3.1234567f,.00001234567f,
            17,1234.5678f,system,null,null);
    }
    static SolumVfxRecipe fixture(SolumVfxParameterSource parameter,SolumVfxColorSource color) {
        SolumVfxParameterSource v=SolumVfxParameterSource.constant(.12345679f);
        MaterialFeatureSet features=MaterialFeatureSet.of("opacity","emissive","remap","normal","flow",
            .12345679f,.23456789f,.3456789f,.4567891f,.1234567f,-.7654321f,.8765432f)
            .withEmissionMode(EmissionRampMode.DENSITY_RGB);
        MaterialDefinition material=new MaterialDefinition("full.material",19,color,parameter,v,
            BlendMode.PREMULTIPLIED,DepthBehavior.SOFT_PARTICLE_HOOK,"texture",7,9,v,"dissolve",
            true,true,true,true,true,v,parameter,AtlasPlayback.VARIANT,"erosion",
            1.1234567f,2.1234567f,-.12345679f,.23456789f,true,LightingMode.SCENE_LIT,3.1234567f,features);
        Module module=new Module("full.module",Stage.EVENT,ModuleType.TURBULENCE,false,
            parameter,v,parameter,v,CollisionMode.RAY_SEGMENT,CollisionResponse.SPAWN_EVENT);
        EventBinding event=new EventBinding("full.event",EventTrigger.ON_DISTANCE,EventActionType.SPAWN_CHILD,
            "self",parameter,SolumVfxWorldEffectRequest.Type.NONE);
        Layer layer=new Layer("full.layer",23,false,Space.PARENT,SpawnShape.SPHERE,
            RendererType.FLIPBOOK,SurfaceFilter.METAL,17,parameter,v,v,material,
            new Module[]{module},new EventBinding[]{event},"mesh","mask",CoverageMode.CUTOUT_DIAMOND);
        return wrap(new SolumVfxSystem("full.system",29,new Layer[]{layer},"capability","channel"));
    }
    public static void main(String[] args) throws Exception {
        // Schema lock: adding a model field must prompt an explicit persistence decision,
        // even when its default value would accidentally pass a roundtrip comparison.
        fields(SolumVfxRecipe.class,"id revision archetype attachment previewSurface colorTheme primaryR primaryG primaryB accentR accentG accentB sprite ribbon mesh light intensity size speed durationSeconds ribbonWidth sparkBudget lightIntensity system sourceIdentity recordedStateSha256 constructionProgram");
        fields(SolumVfxConstructionProgram.class,"ids phases geometry sourceJson");
        fields(SolumVfxSystem.class,"id revision layers capabilityId eventChannelId");
        fields(Layer.class,"id revision enabled space spawnShape renderer surfaceFilter budget lifetime spawnRadius size material modules events meshResourceId maskResourceId coverageMode birthProgram updateProgram");
        fields(MaterialDefinition.class,"id revision color emissive opacity blendMode depthBehavior textureId flipbookColumns flipbookRows uvScroll dissolveMaskId fresnel meshPbrHook distortionHook castShadows receiveShadows dissolve edgeSoftness atlasPlayback erosionMaskId maskScaleU maskScaleV maskScrollU maskScrollV maskInvert lightingMode lightingEmission features");
        fields(MaterialFeatureSet.class,"opacityId emissiveId alphaRemapId normalId flowId opacityStrength emissiveStrength alphaRemapStrength normalStrength flowStrength flowSpeedU flowSpeedV emissionMode");
        fields(Module.class,"id stage type enabled x y z value collisionMode collisionResponse");
        fields(EventBinding.class,"id trigger action targetId threshold worldEffectType");
        fields(SolumVfxParameterSource.class,"kind formula a b c d inputId curveAsset nativeLookup nativeChannel nativeGpu");
        fields(SolumVfxColorSource.class,"kind start end inputId channels");
        SolumCurveAssetV1 curve=new SolumCurveAssetV1("exact.curve",77,Arrays.asList(
            new SolumCurveAssetV1.Key(0,.123456789123,-.123456789,.234567891,SolumCurveAssetV1.Interpolation.CUBIC),
            new SolumCurveAssetV1.Key(.456789123,.765432198,.345678912,-.456789123,SolumCurveAssetV1.Interpolation.CONSTANT),
            new SolumCurveAssetV1.Key(1,.987654321,.56789123,.67891234,SolumCurveAssetV1.Interpolation.LINEAR)));
        List<SolumVfxParameterSource> parameters=new ArrayList<>(Arrays.asList(
            SolumVfxParameterSource.constant(.12345679f),SolumVfxParameterSource.randomRange(-.9876543f,.8765432f),
            SolumVfxParameterSource.curve(.12345679f,.23456789f,.34567891f,.45678912f),
            SolumVfxParameterSource.curve(curve),SolumVfxParameterSource.noise(-.1234567f,.2345678f,2.1234567f),
            SolumVfxParameterSource.eventValue("event.value",.3456789f,.4567891f),
            SolumVfxParameterSource.worldValue("world.value",.5678912f,.6789123f),
            SolumVfxParameterSource.parameterReference("parameter.value",.7891234f)));
        for(SolumVfxParameterSource.Formula f:SolumVfxParameterSource.Formula.values())
            parameters.add(SolumVfxParameterSource.formula(f,.12345679f,.23456789f,.34567891f));
        SolumVfxColorSource[] colors={SolumVfxColorSource.constant(.12345679f,.23456789f,.34567891f,.45678912f),
            SolumVfxColorSource.gradient(.12345679f,.23456789f,.34567891f,.45678912f,.56789123f,.67891234f,.78912345f,.89123456f),
            SolumVfxColorSource.channelCurves(curve,curve,curve,curve,curve),
            SolumVfxColorSource.eventValue("event.color",.12345679f,.23456789f,.34567891f),
            SolumVfxColorSource.worldValue("world.color",.45678912f,.56789123f,.67891234f)};
        for(SolumVfxParameterSource parameter:parameters)for(SolumVfxColorSource color:colors) {
            SolumVfxRecipe recipe=fixture(parameter,color);
            String encoded=SolumVfxDocumentCodec.encode(recipe);
            SolumVfxRecipe restored=SolumVfxDocumentCodec.decode(encoded);
            same(recipe,restored,"recipe"); // Independent comparison of ALL instance fields, not just codec output.
            check(encoded.equals(SolumVfxDocumentCodec.encode(restored)),"nonstable encoding");
        }
        SolumVfxRecipe[] presets={SolumVfxRecipe.heroProjectile(),SolumVfxRecipe.groundSummon(),
            SolumVfxRecipe.reactiveImpact(),SolumVfxRecipe.reactiveEnvironmental(),SolumVfxRecipe.smokePlume(),
            SolumVfxRecipe.firePlume(),SolumVfxRecipe.sparksBurst(),SolumVfxRecipe.lightningBolt(),SolumVfxRecipe.fireWhirlwind()};
        Path path=Paths.get(args[0]).resolve("effect.svfx");
        for(SolumVfxRecipe recipe:presets) {
            SolumVfxAuthoringApi author=new SolumVfxAuthoringApi();
            check(author.apply(recipe),"preset compile "+author.status());
            long revision=author.documentRevision();
            check(author.saveToFile(path,revision),"save "+author.status());
            check(author.documentRevision()==revision,"save changed revision");
            SolumVfxAuthoringApi reader=new SolumVfxAuthoringApi();
            reader.play(); long event=reader.eventRevision();
            check(reader.loadFromFile(path,reader.documentRevision()),"load "+reader.status());
            check(reader.eventRevision()==event+1,"load didn't publish once");
            same(recipe,reader.recipe(),"loaded");
            check(reader.undo()&&reader.redo(),"loaded history");
            same(recipe,reader.recipe(),"redone");
        }
        String original=SolumVfxDocumentCodec.encode(SolumVfxRecipe.firePlume());
        check(original.startsWith(SolumVfxDocumentCodec.SCHEMA+"\n"),"legacy schema changed");
        String rgb=SolumVfxDocumentCodec.encode(fixture(parameters.get(0),colors[0]));
        check(rgb.startsWith(SolumVfxDocumentCodec.RGB_SCHEMA+"\n"),"RGB schema missing");
        reject(()->SolumVfxDocumentCodec.decode(rgb.replace("features.emissionMode\tDENSITY_RGB\n","features.emissionMode\tINVALID\n")),"ENUM_INVALID");
        reject(()->SolumVfxDocumentCodec.decode(rgb.replace("features.emissionMode\tDENSITY_RGB\n","")),"FIELD_EXPECTED");
        reject(()->SolumVfxDocumentCodec.decode(rgb.replace("features.emissionMode\tDENSITY_RGB\n","features.emissionMode\tSCALAR\n")),"NONCANONICAL_OR_NORMALIZED_INPUT");
        reject(()->SolumVfxDocumentCodec.decode(null),"MISSING");
        reject(()->SolumVfxDocumentCodec.decode(original.replace("authoring/v1","authoring/v999")),"SCHEMA_UNSUPPORTED");
        reject(()->SolumVfxDocumentCodec.decode(original+"unknown\tx\n"),"TRAILING_FIELDS");
        reject(()->SolumVfxDocumentCodec.decode(original.replaceFirst("recipe.id","extra.id")),"FIELD_EXPECTED");
        reject(()->SolumVfxDocumentCodec.decode(original.substring(0,original.length()-1)),"FIELD_EXPECTED");
        reject(()->SolumVfxDocumentCodec.decode(original.replaceFirst("recipe.revision\\t[^\\n]+","recipe.revision\t0")),"REVISION_INVALID");
        reject(()->SolumVfxDocumentCodec.decode(original.replaceFirst("system.layers\\t[^\\n]+","system.layers\t2147483647")),"COUNT_OUT_OF_RANGE");
        reject(()->SolumVfxDocumentCodec.decode(original.replaceFirst("recipe.size\\t[^\\n]+","recipe.size\tNaN")),"FLOAT_NONFINITE");
        reject(()->SolumVfxDocumentCodec.decode(original.replaceFirst("recipe.sprite\\t[^\\n]+","recipe.sprite\tmaybe")),"BOOLEAN_INVALID");
        reject(()->SolumVfxDocumentCodec.decode(original.replaceFirst("recipe.archetype\\t[^\\n]+","recipe.archetype\tINVALID")),"ENUM_INVALID");
        reject(()->SolumVfxDocumentCodec.decode(original.replaceFirst("recipe.primaryR\\t[^\\n]+","recipe.primaryR\t0x1.0p9")),"NONCANONICAL_OR_NORMALIZED_INPUT");
        reject(()->SolumVfxDocumentCodec.decode(original.replaceFirst("recipe.id\\t[^\\n]+","recipe.id\twith spaces")),"NONCANONICAL_OR_NORMALIZED_INPUT");
        String tooLarge=new String(new char[SolumVfxDocumentFile.MAX_BYTES+1]);
        reject(()->SolumVfxDocumentCodec.decode(tooLarge),"TOO_LARGE");

        SolumCurveAssetV1.NativeLookup lookup=new SolumCurveAssetV1.NativeLookup(new float[]{0,1},1,0,1,1,
            "0000000000000000000000000000000000000000000000000000000000000000");
        reject(()->SolumVfxDocumentCodec.encode(fixture(SolumVfxParameterSource.nativeCurve(lookup,0,false,"index"),colors[0])),"NATIVE_LUT_PERSISTENCE_UNSUPPORTED");
        Layer sourceLayer=SolumVfxSystem.authoringLayer("_Game_Test.Test.layer");
        SolumVfxRecipe source=SolumVfxRecipe.fromSourceSystem("/Game/Test.Test",
            "0000000000000000000000000000000000000000000000000000000000000000",
            "5.1.1-23901901 ++UE5+Release-5.1",1,
            new SolumVfxSystem("_Game_Test.Test",1,new Layer[]{sourceLayer},"capability"));
        reject(()->SolumVfxDocumentCodec.encode(source),"SOURCE_RECIPE_PERSISTENCE_UNSUPPORTED");
        SolumVfxBirthProgram.Instruction[] instructions={
            new SolumVfxBirthProgram.Instruction(SolumVfxBirthProgram.Op.CONST,SolumVfxBirthProgram.Kind.FLOAT,1,new int[0],new double[]{1},0),
            new SolumVfxBirthProgram.Instruction(SolumVfxBirthProgram.Op.CONST,SolumVfxBirthProgram.Kind.FLOAT,4,new int[0],new double[]{1,1,1,1},0),
            new SolumVfxBirthProgram.Instruction(SolumVfxBirthProgram.Op.CONST,SolumVfxBirthProgram.Kind.FLOAT,3,new int[0],new double[]{0,0,0},0)};
        SolumVfxBirthProgram birth=new SolumVfxBirthProgram(false,false,
            "0000000000000000000000000000000000000000000000000000000000000000",null,instructions,
            new SolumVfxBirthProgram.Field[]{SolumVfxBirthProgram.Field.LIFETIME,SolumVfxBirthProgram.Field.COLOR,SolumVfxBirthProgram.Field.POSITION},new int[]{0,1,2});
        SolumVfxRecipe withProgram=wrap(new SolumVfxSystem("program",1,
            new Layer[]{sourceLayer.withBirthProgram(birth)},"capability"));
        reject(()->SolumVfxDocumentCodec.encode(withProgram),"SOURCE_PROGRAM_PERSISTENCE_UNSUPPORTED");

        SolumVfxAuthoringApi api=new SolumVfxAuthoringApi();
        String before=api.exportDocument(); long revision=api.documentRevision(), event=api.eventRevision();
        SolumVfxCompiledRecipe compiled=api.compiled(); int undo=api.undoDepth();
        check(!api.loadDocument(original,revision+1),"stale load");
        check(!api.loadDocument("malformed",revision),"malformed load");
        String badResource=original.replaceFirst("layer.0.material.texture\\t[^\\n]+","layer.0.material.texture\tmissing_resource_123");
        check(!api.loadDocument(badResource,revision),"missing resource accepted");
        check(api.status().contains("RESOURCE")||api.status().contains("MATERIAL_CAPABILITY"),"missing resource diagnostic "+api.status());
        check(before.equals(api.exportDocument())&&revision==api.documentRevision()&&event==api.eventRevision()
            &&compiled==api.compiled()&&undo==api.undoDepth(),"rejected load mutated state");
        check(!api.saveToFile(path,revision+1),"stale save");
        check(!api.loadFromFile(Paths.get(args[0]).resolve("missing"),revision),"missing file");
        check(!api.status().contains(args[0]),"path leaked");
        check(!api.addLayer(api.recipe().system.layers[0]),"duplicate layer accepted");
        check(api.status().contains("DUPLICATE_LAYER_ID"),"duplicate layer diagnostic");
        check(api.documentRevision()==revision&&before.equals(api.exportDocument()),"duplicate mutated document");
        Module duplicate=api.recipe().system.layers[0].modules[0];
        check(!api.addModule(api.recipe().system.layers[0].id,duplicate),"duplicate module accepted");
        check(api.status().contains("DUPLICATE_MODULE_ID"),"duplicate module diagnostic");
        Layer first=api.recipe().system.layers[0];
        check(!api.configureEvent(first.id,first.events[0]),"duplicate event accepted");
        check(api.status().contains("DUPLICATE_EVENT_ID"),"duplicate event diagnostic");
        SolumVfxRecipe saved=SolumVfxRecipe.firePlume();
        check(api.apply(saved),"saved fixture"); api.save();
        check(api.apply(SolumVfxRecipe.sparksBurst()),"edited fixture");
        String fileBefore=SolumVfxDocumentFile.read(path);
        check(!api.saveToFile(Paths.get(args[0]).resolve("missing/failed.svfx"),api.documentRevision()),"save should fail");
        check(fileBefore.equals(SolumVfxDocumentFile.read(path)),"unrelated saved file changed");
        api.selectAb(false); same(saved,api.compiled().source,"failed_save_preserved_A");
        System.out.println("VFX_DOCUMENT_CODEC=PASS FIELD_COMPARISONS="+comparisons+" PRESETS=9 FILE_LOAD_COMPILE=PASS");
    }
}
'''


class DocumentCodecTest(unittest.TestCase):
    def test_complete_document(self):
        with tempfile.TemporaryDirectory(prefix='solum-vfx-codec-', dir=os.environ.get('SOLUM_VFX_TEST_PARENT')) as temporary:
            path = pathlib.Path(temporary)
            harness = path / 'DocumentCodecProof.java'
            harness.write_text(HARNESS, encoding='utf-8')
            subprocess.run(['javac', '-J-Xmx256m', '-sourcepath', str(ROOT / 'apps/engine/src/main/java'),
                            '-d', temporary, str(harness)], check=True)
            subprocess.run(['java', '-Xmx128m', '-cp', temporary,
                            'com.solum.engine.vfx.DocumentCodecProof', temporary], check=True)


if __name__ == '__main__':
    unittest.main()
