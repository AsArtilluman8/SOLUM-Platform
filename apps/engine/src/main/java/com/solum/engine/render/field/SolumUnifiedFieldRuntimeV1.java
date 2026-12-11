package com.solum.engine.render.field;

import com.google.android.filament.Box;
import com.google.android.filament.Camera;
import com.google.android.filament.CardinalManager;
import com.google.android.filament.Engine;
import com.google.android.filament.Material;
import com.google.android.filament.MaterialInstance;
import com.google.android.filament.RenderableManager;
import com.google.android.filament.Scene;
import com.google.android.filament.TransformManager;
import com.google.android.filament.gltfio.Animator;
import com.google.android.filament.gltfio.FilamentAsset;
import com.google.android.filament.gltfio.FilamentInstance;
import com.solum.engine.environment.p63.SolumLandscapeHeightfield;
import com.solum.engine.runtime.renderexperiments.SolumSensusConductor;
import static com.solum.engine.render.field.SolumUnifiedTypedWorkV1.*;

import org.json.JSONArray;
import org.json.JSONObject;

import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import java.util.ArrayList;
import java.util.Collections;
import java.util.HashMap;
import java.util.HashSet;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Set;
import java.util.concurrent.atomic.AtomicLong;

/**
 * One Field/Sensus/Tessera execution owner over canonical WorkUnits.
 *
 * <p>It never decides from asset names. Separately-created glTF instances are joined once by
 * {@link SolumFieldStructuralMappingV1}; ambiguous rows remain local SOURCE. A candidate may be
 * published as Field only when its compiled material owner satisfies the R25 MID_HQ ABI and the
 * exact primitive-slot binding is readable. Cardinal remains the actual pre-command
 * representation/SKIP executor.</p>
 */
public final class SolumUnifiedFieldRuntimeV1 {
    public static final String SCHEMA = "solum.unified_field_runtime/v1";
    private static final AtomicLong NEXT_LIFECYCLE_GENERATION = new AtomicLong(1L);
    private static final int FIELD_CARDINAL_SLOT = CardinalManager.REPRESENTATION_MID_HQ;
    private static final int FIELD_MATERIAL_SLOT = CardinalManager.MATERIAL_MID_HQ;
    // Some preserved app worktrees can be paired with an older, still valid SOURCE AAR. Keep
    // that combination buildable and fail the optional consumer-scoped Field path closed at
    // runtime rather than creating a compile-time dependency on an absent fork extension.
    private static final int MAIN_CONSUMER_SCOPED_FLAG =
        resolveOptionalCardinalInt("FLAG_MAIN_CONSUMER_SCOPED");

    public enum Mode {
        SOURCE(false, false, false),
        FIELD(true, false, false),
        FIELD_SENSUS(true, true, false),
        FIELD_SENSUS_TESSERA(true, true, true);

        public final boolean field;
        public final boolean sensus;
        public final boolean tessera;

        Mode(boolean field, boolean sensus, boolean tessera) {
            this.field = field;
            this.sensus = sensus;
            this.tessera = tessera;
        }
    }

    public static final class Snapshot {
        public final String json;
        Snapshot(String json) { this.json = json; }
        public String toJson() { return json; }
    }

    private static int resolveOptionalCardinalInt(String name) {
        try { return CardinalManager.class.getField(name).getInt(null); }
        catch (Throwable unavailable) { return 0; }
    }

    private boolean cardinalMainConsumerExtensionAvailable() {
        if (MAIN_CONSUMER_SCOPED_FLAG == 0) return false;
        try {
            Object value = CardinalManager.class.getMethod(
                "getConsumerReadback").invoke(cardinal);
            return value instanceof long[] && ((long[])value).length > 0
                && ((long[])value)[0] == 1L;
        } catch (Throwable unavailable) {
            return false;
        }
    }

    /** A structurally validated binding inside separately-created shared glTF instances. */
    private static final class EntityBinding {
        final int ordinal;
        final int sourceEntity;
        final int fieldEntity;
        final int fallbackEntity;
        final float[] lastSourceLocalTransform = new float[16];
        boolean sourceLocalTransformKnown;

        EntityBinding(int ordinal, int sourceEntity, int fieldEntity, int fallbackEntity) {
            this.ordinal = ordinal;
            this.sourceEntity = sourceEntity;
            this.fieldEntity = fieldEntity;
            this.fallbackEntity = fallbackEntity;
        }
    }

    private final Engine engine;
    private final Scene scene;
    private final CardinalManager cardinal;
    private final SolumSensusConductor conductor;
    private DecisionGeneration submittedDecision;
    private long cameraRevision;
    private Camera decisionCamera;
    private final double[] lastViewProjection = new double[16];
    private long unifiedNativePublishes, unifiedPresentedMatches;
    private final FilamentAsset asset;
    private final FilamentInstance sourceInstance;
    private final FilamentInstance fieldInstance;
    private final FilamentInstance fallbackInstance;
    private final int[] sourceEntities;
    private final int[] fieldEntities;
    private final int[] fallbackEntities;
    private final int[] mappedFieldEntitiesBySourceOrdinal;
    private final int[] mappedFallbackEntitiesBySourceOrdinal;
    private final float[] transformScratch = new float[16];
    private final float[] worldTransformScratch = new float[16];
    private final float[] comparisonTransformScratch = new float[16];
    private final List<SolumCanonicalWorkUnitV1> workUnits = new ArrayList<>();
    private final List<EntityBinding> entityBindings = new ArrayList<>();
    private final List<Integer> sourceRenderables = new ArrayList<>();
    private final List<Integer> fieldRenderables = new ArrayList<>();
    private final List<Integer> fallbackRenderables = new ArrayList<>();
    private final Set<Integer> visiblyEnabledEntities = new HashSet<>();
    private final double[] view = new double[16];
    private final double[] projection = new double[16];
    private final double[] viewProjection = new double[16];
    private final long lifecycleGeneration = NEXT_LIFECYCLE_GENERATION.getAndIncrement();

    private Mode requestedMode = Mode.SOURCE;
    private Mode actualMode = Mode.SOURCE;
    private String status = "CREATED";
    private String fallbackReason = "none";
    private long generation = lifecycleGeneration << 16;
    private long worldLifecycleGeneration = 1L;
    private long decisionRevision = 1L;
    private boolean prepared;
    private boolean residentsPublished;
    private boolean candidateSceneCommitted;
    private boolean positionalMappingValidated;
    private String positionalMappingReason = "NOT_VALIDATED";
    private long activationRequested;
    private long activationPrepared;
    private long activationValidated;
    private long activationCommitted;
    private long activationRejected;
    private long sourceHiddenBeforeCandidateReady;
    private long invalidMappingFallbacks;
    private long staleGenerationFallbacks;
    private long declaredFieldPrimitives;
    private long boundFieldPrimitives;
    private long declaredFieldWorkUnits;
    private long boundFieldWorkUnits;
    private long fieldMaterialBindingsAttempted;
    private long fieldMaterialBindingsSucceeded;
    private long fieldMaterialBindingsFailed;
    private long sourceFallbackBindings;
    private long wholeFieldActivationRejected;
    private String fieldMaterialBindingStatus = "NOT_PREPARED";
    private String lastActivationStage = "CREATED";
    private ByteBuffer decisionPayload;
    private long considered;
    private long needed;
    private long notNeeded;
    private long uncertain;
    private long representationSource;
    private long representationField;
    private long representationNone;
    private long duplicateExecutions;
    private long commandsRemoved;
    private long primitivesRemoved;
    private long primitivesConsidered;
    private long primitivesExecuted;
    private long outsideFrustum;
    private long occludedInsideFrustum;
    private long occlusionUncertain;
    private long occludedCommands;
    private long occludedPrimitives;
    private long occludedProjectedCoverageCells;
    private long occlusionPrepareNanosLast;
    private long occlusionClassifyNanosLast;
    private long occlusionClassificationsLast;
    private long occlusionFramesTotal;
    private long occlusionDepthAvailableFramesTotal;
    private long occlusionPrepareNanosTotal;
    private long occlusionClassifyNanosTotal;
    private long occlusionClassificationsTotal;
    private long outsideFrustumTotal;
    private long occludedInsideFrustumTotal;
    private long occlusionUncertainTotal;
    private long occludedCommandsTotal;
    private long occludedPrimitivesTotal;
    private long occludedProjectedCoverageCellsTotal;
    private long selectorNanos;
    private long selectorRequests;
    private long selectorCalls;
    private long selectorSkippedUnchanged;
    private long workUnitsVisitedTotal;
    private long transformSyncNanos;
    private long transformSyncRequests;
    private long transformSyncCalls;
    private long transformSyncSkippedUnchanged;
    private long transformSyncWrites;
    private long cloneTransformSyncNanos;
    private long boundsSyncNanos;
    private long sensusEvaluationNanos;
    private long fieldEvaluationNanos;
    private long tesseraEvaluationNanos;
    private long decisionPayloadBuildNanos;
    private long nativeDecisionPublishNanos;
    private long logicalDecisionChanges;
    private long redundantDecisionPublications;
    private long lastLogicalDecisionFingerprint = Long.MIN_VALUE;
    private long lastEvaluatedInputFingerprint = Long.MIN_VALUE;
    private long lastObservedPresentedDecisionGeneration;
    private final Map<Long, Long> lastWorldTransformFingerprints = new HashMap<>();
    private boolean diagnosticFieldCanary;
    private boolean diagnosticExactCloneCanary;
    private long diagnosticFieldCanaryStableId;
    private int diagnosticFieldCanaryEntity;
    private double diagnosticFieldCanaryProjectedCoverage;
    private final Set<Long> diagnosticFieldCostUnits = new HashSet<>();
    private int diagnosticFieldPoolCompatible;
    private long diagnosticFieldPoolSourcePrimitives;
    private long diagnosticFieldPoolFieldPrimitives;
    private long boneUpdateCalls;
    private long tesseraObserveCalls;
    private long tesseraAdmitted;
    private long tesseraReuse;
    private long tesseraCurrent;
    private long tesseraInvalidations;
    private long staleRejected;
    private long tesseraWorldStableAdmitted;
    private long tesseraWorldStableReuse;
    private long tesseraWorldStableCurrent;
    private long tesseraDynamicDeltaCurrent;
    private long tesseraCurrentViewFrames;
    private long tesseraStructureReusedCommands;
    private long tesseraStructureAvoidedPrimitives;
    private long tesseraStructureBaselineCommands;
    private boolean tesseraStructureActual;
    private String tesseraLastReason = "not_observed";
    private final Map<String, Long> tesseraReasonHistogram = new LinkedHashMap<>();
    private SolumTerrainOcclusionDepthV1 terrainOcclusion;

    public SolumUnifiedFieldRuntimeV1(
            Engine engine,
            Scene scene,
            FilamentAsset asset,
            FilamentInstance fieldInstance,
            FilamentInstance fallbackInstance,
            int[] mappedFieldEntitiesBySourceOrdinal,
            int[] mappedFallbackEntitiesBySourceOrdinal,
            SolumSensusConductor conductor) {
        if (engine == null || scene == null || asset == null
                || asset.getInstance() == null || fieldInstance == null
                || fallbackInstance == null || conductor == null) {
            throw new IllegalArgumentException("unified_field_owner_missing");
        }
        this.engine = engine;
        this.scene = scene;
        this.asset = asset;
        this.sourceInstance = asset.getInstance();
        this.fieldInstance = fieldInstance;
        this.fallbackInstance = fallbackInstance;
        this.sourceEntities = sourceInstance.getEntities();
        this.fieldEntities = fieldInstance.getEntities();
        this.fallbackEntities = fallbackInstance.getEntities();
        this.mappedFieldEntitiesBySourceOrdinal = mappedFieldEntitiesBySourceOrdinal == null
            ? new int[0] : mappedFieldEntitiesBySourceOrdinal.clone();
        this.mappedFallbackEntitiesBySourceOrdinal =
            mappedFallbackEntitiesBySourceOrdinal == null
                ? new int[0] : mappedFallbackEntitiesBySourceOrdinal.clone();
        this.cardinal = engine.getCardinalManager();
        this.conductor = conductor;
    }

