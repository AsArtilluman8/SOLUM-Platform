package com.solum.engine.vfx;

/** Validated immutable runtime form; unsupported recipes never reach the physical backend. */
public final class SolumVfxCompiledRecipe {
    public final SolumVfxRecipe source;
    public final long compileRevision;
    public final int maximumQuads;
    public final String capabilityId;
    public final SolumVfxSystem system;
    public final int layerCount;
    public final SolumVfxExecutionPlan executionPlan;
    private final SolumVfxStageProgramme.Admitted[] stages;
    private final SolumVfxStageMeshInput[] stageInputs;
    private final SolumVfxSourceGpuProgramme.Admitted[] sourceGpu;

    SolumVfxCompiledRecipe(
            SolumVfxRecipe source, long compileRevision,
            int maximumQuads, String capabilityId,
            SolumVfxExecutionPlan executionPlan) {
        this(source,compileRevision,maximumQuads,capabilityId,executionPlan,null,null);
    }
    SolumVfxCompiledRecipe(SolumVfxRecipe source,long compileRevision,int maximumQuads,String capabilityId,
            SolumVfxExecutionPlan executionPlan,SolumVfxStageProgramme.Admitted[] stages,SolumVfxStageMeshInput[] inputs) {
        this(source,compileRevision,maximumQuads,capabilityId,executionPlan,stages,inputs,null);
    }
    SolumVfxCompiledRecipe(SolumVfxRecipe source,long compileRevision,int maximumQuads,String capabilityId,
            SolumVfxExecutionPlan executionPlan,SolumVfxStageProgramme.Admitted[] stages,SolumVfxStageMeshInput[] inputs,
            SolumVfxSourceGpuProgramme.Admitted[] sourceGpu) {
        this.source = source;
        this.compileRevision = compileRevision;
        this.maximumQuads = maximumQuads;
        this.capabilityId = capabilityId;
        this.system = source == null ? null : source.system;
        this.layerCount = system == null ? 0 : system.layers.length;
        this.executionPlan = executionPlan;
        if(stages!=null&&stages.length!=layerCount)throw new IllegalArgumentException("STAGE_COMPILED_LAYER_CLOSURE");
        this.stages=stages==null?new SolumVfxStageProgramme.Admitted[layerCount]:stages.clone();
        if(inputs!=null&&inputs.length!=layerCount)throw new IllegalArgumentException("STAGE_COMPILED_INPUT_CLOSURE");
        stageInputs=inputs==null?new SolumVfxStageMeshInput[layerCount]:inputs.clone();
        if(sourceGpu!=null&&sourceGpu.length!=layerCount)throw new IllegalArgumentException("SOURCE_GPU_LAYER_CLOSURE");
        this.sourceGpu=sourceGpu==null?new SolumVfxSourceGpuProgramme.Admitted[layerCount]:sourceGpu.clone();
        for(int i=0;i<layerCount;i++)if(this.sourceGpu[i]!=null)this.sourceGpu[i].requireMesh(stageInputs[i]);
    }
    public SolumVfxStageProgramme.Admitted stageProgramme(int layer){return stages[layer];}
    SolumVfxStageMeshInput stageMeshInput(int layer){return stageInputs[layer];}
    SolumVfxSourceGpuProgramme.Admitted sourceGpuProgramme(int layer){return sourceGpu[layer];}
    boolean hasSourceGpuProgrammes(){for(SolumVfxSourceGpuProgramme.Admitted p:sourceGpu)if(p!=null)return true;return false;}

    /** One bounded native-source material edit, not a general recipe hot-swap.
     * Exact existing canonical wire guards all non-material data. SOURCE bodies
     * and projection are independently pinned by the SAME admitted cache artifact. */
    void requireSameNativeMaterialSimulation(SolumVfxCompiledRecipe next) {
        if(next==null || layerCount!=1 || next.layerCount!=1 || sourceGpu[0]==null || next.sourceGpu[0]==null
                || sourceGpu[0].artifact!=next.sourceGpu[0].artifact
                || source.sourceIdentity==null || next.source.sourceIdentity==null
                || source.recordedStateSha256!=null || next.source.recordedStateSha256!=null
                || source.constructionProgram!=null || next.source.constructionProgram!=null
                || !source.sourceIdentity.asset.equals(next.source.sourceIdentity.asset)
                || !source.sourceIdentity.sha256.equals(next.source.sourceIdentity.sha256)
                || !source.sourceIdentity.engineVersion.equals(next.source.sourceIdentity.engineVersion)
                || !SolumVfxDocumentCodec.materialInstanceShape(system.layers[0].material)
                    .equals(SolumVfxDocumentCodec.materialInstanceShape(next.system.layers[0].material))
                || !materialNeutralFingerprint(this,system.layers[0].material)
                    .equals(materialNeutralFingerprint(next,system.layers[0].material)))
            throw new IllegalArgumentException("vfx_native_material_simulation_changed");
    }
    private static String materialNeutralFingerprint(SolumVfxCompiledRecipe compiled,
            SolumVfxSystem.MaterialDefinition neutral) {
        SolumVfxRecipe r=compiled.source;SolumVfxSystem.Layer l=compiled.system.layers[0];
        // Only the comparison copy omits SOURCE programs, which the artifact
        // identity above verifies. Runtime/authoring never consume this copy.
        SolumVfxSystem.Layer plain=new SolumVfxSystem.Layer(l.id,l.revision,l.enabled,l.space,l.spawnShape,
            l.renderer,l.surfaceFilter,l.budget,l.lifetime,l.spawnRadius,l.size,neutral,l.modules,l.events,
            l.meshResourceId,l.maskResourceId,l.coverageMode);
        SolumVfxSystem system=new SolumVfxSystem(compiled.system.id,compiled.system.revision,
            new SolumVfxSystem.Layer[]{plain},compiled.system.capabilityId,compiled.system.eventChannelId);
        SolumVfxRecipe plainRecipe=new SolumVfxRecipe(r.id,r.revision,r.archetype,r.attachment,r.previewSurface,
            r.colorTheme,r.primaryR,r.primaryG,r.primaryB,r.accentR,r.accentG,r.accentB,r.sprite,r.ribbon,r.mesh,
            r.light,r.intensity,r.size,r.speed,r.durationSeconds,r.ribbonWidth,r.sparkBudget,r.lightIntensity,
            system,null,null);
        return SolumVfxDocumentCodec.derivedRecipeSha256(plainRecipe);
    }
}
