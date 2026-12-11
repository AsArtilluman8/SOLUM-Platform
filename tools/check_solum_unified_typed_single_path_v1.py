#!/usr/bin/env python3
"""Bounded static/behavioral gate for Unified Typed Single-Path Phase A."""

from pathlib import Path
import re
import subprocess
import tempfile


ROOT = Path(__file__).resolve().parents[1]
JAVA = ROOT / "apps/engine/src/main/java/com/solum/engine"
MODEL = JAVA / "render/field/SolumUnifiedTypedWorkV1.java"
UNIT = JAVA / "render/field/SolumCanonicalWorkUnitV1.java"
CONDUCTOR = JAVA / "runtime/renderexperiments/SolumSensusConductor.java"
RUNTIME = JAVA / "render/field/SolumUnifiedFieldRuntimeV1.java"
HOST = ROOT / "tools/p63_tests/SolumUnifiedTypedWorkV1HostTest.java"
MILESTONE = Path("/storage/emulated/0/Download/SOLUM_UNIFIED_WORKUNIT_FIELDBLOCK_V2_MILESTONE.txt")


def require(value: bool, reason: str) -> None:
    if not value:
        raise AssertionError(reason)


def main() -> int:
    model = MODEL.read_text(encoding="utf-8")
    unit = UNIT.read_text(encoding="utf-8")
    conductor = CONDUCTOR.read_text(encoding="utf-8")
    runtime = RUNTIME.read_text(encoding="utf-8")
    milestone = MILESTONE.read_text(encoding="utf-8")

    revisions = [
        "WORLD_REV", "GEOMETRY_REV", "MATERIAL_REV", "TRANSFORM_REV",
        "DEFORMATION_REV", "LIGHT_REV", "SHADOW_REV", "ENVIRONMENT_REV",
        "WEATHER_REV", "CLOUD_DENSITY_REV", "CLOUD_LIGHT_REV", "CAMERA_REV",
        "RESOURCE_REV",
    ]
    require(all(name in model for name in revisions), "TYPED_REVISION_VECTOR_INCOMPLETE")
    for mask in ("STATIC_GEOMETRY_PREPARED", "STABLE_SURFACE_MATERIAL_TRUTH",
                 "VEGETATION_DYNAMIC_DELTA", "SHADOW_WORLD_INTERMEDIATE",
                 "CLOUD_DENSITY_WORLD", "CLOUD_LIGHTING_STATE",
                 "CLOUD_CURRENT_VIEW", "CURRENT_VIEW_RESOLVE"):
        require(mask in model, "DEPENDENCY_MASK_MISSING_" + mask)

    require("typedRevisions()" in unit and "typedInput()" in unit
            and "nextTypedRevision" in unit,
            "CANONICAL_TYPED_WORKUNIT_BRIDGE_MISSING")
    require("FieldUnitRegistry" not in model + conductor
            and "TesseraObjectRegistry" not in model + conductor
            and "SensusChunkRegistry" not in model + conductor
            and "CardinalEntityRegistry" not in model + conductor,
            "PARALLEL_REGISTRY_FOUND")

    require("buildAndPublishUnifiedDecision" in conductor
            and "AtomicReference<SolumUnifiedTypedWorkV1.DecisionGeneration>" in conductor,
            "CONDUCTOR_PUBLICATION_OWNER_MISSING")
    require(model.count("AtomicReference") == 0 and model.count(".set(generation)") == 0,
            "EVALUATOR_CAN_PUBLISH_GENERATION")
    require(conductor.count("unifiedPublishedDecision.set(generation)") == 1,
            "MULTIPLE_DECISION_PUBLICATION_SITES")
    require("evaluators.matches(input)" in conductor
            and "DECISION_GENERATION_INCOMPLETE" in conductor,
            "MIXED_INPUT_GENERATION_FAIL_CLOSED_MISSING")
    require("sourceCurrentDecision" in conductor
            and "RequestedMode.BASELINE_SOURCE" in conductor
            and "Representation.SOURCE" in conductor
            and "Reuse.CURRENT" in conductor,
            "BASELINE_SOURCE_NOOP_MISSING")
    require("recordUnifiedPresented" in conductor
            and "unifiedConsumedGeneration" in conductor
            and "unifiedPresentedGeneration" in conductor,
            "REQUESTED_ACTUAL_PRESENTED_READBACK_MISSING")
    for counter in ("candidateWorkUnits", "admittedWorkUnits",
                    "provenSkippedWorkUnits", "currentWorkUnits",
                    "fallbackWorkUnits", "updateCandidates",
                    "updatesExecuted", "updatesSkippedUnchanged",
                    "forcedCurrentUpdates"):
        require(counter in conductor, "UNIFIED_COUNTER_MISSING_" + counter)
    for field in ("OWNER", "REASON_CODE", "INPUT_STATE", "EXPECTED",
                  "ACTUAL", "ACTION_TAKEN"):
        require(field in conductor, "FAILURE_DIAGNOSTIC_FIELD_MISSING_" + field)
    require("restoreSourceVisibility" in runtime and "publishDecisions" in runtime,
            "EXISTING_SOURCE_CARDINAL_EXECUTOR_LOST")

    gate_match = re.search(r"VALUE_GATE_MS=(\d+\.\d+)", milestone)
    bound_match = re.search(r"COMBINED_DISJOINT_BOUND_MS=(\d+\.\d+)", milestone)
    require(gate_match is not None and bound_match is not None,
            "VALUE_LEDGER_FIELDS_MISSING")
    gate = float(gate_match.group(1))
    bound = float(bound_match.group(1))
    require(bound < gate, "VALUE_GATE_EXPECTED_FAIL_CHANGED")

    with tempfile.TemporaryDirectory(prefix="solum_typed_v1_") as tmp:
        command = [
            "javac", "-d", tmp, str(MODEL), str(HOST),
        ]
        subprocess.run(command, check=True, cwd=ROOT)
        result = subprocess.run([
            "java", "-cp", tmp,
            "com.solum.engine.render.field.SolumUnifiedTypedWorkV1HostTest",
        ], check=True, cwd=ROOT, text=True, capture_output=True)
        require("UNIFIED_TYPED_WORK_MODEL_HOST_TEST=PASS" in result.stdout,
                "MODEL_HOST_TEST_DID_NOT_PASS")

    print("SEMANTIC_SCHEMA_HOST_PASS=YES")
    print("CONDUCTOR_SINGLE_WRITER_PASS=YES")
    print("TYPED_REVISION_SLOTS=13")
    print("PARALLEL_REGISTRY_CREATED=NO")
    print("BASELINE_SOURCE_NOOP=PASS")
    print(f"COMBINED_DISJOINT_OPPORTUNITY_MS={bound:.6f}")
    print(f"EXPENSIVE_NATIVE_VALUE_GATE_MS={gate:.6f}")
    print("EXPENSIVE_NATIVE_VALUE_GATE=FAIL")
    print("FILAMENT_PATCH=NO")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
