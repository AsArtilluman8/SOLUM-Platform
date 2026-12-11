package com.solum.engine.vfx;

import java.util.Locale;

/** Canonical immutable authoring/runtime contract shared by UI, API and future MCP tools. */
public final class SolumVfxRecipe {
    public enum Archetype {
        PROJECTILE, BURST, TRAIL, BEAM, AURA, AREA, SURFACE_REACTION, WEATHER_FIELD,
        SMOKE, FIRE, SPARKS, LIGHTNING, WHIRLWIND
    }

    public enum Attachment {
        SELECTED_ENTITY, CHARACTER_ROOT, RIGHT_HAND, WEAPON, WORLD
    }

    public enum SurfaceSemantic {
        STONE, METAL, WATER, UNKNOWN
    }

    public enum ColorTheme {
        AETHER_BLUE(0.20f, 0.72f, 1.00f, 0.72f, 0.20f, 1.00f),
        SOLAR_GOLD(1.00f, 0.58f, 0.12f, 1.00f, 0.18f, 0.05f),
        ARCANE_VIOLET(0.62f, 0.24f, 1.00f, 0.12f, 0.66f, 1.00f),
        CUSTOM(0.20f, 0.72f, 1.00f, 0.72f, 0.86f, 1.00f);

        public final float primaryR;
        public final float primaryG;
        public final float primaryB;
        public final float accentR;
        public final float accentG;
        public final float accentB;

        ColorTheme(float pr, float pg, float pb, float ar, float ag, float ab) {
            primaryR = pr; primaryG = pg; primaryB = pb;
            accentR = ar; accentG = ag; accentB = ab;
        }
    }

    public static final String SCHEMA = "solum.vfx.recipe/v3";
    public static final String HERO_ID = "solum.hero_projectile.aether_v1";

    public final String id;
    public final long revision;
    public final Archetype archetype;
    public final Attachment attachment;
    public final SurfaceSemantic previewSurface;
    public final ColorTheme colorTheme;
    public final float primaryR;
    public final float primaryG;
    public final float primaryB;
    public final float accentR;
    public final float accentG;
    public final float accentB;
    public final boolean sprite;
    public final boolean ribbon;
    public final boolean mesh;
    public final boolean light;
    public final float intensity;
    public final float size;
    public final float speed;
    public final float durationSeconds;
    public final float ribbonWidth;
    public final int sparkBudget;
    public final float lightIntensity;
    /** Canonical programmable system compiled and consumed by the one runtime/backend path. */
    public final SolumVfxSystem system;
    /** Exact imported asset identity, not a Niagara parity certificate. Editing
     * the system drops this identity; a diagnostic preset never acquires it. */
    public final SourceIdentity sourceIdentity;
    /** Explicit finite source recording, never a substitute live particle program. */
    public final String recordedStateSha256;
    public final SolumVfxConstructionProgram constructionProgram;

    public static final class SourceIdentity {
        public final String asset, sha256, engineVersion;
        private SourceIdentity(String asset, String sha256, String engineVersion) {
            if (asset == null || !asset.matches("/[A-Za-z0-9_/-]+\\.[A-Za-z0-9_]+")
                    || sha256 == null || !sha256.matches("[0-9a-f]{64}")
                    || !("5.1.1-23901901 ++UE5+Release-5.1".equals(engineVersion)
                         || "5.0.0-19505902 ++UE5+Release-5.0".equals(engineVersion)))
                throw new IllegalArgumentException("vfx_source_recipe_identity_invalid");
            this.asset=asset; this.sha256=sha256; this.engineVersion=engineVersion;
        }
    }

    private SolumVfxRecipe(
            String id, long revision, Archetype archetype, Attachment attachment,
            SurfaceSemantic previewSurface, ColorTheme colorTheme,
            float primaryR, float primaryG, float primaryB,
            float accentR, float accentG, float accentB,
            boolean sprite, boolean ribbon, boolean mesh, boolean light,
            float intensity, float size, float speed, float durationSeconds,
            float ribbonWidth, int sparkBudget, float lightIntensity) {
        this(id, revision, archetype, attachment, previewSurface, colorTheme,
            primaryR, primaryG, primaryB, accentR, accentG, accentB,
            sprite, ribbon, mesh, light, intensity, size, speed, durationSeconds,
            ribbonWidth, sparkBudget, lightIntensity, null);
    }

