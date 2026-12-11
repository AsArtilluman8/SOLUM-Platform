package com.solum.engine.editor;

import com.solum.engine.coliseum.SolumColiseumController;

import org.json.JSONArray;
import org.json.JSONObject;

/**
 * One bounded Activity/device adapter around the canonical Node06 controller journey.
 * Android owns View lookup and framebuffer capture; this class owns only ordering, receipts and
 * mandatory sandbox restoration. It never creates another editor or scene truth.
 */
public final class SolumColiseumEditorActivityQaV1 {
    public static final int MAX_SCREENSHOT_RECEIPTS = 3;

    public interface CaptureCallback {
        void complete(ScreenshotReceipt receipt);
    }

    public interface Host {
        boolean hasSemanticView(String semanticId);
        void captureScene(String stage, CaptureCallback callback);
    }

    public interface Completion {
        void complete(Result result);
    }

    public static final class ScreenshotReceipt {
        public final String stage;
        public final boolean captured;
        public final String reasonCode;
        public final int width;
        public final int height;
        public final long crc32;
        public final String path;

        public ScreenshotReceipt(String stage, boolean captured, String reasonCode,
                int width, int height, long crc32, String path) {
            this.stage = safe(stage, "UNKNOWN_STAGE");
            this.captured = captured;
            this.reasonCode = safe(reasonCode, "UNKNOWN");
            this.width = width;
            this.height = height;
            this.crc32 = crc32;
            this.path = path == null ? "" : path;
        }

        JSONObject toJson() throws Exception {
            return new JSONObject()
                .put("stage", stage)
                .put("captured", captured)
                .put("reasonCode", reasonCode)
                .put("width", width)
                .put("height", height)
                .put("crc32", crc32)
                .put("path", path);
        }
    }

    public static final class Result {
        public final boolean passed;
        public final String firstFailedGate;
        public final String targetFixtureId;
        public final int journeyReceiptCount;
        public final boolean sourceTransformRestored;
        public final boolean sandboxRestored;
        public final boolean exactStateRestored;
        public final ScreenshotReceipt[] screenshots;
        public final int screenshotCount;
        public final String sourceState;
        public final String journeyState;
        public final String restoredState;
        public final SolumColiseumEditorJourneyV1.Result journey;

        Result(boolean passed, String firstFailedGate, String targetFixtureId,
                int journeyReceiptCount, boolean sourceTransformRestored,
                boolean sandboxRestored, boolean exactStateRestored,
                ScreenshotReceipt[] screenshots, int screenshotCount,
                String sourceState, String journeyState, String restoredState,
                SolumColiseumEditorJourneyV1.Result journey) {
            this.passed = passed;
            this.firstFailedGate = firstFailedGate;
            this.targetFixtureId = targetFixtureId;
            this.journeyReceiptCount = journeyReceiptCount;
            this.sourceTransformRestored = sourceTransformRestored;
            this.sandboxRestored = sandboxRestored;
            this.exactStateRestored = exactStateRestored;
            this.screenshots = screenshots;
            this.screenshotCount = screenshotCount;
            this.sourceState = sourceState;
            this.journeyState = journeyState;
            this.restoredState = restoredState;
            this.journey = journey;
        }

        public JSONObject toJson() throws Exception {
            JSONObject out = new JSONObject()
                .put("schema", "solum.node06.editor_activity_qa/v1")
                .put("passed", passed)
                .put("firstFailedGate", firstFailedGate)
                .put("targetFixtureId", targetFixtureId)
                .put("journeyReceiptCount", journeyReceiptCount)
                .put("sourceTransformRestored", sourceTransformRestored)
                .put("sandboxRestored", sandboxRestored)
                .put("exactStateRestored", exactStateRestored)
                .put("sourceState", new JSONObject(sourceState))
                .put("journeyState", new JSONObject(journeyState))
                .put("restoredState", new JSONObject(restoredState));
            JSONArray screenshotRows = new JSONArray();
            for (int index = 0; index < screenshotCount; index++) {
                screenshotRows.put(screenshots[index].toJson());
            }
            out.put("screenshots", screenshotRows);
            JSONArray journeyRows = new JSONArray();
            if (journey != null) {
                for (int index = 0; index < journey.receiptCount; index++) {
                    SolumColiseumEditorJourneyV1.StepReceipt receipt =
                        journey.receipts[index];
                    journeyRows.put(new JSONObject()
                        .put("step", receipt.step)
                        .put("accepted", receipt.accepted)
                        .put("reason", receipt.reason)
                        .put("revision", receipt.revision));
                }
            }
            out.put("journeyReceipts", journeyRows);
            return out;
        }
    }

    private final ScreenshotReceipt[] screenshots =
        new ScreenshotReceipt[MAX_SCREENSHOT_RECEIPTS];
    private boolean active;
    private int screenshotCount;
    private String firstFailedGate = "NONE";
    private SolumColiseumController controller;
    private Host host;
    private Completion completion;
    private SolumColiseumController.AutomationSandbox sandbox;
    private SolumColiseumEditorJourneyV1.Result journey;
    private String sourceState = "{}";
    private String journeyState = "{}";
    private String restoredState = "{}";

    public boolean isActive() { return active; }

