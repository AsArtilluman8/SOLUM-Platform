package com.solum.engine.vfx;

import java.util.ArrayDeque;
import java.util.HashSet;
import java.io.IOException;
import java.nio.file.Path;
import com.solum.engine.runtime.authoring.SolumCurveAssetV1;

/**
 * One canonical command boundary for the in-app editor and future API/MCP adapters.
 * It owns recipe revisions and A/B truth, but never renders directly.
 */
public final class SolumVfxAuthoringApi {
    /** Time roles use normalized layer lifetime; width uses normalized line distance. */
    public enum CurveTarget { SIZE, OPACITY, RIBBON_WIDTH }
    private final SolumVfxRecipeCompiler compiler;
    private SolumVfxRecipe edited = SolumVfxRecipe.heroProjectile();
    private SolumVfxRecipe saved = edited;
    private SolumVfxCompiledRecipe compiled;
    private static final int HISTORY_LIMIT = 32;
    private final ArrayDeque<SolumVfxRecipe> undo = new ArrayDeque<>();
    private final ArrayDeque<SolumVfxRecipe> redo = new ArrayDeque<>();
    private boolean enabled;
    private long eventRevision = 1L;
    // Cold authoring identity, independent of playback/retrigger revisions.
    private long documentRevision = 1L;
    private String status = "READY_HERO_PROJECTILE";
    public SolumVfxAuthoringApi(){this(SolumVfxNativeStageCompiler.compilerOrNull());}
    /** The SAME compiler/configuration prepares normal edits,load and history
     * restoration. No second undo stack or per-effect command implementation. */
    public SolumVfxAuthoringApi(SolumVfxStageProgramme.Compiler stageCompiler) {
        this(stageCompiler,null);
    }
    /** One application-selected compiler/cache configuration is retained for
     * ordinary load,edits and history. Imported data cannot select providers. */
    public SolumVfxAuthoringApi(SolumVfxStageProgramme.Compiler stageCompiler,SolumVfxSourceGpuProgramme.Compiler sourceCompiler) {
        compiler=new SolumVfxRecipeCompiler(stageCompiler,sourceCompiler);
        compiled=compiler.compile(edited.copyForAuthoring()).compiled;
    }

    /** Cold UI/command read. Per-frame consumers must use compiled(). */
    public SolumVfxRecipe recipe() { return edited.copyForAuthoring(); }
    public SolumVfxCompiledRecipe compiled() { return compiled; }
    public boolean enabled() { return enabled && compiled != null; }
    public long eventRevision() { return eventRevision; }
    public long documentRevision() { return documentRevision; }
    public boolean canUndo() { return !undo.isEmpty(); }
    public boolean canRedo() { return !redo.isEmpty(); }
    public int undoDepth() { return undo.size(); }
    public int redoDepth() { return redo.size(); }
    public String status() { return status; }

    public boolean createSystem(SolumVfxRecipe.Archetype archetype) {
        return apply(edited.withConstructionProgram(null).withArchetype(archetype));
    }

    /** One revision/history transaction for cold native function data. */
    public boolean setConstructionProgram(SolumVfxConstructionProgram program,long expectedRevision) {
        return applyIfRevision(expectedRevision,edited.withSystem(edited.system).withConstructionProgram(program));
    }

    public boolean cloneSystem(String cloneId) {
        if (edited.system == null) return fail("SYSTEM_MISSING");
        SolumVfxSystem clone = new SolumVfxSystem(
            cloneId, edited.system.revision + 1L,
            edited.system.layers, edited.system.capabilityId,
            edited.system.eventChannelId);
        return apply(edited.withSystem(clone));
    }

    public boolean addLayer(SolumVfxSystem.Layer layer) {
        if (edited.system == null || layer == null) return fail("ADD_LAYER_INPUT_MISSING");
        SolumVfxSystem.Layer[] next = new SolumVfxSystem.Layer[edited.system.layers.length + 1];
        System.arraycopy(edited.system.layers, 0, next, 0, edited.system.layers.length);
        next[next.length - 1] = layer;
        return apply(edited.withSystem(edited.system.withLayers(next)));
    }

    public boolean removeLayer(String layerId) {
        int index = layerIndex(layerId);
        if (index < 0) return fail("LAYER_NOT_FOUND_" + safe(layerId));
        SolumVfxSystem.Layer[] next = new SolumVfxSystem.Layer[edited.system.layers.length - 1];
        System.arraycopy(edited.system.layers, 0, next, 0, index);
        System.arraycopy(edited.system.layers, index + 1, next, index, next.length - index);
        return apply(edited.withSystem(edited.system.withLayers(next)));
    }

