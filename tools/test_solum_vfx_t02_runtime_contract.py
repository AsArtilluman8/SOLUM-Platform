#!/usr/bin/env python3
"""T02 causal contract: backend impact feedback must reach the Runtime sink after dispatch only."""

from __future__ import annotations

import os
import pathlib
import subprocess
import tempfile


ROOT = pathlib.Path(__file__).resolve().parents[1]
SRC = ROOT / "apps/engine/src/main/java/com/solum/engine/vfx"
SDK = pathlib.Path(os.environ.get("ANDROID_SDK_ROOT", "/data/data/com.termux/files/home/android-sdk"))
ANDROID_JAR = SDK / "platforms/android-34/android.jar"
CLASSES = ROOT / "apps/engine/build/intermediates/javac/debug/compileDebugJavaWithJavac/classes"

HARNESS = r'''
package com.solum.engine.vfx;

public final class T02RuntimeHarness {
    private static final class Sink implements SolumVfxWorldEffectSink {
        int count;
        boolean fail;
        @Override public Result request(SolumVfxWorldEffectRequest request) {
            if (request == null || request.type == SolumVfxWorldEffectRequest.Type.NONE) {
                throw new IllegalStateException("sink_invalid_request");
            }
            if (fail) throw new IllegalStateException("sink_injected_failure");
            count++;
            return Result.ACCEPTED;
        }
    }

    private static final class Backend implements SolumVfxBackend {
        private final Sink sink;
        private SolumVfxImpactOutcome outcome = SolumVfxImpactOutcome.NONE;
        private int expectedSinkBeforeDispatch;
        private boolean simulatingNoVisible;
        private int deactivations;
        Backend(Sink sink) { this.sink = sink; }
        @Override public String getName() { return "T02_FAKE"; }
        @Override public boolean supports(SolumVfxContract.SystemDefinition ignored) { return false; }
        @Override public void beginFrame(SolumVfxFrameContext ignored) { }
        @Override public SolumVfxDispatchResult dispatchParticle(
                SolumVfxContract.SystemDefinition ignored, SolumVfxParticleRequest request) {
            return SolumVfxDispatchResult.noVisibleOutput("PARTICLE_UNUSED");
        }
        @Override public boolean supportsHero(SolumVfxCompiledRecipe recipe) { return recipe != null; }
        @Override public SolumVfxDispatchResult dispatchHero(SolumVfxHeroRequest request) {
            require(sink.count == expectedSinkBeforeDispatch,
                "world_effect_emitted_before_backend_feedback");
            if (simulatingNoVisible) {
                return SolumVfxDispatchResult.simulatingNoVisibleOutput(
                    "T02_FAKE_SIMULATING_NO_VISIBLE");
            }
            return new SolumVfxDispatchResult("T02_FAKE", 1, 1, 0, 1, 1, 0, 0,
                0L, 1, 0L, true).withImpactOutcome(outcome);
        }
        @Override public void endFrame() { }
        @Override public void abortFrame(String reason) { }
        @Override public void deactivate(String reason) { deactivations++; }
        @Override public void release() { }
    }

    public static void main(String[] args) {
        testSpacePoseContract();
        SolumVfxRecipeCompiler.Result compiled = new SolumVfxRecipeCompiler().compile(
            SolumVfxRecipe.reactiveImpact());
        require(compiled.accepted(), "reactive_recipe_rejected");
        Sink sink = new Sink();
        Backend backend = new Backend(sink);
        SolumVfxRuntimeState state = new SolumVfxRuntimeState();
        SolumVfxRuntime runtime = new SolumVfxRuntime(
            SolumVfxContract.unavailable("t02_fake_contract"), state);
        runtime.setBackend(backend);
        runtime.setWorldEffectSink(sink);
        backend.simulatingNoVisible = true;
        request(runtime, compiled.compiled, 3L);
        require(backend.deactivations == 0
                && state.executionStatus.startsWith("SIMULATING_NO_VISIBLE_OUTPUT_"),
            "accepted_invisible_simulation_was_deactivated");
        backend.simulatingNoVisible = false;
        SolumVfxImpactEvent impact = new SolumVfxImpactEvent(
            1, 2, 3, 0, 1, 0, 0, -1, 0, 0, -4, 0, 2.0f, "t02", "target",
            SolumVfxRecipe.SurfaceSemantic.STONE, "STONE", "matter.stone", 77L, 4L);
        backend.outcome = new SolumVfxImpactOutcome(
            SolumVfxImpactOutcome.Source.SCENE_QUERY, impact, 0.25f, "T02_QUERY",
            "QUERY_HIT_T02_QUERY", 1, 1);
        request(runtime, compiled.compiled, 4L);
        require(sink.count == 1, "real_query_impact_not_relayed_after_dispatch");
        require(state.v2QueryImpactOutcomes == 1 && state.worldEffectAccepted == 1,
            "runtime_query_receipt_missing");
        backend.expectedSinkBeforeDispatch = 1;
        request(runtime, compiled.compiled, 4L);
        require(sink.count == 1, "duplicate_event_emitted_world_effect");
        backend.outcome = SolumVfxImpactOutcome.NONE;
        request(runtime, compiled.compiled, 5L);
        require(sink.count == 1 && state.worldEffectRequests == 1,
            "no_hit_emitted_world_effect");
        SolumVfxImpactEvent secondImpact = new SolumVfxImpactEvent(
            4, 5, 6, 0, 1, 0, 0, -1, 0, 0, -3, 0, 3.0f, "t02", "target",
            SolumVfxRecipe.SurfaceSemantic.STONE, "STONE", "matter.stone", 88L, 6L);
        backend.outcome = new SolumVfxImpactOutcome(
            SolumVfxImpactOutcome.Source.SCENE_QUERY, secondImpact, 0.2f, "T02_QUERY",
            "QUERY_HIT_T02_QUERY", 1, 1);
        backend.expectedSinkBeforeDispatch = 1;
        request(runtime, compiled.compiled, 6L);
        require(sink.count == 2 && state.worldEffectAccepted == 2,
            "new_event_not_relayed");
        backend.outcome = new SolumVfxImpactOutcome(
            SolumVfxImpactOutcome.Source.SCENE_QUERY, impact, 0.25f, "T02_QUERY",
            "QUERY_HIT_T02_QUERY", 1, 1);
        backend.expectedSinkBeforeDispatch = 2;
        request(runtime, compiled.compiled, 4L);
        require(sink.count == 2 && state.worldEffectDuplicatesSuppressed >= 2,
            "a_b_a_duplicate_event_not_suppressed");
        SolumVfxImpactEvent editorPreviewImpact = new SolumVfxImpactEvent(
            2, 3, 4, 0, 1, 0, 0, -1, 0, 0, -1, 0, 1.0f,
            "EDITOR_PREVIEW", "fixture", SolumVfxRecipe.SurfaceSemantic.STONE,
            "STONE", "EDITOR_PREVIEW_STONE", 90L, 7L,
            SolumVfxImpactEvent.Authority.EDITOR_PREVIEW);
        backend.outcome = new SolumVfxImpactOutcome(
            SolumVfxImpactOutcome.Source.CALLER_AUTHORITATIVE, editorPreviewImpact,
            0.0f, "EDITOR_PREVIEW", "EDITOR_PREVIEW_FIXTURE", 1, 1);
        backend.expectedSinkBeforeDispatch = 2;
        request(runtime, compiled.compiled, 7L);
        require(sink.count == 2
                && "SUPPRESSED_EDITOR_PREVIEW".equals(state.lastWorldEffect),
            "editor_preview_mutated_gameplay_world");
        backend.outcome = new SolumVfxImpactOutcome(
            SolumVfxImpactOutcome.Source.SCENE_QUERY, impact, 0.25f, "T02_QUERY",
            "QUERY_HIT_T02_QUERY", 1, 1);
        request(runtime, compiled.compiled, 9L);
        require(sink.count == 2 && state.lastImpactOutcome.contains("STALE_IMPACT_REVISION"),
            "stale_impact_revision_not_rejected");
        SolumVfxImpactEvent failingImpact = new SolumVfxImpactEvent(
            7, 8, 9, 0, 1, 0, 0, -1, 0, 0, -2, 0, 1.0f, "t02", "target",
            SolumVfxRecipe.SurfaceSemantic.STONE, "STONE", "matter.stone", 99L, 8L);
        backend.outcome = new SolumVfxImpactOutcome(
            SolumVfxImpactOutcome.Source.SCENE_QUERY, failingImpact, 0.1f, "T02_QUERY",
            "QUERY_HIT_T02_QUERY", 1, 1);
        sink.fail = true;
        request(runtime, compiled.compiled, 8L);
        require(state.worldEffectErrors == 1 && state.backendErrors == 0
                && !state.backendFaultLatched,
            "world_sink_error_misclassified_as_backend_failure");
        require(state.backendErrors == 0 && !state.backendFaultLatched,
            "backend_error_hidden_by_sink_count_assertion");
        require(state.backendDispatches == 9,
            "t02_runtime_dispatch_sequence_incomplete");
        System.out.println("SOLUM_VFX_T02_RUNTIME_CONTRACT=PASS");
    }

    private static void testSpacePoseContract() {
        float[] point = new float[3];
        SolumVfxSpacePose base = SolumVfxSpacePose.identity("same_owner", 7, 1, 2, 3);
        SolumVfxSpacePose translated = SolumVfxSpacePose.identity("same_owner", 8, 4, 2, 3);
        SolumVfxSpacePose rotated = new SolumVfxSpacePose("same_owner", 8,
            SolumVfxSpacePose.Availability.LIVE, 1, 2, 3,
            0, 0, -1, 0, 1, 0, 1, 0, 0);
        base.transformPoint(0, 0, 1, point);
        require(close(point[0], 1) && close(point[1], 2) && close(point[2], 4),
            "space_base_coordinate_mismatch");
        translated.transformPoint(0, 0, 1, point);
        require(close(point[0], 4) && close(point[1], 2) && close(point[2], 4),
            "space_translation_coordinate_mismatch");
        rotated.transformPoint(0, 0, 1, point);
        require(close(point[0], 2) && close(point[1], 2) && close(point[2], 3),
            "space_rotation_coordinate_mismatch");
        require(base.ownerId.equals(translated.ownerId) && base.ownerId.equals(rotated.ownerId)
                && translated.revision == base.revision + 1
                && rotated.revision == base.revision + 1,
            "space_same_owner_revision_contract_failed");

        float[] positiveScale = {
            2, 0, 0, 0,
            0, 3, 0, 0,
            0, 0, 4, 0,
            5, 6, 7, 1
        };
        SolumVfxSpacePose scaled = SolumVfxSpacePose.fromColumnMajor(
            "scaled", 1, SolumVfxSpacePose.Availability.LIVE, positiveScale);
        require(scaled.isLive() && scaled.scaleRemoved
                && scaled.validation == SolumVfxSpacePose.Validation.VALID,
            "positive_nonuniform_scale_not_supported_as_declared");
        scaled.transformPoint(0, 0, 1, point);
        require(close(point[0], 5) && close(point[1], 6) && close(point[2], 8),
            "scaled_pose_changed_orientation_or_position");

        SolumVfxSpacePose nonfinite = new SolumVfxSpacePose("bad", 1,
            SolumVfxSpacePose.Availability.LIVE, Float.NaN, 0, 0,
            1, 0, 0, 0, 1, 0, 0, 0, 1);
        require(!nonfinite.isLive()
                && nonfinite.validation == SolumVfxSpacePose.Validation.NONFINITE_POSITION,
            "nonfinite_position_not_rejected");
        SolumVfxSpacePose zero = new SolumVfxSpacePose("bad", 1,
            SolumVfxSpacePose.Availability.LIVE, 0, 0, 0,
            0, 0, 0, 0, 1, 0, 0, 0, 1);
        require(!zero.isLive() && zero.validation == SolumVfxSpacePose.Validation.ZERO_AXIS,
            "zero_axis_not_rejected");
        SolumVfxSpacePose collinear = new SolumVfxSpacePose("bad", 1,
            SolumVfxSpacePose.Availability.LIVE, 0, 0, 0,
            1, 0, 0, 1, 0, 0, 0, 0, 1);
        require(!collinear.isLive()
                && collinear.validation == SolumVfxSpacePose.Validation.COLLINEAR_AXES,
            "collinear_basis_not_rejected");
        SolumVfxSpacePose shear = new SolumVfxSpacePose("bad", 1,
            SolumVfxSpacePose.Availability.LIVE, 0, 0, 0,
            1, 0, 0, 0.2f, 1, 0, 0, 0, 1);
        require(!shear.isLive()
                && shear.validation == SolumVfxSpacePose.Validation.SHEARED_BASIS,
            "sheared_basis_not_rejected");
        SolumVfxSpacePose reflected = new SolumVfxSpacePose("bad", 1,
            SolumVfxSpacePose.Availability.LIVE, 0, 0, 0,
            -1, 0, 0, 0, 1, 0, 0, 0, 1);
        require(!reflected.isLive()
                && reflected.validation == SolumVfxSpacePose.Validation.REFLECTED_BASIS,
            "reflected_basis_not_rejected");
        require(!SolumVfxSpacePose.fromColumnMajor("missing", 1,
                SolumVfxSpacePose.Availability.LIVE, null).isLive(),
            "missing_matrix_not_rejected");
        System.out.println("SOLUM_VFX_T02_SPACE_POSE_CONTRACT=PASS");
    }

    private static void request(SolumVfxRuntime runtime, SolumVfxCompiledRecipe recipe, long revision) {
        runtime.beginFrame(new SolumVfxFrameContext(revision, 1.0f / 60.0f, true));
        runtime.requestHero(new SolumVfxHeroRequest(recipe, true, revision, "t02",
            0, 1, 0, 0, 0, -1, null, 10L, null));
        runtime.endFrame();
    }

    private static void require(boolean value, String reason) {
        if (!value) throw new IllegalStateException(reason);
    }

    private static boolean close(float actual, float expected) {
        return Math.abs(actual - expected) <= 1.0e-4f;
    }
}
'''


