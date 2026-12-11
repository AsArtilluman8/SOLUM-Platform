#!/usr/bin/env python3
"""Cheap host contracts for the bounded Systems Coliseum editor patch."""

import hashlib
import json
import os
import shutil
import struct
import subprocess
import tempfile
import textwrap
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / "apps/engine/src/main/assets/env/p63"
JAVA = ROOT / "apps/engine/src/main/java/com/solum/engine"


def require(value, reason):
    if not value:
        raise AssertionError(reason)


def glb_json(path):
    payload = path.read_bytes()
    require(payload[:4] == b"glTF", "stage_not_glb")
    size, kind = struct.unpack_from("<II", payload, 12)
    require(kind == 0x4E4F534A, "stage_json_chunk_missing")
    return json.loads(payload[20:20 + size].rstrip(b" \0"))


def android_jar():
    candidates = []
    for key in ("ANDROID_HOME", "ANDROID_SDK_ROOT"):
        value = os.environ.get(key)
        if value:
            candidates.extend((Path(value) / "platforms").glob("android-*/android.jar"))
    candidates.extend(Path("/data/data/com.termux/files/home/android-sdk/platforms").glob(
        "android-*/android.jar"))
    require(bool(candidates), "android_jar_missing")
    return sorted(candidates)[-1]