    public void prepare(JSONObject capabilityManifest,
            List<SolumCanonicalWorkUnitV1> vegetationUnits) {
        if (prepared) return;
        if (capabilityManifest == null) {
            throw new IllegalArgumentException("field_capability_manifest_missing");
        }
        RenderableManager rm = engine.getRenderableManager();
        setInstanceRenderablesVisible(fieldInstance, false, fieldRenderables);
        setInstanceRenderablesVisible(fallbackInstance, false, fallbackRenderables);
        collectRenderables(sourceInstance, sourceRenderables);
        positionalMappingValidated = validateSharedInstanceContract();
        if (!positionalMappingValidated) {
            invalidMappingFallbacks++;
            status = "SOURCE_FALLBACK_" + positionalMappingReason;
        }

        Map<Integer, List<JSONObject>> rows = new LinkedHashMap<>();
        JSONArray entries = capabilityManifest.optJSONArray("entries");
        if (entries == null) entries = new JSONArray();
        for (int index = 0; index < entries.length(); index++) {
            JSONObject row = entries.optJSONObject(index);
            if (row == null) continue;
            int renderableOrdinal = row.optInt("renderableOrdinal", -1);
            if (renderableOrdinal < 0) continue;
            List<JSONObject> group = rows.get(renderableOrdinal);
            if (group == null) {
                group = new ArrayList<>();
                rows.put(renderableOrdinal, group);
            }
            group.add(row);
        }

        int ordinal = 0;
        int renderableOrdinal = 0;
        int entityCount = sourceEntities.length;
        for (int entityIndex = 0; entityIndex < entityCount; entityIndex++) {
            int sourceEntity = sourceEntities[entityIndex];
            int sourceRi = rm.getInstance(sourceEntity);
            if (sourceRi == 0) continue;
            int fieldEntity = positionalMappingValidated
                    && entityIndex < mappedFieldEntitiesBySourceOrdinal.length
                ? mappedFieldEntitiesBySourceOrdinal[entityIndex] : 0;
            int fallbackEntity = positionalMappingValidated
                    && entityIndex < mappedFallbackEntitiesBySourceOrdinal.length
                ? mappedFallbackEntitiesBySourceOrdinal[entityIndex] : 0;
            List<JSONObject> capabilityRows = rows.get(renderableOrdinal++);
            int fieldRi = rm.getInstance(fieldEntity);
            int fallbackRi = rm.getInstance(fallbackEntity);
            int primitiveCount = rm.getPrimitiveCount(sourceRi);
            if (capabilityRows == null || fieldRi == 0 || fallbackRi == 0) {
                sourceFallbackBindings += primitiveCount;
                workUnits.add(new SolumCanonicalWorkUnitV1(
                    stableId(3, ordinal++), SolumCanonicalWorkUnitV1.Domain.SOURCE_ONLY,
                    sourceEntity, 0, primitiveCount, 0, true, false,
                    "UNSUPPORTED_LOCAL_SOURCE",
                    capabilityRows == null
                        ? "CAPABILITY_POSITIONAL_JOIN_MISSING"
                        : "SHARED_INSTANCE_STRUCTURAL_JOIN_MISSING",
                    lifecycleGeneration,
                    currentWorldBounds(sourceEntity, sourceRi)));
                status = "SOURCE_FALLBACK_POSITIONAL_JOIN_INCOMPLETE";
                continue;
            }
            boolean[] eligible = new boolean[primitiveCount];
            boolean skinned = false;
            int eligibleCount = 0;
            for (JSONObject row : capabilityRows) {
                int primitive = row.optInt("primitiveIndex", -1);
                if (primitive < 0 || primitive >= primitiveCount) continue;
                boolean declaredEligible = row.optBoolean("effective", false);
                if (declaredEligible) {
                    fieldMaterialBindingsAttempted++;
                    eligible[primitive] = isAcceptedFieldMaterialAt(rm, fieldRi, primitive);
                    if (eligible[primitive]) {
                        fieldMaterialBindingsSucceeded++;
                        eligibleCount++;
                    } else {
                        fieldMaterialBindingsFailed++;
                        sourceFallbackBindings++;
                    }
                } else {
                    sourceFallbackBindings++;
                }
                skinned |= row.optBoolean("skinnedOrJointWeighted", false);
            }
            if (eligibleCount > 0 && eligibleCount < primitiveCount) {
                // The 96-byte native record selects entities, not primitive subsets. The old
                // full SOURCE + partial fallback clone would duplicate Main/Shadow primitives
                // as soon as the cost chooser preferred SOURCE. Keep the whole object SOURCE
                // until both consumer representations have independently addressable subsets.
                workUnits.add(new SolumCanonicalWorkUnitV1(stableId(3,ordinal++),
                    SolumCanonicalWorkUnitV1.Domain.SOURCE_ONLY,sourceEntity,0,
                    primitiveCount,0,skinned,false,"UNSUPPORTED_LOCAL_SOURCE",
                    "MIXED_PRIMITIVE_CONSUMER_PARTITION_UNAVAILABLE",lifecycleGeneration,
                    currentWorldBounds(sourceEntity,sourceRi)));
                continue;
            }
            for (int primitive = 0; primitive < primitiveCount; primitive++) {
                if (eligible[primitive]) rm.clearMaterialInstanceAt(fallbackRi, primitive);
                else rm.clearMaterialInstanceAt(fieldRi, primitive);
            }
            Box bounds = currentWorldBounds(sourceEntity, sourceRi);
            boolean mixed = eligibleCount > 0 && eligibleCount < primitiveCount;
            if (eligibleCount > 0) {
                SolumCanonicalWorkUnitV1.Domain domain = mixed
                    ? SolumCanonicalWorkUnitV1.Domain.MIXED_PRIMITIVE_FIELD
                    : skinned
                        ? SolumCanonicalWorkUnitV1.Domain.SKINNED_DEFORMED
                        : SolumCanonicalWorkUnitV1.Domain.STATIC_OPAQUE;
                workUnits.add(new SolumCanonicalWorkUnitV1(
                    stableId(2, ordinal++), domain, sourceEntity, fieldEntity,
                    eligibleCount, eligibleCount, skinned, mixed,
                    "OPAQUE_OR_MASKED", "EXACT_SHARED_GLTF_INSTANCE_V1",
                    lifecycleGeneration, bounds));
                declaredFieldWorkUnits++;
                boundFieldWorkUnits++;
                declaredFieldPrimitives += eligibleCount;
                boundFieldPrimitives += eligibleCount;
                setRenderableVisible(fieldEntity, true);
            }
            if (eligibleCount < primitiveCount) {
                int localSource = mixed ? fallbackEntity : sourceEntity;
                workUnits.add(new SolumCanonicalWorkUnitV1(
                    stableId(3, ordinal++), mixed
                        ? SolumCanonicalWorkUnitV1.Domain.MIXED_PRIMITIVE_SOURCE
                        : SolumCanonicalWorkUnitV1.Domain.SOURCE_ONLY,
                    localSource, 0, primitiveCount - eligibleCount, 0,
                    skinned, mixed, "UNSUPPORTED_LOCAL_SOURCE",
                    mixed ? "PRIMITIVE_LOCAL_SOURCE_FALLBACK"
                        : "FIELD_CAPABILITY_UNSUPPORTED",
                    lifecycleGeneration, bounds));
                if (mixed) setRenderableVisible(fallbackEntity, true);
            }
        }
        if (vegetationUnits != null) {
            for (SolumCanonicalWorkUnitV1 unit : vegetationUnits) {
                if (unit == null) continue;
                if (!unit.fieldAvailable()) {
                    sourceFallbackBindings++;
                    workUnits.add(unit.copyForGeneration(lifecycleGeneration));
                    continue;
                }
                RenderableManager manager = engine.getRenderableManager();
                int fieldRi = manager.getInstance(unit.fieldEntity);
                int slots = fieldRi == 0 ? 0 : manager.getPrimitiveCount(fieldRi);
                int succeeded = 0;
                fieldMaterialBindingsAttempted += Math.max(1, slots);
                for (int primitive = 0; primitive < slots; primitive++) {
                    if (isAcceptedFieldMaterialAt(manager, fieldRi, primitive)) succeeded++;
                }
                if (slots > 0 && succeeded == slots) {
                    fieldMaterialBindingsSucceeded += slots;
                    declaredFieldWorkUnits++;
                    boundFieldWorkUnits++;
                    declaredFieldPrimitives += unit.fieldPrimitiveCount;
                    boundFieldPrimitives += unit.fieldPrimitiveCount;
                    workUnits.add(unit.copyForGeneration(lifecycleGeneration));
                } else {
                    fieldMaterialBindingsFailed += Math.max(1, slots) - succeeded;
                    sourceFallbackBindings++;
                    workUnits.add(sourceOnlyCopy(unit,
                        "REAL_FIELD_MATERIAL_BINDING_UNAVAILABLE_LOCAL_SOURCE"));
                }
            }
        }
        if (workUnits.isEmpty()) {
            status = "SOURCE_FALLBACK_NO_WORK_UNITS";
            fallbackReason = "NO_CANONICAL_WORK_UNITS";
            restoreSourceVisibility();
            return;
        }
        if (positionalMappingValidated) {
            scene.addEntities(fieldInstance.getEntities());
            scene.addEntities(fallbackInstance.getEntities());
            candidateSceneCommitted = true;
        }
        String bindingValidation = validatePublishedFieldMaterialBindings();
        if (!"OK".equals(bindingValidation)) {
            wholeFieldActivationRejected++;
            fieldMaterialBindingStatus = bindingValidation;
            status = "SOURCE_FALLBACK_" + bindingValidation;
            fallbackReason = bindingValidation;
            restoreSourceVisibility();
            return;
        }
        fieldMaterialBindingStatus = "DECLARED_BOUND_VERIFIED_BEFORE_RESIDENT_PUBLISH";
        syncTransforms();
        publishResidents();
        decisionPayload = ByteBuffer.allocateDirect(
            workUnits.size() * CardinalManager.DECISION_RECORD_BYTES)
            .order(ByteOrder.nativeOrder());
        restoreSourceVisibility();
        prepared = true;
        status = positionalMappingValidated
            ? "READY_CANONICAL_WORK_UNITS_" + workUnits.size()
            : "READY_LOCAL_SOURCE_FALLBACK_" + positionalMappingReason;
    }

    /** Binds the exact Meadow SHT1 terrain as the only certified opaque occluder in V1. */
    public void setTerrainHeightfield(SolumLandscapeHeightfield heightfield) {
        if (heightfield == null) return;
        if (terrainOcclusion != null && terrainOcclusion.sourceSha256().equals(
                heightfield.getSha256())) return;
        terrainOcclusion = new SolumTerrainOcclusionDepthV1(heightfield);
        lastEvaluatedInputFingerprint = Long.MIN_VALUE;
    }

    /** Revalidates the active representation when PLAY/world ownership crosses a boundary. */
    public boolean onWorldLifecycleTransition(String reason) {
        worldLifecycleGeneration++;
        lastEvaluatedInputFingerprint = Long.MIN_VALUE;
        lastActivationStage = "WORLD_TRANSITION_" + safe(reason);
        if (!prepared || actualMode == Mode.SOURCE) return prepared;
        syncTransforms();
        String validation = validateActivation(actualMode);
        if (!"OK".equals(validation) || !publishInitialCurrentDecisions(actualMode)) {
            activationRejected++;
            if (validation.startsWith("STALE_GENERATION")) staleGenerationFallbacks++;
            fallbackReason = "WORLD_TRANSITION_" + validation;
            restoreSourceVisibility();
            status = "FALLBACK_" + fallbackReason;
            lastActivationStage = "WORLD_TRANSITION_REJECTED_" + validation;
            return false;
        }
        lastActivationStage = "WORLD_TRANSITION_VALIDATED";
        return true;
    }

    /** Generic late registration contract for a representation created after PLAY begins. */
    public boolean registerWorkUnitAfterPlay(SolumCanonicalWorkUnitV1 incoming) {
        if (!prepared || incoming == null || incoming.stableId == 0L) return false;
        for (SolumCanonicalWorkUnitV1 existing : workUnits) {
            if (existing.stableId == incoming.stableId) return false;
        }
        SolumCanonicalWorkUnitV1 unit = incoming.copyForGeneration(lifecycleGeneration);
        RenderableManager rm = engine.getRenderableManager();
        if (!unit.sourceAvailable() || !rm.hasComponent(unit.sourceEntity)
                || !scene.hasEntity(unit.sourceEntity)
                || (unit.fieldAvailable() && (!rm.hasComponent(unit.fieldEntity)
                    || !scene.hasEntity(unit.fieldEntity)))) {
            invalidMappingFallbacks++;
            return false;
        }
        try {
            workUnits.add(unit);
            lastEvaluatedInputFingerprint = Long.MIN_VALUE;
            decisionPayload = ByteBuffer.allocateDirect(
                workUnits.size() * CardinalManager.DECISION_RECORD_BYTES)
                .order(ByteOrder.nativeOrder());
            publishResidents();
            if (actualMode == Mode.SOURCE) {
                setRenderableVisible(unit.sourceEntity, true);
                if (unit.fieldAvailable()) setRenderableVisible(unit.fieldEntity, false);
                return true;
            }
            if (!publishInitialCurrentDecisions(actualMode)) {
                throw new IllegalStateException("late_decision_publish_failed");
            }
            exposeValidatedRepresentations();
            return true;
        } catch (Throwable error) {
            workUnits.remove(unit);
            decisionPayload = ByteBuffer.allocateDirect(
                workUnits.size() * CardinalManager.DECISION_RECORD_BYTES)
                .order(ByteOrder.nativeOrder());
            try { publishResidents(); } catch (Throwable ignored) { }
            invalidMappingFallbacks++;
            if (actualMode != Mode.SOURCE) restoreSourceVisibility();
            return false;
        }
    }

    public boolean setMode(Mode mode, String reason) {
        requestedMode = mode == null ? Mode.SOURCE : mode;
        activationRequested++;
        lastActivationStage = "REQUESTED_" + requestedMode.name();
        resetOcclusionStageCounters();
        if (!prepared) {
            activationRejected++;
            actualMode = Mode.SOURCE;
            fallbackReason = "RUNTIME_NOT_PREPARED";
            restoreSourceVisibility();
            return false;
        }
        generation++;
        lastEvaluatedInputFingerprint = Long.MIN_VALUE;
        lastObservedPresentedDecisionGeneration = 0L;
        if (requestedMode == Mode.SOURCE) {
            restoreSourceVisibility();
            resetTesseraCounters();
            actualMode = Mode.SOURCE;
            fallbackReason = "none";
            status = "SOURCE_RESTORED_" + safe(reason);
            lastActivationStage = "SOURCE_COMMITTED";
            return true;
        }
        try {
            // PREPARE: candidates stay hidden while transforms, current bounds and an all-current
            // decision generation are assembled. SOURCE remains the only executable image.
            syncTransforms();
            activationPrepared++;
            lastActivationStage = "PREPARED";
            String validation = validateActivation(requestedMode);
            if (!"OK".equals(validation)) {
                activationRejected++;
                if (validation.contains("FIELD_")
                        || validation.contains("MATERIAL_")
                        || validation.contains("DECLARED_")) {
                    wholeFieldActivationRejected++;
                }
                if (validation.startsWith("STALE_GENERATION")) staleGenerationFallbacks++;
                fallbackReason = validation;
                restoreSourceVisibility();
                status = "FALLBACK_" + validation;
                lastActivationStage = "REJECTED_" + validation;
                return false;
            }
            activationValidated++;
            lastActivationStage = "VALIDATED";
            if (!publishInitialCurrentDecisions(requestedMode)) {
                activationRejected++;
                fallbackReason = "INITIAL_DECISION_PUBLISH_FAILED";
                restoreSourceVisibility();
                status = "FALLBACK_" + fallbackReason;
                lastActivationStage = "REJECTED_" + fallbackReason;
                return false;
            }

            // COMMIT: expose only entities represented by validated WorkUnits, then atomically
            // switch Cardinal to that already-published generation. Unmanaged candidate clones
            // must stay hidden because native correctly treats unmanaged entities as SOURCE.
            exposeValidatedRepresentations();
            cardinal.requestMode(requestedMode.tessera
                ? CardinalManager.MODE_CARDINAL_FULL_V1
                : CardinalManager.MODE_CARDINAL_NATIVE, generation);
            if (requestedMode.tessera) resetTesseraCounters();
            actualMode = requestedMode;
            fallbackReason = "none";
            activationCommitted++;
            lastActivationStage = "COMMITTED";
            status = "ACTIVE_" + requestedMode.name() + "_" + safe(reason);
            return true;
        } catch (Throwable error) {
            activationRejected++;
            fallbackReason = "ACTIVATION_EXCEPTION_" + error.getClass().getSimpleName();
            restoreSourceVisibility();
            status = "FALLBACK_" + fallbackReason;
            lastActivationStage = "REJECTED_" + fallbackReason;
            return false;
        }
    }