def main() -> int:
    if not ANDROID_JAR.is_file() or not CLASSES.is_dir():
        raise RuntimeError("t02_runtime_test_prerequisites_missing")
    adapter = (ROOT / "apps/engine/src/main/java/com/solum/engine/environment/p63/"
               "SolumFilamentEnvironmentAdapter.java").read_text(encoding="utf-8")
    if "durationSeconds * 0.52f" in adapter:
        raise RuntimeError("synthetic_duration_impact_still_present")
    sources = [
        SRC / "SolumVfxImpactEvent.java",
        SRC / "SolumVfxSpacePose.java",
        SRC / "SolumVfxSpaceBindings.java",
        SRC / "SolumVfxHeroRequest.java",
        SRC / "SolumVfxImpactOutcome.java",
        SRC / "SolumVfxDispatchResult.java",
        SRC / "SolumVfxRuntimeState.java",
        SRC / "SolumVfxBackend.java",
        SRC / "SolumVfxRuntime.java",
    ]
    with tempfile.TemporaryDirectory(prefix="solum_vfx_t02_runtime_") as temporary:
        path = pathlib.Path(temporary)
        harness = path / "T02RuntimeHarness.java"
        harness.write_text(HARNESS, encoding="utf-8")
        classpath = f"{ANDROID_JAR}:{CLASSES}"
        subprocess.run(
        ["javac", "-source", "8", "-target", "8", "-sourcepath", str(ROOT / "apps/engine/src/main/java"), "-cp", classpath,
             "-d", str(path), *(str(source) for source in sources), str(harness)],
            check=True,
        )
        subprocess.run(
            ["java", "-cp", f"{path}:{CLASSES}", "com.solum.engine.vfx.T02RuntimeHarness"],
            check=True,
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
