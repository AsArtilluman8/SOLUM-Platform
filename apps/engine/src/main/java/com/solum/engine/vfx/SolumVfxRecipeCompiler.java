package com.solum.engine.vfx;

/** Bounded recipe compiler shared by local UI and future command/API adapters. */
public final class SolumVfxRecipeCompiler {
    private final SolumVfxStageProgramme.Compiler stageCompiler;
    private final SolumVfxSourceGpuProgramme.Compiler sourceGpuCompiler;
    public SolumVfxRecipeCompiler(){this(null);}
    /** Application-owned offline compiler,never selected by imported data. */
    public SolumVfxRecipeCompiler(SolumVfxStageProgramme.Compiler compiler){this(compiler,null);}
    public SolumVfxRecipeCompiler(SolumVfxStageProgramme.Compiler compiler,SolumVfxSourceGpuProgramme.Compiler sourceCompiler){
        stageCompiler=compiler;sourceGpuCompiler=sourceCompiler;
    }
    public static final String CAPABILITY_ID =
        "SOLUM_FILAMENT_LAYERED_SPRITE_FLIPBOOK_RIBBON_MESH_BEAM_LIGHT_V2";
    // Shared with the presenter upload capacity. Per-layer and stateful limits remain separate.
    public static final int MAX_OUTPUT_QUADS = 512;

    public static final class Result {
        public final SolumVfxCompiledRecipe compiled;
        public final String reason;

        Result(SolumVfxCompiledRecipe compiled, String reason) {
            this.compiled = compiled;
            this.reason = reason;
        }

        public boolean accepted() { return compiled != null; }
    }