    private SolumVfxRecipe(
            String id, long revision, Archetype archetype, Attachment attachment,
            SurfaceSemantic previewSurface, ColorTheme colorTheme,
            float primaryR, float primaryG, float primaryB,
            float accentR, float accentG, float accentB,
            boolean sprite, boolean ribbon, boolean mesh, boolean light,
            float intensity, float size, float speed, float durationSeconds,
            float ribbonWidth, int sparkBudget, float lightIntensity,
            SolumVfxSystem explicitSystem) {
        this(id, revision, archetype, attachment, previewSurface, colorTheme,
            primaryR, primaryG, primaryB, accentR, accentG, accentB,
            sprite, ribbon, mesh, light, intensity, size, speed, durationSeconds,
            ribbonWidth, sparkBudget, lightIntensity, explicitSystem, null);
    }

    private SolumVfxRecipe(
            String id, long revision, Archetype archetype, Attachment attachment,
            SurfaceSemantic previewSurface, ColorTheme colorTheme,
            float primaryR, float primaryG, float primaryB,
            float accentR, float accentG, float accentB,
            boolean sprite, boolean ribbon, boolean mesh, boolean light,
            float intensity, float size, float speed, float durationSeconds,
            float ribbonWidth, int sparkBudget, float lightIntensity,
            SolumVfxSystem explicitSystem, SourceIdentity identity) {
        this(id,revision,archetype,attachment,previewSurface,colorTheme,
            primaryR,primaryG,primaryB,accentR,accentG,accentB,sprite,ribbon,mesh,light,
            intensity,size,speed,durationSeconds,ribbonWidth,sparkBudget,lightIntensity,explicitSystem,identity,null);
    }
    SolumVfxRecipe(String id,long revision,Archetype archetype,Attachment attachment,
            SurfaceSemantic previewSurface,ColorTheme colorTheme,float primaryR,float primaryG,float primaryB,
            float accentR,float accentG,float accentB,boolean sprite,boolean ribbon,boolean mesh,boolean light,
            float intensity,float size,float speed,float durationSeconds,float ribbonWidth,int sparkBudget,
            float lightIntensity,SolumVfxSystem explicitSystem,SourceIdentity identity,String recordedDigest) {
        this(id,revision,archetype,attachment,previewSurface,colorTheme,primaryR,primaryG,primaryB,
            accentR,accentG,accentB,sprite,ribbon,mesh,light,intensity,size,speed,durationSeconds,
            ribbonWidth,sparkBudget,lightIntensity,explicitSystem,identity,recordedDigest,null);
    }
    private SolumVfxRecipe(String id,long revision,Archetype archetype,Attachment attachment,
            SurfaceSemantic previewSurface,ColorTheme colorTheme,float primaryR,float primaryG,float primaryB,
            float accentR,float accentG,float accentB,boolean sprite,boolean ribbon,boolean mesh,boolean light,
            float intensity,float size,float speed,float durationSeconds,float ribbonWidth,int sparkBudget,
            float lightIntensity,SolumVfxSystem explicitSystem,SourceIdentity identity,String recordedDigest,
            SolumVfxConstructionProgram construction) {
        this.id = safeId(id);
        this.revision = Math.max(1L, revision);
        this.archetype = archetype == null ? Archetype.PROJECTILE : archetype;
        this.attachment = attachment == null ? Attachment.SELECTED_ENTITY : attachment;
        this.previewSurface = previewSurface == null
            ? SurfaceSemantic.UNKNOWN : previewSurface;
        this.colorTheme = colorTheme == null ? ColorTheme.AETHER_BLUE : colorTheme;
        this.primaryR = finiteColor(primaryR, this.colorTheme.primaryR);
        this.primaryG = finiteColor(primaryG, this.colorTheme.primaryG);
        this.primaryB = finiteColor(primaryB, this.colorTheme.primaryB);
        this.accentR = finiteColor(accentR, this.colorTheme.accentR);
        this.accentG = finiteColor(accentG, this.colorTheme.accentG);
        this.accentB = finiteColor(accentB, this.colorTheme.accentB);
        this.sprite = sprite;
        this.ribbon = ribbon;
        this.mesh = mesh;
        this.light = light;
        this.intensity = finite(intensity, 1.0f);
        this.size = finite(size, 1.0f);
        this.speed = finite(speed, 8.0f);
        this.durationSeconds = finite(durationSeconds, 1.8f);
        this.ribbonWidth = finite(ribbonWidth, 0.18f);
        this.sparkBudget = Math.max(0, sparkBudget);
        this.lightIntensity = finite(lightIntensity, 900.0f);
        this.system = explicitSystem == null ? SolumVfxSystem.preset(
            this.archetype, this.revision,
            this.primaryR, this.primaryG, this.primaryB,
            this.accentR, this.accentG, this.accentB,
            this.intensity, this.size, this.speed, this.durationSeconds,
            this.ribbonWidth, this.sparkBudget, this.lightIntensity) : explicitSystem;
        this.sourceIdentity = identity;
        if(recordedDigest!=null && (identity==null || !recordedDigest.matches("[0-9a-f]{64}")))
            throw new IllegalArgumentException("vfx_recorded_recipe_identity_invalid");
        this.recordedStateSha256=recordedDigest;
        this.constructionProgram=construction;
    }

