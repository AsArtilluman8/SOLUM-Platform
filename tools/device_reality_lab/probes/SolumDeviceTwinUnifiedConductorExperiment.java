package com.solum.engine.runtime;

import com.google.android.filament.CardinalManager;
import com.google.android.filament.Viewport;
import com.solum.engine.environment.p63.SolumProjectScenePolicy;
import com.solum.engine.render.field.SolumUnifiedFieldRuntimeV1;
import com.solum.engine.render.field.SolumFieldRepresentationPolicyV1;
import com.solum.engine.render.vegetation.SolumPremiumGrassRenderer;
import com.solum.engine.runtime.renderexperiments.SolumSensusConductor;
import org.json.JSONObject;
import org.json.JSONArray;
import java.nio.ByteBuffer;

/** Live B/C integration, not another rendering policy. Exact SOURCE materials and no Field
 * cost calibration. The full original scene stays present; only its canonical glTF rows are
 * managed in this bounded proof. Vegetation is unchanged/unmanaged. No fixture camera override.
 */
public final class SolumDeviceTwinUnifiedConductorExperiment implements SolumDeviceTwinExperiment {
    private SolumUnifiedFieldRuntimeV1 runtime;
    private SolumPremiumGrassRenderer vegetation;
    private SolumSensusConductor conductor;
    private CardinalManager cardinal;
    private String mode;
    private boolean prepared,observed;
    private int frames,initialEntities,entityCountChanges;
    private long prepareNanos,lastGeneration;
    private final long[] cpuNs=new long[256];
    private int cpuCount;
    private JSONObject truth=new JSONObject();
    private final JSONArray cameraProof=new JSONArray();
    private final double[] cameraA=new double[16];
    private boolean unifiedActive, externalOwner, restored;
    private boolean originalShadowing;
    private long staleReceipts;
    private SolumDeviceTwinExperimentContext ownerContext;
    private long canaryStableId;
    private boolean receiptLoop;
    private boolean poolBracket;
    private boolean surfaceCostCeiling;
    private boolean idealCeiling;
    private boolean idealPlanFrozen;
    private long[] surfaceCostStableIds=new long[0];
    private int poolSelected;
    private String activePoolSegment="NONE";
    private boolean surfaceCeilingPairs;
    private boolean surfaceCeilingFramePairs;
    private SolumPremiumGrassRenderer.UnifiedFieldSourceCostMode frameAlternate=
        SolumPremiumGrassRenderer.UnifiedFieldSourceCostMode.UNLIT_BASE;
    private final JSONArray surfaceFrameBindings=new JSONArray();
    private int activePoolFrames;
    private int activePoolExpectedFrames;
    private long activePoolCpuNanos;
    private int activePoolCpuSamples;
    private final JSONObject poolBracketProof=new JSONObject();
    private final JSONArray workUnitReceipts=new JSONArray();
    private final JSONArray stageDebug=new JSONArray();
    private long measureTransformStart,measureCloneStart,measureBoundsStart;
    private long measureSensusStart,measureFieldStart,measureTesseraStart;
    private long measurePayloadStart,measureNativePublishStart;
    private long measureConductorBuildStart,measureConductorSelectStart;
    private long measureConductorGenerationStart,measureConductorAtomicPublishStart;
    private long measureSelectorRequestsStart,measureSelectorCallsStart,measureSelectorSkippedStart;
    private long measureTransformRequestsStart,measureTransformCallsStart,measureTransformSkippedStart;
    private long measureTransformWritesStart,measureLogicalChangesStart,measureRedundantPublishesStart;
    private boolean measuredCountersStarted;

