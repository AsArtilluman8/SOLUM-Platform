import QtQuick
import QtQuick.Controls

Slider {
    id: slider
    required property QtObject theme
    ScopedTheme { id: skin; base: slider.theme; componentType: "slider"; elementId: slider.objectName }
    readonly property QtObject effectiveTheme: skin
    implicitHeight: skin.target
    background: Rectangle {
        x: slider.leftPadding
        y: slider.topPadding+slider.availableHeight/2-height/2
        width: slider.availableWidth; height: 4; radius: 2
        color: skin.line
        Rectangle { width: parent.width*slider.visualPosition; height: parent.height; radius: 2; color: skin.accent }
    }
    handle: Item {
        x: slider.leftPadding+slider.visualPosition*(slider.availableWidth-width)
        y: slider.topPadding+slider.availableHeight/2-height/2
        width: 26; height: 26
        Rectangle { anchors.fill: parent; radius: 13; color: skin.accent; opacity: slider.pressed ? 0.24 : 0.10 }
        Rectangle { anchors.centerIn: parent; width: 14; height: 14; radius: 7; color: skin.accent; border.color: skin.light ? "#24686b" : "#b3fbff"; border.width: 1 }
    }
}