    /** One dependency-checked transaction for a consistent native layer subset.
     * Unlike sequential removals this never publishes an intermediate graph with
     * dangling event targets. Remaining-layer order and all dependencies survive. */
    public boolean retainLayers(String[] layerIds,long expectedRevision) {
        if(expectedRevision!=documentRevision)return fail("DOCUMENT_REVISION_CONFLICT");
        if(layerIds==null||layerIds.length==0||layerIds.length>SolumVfxSystem.MAX_LAYERS)
            return fail("LAYER_SELECTION_BUDGET_INVALID");
        if(edited.sourceIdentity!=null||edited.recordedStateSha256!=null)
            return fail("SOURCE_IMPORTED_EDIT_UNSUPPORTED");
        HashSet<String> selected=new HashSet<>();
        for(String id:layerIds)if(id==null||!selected.add(id))return fail("LAYER_SELECTION_DUPLICATE_OR_NULL");
        SolumVfxSystem.Layer[] next=new SolumVfxSystem.Layer[selected.size()];
        int count=0;
        for(SolumVfxSystem.Layer layer:edited.system.layers)if(selected.contains(layer.id)) {
            if(layer.birthProgram!=null||layer.updateProgram!=null)return fail("SOURCE_IMPORTED_EDIT_UNSUPPORTED");
            next[count++]=layer;
        }
        if(count!=next.length)return fail("LAYER_SELECTION_NOT_FOUND");
        return applyIfRevision(expectedRevision,edited.withSystem(edited.system.withLayers(next)));
    }

    public boolean duplicateLayer(String layerId, String duplicateId) {
        int index = layerIndex(layerId);
        if (index < 0) return fail("DUPLICATE_LAYER_NOT_FOUND_" + safe(layerId));
        SolumVfxSystem.Layer source = edited.system.layers[index];
        SolumVfxSystem.Layer duplicate = new SolumVfxSystem.Layer(
            duplicateId, 1L, source.enabled, source.space, source.spawnShape,
            source.renderer, source.surfaceFilter, source.budget,
            source.lifetime, source.spawnRadius, source.size, source.material,
            source.modules, source.events, source.meshResourceId, source.maskResourceId,
            source.coverageMode);
        SolumVfxSystem.Layer[] next = new SolumVfxSystem.Layer[edited.system.layers.length + 1];
        System.arraycopy(edited.system.layers, 0, next, 0, index + 1);
        next[index + 1] = duplicate;
        System.arraycopy(edited.system.layers, index + 1, next, index + 2,
            edited.system.layers.length - index - 1);
        return apply(edited.withSystem(edited.system.withLayers(next)));
    }

    public boolean moveLayer(String layerId, int delta) {
        int index = layerIndex(layerId);
        int target = index + delta;
        if (index < 0 || target < 0 || target >= edited.system.layers.length) {
            return fail("MOVE_LAYER_OUT_OF_RANGE_" + safe(layerId));
        }
        SolumVfxSystem.Layer[] next = edited.system.layers.clone();
        SolumVfxSystem.Layer swap = next[target];
        next[target] = next[index];
        next[index] = swap;
        return apply(edited.withSystem(edited.system.withLayers(next)));
    }

    public boolean setLayerEnabled(String layerId, boolean enabled) {
        int index = layerIndex(layerId);
        if (index < 0) return fail("LAYER_NOT_FOUND_" + safe(layerId));
        SolumVfxSystem.Layer source = edited.system.layers[index];
        return replaceLayer(index, copyLayer(source, enabled, source.space,
            source.spawnShape, source.renderer, source.size,
            source.modules, source.events, source.meshResourceId, source.maskResourceId));
    }

    public boolean setLayerSpawnShape(String layerId, SolumVfxSystem.SpawnShape shape) {
        int index = layerIndex(layerId);
        if (index < 0 || shape == null) return fail("LAYER_SHAPE_INPUT_INVALID");
        SolumVfxSystem.Layer source = edited.system.layers[index];
        return replaceLayer(index, copyLayer(source, source.enabled, source.space,
            shape, source.renderer, source.size, source.modules, source.events,
            source.meshResourceId, source.maskResourceId));
    }

    public boolean setLayerRenderer(String layerId, SolumVfxSystem.RendererType renderer) {
        int index = layerIndex(layerId);
        if (index < 0 || renderer == null) return fail("LAYER_RENDERER_INPUT_INVALID");
        SolumVfxSystem.Layer source = edited.system.layers[index];
        return replaceLayer(index, copyLayer(source, source.space, renderer,
            source.size, source.modules, source.events, source.meshResourceId,
            source.maskResourceId));
    }

    /** Cold native-authoring transaction; source-derived VM/recordings are not rewritten. */
    public boolean setLayerSpawnParameters(String layerId,int budget,float lifetimeSeconds,float radiusMetres) {
        int index=layerIndex(layerId);
        if(index<0 || budget<=0 || !Float.isFinite(lifetimeSeconds) || lifetimeSeconds<=0
                || !Float.isFinite(radiusMetres) || radiusMetres<0)
            return fail("LAYER_SPAWN_PARAMETERS_INVALID");
        if(edited.sourceIdentity!=null || edited.recordedStateSha256!=null)
            return fail("SOURCE_LAYER_SPAWN_EDIT_UNSUPPORTED");
        SolumVfxSystem.Layer source=edited.system.layers[index];
        if(source.birthProgram!=null || source.updateProgram!=null)
            return fail("SOURCE_LAYER_SPAWN_EDIT_UNSUPPORTED");
        // Compiler remains the only population/output budget admission owner.
        return replaceLayer(index,new SolumVfxSystem.Layer(source.id,source.revision+1,source.enabled,
            source.space,source.spawnShape,source.renderer,source.surfaceFilter,budget,
            SolumVfxParameterSource.constant(lifetimeSeconds),SolumVfxParameterSource.constant(radiusMetres),
            source.size,source.material,source.modules,source.events,source.meshResourceId,source.maskResourceId,
            source.coverageMode));
    }