def transaction_runtime_contract():
    """Execute the actual controller history/preview code, not a Python mirror."""
    harness = textwrap.dedent(r"""
        package com.solum.engine.coliseum;

        import java.io.File;
        import java.lang.reflect.Field;
        import java.util.LinkedHashMap;
        import com.solum.engine.editor.SolumColiseumEditorActivityQaV1;
        import com.solum.engine.editor.SolumColiseumEditorJourneyV1;
        import com.solum.engine.editor.SolumEditorGizmoHitTest;

        public final class SolumColiseumTransactionHostTest {
            private static final class Sink implements SolumColiseumController.TransformSink {
                boolean rejectNext;
                int applyCount;
                int visibilityCount;
                boolean lastVisible = true;
                @Override public boolean apply(String fixtureId, int entity,
                        SolumColiseumController.Transform local,
                        SolumColiseumController.Transform world) {
                    applyCount++;
                    if (rejectNext) { rejectNext = false; return false; }
                    return true;
                }
                @Override public void selectionChanged(SolumColiseumController.Fixture fixture) { }
                @Override public boolean visibilityChanged(
                        SolumColiseumController.Fixture fixture, boolean visible) {
                    visibilityCount++;
                    lastVisible = visible;
                    return true;
                }
            }

            private static void check(boolean value, String reason) {
                if (!value) throw new AssertionError(reason);
            }

            @SuppressWarnings("unchecked")
            private static void addFixture(SolumColiseumController owner, String id, int entity)
                    throws Exception {
                addFixture(owner, id, entity, "", at(0f));
            }

            @SuppressWarnings("unchecked")
            private static void addFixture(SolumColiseumController owner, String id, int entity,
                    String parentId, SolumColiseumController.Transform origin) throws Exception {
                SolumColiseumController.Module module = new SolumColiseumController.Module(
                    "MODULE_" + id, "STAND", 1f, 1f, 1f);
                SolumColiseumController.Fixture fixture = new SolumColiseumController.Fixture(
                    id, "NODE_" + id, "LAB_HUB", module, parentId, true, false,
                    SolumColiseumController.BodyMotion.STATIC,
                    SolumColiseumController.CollisionRole.SOLID,
                    1, -1, "NONE", origin);
                Field field = SolumColiseumController.class.getDeclaredField("fixtures");
                field.setAccessible(true);
                ((LinkedHashMap<String, SolumColiseumController.Fixture>) field.get(owner))
                    .put(id, fixture);
                check(owner.bindEntity(id, entity), "bind_" + id);
            }

            private static SolumColiseumController.Transform at(float x) {
                return new SolumColiseumController.Transform(
                    x, 0f, 0f, 0f, 0f, 0f, 1f, 1f, 1f);
            }

            private static void near(float actual, float expected, String reason) {
                check(Math.abs(actual - expected) < 0.0001f, reason + "_" + actual);
            }

            private static float[] rotation3(float xDegrees, float yDegrees, float zDegrees) {
                double x = Math.toRadians(xDegrees);
                double y = Math.toRadians(yDegrees);
                double z = Math.toRadians(zDegrees);
                double cx = Math.cos(x), sx = Math.sin(x);
                double cy = Math.cos(y), sy = Math.sin(y);
                double cz = Math.cos(z), sz = Math.sin(z);
                // The physical presenter composes Rz * Ry * Rx in column-major storage.
                return new float[] {
                    (float)(cz * cy), (float)(sz * cy), (float)-sy,
                    (float)(cz * sy * sx - sz * cx),
                        (float)(sz * sy * sx + cz * cx), (float)(cy * sx),
                    (float)(cz * sy * cx + sz * sx),
                        (float)(sz * sy * cx - cz * sx), (float)(cy * cx)
                };
            }

            private static float[] multiply3(float[] left, float[] right) {
                float[] out = new float[9];
                for (int column = 0; column < 3; column++) {
                    for (int row = 0; row < 3; row++) {
                        out[column * 3 + row] =
                            left[0 * 3 + row] * right[column * 3 + 0]
                            + left[1 * 3 + row] * right[column * 3 + 1]
                            + left[2 * 3 + row] * right[column * 3 + 2];
                    }
                }
                return out;
            }

            private static void nearRotation(float[] actual, float[] expected, String reason) {
                for (int index = 0; index < 9; index++) {
                    near(actual[index], expected[index], reason + "_m" + index);
                }
            }

            private static float[] axisRotation(
                    SolumColiseumController.Axis axis, float degrees) {
                return rotation3(axis == SolumColiseumController.Axis.X ? degrees : 0f,
                    axis == SolumColiseumController.Axis.Y ? degrees : 0f,
                    axis == SolumColiseumController.Axis.Z ? degrees : 0f);
            }

            private static void forceRevision(SolumColiseumController owner, long value)
                    throws Exception {
                Field field = SolumColiseumController.class.getDeclaredField("revision");
                field.setAccessible(true);
                field.setLong(owner, value);
            }

            public static void main(String[] args) throws Exception {
                SolumColiseumController owner = new SolumColiseumController();
                Sink sink = new Sink();
                owner.attach(sink, null);
                addFixture(owner, "A", 1);
                addFixture(owner, "B", 2);
                addFixture(owner, "PARENT", 3, "",
                    new SolumColiseumController.Transform(
                        0f, 0f, 0f, 0f, 90f, 0f, 1f, 1f, 1f));
                addFixture(owner, "CHILD", 4, "PARENT", at(0f));
                addFixture(owner, "ROT_PARENT", 5, "",
                    new SolumColiseumController.Transform(
                        0f, 0f, 0f, 20f, 35f, -15f, 1f, 1f, 1f));
                addFixture(owner, "ROT_CHILD", 6, "ROT_PARENT", at(0f));
                addFixture(owner, "SHEAR_PARENT", 7, "",
                    new SolumColiseumController.Transform(
                        0f, 0f, 0f, 0f, 25f, 0f, 2f, 1f, 1f));
                addFixture(owner, "SHEAR_CHILD", 8, "SHEAR_PARENT", at(0f));
                check(!owner.readback().dirty, "source_document_initially_clean");

                check(owner.selectFixture("CHILD"), "select_child");
                owner.setAxis(SolumColiseumController.Axis.X);
                owner.setTransformSpace(SolumColiseumController.TransformSpace.WORLD);
                check(owner.beginDrag() && owner.drag(1f) && owner.commitDrag(),
                    "world_space_child_drag");
                near(owner.selectedFixture().localTransform().z, 1f,
                    "world_x_converted_to_parent_local_z");
                near(owner.worldTransform(owner.selectedFixture()).x, 1f,
                    "world_x_result");
                check(owner.undo(), "world_space_child_undo");
                owner.setTransformSpace(SolumColiseumController.TransformSpace.LOCAL);
                check(owner.beginDrag() && owner.drag(1f) && owner.commitDrag(),
                    "local_space_child_drag");
                near(owner.selectedFixture().localTransform().x, 1f, "local_x_result");
                near(owner.worldTransform(owner.selectedFixture()).z, -1f,
                    "local_x_rotated_by_parent");
                check(owner.undo(), "local_space_child_undo");

                // Parented Rotate has two distinct multiplication orders. LOCAL rotates around
                // the child's basis; WORLD rotates around the global basis. A simple addition to
                // local Euler components cannot satisfy both once the parent is rotated.
                owner.setGizmoMode(SolumColiseumController.GizmoMode.ROTATE);
                owner.setAxis(SolumColiseumController.Axis.X);
                float[] parentRotation = rotation3(0f, 90f, 0f);
                float[] xDelta = rotation3(30f, 0f, 0f);
                owner.setTransformSpace(SolumColiseumController.TransformSpace.LOCAL);
                check(owner.beginDrag() && owner.drag(30f) && owner.commitDrag(),
                    "local_space_child_rotate");
                SolumColiseumController.Transform localWorld =
                    owner.worldTransform(owner.selectedFixture());
                nearRotation(rotation3(localWorld.rotationX, localWorld.rotationY,
                        localWorld.rotationZ), multiply3(parentRotation, xDelta),
                    "local_space_child_world_rotation");
                check(owner.undo(), "local_space_child_rotate_undo");
                nearRotation(rotation3(owner.worldTransform(owner.selectedFixture()).rotationX,
                        owner.worldTransform(owner.selectedFixture()).rotationY,
                        owner.worldTransform(owner.selectedFixture()).rotationZ),
                    parentRotation, "local_space_child_rotate_undo_exact");

                owner.setTransformSpace(SolumColiseumController.TransformSpace.WORLD);
                check(owner.beginDrag() && owner.drag(30f) && owner.commitDrag(),
                    "world_space_child_rotate");
                SolumColiseumController.Transform worldWorld =
                    owner.worldTransform(owner.selectedFixture());
                nearRotation(rotation3(worldWorld.rotationX, worldWorld.rotationY,
                        worldWorld.rotationZ), multiply3(xDelta, parentRotation),
                    "world_space_child_world_rotation");
                check(owner.undo(), "world_space_child_rotate_undo");
                nearRotation(rotation3(owner.worldTransform(owner.selectedFixture()).rotationX,
                        owner.worldTransform(owner.selectedFixture()).rotationY,
                        owner.worldTransform(owner.selectedFixture()).rotationZ),
                    parentRotation, "world_space_child_rotate_undo_exact");

                check(owner.selectFixture("ROT_CHILD"), "select_general_rotated_child");
                float[] generalParentRotation = rotation3(20f, 35f, -15f);
                SolumColiseumController.Axis[] rotationAxes = {
                    SolumColiseumController.Axis.X,
                    SolumColiseumController.Axis.Y,
                    SolumColiseumController.Axis.Z
                };
                for (SolumColiseumController.Axis rotationAxis : rotationAxes) {
                    owner.setAxis(rotationAxis);
                    float[] axisDelta = axisRotation(rotationAxis, 30f);
                    owner.setTransformSpace(SolumColiseumController.TransformSpace.LOCAL);
                    check(owner.beginDrag() && owner.drag(23f) && owner.commitDrag(),
                        "general_parent_local_rotate_" + rotationAxis);
                    SolumColiseumController.Transform localResult =
                        owner.worldTransform(owner.selectedFixture());
                    nearRotation(rotation3(localResult.rotationX, localResult.rotationY,
                            localResult.rotationZ),
                        multiply3(generalParentRotation, axisDelta),
                        "general_parent_local_world_rotation_" + rotationAxis);
                    check(owner.undo(), "general_parent_local_undo_" + rotationAxis);

                    owner.setTransformSpace(SolumColiseumController.TransformSpace.WORLD);
                    check(owner.beginDrag() && owner.drag(23f) && owner.commitDrag(),
                        "general_parent_world_rotate_" + rotationAxis);
                    SolumColiseumController.Transform worldResult =
                        owner.worldTransform(owner.selectedFixture());
                    nearRotation(rotation3(worldResult.rotationX, worldResult.rotationY,
                            worldResult.rotationZ),
                        multiply3(axisDelta, generalParentRotation),
                        "general_parent_world_rotation_" + rotationAxis);
                    check(owner.undo(), "general_parent_world_undo_" + rotationAxis);
                    SolumColiseumController.Transform restored =
                        owner.worldTransform(owner.selectedFixture());
                    nearRotation(rotation3(restored.rotationX, restored.rotationY,
                            restored.rotationZ), generalParentRotation,
                        "general_parent_world_undo_exact_" + rotationAxis);
                }
                check(owner.selectFixture("SHEAR_CHILD"), "select_shear_child");
                owner.setGizmoMode(SolumColiseumController.GizmoMode.ROTATE);
                owner.setTransformSpace(SolumColiseumController.TransformSpace.LOCAL);
                owner.setAxis(SolumColiseumController.Axis.X);
                SolumColiseumController.Transform shearSource =
                    owner.selectedFixture().localTransform();
                check(!owner.beginDrag(), "nonuniform_parent_rotate_rejected");
                check(owner.readback().status.equals(
                        "DRAG_BEGIN_REJECTED_PARENT_NONUNIFORM_SCALE_SHEAR_CHILD"),
                    "nonuniform_parent_rotate_reason");
                check(owner.selectedFixture().localTransform().sameBits(shearSource),
                    "nonuniform_parent_rotate_keeps_source");
                check(owner.selectFixture("A"), "select_A");

                owner.setGizmoMode(SolumColiseumController.GizmoMode.MOVE);
                owner.setAxis(SolumColiseumController.Axis.Y);
                check(owner.beginDrag() && owner.drag(2f) && owner.commitDrag(),
                    "move_y_drag");
                near(owner.selectedFixture().localTransform().y, 2f, "move_y_result");
                check(owner.undo(), "move_y_undo");
                owner.setAxis(SolumColiseumController.Axis.Z);
                check(owner.beginDrag() && owner.drag(3f) && owner.commitDrag(),
                    "move_z_drag");
                near(owner.selectedFixture().localTransform().z, 3f, "move_z_result");
                check(owner.undo(), "move_z_undo");
                owner.setGizmoMode(SolumColiseumController.GizmoMode.ROTATE);
                owner.setAxis(SolumColiseumController.Axis.X);
                check(owner.beginDrag() && owner.drag(15f) && owner.commitDrag(),
                    "rotate_x_drag");
                near(owner.selectedFixture().localTransform().rotationX, 15f,
                    "rotate_x_result");
                check(owner.undo(), "rotate_x_undo");
                owner.setAxis(SolumColiseumController.Axis.Y);
                check(owner.beginDrag() && owner.drag(15f) && owner.commitDrag(),
                    "rotate_y_drag");
                near(owner.selectedFixture().localTransform().rotationY, 15f,
                    "rotate_y_result");
                check(owner.undo(), "rotate_y_undo");
                owner.setAxis(SolumColiseumController.Axis.Z);
                check(owner.beginDrag() && owner.drag(-15f) && owner.commitDrag(),
                    "rotate_z_drag");
                near(owner.selectedFixture().localTransform().rotationZ, -15f,
                    "rotate_z_result");
                check(owner.undo(), "rotate_z_undo");
                owner.setGizmoMode(SolumColiseumController.GizmoMode.SCALE);
                owner.setAxis(SolumColiseumController.Axis.Z);
                check(owner.beginDrag() && owner.drag(0.5f) && owner.commitDrag(),
                    "scale_z_drag");
                near(owner.selectedFixture().localTransform().scaleZ, 1.5f,
                    "scale_z_result");
                check(owner.undo(), "scale_z_undo");
                owner.setGizmoMode(SolumColiseumController.GizmoMode.MOVE);
                owner.setAxis(SolumColiseumController.Axis.X);

                float[] projectedAxes = {100f, 0f, 0f, 100f, -80f, -80f};
                SolumEditorGizmoHitTest.Hit hitX = SolumEditorGizmoHitTest.closest(
                    70f, 3f, 0f, 0f, projectedAxes, 12f);
                SolumEditorGizmoHitTest.Hit hitY = SolumEditorGizmoHitTest.closest(
                    2f, 72f, 0f, 0f, projectedAxes, 12f);
                SolumEditorGizmoHitTest.Hit hitZ = SolumEditorGizmoHitTest.closest(
                    -52f, -55f, 0f, 0f, projectedAxes, 12f);
                check(hitX != null && hitX.axisIndex == 0 && hitX.directionX > 0.99f,
                    "projected_x_axis_hit");
                check(hitY != null && hitY.axisIndex == 1 && hitY.directionY > 0.99f,
                    "projected_y_axis_hit");
                check(hitZ != null && hitZ.axisIndex == 2
                        && hitZ.directionX < -0.70f && hitZ.directionY < -0.70f,
                    "projected_z_axis_hit");
                check(SolumEditorGizmoHitTest.closest(
                    300f, 300f, 0f, 0f, projectedAxes, 12f) == null,
                    "off_gizmo_touch_rejected");

                // Rotation cannot reuse the projected axis arrow: an axis directed toward the
                // camera collapses to a point even though its rotation ring is maximally visible.
                // These three projected rings model one face-on ring plus two edge-on rings.
                float[] projectedRings = {
                    100f,0f, 0f,100f, -100f,0f, 0f,-100f, 100f,0f,
                    80f,0f, 0f,0f, -80f,0f, 0f,0f, 80f,0f,
                    0f,80f, 0f,0f, 0f,-80f, 0f,0f, 0f,80f
                };
                SolumEditorGizmoHitTest.Hit rotateX =
                    SolumEditorGizmoHitTest.closestRotationRing(
                        50f, 50f, projectedRings, 5, 10f);
                SolumEditorGizmoHitTest.Hit rotateY =
                    SolumEditorGizmoHitTest.closestRotationRing(
                        60f, 2f, projectedRings, 5, 10f);
                SolumEditorGizmoHitTest.Hit rotateZ =
                    SolumEditorGizmoHitTest.closestRotationRing(
                        2f, 60f, projectedRings, 5, 10f);
                check(rotateX != null && rotateX.axisIndex == 0,
                    "camera_facing_rotation_ring_hit");
                check(rotateY != null && rotateY.axisIndex == 1,
                    "edge_on_y_rotation_ring_hit");
                check(rotateZ != null && rotateZ.axisIndex == 2,
                    "edge_on_z_rotation_ring_hit");
                check((-10f * rotateX.directionX + 10f * rotateX.directionY) > 10f,
                    "rotation_ring_signed_tangent");


                check(owner.setSelectedTransform(at(1f)), "numeric_commit");
                check(owner.readback().undoCount == 1, "numeric_one_history_entry");
                check(owner.readback().dirty && owner.readback().documentRevision > 0,
                    "transform_marks_document_dirty");

                sink.rejectNext = true;
                check(!owner.undo(), "rejected_undo_must_fail");
                check(owner.readback().undoCount == 1 && owner.readback().redoCount == 0,
                    "rejected_undo_must_retain_history");
                check(owner.selectedFixture().localTransform().sameBits(at(1f)),
                    "rejected_undo_must_retain_transform");
                check(owner.undo(), "undo_retry");
                check(owner.readback().undoCount == 0 && owner.readback().redoCount == 1,
                    "undo_success_history");

                sink.rejectNext = true;
                check(!owner.redo(), "rejected_redo_must_fail");
                check(owner.readback().undoCount == 0 && owner.readback().redoCount == 1,
                    "rejected_redo_must_retain_history");
                check(owner.redo(), "redo_retry");

                long commandRevision = owner.readback().revision;
                int commandHistory = owner.readback().undoCount;
                int commandApplyCount = sink.applyCount;
                SolumColiseumController.TransformCommand command =
                    new SolumColiseumController.TransformCommand(
                        "external-1", "A", commandRevision, at(2f));
                SolumColiseumController.TransformReceipt applied =
                    owner.applyTransformCommand(command);
                check(applied.accepted && !applied.duplicate
                        && "APPLIED".equals(applied.reasonCode), "command_applied");
                check(applied.actualTransform.sameBits(at(2f)), "command_actual_readback");
                check(owner.readback().undoCount == commandHistory + 1,
                    "command_one_history_entry");
                int afterCommandApplyCount = sink.applyCount;
                SolumColiseumController.TransformReceipt duplicate =
                    owner.applyTransformCommand(command);
                check(duplicate.accepted && duplicate.duplicate,
                    "command_idempotent_replay");
                check(sink.applyCount == afterCommandApplyCount,
                    "command_replay_no_second_sink_apply");
                check(owner.readback().undoCount == commandHistory + 1,
                    "command_replay_no_second_history");
                check(!owner.applyTransformCommand(
                    new SolumColiseumController.TransformCommand(
                        "external-1", "A", commandRevision, at(3f))).accepted,
                    "request_id_conflict_rejected");
                check("REQUEST_ID_CONFLICT".equals(owner.lastTransformReceipt().reasonCode),
                    "request_id_conflict_reason");
                check(!owner.applyTransformCommand(
                    new SolumColiseumController.TransformCommand(
                        "external-stale", "A", commandRevision, at(3f))).accepted,
                    "stale_revision_rejected");
                check("STALE_REVISION".equals(owner.lastTransformReceipt().reasonCode),
                    "stale_revision_reason");
                check(owner.selectedFixture().localTransform().sameBits(at(2f)),
                    "stale_revision_no_mutation");
                check(!owner.applyTransformCommand(
                    new SolumColiseumController.TransformCommand(
                        "external-missing", "DELETED", owner.readback().revision, at(3f)))
                    .accepted, "deleted_target_rejected");
                check("TARGET_MISSING".equals(owner.lastTransformReceipt().reasonCode),
                    "deleted_target_reason");
                check(sink.applyCount > commandApplyCount, "command_used_real_sink");

                long retryRevision = owner.readback().revision;
                int retryHistory = owner.readback().undoCount;
                SolumColiseumController.TransformCommand retryCommand =
                    new SolumColiseumController.TransformCommand(
                        "external-retry", "A", retryRevision, at(2.5f));
                sink.rejectNext = true;
                check(!owner.applyTransformCommand(retryCommand).accepted,
                    "downstream_apply_failure_rejected");
                check("APPLY_FAILED".equals(owner.lastTransformReceipt().reasonCode),
                    "downstream_apply_failure_reason");
                check(owner.readback().revision == retryRevision
                        && owner.readback().undoCount == retryHistory,
                    "downstream_apply_failure_no_authoritative_mutation");
                check(owner.applyTransformCommand(retryCommand).accepted,
                    "same_request_retry_after_transient_apply_failure");

                long previewRevision = owner.readback().revision;
                SolumColiseumController.Transform previewOrigin =
                    owner.selectedFixture().localTransform();
                check(owner.beginDrag("gizmo-stale", previewRevision),
                    "explicit_gizmo_begin");
                check(owner.drag(1f), "explicit_gizmo_preview");
                forceRevision(owner, previewRevision + 1L);
                check(!owner.commitDrag(), "stale_gizmo_commit_rejected");
                check(owner.selectedFixture().localTransform().sameBits(previewOrigin),
                    "stale_gizmo_preview_restored");
                check(owner.beginDrag("gizmo-after-stale", owner.readback().revision),
                    "stale_gizmo_did_not_wedge_preview");
                check(owner.cancelDrag(), "stale_gizmo_followup_cancel");

                int historyBeforeDrag = owner.readback().undoCount;
                check(owner.beginDrag(), "drag_begin");
                check(owner.drag(0.2f) && owner.drag(0.6f), "drag_previews");
                check(!owner.setSelectedTransform(at(8f)), "numeric_during_preview_rejected");
                check(!owner.undo(), "undo_during_preview_rejected");
                check(owner.commitDrag(), "drag_commit");
                check(owner.readback().undoCount == historyBeforeDrag + 1,
                    "one_drag_one_history_entry");

                check(owner.beginDrag(), "cancel_begin");
                check(owner.drag(1f), "cancel_preview");
                sink.rejectNext = true;
                check(!owner.cancelDrag(), "cancel_restore_rejection");
                check(!owner.beginDrag(), "failed_cancel_keeps_preview_open");
                check(owner.selectedFixture() != null, "failed_cancel_keeps_selection");
                check(owner.cancelDrag(), "cancel_retry");

                check(owner.beginDrag(), "persistence_preview_begin");
                check(owner.drag(1f), "persistence_preview");
                check(!owner.save(new File("unused-layout.json")),
                    "save_during_preview_rejected");
                check(!owner.reload(new File("unused-layout.json")),
                    "reload_during_preview_rejected");
                check(owner.cancelDrag(), "persistence_preview_cancel");

                check(owner.beginDrag(), "clear_selection_begin");
                check(owner.drag(1f), "clear_selection_preview");
                sink.rejectNext = true;
                owner.clearSelection();
                check(owner.selectedFixture() != null,
                    "failed_clear_restore_keeps_selection");
                check(!owner.beginDrag(), "failed_clear_restore_keeps_preview");
                owner.clearSelection();
                check(owner.selectedFixture() == null, "clear_selection_retry");
                check(owner.selectFixture("A"), "reselect_A");

                check(owner.beginDrag(), "selection_switch_begin");
                check(owner.drag(1f), "selection_switch_preview");
                check(owner.selectFixture("B"), "selection_switch_cancels_preview");
                check("B".equals(owner.readback().selectedFixtureId), "selection_switch_target");

                check(owner.beginDrag(), "room_reset_preview_begin");
                check(owner.drag(1f), "room_reset_preview_value");
                check(!owner.resetRoom("LAB_HUB"), "room_reset_during_preview_rejected");
                check(owner.readback().status.contains("ROOM_RESET_REJECTED_ACTIVE_PREVIEW"),
                    "room_reset_preview_reason");
                check(owner.cancelDrag(), "room_reset_preview_cancel");

                long documentBeforePlay = owner.readback().documentRevision;
                check(owner.setEditorMode(SolumColiseumController.EditorMode.PLAY),
                    "enter_play_mode");
                check(owner.readback().documentRevision == documentBeforePlay,
                    "runtime_mode_does_not_dirty_document");
                check(owner.selectedFixture() == null, "play_clears_selection");
                check(!owner.selectFixture("A"), "play_rejects_selection");
                long playRevision = owner.readback().revision;
                SolumColiseumController.TransformCommand playCommand =
                    new SolumColiseumController.TransformCommand(
                        "play-edit", "A", playRevision, at(9f));
                SolumColiseumController.TransformReceipt playRejected =
                    owner.applyTransformCommand(playCommand);
                check(!playRejected.accepted
                        && "EDITOR_MODE_PLAY".equals(playRejected.reasonCode),
                    "play_rejects_canonical_transform_command");
                SolumColiseumController.TransformReceipt playReplay =
                    owner.applyTransformCommand(playCommand);
                check(!playReplay.accepted && playReplay.duplicate,
                    "play_rejection_is_idempotent");
                check(!owner.undo(), "play_rejects_undo");
                check(!owner.reload(new File("unused-layout.json")),
                    "play_rejects_reload_before_io");
                check(owner.setEditorMode(SolumColiseumController.EditorMode.EDIT),
                    "restore_edit_mode");

                check(owner.selectFixture("A"), "edit_reselect_A");
                check(owner.setFixtureLocked("A", true), "lock_fixture");
                SolumColiseumController.TransformReceipt locked =
                    owner.applyTransformCommand(new SolumColiseumController.TransformCommand(
                        "locked-edit", "A", owner.readback().revision, at(7f)));
                check(!locked.accepted && "TARGET_LOCKED".equals(locked.reasonCode),
                    "locked_fixture_rejects_all_transform_adapters");
                check(owner.setFixtureLocked("A", false), "unlock_fixture");
                check(owner.setFixtureHidden("A", true), "hide_fixture");
                check(!sink.lastVisible && owner.selectedFixture() != null,
                    "hide_executes_downstream_and_retains_inspector_reference");
                owner.clearSelection();
                check(!owner.selectFixture("A"), "hidden_fixture_not_pick_selectable");
                check(owner.setFixtureHidden("A", false), "show_fixture");
                check(sink.lastVisible && owner.selectFixture("A"),
                    "shown_fixture_selectable");
                check(owner.renameFixture("A", "Renamed Fixture"), "rename_fixture");
                check("A".equals(owner.readback().selectedFixtureId)
                        && "Renamed Fixture".equals(owner.selectedFixture().displayName()),
                    "rename_preserves_stable_fixture_identity");
                check(owner.setSelectedTransform(at(6f)),
                    "stable_id_transform_after_rename");

                SolumColiseumController qaOwner = new SolumColiseumController();
                Sink qaSink = new Sink();
                qaOwner.attach(qaSink, null);
                addFixture(qaOwner, "QA", 101);
                SolumColiseumController.AutomationSandbox directSandbox =
                    qaOwner.captureAutomationSandbox();
                SolumColiseumEditorJourneyV1.Result journey =
                    new SolumColiseumEditorJourneyV1().run(qaOwner);
                check(journey.passed && journey.sourceTransformRestored
                        && "NONE".equals(journey.firstFailedGate),
                    "bounded_editor_journey");
                check(qaOwner.fixture("QA").localTransform().sameBits(at(0f)),
                    "journey_final_source_restore");
                check(!qaOwner.automationSandboxMatches(directSandbox),
                    "journey_metadata_must_require_sandbox_restore");
                check(qaOwner.restoreAutomationSandbox(directSandbox)
                        && qaOwner.automationSandboxMatches(directSandbox),
                    "direct_sandbox_exact_restore");

                check(qaOwner.selectFixture("QA"), "graph_preview_select_target");
                SolumColiseumController.AutomationSandbox graphSandbox = qaOwner.captureAutomationSandbox();
                long graphRevision = qaOwner.readback().revision;
                qaOwner.setGizmoMode(SolumColiseumController.GizmoMode.ROTATE);
                qaOwner.setAxis(SolumColiseumController.Axis.Y);
                qaOwner.setSnap(0f);
                check(qaOwner.beginDrag("graph-preview-proof", graphRevision), "graph_preview_begin_existing_owner");
                for (int step = 1; step <= 20; ++step)
                    check(qaOwner.drag(step * 3f), "graph_preview_numeric_intent_" + step);
                check(Math.abs(qaOwner.fixture("QA").localTransform().rotationY - 60f) < 0.01f,
                    "graph_preview_updates_real_scene_transform");
                check(qaOwner.readback().revision == graphRevision,
                    "graph_preview_frames_do_not_create_editor_history");
                check(qaOwner.restoreAutomationSandbox(graphSandbox)
                        && qaOwner.automationSandboxMatches(graphSandbox),
                    "graph_preview_stop_restores_complete_editor_truth");
                check(qaOwner.restoreAutomationSandbox(directSandbox)
                        && qaOwner.automationSandboxMatches(directSandbox),
                    "graph_preview_fixture_cleanup_before_existing_journey");

                SolumColiseumEditorActivityQaV1 adapter =
                    new SolumColiseumEditorActivityQaV1();
                final SolumColiseumEditorActivityQaV1.Result[] deviceResult = {null};
                check(adapter.start(qaOwner,
                    new SolumColiseumEditorActivityQaV1.Host() {
                        @Override public boolean hasSemanticView(String semanticId) {
                            return semanticId != null && !semanticId.isEmpty();
                        }
                        @Override public void captureScene(String stage,
                                SolumColiseumEditorActivityQaV1.CaptureCallback callback) {
                            callback.complete(
                                new SolumColiseumEditorActivityQaV1.ScreenshotReceipt(
                                    stage, true, "HOST_CAPTURED", 640, 360,
                                    stage.hashCode(), stage + ".png"));
                        }
                    }, result -> deviceResult[0] = result),
                    "activity_adapter_start");
                check(deviceResult[0] != null && deviceResult[0].passed
                        && deviceResult[0].screenshotCount == 3
                        && deviceResult[0].sandboxRestored
                        && deviceResult[0].exactStateRestored,
                    "activity_adapter_bounded_pass");
                check(qaOwner.automationSandboxMatches(directSandbox),
                    "activity_adapter_no_state_leak");
                SolumColiseumEditorActivityQaV1 missingSemanticAdapter =
                    new SolumColiseumEditorActivityQaV1();
                final SolumColiseumEditorActivityQaV1.Result[] missingSemantic = {null};
                check(missingSemanticAdapter.start(qaOwner,
                    new SolumColiseumEditorActivityQaV1.Host() {
                        @Override public boolean hasSemanticView(String semanticId) {
                            return false;
                        }
                        @Override public void captureScene(String stage,
                                SolumColiseumEditorActivityQaV1.CaptureCallback callback) {
                            throw new AssertionError("capture_after_semantic_failure");
                        }
                    }, result -> missingSemantic[0] = result),
                    "missing_semantic_adapter_start");
                check(missingSemantic[0] != null && !missingSemantic[0].passed
                        && missingSemantic[0].firstFailedGate.startsWith(
                            "SEMANTIC_VIEW_MISSING_")
                        && qaOwner.automationSandboxMatches(directSandbox),
                    "missing_semantic_fail_closed_no_mutation");

                SolumColiseumEditorActivityQaV1 captureFailureAdapter =
                    new SolumColiseumEditorActivityQaV1();
                final SolumColiseumEditorActivityQaV1.Result[] captureFailure = {null};
                check(captureFailureAdapter.start(qaOwner,
                    new SolumColiseumEditorActivityQaV1.Host() {
                        @Override public boolean hasSemanticView(String semanticId) {
                            return true;
                        }
                        @Override public void captureScene(String stage,
                                SolumColiseumEditorActivityQaV1.CaptureCallback callback) {
                            boolean accepted = !"JOURNEY_COMPLETE".equals(stage);
                            callback.complete(
                                new SolumColiseumEditorActivityQaV1.ScreenshotReceipt(
                                    stage, accepted, accepted ? "HOST_CAPTURED" : "HOST_FAILED",
                                    accepted ? 640 : 0, accepted ? 360 : 0,
                                    stage.hashCode(), accepted ? stage + ".png" : ""));
                        }
                    }, result -> captureFailure[0] = result),
                    "capture_failure_adapter_start");
                check(captureFailure[0] != null && !captureFailure[0].passed
                        && "JOURNEY_SCREENSHOT".equals(captureFailure[0].firstFailedGate)
                        && captureFailure[0].sandboxRestored
                        && captureFailure[0].exactStateRestored
                        && qaOwner.automationSandboxMatches(directSandbox),
                    "capture_failure_restores_exact_state");

                SolumColiseumEditorActivityQaV1 lifecycleAdapter =
                    new SolumColiseumEditorActivityQaV1();
                final SolumColiseumEditorActivityQaV1.CaptureCallback[] pendingCapture = {null};
                final SolumColiseumEditorActivityQaV1.Result[] lifecycleResult = {null};
                final int[] lifecycleCompletionCount = {0};
                check(lifecycleAdapter.start(qaOwner,
                    new SolumColiseumEditorActivityQaV1.Host() {
                        @Override public boolean hasSemanticView(String semanticId) {
                            return true;
                        }
                        @Override public void captureScene(String stage,
                                SolumColiseumEditorActivityQaV1.CaptureCallback callback) {
                            pendingCapture[0] = callback;
                        }
                    }, result -> {
                        lifecycleResult[0] = result;
                        lifecycleCompletionCount[0]++;
                    }), "lifecycle_adapter_start");
                check(lifecycleAdapter.isActive() && lifecycleAdapter.cancel("HOST_DESTROY"),
                    "lifecycle_cancel");
                check(lifecycleResult[0] != null && !lifecycleResult[0].passed
                        && lifecycleResult[0].firstFailedGate.startsWith("CANCELLED_")
                        && lifecycleResult[0].exactStateRestored
                        && qaOwner.automationSandboxMatches(directSandbox),
                    "lifecycle_cancel_exact_restore");
                pendingCapture[0].complete(
                    new SolumColiseumEditorActivityQaV1.ScreenshotReceipt(
                        "SOURCE_BEFORE", true, "LATE_CAPTURE", 640, 360, 1L, "late.png"));
                check(lifecycleCompletionCount[0] == 1,
                    "late_capture_after_destroy_ignored");
                System.out.println("COLISEUM_TRANSACTION_RUNTIME=PASS");
                System.out.println("REJECTED_HISTORY_RETAINED=PASS");
                System.out.println("ACTIVE_PREVIEW_FAIL_CLOSED=PASS");
                System.out.println("PREVIEW_PERSISTENCE_REJECTED=PASS");
                System.out.println("ONE_DRAG_ONE_UNDO=PASS");
                System.out.println("COMMAND_IDEMPOTENCY=PASS");
                System.out.println("STALE_AND_DELETED_REJECTION=PASS");
                System.out.println("ACTUAL_TRANSFORM_READBACK=PASS");
                System.out.println("TRANSIENT_APPLY_RETRY=PASS");
                System.out.println("STALE_GIZMO_RESTORE=PASS");
                System.out.println("WORLD_LOCAL_PARENTED_TRANSFORM=PASS");
                System.out.println("WORLD_LOCAL_PARENTED_ROTATE=PASS");
                System.out.println("PARENT_SHEAR_ROTATE_FAIL_CLOSED=PASS");
                System.out.println("XYZ_PROJECTED_GIZMO_HIT=PASS");
                System.out.println("XYZ_PROJECTED_ROTATION_RING=PASS");
                System.out.println("MOVE_ROTATE_SCALE_AXIS_EXECUTION=PASS");
                System.out.println("EDITOR_MODE_MUTATION_POLICY=PASS");
                System.out.println("ROOM_RESET_PREVIEW_GUARD=PASS");
                System.out.println("LOCK_HIDE_SEMANTICS=PASS");
                System.out.println("DOCUMENT_REVISION_DIRTY=PASS");
                System.out.println("DISPLAY_RENAME_STABLE_ID=PASS");
                System.out.println("EDITOR_QA_JOURNEY=PASS");
                System.out.println("EDITOR_QA_SANDBOX_RESTORE=PASS");
                System.out.println("EDITOR_QA_ACTIVITY_ADAPTER=PASS");
                System.out.println("EDITOR_QA_FAIL_CLOSED=PASS");
                System.out.println("EDITOR_QA_LIFECYCLE_CANCEL=PASS");
            }
        }
    """)
    with tempfile.TemporaryDirectory(prefix="solum-coliseum-host-") as temp:
        temp_path = Path(temp)
        harness_path = temp_path / "SolumColiseumTransactionHostTest.java"
        harness_path.write_text(harness)
        jar = android_jar()
        sources = [
            JAVA / "coliseum/SolumColiseumController.java",
            JAVA / "physics/SolumPhysicsDocumentOwner.java",
            JAVA / "editor/SolumAdaptiveWorkbenchV1.java",
            JAVA / "editor/SolumColiseumEditorActivityQaV1.java",
            JAVA / "editor/SolumColiseumEditorJourneyV1.java",
            JAVA / "editor/SolumEditorGizmoHitTest.java",
            JAVA / "runtime/locomotion/SolumTraversalObstacle.java",
            harness_path,
        ]
        subprocess.run([
            "javac", "-source", "8", "-target", "8", "-proc:none",
            "-cp", str(jar), "-d", str(temp_path), *(str(path) for path in sources),
        ], check=True)
        subprocess.run([
            shutil.which("java") or "java", "-cp", f"{temp_path}:{jar}",
            "com.solum.engine.coliseum.SolumColiseumTransactionHostTest",
        ], check=True)


