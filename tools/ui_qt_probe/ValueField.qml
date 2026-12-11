import QtQuick
import QtQuick.Controls

TextField {
    id: control
    required property QtObject theme
    ScopedTheme { id: skin; base: control.theme; componentType: "field"; elementId: control.objectName }
    readonly property QtObject effectiveTheme: skin
    implicitHeight: skin.target
    font.pixelSize: skin.fontSize+1
    font.weight: skin.fontWeight
    color: skin.text
    placeholderTextColor: skin.muted
    selectByMouse: true
    horizontalAlignment: Text.AlignHCenter
    selectionColor: skin.accent
    selectedTextColor: skin.contrastText
    background: Rectangle {
        color: skin.field
        radius: skin.radius
        border.color: control.activeFocus ? skin.accent : skin.line
        border.width: control.activeFocus ? Math.max(2,skin.borderWidth) : skin.borderWidth
        Rectangle { x: 1; y: 1; width: parent.width-2; height: 1; color: skin.light ? "#1a263942" : "#30000000" }
    }
}