    public boolean setLayerSpace(String layerId, SolumVfxSystem.Space space) {
        int index = layerIndex(layerId);
        if (index < 0 || space == null) return fail("LAYER_SPACE_INPUT_INVALID");
        SolumVfxSystem.Layer source = edited.system.layers[index];
        return replaceLayer(index, copyLayer(source, space, source.renderer,
            source.size, source.modules, source.events, source.meshResourceId,
            source.maskResourceId));
    }

    public boolean setLayerSizeSource(
            String layerId, SolumVfxParameterSource parameterSource) {
        int index = layerIndex(layerId);
        if (index < 0 || parameterSource == null) return fail("LAYER_PARAMETER_INPUT_INVALID");
        SolumVfxSystem.Layer source = edited.system.layers[index];
        return replaceLayer(index, copyLayer(source, source.space, source.renderer,
            parameterSource, source.modules, source.events, source.meshResourceId,
            source.maskResourceId));
    }

    /** One cold, revision-checked gesture transaction, shared by UI and script adapters. */
    public boolean setLayerGesture(String layerId, CurveTarget target, String curveId,
            double[] horizontal, double[] vertical, SolumVfxGestureCurve.Mapping mapping,
            double smoothing, double maximumValueDeviation, long expectedRevision) {
        if(expectedRevision!=documentRevision)return fail("DOCUMENT_REVISION_CONFLICT");
        if(documentRevision==Long.MAX_VALUE)return fail("DOCUMENT_REVISION_EXHAUSTED");
        try {
            SolumCurveAssetV1 curve=SolumVfxGestureCurve.prepare(curveId,documentRevision+1,
                horizontal,vertical,mapping,smoothing,maximumValueDeviation);
            return setLayerCurve(layerId,target,curve,expectedRevision);
        } catch(IllegalArgumentException error) {
            return fail("GESTURE_REJECTED_"+safe(error.getMessage()));
        }
    }

    /** Stores only the canonical curve, never an additional mutable gesture runtime. */
    public boolean setLayerCurve(String layerId,CurveTarget target,
            SolumCurveAssetV1 curve,long expectedRevision) {
        if(expectedRevision!=documentRevision)return fail("DOCUMENT_REVISION_CONFLICT");
        int index=layerIndex(layerId);
        if(index<0 || target==null || curve==null)return fail("CURVE_TARGET_INPUT_INVALID");
        SolumVfxSystem.Layer source=edited.system.layers[index];
        if(edited.sourceIdentity!=null || source.birthProgram!=null || source.updateProgram!=null)
            return fail("CURVE_SOURCE_IMPORTED_EDIT_UNSUPPORTED");
        if(!SolumVfxGestureCurve.finiteNormalized(curve))
            return fail("CURVE_NORMALIZED_DOMAIN_OR_VALUE_INVALID");
        SolumVfxParameterSource parameter=SolumVfxParameterSource.curve(curve);
        if(target==CurveTarget.SIZE)return replaceLayer(index,copyLayer(source,source.space,
            source.renderer,parameter,source.modules,source.events,source.meshResourceId,source.maskResourceId));
        if(target==CurveTarget.OPACITY)return replaceLayer(index,
            source.withMaterialDefinition(source.material.withSource("opacity",parameter)));
        if(source.renderer!=SolumVfxSystem.RendererType.RIBBON
                || source.spawnShape!=SolumVfxSystem.SpawnShape.LINE)
            return fail("CURVE_PATH_REQUIRES_LINE_RIBBON");
        SolumVfxSystem.Module[] modules=source.modules.clone();
        for(int i=modules.length-1;i>=0;i--)if(modules[i].enabled
                && modules[i].type==SolumVfxSystem.ModuleType.RIBBON_PROFILE) {
            SolumVfxSystem.Module old=modules[i];
            modules[i]=new SolumVfxSystem.Module(old.id,old.stage,old.type,true,parameter,
                old.y,old.z,old.value,old.collisionMode,old.collisionResponse);
            return replaceLayer(index,copyLayer(source,source.space,source.renderer,source.size,
                modules,source.events,source.meshResourceId,source.maskResourceId));
        }
        // Match the existing default profile exactly except for the authored width.
        SolumVfxSystem.Module profile=new SolumVfxSystem.Module("authoring_path_profile",
            SolumVfxSystem.ModuleType.RIBBON_PROFILE,true,parameter,
            SolumVfxParameterSource.formula(SolumVfxParameterSource.Formula.IDENTITY,.72f,.22f,0),
            SolumVfxParameterSource.formula(SolumVfxParameterSource.Formula.HALF_SINE,1,0,0),
            SolumVfxParameterSource.constant(0),null,null);
        SolumVfxSystem.Module[] expanded=new SolumVfxSystem.Module[modules.length+1];
        int at=0;while(at<modules.length && modules[at].stage.ordinal()<=profile.stage.ordinal())at++;
        System.arraycopy(modules,0,expanded,0,at);expanded[at]=profile;
        System.arraycopy(modules,at,expanded,at+1,modules.length-at);
        return replaceLayer(index,copyLayer(source,source.space,source.renderer,source.size,
            expanded,source.events,source.meshResourceId,source.maskResourceId));
    }

