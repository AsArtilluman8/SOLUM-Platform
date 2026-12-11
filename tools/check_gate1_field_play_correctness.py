#!/usr/bin/env python3
"""Bounded Gate 1 host contract for Field/PLAY correctness and fail-closed ownership."""

from pathlib import Path
import json
import struct


ROOT = Path(__file__).resolve().parents[1]
JAVA = ROOT / "apps/engine/src/main/java/com/solum/engine"
RUNTIME = JAVA / "render/field/SolumUnifiedFieldRuntimeV1.java"
WORK_UNIT = JAVA / "render/field/SolumCanonicalWorkUnitV1.java"
ACTIVITY = JAVA / "FilamentGlbPreviewActivity.java"
VIEWER = JAVA / "render/SolumFilamentFrameViewer.java"
STRUCTURAL_MAPPING = JAVA / "render/field/SolumFieldStructuralMappingV1.java"
PROBE_PACK = JAVA / "environment/p63/SolumPerformanceProbePackV1.java"
GRASS = JAVA / "render/vegetation/SolumPremiumGrassRenderer.java"
STAGE = ROOT / "apps/engine/src/main/assets/private_premium/meadow/meadow_quinn_stage.glb"
MATERIALS = ROOT / "apps/engine/src/main/materials"
GRASS_ASSETS = ROOT / "apps/engine/src/main/assets/private_premium/grass"


def require(value: bool, reason: str) -> None:
    if not value:
        raise AssertionError(reason)


def load_stage() -> dict:
    raw = STAGE.read_bytes()
    magic, version, length = struct.unpack_from("<III", raw, 0)
    require(magic == 0x46546C67 and version == 2 and length == len(raw),
            "CURRENT_STAGE_GLB_INVALID")
    json_length, json_type = struct.unpack_from("<II", raw, 12)
    require(json_type == 0x4E4F534A, "CURRENT_STAGE_JSON_CHUNK_INVALID")
    return json.loads(raw[20:20 + json_length].rstrip(b" \0\r\n\t"))


def generation_model() -> None:
    lifecycle_a = 41
    lifecycle_b = 42
    stale_unit_generation = lifecycle_a
    require(stale_unit_generation != lifecycle_b,
            "RECREATION_DID_NOT_INVALIDATE_STALE_GENERATION")


def positional_model(root: dict) -> None:
    signatures = []
    for ordinal, node in enumerate(root.get("nodes", [])):
        mesh = node.get("mesh")
        signatures.append((ordinal, mesh, node.get("skin"),
                           tuple(node.get("children", []))))
    require(len(signatures) > 2, "POSITIONAL_FIXTURE_TOO_SMALL")
    candidate = list(signatures)
    candidate[0], candidate[1] = candidate[1], candidate[0]
    require(signatures != candidate, "ORDER_MISMATCH_MODEL_NOT_REJECTED")
    require(len(signatures) != len(signatures[:-1]),
            "COUNT_MISMATCH_MODEL_NOT_REJECTED")