    public Result compile(SolumVfxRecipe recipe) {
        if (recipe == null) return reject("RECIPE_MISSING");
        if (recipe.system == null) {
            return reject("ARCHETYPE_HAS_NO_V2_SYSTEM_" + recipe.archetype.name());
        }
        if(recipe.constructionProgram!=null) {
            try {recipe.constructionProgram.validateFor(recipe);}
            catch(IllegalArgumentException error){return reject(error.getMessage());}
        }
        int stateSlots = 0;
        for (SolumVfxSystem.Layer layer : recipe.system.layers) {
            if (layer == null) return reject("BUDGET_LAYER_NULL");
            if (layer.budget < 0 || layer.budget > 128)
                return reject("BUDGET_LAYER=" + layer.id + " OUTPUT=" + layer.renderer
                    + " REQUESTED=" + layer.budget + " LIMIT=128 ACTION=REJECT");
            stateSlots += layer.budget;
            if (stateSlots > 256) return reject("STATE_BUDGET_LAYER=" + layer.id
                + " REQUESTED=" + stateSlots + " LIMIT=256 ACTION=REJECT");
        }
        for (SolumVfxSystem.SurfaceFilter surface : SolumVfxSystem.SurfaceFilter.values()) {
            if (surface == SolumVfxSystem.SurfaceFilter.ANY) continue;
            int quads = 0;
            for (SolumVfxSystem.Layer layer : recipe.system.layers) {
                if (!layer.enabled || layer.renderer == SolumVfxSystem.RendererType.LIGHT
                    || (layer.surfaceFilter != SolumVfxSystem.SurfaceFilter.ANY
                        && layer.surfaceFilter != surface)) continue;
                quads += SolumVfxSystem.outputQuadBudget(layer);
                if (quads > MAX_OUTPUT_QUADS) return reject("QUAD_BUDGET_LAYER=" + layer.id
                    + " OUTPUT=" + layer.renderer + " SURFACE=" + surface
                    + " REQUESTED=" + quads + " LIMIT=" + MAX_OUTPUT_QUADS + " ACTION=REJECT");
            }
        }
        if (!recipe.system.valid()) {
            return reject("SYSTEM_VALIDATION_FAILED_" + recipe.system.id);
        }
        if (recipe.system.layers.length > SolumVfxEventExecution.MAX_LAYERS)
            return reject("EVENT_LAYER_CAPACITY");
        SolumVfxExecutionPlan.LayerPlan[] layerPlans =
            new SolumVfxExecutionPlan.LayerPlan[recipe.system.layers.length];
        for (int layerIndex = 0; layerIndex < recipe.system.layers.length; layerIndex++) {
            SolumVfxSystem.Layer layer = recipe.system.layers[layerIndex];
            if (layer.events.length > SolumVfxEventExecution.MAX_BINDINGS)
                return reject("EVENT_BINDING_CAPACITY_" + layer.id);
            for (SolumVfxSystem.EventBinding binding : layer.events) {
                if (binding.action == SolumVfxSystem.EventActionType.SET_PARAMETER
                        || binding.action == SolumVfxSystem.EventActionType.LIGHT_PULSE
                        || binding.action == SolumVfxSystem.EventActionType.AUDIO_REQUEST_HOOK)
                    return reject("EVENT_ACTION_NOT_EXECUTABLE_" + binding.action);
                if (binding.action != SolumVfxSystem.EventActionType.WORLD_EFFECT_REQUEST
                        && !"self".equals(binding.targetId)
                        && SolumVfxEventExecution.index(recipe.system, binding.targetId) < 0)
                    return reject("EVENT_TARGET_MISSING_" + binding.targetId);
            }
            if (layer.renderer == SolumVfxSystem.RendererType.DECAL_HOOK
                    && (layer.budget != 1 || layer.spawnShape != SolumVfxSystem.SpawnShape.POINT
                        || layer.material.blendMode != SolumVfxSystem.BlendMode.ALPHA)) {
                return reject("DECAL_REQUIRES_SINGLE_POINT_ALPHA_LAYER");
            }
            if (layer.renderer == SolumVfxSystem.RendererType.VOLUME_HOOK) {
                return reject("RENDERER_HOOK_NOT_EXECUTABLE_" + layer.renderer.name());
            }
            if (layer.spawnShape == SolumVfxSystem.SpawnShape.MESH_SURFACE
                    || layer.spawnShape == SolumVfxSystem.SpawnShape.MESH_VOLUME_SDF) {
                return reject("SPAWN_HOOK_NOT_EXECUTABLE_" + layer.spawnShape.name());
            }
            // Cold admission has already verified the authored binding's bytes,
            // shading, blend and depth tuple. A typed lit opaque program may
            // write depth; a mere authored ID (or a legacy texture) may not.
            boolean verifiedMaterial = SolumVfxResourceCatalog.materialExecutable(layer.material);
            boolean authoredLitOpaque = verifiedMaterial
                && SolumVfxResourceCatalog.authoredMaterial(layer.material) != null
                && layer.material.lightingMode == SolumVfxSystem.LightingMode.SCENE_LIT
                && layer.material.blendMode == SolumVfxSystem.BlendMode.OPAQUE;
            if (!verifiedMaterial
                    || layer.material.depthBehavior
                        != SolumVfxSystem.DepthBehavior.TEST_NO_WRITE
                        && !((SolumVfxResourceCatalog.preparedSourceMaterial(layer.material)!=null
                                || authoredLitOpaque)
                            && layer.material.depthBehavior==SolumVfxSystem.DepthBehavior.TEST_AND_WRITE)
                    || layer.material.meshPbrHook || layer.material.distortionHook
                    || layer.material.castShadows || layer.material.receiveShadows
                    ) {
                return reject("MATERIAL_CAPABILITY_NOT_EXECUTABLE_" + layer.material.id);
            }
            if (layer.material.lightingMode == SolumVfxSystem.LightingMode.SCENE_LIT
                    && layer.material.blendMode == SolumVfxSystem.BlendMode.ADDITIVE) {
                return reject("SCENE_LIT_ADDITIVE_NOT_EXECUTABLE_" + layer.material.id);
            }
            // The existing presenter partitions contiguous output spans by physical material.
            // Never reorder alpha layers or silently replace their requested blend mode.
            if (!resourceContractValid(layer)) {
                return reject("RESOURCE_NOT_EXECUTABLE_" + layer.id);
            }
            int previousStage = SolumVfxSystem.Stage.SPAWN.ordinal();
            boolean stateful = false;
            boolean crossPlaneVolume = false;
            boolean surfaceAligned = false;
            boolean meshVelocityFrame = false;
            boolean velocityAligned = false;
            boolean linkedTube = false;
            int particleClockPolicy = -1;
            boolean sourceClockBurst = false;
            boolean sourceClockRate = false;
            boolean otherContinuous = false;
            String reason = "ANALYTIC_FROM_EVENT_SEED_AGE";
            SolumVfxSystem.Stage[] ordered =
                new SolumVfxSystem.Stage[layer.modules.length + 2];
            ordered[0] = SolumVfxSystem.Stage.SPAWN;
            for (int moduleIndex = 0; moduleIndex < layer.modules.length; moduleIndex++) {
                SolumVfxSystem.Module module = layer.modules[moduleIndex];
                if (module.enabled && module.type == SolumVfxSystem.ModuleType.PARTICLE_STATE_CLOCK) {
                    if (particleClockPolicy != -1
                            || module.value.kind != SolumVfxParameterSource.Kind.CONSTANT
                            || !Float.isFinite(module.value.a)
                            || module.value.a != (int)module.value.a
                            || !SolumVfxParticleClock.analyticPolicy((int)module.value.a))
                        return reject("PARTICLE_CLOCK_POLICY_REQUIRES_FRAME_STATE_" + layer.id);
                    particleClockPolicy = (int)module.value.a;
                }
                sourceClockBurst |= module.enabled
                    && module.type == SolumVfxSystem.ModuleType.INSTANT_BURST;
                sourceClockRate |= module.enabled
                    && module.type == SolumVfxSystem.ModuleType.SPAWN_RATE;
                otherContinuous |= module.enabled
                    && module.type == SolumVfxSystem.ModuleType.CONTINUOUS_EMISSION;
                if(module.enabled && (module.type == SolumVfxSystem.ModuleType.RIBBON_FLOW
                        || module.type == SolumVfxSystem.ModuleType.RIBBON_LENGTH
                        || module.type == SolumVfxSystem.ModuleType.RIBBON_PROFILE
                        || module.type == SolumVfxSystem.ModuleType.RIBBON_VOLUME)
                        && (layer.renderer != SolumVfxSystem.RendererType.RIBBON
                            || layer.spawnShape != SolumVfxSystem.SpawnShape.LINE))
                    return reject("FLOW_TRAIL_REQUIRES_LINE_RIBBON_"+layer.id);
                if (module.enabled && module.type == SolumVfxSystem.ModuleType.LINKED_PARTICLE_TUBE) {
                    if (linkedTube || layer.renderer != SolumVfxSystem.RendererType.RIBBON
                            || layer.spawnShape != SolumVfxSystem.SpawnShape.POINT
                            || layer.budget < 2
                            || module.value.kind != SolumVfxParameterSource.Kind.CONSTANT
                            || module.value.a() != (int)module.value.a()
                            || module.value.a() < 3 || module.value.a() > 8)
                        return reject("LINKED_TUBE_REQUIRES_POINT_RIBBON_FACES_3_TO_8_" + layer.id);
                    linkedTube = true;
                }
                if (module.enabled && module.type == SolumVfxSystem.ModuleType.RIBBON_VOLUME
                        && (module.value.kind != SolumVfxParameterSource.Kind.CONSTANT
                            || module.value.a() < 2.0f || module.value.a() > 3.0f)) {
                    return reject("RIBBON_VOLUME_REQUIRES_CONSTANT_PLANES_2_TO_3_" + layer.id);
                }
                if (module.enabled && module.type == SolumVfxSystem.ModuleType.SPAWN_RATE) {
                    if (module.value.kind != SolumVfxParameterSource.Kind.CONSTANT
                            || module.value.a <= 0.0f || module.value.a > 1000.0f
                            || (layer.lifetime.kind != SolumVfxParameterSource.Kind.CONSTANT
                                && layer.lifetime.kind
                                    != SolumVfxParameterSource.Kind.RANDOM_RANGE)) {
                        return reject("SPAWN_RATE_REQUIRES_BOUNDED_RATE_AND_LIFETIME_" + layer.id);
                    }
                    float maximumLifetime = layer.lifetime.kind
                        == SolumVfxParameterSource.Kind.RANDOM_RANGE
                        ? layer.lifetime.b : layer.lifetime.a;
                    int requiredSlots = (int)Math.ceil(module.value.a * maximumLifetime);
                    if (requiredSlots <= 0 || requiredSlots > layer.budget) {
                        return reject("SPAWN_RATE_CAPACITY_" + layer.id + "_REQUIRED_"
                            + requiredSlots + "_BUDGET_" + layer.budget);
                    }
                }
                if (module.enabled
                        && module.type == SolumVfxSystem.ModuleType.RECEIVER_HEMISPHERE
                        && (layer.spawnShape != SolumVfxSystem.SpawnShape.HEMISPHERE
                            || layer.space != SolumVfxSystem.Space.EVENT
                            || (layer.renderer != SolumVfxSystem.RendererType.SPRITE
                                && layer.renderer != SolumVfxSystem.RendererType.FLIPBOOK))) {
                    return reject("RECEIVER_HEMISPHERE_REQUIRES_EVENT_SPRITES_" + layer.id);
                }
                if (module.enabled && module.type == SolumVfxSystem.ModuleType.MESH_INITIAL_AXIS_SCALE
                        && (layer.renderer != SolumVfxSystem.RendererType.MESH
                            || module.stage != SolumVfxSystem.Stage.INITIALIZE
                            || module.x.kind != SolumVfxParameterSource.Kind.CONSTANT
                            || module.y.kind != SolumVfxParameterSource.Kind.CONSTANT
                            || module.z.kind != SolumVfxParameterSource.Kind.CONSTANT)) {
                    return reject("MESH_INITIAL_AXIS_CONSTANT_BIRTH_REQUIRED_" + layer.id);
                }
                if (module.stage.ordinal() < previousStage) {
                    return reject("MODULE_STAGE_ORDER_" + layer.id + "_" + module.id);
                }
                previousStage = module.stage.ordinal();
                ordered[moduleIndex + 1] = module.stage;
                crossPlaneVolume |= module.enabled
                    && module.type == SolumVfxSystem.ModuleType.CROSS_PLANE_VOLUME;
                surfaceAligned |= module.enabled
                    && module.type == SolumVfxSystem.ModuleType.ALIGN_TO_SURFACE;
                velocityAligned |= module.enabled
                    && module.type == SolumVfxSystem.ModuleType.ALIGN_TO_VELOCITY;
                if (module.enabled
                        && module.type == SolumVfxSystem.ModuleType.MESH_VELOCITY_FRAME) {
                    meshVelocityFrame = true;
                    if (layer.renderer != SolumVfxSystem.RendererType.MESH) {
                        return reject("MESH_VELOCITY_FRAME_REQUIRES_MESH_" + layer.id);
                    }
                    if (module.x.kind != SolumVfxParameterSource.Kind.CONSTANT
                            || module.y.kind != SolumVfxParameterSource.Kind.CONSTANT
                            || module.z.kind != SolumVfxParameterSource.Kind.CONSTANT
                            || module.value.kind != SolumVfxParameterSource.Kind.CONSTANT
                            || module.x.a() * module.x.a() + module.y.a() * module.y.a()
                                + module.z.a() * module.z.a() < 0.0001f
                            || module.value.a() < 0.0f
                            || module.value.a() > (float)(Math.PI * 2.0 + 0.0001)) {
                        return reject("MESH_VELOCITY_FRAME_REQUIRES_CONSTANT_AXIS_" + layer.id);
                    }
                }
                if (module.enabled
                        && module.type == SolumVfxSystem.ModuleType.MESH_INITIAL_ROTATION
                        && layer.renderer != SolumVfxSystem.RendererType.MESH) {
                    return reject("MESH_INITIAL_ROTATION_REQUIRES_MESH_" + layer.id);
                }
                if (module.type == SolumVfxSystem.ModuleType.COLLISION
                        && module.collisionMode != SolumVfxSystem.CollisionMode.NONE) {
                    stateful = true;
                    reason = "COLLISION_FEEDBACK_" + module.collisionResponse.name();
                }
            }
            // The current cross-plane primitive is not receiver-clipped. On a wall or floor,
            // two cards visibly penetrate the surface and form a repeated three-lobe flower.
            // Fail closed until a real depth-clipped volume representation exists.
            if (crossPlaneVolume && surfaceAligned)
                return reject("SURFACE_ALIGNED_CROSS_PLANE_VOLUME_NOT_EXECUTABLE_" + layer.id);
            if (meshVelocityFrame && !velocityAligned)
                return reject("MESH_VELOCITY_FRAME_REQUIRES_VELOCITY_ALIGNMENT_" + layer.id);
            ordered[ordered.length - 1] = SolumVfxSystem.Stage.OUTPUT;
            for (SolumVfxSystem.Module module : layer.modules) {
                if (module.enabled
                        && (module.type == SolumVfxSystem.ModuleType.CONTINUOUS_EMISSION
                            || module.type == SolumVfxSystem.ModuleType.SPAWN_RATE)
                        && (stateful || (layer.renderer != SolumVfxSystem.RendererType.SPRITE
                            && layer.renderer != SolumVfxSystem.RendererType.FLIPBOOK
                            && layer.renderer != SolumVfxSystem.RendererType.BEAM_LINE
                            && layer.renderer != SolumVfxSystem.RendererType.MESH
                            && layer.renderer != SolumVfxSystem.RendererType.LIGHT
                            && !(layer.renderer == SolumVfxSystem.RendererType.RIBBON
                                && linkedTube))))
                    return reject("CONTINUOUS_REQUIRES_ANALYTIC_RENDERER_" + layer.id);
            }
            if (linkedTube && !hasSpawnRate(layer))
                return reject("LINKED_TUBE_REQUIRES_SPAWN_RATE_" + layer.id);
            if(layer.birthProgram!=null) {
                if(layer.birthProgram.updateProgram)return reject("SOURCE_UPDATE_USED_AS_SPAWN_"+layer.id);
                // Typed source Spawn transport is not a source Update executor.
                // Until the original current-step solver is bound, accepting
                // these outputs would silently render stationary/wrong particles.
                if(layer.updateProgram==null && (layer.birthProgram.has(SolumVfxBirthProgram.Field.VELOCITY)
                        || layer.birthProgram.has(SolumVfxBirthProgram.Field.ROTATIONAL_VELOCITY)))
                    return reject("SOURCE_UPDATE_EXECUTOR_REQUIRED_"+layer.id);
                if(layer.updateProgram!=null) {
                    if(!layer.updateProgram.updateProgram || !layer.updateProgram.has(SolumVfxBirthProgram.Field.ALIVE)
                            || !layer.updateProgram.has(SolumVfxBirthProgram.Field.AGE)
                            || !layer.updateProgram.has(SolumVfxBirthProgram.Field.NORMALIZED_AGE))
                        return reject("SOURCE_UPDATE_LIFECYCLE_OUTPUT_REQUIRED_"+layer.id);
                    // One owner of particle truth. Old analytic modules must
                    // not execute again on top of the original source stage.
                    for(SolumVfxSystem.Module module:layer.modules)if(module.enabled) {
                        switch(module.type) {
                            case PARTICLE_STATE_CLOCK: case CONTINUOUS_EMISSION: case SPAWN_RATE:
                            case INSTANT_BURST: break;
                            default:return reject("SOURCE_UPDATE_LEGACY_MODULE_DUPLICATE_"+layer.id+"_"+module.type);
                        }
                    }
                }
                boolean birthMesh=layer.renderer==SolumVfxSystem.RendererType.MESH;
                boolean birthSprite=layer.renderer==SolumVfxSystem.RendererType.SPRITE;
                // Explicit trusted native sprite projection owns quad size and
                // facing. Legacy Java sprites still require SPRITE_SIZE.
                // Artifact/current-view/topology admission remains mandatory
                // below;compiler presence alone grants no GPU execution.
                boolean nativeSprite=birthSprite&&sourceGpuCompiler!=null&&layer.birthProgram.gpu;
                boolean birthRibbon=layer.renderer==SolumVfxSystem.RendererType.RIBBON && linkedTube;
                if(!(birthMesh || birthSprite || birthRibbon) || particleClockPolicy==-1
                        || stateful || layer.spawnShape!=SolumVfxSystem.SpawnShape.POINT
                        || !nativeSprite&&!layer.birthProgram.has(birthMesh?SolumVfxBirthProgram.Field.SCALE
                            :birthSprite?SolumVfxBirthProgram.Field.SPRITE_SIZE
                            :SolumVfxBirthProgram.Field.RIBBON_WIDTH)
                        || (layer.birthProgram.localSpace ? layer.space!=SolumVfxSystem.Space.ENTITY
                            : layer.space!=SolumVfxSystem.Space.WORLD))
                    return reject("BIRTH_CONSUMER_REQUIRES_POINT_SOURCE_CLOCK_"+layer.id);
                for(SolumVfxSystem.Module module:layer.modules)
                    if(module.enabled && (module.type==SolumVfxSystem.ModuleType.MESH_INITIAL_AXIS_SCALE
                            || module.type==SolumVfxSystem.ModuleType.POSITION_OFFSET
                            || module.type==SolumVfxSystem.ModuleType.SPRITE_SIZE_RANGE
                            || module.type==SolumVfxSystem.ModuleType.SPRITE_SIZE_RECT_RANGE))
                        return reject("BIRTH_INITIAL_OUTPUT_DUPLICATE_"+layer.id);
                reason=layer.updateProgram==null?"SOURCE_BIRTH_BODY_EXPLICIT_CONTEXT_NOT_FULL_SPAWN_PARITY"
                    :"SOURCE_SPAWN_UPDATE_BODIES_CURRENT_DISPATCH_REQUIRED_NOT_UE_PARITY";
            }
            if (particleClockPolicy != -1) {
                if (stateful || (!sourceClockBurst && !sourceClockRate) || otherContinuous
                        || (layer.lifetime.kind != SolumVfxParameterSource.Kind.CONSTANT
                            && layer.lifetime.kind != SolumVfxParameterSource.Kind.RANDOM_RANGE))
                    return reject("PARTICLE_CLOCK_EMISSION_OR_SOLVER_UNVERIFIED_" + layer.id);
                if (sourceClockRate && (particleClockPolicy & SolumVfxParticleClock.KILL) == 0)
                    return reject("INFINITE_RATE_REQUIRES_NONRECYCLING_CAPACITY_" + layer.id);
                if ((particleClockPolicy & SolumVfxParticleClock.KILL) == 0
                        && layer.events.length != 0)
                    return reject("INFINITE_CLOCK_EVENT_LIFETIME_UNVERIFIED_" + layer.id);
                for (SolumVfxSystem.Module module : layer.modules) {
                    if (module.enabled && module.type == SolumVfxSystem.ModuleType.EMISSION_PHASE
                            && (module.value.kind != SolumVfxParameterSource.Kind.CONSTANT
                                || module.value.a != 0.0f))
                        return reject("PARTICLE_CLOCK_PHASED_BIRTH_UNVERIFIED_" + layer.id);
                }
            }
            if (stateful) {
                for (SolumVfxSystem.Module module : layer.modules) {
                    if (module.enabled && module.type == SolumVfxSystem.ModuleType.COHERENT_ADVECTION)
                        return reject("COHERENT_ADVECTION_STATEFUL_NOT_EXECUTABLE_" + layer.id);
                }
            }
            layerPlans[layerIndex] = new SolumVfxExecutionPlan.LayerPlan(
                layer.id, layerIndex,
                stateful ? SolumVfxExecutionPlan.Mode.STATEFUL
                    : SolumVfxExecutionPlan.Mode.STATELESS_ANALYTIC,
                reason, ordered, particleClockPolicy);
        }
        if (recipe.sourceIdentity != null) {
            // Imported effects have no designer preset travel/duration. All
            // source layers must use a verified clock, not the demo age loop.
            for (int i=0;i<layerPlans.length;i++) {
                if(!recipe.system.layers[i].enabled) continue;
                if(recipe.recordedStateSha256==null && recipe.system.layers[i].birthProgram==null)
                    return reject("SOURCE_LAYER_INITIALIZE_REQUIRED_"+layerPlans[i].layerId);
                if (recipe.recordedStateSha256==null && layerPlans[i].particleClockPolicy == -1)
                    return reject("SOURCE_LAYER_CLOCK_REQUIRED_"+layerPlans[i].layerId);
            }
        } else {
            if (!(recipe.intensity >= 0.20f && recipe.intensity <= 2.50f)) {
                return reject("INTENSITY_OUT_OF_RANGE");
            }
            if (!(recipe.size >= 0.35f && recipe.size <= 2.50f)) {
                return reject("SIZE_OUT_OF_RANGE");
            }
            if (!(recipe.speed >= 2.0f && recipe.speed <= 18.0f)) {
                return reject("SPEED_OUT_OF_RANGE");
            }
            // Native authored phases have their own explicit seconds contract;
            // demo archetype limits must not truncate a new programme.
            if (!(recipe.durationSeconds >= (recipe.constructionProgram==null?0.7f:0.01f)
                    && recipe.durationSeconds <= (recipe.constructionProgram==null?4.0f:30.0f))) {
                return reject("DURATION_OUT_OF_RANGE");
            }
            if (!(recipe.ribbonWidth >= 0.04f && recipe.ribbonWidth <= 0.65f)) {
                return reject("RIBBON_WIDTH_OUT_OF_RANGE");
            }
            if (recipe.sparkBudget < 8 || recipe.sparkBudget > 64) {
                return reject("SPARK_BUDGET_OUT_OF_RANGE");
            }
            if (!(recipe.lightIntensity >= 0.0f && recipe.lightIntensity <= 4000.0f)) {
                return reject("LIGHT_INTENSITY_OUT_OF_RANGE");
            }
        }
        int maximumQuads = recipe.system.maximumQuads();
        if (maximumQuads <= 0 || maximumQuads > MAX_OUTPUT_QUADS) {
            return reject("SYSTEM_QUAD_BUDGET_" + maximumQuads);
        }
        SolumVfxStageProgramme.Admitted[] stages=new SolumVfxStageProgramme.Admitted[recipe.system.layers.length];
        SolumVfxStageMeshInput[] stageInputs=new SolumVfxStageMeshInput[stages.length];
        SolumVfxSourceGpuProgramme.Admitted[] sourceGpu=new SolumVfxSourceGpuProgramme.Admitted[stages.length];
        if(recipe.constructionProgram!=null&&recipe.constructionProgram.hasStageProgrammes()) {
            try {
                for(int i=0;i<stages.length;i++) {
                    int index=recipe.constructionProgram.indexOf(recipe.system.layers[i].id);
                    SolumVfxStageProgramme p=recipe.constructionProgram.stageProgramme(index);
                    if(p==null)continue;
                    SolumVfxResourceCatalog.Resource mesh=recipe.constructionProgram.stageBaseMesh(index,recipe.system.layers[i].meshResourceId);
                    stages[i]=p.admit(stageCompiler);
                    if(mesh.projectFile==null)throw new IllegalArgumentException("STAGE_VERIFIED_PROJECT_MESH_REQUIRED");
                    stageInputs[i]=SolumVfxStageMeshInput.prepare(stages[i],SolumVfxIndexedMesh.decode(
                        SolumVfxProjectResources.readVerified(mesh),mesh.vertexCount,mesh.indexCount));
                    if(p.hasParticleInput()) {
                        sourceGpu[i]=SolumVfxSourceGpuProgramme.admit(recipe.system.layers[i],sourceGpuCompiler);
                        sourceGpu[i].requireMesh(stageInputs[i]);
                    }
                }
            }catch(IllegalArgumentException failure){return reject(failure.getMessage());}
            catch(java.io.IOException failure){return reject("STAGE_BASE_RESOURCE_READ_REJECTED");}
        }
        if(sourceGpuCompiler!=null) {
            try {for(int i=0;i<stages.length;i++) {
                SolumVfxSystem.Layer layer=recipe.system.layers[i];
                if(layer.birthProgram==null||!layer.birthProgram.gpu)continue;
                if(recipe.constructionProgram!=null)throw new IllegalArgumentException("SOURCE_GPU_CONSTRUCTION_TIMELINE_CONFLICT");
                for(int j=0;j<i;j++)if(sourceGpu[j]!=null
                    &&layer.birthProgram.sourceIdentity.equals(recipe.system.layers[j].birthProgram.sourceIdentity))
                    throw new IllegalArgumentException("SOURCE_GPU_MULTI_RENDERER_PRODUCER_SHARING_REQUIRED");
                sourceGpu[i]=SolumVfxSourceGpuProgramme.admit(layer,sourceGpuCompiler);
                stageInputs[i]=sourceGpu[i].prepareMesh(stageCompiler);stages[i]=stageInputs[i].admitted;
            }}catch(IllegalArgumentException failure){return reject(failure.getMessage());}
            catch(java.io.IOException failure){return reject("SOURCE_GPU_VERIFIED_RESOURCE_READ_REJECTED");}
        }
        return new Result(new SolumVfxCompiledRecipe(
            recipe, recipe.revision, maximumQuads, CAPABILITY_ID,
            new SolumVfxExecutionPlan(layerPlans),stages,stageInputs,sourceGpu), "ACCEPTED");
    }