    public boolean setLayerResources(String layerId, String meshId, String maskId) {
        int index = layerIndex(layerId);
        if (index < 0) return fail("LAYER_RESOURCE_INPUT_INVALID");
        SolumVfxSystem.Layer source = edited.system.layers[index];
        return replaceLayer(index, copyLayer(source, source.space, source.renderer,
            source.size, source.modules, source.events, meshId, maskId));
    }

    /** Replace canonical material data atomically; unsupported physical features fail in compiler. */
    public boolean setLayerMaterial(String layerId, SolumVfxSystem.MaterialDefinition material) {
        int index = layerIndex(layerId);
        if (index < 0 || material == null) return fail("LAYER_MATERIAL_INPUT_INVALID");
        if(!material.valid())return documentFailure("MATERIAL","FIELDS_OR_FEATURES_INVALID");
        SolumVfxSystem.Layer source = edited.system.layers[index];
        String matchingMask = SolumVfxResourceCatalog.defaultMaskId(material.textureId);
        SolumVfxSystem.Layer layer=new SolumVfxSystem.Layer(source.id, source.revision + 1,
            source.enabled, source.space, source.spawnShape, source.renderer, source.surfaceFilter,
            source.budget, source.lifetime, source.spawnRadius, source.size, material,
            source.modules, source.events, source.meshResourceId, matchingMask,
            source.coverageMode);
        if(edited.constructionProgram!=null&&edited.constructionProgram.hasStageProgrammes()
                &&!edited.constructionProgram.hasSource()&&material.color!=source.material.color) {
            // Stage COLOR belongs to the typed programme. A legacy CPU tint
            // edit must not publish success while leaving GPU pixels unchanged.
            SolumVfxSystem.Layer[] rows=edited.system.layers.clone();rows[index]=layer;
            SolumVfxRecipe candidate=edited.withSystem(edited.system.withLayers(rows));
            rows[index]=layer.withMaterialDefinition(material.withColorSource(source.material.color));
            SolumVfxRecipe unchangedColor=edited.withSystem(edited.system.withLayers(rows));
            if(!SolumVfxDocumentCodec.derivedRecipeSha256(candidate).equals(SolumVfxDocumentCodec.derivedRecipeSha256(unchangedColor)))
                return fail("TYPED_STAGE_COLOR_OWNED_BY_PROGRAMME_USE_STAGE_RECOOK_OR_AUTHORED_MATERIAL");
        }
        if(edited.constructionProgram!=null&&edited.constructionProgram.hasSource()) {
            if(material.color.kind!=SolumVfxColorSource.Kind.CONSTANT)
                return fail("SOURCE_MATERIAL_EDIT_REQUIRES_RESOURCE_COOK");
            SolumVfxSystem.Layer[] layers=edited.system.layers.clone();layers[index]=layer;
            SolumVfxRecipe candidate=edited.withSystem(edited.system.withLayers(layers));
            // Exact canonical derived comparison,not rounded display JSON:
            // only constant color may change through this no-resource-cook path.
            layers[index]=layer.withMaterialDefinition(source.material.withColorSource(material.color));
            SolumVfxRecipe tintOnly=edited.withSystem(edited.system.withLayers(layers));
            if(!SolumVfxDocumentCodec.derivedRecipeSha256(candidate).equals(SolumVfxDocumentCodec.derivedRecipeSha256(tintOnly)))
                return fail("SOURCE_MATERIAL_EDIT_REQUIRES_RESOURCE_COOK");
            try {
                SolumVfxConstructionProgram program=edited.constructionProgram.withLayerTint(
                    edited,candidate,layerId,material.color.documentStart());
                return apply(candidate.withConstructionProgram(program));
            } catch(RuntimeException|LinkageError error) {
                String message=error.getMessage(),reason=error.getClass().getSimpleName();
                if(message!=null) {
                    int at=message.indexOf("REASON_CODE=");
                    String code=at<0?message:message.substring(at+12).split(" ",2)[0];
                    if(code.matches("[A-Za-z0-9_.:-]{1,120}"))reason=code;
                }
                return documentFailure("SOURCE_LAYER_TINT",reason);
            }
        }
        return replaceLayer(index,layer);
    }

    public boolean setLayerTexture(
            String layerId, String textureId, int flipbookColumns, int flipbookRows) {
        if (flipbookColumns < 1 || flipbookColumns > 16 || flipbookRows < 1 || flipbookRows > 16)
            return fail("FLIPBOOK_GRID_OUT_OF_RANGE");
        int index = layerIndex(layerId);
        if (index < 0) return fail("LAYER_TEXTURE_INPUT_INVALID");
        SolumVfxSystem.Layer source = edited.system.layers[index];
        return setLayerMaterial(layerId, source.material.withTextureResource(
            textureId, flipbookColumns, flipbookRows));
    }