    /** Lifecycle fail-closed path: restore the captured scene even when no more frame can arrive. */
    public boolean cancel(String reasonCode) {
        if (!active) return false;
        fail("CANCELLED_" + safe(reasonCode, "UNKNOWN"));
        boolean restored = sandbox != null && controller != null
            && controller.restoreAutomationSandbox(sandbox);
        boolean exact = restored && controller.automationSandboxMatches(sandbox);
        restoredState = controller == null ? "{}" : snapshot(controller);
        if (!restored) fail("SANDBOX_RESTORE");
        else if (!exact) fail("SANDBOX_EXACT_STATE");
        finish(restored, exact);
        return true;
    }

    public boolean start(SolumColiseumController controller, Host host,
            Completion completion) {
        if (active || controller == null || host == null || completion == null) return false;
        this.controller = controller;
        this.host = host;
        this.completion = completion;
        screenshotCount = 0;
        firstFailedGate = "NONE";
        journey = null;
        sourceState = snapshot(controller);
        journeyState = "{}";
        restoredState = "{}";
        active = true;
        String[] required = SolumAdaptiveWorkbenchV1.SemanticId.node06Required();
        for (String semanticId : required) {
            if (!host.hasSemanticView(semanticId)) {
                firstFailedGate = "SEMANTIC_VIEW_MISSING_" + semanticId;
                finish(false, false);
                return true;
            }
        }
        sandbox = controller.captureAutomationSandbox();
        if (sandbox == null) {
            firstFailedGate = "SANDBOX_CAPTURE";
            finish(false, false);
            return true;
        }
        capture("SOURCE_BEFORE", this::afterSourceCapture);
        return true;
    }

    private void afterSourceCapture(ScreenshotReceipt receipt) {
        if (!active) return;
        if (!recordCapture(receipt)) {
            fail("SOURCE_SCREENSHOT");
            restoreAndFinish();
            return;
        }
        journey = new SolumColiseumEditorJourneyV1().run(controller);
        journeyState = snapshot(controller);
        if (!journey.passed) fail("JOURNEY_" + journey.firstFailedGate);
        capture("JOURNEY_COMPLETE", this::afterJourneyCapture);
    }

    private void afterJourneyCapture(ScreenshotReceipt receipt) {
        if (!active) return;
        if (!recordCapture(receipt)) fail("JOURNEY_SCREENSHOT");
        restoreAndFinish();
    }

    private void restoreAndFinish() {
        boolean restored = sandbox != null && controller.restoreAutomationSandbox(sandbox);
        boolean exact = restored && controller.automationSandboxMatches(sandbox);
        restoredState = snapshot(controller);
        if (!restored) fail("SANDBOX_RESTORE");
        else if (!exact) fail("SANDBOX_EXACT_STATE");
        capture("SOURCE_RESTORED", receipt -> {
            if (!active) return;
            if (!recordCapture(receipt)) fail("RESTORE_SCREENSHOT");
            finish(restored, exact);
        });
    }

    private void capture(String stage, CaptureCallback callback) {
        if (screenshotCount >= MAX_SCREENSHOT_RECEIPTS) {
            callback.complete(new ScreenshotReceipt(stage, false,
                "SCREENSHOT_RECEIPT_LIMIT", 0, 0, 0L, ""));
            return;
        }
        host.captureScene(stage, callback);
    }

    private boolean recordCapture(ScreenshotReceipt receipt) {
        if (receipt == null) {
            receipt = new ScreenshotReceipt("UNKNOWN_STAGE", false,
                "NULL_SCREENSHOT_RECEIPT", 0, 0, 0L, "");
        }
        if (screenshotCount < screenshots.length) screenshots[screenshotCount++] = receipt;
        return receipt.captured && receipt.width > 0 && receipt.height > 0;
    }

    private void fail(String gate) {
        if ("NONE".equals(firstFailedGate)) firstFailedGate = safe(gate, "UNKNOWN");
    }

    private void finish(boolean sandboxRestored, boolean exactStateRestored) {
        boolean passed = "NONE".equals(firstFailedGate) && journey != null
            && journey.passed && journey.sourceTransformRestored
            && sandboxRestored && exactStateRestored
            && screenshotCount == MAX_SCREENSHOT_RECEIPTS;
        Result result = new Result(passed, firstFailedGate,
            journey == null ? "NONE" : journey.targetFixtureId,
            journey == null ? 0 : journey.receiptCount,
            journey != null && journey.sourceTransformRestored,
            sandboxRestored, exactStateRestored, screenshots.clone(), screenshotCount,
            sourceState, journeyState, restoredState, journey);
        Completion callback = completion;
        active = false;
        controller = null;
        host = null;
        completion = null;
        sandbox = null;
        callback.complete(result);
    }

    private static String snapshot(SolumColiseumController controller) {
        try { return controller.snapshotJson().toString(); }
        catch (Throwable error) {
            return "{\"status\":\"SNAPSHOT_FAILED_" + safe(error.getClass().getSimpleName(),
                "UNKNOWN") + "\"}";
        }
    }

    private static String safe(String value, String fallback) {
        if (value == null || value.isEmpty()) return fallback;
        StringBuilder out = new StringBuilder();
        for (int index = 0; index < value.length() && out.length() < 160; index++) {
            char c = value.charAt(index);
            out.append(Character.isLetterOrDigit(c) || c == '_' || c == '-' || c == '.'
                ? c : '_');
        }
        return out.length() == 0 ? fallback : out.toString();
    }
}