def main():
    manifest_path = ASSETS / "SOLUM_COLISEUM_MANIFEST_V1.json"
    manifest = json.loads(manifest_path.read_text())
    stage = ROOT / "apps/engine/src/main/assets" / manifest["stageAsset"]
    require(manifest["schema"] == "solum.coliseum/v1", "schema")
    require(hashlib.sha256(stage.read_bytes()).hexdigest() == manifest["stageSha256"],
            "stage_hash")

    modules = manifest["modules"]
    rooms = manifest["rooms"]
    fixtures = manifest["fixtures"]
    module_ids = {item["id"] for item in modules}
    room_ids = {item["id"] for item in rooms}
    fixture_ids = {item["id"] for item in fixtures}
    require(len(module_ids) == len(modules) >= 15, "module_catalog_identity")
    require({item["family"] for item in modules}
            == {"ARCHITECTURE", "STAND", "SIGNAGE"},
            "module_family_separation")
    require(len(room_ids) == len(rooms) == 13, "room_identity")
    require(len(fixture_ids) == len(fixtures) >= 200, "fixture_identity")
    require(all(item["moduleId"] in module_ids and item["roomId"] in room_ids
                for item in fixtures), "fixture_references")
    require(any(item["moduleId"] == "ARCH_STEP" for item in fixtures), "stairs_missing")
    require(any(item["moduleId"] == "FIXTURE_STAND" for item in fixtures), "stands_missing")

    gltf = glb_json(stage)
    nodes = {item.get("name") for item in gltf["nodes"]}
    require(all(item["nodeName"] in nodes for item in fixtures), "fixture_node_binding")
    require(len(gltf["meshes"]) == len(modules), "one_shared_mesh_per_module")
    require(len(gltf["nodes"]) == len(fixtures), "one_instance_node_per_fixture")

    controller = (JAVA / "coliseum/SolumColiseumController.java").read_text()
    presenter = (JAVA / "coliseum/SolumColiseumFilamentPresenter.java").read_text()
    marker = (JAVA / "editor/SolumEditorWorldMarkerPresenter.java").read_text()
    activity = (JAVA / "FilamentGlbPreviewActivity.java").read_text()
    core = (JAVA / "runtime/SolumSceneRuntimeCore.java").read_text()
    physics = (JAVA / "physics/SolumP3PhysicsLabFixtureGroup.java").read_text()
    material = (ROOT / "apps/engine/src/main/materials/solum_coliseum_editor_overlay_v1.mat").read_text()

    for needle in ("setSelectedTransform", "beginDrag()", "commitDrag()", "undo()",
                   "redo()", "AtomicFile", "collisionObstacles()", "activateRoom(",
                   "prewarmRoom(", "triggerFixture(", "setFixtureLoop(",
                   "DOCUMENT_SCHEMA", "savedDocumentRevision", "renameFixture(",
                   "restoreDocumentState(", "RELOADED_MIGRATED_V1_TO_V3_IN_MEMORY",
                   "SAVE_FAILED_LAST_KNOWN_GOOD_PRESERVED"):
        require(needle in controller, "controller_contract:" + needle)
    for needle in ("depthCulling : false", "depthWrite : false", "blending : transparent"):
        require(needle in material, "xray_material_contract:" + needle)
    for needle in ("priority(7)", "castShadows(false)", "selectPickedEntity"):
        require(needle in presenter, "presenter_contract:" + needle)
    require("SolumEditorGizmoGeometryV1.moveArrow()" in presenter
            and "SolumEditorGizmoGeometryV1.scaleHandle()" in presenter
            and "updateGeometry(xEntity, geometry)" in presenter,
            "translation_arrowheads_missing")
    require("SolumEditorGizmoGeometryV1.rotationRing()" in presenter
            and "ROTATION_RING_RADIUS_SCALE" in presenter
            and "setRotationTransform(xRotationEntity" in presenter
            and 'rotation ? "ROTATION_RINGS"' in presenter
            and '"SCALE_CUBES" : "AXIS_ARROWS"' in presenter,
            "rotation_ring_affordance_missing")
    for needle in ("enum Kind { VFX_SOURCE, LIGHT_SOURCE, CAMERA, AUDIO, PHYSICS }",
                   "MAX_MARKERS = 32", "ownerForEntity", "castShadows(false)",
                   "receiveShadows(false)", "layerMask(0x00, 0x00)"):
        require(needle in marker, "editor_world_marker_contract:" + needle)
    require(any(item["id"] == "VFX_STAND_EMPTY" and item["triggerAction"] == "NONE"
                for item in fixtures), "canonical_vfx_authoring_stand_missing")
    showcase = {item["id"]: item for item in fixtures
                if item["id"].startswith("VFX_STAND_")}
    for name, trigger in (("FIRE", "VFX_FIRE"), ("SMOKE", "VFX_SMOKE"),
                          ("SPARKS", "VFX_SPARKS"),
                          ("LIGHTNING", "VFX_LIGHTNING"),
                          ("MAGIC", "VFX_SUMMON"), ("IMPACT", "VFX_IMPACT")):
        require(showcase["VFX_STAND_" + name]["triggerAction"] == trigger,
                "vfx_showcase_trigger_" + name.lower())
        require(any(item["id"] == "VFX_HALO_" + name
                    and item["moduleId"] == "FIXTURE_VFX_HALO" for item in fixtures),
                "vfx_showcase_halo_" + name.lower())
    require(any(item["id"] == "LAB_VFX_FLOOR"
                and item["moduleId"] == "ARCH_VFX_FLOOR" for item in fixtures),
            "vfx_showcase_room_material_missing")
    for needle in ("handleColiseumGizmoTouch(event)", "Apply transform", "Save layout",
                   "public boolean activateRoom", "public String getFixtureState",
                   "COLISEUM_SOLID", "nextColiseumTransformRequestId(\"numeric\")",
                   "nextColiseumTransformRequestId(\"gizmo\")",
                   "coliseumAuthoringDispatcher.execute(",
                   "SolumAuthoringAdaptersV1.TRANSFORM_SET"):
        require(needle in activity, "activity_contract:" + needle)
    for needle in ("setColiseumGizmoMode(mode)", "setColiseumGizmoAxis(axis)",
                   "SolumEditorGizmoHitTest.closest", "coliseumGizmoDragAxisScreenX",
                   "SolumEditorGizmoHitTest.closestRotationRing",
                   "coliseumRotationGizmoHit", "coliseumGizmoProjectionSignature()",
                   "SECOND_POINTER_DURING_PREVIEW", "PROJECTION_CHANGED_DURING_PREVIEW",
                   '"Move", "Rotate", "Scale"'):
        require(needle in activity, "explicit_gizmo_control:" + needle)
    for needle in ("new SolumEditorWorldMarkerPresenter(",
                   'HERO_VFX_EDITOR_PREVIEW_FIXTURE_ID = "VFX_STAND_EMPTY"',
                   'editorWorldMarkers.update("vfx.authoring.source"',
                   "armHeroVfxFixedEditorPreview", "updateHeroVfxEditorMarker"):
        require(needle in activity, "vfx_authoring_marker:" + needle)
    for needle in ("EDITOR_PICK_REJECTED", "GIZMO_DRAG_BEGIN",
                   "GIZMO_DRAG_COMMITTED", "GIZMO_RESTORE_FAILED"):
        require(needle in activity, "editor_causal_diagnostics:" + needle)
    for needle in ("NavigationBounds", "coliseumController.navigationBounds()",
                   "SolumColiseumController.EditorMode.PLAY",
                   "SolumColiseumController.EditorMode.EDIT",
                   "SolumColiseumEditorActivityQaV1",
                   "runColiseumEditorQa()", "captureColiseumEditorQaScene",
                   "SemanticId.EDITOR_QA_RUN", "SemanticId.EDITOR_QA_STATUS"):
        require(needle in activity, "node03_activity_contract:" + needle)
    require("setP3PhysicsLabAnchor" in core and "labGroundY + 2.75f" in physics,
            "physics_stand_mount_contract")
    require("P63_EDITOR_ZOOM_INPUT_MULTIPLIER = 2.50f" in activity
            and "P63_CAMERA_MIN_DISTANCE = 0.20f" in activity
            and "P63_CAMERA_MAX_DISTANCE = 540.0f" in activity,
            "editor_zoom_sensitivity_or_safety_range_missing")

    transaction_runtime_contract()

    default = manifest["defaultMaterial"]
    require(default["metallic"] == 0.0 and default["roughness"] >= 0.85,
            "default_material_truth")
    require("checker" in json.dumps(default).lower(), "checkerboard_truth")
    print("SOLUM_COLISEUM_EDITOR_HOST=PASS")
    print("ROOMS=13")
    print(f"FIXTURES={len(fixtures)}")
    print(f"REUSABLE_MODULES={len(modules)}")
    print("MODULE_FAMILIES=ARCHITECTURE+STAND+SIGNAGE")
    print("CANONICAL_TRANSFORM_PATH=SolumColiseumController")
    print("X_RAY=SELECTED_ONLY_DEPTH_INDEPENDENT")
    print("PLAYER_COLLISION=STATIC_SOLID_AABB")


if __name__ == "__main__":
    main()
