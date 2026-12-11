#!/usr/bin/env python3
"""Bounded shell/studio presentation contracts; device UX remains user-owned."""

from pathlib import Path
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "apps/engine/src/main/java/com/solum/engine"
MODEL = SRC / "editor/SolumAdaptiveWorkbenchV1.java"
ACTIVITY = SRC / "FilamentGlbPreviewActivity.java"

CODE = r"""
import com.solum.engine.editor.SolumAdaptiveWorkbenchV1;
import java.util.HashSet;

public final class UiRedesignShellHost {
    static void check(boolean condition, String why) {
        if (!condition) throw new AssertionError(why);
    }
    public static void main(String[] args) {
        HashSet<String> ids = new HashSet<>();
        for (SolumAdaptiveWorkbenchV1.ControlDescriptor control
                : SolumAdaptiveWorkbenchV1.ControlRegistry.shellControls()) {
            check(ids.add(control.stableId), "duplicate_control_" + control.stableId);
            check(control.minTouchDp >= 48, "small_touch_" + control.stableId);
            check(!control.accessibilityLabel.isEmpty(), "missing_label_" + control.stableId);
        }
        check(ids.size() == 14, "shell_control_count");
        check(SolumAdaptiveWorkbenchV1.TRANSFORM_FIELDS.length == 9,
            "transform_field_count");
        for (SolumAdaptiveWorkbenchV1.TransformFieldDescriptor field
                : SolumAdaptiveWorkbenchV1.TRANSFORM_FIELDS) {
            check(ids.add(field.stableId), "duplicate_property_" + field.stableId);
            check("TRANSFORM_SET".equals(field.operationId), "new_operation_owner");
            check(!field.unit.isEmpty() && !field.validationHint.isEmpty(),
                "missing_property_hint");
        }
        check(SolumAdaptiveWorkbenchV1.palette(
            SolumAdaptiveWorkbenchV1.Theme.GRAPHITE_CYAN).text
            != SolumAdaptiveWorkbenchV1.palette(
                SolumAdaptiveWorkbenchV1.Theme.IVORY_GOLD).text,
            "theme_palettes_not_distinct");
        SolumAdaptiveWorkbenchV1.Layout collapsed =
            SolumAdaptiveWorkbenchV1.resolve(1080, 2400, 3f, 0, 90, 0, 120, true);
        check(collapsed.panelHeightPx >= 3 * 48 * 3,
            "collapsed_shell_controls_clipped");
        System.out.println("R2_SEMANTIC_CONTROLS_AND_PROPERTIES=PASS");
        System.out.println("R3_ADAPTIVE_COLLAPSED_SHELL_CONTRACT=PASS");
    }
}
"""

with tempfile.TemporaryDirectory(prefix="solum-ui-shell-") as temp:
    test = Path(temp) / "UiRedesignShellHost.java"
    test.write_text(CODE)
    subprocess.run(["javac", "-d", temp, str(MODEL), str(test)], check=True)
    subprocess.run(["java", "-cp", temp, "UiRedesignShellHost"], check=True)

activity = ACTIVITY.read_text()
required = (
    "buildWorkbenchShell();",
    "private boolean selectWorkspaceTab(WorkspaceTab tab)",
    "private void openWorkbenchScenePane(",
    "workbenchScenePane = pane;",
    "coliseumPropertiesPane.addView(transformSurface, transformParams)",
    "coliseumObjectsPane.addView(coliseumOutlinerList)",
    "SolumAdaptiveWorkbenchV1.TRANSFORM_FIELDS",
    "coliseumAuthoringDispatcher.execute(",
    "SolumAuthoringAdaptersV1.TRANSFORM_SET",
    "coliseumController.undo()",
    "workbenchAdvancedTabsVisible",
    "workbenchAdvancedTabScroll.setVisibility(",
    "setPanelVisible(coliseumDeveloperPane,",
    "String propertyReadOnlyReason =",
    "descriptor.validationHint",
    "if (control.isSelected() == selected) return;",
    "enterP63PlayMode();",
)
for needle in required:
    assert needle in activity, f"missing_shell_adapter:{needle}"
assert activity.count("coliseumModeButtons[index] = control;") == 1
assert activity.count("parent.addView(coliseumPropertiesPane);") == 1
assert activity.count("parent.addView(coliseumObjectsPane);") == 1
routing = activity.split("private boolean selectWorkspaceTab(WorkspaceTab tab)", 1)[1].split(
    "private Button tabButton(", 1)[0]
assert "selectFixture(" not in routing and "setSelectedTransform(" not in routing
assert "coliseumAuthoringDispatcher" not in routing
print("R3_ONE_ACTIVITY_ONE_SCENE_COMMAND_OWNER=PASS")
for needle in (
    'studioHeader("Assets",',
    'studioHeader("Material",',
    'studioHeader("Physics Lab",',
    'studioHeader("VFX Studio",',
    'studioSection("Preview")',
    'studioSection("Материя и коллизии")',
    'styleStudioButton(previewPlay, true);',
    'styleStudioButton(p3PhysicsSpawnButton, true);',
    'control.setMinHeight(dp(48));',
    'openWorkbenchScenePane(SolumAdaptiveWorkbenchV1.ScenePane.PROPERTIES)',
    'Режим: только просмотр.',
):
    assert needle in activity, f"missing_studio_presentation:{needle}"
studio_region = activity.split('private LinearLayout studioHeader(', 1)[1].split(
    'private WorkspaceTab migratedRenderControlCenterTab(', 1)[0]
assert 'setColiseumGizmoMode(' not in studio_region
assert 'runP3PhysicsAction(' not in studio_region
assert 'heroVfxApi' not in studio_region
print("R5_R8_STUDIO_PRESENTATION_ONE_EXISTING_OWNER=PASS")
print("R3_DEVICE_SELECTION_CONTEXT_AND_VISUAL=UNKNOWN")
