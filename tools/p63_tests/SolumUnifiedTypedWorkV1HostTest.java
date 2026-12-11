package com.solum.engine.render.field;

/** Pure-host behavioral checks for immutable typed WorkUnit messages. */
public final class SolumUnifiedTypedWorkV1HostTest {
    private static void require(boolean value, String reason) {
        if (!value) throw new AssertionError(reason);
    }

    private static SolumUnifiedTypedWorkV1.RevisionVector revisions(long camera) {
        return new SolumUnifiedTypedWorkV1.RevisionVector(
            1L, 2L, 3L, 4L, 5L, 6L, 7L, 8L, 9L, 10L, 11L, camera, 13L);
    }

    public static void main(String[] args) {
        SolumUnifiedTypedWorkV1.RevisionVector stable = revisions(12L);
        SolumUnifiedTypedWorkV1.RevisionVector cameraMoved = revisions(99L);
        require(cameraMoved.matches(stable,
            SolumUnifiedTypedWorkV1.STATIC_GEOMETRY_PREPARED),
            "CAMERA_INVALIDATED_STATIC_GEOMETRY");
        require(!cameraMoved.matches(stable,
            SolumUnifiedTypedWorkV1.CURRENT_VIEW_RESOLVE),
            "CAMERA_FAILED_TO_INVALIDATE_CURRENT_VIEW");

        SolumUnifiedTypedWorkV1.WorkUnitInput unit =
            new SolumUnifiedTypedWorkV1.WorkUnitInput(
                1001L, 1L, 2L, 3L, 4L, 10, 20, 50, 22,
                7L, "MASKED", false, stable);
        SolumUnifiedTypedWorkV1.InputSnapshot input =
            new SolumUnifiedTypedWorkV1.InputSnapshot(41L,
                new SolumUnifiedTypedWorkV1.WorkUnitInput[] {unit});
        SolumUnifiedTypedWorkV1.SensusEvaluation sensus =
            new SolumUnifiedTypedWorkV1.SensusEvaluation(
                41L, 1001L, SolumUnifiedTypedWorkV1.SensusState.NEED,
                4L, 12L, 1L, "CURRENT_FRUSTUM",
                SolumUnifiedTypedWorkV1.ReasonCode.NONE);
        SolumUnifiedTypedWorkV1.FieldCandidate candidate =
            new SolumUnifiedTypedWorkV1.FieldCandidate(
                SolumUnifiedTypedWorkV1.FieldState.AVAILABLE_EQUIVALENT,
                20, 22, SolumUnifiedTypedWorkV1.STABLE_SURFACE_MATERIAL_TRUTH,
                stable, SolumUnifiedTypedWorkV1.ReasonCode.NONE);
        SolumUnifiedTypedWorkV1.FieldEvaluation field =
            new SolumUnifiedTypedWorkV1.FieldEvaluation(
                41L, 1001L, new SolumUnifiedTypedWorkV1.FieldCandidate[] {candidate},
                SolumUnifiedTypedWorkV1.ReasonCode.NONE);
        SolumUnifiedTypedWorkV1.TesseraEvaluation tessera =
            new SolumUnifiedTypedWorkV1.TesseraEvaluation(
                41L, 1001L, SolumUnifiedTypedWorkV1.TesseraState.CURRENT,
                SolumUnifiedTypedWorkV1.STATIC_GEOMETRY_PREPARED,
                stable, 0L, 0L, 0L,
                SolumUnifiedTypedWorkV1.ReasonCode.CAMERA_CURRENT_REQUIRED);
        SolumUnifiedTypedWorkV1.EvaluationBundle bundle =
            new SolumUnifiedTypedWorkV1.EvaluationBundle(
                41L,
                new SolumUnifiedTypedWorkV1.SensusEvaluation[] {sensus},
                new SolumUnifiedTypedWorkV1.FieldEvaluation[] {field},
                new SolumUnifiedTypedWorkV1.TesseraEvaluation[] {tessera});
        require(bundle.matches(input), "SAME_GENERATION_BUNDLE_REJECTED");

        SolumUnifiedTypedWorkV1.EvaluationBundle stale =
            new SolumUnifiedTypedWorkV1.EvaluationBundle(
                42L,
                new SolumUnifiedTypedWorkV1.SensusEvaluation[] {sensus},
                new SolumUnifiedTypedWorkV1.FieldEvaluation[] {field},
                new SolumUnifiedTypedWorkV1.TesseraEvaluation[] {tessera});
        require(!stale.matches(input), "MIXED_GENERATION_BUNDLE_ACCEPTED");

        boolean duplicateRejected = false;
        try {
            new SolumUnifiedTypedWorkV1.InputSnapshot(43L,
                new SolumUnifiedTypedWorkV1.WorkUnitInput[] {unit, unit});
        } catch (IllegalArgumentException expected) {
            duplicateRejected = true;
        }
        require(duplicateRejected, "DUPLICATE_CANONICAL_ID_ACCEPTED");

        SolumUnifiedTypedWorkV1.WorkUnitDecision source =
            new SolumUnifiedTypedWorkV1.WorkUnitDecision(
                1001L, SolumUnifiedTypedWorkV1.Admission.ADMIT,
                SolumUnifiedTypedWorkV1.Representation.SOURCE,
                SolumUnifiedTypedWorkV1.Reuse.CURRENT,
                SolumUnifiedTypedWorkV1.UpdateMode.RENDER_RATE,
                10, 50, 50, SolumUnifiedTypedWorkV1.ReasonCode.BASELINE_SOURCE);
        SolumUnifiedTypedWorkV1.WorkUnitDecision[] sourceArray = {source};
        SolumUnifiedTypedWorkV1.DecisionGeneration generation =
            new SolumUnifiedTypedWorkV1.DecisionGeneration(
                41L, 1L, SolumUnifiedTypedWorkV1.RequestedMode.BASELINE_SOURCE,
                SolumUnifiedTypedWorkV1.RequestedMode.BASELINE_SOURCE,
                true, SolumUnifiedTypedWorkV1.ReasonCode.NONE, sourceArray);
        sourceArray[0] = null;
        require(generation.get(0) == source, "DECISION_ARRAY_NOT_IMMUTABLE");
        require(source.representation == SolumUnifiedTypedWorkV1.Representation.SOURCE
                && source.reuse == SolumUnifiedTypedWorkV1.Reuse.CURRENT,
            "BASELINE_NOT_SOURCE_CURRENT");

        System.out.println("UNIFIED_TYPED_WORK_MODEL_HOST_TEST=PASS");
        System.out.println("TYPED_REVISION_SLOTS="
            + SolumUnifiedTypedWorkV1.RevisionDomain.values().length);
        System.out.println("CAMERA_INDEPENDENT_STATIC_VALIDITY=PASS");
        System.out.println("MIXED_GENERATION_REJECTION=PASS");
        System.out.println("BASELINE_SOURCE_CURRENT_NOOP=PASS");
    }
}