    @Override public void prepare(SolumDeviceTwinExperimentContext context) throws Exception {
        ownerContext=context;
        long start=System.nanoTime();
        mode=context.getConfig().optString("mode","SOURCE");
        receiptLoop=context.getConfig().optBoolean("receiptLoop",false);
        poolBracket=mode.equals("POOL_BRACKET");
        surfaceCostCeiling=mode.equals("SURFACE_COST_CEILING");
        idealCeiling=mode.equals("IDEAL_CEILING");
        surfaceCeilingPairs=surfaceCostCeiling && context.getConfig().optBoolean("ceilingPairs",false);
        surfaceCeilingFramePairs=surfaceCostCeiling && context.getConfig().optBoolean("ceilingFramePairs",false);
        if (surfaceCeilingFramePairs) {
            frameAlternate=SolumPremiumGrassRenderer.UnifiedFieldSourceCostMode.valueOf(
                context.getConfig().optString("ceilingFrameVariant","UNLIT_BASE"));
            if (frameAlternate!=SolumPremiumGrassRenderer.UnifiedFieldSourceCostMode.UNLIT_BASE
                    && frameAlternate!=SolumPremiumGrassRenderer.UnifiedFieldSourceCostMode.COMPACT_CURRENT)
                throw new IllegalArgumentException("FRAME_VARIANT_UNSUPPORTED");
        }
        if (receiptLoop && !mode.equals("CANARY_CONTROL"))
            throw new IllegalArgumentException("RECEIPT_REQUIRES_NORMAL_FIELD_CONTROL");
        if (!mode.equals("SOURCE") && !mode.equals("UNIFIED")
                && !mode.equals("RESTORE") && !mode.equals("CANARY")
                && !mode.equals("CANARY_CONTROL") && !poolBracket
                && !surfaceCostCeiling && !idealCeiling) {
            throw new IllegalArgumentException("UNIFIED_PROOF_MODE_INVALID");
        }
        // All three arms need an actual Shadow consumer; the imported old context disables it.
        // Same camera/content, no receiver fixture, and this shared diagnostic prerequisite is
        // reported explicitly rather than compared to the old shadow-disabled performance run.
        originalShadowing=shadowingEnabled(context);
        context.getViewer().getView().setShadowingEnabled(true);
        cardinal=context.getViewer().getEngine().getCardinalManager();
        if (cardinal.getConsumerReadback()[0]!=1L) {
            throw new IllegalStateException("CONSUMER_EXTENSION_MISSING");
        }
        ByteBuffer glb=SolumSceneRuntimeCore.readAsset(context.getAssets(),
            SolumProjectScenePolicy.PROJECT_STAGE_ASSET);
        String sourceSha=context.getCore().getAssetHashes()
            .getString(SolumProjectScenePolicy.PROJECT_STAGE_ASSET);
        // glTF stays property-only. The activation canary uses the already-existing real
        // vegetation Field owner below; an ordinary SOURCE glTF clone is never relabeled FIELD.
        JSONObject capabilities=SolumFieldRepresentationPolicyV1.inspectGlb(
            glb.duplicate(),false);
        if (capabilities.optJSONArray("entries")==null) {
            throw new IllegalStateException("SOURCE_CAPABILITY_INSPECTION_FAILED");
        }
        if (!context.getViewer().beginUnifiedFieldInstanceLoad(glb,sourceSha,sourceSha)) {
            throw new IllegalStateException("CLONE_CREATE_"+context.getViewer().getUnifiedFieldLifecycleStatus());
        }
        Viewport viewport=context.getViewer().getView().getViewport();
        long deadline=System.nanoTime()+60_000_000_000L;
        for (int i=0;!context.getViewer().areUnifiedFieldInstancesReady();i++) {
            if (i>=120 || System.nanoTime()>deadline) {
                throw new IllegalStateException("CLONE_RESIDENCY_TIMEOUT");
            }
            context.getCore().renderFrame(System.nanoTime(),0f,viewport.width,viewport.height,null);
            context.getViewer().getEngine().flushAndWait();
        }
        boolean fieldCanaryMode=mode.equals("CANARY") || mode.equals("CANARY_CONTROL")
            || poolBracket || surfaceCostCeiling;
        boolean includeVegetationInventory=fieldCanaryMode || idealCeiling;
        vegetation=includeVegetationInventory
            ? context.getCore().replaceVegetation(
                SolumSceneRuntimeCore.SOURCE_TEXTURE_TIER,
                SolumPremiumGrassRenderer.RuntimeMaterialTier.NATIVE_INSTANCE_BUFFER_V1,
                SolumPremiumGrassRenderer.GeometryMode
                    .SOURCE_MEADOW_REFERENCE_MIX_FIXED_BUDGET_V1,
                SolumPremiumGrassRenderer.CandidateResidencyProfile.FIELD_F0_ONLY)
            : context.getVegetation();
        vegetation.setUnifiedCardinalExternalOwner(true);
        externalOwner=true;
        if (includeVegetationInventory
                && !vegetation.prepareUnifiedFieldMaterialBindings()) {
            throw new IllegalStateException("REAL_FIELD_BINDING_"
                +vegetation.getUnifiedFieldMaterialBindingReadbackJson()
                +"_INITIALIZATION_"+vegetation.getRuntimeInitializationReceiptJson());
        }
        conductor=vegetation.getUnifiedConductorOwner();
        context.getViewer().getCamera().getModelMatrix(cameraA);
        runtime=new SolumUnifiedFieldRuntimeV1(context.getViewer().getEngine(),
            context.getViewer().getScene(),context.getViewer().getAsset(),
            context.getViewer().getUnifiedFieldInstance(),context.getViewer().getUnifiedFieldFallbackInstance(),
            context.getViewer().getUnifiedFieldPrimaryEntitiesBySourceOrdinal(),
            context.getViewer().getUnifiedFieldFallbackEntitiesBySourceOrdinal(),
            conductor);
        runtime.prepare(capabilities,includeVegetationInventory
            ?vegetation.getUnifiedFieldWorkUnits():null);
        if (!runtime.prepared()) throw new IllegalStateException("UNIFIED_PREPARE_"+runtime.snapshot().toJson());
        if (!runtime.setMode(mode.equals("SOURCE") || idealCeiling
                ?SolumUnifiedFieldRuntimeV1.Mode.SOURCE
                :SolumUnifiedFieldRuntimeV1.Mode.FIELD_SENSUS,"TERMUX_COST_UNKNOWN_SOURCE_PROOF")) {
            throw new IllegalStateException("UNIFIED_ACTIVATION_"+runtime.snapshot().toJson());
        }
        if (!mode.equals("SOURCE") && !idealCeiling)
            runtime.updateBeforeRender(context.getViewer().getCamera());
        if (fieldCanaryMode) {
            if (poolBracket || surfaceCostCeiling) {
                poolSelected=runtime.enableDiagnosticFieldPool(
                    context.getConfig().optInt("fieldPoolMaximumUnits",64));
                canaryStableId=runtime.diagnosticFieldCanaryStableId();
            } else canaryStableId=runtime.enableDiagnosticFieldCanary();
            if (canaryStableId==0L) {
                throw new IllegalStateException(
                    "FIELD_CANARY_NO_NEEDED_COMPATIBLE_WORKUNIT");
            }
            if (mode.equals("CANARY")
                    && !vegetation.setUnifiedFieldPhysicalCanary(canaryStableId,true)) {
                throw new IllegalStateException("FIELD_PHYSICAL_CANARY_"
                    +vegetation.getUnifiedFieldPhysicalCanaryReadbackJson());
            }
            runtime.updateBeforeRender(context.getViewer().getCamera());
        }
        unifiedActive=!mode.equals("SOURCE") && !idealCeiling;
        if (poolBracket || surfaceCostCeiling) {
            if (poolSelected<=0) throw new IllegalStateException("FIELD_POOL_EMPTY");
            if (!runtime.setMode(SolumUnifiedFieldRuntimeV1.Mode.SOURCE,"POOL_A0_SOURCE"))
                throw new IllegalStateException("POOL_A0_SOURCE_REJECTED");
            unifiedActive=false;
        }
        if (surfaceCostCeiling) {
            surfaceCostStableIds=runtime.diagnosticFieldCostStableIds();
            if (surfaceCostStableIds.length!=poolSelected
                    || !vegetation.setUnifiedFieldSourceCostDiagnostic(surfaceCostStableIds,
                        SolumPremiumGrassRenderer.UnifiedFieldSourceCostMode.SOURCE)) {
                throw new IllegalStateException("SURFACE_COST_SOURCE_PREFLIGHT_"
                    +vegetation.getUnifiedFieldSourceCostDiagnosticReadbackJson());
            }
        }
        if (receiptLoop) {
            int chunk=runtime.diagnosticCardinalChunk(canaryStableId);
            if (chunk<=0 || !cardinal.setWorkUnitReceiptTarget(chunk))
                throw new IllegalStateException("NATIVE_WORKUNIT_RECEIPT_TARGET_UNAVAILABLE");
            if (!runtime.setMode(SolumUnifiedFieldRuntimeV1.Mode.SOURCE,"RECEIPT_SOURCE_A0"))
                throw new IllegalStateException("RECEIPT_SOURCE_A0_REJECTED");
            unifiedActive=false;
        }
        initialEntities=context.getViewer().getScene().getEntityCount();
        prepared=true;
        prepareNanos=System.nanoTime()-start;
    }
    @Override public void beforeFrame(SolumDeviceTwinExperimentContext context,Phase phase,int frame) throws Exception {
        if (phase==Phase.WARMUP && idealCeiling) {
            if (frame==32) startPoolSegment(context,"A0_SOURCE");
            else if (frame==56) stopPoolSegment(context,"A0_SOURCE");
            else if (frame==57) context.requestFrameCapture("IDEAL_A0_SOURCE");
            else if (frame==64) {
                if (!runtime.setMode(SolumUnifiedFieldRuntimeV1.Mode.FIELD_SENSUS,
                        "IDEAL_LIVE_EXISTING_PLAN")) {
                    throw new IllegalStateException("IDEAL_LIVE_PLAN_REJECTED");
                }
                unifiedActive=true;
                idealPlanFrozen=false;
            } else if (frame==80) startPoolSegment(context,"B0_LIVE_EXISTING_PLAN");
            else if (frame==104) stopPoolSegment(context,"B0_LIVE_EXISTING_PLAN");
            else if (frame==105) context.requestFrameCapture("IDEAL_B0_LIVE");
            else if (frame==112) {
                // Cardinal keeps consuming the immutable presented generation. This freezes
                // only recurring control-plane work for the deterministic static camera.
                unifiedActive=false;
                idealPlanFrozen=true;
            } else if (frame==128) startPoolSegment(context,"B1_FROZEN_EXISTING_PLAN");
            else if (frame==152) stopPoolSegment(context,"B1_FROZEN_EXISTING_PLAN");
            else if (frame==153) context.requestFrameCapture("IDEAL_B1_FROZEN");
            else if (frame==160) {
                if (!runtime.setMode(SolumUnifiedFieldRuntimeV1.Mode.SOURCE,
                        "IDEAL_A1_SOURCE_RESTORE")) {
                    throw new IllegalStateException("IDEAL_SOURCE_RESTORE_REJECTED");
                }
                unifiedActive=false;
                idealPlanFrozen=false;
                restored=true;
            } else if (frame==176) startPoolSegment(context,"A1_SOURCE");
            else if (frame==200) stopPoolSegment(context,"A1_SOURCE");
            else if (frame==201) context.requestFrameCapture("IDEAL_A1_SOURCE");
        }
        if (phase==Phase.WARMUP && surfaceCeilingFramePairs) {
            if (frame==0) applySurfaceCostMode(frameAlternate);
            if (frame==8) applySurfaceCostMode(SolumPremiumGrassRenderer.UnifiedFieldSourceCostMode.SOURCE);
            if (frame>=60 && frame<220) {
                int offset=frame-60;
                boolean source=offset%4==0 || offset%4==3;
                applySurfaceCostMode(source?SolumPremiumGrassRenderer.UnifiedFieldSourceCostMode.SOURCE
                    :frameAlternate);
                JSONObject receipt=new JSONObject(vegetation.getUnifiedFieldSourceCostDiagnosticReadbackJson());
                surfaceFrameBindings.put(new JSONObject().put("offset",offset)
                    .put("requested",source?"SOURCE":frameAlternate.name()).put("receipt",receipt));
                if (offset==0) startPoolSegment(context,"FRAME_ABBA");
            }
            if (frame==220) {
                stopPoolSegment(context,"FRAME_ABBA");
                applySurfaceCostMode(SolumPremiumGrassRenderer.UnifiedFieldSourceCostMode.SOURCE);
            }
            if (frame==222) context.requestFrameCapture("FRAME_ABBA_SOURCE_A0");
            if (frame==223) applySurfaceCostMode(frameAlternate);
            if (frame==225) context.requestFrameCapture("FRAME_ABBA_ALTERNATE");
            if (frame==226) applySurfaceCostMode(SolumPremiumGrassRenderer.UnifiedFieldSourceCostMode.SOURCE);
            if (frame==228) context.requestFrameCapture("FRAME_ABBA_SOURCE_A1");
        }
        if (phase==Phase.WARMUP && surfaceCeilingPairs) {
            // Prewarm the only alternate before SOURCE stabilization. No PNG/readback in scopes.
            if (frame==0) applySurfaceCostMode(SolumPremiumGrassRenderer.UnifiedFieldSourceCostMode.UNLIT_BASE);
            if (frame==8) applySurfaceCostMode(SolumPremiumGrassRenderer.UnifiedFieldSourceCostMode.SOURCE);
            int relative=frame-60;
            if (relative>=0 && relative<=144) {
                int segment=relative/16, offset=relative%16;
                if (offset==0) {
                    if (segment>0) stopPoolSegment(context,"PAIR_"+(segment-1));
                    if (segment<9) applySurfaceCostMode((segment%2)==0
                        ?SolumPremiumGrassRenderer.UnifiedFieldSourceCostMode.SOURCE
                        :SolumPremiumGrassRenderer.UnifiedFieldSourceCostMode.UNLIT_BASE);
                }
                if (segment<9 && offset==4) startPoolSegment(context,"PAIR_"+segment);
            }
        }
        if (phase==Phase.WARMUP && surfaceCostCeiling && !surfaceCeilingPairs && !surfaceCeilingFramePairs) {
            if (frame==60) startPoolSegment(context,"S0_SOURCE");
            else if (frame==71) context.requestFrameCapture("COST_S0_SOURCE");
            else if (frame==72) {
                stopPoolSegment(context,"S0_SOURCE");
                applySurfaceCostMode(
                    SolumPremiumGrassRenderer.UnifiedFieldSourceCostMode.BASE_LIT_CURRENT);
            } else if (frame==80) startPoolSegment(
                context,"C_SOURCE_GEOMETRY_BASE_LIT_CURRENT");
            else if (frame==91) context.requestFrameCapture(
                "COST_C_SOURCE_GEOMETRY_BASE_LIT_CURRENT");
            else if (frame==92) {
                stopPoolSegment(context,"C_SOURCE_GEOMETRY_BASE_LIT_CURRENT");
                applySurfaceCostMode(
                    SolumPremiumGrassRenderer.UnifiedFieldSourceCostMode.SOURCE);
            } else if (frame==100) startPoolSegment(context,"S1_SOURCE");
            else if (frame==111) context.requestFrameCapture("COST_S1_SOURCE");
            else if (frame==112) {
                stopPoolSegment(context,"S1_SOURCE");
                applySurfaceCostMode(
                    SolumPremiumGrassRenderer.UnifiedFieldSourceCostMode.UNLIT_BASE);
            } else if (frame==120) startPoolSegment(
                context,"D_SOURCE_GEOMETRY_UNLIT");
            else if (frame==131) context.requestFrameCapture(
                "COST_D_SOURCE_GEOMETRY_UNLIT");
            else if (frame==132) {
                stopPoolSegment(context,"D_SOURCE_GEOMETRY_UNLIT");
                applySurfaceCostMode(
                    SolumPremiumGrassRenderer.UnifiedFieldSourceCostMode.SOURCE);
            } else if (frame==140) startPoolSegment(context,"S2_SOURCE");
            else if (frame==151) context.requestFrameCapture("COST_S2_SOURCE");
            else if (frame==152) {
                stopPoolSegment(context,"S2_SOURCE");
                applySurfaceCostMode(
                    SolumPremiumGrassRenderer.UnifiedFieldSourceCostMode.COMPACT_CURRENT);
            } else if (frame==160) startPoolSegment(
                context,"E_SOURCE_GEOMETRY_COMPACT_CURRENT");
            else if (frame==171) context.requestFrameCapture(
                "COST_E_SOURCE_GEOMETRY_COMPACT_CURRENT");
            else if (frame==172) {
                stopPoolSegment(context,"E_SOURCE_GEOMETRY_COMPACT_CURRENT");
                applySurfaceCostMode(
                    SolumPremiumGrassRenderer.UnifiedFieldSourceCostMode.SOURCE);
            } else if (frame==180) startPoolSegment(context,"S3_SOURCE");
            else if (frame==191) context.requestFrameCapture("COST_S3_SOURCE");
            else if (frame==192) {
                stopPoolSegment(context,"S3_SOURCE");
                if (!runtime.setMode(SolumUnifiedFieldRuntimeV1.Mode.FIELD_SENSUS,
                        "SURFACE_COST_B_FIELD")) {
                    throw new IllegalStateException("SURFACE_COST_B_FIELD_REJECTED");
                }
                unifiedActive=true;
            } else if (frame==200) startPoolSegment(
                context,"B_FIELD_GEOMETRY_COMPACT");
            else if (frame==211) context.requestFrameCapture(
                "COST_B_FIELD_GEOMETRY_COMPACT");
            else if (frame==212) {
                stopPoolSegment(context,"B_FIELD_GEOMETRY_COMPACT");
                if (!runtime.setMode(SolumUnifiedFieldRuntimeV1.Mode.SOURCE,
                        "SURFACE_COST_S4_SOURCE")) {
                    throw new IllegalStateException("SURFACE_COST_S4_SOURCE_REJECTED");
                }
                unifiedActive=false;
                applySurfaceCostMode(
                    SolumPremiumGrassRenderer.UnifiedFieldSourceCostMode.SOURCE);
            } else if (frame==220) startPoolSegment(context,"S4_SOURCE");
            else if (frame==231) context.requestFrameCapture("COST_S4_SOURCE");
            else if (frame==232) stopPoolSegment(context,"S4_SOURCE");
        }
        if (phase==Phase.WARMUP && poolBracket) {
            if (frame==32) startPoolSegment(context,"A0_SOURCE");
            else if (frame==55) context.requestFrameCapture("POOL_A0_SOURCE");
            else if (frame==56) {
                stopPoolSegment(context,"A0_SOURCE");
                if (!runtime.setMode(SolumUnifiedFieldRuntimeV1.Mode.FIELD_SENSUS,
                        "POOL_B_FIELD")) throw new IllegalStateException("POOL_B_REJECTED");
                unifiedActive=true;
            } else if (frame==80) startPoolSegment(context,"B_FIELD");
            else if (frame==103) context.requestFrameCapture("POOL_B_FIELD");
            else if (frame==104) {
                stopPoolSegment(context,"B_FIELD");
                if (!runtime.setMode(SolumUnifiedFieldRuntimeV1.Mode.SOURCE,
                        "POOL_A1_SOURCE")) throw new IllegalStateException("POOL_A1_REJECTED");
                unifiedActive=false;
            } else if (frame==128) startPoolSegment(context,"A1_SOURCE");
            else if (frame==151) context.requestFrameCapture("POOL_A1_SOURCE");
            else if (frame==152) stopPoolSegment(context,"A1_SOURCE");
        }
        // Previous frame has passed the runner's existing flushAndWait. Camera test is only
        // warmup; measured brackets remain static, at the exact original camera.
        if (phase==Phase.WARMUP && receiptLoop) {
            if (frame>=6 && frame<=8) {
                captureStage(context,"SOURCE_A0_"+(frame-6),frame==8?"SOURCE":null);
            } else if (frame>=16 && frame<=18) {
                captureStage(context,"FIELD_B_"+(frame-16),frame==18?"FIELD":null);
            } else if (frame>=26 && frame<=28) {
                captureStage(context,"SOURCE_A1_"+(frame-26),null);
            } else if (frame==48) {
                captureStage(context,"SENSUS_SKIP","SENSUS_SKIP");
            } else if (frame>=56 && frame<=58) {
                captureStage(context,"FIELD_RETURN_"+(frame-56),
                    frame==58?"FIELD_RETURN":null);
            } else if (frame>=68 && frame<=70) {
                captureStage(context,"RESTORE_"+(frame-68),frame==70?"RESTORE":null);
            }
            if (frame==42) {
                // Real 180-degree yaw; intrinsic geometry/material and light stay unchanged.
                double[] cameraB=cameraA.clone();
                for (int i=0;i<3;i++) { cameraB[i]=-cameraB[i]; cameraB[8+i]=-cameraB[8+i]; }
                context.getViewer().getCamera().setModelMatrix(cameraB);
            }
            if (frame==52) context.getViewer().getCamera().setModelMatrix(cameraA);
            if (frame==12 || frame==22 || frame==32 || frame==62) {
                boolean field=frame==12 || frame==32;
                if (!runtime.setMode(field?SolumUnifiedFieldRuntimeV1.Mode.FIELD_SENSUS
                        :SolumUnifiedFieldRuntimeV1.Mode.SOURCE,"RECEIPT_LOOP"))
                    throw new IllegalStateException("RECEIPT_TRANSITION_REJECTED");
                unifiedActive=field;
                restored=!field;
            }
        }
        if (phase==Phase.WARMUP && !receiptLoop && !poolBracket
                && !surfaceCostCeiling && !idealCeiling && !mode.equals("SOURCE")) {
            if (frame==8 || frame==18 || frame==30 || frame==40 && mode.equals("RESTORE")) {
                refreshSettledReceipt();
                JSONObject sample=new JSONObject(truth.toString());
                sample.put("label",frame==8?"A":frame==18?"B":frame==30?"A_RETURN":"SOURCE_RESTORED")
                    .put("native",nativeReceipt()).put("converged",observed)
                    .put("cameraModelHash",java.util.Arrays.hashCode(
                        context.getViewer().getCamera().getModelMatrix(new double[16])));
                cameraProof.put(sample);
                if (!observed) { staleReceipts++; throw new IllegalStateException("LIVE_CAMERA_GENERATION_NOT_CONVERGED"); }
            }
            if (frame==12) {
                double[] cameraB=cameraA.clone(); cameraB[12]+=0.75;
                context.getViewer().getCamera().setModelMatrix(cameraB);
            }
            if (frame==24) context.getViewer().getCamera().setModelMatrix(cameraA);
            if (frame==34 && mode.equals("RESTORE")) {
                if (!runtime.setMode(SolumUnifiedFieldRuntimeV1.Mode.SOURCE,"D_LIVE_SOURCE_RESTORE"))
                    throw new IllegalStateException("LIVE_SOURCE_RESTORE_REJECTED");
                vegetation.setUnifiedCardinalExternalOwner(false);
                externalOwner=false; unifiedActive=false; restored=true;
            }
        }
        if (phase==Phase.MEASURED && !measuredCountersStarted) {
            measuredCountersStarted=true;
            measureTransformStart=runtime.transformSyncNanos();
            measureCloneStart=runtime.cloneTransformSyncNanos();
            measureBoundsStart=runtime.boundsSyncNanos();
            measureSensusStart=runtime.sensusEvaluationNanos();
            measureFieldStart=runtime.fieldEvaluationNanos();
            measureTesseraStart=runtime.tesseraEvaluationNanos();
            measurePayloadStart=runtime.decisionPayloadBuildNanos();
            measureNativePublishStart=runtime.nativeDecisionPublishNanos();
            measureTransformRequestsStart=runtime.transformSyncRequests();
            measureTransformCallsStart=runtime.transformSyncCalls();
            measureTransformSkippedStart=runtime.transformSyncSkippedUnchanged();
            measureTransformWritesStart=runtime.transformSyncWrites();
            measureSelectorRequestsStart=runtime.selectorRequests();
            measureSelectorCallsStart=runtime.selectorCalls();
            measureSelectorSkippedStart=runtime.selectorSkippedUnchanged();
            measureLogicalChangesStart=runtime.logicalDecisionChanges();
            measureRedundantPublishesStart=runtime.redundantDecisionPublications();
            measureConductorBuildStart=conductor.unifiedDecisionBuildNanos();
            measureConductorSelectStart=conductor.unifiedSelectionNanos();
            measureConductorGenerationStart=conductor.unifiedGenerationBuildNanos();
            measureConductorAtomicPublishStart=conductor.unifiedAtomicPublishNanos();
        }
        long start=System.nanoTime();
        if (unifiedActive) {
            runtime.syncTransforms();
            runtime.updateBeforeRender(context.getViewer().getCamera());
            if (runtime.actualMode()==SolumUnifiedFieldRuntimeV1.Mode.SOURCE) {
                throw new IllegalStateException("LIVE_UNIFIED_SOURCE_FALLBACK_"+runtime.snapshot().toJson());
            }
        }
        if (phase==Phase.WARMUP && !"NONE".equals(activePoolSegment)) {
            activePoolCpuNanos+=System.nanoTime()-start;
            activePoolCpuSamples++;
        }
        if (phase==Phase.MEASURED && cpuCount<cpuNs.length) cpuNs[cpuCount++]=System.nanoTime()-start;
    }
    @Override public void afterFrame(SolumDeviceTwinExperimentContext context,Phase phase,int frame,
            SolumSceneRuntimeCore.FrameResult result) throws Exception {
        if ((poolBracket || surfaceCostCeiling || idealCeiling) && phase==Phase.WARMUP
                && !"NONE".equals(activePoolSegment)) {
            if (!result.presented || !result.cloudComplete) {
                throw new IllegalStateException("POOL_FRAME_NOT_PRESENTED");
            }
            activePoolFrames++;
        }
        if (context.getViewer().getScene().getEntityCount()!=initialEntities) entityCountChanges++;
        if (phase!=Phase.MEASURED && phase!=Phase.READBACK) return;
        frames++;
        // Native presentation may still be in flight here. Do not compare adjacent generations.
    }
    private void refreshSettledReceipt() throws Exception {
        CardinalManager.Readback nativeTruth=cardinal.getReadback();
        lastGeneration=nativeTruth.presentedDecisionBufferRevision;
        truth=new JSONObject(runtime.unifiedDecisionReadbackJson());
        if (!unifiedActive) observed=nativeTruth.actualMode==CardinalManager.MODE_BASELINE_SOURCE
            && nativeTruth.presentedModeRevision==nativeTruth.modeRevision
            && !truth.optBoolean("submittedDecisionActive")
            && truth.optLong("publishedGeneration")==0;
        else observed=truth.optLong("publishedGeneration")>0
            && truth.optLong("publishedGeneration")==lastGeneration
            && truth.optLong("consumedGeneration")==lastGeneration
            && truth.optLong("presentedGeneration")==lastGeneration
            && truth.optBoolean("healthy") && nativeTruth.fallbackClusters==0;
    }
    private JSONObject nativeReceipt() throws Exception {
        CardinalManager.Readback n=cardinal.getReadback();
        long[] c=cardinal.getConsumerReadback();
        return new JSONObject().put("generation",n.presentedDecisionBufferRevision)
            .put("mode",n.actualMode).put("fallbackReason",n.fallbackReason)
            .put("fallbackClusters",n.fallbackClusters).put("scopedUnits",c[1])
            .put("mainCommands",c[2]).put("shadowCommands",c[3]).put("shadowPrimitives",c[4])
            .put("consumerFallback",c[5]).put("consumerGeneration",c[6])
            .put("sourceCommands",n.materialSourceCommands)
            .put("alternateCommands",n.materialMidHqCommands+n.materialMidCommands+n.materialFarCommands)
            .put("candidateCommands",n.candidateCommands).put("emittedCommands",n.emittedCommands)
            .put("candidatePrimitives",n.candidatePrimitives).put("emittedPrimitives",n.emittedPrimitives)
            .put("javaSceneAdds",n.javaSceneAdds).put("javaSceneRemoves",n.javaSceneRemoves);
    }
    private static JSONObject executedMain(long[] receipt) throws Exception {
        long source=receipt!=null && receipt.length>10?receipt[9]:0L;
        long field=receipt!=null && receipt.length>10?receipt[10]:0L;
        String path=source>0L && field>0L?"DUPLICATE":field>0L?"FIELD":source>0L?"SOURCE":"SKIP";
        return new JSONObject().put("path",path).put("sourceCommands",source)
            .put("fieldCommands",field).put("duplicate",source>0L && field>0L);
    }
    private void captureStage(SolumDeviceTwinExperimentContext context,
            String captureLabel,String receiptStage) throws Exception {
        refreshSettledReceipt();
        long[] receipt=cardinal.getWorkUnitReceipt();
        JSONObject executed=executedMain(receipt);
        String planned=runtime.diagnosticPlannedMainPath(canaryStableId);
        context.requestFrameCapture(captureLabel);
        if (receiptStage!=null) {
            workUnitReceipts.put(new JSONObject().put("stage",receiptStage)
                .put("stableId",Long.toUnsignedString(canaryStableId))
                .put("chunk",runtime.diagnosticCardinalChunk(canaryStableId))
                .put("converged",observed).put("conductor",new JSONObject(truth.toString()))
                .put("native",nativeReceipt()).put("receipt",new JSONArray(receipt)));
        }
        stageDebug.put(new JSONObject().put("stage",captureLabel)
            .put("framebuffer","stage_"+captureLabel+".png")
            .put("planMain",planned).put("planOwner","SolumSensusConductor")
            .put("executedMain",executed.getString("path"))
            .put("executedOwner","Cardinal_RenderPass_post_command_receipt")
            .put("sourceCommands",executed.getLong("sourceCommands"))
            .put("fieldCommands",executed.getLong("fieldCommands"))
            .put("duplicate",executed.getBoolean("duplicate"))
            .put("shadow",receipt[13]+receipt[14]>0?"EXECUTED":"NOT_APPLICABLE")
            .put("generation",receipt[4]));
    }
    private static boolean shadowingEnabled(SolumDeviceTwinExperimentContext context) throws Exception {
        java.lang.reflect.Method getter=com.google.android.filament.View.class.getDeclaredMethod("isShadowingEnabled");
        getter.setAccessible(true);
        return (Boolean)getter.invoke(context.getViewer().getView());
    }
    @Override public boolean isEffective() {
        if (!prepared) return false;
        if (frames==0) return true;
        try { refreshSettledReceipt(); return observed; }
        catch (Exception error) { return false; }
    }
    @Override public JSONObject readback() throws Exception {
        refreshSettledReceipt();
        long[] sorted=java.util.Arrays.copyOf(cpuNs,cpuCount);
        java.util.Arrays.sort(sorted);
        long measuredTotal=0L;
        for (int i=0;i<cpuCount;i++) measuredTotal+=cpuNs[i];
        JSONObject cpuBreakdown=new JSONObject()
            .put("frames",cpuCount).put("updateTotalNanos",measuredTotal)
            .put("transformSyncNanos",runtime.transformSyncNanos()-measureTransformStart)
            .put("cloneSyncNanos",runtime.cloneTransformSyncNanos()-measureCloneStart)
            .put("boundsSyncNanos",runtime.boundsSyncNanos()-measureBoundsStart)
            .put("sensusNanos",runtime.sensusEvaluationNanos()-measureSensusStart)
            .put("fieldEligibilityNanos",runtime.fieldEvaluationNanos()-measureFieldStart)
            .put("tesseraValidityNanos",runtime.tesseraEvaluationNanos()-measureTesseraStart)
            .put("conductorBuildNanos",conductor.unifiedDecisionBuildNanos()-measureConductorBuildStart)
            .put("conductorSelectNanos",conductor.unifiedSelectionNanos()-measureConductorSelectStart)
            .put("generationBuildNanos",conductor.unifiedGenerationBuildNanos()-measureConductorGenerationStart)
            .put("atomicPublishNanos",conductor.unifiedAtomicPublishNanos()-measureConductorAtomicPublishStart)
            .put("decisionPayloadNanos",runtime.decisionPayloadBuildNanos()-measurePayloadStart)
            .put("nativePublishNanos",runtime.nativeDecisionPublishNanos()-measureNativePublishStart)
            .put("transformSyncRequests",runtime.transformSyncRequests()-measureTransformRequestsStart)
            .put("transformSyncCalls",runtime.transformSyncCalls()-measureTransformCallsStart)
            .put("transformSyncSkippedUnchanged",runtime.transformSyncSkippedUnchanged()-measureTransformSkippedStart)
            .put("transformSyncWrites",runtime.transformSyncWrites()-measureTransformWritesStart)
            .put("selectorRequests",runtime.selectorRequests()-measureSelectorRequestsStart)
            .put("selectorCalls",runtime.selectorCalls()-measureSelectorCallsStart)
            .put("selectorSkippedUnchanged",runtime.selectorSkippedUnchanged()-measureSelectorSkippedStart)
            .put("logicalDecisionChanges",runtime.logicalDecisionChanges()-measureLogicalChangesStart)
            .put("redundantPublications",runtime.redundantDecisionPublications()-measureRedundantPublishesStart);
        return new JSONObject().put("schema","solum.unified_conductor_live_proof/v1")
            .put("fieldPool",runtime==null?JSONObject.NULL:
                new JSONObject(runtime.diagnosticFieldPoolJson()))
            .put("poolBracket",poolBracketProof)
            .put("surfaceCostCeiling",surfaceCostCeiling)
            .put("idealCeiling",idealCeiling)
            .put("idealPlanFrozen",idealPlanFrozen)
            .put("surfaceCostDiagnostic",vegetation==null?JSONObject.NULL:
                new JSONObject(vegetation.getUnifiedFieldSourceCostDiagnosticReadbackJson()))
            .put("workUnitReceipts",workUnitReceipts)
            .put("stageDebug",stageDebug)
            .put("requested",mode).put("actual",observed?mode:"WAITING_NATIVE_RECEIPT")
            .put("effective",frames>0 && observed).put("healthy",observed && entityCountChanges==0)
            .put("fallback",frames>0 && !observed).put("failureOwner","SolumUnifiedFieldRuntimeV1")
            .put("failureReason",frames>0 && !observed?"PRESENTED_GENERATION_NOT_CONVERGED":"NONE")
            .put("mainShadowScope",idealCeiling
                ?"FULL_SOURCE_SCENE_PLUS_VEGETATION_WORKUNIT_INVENTORY_EXISTING_PATHS_ONLY"
                :mode.equals("CANARY") || mode.equals("CANARY_CONTROL")
                ?"REAL_VEGETATION_FIELD_CANARY_PLUS_GLTF_SOURCE"
                :"CURRENT_GLTF_WORKUNITS_VEGETATION_UNCHANGED")
            .put("originalShadowingEnabled",originalShadowing)
            .put("proofShadowingEnabled",shadowingEnabled(ownerContext))
            .put("fieldCostMs",JSONObject.NULL).put("reuseCostMs",JSONObject.NULL)
            .put("reuseExecutor","NOT_APPLICABLE")
            .put("fieldSelectedByMeasuredCost",false)
            .put("diagnosticForcedCost",
                mode.equals("CANARY") || mode.equals("CANARY_CONTROL"))
            .put("diagnosticCanary",mode.equals("CANARY"))
            .put("canaryStableId",canaryStableId)
            .put("canaryProjectedNdcCoverage",
                runtime==null?0.0:runtime.diagnosticFieldCanaryProjectedCoverage())
            .put("canaryMarker","PHYSICAL_FIELD_ENTITY_MAGENTA_UNLIT_MATERIAL_NOT_OVERLAY")
            .put("physicalCanary",vegetation==null?JSONObject.NULL:
                new JSONObject(vegetation.getUnifiedFieldPhysicalCanaryReadbackJson()))
            .put("cloneHierarchies",2).put("cpuBreakdown",cpuBreakdown)
            .put("lastNativeGeneration",lastGeneration).put("observations",frames)
            .put("native",nativeReceipt()).put("cameraProof",cameraProof)
            .put("staleSettledReceiptCount",staleReceipts)
            .put("restored",restored).put("externalOwnerActive",externalOwner)
            .put("activeUnified",unifiedActive)
            .put("prepareNanos",prepareNanos).put("measuredCpuSamples",cpuCount)
            .put("updateCpuP50Nanos",cpuCount>0?sorted[(cpuCount-1)/2]:0)
            .put("updateCpuP95Nanos",cpuCount>0?sorted[(int)((cpuCount-1)*.95)]:0)
            .put("steadySceneEntityCountChanges",entityCountChanges)
            .put("runtime",runtime==null?JSONObject.NULL:runtime.snapshot().toJson())
            .put("conductor",truth);
    }