    /** Cold immutable snapshot; the API owns document/history revision changes. */
    public SolumVfxRecipe withConstructionProgram(SolumVfxConstructionProgram program) {
        return new SolumVfxRecipe(id,revision,archetype,attachment,previewSurface,colorTheme,
            primaryR,primaryG,primaryB,accentR,accentG,accentB,sprite,ribbon,mesh,light,
            intensity,size,speed,durationSeconds,ribbonWidth,sparkBudget,lightIntensity,
            system,sourceIdentity,recordedStateSha256,program);
    }

    /** Import entry point with NO preset seed, extra light, mask, travel or
     * invented effect duration. Source lowering owns every supplied layer and
     * its clocks/resources. This records provenance only: caller must verify
     * source bytes, selected layer completeness and current inputs separately.
     * A clockless source layer is rejected by the canonical compiler. */
    public static SolumVfxRecipe fromSourceSystem(String asset, String sha256,
            String engineVersion, long revision, SolumVfxSystem system) {
        return fromSourceSystem(asset,sha256,engineVersion,revision,system,safeId(asset)+".");
    }
    private static SolumVfxRecipe fromSourceSystem(String asset,String sha256,String engineVersion,
            long revision,SolumVfxSystem system,String layerPrefix) {
        SourceIdentity identity = new SourceIdentity(asset, sha256, engineVersion);
        if (revision <= 0 || system == null || revision != system.revision
                || !system.id.equals(safeId(asset)) || system.layers.length == 0 || !system.valid())
            throw new IllegalArgumentException("vfx_source_recipe_system_invalid");
        boolean sprites=false, ribbons=false, meshes=false, lights=false;
        for (SolumVfxSystem.Layer layer : system.layers) {
            if (!layer.id.startsWith(layerPrefix) || layer.material == null)
                throw new IllegalArgumentException("vfx_source_recipe_layer_identity_invalid");
            if (!layer.enabled) continue;
            sprites |= layer.renderer == SolumVfxSystem.RendererType.SPRITE;
            ribbons |= layer.renderer == SolumVfxSystem.RendererType.RIBBON;
            meshes |= layer.renderer == SolumVfxSystem.RendererType.MESH;
            lights |= layer.renderer == SolumVfxSystem.RendererType.LIGHT;
        }
        return new SolumVfxRecipe("imported_"+sha256, revision, Archetype.AREA,
            Attachment.WORLD, SurfaceSemantic.UNKNOWN, ColorTheme.CUSTOM,
            1,1,1,1,1,1, sprites,ribbons,meshes,lights,
            1,1,0,0,0,0,0,new SolumVfxSystem(system.id, system.revision,
                system.layers, system.capabilityId, system.eventChannelId),identity);
    }

