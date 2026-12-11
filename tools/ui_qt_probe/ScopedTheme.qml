import QtQuick

// Presentation facade only; canonical styles remain in the existing UiPreferences owner.
QtObject {
    id: skin
    required property QtObject base
    readonly property Item popupParent: base.popupParent
    readonly property real popupScale: base.popupScale
    readonly property QtObject colorPicker: base.colorPicker
    property string componentType: ""
    property string elementId: ""
    readonly property var tokens: typeof base.resolveStyle === "function" ? base.resolveStyle(componentType,elementId) : ({})
    function token(key,fallback) { return tokens[key]!==undefined ? tokens[key] : fallback }
    function resolveStyle(kind,id) { return typeof base.resolveStyle === "function" ? base.resolveStyle(kind,id) : ({}) }
    function iconSource(name,ink){return typeof base.iconSource==="function"?base.iconSource(name,ink):""}
    readonly property bool light: base.light
    readonly property string folderStyle: token("folderStyle",base.folderStyle || "framed")
    readonly property color bg: token("bg",base.bg)
    readonly property color surface: token("surface",base.surface)
    readonly property color raised: base.raised
    readonly property color field: token("field",base.field)
    readonly property color line: base.line
    readonly property color text: token("text",base.text)
    readonly property color muted: token("muted",base.muted)
    readonly property color accent: token("accent",base.accent)
    readonly property color selection: token("selection",base.selection)
    readonly property color contrastText: base.contrastText
    readonly property real radius: token("radius",base.radius)
    readonly property real borderWidth: token("borderWidth",base.borderWidth)
    readonly property int target: token("controlHeight",base.target)
    readonly property int fontSize: token("fontSize",base.fontSize)
    readonly property int fontWeight: token("fontWeight",base.fontWeight)
    readonly property int spacing: token("spacing",base.spacing)
    readonly property int iconSize: token("iconSize",base.iconSize)
    readonly property int motionMs: tokens.reducedMotion!==undefined ? (tokens.reducedMotion?0:tokens.motionDuration) : base.motionMs
}