    public boolean setLayerCoverage(
            String layerId, SolumVfxSystem.CoverageMode coverageMode) {
        int index = layerIndex(layerId);
        if (index < 0 || coverageMode == null) return fail("LAYER_COVERAGE_INPUT_INVALID");
        SolumVfxSystem.Layer source = edited.system.layers[index];
        return replaceLayer(index, copyLayer(source, source.enabled, source.space,
            source.spawnShape, source.renderer, source.size, source.modules,
            source.events, source.meshResourceId, source.maskResourceId, coverageMode));
    }

    public boolean addModule(String layerId, SolumVfxSystem.Module module) {
        int index = layerIndex(layerId);
        if (index < 0 || module == null) return fail("ADD_MODULE_INPUT_INVALID");
        SolumVfxSystem.Layer source = edited.system.layers[index];
        SolumVfxSystem.Module[] modules =
            new SolumVfxSystem.Module[source.modules.length + 1];
        // Cold authoring insertion: existing executable stage order is canonical.
        // Appending INITIALIZE after UPDATE made valid UI/CLI additions impossible.
        // Preserve all existing ordering and append within the new module's stage.
        int at=0;
        while(at<source.modules.length
                && source.modules[at].stage.ordinal()<=module.stage.ordinal())at++;
        System.arraycopy(source.modules,0,modules,0,at);
        modules[at]=module;
        System.arraycopy(source.modules,at,modules,at+1,source.modules.length-at);
        return replaceLayer(index, copyLayer(source, source.space, source.renderer,
            source.size, modules, source.events, source.meshResourceId, source.maskResourceId));
    }

    public boolean setModule(String layerId, String moduleId, SolumVfxSystem.Module replacement) {
        int index = layerIndex(layerId);
        if (index < 0 || replacement == null) return fail("MODULE_REPLACEMENT_INVALID");
        SolumVfxSystem.Layer source = edited.system.layers[index];
        SolumVfxSystem.Module[] modules = source.modules.clone();
        for (int i = 0; i < modules.length; i++) {
            if (!modules[i].id.equals(moduleId)) continue;
            modules[i] = replacement;
            return replaceLayer(index, copyLayer(source, source.space, source.renderer,
                source.size, modules, source.events, source.meshResourceId, source.maskResourceId));
        }
        return fail("MODULE_NOT_FOUND_" + safe(moduleId));
    }

    /** Cold editor command: toggle execution without losing authored sources or stage. */
    public boolean setModuleEnabled(String layerId, String moduleId, boolean enabled) {
        int index = layerIndex(layerId);
        if (index < 0) return fail("MODULE_ENABLED_LAYER_NOT_FOUND");
        for (SolumVfxSystem.Module module : edited.system.layers[index].modules) {
            if (!module.id.equals(moduleId)) continue;
            return setModule(layerId, moduleId, new SolumVfxSystem.Module(
                module.id, module.stage, module.type, enabled, module.x, module.y,
                module.z, module.value, module.collisionMode, module.collisionResponse));
        }
        return fail("MODULE_NOT_FOUND_" + safe(moduleId));
    }

    public boolean removeModule(String layerId, String moduleId) {
        int index = layerIndex(layerId);
        if (index < 0) return fail("REMOVE_MODULE_LAYER_NOT_FOUND");
        SolumVfxSystem.Layer source = edited.system.layers[index];
        int moduleIndex = -1;
        for (int i = 0; i < source.modules.length; i++) {
            if (source.modules[i].id.equals(moduleId)) { moduleIndex = i; break; }
        }
        if (moduleIndex < 0) return fail("MODULE_NOT_FOUND_" + safe(moduleId));
        SolumVfxSystem.Module[] modules =
            new SolumVfxSystem.Module[source.modules.length - 1];
        System.arraycopy(source.modules, 0, modules, 0, moduleIndex);
        System.arraycopy(source.modules, moduleIndex + 1, modules, moduleIndex,
            modules.length - moduleIndex);
        return replaceLayer(index, copyLayer(source, source.space, source.renderer,
            source.size, modules, source.events, source.meshResourceId, source.maskResourceId));
    }

    public boolean moveModule(String layerId, String moduleId, int delta) {
        int index = layerIndex(layerId);
        if (index < 0) return fail("MOVE_MODULE_LAYER_NOT_FOUND");
        SolumVfxSystem.Layer source = edited.system.layers[index];
        int moduleIndex = -1;
        for (int i = 0; i < source.modules.length; i++) {
            if (source.modules[i].id.equals(moduleId)) { moduleIndex = i; break; }
        }
        int target = moduleIndex + delta;
        if (moduleIndex < 0 || target < 0 || target >= source.modules.length) {
            return fail("MOVE_MODULE_OUT_OF_RANGE_" + safe(moduleId));
        }
        SolumVfxSystem.Module[] modules = source.modules.clone();
        SolumVfxSystem.Module swap = modules[target];
        modules[target] = modules[moduleIndex];
        modules[moduleIndex] = swap;
        return replaceLayer(index, copyLayer(source, source.space, source.renderer,
            source.size, modules, source.events, source.meshResourceId,
            source.maskResourceId));
    }