    public static SolumVfxRecipe fromRecordedSourceSystem(String asset,String sha256,String engineVersion,
            long revision,SolumVfxSystem system,String recordedDigest) {
        return fromRecordedSourceSystem(asset,sha256,engineVersion,revision,system,recordedDigest,null);
    }
    /** Instance namespace comes from the independently verified recorded
     * packet, not an arbitrary relaxation of live source layer identity. */
    public static SolumVfxRecipe fromRecordedSourceSystem(String asset,String sha256,String engineVersion,
            long revision,SolumVfxSystem system,String recordedDigest,String componentInstance) {
        if(recordedDigest==null)throw new IllegalArgumentException("vfx_recorded_recipe_digest_required");
        if(componentInstance!=null && (!componentInstance.matches("[A-Za-z0-9_.-]{1,128}")
                || !safeId(componentInstance).equals(componentInstance)))
            throw new IllegalArgumentException("vfx_recorded_recipe_instance_identity_invalid");
        String prefix=(componentInstance==null || componentInstance.isEmpty()?"":componentInstance+".")+safeId(asset)+".";
        SolumVfxRecipe source=fromSourceSystem(asset,sha256,engineVersion,revision,system,prefix);
        return new SolumVfxRecipe(source.id,source.revision,source.archetype,source.attachment,
            source.previewSurface,source.colorTheme,source.primaryR,source.primaryG,source.primaryB,
            source.accentR,source.accentG,source.accentB,source.sprite,source.ribbon,source.mesh,source.light,
            source.intensity,source.size,source.speed,source.durationSeconds,source.ribbonWidth,
            source.sparkBudget,source.lightIntensity,source.system,source.sourceIdentity,recordedDigest);
    }

    public static SolumVfxRecipe heroProjectile() {
        ColorTheme theme = ColorTheme.AETHER_BLUE;
        return new SolumVfxRecipe(
            HERO_ID, 1L, Archetype.PROJECTILE, Attachment.RIGHT_HAND,
            SurfaceSemantic.STONE, theme,
            theme.primaryR, theme.primaryG, theme.primaryB,
            theme.accentR, theme.accentG, theme.accentB,
            true, true, true, true,
            1.0f, 1.0f, 8.5f, 1.9f, 0.18f, 28, 950.0f);
    }

    public static SolumVfxRecipe groundSummon() {
        return heroProjectile().withArchetype(Archetype.AREA)
            .withAttachment(Attachment.WORLD).withDuration(2.8f)
            .withSize(1.15f).withSparkBudget(24);
    }

    public static SolumVfxRecipe reactiveImpact() {
        return heroProjectile().withArchetype(Archetype.SURFACE_REACTION)
            .withAttachment(Attachment.WORLD).withDuration(1.55f)
            .withSize(1.70f).withSparkBudget(42);
    }

    /** Data-authored shared environmental event field; no renderer demo-name branch is used. */
    public static SolumVfxRecipe reactiveEnvironmental() {
        return heroProjectile().withArchetype(Archetype.WEATHER_FIELD)
            .withAttachment(Attachment.WORLD).withDuration(2.2f)
            .withSize(1.25f).withSpeed(4.5f).withSparkBudget(24)
            .withLightIntensity(520.0f);
    }

    /** Calm shared smoke plume authored by the same canonical layer/module system. */
    public static SolumVfxRecipe smokePlume() {
        return heroProjectile().withArchetype(Archetype.SMOKE)
            .withPaletteColor(0.34f, 0.38f, 0.44f)
            .withAttachment(Attachment.WORLD).withDuration(3.4f)
            .withSize(1.2f).withSpeed(2.4f).withSparkBudget(24)
            .withLightIntensity(0.0f);
    }

