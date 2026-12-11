#!/usr/bin/env python3
"""T02-C lifecycle contract for Activity attachment ownership and its bounded event inbox."""

from __future__ import annotations

import os
import pathlib
import subprocess
import tempfile


ROOT = pathlib.Path(__file__).resolve().parents[1]
SRC = ROOT / "apps/engine/src/main/java/com/solum/engine/vfx"
ACTIVITY = ROOT / "apps/engine/src/main/java/com/solum/engine/FilamentGlbPreviewActivity.java"
ADAPTER = (ROOT / "apps/engine/src/main/java/com/solum/engine/environment/p63/"
           "SolumFilamentEnvironmentAdapter.java")
SDK = pathlib.Path(os.environ.get("ANDROID_SDK_ROOT", "/data/data/com.termux/files/home/android-sdk"))
ANDROID_JAR = SDK / "platforms/android-34/android.jar"

HARNESS = r'''
package com.solum.engine.vfx;

public final class T02ActivityLifecycleHarness {
    public static void main(String[] args) {
        SolumVfxWorldEffectInbox inbox = new SolumVfxWorldEffectInbox();
        SolumVfxWorldEffectRequest surface = request(
            SolumVfxWorldEffectRequest.Type.SURFACE_REACTION, 7L);
        require(inbox.request(surface) == SolumVfxWorldEffectSink.Result.REJECTED,
            "detached_inbox_accepted_request");
        inbox.attach(1L);
        require(inbox.request(surface) == SolumVfxWorldEffectSink.Result.ACCEPTED,
            "attached_surface_reaction_not_accepted");
        require(inbox.latest() == surface && inbox.accepted() == 1L,
            "accepted_surface_payload_not_retained");
        require(inbox.request(request(SolumVfxWorldEffectRequest.Type.HEAT, 8L))
                == SolumVfxWorldEffectSink.Result.UNSUPPORTED,
            "unsupported_world_mutation_was_not_fail_closed");
        inbox.detach("owner_destroyed");
        require(inbox.latest() == null && !inbox.attached()
                && inbox.request(surface) == SolumVfxWorldEffectSink.Result.REJECTED,
            "detach_did_not_revoke_owner");
        inbox.attach(2L);
        require(inbox.ownerGeneration() == 2L
                && inbox.request(request(
                    SolumVfxWorldEffectRequest.Type.SURFACE_REACTION, 9L))
                    == SolumVfxWorldEffectSink.Result.ACCEPTED,
            "restart_generation_not_accepted");
        inbox.release();
        require(!inbox.attached() && inbox.latest() == null
                && inbox.request(surface) == SolumVfxWorldEffectSink.Result.REJECTED,
            "released_inbox_retained_authority");
        System.out.println("SOLUM_VFX_T02_ACTIVITY_LIFECYCLE_CONTRACT=PASS");
    }

    private static SolumVfxWorldEffectRequest request(
            SolumVfxWorldEffectRequest.Type type, long revision) {
        return new SolumVfxWorldEffectRequest(type, "t02", revision,
            1, 2, 3, 0, 1, 0, 4, "STONE", "matter.stone");
    }

    private static void require(boolean value, String reason) {
        if (!value) throw new IllegalStateException(reason);
    }
}
'''


def require_text(text: str, needle: str, reason: str) -> None:
    if needle not in text:
        raise RuntimeError(reason)