    /** Publishes one immutable generation immediately before the render frame. */
    public void updateBeforeRender(Camera camera) {
        if (!prepared || actualMode == Mode.SOURCE) return;
        if (camera == null) {
            fallbackReason = "UNIFIED_CAMERA_MISSING_SOURCE";
            restoreSourceVisibility();
            return;
        }
        observeUnifiedPresented();
        selectorRequests++;
        long started = System.nanoTime();
        camera.getViewMatrix(view);
        camera.getCullingProjectionMatrix(projection);
        multiply(projection, view, viewProjection);
        for (double value : viewProjection) {
            if (!Double.isFinite(value)) {
                fallbackReason = "UNIFIED_CAMERA_NONFINITE_SOURCE";
                restoreSourceVisibility();
                return;
            }
        }
        if (camera != decisionCamera || !java.util.Arrays.equals(viewProjection,lastViewProjection)) {
            cameraRevision = SolumCanonicalWorkUnitV1.nextTypedRevision(cameraRevision);
            decisionCamera = camera;
            System.arraycopy(viewProjection,0,lastViewProjection,0,16);
        }
        long inputFingerprint = mix(0xcbf29ce484222325L, actualMode.ordinal());
        inputFingerprint = mix(inputFingerprint, cameraRevision);
        inputFingerprint = mix(inputFingerprint, worldLifecycleGeneration);
        inputFingerprint = mix(inputFingerprint,
            terrainOcclusion == null ? 0L : terrainOcclusion.generation());
        inputFingerprint = mix(inputFingerprint,
            diagnosticFieldCanary ? diagnosticFieldCanaryStableId : 0L);
        for (SolumCanonicalWorkUnitV1 unit : workUnits) {
            unit.cameraRevision = cameraRevision;
            inputFingerprint = mix(inputFingerprint, unit.stableId);
            inputFingerprint = mix(inputFingerprint, unit.typedRevisionFingerprint());
        }
        if (inputFingerprint == lastEvaluatedInputFingerprint
                && submittedDecision != null
                && lastObservedPresentedDecisionGeneration
                    == submittedDecision.publishedGeneration) {
            selectorSkippedUnchanged++;
            selectorNanos += Math.max(0L, System.nanoTime() - started);
            return;
        }
        selectorCalls++;
        resetFrameCounters();
        long occlusionPrepareStarted = System.nanoTime();
        boolean terrainDepthAvailable = actualMode.sensus
            && terrainOcclusion != null && terrainOcclusion.prepare(viewProjection);
        occlusionPrepareNanosLast = actualMode.sensus
            ? Math.max(0L, System.nanoTime() - occlusionPrepareStarted) : 0L;
        if (actualMode.sensus) {
            occlusionFramesTotal++;
            if (terrainDepthAvailable) occlusionDepthAvailableFramesTotal++;
            occlusionPrepareNanosTotal += occlusionPrepareNanosLast;
        }
        ByteBuffer payload = decisionPayload;
        if (payload == null || payload.capacity()
                < workUnits.size() * CardinalManager.DECISION_RECORD_BYTES) {
            fallbackReason = "CARDINAL_DECISION_PAYLOAD_MISSING";
            restoreSourceVisibility();
            status = "FALLBACK_" + fallbackReason;
            return;
        }
        payload.clear();
        for (SolumCanonicalWorkUnitV1 unit : workUnits) {
            unit.cameraRevision = cameraRevision;
            considered++;
            workUnitsVisitedTotal++;
            primitivesConsidered += Math.max(
                unit.sourcePrimitiveCount, unit.fieldPrimitiveCount);
            // Current animated/deformed bounds are not yet certified conservative. They remain
            // CURRENT/NEEDED instead of being culled from a stale bind-pose AABB.
            boolean frustumHidden = actualMode.sensus && !unit.skinnedOrDeformed
                && unit.boundsValid()
                && outsideFrustum(unit, viewProjection);
            boolean terrainOccluded = false;
            if (actualMode.sensus && !frustumHidden && terrainDepthAvailable
                    && !unit.skinnedOrDeformed
                    && unit.domain == SolumCanonicalWorkUnitV1.Domain.VEGETATION
                    && unit.boundsValid()) {
                long classifyStarted = System.nanoTime();
                terrainOccluded = terrainOcclusion.classify(unit, viewProjection)
                    == SolumTerrainOcclusionDepthV1.Result.PROVEN_OCCLUDED;
                occlusionClassifyNanosLast += Math.max(
                    0L, System.nanoTime() - classifyStarted);
                occlusionClassificationsLast++;
                occlusionClassificationsTotal++;
                if (terrainOccluded) {
                    occludedProjectedCoverageCells += Math.max(
                        0, terrainOcclusion.lastProjectedCells());
                } else {
                    occlusionUncertain++;
                    occlusionUncertainTotal++;
                }
            }
            if (frustumHidden || terrainOccluded) {
                unit.necessity = SolumCanonicalWorkUnitV1.Necessity.NOT_NEEDED;
                unit.tesseraResult = SolumCanonicalWorkUnitV1.TesseraResult.CURRENT;
                unit.decisionReason = terrainOccluded
                    ? "PROVEN_OCCLUDED_INSIDE_FRUSTUM_CERTIFIED_SHT1"
                    : "PROVEN_OUTSIDE_CURRENT_FRUSTUM";
                notNeeded++;
                long removed = Math.max(
                    unit.sourcePrimitiveCount, unit.fieldPrimitiveCount);
                if (terrainOccluded) {
                    occludedInsideFrustum++;
                    occludedCommands++;
                    occludedPrimitives += removed;
                    occludedInsideFrustumTotal++;
                    occludedCommandsTotal++;
                    occludedPrimitivesTotal += removed;
                    occludedProjectedCoverageCellsTotal += Math.max(
                        0, terrainOcclusion.lastProjectedCells());
                } else {
                    outsideFrustum++;
                    outsideFrustumTotal++;
                }
            } else {
                unit.necessity = unit.boundsValid()
                    ? SolumCanonicalWorkUnitV1.Necessity.NEEDED
                    : SolumCanonicalWorkUnitV1.Necessity.UNCERTAIN;
                if (unit.necessity == SolumCanonicalWorkUnitV1.Necessity.NEEDED) needed++;
                else uncertain++;
                // The current camera decision is always current here. Tessera may reuse only
                // the proven static Structure base after the native presented-frame receipt.
                unit.tesseraResult = SolumCanonicalWorkUnitV1.TesseraResult.CURRENT;
                unit.decisionReason = unit.necessity
                    == SolumCanonicalWorkUnitV1.Necessity.UNCERTAIN
                    ? "UNCERTAIN_FAIL_CLOSED_RENDER"
                    : "CURRENT_VIEW_NEEDED";
            }
        }
        try {
            if (!publishEvaluatedDecisions(actualMode,payload)) {
                throw new IllegalStateException("CARDINAL_DECISION_PUBLISH_FAILED");
            }
            lastEvaluatedInputFingerprint = inputFingerprint;
        } catch (RuntimeException error) {
            fallbackReason = "UNIFIED_PUBLICATION_" + error.getMessage();
            restoreSourceVisibility();
            actualMode = Mode.SOURCE;
            status = "FALLBACK_" + fallbackReason;
        }
        occlusionClassifyNanosTotal += occlusionClassifyNanosLast;
        selectorNanos += Math.max(0L, System.nanoTime() - started);
    }

    /**
     * Consumes the presented native Structure-history receipt.
     *
     * <p>World-stable static work may reuse the previous static Structure base. Skinned or
     * deformed work remains a current dynamic delta, and Main Color / current-view shading is
     * never treated as reusable screen history.</p>
     */
    public void observeTesseraFrame() {
        observeUnifiedPresented();
        if (!actualMode.tessera) return;
        tesseraObserveCalls++;
        CardinalManager.Readback truth = cardinal.getReadback();
        boolean presentedFull = truth.actualMode == CardinalManager.MODE_CARDINAL_FULL_V1
            && truth.presentedModeRevision == truth.modeRevision;
        boolean reused = presentedFull && truth.structureReuseActual
            && truth.structureReusedCommands > 0L;
        long worldStable = 0L;
        long dynamicDelta = 0L;
        for (SolumCanonicalWorkUnitV1 unit : workUnits) {
            if (unit.representation == SolumCanonicalWorkUnitV1.Representation.NONE) continue;
            if (unit.skinnedOrDeformed) {
                dynamicDelta++;
                unit.tesseraResult = SolumCanonicalWorkUnitV1.TesseraResult.CURRENT;
            } else {
                worldStable++;
                unit.tesseraResult = reused
                    ? SolumCanonicalWorkUnitV1.TesseraResult.REUSE
                    : SolumCanonicalWorkUnitV1.TesseraResult.CURRENT;
            }
        }
        tesseraStructureActual = presentedFull;
        tesseraAdmitted += worldStable + dynamicDelta;
        tesseraWorldStableAdmitted += worldStable;
        tesseraDynamicDeltaCurrent += dynamicDelta;
        tesseraCurrentViewFrames++;
        tesseraStructureReusedCommands += Math.max(0L, truth.structureReusedCommands);
        tesseraStructureAvoidedPrimitives += Math.max(
            0L, truth.structureAvoidedPrimitives);
        tesseraStructureBaselineCommands += Math.max(
            0L, truth.structureBaselineCommands);
        if (reused) {
            tesseraReuse += worldStable;
            tesseraWorldStableReuse += worldStable;
            tesseraCurrent += dynamicDelta;
        } else {
            tesseraCurrent += worldStable + dynamicDelta;
            tesseraWorldStableCurrent += worldStable;
            tesseraInvalidations++;
        }
        // No final-color history is consumed by this path. A native invalidation produces the
        // current Structure result, so it is a safe CURRENT fallback rather than a stale frame.
        tesseraLastReason = reused ? "WORLD_STABLE_BASE_REUSE"
            : presentedFull
                ? cardinalFallbackReasonName(truth.structureHistoryInvalidationReason)
                : "CARDINAL_FULL_NOT_PRESENTED";
        Long count = tesseraReasonHistogram.get(tesseraLastReason);
        tesseraReasonHistogram.put(tesseraLastReason,
            count == null ? 1L : count + 1L);
    }

    public void applyAnimation(int animation, float time) {
        Animator field = fieldInstance.getAnimator();
        Animator fallback = fallbackInstance.getAnimator();
        if (field != null) field.applyAnimation(animation, time);
        if (fallback != null) fallback.applyAnimation(animation, time);
        for (SolumCanonicalWorkUnitV1 unit : workUnits) {
            if (unit.skinnedOrDeformed) {
                unit.poseRevision = SolumCanonicalWorkUnitV1.nextTypedRevision(
                    unit.poseRevision);
            }
        }
    }

    public void applyCrossFade(int animation, float time, float alpha) {
        Animator field = fieldInstance.getAnimator();
        Animator fallback = fallbackInstance.getAnimator();
        if (field != null) field.applyCrossFade(animation, time, alpha);
        if (fallback != null) fallback.applyCrossFade(animation, time, alpha);
        for (SolumCanonicalWorkUnitV1 unit : workUnits) {
            if (unit.skinnedOrDeformed) {
                unit.poseRevision = SolumCanonicalWorkUnitV1.nextTypedRevision(
                    unit.poseRevision);
            }
        }
    }

    public void updateBoneMatrices() {
        boneUpdateCalls++;
        Animator field = fieldInstance.getAnimator();
        Animator fallback = fallbackInstance.getAnimator();
        if (field != null) field.updateBoneMatrices();
        if (fallback != null) fallback.updateBoneMatrices();
    }

    /** Mirrors source-local transforms so every shared instance follows the generic actor. */
    public void syncTransforms() {
        long started = System.nanoTime();
        transformSyncRequests++;
        TransformManager tm = engine.getTransformManager();
        long cloneStarted = System.nanoTime();
        boolean transactionOpen = false;
        boolean changed = false;
        try {
            for (EntityBinding binding : entityBindings) {
                int sourceTi = tm.getInstance(binding.sourceEntity);
                int fieldTi = tm.getInstance(binding.fieldEntity);
                int fallbackTi = tm.getInstance(binding.fallbackEntity);
                if (sourceTi == 0 || fieldTi == 0 || fallbackTi == 0) continue;
                tm.getTransform(sourceTi, transformScratch);
                boolean canaryWrite = diagnosticFieldCanary && actualMode != Mode.SOURCE
                    && binding.fieldEntity == diagnosticFieldCanaryEntity;
                if (binding.sourceLocalTransformKnown
                        && sameMatrix(transformScratch, binding.lastSourceLocalTransform)
                        && !canaryWrite) continue;
                if (!transactionOpen) {
                    tm.openLocalTransformTransaction();
                    transactionOpen = true;
                }
                tm.setTransform(fieldTi, transformScratch);
                tm.setTransform(fallbackTi, transformScratch);
                transformSyncWrites += 2L;
                System.arraycopy(transformScratch, 0,
                    binding.lastSourceLocalTransform, 0, 16);
                binding.sourceLocalTransformKnown = true;
                changed = true;
                if (canaryWrite) {
                    // Diagnostic-only physical marker. It moves the selected alternate entity;
                    // no overlay or Conductor decision visualization can create this image.
                    transformScratch[13] += 2.0f;
                    tm.setTransform(fieldTi, transformScratch);
                    transformSyncWrites++;
                }
            }
        } finally {
            if (transactionOpen) tm.commitLocalTransformTransaction();
        }
        cloneTransformSyncNanos += Math.max(0L, System.nanoTime() - cloneStarted);
        long boundsStarted = System.nanoTime();
        RenderableManager rm = engine.getRenderableManager();
        for (SolumCanonicalWorkUnitV1 unit : workUnits) {
            if (!unit.sourceAvailable() || !rm.hasComponent(unit.sourceEntity)) continue;
            int renderable = rm.getInstance(unit.sourceEntity);
            long fingerprint = currentWorldTransformFingerprint(unit.sourceEntity);
            Long previous = lastWorldTransformFingerprints.get(unit.stableId);
            if (previous != null && previous.longValue() == fingerprint) continue;
            unit.updateWorldBounds(currentWorldBounds(unit.sourceEntity, renderable),
                fingerprint);
            lastWorldTransformFingerprints.put(unit.stableId, fingerprint);
            changed = true;
        }
        boundsSyncNanos += Math.max(0L, System.nanoTime() - boundsStarted);
        if (changed) transformSyncCalls++;
        else transformSyncSkippedUnchanged++;
        transformSyncNanos += Math.max(0L, System.nanoTime() - started);
    }

    /** Same positional key used by putDecision; diagnostics never infer it from entity ids. */
    public int diagnosticCardinalChunk(long stableId) {
        for (int i=0;i<workUnits.size();i++) {
            if (workUnits.get(i).stableId==stableId) return i+1;
        }
        return 0;
    }

    /** Enables one generic physical FIELD canary. Never called by production UI/runtime. */
    public void armDiagnosticExactCloneCanary() {
        if (prepared) throw new IllegalStateException("CANARY_MUST_ARM_BEFORE_PREPARE");
        diagnosticExactCloneCanary = true;
    }

    /** Enables one generic physical FIELD canary. Never called by production UI/runtime. */
    public long enableDiagnosticFieldCanary() {
        SolumCanonicalWorkUnitV1 selected = null;
        double selectedCoverage = -1.0;
        for (SolumCanonicalWorkUnitV1 unit : workUnits) {
            if (!unit.fieldAvailable() || !unit.sourceAvailable()) continue;
            if (unit.necessity != SolumCanonicalWorkUnitV1.Necessity.NEEDED) continue;
            if (!"OPAQUE".equals(unit.coverageClass)) continue;
            double coverage = projectedNdcCoverage(unit, lastViewProjection);
            if (coverage > selectedCoverage
                    || coverage == selectedCoverage && selected != null
                        && unit.fieldPrimitiveCount > selected.fieldPrimitiveCount) {
                selected = unit;
                selectedCoverage = coverage;
            }
        }
        if (selected == null) return 0L;
        diagnosticFieldCanary = true;
        diagnosticFieldCostUnits.clear();
        diagnosticFieldCostUnits.add(selected.stableId);
        diagnosticFieldCanaryStableId = selected.stableId;
        diagnosticFieldCanaryEntity = selected.fieldEntity;
        diagnosticFieldCanaryProjectedCoverage = Math.max(0.0, selectedCoverage);
        return selected.stableId;
    }

    /**
     * Bounded capability-only cost probe over the already quality-checked representation family.
     * This does not publish a production cost policy: it merely makes a measurable physical pool
     * win against SOURCE so Mali can establish (or reject) the aggregate cost envelope.
     */
    public int enableDiagnosticFieldPool(int maximumUnits) {
        if (maximumUnits <= 0) return 0;
        final List<SolumCanonicalWorkUnitV1> compatible = new ArrayList<>();
        for (SolumCanonicalWorkUnitV1 unit : workUnits) {
            boolean revisionsKnown = unit.typedRevisions().known(
                STABLE_SURFACE_MATERIAL_TRUTH);
            if (unit.sourceAvailable() && unit.fieldAvailable()
                    && unit.necessity == SolumCanonicalWorkUnitV1.Necessity.NEEDED
                    && "OPAQUE".equals(unit.coverageClass)
                    && !unit.skinnedOrDeformed
                    && unit.fieldPrimitiveCount > 0
                    && unit.fieldPrimitiveCount < unit.sourcePrimitiveCount
                    && revisionsKnown) compatible.add(unit);
        }
        Collections.sort(compatible, (left, right) -> Double.compare(
            projectedNdcCoverage(right, lastViewProjection),
            projectedNdcCoverage(left, lastViewProjection)));
        diagnosticFieldCostUnits.clear();
        diagnosticFieldPoolSourcePrimitives = 0L;
        diagnosticFieldPoolFieldPrimitives = 0L;
        diagnosticFieldPoolCompatible = compatible.size();
        int selected = Math.min(maximumUnits, compatible.size());
        for (int index = 0; index < selected; index++) {
            SolumCanonicalWorkUnitV1 unit = compatible.get(index);
            diagnosticFieldCostUnits.add(unit.stableId);
            diagnosticFieldPoolSourcePrimitives += unit.sourcePrimitiveCount;
            diagnosticFieldPoolFieldPrimitives += unit.fieldPrimitiveCount;
        }
        diagnosticFieldCanary = selected > 0;
        diagnosticFieldCanaryStableId = selected > 0 ? compatible.get(0).stableId : 0L;
        diagnosticFieldCanaryEntity = selected > 0 ? compatible.get(0).fieldEntity : 0;
        diagnosticFieldCanaryProjectedCoverage = selected > 0
            ? Math.max(0.0, projectedNdcCoverage(compatible.get(0), lastViewProjection)) : 0.0;
        lastEvaluatedInputFingerprint = Long.MIN_VALUE;
        return selected;
    }

    public String diagnosticFieldPoolJson() {
        try {
            return new JSONObject()
                .put("schema", "solum.field_pool_diagnostic/v1")
                .put("selectionOwner", "CANONICAL_CAPABILITY_AND_TYPED_REVISION")
                .put("assetNamesUsed", false)
                .put("coverageClass", "OPAQUE")
                .put("compatible", diagnosticFieldPoolCompatible)
                .put("selected", diagnosticFieldCostUnits.size())
                .put("sourcePrimitives", diagnosticFieldPoolSourcePrimitives)
                .put("fieldPrimitives", diagnosticFieldPoolFieldPrimitives)
                .put("costStatus", "DIAGNOSTIC_FORCED_PENDING_MALI_MEASUREMENT")
                .toString();
        } catch (Throwable error) {
            return "{\"schema\":\"solum.field_pool_diagnostic/v1\",\"error\":\"JSON\"}";
        }
    }