    /** Layered soft flame, ember and light preset executed by the canonical VFX backend. */
    public static SolumVfxRecipe firePlume() {
        return heroProjectile().withArchetype(Archetype.FIRE)
            .withPaletteColor(1.00f, 0.22f, 0.025f)
            .withAttachment(Attachment.WORLD).withDuration(2.6f)
            .withSize(1.45f).withSpeed(4.2f).withSparkBudget(28)
            .withLightIntensity(1850.0f);
    }

    /** Short reusable metal/energy spark burst for stands, impacts and gameplay events. */
    public static SolumVfxRecipe sparksBurst() {
        return heroProjectile().withArchetype(Archetype.SPARKS)
            .withPaletteColor(1.00f, 0.55f, 0.08f)
            .withAttachment(Attachment.WORLD).withDuration(1.35f)
            .withSize(1.35f).withSpeed(8.0f).withSparkBudget(36)
            .withLightIntensity(760.0f);
    }

    /** Visible bolt counterpart for the existing UDS strike/light/cloud/thunder truth. */
    public static SolumVfxRecipe lightningBolt() {
        return heroProjectile().withArchetype(Archetype.LIGHTNING)
            .withAttachment(Attachment.WORLD).withDuration(0.9f)
            .withSize(1.0f).withSpeed(18.0f).withSparkBudget(24)
            .withLightIntensity(3600.0f);
    }

    /**
     * Continuous four-layer fire whirlwind authored through the normal module graph.
     * The runtime still selects execution from renderer/module capabilities; it has no
     * whirlwind-name branch.  This recipe is the first donor-informed translation proof,
     * built exclusively from SOLUM/CC0 resources rather than copied donor content.
     */
    public static SolumVfxRecipe fireWhirlwind() {
        return heroProjectile().withArchetype(Archetype.WHIRLWIND)
            .withPaletteColor(1.00f, 0.19f, 0.018f)
            .withAttachment(Attachment.WORLD).withDuration(3.8f)
            .withSize(1.68f).withSpeed(6.0f).withSparkBudget(24)
            .withLightIntensity(2800.0f);
    }

    /** Canonical exposed user values consumed by PARAMETER_REFERENCE sources. */
    public float exposedParameter(String parameterId, float fallback) {
        if (parameterId == null) return fallback;
        switch (parameterId) {
            case "intensity": return intensity;
            case "size": return size;
            case "speed": return speed;
            case "durationSeconds": return durationSeconds;
            case "ribbonWidth": return ribbonWidth;
            case "sparkBudget": return sparkBudget;
            case "lightIntensity": return lightIntensity;
            default: return fallback;
        }
    }

    public SolumVfxRecipe withArchetype(Archetype value) {
        return copy(value, attachment, previewSurface, colorTheme,
            sprite, ribbon, mesh, light, intensity, size, speed,
            durationSeconds, ribbonWidth, sparkBudget, lightIntensity);
    }

    public SolumVfxRecipe withAttachment(Attachment value) {
        return copy(archetype, value, previewSurface, colorTheme,
            sprite, ribbon, mesh, light, intensity, size, speed,
            durationSeconds, ribbonWidth, sparkBudget, lightIntensity);
    }

    public SolumVfxRecipe withSurface(SurfaceSemantic value) {
        return copy(archetype, attachment, value, colorTheme,
            sprite, ribbon, mesh, light, intensity, size, speed,
            durationSeconds, ribbonWidth, sparkBudget, lightIntensity);
    }

    public SolumVfxRecipe withColorTheme(ColorTheme value) {
        ColorTheme theme = value == null ? ColorTheme.AETHER_BLUE : value;
        return copyWithColor(theme,
            theme.primaryR, theme.primaryG, theme.primaryB,
            theme.accentR, theme.accentG, theme.accentB);
    }

