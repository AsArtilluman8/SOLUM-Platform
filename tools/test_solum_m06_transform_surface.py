#!/usr/bin/env python3
"""M06 bounded host/adapter contract; Android visual/IME gates remain device-owned."""

from pathlib import Path
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "apps/engine/src/main/java/com/solum/engine"
MODEL = SRC / "editor/SolumAdaptiveWorkbenchV1.java"
ACTIVITY = SRC / "FilamentGlbPreviewActivity.java"

CODE = r"""
import com.solum.engine.editor.SolumAdaptiveWorkbenchV1;

public final class M06TransformSurfaceHost {
    static void ok(boolean value, String reason) {
        if (!value) throw new AssertionError(reason);
    }
    public static void main(String[] args) {
        for (int widthDp : new int[] {320, 360, 412}) {
            SolumAdaptiveWorkbenchV1.Layout portrait =
                SolumAdaptiveWorkbenchV1.resolve(widthDp * 3, 2400, 3f,
                    0, 90, 0, 120, false);
            ok(portrait.dock == SolumAdaptiveWorkbenchV1.Dock.BOTTOM,
                "portrait_dock_" + widthDp);
            ok(portrait.panelWidthPx + portrait.marginLeftPx
                + portrait.marginRightPx <= widthDp * 3,
                "portrait_fit_" + widthDp);
        }
        SolumAdaptiveWorkbenchV1.Layout landscape =
            SolumAdaptiveWorkbenchV1.resolve(2400, 1080, 3f,
                60, 0, 80, 40, false);
        ok(landscape.dock == SolumAdaptiveWorkbenchV1.Dock.END,
            "landscape_inspector_side");
        ok(SolumAdaptiveWorkbenchV1.canApplyInspectorDraft(
            null, "FIXTURE_A", -1, 8), "fresh_numeric_can_apply");
        ok(SolumAdaptiveWorkbenchV1.canApplyInspectorDraft(
            "FIXTURE_A", "FIXTURE_A", 8, 8), "same_target_and_revision");
        ok(!SolumAdaptiveWorkbenchV1.canApplyInspectorDraft(
            "FIXTURE_A", "FIXTURE_B", 8, 8), "selection_change_reject");
        ok(!SolumAdaptiveWorkbenchV1.canApplyInspectorDraft(
            "FIXTURE_A", "FIXTURE_A", 8, 9), "stale_document_reject");
        ok(!SolumAdaptiveWorkbenchV1.canApplyInspectorDraft(
            "FIXTURE_A", null, 8, 8), "missing_target_reject");
        System.out.println("M06_LAYOUT_AND_DRAFT_IDENTITY=PASS");
    }
}
"""

with tempfile.TemporaryDirectory(prefix="solum-m06-") as temp:
    temporary = Path(temp)
    test = temporary / "M06TransformSurfaceHost.java"
    test.write_text(CODE)
    subprocess.run(["javac", "-d", temp, str(MODEL), str(test)], check=True)
    subprocess.run(["java", "-cp", temp, "M06TransformSurfaceHost"], check=True)

activity = ACTIVITY.read_text()
required = (
    "coliseumPropertiesPane.addView(transformSurface, transformParams)",
    "transformSurface.addView(coliseumInspectorHeader)",
    "transformSurface.addView(fieldRow)",
    "field.setMinHeight(dp(48))",
    "field.setContentDescription(descriptor.accessibilityLabel()",
    "SolumAdaptiveWorkbenchV1.canApplyInspectorDraft(",
    '"DRAFT_TARGET_CHANGED"',
    '"DRAFT_DOCUMENT_REVISION_CHANGED"',
    "discardColiseumInspectorDraft()",
    "coliseumAuthoringDispatcher.execute(",
    "SolumAuthoringAdaptersV1.TRANSFORM_SET",
    "coliseumController.undo()",
)
for needle in required:
    assert needle in activity, f"missing_m06_adapter:{needle}"
assert activity.count("coliseumPropertiesPane.addView(transformSurface, transformParams)") == 1
print("M06_ONE_SURFACE_CANONICAL_OPERATION=PASS")
print("M06_ANDROID_VISUAL_IME_FONT2_DEVICE=UNKNOWN")