    /** Exact bounded diagnostic membership; callers must not use this as production policy. */
    public long[] diagnosticFieldCostStableIds() {
        long[] ids = new long[diagnosticFieldCostUnits.size()];
        int index = 0;
        for (Long stableId : diagnosticFieldCostUnits) {
            ids[index++] = stableId == null ? 0L : stableId;
        }
        return ids;
    }

    public long diagnosticFieldCanaryStableId() { return diagnosticFieldCanaryStableId; }
    public double diagnosticFieldCanaryProjectedCoverage() {
        return diagnosticFieldCanaryProjectedCoverage;
    }

    /** Conductor-side plan for one Main WorkUnit; execution truth must come from native receipt. */
    public String diagnosticPlannedMainPath(long stableId) {
        if (actualMode == Mode.SOURCE) return "SOURCE";
        DecisionGeneration generation = submittedDecision;
        if (generation == null) return "UNKNOWN";
        for (int index = 0; index < generation.size(); index++) {
            WorkUnitDecision decision = generation.get(index);
            if (decision.canonicalWorkUnitId != stableId
                    || decision.consumer != Consumer.MAIN_VIEW) continue;
            if (decision.admission == Admission.PROVEN_SKIP) return "SKIP";
            if (decision.reuse == Reuse.REUSE) return "REUSE";
            return decision.representation.name();
        }
        return "UNKNOWN";
    }

    public boolean prepared() { return prepared; }
    public Mode requestedMode() { return requestedMode; }
    public Mode actualMode() { return actualMode; }
    public long lifecycleGeneration() { return lifecycleGeneration; }
    public long transformSyncCalls() { return transformSyncCalls; }
    public long transformSyncRequests() { return transformSyncRequests; }
    public long transformSyncSkippedUnchanged() { return transformSyncSkippedUnchanged; }
    public long transformSyncWrites() { return transformSyncWrites; }
    public long transformSyncNanos() { return transformSyncNanos; }
    public long cloneTransformSyncNanos() { return cloneTransformSyncNanos; }
    public long boundsSyncNanos() { return boundsSyncNanos; }
    public long sensusEvaluationNanos() { return sensusEvaluationNanos; }
    public long fieldEvaluationNanos() { return fieldEvaluationNanos; }
    public long tesseraEvaluationNanos() { return tesseraEvaluationNanos; }
    public long decisionPayloadBuildNanos() { return decisionPayloadBuildNanos; }
    public long nativeDecisionPublishNanos() { return nativeDecisionPublishNanos; }
    public long logicalDecisionChanges() { return logicalDecisionChanges; }
    public long redundantDecisionPublications() { return redundantDecisionPublications; }
    public long boneUpdateCalls() { return boneUpdateCalls; }
    public long selectorCalls() { return selectorCalls; }
    public long selectorRequests() { return selectorRequests; }
    public long selectorSkippedUnchanged() { return selectorSkippedUnchanged; }
    public long workUnitsVisitedTotal() { return workUnitsVisitedTotal; }
    public long occlusionClassificationsTotal() { return occlusionClassificationsTotal; }
    public long tesseraObserveCalls() { return tesseraObserveCalls; }
    public List<SolumCanonicalWorkUnitV1> workUnits() {
        return Collections.unmodifiableList(workUnits);
    }

    /**
     * Compact actual/effective receipt for Gate 1 transition diagnostics.
     *
     * <p>This deliberately does not walk WorkUnits or serialize matrices. Native MID_HQ is the
     * Field representation/material slot owned by this runtime. A requested/labelled Field mode
     * is not effective until both the Java selector and the presented native command boundary
     * report real Field work.</p>
     */
    public String fieldEffectiveReadbackJson() {
        JSONObject out = new JSONObject();
        try {
            CardinalManager.Readback nativeTruth = cardinal.getReadback();
            long eligible = 0L;
            long localSource = 0L;
            for (SolumCanonicalWorkUnitV1 unit : workUnits) {
                if (unit.fieldAvailable()) eligible++;
                else localSource++;
            }
            int presentedMode = nativeTruth.presentedModeRevision == nativeTruth.modeRevision
                ? nativeTruth.actualMode : -1;
            long candidateResidents = nativeTruth.residentSourceCount
                + nativeTruth.residentMidHqCount + nativeTruth.residentMidCount
                + nativeTruth.residentFarCount;
            boolean createActual = prepared && positionalMappingValidated;
            boolean residencyActual = createActual && residentsPublished
                && candidateSceneCommitted && nativeTruth.residentMidHqCount > 0L;
            boolean selected = actualMode.field && representationField > 0L;
            long declaredVsBoundMismatch = Math.abs(
                declaredFieldPrimitives - boundFieldPrimitives);
            // representationField and midHqClusters are both selected WorkUnit/cluster counts.
            // materialMidHqCommands is a current-view draw-command count after Filament culling
            // and batching, so comparing it to the global selected WorkUnit count is invalid.
            long selectedVsNativeClusterMismatch = actualMode.field && presentedMode != -1
                ? Math.abs(representationField - nativeTruth.midHqClusters)
                : 0L;
            long visibleMaterialCommands = nativeTruth.materialSourceCommands
                + nativeTruth.materialMidHqCommands + nativeTruth.materialMidCommands
                + nativeTruth.materialFarCommands;
            long visibleMaterialCommandAccountingMismatch = presentedMode != -1
                ? Math.abs(nativeTruth.emittedCommands - visibleMaterialCommands)
                : 0L;
            boolean executed = presentedMode != -1
                && nativeTruth.midHqClusters > 0L
                && nativeTruth.materialMidHqCommands > 0L
                && nativeTruth.materialVariantFallbackCommands == 0L
                && visibleMaterialCommandAccountingMismatch == 0L;
            // Backward-compatible field name, now expressed in matching cluster units.
            long boundVsNativeMismatch = actualMode.field && presentedMode != -1
                ? selectedVsNativeClusterMismatch : 0L;
            boolean effective = requestedMode.field && actualMode.field
                && createActual && residencyActual && selected && executed
                && duplicateExecutions == 0L
                && declaredVsBoundMismatch == 0L
                && boundVsNativeMismatch == 0L;
            out.put("schema", "solum.gate1_field_effective/v1");
            out.put("FIELD_REQUESTED", requestedMode.field);
            out.put("FIELD_CREATE_ACTUAL", createActual);
            out.put("FIELD_RESIDENCY_ACTUAL", residencyActual);
            out.put("FIELD_ACTUAL_MODE", actualMode.name());
            out.put("FIELD_EFFECTIVE", effective);
            out.put("candidateResidents", candidateResidents);
            out.put("fieldEligible", eligible);
            out.put("fieldSelected", representationField);
            out.put("fieldExecuted", nativeTruth.midHqClusters);
            out.put("sourceFallback", localSource);
            out.put("SOURCE_CURRENT", representationSource);
            out.put("FIELD_CURRENT", representationField);
            out.put("SOURCE_FALLBACK", localSource);
            out.put("NONE", representationNone);
            out.put("sourceCommands", nativeTruth.materialSourceCommands);
            out.put("fieldCommands", nativeTruth.materialMidHqCommands);
            out.put("nativeSourceCommands", nativeTruth.materialSourceCommands);
            out.put("nativeFieldCommands", nativeTruth.materialMidHqCommands);
            out.put("skipCommands", nativeTruth.commandsRemoved);
            out.put("duplicateExecution", duplicateExecutions);
            out.put("declaredFieldPrimitives", declaredFieldPrimitives);
            out.put("boundFieldPrimitives", boundFieldPrimitives);
            out.put("declaredFieldWorkUnits", declaredFieldWorkUnits);
            out.put("boundFieldWorkUnits", boundFieldWorkUnits);
            out.put("fieldMaterialBindingsAttempted",
                fieldMaterialBindingsAttempted);
            out.put("fieldMaterialBindingsSucceeded",
                fieldMaterialBindingsSucceeded);
            out.put("fieldMaterialBindingsFailed",
                fieldMaterialBindingsFailed);
            out.put("sourceFallbackBindings", sourceFallbackBindings);
            out.put("materialBindingFailures", fieldMaterialBindingsFailed);
            out.put("localSourceFallbacks", sourceFallbackBindings);
            out.put("wholeFieldActivationRejected", wholeFieldActivationRejected);
            out.put("declaredVsBoundMismatch", declaredVsBoundMismatch);
            out.put("boundVsNativeMismatch", boundVsNativeMismatch);
            out.put("selectedVsNativeClusterMismatch",
                selectedVsNativeClusterMismatch);
            out.put("visibleMaterialCommands", visibleMaterialCommands);
            out.put("visibleMaterialCommandAccountingMismatch",
                visibleMaterialCommandAccountingMismatch);
            out.put("materialVariantFallbackCommands",
                nativeTruth.materialVariantFallbackCommands);
            out.put("actualMaterialVariantMask", nativeTruth.actualMaterialVariantMask);
            out.put("fieldExecutionUnitContract",
                "SELECTED_WORKUNITS_EQ_NATIVE_CLUSTERS_AND_VIEW_COMMANDS_ACCOUNTED");
            out.put("materialBindingStatus", fieldMaterialBindingStatus);
            out.put("cardinalCandidateCommands", nativeTruth.candidateCommands);
            out.put("cardinalEmittedCommands", nativeTruth.emittedCommands);
            out.put("cardinalActualMode", nativeTruth.actualMode);
            out.put("cardinalPresentedMode", presentedMode);
            out.put("cardinalFallbackReason", nativeTruth.fallbackReason);
            out.put("workUnitGeneration", lifecycleGeneration);
            out.put("modeGeneration", generation);
            out.put("decisionRevision", decisionRevision);
            out.put("status", effective ? "FIELD_EFFECTIVE"
                : requestedMode.field ? "FIELD_NOT_EFFECTIVE" : "FIELD_NOT_REQUESTED");
        } catch (Throwable error) {
            try {
                out.put("schema", "solum.gate1_field_effective/v1");
                out.put("FIELD_REQUESTED", requestedMode.field);
                out.put("FIELD_ACTUAL_MODE", actualMode.name());
                out.put("FIELD_EFFECTIVE", false);
                out.put("status", "READBACK_FAILED_" + error.getClass().getSimpleName());
            } catch (Throwable ignored) { }
        }
        return out.toString();
    }