    /** Custom HSV-palette result stored in the same immutable recipe used by UI/API/runtime. */
    public SolumVfxRecipe withPaletteColor(float red, float green, float blue) {
        float r = finiteColor(red, primaryR);
        float g = finiteColor(green, primaryG);
        float b = finiteColor(blue, primaryB);
        return copyWithColor(ColorTheme.CUSTOM, r, g, b,
            0.32f + r * 0.68f,
            0.32f + g * 0.68f,
            0.32f + b * 0.68f);
    }

    public SolumVfxRecipe withIntensity(float value) {
        return copy(archetype, attachment, previewSurface, colorTheme,
            sprite, ribbon, mesh, light, value, size, speed,
            durationSeconds, ribbonWidth, sparkBudget, lightIntensity);
    }

    public SolumVfxRecipe withSize(float value) {
        return copy(archetype, attachment, previewSurface, colorTheme,
            sprite, ribbon, mesh, light, intensity, value, speed,
            durationSeconds, ribbonWidth, sparkBudget, lightIntensity);
    }

    public SolumVfxRecipe withSpeed(float value) {
        return copy(archetype, attachment, previewSurface, colorTheme,
            sprite, ribbon, mesh, light, intensity, size, value,
            durationSeconds, ribbonWidth, sparkBudget, lightIntensity);
    }

    /** Cold candidate for a new construction programme, not a designer preset.
     * AREA is legacy UI metadata only; the supplied system/programme owns
     * behavior. Does not publish, evaluate or create a second source truth. */
    public static SolumVfxRecipe authoredConstruction(String id,float duration,SolumVfxSystem system) {
        if(id==null||!id.matches("[A-Za-z][A-Za-z0-9_.-]{0,95}")||system==null
                ||!Float.isFinite(duration)||duration<.01f||duration>30)
            throw new IllegalArgumentException("CONSTRUCTION_AUTHORED_RECIPE_INPUT");
        return new SolumVfxRecipe(id,1,Archetype.AREA,Attachment.WORLD,SurfaceSemantic.UNKNOWN,
            ColorTheme.CUSTOM,1,1,1,1,1,1,false,false,true,false,
            1,1,8,duration,.1f,8,0,system,null,null,null);
    }

    public SolumVfxRecipe withDuration(float value) {
        return copy(archetype, attachment, previewSurface, colorTheme,
            sprite, ribbon, mesh, light, intensity, size, speed,
            value, ribbonWidth, sparkBudget, lightIntensity);
    }

    public SolumVfxRecipe withRibbonWidth(float value) {
        return copy(archetype, attachment, previewSurface, colorTheme,
            sprite, ribbon, mesh, light, intensity, size, speed,
            durationSeconds, value, sparkBudget, lightIntensity);
    }

    public SolumVfxRecipe withSparkBudget(int value) {
        return copy(archetype, attachment, previewSurface, colorTheme,
            sprite, ribbon, mesh, light, intensity, size, speed,
            durationSeconds, ribbonWidth, value, lightIntensity);
    }

    public SolumVfxRecipe withLightIntensity(float value) {
        return copy(archetype, attachment, previewSurface, colorTheme,
            sprite, ribbon, mesh, light, intensity, size, speed,
            durationSeconds, ribbonWidth, sparkBudget, value);
    }

    /** Advanced/API edit. Validation still happens in the canonical compiler. */
    public SolumVfxRecipe withSystem(SolumVfxSystem value) {
        return new SolumVfxRecipe(
            id, revision + 1L, archetype, attachment, previewSurface, colorTheme,
            primaryR, primaryG, primaryB, accentR, accentG, accentB,
            sprite, ribbon, mesh, light, intensity, size, speed,
            durationSeconds, ribbonWidth, sparkBudget, lightIntensity, value).withConstructionProgram(constructionProgram);
    }

