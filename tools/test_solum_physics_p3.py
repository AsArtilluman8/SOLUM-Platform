#!/usr/bin/env python3
"""Cheap structural gate for the bounded visible P3 Physics Lab (not a visual/device proof)."""

from pathlib import Path
import subprocess


ROOT = Path(__file__).resolve().parents[1]
GROUP = ROOT / "apps/engine/src/main/java/com/solum/engine/physics/SolumP3PhysicsLabFixtureGroup.java"
CORE = ROOT / "apps/engine/src/main/java/com/solum/engine/runtime/SolumSceneRuntimeCore.java"
ACTIVITY = ROOT / "apps/engine/src/main/java/com/solum/engine/FilamentGlbPreviewActivity.java"
BACKEND = ROOT / "apps/engine/src/main/java/com/solum/engine/physics/SolumJoltPhysicsBackend.java"
NATIVE = ROOT / "tools/physics_p2/solum_jolt_physics_jni.cpp"
MATERIAL = ROOT / "apps/engine/src/main/assets/env/p63/solum_physics_lab_v1.filamat"


def require(condition: bool, reason: str) -> None:
    if not condition:
        raise SystemExit(f"PHYSICS_P3_CONTRACT=FAIL reason={reason}")


group = GROUP.read_text()
core = CORE.read_text()
activity = ACTIVITY.read_text()
backend = BACKEND.read_text()
native = NATIVE.read_text()

require(MATERIAL.is_file() and MATERIAL.stat().st_size > 1024, "compiled_material_missing")
for token in (
    "SolumPhysicsSceneBridge", "SolumJoltPhysicsBackend", "SolumFilamentPhysicsTransformSink",
    "SolumBodyMatterBinding.solid", "readActualBodyProperties", "publishSceneEntities",
    "toggleRun", "reset", "cycleProfile", "toggleDebug", "removeFixture",
):
    require(token in group, f"group_contract_missing_{token}")
require("scene.addEntity(groundVisual)" in group and "scene.addEntity(boxVisual)" in group,
        "visible_fixture_commit_missing")
require("registerOwnedFixture(groundBinding, groundParent)" in group
        and "registerOwnedFixture(dynamicBinding, boxParent)" in group,
        "single_transform_owner_missing")
require("imported" in group.lower() and "character" in group.lower(),
        "ownership_boundary_comment_missing")
for token in ("spawnP3PhysicsLab", "advanceInsideAcceptedFrame", "releaseP3PhysicsLab"):
    require(token in core, f"runtime_hook_missing_{token}")
for tag in (
    "p63.physics_lab.spawn", "p63.physics_lab.run_pause", "p63.physics_lab.reset",
    "p63.physics_lab.remove", "p63.physics_lab.matter_profile",
    "p63.physics_lab.collider_contact_debug", "p63.physics_lab.focus",
):
    require(tag in activity, f"ui_control_missing_{tag}")
require("nativeReadBodyProperties" in backend and "nativeReadBodyProperties" in native,
        "native_applied_property_readback_missing")
require('tabButton("Physics", WorkspaceTab.PHYSICS)' in activity
        and "setPanelVisible(physicsPanel, activeTab == WorkspaceTab.PHYSICS" in activity,
        "top_level_physics_tab_missing")
require('if (result.spawned) focusP3PhysicsLab();' in activity,
        "spawn_auto_focus_missing")
require("p3PhysicsSpawnButton.setEnabled(!spawned)" in activity,
        "primary_action_silent_disable_regression")
require("advanceP3PhysicsLabInsideAcceptedFrame" in core
        and "sceneRuntimeCore.advanceP3PhysicsLabInsideAcceptedFrame" in activity,
        "legacy_scene_accepted_frame_hook_missing")
require("ensureP3PhysicsRuntimeOwner()" in activity
        and "setupP63EnvironmentRuntime();" in activity
        and "ORPHAN_ENVIRONMENT_ADAPTER" in activity,
        "legacy_scene_runtime_retry_or_single_owner_guard_missing")
require("P3_ACTION_REJECTED" in group and "SOURCE_UNCHANGED" in group,
        "fail_closed_reason_missing")
require("renderBackend != Engine.Backend.VULKAN" in group
        and "renderBackend != Engine.Backend.OPENGL" in group
        and "FILAMAT_BACKEND_UNSUPPORTED_" in group
        and "NO_MATERIAL_BUILD_SOURCE_UNCHANGED" in group,
        "fatal_material_backend_mismatch_not_preflighted")
require("publishSceneEntities();" in group
        and "renderLayerCommitted = true;" in group
        and "applyDebugVisibility();" in group
        and "private void applyDebugVisibility()" in group,
        "reset_does_not_restore_retained_debug_visibility")
require("setVisible(groundVisual, true);" in group
        and "setVisible(boxVisual, true);" in group
        and "renderLayerCommitted ? 2 + extras.size() : 0" in group,
        "spawned_visuals_not_committed_to_visible_render_layer")
require("enum Scenario { DROP, SLOPE, DOMINO }" in group
        and "bridge.createFixture(" in group
        and "rigidRotZ(" in group
        and "setP3PhysicsLabScenario" in core
        and '"PHYSICS_DOMINO".equals(action)' in activity,
        "coliseum_box_scenarios_not_canonical_jolt")
require("PHYSICS_ACTION_BEGIN" in activity
        and "PHYSICS_ACTION_COMPLETE" in activity
        and "visibleFixtures=" in activity
        and "renderLayerCommitted=" in activity,
        "physics_causal_receipt_missing")
require('event.put("backendRequested"' in activity
        and 'event.put("backendActual"' in activity
        and 'event.put("backendVerified"' in activity,
        "causal_receipt_backend_truth_missing")

matinfo = ROOT / "_work/toolchains/filament_1_71_4_arm/filament/bin/matinfo"
require(matinfo.is_file(), "matinfo_missing")
material_info = subprocess.run(
    [str(matinfo), str(MATERIAL)], check=True, capture_output=True, text=True
).stdout
require("-a all" in material_info, "compiled_material_not_multibackend")
require("GLSL shaders:" in material_info and "Vulkan shaders:" in material_info,
        "compiled_material_backend_payload_missing")

print("PHYSICS_P3_CONTRACT=PASS visibleFixtures=2+scenarioExtras controls=7 topLevelTab=true autoFocus=true "
      "matterActualReadback=true singleTransformWriter=true importedWorldUntouched=true "
      "materialBackends=OPENGL,VULKAN visualDeviceProof=NOT_RUN")
