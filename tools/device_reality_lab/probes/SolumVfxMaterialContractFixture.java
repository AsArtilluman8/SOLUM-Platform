package com.solum.engine.vfx;

import com.solum.engine.runtime.authoring.SolumCurveAssetV1;

/** Test data only: assembled through the existing API, no production preset or renderer. */
public final class SolumVfxMaterialContractFixture {
    static SolumVfxParameterSource c(float v) { return SolumVfxParameterSource.constant(v); }
    public static SolumVfxParameterSource curve(String id, double... pairs) {
        SolumCurveAssetV1.Key[] keys = new SolumCurveAssetV1.Key[pairs.length / 2];
        for (int i=0;i<keys.length;i++) keys[i] = new SolumCurveAssetV1.Key(
            pairs[i*2], pairs[i*2+1], 0, 0, SolumCurveAssetV1.Interpolation.LINEAR);
        return SolumVfxParameterSource.curve(SolumCurveAssetV1.of(id,keys));
    }
    public static SolumVfxSystem.MaterialDefinition material(String texture,
            SolumVfxSystem.BlendMode blend, SolumVfxSystem.AtlasPlayback playback, boolean erosion) {
        int grid = texture.equals("effekseer_cc0.hit") ? 1 : 4;
        return new SolumVfxSystem.MaterialDefinition("contract_material",1,
            SolumVfxColorSource.constant(1,texture.equals("solum.ignition_rgba")?1:
                texture.equals("effekseer_cc0.hit")?.65f:.22f,
                texture.equals("solum.ignition_rgba")?1:
                texture.equals("effekseer_cc0.hit")?.2f:.035f,1), c(1), c(1),blend,
            SolumVfxSystem.DepthBehavior.TEST_NO_WRITE,texture,grid,grid,c(0),
            SolumVfxResourceCatalog.defaultMaskId(texture),false,false,false,false,false)
            // smoke_density is a 2x2 variant atlas: sample ONE variant, not four lobes.
            .withContract(playback,erosion ? "smoke_density" : "none",.5f,.5f,0,0,false)
            .withSurfaceSources(erosion ? curve("uneven.erosion",0,0,.18,0,.48,.24,1,.8) : c(0),c(.08f));
    }
    public static SolumVfxSystem.Layer layer(String id, SolumVfxSystem.RendererType output,
            int count,float start,float life,float radius,float size,SolumVfxSystem.MaterialDefinition m) {
        boolean ring=output==SolumVfxSystem.RendererType.RIBBON;
        boolean sparks=output==SolumVfxSystem.RendererType.BEAM_LINE;
        java.util.ArrayList<SolumVfxSystem.Module> modules=new java.util.ArrayList<>();
        modules.add(SolumVfxSystem.Module.scalar("opacity",SolumVfxSystem.ModuleType.OPACITY_OVER_LIFETIME,
            curve("shape.opacity",0,0,.08,1,.4,.85,.8,.4,1,0)));
        modules.add(SolumVfxSystem.Module.scalar("scale",SolumVfxSystem.ModuleType.SCALE_OVER_LIFETIME,
            ring ? curve("charge.contraction",0,1,.7,.65,1,.15)
                 : curve("burst.expansion",0,.35,.18,.9,.65,1.25,1,1.5)));
        if(sparks) {
            modules.add(SolumVfxSystem.Module.vector("outward",SolumVfxSystem.ModuleType.RADIAL_VELOCITY,
                SolumVfxParameterSource.randomRange(1.6f,3.2f),c(.4f),c(0)));
            modules.add(SolumVfxSystem.Module.scalar("align",SolumVfxSystem.ModuleType.ALIGN_TO_VELOCITY,c(1)));
            modules.add(SolumVfxSystem.Module.scalar("gravity",SolumVfxSystem.ModuleType.GRAVITY,c(2.8f)));
        } else if(output==SolumVfxSystem.RendererType.FLIPBOOK) {
            modules.add(SolumVfxSystem.Module.vector("rise",SolumVfxSystem.ModuleType.INITIAL_VELOCITY,
                SolumVfxParameterSource.randomRange(-.22f,.22f),c(.55f),c(0)));
            modules.add(SolumVfxSystem.Module.vector("tongue",SolumVfxSystem.ModuleType.AXIS_SCALE_OVER_LIFETIME,
                c(.85f),c(1),c(1)));
            modules.add(SolumVfxSystem.Module.scalar("roll",SolumVfxSystem.ModuleType.ANGULAR_VELOCITY,
                SolumVfxParameterSource.randomRange(-.4f,.4f)));
        }
        modules.sort((a,b)->Integer.compare(a.stage.ordinal(),b.stage.ordinal()));
        return new SolumVfxSystem.Layer(id,1,true,SolumVfxSystem.Space.WORLD,
            ring ? SolumVfxSystem.SpawnShape.RING : count>1 ? SolumVfxSystem.SpawnShape.HEMISPHERE
                : SolumVfxSystem.SpawnShape.POINT,output,SolumVfxSystem.SurfaceFilter.ANY,
            count,c(life),c(radius),c(size),m,modules.toArray(new SolumVfxSystem.Module[0]),
            new SolumVfxSystem.EventBinding[]{new SolumVfxSystem.EventBinding("start",
                SolumVfxSystem.EventTrigger.ON_AGE,SolumVfxSystem.EventActionType.ENABLE_LAYER,
                "self",c(start),SolumVfxWorldEffectRequest.Type.NONE)},"none",SolumVfxResourceCatalog.defaultMaskId(m.textureId),
                SolumVfxSystem.CoverageMode.QUAD);
    }
    public static SolumVfxRecipe recipe(String texture) {
        SolumVfxSystem.MaterialDefinition alpha = material("effekseer_cc0.fire_sparks",SolumVfxSystem.BlendMode.ALPHA,
            SolumVfxSystem.AtlasPlayback.ANIMATED,true);
        SolumVfxSystem.MaterialDefinition additive = material(texture,SolumVfxSystem.BlendMode.ADDITIVE,
            SolumVfxSystem.AtlasPlayback.ANIMATED,true)
            .withSource("emissive",curve("core.intensity",0,0,.12,1.5,.32,1.2,.65,.65,1,0))
            .withSource("dissolve",curve("core.breakup",0,0,.5,0,.75,.25,1,.75));
        SolumVfxSystem.MaterialDefinition hit = material("effekseer_cc0.hit",SolumVfxSystem.BlendMode.ADDITIVE,
            SolumVfxSystem.AtlasPlayback.STATIC,false);
        SolumVfxSystem.Layer[] layers={
            layer("charge",SolumVfxSystem.RendererType.RIBBON,32,0,.6f,.8f,.018f,
                hit.withSource("emissive",c(3))),
            layer("core",SolumVfxSystem.RendererType.FLIPBOOK,1,.45f,1.15f,0,.85f,additive),
            layer("breakup",SolumVfxSystem.RendererType.BEAM_LINE,24,.5f,1.1f,.06f,.009f,
                hit.withSource("emissive",c(1.1f))),
            layer("flash",SolumVfxSystem.RendererType.SPRITE,1,.45f,.18f,0,.34f,
                hit.withSource("emissive",c(.65f))),
            layer("aftermath",SolumVfxSystem.RendererType.FLIPBOOK,1,1.1f,1.1f,0,.7f,
                alpha.withSource("emissive",c(.4f))),
            layer("light",SolumVfxSystem.RendererType.LIGHT,1,.68f,.65f,3,1,
                hit.withSource("emissive",curve("uneven.light",0,0,.08,1,.25,.6,1,0)))
        };
        SolumVfxAuthoringApi api=new SolumVfxAuthoringApi();
        SolumVfxRecipe seed=SolumVfxRecipe.heroProjectile().withDuration(2.5f)
            .withAttachment(SolumVfxRecipe.Attachment.WORLD)
            .withSystem(new SolumVfxSystem("material_contract_fixture",1,
                new SolumVfxSystem.Layer[]{layers[0]},"FILAMENT_VFX_LAYERED_V3"));
        if(!api.apply(seed)) throw new IllegalStateException(api.status());
        for(int i=1;i<layers.length;i++) if(!api.addLayer(layers[i]))
            throw new IllegalStateException(api.status());
        return api.recipe();
    }
    public static void main(String[] args) {
        SolumVfxRecipeCompiler compiler=new SolumVfxRecipeCompiler();
        for(String tex:new String[]{"solum.ignition_rgba","effekseer_cc0.fire_sparks"}) {
            SolumVfxRecipe r=recipe(tex);
            check(compiler.compile(r).accepted(),"six layer compile");
            check(r.system.layers.length==6 && r.system.maximumQuads()==59,"exact output budget");
            SolumVfxSystem.MaterialDefinition m=r.system.layers[4].material;
            check(m.atlasPlayback==SolumVfxSystem.AtlasPlayback.ANIMATED,"alpha animated");
            check(m.erosionMaskId.equals("smoke_density"),"mask survives copy");
            check(m.maskScaleU==.5f && m.maskScaleV==.5f
                && m.maskScrollU==0 && m.maskScrollV==0,"erosion stays in one mask variant");
            check(!SolumVfxResourceCatalog.find(m.erosionMaskId).samePayload(
                SolumVfxResourceCatalog.texture(m.textureId)),"independent payload");
            SolumVfxRecipe bad=r.withSystem(r.system.withLayers(new SolumVfxSystem.Layer[]{
                layer("first",SolumVfxSystem.RendererType.SPRITE,100,0,1,0,1,m),
                layer("middle",SolumVfxSystem.RendererType.SPRITE,100,0,1,0,1,m),
                layer("overflow",SolumVfxSystem.RendererType.SPRITE,57,0,1,0,1,m)}));
            check(!compiler.compile(bad).accepted() && compiler.compile(bad).reason.contains("overflow"),"raw budget reject");
            SolumVfxSystem.MaterialDefinition invalid=m.withContract(m.atlasPlayback,"missing_mask",1,1,0,0,false);
            check(!compiler.compile(r.withSystem(r.system.withLayers(new SolumVfxSystem.Layer[]{
                layer("bad_mask",SolumVfxSystem.RendererType.SPRITE,1,0,1,0,1,invalid)}))).accepted(),"unknown mask reject");
        }
        SolumVfxSystem.MaterialFeatureSet featureSet=SolumVfxSystem.MaterialFeatureSet.of(
            "smoke_atlas.alpha","effekseer_cc0.gradient01","effekseer_cc0.alpha_remap01",
            "effekseer_cc0.normal03","effekseer_cc0.flow03",.7f,.4f,.2f,.6f,.05f,.1f,-.1f);
        SolumVfxSystem.MaterialDefinition lit=material("effekseer_cc0.smoke01",
            SolumVfxSystem.BlendMode.ALPHA,SolumVfxSystem.AtlasPlayback.STATIC,false)
            .withLighting(SolumVfxSystem.LightingMode.SCENE_LIT,.05f)
            .withMaterialFeatures(featureSet);
        SolumVfxRecipe featureRecipe=SolumVfxRecipe.heroProjectile().withDuration(2.5f)
            .withSystem(new SolumVfxSystem("feature_slots",1,new SolumVfxSystem.Layer[]{
                layer("feature_layer",SolumVfxSystem.RendererType.SPRITE,1,0,1,0,1,lit)
            },"FILAMENT_VFX_LAYERED_V3"));
        check(compiler.compile(featureRecipe).accepted(),"five feature slots compile");
        check(lit.toCanonicalJson().contains("effekseer_cc0.normal03"),"feature identity canonical");
        SolumVfxSystem.MaterialDefinition missing=lit.withMaterialFeatures(
            SolumVfxSystem.MaterialFeatureSet.of("missing.opacity","effekseer_cc0.gradient01",
                "effekseer_cc0.alpha_remap01","effekseer_cc0.normal03","effekseer_cc0.flow03",
                .7f,.4f,.2f,.6f,.05f,.1f,-.1f));
        check(!compiler.compile(featureRecipe.withSystem(featureRecipe.system.withLayers(
            new SolumVfxSystem.Layer[]{layer("missing",SolumVfxSystem.RendererType.SPRITE,
                1,0,1,0,1,missing)}))).accepted(),"missing feature hash reject");
        SolumVfxSystem.MaterialDefinition unlit=material("effekseer_cc0.smoke01",
            SolumVfxSystem.BlendMode.ALPHA,SolumVfxSystem.AtlasPlayback.STATIC,false)
            .withMaterialFeatures(featureSet);
        check(!compiler.compile(featureRecipe.withSystem(featureRecipe.system.withLayers(
            new SolumVfxSystem.Layer[]{layer("unlit_normal",SolumVfxSystem.RendererType.SPRITE,
                1,0,1,0,1,unlit)}))).accepted(),"unlit normal reject");
        SolumVfxParameterSource q=curve("uneven",0,0,.07,1,.9,.2,1,0);
        check(Math.abs(q.sample(.07f,0,0,0,0)-1)<.0001,"actual key time");
        check(q.toCanonicalJson().contains("curveAsset"),"curve canonical identity");
        System.out.println("MATERIAL_ATLAS_HOST_CONTRACT=PASS TWO_RESOURCES=2 SIX_LAYERS=6 RAW_QUADS=59 FEATURE_SLOTS=5 FAIL_CLOSED=PASS");
    }
    private static void check(boolean b,String reason) { if(!b) throw new AssertionError(reason); }
}