    public Snapshot snapshot() {
        JSONObject out = new JSONObject();
        try {
            out.put("unifiedConductor",new JSONObject(unifiedDecisionReadbackJson()));
            long fieldEligible = 0L;
            long staticField = 0L;
            long skinnedField = 0L;
            long carLikeMixedField = 0L;
            long sourceFallback = 0L;
            Map<String, Long> capabilityReasons = new LinkedHashMap<>();
            Map<String, Long> decisionReasons = new LinkedHashMap<>();
            long workUnitFingerprint = 0xcbf29ce484222325L;
            for (SolumCanonicalWorkUnitV1 unit : workUnits) {
                if (unit.fieldAvailable()) fieldEligible++;
                else sourceFallback++;
                if (unit.fieldAvailable() && unit.domain
                        == SolumCanonicalWorkUnitV1.Domain.STATIC_OPAQUE) staticField++;
                if (unit.fieldAvailable() && unit.skinnedOrDeformed) skinnedField++;
                if (unit.domain == SolumCanonicalWorkUnitV1.Domain.MIXED_PRIMITIVE_FIELD) {
                    carLikeMixedField++;
                }
                increment(capabilityReasons, unit.capabilityReason);
                increment(decisionReasons, unit.decisionReason);
                workUnitFingerprint = mix(workUnitFingerprint, unit.stableId);
                workUnitFingerprint = mix(workUnitFingerprint, unit.sourceEntity);
                workUnitFingerprint = mix(workUnitFingerprint, unit.fieldEntity);
            }
            CardinalManager.Readback nativeTruth = cardinal.getReadback();
            out.put("schema", SCHEMA);
            out.put("requestedMode", requestedMode.name());
            out.put("actualMode", actualMode.name());
            out.put("prepared", prepared);
            out.put("healthy", prepared && "none".equals(fallbackReason));
            out.put("status", status);
            out.put("fallbackReason", fallbackReason);
            out.put("lifecycleGeneration", lifecycleGeneration);
            out.put("modeGeneration", generation);
            out.put("worldLifecycleGeneration", worldLifecycleGeneration);
            out.put("positionalMappingValidated", positionalMappingValidated);
            out.put("positionalMappingReason", positionalMappingReason);
            out.put("candidateSceneCommitted", candidateSceneCommitted);
            out.put("entityBindingsValidated", entityBindings.size());
            out.put("activationRequested", activationRequested);
            out.put("activationPrepared", activationPrepared);
            out.put("activationValidated", activationValidated);
            out.put("activationCommitted", activationCommitted);
            out.put("activationRejected", activationRejected);
            out.put("lastActivationStage", lastActivationStage);
            out.put("sourceHiddenBeforeCandidateReady", sourceHiddenBeforeCandidateReady);
            out.put("invalidMappingFallbacks", invalidMappingFallbacks);
            out.put("staleGenerationFallbacks", staleGenerationFallbacks);
            out.put("declaredFieldPrimitives", declaredFieldPrimitives);
            out.put("boundFieldPrimitives", boundFieldPrimitives);
            out.put("declaredFieldWorkUnits", declaredFieldWorkUnits);
            out.put("boundFieldWorkUnits", boundFieldWorkUnits);
            out.put("fieldMaterialBindingsAttempted",
                fieldMaterialBindingsAttempted);
            out.put("fieldMaterialBindingsSucceeded",
                fieldMaterialBindingsSucceeded);
            out.put("fieldMaterialBindingsFailed",
                fieldMaterialBindingsFailed);
            out.put("sourceFallbackBindings", sourceFallbackBindings);
            out.put("materialBindingFailures", fieldMaterialBindingsFailed);
            out.put("localSourceFallbacks", sourceFallbackBindings);
            out.put("wholeFieldActivationRejected", wholeFieldActivationRejected);
            out.put("declaredVsBoundMismatch",
                Math.abs(declaredFieldPrimitives - boundFieldPrimitives));
            long selectedVsNativeClusterMismatch = actualMode.field
                && nativeTruth.presentedModeRevision == nativeTruth.modeRevision
                    ? Math.abs(representationField - nativeTruth.midHqClusters) : 0L;
            long visibleMaterialCommands = nativeTruth.materialSourceCommands
                + nativeTruth.materialMidHqCommands + nativeTruth.materialMidCommands
                + nativeTruth.materialFarCommands;
            long visibleMaterialCommandAccountingMismatch =
                nativeTruth.presentedModeRevision == nativeTruth.modeRevision
                    ? Math.abs(nativeTruth.emittedCommands - visibleMaterialCommands) : 0L;
            out.put("boundVsNativeMismatch", selectedVsNativeClusterMismatch);
            out.put("selectedVsNativeClusterMismatch",
                selectedVsNativeClusterMismatch);
            out.put("visibleMaterialCommands", visibleMaterialCommands);
            out.put("visibleMaterialCommandAccountingMismatch",
                visibleMaterialCommandAccountingMismatch);
            out.put("materialVariantFallbackCommands",
                nativeTruth.materialVariantFallbackCommands);
            out.put("actualMaterialVariantMask", nativeTruth.actualMaterialVariantMask);
            out.put("fieldExecutionUnitContract",
                "SELECTED_WORKUNITS_EQ_NATIVE_CLUSTERS_AND_VIEW_COMMANDS_ACCOUNTED");
            out.put("materialBindingStatus", fieldMaterialBindingStatus);
            out.put("activationContract",
                "PREPARE_VALIDATE_PUBLISH_CURRENT_COMMIT_CARDINAL");
            out.put("unmanagedCandidatePolicy", "HIDDEN_FAIL_CLOSED");
            out.put("workUnitsTotal", workUnits.size());
            out.put("fieldEligible", fieldEligible);
            out.put("sourceFallback", sourceFallback);
            out.put("staticOpaqueField", staticField);
            out.put("skinnedField", skinnedField);
            out.put("primitivePartitionedField", carLikeMixedField);
            out.put("capabilityReasonHistogram", new JSONObject(capabilityReasons));
            out.put("decisionReasonHistogram", new JSONObject(decisionReasons));
            out.put("workUnitIdentityFingerprint",
                Long.toUnsignedString(workUnitFingerprint, 16));
            out.put("considered", considered);
            out.put("needed", needed);
            out.put("notNeeded", notNeeded);
            out.put("uncertain", uncertain);
            out.put("representationSource", representationSource);
            out.put("representationField", representationField);
            out.put("representationNone", representationNone);
            out.put("duplicateRepresentationExecutions", duplicateExecutions);
            out.put("commandsRemoved", commandsRemoved);
            out.put("primitivesRemoved", primitivesRemoved);
            out.put("primitivesConsidered", primitivesConsidered);
            out.put("primitivesExecuted", primitivesExecuted);
            out.put("outsideFrustum", outsideFrustum);
            out.put("occludedInsideFrustum", occludedInsideFrustum);
            out.put("occlusionUncertain", occlusionUncertain);
            out.put("occludedCommands", occludedCommands);
            out.put("occludedPrimitives", occludedPrimitives);
            out.put("occludedProjectedCoverageCells",
                occludedProjectedCoverageCells);
            out.put("outsideFrustumTotal", outsideFrustumTotal);
            out.put("occludedInsideFrustumTotal", occludedInsideFrustumTotal);
            out.put("occlusionUncertainTotal", occlusionUncertainTotal);
            out.put("occludedCommandsTotal", occludedCommandsTotal);
            out.put("occludedPrimitivesTotal", occludedPrimitivesTotal);
            out.put("occludedProjectedCoverageCellsTotal",
                occludedProjectedCoverageCellsTotal);
            out.put("occlusionOwner",
                "CURRENT_CAMERA_CONSERVATIVE_CPU_DEPTH_EXACT_OPAQUE_SHT1");
            out.put("occlusionNativeExecutionWire",
                "CARDINAL_REPRESENTATION_SKIP_APP_REASON_PROVEN_OCCLUDED");
            out.put("occlusionDepthAvailable",
                terrainOcclusion != null && terrainOcclusion.available());
            out.put("occlusionDepthReason", terrainOcclusion == null
                ? "SHT1_OWNER_UNAVAILABLE" : terrainOcclusion.reason());
            out.put("occlusionDepthGeneration", terrainOcclusion == null
                ? 0L : terrainOcclusion.generation());
            out.put("occlusionTrianglesConsidered", terrainOcclusion == null
                ? 0 : terrainOcclusion.trianglesConsidered());
            out.put("occlusionTrianglesCertified", terrainOcclusion == null
                ? 0 : terrainOcclusion.trianglesCertified());
            out.put("occlusionCertifiedCells", terrainOcclusion == null
                ? 0 : terrainOcclusion.certifiedCells());
            out.put("occlusionPersistentBytes", terrainOcclusion == null
                ? 0 : terrainOcclusion.persistentBytes());
            out.put("occlusionPerFrameUploadBytes", 0);
            out.put("occlusionPrepareNanosLast", occlusionPrepareNanosLast);
            out.put("occlusionClassifyNanosLast", occlusionClassifyNanosLast);
            out.put("occlusionCpuNanosLast",
                occlusionPrepareNanosLast + occlusionClassifyNanosLast);
            out.put("occlusionClassificationsLast", occlusionClassificationsLast);
            out.put("occlusionFramesTotal", occlusionFramesTotal);
            out.put("occlusionDepthAvailableFramesTotal",
                occlusionDepthAvailableFramesTotal);
            out.put("occlusionPrepareNanosTotal", occlusionPrepareNanosTotal);
            out.put("occlusionClassifyNanosTotal", occlusionClassifyNanosTotal);
            out.put("occlusionCpuNanosTotal",
                occlusionPrepareNanosTotal + occlusionClassifyNanosTotal);
            out.put("occlusionClassificationsTotal", occlusionClassificationsTotal);
            out.put("selectorNanos", selectorNanos);
            out.put("selectorRequests", selectorRequests);
            out.put("selectorCalls", selectorCalls);
            out.put("selectorSkippedUnchanged", selectorSkippedUnchanged);
            out.put("workUnitsVisitedTotal", workUnitsVisitedTotal);
            out.put("transformSyncNanos", transformSyncNanos);
            out.put("transformSyncRequests", transformSyncRequests);
            out.put("transformSyncCalls", transformSyncCalls);
            out.put("transformSyncSkippedUnchanged", transformSyncSkippedUnchanged);
            out.put("transformSyncWrites", transformSyncWrites);
            out.put("boneUpdateCalls", boneUpdateCalls);
            out.put("tesseraObserveCalls", tesseraObserveCalls);
            out.put("cardinalRequestedMode", nativeTruth.requestedMode);
            out.put("cardinalActualMode", nativeTruth.actualMode);
            out.put("cardinalPresentedMode",
                nativeTruth.presentedModeRevision == nativeTruth.modeRevision
                    ? nativeTruth.actualMode : -1);
            out.put("cardinalCandidateCommands", nativeTruth.candidateCommands);
            out.put("cardinalEmittedCommands", nativeTruth.emittedCommands);
            out.put("cardinalCommandsRemoved", nativeTruth.commandsRemoved);
            out.put("cardinalCandidatePrimitives", nativeTruth.candidatePrimitives);
            out.put("cardinalEmittedPrimitives", nativeTruth.emittedPrimitives);
            out.put("cardinalPrimitivesRemoved", nativeTruth.primitivesRemoved);
            out.put("cardinalFallbackClusters", nativeTruth.fallbackClusters);
            out.put("cardinalJavaSceneAdds", nativeTruth.javaSceneAdds);
            out.put("cardinalJavaSceneRemoves", nativeTruth.javaSceneRemoves);
            out.put("nativeSourceCommands", nativeTruth.materialSourceCommands);
            out.put("nativeFieldCommands", nativeTruth.materialMidHqCommands);
            out.put("cardinalDecisionExecutionParity",
                nativeTruth.candidateCommands >= nativeTruth.emittedCommands
                    && nativeTruth.commandsRemoved
                        == nativeTruth.candidateCommands - nativeTruth.emittedCommands
                    && nativeTruth.candidatePrimitives >= nativeTruth.emittedPrimitives
                    && nativeTruth.primitivesRemoved
                        == nativeTruth.candidatePrimitives - nativeTruth.emittedPrimitives);
            out.put("cardinalFallbackReason", nativeTruth.fallbackReason);
            out.put("cardinalStructureCandidateCommands",
                nativeTruth.structureCandidateCommands);
            out.put("cardinalStructureReusedCommands",
                nativeTruth.structureReusedCommands);
            out.put("cardinalStructureEmittedCommands",
                nativeTruth.structureEmittedCommands);
            out.put("cardinalStructureCandidatePrimitives",
                nativeTruth.structureCandidatePrimitives);
            out.put("cardinalStructureAvoidedPrimitives",
                nativeTruth.structureAvoidedPrimitives);
            out.put("cardinalStructureStaticCandidateCommands",
                nativeTruth.structureStaticCandidateCommands);
            out.put("cardinalStructureStaticCandidatePrimitives",
                nativeTruth.structureStaticCandidatePrimitives);
            out.put("cardinalStructureBaselineCommands",
                nativeTruth.structureBaselineCommands);
            out.put("cardinalStructureBaselinePrimitives",
                nativeTruth.structureBaselinePrimitives);
            out.put("cardinalStructureFallbackCount",
                nativeTruth.structureFallbackCount);
            out.put("cardinalStructureFallbackReason",
                cardinalFallbackReasonName(nativeTruth.structureFallbackReason));
            out.put("cardinalStructureReuseRequested",
                nativeTruth.actualMode == CardinalManager.MODE_CARDINAL_FULL_V1);
            out.put("cardinalStructureReuseActual", nativeTruth.structureReuseActual);
            out.put("cardinalStructureHistoryAllocated",
                nativeTruth.structureHistoryAllocated);
            out.put("cardinalStructureHistoryValid",
                nativeTruth.structureHistoryValid);
            out.put("cardinalStructureHistoryGeneration",
                nativeTruth.structureHistoryGeneration);
            out.put("cardinalStructureHistoryReadGeneration",
                nativeTruth.structureHistoryReadGeneration);
            out.put("cardinalStructureHistoryWriteGeneration",
                nativeTruth.structureHistoryWriteGeneration);
            out.put("cardinalStructureHistorySourceFrame",
                nativeTruth.structureHistorySourceFrame);
            out.put("cardinalStructureHistoryAgePresentedFrames",
                nativeTruth.structureHistoryAgePresentedFrames);
            out.put("cardinalStructureHistoryInvalidationReason",
                cardinalFallbackReasonName(
                    nativeTruth.structureHistoryInvalidationReason));
            out.put("tesseraAdmitted", tesseraAdmitted);
            out.put("tesseraReuse", tesseraReuse);
            out.put("tesseraCurrent", tesseraCurrent);
            out.put("tesseraInvalidations", tesseraInvalidations);
            out.put("tesseraStaleRejected", staleRejected);
            out.put("tesseraWorldStableAdmitted", tesseraWorldStableAdmitted);
            out.put("tesseraWorldStableReuse", tesseraWorldStableReuse);
            out.put("tesseraWorldStableCurrent", tesseraWorldStableCurrent);
            out.put("tesseraDynamicDeltaCurrent", tesseraDynamicDeltaCurrent);
            out.put("tesseraCurrentViewFrames", tesseraCurrentViewFrames);
            out.put("tesseraCurrentViewPolicy", "CURRENT_EVERY_PRESENTED_FRAME");
            out.put("tesseraFinalColorHistoryUsed", false);
            out.put("tesseraMainColorClassification",
                "BLOCKED_FORWARD_SURFACE_RESOLVE_NOT_EXPOSED");
            out.put("tesseraMainColorRequested", actualMode.tessera);
            out.put("tesseraMainColorActual", false);
            out.put("tesseraMainColorEffective", false);
            out.put("tesseraMainColorCandidates", tesseraAdmitted);
            out.put("tesseraMainColorStableCandidates",
                tesseraWorldStableAdmitted);
            out.put("tesseraMainColorReused", 0L);
            out.put("tesseraMainColorCurrent", tesseraAdmitted);
            out.put("tesseraMainColorPersistentCacheBytes", 0L);
            out.put("tesseraMainColorPerFrameUploadBytes", 0L);
            out.put("tesseraMainColorCurrentReason",
                "CURRENT_VIEW_FORWARD_PBR_NO_SURFACE_RECORD");
            out.put("tesseraMainColorFallbackReason",
                actualMode.tessera
                    ? "R25_FORWARD_PIPELINE_HAS_NO_PERSISTENT_SURFACE_SHADING_RESOLVE"
                    : "NOT_REQUESTED");
            out.put("tesseraStructureActual", tesseraStructureActual);
            out.put("tesseraStructureReusedCommandsTotal",
                tesseraStructureReusedCommands);
            out.put("tesseraStructureAvoidedPrimitivesTotal",
                tesseraStructureAvoidedPrimitives);
            out.put("tesseraStructureBaselineCommandsTotal",
                tesseraStructureBaselineCommands);
            out.put("tesseraLastReason", tesseraLastReason);
            out.put("tesseraReasonHistogram", new JSONObject(tesseraReasonHistogram));
            out.put("unseenAssetCodeChangeRequired", false);
            out.put("assetNamesInfluenceDecision", false);
            out.put("earliestRemovalStage", "Filament::FScene::prepare/Cardinal");
            out.put("conductorDecisionHistogram", new JSONObject()
                .put("NEEDED", needed)
                .put("NOT_NEEDED", notNeeded)
                .put("UNCERTAIN", uncertain)
                .put("SOURCE", representationSource)
                .put("FIELD", representationField)
                .put("SKIP", representationNone));
        } catch (Throwable error) {
            return new Snapshot("{\"schema\":\"" + SCHEMA
                + "\",\"status\":\"SNAPSHOT_FAILED\"}");
        }
        return new Snapshot(out.toString());
    }

    /** Bounded transition snapshot for Gate 1 correctness; never called as per-frame logging. */
    public String correctnessTraceJson(boolean playActive, String collisionOwner,
            boolean groundOwnerAlive, boolean playerGrounded) {
        JSONObject out = new JSONObject();
        JSONArray units = new JSONArray();
        RenderableManager rm = engine.getRenderableManager();
        TransformManager tm = engine.getTransformManager();
        try {
            out.put("schema", "solum.gate1_field_correctness_trace/v1");
            out.put("capturedAtMillis", System.currentTimeMillis());
            out.put("mode", actualMode.name());
            out.put("requestedMode", requestedMode.name());
            out.put("playActive", playActive);
            out.put("lifecycleGeneration", lifecycleGeneration);
            out.put("worldLifecycleGeneration", worldLifecycleGeneration);
            out.put("mappingValidated", positionalMappingValidated);
            out.put("mappingReason", positionalMappingReason);
            out.put("lastActivationStage", lastActivationStage);
            out.put("collisionOwner", safe(collisionOwner));
            out.put("groundOwnerAlive", groundOwnerAlive);
            out.put("playerGrounded", playerGrounded);
            out.put("collisionRepresentationCoupling", false);
            out.put("collisionContract",
                "SolumLandscapeHeightfield_CPU_OWNER_UNCHANGED_BY_FIELD");
            out.put("runtime", new JSONObject(snapshot().toJson()));
            int ordinal = 0;
            for (SolumCanonicalWorkUnitV1 unit : workUnits) {
                JSONObject row = new JSONObject();
                row.put("ordinal", ordinal++);
                row.put("stableWorkUnitId", Long.toUnsignedString(unit.stableId));
                row.put("domain", unit.domain.name());
                row.put("coverageClass", unit.coverageClass);
                row.put("capabilityReason", unit.capabilityReason);
                row.put("workUnitGeneration", unit.packageGeneration);
                row.put("sourceEntityId", unit.sourceEntity);
                row.put("fieldEntityId", unit.fieldEntity);
                row.put("representationSelected", unit.representation.name());
                row.put("sourceVisible", visiblyEnabledEntities.contains(unit.sourceEntity));
                row.put("fieldVisible", visiblyEnabledEntities.contains(unit.fieldEntity));
                row.put("sceneContainsSource",
                    unit.sourceAvailable() && scene.hasEntity(unit.sourceEntity));
                row.put("sceneContainsField",
                    unit.fieldAvailable() && scene.hasEntity(unit.fieldEntity));
                row.put("sourcePrimitiveCount", unit.sourcePrimitiveCount);
                row.put("fieldPrimitiveCount", unit.fieldPrimitiveCount);
                row.put("primitivePartitioned", unit.primitivePartitioned);
                row.put("geometryBufferIdentity",
                    "UNAVAILABLE_FILAMENT_PUBLIC_API_SHARED_INSTANCE_CONTRACT");
                row.put("topology", "GLTF_RENDERABLE_TRIANGLES_CONTRACT");
                row.put("worldBounds", boundsJson(unit));
                row.put("transformRevision", unit.transformRevision);
                row.put("poseRevision", unit.poseRevision);
                row.put("materialRevision", unit.materialRevision);
                row.put("resourceRevision", unit.resourceRevision);
                row.put("skinnedOrDeformed", unit.skinnedOrDeformed);
                if (unit.sourceAvailable() && rm.hasComponent(unit.sourceEntity)) {
                    int sourceRi = rm.getInstance(unit.sourceEntity);
                    row.put("sourceLocalBounds", boxJson(
                        rm.getAxisAlignedBoundingBox(sourceRi, new Box())));
                    row.put("sourceMorphTargetCount", rm.getMorphTargetCount(sourceRi));
                    row.put("sourceInstanceCount", rm.getInstanceCount(sourceRi));
                    row.put("sourceMaterialClass", materialName(rm, sourceRi));
                }
                if (unit.fieldAvailable() && rm.hasComponent(unit.fieldEntity)) {
                    int fieldRi = rm.getInstance(unit.fieldEntity);
                    row.put("fieldLocalBounds", boxJson(
                        rm.getAxisAlignedBoundingBox(fieldRi, new Box())));
                    row.put("fieldMorphTargetCount", rm.getMorphTargetCount(fieldRi));
                    row.put("fieldInstanceCount", rm.getInstanceCount(fieldRi));
                    row.put("fieldMaterialClass", materialName(rm, fieldRi));
                }
                if (unit.sourceAvailable() && tm.hasComponent(unit.sourceEntity)) {
                    int sourceTi = tm.getInstance(unit.sourceEntity);
                    row.put("sourceParentEntity", tm.getParent(sourceTi));
                    row.put("sourceLocalTransform", matrixJson(
                        tm.getTransform(sourceTi, new float[16])));
                    row.put("sourceWorldTransform", matrixJson(
                        tm.getWorldTransform(sourceTi, new float[16])));
                }
                if (unit.fieldAvailable() && tm.hasComponent(unit.fieldEntity)) {
                    int fieldTi = tm.getInstance(unit.fieldEntity);
                    row.put("fieldParentEntity", tm.getParent(fieldTi));
                    row.put("fieldLocalTransform", matrixJson(
                        tm.getTransform(fieldTi, new float[16])));
                    row.put("fieldWorldTransform", matrixJson(
                        tm.getWorldTransform(fieldTi, new float[16])));
                }
                units.put(row);
            }
            out.put("workUnits", units);
        } catch (Exception error) {
            try {
                out.put("traceError", error.getClass().getName() + "_"
                    + safe(error.getMessage()));
            } catch (Throwable ignored) { }
        }
        return out.toString();
    }

