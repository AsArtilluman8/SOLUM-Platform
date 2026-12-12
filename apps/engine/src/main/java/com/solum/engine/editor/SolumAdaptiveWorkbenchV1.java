package com.solum.engine.editor;

/**
 * Pure deterministic layout/theme contract for the existing Android workbench.
 * It owns no View, input, scene or document state; Activity remains the sole adapter.
 */
public final class SolumAdaptiveWorkbenchV1 {
    public enum SizeClass { COMPACT_PORTRAIT, COMPACT_LANDSCAPE, EXPANDED }
    public enum Dock { BOTTOM, END }
    public enum ScenePane { OBJECTS, PROPERTIES }
    public enum Theme { GRAPHITE_CYAN, IVORY_GOLD }

    /** Presentation-only descriptor: it never replaces backend operation validation. */
    public static final class ControlDescriptor {
        public final String stableId;
        public final String label;
        public final String accessibilityLabel;
        public final int minTouchDp;

        public ControlDescriptor(String stableId, String label, String accessibilityLabel) {
            if (stableId == null || stableId.isEmpty() || label == null || label.isEmpty()
                    || accessibilityLabel == null || accessibilityLabel.isEmpty()) {
                throw new IllegalArgumentException("workbench_control_descriptor_invalid");
            }
            this.stableId = stableId;
            this.label = label;
            this.accessibilityLabel = accessibilityLabel;
            this.minTouchDp = 48;
        }
    }

    public static final class TransformFieldDescriptor {
        public final String stableId;
        public final String groupLabel;
        public final String axisLabel;
        public final String unit;
        public final String operationId;
        public final String validationHint;

        TransformFieldDescriptor(String stableId, String groupLabel, String axisLabel,
                String unit) {
            this.stableId = stableId;
            this.groupLabel = groupLabel;
            this.axisLabel = axisLabel;
            this.unit = unit;
            this.operationId = "TRANSFORM_SET";
            this.validationHint = "Scale".equals(groupLabel)
                ? "Finite value from 0.025 to 64"
                : "Rotation".equals(groupLabel)
                    ? "Finite degrees; wrapped on commit" : "Finite numeric value";
        }

        public String accessibilityLabel() {
            return groupLabel + " " + axisLabel + ", " + unit;
        }
    }

    /** UI metadata for the nine existing TRANSFORM_SET fields; controller remains value owner. */
    public static final TransformFieldDescriptor[] TRANSFORM_FIELDS = {
        new TransformFieldDescriptor("solum.editor.inspector.position.x", "Position", "X", "units"),
        new TransformFieldDescriptor("solum.editor.inspector.position.y", "Position", "Y", "units"),
        new TransformFieldDescriptor("solum.editor.inspector.position.z", "Position", "Z", "units"),
        new TransformFieldDescriptor("solum.editor.inspector.rotation.x", "Rotation", "X", "degrees"),
        new TransformFieldDescriptor("solum.editor.inspector.rotation.y", "Rotation", "Y", "degrees"),
        new TransformFieldDescriptor("solum.editor.inspector.rotation.z", "Rotation", "Z", "degrees"),
        new TransformFieldDescriptor("solum.editor.inspector.scale.x", "Scale", "X", "multiplier"),
        new TransformFieldDescriptor("solum.editor.inspector.scale.y", "Scale", "Y", "multiplier"),
        new TransformFieldDescriptor("solum.editor.inspector.scale.z", "Scale", "Z", "multiplier")
    };

    public static final class ControlRegistry {
        public static final ControlDescriptor OBJECTS = new ControlDescriptor(
            "solum.workbench.objects", "Objects", "Scene objects");
        public static final ControlDescriptor ASSETS = new ControlDescriptor(
            "solum.workbench.assets", "Assets", "Asset browser");
        public static final ControlDescriptor PROPERTIES = new ControlDescriptor(
            "solum.workbench.properties", "Properties", "Selected object properties");
        public static final ControlDescriptor PANELS = new ControlDescriptor(
            "solum.workbench.panels", "Open", "Open or close workspace panels");
        public static final ControlDescriptor MOVE = new ControlDescriptor(
            "solum.workbench.transform.move", "Move", "Move selected object");
        public static final ControlDescriptor ROTATE = new ControlDescriptor(
            "solum.workbench.transform.rotate", "Rotate", "Rotate selected object");
        public static final ControlDescriptor SCALE = new ControlDescriptor(
            "solum.workbench.transform.scale", "Scale", "Scale selected object");
        public static final ControlDescriptor UNDO = new ControlDescriptor(
            "solum.workbench.undo", "Undo", "Undo scene edit");
        public static final ControlDescriptor REDO = new ControlDescriptor(
            "solum.workbench.redo", "Redo", "Redo scene edit");
        public static final ControlDescriptor VFX = new ControlDescriptor(
            "solum.workbench.vfx", "VFX", "VFX workspace");
        public static final ControlDescriptor PHYSICS = new ControlDescriptor(
            "solum.workbench.physics", "Physics", "Physics workspace");
        public static final ControlDescriptor MATERIAL = new ControlDescriptor(
            "solum.workbench.material", "Material", "Material workspace");
        public static final ControlDescriptor ANVIL = new ControlDescriptor(
            "solum.workbench.anvil", "Anvil", "Anvil mesh recipe editor");
        public static final ControlDescriptor PLAY = new ControlDescriptor(
            "solum.workbench.play", "Play", "Play current scene");
        public static final ControlDescriptor MORE = new ControlDescriptor(
            "solum.workbench.more", "More", "More existing tools and diagnostics");

