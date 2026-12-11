import QtQuick
import QtQuick.Controls

AbstractButton {
    id: action
    required property QtObject theme
    property bool primary: false
    implicitHeight: 48
    implicitWidth: primary ? 146 : 88
    hoverEnabled: true
    activeFocusOnTab: true
    Accessible.role: Accessible.Button
    Accessible.name: text
    opacity: enabled ? 1 : .42
    background: LauncherSurface {
        y: 3; height: parent.height-6; width: parent.width
        primary: action.primary; pressed: action.down; highlighted: action.hovered; focused: action.activeFocus
    }
    contentItem: LauncherText {
        text: action.text; color: "#eaf3f8"; font.pixelSize: 14; font.weight: Font.DemiBold; font.letterSpacing: .15
        horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter
        elide: Text.ElideRight
    }
}