    public boolean configureEvent(String layerId, SolumVfxSystem.EventBinding binding) {
        int index = layerIndex(layerId);
        if (index < 0 || binding == null) return fail("EVENT_INPUT_INVALID");
        SolumVfxSystem.Layer source = edited.system.layers[index];
        SolumVfxSystem.EventBinding[] events =
            new SolumVfxSystem.EventBinding[source.events.length + 1];
        System.arraycopy(source.events, 0, events, 0, source.events.length);
        events[events.length - 1] = binding;
        return replaceLayer(index, copyLayer(source, source.space, source.renderer,
            source.size, source.modules, events, source.meshResourceId, source.maskResourceId));
    }

    public String capabilitySummary() {
        return SolumVfxRecipeCompiler.CAPABILITY_ID
            + ":SPRITE,FLIPBOOK,RIBBON,MESH,BEAM_LINE,LIGHT;"
            + "HOOKS:MESH_VOLUME_SDF,DECAL,VOLUME,DISTORTION,SOFT_PARTICLE";
    }

    /** Optimistic editor/script edit. Call on the same owner thread as apply().
     * Recipe/container snapshots detach caller-owned legacy arrays.
     */
    public boolean applyIfRevision(long expectedRevision, SolumVfxRecipe next) {
        if (expectedRevision != documentRevision) {
            return fail("DOCUMENT_REVISION_CONFLICT");
        }
        return apply(next);
    }

    public boolean apply(SolumVfxRecipe next) {
        return apply(next,documentRevision,null);
    }

    /** A cold worker returns a complete candidate, never a partly installed
     * programme. The existing history owner is the only publication point.
     * Cancellation may be signalled while native preparation runs; it is read
     * again before publication. The supplier must only read cancellation state. */
    public boolean applyPreparedConstruction(SolumVfxRecipe next,long expectedRevision,
            java.util.function.BooleanSupplier cancelled) {
        if(expectedRevision!=documentRevision)return fail("DOCUMENT_REVISION_CONFLICT");
        if(next==null||next.constructionProgram==null||!next.constructionProgram.hasSource())
            return documentFailure("PREPARED_CONSTRUCTION","SOURCE_PROGRAM_REQUIRED");
        if(cancelled==null)return documentFailure("PREPARED_CONSTRUCTION","CANCELLATION_STATE_REQUIRED");
        return apply(next,expectedRevision,cancelled);
    }

    private boolean apply(SolumVfxRecipe next,long expectedRevision,
            java.util.function.BooleanSupplier cancelled) {
        if(cancelled(cancelled))return false;
        if (documentRevision == Long.MAX_VALUE) {
            return fail("DOCUMENT_REVISION_EXHAUSTED");
        }
        SolumVfxRecipe candidate = next == null ? null : next.copyForAuthoring();
        String identityFailure = identityFailure(candidate);
        if (identityFailure != null) return fail(identityFailure);
        SolumVfxRecipeCompiler.Result result = compiler.compile(candidate);
        if (!result.accepted()) {
            status = result.reason;
            return false;
        }
        if (!nativeConstructionReady(result.compiled,"APPLY")) return false;
        if(cancelled(cancelled))return false;
        if(expectedRevision!=documentRevision)return fail("DOCUMENT_REVISION_CONFLICT");
        // Compile once. The accepted document is separately detached from the
        // compiler/runtime export, whose legacy public arrays remain visible.
        SolumVfxRecipe frozen = candidate.copyForAuthoring();
        push(undo, edited);
        redo.clear();
        edited = frozen;
        compiled = result.compiled;
        documentRevision++;
        status = "LIVE_REVISION_" + edited.revision;
        if (enabled) eventRevision++;
        return true;
    }

    private boolean cancelled(java.util.function.BooleanSupplier check) {
        if(check==null)return false;
        try {
            if(!check.getAsBoolean())return false;
            documentFailure("PREPARED_CONSTRUCTION","CANCELLED_BEFORE_PUBLICATION");
        }catch(RuntimeException failure) {
            documentFailure("PREPARED_CONSTRUCTION","CANCELLATION_CHECK_FAILED");
        }
        return true;
    }

    public boolean undo() { return restoreHistory(undo, redo, "UNDO"); }
    public boolean redo() { return restoreHistory(redo, undo, "REDO"); }

    private boolean restoreHistory(ArrayDeque<SolumVfxRecipe> from,
            ArrayDeque<SolumVfxRecipe> to, String operation) {
        if (from.isEmpty()) return fail(operation + "_EMPTY");
        if (documentRevision == Long.MAX_VALUE) return fail("DOCUMENT_REVISION_EXHAUSTED");
        SolumVfxRecipe target = from.peekLast();
        SolumVfxRecipeCompiler.Result result = compiler.compile(target.copyForAuthoring());
        if (!result.accepted()) return fail(result.reason);
        if (!nativeConstructionReady(result.compiled,operation)) return false;
        push(to, edited);
        edited = from.removeLast();
        compiled = result.compiled;
        documentRevision++;
        if (enabled) eventRevision++;
        status = operation + "_DOCUMENT_" + documentRevision;
        return true;
    }