def main() -> int:
    activity = ACTIVITY.read_text(encoding="utf-8")
    adapter = ADAPTER.read_text(encoding="utf-8")
    require_text(activity, 'detachHeroVfxAttachmentOwners("model_destroy")',
                 "model_destroy_does_not_revoke_vfx_owner")
    require_text(activity, 'detachHeroVfxAttachmentOwners("character_rebind")',
                 "character_rebind_does_not_revoke_vfx_owner")
    require_text(activity, 'detachHeroVfxAttachmentOwners("activity_destroy")',
                 "activity_destroy_does_not_revoke_vfx_owner")
    require_text(activity, 'p63EnvironmentAdapter.suspendVfx("activity_pause")',
                 "activity_pause_does_not_suspend_vfx")
    require_text(activity, "heroVfxAttachmentGeneration",
                 "attachment_generation_missing")
    require_text(activity, "SolumVfxEditorPreviewPolicy.downwardBeamLength(recipe)",
                 "authored_world_beam_preview_placement_missing")
    require_text(activity, "SolumVfxEditorPreviewPolicy.hasBuoyantVolume(recipe)",
                 "authored_world_plume_preview_placement_missing")
    require_text(activity, "HERO_VFX_EDITOR_PREVIEW_FIXTURE_ID",
                 "single_editor_preview_fixture_owner_missing")
    require_text(activity, "heroVfxEditorFixedPreviewActive",
                 "fixed_editor_preview_mode_missing")
    require_text(activity, "heroVfxEditorPlacementExplicit",
                 "explicit_editor_preview_owner_missing")
    require_text(activity, "heroVfxEditorPreviewAnchorSignature",
                 "movable_editor_preview_anchor_missing")
    require_text(activity, "EDITOR_PREVIEW_ANCHOR_EDIT_ACTIVE",
                 "gizmo_drag_does_not_suspend_latched_world_preview")
    require_text(activity, 'armHeroVfxCausalDispatch("editor_anchor_transform")',
                 "gizmo_commit_does_not_retrigger_latched_world_preview")
    require_text(activity, "applyHeroVfxAttachmentSelection(next)",
                 "explicit_attachment_still_overridden_by_fixed_preview")
    require_text(activity, "acceptHeroVfxExplicitSpaceSelection(accepted)",
                 "explicit_layer_space_still_overridden_by_fixed_preview")
    require_text(activity, "selectHeroVfxPreviewAnchorForGizmo()",
                 "fixed_preview_anchor_cannot_be_selected_for_gizmo")
    require_text(activity, "SolumVfxEditorPreviewPolicy.fixedFixtureBindings(",
                 "attachment_spaces_not_bound_to_fixed_editor_preview")
    require_text(activity, "EDITOR_PREVIEW_FIXED_",
                 "fixed_editor_preview_truth_missing")
    require_text(activity, 'worldPlacementTruth = "WORLD_AUTHORED_DOWNWARD_BEAM"',
                 "vertical_beam_world_truth_missing")
    require_text(activity, '"EDITOR_PREVIEW", fixture, recipe.previewSurface',
                 "typed_editor_preview_impact_missing")
    require_text(activity, "heroVfxWorldEffectInbox.attach(++heroVfxWorldOwnerGeneration)",
                 "activity_world_effect_owner_not_bound")
    require_text(adapter, "vfxRuntime.setWorldEffectSink(sink)",
                 "adapter_world_effect_sink_not_wired")
    require_text(adapter, "vfxRuntime.stopHero(\"OWNER_DETACH_\"",
                 "adapter_owner_detach_not_wired")
    require_text(adapter, "heroImpact, System.nanoTime(), heroSpaceBindings",
                 "editor_preview_impact_not_forwarded_to_runtime")
    presenter = (SRC / "SolumFilamentHeroVfxPresenter.java").read_text(encoding="utf-8")
    require_text(presenter, "worldStartPose = request.worldStartPose();",
                 "presenter_still_aliases_world_start_to_attachment_pose")
    if "long poseRevision = eventRevision;" in activity:
        raise RuntimeError("pose_revision_still_depends_on_effect_event_revision")

    if not ANDROID_JAR.is_file():
        raise RuntimeError("android_jar_missing")
    with tempfile.TemporaryDirectory(prefix="solum_vfx_t02_activity_") as temporary:
        path = pathlib.Path(temporary)
        harness = path / "T02ActivityLifecycleHarness.java"
        harness.write_text(HARNESS, encoding="utf-8")
        subprocess.run([
            "javac", "-source", "8", "-target", "8", "-cp", str(ANDROID_JAR),
            "-d", str(path),
            str(SRC / "SolumVfxWorldEffectSink.java"),
            str(SRC / "SolumVfxWorldEffectRequest.java"),
            str(SRC / "SolumVfxWorldEffectInbox.java"),
            str(harness),
        ], check=True)
        subprocess.run([
            "java", "-cp", str(path), "com.solum.engine.vfx.T02ActivityLifecycleHarness"
        ], check=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