    private SolumVfxRecipe copy(
            Archetype nextArchetype, Attachment nextAttachment,
            SurfaceSemantic nextSurface, ColorTheme nextTheme,
            boolean nextSprite, boolean nextRibbon, boolean nextMesh, boolean nextLight,
            float nextIntensity, float nextSize, float nextSpeed, float nextDuration,
            float nextRibbonWidth, int nextSparkBudget, float nextLightIntensity) {
        return new SolumVfxRecipe(
            id, revision + 1L, nextArchetype, nextAttachment,
            nextSurface, nextTheme,
            primaryR, primaryG, primaryB, accentR, accentG, accentB,
            nextSprite, nextRibbon, nextMesh, nextLight,
            nextIntensity, nextSize, nextSpeed, nextDuration,
            nextRibbonWidth, nextSparkBudget, nextLightIntensity,
            constructionProgram==null?null:system).withConstructionProgram(constructionProgram);
    }

    private SolumVfxRecipe copyWithColor(
            ColorTheme nextTheme,
            float nextPrimaryR, float nextPrimaryG, float nextPrimaryB,
            float nextAccentR, float nextAccentG, float nextAccentB) {
        return new SolumVfxRecipe(
            id, revision + 1L, archetype, attachment, previewSurface, nextTheme,
            nextPrimaryR, nextPrimaryG, nextPrimaryB,
            nextAccentR, nextAccentG, nextAccentB,
            sprite, ribbon, mesh, light, intensity, size, speed,
            durationSeconds, ribbonWidth, sparkBudget, lightIntensity,
            constructionProgram==null?null:system).withConstructionProgram(constructionProgram);
    }

    public String toCanonicalJson() {
        return String.format(Locale.US,
            "{\"schema\":\"%s\",\"id\":\"%s\",\"revision\":%d,"
                + "\"archetype\":\"%s\",\"attachment\":\"%s\","
                + "\"previewSurface\":\"%s\",\"colorTheme\":\"%s\","
                + "\"primaryColor\":[%.4f,%.4f,%.4f],"
                + "\"accentColor\":[%.4f,%.4f,%.4f],"
                + "\"layers\":{\"sprite\":%s,\"ribbon\":%s,\"mesh\":%s,"
                + "\"light\":%s},\"intensity\":%.4f,\"size\":%.4f,"
                + "\"speed\":%.4f,\"durationSeconds\":%.4f,"
                + "\"ribbonWidth\":%.4f,\"sparkBudget\":%d,"
                + "\"lightIntensity\":%.4f,%s\"system\":%s}",
            SCHEMA, id, revision, archetype.name(), attachment.name(),
            previewSurface.name(), colorTheme.name(),
            primaryR, primaryG, primaryB, accentR, accentG, accentB,
            sprite, ribbon, mesh, light, intensity, size, speed,
            durationSeconds, ribbonWidth, sparkBudget, lightIntensity,
            sourceIdentity == null ? "" : String.format(Locale.US,
                "\"sourceIdentity\":{\"asset\":\"%s\",\"sha256\":\"%s\",\"engineVersion\":\"%s\"},",
                sourceIdentity.asset, sourceIdentity.sha256, sourceIdentity.engineVersion),
            system == null ? "null" : system.toCanonicalJson());
    }

    /** Editing/history snapshot; retains imported identity and both programs.
     * Scalar sources/materials own immutable state; system/layer arrays do not.
     */
    SolumVfxRecipe copyForAuthoring() {
        return new SolumVfxRecipe(id, revision, archetype, attachment,
            previewSurface, colorTheme, primaryR, primaryG, primaryB,
            accentR, accentG, accentB, sprite, ribbon, mesh, light,
            intensity, size, speed, durationSeconds, ribbonWidth, sparkBudget,
            lightIntensity, system == null ? null : system.copyForAuthoring(),
            sourceIdentity, recordedStateSha256, constructionProgram);
    }

    private static float finite(float value, float fallback) {
        return Float.isFinite(value) ? value : fallback;
    }

    private static float finiteColor(float value, float fallback) {
        float finite = Float.isFinite(value) ? value : fallback;
        return Math.max(0.0f, Math.min(1.0f, finite));
    }

    private static String safeId(String value) {
        if (value == null || value.trim().isEmpty()) return HERO_ID;
        return value.trim().replaceAll("[^A-Za-z0-9_.-]", "_");
    }
}
