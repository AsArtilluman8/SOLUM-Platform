import QtQuick
import QtQuick.Controls

// Shared presentation contract. Qt reparents the popup item to Overlay: the
// workspace supplies logical coordinates but its scale is NOT inherited there.
// Center-origin scaling shifts an anchored dialog offscreen at Android density>1.
Dialog {
    required property QtObject theme
    property real preferredWidth: 360
    property real preferredHeight: implicitHeight
    parent: theme.popupParent || Overlay.overlay
    scale: theme.popupScale
    transformOrigin: Popup.TopLeft
    anchors.centerIn: parent
    width: Math.max(0, Math.min(preferredWidth, parent ? parent.width-24 : preferredWidth))
    height: Math.max(0, Math.min(preferredHeight, parent ? parent.height-24 : preferredHeight))
    modal: true
    focus: true
    padding: 14
    // No exiting transparent modal layer may capture the next touch.
    enter: Transition {}
    exit: Transition {}
}