    private void startPoolSegment(SolumDeviceTwinExperimentContext context,String id)
            throws Exception {
        if (!"NONE".equals(activePoolSegment)) {
            throw new IllegalStateException("POOL_PROFILER_ALREADY_ACTIVE");
        }
        activePoolExpectedFrames="FRAME_ABBA".equals(id)?160:surfaceCostCeiling?12:24;
        String status=context.getViewer().startFilamentGpuProfiler(
            activePoolExpectedFrames,1);
        if (status==null || !status.startsWith("CAPTURING_")) {
            throw new IllegalStateException("POOL_PROFILER_START_"+status);
        }
        activePoolSegment=id;
        activePoolFrames=0;
        activePoolCpuNanos=0L;
        activePoolCpuSamples=0;
    }

    private void stopPoolSegment(SolumDeviceTwinExperimentContext context,String id)
            throws Exception {
        if (!id.equals(activePoolSegment)
                || activePoolFrames!=activePoolExpectedFrames) {
            throw new IllegalStateException("POOL_SEGMENT_"+id+"_FRAMES_"+activePoolFrames);
        }
        poolBracketProof.put(id,new JSONObject()
            .put("frameBindings",surfaceFrameBindings)
            .put("gpuProfile",new JSONObject(
                context.getViewer().stopFilamentGpuProfiler().json))
            .put("frames",activePoolFrames)
            .put("controlPlaneCpuNanos",activePoolCpuNanos)
            .put("controlPlaneCpuSamples",activePoolCpuSamples)
            .put("runtime",new JSONObject(runtime.unifiedDecisionReadbackJson()))
            .put("native",nativeReceipt())
            .put("surfaceCostDiagnostic",new JSONObject(
                vegetation.getUnifiedFieldSourceCostDiagnosticReadbackJson())));
        activePoolSegment="NONE";
        activePoolFrames=0;
        activePoolExpectedFrames=0;
        activePoolCpuNanos=0L;
        activePoolCpuSamples=0;
    }