        public static ControlDescriptor[] shellControls() {
            return new ControlDescriptor[] {OBJECTS, ASSETS, PROPERTIES, PANELS,
                MOVE, ROTATE, SCALE, UNDO, REDO, VFX, PHYSICS, MATERIAL, ANVIL, PLAY, MORE};
        }

        private ControlRegistry() { }
    }

    /** Candidate palettes for workbench chrome only, not scene lighting or renderer quality. */
    public static final class Palette {
        public final int surface;
        public final int field;
        public final int border;
        public final int text;
        public final int textMuted;
        public final int accent;
        public final int selected;
        public final int warning;

        Palette(int surface, int field, int border, int text, int textMuted,
                int accent, int selected, int warning) {
            this.surface = surface;
            this.field = field;
            this.border = border;
            this.text = text;
            this.textMuted = textMuted;
            this.accent = accent;
            this.selected = selected;
            this.warning = warning;
        }
    }

    public static Palette palette(Theme theme) {
        if (theme == Theme.IVORY_GOLD) return new Palette(
            0xfff7f4ea, 0xffe9e5d9, 0xffa69983, 0xff252e33, 0xff526269,
            0xffa27724, 0xfff1e1b8, 0xff9e4b24);
        return new Palette(0xff1b2530, 0xff253342, 0xff526372, 0xfff1f5f8,
            0xffb4c1cc, 0xff64d8e8, 0xff163d49, 0xffff8a42);
    }

    public static final class ThemeTokens {
        public static final int SURFACE_SCRIM = 0xac040c10;
        public static final int SURFACE_PANEL = 0xdc04181e;
        public static final int SURFACE_HEADER = 0xe008242c;
        public static final int FIELD_BACKGROUND = 0xdc04181e;
        public static final int TEXT_PRIMARY = 0xffdaf8ff;
        public static final int TEXT_MUTED = 0xff82aab2;
        public static final int ACCENT = 0xff29d9d0;
        public static final int WARNING = 0xffff8a42;
        // M06 inspector-only Graphite/Cyan roles. These do not recolor the renderer or
        // unrelated workbench tabs while the visual language remains user-gated.
        public static final int INSPECTOR_SURFACE = 0xff1b2530;
        public static final int INSPECTOR_FIELD = 0xff253342;
        public static final int INSPECTOR_BORDER = 0xff526372;
        public static final int INSPECTOR_TEXT = 0xfff1f5f8;
        public static final int INSPECTOR_TEXT_MUTED = 0xffb4c1cc;
        public static final int INSPECTOR_ACCENT = 0xff64d8e8;
        public static final int INSPECTOR_SELECTED = 0xff163d49;

        private ThemeTokens() { }
    }

    public static final class SemanticId {
        public static final String VIEWPORT = "solum.workbench.viewport";
        public static final String TAB_STRIP = "solum.workbench.tabs";
        public static final String OUTLINER = "solum.editor.outliner";
        public static final String INSPECTOR = "solum.editor.inspector";
        public static final String ASSETS_ENTRY = "solum.editor.assets_entry";
        public static final String DOCUMENT_STATUS = "solum.editor.document_status";
        public static final String EDITOR_TAB = "solum.editor.tab";
        public static final String EDITOR_MODE = "solum.editor.gizmo.mode";
        public static final String EDITOR_UNDO = "solum.editor.undo";
        public static final String EDITOR_REDO = "solum.editor.redo";
        public static final String EDITOR_APPLY_VALUES = "solum.editor.apply_values";
        public static final String EDITOR_QA_RUN = "solum.editor.qa.run";
        public static final String EDITOR_QA_STATUS = "solum.editor.qa.status";
        public static final String SCENE_OBJECTS_PANE = "solum.editor.scene.objects";
        public static final String SCENE_PROPERTIES_PANE = "solum.editor.scene.properties";
        private static final String[] NODE06_REQUIRED = {
            VIEWPORT, EDITOR_TAB, OUTLINER, INSPECTOR, DOCUMENT_STATUS,
            EDITOR_MODE, EDITOR_UNDO, EDITOR_REDO, EDITOR_APPLY_VALUES,
            EDITOR_QA_RUN, EDITOR_QA_STATUS
        };

