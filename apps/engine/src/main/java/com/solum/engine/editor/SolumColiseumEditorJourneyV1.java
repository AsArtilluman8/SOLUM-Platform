package com.solum.engine.editor;

import com.solum.engine.coliseum.SolumColiseumController;

/**
 * Bounded controller-level editor QA journey. It never writes renderer state directly and is
 * deliberately not auto-started by Activity; the device adapter must provide its own safe sandbox.
 */
public final class SolumColiseumEditorJourneyV1 {
    private static final int MAX_STEPS = 16;

    public static final class StepReceipt {
        public final String step;
        public final boolean accepted;
        public final String reason;
        public final long revision;

        StepReceipt(String step, boolean accepted, String reason, long revision) {
            this.step = step;
            this.accepted = accepted;
            this.reason = reason;
            this.revision = revision;
        }
    }

    public static final class Result {
        public final boolean passed;
        public final String targetFixtureId;
        public final String firstFailedGate;
        public final StepReceipt[] receipts;
        public final int receiptCount;
        public final boolean sourceTransformRestored;

        Result(boolean passed, String targetFixtureId, String firstFailedGate,
                StepReceipt[] receipts, int receiptCount,
                boolean sourceTransformRestored) {
            this.passed = passed;
            this.targetFixtureId = targetFixtureId;
            this.firstFailedGate = firstFailedGate;
            this.receipts = receipts;
            this.receiptCount = receiptCount;
            this.sourceTransformRestored = sourceTransformRestored;
        }
    }

    private final StepReceipt[] receipts = new StepReceipt[MAX_STEPS];
    private int receiptCount;
    private String firstFailedGate = "NONE";

    public Result run(SolumColiseumController controller) {
        receiptCount = 0;
        firstFailedGate = "NONE";
        if (controller == null || controller.hasActivePreview()) {
            fail("PRECHECK", "CONTROLLER_MISSING_OR_PREVIEW_ACTIVE", controller);
            return result(controller, "NONE", null);
        }
        if (!controller.setEditorMode(SolumColiseumController.EditorMode.EDIT)) {
            fail("EDIT_MODE", controller.readback().status, controller);
            return result(controller, "NONE", null);
        }
        SolumColiseumController.Fixture target = selectTarget(controller);
        if (target == null) {
            fail("TARGET", "NO_COMPATIBLE_BOUND_FIXTURE", controller);
            return result(controller, "NONE", null);
        }
        String targetId = target.id;
        SolumColiseumController.Transform source = target.localTransform();
        if (!accept("SELECT", controller.selectFixture(targetId), controller)) {
            return result(controller, targetId, source);
        }
        controller.setGizmoMode(SolumColiseumController.GizmoMode.MOVE);
        controller.setTransformSpace(SolumColiseumController.TransformSpace.LOCAL);
        controller.setAxis(SolumColiseumController.Axis.X);
        controller.setSnap(0.25f);

        if (!accept("PREVIEW_BEGIN", controller.beginDrag(
                "node06-preview", controller.readback().revision), controller)
                || !accept("PREVIEW_MOVE", controller.drag(0.5f), controller)
                || !accept("PREVIEW_CANCEL", controller.cancelDrag(), controller)
                || !same(controller.fixture(targetId).localTransform(), source)) {
            fail("PREVIEW_RESTORE", controller.readback().status, controller);
            restore(controller, targetId, source, "node06-restore-preview");
            return result(controller, targetId, source);
        }
        record("PREVIEW_RESTORED", true, "SOURCE_BITS_MATCH", controller);

        if (!accept("COMMIT_BEGIN", controller.beginDrag(
                "node06-commit", controller.readback().revision), controller)
                || !accept("COMMIT_MOVE", controller.drag(0.5f), controller)
                || !accept("COMMIT", controller.commitDrag(), controller)) {
            restore(controller, targetId, source, "node06-restore-commit-fail");
            return result(controller, targetId, source);
        }
        SolumColiseumController.Transform committed =
            controller.fixture(targetId).localTransform();
        if (same(committed, source)) {
            fail("COMMIT_EFFECT", "COMMIT_DID_NOT_CHANGE_TRANSFORM", controller);
            return result(controller, targetId, source);
        }
        if (!accept("UNDO", controller.undo(), controller)
                || !same(controller.fixture(targetId).localTransform(), source)) {
            fail("UNDO_READBACK", controller.readback().status, controller);
            restore(controller, targetId, source, "node06-restore-undo-fail");
            return result(controller, targetId, source);
        }
        if (!accept("REDO", controller.redo(), controller)
                || !same(controller.fixture(targetId).localTransform(), committed)) {
            fail("REDO_READBACK", controller.readback().status, controller);
            restore(controller, targetId, source, "node06-restore-redo-fail");
            return result(controller, targetId, source);
        }

        if (!accept("PLAY_MODE", controller.setEditorMode(
                SolumColiseumController.EditorMode.PLAY), controller)) {
            restore(controller, targetId, source, "node06-restore-play-fail");
            return result(controller, targetId, source);
        }
        SolumColiseumController.TransformReceipt playRejected =
            controller.applyTransformCommand(new SolumColiseumController.TransformCommand(
                "node06-play-negative", targetId, controller.readback().revision, source));
        boolean playGate = !playRejected.accepted
            && "EDITOR_MODE_PLAY".equals(playRejected.reasonCode);
        if (!accept("PLAY_MUTATION_REJECT", playGate, controller)) {
            controller.setEditorMode(SolumColiseumController.EditorMode.EDIT);
            restore(controller, targetId, source, "node06-restore-play-negative");
            return result(controller, targetId, source);
        }
        if (!accept("EDIT_RESTORE", controller.setEditorMode(
                SolumColiseumController.EditorMode.EDIT), controller)
                || !restore(controller, targetId, source, "node06-final-restore")) {
            return result(controller, targetId, source);
        }
        controller.clearSelection();
        return result(controller, targetId, source);
    }