    public void release() {
        restoreSourceVisibility();
        try {
            cardinal.requestMode(CardinalManager.MODE_BASELINE_SOURCE, ++generation);
            cardinal.clearDecisions(++decisionRevision);
            ByteBuffer empty = ByteBuffer.allocateDirect(0).order(ByteOrder.nativeOrder());
            cardinal.publishResidents(empty, 0, true);
        } catch (Throwable ignored) { }
        try { scene.removeEntities(fieldInstance.getEntities()); } catch (Throwable ignored) { }
        try { scene.removeEntities(fallbackInstance.getEntities()); } catch (Throwable ignored) { }
        prepared = false;
        residentsPublished = false;
        decisionPayload = null;
        workUnits.clear();
        status = "RELEASED";
    }

    private void publishResidents() {
        String materialValidation = validatePublishedFieldMaterialBindings();
        if (!"OK".equals(materialValidation)) {
            wholeFieldActivationRejected++;
            fieldMaterialBindingStatus = materialValidation;
            throw new IllegalStateException(materialValidation);
        }
        int count = 0;
        for (SolumCanonicalWorkUnitV1 unit : workUnits) {
            if (unit.sourceAvailable()) count++;
            if (unit.fieldAvailable()) count++;
        }
        ByteBuffer payload = ByteBuffer.allocateDirect(
            count * CardinalManager.RESIDENT_RECORD_BYTES).order(ByteOrder.nativeOrder());
        int chunk = 1;
        for (SolumCanonicalWorkUnitV1 unit : workUnits) {
            if (unit.sourceAvailable()) CardinalManager.putResident(
                payload, chunk, unit.sourceEntity,
                CardinalManager.REPRESENTATION_SOURCE, CardinalManager.MATERIAL_SOURCE);
            if (unit.fieldAvailable()) CardinalManager.putResident(
                payload, chunk, unit.fieldEntity, FIELD_CARDINAL_SLOT, FIELD_MATERIAL_SLOT);
            chunk++;
        }
        payload.flip();
        if (!cardinal.publishResidents(payload, count, true)) {
            throw new IllegalStateException("unified_cardinal_residents_publish_failed");
        }
        residentsPublished = true;
    }

    private void putDecision(ByteBuffer payload, int chunk,
            SolumCanonicalWorkUnitV1 unit, long publishedGeneration) {
        boolean skip = unit.representation == SolumCanonicalWorkUnitV1.Representation.NONE;
        boolean occlusionSkip = skip && unit.decisionReason.startsWith(
            "PROVEN_OCCLUDED_INSIDE_FRUSTUM");
        boolean field = unit.representation == SolumCanonicalWorkUnitV1.Representation.FIELD;
        int selected = skip ? 0 : field ? unit.fieldEntity : unit.sourceEntity;
        int representation = skip ? CardinalManager.REPRESENTATION_SKIP
            : field ? FIELD_CARDINAL_SLOT : CardinalManager.REPRESENTATION_SOURCE;
        int material = field ? FIELD_MATERIAL_SLOT : CardinalManager.MATERIAL_SOURCE;
        // R25 has no separate occlusion visibility enum. Cardinal's selected SKIP representation
        // is the authoritative execution gate; keep the old frustum visibility wire only for an
        // actual frustum proof so native telemetry cannot relabel terrain occlusion as frustum.
        int visibility = skip && !occlusionSkip
            ? CardinalManager.VISIBILITY_PROVEN_OUTSIDE_FRUSTUM
            : occlusionSkip ? CardinalManager.VISIBILITY_RENDER
            : unit.necessity == SolumCanonicalWorkUnitV1.Necessity.UNCERTAIN
                ? CardinalManager.VISIBILITY_UNCERTAIN
                : CardinalManager.VISIBILITY_RENDER;
        int flags = unit.skinnedOrDeformed ? 0 : CardinalManager.FLAG_STRUCTURE_STATIC_SAFE;
        flags |= MAIN_CONSUMER_SCOPED_FLAG;
        int sourcePrimitives = Math.max(0, unit.sourcePrimitiveCount);
        int selectedPrimitives = skip ? 0 : field
            ? unit.fieldPrimitiveCount : sourcePrimitives;
        CardinalManager.putDecision(payload, chunk,
            unit.sourceEntity, unit.fieldEntity, 0, 0, selected,
            representation, material, visibility, flags,
            unit.resourceRevision + unit.transformRevision + unit.poseRevision
                + unit.materialRevision + unit.packageGeneration,
            publishedGeneration, 1.0f,
            unit.center(0), unit.center(1), unit.center(2),
            unit.extent(0), unit.extent(1), unit.extent(2),
            0, sourcePrimitives, selectedPrimitives);
    }

    /** Revalidates the precomputed stable structural join before candidate Scene admission. */
    private boolean validateSharedInstanceContract() {
        entityBindings.clear();
        if (fieldInstance.getAsset() == null
                || fieldInstance.getAsset() != fallbackInstance.getAsset()) {
            positionalMappingReason = "CANDIDATE_ASSET_OWNER_MISMATCH";
            return false;
        }
        if (mappedFieldEntitiesBySourceOrdinal.length != sourceEntities.length
                || mappedFallbackEntitiesBySourceOrdinal.length != sourceEntities.length) {
            positionalMappingReason = "STRUCTURAL_MAPPING_COUNT_MISMATCH_"
                + sourceEntities.length + "_"
                + mappedFieldEntitiesBySourceOrdinal.length + "_"
                + mappedFallbackEntitiesBySourceOrdinal.length;
            return false;
        }
        TransformManager tm = engine.getTransformManager();
        RenderableManager rm = engine.getRenderableManager();
        Map<Integer, Integer> sourceOrdinals = entityOrdinals(sourceEntities);
        Set<Integer> fieldMembers = new HashSet<>();
        Set<Integer> fallbackMembers = new HashSet<>();
        for (int entity : fieldEntities) fieldMembers.add(entity);
        for (int entity : fallbackEntities) fallbackMembers.add(entity);
        int mapped = 0;
        int mappedRenderables = 0;
        for (int ordinal = 0; ordinal < sourceEntities.length; ordinal++) {
            int source = sourceEntities[ordinal];
            int field = mappedFieldEntitiesBySourceOrdinal[ordinal];
            int fallback = mappedFallbackEntitiesBySourceOrdinal[ordinal];
            if (field == 0 && fallback == 0) continue;
            if (field == 0 || fallback == 0 || !fieldMembers.contains(field)
                    || !fallbackMembers.contains(fallback)) {
                positionalMappingReason = "STRUCTURAL_MAPPING_HANDLE_INVALID_AT_" + ordinal;
                return false;
            }
            boolean sourceTransform = tm.hasComponent(source);
            boolean fieldTransform = tm.hasComponent(field);
            boolean fallbackTransform = tm.hasComponent(fallback);
            if (sourceTransform != fieldTransform || sourceTransform != fallbackTransform) {
                positionalMappingReason = "STRUCTURAL_TRANSFORM_COMPONENT_MISMATCH_AT_"
                    + ordinal;
                return false;
            }
            if (sourceTransform) {
                int sourceTi = tm.getInstance(source);
                int fieldTi = tm.getInstance(field);
                int fallbackTi = tm.getInstance(fallback);
                int sourceParentOrdinal = parentOrdinal(
                    tm.getParent(sourceTi), sourceOrdinals);
                if (sourceParentOrdinal >= 0) {
                    int expectedFieldParent = mappedFieldEntitiesBySourceOrdinal[
                        sourceParentOrdinal];
                    int expectedFallbackParent = mappedFallbackEntitiesBySourceOrdinal[
                        sourceParentOrdinal];
                    if (expectedFieldParent == 0 || expectedFallbackParent == 0
                            || tm.getParent(fieldTi) != expectedFieldParent
                            || tm.getParent(fallbackTi) != expectedFallbackParent) {
                        positionalMappingReason = "STRUCTURAL_PARENT_MISMATCH_AT_" + ordinal;
                        return false;
                    }
                }
                // Source local transforms are legitimately mutable (PLAY, unit-cube root,
                // animation). The two freshly-created candidate instances must still agree;
                // source parity is validated after sync using current world transforms.
                tm.getTransform(fieldTi, transformScratch);
                tm.getTransform(fallbackTi, comparisonTransformScratch);
                if (!sameMatrix(transformScratch, comparisonTransformScratch)) {
                    positionalMappingReason = "STRUCTURAL_CANDIDATE_TRANSFORM_MISMATCH_AT_"
                        + ordinal;
                    return false;
                }
            }
            boolean sourceRenderable = rm.hasComponent(source);
            boolean fieldRenderable = rm.hasComponent(field);
            boolean fallbackRenderable = rm.hasComponent(fallback);
            if (sourceRenderable != fieldRenderable
                    || sourceRenderable != fallbackRenderable) {
                positionalMappingReason = "STRUCTURAL_RENDERABLE_COMPONENT_MISMATCH_AT_"
                    + ordinal;
                return false;
            }
            if (sourceRenderable) {
                int sourceRi = rm.getInstance(source);
                int fieldRi = rm.getInstance(field);
                int fallbackRi = rm.getInstance(fallback);
                int primitiveCount = rm.getPrimitiveCount(sourceRi);
                if (primitiveCount != rm.getPrimitiveCount(fieldRi)
                        || primitiveCount != rm.getPrimitiveCount(fallbackRi)) {
                    positionalMappingReason = "STRUCTURAL_PRIMITIVE_COUNT_MISMATCH_AT_"
                        + ordinal;
                    return false;
                }
                if (rm.getInstanceCount(sourceRi) != rm.getInstanceCount(fieldRi)
                        || rm.getInstanceCount(sourceRi) != rm.getInstanceCount(fallbackRi)
                        || rm.getMorphTargetCount(sourceRi) != rm.getMorphTargetCount(fieldRi)
                        || rm.getMorphTargetCount(sourceRi)
                            != rm.getMorphTargetCount(fallbackRi)) {
                    positionalMappingReason = "STRUCTURAL_DEFORM_OR_INSTANCE_MISMATCH_AT_"
                        + ordinal;
                    return false;
                }
                if (!sameBounds(rm.getAxisAlignedBoundingBox(sourceRi, new Box()),
                        rm.getAxisAlignedBoundingBox(fieldRi, new Box()))
                        || !sameBounds(rm.getAxisAlignedBoundingBox(sourceRi, new Box()),
                            rm.getAxisAlignedBoundingBox(fallbackRi, new Box()))) {
                    positionalMappingReason = "STRUCTURAL_LOCAL_BOUNDS_MISMATCH_AT_"
                        + ordinal;
                    return false;
                }
                for (int primitive = 0; primitive < primitiveCount; primitive++) {
                    if (!rm.getEnabledAttributesAt(sourceRi, primitive).equals(
                            rm.getEnabledAttributesAt(fieldRi, primitive))
                            || !rm.getEnabledAttributesAt(sourceRi, primitive).equals(
                                rm.getEnabledAttributesAt(fallbackRi, primitive))) {
                        positionalMappingReason = "STRUCTURAL_VERTEX_ATTRIBUTE_MISMATCH_AT_"
                            + ordinal + "_" + primitive;
                        return false;
                    }
                }
                mappedRenderables++;
            }
            entityBindings.add(new EntityBinding(ordinal, source, field, fallback));
            mapped++;
        }
        if (mappedRenderables == 0) {
            positionalMappingReason = "NO_STRUCTURALLY_MAPPED_RENDERABLES";
            return false;
        }
        positionalMappingReason = mapped == sourceEntities.length
            ? "VALIDATED_STABLE_STRUCTURAL_MAPPING_FULL"
            : "VALIDATED_STABLE_STRUCTURAL_MAPPING_PARTIAL_LOCAL_SOURCE_"
                + mapped + "_OF_" + sourceEntities.length;
        return true;
    }

    private String validateActivation(Mode mode) {
        if (mode == null || !mode.field) return "MODE_NOT_FIELD";
        if (!residentsPublished || decisionPayload == null) return "RESIDENTS_NOT_READY";
        String materialValidation = validatePublishedFieldMaterialBindings();
        if (!"OK".equals(materialValidation)) return materialValidation;
        RenderableManager rm = engine.getRenderableManager();
        TransformManager tm = engine.getTransformManager();
        if (positionalMappingValidated) {
            for (EntityBinding binding : entityBindings) {
                int sourceTi = tm.getInstance(binding.sourceEntity);
                int fieldTi = tm.getInstance(binding.fieldEntity);
                int fallbackTi = tm.getInstance(binding.fallbackEntity);
                if (sourceTi == 0 || fieldTi == 0 || fallbackTi == 0) {
                    return "TRANSFORM_HANDLE_INVALID_" + binding.ordinal;
                }
                tm.getWorldTransform(sourceTi, worldTransformScratch);
                tm.getWorldTransform(fieldTi, comparisonTransformScratch);
                if (!sameMatrix(worldTransformScratch, comparisonTransformScratch)) {
                    return "FIELD_WORLD_TRANSFORM_MISMATCH_" + binding.ordinal;
                }
                tm.getWorldTransform(fallbackTi, comparisonTransformScratch);
                if (!sameMatrix(worldTransformScratch, comparisonTransformScratch)) {
                    return "FALLBACK_WORLD_TRANSFORM_MISMATCH_" + binding.ordinal;
                }
            }
        }
        for (SolumCanonicalWorkUnitV1 unit : workUnits) {
            if (unit.packageGeneration != lifecycleGeneration) {
                return "STALE_GENERATION_" + unit.packageGeneration + "_EXPECTED_"
                    + lifecycleGeneration;
            }
            if (!unit.sourceAvailable() || !rm.hasComponent(unit.sourceEntity)
                    || !scene.hasEntity(unit.sourceEntity)) {
                return "SOURCE_HANDLE_OR_SCENE_INVALID_" + unit.stableId;
            }
            if (unit.fieldAvailable() && (!rm.hasComponent(unit.fieldEntity)
                    || !scene.hasEntity(unit.fieldEntity))) {
                return "FIELD_HANDLE_OR_SCENE_INVALID_" + unit.stableId;
            }
        }
        return "OK";
    }