        public static String[] node06Required() { return NODE06_REQUIRED.clone(); }

        private SemanticId() { }
    }

    public static final class Layout {
        public final SizeClass sizeClass;
        public final Dock dock;
        public final int panelWidthPx;
        public final int panelHeightPx;
        public final int marginLeftPx;
        public final int marginTopPx;
        public final int marginRightPx;
        public final int marginBottomPx;
        public final boolean twoPaneEditor;

        Layout(SizeClass sizeClass, Dock dock, int panelWidthPx, int panelHeightPx,
                int marginLeftPx, int marginTopPx, int marginRightPx,
                int marginBottomPx, boolean twoPaneEditor) {
            this.sizeClass = sizeClass;
            this.dock = dock;
            this.panelWidthPx = panelWidthPx;
            this.panelHeightPx = panelHeightPx;
            this.marginLeftPx = marginLeftPx;
            this.marginTopPx = marginTopPx;
            this.marginRightPx = marginRightPx;
            this.marginBottomPx = marginBottomPx;
            this.twoPaneEditor = twoPaneEditor;
        }
    }

    private SolumAdaptiveWorkbenchV1() { }

    /** A focused Transform draft belongs to its original stable FixtureID, not current selection. */
    public static boolean canApplyInspectorDraft(String draftFixtureId, String selectedFixtureId,
            long draftDocumentRevision, long currentDocumentRevision) {
        return selectedFixtureId != null && !selectedFixtureId.isEmpty()
            && (draftFixtureId == null || draftFixtureId.equals(selectedFixtureId)
                && draftDocumentRevision == currentDocumentRevision);
    }

    public static Layout resolve(int widthPx, int heightPx, float density,
            int insetLeftPx, int insetTopPx, int insetRightPx, int insetBottomPx,
            boolean collapsed) {
        if (widthPx <= 0 || heightPx <= 0 || !Float.isFinite(density)
                || density <= 0.0f || insetLeftPx < 0 || insetTopPx < 0
                || insetRightPx < 0 || insetBottomPx < 0) {
            throw new IllegalArgumentException("workbench_layout_input_invalid");
        }
        int availableWidth = Math.max(1, widthPx - insetLeftPx - insetRightPx);
        int availableHeight = Math.max(1, heightPx - insetTopPx - insetBottomPx);
        float widthDp = availableWidth / density;
        boolean expanded = widthDp >= 840.0f;
        boolean landscape = availableWidth > availableHeight;
        SizeClass sizeClass = expanded ? SizeClass.EXPANDED
            : landscape ? SizeClass.COMPACT_LANDSCAPE : SizeClass.COMPACT_PORTRAIT;
        int outer = Math.max(4, Math.round(12.0f * density));
        // The collapsed workbench still exposes navigation, transform and Undo/Redo.
        int collapsedExtent = Math.max(1, Math.round(148.0f * density));
        if (sizeClass == SizeClass.COMPACT_PORTRAIT) {
            int height = collapsed ? collapsedExtent
                : clamp(Math.round(availableHeight * 0.42f),
                    Math.round(260.0f * density), Math.round(availableHeight * 0.62f));
            return new Layout(sizeClass, Dock.BOTTOM,
                Math.max(1, availableWidth - outer * 2), height,
                insetLeftPx + outer, insetTopPx + outer,
                insetRightPx + outer, insetBottomPx + outer, false);
        }
        float fraction = expanded ? 0.34f : 0.46f;
        int minimum = Math.round((expanded ? 420.0f : 320.0f) * density);
        int maximum = Math.round((expanded ? 620.0f : 520.0f) * density);
        int width = collapsed ? collapsedExtent
            : clamp(Math.round(availableWidth * fraction), minimum,
                Math.min(maximum, Math.round(availableWidth * 0.62f)));
        return new Layout(sizeClass, Dock.END, width,
            Math.max(1, availableHeight - outer * 2),
            insetLeftPx + outer, insetTopPx + outer,
            insetRightPx + outer, insetBottomPx + outer, expanded);
    }

    private static int clamp(int value, int minimum, int maximum) {
        if (maximum < minimum) return Math.max(1, maximum);
        return Math.max(minimum, Math.min(maximum, value));
    }
}