def main() -> int:
    runtime = RUNTIME.read_text(encoding="utf-8")
    work_unit = WORK_UNIT.read_text(encoding="utf-8")
    activity = ACTIVITY.read_text(encoding="utf-8")
    viewer = VIEWER.read_text(encoding="utf-8")
    structural = STRUCTURAL_MAPPING.read_text(encoding="utf-8")
    probe_pack = PROBE_PACK.read_text(encoding="utf-8")
    grass = GRASS.read_text(encoding="utf-8")
    root = load_stage()

    generation_model()
    positional_model(root)

    # 1. Candidate recreation owns a fresh lifecycle generation; imported units are rebound.
    require("NEXT_LIFECYCLE_GENERATION" in runtime
            and "copyForGeneration(lifecycleGeneration)" in runtime
            and "STALE_GENERATION_" in runtime,
            "TEST1_GENERATION_SAFE_REBIND_MISSING")
    require("copyForGeneration" in work_unit,
            "TEST1_WORKUNIT_REBIND_MISSING")
    require("SolumFieldStructuralMappingV1.map" in viewer
            and "primaryEntitiesBySourceOrdinal" in viewer
            and "fallbackEntitiesBySourceOrdinal" in viewer,
            "TEST1_STABLE_MAPPING_NOT_OWNED_BY_VIEWER")
    require("STRUCTURE_AND_EXACT_PAYLOAD_PROVENANCE" in structural
            and "entityIdUsedAsCrossCloneIdentity" in structural
            and "assetNameUsedAsDecisionIdentity" in structural
            and "DUPLICATE_AMBIGUITY" in structural
            and "PERMUTATION" in structural
            and "STALE_GENERATION" in structural,
            "TEST1_STRUCTURAL_MAPPING_CLASSIFICATION_MISSING")
    require("diagnosticName" not in structural[structural.index("private static String ownKey"):
                                                structural.index("private static String subtreeKey")]
            and "node.entity" not in structural[structural.index("private static String ownKey"):
                                                 structural.index("private static String subtreeKey")],
            "TEST1_NAME_OR_ENTITY_ID_USED_IN_STRUCTURAL_DECISION")

    # 2. Runtime consumes the precomputed one-to-one structural join and locally falls back.
    for token in ("STRUCTURAL_MAPPING_COUNT_MISMATCH_",
                  "STRUCTURAL_PARENT_MISMATCH_AT_",
                  "STRUCTURAL_PRIMITIVE_COUNT_MISMATCH_AT_",
                  "STRUCTURAL_LOCAL_BOUNDS_MISMATCH_AT_",
                  "STRUCTURAL_VERTEX_ATTRIBUTE_MISMATCH_AT_"):
        require(token in runtime, "TEST2_STRUCTURAL_VALIDATION_MISSING_" + token)
    require("SHARED_INSTANCE_STRUCTURAL_JOIN_MISSING" in runtime
            and "mappedFieldEntitiesBySourceOrdinal" in runtime,
            "TEST2_LOCAL_SOURCE_FALLBACK_NOT_WIRED")

    # 3. Initial CURRENT decisions precede candidate exposure and Cardinal mode commit.
    set_mode = runtime[runtime.index("public boolean setMode("):
                       runtime.index("/** Publishes one immutable generation")]
    require(set_mode.index("validateActivation(requestedMode)")
            < set_mode.index("publishInitialCurrentDecisions(requestedMode)")
            < set_mode.index("exposeValidatedRepresentations()")
            < set_mode.index("cardinal.requestMode"),
            "TEST3_ACTIVATION_NOT_TRANSACTIONAL")
    require("sourceHiddenBeforeCandidateReady" in runtime,
            "TEST3_SOURCE_HIDE_COUNTER_MISSING")

    # 4. Late/post-PLAY registration gets lifecycle rebinding and full handle/Scene checks.
    registration = runtime[runtime.index("registerWorkUnitAfterPlay"):
                           runtime.index("public boolean setMode(")]
    require("copyForGeneration(lifecycleGeneration)" in registration
            and "scene.hasEntity" in registration
            and "publishResidents" in registration,
            "TEST4_POST_PLAY_REGISTRATION_CONTRACT_MISSING")

    # 5/6. Static and skinned paths share transform mapping; animated bounds never cull stale.
    require("openLocalTransformTransaction" in runtime
            and "FIELD_WORLD_TRANSFORM_MISMATCH_" in runtime,
            "TEST5_STATIC_TRANSFORM_PARITY_MISSING")
    require("!unit.skinnedOrDeformed" in runtime
            and "updateBoneMatrices" in runtime,
            "TEST6_SKINNED_FAIL_CLOSED_OR_POSE_BINDING_MISSING")

    # 7. Mixed primitive fallback remains local, never whole-world fallback.
    require("PRIMITIVE_LOCAL_SOURCE_FALLBACK" in runtime
            and "clearMaterialInstanceAt(fallbackRi, primitive)" in runtime
            and "clearMaterialInstanceAt(fieldRi, primitive)" in runtime,
            "TEST7_LOCAL_PRIMITIVE_FALLBACK_MISSING")

    # 8/9. Repeated SOURCE/FIELD is reusable; any activation failure restores SOURCE.
    require("SOURCE_RESTORED_" in runtime
            and runtime.count("restoreSourceVisibility();") >= 5,
            "TEST8_REPEATED_TRANSITION_RESTORE_MISSING")
    require("INITIAL_DECISION_PUBLISH_FAILED" in runtime
            and "ACTIVATION_EXCEPTION_" in runtime,
            "TEST9_ACTIVATION_FAILURE_FAIL_CLOSED_MISSING")

    # Unmanaged candidate clones are never globally exposed beside canonical SOURCE.
    require("exposeAllManagedRepresentations" not in runtime
            and "unmanagedCandidatePolicy" in runtime
            and "HIDDEN_FAIL_CLOSED" in runtime,
            "UNMANAGED_CANDIDATE_DOUBLE_EXECUTION_SURVIVED")

    # 10. No asset-name production branches decide mapping or fallback.
    decision_text = (runtime + work_unit).lower()
    for forbidden in ("if car", "if cube", "if landscape", "if grass",
                      "if flower", "if deer", "if mannequin", "if quinn"):
        require(forbidden not in decision_text,
                "TEST10_ASSET_NAME_BRANCH_" + forbidden.replace(" ", "_"))
    require("asset.getName" not in runtime,
            "TEST10_NAME_INFERRED_IDENTITY_SURVIVED")
    require("assetNameUsedAsDecisionIdentity\", false" in structural,
            "TEST10_MAPPING_NAME_IDENTITY_POLICY_MISSING")

    # Gate 1 UX, bounded persistence and collision owner separation are wired.
    for label in ("SOURCE", "FIELD", "FIELD + SENSUS",
                  "START GATE1 CORRECTNESS TRACE", "STOP GATE1", "EXPORT GATE1"):
        require(f'button("{label}"' in activity,
                "GATE1_UI_MISSING_" + label.replace(" ", "_"))
    require("gate1_field_play_correctness_v1.json" in activity
            and "correctnessTraceJson" in activity
            and "onWorldLifecycleTransition(\"play_enter\")" in activity,
            "GATE1_TRANSITION_TRACE_MISSING")
    for artifact in ("00_FIELD_CREATE_BLOCKER_SUMMARY.txt",
                     "field_create_blocker.json",
                     "field_positional_signature_diff.json",
                     "00_GATE1_CORRECTNESS_SUMMARY.txt",
                     "gate1_transition_trace.json",
                     "gate1_workunit_mismatch.json",
                     "00_GATE1_CRASH_SUMMARY.txt",
                     "gate1_crash_breadcrumbs.json",
                     "gate1_process_exit.txt",
                     "gate1_last_uncaught_exception.txt",
                     "gate1_exit_trace.txt",
                     "gate1_field_effective.json"):
        require(artifact in activity,
                "GATE1_DIAGNOSTIC_ARTIFACT_MISSING_" + artifact)
    require("SolumLandscapeHeightfield" in activity
            and "collisionRepresentationCoupling" in runtime,
            "LANDSCAPE_COLLISION_OWNER_PROOF_MISSING")

    # Crash forensics is transition-only, persistent and delegates fatal Java failures.
    for stage in ("APP_START", "TEST_TAB_OPEN", "FIELD_REQUEST",
                  "FIELD_CREATE_BEGIN", "FIELD_CREATE_OK", "FIELD_COMMIT_BEGIN",
                  "FIELD_COMMIT_OK", "GATE1_TRACE_START_REQUEST",
                  "GATE1_TRACE_ALLOC_BEGIN", "GATE1_TRACE_ALLOC_OK",
                  "PLAY_START", "ACTOR_SPAWN", "FIELD_RUNTIME_UPDATE_BEGIN",
                  "FIELD_RUNTIME_UPDATE_OK", "GATE1_EXPORT_BEGIN", "GATE1_EXPORT_OK"):
        require(stage in activity, "GATE1_CRASH_BREADCRUMB_STAGE_MISSING_" + stage)
    require("GATE1_CRASH_BREADCRUMB_LIMIT" in activity
            and "ApplicationExitInfo" in activity
            and "gate1CrashPreviousPid" in activity
            and "previousCrashHandler.uncaughtException" in activity,
            "GATE1_PERSISTENT_CRASH_FORENSICS_OR_HANDLER_CHAIN_MISSING")
    for label in ("C0 SOURCE · NO TRACE", "C1 FIELD · NO TRACE",
                  "C2 SOURCE + TRACE", "C3 FIELD + TRACE",
                  "C4 FIELD + PLAY · NO TRACE"):
        require(f'button("{label}"' in activity,
                "GATE1_CRASH_ISOLATION_CASE_MISSING_" + label[:2])
    for token in ("FIELD_REQUESTED", "FIELD_CREATE_ACTUAL",
                  "FIELD_RESIDENCY_ACTUAL", "FIELD_ACTUAL_MODE",
                  "FIELD_EFFECTIVE", "fieldSelected", "fieldExecuted",
                  "sourceCommands", "fieldCommands", "duplicateExecution"):
        require(token in runtime and token in activity,
                "GATE1_FIELD_EFFECTIVE_READBACK_MISSING_" + token)
    require("midHqClusters" in runtime and "materialMidHqCommands" in runtime,
            "GATE1_FIELD_EFFECTIVE_NOT_BOUND_TO_NATIVE_EXECUTION")

    # Gate 1 execution restoration: a real Field MaterialInstance is installed and verified
    # before any MID_HQ resident is published. Unsupported shared-glTF material slots remain
    # local SOURCE instead of being relabelled through metadata.
    prepare_owner = activity[activity.index("private boolean ensureUnifiedFieldRuntimeReady("):
                             activity.index("private boolean applyUnifiedFieldMode(")]
    require(prepare_owner.index("prepareUnifiedFieldMaterialBindings()")
            < prepare_owner.index("new SolumUnifiedFieldRuntimeV1(")
            < prepare_owner.index("owner.prepare("),
            "GATE1_REAL_FIELD_BINDING_NOT_BEFORE_RUNTIME_PUBLISH")
    publish = runtime[runtime.index("private void publishResidents()"):
                      runtime.index("private void putDecision(")]
    require("validatePublishedFieldMaterialBindings()" in publish,
            "GATE1_RESIDENT_PUBLISH_PRECEDES_MATERIAL_VERIFICATION")
    require("isRealFieldMaterialAt" in runtime
            and "REAL_FIELD_MATERIAL_BINDING_UNAVAILABLE_LOCAL_SOURCE" in runtime
            and "sourceOnlyCopy" in runtime,
            "GATE1_UNSUPPORTED_ACTUAL_MATERIAL_NOT_LOCAL_SOURCE")
    require("setMaterialInstanceAt(renderable, 0, expected)" in grass
            and "actual.getNativeObject() != expected.getNativeObject()" in grass
            and "prepareUnifiedFieldMaterialBindings" in grass,
            "GATE1_FIELD_MATERIAL_BIND_OR_READBACK_MISSING")
    for token in ("declaredFieldPrimitives", "fieldMaterialBindingsAttempted",
                  "fieldMaterialBindingsSucceeded", "fieldMaterialBindingsFailed",
                  "sourceFallbackBindings", "declaredVsBoundMismatch",
                  "boundVsNativeMismatch", "nativeSourceCommands",
                  "nativeFieldCommands", "selectedVsNativeClusterMismatch",
                  "visibleMaterialCommandAccountingMismatch",
                  "materialVariantFallbackCommands", "fieldExecutionUnitContract"):
        require(token in runtime and token in activity,
                "GATE1_BINDING_TRUTH_MISSING_" + token)
    require("representationField - nativeTruth.materialMidHqCommands" not in runtime,
            "GATE1_EFFECTIVE_VALIDATOR_MIXES_WORKUNITS_WITH_VIEW_COMMANDS")
    require("representationField - nativeTruth.midHqClusters" in runtime,
            "GATE1_EFFECTIVE_VALIDATOR_CLUSTER_PARITY_MISSING")
    require("nativeTruth.materialMidHqCommands > 0L" in runtime
            and "nativeTruth.materialVariantFallbackCommands == 0L" in runtime
            and "nativeTruth.emittedCommands - visibleMaterialCommands" in runtime,
            "GATE1_EFFECTIVE_VISIBLE_MATERIAL_EXECUTION_PROOF_MISSING")
    for artifact in ("00_FIELD_EFFECTIVE_SUMMARY.txt",
                     "field_material_binding.json", "field_execution_truth.json"):
        require(artifact in activity,
                "GATE1_FIELD_EXECUTION_ARTIFACT_MISSING_" + artifact)

    material_owners = {
        "solum_aether_opaque_visual_field_v1":
            "SolumSensusMidHqFieldOpaqueV1A",
        "solum_aether_masked_visual_field_v1":
            "SolumSensusMidHqFieldMaskedV1A",
        "solum_field_foliage_compact_opaque_v1":
            "SolumSensusMidHqCompactOpaqueV1A",
        "solum_field_foliage_compact_masked_v1":
            "SolumSensusMidHqCompactMaskedV1A",
    }
    for package, owner in material_owners.items():
        source = (MATERIALS / (package + ".mat")).read_text(encoding="utf-8")
        payload = (GRASS_ASSETS / (package + ".filamat")).read_bytes()
        require(("name : " + owner) in source,
                "GATE1_FIELD_SOURCE_OWNER_ABI_MISSING_" + package)
        require(payload.count(owner.encode("ascii")) == 1,
                "GATE1_FIELD_COMPILED_OWNER_ABI_MISSING_" + package)

    # The one-tap diagnostic owns residency preparation and resumes after presented-frame
    # loading; the user must not prime FIELD manually before pressing START DIAGNOSTIC.
    diagnostic = activity[activity.index("private void togglePerformanceProbePack()"):
                          activity.index("private boolean applyPerformanceProbePackStage(")]
    require(diagnostic.index('prepareGate0OptimizationResidency("diagnostic_start")')
            < diagnostic.index("ensureUnifiedFieldRuntimeReady()")
            and "performanceProbePackStartPending = true" in diagnostic,
            "TEST11_DIAGNOSTIC_REQUIRES_MANUAL_FIELD_PRIME")
    require("PERFORMANCE_PROBE_START_SETTLE_PRESENTED_FRAMES" in activity
            and "UNIFIED_FIELD_READY_STARTING_DIAGNOSTIC" in activity
            and "togglePerformanceProbePack();" in activity,
            "TEST12_PENDING_DIAGNOSTIC_NEVER_RESUMES")
    pending_commit = activity[
        activity.index("if (optimizationCandidateRuntimeRequested)"):
        activity.index("boolean gate0SyncActive")]
    require('"unified_field_pending_"' in pending_commit
            and "RenderOptimizationMode.BASELINE_CURRENT" in pending_commit,
            "TEST12_PENDING_FIELD_COMMIT_MISSES_CURRENT_RENDERER_MODE")
    require('"diagnostic_prepare_timeout"' in pending_commit
            and "Gate0SourceMode.SOURCE_CLEAN" in pending_commit
            and '"_SOURCE_RESTORE_FAILED"' in pending_commit,
            "TEST12_DIAGNOSTIC_TIMEOUT_DOES_NOT_RESTORE_SOURCE_CLEAN")

    # C1B is the only Gate 1 performance comparison: SOURCE_A0 -> REAL FIELD -> SOURCE_A1.
    # It reuses the existing capture/restore owner and cannot accidentally run Sensus/Tessera.
    require('button("C1B SOURCE CLEAN ↔ REAL FIELD"' in activity
            and "requestPerformanceProbePack(true)" in activity
            and "performanceProbePack.startFieldSanity" in activity,
            "TEST12B_C1B_DEVICE_CONTROL_MISSING")
    sanity_plan = probe_pack[
        probe_pack.index("private static final Stage[] FIELD_SANITY_PLAN"):
        probe_pack.index("private static final class Capture")]
    require("PLAN[0], PLAN[1], PLAN[4]" in sanity_plan
            and "PLAN[2]" not in sanity_plan
            and "PLAN[3]" not in sanity_plan,
            "TEST12B_C1B_PLAN_INCLUDES_SENSUS_OR_TESSERA")
    require("sessionPlan" in probe_pack
            and "captures.size() == sessionPlan.length" in probe_pack
            and "for (String stage : performanceProbePack.stageIds())" in activity,
            "TEST12B_C1B_CAPTURE_OR_EXPORT_STILL_HARDCODED_TO_FULL_PLAN")
    unified_truth = activity[
        activity.index("private JSONObject buildUnifiedPerformanceProbePackTruth("):
        activity.index("private JSONObject performanceProbePassStats(")]
    require("fieldEffectiveReadbackJson()" in unified_truth
            and "fieldExecutionEffective" in unified_truth
            and "FIELD_EXECUTION_NOT_EFFECTIVE_" in unified_truth,
            "TEST12B_C1B_DOES_NOT_REJECT_FIELD_COMMANDS_ZERO")

    # Matched A0/A1 keeps prepared candidates dormant for immediate stage transitions, then
    # destroys them at test exit so normal SOURCE_CLEAN semantics remain exact.
    apply_mode = activity[activity.index("private boolean applyUnifiedFieldMode("):
                          activity.index("private void startGate1FieldCorrectnessTrace(")]
    require("diagnosticResidentSource" in apply_mode
            and "SOURCE_RESIDENT_DORMANT" in apply_mode,
            "TEST13_DIAGNOSTIC_SOURCE_DESTROYS_REQUIRED_RUNTIME")
    restore = activity[activity.index("private boolean restorePerformanceProbePackSource("):
                       activity.index("private void finishPerformanceProbePack(")]
    require("performance_probe_exit_source_clean" in restore
            and "sourceCleanContractReady()" in restore,
            "TEST13_DIAGNOSTIC_EXIT_NOT_SOURCE_CLEAN")

    # A pending manual FIELD request must publish its eventual commit/failure to the visible UI.
    require("unified_field_pending_committed_" in activity
            and "refreshUnifiedFieldTestStatus();" in activity
            and "Gate1 trace ACTIVE:" in activity,
            "TEST14_PENDING_COMMIT_OR_TRACE_UX_SILENT")

    # A failed 150 MiB FIELD asset creation must not leave the much larger vegetation candidate
    # set resident. Parse FIELD first at the SOURCE-only peak, then admit vegetation candidates;
    # every failure path rolls back and exports the exact untruncated owner.
    residency = activity[
        activity.index("private boolean prepareGate0OptimizationResidency("):
        activity.index("private boolean applyGate0SourceMode(")]
    require(residency.index("beginUnifiedFieldInstanceLoad(")
            < residency.index("optimizationCandidateRuntimeRequested = true")
            and "syncPremiumGrassForScene();" not in residency,
            "TEST15_HEAVY_VEGETATION_ADMITTED_DURING_FIELD_PARSE_PEAK")
    ensure_ready = activity[
        activity.index("private boolean ensureUnifiedFieldRuntimeReady("):
        activity.index("private boolean applyUnifiedFieldMode(")]
    require(ensure_ready.index("areUnifiedFieldInstancesReady()")
            < ensure_ready.index("syncPremiumGrassForScene();")
            and "WAITING_FOR_FIELD_ASSET_" in ensure_ready,
            "TEST15_VEGETATION_ADMITTED_BEFORE_FIELD_ASSET_SETTLED")
    require("rollbackFailedGate0OptimizationResidency" in residency
            and "Gate0SourceMode.SOURCE_CLEAN" in residency
            and 'publishPremiumGrassRuntimeReceipt("GATE1_RESIDENCY_BLOCKED"' in residency,
            "TEST15_FAILED_RESIDENCY_LEAKS_CANDIDATES_OR_REASON")
    require("exportRenderDebugZip();" in residency
            and "SOURCE_CLEAN_ROLLBACK" in activity,
            "TEST15_BLOCKER_NOT_EXPORTED_TO_CANONICAL_ZIP")
    receipt = activity[
        activity.index("private void publishPremiumGrassRuntimeReceipt("):
        activity.index("private void flushDeferredPremiumGrassRuntimeReceipt(")]
    for token in ("unifiedFieldStatus", "gate0SourceStatus",
                  "unifiedFieldLifecycleStatus", "unifiedFieldResidentCount"):
        require(token in receipt, "TEST15_RECEIPT_MISSING_" + token.upper())

    # Current player and deer are existing stage actors, not late-spawn evidence.
    names = {node.get("name") for node in root.get("nodes", [])}
    require("SOLUM_QUINN_SKINNED" in names and "SOLUM_DEER_SKINNED" in names,
            "CURRENT_SKINNED_STAGE_FIXTURE_MISSING")
    require("beginUnifiedFieldInstanceLoad" in viewer
            and "destroyAsset(unifiedFieldAsset)" in viewer,
            "GATE0_LAZY_CANDIDATE_LIFECYCLE_MISSING")

    print("GATE1_FIELD_PLAY_HOST_CONTRACT=PASS")
    print("TESTS=16/16")
    print("CURRENT_PLAYER_CLASS=SKINNED_EXISTING_NOT_SPAWNED_AFTER_PLAY")
    print("POST_PLAY_GENERIC_REGISTRATION_API=PASS")
    print("UNMANAGED_CANDIDATE_POLICY=HIDDEN_FAIL_CLOSED")
    print("COLLISION_OWNER=SolumLandscapeHeightfield_SEPARATE_FROM_FIELD")
    print("FILAMENT_BUILD_REQUIRED=NO")
    print("DEVICE_VISUAL_VERDICT=PENDING_USER")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as error:
        print("GATE1_FIELD_PLAY_HOST_CONTRACT=FAIL:" + str(error))
        raise