    private static void push(ArrayDeque<SolumVfxRecipe> history, SolumVfxRecipe value) {
        if (history.size() == HISTORY_LIMIT) history.removeFirst();
        history.addLast(value);
    }

    /** Cold document/profile gate,never a per-frame simulation in Java. The
     * matching native consumer must be available before publication. GPU
     * instances/materials/current-owner inputs are bound by the scene owner
     * on activation;this gate does not claim that a GPU instance exists yet. */
    private boolean nativeConstructionReady(SolumVfxCompiledRecipe candidate,String operation) {
        if(candidate.source.constructionProgram==null)return true;
        boolean staged=candidate.source.constructionProgram.hasStageProgrammes();
        try(SolumVfxConstructionTimeline prepared=staged
                ?SolumVfxConstructionTimeline.prepareForGpuConsumer(candidate)
                :SolumVfxConstructionTimeline.prepare(candidate)) {
            prepared.seal();return true;
        } catch(IOException | RuntimeException | LinkageError error) {
            // Native errors carry a causal reason, while OS/IO messages may
            // contain private paths. Keep only a bounded machine reason token.
            String message=error.getMessage(),code=error.getClass().getSimpleName();
            if(message!=null) {
                int at=message.indexOf("REASON_CODE=");
                if(at>=0)message=message.substring(at+12).split(" ",2)[0];
                if(message.matches("[A-Za-z0-9_.:-]{1,120}"))code=message;
            }
            status="OWNER=SolumVfxAuthoringApi REASON_CODE=CONSTRUCTION_PREFLIGHT_"+code
                +" INPUT_STATE="+operation+"_DOCUMENT_REVISION_"+documentRevision
                +" EXPECTED=COMPLETE_NATIVE_CONSTRUCTION_PREPARE ACTUAL=REJECTED"
                 +" ACTION_TAKEN=PRESERVE_DOCUMENT_HISTORY_RUNTIME_AND_SAVED_FILE";
            return false;
        }
    }

    /** Stable IDs are scoped: layers per system, modules/events per layer. */
    private static String identityFailure(SolumVfxRecipe recipe) {
        if (recipe == null || recipe.system == null) return null; // Compiler owns missing data.
        HashSet<String> layers = new HashSet<>();
        for (SolumVfxSystem.Layer layer : recipe.system.layers) {
            if (layer == null) continue;
            if (!layers.add(layer.id)) return "DUPLICATE_LAYER_ID_" + layer.id;
            HashSet<String> modules = new HashSet<>();
            for (SolumVfxSystem.Module module : layer.modules)
                if (module != null && !modules.add(module.id))
                    return "DUPLICATE_MODULE_ID_" + layer.id + "." + module.id;
            HashSet<String> events = new HashSet<>();
            for (SolumVfxSystem.EventBinding event : layer.events)
                if (event != null && !events.add(event.id))
                    return "DUPLICATE_EVENT_ID_" + layer.id + "." + event.id;
        }
        return null;
    }

    public void save() {
        saved = edited;
        status = "SAVED_REVISION_" + saved.revision;
    }

    /** Lossless native authoring wire document; cold path, unlike canonicalJson(). */
    public String exportDocument() { return SolumVfxDocumentCodec.encode(edited); }

    /** Owner-thread transaction: decode and compile before publishing any change. */
    public boolean loadDocument(String document, long expectedRevision) {
        if (expectedRevision != documentRevision) return documentFailure("LOAD", "DOCUMENT_REVISION_CONFLICT");
        try {
            SolumVfxRecipe candidate = SolumVfxDocumentCodec.decode(document);
            if (!applyIfRevision(expectedRevision, candidate)) return documentFailure("LOAD", status);
            saved = edited;
            status = "LOADED_DOCUMENT_" + documentRevision;
            return true;
        } catch (IllegalArgumentException error) {
            return documentFailure("LOAD", error.getMessage());
        }
    }

    /** On failed publication both prior file and saved A/B snapshot remain intact. */
    public boolean saveToFile(Path path, long expectedRevision) {
        if (expectedRevision != documentRevision) return documentFailure("SAVE", "DOCUMENT_REVISION_CONFLICT");
        if (path == null) return documentFailure("SAVE", "FILE_PATH_MISSING");
        try {
            String document = exportDocument();
            SolumVfxDocumentFile.writeAtomic(path, document);
            saved = edited;
            status = "SAVED_FILE_DOCUMENT_" + documentRevision;
            return true;
        } catch (IllegalArgumentException error) {
            return documentFailure("SAVE", error.getMessage());
        } catch (IOException error) {
            return documentFailure("SAVE", fileReason(error));
        } catch (SecurityException error) {
            return documentFailure("SAVE", "FILE_PERMISSION_DENIED");
        }
    }

    public boolean loadFromFile(Path path, long expectedRevision) {
        if (expectedRevision != documentRevision) return documentFailure("LOAD", "DOCUMENT_REVISION_CONFLICT");
        if (path == null) return documentFailure("LOAD", "FILE_PATH_MISSING");
        try {
            return loadDocument(SolumVfxDocumentFile.read(path), expectedRevision);
        } catch (IOException error) {
            return documentFailure("LOAD", fileReason(error));
        } catch (SecurityException error) {
            return documentFailure("LOAD", "FILE_PERMISSION_DENIED");
        }
    }