    private void applySurfaceCostMode(
            SolumPremiumGrassRenderer.UnifiedFieldSourceCostMode requested)
            throws Exception {
        if (!vegetation.setUnifiedFieldSourceCostDiagnostic(
                surfaceCostStableIds,requested)) {
            throw new IllegalStateException("SURFACE_COST_MODE_"+requested.name()+"_"
                +vegetation.getUnifiedFieldSourceCostDiagnosticReadbackJson());
        }
    }
    @Override public void release(SolumDeviceTwinExperimentContext context) {
        if (surfaceCostCeiling && vegetation!=null && surfaceCostStableIds.length>0) {
            vegetation.setUnifiedFieldSourceCostDiagnostic(surfaceCostStableIds,
                SolumPremiumGrassRenderer.UnifiedFieldSourceCostMode.SOURCE);
        }
        if (receiptLoop && cardinal!=null) cardinal.setWorkUnitReceiptTarget(0);
        if (vegetation!=null && canaryStableId!=0L) {
            vegetation.setUnifiedFieldPhysicalCanary(canaryStableId,false);
        }
        if (runtime!=null) runtime.release();
        if (vegetation!=null) vegetation.setUnifiedCardinalExternalOwner(false);
        context.getViewer().releaseUnifiedFieldInstances();
        context.getViewer().getView().setShadowingEnabled(originalShadowing);
    }
}