    private SolumColiseumController.Fixture selectTarget(
            SolumColiseumController controller) {
        String room = controller.activeRoomId();
        for (SolumColiseumController.Fixture fixture : controller.fixtures()) {
            if (room.equals(fixture.roomId) && fixture.editable && fixture.entity() != 0
                    && !fixture.locked() && !fixture.hidden()) return fixture;
        }
        return null;
    }

    private boolean restore(SolumColiseumController controller, String targetId,
            SolumColiseumController.Transform source, String requestId) {
        if (controller.editorMode() != SolumColiseumController.EditorMode.EDIT
                && !controller.setEditorMode(SolumColiseumController.EditorMode.EDIT)) {
            fail("RESTORE_MODE", controller.readback().status, controller);
            return false;
        }
        SolumColiseumController.Transform current =
            controller.fixture(targetId).localTransform();
        if (same(current, source)) {
            record("SOURCE_RESTORE", true, "ALREADY_SOURCE", controller);
            return true;
        }
        SolumColiseumController.TransformReceipt receipt =
            controller.applyTransformCommand(new SolumColiseumController.TransformCommand(
                requestId, targetId, controller.readback().revision, source));
        boolean restored = receipt.accepted
            && same(controller.fixture(targetId).localTransform(), source);
        accept("SOURCE_RESTORE", restored, controller);
        return restored;
    }

    private boolean accept(String step, boolean accepted,
            SolumColiseumController controller) {
        record(step, accepted, controller == null ? "NO_CONTROLLER"
            : controller.readback().status, controller);
        if (!accepted && "NONE".equals(firstFailedGate)) firstFailedGate = step;
        return accepted;
    }

    private void fail(String step, String reason, SolumColiseumController controller) {
        record(step, false, reason, controller);
        if ("NONE".equals(firstFailedGate)) firstFailedGate = step;
    }

    private void record(String step, boolean accepted, String reason,
            SolumColiseumController controller) {
        if (receiptCount >= receipts.length) return;
        receipts[receiptCount++] = new StepReceipt(step, accepted, reason,
            controller == null ? -1L : controller.readback().revision);
    }

    private Result result(SolumColiseumController controller, String targetId,
            SolumColiseumController.Transform source) {
        boolean restored = controller != null && source != null
            && controller.fixture(targetId) != null
            && same(controller.fixture(targetId).localTransform(), source);
        return new Result("NONE".equals(firstFailedGate) && restored,
            targetId, firstFailedGate, receipts.clone(), receiptCount, restored);
    }

    private static boolean same(SolumColiseumController.Transform first,
            SolumColiseumController.Transform second) {
        return first != null && first.sameBits(second);
    }
}