    private String validatePublishedFieldMaterialBindings() {
        if (declaredFieldWorkUnits != boundFieldWorkUnits
                || declaredFieldPrimitives != boundFieldPrimitives) {
            return "DECLARED_FIELD_BOUND_MISMATCH_"
                + declaredFieldWorkUnits + "_" + boundFieldWorkUnits + "_"
                + declaredFieldPrimitives + "_" + boundFieldPrimitives;
        }
        RenderableManager rm = engine.getRenderableManager();
        long validatedUnits = 0L;
        long validatedPrimitives = 0L;
        for (SolumCanonicalWorkUnitV1 unit : workUnits) {
            if (!unit.fieldAvailable()) continue;
            int instance = rm.getInstance(unit.fieldEntity);
            if (instance == 0) {
                return "FIELD_MATERIAL_RENDERABLE_MISSING_" + unit.stableId;
            }
            int slots = rm.getPrimitiveCount(instance);
            if (slots <= 0) {
                return "FIELD_MATERIAL_SLOT_MISSING_" + unit.stableId;
            }
            for (int primitive = 0; primitive < slots; primitive++) {
                MaterialInstance material = rm.getMaterialInstanceAt(instance, primitive);
                // Mixed primitive candidates may have locally-cleared SOURCE slots. Every slot
                // that remains in a published FIELD WorkUnit must still be a real Field owner.
                if (material != null && !isRealFieldMaterial(material)
                        && !diagnosticExactCloneCanary) {
                    return "FIELD_ACTUAL_MATERIAL_SOURCE_" + unit.stableId
                        + "_SLOT_" + primitive + "_" + materialOwnerName(material);
                }
            }
            validatedUnits++;
            validatedPrimitives += unit.fieldPrimitiveCount;
        }
        if (validatedUnits != boundFieldWorkUnits
                || validatedPrimitives != boundFieldPrimitives) {
            return "BOUND_FIELD_REVALIDATION_MISMATCH_"
                + validatedUnits + "_" + boundFieldWorkUnits + "_"
                + validatedPrimitives + "_" + boundFieldPrimitives;
        }
        return "OK";
    }

    private static boolean isRealFieldMaterialAt(
            RenderableManager manager, int instance, int primitive) {
        if (manager == null || instance == 0 || primitive < 0
                || primitive >= manager.getPrimitiveCount(instance)) return false;
        try {
            return isRealFieldMaterial(
                manager.getMaterialInstanceAt(instance, primitive));
        } catch (Throwable ignored) {
            return false;
        }
    }

    private boolean isAcceptedFieldMaterialAt(
            RenderableManager manager, int instance, int primitive) {
        if (isRealFieldMaterialAt(manager, instance, primitive)) return true;
        if (!diagnosticExactCloneCanary || manager == null || instance == 0
                || primitive < 0 || primitive >= manager.getPrimitiveCount(instance)) return false;
        try {
            MaterialInstance material=manager.getMaterialInstanceAt(instance,primitive);
            return material!=null && material.getMaterial()!=null;
        } catch (Throwable ignored) { return false; }
    }

    private static boolean isRealFieldMaterial(MaterialInstance instance) {
        if (instance == null || instance.getMaterial() == null) return false;
        String name = instance.getMaterial().getName();
        return name != null && name.startsWith("SolumSensusMidHq");
    }

    private static String materialOwnerName(MaterialInstance instance) {
        try {
            Material owner = instance == null ? null : instance.getMaterial();
            return owner == null ? "NONE" : safe(owner.getName());
        } catch (Throwable error) {
            return "UNAVAILABLE_" + error.getClass().getSimpleName();
        }
    }

    private SolumCanonicalWorkUnitV1 sourceOnlyCopy(
            SolumCanonicalWorkUnitV1 unit, String reason) {
        Box bounds = unit.boundsValid() ? new Box(
            unit.center(0), unit.center(1), unit.center(2),
            unit.extent(0), unit.extent(1), unit.extent(2)) : null;
        SolumCanonicalWorkUnitV1 source = new SolumCanonicalWorkUnitV1(
            unit.stableId, SolumCanonicalWorkUnitV1.Domain.SOURCE_ONLY,
            unit.sourceEntity, 0, unit.sourcePrimitiveCount, 0,
            unit.skinnedOrDeformed, false, "UNSUPPORTED_LOCAL_SOURCE",
            reason, lifecycleGeneration, bounds);
        source.poseRevision = unit.poseRevision;
        source.materialRevision = unit.materialRevision;
        source.resourceRevision = unit.resourceRevision;
        return source;
    }

    private boolean publishInitialCurrentDecisions(Mode mode) {
        ByteBuffer payload = decisionPayload;
        if (payload == null || payload.capacity()
                < workUnits.size() * CardinalManager.DECISION_RECORD_BYTES) return false;
        payload.clear();
        for (SolumCanonicalWorkUnitV1 unit : workUnits) {
            unit.necessity = SolumCanonicalWorkUnitV1.Necessity.NEEDED;
            unit.tesseraResult = SolumCanonicalWorkUnitV1.TesseraResult.CURRENT;
            unit.decisionReason = "ACTIVATION_CURRENT_VALIDATED";
        }
        return publishEvaluatedDecisions(mode,payload);
    }

    /** Evaluators report facts. Only the existing shared Conductor chooses a final path.
     * This adapter has no local cost ranking and cannot reinterpret a typed REUSE as a draw.
     */
    private boolean publishEvaluatedDecisions(Mode mode, ByteBuffer payload) {
        if (!cardinalMainConsumerExtensionAvailable()) {
            throw new IllegalStateException("MAIN_CONSUMER_EXTENSION_UNAVAILABLE_SOURCE");
        }
        long inputGeneration = SolumCanonicalWorkUnitV1.nextTypedRevision(decisionRevision);
        int rows = workUnits.size()*2;
        WorkUnitInput[] inputs = new WorkUnitInput[rows];
        SensusEvaluation[] sensus = new SensusEvaluation[rows];
        FieldEvaluation[] field = new FieldEvaluation[rows];
        TesseraEvaluation[] tessera = new TesseraEvaluation[rows];
        for (int i=0;i<workUnits.size();i++) {
            SolumCanonicalWorkUnitV1 unit=workUnits.get(i);
            RevisionVector revisions=unit.typedRevisions();
            for (Consumer consumer : Consumer.values()) {
                int row=2*i+consumer.ordinal();
                boolean main=consumer==Consumer.MAIN_VIEW;
                boolean canary=main && diagnosticFieldCostUnits.contains(unit.stableId);
                PhysicalCost sourceCost=canary ? diagnosticCost(2.0,"SOURCE")
                    : PhysicalCost.UNKNOWN;
                inputs[row]=new WorkUnitInput(unit.stableId,unit.worldId,unit.regionId,
                    unit.cellId,unit.fieldBlockId,unit.sourceEntity,main?unit.fieldEntity:0,
                    unit.sourcePrimitiveCount,main?unit.fieldPrimitiveCount:0,
                    unit.capabilityMask,unit.coverageClass,unit.skinnedOrDeformed,revisions,
                    consumer,sourceCost);
                long sensusStarted=System.nanoTime();
                SensusState need=main && mode.sensus
                    ? unit.necessity==SolumCanonicalWorkUnitV1.Necessity.NOT_NEEDED
                        ? SensusState.PROVEN_SKIP
                        : unit.necessity==SolumCanonicalWorkUnitV1.Necessity.UNCERTAIN
                            ? SensusState.UNCERTAIN:SensusState.NEED
                    : SensusState.NEED;
                sensus[row]=new SensusEvaluation(inputGeneration,unit.stableId,need,
                    unit.transformRevision,unit.cameraRevision,1L,
                    main?unit.decisionReason:"SHADOW_SOURCE_UNCERTIFIED_ALTERNATE",
                    ReasonCode.NONE,consumer);
                sensusEvaluationNanos += Math.max(0L,System.nanoTime()-sensusStarted);
                long fieldStarted=System.nanoTime();
                FieldCandidate[] alternatives=main && mode.field && unit.fieldAvailable()
                    ? new FieldCandidate[]{new FieldCandidate(FieldState.AVAILABLE_EQUIVALENT,
                        unit.fieldEntity,unit.fieldPrimitiveCount,STABLE_SURFACE_MATERIAL_TRUTH,
                        revisions,ReasonCode.NONE,canary?diagnosticCost(1.0,"FIELD")
                            :PhysicalCost.UNKNOWN)}:null;
                field[row]=new FieldEvaluation(inputGeneration,unit.stableId,alternatives,
                    main?ReasonCode.NONE:ReasonCode.SHADOW_REP_UNCERTIFIED,consumer);
                fieldEvaluationNanos += Math.max(0L,System.nanoTime()-fieldStarted);
                // Native Structure has its own presented reuse receipt. No Main/Shadow result
                // handle/executor exists here; never label an ordinary draw as GPU REUSE.
                long tesseraStarted=System.nanoTime();
                tessera[row]=new TesseraEvaluation(inputGeneration,unit.stableId,
                    TesseraState.CURRENT,null,revisions,0L,0L,0L,
                    ReasonCode.REUSE_EXECUTOR_UNAVAILABLE,consumer,PhysicalCost.UNKNOWN,false,0);
                tesseraEvaluationNanos += Math.max(0L,System.nanoTime()-tesseraStarted);
            }
        }
        InputSnapshot input=new InputSnapshot(inputGeneration,inputs);
        DecisionGeneration built=conductor.buildAndPublishUnifiedDecision(input,
            new EvaluationBundle(inputGeneration,sensus,field,tessera),
            mode==Mode.SOURCE?RequestedMode.BASELINE_SOURCE:RequestedMode.UNIFIED_TYPED);
        DecisionGeneration chosen=conductor.consumeUnifiedDecision();
        if (chosen!=built || chosen.size()!=rows || !chosen.healthy) {
            throw new IllegalStateException("UNIFIED_GENERATION_MIXED_SOURCE");
        }
        long payloadStarted=System.nanoTime();
        payload.clear();
        representationSource=representationField=representationNone=0;
        primitivesExecuted=primitivesRemoved=commandsRemoved=0;
        for (int i=0;i<workUnits.size();i++) {
            SolumCanonicalWorkUnitV1 unit=workUnits.get(i);
            WorkUnitDecision main=chosen.get(2*i),shadow=chosen.get(2*i+1);
            if (main.canonicalWorkUnitId!=unit.stableId || shadow.canonicalWorkUnitId!=unit.stableId
                    || main.consumer!=Consumer.MAIN_VIEW || shadow.consumer!=Consumer.SHADOW
                    || shadow.representation!=Representation.SOURCE || shadow.reuse!=Reuse.CURRENT
                    || shadow.admission!=Admission.ADMIT || shadow.selectedHandle!=unit.sourceEntity
                    || main.reuse!=Reuse.CURRENT || main.resultHandle!=0L
                    || main.dualPath()) {
                throw new IllegalStateException("UNIFIED_EXECUTOR_CONTRACT_SOURCE");
            }
            boolean skip=main.admission==Admission.PROVEN_SKIP;
            boolean alternate=main.representation==Representation.FIELD;
            if (!skip && main.selectedHandle!=(alternate?unit.fieldEntity:unit.sourceEntity)) {
                throw new IllegalStateException("UNIFIED_HANDLE_MISMATCH_SOURCE");
            }
            unit.representation=skip?SolumCanonicalWorkUnitV1.Representation.NONE
                :alternate?SolumCanonicalWorkUnitV1.Representation.FIELD
                :SolumCanonicalWorkUnitV1.Representation.SOURCE;
            unit.tesseraResult=SolumCanonicalWorkUnitV1.TesseraResult.CURRENT;
            if (skip) { representationNone++; commandsRemoved++; primitivesRemoved+=main.sourcePrimitives; }
            else {
                if (alternate) representationField++; else representationSource++;
                primitivesExecuted+=main.selectedPrimitives;
                unit.necessity=main.reason==ReasonCode.UNCERTAIN_FAIL_CLOSED_RENDER
                    ?SolumCanonicalWorkUnitV1.Necessity.UNCERTAIN
                    :SolumCanonicalWorkUnitV1.Necessity.NEEDED;
                unit.decisionReason=main.reason.name();
            }
            putDecision(payload,i+1,unit,chosen.publishedGeneration);
        }
        long logicalFingerprint=0xcbf29ce484222325L;
        for (int row=0;row<chosen.size();row++) {
            WorkUnitDecision decision=chosen.get(row);
            logicalFingerprint=mix(logicalFingerprint,decision.canonicalWorkUnitId);
            logicalFingerprint=mix(logicalFingerprint,decision.consumer.ordinal());
            logicalFingerprint=mix(logicalFingerprint,decision.admission.ordinal());
            logicalFingerprint=mix(logicalFingerprint,decision.representation.ordinal());
            logicalFingerprint=mix(logicalFingerprint,decision.reuse.ordinal());
            logicalFingerprint=mix(logicalFingerprint,decision.selectedHandle);
            logicalFingerprint=mix(logicalFingerprint,decision.reason.ordinal());
        }
        if (logicalFingerprint==lastLogicalDecisionFingerprint) redundantDecisionPublications++;
        else logicalDecisionChanges++;
        lastLogicalDecisionFingerprint=logicalFingerprint;
        payload.flip();
        decisionPayloadBuildNanos += Math.max(0L,System.nanoTime()-payloadStarted);
        decisionRevision=chosen.publishedGeneration;
        long nativePublishStarted=System.nanoTime();
        boolean nativePublished=cardinal.publishDecisions(
            payload,workUnits.size(),decisionRevision,true);
        nativeDecisionPublishNanos += Math.max(0L,System.nanoTime()-nativePublishStarted);
        if (!nativePublished) return false;
        submittedDecision=chosen;
        unifiedNativePublishes++;
        return true;
    }

    private static PhysicalCost diagnosticCost(double currentMs,String path) {
        return new PhysicalCost(0.0,0.0,0.0,currentMs,0.0,0.0,0.0,0.0,
            120L,40L,"DIAGNOSTIC_CANARY_ONLY",path+"_NOT_PERFORMANCE_EVIDENCE");
    }

    private void observeUnifiedPresented() {
        if (submittedDecision==null || actualMode==Mode.SOURCE) return;
        CardinalManager.Readback receipt=cardinal.getReadback();
        if (receipt.presentedDecisionBufferRevision==submittedDecision.publishedGeneration
                && receipt.presentedModeRevision==receipt.modeRevision
                && receipt.actualMode!=CardinalManager.MODE_BASELINE_SOURCE
                && conductor.recordUnifiedPresented(receipt.presentedDecisionBufferRevision,
                    submittedDecision.actualMode)) {
            unifiedPresentedMatches++;
            lastObservedPresentedDecisionGeneration =
                receipt.presentedDecisionBufferRevision;
        }
    }

    public String unifiedDecisionReadbackJson() {
        observeUnifiedPresented();
        try {
            JSONObject mainCounts = new JSONObject(), shadowCounts = new JSONObject(), reasons = new JSONObject();
            long intrinsicHash = 0xcbf29ce484222325L;
            for (SolumCanonicalWorkUnitV1 unit : workUnits) {
                intrinsicHash = (intrinsicHash ^ unit.stableId) * 0x100000001b3L;
                intrinsicHash = (intrinsicHash ^ unit.geometryRevision) * 0x100000001b3L;
                intrinsicHash = (intrinsicHash ^ unit.materialRevision) * 0x100000001b3L;
                intrinsicHash = (intrinsicHash ^ unit.resourceRevision) * 0x100000001b3L;
            }
            int dualPaths = 0;
            if (submittedDecision != null) for (int i=0;i<submittedDecision.size();i++) {
                WorkUnitDecision row = submittedDecision.get(i);
                JSONObject counts = row.consumer == Consumer.MAIN_VIEW ? mainCounts : shadowCounts;
                String key = row.admission == Admission.PROVEN_SKIP ? "SKIP"
                    : row.reuse == Reuse.REUSE ? "REUSE" : row.representation.name();
                counts.put(key, counts.optInt(key)+1);
                reasons.put(row.reason.name(), reasons.optInt(row.reason.name())+1);
                if (row.dualPath()) dualPaths++;
            }
            return new JSONObject(conductor.unifiedReadbackJson())
                .put("decisionOwner","SolumSensusConductor")
                .put("cameraRevision",cameraRevision)
                .put("intrinsicRevisionHash",Long.toHexString(intrinsicHash))
                .put("mainDecisionCounts",mainCounts).put("shadowDecisionCounts",shadowCounts)
                .put("decisionReasonCounts",reasons).put("decisionDualPathCount",dualPaths)
                .put("submittedDecisionActive",submittedDecision!=null)
                .put("workUnitConsumerRows",workUnits.size()*2)
                .put("nativePublications",unifiedNativePublishes)
                .put("nativePresentedMatches",unifiedPresentedMatches)
                .put("mainShadowReuseExecutor","NOT_APPLICABLE_NO_PHYSICAL_EXECUTOR")
                .put("liveCostCalibration","UNKNOWN_SOURCE_SELECTED")
                .put("duplicateExecutionMeasured",false).toString();
        } catch (Exception error) { throw new IllegalStateException(error); }
    }

