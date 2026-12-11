import QtQuick
import QtQuick.Controls

Button {
    id: control
    required property QtObject theme
    ScopedTheme { id: skin; base: control.theme; componentType: "button"; elementId: control.objectName }
    readonly property QtObject effectiveTheme: skin
    property bool selected: false
    property string iconName: ""
    property bool iconOnly: false
    property real iconRotation: 0
    property string variant: "normal"
    property bool leftAligned: false
    implicitHeight: skin.target
    implicitWidth: iconOnly ? skin.target : Math.max(skin.target, contentItem.implicitWidth + 16)
    font.pixelSize: skin.fontSize-1
    leftPadding: iconOnly?3:8
    rightPadding: iconOnly?3:8
    Accessible.name: text
    ToolTip.visible: hovered && iconOnly
    ToolTip.text: text
    TextMetrics { id: labelMetrics;font: label.font;text: control.iconOnly?"":control.text }
    contentItem: Item {
        implicitWidth: Math.ceil(labelMetrics.advanceWidth)+(control.iconName!==""?skin.iconSize+(!control.iconOnly?7:0):0)
        implicitHeight: 26
        Row {
            id: content
            x: control.leftAligned?0:(parent.width-width)/2
            y: (parent.height-height)/2
            width: Math.min(parent.width,Math.ceil(labelMetrics.advanceWidth)+(control.iconName!==""?buttonIcon.width+(!control.iconOnly?7:0):0))
            spacing: 7
            SolumIcon {
                id: buttonIcon
                visible: control.iconName!==""
                theme: skin
                name: control.iconName || "cube"
                accented: control.selected
                rotation: control.iconRotation
                width: control.iconName!==""?Math.min(skin.iconSize,control.availableWidth):0; height: width
                anchors.verticalCenter: parent.verticalCenter
                opacity: control.enabled ? 1 : 0.4
            }
            Text {
                id: label
                visible: !control.iconOnly
                width: !control.iconOnly?Math.max(0,content.width-(control.iconName!==""?buttonIcon.width+7:0)):0
                elide: Text.ElideRight
                text: control.text
                textFormat: Text.PlainText
                font.family: control.font.family
                font.pixelSize: control.font.pixelSize
                font.weight: control.selected ? Math.min(700,skin.fontWeight+100) : skin.fontWeight
                color: !control.enabled ? skin.muted : control.variant==="primary"&&!control.down&&!control.selected ? skin.contrastText : control.selected ? skin.accent : skin.text
                anchors.verticalCenter: parent.verticalCenter
            }
        }
    }
    background: Rectangle {
        radius: skin.radius
        color: control.down ? skin.selection : control.selected&&control.variant!=="document" ? skin.selection : control.variant==="primary" ? skin.accent : control.iconOnly || control.variant==="ghost" || control.variant==="tab" || control.variant==="document" ? "transparent" : skin.raised
        border.width: control.activeFocus ? skin.borderWidth : 0
        border.color: skin.accent
        opacity: control.enabled ? 1 : 0.45
        Rectangle { visible: control.variant==="document" && control.selected; anchors.bottom: parent.bottom; width: parent.width; height: 2; color: skin.accent }
    }
}