    private static boolean hasSpawnRate(SolumVfxSystem.Layer layer) {
        for (SolumVfxSystem.Module module : layer.modules)
            if (module.enabled && module.type == SolumVfxSystem.ModuleType.SPAWN_RATE)
                return true;
        return false;
    }

    private static boolean resourceContractValid(SolumVfxSystem.Layer layer) {
        SolumVfxResourceCatalog.Resource authored=SolumVfxResourceCatalog.authoredMaterial(layer.material);
        if(authored!=null) {
            try {
                SolumVfxMaterialProgram binding=SolumVfxMaterialProgram.decode(SolumVfxProjectResources.readVerified(authored));
                if(binding.dynamic0 && layer.renderer==SolumVfxSystem.RendererType.MESH) {
                    SolumVfxResourceCatalog.Resource mesh=SolumVfxResourceCatalog.find(layer.meshResourceId);
                    if(mesh==null || mesh.vertexCount<3 || mesh.indexCount<3)return false;
                }
                return binding.supportsRenderer(layer.renderer);
            } catch(java.io.IOException|IllegalArgumentException failure) {return false;}
        }
        // Source kernels and deferred decals own separate material contracts. Do not
        // admit an authoring control that their shaders cannot execute.
        if (layer.material.features.emissionMode == SolumVfxSystem.EmissionRampMode.DENSITY_RGB
                && (layer.renderer == SolumVfxSystem.RendererType.DECAL_HOOK
                    || SolumVfxResourceCatalog.preparedSourceMaterial(layer.material)!=null)) return false;
        if(SolumVfxResourceCatalog.preparedSourceMaterial(layer.material)!=null) {
            // Source kernels own their sampler graph, not a synthetic atlas/mask pair.
            // Exact sampler and compiled-program checks occur at provider admission.
            return "none".equals(layer.maskResourceId) && "none".equals(layer.material.erosionMaskId)
                && "none".equals(layer.material.features.opacityId)
                && "none".equals(layer.material.features.emissiveId)
                && "none".equals(layer.material.features.alphaRemapId)
                && "none".equals(layer.material.features.normalId)
                && "none".equals(layer.material.features.flowId)
                && featureSlotValid(layer.material.features.opacityId,layer.material.features.opacityStrength,true,false)
                && featureSlotValid(layer.material.features.emissiveId,layer.material.features.emissiveStrength,false,false)
                && featureSlotValid(layer.material.features.alphaRemapId,layer.material.features.alphaRemapStrength,true,false)
                && featureSlotValid(layer.material.features.normalId,layer.material.features.normalStrength,false,true)
                && featureSlotValid(layer.material.features.flowId,layer.material.features.flowStrength,false,true)
                && (layer.renderer!=SolumVfxSystem.RendererType.MESH
                    || SolumVfxResourceCatalog.executable(layer.meshResourceId,SolumVfxResourceCatalog.Type.MESH));
        }
        if (layer.material.blendMode == SolumVfxSystem.BlendMode.MASKED
                || layer.material.blendMode == SolumVfxSystem.BlendMode.OPAQUE) return false;
        if (!"none".equals(layer.material.erosionMaskId)) {
            SolumVfxResourceCatalog.Resource mask = SolumVfxResourceCatalog.find(layer.material.erosionMaskId);
            if (mask == null || mask.type != SolumVfxResourceCatalog.Type.MASK
                    || !mask.executable || mask.width <= 0 || mask.height <= 0
                    || mask.colorSpace != SolumVfxResourceCatalog.ColorSpace.LINEAR_DATA
                    || mask.sha256.length() != 64 || mask.byteLength <= 0) return false;
            if (layer.renderer == SolumVfxSystem.RendererType.DECAL_HOOK) return false;
        }
        if (!SolumVfxResourceCatalog.executable(
                layer.material.textureId, SolumVfxResourceCatalog.Type.TEXTURE)) return false;
        SolumVfxResourceCatalog.Resource atlas = SolumVfxResourceCatalog.texture(layer.material.textureId);
        if (atlas == null || atlas.width < layer.material.flipbookColumns
                || atlas.height < layer.material.flipbookRows) return false;
        // Atlas cells are normalized UV rectangles, not integer texel crops.
        // Valid authored grids such as2048x2048/5x5 have fractional texel edges.
        // The existing presenter/shaders already divide by float columns/rows;
        // retain the minimum one texel per cell, not an unrelated divisibility gate.
        if (!SolumVfxResourceCatalog.executable(
                layer.maskResourceId, SolumVfxResourceCatalog.Type.MASK)) return false;
        if (!SolumVfxResourceCatalog.maskMatchesTexture(
                layer.maskResourceId, layer.material.textureId)) return false;
        SolumVfxSystem.MaterialFeatureSet features = layer.material.features;
        if (!featureSlotValid(features.opacityId, features.opacityStrength, true, false)
                || !featureSlotValid(features.emissiveId, features.emissiveStrength, false, false)
                || !featureSlotValid(features.alphaRemapId, features.alphaRemapStrength, true, false)
                || !featureSlotValid(features.normalId, features.normalStrength, false, true)
                || !featureSlotValid(features.flowId, features.flowStrength, false, true)) {
            return false;
        }
        // Tangent-space normals cannot affect an unlit Filament material. Reject the recipe
        // instead of accepting a decorative field that the physical output ignores.
        if (!"none".equals(features.normalId)
                && layer.renderer != SolumVfxSystem.RendererType.DECAL_HOOK
                && layer.material.lightingMode != SolumVfxSystem.LightingMode.SCENE_LIT) {
            return false;
        }
        if (layer.renderer == SolumVfxSystem.RendererType.MESH
                && !SolumVfxResourceCatalog.executable(
                    layer.meshResourceId, SolumVfxResourceCatalog.Type.MESH)) return false;
        if (layer.renderer == SolumVfxSystem.RendererType.RIBBON
                && !"none".equals(layer.meshResourceId)
                && !SolumVfxResourceCatalog.executable(
                    layer.meshResourceId, SolumVfxResourceCatalog.Type.RIBBON)) return false;
        return true;
    }

    private static boolean featureSlotValid(
            String resourceId, float strength, boolean opacitySemantic, boolean linearData) {
        boolean disabled = "none".equals(resourceId);
        if (disabled) return strength == 0.0f;
        if (!(strength > 0.0f)) return false;
        SolumVfxResourceCatalog.Resource resource = SolumVfxResourceCatalog.find(resourceId);
        if (resource == null || !resource.executable || !resource.isTexturePayload()
                || resource.width <= 0 || resource.height <= 0 || resource.byteLength <= 0
                || resource.sha256.length() != 64) return false;
        if (linearData && resource.colorSpace != SolumVfxResourceCatalog.ColorSpace.LINEAR_DATA)
            return false;
        if (opacitySemantic
                && resource.alphaSemantic != SolumVfxResourceCatalog.AlphaSemantic.DATA_MASK
                && resource.alphaSemantic != SolumVfxResourceCatalog.AlphaSemantic.STRAIGHT_OPACITY
                && resource.alphaSemantic != SolumVfxResourceCatalog.AlphaSemantic.RED_OPACITY)
            return false;
        return true;
    }

    private static Result reject(String reason) {
        return new Result(null, "FAIL_CLOSED_" + reason);
    }
}