    private static Map<Integer, Integer> entityOrdinals(int[] entities) {
        Map<Integer, Integer> result = new HashMap<>();
        for (int ordinal = 0; ordinal < entities.length; ordinal++) {
            result.put(entities[ordinal], ordinal);
        }
        return result;
    }

    private static int parentOrdinal(int parentEntity, Map<Integer, Integer> ordinals) {
        if (parentEntity == 0) return -1;
        Integer ordinal = ordinals.get(parentEntity);
        return ordinal == null ? -2 : ordinal;
    }

    private static boolean sameBounds(Box left, Box right) {
        if (left == null || right == null) return left == right;
        float[] lc = left.getCenter();
        float[] rc = right.getCenter();
        float[] le = left.getHalfExtent();
        float[] re = right.getHalfExtent();
        for (int axis = 0; axis < 3; axis++) {
            float scale = Math.max(1.0f, Math.max(Math.abs(lc[axis]), Math.abs(rc[axis])));
            if (Math.abs(lc[axis] - rc[axis]) > 1.0e-4f * scale) return false;
            scale = Math.max(1.0f, Math.max(Math.abs(le[axis]), Math.abs(re[axis])));
            if (Math.abs(le[axis] - re[axis]) > 1.0e-4f * scale) return false;
        }
        return true;
    }

    private static boolean sameMatrix(float[] left, float[] right) {
        if (left == null || right == null || left.length < 16 || right.length < 16) {
            return false;
        }
        for (int index = 0; index < 16; index++) {
            float scale = Math.max(1.0f,
                Math.max(Math.abs(left[index]), Math.abs(right[index])));
            if (!Float.isFinite(left[index]) || !Float.isFinite(right[index])
                    || Math.abs(left[index] - right[index]) > 1.0e-4f * scale) {
                return false;
            }
        }
        return true;
    }

    private Box currentWorldBounds(int entity, int renderableInstance) {
        RenderableManager rm = engine.getRenderableManager();
        TransformManager tm = engine.getTransformManager();
        Box local = rm.getAxisAlignedBoundingBox(renderableInstance, new Box());
        int transform = tm.getInstance(entity);
        if (transform == 0) return null;
        tm.getWorldTransform(transform, worldTransformScratch);
        float[] c = local.getCenter();
        float[] e = local.getHalfExtent();
        float x = worldTransformScratch[0] * c[0] + worldTransformScratch[4] * c[1]
            + worldTransformScratch[8] * c[2] + worldTransformScratch[12];
        float y = worldTransformScratch[1] * c[0] + worldTransformScratch[5] * c[1]
            + worldTransformScratch[9] * c[2] + worldTransformScratch[13];
        float z = worldTransformScratch[2] * c[0] + worldTransformScratch[6] * c[1]
            + worldTransformScratch[10] * c[2] + worldTransformScratch[14];
        float ex = Math.abs(worldTransformScratch[0]) * e[0]
            + Math.abs(worldTransformScratch[4]) * e[1]
            + Math.abs(worldTransformScratch[8]) * e[2];
        float ey = Math.abs(worldTransformScratch[1]) * e[0]
            + Math.abs(worldTransformScratch[5]) * e[1]
            + Math.abs(worldTransformScratch[9]) * e[2];
        float ez = Math.abs(worldTransformScratch[2]) * e[0]
            + Math.abs(worldTransformScratch[6]) * e[1]
            + Math.abs(worldTransformScratch[10]) * e[2];
        return new Box(x, y, z, ex, ey, ez);
    }

    private long currentWorldTransformFingerprint(int entity) {
        TransformManager tm = engine.getTransformManager();
        int transform = tm.getInstance(entity);
        if (transform == 0) return 0L;
        tm.getWorldTransform(transform, worldTransformScratch);
        long hash = 0xcbf29ce484222325L;
        for (float value : worldTransformScratch) hash = mix(hash, Float.floatToIntBits(value));
        return hash;
    }

    private void collectRenderables(FilamentInstance instance, List<Integer> sink) {
        RenderableManager rm = engine.getRenderableManager();
        for (int entity : instance.getEntities()) {
            if (rm.hasComponent(entity)) sink.add(entity);
        }
    }

    private void setInstanceRenderablesVisible(
            FilamentInstance instance, boolean visible, List<Integer> sink) {
        RenderableManager rm = engine.getRenderableManager();
        for (int entity : instance.getEntities()) {
            if (!rm.hasComponent(entity)) continue;
            sink.add(entity);
            setRenderableVisible(entity, visible);
        }
    }

    private void restoreSourceVisibility() {
        if (submittedDecision != null) {
            conductor.releaseUnifiedDecision(submittedDecision.publishedGeneration);
        }
        submittedDecision = null;
        lastEvaluatedInputFingerprint = Long.MIN_VALUE;
        lastObservedPresentedDecisionGeneration = 0L;
        if (cardinal != null) {
            cardinal.requestMode(CardinalManager.MODE_BASELINE_SOURCE, ++generation);
            cardinal.clearDecisions(++decisionRevision);
        }
        for (int entity : sourceRenderables) setRenderableVisible(entity, true);
        for (int entity : fieldRenderables) setRenderableVisible(entity, false);
        for (int entity : fallbackRenderables) setRenderableVisible(entity, false);
        // Vegetation pairs are not part of the glTF shared-instance lists. Restore their exact
        // SOURCE member explicitly; generic mixed-primitive fallback clones remain controlled by
        // the lists above and must not be exposed beside the original source entity.
        for (SolumCanonicalWorkUnitV1 unit : workUnits) {
            if (unit.domain != SolumCanonicalWorkUnitV1.Domain.VEGETATION) continue;
            if (unit.sourceAvailable()) setRenderableVisible(unit.sourceEntity, true);
            if (unit.fieldAvailable()) setRenderableVisible(unit.fieldEntity, false);
        }
        actualMode = Mode.SOURCE;
        resetFrameCounters();
    }

    private void exposeValidatedRepresentations() {
        // Start from a known hidden candidate state. This is intentionally not the inverse of
        // restoreSourceVisibility(): only WorkUnit-owned handles may become executable.
        for (int entity : sourceRenderables) setRenderableVisible(entity, true);
        for (int entity : fieldRenderables) setRenderableVisible(entity, false);
        for (int entity : fallbackRenderables) setRenderableVisible(entity, false);
        for (SolumCanonicalWorkUnitV1 unit : workUnits) {
            if (unit.sourceAvailable()) setRenderableVisible(unit.sourceEntity, true);
            if (unit.fieldAvailable()) setRenderableVisible(unit.fieldEntity, true);
        }
    }

    private void setRenderableVisible(int entity, boolean visible) {
        if (entity == 0) return;
        RenderableManager rm = engine.getRenderableManager();
        int instance = rm.getInstance(entity);
        if (instance != 0) {
            rm.setLayerMask(instance, 0xff, visible ? 0x01 : 0x00);
            if (visible) visiblyEnabledEntities.add(entity);
            else visiblyEnabledEntities.remove(entity);
        }
    }

    private void resetFrameCounters() {
        considered = needed = notNeeded = uncertain = 0L;
        representationSource = representationField = representationNone = 0L;
        duplicateExecutions = commandsRemoved = primitivesRemoved = 0L;
        primitivesConsidered = primitivesExecuted = 0L;
        outsideFrustum = occludedInsideFrustum = occlusionUncertain = 0L;
        occludedCommands = occludedPrimitives = occludedProjectedCoverageCells = 0L;
        occlusionPrepareNanosLast = occlusionClassifyNanosLast = 0L;
        occlusionClassificationsLast = 0L;
    }

    private void resetTesseraCounters() {
        tesseraAdmitted = tesseraReuse = tesseraCurrent = 0L;
        tesseraInvalidations = staleRejected = 0L;
        tesseraWorldStableAdmitted = tesseraWorldStableReuse = 0L;
        tesseraWorldStableCurrent = tesseraDynamicDeltaCurrent = 0L;
        tesseraCurrentViewFrames = 0L;
        tesseraStructureReusedCommands = tesseraStructureAvoidedPrimitives = 0L;
        tesseraStructureBaselineCommands = 0L;
        tesseraStructureActual = false;
        tesseraLastReason = "not_observed";
        tesseraReasonHistogram.clear();
    }

    private void resetOcclusionStageCounters() {
        occlusionFramesTotal = occlusionDepthAvailableFramesTotal = 0L;
        occlusionPrepareNanosTotal = occlusionClassifyNanosTotal = 0L;
        occlusionClassificationsTotal = 0L;
        outsideFrustumTotal = occludedInsideFrustumTotal = 0L;
        occlusionUncertainTotal = 0L;
        occludedCommandsTotal = occludedPrimitivesTotal = 0L;
        occludedProjectedCoverageCellsTotal = 0L;
    }

    private static String cardinalFallbackReasonName(int reason) {
        switch (reason) {
            case 0: return "NONE_OR_HISTORY_SEED";
            case 1: return "MISSING_DECISION_BUFFER";
            case 2: return "INVALID_RECORD";
            case 3: return "DUPLICATE_ENTITY";
            case 4: return "MISSING_SELECTED_HANDLE";
            case 5: return "SELECTED_HANDLE_TIER_MISMATCH";
            case 6: return "MATERIAL_VARIANT_MISMATCH";
            case 7: return "STRUCTURE_HISTORY_MISSING";
            case 8: return "STRUCTURE_DESCRIPTOR_MISMATCH";
            case 9: return "STRUCTURE_CAMERA_MISMATCH_CURRENT_VIEW";
            case 10: return "STRUCTURE_SCENE_MISMATCH";
            case 11: return "STRUCTURE_DYNAMIC_UNSAFE";
            case 12: return "STRUCTURE_PICKING_INCOMPATIBLE";
            default: return "UNKNOWN_" + reason;
        }
    }

    private static JSONObject boundsJson(SolumCanonicalWorkUnitV1 unit) {
        JSONObject out = new JSONObject();
        try {
            out.put("center", new JSONArray()
                .put(unit.center(0)).put(unit.center(1)).put(unit.center(2)));
            out.put("extent", new JSONArray()
                .put(unit.extent(0)).put(unit.extent(1)).put(unit.extent(2)));
            out.put("valid", unit.boundsValid());
        } catch (Throwable ignored) { }
        return out;
    }

    private static JSONObject boxJson(Box box) {
        JSONObject out = new JSONObject();
        if (box == null) {
            try { out.put("valid", false); } catch (Throwable ignored) { }
            return out;
        }
        float[] center = box.getCenter();
        float[] extent = box.getHalfExtent();
        try {
            out.put("center", new JSONArray()
                .put(center[0]).put(center[1]).put(center[2]))
                .put("extent", new JSONArray()
                .put(extent[0]).put(extent[1]).put(extent[2]))
                .put("valid", true);
        } catch (Throwable ignored) { }
        return out;
    }

    private static JSONArray matrixJson(float[] matrix) {
        JSONArray out = new JSONArray();
        if (matrix != null) {
            try {
                for (float value : matrix) out.put(value);
            } catch (Throwable ignored) { }
        }
        return out;
    }

    private static String materialName(RenderableManager manager, int instance) {
        if (manager == null || instance == 0 || manager.getPrimitiveCount(instance) == 0) {
            return "NONE";
        }
        try {
            return materialOwnerName(manager.getMaterialInstanceAt(instance, 0));
        } catch (Throwable error) {
            return "UNAVAILABLE_" + error.getClass().getSimpleName();
        }
    }

    private static boolean outsideFrustum(
            SolumCanonicalWorkUnitV1 unit, double[] matrix) {
        boolean[] allOutside = {true, true, true, true, true, true};
        for (int corner = 0; corner < 8; corner++) {
            double x = unit.center(0) + ((corner & 1) == 0 ? -1.0 : 1.0) * unit.extent(0);
            double y = unit.center(1) + ((corner & 2) == 0 ? -1.0 : 1.0) * unit.extent(1);
            double z = unit.center(2) + ((corner & 4) == 0 ? -1.0 : 1.0) * unit.extent(2);
            double cx = matrix[0] * x + matrix[4] * y + matrix[8] * z + matrix[12];
            double cy = matrix[1] * x + matrix[5] * y + matrix[9] * z + matrix[13];
            double cz = matrix[2] * x + matrix[6] * y + matrix[10] * z + matrix[14];
            double cw = matrix[3] * x + matrix[7] * y + matrix[11] * z + matrix[15];
            if (cx >= -cw) allOutside[0] = false;
            if (cx <= cw) allOutside[1] = false;
            if (cy >= -cw) allOutside[2] = false;
            if (cy <= cw) allOutside[3] = false;
            if (cz >= -cw) allOutside[4] = false;
            if (cz <= cw) allOutside[5] = false;
        }
        for (boolean outside : allOutside) if (outside) return true;
        return false;
    }

    /** Clipped NDC AABB area used only to choose a visible diagnostic target. */
    private static double projectedNdcCoverage(
            SolumCanonicalWorkUnitV1 unit, double[] matrix) {
        double minX = Double.POSITIVE_INFINITY;
        double minY = Double.POSITIVE_INFINITY;
        double maxX = Double.NEGATIVE_INFINITY;
        double maxY = Double.NEGATIVE_INFINITY;
        int projected = 0;
        for (int corner = 0; corner < 8; corner++) {
            double x = unit.center(0)
                + ((corner & 1) == 0 ? -1.0 : 1.0) * unit.extent(0);
            double y = unit.center(1)
                + ((corner & 2) == 0 ? -1.0 : 1.0) * unit.extent(1);
            double z = unit.center(2)
                + ((corner & 4) == 0 ? -1.0 : 1.0) * unit.extent(2);
            double cx = matrix[0] * x + matrix[4] * y + matrix[8] * z + matrix[12];
            double cy = matrix[1] * x + matrix[5] * y + matrix[9] * z + matrix[13];
            double cw = matrix[3] * x + matrix[7] * y + matrix[11] * z + matrix[15];
            if (!Double.isFinite(cx) || !Double.isFinite(cy)
                    || !Double.isFinite(cw) || cw <= 1.0e-6) continue;
            double nx = Math.max(-1.0, Math.min(1.0, cx / cw));
            double ny = Math.max(-1.0, Math.min(1.0, cy / cw));
            minX = Math.min(minX, nx);
            minY = Math.min(minY, ny);
            maxX = Math.max(maxX, nx);
            maxY = Math.max(maxY, ny);
            projected++;
        }
        if (projected == 0) return -1.0;
        return Math.max(0.0, maxX - minX) * Math.max(0.0, maxY - minY);
    }

    private static void multiply(double[] left, double[] right, double[] out) {
        for (int column = 0; column < 4; column++) {
            for (int row = 0; row < 4; row++) {
                double value = 0.0;
                for (int k = 0; k < 4; k++) {
                    value += left[k * 4 + row] * right[column * 4 + k];
                }
                out[column * 4 + row] = value;
            }
        }
    }

    private static long stableId(int domain, int ordinal) {
        return ((long)domain << 56) | ((long)ordinal + 1L);
    }

    private static void increment(Map<String, Long> histogram, String reason) {
        String key = safe(reason);
        Long count = histogram.get(key);
        histogram.put(key, count == null ? 1L : count + 1L);
    }

    private static long mix(long hash, long value) {
        hash ^= value;
        return hash * 0x100000001b3L;
    }

    private static String safe(String value) {
        if (value == null || value.isEmpty()) return "unspecified";
        return value.replace('\n', '_').replace('\r', '_');
    }
}