    private static String fileReason(IOException error) {
        String reason = error.getMessage();
        // Filesystem exception messages may contain private paths; report the type only.
        return reason != null && reason.startsWith("VFX_DOCUMENT_")
            ? reason : "FILE_IO_" + error.getClass().getSimpleName();
    }

    private boolean documentFailure(String operation, String reason) {
        String safe = reason == null ? "DOCUMENT_INVALID" : reason.replace('\n', '_').replace('\r', '_');
        if (safe.length() > 192) safe = safe.substring(0, 192);
        status = "OWNER=SolumVfxAuthoringApi REASON_CODE=" + safe
            + " INPUT_STATE=" + operation + "_DOCUMENT_REVISION_" + documentRevision
            + " EXPECTED=VALID_COMPLETE_DOCUMENT ACTUAL=REJECTED ACTION_TAKEN=PRESERVE_DOCUMENT_RUNTIME_AND_SAVED_FILE";
        return false;
    }

    public void play() {
        if (compiled == null) {
            enabled = false;
            status = "FAIL_CLOSED_COMPILED_RECIPE_MISSING";
            return;
        }
        enabled = true;
        eventRevision++;
        status = "PLAYING_REVISION_" + edited.revision;
    }

    public void retrigger() {
        if (enabled()) {
            eventRevision++;
            status = "RETRIGGER_" + eventRevision;
        } else {
            play();
        }
    }

    public void stop() {
        enabled = false;
        status = "STOPPED";
    }

    /** A = saved recipe, B = live edited recipe. Exactly one recipe is active. */
    public void selectAb(boolean editedB) {
        SolumVfxRecipe target = editedB ? edited : saved;
        SolumVfxRecipeCompiler.Result result = compiler.compile(target.copyForAuthoring());
        if (!result.accepted()) {
            enabled = false;
            status = result.reason;
            return;
        }
        if (!nativeConstructionReady(result.compiled,editedB?"AB_B":"AB_A")) return;
        compiled = result.compiled;
        enabled = true;
        eventRevision++;
        status = editedB ? "AB_B_EDITED" : "AB_A_SAVED";
    }

    public String canonicalJson() { return edited.toCanonicalJson(); }

    private boolean replaceLayer(int index, SolumVfxSystem.Layer layer) {
        SolumVfxSystem.Layer[] next = edited.system.layers.clone();
        next[index] = layer;
        return apply(edited.withSystem(edited.system.withLayers(next)));
    }

    private int layerIndex(String id) {
        if (edited.system == null || id == null) return -1;
        for (int index = 0; index < edited.system.layers.length; index++) {
            if (edited.system.layers[index].id.equals(id)) return index;
        }
        return -1;
    }

    private boolean fail(String reason) {
        status = "FAIL_CLOSED_" + reason;
        return false;
    }

    private static SolumVfxSystem.Layer copyLayer(
            SolumVfxSystem.Layer source, SolumVfxSystem.Space space,
            SolumVfxSystem.RendererType renderer, SolumVfxParameterSource size,
            SolumVfxSystem.Module[] modules, SolumVfxSystem.EventBinding[] events,
            String meshId, String maskId) {
        return new SolumVfxSystem.Layer(
            source.id, source.revision + 1L, source.enabled, space,
            source.spawnShape, renderer, source.surfaceFilter, source.budget,
            source.lifetime, source.spawnRadius, size, source.material,
            modules, events, meshId, maskId, source.coverageMode);
    }

    private static SolumVfxSystem.Layer copyLayer(
            SolumVfxSystem.Layer source, boolean enabled,
            SolumVfxSystem.Space space, SolumVfxSystem.SpawnShape shape,
            SolumVfxSystem.RendererType renderer, SolumVfxParameterSource size,
            SolumVfxSystem.Module[] modules, SolumVfxSystem.EventBinding[] events,
            String meshId, String maskId) {
        return new SolumVfxSystem.Layer(
            source.id, source.revision + 1L, enabled, space, shape, renderer,
            source.surfaceFilter, source.budget, source.lifetime,
            source.spawnRadius, size, source.material, modules, events, meshId, maskId,
            source.coverageMode);
    }

    private static SolumVfxSystem.Layer copyLayer(
            SolumVfxSystem.Layer source, boolean enabled,
            SolumVfxSystem.Space space, SolumVfxSystem.SpawnShape shape,
            SolumVfxSystem.RendererType renderer, SolumVfxParameterSource size,
            SolumVfxSystem.Module[] modules, SolumVfxSystem.EventBinding[] events,
            String meshId, String maskId, SolumVfxSystem.CoverageMode coverageMode) {
        return new SolumVfxSystem.Layer(
            source.id, source.revision + 1L, enabled, space, shape, renderer,
            source.surfaceFilter, source.budget, source.lifetime,
            source.spawnRadius, size, source.material, modules, events, meshId, maskId,
            coverageMode);
    }

    private static String safe(String value) {
        if (value == null || value.trim().isEmpty()) return "UNKNOWN";
        return value.trim().replaceAll("[^A-Za-z0-9_.-]", "_");
    }
}
