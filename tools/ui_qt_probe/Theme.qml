import QtQuick

QtObject {
    // Popups are reparented to the window overlay by Qt; they do not inherit
    // the scaled workspace transform. Keep presentation units explicit.
    property Item popupParent: null
    property real popupScale: 1
    property QtObject colorPicker: null
    property var preferences: typeof uiPrefs!=="undefined" ? uiPrefs : null
    function resolveStyle(kind,id) {
        let revision=preferences.styleRevision
        return preferences.resolveStyle(kind,id)
    }
    function iconSource(name,ink){return preferences&&typeof preferences.iconSource==="function"?preferences.iconSource(name,ink):""}
    readonly property bool light: false
    readonly property string folderStyle: preferences.values.folderStyle || "framed"
    readonly property color bg: preferences.values.bg
    readonly property color surface: preferences.values.surface
    readonly property color raised: "#293238"
    readonly property color field: preferences.values.field
    readonly property color line: "#303a3d"
    readonly property color text: preferences.values.text
    readonly property color muted: preferences.values.muted
    readonly property color accent: preferences.values.accent
    readonly property color selection: preferences.values.selection
    readonly property color contrastText: "#101416"
    readonly property real radius: preferences.values.radius
    readonly property real borderWidth: preferences.values.borderWidth
    readonly property int target: preferences.values.controlHeight
    readonly property int fontSize: preferences.values.fontSize
    readonly property int fontWeight: preferences.values.fontWeight
    readonly property int spacing: preferences.values.spacing
    readonly property int iconSize: preferences.values.iconSize
    readonly property int motionMs: preferences.values.reducedMotion ? 0 : preferences.values.motionDuration
}
